"""Keep read costs bounded without skipping evidence or merging identifiers."""

from contextlib import contextmanager
from uuid import uuid4

from sqlalchemy import event

from alethical.api.services import lobbying
from alethical.api.services import lobbying_research as research
from alethical.db import models as m
from alethical.tests.test_lobbying_giving import giving_source as payment_source
from alethical.tests.test_lobbying_research import roster as seeded_roster

roster = seeded_roster
giving_source = payment_source


@contextmanager
def statement_count(db):
    connection = db.connection()
    statements = []

    def record(_connection, _cursor, statement, *_rest):
        statements.append(statement)

    event.listen(connection, "before_cursor_execute", record)
    try:
        yield statements
    finally:
        event.remove(connection, "before_cursor_execute", record)


def test_summary_covers_blank_years_without_separate_lookups(roster):
    pair = lobbying.published_pair(roster)
    roster.add(
        m.LobbyingExpenditureRow(
            snapshot_id=pair.expenditure_snapshot_id,
            row_number=30,
            report_year=2025,
            entity_id="444",
            principal="Later blank",
        )
    )
    roster.flush()
    with statement_count(roster) as statements:
        data = lobbying.summary(roster, pair)
    assert (data["first_year"], data["last_year"]) == (2024, 2025)
    assert data["latest_reported_year"] == 2024
    assert data["registered_lobbyists"] == 2
    assert data["principals_reporting"] == 4
    assert len(statements) == 1
    page = research.directory(roster, view="associations")
    assert page["source_years"] == [2025, 2024]
    assert page["year"] == page["source_latest_year"] == 2024
    combined = research.directory(roster, view="associations", year="all")
    assert combined["year"] is None and combined["source_latest_year"] == 2024


def test_directory_counts_distinct_clients_during_roster_read(roster, giving_source):
    pair = lobbying.published_pair(roster)
    _, add = giving_source
    add("5013", 2024, "20", 500)
    roster.add(
        m.LobbyistAssociation(
            snapshot_id=pair.lobbyist_snapshot_id,
            registration_number="5013",
            position=6,
            entity_id=444,
            principal_name="Alternate name",
        )
    )
    roster.flush()
    with statement_count(roster) as statements:
        data = lobbying.lobbyists_page(
            roster, pair, limit=25, offset=0, filing_scope=True
        )
    assert {
        r["registration_number"]: r["principal_count"] for r in data["lobbyists"]
    } == {"5013": 5, "444": 0}
    # The fixture stubs release and proof lookup. The snapshot check and donor
    # sums must still run. A second trip for client counts is unnecessary.
    assert len(statements) == 3
    # Joining the whole roster to raw gifts can scan unrelated donors in
    # registration-number order. Join only after grouping lobbyist gifts.
    totals = next(sql for sql in statements if "bool_and" in sql)
    assert totals.index("GROUP BY") < totals.index("JOIN lobbyist_row")


def test_association_directory_reads_coverage_and_representation_once(roster):
    with statement_count(roster) as statements:
        data = research.directory(roster, view="associations")
    assert data["source_years"] == [2024] and data["year"] == 2024
    assert {r["id"] for r in data["rows"] if r["represented"]} == {
        "444",
        "222",
        "333",
        "555",
        "666",
    }
    assert len(statements) == 3
    with statement_count(roster) as statements:
        combined = research.directory(
            roster, view="associations", year="all", represented=True
        )
    assert combined["total"] == 5
    assert len(statements) == 4


def test_lookup_keeps_each_alias_distinct_in_the_current_release(roster):
    pair = lobbying.published_pair(roster)
    for position, snapshot, alias in (
        (6, pair.lobbyist_snapshot_id, "Alternate Federation"),
        (7, pair.lobbyist_snapshot_id, "Another Federation"),
        (8, uuid4(), "Earlier Federation"),
    ):
        roster.add(
            m.LobbyistAssociation(
                snapshot_id=snapshot,
                registration_number="5013",
                position=position,
                entity_id=444,
                principal_name=alias,
            )
        )
    roster.flush()
    for query, total in (
        ("Federation", 1),
        ("Chamber", 1),
        ("Alternate Chamber", 0),
        ("Earlier", 0),
    ):
        data = research.directory(roster, view="associations", q=query)
        assert data["total"] == total
        if total:
            assert data["rows"][0]["id"] == "444"
            assert data["rows"][0]["represented"] is True


def test_current_profile_gets_nonblank_latest_year_with_name(roster, monkeypatch):
    pair = lobbying.published_pair(roster)
    monkeypatch.setattr(lobbying, "current_release", lambda db: None)
    with statement_count(roster) as statements:
        person = lobbying.lobbyist(roster, pair, "444")
    assert person["latest_reported_year"] == 2024
    assert len(statements) == 2
    # An older registration still receives the source year without a person row.
    assert lobbying.lobbyist(roster, pair, "0099")["latest_reported_year"] == 2024
