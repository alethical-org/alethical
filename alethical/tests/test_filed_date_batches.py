from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import delete, text
from sqlalchemy.orm import Session

from alethical.db import models as schema
from alethical.db.session import get_engine
from alethical.pipeline import record_refresh as runner
from alethical.pipeline.campaign_finance_report_documents import DocumentOutcome
from alethical.tests.filed_figures import publish_filings_snapshot
from alethical.tests.finance_fixtures import finance_db  # noqa: F401
from scripts import backfill_campaign_finance_filed_dates as dates

JOB = runner.RefreshJob(
    "filing-dates-recent",
    timedelta(hours=1),
    timedelta(minutes=5),
    ("unused",),
    "https://cfb.mn.gov/",
    "test",
    lane="filing-dates",
)


def wanted(row_number, year=2026):
    return dates.Wanted(
        registration_number=f"{10000 + row_number}",
        filing_year=year,
        report_type="YE",
        special_election=False,
        amendment_index=0,
        row_number=row_number,
        kind=schema.CampaignFinanceFilerKind.candidate_committee,
    )


@pytest.fixture
def engine(seed_database):
    engine = get_engine()
    with Session(engine) as db:
        db.execute(delete(schema.SourceRefreshAttempt))
        db.execute(delete(schema.SourceRefreshState))
        db.commit()
    yield engine
    with Session(engine) as db:
        db.execute(delete(schema.SourceRefreshAttempt))
        db.execute(delete(schema.SourceRefreshState))
        db.commit()


@pytest.fixture
def live_snapshot(engine):
    """Publish a filings snapshot for the pass, restoring the previous pointer after."""
    with Session(engine) as db:
        current = db.get(schema.CampaignFinanceFilingCurrentSnapshot, True)
        previous = current.snapshot_id if current else None

    def publish():
        with Session(engine) as db:
            now = datetime.now(UTC)
            snapshot = schema.CampaignFinanceFilingSnapshot(
                fetch_started_at=now,
                fetch_completed_at=now,
                status=schema.CampaignFinanceSnapshotStatus.loaded,
            )
            db.add(snapshot)
            db.flush()
            pointer = db.get(schema.CampaignFinanceFilingCurrentSnapshot, True)
            if pointer is None:
                pointer = schema.CampaignFinanceFilingCurrentSnapshot(id=True)
                db.add(pointer)
            pointer.snapshot_id = snapshot.id
            db.commit()
            return str(snapshot.id)

    yield publish
    with Session(engine) as db:
        db.execute(
            text("UPDATE cf_filing_current SET snapshot_id=:previous"),
            {"previous": previous},
        )
        db.commit()


@pytest.fixture
def source(monkeypatch):
    """Board answers by row number; every stored date is recorded, not written."""
    answers = {}
    asked = []
    stored = []

    def fetch(http, *, registration_number, **kwargs):
        row = int(registration_number) - 10000
        asked.append(row)
        outcome = answers.get(row, DocumentOutcome.served)
        return SimpleNamespace(body=b"pdf"), outcome, None

    def store(db, snapshot_id, item, filed_date):
        stored.append(item.row_number)
        return True

    monkeypatch.setattr(dates, "fetch_document", fetch)
    monkeypatch.setattr(dates, "extract_lines", lambda body: (["stamp"], 1))
    monkeypatch.setattr(
        dates, "filed_date_from_lines", lambda lines: (date(2026, 10, 1), [])
    )
    monkeypatch.setattr(dates, "_store", store)
    monkeypatch.setattr(dates, "REQUEST_SPACING_SECONDS", 0)
    monkeypatch.setattr(dates, "http_session", lambda: SimpleNamespace(close=lambda: 0))
    monkeypatch.setattr(dates, "DatabaseRequestLimiter", lambda engine: None)
    monkeypatch.setattr(dates, "RateLimitedSession", lambda session, limiter: session)
    return SimpleNamespace(answers=answers, asked=asked, stored=stored)


def claim(engine):
    with Session(engine) as db:
        result = runner.claim_job(db, JOB, force=True)
    assert result is not None
    return str(result.token)


def turn(engine, token, *, limit=2, seconds=120):
    return dates.run_batch(
        engine,
        name=JOB.name,
        token=token,
        year_from=2025,
        limit=limit,
        max_seconds=seconds,
        carry_forward=False,
        progress=lambda message: None,
    )


def test_unavailable_reports_do_not_stop_later_reports_being_dated(
    engine, live_snapshot, source, monkeypatch
):
    snapshot_id = live_snapshot()
    items = [wanted(1), wanted(2), wanted(3)]
    # Undated reports stay wanted; only the saved position moves past them.
    monkeypatch.setattr(dates, "_wanted", lambda db, snapshot, year: list(items))
    source.answers[1] = DocumentOutcome.not_found
    token = claim(engine)

    first = turn(engine, token)
    assert first.exit_code == 75
    assert source.asked == [1, 2]
    assert source.stored == [2]

    second = turn(engine, token)
    assert source.asked == [1, 2, 3]
    assert source.stored == [2, 3]
    # The finished pass reports what the whole pass did, then starts over next time.
    assert second.asked == 3 and second.dated == 2
    assert second.finding()["filings_snapshot_id"] == snapshot_id
    assert second.exit_code == 2
    assert "filing_date_pass" not in runner.load_progress(engine, JOB.name, token)


def test_a_newly_published_register_restarts_the_pass(
    engine, live_snapshot, source, monkeypatch
):
    live_snapshot()
    monkeypatch.setattr(
        dates, "_wanted", lambda db, snapshot, year: [wanted(1), wanted(2), wanted(3)]
    )
    token = claim(engine)
    turn(engine, token)
    assert source.asked == [1, 2]

    live_snapshot()
    result = turn(engine, token)
    # Saved position belonged to the older register, so the new one starts at row 1.
    assert source.asked == [1, 2, 1, 2]
    assert result.asked == 2
    assert result.exit_code == 75


def test_deadline_saves_position_without_claiming_completion(
    engine, live_snapshot, source, monkeypatch
):
    live_snapshot()
    monkeypatch.setattr(
        dates, "_wanted", lambda db, snapshot, year: [wanted(1), wanted(2)]
    )
    clock = iter([0.0, 0.0])
    monkeypatch.setattr(
        dates,
        "time",
        SimpleNamespace(monotonic=lambda: next(clock, 500.0), sleep=lambda s: None),
    )
    token = claim(engine)
    result = turn(engine, token, limit=25, seconds=120)
    assert source.asked == [1]
    assert result.exit_code == 75 and result.incomplete
    saved = runner.load_progress(engine, JOB.name, token)["filing_date_pass"]
    assert saved["after_key"] == [-2026, "10001", 1]


def test_a_turn_that_lost_its_owner_writes_no_date(
    engine, live_snapshot, source, monkeypatch
):
    live_snapshot()
    monkeypatch.setattr(dates, "_wanted", lambda db, snapshot, year: [wanted(1)])
    token = claim(engine)

    def expire(*args, **kwargs):
        with Session(engine) as db:
            db.execute(
                text(
                    "UPDATE source_refresh_state SET lease_expires_at=clock_timestamp()"
                    " WHERE name=:name"
                ),
                {"name": JOB.name},
            )
            db.commit()
        return SimpleNamespace(body=b"pdf"), DocumentOutcome.served, None

    monkeypatch.setattr(dates, "fetch_document", expire)
    with pytest.raises(RuntimeError, match="lost its owner"):
        turn(engine, token)
    assert source.stored == []


def test_a_report_that_always_times_out_does_not_hold_the_pass(
    engine, live_snapshot, source, monkeypatch
):
    import requests

    live_snapshot()
    monkeypatch.setattr(
        dates, "_wanted", lambda db, snapshot, year: [wanted(1), wanted(2)]
    )

    def fetch(http, *, registration_number, **kwargs):
        row = int(registration_number) - 10000
        source.asked.append(row)
        if row == 1:
            raise requests.ReadTimeout("the Board did not answer")
        return SimpleNamespace(body=b"pdf"), DocumentOutcome.served, None

    monkeypatch.setattr(dates, "fetch_document", fetch)
    token = claim(engine)
    result = turn(engine, token, limit=25)
    assert source.asked == [1, 2] and source.stored == [2]
    # The finished pass marks the gap for review and retries it next pass; it is
    # not a failure that restarts the whole history straight away.
    assert result.outcomes["http_error"] == 1
    assert result.exit_code == 2


def test_unreadable_date_reasons_follow_the_pass_without_source_text(
    engine, live_snapshot, source, monkeypatch
):
    from alethical.pipeline.campaign_finance_report_documents import (
        filed_date_from_lines,
    )

    live_snapshot()
    items = [wanted(i) for i in range(1, 8)]
    monkeypatch.setattr(dates, "_wanted", lambda db, snapshot, year: items)
    token = claim(engine)
    outcomes = iter(
        [
            ([], None),
            ([" \t", ""], 1),
            (["Printed 02/10/2026"], 1),
            (
                [
                    "Received by the Board Julyy 24, 2026",
                    "Received by the Board July 24, 2026",
                ],
                1,
            ),
            (
                [
                    "Received by the Board July 24, 2026",
                    "Received by the Board July 25, 2026",
                ],
                2,
            ),
            (["Received by the Board July 25, 2026"], 1),
        ]
    )
    monkeypatch.setattr(dates, "extract_lines", lambda body: next(outcomes))
    monkeypatch.setattr(dates, "filed_date_from_lines", filed_date_from_lines)
    source.answers[7] = DocumentOutcome.not_found
    first = turn(engine, token, limit=3)
    assert first.exit_code == 75
    second = turn(engine, token, limit=4)
    assert source.stored == [6]
    assert second.exit_code == 2
    finding = second.finding()
    assert finding["outcomes"] == {
        "served": 6,
        "served_without_a_readable_date": 5,
        "not_found": 1,
    }
    assert finding["receipt_gaps"] == {
        "pdf_unreadable": 1,
        "no_extractable_text": 1,
        "no_matching_stamp": 1,
        "invalid_or_conflicting_stamp": 2,
    }
    assert "Julyy" not in str(finding)
    assert "Minnesota's gap" not in second.summary()


def test_reviewed_stamp_cannot_transfer_to_another_copy_or_report(
    engine, live_snapshot, source, monkeypatch
):
    from dataclasses import replace
    from hashlib import sha256
    from alethical.pipeline.campaign_finance_report_documents import (
        filed_date_from_lines,
    )

    live_snapshot()
    item = wanted(1)
    items = [
        item,
        replace(item, row_number=2, special_election=True),
        replace(item, row_number=3, amendment_index=1),
        replace(item, row_number=4, report_type="E"),
        wanted(5),
        replace(item, row_number=6, kind=schema.CampaignFinanceFilerKind.party_unit),
        replace(item, row_number=7, filing_year=2025),
    ]
    monkeypatch.setattr(dates, "_wanted", lambda db, snapshot, year: items)
    monkeypatch.setattr(dates, "extract_lines", lambda body: ([], 1))
    monkeypatch.setattr(dates, "filed_date_from_lines", filed_date_from_lines)
    monkeypatch.setattr(
        dates,
        "_reviewed_receipts",
        lambda: {
            ("10001", 2026, "YE", False, 0, item.kind): (
                sha256(b"pdf").hexdigest(),
                date(2026, 8, 13),
            )
        },
    )
    token = claim(engine)
    first = turn(engine, token, limit=10)
    assert first.dated == 1 and source.stored == [1]
    assert first.finding()["receipt_gaps"] == {"no_extractable_text": 6}
    monkeypatch.setattr(
        dates,
        "fetch_document",
        lambda *a, **kw: (
            SimpleNamespace(body=b"changed"),
            DocumentOutcome.served,
            None,
        ),
    )
    second = turn(engine, token, limit=10)
    assert second.dated == 0 and source.stored == [1]


def test_the_reviewed_receipts_have_one_exact_file_and_identity_each():
    import re

    reviews = dates._reviewed_receipts()
    assert reviews
    for (registration, year, period, special, amendment, kind), (
        digest,
        day,
    ) in reviews.items():
        assert registration.isdigit() and 2022 <= year <= day.year
        assert period and isinstance(special, bool) and amendment >= 0
        assert isinstance(kind, schema.CampaignFinanceFilerKind)
        assert re.fullmatch(r"[0-9a-f]{64}", digest)
    assert len({digest for digest, _ in reviews.values()}) == len(reviews)


def test_receipt_carry_forward_uses_agreed_dates(finance_db, capsys):  # noqa: F811
    db = finance_db

    def report(
        snapshot, number, registration, name="Year-End", cutoff=None, receipt=None
    ):
        row = schema.CampaignFinanceFilingReport(
            snapshot_id=snapshot,
            row_number=number,
            registration_number=registration,
            filing_year=2025,
            report_type="YE",
            report_name=name,
            cut_off_date=cutoff,
            special_election=False,
            effective_amendment_index=0,
            filed_date=receipt,
        )
        db.add(row)
        return row

    receipt = date(2026, 1, 31)
    cutoff = date(2025, 12, 31)
    old = publish_filings_snapshot(db, filings=[])
    report(old, 1, "10001", cutoff=cutoff, receipt=receipt)
    report(old, 2, "10002", name="Different Report", cutoff=cutoff, receipt=receipt)
    report(old, 3, "10003", cutoff=date(2025, 12, 30), receipt=receipt)
    report(old, 4, "10004", cutoff=cutoff, receipt=receipt)
    another = publish_filings_snapshot(db, filings=[])
    report(another, 1, "10004", cutoff=cutoff, receipt=date(2026, 2, 1))
    current = publish_filings_snapshot(db, filings=[])
    targets = [report(current, i, str(10000 + i), cutoff=cutoff) for i in range(1, 5)]
    db.flush()

    dates.describe(db, year_from=2025, limit=None)
    assert (
        "free, carried forward from an earlier snapshot: 1" in capsys.readouterr().out
    )

    db.execute(text(dates._CARRY_FORWARD_SQL), {"snapshot_id": current})
    db.expire_all()
    assert [row.filed_date for row in targets] == [receipt, None, None, None]
