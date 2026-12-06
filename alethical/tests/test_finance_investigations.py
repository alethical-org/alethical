"""A report freezes the same cited rows and counted scope seen in search."""

# ruff: noqa: F811 -- pytest injects the imported fixtures by name
from decimal import Decimal
from fastapi import HTTPException
import pytest
from alethical.db.session import get_db
from alethical.api.services import finance_investigations as investigations
from alethical.tests.finance_fixtures import finance_db, finance_api  # noqa: F401
from alethical.tests.test_identity_confirmations import VENDOR, board  # noqa: F401

URL = "/api/v1/finance/investigations"


@pytest.mark.parametrize(
    ("question", "term", "year"),
    [
        (
            "Which committees paid Dying to Film, for what, and during which period?",
            "Dying to Film",
            None,
        ),
        ("Who paid Example Co in 2025?", "Example Co", 2025),
        ("Which  committees paid Example Co, for what purpose?", "Example Co", None),
        ("Spending on videography during 2026?", "videography", 2026),
        ("Which committees paid Dying to Film?", "Dying to Film", None),
    ],
)
def test_question_scope(question, term, year):
    scope = investigations.interpret(question)
    assert scope and scope.term == term and scope.year == year
    assert investigations.interpret("Why is insurance expensive?") is None


def test_cited_total_pins_selection_and_excludes_independent_spending(
    finance_api, finance_db, board
):  # noqa: F811
    finance_api.app.dependency_overrides[get_db]().connection()
    response = finance_api.get(
        URL, params={"q": "Who paid " + VENDOR.lower(), "year": 2026}
    )
    assert response.status_code == 200, response.text
    result = response.json()["data"]
    assert result["state"] == "reported"
    assert result["total"] == result["registrations"] == 1
    assert Decimal(result["amount"]) == Decimal("1200.5")
    (finding,) = result["findings"]
    assert finding["citations"][0]["locator"] == "Board expenditure download, record 52"
    assert finding["fields"]["payee_as_filed"] == VENDOR
    resolved = investigations.resolve_findings(
        finance_db, result["scope"], result["source_version"], [finding["id"]]
    )
    assert resolved["findings"] == result["findings"]
    assert (
        investigations.resolve_findings(
            finance_db, result["scope"], result["source_version"], []
        )["findings"]
        == []
    )
    with pytest.raises(HTTPException) as moved:
        investigations.resolve_findings(
            finance_db,
            {**result["scope"], "payer": "00000"},
            result["source_version"],
            [finding["id"]],
        )
    assert moved.value.status_code == 422
    assert (
        finance_api.get(URL, params={"q": VENDOR, "version": "stale"}).status_code
        == 409
    )


def test_document_answer_and_save_use_the_same_sources(finance_api, finance_db):  # noqa: F811
    finance_api.app.dependency_overrides[get_db]().connection()
    response = finance_api.get(URL, params={"q": "David Neal"})
    assert response.status_code == 200, response.text
    answer = response.json()["data"]
    assert answer["scope"]["kind"] == "document"
    finding = answer["findings"][0]
    assert finding["citations"][0]["pdf_page"] == 1
    assert investigations.resolve_findings(
        finance_db, answer["scope"], answer["source_version"], [finding["id"]]
    )["findings"] == [finding]


def test_vendor_year_choices_use_the_published_files_measurement(
    finance_api, finance_db, board
):
    from sqlalchemy import event
    from alethical.db import models

    snapshot = finance_db.get(
        models.CampaignFinanceSnapshot, board.expenditures_snapshot_id
    )
    snapshot.rows_by_year = {"2026": 1}
    finance_db.flush()
    sql = []

    def record(conn, cursor, statement, parameters, context, executemany):
        sql.append(" ".join(statement.lower().split()))

    bind = finance_db.get_bind()
    event.listen(bind, "before_cursor_execute", record)
    try:
        ranked = finance_api.get(URL + "/vendor-ranking").json()["data"]
    finally:
        event.remove(bind, "before_cursor_execute", record)
    assert ranked["years"] == [2026]
    assert not any("select distinct cf_expenditure_row.year" in stmt for stmt in sql)


def test_rank_uses_the_whole_year_and_exact_name_comparison(
    finance_api, finance_db, board
):  # noqa: F811
    finance_api.app.dependency_overrides[get_db]().connection()
    params = {"year": 2026, "q": VENDOR}
    ranked = finance_api.get(URL + "/vendor-ranking", params=params)
    assert ranked.status_code == 200, ranked.text
    data = ranked.json()["data"]
    assert data["year"] == 2026
    assert data["rows"][0]["payers"] == 1
    assert Decimal(data["rows"][0]["amount"]) == Decimal("1200.5")
    full = finance_api.get(URL + "/vendor-ranking", params={"year": 2026}).json()[
        "data"
    ]
    assert data["scope_amount"] == full["scope_amount"]
    compared = finance_api.get(URL + "/vendor-names", params=params)
    assert compared.status_code == 200, compared.text
    assert compared.json()["data"]["verified"] == []
    assert Decimal(compared.json()["data"]["amount"]) == Decimal("1200.5")
    partial = finance_api.get(
        URL + "/vendor-names", params={"year": 2026, "q": VENDOR[:4]}
    ).json()["data"]
    spelling = next(row for row in partial["alternatives"] if row["name"] == VENDOR)
    assert spelling["records"] == data["rows"][0]["records"]
    assert Decimal(spelling["amount"]) == Decimal("1200.5")


def test_filed_purpose_search_can_use_its_substring_index(finance_db, board):
    from sqlalchemy import select, text
    from sqlalchemy.dialects import postgresql

    # The seed is intentionally tiny. Show that PostgreSQL can use this index for
    # the actual reader predicate; a production-sized trial measures its benefit.
    release = investigations._release(finance_db, None)
    scope = investigations.Scope(kind="purpose", term="Videography")
    finance_db.execute(text("SET LOCAL enable_seqscan = off"))
    # Test the purpose condition independently of the equally usable snapshot
    # index. The full reader has separate tests for the snapshot and scope.
    _, matches_purpose = investigations._conditions(release, scope)
    purpose = select(investigations.Expense.row_number).where(matches_purpose)
    rendered = purpose.compile(
        dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}
    )
    plan = finance_db.scalars(text("EXPLAIN " + str(rendered))).all()
    assert any("ix_cf_expenditure_row_purpose_trgm" in line for line in plan)
