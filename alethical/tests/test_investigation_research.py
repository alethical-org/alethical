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
    for tab in ("races-and-candidates", "results"):

        def search(query):
            return research.read(
                finance_db, {"topic": "elections", "tab": tab, "q": query}
            )["findings"]

        assert search("Example, José") == search("José Example") != []
        assert search("Another José") == []
    r = data["findings"][0]
    assert "José" in r["fields"]["candidate_names"]
    assert any("José" in name for name in r["candidate_names"])
    assert "/money/races/house?election=" in r["path"] and "&race=" in r["path"]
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


def test_published_donor_groups_match_unfiltered_source_and_preserve_search(
    finance_db, board
):
    from sqlalchemy import delete, event, func, select
    from alethical.pipeline import campaign_finance as ingestion
    from alethical.tests.test_identity_confirmations import gift

    snapshot = finance_db.get(
        m.CampaignFinanceSnapshot, board.contributions_snapshot_id
    )
    for n, (kind, amount) in enumerate(
        [
            (None, None),
            ("Not given", "0.0000"),
            ("Association", "1.0050"),
            ("Association", "-0.0100"),
        ],
        start=80,
    ):
        finance_db.add(gift(snapshot.id, n, contrib_type=kind, amount=amount))
    finance_db.flush()
    snapshot.row_count = finance_db.scalar(
        select(func.count())
        .select_from(m.CampaignFinanceContributionRow)
        .where(m.CampaignFinanceContributionRow.snapshot_id == snapshot.id)
    )
    finance_db.flush()
    scope = {"topic": "donors", "tab": "overview"}
    old = research.read(finance_db, scope)
    queried = research.read(finance_db, scope | {"q": "association"})
    annual = research.read(finance_db, scope | {"year": 2026})
    ingestion.measure_contribution_types(finance_db, snapshot)
    finance_db.flush()
    sql = []

    def capture(_conn, _cursor, statement, *_):
        sql.append(statement.lower())

    bind = finance_db.get_bind()
    event.listen(bind, "before_cursor_execute", capture)
    try:
        assert research.read(finance_db, scope) == old
        assert not any(
            "group by cf_contribution_row.contrib_type" in stmt for stmt in sql
        )
        assert research.read(finance_db, scope | {"q": "association"}) == queried
        assert any("group by cf_contribution_row.contrib_type" in stmt for stmt in sql)
        assert research.read(finance_db, scope | {"year": 2026}) == annual
        finding = old["findings"][0]
        assert research.resolve_findings(
            finance_db, scope, old["source_version"], [finding["id"]]
        )["findings"] == [finding]
    finally:
        event.remove(bind, "before_cursor_execute", capture)

    # Even one missing row makes the complete-file totals unsafe to show.
    finance_db.execute(
        delete(m.CampaignFinanceContributionRow).where(
            m.CampaignFinanceContributionRow.snapshot_id == snapshot.id,
            m.CampaignFinanceContributionRow.row_number == 80,
        )
    )
    incomplete = research.read(finance_db, scope)
    assert incomplete["state"] == "unavailable" and incomplete["total"] is None
    assert (
        research.read(finance_db, scope | {"q": "association"})["state"]
        == "unavailable"
    )
    with pytest.raises(HTTPException, match="Open an available source"):
        research.resolve_findings(finance_db, scope, old["source_version"])


def test_donor_backfill_measures_only_a_complete_current_file(finance_db, board):
    from importlib import import_module
    from sqlalchemy import func, select, text
    from alethical.tests.test_campaign_finance_landing_reads import _download_snapshot

    migration = import_module("alethical.alembic.versions.0106_donor_type_totals")
    active = finance_db.get(m.CampaignFinanceSnapshot, board.contributions_snapshot_id)
    archived = _download_snapshot(finance_db, m.CampaignFinanceDataset.contributions)
    n = finance_db.scalar(
        select(func.count())
        .select_from(m.CampaignFinanceContributionRow)
        .where(m.CampaignFinanceContributionRow.snapshot_id == active.id)
    )
    assert n > 0
    active.row_count = n + 1
    finance_db.flush()
    finance_db.execute(text(migration.CURRENT_FILE_TOTALS))
    finance_db.refresh(active)
    assert active.contribution_type_totals is None
    active.row_count = n
    finance_db.flush()
    finance_db.execute(text(migration.CURRENT_FILE_TOTALS))
    finance_db.refresh(active)
    finance_db.refresh(archived)
    assert sum(row["records"] for row in active.contribution_type_totals) == n
    assert archived.contribution_type_totals is None


def test_donor_drilldown_reproduces_exact_filed_group_and_period(finance_db, board):
    from urllib.parse import parse_qsl, urlsplit
    from alethical.tests.test_identity_confirmations import gift

    name = "Example & Associates, Terry"
    for num, typ, rec, year in [
        (61, "Individual", "18135", 2026),
        (62, "Lobbyist", "19020", 2026),
        (63, "Individual", None, 2026),
        (64, "Organization", "17868", 2026),
        (65, "Individual", "999", 2025),
    ]:
        finance_db.add(
            gift(
                board.contributions_snapshot_id,
                num,
                contributor=name,
                contrib_type=typ,
                recipient_reg_num=rec,
                year=year,
            )
        )
    finance_db.add(
        gift(
            board.contributions_snapshot_id,
            66,
            contributor=name + " Jr",
            contrib_type="Individual",
        )
    )
    finance_db.flush()
    aggregate = research.read(
        finance_db, {"topic": "donors", "tab": "individuals", "q": name, "year": 2026}
    )
    exact = next(r for r in aggregate["findings"] if r["title"] == name)
    assert exact["fields"]["recipient_registrations"] == 2
    assert exact["fields"]["rows_without_registration"] == 1
    url = urlsplit(exact["path"])
    query = dict(parse_qsl(url.query))
    version = query.pop("version")
    assert query["subject"] == name and query["subject_kind"] == "individuals"
    details = research.read(finance_db, {"topic": "donors", **query}, version=version)
    assert details["total"] == 3
    assert {r.get("path") for r in details["findings"]} == {
        "/money/committees/18135",
        "/money/committees/19020",
        None,
    }
    assert all(r["title"] == name for r in details["findings"])
    assert (
        research.resolve_findings(finance_db, details["scope"], version)["findings"]
        == details["findings"]
    )


def test_grouped_pages_keep_exact_totals_even_beyond_the_last_result(finance_db, board):
    scope = {"topic": "vendors", "tab": "paying-committees"}
    first = research.read(finance_db, scope, limit=1)
    assert len(first["findings"]) == 1 and first["total"] >= 1
    assert "_total" not in first["findings"][0]["fields"]
    past_end = research.read(finance_db, scope, offset=first["total"], limit=1)
    assert past_end["findings"] == []
    assert past_end["total"] == first["total"]
    empty = research.read(finance_db, {**scope, "q": "no committee by this name"})
    assert empty["findings"] == [] and empty["total"] == 0


def test_payer_and_vendor_groups_count_distinct_filed_registrations(finance_db, board):
    for number, registration in enumerate(["10001", "10001", "10002", None], start=391):
        finance_db.add(
            m.CampaignFinanceExpenditureRow(
                snapshot_id=board.expenditures_snapshot_id,
                row_number=number,
                committee_reg_num=registration,
                committee_name="Group count example " + str(registration),
                vendor_name="Group count example vendor",
            )
        )
    finance_db.flush()
    scope = {"topic": "vendors", "q": "Group count example"}
    by_payer = research.read(finance_db, scope | {"tab": "paying-committees"})
    assert sorted(
        (row["fields"]["records"], row["fields"]["paying_registrations"])
        for row in by_payer["findings"]
    ) == [(1, 0), (1, 1), (2, 1)]
    by_vendor = research.read(finance_db, scope | {"tab": "who-received-the-money"})
    assert by_vendor["findings"][0]["fields"]["paying_registrations"] == 2


def test_registrations_only_client_links_to_active_roster_without_spending_claim(
    finance_db,
):
    from urllib.parse import parse_qsl, urlsplit
    from alethical.tests.test_lobbying_api import _pair

    active, _, _ = _pair(finance_db)
    active.row_count += 1
    active.association_count += 1
    finance_db.add(
        m.LobbyistRow(
            snapshot_id=active.id,
            registration_number="100234",
            name="Filed, Test",
            formatted_name="Test Filed",
        )
    )
    finance_db.flush()
    finance_db.add(
        m.LobbyistAssociation(
            snapshot_id=active.id,
            registration_number="100234",
            position=1,
            entity_id=811234,
            principal_name="Example Registration Only",
        )
    )
    finance_db.flush()
    result = research.read(
        finance_db,
        {
            "topic": "lobbying",
            "tab": "clients-and-organizations",
            "q": "Example Registration Only",
        },
    )
    row = result["findings"][0]
    link = urlsplit(row["path"])
    assert link.path == "/research/lobbying"
    query = dict(parse_qsl(link.query))
    report = research.read(
        finance_db,
        {"topic": "lobbying", **{k: v for k, v in query.items() if k != "version"}},
        version=query["version"],
    )
    assert (
        report["total"] == 1 and report["findings"][0]["fields"]["client_id"] == 811234
    )
    assert report["findings"][0]["path"] == "/lobbying/lobbyists/100234"


def test_member_roll_call_filter_pins_vote_and_member_identity(finance_db):
    from sqlalchemy import select
    from datetime import UTC, datetime
    from alethical.tests.test_finance_legislative_reads import _bill, _event

    person = finance_db.scalar(
        select(m.Legislator)
        .join(m.Jurisdiction)
        .where(m.Jurisdiction.slug == "minnesota")
    )
    event = _event(
        finance_db,
        _bill(finance_db),
        person,
        datetime(2025, 2, 2, tzinfo=UTC),
        m.VoteValue.no,
    )
    scope = {
        "topic": "bills",
        "tab": "votes",
        "subject_kind": "legislator",
        "subject": person.slug,
        "q": event.motion_text,
    }
    page = research.read(finance_db, scope)
    r = page["findings"][0]
    assert (
        r["fields"]["legislator"] == person.full_name
        and r["fields"]["recorded_vote"] == "no"
    )
    assert r["path"] == "/votes/" + str(event.id)
    assert r["citations"][0]["source_url"] == event.official_url
    assert research.resolve_findings(
        finance_db, page["scope"], page["source_version"], [r["id"]]
    )["findings"] == [r]
    assert (
        research.read(finance_db, {**scope, "subject": "no-such-member"})["total"] == 0
    )


def test_votes_sort_newest_first_or_by_bill_number_as_a_number(finance_db):
    from datetime import UTC, datetime
    from sqlalchemy import select
    from alethical.tests.test_finance_legislative_reads import _bill, _event

    base = _bill(finance_db)
    member = finance_db.scalar(select(m.Legislator))
    marker = "Sort check " + str(uuid4())

    def bill(file_type, number):
        row = m.Bill(
            session_id=base.session_id,
            chamber_id=base.chamber_id,
            bill_key=f"94-2025-{file_type}{number}-{uuid4().hex[:6]}",
            file_type=file_type,
            file_number=number,
            title=f"{marker} {file_type} {number}",
        )
        finance_db.add(row)
        finance_db.flush()
        return row

    def vote(row, day):
        event = _event(finance_db, row, member, datetime(2025, 3, day, tzinfo=UTC))
        event.motion_text = f"{marker} {row.file_type}{row.file_number} day {day}"
        finance_db.commit()
        return event.motion_text

    senate, big, small = bill("SF", 5), bill("HF", 1014), bill("HF", 999)
    s5 = vote(senate, 9)
    h1014_old, h1014_new = vote(big, 2), vote(big, 7)
    h999 = vote(small, 4)
    same_day = vote(bill("HF", 12), 9)
    scope = {"topic": "bills", "tab": "votes", "q": marker}

    newest = research.read(finance_db, scope)
    assert newest["sort_options"] == [
        {"id": "", "label": "Newest first"},
        {"id": "num", "label": "Bill number"},
        {"id": "close", "label": "Closest vote first"},
    ]
    assert [r["fields"]["motion"] for r in newest["findings"]] == [
        same_day,
        s5,
        h1014_new,
        h999,
        h1014_old,
    ]
    by_number = research.read(finance_db, scope | {"sort": "num"})
    assert [r["fields"]["motion"] for r in by_number["findings"]] == [
        same_day,
        h999,
        h1014_new,
        h1014_old,
        s5,
    ]
    assert all(
        not key.startswith("_") for r in by_number["findings"] for key in r["fields"]
    )
    with pytest.raises(HTTPException):
        research.read(finance_db, scope | {"sort": "amount"})


def test_votes_closest_first_puts_ties_first_and_uncounted_roll_calls_last(
    finance_db,
):
    from datetime import UTC, datetime
    from sqlalchemy import select
    from alethical.tests.test_finance_legislative_reads import _bill, _event

    base = _bill(finance_db)
    member = finance_db.scalar(select(m.Legislator))
    marker = "Close check " + str(uuid4())

    def vote(day, yes, no):
        event = _event(finance_db, base, member, datetime(2025, 4, day, tzinfo=UTC))
        event.motion_text = f"{marker} {yes}-{no} day {day}"
        event.yes_count, event.no_count = yes, no
        finance_db.commit()
        return event.motion_text

    uncounted = vote(9, 0, 0)
    landslide = vote(8, 120, 10)
    tie_old, tie_new = vote(2, 67, 67), vote(6, 67, 67)
    one_apart = vote(7, 66, 67)
    page = research.read(
        finance_db, {"topic": "bills", "tab": "votes", "q": marker, "sort": "close"}
    )
    assert {"id": "close", "label": "Closest vote first"} in page["sort_options"]
    assert [r["fields"]["motion"] for r in page["findings"]] == [
        tie_new,
        tie_old,
        one_apart,
        landslide,
        uncounted,
    ]
    assert all(not key.startswith("_") for r in page["findings"] for key in r["fields"])
    with pytest.raises(HTTPException):
        research.read(finance_db, {"topic": "bills", "tab": "bills", "sort": "close"})


def test_research_bill_link_uses_the_key_the_bill_reader_accepts(
    finance_api, finance_db
):
    from alethical.tests.test_finance_legislative_reads import _bill

    bill = _bill(finance_db)
    page = research.read(
        finance_db, {"topic": "bills", "tab": "bills", "q": bill.bill_key}
    )
    item = page["findings"][0]
    for spelling in ("SF 1832", "sf1832", "sf 01832"):
        matches = research.read(
            finance_db, {"topic": "bills", "tab": "bills", "q": spelling}
        )
        assert any(row["path"] == item["path"] for row in matches["findings"])
    assert item["path"] == "/bills/" + bill.bill_key
    assert finance_api.get("/api/v1" + item["path"]).status_code == 200


def test_spending_without_registration_can_still_be_read_and_saved(finance_db):
    from alethical.tests.test_lobbying_api import _pair

    _, spending, _ = _pair(finance_db)
    for number, printed_id in enumerate((None, "as filed"), start=990900):
        finance_db.add(
            m.LobbyingExpenditureRow(
                snapshot_id=spending.id,
                row_number=number,
                entity_id=printed_id,
                principal="Example expenditure only",
                report_year=2021,
                total_spent=Decimal("100"),
            )
        )
    spending.row_count += 2
    finance_db.flush()
    response = research.read(
        finance_db,
        {
            "topic": "lobbying",
            "tab": "reported-spending",
            "q": "Example expenditure only",
        },
    )
    assert response["total"] == 2
    assert all(
        "path" not in item and item["citations"] for item in response["findings"]
    )
    assert (
        research.resolve_findings(
            finance_db, response["scope"], response["source_version"]
        )["findings"]
        == response["findings"]
    )


def test_legislation_overview_counts_session_records_without_multiplying_bills(
    finance_db,
):
    from datetime import UTC, datetime
    from sqlalchemy import select
    from alethical.tests.test_finance_legislative_reads import _bill, _event

    bill = _bill(finance_db)
    session = finance_db.get(m.LegislativeSession, bill.session_id)
    scope = {"topic": "bills", "tab": "overview", "q": session.name}
    before = research.read(finance_db, scope)
    row = before["findings"][0]["fields"]
    assert row["session_type"] == "regular"
    assert row["session_id"] == str(session.id)
    for chamber in ("house", "senate"):
        filtered = research.read(
            finance_db,
            {
                "topic": "bills",
                "tab": "bills",
                "session": row["session_id"],
                "chamber": chamber,
            },
        )
        assert filtered["total"] == row[f"{chamber}_bills"]
        assert filtered["session_name"] == session.name
    assert row["house_bills"] + row["senate_bills"] == row["bills"]
    assert row["committees_with_roster"] >= 0

    member = finance_db.scalar(select(m.Legislator))
    _event(finance_db, bill, member, datetime(2025, 3, 1, tzinfo=UTC))
    after = research.read(finance_db, scope)
    new = after["findings"][0]["fields"]
    assert new["recorded_roll_calls"] == row["recorded_roll_calls"] + 1
    assert new["bills"] == row["bills"]
    assert new["committees_with_roster"] == row["committees_with_roster"]
    assert before["source_version"] != after["source_version"]


def test_individual_donor_page_counts_recipients_only_after_paging(finance_db, board):
    from sqlalchemy import event
    from alethical.tests.test_identity_confirmations import gift

    for number, name, reg, year, amount in [
        (71, None, "1", 2026, "120"),
        (72, None, "1", 2026, "10"),
        (73, None, None, 2026, "10"),
        (74, "Not given", "2", 2026, "120"),
        (75, "Not given", "3", 2026, "20"),
        (76, "Not given", "4", 2025, "1"),
        (77, "Incomplete", None, 2026, None),
    ]:
        finance_db.add(
            gift(
                board.contributions_snapshot_id,
                number,
                contributor=name,
                contrib_type="Individual",
                recipient_reg_num=reg,
                year=year,
                amount=Decimal(amount) if amount else None,
            )
        )
    finance_db.flush()
    scope = {"topic": "donors", "tab": "individuals", "year": 2026}
    whole = research.read(finance_db, scope, freeze=True)
    captured = []

    def capture(_conn, _cursor, sql, *_):
        if "recipient_registrations" in sql:
            captured.append((sql.lower(), _))

    bind = finance_db.get_bind()
    event.listen(bind, "before_cursor_execute", capture)
    try:
        page = research.read(finance_db, scope, limit=2, offset=1)
    finally:
        event.remove(bind, "before_cursor_execute", capture)
    assert page["total"] == whole["total"]
    assert page["findings"] == whole["findings"][1:3]
    assert len(captured) == 1
    recipient_sql, parameters = captured[0]
    assert "count(distinct" in recipient_sql and "where" in recipient_sql
    # The distinct recipient scan is limited to the donor groups on this page.
    assert " in (" in recipient_sql or "is null" in recipient_sql
    visible = [row["title"] for row in page["findings"] if row.get("path")]
    assert all(name in str(parameters) for name in visible)
    version = whole["source_version"]
    for sort in ["", "name"]:
        current = scope | {"sort": sort}
        all_records = research.read(finance_db, current, freeze=True)["findings"]
        assert research.read(finance_db, current, limit=100)["findings"] == all_records
        twins = [item for item in all_records if item["title"] == "Not given"]
        assert len({item["id"] for item in twins}) == 2
        assert sorted(item["fields"]["recipient_registrations"] for item in twins) == [
            1,
            2,
        ]
        assert sorted(
            item["fields"]["rows_without_registration"] for item in twins
        ) == [0, 1]
        assert (
            research.resolve_findings(finance_db, current, version, [twins[0]["id"]])[
                "findings"
            ]
            == twins[:1]
        )
        streamed = [
            item
            for batch in research.iter_snapshot_pages(
                finance_db, current, version, page_size=2
            )
            for item in batch
        ]
        assert streamed == all_records


def test_by_author_keeps_the_bill_and_only_confirmed_campaign_accounts(finance_db):
    from alethical.tests.test_finance_people import service_member
    from alethical.tests.test_finance_legislative_reads import _bill
    from alethical.tests.test_legislator_campaign_committee_link import a_link

    member = service_member(finance_db, "finance-author-confirmed-link")
    member.full_name = "Dulce Lawmaker"
    bill = _bill(finance_db)
    finance_db.add_all(
        [
            m.Sponsorship(
                bill_id=bill.id,
                legislator_id=member.id,
                role=m.SponsorshipRole.chief_author,
            ),
            a_link(member, "98551"),
            a_link(member, "98552", m.CommitteeLinkReviewDecision.rejected),
        ]
    )
    finance_db.commit()
    data = research.read(
        finance_db, {"topic": "bills", "tab": "authors", "q": member.full_name}
    )
    for tab in ("authors", "bills"):

        def search(query):
            return research.read(
                finance_db, {"topic": "bills", "tab": tab, "q": query}
            )["findings"]

        assert search("Lawmaker, Dulce") == search(member.full_name) != []
    result = next(
        row
        for row in data["findings"]
        if row.get("author_path") == "/legislators/" + member.slug
    )
    assert result["path"] == "/bills/" + bill.bill_key
    assert [account["path"] for account in result["campaign_accounts"]] == [
        "/money/committees/98551"
    ]

    menu = research.documented_bill_authors(finance_db)
    assert {"id": member.slug, "name": member.full_name} in menu
    by_author = research.read(
        finance_db,
        {
            "topic": "bills",
            "tab": "authors",
            "subject_kind": "legislator",
            "subject": member.slug,
        },
    )
    assert {r["author_path"] for r in by_author["findings"]} == {
        "/legislators/" + member.slug
    }
    by_name = research.read(
        finance_db, {"topic": "bills", "tab": "bills", "q": member.full_name}
    )
    assert any(r["path"] == "/bills/" + bill.bill_key for r in by_name["findings"])
    assert not research.read(
        finance_db,
        {
            "topic": "bills",
            "tab": "authors",
            "subject_kind": "legislator",
            "subject": "missing-author",
        },
    )["findings"]


def test_exact_donor_chart_covers_every_filtered_gift_and_keeps_recipient_identity(
    finance_db, board, finance_api
):
    from alethical.tests.test_identity_confirmations import gift

    filed = "Donor, Exactly As Filed"
    scope = {
        "topic": "donors",
        "tab": "giving-history",
        "subject_kind": "individuals",
        "subject": filed,
    }
    for index, (name, reg, amount, year, typ, spelling) in enumerate(
        [
            ("North Club", "123", "10.12", 2026, "Contribution", filed),
            ("North Club, former name", "123", "5.25", 2026, "Contribution", filed),
            ("North Club", "456", None, 2026, "Contribution", filed),
            ("North Club", None, "1.01", 2026, "Contribution", filed),
            ("North Club", None, None, 2026, "Contribution", filed),
            (None, None, "3", 2026, "Contribution", filed),
            ("Recipient not reported", None, "4", 2026, "Contribution", filed),
            ("Other", "999", "9", 2019, "Contribution", filed),
            ("North Club", "123", "40", 2026, "Miscellaneous", filed),
            ("North Club", "123", "75", 2025, "Loan Payable", filed),
            ("North Club", "123", "99", 2026, "Contribution", filed + " Jr"),
        ],
        start=1001,
    ):
        finance_db.add(
            gift(
                board.contributions_snapshot_id,
                index,
                contributor=spelling,
                contrib_type="Lobbyist" if index == 1002 else "Individual",
                recipient=name,
                recipient_reg_num=reg,
                amount=Decimal(amount) if amount else None,
                year=year,
                receipt_type=typ,
            )
        )
    finance_db.flush()
    selected = {**scope, "year": 2026, "gifts_only": True}
    full = research.read(finance_db, selected, limit=1)
    groups = {g["key"]: g for g in full["recipients"]}
    ranked = research.read(
        finance_db, {"topic": "donors", "tab": "individuals", "q": filed}
    )["findings"]
    assert "gifts_only=true" in next(
        row["path"] for row in ranked if row["title"] == filed
    )
    ranked_gifts = research.read(
        finance_db,
        {
            "topic": "donors",
            "tab": "individuals",
            "q": filed,
            "year": 2026,
            "gifts_only": True,
        },
    )
    printed = next(row for row in ranked_gifts["findings"] if row["title"] == filed)
    assert printed["fields"]["records"] == 7
    assert full["total"] == 7 and len(full["findings"]) == 1
    assert sum(g["count"] for g in groups.values()) == 7
    assert groups["reg:123"] == {
        "key": "reg:123",
        "registration": "123",
        "name": "North Club",
        "amount": "15.3700",
        "count": 2,
        "missing": 0,
    }
    assert groups["reg:456"]["amount"] is None and groups["reg:456"]["missing"] == 1
    assert (
        groups["name:North Club"]["amount"] == "1.0100"
        and groups["name:North Club"]["missing"] == 1
    )
    assert groups["missing:"]["name"] == "Recipient not reported"
    assert groups["name:Recipient not reported"]["amount"] == "4.0000"
    assert full["giving_years"] == [2026, 2019]
    # The signed-in API accepts the same key used by the chart and saved reports.
    response = finance_api.get(
        "/api/v1/finance/research/donors",
        params={
            **{k: v for k, v in selected.items() if k != "topic"},
            "recipient": "reg:123",
            "limit": 1,
        },
    )
    assert response.status_code == 200
    served = response.json()["data"]
    assert (
        served["total"] == 2
        and len(served["findings"]) == 1
        and served["recipients"] == full["recipients"]
    )
    streamed = [
        r
        for batch in research.iter_snapshot_pages(
            finance_db,
            selected | {"recipient": "reg:123"},
            full["source_version"],
            page_size=1,
        )
        for r in batch
    ]
    assert len(streamed) == 2 and all(
        r["fields"]["registration"] == "123" for r in streamed
    )

    assert (
        research.read(finance_db, selected, offset=5, limit=1)["recipients"]
        == full["recipients"]
    )
    for key, group in groups.items():
        filtered = {**selected, "recipient": key}
        narrowed = research.read(finance_db, filtered)
        assert narrowed["total"] == group["count"]
        assert narrowed["recipients"] == full["recipients"]
        assert narrowed["giving_years"] == [2026, 2019]
        saved = research.resolve_findings(finance_db, filtered, full["source_version"])
        assert len(saved["findings"]) == group["count"] and "recipients" not in saved
    assert (
        research.read(finance_db, scope)["total"] == 10
    )  # existing saved scopes retain all submitted receipts
    looked_up = research.read(finance_db, {**selected, "q": "former"})
    assert (
        looked_up["total"] == 1
        and looked_up["recipients"][0]["name"] == "North Club, former name"
    )
    assert looked_up["giving_years"] == [2026, 2019]
    assert (
        research.read(finance_db, {**selected, "recipient": "reg:missing"})["total"]
        == 0
    )
    assert (
        research.read(finance_db, {**selected, "q": "not in these filings"})[
            "recipients"
        ]
        == []
    )
    non_donor = research.read(finance_db, {"topic": "donors", "tab": "giving-history"})
    assert "recipients" not in non_donor and "giving_years" not in non_donor
    for invalid in ["name:", "missing:label", "invalid"]:
        with pytest.raises(HTTPException) as e:
            research.read(finance_db, scope | {"recipient": invalid})
        assert e.value.status_code == 422
    with pytest.raises(HTTPException):
        research.read(
            finance_db,
            {
                "topic": "campaign-finance",
                "tab": "contributions",
                "recipient": "reg:123",
            },
        )


def test_donor_overview_refund_is_an_outgoing_payment_and_matches_its_drilldown(
    finance_db, board
):
    from alethical.tests.test_identity_confirmations import gift
    from sqlalchemy import func, select

    gave = board.contributions_snapshot_id
    finance_db.add_all(
        [
            gift(gave, 80, contrib_type="Individual", amount=Decimal("7.50")),
            gift(gave, 81, contrib_type="Individual", amount=None),
            gift(gave, 82, contrib_type="Lobbyist", amount=Decimal("2.50")),
            gift(
                gave,
                83,
                contrib_type="Individual",
                receipt_type="Contribution Refund",
                amount=Decimal("100"),
            ),
        ]
    )
    for n, purpose, reg in [
        (90, "Refund of contribution", None),
        (91, "Refund: postage", None),
        (92, "Refund of contribution", "12345"),
    ]:
        finance_db.add(
            m.CampaignFinanceExpenditureRow(
                snapshot_id=board.expenditures_snapshot_id,
                row_number=n,
                year=2026,
                type="General Expenditure",
                purpose=purpose,
                affected_committee_reg_num=reg,
                vendor_name="Person as filed",
                committee_name="Test account",
                amount=Decimal("5.40"),
            )
        )
    finance_db.flush()
    for ident, model in [
        (gave, m.CampaignFinanceContributionRow),
        (board.expenditures_snapshot_id, m.CampaignFinanceExpenditureRow),
    ]:
        finance_db.get(m.CampaignFinanceSnapshot, ident).row_count = finance_db.scalar(
            select(func.count()).select_from(model).where(model.snapshot_id == ident)
        )
    finance_db.flush()
    scope = {"topic": "donors", "year": 2026}
    result = research.read(finance_db, scope | {"tab": "overview"})
    cards = {r["key"]: r for r in result["donor_categories"]}
    assert Decimal(cards["individual"]["amount"]) == Decimal("7.50")
    assert cards["individual"]["records"] == 2 and cards["individual"]["missing"] == 1
    assert Decimal(cards["lobbyist"]["amount"]) == Decimal("2.50")
    assert Decimal(cards["refund"]["amount"]) == Decimal("5.40")
    detail = research.read(
        finance_db,
        scope
        | {
            "tab": "giving-history",
            "subject_kind": "donor_category",
            "subject": "refund",
        },
    )
    assert cards["refund"]["records"] == detail["total"] == 1
    unbounded = research.read(
        finance_db,
        {
            "topic": "donors",
            "tab": "giving-history",
            "subject_kind": "donor_category",
            "subject": "refund",
        },
    )
    assert unbounded["total"] == 1
    for query, keys in [("Person as filed", {"refund"}), ("Test account", set())]:
        filtered = research.read(finance_db, scope | {"tab": "overview", "q": query})
        assert {card["key"] for card in filtered["donor_categories"]} == keys
        drill = research.read(
            finance_db,
            scope
            | {
                "tab": "giving-history",
                "subject_kind": "donor_category",
                "subject": "refund",
                "q": query,
            },
        )
        assert drill["total"] == len(keys)
    assert detail["findings"][0]["fields"]["payer"] == "Test account"
    assert (
        detail["findings"][0]["citations"][0]["source_url"]
        != research.read(
            finance_db,
            scope
            | {
                "tab": "giving-history",
                "subject_kind": "donor_category",
                "subject": "individual",
            },
        )["findings"][0]["citations"][0]["source_url"]
    )


def test_legislation_overview_totals_match_the_tabs_and_name_their_sources(finance_db):
    overview = research.read(finance_db, {"topic": "bills", "tab": "overview"})
    rows = [f["fields"] for f in overview["findings"]]
    assert not overview["has_more"]
    # Summed over every held session, each figure counts the records its tab lists.
    bills = research.read(finance_db, {"topic": "bills", "tab": "bills"})
    votes = research.read(finance_db, {"topic": "bills", "tab": "votes"})
    assert sum(r["bills"] for r in rows) == bills["total"]
    assert sum(r["recorded_roll_calls"] for r in rows) == votes["total"]
    labels = [u["label"] for u in overview["updates"]]
    assert labels[:2] == ["Bills", "Committee rosters"]
    assert all(u["verb"] in {"updated", "copied"} for u in overview["updates"])


def test_bills_tab_names_the_referral_and_sorts_by_number_or_latest_action(finance_db):
    from datetime import UTC, datetime

    from alethical.tests.test_finance_legislative_reads import _bill

    base = _bill(finance_db)
    marker = "Status check " + str(uuid4())

    def bill(file_type, number, status, day, committee=None):
        row = m.Bill(
            session_id=base.session_id,
            chamber_id=base.chamber_id,
            bill_key=f"94-2025-{file_type}{number}-{uuid4().hex[:6]}",
            file_type=file_type,
            file_number=number,
            title=f"{marker} {file_type} {number}",
            current_status=status,
            latest_action_at=datetime(2025, 3, day, tzinfo=UTC),
        )
        finance_db.add(row)
        finance_db.flush()
        finance_db.add(
            m.BillAction(
                bill_id=row.id,
                action_number=1,
                action_text=status,
                committee_name=committee,
                action_at=datetime(2025, 3, day, tzinfo=UTC),
            )
        )
        return row

    bill("HF", 1014, "Referred to", 2, "Education Finance")
    bill("HF", 999, "Third reading Passed", 9)
    bill("SF", 5, "Referred to", 5)
    # 2 same-day referrals naming different committees: neither is chosen.
    split = bill("SF", 7, "Referred to", 1, "Taxes")
    finance_db.add(
        m.BillAction(
            bill_id=split.id,
            action_number=2,
            action_text="Referred to",
            committee_name="Finance",
            action_at=datetime(2025, 3, 1, tzinfo=UTC),
        )
    )
    finance_db.commit()
    scope = {"topic": "bills", "tab": "bills", "q": marker}

    latest = research.read(finance_db, scope)
    assert latest["sort_options"] == [
        {"id": "", "label": "Latest action first"},
        {"id": "num", "label": "Bill number"},
    ]
    statuses = [r["fields"]["status"] for r in latest["findings"]]
    # The referral names its committee; a missing name is never invented.
    assert statuses == [
        "Third reading Passed",
        "Referred to",
        "Referred to Education Finance",
        "Referred to",
    ]
    by_number = research.read(finance_db, scope | {"sort": "num"})
    assert [r["fields"]["status"] for r in by_number["findings"]] == [
        "Third reading Passed",
        "Referred to Education Finance",
        "Referred to",
        "Referred to",
    ]
    assert [u["label"] for u in latest["updates"]] == ["Bills"]
    committees = research.read(finance_db, {"topic": "bills", "tab": "committees"})
    assert [o["id"] for o in committees["sort_options"]] == ["", "referred"]
