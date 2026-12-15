"""Check for a verified copy of the latest scheduled campaign report release."""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from alethical.db import models
from alethical.pipeline.campaign_finance_filing_calendars import CALENDARS

MINNESOTA = ZoneInfo("America/Chicago")
BOARD_CALENDARS = "https://cfb.mn.gov/reports/"
REVIEW_STATUS = "review_required"
# Discovery, a runner start and a full accepted totals load are separate.
LOAD_BUDGET = timedelta(hours=5, minutes=30)

# Match the names on the calendars and in the Board's report catalogue. The
# catalogue's type letters have changed meaning and vary by filer in the same year.
REPORT_NAMES = (
    ("pre-primary", re.compile(r"\bpre[\s_-]*prim", re.I)),
    ("pre-general", re.compile(r"\bpre[\s_-]*gen", re.I)),
    ("year-end", re.compile(r"\b(?:year[\s_-]*end|annual report)\b", re.I)),
    ("first", re.compile(r"\b(?:first report|1st quarter)\b", re.I)),
    ("second", re.compile(r"\b(?:second|june) report\b", re.I)),
    ("third", re.compile(r"\bthird report\b", re.I)),
    ("fourth", re.compile(r"\b(?:fourth|september) report\b", re.I)),
    ("fifth", re.compile(r"\bfifth report\b", re.I)),
)


def _report_kind(name: str | None) -> str | None:
    if name:
        return next(
            (kind for kind, pattern in REPORT_NAMES if pattern.search(name)), None
        )
    return None


def _public_at(due: date) -> datetime:
    # Minn. Stat. § 10A.20, subd. 1b. This is the earliest public time, not proof
    # that the Board has published anything at that time.
    return datetime.combine(due + timedelta(days=1), time(8), MINNESOTA)


def _verified_periods(
    db: Session,
    *,
    expected: set[tuple[date, str | None]],
    public_at: datetime,
    now: datetime,
) -> set[date]:
    pointer = models.CampaignFinanceFilingCurrentSnapshot
    snapshot = models.CampaignFinanceFilingSnapshot
    report = models.CampaignFinanceFilingReport
    filer = models.CampaignFinanceFiler
    periods = {period for period, _ in expected}

    # One statement so replacing the current snapshot cannot split the pointer
    # and evidence reads. A catalogue placeholder has no filed-version marker.
    rows = db.execute(
        select(report.cut_off_date, report.report_name)
        .select_from(pointer)
        .join(snapshot, snapshot.id == pointer.snapshot_id)
        .join(report, report.snapshot_id == snapshot.id)
        .join(
            filer,
            (filer.snapshot_id == report.snapshot_id)
            & (filer.registration_number == report.registration_number),
        )
        .where(
            pointer.id.is_(True),
            snapshot.status == models.CampaignFinanceSnapshotStatus.loaded,
            snapshot.fetch_started_at >= public_at,
            snapshot.fetch_completed_at <= now,
            func.coalesce(filer.captured_at, snapshot.fetch_completed_at) >= public_at,
            tuple_(report.filing_year, report.cut_off_date).in_(
                [(period.year, period) for period in sorted(periods)]
            ),
            report.effective_amendment_index >= 0,
            report.special_election.is_(False),
        )
        .distinct()
    )
    verified = set()
    for period, name in rows:
        kind = _report_kind(name)
        if kind is not None and (period, kind) in expected:
            verified.add(period)
    return verified


def _problem(name: str, finding_key: str) -> dict:
    return {
        "name": name,
        "status": REVIEW_STATUS,
        "running": False,
        "overdue": False,
        "source": BOARD_CALENDARS,
        "finding": {
            "finding_key": finding_key,
            "results": [{"source": name, "status": REVIEW_STATUS}],
        },
    }


def expected_report_problems(db: Session, *, now: datetime) -> list[dict]:
    """Check the latest release whose local grace period has elapsed.

    A matching report provides release-level evidence only. A missing match says
    our current copy does not verify the release. It says nothing about the Board's
    current site or any filer's deadline or filing status.
    """
    if now.utcoffset() is None:
        raise ValueError("Expected report checks require a time zone")

    schedule: dict[date, set[tuple[date, str | None]]] = {}
    for entries in CALENDARS.values():
        for entry in entries:
            schedule.setdefault(entry.due_date, set()).add(
                (entry.period_end, _report_kind(entry.report_name))
            )

    problems = []
    # Wait for the first full check after the release, but never wait
    # indefinitely if the job is broken or no runner starts.
    attempt = models.SourceRefreshAttempt
    elapsed = []
    for due in schedule:
        public = _public_at(due)
        if now < public:
            continue
        if now >= public + LOAD_BUDGET or db.scalar(
            select(attempt.id)
            .where(
                attempt.name == "campaign-money",
                attempt.started_at >= public,
                attempt.finished_at <= now,
                attempt.status.in_(("succeeded", "review_required")),
            )
            .limit(1)
        ):
            elapsed.append(due)
    if elapsed:
        latest = max(elapsed)
        expected = schedule[latest]
        verified = _verified_periods(
            db, expected=expected, public_at=_public_at(latest), now=now
        )
        if any(period not in verified for period, _ in expected):
            problems.append(
                _problem(
                    "expected-campaign-release",
                    f"campaign-release-no-verified-copy:{latest}",
                )
            )

    if len(elapsed) == len(schedule):
        problems.append(_problem("campaign-calendar", "campaign-calendar-coverage-gap"))
    return problems
