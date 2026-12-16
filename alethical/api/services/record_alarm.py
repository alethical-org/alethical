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
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy import select, text

from alethical.db.session import get_session_factory
from alethical.monitoring import capture_operational_error
from alethical.release import release_commit

if TYPE_CHECKING:
    from alethical.api.services.record_delivery import Failure

logger = logging.getLogger(__name__)
INTERVAL = 60
DELIVERY_START = 60
DELIVERY_INTERVAL = 300
DELIVERY_HISTORY_AGE = timedelta(seconds=3 * DELIVERY_INTERVAL)
DELIVERY_RELEASE_LIMIT = timedelta(minutes=15)
DELIVERY_RELEASE_SETTLE = timedelta(seconds=360)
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
    retry_after: dict[str, datetime] = field(default_factory=dict)
    history: dict = field(default_factory=dict)

    def update(self, problems: set[str], now: datetime) -> None:
        # Keep the quiet period through transient recoveries and workflow retries.
        self.retry_after = {k: t for k, t in self.retry_after.items() if now < t}
        for name in sorted(problems):
            if name in self.retry_after:
                continue
            self.retry_after[name] = now + timedelta(minutes=5)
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
                self.retry_after[name] = now + REPEAT


def observe(*, now: datetime, history: dict | None = None) -> set[str]:
    # A broken collector import should stop this sample, not the API.
    from alethical.api.services.record_watch import assess_record_watch

    with get_session_factory()() as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        db.execute(text("SET LOCAL statement_timeout = '5s'"))
        watch = assess_record_watch(db, now=now, require_dispatch=True, history=history)
        if watch["status"] in SYSTEM:
            return {watch["status"]}
        problems = {
            feed["name"]
            for feed in watch["feeds"]
            if feed["overdue"] or feed["status"] == "failed"
        }
        return problems


def national_fcc_problems(now: datetime) -> set[str]:
    """Check the separate national search without reading credentials or files."""
    from alethical.api.services.finance_national_search import FILES
    from alethical.db.models import NationalFCCReadGrant as Grant
    from alethical.db.models import NationalFCCSearchRelease as Release
    from alethical.pipeline.national_fcc_read_grant import PURPOSE

    with get_session_factory()() as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        db.execute(text("SET LOCAL statement_timeout = '5s'"))
        expires = db.execute(
            select(Grant.expires_at).where(Grant.purpose == PURPOSE)
        ).scalar_one_or_none()
        release = db.execute(
            select(
                Release.filings,
                Release.saved,
                Release.unavailable,
                Release.unchecked,
                Release.index_through,
                Release.saved_updated,
            ).where(Release.active)
        ).one_or_none()

    problems = set()
    if expires is None or expires <= now + timedelta(days=1):
        problems.add("national-fcc-access")
    if FILES.failed:
        problems.add("national-fcc-load")
    if release is None:
        return problems | {"national-fcc-release"}
    counts = (release.saved, release.unavailable, release.unchecked)
    if release.filings <= 0 or min(counts) < 0 or sum(counts) != release.filings:
        problems.add("national-fcc-counts")
    # The FCC publishes completed Eastern days. Allow one missed daily cycle.
    today = now.astimezone(ZoneInfo("America/New_York")).date()
    if not 1 <= (today - release.index_through).days <= 2:
        problems.add("national-fcc-index")
    age = (now.astimezone(UTC).date() - release.saved_updated).days
    if age < 0 or (release.unchecked and age > 2):
        problems.add("national-fcc-originals")
    return problems


def tick(alerts: Alerts) -> Sample:
    now = datetime.now(UTC)
    try:
        problems = observe(now=now, history=alerts.history)
    except Exception:
        # No exception chain or connection details in telemetry.
        problems = {"watch_unavailable"}
    if os.getenv("RAILWAY_ENVIRONMENT_NAME", "").lower() == "production":
        try:
            problems.update(national_fcc_problems(now))
        except Exception:
            problems.add("national-fcc-watch-unavailable")
    alerts.update(problems, now)
    return Sample(now, not SYSTEM.intersection(problems))


@dataclass
class DeliveryAlerts(Alerts):
    commit: str | None = field(default_factory=release_commit)
    started_at: datetime | None = None
    ready_at: datetime | None = None
    recent: list[tuple[datetime, set["Failure"]]] = field(default_factory=list)


def delivery_tick(alerts: DeliveryAlerts, *, now: datetime | None = None) -> None:
    now = datetime.now(UTC) if now is None else now
    if alerts.started_at is None:
        alerts.started_at = now
    try:
        from alethical.api.services.record_delivery import delivery_problems
        from alethical.db.session import get_engine
        from alethical.pipeline.record_refresh import enabled_families

        sample = delivery_problems(
            get_engine(),
            enabled_families(),
            now,
            expected_release=alerts.commit if alerts.ready_at is None else None,
        )
    except Exception:
        alerts.update({"delivery-unavailable"}, now)
        alerts.recent = [*alerts.recent[-1:], (now, set())]
        return

    if sample.release_ready and alerts.ready_at is None:
        alerts.ready_at = now
    release_timed_out = now - alerts.started_at >= DELIVERY_RELEASE_LIMIT
    content_ready = (
        alerts.commit is None
        or (alerts.ready_at is None and release_timed_out)
        or (
            alerts.ready_at is not None
            and now - alerts.ready_at >= DELIVERY_RELEASE_SETTLE
        )
    )
    problems = set()
    if alerts.commit is None:
        problems.add("delivery-version-unknown")
    elif release_timed_out and alerts.ready_at is None:
        problems.add("delivery-version-unavailable")

    failures = set(sample.failures)
    for failure in failures:
        if not failure.path:
            problems.add(failure.operation)
        elif failure.reason != "content" or content_ready:
            # An old deployment's response cannot confirm a bad new response.
            ready_since = alerts.ready_at if failure.reason == "content" else None
            # A busy source can change the selected record on every pass.
            # Confirm a repeat on one address, or a sustained failure across
            # all three checks for the same reader operation and reason.
            repeated = any(
                failure in prior
                and checked < now
                and (ready_since is None or checked >= ready_since)
                and failure.confirmation_delay <= now - checked <= DELIVERY_HISTORY_AGE
                for checked, prior in alerts.recent
            )
            sustained = (
                len(alerts.recent) == 2
                and failure.confirmation_delay
                <= now - alerts.recent[0][0]
                <= DELIVERY_HISTORY_AGE
                and alerts.recent[0][0] < alerts.recent[1][0] < now
                and (ready_since is None or alerts.recent[0][0] >= ready_since)
                and all(
                    any(
                        item.path
                        and item.name == failure.name
                        and item.reason == failure.reason
                        for item in prior
                    )
                    for _, prior in alerts.recent
                )
            )
            if repeated or sustained:
                problems.add(failure.operation)
    alerts.recent = [*alerts.recent[-1:], (now, failures)]
    alerts.update(problems, now)


async def _delivery_worker(stop: asyncio.Event):
    # Keep reader checks off the collector heartbeat. A slow public route must
    # never keep a missed start or lost database access from being reported.
    alerts = DeliveryAlerts()
    delay = DELIVERY_START
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=delay)
            return
        except TimeoutError:
            pass
        await asyncio.to_thread(delivery_tick, alerts)
        delay = DELIVERY_INTERVAL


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
    delivery = asyncio.create_task(_delivery_worker(stop))
    try:
        yield
    finally:
        stop.set()
        await asyncio.gather(task, delivery)
