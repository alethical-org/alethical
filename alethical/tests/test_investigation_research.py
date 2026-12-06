"""The filtered list, source evidence and saved rows must agree on every page."""

# ruff: noqa: F811
from decimal import Decimal
from uuid import uuid4
from alethical.db import models as m

from fastapi import HTTPException
import pytest

from alethical.api.services import investigation_research as research
from alethical.tests.test_election_comparison_reads import published  # noqa: F401
from alethical.tests.test_national_fcc_search import ready  # noqa: F401
from alethical.tests.finance_fixtures import finance_api, finance_db  # noqa: F401
from alethical.tests.test_identity_confirmations import VENDOR, board  # noqa: F401


def test_campaign_expense_across_pages_and_scope_pins(finance_db, board):  # noqa:F811
    scope = {"topic": "campaign-finance", "tab": "expenditures", "q": VENDOR}
    finance_db.add(
        m.CampaignFinanceExpenditureRow(
            snapshot_id=board.expenditures_snapshot_id,
            row_number=53,
            committee_reg_num="18135",
            vendor_name=VENDOR,
            amount=Decimal("27.25"),
            year=2026,
        )
    )
    finance_db.flush()
    initial = research.read(finance_db, scope, limit=1)
    assert initial["state"] == "ready" and initial["total"] >= 1
    item = initial["findings"][0]
    assert VENDOR == item["fields"]["payee_as_filed"]
    assert Decimal(item["fields"]["amount"]) > 0
    assert "Board expenditure download, record" in item["citations"][0]["locator"]
    assert item["export_rows"]["payment"][0]["amount"] == item["fields"]["amount"]
    version = initial["source_version"]
    assert research.resolve_findings(finance_db, scope, version, [item["id"]])[
        "findings"
    ] == [item]
    all_rows = research.resolve_findings(finance_db, scope, version)["findings"]
    assert len(all_rows) == initial["total"]
    other = research.read(
        finance_db,
        {"topic": "campaign-finance", "tab": "expenditures"},
        limit=1,
        offset=1,
    )
    assert (
        other["findings"]
        and research.resolve_findings(
            finance_db, other["scope"], version, [other["findings"][0]["id"]]
        )["findings"]
        == other["findings"]
    )
    with pytest.raises(HTTPException) as outside:
        research.resolve_findings(
            finance_db, {**scope, "payer": "9999999"}, version, [item["id"]]
        )
    assert outside.value.status_code == 422
    with pytest.raises(HTTPException) as stale:
        research.resolve_findings(finance_db, scope, str(uuid4()), [item["id"]])
    assert stale.value.status_code == 409


@pytest.mark.parametrize("topic", list(research.TOPICS))
def test_every_tab_reads_or_identifies_missing_coverage(finance_db, board, topic):  # noqa:F811
    for tab in research.tabs(topic):
        data = research.read(
            finance_db, {"topic": topic, "tab": tab["id"], "q": "A"}, limit=1
        )
        assert data["tabs"] == research.tabs(topic)
        if data["state"] == "ready":
            assert isinstance(data["total"], int) and data["source_version"]
            assert all(r["citations"] for r in data["findings"])
        else:
            assert data["state"] == "unavailable" and data["total"] is None


def test_report_cap_leaves_search_available(finance_db, board, monkeypatch):  # noqa:F811
    scope = {"topic": "campaign-finance", "tab": "expenditures"}
    source = research._money(
        finance_db, research.check(research.ResearchScope(**scope))
    )
    source.known_total = 5001
    monkeypatch.setattr(research, "_money", lambda *_: source)
    assert research.read(finance_db, scope, limit=1)["total"] == 5001
    with pytest.raises(HTTPException, match="5,001") as large:
        research.resolve_findings(finance_db, scope, source.version)
    assert large.value.status_code == 413


def test_published_lobbying_filters_open_profiles_without_combining_cost_and_gifts(
    finance_db,
):  # noqa:F811
    from alethical.tests.test_lobbying_api import _pair

    _pair(finance_db)
    for tab in research.tabs("lobbying"):
        section = research.read(finance_db, {"topic": "lobbying", "tab": tab["id"]})
        assert section["findings"], tab
        assert all(
            r["citations"][0]["source_url"].startswith("https://cfb.mn.gov/")
            and not r["export_rows"]
            for r in section["findings"]
        )


def test_refunds_reference_the_published_pdf_and_preserve_missing_program_evidence(
    finance_db,
):  # noqa:F811
    from alethical.tests.test_legislator_refunds_block import _summary

    summary = _summary(
        finance_db, 2020, rows=[("Example Committee", "House", "12", 4, "210.00", None)]
    )
    scope = {"topic": "pcr", "tab": "reported-contributions", "year": 2020}
    page = research.read(finance_db, scope)
    record = page["findings"][0]
    assert record["fields"]["contribution_count"] == 4
    assert record["citations"][0]["source_url"] == summary.source_url
    assert record["citations"][0]["locator"] == "Page 1, row 1"
    assert (
        research.read(finance_db, {**scope, "tab": "participating-committees"})["state"]
        == "unavailable"
    )


def test_election_candidate_search_reaches_the_original_return(finance_db, published):  # noqa:F811
    for tab in research.tabs("elections"):
        research.read(finance_db, {"topic": "elections", "tab": tab["id"]})
    data = research.read(
        finance_db, {"topic": "elections", "tab": "races-and-candidates", "q": "José"}
    )
    r = data["findings"][0]
    assert "José" in r["fields"]["candidate_names"]
    assert r["citations"][0]["source_url"].endswith("returns.txt")


def test_fcc_scope_and_original_resolve_at_the_same_generation(
    ready, finance_db, monkeypatch
):  # noqa:F811
    monkeypatch.setattr(research.fcc.FILES, "current", lambda _: ready)
    for tab in research.tabs("media-buys"):
        data = research.read(
            finance_db, {"topic": "media-buys", "tab": tab["id"]}, limit=1
        )
        assert (
            data["scope"]["year"] == 2026 and data["source_version"] == ready.release_id
        )
        r = data["findings"][0]
        assert research.resolve_findings(
            finance_db, data["scope"], data["source_version"], [r["id"]]
        )["findings"] == [r]
        if tab["id"] == "all-filings":
            assert r["path"].startswith("/media-buys/files/")
        with pytest.raises(HTTPException):
            research.resolve_findings(
                finance_db,
                {**data["scope"], "q": "zzzzunmatched"},
                data["source_version"],
                [r["id"]],
            )


def test_stream_and_web_pages_freeze_identical_order_and_sources(
    finance_db, board, ready, monkeypatch
):
    monkeypatch.setattr(research.fcc.FILES, "current", lambda _: ready)
    for scope in (
        {"topic": "campaign-finance", "tab": "expenditures"},
        {"topic": "donors", "tab": "giving-history"},
        {"topic": "media-buys", "tab": "all-filings"},
        {"topic": "media-buys", "tab": "all-filings", "pdf_only": True},
        {
            "topic": "media-buys",
            "tab": "all-filings",
            "q": "political",
            "doctype": "orders",
        },
        {"topic": "media-buys", "tab": "advertisers"},
        {"topic": "media-buys", "tab": "stations-and-providers"},
    ):
        page = research.read(finance_db, scope, limit=100)
        streamed = list(
            research.iter_snapshot_pages(
                finance_db, page["scope"], page["source_version"], 2
            )
        )
        assert all(0 < len(p) <= 2 for p in streamed)
        assert [f for p in streamed for f in p] == page["findings"], scope
        with pytest.raises(HTTPException, match="changed"):
            list(research.iter_snapshot_pages(finance_db, page["scope"], "stale", 2))


def test_normal_api_and_nested_selection_share_the_same_scope(
    finance_api, finance_db, board
):
    from alethical.db.session import get_db

    finance_api.app.dependency_overrides[get_db]().connection()
    for topic in research.TOPICS:
        nav = finance_api.get(
            "/api/v1/finance/research/" + topic, params={"navigation_only": "true"}
        )
        assert nav.status_code == 200, nav.text
        assert nav.json()["data"]["tabs"] == research.tabs(topic)
    page = finance_api.get(
        "/api/v1/finance/research/campaign-finance",
        params={"tab": "expenditures", "q": VENDOR, "year": 2026},
    ).json()["data"]
    assert (
        page["total"] == 1 and len(page["findings"][0]["export_rows"]["payment"]) == 1
    )
    assert finance_api.get("/api/v1/finance/research/no-such-topic").status_code == 404
    assert (
        finance_api.get(
            "/api/v1/finance/research/lobbying", params={"pdf_only": "true"}
        ).status_code
        == 422
    )
    finance_api.headers.pop("Authorization")
    assert (
        finance_api.get("/api/v1/finance/research/campaign-finance").status_code == 401
    )


def test_all_normal_topic_paths_return_the_right_view_and_source(
    finance_db, finance_api, board, published, ready, monkeypatch
):
    from alethical.tests.test_campaign_finance_lists_and_search import _register, _filer
    from alethical.tests.test_legislator_refunds_block import _summary
    from alethical.tests.test_lobbying_api import _pair

    _pair(finance_db)
    register = _register(finance_db, filer_count=1)
    _filer(
        finance_db,
        register,
        "90121",
        name="Test party unit",
        kind=m.CampaignFinanceFilerKind.party_unit,
    )
    _summary(
        finance_db, 2019, rows=[("Test candidate", "House", "11", 3, "125.00", None)]
    )
    finance_db.commit()
    monkeypatch.setattr(research.fcc.FILES, "current", lambda _: ready)
    for topic in research.TOPICS:
        for tab in research.tabs(topic):
            path = "/api/v1/finance/research/" + topic
            finance_db.connection()
            res = finance_api.get(path, params={"tab": tab["id"]})
            assert res.status_code == 200, (topic, tab, res.text)
            page = res.json()["data"]
            assert page["active_tab"] == tab["id"]
            if page["findings"]:
                assert page["findings"][0]["citations"][0]["source"]
            else:
                assert page["total"] == 0 or page["gaps"]


@pytest.mark.parametrize(
    "scope",
    [
        {"topic": "campaign-finance", "tab": "expenditures", "sort": "amount"},
        {"topic": "donors", "tab": "giving-history", "sort": "newest"},
        {"topic": "media-buys", "tab": "all-filings", "sort": "name"},
    ],
)
def test_sorting_and_scope_wide_gaps_are_pinned_for_complete_exports(
    finance_db, board, ready, monkeypatch, scope
):
    monkeypatch.setattr(research.fcc.FILES, "current", lambda _: ready)
    result = research.read(finance_db, scope, limit=100)
    notices = []
    pages = research.iter_snapshot_pages(
        finance_db, scope, result["source_version"], 2, on_gaps=notices.append
    )
    assert [row for page in pages for row in page] == result["findings"]
    assert notices == [result["gaps"]]
