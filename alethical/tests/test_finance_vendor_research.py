"""Filed classifications and exact-source drilldowns on the signed-in Alethical.AI routes."""

# ruff: noqa: F811
from datetime import date
from decimal import Decimal
from uuid import uuid4
from datetime import UTC, datetime

import pytest

from alethical.db import models as m
from alethical.db.session import get_db
from alethical.tests.finance_fixtures import finance_api, finance_db  # noqa: F401
from alethical.tests.test_identity_confirmations import board  # noqa: F401

URL = "/api/v1/finance/investigations/"


def page(api, suffix, **params):
    api.app.dependency_overrides[get_db]().connection()
    res = api.get(URL + suffix, params=params)
    assert res.status_code == 200, res.text
    return res.json()["data"]


@pytest.fixture
def expenses(finance_db, board):
    def add(number, name, amount, purpose, **fields):
        values = {
            "vendor_name": name,
            "amount": Decimal(amount),
            "purpose": purpose,
            "type": "General Expenditure",
            "year": 2026,
            "committee_reg_num": "41174",
            "committee_name": "DGA Victory Fund",
            "in_kind": "No",
            "unpaid_amount": Decimal(0),
            "transaction_date": date(2026, 10, 6),
        }
        finance_db.add(
            m.CampaignFinanceExpenditureRow(
                snapshot_id=board.expenditures_snapshot_id,
                row_number=number,
                **{**values, **fields},
            )
        )

    for i, amount in enumerate(["2500000", "500000", "1000000", "2500000", "1000000"]):
        add(100 + i, "Rob Sand for Iowa", amount, "Contribution", vendor_state="IA")
    add(
        105,
        "Rob Sand for Iowa",
        "75000",
        "Contribution to unregistered association",
        committee_name="SEIU Healthcare Minn",
        committee_reg_num="30093",
        vendor_state="IA",
    )
    add(
        106,
        "Rob Sand for Iowa",
        "10000",
        "Contribution to unregistered association",
        committee_name="USW District 11",
        committee_reg_num="40745",
        vendor_state="IA",
    )
    add(107, "Other Iowa campaign", "800", "Contribution", vendor_state="IA")
    add(
        108,
        "Rob Sand for Iowa",
        "1000000",
        "Advertising - general: Ad production",
        vendor_state="IA",
    )
    demuth = {
        "committee_name": "Demuth governor",
        "committee_reg_num": "19287",
        "type": "Campaign Expenditure",
    }
    add(
        109,
        "Republican Party of Minn",
        "501760",
        "Advertising - general: TV Ad Buy - Strategic Media",
        **demuth,
        transaction_date=date(2026, 9, 29),
        in_kind="Yes",
    )
    add(
        110,
        "Strategic Media Services Inc",
        "527000",
        "Advertising - general: TV & Digital Ads",
        **demuth,
        transaction_date=date(2026, 9, 8),
        vendor_city="Arlington ",
        vendor_state="VA",
    )
    add(111, "Strategic Media Services Inc", "1000", "Printing flyers", **demuth)
    add(112, "Union Print", "200", "Printing flyers", **demuth)
    add(113, "Union Print", "200", "Printing flyers", **demuth)
    add(114, "Union Print", "300", "Loan Payments - Principal", **demuth)
    add(115, "Party A", "250", "Payment to county party", **demuth)
    add(
        116,
        "PAC",
        "300000",
        "Campaign support",
        type="Contribution",
        affected_committee_reg_num="20348",
        affected_committee_name="Recipient PAC",
    )
    add(
        117, "Bank", "2", "Bank Service Charges and checks: Wire Transfer Fee", **demuth
    )
    add(118, "PAC", "-25", "Return of prior year contributions", **demuth)
    finance_db.flush()


def test_direct_spending_filters_both_directions_and_keeps_the_filing(
    finance_api, expenses
):
    scope = {"year": 2026, "payer": "19287", "service": "advertising"}
    rank = page(finance_api, "vendor-ranking", **scope)
    assert [r["name"] for r in rank["rows"]] == ["Strategic Media Services Inc"]
    assert Decimal(rank["scope_amount"]) == 527000
    assert rank["rows"][0]["share"] == "100.0"
    details = page(
        finance_api,
        "vendor-payments",
        **scope,
        vendor="Strategic Media Services Inc",
        version=rank["version"],
    )
    (row,) = details["rows"]
    assert Decimal(row["amount"]) == 527000
    assert row["purpose"] == "Advertising - general: TV & Digital Ads"
    assert row["reported_service"] == "Advertising - general"
    assert row["service"] == "advertising" and row["service_basis"] == "filed_category"
    assert row["number"] == 110 and row["source"] and row["snapshot_id"]
    payers = page(
        finance_api,
        "vendor-payments",
        year=2026,
        service="printing",
        vendor="Union Print",
        group="payers",
    )
    assert [
        (r["registration"], r["records"], Decimal(r["amount"])) for r in payers["rows"]
    ] == [("19287", 2, 400)]
    all_vendor = page(finance_api, "vendor-payments", year=2026, payer="19287", limit=2)
    assert all_vendor["records"] == 6 and all_vendor["has_more"]
    assert Decimal(all_vendor["amount"]) == 528652
    outside = page(finance_api, "vendor-ranking", year=2026, q="Rob Sand")
    assert (
        page(finance_api, "vendor-ranking", year=2026, q="Sand, Rob")["rows"]
        == outside["rows"]
    )
    assert (
        Decimal(outside["rows"][0]["amount"]) == 1000000
    )  # just the separately filed service
    stale = finance_api.get(
        URL + "vendor-payments", params={"version": "aaaaaaaaaaaaaaaa"}
    )
    assert stale.status_code == 409


def test_transfers_preserve_in_kind_direction_and_do_not_count_twice(
    finance_api, expenses
):
    transfers = page(finance_api, "committee-transfers", year=2026)
    assert transfers["records"] == 2
    assert Decimal(transfers["amount"]) == 801760
    r = next(r for r in transfers["rows"] if r["number"] == 109)
    assert (r["sender_registration"], r["recipient_registration"]) == ("20008", "19287")
    assert (r["payee"], r["cash_paid"], Decimal(r["in_kind_amount"])) == (
        "Republican Party of Minn",
        "0",
        501760,
    )
    assert r["source_original"].endswith("#page=225")
    assert r["receipt_original"].endswith("#page=216")
    assert r["vendor_match"] == "Vendor payment unverified"
    other = next(r for r in transfers["rows"] if r["number"] == 116)
    assert (other["sender_registration"], other["recipient_registration"]) == (
        "41174",
        "20348",
    )


def test_party_purchase_requires_the_current_named_beneficiary_and_keeps_its_own_amount(
    finance_api, finance_db, expenses
):
    from alethical.pipeline.party_approved_index import (
        Edition,
        publish,
        record_catalogue,
    )
    from alethical.pipeline.party_approved_spending import parse_pages

    edition = Edition("20008", 2026, "E", False, 0, date(2026, 10, 19))
    pages = [
        "Period Covered: 01/01/2026 through 10/19/2026\nRegistration Number: 20008\nCommittee Name: Republican Party of Minn",
        """Schedule B2B - CAN Approved Expenditures for Candidate Committees
Affected Committee: Demuth for Governor (Registered Id: 19287)
Vendor: Strategic Media Services, Inc.
09/29/2026    Advertising - general: PLACED MEDIA   501,760.00    0.00    501,760.00
Affected Committee: Another campaign (Registered Id: 19251)
Vendor: Strategic Media Services, Inc.
09/29/2026    Advertising - general: PLACED MEDIA   501,760.00    0.00    501,760.00
Total of itemized   1,003,520.00   0.00   1,003,520.00""",
    ]
    batch = uuid4()
    parsed = parse_pages(pages, digest="f" * 64, payer="20008", year=2026)
    publish(finance_db, edition, parsed, batch)
    record_catalogue(
        finance_db,
        payer="20008",
        year=2026,
        checked_at=datetime.now(UTC),
        editions=[edition],
        batch=batch,
    )
    finance_db.flush()
    payments = page(finance_api, "committee-transfers", year=2026)
    receiver = next(r for r in payments["rows"] if r["number"] == 109)
    evidence = receiver["related_party_purchase"]
    assert (
        evidence["candidate"],
        evidence["payer"],
        evidence["paid"],
        evidence["unpaid"],
    ) == ("19287", "20008", "501760.00", "0.00")
    assert receiver["cash_paid"] == "0" and evidence["source"].endswith("#page=2")
    assert (
        receiver["vendor_match"] == "Party reported a vendor payment for this campaign"
    )
    assert Decimal(payments["amount"]) == 801760


def test_verifiable_destination_totals_before_paging(finance_api, expenses):
    states = page(finance_api, "out-of-state-campaigns", year=2026)
    (state,) = states["rows"]
    assert state["state"] == "IA" and state["records"] == 7 and state["payers"] == 3
    assert Decimal(state["amount"]) == 7585000
    assert states["registrations"][0]["registration"] == "5185"
    assert states["registrations"][0]["source"].endswith("#page=1")
    scope = {"year": 2026, "state": "IA", "version": states["version"]}
    campaigns = page(finance_api, "out-of-state-campaigns", group="campaigns", **scope)
    assert [r["campaign"] for r in campaigns["rows"]] == ["Rob Sand for Iowa"]
    senders = page(
        finance_api,
        "out-of-state-campaigns",
        group="payers",
        campaign="Rob Sand for Iowa",
        limit=1,
        **scope,
    )
    assert (
        senders["has_more"]
        and senders["total"] == 3
        and Decimal(senders["amount"]) == 7585000
    )
    assert (
        Decimal(senders["rows"][0]["amount"]) == 7500000
        and senders["rows"][0]["records"] == 5
    )
    rows = page(
        finance_api, "out-of-state-campaigns", group="records", payer="30093", **scope
    )
    assert rows["rows"][0]["purpose"] == "Contribution to unregistered association"
    assert (
        page(finance_api, "out-of-state-campaigns", year=2026, state="NY")["rows"] == []
    )


def test_vendor_controls_do_not_read_or_rank_individual_payments(
    finance_api, finance_db, board
):
    from sqlalchemy import event

    finance_db.get(
        m.CampaignFinanceSnapshot, board.expenditures_snapshot_id
    ).rows_by_year = {"2026": 1}
    finance_db.flush()
    statements = []

    def record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement.lower())

    bind = finance_db.get_bind()
    event.listen(bind, "before_cursor_execute", record)
    try:
        controls = page(finance_api, "vendor-services")
    finally:
        event.remove(bind, "before_cursor_execute", record)
    assert controls["years"] == [2026]
    assert "printing" in [v["key"] for v in controls["services"]]
    assert not any("group by" in s and "cf_expenditure_row" in s for s in statements)
