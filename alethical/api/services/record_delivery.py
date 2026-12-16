"""Read back samples through the public API used by the two sites.

The signed-out bill cards, legacy bill directory and public committee records
use these routes. Account-gated research reads are outside this sample. A pass
cannot establish source completeness, UI visibility or time from publication.
"""

from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from decimal import Decimal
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

logger = logging.getLogger(__name__)
SITES = {"com": "https://www.alethical.com", "ai": "https://alethical.ai"}
CLOCKS = {
    "bills": "bill_insert",
    "directory": "bill_insert",
    "lookup": "bill_insert",
    "roll": "vote_update",
    "vote": "vote_update",
    "filings": "snapshot_fetch_end",
    "notices": "notice_read",
}
ORIGIN = "https://api.alethical.com"
API = ORIGIN + "/api/v1"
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


def _matches_value(value, expected):
    if isinstance(expected, Decimal):
        return (
            isinstance(value, str)
            and re.fullmatch(r"-?[0-9]{1,16}(?:\.[0-9]{1,2})?", value) is not None
            and Decimal(value) == expected
        )
    return type(value) is type(expected) and value == expected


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
    path: str = field(repr=False)
    key: str
    expected: dict = field(repr=False)
    minimum: int = 0
    page_size: int | None = None
    observed_at: datetime | None = None
    snapshot_id: str | None = field(default=None, repr=False)
    members: dict[str, str] = field(default_factory=dict, repr=False)

    @property
    def site(self) -> str:
        return "ai" if self.key == "directory" or self.name.startswith("ai-") else "com"

    def matches(self, body: object) -> bool:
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
        elif self.key in {"roll", "vote"}:
            rows = data if self.key == "roll" else [data]
            if not isinstance(rows, list) or not self.members:
                return False
            matches = [
                r
                for r in rows
                if isinstance(r, dict) and r.get("id") == self.expected["id"]
            ]
            if len(matches) != 1:
                return False
            records = matches[0].get("records")
            if not isinstance(records, list) or len(records) != len(self.members):
                return False
            if not all(
                isinstance(r, dict) and _text(r.get("legislator_id")) for r in records
            ):
                return False
            if {
                r["legislator_id"]: r.get("vote_value") for r in records
            } != self.members:
                return False
            rows = matches
        elif not isinstance(data, dict):
            return False
        elif self.key == "lookup":
            rows = data.get("bills")
            if not isinstance(rows, list) or not all(
                _bill_record(row, directory=False) for row in rows
            ):
                return False
        elif self.key == "filings":
            if data.get("state") != "reported" or not isinstance(
                data.get("filings"), list
            ):
                return False
            if (
                self.snapshot_id is not None
                and data.get("snapshot_id") != self.snapshot_id
            ):
                return False
            rows = data["filings"]
            if self.name == "recent-filings":
                # The first position and the number of reports matter on /money.
                if len(rows) != self.minimum:
                    return False
                rows = rows[:1]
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
                key in row and _matches_value(row[key], value)
                for key, value in self.expected.items()
            )
            for row in rows
        )


def bill_probes(db, cutoff):
    scope = current_legislature_scope(db)
    primary = scope.primary
    if not isinstance(primary, m.LegislativeSession):
        raise ValueError("Missing primary session")
    bill = m.Bill
    held = (bill.session_id.in_(scope.ids), bill.created_at <= cutoff)
    total, primary_total = db.execute(
        select(
            func.count(),
            func.count().filter(bill.session_id == primary.id),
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
                term.jurisdiction_id == primary.jurisdiction_id,
                term.session_number < primary.session_number,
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
            select(
                bill.bill_key,
                bill.file_type,
                bill.file_number,
                bill.session_id,
                bill.created_at,
            )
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
            observed_at=row.created_at,
        )
        # The current session is omitted from the reader's cache key.
        session_query = (
            ""
            if not previous and session.id == primary.id
            else f"&session={session.slug}"
        )
        yield Probe(
            "bill-directory",
            f"/bills?{DIRECTORY_PAGE}&q={number}{session_query}",
            "directory",
            expected,
            1,
            page_size=DIRECTORY_SIZE,
            observed_at=row.created_at,
        )


def vote_probes(db, cutoff):
    row = db.execute(
        select(m.VoteEvent, m.Bill.bill_key)
        .join(m.Bill, m.Bill.id == m.VoteEvent.bill_id)
        .where(m.VoteEvent.updated_at <= cutoff)
        .order_by(m.VoteEvent.updated_at.desc(), m.VoteEvent.id)
        .limit(1)
    ).first()
    if row is None:
        return
    event, bill_key = row
    if not re.fullmatch(r"[0-9]{2,3}-[0-9]{4}(?:s[0-9]+)?-[HS]F[0-9]{1,7}", bill_key):
        raise ValueError("Unexpected vote bill key")
    members = {str(r.legislator_id): r.vote_value.value for r in event.records}
    expected = {
        "id": str(event.id),
        "motion_text": event.motion_text,
        "official_url": event.official_url,
        "result_text": event.result_text,
        "yes_count": event.yes_count,
        "no_count": event.no_count,
        "absent_count": event.absent_count,
        "present_count": event.present_count,
        "excused_count": event.excused_count,
    }
    yield Probe(
        "bill-roll-call",
        f"/bills/{bill_key}/votes",
        "roll",
        expected,
        observed_at=event.updated_at,
        members=members,
    )
    yield Probe(
        "ai-vote-detail",
        f"/votes/{event.id}",
        "vote",
        {**expected, "bill_id": bill_key},
        observed_at=event.updated_at,
        members=members,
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
            notice.amount,
            notice.contributor_name,
            notice.first_listed_at,
            notice.fetched_at,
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
        .order_by(
            func.greatest(notice.first_listed_at, notice.fetched_at).desc(),
            notice.first_listed_at.desc(),
            notice.id,
        )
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
                "amount": row.amount,
                "contributor": row.contributor_name,
                "amended": (row.amendment_index or 0) > 0,
                "contribution_date": row.contribution_date.isoformat(),
            },
            observed_at=max(row.first_listed_at, row.fetched_at or row.first_listed_at),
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
        # Match the first .com Filings tab request, including its cache key.
        _committee(row.registration_number) + "/filings?limit=100&offset=0",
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
        observed_at=snapshot.fetch_completed_at,
        snapshot_id=str(snapshot.id),
    )

    # Unlike the committee page, the landing excludes open periods.
    from alethical.api.services.campaign_finance_register import recent_filings

    page = recent_filings(db, limit=5, offset=0)
    if page.snapshot_id != snapshot.id or not page.filings:
        raise ValueError("No recent filings sample")
    first = page.filings[0]
    yield Probe(
        "recent-filings",
        "/campaign-finance/filings?limit=5",
        "filings",
        {
            "registration_number": first.registration_number,
            "filing_year": first.filing_year,
            "report_type": first.report_type,
            "report_name": first.report_name,
            "period_end": first.period_end.isoformat() if first.period_end else None,
            "special_election": first.special_election,
            "effective_amendment_index": first.effective_amendment_index,
            "filed_date": first.filed_date.isoformat() if first.filed_date else None,
        },
        minimum=len(page.filings),
        observed_at=snapshot.fetch_completed_at,
        snapshot_id=str(snapshot.id),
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


@dataclass(frozen=True)
class Failure:
    name: str
    reason: str = ""
    # Within-process confirmation only. Never send the address to telemetry.
    path: str = field(default="", repr=False)

    @property
    def operation(self) -> str:
        return f"{self.name}-{self.reason}" if self.reason else self.name

    @property
    def confirmation_delay(self) -> timedelta:
        if self.reason != "content":
            return timedelta(0)
        # The first stale notice request can trigger the background refresh.
        # Wait a fresh-cache interval for that refresh, not the stale maximum.
        return timedelta(
            seconds=300 if self.name in {"notice-page", "ai-notice-page"} else 360
        )


@dataclass
class DeliverySample:
    failures: list[Failure] = field(default_factory=list)
    release_ready: bool = False


def _read_json(
    client: httpx.Client, url: str, *, max_bytes: int, origin: str | None = None
) -> tuple[str | None, object]:
    with _without_httpx_request_logs():
        end = monotonic() + 5
        headers = {"Accept-Encoding": "identity"}
        if origin:
            headers["Origin"] = origin
        try:
            with client.stream(
                "GET",
                url,
                headers=headers,
                follow_redirects=False,
            ) as response:
                if response.status_code != 200:
                    return "http", None
                if (
                    response.headers.get("Content-Encoding", "identity").lower()
                    != "identity"
                ):
                    return "invalid-response", None
                body = bytearray()
                for chunk in response.iter_bytes(chunk_size=32768):
                    if monotonic() > end:
                        return "transport", None
                    if len(body) + len(chunk) > max_bytes:
                        return "invalid-response", None
                    body.extend(chunk)
                data = json.loads(body)
                if origin and response.headers.get(
                    "Access-Control-Allow-Origin"
                ) not in (origin, "*"):
                    return "browser-access", None
                return None, data
        except httpx.HTTPError:
            return "transport", None
        except (ValueError, TypeError, RecursionError):
            return "invalid-response", None


def check(client: httpx.Client, probe: Probe) -> Failure | None:
    # Each browser origin can have a distinct saved response at the edge.
    client.cookies.clear()
    reason, body = _read_json(
        client, API + probe.path, max_bytes=MAX_BYTES, origin=SITES[probe.site]
    )
    if reason is None and probe.matches(body):
        return None
    return Failure(probe.name, reason or "content", probe.path)


def _sample(client, probe, *, started, now):
    failure = check(client, probe)
    if probe.observed_at is not None:
        # The age bounds a successful API observation only. Neither end
        # is a posting timestamp or proof that the page rendered.
        age = (now - probe.observed_at).total_seconds() + monotonic() - started
        if 0 <= age < 3600:
            logger.info(
                "record-read site=%s check=%s result=%s since_%s_seconds=%.1f",
                probe.site,
                probe.name,
                failure.reason if failure else "matched",
                CLOCKS[probe.key],
                age,
            )
    return failure


def _site_probes(probes):
    for probe in probes:
        yield probe
        if probe.name == "notice-page":
            yield replace(probe, name="ai-notice-page")
        elif (
            probe.key == "directory"
            and probe.expected
            and "&session=" not in probe.path
        ):
            # Global search always uses the current regular session.
            number = f"{probe.expected['file_type']}{probe.expected['file_number']}"
            yield replace(
                probe,
                name="ai-bill-lookup",
                key="lookup",
                path=f"/search?q={number}&types=bills&limit=20",
            )


def delivery_problems(
    engine, families, now: datetime, *, expected_release: str | None = None
) -> DeliverySample:
    """Close each read before networking. Do not export IDs, exceptions or response bodies."""
    from sqlalchemy.orm import Session
    from sqlalchemy import text

    sample = DeliverySample()
    started = monotonic()
    deadline = started + 45
    early = []
    with httpx.Client(timeout=5, follow_redirects=False, trust_env=False) as client:
        if expected_release is not None:
            _, body = _read_json(client, ORIGIN + "/version", max_bytes=1024)
            sample.release_ready = (
                isinstance(body, dict) and body.get("commit") == expected_release
            )
        for family, kind, build in (
            ("legislative", "bill-sample", bill_probes),
            ("campaign", "filing-sample", filing_probes),
            ("notices", "notice-sample", notice_probes),
            ("legislative", "vote-sample", vote_probes),
        ):
            if family not in families:
                continue
            if monotonic() >= deadline:
                sample.failures.append(Failure("delivery-unavailable"))
                return sample
            try:
                with Session(engine) as db:
                    db.execute(text("SET TRANSACTION READ ONLY"))
                    db.execute(text("SET LOCAL statement_timeout = '5s'"))
                    probes = list(build(db, now - GRACE))
            except Exception:
                sample.failures.append(Failure(kind))
                continue
            for probe in _site_probes(probes):
                if monotonic() >= deadline:
                    sample.failures.append(Failure("delivery-unavailable"))
                    return sample
                failure = _sample(client, probe, started=started, now=now)
                if failure is not None:
                    sample.failures.append(failure)
            # A single active filing snapshot. A mature one cannot also
            # need an early check. Keep optional work after all alert checks.
            if family != "campaign" or not probes:
                early.append((kind, build))
        for kind, build in early:
            if monotonic() >= deadline:
                return sample
            try:
                with Session(engine) as db:
                    db.execute(text("SET TRANSACTION READ ONLY"))
                    db.execute(text("SET LOCAL statement_timeout = '5s'"))
                    fresh = [
                        p
                        for p in build(db, now)
                        if p.observed_at and now - GRACE < p.observed_at <= now
                    ]
                for probe in _site_probes(fresh):
                    if monotonic() >= deadline:
                        return sample
                    _sample(client, probe, started=started, now=now)
            except Exception:
                logger.warning("record-read check=%s result=early-unavailable", kind)
    return sample
