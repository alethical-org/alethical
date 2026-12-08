"""Held role sources, exact subjects and dated rosters in the Alethical.AI app."""

from datetime import date
from collections import Counter
import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session
from alethical.api.services import finance_caucus_comparison as caucus
from alethical.api.services import finance_role_records as roles
from alethical.db.session import get_engine


def test_directory_disambiguates_similar_people_and_keeps_dated_and_unknown_appointments():
    scope = roles.RoleScope(q="Datwyler", year=2022)
    data = roles.read(None, scope)
    assert len({r["fields"]["person_id"] for r in data["findings"]}) == 4
    assert {
        r["fields"]["registration"]
        for r in data["findings"]
        if r["fields"]["person_id"] == "thomas-datwyler-rescue-wardlow"
    } == {"18133", "41301"}
    assert any(
        r["fields"]["date_basis"] == "Service dates unconfirmed"
        for r in data["findings"]
    )
    item = data["findings"][0]
    held = roles.resolve_findings(
        None, scope.model_dump(), data["source_version"], [item["id"]]
    )
    assert held["findings"] == [item]
    with pytest.raises(HTTPException) as exc:
        roles.resolve_findings(None, scope.model_dump(), "obsolete", [item["id"]])
    assert exc.value.status_code == 409
    missing = roles.read(None, roles.RoleScope(committee="invalid"))
    assert missing["findings"] == [] and missing["gaps"] == [
        "Officer information unavailable for this period"
    ]


def test_confirmed_person_has_identity_evidence_and_separates_other_filings():
    confirmed = roles.read(
        None, roles.RoleScope(person="thomas-datwyler-rescue-wardlow")
    )
    profile = confirmed["person_profile"]
    assert profile["name"] == "Thomas Datwyler"
    assert "findings 2–4" in profile["identity_source"]["locator"]
    assert {row["committee"] for row in profile["same_name"]} == {
        "Bold North Conservatives PAC",
        "Scott Gryder for Congress",
    }
    assert len(confirmed["findings"]) == 2
    assert roles.officer_profile("thomas-datwyler-gryder") == {
        "name": "Thomas Datwyler"
    }


def test_company_leadership_does_not_establish_dated_ownership():
    s = roles.RoleScope(view="connections")
    assert roles.read(None, s)["findings"] == []
    other = s.model_copy(update={"relation": "other", "during": False})
    row = roles.read(None, other)["findings"][0]
    assert row["fields"]["amount"] == "255.00" and len(row["citations"]) == 3
    assert (
        roles.read(None, other.model_copy(update={"jurisdiction": "Minnesota"}))[
            "total"
        ]
        == 0
    )
    assert roles.read(None, other.model_copy(update={"during": True}))["total"] == 0


def test_council_and_fund_are_separate_records_connected_by_one_dated_signature():
    data = roles.read(None, roles.RoleScope(committee="30686"))
    letter = data["fund_connection"]
    assert (letter["registration"], letter["principal_id"]) == ("30686", "900")
    assert letter["date"] == "2024-05-14" and letter["signer"] == "Kent Eken"
    assert letter["printed_role"] == "Deputy treasurer, AFSCME PEOPLE Fund"
    assert letter["other_role"] == "Political action director, AFSCME Council 5-AFL-CIO"
    assert letter["citation"]["source_url"].endswith("2024_06_05_materials.pdf#page=40")
    officer = data["findings"][0]["fields"]
    assert officer["other_role_as_signed"] == letter["other_role"]
    assert not officer["identity_confirmed"]
    assert not officer["supported_start"] and not officer["supported_end"]
    charter, locals_ = letter["council_records"]
    assert (
        "March 2, 2018" in charter["detail"]
        and "Article" in charter["citation"]["locator"]
    )
    assert "Local 4001" in locals_["detail"] and locals_["citation"][
        "source_url"
    ].endswith("#page=9")
    assert roles.read(None, roles.RoleScope(committee="900"))["fund_connection"] is None


def test_caucus_uses_whole_roster_even_with_no_verifiable_financial_accounts(
    seed_database,
):
    counter = Counter((m["chamber"], m["party"]) for m in caucus.roster())
    assert sum(counter.values()) == 200
    with Session(get_engine()) as db:
        s = roles.RoleScope(view="caucus", committee="20013", cutoff=date(2026, 10, 19))
        res = roles.read(db, s, limit=100)
        assert res["total"] == counter[("senate", "R")] == len(res["findings"])
        keri = next(f for f in res["findings"] if "Heintzeman" in f["title"])
        assert keri["fields"]["leadership_post"] == "Assistant leader · appointed"
        assert (
            keri["fields"]["roster_date"] == "2026-06-21"
            and keri["fields"]["leadership_source_date"] == "2026-11-13"
        )
        assert res["stats"]["median"] is None
        assert all(f["fields"]["reconciled_amount"] is None for f in res["findings"])
        assert all(f["citations"] for f in res["findings"])
        selected = roles.resolve_findings(
            db, res["scope"], res["source_version"], [keri["id"]]
        )
        assert selected["findings"] == [keri]


def test_caucus_matches_unique_sides_and_keeps_one_sided_records_out(monkeypatch):
    from decimal import Decimal
    from types import SimpleNamespace
    from uuid import uuid4

    testfile = SimpleNamespace(source_url="https://cfb.mn.gov/", snapshot_id=uuid4())
    release = SimpleNamespace(id=uuid4(), expenditures=testfile, contributions=testfile)
    monkeypatch.setattr(caucus.committee_finance, "current_release", lambda db: release)
    names = [
        m for m in caucus.roster() if (m["chamber"], m["party"]) == ("senate", "R")
    ]

    def key(m):
        return m["district_code"].lstrip("0").upper(), tuple(
            caucus.normalize_name_tokens(m["first_name"] + " " + m["last_name"])
        )

    monkeypatch.setattr(
        caucus,
        "accounts",
        lambda db, chamber: {
            key(m): {"unique-" + str(i): {str(i)}} for i, m in enumerate(names)
        },
    )
    monkeypatch.setattr(
        caucus,
        "money_records",
        lambda *a: {
            ("0", date(2026, 8, 8), Decimal("35.50"), "no"): ([1], [2]),
            ("1", date(2026, 8, 9), Decimal("12"), "no"): ([3], []),
        },
    )
    # Every account except the last has a filing paired with the download through the cutoff.
    monkeypatch.setattr(
        caucus,
        "covered_accounts",
        lambda db, release, cutoff, registrations, dataset: {
            key: cutoff for key in registrations if key != str(len(names) - 1)
        },
    )
    r = roles.read(None, roles.RoleScope(view="caucus", committee="20013"), limit=100)
    assert r["findings"][0]["fields"]["reconciled_amount"] == "35.50"
    assert r["findings"][1]["fields"]["reconciled_amount"] is None
    assert (
        r["findings"][2]["fields"]["transfer_status"]
        == "No transfers observed in held rows"
    )
    assert r["findings"][-1]["fields"]["reconciled_amount"] is None
    assert (
        r["findings"][-1]["fields"]["transfer_status"]
        == "Filing coverage through cutoff unavailable"
    )
    assert r["stats"]["covered_members"] == len(names) - 2


def test_as_filed_officers_have_own_sources_and_no_inferred_identity_or_term():
    from alethical.api.services import finance_tracking_accounts as accounts

    filed = roles.read(None, roles.RoleScope(q="Johnson, Diane", year=2022))
    assert {r["fields"]["registration"] for r in filed["findings"]} == {
        "19205",
        "19237",
    }
    assert len({r["fields"]["person_id"] for r in filed["findings"]}) == 2
    for row in filed["findings"]:
        assert row["fields"]["service_status"] == "listed"
        assert row["fields"]["identity_confirmed"] is False
        assert row["fields"]["observation_date"].startswith("2026-10-")
        assert row["citations"][0]["pdf_page"] == 1
        assert row["citations"][0]["document_id"].startswith(
            "board-" + row["fields"]["registration"]
        )
        assert not accounts.terms(row["fields"]["person_id"])

    ek = roles.read(None, roles.RoleScope(role="Deputy treasurer"))
    assert ek["total"] == 1
    assert ek["findings"][0]["title"] == "Kent Eken"
    assert ek["findings"][0]["fields"]["observation_date"] == "2024-05-14"
    assert ek["findings"][0]["citations"][0]["source_url"].endswith("#page=40")
    assert not roles.read(
        None, roles.RoleScope(role="Deputy treasurer", jurisdiction="Federal")
    )["total"]
    dga = roles.read(None, roles.RoleScope(committee="41174"))["findings"][0]
    assert (
        dga["title"] == "Kaitlyn Unger" and dga["fields"]["service_status"] == "listed"
    )
    confirmed = roles.read(
        None, roles.RoleScope(person="thomas-datwyler-rescue-wardlow")
    )["findings"]
    assert len(confirmed) == 2 and all(
        r["fields"]["identity_confirmed"] for r in confirmed
    )


def test_unavailable_posts_name_only_the_role_and_period_missing_from_a_specific_filing():
    role = roles.RoleScope(q="DGA", role="Chair")
    data = roles.read(None, role)
    assert not data["findings"]
    assert [
        (g["committee"], g["roles"], g["year"]) for g in data["unavailable_officers"]
    ] == [("DGA Victory Fund", ["Chair"], 2026)]
    assert data["unavailable_officers"][0]["citation"]["source_url"].endswith("#page=1")
    assert (
        roles.read(None, role.model_copy(update={"year": 2022}))["unavailable_officers"]
        == []
    )
    assert (
        roles.read(None, role.model_copy(update={"person": "not-a-person"}))[
            "unavailable_officers"
        ]
        == []
    )
    assert (
        roles.read(None, role.model_copy(update={"role": "Treasurer"}))[
            "unavailable_officers"
        ]
        == []
    )
