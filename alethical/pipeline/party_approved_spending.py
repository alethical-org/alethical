"""Read Minnesota's party Schedule B2B–CAN separately from general expense rows."""

from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from pypdf import PdfReader

from alethical.pipeline.campaign_finance_report_documents import parse_money

SCHEDULE = re.compile(r"^Schedule\s+([A-Z0-9]+)\s*[-–—]\s*([A-Z]+)\b", re.I)
AFFECTED = re.compile(
    r"^Affected Committee:\s*(.+?)\s*\(Registered Id:\s*(\d+)\)\s*$", re.I
)
DATE = r"\d{1,2}/\d{1,2}/\d{4}"
PERIOD = re.compile(rf"Period Covered:\s*({DATE})\s+through\s+({DATE})", re.I)
SUMMARY = re.compile(r"^\s*(?:Line\s+)?7B\b.*\bSch\.\s+B2B\s*[-–—]\s*CAN\b", re.I)
LOCALITY = re.compile(r"[^,:]+,\s+[A-Z]{2}\s+[0-9]{5}(?:-?[0-9]{4})?")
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


def _purchase_totals(rows):
    return tuple(
        sum((getattr(row, key) for row in rows), ZERO)
        for key in ("paid", "unpaid", "total")
    )


def _support_totals(rows):
    return tuple(
        sum((Decimal(row[key]) for row in rows), ZERO)
        for key in ("cash", "in_kind", "total")
    )


def _support_rows(pages, start, end):
    """Read B2A only where all named recipients reconcile to its itemized control."""
    candidate = None
    active = found = False
    printed = None
    rows = []
    recipient_start = 0
    for page, page_text in enumerate(pages, 1):
        prior_recipient = candidate.groups() if candidate else None
        for raw in page_text.splitlines():
            line = raw.strip()
            heading = SCHEDULE.match(line)
            if heading:
                next_active = tuple(s.upper() for s in heading.groups()) == (
                    "B2A",
                    "CAN",
                )
                if active != next_active:
                    candidate = prior_recipient = None
                active = next_active
                found = found or active
                continue
            if not active:
                continue
            if line.lower().startswith("affected committee:"):
                candidate = AFFECTED.match(line)
                if not candidate:
                    raise UnreadableSchedule("Unresolved recipient on the B2A schedule")
                if candidate.groups() != prior_recipient:
                    recipient_start = len(rows)
                prior_recipient = None
            elif re.match(DATE + r"\b", line):
                prior_recipient = None
                if not candidate or printed is not None:
                    raise UnreadableSchedule("B2A row has no open recipient group")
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
                prior_recipient = None
                if printed is not None:
                    raise UnreadableSchedule("Multiple B2A itemized totals")
                _, printed = _amounts(line)
                candidate = None
            elif line.lower().startswith("total ") and not line.lower().startswith(
                "total of non-itemized"
            ):
                prior_recipient = None
                # The Board also prints a bare "Total" after a recipient.
                label, subtotal = _amounts(line)
                group = rows[recipient_start:]
                if (
                    not candidate
                    or not group
                    or not (
                        label.lower() == "total"
                        or label.lower().startswith("total for ")
                    )
                    or _support_totals(group) != subtotal
                ):
                    raise UnreadableSchedule(
                        "B2A recipient subtotal disagrees with rows"
                    )
                candidate = None
    if found:
        if _support_totals(rows) != printed:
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
    printed = grand_total = accounted = None
    expected_committee_total = None
    vendor_start = candidate_start = 0
    last_row = None
    heading_page = None
    after_heading = False
    purpose_column = None
    for page, text in enumerate(pages, 1):
        if not text.strip():
            raise UnreadableSchedule(f"Page {page} has no readable text")
        # Repeated headings at the top of a continuation page describe the
        # still-open group. A subtotal or a changed identity ends that carry.
        prior_committee = candidate.groups() if candidate else None
        prior_vendor = vendor
        last_row = None
        header_indent = None
        for line_no, line in enumerate(text.splitlines(), 1):
            value = line.strip()
            if not value:
                continue
            if expected_committee_total is not None:
                label, _ = _amounts(value)
                if label != expected_committee_total:
                    raise UnreadableSchedule("Missing named B2B beneficiary subtotal")
                expected_committee_total = None
            indent = len(line) - len(line.lstrip())
            # The Board puts one indented locality below a named committee or vendor.
            # Only the next nonempty line on this page can be that locality.
            locality = (
                header_indent is not None
                and indent > header_indent
                and LOCALITY.fullmatch(value)
            )
            header_indent = None
            if locality:
                continue
            heading = SCHEDULE.match(value)
            if heading:
                next_active = tuple(v.upper() for v in heading.groups()) == (
                    "B2B",
                    "CAN",
                )
                if next_active:
                    if (result.schedule and not active) or heading_page == page:
                        raise UnreadableSchedule(
                            "Multiple separate B2B sections in one report"
                        )
                    result.schedule = True
                    heading_page = page
                active = after_heading = next_active
                last_row = None
                continue
            if not active:
                continue
            if after_heading:
                after_heading = False
                if value == result.payer_name:
                    continue
            if value.lower().startswith("affected committee:"):
                candidate = AFFECTED.match(value)
                if not candidate:
                    raise UnreadableSchedule(f"Unresolved beneficiary on page {page}")
                if candidate.groups() != prior_committee:
                    candidate_start = len(result.rows)
                    prior_vendor = None
                prior_committee = None
                header_indent = indent
                vendor = last_row = purpose_column = None
            elif value.lower().startswith("vendor:"):
                vendor = value.split(":", 1)[1].strip()
                if LOCALITY.fullmatch(vendor):
                    raise UnreadableSchedule(
                        f"Address without a named vendor on page {page}"
                    )
                if vendor != prior_vendor:
                    vendor_start = len(result.rows)
                prior_committee = prior_vendor = None
                header_indent = indent if vendor else None
                last_row = None
            elif date_prefix := re.match(rf"^\s*{DATE}\b\s*", line):
                prior_committee = prior_vendor = None
                if printed is not None:
                    raise UnreadableSchedule(
                        f"Transaction after B2B totals on page {page}"
                    )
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
                if purpose.strip():
                    purpose_column = date_prefix.end()
            elif value.lower().startswith("total for "):
                prior_committee = prior_vendor = None
                subtotal, amounts = _amounts(value)
                label = subtotal[len("Total for ") :]
                # Both vendor and beneficiary subtotals use this prefix. A
                # subtotal closes the vendor. Only a matching vendor subtotal
                # provides evidence that the beneficiary group stays open.
                is_vendor = " ".join(label.casefold().split()) == " ".join(
                    (vendor or "").casefold().split()
                )
                # For a committee that is its own registered vendor, the Board
                # prints a comma in the vendor subtotal and names the committee
                # on the next line. Check both identities and both sets of sums.
                if label == ",":
                    if (
                        not candidate
                        or vendor != f"{candidate[1]} (Registered Id: {candidate[2]})"
                    ):
                        raise UnreadableSchedule("Unresolved B2B vendor subtotal")
                    expected_committee_total = f"Total for {candidate[1]}"
                    is_vendor = True
                first = vendor_start if is_vendor else candidate_start
                group = result.rows[first:]
                if not candidate or not group or _purchase_totals(group) != amounts:
                    raise UnreadableSchedule(
                        f"B2B group subtotal disagrees with rows on page {page}"
                    )
                if not is_vendor:
                    candidate = None
                vendor = last_row = None
            elif value.lower().startswith("total of itemized"):
                if printed is not None:
                    raise UnreadableSchedule("Multiple B2B itemized totals")
                _, printed = _amounts(value)
                candidate = vendor = last_row = None
            elif value.lower().startswith("total of non-itemized"):
                if result.non_itemized is not None:
                    raise UnreadableSchedule("Multiple B2B non-itemized totals")
                _, result.non_itemized = _amounts(value)
                last_row = None
            elif value.lower().startswith("totals"):
                if grand_total is not None:
                    raise UnreadableSchedule("Multiple B2B schedule totals")
                _, grand_total = _amounts(value)
                candidate = vendor = last_row = None
            elif AMOUNTS.search(" " + value):
                raise UnreadableSchedule(f"Unrecognized amount on page {page}")
            elif value.lower().startswith("date "):
                # A column heading can repeat when a table crosses a page,
                # but another table on this page must identify its own vendor.
                if (
                    vendor
                    and len(result.rows) > vendor_start
                    and result.rows[-1].page == page
                ):
                    raise UnreadableSchedule(
                        f"Repeated table without a vendor on page {page}"
                    )
                if label := re.search(r"\bPurpose of expenditure\b", line, re.I):
                    purpose_column = label.start()
                last_row = None
            elif value.lower().startswith(
                (
                    "total ",
                    "paid ",
                    "page ",
                    "schedule ",
                    "ngp ",
                    "campaign finance reporter",
                )
            ):
                last_row = None
            elif re.search(r"XSD Version:|Printed \d{1,2}/", value) or re.fullmatch(
                r"\d+\s+of\s+\d+", value, re.I
            ):
                last_row = None
            else:
                if (
                    last_row
                    and purpose_column is not None
                    and indent == purpose_column
                    and not LOCALITY.fullmatch(value)
                ):
                    last_row.purpose += " " + value
                elif candidate or vendor or purpose_column is not None:
                    # An unclassified line can begin another party's group.
                    # Only a dated row's aligned purpose text can carry on.
                    candidate = vendor = last_row = None
    if result.schedule:
        if printed != _purchase_totals(result.rows):
            raise UnreadableSchedule(
                "Itemized rows differ from the printed schedule total"
            )
        accounted = printed
        if result.non_itemized is not None:
            accounted = tuple(
                a + b for a, b in zip(printed, result.non_itemized, strict=True)
            )
        if grand_total is not None and grand_total != accounted:
            raise UnreadableSchedule(
                "B2B schedule total disagrees with itemized and non-itemized amounts"
            )
    # A missing or unreadable section is never a verified zero. Modern reports
    # print line 7B on their financial summary even when they omit a zero schedule.
    summaries = [
        line
        for page_text in pages[:5]
        for line in page_text.splitlines()
        if SUMMARY.search(line)
    ]
    if len(summaries) > 1:
        raise UnreadableSchedule("Multiple summary lines for 7B")
    if summaries:
        _, summary_amounts = _amounts(summaries[0])
        if not result.schedule and any(summary_amounts):
            raise UnreadableSchedule(
                "Cover reports approved spending but the schedule is missing"
            )
        if result.schedule and accounted != summary_amounts:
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
    except Exception as exc:
        # Only the third-party reader is isolated. Malformed files can raise
        # built-in exceptions during lazy page extraction as well as opening.
        raise UnreadableSchedule("The original PDF could not be read") from exc
    return parse_pages(
        pages, digest=hashlib.sha256(body).hexdigest(), payer=payer, year=year
    )
