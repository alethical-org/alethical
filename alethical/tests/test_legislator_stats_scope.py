"""Verify exact session stats selection across Minnesota's term change."""

from dataclasses import asdict

import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.orm import sessionmaker

from alethical.db import models as m
from alethical.db import session as db_session
from alethical.pipeline.sessions import SESSION_DEFINITIONS

REGULAR = "94-2025-regular"
SPECIAL = "94-2025-special-1"
UPCOMING = "95-2027-regular"
VOTES = {REGULAR: 91, SPECIAL: 15, UPCOMING: 0}
PARTIES = {REGULAR: "DFL", SPECIAL: "Republican", UPCOMING: "Independent"}
NAME = "Session Stats Probe"
SLUG = "session-stats-probe"


@pytest.fixture
def stats_scope(seed_database, monkeypatch):
    # Real request dependency and separate Sessions, sharing only the disposable
    # test transaction so the additional rows never reach another test.
    with (
        db_session.get_engine().connect() as connection,
        connection.begin() as transaction,
    ):
        sessions = sessionmaker(
            bind=connection, join_transaction_mode="create_savepoint"
        )
        with sessions() as db:
            regular = db.scalar(
                select(m.LegislativeSession).where(m.LegislativeSession.slug == REGULAR)
            )
            district = db.scalar(
                select(m.District).where(
                    m.District.jurisdiction_id == regular.jurisdiction_id
                )
            )
            ids = {}
            for code in ("0942025", "1942025", "0952027"):
                definition = SESSION_DEFINITIONS[code]
                term = db.scalar(
                    select(m.LegislativeSession).where(
                        m.LegislativeSession.slug == definition.slug
                    )
                )
                if term is None:
                    values = asdict(definition)
                    values["session_type"] = m.SessionType(values["session_type"])
                    term = m.LegislativeSession(
                        jurisdiction_id=regular.jurisdiction_id, **values
                    )
                    db.add(term)
                    db.flush()
                ids[definition.slug] = term.id
            member = m.Legislator(
                jurisdiction_id=regular.jurisdiction_id,
                slug=SLUG,
                external_key=SLUG,
                full_name=NAME,
                sort_name=NAME,
            )
            db.add(member)
            db.flush()
            member_id = member.id
            for slug, session_id in ids.items():
                db.add(
                    m.LegislatorServicePeriod(
                        legislator_id=member_id,
                        session_id=session_id,
                        chamber_id=district.chamber_id,
                        district_id=district.id,
                        party=PARTIES[slug],
                        is_current=True,
                    )
                )
            # Store the special-session row first to expose insertion-order reliance.
            for slug in (SPECIAL, REGULAR, UPCOMING):
                db.add(
                    m.LegislatorStats(
                        legislator_id=member_id,
                        session_id=ids[slug],
                        chief_bill_count=77,
                        total_bill_count=99,
                        vote_record_count=VOTES[slug],
                        committee_count=3 if slug == REGULAR else 1,
                    )
                )
            for slug, role in (
                (REGULAR, m.SponsorshipRole.chief_author),
                (SPECIAL, m.SponsorshipRole.co_author),
            ):
                bill = m.Bill(
                    session_id=ids[slug],
                    chamber_id=district.chamber_id,
                    title="Test bill",
                    file_type="HF",
                    file_number=98763,
                    bill_key=f"{slug}-HF98763",
                )
                db.add(bill)
                db.flush()
                db.add(
                    m.Sponsorship(legislator_id=member_id, bill_id=bill.id, role=role)
                )
            db.commit()
        monkeypatch.setattr(db_session, "get_session_factory", lambda: sessions)
        try:
            yield sessions, member_id, ids
        finally:
            transaction.rollback()


def public_member(client, route, session=None):
    params = {"session": session} if session else {}
    if route == "profile":
        response = client.get(
            f"/api/v1/legislators/{SLUG}",
            params={"include": "current_service,stats", **params},
        )
        assert response.status_code == 200
        return response.json()["data"]
    response = client.get("/api/v1/legislators", params={"q": NAME, **params})
    assert response.status_code == 200
    (member,) = response.json()["data"]
    return member


def assert_counts(member, slug):
    assert member["current_service"]["party"] == PARTIES[slug]
    assert member["stats"] == {
        "chief_bill_count": 1,
        "total_bill_count": 2,
        "vote_record_count": VOTES[slug],
        "committee_count": 3 if slug == REGULAR else 1,
    }


@pytest.mark.parametrize("route", ["directory", "profile"])
def test_public_reader_uses_exact_session_before_and_after_switch(
    client, stats_scope, route
):
    sessions, member_id, ids = stats_scope
    assert_counts(public_member(client, route), REGULAR)
    for slug in (SPECIAL, UPCOMING, REGULAR, SPECIAL):
        assert_counts(public_member(client, route, slug), slug)
    with sessions.begin() as db:
        db.execute(
            update(m.LegislativeSession)
            .where(m.LegislativeSession.is_current.is_(True))
            .values(is_current=False)
        )
        db.execute(
            update(m.LegislativeSession)
            .where(m.LegislativeSession.id == ids[UPCOMING])
            .values(is_current=True)
        )
    assert_counts(public_member(client, route), UPCOMING)
    assert_counts(public_member(client, route, SPECIAL), SPECIAL)
    with sessions.begin() as db:
        db.execute(
            delete(m.LegislatorStats).where(
                m.LegislatorStats.legislator_id == member_id,
                m.LegislatorStats.session_id == ids[UPCOMING],
            )
        )
    no_stats = public_member(client, route)
    assert no_stats["stats"]["vote_record_count"] == 0
    assert no_stats["stats"]["committee_count"] == 0
    assert no_stats["stats"]["total_bill_count"] == 2


@pytest.mark.parametrize("route", ["directory", "profile", "district"])
def test_scoped_queries_after_a_member_is_already_loaded(stats_scope, route):
    sessions, member_id, ids = stats_scope
    with sessions() as db:
        member = db.scalar(
            m.legislator_directory_stmt(ids[REGULAR]).where(
                m.Legislator.id == member_id
            )
        )
        assert [stat.session_id for stat in member.stats] == [ids[REGULAR]]
        if route == "directory":
            row = db.scalar(
                m.legislator_directory_stmt(ids[SPECIAL]).where(
                    m.Legislator.id == member_id
                )
            )
        elif route == "profile":
            row, _ = (
                db.execute(
                    m.legislator_profile_stmt(
                        legislator_id=member_id, session_slug=SPECIAL
                    )
                )
                .unique()
                .one()
            )
        else:
            period = db.scalar(
                m.find_my_legislator_stmt(
                    ids[SPECIAL], [member.service_periods[0].district_id]
                ).where(m.LegislatorServicePeriod.legislator_id == member_id)
            )
            row = period.legislator
        assert [stat.session_id for stat in row.stats] == [ids[SPECIAL]]
