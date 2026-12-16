"""Read durable public-record update evidence without waking any collector."""

from datetime import UTC, datetime, timedelta
from typing import TypedDict

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session, defer

from alethical.api.services.source_refresh_dispatch import configuration
from alethical.db.models import SourceRefreshAttempt, SourceRefreshState
from alethical.pipeline.record_refresh import (
    CHECK_JOB,
    FAMILIES,
    RELEASE_JOB,
    CLEARING_JOB,
    RefreshJob,
    _money_checks_owed,
    _next_due_at,
    enabled_families,
    job_family,
    jobs,
)
from alethical.pipeline.source_record_clearing import MARKERS

START_GRACE = timedelta(minutes=4)  # Leave 1 minute for the next sample.
_CONDITIONAL = {CHECK_JOB, CLEARING_JOB}


class FeedHealth(TypedDict):
    name: str
    family: str
    status: str
    reason: str | None
    next_due_at: datetime | None
    last_dispatched_at: datetime | None
    last_started_at: datetime | None
    last_checked_at: datetime | None
    last_succeeded_at: datetime | None
    overdue: bool
    stale: bool
    backlogged: bool
    review_required: bool


class RecordWatch(TypedDict):
    status: str
    reason: str | None
    checked_at: datetime
    feeds: list[FeedHealth]


def _health(
    job: RefreshJob,
    *,
    status: str,
    reason: str | None = None,
    row: SourceRefreshState | None = None,
    dispatched_at: datetime | None = None,
    due_at: datetime | None = None,
) -> FeedHealth:
    return {
        "name": job.name,
        "family": job_family(job.name),
        "status": status,
        "reason": reason,
        "next_due_at": due_at,
        "last_dispatched_at": dispatched_at,
        "last_started_at": row.last_started_at if row else None,
        "last_checked_at": row.last_checked_at if row else None,
        "last_succeeded_at": row.last_succeeded_at if row else None,
        "overdue": False,
        "stale": False,
        "backlogged": False,
        "review_required": bool(row and row.last_status == "review_required"),
    }


def _feed_health(
    job: RefreshJob,
    *,
    now: datetime,
    rows: dict[str, SourceRefreshState],
    running: set[str],
    occupied_lanes: set[str],
    due_at: datetime | None,
    backlogged: bool,
) -> FeedHealth:
    row = rows.get(job.name)
    dispatch = rows.get(f"dispatch:{job.name}")
    result = _health(
        job,
        status="waiting",
        row=row,
        dispatched_at=dispatch.last_dispatched_at if dispatch else None,
        due_at=due_at,
    )
    result["backlogged"] = backlogged or bool(
        row and row.last_status in {"failed", "continuing"}
    )
    # Old data and a missed turn are different. A live turn may have stale
    # coverage while progressing, and a successful quiet turn is a fresh check.
    checked_at = result["last_checked_at"]
    result["stale"] = bool(
        checked_at and now >= checked_at + job.interval + job.timeout + START_GRACE
    )
    if job.name in running and row and row.last_started_at:
        if now < row.last_started_at + job.timeout + START_GRACE:
            if row.last_status == "failed":
                result["status"] = "failed"
                result["reason"] = "retry_in_progress"
            else:
                result["status"] = "running"
            return result
        result["status"] = "stalled"
        result["reason"] = "collector_timed_out"
        result["overdue"] = True
        return result
    if (
        row
        and row.last_started_at
        and (not row.last_finished_at or row.last_started_at > row.last_finished_at)
    ):
        result["status"] = "stalled"
        result["reason"] = "collector_interrupted"
        result["overdue"] = True
        return result
    if row and row.last_status == "failed":
        result["status"] = "failed"
        result["reason"] = "source_check_failed"
        result["overdue"] = bool(due_at and now >= due_at + START_GRACE)
        return result
    if job.lane in occupied_lanes and (due_at is None or due_at <= now):
        result["status"] = "waiting"
        result["reason"] = "shared_lane_busy"
        return result
    if due_at is None or now >= due_at + START_GRACE:
        result["status"] = "stalled"
        result["overdue"] = True
        last_dispatch = result["last_dispatched_at"]
        last_start = result["last_started_at"]
        failed_dispatch_at = (
            dispatch.last_finished_at or dispatch.last_started_at
            if dispatch and dispatch.last_status == "dispatch_failed"
            else None
        )
        result["reason"] = (
            "collection_not_scheduled" if due_at is None else "collection_not_started"
        )
        if failed_dispatch_at and (due_at is None or failed_dispatch_at >= due_at):
            result["reason"] = "dispatch_failed"
        elif (
            last_dispatch
            and (due_at is None or last_dispatch >= due_at)
            and (last_start is None or last_dispatch > last_start)
        ):
            result["reason"] = "dispatched_without_collection"
        return result
    if row and row.last_status in {
        "succeeded",
        "review_required",
        "continuing",
        "deferred",
    }:
        result["status"] = row.last_status
    return result


def _growing_backlog(db: Session, name: str) -> bool:
    """Detect growth on successive completed reads, not a single review hold."""
    attempt = SourceRefreshAttempt
    field = "backlog" if name == "fcc" else "board_ahead_count"
    observations = db.scalars(
        select(attempt.finding[field])
        .where(
            attempt.name == name,
            attempt.status.in_(("succeeded", "review_required")),
            attempt.finished_at.is_not(None),
        )
        .order_by(attempt.finished_at.desc())
        .limit(3)
    )
    counts = []
    for observation in observations:
        if isinstance(observation, dict):
            observation = sum(
                n for n in observation.values() if type(n) is int and n >= 0
            )
        if type(observation) is not int:
            return False
        counts.append(observation)
    return len(counts) == 3 and counts[0] > counts[1] > counts[2]


def assess_record_watch(
    db: Session,
    *,
    now: datetime | None = None,
    require_dispatch: bool = False,
    history: dict | None = None,
) -> RecordWatch:
    """Distinguish missed starts, failed checks, and known review work.

    The independent production watch requires the API wake configuration.
    Inactive families have no expected work. Database errors reach the caller.
    """
    now = now or datetime.now(UTC)
    result: RecordWatch = {
        "status": "healthy",
        "reason": None,
        "checked_at": now,
        "feeds": [],
    }
    try:
        families = enabled_families()
    except ValueError:
        return {**result, "status": "configuration_error", "reason": "invalid_families"}
    try:
        dispatch_enabled = configuration() is not None
    except ValueError:
        return {**result, "status": "configuration_error", "reason": "invalid_dispatch"}
    if not families:
        if require_dispatch or dispatch_enabled:
            return {
                **result,
                "status": "configuration_error",
                "reason": "no_enabled_families",
            }
        return {**result, "status": "inactive"}

    definitions = jobs(now)
    active = {
        name: job
        for name, job in definitions.items()
        if name == CLEARING_JOB or job_family(name) in families
    }
    names = (
        set(active)
        | {f"dispatch:{name}" for name in active}
        | {f"signal:{name}" for name in active}
        | {f"lane:{job.lane}" for job in active.values() if job.lane}
        | set(MARKERS)
    )
    # One narrow lookup for the finite job registry. Active leases must match
    # their own attempt, and current evidence never needs the full job history.
    state = SourceRefreshState
    attempt = SourceRefreshAttempt
    evidence = db.execute(
        select(
            state,
            attempt.started_at,
            case((state.name == RELEASE_JOB, state.finding["complete"])),
            case((state.name == "fcc", state.finding["backlog"])),
            case(
                (
                    state.name == "campaign-completion",
                    state.finding["board_ahead_count"],
                )
            ),
        )
        .options(
            defer(state.progress, raiseload=True), defer(state.finding, raiseload=True)
        )
        .outerjoin(
            attempt,
            and_(
                attempt.id == state.token,
                attempt.name == state.name,
                attempt.status == "running",
                attempt.finished_at.is_(None),
            ),
        )
        .where(state.name.in_(names))
    ).all()
    rows = {row.name: row for row, _, _, _, _ in evidence}
    release_complete = any(
        row.name == RELEASE_JOB and complete is True
        for row, _, complete, _, _ in evidence
    )
    running = {
        row.name
        for row, started_at, _, _, _ in evidence
        if started_at
        and row.last_started_at == started_at
        and row.lease_expires_at
        and row.lease_expires_at > now
    }
    occupied_lanes = {
        lane for name in running if name in active and (lane := active[name].lane)
    }
    occupied_lanes.update(
        job.lane
        for job in active.values()
        if job.lane
        and (lane := rows.get(f"lane:{job.lane}"))
        and lane.lease_expires_at
        and lane.lease_expires_at > now
    )
    held_backlog = {
        row.name
        for row, _, _, fcc_backlog, board_ahead_count in evidence
        if (
            isinstance(fcc_backlog, dict)
            and any(type(count) is int and count > 0 for count in fcc_backlog.values())
        )
        or (type(board_ahead_count) is int and board_ahead_count > 0)
    }
    clearing_since = min(
        (rows[name].next_due_at for name in MARKERS if name in rows), default=None
    )
    rechecks_owed = CHECK_JOB in active and _money_checks_owed(db)
    rechecks_held = False
    if CHECK_JOB in active and not rechecks_owed:
        from alethical.pipeline.campaign_finance_refresh import (
            RECHECK_PENDING_KEY,
            state_get,
        )

        rechecks_held = bool(state_get(db, RECHECK_PENDING_KEY))
    for name, job in definitions.items():
        if name not in active:
            result["feeds"].append(_health(job, status="disabled"))
            continue
        if name == RELEASE_JOB and job.window_start:
            # A prior release can be months old. Only this release's starts,
            # dispatches and attempts can prove it healthy or overdue.
            for key in (name, f"dispatch:{name}"):
                prior = rows.get(key)
                stamp = (
                    (prior.last_started_at or prior.last_dispatched_at)
                    if prior
                    else None
                )
                if not stamp or stamp < job.window_start:
                    rows.pop(key, None)
                    running.discard(key)
        row = rows.get(name)
        if (name == CHECK_JOB and not rechecks_owed) or (
            name == CLEARING_JOB and clearing_since is None
        ):
            item = _health(
                job,
                status="held" if name == CHECK_JOB and rechecks_held else "idle",
                reason="awaiting_source_release"
                if name == CHECK_JOB and rechecks_held
                else None,
                row=row,
            )
            item["backlogged"] = name == CHECK_JOB and rechecks_held
            result["feeds"].append(item)
            continue
        due_at = (
            _next_due_at(row, job, release_complete=release_complete)
            if row
            else job.first_due_at
        )
        if due_at is None and (dispatch := rows.get(f"dispatch:{name}")):
            due_at = dispatch.last_started_at or dispatch.last_dispatched_at
        if name == RELEASE_JOB and job.window_start and not row:
            due_at = job.window_start
        if name == CLEARING_JOB and clearing_since is not None:
            # A newly created obligation does not inherit an old idle deadline.
            due_at = max(due_at, clearing_since) if due_at else clearing_since
        result["feeds"].append(
            _feed_health(
                job,
                now=now,
                rows=rows,
                running=running,
                occupied_lanes=occupied_lanes,
                due_at=due_at,
                backlogged=(
                    name in _CONDITIONAL
                    or name in held_backlog
                    or f"signal:{name}" in rows
                ),
            )
        )

    if require_dispatch and not dispatch_enabled:
        return {
            **result,
            "status": "configuration_error",
            "reason": "dispatch_disabled",
        }
    if require_dispatch and families != FAMILIES:
        # Both hosted schedules are expected to cover the active production set.
        # A deliberate rollback needs attention too, not a green signal.
        return {**result, "status": "configuration_error", "reason": "missing_families"}
    # A retry can keep moving next_due_at without ever completing a check.
    # On an initial pass, use the first attempt as the age of that work.
    unfinished = {
        name
        for name, row in rows.items()
        if name in active and row.last_status in {"continuing", "deferred"}
    }
    # Cache only bounded history summaries per worker. Always reread the
    # current state and lease. A new completion invalidates backlog evidence.
    if history is None:
        history = {}
    first_attempt = history.setdefault("initial", {})
    for name in list(first_attempt):
        if name not in unfinished or rows[name].last_checked_at:
            del first_attempt[name]
    initial = [
        name
        for name in unfinished
        if rows[name].last_checked_at is None and name not in first_attempt
    ]
    if initial:
        first_attempt.update(
            dict(
                db.execute(
                    select(attempt.name, func.min(attempt.started_at))
                    .where(attempt.name.in_(initial))
                    .group_by(attempt.name)
                )
                .tuples()
                .all()
            )
        )
    backlog = history.setdefault("backlog", {})
    for feed in result["feeds"]:
        name = feed["name"]
        if name in unfinished and feed["status"] in {
            "continuing",
            "deferred",
            "running",
        }:
            since = feed["last_checked_at"] or first_attempt.get(name)
            job = active[name]
            if since and now >= since + job.interval + job.timeout + START_GRACE:
                feed.update(
                    status="stalled",
                    reason="completion_overdue",
                    overdue=True,
                    stale=True,
                )
        if name in held_backlog and not feed["reason"]:
            stamp = rows[name].last_checked_at
            if name not in backlog or backlog[name][0] != stamp:
                backlog[name] = (stamp, _growing_backlog(db, name))
            if backlog[name][1]:
                feed.update(status="stalled", reason="growing_backlog", overdue=True)
    problem_feeds = [
        feed
        for feed in result["feeds"]
        if feed["overdue"] or feed["status"] == "failed"
    ]
    missed = [
        feed
        for feed in problem_feeds
        if feed["name"] not in _CONDITIONAL
        and feed["reason"]
        in {
            "collection_not_scheduled",
            "collection_not_started",
            "dispatch_failed",
            "dispatched_without_collection",
        }
    ]
    # Confirm independent source families are missing expected executions.
    # A recent real collector even on an otherwise unhealthy feed establishes
    # that the shared path is reaching its database.
    if len({feed["family"] for feed in missed}) >= 2:
        # An old individual miss must not hide a more recent shared outage.
        cutoff = max(
            (feed["next_due_at"] for feed in missed if feed["next_due_at"]),
            default=now - START_GRACE,
        )
        if not any(
            ((when := feed["last_started_at"]) and when >= cutoff)
            for feed in result["feeds"]
        ):
            return {
                **result,
                "status": "updater_outage",
                "reason": "no_recent_collections",
            }
    if problem_feeds:
        return {**result, "status": "degraded", "reason": "feed_needs_attention"}
    return result
