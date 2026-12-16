#!/usr/bin/env python3
"""Refresh a finite official dated-action window in bounded saved turns."""

from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import json
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
from alethical.db.session import database_url_for_target, NO_PREPARED_STATEMENTS  # noqa: E402
from alethical.pipeline.legislative_refresh import refresh_bills  # noqa: E402
from alethical.pipeline.minnesota import (  # noqa: E402
    BillSearchResult,
    DatedActionWindowCapped,
    discover_recent_action_bills,
)
from alethical.pipeline.votes import rate_limited_source_session  # noqa: E402
from alethical.pipeline.record_refresh import (  # noqa: E402
    load_progress,
    request_refresh,
    save_progress,
)
from alethical.pipeline.collection_run_summary import record_stage, run_script  # noqa: E402
from alethical.pipeline.roll_call_review import (  # noqa: E402
    PENDING_ROLL_CALL_REVIEW,
    review_finding,
)
from scripts.run_scheduled_bill_refresh import (  # noqa: E402
    check_pending_votes,
    failure_check,
    refresh_failure_check,
    saved_review_items,
    update_saved_reviews,
)

LIMIT = 25


def refresh(engine, *, target, session_code, name, token, lookback_days=2, report=None):
    progress = load_progress(engine, name, token)
    report = report if report is not None else {}
    if pending_review := progress.get(PENDING_ROLL_CALL_REVIEW):
        report.update(pending_review["finding"])
        return pending_review["code"]
    if "inventory" not in progress:
        today = datetime.now(ZoneInfo("America/Chicago")).date()
        start = today - timedelta(days=lookback_days)
        source = rate_limited_source_session(engine, target=target)
        try:
            recent = discover_recent_action_bills(
                source, session_code=session_code, start=start, end=today
            )
        except DatedActionWindowCapped as capped:
            capped_day = capped.day.isoformat()
            if progress.get("last_capped_day") != capped_day:
                with Session(engine) as db:
                    request_refresh(db, f"bills-{session_code}", now=datetime.now(UTC))
                    db.commit()
                # A date can stay capped for the entire lookback. Keep normal full
                # cadence after its first wake instead of queuing full work on every retry.
                progress["last_capped_day"] = capped_day
                save_progress(engine, name, token, progress)
            raise
        finally:
            source.close()
        records = {item.bill_key: asdict(item) for item in recent}
        # Prior failures remain owed even after their dated actions leave the window.
        for item in progress.get("retry_records", []):
            record = BillSearchResult(**item)
            records.setdefault(record.bill_key, item)
        progress.update(
            inventory=list(records.values()),
            cursor=0,
            failures=[],
            scope={
                "start": start.isoformat(),
                "end": today.isoformat(),
                "views": ["House", "Senate"],
                "dated_actions_only": True,
            },
        )
        save_progress(engine, name, token, progress)
    pending = progress.get("pending_votes", [])
    failed_votes = []
    disputed = progress.setdefault("disputed_rolls", {})
    if pending:
        # Only a roll call that could not be read is retried here. One the official
        # record disagrees with cannot change by retrying; the full bill pass
        # reconciles every bill and holds those for review.
        failed_votes, rejected = check_pending_votes(
            engine, target=target, bill_keys=pending[:LIMIT]
        )
        update_saved_reviews(disputed, pending[:LIMIT], failed_votes, rejected)
        pending = pending[LIMIT:] + failed_votes
    inventory = [BillSearchResult(**item) for item in progress["inventory"]]
    offset = progress["cursor"]
    work = inventory[offset : offset + LIMIT]
    if work:
        progress["pending_votes"] = sorted(
            set(pending + [item.bill_key for item in work])
        )
        # Persist before canonical action writes. An interrupted write can never
        # lose its vote follow-up, and replaying a bill remains safe.
        save_progress(engine, name, token, progress)
    accepted = []
    failed_records = list(progress.get("failures", []))
    failure_checks = dict(progress.get("failure_checks", {}))
    for code in sorted({item.session_code for item in work}):
        grouped = [item for item in work if item.session_code == code]
        result = refresh_bills(
            engine, session_code=code, target=target, inventory=grouped, limit=LIMIT
        )
        accepted.extend(result["accepted_bill_keys"])
        failure_checks.update(
            (entry["bill_key"], refresh_failure_check(entry))
            for entry in result.get("failed", [])
        )
        failed_records.extend(
            asdict(item) for item in grouped if item.bill_key not in accepted
        )
    pending = sorted(set(pending + accepted))
    progress.update(
        cursor=offset + len(work),
        pending_votes=pending,
        failures=failed_records,
        failure_checks=failure_checks,
    )
    if (
        progress["cursor"] < len(inventory)
        or (pending and work)
        or (pending and not failed_votes)
    ):
        save_progress(engine, name, token, progress)
        return 75
    # End this finite pass. A new due pass rereads the source window; an unchanged
    # listing cannot start an endless continuation or prove its status stayed still.
    progress.update(
        last_attempted_scope=progress["scope"], retry_records=failed_records
    )
    code = 1 if failed_records or pending else 2 if disputed else 0
    if disputed:
        report.update(review_finding(saved_review_items(disputed), "bill discovery"))
        record_stage(
            "roll call review",
            "pending",
            failed_checks=report["stages"][0]["failed_checks"],
        )
    if failed_records or pending:
        # Say which bill and which step failed, so the failed turn is not anonymous.
        failed_keys = sorted({item["bill_key"] for item in map(_key, failed_records)})
        failed_checks = [
            failure_checks.get(key) or failure_check(key, "bill refresh", "failed")
            for key in failed_keys
        ] + [failure_check(key, "roll call", "not read") for key in pending]
        record_stage(
            "bill discovery",
            "failed",
            failed_checks=failed_checks,
            counts={
                "bills failing refresh": len(failed_keys),
                "bills whose roll calls were not read": len(pending),
            },
        )
        report.setdefault("stages", []).append(
            {
                "stage": "bill discovery",
                "status": "failed",
                "failed_checks": failed_checks[:12],
            }
        )
    if disputed:
        # The scheduler clears this checkpoint only when it retains this finding.
        progress[PENDING_ROLL_CALL_REVIEW] = {"code": code, "finding": report}
    progress.pop("disputed_rolls", None)
    for key in ("inventory", "cursor", "failures", "scope", "failure_checks"):
        progress.pop(key, None)
    save_progress(engine, name, token, progress)
    return code


def _key(record: dict) -> dict:
    return {"bill_key": BillSearchResult(**record).bill_key}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=("local", "production"), required=True)
    parser.add_argument("--session-code", required=True)
    parser.add_argument("--lookback-days", type=int, default=2)
    args = parser.parse_args()
    if not 0 <= args.lookback_days <= 31:
        parser.error("lookback must be between 0 and 31 days")
    engine = create_engine(
        database_url_for_target(args.target), connect_args=NO_PREPARED_STATEMENTS
    )
    try:
        report = {}
        with redirect_stdout(sys.stderr):
            code = refresh(
                engine,
                report=report,
                target=args.target,
                session_code=args.session_code,
                name=os.environ["ALETHICAL_REFRESH_JOB_NAME"],
                token=os.environ["ALETHICAL_REFRESH_JOB_TOKEN"],
                lookback_days=args.lookback_days,
            )
        print(json.dumps(report))
        return code
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(run_script("bill discovery", main))
