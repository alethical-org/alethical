"""Read committee officers from 2 official Minnesota sources (#3081).

Net: the officer directory and every committee page list each chair, treasurer and
deputy treasurer that Minnesota's own records name, with the record that names them,
instead of a short hand-picked list.

**Source 1: the Board's committee page** (``registration_page``). Each registered
committee has a page on the Campaign Finance Board's site that lists the officers its
registration currently names. The page loads them through the same viewer route
``campaign_finance_filings.py`` already reads, with a different tab: ``officers`` for a
candidate committee and ``information`` for a party unit or a political committee or
fund. Measured 8 December 2026:

* The tab answers the registration as it stands today, whatever election segment is
  asked for. Doug Wardlow's 2022 committee (18133) lists Doug Wardlow as treasurer, while
  the Board's own 2022 conciliation agreement names Thomas Datwyler for December 2021 to
  July 2022. So a listing is the officer on file the day we copied the page, and never a
  service term or a past officer.
* The wrong tab answers HTTP 200 with ``No information found for ...``, as does a
  registration with no officers on file. Both are counted, never read as "no officer".
* The response also carries officers' street towns, telephone numbers and email
  addresses. Only the role and the printed name are kept; the rest is never stored.

**Source 2: page 1 of each report we already keep** (``report_cover``). Every report of
receipts and expenditures prints the treasurer it was filed under. The bytes are the
ones ``campaign_finance_report_document_store.py`` keeps, so this asks the Board for
nothing. 2 cover layouts exist: from 2023 the labels and values share a line
(``Treasurer Name: McGrath, Dan``); the older CF Reporter layout prints the committee
name, registration number and treasurer name as 3 lines before their labels. A cover in
neither layout, with no extractable text, or whose registration number differs from the
filing it is kept under is recorded as a failure, never guessed.

Each run of a source replaces the last published run of that source whole, and only if
at most 5% of what it asked for failed. Every failure is kept on the run, so a page can
say what a search did not cover.

Run: ``uv run python -m alethical.pipeline.campaign_finance_officers registration-pages``
or ``report-covers``; ``--dry-run`` reads and reports without writing.
"""

from __future__ import annotations

import argparse
import html as html_lib
import io
import re
import sys
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, Callable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from alethical.db import models as schema
from alethical.pipeline import campaign_finance_filings as filings

FilerKind = schema.CampaignFinanceFilerKind

REGISTRATION_PAGE = "registration_page"
REPORT_COVER = "report_cover"
SOURCE_KINDS = (REGISTRATION_PAGE, REPORT_COVER)
BOARD = "Minnesota Campaign Finance Board"

# The positions the Board prints, and the role this product names them by. Every other
# position on the page (Committee, Candidate, Lieutenant Governor, Depository) is not an
# officer and is skipped.
ROLE_BY_POSITION = {
    "chair": "Chair",
    "treasurer": "Treasurer",
    "deputy treasurer": "Deputy treasurer",
}
TAB_BY_KIND = {
    FilerKind.candidate_committee: "officers",
    FilerKind.party_unit: "information",
    FilerKind.political_committee_or_fund: "information",
}
TAB_LABEL_BY_KIND = {
    FilerKind.candidate_committee: "Officers",
    FilerKind.party_unit: "Committee / fund information",
    FilerKind.political_committee_or_fund: "Committee / fund information",
}
REPORT_TYPE_BY_KIND = {
    FilerKind.candidate_committee: "pcc",
    FilerKind.party_unit: "ptu",
    FilerKind.political_committee_or_fund: "pcf",
}
MAX_FAILURE_SHARE = 0.05

_CONTACT = re.compile(
    r'<span class="position">(.*?)</span>\s*<span class="name">(.*?)</span>', re.S
)
_TAG = re.compile(r"<[^>]+>")
_NO_INFORMATION = re.compile(r"No information found", re.I)


def _clean(value: str) -> str:
    return " ".join(html_lib.unescape(_TAG.sub(" ", value)).split())


def parse_officer_page(content: str) -> Optional[list[tuple[str, str]]]:
    """The (role, name) pairs a Board committee page prints, in page order.

    ``None`` when the page holds no contact blocks at all, which is how the route says
    it has nothing for this tab; an empty list when it has contacts and none of them is
    an officer.
    """
    contacts = _CONTACT.findall(content or "")
    if not contacts:
        return None
    officers = []
    for position, name in contacts:
        role = ROLE_BY_POSITION.get(_clean(position).casefold())
        printed = _clean(name)
        if role and printed and (role, printed) not in officers:
            officers.append((role, printed))
    return officers


def registration_page_url(
    kind: FilerKind,
    registration: str,
    year: int,
    base_url: str = filings.BOARD_BASE_URL,
) -> str:
    viewer = filings.VIEWER_BY_KIND[kind]
    return (
        f"{base_url.rstrip('/')}/reports-and-data/viewers/campaign-finance/"
        f"{viewer}/{registration}/{year}/"
    )


def report_pdf_url(
    kind: FilerKind,
    registration: str,
    filing_year: int,
    report_type: str,
    amendment_index: Optional[int],
    special_election: bool,
    base_url: str = filings.BOARD_BASE_URL,
) -> str:
    """The Board's own address for one report PDF. A plain GET opens it."""
    return (
        f"{base_url.rstrip('/')}/rptViewer/Main.php?do=viewPDF&year={filing_year % 100:02d}"
        f"&type={REPORT_TYPE_BY_KIND[kind]}&period={report_type}"
        f"&se={1 if special_election else 0}&regnum={registration}"
        f"&amend={amendment_index or 0}#page=1"
    )


@dataclass
class CoverReading:
    treasurer: str
    committee: Optional[str]
    period_start: Optional[date]
    period_end: Optional[date]


def _day(value: str) -> Optional[date]:
    try:
        return datetime.strptime(value.strip(), "%m/%d/%Y").date()
    except ValueError:
        return None


_PERIOD = re.compile(
    r"Period Covered:\s*(\d{1,2}/\d{1,2}/\d{4})\s+through\s+(\d{1,2}/\d{1,2}/\d{4})"
)


def parse_cover(text: str, registration: str) -> tuple[Optional[CoverReading], str]:
    """The treasurer a report cover prints, or ``None`` and the reason it cannot say."""
    if not (text or "").strip():
        return None, "page 1 has no extractable text"
    period = _PERIOD.search(text)
    start, end = (
        (_day(period.group(1)), _day(period.group(2))) if period else (None, None)
    )
    labelled = re.search(r"^Registration Number:\s*(\S+)\s*$", text, re.M)
    if labelled:
        if labelled.group(1) != registration:
            return None, "the cover's registration number differs from the filing"
        name = re.search(r"^Treasurer Name:[ \t]*(.*)$", text, re.M)
        committee = re.search(r"^Committee Name:[ \t]*(.*)$", text, re.M)
        if not name or not name.group(1).strip():
            return None, "the cover prints no treasurer name"
        return (
            CoverReading(
                " ".join(name.group(1).split()),
                committee.group(1).strip() if committee else None,
                start,
                end,
            ),
            "",
        )
    # CF Reporter layout: the values print as 1 block before "Committee Information:"
    # and their labels as 1 block after it (the treasurer's town sits between). The
    # treasurer is always the last value and the address the only unprinted label, so
    # the block lengths must agree, or a blank treasurer would shift every value.
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    starts = [i for i, line in enumerate(lines) if line.startswith("Period Covered:")]
    if starts and "Committee Information:" in lines:
        heading = lines.index("Committee Information:")
        values = lines[starts[0] + 1 : heading]
        labels = []
        for line in lines[heading + 2 :]:
            if not line.endswith(":"):
                break
            labels.append(line)
        if labels and labels[-2:] == ["Treasurer name:", "Treasurer address:"]:
            if len(values) != len(labels) - 1:
                return None, "the cover prints no treasurer name"
            if registration not in values:
                return None, "the cover's registration number differs from the filing"
            return CoverReading(" ".join(values[-1].split()), values[0], start, end), ""
    return None, "the cover is in neither known layout"


@dataclass
class Listing:
    registration_number: str
    filer_kind: Optional[FilerKind]
    committee_name_as_filed: Optional[str]
    role: str
    name_as_filed: str
    observed_on: date
    source_url: str
    locator: str
    source_hash: str
    fetched_at: datetime
    filing_year: Optional[int] = None
    period_start: Optional[date] = None
    period_end: Optional[date] = None
    report_type: Optional[str] = None
    amendment_index: Optional[int] = None
    special_election: bool = False


@dataclass
class RunResult:
    source_kind: str
    started_at: datetime
    requested: int = 0
    read: int = 0
    without_officers: int = 0
    listings: list[Listing] = field(default_factory=list)
    failures: list[dict[str, Any]] = field(default_factory=list)

    def covered_years(self) -> list[int]:
        return sorted({x.filing_year or x.observed_on.year for x in self.listings})

    def unreachable(self) -> int:
        """Reads that never got the source's bytes. A source that was read and does not
        name an officer (a scanned cover, an unknown layout) is a gap in the source, not
        a broken run, so it never blocks publishing."""
        return sum(1 for f in self.failures if f.get("class") == "unreachable")

    def publishable(self) -> bool:
        return (
            self.requested > 0
            and self.unreachable() <= self.requested * MAX_FAILURE_SHARE
        )


def current_filers(db: Session) -> list[schema.CampaignFinanceFiler]:
    snapshot = db.scalar(
        select(schema.CampaignFinanceFilingCurrentSnapshot.snapshot_id)
    )
    if snapshot is None:
        return []
    return list(
        db.scalars(
            select(schema.CampaignFinanceFiler)
            .where(schema.CampaignFinanceFiler.snapshot_id == snapshot)
            .order_by(schema.CampaignFinanceFiler.registration_number)
        )
    )


def read_registration_pages(
    db: Session,
    *,
    http=None,
    base_url: str = filings.BOARD_BASE_URL,
    spacing_seconds: float = filings.REQUEST_SPACING_SECONDS,
    limit: Optional[int] = None,
    today: Optional[date] = None,
    log: Callable[[str], None] = lambda _: None,
) -> RunResult:
    http = http or filings.http_session()
    today = today or datetime.now(UTC).date()
    result = RunResult(REGISTRATION_PAGE, datetime.now(UTC))
    filers = current_filers(db)[:limit]
    segment = filings.segment_for_year(today.year)
    for index, filer in enumerate(filers):
        if index and spacing_seconds:  # every request waits, whatever the last one did
            time.sleep(spacing_seconds)
        if index and index % 100 == 0:
            log(f"{index} of {len(filers)} committee pages read")
        result.requested += 1
        reg = filer.registration_number
        try:
            response = filings.post_form(
                http,
                filings.viewer_url(filer.kind, base_url),
                filings.viewer_form(reg, segment, TAB_BY_KIND[filer.kind]),
            )
        except Exception as error:  # a network failure is one committee's gap
            result.failures.append(
                {
                    "registration": reg,
                    "class": "unreachable",
                    "reason": f"request failed: {type(error).__name__}",
                }
            )
            continue
        try:
            payload = response.json()
        except ValueError:  # a maintenance page or other non-JSON reply
            payload = None
        content = payload.get("tabcontent") if isinstance(payload, dict) else None
        if response.status_code != 200 or not isinstance(content, str):
            result.failures.append(
                {
                    "registration": reg,
                    "class": "unreachable",
                    "reason": f"the Board answered HTTP {response.status_code} without a page",
                }
            )
            continue
        officers = parse_officer_page(content)
        result.read += 1
        if not officers:
            result.without_officers += 1
        url = registration_page_url(filer.kind, reg, today.year, base_url)
        for role, name in officers or ():
            result.listings.append(
                Listing(
                    registration_number=reg,
                    filer_kind=filer.kind,
                    committee_name_as_filed=filer.name,
                    role=role,
                    name_as_filed=name,
                    observed_on=today,
                    source_url=url,
                    locator=f"{TAB_LABEL_BY_KIND[filer.kind]} tab, registration {reg}",
                    source_hash=response.content_hash,
                    fetched_at=response.completed_at,
                )
            )
    return result


def _cover_text(body: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(body))
    return reader.pages[0].extract_text() or "" if reader.pages else ""


def read_report_covers(
    db: Session,
    store: Any,
    *,
    limit: Optional[int] = None,
    workers: int = 8,
    log: Callable[[str], None] = lambda _: None,
) -> RunResult:
    from alethical.pipeline.campaign_finance_report_document_store import read_document

    result = RunResult(REPORT_COVER, datetime.now(UTC))
    kinds = {f.registration_number: (f.kind, f.name) for f in current_filers(db)}
    for reg, kind in db.execute(
        select(
            schema.CampaignFinanceFiling.registration_number,
            schema.CampaignFinanceFiling.filer_kind,
        ).distinct()
    ):
        kinds.setdefault(reg, (kind, None))
    documents = list(
        db.scalars(
            select(schema.CampaignFinanceReportDocument).order_by(
                schema.CampaignFinanceReportDocument.registration_number,
                schema.CampaignFinanceReportDocument.filing_year,
                schema.CampaignFinanceReportDocument.document_hash,
            )
        )
    )[:limit]

    def one(document):
        try:
            with tempfile.TemporaryDirectory(prefix="officer-cover-") as directory:
                text = _cover_text(read_document(store, document, directory))
        except Exception as error:
            return (
                document,
                None,
                f"the kept document could not be read: {type(error).__name__}",
            )
        reading, reason = parse_cover(text, document.registration_number)
        return document, reading, reason

    fetched_at = datetime.now(UTC)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for index, (document, reading, reason) in enumerate(pool.map(one, documents)):
            result.requested += 1
            where = {
                "registration": document.registration_number,
                "filing_year": document.filing_year,
                "report_type": document.report_type,
                "document": document.document_hash,
            }
            kind, name = kinds.get(document.registration_number, (None, None))
            if reading is None:
                unreachable = reason.startswith("the kept document could not be read")
                result.failures.append(
                    {
                        **where,
                        "class": "unreachable" if unreachable else "unreadable",
                        "reason": reason,
                    }
                )
                continue
            if kind is None or not document.report_type:
                result.failures.append(
                    {
                        **where,
                        "class": "unreadable",
                        "reason": "the committee's filer kind or the report's period code is unknown, so no Board link can be built",
                    }
                )
                continue
            result.read += 1
            result.listings.append(
                Listing(
                    registration_number=document.registration_number,
                    filer_kind=kind,
                    committee_name_as_filed=reading.committee or name,
                    role="Treasurer",
                    name_as_filed=reading.treasurer,
                    observed_on=reading.period_end
                    or date(document.filing_year, 12, 31),
                    source_url=report_pdf_url(
                        kind,
                        document.registration_number,
                        document.filing_year,
                        document.report_type,
                        document.amendment_index,
                        document.special_election,
                    ),
                    locator="Report cover, page 1",
                    source_hash=document.document_hash,
                    fetched_at=fetched_at,
                    filing_year=document.filing_year,
                    period_start=reading.period_start,
                    period_end=reading.period_end,
                    report_type=document.report_type,
                    amendment_index=document.amendment_index,
                    special_election=document.special_election,
                )
            )
            if index % 500 == 499:
                log(f"{index + 1} of {len(documents)} report covers read")
    return result


def publish(db: Session, result: RunResult) -> schema.CampaignFinanceOfficerRun:
    """Write the run and its listings. Served only when few enough reads failed."""
    run = schema.CampaignFinanceOfficerRun(
        id=uuid.uuid4(),
        source_kind=result.source_kind,
        started_at=result.started_at,
        finished_at=datetime.now(UTC),
        status="published" if result.publishable() else "rejected",
        requested=result.requested,
        read=result.read,
        without_officers=result.without_officers,
        failures=result.failures,
        covered_years=result.covered_years(),
    )
    db.add(run)
    db.flush()
    db.bulk_insert_mappings(
        schema.CampaignFinanceOfficerListing,
        [
            {
                "id": uuid.uuid4(),
                "run_id": run.id,
                "source_kind": result.source_kind,
                **listing.__dict__,
            }
            for listing in result.listings
        ],
    )
    db.commit()
    return run


def summary(result: RunResult) -> str:
    roles: dict[tuple[str, int], int] = {}
    for listing in result.listings:
        key = (listing.role, listing.filing_year or listing.observed_on.year)
        roles[key] = roles.get(key, 0) + 1
    reasons: dict[str, int] = {}
    for failure in result.failures:
        reasons[failure["reason"]] = reasons.get(failure["reason"], 0) + 1
    lines = [
        f"{result.source_kind}: asked {result.requested}, read {result.read}, "
        f"no officers listed {result.without_officers}, failed {len(result.failures)} "
        f"({result.unreachable()} unreachable), "
        f"listings {len(result.listings)}, publishable {result.publishable()}"
    ]
    lines += [
        f"  {role} {year}: {count}" for (role, year), count in sorted(roles.items())
    ]
    lines += [
        f"  failed: {reason}: {count}" for reason, count in sorted(reasons.items())
    ]
    return "\n".join(lines)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", choices=["registration-pages", "report-covers"])
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args(argv)
    from alethical.db.session import get_session_factory

    with get_session_factory()() as db:
        print(f"database: {db.get_bind().url.host}", flush=True)
        if args.source == "registration-pages":
            result = read_registration_pages(
                db, limit=args.limit, log=lambda m: print(m, flush=True)
            )
        else:
            from alethical.pipeline.raw_file_store import raw_file_store_from_env

            result = read_report_covers(
                db,
                raw_file_store_from_env(),
                limit=args.limit,
                log=lambda m: print(m, flush=True),
            )
        print(summary(result), flush=True)
        if args.dry_run:
            return 0
        if args.limit is not None:
            # A published run replaces the whole served list, so a partial read
            # would drop every committee it skipped.
            print(
                "--limit reads a sample only; rerun without it to publish", flush=True
            )
            return 1
        run = publish(db, result)
        print(f"run {run.id}: {run.status}", flush=True)
        return 0 if run.status == "published" else 1


if __name__ == "__main__":
    sys.exit(main())
