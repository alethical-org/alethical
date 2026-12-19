from datetime import UTC, date, datetime, timedelta
import json
import uuid

import pytest
from sqlalchemy import delete
from sqlalchemy.orm import sessionmaker

from alethical.db.models import SourceRefreshAttempt, SourceRefreshState
from alethical.db.session import get_engine
from alethical.pipeline import record_refresh as runner

NOW = datetime(2026, 10, 7, tzinfo=UTC)


@pytest.fixture(autouse=True)
def activated_families(monkeypatch):
    monkeypatch.setenv(
        "ALETHICAL_SOURCE_REFRESH_FAMILIES",
        '["campaign","notices","legislative","lobbying","supporting","fcc"]',
    )


@pytest.fixture
def sessions(seed_database):
    factory = sessionmaker(bind=get_engine())
    with factory() as db:
        db.execute(delete(SourceRefreshAttempt))
        db.execute(delete(SourceRefreshState))
        db.commit()
    yield factory
    with factory() as db:
        db.execute(delete(SourceRefreshAttempt))
        db.execute(delete(SourceRefreshState))
        db.commit()


def job(name="test", **kwargs):
    return runner.RefreshJob(
        name,
        timedelta(days=1),
        timedelta(seconds=5),
        ("unused",),
        "https://example.test",
        "test",
        **kwargs,
    )


def test_claim_prevents_overlap_and_stale_owner_finish(sessions):
    definition = job()
    with sessions() as db:
        first = runner.claim_job(db, definition, now=NOW)
    with sessions() as db:
        assert runner.claim_job(db, definition, now=NOW, force=True) is None
    with sessions() as db:
        replacement = runner.claim_job(db, definition, now=NOW + timedelta(hours=1))
        assert replacement.token != first.token
        assert not runner.finish_job(db, first, code=0, now=NOW + timedelta(hours=1))
        assert db.get(SourceRefreshState, definition.name).last_succeeded_at is None
        assert db.get(SourceRefreshAttempt, first.token).status == "interrupted"


def test_lane_blocks_other_job_until_finished(sessions):
    with sessions() as db:
        first = runner.claim_job(db, job("one", lane="shared"), now=NOW)
        assert runner.claim_job(db, job("two", lane="shared"), now=NOW) is None
        assert runner.finish_job(db, first, code=0, now=NOW)
        assert runner.claim_job(db, job("two", lane="shared"), now=NOW)


def test_review_is_checked_not_published_and_keeps_evidence(sessions, monkeypatch):
    definition = job(review_exit=2)
    monkeypatch.setattr(runner, "jobs", lambda *args: {"test": definition})
    evidence = {"finding_key": "map-shape-changed", "published": False}
    with sessions() as db:
        claim = runner.claim_job(db, definition, now=NOW)
        runner.finish_job(db, claim, code=2, now=NOW, finding=evidence)
        row = db.get(SourceRefreshState, "test")
        assert row.last_checked_at == NOW
        assert row.last_succeeded_at is None
        assert row.finding == evidence
        assert row.failures == 0
        assert runner.health(db, now=NOW)[0]["overdue"] is False
        assert runner.health(db, now=NOW)[0]["status"] == "review_required"


def test_failure_does_not_advance_success_and_retries(sessions):
    with sessions() as db:
        claim = runner.claim_job(db, job(), now=NOW)
        runner.finish_job(db, claim, code=0, now=NOW)
        claim = runner.claim_job(db, job(), now=NOW + timedelta(days=1))
        runner.finish_job(db, claim, code=1, now=NOW + timedelta(days=1))
        row = db.get(SourceRefreshState, "test")
        assert row.last_succeeded_at == NOW
        assert row.next_due_at == NOW + timedelta(days=1, minutes=15)
        assert row.failures == 1


def test_continuation_preserves_progress_and_is_not_complete(sessions):
    with sessions() as db:
        claim = runner.claim_job(db, job(), now=NOW)
        db.get(SourceRefreshState, "test").progress = {"cursor": "SF123"}
        db.commit()
        runner.finish_job(db, claim, code=75, now=NOW)
        row = db.get(SourceRefreshState, "test")
        assert row.last_checked_at is None
        assert row.progress == {"cursor": "SF123"}
        assert row.next_due_at == NOW
        assert row.failures == 0


def test_run_due_resumes_chunks_and_returns_review_success(sessions, monkeypatch):
    monkeypatch.setattr(runner, "jobs", lambda: {"test": job(review_exit=2)})
    codes = iter([75, 2])
    assert (
        runner.run_due(
            sessions, target="local", execute=lambda *a, **k: next(codes), max_turns=2
        )
        == 0
    )
    with sessions() as db:
        assert db.get(SourceRefreshState, "test").last_status == "review_required"


def test_insufficient_time_does_not_start_job(sessions, monkeypatch):
    monkeypatch.setattr(runner, "jobs", lambda: {"test": job()})

    def forbidden(*a, **k):
        pytest.fail("A job started without enough time to finish")

    assert (
        runner.run_due(sessions, target="local", execute=forbidden, max_seconds=1) == 0
    )
    with sessions() as db:
        assert db.get(SourceRefreshState, "test") is None


def test_shutdown_records_failure_and_stops_queue(sessions, monkeypatch):
    monkeypatch.setattr(runner, "jobs", lambda: {"one": job("one"), "two": job("two")})

    def shutdown(*a, **k):
        raise KeyboardInterrupt

    assert runner.run_due(sessions, target="local", execute=shutdown) == 130
    with sessions() as db:
        assert db.get(SourceRefreshState, "one").last_status == "failed"
        assert db.get(SourceRefreshState, "two") is None


def test_busy_legacy_collector_does_not_spin_or_claim_success(sessions, monkeypatch):
    monkeypatch.setattr(runner, "jobs", lambda: {"test": job()})
    calls = []

    def busy(*a, **k):
        calls.append(1)
        return 76

    assert runner.run_due(sessions, target="local", execute=busy) == 0
    assert calls == [1]
    with sessions() as db:
        row = db.get(SourceRefreshState, "test")
        assert row.last_status == "deferred"
        assert row.last_checked_at is None


def test_process_shutdown_terminates_owned_group(monkeypatch):
    class Process:
        pid = 123456
        waits = 0

        def wait(self, timeout=None):
            self.waits += 1
            if self.waits == 1:
                raise KeyboardInterrupt
            return -15

        def poll(self):
            return None

    signals = []
    monkeypatch.setattr(runner.subprocess, "Popen", lambda *a, **k: Process())
    monkeypatch.setattr(
        runner.os, "killpg", lambda pid, sig: signals.append((pid, sig))
    )
    with pytest.raises(KeyboardInterrupt):
        runner.run_command(runner.Claim(job(), uuid.uuid4(), NOW), target="local")
    assert signals == [(123456, runner.signal.SIGTERM)]


def test_competing_claims_have_one_owner(sessions):
    from concurrent.futures import ThreadPoolExecutor

    def claim():
        with sessions() as db:
            return runner.claim_job(db, job(), now=NOW)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: claim(), range(2)))
    assert sum(result is not None for result in results) == 1


def test_old_finish_does_not_release_replacement_lane(sessions):
    with sessions() as db:
        old = runner.claim_job(db, job("old", lane="shared"), now=NOW)
    later = NOW + timedelta(hours=1)
    with sessions() as db:
        new = runner.claim_job(db, job("new", lane="shared"), now=later)
        runner.finish_job(db, old, code=1, now=later)
        assert db.get(SourceRefreshState, "lane:shared").token == new.token


def test_due_jobs_respect_oldest_lane_and_keep_distinct_sources(sessions, monkeypatch):
    definitions = {
        "first": job("first", lane="shared"),
        "second": job("second", lane="shared"),
        "third": job("third"),
    }
    monkeypatch.setattr(runner, "jobs", lambda *a: definitions)
    with sessions() as db:
        assert runner.due_names(db, now=NOW) == ["first", "third"]
        claim = runner.claim_job(db, definitions["first"], now=NOW)
        runner.finish_job(db, claim, code=0, now=NOW)
        assert runner.due_names(db, now=NOW) == ["second", "third"]


def test_large_job_fits_default_budget(sessions, monkeypatch):
    from dataclasses import replace

    long = replace(job(), timeout=timedelta(hours=5))
    monkeypatch.setattr(runner, "jobs", lambda: {"test": long})
    called = []
    assert (
        runner.run_due(
            sessions, target="local", execute=lambda *a, **k: called.append(True) or 0
        )
        == 0
    )
    assert called == [True]


def test_shorter_cadence_advances_completed_weekly_deadline(sessions, monkeypatch):
    from dataclasses import replace

    weekly = replace(job(), interval=timedelta(days=7))
    active = replace(weekly, interval=timedelta(hours=4))
    with sessions() as db:
        claim = runner.claim_job(db, weekly, now=NOW)
        runner.finish_job(db, claim, code=0, now=NOW)
        assert db.get(SourceRefreshState, "test").next_due_at == NOW + timedelta(days=7)
    monkeypatch.setattr(runner, "jobs", lambda *_a: {"test": active})
    with sessions() as db:
        assert runner.due_names(db, now=NOW + timedelta(hours=3)) == []
        assert runner.claim_job(db, active, now=NOW + timedelta(hours=3)) is None
        assert runner.due_names(db, now=NOW + timedelta(hours=4)) == ["test"]
        assert runner.claim_job(db, active, now=NOW + timedelta(hours=4)) is not None


@pytest.mark.parametrize(
    "status, failures", [("failed", 1), ("deferred", 0), ("continuing", 0)]
)
def test_shorter_cadence_preserves_retry_and_continuation_deadlines(
    sessions, monkeypatch, status, failures
):
    from dataclasses import replace

    active = replace(job(), interval=timedelta(hours=4))
    with sessions() as db:
        db.add(
            SourceRefreshState(
                name="test",
                next_due_at=NOW + timedelta(hours=1),
                last_started_at=NOW - timedelta(days=1),
                last_status=status,
                failures=failures,
                progress={"cursor": "bill123"},
            )
        )
        db.commit()
    monkeypatch.setattr(runner, "jobs", lambda *_a: {"test": active})
    with sessions() as db:
        assert runner.due_names(db, now=NOW) == []
        assert runner.claim_job(db, active, now=NOW) is None
        assert db.get(SourceRefreshState, "test").progress == {"cursor": "bill123"}
        assert runner.claim_job(db, active, now=NOW + timedelta(hours=1))


def test_shorter_cadence_never_takes_an_active_lease(sessions, monkeypatch):
    from dataclasses import replace

    definition = replace(job(), interval=timedelta(seconds=1))
    monkeypatch.setattr(runner, "jobs", lambda *_a: {"test": definition})
    with sessions() as db:
        owner = runner.claim_job(db, definition, now=NOW)
        row = db.get(SourceRefreshState, "test")
        # Even a prior success left on the state cannot overrule active ownership.
        row.last_status = "succeeded"
        row.last_started_at = NOW - timedelta(days=1)
        db.commit()
        assert runner.due_names(db, now=NOW) == []
        assert runner.claim_job(db, definition, now=NOW) is None
        assert db.get(SourceRefreshState, "test").token == owner.token


def test_roster_uses_numeric_legislature_order_not_source_code_order(monkeypatch):
    from dataclasses import replace
    from alethical.pipeline.sessions import session_definition

    ninety_five = session_definition("0952027")
    hundred = replace(
        ninety_five,
        slug="100-2037-regular",
        session_number=100,
        year_start=2037,
        year_end=2038,
        start_date=datetime(2037, 1, 1, tzinfo=UTC),
    )
    monkeypatch.setattr(
        runner, "SESSION_DEFINITIONS", {"0952027": ninety_five, "01002037": hundred}
    )
    monkeypatch.setattr(
        runner, "session_refresh_interval", lambda *_a: timedelta(days=7)
    )
    definitions = runner.jobs(datetime(2037, 2, 1, tzinfo=UTC))
    assert definitions["roster"].arguments[-1] == "01002037"
    assert definitions["votes"].arguments[-1] == "01002037"


def test_disabled_families_do_not_start_or_report_overdue(sessions, monkeypatch):
    monkeypatch.delenv("ALETHICAL_SOURCE_REFRESH_FAMILIES", raising=False)
    with sessions() as db:
        assert runner.due_names(db, now=NOW) == []
        assert not any(row["overdue"] for row in runner.health(db, now=NOW))
    assert (
        runner.run_due(
            sessions,
            target="local",
            execute=lambda *a, **k: pytest.fail("disabled job ran"),
        )
        == 0
    )


def test_bounded_continuation_yields_its_lane(sessions, monkeypatch):
    monkeypatch.setattr(runner, "jobs", lambda: {"test": job()})
    calls = []
    assert (
        runner.run_due(
            sessions, target="local", execute=lambda *a, **k: calls.append(True) or 75
        )
        == 0
    )
    assert calls == [True]
    with sessions() as db:
        assert db.get(SourceRefreshState, "test").last_status == "continuing"
        assert db.get(SourceRefreshState, "test").last_checked_at is None


def test_change_observed_during_collection_survives_late_success(sessions):
    with sessions() as db:
        claim = runner.claim_job(db, job(), now=NOW)
    with sessions() as db:
        runner.request_refresh(db, "test", now=NOW + timedelta(minutes=1))
        db.commit()
    with sessions() as db:
        runner.finish_job(db, claim, code=0, now=NOW + timedelta(minutes=2))
        assert db.get(SourceRefreshState, "test").next_due_at == NOW + timedelta(
            minutes=2
        )
        assert db.get(SourceRefreshState, "signal:test") is not None


def test_urgent_discovery_is_not_in_the_long_money_lane(sessions):
    definitions = runner.jobs(NOW)
    with sessions() as db:
        assert runner.claim_job(db, definitions["campaign-money"], now=NOW)
        assert runner.claim_job(db, definitions["campaign-discovery"], now=NOW)
        assert runner.claim_job(db, definitions["notices"], now=NOW)


def test_old_reconciliation_eventually_outranks_new_urgent_work(sessions, monkeypatch):
    definitions = {
        "urgent": job("urgent", lane="same", priority=6),
        "history": job("history", lane="same"),
    }
    monkeypatch.setattr(runner, "jobs", lambda *a: definitions)
    with sessions() as db:
        db.add(
            SourceRefreshState(
                name="history", next_due_at=NOW - timedelta(days=10), failures=0
            )
        )
        db.commit()
        assert runner.due_names(db, now=NOW)[0] == "history"


def test_named_verification_keeps_overlap_and_reports_not_started(
    sessions, monkeypatch
):
    monkeypatch.delenv("ALETHICAL_SOURCE_REFRESH_FAMILIES", raising=False)
    definition = job()
    monkeypatch.setattr(runner, "jobs", lambda: {"test": definition})
    with sessions() as db:
        runner.claim_job(db, definition)
    assert (
        runner.run_due(
            sessions,
            target="local",
            names=["test"],
            force=True,
            execute=lambda *a, **k: pytest.fail("lease bypassed"),
        )
        == 76
    )


def test_production_bill_collection_requires_approved_existing_embedding_path(
    monkeypatch,
):
    monkeypatch.delenv("ALETHICAL_BILL_EMBEDDINGS_APPROVED", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "unapproved-test-key")
    monkeypatch.setattr(
        runner.subprocess,
        "Popen",
        lambda *a, **k: pytest.fail("unapproved paid path started"),
    )
    result = runner.run_command(
        runner.Claim(job("bills-test"), uuid.uuid4(), NOW), target="production"
    )
    assert result.code == 76 and result.finding["status"] == "held"


def test_expired_source_owner_cannot_complete_even_before_a_replacement(sessions):
    with sessions() as db:
        claim = runner.claim_job(db, job(), now=NOW)
        assert not runner.finish_job(db, claim, code=0, now=NOW + timedelta(hours=1))
        assert db.get(SourceRefreshState, "test").last_checked_at is None


def test_completed_source_clears_an_obsolete_hold_finding(sessions):
    definition = job()
    with sessions() as db:
        first = runner.claim_job(db, definition, now=NOW)
        runner.finish_job(db, first, code=76, now=NOW, finding={"status": "held"})
        second = runner.claim_job(db, definition, now=NOW + timedelta(minutes=16))
        runner.finish_job(db, second, code=0, now=NOW + timedelta(minutes=16))
        assert db.get(SourceRefreshState, "test").finding is None


@pytest.mark.parametrize("code", [1, 76])
def test_fast_source_retry_and_defer_never_wait_beyond_its_cadence(sessions, code):
    from dataclasses import replace

    fast = replace(job(), interval=timedelta(minutes=5))
    with sessions() as db:
        claim = runner.claim_job(db, fast, now=NOW)
        runner.finish_job(db, claim, code=code, now=NOW)
        assert db.get(SourceRefreshState, "test").next_due_at == NOW + timedelta(
            minutes=5
        )


def test_scheduler_does_not_download_collector_inventory(sessions):
    """A multi-MB resume inventory must never travel with scheduling reads."""
    from sqlalchemy import event

    definition = job()
    with sessions() as db:
        db.add(
            SourceRefreshState(
                name=definition.name,
                next_due_at=NOW,
                failures=0,
                progress={"inventory": ["x" * 4096] * 100},
            )
        )
        db.commit()
    statements = []
    engine = get_engine()

    def capture(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        with sessions() as db:
            runner.due_names(db, now=NOW)
            runner.health(db, now=NOW)
            claimed = runner.claim_job(db, definition, now=NOW)
            assert claimed is not None
            assert runner.finish_job(db, claimed, code=0, now=NOW)
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert statements
    assert not any(
        "source_refresh_state.progress," in sql
        or "source_refresh_state.progress AS" in sql
        for sql in statements
    )
    with sessions() as db:
        assert (
            db.get(SourceRefreshState, definition.name).progress["inventory"]
            == ["x" * 4096] * 100
        )


def test_named_job_already_held_elsewhere_exits_clean(sessions, monkeypatch, capsys):
    monkeypatch.setenv("ALETHICAL_SOURCE_REFRESH_FAMILIES", '["supporting"]')
    definition = job()
    monkeypatch.setattr(runner, "jobs", lambda: {"test": definition})
    with sessions() as db:
        runner.claim_job(db, definition)
    assert (
        runner.run_due(
            sessions,
            target="local",
            names=["test"],
            execute=lambda *a, **k: pytest.fail("lease bypassed"),
        )
        == 0
    )
    summary = capsys.readouterr().out.strip().splitlines()[-1]
    assert '"status": "not_started"' in summary
    assert '"reason": "leased or not due"' in summary


def test_named_job_with_insufficient_time_exits_clean(sessions, monkeypatch, capsys):
    monkeypatch.setenv("ALETHICAL_SOURCE_REFRESH_FAMILIES", '["supporting"]')
    monkeypatch.setattr(runner, "jobs", lambda: {"test": job()})
    assert (
        runner.run_due(
            sessions,
            target="local",
            names=["test"],
            max_seconds=1,
            execute=lambda *a, **k: pytest.fail("started without time"),
        )
        == 0
    )
    assert '"reason": "insufficient time"' in capsys.readouterr().out


def test_named_disabled_job_still_reports_76(sessions, monkeypatch, capsys):
    monkeypatch.setenv("ALETHICAL_SOURCE_REFRESH_FAMILIES", "[]")
    monkeypatch.setattr(runner, "jobs", lambda: {"test": job()})
    assert (
        runner.run_due(
            sessions,
            target="local",
            names=["test"],
            execute=lambda *a, **k: pytest.fail("disabled job ran"),
        )
        == 76
    )
    assert '"reason": "not enabled"' in capsys.readouterr().out


def test_named_legislative_worker_keeps_its_turn_until_an_actual_claim(
    sessions, monkeypatch, capsys
):
    from scripts import refresh_public_records as command

    work = "bills-0942026"
    scan = "bills-discovery-0942026"
    definitions = {
        work: job(work, lane="legislative"),
        scan: job(scan, lane="legislative", priority=5),
    }
    monkeypatch.setattr(runner, "jobs", lambda *a: definitions)
    monkeypatch.setattr(command, "jobs", lambda: definitions)
    monkeypatch.setattr(command, "database_url_for_target", lambda _: "unused")
    monkeypatch.setattr(
        command, "create_engine", lambda *_a, **_kw: sessions.kw["bind"]
    )
    monkeypatch.setattr(
        command.sys,
        "argv",
        ["worker", "--target", "production", "--due", "--job", work],
    )
    now = datetime.now(UTC)
    with sessions() as db:
        # Discovery became due while the named request waited for its runner.
        db.add(
            SourceRefreshState(
                name=scan, next_due_at=now + timedelta(minutes=1), failures=0
            )
        )
        db.commit()
        assert runner.due_names(db, now=now - timedelta(minutes=1)) == [work]
        db.get(SourceRefreshState, scan).next_due_at = now
        db.commit()
        assert runner.due_names(db) == [scan]

    def eligible():
        assert command.main() == 0
        return json.loads(capsys.readouterr().out)

    capsys.readouterr()
    with monkeypatch.context() as off:
        off.setenv("ALETHICAL_SOURCE_REFRESH_FAMILIES", '["supporting"]')
        assert not eligible()
    assert eligible() == [work]
    with sessions() as db:
        claim = runner.claim_job(db, definitions[scan])
        assert not eligible()
        runner.finish_job(db, claim, code=0)
        claim = runner.claim_job(db, definitions[work])
        assert not eligible()
        runner.finish_job(db, claim, code=0)
    assert not eligible()


def test_named_collection_keeps_filing_priority(sessions, monkeypatch):
    definitions = {
        "campaign-money": job("campaign-money", lane="campaign"),
        "campaign-completion": job("campaign-completion", lane="campaign", priority=6),
    }
    monkeypatch.setattr(runner, "jobs", lambda *a: definitions)
    with sessions() as db:
        assert runner.due_names(db, now=NOW, requested="campaign-money") == [
            "campaign-completion"
        ]


def test_cached_committee_comparisons_do_not_expand_network_or_time_budget():
    job = runner.jobs(NOW)["campaign-rechecks"]
    args = job.arguments
    assert args[args.index("--recheck-requests") + 1] == "10"
    assert args[args.index("--recheck-seconds") + 1] == "120"
    assert args[args.index("--recheck-limit") + 1] == "60"


def test_special_session_has_its_own_dated_search_through_follow_up():
    for instant in (
        datetime(2025, 6, 9, 5, tzinfo=UTC),
        datetime(2025, 6, 25, 4, 59, tzinfo=UTC),
    ):
        jobs = runner.jobs(instant)
        for prefix, interval in (
            ("bills-discovery-", timedelta(minutes=5)),
            ("bills-backdated-discovery-", timedelta(days=1)),
        ):
            special = jobs[prefix + "1942025"]
            assert (
                special.arguments[special.arguments.index("--session-code") + 1]
                == "1942025"
            )
            assert special.interval == interval
            assert special.lane == jobs[prefix + "0942026"].lane == "legislative"
    after = runner.jobs(datetime(2025, 6, 25, 5, tzinfo=UTC))
    assert "bills-discovery-1942025" not in after
    assert "bills-backdated-discovery-1942025" not in after
    assert after["bills-1942025"].interval == timedelta(days=7)
    assert "bills-discovery-1942025" not in runner.jobs(
        datetime(2025, 6, 9, 4, 59, tzinfo=UTC)
    )


@pytest.mark.parametrize(
    ("instant", "interval"),
    (
        # Noon Central around the November 3, 2026 general; canvass November 19.
        (datetime(2026, 11, 3, 18, tzinfo=UTC), timedelta(minutes=15)),
        (datetime(2026, 11, 5, 18, tzinfo=UTC), timedelta(minutes=15)),
        (datetime(2026, 11, 6, 18, tzinfo=UTC), timedelta(hours=1)),
        (datetime(2026, 11, 19, 18, tzinfo=UTC), timedelta(hours=1)),
        (datetime(2026, 11, 20, 18, tzinfo=UTC), timedelta(days=1)),
        (datetime(2026, 12, 31, 18, tzinfo=UTC), timedelta(days=1)),
        (datetime(2027, 1, 1, 18, tzinfo=UTC), None),
    ),
)
def test_election_results_check_more_often_while_counting(instant, interval):
    job = runner.jobs(instant).get(runner.ELECTION_RESULTS_JOB)
    assert (job and job.interval) == interval


def test_unknown_canvass_date_keeps_hourly_checks_through_the_window(monkeypatch):
    from alethical.pipeline import election_results_refresh as results

    window = results.ResultsWindow(
        "201", date(2026, 11, 3), "general", True, date(2026, 12, 31)
    )
    monkeypatch.setattr(results, "WINDOWS", (window,))
    for day in (date(2026, 11, 6), date(2026, 12, 13)):
        assert window.check_interval(day) == timedelta(hours=1)
        instant = datetime(day.year, day.month, day.day, 18, tzinfo=UTC)
        assert runner.jobs(instant)[runner.ELECTION_RESULTS_JOB].interval == (
            timedelta(hours=1)
        )


@pytest.mark.parametrize(
    "instant",
    (datetime(2027, 3, 10, 18, tzinfo=UTC), datetime(2027, 7, 10, 18, tzinfo=UTC)),
)
def test_notices_are_checked_every_15_minutes_all_year(instant):
    assert runner.jobs(instant)["notices"].interval == timedelta(minutes=15)


@pytest.mark.parametrize("code", [1, 75, 76, 2])
def test_health_only_reports_the_last_finished_attempt(sessions, monkeypatch, code):
    definition = job(review_exit=2)
    monkeypatch.setattr(runner, "jobs", lambda *args: {"test": definition})
    saved = {"finding_key": "earlier", "object_key": "private"}
    with sessions() as db:
        first = runner.claim_job(db, definition, now=NOW)
        assert first is not None
        runner.finish_job(db, first, code=2, now=NOW, finding=saved)
        assert runner.health(db, now=NOW)[0]["finding"] == saved
        later = NOW + timedelta(days=1)
        second = runner.claim_job(db, definition, now=later)
        assert second is not None
        runner.finish_job(db, second, code=code, now=later)
        report = runner.health(db, now=later)[0]
        assert report["finding"] is None
        assert report["last_checked_at"] == (later if code == 2 else NOW)
        assert db.get(SourceRefreshState, "test").finding == saved
        current = {"finding_key": "new"}
        third = runner.claim_job(db, definition, now=later, force=True)
        assert third is not None
        runner.finish_job(
            db, third, code=1, now=later + timedelta(seconds=1), finding=current
        )
        assert runner.health(db, now=later)[0]["finding"] == current
        db.delete(db.get(SourceRefreshAttempt, third.token))
        db.commit()
        assert runner.health(db, now=later)[0]["finding"] is None


@pytest.mark.parametrize("name", ["notices", "notice-amendments"])
def test_notice_runner_preserves_ballot_failure_and_empty_busy_deferral(name):
    import sys

    claim = runner.Claim(runner.jobs(NOW)[name], uuid.uuid4(), NOW)
    for code in (1, 76):
        finding = {"status": "failed", "notices_held": 484} if code == 1 else None
        command = f"print({json.dumps(finding)!r});" if finding else ""
        result = runner._run_with_report(
            claim, [sys.executable, "-c", command + f"raise SystemExit({code})"], {}
        )
        assert result.code == code and result.finding == finding


def test_health_reads_completed_review_even_if_state_copy_is_absent(
    sessions, monkeypatch
):
    definition = job(review_exit=2)
    monkeypatch.setattr(runner, "jobs", lambda *args: {"test": definition})
    evidence = {"finding_key": "verified"}
    with sessions() as db:
        first = runner.claim_job(db, definition, now=NOW)
        assert first is not None
        runner.finish_job(db, first, code=2, now=NOW, finding=evidence)
        state = db.get(SourceRefreshState, "test")
        assert state is not None
        state.finding = None
        db.commit()
        assert runner.claim_job(
            db, definition, now=NOW + timedelta(seconds=1), force=True
        )
        report = runner.health(db, now=NOW + timedelta(seconds=2))[0]
        assert report["running"] and report["finding"] == evidence


def test_late_rechecks_cannot_starve_payments_or_take_an_owned_lane(
    sessions, monkeypatch
):
    money = "campaign-money"
    checks = runner.CHECK_JOB
    definitions = {n: runner.jobs(NOW)[n] for n in (money, checks, "notices")}
    monkeypatch.setattr(runner, "jobs", lambda *a: definitions)
    monkeypatch.setattr(runner, "_money_checks_owed", lambda db: True)
    with sessions() as db:
        payment = SourceRefreshState(name=money, next_due_at=NOW - timedelta(hours=22))
        db.add_all(
            [
                payment,
                SourceRefreshState(name=checks, next_due_at=NOW - timedelta(hours=36)),
            ]
        )
        db.commit()
        assert set(runner.due_names(db, now=NOW)) == {money, "notices"}
        pending = SourceRefreshState(
            name=f"dispatch:{money}",
            last_status="dispatched",
            last_dispatched_at=NOW,
            next_due_at=NOW + timedelta(minutes=30),
        )
        db.add(pending)
        db.commit()
        assert money in runner.due_names(db, now=NOW)
        later = NOW + timedelta(minutes=10)
        assert checks in runner.due_names(db, now=later)
        assert money in runner.due_names(db, now=later, requested=money)
        assert money in runner.due_names(db, now=pending.next_due_at)
        assert payment.failures == 0 and payment.last_started_at is None
        payment.next_due_at = NOW + timedelta(hours=6)
        payment.last_status = "failed"
        payment.failures = 1
        db.commit()
        assert checks in runner.due_names(db, now=NOW)
        assert runner.claim_job(db, definitions[checks], now=NOW)
        payment.next_due_at = NOW
        db.commit()
        assert runner.due_names(db, now=NOW) == ["notices"]
