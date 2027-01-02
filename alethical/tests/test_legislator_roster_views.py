# ruff: noqa: F811
from collections import Counter
from datetime import UTC, date, datetime

from sqlalchemy import select

from alethical.api.routers import legislator_rosters
from alethical.api.services import finance_people, roster_names
from alethical.api.services.finance_people import directory
from alethical.db import models as m
from alethical.pipeline.roster_lrl import SEATS
from alethical.tests.finance_fixtures import finance_api, finance_db  # noqa: F401
from alethical.tests.test_finance_people import service_member

BASE = "/api/v1/legislator-rosters"


def test_incoming_snapshot_accounts_for_every_seat_before_term_start():
    snapshot = legislator_rosters._incoming_snapshot()
    rows = snapshot["members"]
    assert snapshot["term_start"] == "2027-01-04"
    assert "2027-01-01" <= snapshot["checked_on"] < snapshot["term_start"]
    assert snapshot["departure"] == {
        "member_id": "15518",
        "name": "Mike Howard",
        "district_code": "51A",
        "chamber": "house",
        "effective_on": "2027-01-03",
    }
    assert all(row["member_id"] != "15518" for row in rows)
    assert len(rows) == 200
    assert len({row["photo_url"] for row in rows}) == 200
    assert all(
        row["photo_url"].startswith(
            "https://www.leg.mn.gov/archive/legdb/MemberPhotos/ls95/thumbnails/"
        )
        for row in rows
    )
    assert Counter(
        (row["chamber"], row["district_code"]) for row in [*rows, snapshot["departure"]]
    ) == {(chamber, seat): 1 for chamber, seats in SEATS.items() for seat in seats}
    assert len({row["member_id"] for row in rows}) == 200
    for row in rows:
        assert row["record_url"] == (
            "https://www.lrl.mn.gov/legdb/fulldetail?id=" + row["member_id"]
        )


def test_preview_reports_pending_after_term_start_until_promotion(
    finance_api, finance_db, monkeypatch
):
    finance_api.headers.pop("Authorization")
    old = finance_db.scalar(
        select(m.LegislativeSession).where(m.LegislativeSession.is_current)
    )
    upcoming = m.LegislativeSession(
        jurisdiction_id=old.jurisdiction_id,
        slug="95-2027-regular",
        name="95th Legislature",
        session_number=95,
        session_type=m.SessionType.regular,
        year_start=2027,
        year_end=2028,
        is_current=False,
    )
    finance_db.add(upcoming)
    finance_db.flush()
    monkeypatch.setattr(
        legislator_rosters, "read_time", lambda: datetime(2027, 1, 4, 5, 59, tzinfo=UTC)
    )
    before = finance_api.get(f"{BASE}/incoming")
    assert before.status_code == 200
    assert before.headers["cache-control"] == "no-store"
    assert len(before.json()["data"]["members"]) == 200
    assert before.json()["data"]["status"] == "scheduled"
    monkeypatch.setattr(
        legislator_rosters, "read_time", lambda: datetime(2027, 1, 4, 6, 0, tzinfo=UTC)
    )
    pending = finance_api.get(f"{BASE}/incoming")
    assert pending.json()["data"]["status"] == "pending"
    assert pending.json()["data"]["members"] == before.json()["data"]["members"]
    current = finance_api.get("/api/v1/legislators")
    assert current.status_code == 200
    assert current.json()["verification_pending"] is True
    assert current.json()["data"] == []
    assert current.json()["page"]["total"] is None
    assert current.headers["cache-control"] == "no-store"
    assert old.is_current and not upcoming.is_current
    old.is_current = False
    upcoming.is_current = True
    finance_db.flush()
    after = finance_api.get(f"{BASE}/incoming")
    assert after.json()["data"] is None


def test_research_current_roster_reports_its_own_verified_phase(
    finance_api, finance_db, monkeypatch
):
    member = service_member(finance_db, "outgoing-research-member")
    old_period = member.service_periods[0]
    old_period.is_current = True
    old = finance_db.scalar(
        select(m.LegislativeSession).where(m.LegislativeSession.is_current)
    )
    old_period.session = old
    new = m.LegislativeSession(
        jurisdiction_id=old.jurisdiction_id,
        slug="95-2027-regular",
        name="95th Legislature",
        session_number=95,
        session_type=m.SessionType.regular,
        year_start=2027,
        year_end=2028,
        is_current=False,
    )
    finance_db.add(new)
    finance_db.flush()
    now = datetime(2027, 1, 4, 5, 59, tzinfo=UTC)
    monkeypatch.setattr(finance_people, "read_time", lambda: now)
    # A full roster can put this member beyond the first page.
    params = {
        "type": "legislators",
        "service": "current",
        "verify_roster": "true",
        "q": member.full_name,
    }
    before = finance_api.get("/api/v1/finance/people", params=params).json()["data"]
    assert before["roster_status"] == "scheduled"
    assert str(member.id) in {row["id"] for row in before["rows"]}

    now = datetime(2027, 1, 4, 6, tzinfo=UTC)
    pending = finance_api.get("/api/v1/finance/people", params=params).json()["data"]
    assert pending["roster_status"] == "pending"
    assert pending["rows"] == []

    old.is_current = False
    new.is_current = True
    house = finance_db.scalar(select(m.Chamber).where(m.Chamber.slug == "house"))

    def district(code):
        seat = finance_db.scalar(
            select(m.District).where(
                m.District.chamber_id == house.id, m.District.code == code
            )
        )
        if seat is None:
            seat = m.District(
                jurisdiction_id=old.jurisdiction_id,
                chamber_id=house.id,
                code=code,
                label=code,
            )
            finance_db.add(seat)
            finance_db.flush()
        return seat

    period = m.LegislatorServicePeriod(
        session_id=new.id,
        chamber_id=house.id,
        district_id=district("51B").id,
        is_current=True,
    )
    member.service_periods.append(period)
    finance_db.flush()
    after = finance_api.get("/api/v1/finance/people", params=params).json()["data"]
    assert after["roster_status"] == "promoted"
    # Never rely on the first seed district, which may itself be 51A.
    assert after["unconfirmed_51a"] is True, old_period.district.code
    # A member outside the filtered result must still clear the notice.
    period.district_id = district("51A").id
    finance_db.flush()
    filled = finance_api.get(
        "/api/v1/finance/people", params={**params, "q": "no match"}
    ).json()["data"]
    assert filled["unconfirmed_51a"] is False
    assert str(member.id) in {row["id"] for row in after["rows"]}
    assert len({before["version"], pending["version"], after["version"]}) == 3
    former = finance_api.get(
        "/api/v1/finance/people", params={**params, "service": "former"}
    ).json()["data"]
    assert "roster_status" not in former


def test_past_roster_returns_only_public_fields_for_dated_departures(
    finance_api, finance_db
):
    finance_api.headers.pop("Authorization")
    former = service_member(finance_db, "past-roster-ended")
    period = former.service_periods[0]
    period.end_date = date(2025, 6, 1)
    period.party = "DFL"
    period.photo_url = (
        "https://www.lrl.mn.gov/legdb/MemberPhotos/ls94/thumbnails/past.jpg"
    )
    service_member(finance_db, "past-roster-unconfirmed")
    finance_db.flush()

    response = finance_api.get(f"{BASE}/past", params={"q": "past-roster"})
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["total"] == 1
    [row] = data["members"]
    assert row == {
        "id": str(former.id),
        "slug": former.slug,
        "name": former.full_name,
        "chamber": period.chamber.chamber_type.value,
        "district": period.district.code,
        "photo_url": period.photo_url,
        "party": "DFL",
        "start_date": None,
        "end_date": "2025-06-01",
        "bill_count": 0,
        "later_service": False,
    }


def test_past_filters_share_one_set_of_counts_and_order(finance_api, finance_db):
    finance_api.headers.pop("Authorization")
    chambers = {
        row.chamber_type.value: row for row in finance_db.scalars(select(m.Chamber))
    }
    for name, chamber, party in (
        ("Zed Filterpast", "senate", "Independent Republican"),
        ("Amy Filterpast", "house", "DFL"),
        ("Bo Filterpast", "house", "R"),
    ):
        member = service_member(finance_db, name.lower().replace(" ", "-"))
        member.full_name = name
        period = member.service_periods[0]
        period.chamber = chambers[chamber]
        period.party = party
        period.end_date = date(2025, 6, 1)
    finance_db.flush()

    def read(**params):
        response = finance_api.get(f"{BASE}/past", params={"q": "filterpast", **params})
        assert response.status_code == 200, response.text
        data = response.json()["data"]
        return (
            [row["name"] for row in data["members"]],
            data["total"],
            data["chamber_counts"],
        )

    assert read() == (
        ["Amy Filterpast", "Bo Filterpast", "Zed Filterpast"],
        3,
        {"house": 2, "senate": 1},
    )
    # Choosing a chamber narrows the cards, never the counts beside the choices.
    assert read(chamber="house", limit=1) == (
        ["Amy Filterpast"],
        2,
        {"house": 2, "senate": 1},
    )
    assert read(chamber="house", limit=1, offset=1)[0] == ["Bo Filterpast"]
    assert read(party="R") == (
        ["Bo Filterpast", "Zed Filterpast"],
        2,
        {"house": 1, "senate": 1},
    )
    assert read(party="R", chamber="house")[0] == ["Bo Filterpast"]
    assert finance_api.get(f"{BASE}/past", params={"party": "Green"}).status_code == 422


def test_rosters_count_held_bills_and_keep_a_missing_profile_unknown(
    finance_api, finance_db, monkeypatch
):
    finance_api.headers.pop("Authorization")
    known = service_member(finance_db, "incoming-with-bills")
    period = known.service_periods[0]
    period.profile_url = "https://www.house.mn.gov/members/profile/15513"
    finance_db.flush()
    monkeypatch.setattr(
        legislator_rosters,
        "_bill_counts",
        lambda _db, ids: {str(id_): 116 for id_ in ids},
    )
    rows = {
        row["member_id"]: row
        for row in finance_api.get(f"{BASE}/incoming").json()["data"]["members"]
    }
    assert rows["15513"]["bill_count"] == 116
    # Natalie Barnes is new: her own page, and no count, as a zero would be invented.
    assert rows["15684"]["profile_slug"] == "natalie-barnes"
    assert rows["15684"]["bill_count"] is None
    period.end_date = date(2025, 6, 1)
    finance_db.flush()
    past = finance_api.get(f"{BASE}/past", params={"q": "incoming-with-bills"})
    assert [row["bill_count"] for row in past.json()["data"]["members"]] == [116]


def test_past_pages_refuse_a_version_from_before_a_departure(finance_api, finance_db):
    finance_api.headers.pop("Authorization")
    for slug in ("02-paging-member", "03-paging-member"):
        member = service_member(finance_db, slug)
        member.service_periods[0].end_date = date(2025, 6, 1)
    finance_db.flush()
    params = {"q": "paging-member", "limit": 1}
    first = finance_api.get(f"{BASE}/past", params=params).json()["data"]
    assert first["members"][0]["slug"] == "02-paging-member"
    # A public roster must not disclose or react to unrelated person updates.
    finance_db.add(m.PublicPerson(name="Unrelated Person", identity_evidence={}))
    finance_db.flush()
    assert (
        finance_api.get(f"{BASE}/past", params=params).json()["data"]["version"]
        == first["version"]
    )
    assert (
        finance_api.get(
            f"{BASE}/past", params={**params, "offset": 1, "version": first["version"]}
        ).json()["data"]["members"][0]["slug"]
        == "03-paging-member"
    )

    member = service_member(finance_db, "01-paging-member")
    member.service_periods[0].end_date = date(2025, 6, 1)
    finance_db.flush()

    stale = finance_api.get(
        f"{BASE}/past", params={**params, "offset": 1, "version": first["version"]}
    )
    assert stale.status_code == 409
    assert stale.json()["type"].endswith("/records-changed")
    fresh = finance_api.get(f"{BASE}/past", params=params).json()["data"]
    assert fresh["version"] != first["version"]
    assert fresh["members"][0]["slug"] == "01-paging-member"


def test_past_search_matches_exact_seat_before_paging(finance_api, finance_db):
    finance_api.headers.pop("Authorization")
    chamber = finance_db.scalar(
        select(m.Chamber).where(m.Chamber.chamber_type == m.ChamberType.house)
    )
    for code in ("01A", "11A"):
        member = service_member(finance_db, f"past-seat-{code}")
        seat = finance_db.scalar(
            select(m.District).filter_by(chamber_id=chamber.id, code=code)
        ) or m.District(
            chamber_id=chamber.id,
            jurisdiction_id=chamber.jurisdiction_id,
            code=code,
            label=f"District {code}",
        )
        period = member.service_periods[0]
        period.chamber = chamber
        period.district = seat
        period.end_date = date(2025, 6, 1)
    finance_db.flush()
    # A newer stint cannot lend its seat or dates to a historical match.
    first = finance_db.scalar(select(m.Legislator).filter_by(slug="past-seat-01A"))
    first.service_periods.append(
        m.LegislatorServicePeriod(
            session_id=period.session_id,
            chamber_id=chamber.id,
            district_id=period.district_id,
            period_sequence=2,
            is_current=False,
            end_date=date(2025, 7, 1),
        )
    )
    finance_db.flush()
    for query in ("1a", "House District 1A", "01A", "house 1a"):
        response = finance_api.get(f"{BASE}/past", params={"q": query, "limit": 1})
        data = response.json()["data"]
        assert data["total"] == 1
        assert data["members"][0]["district"] == "01A"
        assert data["members"][0]["end_date"] == "2025-06-01"
        assert data["members"][0]["later_service"] is True
    latest = finance_api.get(f"{BASE}/past", params={"q": first.full_name})
    assert latest.json()["data"]["members"][0]["end_date"] == "2025-07-01"
    assert latest.json()["data"]["members"][0]["later_service"] is False


def test_94th_current_roster_spans_the_first_three_days_of_january(finance_db):
    member = service_member(finance_db, "outgoing-january-member")
    period = member.service_periods[0]
    period.is_current = True
    period.end_date = date(2027, 1, 3)
    period.session.year_start = 2025
    period.session.year_end = 2026
    finance_db.flush()

    for day in (1, 2, 3):
        result = directory(
            finance_db,
            query=member.full_name,
            type="legislators",
            service="current",
            rows_only=True,
            now=datetime(2027, 1, day, 18, tzinfo=UTC),
        )
        assert result["total"] == 1

    # The ended term is not evidence of a departure while rollover is pending.
    for service in ("current", "former"):
        result = directory(
            finance_db,
            query=member.full_name,
            type="legislators",
            service=service,
            rows_only=True,
            now=datetime(2027, 1, 4, 6, 0, tzinfo=UTC),
        )
        assert result["total"] == 0


def test_returning_profiles_require_unique_official_ids(finance_db):
    returning = service_member(finance_db, "test-returning")
    returning.service_periods[
        0
    ].profile_url = "https://www.house.mn.gov/members/profile/99998"
    other = service_member(finance_db, "test-other")
    other.service_periods[0].profile_url = "https://example.org/profile/99998"
    finance_db.flush()
    assert roster_names.official_profiles(finance_db)["99998"].slug == returning.slug
    other.service_periods[
        0
    ].profile_url = "https://www.lrl.mn.gov/legdb/fulldetail?id=99998"
    finance_db.flush()
    assert "99998" not in roster_names.official_profiles(finance_db)


def test_search_names_match_the_public_preview_or_departure():
    snapshot = legislator_rosters._incoming_snapshot()
    public_names = {
        row["member_id"]: row["name"]
        for row in [*snapshot["members"], snapshot["departure"]]
    }
    assert len(roster_names._NAMES) == 19
    for number, (held, incoming) in roster_names._NAMES.items():
        assert held and held != incoming
        assert incoming == public_names[number]


def test_conflicting_state_ids_cannot_lend_a_search_name(finance_db):
    member = service_member(finance_db, "conflicting-profile")
    period = member.service_periods[0]
    period.profile_url = "https://www.senate.mn/members/member_bio.html?leg_id=10142"
    member.full_name = "D. Scott Dibble"
    finance_db.flush()
    assert roster_names.search_names(finance_db)[member.id] == ["Scott Dibble"]
    assert not roster_names.matching_ids(" , - ", roster_names.search_names(finance_db))
    member.service_periods.append(
        m.LegislatorServicePeriod(
            session_id=period.session_id,
            chamber_id=period.chamber_id,
            district_id=period.district_id,
            period_sequence=2,
            is_current=False,
            profile_url="https://www.lrl.mn.gov/legdb/fulldetail?id=10403",
        )
    )
    finance_db.flush()
    assert member.id not in roster_names.search_names(finance_db)


def test_both_verified_names_find_one_profile_even_when_the_preview_is_gone(
    finance_api, finance_db, monkeypatch
):
    monkeypatch.setattr(
        legislator_rosters, "read_time", lambda: datetime(2027, 1, 1, 18, tzinfo=UTC)
    )
    monkeypatch.setattr(finance_people, "read_time", legislator_rosters.read_time)
    current = finance_db.scalar(
        select(m.LegislativeSession).where(m.LegislativeSession.is_current)
    )
    member = service_member(finance_db, "held-finke")
    member.full_name = "Leigh Finke"
    period = member.service_periods[0]
    period.session = current
    period.is_current = True
    period.profile_url = "https://www.house.mn.gov/members/profile/15575"
    other = service_member(finance_db, "different-finke")
    other.full_name = member.full_name
    other.service_periods[0].profile_url = "https://example.org/members/profile/15575"
    finance_db.flush()

    def preview():
        members = finance_api.get(f"{BASE}/incoming").json()["data"]["members"]
        return next(m for m in members if m["member_id"] == "15575")

    assert preview()["profile_slug"] == member.slug
    assert preview()["name"] == "Leigh Dawn Finke"
    assert preview()["search_names"] == ["Leigh Finke"]
    params = {"q": "Leigh Dawn Finke", "type": "legislators", "service": "current"}
    public = finance_api.get("/api/v1/legislators", params={"q": params["q"]}).json()[
        "data"
    ]
    assert [
        (r["slug"], r["full_name"], r["search_names"])
        for r in public
        if r["slug"] == member.slug
    ] == [(member.slug, "Leigh Finke", ["Leigh Dawn Finke"])]
    rows = finance_api.get("/api/v1/finance/people", params=params).json()["data"][
        "rows"
    ]
    assert member.slug in {r["slug"] for r in rows}
    assert other.slug not in {r["slug"] for r in rows}
    other.service_periods[
        0
    ].profile_url = "https://www.lrl.mn.gov/legdb/fulldetail?id=15575"
    finance_db.flush()
    assert not preview().get("search_names")
    assert preview()["profile_slug"] is None
    other.service_periods[0].profile_url = None
    monkeypatch.setattr(
        legislator_rosters, "incoming_roster_status", lambda *_: "promoted"
    )
    member.full_name = "Leigh Dawn Finke"
    finance_db.flush()
    assert finance_api.get(f"{BASE}/incoming").json()["data"] is None
    after = finance_api.get("/api/v1/legislators", params={"q": "Leigh Finke"}).json()[
        "data"
    ]
    assert next(r for r in after if r["slug"] == member.slug)["search_names"] == [
        "Leigh Finke"
    ]
    period.is_current = False
    period.end_date = date(2026, 12, 31)
    member.full_name = "Leigh Finke"
    finance_db.flush()
    past = finance_api.get(f"{BASE}/past", params={"q": params["q"]}).json()["data"]
    assert member.slug in {r["slug"] for r in past["members"]}


def test_a_new_member_has_a_page_before_taking_office_and_keeps_its_address(
    finance_api, finance_db, monkeypatch
):
    finance_api.headers.pop("Authorization")
    monkeypatch.setattr(
        legislator_rosters, "read_time", lambda: datetime(2027, 1, 1, 18, tzinfo=UTC)
    )
    address = "/api/v1/legislators/natalie-barnes"
    page = finance_api.get(address)
    assert page.status_code == 200
    data = page.json()["data"]
    assert data["full_name"] == "Natalie Barnes"
    assert data["incoming_service"]["term_start"] == "2027-01-04"
    assert data["incoming_service"]["record_url"].endswith("fulldetail?id=15684")
    # Nothing here may read as a seat held now or as a count.
    assert not {"current_service", "last_service", "stats", "committees"} & set(data)
    # Accents stay in the address, as they will once the profile is created.
    assert (
        finance_api.get("/api/v1/legislators/amáda-márquez-simula").status_code == 200
    )
    assert finance_api.get("/api/v1/legislators/nobody-here").status_code == 404

    # The seated roster may spell the name differently. The old address still opens.
    seated = service_member(finance_db, "nat-barnes")
    period = seated.service_periods[0]
    period.profile_url = "https://www.house.mn.gov/members/profile/15684"
    finance_db.flush()
    after = finance_api.get(address).json()["data"]
    assert after["slug"] == "nat-barnes"
    assert "incoming_service" not in after

    # Seated, yet no profile carries the number: no page is honest.
    period.profile_url = None
    finance_db.flush()
    monkeypatch.setattr(
        legislator_rosters, "incoming_roster_status", lambda *_: "promoted"
    )
    assert finance_api.get(address).status_code == 404
