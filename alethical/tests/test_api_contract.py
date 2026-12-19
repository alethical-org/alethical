from __future__ import annotations

import pathlib
from datetime import datetime, timedelta, timezone

import pytest
import requests
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from fastapi.middleware.cors import CORSMiddleware

from alethical.api.main import create_app
from alethical.api.routers import public
from alethical.api.routers.public import public_cache_control_for_path
from alethical.api.serializers import current_bill_summary_enrichment
from alethical.db.schema import load_schema
from alethical.db.session import get_engine
from alethical.api.services.representative_lookup import (
    DistrictMatch,
    GeocodedAddress,
    RepresentativeLookupAmbiguousLocation,
    RepresentativeLookupChoices,
    RepresentativeLookupNotFound,
    RepresentativeLookupOutsideMinnesota,
    RepresentativeLookupResult,
    get_representative_lookup_service,
)


def test_health_and_meta_endpoints(client):
    health_response = client.get("/healthz")
    assert health_response.status_code == 200
    assert health_response.json() == {"status": "ok"}

    ready_response = client.get("/readyz")
    assert ready_response.status_code == 200
    assert ready_response.json() == {"status": "ready"}

    meta_response = client.get("/api/v1/meta")
    assert meta_response.status_code == 200
    payload = meta_response.json()
    assert payload["data"]["api_version"] == "v1"
    assert payload["data"]["jurisdiction"]["slug"] == "minnesota"
    assert payload["data"]["current_session"]["slug"] == "94-2025-regular"
    assert payload["data"]["current_session"]["session_number"] == 94
    assert payload["data"]["current_session"]["year_start"] == 2025
    assert payload["data"]["current_session"]["year_end"] == 2026
    # Sample records have no successful full-roster copy. An unrelated successful
    # bill or money import cannot supply a shared legislative source date.
    assert payload["data"]["data_as_of"] is None


def test_current_session_has_start_and_end_dates(client):
    """The current LegislativeSession carries its real biennium date range, not a
    silent null (#343). Guards against the #328-class 'declared but never written'
    date-column gap for legislative_session.start_date/end_date."""
    schema = load_schema()
    from alethical.pipeline.sessions import (
        CURRENT_SESSION_END_DATE,
        CURRENT_SESSION_SLUG,
        CURRENT_SESSION_START_DATE,
    )

    with Session(get_engine()) as db:
        row = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == CURRENT_SESSION_SLUG
            )
        )
        assert row.start_date is not None
        assert row.end_date is not None
        # Compare instants (tz-aware): the column is timestamptz and the driver may
        # return it in a non-UTC session timezone, so .date() would be off by a day.
        assert row.start_date == CURRENT_SESSION_START_DATE
        assert row.end_date == CURRENT_SESSION_END_DATE
        # Sanity: the range is ordered and spans the 2025-2026 biennium.
        assert row.start_date < row.end_date


def test_a_bill_without_a_current_summary_is_still_listed_and_counted(client):
    """#2761: a bill with no current plain-language summary is listed, never hidden.

    The list used to keep only bills with a current summary, so 6,463 of the
    10,518 bills production holds vanished from /bills, search and profiles when
    their summaries stopped being current. Every held bill is now listed, and the
    session's total equals the number of bills held for it.

    ``94-2025-HF9901`` has no AI enrichment at all; the test asserts that first so
    a fixture that gains one fails here instead of passing for the wrong reason.
    """
    schema = load_schema()
    no_summary_key = "94-2025-HF9901"
    with Session(get_engine()) as db:
        regular = db.scalar(
            select(schema.LegislativeSession.id).where(
                schema.LegislativeSession.slug == "94-2025-regular"
            )
        )
        held = db.scalar(
            select(func.count())
            .select_from(schema.Bill)
            .where(schema.Bill.session_id == regular)
        )
        summarized = db.scalar(
            select(func.count())
            .select_from(schema.Bill)
            .where(
                schema.Bill.session_id == regular,
                schema.Bill.has_current_summary.is_(True),
            )
        )
        has_summary = db.scalar(
            select(schema.Bill.has_current_summary).where(
                schema.Bill.bill_key == no_summary_key
            )
        )
    assert has_summary is False, f"{no_summary_key} must be the unsummarized fixture"
    assert summarized < held, "the fixture must hold at least 1 unsummarized bill"

    response = client.get(
        "/api/v1/bills", params={"session": "94-2025-regular", "limit": 100}
    )
    assert response.status_code == 200
    payload = response.json()
    # The session's total is every bill held, not only the summarized ones.
    assert payload["page"]["total"] == held
    assert len(payload["data"]) == held
    row = next(item for item in payload["data"] if item["id"] == no_summary_key)
    # Served without a summary rather than withheld for lacking one, carrying the
    # Legislature's short description and the official source the card shows.
    assert row.get("ai_analysis") is None
    assert row["description"] == "Fixture bill with no RAG chunks"
    assert row["official_url"] == "https://example.test/hf9901"

    directory = client.get(
        "/api/v1/bills",
        params={"session": "94-2025-regular", "view": "directory", "q": "HF9901"},
    ).json()
    assert directory["page"]["total"] == 1
    compact = directory["data"][0]
    assert compact["id"] == no_summary_key
    assert compact["summary_available"] is False
    assert compact["description"] == row["description"]
    assert compact["official_url"] == row["official_url"]

    # Every sort still lists every bill.
    for sort in ("progress", "latest_action", "introduced"):
        sorted_page = client.get(
            "/api/v1/bills",
            params={"session": "94-2025-regular", "limit": 100, "sort": sort},
        ).json()
        assert sorted_page["page"]["total"] == held, sort
        assert no_summary_key in {item["id"] for item in sorted_page["data"]}, sort

    # Search finds it by its number and by its own words.
    by_number = client.get(
        "/api/v1/bills", params={"session": "94-2025-regular", "q": "HF9901"}
    ).json()
    assert [item["id"] for item in by_number["data"]] == [no_summary_key]
    by_words = client.get(
        "/api/v1/bills",
        params={"session": "94-2025-regular", "q": "Fixture bill with no RAG chunks"},
    ).json()
    assert no_summary_key in {item["id"] for item in by_words["data"]}


def test_bill_list_and_bill_detail_support_public_and_signed_in_views(
    client, auth_headers
):
    public_response = client.get("/api/v1/bills", params={"session": "94-2025-regular"})
    assert public_response.status_code == 200
    public_payload = public_response.json()
    assert len(public_payload["data"]) >= 2
    first_bill = public_payload["data"][0]
    assert first_bill["id"].startswith("94-2025-")
    assert "tracked" not in first_bill
    assert "chief_sponsors" in first_bill
    assert first_bill["status_key"] in {
        "proposed",
        "in_committee",
        "passed_house",
        "passed_senate",
        "passed_both_chambers",
        "signed_into_law",
        "vetoed",
    }
    # Unsummarized bills are listed too (#2761); the card-shape checks read the
    # first one that carries a summary.
    summarized_bill = next(
        bill for bill in public_payload["data"] if bill.get("ai_analysis")
    )
    assert summarized_bill["ai_analysis"]["summary"]
    assert summarized_bill["ai_analysis"]["policy_areas"]
    # A result card draws no key points, so this route no longer sends them
    # (#2025). The bill page reads them from its own route, asserted below.
    assert summarized_bill["ai_analysis"]["key_points"] == []

    # The list now ships each bill's action feed so a result card can render the
    # same curated latest-action line as the Bill Detail Actions tab (#581 line).
    assert isinstance(first_bill.get("actions", []), list)
    all_bills_response = client.get(
        "/api/v1/bills", params={"session": "94-2025-regular", "limit": 100}
    )
    sf1832 = next(
        item
        for item in all_bills_response.json()["data"]
        if item["id"] == "94-2025-SF1832"
    )
    assert sf1832["actions"], "seeded SF1832 should carry its actions in the list"
    assert sf1832["actions"][0]["action_text"]
    assert "action_at" in sf1832["actions"][0]

    listed_bill_id = summarized_bill["id"]
    seed_tracking_response = client.put(
        f"/api/v1/me/tracked-bills/{listed_bill_id}",
        json={"alerts_enabled": True, "note": None},
        headers=auth_headers,
    )
    assert seed_tracking_response.status_code == 200

    authed_response = client.get(
        "/api/v1/bills",
        params={"session": "94-2025-regular", "include": "tracking"},
        headers=auth_headers,
    )
    assert authed_response.status_code == 200
    tracked_bill = next(
        item for item in authed_response.json()["data"] if item["id"] == listed_bill_id
    )
    assert tracked_bill["tracked"]["is_tracked"] is True

    detail_response = client.get(
        f"/api/v1/bills/{listed_bill_id}",
        params={"include": "all_sponsors,actions,versions,tracking,ai_summary"},
        headers=auth_headers,
    )
    assert detail_response.status_code == 200
    detail_payload = detail_response.json()["data"]
    assert detail_payload["id"] == listed_bill_id
    assert detail_payload["tracking"]["is_tracked"] is True
    assert isinstance(detail_payload["actions"], list)
    assert isinstance(detail_payload["versions"], list)
    assert isinstance(detail_payload["all_sponsors"], list)
    assert detail_payload["status_key"] in {
        "proposed",
        "in_committee",
        "passed_house",
        "passed_senate",
        "passed_both_chambers",
        "signed_into_law",
        "vetoed",
    }
    assert detail_payload["all_sponsors"][0]["role"]
    assert "party" in detail_payload["all_sponsors"][0]
    assert detail_payload["ai_analysis"]["key_points"], (
        "the bill page still reads its own key points"
    )

    progress_response = client.get(
        "/api/v1/bills/94-2025-SF1832",
        params={"include": "progress,actions"},
    )
    assert progress_response.status_code == 200
    progress_payload = progress_response.json()["data"]["progress"]
    assert [step["key"] for step in progress_payload] == [
        "proposed",
        "in_committee",
        "passed_house",
        "passed_senate",
        "signed_into_law",
    ]


def test_bill_list_sends_what_a_card_draws_and_ask_still_gets_its_prompts(client):
    """The result-card route leaves out what a card never puts on screen, and the
    route that feeds the Ask answer page keeps it.

    Measured on production for 10 bills (#2025): the action history is 62% of a
    127,201-byte response and each card prints 1 line of it, while the key points,
    the suggested questions and the citations are 18,218 bytes a card never draws.
    The 2 unread action fields appear nowhere in `apps/frontend/src` outside a test
    fixture. The Ask answer page reads a bill's suggested questions straight off
    the card it is handed, from `/bills/featured`, so that route must keep them.
    """
    cards = client.get(
        "/api/v1/bills", params={"session": "94-2025-regular", "limit": 20}
    )
    assert cards.status_code == 200
    listed = cards.json()["data"]
    assert listed, "the seeded session should list bills"

    # A bill with no current summary is listed with no analysis at all (#2761).
    assert any(bill.get("ai_analysis") for bill in listed)
    for bill in listed:
        analysis = bill.get("ai_analysis")
        if analysis is None:
            continue
        assert analysis["key_points"] == []
        assert analysis["question_prompts"] == []
        assert analysis["citations"] == []
        for action in bill.get("actions", []):
            assert "action_group" not in action
            assert "journal_page" not in action

    # Everything a card draws survives, including the whole action feed its
    # latest-action line is built from.
    with_analysis = next(
        bill for bill in listed if (bill.get("ai_analysis") or {}).get("summary")
    )
    assert with_analysis["ai_analysis"]["policy_areas"]
    with_actions = next(bill for bill in listed if bill.get("actions"))
    assert with_actions["actions"][0]["action_text"]
    assert "action_at" in with_actions["actions"][0]

    featured = client.get(
        "/api/v1/bills/featured", params=[("bill_id", b["id"]) for b in listed[:5]]
    )
    assert featured.status_code == 200
    fed_to_ask = featured.json()["data"]
    assert fed_to_ask, "featured should answer for the ids it was given"
    assert any(
        (bill.get("ai_analysis") or {}).get("question_prompts")
        or (bill.get("ai_analysis") or {}).get("key_points")
        for bill in fed_to_ask
    ), "the route the Ask answer page reads must keep what it draws"


def test_bill_directory_view_returns_only_first_response_fields(client):
    response = client.get(
        "/api/v1/bills",
        params={
            "scope": "legislature",
            "sort": "progress",
            "view": "directory",
            "limit": 2,
        },
    )

    assert response.status_code == 200
    rows = response.json()["data"]
    assert len(rows) == 2
    for row in rows:
        assert set(row) == {
            "id",
            "description",
            "current_status",
            "status_key",
            "official_url",
            "session",
            "summary_available",
            "ai_analysis",
        }
        assert set(row["ai_analysis"]) == {"short_title"}
        assert "actions" not in row
        assert "chief_sponsors" not in row
        assert "stats" not in row


def test_dated_directory_shows_the_same_bill_rows_as_cards(client):
    params = {"limit": 3}
    cards = client.get("/api/v1/bills", params=params).json()
    rows = client.get(
        "/api/v1/bills",
        params={
            **params,
            "view": "directory",
            "include": "file_type,file_number,latest_action_at",
        },
    ).json()
    assert rows["page"] == cards["page"]
    assert rows["data"]
    for row, card in zip(rows["data"], cards["data"], strict=True):
        for field in (
            "id",
            "file_type",
            "file_number",
            "description",
            "current_status",
            "status_key",
            "latest_action_at",
            "official_url",
        ):
            assert row.get(field) == card.get(field)
        assert row["ai_analysis"]["short_title"] == (card.get("ai_analysis") or {}).get(
            "short_title"
        )
        assert "actions" not in row


def test_huge_empty_offset_counts_before_attempting_the_page_query():
    from alethical.api.routers.public import paginated_scalars_with_total

    schema = load_schema()

    class CountOnlyDb:
        def scalar(self, _stmt):
            return 25

        def execute(self, _stmt):
            raise AssertionError("a huge empty offset must not reach the page query")

    rows, has_more, total = paginated_scalars_with_total(
        CountOnlyDb(), select(schema.Bill), limit=10, offset=1_000_000
    )

    assert rows == []
    assert has_more is False
    assert total == 25


def test_featured_bills_returns_requested_summaries_in_order_and_skips_missing(client):
    """The phone home page fetches its 2 editorial cards in 1 cacheable read.

    The featured cards may span legislative sessions, so this route must not
    inherit the normal current-session filter. A missing editorial pin is not a
    broken whole page: return the remaining card and let the client render it.
    """
    source = client.get("/api/v1/bills", params={"limit": 20})
    assert source.status_code == 200
    # Featured cards are editorial picks of summarized bills; the list also holds
    # unsummarized ones (#2761), so take the first 2 that carry a summary.
    first_id, second_id = [
        item["id"] for item in source.json()["data"] if item.get("ai_analysis")
    ][:2]

    response = client.get(
        "/api/v1/bills/featured",
        params=[("bill_id", second_id), ("bill_id", first_id)],
    )

    assert response.status_code == 200
    assert (
        response.headers["cache-control"]
        == "public, max-age=60, stale-while-revalidate=300"
    )
    cards = response.json()["data"]
    assert [card["id"] for card in cards] == [second_id, first_id]
    assert all(card["ai_analysis"]["summary"] for card in cards)
    assert all("votes" not in card for card in cards)

    partial = client.get(
        "/api/v1/bills/featured",
        params=[("bill_id", first_id), ("bill_id", "missing-featured-bill")],
    )
    assert partial.status_code == 200
    assert [card["id"] for card in partial.json()["data"]] == [first_id]


def test_bill_and_legislator_lists_support_search_filter_contract(client):
    policy_areas_response = client.get(
        "/api/v1/policy-areas",
        params={"session": "94-2025-regular", "limit": 20},
    )
    assert policy_areas_response.status_code == 200
    policy_areas = policy_areas_response.json()["data"]
    assert policy_areas
    assert all(item["name"] and item["bill_count"] >= 1 for item in policy_areas)

    sessions_response = client.get("/api/v1/sessions")
    assert sessions_response.status_code == 200
    sessions = sessions_response.json()["data"]
    assert sessions
    assert all(item["slug"] and item["name"] for item in sessions)

    senate_bills_response = client.get(
        "/api/v1/bills",
        params={"session": "94-2025-regular", "chamber": "senate", "limit": 20},
    )
    assert senate_bills_response.status_code == 200
    senate_bills = senate_bills_response.json()["data"]
    assert senate_bills
    assert all(bill["file_type"] == "SF" for bill in senate_bills)

    omnibus_bills_response = client.get(
        "/api/v1/bills",
        params={"session": "94-2025-regular", "omnibus": True, "limit": 20},
    )
    assert omnibus_bills_response.status_code == 200
    omnibus_bills = omnibus_bills_response.json()["data"]
    assert omnibus_bills
    # The list item exposes is_omnibus so the card can render its OMNIBUS pill.
    assert all(bill["is_omnibus"] is True for bill in omnibus_bills)

    committee_bills_response = client.get(
        "/api/v1/bills",
        params={"session": "94-2025-regular", "status": "in_committee", "limit": 20},
    )
    assert committee_bills_response.status_code == 200
    assert isinstance(committee_bills_response.json()["data"], list)

    # policy_area filters on the canonical issue a /policy-areas chip sends
    # (issue_taxonomy), and card badges render that same canonical label — so
    # the chip's count and the filtered list agree and badges match filters.
    economy_bills_response = client.get(
        "/api/v1/bills",
        params={
            "session": "94-2025-regular",
            "policy_area": "Economic Development",
            "limit": 20,
        },
    )
    assert economy_bills_response.status_code == 200
    economy_bills = economy_bills_response.json()["data"]
    assert economy_bills
    assert all(
        "Economic Development" in bill["ai_analysis"]["policy_areas"]
        for bill in economy_bills
    )

    senate_legislators_response = client.get(
        "/api/v1/legislators",
        params={"session": "94-2025-regular", "chamber": "senate", "limit": 20},
    )
    assert senate_legislators_response.status_code == 200
    senate_legislators = senate_legislators_response.json()["data"]
    assert senate_legislators
    assert all(
        item["current_service"]["chamber"] == "senate" for item in senate_legislators
    )


def test_bill_list_supports_offset_pagination(client):
    first_page_response = client.get(
        "/api/v1/bills",
        params={"session": "94-2025-regular", "limit": 1, "offset": 0},
    )
    assert first_page_response.status_code == 200
    first_page_payload = first_page_response.json()
    assert len(first_page_payload["data"]) == 1
    assert first_page_payload["page"]["limit"] == 1
    assert first_page_payload["page"]["offset"] == 0
    assert first_page_payload["page"]["has_more"] is True

    second_page_response = client.get(
        "/api/v1/bills",
        params={"session": "94-2025-regular", "limit": 1, "offset": 1},
    )
    assert second_page_response.status_code == 200
    second_page_payload = second_page_response.json()
    assert len(second_page_payload["data"]) == 1
    assert second_page_payload["page"]["offset"] == 1
    assert second_page_payload["data"][0]["id"] != first_page_payload["data"][0]["id"]
    # Total is the full matching-bill count, independent of the page window (#134).
    total = first_page_payload["page"]["total"]
    assert total >= 2
    assert second_page_payload["page"]["total"] == total


def test_bill_search_supports_bill_number_query(client):
    # "SF 1832" — a bill-number query — must resolve the bill by file_type +
    # file_number, even though its number appears in neither title nor
    # description (#134). Spacing and case are normalized.
    for query in ("SF 1832", "SF1832", "sf 1832"):
        response = client.get(
            "/api/v1/bills",
            params={"session": "94-2025-regular", "q": query, "limit": 20},
        )
        assert response.status_code == 200
        payload = response.json()
        ids = [bill["id"] for bill in payload["data"]]
        assert ids == ["94-2025-SF1832"], query
        assert payload["page"]["total"] == 1

    # A chamber-mismatched prefix does not resolve the Senate bill.
    chamber_miss = client.get(
        "/api/v1/bills",
        params={"session": "94-2025-regular", "q": "HF 1832", "limit": 20},
    )
    assert chamber_miss.status_code == 200
    assert "94-2025-SF1832" not in [b["id"] for b in chamber_miss.json()["data"]]

    # A bare number — no chamber prefix — resolves the bill by file_number in
    # either chamber, so users need not know the HF/SF prefix. Leading zeros are
    # tolerated the same as the prefixed form. It resolves ONLY by file number:
    # exactly the one seeded SF1832, not any text that happens to contain "1832".
    for query in ("1832", " 1832 ", "01832"):
        bare = client.get(
            "/api/v1/bills",
            params={"session": "94-2025-regular", "q": query, "limit": 20},
        )
        assert bare.status_code == 200
        bare_payload = bare.json()
        assert [b["id"] for b in bare_payload["data"]] == ["94-2025-SF1832"], query
        assert bare_payload["page"]["total"] == 1, query

    # Keyword search is unchanged — a plain word still matches title/description.
    keyword_response = client.get(
        "/api/v1/bills",
        params={"session": "94-2025-regular", "q": "education", "limit": 20},
    )
    assert keyword_response.status_code == 200
    assert keyword_response.json()["data"]


def test_bill_number_query_is_an_id_lookup_not_free_text(client):
    """A numeric query is a bill-ID lookup, so it must NOT also match bills that
    merely mention the digits in their title/description (#134). Regression for
    "334" returning 9 bills — most with no 334 in their badge — because the number
    clause was OR'd with the title/description substring search. Seed a target
    bill numbered 424242 and a decoy that references "424242" only in its text;
    searching the bare number must return the target alone."""
    schema = load_schema()
    with Session(get_engine()) as db:
        seed = db.scalar(
            select(schema.Bill).where(schema.Bill.bill_key == "94-2025-SF1832")
        )
        session_id, chamber_id = seed.session_id, seed.chamber_id
    keys = ["94-2025-SF424242", "94-2025-HF424243"]
    try:
        with Session(get_engine()) as db:
            db.add_all(
                [
                    schema.Bill(
                        session_id=session_id,
                        chamber_id=chamber_id,
                        bill_key="94-2025-SF424242",
                        file_type="SF",
                        file_number=424242,
                        title="Bill-number lookup target",
                        description="A wholly unrelated appropriations measure.",
                        current_status="Introduced",
                        # List surfaces gate on this denormalized flag (#505);
                        # set it so the fixture bills appear in search results.
                        has_current_summary=True,
                    ),
                    schema.Bill(
                        session_id=session_id,
                        chamber_id=chamber_id,
                        bill_key="94-2025-HF424243",
                        file_type="HF",
                        file_number=424243,
                        title="Decoy that only mentions 424242 in prose",
                        description="Amends section 424242 of statute; not that bill.",
                        current_status="Introduced",
                        has_current_summary=True,
                    ),
                ]
            )
            db.commit()

        for endpoint, extract in (
            ("/api/v1/bills", lambda p: [b["id"] for b in p["data"]]),
            ("/api/v1/search", lambda p: [b["id"] for b in p["data"]["bills"]]),
        ):
            resp = client.get(
                endpoint,
                params={"session": "94-2025-regular", "q": "424242", "limit": 20},
            )
            assert resp.status_code == 200
            ids = extract(resp.json())
            assert ids == ["94-2025-SF424242"], (endpoint, ids)
    finally:
        with Session(get_engine()) as db:
            db.execute(delete(schema.Bill).where(schema.Bill.bill_key.in_(keys)))
            db.commit()


def test_legislator_list_supports_offset_pagination_and_total(client):
    first_response = client.get(
        "/api/v1/legislators",
        params={"session": "94-2025-regular", "limit": 1, "offset": 0},
    )
    assert first_response.status_code == 200
    assert (
        first_response.headers["cache-control"]
        == "public, max-age=60, stale-while-revalidate=300"
    )
    first_payload = first_response.json()
    assert len(first_payload["data"]) == 1
    assert first_payload["page"]["offset"] == 0
    # has_more is real now, not hardcoded False — a next page exists (#267).
    assert first_payload["page"]["has_more"] is True
    total = first_payload["page"]["total"]
    assert total >= 2

    second_response = client.get(
        "/api/v1/legislators",
        params={"session": "94-2025-regular", "limit": 1, "offset": 1},
    )
    assert second_response.status_code == 200
    second_payload = second_response.json()
    assert second_payload["page"]["offset"] == 1
    assert second_payload["page"]["total"] == total
    assert second_payload["data"][0]["id"] != first_payload["data"][0]["id"]

    # The full directory is reachable — the last page reports no more.
    full_response = client.get(
        "/api/v1/legislators",
        params={"session": "94-2025-regular", "limit": total, "offset": 0},
    )
    assert len(full_response.json()["data"]) == total
    assert full_response.json()["page"]["has_more"] is False

    # A chamber filter narrows the total to that chamber's members.
    senate_response = client.get(
        "/api/v1/legislators",
        params={"session": "94-2025-regular", "chamber": "senate", "limit": 100},
    )
    senate_total = senate_response.json()["page"]["total"]
    assert 1 <= senate_total < total
    assert len(senate_response.json()["data"]) == senate_total


def test_bill_detail_and_action_endpoints_expose_live_action_dates(client):
    detail_response = client.get(
        "/api/v1/bills/94-2025-SF1832",
        params={"include": "actions,versions,topics,ai_analysis"},
    )
    assert detail_response.status_code == 200
    detail_payload = detail_response.json()["data"]
    assert detail_payload["actions"]
    assert "action_at" in detail_payload["actions"][0]

    actions_response = client.get("/api/v1/bills/94-2025-SF1832/actions")
    assert actions_response.status_code == 200
    action_payload = actions_response.json()["data"]
    assert action_payload
    assert "action_at" in action_payload[0]


def test_bill_reads_resolve_a_plain_bill_number_in_the_current_session(client):
    # A shared or typed /bills/SF1832 link carries no session year, and the 94th
    # Legislature stamps its bills 2025 or 2026, so the number alone cannot name
    # the stored key. Public reads look the number up in the current session.
    for typed in ("SF1832", "sf1832", "SF01832"):
        response = client.get(f"/api/v1/bills/{typed}")
        assert response.status_code == 200, typed
        assert response.json()["data"]["id"] == "94-2025-SF1832"
    assert client.get("/api/v1/bills/SF1832/actions").status_code == 200
    by_number = client.get("/api/v1/bills/SF1832/votes")
    assert by_number.status_code == 200
    assert by_number.json() == client.get("/api/v1/bills/94-2025-SF1832/votes").json()
    assert client.get("/api/v1/bills/SF999999/votes").status_code == 404

    # Only a chamber-prefixed number is a bill number; a wrong year stays wrong.
    for typed in ("1832", "HF1832", "SF999999", "94-2026-SF1832", "hf" + "0" * 50000):
        assert client.get(f"/api/v1/bills/{typed}").status_code == 404, typed


def test_bill_detail_serves_when_we_last_pulled_the_bill(client):
    """#861: the source line's "Updated {date}" is a claim about how current OUR
    copy is, so the detail payload carries `last_pulled_at` — the finish time of the
    ingestion run that last wrote the bill — as a field of its own.

    It must be distinct from `latest_action_at`. That is the Legislature's last
    action on the bill, a fact the page already states in its meta rows, and
    labelling it "Updated" told the reader our copy was that old. The corpus-wide
    max(IngestionRun.finished_at) is the other wrong answer: it covers every bill at
    once, so it can post-date the record it stamps.
    """
    payload = client.get(
        "/api/v1/bills/94-2025-SF1832", params={"include": "actions"}
    ).json()["data"]
    assert "last_pulled_at" in payload, (
        "the source line has no honest date to show without this field"
    )
    assert payload["last_pulled_at"], "the fixture bill was ingested, so it has one"
    # The two dates answer different questions and must not be the same field
    # served twice.
    assert payload["last_pulled_at"] != payload.get("latest_action_at")


def test_bill_action_endpoints_expose_committee_name(client):
    """#599: both action payloads (detail ?include=actions and /actions) carry
    committee_name so the Search card and Actions timeline can name the committee.
    SF1832's fixture has a "Ways and Means" referral; every action exposes the
    field (null where the source named no committee — never inferred)."""

    def named(actions):
        return {a["committee_name"] for a in actions if a.get("committee_name")}

    detail = client.get(
        "/api/v1/bills/94-2025-SF1832", params={"include": "actions"}
    ).json()["data"]["actions"]
    assert all("committee_name" in a for a in detail)
    assert "Ways and Means" in named(detail)

    endpoint = client.get("/api/v1/bills/94-2025-SF1832/actions").json()["data"]
    assert all("committee_name" in a for a in endpoint)
    assert "Ways and Means" in named(endpoint)


def test_bill_detail_serves_verified_effective_date_only_when_unambiguous(client):
    """#483: an enacted bill whose current version's sections all state one explicit
    effective date exposes it as ``effective_date`` (verbatim from the text); a bill
    with mixed per-section dates omits the field so the UI keeps the honest LATEST
    ACTION fallback (#455 / #480). Never derived from latest_action_at."""
    schema = load_schema()
    created_keys: list[str] = []

    def _make_enacted_bill(key: str, section_texts: list[str]):
        with Session(get_engine()) as db:
            seed = db.scalar(
                select(schema.Bill).where(schema.Bill.bill_key == "94-2025-SF1832")
            )
            bill = schema.Bill(
                session_id=seed.session_id,
                chamber_id=seed.chamber_id,
                bill_key=key,
                file_type="HF",
                file_number=int(key.split("HF")[-1]),
                title="Effective-date fixture",
                current_status="Chapter number",
            )
            db.add(bill)
            db.flush()
            version = schema.BillVersion(
                bill_id=bill.id,
                version_code="current",
                version_name="Current",
                sequence_number=0,
                is_current=True,
            )
            db.add(version)
            db.flush()
            db.add_all(
                [
                    schema.BillVersionSection(
                        bill_version_id=version.id,
                        section_id_text=f"sec-{i}",
                        source_order=i,
                        effective_date_heading="EFFECTIVE DATE.",
                        raw_text=text,
                    )
                    for i, text in enumerate(section_texts)
                ]
            )
            db.commit()
        created_keys.append(key)

    try:
        _make_enacted_bill(
            "94-2099-HF9001",
            [
                "This section is effective July 1, 2027.",
                "This section is effective July 1, 2027, and applies to accounts "
                "created before, on, or after that date.",
            ],
        )
        _make_enacted_bill(
            "94-2099-HF9002",
            [
                "This section is effective July 1, 2026.",
                "This section is effective January 1, 2027.",
            ],
        )

        clean = client.get("/api/v1/bills/94-2099-HF9001").json()["data"]
        assert clean["effective_date"] == "July 1, 2027"

        mixed = client.get("/api/v1/bills/94-2099-HF9002").json()["data"]
        assert "effective_date" not in mixed
    finally:
        with Session(get_engine()) as db:
            for key in created_keys:
                bill = db.scalar(select(schema.Bill).where(schema.Bill.bill_key == key))
                if bill is None:
                    continue
                version_ids = db.scalars(
                    select(schema.BillVersion.id).where(
                        schema.BillVersion.bill_id == bill.id
                    )
                ).all()
                if version_ids:
                    db.execute(
                        delete(schema.BillVersionSection).where(
                            schema.BillVersionSection.bill_version_id.in_(version_ids)
                        )
                    )
                    db.execute(
                        delete(schema.BillVersion).where(
                            schema.BillVersion.bill_id == bill.id
                        )
                    )
                db.delete(bill)
            db.commit()


def test_bill_detail_serves_tier_b_day_following_effective_date(client):
    """#562: an enacted bill whose every section is "effective the day following
    final enactment" shows the Revisor's own published "Effective date" action
    (cross-checked to fall just after the governor-signature date), verbatim. A bill
    with that section shape but a "various dates" Effective-date action omits the
    field so the UI keeps the honest LATEST ACTION fallback. Never computed/guessed.
    """
    schema = load_schema()
    created_keys: list[str] = []
    DFE = "This section is effective the day following final enactment."

    def _make_bill(key: str, section_texts: list[str], actions: list[tuple[str, str]]):
        with Session(get_engine()) as db:
            seed = db.scalar(
                select(schema.Bill).where(schema.Bill.bill_key == "94-2025-SF1832")
            )
            bill = schema.Bill(
                session_id=seed.session_id,
                chamber_id=seed.chamber_id,
                bill_key=key,
                file_type="HF",
                file_number=int(key.split("HF")[-1]),
                title="Day-following fixture",
                current_status="Chapter number",
            )
            db.add(bill)
            db.flush()
            version = schema.BillVersion(
                bill_id=bill.id,
                version_code="current",
                version_name="Current",
                sequence_number=0,
                is_current=True,
            )
            db.add(version)
            db.flush()
            db.add_all(
                [
                    schema.BillVersionSection(
                        bill_version_id=version.id,
                        section_id_text=f"sec-{i}",
                        source_order=i,
                        effective_date_heading="EFFECTIVE DATE.",
                        raw_text=text,
                    )
                    for i, text in enumerate(section_texts)
                ]
            )
            db.add_all(
                [
                    schema.BillAction(
                        bill_id=bill.id,
                        chamber_id=seed.chamber_id,
                        action_number=i,
                        action_text=text,
                        action_description=desc,
                    )
                    for i, (text, desc) in enumerate(actions)
                ]
            )
            db.commit()
        created_keys.append(key)

    try:
        # HF 4987 shape: signed 05/14, Revisor Effective date 05/16 (filing + 1).
        _make_bill(
            "94-2099-HF9101",
            [DFE],
            [
                ("Governor approval", "05/14/2026"),
                ("Effective date", "05/16/2026"),
                ("Chapter number", "94"),
            ],
        )
        # Same section shape but the Revisor flags "various dates" -> fall back.
        _make_bill(
            "94-2099-HF9102",
            [DFE],
            [
                ("Governor approval", "05/14/2026"),
                ("Effective date", "various dates"),
                ("Chapter number", "95"),
            ],
        )

        clean = client.get("/api/v1/bills/94-2099-HF9101").json()["data"]
        assert clean["effective_date"] == "May 16, 2026"

        various = client.get("/api/v1/bills/94-2099-HF9102").json()["data"]
        assert "effective_date" not in various
    finally:
        with Session(get_engine()) as db:
            for key in created_keys:
                bill = db.scalar(select(schema.Bill).where(schema.Bill.bill_key == key))
                if bill is None:
                    continue
                db.execute(
                    delete(schema.BillAction).where(
                        schema.BillAction.bill_id == bill.id
                    )
                )
                version_ids = db.scalars(
                    select(schema.BillVersion.id).where(
                        schema.BillVersion.bill_id == bill.id
                    )
                ).all()
                if version_ids:
                    db.execute(
                        delete(schema.BillVersionSection).where(
                            schema.BillVersionSection.bill_version_id.in_(version_ids)
                        )
                    )
                    db.execute(
                        delete(schema.BillVersion).where(
                            schema.BillVersion.bill_id == bill.id
                        )
                    )
                db.delete(bill)
            db.commit()


def test_bill_detail_omits_vote_tree_but_votes_endpoint_still_serves_it(client):
    """The detail payload does not eager-load the roll-call tree
    (vote_events -> records -> legislator) because it never renders votes — those
    come from the separate /bills/{id}/votes endpoint. This regression pins that
    the detail response still serves the full include set (all_sponsors, actions,
    versions, ai_analysis) for a bill that HAS votes, while /votes keeps returning
    the roll call. If someone reintroduces a vote_events read into the detail
    serializer without eager-loading it, or drops the /votes eager-load, this
    fails."""
    schema = load_schema()
    from datetime import datetime, timezone

    with Session(get_engine()) as db:
        bill = db.scalar(
            select(schema.Bill).where(schema.Bill.bill_key == "94-2025-SF1832")
        )
        legislators = db.scalars(select(schema.Legislator).limit(2)).all()
        assert len(legislators) == 2, "seed must provide at least 2 legislators"
        event = schema.VoteEvent(
            bill_id=bill.id,
            chamber_id=bill.chamber_id,
            motion_text="Third reading, final passage",
            result_text="Passed",
            occurred_at=datetime(2025, 5, 30, tzinfo=timezone.utc),
            official_url="https://www.senate.mn/journals/example.pdf#page=1",
            yes_count=1,
            no_count=1,
        )
        db.add(event)
        db.flush()
        db.add_all(
            [
                schema.VoteRecord(
                    vote_event_id=event.id,
                    legislator_id=legislators[0].id,
                    vote_value=schema.VoteValue.yes,
                ),
                schema.VoteRecord(
                    vote_event_id=event.id,
                    legislator_id=legislators[1].id,
                    vote_value=schema.VoteValue.no,
                ),
            ]
        )
        db.commit()
        event_id = str(event.id)

    try:
        detail_response = client.get(
            "/api/v1/bills/94-2025-SF1832",
            params={
                "include": "all_sponsors,actions,versions,topics,ai_analysis,progress"
            },
        )
        assert detail_response.status_code == 200
        detail = detail_response.json()["data"]
        # The full include set is still served after dropping the vote-tree load.
        assert isinstance(detail["all_sponsors"], list) and detail["all_sponsors"]
        assert isinstance(detail["actions"], list) and detail["actions"]
        assert isinstance(detail["versions"], list) and detail["versions"]
        assert detail["ai_analysis"]
        # The detail payload deliberately carries no vote data.
        assert "votes" not in detail

        # The separate votes endpoint still eager-loads and serves the roll call.
        votes_response = client.get("/api/v1/bills/94-2025-SF1832/votes")
        assert votes_response.status_code == 200
        roll = next(v for v in votes_response.json()["data"] if v["id"] == event_id)
        assert len(roll["records"]) == 2
        # Chamber is served from vote_event.chamber_id (SF1832 is a Senate bill),
        # so the Votes tab can label the roll and normalize honorifics without
        # inferring chamber from the tally total.
        assert roll["chamber"] == "senate"
    finally:
        with Session(get_engine()) as db:
            db.execute(
                delete(schema.VoteRecord).where(
                    schema.VoteRecord.vote_event_id == event_id
                )
            )
            db.delete(db.get(schema.VoteEvent, event_id))
            db.commit()


def test_bill_detail_serves_companion_bill(client):
    """#293: when a bill is linked to its House/Senate companion, the detail
    payload serves companion {id, code, status}. `id` is the companion's bill
    key, so the companion is URL-addressable at /bills/{id} (grounded-answers
    rule 5). An unlinked bill omits the field entirely."""
    schema = load_schema()
    with Session(get_engine()) as db:
        bill = db.scalar(
            select(schema.Bill).where(schema.Bill.bill_key == "94-2025-SF1832")
        )
        companion = db.scalar(
            select(schema.Bill).where(schema.Bill.bill_key == "94-2025-SF2483")
        )
        bill.companion_bill_id = companion.id
        companion.companion_bill_id = bill.id
        db.commit()
        companion_key, companion_code = (
            companion.bill_key,
            (f"{companion.file_type} {companion.file_number}"),
        )
    try:
        detail = client.get("/api/v1/bills/94-2025-SF1832").json()["data"]
        assert detail["companion"]["id"] == companion_key
        assert detail["companion"]["code"] == companion_code
        assert "status" in detail["companion"]
        # The companion id is URL-addressable to its own bill detail page, and
        # the link is served symmetrically from the companion's side too.
        companion_detail = client.get(f"/api/v1/bills/{companion_key}")
        assert companion_detail.status_code == 200
        assert companion_detail.json()["data"]["companion"]["id"] == "94-2025-SF1832"
    finally:
        with Session(get_engine()) as db:
            for key in ("94-2025-SF1832", "94-2025-SF2483"):
                row = db.scalar(select(schema.Bill).where(schema.Bill.bill_key == key))
                row.companion_bill_id = None
            db.commit()


def test_bill_detail_resolves_cross_reference_actions_to_linkable_bills(client):
    """#745: a "See also" action names another bill in plain text, and only the
    server can turn that file number into a bill_key. The detail payload resolves
    it to {code, id} so the Actions timeline can link it — same shape and same
    URL-addressability contract as `companion` (grounded-answers rule 5).

    #757 adds the two facts we already hold about that target — its plain-language
    `title` and its `status_key` — so the row can say what the other bill is and
    where it got to. Both come from the TARGET's own record; nothing in the payload
    describes how the two bills relate, because the source row never says.

    The three things it must NOT do are the point of the test: never resolve a
    reference qualified by another session (it would land on the unrelated
    regular-session bill sharing that number — a confidently wrong link, #746),
    never link a bill to itself, and never emit the field at all on a row that
    resolves to nothing (so the timeline renders plain text, as it does today)."""
    schema = load_schema()
    target_key = "94-2025-SF2483"
    with Session(get_engine()) as db:
        bill = db.scalar(
            select(schema.Bill).where(schema.Bill.bill_key == "94-2025-SF1832")
        )
        target = db.scalar(
            select(schema.Bill).where(schema.Bill.bill_key == target_key)
        )
        target_code = f"{target.file_type} {target.file_number}"
        raw = f"{target.file_type}{target.file_number}"
        # What the payload must echo back about the target, read from the target's
        # own record — never from the pointer row that names it (#757). The sample
        # target starts with no short title, which is the case the assertions below
        # check first: a fact we do not hold is omitted, not invented.
        target_status_key = target.status_key
        target_enrichment_id = current_bill_summary_enrichment(target.enrichments).id
        base = 9700
        db.add_all(
            [
                # Resolvable: names a file in this bill's own session.
                schema.BillAction(
                    bill_id=bill.id,
                    chamber_id=bill.chamber_id,
                    action_number=base,
                    action_text="See",
                    action_description=raw,
                ),
                # Another session, naming a file that session does not contain.
                # Must stay unresolved even though the regular session DOES hold a
                # bill with this exact number: since #797 the row is resolved
                # against the special session it names, finds nothing there, and
                # declines rather than falling back to the citing bill's session.
                schema.BillAction(
                    bill_id=bill.id,
                    chamber_id=bill.chamber_id,
                    action_number=base + 1,
                    action_text="See",
                    action_description=f"First Special Session, {raw}",
                ),
                # Points at the citing bill itself — a link to the page you are on.
                schema.BillAction(
                    bill_id=bill.id,
                    chamber_id=bill.chamber_id,
                    action_number=base + 2,
                    action_text="See",
                    action_description=f"{bill.file_type}{bill.file_number}",
                ),
                # No file number at all, just an enacted chapter and section.
                schema.BillAction(
                    bill_id=bill.id,
                    chamber_id=bill.chamber_id,
                    action_number=base + 3,
                    action_text="See Also",
                    action_description="Chapter 36, Article 4., Section 8.",
                ),
            ]
        )
        db.commit()
    try:
        actions = client.get(
            "/api/v1/bills/94-2025-SF1832", params={"include": "actions"}
        ).json()["data"]["actions"]
        by_number = {action["action_number"]: action for action in actions}

        # Resolved to the target's bill_key, with the code spaced the way the
        # timeline renders it, plus the target's own status. No `title`: this target
        # stores no short title, and a fact we do not hold is left out rather than
        # filled in with the statutory title or anything else (#757).
        assert by_number[base]["cross_references"] == [
            {"code": target_code, "id": target_key, "status_key": target_status_key}
        ]
        # And that id really is addressable, which is the whole reason to serve it.
        assert client.get(f"/api/v1/bills/{target_key}").status_code == 200

        # The three that must resolve to nothing omit the field entirely rather
        # than serving an empty list or a null.
        for offset in (1, 2, 3):
            assert "cross_references" not in by_number[base + offset]

        # An ordinary action is untouched — this field is only ever added.
        ordinary = [
            action
            for number, action in by_number.items()
            if number < base and "cross_references" in action
        ]
        assert ordinary == []

        # Give the target the short title production stores for all 87 resolvable
        # targets, and the pointer row now carries it — read from the TARGET's own
        # enrichment, so the row can say what the other bill is.
        with Session(get_engine()) as db:
            enrichment = db.get(schema.AIEnrichment, target_enrichment_id)
            enrichment.content_json = {
                **enrichment.content_json,
                "short_title": "Agriculture and Broadband Development Budget Bill",
            }
            db.commit()
        relinked = client.get(
            "/api/v1/bills/94-2025-SF1832", params={"include": "actions"}
        ).json()["data"]["actions"]
        assert next(
            action["cross_references"]
            for action in relinked
            if action["action_number"] == base
        ) == [
            {
                "code": target_code,
                "id": target_key,
                "title": "Agriculture and Broadband Development Budget Bill",
                "status_key": target_status_key,
            }
        ]
    finally:
        with Session(get_engine()) as db:
            db.execute(
                delete(schema.BillAction).where(schema.BillAction.action_number >= base)
            )
            enrichment = db.get(schema.AIEnrichment, target_enrichment_id)
            enrichment.content_json = {
                key: value
                for key, value in enrichment.content_json.items()
                if key != "short_title"
            }
            db.commit()


def test_cross_reference_naming_a_session_resolves_to_that_session(client):
    """#797: "First Special Session, HF 5" links to the SPECIAL HF 5, never the other.

    This is the case the guard in #745 was built around and deliberately declined to
    handle: a Legislature renumbers its special-session files from 1, so HF 5 names a
    regular-session tax bill *and* the special session's K-12 education finance bill.
    Resolving the row inside the citing bill's own session would land a reader on the
    tax bill — plausible, cited, and wrong. Now that #746 put the special session in
    the corpus, the row resolves against the session it names.

    The assertions check *which* bill was linked, not merely that something was, since
    a wrong link and a right one are both "a link". The fixture pair is seeded by
    ``seed_special_session_collision`` in ``scripts/load_sample_data.py``.
    """
    schema = load_schema()
    base = 9800
    with Session(get_engine()) as db:
        bill = db.scalar(
            select(schema.Bill).where(schema.Bill.bill_key == "94-2025-SF1832")
        )
        db.add_all(
            [
                # Names the special session, which holds an HF 5.
                schema.BillAction(
                    bill_id=bill.id,
                    chamber_id=bill.chamber_id,
                    action_number=base,
                    action_text="See",
                    action_description="First Special Session, HF5",
                ),
                # No session named, so the citing bill's own session applies and
                # this must still find the REGULAR HF 5 exactly as before.
                schema.BillAction(
                    bill_id=bill.id,
                    chamber_id=bill.chamber_id,
                    action_number=base + 1,
                    action_text="See",
                    action_description="HF5",
                ),
                # The fuller form the source also uses, with a year and a chapter.
                schema.BillAction(
                    bill_id=bill.id,
                    chamber_id=bill.chamber_id,
                    action_number=base + 2,
                    action_text="See",
                    action_description=(
                        "2025 1st Special Session HF5, Chapter 9, Article 2., "
                        "Section 6."
                    ),
                ),
                # One row naming files in two different sessions (10 production rows
                # name 2+ files). HF 5 resolves in the special session; HF 719 has no
                # special-session counterpart, so it stays plain text rather than
                # resolving to the regular-session bill of that number.
                schema.BillAction(
                    bill_id=bill.id,
                    chamber_id=bill.chamber_id,
                    action_number=base + 3,
                    action_text="See",
                    action_description="First Special Session, HF5; HF719",
                ),
                # A session we hold no row for. Unmappable, so it stays text — the
                # refuse-on-doubt default, not an error.
                schema.BillAction(
                    bill_id=bill.id,
                    chamber_id=bill.chamber_id,
                    action_number=base + 4,
                    action_text="See",
                    action_description="Fourth Special Session, HF5",
                ),
            ]
        )
        db.commit()
    try:
        actions = client.get(
            "/api/v1/bills/94-2025-SF1832", params={"include": "actions"}
        ).json()["data"]["actions"]
        by_number = {action["action_number"]: action for action in actions}

        # The headline: the named session wins, and it is the special-session bill.
        assert by_number[base]["cross_references"] == [
            {
                "code": "HF 5",
                "id": "94-2025s1-HF5",
                # The fixture bill carries no actions, so the status trigger leaves
                # it at the first stage. Asserted rather than omitted so the payload
                # shape stays pinned alongside the id.
                "status_key": "proposed",
            }
        ]
        # An unqualified reference is unchanged — still the citing bill's own session.
        assert by_number[base + 1]["cross_references"][0]["id"] == "94-2025-HF5"
        # The year-and-chapter form resolves to the same special-session bill.
        assert by_number[base + 2]["cross_references"][0]["id"] == "94-2025s1-HF5"
        # Mixed row: one link, and it is the special-session HF 5. HF 719 is absent
        # rather than resolved into the regular session.
        assert by_number[base + 3]["cross_references"] == [
            {
                "code": "HF 5",
                "id": "94-2025s1-HF5",
                # The fixture bill carries no actions, so the status trigger leaves
                # it at the first stage. Asserted rather than omitted so the payload
                # shape stays pinned alongside the id.
                "status_key": "proposed",
            }
        ]
        # A session we cannot pin down serves no link at all, not an empty list.
        assert "cross_references" not in by_number[base + 4]

        # Every id served is genuinely addressable, which is the point of serving it.
        for number in (base, base + 1, base + 2, base + 3):
            for reference in by_number[number]["cross_references"]:
                assert client.get(f"/api/v1/bills/{reference['id']}").status_code == 200
    finally:
        with Session(get_engine()) as db:
            db.execute(
                delete(schema.BillAction).where(schema.BillAction.action_number >= base)
            )
            db.commit()


def test_bill_detail_serves_the_bills_own_session(client):
    """#746: the bill page labels itself with the session the bill belongs to. It used
    to read whichever session was flagged current, which is wrong for a special-session
    bill — those live in a session of their own, named for one year, not the biennium."""
    bills = client.get(
        "/api/v1/bills", params={"session": "94-2025-regular", "limit": 1}
    ).json()["data"]
    assert bills, "fixture must include at least one bill"
    detail = client.get(f"/api/v1/bills/{bills[0]['id']}").json()["data"]
    assert detail["session"]["slug"] == "94-2025-regular"
    assert detail["session"]["name"]
    assert detail["session"]["is_current"] is True


def test_bill_detail_serves_is_omnibus(client):
    """The detail payload exposes is_omnibus so the bill page can render the
    OMNIBUS tag — the list payload already did, but the detail one omitted it,
    so the tag never showed on the bill page (found in web QA, Jul 2026)."""
    omnibus = client.get(
        "/api/v1/bills",
        params={"session": "94-2025-regular", "omnibus": True, "limit": 1},
    ).json()["data"]
    assert omnibus, "fixture must include at least one omnibus bill"
    # The field is present on the detail payload (not just the list) and reflects
    # the record — an omnibus bill reads True, matching its list-payload value.
    omnibus_detail = client.get(f"/api/v1/bills/{omnibus[0]['id']}").json()["data"]
    assert omnibus_detail["is_omnibus"] is True


def test_display_summary_prefers_plain_language_and_ask_keeps_the_formal_one():
    """#766: the enrichment writes two summaries. Readers get the plain-language one
    (grounded-answers rule 9, which said so long before anything read it); the Ask
    router's bill-disambiguation step keeps the formal one, because that text is an
    LLM disambiguation aid whose specifics separate near-duplicate bills, and moving
    it would move an eval-gated path.

    The fallback is what makes this safe on older enrichments: a bill with no
    plain-language field still shows its formal summary rather than nothing."""
    from alethical.api.serializers import display_summary

    both = {
        "summary": "Prohibits landlords from discriminating based on housing choice vouchers.",
        "plain_language_summary": "Makes it illegal for landlords to refuse Section 8 vouchers.",
    }
    assert display_summary(both) == both["plain_language_summary"]

    # Older enrichment, or a generation that produced only the formal field.
    assert display_summary({"summary": both["summary"]}) == both["summary"], (
        "must fall back, or pre-#520 bills would display no summary at all"
    )

    # Blank/whitespace is not a value — fall through rather than serve an empty box.
    assert (
        display_summary({"plain_language_summary": "   ", "summary": both["summary"]})
        == (both["summary"])
    )
    assert display_summary({}) is None
    assert display_summary({"plain_language_summary": "", "summary": ""}) is None

    # The Ask router must NOT go through display_summary. Guard the actual source
    # line, so switching it later is a deliberate edit and not an accident.
    ask_source = (
        pathlib.Path(__file__).resolve().parents[1] / "api" / "routers" / "ask.py"
    ).read_text()
    resolve_body = ask_source.split("def _resolve_bill_by_content")[1].split("\ndef ")[
        0
    ]
    assert 'content.get("summary")' in resolve_body, (
        "the disambiguation catalog must read the FORMAL summary directly"
    )
    assert "display_summary" not in resolve_body, (
        "routing this through display_summary would move an eval-gated path (#766)"
    )


def test_bill_detail_exposes_normalized_ai_analysis_without_metadata(client):
    detail_response = client.get(
        "/api/v1/bills/94-2025-SF1832",
        params={"include": "ai_analysis,ai_summary"},
    )
    assert detail_response.status_code == 200
    detail_payload = detail_response.json()["data"]

    assert detail_payload["ai_analysis"] == {
        # The plain-language headline every surface shows in place of the official
        # legal title. Also copied onto ``bill.short_title`` by a trigger so
        # keyword search can match it (#1456).
        "short_title": "Statewide Jobs and Worker Training Budget",
        "summary": (
            "SF 1832 is an omnibus jobs, labor, and economic development package. "
            "It combines agency appropriations with policy changes for workforce programs, "
            "business development, labor standards, tourism, and worker safety."
        ),
        "key_points": [
            "Funds workforce, labor, tourism, and economic development agencies for the biennium.",
            "Updates grant and loan programs for small businesses, redevelopment, child care capacity, and job training.",
            "Changes labor and worker safety rules, including underground telecommunications installer certification.",
            "Requires reports and makes technical corrections across jobs and economic development statutes.",
        ],
        # Canonical issues (issue_taxonomy): "workforce development" → Labor &
        # Employment, "economic development" → Economic Development, and the
        # unmapped "labor policy" falls through Title-Cased.
        "policy_areas": [
            "Labor & Employment",
            "Economic Development",
            "Labor Policy",
        ],
        # No key_point_citations in this fixture's content_json → no per-point
        # citations (#377). Populated only after the corpus is re-enriched.
        "citations": [],
        # No question_prompts in this fixture → empty, so the frontend falls
        # back to its generic Ask chips (#550).
        "question_prompts": [],
    }
    assert "confidence" not in detail_payload["ai_analysis"]
    assert "truncated_source" not in detail_payload["ai_analysis"]
    assert detail_payload["ai_summary"]["confidence"] == "high"
    assert detail_payload["ai_summary"]["truncated_source"] is False


def test_bill_detail_serves_a_bill_that_has_no_ai_enrichment_yet(client):
    """A bill we carry but have not enriched yet serves 200 with a null analysis.

    Enrichment is a separate paid step that always lags ingestion, so unenriched
    bills are a normal state, not an error. This route used to raise 404 when
    ``include`` asked for ``ai_analysis`` and none existed (#44) — invisible while
    every bill happened to be enriched, and then very visible the moment the 2025
    first special session landed (#746): all 46 of its bills were the only
    unenriched rows in production, the frontend requests ``ai_analysis`` on every
    bill page, and so every one of them rendered "We couldn't find that bill" for a
    bill the API itself served fine without the include. A missing summary must
    degrade to a page without a summary, never to a claim that we don't carry it.

    ``94-2025-HF9901`` is the fixture bill seeded with no enrichment
    (``scripts/load_sample_data.py``, ``seed_bill_without_rag_chunks``).
    """
    response = client.get(
        "/api/v1/bills/94-2025-HF9901",
        params={"include": "ai_analysis,ai_summary"},
    )

    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["id"] == "94-2025-HF9901"
    # The route drops every null field from the payload, so "no enrichment" reads
    # as the keys being absent rather than present-and-null. The frontend already
    # types both as optional and maps a missing one to null, so an absent key and a
    # null key are the same thing to it.
    assert "ai_analysis" not in payload
    assert "ai_summary" not in payload
    # The rest of the bill still serves normally — only the generated fields drop
    # out, so nothing else on the page loses its data.
    assert payload["title"] == "No chunks test bill"


def test_bill_detail_serves_question_prompts_with_fallback(client):
    """The bill page's Ask card sources its chips from ai_analysis.question_prompts
    (#550, grounded-answers rule 2): a re-enriched bill serves its generated
    questions, while a bill without them serves an empty list so the frontend
    falls back to its safe generic chips. The chips are the display text only —
    the frontend scopes them to the bill before hitting /ask."""
    # SF2483's fixture carries question_prompts → served verbatim.
    enriched = client.get(
        "/api/v1/bills/94-2025-SF2483", params={"include": "ai_analysis"}
    )
    assert enriched.status_code == 200
    assert enriched.json()["data"]["ai_analysis"]["question_prompts"] == [
        "How is student financial aid changing?",
        "What must colleges report under this bill?",
        "How does the sexual misconduct grievance process change?",
        "Which institutions does the oversight apply to?",
    ]

    # SF1832's fixture has no question_prompts → empty list (generic fallback).
    plain = client.get(
        "/api/v1/bills/94-2025-SF1832", params={"include": "ai_analysis"}
    )
    assert plain.status_code == 200
    assert plain.json()["data"]["ai_analysis"]["question_prompts"] == []


def test_legislator_directory_profile_search_and_lookup_cover_user_story(client):
    directory_response = client.get(
        "/api/v1/legislators", params={"session": "94-2025-regular"}
    )
    assert directory_response.status_code == 200
    directory_payload = directory_response.json()
    assert len(directory_payload["data"]) >= 2
    first_legislator = directory_payload["data"][0]
    assert first_legislator["id"]
    assert first_legislator["current_service"]["district"]["code"]
    assert not first_legislator["current_service"]["district"]["code"].endswith(
        "-unknown"
    )

    legislator_id = first_legislator["id"]
    profile_response = client.get(
        f"/api/v1/legislators/{legislator_id}",
        params={
            "session": "94-2025-regular",
            "include": "current_service,committees,stats",
        },
    )
    assert profile_response.status_code == 200
    profile_payload = profile_response.json()["data"]
    assert profile_payload["id"] == legislator_id
    assert "current_service" in profile_payload

    bills_response = client.get(
        f"/api/v1/legislators/{legislator_id}/bills",
        params={"session": "94-2025-regular"},
    )
    assert bills_response.status_code == 200
    assert isinstance(bills_response.json()["data"], list)

    # Readable-slug URLs resolve the same profile as the UUID (SEO-friendly
    # /legislators/{slug}); old UUID links keep working, so both forms 200 and
    # every sub-endpoint accepts the slug too.
    slug = first_legislator["slug"]
    assert slug and slug != legislator_id
    by_slug = client.get(
        f"/api/v1/legislators/{slug}",
        params={"session": "94-2025-regular", "include": "current_service"},
    )
    assert by_slug.status_code == 200
    assert by_slug.json()["data"]["id"] == legislator_id
    assert (
        client.get(
            f"/api/v1/legislators/{slug}/bills", params={"session": "94-2025-regular"}
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/legislators/{slug}/votes", params={"session": "94-2025-regular"}
        ).status_code
        == 200
    )

    search_response = client.get(
        "/api/v1/search", params={"q": "jobs", "types": "bills,legislators"}
    )
    assert search_response.status_code == 200
    search_payload = search_response.json()["data"]
    assert "bills" in search_payload
    assert "legislators" in search_payload
    assert search_payload["bills"]
    assert all(bill["id"].startswith("94-2025-") for bill in search_payload["bills"])

    # The multi-type /search resolves a bill number too — prefixed or bare — so a
    # user typing just "1832" finds SF1832 without knowing the SF prefix (#134).
    for number_query in ("SF 1832", "1832"):
        number_search = client.get(
            "/api/v1/search", params={"q": number_query, "types": "bills"}
        )
        assert number_search.status_code == 200
        found = [b["id"] for b in number_search.json()["data"]["bills"]]
        assert "94-2025-SF1832" in found, number_query

    lookup_response = client.post(
        "/api/v1/representative-lookups",
        json={"address_text": "75 Rev Dr Martin Luther King Jr Blvd, Saint Paul, MN"},
    )
    assert lookup_response.status_code == 200
    lookup_payload = lookup_response.json()["data"]
    assert lookup_payload["resolved_place"]["state_code"] == "MN"
    assert lookup_payload["resolved_place"]["matched_address"]
    assert lookup_payload["resolved_place"]["house_district"] == "51A"
    assert lookup_payload["resolved_place"]["senate_district"] == "35"
    assert lookup_payload["house_legislator"] is not None
    assert lookup_payload["senate_legislator"] is not None


def test_bill_search_matches_inflected_word_roots(client):
    """Root-word keyword matching (#571): a search whose word shares a root with
    the bill text resolves, even when neither is a substring of the other,
    mirroring the reported "plumbing" → "plumbers" failure. SF 1832's title says
    "...jobs; establishing a biennial..."; searching "establishes" (root
    "establish") must find it even though raw ``ILIKE %establishes%`` — the old
    behavior — matches nothing (neither string is a substring of the other)."""
    session = {"session": "94-2025-regular"}

    roots = client.get("/api/v1/bills", params={**session, "q": "establishes"})
    assert roots.status_code == 200
    assert 1832 in [b["file_number"] for b in roots.json()["data"]]

    # Words match order-independently: the title has "jobs" before
    # "establishing", so the reversed "establishing jobs" — which the old
    # contiguous-substring match missed — still resolves.
    multi = client.get("/api/v1/bills", params={**session, "q": "establishing jobs"})
    assert multi.status_code == 200
    assert 1832 in [b["file_number"] for b in multi.json()["data"]]

    # The multi-type /search endpoint uses the same normalization.
    combined = client.get(
        "/api/v1/search", params={"q": "establishes", "types": "bills"}
    )
    assert combined.status_code == 200
    assert 1832 in [b["file_number"] for b in combined.json()["data"]["bills"]]


def test_bill_search_finds_a_bill_by_the_headline_its_card_displays(client):
    """Search matches the plain-language headline a reader can actually see
    (#1456), not only the bill's official legal title.

    The reported failure, on production: searching the exact words on SF 3458's
    card — "Repeal of Political Contribution Refund Program" — returned nothing,
    because search read only ``bill.title`` and ``bill.description`` while every
    surface *displays* the AI-written ``short_title``. SF 1832's fixture headline
    is "Statewide Jobs and Worker Training Budget"; "Statewide" and "Training"
    appear in neither its official title nor its description, so each assertion
    below returned zero results before the headline became searchable."""
    session = {"session": "94-2025-regular"}

    headline = client.get(
        "/api/v1/bills",
        params={**session, "q": "Statewide Jobs and Worker Training Budget"},
    )
    assert headline.status_code == 200
    assert 1832 in [b["file_number"] for b in headline.json()["data"]]

    # One word that exists only in the headline is enough, and it ranks the bill
    # first: a headline match is as strong a subject signal as a legal-title one.
    single = client.get("/api/v1/bills", params={**session, "q": "Statewide"})
    assert single.status_code == 200
    single_numbers = [b["file_number"] for b in single.json()["data"]]
    assert single_numbers and single_numbers[0] == 1832

    # Filler words no longer gate the match. "with" appears nowhere in SF 1832's
    # title, description or headline, so requiring it dropped the bill entirely.
    filler = client.get(
        "/api/v1/bills", params={**session, "q": "jobs budget with worker training"}
    )
    assert filler.status_code == 200
    assert 1832 in [b["file_number"] for b in filler.json()["data"]]

    # The multi-type /search typeahead matches the same text, so a bill cannot be
    # findable in one search box and invisible in the other.
    combined = client.get(
        "/api/v1/search", params={"q": "Statewide Training", "types": "bills"}
    )
    assert combined.status_code == 200
    assert 1832 in [b["file_number"] for b in combined.json()["data"]["bills"]]


def test_bill_search_tolerates_typos_and_ranks_by_relevance(client):
    """Fuzzy trigram matching + relevance ranking (#573). A misspelled query still
    resolves via the pg_trgm ``%>`` word-similarity branch, and the closest match
    is ordered first. SF 1832's title says "...establishing a biennial..."; the
    typo "establishng" (a dropped letter) has word_similarity ~0.75 > the 0.6
    threshold, so it matches even though no substring or stemmed root does — the
    core "don't return 0 results for a typo" win."""
    session = {"session": "94-2025-regular"}

    typo = client.get("/api/v1/bills", params={**session, "q": "establishng"})
    assert typo.status_code == 200
    assert 1832 in [b["file_number"] for b in typo.json()["data"]]

    # A word too dissimilar to anything (no shared trigrams) still returns
    # nothing — fuzzy matching broadens recall without matching everything.
    noise = client.get("/api/v1/bills", params={**session, "q": "zebraquux"})
    assert noise.status_code == 200
    assert noise.json()["data"] == []

    # Relevance ranking: "higher education" is SF 2483's exact subject, so it
    # ranks first ahead of any weaker fuzzy match on the same query.
    ranked = client.get("/api/v1/bills", params={**session, "q": "higher education"})
    assert ranked.status_code == 200
    ranked_numbers = [b["file_number"] for b in ranked.json()["data"]]
    assert ranked_numbers and ranked_numbers[0] == 2483

    # Fuzzy matching reaches /search too.
    combined = client.get(
        "/api/v1/search", params={"q": "establishng", "types": "bills"}
    )
    assert combined.status_code == 200
    assert 1832 in [b["file_number"] for b in combined.json()["data"]["bills"]]


def test_legislator_detail_returns_ordered_service_history(client):
    """The detail endpoint exposes the full ordered Legislative Service history
    (issue #486), not just current_service: one chamber-qualified election line
    per tenure in chronological order, with the term counting the current
    chamber alone. The sample data seeds a multi-chamber (House → Senate) member
    and a single-chamber House member.

    Each member is addressed by the slug `scripts/load_sample_data.py` gives it,
    rather than searched for in the directory listing (#1491, #1490). That
    listing defaults to `limit=20` ordered by `sort_name`, so the two members
    this test is about fall off the first page as soon as the database holds 20
    legislators sorting ahead of them -- and then the test failed for good, with
    a message that reads like a real regression in a feature nobody touched.
    """

    def service_history(slug: str) -> dict:
        payload = client.get(
            f"/api/v1/legislators/{slug}",
            params={"session": "94-2025-regular", "include": "service_history"},
        ).json()["data"]
        assert "service_history" in payload, f"expected service history for {slug}"
        return payload["service_history"]

    # ingest_election_history() in scripts/load_sample_data.py: the Senate member
    # gets the House → Senate history, the House member a single tenure.
    house_then_senate = service_history("senator-jim-abeler")
    only_house = service_history("rep-michael-howard")

    assert len(house_then_senate["periods"]) == 2, "expected a multi-chamber member"
    assert len(only_house["periods"]) == 1, "expected a single-chamber member"

    assert [p["chamber"] for p in house_then_senate["periods"]] == ["house", "senate"]
    house_period, senate_period = house_then_senate["periods"]
    assert house_period["initial_year"] == 2012
    assert house_period["reelection_years"] == [2014, 2016, 2018, 2020]
    assert senate_period["initial_year"] == 2022
    assert senate_period["reelection_years"] == []
    # Term counts the current (Senate) chamber only — the House terms are not
    # summed in.
    assert house_then_senate["term"] == 1

    assert only_house["periods"][0]["chamber"] == "house"
    assert only_house["term"] == 2


def test_legislator_list_includes_current_committee_names(client):
    """The /legislators list item carries current committee names (#296) so the
    directory card can show committee chips without a per-row detail fetch."""
    schema = load_schema()
    directory = client.get(
        "/api/v1/legislators", params={"session": "94-2025-regular"}
    ).json()["data"]
    legislator_id = directory[0]["id"]

    with Session(get_engine()) as db:
        service = db.scalar(
            select(schema.LegislatorServicePeriod).where(
                schema.LegislatorServicePeriod.legislator_id == legislator_id,
                schema.LegislatorServicePeriod.is_current.is_(True),
            )
        )
        committee = schema.Committee(
            session_id=service.session_id,
            chamber_id=service.chamber_id,
            name="Test Committee on Roster Chips",
        )
        db.add(committee)
        db.flush()
        membership = schema.CommitteeMembership(
            committee_id=committee.id,
            legislator_id=legislator_id,
            is_current=True,
        )
        db.add(membership)
        db.commit()
        committee_id, membership_id = committee.id, membership.id

    try:
        item = next(
            leg
            for leg in client.get(
                "/api/v1/legislators", params={"session": "94-2025-regular"}
            ).json()["data"]
            if leg["id"] == legislator_id
        )
        names = [c["name"] for c in item.get("committees", [])]
        assert "Test Committee on Roster Chips" in names
    finally:
        with Session(get_engine()) as db:
            db.delete(db.get(schema.CommitteeMembership, membership_id))
            db.delete(db.get(schema.Committee, committee_id))
            db.commit()


def test_bill_votes_returns_per_member_records_summing_to_the_tally(client):
    """GET /bills/{id}/votes serves per-member VoteRecords (#83) whose yes/no
    counts sum exactly to the roll's recorded tally, plus occurred_at and
    official_url. This is the grid's honesty contract (grounded-answers rule 3):
    the party-grouped attribution renders only because these records join
    reliably to legislators and add up to the tally."""
    schema = load_schema()
    from datetime import datetime, timezone

    with Session(get_engine()) as db:
        bill = db.scalar(
            select(schema.Bill).where(schema.Bill.bill_key == "94-2025-SF1832")
        )
        legislators = db.scalars(select(schema.Legislator).limit(3)).all()
        assert len(legislators) == 3, "seed must provide at least 3 legislators"

        event = schema.VoteEvent(
            bill_id=bill.id,
            chamber_id=bill.chamber_id,
            motion_text="Third reading, final passage",
            result_text="Passed",
            occurred_at=datetime(2025, 5, 30, tzinfo=timezone.utc),
            official_url="https://www.senate.mn/journals/example.pdf#page=1",
            yes_count=2,
            no_count=1,
        )
        db.add(event)
        db.flush()
        db.add_all(
            [
                schema.VoteRecord(
                    vote_event_id=event.id,
                    legislator_id=legislators[0].id,
                    vote_value=schema.VoteValue.yes,
                ),
                schema.VoteRecord(
                    vote_event_id=event.id,
                    legislator_id=legislators[1].id,
                    vote_value=schema.VoteValue.yes,
                ),
                schema.VoteRecord(
                    vote_event_id=event.id,
                    legislator_id=legislators[2].id,
                    vote_value=schema.VoteValue.no,
                ),
            ]
        )
        yes_voter_id = str(legislators[0].id)
        db.commit()
        event_id = str(event.id)

    try:
        response = client.get("/api/v1/bills/94-2025-SF1832/votes")
        assert response.status_code == 200
        roll = next(v for v in response.json()["data"] if v["id"] == event_id)

        assert roll["occurred_at"] is not None
        assert (
            roll["official_url"] == "https://www.senate.mn/journals/example.pdf#page=1"
        )
        assert roll["absent_count"] == 0

        records = roll["records"]
        assert len(records) == 3
        assert all(r["legislator_id"] and r["vote_value"] for r in records)

        rec_yes = sum(1 for r in records if r["vote_value"] == "yes")
        rec_no = sum(1 for r in records if r["vote_value"] == "no")
        # The per-member split must reconstruct the recorded tally exactly.
        assert rec_yes == roll["yes_count"] == 2
        assert rec_no == roll["no_count"] == 1
        assert rec_yes + rec_no == roll["yes_count"] + roll["no_count"]

        member_response = client.get(
            f"/api/v1/legislators/{yes_voter_id}/votes",
            params={"session": "94-2025-regular", "limit": 1},
        )
        assert member_response.status_code == 200
        member_vote = member_response.json()["data"][0]
        assert member_vote == {
            "id": member_vote["id"],
            "vote_value": "yes",
            "vote_event_id": event_id,
            "bill_id": "94-2025-SF1832",
            "bill_code": "SF 1832",
            "occurred_at": "2025-05-30T00:00:00Z",
            "chamber": "senate",
        }
    finally:
        with Session(get_engine()) as db:
            for record in db.scalars(
                select(schema.VoteRecord).where(
                    schema.VoteRecord.vote_event_id == event_id
                )
            ).all():
                db.delete(record)
            db.delete(db.get(schema.VoteEvent, event_id))
            db.commit()


def test_bill_votes_records_carry_legislator_name_and_party(client):
    """Each /votes record carries the voter's full_name and vote-period party
    (#435 fidelity), resolved batched across the whole roll. Party is served raw
    ('DFL'/'R'); legislator_name is the Legislator.full_name."""
    schema = load_schema()
    from datetime import datetime, timezone

    created: dict[str, object] = {}
    try:
        with Session(get_engine()) as db:
            bill = db.scalar(
                select(schema.Bill).where(schema.Bill.bill_key == "94-2025-SF1832")
            )
            session_row = db.scalar(
                select(schema.LegislativeSession).where(
                    schema.LegislativeSession.slug == "94-2025-regular"
                )
            )
            chamber = db.scalar(
                select(schema.Chamber).where(schema.Chamber.slug == "senate")
            )
            assert bill and session_row and chamber

            district = schema.District(
                jurisdiction_id=chamber.jurisdiction_id,
                chamber_id=chamber.id,
                code="VOTE-PARTY-TEST",
                label="District Vote Party Test",
            )
            db.add(district)
            db.flush()
            voter = schema.Legislator(
                jurisdiction_id=chamber.jurisdiction_id,
                slug="vote-party-test-member",
                external_key="vote-party-test-member",
                full_name="Votia Partytest",
                sort_name="Partytest, Votia",
            )
            db.add(voter)
            db.flush()
            db.add(
                schema.LegislatorServicePeriod(
                    legislator_id=voter.id,
                    session_id=session_row.id,
                    chamber_id=chamber.id,
                    district_id=district.id,
                    party="DFL",
                    is_current=True,
                )
            )
            event = schema.VoteEvent(
                bill_id=bill.id,
                chamber_id=chamber.id,
                motion_text="Third reading, final passage",
                result_text="Passed",
                occurred_at=datetime(2025, 5, 30, tzinfo=timezone.utc),
                yes_count=1,
                no_count=0,
            )
            db.add(event)
            db.flush()
            db.add(
                schema.VoteRecord(
                    vote_event_id=event.id,
                    legislator_id=voter.id,
                    vote_value=schema.VoteValue.yes,
                )
            )
            db.commit()
            created = {
                "event": event.id,
                "voter": voter.id,
                "district": district.id,
            }

        response = client.get("/api/v1/bills/94-2025-SF1832/votes")
        assert response.status_code == 200
        roll = next(
            v for v in response.json()["data"] if v["id"] == str(created["event"])
        )
        record = next(
            r for r in roll["records"] if r["legislator_id"] == str(created["voter"])
        )
        # Additive fields (#435 kept legislator_id + vote_value).
        assert record["vote_value"] == "yes"
        assert record["legislator_name"] == "Votia Partytest"
        assert record["party"] == "DFL"
        # Slug rides on each record so the member chip links to /legislators/{slug}.
        assert record["slug"] == "vote-party-test-member"
    finally:
        with Session(get_engine()) as db:
            if created:
                for rec in db.scalars(
                    select(schema.VoteRecord).where(
                        schema.VoteRecord.vote_event_id == created["event"]
                    )
                ).all():
                    db.delete(rec)
                db.delete(db.get(schema.VoteEvent, created["event"]))
                for sp in db.scalars(
                    select(schema.LegislatorServicePeriod).where(
                        schema.LegislatorServicePeriod.legislator_id == created["voter"]
                    )
                ).all():
                    db.delete(sp)
                db.delete(db.get(schema.Legislator, created["voter"]))
                db.delete(db.get(schema.District, created["district"]))
                db.commit()


def test_member_party_uses_the_votes_legislature_not_a_newer_session(client):
    """An older roll call keeps that Legislature's held party without current evidence."""
    schema = load_schema()
    from datetime import datetime, timezone

    from types import SimpleNamespace
    from alethical.api.routers.public import party_at_vote

    created: dict[str, object] = {}
    try:
        with Session(get_engine()) as db:
            chamber = db.scalar(
                select(schema.Chamber).where(schema.Chamber.slug == "senate")
            )
            assert chamber
            older = schema.LegislativeSession(
                jurisdiction_id=chamber.jurisdiction_id,
                slug="party-order-older",
                session_number=9101,
                session_type=schema.SessionType.regular,
                year_start=2021,
                year_end=2022,
                name="Party order older session",
                start_date=datetime(2021, 1, 5, tzinfo=timezone.utc),
                is_current=False,
            )
            newer = schema.LegislativeSession(
                jurisdiction_id=chamber.jurisdiction_id,
                slug="party-order-newer",
                session_number=9102,
                session_type=schema.SessionType.regular,
                year_start=2025,
                year_end=2026,
                name="Party order newer session",
                start_date=datetime(2025, 1, 14, tzinfo=timezone.utc),
                is_current=False,
            )
            db.add_all([older, newer])
            db.flush()
            district = schema.District(
                jurisdiction_id=chamber.jurisdiction_id,
                chamber_id=chamber.id,
                code="PARTY-ORDER-TEST",
                label="Party Order District",
            )
            db.add(district)
            db.flush()
            member = schema.Legislator(
                jurisdiction_id=chamber.jurisdiction_id,
                slug="party-order-member",
                external_key="party-order-member",
                full_name="Orderia Sessiontest",
                sort_name="Sessiontest, Orderia",
            )
            db.add(member)
            db.flush()
            # Both are held session records; no current flag may move an old
            # vote into the newer Legislature's party.
            db.add_all(
                [
                    schema.LegislatorServicePeriod(
                        legislator_id=member.id,
                        session_id=older.id,
                        chamber_id=chamber.id,
                        district_id=district.id,
                        party="R",
                        is_current=False,
                    ),
                    schema.LegislatorServicePeriod(
                        legislator_id=member.id,
                        session_id=newer.id,
                        chamber_id=chamber.id,
                        district_id=district.id,
                        party="DFL",
                        is_current=False,
                    ),
                ]
            )
            db.commit()
            created = {
                "member": member.id,
                "district": district.id,
                "older": older.id,
                "newer": newer.id,
            }

            event = SimpleNamespace(
                id="old-vote",
                chamber_id=chamber.id,
                occurred_at=datetime(2021, 5, 1, tzinfo=timezone.utc),
                records=[SimpleNamespace(legislator_id=member.id)],
            )
            result = party_at_vote(db, SimpleNamespace(session=older), [event])
            assert result[(event.id, member.id)] == "R"
    finally:
        with Session(get_engine()) as db:
            if created:
                for sp in db.scalars(
                    select(schema.LegislatorServicePeriod).where(
                        schema.LegislatorServicePeriod.legislator_id
                        == created["member"]
                    )
                ).all():
                    db.delete(sp)
                db.delete(db.get(schema.Legislator, created["member"]))
                db.delete(db.get(schema.District, created["district"]))
                db.delete(db.get(schema.LegislativeSession, created["older"]))
                db.delete(db.get(schema.LegislativeSession, created["newer"]))
                db.commit()


def test_member_party_withholds_ambiguous_undated_periods(client):
    """Sequence alone cannot date a party change within one Legislature."""
    schema = load_schema()

    from types import SimpleNamespace
    from alethical.api.routers.public import party_at_vote

    created: dict[str, object] = {}
    try:
        with Session(get_engine()) as db:
            chamber = db.scalar(
                select(schema.Chamber).where(schema.Chamber.slug == "senate")
            )
            session_row = db.scalar(
                select(schema.LegislativeSession).where(
                    schema.LegislativeSession.slug == "94-2025-regular"
                )
            )
            assert chamber and session_row
            district = schema.District(
                jurisdiction_id=chamber.jurisdiction_id,
                chamber_id=chamber.id,
                code="SEQ-TIEBREAK-TEST",
                label="Sequence Tiebreak District",
            )
            db.add(district)
            db.flush()
            member = schema.Legislator(
                jurisdiction_id=chamber.jurisdiction_id,
                slug="seq-tiebreak-member",
                external_key="seq-tiebreak-member",
                full_name="Sequa Tiebreak",
                sort_name="Tiebreak, Sequa",
            )
            db.add(member)
            db.flush()
            # The held periods disagree and have no personal dates. Picking
            # sequence 2 would invent when the member changed parties.
            db.add_all(
                [
                    schema.LegislatorServicePeriod(
                        legislator_id=member.id,
                        session_id=session_row.id,
                        chamber_id=chamber.id,
                        district_id=district.id,
                        period_sequence=1,
                        party="R",
                        is_current=False,
                    ),
                    schema.LegislatorServicePeriod(
                        legislator_id=member.id,
                        session_id=session_row.id,
                        chamber_id=chamber.id,
                        district_id=district.id,
                        period_sequence=2,
                        party="DFL",
                        is_current=False,
                    ),
                ]
            )
            db.commit()
            created = {"member": member.id, "district": district.id}

            event = SimpleNamespace(
                id="ambiguous-vote",
                chamber_id=chamber.id,
                occurred_at=datetime(2025, 5, 1, tzinfo=timezone.utc),
                records=[SimpleNamespace(legislator_id=member.id)],
            )
            result = party_at_vote(db, SimpleNamespace(session=session_row), [event])
            assert result[(event.id, member.id)] is None
    finally:
        with Session(get_engine()) as db:
            if created:
                for sp in db.scalars(
                    select(schema.LegislatorServicePeriod).where(
                        schema.LegislatorServicePeriod.legislator_id
                        == created["member"]
                    )
                ).all():
                    db.delete(sp)
                db.delete(db.get(schema.Legislator, created["member"]))
                db.delete(db.get(schema.District, created["district"]))
                db.commit()


def test_bill_detail_serves_sponsor_party_and_district(client):
    """chief_sponsors and all_sponsors carry the sponsor's real party + district
    (label). Since #302 merged the bill-author row into its roster row, the
    sponsor row is the single canonical row, so party/district come from its own
    current service period — never null / "-unknown"."""
    from sqlalchemy import delete

    schema = load_schema()

    created: dict[str, object] = {}
    try:
        with Session(get_engine()) as db:
            session_row = db.scalar(
                select(schema.LegislativeSession).where(
                    schema.LegislativeSession.slug == "94-2025-regular"
                )
            )
            chamber = db.scalar(
                select(schema.Chamber).where(schema.Chamber.slug == "senate")
            )
            bill = db.scalar(
                select(schema.Bill).where(schema.Bill.bill_key == "94-2025-SF1832")
            )
            assert session_row and chamber and bill

            real_district = schema.District(
                jurisdiction_id=chamber.jurisdiction_id,
                chamber_id=chamber.id,
                code="S999",
                label="District 51",
            )
            db.add(real_district)
            db.flush()
            canonical = schema.Legislator(
                jurisdiction_id=chamber.jurisdiction_id,
                slug="sponsor-resolve-canonical",
                external_key="https://www.senate.mn/members/profile/999123",
                full_name="Sponsoria Resolvia",
                sort_name="Resolvia, Sponsoria",
            )
            db.add(canonical)
            db.flush()
            db.add_all(
                [
                    schema.LegislatorServicePeriod(
                        legislator_id=canonical.id,
                        session_id=session_row.id,
                        chamber_id=chamber.id,
                        district_id=real_district.id,
                        party="DFL",
                        is_current=True,
                    ),
                    schema.Sponsorship(
                        bill_id=bill.id,
                        legislator_id=canonical.id,
                        role=schema.SponsorshipRole.chief_author,
                        source_order=99,
                        source_chamber="senate",
                    ),
                ]
            )
            db.commit()
            created = {
                "canonical": canonical.id,
                "real_district": real_district.id,
                "bill": bill.id,
            }

        response = client.get(
            "/api/v1/bills/94-2025-SF1832", params={"include": "all_sponsors"}
        )
        assert response.status_code == 200
        data = response.json()["data"]
        sponsor = next(
            s
            for s in data["all_sponsors"]
            if s["legislator_id"] == str(created["canonical"])
        )
        assert sponsor["party"] == "DFL"
        assert sponsor["district"] == "District 51"
        assert sponsor["district"] != "S999-unknown"
        # Same sponsor is chief here, so chief_sponsors carries it identically.
        chief = next(
            s
            for s in data["chief_sponsors"]
            if s["legislator_id"] == str(created["canonical"])
        )
        assert chief["party"] == "DFL"
        assert chief["district"] == "District 51"
    finally:
        with Session(get_engine()) as db:
            if created:
                leg_id = created["canonical"]
                db.execute(
                    delete(schema.Sponsorship).where(
                        schema.Sponsorship.legislator_id == leg_id
                    )
                )
                db.execute(
                    delete(schema.LegislatorServicePeriod).where(
                        schema.LegislatorServicePeriod.legislator_id == leg_id
                    )
                )
                db.execute(
                    delete(schema.Legislator).where(schema.Legislator.id == leg_id)
                )
                db.execute(
                    delete(schema.District).where(
                        schema.District.id == created["real_district"]
                    )
                )
                db.commit()


def test_representative_lookup_maps_service_district_codes_to_legislators(client):
    response = client.post(
        "/api/v1/representative-lookups",
        json={"address_text": "75 Rev Dr Martin Luther King Jr Blvd, Saint Paul, MN"},
    )

    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["resolved_place"]["house_district"] == "51A"
    assert payload["resolved_place"]["senate_district"] == "35"
    assert payload["house_legislator"]["current_service"]["district"]["code"] == "51A"
    assert payload["senate_legislator"]["current_service"]["district"]["code"] == "35"
    assert payload["status"] == "found"
    assert payload["resolved_place"]["congressional_district"] == "4"
    assert (
        payload["session"]["name"] == "94th Legislature (2025 - 2026) Regular Session"
    )
    assert payload["session"]["session_number"] == 94
    assert payload["session"]["year_start"] == 2025
    assert payload["session"]["year_end"] == 2026
    assert (
        "represented_city" not in payload["house_legislator"]["current_service"]
        or payload["house_legislator"]["current_service"]["represented_city"] is None
    )
    assert "service_history" in payload["house_legislator"]


def test_representative_lookup_reads_the_database_in_few_statements(client):
    from sqlalchemy import event

    from alethical.db.session import get_engine

    address = {"address_text": "75 Rev Dr Martin Luther King Jr Blvd, Saint Paul, MN"}
    client.post("/api/v1/representative-lookups", json=address)
    statements = []

    def before(conn, cursor, statement, *args):
        statements.append(statement)

    # Each statement is a round trip to the database server on every search.
    event.listen(get_engine(), "before_cursor_execute", before)
    try:
        response = client.post("/api/v1/representative-lookups", json=address)
    finally:
        event.remove(get_engine(), "before_cursor_execute", before)
    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["house_legislator"]["service_history"]["periods"]
    assert payload["senate_legislator"]["current_service"]["district"]["code"] == "35"
    assert len(statements) <= 9, statements


def test_representative_lookup_counts_authorship_in_the_named_legislature(client):
    schema = load_schema()
    address = {"address_text": "75 Rev Dr Martin Luther King Jr Blvd, Saint Paul, MN"}
    path = "/api/v1/representative-lookups"
    baseline = client.post(path, json=address).json()["data"]["house_legislator"]
    bill_key = "93-2023-HF9292"
    prior_slug = "93-2023-test-regular"
    added_sponsorships = []

    try:
        with Session(get_engine()) as db:
            member = db.scalar(
                select(schema.Legislator).where(
                    schema.Legislator.slug == baseline["slug"]
                )
            )
            special_bill = db.scalar(
                select(schema.Bill).where(schema.Bill.bill_key == "94-2025s1-HF5")
            )
            prior = schema.LegislativeSession(
                jurisdiction_id=member.jurisdiction_id,
                slug=prior_slug,
                session_number=93,
                session_type=schema.SessionType.regular,
                year_start=2023,
                year_end=2024,
                name="93rd Legislature",
                is_current=False,
            )
            db.add(prior)
            db.flush()
            prior_bill = schema.Bill(
                session_id=prior.id,
                chamber_id=special_bill.chamber_id,
                bill_key=bill_key,
                file_type="HF",
                file_number=9292,
                title="Prior session bill",
                official_url="https://example.test/93-2023-HF9292",
                is_omnibus=False,
            )
            db.add(prior_bill)
            db.flush()
            for bill in (special_bill, prior_bill):
                row = schema.Sponsorship(
                    bill_id=bill.id,
                    legislator_id=member.id,
                    role=schema.SponsorshipRole.chief_author,
                    source_order=1,
                    source_chamber="house",
                )
                db.add(row)
                db.flush()
                added_sponsorships.append(row.id)
            db.commit()

        response = client.post(path, json=address)
        assert response.status_code == 200, response.text
        stats = response.json()["data"]["house_legislator"]["stats"]
        assert stats["total_bill_count"] == baseline["stats"]["total_bill_count"] + 1
        assert stats["chief_bill_count"] == baseline["stats"]["chief_bill_count"] + 1

        directory_response = client.get(
            "/api/v1/legislators", params={"q": baseline["full_name"]}
        )
        assert directory_response.status_code == 200, directory_response.text
        member_row = next(
            row
            for row in directory_response.json()["data"]
            if row["slug"] == baseline["slug"]
        )
        assert (
            member_row["stats"]["total_bill_count"]
            == baseline["stats"]["total_bill_count"] + 2
        )
    finally:
        with Session(get_engine()) as db:
            db.execute(
                delete(schema.Sponsorship).where(
                    schema.Sponsorship.id.in_(added_sponsorships)
                )
            )
            db.execute(delete(schema.Bill).where(schema.Bill.bill_key == bill_key))
            db.execute(
                delete(schema.LegislativeSession).where(
                    schema.LegislativeSession.slug == prior_slug
                )
            )
            db.commit()


def test_representative_lookup_matches_single_digit_district_codes(client):
    schema = load_schema()
    from alethical.api.routers.public import district_for_match

    created_ids = []
    try:
        with Session(get_engine()) as db:
            house_chamber = db.scalar(
                select(schema.Chamber).where(schema.Chamber.slug == "house")
            )
            senate_chamber = db.scalar(
                select(schema.Chamber).where(schema.Chamber.slug == "senate")
            )
            assert house_chamber and senate_chamber

            for chamber, code in ((house_chamber, "04A"), (senate_chamber, "04")):
                district = schema.District(
                    jurisdiction_id=chamber.jurisdiction_id,
                    chamber_id=chamber.id,
                    code=code,
                    label=f"District {code}",
                )
                db.add(district)
                db.flush()
                created_ids.append(district.id)
            db.commit()

            house = district_for_match(
                db, DistrictMatch(chamber="house", district_code="4A")
            )
            senate = district_for_match(
                db, DistrictMatch(chamber="senate", district_code="4")
            )

            assert house is not None and house.code == "04A"
            assert senate is not None and senate.code == "04"
    finally:
        with Session(get_engine()) as db:
            db.execute(
                delete(schema.District).where(schema.District.id.in_(created_ids))
            )
            db.commit()


def test_representative_lookup_preserves_an_empty_committee_list(client, monkeypatch):
    monkeypatch.setattr(
        "alethical.api.routers.public.current_committee_assignments",
        lambda _db, _legislator_ids: {},
    )

    response = client.post(
        "/api/v1/representative-lookups",
        json={"address_text": "75 Rev Dr Martin Luther King Jr Blvd, Saint Paul, MN"},
    )

    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["house_legislator"]["committees"] == []
    assert payload["senate_legislator"]["committees"] == []


def test_representative_lookup_returns_address_choices_without_district_lookup(client):
    class ChoiceLookupService:
        def lookup(self, address_text: str):
            raise RepresentativeLookupChoices(
                [
                    GeocodedAddress(
                        address_text,
                        "350 5TH ST N, MINNEAPOLIS, MN",
                        44.99,
                        -93.27,
                        "MN",
                    ),
                    GeocodedAddress(
                        address_text,
                        "350 S 5TH ST, MINNEAPOLIS, MN",
                        44.97,
                        -93.26,
                        "MN",
                    ),
                ]
            )

    client.app.dependency_overrides[get_representative_lookup_service] = lambda: (
        ChoiceLookupService()
    )
    response = client.post(
        "/api/v1/representative-lookups", json={"address_text": "350 5th St"}
    )

    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["status"] == "address-choice"
    assert payload["resolved_place"]["address_text"] == "350 5th St"
    assert [choice["matched_address"] for choice in payload["address_choices"]] == [
        "350 5TH ST N, MINNEAPOLIS, MN",
        "350 S 5TH ST, MINNEAPOLIS, MN",
    ]
    assert "house_legislator" not in payload


def test_address_suggestions_return_choices_without_a_district_lookup(client):
    class SuggestionService:
        def suggest_addresses(self, address_text: str):
            assert address_text == "3040 Ex"
            return [
                GeocodedAddress(
                    address_text,
                    "3040 Excelsior Boulevard, Minneapolis, MN 55416",
                    44.9475,
                    -93.3212,
                    "MN",
                )
            ]

    client.app.dependency_overrides[get_representative_lookup_service] = lambda: (
        SuggestionService()
    )

    response = client.post(
        "/api/v1/address-suggestions", json={"address_text": "3040 Ex"}
    )

    assert response.status_code == 200
    assert response.json()["data"]["suggestions"] == [
        {
            "matched_address": "3040 Excelsior Boulevard, Minneapolis, MN 55416",
            "latitude": 44.9475,
            "longitude": -93.3212,
            "state_code": "MN",
            "requires_location_check": False,
        }
    ]


def test_address_suggestions_mark_a_choice_whose_point_must_be_checked(client):
    class SuggestionService:
        def suggest_addresses(self, address_text: str):
            return [
                GeocodedAddress(
                    address_text,
                    "3040 Excelsior Boulevard, Minneapolis, MN 55416",
                    44.9475,
                    -93.3212,
                    "MN",
                    requires_location_check=True,
                )
            ]

    client.app.dependency_overrides[get_representative_lookup_service] = lambda: (
        SuggestionService()
    )

    response = client.post(
        "/api/v1/address-suggestions", json={"address_text": "3040 Ex"}
    )

    assert response.json()["data"]["suggestions"][0]["requires_location_check"]


def test_a_chosen_suggestion_is_checked_before_districts(client):
    calls = []

    class SelectionService:
        def lookup_selected(self, selected_address, *, latitude, longitude):
            calls.append((selected_address, latitude, longitude))
            return RepresentativeLookupResult(
                geocoded_address=GeocodedAddress(
                    selected_address,
                    "75 Rev Dr Martin Luther King Jr Boulevard, Saint Paul, MN 55155",
                    44.9551,
                    -93.1022,
                    "MN",
                ),
                house_district=DistrictMatch(chamber="house", district_code="51A"),
                senate_district=DistrictMatch(chamber="senate", district_code="35"),
                congressional_district="4",
            )

        def lookup_coordinates(self, **kwargs):
            raise AssertionError("a chosen suggestion's point is never used unchecked")

    client.app.dependency_overrides[get_representative_lookup_service] = lambda: (
        SelectionService()
    )
    label = "75 Rev Dr Martin Luther King Jr Boulevard, Saint Paul, MN 55155"

    response = client.post(
        "/api/v1/representative-lookups",
        json={"selected_address": f" {label} ", "latitude": 44.9, "longitude": -93.1},
    )

    assert response.status_code == 200
    assert calls == [(label, 44.9, -93.1)]
    place = response.json()["data"]["resolved_place"]
    assert place["input_mode"] == "address"
    assert (place["latitude"], place["longitude"]) == (44.9551, -93.1022)
    assert place["house_district"] == "51A"


def test_a_chosen_suggestion_in_disagreeing_districts_is_not_guessed(client):
    class SelectionService:
        def lookup_selected(self, selected_address, *, latitude, longitude):
            raise RepresentativeLookupAmbiguousLocation(
                "official points for this address are in different districts"
            )

    client.app.dependency_overrides[get_representative_lookup_service] = lambda: (
        SelectionService()
    )

    response = client.post(
        "/api/v1/representative-lookups",
        json={"selected_address": "350 S 5th St", "latitude": 44.9, "longitude": -93.2},
    )

    assert response.status_code == 404
    assert response.json()["type"].endswith("representative-lookup-ambiguous-location")


def test_a_chosen_suggestion_choice_carries_its_check_mark(client):
    class SelectionService:
        def lookup_selected(self, selected_address, *, latitude, longitude):
            raise RepresentativeLookupChoices(
                [
                    GeocodedAddress(
                        selected_address,
                        "10 Main Street, Ada, MN 56510",
                        47.3,
                        -96.5,
                        "MN",
                        requires_location_check=True,
                    ),
                    GeocodedAddress(
                        selected_address, "10 Main Street, Anoka, MN 55303", 45.2, -93.4
                    ),
                ]
            )

    client.app.dependency_overrides[get_representative_lookup_service] = lambda: (
        SelectionService()
    )

    response = client.post(
        "/api/v1/representative-lookups",
        json={"selected_address": "10 Main St", "latitude": 47.3, "longitude": -96.5},
    )

    payload = response.json()["data"]
    assert payload["status"] == "address-choice"
    assert payload["resolved_place"]["address_text"] == "10 Main St"
    assert [
        choice["requires_location_check"] for choice in payload["address_choices"]
    ] == [
        True,
        False,
    ]


@pytest.mark.parametrize(
    "body",
    [
        {"selected_address": "350 S 5th St"},
        {"selected_address": "  ", "latitude": 44.9, "longitude": -93.2},
        {"selected_address": "350 S 5th St", "address_text": "350 S 5th St"},
    ],
)
def test_a_chosen_suggestion_needs_its_point_and_nothing_else(client, body):
    response = client.post("/api/v1/representative-lookups", json=body)

    assert response.status_code == 422


def test_representative_lookup_distinguishes_outside_minnesota(client):
    class OutsideLookupService:
        def lookup(self, _address_text: str):
            raise RepresentativeLookupOutsideMinnesota(
                "address resolved outside Minnesota"
            )

    client.app.dependency_overrides[get_representative_lookup_service] = lambda: (
        OutsideLookupService()
    )
    response = client.post(
        "/api/v1/representative-lookups", json={"address_text": "Fargo, ND"}
    )

    assert response.status_code == 422
    assert response.json()["type"].endswith("representative-lookup-outside-minnesota")


def test_representative_lookup_accepts_coordinate_pin_input(client):
    response = client.post(
        "/api/v1/representative-lookups",
        json={"latitude": 44.9551, "longitude": -93.1022},
    )

    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["resolved_place"]["input_mode"] == "coordinates"
    assert payload["resolved_place"]["latitude"] == 44.9551
    assert payload["resolved_place"]["longitude"] == -93.1022
    assert payload["resolved_place"]["house_district"] == "51A"
    assert payload["resolved_place"]["senate_district"] == "35"
    assert payload["house_legislator"] is not None
    assert payload["senate_legislator"] is not None


def test_representative_lookup_rejects_invalid_input_modes(client):
    missing_response = client.post("/api/v1/representative-lookups", json={})
    assert missing_response.status_code == 422

    partial_coordinate_response = client.post(
        "/api/v1/representative-lookups",
        json={"latitude": 44.9551},
    )
    assert partial_coordinate_response.status_code == 422

    mixed_response = client.post(
        "/api/v1/representative-lookups",
        json={
            "address_text": "75 Rev Dr Martin Luther King Jr Blvd, Saint Paul, MN",
            "latitude": 44.9551,
            "longitude": -93.1022,
        },
    )
    assert mixed_response.status_code == 422

    out_of_range_response = client.post(
        "/api/v1/representative-lookups",
        json={"latitude": 144.9551, "longitude": -93.1022},
    )
    assert out_of_range_response.status_code == 422


def test_representative_lookup_returns_not_found_for_unresolved_addresses(client):
    class NotFoundLookupService:
        def lookup(self, _address_text: str):
            raise RepresentativeLookupNotFound("address could not be geocoded")

    client.app.dependency_overrides[get_representative_lookup_service] = lambda: (
        NotFoundLookupService()
    )

    response = client.post(
        "/api/v1/representative-lookups", json={"address_text": "Nowhere"}
    )

    assert response.status_code == 404
    problem = response.json()
    assert problem["title"] == "Not Found"
    assert problem["detail"] == "address could not be geocoded"


def test_representative_lookup_returns_not_found_for_unknown_database_districts(client):
    class UnknownDistrictLookupService:
        def lookup(self, address_text: str):
            return RepresentativeLookupResult(
                geocoded_address=GeocodedAddress(
                    requested_address=address_text,
                    matched_address="1 TEST ST, SAINT PAUL, MN",
                    latitude=44.0,
                    longitude=-93.0,
                    state_code="MN",
                ),
                house_district=DistrictMatch(chamber="house", district_code="99Z"),
                senate_district=DistrictMatch(chamber="senate", district_code="99"),
            )

    client.app.dependency_overrides[get_representative_lookup_service] = lambda: (
        UnknownDistrictLookupService()
    )

    response = client.post(
        "/api/v1/representative-lookups",
        json={"address_text": "1 Test St, Saint Paul, MN"},
    )

    assert response.status_code == 404
    assert (
        response.json()["detail"]
        == "resolved districts are not available in the database"
    )


def test_representative_lookup_returns_bad_gateway_for_upstream_failure(client):
    class UpstreamFailureLookupService:
        def lookup(self, _address_text: str):
            raise requests.Timeout("GIS request timed out")

    client.app.dependency_overrides[get_representative_lookup_service] = lambda: (
        UpstreamFailureLookupService()
    )

    response = client.post(
        "/api/v1/representative-lookups",
        json={"address_text": "75 Rev Dr Martin Luther King Jr Blvd, Saint Paul, MN"},
    )

    assert response.status_code == 502
    assert response.json()["title"] == "Bad Gateway"


def test_legislator_directory_limit_search_no_results_and_missing_profile(client):
    limited_response = client.get(
        "/api/v1/legislators", params={"session": "94-2025-regular", "limit": 1}
    )
    assert limited_response.status_code == 200
    limited_payload = limited_response.json()
    assert len(limited_payload["data"]) == 1
    assert limited_payload["page"]["limit"] == 1

    complete_roster_response = client.get(
        "/api/v1/legislators", params={"session": "94-2025-regular", "limit": 250}
    )
    assert complete_roster_response.status_code == 200
    complete_roster_payload = complete_roster_response.json()
    assert complete_roster_payload["page"]["has_more"] is False
    assert (
        len(complete_roster_payload["data"]) == complete_roster_payload["page"]["total"]
    )

    matching_response = client.get(
        "/api/v1/legislators", params={"q": "Howard", "limit": 10}
    )
    assert matching_response.status_code == 200
    matching_names = [item["full_name"] for item in matching_response.json()["data"]]
    assert any("Howard" in name for name in matching_names)

    no_results_response = client.get(
        "/api/v1/legislators", params={"q": "definitely-not-a-real-legislator"}
    )
    assert no_results_response.status_code == 200
    assert no_results_response.json()["data"] == []

    missing_response = client.get("/api/v1/legislators/not-a-real-id")
    assert missing_response.status_code == 404
    missing_problem = missing_response.json()
    assert missing_problem["title"] == "Not Found"
    assert missing_problem["status"] == 404


def test_legislator_sponsored_bills_cover_empty_and_card_payload_shapes(client):
    empty_legislator_response = client.get(
        "/api/v1/legislators", params={"q": "Howard", "limit": 1}
    )
    assert empty_legislator_response.status_code == 200
    empty_legislator = empty_legislator_response.json()["data"][0]

    bills_response = client.get(f"/api/v1/legislators/{empty_legislator['id']}/bills")
    assert bills_response.status_code == 200
    assert isinstance(bills_response.json()["data"], list)

    sponsored_legislator_response = client.get(
        "/api/v1/legislators", params={"q": "Fateh", "limit": 1}
    )
    assert sponsored_legislator_response.status_code == 200
    sponsored_legislator = sponsored_legislator_response.json()["data"][0]

    empty_bills_response = client.get(
        f"/api/v1/legislators/{sponsored_legislator['id']}/bills", params={"limit": 0}
    )
    assert empty_bills_response.status_code == 200
    assert empty_bills_response.json()["data"] == []

    sponsored_bills_response = client.get(
        f"/api/v1/legislators/{sponsored_legislator['id']}/bills"
    )
    assert sponsored_bills_response.status_code == 200
    sponsored_bills = sponsored_bills_response.json()["data"]
    assert sponsored_bills
    first_bill = sponsored_bills[0]
    assert first_bill["id"].startswith("94-2025-")
    assert "chief_sponsors" in first_bill
    assert "stats" in first_bill

    first_page_response = client.get(
        f"/api/v1/legislators/{sponsored_legislator['id']}/bills",
        params={"limit": 1, "offset": 0},
    )
    assert first_page_response.status_code == 200
    first_page_payload = first_page_response.json()
    assert first_page_payload["page"]["offset"] == 0

    second_page_response = client.get(
        f"/api/v1/legislators/{sponsored_legislator['id']}/bills",
        params={"limit": 1, "offset": 1},
    )
    assert second_page_response.status_code == 200
    second_page_payload = second_page_response.json()
    assert second_page_payload["page"]["offset"] == 1
    if first_page_payload["page"]["has_more"]:
        assert second_page_payload["data"]
        assert (
            second_page_payload["data"][0]["id"] != first_page_payload["data"][0]["id"]
        )


def test_current_service_exposes_photo_url(client):
    """The legislator detail's current_service carries the official portrait URL
    so the profile hero can render the member's photo (it lives on the service
    period in the DB and must be serialized, not dropped)."""
    schema = load_schema()
    with Session(get_engine()) as db:
        service = db.scalar(
            select(schema.LegislatorServicePeriod).where(
                schema.LegislatorServicePeriod.is_current.is_(True),
                schema.LegislatorServicePeriod.photo_url.is_not(None),
            )
        )
        assert service is not None, (
            "seed must provide a service period with a photo_url"
        )
        legislator_id = str(service.legislator_id)
        expected_photo = service.photo_url

    payload = client.get(
        f"/api/v1/legislators/{legislator_id}",
        params={"include": "current_service"},
    ).json()["data"]
    assert payload["current_service"]["photo_url"] == expected_photo


def test_legislator_bills_role_filter_returns_chief_authored_only(client):
    """?role=chief_author restricts the authored-bills list to bills the member
    chief-authored — the contract behind the profile's 'Chief-Authored Bills'
    section (the unfiltered endpoint also returns co-authored bills)."""
    directory = client.get("/api/v1/legislators", params={"limit": 100}).json()["data"]

    # Locate a legislator who chief-authors at least one bill the endpoint returns.
    target_id = None
    expected_chief_ids: set[str] = set()
    for entry in directory:
        all_bills = client.get(f"/api/v1/legislators/{entry['id']}/bills").json()[
            "data"
        ]
        chief_here = {
            bill["id"]
            for bill in all_bills
            if entry["id"] in {s["legislator_id"] for s in bill["chief_sponsors"]}
        }
        if chief_here:
            target_id = entry["id"]
            expected_chief_ids = chief_here
            all_count = len(all_bills)
            break

    assert target_id is not None, "seed must give some member a chief-authored bill"

    chief_response = client.get(
        f"/api/v1/legislators/{target_id}/bills", params={"role": "chief_author"}
    )
    assert chief_response.status_code == 200
    chief_data = chief_response.json()["data"]
    assert {bill["id"] for bill in chief_data} == expected_chief_ids
    for bill in chief_data:
        chief_ids = {s["legislator_id"] for s in bill["chief_sponsors"]}
        assert target_id in chief_ids
    assert len(chief_data) <= all_count

    bad_role = client.get(
        f"/api/v1/legislators/{target_id}/bills", params={"role": "not-a-role"}
    )
    assert bad_role.status_code == 422


def test_legislator_directory_authored_count_uses_live_sponsorships(client):
    """The directory (and detail) authored-bill count is computed live from
    Sponsorship on the legislator's own id, not the stored LegislatorStats.

    Since #302 merged the duplicate bill-author row into its roster row, the
    single canonical row (real district, in the directory) carries every
    Sponsorship directly. A stored LegislatorStats.total_bill_count of 0 (e.g.
    stale, or never refreshed) must NOT suppress the real count: authored_bill_
    counts recomputes it (#291). total counts all authorship (chief + co), chief
    only chief-author, and the count matches wherever the person is shown."""
    from sqlalchemy import delete, select

    from alethical.db.schema import load_schema
    from alethical.db.session import get_session_factory

    schema = load_schema()
    canonical_name = "Regressionia Twoninetyone Rosterrow"

    created_ids: dict[str, object] = {}
    try:
        with get_session_factory()() as db:
            session_row = db.scalar(
                select(schema.LegislativeSession).where(
                    schema.LegislativeSession.slug == "94-2025-regular"
                )
            )
            chamber = db.scalar(
                select(schema.Chamber).where(schema.Chamber.slug == "house")
            )
            bills = db.scalars(
                select(schema.Bill)
                .where(schema.Bill.session_id == session_row.id)
                .limit(3)
            ).all()
            assert session_row is not None and chamber is not None
            assert len(bills) >= 3

            real_district = schema.District(
                jurisdiction_id=chamber.jurisdiction_id,
                chamber_id=chamber.id,
                code="R291",
                label="District R291",
            )
            db.add(real_district)
            db.flush()

            # The single canonical row: real district, in the directory, carrying
            # its own sponsorships (the post-#302 state).
            canonical = schema.Legislator(
                jurisdiction_id=chamber.jurisdiction_id,
                slug="regressionia-291-canonical",
                external_key="https://www.house.mn.gov/members/profile/2910291",
                full_name=canonical_name,
                sort_name=canonical_name,
            )
            db.add(canonical)
            db.flush()
            db.add_all(
                [
                    schema.LegislatorServicePeriod(
                        legislator_id=canonical.id,
                        session_id=session_row.id,
                        chamber_id=chamber.id,
                        district_id=real_district.id,
                        is_current=True,
                    ),
                    schema.Sponsorship(
                        bill_id=bills[0].id,
                        legislator_id=canonical.id,
                        role=schema.SponsorshipRole.chief_author,
                        source_order=1,
                    ),
                    schema.Sponsorship(
                        bill_id=bills[1].id,
                        legislator_id=canonical.id,
                        role=schema.SponsorshipRole.co_author,
                        source_order=2,
                    ),
                    # The source's distinct sponsor role is not authorship and
                    # must not raise a count labelled "authored".
                    schema.Sponsorship(
                        bill_id=bills[2].id,
                        legislator_id=canonical.id,
                        role=schema.SponsorshipRole.sponsor,
                        source_order=3,
                    ),
                    # Stored stats of 0 must not suppress the real live count.
                    schema.LegislatorStats(
                        legislator_id=canonical.id,
                        session_id=session_row.id,
                        total_bill_count=0,
                        chief_bill_count=0,
                    ),
                ]
            )
            db.commit()
            created_ids = {
                "canonical": canonical.id,
                "real_district": real_district.id,
            }

        directory_response = client.get(
            "/api/v1/legislators",
            params={"session": "94-2025-regular", "q": canonical_name, "limit": 5},
        )
        assert directory_response.status_code == 200
        matches = [
            item
            for item in directory_response.json()["data"]
            if item["id"] == str(created_ids["canonical"])
        ]
        assert len(matches) == 1
        directory_total = matches[0]["stats"]["total_bill_count"]
        # Live count overrides the stored 0.
        assert directory_total == 2
        assert matches[0]["stats"]["chief_bill_count"] == 1

        # Detail on the canonical row: same number, everywhere we show it.
        detail_response = client.get(
            f"/api/v1/legislators/{created_ids['canonical']}",
            params={"session": "94-2025-regular", "include": "stats"},
        )
        assert detail_response.status_code == 200
        detail_stats = detail_response.json()["data"]["stats"]
        assert detail_stats["total_bill_count"] == directory_total
        assert detail_stats["chief_bill_count"] == 1
    finally:
        with get_session_factory()() as db:
            if created_ids:
                leg_ids = [created_ids["canonical"]]
                db.execute(
                    delete(schema.Sponsorship).where(
                        schema.Sponsorship.legislator_id.in_(leg_ids)
                    )
                )
                db.execute(
                    delete(schema.LegislatorStats).where(
                        schema.LegislatorStats.legislator_id.in_(leg_ids)
                    )
                )
                db.execute(
                    delete(schema.LegislatorServicePeriod).where(
                        schema.LegislatorServicePeriod.legislator_id.in_(leg_ids)
                    )
                )
                db.execute(
                    delete(schema.Legislator).where(schema.Legislator.id.in_(leg_ids))
                )
                db.execute(
                    delete(schema.District).where(
                        schema.District.id == created_ids["real_district"]
                    )
                )
                db.commit()


def test_signed_in_bill_tracking_and_notification_preferences(client, auth_headers):
    me_response = client.get("/api/v1/me", headers=auth_headers)
    assert me_response.status_code == 200
    assert me_response.json()["data"]["primary_email"] == "ada@example.com"
    assert me_response.json()["data"]["sign_in_methods"] is None

    tracked_response = client.get("/api/v1/me/tracked-bills", headers=auth_headers)
    assert tracked_response.status_code == 200
    tracked_payload = tracked_response.json()["data"]
    assert len(tracked_payload) >= 2
    first_tracked = tracked_payload[0]
    assert first_tracked["bill_id"].startswith("94-2025-")
    assert first_tracked["bill"]["id"] == first_tracked["bill_id"]
    assert "chief_sponsors" in first_tracked["bill"]
    assert "stats" in first_tracked["bill"]

    delete_response = client.delete(
        "/api/v1/me/tracked-bills/94-2025-SF2483", headers=auth_headers
    )
    assert delete_response.status_code == 204

    recreate_response = client.put(
        "/api/v1/me/tracked-bills/94-2025-SF2483",
        json={"alerts_enabled": True, "note": "important bill"},
        headers=auth_headers,
    )
    assert recreate_response.status_code == 200
    assert recreate_response.json()["data"]["bill_id"] == "94-2025-SF2483"

    patch_response = client.patch(
        "/api/v1/me/tracked-bills/94-2025-SF2483",
        json={"note": "watch closely"},
        headers=auth_headers,
    )
    assert patch_response.status_code == 200
    assert patch_response.json()["data"]["note"] == "watch closely"

    prefs_response = client.get(
        "/api/v1/me/notification-preferences", headers=auth_headers
    )
    assert prefs_response.status_code == 200
    assert len(prefs_response.json()["data"]) >= 1

    update_pref_response = client.put(
        "/api/v1/me/notification-preferences/email",
        json={"frequency": "daily_digest", "is_enabled": True},
        headers=auth_headers,
    )
    assert update_pref_response.status_code == 200
    assert update_pref_response.json()["data"]["channel"] == "email"


def test_following_a_committee_is_a_bookmark_the_reader_owns(
    client, auth_headers, second_auth_headers
):
    """``/me/tracked-committees`` (#1943): follow, list, unfollow, and 3 refusals.

    The list carries what the Tracked page draws -- the register's name, kind,
    office and district -- and a number nobody holds a record of cannot be followed
    (404), the same 2 places ``/committees/{n}/finance`` reads. A second reader's
    list never shows the first reader's committee, and signed out is 401.
    """
    schema = load_schema()
    FilerKind = schema.CampaignFinanceFilerKind
    SnapshotStatus = schema.CampaignFinanceSnapshotStatus
    registration = "18466"  # Port, Lindsey Senate Committee, from the live register.
    completed = datetime(2026, 8, 12, 21, 34, tzinfo=timezone.utc)
    with Session(get_engine()) as db:
        snapshot = schema.CampaignFinanceFilingSnapshot(
            fetch_started_at=completed,
            fetch_completed_at=completed,
            status=SnapshotStatus.loaded,
            filer_count=1,
            report_count=0,
        )
        db.add(snapshot)
        db.flush()
        db.add(
            schema.CampaignFinanceFiler(
                snapshot_id=snapshot.id,
                registration_number=registration,
                kind=FilerKind.candidate_committee,
                name="Port, Lindsey Senate Committee",
                office="Senate",
                district="55",
                is_incumbent=False,
            )
        )
        db.execute(
            text(
                "INSERT INTO cf_filing_current (id, snapshot_id) VALUES (true, :sid) "
                "ON CONFLICT (id) DO UPDATE SET snapshot_id = EXCLUDED.snapshot_id"
            ),
            {"sid": snapshot.id},
        )
        db.execute(delete(schema.TrackedCommittee))
        db.commit()
        snapshot_id = snapshot.id

    try:
        assert client.get("/api/v1/me/tracked-committees").status_code == 401
        assert (
            client.put(f"/api/v1/me/tracked-committees/{registration}").status_code
            == 401
        )

        empty = client.get("/api/v1/me/tracked-committees", headers=auth_headers)
        assert empty.status_code == 200
        assert empty.json()["data"] == []

        # A number in neither the register nor any download has no committee page,
        # so it cannot be followed either: 404, never a bookmark to nothing.
        unknown = client.put(
            "/api/v1/me/tracked-committees/99999999", headers=auth_headers
        )
        assert unknown.status_code == 404
        too_long = client.put(
            "/api/v1/me/tracked-committees/" + "1" * 21, headers=auth_headers
        )
        assert too_long.status_code == 404

        followed = client.put(
            f"/api/v1/me/tracked-committees/{registration}", headers=auth_headers
        )
        assert followed.status_code == 200
        assert followed.json()["data"]["registration_number"] == registration
        assert followed.json()["data"]["tracked_at"]
        # Idempotent: a second PUT is the same bookmark, not a second row.
        again = client.put(
            f"/api/v1/me/tracked-committees/{registration}", headers=auth_headers
        )
        assert again.status_code == 200
        assert (
            again.json()["data"]["tracked_at"] == followed.json()["data"]["tracked_at"]
        )

        listed = client.get("/api/v1/me/tracked-committees", headers=auth_headers)
        assert listed.status_code == 200
        rows = listed.json()["data"]
        assert [row["registration_number"] for row in rows] == [registration]
        assert rows[0]["register"] == {
            "state": "reported",
            "kind": "candidate_committee",
            "name": "Port, Lindsey Senate Committee",
            "office": "Senate",
            "district": "55",
            "termination_date": None,
        }
        assert rows[0]["tracked_at"] == followed.json()["data"]["tracked_at"]

        # Another reader's list is their own.
        other = client.get("/api/v1/me/tracked-committees", headers=second_auth_headers)
        assert other.status_code == 200
        assert other.json()["data"] == []

        removed = client.delete(
            f"/api/v1/me/tracked-committees/{registration}", headers=auth_headers
        )
        assert removed.status_code == 204
        # Unfollowing something not followed is the same quiet 204 bills give.
        assert (
            client.delete(
                f"/api/v1/me/tracked-committees/{registration}", headers=auth_headers
            ).status_code
            == 204
        )
        assert (
            client.get("/api/v1/me/tracked-committees", headers=auth_headers).json()[
                "data"
            ]
            == []
        )
    finally:
        with Session(get_engine()) as db:
            db.execute(delete(schema.TrackedCommittee))
            db.execute(text("UPDATE cf_filing_current SET snapshot_id = NULL"))
            db.execute(
                delete(schema.CampaignFinanceFiler).where(
                    schema.CampaignFinanceFiler.snapshot_id == snapshot_id
                )
            )
            db.execute(
                delete(schema.CampaignFinanceFilingSnapshot).where(
                    schema.CampaignFinanceFilingSnapshot.id == snapshot_id
                )
            )
            db.commit()


def test_tracked_bills_are_newest_first_and_keep_a_bill_with_no_summary(
    client, auth_headers
):
    """#1007, two defects in one statement (``tracked_bills_stmt``).

    **Order.** The statement had no ``order_by``, so Postgres returned the saved
    rows in whatever order it liked and a watchlist could reshuffle between
    visits. Newest-tracked-first now, with the bill's ``id`` breaking a
    same-timestamp tie so the order is total.

    **The dropped row.** The statement also filtered on ``has_current_summary``,
    the precompute the browse/search statements use (#505). On a page whose whole
    job is showing what the reader saved, that silently deleted a bill they had
    saved -- present in the database, absent from the response, with nothing on
    screen to say a row was missing. It must come back, summary or no summary.

    The fixture bill ``94-2025-HF9901`` (``seed_bill_without_rag_chunks``) has no
    AI enrichment at all, so it is exactly the row the old filter dropped -- the
    test asserts that up front, so a fixture that quietly gained an enrichment
    fails here instead of making this pass for the wrong reason.
    """
    schema = load_schema()
    no_summary_key = "94-2025-HF9901"
    with Session(get_engine()) as db:
        user_id = db.scalar(
            select(schema.UserAccount.id).where(
                schema.UserAccount.primary_email == "ada@example.com"
            )
        )
        assert user_id is not None
        bill_id, has_summary = db.execute(
            select(schema.Bill.id, schema.Bill.has_current_summary).where(
                schema.Bill.bill_key == no_summary_key
            )
        ).one()
        assert has_summary is False, (
            f"{no_summary_key} is meant to be the fixture bill with no AI summary; "
            "it now has one, so this test no longer covers the dropped-row defect"
        )
        already_tracked = db.scalar(
            select(schema.TrackedBill.id).where(
                schema.TrackedBill.user_id == user_id,
                schema.TrackedBill.bill_id == bill_id,
            )
        )
        assert already_tracked is None

    try:
        with Session(get_engine()) as db:
            # Newest of the user's tracked rows, so it must come FIRST. It is also
            # the most recently inserted, which an unordered query would tend to
            # return LAST -- that is what makes "first" evidence of the order_by
            # rather than of Postgres's physical row order.
            db.add(
                schema.TrackedBill(
                    user_id=user_id,
                    bill_id=bill_id,
                    alerts_enabled=True,
                    created_at=datetime.now(timezone.utc) + timedelta(minutes=5),
                )
            )
            db.commit()

        # The order the statement promises, computed from the rows themselves.
        with Session(get_engine()) as db:
            expected_keys = [
                key
                for (key,) in db.execute(
                    select(schema.Bill.bill_key)
                    .join(
                        schema.TrackedBill,
                        schema.TrackedBill.bill_id == schema.Bill.id,
                    )
                    .where(schema.TrackedBill.user_id == user_id)
                    .order_by(
                        schema.TrackedBill.created_at.desc(),
                        schema.TrackedBill.id.desc(),
                    )
                ).all()
            ]

        first = client.get("/api/v1/me/tracked-bills", headers=auth_headers)
        assert first.status_code == 200
        rows = first.json()["data"]
        keys = [row["bill_id"] for row in rows]

        # Every saved row is served -- so the page's "Tracking N bills" count,
        # which counts the rows it renders, cannot contradict the list under it.
        assert keys == expected_keys
        assert no_summary_key in keys
        assert keys[0] == no_summary_key

        # Served without an AI summary rather than withheld for lacking one, and
        # carrying the record's own facts, which is what the card renders.
        served = next(row for row in rows if row["bill_id"] == no_summary_key)
        assert served["bill"].get("ai_analysis") is None
        assert served["bill"]["file_type"] == "HF"
        assert served["bill"]["file_number"] == 9901
        assert served["bill"]["title"]

        # Same order on a second visit, which is the actual promise -- one ordered
        # response could still be luck.
        second = client.get("/api/v1/me/tracked-bills", headers=auth_headers)
        assert second.status_code == 200
        assert [row["bill_id"] for row in second.json()["data"]] == keys
    finally:
        with Session(get_engine()) as db:
            db.execute(
                delete(schema.TrackedBill).where(
                    schema.TrackedBill.user_id == user_id,
                    schema.TrackedBill.bill_id == bill_id,
                )
            )
            db.commit()


def test_tracked_bills_last_visit_is_read_once_then_advanced(client, auth_headers):
    """The comparison point behind "what moved since you last looked" (#1009).

    The page has one job here and one way to get it wrong. It must be handed the
    reader's PREVIOUS visit -- the mark as it stood before this page load -- and
    then the mark must move forward. Read and advance are one call precisely so
    the two cannot interleave: a separate read and write would let a second tab,
    or a retry, be handed a mark the first had just written, and the page would
    report that nothing had moved.

    Also pinned here: this is a column of its own, NOT
    ``last_identity_linked_at``. That account date records when a sign-in identity
    was added, not when someone looked at their tracked list. An ordinary
    authenticated GET must leave both dates exactly where they were.
    """
    schema = load_schema()
    with Session(get_engine()) as db:
        user_id = db.scalar(
            select(schema.UserAccount.id).where(
                schema.UserAccount.primary_email == "ada@example.com"
            )
        )
        assert user_id is not None
        original = db.scalar(
            select(schema.UserAccount.tracked_bills_last_viewed_at).where(
                schema.UserAccount.id == user_id
            )
        )

    try:
        # A reader with no recorded visit gets null, not an epoch or a "now" that
        # would make their first look report every bill as having just moved.
        with Session(get_engine()) as db:
            db.execute(
                schema.UserAccount.__table__.update()
                .where(schema.UserAccount.id == user_id)
                .values(tracked_bills_last_viewed_at=None)
            )
            db.commit()

        first = client.post("/api/v1/me/tracked-bills/viewed", headers=auth_headers)
        assert first.status_code == 200
        assert first.json()["data"]["previous_viewed_at"] is None
        first_mark = first.json()["data"]["viewed_at"]
        assert first_mark

        # An ordinary authenticated read must not touch the mark. This is the
        # The identity-link date is independent from this tracked-list visit.
        me_before = client.get("/api/v1/me", headers=auth_headers)
        assert me_before.status_code == 200
        client.get("/api/v1/me/tracked-bills", headers=auth_headers)
        with Session(get_engine()) as db:
            unchanged, identity_linked = db.execute(
                select(
                    schema.UserAccount.tracked_bills_last_viewed_at,
                    schema.UserAccount.last_identity_linked_at,
                ).where(schema.UserAccount.id == user_id)
            ).one()
        assert unchanged is not None
        assert unchanged.isoformat() == first_mark
        # ``last_identity_linked_at`` is NOT the tracked-bills mark and cannot
        # stand in for it. It changes only when an identity is added, so the two
        # dates must move independently.
        assert identity_linked != unchanged, (
            "last_identity_linked_at and the tracked-bills mark must be distinct "
            "values -- "
            "if they ever coincide, one is standing in for the other"
        )
        identity_linked_before_more_reads = identity_linked
        client.get("/api/v1/me", headers=auth_headers)
        client.get("/api/v1/me/tracked-bills", headers=auth_headers)
        with Session(get_engine()) as db:
            identity_linked_after = db.scalar(
                select(schema.UserAccount.last_identity_linked_at).where(
                    schema.UserAccount.id == user_id
                )
            )
        assert identity_linked_after == identity_linked_before_more_reads, (
            "ordinary authenticated reads must not write "
            "last_identity_linked_at (#108); if this fails, the read path has "
            "started writing again"
        )

        # The second visit is handed the FIRST visit's mark, and moves it on.
        second = client.post("/api/v1/me/tracked-bills/viewed", headers=auth_headers)
        assert second.status_code == 200
        assert second.json()["data"]["previous_viewed_at"] == first_mark
        assert second.json()["data"]["viewed_at"] > first_mark
    finally:
        with Session(get_engine()) as db:
            db.execute(
                schema.UserAccount.__table__.update()
                .where(schema.UserAccount.id == user_id)
                .values(tracked_bills_last_viewed_at=original)
            )
            db.commit()


def test_reading_the_last_visit_mark_never_advances_it(client, auth_headers):
    """``GET /me/tracked-bills/last-viewed`` reads and does not write (#1034).

    The signed-in homepage shows up to two of a reader's moved bills. If looking at
    it advanced the mark, someone with six moved bills would see two and the other
    four would never be reported — information loss dressed as a feature. So only
    the tracked list advances, and every other surface uses this route.

    The test that matters is the repeat: reading many times must leave the mark
    exactly where it was, and a write afterwards must still see that same value as
    the previous visit.
    """
    schema = load_schema()
    with Session(get_engine()) as db:
        user_id = db.scalar(
            select(schema.UserAccount.id).where(
                schema.UserAccount.primary_email == "ada@example.com"
            )
        )
        original = db.scalar(
            select(schema.UserAccount.tracked_bills_last_viewed_at).where(
                schema.UserAccount.id == user_id
            )
        )

    planted = datetime(2026, 3, 12, 14, 0, tzinfo=timezone.utc)
    try:
        with Session(get_engine()) as db:
            db.execute(
                schema.UserAccount.__table__.update()
                .where(schema.UserAccount.id == user_id)
                .values(tracked_bills_last_viewed_at=planted)
            )
            db.commit()

        # Read it repeatedly. Every answer is the planted value, and the column
        # never moves -- a single read could pass by luck on a slow clock.
        for _ in range(3):
            response = client.get(
                "/api/v1/me/tracked-bills/last-viewed", headers=auth_headers
            )
            assert response.status_code == 200
            assert response.json()["data"]["last_viewed_at"] is not None
            with Session(get_engine()) as db:
                still = db.scalar(
                    select(schema.UserAccount.tracked_bills_last_viewed_at).where(
                        schema.UserAccount.id == user_id
                    )
                )
            assert still == planted, "reading the mark moved it"

        # And the write path still works on top of an unmoved mark: it reports the
        # planted value as the previous visit, then advances past it.
        wrote = client.post("/api/v1/me/tracked-bills/viewed", headers=auth_headers)
        assert wrote.status_code == 200
        # Compare the INSTANT, not the string: Postgres renders the timestamp in the
        # connection's timezone, so the same moment comes back as "-04:00" here and
        # as "+00:00" where it was planted.
        assert (
            datetime.fromisoformat(wrote.json()["data"]["previous_viewed_at"])
            == planted
        )
        with Session(get_engine()) as db:
            advanced = db.scalar(
                select(schema.UserAccount.tracked_bills_last_viewed_at).where(
                    schema.UserAccount.id == user_id
                )
            )
        assert advanced > planted

        # A reader with no recorded visit reads null -- which the client must treat
        # as "no previous visit", never as "nothing has moved" (#1026).
        with Session(get_engine()) as db:
            db.execute(
                schema.UserAccount.__table__.update()
                .where(schema.UserAccount.id == user_id)
                .values(tracked_bills_last_viewed_at=None)
            )
            db.commit()
        empty = client.get("/api/v1/me/tracked-bills/last-viewed", headers=auth_headers)
        assert empty.status_code == 200
        assert empty.json()["data"]["last_viewed_at"] is None
    finally:
        with Session(get_engine()) as db:
            db.execute(
                schema.UserAccount.__table__.update()
                .where(schema.UserAccount.id == user_id)
                .values(tracked_bills_last_viewed_at=original)
            )
            db.commit()


def test_bill_actions_carry_a_first_seen_mark_for_the_undated_ones(client):
    """Every action ships ``first_seen_at`` (#1009).

    ``bill_action.action_at`` is nullable and the Legislature genuinely files
    undated entries, so an undated action cannot be placed against a reader's last
    visit by its own date. ``created_at`` is the one honest marker it has:
    ``replace_actions`` upserts on (bill_id, action_number, chamber_id) and never
    deletes, so it records when we first saw the entry and survives re-ingests.

    Served on the LIST route, not only the detail route, because the tracked-bills
    page is a list and this is the field it compares on.
    """
    listed = client.get("/api/v1/bills?limit=5")
    assert listed.status_code == 200
    actions = [
        action
        for bill in listed.json()["data"]
        for action in (bill.get("actions") or [])
    ]
    assert actions, "no bill in the sample data carries actions to check"
    for action in actions:
        assert action["first_seen_at"], (
            "first_seen_at must be present on every action -- it is what an "
            "undated one is compared on"
        )
    # It is a distinct fact from action_at, never a stand-in for it. A row with no
    # date keeps no date; the first-seen mark does not fill the gap on screen.
    assert any(action.get("action_at") for action in actions)


def test_signed_in_chat_session_and_message_flow(client, auth_headers, monkeypatch):
    openai_calls = []

    class FakeOpenAIResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"output_text": "OpenAI synthesized answer from bill-scoped chunks."}

    def fake_openai_post(*args, **kwargs):
        openai_calls.append({"args": args, "kwargs": kwargs})
        return FakeOpenAIResponse()

    monkeypatch.setenv("OPENAI_API_KEY", "test-openai-key")
    monkeypatch.setattr("alethical.api.routers.me.requests.post", fake_openai_post)
    # build_query_embedding now delegates to rag_ingest._build_embeddings, which
    # calls a different requests.post. Stub it to return a deterministic vector
    # so retrieval still runs against the seeded chunks.
    from alethical.pipeline.rag_ingest import (
        FALLBACK_EMBEDDING_MODEL,
        VECTOR_DIMENSIONS,
        _deterministic_embedding,
    )

    monkeypatch.setattr(
        "alethical.api.routers.me._build_embeddings",
        lambda texts, **kw: [
            _deterministic_embedding(t, dimensions=VECTOR_DIMENSIONS) for t in texts
        ],
    )
    # The stubbed query vector above is the hash fallback, and the sample-data
    # chunks are stored under FALLBACK_EMBEDDING_MODEL (#221). Pin retrieval's
    # model filter to the same label so query and chunks stay a consistent pair
    # even though the (fake) synthesis key is set.
    monkeypatch.setattr(
        "alethical.api.routers.me.effective_embedding_model",
        lambda _model: FALLBACK_EMBEDDING_MODEL,
    )
    sessions_response = client.get("/api/v1/me/chat-sessions", headers=auth_headers)
    assert sessions_response.status_code == 200
    assert len(sessions_response.json()["data"]) >= 1

    create_session_response = client.post(
        "/api/v1/me/chat-sessions",
        json={"title": "Education bill", "subject_bill_id": "94-2025-SF2483"},
        headers=auth_headers,
    )
    assert create_session_response.status_code == 201
    session_payload = create_session_response.json()["data"]
    session_id = session_payload["id"]
    assert session_payload["subject_bill_id"] == "94-2025-SF2483"

    missing_subject_response = client.post(
        "/api/v1/me/chat-sessions",
        json={"title": "General chat"},
        headers=auth_headers,
    )
    assert missing_subject_response.status_code == 400

    send_message_response = client.post(
        f"/api/v1/me/chat-sessions/{session_id}/messages",
        json={"content": "What does this bill do?", "stream": False},
        headers=auth_headers,
    )
    assert send_message_response.status_code == 201
    message_payload = send_message_response.json()["data"]
    assert message_payload["assistant_message"]["role"] == "assistant"
    assert (
        message_payload["assistant_message"]["content"]
        == "OpenAI synthesized answer from bill-scoped chunks."
    )
    assert len(message_payload["assistant_message"]["citations"]) >= 1
    assert {
        citation["bill_id"]
        for citation in message_payload["assistant_message"]["citations"]
    } == {"94-2025-SF2483"}
    assert len(openai_calls) == 1
    assert "94-2025-SF2483" in openai_calls[0]["kwargs"]["json"]["input"][1]["content"]

    transcript_response = client.get(
        f"/api/v1/me/chat-sessions/{session_id}/messages",
        headers=auth_headers,
    )
    assert transcript_response.status_code == 200
    transcript_payload = transcript_response.json()["data"]
    assert len(transcript_payload) >= 2


def test_openai_responses_payload_text_extraction():
    from alethical.api.routers.me import extract_openai_response_text

    assert extract_openai_response_text({"output_text": "Direct text"}) == "Direct text"
    assert (
        extract_openai_response_text(
            {
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": "Nested Responses API text",
                            }
                        ],
                    }
                ]
            }
        )
        == "Nested Responses API text"
    )


def _fake_ask_router_response(intent: str, confidence: float | None = None):
    import json

    body = {"intent": intent}
    if confidence is not None:
        body["confidence"] = confidence

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"output_text": json.dumps(body)}

    return FakeResponse()


def test_ask_classify_llm_intents(client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai-key")
    calls = []

    def fake_post(*args, **kwargs):
        calls.append(kwargs)
        question = kwargs["json"]["input"][1]["content"].lower()
        if "which legislators" in question:
            return _fake_ask_router_response("topic_legislators", 0.9)
        if "vote" in question:
            return _fake_ask_router_response("legislator_vote", 0.85)
        if "bills" in question:
            return _fake_ask_router_response("topic_bills", 0.91)
        if "poem" in question:
            return _fake_ask_router_response("refuse", 0.99)
        return _fake_ask_router_response("bill_text", 0.88)

    monkeypatch.setattr("alethical.api.services.ask_router.requests.post", fake_post)

    # All five v1 intents are anonymous; auth gates only the follow-up
    # composer on the answer page (docs/product-onboarding/grounded-ask-spec.md §9.1).
    bill_text = client.post(
        "/api/v1/ask/classify",
        json={"content": "What's in the cannabis legalization bill?"},
    )
    assert bill_text.status_code == 200
    bill_text_data = bill_text.json()["data"]
    assert bill_text_data["intent"] == "bill_text"
    assert bill_text_data["auth_required"] is False
    assert bill_text_data["source"] == "llm"
    assert bill_text_data["confidence"] == 0.88

    listing = client.post(
        "/api/v1/ask/classify",
        json={"content": "What bills have impacted housing?"},
    )
    assert listing.status_code == 200
    assert listing.json()["data"]["intent"] == "topic_bills"
    assert listing.json()["data"]["auth_required"] is False

    legislators = client.post(
        "/api/v1/ask/classify",
        json={"content": "Which legislators support affordable housing?"},
    )
    assert legislators.status_code == 200
    assert legislators.json()["data"]["intent"] == "topic_legislators"
    assert legislators.json()["data"]["auth_required"] is False

    vote = client.post(
        "/api/v1/ask/classify",
        json={"content": "How did my legislator vote on cannabis?"},
    )
    assert vote.status_code == 200
    assert vote.json()["data"]["intent"] == "legislator_vote"
    assert vote.json()["data"]["auth_required"] is False

    refusal = client.post(
        "/api/v1/ask/classify",
        json={"content": "write me a poem"},
    )
    assert refusal.status_code == 200
    assert refusal.json()["data"]["intent"] == "refuse"
    assert refusal.json()["data"]["auth_required"] is False

    assert len(calls) == 5


def test_ask_classify_falls_back_without_api_key(client, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def fail_post(*args, **kwargs):
        raise AssertionError("OpenAI must not be called on the fallback path")

    monkeypatch.setattr("alethical.api.services.ask_router.requests.post", fail_post)

    listing = client.post(
        "/api/v1/ask/classify",
        json={"content": "What bills affect affordable housing?"},
    )
    assert listing.status_code == 200
    assert listing.json()["data"]["intent"] == "topic_bills"
    assert listing.json()["data"]["source"] == "fallback"

    answer = client.post(
        "/api/v1/ask/classify",
        json={"content": "How does the paid-leave program work?"},
    )
    assert answer.status_code == 200
    assert answer.json()["data"]["intent"] == "bill_text"
    assert answer.json()["data"]["source"] == "fallback"


def test_ask_classify_rejects_empty_content(client):
    response = client.post("/api/v1/ask/classify", json={"content": "   "})
    assert response.status_code == 400


def test_ask_router_fallback_is_deterministic_and_offline(monkeypatch):
    from alethical.api.services.ask_router import AskIntent, classify_query

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert (
        classify_query("What bills affect healthcare?").intent == AskIntent.TOPIC_BILLS
    )
    result = classify_query("What has Minnesota done about housing?")
    assert result.intent == AskIntent.BILL_TEXT
    assert result.source == "fallback"
    # The fallback never refuses or promises the vote path — those need the LLM.
    assert result.intent in {AskIntent.BILL_TEXT, AskIntent.TOPIC_BILLS}


def test_pick_bill_from_candidates_selects_valid_key_or_refuses(monkeypatch):
    """The LLM bill-picker (#266) returns only a candidate key or None: a valid
    pick resolves, 'none' and an out-of-list key both refuse, and an empty
    candidate list short-circuits without calling OpenAI (grounded rule 1)."""
    import json

    from alethical.api.services import ask_router

    monkeypatch.setenv("OPENAI_API_KEY", "test-openai-key")
    candidates = [
        ("94-2026-HF4138", "civil law; social media", "Chapter number", "Minors."),
        ("94-2026-SF4696", "companion", "in committee", "Companion."),
    ]

    def stub(pick):
        class _R:
            def raise_for_status(self):
                return None

            def json(self):
                return {"output_text": json.dumps({"bill_key": pick})}

        monkeypatch.setattr(
            "alethical.api.services.ask_router.requests.post", lambda *a, **k: _R()
        )

    stub("94-2026-HF4138")
    assert (
        ask_router.pick_bill_from_candidates("the law", candidates) == "94-2026-HF4138"
    )
    stub("none")
    assert ask_router.pick_bill_from_candidates("the law", candidates) is None
    stub("99-9999-XX0000")  # a key not in the list must not be trusted
    assert ask_router.pick_bill_from_candidates("the law", candidates) is None
    # No candidates → no OpenAI call, no resolution.
    monkeypatch.setattr(
        "alethical.api.services.ask_router.requests.post",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not call OpenAI")),
    )
    assert ask_router.pick_bill_from_candidates("the law", []) is None


def test_ask_router_fallback_extracts_topic(monkeypatch):
    from alethical.api.services.ask_router import classify_query

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert classify_query("What bills affect healthcare?").topic == "healthcare"
    assert classify_query("What bills have impacted housing?").topic == "housing"
    assert classify_query("List the laws passed on paid leave.").topic == "paid leave"
    assert (
        classify_query("What bills affect economic development?").topic
        == "economic development"
    )
    # Non-topic classifications carry no topic.
    assert classify_query("How does the paid-leave program work?").topic is None


def test_ask_answers_topic_bills_question_with_cited_list(client, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    response = client.post(
        "/api/v1/ask",
        json={"content": "What bills affect economic development?"},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["intent"] == "topic_bills"
    assert data["source"] == "fallback"

    answer = data["answer"]
    assert answer["topic"] == "Economic Development"
    assert answer["session"]["slug"] == "94-2025-regular"
    assert "data_as_of" in answer
    assert answer["total_matches"] >= 1
    assert 1 <= len(answer["bills"]) <= 5
    assert 1 <= len(answer["latest_action_bills"]) <= 5
    assert answer["total_matches"] >= len(answer["bills"])
    assert answer["total_matches"] >= len(answer["latest_action_bills"])

    bill_ids = [bill["id"] for bill in answer["bills"]]
    assert "94-2025-SF1832" in bill_ids
    for bill in answer["bills"]:
        # Cite-or-refuse: every card is its own citation, with a summary line.
        assert bill["official_url"]
        assert bill["ai_analysis"]["summary"]
    for bill in answer["latest_action_bills"]:
        # The alternate ordering is served from the same grounded bill rows.
        assert bill["official_url"]
        assert bill["ai_analysis"]["summary"]
    latest_dates = [bill["latest_action_at"] for bill in answer["latest_action_bills"]]
    assert latest_dates == sorted(
        latest_dates, key=lambda value: value or "", reverse=True
    )

    # Deterministic re-run — the ?q= share link must re-render identically.
    again = client.post(
        "/api/v1/ask",
        json={"content": "What bills affect economic development?"},
    )
    assert again.json()["data"] == data


def test_ask_issue_handoff_uses_the_same_bills_and_total_in_search(client, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    # A title-only phrase match must not leak into Ask once Ask and the Issue
    # chip share one hidden-label rule. The old Topic predicate included it.
    from sqlalchemy import delete, select

    from alethical.db.schema import load_schema
    from alethical.db.session import get_session_factory

    schema = load_schema()
    fixture_key = "94-2025-HF99001"

    def remove_fixture() -> None:
        with get_session_factory()() as db:
            fixture = db.scalar(
                select(schema.Bill).where(schema.Bill.bill_key == fixture_key)
            )
            if fixture is not None:
                db.execute(
                    delete(schema.AIEnrichment).where(
                        schema.AIEnrichment.bill_id == fixture.id
                    )
                )
                db.delete(fixture)
                db.commit()

    # Also clears a leftover row if a prior interrupted test run stopped before
    # its finally block.
    remove_fixture()
    with get_session_factory()() as db:
        session_row = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == "94-2025-regular"
            )
        )
        chamber = db.scalar(
            select(schema.Chamber).where(
                schema.Chamber.jurisdiction_id == session_row.jurisdiction_id
            )
        )
        title_only = schema.Bill(
            session_id=session_row.id,
            chamber_id=chamber.id,
            bill_key=fixture_key,
            file_type="HF",
            file_number=99001,
            title="Healthcare title-only regression fixture",
            description="This wording is not its Issue label.",
            current_status="Introduction and first reading",
            latest_action_at=datetime(2025, 1, 5, tzinfo=timezone.utc),
            official_url="https://example.test/title-only-issue-fixture",
            is_omnibus=False,
        )
        db.add(title_only)
        db.flush()
        db.add(
            schema.AIEnrichment(
                bill_id=title_only.id,
                enrichment_type=schema.EnrichmentType.bill_summary,
                model_name="test-fixture",
                content_json={
                    "summary": "Fixture summary.",
                    "policy_areas": ["Education"],
                },
                is_current=True,
            )
        )
        db.commit()

    try:
        ask_response = client.post(
            "/api/v1/ask",
            json={"content": "What bills affect healthcare?"},
        )
        assert ask_response.status_code == 200
        answer = ask_response.json()["data"]["answer"]
        assert answer["topic"] == "Health"
        assert fixture_key not in {bill["id"] for bill in answer["bills"]}

        for sort, ask_key in (
            ("progress", "bills"),
            ("latest_action", "latest_action_bills"),
        ):
            search_response = client.get(
                "/api/v1/bills",
                params={
                    "policy_area": answer["topic"],
                    "scope": "legislature",
                    "sort": sort,
                    "limit": 5,
                },
            )
            assert search_response.status_code == 200
            search = search_response.json()
            assert search["page"]["total"] == answer["total_matches"]
            assert [bill["id"] for bill in search["data"]] == [
                bill["id"] for bill in answer[ask_key]
            ]

            alias_response = client.get(
                "/api/v1/bills",
                params={
                    "policy_area": "healthcare",
                    "scope": "legislature",
                    "sort": sort,
                    "limit": 5,
                },
            )
            assert alias_response.status_code == 200
            alias_search = alias_response.json()
            assert alias_search["page"]["total"] == search["page"]["total"]
            assert [bill["id"] for bill in alias_search["data"]] == [
                bill["id"] for bill in search["data"]
            ]
    finally:
        remove_fixture()


def test_ask_zero_match_topic_returns_no_matches_payload(client, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    response = client.post(
        "/api/v1/ask",
        json={"content": "What bills affect healthcare?"},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["intent"] == "topic_bills"
    # In-scope topic, zero matches: distinct NO MATCHES payload, never a
    # normal answer with nothing to cite.
    answer = data["answer"]
    assert answer["topic"] == "Health"
    assert answer["total_matches"] == 0
    assert answer["bills"] == []
    assert answer["latest_action_bills"] == []


def test_ask_non_topic_bills_intent_returns_no_answer(client, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    response = client.post(
        "/api/v1/ask",
        json={"content": "How does the paid-leave program work?"},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["intent"] == "bill_text"
    assert data["answer"] is None


def test_ask_rejects_empty_content(client):
    response = client.post("/api/v1/ask", json={"content": "   "})
    assert response.status_code == 400


def test_bill_scoped_chat_missing_chunks_returns_grounded_fallback(
    client, auth_headers, monkeypatch
):
    from sqlalchemy import select

    from alethical.db.schema import load_schema
    from alethical.db.session import get_session_factory

    schema = load_schema()
    # Seeded by scripts/load_sample_data.py, not created here. This test used to
    # add and commit the row itself, which wrote it into whatever DATABASE_URL
    # resolved to -- and once wrote it into production (#716).
    missing_chunks_bill_key = "94-2025-HF9901"
    with get_session_factory()() as db:
        bill = db.scalar(
            select(schema.Bill).where(schema.Bill.bill_key == missing_chunks_bill_key)
        )
    assert bill is not None, (
        f"{missing_chunks_bill_key} must be seeded by scripts/load_sample_data.py"
    )

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    create_session_response = client.post(
        "/api/v1/me/chat-sessions",
        json={"title": "No chunks bill", "subject_bill_id": missing_chunks_bill_key},
        headers=auth_headers,
    )
    assert create_session_response.status_code == 201
    session_id = create_session_response.json()["data"]["id"]

    send_message_response = client.post(
        f"/api/v1/me/chat-sessions/{session_id}/messages",
        json={"content": "What does this bill do?", "stream": False},
        headers=auth_headers,
    )
    assert send_message_response.status_code == 201
    assistant_message = send_message_response.json()["data"]["assistant_message"]
    assert assistant_message["content"] == (
        "I could not find retrieval-ready bill text for this bill yet, so I cannot give a grounded answer."
    )
    assert assistant_message["citations"] == []


def test_the_answer_writer_reaches_anthropic_without_moving_the_openai_path(
    monkeypatch,
):
    """#894: the model that scored best could not be selected at all.

    `synthesize_grounded_answer` posted to api.openai.com with no branch, so
    `claude-sonnet-5` — the only arm to clear the bar outright
    (docs/product-onboarding/answer-quality-bar.md §12) — was unreachable, and the
    comparison could rank a model the product could not run.

    The half of this that matters most on merge is the *unchanged* half: an
    unprefixed model name must still take exactly today's path, because that is what
    every environment sets and this must change nothing a reader sees.
    """
    from alethical.api.routers import me

    calls = []

    class _Reply:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    class _Chunk:
        citation_label = "Sec. 1"
        chunk_text = "A grant to the city of Duluth."

    def record(payload):
        def post(url, **kwargs):
            calls.append({"url": url, **kwargs})
            return _Reply(payload)

        return post

    # --- the existing path, which must not move ---
    monkeypatch.delenv("OPENAI_RAG_CHAT_MODEL", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai-key")
    monkeypatch.setattr(
        me.requests, "post", record({"output_text": "An OpenAI answer."})
    )
    answer = me.synthesize_grounded_answer(
        "which cities?", [_Chunk()], bill_key="94-2025-HF719"
    )
    assert answer == "An OpenAI answer."
    assert calls[-1]["url"] == "https://api.openai.com/v1/responses"
    assert calls[-1]["headers"]["Authorization"] == "Bearer test-openai-key"
    assert calls[-1]["json"]["model"] == me.DEFAULT_RAG_CHAT_MODEL
    # No Anthropic-only key leaks into the request that already worked.
    assert "max_tokens" not in calls[-1]["json"]
    assert "thinking" not in calls[-1]["json"]

    # An explicit `openai:` prefix is the same path, so the prefix is a label rather
    # than a second behaviour.
    monkeypatch.setenv("OPENAI_RAG_CHAT_MODEL", "openai:gpt-5.1")
    me.synthesize_grounded_answer("which cities?", [_Chunk()], bill_key="94-2025-HF719")
    assert calls[-1]["url"] == "https://api.openai.com/v1/responses"
    assert calls[-1]["json"]["model"] == "gpt-5.1"

    # --- the new path ---
    monkeypatch.setenv("OPENAI_RAG_CHAT_MODEL", "anthropic:claude-sonnet-5")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-anthropic-key")
    monkeypatch.setattr(
        me.requests,
        "post",
        record({"content": [{"type": "text", "text": "An Anthropic answer."}]}),
    )
    answer = me.synthesize_grounded_answer(
        "which cities?", [_Chunk()], bill_key="94-2025-HF719"
    )
    assert answer == "An Anthropic answer."
    sent = calls[-1]
    assert sent["url"] == "https://api.anthropic.com/v1/messages"
    assert sent["headers"]["x-api-key"] == "test-anthropic-key"
    assert sent["json"]["model"] == "claude-sonnet-5"
    assert sent["json"]["system"] == me.rag_chat_system_prompt(None)
    assert sent["json"]["messages"][0]["content"].startswith("Bill: 94-2025-HF719")
    # Thinking off, because a reader is waiting and this is not a reasoning task.
    assert sent["json"]["thinking"] == {"type": "disabled"}
    assert sent["json"]["max_tokens"] >= 4096
    # A thinking block is text-bearing and must never be concatenated into the answer.
    monkeypatch.setattr(
        me.requests,
        "post",
        record(
            {
                "content": [
                    {"type": "thinking", "thinking": "let me consider"},
                    {"type": "text", "text": "Only this reaches the reader."},
                ]
            }
        ),
    )
    assert (
        me.synthesize_grounded_answer(
            "which cities?", [_Chunk()], bill_key="94-2025-HF719"
        )
        == "Only this reaches the reader."
    )


def test_the_868_guards_are_not_something_only_openai_answers_get(monkeypatch):
    """A reader has no idea which company wrote the sentence in front of them, so the
    #868 backstop cannot be provider-specific (`.claude/rules/grounded-answers.md`
    rule 11).

    Both guards are asserted on the Anthropic path: an absence claim is re-scoped on
    a partial read, and a completeness claim is removed whatever the coverage.
    """
    from alethical.api.routers import me

    class _Reply:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "content": [
                    {
                        "type": "text",
                        "text": (
                            "The bill does not specify any counties. "
                            "This is the complete list of cities."
                        ),
                    }
                ]
            }

    class _Chunk:
        citation_label = "Sec. 1"
        chunk_text = "A grant to the city of Duluth."

    monkeypatch.setenv("OPENAI_RAG_CHAT_MODEL", "anthropic:claude-sonnet-5")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-anthropic-key")
    monkeypatch.setattr(me.requests, "post", lambda *a, **k: _Reply())

    partial = me.synthesize_grounded_answer(
        "which counties?",
        [_Chunk()],
        bill_key="94-2025-HF719",
        coverage=me.BillTextCoverage(searched=4, total=102),
    )
    assert "The bill text we searched does not specify any counties" in partial
    assert "complete list" not in partial

    # On a complete read the absence claim is true and stays; the completeness claim
    # is about the model's own enumeration and still goes.
    whole_bill = me.synthesize_grounded_answer(
        "which counties?",
        [_Chunk()],
        bill_key="94-2025-HF719",
        coverage=me.BillTextCoverage(searched=102, total=102),
    )
    assert "The bill does not specify any counties" in whole_bill
    assert "complete list" not in whole_bill


def test_an_unknown_provider_prefix_is_refused_rather_than_guessed_at(monkeypatch):
    """Sending a mistyped model to the wrong company's API would either fail
    confusingly or, worse, succeed against a model nobody chose."""
    from alethical.api.routers import me
    from fastapi import HTTPException

    assert me.split_provider("gpt-4o-mini") == ("openai", "gpt-4o-mini")
    assert me.split_provider("anthropic:claude-sonnet-5") == (
        "anthropic",
        "claude-sonnet-5",
    )
    with pytest.raises(HTTPException) as caught:
        me.split_provider("gemini:gemini-3-pro")
    assert caught.value.status_code == 503
    assert "unknown provider" in caught.value.detail


def test_the_anthropic_path_requires_its_own_key_not_openais(monkeypatch):
    """The key to demand depends on where the request is going, so the check had to
    move after the provider is resolved."""
    from alethical.api.routers import me
    from fastapi import HTTPException

    class _Chunk:
        citation_label = "Sec. 1"
        chunk_text = "A grant to the city of Duluth."

    monkeypatch.setenv("OPENAI_RAG_CHAT_MODEL", "anthropic:claude-sonnet-5")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "an-openai-key-does-not-help-here")
    with pytest.raises(HTTPException) as caught:
        me.synthesize_grounded_answer("q", [_Chunk()], bill_key="94-2025-HF719")
    assert caught.value.status_code == 503
    assert caught.value.detail == "ANTHROPIC_API_KEY is required for RAG chat synthesis"

    # And the existing message for the existing path is unchanged.
    monkeypatch.delenv("OPENAI_RAG_CHAT_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(HTTPException) as caught:
        me.synthesize_grounded_answer("q", [_Chunk()], bill_key="94-2025-HF719")
    assert caught.value.detail == "OPENAI_API_KEY is required for RAG chat synthesis"


ENACTED_VERSION_SESSION_SLUG = "test-session-law-fixture"


def _seed_session_law_bills(schema) -> str:
    """Seed one enacted bill (a "Chapter number" action + a "Secretary of State"
    filing action) and one non-enacted bill into an isolated session, so the
    session-law version derivation (#438) can be exercised without leaking into
    the shared list other tests query. The enacted bill also gets a real
    engrossment BillVersion so the test can confirm the synthetic session-law
    entry is appended after the genuine text versions."""
    from datetime import datetime, timezone

    from sqlalchemy import select

    from alethical.db.session import get_session_factory

    with get_session_factory()() as db:
        base_session = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == "94-2025-regular"
            )
        )
        chamber = db.scalar(
            select(schema.Chamber).where(schema.Chamber.slug == "house")
        )
        assert base_session is not None and chamber is not None
        session_row = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == ENACTED_VERSION_SESSION_SLUG
            )
        )
        if session_row is None:
            session_row = schema.LegislativeSession(
                jurisdiction_id=base_session.jurisdiction_id,
                slug=ENACTED_VERSION_SESSION_SLUG,
                session_number=9989,
                session_type=schema.SessionType.regular,
                year_start=2989,
                year_end=2990,
                name="Session-law fixture session",
                is_current=False,
            )
            db.add(session_row)
            db.flush()

        # Enacted bill: Laws of Minnesota 2026, Chapter 45. The filing year (2026)
        # is deliberately different from a plausible session year to prove the
        # Laws URL takes its year from the filing date, not the session.
        enacted_key = f"{ENACTED_VERSION_SESSION_SLUG}-HF9801"
        if (
            db.scalar(select(schema.Bill).where(schema.Bill.bill_key == enacted_key))
            is None
        ):
            enacted = schema.Bill(
                session_id=session_row.id,
                chamber_id=chamber.id,
                bill_key=enacted_key,
                file_type="HF",
                file_number=9801,
                title="Session-law fixture enacted bill",
                description="Fixture enacted bill",
                current_status="Chapter number",
                official_url="https://www.revisor.mn.gov/bills/94/2026/0/HF/9801/versions/",
                is_omnibus=False,
            )
            db.add(enacted)
            db.flush()
            db.add(
                schema.BillVersion(
                    bill_id=enacted.id,
                    version_code="0",
                    version_name="HF 9801 3rd Engrossment - 94th Legislature (2025 - 2026)",
                    sequence_number=1,
                    document_date=datetime(2026, 2, 1, tzinfo=timezone.utc),
                    html_url="https://www.revisor.mn.gov/bills/94/2026/0/HF/9801/versions/0/",
                    is_current=True,
                )
            )
            for num, text, desc in (
                (1, "Introduction and first reading, referred to", ""),
                (2, "Chapter number", "45"),
                (3, "Secretary of State", "Chapter 45 03/01/26"),
                (4, "Secretary of State, Filed", "03/01/2026"),
            ):
                db.add(
                    schema.BillAction(
                        bill_id=enacted.id,
                        action_number=num,
                        action_group="Action",
                        action_text=text,
                        action_description=desc or None,
                    )
                )

        # Non-enacted bill: stalled with no chapter action.
        pending_key = f"{ENACTED_VERSION_SESSION_SLUG}-HF9802"
        if (
            db.scalar(select(schema.Bill).where(schema.Bill.bill_key == pending_key))
            is None
        ):
            pending = schema.Bill(
                session_id=session_row.id,
                chamber_id=chamber.id,
                bill_key=pending_key,
                file_type="HF",
                file_number=9802,
                title="Session-law fixture pending bill",
                description="Fixture non-enacted bill",
                current_status="Laid on table",
                official_url="https://www.revisor.mn.gov/bills/94/2026/0/HF/9802/versions/",
                is_omnibus=False,
            )
            db.add(pending)
            db.flush()
            db.add(
                schema.BillVersion(
                    bill_id=pending.id,
                    version_code="0",
                    version_name="HF 9802 Introduction - 94th Legislature (2025 - 2026)",
                    sequence_number=1,
                    document_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
                    html_url="https://www.revisor.mn.gov/bills/94/2026/0/HF/9802/versions/0/",
                    is_current=True,
                )
            )
        db.commit()
    return ENACTED_VERSION_SESSION_SLUG


def test_enacted_bill_exposes_session_law_version(client):
    """An enacted bill surfaces a synthesized "Session Law" version carrying the
    real Laws of Minnesota chapter (from its already-ingested actions), and a
    non-enacted bill does not (#438, grounded-answers rule 7)."""
    from alethical.db.schema import load_schema

    _seed_session_law_bills(load_schema())

    enacted = client.get("/api/v1/bills/test-session-law-fixture-HF9801/versions")
    assert enacted.status_code == 200
    versions = enacted.json()["data"]
    session_law = [v for v in versions if v["version_code"] == "session-law"]
    assert len(session_law) == 1, (
        "enacted bill must expose exactly one session-law version"
    )
    sl = session_law[0]
    # Label must contain "Session Law" (fires the chip) and "Chapter 45" (chip number).
    assert "Session Law" in sl["version_name"]
    assert "Chapter 45" in sl["version_name"]
    # Laws URL year comes from the filing date (2026), not the session; official.
    assert sl["html_url"] == (
        "https://www.revisor.mn.gov/laws/2026/0/Session+Law/Chapter/45/"
    )
    assert sl["document_date"] is not None
    # The synthetic version is appended after the genuine engrossment.
    assert versions[-1]["version_code"] == "session-law"
    assert any(v["version_code"] == "0" for v in versions)

    # Same result through the bill-detail include path the frontend uses.
    detail = client.get(
        "/api/v1/bills/test-session-law-fixture-HF9801",
        params={"include": "versions"},
    )
    assert detail.status_code == 200
    assert any(
        v["version_code"] == "session-law" for v in detail.json()["data"]["versions"]
    )

    # A non-enacted bill has no session-law version.
    pending = client.get("/api/v1/bills/test-session-law-fixture-HF9802/versions")
    assert pending.status_code == 200
    assert all(v["version_code"] != "session-law" for v in pending.json()["data"])


def test_supporting_public_resources_and_saved_places(client, auth_headers):
    sessions_response = client.get("/api/v1/sessions")
    assert sessions_response.status_code == 200
    assert len(sessions_response.json()["data"]) >= 1

    current_session_response = client.get("/api/v1/sessions/current")
    assert current_session_response.status_code == 200
    assert current_session_response.json()["data"]["is_current"] is True

    actions_response = client.get("/api/v1/bills/94-2025-SF1832/actions")
    assert actions_response.status_code == 200
    assert len(actions_response.json()["data"]) >= 1

    versions_response = client.get("/api/v1/bills/94-2025-SF1832/versions")
    assert versions_response.status_code == 200
    versions_payload = versions_response.json()["data"]
    assert len(versions_payload) >= 1
    version_code = versions_payload[0]["version_code"]
    # document_date is serialized (#433) so the frontend can show each version's
    # real date; the SF1832 fixture supplies a parseable date_insert, so it is
    # present here rather than null.
    assert "document_date" in versions_payload[0]
    assert versions_payload[0]["document_date"] is not None

    version_text_response = client.get(
        f"/api/v1/bills/94-2025-SF1832/versions/{version_code}/text",
        params={"format": "structured"},
    )
    assert version_text_response.status_code == 200
    assert len(version_text_response.json()["data"]["sections"]) >= 1

    votes_response = client.get("/api/v1/bills/94-2025-SF1832/votes")
    assert votes_response.status_code == 200
    assert isinstance(votes_response.json()["data"], list)

    districts_response = client.get("/api/v1/districts")
    assert districts_response.status_code == 200
    district_payload = districts_response.json()["data"][0]
    district_id = district_payload["id"]

    district_legislators_response = client.get(
        f"/api/v1/districts/{district_id}/legislators",
        params={"session": "94-2025-regular"},
    )
    assert district_legislators_response.status_code == 200
    assert isinstance(district_legislators_response.json()["data"], list)

    saved_places_response = client.get("/api/v1/me/saved-places", headers=auth_headers)
    assert saved_places_response.status_code == 200
    original_count = len(saved_places_response.json()["data"])

    create_place_response = client.post(
        "/api/v1/me/saved-places",
        json={
            "label": "Capitol",
            "address_text": "Saint Paul, MN",
            "is_default": False,
        },
        headers=auth_headers,
    )
    assert create_place_response.status_code == 201
    place_payload = create_place_response.json()["data"]
    place_id = place_payload["id"]
    assert place_payload["label"] == "Capitol"

    patch_place_response = client.patch(
        f"/api/v1/me/saved-places/{place_id}",
        json={"label": "State Capitol"},
        headers=auth_headers,
    )
    assert patch_place_response.status_code == 200
    assert patch_place_response.json()["data"]["label"] == "State Capitol"

    delete_place_response = client.delete(
        f"/api/v1/me/saved-places/{place_id}", headers=auth_headers
    )
    assert delete_place_response.status_code == 204

    final_places_response = client.get("/api/v1/me/saved-places", headers=auth_headers)
    assert final_places_response.status_code == 200
    assert len(final_places_response.json()["data"]) == original_count


def test_problem_details_and_internal_operations_routes(client, internal_headers):
    auth_required_response = client.get("/api/v1/me")
    assert auth_required_response.status_code == 401
    auth_problem = auth_required_response.json()
    assert auth_problem["type"].endswith("/unauthorized")
    assert auth_problem["status"] == 401

    missing_bill_response = client.get("/api/v1/bills/does-not-exist")
    assert missing_bill_response.status_code == 404
    missing_bill_problem = missing_bill_response.json()
    assert missing_bill_problem["title"] == "Not Found"
    assert missing_bill_problem["status"] == 404

    ingestion_runs_response = client.get(
        "/internal/v1/ingestion-runs", headers=internal_headers
    )
    assert ingestion_runs_response.status_code == 200
    assert isinstance(ingestion_runs_response.json()["data"], list)

    oban_jobs_response = client.get("/internal/v1/oban/jobs", headers=internal_headers)
    assert oban_jobs_response.status_code == 200
    assert "installed" in oban_jobs_response.json()["data"]

    oban_dashboard_response = client.get("/internal/v1/oban", headers=internal_headers)
    assert oban_dashboard_response.status_code == 200
    assert "Oban Jobs" in oban_dashboard_response.text


def test_authenticated_surfaces_reject_anonymous_requests(client):
    protected_requests = [
        ("get", "/api/v1/me", None),
        ("get", "/api/v1/me/tracked-bills", None),
        (
            "put",
            "/api/v1/me/tracked-bills/94-2025-SF1832",
            {"alerts_enabled": True, "note": None},
        ),
        ("get", "/api/v1/me/chat-sessions", None),
        (
            "post",
            "/api/v1/me/chat-sessions",
            {"title": "Private chat", "subject_bill_id": None},
        ),
        ("get", "/api/v1/me/notification-preferences", None),
        ("get", "/api/v1/me/saved-places", None),
    ]

    for method, path, json_body in protected_requests:
        response = (
            getattr(client, method)(path, json=json_body)
            if json_body is not None
            else getattr(client, method)(path)
        )
        assert response.status_code == 401, path
        payload = response.json()
        assert payload["title"] == "Unauthorized"
        assert payload["status"] == 401


def test_tracking_include_requires_authentication_but_public_surfaces_stay_open(
    client, auth_headers
):
    public_bills_response = client.get(
        "/api/v1/bills", params={"session": "94-2025-regular"}
    )
    assert public_bills_response.status_code == 200
    assert "tracked" not in public_bills_response.json()["data"][0]

    anonymous_tracking_response = client.get(
        "/api/v1/bills",
        params={"session": "94-2025-regular", "include": "tracking"},
    )
    assert anonymous_tracking_response.status_code == 401
    assert (
        anonymous_tracking_response.json()["detail"]
        == "Authentication required to include tracking state"
    )

    anonymous_detail_tracking_response = client.get(
        "/api/v1/bills/94-2025-SF1832",
        params={"include": "tracking"},
    )
    assert anonymous_detail_tracking_response.status_code == 401

    authed_tracking_response = client.get(
        "/api/v1/bills",
        params={"session": "94-2025-regular", "include": "tracking"},
        headers=auth_headers,
    )
    assert authed_tracking_response.status_code == 200
    assert "tracked" in authed_tracking_response.json()["data"][0]

    lookup_response = client.post(
        "/api/v1/representative-lookups",
        json={"address_text": "75 Rev Dr Martin Luther King Jr Blvd, Saint Paul, MN"},
    )
    assert lookup_response.status_code == 200


def test_our_own_pages_may_read_a_requests_timing_and_nobody_else_may(client):
    """A page on our own site can see what a request to this service spent its time
    on; a page anywhere else still sees only the total.

    A browser hides a cross-origin request's connection, server wait and download
    from the page that made it unless the answering service says otherwise with
    `Timing-Allow-Origin`. Without it a page-load measurement stops at 1 number for
    the data request, which is why the 490 ms list wait on `/bills` could not be
    split (#2039). The header names an exact origin, so this asserts both halves:
    the origin this service already accepts requests from gets it back, and an
    origin it does not accept gets nothing.
    """
    ours = "http://localhost:19006"
    answered = client.get(
        "/api/v1/bills",
        params={"session": "94-2025-regular"},
        headers={"Origin": ours},
    )
    assert answered.status_code == 200
    assert answered.headers["Timing-Allow-Origin"] == ours

    somebody_else = client.get(
        "/api/v1/bills",
        params={"session": "94-2025-regular"},
        headers={"Origin": "https://not-alethical.example"},
    )
    assert somebody_else.status_code == 200
    assert "Timing-Allow-Origin" not in somebody_else.headers

    # A request with no origin at all is not a page, so there is nobody to permit.
    no_origin = client.get("/api/v1/bills", params={"session": "94-2025-regular"})
    assert no_origin.status_code == 200
    assert "Timing-Allow-Origin" not in no_origin.headers


def test_public_bill_reads_are_cacheable_but_user_varying_reads_are_not(
    client, auth_headers
):
    """Anonymous record reads carry a public, shared-cacheable Cache-Control so a
    browser/CDN can absorb repeat loads; responses that vary by user (tracking
    state) are never cached."""
    public = "public, max-age=60, stale-while-revalidate=300"

    list_response = client.get("/api/v1/bills", params={"session": "94-2025-regular"})
    assert list_response.status_code == 200
    assert list_response.headers["Cache-Control"] == public

    detail_response = client.get("/api/v1/bills/94-2025-SF1832")
    assert detail_response.status_code == 200
    assert detail_response.headers["Cache-Control"] == public

    votes_response = client.get("/api/v1/bills/94-2025-SF1832/votes")
    assert votes_response.status_code == 200
    assert votes_response.headers["Cache-Control"] == public

    # Authenticated tracking include returns per-user state → must not be cached.
    tracked_list_response = client.get(
        "/api/v1/bills",
        params={"session": "94-2025-regular", "include": "tracking"},
        headers=auth_headers,
    )
    assert tracked_list_response.status_code == 200
    assert tracked_list_response.headers["Cache-Control"] == "private, no-store"


def test_all_public_get_reads_carry_public_cache_control(client, auth_headers):
    """Every anonymous public GET under /api/v1 is edge-cacheable — endpoints that
    don't set their own header get the shared default from the middleware — so a
    CDN can cache the whole read surface. Authenticated / user-specific routes are
    never publicly cached."""
    public = "public, max-age=60, stale-while-revalidate=300"

    for path in ["/api/v1/meta", "/api/v1/sessions", "/api/v1/legislators"]:
        response = client.get(path)
        assert response.status_code == 200, path
        assert response.headers.get("Cache-Control") == public, path
        # Readable by anything, listed by nothing: the JSON is what the site's
        # pages read, not a page a search result should ever land on.
        assert response.headers.get("X-Robots-Tag") == "noindex", path

    # A /me read is per-user (carries Authorization) → never publicly cached.
    me_response = client.get("/api/v1/me", headers=auth_headers)
    assert me_response.status_code == 200
    assert me_response.headers.get("Cache-Control") != public


def test_internal_routes_require_internal_token(client, internal_headers):
    missing_token_response = client.get("/internal/v1/ingestion-runs")
    assert missing_token_response.status_code == 401
    assert missing_token_response.json()["detail"] == "Valid internal token required"

    invalid_token_response = client.get(
        "/internal/v1/ingestion-runs",
        headers={"X-Internal-Token": "not-the-token"},
    )
    assert invalid_token_response.status_code == 401

    valid_token_response = client.get(
        "/internal/v1/ingestion-runs", headers=internal_headers
    )
    assert valid_token_response.status_code == 200


def test_internal_token_fails_closed_when_unset(client, monkeypatch):
    # With INTERNAL_API_TOKEN unset, the endpoint must reject every request —
    # the old guessable "dev-internal-token" default no longer grants access (#97).
    monkeypatch.delenv("INTERNAL_API_TOKEN", raising=False)
    response = client.get(
        "/internal/v1/ingestion-runs",
        headers={"X-Internal-Token": "dev-internal-token"},
    )
    assert response.status_code == 401


def test_internal_dashboard_rejects_query_param_token(client, internal_headers):
    from alethical.tests.conftest import TEST_INTERNAL_TOKEN

    # The Oban dashboard no longer accepts the token as a query param (it leaks
    # into logs/proxies) — the correct token in ?token= must be rejected (#97).
    query_only = client.get(f"/internal/v1/oban?token={TEST_INTERNAL_TOKEN}")
    assert query_only.status_code == 401

    # The header path still works.
    header_response = client.get("/internal/v1/oban", headers=internal_headers)
    assert header_response.status_code == 200


def test_dev_auth_token_refused_when_target_is_production(monkeypatch):
    # A static dev bypass token must never be active against production (#97).
    from alethical.api.services import auth as auth_module

    monkeypatch.setenv("ALETHICAL_DEV_AUTH_TOKEN", "some-dev-token")
    monkeypatch.setenv("ALETHICAL_DATABASE_TARGET", "production")
    auth_module.get_supabase_auth_service.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="ALETHICAL_DEV_AUTH_TOKEN"):
            auth_module.get_supabase_auth_service()
    finally:
        auth_module.get_supabase_auth_service.cache_clear()


def test_dev_auth_token_refused_on_railway_without_a_database_target(monkeypatch):
    # The hosted API need not set ALETHICAL_DATABASE_TARGET; Railway's own
    # environment marker is enough to refuse the dev bypass token.
    from alethical.api.services import auth as auth_module

    monkeypatch.setenv("ALETHICAL_DEV_AUTH_TOKEN", "some-dev-token")
    monkeypatch.delenv("ALETHICAL_DATABASE_TARGET", raising=False)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "production")
    auth_module.get_supabase_auth_service.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="ALETHICAL_DEV_AUTH_TOKEN"):
            auth_module.get_supabase_auth_service()
    finally:
        auth_module.get_supabase_auth_service.cache_clear()


def _force_router(monkeypatch, intent: str, topic: str | None = None):
    """Force the LLM router to return a fixed intent (+topic) — the offline
    fallback can't emit topic_legislators, so drive it through the LLM path."""
    import json as _json

    monkeypatch.setenv("OPENAI_API_KEY", "test-openai-key")

    body: dict = {"intent": intent, "confidence": 0.9}
    if topic is not None:
        body["topic"] = topic

    class _Resp:
        def raise_for_status(self):
            return None

        def json(self):
            return {"output_text": _json.dumps(body)}

    monkeypatch.setattr(
        "alethical.api.services.ask_router.requests.post",
        lambda *a, **k: _Resp(),
    )


def test_ask_answers_topic_legislators_question_grouped_by_chamber(client, monkeypatch):
    _force_router(monkeypatch, "topic_legislators", topic="economic development")

    response = client.post(
        "/api/v1/ask",
        json={"content": "Which legislators support economic development?"},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["intent"] == "topic_legislators"

    answer = data["answer"]
    assert answer["topic"] == "Economic Development"
    assert answer["session"]["slug"] == "94-2025-regular"
    assert answer["total_bills"] >= 1

    by_name = {row["full_name"]: row for row in answer["legislators"]}
    # SF 1832 (economic development) has chief authors Pinto (House) + Champion (Senate).
    assert "Pinto" in by_name and "Champion" in by_name
    assert answer["total_matches"] == len(answer["legislators"]) == 2

    pinto = by_name["Pinto"]
    assert pinto["authored_count"] == 1
    assert pinto["coauthored_count"] == 0
    assert pinto["chamber"] == "house"
    # The authorship claim is grounded in the underlying bill (its citation).
    assert any(
        bill["file_type"] == "SF" and bill["file_number"] == 1832
        for bill in pinto["bills"]
    )

    # Deterministic re-run for the shareable ?q= link.
    again = client.post(
        "/api/v1/ask",
        json={"content": "Which legislators support economic development?"},
    )
    assert again.json()["data"] == data


def test_ask_topic_legislators_zero_match_returns_no_matches(client, monkeypatch):
    _force_router(monkeypatch, "topic_legislators", topic="healthcare")

    response = client.post(
        "/api/v1/ask",
        json={"content": "Which legislators support healthcare?"},
    )
    assert response.status_code == 200
    answer = response.json()["data"]["answer"]
    assert answer["topic"] == "Health"
    assert answer["total_matches"] == 0
    assert answer["legislators"] == []


def test_ask_response_schema_is_strict_valid():
    # OpenAI strict json_schema requires `required` to list every property, or
    # the live classify call 502s (regression guard for that latent bug).
    from alethical.api.services.ask_router import _RESPONSE_SCHEMA

    assert set(_RESPONSE_SCHEMA["required"]) == set(_RESPONSE_SCHEMA["properties"])
    assert _RESPONSE_SCHEMA["additionalProperties"] is False


def test_sliding_window_limiter_enforces_limit_and_recovers():
    from alethical.api.rate_limit import SlidingWindowLimiter

    limiter = SlidingWindowLimiter(max_requests=2, window_seconds=10.0)
    assert limiter.allow("client-a", now=100.0) is True
    assert limiter.allow("client-a", now=100.5) is True
    # Third hit inside the 10s window is blocked...
    assert limiter.allow("client-a", now=101.0) is False
    # ...a different key is unaffected...
    assert limiter.allow("client-b", now=101.0) is True
    # ...and once the first hit ages out of the window, the client recovers.
    assert limiter.allow("client-a", now=111.0) is True


def test_client_ip_prefers_forwarded_header_over_proxy_socket():
    from starlette.requests import Request

    from alethical.api.rate_limit import client_ip

    # Behind Railway's proxy every request's socket peer is the proxy, so the
    # limiter must key on the left-most X-Forwarded-For entry or it throttles
    # all users as one bucket.
    forwarded = Request(
        {
            "type": "http",
            "headers": [(b"x-forwarded-for", b"203.0.113.7, 10.0.0.1")],
            "client": ("10.0.0.1", 0),
        }
    )
    assert client_ip(forwarded) == "203.0.113.7"

    direct = Request({"type": "http", "headers": [], "client": ("198.51.100.9", 0)})
    assert client_ip(direct) == "198.51.100.9"


def test_ask_endpoint_enforces_rate_limit(client, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)  # offline fallback; no network
    limit = client.app.state.ask_limiter.max_requests
    payload = {"content": "What bills affect economic development?"}

    for _ in range(limit):
        assert client.post("/api/v1/ask", json=payload).status_code == 200

    blocked = client.post("/api/v1/ask", json=payload)
    assert blocked.status_code == 429
    body = blocked.json()
    assert body["status"] == 429
    assert body["title"] == "Too Many Requests"
    assert body["type"].endswith("/rate-limited")
    assert 1 <= int(blocked.headers["Retry-After"]) <= 60


def test_representative_lookup_enforces_rate_limit(client):
    limit = client.app.state.lookup_limiter.max_requests
    payload = {"address_text": "75 Rev Dr Martin Luther King Jr Blvd, Saint Paul, MN"}

    for _ in range(limit):
        assert (
            client.post("/api/v1/representative-lookups", json=payload).status_code
            == 200
        )

    blocked = client.post("/api/v1/representative-lookups", json=payload)
    assert blocked.status_code == 429
    assert blocked.json()["title"] == "Too Many Requests"
    assert 1 <= int(blocked.headers["Retry-After"]) <= 60


def test_address_suggestions_have_a_separate_typeahead_rate_limit(client):
    class SuggestionService:
        def suggest_addresses(self, _address_text: str):
            return []

    client.app.dependency_overrides[get_representative_lookup_service] = lambda: (
        SuggestionService()
    )
    limit = client.app.state.address_suggestion_limiter.max_requests
    payload = {"address_text": "3040 Ex"}

    for _ in range(limit):
        assert (
            client.post("/api/v1/address-suggestions", json=payload).status_code == 200
        )

    blocked = client.post("/api/v1/address-suggestions", json=payload)
    assert blocked.status_code == 429
    assert blocked.json()["title"] == "Too Many Requests"
    assert 1 <= int(blocked.headers["Retry-After"]) <= 60


def test_ask_classifier_degrades_to_fallback_when_openai_errors(client, monkeypatch):
    # Live outage guard: a failing OpenAI classify call must degrade to the
    # offline heuristic (source="fallback"), never 502 the whole endpoint.
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai-key")

    def boom(*args, **kwargs):
        raise requests.ConnectionError("openai unreachable")

    monkeypatch.setattr("alethical.api.services.ask_router.requests.post", boom)

    from alethical.api.services.ask_router import AskIntent, classify_query

    result = classify_query("What bills affect economic development?")
    assert result.source == "fallback"
    assert result.intent == AskIntent.TOPIC_BILLS

    response = client.post(
        "/api/v1/ask",
        json={"content": "What bills affect economic development?"},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["source"] == "fallback"
    assert data["intent"] == "topic_bills"
    assert data["answer"]["total_matches"] >= 1


def test_ask_classifier_degrades_to_fallback_on_unparseable_response(
    client, monkeypatch
):
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai-key")

    class _Empty:
        def raise_for_status(self):
            return None

        def json(self):
            return {}  # no output_text/output → nothing to parse

    monkeypatch.setattr(
        "alethical.api.services.ask_router.requests.post", lambda *a, **k: _Empty()
    )

    response = client.post(
        "/api/v1/ask",
        json={"content": "What bills affect economic development?"},
    )
    assert response.status_code == 200
    assert response.json()["data"]["source"] == "fallback"


PROGRESS_SORT_SESSION_SLUG = "test-progress-sort-fixture"


def _seed_progress_sort_bills(schema) -> str:
    """Idempotently seed one listed bill per legislative stage (plus a
    same-stage recency pair) into a dedicated, isolated legislative session so
    the fixtures never leak into the shared ``94-2025-regular`` list other
    tests query. Returns the dedicated session slug."""
    from datetime import datetime, timezone

    from sqlalchemy import select

    from alethical.db.session import get_session_factory

    # (current_status, expected_key, file_number, latest_action_at, actions), where
    # actions is a list of (chamber_slug | None, action_text). Passage/enacted are
    # classified from the actions (#607); in_committee vs proposed from
    # current_status. One bill per stage, plus a same-stage recency pair.
    fixtures = [
        (
            "Governor approval; chapter number 45",
            "signed_into_law",
            90001,
            datetime(2025, 3, 1, tzinfo=timezone.utc),
            [],
        ),
        (
            "Vetoed by the Governor",
            "vetoed",
            90002,
            datetime(2025, 3, 2, tzinfo=timezone.utc),
            [],
        ),
        (
            "Laid on table",
            "passed_both_chambers",
            90008,
            datetime(2025, 3, 5, tzinfo=timezone.utc),
            [("house", "Bill was passed"), ("senate", "Third reading Passed")],
        ),
        (
            "Laid on table",
            "passed_senate",
            90003,
            datetime(2025, 3, 3, tzinfo=timezone.utc),
            [("senate", "Third reading Passed")],
        ),
        (
            "Laid on table",
            "passed_house",
            90004,
            datetime(2025, 3, 4, tzinfo=timezone.utc),
            [("house", "Bill was passed")],
        ),
        (
            "Referred to committee on education",
            "in_committee",
            90005,
            datetime(2025, 1, 10, tzinfo=timezone.utc),
            [],
        ),
        (
            "Second reading and referred to committee",
            "in_committee",
            90006,
            datetime(2025, 2, 20, tzinfo=timezone.utc),
            [],
        ),
        (
            "Introduction and first reading",
            "proposed",
            90007,
            datetime(2025, 1, 5, tzinfo=timezone.utc),
            [],
        ),
    ]
    with get_session_factory()() as db:
        base_session = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == "94-2025-regular"
            )
        )
        chambers = {
            c.slug: c
            for c in db.scalars(
                select(schema.Chamber).where(
                    schema.Chamber.slug.in_(["house", "senate"])
                )
            )
        }
        assert base_session is not None and {"house", "senate"} <= set(chambers)
        session_row = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == PROGRESS_SORT_SESSION_SLUG
            )
        )
        if session_row is None:
            session_row = schema.LegislativeSession(
                jurisdiction_id=base_session.jurisdiction_id,
                slug=PROGRESS_SORT_SESSION_SLUG,
                session_number=9999,
                session_type=schema.SessionType.regular,
                year_start=2999,
                year_end=3000,
                name="Progress-sort fixture session",
                is_current=False,
            )
            db.add(session_row)
            db.flush()
        for (
            current_status,
            _expected_key,
            file_number,
            latest_action_at,
            actions,
        ) in fixtures:
            bill_key = f"{PROGRESS_SORT_SESSION_SLUG}-HF{file_number}"
            existing = db.scalar(
                select(schema.Bill).where(schema.Bill.bill_key == bill_key)
            )
            if existing is not None:
                continue
            bill = schema.Bill(
                session_id=session_row.id,
                chamber_id=chambers["house"].id,
                bill_key=bill_key,
                file_type="HF",
                file_number=file_number,
                title=f"Progress-sort fixture HF{file_number}",
                description="Progress-sort fixture bill",
                current_status=current_status,
                latest_action_at=latest_action_at,
                official_url=f"https://example.test/hf{file_number}",
                is_omnibus=False,
            )
            db.add(bill)
            db.flush()
            for index, (chamber_slug, action_text) in enumerate(actions):
                db.add(
                    schema.BillAction(
                        bill_id=bill.id,
                        chamber_id=chambers[chamber_slug].id if chamber_slug else None,
                        action_number=index + 1,
                        action_text=action_text,
                    )
                )
            db.add(
                schema.AIEnrichment(
                    bill_id=bill.id,
                    enrichment_type=schema.EnrichmentType.bill_summary,
                    model_name="test-fixture",
                    content_json={"summary": "Fixture summary."},
                    is_current=True,
                )
            )
        db.commit()
    return PROGRESS_SORT_SESSION_SLUG


def test_bills_sort_progress_orders_by_stage_then_recency(client):
    from alethical.db.schema import load_schema

    session_slug = _seed_progress_sort_bills(load_schema())

    response = client.get(
        "/api/v1/bills",
        params={"session": session_slug, "sort": "progress", "limit": 100},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    keys = [item["status_key"] for item in data]
    file_numbers = [item["file_number"] for item in data]

    # Stage rank: signed -> vetoed -> passed_both_chambers -> passed_senate ->
    # passed_house -> in_committee -> proposed. Ties broken by latest_action_at DESC.
    assert keys == [
        "signed_into_law",
        "vetoed",
        "passed_both_chambers",
        "passed_senate",
        "passed_house",
        "in_committee",
        "in_committee",
        "proposed",
    ]
    # Within the in_committee band, the more recent action sorts first.
    in_committee_files = [
        fn for fn, k in zip(file_numbers, keys) if k == "in_committee"
    ]
    assert in_committee_files == [90006, 90005]


def test_bills_sort_default_is_latest_action_unchanged(client):
    from alethical.db.schema import load_schema

    session_slug = _seed_progress_sort_bills(load_schema())

    default_response = client.get(
        "/api/v1/bills",
        params={"session": session_slug, "limit": 100},
    )
    latest_response = client.get(
        "/api/v1/bills",
        params={"session": session_slug, "sort": "latest_action", "limit": 100},
    )
    assert default_response.status_code == 200
    assert latest_response.status_code == 200
    default_files = [item["file_number"] for item in default_response.json()["data"]]
    latest_files = [item["file_number"] for item in latest_response.json()["data"]]

    # Default == explicit latest_action, and both order by latest_action_at DESC.
    assert default_files == latest_files
    assert default_files == [90008, 90004, 90003, 90002, 90001, 90006, 90005, 90007]


SEARCH_SORT_SESSION_SLUG = "test-search-sort-fixture"


def _seed_search_sort_bills(schema) -> str:
    """Idempotently seed three listed bills that all match the keyword "transit"
    but whose relevance, legislative-stage and recency orders are deliberately
    three DIFFERENT orders, into a dedicated isolated session. Returns its slug.

    Only HF 91001 carries "transit" in its *title*, so it wins on relevance; HF
    91002 is the only enacted one, so it wins on progress; HF 91003 has the most
    recent action, so it wins on latest_action. Any sort that silently ranks by
    relevance first therefore returns HF 91001 for all three options."""
    from datetime import datetime, timezone

    from sqlalchemy import select

    from alethical.db.session import get_session_factory

    # (file_number, title, description, current_status, latest_action_at)
    fixtures = [
        (
            91001,
            "Transit funding for metropolitan routes",
            "Appropriates money for route operations.",
            "Introduction and first reading",
            datetime(2025, 1, 1, tzinfo=timezone.utc),
        ),
        (
            91002,
            "Metropolitan council appropriations",
            "Provides transit operating aid.",
            "Governor approval; chapter number 46",
            datetime(2025, 2, 1, tzinfo=timezone.utc),
        ),
        (
            91003,
            "Highway construction standards",
            "Adjusts transit corridor planning.",
            "Introduction and first reading",
            datetime(2025, 3, 1, tzinfo=timezone.utc),
        ),
    ]
    with get_session_factory()() as db:
        base_session = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == "94-2025-regular"
            )
        )
        house = db.scalar(select(schema.Chamber).where(schema.Chamber.slug == "house"))
        assert base_session is not None and house is not None
        session_row = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == SEARCH_SORT_SESSION_SLUG
            )
        )
        if session_row is None:
            session_row = schema.LegislativeSession(
                jurisdiction_id=base_session.jurisdiction_id,
                slug=SEARCH_SORT_SESSION_SLUG,
                session_number=9995,
                session_type=schema.SessionType.regular,
                year_start=2995,
                year_end=2996,
                name="Search-sort fixture session",
                is_current=False,
            )
            db.add(session_row)
            db.flush()
        for (
            file_number,
            title,
            description,
            current_status,
            latest_action_at,
        ) in fixtures:
            bill_key = f"{SEARCH_SORT_SESSION_SLUG}-HF{file_number}"
            if db.scalar(select(schema.Bill).where(schema.Bill.bill_key == bill_key)):
                continue
            bill = schema.Bill(
                session_id=session_row.id,
                chamber_id=house.id,
                bill_key=bill_key,
                file_type="HF",
                file_number=file_number,
                title=title,
                description=description,
                current_status=current_status,
                latest_action_at=latest_action_at,
                official_url=f"https://example.test/hf{file_number}",
                is_omnibus=False,
            )
            db.add(bill)
            db.flush()
            db.add(
                schema.AIEnrichment(
                    bill_id=bill.id,
                    enrichment_type=schema.EnrichmentType.bill_summary,
                    model_name="test-fixture",
                    content_json={"summary": "Fixture summary."},
                    is_current=True,
                )
            )
        db.commit()
    return SEARCH_SORT_SESSION_SLUG


def test_bills_search_sort_options_each_reorder_results(client):
    """Every Search Bills sort option must actually change the order of a keyword
    search. Relevance used to be prepended to *every* ordering, so "Best match"
    and "Legislative progress" were byte-identical and "Latest action" only
    reshuffled relevance ties — three menu items, one result list. Relevance is
    now scoped to sort=relevance ("Best match")."""
    from alethical.db.schema import load_schema

    session_slug = _seed_search_sort_bills(load_schema())
    search = {"session": session_slug, "q": "transit", "limit": 100}

    def files(**extra):
        response = client.get("/api/v1/bills", params={**search, **extra})
        assert response.status_code == 200
        return [item["file_number"] for item in response.json()["data"]]

    relevance = files(sort="relevance")
    progress = files(sort="progress")
    latest = files(sort="latest_action")

    # All three fixtures match the keyword, so each sort ranks the same 3 bills.
    assert {*relevance} == {*progress} == {*latest} == {91001, 91002, 91003}
    # Each option leads with the bill its label promises: closest keyword match
    # (title hit), furthest along (the enacted one), most recent action.
    assert relevance[0] == 91001
    assert progress[0] == 91002
    assert latest[0] == 91003
    # ...and the stage / recency sorts are fully deterministic (no trigram input).
    assert progress == [91002, 91003, 91001]
    assert latest == [91003, 91002, 91001]

    # No explicit sort + a free-text query still leads with the closest match, so
    # the #573 relevance ranking stays the search default for every API caller.
    assert files() == relevance


INTRODUCED_SORT_SESSION_SLUG = "test-introduced-sort-fixture"


def _seed_introduced_sort_bills(schema) -> str:
    """Seed listed bills whose introduction-date order is deliberately the
    REVERSE of their file-number order (plus one with no introduced_at) into an
    isolated session, so the sort=introduced assertion proves it orders by the
    real introduction date (#329), not the file-number recency proxy. Returns the
    dedicated session slug."""
    from datetime import datetime, timezone

    from sqlalchemy import select

    from alethical.db.session import get_session_factory

    # (file_number, introduced_at) — highest file number is the OLDEST intro, so
    # a file-number sort would invert the expected introduced-date order.
    fixtures = [
        (80001, datetime(2025, 3, 15, tzinfo=timezone.utc)),  # newest intro
        (80002, datetime(2025, 2, 1, tzinfo=timezone.utc)),
        (80003, datetime(2025, 1, 10, tzinfo=timezone.utc)),  # oldest intro
        (80004, None),  # no introduction date -> sorts last (nullslast)
    ]
    with get_session_factory()() as db:
        base_session = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == "94-2025-regular"
            )
        )
        chamber = db.scalar(
            select(schema.Chamber).where(schema.Chamber.slug == "house")
        )
        assert base_session is not None and chamber is not None
        session_row = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == INTRODUCED_SORT_SESSION_SLUG
            )
        )
        if session_row is None:
            session_row = schema.LegislativeSession(
                jurisdiction_id=base_session.jurisdiction_id,
                slug=INTRODUCED_SORT_SESSION_SLUG,
                session_number=9996,
                session_type=schema.SessionType.regular,
                year_start=2993,
                year_end=2994,
                name="Introduced-sort fixture session",
                is_current=False,
            )
            db.add(session_row)
            db.flush()
        for file_number, introduced_at in fixtures:
            bill_key = f"{INTRODUCED_SORT_SESSION_SLUG}-HF{file_number}"
            existing = db.scalar(
                select(schema.Bill).where(schema.Bill.bill_key == bill_key)
            )
            if existing is not None:
                continue
            bill = schema.Bill(
                session_id=session_row.id,
                chamber_id=chamber.id,
                bill_key=bill_key,
                file_type="HF",
                file_number=file_number,
                title=f"Introduced-sort fixture HF{file_number}",
                description="Introduced-sort fixture bill",
                current_status="Introduction and first reading",
                introduced_at=introduced_at,
                official_url=f"https://example.test/intro-hf{file_number}",
                is_omnibus=False,
            )
            db.add(bill)
            db.flush()
            db.add(
                schema.AIEnrichment(
                    bill_id=bill.id,
                    enrichment_type=schema.EnrichmentType.bill_summary,
                    model_name="test-fixture",
                    content_json={"summary": "Fixture summary."},
                    is_current=True,
                )
            )
        db.commit()
    return INTRODUCED_SORT_SESSION_SLUG


def test_bills_sort_introduced_orders_by_introduction_date_desc(client):
    from alethical.db.schema import load_schema

    session_slug = _seed_introduced_sort_bills(load_schema())

    response = client.get(
        "/api/v1/bills",
        params={"session": session_slug, "sort": "introduced", "limit": 100},
    )
    assert response.status_code == 200
    file_numbers = [item["file_number"] for item in response.json()["data"]]

    # introduced_at DESC (newest introduction first); the undated bill sorts last.
    # NOT file-number order (which would be 80004, 80003, 80002, 80001).
    assert file_numbers == [80001, 80002, 80003, 80004]


def test_bills_sort_rejects_unknown_value(client):
    response = client.get(
        "/api/v1/bills",
        params={"session": "94-2025-regular", "sort": "banana"},
    )
    assert response.status_code == 422


def test_bills_policy_area_canonical_filter_under_progress_sort(client):
    """A Search Bills chip sends a canonical issue (issue_taxonomy); the /bills
    filter matches every raw policy area that rolls up to it, returns 200 under
    the default sort=progress (no 502), and card badges render the same
    canonical label — so badges and filters share one vocabulary.

    SF2483's raw policy_areas ["higher education", "funding", "student aid",
    "appropriations"] roll up to Education / Government Finance / Student Aid."""
    response = client.get(
        "/api/v1/bills",
        params={
            "session": "94-2025-regular",
            "policy_area": "Education",
            "sort": "progress",
            "limit": 50,
        },
    )
    assert response.status_code == 200
    bills = response.json()["data"]
    assert bills
    # "higher education" rolls up to Education, so SF2483 matches — and its badge
    # shows the canonical "Education", never the raw "higher education".
    assert any(bill["file_number"] == 2483 for bill in bills)
    assert all("Education" in bill["ai_analysis"]["policy_areas"] for bill in bills)
    assert all(
        "higher education" not in bill["ai_analysis"]["policy_areas"] for bill in bills
    )


def test_bills_policy_area_multi_select_is_union(client):
    """Selecting several issues is OR *across* the facet: a bill tagged ANY of
    them matches (Search Bills v2). Repeating the ``policy_area`` query param
    unions each issue's alias set, so the multi-issue result is the union of the
    single-issue results — every returned bill carries at least one selected
    issue, and the combined count is at least each single-issue count."""

    def issue_query(*issues):
        response = client.get(
            "/api/v1/bills",
            params=[("session", "94-2025-regular"), ("limit", "50")]
            + [("policy_area", issue) for issue in issues],
        )
        assert response.status_code == 200
        return response.json()["data"]

    education = issue_query("Education")
    economy = issue_query("Economic Development")
    union = issue_query("Education", "Economic Development")
    assert education and economy

    # Every bill in the union carries at least one of the two selected issues.
    assert all(
        {"Education", "Economic Development"} & set(bill["ai_analysis"]["policy_areas"])
        for bill in union
    )
    # The union is a superset of each single-issue result (OR, not AND).
    union_ids = {bill["id"] for bill in union}
    assert {bill["id"] for bill in education} <= union_ids
    assert {bill["id"] for bill in economy} <= union_ids
    assert len(union) >= max(len(education), len(economy))


STATUS_FILTER_SESSION_SLUG = "test-status-filter-fixture"


def _seed_status_filter_bills(schema):
    """Idempotently seed one bill per displayed status badge — plus the
    dual-keyword bill that caused the reported bug — into a dedicated isolated
    session, so the status-filter isolation assertions never touch the shared
    ``94-2025-regular`` list. Returns ``(session_slug, {file_number: key})``.

    Passage (House / Senate / both chambers) and enactment are classified from
    the chamber-stamped ``bill_action`` history, not ``current_status`` text
    (#607), so the passage/enacted fixtures seed real actions and deliberately
    carry a *stale* ``current_status`` ("Laid on table") that the old text
    classifier would have mis-badged. HF90108's ``current_status`` contains BOTH
    "introduction" and "referred to committee", so its badge is ``in_committee``;
    it must be returned only by the ``in_committee`` filter, never by
    ``proposed`` ("Introduced") — the exact reported regression.
    """
    from datetime import datetime, timezone

    from sqlalchemy import select

    from alethical.db.session import get_session_factory

    # (current_status, expected_key, file_number, actions) where actions is a
    # list of (chamber_slug | None, action_text). Passage/enacted come from the
    # actions; in_committee vs proposed comes from current_status.
    fixtures = [
        # Enacted from current_status text.
        ("Governor approval; chapter number 12", "signed_into_law", 90101, []),
        # Enacted from action history despite a broken/stale current_status
        # (the real HF 2115 case: current_status is a truncated "See").
        ("See", "signed_into_law", 90109, [("house", "Chapter number")]),
        ("Vetoed by the Governor", "vetoed", 90102, []),
        # Passed a single chamber — current_status doesn't say "pass".
        ("Laid on table", "passed_senate", 90103, [("senate", "Third reading Passed")]),
        ("Laid on table", "passed_house", 90104, [("house", "Bill was passed")]),
        # Passed BOTH chambers — the new stage.
        (
            "Laid on table",
            "passed_both_chambers",
            90106,
            [("house", "Bill was passed"), ("senate", "Third reading Passed")],
        ),
        ("Referred to committee on education", "in_committee", 90105, []),
        # A committee "to pass" report is NOT floor passage.
        ("Committee report, to pass as amended", "in_committee", 90110, []),
        ("Introduction and first reading", "proposed", 90107, []),
        (
            "Introduction and first reading, referred to committee on education",
            "in_committee",
            90108,
            [],
        ),
        # A defeated bill: a "not passed" action must never count as passage.
        (
            "Introduction and first reading",
            "proposed",
            90111,
            [("house", "Bill was not passed")],
        ),
    ]
    with get_session_factory()() as db:
        base_session = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == "94-2025-regular"
            )
        )
        chambers = {
            c.slug: c
            for c in db.scalars(
                select(schema.Chamber).where(
                    schema.Chamber.slug.in_(["house", "senate"])
                )
            )
        }
        assert base_session is not None and {"house", "senate"} <= set(chambers)
        session_row = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == STATUS_FILTER_SESSION_SLUG
            )
        )
        if session_row is None:
            session_row = schema.LegislativeSession(
                jurisdiction_id=base_session.jurisdiction_id,
                slug=STATUS_FILTER_SESSION_SLUG,
                session_number=9998,
                session_type=schema.SessionType.regular,
                year_start=2997,
                year_end=2998,
                name="Status-filter fixture session",
                is_current=False,
            )
            db.add(session_row)
            db.flush()
        for current_status, _expected_key, file_number, actions in fixtures:
            bill_key = f"{STATUS_FILTER_SESSION_SLUG}-HF{file_number}"
            existing = db.scalar(
                select(schema.Bill).where(schema.Bill.bill_key == bill_key)
            )
            if existing is not None:
                continue
            bill = schema.Bill(
                session_id=session_row.id,
                chamber_id=chambers["house"].id,
                bill_key=bill_key,
                file_type="HF",
                file_number=file_number,
                title=f"Status-filter fixture HF{file_number}",
                description="Status-filter fixture bill",
                current_status=current_status,
                latest_action_at=datetime(2025, 1, 5, tzinfo=timezone.utc),
                official_url=f"https://example.test/status-hf{file_number}",
                is_omnibus=False,
            )
            db.add(bill)
            db.flush()
            for index, (chamber_slug, action_text) in enumerate(actions):
                db.add(
                    schema.BillAction(
                        bill_id=bill.id,
                        chamber_id=chambers[chamber_slug].id if chamber_slug else None,
                        action_number=index + 1,
                        action_text=action_text,
                    )
                )
            # bill_list_stmt only surfaces bills with a current bill_summary
            # enrichment, so each fixture needs one to appear in the list.
            db.add(
                schema.AIEnrichment(
                    bill_id=bill.id,
                    enrichment_type=schema.EnrichmentType.bill_summary,
                    model_name="test-fixture",
                    content_json={"summary": "Fixture summary."},
                    is_current=True,
                )
            )
        db.commit()
    return STATUS_FILTER_SESSION_SLUG, {fn: key for _, key, fn, _ in fixtures}


def test_bills_status_filter_isolates_results_to_selected_status(client):
    """Selecting a status returns only bills whose card badge equals that status,
    with mutually exclusive, exhaustive counts.

    Regression for the reported bug: the "Introduced" (value ``proposed``) filter
    returned bills badged "In Committee" because the filter and the badge used
    different classifications. Both now derive from ``bill_status_key_expr``, so
    each bill maps to exactly one status.
    """
    from alethical.db.schema import load_schema

    slug, expected_by_file = _seed_status_filter_bills(load_schema())

    status_values = [
        "proposed",
        "in_committee",
        "passed_house",
        "passed_senate",
        "passed_both_chambers",
        "signed_into_law",
        "vetoed",
    ]
    seen: dict[int, list[str]] = {}
    for status in status_values:
        response = client.get(
            "/api/v1/bills",
            params={"session": slug, "status": status, "limit": 100},
        )
        assert response.status_code == 200
        payload = response.json()
        returned = payload["data"]
        # Every returned bill's displayed badge equals the selected status.
        for bill in returned:
            assert bill["status_key"] == status, (
                status,
                bill["file_number"],
                bill["status_key"],
            )
        # The count equals exactly the fixtures with that badge — isolated,
        # not the old overlapping OR-substring total.
        expected_files = sorted(
            fn for fn, key in expected_by_file.items() if key == status
        )
        assert sorted(bill["file_number"] for bill in returned) == expected_files
        assert payload["page"]["total"] == len(expected_files)
        for bill in returned:
            seen.setdefault(bill["file_number"], []).append(status)

    # Mutual exclusivity: no seeded bill is returned under two statuses.
    for file_number in expected_by_file:
        assert seen.get(file_number, []) == [expected_by_file[file_number]], (
            file_number,
            seen.get(file_number),
        )

    # Reported regression, pinned: the dual-keyword bill appears only under
    # in_committee, never under proposed ("Introduced").
    assert seen[90108] == ["in_committee"]

    # Exhaustive: the six filters together return every seeded bill exactly once,
    # matching "All statuses" — no bill falls through every filter.
    all_response = client.get("/api/v1/bills", params={"session": slug, "limit": 100})
    all_files = {bill["file_number"] for bill in all_response.json()["data"]}
    assert all_files == set(seen) == set(expected_by_file)


ISSUE_TAXONOMY_SESSION_SLUG = "test-issue-taxonomy-fixture"


def _seed_mixed_case_policy_bills(schema):
    """Seed two bills whose policy areas collide only by case ("Taxation" vs
    "taxation") into a dedicated session, so the case-folding assertions never
    touch the shared list. Returns the session slug."""
    from datetime import datetime, timezone

    from sqlalchemy import select

    from alethical.db.session import get_session_factory

    # file_number -> raw policy_areas. Deliberately mixes synonyms and casing:
    # "Healthcare"/"public health"/"health care" all roll up to Health.
    fixtures = {
        90211: ["Healthcare", "public health", "Taxation"],
        90212: ["health care"],
    }
    with get_session_factory()() as db:
        base_session = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == "94-2025-regular"
            )
        )
        chamber = db.scalar(
            select(schema.Chamber).where(schema.Chamber.slug == "house")
        )
        assert base_session is not None and chamber is not None
        session_row = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == ISSUE_TAXONOMY_SESSION_SLUG
            )
        )
        if session_row is None:
            session_row = schema.LegislativeSession(
                jurisdiction_id=base_session.jurisdiction_id,
                slug=ISSUE_TAXONOMY_SESSION_SLUG,
                session_number=9990,
                session_type=schema.SessionType.regular,
                year_start=2995,
                year_end=2996,
                name="Issue-taxonomy fixture session",
                is_current=False,
            )
            db.add(session_row)
            db.flush()
        for file_number, policy_areas in fixtures.items():
            bill_key = f"{ISSUE_TAXONOMY_SESSION_SLUG}-HF{file_number}"
            if db.scalar(select(schema.Bill).where(schema.Bill.bill_key == bill_key)):
                continue
            bill = schema.Bill(
                session_id=session_row.id,
                chamber_id=chamber.id,
                bill_key=bill_key,
                file_type="HF",
                file_number=file_number,
                title=f"Issue-case fixture HF{file_number}",
                description="Issue-case fixture bill",
                current_status="Introduction and first reading",
                latest_action_at=datetime(2025, 1, 5, tzinfo=timezone.utc),
                official_url=f"https://example.test/issue-hf{file_number}",
                is_omnibus=False,
            )
            db.add(bill)
            db.flush()
            db.add(
                schema.AIEnrichment(
                    bill_id=bill.id,
                    enrichment_type=schema.EnrichmentType.bill_summary,
                    model_name="test-fixture",
                    content_json={
                        "summary": "Fixture summary.",
                        "policy_areas": policy_areas,
                    },
                    is_current=True,
                )
            )
        db.commit()
    return ISSUE_TAXONOMY_SESSION_SLUG


def test_policy_areas_roll_up_synonyms_to_canonical_issues(client):
    """Regression (Phase 2, #325): /policy-areas rolls synonymous/mixed-case raw
    values up to one canonical issue with a merged distinct-bill count; the
    /bills filter matches every raw value under that canonical; and card badges
    render the canonical label — so the chip count, the filtered total, and the
    badge all agree.

    "Healthcare" + "public health" (HF90211) and "health care" (HF90212) all
    roll up to Health, counting both bills; HF90211 also has Taxation.
    """
    from alethical.db.schema import load_schema

    slug = _seed_mixed_case_policy_bills(load_schema())

    areas = client.get("/api/v1/policy-areas", params={"session": slug})
    assert areas.status_code == 200
    by_name = {row["name"]: row["bill_count"] for row in areas.json()["data"]}
    # The three health synonyms collapse to one "Health" counting both bills;
    # no raw variant survives as its own issue.
    assert by_name.get("Health") == 2
    assert by_name.get("Taxation") == 1
    assert not (set(by_name) & {"healthcare", "health care", "public health"})

    # Filtering by the canonical issue (any casing) returns every rolled-up bill,
    # and the total equals the chip count — count and filter can't diverge.
    for value in ("Health", "health", "HEALTH"):
        resp = client.get(
            "/api/v1/bills",
            params={
                "session": slug,
                "policy_area": value,
                "sort": "progress",
                "limit": 50,
            },
        )
        assert resp.status_code == 200
        payload = resp.json()
        assert payload["page"]["total"] == 2
        assert {b["file_number"] for b in payload["data"]} == {90211, 90212}

    # Badges show the canonical label, deduped — HF90211's two health synonyms
    # become a single "Health" tag alongside "Taxation".
    hf90211 = next(b for b in payload["data"] if b["file_number"] == 90211)
    assert hf90211["ai_analysis"]["policy_areas"] == ["Health", "Taxation"]

    # A distinct canonical issue still isolates correctly.
    taxation = client.get(
        "/api/v1/bills",
        params={"session": slug, "policy_area": "Taxation", "limit": 50},
    )
    assert {b["file_number"] for b in taxation.json()["data"]} == {90211}

    # --- Precompute path (#501) ------------------------------------------------
    # Everything above ran through the endpoint's live fallback (the
    # policy_area_count table is empty until a refresh). Refresh it and prove the
    # precomputed table is byte-identical to the live rollup, and that the endpoint
    # serves the same payload from the table as it did from the live query.
    from sqlalchemy import select as _select, text as _text

    from alethical.db.schema import load_schema
    from alethical.db.session import get_session_factory
    from alethical.pipeline.policy_area_counts import (
        compute_policy_area_counts,
        refresh_session_counts,
    )

    schema = load_schema()
    with get_session_factory()() as db:
        session_row = db.scalar(
            _select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == slug
            )
        )
        live = compute_policy_area_counts(db, session_row.id)
        refresh_session_counts(db, session_row.id)
        db.commit()
        stored = db.execute(
            _text(
                "SELECT canonical_name, bill_count FROM policy_area_count "
                "WHERE session_id = :sid ::uuid "
                "ORDER BY bill_count DESC, canonical_name ASC"
            ),
            {"sid": str(session_row.id)},
        ).all()
    assert live  # the fixture produced canonical counts to precompute
    # Byte-identical: same canonical issues, same counts, same order.
    assert [(name, count) for name, count in stored] == live

    # The endpoint now reads the table (not the live fallback) and returns the
    # identical payload — the chip count can never diverge from the live rollup.
    precomputed = client.get("/api/v1/policy-areas", params={"session": slug})
    assert precomputed.status_code == 200
    assert precomputed.json()["data"] == areas.json()["data"]


def test_bills_list_reports_co_author_count_by_role(client):
    """The /bills list item exposes co_author_count — a count of co_author-role
    sponsorships only, excluding the chief author and the distinct 'sponsor'
    role (grounded-answers rule 3). Feeds the Search Bills card's
    "+N co-authors" line (#295)."""
    from sqlalchemy import select

    from alethical.db.schema import load_schema
    from alethical.db.session import get_session_factory

    schema = load_schema()
    slug = "test-coauthor-count-fixture"
    bill_key = f"{slug}-HF7001"
    with get_session_factory()() as db:
        base = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == "94-2025-regular"
            )
        )
        chamber = db.scalar(
            select(schema.Chamber).where(schema.Chamber.slug == "house")
        )
        assert base is not None and chamber is not None
        session_row = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == slug
            )
        )
        if session_row is None:
            session_row = schema.LegislativeSession(
                jurisdiction_id=base.jurisdiction_id,
                slug=slug,
                session_number=9998,
                session_type=schema.SessionType.regular,
                year_start=2998,
                year_end=2999,
                name="Co-author count fixture session",
                is_current=False,
            )
            db.add(session_row)
            db.flush()
        if (
            db.scalar(select(schema.Bill).where(schema.Bill.bill_key == bill_key))
            is None
        ):
            bill = schema.Bill(
                session_id=session_row.id,
                chamber_id=chamber.id,
                bill_key=bill_key,
                file_type="HF",
                file_number=7001,
                title="Co-author count fixture",
                description="fixture",
                current_status="Introduction and first reading",
                official_url="https://example.test/hf7001",
                is_omnibus=False,
            )
            db.add(bill)
            db.flush()
            db.add(
                schema.AIEnrichment(
                    bill_id=bill.id,
                    enrichment_type=schema.EnrichmentType.bill_summary,
                    model_name="test-fixture",
                    content_json={"summary": "Fixture."},
                    is_current=True,
                )
            )
            roles = (
                [schema.SponsorshipRole.chief_author]
                + [schema.SponsorshipRole.co_author] * 3
                + [schema.SponsorshipRole.sponsor]
            )
            # A sponsorship needs a legislator or committee target
            # (ck_sponsorship_has_target); reuse existing roster legislators.
            legislators = db.scalars(select(schema.Legislator).limit(len(roles))).all()
            assert len(legislators) >= len(roles)
            for order, (role, legislator) in enumerate(zip(roles, legislators)):
                db.add(
                    schema.Sponsorship(
                        bill_id=bill.id,
                        legislator_id=legislator.id,
                        role=role,
                        source_order=order,
                    )
                )
            db.commit()

    response = client.get("/api/v1/bills", params={"session": slug, "limit": 100})
    assert response.status_code == 200
    items = {item["id"]: item for item in response.json()["data"]}
    assert bill_key in items
    assert items[bill_key]["co_author_count"] == 3


def test_current_service_exposes_elected_and_term(client):
    """The Legislator Profile's Legislative Service card reads elected/term off
    the current service period, so the detail payload serializes both (#484).
    Mutates a real current period, then restores it in a finally block."""
    schema = load_schema()
    with Session(get_engine()) as db:
        period = db.scalar(
            select(schema.LegislatorServicePeriod).where(
                schema.LegislatorServicePeriod.is_current.is_(True)
            )
        )
        assert period is not None, "fixture must include a current service period"
        legislator_id = str(period.legislator_id)
        original = (period.elected, period.term)
        period.elected = "2020, re-elected 2022"
        period.term = "2nd"
        db.commit()
    try:
        payload = client.get(
            f"/api/v1/legislators/{legislator_id}",
            params={"include": "current_service"},
        ).json()["data"]
        current_service = payload["current_service"]
        assert current_service["elected"] == "2020, re-elected 2022"
        assert current_service["term"] == "2nd"
    finally:
        with Session(get_engine()) as db:
            restore = db.scalar(
                select(schema.LegislatorServicePeriod).where(
                    schema.LegislatorServicePeriod.legislator_id == legislator_id,
                    schema.LegislatorServicePeriod.is_current.is_(True),
                )
            )
            restore.elected, restore.term = original
            db.commit()


def test_legislator_bills_carry_co_author_count_and_companion(client):
    """Each /legislators/{id}/bills item carries the real co_author_count and,
    when the bill has a linked companion, a companion {id, code, status_key}
    object — the data the web Legislator Profile bill cards render (#484). Built
    in an isolated non-current fixture session so it pollutes no other list."""
    schema = load_schema()
    slug = "test-legislator-bills-fixture"
    hf_key = f"{slug}-HF7011"
    sf_key = f"{slug}-SF7012"
    with Session(get_engine()) as db:
        base = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == "94-2025-regular"
            )
        )
        house = db.scalar(select(schema.Chamber).where(schema.Chamber.slug == "house"))
        senate = db.scalar(
            select(schema.Chamber).where(schema.Chamber.slug == "senate")
        )
        assert base is not None and house is not None and senate is not None
        session_row = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == slug
            )
        )
        if session_row is None:
            session_row = schema.LegislativeSession(
                jurisdiction_id=base.jurisdiction_id,
                slug=slug,
                session_number=9997,
                session_type=schema.SessionType.regular,
                year_start=2996,
                year_end=2997,
                name="Legislator bills fixture session",
                is_current=False,
            )
            db.add(session_row)
            db.flush()
        if db.scalar(select(schema.Bill).where(schema.Bill.bill_key == hf_key)) is None:
            companion = schema.Bill(
                session_id=session_row.id,
                chamber_id=senate.id,
                bill_key=sf_key,
                file_type="SF",
                file_number=7012,
                title="Companion fixture",
                current_status="Introduction and first reading",
                official_url="https://example.test/sf7012",
                is_omnibus=False,
            )
            db.add(companion)
            db.flush()
            bill = schema.Bill(
                session_id=session_row.id,
                chamber_id=house.id,
                bill_key=hf_key,
                file_type="HF",
                file_number=7011,
                title="Legislator bills fixture",
                current_status="Introduction and first reading",
                official_url="https://example.test/hf7011",
                is_omnibus=False,
                companion_bill_id=companion.id,
            )
            db.add(bill)
            db.flush()
            companion.companion_bill_id = bill.id
            for enriched in (bill, companion):
                db.add(
                    schema.AIEnrichment(
                        bill_id=enriched.id,
                        enrichment_type=schema.EnrichmentType.bill_summary,
                        model_name="test-fixture",
                        content_json={"summary": "Fixture."},
                        is_current=True,
                    )
                )
            roles = [schema.SponsorshipRole.chief_author] + [
                schema.SponsorshipRole.co_author
            ] * 3
            legislators = db.scalars(select(schema.Legislator).limit(len(roles))).all()
            assert len(legislators) >= len(roles)
            for order, (role, legislator) in enumerate(zip(roles, legislators)):
                db.add(
                    schema.Sponsorship(
                        bill_id=bill.id,
                        legislator_id=legislator.id,
                        role=role,
                        source_order=order,
                    )
                )
            db.commit()
        chief = db.scalar(
            select(schema.Legislator)
            .join(
                schema.Sponsorship,
                schema.Sponsorship.legislator_id == schema.Legislator.id,
            )
            .where(
                schema.Sponsorship.bill_id
                == select(schema.Bill.id)
                .where(schema.Bill.bill_key == hf_key)
                .scalar_subquery(),
                schema.Sponsorship.role == schema.SponsorshipRole.chief_author,
            )
        )
        chief_id = str(chief.id)

    response = client.get(
        f"/api/v1/legislators/{chief_id}/bills",
        params={"session": slug, "limit": 100},
    )
    assert response.status_code == 200
    items = {item["id"]: item for item in response.json()["data"]}
    assert hf_key in items
    # Real co-author count (3 co_author-role sponsorships), not the 0 default.
    assert items[hf_key]["co_author_count"] == 3
    # The linked companion serializes as a URL-addressable {id, code, status_key}.
    companion_payload = items[hf_key]["companion"]
    assert companion_payload["id"] == sf_key
    assert companion_payload["code"] == "SF 7012"
    assert "status_key" in companion_payload


def test_sponsor_party_survives_an_author_who_left_office(client):
    """A sponsor's party and district come from the service period matching the
    bill's session, whether or not that period is still flagged current (#834).

    A member who authored a bill and later left office still held that party and
    that district *during that session*, and the bill is a record of the session.
    Requiring ``is_current`` as well hid the party and district on 124 production
    bills — data we hold, in the right session, discarded by the flag. This test
    pins both halves: the not-current period is served, and the current one still
    is, so the fix cannot regress into either extreme.
    """
    from sqlalchemy import select

    from alethical.db.schema import load_schema
    from alethical.db.session import get_session_factory

    schema = load_schema()
    slug = "test-left-office-fixture"
    bill_key = f"{slug}-SF7101"
    with get_session_factory()() as db:
        base = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == "94-2025-regular"
            )
        )
        chamber = db.scalar(
            select(schema.Chamber).where(schema.Chamber.slug == "senate")
        )
        assert base is not None and chamber is not None
        session_row = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == slug
            )
        )
        if session_row is None:
            session_row = schema.LegislativeSession(
                jurisdiction_id=base.jurisdiction_id,
                slug=slug,
                session_number=9103,
                session_type=schema.SessionType.regular,
                year_start=2903,
                year_end=2904,
                name="Left-office fixture session",
                is_current=False,
            )
            db.add(session_row)
            db.flush()
        district = db.scalar(
            select(schema.District).where(schema.District.code == "LEFT-OFFICE-TEST")
        )
        if district is None:
            district = schema.District(
                jurisdiction_id=chamber.jurisdiction_id,
                chamber_id=chamber.id,
                code="LEFT-OFFICE-TEST",
                label="District Left Office Test",
            )
            db.add(district)
            db.flush()
        # Two authors on one bill, alike except for the is_current flag, so the
        # assertion isolates that flag as the only variable.
        members = {}
        for key, is_current in (("departed", False), ("serving", True)):
            member = db.scalar(
                select(schema.Legislator).where(
                    schema.Legislator.external_key == f"{slug}-{key}"
                )
            )
            if member is None:
                member = schema.Legislator(
                    jurisdiction_id=chamber.jurisdiction_id,
                    slug=f"{slug}-{key}",
                    external_key=f"{slug}-{key}",
                    full_name=f"Senator Test {key.title()}",
                    sort_name=f"{key.title()}, Test",
                )
                db.add(member)
                db.flush()
                db.add(
                    schema.LegislatorServicePeriod(
                        legislator_id=member.id,
                        session_id=session_row.id,
                        chamber_id=chamber.id,
                        district_id=district.id,
                        party="DFL",
                        is_current=is_current,
                    )
                )
            members[key] = member
        if (
            db.scalar(select(schema.Bill).where(schema.Bill.bill_key == bill_key))
            is None
        ):
            bill = schema.Bill(
                session_id=session_row.id,
                chamber_id=chamber.id,
                bill_key=bill_key,
                file_type="SF",
                file_number=7101,
                title="Left-office author fixture",
                description="fixture",
                current_status="Referred to committee",
                official_url="https://example.test/sf7101",
                is_omnibus=False,
            )
            db.add(bill)
            db.flush()
            db.add(
                schema.AIEnrichment(
                    bill_id=bill.id,
                    enrichment_type=schema.EnrichmentType.bill_summary,
                    model_name="test-fixture",
                    content_json={"summary": "Fixture."},
                    is_current=True,
                )
            )
            db.add(
                schema.Sponsorship(
                    bill_id=bill.id,
                    legislator_id=members["departed"].id,
                    role=schema.SponsorshipRole.chief_author,
                    source_order=1,
                    source_chamber="senate",
                )
            )
            db.add(
                schema.Sponsorship(
                    bill_id=bill.id,
                    legislator_id=members["serving"].id,
                    role=schema.SponsorshipRole.co_author,
                    source_order=2,
                    source_chamber="senate",
                )
            )
        db.commit()

    response = client.get(
        f"/api/v1/bills/{bill_key}", params={"include": "all_sponsors"}
    )
    assert response.status_code == 200
    sponsors = {s["name"]: s for s in response.json()["data"]["all_sponsors"]}

    departed = sponsors["Senator Test Departed"]
    assert departed["party"] == "DFL", (
        "a departed author's recorded party must still show"
    )
    assert departed["district"] == "District Left Office Test"
    assert departed["chamber"] == "senate"

    serving = sponsors["Senator Test Serving"]
    assert serving["party"] == "DFL"
    assert serving["district"] == "District Left Office Test"


def test_sponsor_party_falls_back_within_the_same_legislature(client):
    """A special-session bill serves its author's party and district from the
    same Legislature's regular session (#1104).

    A special session is convened by the same Legislature: the same members hold
    the same seats and nobody is elected in between, so a member's regular-session
    party and district are what they held during the special session too. Reading
    them is the correct answer, not a guess. Production records 0 service periods
    against the 2025 First Special Session, so all 46 of its bills served an
    author's name and nothing else.

    Pins the scope as well as the fallback: a member whose only period belongs to
    a DIFFERENT Legislature is not borrowed from, because across bienniums they
    may have been redistricted or replaced, and a wrong district is worse than
    none.
    """
    from sqlalchemy import select

    from alethical.db.schema import load_schema
    from alethical.db.session import get_session_factory

    schema = load_schema()
    regular_slug = "test-biennium-regular"
    special_slug = "test-biennium-special"
    other_slug = "test-other-legislature"
    bill_key = f"{special_slug}-SF7201"
    with get_session_factory()() as db:
        base = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.slug == "94-2025-regular"
            )
        )
        chamber = db.scalar(
            select(schema.Chamber).where(schema.Chamber.slug == "senate")
        )
        assert base is not None and chamber is not None

        def ensure_session(slug, number, session_type, year, name):
            row = db.scalar(
                select(schema.LegislativeSession).where(
                    schema.LegislativeSession.slug == slug
                )
            )
            if row is None:
                row = schema.LegislativeSession(
                    jurisdiction_id=base.jurisdiction_id,
                    slug=slug,
                    session_number=number,
                    session_type=session_type,
                    year_start=year,
                    year_end=year + 1,
                    name=name,
                    is_current=False,
                )
                db.add(row)
                db.flush()
            return row

        # Two sessions of the SAME Legislature (number 9105), plus one from a
        # different Legislature (9106) that must never be borrowed from.
        regular = ensure_session(
            regular_slug, 9105, schema.SessionType.regular, 2905, "Biennium regular"
        )
        special = ensure_session(
            special_slug, 9105, schema.SessionType.special, 2905, "Biennium special"
        )
        other = ensure_session(
            other_slug, 9106, schema.SessionType.regular, 2907, "Other Legislature"
        )
        district = db.scalar(
            select(schema.District).where(schema.District.code == "BIENNIUM-TEST")
        )
        if district is None:
            district = schema.District(
                jurisdiction_id=chamber.jurisdiction_id,
                chamber_id=chamber.id,
                code="BIENNIUM-TEST",
                label="District Biennium Test",
            )
            db.add(district)
            db.flush()

        # "sameleg" holds a period in the sibling regular session -> must resolve.
        # "otherleg" holds one only in a different Legislature -> must NOT.
        members = {}
        for key, period_session in (("sameleg", regular), ("otherleg", other)):
            member = db.scalar(
                select(schema.Legislator).where(
                    schema.Legislator.external_key == f"{special_slug}-{key}"
                )
            )
            if member is None:
                member = schema.Legislator(
                    jurisdiction_id=chamber.jurisdiction_id,
                    slug=f"{special_slug}-{key}",
                    external_key=f"{special_slug}-{key}",
                    full_name=f"Senator Biennium {key.title()}",
                    sort_name=f"{key.title()}, Biennium",
                )
                db.add(member)
                db.flush()
                db.add(
                    schema.LegislatorServicePeriod(
                        legislator_id=member.id,
                        session_id=period_session.id,
                        chamber_id=chamber.id,
                        district_id=district.id,
                        party="DFL",
                        is_current=False,
                    )
                )
            members[key] = member

        if (
            db.scalar(select(schema.Bill).where(schema.Bill.bill_key == bill_key))
            is None
        ):
            bill = schema.Bill(
                session_id=special.id,
                chamber_id=chamber.id,
                bill_key=bill_key,
                file_type="SF",
                file_number=7201,
                title="Special-session author fixture",
                description="fixture",
                current_status="Referred to committee",
                official_url="https://example.test/sf7201",
                is_omnibus=False,
            )
            db.add(bill)
            db.flush()
            db.add(
                schema.AIEnrichment(
                    bill_id=bill.id,
                    enrichment_type=schema.EnrichmentType.bill_summary,
                    model_name="test-fixture",
                    content_json={"summary": "Fixture."},
                    is_current=True,
                )
            )
            for order, key in enumerate(("sameleg", "otherleg"), start=1):
                db.add(
                    schema.Sponsorship(
                        bill_id=bill.id,
                        legislator_id=members[key].id,
                        role=schema.SponsorshipRole.chief_author
                        if key == "sameleg"
                        else schema.SponsorshipRole.co_author,
                        source_order=order,
                        source_chamber="senate",
                    )
                )
        db.commit()

    response = client.get(
        f"/api/v1/bills/{bill_key}", params={"include": "all_sponsors"}
    )
    assert response.status_code == 200
    sponsors = {s["name"]: s for s in response.json()["data"]["all_sponsors"]}

    # The fallback: same Legislature, so the regular session's record answers.
    same = sponsors["Senator Biennium Sameleg"]
    assert same["party"] == "DFL", (
        "a special-session bill must serve the author's party from the same "
        "Legislature's regular session"
    )
    assert same["district"] == "District Biennium Test"

    # The scope: a different Legislature is never borrowed from, because the
    # member may have been redistricted or replaced in between.
    other_member = sponsors["Senator Biennium Otherleg"]
    assert other_member["party"] is None, (
        "a period from a different Legislature must not be used"
    )
    assert other_member["district"] is None


def test_sitemap_lists_every_bill_and_legislator(client):
    """The sitemap endpoint (#1325) replaces ~105 paged /bills round trips with
    one request, so it must actually carry every row -- not a page of them."""
    schema = load_schema()
    with Session(get_engine()) as db:
        expected_bill_ids = set(db.scalars(select(schema.Bill.bill_key)).all())
        current_session = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.is_current.is_(True)
            )
        )
        expected_slugs = set(
            db.execute(
                schema.legislator_directory_stmt(current_session.id).with_only_columns(
                    schema.Legislator.slug
                )
            )
            .scalars()
            .all()
        )

    response = client.get("/api/v1/sitemap")
    assert response.status_code == 200
    payload = response.json()["data"]
    assert set(payload.keys()) == {
        "bill_directory_total",
        "legislator_directory_total",
        "committee_directory_total",
        "bills",
        "legislators",
        "committees",
    }
    # This corpus holds no campaign-finance register, so the committee sitemap is
    # empty and its directory total is None rather than 0: "we hold no register"
    # and "Minnesota registers nobody" are different facts (rule 12). The register
    # cases live in test_campaign_finance_landing_reads.py, which seeds one.
    assert payload["committees"] == []
    assert payload["committee_directory_total"] is None

    bill_ids = [bill["id"] for bill in payload["bills"]]
    assert set(bill_ids) == expected_bill_ids

    legislator_slugs = [legislator["slug"] for legislator in payload["legislators"]]
    assert set(legislator_slugs) == expected_slugs
    with Session(get_engine()) as db:
        current_session = db.scalar(
            select(schema.LegislativeSession).where(
                schema.LegislativeSession.is_current.is_(True)
            )
        )
        legislature_ids = tuple(
            db.scalars(
                select(schema.LegislativeSession.id).where(
                    schema.LegislativeSession.jurisdiction_id
                    == current_session.jurisdiction_id,
                    schema.LegislativeSession.session_number
                    == current_session.session_number,
                )
            ).all()
        )
        expected_directory_bills = db.scalar(
            select(func.count())
            .select_from(schema.Bill)
            .where(schema.Bill.session_id.in_(legislature_ids))
        )
    # Every held bill of the sitting Legislature, summarized or not (#2761).
    assert payload["bill_directory_total"] == expected_directory_bills
    assert payload["legislator_directory_total"] == len(expected_slugs)

    # The property that matters is a STABLE order, so a cached sitemap does not
    # churn between rebuilds -- not one specific order. This deliberately does not
    # compare against Python's sorted(): Postgres orders text by the database's
    # collation, which is not codepoint order, and the two disagree on ids with
    # punctuation in them. '94-2025s1-HF5' vs '94-2025-SF2483' sorts one way under
    # en_US.UTF-8 and the other under C, so a sorted() assertion passes on one
    # machine and fails on another -- which is exactly what it did (green locally,
    # red in CI) before this was changed.
    again = client.get("/api/v1/sitemap").json()["data"]
    assert [bill["id"] for bill in again["bills"]] == bill_ids
    assert [row["slug"] for row in again["legislators"]] == legislator_slugs

    # Every entry that carries a lastmod reports a plain YYYY-MM-DD date.
    for entry in payload["bills"] + payload["legislators"]:
        if "lastmod" in entry:
            datetime.strptime(entry["lastmod"], "%Y-%m-%d")

    assert (
        response.headers["Cache-Control"]
        == "public, max-age=60, stale-while-revalidate=300"
    )


def test_sitemap_bill_lastmod_is_the_newest_reader_visible_date(client):
    """lastmod is the newest of a bill's reader-visible dates, and holds still for
    a write that changes nothing a reader sees (#1761).

    Three candidates, each a date on which something on the page can change: the
    newest legislative action, the bill row's own last visible change, and the
    current plain-language summary. This read the *first* non-null candidate until
    #1761, and a bill's first candidate is its newest action -- so a corrected
    title or a regenerated summary never moved the published date.

    Every fixture below is a real row in Postgres, because both directions are
    properties of the database rather than of Python: the newest-of is a SQL join
    plus a max(), and holding still is a trigger (alembic 0043). The first-non-null
    behaviour was reasonable-looking code, so only a test stops it returning.
    """
    schema = load_schema()
    with Session(get_engine()) as db:
        seed = db.scalar(
            select(schema.Bill).where(schema.Bill.bill_key == "94-2025-SF1832")
        )
        session_id, chamber_id = seed.session_id, seed.chamber_id

    action_newest_key = "94-2025-SF919191"
    row_newest_key = "94-2025-HF919292"
    summary_newest_key = "94-2025-SF919393"
    no_action_key = "94-2025-HF919494"
    keys = [action_newest_key, row_newest_key, summary_newest_key, no_action_key]

    action_at = datetime(2024, 3, 15, tzinfo=timezone.utc)
    older_row_write = datetime(2024, 1, 5, tzinfo=timezone.utc)
    newer_row_write = datetime(2025, 5, 20, tzinfo=timezone.utc)
    no_action_row_write = datetime(2024, 2, 2, tzinfo=timezone.utc)
    # Later than every other candidate can be, "now" included, so this date can
    # only reach the response through the summary's own timestamp -- which is what
    # makes the assertion below evidence that the column is read at all. Writing
    # the bill row's date into the past instead is not an option: the trigger under
    # test ignores a hand-written updated_at (see the bookkeeping check below).
    summary_written_at = datetime(2027, 1, 4, tzinfo=timezone.utc)

    def fixture_bill(
        key, *, file_type, file_number, latest_action_at, updated_at, title
    ):
        return schema.Bill(
            session_id=session_id,
            chamber_id=chamber_id,
            bill_key=key,
            file_type=file_type,
            file_number=file_number,
            title=title,
            current_status="Introduced",
            latest_action_at=latest_action_at,
            updated_at=updated_at,
        )

    def lastmod_of(key):
        response = client.get("/api/v1/sitemap")
        assert response.status_code == 200
        entries = {row["id"]: row for row in response.json()["data"]["bills"]}
        return entries[key].get("lastmod")

    run_id = None
    try:
        with Session(get_engine()) as db:
            db.add_all(
                [
                    fixture_bill(
                        action_newest_key,
                        file_type="SF",
                        file_number=919191,
                        latest_action_at=action_at,
                        updated_at=older_row_write,
                        title="Sitemap fixture whose newest date is its action",
                    ),
                    fixture_bill(
                        row_newest_key,
                        file_type="HF",
                        file_number=919292,
                        latest_action_at=action_at,
                        updated_at=newer_row_write,
                        title="Sitemap fixture whose row changed after its action",
                    ),
                    fixture_bill(
                        summary_newest_key,
                        file_type="SF",
                        file_number=919393,
                        latest_action_at=action_at,
                        updated_at=older_row_write,
                        title="Sitemap fixture whose summary is its newest date",
                    ),
                    fixture_bill(
                        no_action_key,
                        file_type="HF",
                        file_number=919494,
                        latest_action_at=None,
                        updated_at=no_action_row_write,
                        title="Sitemap fixture with no recorded action",
                    ),
                ]
            )
            db.commit()

            summary_bill_id = db.scalar(
                select(schema.Bill.id).where(schema.Bill.bill_key == summary_newest_key)
            )
            db.add(
                schema.AIEnrichment(
                    bill_id=summary_bill_id,
                    enrichment_type=schema.EnrichmentType.bill_summary,
                    model_name="test-fixture",
                    content_json={
                        "summary": "A plain-language summary written later.",
                        "short_title": "A rewritten headline",
                    },
                    is_current=True,
                    updated_at=summary_written_at,
                )
            )
            db.commit()

        # The action is the newest thing that happened to this page.
        assert lastmod_of(action_newest_key) == "2024-03-15"
        # The row changed 14 months after the action, so that is when the page last
        # changed. Before #1761 this reported 2024-03-15.
        assert lastmod_of(row_newest_key) == "2025-05-20"
        # The summary was rewritten without the bill row being touched, and it is
        # the main content of the page.
        assert lastmod_of(summary_newest_key) == "2027-01-04"
        # No recorded action still carries a date rather than none at all.
        assert lastmod_of(no_action_key) == "2024-02-02"

        # A bookkeeping-only write: ingestion stamps a fresh run id on every pass,
        # which is why updated_at had moved for all 10,517 production bills. The
        # published date must not move for it.
        with Session(get_engine()) as db:
            run = schema.IngestionRun(
                adapter="test-fixture",
                target_type="bill",
                status=schema.IngestionStatus.succeeded,
            )
            db.add(run)
            db.flush()
            run_id = run.id
            row = db.scalar(
                select(schema.Bill).where(schema.Bill.bill_key == row_newest_key)
            )
            row.ingestion_run_id = run_id
            db.commit()
            assert (
                db.scalar(
                    select(schema.Bill.updated_at).where(
                        schema.Bill.bill_key == row_newest_key
                    )
                )
                == newer_row_write
            )
        assert lastmod_of(row_newest_key) == "2025-05-20"

        # A reader-visible write on the same row does move it.
        with Session(get_engine()) as db:
            row = db.scalar(
                select(schema.Bill).where(schema.Bill.bill_key == row_newest_key)
            )
            row.title = "Sitemap fixture with a corrected title"
            db.commit()
        assert lastmod_of(row_newest_key) == (
            datetime.now(timezone.utc).date().isoformat()
        )

        # Legislators pass one candidate, so the newest of it is itself: their dates
        # are untouched by any of this.
        response = client.get("/api/v1/sitemap")
        with Session(get_engine()) as db:
            expected = {
                slug: updated_at.astimezone(timezone.utc).date().isoformat()
                for slug, updated_at in db.execute(
                    select(schema.Legislator.slug, schema.Legislator.updated_at)
                ).all()
            }
        for entry in response.json()["data"]["legislators"]:
            assert entry["lastmod"] == expected[entry["slug"]]
    finally:
        with Session(get_engine()) as db:
            bill_ids = db.scalars(
                select(schema.Bill.id).where(schema.Bill.bill_key.in_(keys))
            ).all()
            if bill_ids:
                db.execute(
                    delete(schema.AIEnrichment).where(
                        schema.AIEnrichment.bill_id.in_(bill_ids)
                    )
                )
            db.execute(delete(schema.Bill).where(schema.Bill.bill_key.in_(keys)))
            if run_id is not None:
                db.execute(
                    delete(schema.IngestionRun).where(schema.IngestionRun.id == run_id)
                )
            db.commit()


SHORT_WINDOW = "public, max-age=60, stale-while-revalidate=300"
# A money record's window lives at Cloudflare only (``Cloudflare-CDN-Cache-Control``);
# the browser is told to ask Cloudflare every time and keep no copy of its own.
LONG_WINDOW = "public, max-age=300, stale-while-revalidate=86400, stale-if-error=604800"
MONEY_BROWSER = "public, max-age=0, must-revalidate"


CURRENT_CLAIM_KEYS = frozenset(
    {
        "chamber",
        "district_code",
        "party",
        "confirmed_for",
        "link_state",
        "sitting_member_count",
        "confirmed_member_count",
    }
)


def _every_key(payload) -> set[str]:
    """Every key anywhere in a response body, however deeply nested."""
    if isinstance(payload, dict):
        found = set(payload)
        for value in payload.values():
            found |= _every_key(value)
        return found
    if isinstance(payload, list):
        found = set()
        for item in payload:
            found |= _every_key(item)
        return found
    return set()


def test_a_read_of_only_dated_money_records_gets_the_long_window(client):
    """Three money reads are dated records and nothing else, so a saved copy of one
    may be handed out for a day.

    Each answer is what Minnesota's own filings said when we copied them, and each
    carries the day it was copied (``as_of``). No later event makes yesterday's copy
    of a filed record false, which is what earns the long window: a money load is run
    by hand every few weeks (#1966).

    Why each one qualifies is read off its answer rather than asserted about it: no
    field anywhere in the body states who holds office now or whose committee this
    is. This fixture seeds no register, so the sweep covers each answer's own fields
    and its states rather than a populated row; the row shapes themselves are pinned
    in ``alethical/tests/test_campaign_finance_lists_and_search.py``.
    """
    for path in [
        "/api/v1/campaign-finance/committees",
        "/api/v1/campaign-finance/committees?kind=candidate_committee&party=DFL",
        "/api/v1/campaign-finance/filings",
        "/api/v1/campaign-finance/races?year=2026",
    ]:
        response = client.get(path)
        assert response.status_code == 200, path
        assert response.headers["Cache-Control"] == MONEY_BROWSER, path
        assert response.headers["Cloudflare-CDN-Cache-Control"] == LONG_WINDOW, path

        data = response.json()["data"]
        assert "as_of" in data, path
        if response.request.url.path == "/api/v1/campaign-finance/committees":
            # The top-level party is the requested filter, not a person's
            # current party. Verify that distinction before excluding only
            # this echo; nested record fields still face the claim sweep.
            assert data["party"] == response.request.url.params.get("party")
            data = {key: value for key, value in data.items() if key != "party"}
        assert not _every_key(data) & CURRENT_CLAIM_KEYS, path


def test_a_read_claiming_who_currently_holds_office_gets_the_short_window(client):
    """Two money reads state which office somebody holds right now, so neither may
    be held for a day.

    An office changes at an election or a resignation, with no campaign-money load
    involved, so the money cadence is the wrong clock for it entirely. Held on the
    long window, a saved copy could tell a reader that a named person sits in a
    chamber and district they have left, for up to a day, and for up to a week while
    our own service is unavailable
    (https://github.com/alethical-org/alethical/issues/1985).
    """
    # The money search: its `people` group is the sitting legislators, and each row
    # states a chamber and a district. Read a real seeded member so the claim is in
    # the body rather than assumed to be.
    sitting = client.get("/api/v1/legislators", params={"limit": 1}).json()["data"]
    surname = sitting[0]["full_name"].split()[-1]
    search = client.get("/api/v1/campaign-finance/search", params={"q": surname})
    assert search.status_code == 200
    assert search.headers["Cache-Control"] == SHORT_WINDOW

    people = next(
        group for group in search.json()["data"]["groups"] if group["kind"] == "people"
    )
    assert people["results"], (
        "fixture must match a sitting member for this to prove anything"
    )
    for row in people["results"]:
        assert row["chamber"] is not None
        assert set(row) >= {"chamber", "district_code", "party"}

    # The money summary: `sitting_member_count` counts who holds office now.
    summary = client.get("/api/v1/campaign-finance/summary")
    assert summary.status_code == 200
    assert summary.headers["Cache-Control"] == SHORT_WINDOW
    confirmations = summary.json()["data"]["legislator_committee_confirmations"]
    assert confirmations["sitting_member_count"] is not None


def test_a_read_naming_a_confirmed_committee_for_a_member_gets_the_short_window(client):
    """Current committee-ownership answers, including legacy finance, stay short.

    A confirmation can be taken back: `withdrawn` is a real third decision state
    with its own `withdrawn_at`, `withdrawal_reason` and `withdrawn_by`
    (`alethical/db/models.py`, and
    `docs/architecture/campaign-finance-system-design.md` §5.1). Somebody withdraws
    one precisely when money was attached to the WRONG legislator, so a held copy
    would keep naming that person for as long as the window allowed. That is an
    identity error about a named person, which
    `.claude/rules/grounded-answers.md` rule 3 exists to prevent, and it is a
    different kind of wrong from an out-of-date figure carrying its own date.

    `confirmed_member_count` on the summary is the same claim counted, so it is read
    through a real request, as is the separate confirmation answer, which does not
    need a money release. The 3 finance routes that serve `link_state` or
    `confirmed_for` need a seeded money release to answer 200, which this fixture has
    not got, so real paths for them go through the decision function the middleware
    itself calls; `alethical/tests/test_legislator_finance_years.py` reads the span
    route's header through a real request.
    """
    summary = client.get("/api/v1/campaign-finance/summary")
    assert summary.status_code == 200
    assert summary.headers["Cache-Control"] == SHORT_WINDOW
    confirmations = summary.json()["data"]["legislator_committee_confirmations"]
    assert "confirmed_member_count" in confirmations
    confirmation = client.get("/api/v1/committees/41363/confirmation")
    assert confirmation.status_code == 200
    assert confirmation.headers["Cache-Control"] == SHORT_WINDOW

    for identity_bearing in (
        "/api/v1/legislators/abc-123/campaign-finance",
        "/api/v1/legislators/abc-123/campaign-finance/years",
        "/api/v1/committees/41363/finance",
    ):
        assert public_cache_control_for_path(identity_bearing) == SHORT_WINDOW, (
            identity_bearing
        )


def test_a_read_that_claims_something_current_says_when_it_last_checked(
    client, monkeypatch
):
    """The 2 reads that can answer here state the moment the origin confirmed the
    claim, in the body.

    A window bounds one hop. It cannot bound what a reader sees, because a page
    built around an answer can itself be held, and the app's own store never sees a
    header at all. So the moment travels as a served field and every later hop adds
    the age it measured
    (https://github.com/alethical-org/alethical/issues/2023,
    ``apps/frontend/src/lib/currentClaimFreshness.ts``).

    The clock is pinned rather than read. A test that compared the answer against
    ``datetime.now`` could only assert that now is now, and would pass just as well
    if the field were filled in from the day the records were copied.
    """
    checked_at = datetime(2026, 9, 7, 12, 0, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(public, "_utc_now", lambda: checked_at)

    summary = client.get("/api/v1/campaign-finance/summary")
    assert summary.status_code == 200
    assert summary.json()["data"]["current_claim_validated_at"] == (
        "2026-09-07T12:00:00Z"
    )

    sitting = client.get("/api/v1/legislators", params={"limit": 1}).json()["data"]
    surname = sitting[0]["full_name"].split()[-1]
    search = client.get("/api/v1/campaign-finance/search", params={"q": surname})
    assert search.status_code == 200
    assert search.json()["data"]["current_claim_validated_at"] == (
        "2026-09-07T12:00:00Z"
    )

    # The 2 per-member routes need a seeded money release to answer 200, so the
    # function itself is read here and the field's presence on those payloads is
    # held by `apps/frontend/src/lib/__tests__/currentClaimFreshness.test.ts`,
    # which counts all 4.
    assert public.current_claim_validated_at() == checked_at


def test_the_validation_time_is_none_of_the_record_dates_beside_it(client, monkeypatch):
    """Three kinds of date sit on one money payload and only one of them expires.

    ``as_of`` and ``downloads_fetched_at`` say when we copied Minnesota's own
    publications; a figure carrying one of those is allowed to be old, and
    ``docs/architecture/campaign-finance-system-design.md`` prefers an old labelled
    figure to a blank one. The validation time says when we last confirmed a claim
    about the state of the world right now. Collapsing any 2 of the 3 would either
    expire figures that are fine or keep naming a person nobody stands behind.
    """
    monkeypatch.setattr(
        public, "_utc_now", lambda: datetime(2026, 9, 7, 12, 0, 0, tzinfo=timezone.utc)
    )

    data = client.get("/api/v1/campaign-finance/summary").json()["data"]

    validated_at = data["current_claim_validated_at"]
    assert validated_at == "2026-09-07T12:00:00Z"
    assert validated_at != data["register"]["as_of"]
    assert validated_at != data["freshness"]["downloads_fetched_at"]
    assert (
        validated_at
        != data["legislator_committee_confirmations"]["newest_confirmation_at"]
    )


def test_a_read_of_only_dated_money_records_carries_no_validation_time(client):
    """A dated record has nothing to expire, so it is not given a clock.

    Serving one anyway would invite a caller to age out figures that are correct,
    which is the opposite mistake and the one that empties a working page.
    """
    for path in [
        "/api/v1/campaign-finance/committees",
        "/api/v1/campaign-finance/filings",
        "/api/v1/campaign-finance/races?year=2026",
    ]:
        response = client.get(path)
        assert response.status_code == 200, path
        assert "current_claim_validated_at" not in _every_key(
            response.json()["data"]
        ), path


def test_the_browser_is_allowed_to_read_how_long_a_cache_held_an_answer():
    """`Age` is exposed to the app, which is the only way it can learn what the
    shared caches added.

    A browser hides every cross-origin response header a server does not list, and
    a hidden header is indistinguishable from an absent one. Without this the app
    has to assume the worst its window allows on every read, so the deadline still
    holds and every reader pays the whole cache window for it.
    """
    app = create_app()
    exposed = [
        middleware
        for middleware in app.user_middleware
        if middleware.cls is CORSMiddleware
    ]
    assert exposed, "the API must still send CORS headers at all"
    assert "Age" in exposed[0].kwargs["expose_headers"]


def test_a_bill_read_gets_the_short_window(client):
    """Bill records change daily, so no copy of one may be a day old.

    `.github/workflows/vote-backfill.yml` re-reads and writes these records every
    day at 09:00 UTC. A long stale window would hand a reader a week-old bill
    status, the harm `.claude/rules/grounded-answers.md` rule 7 names: "a
    status-stale answer misframes enacted law as a pending proposal."
    """
    for path in ["/api/v1/bills", "/api/v1/bills/94-2025-SF1832", "/api/v1/meta"]:
        response = client.get(path)
        assert response.status_code == 200, path
        assert response.headers["Cache-Control"] == SHORT_WINDOW, path


def test_a_vote_read_gets_the_short_window(client):
    """A roll call is rewritten by the same daily job, so it keeps the short window
    for the same reason a bill read does."""
    response = client.get("/api/v1/bills/94-2025-SF1832/votes")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == SHORT_WINDOW


def test_a_signed_in_read_is_never_given_a_shared_window(client, auth_headers):
    """A request carrying Authorization is never stamped with either shared window,
    so no signed-in reader's answer can be held at a cache other people read from."""
    for path in [
        "/api/v1/campaign-finance/committees",
        "/api/v1/campaign-finance/summary",
        "/api/v1/bills",
    ]:
        signed_in = client.get(path, headers=auth_headers)
        assert signed_in.headers.get("Cache-Control") not in (
            LONG_WINDOW,
            MONEY_BROWSER,
            SHORT_WINDOW,
        ), path
        assert "Cloudflare-CDN-Cache-Control" not in signed_in.headers, path


def test_only_the_6_named_money_record_reads_get_the_long_window(client):
    """The path-based default grants exactly 6 routes the long window.

    Committee finance's explicit dated-only query is tested against a real numeric
    request in test_committee_page_reads.py. A path alone deliberately cannot grant
    that window, because the default finance answer still carries a current claim.

    This is the guard the address-prefix rule could not give us. Under a prefix a
    route was granted the long window by where its address sat, so an answer that
    was not a dated record could ride along and nothing here would notice
    (https://github.com/alethical-org/alethical/issues/1985). The list is swept from
    the app's own routes rather than typed out, so a new route appears in this test
    the moment it is added.

    Asserting the exact set both ways is the point: a route wrongly promoted shows
    up as an extra, and a route wrongly demoted shows up as a missing one.
    """
    app = client.app
    served = {
        path
        for path, operations in app.openapi()["paths"].items()
        if "get" in operations and path.startswith("/api/v1/")
    }
    assert len(served) > 30, "the sweep must see the whole read surface"

    def concrete(path: str) -> str:
        # A path template carries {placeholders}; the middleware sees a real
        # address, so fill them in before deciding.
        out = []
        for piece in path.split("/"):
            out.append("42" if piece.startswith("{") and piece.endswith("}") else piece)
        return "/".join(out)

    long_windowed = {
        path
        for path in served
        if public_cache_control_for_path(concrete(path)) == MONEY_BROWSER
    }
    assert long_windowed == {
        "/api/v1/campaign-finance/committees",
        "/api/v1/campaign-finance/filings",
        "/api/v1/campaign-finance/outside-spending",
        "/api/v1/campaign-finance/outside-spending/names",
        "/api/v1/campaign-finance/payments-under-name",
        "/api/v1/campaign-finance/races",
    }

    # Every other public read, named or not, gets the short one.
    for path in served - long_windowed:
        assert public_cache_control_for_path(concrete(path)) == SHORT_WINDOW, path


def test_an_unclassified_route_gets_the_short_window_whatever_its_address(client):
    """A route nobody has classified is short, including one filed under the money
    address. Being safe by default is what the address prefix could not do: it
    handed the long window to anything filed beneath it, sight unseen."""
    for invented in (
        "/api/v1/campaign-finance/something-nobody-has-classified",
        "/api/v1/campaign-finance/committees/extra",
        "/api/v1/campaign-finance/",
        "/api/v1/campaign-finance/search",
        "/api/v1/campaign-finance/summary",
        "/api/v1/bills",
    ):
        assert public_cache_control_for_path(invented) == SHORT_WINDOW, invented


def test_the_2_windows_stay_the_lengths_their_reasoning_names():
    """The money window's stale allowance at Cloudflare is capped at a day, not a
    week, because a publish clears those copies only once clearing is armed (#1979).
    The short window is 5 minutes."""
    assert "stale-while-revalidate=86400" in LONG_WINDOW
    assert "stale-while-revalidate=604800" not in LONG_WINDOW
    assert "stale-while-revalidate=604800" not in SHORT_WINDOW
    assert (
        public_cache_control_for_path("/api/v1/campaign-finance/races") == MONEY_BROWSER
    )
    assert public_cache_control_for_path("/api/v1/bills") == SHORT_WINDOW


def test_a_browser_never_shows_its_own_old_copy_of_a_money_record(client):
    """The browser half of a money record's header allows no saved copy to be shown
    first, not even while it refreshes (#1979). ``max-age=0`` alone would not do it,
    because a browser honours ``stale-while-revalidate`` and would draw a day-old
    answer first. The day of grace lives in the Cloudflare-only header, which
    Cloudflare does not pass on to the browser, and a short-window read never gets it.
    """
    assert "max-age=0" in MONEY_BROWSER and "must-revalidate" in MONEY_BROWSER
    assert "stale" not in MONEY_BROWSER
    money = client.get("/api/v1/campaign-finance/races?year=2026")
    assert money.headers["Cache-Control"] == MONEY_BROWSER
    assert money.headers["Cloudflare-CDN-Cache-Control"] == LONG_WINDOW
    bills = client.get("/api/v1/bills")
    assert bills.headers["Cache-Control"] == SHORT_WINDOW
    assert "Cloudflare-CDN-Cache-Control" not in bills.headers
