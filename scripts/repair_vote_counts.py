"""Audit or repair stored vote counts for one held Minnesota legislative session.

Run with `uv run python -m scripts.repair_vote_counts`. The default is a dry run.
A write repairs only derived stats and rolls back if a compared value changed.
The JSON report gives the previous and derived values for each affected row.
"""

from __future__ import annotations

import argparse
import json

from sqlalchemy import (
    Integer,
    Uuid,
    column,
    create_engine,
    func,
    select,
    update,
    values,
)
from sqlalchemy.orm import Session

from alethical.db.models import (
    Bill,
    BillStats,
    Jurisdiction,
    LegislativeSession,
    LegislatorStats,
    VoteEvent,
)
from alethical.db.session import NO_PREPARED_STATEMENTS, database_url_for_target
from alethical.pipeline.minnesota import (
    MinnesotaIngestionPipeline,
    legislator_vote_counts,
)
from alethical.pipeline.source_record_clearing import stage_source_clearing
from scripts.load_minnesota_data import _validated_database_target


def _update_counts(db, model, count, rows):
    if not rows:
        return
    compared = values(
        column("id", Uuid()),
        column("before", Integer()),
        column("after", Integer()),
        name="compared",
    ).data(rows)
    changed = db.scalars(
        update(model)
        .where(model.id == compared.c.id, count == compared.c.before)
        .values({count.key: compared.c.after})
        .returning(model.id)
    ).all()
    if len(changed) != len(rows):
        raise RuntimeError(
            "Stats changed during repair. Roll back and rerun the preview."
        )


def repair(
    db: Session, legislative_session: LegislativeSession, *, write: bool = False
) -> dict:
    session_id = legislative_session.id
    held_votes = legislator_vote_counts(db, session_id)
    member_stats = db.execute(
        select(
            LegislatorStats.id,
            LegislatorStats.legislator_id,
            LegislatorStats.vote_record_count,
        )
        .where(LegislatorStats.session_id == session_id)
        .order_by(LegislatorStats.legislator_id)
    ).all()
    member_changes = [
        (
            row.id,
            row.legislator_id,
            row.vote_record_count,
            held_votes.get(row.legislator_id, 0),
        )
        for row in member_stats
        if row.vote_record_count != held_votes.get(row.legislator_id, 0)
    ]
    missing_members = sorted(
        held_votes.keys() - {row.legislator_id for row in member_stats}
    )

    bill_counts = (
        select(VoteEvent.bill_id, func.count(VoteEvent.id).label("count"))
        .join(Bill, Bill.id == VoteEvent.bill_id)
        .where(Bill.session_id == session_id)
        .group_by(VoteEvent.bill_id)
        .subquery()
    )
    bill_count = func.coalesce(bill_counts.c.count, 0)
    bills = db.execute(
        select(
            BillStats.id,
            Bill.bill_key,
            BillStats.vote_event_count,
            bill_count.label("held"),
        )
        .select_from(Bill)
        .outerjoin(BillStats, BillStats.bill_id == Bill.id)
        .outerjoin(bill_counts, bill_counts.c.bill_id == Bill.id)
        .where(
            Bill.session_id == session_id,
            func.coalesce(BillStats.vote_event_count, 0) != bill_count,
        )
        .order_by(Bill.bill_key)
    ).all()
    # Existing bill stats can be repaired without rebuilding the bill. A missing
    # row also owes its author, action and text-version counts on bill ingestion.
    bill_changes = [row for row in bills if row.id is not None]

    if write:
        with db.begin_nested():
            _update_counts(
                db,
                LegislatorStats,
                LegislatorStats.vote_record_count,
                [
                    (row_id, before, after)
                    for row_id, _, before, after in member_changes
                ],
            )
            _update_counts(
                db,
                BillStats,
                BillStats.vote_event_count,
                [(row.id, row.vote_event_count, row.held) for row in bill_changes],
            )
            if missing_members:
                MinnesotaIngestionPipeline(db).refresh_legislator_stats(
                    {"session": legislative_session},
                    legislator_ids=set(missing_members),
                )
                made = dict(
                    db.execute(
                        select(
                            LegislatorStats.legislator_id,
                            LegislatorStats.vote_record_count,
                        ).where(
                            LegislatorStats.session_id == session_id,
                            LegislatorStats.legislator_id.in_(missing_members),
                        )
                    ).all()
                )
                if made != {member: held_votes[member] for member in missing_members}:
                    raise RuntimeError(
                        "Votes changed during repair. Roll back and rerun the preview."
                    )

            if member_changes or bill_changes or missing_members:
                stage_source_clearing(db, "legislative")

    return {
        "session": legislative_session.slug,
        "write": write,
        "member_counts": [
            {"legislator_id": str(member), "before": before, "after": after}
            for _, member, before, after in member_changes
        ]
        + [
            {"legislator_id": str(member), "before": None, "after": held_votes[member]}
            for member in missing_members
        ],
        "bill_counts": [
            {
                "bill_key": row.bill_key,
                "before": row.vote_event_count,
                "after": row.held,
            }
            for row in bill_changes
        ],
        "bills_without_stats": [
            {"bill_key": row.bill_key, "held": row.held}
            for row in bills
            if row.id is None
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=("local", "production"), required=True)
    parser.add_argument("--session", required=True, help="Exact Minnesota session slug")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    url = database_url_for_target(args.target)
    _validated_database_target(args.target, url)
    engine = create_engine(
        url, connect_args=NO_PREPARED_STATEMENTS, isolation_level="REPEATABLE READ"
    )
    try:
        with Session(engine) as db:
            legislative_session = db.scalar(
                select(LegislativeSession)
                .join(
                    Jurisdiction, Jurisdiction.id == LegislativeSession.jurisdiction_id
                )
                .where(
                    Jurisdiction.slug == "minnesota",
                    LegislativeSession.slug == args.session,
                )
            )
            if legislative_session is None:
                parser.error(
                    f"No held Minnesota legislative session named {args.session!r}"
                )
            report = repair(db, legislative_session, write=args.write)
            if args.write:
                db.commit()
    finally:
        engine.dispose()
    print(json.dumps({"target": args.target, **report}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
