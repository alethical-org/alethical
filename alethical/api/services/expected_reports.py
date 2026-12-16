"""Check for a verified copy of the latest scheduled campaign report release."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from alethical.db import models
from alethical.pipeline.campaign_finance_filing_calendars import CALENDARS

from alethical.pipeline.campaign_report_release import (
    active_release,
    release_at,
    report_kind,
    RELEASE_PROOF_TARGET,
    TOTALS_TARGET,
)
from alethical.pipeline.record_refresh import RELEASE_JOB


BOARD_CALENDARS = "https://cfb.mn.gov/reports/"
REVIEW_STATUS = "review_required"


def _verified_periods(
    db: Session,
    *,
    expected: set[tuple[date, str | None]],
    public_at: datetime,
    now: datetime,
) -> tuple[set[date], set[date]]:
    pointer = models.CampaignFinanceFilingCurrentSnapshot
    snapshot = models.CampaignFinanceFilingSnapshot
    report = models.CampaignFinanceFilingReport
    totals = models.CampaignFinanceFiling
    filer = models.CampaignFinanceFiler
    periods = {period for period, _ in expected}

    # One statement so replacing the current snapshot cannot split the pointer
    # and evidence reads. A catalogue placeholder has no filed-version marker.
    rows = db.execute(
        select(report.cut_off_date, report.report_name, totals.id.is_not(None))
        .select_from(pointer)
        .join(snapshot, snapshot.id == pointer.snapshot_id)
        .join(report, report.snapshot_id == snapshot.id)
        .join(
            filer,
            (filer.snapshot_id == report.snapshot_id)
            & (filer.registration_number == report.registration_number),
        )
        # A filed report can appear days before the Board updates its
        # figures. Keep the catalogue match even when that summary is absent.
        .outerjoin(
            totals,
            (totals.snapshot_id == report.snapshot_id)
            & (totals.registration_number == report.registration_number)
            & (totals.filing_year == report.filing_year)
            & (totals.reported_through == report.cut_off_date)
            & totals.captured_at.between(public_at, snapshot.fetch_completed_at),
        )
        .where(
            pointer.id.is_(True),
            snapshot.status == models.CampaignFinanceSnapshotStatus.loaded,
            snapshot.fetch_started_at >= public_at,
            snapshot.fetch_completed_at.between(snapshot.fetch_started_at, now),
            func.coalesce(filer.captured_at, snapshot.fetch_completed_at).between(
                public_at, snapshot.fetch_completed_at
            ),
            tuple_(report.filing_year, report.cut_off_date).in_(
                [(period.year, period) for period in sorted(periods)]
            ),
            report.effective_amendment_index >= 0,
            report.special_election.is_(False),
        )
        .distinct()
    )
    verified = set()
    with_totals = set()
    for period, name, covered in rows:
        kind = report_kind(name)
        if kind is not None and (period, kind) in expected:
            verified.add(period)
            if covered:
                with_totals.add(period)
    return verified, with_totals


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
                (entry.period_end, report_kind(entry.report_name))
            )

    problems = []
    # Wait for the first full check after the release, but never wait
    # indefinitely if the job is broken or no runner starts.
    attempt = models.SourceRefreshAttempt
    elapsed = []
    opened = []
    for due in schedule:
        public = release_at(due)
        if now < public:
            continue
        opened.append(due)
        if now >= public + TOTALS_TARGET or db.scalar(
            select(attempt.id)
            .where(
                attempt.name == "campaign-money",
                attempt.started_at >= public,
                attempt.finished_at.between(attempt.started_at, now),
                attempt.status.in_(("succeeded", "review_required")),
            )
            .limit(1)
        ):
            elapsed.append(due)
    if elapsed:
        latest = max(elapsed)
        expected = schedule[latest]
        verified, with_totals = _verified_periods(
            db, expected=expected, public_at=release_at(latest), now=now
        )
        if any(period not in verified for period, _ in expected):
            problems.append(
                _problem(
                    "expected-campaign-release",
                    f"campaign-release-no-verified-copy:{latest}",
                )
            )

        # The short-lived release job can fail to start, expire, or stop
        # after proof. The current copy must still match until the next
        # release opens and can legitimately replace the earlier summary.
        elif (
            latest == max(opened)
            and now >= release_at(latest) + TOTALS_TARGET
            and any(period not in with_totals for period, _ in expected)
        ):
            problems.append(
                _problem(
                    "expected-campaign-totals",
                    f"campaign-release-no-matching-totals:{latest}",
                )
            )

    if len(elapsed) == len(schedule):
        problems.append(_problem("campaign-calendar", "campaign-calendar-coverage-gap"))
    return problems


def publication_problems(db: Session, *, now: datetime) -> list[dict]:
    """Look for a matching public sample even if the job never started.

    Work from the calendar, independently of job state. A stored success on
    another day, a planned start or an accepted dispatch proves no publication.
    """
    release = active_release(now, CALENDARS)
    if (
        not release
        or not release.member_period_end
        or now < release.at + RELEASE_PROOF_TARGET
    ):
        return []
    attempt = models.SourceRefreshAttempt
    findings = db.execute(
        select(attempt.finding, attempt.finished_at)
        .where(
            attempt.name == RELEASE_JOB,
            attempt.started_at >= release.at,
            attempt.finished_at.between(attempt.started_at, now),
            attempt.status.in_(("succeeded", "review_required")),
        )
        .order_by(attempt.started_at.desc())
    )
    for finding, finished in findings:
        if (
            not isinstance(finding, dict)
            or finding.get("release_due") != release.due_date.isoformat()
            or finding.get("release_verified") is not True
        ):
            continue
        try:
            observed = datetime.fromisoformat(finding["release_verified_at"])
        except (KeyError, ValueError, TypeError):
            continue
        if observed.tzinfo is not None and release.at <= observed <= finished:
            return []
    return [
        _problem(
            "campaign-publication",
            f"campaign-publication-unconfirmed:{release.due_date}",
        )
    ]
