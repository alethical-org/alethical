#!/usr/bin/env python3
"""Continue a leased bill inventory pass without losing corrections after a crash."""

from __future__ import annotations

import argparse
import contextlib
from dataclasses import asdict
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
from alethical.db.models import Bill, LegislativeSession  # noqa: E402
from alethical.db.session import NO_PREPARED_STATEMENTS, database_url_for_target  # noqa: E402
from alethical.pipeline.collection_run_summary import record_stage, run_script  # noqa: E402
from alethical.pipeline.record_refresh import load_progress, save_progress  # noqa: E402
from alethical.pipeline.legislative_refresh import refresh_bills  # noqa: E402
from alethical.pipeline.legislative_calendar import session_refresh_interval  # noqa: E402
from alethical.pipeline.minnesota import (  # noqa: E402
    BillSearchResult,
    discover_complete_session_bills,
)
from alethical.pipeline.sessions import session_definition  # noqa: E402
from alethical.pipeline.votes import rate_limited_source_session, reconcile_saved_votes  # noqa: E402
from scripts.load_minnesota_data import _validated_database_target  # noqa: E402

CHUNK_SIZE = 100
CONTINUE = 75
# A pass finished, but the official record disagrees with saved roll calls. Those
# are kept unchanged for a person to check; retrying cannot change the answer.
REVIEW = 2
STAGE = "bill sweep"


def failure_check(bill_key: str, step: str, reason: str) -> str:
    """1 public line naming the bill, the step and a code-owned reason.

    Only the part before any colon is kept: a reason can end with a member's name
    or source wording, and this line is printed on a public issue.
    """
    reason = re.sub(r"[^A-Za-z0-9_ ./-]+", " ", reason.split(":", 1)[0]).strip()
    return f"{bill_key} {step}: {reason or 'failed'}"[:80].rstrip()


def refresh_failure_check(entry: dict) -> str:
    if entry.get("drops"):
        return failure_check(
            entry["bill_key"],
            "bill refresh",
            "fewer " + " ".join(sorted(entry["drops"])) + " than stored",
        )
    return failure_check(entry["bill_key"], "bill refresh", entry.get("error") or "")


def stored_bill_keys(engine, session_code: str) -> set[str]:
    with Session(engine) as db:
        return set(
            db.scalars(
                select(Bill.bill_key)
                .join(LegislativeSession, Bill.session_id == LegislativeSession.id)
                .where(LegislativeSession.slug == session_definition(session_code).slug)
            )
        )


def check_pending_votes(
    engine, *, target: str, bill_keys: list[str]
) -> tuple[list[str], dict[str, str]]:
    """Bills whose roll calls could not be read, retried; and those whose saved roll
    calls the official record disagrees with, kept for review with the reason."""
    source = rate_limited_source_session(engine, target=target)
    try:
        with Session(engine) as db:
            report = reconcile_saved_votes(
                db,
                bill_keys=bill_keys,
                safety_sweep_limit=0,
                dry_run=False,
                source_session=source,
            )
        rejected: dict[str, str] = {}
        for item in report.rejected:
            rejected.setdefault(
                item.bill_key,
                failure_check(item.bill_key, "roll call", item.reason or "rejected"),
            )
        return sorted({item.bill_key for item in report.failed}), rejected
    finally:
        source.close()


def run_chunk(
    engine,
    *,
    name: str,
    token: str,
    target: str,
    session_code: str,
    now: datetime | None = None,
    report: dict | None = None,
) -> int:
    """Run 1 turn of the pass. ``report`` receives what the turn found."""
    report = report if report is not None else {}
    now = now or datetime.now(UTC)
    session_definition(session_code)
    progress = load_progress(engine, name, token)
    if progress.get("session_code", session_code) != session_code:
        raise RuntimeError("Saved bill refresh progress belongs to another session")
    progress["session_code"] = session_code
    pending = progress.get("pending_votes", [])
    if pending:
        checked = pending[:CHUNK_SIZE]
        failed_votes, rejected = check_pending_votes(
            engine, target=target, bill_keys=checked
        )
        # Keep the saved retry order; only roll calls newly owed join the back.
        owed = (set(progress.get("failed_votes", [])) - set(checked)) | set(
            failed_votes
        )
        progress["failed_votes"] = [
            key for key in progress.get("failed_votes", []) if key in owed
        ] + [key for key in failed_votes if key not in progress.get("failed_votes", [])]
        progress["rejected_votes"] = {
            key: check
            for key, check in progress.get("rejected_votes", {}).items()
            if key not in checked
        } | rejected
        progress["pending_votes"] = pending[CHUNK_SIZE:]
        save_progress(engine, name, token, progress)
        report.update(status="continuing", step="roll calls", bills=len(checked))
        return CONTINUE
    # Keep failed records available for bounded retries, without letting one
    # unresolved record suppress all later bills and corrections indefinitely.
    # A pass in flight stays pinned; only a finished pass can refresh discovery.
    if "inventory" in progress and "pass_started_at" not in progress:
        progress["pass_started_at"] = now.isoformat()
        save_progress(engine, name, token, progress)
    refresh_inventory = bool(
        progress.get("pass_complete")
        and (progress.get("failures") or progress.get("failed_votes"))
        and now
        >= datetime.fromisoformat(progress["pass_started_at"])
        + session_refresh_interval(session_code, now.date())
    )
    if "inventory" not in progress or refresh_inventory:
        source = rate_limited_source_session(engine, target=target)
        try:
            inventory = discover_complete_session_bills(
                source, session_code=session_code
            )
        finally:
            source.close()
        keys = sorted(item.bill_key for item in inventory)
        if not keys or len(keys) != len(set(keys)):
            raise RuntimeError("The bill source inventory is empty or duplicated")
        missing = (
            set(progress.get("previous_inventory_keys", []))
            | {
                BillSearchResult(**item).bill_key
                for item in progress.get("inventory", [])
            }
            | stored_bill_keys(engine, session_code)
        ) - set(keys)
        if missing:
            raise RuntimeError(
                f"The bill source inventory omitted {len(missing)} previously listed bills"
            )
        progress.update(
            inventory=[asdict(item) for item in inventory],
            cursor=None,
            failures=progress.get("failures", []),
            pending_votes=[],
            pass_complete=False,
            pass_started_at=now.isoformat(),
            inventory_sha256=hashlib.sha256(json.dumps(keys).encode()).hexdigest(),
        )
        save_progress(engine, name, token, progress)
    inventory = [BillSearchResult(**item) for item in progress["inventory"]]
    retrying = progress.get("pass_complete", False)
    if retrying:
        # Retry in saved order: a retried record moves to the back of its list,
        # so a bounded chunk reaches every failed record before any repeats.
        by_key = {item.bill_key: item for item in inventory}
        work = [by_key[key] for key in progress.get("failures", []) if key in by_key][
            :CHUNK_SIZE
        ]
        # Failed bills and unread roll calls take turns. A bill that fails every
        # retry would otherwise keep the roll calls owed on other bills unread.
        if progress.get("failed_votes") and (
            not work or progress.get("last_retry") == "bills"
        ):
            work = []
            progress["last_retry"] = "roll calls"
        elif work:
            progress["last_retry"] = "bills"
    else:
        cursor = progress.get("cursor")
        work = [
            item
            for item in sorted(inventory, key=lambda item: item.bill_key)
            if cursor is None or item.bill_key > cursor
        ][:CHUNK_SIZE]
    if not work:
        failed_votes = progress.get("failed_votes", [])
        if failed_votes:
            retry_votes = failed_votes[:CHUNK_SIZE]
            still_failed, rejected = check_pending_votes(
                engine, target=target, bill_keys=retry_votes
            )
            progress["failed_votes"] = failed_votes[CHUNK_SIZE:] + still_failed
            progress["rejected_votes"] = {
                key: check
                for key, check in progress.get("rejected_votes", {}).items()
                if key not in retry_votes
            } | rejected
            save_progress(engine, name, token, progress)
            if still_failed:
                record_failures(progress)
                return 1
            report.update(status="continuing", step="roll call retries")
            return CONTINUE
        rejected_votes = progress.get("rejected_votes", {})
        save_progress(
            engine,
            name,
            token,
            {
                "session_code": session_code,
                "previous_inventory_keys": sorted(item.bill_key for item in inventory),
                "last_inventory_sha256": progress["inventory_sha256"],
            },
        )
        if rejected_votes:
            checks = sorted(rejected_votes.values())
            report.update(
                status="review_required",
                # The health issue reads this count, as it does the votes job's.
                corrections={"rejected": len(rejected_votes)},
                stages=[{"stage": STAGE, "failed_checks": checks[:12]}],
                finding_key=hashlib.sha256(json.dumps(checks).encode()).hexdigest()[
                    :16
                ],
            )
            return REVIEW
        report.update(status="succeeded", bills=len(inventory))
        return 0
    # Queue before source writes. A crash after a bill commit cannot lose its
    # vote reconciliation; retrying a queued bill is safe and idempotent.
    progress["pending_votes"] = [item.bill_key for item in work]
    save_progress(engine, name, token, progress)
    refreshed = refresh_bills(
        engine,
        session_code=session_code,
        target=target,
        limit=CHUNK_SIZE,
        inventory=work,
    )
    failed = {item["bill_key"] for item in refreshed["failed"]}
    worked = {item.bill_key for item in work}
    progress["failures"] = [
        key for key in progress.get("failures", []) if key not in worked
    ] + [item.bill_key for item in work if item.bill_key in failed]
    progress["failure_checks"] = {
        key: check
        for key, check in progress.get("failure_checks", {}).items()
        if key not in worked
    } | {item["bill_key"]: refresh_failure_check(item) for item in refreshed["failed"]}
    if not retrying:
        progress["cursor"] = work[-1].bill_key
        progress["pass_complete"] = not any(
            item.bill_key > work[-1].bill_key for item in inventory
        )
    save_progress(engine, name, token, progress)
    # Finish the rest of an inventory even when one bill needs source review.
    # Once it is done, failed bills and unread roll calls alone retry, in turn,
    # on the runner's failure cadence.
    if retrying and failed:
        record_failures(progress)
        return 1
    report.update(status="continuing", step="bill refresh", bills=len(work))
    return CONTINUE


def record_failures(progress: dict) -> None:
    """Say which bill and which step failed, so a failed turn is never anonymous."""
    checks = progress.get("failure_checks", {})
    record_stage(
        STAGE,
        "failed",
        failed_checks=[
            checks.get(key) or failure_check(key, "bill refresh", "failed")
            for key in progress.get("failures", [])
        ]
        + [
            failure_check(key, "roll call", "source read failed")
            for key in progress.get("failed_votes", [])
        ],
        counts={
            "bills failing refresh": len(progress.get("failures", [])),
            "bills whose roll calls could not be read": len(
                progress.get("failed_votes", [])
            ),
            "bills with roll calls for review": len(progress.get("rejected_votes", {})),
        },
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=("local", "production"), required=True)
    parser.add_argument("--session-code", required=True)
    args = parser.parse_args(argv)
    name = os.environ.get("ALETHICAL_REFRESH_JOB_NAME")
    token = os.environ.get("ALETHICAL_REFRESH_JOB_TOKEN")
    if not name or not token:
        parser.error("The scheduler must supply the job name and lease token")
    url = database_url_for_target(args.target)
    _validated_database_target(args.target, url)
    engine = create_engine(url, connect_args=NO_PREPARED_STATEMENTS)
    report: dict = {}
    try:
        # The runner reads this command's standard output as its finding, so
        # anything the collectors print goes to standard error instead.
        with contextlib.redirect_stdout(sys.stderr):
            code = run_chunk(
                engine,
                name=name,
                token=token,
                target=args.target,
                session_code=args.session_code,
                report=report,
            )
    finally:
        engine.dispose()
    if code in (0, CONTINUE, REVIEW):
        print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(run_script(STAGE, main))
