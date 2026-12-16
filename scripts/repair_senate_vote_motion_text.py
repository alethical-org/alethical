#!/usr/bin/env python3
"""Re-read the motion of Senate roll calls whose saved motion is not a motion.

Some saved Senate roll calls name a stray line of the journal page as their
motion: a page number ("10927"), a day header ("[65TH DAY"), the tail of a
wrapped line ("Committee.") or a clause cut from the middle of a sentence ("No.
2432 be now adopted, ..."). This script finds those rows, re-reads each roll
call from the official Senate journal with the current parser
(``alethical.pipeline.votes.senate_motion_text``) and replaces only the
``vote_event.motion_text`` of a row whose roll call it found again with the
same yes and no counts. Nothing else on the row, and no other row, changes.

A row is accepted only when exactly 1 roll call in the bill's own journal passage
carries the saved yes and no counts, or when the action's kind (a motion versus a
passage) leaves exactly 1. When the journal names no motion, the row takes the official
action text, which is what a fresh ingest saves. Every other row is listed and
left as it is.

Usage:
    # dry run (default): prints old and new motion with the counts, writes nothing
    uv run python scripts/repair_senate_vote_motion_text.py --target production

    # apply: backs the old values up first, writes, then reads every row back
    uv run python scripts/repair_senate_vote_motion_text.py --target production \\
        --apply --backup-path ~/alethical-backups/senate-motion-text.json

Undo: the backup file holds each row's id and old motion; set them back with
the same guard (the row still holds the new motion).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import requests
from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import Session

from alethical.db.models import Bill, BillAction, Chamber, VoteEvent
from alethical.db.session import NO_PREPARED_STATEMENTS, database_url_for_target
from alethical.pipeline.source_record_clearing import stage_source_clearing
from alethical.pipeline.votes import (
    USER_AGENT,
    ParsedVote,
    legislature_number,
    legislature_session_part,
    parse_senate_votes_scoped,
    pdf_full_text,
    pdf_pages_text,
    senate_journal_index,
    senate_pdf_for_date,
    senate_pdf_for_page,
    special_session_suffix,
    vote_conflicts_with_passage,
)

# Saved motions that are page furniture or a clause cut from a sentence.
NOT_A_MOTION = re.compile(
    r"\d+"  # page number
    r"|\[?\d+(?:ST|ND|RD|TH) DAY\]?"  # day header
    r"|Committee\."  # tail of "... as amended by the Conference Committee."
    r"|[a-z].*"  # starts mid-sentence
    r"|\d+\. .*"  # starts with the tail of "S.F. No.\n2300."
    r"|No\. \d+ .*"  # starts with the tail of "H.F.\nNo. 2432"
    r"|[HS]\.F\. No\. \d+\."  # a bare bill number
    r"|[HS]\.F\. No\. \d+ be now adopted, .*"  # a clause without its subject
)
# Actions whose roll call decided a motion rather than a passage. The Revisor
# records a conference report as 2 actions, "Senate adopted CC report and
# repassed bill" then "Third Reading Repassed", and the first carries the
# motion's tally: on HF 1141, HF 2438, SF 2077 and SF 4476 each tally matches
# only 1 roll call, the motion for the first action and the repassage for the
# second. "Senate concurred and repassed bill" carries the concurrence motion
# the same way (SF 1750: 59-8 motion, then 56-9 repassage).
MOTION_ACTION = re.compile(
    r"CC report|concurred|motion|urgency|suspend|table|re-?referred", flags=re.I
)


class CachingSource:
    """Fetches each official URL once; journal PDFs run to 12 MB."""

    def __init__(self) -> None:
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": USER_AGENT})
        self._cache: dict[tuple[str, tuple[tuple[str, Any], ...]], Any] = {}

    def get(self, url: str, **kwargs: Any) -> Any:
        params = tuple(sorted((kwargs.get("params") or {}).items()))
        key = (url, params)
        if key not in self._cache:
            kwargs["timeout"] = max(kwargs.get("timeout") or 0, 120)
            response = self._session.get(url, **kwargs)
            response.raise_for_status()
            self._cache[key] = response
        return self._cache[key]


@dataclass
class Rederived:
    vote_event_id: str
    bill_key: str
    action_number: int | None
    action_text: str | None
    yes_count: int
    no_count: int
    old_motion: str
    new_motion: str | None
    journal_url: str | None
    status: str  # accepted | unchanged | left
    reason: str


def _journal_votes(
    bill: Any, action: Any, source: CachingSource
) -> tuple[list[ParsedVote], str | None]:
    """Read only roll calls that follow this bill's number in its own journal."""
    special_suffix = special_session_suffix(bill.bill_key)
    legislature = legislature_number(bill.bill_key)
    if legislature is None:
        return [], None
    if action.journal_page and special_suffix is None:
        journal = senate_pdf_for_page(
            action.journal_page, legislature=legislature, source_session=source
        )
        if journal is None:
            return [], None
        pdf_url, internal_page = journal
        text = pdf_pages_text(
            pdf_url,
            max(1, internal_page - 2),
            internal_page + 1,
            source_session=source,
        )
        page_url = f"{pdf_url}#page={internal_page}"
        return (
            parse_senate_votes_scoped(text, bill.file_type, bill.file_number, page_url),
            pdf_url,
        )
    index = senate_journal_index(
        source_session=source, special_suffix=special_suffix, legislature=legislature
    )
    special_session_year = (
        int(legislature_session_part(bill.bill_key)[:4]) if special_suffix else None
    )
    pdf_url = senate_pdf_for_date(
        action.action_at, journal_index=index, special_session_year=special_session_year
    )
    if not pdf_url:
        return [], None
    text = pdf_full_text(pdf_url, source_session=source)
    scoped = parse_senate_votes_scoped(text, bill.file_type, bill.file_number, pdf_url)
    return scoped, pdf_url


def _pick(votes: list[ParsedVote], action: Any) -> tuple[ParsedVote | None, str]:
    if not votes:
        return None, "no roll call with the saved counts in the journal"
    votes = [vote for vote in votes if not vote_conflicts_with_passage(vote, action)]
    if not votes:
        return None, "roll calls with the saved counts were on different questions"
    if len(votes) == 1:
        return votes[0], "1 roll call with the saved counts"
    wants_motion = bool(MOTION_ACTION.search(action.action_text or ""))
    kind = [
        vote
        for vote in votes
        if bool(re.search(r"passage of", vote.motion_text or "", flags=re.I))
        is not wants_motion
    ]
    if len(kind) == 1:
        label = "motion" if wants_motion else "passage"
        return kind[0], f"{len(votes)} roll calls share the counts; 1 is a {label}"
    return (
        None,
        f"{len(votes)} roll calls share the counts; action kind leaves {len(kind)}",
    )


def rederive(db: Session, event: VoteEvent, source: CachingSource) -> Rederived:
    bill = db.get(Bill, event.bill_id)
    action = db.get(BillAction, event.bill_action_id)
    base = {
        "vote_event_id": str(event.id),
        "bill_key": bill.bill_key,
        "action_number": action.action_number,
        "action_text": action.action_text,
        "yes_count": event.yes_count,
        "no_count": event.no_count,
        "old_motion": event.motion_text,
    }
    try:
        votes, journal_url = _journal_votes(bill, action, source)
    except Exception as exc:  # noqa: BLE001 - reported, row left as it is
        return Rederived(
            **base,
            new_motion=None,
            journal_url=None,
            status="left",
            reason=f"journal read failed: {type(exc).__name__}: {exc}",
        )

    def same_counts(items: list[ParsedVote]) -> list[ParsedVote]:
        return [
            vote
            for vote in items
            if (vote.yes_count, vote.no_count) == (event.yes_count, event.no_count)
        ]

    vote, reason = _pick(same_counts(votes), action)
    if vote is None:
        return Rederived(
            **base,
            new_motion=None,
            journal_url=journal_url,
            status="left",
            reason=reason,
        )
    new_motion = vote.motion_text or action.action_text
    if not vote.motion_text:
        reason += "; journal names no motion, official action text used"
    status = "unchanged" if new_motion == event.motion_text else "accepted"
    return Rederived(
        **base,
        new_motion=new_motion,
        journal_url=journal_url,
        status=status,
        reason=reason,
    )


def candidate_events(db: Session, event_ids: list[str]) -> list[VoteEvent]:
    stmt = (
        select(VoteEvent)
        .join(Chamber, Chamber.id == VoteEvent.chamber_id)
        .join(Bill, Bill.id == VoteEvent.bill_id)
        .where(Chamber.slug == "senate", VoteEvent.motion_text.is_not(None))
        .order_by(Bill.bill_key, VoteEvent.id)
    )
    if event_ids:
        stmt = stmt.where(VoteEvent.id.in_(event_ids))
    return [
        event
        for event in db.scalars(stmt).all()
        if NOT_A_MOTION.fullmatch(event.motion_text.strip())
    ]


def _safe_backup_path(raw: str) -> Path:
    path = Path(raw).expanduser().resolve()
    if any((folder / ".git").exists() for folder in path.parents):
        raise SystemExit("--backup-path must be outside every git checkout")
    if path.exists():
        raise SystemExit(f"--backup-path already exists: {path}")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target", choices=("local", "production"), required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--backup-path", default=None)
    parser.add_argument("--event-id", action="append", default=[])
    parser.add_argument("--report-path", default=None)
    args = parser.parse_args(argv)
    if args.apply and not args.backup_path:
        parser.error("--apply requires --backup-path outside the repository")
    backup_path = _safe_backup_path(args.backup_path) if args.apply else None

    engine = create_engine(
        database_url_for_target(args.target), connect_args=NO_PREPARED_STATEMENTS
    )
    source = CachingSource()
    with Session(engine) as db:
        events = candidate_events(db, args.event_id)
        results = [rederive(db, event, source) for event in events]

    for item in results:
        print(
            f"[{item.status}] {item.bill_key} action {item.action_number} "
            f"{item.yes_count}-{item.no_count}  {item.vote_event_id}\n"
            f"    old: {item.old_motion!r}\n"
            f"    new: {item.new_motion!r}\n"
            f"    why: {item.reason}"
        )
    accepted = [item for item in results if item.status == "accepted"]
    left = [item for item in results if item.status == "left"]
    print(
        f"\n{len(results)} rows checked: {len(accepted)} accepted, "
        f"{len(left)} left as they are, "
        f"{len(results) - len(accepted) - len(left)} already correct"
    )
    if args.report_path:
        Path(args.report_path).expanduser().write_text(
            json.dumps([asdict(item) for item in results], indent=2) + "\n"
        )
    if not args.apply:
        print("dry run: nothing written. Re-run with --apply --backup-path to write.")
        return 0
    if not accepted:
        return 0

    assert backup_path is not None
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    backup_path.write_text(
        json.dumps(
            {
                "target": args.target,
                "written_at": datetime.now(UTC).isoformat(),
                "table": "vote_event",
                "column": "motion_text",
                "rows": [asdict(item) for item in accepted],
            },
            indent=2,
        )
        + "\n"
    )
    backup_path.chmod(0o600)
    print(f"backup written: {backup_path}")

    with Session(engine) as db:
        written = 0
        for item in accepted:
            result = db.execute(
                update(VoteEvent)
                .where(
                    VoteEvent.id == item.vote_event_id,
                    VoteEvent.motion_text == item.old_motion,
                    VoteEvent.yes_count == item.yes_count,
                    VoteEvent.no_count == item.no_count,
                )
                .values(motion_text=item.new_motion)
            )
            written += result.rowcount
        if written != len(accepted):
            db.rollback()
            print(
                f"refused: {written} of {len(accepted)} rows still held their "
                "old value; nothing written",
                file=sys.stderr,
            )
            return 1
        stage_source_clearing(db, "legislative")
        db.commit()

    with Session(engine) as db:
        mismatched = [
            item.vote_event_id
            for item in accepted
            if db.get(VoteEvent, item.vote_event_id).motion_text != item.new_motion
        ]
    if mismatched:
        print(f"read-back mismatch: {mismatched}", file=sys.stderr)
        return 1
    print(f"applied and read back: {written} vote_event rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
