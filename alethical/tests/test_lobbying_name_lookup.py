"""Name discovery stays separate from the source IDs used to attribute money."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import event

from alethical.api.routers import finance_investigation_research as signed
from alethical.api.routers import lobbying as public
from alethical.api.services import lobbying, lobbying_donations
from alethical.api.services import lobbying_research as research
from alethical.db import models as m
from alethical.tests.test_lobbying_research import roster as base_directory


directory = base_directory


@pytest.fixture
def roster(monkeypatch, directory):
    monkeypatch.setattr(lobbying_donations, "current_release", lambda db: None)
    db = directory
    pair = lobbying.published_pair(db)
    db.add(
        m.LobbyistRow(
            snapshot_id=pair.lobbyist_snapshot_id,
            registration_number="1733",
            name="Aafedt, David M",
            formatted_name="David M Aafedt",
        )
    )
    db.add(
        m.LobbyistAssociation(
            snapshot_id=pair.lobbyist_snapshot_id,
            registration_number="5013",
            position=6,
            entity_id=888,
            principal_name="Alumni Athletes",
        )
    )
    db.flush()
    return db, pair


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("david aafedt", ["1733"]),
        ("Aafedt David", ["1733"]),
        ("Aafedt,  David M.", ["1733"]),
        ("aafed", ["1733"]),
        ("#001733", ["1733"]),
        ("#173", []),
        ("David Cook", []),
        ("Dav%d", []),
        ("D_vid", []),
        ("Aafedtt", []),
    ],
)
def test_person_words_and_registration_keep_one_source_number(roster, query, expected):
    db, pair = roster
    for view in ("lobbyists", "overview"):
        page = research.directory(db, view=view, q=query)
        assert [row["id"] for row in page["rows"]] == expected
    page = lobbying.lobbyists_page(
        db, pair, query=query, limit=25, offset=0, filing_scope=True
    )
    search = lobbying.lobbyist_search_page(db, pair, query=query, limit=25)
    for result in (page, search):
        assert [r["registration_number"] for r in result["lobbyists"]] == expected


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Chamber Minnesota", ["444"]),
        ("Commerce, MN", ["444"]),
        ("Chamb", ["444"]),
        ("Test Chamber", []),
        ("Minnesota Athletes", []),
        ("MN Athletes", []),
        ("Cham_er", []),
    ],
)
def test_principal_words_never_join_across_records(roster, query, expected):
    db, pair = roster
    for view in ("overview", "associations"):
        page = research.directory(db, view=view, q=query)
        assert [row["id"] for row in page["rows"]] == expected
    page = lobbying.principals_page(db, pair, query=query, limit=25, offset=0)
    search = lobbying.principal_search_page(
        db, pair, query=query, limit=25, name_match=None
    )
    for result in (page, search):
        assert [str(r["entity_id"]) for r in result["principals"]] == expected


def test_overview_reads_page_and_count_together_even_with_duplicate_ids(roster):
    db, _ = roster
    statements = []
    event.listen(
        db.connection(),
        "before_cursor_execute",
        lambda *args: statements.append(args[2]),
    )
    first = research.directory(db, view="overview", q="444", limit=1)
    assert len(statements) == 1
    assert first["total"] == 2 and first["next_offset"] == 1
    last = research.directory(db, view="overview", q="444", limit=1, offset=1)
    assert last["rows"][0]["kind"] != first["rows"][0]["kind"]
    assert last["total"] == 2 and last["next_offset"] is None
    beyond = research.directory(db, view="overview", q="444", limit=1, offset=2)
    assert not beyond["rows"] and beyond["total"] == 2


def test_search_routes_match_including_registration_lookup(roster, monkeypatch):
    db, _ = roster
    app = FastAPI()
    app.include_router(public.router)
    app.include_router(signed.router)
    app.dependency_overrides[public.get_db] = lambda: db
    app.dependency_overrides[signed.require_finance_read] = lambda: None
    monkeypatch.setattr(public, "pin_to_one_view", lambda db: None)
    monkeypatch.setattr(signed.committee_finance, "pin_to_one_view", lambda db: None)
    root = "/finance/research/lobbying/directory"
    with TestClient(app) as client:
        for endpoint, scope, view, query, number, field in (
            (
                "lobbyists",
                "filing",
                "lobbyists",
                "David Aafedt",
                "1733",
                "registration_number",
            ),
            ("principals", "all", "associations", "Commerce MN", "444", "entity_id"),
        ):
            path = f"/lobbying/{endpoint}"
            assert client.get(path, params={"q": "A\x00B"}).status_code == 422
            params = {"q": query, "scope": scope}
            result = client.get(path, params=params).json()["data"]
            assert [str(r[field]) for r in result[endpoint]] == [number]
            if endpoint == "principals":
                assert result["matched_on"] == "words_in_the_filed_name"
            for tab in (view, "overview"):
                result = client.get(root, params={"q": query, "view": tab}).json()[
                    "data"
                ]
                assert [r["id"] for r in result["rows"]] == [number]
        for query in ("#005013", "Brian Cook", "Cook Brian"):
            rows = client.get(
                root, params={"q": query, "view": "registrations"}
            ).json()["data"]["rows"]
            assert {r["registration_number"] for r in rows} == {"5013"}
