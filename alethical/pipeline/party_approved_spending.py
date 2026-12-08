"""Read Minnesota's party Schedule B2B–CAN separately from general expense rows."""

from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from alethical.pipeline.campaign_finance_report_documents import parse_money

SCHEDULE = re.compile(r"^Schedule\s+([A-Z0-9]+)\s*[-–—]\s*([A-Z]+)\b", re.I)
AFFECTED = re.compile(
    r"^Affected Committee:\s*(.+?)\s*\(Registered Id:\s*(\d+)\)\s*$", re.I
)
DATE = r"\d{1,2}/\d{1,2}/\d{4}"
PERIOD = re.compile(rf"Period Covered:\s*({DATE})\s+through\s+({DATE})", re.I)
AMOUNT = r"\(?[-$\d][\d,$.]*\)?"
AMOUNTS = re.compile(rf"\s+({AMOUNT})\s+({AMOUNT})\s+({AMOUNT})\s*$")
ZERO = Decimal(0)


class UnreadableSchedule(ValueError):
    """The evidence is incomplete or fails its printed control totals."""


@dataclass
class Row:
    candidate: str
    candidate_name: str
    vendor: str
    date: date
    purpose: str
    paid: Decimal
    unpaid: Decimal
    total: Decimal
    page: int
    line: int


@dataclass
class Parsed:
    payer: str
    payer_name: str
    start: date
    end: date
    digest: str
    rows: list[Row]
    schedule: bool
    non_itemized: tuple[Decimal, Decimal, Decimal] | None
    support_rows: list[dict] = field(default_factory=list)
    support_state: str = "not_in_report"
    printed_amendment: bool | None = None


def _date(value):
    try:
        return datetime.strptime(value, "%m/%d/%Y").date()
    except ValueError as exc:
        raise UnreadableSchedule("The filing has an unreadable date") from exc


def _amounts(line):
    match = AMOUNTS.search(line)
    if not match:
        raise UnreadableSchedule("Expected paid, unpaid and total columns")
    amounts = tuple(parse_money(v) for v in match.groups())
    if any(v is None for v in amounts) or amounts[0] + amounts[1] != amounts[2]:
        raise UnreadableSchedule(
            "Paid and unpaid amounts do not reconcile to the row total"
        )
    return line[: match.start()].strip(), amounts


def _support_rows(pages, start, end):
    """Read B2A only where all named recipients reconcile to its itemized control."""
    candidate = None
    active = found = False
    printed = None
    rows = []
    for page, page_text in enumerate(pages, 1):
        for raw in page_text.splitlines():
            line = raw.strip()
            heading = SCHEDULE.match(line)
            if heading:
                active = tuple(s.upper() for s in heading.groups()) == ("B2A", "CAN")
                found = found or active
                continue
            if not active:
                continue
            if line.lower().startswith("affected committee:"):
                candidate = AFFECTED.match(line)
                if not candidate:
                    raise UnreadableSchedule("Unresolved recipient on the B2A schedule")
            elif re.match(DATE + r"\b", line):
                if not candidate:
                    raise UnreadableSchedule("B2A row has no recipient")
                before, amounts = _amounts(line)
                day, _, purpose = before.partition(" ")
                when = _date(day)
                if not start <= when <= end:
                    raise UnreadableSchedule("B2A date outside the report")
                rows.append(
                    {
                        "candidate": candidate[2],
                        "candidate_name": candidate[1],
                        "date": when.isoformat(),
                        "purpose": purpose.strip(),
                        "cash": str(amounts[0]),
                        "in_kind": str(amounts[1]),
                        "total": str(amounts[2]),
                        "page": page,
                    }
                )
            elif line.lower().startswith("total of itemized"):
                _, printed = _amounts(line)
    if found:
        computed = tuple(
            sum((Decimal(row[k]) for row in rows), ZERO)
            for k in ("cash", "in_kind", "total")
        )
        if computed != printed:
            raise UnreadableSchedule("B2A rows disagree with printed itemized total")
    return rows, "checked" if found else "not_in_report"


def parse_pages(pages: list[str], *, digest: str, payer: str, year: int) -> Parsed:
    if not pages:
        raise UnreadableSchedule("Missing report pages")
    cover = pages[0]
    identity = re.search(r"Registration Number:\s*(\d+)\b", cover, re.I)
    name = re.search(
        r"(?:Committee Name|Committee or Fund Name):[^\S\n]*([^\n]+)", cover, re.I
    )
    period = PERIOD.search(cover)
    if not identity or identity[1] != payer or not name or not period:
        raise UnreadableSchedule("Cannot verify reporter and period on the cover")
    start, end = map(_date, period.groups())
    if end.year != year or end < start:
        raise UnreadableSchedule("Report cover dates differ from the requested year")
    result = Parsed(payer, name[1].strip(), start, end, digest, [], False, None)
    box = re.search(r"^\s*([✔✓☑❏☐])\s+Amendment\b", cover, re.I | re.M)
    if box:
        result.printed_amendment = box[1] in "✔✓☑"
    candidate = vendor = None
    active = False
    printed = None
    last_row = None
    for page, text in enumerate(pages, 1):
        if not text.strip():
            raise UnreadableSchedule(f"Page {page} has no readable text")
        for line_no, line in enumerate(text.splitlines(), 1):
            value = line.strip()
            if not value:
                continue
            heading = SCHEDULE.match(value)
            if heading:
                next_active = tuple(v.upper() for v in heading.groups()) == (
                    "B2B",
                    "CAN",
                )
                if next_active and not active:
                    if result.schedule:
                        raise UnreadableSchedule(
                            "Multiple separate B2B sections in one report"
                        )
                    result.schedule = True
                active = next_active
                last_row = None
                continue
            if not active:
                continue
            if value.lower().startswith("affected committee:"):
                candidate = AFFECTED.match(value)
                if not candidate:
                    raise UnreadableSchedule(f"Unresolved beneficiary on page {page}")
                vendor = last_row = None
            elif value.lower().startswith("vendor:"):
                vendor = value.split(":", 1)[1].strip()
                last_row = None
            elif re.match(DATE + r"\b", value):
                if not candidate or not vendor:
                    raise UnreadableSchedule(
                        f"Unresolved vendor or beneficiary on page {page}"
                    )
                descriptor, amounts = _amounts(value)
                when, _, purpose = descriptor.partition(" ")
                parsed_date = _date(when)
                if not start <= parsed_date <= end:
                    raise UnreadableSchedule(
                        f"Transaction outside the cover period on page {page}"
                    )
                last_row = Row(
                    candidate[2],
                    candidate[1],
                    vendor,
                    parsed_date,
                    purpose.strip(),
                    *amounts,
                    page,
                    line_no,
                )
                result.rows.append(last_row)
            elif value.lower().startswith("total of itemized"):
                _, printed = _amounts(value)
                last_row = None
            elif value.lower().startswith("total of non-itemized"):
                _, result.non_itemized = _amounts(value)
                last_row = None
            elif value.lower().startswith(
                (
                    "total ",
                    "totals",
                    "date ",
                    "paid ",
                    "page ",
                    "schedule ",
                    "ngp ",
                    "campaign finance reporter",
                )
            ):
                last_row = None
            elif last_row and not re.search(r"XSD Version:|Printed \d{1,2}/", value):
                # Continuation lines have no date and no numeric columns.
                if AMOUNTS.search(value):
                    raise UnreadableSchedule(f"Undated amount on page {page}")
                last_row.purpose += " " + value
    if result.schedule:
        derived = tuple(
            sum((getattr(r, k) for r in result.rows), ZERO)
            for k in ("paid", "unpaid", "total")
        )
        if printed != derived:
            raise UnreadableSchedule(
                "Itemized rows differ from the printed schedule total"
            )
    # A missing or unreadable section is never a verified zero. Modern reports
    # print line 7B on their financial summary even when they omit a zero schedule.
    summary = next(
        (
            line
            for page_text in pages[:5]
            for line in page_text.splitlines()
            if re.search(r"\bSch\.\s+B2B\s*[-–—]\s*CAN\b", line, re.I)
        ),
        None,
    )
    if summary:
        _, summary_amounts = _amounts(summary)
        if not result.schedule and any(summary_amounts):
            raise UnreadableSchedule(
                "Cover reports approved spending but the schedule is missing"
            )
        if (
            result.schedule
            and result.non_itemized is not None
            and any(
                a + b != c
                for a, b, c in zip(
                    printed, result.non_itemized, summary_amounts, strict=True
                )
            )
        ):
            raise UnreadableSchedule("Schedule disagrees with summary line 7B")
    elif not result.schedule:
        raise UnreadableSchedule(
            "No approved schedule or explicit zero summary line was found"
        )
    try:
        result.support_rows, result.support_state = _support_rows(pages, start, end)
    except UnreadableSchedule:
        result.support_state = "unavailable"
    return result


def parse_pdf(body: bytes, *, payer: str, year: int) -> Parsed:
    try:
        pages = [
            page.extract_text(extraction_mode="layout") or ""
            for page in PdfReader(io.BytesIO(body)).pages
        ]
    except (PyPdfError, OSError, ValueError) as exc:
        raise UnreadableSchedule("The original PDF could not be read") from exc
    return parse_pages(
        pages, digest=hashlib.sha256(body).hexdigest(), payer=payer, year=year
    )
