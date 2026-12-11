"""The Alethical.AI account screens operate on distinct source rows and registration numbers."""

# ruff: noqa: F811
from datetime import date
from decimal import Decimal

from sqlalchemy import select

from alethical.api.services import finance_pcr_accounts as pcr
from alethical.api.services import investigation_research as research
from alethical.db import models as m
from alethical.tests.finance_fixtures import finance_api, finance_db  # noqa: F401
from alethical.tests.test_identity_confirmations import board, gift  # noqa: F401
from alethical.tests.test_campaign_finance_landing_reads import (
    _filer,
    _filings_snapshot,
)
from alethical.tests.test_legislator_refunds_block import _summary
from alethical.tests.test_finance_vendor_research import expenses, page  # noqa: F401


def test_board_source_categories_and_pinned_page(
    finance_db, finance_api, board, expenses
):
    g = board.contributions_snapshot_id
    finance_db.add_all(
        [
            gift(
                g,
                101,
                contributor="Fund as filed",
                contrib_type="Political Committee/Fund",
            ),
            gift(
                g,
                102,
                contributor="Fund as filed",
                contrib_type="Political Committee/Fund",
                receipt_type="Miscellaneous",
            ),
        ]
    )
    finance_db.flush()

    def read(**args):
        return page(finance_api, "account-research", year=2026, **args)

    groups = read(tab="contributions", q="Fund as filed")["groups"]
    assert len(groups) == 1 and groups[0]["key"] == "pacs" and groups[0]["records"] == 1
    for query in ("Fund as filed", "Example for Senate"):
        for group in read(tab="contributions", q=query)["groups"]:
            detail = read(tab="contributions", category=group["key"], q=query)
            assert detail["total"] == group["records"]
            assert detail["measure"]["amount"] == group["amount"]
            assert detail["measure"]["missing"] == group["missing"]
    direct = read(tab="expenditures", category="purchases", q="Union Print", limit=1)
    assert direct["total"] == 2 and Decimal(direct["measure"]["amount"]) == 400
    next_page = read(
        tab="expenditures",
        category="purchases",
        q="Union Print",
        limit=1,
        offset=1,
        version=direct["source_version"],
    )
    assert next_page["rows"][0]["key"] != direct["rows"][0]["key"]
    for tab, category, query in (
        ("expenditures", "purchases", "Print, Union"),
        ("contributions", "pacs", "Fund as filed"),
    ):
        displayed = read(tab=tab, category=category, q=query)
        scope = {
            "kind": "research",
            "topic": "campaign-finance",
            "tab": tab,
            "year": 2026,
            "q": query,
            "account_list": {"category": category},
        }
        assert displayed["rows"]
        frozen = research.resolve_findings(
            finance_db, scope, displayed["source_version"]
        )
        assert {row["id"] for row in frozen["findings"]} == {
            f"campaign-finance:{tab}:{row['key']}" for row in displayed["rows"]
        }
        assert all(row["citations"] for row in frozen["findings"])
    assert (
        finance_api.get(
            "/api/v1/finance/investigations/account-research",
            params={"tab": "expenditures", "version": "stale"},
        ).status_code
        == 409
    )


def test_report_directory_uses_the_same_year_category_and_name(
    finance_db, finance_api, board
):
    snapshot = _filings_snapshot(finance_db, filer_count=3)
    _filer(finance_db, snapshot, "10001", name="Shared candidate")
    _filer(finance_db, snapshot, "10002", name="Other candidate")
    _filer(
        finance_db,
        snapshot,
        "20001",
        name="Shared party",
        kind=m.CampaignFinanceFilerKind.party_unit,
    )
    finance_db.flush()
    year = date.today().year
    displayed = page(
        finance_api,
        "account-research",
        tab="candidate-committees",
        year=year,
        q="Shared",
    )
    assert [row["registration"] for row in displayed["rows"]] == ["10001"]
    scope = {
        "kind": "research",
        "topic": "campaign-finance",
        "tab": "committees-and-pacs",
        "year": year,
        "q": "Shared",
        "account_list": {"category": "candidate-committees"},
    }
    frozen = research.resolve_findings(finance_db, scope, displayed["report_version"])
    assert [row["id"] for row in frozen["findings"]] == [
        "campaign-finance:committees-and-pacs:10001"
    ]
    assert frozen["findings"][0]["citations"]


def test_possible_transfer_keeps_both_source_rows_out_of_confirmed_total(
    finance_db, finance_api, board, expenses
):
    finance_db.add(
        gift(
            board.contributions_snapshot_id,
            450,
            contributor="DGA Victory Fund",
            contrib_type="Political Committee/Fund",
            contrib_reg_num="41174",
            recipient="Recipient PAC",
            recipient_reg_num="20348",
            receipt_date=date(2026, 10, 6),
            amount=Decimal(300000),
        )
    )
    finance_db.flush()
    data = page(
        finance_api,
        "account-research",
        year=2026,
        tab="contributions",
        category="between",
        q="Recipient PAC",
    )
    assert [(r["side"], r["possible"]) for r in data["rows"]] == [
        ("Recipient", True),
        ("Giver", True),
    ]
    assert all(not r["checked"] for r in data["rows"])
    assert data["confirmed"]["records"] == 0


def test_refund_sources_keep_accounts_and_program_years_separate(
    finance_db, finance_api
):
    snap = _filings_snapshot(finance_db, filer_count=5)
    for reg, name in [
        ("19287", "Demuth for Governor"),
        ("18334", "Demuth for House"),
        ("20222", "3rd Congressional District RPM"),
        ("20502", "3rd Congressional District DFL"),
        ("20008", "Republican Party of Minn"),
    ]:
        _filer(
            finance_db,
            snap,
            reg,
            kind=m.CampaignFinanceFilerKind.party_unit
            if reg.startswith("2")
            else m.CampaignFinanceFilerKind.candidate_committee,
            name=name,
        )
    for reg, expected in [
        ("19287", (70, "7064.83")),
        ("18334", (9, "975.00")),
        ("20222", (20, "2490.00")),
        ("20502", (2, "150.00")),
        ("20008", (4353, "452448.48")),
    ]:
        data = page(finance_api, "pcr-accounts", tab="history", year=2025, reg=reg)
        row = next(r for r in data["rows"] if r["year"] == 2025)
        assert (row["count"], row["amount"]) == expected
        if reg == "18334":
            assert row["name"] == "Lisa Demuth for House of Representatives"
        assert row["revenue_source"].startswith(pcr.REVENUE[2025] + "#page=")
    overview = page(finance_api, "pcr-accounts", tab="overview")
    assert overview["party_refunds"] == {"year": 2025, "rows": 3, "amount": "455088.48"}
    coverage = page(finance_api, "pcr-accounts", tab="sources-and-coverage")["coverage"]
    assert [r["year"] for r in coverage["revenue"]] == [2024, 2025]
    assert coverage["participation"][0]["year"] == 2026
    totals = {
        r["year"]: (r["amount"], r["count"])
        for r in overview["rows"]
        if r["kind"] == "statewide"
    }
    assert totals == {2025: ("3350321.63", 35697), 2024: ("4928545.07", 53028)}


def test_reported_gifts_require_dated_participation(finance_db, finance_api, board):
    g = board.contributions_snapshot_id
    finance_db.add_all(
        [
            gift(
                g,
                241,
                contrib_type="Individual",
                receipt_type="Contribution",
                contributor="Tessaly, Rowan",
                recipient_reg_num="19287",
                receipt_date=date(2026, 4, 1),
            ),
            gift(
                g,
                242,
                contrib_type="Individual",
                contributor="Tessaly, Rowan",
                receipt_type="Miscellaneous",
                recipient_reg_num="19287",
                receipt_date=date(2026, 4, 1),
            ),
            gift(
                g,
                243,
                contrib_type="Individual",
                contributor="Tessaly, Rowan",
                recipient_reg_num="0",
            ),
        ]
    )
    finance_db.flush()
    answer = page(
        finance_api,
        "pcr-accounts",
        tab="reported-contributions",
        q="Rowan Tessaly",
        year=2026,
    )
    assert [r["key"] for r in answer["rows"]] == [241]
    assert answer["source_version"] == str(board.id)


def test_refund_match_requires_exact_candidate_name(finance_db):
    summary = _summary(
        finance_db,
        2025,
        rows=[
            ("Demuth, Lisa", "House", "13A", 9, "975.00", None),
            ("Demuth, Lisa Marie", "House", "13A", 9, "975.00", None),
        ],
    )
    rows = pcr._rows(
        finance_db,
        2025,
        [summary],
        {"18334": ("Lisa Demuth for House of Representatives", "candidate_committee")},
    )
    board_rows = {r["printed"]: r["registration"] for r in rows if r["printed"]}
    assert board_rows["Demuth, Lisa"] == "18334"
    assert board_rows["Demuth, Lisa Marie"] is None


def test_overview_counts_the_register_once_and_skips_unrelated_party_detail(
    finance_db, finance_api, board, expenses
):
    from alethical.tests.test_money_read_costs import Statements

    snapshot = _filings_snapshot(finance_db, filer_count=1)
    _filer(finance_db, snapshot, "12345")
    # Include an undated filer through the same calendar-year rule as its directory.
    year = date.today().year
    directory = page(
        finance_api, "account-research", tab="candidate-committees", year=year
    )
    with Statements() as reads:
        overview = page(finance_api, "account-research", tab="overview", year=year)
    assert overview["accounts"] == {
        "candidate-committees": directory["total"],
        "party-units": 0,
        "pacs": 0,
    }
    assert (
        len(
            [
                s
                for s in reads.touching("FROM cf_filer LEFT OUTER JOIN")
                if "cf_filing_report" in s
            ]
        )
        == 1
    )

    # No recipient mirror in this year: paying-party lookup cannot affect the result.
    with Statements() as reads:
        empty = page(finance_api, "account-research", tab="overview", year=2001)
    assert empty["metrics"]["purchases"] == {"records": 0, "missing": 0, "amount": None}
    assert empty["metrics"]["all-expenses"] == empty["metrics"]["purchases"]
    assert not reads.touching("cf_party_approved_report")


def test_purchase_filter_matches_filed_classification_and_missing_amounts(
    finance_db, finance_api, board
):
    from alethical.api.services import finance_payment_kinds as kinds

    model = m.CampaignFinanceExpenditureRow
    cases = [
        (None, None, None, True),  # missing filed fields still have a record
        (None, "No", "Wire transfer fee", True),
        (None, "No", "Contribution processing fees", True),
        (None, "No", "  LOAN REPAYMENT  ", False),
        (None, "No", "Transfer from PAC", False),
        (None, "No", "Contribution refund", False),
        (None, "No", "Donation to registered committee", False),
        ("Contribution", "No", None, False),
        (None, "Yes", "Advertising", False),
    ]
    year = 2005
    for i, (kind, in_kind, purpose, _) in enumerate(cases, 1):
        finance_db.add(
            model(
                snapshot_id=board.expenditures_snapshot_id,
                row_number=900 + i,
                year=year,
                type=kind,
                in_kind=in_kind,
                purpose=purpose,
                amount=None if i == 1 else Decimal("2.25"),
            )
        )
    finance_db.flush()
    scope = [model.snapshot_id == board.expenditures_snapshot_id, model.year == year]
    results = finance_db.execute(
        select(kinds.vendor_expense(model), kinds.payment_kind(model))
        .where(*scope)
        .order_by(model.row_number)
    ).all()
    assert [(match, category == "vendor_expense") for match, category in results] == [
        (expected, expected) for *_, expected in cases
    ]
    metrics = page(finance_api, "account-research", tab="overview", year=year)[
        "metrics"
    ]
    assert metrics["purchases"] == {"records": 3, "missing": 1, "amount": "4.5000"}
    assert metrics["all-expenses"] == {"records": 9, "missing": 1, "amount": "18.0000"}


def test_overview_reuses_saved_totals_for_the_same_published_release(
    finance_db, finance_api, board, expenses, monkeypatch
):
    from alethical.api.services import finance_account_research as accounts
    from alethical.tests.test_money_read_costs import Statements

    year = date.today().year
    first = page(finance_api, "account-research", tab="overview", year=year)
    with Statements() as reads:
        again = page(finance_api, "account-research", tab="overview", year=year)
    assert again == first
    # The 3 file totals and the register count are not read a second time.
    assert not reads.touching("cf_contribution_row")
    assert not reads.touching("FROM cf_filer LEFT OUTER JOIN")

    # A saved answer is never handed out to be changed by its caller.
    again["metrics"]["contributions"]["records"] = -1
    assert page(finance_api, "account-research", tab="overview", year=year) == first

    # Another year is counted on its own.
    with Statements() as reads:
        page(finance_api, "account-research", tab="overview", year=2001)
    assert reads.touching("cf_contribution_row")

    accounts.clear_saved_overviews()
    with Statements() as reads:
        assert page(finance_api, "account-research", tab="overview", year=year) == first
    assert reads.touching("cf_contribution_row")

    # A saved answer is counted again once it is 30 minutes old.
    monkeypatch.setattr(accounts, "OVERVIEW_SAVED_SECONDS", 0)
    with Statements() as reads:
        assert page(finance_api, "account-research", tab="overview", year=year) == first
    assert reads.touching("cf_contribution_row")
