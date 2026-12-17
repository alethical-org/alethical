"""Public filing-year reads expose amounts without opening research-only fields."""

from datetime import date, datetime, UTC
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from alethical.api.routers import lobbying as router
from alethical.api.services import (
    lobbying,
    lobbying_donations,
    lobbyist_donation_evidence,
)
from alethical.db import models as m
from alethical.tests.test_lobbying_research import roster as directory


records = directory


@pytest.fixture
def public(records, monkeypatch):
    app = FastAPI()
    app.include_router(router.router)
    app.dependency_overrides[router.get_db] = lambda: records
    monkeypatch.setattr(router, "pin_to_one_view", lambda db: None)
    with TestClient(app) as client:
        yield client


def test_spending_aggregates_each_distinct_annual_total_before_paging(records, public):
    pair = lobbying.published_pair(records)
    assert pair is not None
    snapshot = pair.expenditure_snapshot_id
    for n, entity, amount in [(7, "777", 3000000), (8, "666", 50), (9, "333", 30)]:
        records.add(
            m.LobbyingExpenditureRow(
                snapshot_id=snapshot,
                row_number=n,
                report_year=2023,
                entity_id=entity,
                principal="Earlier",
                total_spent=amount,
            )
        )
    records.flush()
    path = "/lobbying/principals?scope=all&sort=spending_desc"
    first = public.get(path + "&limit=1").json()["data"]
    assert first["scope"] == "all"
    assert first["year"] is None
    assert first["years"] == [2024, 2023]
    assert first["principals"][0]["entity_id"] == 777
    assert Decimal(first["principals"][0]["total_spent"]) == 3000100
    assert first["principals"][0]["reported_years"] == 2
    for entity, value, valid in [(777, 3000100, 2), (222, 0, 1), (666, None, 1)]:
        profile = public.get(f"/lobbying/principals/{entity}").json()["data"]
        summary = profile["spending"]["all_years"]
        assert summary["reported_years"] == valid
        assert summary["available_years"] == 2
        amount = summary["spending"]
        assert (Decimal(amount) if amount is not None else None) == value
    rest = {
        r["entity_id"]: r
        for r in public.get(path + "&offset=1").json()["data"]["principals"]
    }
    assert rest[444]["reported_years"] == 1
    assert Decimal(rest[222]["total_spent"]) == 0
    assert rest[555]["spending_state"] == "not_reported"
    for key in [666, 333]:
        assert rest[key]["spending_state"] == "ambiguous"
        assert rest[key]["total_spent"] is None
        assert rest[key]["reported_years"] == 1
    assert public.get(path + "&year=2024").status_code == 422
    beyond = public.get(path + "&offset=200").json()["data"]
    assert beyond["principals"] == [] and beyond["total"] == first["total"]
    year = public.get("/lobbying/principals?sort=spending_desc&year=2024").json()[
        "data"
    ]
    assert year["principals"][0]["entity_id"] == 444
    assert year["year"] == 2024


@pytest.fixture
def payments(records, monkeypatch):
    class BoolAnd:
        def __init__(self):
            self.ok = True

        def step(self, v):
            self.ok = self.ok and bool(v)

        def finalize(self):
            return self.ok

    connection = records.connection().connection.driver_connection
    connection.create_aggregate("bool_and", 1, BoolAnd)
    connection.create_function(
        "make_date", 3, lambda y, m, d: date(y, m, d).isoformat() if y else None
    )
    current = lobbying_donations.last_completed_year() + 1
    filings, snapshot = uuid4(), uuid4()
    source = SimpleNamespace(
        snapshot_id=snapshot, row_count=5, source_url="test", dataset="receipts"
    )
    release = SimpleNamespace(
        contributions=source, id=uuid4(), copied_at=lambda dataset: None
    )
    for service in (lobbying, lobbying_donations):
        monkeypatch.setattr(service, "current_release", lambda db: release)
    for service in (lobbyist_donation_evidence, lobbying_donations):
        monkeypatch.setattr(service, "active_evidence", lambda *args: None)
    records.add(m.CampaignFinanceFilingCurrentSnapshot(snapshot_id=filings))
    for recipient, year, amount in [
        ("A", current, 250),
        ("B", current, 125),
        ("A", current - 1, 15),
    ]:
        records.add(
            m.CampaignFinanceStatedSplit(
                snapshot_id=snapshot,
                registration_number=recipient,
                filing_year=year,
                filings_snapshot_id=filings,
                status=m.CampaignFinanceStatedSplitStatus.agrees,
                self_test="passed",
                cut_off_date=date(year, 1, 1)
                if year == current
                else date(year, 12, 31),
                reason="Test",
                checked_at=datetime.now(UTC),
                stated_itemized=amount,
                ours_itemized=amount,
            )
        )
    for n, (donor, recipient, year, amount) in enumerate(
        [
            ("5013", "A", current, 300),
            ("5013", "A", current, -50),
            ("5013", "B", current, 125),
            ("5013", "A", current - 1, 15),
            ("444", "C", current, 5000),
        ],
        1,
    ):
        records.add(
            m.CampaignFinanceContributionRow(
                snapshot_id=snapshot,
                row_number=n,
                year=year,
                receipt_type="Contribution",
                recipient_reg_num=recipient,
                contrib_reg_num=donor,
                contrib_type="Lobbyist",
                amount=amount,
                receipt_date=date(year, 1, 1),
                contrib_zip="99998",
            )
        )
    records.flush()
    return current, source


def test_public_profile_directory_agree_and_never_rank_partial_subtotals(
    public, payments
):
    current, _ = payments
    path = "/lobbying/lobbyists?scope=filing"
    data = public.get(path + "&limit=1").json()["data"]
    assert data["scope"] == "filing"
    assert data["donations"]["year"] is None
    assert data["donations"]["eligible_count"] == 1
    top = data["lobbyists"][0]
    assert top["registration_number"] == "5013"
    assert Decimal(top["donation_amount"]) == 390
    assert top["recipient_count"] == 2
    other = public.get(path + "&offset=1").json()["data"]["lobbyists"][0]
    assert other["donation_amount"] is None
    assert Decimal(other["partial_contributions"]) == 5000
    documented = public.get(path + "&sort=documented&limit=1").json()["data"]
    assert documented["donations"]["eligible_count"] == 1
    assert documented["donations"]["partial_count"] == 1
    assert documented["lobbyists"][0]["registration_number"] == "444"
    assert documented["lobbyists"][0]["donation_amount"] is None
    assert public.get("/lobbying/lobbyists?sort=documented").status_code == 422
    by_name = public.get(path + "&sort=name").json()["data"]["lobbyists"]
    assert by_name[0]["registration_number"] == "444"
    year = public.get(path + f"&year={current}&q=%23005013").json()["data"]
    assert year["total"] == 1
    assert Decimal(year["lobbyists"][0]["donation_amount"]) == 375
    assert public.get(path + f"&year={current + 1}").status_code == 422
    assert public.get(f"/lobbying/lobbyists?year={current}").status_code == 422
    response = public.get("/lobbying/lobbyists/5013?scope=filing")
    assert "99998" not in response.text and "transaction_api" not in response.text
    profile = response.json()["data"]["contributions"]
    assert profile["all_years"]["contributions"] == top["donation_amount"]
    assert profile["all_years"]["recipient_count"] == top["recipient_count"]
    assert Decimal(profile["years"][0]["contributions"]) == 375
    a, b = profile["years"][0]["committees"]
    assert Decimal(a["contributions"]) == 250 and a["payment_count"] == 2
    assert Decimal(b["contributions"]) == 125
    partial = public.get("/lobbying/lobbyists/444?scope=filing").json()["data"][
        "contributions"
    ]
    assert partial["all_years"]["contributions"] is None
    assert (
        Decimal(partial["years"][0]["committees"][0]["partial_contributions"]) == 5000
    )


def test_incomplete_snapshot_never_supports_a_public_amount(public, payments):
    _, source = payments
    source.row_count += 1
    listing = public.get("/lobbying/lobbyists?scope=filing").json()["data"]
    assert listing["donations"]["eligible_count"] is None
    assert all(r["partial_contributions"] is None for r in listing["lobbyists"])
    profile = public.get("/lobbying/lobbyists/5013?scope=filing").json()["data"][
        "contributions"
    ]
    assert profile["state"] == "unavailable"
    assert profile["all_years"]["contributions"] is None
    assert profile["years"] == []


def test_known_missing_identity_keeps_verified_other_year_visible(
    public, payments, monkeypatch
):
    current, _ = payments
    evidence = {
        "id": "incomplete",
        "checked_at": datetime.now(UTC),
        "recipients": [],
        "unresolved_donors": [
            dict(
                donor_registration_number="5013",
                recipient_registration_number="C",
                year=current - 1,
            )
        ],
    }
    for service in (lobbying_donations, lobbyist_donation_evidence):
        monkeypatch.setattr(service, "active_evidence", lambda *a: evidence)
    profile = public.get("/lobbying/lobbyists/5013?scope=filing").json()["data"][
        "contributions"
    ]
    assert profile["missing_matches"] is True
    assert profile["all_years"]["contributions"] is None
    assert Decimal(profile["all_years"]["partial_contributions"]) == 390
    assert Decimal(profile["years"][0]["contributions"]) == 375
    assert Decimal(profile["years"][1]["partial_contributions"]) == 15
    assert profile["years"][1]["contributions"] is None
    legacy = public.get("/lobbying/lobbyists/5013").json()["data"]["contributions"]
    assert legacy["state"] == "unavailable" and legacy["years"] == []


def test_unresolved_only_year_is_unavailable_not_zero(
    records, public, payments, monkeypatch
):
    current, _ = payments
    # Leave one donor with other published years and one with no resolved rows.
    records.query(m.CampaignFinanceContributionRow).filter_by(
        contrib_reg_num="444"
    ).one().contrib_reg_num = "123456"
    evidence = dict(
        id="proof",
        checked_at=datetime.now(UTC),
        recipients=[],
        unresolved_donors=[
            dict(
                donor_registration_number=number,
                recipient_registration_number="C",
                year=current - 2,
            )
            for number in ("5013", "444")
        ],
    )
    monkeypatch.setattr(lobbying_donations, "active_evidence", lambda *a: evidence)
    for number in ("5013", "444"):
        profile = public.get(f"/lobbying/lobbyists/{number}?scope=filing").json()[
            "data"
        ]["contributions"]
        assert profile["all_years"]["contributions"] is None
        if number == "444":
            assert profile["state"] == "unavailable" and len(profile["years"]) == 1
        else:
            assert profile["state"] == "reported" and len(profile["years"]) == 3
        missing = profile["years"][-1]
        assert missing["year"] == current - 2
        assert missing["contribution_status"] == "unavailable"
        assert missing["committees"] == []
        assert missing["payment_count"] is None and missing["committee_count"] is None
        assert (
            missing["contributions"] is None
            and missing["partial_contributions"] is None
        )
