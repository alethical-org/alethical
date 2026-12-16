"""Exercise the release clock, source proof, actual durable job and totals planner."""

from datetime import UTC, date, datetime, timedelta
from unittest.mock import Mock

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from alethical.db import models as m
from alethical.db.session import get_engine
from alethical.pipeline import campaign_finance_filings as filings
from alethical.pipeline import campaign_finance_refresh as refresh
from alethical.pipeline import campaign_report_release as rule
from alethical.pipeline import record_refresh as runner
from alethical.tests.test_campaign_finance_filings import board as board
from scripts import check_campaign_report_release as script

START = datetime(2027, 2, 2, 14, tzinfo=UTC)
PERIOD = date(2026, 12, 31)
MIN = timedelta(minutes=1)
COMMITTEE = rule.Committee("11223", filings.FilerKind.candidate_committee)


def _release(now):
    release = rule.active_release(now)
    assert release
    return release


def response(
    *,
    version=0,
    name="2026 Year-End Report",
    period=PERIOD,
    summary=PERIOD,
    special=False,
    year=2026,
    number="11223",
):
    report = filings.CatalogueReport(
        registration_number=number,
        filing_year=year,
        report_type="X",
        report_name=name,
        cut_off_date=period,
        special_election=special,
        effective_amendment_index=version,
        amendment_count=1,
        termination_date=None,
    )
    tab = filings.FinancialTab(years={2026: filings.YearFigures(2026, "2026", summary)})
    return [report], tab


def turn(now=START, state=None, **kwargs):
    return rule.check(
        _release(now),
        state or {},
        now=now,
        committees=[COMMITTEE],
        members_published=0,
        probe=lambda *_: response(**kwargs),
    )


def test_schedule_and_family(monkeypatch):
    monkeypatch.setenv("ALETHICAL_SOURCE_REFRESH_FAMILIES", '["campaign"]')
    assert runner.RELEASE_JOB not in runner.jobs(START - MIN)
    assert runner.RELEASE_JOB not in runner.jobs(START + timedelta(days=3))
    job = runner.jobs(START)[runner.RELEASE_JOB]
    assert (
        job.interval == 5 * MIN
        and job.priority > runner.jobs(START)["campaign-money"].priority
    )
    assert runner.enabled_job(job.name) and job.lane != "campaign"
    assert runner.jobs(START + 120 * MIN)[job.name].interval == 60 * MIN
    assert _release(START).member_period_end == PERIOD
    assert rule.release_at(date(2026, 7, 27)) == datetime(2026, 7, 28, 13, tzinfo=UTC)
    assert rule.release_at(date(2026, 12, 31)) == datetime(2027, 1, 1, 14, tzinfo=UTC)
    assert _release(datetime(2028, 2, 1, 14, tzinfo=UTC)).member_period_end == date(
        2027, 12, 31
    )
    assert len([r for r in rule.releases() if r.at == START]) == 1


@pytest.mark.parametrize(
    "args",
    [
        {"version": None},
        {"version": -1},
        {"special": True},
        {"name": "Pre-General"},
        {"summary": date(2026, 10, 19)},
        {"year": 2025},
        {"number": "11224"},
        {"period": date(2026, 10, 19)},
    ],
)
def test_only_a_real_matching_release_counts_at_815(args):
    state, finding, code = turn(START + 15 * MIN, **args)
    assert not finding["release_verified"]
    assert code == 2
    state, finding, code = turn(START + 20 * MIN, state, version=2)
    assert code == 0 and finding["release_verified"] and not finding["totals_verified"]
    assert turn(START + 120 * MIN, state)[-1] == 2


def test_retry_rotates_and_redacts():
    attempted = []

    def fail(member, segment):
        attempted.append(member.registration_number)
        assert segment == (2026, 2027)
        raise ValueError("private")

    committees = [rule.Committee(str(i), COMMITTEE.kind) for i in range(12)]
    state = {}
    for i in range(2):
        state, finding, code = rule.check(
            _release(START),
            state,
            now=START + i * 5 * MIN,
            committees=committees,
            members_published=0,
            probe=fail,
        )
        assert code == 1 and "private" not in str(finding)
        assert len(finding["probes"]) == 4
    assert len(set(attempted)) == 8


@pytest.fixture
def connection(seed_database, monkeypatch):
    from sqlalchemy import delete

    monkeypatch.setenv("ALETHICAL_SOURCE_REFRESH_FAMILIES", '["campaign"]')
    with get_engine().connect() as connection:
        with connection.begin() as transaction:
            connection.execute(delete(m.SourceRefreshAttempt))
            connection.execute(delete(m.SourceRefreshState))
            connection.execute(delete(m.CampaignFinanceRefreshState))
            yield connection
            transaction.rollback()


def _seed(db):
    member = db.scalar(
        select(m.LegislatorServicePeriod.legislator_id).where(
            m.LegislatorServicePeriod.is_current
        )
    )
    assert member
    snapshot = m.CampaignFinanceFilingSnapshot(
        fetch_started_at=START - MIN,
        fetch_completed_at=START + MIN,
        status=m.CampaignFinanceSnapshotStatus.loaded,
    )
    db.add(snapshot)
    db.flush()
    db.merge(m.CampaignFinanceFilingCurrentSnapshot(id=True, snapshot_id=snapshot.id))
    for n, office in (("11223", "House"), ("11224", "Governor")):
        db.add(
            m.LegislatorCampaignCommittee(
                legislator_id=member,
                registration_number=n,
                decision=m.CommitteeLinkReviewDecision.confirmed,
                committee_name_as_reviewed="Test",
                office_as_reviewed=office,
                reviewed_by="Test",
            )
        )
        db.add(
            m.CampaignFinanceFiler(
                snapshot_id=snapshot.id,
                registration_number=n,
                kind=COMMITTEE.kind,
                name="Test",
            )
        )
    filing = m.CampaignFinanceFiling(
        snapshot_id=snapshot.id,
        registration_number="11223",
        filer_kind=COMMITTEE.kind,
        filing_year=2026,
        segment_start=2026,
        segment_end=2027,
        block_heading="2026",
        reported_through=PERIOD,
        response_hash="1" * 64,
        archive_line=1,
        captured_at=START + MIN,
    )
    db.add(filing)
    db.commit()
    return snapshot.id, filing.id


def _year_end(snapshot):
    return m.CampaignFinanceFilingReport(
        snapshot_id=snapshot,
        row_number=1,
        registration_number="11223",
        filing_year=2026,
        report_type="YE",
        report_name="2026 Year-End Report",
        cut_off_date=PERIOD,
        special_election=False,
        effective_amendment_index=0,
    )


def test_durable_signal_precedes_probes_and_only_fresh_totals_count(
    connection, monkeypatch
):
    with Session(connection) as db:
        snapshot, filing = _seed(db)
        db.add(_year_end(snapshot))
        claim = runner.claim_job(
            db, runner.jobs(START - MIN)["campaign-money"], now=START - MIN
        )
    assert claim
    seen = []

    def read(http, committee, segment, deadline):
        with Session(connection) as db:
            assert (
                db.get_one(
                    m.SourceRefreshState, "signal:campaign-money"
                ).last_started_at
                == START
            )
        seen.append(committee)
        return response()

    monkeypatch.setattr(script, "_probe", read)
    assert script.run(connection, START - MIN) == ({"status": "no_release_window"}, 0)
    assert not seen
    finding, code = script.run(connection, START, clock=lambda: START + MIN)
    assert code == 0 and seen == [COMMITTEE]
    assert finding["release_verified_at"] == (START + MIN).isoformat()
    assert not finding["totals_verified"]
    with Session(connection) as db:
        assert runner.finish_job(db, claim, code=77, now=START + MIN)
        assert "campaign-money" in runner.due_names(db, now=START + MIN)
    finding, code = script.run(connection, START + 5 * MIN)
    assert not finding["totals_verified"]  # Pre-release run finished after 8
    with Session(connection) as db:
        db.get_one(m.CampaignFinanceFilingSnapshot, snapshot).fetch_started_at = START
        db.get_one(m.CampaignFinanceFiling, filing).captured_at = START - MIN
        db.commit()
    assert not script.run(connection, START + 10 * MIN)[0][
        "totals_verified"
    ]  # Retained row
    with Session(connection) as db:
        db.get_one(m.CampaignFinanceFiling, filing).captured_at = START + MIN
        db.commit()
    finding, code = script.run(connection, START + 15 * MIN)
    assert code == 0 and finding["complete"] and finding["members_with_new_totals"] == 1
    assert len(seen) == 1


def test_window_starts_from_its_own_boundary_and_stops_after_proof(connection):
    old = datetime(2026, 10, 27, 13, tzinfo=UTC)
    with Session(connection) as db:
        previous = runner.claim_job(db, runner.jobs(old)[runner.RELEASE_JOB], now=old)
        assert previous
        assert runner.finish_job(
            db, previous, code=0, now=old, finding={"complete": True}
        )
        job = runner.jobs(START)[runner.RELEASE_JOB]
        assert job.window_start == START
        assert job.name in runner.due_names(db, now=START)

        def health(now):
            return next(r for r in runner.health(db, now=now) if r["name"] == job.name)

        assert health(START)["next_due_at"] == START
        assert not health(START)["overdue"]
        claim = runner.claim_job(db, job, now=START)
        assert claim
        assert runner.finish_job(
            db, claim, code=0, now=START + MIN, finding={"complete": True}
        )
        assert job.name not in runner.due_names(db, now=START + 60 * MIN)
        assert not health(START + 60 * MIN)["overdue"]


def test_no_member_report_still_queues_totals_once(connection):
    other = datetime(2026, 4, 15, 13, tzinfo=UTC)
    result, code = script.run(connection, other)
    assert code == 0 and result["complete"] and not result["release_verified"]
    assert result["member_report"] is None
    assert (
        script.run(connection, other + 15 * MIN)[0]["money_requested_at"]
        == other.isoformat()
    )
    with Session(connection) as db:
        assert (
            db.get_one(m.SourceRefreshState, "signal:campaign-money").last_started_at
            == other
        )


def test_late_summary_can_restart_an_early_unchanged_run(connection, monkeypatch):
    monkeypatch.setattr(script, "_probe", lambda *_: response())
    with Session(connection) as db:
        _seed(db)
        claim = runner.claim_job(db, runner.jobs(START)["campaign-money"], now=START)
        assert claim
        assert runner.finish_job(db, claim, code=0, now=START + MIN)
        refresh.state_set(db, refresh.LAST_FULL_REFRESH_KEY, START.isoformat())
    result, code = script.run(connection, START + 5 * MIN)
    assert code == 0 and result["retry_at"] == (START + 5 * MIN).isoformat()
    assert script.run(connection, START + 10 * MIN)[0]["retry_at"] == result["retry_at"]
    with Session(connection) as db:
        monkeypatch.setattr(
            refresh,
            "read_lists",
            lambda *_: [
                refresh.ListReading(a, None, None, "broken")
                for a in refresh.LIST_ACTIONS
            ],
        )
        report = refresh.refresh_campaign_money(
            db,
            now=START + 11 * MIN,
            dry_run=True,
            http=Mock(),
            load_payments=lambda *a, **kw: refresh.LoadReport(no_change=True),
        )
        assert report.plan
        assert report.plan.totals_due and len(report.plan.unreadable_lists) == 6
        assert any("summary" in reason for reason in report.plan.reasons)


def test_turn_reads_both_official_tabs_via_shared_limits(request, monkeypatch):
    from time import monotonic
    from alethical.pipeline.request_limits import (
        RateLimitedSession,
        DatabaseRequestLimiter,
    )

    board_server = request.getfixturevalue("board")
    real = filings.viewer_url
    monkeypatch.setattr(
        filings, "viewer_url", lambda kind: real(kind, base_url=board_server.base_url)
    )
    client = RateLimitedSession(
        filings.http_session(),
        DatabaseRequestLimiter(get_engine(), interval_seconds=0.01),
    )
    committee = rule.Committee("11880", COMMITTEE.kind)
    try:
        with pytest.raises(TimeoutError):
            script._probe(client, committee, (2026, 2027), monotonic() - 1)
        assert not board_server.requests_seen

        def probe(c, segment):
            return script._probe(client, c, segment, monotonic() + 10)

        _, finding, code = rule.check(
            _release(START),
            {},
            now=START,
            committees=[committee],
            members_published=0,
            probe=probe,
        )
        assert code == 0 and finding["release_verified"]
        assert [form["tabname"] for path, form in board_server.requests_seen] == [
            "reports_data",
            "financial",
        ]
        board_server.figures_status = 403
        board_server.figures_status_uses = 1
        _, finding, code = rule.check(
            _release(START),
            {},
            now=START,
            committees=[committee],
            members_published=0,
            probe=probe,
        )
        assert code == 1 and not finding["release_verified"]
        assert len(board_server.requests_seen) == 4
    finally:
        client.close()


def test_first_full_loader_runs_despite_six_unreadable_lists(connection, monkeypatch):
    monkeypatch.setattr(
        refresh,
        "read_lists",
        lambda *_: [
            refresh.ListReading(a, None, None, "broken") for a in refresh.LIST_ACTIONS
        ],
    )
    calls = []

    def totals(db, **kwargs):
        calls.append(kwargs["years"])
        return filings.FilingsRun(kwargs["years"], [], START)

    with Session(connection) as db:
        refresh.state_set(db, refresh.LAST_FULL_REFRESH_KEY, (START - MIN).isoformat())
        for when in (START - MIN, START, START + MIN):
            report = refresh.refresh_campaign_money(
                db,
                now=when,
                today=when.date(),
                http=Mock(),
                load_totals=totals,
                load_payments=lambda *a, **kw: refresh.LoadReport(no_change=True),
            )
            assert report.plan
            assert report.plan.totals_due == (when == START)
            assert not report.ok
        assert len(calls) == 1 and calls[0][-2:] == [2026, 2027]


def test_slow_checker_does_not_backdate_verification_or_mask_cutoff():
    _, finding, code = rule.check(
        _release(START),
        {},
        now=START + 14 * MIN,
        clock=lambda: START + 16 * MIN,
        committees=[COMMITTEE],
        members_published=0,
        probe=lambda *_: response(summary=date(2026, 10, 19)),
    )
    assert code == 2
    assert finding["catalogue_filed_at"] == (START + 16 * MIN).isoformat()
    assert not finding["release_verified"]


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("2026 Pre-General Report", "pre-general"),
        ("2026 Annual Report", "year-end"),
        ("2026 PrePrimary", "pre-primary"),
        ("Other", None),
        (None, None),
    ],
)
def test_kind_comes_from_report_name(name, kind):
    assert rule.report_kind(name) == kind


def test_dispatch_due_at_eight_even_if_probe_never_runs(connection):
    with Session(connection) as db:
        early = runner.claim_job(
            db, runner.jobs(START - MIN)["campaign-money"], now=START - 5 * MIN
        )
        assert early
        assert runner.finish_job(db, early, now=START - MIN, code=0)
        db.add(
            m.SourceRefreshState(
                name="campaign-discovery",
                next_due_at=START - timedelta(days=2),
                failures=0,
            )
        )
        db.commit()
        assert "campaign-money" not in runner.due_names(db, now=START - MIN)
        assert set(runner.due_names(db, now=START)[:2]) == {
            "campaign-money",
            runner.RELEASE_JOB,
        }
        claim = runner.claim_job(db, runner.jobs(START)["campaign-money"], now=START)
        assert claim
        assert runner.finish_job(db, claim, now=START + MIN, code=0)
        assert "campaign-money" not in runner.due_names(db, now=START + 5 * MIN)


def test_supported_year_changes_at_local_midnight(connection, monkeypatch):
    monkeypatch.setattr(refresh, "read_lists", lambda *_: [])
    seen = []

    def load(db, **kwargs):
        seen.append(kwargs["years"][-1])
        return filings.FilingsRun(kwargs["years"], [], START)

    with Session(connection) as db:
        for hour in (5, 6):
            refresh.refresh_campaign_money(
                db,
                force_totals=True,
                now=datetime(2027, 1, 1, hour, tzinfo=UTC),
                http=Mock(),
                load_totals=load,
                load_payments=lambda *a, **kw: refresh.LoadReport(no_change=True),
            )
    assert seen == [2026, 2027]


def test_fresh_amounts_without_matching_filed_report_cannot_stop_checks(
    connection, monkeypatch
):
    monkeypatch.setattr(script, "_probe", lambda *_: response())
    with Session(connection) as db:
        snapshot, _ = _seed(db)
        db.get_one(m.CampaignFinanceFilingSnapshot, snapshot).fetch_started_at = START
        db.commit()
    result, _ = script.run(connection, START + 10 * MIN)
    assert result["release_verified"] and not result["complete"]
    with Session(connection) as db:
        report = _year_end(snapshot)
        report.effective_amendment_index = None
        db.add(report)
        db.commit()
        assert script.run(connection, START + 120 * MIN)[1] == 2
        report.effective_amendment_index = 0
        db.commit()
    assert script.run(connection, START + 121 * MIN)[0]["complete"]


@pytest.mark.parametrize("month,day", [(4, 14), (6, 14), (7, 26), (9, 21), (10, 25)])
def test_2027_conditional_local_reports_request_totals_without_member_claims(
    connection, month, day
):
    due = date(2027, month, day)
    start = datetime(2027, month, day + 1, 13, tzinfo=UTC)
    assert rule.active_release(start - MIN) is None
    assert rule.release_reason(start - MIN, start - MIN) is None
    assert rule.release_reason(start, start - MIN)
    assert not rule.release_reason(start, start)
    assert rule.active_release(start) == rule.Release(due, start)
    assert runner.jobs(start)["campaign-money"].window_start == start
    assert "campaign-release" not in runner.jobs(start - MIN)
    assert rule.active_release(start, calendars={}) is None
    result, code = script.run(connection, start)
    assert code == 0 and result["complete"]
    assert result["member_report"] is None and not result["release_verified"]
    assert (
        script.run(connection, start + MIN)[0]["money_requested_at"]
        == start.isoformat()
    )
    assert rule.active_release(start + rule.RELEASE_WINDOW) is None
