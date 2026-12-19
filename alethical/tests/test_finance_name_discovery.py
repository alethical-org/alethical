"""Alethical.AI finds likely spellings while keeping records, filters and sort intact."""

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
        "lobbying/activity?firms=true",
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


def test_record_lookup_matches_full_counted_search_when_a_page_fills(
    finance_api, finance_db, board
):
    from alethical.api.routers.finance_name_discovery import search_data
    from alethical.api.services.finance_record_lookup import lookup
    from alethical.tests.test_finance_similar_names import build_summaries, sync_counts

    for row, contributor in enumerate(
        ["Chamber, Alpha", "Chamber, Beta", "Chamber, Zeta", "Chabmer, Aaron"], 100
    ):
        finance_db.add(
            gift(board.contributions_snapshot_id, row, contributor=contributor)
        )
    finance_db.commit()
    sync_counts(finance_db, board)
    for built in (False, True):
        if built:
            build_summaries(finance_db, board)
        # Direct matches fill a page, exactly fill it, or leave room for a typo.
        for limit in (2, 3, 4, 5):
            finance_db.connection()
            full = search_data(finance_db, "Chamber", limit)
            expected = lookup(finance_db, "Chamber", full, limit)
            actual = get(finance_api, "finance/record-lookup", q="Chamber", limit=limit)
            assert actual == expected
            names = [
                row["name"]
                for row in actual["printed"]
                if row["roles"][0]["role"] == "Donor name"
            ]
            assert (
                names
                == [
                    "Chamber, Alpha",
                    "Chamber, Beta",
                    "Chamber, Zeta",
                    "Chabmer, Aaron",
                ][:limit]
            )


def test_record_lookup_keeps_full_search_lobbying_links_years_order_and_more(
    finance_db,
):
    from sqlalchemy import event
    from alethical.api.routers.finance_name_discovery import search_data

    def principal(query, limit, *, page_only):
        conn = finance_db.connection()
        statements = []

        def count_spending_reads(conn, cursor, sql, params, context, executemany):
            if "lobbying_expenditure_row" in sql:
                statements.append(sql)

        event.listen(conn, "before_cursor_execute", count_spending_reads)
        try:
            result = search_data(finance_db, query, limit, page_only=page_only)
        finally:
            event.remove(conn, "before_cursor_execute", count_spending_reads)
        if page_only and result["lobbying_release_id"]:
            # Verify the published release is still held, then fetch matching names.
            assert len(statements) == 2
        group = next(
            group for group in result["groups"] if group["kind"] == "principals"
        )
        return group, result["lobbying_release_id"], result["lobbying_copied_at"]

    assert principal("Amer", 1, page_only=False) == principal("Amer", 1, page_only=True)
    _pair(finance_db)
    # Includes a name from a spending record and a registration-only principal.
    for query, limit in (
        ("Amer", 1),
        ("Amer", 10),
        ("Americna", 3),
        ("Hunter Valley", 1),
        ("no such match", 5),
    ):
        expected = principal(query, limit, page_only=False)
        actual = principal(query, limit, page_only=True)
        assert actual == expected
        group, release_id, copied_at = actual
        assert release_id and copied_at
        if query == "Amer" and limit == 1:
            assert group["has_more"] and group["results"][0]["linkable"]
        if query == "Hunter Valley":
            assert not group["results"][0]["linkable"]


def test_slow_record_lookup_logs_only_stage_durations(monkeypatch, caplog):
    import logging
    from alethical.api.routers import finance_name_discovery as routes
    from alethical.api.services import finance_record_lookup

    monkeypatch.setattr(routes, "search_data", lambda *args, **kwargs: {})
    monkeypatch.setattr(
        finance_record_lookup, "lookup", lambda *args: {"private": "result"}
    )
    clock = iter([0, 1, 2.999, 10, 12.5, 13])
    monkeypatch.setattr(routes, "perf_counter", lambda: next(clock))
    with caplog.at_level(logging.INFO, logger=routes.__name__):
        for _ in range(2):
            assert routes.record_lookup("private search", 25, None) == {
                "data": {"private": "result"}
            }
    assert [
        record.getMessage()
        for record in caplog.records
        if record.name == routes.__name__
    ] == ["Record lookup timing search_data_ms=2500 lookup_ms=500 total_ms=3000"]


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


def test_city_classification_uses_a_held_registration_and_census_identifier():
    from alethical.api.services.lobbying import client_classifications

    labels = client_classifications()
    assert (
        labels["2082"]["type"] == "Public body" and "2717000" in labels["2082"]["basis"]
    )
    assert labels["2082"]["industry"] is None
    assert labels["2082"]["source"].startswith("https://tigerweb.geo.census.gov/")


def test_lobbying_client_filters_have_sources_and_keep_unclassified_clients(
    finance_api, finance_db
):
    active, _, _ = _pair(finance_db)
    for position, client, name in [
        (100, 545, "MN Trucking Assn"),
        (101, 552, "MN Nurses Assn"),
        (102, 999901, "Unclassified Trucking Association"),
    ]:
        finance_db.add(
            m.LobbyistAssociation(
                snapshot_id=active.id,
                registration_number="141",
                position=position,
                entity_id=client,
                principal_name=name,
            )
        )
    active.association_count += 3
    finance_db.commit()

    def clients(**args):
        return get(finance_api, "finance/lobbying/principals", **args)

    area = get(
        finance_api,
        "finance/research/lobbying",
        tab="clients-and-organizations",
        client_type="Association",
        industry="Trucking",
    )
    assert area["total"] == 1
    assert area["findings"][0]["fields"]["client_id"] == "545"
    assert (
        area["findings"][0]["client_classification"]["source"]
        == "https://www.mntrucking.org/about-the-mta"
    )
    assert "Trucking" in area["client_filters"]["industries"]
    selected = clients(client_type="Association", industry="Trucking")
    assert selected["total"] == 1
    assert selected["principals"][0]["entity_id"] == 545
    assert (
        selected["principals"][0]["classification"]["source"]
        == "https://www.mntrucking.org/about-the-mta"
    )
    assert clients(client_type="Union", industry="Trucking")["total"] == 0
    assert (
        clients(
            client_type="Other or unclassified", q="Unclassified Trucking Association"
        )["principals"][0]["classification"]
        is None
    )
    assert (
        clients(q="Health care", industry="Health care")["principals"][0]["entity_id"]
        == 552
    )


def test_lobbying_activity_keeps_agenda_firm_and_testimony_distinct(finance_api):
    public = get(
        finance_api, "finance/lobbying/activity", firms=True, firm="Taft Advisors"
    )
    assert public["total"] == 1
    row = public["rows"][0]
    assert (row["registration"], row["entity_id"], row["date"]) == (
        "1772",
        "545",
        "2025-03-10",
    )
    assert get(finance_api, "finance/lobbying/activity", q="Estenson, Jeremy")[
        "rows"
    ] == [row]
    assert get(finance_api, "finance/lobbying/activity", q="Jeremy Taft")["rows"] == []
    assert "listed" in row["activity"].lower() and "testified" in row["note"]
    assert {s["page"] for s in row["sources"]} == {1, 115}
    assert all(
        s["url"].startswith("https://") and "#" not in s["url"] for s in row["sources"]
    )
    assert (
        get(finance_api, "finance/lobbying/activity", q="Cook")["rows"][0]["firm"]
        is None
    )
    assert (
        get(finance_api, "finance/lobbying/activity", registration="999999")["total"]
        == 0
    )


def test_lookup_finds_documented_account_absent_from_register_by_number_and_name(
    finance_api, finance_db
):
    _register(finance_db, filer_count=0)
    for query in ["#41301", "Rescue Minnesota"]:
        result = get(finance_api, "finance/record-lookup", q=query)
        row = result["confirmed"][0]
        assert (row["name"], row["registration"], row["type"], row["path"]) == (
            "Rescue Minnesota",
            "41301",
            "Independent expenditure political committee",
            "/money/committees/41301",
        )
        assert "1628_Conciliation_Agreement.pdf" in row["roles"][0]["source"]
    answer = get(
        finance_api, "finance/role-records", view="officers", committee="41301"
    )
    assert answer["documented_account"]["year"] == 2022
    assert answer["documented_account"]["citation"]["locator"].startswith(
        "Board conciliation agreement"
    )
    assert (
        answer["findings"][0]["fields"]["period"]
        == "June 2022 · exact service dates unconfirmed"
    )
    assert not get(
        finance_api, "finance/role-records", view="officers", committee="00000"
    )["documented_account"]


def test_lookup_promotes_the_one_documented_chamber_organization_without_merging_funds_or_payees(
    finance_db,
):
    from alethical.api.services.finance_record_lookup import lookup

    matches = [
        {
            "kind": "committee",
            "name": f"Chamber fund {i}",
            "filer_kind": "political_committee_or_fund",
            "registration_number": str(40000 + i),
        }
        for i in range(9)
    ]
    matches += [
        {
            "kind": "principal",
            "entity_id": 444,
            "name": "MN Chamber of Commerce",
            "linkable": True,
            "latest_reported_year": 2025,
        },
        {"kind": "payment_name", "name": "MN Chamber of Commerce", "role": "vendor"},
    ]
    money = {"groups": [{"state": "reported", "has_more": True, "results": matches}]}
    for q in ["Chamber", "MN Chamber of Commerce", "Minnesota Chamber of Commerce"]:
        result = lookup(finance_db, q, money, 8)
        org = result["confirmed"][0]
        assert (org["name"], org["path"]) == (
            "Minnesota Chamber of Commerce",
            "/lobbying/principals/444",
        )
        roles = {r["role"]: r for r in org["roles"]}
        assert "MN Chamber of Commerce" in roles["Lobbying entity"]["detail"]
        assert "board-41047-2022-D-0?page=4" in roles["Donor"]["source"]
        assert (
            "2022" in roles["Donor"]["detail"]
            and "Pro Jobs Majority" in roles["Donor"]["detail"]
        )
        assert "HF 5" in roles["Bill position"]["detail"] and roles["Bill position"][
            "source"
        ].startswith("https://www.house.mn.gov/")
        assert sum(r["path"] == org["path"] for r in result["confirmed"]) == 1
        assert (
            len(
                [
                    r
                    for r in result["confirmed"]
                    if r["path"].startswith("/money/committees/")
                ]
            )
            == 9
        )
        assert any(
            r["name"] == "MN Chamber of Commerce"
            and r["type"] == "Identity unconfirmed"
            for r in result["printed"]
        )
    assert all(
        r["path"] != "/lobbying/principals/444"
        for r in lookup(finance_db, "Minnesota Twins", {"groups": []}, 8)["confirmed"]
    )


def test_record_lookup_keeps_the_two_documented_demuth_accounts_and_register_names(
    finance_api, finance_db
):
    snap = _register(finance_db, filer_count=2)
    cases = (
        (
            "18334",
            "Lisa Demuth for House of Representatives",
            "Demuth, Lisa House Committee",
        ),
        ("19287", "Lisa Demuth for Governor", "Demuth, Lisa Governor Committee"),
    )
    for number, _, filed in cases:
        _filer(finance_db, snap, number, name=filed)
    for number, title, filed in cases:
        for query in (title, "#" + number, number):
            row = get(finance_api, "finance/record-lookup", q=query)["confirmed"][0]
            assert (row["name"], row["registration"], row["path"]) == (
                title,
                number,
                "/money/committees/" + number,
            )
            assert {r["role"]: r["detail"] for r in row["roles"]} == {
                "Public subsidy agreement": title,
                "Board register": filed,
            }
            assert all(number in r["source"] for r in row["roles"])
    both = get(finance_api, "finance/record-lookup", q="Lisa Demuth")["confirmed"]
    assert {(r["name"], r["registration"]) for r in both[:2]} == {
        (name, reg) for reg, name, _ in cases
    }


def test_changed_source_keeps_other_chamber_results(finance_db, monkeypatch):
    from fastapi import HTTPException
    from alethical.api.services import finance_record_lookup

    def changed():
        raise HTTPException(503, "Source changed")

    monkeypatch.setattr(finance_record_lookup, "_chamber_records", changed)
    group = {
        "state": "reported",
        "has_more": False,
        "results": [
            {"kind": "principal", "entity_id": 444, "name": "MN Chamber of Commerce"}
        ],
    }
    answer = finance_record_lookup.lookup(finance_db, "Chamber", {"groups": [group]}, 8)
    assert answer["partial"]
    assert [r["role"] for r in answer["confirmed"][0]["roles"]] == ["Lobbying entity"]


def test_public_lookup_matches_exact_payment_groups_with_partial_builds(
    finance_api, finance_db, board
):
    from sqlalchemy import delete, event
    from alethical.pipeline import campaign_finance_name_summary as summary
    from alethical.tests.test_finance_similar_names import build_summaries, sync_counts

    sid = board.contributions_snapshot_id
    for idx in range(202):
        finance_db.add(gift(sid, 100 + idx, contributor=f"Example {idx:03}"))
    finance_db.add(gift(sid, 310, contributor=r"Example 100%_A\B"))
    sync_counts(finance_db, board)
    queries = ("Example", "eXamPle", "100%", "%_A", r"A\B", "exmaple")

    def groups(q):
        return get(finance_api, "campaign-finance/search", q=q, limit=5)["groups"]

    expected = [groups(q) for q in queries]
    build_summaries(finance_db, board)
    statements = []
    connection = finance_db.connection()

    def capture(_conn, _cursor, statement, _parameters, _context, _many):
        statements.append(statement)

    event.listen(connection, "before_cursor_execute", capture)
    try:
        assert [groups(q) for q in queries] == expected
    finally:
        event.remove(connection, "before_cursor_execute", capture)
    lookups = [s for s in statements if "WITH names AS" in s]
    assert len(lookups) == len(queries) * 3
    assert all("FROM cf_identity_name_summary" in s for s in lookups)
    finance_db.execute(
        delete(summary.Summary).where(summary.Summary.snapshot_id == sid)
    )
    finance_db.commit()
    assert groups("Example") == expected[0]
    finance_db.execute(delete(summary.Build).where(summary.Build.snapshot_id == sid))
    finance_db.commit()
    assert groups("Example") == expected[0]


def test_public_search_withholds_only_incomplete_file(finance_api, finance_db, board):
    from sqlalchemy import delete
    from alethical.tests.test_finance_similar_names import build_summaries, sync_counts

    sync_counts(finance_db, board)
    build_summaries(finance_db, board)
    finance_db.execute(
        delete(m.CampaignFinanceContributionRow).where(
            m.CampaignFinanceContributionRow.row_number == 31
        )
    )
    finance_db.commit()
    data = get(finance_api, "campaign-finance/search", q="Example")
    groups = {group["kind"]: group for group in data["groups"]}
    assert groups["gave"]["state"] == "unavailable"
    assert groups["gave"]["total"] is None
    assert groups["gave"]["reason"] == "incomplete_source"
    assert groups["got_paid"]["results"]
    assert groups["got_paid_independent"]["results"]
