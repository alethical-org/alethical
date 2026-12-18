from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from alethical.api.serializers import current_bill_summary_enrichment
from alethical.db.models import (
    AIEnrichment,
    ArtifactType,
    Bill,
    BillAction,
    BillStats,
    BillSummaryRequest,
    BillSummaryRequestStatus,
    BillVersion,
    BillVersionSection,
    Committee,
    CommitteeMembership,
    EnrichmentType,
    IngestionRun,
    IngestionStatus,
    LegislativeSession,
    Legislator,
    LegislatorServicePeriod,
    LegislatorStats,
    RagChunk,
    RagChunkEmbedding,
    RagSectionDocument,
    SessionType,
    Sponsorship,
    SponsorshipRole,
    VoteEvent,
    VoteRecord,
    VoteValue,
)
from alethical.db.session import get_engine
from alethical.pipeline.minnesota import (
    LEGISLATOR_LOCK_KEY,
    REFERENCE_DATA_LOCK_KEY,
    BillIngestionResult,
    BillRefreshRejected,
    BillTarget,
    MinnesotaIngestionPipeline,
    parse_bill_section,
    parse_bill_text_html,
    parse_bill_xml,
    parse_change_role_segments,
    parse_datetime,
    parse_senate_profile,
    parse_section_blocks,
    select_current_bill_action,
)
from alethical.pipeline.rag_ingest import (
    DEFAULT_RAG_MODEL,
    build_rag_rows_for_bill_keys,
)


SAMPLE_BILL_XML = """<?xml version="1.0"?>
<BILL>
  <SESSION_NUMBER>94</SESSION_NUMBER>
  <SESSION_YEAR>2025</SESSION_YEAR>
  <FILE_TYPE>HF</FILE_TYPE>
  <FILE_NUMBER>9999</FILE_NUMBER>
  <REVISOR_NUMBER>25-9999</REVISOR_NUMBER>
  <DESCRIPTION>Test live ingestion bill</DESCRIPTION>
  <COMPANION_TYPE>SF</COMPANION_TYPE>
  <COMPANION_NUMBER>9998</COMPANION_NUMBER>
  <AUTHORS>
    <house>
      <AUTHOR>
        <LEGISLATOR_KEY>15518</LEGISLATOR_KEY>
        <MEMBER_NAME>Example Author</MEMBER_NAME>
      </AUTHOR>
    </house>
  </AUTHORS>
  <ACTIONS>
    <house>
      <ACTION>
        <ACTION_NUMBER>1</ACTION_NUMBER>
        <ACTION_GROUP>Intro</ACTION_GROUP>
        <ACTION_TEXT>Introduction and first reading</ACTION_TEXT>
        <ACTION_DATE>04/30/2026</ACTION_DATE>
      </ACTION>
    </house>
  </ACTIONS>
  <TEXT_VERSION_LIST>
    <DOCUMENT>
      <HTML_URI>https://example.test/hf9999.html</HTML_URI>
      <DATE_INSERT>04/30/2026</DATE_INSERT>
      <DOCUMENT_NAME>Introduced</DOCUMENT_NAME>
      <DOCUMENT_TYPE>1</DOCUMENT_TYPE>
      <DOCUMENT_ENGROSSMENT>0</DOCUMENT_ENGROSSMENT>
    </DOCUMENT>
  </TEXT_VERSION_LIST>
</BILL>
"""


SAMPLE_BILL_HTML = """
<html>
  <head><title>HF 9999</title></head>
  <body>
    <div class="bill_title">A bill for an act relating to live ingestion tests.</div>
    <div class="bill_section" id="section-1">
      <h2 class="section_number">Section 1.</h2>
      <p>Test section text.</p>
    </div>
  </body>
</html>
"""


# A section as the Revisor actually publishes an amendment: the changed runs are
# wrapped in screen-reader-only marker spans, the subdivision number is an
# <h2 class="subd_no"> and its title a sibling <h3 class="headnote">, and an
# appropriation is a real <table> with a spacer cell holding the dollar sign.
AMENDING_SECTION_HTML = """
<div class="bill_section" id="laws.0.1.0">
  <h2 class="section_number">Sec. 5. </h2>
  <p class="first">Minnesota Statutes 2024, section 62A.011, subdivision 3, is amended
    <br class="d-none d-md-inline-block"/>to read:<br class="d-none d-md-inline-block"/></p>
  <br/>
  <div class="subd" id="laws.0.1.1">
    <h2 class="subd_no">Subd. 3.</h2>
    <h3 class="headnote">Health plan.</h3>
    <p>Coverage for on-site medical clinics<span class="sr-only">deleted text begin </span>
      <span class="del" style="text-decoration: line-through">.</span>
      <span class="sr-only">deleted text end </span>
      <span class="sr-only">new text begin </span>
      <ins style="text-decoration: underline">; or</ins>
      <span class="sr-only">new text end </span></p>
    <table>
      <col style="width:50%"/>
      <tr>
        <td>General Fund</td>
        <td style="text-align: center;">$</td>
        <td style="text-align: right;">652,953,000</td>
      </tr>
    </table>
  </div>
</div>
"""


def test_section_blocks_keep_the_structure_flattening_destroys() -> None:
    blocks = parse_section_blocks(AMENDING_SECTION_HTML)
    kinds = [block["kind"] for block in blocks]
    assert kinds == ["para", "heading", "para", "table"]

    # The subdivision number and its title arrive as one heading, the way the
    # Legislature writes them: "Subd. 3. Health plan." (#741).
    assert blocks[1] == {
        "kind": "heading",
        "number": "Subd. 3.",
        "text": "Health plan.",
    }

    # BOTH marker kinds survive. Before #741 the added pair was deleted at import,
    # so inserted wording read as though it were already law.
    body = str(blocks[2]["text"])
    assert "deleted text begin . deleted text end" in body
    assert "new text begin ; or new text end" in body

    # An appropriation keeps its rows and cells, so a reader can tell which figure
    # belongs to which column (#752).
    assert blocks[3]["rows"] == [
        [
            {"text": "General Fund"},
            {"text": "$", "align": "center"},
            {"text": "652,953,000", "align": "right"},
        ]
    ]

    # The section heading is already stored in its own column, so it is not
    # repeated as a block.
    assert not any("Sec. 5." in str(block.get("text", "")) for block in blocks)


def test_flat_section_text_is_unchanged_by_the_block_parser() -> None:
    """The flat text must stay byte-identical, because two paid caches hash it.

    Every section's search embedding (rag_ingest) and every bill's AI summary
    (ai_enrichment's source_version_hash) key off `raw_text`. If capturing the
    structure changed that string, filling in `body_blocks` would silently re-run
    both corpus-wide paid jobs — which is the whole reason the structure lives in
    a separate column (#741).
    """
    parsed = parse_bill_section(AMENDING_SECTION_HTML, "laws.0.1.0")
    flat = str(parsed["text"])

    assert "new text begin" not in flat
    assert "deleted text begin" in flat
    assert "Subd. 3." not in flat
    assert flat.startswith("Minnesota Statutes 2024, section 62A.011")


def test_change_role_segments_preserve_exact_word_boundaries() -> None:
    touching_html = """
    <p>tax<span class="sr-only">new text begin </span><ins>payer</ins>
    <span class="sr-only">new text end </span> must
    <span class="sr-only">deleted text begin </span><del>not</del>
    <span class="sr-only">deleted text end </span> wait.</p>
    """
    spaced_html = """
    <p>tax <span class="sr-only">new text begin </span><ins>payer</ins>
    <span class="sr-only">new text end </span> must wait.</p>
    """

    touching, _touching_hash, touching_complete = parse_change_role_segments(
        touching_html
    )
    spaced, _spaced_hash, spaced_complete = parse_change_role_segments(spaced_html)

    assert touching_complete is True
    assert spaced_complete is True
    assert "".join(segment["text"] for segment in touching) == "taxpayer must not wait."
    assert "".join(segment["text"] for segment in spaced) == "tax payer must wait."
    assert touching == [
        {"role": "carried_forward", "text": "tax"},
        {"role": "added", "text": "payer"},
        {"role": "carried_forward", "text": " must "},
        {"role": "deleted", "text": "not"},
        {"role": "carried_forward", "text": " wait."},
    ]


def test_bill_parsers_extract_canonical_payloads() -> None:
    canonical = parse_bill_xml(SAMPLE_BILL_XML)
    bill_text = parse_bill_text_html(
        SAMPLE_BILL_HTML, "https://example.test/hf9999.html"
    )

    assert canonical["bill_key"] == "94-2025-HF9999"
    assert canonical["companion_type"] == "SF"
    assert canonical["companion_number"] == "9998"
    assert canonical["authors"]["house"][0]["member_name"] == "Example Author"
    assert (
        canonical["actions"]["house"][0]["action_text"]
        == "Introduction and first reading"
    )
    assert (
        bill_text["bill_title_text"]
        == "A bill for an act relating to live ingestion tests."
    )
    assert bill_text["sections"][0]["text"] == "Test section text."


def _complete_hand_built_bill_text(bill_text: dict) -> dict:
    """Add proof fields that real HTML parsing normally supplies.

    These fixtures bypass ``parse_bill_text_html``. Keep their explicit proof
    visible so tests exercise the same write contract as production responses.
    Partly supplied proof is left alone so incomplete-input tests still fail
    closed.
    """
    payload = dict(bill_text)
    appendix_proof_fields = {
        "appendix_references",
        "appendix_parser_version",
        "appendix_parse_complete",
        "appendix_source_hash",
    }
    if not appendix_proof_fields.intersection(payload):
        parsed_empty = parse_bill_text_html("<html></html>", "")
        for field in appendix_proof_fields | {
            "appendix_present",
            "appendix_no_active_count",
        }:
            payload[field] = parsed_empty[field]

    sections = []
    for original_section in payload.get("sections", []):
        section = dict(original_section)
        change_role_fields = {
            "change_role_segments",
            "change_role_source_hash",
            "change_role_parse_complete",
        }
        if not change_role_fields.intersection(section):
            segments, source_hash, parse_complete = parse_change_role_segments(
                str(section.get("text") or "")
            )
            section.update(
                {
                    "change_role_segments": segments,
                    "change_role_source_hash": source_hash,
                    "change_role_parse_complete": parse_complete,
                }
            )
        sections.append(section)
    payload["sections"] = sections
    return payload


def test_roster_only_member_can_be_ingested(seed_database: None) -> None:
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()

        legislator = pipeline.ingest_member_profile(
            refs,
            {
                "chamber": "house",
                "display_name": "Rep. Example Roster",
                "district": "60B",
                "profile_url": "https://example.test/representatives/60b",
                "image_url": "https://example.test/representatives/60b.jpg",
            },
        )

        service_period = session.scalar(
            select(LegislatorServicePeriod).where(
                LegislatorServicePeriod.legislator_id == legislator.id
            )
        )

        assert (
            session.scalar(
                select(Legislator.full_name).where(Legislator.id == legislator.id)
            )
            == "Example Roster"
        )
        assert service_period is not None
        assert service_period.profile_url == "https://example.test/representatives/60b"
        assert (
            service_period.photo_url == "https://example.test/representatives/60b.jpg"
        )


def test_seed_reference_data_gives_the_special_session_its_own_row(
    seed_database: None,
) -> None:
    """#746: a special session's bills belong to a session of their own, so seeding
    for its discovery code must create a second row and leave the biennium's alone —
    including which one is flagged current, since the API resolves "current" with a
    single-row read."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        biennium = pipeline.seed_reference_data()["session"]
        special = pipeline.seed_reference_data("1942025")["session"]

        assert special.id != biennium.id
        assert special.slug == "94-2025-special-1"
        assert special.session_type is SessionType.special
        assert special.is_current is False
        assert biennium.is_current is True
        assert special.start_date == datetime(2025, 6, 9, tzinfo=UTC)

        # Idempotent: seeding again returns the same row, never a duplicate.
        assert pipeline.seed_reference_data("1942025")["session"].id == special.id
        assert (
            len(
                session.scalars(
                    select(LegislativeSession).where(
                        LegislativeSession.slug == "94-2025-special-1"
                    )
                ).all()
            )
            == 1
        )


def test_seed_reference_data_repairs_missing_dates_on_an_existing_session(
    seed_database: None,
) -> None:
    """A normal refresh restores the official date range instead of returning early."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        legislative_session = pipeline.seed_reference_data()["session"]
        expected_start = legislative_session.start_date
        expected_end = legislative_session.end_date
        assert expected_start is not None
        assert expected_end is not None

        legislative_session.start_date = None
        legislative_session.end_date = None
        session.flush()

        repaired = pipeline.seed_reference_data()["session"]

        assert repaired.start_date == expected_start
        assert repaired.end_date == expected_end


def test_refresh_legislator_stats_scopes_to_given_ids(seed_database: None) -> None:
    """#257: refresh_legislator_stats(refs, legislator_ids=...) recomputes only the
    given legislators, so concurrent bill-sync chunk workers don't all rewrite every
    legislator_stats row and deadlock to a statement timeout. Passing None keeps the
    whole-jurisdiction behavior the roster sync relies on."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        session_id = refs["session"].id
        touched = pipeline.upsert_legislator(refs, "Rep. Touched", external_key="t-1")
        untouched = pipeline.upsert_legislator(
            refs, "Rep. Untouched", external_key="u-1"
        )
        session.flush()

        def stats_for(legislator_id: uuid.UUID) -> LegislatorStats | None:
            return session.scalar(
                select(LegislatorStats).where(
                    LegislatorStats.legislator_id == legislator_id,
                    LegislatorStats.session_id == session_id,
                )
            )

        # Scoped: only the named legislator's stats are (re)computed.
        pipeline.refresh_legislator_stats(refs, legislator_ids={touched.id})
        assert stats_for(touched.id) is not None
        assert stats_for(untouched.id) is None

        # None → whole jurisdiction (roster path), so the other one now gets stats too.
        pipeline.refresh_legislator_stats(refs)
        assert stats_for(untouched.id) is not None


def _make_bill(pipeline, refs, *, file_number, key) -> Bill:
    bill = Bill(
        session_id=refs["session"].id,
        chamber_id=refs["chambers"]["house"].id,
        bill_key=key,
        file_type="HF",
        file_number=file_number,
        title=f"Merge test bill {file_number}",
    )
    pipeline.db.add(bill)
    pipeline.db.flush()
    return bill


def test_ingestion_refresh_keeps_held_vote_counts_in_their_own_session(
    seed_database: None,
) -> None:
    with Session(get_engine()) as db:
        pipeline = MinnesotaIngestionPipeline(db)
        regular = pipeline.seed_reference_data("0942025")
        special = pipeline.seed_reference_data("1942025")
        member = pipeline.upsert_legislator(
            regular, "Alex Vote Count", external_key="vote-stats-a"
        )
        other = pipeline.upsert_legislator(
            regular, "Blake Vote Count", external_key="vote-stats-b"
        )
        regular_bill = _make_bill(
            pipeline, regular, file_number=7121, key="94-2025-HF7121"
        )
        special_bill = _make_bill(
            pipeline, special, file_number=7122, key="94-2025s1-HF7122"
        )
        for bill, value in (
            (regular_bill, VoteValue.yes),
            (regular_bill, VoteValue.abstain),
            (special_bill, VoteValue.no),
        ):
            event = VoteEvent(bill_id=bill.id, chamber_id=bill.chamber_id)
            db.add(event)
            db.flush()
            db.add(
                VoteRecord(
                    vote_event_id=event.id, legislator_id=member.id, vote_value=value
                )
            )
        regular_stats = LegislatorStats(
            legislator_id=member.id,
            session_id=regular["session"].id,
            vote_record_count=0,
        )
        backlog = LegislatorStats(
            legislator_id=other.id,
            session_id=regular["session"].id,
            vote_record_count=8,
        )
        db.add_all([regular_stats, backlog])

        pipeline.refresh_legislator_stats(special, legislator_ids={member.id})
        special_stats = db.scalar(
            select(LegislatorStats).where(
                LegislatorStats.legislator_id == member.id,
                LegislatorStats.session_id == special["session"].id,
            )
        )
        assert special_stats.vote_record_count == 1

        pipeline.refresh_legislator_stats(regular, legislator_ids={member.id})
        assert regular_stats.vote_record_count == 2
        assert backlog.vote_record_count == 8
        assert special_stats.vote_record_count == 1

        pipeline.refresh_legislator_stats(regular)
        assert regular_stats.vote_record_count == 2
        assert backlog.vote_record_count == 0
        assert special_stats.vote_record_count == 1


def test_bill_refresh_counts_a_saved_event_even_if_votes_were_already_loaded(
    seed_database: None,
) -> None:
    with Session(get_engine()) as db:
        pipeline = MinnesotaIngestionPipeline(db)
        refs = pipeline.seed_reference_data("0942025")
        bill = _make_bill(pipeline, refs, file_number=7123, key="94-2025-HF7123")
        assert bill.vote_events == []
        db.add(VoteEvent(bill_id=bill.id, chamber_id=bill.chamber_id))
        db.flush()
        assert bill.vote_events == []

        pipeline.upsert_bill_stats(bill, {})
        stats = db.scalar(select(BillStats).where(BillStats.bill_id == bill.id))
        assert stats.vote_event_count == 1


def test_vote_count_repair_audits_before_and_after_and_is_idempotent(
    seed_database: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alethical.db.models import SourceRefreshState
    from scripts import repair_vote_counts

    repair = repair_vote_counts.repair

    with Session(get_engine()) as db:
        pipeline = MinnesotaIngestionPipeline(db)
        current = pipeline.seed_reference_data("0952027")
        prior = pipeline.seed_reference_data("0942025")
        current_session = current["session"]
        existing = pipeline.upsert_legislator(
            current, "Casey Repair", external_key="vote-repair-a"
        )
        missing = pipeline.upsert_legislator(
            current, "Drew Repair", external_key="vote-repair-b"
        )
        bill = _make_bill(pipeline, current, file_number=7124, key="95-2027-HF7124")
        uncounted = _make_bill(
            pipeline, current, file_number=7125, key="95-2027-HF7125"
        )
        event = VoteEvent(bill_id=bill.id, chamber_id=bill.chamber_id)
        db.add_all(
            [event, VoteEvent(bill_id=uncounted.id, chamber_id=uncounted.chamber_id)]
        )
        db.flush()
        expected_member = LegislatorStats(
            legislator_id=existing.id,
            session_id=current_session.id,
            vote_record_count=8,
            committee_count=3,
        )
        other_session = LegislatorStats(
            legislator_id=existing.id,
            session_id=prior["session"].id,
            vote_record_count=9,
        )
        bill_stats = BillStats(bill_id=bill.id, vote_event_count=0, action_count=12)
        db.add_all(
            [
                expected_member,
                other_session,
                bill_stats,
                VoteRecord(
                    vote_event_id=event.id,
                    legislator_id=existing.id,
                    vote_value=VoteValue.yes,
                ),
                VoteRecord(
                    vote_event_id=event.id,
                    legislator_id=missing.id,
                    vote_value=VoteValue.no,
                ),
                Sponsorship(
                    bill_id=bill.id,
                    legislator_id=missing.id,
                    role=SponsorshipRole.chief_author,
                ),
            ]
        )
        db.flush()

        preview = repair(db, current_session)
        assert preview["write"] is False
        member_changes = {
            row["legislator_id"]: (row["before"], row["after"])
            for row in preview["member_counts"]
        }
        assert member_changes == {str(existing.id): (8, 1), str(missing.id): (None, 1)}
        assert preview["bill_counts"] == [
            {"bill_key": bill.bill_key, "before": 0, "after": 1}
        ]
        assert preview["bills_without_stats"] == [
            {"bill_key": uncounted.bill_key, "held": 1}
        ]
        assert expected_member.vote_record_count == 8
        assert bill_stats.vote_event_count == 0

        # A conflict in the second write rolls back the first counter update.
        update_counts = repair_vote_counts._update_counts

        def change_after_read(db, model, count, rows):
            if model is BillStats:
                bill_stats.vote_event_count = 99
                db.flush()
            return update_counts(db, model, count, rows)

        with monkeypatch.context() as fault:
            fault.setattr(repair_vote_counts, "_update_counts", change_after_read)
            with pytest.raises(RuntimeError, match="Stats changed during repair"):
                repair(db, current_session, write=True)
        db.refresh(expected_member)
        db.refresh(bill_stats)
        assert expected_member.vote_record_count == 8
        assert bill_stats.vote_event_count == 0

        result = repair(db, current_session, write=True)
        assert result == {**preview, "write": True}
        db.refresh(expected_member)
        db.refresh(bill_stats)
        assert (expected_member.vote_record_count, expected_member.committee_count) == (
            1,
            3,
        )
        assert (bill_stats.vote_event_count, bill_stats.action_count) == (1, 12)
        assert other_session.vote_record_count == 9
        new_stats = db.scalar(
            select(LegislatorStats).where(
                LegislatorStats.legislator_id == missing.id,
                LegislatorStats.session_id == current_session.id,
            )
        )
        assert (new_stats.vote_record_count, new_stats.chief_bill_count) == (1, 1)

        def clearing_token():
            return db.scalar(
                select(SourceRefreshState.progress).where(
                    SourceRefreshState.name == "clearing:legislative"
                )
            )

        marker = clearing_token()
        assert marker and marker["token"]
        rerun = repair(db, current_session, write=True)
        assert marker == clearing_token()
        assert rerun["member_counts"] == rerun["bill_counts"] == []
        assert rerun["bills_without_stats"] == preview["bills_without_stats"]


def test_replace_sponsorships_attaches_to_existing_roster(seed_database: None) -> None:
    """#302: when the roster row already exists, replace_sponsorships attaches the
    sponsorship to it (matched by the member id in its profile URL) instead of
    spawning a parallel numeric-keyed bill-author row."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        roster = pipeline.ingest_member_profile(
            refs,
            {
                "chamber": "house",
                "display_name": "Rep. Canonical One",
                "district": "45B",
                "profile_url": "https://www.house.mn.gov/members/profile/778899",
            },
        )
        session.flush()
        bill = _make_bill(pipeline, refs, file_number=7001, key="94-2025-HF7001")

        pipeline.replace_sponsorships(
            refs,
            bill,
            {
                "authors": {
                    "house": [{"legislator_key": "778899", "member_name": "One, C."}]
                }
            },
        )
        session.flush()

        # No parallel numeric-keyed author row was created.
        assert (
            session.scalar(
                select(Legislator).where(
                    Legislator.jurisdiction_id == refs["jurisdiction"].id,
                    Legislator.external_key == "778899",
                )
            )
            is None
        )
        # The sponsorship is on the roster row, and its name was not overwritten
        # by the bill's abbreviated MEMBER_NAME.
        sponsorships = session.scalars(
            select(Sponsorship).where(Sponsorship.bill_id == bill.id)
        ).all()
        assert len(sponsorships) == 1
        assert sponsorships[0].legislator_id == roster.id
        assert (
            session.scalar(
                select(Legislator.full_name).where(Legislator.id == roster.id)
            )
            == "Canonical One"
        )
        assert (
            session.scalar(
                select(Legislator.sort_name).where(Legislator.id == roster.id)
            )
            == "One, C."
        )


def test_parse_senate_profile_removes_title_from_member_name() -> None:
    profile = parse_senate_profile(
        """
        <h1 class='mb-0'>Senator Amanda H. Hemmingsen-Jaeger (47, DFL)</h1>
        """,
        "https://www.senate.mn/members/member_bio.html?mem_id=1278",
    )

    assert profile["name"] == "Amanda H. Hemmingsen-Jaeger"


def test_upsert_service_period_preserves_prior_chamber_in_same_session(
    seed_database: None,
) -> None:
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        house = refs["chambers"]["house"]
        senate = refs["chambers"]["senate"]
        house_legislator = pipeline.ingest_member_profile(
            refs,
            {
                "chamber": "house",
                "display_name": "Amanda H. Hemmingsen-Jaeger",
                "district": "47A",
                "profile_url": "https://www.house.mn.gov/members/profile/15620",
            },
        )
        senate_legislator = pipeline.ingest_member_profile(
            refs,
            {
                "chamber": "senate",
                "display_name": "Senator Amanda H. Hemmingsen-Jaeger",
                "district": "47",
                "profile_url": (
                    "http://www.senate.leg.state.mn.us/members/"
                    "member_bio.php?leg_id=15620"
                ),
            },
        )
        session.flush()

        assert senate_legislator.id == house_legislator.id

        periods = session.scalars(
            select(LegislatorServicePeriod)
            .where(LegislatorServicePeriod.legislator_id == house_legislator.id)
            .order_by(LegislatorServicePeriod.period_sequence)
        ).all()
        assert [(row.chamber_id, row.is_current) for row in periods] == [
            (house.id, False),
            (senate.id, True),
        ]
        assert [row.period_sequence for row in periods] == [1, 2]


def test_ingest_member_profile_folds_in_prior_bill_author_placeholder(
    seed_database: None,
) -> None:
    """#302: a bill ingested before its roster row creates a bare-numeric
    placeholder; ingesting the roster row later folds that placeholder in
    (sponsorships repointed, placeholder deleted) so there is one row per member."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        bill = _make_bill(pipeline, refs, file_number=7002, key="94-2025-HF7002")

        # Bill first: creates the bare-numeric placeholder.
        pipeline.replace_sponsorships(
            refs,
            bill,
            {
                "authors": {
                    "house": [{"legislator_key": "334455", "member_name": "Two, D."}]
                }
            },
        )
        session.flush()
        placeholder = session.scalar(
            select(Legislator).where(
                Legislator.jurisdiction_id == refs["jurisdiction"].id,
                Legislator.external_key == "334455",
            )
        )
        assert placeholder is not None
        placeholder_id = placeholder.id

        # Roster second: folds the placeholder in.
        roster = pipeline.ingest_member_profile(
            refs,
            {
                "chamber": "house",
                "display_name": "Rep. Canonical Two",
                "district": "46A",
                "profile_url": "https://www.house.mn.gov/members/profile/334455",
            },
        )
        session.flush()

        assert session.get(Legislator, placeholder_id) is None
        sponsorships = session.scalars(
            select(Sponsorship).where(Sponsorship.bill_id == bill.id)
        ).all()
        assert len(sponsorships) == 1
        assert sponsorships[0].legislator_id == roster.id


def test_merge_duplicate_legislators_backfill(seed_database: None) -> None:
    """#302 backfill: merge_duplicate_legislators folds a legacy bill-author row
    (numeric key, "*-unknown" district) into its roster row, repointing
    sponsorships. dry_run reports without writing; author rows with no roster
    match are reported as orphans and left untouched."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        chamber = refs["chambers"]["house"]
        bill = _make_bill(pipeline, refs, file_number=7003, key="94-2025-HF7003")

        real_district = pipeline.upsert_district(refs, chamber, "47C")
        unknown_district = pipeline.upsert_district(refs, chamber, "H7003-unknown")
        roster = pipeline.upsert_legislator(
            refs,
            "Rep. Canonical Three",
            external_key="https://www.house.mn.gov/members/profile/556677",
        )
        author = pipeline.upsert_legislator(refs, "Three, E.", external_key="556677")
        session.flush()
        session.add_all(
            [
                LegislatorServicePeriod(
                    legislator_id=roster.id,
                    session_id=refs["session"].id,
                    chamber_id=chamber.id,
                    district_id=real_district.id,
                    party="DFL",
                    is_current=True,
                ),
                LegislatorServicePeriod(
                    legislator_id=author.id,
                    session_id=refs["session"].id,
                    chamber_id=chamber.id,
                    district_id=unknown_district.id,
                    is_current=True,
                ),
                Sponsorship(
                    bill_id=bill.id,
                    legislator_id=author.id,
                    role=SponsorshipRole.chief_author,
                    source_order=1,
                    source_chamber="house",
                ),
            ]
        )
        session.flush()
        author_id = author.id
        roster_id = roster.id

        # Dry run: reports the pair, writes nothing.
        report = pipeline.merge_duplicate_legislators(dry_run=True)
        assert report.dry_run is True
        assert report.merged_pairs >= 1
        assert session.get(Legislator, author_id) is not None

        # Apply: the author row is gone and its sponsorship is on the roster row.
        report = pipeline.merge_duplicate_legislators(dry_run=False)
        assert report.dry_run is False
        assert report.merged_pairs >= 1
        assert session.get(Legislator, author_id) is None
        sponsorships = session.scalars(
            select(Sponsorship).where(Sponsorship.bill_id == bill.id)
        ).all()
        assert len(sponsorships) == 1
        assert sponsorships[0].legislator_id == roster_id
        # refresh_legislator_stats ran for the roster row → correct direct count.
        stats = session.scalar(
            select(LegislatorStats).where(
                LegislatorStats.legislator_id == roster_id,
                LegislatorStats.session_id == refs["session"].id,
            )
        )
        assert stats is not None and stats.total_bill_count == 1


def test_reference_upserts_skip_advisory_lock_when_rows_exist(
    seed_database: None, monkeypatch
) -> None:
    """Double-checked locking: seed_reference_data / upsert_legislator take the
    advisory lock only when they actually insert. On a refresh (rows already
    present) they skip it, so concurrent chunks don't serialize on it.
    Regression guard for the ~7h→~1h refresh speedup."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        session.commit()

        lock_calls: list[int] = []
        monkeypatch.setattr(
            pipeline, "advisory_xact_lock", lambda key: lock_calls.append(key)
        )

        # Reference data already present -> no reference lock.
        pipeline.seed_reference_data()
        assert REFERENCE_DATA_LOCK_KEY not in lock_calls

        # New legislator -> insert path takes the legislator lock. Unique key +
        # no commit (rollback at end) keeps the test idempotent across runs.
        new_key = f"tm-{uuid.uuid4().hex[:12]}"
        lock_calls.clear()
        pipeline.upsert_legislator(refs, "Test Member A", external_key=new_key)
        assert LEGISLATOR_LOCK_KEY in lock_calls

        # Same legislator again (now present in-session) -> no lock.
        lock_calls.clear()
        again = pipeline.upsert_legislator(refs, "Test Member A", external_key=new_key)
        assert lock_calls == []
        assert again.external_key == new_key

        session.rollback()


def test_reingest_with_new_version_code_keeps_one_current(seed_database: None) -> None:
    """#285/#531 regression: a refresh that introduces a real engrossment code,
    when the prior ingest stored only the "current" fallback, must leave exactly
    one is_current version per bill (not double the flag). Per #531 the text-empty
    "current" placeholder is now dropped once real versions exist, so it no longer
    lingers as a phantom row on the Versions tab — the guard is scoped strictly to
    version_code="current" (the synthetic empty-fetch fallback), so real superseded
    versions are still retained and demoted."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        run = pipeline.start_run("bill", "94-2025-HF8888")
        artifact = pipeline.record_artifact(
            run,
            ArtifactType.html,
            "https://example.test/hf8888.html",
            "<html></html>",
        )

        bill = Bill(
            session_id=refs["session"].id,
            chamber_id=refs["chambers"]["house"].id,
            bill_key="94-2025-HF8888",
            file_type="HF",
            file_number=8888,
            title="Dup-current regression bill",
        )
        session.add(bill)
        session.flush()

        bill_text: dict = _complete_hand_built_bill_text(
            {"sections": [], "articles": []}
        )

        # First ingest: empty text_versions -> the "current" fallback code.
        pipeline.upsert_versions_and_sections(
            bill, {"text_versions": []}, bill_text, artifact
        )
        # Second ingest (refresh): a real engrossment code "0".
        pipeline.upsert_versions_and_sections(
            bill,
            {
                "text_versions": [
                    {"document_engrossment": "0", "document_name": "Introduced"}
                ]
            },
            bill_text,
            artifact,
        )
        session.flush()

        current = session.scalars(
            select(BillVersion).where(
                BillVersion.bill_id == bill.id,
                BillVersion.is_current.is_(True),
            )
        ).all()
        assert len(current) == 1
        assert current[0].version_code == "0"

        all_codes = {
            v.version_code
            for v in session.scalars(
                select(BillVersion).where(BillVersion.bill_id == bill.id)
            ).all()
        }
        # #531: the text-empty "current" placeholder is dropped once the real
        # engrossment ("0") arrives — no phantom row survives.
        assert all_codes == {"0"}


def test_current_placeholder_guard_is_scoped(seed_database: None) -> None:
    """#531: the drop-stale-"current" guard must be narrow. A re-ingest that is
    still text-empty keeps the single "current" fallback (a bill genuinely lacking
    published text still shows its one placeholder), and a real superseded version
    code is never dropped — only version_code="current" is."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        run = pipeline.start_run("bill", "94-2025-HF7777")
        artifact = pipeline.record_artifact(
            run,
            ArtifactType.html,
            "https://example.test/hf7777.html",
            "<html></html>",
        )
        bill = Bill(
            session_id=refs["session"].id,
            chamber_id=refs["chambers"]["house"].id,
            bill_key="94-2025-HF7777",
            file_type="HF",
            file_number=7777,
            title="Scoped-guard regression bill",
        )
        session.add(bill)
        session.flush()
        bill_text: dict = _complete_hand_built_bill_text(
            {"sections": [], "articles": []}
        )

        # Two empty ingests in a row: the "current" fallback must persist (the bill
        # still has no published text), not get dropped by the guard.
        pipeline.upsert_versions_and_sections(
            bill, {"text_versions": []}, bill_text, artifact
        )
        pipeline.upsert_versions_and_sections(
            bill, {"text_versions": []}, bill_text, artifact
        )
        session.flush()
        codes = {
            v.version_code
            for v in session.scalars(
                select(BillVersion).where(BillVersion.bill_id == bill.id)
            ).all()
        }
        assert codes == {"current"}

        # Now real text arrives across two engrossments, then a refresh drops the
        # first: the superseded real "0" is retained (guard is scoped to "current"
        # only), and the "current" placeholder is gone.
        pipeline.upsert_versions_and_sections(
            bill,
            {
                "text_versions": [
                    {"document_engrossment": "0", "document_name": "Introduced"},
                    {"document_engrossment": "1", "document_name": "1st engrossment"},
                ]
            },
            bill_text,
            artifact,
        )
        session.flush()
        codes = {
            v.version_code
            for v in session.scalars(
                select(BillVersion).where(BillVersion.bill_id == bill.id)
            ).all()
        }
        assert codes == {"0", "1"}


def test_current_placeholder_holding_a_summary_is_kept_not_deleted(
    seed_database: None,
) -> None:
    """A refresh must not fail a bill forever on an old "current" row.

    29 bills in production stored their bill summary against the legacy "current"
    row, whose foreign key does not cascade. Deleting the row failed the whole bill
    refresh on every turn, so the full bill sweep could never finish. The row is
    now kept, demoted, and the bill still refreshes and keeps its summary."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        run = pipeline.start_run("bill", "94-2025-HF6666")
        artifact = pipeline.record_artifact(
            run, ArtifactType.html, "https://example.test/hf6666.html", "<html></html>"
        )
        bill = Bill(
            session_id=refs["session"].id,
            chamber_id=refs["chambers"]["house"].id,
            bill_key="94-2025-HF6666",
            file_type="HF",
            file_number=6666,
            title="Summary on the legacy row",
        )
        session.add(bill)
        session.flush()
        bill_text: dict = _complete_hand_built_bill_text(
            {"sections": [], "articles": []}
        )
        pipeline.upsert_versions_and_sections(
            bill, {"text_versions": []}, bill_text, artifact
        )
        legacy = session.scalar(
            select(BillVersion).where(
                BillVersion.bill_id == bill.id, BillVersion.version_code == "current"
            )
        )
        summary = AIEnrichment(
            bill_id=bill.id,
            bill_version_id=legacy.id,
            enrichment_type=EnrichmentType.bill_summary,
            model_name="test-model",
            content_json={"summary": "Changes a test rule."},
            is_current=True,
        )
        session.add(summary)
        session.flush()

        pipeline.upsert_versions_and_sections(
            bill,
            {
                "text_versions": [
                    {"document_engrossment": "0", "document_name": "Intro"}
                ]
            },
            bill_text,
            artifact,
        )
        session.flush()

        versions = {
            v.version_code: v.is_current
            for v in session.scalars(
                select(BillVersion).where(BillVersion.bill_id == bill.id)
            ).all()
        }
        assert versions == {"current": False, "0": True}
        session.refresh(summary)
        assert summary.is_current and summary.bill_version_id == legacy.id
        session.rollback()


# A bill's text versions in the real MN shape, taken verbatim from HF 2438's live
# status XML (#467). It exhibits BOTH collision shapes at once:
#   - shape 1: the official 1st engrossment and the unofficial 1st engrossment
#     both carry DOCUMENT_ENGROSSMENT="1" (they differ only by DOCUMENT_TYPE,
#     "official" vs "ue").
#   - shape 2: the conference committee report has NO engrossment letter, so it
#     arrives as DOCUMENT_ENGROSSMENT="0" — the same "0" the introduced official
#     version uses.
# Keying the version on the engrossment alone collapses each pair onto one row,
# silently dropping the official 1st engrossment and the introduced text.
ENGROSSMENT_COLLISION_VERSIONS = [
    {
        "document_type": "official",
        "document_engrossment": "0",
        "document_name": "2025.0-HF2438-0",
        "date_insert": "2025-03-17 09:00:39",
    },
    {
        "document_type": "official",
        "document_engrossment": "1",
        "document_name": "2025.0-HF2438-1",
        "date_insert": "2025-04-21 12:41:57",
    },
    {
        "document_type": "official",
        "document_engrossment": "2",
        "document_name": "2025.0-HF2438-2",
        "date_insert": "2025-04-24 09:28:48",
    },
    {
        "document_type": "official",
        "document_engrossment": "3",
        "document_name": "2025.0-HF2438-3",
        "date_insert": "2025-04-28 18:25:39",
    },
    {
        "document_type": "ue",
        "document_engrossment": "1",
        "document_name": "2025.0-ueh2438-1",
        "date_insert": "2025-05-01 19:21:17",
    },
    {
        "document_type": "ccr",
        "document_engrossment": "0",
        "document_name": "2026.0-ccrhf2438",
        "date_insert": "2026-05-17 21:01:39",
    },
    {
        "document_type": "official",
        "document_engrossment": "4",
        "document_name": "2025.0-HF2438-4",
        "date_insert": "2026-05-18 17:02:17",
    },
]


def test_official_unofficial_and_ccr_versions_never_collide(
    seed_database: None,
) -> None:
    """#467 regression, both collision shapes. MN reuses DOCUMENT_ENGROSSMENT
    across document tracks: the official and unofficial 1st engrossments both
    arrive as "1" (shape 1), and a conference committee report with no engrossment
    letter arrives as "0" — the same "0" the introduced official version uses
    (shape 2). Keying the version on the engrossment alone collided both pairs, so
    the official 1st engrossment (overwritten by the unofficial) and the introduced
    text (overwritten by the CCR) were silently dropped. Every non-official track
    must land as its own row with a distinct, URL-safe version_code, and a CCR must
    never land on a bare engrossment number."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        run = pipeline.start_run("bill", "94-2025-HF2438")
        artifact = pipeline.record_artifact(
            run,
            ArtifactType.html,
            "https://example.test/hf2438.html",
            "<html></html>",
        )
        bill = Bill(
            session_id=refs["session"].id,
            chamber_id=refs["chambers"]["house"].id,
            bill_key="94-2025-HF2438",
            file_type="HF",
            file_number=2438,
            title="Engrossment collision regression bill",
        )
        session.add(bill)
        session.flush()

        pipeline.upsert_versions_and_sections(
            bill,
            {"text_versions": ENGROSSMENT_COLLISION_VERSIONS},
            _complete_hand_built_bill_text({"sections": [], "articles": []}),
            artifact,
        )
        session.flush()

        versions = {
            v.version_code: v
            for v in session.scalars(
                select(BillVersion).where(BillVersion.bill_id == bill.id)
            ).all()
        }
        # Official 0-4 stay bare (stable URLs); the unofficial 1st engrossment is
        # namespaced to "ue-1"; the CCR is namespaced to "ccr-0" (never bare "0").
        # All seven source versions coexist — nothing overwrites anything.
        assert set(versions) == {"0", "1", "2", "3", "4", "ue-1", "ccr-0"}
        # version_code stays URL-safe for the frontend id + the
        # /bills/{bill_id}/versions/{version_code} route.
        for code in versions:
            assert code == code.lower()
            assert " " not in code and "/" not in code
        # Shape 1: the official 1st engrossment (04/21/2025) is no longer
        # overwritten by the unofficial one (05/01/2025); each keeps its own date.
        assert versions["1"].document_date == datetime(
            2025, 4, 21, 12, 41, 57, tzinfo=UTC
        )
        assert versions["ue-1"].document_date == datetime(
            2025, 5, 1, 19, 21, 17, tzinfo=UTC
        )
        # Shape 2: the introduced text (03/17/2025) is no longer overwritten by the
        # conference report (05/17/2026); each keeps its own row and date.
        assert versions["0"].document_date == datetime(
            2025, 3, 17, 9, 0, 39, tzinfo=UTC
        )
        assert versions["ccr-0"].document_date == datetime(
            2026, 5, 17, 21, 1, 39, tzinfo=UTC
        )


def test_parse_datetime_handles_source_datetime_format() -> None:
    """#328 regression: the MN source emits dates as "YYYY-MM-DD HH:MM:SS", not
    the date-only forms the parser originally handled. Every such value used to
    parse to None, leaving the whole corpus without action/version dates."""
    assert parse_datetime("2025-04-30 00:00:00") == datetime(2025, 4, 30, tzinfo=UTC)
    assert parse_datetime("2025-02-21 08:44:29") == datetime(
        2025, 2, 21, 8, 44, 29, tzinfo=UTC
    )
    # ISO 'T' separator and the pre-existing date-only forms still parse.
    assert parse_datetime("2025-04-30T00:00:00") == datetime(2025, 4, 30, tzinfo=UTC)
    assert parse_datetime("04/30/2025") == datetime(2025, 4, 30, tzinfo=UTC)
    # Empty / unparseable values stay None.
    assert parse_datetime("") is None
    assert parse_datetime("not a date") is None


def test_current_status_carries_an_undated_tail_inside_its_chamber() -> None:
    selected = select_current_bill_action(
        {
            "house": [
                {
                    "action_number": "25",
                    "action_text": "Author added",
                    "action_date": "2026-05-12 00:00:00",
                },
                {
                    "action_number": "26",
                    "action_text": "Laid on table",
                    "action_date": "",
                },
            ],
            "senate": [
                {
                    "action_number": "7",
                    "action_text": "Referred to",
                    "action_date": "2026-05-11 00:00:00",
                }
            ],
        }
    )

    assert selected is not None
    assert selected["action_text"] == "Laid on table"


def test_current_status_keeps_a_terminal_milestone() -> None:
    selected = select_current_bill_action(
        {
            "house": [
                {
                    "action_number": "33",
                    "action_text": "Governor approval",
                    "action_date": "2026-05-16 00:00:00",
                },
                {
                    "action_number": "34",
                    "action_text": "Chapter number",
                    "action_date": "",
                },
            ],
            "senate": [
                {
                    "action_number": "12",
                    "action_text": "Returned to the House",
                    "action_date": "2026-05-17 00:00:00",
                }
            ],
        }
    )

    assert selected is not None
    assert selected["action_text"] == "Chapter number"


def test_current_status_uses_source_block_order_for_same_day_ties() -> None:
    selected = select_current_bill_action(
        {
            "house": [
                {
                    "action_number": "13",
                    "action_text": "Author added",
                    "action_date": "2025-04-02 00:00:00",
                }
            ],
            "senate": [
                {
                    "action_number": "5",
                    "action_text": "Second reading",
                    "action_date": "2025-04-02 00:00:00",
                },
                {
                    "action_number": "6",
                    "action_text": "Rule 47, returned to",
                    "action_date": "",
                },
            ],
        }
    )

    assert selected is not None
    assert selected["action_text"] == "Rule 47, returned to"


def test_current_status_never_moves_backward_inside_a_chamber() -> None:
    selected = select_current_bill_action(
        {
            "house": [
                {
                    "action_number": "13",
                    "action_text": "Earlier source action",
                    "action_date": "2026-02-27 00:00:00",
                },
                {
                    "action_number": "14",
                    "action_text": "Motion for reconsideration",
                    "action_date": "2025-02-27 00:00:00",
                },
            ],
            "senate": [
                {
                    "action_number": "8",
                    "action_text": "Senate action",
                    "action_date": "2025-12-01 00:00:00",
                }
            ],
        }
    )

    assert selected is not None
    assert selected["action_text"] == "Motion for reconsideration"


# A bill whose actions use the real source datetime format, including a
# higher-numbered *undated* trailing action ("Laid on table") — the production
# shape that left latest_action_at null even where dated actions existed (#328).
DATED_BILL_XML = """<?xml version="1.0"?>
<BILL>
  <SESSION_NUMBER>94</SESSION_NUMBER>
  <SESSION_YEAR>2025</SESSION_YEAR>
  <FILE_TYPE>HF</FILE_TYPE>
  <FILE_NUMBER>7777</FILE_NUMBER>
  <REVISOR_NUMBER>25-7777</REVISOR_NUMBER>
  <DESCRIPTION>Test dated ingestion bill</DESCRIPTION>
  <ACTIONS>
    <house>
      <ACTION>
        <ACTION_NUMBER>1</ACTION_NUMBER>
        <ACTION_TEXT>Introduction and first reading</ACTION_TEXT>
        <ACTION_DATE>2025-01-10 00:00:00</ACTION_DATE>
      </ACTION>
      <ACTION>
        <ACTION_NUMBER>2</ACTION_NUMBER>
        <ACTION_TEXT>Referred to committee</ACTION_TEXT>
        <ACTION_DATE>2025-02-15 00:00:00</ACTION_DATE>
      </ACTION>
      <ACTION>
        <ACTION_NUMBER>3</ACTION_NUMBER>
        <ACTION_TEXT>Bill was passed</ACTION_TEXT>
        <ACTION_DATE>2025-03-20 00:00:00</ACTION_DATE>
      </ACTION>
      <ACTION>
        <ACTION_NUMBER>4</ACTION_NUMBER>
        <ACTION_TEXT>Laid on table</ACTION_TEXT>
        <ACTION_DATE></ACTION_DATE>
      </ACTION>
    </house>
  </ACTIONS>
  <TEXT_VERSION_LIST>
    <DOCUMENT>
      <HTML_URI>https://example.test/hf7777.html</HTML_URI>
      <DATE_INSERT>2025-01-10 08:44:29</DATE_INSERT>
      <DOCUMENT_NAME>Introduced</DOCUMENT_NAME>
      <DOCUMENT_TYPE>1</DOCUMENT_TYPE>
      <DOCUMENT_ENGROSSMENT>0</DOCUMENT_ENGROSSMENT>
    </DOCUMENT>
  </TEXT_VERSION_LIST>
</BILL>
"""


# A faithful slice of HF 4138's source history. House and Senate each start
# ACTION_NUMBER at 1, so House #25 is not later than Senate #7. Their dates are
# what establish that the Senate action happened last (#1322).
CROSS_CHAMBER_STATUS_XML = """<?xml version="1.0"?>
<BILL>
  <SESSION_NUMBER>94</SESSION_NUMBER>
  <SESSION_YEAR>2026</SESSION_YEAR>
  <FILE_TYPE>HF</FILE_TYPE>
  <FILE_NUMBER>7778</FILE_NUMBER>
  <REVISOR_NUMBER>26-7778</REVISOR_NUMBER>
  <DESCRIPTION>Test cross-chamber status bill</DESCRIPTION>
  <ACTIONS>
    <house>
      <ACTION>
        <ACTION_NUMBER>25</ACTION_NUMBER>
        <ACTION_TEXT>Author added</ACTION_TEXT>
        <ACTION_DATE>2026-05-12 00:00:00</ACTION_DATE>
      </ACTION>
    </house>
    <senate>
      <ACTION>
        <ACTION_NUMBER>7</ACTION_NUMBER>
        <ACTION_TEXT>Third reading Passed as amended</ACTION_TEXT>
        <ACTION_DATE>2026-05-15 00:00:00</ACTION_DATE>
      </ACTION>
    </senate>
  </ACTIONS>
  <TEXT_VERSION_LIST></TEXT_VERSION_LIST>
</BILL>
"""


def test_upsert_bill_orders_actions_inside_each_chamber(seed_database: None) -> None:
    """#1322: a larger House counter must not outrank a later Senate action."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        canonical = parse_bill_xml(CROSS_CHAMBER_STATUS_XML)
        run = pipeline.start_run("bill", canonical["bill_key"])
        xml_artifact = pipeline.record_artifact(
            run,
            ArtifactType.xml,
            "https://example.test/hf7778.xml",
            CROSS_CHAMBER_STATUS_XML,
        )
        html_artifact = pipeline.record_artifact(
            run,
            ArtifactType.html,
            "https://example.test/hf7778.html",
            "<html></html>",
        )

        bill = pipeline.upsert_bill(
            refs,
            canonical,
            _complete_hand_built_bill_text(
                {
                    "sections": [],
                    "articles": [],
                    "source_url": "https://example.test/hf7778.html",
                }
            ),
            run,
            xml_artifact,
            html_artifact,
        )
        session.flush()

        assert bill.current_status == "Third reading Passed as amended"
        assert bill.latest_action_at == datetime(2026, 5, 15, tzinfo=UTC)

        session.rollback()


def test_upsert_bill_populates_action_dates(seed_database: None) -> None:
    """#328 regression: end-to-end, upsert_bill must capture action_at on each
    dated action, set latest_action_at from the newest *dated* action (not the
    undated trailing one), populate introduced_at, and set version.document_date
    — all from the source's "YYYY-MM-DD HH:MM:SS" format."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        canonical = parse_bill_xml(DATED_BILL_XML)
        run = pipeline.start_run("bill", canonical["bill_key"])
        xml_artifact = pipeline.record_artifact(
            run, ArtifactType.xml, "https://example.test/hf7777.xml", DATED_BILL_XML
        )
        html_artifact = pipeline.record_artifact(
            run, ArtifactType.html, "https://example.test/hf7777.html", "<html></html>"
        )
        bill_text = _complete_hand_built_bill_text(
            {
                "sections": [],
                "articles": [],
                "source_url": "https://example.test/hf7777.html",
            }
        )

        bill = pipeline.upsert_bill(
            refs, canonical, bill_text, run, xml_artifact, html_artifact
        )
        session.flush()

        # Newest dated action is #3 (2025-03-20); the undated #4 must not win.
        assert bill.latest_action_at == datetime(2025, 3, 20, tzinfo=UTC)
        assert bill.introduced_at == datetime(2025, 1, 10, tzinfo=UTC)

        actions = {
            a.action_number: a
            for a in session.scalars(
                select(BillAction).where(BillAction.bill_id == bill.id)
            ).all()
        }
        assert actions[1].action_at == datetime(2025, 1, 10, tzinfo=UTC)
        assert actions[2].action_at == datetime(2025, 2, 15, tzinfo=UTC)
        assert actions[3].action_at == datetime(2025, 3, 20, tzinfo=UTC)
        assert actions[4].action_at is None  # genuinely undated action stays null

        version = session.scalar(
            select(BillVersion).where(BillVersion.bill_id == bill.id)
        )
        assert version is not None
        assert version.document_date == datetime(2025, 1, 10, 8, 44, 29, tzinfo=UTC)

        session.rollback()

        session.rollback()


COMMITTEE_BILL_XML = """<?xml version="1.0"?>
<BILL>
  <SESSION_NUMBER>94</SESSION_NUMBER>
  <SESSION_YEAR>2025</SESSION_YEAR>
  <FILE_TYPE>HF</FILE_TYPE>
  <FILE_NUMBER>6666</FILE_NUMBER>
  <REVISOR_NUMBER>25-6666</REVISOR_NUMBER>
  <DESCRIPTION>Test committee-name ingestion bill</DESCRIPTION>
  <ACTIONS>
    <house>
      <ACTION>
        <ACTION_NUMBER>1</ACTION_NUMBER>
        <ACTION_TEXT>Introduction and first reading, referred to</ACTION_TEXT>
        <ACTION_DATE>2025-01-10 00:00:00</ACTION_DATE>
        <COMMITTEE_ID>94012</COMMITTEE_ID>
        <COMMITTEE_NAME>Higher Education Finance and Policy</COMMITTEE_NAME>
      </ACTION>
      <ACTION>
        <ACTION_NUMBER>2</ACTION_NUMBER>
        <ACTION_TEXT>Author added</ACTION_TEXT>
        <ACTION_DATE>2025-01-15 00:00:00</ACTION_DATE>
      </ACTION>
    </house>
  </ACTIONS>
  <TEXT_VERSION_LIST></TEXT_VERSION_LIST>
</BILL>
"""


def test_parse_bill_xml_extracts_committee_name() -> None:
    """#599: the parser must surface <COMMITTEE_NAME> per action so the write
    path can persist it. A non-referral action carries no committee."""
    canonical = parse_bill_xml(COMMITTEE_BILL_XML)
    actions = canonical["actions"]["house"]
    assert actions[0]["committee_name"] == "Higher Education Finance and Policy"
    assert actions[0]["committee_id"] == "94012"
    assert actions[1]["committee_name"] == ""


def test_upsert_bill_persists_committee_name(seed_database: None) -> None:
    """#599 regression: the referral action's committee name reaches bill_action
    (it used to be dropped on write); a non-referral action stays null."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        canonical = parse_bill_xml(COMMITTEE_BILL_XML)
        run = pipeline.start_run("bill", canonical["bill_key"])
        xml_artifact = pipeline.record_artifact(
            run, ArtifactType.xml, "https://example.test/hf6666.xml", COMMITTEE_BILL_XML
        )
        html_artifact = pipeline.record_artifact(
            run, ArtifactType.html, "https://example.test/hf6666.html", "<html></html>"
        )
        bill_text = _complete_hand_built_bill_text(
            {
                "sections": [],
                "articles": [],
                "source_url": "https://example.test/hf6666.html",
            }
        )

        bill = pipeline.upsert_bill(
            refs, canonical, bill_text, run, xml_artifact, html_artifact
        )
        session.flush()

        actions = {
            a.action_number: a
            for a in session.scalars(
                select(BillAction).where(BillAction.bill_id == bill.id)
            ).all()
        }
        assert actions[1].committee_name == "Higher Education Finance and Policy"
        assert actions[2].committee_name is None  # non-referral action carries none

        session.rollback()


def _companion_xml(
    file_type: str, file_number: str, companion_type: str, companion_number: str
) -> str:
    return f"""<?xml version="1.0"?>
<BILL>
  <SESSION_NUMBER>94</SESSION_NUMBER>
  <SESSION_YEAR>2025</SESSION_YEAR>
  <FILE_TYPE>{file_type}</FILE_TYPE>
  <FILE_NUMBER>{file_number}</FILE_NUMBER>
  <DESCRIPTION>Companion pair test bill</DESCRIPTION>
  <COMPANION_TYPE>{companion_type}</COMPANION_TYPE>
  <COMPANION_NUMBER>{companion_number}</COMPANION_NUMBER>
  <ACTIONS></ACTIONS>
  <TEXT_VERSION_LIST></TEXT_VERSION_LIST>
</BILL>
"""


def test_upsert_bill_links_companion_symmetrically(seed_database: None) -> None:
    """#293: MN bills come in HF/SF companion pairs. The status XML names the
    companion's file type + number; upsert_bill must resolve it to a Bill row and
    set companion_bill_id on *both* sides. Linking is order-independent: the first
    bill ingested has no companion row yet (stays null), and ingesting the second
    connects the pair symmetrically."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()

        def _ingest(xml: str) -> Bill:
            canonical = parse_bill_xml(xml)
            key = canonical["bill_key"]
            run = pipeline.start_run("bill", key)
            xml_artifact = pipeline.record_artifact(
                run, ArtifactType.xml, f"https://example.test/{key}.xml", xml
            )
            html_artifact = pipeline.record_artifact(
                run,
                ArtifactType.html,
                f"https://example.test/{key}.html",
                "<html></html>",
            )
            bill_text = _complete_hand_built_bill_text(
                {
                    "sections": [],
                    "articles": [],
                    "source_url": f"https://example.test/{key}.html",
                }
            )
            bill = pipeline.upsert_bill(
                refs, canonical, bill_text, run, xml_artifact, html_artifact
            )
            session.flush()
            return bill

        hf = _ingest(_companion_xml("HF", "6001", "SF", "6002"))
        # First bill ingested: its companion isn't in the DB yet, so no link.
        assert hf.companion_bill_id is None

        sf = _ingest(_companion_xml("SF", "6002", "HF", "6001"))
        session.refresh(hf)
        # Ingesting the second member links both directions.
        assert sf.companion_bill_id == hf.id
        assert hf.companion_bill_id == sf.id

        session.rollback()


GUTTED_BILL_XML = """<?xml version="1.0"?>
<BILL>
  <SESSION_NUMBER>94</SESSION_NUMBER>
  <SESSION_YEAR>2025</SESSION_YEAR>
  <FILE_TYPE>SF</FILE_TYPE>
  <FILE_NUMBER>5001</FILE_NUMBER>
  <REVISOR_NUMBER>25-5001</REVISOR_NUMBER>
  <DESCRIPTION>Human Services Systems Modernization Advisory Council</DESCRIPTION>
  <ACTIONS>
    <senate>
      <ACTION>
        <ACTION_NUMBER>1</ACTION_NUMBER>
        <ACTION_TEXT>Introduction and first reading</ACTION_TEXT>
        <ACTION_DATE>2025-01-10 00:00:00</ACTION_DATE>
      </ACTION>
    </senate>
  </ACTIONS>
  <TEXT_VERSION_LIST></TEXT_VERSION_LIST>
</BILL>
"""


def test_upsert_bill_refreshes_title_on_reingest(seed_database: None) -> None:
    """#708 regression: title must be refreshed on every run, not written once
    when the row is created. MN bills get gutted and replaced mid-session (SF 334
    was introduced as an education bill and enacted as a human-services one), so a
    create-only title left the page headline stuck on the introduced subject
    forever. A parse miss must keep the stored title rather than blanking it back
    to the bill key or the short description."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        canonical = parse_bill_xml(GUTTED_BILL_XML)
        key = canonical["bill_key"]

        def _ingest(title_text: str) -> Bill:
            run = pipeline.start_run("bill", str(key))
            xml_artifact = pipeline.record_artifact(
                run,
                ArtifactType.xml,
                f"https://example.test/{key}.xml",
                GUTTED_BILL_XML,
            )
            html_artifact = pipeline.record_artifact(
                run,
                ArtifactType.html,
                f"https://example.test/{key}.html",
                "<html></html>",
            )
            bill_text = _complete_hand_built_bill_text(
                {
                    "sections": [],
                    "articles": [],
                    "source_url": f"https://example.test/{key}.html",
                    "bill_title_text": title_text,
                }
            )
            bill = pipeline.upsert_bill(
                refs, canonical, bill_text, run, xml_artifact, html_artifact
            )
            session.flush()
            return bill

        introduced = "A bill for an act relating to education; modifying the Read Act."
        bill = _ingest(introduced)
        bill_id = bill.id
        assert bill.title == introduced

        # The bill is gutted and replaced: the current version's title is now a
        # different subject entirely. The stored title must follow it, on the same
        # row (a refresh, not a second Bill).
        enacted = "A bill for an act relating to state government; creating a council."
        bill = _ingest(enacted)
        assert bill.id == bill_id
        assert bill.title == enacted

        # A run whose title parse comes up empty keeps the good stored title
        # instead of falling back to the bill key or the short description.
        bill = _ingest("")
        assert bill.title == enacted

        session.rollback()


def _refresh_payload(
    *,
    description: str,
    authors: list[tuple[str, str]],
    action_numbers: tuple[str, ...] = ("1", "2"),
    version_codes: tuple[str, ...] = ("0", "1"),
    section_texts: tuple[str, ...] = ("First section.", "Second section."),
) -> tuple[dict, dict]:
    canonical = {
        "bill_key": "94-2025-HF5002",
        "file_type": "HF",
        "file_number": "5002",
        "revisor_number": "25-5002",
        "description": description,
        "session_number": "94",
        "session_year": "2025",
        "special_session": 0,
        "authors": {
            "house": [
                {"legislator_key": key, "member_name": name} for key, name in authors
            ]
        }
        if authors
        else {},
        "actions": {
            "house": [
                {
                    "action_number": number,
                    "action_text": (
                        "Introduction and first reading"
                        if number == "1"
                        else f"Action {number}"
                    ),
                    "action_date": "2025-01-10 00:00:00",
                }
                for number in action_numbers
            ]
        }
        if action_numbers
        else {},
        "text_versions": [
            {
                "document_type": "official",
                "document_engrossment": code,
                "document_name": f"Version {code}",
            }
            for code in version_codes
        ],
    }
    bill_text = _complete_hand_built_bill_text(
        {
            "bill_title_text": "A bill for an act relating to safe refreshes.",
            "sections": [
                {
                    "section_id": f"section-{index}",
                    "text": text,
                }
                for index, text in enumerate(section_texts, start=1)
            ],
            "articles": [],
            "source_url": "https://example.test/hf5002.html",
        }
    )
    return canonical, bill_text


def _store_refresh_payload(
    pipeline: MinnesotaIngestionPipeline,
    refs: dict,
    canonical: dict,
    bill_text: dict,
    *,
    artifact_suffix: str,
) -> Bill:
    run = pipeline.start_run("bill", "94-2025-HF5002")
    xml_artifact = pipeline.record_artifact(
        run,
        ArtifactType.xml,
        "https://example.test/hf5002.xml",
        f"<bill>{artifact_suffix}</bill>",
    )
    html_artifact = pipeline.record_artifact(
        run,
        ArtifactType.html,
        "https://example.test/hf5002.html",
        f"<html>{artifact_suffix}</html>",
    )
    bill = pipeline.upsert_bill(
        refs,
        canonical,
        bill_text,
        run,
        xml_artifact,
        html_artifact,
    )
    pipeline.finish_run(
        run,
        {
            "bill_key": bill.bill_key,
            "action_count": sum(
                len(items) for items in canonical.get("actions", {}).values()
            ),
            "sponsor_count": sum(
                len(items) for items in canonical.get("authors", {}).values()
            ),
            "version_count": max(1, len(canonical.get("text_versions", []))),
            "section_count": len(bill_text.get("sections", [])),
        },
    )
    return bill


def _add_current_summary(session: Session, bill: Bill) -> AIEnrichment:
    current_version = session.scalar(
        select(BillVersion).where(
            BillVersion.bill_id == bill.id,
            BillVersion.is_current.is_(True),
        )
    )
    assert current_version is not None
    summary = AIEnrichment(
        bill_id=bill.id,
        bill_version_id=current_version.id,
        enrichment_type=EnrichmentType.bill_summary,
        model_name="test-summary-model",
        content_json={"summary": "This describes the stored official text."},
        source_version_hash="stored-official-text",
        is_current=True,
    )
    session.add(summary)
    session.flush()
    return summary


def _bill_author_names(session: Session, bill: Bill) -> list[str]:
    return list(
        session.scalars(
            select(Legislator.full_name)
            .join(Sponsorship, Sponsorship.legislator_id == Legislator.id)
            .where(Sponsorship.bill_id == bill.id)
            .order_by(Sponsorship.source_order)
        ).all()
    )


def _bill_refresh_counts(session: Session, bill: Bill) -> dict[str, int]:
    current_version = session.scalar(
        select(BillVersion).where(
            BillVersion.bill_id == bill.id,
            BillVersion.is_current.is_(True),
        )
    )
    return {
        "actions": len(
            session.scalars(
                select(BillAction).where(BillAction.bill_id == bill.id)
            ).all()
        ),
        "authors": len(
            session.scalars(
                select(Sponsorship).where(Sponsorship.bill_id == bill.id)
            ).all()
        ),
        "versions": len(
            session.scalars(
                select(BillVersion).where(BillVersion.bill_id == bill.id)
            ).all()
        ),
        "sections": len(
            session.scalars(
                select(BillVersionSection).where(
                    BillVersionSection.bill_version_id == current_version.id
                )
            ).all()
        )
        if current_version is not None
        else 0,
    }


def test_blank_refresh_description_keeps_the_stored_description(
    seed_database: None,
) -> None:
    """#1319: an empty description follows the existing title safeguard."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        canonical, bill_text = _refresh_payload(
            description="A complete description already stored.",
            authors=[("500201", "Author, First"), ("500202", "Author, Second")],
        )
        bill = _store_refresh_payload(
            pipeline, refs, canonical, bill_text, artifact_suffix="complete"
        )
        session.flush()

        blank_canonical, blank_text = _refresh_payload(
            description="",
            authors=[("500201", "Author, First"), ("500202", "Author, Second")],
        )
        _store_refresh_payload(
            pipeline, refs, blank_canonical, blank_text, artifact_suffix="blank"
        )
        session.flush()
        session.refresh(bill)

        assert bill.description == "A complete description already stored."

        session.rollback()


@pytest.mark.parametrize(
    "dropped_field", ["actions", "authors", "versions", "sections"]
)
def test_refresh_refuses_each_uncorroborated_fact_drop(
    seed_database: None,
    dropped_field: str,
) -> None:
    """#1319: 1 thin response cannot shrink any destructive source-owned set."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        canonical, bill_text = _refresh_payload(
            description="A complete description already stored.",
            authors=[("500221", "Author, First"), ("500222", "Author, Second")],
        )
        bill = _store_refresh_payload(
            pipeline, refs, canonical, bill_text, artifact_suffix="complete-guard"
        )
        session.flush()

        thin_canonical, thin_text = _refresh_payload(
            description="",
            authors=[("500221", "Author, First"), ("500222", "Author, Second")],
        )
        if dropped_field == "actions":
            thin_canonical["actions"]["house"] = thin_canonical["actions"]["house"][:1]
        elif dropped_field == "authors":
            thin_canonical["authors"]["house"] = thin_canonical["authors"]["house"][:1]
        elif dropped_field == "versions":
            thin_canonical["text_versions"] = thin_canonical["text_versions"][:1]
        else:
            thin_text["sections"] = thin_text["sections"][:1]

        with pytest.raises(BillRefreshRejected, match=dropped_field) as rejected:
            _store_refresh_payload(
                pipeline,
                refs,
                thin_canonical,
                thin_text,
                artifact_suffix=f"thin-{dropped_field}",
            )
        session.flush()
        session.refresh(bill)

        assert rejected.value.needs_issue is False
        assert bill.description == "A complete description already stored."
        assert _bill_refresh_counts(session, bill) == {
            "actions": 2,
            "authors": 2,
            "versions": 2,
            "sections": 2,
        }

        session.rollback()


def test_complete_refresh_updates_description_and_authors(seed_database: None) -> None:
    """#1319: the safety guard must not freeze a real authoritative change."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        canonical, bill_text = _refresh_payload(
            description="The introduced description.",
            authors=[("500211", "Author, Old"), ("500212", "Author, Second")],
        )
        bill = _store_refresh_payload(
            pipeline, refs, canonical, bill_text, artifact_suffix="introduced"
        )
        session.flush()

        updated_canonical, updated_text = _refresh_payload(
            description="The complete amended description.",
            authors=[("500213", "Author, New"), ("500214", "Author, Replacement")],
            section_texts=("Updated first section.", "Updated second section."),
        )
        updated = _store_refresh_payload(
            pipeline,
            refs,
            updated_canonical,
            updated_text,
            artifact_suffix="amended",
        )
        session.flush()

        assert updated.id == bill.id
        assert updated.description == "The complete amended description."
        assert _bill_author_names(session, updated) == [
            "Author, New",
            "Author, Replacement",
        ]
        assert [
            section.raw_text
            for section in session.scalars(
                select(BillVersionSection)
                .join(BillVersion)
                .where(
                    BillVersion.bill_id == bill.id,
                    BillVersion.is_current.is_(True),
                )
                .order_by(BillVersionSection.source_order)
            ).all()
        ] == ["Updated first section.", "Updated second section."]

        session.rollback()


def test_ingest_bills_reports_only_public_text_changes(
    seed_database: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """#1320: metadata-only refreshes must not pay to rebuild unchanged search rows."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        canonical, bill_text = _refresh_payload(
            description="The introduced description.",
            authors=[("500213", "Author, First"), ("500214", "Author, Second")],
        )
        _store_refresh_payload(
            pipeline, refs, canonical, bill_text, artifact_suffix="text-signal-original"
        )
        session.flush()

        changed_canonical, changed_text = _refresh_payload(
            description="The amended description.",
            authors=[("500213", "Author, First"), ("500214", "Author, Second")],
            section_texts=("New first section.", "New second section."),
        )
        _mock_bill_fetches(monkeypatch, [(changed_canonical, changed_text)])
        changed = pipeline.ingest_bills(
            [BillTarget(chamber="House", bill_number="5002")]
        )

        unchanged_canonical, unchanged_text = _refresh_payload(
            description="Metadata changed again.",
            authors=[("500213", "Author, First"), ("500214", "Author, Second")],
            section_texts=("New first section.", "New second section."),
        )
        _mock_bill_fetches(monkeypatch, [(unchanged_canonical, unchanged_text)])
        unchanged = pipeline.ingest_bills(
            [BillTarget(chamber="House", bill_number="5002")]
        )

        assert changed["bill_keys"] == ["94-2025-HF5002"]
        assert changed["text_changed_bill_keys"] == ["94-2025-HF5002"]
        assert len(changed["summary_request_ids"]) == 1
        assert unchanged["bill_keys"] == ["94-2025-HF5002"]
        assert unchanged["text_changed_bill_keys"] == []
        assert unchanged["summary_request_ids"] == []

        session.rollback()


def test_ingest_bills_reports_a_new_bill_as_public_text_changed(
    seed_database: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        canonical, bill_text = _refresh_payload(
            description="A newly found bill.",
            authors=[("500215", "Author, New")],
        )
        _mock_bill_fetches(monkeypatch, [(canonical, bill_text)])

        result = pipeline.ingest_bills(
            [BillTarget(chamber="House", bill_number="5002")]
        )

        assert result["bill_keys"] == ["94-2025-HF5002"]
        assert result["text_changed_bill_keys"] == ["94-2025-HF5002"]
        assert len(result["summary_request_ids"]) == 1

        session.rollback()


@pytest.mark.parametrize(
    "version_codes",
    [("0", "1"), ("0", "1", "2")],
    ids=["same-version-new-words", "new-current-version"],
)
def test_changed_bill_text_retires_its_current_summary(
    seed_database: None,
    monkeypatch: pytest.MonkeyPatch,
    version_codes: tuple[str, ...],
) -> None:
    """#1321: accepted new official text must stop serving the old summary."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        canonical, bill_text = _refresh_payload(
            description="A complete description.",
            authors=[("500215", "Author, First")],
        )
        bill = _store_refresh_payload(
            pipeline, refs, canonical, bill_text, artifact_suffix="summary-original"
        )
        summary = _add_current_summary(session, bill)

        refreshed_canonical, refreshed_text = _refresh_payload(
            description="A complete description.",
            authors=[("500215", "Author, First")],
            version_codes=version_codes,
            section_texts=(
                "The official wording has changed.",
                "The second section is unchanged.",
            ),
        )
        _mock_bill_fetches(monkeypatch, [(refreshed_canonical, refreshed_text)])
        result = pipeline.ingest_bills(
            [BillTarget(chamber="House", bill_number="5002")]
        )
        session.flush()
        session.refresh(summary)
        session.refresh(bill)

        assert summary.is_current is False
        assert bill.has_current_summary is False
        assert current_bill_summary_enrichment(bill.enrichments) is None
        assert result["text_changed_bill_keys"] == [bill.bill_key]
        request = session.scalar(
            select(BillSummaryRequest).where(BillSummaryRequest.bill_id == bill.id)
        )
        assert request is not None
        assert str(request.id) in result["summary_request_ids"]
        assert request.status == BillSummaryRequestStatus.waiting_for_search

        session.rollback()


def test_metadata_only_refresh_keeps_its_current_summary(
    seed_database: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """#1321: unchanged official text keeps the summary that still describes it."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        canonical, bill_text = _refresh_payload(
            description="The stored description.",
            authors=[("500216", "Author, First")],
        )
        bill = _store_refresh_payload(
            pipeline, refs, canonical, bill_text, artifact_suffix="summary-metadata"
        )
        summary = _add_current_summary(session, bill)

        refreshed_canonical, refreshed_text = _refresh_payload(
            description="A metadata-only description change.",
            authors=[("500216", "Author, First")],
        )
        _mock_bill_fetches(monkeypatch, [(refreshed_canonical, refreshed_text)])
        result = pipeline.ingest_bills(
            [BillTarget(chamber="House", bill_number="5002")]
        )
        session.flush()
        session.refresh(summary)
        session.refresh(bill)

        assert result["text_changed_bill_keys"] == []
        assert result["summary_request_ids"] == []
        assert summary.is_current is True
        assert bill.has_current_summary is True

        session.rollback()


@pytest.mark.parametrize(
    ("already_baselined", "expects_replacement"),
    [(False, False), (True, True)],
    ids=["first-rollout-baseline", "later-context-repair"],
)
def test_complete_prompt_context_baseline_and_later_repair(
    seed_database: None,
    monkeypatch: pytest.MonkeyPatch,
    already_baselined: bool,
    expects_replacement: bool,
) -> None:
    """First rollout is harmless; a later lost context still gets replaced."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        canonical, bill_text = _refresh_payload(
            description="The stored description.",
            authors=[("500216", "Author, First")],
        )
        bill = _store_refresh_payload(
            pipeline, refs, canonical, bill_text, artifact_suffix="summary-old-context"
        )
        summary = _add_current_summary(session, bill)
        current_version = session.scalar(
            select(BillVersion).where(
                BillVersion.bill_id == bill.id,
                BillVersion.is_current.is_(True),
            )
        )
        assert current_version is not None
        current_version.bill_summary_context_baselined = already_baselined
        current_version.appendix_parser_version = None
        current_version.appendix_source_hash = None
        current_version.appendix_parse_complete = False
        current_version.appendix_present = None
        current_version.change_role_parser_version = None
        current_version.change_role_parse_complete = False
        for section in current_version.sections:
            section.change_role_segments = None
            section.change_role_source_hash = None
            section.change_role_parse_complete = False
        session.flush()

        _mock_bill_fetches(monkeypatch, [(canonical, bill_text)])
        result = pipeline.ingest_bills(
            [BillTarget(chamber="House", bill_number="5002")]
        )
        session.flush()
        session.refresh(summary)

        requests = list(
            session.scalars(
                select(BillSummaryRequest).where(BillSummaryRequest.bill_id == bill.id)
            )
        )
        assert result["text_changed_bill_keys"] == []
        assert current_version.bill_summary_context_baselined is True
        if expects_replacement:
            assert result["summary_changed_bill_keys"] == [bill.bill_key]
            assert len(result["summary_request_ids"]) == 1
            assert len(requests) == 1
            assert str(requests[0].id) == result["summary_request_ids"][0]
            assert summary.is_current is False
        else:
            assert result["summary_changed_bill_keys"] == []
            assert result["summary_request_ids"] == []
            assert requests == []
            assert summary.is_current is True

        session.rollback()


def test_official_section_label_change_requests_one_replacement_summary(
    seed_database: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A changed official prompt label is legal context, even with identical words."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        canonical, bill_text = _refresh_payload(
            description="The stored description.",
            authors=[("500216", "Author, First")],
        )
        bill_text["sections"][0]["heading"] = "Existing section heading"
        bill = _store_refresh_payload(
            pipeline, refs, canonical, bill_text, artifact_suffix="summary-label"
        )
        summary = _add_current_summary(session, bill)

        refreshed_canonical, refreshed_text = _refresh_payload(
            description="The stored description.",
            authors=[("500216", "Author, First")],
        )
        refreshed_text["sections"][0]["heading"] = "Changed official heading"
        _mock_bill_fetches(monkeypatch, [(refreshed_canonical, refreshed_text)])
        result = pipeline.ingest_bills(
            [BillTarget(chamber="House", bill_number="5002")]
        )
        session.flush()
        session.refresh(summary)

        assert result["text_changed_bill_keys"] == []
        assert result["summary_changed_bill_keys"] == [bill.bill_key]
        assert len(result["summary_request_ids"]) == 1
        assert summary.is_current is False

        session.rollback()


def _mock_bill_fetches(
    monkeypatch: pytest.MonkeyPatch,
    payloads: list[tuple[dict, dict]],
) -> list[str]:
    fetched: list[str] = []
    xml_payloads = {
        f"xml-{index}": payload[0] for index, payload in enumerate(payloads)
    }
    html_payloads = {
        f"html-{index}": payload[1] for index, payload in enumerate(payloads)
    }
    bodies = iter(
        body
        for index in range(len(payloads))
        for body in (f"xml-{index}", f"html-{index}")
    )

    def fake_fetch_text(_http, _url: str) -> str:
        body = next(bodies)
        fetched.append(body)
        return body

    monkeypatch.setattr(
        "alethical.pipeline.minnesota.discover_bill",
        lambda _http, _target: {
            "status_xml_uri": "https://example.test/status.xml",
            "latest_text_html_uri": "https://example.test/text.html",
        },
    )
    monkeypatch.setattr("alethical.pipeline.minnesota.fetch_text", fake_fetch_text)
    monkeypatch.setattr(
        "alethical.pipeline.minnesota.parse_bill_xml", lambda body: xml_payloads[body]
    )
    monkeypatch.setattr(
        "alethical.pipeline.minnesota.parse_bill_text_html",
        lambda body, _url: html_payloads[body],
    )
    return fetched


def test_thin_refresh_retries_and_uses_the_complete_second_fetch(
    seed_database: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """#1319: a one-off thin response heals itself before any facts are changed."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        original = _refresh_payload(
            description="Stored description.",
            authors=[("500231", "Author, First"), ("500232", "Author, Second")],
        )
        bill = _store_refresh_payload(
            pipeline, refs, *original, artifact_suffix="retry-original"
        )
        session.flush()

        thin = _refresh_payload(description="", authors=[])
        complete = _refresh_payload(
            description="New complete description.",
            authors=[("500233", "Author, New"), ("500234", "Author, Complete")],
        )
        fetched = _mock_bill_fetches(monkeypatch, [thin, complete])

        refreshed = pipeline.ingest_bill_target(
            refs, BillTarget(chamber="House", bill_number="5002")
        )
        session.flush()

        assert refreshed.id == bill.id
        assert fetched == ["xml-0", "html-0", "xml-1", "html-1"]
        assert refreshed.description == "New complete description."
        assert _bill_author_names(session, refreshed) == [
            "Author, New",
            "Author, Complete",
        ]

        session.rollback()


def test_matching_second_fetch_corroborates_a_real_author_removal(
    seed_database: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """#1319: 2 matching responses may make a real destructive source change."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        original = _refresh_payload(
            description="Stored description.",
            authors=[("500241", "Author, First"), ("500242", "Author, Removed")],
        )
        bill = _store_refresh_payload(
            pipeline, refs, *original, artifact_suffix="confirmed-original"
        )
        session.flush()

        confirmed = _refresh_payload(
            description="",
            authors=[("500241", "Author, First")],
        )
        fetched = _mock_bill_fetches(monkeypatch, [confirmed, confirmed])

        refreshed = pipeline.ingest_bill_target(
            refs, BillTarget(chamber="House", bill_number="5002")
        )
        session.flush()

        assert refreshed.id == bill.id
        assert fetched == ["xml-0", "html-0", "xml-1", "html-1"]
        assert refreshed.description == "Stored description."
        assert _bill_author_names(session, refreshed) == ["Author, First"]

        session.rollback()


def test_matching_section_drop_removes_current_canonical_and_search_rows(
    seed_database: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """#1423: 2 matching lower section lists remove only current text and search."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ALETHICAL_DATABASE_TARGET", raising=False)
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        authors = [("500245", "Author, First")]

        historical = _refresh_payload(
            description="Stored description.",
            authors=authors,
            version_codes=("0",),
            section_texts=("Historical first.", "Historical second."),
        )
        bill = _store_refresh_payload(
            pipeline, refs, *historical, artifact_suffix="confirmed-section-history"
        )
        current = _refresh_payload(
            description="Stored description.",
            authors=authors,
            version_codes=("0", "1"),
            section_texts=("Section kept.", "Section removed by the source."),
        )
        _store_refresh_payload(
            pipeline, refs, *current, artifact_suffix="confirmed-section-current"
        )
        session.flush()

        historical_version = session.scalar(
            select(BillVersion).where(
                BillVersion.bill_id == bill.id,
                BillVersion.version_code == "0",
            )
        )
        current_version = session.scalar(
            select(BillVersion).where(
                BillVersion.bill_id == bill.id,
                BillVersion.version_code == "1",
            )
        )
        assert historical_version is not None
        assert current_version is not None
        current_sections = session.scalars(
            select(BillVersionSection)
            .where(BillVersionSection.bill_version_id == current_version.id)
            .order_by(BillVersionSection.source_order)
        ).all()
        removed_section = current_sections[1]

        build_rag_rows_for_bill_keys(
            session,
            [bill.bill_key],
            rag_model=DEFAULT_RAG_MODEL,
            rag_embedding_batch_size=8,
        )
        session.flush()
        removed_document = session.scalar(
            select(RagSectionDocument).where(
                RagSectionDocument.bill_version_section_id == removed_section.id
            )
        )
        assert removed_document is not None
        removed_chunk_ids = session.scalars(
            select(RagChunk.id).where(
                RagChunk.rag_section_document_id == removed_document.id
            )
        ).all()
        removed_embedding_ids = session.scalars(
            select(RagChunkEmbedding.id).where(
                RagChunkEmbedding.rag_chunk_id.in_(removed_chunk_ids)
            )
        ).all()
        assert removed_chunk_ids
        assert removed_embedding_ids

        accepted_refresh = session.begin_nested()
        confirmed = _refresh_payload(
            description="Stored description.",
            authors=authors,
            version_codes=("0", "1"),
            section_texts=("Section kept.",),
        )
        fetched = _mock_bill_fetches(monkeypatch, [confirmed, confirmed])
        result = pipeline.ingest_bills(
            [BillTarget(chamber="House", bill_number="5002")]
        )
        session.flush()
        build_rag_rows_for_bill_keys(
            session,
            result["text_changed_bill_keys"],
            rag_model=DEFAULT_RAG_MODEL,
            rag_embedding_batch_size=8,
        )
        session.flush()

        assert fetched == ["xml-0", "html-0", "xml-1", "html-1"]
        assert result["text_changed_bill_keys"] == [bill.bill_key]
        assert [
            section.raw_text
            for section in session.scalars(
                select(BillVersionSection)
                .where(BillVersionSection.bill_version_id == current_version.id)
                .order_by(BillVersionSection.source_order)
            ).all()
        ] == ["Section kept."]
        assert [
            section.raw_text
            for section in session.scalars(
                select(BillVersionSection)
                .where(BillVersionSection.bill_version_id == historical_version.id)
                .order_by(BillVersionSection.source_order)
            ).all()
        ] == ["Historical first.", "Historical second."]
        assert session.get(BillVersionSection, removed_section.id) is None
        assert session.get(RagSectionDocument, removed_document.id) is None
        assert not session.scalars(
            select(RagChunk).where(RagChunk.id.in_(removed_chunk_ids))
        ).all()
        assert not session.scalars(
            select(RagChunkEmbedding).where(
                RagChunkEmbedding.id.in_(removed_embedding_ids)
            )
        ).all()
        stored_chunks = session.scalars(
            select(RagChunk.chunk_text)
            .join(
                RagSectionDocument,
                RagSectionDocument.id == RagChunk.rag_section_document_id,
            )
            .where(RagSectionDocument.bill_version_id == current_version.id)
        ).all()
        assert stored_chunks
        assert "Section kept." in "\n".join(stored_chunks)
        assert "Section removed by the source." not in "\n".join(stored_chunks)

        accepted_refresh.rollback()
        session.expire_all()
        assert session.get(BillVersionSection, removed_section.id) is not None
        assert session.get(RagSectionDocument, removed_document.id) is not None
        assert len(
            session.scalars(
                select(RagChunk).where(RagChunk.id.in_(removed_chunk_ids))
            ).all()
        ) == len(removed_chunk_ids)
        assert len(
            session.scalars(
                select(RagChunkEmbedding).where(
                    RagChunkEmbedding.id.in_(removed_embedding_ids)
                )
            ).all()
        ) == len(removed_embedding_ids)

        session.rollback()


def test_different_thin_section_fetches_preserve_canonical_and_search_rows(
    seed_database: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """#1423: an uncertain section contraction cannot remove stored words."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ALETHICAL_DATABASE_TARGET", raising=False)
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        authors = [("500246", "Author, First")]
        original = _refresh_payload(
            description="Stored description.",
            authors=authors,
            section_texts=("Section kept.", "Section that must survive uncertainty."),
        )
        bill = _store_refresh_payload(
            pipeline, refs, *original, artifact_suffix="uncertain-section-original"
        )
        session.flush()
        build_rag_rows_for_bill_keys(
            session,
            [bill.bill_key],
            rag_model=DEFAULT_RAG_MODEL,
            rag_embedding_batch_size=8,
        )
        session.flush()

        first_thin = _refresh_payload(
            description="Stored description.",
            authors=authors,
            section_texts=("Section kept.",),
        )
        different_thin = _refresh_payload(
            description="Stored description.",
            authors=authors,
            section_texts=("A different one-section response.",),
        )
        _mock_bill_fetches(monkeypatch, [first_thin, different_thin])
        result = pipeline.ingest_bills(
            [BillTarget(chamber="House", bill_number="5002")]
        )
        session.flush()

        current_version = session.scalar(
            select(BillVersion).where(
                BillVersion.bill_id == bill.id,
                BillVersion.is_current.is_(True),
            )
        )
        assert current_version is not None
        stored_sections = session.scalars(
            select(BillVersionSection.raw_text)
            .where(BillVersionSection.bill_version_id == current_version.id)
            .order_by(BillVersionSection.source_order)
        ).all()
        stored_chunks = session.scalars(
            select(RagChunk.chunk_text)
            .join(
                RagSectionDocument,
                RagSectionDocument.id == RagChunk.rag_section_document_id,
            )
            .where(RagSectionDocument.bill_version_id == current_version.id)
        ).all()

        assert result["bills_ingested"] == 0
        assert result["bill_keys"] == []
        assert result["text_changed_bill_keys"] == []
        assert stored_sections == [
            "Section kept.",
            "Section that must survive uncertainty.",
        ]
        assert "Section that must survive uncertainty." in "\n".join(stored_chunks)

        session.rollback()


def test_2_different_thin_fetches_preserve_facts_and_request_an_issue(
    seed_database: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """#1319: only a second failed completeness check asks for human attention."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        original = _refresh_payload(
            description="Stored description.",
            authors=[("500251", "Author, First"), ("500252", "Author, Second")],
        )
        bill = _store_refresh_payload(
            pipeline, refs, *original, artifact_suffix="rejected-original"
        )
        summary = _add_current_summary(session, bill)

        empty = _refresh_payload(description="", authors=[])
        partial = _refresh_payload(
            description="",
            authors=[("500251", "Author, First")],
        )
        fetched = _mock_bill_fetches(monkeypatch, [empty, partial])

        result = pipeline.ingest_bills(
            [BillTarget(chamber="House", bill_number="5002")]
        )
        session.flush()
        session.refresh(bill)
        session.refresh(summary)

        assert fetched == ["xml-0", "html-0", "xml-1", "html-1"]
        assert result["bills_ingested"] == 0
        assert result["bill_keys"] == []
        assert result["text_changed_bill_keys"] == []
        assert result["bill_refresh_rejections"] == [
            {
                "bill_key": "94-2025-HF5002",
                "drops": {"authors": {"stored": 2, "fetched": 1}},
                "needs_issue": True,
                "reason": "the second fetch was still thinner and did not match the first",
            }
        ]
        assert bill.description == "Stored description."
        assert _bill_author_names(session, bill) == ["Author, First", "Author, Second"]
        assert summary.is_current is True
        assert bill.has_current_summary is True
        failed_run = session.scalar(
            select(IngestionRun)
            .where(IngestionRun.target_key == "0942025:House:5002")
            .order_by(IngestionRun.started_at.desc())
        )
        assert failed_run is not None
        assert failed_run.status == IngestionStatus.failed
        assert failed_run.finished_at is not None

        session.rollback()


def test_rejected_bill_does_not_discard_the_other_24(
    seed_database: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """#1319: 1 rejected bill does not undo the other 24 bills in its chunk."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)

        def fake_ingest(_refs: dict, target: BillTarget) -> BillIngestionResult:
            if target.bill_number == "7001":
                raise BillRefreshRejected(
                    "94-2025-HF7001",
                    {"authors": {"stored": 2, "fetched": 0}},
                    needs_issue=True,
                    reason=(
                        "the second fetch was still thinner and did not match the first"
                    ),
                )
            refs = pipeline.seed_reference_data(target.session_code)
            bill = Bill(
                session_id=refs["session"].id,
                chamber_id=refs["chambers"]["house"].id,
                bill_key=f"94-2025-HF{target.bill_number}",
                file_type="HF",
                file_number=int(target.bill_number),
                title=f"Bill {target.bill_number}",
            )
            session.add(bill)
            session.flush()
            return BillIngestionResult(bill=bill, public_text_changed=True)

        monkeypatch.setattr(pipeline, "_ingest_bill_target_result", fake_ingest)
        result = pipeline.ingest_bills(
            [
                BillTarget(chamber="House", bill_number=str(number))
                for number in range(7001, 7026)
            ]
        )
        session.flush()

        stored_keys = set(
            session.scalars(
                select(Bill.bill_key).where(
                    Bill.bill_key.in_([f"94-2025-HF{n}" for n in range(7001, 7026)])
                )
            ).all()
        )
        assert result["bills_ingested"] == 24
        assert len(result["bill_refresh_rejections"]) == 1
        assert result["bill_refresh_rejections"][0]["needs_issue"] is True
        assert stored_keys == {f"94-2025-HF{n}" for n in range(7002, 7026)}

        session.rollback()


def test_repeated_section_id_keeps_every_section(seed_database: None) -> None:
    """#763 regression: a bill page may give two sections the same id, so the id
    cannot identify a row. `laws.0.1.0` is the id the Revisor hands every section
    that sits outside an article, and 6 of the 12 biggest bills repeat it. The
    importer used to look a row up by that id and reuse it, so the second such
    section overwrote the first and only the last survived — 24 current versions
    lost 57 sections that way. Rows are now keyed on the section's position
    (`source_order`), which keeps every section AND keeps the re-ingest idempotent:
    the second run finds the same row at the same position rather than inserting a
    duplicate. `section_id_text` keeps its (now repeatable) value, because it is
    what the Bill Text tab's `#ft-<sectionId>` anchors resolve against."""
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        run = pipeline.start_run("bill", "94-2025-HF6666")
        artifact = pipeline.record_artifact(
            run,
            ArtifactType.html,
            "https://example.test/hf6666.html",
            "<html></html>",
        )
        bill = Bill(
            session_id=refs["session"].id,
            chamber_id=refs["chambers"]["house"].id,
            bill_key="94-2025-HF6666",
            file_type="HF",
            file_number=6666,
            title="Repeated-section-id regression bill",
        )
        session.add(bill)
        session.flush()

        # Three sections outside any article, all carrying `laws.0.1.0`, with one
        # ordinary in-article section between them — the real shape of an omnibus.
        bill_text: dict = _complete_hand_built_bill_text(
            {
                "articles": [],
                "sections": [
                    {"section_id": "laws.0.1.0", "text": "Advisory committee."},
                    {"section_id": "laws.1.1.0", "text": "In-article section."},
                    {"section_id": "laws.0.1.0", "text": "Repealer."},
                    {"section_id": "laws.0.1.0", "text": "Appropriation."},
                ],
            }
        )
        canonical = {
            "text_versions": [
                {"document_engrossment": "0", "document_name": "Introduced"}
            ]
        }

        pipeline.upsert_versions_and_sections(bill, canonical, bill_text, artifact)
        session.flush()

        def stored() -> list[BillVersionSection]:
            return list(
                session.scalars(
                    select(BillVersionSection)
                    .join(BillVersion)
                    .where(BillVersion.bill_id == bill.id)
                    .order_by(BillVersionSection.source_order.asc())
                ).all()
            )

        rows = stored()
        # Every section on the page is stored, not just the last of each id.
        assert len(rows) == 4
        assert [row.source_order for row in rows] == [1, 2, 3, 4]
        assert [row.section_id_text for row in rows] == [
            "laws.0.1.0",
            "laws.1.1.0",
            "laws.0.1.0",
            "laws.0.1.0",
        ]
        assert [row.raw_text for row in rows] == [
            "Advisory committee.",
            "In-article section.",
            "Repealer.",
            "Appropriation.",
        ]

        # Re-ingesting the same bill must reuse the same rows: no duplicates, and
        # no new primary keys (which would orphan every RAG document pointing at
        # them). This is exactly what the old lookup-by-id was buying.
        primary_keys_before = [row.id for row in rows]
        pipeline.upsert_versions_and_sections(bill, canonical, bill_text, artifact)
        session.flush()
        rows_again = stored()
        assert [row.id for row in rows_again] == primary_keys_before
        assert [row.raw_text for row in rows_again] == [
            "Advisory committee.",
            "In-article section.",
            "Repealer.",
            "Appropriation.",
        ]

        session.rollback()


# --- Uniqueness the database was never told to enforce (#928) ----------------
#
# Four ingestion paths each assumed the database was stopping a duplicate, and in
# each case it was not. Three of the four are the same Postgres rule: a unique key
# never blocks two rows whose value is empty, because NULL is not considered equal
# to NULL. Each test below fails against the code as it was, so the fix is proven
# rather than asserted.


def _special_session_xml(
    file_type: str, file_number: str, companion_type: str, companion_number: str
) -> str:
    """A bill in the 1st special session of 2025. `SESSION_TYPE` is what makes it
    special; `build_bill_key` turns that into the `s1` in `94-2025s1-HF1`."""
    return f"""<?xml version="1.0"?>
<BILL>
  <SESSION_NUMBER>94</SESSION_NUMBER>
  <SESSION_YEAR>2025</SESSION_YEAR>
  <SESSION_TYPE>1</SESSION_TYPE>
  <FILE_TYPE>{file_type}</FILE_TYPE>
  <FILE_NUMBER>{file_number}</FILE_NUMBER>
  <DESCRIPTION>Special session companion pair test bill</DESCRIPTION>
  <COMPANION_TYPE>{companion_type}</COMPANION_TYPE>
  <COMPANION_NUMBER>{companion_number}</COMPANION_NUMBER>
  <ACTIONS></ACTIONS>
  <TEXT_VERSION_LIST></TEXT_VERSION_LIST>
</BILL>
"""


def _ingest_bill(pipeline, refs, session, xml: str) -> Bill:
    canonical = parse_bill_xml(xml)
    key = canonical["bill_key"]
    run = pipeline.start_run("bill", key)
    xml_artifact = pipeline.record_artifact(
        run, ArtifactType.xml, f"https://example.test/{key}.xml", xml
    )
    html_artifact = pipeline.record_artifact(
        run, ArtifactType.html, f"https://example.test/{key}.html", "<html></html>"
    )
    bill = pipeline.upsert_bill(
        refs,
        canonical,
        _complete_hand_built_bill_text(
            {"sections": [], "articles": [], "source_url": "https://example.test/x"}
        ),
        run,
        xml_artifact,
        html_artifact,
    )
    session.flush()
    return bill


def test_special_session_bill_links_to_its_own_special_session_companion() -> None:
    """R6 — a special session's HF 1 must link to that special session's SF 1.

    `link_companion` used to build the companion's key by hand, without the `s1`
    that marks a special session, so it looked up `94-2025-SF1` and found the
    *regular* session's SF 1 — a different bill entirely. Worse than a miss: it
    linked both directions, so an unrelated regular-session bill was given a
    companion it does not have. 64 bill rows in production carried a wrong
    pointer, and both sides displayed the same "SF 8" label, so a reader could
    not tell the two apart.
    """
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        # A special session gets its own session row, because a Legislature
        # numbers its special-session files from 1 again (#746). That is exactly
        # why two different bills can share a file number, and so exactly why the
        # companion key has to say which session it means.
        special_refs = pipeline.seed_reference_data("1942025")

        # The regular-session pair, and the same numbers again in a special
        # session. The decoy is the whole point: the wrong key resolves to it.
        regular_sf = _ingest_bill(
            pipeline, refs, session, _companion_xml("SF", "7001", "HF", "7001")
        )
        special_hf = _ingest_bill(
            pipeline,
            special_refs,
            session,
            _special_session_xml("HF", "7001", "SF", "7001"),
        )
        special_sf = _ingest_bill(
            pipeline,
            special_refs,
            session,
            _special_session_xml("SF", "7001", "HF", "7001"),
        )

        assert special_hf.bill_key == "94-2025s1-HF7001"
        assert special_sf.bill_key == "94-2025s1-SF7001"
        assert regular_sf.bill_key == "94-2025-SF7001"

        session.refresh(special_hf)
        session.refresh(regular_sf)

        # The special-session bill links to its own special-session companion...
        assert special_hf.companion_bill_id == special_sf.id
        assert special_sf.companion_bill_id == special_hf.id
        # ...and the regular-session bill of the same number is left alone.
        assert regular_sf.companion_bill_id != special_hf.id

        session.rollback()


def test_merging_legislators_keeps_a_cross_chamber_authorship() -> None:
    """R2 — one person can author the same bill on both chambers' lists.

    Verified against the official record for SF 1943: Hemmingsen-Jaeger is House
    author 14 *and* Senate author 5. Two genuine rows, not a duplicate. The merge
    used to decide which rows collide using only `(bill_id, role)`, so it treated
    those two as the same row and deleted one. The rest of the real key includes
    `source_chamber`, so both survive.
    """
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        bill = _ingest_bill(
            pipeline, refs, session, _companion_xml("SF", "7100", "HF", "7100")
        )
        source = pipeline.upsert_legislator(refs, "Dupe Author", external_key="dup-1")
        target = pipeline.upsert_legislator(refs, "Dupe Author", external_key="dup-2")
        session.flush()

        # The target already has the senate-side co-authorship; the source holds
        # the house-side one. Same bill, same role, different chamber.
        session.add(
            Sponsorship(
                bill_id=bill.id,
                legislator_id=target.id,
                role=SponsorshipRole.co_author,
                source_order=5,
                source_chamber="senate",
            )
        )
        session.add(
            Sponsorship(
                bill_id=bill.id,
                legislator_id=source.id,
                role=SponsorshipRole.co_author,
                source_order=14,
                source_chamber="house",
            )
        )
        session.flush()

        pipeline._merge_legislator(source, target)

        chambers = sorted(
            row.source_chamber
            for row in session.scalars(
                select(Sponsorship).where(
                    Sponsorship.bill_id == bill.id,
                    Sponsorship.legislator_id == target.id,
                )
            )
        )
        assert chambers == ["house", "senate"], (
            "the merge destroyed a real authorship the official record shows"
        )

        session.rollback()


def test_merging_legislators_still_drops_a_true_duplicate_authorship() -> None:
    """R2, the other half — a genuinely identical row must still be dropped.

    Widening the collision key must not turn the merge into a duplicate factory.
    Two rows alike on every part of the key, including `source_chamber`, are one
    authorship and only one may survive.
    """
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        bill = _ingest_bill(
            pipeline, refs, session, _companion_xml("SF", "7200", "HF", "7200")
        )
        source = pipeline.upsert_legislator(refs, "Same Author", external_key="same-1")
        target = pipeline.upsert_legislator(refs, "Same Author", external_key="same-2")
        session.flush()
        for legislator in (target, source):
            session.add(
                Sponsorship(
                    bill_id=bill.id,
                    legislator_id=legislator.id,
                    role=SponsorshipRole.co_author,
                    source_order=3,
                    source_chamber="senate",
                )
            )
        session.flush()

        pipeline._merge_legislator(source, target)

        rows = list(
            session.scalars(
                select(Sponsorship).where(
                    Sponsorship.bill_id == bill.id,
                    Sponsorship.legislator_id == target.id,
                )
            )
        )
        assert len(rows) == 1, "the merge kept both halves of a true duplicate"

        session.rollback()


def test_database_blocks_a_second_current_service_period() -> None:
    """R3 — at most one CURRENT service period per member per session.

    `upsert_service_period` looks a row up by (legislator_id, session_id,
    is_current) and inserts when it finds none, which is only safe if something
    guarantees there is at most one. Nothing did. The index naming those three
    columns is not unique, so it read like protection without being any.
    """
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        legislator = pipeline.upsert_legislator(
            refs, "Twice Current", external_key="tc"
        )
        chamber = refs["chambers"]["house"]
        district = pipeline.upsert_district(refs, chamber, "60B")
        session.flush()

        def _period(sequence: int) -> LegislatorServicePeriod:
            return LegislatorServicePeriod(
                legislator_id=legislator.id,
                session_id=refs["session"].id,
                chamber_id=chamber.id,
                district_id=district.id,
                period_sequence=sequence,
                is_current=True,
            )

        session.add(_period(1))
        session.flush()
        session.add(_period(2))
        with pytest.raises(IntegrityError) as raised:
            session.flush()
        # Name the constraint: a bare "it raised IntegrityError" passes for any
        # reason, including a missing required column, which is exactly how the
        # first draft of this test passed while never reaching the key it exists
        # to check.
        assert "uq_legislator_service_period_one_current" in str(raised.value)

        session.rollback()


def test_database_blocks_a_duplicate_membership_with_no_role() -> None:
    """R4 — an empty role must not make two identical memberships legal.

    `UNIQUE(committee_id, legislator_id, role)` blocked nothing when `role` was
    empty, because Postgres does not consider two empty values equal. That is the
    ordinary case: most memberships carry no role. Only the two writers looking
    before they insert kept the table clean.
    """
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        legislator = pipeline.upsert_legislator(refs, "Twice Member", external_key="tm")
        committee = Committee(
            session_id=refs["session"].id,
            chamber_id=refs["chambers"]["house"].id,
            name="Duplicate Membership Test Committee",
        )
        session.add(committee)
        session.flush()

        session.add(
            CommitteeMembership(
                committee_id=committee.id, legislator_id=legislator.id, role=None
            )
        )
        session.flush()
        session.add(
            CommitteeMembership(
                committee_id=committee.id, legislator_id=legislator.id, role=None
            )
        )
        with pytest.raises(IntegrityError):
            session.flush()

        session.rollback()


def test_database_blocks_a_repeated_authorship_on_the_same_chamber_list() -> None:
    """R2's database half — the widened key must still block a true repeat.

    Two rows alike on every part of the key, chamber included, are one authorship
    listed twice. The empty committee_id used to make them legal.
    """
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        bill = _ingest_bill(
            pipeline, refs, session, _companion_xml("SF", "7300", "HF", "7300")
        )
        legislator = pipeline.upsert_legislator(
            refs, "Repeat Author", external_key="ra"
        )
        session.flush()
        for order in (1, 2):
            session.add(
                Sponsorship(
                    bill_id=bill.id,
                    legislator_id=legislator.id,
                    role=SponsorshipRole.co_author,
                    source_order=order,
                    source_chamber="senate",
                )
            )
        with pytest.raises(IntegrityError) as raised:
            session.flush()
        assert "uq_sponsorship_bill_author_role_chamber" in str(raised.value)

        session.rollback()


def test_bill_status_names_where_a_bill_was_referred() -> None:
    from alethical.pipeline.minnesota import bill_status_text

    def action(text, committee=None, description=None):
        return {
            "action_text": text,
            "committee_name": committee,
            "action_description": description,
        }

    assert (
        bill_status_text(action("Referred to", "Education Finance"))
        == "Referred to Education Finance"
    )
    assert bill_status_text(action("See", description="SF 1832")) == "See SF 1832"
    # A complete action, or a referral with no named destination, stays as written.
    assert bill_status_text(action("Third reading Passed")) == "Third reading Passed"
    assert bill_status_text(action("Referred to")) == "Referred to"
    assert bill_status_text(None) is None


def test_action_history_keeps_the_accepted_source_after_a_confirmed_removal(
    seed_database: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    with Session(get_engine()) as session:
        pipeline = MinnesotaIngestionPipeline(session)
        refs = pipeline.seed_reference_data()
        original = _refresh_payload(description="Original", authors=[])
        bill = _store_refresh_payload(
            pipeline, refs, *original, artifact_suffix="old-actions"
        )
        session.flush()
        shorter = _refresh_payload(
            description="Updated", authors=[], action_numbers=("1",)
        )
        _mock_bill_fetches(monkeypatch, [shorter, shorter])
        pipeline.ingest_bill_target(
            refs, BillTarget(chamber="House", bill_number="5002")
        )
        session.flush()
        run = session.get(IngestionRun, bill.ingestion_run_id)
        held = {
            a.action_number: str(a.source_artifact_id)
            for a in session.scalars(
                select(BillAction).where(BillAction.bill_id == bill.id)
            )
        }
        assert held[1] != held[2]
        assert run is not None and run.stats["action_source_id"] == held[1]
        session.rollback()
