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


def test_comparison_opens_exact_vendor_rows_across_years_without_transfers(
    finance_api, finance_db, board
):
    from alethical.db import models as m

    def row(number, **fields):
        return m.CampaignFinanceExpenditureRow(
            snapshot_id=board.expenditures_snapshot_id,
            row_number=number,
            vendor_name=VENDOR,
            committee_name="Filed payer",
            committee_reg_num="25252",
            amount=Decimal("40"),
            year=2024,
            **fields,
        )

    finance_db.add_all(
        [
            row(53, purpose="Printing"),
            row(
                54,
                type="Contribution",
                purpose="Transfer to local party",
                affected_committee_reg_num="32222",
            ),
        ]
    )
    finance_db.flush()
    query = {"vendor": VENDOR, "all_years": "true"}
    read = finance_api.get(URL + "/vendor-payments", params=query).json()["data"]
    assert read["year"] is None
    assert {r["number"] for r in read["rows"]} == {52, 53}
    amount = finance_api.get(URL + "/vendor-names", params={"q": VENDOR}).json()[
        "data"
    ]["amount"]
    assert Decimal(read["amount"]) == Decimal(amount) == Decimal("1240.5")
    for route in ("vendor-payments", "vendor-ranking"):
        result = finance_api.get(URL + "/" + route, params={"all_years": True})
        assert result.status_code == 200, result.text
        page = result.json()["data"]
        assert page["year"] is None
        if route == "vendor-ranking":
            ranked = next(r for r in page["rows"] if r["name"] == VENDOR)
            assert ranked["records"] == ranked["payers"] == 2
            assert Decimal(ranked["amount"]) == Decimal("1240.5")
        else:
            assert {r["number"] for r in page["rows"] if r["payee"] == VENDOR} == {
                52,
                53,
            }
    ranked = finance_api.get(URL + "/vendor-ranking", params={"q": VENDOR}).json()[
        "data"
    ]
    assert ranked["year"] == 2026
    assert Decimal(ranked["rows"][0]["amount"]) == Decimal("1200.5")
    # Run refused requests last. A refusal may roll back the fixture's savepoint.
    for route in ("vendor-payments", "vendor-ranking"):
        assert (
            finance_api.get(
                URL + "/" + route, params={"all_years": True, "year": 2026}
            ).status_code
            == 422
        )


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


def test_verified_vendor_payments_keep_the_exact_payer_and_source_row(
    finance_api, finance_db, board
):
    from alethical.db import models as m
    from alethical.tests.test_identity_confirmations import create, payee, rows_of

    expense = finance_db.get(
        m.CampaignFinanceExpenditureRow, (board.expenditures_snapshot_id, 52)
    )
    expense.committee_name = "Example for Senate"
    finance_db.commit()
    entity = create(
        finance_api,
        "organization",
        "Example Media",
        payee(board, [rows_of(finance_api)]),
    )
    finance_api.app.dependency_overrides[get_db]().connection()
    response = finance_api.get(URL + "/vendor-names", params={"q": VENDOR}).json()[
        "data"
    ]
    (group,) = response["verified"]
    assert group["id"] == entity["id"]
    assert group["payments"] == [
        {
            "row_number": 52,
            "name": VENDOR,
            "payer": "Example for Senate",
            "registration": "18135",
            "date": "2026-04-01",
            "amount": "1200.5000",
        }
    ]
    assert group["has_more"] is False
    assert group["evidence"][0]["row_numbers"] == [52]
    assert response["by_year"] == [{"year": 2026, "records": 1, "amount": "1200.5000"}]
    past = finance_api.get(
        URL + "/vendor-names",
        params={"q": VENDOR, "year": 2025, "version": response["version"]},
    ).json()["data"]
    assert past["verified"] == [] and past["records"] == 0
    assert past["by_year"] == response["by_year"]
    page = finance_api.get(
        URL + "/vendor-names",
        params={
            "q": VENDOR,
            "payment_entity": entity["id"],
            "payment_offset": 25,
            "version": response["version"],
        },
    ).json()["data"]["verified"][0]
    assert page["payments"] == [] and page["records"] == 1

    from uuid import uuid4
    from alethical.api.services.finance_large_evidence import source_pages

    scope = {
        "kind": "vendor_combined",
        "term": VENDOR,
        "entity": entity["id"],
        "year": None,
    }
    draft = finance_api.post(
        "/api/v1/finance/workspace/reports",
        json={
            "request_id": str(uuid4()),
            "title": "Vendor comparison",
            "groups": [
                {
                    "mode": "all_filtered",
                    "source_version": response["version"],
                    "context": {
                        "scope": scope,
                        "question": "Verified combined",
                        "position": "/money/vendor-names",
                    },
                }
            ],
        },
    )
    assert draft.status_code == 200, draft.text
    report = draft.json()["data"]
    figure, payment = report["findings"]
    assert figure["fields"]["amount"] == payment["fields"]["amount"] == "1200.5000"
    assert report["totals"][0]["count"] == 1
    assert figure["citations"][0]["locator"].endswith("52")
    assert VENDOR in figure["qualifications"][0]
    assert payment["citations"][0]["locator"].endswith("52")
    finance_api.app.dependency_overrides[get_db]().connection()
    batches = list(source_pages(finance_db, scope, response["version"], lambda _: None))
    assert [f["id"] for batch in batches for f in batch] == [
        f["source_id"] for f in report["findings"]
    ]
    with pytest.raises(HTTPException) as refused:
        investigations.resolve_findings(
            finance_db, scope, response["version"], ["foreign-row"]
        )
    assert refused.value.status_code == 422


def test_vendor_year_conflicts_rejected_before_querying_any_data():
    from alethical.api.routers import finance_investigations, finance_media_buys

    for read in (
        finance_investigations.vendor_payments,
        finance_investigations.vendor_ranking,
        finance_investigations.unclear_payees,
        finance_media_buys.vendor_mentions,
    ):
        options = (
            {"category": "expenditures"}
            if read is finance_investigations.unclear_payees
            else {}
        )
        with pytest.raises(HTTPException) as failure:
            read(year=2026, all_years=True, **options)
        assert failure.value.status_code == 422


def test_all_years_vendor_detail_preserves_payer_and_separates_mentions(
    finance_api, finance_db, board
):
    from alethical.db import models as m

    for idx, (year, payer) in enumerate(
        [(2024, "25252"), (2026, "25252"), (2026, "12121")]
    ):
        finance_db.add(
            m.CampaignFinanceExpenditureRow(
                snapshot_id=board.expenditures_snapshot_id,
                row_number=710 + idx,
                year=year,
                committee_reg_num=payer,
                amount=Decimal("25"),
                vendor_name="---",
                purpose="Consulting for Ads Vendor LLC",
            )
        )
    finance_db.flush()
    params = {"all_years": True, "payer": "25252", "category": "expenditures"}
    unnamed = finance_api.get(URL + "/unclear-payees", params=params).json()["data"]
    assert [r["number"] for r in unnamed["rows"]] == [710, 711]
    ranked = finance_api.get(URL + "/vendor-ranking", params=params).json()["data"]
    (payee,) = ranked["rows"]
    assert payee["name"] is None and payee["payers"] == 1
    assert Decimal(payee["amount"]) == Decimal("50")
    mentions = finance_api.get(
        "/api/v1/finance/media-buys/vendor-mentions",
        params={"all_years": True, "vendor": "Ads Vendor LLC"},
    ).json()["data"]
    assert mentions["year"] is None
    assert {r["number"] for r in mentions["rows"]} == {710, 711, 712}
