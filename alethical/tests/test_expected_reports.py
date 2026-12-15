from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from alethical.api.services.expected_reports import expected_report_problems
from alethical.db import models
from alethical.db.session import get_session_factory
from alethical.pipeline.campaign_finance_filing_calendars import (
    CALENDARS,
    CalendarEntry,
    CalendarKey,
)

RELEASE = datetime(2027, 2, 2, 14, tzinfo=UTC)
DEADLINE = RELEASE + timedelta(hours=5, minutes=30)
PERIOD_END = date(2026, 12, 31)


@pytest.fixture
def db(monkeypatch) -> Iterator[Session]:
    # Simulate reaching the final known deadline even after new calendars land.
    for key in list(CALENDARS):
        if key[1] > 2026:
            monkeypatch.delitem(CALENDARS, key)
    with get_session_factory()() as session:
        yield session
        session.rollback()


def _snapshot(
    db: Session,
    when: datetime,
    *,
    status: models.CampaignFinanceSnapshotStatus = models.CampaignFinanceSnapshotStatus.loaded,
    current: bool = True,
    filer_captured_at: datetime | None = None,
) -> models.CampaignFinanceFilingSnapshot:
    snapshot = models.CampaignFinanceFilingSnapshot(
        fetch_started_at=when,
        fetch_completed_at=when + timedelta(minutes=10),
        status=status,
    )
    db.add(snapshot)
    db.flush()
    db.add(
        models.CampaignFinanceFiler(
            snapshot_id=snapshot.id,
            registration_number="11223",
            kind=models.CampaignFinanceFilerKind.candidate_committee,
            name="Campaign Committee",
            captured_at=filer_captured_at,
        )
    )
    if current:
        db.merge(
            models.CampaignFinanceFilingCurrentSnapshot(
                id=True, snapshot_id=snapshot.id
            )
        )
    return snapshot


def _report(
    db: Session,
    snapshot: models.CampaignFinanceFilingSnapshot,
    *,
    number: int = 1,
    name: str = "2026 Year-End Report",
    report_type: str = "YE",
    period_end: date = PERIOD_END,
    year: int = 2026,
    version: int | None = 0,
    special_election: bool = False,
) -> None:
    db.add(
        models.CampaignFinanceFilingReport(
            snapshot_id=snapshot.id,
            row_number=number,
            registration_number="11223",
            filing_year=year,
            report_type=report_type,
            report_name=name,
            cut_off_date=period_end,
            effective_amendment_index=version,
            special_election=special_election,
        )
    )


def _sources(db: Session, now: datetime) -> list[str]:
    db.flush()
    return [
        row["finding"]["results"][0]["source"]
        for row in expected_report_problems(db, now=now)
    ]


def test_february_threshold_uses_minnesota_time_and_keeps_calendar_gap_distinct(
    db: Session,
) -> None:
    october = _snapshot(db, datetime(2026, 10, 27, 13, tzinfo=UTC))
    _report(
        db,
        october,
        name="2026 Pre-General Report",
        report_type="E",
        period_end=date(2026, 10, 19),
    )

    assert _sources(db, RELEASE - timedelta(seconds=1)) == []
    assert _sources(db, RELEASE) == []
    assert _sources(db, DEADLINE - timedelta(seconds=1)) == []

    problems = expected_report_problems(db, now=DEADLINE)
    assert [row["name"] for row in problems] == [
        "expected-campaign-release",
        "campaign-calendar",
    ]
    assert all(row["status"] == "review_required" for row in problems)
    assert all(not row["overdue"] and not row["running"] for row in problems)
    assert "2027-02-01" in problems[0]["finding"]["finding_key"]
    assert all(row["source"].startswith("https://cfb.mn.gov/") for row in problems)


def test_summer_threshold_follows_daylight_saving_time(db: Session) -> None:
    september = _snapshot(db, datetime(2026, 9, 23, 13, tzinfo=UTC))
    _report(
        db,
        september,
        name="2026 September Report",
        report_type="D",
        period_end=date(2026, 9, 15),
    )
    deadline = datetime(2026, 10, 27, 18, 30, tzinfo=UTC)
    assert _sources(db, deadline - timedelta(seconds=1)) == []
    assert _sources(db, deadline) == ["expected-campaign-release"]


def test_only_the_accepted_matching_filed_release_clears_the_alert(db: Session) -> None:
    older = _snapshot(db, RELEASE - timedelta(days=1))
    _report(db, older)
    assert _sources(db, DEADLINE) == ["expected-campaign-release", "campaign-calendar"]

    unpublished = _snapshot(db, RELEASE, current=False)
    _report(db, unpublished)
    assert _sources(db, DEADLINE) == ["expected-campaign-release", "campaign-calendar"]

    staged = _snapshot(
        db,
        RELEASE,
        current=False,
        status=models.CampaignFinanceSnapshotStatus.quarantined,
    )
    _report(db, staged)
    assert _sources(db, DEADLINE) == ["expected-campaign-release", "campaign-calendar"]
    db.merge(
        models.CampaignFinanceFilingCurrentSnapshot(id=True, snapshot_id=staged.id)
    )
    assert _sources(db, DEADLINE) == ["expected-campaign-release", "campaign-calendar"]

    carried = _snapshot(db, RELEASE, filer_captured_at=RELEASE - timedelta(days=1))
    _report(db, carried)
    assert _sources(db, DEADLINE) == ["expected-campaign-release", "campaign-calendar"]

    active = _snapshot(db, RELEASE + timedelta(minutes=1))
    _report(db, active, version=None)
    _report(db, active, number=2, special_election=True)
    _report(db, active, number=3, name="2026 Disclosure Statement", report_type="D")
    _report(db, active, number=4, period_end=date(2026, 10, 19))
    _report(db, active, number=5, year=2025)
    assert _sources(db, DEADLINE) == ["expected-campaign-release", "campaign-calendar"]

    _report(db, active, number=6, version=0)
    assert _sources(db, DEADLINE) == ["campaign-calendar"]

    recovered = _snapshot(db, DEADLINE)
    _report(db, recovered, version=3)
    assert _sources(db, DEADLINE) == ["expected-campaign-release", "campaign-calendar"]
    assert _sources(db, DEADLINE + timedelta(minutes=11)) == ["campaign-calendar"]


def test_a_later_transcribed_calendar_extends_coverage(
    db: Session, monkeypatch
) -> None:
    monkeypatch.setitem(
        CALENDARS,
        (CalendarKey.candidate_not_filing_for_office, 2027),
        (
            CalendarEntry(
                "2027 year-end report of receipts and expenditures",
                date(2027, 1, 1),
                date(2027, 12, 31),
                date(2028, 1, 31),
            ),
        ),
    )
    snapshot = _snapshot(db, RELEASE)
    _report(db, snapshot)
    assert _sources(db, DEADLINE) == []


def test_no_missing_copy_warning_while_first_load_can_still_finish(db):
    from uuid import uuid4

    october = _snapshot(db, datetime(2026, 10, 27, 13, tzinfo=UTC))
    _report(
        db,
        october,
        name="2026 Pre-General Report",
        report_type="E",
        period_end=date(2026, 10, 19),
    )
    assert _sources(db, RELEASE + timedelta(minutes=15)) == []
    db.add(
        models.SourceRefreshAttempt(
            id=uuid4(),
            name="campaign-money",
            started_at=RELEASE,
            finished_at=RELEASE + timedelta(minutes=30),
            status="succeeded",
        )
    )
    assert _sources(db, RELEASE + timedelta(minutes=31)) == [
        "expected-campaign-release",
        "campaign-calendar",
    ]
