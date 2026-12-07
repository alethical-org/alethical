"""Real Postgres joins: mutually exclusive report periods, payment rows and rankings."""

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import text

from alethical.api.services import committee_finance
from alethical.api.services.dashboard_party_house import read_ranking
from alethical.db import models as m
from alethical.tests.finance_fixtures import finance_api, finance_db  # noqa: F401
from alethical.tests.test_committee_page_reads import (
    Published,
    _clear,
    _filer,
    _filings_snapshot,
)
from alethical.db.session import get_session_factory


@pytest.fixture(name="db")
def database(seed_database):
    with get_session_factory()() as session:
        _clear(session)
        try:
            yield session
        finally:
            _clear(session)


YEAR = 2026
OCT = date(YEAR, 10, 19)
MAR = date(YEAR, 3, 31)


def _report(db, snapshot, n, reg, end, amendment=0):
    db.add(
        m.CampaignFinanceFilingReport(
            snapshot_id=snapshot.id,
            row_number=n,
            registration_number=reg,
            filing_year=YEAR,
            report_type="PG",
            cut_off_date=end,
            effective_amendment_index=amendment,
            special_election=False,
        )
    )


def _add_receipt(
    db,
    release,
    n,
    name,
    amount,
    *,
    party="20003",
    day=MAR,
    donor_reg=None,
    donor_type="Individual",
    kind="Contribution",
    in_kind="No",
):
    db.add(
        m.CampaignFinanceContributionRow(
            snapshot_id=release.contributions.snapshot_id,
            row_number=n,
            recipient_reg_num=party,
            recipient=party,
            recipient_type="PTU",
            recipient_subtype="SPU",
            contributor=name,
            contrib_reg_num=donor_reg,
            contrib_type=donor_type,
            receipt_type=kind,
            in_kind=in_kind,
            receipt_date=day,
            amount=amount,
            year=YEAR,
        )
    )


def _add_payment(
    db, release, n, reg, purpose, amount, unpaid="0", *, name="Vendor One", in_kind="No"
):
    db.add(
        m.CampaignFinanceExpenditureRow(
            snapshot_id=release.expenditures.snapshot_id,
            row_number=n,
            committee_reg_num=reg,
            committee_name="Committee " + reg,
            entity_type="PCC",
            vendor_name=name,
            purpose=purpose,
            transaction_date=MAR,
            year=YEAR,
            amount=amount,
            unpaid_amount=unpaid,
            in_kind=in_kind,
            type="Campaign Expenditure",
        )
    )


@pytest.fixture()
def held(db):
    return _published_filings(db)


def _published_filings(db):
    published = Published(db)
    snapshot = _filings_snapshot(db)
    published.release.filing_snapshot_id = snapshot.id
    published.release.fetch_completed_at = datetime(2026, 12, 7, tzinfo=UTC)
    for reg, name in [("20003", "State DFL"), ("20008", "State Republican")]:
        _filer(db, snapshot, reg, name=name, kind=m.CampaignFinanceFilerKind.party_unit)
    for reg, seat in [("19761", "House"), ("19001", "House"), ("19002", "Senate")]:
        _filer(db, snapshot, reg, name="Committee " + reg, office=seat)
    _report(db, snapshot, 1, "20003", OCT, amendment=1)
    _report(db, snapshot, 2, "20003", MAR)
    _report(db, snapshot, 3, "20008", MAR)
    _report(db, snapshot, 4, "19761", OCT)
    _report(db, snapshot, 5, "19001", OCT, amendment=None)
    _report(db, snapshot, 6, "19002", OCT)
    # A scheduled report and a prior effective edition cannot double-count a download row.
    _report(db, snapshot, 7, "20008", OCT, amendment=None)
    db.commit()
    return committee_finance.current_release(db)


def test_party_rankings_scopes_and_source_rows(db, held):
    _add_receipt(db, held, 1, "Donor A", "100.1250")
    _add_receipt(db, held, 2, "Donor A", "40", donor_reg="0", in_kind="Yes")
    _add_receipt(db, held, 3, "Donor B", "10", donor_reg="0")
    _add_receipt(
        db, held, 4, "Filer as named", "85", donor_reg="35001", donor_type="Party Unit"
    )
    _add_receipt(
        db, held, 5, "Filer renamed", "85", donor_reg="35001", donor_type="Party Unit"
    )
    _add_receipt(db, held, 6, "Loan", "10000", kind="Loan Payable")
    _add_receipt(db, held, 7, "Local donor", "20000", party="20004")
    _add_receipt(db, held, 8, "Donor C", "35", party="20008")
    _add_receipt(db, held, 9, "After cutoff", "5000", party="20008", day=OCT)
    db.flush()
    a, b = read_ranking(db, held, "party-donors")["groups"]
    assert [a["label"], b["label"]] == ["DFL", "Republican"]
    assert (a["from_date"], a["to_date"], b["to_date"]) == (
        "2026-01-01",
        "2026-10-19",
        "2026-03-31",
    )
    assert [Decimal(r["amounts"]["total"]) for r in a["rows"]] == [
        170,
        Decimal("140.1250"),
        10,
    ]
    assert b["total"] == 1
    key = a["rows"][1]["key"]
    page = read_ranking(
        db, held, "party-donors", group="dfl", key=key, measure="total", limit=1
    )
    assert page["total"] == 2 and len(page["records"]) == 1
    source = page["records"][0]
    assert source["citations"][0]["locator"] == "Contribution download, record 1"
    assert source["citations"][0]["source_url"] == held.contributions.source_url
    saved = read_ranking(
        db,
        held,
        "party-donors",
        group="dfl",
        key=key,
        measure="total",
        ids={source["id"], f"{held.contributions.snapshot_id}:8"},
    )
    assert [r["id"] for r in saved["records"]] == [source["id"]]
    assert (
        read_ranking(db, held, "party-donors", group="republican")["groups"][0]["rows"][
            0
        ]["label"]
        == "Donor C"
    )


def test_house_uses_paid_rows_and_unclassified_purposes_with_vendors(db, held):
    _add_payment(db, held, 1, "19761", "Direct mail", "100", "25")
    _add_payment(
        db, held, 2, "19761", "Printing and photocopying: district flyer", "25"
    )
    _add_payment(db, held, 3, "19761", None, "50", name="Vendor Two")
    _add_payment(db, held, 4, "19001", "Printing", "500")
    _add_payment(db, held, 5, "19002", "Printing", "500")
    _add_payment(db, held, 6, "19761", "Printing", "500", "500")
    _add_payment(db, held, 7, "19761", "Printing", "1000", in_kind="Yes")
    db.flush()
    result = read_ranking(db, held, "house-spending")
    assert result["excluded"] == [
        {"label": "Committee 19001", "reason": "No filing available for this period"}
    ]
    assert [
        (r["label"], Decimal(r["amounts"]["total"]))
        for r in result["groups"][0]["rows"]
    ] == [("Printing and mail", 100), ("Uncategorized", 50)]
    category = dict(group="categories", key="Printing and mail")
    details = read_ranking(db, held, "house-spending", **category, measure="total")
    assert [Decimal(f["fields"]["amount"]) for f in details["records"]] == [75, 25]
    exported = details["records"][0]["export_rows"]["payment"][0]
    assert Decimal(exported["amount"]) == 75
    assert exported["row_or_page_locator"] == "Expenditure download, record 1"
    assert exported["source_url"] == held.expenditures.source_url
    vendors = read_ranking(db, held, "house-spending", **category)["groups"][0]
    vendor = vendors["rows"][0]
    assert vendor["count"] == 2 and Decimal(vendor["amounts"]["total"]) == 100
    vendor_detail = read_ranking(
        db,
        held,
        "house-spending",
        group=vendors["key"],
        key=vendor["key"],
        measure="total",
    )
    assert vendor_detail["records"] == details["records"]
    assert (
        read_ranking(
            db,
            held,
            "house-spending",
            group="categories",
            key="Uncategorized",
            measure="total",
        )["records"][0]["fields"]["purpose_as_filed"]
        is None
    )


def test_unknown_paid_amount_and_unreadable_donor_do_not_become_zero(db, held):
    _add_receipt(db, held, 1, "Known", "30")
    _add_receipt(db, held, 2, "Unknown", None)
    _add_payment(db, held, 1, "19761", "Supplies", "100", unpaid=None)
    db.flush()
    party = read_ranking(db, held, "party-donors")["groups"][0]
    assert not party["rows"] and "missing" in party["note"]
    house = read_ranking(db, held, "house-spending")
    assert not house["groups"] and "amount paid" in house["note"]


def test_each_party_pages_independently_and_keeps_its_whole_count(db, held):
    for n, (party, name) in enumerate(
        [("20003", "B"), ("20003", "A"), ("20008", "Only donor")], start=1
    ):
        _add_receipt(db, held, n, name, "1", party=party)
    db.flush()

    def page(offset):
        groups = read_ranking(db, held, "party-donors", offset=offset, limit=1)[
            "groups"
        ]
        return [(g["total"], [r["label"] for r in g["rows"]]) for g in groups]

    assert page(0) == [(2, ["A"]), (1, ["Only donor"])]
    assert page(1) == [(2, ["B"]), (1, [])]
    assert page(2) == [(2, []), (1, [])]

    # Missing evidence still withholds one party even beyond its last page.
    _add_receipt(db, held, 4, "", "1", party="20008")
    db.flush()
    dfl, republican = read_ranking(db, held, "party-donors", offset=2, limit=1)[
        "groups"
    ]
    assert dfl["total"] == 2 and dfl["rows"] == []
    assert republican["total"] == 0 and "missing" in republican["note"]


def test_house_paging_preserves_empty_totals_and_unpaid_rows_with_missing_fields(
    db, held
):
    _add_payment(db, held, 1, "19761", "Printing", "100", unpaid="100")
    db.flush()
    empty = read_ranking(db, held, "house-spending")["groups"][0]
    assert empty["total"] == 0 and empty["rows"] == []
    _add_payment(db, held, 2, "19761", "Mailing", "1")
    _add_payment(db, held, 3, "19761", "Advertising", "1")
    db.flush()
    page = read_ranking(db, held, "house-spending", offset=1, limit=1)["groups"][0]
    assert page["total"] == 2 and [r["key"] for r in page["rows"]] == [
        "Printing and mail"
    ]
    past = read_ranking(db, held, "house-spending", offset=2, limit=1)["groups"][0]
    assert past["total"] == 2 and past["rows"] == []
    _add_payment(db, held, 4, "19761", "Printing", "1", unpaid="1", in_kind=None)
    db.flush()
    withheld = read_ranking(db, held, "house-spending", offset=2, limit=1)
    assert not withheld["groups"] and "missing" in withheld["note"]


def test_closing_report_uses_registration_end_and_future_periods_stay_out(db, held):
    snapshot_id = held.filing_snapshot_id
    filer = db.get(m.CampaignFinanceFiler, (snapshot_id, "19761"))
    filer.termination_date = date(2026, 11, 20)
    _report(
        db,
        db.get(m.CampaignFinanceFilingSnapshot, snapshot_id),
        8,
        "19761",
        date(2026, 12, 31),
    )
    _report(
        db,
        db.get(m.CampaignFinanceFilingSnapshot, snapshot_id),
        9,
        "19001",
        date(2026, 12, 31),
    )
    _add_payment(db, held, 1, "19761", "Printing", "10")
    _add_payment(db, held, 2, "19001", "Printing", "100")
    db.flush()
    answer = read_ranking(db, held, "house-spending")
    assert (answer["from_date"], answer["to_date"]) == ("2026-01-01", "2026-11-20")
    assert answer["groups"][0]["rows"][0]["amounts"] == {"total": "10.0000"}
    assert len(answer["excluded"]) == 1


def test_dashboard_ranking_endpoint_saves_scoped_ids_and_rejects_stale_filings(
    finance_api,  # noqa: F811
    finance_db,  # noqa: F811
):
    db, api = finance_db, finance_api
    held = _published_filings(db)
    # The dollar file and register update independently on this release.
    db.get(m.CampaignFinanceRelease, held.id).filing_snapshot_id = None
    _add_receipt(db, held, 1, "A donor", "20", party="20008")
    _add_receipt(db, held, 2, "A donor", "40", party="20008", day=OCT)
    _add_receipt(db, held, 3, "Other donor", "15", party="20008")
    db.commit()

    path = "/api/v1/finance/investigations/dashboard-rankings/party-donors"

    def get(params):
        response = api.get(path, params=params)
        assert response.status_code == 200, response.text
        return response.json()["data"]

    summary = get({})
    version = summary["source_version"]
    party = summary["groups"][1]
    assert (party["label"], party["from_date"], party["to_date"]) == (
        "Republican",
        "2026-01-01",
        "2026-03-31",
    )
    row = party["rows"][0]
    assert row["label"] == "A donor" and Decimal(row["amounts"]["total"]) == 20
    selection = {"group": party["key"], "key": row["key"], "measure": "total"}
    assert api.get(path.replace("party-donors", "bogus")).status_code == 422
    assert api.get(path, params={**selection, "measure": "bogus"}).status_code == 422
    assert api.get(path, params={**selection, "measure": "oppose"}).status_code == 422
    record = get({**selection, "version": version})["records"][0]

    group = {
        "context": {
            "question": "Which donors?",
            "scope": {
                "kind": "dashboard_ranking",
                "ranking": "party-donors",
                "year": 2026,
                **selection,
            },
            "position": "/investigate",
            "trail": [],
        },
        "mode": "selected",
        "ids": [record["id"]],
        "source_version": version,
    }

    def save(g):
        # The test client reuses the open, repeatable-read fixture connection.
        db.execute(text("SELECT 1"))
        return api.post(
            "/api/v1/finance/workspace/reports",
            json={
                "request_id": str(uuid4()),
                "title": "Verified contributions",
                "groups": [g],
            },
        )

    saved = save(group)
    assert saved.status_code == 200, saved.text
    findings = saved.json()["data"]["findings"]
    assert [(x["evidence_key"], x["fields"], x["citations"]) for x in findings] == [
        (record["evidence_key"], record["fields"], record["citations"])
    ]
    assert (
        save({**group, "ids": [f"{held.contributions.snapshot_id}:3"]}).status_code
        == 409
    )

    next_register = _filings_snapshot(db)
    _filer(
        db,
        next_register,
        "20008",
        name="State Republican",
        kind=m.CampaignFinanceFilerKind.party_unit,
    )
    _report(db, next_register, 1, "20008", OCT, amendment=1)
    db.commit()
    assert api.get(path, params={**selection, "version": version}).status_code == 409
    assert save(group).status_code == 409
    current = get({})
    assert current["source_version"] != version
    latest = current["groups"][1]
    assert latest["to_date"] == "2026-10-19"
    assert Decimal(latest["rows"][0]["amounts"]["total"]) == 60
