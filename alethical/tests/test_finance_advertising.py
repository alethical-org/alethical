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
    from alethical.api.services.finance_investigations import resolve_findings

    key = f"independent:{first['file']['snapshot']}:{second['rows'][0]['number']}"
    scope = {
        "kind": "advertising",
        "registration": "90001",
        "year": 2026,
        "group": "independent",
    }
    (finding,) = resolve_findings(finance_db, scope, first["version"], [key])[
        "findings"
    ]
    assert finding["fields"]["position"] == second["rows"][0]["position"]
    assert finding["fields"]["affected_registration"] == "90002"
    assert finding["citations"][0]["locator"] == second["rows"][0]["locator"]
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


def test_advertising_picks_belong_to_the_versioned_account_and_direction(
    finance_api, finance_db, expenses
):
    from alethical.api.services.finance_investigations import resolve_findings

    view = read(finance_api, "advertising", registration="19287", year=2026)
    file = view["file"]
    row = view["rows"][0]
    key = f"{file['snapshot']}:{row['number']}"
    scope = {
        "kind": "advertising",
        "registration": "19287",
        "year": 2026,
        "group": "committee",
    }
    saved = resolve_findings(finance_db, scope, view["version"], [key])
    (finding,) = saved["findings"]
    assert finding["fields"]["amount"] == row["amount"]
    assert finding["citations"][0]["source_version"] == file["snapshot"]
    assert finding["citations"][0]["locator"] == row["locator"]
    assert (
        resolve_findings(finance_db, {**scope, "group": "about"}, None, [key])[
            "findings"
        ]
        == []
    )
    assert (
        resolve_findings(finance_db, {**scope, "registration": "18334"}, None, [key])[
            "findings"
        ]
        == []
    )


def test_station_buys_and_gifts_keep_their_sources_together(finance_api, finance_db):
    from fastapi import HTTPException
    import pytest
    from alethical.api.services.finance_investigations import resolve_findings

    lists = read(finance_api, "advertising/documents", registration="19287", year=2026)
    assert len(lists["orders"]["findings"]) == 2
    order = lists["orders"]["findings"][0]
    assert order["fields"]["order_number"] == "511377"
    assert order["fields"]["net_amount_due"] == "4228.75"
    assert {c["pdf_page"] for c in order["citations"]} == {1, 2, 3, 4}
    assert "No specific campaign payment" in " ".join(order["qualifications"])
    assert "payment" not in order.get("export_rows", {})
    (gift,) = lists["gifts"]["findings"]
    assert [c["pdf_page"] for c in gift["citations"]] == [216, 225, 32]
    assert gift["fields"]["in_kind"] == "501760.00"
    for group in lists.values():
        picked = group["findings"][0]
        result = resolve_findings(
            finance_db, group["scope"], group["source_version"], [picked["id"]]
        )
        assert result["findings"] == [picked]
        with pytest.raises(HTTPException) as changed:
            resolve_findings(finance_db, group["scope"], "older", [picked["id"]])
        assert changed.value.status_code == 409
    assert all(
        not g["findings"]
        for g in read(
            finance_api, "advertising/documents", registration="18334", year=2026
        ).values()
    )


def test_all_years_advertising_reports_original_filing_year(
    finance_api, finance_db, board, expenses
):
    from alethical.api.services.finance_investigations import resolve_findings

    finance_db.add(
        m.CampaignFinanceExpenditureRow(
            snapshot_id=board.expenditures_snapshot_id,
            row_number=887,
            committee_reg_num="19287",
            committee_name="Demuth governor",
            vendor_name="Earlier Vendor",
            type="Campaign Expenditure",
            purpose="Advertising - general: TV",
            in_kind="No",
            year=2024,
            transaction_date=date(2024, 10, 2),
            amount=Decimal(200),
            unpaid_amount=Decimal(0),
        )
    )
    finance_db.commit()
    combined = read(finance_api, "advertising", registration="19287", all_years=True)
    assert combined["year"] is None
    assert {2024, 2026} <= {row["year"] for row in combined["rows"]}
    assert Decimal(combined["amount"]) == sum(
        Decimal(row["amount"]) for row in combined["rows"]
    )
    assert all(
        row["number"] != 887
        for row in read(finance_api, "advertising", registration="19287", year=2026)[
            "rows"
        ]
    )
    key = f"{combined['file']['snapshot']}:887"
    result = resolve_findings(
        finance_db,
        {
            "kind": "advertising",
            "registration": "19287",
            "year": "all",
            "group": "committee",
        },
        combined["version"],
        [key],
    )
    assert (
        result["findings"][0]["export_rows"]["payment"][0]["scope_and_period"] == "2024"
    )
    assert (
        finance_api.get(
            BASE + "advertising",
            params={"registration": "19287", "year": 2026, "all_years": True},
        ).status_code
        == 422
    )
