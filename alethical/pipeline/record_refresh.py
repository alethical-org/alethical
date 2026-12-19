"""Durable deadlines for public-record work, independent of a particular timer.

The runner stores success only after the command finishes. A failed collection
does not advance its source date. Commands are a code-owned allowlist, never text
received from a request or a database row. Existing source publication checks
remain responsible for accepting records.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import uuid
from zoneinfo import ZoneInfo

from sqlalchemy import select, func, text, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, defer

from alethical.db.models import (
    SourceRefreshState,
    SourceRefreshAttempt,
    CampaignFinanceFilingCurrentSnapshot,
)
from alethical.pipeline.legislative_calendar import (
    EARLY_LOOKAHEAD,
    preopening_window,
    session_refresh_interval,
)
from alethical.pipeline.roll_call_review import PENDING_ROLL_CALL_REVIEW
from alethical.pipeline.sessions import SESSION_DEFINITIONS, legislature_term_start
from alethical.pipeline.source_record_clearing import MARKERS, drain_source_clearing

ROOT = Path(__file__).resolve().parents[2]
#: Runs only while a committed source change still owes saved-page clearing.
CLEARING_JOB = "source-clearing"
#: Runs only while a money check it can perform, or money page clearing, is owed.
CHECK_JOB = "campaign-rechecks"
#: Official-returns check during an election's counting window.
ELECTION_RESULTS_JOB = "election-results"
#: Starts the money refresh at each Board release time and records proof of release.
RELEASE_JOB = "campaign-release"
#: Where a collector writes its own stage records (``collection_run_summary.py``).
SUMMARY_ENV = "COLLECTION_RUN_SUMMARY"


@dataclass(frozen=True)
class RefreshJob:
    name: str
    interval: timedelta
    timeout: timedelta
    arguments: tuple[str, ...]
    source: str
    purpose: str
    capture_json: bool = False
    review_exit: int | None = None
    lane: str | None = None
    priority: int = 0
    window_start: datetime | None = None
    first_due_at: datetime | None = None


def jobs(now: datetime | None = None) -> dict[str, RefreshJob]:
    """Return supported source jobs; cadence is not inferred from recent activity."""
    from alethical.pipeline.campaign_report_release import TOTALS_TARGET, active_release

    now = now or datetime.now(UTC)
    release = active_release(now)
    definitions = [
        RefreshJob(
            "lobbying",
            timedelta(hours=1),
            timedelta(minutes=30),
            ("scripts/refresh_lobbying_records.py", "--target", "{target}"),
            "https://cfb.mn.gov/reports-and-data/self-help/data-downloads/lobbying/",
            "Publish the checked active-list and spending pair",
            lane="lobbying",
        ),
        RefreshJob(
            "campaign-money",
            timedelta(days=1),
            timedelta(hours=5),
            (
                "scripts/refresh_campaign_finance.py",
                "--target",
                "{target}",
                "--collect-only",
                "--party-approved",
            ),
            "https://cfb.mn.gov/",
            "Refresh supported totals, payment files and party-approved purchases",
            lane="campaign",
            priority=7,
            window_start=release.at if release else None,
        ),
        RefreshJob(
            "campaign-completion",
            timedelta(hours=1),
            timedelta(minutes=15),
            ("scripts/check_campaign_money_completion.py", "--target", "{target}"),
            "https://cfb.mn.gov/",
            "Keep filed reports owed until totals and legislators' pages catch up",
            capture_json=True,
            review_exit=2,
            lane="campaign-completion",
            priority=6,
        ),
        RefreshJob(
            "filing-dates",
            timedelta(days=1),
            timedelta(minutes=10),
            (
                "scripts/backfill_campaign_finance_filed_dates.py",
                "--target",
                "{target}",
                "--year-from",
                "2022",
                "--json",
                "--batch-size",
                "25",
                "--max-seconds",
                "120",
            ),
            "https://cfb.mn.gov/",
            "Copy filing dates from official report evidence",
            lane="filing-dates",
            review_exit=2,
        ),
        RefreshJob(
            "refunds",
            timedelta(days=30),
            timedelta(hours=1),
            ("scripts/load_refund_summaries.py", "--target", "{target}"),
            "https://cfb.mn.gov/",
            "Recheck refund source bytes and approved account links",
            lane="refunds",
        ),
        RefreshJob(
            "notice-amendments",
            timedelta(days=7),
            timedelta(hours=2),
            (
                "scripts/collect_campaign_finance_notices.py",
                "--target",
                "{target}",
                "--refresh-existing",
                "--json",
            ),
            "https://cfb.mn.gov/",
            "Recheck retained notice PDFs for corrections",
            lane="notice-discovery",
            capture_json=True,
            review_exit=2,
        ),
        RefreshJob(
            "statement-amendments",
            timedelta(days=7),
            timedelta(hours=3),
            (
                "scripts/collect_campaign_finance_statements.py",
                "--target",
                "{target}",
                "--kinds",
                "all",
                "--refresh-existing",
                "--json",
            ),
            "https://cfb.mn.gov/",
            "Refresh statement catalogues and corrected PDFs",
            lane="statements",
            review_exit=2,
        ),
    ]
    definitions.append(
        RefreshJob(
            "filing-dates-recent",
            timedelta(hours=1),
            timedelta(minutes=10),
            (
                "scripts/backfill_campaign_finance_filed_dates.py",
                "--target",
                "{target}",
                "--year-from",
                str(now.year - 1),
                "--json",
                "--batch-size",
                "25",
                "--max-seconds",
                "120",
            ),
            "https://cfb.mn.gov/",
            "Refresh dates on current/recent filed reports before older history",
            lane="filing-dates",
            review_exit=2,
            priority=5,
        )
    )
    for source, interval in (
        ("roster", timedelta(minutes=15)),
        ("maps", timedelta(hours=1)),
        ("lobbying", timedelta(minutes=15)),
    ):
        definitions.append(
            RefreshJob(
                f"{source}-discovery",
                interval,
                timedelta(minutes=3),
                (
                    "scripts/discover_reference_records.py",
                    "--target",
                    "{target}",
                    "--source",
                    source,
                ),
                {
                    "roster": "https://www.house.mn.gov/hinfo/leginfo/memroster.pdf",
                    "maps": "https://gis.lcc.mn.gov/html/download.html",
                    "lobbying": "https://cfb.mn.gov/reports-and-data/self-help/data-downloads/lobbying/",
                }[source],
                "Detect official release signals without replacing checked records",
                capture_json=True,
                lane=f"{source}-discovery",
                priority=4,
            )
        )
    definitions.append(
        RefreshJob(
            CHECK_JOB,
            timedelta(minutes=5),
            timedelta(minutes=5),
            (
                "scripts/refresh_campaign_finance.py",
                "--target",
                "{target}",
                # Let retained reports use spare time without asking the
                # Board for more documents per turn.
                "--recheck-limit",
                "60",
                "--recheck-seconds",
                "120",
                "--recheck-requests",
                "10",
            ),
            "https://cfb.mn.gov/",
            "Finish at most 60 exact committee-year checks with saved progress",
            lane="campaign",
        )
    )
    definitions.append(
        RefreshJob(
            "donor-proof-preparation",
            timedelta(days=1),
            timedelta(hours=3),
            ("scripts/prepare_lobbyist_donor_evidence.py", "--target", "{target}"),
            "https://cfb.mn.gov/",
            "Retain exact-generation donor evidence privately for review",
            lane="donor-preparation",
            capture_json=True,
            review_exit=2,
        )
    )
    definitions.append(
        RefreshJob(
            "notices",
            # Special elections open notice windows in any month.
            timedelta(minutes=15),
            timedelta(hours=2),
            (
                "scripts/collect_campaign_finance_notices.py",
                "--target",
                "{target}",
                "--json",
            ),
            "https://cfb.mn.gov/",
            "Collect newly posted notices without a hardcoded election year",
            lane="notice-discovery",
            priority=8,
            capture_json=True,
            review_exit=2,
        )
    )
    mn_date = now.astimezone(ZoneInfo("America/Chicago")).date()
    by_slug = {}
    for code, definition in sorted(SESSION_DEFINITIONS.items()):
        if definition.start_date.date() <= mn_date:
            by_slug[definition.slug] = (code, definition)
    # Early files can have no action date. Read both numbered lists without
    # changing the current legislature's dated-action or vote checks.
    inventories = by_slug.copy()
    for code, definition in SESSION_DEFINITIONS.items():
        if preopening_window(code, mn_date):
            inventories.setdefault(definition.slug, (code, definition))
    for code, definition in inventories.values():
        definitions.append(
            RefreshJob(
                f"bills-{code}",
                session_refresh_interval(code, mn_date),
                timedelta(minutes=45),
                (
                    "scripts/run_scheduled_bill_refresh.py",
                    "--target",
                    "{target}",
                    "--session-code",
                    code,
                ),
                "https://www.revisor.mn.gov/bills/",
                "Finish the whole official bill inventory and its vote follow-ups",
                capture_json=True,
                lane="legislative",
                # Start grace is measured once from local midnight. Do not
                # reserve a campaign-release slot for a new bill inventory.
                first_due_at=(
                    datetime.combine(
                        definition.start_date.date() - EARLY_LOOKAHEAD,
                        datetime.min.time(),
                        tzinfo=ZoneInfo("America/Chicago"),
                    )
                    if definition.slug not in by_slug
                    else None
                ),
                # Saved roll calls the official record disagrees with finish the
                # pass for review instead of failing it on every retry.
                review_exit=2,
            )
        )
    current_code, _ = max(
        (
            (code, definition)
            for code, definition in by_slug.values()
            if definition.session_type == "regular"
        ),
        key=lambda item: (
            item[1].session_number,
            item[1].year_start,
            int(item[0][-4:]),
        ),
    )
    # A regular-session dated search omits special-session actions.
    # Give each reviewed special sitting and its 14-day follow-up the
    # same fast and backdated searches, with separate saved progress.
    discovery_codes = [current_code]
    discovery_codes.extend(
        code
        for code, definition in by_slug.values()
        if definition.session_type == "special"
        and session_refresh_interval(code, mn_date) <= timedelta(hours=4)
    )
    for discovery_code in discovery_codes:
        definitions.append(
            RefreshJob(
                f"bills-discovery-{discovery_code}",
                timedelta(minutes=5)
                if session_refresh_interval(discovery_code, mn_date)
                <= timedelta(hours=4)
                else timedelta(minutes=15),
                timedelta(minutes=30),
                (
                    "scripts/discover_legislative_records.py",
                    "--target",
                    "{target}",
                    "--session-code",
                    discovery_code,
                ),
                "https://www.revisor.mn.gov/bills/",
                "Refresh dated actions from both chambers in a finite recent window, up to 25 bills per turn",
                capture_json=True,
                review_exit=2,
                lane="legislative",
                priority=5,
            )
        )
        definitions.append(
            RefreshJob(
                f"bills-backdated-discovery-{discovery_code}",
                timedelta(days=1),
                timedelta(minutes=30),
                (
                    "scripts/discover_legislative_records.py",
                    "--target",
                    "{target}",
                    "--session-code",
                    discovery_code,
                    "--lookback-days",
                    "14",
                ),
                "https://www.revisor.mn.gov/bills/status_search.php",
                "Reconcile a finite 14-day dated-action window for delayed publication",
                capture_json=True,
                review_exit=2,
                lane="legislative",
                priority=1,
            )
        )
    # Members take office on the first Monday in January, about a week before
    # the session convenes, so the roster follows the newest legislature that
    # has taken office in Minnesota rather than the newest session that began.
    roster_code, _ = max(
        (
            (code, definition)
            for code, definition in SESSION_DEFINITIONS.items()
            if definition.session_type == "regular"
            and legislature_term_start(definition) <= mn_date
        ),
        key=lambda item: (
            item[1].session_number,
            item[1].year_start,
            int(item[0][-4:]),
        ),
    )
    definitions.extend(
        [
            RefreshJob(
                "roster",
                timedelta(hours=4),
                timedelta(hours=2),
                (
                    "scripts/refresh_legislative_records.py",
                    "--kind",
                    "roster",
                    "--target",
                    "{target}",
                    "--roster-finding",
                    "--session-code",
                    roster_code,
                ),
                "https://www.leg.mn.gov/",
                "Refresh members, contacts, service and committee membership",
                capture_json=True,
                lane="legislative",
            ),
            RefreshJob(
                "votes",
                min(
                    session_refresh_interval(current_code, mn_date),
                    timedelta(hours=1),
                ),
                timedelta(hours=2),
                (
                    "scripts/refresh_legislative_records.py",
                    "--kind",
                    "votes",
                    "--target",
                    "{target}",
                    "--session-code",
                    current_code,
                ),
                "https://www.leg.mn.gov/",
                "Collect missing rolls and rotate through saved rolls for corrections",
                # Its code-owned summary is kept on failure too, so a failed turn
                # says which counts failed.
                capture_json=True,
                lane="legislative",
                priority=6,
                review_exit=2,
            ),
            RefreshJob(
                "sessions",
                timedelta(days=1),
                timedelta(minutes=10),
                ("scripts/check_legislative_sessions.py", "--target", "{target}"),
                "https://www.revisor.mn.gov/bills/status_search.php",
                "Detect unmapped official sessions before rollover",
                review_exit=2,
            ),
        ]
    )
    for name, interval in (
        ("maps", timedelta(days=1)),
        ("candidates", timedelta(hours=1)),
        ("zip", timedelta(days=1)),
    ):
        definitions.append(
            RefreshJob(
                name,
                interval,
                timedelta(minutes=10),
                ("scripts/check_supporting_sources.py", "--source", name),
                {
                    "maps": "https://gis.lcc.mn.gov/html/download.html",
                    "candidates": "https://myballotmn.sos.mn.gov/",
                    "zip": "https://www.huduser.gov/portal/datasets/usps_crosswalk.html",
                }[name],
                "Detect official changes for review without replacing approved data",
                capture_json=name == "candidates",
                review_exit=2,
            )
        )
    definitions.extend(
        [
            RefreshJob(
                "campaign-discovery",
                timedelta(minutes=15),
                timedelta(minutes=5),
                ("scripts/discover_campaign_records.py", "--target", "{target}"),
                "https://cfb.mn.gov/",
                "Detect changes to the 6 official register/report lists",
                capture_json=True,
                review_exit=2,
                lane="campaign-discovery",
                priority=7,
            ),
            RefreshJob(
                "fcc",
                timedelta(hours=1),
                timedelta(minutes=90),
                ("scripts/refresh_fcc_records.py", "--target", "{target}"),
                "https://publicfiles.fcc.gov/",
                "Retain KSTP/KARE/KMSP files and resume bounded archive work",
                capture_json=True,
                review_exit=2,
                lane="fcc",
            ),
        ]
    )
    from alethical.pipeline import election_results_refresh as results

    today = results.minnesota_today(now)
    if windows := results.active_windows(today, results.WINDOWS):
        # Registered only inside a configured counting window, so the job stops by
        # itself once every window has closed and is never reported overdue after.
        definitions.append(
            RefreshJob(
                ELECTION_RESULTS_JOB,
                min(window.check_interval(today) for window in windows),
                timedelta(minutes=45),
                (
                    "scripts/refresh_election_results.py",
                    "--target",
                    "{target}",
                    "--execute",
                ),
                "https://electionresults.sos.mn.gov/",
                "Publish changed official election returns through the guarded pointer",
                capture_json=True,
                lane="election-results",
                priority=3,
            )
        )
    if release:
        # The minute dispatcher can queue the first turn at 8 a.m. Central.
        # Keep checking incomplete work hourly after the 2-hour totals target.
        definitions.append(
            RefreshJob(
                RELEASE_JOB,
                timedelta(minutes=5)
                if now < release.at + TOTALS_TARGET
                else timedelta(hours=1),
                timedelta(minutes=5),
                ("scripts/check_campaign_report_release.py", "--target", "{target}"),
                "https://cfb.mn.gov/",
                "Queue totals and check a sample for the scheduled release",
                capture_json=True,
                review_exit=2,
                lane="campaign-release",
                priority=8,
                window_start=release.at,
            )
        )
    definitions.append(
        RefreshJob(
            CLEARING_JOB,
            timedelta(minutes=5),
            timedelta(minutes=5),
            ("scripts/clear_source_record_pages.py", "--target", "{target}"),
            "https://www.alethical.com/",
            "Clear saved public pages owed by committed source changes",
            capture_json=True,
            lane="source-clearing",
            priority=9,
        )
    )
    return {job.name: job for job in definitions}


FAMILIES = {
    "campaign",
    "notices",
    "legislative",
    "lobbying",
    "supporting",
    "fcc",
    "elections",
}


def job_family(name: str) -> str:
    if name in {"notices", "notice-amendments", "statement-amendments"}:
        return "notices"
    if name.startswith("bills-") or name in {
        "votes",
        "roster",
        "roster-discovery",
        "sessions",
    }:
        return "legislative"
    if name in {
        "campaign-money",
        "campaign-rechecks",
        "campaign-discovery",
        "campaign-completion",
        RELEASE_JOB,
        "filing-dates",
        "filing-dates-recent",
        "refunds",
        "donor-proof-preparation",
    }:
        return "campaign"
    if name == "lobbying-discovery":
        return "lobbying"
    if name in {"fcc", "lobbying"}:
        return name
    if name == ELECTION_RESULTS_JOB:
        return "elections"
    return "supporting"


def enabled_families() -> set[str]:
    value = json.loads(os.getenv("ALETHICAL_SOURCE_REFRESH_FAMILIES", "[]"))
    if not isinstance(value, list) or any(
        not isinstance(v, str) or v not in FAMILIES for v in value
    ):
        raise ValueError(
            "Source refresh families must be a JSON list of supported names"
        )
    return set(value)


def enabled_job(name: str) -> bool:
    if name == CLEARING_JOB:
        return bool(enabled_families())
    return job_family(name) in enabled_families()


def _money_checks_owed(db: Session) -> bool:
    from alethical.pipeline.campaign_finance_recheck_batches import work_owed

    return work_owed(db)


def _clearing_owed(db: Session) -> bool:
    return (
        db.scalar(
            select(SourceRefreshState.name)
            .where(SourceRefreshState.name.in_(MARKERS))
            .limit(1)
        )
        is not None
    )


def load_progress(engine, name: str, token: str) -> dict:
    with engine.connect() as connection:
        value = connection.execute(
            text("""
            SELECT progress FROM source_refresh_state
            WHERE name=:name AND token=CAST(:token AS uuid)
              AND lease_expires_at > clock_timestamp()
        """),
            {"name": name, "token": token},
        ).scalar_one_or_none()
    if value is None:
        raise RuntimeError("The source refresh no longer owns its unexpired job lease")
    return dict(value)


def save_progress(engine, name: str, token: str, progress: dict) -> None:
    with engine.begin() as connection:
        changed = connection.execute(
            text("""
            UPDATE source_refresh_state SET progress=CAST(:progress AS jsonb)
            WHERE name=:name AND token=CAST(:token AS uuid)
              AND lease_expires_at > clock_timestamp()
            RETURNING name
        """),
            {"name": name, "token": token, "progress": json.dumps(progress)},
        ).scalar_one_or_none()
        if changed is None:
            raise RuntimeError(
                "The source refresh lost its lease before saving progress"
            )


def _next_due_at(
    row: SourceRefreshState, job: RefreshJob, *, release_complete: bool | None = None
) -> datetime:
    """A shorter source cadence advances completed work, never a retry or lease.

    Completion schedules from its pass start, matching finish_job. A stored
    weekly deadline must not suppress the first active-session 4-hour check.
    Deferred, failed and continuing runs keep their own saved resume deadline.
    """
    if job.window_start:
        # Never inherit the previous deadline's retry, finding or completion.
        if not row.last_started_at or row.last_started_at < job.window_start:
            return job.window_start
        if (
            job.name == RELEASE_JOB
            and row.last_status == "succeeded"
            and row.last_finished_at
            and row.last_finished_at >= row.last_started_at
            and (
                (row.finding or {}).get("complete") is True
                if release_complete is None
                else release_complete
            )
        ):
            from alethical.pipeline.campaign_report_release import RELEASE_WINDOW

            return job.window_start + RELEASE_WINDOW
    if (
        row.last_status in {"succeeded", "review_required"}
        and row.failures == 0
        and row.last_started_at is not None
    ):
        return min(row.next_due_at, row.last_started_at + job.interval)
    return row.next_due_at


def acknowledge_skipped_dispatch(
    db: Session, name: str, *, now: datetime | None = None
) -> None:
    """Shorten only the matched GitHub request's wait, never the source deadline."""
    run_id = os.getenv("GITHUB_RUN_ID", "")
    if (
        os.getenv("GITHUB_EVENT_NAME") != "workflow_dispatch"
        or os.getenv("GITHUB_RUN_ATTEMPT") != "1"
        or not run_id.isascii()
        or not run_id.isdecimal()
        or len(run_id) > 19
        or int(run_id) <= 0
    ):
        return
    # A later dispatch can own this name by the time a delayed runner starts.
    # Match and change in one statement. No ID or a pending claim means wait.
    retry = (now or datetime.now(UTC)) + timedelta(minutes=1)
    db.execute(
        update(SourceRefreshState)
        .where(
            SourceRefreshState.name == f"dispatch:{name}",
            SourceRefreshState.progress.contains({"workflow_run_id": int(run_id)}),
            SourceRefreshState.last_status == "dispatched",
            SourceRefreshState.token.is_(None),
            SourceRefreshState.lease_expires_at.is_(None),
            SourceRefreshState.next_due_at > retry,
        )
        .values(next_due_at=retry)
        .execution_options(synchronize_session="fetch")
    )
    db.commit()


def due_names(
    db: Session, *, now: datetime | None = None, requested: str | None = None
) -> list[str]:
    now = now or datetime.now(UTC)
    definitions = jobs(now)
    active = [name for name in definitions if enabled_job(name)]
    if active:
        db.execute(
            insert(SourceRefreshState)
            .values(
                [{"name": name, "next_due_at": now, "failures": 0} for name in active]
            )
            .on_conflict_do_nothing(index_elements=["name"])
        )
        db.commit()
    if "filing-dates" in active:
        snapshot_id = db.scalar(
            select(CampaignFinanceFilingCurrentSnapshot.snapshot_id)
        )
        if snapshot_id is not None:
            identity = str(snapshot_id)
            for name in ("filing-dates", "filing-dates-recent"):
                if name not in active:
                    continue
                observed = db.get(SourceRefreshState, name)
                signal_row = db.get(SourceRefreshState, f"signal:{name}")
                if (observed.finding or {}).get("filings_snapshot_id") == identity:
                    continue
                if (
                    signal_row
                    and (signal_row.progress or {}).get("filings_snapshot_id")
                    == identity
                ):
                    continue
                request_refresh(
                    db, name, now=now, progress={"filings_snapshot_id": identity}
                )
            db.commit()
    states = {
        row.name: row
        for row in db.scalars(
            select(SourceRefreshState).options(
                defer(SourceRefreshState.progress, raiseload=True)
            )
        )
    }
    owed = any(name in states for name in MARKERS)
    idle = set() if owed else {CLEARING_JOB}
    if CHECK_JOB in active and not _money_checks_owed(db):
        idle.add(CHECK_JOB)
    ready = []
    for name, job in definitions.items():
        if not enabled_job(name) or name in idle:
            continue
        row = states.get(name)
        lane = states.get(f"lane:{job.lane}") if job.lane else None
        if row and (
            _next_due_at(row, job) > now
            or (row.lease_expires_at and row.lease_expires_at > now)
        ):
            continue
        if lane and lane.lease_expires_at and lane.lease_expires_at > now:
            continue
        ready.append(name)

    # A legislative turn already won priority when dispatched. A new sibling
    # deadline while queued is not a lease. Keep the checks above and let
    # claim_job arbitrate actual races. Other lanes keep release-day priority.
    if (
        requested is not None
        and requested in definitions
        and definitions[requested].lane == "legislative"
    ):
        return [requested] if requested in ready else []

    # The comparisons depend on the downloaded payments. An older comparison
    # that never gets a runner must not suppress the download indefinitely.
    # If setup stalls, use the rest of its dispatch cooldown for comparisons.
    # A late payment worker still competes for the same exclusive lane.
    money = "campaign-money"
    if money in ready and CHECK_JOB in ready:
        dispatch = states.get(f"dispatch:{money}")
        source = states[money]
        sent = dispatch.last_dispatched_at if dispatch else None
        waiting = (
            dispatch is not None
            and dispatch.last_status == "dispatched"
            and sent is not None
            and sent >= _next_due_at(source, definitions[money])
            and (source.last_started_at is None or source.last_started_at < sent)
            and sent + timedelta(minutes=5) <= now < dispatch.next_due_at
        )
        ready.remove(money if waiting and requested != money else CHECK_JOB)

    def urgency(name):
        job = definitions[name]
        row = states.get(name)
        due = _next_due_at(row, job) if row else now
        # Lateness grows without a cap, so old reconciliation eventually outranks
        # fresh discovery. Equal-age jobs retain their durable oldest-first order.
        age = max(0, (now - due).total_seconds()) / 3600
        # Reserve the first two dispatch slots only until this release's
        # probe and totals have started. Neither depends on the other.
        opening = job.window_start is not None and (
            not row or not row.last_started_at or row.last_started_at < job.window_start
        )
        return (not opening, -(age + job.priority), due, name)

    ready.sort(key=urgency)
    # Start the oldest work in a shared source lane first. Other due work remains
    # durable, and the next independent wake will dispatch it after this finishes.
    used_lanes = set()
    selected = []
    for name in ready:
        lane = definitions[name].lane
        if lane and lane in used_lanes:
            continue
        if lane:
            used_lanes.add(lane)
        selected.append(name)
    return selected


@dataclass(frozen=True)
class Claim:
    job: RefreshJob
    token: uuid.UUID
    started_at: datetime


def claim_job(
    db: Session, job: RefreshJob, *, now: datetime | None = None, force: bool = False
) -> Claim | None:
    now = now or datetime.now(UTC)
    db.execute(
        insert(SourceRefreshState)
        .values(name=job.name, next_due_at=now, failures=0)
        .on_conflict_do_nothing(index_elements=["name"])
    )
    lane = None
    if job.lane:
        lane_name = f"lane:{job.lane}"
        db.execute(
            insert(SourceRefreshState)
            .values(name=lane_name, next_due_at=now, failures=0)
            .on_conflict_do_nothing(index_elements=["name"])
        )
        lane = db.scalar(
            select(SourceRefreshState)
            .options(defer(SourceRefreshState.progress, raiseload=True))
            .where(SourceRefreshState.name == lane_name)
            .with_for_update()
        )
        if lane.lease_expires_at and lane.lease_expires_at > now:
            db.commit()
            return None
    row = db.scalar(
        select(SourceRefreshState)
        .options(defer(SourceRefreshState.progress, raiseload=True))
        .where(SourceRefreshState.name == job.name)
        .with_for_update()
    )
    assert row is not None
    if row.lease_expires_at and row.lease_expires_at > now:
        db.commit()
        return None
    if not force and _next_due_at(row, job) > now:
        db.commit()
        return None
    if row.token:
        old = db.get(SourceRefreshAttempt, row.token)
        if old and old.finished_at is None:
            old.finished_at = now
            old.status = "interrupted"
    token = uuid.uuid4()
    row.token = token
    row.last_started_at = now
    # A platform kills the command before this lease can be stolen. There is
    # margin for process-group cleanup and the final database write.
    row.lease_expires_at = now + job.timeout + timedelta(minutes=15)
    if lane is not None:
        lane.token = token
        lane.lease_expires_at = row.lease_expires_at
    db.add(
        SourceRefreshAttempt(id=token, name=job.name, started_at=now, status="running")
    )
    db.commit()
    return Claim(job, token, now)


def request_refresh(
    db: Session, name: str, *, now: datetime, progress: dict | None = None
) -> None:
    """Durable source change signal, separate from an in-flight collector's progress."""
    db.execute(
        insert(SourceRefreshState)
        .values(name=name, next_due_at=now, failures=0)
        .on_conflict_do_update(
            index_elements=["name"],
            set_={"next_due_at": func.least(SourceRefreshState.next_due_at, now)},
        )
    )
    values = dict(
        name=f"signal:{name}", next_due_at=now, last_started_at=now, failures=0
    )
    updates = {"last_started_at": now}
    if progress is not None:
        values["progress"] = progress
        updates["progress"] = progress
    db.execute(
        insert(SourceRefreshState)
        .values(**values)
        .on_conflict_do_update(index_elements=["name"], set_=updates)
    )
    # Caller commits this signal together with its observed source fingerprint.


def finish_job(
    db: Session,
    claim: Claim,
    *,
    code: int,
    now: datetime | None = None,
    finding: dict | None = None,
) -> bool:
    now = now or datetime.now(UTC)
    lane = None
    if claim.job.lane:
        lane = db.scalar(
            select(SourceRefreshState)
            .options(defer(SourceRefreshState.progress, raiseload=True))
            .where(SourceRefreshState.name == f"lane:{claim.job.lane}")
            .with_for_update()
        )
    row = db.scalar(
        select(SourceRefreshState)
        .options(defer(SourceRefreshState.progress, raiseload=True))
        .where(SourceRefreshState.name == claim.job.name)
        .with_for_update()
    )
    if (
        row is None
        or row.token != claim.token
        or row.lease_expires_at is None
        or row.lease_expires_at <= now
    ):
        db.rollback()
        return False
    attempt = db.get(SourceRefreshAttempt, claim.token)
    assert attempt is not None
    attempt.finished_at = now
    attempt.exit_code = code
    review_required = code == claim.job.review_exit
    attempt.status = (
        "succeeded"
        if code == 0
        else "review_required"
        if review_required
        else "deferred"
        if code == 76
        else "continuing"
        if code == 75
        else "failed"
    )
    attempt.finding = finding
    if finding is not None or code == 0:
        row.finding = finding
    if (
        finding
        and "rejected_roll_calls" in finding
        and claim.job.name.startswith("bills-")
    ):
        # A collector can stop after saving its cursor but before the runner
        # gets its JSON. Clear the debt in the same transaction as its finding.
        pending_review = SourceRefreshState.progress[PENDING_ROLL_CALL_REVIEW]
        db.execute(
            update(SourceRefreshState)
            .where(
                SourceRefreshState.name == row.name,
                pending_review == {"code": code, "finding": finding},
            )
            .values(
                progress=SourceRefreshState.progress.delete_path(
                    [PENDING_ROLL_CALL_REVIEW]
                )
            )
            .execution_options(synchronize_session=False)
        )
    if lane and lane.token == claim.token:
        lane.token = None
        lane.lease_expires_at = None
    row.last_finished_at = now
    row.last_status = attempt.status
    row.token = None
    row.lease_expires_at = None
    if code == 75:
        row.next_due_at = now
    elif code == 76:
        row.next_due_at = now + min(claim.job.interval, timedelta(minutes=15))
    elif code == 0 or review_required:
        row.last_checked_at = now
        if code == 0:
            row.last_succeeded_at = now
        row.failures = 0
        row.next_due_at = max(now, claim.started_at + claim.job.interval)
    elif code == 77 and claim.job.name == "campaign-money":
        # Lists or purchase schedules failed after collection finished. Preserve a
        # failed attempt and finding without re-downloading all payment files early.
        row.failures += 1
        row.next_due_at = max(now, claim.started_at + claim.job.interval)
    else:
        row.failures += 1
        row.next_due_at = now + timedelta(
            minutes=min(
                360,
                max(1, claim.job.interval.total_seconds() / 60),
                15 * 2 ** min(row.failures - 1, 5),
            )
        )
    signal_row = db.scalar(
        select(SourceRefreshState)
        .options(defer(SourceRefreshState.progress, raiseload=True))
        .where(SourceRefreshState.name == f"signal:{claim.job.name}")
        .with_for_update()
    )
    if signal_row is not None and signal_row.last_started_at is not None:
        checked_from = claim.started_at
        if claim.job.name.removeprefix("bills-") in SESSION_DEFINITIONS:
            # One inventory can span many leases. Its final turn cannot clear
            # a signal for records that arrived after it listed the source.
            pass_start = db.scalar(
                select(
                    SourceRefreshState.progress["last_inventory_started_at"].astext
                ).where(SourceRefreshState.name == claim.job.name)
            )
            if pass_start:
                checked_from = datetime.fromisoformat(pass_start)
        if (
            code in (0, claim.job.review_exit)
            and signal_row.last_started_at <= checked_from
        ):
            db.delete(signal_row)
        elif code in (0, claim.job.review_exit) or (
            claim.job.name == "campaign-money"
            and signal_row.last_started_at > claim.started_at
        ):
            # Even if a pre-release run fails, a newer request is still owed.
            row.next_due_at = now
    db.commit()
    return True


@dataclass(frozen=True)
class CommandResult:
    code: int
    finding: dict | None = None


def _stop_process(process) -> None:
    if process.poll() is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()


def run_command(claim: Claim, *, target: str) -> CommandResult:
    """Stop our entire owned process group on timeout or runner shutdown."""
    if (
        target == "production"
        and claim.job.name.startswith("bills-")
        and (
            os.getenv("ALETHICAL_BILL_EMBEDDINGS_APPROVED") != "true"
            or not os.getenv("OPENAI_API_KEY")
        )
    ):
        return CommandResult(
            76,
            {"status": "held", "reason": "approved existing embedding path required"},
        )
    env = dict(
        os.environ,
        ALETHICAL_DATABASE_TARGET=target,
        PYTHONPATH=str(ROOT),
        ALETHICAL_REFRESH_JOB_NAME=claim.job.name,
        ALETHICAL_REFRESH_JOB_TOKEN=str(claim.token),
    )
    env.update(
        ALETHICAL_AUTO_BILL_SUMMARY_ENABLED="false", ALETHICAL_EMAIL_ENABLED="false"
    )
    command = [
        sys.executable,
        *(arg.format(target=target) for arg in claim.job.arguments),
    ]
    # Each command writes its stage records to a file of its own, so the stages read
    # back below are this command's and no other job's. They are then appended to the
    # workflow's file, which is what the run uploads.
    workflow_summary = os.environ.get(SUMMARY_ENV)
    own_summary = tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False)
    own_summary.close()
    env[SUMMARY_ENV] = own_summary.name
    recorded = b""
    try:
        result = _run_with_report(claim, command, env)
    finally:
        # Also on cancellation or shutdown: stages already written still reach the
        # uploaded artifact before the private file goes.
        own = Path(own_summary.name)
        try:
            recorded = own.read_bytes()
            if workflow_summary and recorded:
                with open(workflow_summary, "ab") as handle:
                    handle.write(recorded)
        except OSError:
            pass
        own.unlink(missing_ok=True)
    # A continuation (75) or a busy deferral (76) is not a failure to explain.
    if result.finding is None and result.code not in (0, 75, 76):
        stages = failed_stage_finding(recorded)
        if stages is not None:
            return CommandResult(result.code, stages)
    return result


def failed_stage_finding(recorded: bytes) -> dict | None:
    """What a failed collection said about itself, reduced to code-owned facts.

    Only stage names, check names, committee registration numbers and years: the
    collector's free-text details can quote source bodies and are never retained here,
    because this finding is shown on a public issue. ``finding_key`` changes when the
    failed stage or check changes, so a new problem is distinguishable from the same one
    repeating; the committees named can vary between retries and are left out of it.
    """
    from alethical.pipeline.collection_failure_review import parse_summary

    records = parse_summary(recorded) if recorded else None
    failed = [r for r in records or [] if r["status"] in ("failed", "pending")]
    if not failed:
        return None
    stages = [
        {
            "stage": record["stage"],
            "failed_checks": record["failed_checks"][:12],
            "affected_committees": record["affected_committees"][:20],
            "affected_years": record["affected_years"][:20],
        }
        for record in failed[:8]
    ]
    key = json.dumps([(s["stage"], s["failed_checks"]) for s in stages], sort_keys=True)
    return {
        "status": "failed",
        "stages": stages,
        "finding_key": hashlib.sha256(key.encode()).hexdigest()[:16],
    }


def _run_with_report(claim: Claim, command: list[str], env: dict) -> CommandResult:
    # Only code-owned review commands emit a retained JSON report. Never retain
    # arbitrary collector logs, source bodies, environment values or credentials.
    with tempfile.TemporaryFile() as report:
        process = subprocess.Popen(
            command,
            cwd=ROOT,
            env=env,
            start_new_session=True,
            stdout=report
            if (claim.job.review_exit or claim.job.capture_json)
            else None,
        )
        previous = signal.getsignal(signal.SIGTERM)

        def shutdown(signum, frame):
            raise KeyboardInterrupt

        signal.signal(signal.SIGTERM, shutdown)
        try:
            code = process.wait(timeout=claim.job.timeout.total_seconds())
        except subprocess.TimeoutExpired:
            code = 124
        finally:
            _stop_process(process)
            signal.signal(signal.SIGTERM, previous)
        finding = None
        if code == 124:
            return CommandResult(code)
        if (claim.job.review_exit or claim.job.capture_json) and (
            code in (0, 75, claim.job.review_exit) or claim.job.capture_json
        ):
            report.seek(0)
            body = report.read(131073)
            if code == 76 and not body and claim.job.lane == "notice-discovery":
                return CommandResult(code)
            try:
                finding = json.loads(body) if len(body) <= 131072 else None
                if not isinstance(finding, dict):
                    raise ValueError("Missing structured source finding")
            except (ValueError, UnicodeDecodeError):
                return CommandResult(1)
        return CommandResult(code, finding)


def health(db: Session, *, now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(UTC)
    rows = {
        row.name: row
        for row in db.scalars(
            select(SourceRefreshState).options(
                defer(SourceRefreshState.progress, raiseload=True)
            )
        )
    }
    # The scheduler retains the previous finding across empty retries. It can
    # still be needed for recovery, but is not evidence for the latest result.
    # Match the finish, not the start (another turn may already be running).
    definitions = jobs(now)
    attempts = SourceRefreshAttempt
    wanted = [
        (row.name, row.last_finished_at, row.last_status)
        for row in rows.values()
        if row.name in definitions
        and row.last_finished_at
        and row.last_status
        and row.last_status != "succeeded"
    ]
    findings = {}
    if wanted:
        current = select(attempts.name, attempts.finding).where(
            tuple_(attempts.name, attempts.finished_at, attempts.status).in_(wanted)
        )
        findings = {name: finding for name, finding in db.execute(current)}
    failed_markers = dict(
        db.execute(
            select(
                SourceRefreshState.name, SourceRefreshState.progress["failed_at"].astext
            ).where(SourceRefreshState.name.in_(MARKERS))
        ).all()
    )
    result = []
    for name, job in definitions.items():
        row = rows.get(name)
        running = bool(row and row.lease_expires_at and row.lease_expires_at > now)
        last_success = row.last_succeeded_at if row else None
        # A started attempt is not proof of complete source coverage.
        completed = row.last_checked_at if row else None
        enabled = enabled_job(name)
        overdue = enabled and (
            completed is None or now > completed + job.interval + job.timeout
        )
        if not row and job.first_due_at:
            overdue = enabled and now > job.first_due_at + job.timeout
        if name == RELEASE_JOB and job.window_start:
            due = _next_due_at(row, job) if row else job.window_start
            overdue = enabled and now > due + job.timeout
        if name == CHECK_JOB and enabled and not _money_checks_owed(db):
            overdue = False
        if name == CLEARING_JOB:
            # Late only when a clear failed and no retry has succeeded since;
            # an obligation waiting for a long turn to end is not late.
            failed = [
                datetime.fromisoformat(failed_markers[m])
                for m in MARKERS
                if failed_markers.get(m)
            ]
            overdue = enabled and any(
                now > since + job.interval + job.timeout for since in failed
            )
        result.append(
            dict(
                name=name,
                enabled=enabled,
                family=job_family(name),
                source=job.source,
                purpose=job.purpose,
                status="disabled"
                if not enabled
                else "never_completed"
                if row is None
                else row.last_status or "never_completed",
                last_succeeded_at=last_success,
                last_checked_at=completed,
                finding=row.finding
                if row and row.last_status == "succeeded"
                else findings.get(name),
                last_started_at=row.last_started_at if row else None,
                next_due_at=_next_due_at(row, job) if row else None,
                running=running,
                overdue=overdue,
                failures=row.failures if row else 0,
            )
        )
    return result


def run_due(
    session_factory,
    *,
    target: str,
    names: list[str] | None = None,
    force: bool = False,
    execute=run_command,
    max_seconds: float = 18900,
    max_turns: int = 1,
) -> int:
    available = jobs()
    selected = names if names is not None else list(available)
    if max_turns < 1:
        raise ValueError("A refresh turn count must be positive")
    unknown = set(selected) - available.keys()
    if unknown:
        raise ValueError(f"Unknown refresh jobs: {', '.join(sorted(unknown))}")
    selected = [
        name for name in selected if (force and names is not None) or enabled_job(name)
    ]
    # Why a named job did not start, for the summary line below.
    skipped: set[str] = set()
    if names is not None and not selected:
        skipped.add("not enabled")
    failed = False
    deadline = time.monotonic() + max_seconds
    queue = list(selected)
    turns = {}
    started = 0
    while queue and time.monotonic() < deadline:
        name = queue.pop(0)
        turns[name] = turns.get(name, 0) + 1
        if deadline - time.monotonic() < available[name].timeout.total_seconds():
            skipped.add("insufficient time")
            continue
        with session_factory() as db:
            claim = claim_job(db, available[name], force=force)
        if claim is None:
            skipped.add("leased or not due")
            continue
        started += 1
        print(
            json.dumps({"job": name, "run": str(claim.token), "status": "started"}),
            flush=True,
        )
        stopping = False
        try:
            outcome = execute(claim, target=target)
            if isinstance(outcome, int):
                outcome = CommandResult(outcome)
        except KeyboardInterrupt:
            outcome = CommandResult(124)
            stopping = True
        except Exception:
            outcome = CommandResult(1)
        with session_factory() as db:
            recorded = finish_job(db, claim, code=outcome.code, finding=outcome.finding)
        failed |= outcome.code not in (0, 75, 76, claim.job.review_exit) or not recorded
        if name != CLEARING_JOB and not stopping:
            # Even a failed turn can have committed records before it stopped.
            with session_factory() as db:
                owed = _clearing_owed(db)
                engine = db.get_bind()
            if owed and not drain_source_clearing(engine, target=target).cleared:
                # The records stay published; the obligation stays for the
                # dedicated clearing job, and this run does not report success.
                failed = True
                print(json.dumps({"job": name, "clearing": "pending"}), flush=True)
        if outcome.code == 75 and recorded and turns[name] < max_turns:
            queue.append(name)
        print(
            json.dumps(
                {
                    "job": name,
                    "run": str(claim.token),
                    "exit_code": outcome.code,
                    "recorded": recorded,
                }
            ),
            flush=True,
        )
        if stopping:
            return 130
    if names is not None and started == 0:
        if (
            target == "production"
            and not force
            and len(names) == 1
            and "leased or not due" in skipped
        ):
            with session_factory() as db:
                acknowledge_skipped_dispatch(db, names[0])
        reason = ", ".join(sorted(skipped)) or "nothing due"
        print(json.dumps({"status": "not_started", "reason": reason}), flush=True)
        # Another dispatch already holds the job, or it is not due yet, or this
        # run has too little time left: nothing is wrong, so an ordinary run
        # exits clean. A forced check and a disabled job still exit 76, so a
        # forced run that did nothing stays visible.
        if force or "not enabled" in skipped:
            return 76
        return 0
    return int(failed)
