#!/usr/bin/env python3
"""Read 6 small official lists; queue collection without claiming publication."""

from __future__ import annotations

import argparse
from contextlib import redirect_stdout
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
from alethical.db.session import database_url_for_target, NO_PREPARED_STATEMENTS  # noqa: E402
from alethical.pipeline import campaign_finance_filings as filings  # noqa: E402
from alethical.pipeline.campaign_finance_filings import BOARD_BASE_URL  # noqa: E402
from alethical.pipeline.campaign_finance_refresh import (  # noqa: E402
    LIST_ACTIONS,
    read_lists,
    state_get,
    state_set,
)
from alethical.pipeline.record_refresh import request_refresh  # noqa: E402
from alethical.pipeline.request_limits import DatabaseRequestLimiter, RateLimitedSession  # noqa: E402


#: 6 column questions (10 s each) and 6 row reads at this limit stay inside the
#: job's 5-minute turn, with no retry; the daily run keeps the long retries.
LIST_ROW_TIMEOUT_SECONDS = 30
#: The shared runner's review exit for this job: the Board says a list is broken.
BOARD_LIST_BROKEN = 2
#: The only words a finding carries about an unread list. A reading's own error text
#: can quote the Board's response or an exception, and a finding reaches a public issue.
BOARD_VIEW_BROKEN = "board_view_broken"
UNREADABLE = "unreadable"


def discover(engine):
    """Compare the 6 lists with the last handled set and ask for collection on a change.

    A list read cleanly is compared even when another list could not be read, so a
    changed register still starts collection while the Board has 1 list down. An
    unread list keeps its last handled hash, so it is compared again once it reads.
    Exit 0 when all 6 read; 2 (review) when every unread list is one the Board itself
    says is broken; 1 for any other failure to read.

    The finding holds only code-owned words: list names from ``LIST_ACTIONS`` and 1 of
    2 categories per unread list, as a ``lists`` stage the health report already
    prints. Its ``finding_key`` is built from those pairs alone, so the same outage
    repeating keeps 1 key and a change in which list is down, or why, makes a new one.
    """
    http = RateLimitedSession(filings.http_session(), DatabaseRequestLimiter(engine))
    try:
        with redirect_stdout(sys.stderr):
            readings = read_lists(http, BOARD_BASE_URL, LIST_ROW_TIMEOUT_SECONDS)
    finally:
        http.close()
    known = {r.action: r for r in readings if r.action in LIST_ACTIONS}
    read = {
        a: r.content_hash for a, r in known.items() if not r.error and r.content_hash
    }
    unread = {
        action: BOARD_VIEW_BROKEN
        if known.get(action) is not None and known[action].board_broken
        else UNREADABLE
        for action in LIST_ACTIONS
        if action not in read
    }
    with Session(engine) as db:
        previous = state_get(db, "source_discovery:campaign") or {}
        changed = sorted(a for a, h in read.items() if previous.get(a) != h)
        if changed:
            request_refresh(db, "campaign-money", now=datetime.now(UTC))
            state_set(db, "source_discovery:campaign", {**previous, **read})
    finding = {
        "status": "complete" if not unread else "incomplete",
        "lists_read": len(read),
        "collection_requested": bool(changed),
    }
    if changed:
        finding["changed_lists"] = changed
    if not unread:
        return 0, finding
    pairs = sorted(unread.items())
    finding["stages"] = [
        {
            "stage": "lists",
            "failed_checks": [f"{action}: {category}" for action, category in pairs],
            "affected_committees": [],
            "affected_years": [],
        }
    ]
    finding["finding_key"] = hashlib.sha256(json.dumps(pairs).encode()).hexdigest()[:16]
    if all(category == BOARD_VIEW_BROKEN for _action, category in pairs):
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
