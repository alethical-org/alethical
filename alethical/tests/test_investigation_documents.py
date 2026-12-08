from datetime import date
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pypdf import PdfReader

from alethical.api.finance_access import require_finance_access
from alethical.api.routers.finance_investigation_documents import router
from alethical.api.services import investigation_documents as docs
from alethical.db.models import CampaignFinanceExpenditureRow
from alethical.db.session import get_db


def row():
    return {
        "committee_reg_num": "20010",
        "vendor_name": "Dying to Film",
        "vendor_city": "Brainerd",
        "vendor_state": "MN",
        "transaction_date": date(2026, 10, 17),
        "purpose": "Other Services:Consulting",
        "amount": Decimal("16867.8800"),
        "unpaid_amount": Decimal("0.0000"),
        "type": "General Expenditure",
        "in_kind": "No",
        "year": 2026,
        "row_number": 220945,
    }


@pytest.mark.parametrize("object_row", [False, True])
def test_original_matches_values_and_printed_page(object_row):
    r = row()
    r["row_number"] = 999  # The source file position may change on the next release.
    citation = docs.original_board_citation(
        CampaignFinanceExpenditureRow(**r) if object_row else r,
        source_dataset="expenditures",
    )
    assert citation is not None and citation.pdf_page == 55
    assert citation.original_url.endswith("#page=55")
    assert "Schedule B1 - EXP" in citation.locator
    assert "Dying To Film" in citation.locator
    doc = docs.document_original(citation.document_id)
    assert doc and sha256(doc.body).hexdigest() == citation.source_version
    page = PdfReader(BytesIO(doc.body)).pages[54].extract_text()
    assert "Dying To Film" in page and "16,867.88" in page and "10/17/2026" in page


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("purpose", "Other services"),
        ("vendor_state", "WI"),
        ("unpaid_amount", None),
        ("amount", "NaN"),
        ("amount", "16867.89"),
        ("committee_reg_num", "17782"),
        ("in_kind", "Yes"),
        ("vendor_name", "Dying To Film"),
    ],
)
def test_matching_row_number_cannot_supply_missing_or_changed_evidence(field, value):
    assert (
        docs.original_board_citation(
            {**row(), field: value}, source_dataset="expenditures"
        )
        is None
    )


def test_independent_expenditure_cannot_borrow_general_expenditure_evidence():
    assert (
        docs.original_board_citation(row(), source_dataset="independent_expenditures")
        is None
    )


def test_original_matches_all_six_and_demuth_without_asserting_unpaid_is_paid():
    expected = [
        ("20010", 55),
        ("19019", 11),
        ("19237", 14),
        ("19019", 11),
        ("19205", 11),
        ("17782", 10),
        ("19287", 57),
    ]
    cases = [
        r
        for r in docs._catalog()["board_rows"]
        if docs.catalog_source(r["citation"]["document_id"])["retained"]
    ]
    assert [(r["registration"], r["citation"]["pdf_page"]) for r in cases] == expected
    for r in cases:
        result = docs.original_board_citation(
            {
                "committee_registration_number": r["registration"],
                "vendor_name": r["vendor"],
                "vendor_city": r["vendor_city"],
                "vendor_state": r["vendor_state"],
                "year": r["year"],
                "paid_on": r["date"],
                "expenditure_type": r["type"],
                "purpose": r["purpose"],
                "in_kind": r["in_kind"],
                "amount": r["amount"],
                "unpaid_amount": r["unpaid"],
            },
            source_dataset="expenditures",
        )
        assert result and result.pdf_page == r["citation"]["pdf_page"]
        doc = docs.document_original(result.document_id)
        assert doc
        page = PdfReader(BytesIO(doc.body)).pages[result.pdf_page - 1].extract_text()
        assert date.fromisoformat(r["date"]).strftime("%m/%d/%Y") in page
        assert f"{Decimal(r['amount']):,.2f}" in page


def test_kstp_amounts_order_and_card_eligibility():
    result = docs.lookup_document_case("kstp-airtime")
    assert result
    invoice, order, payment = result.findings
    f = invoice.fields
    assert (f["gross_billed"], f["listed_commission"], f["net_amount_due"]) == (
        "20445.00",
        "3066.75",
        "17378.25",
    )
    assert (
        f["bill_to"] == "Strategic Media Services"
        and order.fields["scheduled_gross"] == "23240.00"
    )
    assert [c.pdf_page for c in invoice.citations] == [1, 10]
    assert not invoice.export_rows and not order.export_rows
    assert payment.export_rows["payment"][0]["amount"] == "126180.00"
    assert (
        result.relations[0].subject == invoice.id
        and result.relations[0].object == order.id
    )
    assert any("175,595" in gap for gap in result.gaps)
    captured = UUID("eef6a203-a542-49ff-b06a-215fcedacf1c")
    linked = docs.lookup_document_case("kstp-airtime", board_snapshot_id=captured)
    assert linked and linked.findings[2].evidence_key == f"{captured}:184743"
    assert linked.findings[2].id == payment.id
    assert linked.source_version != result.source_version


def test_position_signature_and_legal_identity_are_scoped_to_their_documents():
    hf5 = docs.lookup_document_case("hf5-chamber")
    assert hf5
    finding = hf5.findings[0]
    assert [(c.document_id, c.pdf_page) for c in finding.citations] == [
        ("hf5-chamber", 1),
        ("hf5-chamber", 2),
    ]
    assert "delivery fee" in finding.fields["stance"]
    for page_number, needle in [(1, "gas tax inflator"), (2, "Brian Cook")]:
        pdf = docs.document_original("hf5-chamber")
        assert (
            pdf
            and needle
            in PdfReader(BytesIO(pdf.body)).pages[page_number - 1].extract_text()
        )
    suite = docs.lookup_document_case("suite-730")
    assert suite
    assert suite.findings[0].fields["address_role"] == "mailing address on letter"
    assert suite.findings[2].fields["entity_id"] == "C00006736214"
    assert suite.findings[2].citations[0].original_url.endswith("#page=829")
    assert suite.findings[3].fields["entity_id"] == "296068"
    federal = docs.lookup_document_case("johnson-olympic-2020")
    assert federal
    rows = federal.findings[0].export_rows["payment"]
    assert len({r["row_locator"] for r in rows}) == 9
    assert sum(Decimal(str(r["amount"])) for r in rows) == Decimal("2809386.65")
    assert docs.lookup_document_case("unverified") is None


def test_only_signed_in_readers_can_open_intact_pinned_pdfs(monkeypatch, tmp_path):
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_db] = lambda: None
    with TestClient(app) as client:
        url = f"{docs.DOCUMENT_PATH}/hf5-chamber"
        assert client.get(url).status_code == 401
        app.dependency_overrides[require_finance_access] = lambda: object()
        response = client.get(url)
        assert response.status_code == 200 and response.content.startswith(b"%PDF")
        assert response.headers["content-type"] == "application/pdf"
        assert response.headers["cache-control"] == "private, no-store"
        version = sha256(response.content).hexdigest()
        assert client.get(url, params={"version": version}).content == response.content
        assert client.get(url, params={"version": "0" * 64}).status_code == 404
        assert client.get(f"{docs.DOCUMENT_PATH}/unlisted").status_code == 404
        # Don't serve external URLs or a changed local file as a checked original.
        assert client.get(f"{docs.DOCUMENT_PATH}/dc-due-2023").status_code == 404
        monkeypatch.setattr(docs, "ROOT", tmp_path)
        assert client.get(url).status_code == 503
        (tmp_path / "hf5-chamber.pdf").write_bytes(b"%PDF-1.4\nchanged")
        assert client.get(url).status_code == 503


def test_pro_jobs_separates_reported_contributions_and_independent_spending():
    case = docs.lookup_document_case("pro-jobs-majority")
    assert case
    contributions, expense = case.findings
    f = contributions.fields
    assert Decimal(f["cash"]) + Decimal(f["in_kind"]) == Decimal(
        f["combined_contribution"]
    )
    percent = (
        100 * Decimal(f["combined_contribution"]) / Decimal(f["contributions_received"])
    )
    assert f"{percent:.1f}%" == f["share_of_contributions"] == "98.8%"
    assert contributions.citations[0].pdf_page == 4
    assert expense.citations[0].pdf_page == 8
    assert expense.fields["direction"] == "For" and expense.fields["paid"] == "3683.00"
    assert expense.fields["affected_registration"] == "17868"
    assert not contributions.export_rows and not expense.export_rows
    assert case.gaps and case.relations[0].relation == "reported_by_same_committee"
    document = docs.document_original(contributions.citations[0].document_id)
    assert (
        document
        and sha256(document.body).hexdigest() == expense.citations[0].source_version
    )
    pages = PdfReader(BytesIO(document.body)).pages
    assert all(t in pages[3].extract_text() for t in ["842,302.00", "852,302.00"])
    assert all(
        t in pages[7].extract_text()
        for t in ["Abeler, Jim", "Arena Communications", "3,683.00"]
    )


def test_transportation_agenda_registration_and_industry_have_separate_sources():
    from alethical.api.services.finance_investigations import interpret

    for query in ["Transportation", "Transportation industry?"]:
        scope = interpret(query)
        assert (
            scope
            and scope.kind == "document"
            and scope.term == "transportation-representation"
        )
    scoped_payee = interpret("Which committees paid Transportation?")
    assert scoped_payee and scoped_payee.kind == "payee"
    case = docs.lookup_document_case("transportation-representation")
    assert case
    agenda, registration, industry = case.findings
    assert agenda.kind == "listed_representative"
    assert [c.document_id for c in agenda.citations] == [
        "house-hf1242-agenda",
        "house-hf1242-minutes",
    ]
    assert "John Hausladen and Pat Benner" in agenda.qualifications[0]
    assert all(docs.document_original(ref.document_id) for ref in agenda.citations)
    assert (
        registration.fields["year"] == 2025
        and registration.fields["client_registration"] == "545"
    )
    assert registration.citations[0].original_url.endswith("261582.pdf#page=115")
    assert (
        industry.citations[0].original_url == "https://www.mntrucking.org/about-the-mta"
    )
    assert all(not f.export_rows for f in case.findings)
