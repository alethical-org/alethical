"""Finance finds likely spellings while keeping records, filters and sort intact."""

# ruff: noqa: F811
from datetime import date, timedelta
from decimal import Decimal


from alethical.db import models as m
from alethical.db.session import get_db
from alethical.tests.finance_fixtures import finance_api, finance_db  # noqa: F401
from alethical.tests.test_identity_confirmations import board, gift  # noqa: F401
from alethical.tests.test_campaign_finance_lists_and_search import _register, _filer
from alethical.tests.test_lobbying_api import _pair
from alethical.tests.test_finance_people import service_member


def get(api, path, **params):
    api.app.dependency_overrides[get_db]().connection()
    response = api.get("/api/v1/" + path, params=params)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def names(data, kind):
    return next(group["results"] for group in data["groups"] if group["kind"] == kind)


def test_home_and_search_include_typo_names_once_direct_first_and_public_stays_exact(
    finance_api, finance_db, board
):
    for i, name in enumerate(
        [
            "Dantchick, Arthur",
            "Dantchik, Arthur Mr",
            "Danchik, Arthur",
            "Arndt, Arthur",
        ],
        100,
    ):
        finance_db.add(gift(board.contributions_snapshot_id, i, contributor=name))
    finance_db.commit()
    found = get(finance_api, "finance/name-search", q="danchik", limit=10)
    rows = names(found, "gave")
    assert [r["name"] for r in rows] == [
        "Danchik, Arthur",
        "Dantchick, Arthur",
        "Dantchik, Arthur Mr",
    ]
    assert [r["payment_count"] for r in rows] == [1, 1, 1]
    suggested = get(
        finance_api, "finance/suggestions", q="danchik", request_id="spell", limit=10
    )
    assert names(suggested["money"], "gave") == [
        {key: row[key] for key in ("kind", "name", "role")} for row in rows
    ]
    old = get(finance_api, "campaign-finance/search", q="danchik", limit=10)
    assert [r["name"] for r in names(old, "gave")] == ["Danchik, Arthur"]
    assert all(r["role"] == "contributor" for r in rows)


def test_official_committee_matches_keep_ids_tab_and_chosen_sort(
    finance_api, finance_db
):
    register = _register(finance_db, filer_count=3)
    _filer(finance_db, register, "32110", name="Health Association")
    _filer(finance_db, register, "32109", name="Wealth Partners")
    _filer(
        finance_db,
        register,
        "32108",
        name="Health Party",
        kind=m.CampaignFinanceFilerKind.party_unit,
    )
    result = get(
        finance_api,
        "finance/committees",
        q="health",
        kind="candidate_committee",
        sort="registration",
        limit=1,
    )
    assert result["page"]["total"] == 2
    assert [(r["name"], r["registration_number"]) for r in result["committees"]] == [
        ("Wealth Partners", "32109")
    ]
    next_page = get(
        finance_api,
        "finance/committees",
        q="health",
        kind="candidate_committee",
        sort="registration",
        limit=1,
        offset=1,
    )
    assert [r["name"] for r in next_page["committees"]] == ["Health Association"]
    alphabetical = get(
        finance_api,
        "finance/committees",
        q="health",
        kind="candidate_committee",
        sort="name",
    )
    assert [r["name"] for r in alphabetical["committees"]] == [
        "Health Association",
        "Wealth Partners",
    ]
    public = get(
        finance_api,
        "campaign-finance/committees",
        q="health",
        kind="candidate_committee",
    )
    assert public["page"]["total"] == 1


def test_directory_reads_previous_name_for_same_registration_and_scopes_type(
    finance_api, finance_db, board
):
    old = _register(finance_db, filer_count=2)
    old.fetch_started_at -= timedelta(days=30)
    old.fetch_completed_at -= timedelta(days=30)
    _filer(
        finance_db,
        old,
        "11100",
        name="Former Builders",
        kind=m.CampaignFinanceFilerKind.political_committee_or_fund,
    )
    _filer(
        finance_db,
        old,
        "11101",
        name="Unrelated Party",
        kind=m.CampaignFinanceFilerKind.party_unit,
    )
    current = _register(finance_db, filer_count=2)
    for number, name, code in [
        ("11100", "Building Works", "PF"),
        ("11101", "City Works", "BC"),
    ]:
        _filer(
            finance_db,
            current,
            number,
            name=name,
            kind=m.CampaignFinanceFilerKind.political_committee_or_fund,
        )
        finance_db.add(
            m.CampaignFinanceExpenditureRow(
                snapshot_id=board.expenditures_snapshot_id,
                row_number=int(number),
                committee_reg_num=number,
                entity_sub_type=code,
                vendor_name="Printer",
                amount=Decimal("25"),
                transaction_date=date(2026, 2, 1),
                year=2026,
            )
        )
    finance_db.commit()
    scope = {
        "kind": "political_committee_or_fund",
        "earlier_names": True,
        "filed_type": "PF",
        "limit": 1,
    }
    result = get(finance_api, "finance/committees", q="Former Builders", **scope)
    assert result["page"]["total"] == 1
    row = result["committees"][0]
    assert (row["registration_number"], row["name"], row["matched_earlier_name"]) == (
        "11100",
        "Building Works",
        "Former Builders",
    )
    assert (
        get(
            finance_api,
            "finance/committees",
            q="Former Builders",
            **{**scope, "filed_type": "BC"},
        )["page"]["total"]
        == 0
    )
    assert (
        get(finance_api, "finance/committees", q="Works", **scope)["page"]["total"] == 1
    )


def test_earlier_name_is_the_latest_different_match_for_this_registration(
    finance_api, finance_db
):
    for days_ago, name in (
        (90, "Builders First"),
        (50, "Builders Second"),
        (30, "Builders Current"),
        (0, "Builders Current"),
    ):
        snapshot = _register(finance_db, filer_count=2)
        snapshot.fetch_started_at -= timedelta(days=days_ago)
        snapshot.fetch_completed_at -= timedelta(days=days_ago)
        _filer(finance_db, snapshot, "19001", name=name)
        _filer(finance_db, snapshot, "19002", name="Builders Current")
    scope = {"q": "Builders", "earlier_names": True, "sort": "registration", "limit": 1}

    page = get(finance_api, "finance/committees", **scope)
    assert page["page"]["total"] == 2
    assert page["committees"][0]["matched_earlier_name"] == "Builders Second"
    second = get(finance_api, "finance/committees", **scope, offset=1)
    assert second["committees"][0]["matched_earlier_name"] is None
    past_last = get(finance_api, "finance/committees", **scope, offset=2)
    assert past_last["page"]["total"] == 2
    assert past_last["committees"] == []


def test_payee_sort_is_over_every_match_with_held_amounts(
    finance_api, finance_db, board
):
    for i, name, amount in [
        (100, "Health Association", "412"),
        (101, "Wealth Partners", "520"),
    ]:
        finance_db.add(
            m.CampaignFinanceExpenditureRow(
                snapshot_id=board.expenditures_snapshot_id,
                row_number=i,
                vendor_name=name,
                committee_reg_num="18135",
                amount=Decimal(amount),
                transaction_date=date(2026, 2, 1),
                year=2026,
            )
        )
    finance_db.commit()
    rows = get(finance_api, "finance/payees", q="health", year=2026, sort="amount")[
        "rows"
    ]
    assert [(r["name"], r["amount"]) for r in rows] == [
        ("Wealth Partners", "520.0000"),
        ("Health Association", "412.0000"),
    ]
    rows = get(finance_api, "finance/payees", q="health", year=2026, sort="name")[
        "rows"
    ]
    assert [r["name"] for r in rows] == ["Health Association", "Wealth Partners"]
    assert get(finance_api, "finance/payees", q="health", year=2025)["total"] == 0


def test_people_typo_returns_existing_member_id(finance_api, finance_db):
    person = service_member(finance_db, "sample-spelling-member")
    person.full_name = "Arthur Dantchick"
    finance_db.commit()
    data = get(finance_api, "finance/people", q="arthur danchik", type="legislators")
    assert [(r["id"], r["name"]) for r in data["rows"]] == [
        (str(person.id), "Arthur Dantchick")
    ]


def test_lobbying_name_order_typo_and_filter_preserve_registration(
    finance_api, finance_db
):
    active, _, _ = _pair(finance_db)
    active.row_count += 1
    finance_db.add(
        m.LobbyistRow(
            snapshot_id=active.id,
            registration_number="90121",
            name="Dantchick, Arthur",
            formatted_name="Arthur Dantchick",
        )
    )
    finance_db.commit()
    data = get(
        finance_api, "finance/lobbying/lobbyists", q="arthur danchik", sort="name"
    )
    assert [(r["registration_number"], r["name"]) for r in data["lobbyists"]] == [
        ("90121", "Dantchick, Arthur")
    ]
    public = get(finance_api, "lobbying/lobbyists", q="arthur danchik", sort="name")
    assert public["total"] == 0


def test_finance_discovery_routes_require_access(finance_api):
    finance_api.headers.pop("Authorization")
    for path in [
        "name-search?q=danchik",
        "committees?q=danchik",
        "lobbying/lobbyists?q=danchik",
        "lobbying/principals?q=health",
    ]:
        assert finance_api.get("/api/v1/finance/" + path).status_code == 401


def test_home_summary_keeps_all_three_file_groups_counts_and_public_default(
    finance_api, finance_db, board
):
    from sqlalchemy import event
    from alethical.tests.test_finance_similar_names import build_summaries, sync_counts

    sync_counts(finance_db, board)
    before = get(finance_api, "finance/name-search", q="exmaple", limit=10)
    build_summaries(finance_db, board)
    statements = []
    connection = finance_db.connection()

    def capture(_conn, _cursor, statement, _parameters, _context, _many):
        statements.append(statement)

    event.listen(connection, "before_cursor_execute", capture)
    try:
        after = get(finance_api, "finance/name-search", q="exmaple", limit=10)
    finally:
        event.remove(connection, "before_cursor_execute", capture)
    before.pop("current_claim_validated_at")
    after.pop("current_claim_validated_at")
    assert before == after
    assert all(
        names(after, kind) for kind in ["gave", "got_paid", "got_paid_independent"]
    )
    grouped_queries = [s for s in statements if "WITH names AS" in s]
    assert len(grouped_queries) == 3
    assert all("FROM cf_identity_name_summary" in s for s in grouped_queries)
    assert not any("FROM cf_contribution_row" in s for s in grouped_queries)
    public = get(finance_api, "campaign-finance/search", q="exmaple", limit=10)
    assert all(
        not names(public, kind) for kind in ["gave", "got_paid", "got_paid_independent"]
    )


def test_home_summary_preserves_direct_first_and_capped_count(
    finance_api, finance_db, board, monkeypatch
):
    from alethical.api.services import campaign_finance_search as search
    from alethical.tests.test_finance_similar_names import build_summaries, sync_counts

    for number, name in enumerate(["Exmaple, Aaron", "Example, Zora"], 100):
        finance_db.add(gift(board.contributions_snapshot_id, number, contributor=name))
    finance_db.commit()
    sync_counts(finance_db, board)
    monkeypatch.setattr(search, "COUNTED_UP_TO", 2)
    before = get(finance_api, "finance/name-search", q="example", limit=1)
    build_summaries(finance_db, board)
    after = get(finance_api, "finance/name-search", q="example", limit=1)
    before.pop("current_claim_validated_at")
    after.pop("current_claim_validated_at")
    assert before == after
    group = next(group for group in after["groups"] if group["kind"] == "gave")
    assert group["total"] is None and group["at_least"] == 2 and group["has_more"]
    assert group["results"][0]["name"] == "Example, Jordan A"
    assert group["results"][0]["payment_count"] == 3


def test_home_summary_refuses_only_the_partially_removed_source(
    finance_api, finance_db, board
):
    from sqlalchemy import text
    from alethical.tests.test_finance_similar_names import build_summaries, sync_counts

    sync_counts(finance_db, board)
    build_summaries(finance_db, board)
    finance_db.execute(text("DELETE FROM cf_contribution_row WHERE row_number=31"))
    finance_db.commit()
    after = get(finance_api, "finance/name-search", q="exmaple", limit=10)
    groups = {group["kind"]: group for group in after["groups"]}
    assert groups["gave"]["state"] == "unavailable"
    assert groups["gave"]["results"] == []
    assert groups["gave"]["total"] is None
    assert groups["got_paid"]["results"]
    assert groups["got_paid_independent"]["results"]


def test_committee_search_skips_unrequested_sources_but_keeps_the_exact_full_group(
    finance_api, finance_db, board, monkeypatch
):
    from alethical.api.services import campaign_finance_search as search

    register = _register(finance_db, filer_count=3)
    for i, name in enumerate(
        ("Repinski Committee", "Repinski Committee", "Repenski Committee")
    ):
        _filer(finance_db, register, str(91001 + i), name=name)
    results = []
    for q, limit in (
        ("Repinski", 50),
        ("Repinski", 1),
        ("No such name", 50),
        ("Re", 50),
    ):
        all_records = get(finance_api, "finance/name-search", q=q, limit=limit)
        group = next(g for g in all_records["groups"] if g["kind"] == "committees")
        results.append((q, limit, all_records, group))
    assert results[0][3]["total"] == 3
    assert results[1][3]["has_more"]
    assert results[2][3]["total"] == 0
    assert results[3][3]["reason"] == "query_too_short"

    def unrequested(*args, **kwargs):
        raise AssertionError("A committee lookup started another search group")

    monkeypatch.setattr(search, "_people_group", unrequested)
    monkeypatch.setattr(search, "_name_group", unrequested)
    monkeypatch.setattr(search.lobbying, "published_pair", unrequested)
    for q, limit, all_records, group in results:
        scoped = get(
            finance_api, "finance/name-search", q=q, limit=limit, group="committees"
        )
        assert scoped["groups"] == [group]
        for field in (
            "q",
            "state",
            "matched_on",
            "as_of",
            "snapshot_id",
            "release_id",
            "fetched_at",
        ):
            assert scoped[field] == all_records[field]


def test_committee_search_preserves_a_register_whose_rows_are_unavailable(
    finance_api, finance_db
):
    _register(finance_db, filer_count=1)
    full = get(finance_api, "finance/name-search", q="Repinski", limit=50)
    group = next(g for g in full["groups"] if g["kind"] == "committees")
    scoped = get(
        finance_api, "finance/name-search", q="Repinski", limit=50, group="committees"
    )
    assert scoped["groups"] == [group]
    assert group["state"] == "unavailable"
    assert group["total"] is None
    assert group["reason"] == "rows_replaced"


def test_record_lookup_keeps_proven_officer_roles_together(finance_api, finance_db):
    result = get(finance_api, "finance/record-lookup", q="Datwyler")
    confirmed = result["confirmed"]
    assert len(confirmed) == 1
    assert confirmed[0]["name"] == "Thomas Datwyler"
    assert {r["detail"].split(" · ")[0] for r in confirmed[0]["roles"]} == {
        "Rescue Minnesota",
        "Doug Wardlow for Attorney General",
    }
    assert all(
        r["source"].endswith("1628_Conciliation_Agreement.pdf")
        for r in confirmed[0]["roles"]
    )
    assert len(result["printed"]) == 3


def test_record_lookup_opens_exact_party_registration(finance_api, finance_db):
    snapshot = _register(finance_db, filer_count=1)
    _filer(
        finance_db,
        snapshot,
        "32108",
        name="District Party",
        kind=m.CampaignFinanceFilerKind.party_unit,
    )
    result = get(finance_api, "finance/record-lookup", q="#32108")
    (row,) = result["confirmed"]
    assert (row["registration"], row["type"], row["path"]) == (
        "32108",
        "Party unit",
        "/money/committees/32108",
    )


def test_record_lookup_reaches_registration_only_clients_and_outside_payees(finance_db):
    from urllib.parse import parse_qs, urlsplit
    from alethical.api.services.finance_record_lookup import lookup

    groups = [
        {
            "results": [
                {
                    "kind": "principal",
                    "entity_id": 314,
                    "name": "Union",
                    "linkable": False,
                },
                {
                    "kind": "payment_name",
                    "role": "independent_vendor",
                    "name": "Union print",
                },
            ],
            "state": "reported",
            "has_more": False,
        }
    ]
    found = lookup(finance_db, "Union", {"groups": groups}, 10)
    client = urlsplit(found["confirmed"][0]["path"])
    assert client.path == "/research/lobbying"
    assert parse_qs(client.query) == {
        "tab": ["registrations"],
        "subject_kind": ["client"],
        "subject": ["314"],
    }
    outside = urlsplit(found["printed"][0]["path"])
    assert outside.path == "/money/names" and parse_qs(outside.query) == {
        "q": ["Union print"],
        "role": ["payee"],
    }
