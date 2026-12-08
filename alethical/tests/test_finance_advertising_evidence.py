"""These original records establish the committee, agency and station charges."""

import csv
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi import HTTPException

from alethical.api.services import finance_investigations as investigations
from alethical.api.services.investigation_documents import original_board_citation
from alethical.tests.test_finance_access import api, bearer, db  # noqa: F401

SCOPE = {"kind": "document", "term": "kstp-511377", "year": 2026, "payer": "19287"}


def test_agreement_invoice_cash_and_in_kind_keep_their_own_sources():
    scope = investigations.interpret("KSTP invoice 511377-1")
    assert scope and scope.model_dump() == SCOPE
    result = investigations.answer(None, scope, limit=25, offset=0, version=None)
    invoice, agreement, campaign, gift = result["findings"]
    assert result["scope"] == SCOPE
    assert invoice["fields"]["invoice_number"] == "511377-1"
    assert [citation["pdf_page"] for citation in invoice["citations"]] == [1, 2]
    assert all(
        citation["source_version"]
        == "8dc0bf36b48604384cbbfcfd326ed780ca089daa1f901e99b09e64cbf0efc673"
        for citation in invoice["citations"]
    )
    gross, fee, due = (
        Decimal(invoice["fields"][key])
        for key in ("gross_billed", "listed_commission", "net_amount_due")
    )
    assert (gross, fee, due) == tuple(map(Decimal, ("4975.00", "746.25", "4228.75")))
    assert gross - fee == due
    assert agreement["fields"]["election_as_filed"] == "Primary, August 11, 2026"
    assert agreement["fields"]["flight_start"] == "2026-08-19"
    assert [citation["pdf_page"] for citation in agreement["citations"]] == [3, 4]
    assert (
        campaign["fields"]["row_count"] == 15
        and campaign["fields"]["paid"] == "2190700.00"
    )
    assert [citation["pdf_page"] for citation in campaign["citations"]] == [1, 226]
    assert gift["fields"]["in_kind"] == "501760.00" and gift["fields"]["paid"] == "0.00"
    assert gift["fields"]["contributor_registration"] == "20008"
    assert [citation["pdf_page"] for citation in gift["citations"]] == [216, 225, 32]
    assert gift["fields"]["party_vendor_as_filed"] == "Strategic Media Services, Inc."
    assert gift["fields"]["party_reported_paid"] == gift["fields"]["in_kind"]
    assert [(r["subject"], r["object"]) for r in result["relations"]] == [
        (invoice["id"], agreement["id"])
    ]
    assert not any(finding["export_rows"] for finding in result["findings"])
    for phrase in (
        "KSTP",
        "KSTP airtime",
        "KSTP order 510114",
        "KSTP invoice 510114-1",
    ):
        assert investigations.interpret(phrase).term == "kstp-airtime"


@pytest.mark.parametrize("changed", [{"year": 2025}, {"payer": "18334"}])
def test_wrong_reporting_period_or_registration_never_promotes_a_curated_match(changed):
    assert investigations.interpret("KSTP contract 511377", **changed) is None
    scope = investigations.Scope.model_validate({**SCOPE, **changed})
    with pytest.raises(HTTPException) as refused:
        investigations.answer(None, scope, limit=25, offset=0, version=None)
    assert refused.value.status_code == 422


def test_existing_reader_access_protects_source_documents(api):  # noqa: F811
    path = "/api/v1/finance/investigations"
    params = {"q": "KSTP order 511377"}
    editor = api.get(path, params=params, headers=bearer("team"))
    assert editor.status_code == 200, editor.text
    editor_cites = [
        c for f in editor.json()["data"]["findings"] for c in f["citations"]
    ]
    assert all(
        c["original_url"].startswith(
            ("https://files.fcc.gov/download/", "https://cfb.mn.gov/rptViewer/")
        )
        and "#page=" in c["original_url"]
        for c in editor_cites
    )

    reader = api.get(path, params=params, headers=bearer("unlisted"))
    assert reader.status_code == 200, reader.text
    assert (
        "files.fcc.gov/download/" not in reader.text and "rptViewer" not in reader.text
    )
    safe = [c for f in reader.json()["data"]["findings"] for c in f["citations"]]
    assert [c["source_version"] for c in safe] == [
        c["source_version"] for c in editor_cites
    ]
    assert {c["source_url"] for c in safe} == {
        "https://publicfiles.fcc.gov/",
        "https://cfb.mn.gov/reports-and-data/",
    }
    assert all(
        c["pdf_page"] and c["locator"] and c["link_purpose"] == "View source directory"
        for c in safe
    )


def test_bulk_in_kind_rows_resolve_the_shortened_agency_mention_to_its_source():
    source = (
        Path(__file__).parent / "fixtures/demuth_2026_strategic_media_expenditures.csv"
    )
    with source.open() as handle:
        rows = [r for r in csv.DictReader(handle) if r["In-kind?"] == "Yes"]
    assert len(rows) == 4
    for r in rows:
        row = dict(
            committee_reg_num=r["Committee reg num"],
            vendor_name=r["Vendor name"],
            vendor_city=r["Vendor city"],
            vendor_state=r["Vendor state"],
            year=int(r["Year"]),
            transaction_date=r["Date"],
            amount=r["Amount"],
            unpaid_amount=r["Unpaid amount"],
            type=r["Type"],
            purpose=r["Purpose"],
            in_kind=r["In-kind?"],
        )
        citation = original_board_citation(row, source_dataset="expenditures")
        assert citation and citation.pdf_page == 225
        assert citation.document_id == "board-19287-2026-E-0"
        assert (
            original_board_citation(
                dict(row, in_kind="No"), source_dataset="expenditures"
            )
            is None
        )


def test_governor_ticket_links_only_its_filed_registration_and_original_page(api):  # noqa: F811
    candidate_id = "dc7047b6bc44675d0d5186830236a63cde0624459fbe17313fbab44f26e24d00"
    path = "/api/v1/finance/media-buys/advertising/candidate-registration"
    result = api.get(
        path, params={"candidate_id": candidate_id}, headers=bearer("team")
    )
    assert result.status_code == 200
    [entry] = result.json()["data"]["registrations"]
    assert (entry["year"], entry["registration"], entry["name"]) == (
        2026,
        "19287",
        "Lisa Demuth for Governor",
    )
    assert (
        entry["citation"]["pdf_page"] == 1 and "19287" in entry["citation"]["locator"]
    )
    assert (
        api.get(path, params={"candidate_id": "a" * 64}, headers=bearer("team")).json()[
            "data"
        ]["registrations"]
        == []
    )
