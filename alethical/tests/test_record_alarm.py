"""The alarm is independent of the collector and does not publish private details."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from alethical.api.main import create_app
from alethical.api.services import record_alarm as alarm


def test_only_reports_a_recent_success_and_never_runs_db_on_request(monkeypatch):
    monkeypatch.delenv("RAILWAY_ENVIRONMENT_NAME", raising=False)
    monkeypatch.delenv("ALETHICAL_SOURCE_REFRESH_DISPATCH_ENABLED", raising=False)
    monkeypatch.setattr(
        alarm, "observe", lambda **kw: pytest.fail("unexpected DB read")
    )
    app = create_app()
    with TestClient(app) as client:
        assert client.get("/record-updates/health").status_code == 503
        now = datetime.now(UTC)
        for code, age, ok in [(200, 0, True), (503, 0, False), (503, 181, True)]:
            app.state.record_alarm = alarm.Sample(now - timedelta(seconds=age), ok)
            res = client.get("/record-updates/health")
            assert res.status_code == code
            assert res.headers["cache-control"] == "no-store"
            assert res.json() == {"ok": code == 200}
            assert client.get("/healthz").status_code == 200


def test_silent_monitor_or_wrong_clock_is_unhealthy():
    now = datetime.now(UTC)
    assert not alarm.Sample(now, True).healthy(now - timedelta(seconds=1))
    assert not alarm.Sample(now, True).healthy(now + timedelta(minutes=3))


def test_stopped_dispatch_is_not_masked_by_known_feed_issue(monkeypatch):
    sent = []
    monkeypatch.setattr(
        alarm,
        "capture_operational_error",
        lambda exc, **kw: sent.append(kw["operation"]) or "event",
    )
    now = datetime.now(UTC)
    alerts = alarm.Alerts()
    alerts.update({"campaign-money"}, now)
    alerts.update({"campaign-money"}, now + timedelta(seconds=60))
    alerts.update({"updater_outage"}, now + timedelta(seconds=120))
    assert sent == ["campaign-money", "updater_outage"]
    alerts.update(set(), now + timedelta(hours=1))
    alerts.update({"updater_outage"}, now + timedelta(hours=2))
    assert len(sent) == 2
    alerts.update({"updater_outage"}, now + timedelta(hours=25))
    assert sent[-1] == "updater_outage" and len(sent) == 3


def test_failed_database_does_not_pass_or_send_raw_error(monkeypatch):
    def fail(**kwargs):
        raise RuntimeError("private connection string")

    monkeypatch.setattr(alarm, "observe", fail)
    errors = []
    monkeypatch.setattr(
        alarm,
        "capture_operational_error",
        lambda ex, **kw: errors.append((str(ex), ex.__context__, kw)) or "event",
    )
    result = alarm.tick(alarm.Alerts())
    assert not result.ok
    assert errors[0][1] is None
    assert "private" not in repr(errors)
    assert errors[0][2]["operation"] == "watch_unavailable"


def test_unhealthy_monitor_does_not_prevent_other_services(monkeypatch):
    def fail(*args, **kw):
        raise RuntimeError("Sentry unreachable")

    monkeypatch.setattr(alarm, "capture_operational_error", fail)
    monkeypatch.setattr(alarm, "observe", lambda **kw: {"updater_outage"})
    assert not alarm.tick(alarm.Alerts()).ok


@pytest.mark.asyncio
async def test_alarm_survives_failure_and_stops_with_api(monkeypatch):
    import asyncio

    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "production")
    monkeypatch.setattr(alarm, "INTERVAL", 0.01)
    app = SimpleNamespace(state=SimpleNamespace())
    seen = []

    def observe(**kw):
        seen.append(1)
        if len(seen) == 1:
            raise RuntimeError("read failed")
        return set()

    monkeypatch.setattr(alarm, "observe", observe)
    monkeypatch.setattr(alarm, "national_fcc_problems", lambda now: set())
    monkeypatch.setattr(alarm, "capture_operational_error", lambda *a, **kw: "event")
    async with alarm.record_alarm_lifespan(app):
        async with asyncio.timeout(3):
            while (
                not getattr(app.state, "record_alarm", None)
                or not app.state.record_alarm.ok
            ):
                await asyncio.sleep(0.01)
    n = len(seen)
    await asyncio.sleep(0.05)
    assert n >= 2 and len(seen) == n


def test_missing_reporter_retries_without_logging_every_minute(monkeypatch):
    sent = []
    monkeypatch.setattr(
        alarm, "capture_operational_error", lambda *a, **kw: sent.append(kw)
    )
    alerts = alarm.Alerts()
    now = datetime.now(UTC)
    for minute in (0, 1, 2, 5):
        alerts.update({"updater_outage"}, now + timedelta(minutes=minute))
    assert len(sent) == 2


def test_national_fcc_watch_only_reads_dates_and_counts(monkeypatch):
    from contextlib import nullcontext
    from alethical.api.services import finance_national_search as search

    now = datetime(2026, 12, 16, 3, tzinfo=UTC)  # still Dec 15 in Eastern time
    release = SimpleNamespace(
        index_through=now.date() - timedelta(days=3),
        saved_updated=now.date(),
        filings=9,
        saved=7,
        unavailable=1,
        unchecked=1,
    )
    expires = now + timedelta(days=2)

    def execute(statement):
        query = str(statement).lower()
        assert "token" not in query and "object_key" not in query
        if "read_grant" in query:
            return SimpleNamespace(scalar_one_or_none=lambda: expires)
        return SimpleNamespace(one_or_none=lambda: release)

    db = SimpleNamespace(execute=execute)
    monkeypatch.setattr(alarm, "get_session_factory", lambda: lambda: nullcontext(db))
    monkeypatch.setattr(search, "FILES", SimpleNamespace(failed=None))
    assert alarm.national_fcc_problems(now) == set()
    expires = now + timedelta(hours=23)
    release.index_through -= timedelta(days=1)
    release.saved_updated -= timedelta(days=3)
    release.saved += 1
    search.FILES.failed = "private detail"
    assert alarm.national_fcc_problems(now) == {
        "national-fcc-access",
        "national-fcc-index",
        "national-fcc-originals",
        "national-fcc-counts",
        "national-fcc-load",
    }
    expires = release = search.FILES.failed = None
    assert alarm.national_fcc_problems(now) == {
        "national-fcc-access",
        "national-fcc-release",
    }


def test_national_fcc_failure_is_private_and_does_not_mask_other_feeds(
    monkeypatch, caplog
):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "production")
    monkeypatch.setattr(alarm, "observe", lambda **kw: {"fcc"})

    def denied(now):
        raise PermissionError("private database error")

    monkeypatch.setattr(alarm, "national_fcc_problems", denied)
    sent = []
    monkeypatch.setattr(
        alarm,
        "capture_operational_error",
        lambda *a, **kw: sent.append(kw["operation"]) or "event",
    )
    alerts = alarm.Alerts()
    assert alarm.tick(alerts).ok and alarm.tick(alerts).ok
    assert sent == ["fcc", "national-fcc-watch-unavailable"]
    assert "private database error" not in caplog.text
