"""The filing list should open the selected year and report, even on a later page."""

from datetime import date, timedelta
from urllib.parse import parse_qs, urlsplit

from alethical.api.services import investigation_research as research
from alethical.db import models as m
from alethical.tests.filed_figures import FETCHED_AT, publish_filings_snapshot
from alethical.tests.finance_fixtures import finance_api, finance_db  # noqa: F401


def test_filed_date_order_and_exact_report_across_pages(finance_db):  # noqa: F811
    db = finance_db
    snapshot = publish_filings_snapshot(db, filings=[])
    for row, name, filed in [
        (1, "Alpha", None),
        (2, "Beta", date(2026, 8, 4)),
        (3, "Gamma", date(2026, 11, 1)),
        (4, "Delta", date(2026, 11, 1)),
    ]:
        reg = str(19000 + row)
        db.add(
            m.CampaignFinanceFiler(
                snapshot_id=snapshot,
                registration_number=reg,
                name=name,
                kind=m.CampaignFinanceFilerKind.candidate_committee,
            )
        )
        db.add(
            m.CampaignFinanceFilingReport(
                snapshot_id=snapshot,
                row_number=row,
                registration_number=reg,
                filing_year=2026,
                report_type="C",
                report_name="Quarterly report",
                special_election=False,
                filed_date=filed,
                effective_amendment_index=1 if row != 4 else None,
            )
        )
    db.flush()
    params = {
        "topic": "campaign-finance",
        "tab": "filings",
        "year": 2026,
        "q": "Quarterly",
    }
    first = research.read(db, params, limit=1)
    assert first["total"] == 3
    assert first["findings"][0]["fields"]["committee"] == "Gamma"
    second = research.read(db, params, limit=1, offset=1)["findings"][0]
    assert second["fields"]["committee"] == "Beta"
    url = urlsplit(second["path"])
    assert url.path == "/money/committees/19002"
    assert parse_qs(url.query)["report_snapshot"] == [str(snapshot)]
    assert parse_qs(url.query)["year"] == ["2026"]
    assert parse_qs(url.query)["report"] == ["2"]
    assert (
        research.read(db, params, limit=1, offset=2)["findings"][0]["fields"][
            "committee"
        ]
        == "Alpha"
    )
    by_name = research.read(db, {**params, "sort": "committee"})
    assert [r["fields"]["committee"] for r in by_name["findings"]] == [
        "Alpha",
        "Beta",
        "Gamma",
    ]
    assert research.read(db, {**params, "q": "19002"})["total"] == 1
    assert research.read(db, {**params, "q": "bETa"})["total"] == 1
    assert research.read(db, {**params, "q": "%"})["total"] == 0

    # A catalogue can reach further back than the linked committee figures.
    earlier = db.get(m.CampaignFinanceFilingReport, (snapshot, 2))
    earlier.filing_year = 2014
    db.flush()
    old = research.read(db, {**params, "year": 2014})["findings"][0]
    assert not old.get("path")
    assert old["fields"]["filing_year"] == 2014
    assert old["citations"] and old["qualifications"]


def test_filing_receipt_backfill_invalidates_later_pages(finance_db, finance_api):  # noqa: F811
    db = finance_db
    snapshot = publish_filings_snapshot(db, filings=[])
    db.add(
        m.CampaignFinanceFiler(
            snapshot_id=snapshot,
            registration_number="19001",
            name="Candidate Committee",
            kind=m.CampaignFinanceFilerKind.candidate_committee,
            captured_at=FETCHED_AT - timedelta(days=2),
        )
    )
    reports = []
    for number, received in enumerate([date(2026, 2, 15), None], 1):
        row = m.CampaignFinanceFilingReport(
            snapshot_id=snapshot,
            row_number=number,
            registration_number="19001",
            filing_year=2026,
            report_type="C",
            report_name="Quarterly report",
            special_election=False,
            filed_date=received,
            effective_amendment_index=0,
        )
        reports.append(row)
        db.add(row)
    db.flush()
    endpoint = "/api/v1/finance/research/campaign-finance"
    params = {"tab": "filings", "limit": 1}
    assert (
        finance_api.get(
            endpoint, params=params, headers={"Authorization": ""}
        ).status_code
        == 401
    )
    response = finance_api.get(endpoint, params={**params, "version": ""})
    assert response.status_code == 200, response.text
    first = response.json()["data"]
    assert first["findings"][0]["fields"]["filed_date"] == "2026-02-15"
    assert (
        first["findings"][0]["citations"][0]["retrieved_at"]
        == (FETCHED_AT - timedelta(days=2)).isoformat()
    )
    reports[1].filed_date = date(2026, 4, 15)
    db.flush()
    stale = finance_api.get(
        endpoint, params={**params, "version": first["source_version"], "offset": 1}
    )
    assert stale.status_code == 409
    assert stale.json()["type"].endswith("/records-changed")
    latest = finance_api.get(endpoint, params=params).json()["data"]["findings"][0]
    assert latest["fields"]["filed_date"] == "2026-04-15"
    assert parse_qs(urlsplit(latest["path"]).query)["report_snapshot"] == [
        str(snapshot)
    ]


def test_missing_filing_rows_are_unavailable_not_no_matches(finance_db):  # noqa: F811
    db = finance_db
    snapshot = publish_filings_snapshot(db, filings=[])
    db.get(m.CampaignFinanceFilingSnapshot, snapshot).report_count = 1
    # Invalid and carried-forward rows cannot replace a missing first row.
    for number in (0, 2):
        db.add(
            m.CampaignFinanceFilingReport(
                snapshot_id=snapshot,
                row_number=number,
                registration_number="19001",
                filing_year=2026,
                report_type="C",
                report_name="Quarterly report",
                special_election=False,
                filed_date=None,
                effective_amendment_index=None,
            )
        )
    db.flush()
    page = research.read(db, {"topic": "campaign-finance", "tab": "filings"})
    assert page["state"] == "unavailable"
    assert page["total"] is None


def test_missing_committee_does_not_hide_a_filing(finance_db):  # noqa: F811
    db = finance_db
    snapshot = publish_filings_snapshot(db, filings=[])
    db.add(
        m.CampaignFinanceFilingReport(
            snapshot_id=snapshot,
            row_number=1,
            registration_number="19001",
            filing_year=2026,
            report_type="C",
            report_name="Quarterly report",
            special_election=False,
            filed_date=None,
            effective_amendment_index=0,
        )
    )
    db.flush()
    page = research.read(db, {"topic": "campaign-finance", "tab": "filings"})
    assert page["state"] == "unavailable"
    assert page["total"] is None


def test_filing_changes_with_same_count_invalidate_pages(finance_db, finance_api):  # noqa: F811
    db = finance_db
    snapshot = publish_filings_snapshot(db, filings=[])
    db.add(
        m.CampaignFinanceFiler(
            snapshot_id=snapshot,
            registration_number="19001",
            name="Candidate Committee",
            kind=m.CampaignFinanceFilerKind.candidate_committee,
        )
    )
    reports = [
        m.CampaignFinanceFilingReport(
            snapshot_id=snapshot,
            row_number=number,
            registration_number="19001",
            filing_year=2026,
            report_type="C",
            report_name=f"Report {number}",
            special_election=False,
            effective_amendment_index=0 if number != 3 else None,
        )
        for number in (1, 2, 3)
    ]
    db.add_all(reports)
    db.flush()

    endpoint = "/api/v1/finance/research/campaign-finance"
    params = {"tab": "filings", "limit": 1}
    first = finance_api.get(endpoint, params=params).json()["data"]
    assert first["total"] == 2
    assert first["findings"][0]["title"] == "Report 1"

    # A corrected publication marker removes one report and makes another
    # available. Neither report has a readable receipt and the total is unchanged.
    reports[0].effective_amendment_index = None
    reports[2].effective_amendment_index = 0
    db.flush()

    stale = finance_api.get(
        endpoint, params={**params, "version": first["source_version"], "offset": 1}
    )
    assert stale.status_code == 409
    assert stale.json()["type"].endswith("/records-changed")
    latest = finance_api.get(endpoint, params=params).json()["data"]
    assert latest["total"] == 2
    assert latest["findings"][0]["title"] == "Report 2"
