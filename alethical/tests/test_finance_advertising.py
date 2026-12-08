"""The signed-in advertising list preserves the filer, target and independent source."""
# ruff: noqa: F811 -- named fixtures belong to the shared Alethical.AI database harness

from datetime import date
from decimal import Decimal

from alethical.db import models as m
from alethical.db.session import get_db
from alethical.tests.finance_fixtures import finance_api, finance_db  # noqa: F401
from alethical.tests.test_identity_confirmations import board  # noqa: F401
from alethical.tests.test_finance_vendor_research import expenses  # noqa: F401

BASE = "/api/v1/finance/media-buys/"


def read(api, endpoint, **params):
    api.app.dependency_overrides[get_db]().connection()
    res = api.get(BASE + endpoint, params=params)
    assert res.status_code == 200, res.text
    return res.json()["data"]


def test_committee_advertising_excludes_in_kind_and_respects_registration_and_year(
    finance_api, expenses
):
    resp = read(finance_api, "advertising", registration="19287", year=2026)
    assert resp["state"] == "reported"
    assert len(resp["rows"]) == resp["records"]
    assert resp["amount"] and Decimal(resp["amount"]) == sum(
        Decimal(x["amount"]) for x in resp["rows"]
    )
    assert all(
        x["registration"] == "19287" and x["in_kind"] != "Yes" for x in resp["rows"]
    )
    assert 109 not in [x["number"] for x in resp["rows"]]
    assert (
        read(finance_api, "advertising", registration="18334", year=2026)["state"]
        == "not_reported"
    )
    assert (
        read(finance_api, "advertising", registration="19287", year=2001)["state"]
        == "unavailable"
    )


def test_independent_advertising_has_a_separate_spender_affected_registration_and_filed_direction(
    finance_api, finance_db, board
):
    for idx, purpose in enumerate(
        [
            "Advertising - Print: postcard",
            "Advertising - general: TV",
            "Consulting: strategy",
        ]
    ):
        finance_db.add(
            m.CampaignFinanceIndependentExpenditureRow(
                snapshot_id=board.independent_expenditures_snapshot_id,
                row_number=350 + idx,
                spender_reg_num="90001",
                spender="Outside PAC",
                affected_committee_reg_num="90002",
                affected_committee_name="Target campaign",
                for_against="Against",
                vendor_name="Station or vendor",
                purpose=purpose,
                year=2026,
                transaction_date=date(2026, 10, 2),
                amount=Decimal(500),
            )
        )
    finance_db.commit()
    first = read(
        finance_api,
        "advertising",
        registration="90001",
        year=2026,
        direction="independent",
        limit=1,
    )
    second = read(
        finance_api,
        "advertising",
        registration="90001",
        year=2026,
        direction="independent",
        limit=1,
        offset=1,
        version=first["version"],
    )
    assert first["records"] == 2 and Decimal(first["amount"]) == 1000
    assert first["has_more"] and not second["has_more"]
    assert first["rows"][0]["number"] != second["rows"][0]["number"]
    target = read(
        finance_api, "advertising", registration="90002", year=2026, direction="about"
    )
    assert all(
        (r["position"], r["affected_registration"], r["registration"])
        == ("Against", "90002", "90001")
        for r in target["rows"]
    )
    assert (
        read(
            finance_api,
            "advertising",
            registration="90001",
            year=2026,
            direction="about",
        )["records"]
        == 0
    )


def test_description_mentions_are_opt_in_exact_or_source_proven_and_exclude_the_payee(
    finance_api, finance_db, board
):
    for idx, (name, text) in enumerate(
        [
            ("Other", "Subcontracted Ads Vendor LLC"),
            ("Ads Vendor LLC", "Ads Vendor LLC"),
            ("Other", "Had tabs vendor and no agency"),
            ("Other", "Wrote about Ads Vendorized Ltd"),
        ]
    ):
        finance_db.add(
            m.CampaignFinanceExpenditureRow(
                snapshot_id=board.expenditures_snapshot_id,
                row_number=700 + idx,
                committee_reg_num="99999",
                vendor_name=name,
                purpose=text,
                year=2026,
                amount=Decimal(10),
            )
        )
    finance_db.commit()
    result = read(finance_api, "vendor-mentions", vendor="Ads Vendor LLC", year=2026)
    assert [r["number"] for r in result["rows"]] == [700]
    assert result["rows"][0]["payee"] == "Other"


def test_reference_specific_to_a_filed_expense_is_only_a_possible_match():
    from alethical.api.services.finance_advertising import _payment_clue
    from alethical.api.services.investigation_documents import lookup_document_case

    case = lookup_document_case("kstp-511377")
    clue = _payment_clue("TV ads — KSTP invoice #511377-1", case)
    assert clue["reference"] == "invoice #511377-1"
    assert clue["citation"]["document_id"] == "kstp-invoice-511377-1"
    for memo in (
        "August advertising",
        "TV: $4,975",
        "511377",
        "invoice 511377-100",
        "order #511377-9",
    ):
        assert _payment_clue(memo, case) is None


def test_vendor_selection_reopens_the_exact_published_payment_in_the_report(
    finance_api, finance_db, expenses
):
    from alethical.api.services.finance_investigations import resolve_findings

    response = finance_api.get(
        "/api/v1/finance/investigations/vendor-payments",
        params={
            "year": 2026,
            "payer": "19287",
            "service": "advertising",
            "group": "records",
        },
    )
    assert response.status_code == 200
    listed = response.json()["data"]
    row = listed["rows"][0]
    key = f"vendors:payments:{row['number']}"
    match = resolve_findings(
        finance_db,
        {
            "kind": "research",
            "topic": "vendors",
            "tab": "payments",
            "year": 2026,
            "payer": "19287",
        },
        listed["research_version"],
        [key],
    )
    [finding] = match["findings"]
    assert finding["id"] == key
    assert finding["fields"]["payee_as_filed"] == row["payee"]
    assert Decimal(finding["fields"]["amount"]) == Decimal(row["amount"])
    assert finding["citations"] and finding["export_rows"]["payment"]
