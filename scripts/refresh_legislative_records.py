#!/usr/bin/env python3
"""Run one due legislative refresh; the central runner owns timing and leases."""

from __future__ import annotations

import argparse
import hashlib
from contextlib import redirect_stdout
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine  # noqa: E402
from alethical.db.session import NO_PREPARED_STATEMENTS, database_url_for_target  # noqa: E402
from alethical.pipeline.legislative_refresh import (  # noqa: E402
    refresh_bills,
    refresh_roster,
    refresh_votes,
)
from scripts.load_minnesota_data import _validated_database_target  # noqa: E402
from scripts.run_scheduled_bill_refresh import failure_check  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", choices=("bills", "votes", "roster"), required=True)
    parser.add_argument("--target", choices=("local", "production"), required=True)
    parser.add_argument("--session-code", required=True)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--after-key")
    parser.add_argument("--bill-key", action="append", default=[])
    parser.add_argument("--sweep-limit", type=int, default=100)
    parser.add_argument(
        "--roster-finding",
        action="store_true",
        help="Print only the bounded service-end finding retained by the roster scheduler",
    )
    args = parser.parse_args(argv)
    if args.sweep_limit < 0:
        parser.error("--sweep-limit cannot be negative")
    url = database_url_for_target(args.target)
    _validated_database_target(args.target, url)
    engine = create_engine(url, connect_args=NO_PREPARED_STATEMENTS)
    try:
        review_required = False
        if args.kind == "bills":
            report = refresh_bills(
                engine,
                session_code=args.session_code,
                target=args.target,
                limit=args.limit,
                after_key=args.after_key,
            )
            failed = bool(report["failed"])
        elif args.kind == "roster":
            # Keep collector diagnostics out of the scheduler's JSON.
            with redirect_stdout(sys.stderr):
                report = refresh_roster(
                    engine, session_code=args.session_code, target=args.target
                )
            # Before a new legislature takes office there is nothing to do; after,
            # each follow-on step reports for itself and any failure fails the run.
            service = report.get("service") or {}
            service_end = report.get("service_end") or {}
            bio = report.get("bio") or {}
            failed = bool(
                report.get("stage_errors")
                or service.get("fetch_errors")
                or service.get("write_errors")
                or service.get("no_data")
                or service_end.get("fetch_errors")
                or bio.get("fetch_errors")
                or bio.get("write_errors")
                or bio.get("source_errors")
                or bio.get("no_profile_url")
            )
            # An unresolved date can be a continuing term or an official record
            # without an exact end. Only an unreadable source fails the check.
            report["needs_review"] = {
                f"service_end_{key}": service_end[key]
                for key in ("fetch_errors", "no_single_match", "no_exact_end")
                if service_end.get(key)
            }
            if "service_end" in (report.get("stage_errors") or {}):
                report["needs_review"]["service_end_failed"] = 1
            if args.roster_finding:
                report = {"needs_review": report["needs_review"]}
        else:
            # Keep collector diagnostics away from the retained JSON finding.
            with redirect_stdout(sys.stderr):
                report = refresh_votes(
                    engine,
                    target=args.target,
                    bill_keys=args.bill_key,
                    sweep_limit=args.sweep_limit,
                )
            failed = bool(
                report["corrections"]["failed"]
                or report["missing"]["write_errors"]
                or report["missing"]["source_errors"]
            )
            # A rejected correction is an official roll call whose names do not
            # match its own tally, or that matches no saved vote uniquely. The
            # saved vote is kept; the source inconsistency needs a person.
            review_required = bool(
                report["corrections"]["rejected"]
                or report["missing"]["no_source_match"]
                or report["missing"]["ambiguous_or_missing_names"]
            )
            # Each disputed roll call keeps its bill, action and reason, so the
            # health issue names them; the reason stops before any member name.
            disputed = [
                {
                    "bill_key": item["bill_key"],
                    "action_number": item.get("action_number"),
                    "check": failure_check(
                        item["bill_key"],
                        f"roll call {item.get('action_number')}",
                        item.get("reason") or "rejected",
                    ),
                }
                for item in report["corrections"].get("rejected", [])
            ]
            report = {
                "missing": report["missing"],
                "corrections": {
                    key: len(value)
                    for key, value in report["corrections"].items()
                    if isinstance(value, list)
                },
                "rejected_roll_calls": disputed,
                "review_required": review_required,
            }
            if disputed:
                checks = [item["check"] for item in disputed]
                report["stages"] = [
                    {"stage": "roll call review", "failed_checks": checks[:12]}
                ]
                report["finding_key"] = hashlib.sha256(
                    json.dumps(checks).encode()
                ).hexdigest()[:16]
        print(json.dumps(report, default=str, sort_keys=True))
        return 1 if failed else 2 if review_required else 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
