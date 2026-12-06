"""The saved chart must distinguish two monetary edges from an electoral purpose."""

from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from alethical.api.services import finance_filing_flow as flow
from alethical.api.services.finance_investigations import resolve_findings


@pytest.fixture
def document_session():
    # The filing reader resolves retained documents without a database connection.
    with Session() as session:
        yield session


def test_report_pins_the_same_three_sourced_relationships_as_the_profile(
    document_session,
):
    chart = flow.read()
    receipt, payment, purpose = chart["findings"]
    a, b, c = [r["fields"] for r in chart["findings"]]
    assert Decimal(a["cash"]) + Decimal(a["in_kind"]) == Decimal(a["amount"]) == 842302
    assert Decimal(a["denominator"]) == 852302 and a["share"] == "98.8%"
    assert b["amount"] == "3683.00" and b["to_name"] == "Arena Communications"
    assert c["amount"] is None and c["to_name"] == "Jim Abeler"
    assert c["to_path"] == "/legislators/jim-abeler"
    assert b["to_path"] == "/money/names/Arena%20Communications"
    assert [r["citations"][0]["pdf_page"] for r in (receipt, payment, purpose)] == [
        4,
        8,
        8,
    ]
    assert all(
        r["citations"][0]["document_id"] == "board-41047-2022-D-0"
        for r in chart["findings"]
    )
    assert len({r["evidence_key"] for r in chart["findings"]}) == 3
    for r in chart["findings"]:
        assert r["fields"]["amendment_index"] == 0
        assert r["fields"]["period_end"] == "2022-09-20"
        result = resolve_findings(
            document_session, chart["scope"], chart["source_version"], [r["id"]]
        )
        assert result["findings"] == [r]
        exported = r["export_rows"]["chart"][0]
        assert exported["relationship"] == r["fields"]["relationship"]
        assert exported["amount"] == r["fields"]["amount"]
        assert exported["pdf_page"] == r["citations"][0]["pdf_page"]


def test_chart_rejects_unknown_scope_changed_version_and_foreign_selection(
    document_session,
):
    chart = flow.read()
    for scope, version, ids, status in [
        ({**chart["scope"], "registration": "1"}, chart["source_version"], None, 422),
        (chart["scope"], "stale", None, 409),
        (chart["scope"], chart["source_version"], ["different-record"], 422),
    ]:
        with pytest.raises(HTTPException) as caught:
            resolve_findings(document_session, scope, version, ids)
        assert caught.value.status_code == status


def test_chart_saves_through_account_api_and_reopens_the_same_pages(client):
    from uuid import uuid4

    from alethical.api.finance_access import require_finance_access
    from alethical.api.services.finance_access import FinanceAccount

    owner = str(uuid4())
    client.app.dependency_overrides[require_finance_access] = lambda: FinanceAccount(
        owner, "reader@example.test", False, True
    )
    chart = client.get("/api/v1/finance/investigations/filing-flow/pro-jobs-majority")
    assert chart.status_code == 200, chart.text
    data = chart.json()["data"]
    position = "/money/committees/41047?tab=independent"
    response = client.post(
        "/api/v1/finance/workspace/reports",
        json={
            "request_id": str(uuid4()),
            "title": "One vendor payment",
            "groups": [
                {
                    "context": {
                        "question": "One vendor payment",
                        "scope": data["scope"],
                        "position": position,
                        "trail": [],
                    },
                    "mode": "selected",
                    "ids": [row["id"] for row in data["findings"]],
                    "source_version": data["source_version"],
                }
            ],
        },
    )
    assert response.status_code == 200, response.text
    saved = client.get(
        "/api/v1/finance/workspace/reports/" + response.json()["data"]["id"]
    ).json()["data"]
    assert saved["contexts"][0]["position"] == position
    assert [row["fields"]["amount"] for row in saved["findings"]] == [
        "842302.00",
        "3683.00",
        None,
    ]
    assert [row["citations"][0]["pdf_page"] for row in saved["findings"]] == [4, 8, 8]
    assert all(row["citations"][0]["source_version"] for row in saved["findings"])
    assert saved["gaps"] == data["gaps"]
    assert saved["totals"] == []
    assert "chart" in saved["export_kinds"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("registration", "41048"),
        ("period_end", "2022-10-01"),
        ("affected_registration", "99999"),
    ],
)
def test_no_chart_links_across_different_accounts_periods_or_candidates(
    monkeypatch, field, value
):
    case = flow.lookup_document_case(flow.CASE)
    assert case is not None
    case.findings[1].fields[field] = value
    monkeypatch.setattr(flow, "lookup_document_case", lambda key: case)
    with pytest.raises(HTTPException) as caught:
        flow.read()
    assert caught.value.status_code == 503


def test_original_receipt_rows_and_shares_match_page_four():
    import hashlib
    import io

    from pypdf import PdfReader

    from alethical.api.services.investigation_documents import document_original

    chart = flow.read()
    chamber, hospital = chart["receipts"]
    original = document_original("board-41047-2022-D-0")
    assert original is not None
    pdf = PdfReader(io.BytesIO(original.body))
    assert len(pdf.pages) == chart["original"]["page_count"] == 20
    locators = chart["original"]["row_locators"]
    assert "paid to Arena Communications" in locators["payment"]
    assert (
        "affected committee" in locators["purpose"] and "17868" in locators["purpose"]
    )
    page = pdf.pages[3].extract_text()
    receipts = Decimal("852302")
    assert (
        sum(
            Decimal(row["fields"]["combined_contribution"]) for row in chart["receipts"]
        )
        == receipts
    )
    for row, name, amount, share in [
        (chamber, "Minnesota Chamber of Commerce", 842302, "98.8%"),
        (hospital, "Minn Hospital PAC", 10000, "1.2%"),
    ]:
        fields, citation = row["fields"], row["citations"][0]
        assert name in page and name == fields["contributor"]
        assert Decimal(fields["cash"]) + Decimal(fields["in_kind"]) == amount
        assert fields["share_of_contributions"] == f"{amount / receipts:.1%}" == share
        assert (
            citation["document_id"] == "board-41047-2022-D-0"
            and citation["pdf_page"] == 4
        )
        assert name in citation["locator"] and "Schedule A1-CR" in citation["locator"]
        assert citation["source_version"] == hashlib.sha256(original.body).hexdigest()
    assert "40714" in page and "40714" in hospital["citations"][0]["locator"]
    assert hospital["fields"]["date"] == "2022-07-20"
