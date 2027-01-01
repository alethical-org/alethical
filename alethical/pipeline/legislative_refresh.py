"""Callable refresh operations for the shared due-work runner.

Bill text and search remain one transaction per bill. Changed-text embeddings
use the approved existing embedding path, bounded only by the bill-count caps of
each turn (100 bills in a full chunk, 25 in a dated-action pass); nothing here
enforces a money or token cap. This module never starts a summary job. Accepted
changes owe saved-page clearing in the same transaction as the records.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from alethical.db.models import Bill, SourceArtifact

from alethical.pipeline.minnesota import (
    BillSearchResult,
    MinnesotaIngestionPipeline,
    discover_session_bills,
)
from alethical.pipeline.sessions import legislature_term_start, session_definition
from alethical.pipeline.source_record_clearing import stage_source_clearing
from alethical.pipeline.votes import (
    backfill_votes,
    rate_limited_source_session,
    reconcile_saved_votes,
)


def bill_refresh_interval(
    now: date,
    *,
    sitting_start: date | None = None,
    sitting_end: date | None = None,
    special: bool = False,
) -> timedelta:
    """Use reviewed sitting dates, never a whole-biennium start/end range."""
    if sitting_start and sitting_end and sitting_start > sitting_end:
        raise ValueError("Sitting dates are reversed")
    if (
        sitting_start
        and now >= sitting_start
        and (sitting_end is None or now <= sitting_end)
    ):
        return timedelta(hours=2 if special else 4)
    if sitting_end and sitting_end < now <= sitting_end + timedelta(days=14):
        return timedelta(hours=4)
    return timedelta(days=7)


def refresh_bills(
    engine: Any,
    *,
    session_code: str,
    target: str,
    max_bill_number: int = 6000,
    limit: int = 100,
    after_key: str | None = None,
    inventory: list[BillSearchResult] | None = None,
) -> dict[str, Any]:
    # Reject unmapped future sessions before making any requests or changing rows.
    session_definition(session_code)
    if not 1 <= limit <= 500:
        raise ValueError("A bill refresh chunk must contain between 1 and 500 bills")
    source = rate_limited_source_session(engine, target=target)
    try:
        discovered = (
            inventory
            if inventory is not None
            else discover_session_bills(
                source, session_code=session_code, max_bill_number=max_bill_number
            )
        )
        if not discovered:
            raise RuntimeError(
                "The official bill inventory was empty; refresh was not accepted"
            )
        remaining = [
            item
            for item in sorted(discovered, key=lambda item: item.bill_key)
            if after_key is None or item.bill_key > after_key
        ]
        chunk = remaining[:limit]
        report: dict[str, Any] = {
            "discovered": len(discovered),
            "complete": len(remaining) <= limit,
            "next_cursor": chunk[-1].bill_key if len(remaining) > limit else None,
            "accepted": 0,
            "accepted_bill_keys": [],
            "failed": [],
            "changed_bill_keys": [],
        }
        for result in chunk:
            with Session(engine) as db:
                pipeline = MinnesotaIngestionPipeline(
                    db, sess=source, conditional_bill_text=True
                )
                try:
                    previous_hash = db.scalar(
                        select(SourceArtifact.content_hash)
                        .where(SourceArtifact.source_url == result.status_xml_uri)
                        .order_by(SourceArtifact.updated_at.desc())
                        .limit(1)
                    )
                    previous_updated = db.scalar(
                        select(Bill.updated_at).where(Bill.bill_key == result.bill_key)
                    )
                    stats = pipeline.ingest_bills([result.target])
                    if stats["bill_refresh_rejections"]:
                        report["failed"].extend(stats["bill_refresh_rejections"])
                        db.commit()  # retain rejected-source evidence, not new bill facts
                        continue
                    changed = sorted(
                        set(
                            stats["text_changed_bill_keys"]
                            + stats["summary_changed_bill_keys"]
                        )
                    )
                    if changed:
                        from alethical.pipeline.rag_ingest import (
                            build_rag_rows_for_bill_keys,
                        )

                        build_rag_rows_for_bill_keys(
                            db, changed, database_target=target
                        )
                    current_hash = db.scalar(
                        select(SourceArtifact.content_hash)
                        .where(SourceArtifact.source_url == result.status_xml_uri)
                        .order_by(SourceArtifact.updated_at.desc())
                        .limit(1)
                    )
                    current_updated = db.scalar(
                        select(Bill.updated_at).where(Bill.bill_key == result.bill_key)
                    )
                    if (
                        changed
                        or previous_hash != current_hash
                        or previous_updated != current_updated
                    ):
                        stage_source_clearing(db, "legislative")
                    db.commit()
                    report["accepted"] += 1
                    report["accepted_bill_keys"].extend(stats["bill_keys"])
                    report["changed_bill_keys"].extend(changed)
                except Exception as exc:
                    db.rollback()
                    # A database refusal names its constraint; anything else its
                    # exception type. Both are code-owned, so safe to show on a
                    # public issue, and enough to say why the bill failed.
                    constraint = getattr(
                        getattr(getattr(exc, "orig", None), "diag", None),
                        "constraint_name",
                        None,
                    )
                    report["failed"].append(
                        {
                            "bill_key": result.bill_key,
                            "error": constraint or type(exc).__name__,
                        }
                    )
        return report
    finally:
        source.close()


def refresh_votes(
    engine: Any,
    *,
    target: str,
    bill_keys: list[str] | None = None,
    sweep_limit: int = 100,
) -> dict[str, Any]:
    source = rate_limited_source_session(engine, target=target)
    try:
        with Session(engine) as db:
            missing = backfill_votes(
                db, limit=None, dry_run=False, only_missing=True, source_session=source
            )
            corrections = reconcile_saved_votes(
                db,
                bill_keys=bill_keys or [],
                safety_sweep_limit=sweep_limit,
                dry_run=False,
                source_session=source,
            )
        return {"missing": vars(missing), "corrections": corrections.to_dict()}
    finally:
        source.close()


def minnesota_today() -> date:
    return datetime.now(ZoneInfo("America/Chicago")).date()


class _MemberPagesNotReady(RuntimeError):
    """The House and Senate member pages do not yet list every PDF seat."""


def refresh_roster(
    engine: Any, *, session_code: str, target: str, today: date | None = None
) -> dict[str, Any]:
    """Keep ``session_code``'s legislature's members current from official sources.

    The roster PDF and the House and Senate member pages are the full source.
    From the day a new legislature takes office until the PDF names it, the
    Legislative Reference Library's member list says who holds each seat
    (``roster_lrl``), and the member-page steps wait. Before that day, a PDF that
    already names the next legislature leaves the saved roster unchanged.
    """
    definition = session_definition(session_code)
    from alethical.pipeline.roster_rollover import (
        promote_roster_session,
        roster_session_transition,
    )

    today = today or minnesota_today()
    if (
        definition.session_type != "regular"
        or legislature_term_start(definition) > today
    ):
        raise ValueError("The reviewed legislature has not taken office")
    source = rate_limited_source_session(engine, target=target)
    try:
        # Read and validate the complete canonical sources before any writes.
        from alethical.pipeline.roster_lrl import (
            ingest_library_roster,
            read_library_roster,
        )
        from alethical.pipeline.roster_pdf import (
            fetch_roster_pdf_text,
            parse_roster_pdf,
            roster_biennium,
            roster_is_election_list,
        )

        roster_text = fetch_roster_pdf_text(session=source)
        years = roster_biennium(roster_text)
        if years is None:
            raise ValueError("The roster PDF does not name its legislature")
        if years[0] > definition.year_start:
            # The next legislature has not taken office yet; keep this one.
            return {
                "session_slug": definition.slug,
                "waiting": "The roster PDF names a legislature that has not taken office",
            }
        pdf_members = (
            parse_roster_pdf(roster_text)
            if years == (definition.year_start, definition.year_end)
            else None
        )
        election_list = pdf_members is not None and roster_is_election_list(roster_text)
        library = None
        if pdf_members is None:
            library = read_library_roster(source, definition)
        elif election_list:
            # Cross-check every election result, without treating an election
            # list and the outgoing member pages as proof of current service.
            library = read_library_roster(
                source, definition, pdf_members=pdf_members, members_elect=True
            )
        # The roster and its follow-on backfills commit separately. Owe clearing
        # before the first commit, so a crash midway still clears, and again after
        # the last, so a clear another job drains meanwhile cannot leave later
        # roster commits uncleared.
        _owe_roster_clearing(engine)
        try:
            result: dict[str, Any] = {"session_slug": definition.slug}
            profile_pages: dict[str, str] = {}
            if pdf_members is not None and library is None:
                try:
                    result.update(
                        _save_member_page_roster(
                            engine,
                            source,
                            definition,
                            session_code,
                            pdf_members,
                            today,
                            profile_pages,
                        )
                    )
                except _MemberPagesNotReady:
                    library = read_library_roster(
                        source, definition, pdf_members=pdf_members
                    )
            if library is not None:
                with Session(engine) as db:
                    pipeline = MinnesotaIngestionPipeline(
                        db, sess=source, conditional_bill_text=True
                    )
                    refs = pipeline.seed_reference_data(session_code)
                    previous, target_session = roster_session_transition(
                        db, definition, today=today
                    )
                    # An election list can help with the initial handover only.
                    # Check under the session lock so a concurrent promotion or
                    # a later seated replacement cannot be undone by this run.
                    replay = election_list and previous.id == target_session.id
                    if not replay:
                        stats = ingest_library_roster(pipeline, refs, library)
                        report = pipeline.reconcile_current_members(
                            definition.slug,
                            roster_members=[m.roster_member() for m in library.members],
                        )
                        if report.missing:
                            raise RuntimeError(
                                "The library list does not cover every seat it names; retaining saved roster"
                            )
                        promoted = promote_roster_session(db, previous, target_session)
                        db.commit()
                if replay:
                    result["waiting"] = (
                        "Keeping current members until the seated roster arrives"
                    )
                else:
                    result.update(
                        {
                            "source": "library",
                            "promoted_current_session": promoted,
                            "roster": stats,
                            "members": report.pdf_total,
                            "members_by_chamber": library.counts(),
                            "unlisted_seats": [
                                f"{chamber} {seat}"
                                for chamber, seat in library.unlisted_seats
                            ],
                            "deactivated": len(report.deactivated),
                            "awaiting": "House and Senate member pages for this legislature",
                        }
                    )
            stages = ["bio", "service_end"]
            if library is None:
                stages = ["committees", "service", *stages]
            # A failed reconciliation rolls back the roster. Never hand
            # provisional profiles to the library fallback.
            result.update(
                _run_roster_stages(
                    engine, source, stages, profile_pages if library is None else None
                )
            )
            return result
        finally:
            _owe_roster_clearing(engine)
    finally:
        source.close()


def _save_member_page_roster(
    engine: Any,
    source: Any,
    definition: Any,
    session_code: str,
    members,
    today,
    profile_pages: dict[str, str],
) -> dict[str, Any]:
    from alethical.pipeline.roster_rollover import (
        promote_roster_session,
        roster_session_transition,
    )

    with Session(engine) as db:
        pipeline = MinnesotaIngestionPipeline(
            db, sess=source, conditional_bill_text=True
        )
        pipeline.seed_reference_data(session_code)
        previous, target_session = roster_session_transition(
            db, definition, today=today
        )
        stats = pipeline.ingest_roster(
            session_code=session_code,
            validated_session_transition=True,
            profile_pages=profile_pages,
        )
        report = pipeline.reconcile_current_members(
            definition.slug, roster_members=members
        )
        if report.missing:
            db.rollback()
            raise _MemberPagesNotReady(
                "The HTML roster does not cover every occupied PDF seat"
            )
        promoted = promote_roster_session(db, previous, target_session)
        db.commit()
    return {
        "source": "member pages",
        "promoted_current_session": promoted,
        "roster": stats,
        "members": report.pdf_total,
        "deactivated": len(report.deactivated),
    }


def _run_roster_stages(
    engine: Any, source: Any, stages: list[str], profile_pages: dict[str, str] | None
) -> dict[str, Any]:
    """Run each follow-on step on its own, so 1 failing source stops only itself."""
    from alethical.pipeline.committee_memberships import backfill as committee_backfill
    from alethical.pipeline.legislator_bio_backfill import backfill as bio_backfill
    from alethical.pipeline.legislator_service import backfill as service_backfill
    from alethical.pipeline.legislator_service_end import (
        backfill as service_end_backfill,
    )

    def committees(db):
        return vars(
            committee_backfill(
                db,
                dry_run=False,
                cleanup_orphans=False,
                source_session=source,
                profile_pages=profile_pages,
            )
        )

    def service(db):
        return service_backfill(
            db,
            dry_run=False,
            only_missing=False,
            sess=source,
            profile_pages=profile_pages,
        )

    def bio(db):
        return vars(
            bio_backfill(
                db,
                dry_run=False,
                only_missing=False,
                limit=None,
                legislator=None,
                chamber=None,
                source_session=source,
                profile_pages=profile_pages,
            )
        )

    def service_end(db):
        # The roster says who left; only the official record says when.
        found = service_end_backfill(db, dry_run=False, sess=source)
        found.proposals = []
        return vars(found)

    steps = {
        "committees": committees,
        "service": service,
        "bio": bio,
        "service_end": service_end,
    }
    report: dict[str, Any] = {"stage_errors": {}}
    for name in stages:
        try:
            with Session(engine) as db:
                report[name] = steps[name](db)
        except Exception as exc:  # noqa: BLE001 - report it; later steps still run
            report["stage_errors"][name] = f"{type(exc).__name__}: {exc}"
    return report


def _owe_roster_clearing(engine: Any) -> None:
    with Session(engine) as pending:
        stage_source_clearing(pending, "legislative")
        pending.commit()
