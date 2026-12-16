"""Links to a past Legislature's bills keep working after a new one becomes current.

On January 4, 2027 the 95th Legislature becomes current, about a week before its
first bills are filed. A shared /bills/SF2483 link, and every question placed on a
2025-26 bill page, must still lead to that 2025-26 bill.
"""

from __future__ import annotations

import pytest
from sqlalchemy import delete, select, update

from alethical.api.services import investigation_research
from alethical.db.schema import load_schema
from alethical.db.session import get_session_factory
from alethical.pipeline.minnesota import MinnesotaIngestionPipeline

schema = load_schema()
AskSuggestedAnswerCache = schema.AskSuggestedAnswerCache
LegislativeSession = schema.LegislativeSession

QUESTION = "SF 2483: How is student financial aid changing?"


@pytest.fixture
def new_legislature_is_current(seed_database, monkeypatch):
    """Make an empty 95th Legislature current, then put the seed back."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with get_session_factory()() as db:
        was_current = db.scalars(
            select(LegislativeSession.id).where(LegislativeSession.is_current.is_(True))
        ).all()
        existed = db.scalar(
            select(LegislativeSession.id).where(
                LegislativeSession.slug == "95-2027-regular"
            )
        )
        new = MinnesotaIngestionPipeline(db).seed_reference_data("0952027")["session"]
        db.execute(update(LegislativeSession).values(is_current=False))
        new.is_current = True
        db.execute(delete(AskSuggestedAnswerCache))
        db.commit()
        new_id = new.id
    yield
    with get_session_factory()() as db:
        db.execute(delete(AskSuggestedAnswerCache))
        db.execute(update(LegislativeSession).values(is_current=False))
        db.execute(
            update(LegislativeSession)
            .where(LegislativeSession.id.in_(was_current))
            .values(is_current=True)
        )
        if existed is None:
            db.execute(
                delete(LegislativeSession).where(LegislativeSession.id == new_id)
            )
        db.commit()


def test_short_bill_link_finds_the_last_legislature_bill(
    client, new_legislature_is_current
):
    response = client.get("/api/v1/bills/SF2483")
    assert response.status_code == 200
    assert response.json()["data"]["id"] == "94-2025-SF2483"
    # A number no session holds is still not found.
    assert client.get("/api/v1/bills/SF99999").status_code == 404


def test_bill_page_question_answers_about_its_own_bill(
    client, new_legislature_is_current, monkeypatch
):
    monkeypatch.setattr(
        "alethical.api.routers.ask.synthesize_grounded_answer",
        lambda *args, **kwargs: "One saved answer.",
    )
    # The page names its bill and the question's place on it.
    response = client.post(
        "/api/v1/ask",
        json={"content": QUESTION, "bill_id": "94-2025-SF2483", "suggestion_index": 0},
    )
    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["source"] == "predefined"
    assert payload["answer"]["bill"]["id"] == "94-2025-SF2483"
    assert payload["answer"]["citations"]

    saved = client.get("/api/v1/ask/suggestions/94-2025-SF2483/0")
    assert saved.status_code == 200
    assert saved.json()["data"]["answer"]["bill"]["id"] == "94-2025-SF2483"


def test_page_identity_never_overrides_a_different_question(
    client, new_legislature_is_current, monkeypatch
):
    monkeypatch.setattr(
        "alethical.api.routers.ask.synthesize_grounded_answer",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("a mismatched question must not reuse the page's bill")
        ),
    )
    response = client.post(
        "/api/v1/ask",
        json={
            "content": "SF 2483: Something the page never asked?",
            "bill_id": "94-2025-SF2483",
            "suggestion_index": 0,
        },
    )
    assert response.status_code == 200
    assert response.json()["data"]["source"] != "predefined"


@pytest.mark.parametrize("in_office", [False, True])
def test_first_unsummarized_bill_keeps_both_terms_distinct(
    client, new_legislature_is_current, in_office
):
    Bill = schema.Bill
    first_key = "95-2027-SF2483"
    previous_key = "94-2025-SF2483"
    future_only_key = "95-2027-SF424299"
    description = "Local road funding modified."
    official_url = "https://www.revisor.mn.gov/bills/95/2027/0/SF/2483/"
    with get_session_factory()() as db:
        previous_bill = db.scalar(select(Bill).where(Bill.bill_key == previous_key))
        new = db.scalar(
            select(LegislativeSession).where(
                LegislativeSession.slug == "95-2027-regular"
            )
        )
        if not in_office:
            new.is_current = False
            db.get(LegislativeSession, previous_bill.session_id).is_current = True
        db.add(
            Bill(
                session_id=new.id,
                chamber_id=previous_bill.chamber_id,
                bill_key=first_key,
                file_type="SF",
                file_number=2483,
                title="A bill for an act relating to transportation",
                short_title="Title from an older summary",
                description=description,
                official_url=official_url,
                current_status="Introduced",
                has_current_summary=False,
            )
        )
        if not in_office:
            db.add(
                Bill(
                    session_id=new.id,
                    chamber_id=previous_bill.chamber_id,
                    bill_key=future_only_key,
                    file_type="SF",
                    file_number=424299,
                    title="Filed ahead of the new term",
                    current_status="Introduced",
                    has_current_summary=False,
                )
            )
        db.commit()

    try:
        abbreviated = client.get("/api/v1/bills/SF2483")
        assert abbreviated.status_code == 200
        assert abbreviated.json()["data"]["id"] == (
            first_key if in_office else previous_key
        )
        for key in (first_key, previous_key):
            detail = client.get(f"/api/v1/bills/{key}")
            assert detail.status_code == 200
            assert detail.json()["data"]["id"] == key

        with get_session_factory()() as db:
            for query in ("SF2483", description, "relating to transportation"):
                result = investigation_research.read(
                    db, {"topic": "bills", "tab": "bills", "q": query}
                )
                item = next(
                    row
                    for row in result["findings"]
                    if row.get("path") == f"/bills/{first_key}"
                )
                assert item["title"] == description
                assert item["summary_available"] is False
                assert item["official_bill_url"] == official_url
                assert item["citations"][0]["source_url"] == official_url

        directory = client.get("/api/v1/bills?view=directory").json()
        if in_office:
            assert directory["page"]["total"] == 1
            (row,) = directory["data"]
            assert row["id"] == first_key
            assert row["description"] == description
            assert row["official_url"] == official_url
            assert row["summary_available"] is False
            assert row["ai_analysis"]["short_title"] is None
        else:
            assert all(row["id"] != first_key for row in directory["data"])
            assert client.get("/api/v1/bills/SF424299").status_code == 404
            assert client.get(f"/api/v1/bills/{future_only_key}").status_code == 200
    finally:
        with get_session_factory()() as db:
            db.execute(
                delete(Bill).where(Bill.bill_key.in_((first_key, future_only_key)))
            )
            db.commit()


def test_readback_checks_prior_bills_while_current_term_is_empty(
    client, new_legislature_is_current
):
    from datetime import datetime, UTC, timedelta
    from alethical.api.services.record_delivery import bill_probes

    with get_session_factory()() as db:
        probes = list(bill_probes(db, datetime.now(UTC) + timedelta(days=1)))
    assert probes[0].minimum == 0
    prior = [p for p in probes if p.expected.get("id", "").startswith("94-")]
    assert {p.key for p in prior} == {"bills", "directory"}
    for probe in probes:
        response = client.get("/api/v1" + probe.path)
        assert response.status_code == 200
        assert probe.matches(response.json()), probe.name
