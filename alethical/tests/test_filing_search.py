"""The filing list should open the selected year and report, even on a later page."""

from datetime import date
from urllib.parse import parse_qs, urlsplit

from alethical.api.services import investigation_research as research
from alethical.db import models as m
from alethical.tests.filed_figures import publish_filings_snapshot
from alethical.tests.finance_fixtures import finance_db  # noqa: F401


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

    # A catalogue can reach further back than the linked committee figures.
    earlier = db.get(m.CampaignFinanceFilingReport, (snapshot, 2))
    earlier.filing_year = 2014
    db.flush()
    old = research.read(db, {**params, "year": 2014})["findings"][0]
    assert not old.get("path")
    assert old["fields"]["filing_year"] == 2014
    assert old["citations"] and old["qualifications"]
