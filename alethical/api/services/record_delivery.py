"""Read back samples through the public API used by the two sites.

The signed-out bill cards, legacy bill directory and public committee records
use these routes. Account-gated research reads are outside this sample. A pass
cannot establish source completeness, UI visibility or time from publication.
"""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
import json
import logging
import re
from threading import get_ident
from time import monotonic

import httpx
from sqlalchemy import func, select, true, tuple_

from alethical.api.services.committee_notices import latest_notice_copy
from alethical.api.services.legislative_sessions import (
    current_legislature_scope,
    legislature_scope_for,
)
from alethical.db import models as m
from alethical.pipeline.campaign_finance_filings import live_filings_snapshot
from alethical.pipeline.campaign_finance_notices import NOTICE_WINDOWS

API = "https://api.alethical.com/api/v1"
MAX_BYTES = 2 * 1024 * 1024
GRACE = timedelta(minutes=15)
CARD_SIZE = 10
DIRECTORY_SIZE = 20
CARD_PAGE = f"limit={CARD_SIZE}&offset=0"
DIRECTORY_PAGE = f"limit={DIRECTORY_SIZE}&offset=0&view=directory&include=file_type%2Cfile_number%2Clatest_action_at"


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _bill_record(row, *, directory):
    return (
        isinstance(row, dict)
        and _text(row.get("id"))
        and row.get("file_type") in ("HF", "SF")
        and type(row.get("file_number")) is int
        and row["file_number"] > 0
        and (
            type(row.get("summary_available")) is bool
            if directory
            else isinstance(row.get("title"), str)
        )
    )


def _notice_record(row):
    return (
        isinstance(row, dict)
        and all(
            _text(row.get(key))
            for key in ("contributor", "contribution_date", "pdf_url", "status")
        )
        and (_text(row.get("amount")) or type(row.get("amount")) in (int, float))
    )


@dataclass(frozen=True)
class Probe:
    name: str
    path: str
    key: str
    expected: dict
    minimum: int = 0
    page_size: int | None = None

    def matches(self, body: dict) -> bool:
        if not isinstance(body, dict):
            return False
        data = body.get("data")
        if self.key in {"bills", "directory"}:
            page = body.get("page")
            count = page.get("total") if isinstance(page, dict) else None
            if (
                type(count) is not int
                or count < self.minimum
                or not isinstance(data, list)
            ):
                return False
            if self.page_size is not None and len(data) != min(self.page_size, count):
                return False
            if count == 0:
                return not data and not self.expected
            if not all(
                _bill_record(row, directory=self.key == "directory") for row in data
            ):
                return False
            rows = data
        elif not isinstance(data, dict):
            return False
        elif self.key == "filings":
            if data.get("state") != "reported" or not isinstance(
                data.get("filings"), list
            ):
                return False
            rows = data["filings"]
        else:
            windows = data.get("windows")
            if data.get("state") != "listed" or not isinstance(windows, list):
                return False
            rows = [
                row
                for w in windows
                if isinstance(w, dict)
                and all(_text(w.get(key)) for key in ("key", "label", "start", "end"))
                and isinstance(w.get("notices"), list)
                for row in w["notices"]
                if _notice_record(row)
            ]
        return any(
            isinstance(row, dict)
            and all(
                key in row and type(row[key]) is type(value) and row[key] == value
                for key, value in self.expected.items()
            )
            for row in rows
        )


def bill_probes(db, cutoff):
    scope = current_legislature_scope(db)
    bill = m.Bill
    held = (bill.session_id.in_(scope.ids), bill.created_at <= cutoff)
    total, primary_total = db.execute(
        select(
            func.count(),
            func.count().filter(bill.session_id == scope.primary.id),
        )
        .select_from(bill)
        .where(*held)
    ).one()
    yield Probe(
        "bill-list",
        f"/bills?{CARD_PAGE}&scope=legislature&sort=progress",
        "bills",
        {},
        total,
        page_size=CARD_SIZE,
    )
    # The legacy .ai list defaults to the regular session. Its empty 2027
    # first page can be correct even when another session holds bills.
    yield Probe(
        "bill-directory",
        f"/bills?{DIRECTORY_PAGE}",
        "directory",
        {},
        primary_total,
        page_size=DIRECTORY_SIZE,
    )
    # Between the term change and the first filing, still exercise the
    # prior Legislature link instead of accepting only empty responses.
    previous = not total
    if previous:
        term = m.LegislativeSession
        prior = db.scalar(
            select(term)
            .join(bill, bill.session_id == term.id)
            .where(
                term.jurisdiction_id == scope.primary.jurisdiction_id,
                term.session_number < scope.primary.session_number,
                bill.created_at <= cutoff,
            )
            .order_by(term.session_number.desc(), term.year_start.desc(), term.slug)
            .limit(1)
        )
        if prior is None:
            return
        scope = legislature_scope_for(db, prior)
        held = (bill.session_id.in_(scope.ids), bill.created_at <= cutoff)
    # Check the newest addition and a bill without a summary. A correct count
    # alone cannot prove either one is searchable.
    seen = set()
    for condition in (true(), bill.has_current_summary.is_(False)):
        row = db.execute(
            select(bill.bill_key, bill.file_type, bill.file_number, bill.session_id)
            .where(*held, condition)
            .order_by(bill.created_at.desc(), bill.bill_key)
            .limit(1)
        ).first()
        if not row or row.bill_key in seen:
            continue
        seen.add(row.bill_key)
        number = f"{row.file_type}{row.file_number}"
        if not re.fullmatch(r"[HS]F[0-9]{1,7}", number):
            raise ValueError("Unexpected bill number")
        expected = {
            "id": row.bill_key,
            "file_type": row.file_type,
            "file_number": row.file_number,
        }
        session = scope.by_id(row.session_id)
        if not isinstance(session, m.LegislativeSession):
            raise ValueError("Missing session")
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", session.slug):
            raise ValueError("Unexpected session")
        selected = f"session={session.slug}" if previous else "scope=legislature"
        yield Probe(
            "bill-search",
            f"/bills?{CARD_PAGE}&q={number}&{selected}&sort=relevance",
            "bills",
            expected,
            1,
            page_size=CARD_SIZE,
        )
        yield Probe(
            "bill-directory",
            f"/bills?{DIRECTORY_PAGE}&q={number}&session={session.slug}",
            "directory",
            expected,
            1,
            page_size=DIRECTORY_SIZE,
        )


def _committee(registration):
    if not re.fullmatch(r"[0-9]{1,20}", registration):
        raise ValueError("Unexpected registration")
    return f"/committees/{registration}"


def notice_probes(db, cutoff):
    notice = m.CampaignFinanceContributionNotice
    copy = latest_notice_copy(db)
    if copy is None:
        return
    periods = [
        (year, window.board_period)
        for year in copy.covered_years
        for window in NOTICE_WINDOWS.get(year, ())
    ]
    if not periods:
        return
    # Probe only rows that the public route can put in a window and the
    # browser can draw. No row is expected in a year with no defined window.
    row = db.execute(
        select(
            notice.id,
            notice.registration_number,
            notice.filing_year,
            notice.contribution_date,
            notice.amendment_index,
        )
        .where(
            tuple_(notice.filing_year, notice.notice_period).in_(periods),
            notice.special_election.is_(False),
            notice.filer_kind != m.CampaignFinanceFilerKind.party_unit,
            notice.parse_error.is_(None),
            notice.document_hash.is_not(None),
            notice.contributor_name.is_not(None),
            notice.contribution_date.is_not(None),
            notice.amount.is_not(None),
            notice.first_listed_at <= cutoff,
            func.coalesce(notice.fetched_at, notice.first_listed_at) <= cutoff,
        )
        .order_by(notice.first_listed_at.desc(), notice.id)
        .limit(1)
    ).first()
    if row:
        path = _committee(row.registration_number) + f"/notices?year={row.filing_year}"
        yield Probe(
            "notice-page",
            path,
            "notices",
            {
                "id": str(row.id),
                "amended": (row.amendment_index or 0) > 0,
                "contribution_date": row.contribution_date.isoformat(),
            },
        )


def filing_probes(db, cutoff):
    snapshot = live_filings_snapshot(db)
    if snapshot is None or snapshot.status != m.CampaignFinanceSnapshotStatus.loaded:
        raise ValueError("No accepted filing snapshot")
    if snapshot.fetch_completed_at > cutoff:
        return
    report = m.CampaignFinanceFilingReport
    filer = m.CampaignFinanceFiler
    row = db.scalar(
        select(report)
        .join(
            filer,
            (filer.snapshot_id == report.snapshot_id)
            & (filer.registration_number == report.registration_number),
        )
        .where(report.snapshot_id == snapshot.id, report.effective_amendment_index >= 0)
        # The public committee list puts an undated but genuinely filed report
        # at its period end. Pick a row that belongs on that first page.
        .order_by(
            func.coalesce(report.filed_date, report.cut_off_date).desc().nulls_last(),
            report.filing_year.desc(),
            report.row_number,
        )
        .limit(1)
    )
    if not row:
        raise ValueError("No accepted filing")
    yield Probe(
        "filing-page",
        _committee(row.registration_number) + "/filings?limit=20",
        "filings",
        {
            "registration_number": row.registration_number,
            "filing_year": row.filing_year,
            "report_type": row.report_type,
            "report_name": row.report_name,
            "period_end": row.cut_off_date.isoformat() if row.cut_off_date else None,
            "special_election": row.special_election,
            "effective_amendment_index": row.effective_amendment_index,
            "filed_date": row.filed_date.isoformat() if row.filed_date else None,
        },
    )


@contextmanager
def _without_httpx_request_logs():
    # HTTPX logs the request URL at INFO by default. Skip those messages in
    # this thread only so committee paths never reach the process log.
    logger = logging.getLogger("httpx")
    thread = get_ident()

    def other_thread(record):
        return record.thread != thread

    logger.addFilter(other_thread)
    try:
        yield
    finally:
        logger.removeFilter(other_thread)


def check(client, probe):
    with _without_httpx_request_logs():
        return _check_response(client, probe)


def _check_response(client, probe):
    for _ in range(2):
        end = monotonic() + 5
        try:
            with client.stream(
                "GET",
                API + probe.path,
                headers={"Accept-Encoding": "identity"},
                follow_redirects=False,
            ) as response:
                if (
                    response.status_code != 200
                    or response.headers.get("Content-Encoding", "identity").lower()
                    != "identity"
                ):
                    continue
                body = bytearray()
                for chunk in response.iter_bytes(chunk_size=32768):
                    if len(body) + len(chunk) > MAX_BYTES or monotonic() > end:
                        break
                    body.extend(chunk)
                else:
                    if probe.matches(json.loads(body)):
                        return True
        except (httpx.HTTPError, ValueError, TypeError, RecursionError):
            pass
    return False


def delivery_problems(engine, families, now: datetime):
    """Close each read before networking. Do not export IDs, exceptions or response bodies."""
    from sqlalchemy.orm import Session
    from sqlalchemy import text

    failed = set()
    deadline = monotonic() + 45
    with httpx.Client(timeout=5, follow_redirects=False, trust_env=False) as client:
        for family, kind, build in (
            ("legislative", "bill-sample", bill_probes),
            ("campaign", "filing-sample", filing_probes),
            ("notices", "notice-sample", notice_probes),
        ):
            if family not in families:
                continue
            if monotonic() >= deadline:
                failed.add("delivery-unavailable")
                break
            try:
                with Session(engine) as db:
                    db.execute(text("SET TRANSACTION READ ONLY"))
                    db.execute(text("SET LOCAL statement_timeout = '5s'"))
                    probes = list(build(db, now - GRACE))
                for probe in probes:
                    if monotonic() >= deadline:
                        return sorted(failed | {"delivery-unavailable"})
                    if not check(client, probe):
                        failed.add(probe.name)
            except Exception:
                failed.add(kind)
    return sorted(failed)
