#!/usr/bin/env python3
"""Start the money refresh when the Board releases reports, and prove the release.

Run by the shared updater as the ``campaign-release`` job, registered only inside a
release window (from 8:00 a.m. Central the day after a due date, for up to 3 days). Prints 1
JSON finding on standard output and nothing else. Exit 0 when on track, 2 when the
release is not proven 15 minutes after 8:00 or the totals are not published 2 hours
after it, 1 when every Board probe this turn failed. The rule is in
``alethical/pipeline/campaign_report_release.py``.

    PYTHONPATH=. uv run python scripts/check_campaign_report_release.py --target local
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
import json
from pathlib import Path
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from alethical.db.models import SourceRefreshState  # noqa: E402
from alethical.db.session import NO_PREPARED_STATEMENTS, database_url_for_target  # noqa: E402
from alethical.pipeline import campaign_finance_filings as filings  # noqa: E402
from alethical.pipeline import campaign_report_release as release_rule  # noqa: E402
from alethical.pipeline.campaign_finance_refresh import (  # noqa: E402
    LAST_FULL_REFRESH_KEY,
    state_get,
    state_update,
)
from alethical.pipeline.legislator_committee_match import (  # noqa: E402
    is_for_a_legislative_office,
)
from alethical.pipeline.record_refresh import request_refresh  # noqa: E402
from alethical.pipeline.request_limits import (  # noqa: E402
    DatabaseRequestLimiter,
    RateLimitedSession,
)

#: Sitting legislators' confirmed committees, with the kind the live snapshot holds.
_MEMBERS_SQL = text("""
SELECT DISTINCT l.registration_number, k.kind, l.office_as_reviewed
FROM legislator_campaign_committee l
JOIN cf_filing_current live ON TRUE
JOIN cf_filer k ON k.snapshot_id = live.snapshot_id
              AND k.registration_number = l.registration_number
JOIN legislator_service_period p ON p.legislator_id=l.legislator_id AND p.is_current
JOIN legislative_session s ON p.session_id=s.id AND s.is_current
WHERE l.decision = 'confirmed' AND l.withdrawn_at IS NULL
  AND k.kind='candidate_committee'
""")

#: Require the accepted copy to hold the filed report and its matching summary.
_PUBLISHED_SQL = text("""
SELECT DISTINCT f.registration_number, r.report_name
FROM cf_filing f
JOIN cf_filing_current live ON live.snapshot_id = f.snapshot_id
JOIN cf_filing_snapshot s ON s.id=f.snapshot_id
JOIN cf_filing_report r ON r.snapshot_id=f.snapshot_id
  AND r.registration_number=f.registration_number AND r.filing_year=f.filing_year
  AND r.cut_off_date=f.reported_through
JOIN cf_filer k ON k.snapshot_id=f.snapshot_id AND k.registration_number=f.registration_number
WHERE live.id AND s.status='loaded' AND s.fetch_started_at>=:released_at
  AND s.fetch_completed_at BETWEEN s.fetch_started_at AND :observed_at
  AND COALESCE(k.captured_at, s.fetch_completed_at) BETWEEN :released_at AND s.fetch_completed_at
  AND r.effective_amendment_index>=0 AND NOT r.special_election
  AND f.registration_number = ANY(:registrations)
  AND f.filing_year = :year
  AND f.reported_through = :period_end
  AND f.captured_at BETWEEN :released_at AND s.fetch_completed_at
""")


def _probe(http, committee, segment, deadline):
    """One attempt per tab. Shared cooldowns still apply, the next turn retries."""
    kind, number = committee.kind, committee.registration_number
    url = filings.viewer_url(kind)

    def read(tab):
        response = http.post(
            url,
            data=filings.viewer_form(number, segment, tab),
            timeout=10,
            deadline=deadline,
        )
        if response.status_code != 200:
            raise RuntimeError("Board tab unavailable")
        return response.json()

    catalogue, errors = filings.parse_catalogue_payload(read("reports_data"), number)
    if errors:
        raise RuntimeError("Board catalogue unreadable")
    return catalogue, filings.parse_financial_tab(read("financial"), kind, segment)


def run(engine, now: datetime, *, clock=None) -> tuple[dict, int]:
    release = release_rule.active_release(now)
    if release is None:
        return {"status": "no_release_window"}, 0
    with Session(engine) as db:
        state = state_get(db, release.key) or {}
        money = db.get(SourceRefreshState, "campaign-money")
        money_started_at = money.last_started_at if money else None
        state, request_money = release_rule.start(release, state, now, money_started_at)
        if request_money:
            request_refresh(db, "campaign-money", now=now)
        # Do not make the release trigger depend on a successful source probe.
        state_update(db, set_values={release.key: state})

        committees = [
            release_rule.Committee(
                row["registration_number"],
                filings.FilerKind(getattr(row["kind"], "value", row["kind"])),
            )
            for row in db.execute(_MEMBERS_SQL).mappings()
            if is_for_a_legislative_office(row["office_as_reviewed"])
        ]
        published = 0
        if release.member_period_end is not None and committees:
            rows = db.execute(
                _PUBLISHED_SQL,
                {
                    "registrations": [c.registration_number for c in committees],
                    "year": release.member_period_end.year,
                    "period_end": release.member_period_end,
                    "released_at": release.at,
                    "observed_at": now,
                },
            )
            expected = release_rule.report_kind(release.member_report)
            published = len(
                {
                    number
                    for number, name in rows
                    if expected and release_rule.report_kind(name) == expected
                }
            )

    http = RateLimitedSession(filings.http_session(), DatabaseRequestLimiter(engine))

    deadline = monotonic() + 90
    try:
        state, finding, code = release_rule.check(
            release,
            state,
            now=now,
            clock=clock,
            committees=committees,
            members_published=published,
            probe=lambda committee, segment: _probe(http, committee, segment, deadline),
        )
    finally:
        http.close()
    with Session(engine) as db:
        # A full pass may have copied an unchanged summary before the Board
        # updated it. Request once more after that pass, never while it runs.
        if finding["release_verified"] and not published and not state.get("retry_at"):
            verified = datetime.fromisoformat(state["release_verified_at"])
            last = state_get(db, LAST_FULL_REFRESH_KEY)
            money = db.get(SourceRefreshState, "campaign-money")
            if (
                last
                and release.at <= datetime.fromisoformat(last) < verified
                and money
                and money.last_started_at
                and money.last_started_at < verified
                and money.last_finished_at
                and money.last_finished_at >= money.last_started_at
            ):
                state["retry_at"] = now.isoformat()
                request_refresh(db, "campaign-money", now=now)
        finding["retry_at"] = state.get("retry_at")
        state_update(db, set_values={release.key: state})
    return finding, code


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target", choices=("local", "production"), required=True)
    args = parser.parse_args()
    engine = create_engine(
        database_url_for_target(args.target), connect_args=NO_PREPARED_STATEMENTS
    )
    try:
        finding, code = run(engine, datetime.now(UTC), clock=lambda: datetime.now(UTC))
        print(json.dumps(finding, sort_keys=True))
        return code
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
