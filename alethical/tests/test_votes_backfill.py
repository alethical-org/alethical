"""Unit tests for the roll-call vote backfill source parsing (#479).

Fixtures mirror the real MN House votes page and Senate journal formats so the
parser is exercised against the shapes it actually meets in production.
"""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import UTC, datetime
import json
import re
from types import SimpleNamespace

from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

import alethical.pipeline.votes as votes
from alethical.db.models import (
    Bill,
    BillAction,
    BillStats,
    Legislator,
    LegislatorStats,
    LegislativeSession,
    LegislatorServicePeriod,
    SessionType,
    VoteEvent,
    VoteRecord,
    VoteValue,
)
from alethical.db.session import get_engine
from alethical.pipeline.minnesota import MinnesotaIngestionPipeline
from alethical.pipeline.votes import (
    backup_incomplete_vote_records,
    build_legislator_index,
    leading_chamber,
    looks_like_bill_number,
    parse_house_votes,
    parse_senate_vote_from_pdf,
    parse_senate_votes_from_pdf,
    parse_senate_vote_scoped,
    parse_senate_votes_scoped,
    reconcile_saved_votes,
    repair_incomplete_vote_records,
    resolve_name,
    write_json_report,
)


def test_looks_like_bill_number_distinguishes_headings():
    assert looks_like_bill_number("H.F. NO. 2115")
    assert looks_like_bill_number("S.F. NO. 1959")
    assert not looks_like_bill_number("TO CONSIDER FIRST FOR CALENDAR")
    assert not looks_like_bill_number("TO CONSIDER FIRST FOR CALENDAR FOR THE DAY")
    assert not looks_like_bill_number("")


def test_leading_chamber_identifies_acting_body():
    # Cross-chamber mirror phrasings from the Revisor action feed.
    assert (
        leading_chamber("Senate adopted conference committee report, bill repassed")
        == "senate"
    )
    assert leading_chamber("House adopted HCC report and repassed bill") == "house"
    # A chamber's own action does not open with a chamber name.
    assert leading_chamber("Third reading Passed") is None
    assert leading_chamber("Bill was passed as amended") is None
    assert leading_chamber("Motion did not prevail") is None
    assert leading_chamber(None) is None


def _house_block(heading: str, yeas: int, nays: int, aye: str, no: str) -> str:
    return (
        '<div class="panel-content">'
        f"<H3>{heading}</H3>"
        f"<H3>{yeas} YEA and {nays} Nay</H3>"
        "<div><b>Motion to consider</b></div>"
        "<b>Date:</b> 05/11/2026</div>"
        "<b>Journal Page</b> <a>1234</a>"
        "Those who voted in the affirmative were:"
        f"<table><tr><td>{aye}</td><td></td></tr></table>"
        "Those who voted in the negative were:"
        f"<table><tr><td>{no}</td><td></td></tr></table>"
    )


def test_parse_house_votes_accepts_motion_heading_block():
    # A motion vote whose H3 heading is the motion label, not the bill number
    # (cause A2: HF3658 "Motion did not prevail" 67-61).
    html = (
        "<main>"
        + _house_block("TO CONSIDER FIRST FOR CALENDAR", 67, 61, "Smith", "Jones")
        + "</main>"
    )
    votes = parse_house_votes(html, "HF3658", "https://example/HF3658")
    assert len(votes) == 1
    assert (votes[0].yes_count, votes[0].no_count) == (67, 61)
    assert votes[0].affirmative_names == ["Smith"]
    assert votes[0].negative_names == ["Jones"]


def test_parse_house_votes_excludes_other_bill_number_block():
    # A block explicitly headed by a *different* bill number is not this bill's.
    html = (
        "<main>"
        + _house_block("TO CONSIDER FIRST FOR CALENDAR", 67, 61, "Smith", "Jones")
        + _house_block("H.F. NO. 9999", 12, 3, "Other", "Person")
        + "</main>"
    )
    votes = parse_house_votes(html, "HF3658", "https://example/HF3658")
    tallies = {(v.yes_count, v.no_count) for v in votes}
    assert (67, 61) in tallies
    assert (12, 3) not in tallies


SENATE_DAY_JOURNAL = """\
4653

JOURNAL OF THE SENATE

S.F. No. 9999 was read the third time.
The question was taken on the passage of the bill.
The roll was called, and there were yeas 41 and nays 26 as follows:
Those who voted in the affirmative were:
Aardvark
Those who voted in the negative were:
Zylstra
So the bill passed.

H.F. No. 3615 was read the third time.
The question was taken on the passage of the bill.
The roll was called, and there were yeas 41 and nays 26 as follows:
Those who voted in the affirmative were:
Abeler
Anderson
Boldon
Those who voted in the negative were:
Bahr
Drazkowski
So the bill passed and its title was agreed to.
"""


def test_parse_senate_vote_scoped_picks_correct_bill():
    # A full-day journal holds many roll calls; the same tally (41-26) appears
    # for two bills. The scoped parser must return the one for H.F. 3615
    # (cause B: journal_page NULL, recovered via the day journal).
    parsed = parse_senate_vote_scoped(
        SENATE_DAY_JOURNAL,
        "HF",
        3615,
        41,
        26,
        "https://example/journal.pdf",
    )
    assert parsed is not None
    assert (parsed.yes_count, parsed.no_count) == (41, 26)
    assert parsed.affirmative_names == ["Abeler", "Anderson", "Boldon"]
    assert parsed.negative_names == ["Bahr", "Drazkowski"]


def test_parse_senate_vote_motion_prefers_question_line():
    # The motion must name what *this* vote decided, not quote the prior vote's
    # outcome ("The motion did not prevail.") that sits just above it.
    text = (
        "The motion did not prevail.\n"
        "The question was taken on the final passage of S.F. No. 856, as amended.\n"
        "The roll was called, and there were yeas 60 and nays 7 as follows:\n"
        "Those who voted in the affirmative were:\n"
        "Abeler\n"
        "Those who voted in the negative were:\n"
        "Bahr\n"
        "So the bill passed.\n"
    )
    parsed = parse_senate_vote_from_pdf(text, 60, 7, "4654", "https://example/j.pdf")
    assert parsed is not None
    assert parsed.motion_text == "Final passage of S.F. No. 856, as amended"


def test_parse_senate_votes_reads_corrected_tally_without_old_count():
    text = (
        "The question was taken on the final passage of S.F. No. 856.\n"
        "The roll was called, and there were yeas 59 and nays 8 as follows:\n"
        "Those who voted in the affirmative were:\n"
        "Abeler\n"
        "Those who voted in the negative were:\n"
        "Bahr\n"
        "So the bill passed.\n"
    )

    parsed = parse_senate_votes_from_pdf(text, "4654", "https://example/journal.pdf")

    assert len(parsed) == 1
    assert (parsed[0].yes_count, parsed[0].no_count) == (59, 8)
    assert parsed[0].affirmative_names == ["Abeler"]
    assert parsed[0].negative_names == ["Bahr"]


def test_parse_senate_vote_scoped_returns_none_when_bill_absent():
    parsed = parse_senate_vote_scoped(
        SENATE_DAY_JOURNAL,
        "SF",
        1234,
        41,
        26,
        "https://example/journal.pdf",
    )
    assert parsed is None


def test_unanimous_senate_roll_call_stops_at_its_own_end():
    # A unanimous roll call prints no negative list. The yes list must end where
    # the roll call ends, not run on into the next roll call's names (61 yeas
    # once read as 124 names, so every such vote was refused as incomplete).
    text = (
        "S.F. No. 1075 was read the third time and placed on its final passage.\n"
        "The question was taken on the passage of the bill.\n"
        "The roll was called, and there were yeas 2 and nays 0 as follows:\n"
        "Those who voted in the affirmative were:\n"
        "Abeler\nAnderson\n"
        "So the bill passed and its title was agreed to.\n"
        "RECESS\n"
        "REPORTS OF COMMITTEES\n"
        "H.F. No. 99 was read the third time and placed on its final passage.\n"
        "The roll was called, and there were yeas 1 and nays 1 as follows:\n"
        "Those who voted in the affirmative were:\n"
        "Boldon\n"
        "Those who voted in the negative were:\n"
        "Bahr\n"
        "So the bill passed.\n"
    )
    parsed = parse_senate_votes_from_pdf(text, "100", "https://example/j.pdf")
    assert [(v.yes_count, v.no_count) for v in parsed] == [(2, 0), (1, 1)]
    assert parsed[0].affirmative_names == ["Abeler", "Anderson"]
    assert parsed[0].negative_names == []
    assert parsed[1].affirmative_names == ["Boldon"]
    assert parsed[1].negative_names == ["Bahr"]

    # Same tally twice on one page: reading by bill returns only this bill's.
    scoped = parse_senate_votes_scoped(
        text.replace("yeas 1 and nays 1", "yeas 2 and nays 0").replace(
            "Boldon\nThose who voted in the negative were:\nBahr\n",
            "Cwodzinski\nDibble\n",
        ),
        "SF",
        1075,
        "https://example/j.pdf",
    )
    assert [v.affirmative_names for v in scoped] == [["Abeler", "Anderson"]]


def test_build_legislator_index_includes_departed_session_members(
    seed_database: None,
) -> None:
    # Roll calls are historical: a member who served this session and then
    # departed (is_current=False) still cast votes and must resolve. The index
    # is scoped by session, not is_current (cause C: Hortman/Vang Her/Schomacker).
    with Session(get_engine()) as db:
        pipeline = MinnesotaIngestionPipeline(db)
        refs = pipeline.seed_reference_data()
        house = refs["chambers"]["house"]
        session = LegislativeSession(
            jurisdiction_id=refs["jurisdiction"].id,
            slug=f"test-{uuid.uuid4().hex[:12]}",
            session_number=99,
            session_type=SessionType.regular,
            year_start=2099,
            year_end=2100,
            name="Vote index test session",
            is_current=False,
        )
        db.add(session)
        db.flush()

        for full_name, district_code, is_current in [
            ("Ada Current", "10A", True),
            ("Bo Departed", "11A", False),
        ]:
            district = pipeline.upsert_district(refs, house, district_code)
            legislator = Legislator(
                jurisdiction_id=refs["jurisdiction"].id,
                slug=f"{full_name.lower().replace(' ', '-')}-{uuid.uuid4().hex[:6]}",
                external_key=f"key-{uuid.uuid4().hex}",
                full_name=full_name,
                sort_name=f"{full_name.split()[1]}, {full_name.split()[0]}",
            )
            db.add(legislator)
            db.flush()
            db.add(
                LegislatorServicePeriod(
                    legislator_id=legislator.id,
                    session_id=session.id,
                    chamber_id=house.id,
                    district_id=district.id,
                    period_sequence=1,
                    is_current=is_current,
                )
            )
        db.flush()

        index = build_legislator_index(db, house.id, session.id)
        # The departed member resolves just like the current one.
        assert resolve_name("Departed", index) is not None
        assert resolve_name("Current", index) is not None


def test_special_session_votes_resolve_members_of_the_same_legislature(
    seed_database: None,
) -> None:
    # Production records service once per Legislature, on its regular session.
    # A special session's roll calls must resolve to those members, or every one
    # of them is refused and the special-session sweep never finishes.
    with Session(get_engine()) as db:
        pipeline = MinnesotaIngestionPipeline(db)
        refs = pipeline.seed_reference_data()
        house = refs["chambers"]["house"]
        number = 500 + uuid.uuid4().int % 400
        sessions = {}
        for kind in (SessionType.regular, SessionType.special):
            sessions[kind] = LegislativeSession(
                jurisdiction_id=refs["jurisdiction"].id,
                slug=f"test-{kind.value}-{uuid.uuid4().hex[:10]}",
                session_number=number,
                session_type=kind,
                year_start=2099,
                year_end=2100,
                name=f"Index test {kind.value}",
                is_current=False,
            )
            db.add(sessions[kind])
        other = LegislativeSession(
            jurisdiction_id=refs["jurisdiction"].id,
            slug=f"test-other-{uuid.uuid4().hex[:10]}",
            session_number=number + 1,
            session_type=SessionType.regular,
            year_start=2101,
            year_end=2102,
            name="Index test next Legislature",
            is_current=False,
        )
        db.add(other)
        db.flush()
        for full_name, session, code in (
            ("Ada Member", sessions[SessionType.regular], "10A"),
            ("Cy Later", other, "11A"),
        ):
            legislator = Legislator(
                jurisdiction_id=refs["jurisdiction"].id,
                slug=f"{full_name.lower().replace(' ', '-')}-{uuid.uuid4().hex[:6]}",
                external_key=f"key-{uuid.uuid4().hex}",
                full_name=full_name,
                sort_name=f"{full_name.split()[1]}, {full_name.split()[0]}",
            )
            db.add(legislator)
            db.flush()
            db.add(
                LegislatorServicePeriod(
                    legislator_id=legislator.id,
                    session_id=session.id,
                    chamber_id=house.id,
                    district_id=pipeline.upsert_district(refs, house, code).id,
                    period_sequence=1,
                    is_current=False,
                )
            )
        db.flush()

        index = build_legislator_index(db, house.id, sessions[SessionType.special].id)
        assert resolve_name("Member", index) is not None
        # Only the same Legislature: a later Legislature's member never resolves.
        assert resolve_name("Later", index) is None
        db.rollback()


def test_official_house_initials_resolve_same_first_initial_members(
    seed_database: None,
) -> None:
    with Session(get_engine()) as db:
        pipeline = MinnesotaIngestionPipeline(db)
        refs = pipeline.seed_reference_data()
        house = refs["chambers"]["house"]

        expected: dict[str, str] = {}
        for full_name, sort_name, district_code in [
            ("Paul Anderson", "Anderson, P. H.", "12A"),
            ("Patti Anderson", "Anderson, P. E.", "33A"),
            ("Liz Lee", "Lee, K.", "67A"),
        ]:
            legislator = Legislator(
                jurisdiction_id=refs["jurisdiction"].id,
                slug=f"{full_name.lower().replace(' ', '-')}-{uuid.uuid4().hex[:6]}",
                external_key=f"key-{uuid.uuid4().hex}",
                full_name=full_name,
                sort_name=sort_name,
            )
            db.add(legislator)
            db.flush()
            expected[sort_name] = str(legislator.id)
            district = pipeline.upsert_district(refs, house, district_code)
            db.add(
                LegislatorServicePeriod(
                    legislator_id=legislator.id,
                    session_id=refs["session"].id,
                    chamber_id=house.id,
                    district_id=district.id,
                    period_sequence=1,
                    is_current=True,
                )
            )
        db.flush()

        index = build_legislator_index(db, house.id, refs["session"].id)

        assert (
            str(resolve_name("Anderson, P. H.", index).id)
            == expected["Anderson, P. H."]
        )
        assert (
            str(resolve_name("Anderson, P. E.", index).id)
            == expected["Anderson, P. E."]
        )
        assert str(resolve_name("Lee, K.", index).id) == expected["Lee, K."]


def _vote_reconciliation_fixture(
    db: Session,
) -> tuple[Bill, BillAction, list[Legislator]]:
    pipeline = MinnesotaIngestionPipeline(db)
    refs = pipeline.seed_reference_data()
    house = refs["chambers"]["house"]
    file_number = 100_000 + uuid.uuid4().int % 900_000
    bill = Bill(
        session_id=refs["session"].id,
        chamber_id=house.id,
        bill_key=f"94-2025-HF{file_number}",
        file_type="HF",
        file_number=file_number,
        title="Vote correction test bill",
    )
    db.add(bill)
    db.flush()
    action = BillAction(
        bill_id=bill.id,
        chamber_id=house.id,
        action_number=10,
        action_text="Bill was passed",
        action_at=datetime(2026, 5, 11, tzinfo=UTC),
        journal_page="1234",
        roll_call_text="2-1",
    )
    db.add(action)
    db.flush()

    legislators: list[Legislator] = []
    unique = uuid.uuid4().hex[:8]
    for index, (first, last) in enumerate(
        (("Ada", "Able"), ("Bo", "Baker"), ("Cy", "Corrected")), start=1
    ):
        name = f"{first} {last}{unique}"
        district = pipeline.upsert_district(refs, house, f"{70 + index}A")
        legislator = Legislator(
            jurisdiction_id=refs["jurisdiction"].id,
            slug=f"{name.lower().replace(' ', '-')}-{uuid.uuid4().hex[:6]}",
            external_key=f"vote-correction-{uuid.uuid4().hex}",
            full_name=name,
            sort_name=f"{name.split()[1]}, {name.split()[0]}",
        )
        db.add(legislator)
        db.flush()
        db.add(
            LegislatorServicePeriod(
                legislator_id=legislator.id,
                session_id=refs["session"].id,
                chamber_id=house.id,
                district_id=district.id,
                period_sequence=1,
                is_current=True,
            )
        )
        legislators.append(legislator)

    event = VoteEvent(
        bill_id=bill.id,
        bill_action_id=action.id,
        chamber_id=house.id,
        motion_text="Old motion",
        result_text="Old result",
        occurred_at=datetime(2026, 5, 10, tzinfo=UTC),
        official_url="https://example.test/old",
        yes_count=2,
        no_count=1,
    )
    db.add(event)
    db.flush()
    db.add_all(
        [
            VoteRecord(
                vote_event_id=event.id,
                legislator_id=legislators[0].id,
                vote_value=VoteValue.yes,
                sort_order=1,
            ),
            VoteRecord(
                vote_event_id=event.id,
                legislator_id=legislators[1].id,
                vote_value=VoteValue.yes,
                sort_order=2,
            ),
            VoteRecord(
                vote_event_id=event.id,
                legislator_id=legislators[2].id,
                vote_value=VoteValue.no,
                sort_order=3,
            ),
        ]
    )
    db.add(BillStats(bill_id=bill.id, vote_event_count=1))
    for legislator in legislators:
        db.add(
            LegislatorStats(
                legislator_id=legislator.id,
                session_id=refs["session"].id,
                vote_record_count=1,
            )
        )
    db.commit()
    return bill, action, legislators


def _corrected_house_vote_html(bill_number: int = 9001, suffix: str = "") -> str:
    return (
        "<main>"
        '<div class="panel-content">'
        f"<H3>H.F. NO. {bill_number}</H3>"
        "<H3>2 YEA and 1 Nay</H3>"
        "<div><b>Final passage</b></div>"
        "<b>Date:</b> 05/11/2026</div>"
        "<b>Journal Page</b> <a>1234</a>"
        "Those who voted in the affirmative were:"
        f"<table><tr><td>Able{suffix}</td><td></td></tr>"
        f"<tr><td>Corrected{suffix}</td><td></td></tr></table>"
        "Those who voted in the negative were:"
        f"<table><tr><td>Baker{suffix}</td><td></td></tr></table>"
        "</main>"
    )


class _StaticSourceSession:
    def __init__(self, text: str) -> None:
        self.text = text
        self.urls: list[str] = []

    def get(self, url: str, **_kwargs):  # noqa: ANN201
        self.urls.append(url)
        return SimpleNamespace(
            text=self.text,
            content=self.text.encode(),
            encoding="utf-8",
            apparent_encoding="utf-8",
            headers={"Content-Type": "text/html; charset=utf-8"},
            raise_for_status=lambda: None,
        )


def _fixture_vote_html(bill: Bill, legislators: list[Legislator]) -> str:
    suffix = legislators[0].full_name.removeprefix("Ada Able")
    return _corrected_house_vote_html(bill.file_number, suffix)


@pytest.fixture
def isolated_votes(seed_database):
    # The importer commits between actions. Roll back the outer transaction
    # when the connection closes so later tests still start with an empty term.
    with get_engine().connect() as connection:
        connection.begin()
        with Session(connection, join_transaction_mode="create_savepoint") as session:
            yield session


@pytest.mark.parametrize("first_members", [0, 2])
def test_missing_95th_votes_wait_for_complete_membership_and_recover(
    isolated_votes: Session, monkeypatch: pytest.MonkeyPatch, first_members: int
) -> None:
    with isolated_votes as db:
        bill, action, legislators = _vote_reconciliation_fixture(db)
        refs = MinnesotaIngestionPipeline(db).seed_reference_data("0952027")
        session_id = refs["session"].id
        bill.session_id = session_id
        bill.bill_key = f"95-2027-HF{bill.file_number}"
        action.action_at = datetime(2027, 1, 14, tzinfo=UTC)
        event = db.scalar(
            select(VoteEvent).where(VoteEvent.bill_action_id == action.id)
        )
        assert event is not None
        db.query(VoteRecord).filter(VoteRecord.vote_event_id == event.id).delete()
        db.delete(event)
        bill_stats = db.scalar(select(BillStats).where(BillStats.bill_id == bill.id))
        assert bill_stats is not None
        bill_stats.vote_event_count = 0
        member_stats = LegislatorStats(
            legislator_id=legislators[0].id, session_id=session_id, vote_record_count=0
        )
        db.add(member_stats)
        db.commit()

        url = f"https://www.house.mn.gov/votes/Details?BillNumber=HF{bill.file_number}&SessionKey=306"
        html = _fixture_vote_html(bill, legislators).replace("05/11/2026", "01/14/2027")
        responses = {
            votes.HOUSE_VOTE_SESSIONS_URL: '<a href="/Votes/Summary/306">2027 - 2028 Regular Session</a>',
            url: html,
        }
        requests = []

        def read(url, **_kwargs):
            requests.append(url)
            return responses[url]

        monkeypatch.setattr(votes, "get_text", read)

        def run(*, dry_run=False):
            return votes.backfill_votes(
                db,
                limit=None,
                dry_run=dry_run,
                only_missing=True,
                bill=f"HF{bill.file_number}",
            )

        def add_service(legislator):
            earlier = db.scalar(
                select(LegislatorServicePeriod).where(
                    LegislatorServicePeriod.legislator_id == legislator.id
                )
            )
            db.add(
                LegislatorServicePeriod(
                    legislator_id=legislator.id,
                    session_id=session_id,
                    chamber_id=bill.chamber_id,
                    district_id=earlier.district_id,
                    period_sequence=1,
                    is_current=True,
                )
            )

        for member in legislators[:first_members]:
            add_service(member)
        db.commit()
        for preview in (False, True):
            stats = run(dry_run=preview)
            assert (stats.events_created, stats.records_created) == (0, 0)
            assert stats.actions_seen == stats.ambiguous_or_missing_names == 1
            assert (
                db.scalar(
                    select(VoteEvent).where(VoteEvent.bill_action_id == action.id)
                )
                is None
            )
            assert bill_stats.vote_event_count == 0

        for member in legislators[first_members:]:
            add_service(member)
        db.commit()
        # A complete roster does not make a truncated official member list safe.
        responses[url] = html.replace(
            f"<td>{legislators[2].full_name.split()[-1]}</td>", "<td></td>"
        )
        truncated = run()
        assert truncated.ambiguous_or_missing_names == 1
        assert truncated.events_created == 0
        assert (
            db.scalar(select(VoteEvent).where(VoteEvent.bill_action_id == action.id))
            is None
        )

        responses[url] = html
        preview = run(dry_run=True)
        assert (preview.events_created, preview.records_created) == (1, 3)
        assert (
            db.scalar(select(VoteEvent).where(VoteEvent.bill_action_id == action.id))
            is None
        )

        replace_records = votes._replace_vote_records

        def interrupted(db, event, records, **options):
            replace_records(db, event, records[:2], **options)
            db.flush()
            raise RuntimeError("write interrupted")

        with monkeypatch.context() as fault:
            fault.setattr(votes, "_replace_vote_records", interrupted)
            failed = run()
        assert failed.write_errors == 1
        assert failed.events_created == failed.records_created == 0
        assert (
            db.scalar(select(VoteEvent).where(VoteEvent.bill_action_id == action.id))
            is None
        )
        assert bill_stats.vote_event_count == 0

        saved = run()
        assert (saved.events_created, saved.records_created) == (1, 3)
        event = db.scalar(
            select(VoteEvent).where(VoteEvent.bill_action_id == action.id)
        )
        assert event is not None
        assert (event.yes_count, event.no_count, event.occurred_at) == (
            2,
            1,
            action.action_at,
        )
        assert event.official_url == url
        assert [
            (r.legislator_id, r.vote_value)
            for r in db.scalars(
                select(VoteRecord)
                .where(VoteRecord.vote_event_id == event.id)
                .order_by(VoteRecord.sort_order)
            )
        ] == [
            (legislators[0].id, VoteValue.yes),
            (legislators[2].id, VoteValue.yes),
            (legislators[1].id, VoteValue.no),
        ]
        assert bill_stats.vote_event_count == 1
        assert member_stats.vote_record_count == 1
        assert run().actions_seen == 0
        assert requests == [votes.HOUSE_VOTE_SESSIONS_URL, url] * 6


def test_rechecking_historical_vote_keeps_a_saved_abstention(
    isolated_votes: Session,
) -> None:
    with isolated_votes as db:
        bill, action, legislators = _vote_reconciliation_fixture(db)
        event = db.scalar(
            select(VoteEvent).where(VoteEvent.bill_action_id == action.id)
        )
        assert event is not None
        extra = db.scalar(
            select(Legislator)
            .where(Legislator.id.not_in([member.id for member in legislators]))
            .limit(1)
        )
        assert extra is not None
        abstention = VoteRecord(
            vote_event_id=event.id,
            legislator_id=extra.id,
            vote_value=VoteValue.abstain,
            sort_order=4,
        )
        db.add(abstention)
        db.commit()
        old_event_id, abstention_id = event.id, abstention.id

        html = _fixture_vote_html(bill, legislators).replace(
            "<a>1234</a>", "<a>1235</a>"
        )
        incomplete = html.replace(
            f"<td>{legislators[2].full_name.split()[-1]}</td>", "<td></td>"
        )
        for body, accepted in ((incomplete, False), (html, True)):
            stats = votes.backfill_votes(
                db,
                limit=None,
                dry_run=False,
                bill=f"HF{bill.file_number}",
                source_session=_StaticSourceSession(body),
            )
            assert stats.events_created == int(accepted)
            assert stats.ambiguous_or_missing_names == int(not accepted)
            event = db.scalar(
                select(VoteEvent).where(VoteEvent.bill_action_id == action.id)
            )
            assert event is not None and event.id == old_event_id
            saved = db.get(VoteRecord, abstention_id)
            assert saved is not None and saved.vote_value == VoteValue.abstain
            assert len(event.records) == 4
        event.motion_text = "Stale wording"
        db.commit()
        for outcome in ("updated", "unchanged"):
            report = reconcile_saved_votes(
                db,
                bill_keys=[bill.bill_key],
                dry_run=False,
                source_session=_StaticSourceSession(html),
            )
            assert len(getattr(report, outcome)) == 1, report
            assert db.get(VoteRecord, abstention_id) is not None
            assert len(event.records) == 4


def test_reconciliation_replaces_changed_event_and_member_votes_together(
    seed_database: None,
) -> None:
    with Session(get_engine()) as db:
        bill, action, legislators = _vote_reconciliation_fixture(db)
        source = _StaticSourceSession(_fixture_vote_html(bill, legislators))

        report = reconcile_saved_votes(
            db,
            bill_keys=[bill.bill_key],
            dry_run=False,
            source_session=source,
        )

        assert [item.bill_key for item in report.updated] == [bill.bill_key], report
        assert not report.unchanged
        assert not report.rejected
        assert not report.failed
        event = db.scalar(
            select(VoteEvent).where(VoteEvent.bill_action_id == action.id)
        )
        assert event is not None
        assert event.motion_text == "Final passage"
        assert event.result_text == action.action_text
        assert event.occurred_at == datetime(2026, 5, 11, tzinfo=UTC)
        assert event.official_url and "house.mn.gov/votes/Details" in event.official_url
        records = db.scalars(
            select(VoteRecord)
            .where(VoteRecord.vote_event_id == event.id)
            .order_by(VoteRecord.sort_order)
        ).all()
        assert [(row.legislator_id, row.vote_value) for row in records] == [
            (legislators[0].id, VoteValue.yes),
            (legislators[2].id, VoteValue.yes),
            (legislators[1].id, VoteValue.no),
        ]


def test_incomplete_vote_repair_only_adds_proven_missing_records(
    seed_database: None,
) -> None:
    with Session(get_engine()) as db:
        bill, action, legislators = _vote_reconciliation_fixture(db)
        event = db.scalar(
            select(VoteEvent).where(VoteEvent.bill_action_id == action.id)
        )
        assert event is not None
        records = {
            row.legislator_id: row
            for row in db.scalars(
                select(VoteRecord).where(VoteRecord.vote_event_id == event.id)
            ).all()
        }
        records[legislators[1].id].vote_value = VoteValue.no
        db.delete(records[legislators[2].id])
        corrected_stats = db.scalar(
            select(LegislatorStats).where(
                LegislatorStats.legislator_id == legislators[2].id,
                LegislatorStats.session_id == bill.session_id,
            )
        )
        assert corrected_stats is not None
        corrected_stats.vote_record_count = 0
        db.commit()
        source = _StaticSourceSession(_fixture_vote_html(bill, legislators))

        excluded = repair_incomplete_vote_records(
            db,
            dry_run=True,
            allowed_legislator_ids=set(),
            source_session=source,
            event_ids=[event.id],
        )
        assert excluded.records_added == 0
        assert not excluded.updated

        preview = repair_incomplete_vote_records(
            db,
            dry_run=True,
            allowed_legislator_ids={legislators[2].id},
            source_session=source,
            event_ids=[event.id],
        )

        assert len(preview.updated) == 1
        assert preview.records_added == 1
        assert (
            db.scalar(
                select(func.count())
                .select_from(VoteRecord)
                .where(VoteRecord.vote_event_id == event.id)
            )
            == 2
        )
        backup = backup_incomplete_vote_records(db, event_ids=[event.id])
        assert backup["max_missing"] == 4
        assert len(backup["events"]) == 1
        assert len(backup["events"][0]["event"]["records"]) == 2

        applied = repair_incomplete_vote_records(
            db,
            dry_run=False,
            allowed_legislator_ids={legislators[2].id},
            source_session=source,
            event_ids=[event.id],
        )

        assert len(applied.updated) == 1
        assert applied.records_added == 1
        assert not applied.rejected
        assert not applied.failed
        db.refresh(event)
        assert event.motion_text == "Old motion"
        assert event.official_url == "https://example.test/old"
        repaired_records = db.scalars(
            select(VoteRecord)
            .where(VoteRecord.vote_event_id == event.id)
            .order_by(VoteRecord.sort_order)
        ).all()
        assert {row.legislator_id: row.vote_value for row in repaired_records} == {
            legislators[0].id: VoteValue.yes,
            legislators[2].id: VoteValue.yes,
            legislators[1].id: VoteValue.no,
        }
        db.refresh(corrected_stats)
        assert corrected_stats.vote_record_count == 1

        repeated = repair_incomplete_vote_records(
            db,
            dry_run=False,
            allowed_legislator_ids={legislators[2].id},
            source_session=source,
            event_ids=[event.id],
        )
        assert repeated.records_added == 0
        assert not repeated.updated


def test_incomplete_vote_repair_refuses_conflicting_saved_vote(
    seed_database: None,
) -> None:
    with Session(get_engine()) as db:
        bill, action, legislators = _vote_reconciliation_fixture(db)
        event = db.scalar(
            select(VoteEvent).where(VoteEvent.bill_action_id == action.id)
        )
        assert event is not None
        missing = db.scalar(
            select(VoteRecord).where(
                VoteRecord.vote_event_id == event.id,
                VoteRecord.legislator_id == legislators[2].id,
            )
        )
        assert missing is not None
        db.delete(missing)
        db.commit()

        report = repair_incomplete_vote_records(
            db,
            dry_run=False,
            allowed_legislator_ids={legislators[2].id},
            source_session=_StaticSourceSession(_fixture_vote_html(bill, legislators)),
            event_ids=[event.id],
        )

        assert not report.updated
        assert report.records_added == 0
        assert len(report.rejected) == 1
        assert "conflicts" in (report.rejected[0].reason or "")
        assert (
            db.scalar(
                select(func.count())
                .select_from(VoteRecord)
                .where(VoteRecord.vote_event_id == event.id)
            )
            == 2
        )


def test_incomplete_vote_repair_ignores_large_gaps(
    seed_database: None,
) -> None:
    with Session(get_engine()) as db:
        bill, action, _legislators = _vote_reconciliation_fixture(db)
        event = db.scalar(
            select(VoteEvent).where(VoteEvent.bill_action_id == action.id)
        )
        assert event is not None
        db.query(VoteRecord).filter(VoteRecord.vote_event_id == event.id).delete()
        db.commit()
        source = _StaticSourceSession("")

        report = repair_incomplete_vote_records(
            db,
            dry_run=False,
            allowed_legislator_ids=set(),
            source_session=source,
            max_missing=2,
            event_ids=[event.id],
        )

        assert not report.updated
        assert not report.rejected
        assert not report.failed
        assert source.urls == []


def test_house_roll_call_with_another_tally_goes_to_review_not_saved(
    seed_database: None,
) -> None:
    # The House page's only roll call on the action's journal page says 1-2; the
    # action says 2-1. It may be a later count correction or another roll call on
    # the bill (an amendment): neither can be told apart here, so nothing is
    # saved and the saved roll call stays for review.
    with Session(get_engine()) as db:
        bill, action, legislators = _vote_reconciliation_fixture(db)
        suffix = legislators[0].full_name.removeprefix("Ada Able")
        html = _fixture_vote_html(bill, legislators).replace(
            "<H3>2 YEA and 1 Nay</H3>", "<H3>1 YEA and 2 Nay</H3>"
        )
        html = html.replace(
            f"<tr><td>Corrected{suffix}</td><td></td></tr>", ""
        ).replace(
            f"<table><tr><td>Baker{suffix}</td><td></td></tr></table>",
            f"<table><tr><td>Baker{suffix}</td><td></td></tr>"
            f"<tr><td>Corrected{suffix}</td><td></td></tr></table>",
        )

        report = reconcile_saved_votes(
            db,
            bill_keys=[bill.bill_key],
            dry_run=False,
            source_session=_StaticSourceSession(html),
        )

        assert not report.updated
        assert [(item.bill_key, item.reason) for item in report.rejected] == [
            (bill.bill_key, "official roll call did not match uniquely")
        ]
        event = db.scalar(
            select(VoteEvent).where(VoteEvent.bill_action_id == action.id)
        )
        assert event is not None
        assert (event.yes_count, event.no_count, event.motion_text) == (
            2,
            1,
            "Old motion",
        )
        db.rollback()


def test_targeted_reconciliation_fills_a_new_roll_call_and_refreshes_counts(
    seed_database: None,
) -> None:
    with Session(get_engine()) as db:
        bill, action, legislators = _vote_reconciliation_fixture(db)
        event = db.scalar(
            select(VoteEvent).where(VoteEvent.bill_action_id == action.id)
        )
        assert event is not None
        db.query(VoteRecord).filter(VoteRecord.vote_event_id == event.id).delete()
        db.delete(event)
        db.scalar(
            select(BillStats).where(BillStats.bill_id == bill.id)
        ).vote_event_count = 0
        for legislator in legislators:
            db.scalar(
                select(LegislatorStats).where(
                    LegislatorStats.legislator_id == legislator.id,
                    LegislatorStats.session_id == bill.session_id,
                )
            ).vote_record_count = 0
        db.commit()

        report = reconcile_saved_votes(
            db,
            bill_keys=[bill.bill_key],
            dry_run=False,
            source_session=_StaticSourceSession(_fixture_vote_html(bill, legislators)),
        )

        assert [item.bill_key for item in report.updated] == [bill.bill_key], report
        created = db.scalar(
            select(VoteEvent).where(VoteEvent.bill_action_id == action.id)
        )
        assert created is not None
        assert (
            db.scalar(
                select(BillStats).where(BillStats.bill_id == bill.id)
            ).vote_event_count
            == 1
        )
        assert all(
            db.scalar(
                select(LegislatorStats).where(
                    LegislatorStats.legislator_id == legislator.id,
                    LegislatorStats.session_id == bill.session_id,
                )
            ).vote_record_count
            == 1
            for legislator in legislators
        )


def test_targeted_reconciliation_accepts_confirmed_action_removal(
    seed_database: None,
) -> None:
    with Session(get_engine()) as db:
        bill, action, _legislators = _vote_reconciliation_fixture(db)
        event = db.scalar(
            select(VoteEvent).where(VoteEvent.bill_action_id == action.id)
        )
        assert event is not None
        event.bill_action_id = None
        db.flush()
        db.delete(action)
        db.commit()

        report = reconcile_saved_votes(
            db,
            bill_keys=[bill.bill_key],
            dry_run=False,
            source_session=_StaticSourceSession(""),
        )

        assert [item.bill_key for item in report.unchanged] == [bill.bill_key]
        assert report.unchanged[0].reason == "no current roll-call action"
        assert db.get(VoteEvent, event.id) is not None


def test_reconciliation_rejects_duplicate_events_for_one_action(
    seed_database: None,
) -> None:
    with Session(get_engine()) as db:
        bill, action, legislators = _vote_reconciliation_fixture(db)
        db.add(
            VoteEvent(
                bill_id=bill.id,
                bill_action_id=action.id,
                chamber_id=action.chamber_id,
                result_text="Duplicate",
                yes_count=2,
                no_count=1,
            )
        )
        db.commit()

        report = reconcile_saved_votes(
            db,
            bill_keys=[bill.bill_key],
            dry_run=False,
            source_session=_StaticSourceSession(_fixture_vote_html(bill, legislators)),
        )

        assert len(report.rejected) == 1
        assert report.rejected[0].reason == "bill action has 2 saved roll calls"


def test_reconciliation_writes_nothing_when_every_saved_fact_matches(
    seed_database: None,
) -> None:
    with Session(get_engine()) as db:
        bill, action, legislators = _vote_reconciliation_fixture(db)
        source = _StaticSourceSession(_fixture_vote_html(bill, legislators))
        first = reconcile_saved_votes(
            db, bill_keys=[bill.bill_key], dry_run=False, source_session=source
        )
        event = db.scalar(
            select(VoteEvent).where(VoteEvent.bill_action_id == action.id)
        )
        assert event is not None
        event_updated_at = event.updated_at
        record_ids = tuple(
            db.scalars(
                select(VoteRecord.id)
                .where(VoteRecord.vote_event_id == event.id)
                .order_by(VoteRecord.sort_order)
            ).all()
        )

        second = reconcile_saved_votes(
            db, bill_keys=[bill.bill_key], dry_run=False, source_session=source
        )

        assert len(first.updated) == 1
        assert [item.bill_key for item in second.unchanged] == [bill.bill_key]
        db.refresh(event)
        assert event.updated_at == event_updated_at
        assert (
            tuple(
                db.scalars(
                    select(VoteRecord.id)
                    .where(VoteRecord.vote_event_id == event.id)
                    .order_by(VoteRecord.sort_order)
                ).all()
            )
            == record_ids
        )


@pytest.mark.parametrize(
    "source_change",
    [
        lambda html: html.replace(
            re.search(r"<tr><td>Corrected[^<]*</td><td></td></tr>", html).group(0),
            "",
        ),
        lambda html: html.replace("Corrected", "Unknown Person"),
        lambda html: html.replace(
            re.search(r"<tr><td>Corrected([^<]*)</td><td></td></tr>", html).group(0),
            re.search(r"<tr><td>Able([^<]*)</td><td></td></tr>", html).group(0),
        ),
    ],
)
def test_reconciliation_rejects_incomplete_unresolved_or_duplicate_member_lists(
    seed_database: None,
    source_change,
) -> None:
    with Session(get_engine()) as db:
        bill, action, legislators = _vote_reconciliation_fixture(db)
        html = source_change(_fixture_vote_html(bill, legislators))
        before_event = db.scalar(
            select(VoteEvent).where(VoteEvent.bill_action_id == action.id)
        )
        assert before_event is not None
        before_motion = before_event.motion_text
        before_records = tuple(
            db.scalars(
                select(VoteRecord.id)
                .where(VoteRecord.vote_event_id == before_event.id)
                .order_by(VoteRecord.sort_order)
            ).all()
        )

        report = reconcile_saved_votes(
            db,
            bill_keys=[bill.bill_key],
            dry_run=False,
            source_session=_StaticSourceSession(html),
        )

        assert [item.bill_key for item in report.rejected] == [bill.bill_key]
        db.refresh(before_event)
        assert before_event.motion_text == before_motion
        assert (
            tuple(
                db.scalars(
                    select(VoteRecord.id)
                    .where(VoteRecord.vote_event_id == before_event.id)
                    .order_by(VoteRecord.sort_order)
                ).all()
            )
            == before_records
        )


def test_reconciliation_rolls_back_event_when_member_replace_fails(
    seed_database: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with Session(get_engine()) as db:
        bill, action, legislators = _vote_reconciliation_fixture(db)
        event = db.scalar(
            select(VoteEvent).where(VoteEvent.bill_action_id == action.id)
        )
        assert event is not None
        old_motion = event.motion_text
        old_records = tuple(
            db.scalars(
                select(VoteRecord.id).where(VoteRecord.vote_event_id == event.id)
            ).all()
        )

        def fail_after_event_update(*_args, **_kwargs):  # noqa: ANN202
            raise RuntimeError("forced member write failure")

        monkeypatch.setattr(
            "alethical.pipeline.votes._replace_vote_records", fail_after_event_update
        )
        report = reconcile_saved_votes(
            db,
            bill_keys=[bill.bill_key],
            dry_run=False,
            source_session=_StaticSourceSession(_fixture_vote_html(bill, legislators)),
        )

        assert [item.bill_key for item in report.failed] == [bill.bill_key]
        db.expire_all()
        restored = db.get(VoteEvent, event.id)
        assert restored is not None and restored.motion_text == old_motion
        assert (
            tuple(
                db.scalars(
                    select(VoteRecord.id).where(VoteRecord.vote_event_id == event.id)
                ).all()
            )
            == old_records
        )


def test_exact_bill_key_keeps_same_number_from_another_session_out(
    seed_database: None,
) -> None:
    with Session(get_engine()) as db:
        bill, _action, _legislators = _vote_reconciliation_fixture(db)
        report = reconcile_saved_votes(
            db,
            bill_keys=[bill.bill_key.replace("94-2025", "94-2026")],
            dry_run=True,
            source_session=_StaticSourceSession(_corrected_house_vote_html()),
        )
        assert not report.updated
        assert not report.unchanged
        assert len(report.failed) == 1
        assert report.failed[0].reason == "bill key not found"


def test_bounded_sweep_is_repeatable_for_one_day_and_rotates_next_day(
    seed_database: None,
) -> None:
    with Session(get_engine()) as db:
        _vote_reconciliation_fixture(db)
        _vote_reconciliation_fixture(db)
        _vote_reconciliation_fixture(db)
        source = _StaticSourceSession(_corrected_house_vote_html())

        first = reconcile_saved_votes(
            db,
            safety_sweep_limit=2,
            dry_run=True,
            source_session=source,
            now=datetime(2026, 8, 12, tzinfo=UTC),
        )
        repeated = reconcile_saved_votes(
            db,
            safety_sweep_limit=2,
            dry_run=True,
            source_session=source,
            now=datetime(2026, 8, 12, 23, 59, tzinfo=UTC),
        )
        rotated = reconcile_saved_votes(
            db,
            safety_sweep_limit=2,
            dry_run=True,
            source_session=source,
            now=datetime(2026, 8, 13, tzinfo=UTC),
        )

        assert [item.vote_event_id for item in first.items] == [
            item.vote_event_id for item in repeated.items
        ]
        assert [item.vote_event_id for item in first.items] != [
            item.vote_event_id for item in rotated.items
        ]


def test_json_report_replaces_the_destination_atomically(tmp_path) -> None:
    destination = tmp_path / "vote-report.json"
    destination.write_text('{"old": true}\n', encoding="utf-8")

    write_json_report(destination, {"counts": {"updated": 1}})

    assert json.loads(destination.read_text(encoding="utf-8")) == {
        "counts": {"updated": 1}
    }
    assert list(tmp_path.iterdir()) == [destination]


def test_production_reconciliation_ignores_ambient_database_url(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql://alethical:alethical@localhost:54329/alethical"
    )
    monkeypatch.setenv("SUPABASE_PROJECT_URL", "https://target-ref.supabase.co")
    monkeypatch.setenv("SUPABASE_DB_PASSWORD", "production-password")
    monkeypatch.delenv("SUPABASE_POOLER_HOST", raising=False)
    captured: dict[str, object] = {}

    def capture_engine(url: str, **_kwargs):  # noqa: ANN202
        captured["url"] = url
        return object()

    class FakeSession:
        def __init__(self, _engine: object) -> None:
            pass

        def __enter__(self) -> object:
            return object()

        def __exit__(self, *_args: object) -> None:
            return None

    monkeypatch.setattr(votes, "create_engine", capture_engine)
    monkeypatch.setattr(votes, "Session", FakeSession)
    monkeypatch.setattr(
        votes, "rate_limited_source_session", lambda _engine, *, target: object()
    )
    monkeypatch.setattr(
        votes,
        "reconcile_saved_votes",
        lambda *_args, **_kwargs: votes.VoteReconciliationReport(),
    )

    exit_code = votes.main(["--target", "production", "--bill-key", "94-2025-HF1141"])

    assert exit_code == 0
    resolved = make_url(str(captured["url"]))
    assert resolved.host == "aws-1-us-east-2.pooler.supabase.com"
    assert resolved.database == "postgres"
    assert json.loads(capsys.readouterr().out) == {
        "counts": {"failed": 0, "rejected": 0, "unchanged": 0, "updated": 0},
        "failed": [],
        "rejected": [],
        "target": "production",
        "unchanged": [],
        "updated": [],
        "write": False,
    }


def test_database_url_cannot_be_combined_with_a_named_target(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        votes,
        "database_url_for_target",
        lambda *_args, **_kwargs: pytest.fail("conflicting inputs reached resolution"),
    )

    with pytest.raises(SystemExit) as raised:
        votes.main(
            [
                "--target",
                "production",
                "--database-url",
                "postgresql://localhost/alethical",
                "--bill-key",
                "94-2025-HF1141",
            ]
        )

    assert raised.value.code == 2
    assert "not allowed with argument" in capsys.readouterr().err


def test_missing_vote_source_error_is_not_an_unmatched_vote(monkeypatch):
    from unittest.mock import Mock

    action = SimpleNamespace(
        bill_id="bill",
        chamber_id="house",
        roll_call_text="1-0",
        action_text="Third reading Passed",
        action_number=1,
        journal_page="1",
    )
    bill = SimpleNamespace(bill_key="94-2025-HF1")
    chamber = SimpleNamespace(slug="house")
    db = Mock()
    db.scalars.return_value.all.return_value = [action]
    db.get.side_effect = lambda model, _id: bill if model is votes.Bill else chamber
    monkeypatch.setattr(
        votes,
        "_source_vote_for_action",
        Mock(side_effect=RuntimeError("HTTP source failed")),
    )
    stats = votes.backfill_votes(db, limit=None, dry_run=False, only_missing=True)
    assert stats.source_errors == 1 and stats.no_source_match == 0
    db.commit.assert_not_called()
    monkeypatch.setattr(votes, "_source_vote_for_action", lambda *_a, **_kw: None)
    stats = votes.backfill_votes(db, limit=None, dry_run=False, only_missing=True)
    assert stats.no_source_match == 1 and stats.source_errors == 0


def test_cross_chamber_mirror_is_not_an_unmatched_or_failed_source(monkeypatch):
    from unittest.mock import Mock

    action = SimpleNamespace(
        bill_id="bill",
        chamber_id="house",
        roll_call_text="1-0",
        action_text="Senate adopted conference committee report, bill repassed",
        action_number=1,
    )
    db = Mock()
    db.scalars.return_value.all.return_value = [action]
    db.get.side_effect = lambda model, _id: (
        SimpleNamespace(bill_key="94-2025-HF1")
        if model is votes.Bill
        else SimpleNamespace(slug="house")
    )
    source = Mock()
    monkeypatch.setattr(votes, "_source_vote_for_action", source)
    stats = votes.backfill_votes(db, limit=None, dry_run=False, only_missing=True)
    assert stats.cross_chamber_mirror == 1
    assert stats.no_source_match == stats.source_errors == 0
    source.assert_not_called()


def _parsed(yes: int, no: int, motion: str) -> votes.ParsedVote:
    return votes.ParsedVote(
        motion_text=motion,
        occurred_at=None,
        journal_page=None,
        yes_count=yes,
        no_count=no,
        affirmative_names=[],
        negative_names=[],
        official_url="https://www.mnsenate.gov/journals/2025-2026/2025060901_ss1.pdf",
    )


def test_a_special_session_bill_asks_the_house_for_its_own_session(monkeypatch):
    """The House files the June 2025 special session under its own vote key (304);
    asking the regular session's key (302) returns no roll call at all."""
    asked: list[str] = []
    monkeypatch.setattr(
        votes, "get_text", lambda url, **_kw: asked.append(url) or "<main></main>"
    )
    action = SimpleNamespace(roll_call_text="68-65", journal_page="14", action_at=None)
    house = SimpleNamespace(slug="house")
    for bill_key, key in (("94-2025s1-HF-1", "304"), ("94-2026-HF-1", "302")):
        votes._source_vote_for_action(
            action,
            SimpleNamespace(bill_key=bill_key, file_type="HF", file_number=1),
            house,
            source_session=None,
            house_cache={},
            senate_cache={},
        )
        assert f"SessionKey={key}" in asked[-1]
    asked.clear()
    votes._source_vote_for_action(
        action,
        SimpleNamespace(bill_key="94-2027s3-HF-1", file_type="HF", file_number=1),
        house,
        source_session=None,
        house_cache={},
        senate_cache={},
    )
    # A session the House does not list is refused, never sent to 302.
    assert not [url for url in asked if "Details" in url]


_HOUSE_SESSIONS_PAGE = (
    Path(__file__).parent / "fixtures" / "house-votes-sessions-2026-12-15.html"
).read_text()


def test_house_vote_session_keys_are_read_from_the_house_session_list():
    """The real house.mn.gov/votes page: its heading and search script name the
    current session's key, and each other session is a linked summary."""
    sessions = votes.house_vote_sessions(_HOUSE_SESSIONS_PAGE)
    assert sessions["2025 - 2026 regular session"] == "302"
    assert sessions["2025 special session"] == "304"
    assert sessions["2020 first special session"] == "252"
    assert votes.house_session_label("2027") == "2027 - 2028 Regular Session"
    assert votes.house_session_label("2028") == "2027 - 2028 Regular Session"
    assert votes.house_session_label("2027s1") == "2027 Special Session"


@pytest.mark.parametrize("ordinal", (0, 11))
def test_unknown_special_session_does_not_use_the_first_session(monkeypatch, ordinal):
    monkeypatch.setattr(
        votes,
        "get_text",
        lambda *_a, **_kw: '<a href="/Votes/Summary/307">2027 Special Session</a>',
    )
    assert votes.house_vote_session_key(f"95-2027s{ordinal}-HF1", cache={}) is None


@pytest.mark.parametrize(
    "listing",
    (
        '<a href="/Votes/Summary/306">2027 - 2028 Regular Session</a>'
        '<a href="/Votes/Summary/308">2027 - 2028 Regular Session</a>',
        '<h2 id="PageHeader">2027 - 2028 Regular Session</h2>SessionKey: 306'
        '<a href="/Votes/Summary/308">2027 - 2028 Regular Session</a>',
        '<h2 id="PageHeader">2027 - 2028 Regular Session</h2>SessionKey: 302'
        '<a href="/Votes/Summary/302">2025 - 2026 Regular Session</a>',
    ),
)
def test_house_refuses_conflicting_session_keys(monkeypatch, listing):
    monkeypatch.setattr(votes, "get_text", lambda *_a, **_kw: listing)
    assert votes.house_vote_session_key("95-2027-HF1", cache={}) is None


def test_house_matches_only_the_requested_special_session(monkeypatch):
    listing = (
        '<a href="/Votes/Summary/306">2027 - 2028 Regular Session</a>'
        '<a href="/Votes/Summary/307">2027 Special Session</a>'
        '<a href="/Votes/Summary/307">2027 First Special Session</a>'
        '<a href="/Votes/Summary/308">2027 Second Special Session</a>'
    )
    monkeypatch.setattr(votes, "get_text", lambda *_a, **_kw: listing)
    cache = {}
    assert votes.house_vote_session_key("95-2027s1-HF1", cache=cache) == "307"
    assert votes.house_vote_session_key("95-2027s2-HF1", cache=cache) == "308"
    assert votes.house_vote_session_key("95-2028-HF1", cache=cache) == "306"
    assert votes.house_vote_session_key("95-2025-HF1", cache=cache) is None


@pytest.mark.parametrize(
    "payload",
    (
        {"filename": "2025021700", "internal_page": 23, "fileBiennium": "2025-2026"},
        {
            "filename": "2027021700_ss1",
            "internal_page": 23,
            "fileBiennium": "2027-2028",
        },
        {"error": "Sorry, the journal page you searched does not exist."},
    ),
)
def test_a_senate_page_from_the_wrong_session_or_missing_page_is_refused(payload):
    source = SimpleNamespace(
        get=lambda *_a, **_kw: SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: payload,
        )
    )
    assert (
        votes.senate_pdf_for_page("417", legislature=95, source_session=source) is None
    )


def test_same_senate_page_number_reads_the_named_legislature():
    def get(_url, *, params, **_kwargs):
        legislature = params["ls"]
        assert params["page"] == "417"
        response = {
            "94": {
                "filename": "2025021700",
                "internal_page": 23,
                "fileBiennium": "2025-2026",
            },
            "95": {
                "filename": "2027021700",
                "internal_page": 8,
                "fileBiennium": "2027-2028",
            },
        }[legislature]
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: response)

    source = SimpleNamespace(get=get)
    assert votes.senate_pdf_for_page("417", legislature=94, source_session=source) == (
        "https://www.mnsenate.gov/journals/2025-2026/2025021700.pdf",
        23,
    )
    assert votes.senate_pdf_for_page("417", legislature=95, source_session=source) == (
        "https://www.mnsenate.gov/journals/2027-2028/2027021700.pdf",
        8,
    )


def test_95th_house_bill_rejects_old_vote_rows_even_when_number_and_tally_match(
    monkeypatch,
):
    listing = '<a href="/Votes/Summary/306">2027 - 2028 Regular Session</a>'
    detail = (
        '<main><div class="panel-content">'
        "<H3>HF0001</H3><H3>1 YEA and 0 Nay</H3>"
        "<b>Date:</b>02/17/{year}</div>"
        "Those who voted in the affirmative were:<table><td>{name}</td></table></main>"
    )
    responses = {votes.HOUSE_VOTE_SESSIONS_URL: listing}
    requested = (
        "https://www.house.mn.gov/votes/Details?BillNumber=HF0001&SessionKey=306"
    )
    monkeypatch.setattr(votes, "get_text", lambda url, **_kw: responses[url])
    action = SimpleNamespace(roll_call_text="1-0", journal_page=None, action_at=None)
    bill = SimpleNamespace(bill_key="95-2027-HF1", file_type="HF", file_number=1)
    chamber = SimpleNamespace(slug="house")

    responses[requested] = detail.format(year=2025, name="Old Member")
    assert (
        votes._source_vote_for_action(
            action, bill, chamber, source_session=None, house_cache={}, senate_cache={}
        )
        is None
    )
    dated = detail.format(year=2027, name="New Member")
    for bad_date in ("", "<b>Date:</b>02/30/2027"):
        responses[requested] = dated.replace("<b>Date:</b>02/17/2027", bad_date)
        assert (
            votes._source_vote_for_action(
                action,
                bill,
                chamber,
                source_session=None,
                house_cache={},
                senate_cache={},
            )
            is None
        )

    responses[requested] = detail.format(year=2027, name="New Member")
    vote = votes._source_vote_for_action(
        action, bill, chamber, source_session=None, house_cache={}, senate_cache={}
    )
    assert (
        vote is not None
        and vote.affirmative_names == ["New Member"]
        and vote.official_url == requested
    )


def test_senate_day_index_requires_one_pdf_in_the_requested_biennium(monkeypatch):
    listing = (
        '<a href="/journals//2025-2026/2027021700.pdf">Wrong biennium</a>'
        '<a href="/journals//2027-2028/2027030100.pdf">Regular session</a>'
        '<a href="https://www.mnsenate.gov/journals/2027-2028/2027030100.pdf">Same file</a>'
        '<a href="/journals//2027-2028/2027030100_ss1.pdf">Special session</a>'
        '<a href="/journals//2027-2028/2027030200.pdf">Unclear source</a>'
        '<a href="/journals//2027-2028/2027030201.pdf">Different file, same day</a>'
    )
    monkeypatch.setattr(votes, "get_text", lambda *_a, **_kw: listing)
    assert votes.senate_journal_index(legislature=95) == {
        "20270301": "https://www.mnsenate.gov/journals/2027-2028/2027030100.pdf"
    }
    assert votes.senate_journal_index(legislature=95, special_suffix="_ss1") == {
        "20270301": "https://www.mnsenate.gov/journals/2027-2028/2027030100_ss1.pdf"
    }


def test_senate_special_session_number_is_not_reused_in_the_other_year(monkeypatch):
    monkeypatch.setattr(
        votes,
        "get_text",
        lambda *_a, **_kw: (
            '<a href="/journals//2027-2028/2028030100_ss1.pdf">2028 special session</a>'
        ),
    )

    def unexpected_pdf(*_a, **_kw):
        pytest.fail("A 2027 special-session bill requested a 2028 journal")

    monkeypatch.setattr(votes, "pdf_full_text", unexpected_pdf)
    action = SimpleNamespace(
        roll_call_text="47-20",
        journal_page="16",
        action_at=datetime(2028, 3, 1, tzinfo=UTC),
    )
    bill = SimpleNamespace(bill_key="95-2027s1-SF1", file_type="SF", file_number=1)
    assert (
        votes._source_vote_for_action(
            action,
            bill,
            SimpleNamespace(slug="senate"),
            source_session=None,
            house_cache={},
            senate_cache={},
        )
        is None
    )


def test_a_95th_legislature_bill_reaches_both_chambers_own_vote_sources(
    monkeypatch,
):
    """2027 bills must reach the 95th Legislature's House session key, Senate
    journal page lookup and Senate journal list; the 94th's sources would match
    nothing, or another bill with the same number."""
    page_2027 = (
        _HOUSE_SESSIONS_PAGE.replace(
            "2025 - 2026 Regular Session</h2>", "2027 - 2028 Regular Session</h2>"
        )
        .replace("SessionKey: 302", "SessionKey: 306")
        .replace(
            '"/Votes/Details?SessionKey=" + 302', '"/Votes/Details?SessionKey=" + 306'
        )
    )
    asked: list[str] = []

    def get_text(url, **_kw):
        asked.append(url)
        return page_2027 if url == votes.HOUSE_VOTE_SESSIONS_URL else "<main></main>"

    monkeypatch.setattr(votes, "get_text", get_text)
    action = SimpleNamespace(
        roll_call_text="68-65",
        journal_page="140",
        action_at=datetime(2027, 3, 1, tzinfo=UTC),
        action_text="Third reading Passed",
    )
    for part in ("2027", "2028"):
        votes._source_vote_for_action(
            action,
            SimpleNamespace(bill_key=f"95-{part}-HF1", file_type="HF", file_number=1),
            SimpleNamespace(slug="house"),
            source_session=None,
            house_cache={},
            senate_cache={},
        )
        assert "SessionKey=306" in asked[-1] and "BillNumber=HF0001" in asked[-1]

    lookups: list[int] = []

    def page_lookup(_page, *, legislature, source_session=None):
        lookups.append(legislature)
        return "https://www.mnsenate.gov/journals/2027-2028/2027030101.pdf", 5

    monkeypatch.setattr(votes, "senate_pdf_for_page", page_lookup)
    monkeypatch.setattr(votes, "pdf_pages_text", lambda *_a, **_kw: "")
    monkeypatch.setattr(votes, "parse_senate_votes_scoped", lambda *_a, **_kw: [])
    votes._source_vote_for_action(
        action,
        SimpleNamespace(bill_key="95-2027-SF1", file_type="SF", file_number=1),
        SimpleNamespace(slug="senate"),
        source_session=None,
        house_cache={},
        senate_cache={},
    )
    assert lookups == [95]

    asked.clear()
    votes.senate_journal_index(legislature=95)
    assert asked == [
        "https://www.mnsenate.gov/journals/journal_list.html?display_ls_year=95"
    ]


def test_senate_special_session_votes_come_from_that_session_s_journal(monkeypatch):
    """A special session's journal pages start again at 1, so its page numbers
    never go through the regular journal's page lookup."""
    listing = (
        '<a href="/journals//2025-2026/2025060901.pdf">'
        '<a href="/journals//2025-2026/2025060901_ss1.pdf">'
        '<a href="/journals//2025-2026/2025index_ss1.pdf">'
    )
    monkeypatch.setattr(votes, "get_text", lambda *_a, **_kw: listing)
    special = votes.senate_journal_index(special_suffix="_ss1")
    regular = votes.senate_journal_index()
    assert special == {
        "20250609": "https://www.mnsenate.gov/journals/2025-2026/2025060901_ss1.pdf"
    }
    assert regular == {
        "20250609": "https://www.mnsenate.gov/journals/2025-2026/2025060901.pdf"
    }

    def page_lookup(*_a, **_kw):
        raise AssertionError("special-session page sent to the regular journal")

    monkeypatch.setattr(votes, "senate_pdf_for_page", page_lookup)
    monkeypatch.setattr(votes, "pdf_full_text", lambda *_a, **_kw: "journal")
    monkeypatch.setattr(
        votes,
        "parse_senate_votes_scoped",
        lambda *_a, **_kw: [_parsed(47, 20, "Passage of the bill")],
    )
    vote = votes._source_vote_for_action(
        SimpleNamespace(
            roll_call_text="47-20",
            journal_page="16",
            action_at=datetime(2025, 6, 9, tzinfo=UTC),
            action_text="Third reading Passed",
        ),
        SimpleNamespace(bill_key="94-2025s1-SF-1", file_type="SF", file_number=1),
        SimpleNamespace(slug="senate"),
        source_session=None,
        house_cache={},
        senate_cache={},
    )
    assert vote is not None and vote.yes_count == 47


_OTHER_BILLS_UNANIMOUS_PAGE = (
    "H.F. No. 99 was read the third time and placed on its final passage.\n"
    "The question was taken on the passage of the bill.\n"
    "The roll was called, and there were yeas 2 and nays 0 as follows:\n"
    "Those who voted in the affirmative were:\n"
    "Boldon\nBahr\n"
    "So the bill passed and its title was agreed to.\n"
)


def test_senate_motion_repair_does_not_read_another_bills_sole_matching_vote(
    monkeypatch,
):
    from scripts import repair_senate_vote_motion_text as repair

    bill = SimpleNamespace(bill_key="95-2027-HF1", file_type="HF", file_number=1)
    action = SimpleNamespace(
        journal_page="140", action_number=3, action_text="Third reading Passed"
    )
    db = SimpleNamespace(
        get=lambda model, _id: bill if model is repair.Bill else action
    )
    event = SimpleNamespace(
        id="vote",
        bill_id="bill",
        bill_action_id="action",
        yes_count=2,
        no_count=0,
        motion_text="140",
    )
    monkeypatch.setattr(
        repair,
        "senate_pdf_for_page",
        lambda *_a, **_kw: (
            "https://www.mnsenate.gov/journals/2027-2028/2027030100.pdf",
            7,
        ),
    )
    monkeypatch.setattr(
        repair, "pdf_pages_text", lambda *_a, **_kw: _OTHER_BILLS_UNANIMOUS_PAGE
    )

    result = repair.rederive(db, event, None)
    assert result.status == "left"
    assert result.new_motion is None


@pytest.mark.parametrize("saved", [False, True])
def test_senate_page_holding_only_another_bills_same_tally_matches_nothing(
    monkeypatch, saved
):
    # SF 1075's action names page 100 and a 2-0 tally, but the pages read hold
    # only H.F. 99's 2-0 roll call. Those names are H.F. 99's: they must never be
    # saved under SF 1075, whether a roll call is already saved or not.
    monkeypatch.setattr(
        votes, "senate_pdf_for_page", lambda *_a, **_kw: ("https://example/j.pdf", 50)
    )
    pages = []

    def read_pages(_url, first, last, **_kw):
        pages.append((first, last))
        return _OTHER_BILLS_UNANIMOUS_PAGE

    monkeypatch.setattr(votes, "pdf_pages_text", read_pages)
    action = SimpleNamespace(
        roll_call_text="2-0",
        journal_page="100",
        action_at=datetime(2026, 3, 16, tzinfo=UTC),
        action_text="Third reading Passed",
    )
    vote = votes._source_vote_for_action(
        action,
        SimpleNamespace(bill_key="94-2026-SF1075", file_type="SF", file_number=1075),
        SimpleNamespace(slug="senate"),
        source_session=None,
        house_cache={},
        senate_cache={},
        saved_event=SimpleNamespace(
            occurred_at=action.action_at, motion_text="Passage of the bill"
        )
        if saved
        else None,
    )
    assert vote is None
    # The search widened back 2 pages looking for the bill before giving up.
    assert pages == [(50, 51), (49, 51), (48, 51)]


def test_senate_bill_named_a_page_earlier_still_finds_its_own_roll_call(
    monkeypatch,
):
    monkeypatch.setattr(
        votes, "senate_pdf_for_page", lambda *_a, **_kw: ("https://example/j.pdf", 50)
    )
    own = (
        "S.F. No. 1075 was read the third time and placed on its final passage.\n"
        "The question was taken on the passage of the bill.\n"
    )
    roll_call = (
        "The roll was called, and there were yeas 2 and nays 0 as follows:\n"
        "Those who voted in the affirmative were:\n"
        "Abeler\nAnderson\n"
        "So the bill passed and its title was agreed to.\n"
    )
    monkeypatch.setattr(
        votes,
        "pdf_pages_text",
        lambda _url, first, _last, **_kw: (
            _OTHER_BILLS_UNANIMOUS_PAGE + roll_call
            if first == 50
            else own + roll_call + _OTHER_BILLS_UNANIMOUS_PAGE
        ),
    )
    vote = votes._source_vote_for_action(
        SimpleNamespace(
            roll_call_text="2-0",
            journal_page="100",
            action_at=datetime(2026, 3, 16, tzinfo=UTC),
            action_text="Third reading Passed",
        ),
        SimpleNamespace(bill_key="94-2026-SF1075", file_type="SF", file_number=1075),
        SimpleNamespace(slug="senate"),
        source_session=None,
        house_cache={},
        senate_cache={},
    )
    assert vote is not None
    assert vote.affirmative_names == ["Abeler", "Anderson"]
    assert vote.journal_page == "100"
    assert vote.official_url == "https://example/j.pdf#page=50"


def test_real_unanimous_journal_page_reads_each_roll_call_at_its_own_length():
    # Senate Journal 2026, page 8540: S.F. 4171 passed 67-0 (no negative list,
    # then a Rule 40 note), followed by S.F. 1943 at 41-26. Reading on to the
    # next roll call's negative list once made the 67-0 list 108 names long.
    page = (
        Path(__file__).parent / "fixtures" / "senate-journal-2026-page-8540.txt"
    ).read_text()
    parsed = parse_senate_votes_from_pdf(page, "8540", "https://example/j.pdf")
    assert [
        (v.yes_count, v.no_count, len(v.affirmative_names), len(v.negative_names))
        for v in parsed
    ] == [(67, 0, 67, 0), (41, 26, 41, 26)]
    assert parsed[0].affirmative_names[-1] == "Xiong"
    scoped = parse_senate_votes_scoped(page, "SF", 4171, "https://example/j.pdf")
    assert [(v.yes_count, len(v.affirmative_names)) for v in scoped] == [(67, 67)]


@pytest.mark.parametrize("saved", [False, True])
@pytest.mark.parametrize("tally", ["64-0", "1-1"])
def test_senate_amendment_roll_call_is_never_the_bills_passage(
    monkeypatch, saved, tally
):
    # A partial source can hold only the amendment vote on this bill. That
    # vote's names must never replace the missing passage vote's names.
    monkeypatch.setattr(
        votes, "senate_pdf_for_page", lambda *_a, **_kw: ("https://example/j.pdf", 50)
    )
    monkeypatch.setattr(
        votes,
        "pdf_pages_text",
        lambda *_a, **_kw: (
            "S.F. No. 10 was read the third time.\n"
            "Senator Abeler moved to amend S.F. No. 10 as follows:\n"
            "The question was taken on the adoption of the amendment.\n"
            "The roll was called, and there were yeas 1 and nays 1 as follows:\n"
            "Those who voted in the affirmative were:\n"
            "Abeler\n"
            "Those who voted in the negative were:\n"
            "Bahr\n"
            "The motion did not prevail. So the amendment was not adopted.\n"
        ),
    )
    action = SimpleNamespace(
        roll_call_text=tally,
        journal_page="100",
        action_at=datetime(2026, 3, 16, tzinfo=UTC),
        action_text="Third reading Passed",
    )
    vote = votes._source_vote_for_action(
        action,
        SimpleNamespace(bill_key="94-2026-SF10", file_type="SF", file_number=10),
        SimpleNamespace(slug="senate"),
        source_session=None,
        house_cache={},
        senate_cache={},
        saved_event=SimpleNamespace(
            occurred_at=action.action_at, motion_text="Passage of the bill"
        )
        if saved
        else None,
    )
    assert vote is None


@pytest.mark.parametrize("saved", [False, True])
@pytest.mark.parametrize("tally", ["64-0", "1-1"])
def test_house_amendment_roll_call_is_never_the_bills_passage(saved, tally):
    # Even a matching journal page and tally cannot turn an amendment into a
    # passage vote.
    amendment = replace(_parsed(1, 1, "Adoption of the amendment"), journal_page="100")
    url = "https://www.house.mn.gov/votes/Details?BillNumber=HF0010&SessionKey=302"
    action = SimpleNamespace(
        roll_call_text=tally,
        journal_page="100",
        action_at=datetime(2026, 3, 16, tzinfo=UTC),
        action_text="Bill was passed",
    )
    vote = votes._source_vote_for_action(
        action,
        SimpleNamespace(bill_key="94-2026-HF10", file_type="HF", file_number=10),
        SimpleNamespace(slug="house"),
        source_session=None,
        house_cache={url: [amendment]},
        senate_cache={},
        saved_event=SimpleNamespace(
            occurred_at=action.action_at, motion_text="Passage of the bill"
        )
        if saved
        else None,
    )
    assert vote is None


def test_a_tied_tally_goes_to_passage_only_for_a_passage_action():
    """HF 2, 9 June 2025: the Senate voted 34-33 on a ruling of the chair and
    34-33 on passage. Only a passage action may take the passage vote."""
    tied = [
        _parsed(34, 33, '"Shall the decision of the President be the judgment?"'),
        _parsed(34, 33, "Passage of the bill"),
    ]
    passed = SimpleNamespace(action_text="Third reading Passed", journal_page="43")
    vote = votes.find_matching_vote(tied, passed, 34, 33)
    assert vote is tied[1]
    other = SimpleNamespace(action_text="Motion prevailed", journal_page="43")
    assert votes.find_matching_vote(tied, other, 34, 33) is None
    two_passages = [_parsed(34, 33, "Passage of the bill")] * 2
    assert votes.find_matching_vote(two_passages, passed, 34, 33) is None


@pytest.mark.parametrize("ordinal", ["0", "11", "01"])
def test_unsupported_special_session_never_looks_up_a_senate_journal(
    monkeypatch, ordinal
):
    key = f"95-2027s{ordinal}-SF1"

    def unexpected(**_kwargs):
        pytest.fail("an unsupported session must not reach the journal source")

    monkeypatch.setattr(votes, "senate_journal_index", unexpected)
    assert (
        votes._source_vote_for_action(
            SimpleNamespace(roll_call_text="1-0", journal_page=None, action_at=None),
            SimpleNamespace(bill_key=key, file_type="SF", file_number=1),
            SimpleNamespace(slug="senate"),
            source_session=None,
            house_cache={},
            senate_cache={},
        )
        is None
    )
    assert votes.legislature_number(key) is None


@pytest.mark.parametrize("page", [True, 2.75, None])
def test_senate_lookup_refuses_invalid_internal_pdf_pages(page):
    session = SimpleNamespace(
        get=lambda *_a, **_kw: SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "fileBiennium": "2027-2028",
                "filename": "2027021700",
                "internal_page": page,
            },
        )
    )
    with pytest.raises(ValueError, match="invalid internal page"):
        votes.senate_pdf_for_page("417", legislature=95, source_session=session)


def test_senate_motion_repair_refuses_the_only_same_tally_amendment():
    from scripts import repair_senate_vote_motion_text as repair

    action = SimpleNamespace(action_text="Third reading Passed")
    amendment = _parsed(34, 33, "Adoption of the amendment")
    vote, _reason = repair._pick([amendment], action)
    assert vote is None


def test_future_house_votes_retry_a_source_error_and_keep_sessions_apart(monkeypatch):
    import requests

    listing = (
        '<a href="/Votes/Summary/306">2027 - 2028 Regular Session</a>'
        '<a href="/Votes/Summary/307">2027 Special Session</a>'
    )
    detail = (
        '<main><div class="panel-content"><H3>HF0001</H3>'
        "<H3>1 YEA and 0 Nay</H3><b>Date:</b>02/17/2027</div>"
        "Those who voted in the affirmative were:<table><td>{name}</td></table></main>"
    )
    pending = [
        (votes.HOUSE_VOTE_SESSIONS_URL, 500, "Temporary upstream failure"),
        (votes.HOUSE_VOTE_SESSIONS_URL, 200, listing),
        (
            "https://www.house.mn.gov/votes/Details?BillNumber=HF0001&SessionKey=306",
            200,
            detail.format(name="Regular Member"),
        ),
        (
            "https://www.house.mn.gov/votes/Details?BillNumber=HF0001&SessionKey=307",
            200,
            detail.format(name="Special Member"),
        ),
    ]
    sleeps = []

    def get(url, **kwargs):
        wanted, status, body = pending.pop(0)
        assert url == wanted
        assert kwargs["timeout"] == votes.TIMEOUT_SECONDS
        response = requests.Response()
        response.status_code = status
        response.url = url
        response._content = body.encode()
        response.encoding = "utf-8"
        return response

    monkeypatch.setattr(votes.time, "sleep", sleeps.append)
    cache = {}
    action = SimpleNamespace(roll_call_text="1-0", journal_page=None, action_at=None)
    for part, name in (("2027", "Regular Member"), ("2027s1", "Special Member")):
        parsed = votes._source_vote_for_action(
            action,
            SimpleNamespace(bill_key=f"95-{part}-HF1", file_type="HF", file_number=1),
            SimpleNamespace(slug="house"),
            source_session=SimpleNamespace(get=get),
            house_cache=cache,
            senate_cache={},
        )
        assert parsed is not None and parsed.affirmative_names == [name]
    assert not pending
    assert sleeps == [2.0]


def test_future_senate_regular_and_special_reused_numbers_read_their_own_votes(
    monkeypatch,
):
    regular = "https://www.mnsenate.gov/journals/2027-2028/2027030100.pdf"
    special = "https://www.mnsenate.gov/journals/2027-2028/2027030100_ss1.pdf"
    lookup = "https://www.mnsenate.gov/api/journal/gotopage"
    requests_to_source = []
    bodies = {
        regular: _OTHER_BILLS_UNANIMOUS_PAGE.replace("H.F. No. 99", "S.F. No. 1"),
        special: _OTHER_BILLS_UNANIMOUS_PAGE.replace(
            "H.F. No. 99", "S.F. No. 1"
        ).replace("Boldon\nBahr", "Abeler\nBahr"),
    }

    def get(url, **kwargs):
        requests_to_source.append(url)
        if url == lookup:
            assert kwargs["params"] == {"page": "19", "ls": "95"}
            return SimpleNamespace(
                raise_for_status=lambda: None,
                json=lambda: {
                    "filename": "2027030100",
                    "fileBiennium": "2027-2028",
                    "internal_page": "8",
                },
            )
        assert url == votes.senate_journal_list_url(95)
        listing = f'<a href="{regular}">Regular</a><a href="{special}">Special</a>'
        return _StaticSourceSession(listing).get(url)

    monkeypatch.setattr(votes, "pdf_pages_text", lambda url, *_a, **_kw: bodies[url])
    monkeypatch.setattr(votes, "pdf_full_text", lambda url, **_kw: bodies[url])
    action = SimpleNamespace(
        roll_call_text="2-0",
        action_text="Third reading Passed",
        journal_page="19",
        action_at=datetime(2027, 3, 1, tzinfo=UTC),
    )
    cache = {}
    for key, name, url in (
        ("95-2027-SF1", "Boldon", regular + "#page=8"),
        ("95-2027s1-SF1", "Abeler", special),
    ):
        result = votes._source_vote_for_action(
            action,
            SimpleNamespace(bill_key=key, file_type="SF", file_number=1),
            SimpleNamespace(slug="senate"),
            source_session=SimpleNamespace(get=get),
            house_cache={},
            senate_cache=cache,
        )
        assert result is not None
        assert result.official_url == url and result.affirmative_names == [name, "Bahr"]
    assert requests_to_source == [lookup, votes.senate_journal_list_url(95)]


@pytest.mark.parametrize("whole_day", [False, True])
def test_senate_pdf_keeps_each_printed_column_under_its_own_vote(
    monkeypatch, whole_day
):
    # HF 4102, May 17, 2026. Plain-text extraction interleaves the right-hand
    # negative columns with the affirmative names. Preserve the physical rows.
    source = SimpleNamespace(
        get=lambda *args, **kwargs: SimpleNamespace(
            content=b"fixture", raise_for_status=lambda: None
        )
    )
    journal = (
        "Senator Howe moved to suspend Rule 26.1 for the purpose of designating H.F. No. 4102 a\n"
        "Special Order for immediate consideration, pursuant to Rule 26.\n"
        "    The question was taken on the adoption of the motion.\n"
        "\f78TH DAY]\u200b     SUNDAY, MAY 17, 2026\u200b       10927\n"
        "    The roll was called, and there were yeas 35 and nays 32, as follows:\n"
        "    Those who voted in the affirmative were:\n"
        "Abeler      Drazkowski     Holmstrom          Lang              Pratt\n"
        "Bahr        Duckworth      Housley            Lieske            Rarick\n"
        "Coleman     Farnsworth     Howe               Limmer            Rasmusson\n"
        "Dahms       Green          Jasinski           Lucero            Utke\n"
        "Dibble      Gruenhagen     Johnson            Mathews           Weber\n"
        "Dornink     Heintzeman     Koran              Miller            Wesenberg\n"
        "Draheim     Hoffman        Kreun              Nelson            Westrom\n"
        "    Those who voted in the negative were:\n"
        "Boldon      Gustafson              Kupec       Murphy            Seeberger\n"
        "Carlson     Hauschild              Latz        Oumou Verbeten    Westlin\n"
        "Champion    Hawj                   Mann        Pappas            Wiklund\n"
        "Clark       Hemmingsen-Jaeger\u200b Marty       Pha        Xiong\n"
        "Cwodzinski  Johnson Stewart        Maye Quade  Port\n"
        "Fateh       Klein                  McEwen      Putnam\n"
        "Frentz      Kunesh                 Mohamed     Rest\n"
        "   Pursuant to Rule 40, Senator Westlin cast the negative vote on behalf of the following Senators:\n"
        "Boldon, Carlson, Hawj, Kunesh, and Rest.\n"
        "   The motion did not prevail.\n"
    )

    def convert(args, **kwargs):
        assert "-layout" in args
        return SimpleNamespace(stdout=journal)

    monkeypatch.setattr(votes.subprocess, "run", convert)
    text = (
        votes.pdf_full_text("journal", source_session=source)
        if whole_day
        else votes.pdf_pages_text("journal", 6, 7, source_session=source)
    )
    (vote,) = parse_senate_votes_scoped(text, "HF", 4102, "journal")
    assert vote.motion_text.startswith("Senator Howe moved to suspend Rule 26.1")
    assert len(vote.affirmative_names) == 35
    assert len(vote.negative_names) == 32
    assert len(set(vote.affirmative_names + vote.negative_names)) == 67
    assert vote.affirmative_names[-7:] == [
        "Pratt",
        "Rarick",
        "Rasmusson",
        "Utke",
        "Weber",
        "Wesenberg",
        "Westrom",
    ]
    assert vote.negative_names[-11:] == [
        "Murphy",
        "Oumou Verbeten",
        "Pappas",
        "Pha",
        "Port",
        "Putnam",
        "Rest",
        "Seeberger",
        "Westlin",
        "Wiklund",
        "Xiong",
    ]


def test_senate_concurrence_and_final_repassage_use_different_questions():
    action = SimpleNamespace(
        action_text="Senate concurred and repassed bill", journal_page="10946"
    )
    final = SimpleNamespace(
        action_text="Third reading Passed as amended", journal_page="10947"
    )
    motion = _parsed(
        35,
        32,
        "Senator Dibble moved that the Senate concur in the amendments by the House to S.F. No. 4401 and that the bill be placed on its repassage as amended.",
    )
    passage = _parsed(35, 32, "Repassage of the bill, as amended")
    amendment = _parsed(35, 32, "Adoption of the amendment")
    assert (
        votes.find_matching_vote([motion, passage, amendment], action, 35, 32) is motion
    )
    assert votes.find_matching_vote([passage], action, 35, 32) is None
    assert votes.find_matching_vote([motion, passage], final, 35, 32) is passage
    assert votes.find_matching_vote([motion], final, 35, 32) is None


def test_different_days_senate_journal_cannot_supply_same_bill_and_tally(monkeypatch):
    monkeypatch.setattr(
        votes,
        "senate_pdf_for_page",
        lambda *_a, **_kw: (
            "https://www.mnsenate.gov/journals/2025-2026/20260517078.pdf",
            27,
        ),
    )
    monkeypatch.setattr(
        votes, "pdf_pages_text", lambda *_a, **_kw: pytest.fail("wrong journal date")
    )
    assert (
        votes._source_vote_for_action(
            SimpleNamespace(
                roll_call_text="34-33",
                journal_page="10431",
                action_at=datetime(2026, 5, 12, tzinfo=UTC),
                action_text="Third reading Passed as amended",
            ),
            SimpleNamespace(
                bill_key="94-2026-SF4401", file_type="SF", file_number=4401
            ),
            SimpleNamespace(slug="senate"),
            source_session=None,
            house_cache={},
            senate_cache={},
        )
        is None
    )


def test_senate_uneven_last_row_belongs_to_the_first_column():
    text = """The roll was called, and there were yeas 6 and nays 0, as follows:
    Those who voted in the affirmative were:
Abeler     Carlson     Clark     Dahms     Xiong
Bahr

    So the bill passed and its title was agreed to."""
    (parsed,) = parse_senate_votes_from_pdf(text, "100", "https://example/j.pdf")
    assert parsed.affirmative_names == [
        "Abeler",
        "Bahr",
        "Carlson",
        "Clark",
        "Dahms",
        "Xiong",
    ]
    assert not parsed.negative_names


def test_senate_citation_opens_at_roll_even_when_motion_is_on_prior_page(monkeypatch):
    pdf = "https://www.mnsenate.gov/journals/2025-2026/20260517078.pdf"
    monkeypatch.setattr(votes, "senate_pdf_for_page", lambda *_a, **_kw: (pdf, 6))
    text = (
        "H.F. No. 4102 was read the third time and placed on its final passage.\n"
        "The question was taken on the passage of the bill.\n"
        "\f78TH DAY]\u200b     SUNDAY, MAY 17, 2026\u200b       10927\n"
        "The roll was called, and there were yeas 2 and nays 0 as follows:\n"
        "Those who voted in the affirmative were:\n"
        "Abeler\u200b      Anderson\u200b\n"
        "So the bill passed and its title was agreed to.\n\f"
    )
    monkeypatch.setattr(votes, "pdf_pages_text", lambda *_a, **_kw: text)
    vote = votes._source_vote_for_action(
        SimpleNamespace(
            roll_call_text="2-0",
            journal_page="10926",
            action_at=datetime(2026, 5, 17, tzinfo=UTC),
            action_text="Third reading Passed",
        ),
        SimpleNamespace(bill_key="94-2025-HF4102", file_type="HF", file_number=4102),
        SimpleNamespace(slug="senate"),
        source_session=None,
        house_cache={},
        senate_cache={},
    )
    assert vote and vote.affirmative_names == ["Abeler", "Anderson"]
    assert vote.journal_page == "10926"
    assert vote.official_url == pdf + "#page=7"
