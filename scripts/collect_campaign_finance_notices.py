#!/usr/bin/env python3
"""Collect large-contribution notices, and which notice windows apply, from the source (#2347).

Net: reads the Minnesota Campaign Finance Board's one page of large-contribution
notices, fetches each notice PDF we do not already hold (once, then kept in the
raw-source-files bucket), and records each notice's fields. Then reads the Secretary of
State's primary and general-election candidate files to record which notice windows do
not apply to which candidates (Minnesota Statutes 10A.20 subd. 5(d)).

A failure keeps every record already held and exits 1, so the workflow opens or
updates an issue. ``--dry-run`` reads the sources and writes nothing anywhere.

Usage::

    PYTHONPATH=. uv run python scripts/collect_campaign_finance_notices.py --target production --dry-run
    PYTHONPATH=. uv run python scripts/collect_campaign_finance_notices.py --target production
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from contextlib import redirect_stdout
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from alethical.db.session import (  # noqa: E402
    NO_PREPARED_STATEMENTS,
    database_url_for_target,
    normalize_database_url,
)
from alethical.pipeline import campaign_finance_filings as filings  # noqa: E402
from alethical.pipeline import campaign_finance_notices as notices  # noqa: E402
from alethical.pipeline.collection_run_summary import (  # noqa: E402
    record_stage,
    run_script,
)
from alethical.pipeline.cache_purge import (  # noqa: E402
    clear_and_note,
    when_notices_or_statements_are_stored,
)
from alethical.pipeline.raw_file_store import raw_file_store_from_env  # noqa: E402
from alethical.pipeline.notice_collection_lock import (  # noqa: E402
    NoticeWriterBusy,
    NoticeWriterLost,
)
from alethical.pipeline.campaign_notice_reference import load_reference  # noqa: E402
from alethical.pipeline.request_limits import DatabaseRequestLimiter, RateLimitedSession  # noqa: E402


# Completed elections only. Treat the primary and general as one reviewed
# pair. A lost row can falsely remove a candidate's reporting window.
# See docs/implementation/sitewide-record-refresh.md before changing either.
REVIEWED_BALLOTS = {
    2026: (
        "34a2f3fd6ee14a5d6d998e82798610f3f6b3708ec5d78343cde06c75a24bbf46",
        "7dd90cd87b450b1651dcda3becb0867dfdfe259a2bac31854584558a6fe8e47d",
    ),
}


def _ballot(http) -> tuple[list, list, list[str]]:
    expected = REVIEWED_BALLOTS.get(notices.BALLOT_SOURCE_YEAR)
    if expected is None:
        return [], [], ["ballot pair needs review"]
    files = []
    urls = (notices.PRIMARY_CANDIDATES_URL, notices.GENERAL_CANDIDATES_URL)
    for url, digest in zip(urls, expected, strict=True):
        try:
            # The scheduler retries failed turns. Do not delay notice delivery
            # for the Board PDF retry budget on an unrelated state server.
            response = http.get(url, timeout=15, allow_redirects=False)
        except Exception as error:  # noqa: BLE001 - keep prior exclusions and report failure
            return [], [], [f"{url}: {type(error).__name__}"]
        if response.status_code != 200:
            return [], [], [f"{url}: HTTP {response.status_code}"]
        body = response.content.removeprefix(b"\xef\xbb\xbf")
        normalized = b"\n".join(sorted(body.splitlines()))
        if hashlib.sha256(normalized).hexdigest() != digest:
            return [], [], [f"{url}: ballot contents changed or incomplete"]
        files.append(notices.parse_candidate_file(body))
    return files[0], files[1], []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target",
        default=os.environ.get("ALETHICAL_DATABASE_TARGET") or "local",
        choices=("local", "production"),
    )
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--json", action="store_true", help="Print a safe source-check summary as JSON."
    )
    parser.add_argument(
        "--refresh-existing",
        action="store_true",
        help="Re-download held notice PDFs to detect corrections at unchanged addresses.",
    )
    parser.add_argument(
        "--pdf-cache",
        default=None,
        help="A folder of notice PDFs already read. Read from it before asking the "
        "Board, and saved into it after, so a dry run's reads are reused.",
    )
    parser.add_argument(
        "--skip-ballot",
        action="store_true",
        help="Leave the notice windows' ballot exclusions as they are.",
    )
    args = parser.parse_args()

    engine = create_engine(
        normalize_database_url(
            args.database_url or database_url_for_target(args.target)
        ),
        connect_args=NO_PREPARED_STATEMENTS,
    )
    try:
        if args.json:
            output = sys.stdout
            with redirect_stdout(sys.stderr):
                return _collect(args, engine, json_output=output)
        return _collect(args, engine)
    except (NoticeWriterBusy, NoticeWriterLost) as error:
        print(str(error), file=sys.stderr)
        record_stage(
            "notices", "skipped", details=["notice/statement writer unavailable"]
        )
        return 76
    finally:
        engine.dispose()


def notice_finding(report, *, now_year: int, skip_ballot: bool, failed: bool) -> dict:
    missing_windows = sorted(set(report.observed_years) - notices.NOTICE_WINDOWS.keys())
    missing_ballot_sources = (
        [now_year]
        if not skip_ballot
        and now_year in notices.NOTICE_WINDOWS
        and now_year != notices.BALLOT_SOURCE_YEAR
        else []
    )
    needs_review = bool(
        missing_windows or missing_ballot_sources or report.parse_failures
    )
    return {
        "status": "failed" if failed else "review" if needs_review else "complete",
        "finding_key": hashlib.sha256(
            json.dumps(
                {
                    "missing_windows": missing_windows,
                    "missing_ballot_sources": missing_ballot_sources,
                    "unreadable_notices": len(report.parse_failures),
                },
                sort_keys=True,
            ).encode()
        ).hexdigest(),
        "source_url": notices.NOTICE_LIST_URL,
        "source_page_sha256": report.source_page_sha256,
        "observed_notice_years": report.observed_years,
        "missing_notice_window_years": missing_windows,
        "ballot_source_years_needing_review": missing_ballot_sources,
        "notices_needing_reading": len(report.parse_failures),
        "notices_listed": report.listed,
        "repeated_links": report.repeated_links,
        "notices_kept": report.new,
        "notices_corrected": report.changed,
    }


def _save_ballot(db, reference, now, primary, general, *, dry_run):
    if not reference.still_current(db, require_payments=True):
        raise notices.BallotReferenceChanged(
            "ballot reference changed; exclusions retained"
        )
    filers = reference.filers
    sub_types = reference.sub_types
    decided = notices.record_window_exclusions(
        db,
        election_year=now.year,
        filers=filers,
        sub_types=sub_types,
        completion_check=lambda: reference.still_current(db, require_payments=True),
        primary=primary,
        general=general,
        dry_run=dry_run,
        now=now,
    )
    counts: dict[tuple[str, str], int] = {}
    for _registration, window, reason in decided:
        counts[(window, reason)] = counts.get((window, reason), 0) + 1
    print(
        f"notice windows ruled out for {len({r for r, _, _ in decided})} "
        f"of {len(filers)} registered filers:"
    )
    for (window, reason), count in sorted(counts.items()):
        print(f"  {window}: {reason}: {count}")


def _collect(args, engine, *, json_output=None) -> int:
    now = datetime.now(UTC)
    http = RateLimitedSession(filings.http_session(), DatabaseRequestLimiter(engine))
    exit_code = 0
    ballot_failures: list[str] = []
    ballot_issue = None
    ballot_saved = False
    with Session(engine) as db:
        if not db.execute(
            text("SELECT to_regclass('cf_contribution_notice')")
        ).scalar():
            print(
                "refused: this database has no cf_contribution_notice table. Apply the "
                "migrations (alembic upgrade head).",
                file=sys.stderr,
            )
            return 1
        store = None if args.dry_run else raw_file_store_from_env()
        report = notices.collect_notices(
            db,
            http,
            store,
            dry_run=args.dry_run,
            cache=notices.PdfCache(args.pdf_cache),
            now=now,
            refresh_existing=args.refresh_existing,
        )
        print(
            f"notices listed on the Board's page: {report.listed}; already held: "
            f"{report.already_held}; {'would read' if args.dry_run else 'read and kept'}: "
            f"{report.new}; changed PDFs: {report.changed}"
        )
        for line in report.page_errors:
            print(f"page problem: {line}")
        for line in report.fetch_failures:
            print(f"could not fetch: {line}")
        for line in report.parse_failures:
            print(f"kept but not shown (could not read every field): {line}")
        if not report.ok:
            exit_code = 1

        if (
            not args.skip_ballot
            and now.year in notices.NOTICE_WINDOWS
            and now.year == notices.BALLOT_SOURCE_YEAR
        ):
            primary, general, failures = _ballot(http)
            ballot_failures = failures
            for line in failures:
                print(f"ballot file problem: {line}")
            if failures:
                exit_code = 1
            else:
                try:
                    reference = load_reference(engine, require_payments=True)
                except ValueError:
                    ballot_issue = "ballot reference unavailable"
                    exit_code = 1
                else:
                    try:
                        _save_ballot(
                            db, reference, now, primary, general, dry_run=args.dry_run
                        )
                        ballot_saved = not args.dry_run
                    except notices.BallotReferenceChanged:
                        ballot_issue = "ballot reference changed"
                        exit_code = exit_code or 76
                    except (NoticeWriterBusy, NoticeWriterLost):
                        ballot_issue = "ballot writer unavailable"
                        exit_code = exit_code or 76
    if ballot_issue:
        print(f"{ballot_issue}; exclusions retained", file=sys.stderr)
    # A successful copy moves the copy date every card prints, so clear the saved
    # answers even when no notice is new (#1979).
    clearing_failed, clearing_note = clear_and_note(
        when_notices_or_statements_are_stored(),
        stored=not args.dry_run
        and (report.ok or report.new > 0 or report.changed > 0 or ballot_saved),
    )
    if clearing_failed:
        exit_code = 1
    finding = notice_finding(
        report, now_year=now.year, skip_ballot=args.skip_ballot, failed=bool(exit_code)
    )
    if not exit_code and finding["status"] == "review":
        exit_code = 2
    # What this run did, for the failure review (#2350).
    checks = [
        name
        for name, problems in (
            ("notice page", report.page_errors),
            ("notice PDF fetch", report.fetch_failures),
            ("ballot files", ballot_failures),
            ("clearing saved answers", [clearing_note] if clearing_failed else []),
        )
        if problems
    ]
    if ballot_issue:
        checks.append(ballot_issue)
    checks += (
        ["notice windows need review"] if finding["missing_notice_window_years"] else []
    )
    checks += (
        ["ballot source year needs review"]
        if finding["ballot_source_years_needing_review"]
        else []
    )
    checks += ["notice fields need review"] if report.parse_failures else []
    if not args.dry_run and report.ok:
        finding["notices_held"] = report.new + report.already_held + report.changed
    if exit_code == 76:
        finding["status"] = "deferred"
    if checks and exit_code in (1, 76):
        # Only code-owned check names. Omit exception messages and source text.
        finding["stages"] = [{"stage": "notices", "failed_checks": checks}]
        finding["finding_key"] = hashlib.sha256(
            json.dumps([finding["finding_key"], checks]).encode()
        ).hexdigest()
    record_stage(
        "notices",
        "skipped"
        if exit_code == 76
        else "failed"
        if exit_code
        else "dry_run"
        if args.dry_run
        else "published"
        if report.new or report.changed
        else "unchanged",
        failed_checks=checks,
        details=[
            *report.page_errors,
            *report.fetch_failures,
            *ballot_failures,
            clearing_note,
        ],
        counts={
            "notices listed": report.listed,
            "notices kept": report.new,
            "notices corrected": report.changed,
        },
    )
    if json_output is not None:
        print(json.dumps(finding, sort_keys=True), file=json_output)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(run_script("notices", main))
