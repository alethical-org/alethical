"""Links to a past Legislature's bills keep working after a new one becomes current.

On January 4, 2027 the 95th Legislature becomes current, about a week before its
first bills are filed. A shared /bills/SF2483 link, and every question placed on a
2025-26 bill page, must still lead to that 2025-26 bill.
"""

from __future__ import annotations

import pytest
from sqlalchemy import delete, select, update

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


def test_short_bill_link_never_opens_a_legislature_not_yet_in_office(
    client, seed_database
):
    """A 95th bill loaded before January 4 is not what /bills/SF424299 means yet."""
    Bill = schema.Bill
    with get_session_factory()() as db:
        assert db.scalar(
            select(LegislativeSession.slug).where(LegislativeSession.is_current)
        ) == ("94-2025-regular")
        existed = db.scalar(
            select(LegislativeSession.id).where(
                LegislativeSession.slug == "95-2027-regular"
            )
        )
        refs = MinnesotaIngestionPipeline(db).seed_reference_data("0952027")
        future = refs["session"]
        assert future.is_current is not True
        chamber_id = db.scalar(select(Bill.chamber_id).limit(1))
        db.add(
            Bill(
                session_id=future.id,
                chamber_id=chamber_id,
                bill_key="95-2027-SF424299",
                file_type="SF",
                file_number=424299,
                title="Filed ahead of the new term",
                current_status="Introduced",
                has_current_summary=True,
            )
        )
        db.commit()
        future_id = future.id
    try:
        assert client.get("/api/v1/bills/SF424299").status_code == 404
        # Its full key still opens it.
        response = client.get("/api/v1/bills/95-2027-SF424299")
        assert response.json()["data"]["id"] == "95-2027-SF424299"
    finally:
        with get_session_factory()() as db:
            db.execute(delete(Bill).where(Bill.bill_key == "95-2027-SF424299"))
            if existed is None:
                db.execute(
                    delete(LegislativeSession).where(LegislativeSession.id == future_id)
                )
            db.commit()
