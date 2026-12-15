#!/usr/bin/env python3
"""Read 6 small official lists; queue collection without claiming publication."""

from __future__ import annotations

import argparse
from contextlib import redirect_stdout
from datetime import UTC, datetime
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
from alethical.db.session import database_url_for_target, NO_PREPARED_STATEMENTS  # noqa: E402
from alethical.pipeline import campaign_finance_filings as filings  # noqa: E402
from alethical.pipeline.campaign_finance_refresh import read_lists, state_get, state_set  # noqa: E402
from alethical.pipeline.record_refresh import request_refresh  # noqa: E402
from alethical.pipeline.request_limits import DatabaseRequestLimiter, RateLimitedSession  # noqa: E402


#: The shared runner's review exit for this job: the Board says a list is broken.
BOARD_LIST_BROKEN = 2


def discover(engine):
    """Compare the 6 lists with the last handled set and ask for collection on a change.

    A list read cleanly is compared even when another list could not be read, so a
    changed register still starts collection while the Board has 1 list down. An
    unread list keeps its last handled hash, so it is compared again once it reads.
    Exit 0 when all 6 read; 2 (review) when every unread list is one the Board itself
    says is broken; 1 for any other failure to read.
    """
    http = RateLimitedSession(filings.http_session(), DatabaseRequestLimiter(engine))
    try:
        with redirect_stdout(sys.stderr):
            readings = read_lists(http)
    finally:
        http.close()
    read = {
        r.action: r.content_hash for r in readings if not r.error and r.content_hash
    }
    unread = [r for r in readings if r.action not in read]
    with Session(engine) as db:
        previous = state_get(db, "source_discovery:campaign") or {}
        changed = sorted(a for a, h in read.items() if previous.get(a) != h)
        if changed:
            request_refresh(db, "campaign-money", now=datetime.now(UTC))
            state_set(db, "source_discovery:campaign", {**previous, **read})
    finding = {
        "status": "complete" if not unread and len(readings) == 6 else "incomplete",
        "lists_read": len(read),
        "collection_requested": bool(changed),
    }
    if changed:
        finding["changed_lists"] = changed
    if unread:
        finding["unread_lists"] = {r.action: r.error for r in unread}
    if not unread and len(readings) == 6:
        return 0, finding
    if unread and all(r.board_broken for r in unread):
        finding["status"] = "board_list_broken"
        return BOARD_LIST_BROKEN, finding
    return 1, finding


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=("local", "production"), required=True)
    args = parser.parse_args()
    engine = create_engine(
        database_url_for_target(args.target), connect_args=NO_PREPARED_STATEMENTS
    )
    try:
        code, finding = discover(engine)
        print(json.dumps(finding, sort_keys=True))
        return code
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
