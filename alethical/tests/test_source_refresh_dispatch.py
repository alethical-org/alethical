"""Restricted dispatch, durable duplicate protection and harmless failure."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import threading
import uuid

import httpx
import pytest
from sqlalchemy import delete

from alethical.api.services import source_refresh_dispatch as service
from alethical.db.models import SourceRefreshState
from alethical.db.session import get_session_factory

NOW = datetime(2026, 10, 7, tzinfo=UTC)


@pytest.fixture(autouse=True)
def isolated(monkeypatch, seed_database):
    engine = get_session_factory().kw["bind"]
    SourceRefreshState.__table__.create(engine, checkfirst=True)
    with get_session_factory()() as db:
        db.execute(delete(SourceRefreshState))
        db.commit()
    monkeypatch.setenv("ALETHICAL_SOURCE_REFRESH_FAMILIES", '["supporting"]')
    monkeypatch.setenv("ALETHICAL_SOURCE_REFRESH_DISPATCH_ENABLED", "true")
    monkeypatch.setenv("ALETHICAL_SOURCE_REFRESH_APP_ID", "123")
    monkeypatch.setenv("ALETHICAL_SOURCE_REFRESH_INSTALLATION_ID", "456")
    monkeypatch.setenv("ALETHICAL_SOURCE_REFRESH_PRIVATE_KEY", "private-test-key")
    monkeypatch.setattr(service.jwt, "encode", lambda *a, **kw: "signed-test-jwt")
    real_jobs = service.jobs
    monkeypatch.setattr(service, "jobs", lambda *a: {"maps": real_jobs()["maps"]})
    monkeypatch.setattr(service, "due_names", lambda db, **kw: ["maps"])


def client_for(requests, *, dispatch=200, permissions=None):
    def handle(request):
        import json

        requests.append((request.url.path, json.loads(request.content)))
        if request.url.path.endswith("access_tokens"):
            assert request.headers["Authorization"] == "Bearer signed-test-jwt"
            return httpx.Response(
                201,
                json={
                    "token": "installation-test-token",
                    "permissions": permissions
                    or {"actions": "write", "metadata": "read"},
                },
            )
        assert request.headers["Authorization"] == "Bearer installation-test-token"
        return httpx.Response(dispatch, json={"workflow_run_id": 12345})

    return httpx.Client(transport=httpx.MockTransport(handle))


def test_fixed_workflow_scope_and_no_false_collection_success():
    requests = []
    with client_for(requests) as client:
        result = service.dispatch_due(get_session_factory(), now=NOW, client=client)
    assert result == [{"job": "maps", "status": "dispatched"}]
    assert requests == [
        (
            "/app/installations/456/access_tokens",
            {"repository_ids": [1188303032], "permissions": {"actions": "write"}},
        ),
        (
            "/repos/alethical-org/alethical/actions/workflows/source-record-refresh.yml/dispatches",
            {"ref": "main", "inputs": {"job": "maps"}},
        ),
    ]
    with get_session_factory()() as db:
        row = db.get(SourceRefreshState, "dispatch:maps")
        assert row.last_dispatched_at == NOW
        assert row.last_checked_at is None and row.last_succeeded_at is None
        assert row.progress == {"workflow_run_id": 12345}
        assert db.get(SourceRefreshState, "maps") is None


def test_cooldown_survives_next_process_and_then_retries():
    requests = []
    with client_for(requests) as client:
        service.dispatch_due(get_session_factory(), now=NOW, client=client)
        assert (
            service.dispatch_due(
                get_session_factory(), now=NOW + timedelta(minutes=29), client=client
            )
            == []
        )
        assert len(requests) == 2
        assert service.dispatch_due(
            get_session_factory(), now=NOW + timedelta(minutes=30), client=client
        )


def test_dispatch_honors_shortened_source_interval():
    with get_session_factory()() as db:
        db.add(
            SourceRefreshState(
                name="maps",
                next_due_at=NOW + timedelta(days=7),
                last_started_at=NOW - timedelta(days=8),
                last_checked_at=NOW - timedelta(days=8),
                last_status="succeeded",
                failures=0,
            )
        )
        db.commit()
    requests = []
    with client_for(requests) as client:
        assert service.dispatch_due(get_session_factory(), now=NOW, client=client)


def test_failure_retains_due_work_and_short_retry():
    requests = []
    with client_for(requests, dispatch=503) as client:
        assert (
            service.dispatch_due(get_session_factory(), now=NOW, client=client)[0][
                "status"
            ]
            == "dispatch_failed"
        )
        assert (
            service.dispatch_due(
                get_session_factory(), now=NOW + timedelta(minutes=4), client=client
            )
            == []
        )
    with get_session_factory()() as db:
        row = db.get(SourceRefreshState, "dispatch:maps")
        assert row.last_dispatched_at is None
        assert row.next_due_at == NOW + timedelta(minutes=5)
        assert row.failures == 1


@pytest.mark.parametrize("state", ["not_due", "running"])
def test_does_not_dispatch_future_or_running_job(state):
    with get_session_factory()() as db:
        db.add(
            SourceRefreshState(
                name="maps",
                next_due_at=NOW + timedelta(days=1) if state == "not_due" else NOW,
                lease_expires_at=NOW + timedelta(minutes=1)
                if state == "running"
                else None,
            )
        )
        db.commit()
    with client_for([]) as client:
        assert service.dispatch_due(get_session_factory(), now=NOW, client=client) == []


def test_concurrent_wakes_claim_once():
    barrier = threading.Barrier(2)

    def claim():
        barrier.wait()
        with get_session_factory()() as db:
            return service._claim(db, "maps", NOW)

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(lambda _: claim(), range(2)))
    assert sum(isinstance(value, uuid.UUID) for value in results) == 1


def test_interrupted_dispatch_recovers_after_lease():
    with get_session_factory()() as db:
        original = service._claim(db, "maps", NOW)
    with get_session_factory()() as db:
        assert service._claim(db, "maps", NOW + timedelta(minutes=4)) is None
    with get_session_factory()() as db:
        replacement = service._claim(db, "maps", NOW + timedelta(minutes=5))
        assert replacement is not None and replacement != original
    with get_session_factory()() as db:
        service._finish(db, "maps", original, NOW, True, 1)
        assert db.get(SourceRefreshState, "dispatch:maps").token == replacement


def test_rejects_broad_token_response():
    requests = []
    with client_for(
        requests, permissions={"actions": "write", "contents": "write"}
    ) as client:
        result = service.dispatch_due(get_session_factory(), now=NOW, client=client)
    assert result[0]["status"] == "dispatch_failed"
    assert len(requests) == 1


def test_disabled_by_default_and_no_personal_token_fallback(monkeypatch):
    monkeypatch.delenv("ALETHICAL_SOURCE_REFRESH_DISPATCH_ENABLED")
    monkeypatch.setenv("GITHUB_TOKEN", "broad-token-must-not-be-used")
    assert service.dispatch_due(None) == []
    monkeypatch.setenv("ALETHICAL_SOURCE_REFRESH_DISPATCH_ENABLED", "true")
    monkeypatch.delenv("ALETHICAL_SOURCE_REFRESH_PRIVATE_KEY")
    with pytest.raises(ValueError, match="incomplete"):
        service.dispatch_due(None)


def test_signing_claims_and_key_are_not_printable(monkeypatch):
    calls = []

    def encode(payload, key, algorithm):
        calls.append((payload, key, algorithm))
        return "signed-test-jwt"

    monkeypatch.setattr(service.jwt, "encode", encode)
    config = service.configuration()
    assert "private-test-key" not in repr(config)
    with client_for([]) as client:
        service.installation_token(client, config, NOW)
    assert calls == [
        (
            {
                "iat": int(NOW.timestamp()) - 60,
                "exp": int(NOW.timestamp()) + 540,
                "iss": "123",
            },
            "private-test-key",
            "RS256",
        )
    ]


def test_http_timeout_is_retryable_without_retaining_exception():
    def timeout(request):
        raise httpx.ReadTimeout("private-response-must-not-be-stored")

    with httpx.Client(transport=httpx.MockTransport(timeout)) as client:
        result = service.dispatch_due(get_session_factory(), now=NOW, client=client)
    assert result == [{"job": "maps", "status": "dispatch_failed"}]
    with get_session_factory()() as db:
        row = db.get(SourceRefreshState, "dispatch:maps")
        assert row.finding is None and row.progress == {}
        assert row.token is None and row.lease_expires_at is None


def test_legacy_accepted_response_and_stop_event():
    stop = threading.Event()
    stop.set()
    with client_for([], dispatch=204) as client:
        assert (
            service.dispatch_due(
                get_session_factory(), now=NOW, client=client, stop_event=stop
            )
            == []
        )
        assert (
            service.dispatch_due(
                get_session_factory(), now=NOW, client=client, max_dispatches=0
            )
            == []
        )
        assert (
            service.dispatch_due(get_session_factory(), now=NOW, client=client)[0][
                "status"
            ]
            == "dispatched"
        )
    with get_session_factory()() as db:
        assert db.get(SourceRefreshState, "dispatch:maps").progress == {}


def test_busy_lane_prevents_waking_competing_job(monkeypatch):
    from dataclasses import replace

    job = replace(service.jobs()["maps"], lane="campaign")
    monkeypatch.setattr(service, "jobs", lambda *a: {"maps": job})
    with get_session_factory()() as db:
        db.add(
            SourceRefreshState(
                name="lane:campaign",
                next_due_at=NOW,
                lease_expires_at=NOW + timedelta(minutes=1),
            )
        )
        db.commit()
    with client_for([]) as client:
        assert service.dispatch_due(get_session_factory(), now=NOW, client=client) == []


def test_finished_bounded_turn_can_resume_before_queued_request_cooldown():
    requests = []
    with client_for(requests) as client:
        assert service.dispatch_due(get_session_factory(), now=NOW, client=client)
        with get_session_factory()() as db:
            db.add(
                SourceRefreshState(
                    name="maps",
                    next_due_at=NOW,
                    last_started_at=NOW + timedelta(seconds=10),
                    last_finished_at=NOW + timedelta(seconds=20),
                    last_status="continuing",
                    failures=0,
                )
            )
            db.commit()
        assert service.dispatch_due(
            get_session_factory(), now=NOW + timedelta(minutes=1), client=client
        )
        # The second request has not been claimed. Its cooldown still prevents a duplicate.
        assert (
            service.dispatch_due(
                get_session_factory(), now=NOW + timedelta(minutes=2), client=client
            )
            == []
        )
    with get_session_factory()() as db:
        assert db.get(SourceRefreshState, "maps").last_checked_at is None


def test_dispatch_does_not_fetch_source_resume_inventory():
    from sqlalchemy import event

    factory = get_session_factory()
    engine = factory.kw["bind"]
    with factory() as db:
        db.add(
            SourceRefreshState(
                name="maps", next_due_at=NOW, progress={"inventory": ["x" * 4096] * 100}
            )
        )
        db.commit()
    sent = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            sent.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        with client_for([]) as client:
            assert service.dispatch_due(factory, now=NOW, client=client) == [
                {"job": "maps", "status": "dispatched"}
            ]
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert sent
    assert not any(
        "source_refresh_state.progress AS" in sql
        or "source_refresh_state.progress," in sql
        for sql in sent
    )


@pytest.mark.parametrize("previous_response", [200, 503])
def test_earlier_dispatch_without_start_does_not_consume_release_window(
    monkeypatch, previous_response
):
    from alethical.pipeline import record_refresh as runner

    boundary = datetime(2027, 2, 2, 14, tzinfo=UTC)
    monkeypatch.setenv("ALETHICAL_SOURCE_REFRESH_FAMILIES", '["campaign"]')
    monkeypatch.setattr(service, "jobs", runner.jobs)
    monkeypatch.setattr(service, "due_names", runner.due_names)
    requests = []
    with client_for(requests, dispatch=previous_response) as client:
        prior = service.dispatch_due(
            get_session_factory(),
            now=boundary - timedelta(minutes=1),
            client=client,
            max_dispatches=20,
        )
    assert "campaign-money" in {r["job"] for r in prior}
    with client_for(requests) as client:
        due = service.dispatch_due(
            get_session_factory(), now=boundary, client=client, max_dispatches=2
        )
        assert [r["job"] for r in due] == ["campaign-release", "campaign-money"]
        # The new dispatch gets its normal duplicate protection.
        again = service.dispatch_due(
            get_session_factory(),
            now=boundary + timedelta(minutes=1),
            client=client,
            max_dispatches=20,
        )
        assert not {"campaign-release", "campaign-money"}.intersection(
            r["job"] for r in again
        )


def test_release_dispatch_keeps_in_flight_claims(monkeypatch):
    from alethical.pipeline import record_refresh as runner

    at = datetime(2027, 2, 2, 14, tzinfo=UTC)
    monkeypatch.setenv("ALETHICAL_SOURCE_REFRESH_FAMILIES", '["campaign"]')
    monkeypatch.setattr(service, "jobs", runner.jobs)
    with get_session_factory()() as db:
        held = service._claim(db, "campaign-money", at - timedelta(seconds=1))
        assert held and service._claim(db, "campaign-money", at) is None
        service._finish(
            db, "campaign-money", held, at - timedelta(seconds=1), True, 123
        )
        assert service._claim(db, "campaign-money", at)


@pytest.mark.parametrize("phase", ["due", "claim"])
def test_confirmed_named_skip_releases_only_its_dispatch(monkeypatch, phase):
    """A delayed worker lost the lane after dispatch. No collector ran."""
    from alethical.pipeline import record_refresh as runner
    from scripts import refresh_public_records as command

    sessions = get_session_factory()
    now = datetime.now(UTC)
    with client_for([]) as client:
        service.dispatch_due(sessions, now=now, client=client)
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    monkeypatch.setenv("GITHUB_RUN_ID", "12345")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setattr(command, "database_url_for_target", lambda _: "unused")
    monkeypatch.setattr(
        command, "create_engine", lambda *_a, **_kw: sessions.kw["bind"]
    )
    monkeypatch.setattr(command, "due_names", lambda _, **kw: ["zip"])
    monkeypatch.setattr(runner, "claim_job", lambda *_a, **_kw: None)
    args = ["worker", "--target", "production", "--job", "maps"]
    monkeypatch.setattr(
        command.sys, "argv", args + (["--due"] if phase == "due" else [])
    )
    assert command.main() == 0
    with sessions() as db:
        dispatch = db.get(SourceRefreshState, "dispatch:maps")
        assert dispatch.last_dispatched_at == now
        assert dispatch.last_succeeded_at is None and dispatch.last_checked_at is None
        assert dispatch.next_due_at < now + timedelta(minutes=2)
        assert db.get(SourceRefreshState, "maps") is None
    with client_for([]) as client:
        assert service.dispatch_due(
            sessions, now=now + timedelta(minutes=2), client=client
        )


@pytest.mark.parametrize(
    "run,attempt", [("12344", "1"), ("12345", "2"), ("", "1"), ("oops", "1")]
)
def test_late_or_unknown_skip_preserves_the_newer_cooldown(monkeypatch, run, attempt):
    from alethical.pipeline import record_refresh as runner

    sessions = get_session_factory()
    with client_for([]) as client:
        service.dispatch_due(sessions, now=NOW, client=client)
        monkeypatch.setenv("GITHUB_RUN_ID", run)
        monkeypatch.setenv("GITHUB_RUN_ATTEMPT", attempt)
        monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
        with sessions() as db:
            runner.acknowledge_skipped_dispatch(
                db, "maps", now=NOW + timedelta(minutes=1)
            )
        assert not service.dispatch_due(
            sessions, now=NOW + timedelta(minutes=4), client=client
        )


def test_skip_cannot_release_pending_claim_or_advance_the_collection(monkeypatch):
    from alethical.pipeline import record_refresh as runner

    sessions = get_session_factory()
    with client_for([]) as client:
        service.dispatch_due(sessions, now=NOW, client=client)
    monkeypatch.setenv("GITHUB_RUN_ID", "12345")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    with sessions() as db:
        source = SourceRefreshState(name="maps", next_due_at=NOW, failures=2)
        db.add(source)
        dispatch = db.get(SourceRefreshState, "dispatch:maps")
        dispatch.token = uuid.uuid4()
        dispatch.lease_expires_at = NOW + timedelta(minutes=5)
        deadline = dispatch.next_due_at
        db.commit()
        runner.acknowledge_skipped_dispatch(db, "maps", now=NOW)
        assert dispatch.next_due_at == deadline
        assert source.next_due_at == NOW and source.failures == 2
        assert source.last_started_at is None
        dispatch.token = dispatch.lease_expires_at = None
        db.commit()
        runner.acknowledge_skipped_dispatch(db, "maps", now=NOW)
        runner.acknowledge_skipped_dispatch(db, "maps", now=NOW + timedelta(seconds=30))
        assert dispatch.next_due_at == NOW + timedelta(minutes=1)
        assert source.next_due_at == NOW and source.failures == 2
        assert source.last_started_at is None
