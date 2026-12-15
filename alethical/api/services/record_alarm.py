"""Observe collection from the hosted API, independently of the GitHub worker.

No request launches a probe, gets record details, or affects deployment readiness.
Only code-owned problem names are passed to the existing error reporter.
"""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
import logging
import os

from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from alethical.db.session import get_session_factory
from alethical.monitoring import capture_operational_error

logger = logging.getLogger(__name__)
INTERVAL = 60
MAX_AGE = timedelta(minutes=3)
REPEAT = timedelta(days=1)
SYSTEM = {"updater_outage", "configuration_error", "watch_unavailable"}


@dataclass(frozen=True)
class Sample:
    checked_at: datetime
    ok: bool

    def healthy(self, now: datetime) -> bool:
        return self.ok and timedelta(0) <= now - self.checked_at < MAX_AGE


async def record_updates_health(request: Request) -> JSONResponse:
    """Is the shared updater observable and running? Feed details stay private."""
    sample = getattr(request.app.state, "record_alarm", None)
    ok = sample is not None and sample.healthy(datetime.now(UTC))
    return JSONResponse(
        {"ok": ok},
        status_code=200 if ok else 503,
        headers={"Cache-Control": "no-store"},
    )


@dataclass
class Alerts:
    last: dict[str, datetime] = field(default_factory=dict)

    def update(self, problems: set[str], now: datetime) -> None:
        # Keep the quiet period through transient recoveries and workflow retries.
        self.last = {k: t for k, t in self.last.items() if now - t < REPEAT}
        for name in sorted(problems):
            if name in self.last:
                continue
            logger.error("Public record update needs attention: %s", name)
            try:
                event = capture_operational_error(
                    RuntimeError("Public record update needs attention"),
                    area="ingestion",
                    operation=name,
                )
            except Exception:
                logger.error("Unable to report public record failure")
                continue
            if event:
                self.last[name] = now


def observe(*, now: datetime) -> set[str]:
    # A broken collector import should stop this sample, not the API.
    from alethical.api.services.record_watch import assess_record_watch
    from alethical.api.services.expected_reports import expected_report_problems

    with get_session_factory()() as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        db.execute(text("SET LOCAL statement_timeout = '5s'"))
        watch = assess_record_watch(db, now=now, require_dispatch=True)
        if watch["status"] in SYSTEM:
            return {watch["status"]}
        problems = {
            feed["name"]
            for feed in watch["feeds"]
            if feed["overdue"] or feed["status"] == "failed"
        }
        if any(
            f["family"] == "campaign" and f["status"] != "disabled"
            for f in watch["feeds"]
        ):
            problems.update(p["name"] for p in expected_report_problems(db, now=now))
        return problems


def tick(alerts: Alerts) -> Sample:
    now = datetime.now(UTC)
    try:
        problems = observe(now=now)
    except Exception:
        # No exception chain or connection details in telemetry.
        problems = {"watch_unavailable"}
    alerts.update(problems, now)
    return Sample(now, not SYSTEM.intersection(problems))


@asynccontextmanager
async def record_alarm_lifespan(app):
    if os.getenv("RAILWAY_ENVIRONMENT_NAME", "").lower() != "production":
        yield
        return
    stop = asyncio.Event()
    alerts = Alerts()

    async def worker():
        while not stop.is_set():
            app.state.record_alarm = await asyncio.to_thread(tick, alerts)
            try:
                await asyncio.wait_for(stop.wait(), timeout=INTERVAL)
            except TimeoutError:
                pass

    task = asyncio.create_task(worker())
    try:
        yield
    finally:
        stop.set()
        await task
