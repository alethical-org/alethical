import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, text
from sqlalchemy.orm import Session

from alethical.api.services import record_watch
from alethical.db.models import SourceRefreshAttempt, SourceRefreshState
from alethical.db.session import get_engine
from alethical.pipeline import campaign_finance_refresh, record_refresh as runner

NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)
PAST = NOW - timedelta(minutes=6)
NEXT = NOW + timedelta(minutes=15)


@pytest.fixture
def db(seed_database, monkeypatch):
    monkeypatch.setenv(
        "ALETHICAL_SOURCE_REFRESH_FAMILIES",
        '["campaign","legislative","lobbying","fcc"]',
    )
    monkeypatch.delenv("ALETHICAL_SOURCE_REFRESH_DISPATCH_ENABLED", raising=False)
    with Session(get_engine()) as session:
        session.execute(delete(SourceRefreshAttempt))
        session.execute(delete(SourceRefreshState))
        session.commit()
        yield session
        session.rollback()
        session.execute(delete(SourceRefreshAttempt))
        session.execute(delete(SourceRefreshState))
        session.commit()


@pytest.fixture
def select_jobs(monkeypatch):
    definitions = runner.jobs(NOW)

    def select(*names, **overrides):
        selected = {name: definitions[name] for name in names}
        selected.update(overrides)
        monkeypatch.setattr(record_watch, "jobs", lambda now: selected)
        return selected

    return select


def _turn(db, job, *, started_at=PAST, code=0, finding=None):
    claim = runner.claim_job(db, job, now=started_at, force=True)
    assert claim is not None
    assert runner.finish_job(
        db,
        claim,
        code=code,
        finding=finding,
        now=started_at + timedelta(seconds=10),
    )


def _feed(snapshot, name):
    return next(feed for feed in snapshot["feeds"] if feed["name"] == name)


def test_dispatch_without_collection_misses_grace_and_recovers(db, select_jobs):
    job = select_jobs("lobbying-discovery")["lobbying-discovery"]
    db.add_all(
        [
            SourceRefreshState(name=job.name, next_due_at=NOW),
            SourceRefreshState(
                name=f"dispatch:{job.name}",
                next_due_at=NOW + timedelta(minutes=30),
                last_started_at=NOW,
                last_dispatched_at=NOW,
                last_status="dispatched",
                progress={"workflow_run_id": 12345},
            ),
        ]
    )
    db.commit()
    before = record_watch.assess_record_watch(
        db, now=NOW + timedelta(minutes=3, seconds=59)
    )
    assert before["status"] == "healthy"
    db.rollback()
    db.execute(text("SET TRANSACTION READ ONLY"))
    missed = record_watch.assess_record_watch(db, now=NOW + timedelta(minutes=4))
    assert missed["status"] == "degraded"
    feed = _feed(missed, job.name)
    assert feed["last_dispatched_at"] == NOW
    assert feed["last_started_at"] is feed["last_checked_at"] is None
    assert feed["overdue"]
    assert feed["reason"] == "dispatched_without_collection"
    assert "12345" not in str(missed)
    db.rollback()

    _turn(db, job, started_at=NOW + timedelta(minutes=6), finding={"quiet": True})
    recovered = record_watch.assess_record_watch(db, now=NOW + timedelta(minutes=7))
    assert recovered["status"] == "healthy"
    assert _feed(recovered, job.name)["status"] == "succeeded"


def test_missing_starts_across_families_without_any_dispatch(db, select_jobs):
    names = ("lobbying-discovery", "roster-discovery")
    select_jobs(*names)
    db.add_all(SourceRefreshState(name=name, next_due_at=PAST) for name in names)
    db.commit()
    snapshot = record_watch.assess_record_watch(db, now=NOW)
    assert snapshot["status"] == "updater_outage"
    assert snapshot["reason"] == "no_recent_collections"
    assert all(
        _feed(snapshot, name)["reason"] == "collection_not_started" for name in names
    )


def test_schedule_never_created_and_unknown_family_report_separately(
    db, select_jobs, monkeypatch
):
    (name,) = select_jobs("roster-discovery")
    snapshot = record_watch.assess_record_watch(db, now=NOW)
    assert snapshot["status"] == "degraded"
    assert _feed(snapshot, name)["reason"] == "collection_not_scheduled"
    monkeypatch.setenv("ALETHICAL_SOURCE_REFRESH_FAMILIES", '["unrecognized"]')
    snapshot = record_watch.assess_record_watch(db, now=NOW)
    assert (snapshot["status"], snapshot["reason"]) == (
        "configuration_error",
        "invalid_families",
    )


def test_same_family_misses_do_not_prove_shared_outage(db, select_jobs):
    names = ("roster-discovery", "votes")
    select_jobs(*names)
    db.add_all(SourceRefreshState(name=name, next_due_at=PAST) for name in names)
    db.commit()
    assert record_watch.assess_record_watch(db, now=NOW)["status"] == "degraded"


def test_recent_work_elsewhere_keeps_missed_starts_local(db, select_jobs):
    definitions = select_jobs("lobbying-discovery", "roster-discovery", "fcc")
    db.add_all(
        SourceRefreshState(name=name, next_due_at=PAST)
        for name in ("lobbying-discovery", "roster-discovery")
    )
    db.commit()
    _turn(db, definitions["fcc"], started_at=NOW - timedelta(minutes=4))
    assert record_watch.assess_record_watch(db, now=NOW)["status"] == "degraded"


def test_failed_dispatch_is_not_collector_access(db, select_jobs):
    (name,) = select_jobs("roster-discovery")
    db.add_all(
        [
            SourceRefreshState(name=name, next_due_at=PAST),
            SourceRefreshState(
                name=f"dispatch:{name}",
                next_due_at=NOW,
                last_status="dispatch_failed",
                last_started_at=PAST,
                failures=1,
            ),
        ]
    )
    db.commit()
    feed = _feed(record_watch.assess_record_watch(db, now=NOW), name)
    assert feed["reason"] == "dispatch_failed"
    assert feed["last_started_at"] is feed["last_dispatched_at"] is None


def test_old_dispatch_failure_is_not_blame_for_a_new_miss(db, select_jobs):
    (name,) = select_jobs("roster-discovery")
    db.add_all(
        [
            SourceRefreshState(name=name, next_due_at=PAST),
            SourceRefreshState(
                name=f"dispatch:{name}",
                next_due_at=PAST,
                last_status="dispatch_failed",
                last_started_at=PAST - timedelta(minutes=15),
            ),
        ]
    )
    db.commit()
    feed = _feed(record_watch.assess_record_watch(db, now=NOW), name)
    assert feed["reason"] == "collection_not_started"


def test_only_failed_feed_degrades_and_retry_does_not_clear_failure(db, select_jobs):
    definitions = select_jobs("lobbying-discovery", "roster-discovery")
    slow = definitions["lobbying-discovery"]
    quiet = definitions["roster-discovery"]
    _turn(db, quiet)
    _turn(db, slow, started_at=PAST - timedelta(hours=4))
    _turn(db, slow, started_at=PAST - timedelta(minutes=1), code=1)
    previous = _feed(record_watch.assess_record_watch(db, now=NOW), slow.name)
    _turn(db, slow, started_at=PAST, code=1)

    failed = record_watch.assess_record_watch(db, now=NOW)
    assert failed["status"] == "degraded"
    assert _feed(failed, slow.name)["status"] == "failed"
    assert _feed(failed, slow.name)["last_checked_at"] == previous["last_checked_at"]
    assert _feed(failed, slow.name)["stale"]
    assert _feed(failed, quiet.name)["status"] == "succeeded"
    assert not _feed(failed, quiet.name)["stale"]

    assert runner.claim_job(db, slow, now=NOW, force=True)
    retrying = record_watch.assess_record_watch(db, now=NOW)
    assert retrying["status"] == "degraded"
    assert _feed(retrying, slow.name)["reason"] == "retry_in_progress"


def test_active_collector_and_shared_lane_do_not_alert(db, select_jobs):
    definitions = select_jobs("campaign-money", runner.CHECK_JOB)
    # A same-lane periodic sibling exercises the block without assuming that
    # a conditional recheck is owed by the sample database.
    sibling = replace(definitions[runner.CHECK_JOB], name="campaign-discovery")
    select_jobs("campaign-money", **{sibling.name: sibling})
    db.add(SourceRefreshState(name=sibling.name, next_due_at=PAST))
    db.commit()
    active = runner.claim_job(db, definitions["campaign-money"], now=PAST)
    assert active
    snapshot = record_watch.assess_record_watch(db, now=NOW)
    assert snapshot["status"] == "healthy"
    assert _feed(snapshot, "campaign-money")["status"] == "running"
    assert _feed(snapshot, sibling.name)["reason"] == "shared_lane_busy"


def test_live_lease_can_outlast_collector_and_does_not_hide_timeout(db, select_jobs):
    job = select_jobs("roster-discovery")["roster-discovery"]
    start = NOW - job.timeout - record_watch.START_GRACE
    assert runner.claim_job(db, job, now=start)
    feed = _feed(record_watch.assess_record_watch(db, now=NOW), job.name)
    assert feed["reason"] == "collector_timed_out"
    assert feed["overdue"]


def test_continuation_is_pending_instead_of_complete(db, select_jobs):
    job = select_jobs("fcc")["fcc"]
    _turn(db, job, started_at=NOW - timedelta(minutes=1), code=75)
    assessment = record_watch.assess_record_watch(db, now=NOW)
    assert assessment["status"] == "healthy"
    feed = _feed(assessment, job.name)
    assert feed["status"] == "continuing"
    assert feed["last_checked_at"] is None
    assert feed["backlogged"]
    stalled = record_watch.assess_record_watch(db, now=NOW + timedelta(minutes=5))
    assert stalled["status"] == "degraded"
    assert _feed(stalled, job.name)["reason"] == "collection_not_started"


def test_reviewed_check_can_keep_backlog_and_later_miss_a_turn(db, select_jobs):
    job = select_jobs("fcc")["fcc"]
    finding = {"backlog": {"downloads": 3}, "secret": "private-body"}
    _turn(db, job, code=2, finding=finding)
    review = record_watch.assess_record_watch(db, now=NOW)
    assert review["status"] == "healthy"
    feed = _feed(review, job.name)
    assert feed["review_required"] and feed["backlogged"]
    assert feed["last_checked_at"] is not None and feed["last_succeeded_at"] is None
    assert "private-body" not in str(review)
    late = record_watch.assess_record_watch(db, now=PAST + timedelta(hours=4))
    assert late["status"] == "degraded"
    feed = _feed(late, job.name)
    assert feed["stale"] and feed["backlogged"] and feed["review_required"]


def test_idle_conditionals_and_disabled_family_are_not_overdue(
    db, select_jobs, monkeypatch
):
    select_jobs(runner.CLEARING_JOB, runner.CHECK_JOB, "lobbying-discovery")
    monkeypatch.setenv("ALETHICAL_SOURCE_REFRESH_FAMILIES", '["campaign"]')
    db.add(SourceRefreshState(name=runner.CHECK_JOB, next_due_at=PAST))
    db.commit()
    snapshot = record_watch.assess_record_watch(db, now=NOW)
    assert snapshot["status"] == "healthy"
    assert [feed["status"] for feed in snapshot["feeds"]] == [
        "idle",
        "idle",
        "disabled",
    ]
    assert all(not feed["overdue"] for feed in snapshot["feeds"])
    assert runner.ELECTION_RESULTS_JOB not in runner.jobs(
        datetime(2026, 7, 4, tzinfo=UTC)
    )


def test_new_clearing_work_does_not_inherit_an_old_deadline(db, select_jobs):
    select_jobs(runner.CLEARING_JOB)
    db.add_all(
        [
            SourceRefreshState(name=runner.CLEARING_JOB, next_due_at=PAST),
            SourceRefreshState(name=record_watch.MARKERS[0], next_due_at=NOW),
        ]
    )
    db.commit()
    first = record_watch.assess_record_watch(db, now=NOW)
    assert first["status"] == "healthy"
    assert _feed(first, runner.CLEARING_JOB)["backlogged"]
    late = record_watch.assess_record_watch(db, now=NOW + timedelta(minutes=5))
    assert late["status"] == "degraded"
    assert _feed(late, runner.CLEARING_JOB)["overdue"]


def test_rechecks_waiting_for_a_source_release_stay_visible(
    db, select_jobs, monkeypatch
):
    select_jobs(runner.CHECK_JOB)
    monkeypatch.setattr(record_watch, "_money_checks_owed", lambda db: False)
    key = campaign_finance_refresh.RECHECK_PENDING_KEY
    campaign_finance_refresh.state_set(db, key, {"pending_files": {"expenditures": {}}})
    try:
        snapshot = record_watch.assess_record_watch(db, now=NOW)
        assert snapshot["status"] == "healthy"
        held = _feed(snapshot, runner.CHECK_JOB)
        assert held["status"] == "held"
        assert held["reason"] == "awaiting_source_release"
        assert held["backlogged"] and not held["overdue"]
    finally:
        campaign_finance_refresh.state_delete(db, key)


def test_dispatch_missing_or_incomplete_configuration(db, select_jobs, monkeypatch):
    select_jobs("roster-discovery")
    db.add(SourceRefreshState(name="roster-discovery", next_due_at=NEXT))
    db.commit()
    disabled = record_watch.assess_record_watch(db, now=NOW, require_dispatch=True)
    assert (disabled["status"], disabled["reason"]) == (
        "configuration_error",
        "dispatch_disabled",
    )
    monkeypatch.setenv("ALETHICAL_SOURCE_REFRESH_DISPATCH_ENABLED", "true")
    monkeypatch.delenv("ALETHICAL_SOURCE_REFRESH_APP_ID", raising=False)
    incomplete = record_watch.assess_record_watch(db, now=NOW)
    assert (incomplete["status"], incomplete["reason"]) == (
        "configuration_error",
        "invalid_dispatch",
    )


def test_no_families_can_be_intentionally_inactive(db, monkeypatch):
    monkeypatch.setenv("ALETHICAL_SOURCE_REFRESH_FAMILIES", "[]")
    assert record_watch.assess_record_watch(db, now=NOW)["status"] == "inactive"
    required = record_watch.assess_record_watch(db, now=NOW, require_dispatch=True)
    assert (required["status"], required["reason"]) == (
        "configuration_error",
        "no_enabled_families",
    )


def test_old_missed_deadline_cannot_mask_today_outage(db, select_jobs):
    definitions = select_jobs("lobbying-discovery", "roster-discovery", "fcc")
    db.add_all(
        [
            SourceRefreshState(
                name="lobbying-discovery", next_due_at=NOW - timedelta(days=2)
            ),
            SourceRefreshState(name="roster-discovery", next_due_at=PAST),
        ]
    )
    db.commit()
    _turn(db, definitions["fcc"], started_at=NOW - timedelta(minutes=30))
    assert record_watch.assess_record_watch(db, now=NOW)["status"] == "updater_outage"


def test_same_backlog_growing_across_checks_is_actionable_even_on_review(
    db, select_jobs, monkeypatch
):
    from unittest.mock import Mock

    history = {}
    read = Mock(wraps=record_watch._growing_backlog)
    monkeypatch.setattr(record_watch, "_growing_backlog", read)
    job = select_jobs("fcc")["fcc"]
    for hour, count in ((3, 2), (2, 4), (1, 5)):
        _turn(
            db,
            job,
            started_at=NOW - timedelta(hours=hour) + timedelta(minutes=1),
            code=2,
            finding={"backlog": {"downloads": count}},
        )
    result = record_watch.assess_record_watch(db, now=NOW, history=history)
    assert result["status"] == "degraded"
    feed = _feed(result, "fcc")
    assert feed["review_required"]
    assert feed["reason"] == "growing_backlog"
    again = record_watch.assess_record_watch(db, now=NOW, history=history)
    assert _feed(again, "fcc")["reason"] == "growing_backlog"
    assert read.call_count == 1
    _turn(db, job, started_at=NOW, code=2, finding={"backlog": {"downloads": 1}})
    assert (
        record_watch.assess_record_watch(
            db, now=NOW + timedelta(minutes=1), history=history
        )["status"]
        == "healthy"
    )
    assert read.call_count == 2


def test_production_cannot_silently_drop_a_family(db, select_jobs, monkeypatch):
    select_jobs("lobbying", "roster")
    monkeypatch.setenv("ALETHICAL_SOURCE_REFRESH_FAMILIES", '["lobbying"]')
    monkeypatch.setattr(record_watch, "configuration", lambda: object())
    report = record_watch.assess_record_watch(db, now=NOW, require_dispatch=True)
    assert report["status"] == "configuration_error"
    assert report["reason"] == "missing_families"


def test_existing_long_collection_cannot_hide_a_new_outage(db, select_jobs):
    names = ("lobbying-discovery", "roster-discovery")
    definitions = select_jobs(*names, "campaign-money")
    db.add_all(SourceRefreshState(name=name, next_due_at=PAST) for name in names)
    db.commit()
    assert runner.claim_job(
        db, definitions["campaign-money"], now=NOW - timedelta(minutes=10)
    )
    report = record_watch.assess_record_watch(db, now=NOW)
    assert _feed(report, "campaign-money")["status"] == "running"
    assert report["status"] == "updater_outage"


def test_production_sample_recovers_independently_of_workflow_reports(
    db, select_jobs, monkeypatch
):
    from alethical.api.services import record_alarm

    monkeypatch.setenv(
        "ALETHICAL_SOURCE_REFRESH_FAMILIES", json.dumps(sorted(runner.FAMILIES))
    )
    monkeypatch.setattr(record_watch, "configuration", lambda: object())
    names = ("lobbying-discovery", "roster-discovery")
    definitions = select_jobs(*names)
    db.add_all(SourceRefreshState(name=name, next_due_at=PAST) for name in names)
    db.commit()
    assert record_alarm.observe(now=NOW) == {"updater_outage"}
    _turn(db, definitions[names[0]], started_at=NOW)
    assert record_alarm.observe(now=NOW + timedelta(seconds=30)) == {names[1]}
    _turn(db, definitions[names[1]], started_at=NOW)
    assert record_alarm.observe(now=NOW + timedelta(minutes=1)) == set()


@pytest.mark.parametrize("code", [75, 76])
def test_rescheduled_work_cannot_defer_forever_without_finishing(db, select_jobs, code):
    job = select_jobs("fcc")["fcc"]
    old = NOW - job.interval - job.timeout - timedelta(minutes=8)
    _turn(db, job, started_at=old, code=code)
    _turn(db, job, started_at=NOW - timedelta(minutes=1), code=code)
    report = record_watch.assess_record_watch(db, now=NOW)
    assert report["status"] == "degraded"
    assert _feed(report, job.name)["reason"] == "completion_overdue"
    _turn(db, job, started_at=NOW)
    assert (
        record_watch.assess_record_watch(db, now=NOW + timedelta(minutes=1))["status"]
        == "healthy"
    )


def test_manual_refresh_owns_its_lane_until_expiry(db, select_jobs):
    job = select_jobs("campaign-money")["campaign-money"]
    assert job.lane
    db.add_all(
        [
            SourceRefreshState(name=job.name, next_due_at=PAST),
            SourceRefreshState(
                name=f"lane:{job.lane}", next_due_at=PAST, lease_expires_at=NEXT
            ),
        ]
    )
    db.commit()
    assert (
        _feed(record_watch.assess_record_watch(db, now=NOW), job.name)["reason"]
        == "shared_lane_busy"
    )
    assert _feed(record_watch.assess_record_watch(db, now=NEXT), job.name)["overdue"]


def test_campaign_sample_is_read_only_and_review_is_not_failure(
    db, select_jobs, monkeypatch
):
    from alethical.api.services import record_alarm

    monkeypatch.setenv(
        "ALETHICAL_SOURCE_REFRESH_FAMILIES", json.dumps(sorted(runner.FAMILIES))
    )
    monkeypatch.setattr(record_watch, "configuration", lambda: object())
    definitions = select_jobs("campaign-money", runner.CHECK_JOB)
    _turn(db, definitions["campaign-money"], started_at=NOW, code=0)
    assert record_alarm.observe(now=NOW + timedelta(minutes=1)) == set()


def test_review_of_broken_lists_does_not_hide_next_failure(db, select_jobs):
    name = "campaign-discovery"
    job = replace(runner.jobs(NOW)[name], review_exit=2)
    select_jobs(**{name: job})
    _turn(db, job, code=2, finding={"status": "board_list_broken"})
    assert _feed(record_watch.assess_record_watch(db, now=NOW), name)["review_required"]
    _turn(db, job, started_at=NOW, code=1)
    result = _feed(
        record_watch.assess_record_watch(db, now=NOW + timedelta(minutes=1)), name
    )
    assert result["status"] == "failed"
    assert not result["review_required"]
    assert result["reason"] == "source_check_failed"


def test_first_attempt_history_is_read_once_then_forgotten_on_completion(
    db, select_jobs
):
    from sqlalchemy import event

    job = select_jobs("fcc")["fcc"]
    _turn(db, job, started_at=PAST, code=75)
    reads = []
    history = {}

    def capture(connection, cursor, statement, parameters, context, executemany):
        if "min(source_refresh_attempt.started_at)" in statement.lower():
            reads.append(statement)

    engine = db.get_bind()
    event.listen(engine, "before_cursor_execute", capture)
    try:
        record_watch.assess_record_watch(db, now=NOW, history=history)
        assert history["initial"][job.name] == PAST
        _turn(db, job, started_at=NOW, code=75)
        record_watch.assess_record_watch(
            db, now=NOW + timedelta(seconds=30), history=history
        )
        assert history["initial"][job.name] == PAST
        assert len(reads) == 1
        _turn(db, job, started_at=NOW + timedelta(minutes=1))
        record_watch.assess_record_watch(
            db, now=NOW + timedelta(minutes=2), history=history
        )
        assert job.name not in history["initial"]
        assert len(reads) == 1
    finally:
        event.remove(engine, "before_cursor_execute", capture)


def test_new_release_has_its_own_grace_after_old_failure(db, select_jobs):
    at = datetime(2027, 2, 2, 14, tzinfo=UTC)
    name = "campaign-release"
    job = runner.jobs(at)[name]
    select_jobs(**{name: job})
    for key in (name, "dispatch:" + name):
        db.add(
            SourceRefreshState(
                name=key,
                next_due_at=PAST,
                last_started_at=PAST,
                last_finished_at=NOW,
                last_status="failed",
            )
        )
    db.flush()
    first = _feed(record_watch.assess_record_watch(db, now=at), name)
    assert not first["overdue"] and first["status"] != "failed"
    assert first["next_due_at"] == at
    assert _feed(
        record_watch.assess_record_watch(db, now=at + timedelta(minutes=5)), name
    )["overdue"]
    _turn(db, job, started_at=at + timedelta(minutes=6), finding={"complete": True})
    done = _feed(
        record_watch.assess_record_watch(db, now=at + timedelta(hours=8)), name
    )
    assert not done["overdue"] and done["status"] != "failed"


def test_early_bills_get_one_fixed_start_grace_even_without_dispatch(db):
    opening = datetime(2026, 12, 13, 6, tzinfo=UTC)
    name = "bills-0952027"

    def feed(now):
        return _feed(record_watch.assess_record_watch(db, now=now), name)

    def overdue(now):
        return next(
            r["overdue"] for r in runner.health(db, now=now) if r["name"] == name
        )

    assert not feed(opening)["overdue"]
    assert not feed(opening + record_watch.START_GRACE - timedelta(seconds=1))[
        "overdue"
    ]
    assert feed(opening + record_watch.START_GRACE)["overdue"]
    assert not overdue(opening)
    assert overdue(opening + timedelta(hours=1))
