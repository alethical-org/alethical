"""Rebuild checked PCR source files from the original Revenue PDFs and the Board's agreement grid."""

import argparse
import csv
import io
import re
import subprocess
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from alethical.db.models import CampaignFinanceFilerKind as Kind
from alethical.pipeline.campaign_finance_filings import fetch_directory, http_session

ROOT = Path(__file__).resolve().parents[1] / "alethical/data/pcr"
REPORTS = {
    2024: "https://www.lrl.mn.gov/docs/2025/mandated/251307.pdf",
    2025: "https://www.lrl.mn.gov/docs/2026/mandated/261082.pdf",
}
GRID = "https://cfb.mn.gov/reports/api/"
MONEY = r"\$([\d,]+\.\d\d)"
ROW = re.compile(r"^\s*(\d{5})\s+")
TAIL = re.compile(r"\s+(\d[\d,]*)\s+" + MONEY + r"\s*$")
DATE = re.compile(r"\d{1,2}/\d{1,2}/\d{4}")


def iso(raw):
    if not raw:
        return ""
    month, day, year = map(int, raw.split("/"))
    return date(year, month, day).isoformat()


def revenue(text):
    pages = text.split("\f")
    control = re.search(
        r"Total Number of Refunds\s+Total Dollar Amount of Refunds\s+([\d,]+)\s+"
        + MONEY,
        text,
    )
    if not control:
        raise ValueError("Missing statewide control")
    rows = []
    for page, content in enumerate(pages, 1):
        if not re.search("Reg Number", content):
            continue
        lines = content.splitlines()
        # Headers give the name boundary on each page. Values and name continuations line up under it.
        boundary = next(
            (line.index("First Name") for line in lines if "First Name" in line), None
        )
        if boundary is None:
            raise ValueError("No candidate name header")
        for line in lines:
            reg = ROW.match(line)
            fields = TAIL.search(line)
            if not reg or not fields or fields.start() < boundary:
                continue
            dates = DATE.findall(line[boundary : fields.start()])
            # Subsidy dates are only present in the signed-agreement columns. A lone termination date is a separate field.
            rows.append(
                [
                    reg[1],
                    line[reg.end() : boundary].strip(),
                    int(fields[1].replace(",", "")),
                    fields[2].replace(",", ""),
                    page,
                    iso(dates[0]) if len(dates) >= 2 else "",
                    iso(dates[1]) if len(dates) >= 2 else "",
                ]
            )
    if sum(r[2] for r in rows) != int(control[1].replace(",", "")) or sum(
        Decimal(r[3]) for r in rows
    ) != Decimal(control[2].replace(",", "")):
        raise ValueError(
            "Account rows do not equal the published statewide count and amount"
        )
    if len(set(r[0] for r in rows)) != len(rows):
        raise ValueError("Repeated registration in annual source")
    return rows


def agreements(http, year):
    _, people, errors = fetch_directory(http, Kind.candidate_committee)
    if errors:
        raise ValueError(errors)
    ids = sorted(
        {
            p.registration_number
            for p in people
            if not p.termination_date or p.termination_date.year >= year
        }
    )
    out = []
    for start in range(0, len(ids), 80):
        selected = ids[start : start + 80]
        form = {
            "action": "grid_data",
            "data[action]": "public-subsidy-agreement",
            "data[type]": "default",
            **{f"data[params][{i}]": v for i, v in enumerate(selected)},
        }
        response = http.post(GRID, data=form, timeout=35)
        response.raise_for_status()
        data = response.json()
        for key, entries in data.get("data", {}).items():
            if key not in selected or len(entries) != 1:
                raise ValueError("Ambiguous Board agreement")
            r = dict(zip(data["cols"], entries[0], strict=True))
            if str(r["RegisteredEntityID"]) != key:
                raise ValueError("Mismatched Board registration")
            signed = str(r["PublicSubsidy"])
            if signed not in ("0", "1", "None", ""):
                raise ValueError("Unrecognized agreement status")
            # This lookup is the Board's current 2026 election page. Preserve its explicit yes/no and date.
            out.append(
                [key, r["LastName"], signed, str(r["PublicSubsidyDate"] or "")[:10]]
            )
    return out


def csv_text(columns, records):
    s = io.StringIO()
    w = csv.writer(s, lineterminator="\n")
    w.writerow(columns)
    w.writerows(records)
    return s.getvalue()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pdf", type=Path)
    p.add_argument("--year", type=int, required=True)
    p.add_argument("--agreements", action="store_true")
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    http = http_session()
    if a.agreements:
        if a.year != 2026:
            p.error("The verified lookup is the 2026 election grid")
        rows = agreements(http, a.year)
        columns = ["registration", "name", "signed", "signed_date"]
    else:
        if a.year not in REPORTS:
            p.error("Supply a supported original report year")
        if a.pdf:
            body = a.pdf.read_bytes()
        else:
            r = http.get(REPORTS[a.year], timeout=40)
            r.raise_for_status()
            body = r.content
        txt = subprocess.run(
            ["pdftotext", "-layout", "-", "-"],
            input=body,
            stdout=subprocess.PIPE,
            check=True,
        ).stdout.decode()
        rows = revenue(txt)
        columns = [
            "registration",
            "printed_name_start",
            "requests",
            "amount",
            "page",
            "subsidy_start",
            "subsidy_end",
        ]
    if not rows:
        raise ValueError("Empty source")
    a.output.write_text(csv_text(columns, rows))
    print(a.year, len(rows))


if __name__ == "__main__":
    main()
