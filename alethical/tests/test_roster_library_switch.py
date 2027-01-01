"""The new legislature takes office from the Library's list, seat by seat."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
import re

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from alethical.db.models import (
    Bill,
    Chamber,
    District,
    LegislativeSession,
    Legislator,
    LegislatorServicePeriod,
    Sponsorship,
    legislator_profile_stmt,
)
from alethical.db.session import get_engine
from alethical.pipeline import legislative_refresh, roster_lrl, roster_pdf
from alethical.pipeline.minnesota import MinnesotaIngestionPipeline
from alethical.pipeline.record_refresh import jobs
from alethical.pipeline.roster_lrl import (
    HOUSE_SEATS,
    SENATE_SEATS,
    LibraryRosterError,
    display_name,
    read_library_roster,
)
from alethical.pipeline.sessions import session_definition

NEW = session_definition("0952027")
TERM = {"house": "1/4/2027 to 12/31/2028", "senate": "1/4/2027 to 1/5/2031"}


def _list_district(chamber: str, seat: str) -> str:
    return str(int(seat)) if chamber == "senate" else f"{int(seat[:-1])}{seat[-1]}"


def listing(rows, *, stated=None, session="95th (2027-2028)") -> str:
    """The Library's session search page, in its own markup."""
    body = []
    for n, (member_id, list_name, chamber, seat) in enumerate(rows, start=2):
        body.append(
            f'<tr><td><a id="ctl00_Main_GridView_results_ctl{n:02d}_HyperLink_Legid"'
            f' href="fulldetail.aspx?ID={member_id}">{list_name}  </a>'
            f'<img id="i{n}" class="photo_hidden" src="https://www.leg.mn.gov/archive/'
            f'legdb/MemberPhotos/ls95/thumbnails/{member_id}.jpg" alt="legislator headshot" />'
            f'</td><td class="legdb_table_td"><span id="ctl00_Main_GridView_results_ctl'
            f'{n:02d}_Label_svc"> House  2019-2020  (District 1A);  {chamber.title()}  '
            f"2027-Present   (District {_list_district(chamber, seat)})</span></td></tr>"
        )
    count = len(rows) if stated is None else stated
    return (
        f'<span id="ctl00_Main_Label_results">{count} records matched session search '
        f"for:<b><br />Session = {session}<br />Body = House; Senate</b></span>"
        f"<table>{''.join(body)}</table>"
    )


def record(name: str, chamber: str, seat: str, *, party="Republican", term=None):
    """One member's Library record, with a block for the 95th Legislature."""
    prefix = "ctl00_Main_ListView_termdata_ctrl0_"
    return (
        f'<span id="ctl00_Main_ListView_bio_ctrl0_Label_displayname">{name}</span>'
        f'<a id="{prefix}HyperLink_sessiondetails" href="http://www.leg.state.mn.us/'
        f'lrl/timecapsule/session.aspx?sess=95">Session Details</a>'
        f'<span id="{prefix}Label_body">{chamber.title()}</span>'
        f'<span id="{prefix}Labeldist">{_list_district(chamber, seat)}</span>'
        f'<span id="{prefix}Labelresidence">Brainerd</span>'
        f'<span id="{prefix}Labelterm">{term or TERM[chamber]}</span>'
        f'<span id="{prefix}Labelpartydata">{party}</span>'
    )


def full_house(*, skip=(), keep=None):
    """Synthetic members for every seat, ids from 90000, skipping ``skip``."""
    keep = keep or {}
    rows, records = [], {}
    next_id = 90000
    for chamber, seats in (("house", HOUSE_SEATS), ("senate", SENATE_SEATS)):
        for seat in seats:
            if (chamber, seat) in skip:
                continue
            if (chamber, seat) in keep:
                member_id, last, first, name = keep[(chamber, seat)]
            else:
                next_id += 1
                member_id, last, first = str(next_id), f"Member{next_id}", "Pat"
                name = f'Patricia "Pat" Member{next_id}'
            rows.append((member_id, f"{last}, {first}", chamber, seat))
            records[member_id] = record(name, chamber, seat)
    return rows, records


def serve(monkeypatch, rows, records, **listing_options):
    pages = {
        roster_lrl.LRL_SESSION_LIST_URL.format(number=95): listing(
            rows, **listing_options
        ),
        **{
            roster_lrl.LRL_RECORD_URL.format(leg_id=member_id): page
            for member_id, page in records.items()
        },
    }
    monkeypatch.setattr(roster_lrl, "fetch_text", lambda _sess, url: pages[url])


def _pdf_members(rows):
    return [
        roster_pdf.RosterMember(chamber, seat, *list_name.split(", "), "R")
        for _, list_name, chamber, seat in rows
    ]


def test_a_seat_the_pdf_shows_vacant_stays_unlisted(monkeypatch):
    rows, records = full_house(
        skip={("house", "21A")},
        keep={("house", "01A"): ("90999", "Knoll", "Christopher", "Chris Knoll")},
    )
    records["90999"] = record(
        'Christopher R. "Chris" Knoll, Jr.',
        "house",
        "01A",
        party="Democratic-Farmer-Labor",
    )
    serve(monkeypatch, rows, records)
    held_on_pdf = _pdf_members(rows)
    held_on_pdf[0] = replace(held_on_pdf[0], first_name="Chris")
    roster = read_library_roster(object(), NEW, pdf_members=held_on_pdf)
    assert roster.counts() == {"house": 133, "senate": 67}
    assert roster.unlisted_seats == [("house", "21A")]
    first = roster.members[0]
    assert (first.name, first.last_name, first.party) == (
        "Chris Knoll",
        "Knoll",
        "DFL",
    )
    assert first.record_url == "https://www.lrl.mn.gov/legdb/fulldetail?id=90999"
    assert first.residence == "Brainerd"
    assert roster.members[-1].party == "R"


@pytest.mark.parametrize(
    "official, shown",
    [
        ('Thomas J. "Tom" Sexton', "Tom Sexton"),
        ("Jared J. Gapinski", "Jared J. Gapinski"),
        ("Bidal Duran, Jr.", "Bidal Duran"),
        ("Amáda Márquez Simula", "Amáda Márquez Simula"),
    ],
)
def test_display_name_uses_the_preferred_first_name(official, shown):
    assert display_name(official) == shown


def test_a_list_missing_any_seat_is_refused_when_the_pdf_is_last_terms(monkeypatch):
    rows, records = full_house(skip={("house", "21A")})
    serve(monkeypatch, rows, records)
    with pytest.raises(
        LibraryRosterError, match="does not list 1 required seats.*house 21A"
    ):
        read_library_roster(object(), NEW)


def test_a_list_missing_a_seat_the_pdf_shows_held_is_refused(monkeypatch):
    rows, records = full_house(skip={("senate", "22")})
    serve(monkeypatch, rows, records)
    held_on_pdf = [
        *_pdf_members(rows),
        roster_pdf.RosterMember("senate", "22", "Member", "Pat", "R"),
    ]
    with pytest.raises(LibraryRosterError, match="senate 22"):
        read_library_roster(object(), NEW, pdf_members=held_on_pdf)


@pytest.mark.parametrize("field", ["first_name", "last_name", "detail", "vacant"])
def test_the_library_cannot_override_the_roster_pdf(field, monkeypatch):
    rows, records = full_house()
    if field == "detail":
        member_id, _, chamber, seat = rows[0]
        records[member_id] = record("Pat Different", chamber, seat)
    serve(monkeypatch, rows, records)
    held_on_pdf = _pdf_members(rows)
    if field == "vacant":
        held_on_pdf.pop(0)
        message = "roster PDF shows vacant"
    else:
        if field != "detail":
            held_on_pdf[0] = replace(held_on_pdf[0], **{field: "Different"})
        message = "name different members for house 01A"
    with pytest.raises(LibraryRosterError, match=message):
        read_library_roster(object(), NEW, pdf_members=held_on_pdf)


def _broken(kind, monkeypatch):
    rows, records = full_house()
    options = {}
    if kind == "count":
        options["stated"] = len(rows) + 1
    elif kind == "session":
        options["session"] = "94th (2025-2026)"
    elif kind == "seat twice":
        rows[1] = (rows[1][0], rows[1][1], rows[0][2], rows[0][3])
    elif kind == "partial":
        rows = rows[:60] + rows[134:]
    elif kind == "term":
        member_id, _, chamber, seat = rows[0]
        records[member_id] = record("Pat A", chamber, seat, term="1/6/2025 to 1/3/2027")
    elif kind == "wrong seat":
        member_id, _, chamber, _seat = rows[0]
        records[member_id] = record("Pat A", chamber, "02B")
    serve(monkeypatch, rows, records, **options)


@pytest.mark.parametrize(
    "kind, message",
    [
        ("count", "states 202 records but 201"),
        ("session", "different legislature"),
        ("seat twice", "seats twice"),
        ("partial", "does not list 74 required seats"),
        ("term", "does not start on 2027-01-04"),
        ("wrong seat", "no single block for this seat"),
    ],
)
def test_an_incomplete_or_inconsistent_list_is_refused(monkeypatch, kind, message):
    _broken(kind, monkeypatch)
    with pytest.raises(LibraryRosterError, match=message):
        read_library_roster(object(), NEW)


def test_the_roster_job_follows_the_legislature_that_has_taken_office():
    def roster_code(when):
        command = jobs(when)["roster"].arguments
        return command[command.index("--session-code") + 1]

    # Midnight on Jan 4 in Minnesota is 6 a.m. UTC.
    assert roster_code(datetime(2027, 1, 4, 5, 59, tzinfo=UTC)) == "0942026"
    assert roster_code(datetime(2027, 1, 4, 6, 0, tzinfo=UTC)) == "0952027"


def test_the_switch_never_runs_on_a_date_alone():
    with pytest.raises(ValueError, match="has not taken office"):
        legislative_refresh.refresh_roster(
            object(), session_code="0952027", target="local", today=date(2027, 1, 3)
        )


def _pdf_text(years: str) -> str:
    return f"{years} Minnesota House of Representatives Members\n"


def test_a_next_legislature_pdf_waits_before_take_office_day(monkeypatch):
    class Source:
        def close(self):
            pass

    monkeypatch.setattr(
        legislative_refresh, "rate_limited_source_session", lambda *a, **k: Source()
    )
    monkeypatch.setattr(
        roster_pdf, "fetch_roster_pdf_text", lambda **_: _pdf_text("2027-2028")
    )
    result = legislative_refresh.refresh_roster(
        object(), session_code="0942026", target="local", today=date(2027, 1, 3)
    )
    assert result["waiting"].startswith("The roster PDF names a legislature")


def test_take_office_day_rehearsal(seed_database, monkeypatch):
    """Jan 4, 2027 against the sample roster: who stays, who leaves, who arrives."""
    engine = get_engine()
    with engine.connect() as connection:
        outer = connection.begin()

        def session_for(_engine):
            return Session(bind=connection, join_transaction_mode="create_savepoint")

        with session_for(None) as db:
            sitting = db.execute(
                select(Legislator, Chamber.chamber_type, District.code)
                .join(
                    LegislatorServicePeriod,
                    LegislatorServicePeriod.legislator_id == Legislator.id,
                )
                .join(Chamber, Chamber.id == LegislatorServicePeriod.chamber_id)
                .join(District, District.id == LegislatorServicePeriod.district_id)
                .join(
                    LegislativeSession,
                    LegislativeSession.id == LegislatorServicePeriod.session_id,
                )
                .where(
                    LegislatorServicePeriod.is_current.is_(True),
                    LegislativeSession.slug == "94-2025-regular",
                    District.code.not_like("%-unknown"),
                    Legislator.external_key.op("~")(r"\d+\s*$"),
                )
            ).all()
        staying = [
            next(row for row in sitting if row[1].value == name)
            for name in ("house", "senate")
        ]
        leaves = next(row for row in sitting if row not in staying)
        keep = {}
        with session_for(None) as db:
            prior_addresses = {
                legislator.id: db.scalar(
                    select(LegislatorServicePeriod.profile_url)
                    .join(Chamber, Chamber.id == LegislatorServicePeriod.chamber_id)
                    .where(
                        LegislatorServicePeriod.legislator_id == legislator.id,
                        LegislatorServicePeriod.is_current.is_(True),
                        Chamber.chamber_type == chamber_type,
                    )
                )
                for legislator, chamber_type, _ in staying
            }
        for legislator, chamber_type, code in staying:
            member_id = re.search(r"(\d+)\s*$", legislator.external_key).group(1)
            surname = legislator.last_name or legislator.full_name.split()[-1]
            keep[(chamber_type.value, code)] = (
                member_id,
                # Both new Library sources agree on a changed name.
                # The stable member id must still preserve the prior identity.
                surname,
                legislator.first_name or "",
                f"Different Given {surname}",
            )
        rows, records = full_house(keep=keep)
        serve(monkeypatch, rows, records)
        newcomer_id = next(
            member_id for member_id, _, _, _ in rows if member_id.startswith("900")
        )
        with session_for(None) as db:
            pipeline = MinnesotaIngestionPipeline(db)
            refs = pipeline.seed_reference_data("0952027")
            bill = Bill(
                session_id=refs["session"].id,
                chamber_id=refs["chambers"]["house"].id,
                bill_key="95-2027-HF1",
                file_type="HF",
                file_number=1,
                title="Test bill filed before roster collection",
            )
            db.add(bill)
            db.flush()
            bill_id = bill.id
            pipeline.replace_sponsorships(
                refs,
                bill,
                {
                    "authors": {
                        "house": [
                            {"member_name": "Pat New", "legislator_key": newcomer_id}
                        ]
                    }
                },
            )
            placeholder_id = db.scalar(
                select(Sponsorship.legislator_id).where(Sponsorship.bill_id == bill_id)
            )
            db.commit()

        class Source:
            def close(self):
                pass

        monkeypatch.setattr(legislative_refresh, "Session", session_for)
        monkeypatch.setattr(
            legislative_refresh, "rate_limited_source_session", lambda *a, **k: Source()
        )
        monkeypatch.setattr(
            roster_pdf, "fetch_roster_pdf_text", lambda **_: _pdf_text("2025-2026")
        )
        ran = []

        def stages_for_library(_engine, _source, stages, profile_pages):
            assert profile_pages is None
            ran.append(stages)
            return {"stage_errors": {}}

        monkeypatch.setattr(
            legislative_refresh, "_run_roster_stages", stages_for_library
        )
        result = legislative_refresh.refresh_roster(
            object(), session_code="0952027", target="local", today=date(2027, 1, 4)
        )
        assert result["source"] == "library"
        assert result["promoted_current_session"] is True
        assert result["members_by_chamber"] == {"house": 134, "senate": 67}
        assert result["unlisted_seats"] == []
        # Member-page steps wait; the Library-backed ones run.
        assert ran == [["bio", "service_end"]]

        with session_for(None) as db:
            current = db.scalars(
                select(LegislativeSession).where(LegislativeSession.is_current)
            ).all()
            assert [session.slug for session in current] == ["95-2027-regular"]
            new_periods = db.execute(
                select(LegislatorServicePeriod, Legislator, District.code)
                .join(
                    Legislator, Legislator.id == LegislatorServicePeriod.legislator_id
                )
                .join(District, District.id == LegislatorServicePeriod.district_id)
                .where(
                    LegislatorServicePeriod.session_id == current[0].id,
                    LegislatorServicePeriod.is_current.is_(True),
                )
            ).all()
            assert len(new_periods) == 201

            # An early bill stays filed under the new Legislature, and its
            # placeholder author now points to the accepted roster member.
            assert db.get(Bill, bill_id).session_id == current[0].id
            author_key = db.scalar(
                select(Legislator.external_key)
                .join(Sponsorship)
                .where(Sponsorship.bill_id == bill_id)
            )
            assert author_key == roster_lrl.LRL_RECORD_URL.format(leg_id=newcomer_id)
            assert db.get(Legislator, placeholder_id) is None

            # Re-elected House and Senate members keep 1 identity, both periods,
            # their original slug and the official member profile they already use.
            for prior, chamber_type, code in staying:
                by_slug = (
                    db.execute(legislator_profile_stmt(legislator_slug=prior.slug))
                    .unique()
                    .one()[0]
                )
                by_id = (
                    db.execute(legislator_profile_stmt(legislator_id=prior.id))
                    .unique()
                    .one()[0]
                )
                assert by_slug.id == by_id.id == prior.id
                assert by_id.full_name == prior.full_name
                [serving] = by_id.service_periods
                assert serving.chamber.chamber_type == chamber_type
                assert serving.district.code == code
                assert serving.profile_url == prior_addresses[prior.id]
                periods = db.scalars(
                    select(LegislatorServicePeriod).where(
                        LegislatorServicePeriod.legislator_id == prior.id
                    )
                ).all()
                assert {p.is_current for p in periods} == {True, False}
                assert (
                    next(p for p in periods if not p.is_current).profile_url
                    == (prior_addresses[prior.id])
                )

            # A departing member keeps their history and is no longer current.
            left = db.scalars(
                select(LegislatorServicePeriod).where(
                    LegislatorServicePeriod.legislator_id == leaves[0].id
                )
            ).all()
            assert left and not any(p.is_current for p in left)

            # A new member's page shows only what the Library states.
            period, member, code = next(
                row for row in new_periods if row[1].full_name.startswith("Pat Member")
            )
            assert member.external_key.startswith("https://www.lrl.mn.gov/legdb/")
            assert period.profile_url == member.external_key
            assert period.party == "R"
            assert period.represented_city == "Brainerd"
            assert period.photo_url.endswith(".jpg")
            assert (period.email, period.phone, period.office_address) == (None,) * 3
            assert period.start_date is None and period.end_date is None

        # Running again the same day changes nothing.
        again = legislative_refresh.refresh_roster(
            object(), session_code="0952027", target="local", today=date(2027, 1, 4)
        )
        assert again["promoted_current_session"] is False
        assert again["roster"]["created"] == 0

        # A stale election list must not undo a replacement in a promoted term.
        with session_for(None) as db:
            before_replay = _snapshot(db)
        with monkeypatch.context() as patch:
            replay_rows, replay_records = full_house(
                keep={("house", "51A"): ("15518", "Howard", "Michael", "Mike Howard")}
            )
            serve(patch, replay_rows, replay_records)
            patch.setattr(
                roster_pdf,
                "fetch_roster_pdf_text",
                lambda **_: _pdf_text("2027-2028").rstrip() + "-elect",
            )
            patch.setattr(
                roster_pdf, "parse_roster_pdf", lambda _: _pdf_members(replay_rows)
            )
            replay = legislative_refresh.refresh_roster(
                object(), session_code="0952027", target="local", today=date(2027, 1, 5)
            )
            assert "seated roster" in replay["waiting"]
        with session_for(None) as db:
            assert _snapshot(db) == before_replay

        # Even if the new PDF arrives first, partial member pages from
        # a rolled-back attempt must not reach the library-backed stages.
        def not_ready(*args):
            args[-1]["url"] = "provisional profile"
            raise legislative_refresh._MemberPagesNotReady()

        monkeypatch.setattr(
            roster_pdf, "fetch_roster_pdf_text", lambda **_: _pdf_text("2027-2028")
        )
        fallback = read_library_roster(Source(), NEW)
        monkeypatch.setattr(
            roster_pdf,
            "parse_roster_pdf",
            lambda _: [m.roster_member() for m in fallback.members],
        )
        monkeypatch.setattr(legislative_refresh, "_save_member_page_roster", not_ready)
        monkeypatch.setattr(
            roster_lrl, "read_library_roster", lambda *_a, **_k: fallback
        )
        ran.clear()
        again = legislative_refresh.refresh_roster(
            object(), session_code="0952027", target="local", today=date(2027, 1, 4)
        )
        assert ran == [["bio", "service_end"]]
        assert again["promoted_current_session"] is False
        assert again["roster"]["created"] == 0
        outer.rollback()


def _rehearse(monkeypatch, connection, rows, records, pdf_years="2025-2026"):
    def session_for(_engine):
        return Session(bind=connection, join_transaction_mode="create_savepoint")

    class Source:
        def close(self):
            pass

    serve(monkeypatch, rows, records)
    monkeypatch.setattr(legislative_refresh, "Session", session_for)
    monkeypatch.setattr(
        legislative_refresh, "rate_limited_source_session", lambda *a, **k: Source()
    )
    monkeypatch.setattr(
        roster_pdf, "fetch_roster_pdf_text", lambda **_: _pdf_text(pdf_years)
    )
    monkeypatch.setattr(
        legislative_refresh,
        "_run_roster_stages",
        lambda *_: (_ for _ in ()).throw(AssertionError("no stage may run")),
    )
    return session_for


def _snapshot(db):
    return (
        [
            s.slug
            for s in db.scalars(
                select(LegislativeSession).where(LegislativeSession.is_current)
            )
        ],
        sorted(
            str(p.id)
            for p in db.scalars(
                select(LegislatorServicePeriod).where(
                    LegislatorServicePeriod.is_current
                )
            )
        ),
        db.scalar(select(func.count()).select_from(Legislator)),
    )


def test_a_short_library_list_changes_nothing(seed_database, monkeypatch):
    """68 of 134 House seats against last term's 134-seat PDF: nothing moves."""
    rows, records = full_house()
    house = [row for row in rows if row[2] == "house"][:68]
    senate = [row for row in rows if row[2] == "senate"]
    with get_engine().connect() as connection:
        outer = connection.begin()
        session_for = _rehearse(monkeypatch, connection, house + senate, records)
        with session_for(None) as db:
            before = _snapshot(db)
        with pytest.raises(LibraryRosterError, match="does not list 66 required seats"):
            legislative_refresh.refresh_roster(
                object(), session_code="0952027", target="local", today=date(2027, 1, 4)
            )
        with session_for(None) as db:
            assert _snapshot(db) == before
        outer.rollback()


def test_member_page_fallback_requires_every_seat_the_pdf_shows_held(monkeypatch):
    class Source:
        def close(self):
            pass

    held = [
        roster_pdf.RosterMember("house", "21A", "Knoll", "Chris", "R"),
        roster_pdf.RosterMember("senate", "22", "Munson", "Jeremy", "R"),
    ]
    asked = {}

    def read(_source, _definition, *, pdf_members=None):
        asked["members"] = pdf_members
        raise LibraryRosterError("stop here")

    def not_ready(*_args):
        raise legislative_refresh._MemberPagesNotReady()

    monkeypatch.setattr(
        legislative_refresh, "rate_limited_source_session", lambda *a, **k: Source()
    )
    monkeypatch.setattr(
        roster_pdf, "fetch_roster_pdf_text", lambda **_: _pdf_text("2027-2028")
    )
    monkeypatch.setattr(roster_pdf, "parse_roster_pdf", lambda _text: held)
    monkeypatch.setattr(legislative_refresh, "_save_member_page_roster", not_ready)
    monkeypatch.setattr(legislative_refresh, "_owe_roster_clearing", lambda _e: None)
    monkeypatch.setattr(roster_lrl, "read_library_roster", read)
    with pytest.raises(LibraryRosterError, match="stop here"):
        legislative_refresh.refresh_roster(
            object(), session_code="0952027", target="local", today=date(2027, 1, 4)
        )
    assert asked["members"] == held


def test_before_pdf_a_different_surname_cannot_replace_the_listed_member(monkeypatch):
    rows, records = full_house()
    identifier, _, chamber, seat = rows[0]
    records[identifier] = record("Pat Different", chamber, seat)
    serve(monkeypatch, rows, records)
    with pytest.raises(LibraryRosterError, match="different members"):
        read_library_roster(object(), NEW)


def test_members_elect_pdf_cannot_install_unverified_officeholders(monkeypatch):
    class Source:
        def close(self):
            pass

    rows, records = full_house(
        keep={("house", "51A"): ("15518", "Howard", "Michael", "Mike Howard")}
    )
    pdf = _pdf_members(rows)
    pages = {
        roster_lrl.LRL_SESSION_LIST_URL.format(number=95): listing(rows).replace(
            "2027-Present   (District 51A)", "2023-Present  2026  (District 51A)"
        ),
        **{roster_lrl.LRL_RECORD_URL.format(leg_id=k): v for k, v in records.items()},
    }
    monkeypatch.setattr(roster_lrl, "fetch_text", lambda _s, url: pages[url])
    monkeypatch.setattr(
        legislative_refresh, "rate_limited_source_session", lambda *a, **k: Source()
    )
    monkeypatch.setattr(
        roster_pdf,
        "fetch_roster_pdf_text",
        lambda **_: _pdf_text("2027-2028").rstrip() + "-elect",
    )
    monkeypatch.setattr(roster_pdf, "parse_roster_pdf", lambda _: pdf)
    monkeypatch.setattr(
        legislative_refresh,
        "_save_member_page_roster",
        lambda *args: pytest.fail("Not a seated roster"),
    )
    monkeypatch.setattr(legislative_refresh, "_owe_roster_clearing", lambda _e: None)
    read = roster_lrl.read_library_roster

    def verify(*args, **kwargs):
        roster = read(*args, **kwargs)
        assert roster.unlisted_seats == [("house", "51A")]
        assert roster.counts() == {"house": 133, "senate": 67}
        assert all(m.member_id != "15518" for m in roster.members)
        raise LibraryRosterError("verified before write")

    monkeypatch.setattr(roster_lrl, "read_library_roster", verify)
    with pytest.raises(LibraryRosterError, match="verified before write"):
        legislative_refresh.refresh_roster(
            object(), session_code="0952027", target="local", today=date(2027, 1, 4)
        )


def test_election_crosscheck_keeps_all_other_guards(monkeypatch):
    rows, records = full_house(
        keep={("house", "51A"): ("15518", "Howard", "Michael", "Mike Howard")}
    )
    pdf = _pdf_members(rows)
    serve(monkeypatch, rows, records)
    assert len(read_library_roster(object(), NEW, pdf_members=pdf).members) == 201

    def preview():
        return read_library_roster(object(), NEW, pdf_members=pdf, members_elect=True)

    assert preview().unlisted_seats == [("house", "51A")]
    without = [r for r in rows if r[0] != "15518"]
    serve(monkeypatch, without, records)
    assert preview().unlisted_seats == [("house", "51A")]
    serve(monkeypatch, without[1:], records)
    with pytest.raises(LibraryRosterError, match="required seats"):
        preview()
    serve(monkeypatch, [*rows, next(r for r in rows if r[0] == "15518")], records)
    with pytest.raises(LibraryRosterError, match="twice"):
        preview()
    other = [("99981", "New, Pat", "house", "51A"), *without]
    serve(monkeypatch, other, {**records, "99981": record("Pat New", "house", "51A")})
    with pytest.raises(LibraryRosterError):
        preview()
