"""Research rows preserve source identities, filed names and the scope of each count."""

# ruff: noqa: F811
import pytest
from fastapi import HTTPException
from alethical.api.services import investigation_research as research
from alethical.db import models as m
from alethical.pipeline import election_outcomes
from alethical.tests.test_election_finance_outcomes import reviewed_race  # noqa: F401
from alethical.tests.test_election_finance_reads import comparison, spending  # noqa: F401
from alethical.tests.finance_fixtures import finance_api, finance_db  # noqa: F401
from alethical.tests.test_election_comparison_reads import published  # noqa: F401
from alethical.tests.test_election_comparison_reads import _snapshot, _race, _current
from alethical.tests.test_finance_legislative_reads import _bill
from alethical.tests.test_finance_workspace import api  # noqa: F401
from alethical.tests.test_lobbying_api import _pair


def test_race_and_result_rows_preserve_missing_votes_and_write_in(
    finance_db, published
):
    def page(tab, **options):
        scope = {
            "topic": "elections",
            "tab": tab,
            "year": 2026,
            "q": "Attorney General",
        }
        return research.read(finance_db, scope, **options)["findings"][0]

    archive = research.read(
        finance_db, {"topic": "elections", "tab": "historical-elections"}
    )["findings"][0]
    assert {
        key: archive["fields"][key]
        for key in ("held_races", "held_candidates", "races_with_votes")
    } == {"held_races": 1, "held_candidates": 2, "races_with_votes": 1}
    race = page("races-and-candidates")
    rows = race["candidates"]
    assert [r["name"] for r in rows] == [
        "José Example",
        "Another Candidate",
        "WRITE-IN",
    ]
    assert rows[2]["write_in"] is True
    assert all("path" not in r and r["accounts"] == [] for r in rows)
    assert (
        page("races-and-candidates", ids=[race["id"]], freeze=True)["id"] == race["id"]
    )
    results = page("results")["candidates"]
    assert [r["votes"] for r in results] == [7, None, 0]
    assert all(r["outcome"] is None for r in results)

    scope = {
        "topic": "elections",
        "tab": "results",
        "year": 2026,
        "q": "Attorney General",
    }
    page_data = research.read(finance_db, scope)
    version = page_data["source_version"]
    group = page_data["findings"][0]
    write_in = results[2]["selection_id"]
    first = results[0]["selection_id"]
    kept = research.resolve_findings(
        finance_db, scope, version, [first, write_in, group["id"]]
    )["findings"]
    assert {r["id"] for r in kept} == {first, write_in, group["id"]}
    named = next(r for r in kept if r["id"] == first)
    assert named["fields"]["votes"] == 7
    assert "reported_votes" not in named["fields"]
    assert named["citations"][0]["source_url"] == group["citations"][0]["source_url"]
    assert next(r["fields"]["votes"] for r in kept if r["id"] == write_in) == 0
    for bad in (group["id"] + ":candidate:99", group["id"] + ":candidate:-1"):
        with pytest.raises(HTTPException, match="outside this list"):
            research.resolve_findings(finance_db, scope, version, [bad])
    with pytest.raises(HTTPException, match="outside this list"):
        research.resolve_findings(
            finance_db, {**scope, "q": "unrelated race"}, version, [first]
        )
    with pytest.raises(HTTPException, match="source has changed"):
        research.resolve_findings(finance_db, scope, "stale", [first])


def test_race_shows_only_checked_campaign_accounts_and_outcome_sources(
    finance_db, reviewed_race
):
    def candidates(tab):
        return research.read(finance_db, {"topic": "elections", "tab": tab})[
            "findings"
        ][0]["candidates"]

    _, _, _, request, _ = reviewed_race
    election_outcomes.record_decision(finance_db, **request())
    finance_db.commit()
    race = candidates("races-and-candidates")
    assert [a["path"] for a in race[0]["accounts"]] == ["/money/committees/-101"]
    assert race[1]["accounts"] == []
    results = candidates("results")
    assert results[0]["outcome"] == "elected"
    assert results[0]["outcome_source"].startswith("https://www.sos.mn.gov/")
    assert results[1]["outcome"] is None
    assert "outcome_source" not in results[1]


def test_district_search_preserves_the_office_and_excludes_the_write_in_group(
    finance_db,
):
    snapshot = _snapshot(finance_db)
    district = _race(finance_db, label="State Representative District 99A")
    district.payload = {**district.payload, "district": "99A"}
    _current(finance_db, snapshot.id)
    finance_db.commit()
    records = research.read(
        finance_db,
        {"topic": "elections", "tab": "districts", "q": "State Representative"},
    )["findings"]
    assert len(records) == 1
    assert records[0]["title"] == "99A"
    assert records[0]["fields"]["held_candidates"] == 2
    assert records[0]["fields"]["offices"] == district.label


def test_committee_referrals_only_link_named_committees_on_referral_actions(finance_db):
    bill = _bill(finance_db)
    committee = m.Committee(
        chamber_id=bill.chamber_id, session_id=bill.session_id, name="Source committee"
    )
    finance_db.add(committee)
    finance_db.flush()
    for i, action in enumerate(("Referred", "Re-referred to Source committee")):
        finance_db.add(
            m.BillAction(
                bill_id=bill.id,
                chamber_id=bill.chamber_id,
                committee_id=committee.id,
                action_number=990001 + i,
                action_text=action,
                committee_name=committee.name,
            )
        )
    finance_db.commit()
    record = research.read(
        finance_db, {"topic": "bills", "tab": "committees", "q": committee.name}
    )["findings"][0]
    assert record["fields"]["bills_referred"] == 1
    assert record["referred_bills"] == [bill.bill_key]
    assert record["path"] == f"/legislature/committees/{committee.id}/members"


def test_lobby_registration_keeps_the_clients_filed_name_and_denominator(finance_db):
    active, _, _ = _pair(finance_db)
    association = finance_db.get(m.LobbyistAssociation, (active.id, "141", 1))
    association.principal_name = "Name exactly as filed"
    finance_db.commit()
    records = research.read(
        finance_db,
        {"topic": "lobbying", "tab": "registrations", "q": "Name exactly as filed"},
    )["findings"]
    assert all(r["fields"]["name_as_listed"] != r["title"] for r in records)
    assert any(r["fields"]["name_as_listed"] != r["fields"]["client"] for r in records)
    overview = research.read(finance_db, {"topic": "lobbying", "tab": "overview"})[
        "findings"
    ]
    assert all(
        r["fields"]["registered_lobbyists"] == active.row_count for r in overview
    )
    assert all(
        r["fields"]["represented_with_spending"]
        <= r["fields"]["represented_organizations"]
        for r in overview
    )


def test_saved_election_report_checks_its_own_selected_rows(
    api, finance_api, finance_db, published
):
    from uuid import uuid4

    from alethical.tests.test_finance_workspace import post

    def request(*args, **kwargs):
        # Each test request reuses the finance fixture's pinned outer transaction.
        finance_db.connection()
        return api(*args, **kwargs)

    scope = {"kind": "research", "topic": "elections", "tab": "results"}
    page = research.read(finance_db, scope)
    race = page["findings"][0]
    choice = [race["id"], race["candidates"][0]["selection_id"]]
    selected = {
        "context": {"scope": scope, "position": "/research/elections?tab=results"},
        "mode": "selected",
        "source_version": page["source_version"],
        "ids": choice,
    }
    report = post(
        request, "/reports", {"title": "Ballot records", "groups": [selected]}
    )
    path = "/reports/" + report["id"] + "/versions"
    frozen = post(request, path, {"expected_revision": report["revision"]})
    before = request("GET", path + "/1").json()["data"]
    assert before["finding_count"] == 2
    changes = path + "/1/changes"
    assert request("GET", changes, who="B").status_code == 404
    unchanged = request("GET", changes)
    assert unchanged.status_code == 200, unchanged.text
    assert unchanged.json()["data"]["changes"] == []
    replacement = _snapshot(
        finance_db, snapshot_id=str(uuid4()), body=b"later election release"
    )
    _current(finance_db, replacement.id)
    finance_db.commit()
    obsolete = request("GET", changes).json()["data"]["changes"]
    assert len(obsolete) == 2
    assert all(x["status"] == "unavailable" for x in obsolete)
    assert request("GET", path + "/1").json()["data"] == before
    stale = request(
        "POST",
        "/reports",
        {"request_id": str(uuid4()), "title": "Old source", "groups": [selected]},
    )
    assert stale.status_code == 409
    assert frozen["version"] == 1
