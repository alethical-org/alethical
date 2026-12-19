"""Shared notice amendments serialize short writes, independently of money."""

from datetime import UTC, datetime
import json
from types import SimpleNamespace

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from alethical.db import models as schema
from alethical.db.session import get_engine
from alethical.pipeline import campaign_finance_notices as notices
from alethical.pipeline.notice_collection_lock import (
    hold_notice_writer,
    notice_commit,
    NoticeWriterBusy,
    NoticeWriterLost,
    KEY,
)


@pytest.fixture
def engine(seed_database):
    engine = get_engine()
    with Session(engine) as db:
        db.execute(delete(schema.CampaignFinanceRefreshState))
        db.commit()
    return engine


def test_money_and_distinct_collectors_can_start_but_same_collector_cannot(engine):
    with (
        Session(engine) as money,
        Session(engine) as notice,
        Session(engine) as statement,
    ):
        # The legacy money lease uses a different durable key.
        with hold_notice_writer(money, key="full_run_lease"):
            with hold_notice_writer(notice, key="notice_collector"):
                with hold_notice_writer(statement, key="statement_collector"):
                    with Session(engine) as other:
                        with pytest.raises(NoticeWriterBusy):
                            with hold_notice_writer(other, key="notice_collector"):
                                pass


def test_statement_amendment_and_notice_mutation_share_one_short_lock(
    engine, monkeypatch
):
    monkeypatch.setattr(
        "alethical.pipeline.notice_collection_lock.SHARED_WAIT_SECONDS", 0
    )
    with Session(engine) as notice, Session(engine) as statement:
        with hold_notice_writer(notice, key="notice_collector"):
            with hold_notice_writer(statement, key="statement_collector"):
                with hold_notice_writer(statement):
                    with pytest.raises(NoticeWriterBusy):
                        with hold_notice_writer(notice):
                            pass
                # Notice work can begin before the full statement scan ends.
                with hold_notice_writer(notice):
                    notice_commit(notice)


def test_expired_owner_cannot_commit_or_delete_replacement_lock(engine):
    with Session(engine) as old, Session(engine) as replacement:
        with hold_notice_writer(old):
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "UPDATE cf_refresh_state SET value=value || CAST(:value AS jsonb) WHERE key=:key"
                    ),
                    {
                        "key": KEY,
                        "value": json.dumps({"expires_at": "2000-01-01T00:00:00Z"}),
                    },
                )
            with hold_notice_writer(replacement):
                old.add(
                    schema.CampaignFinanceNoticeListCopy(
                        fetched_at=datetime.now(UTC),
                        page_sha256="a" * 64,
                        notice_count=123456,
                        covered_years=[2026],
                        source_url="https://example.test",
                    )
                )
                with pytest.raises(NoticeWriterLost):
                    notice_commit(old)
                assert (
                    replacement.scalar(
                        select(schema.CampaignFinanceRefreshState).where(
                            schema.CampaignFinanceRefreshState.key == KEY
                        )
                    )
                    is not None
                )
        with Session(engine) as db:
            assert (
                db.scalar(
                    select(schema.CampaignFinanceNoticeListCopy).where(
                        schema.CampaignFinanceNoticeListCopy.notice_count == 123456
                    )
                )
                is None
            )


@pytest.mark.parametrize(
    "scope,current,not_served",
    [("all only 123", True, []), ("all", False, []), ("all", True, ["source refused"])],
)
def test_partial_or_stale_statement_scan_never_dates_the_full_copy(
    engine, monkeypatch, scope, current, not_served
):
    monkeypatch.setattr(
        notices.filings,
        "fetch_catalogue",
        lambda *a: (SimpleNamespace(status_code=200, json=lambda: {}), [], []),
    )
    monkeypatch.setattr(notices, "parse_catalogue_statements", lambda *a: ([], []))
    monkeypatch.setattr(notices, "record_catalogue_statements", lambda *a: (0, 0, None))
    monkeypatch.setattr(notices, "parse_catalogue_notice_amendments", lambda *a: {})
    monkeypatch.setattr(
        notices, "fetch_missing_statement_pdfs", lambda *a, **k: (0, [], not_served)
    )
    with Session(engine) as db:
        before = len(db.scalars(select(schema.CampaignFinanceStatementScan)).all())
        report = notices.scan_catalogues_for_statements(
            db,
            None,
            None,
            filers=[(schema.CampaignFinanceFilerKind.candidate_committee, "123")],
            segment=(2025, 2026),
            scope=scope,
            dry_run=False,
            spacing_seconds=0,
            completion_check=lambda: current,
        )
        assert (
            len(db.scalars(select(schema.CampaignFinanceStatementScan)).all()) == before
        )
        if not current:
            assert report.failures


def test_reference_materializes_rows_before_pruning_and_rejects_changed_pointer(engine):
    from alethical.pipeline.campaign_notice_reference import load_reference

    now = datetime.now(UTC)
    with Session(engine) as db:
        previous = db.get(schema.CampaignFinanceFilingCurrentSnapshot, True)
        previous_id = previous.snapshot_id if previous else None
        snapshot = schema.CampaignFinanceFilingSnapshot(
            fetch_started_at=now,
            fetch_completed_at=now,
            status=schema.CampaignFinanceSnapshotStatus.loaded,
            filer_count=2,
        )
        db.add(snapshot)
        db.flush()
        db.add(
            schema.CampaignFinanceFiler(
                snapshot_id=snapshot.id,
                registration_number="999998",
                name="Reference",
                kind=schema.CampaignFinanceFilerKind.candidate_committee,
                candidate_name="Source Name",
                office="House",
                district="1A",
            )
        )
        if previous is None:
            previous = schema.CampaignFinanceFilingCurrentSnapshot(id=True)
            db.add(previous)
        previous.snapshot_id = snapshot.id
        db.commit()
        with pytest.raises(ValueError, match="incomplete"):
            load_reference(engine)
        snapshot.filer_count = 1
        db.commit()
        db.add(
            schema.CampaignFinanceFiler(
                snapshot_id=snapshot.id,
                registration_number="999997",
                name="Retained source filer",
                kind=schema.CampaignFinanceFilerKind.party_unit,
                retained_from_snapshot_id=snapshot.id,
            )
        )
        db.commit()
        reference = load_reference(engine)
        db.execute(
            delete(schema.CampaignFinanceFiler).where(
                schema.CampaignFinanceFiler.snapshot_id == snapshot.id
            )
        )
        previous.snapshot_id = previous_id
        db.commit()
        assert (
            next(
                f for f in reference.filers if f.registration_number == "999998"
            ).candidate_name
            == "Source Name"
        )
        assert len(reference.filers) == 2
        assert not reference.still_current(db)
        db.rollback()
        db.delete(snapshot)
        db.commit()


def test_scan_waits_out_a_brief_notice_write_without_restarting(engine, monkeypatch):
    from alethical.pipeline import notice_collection_lock as lock

    pauses = []
    with Session(engine) as statement, Session(engine) as other:
        with hold_notice_writer(statement, key="statement_collector"):
            with hold_notice_writer(other):

                def release(seconds):
                    assert not statement.in_transaction()
                    pauses.append(seconds)
                    other.execute(
                        delete(schema.CampaignFinanceRefreshState).where(
                            schema.CampaignFinanceRefreshState.key == KEY
                        )
                    )
                    other.commit()

                monkeypatch.setattr(lock, "sleep", release, raising=False)
                with hold_notice_writer(statement):
                    assert KEY in statement.info[lock.INFO_KEY]
                assert len(pauses) == 1 and 0 < pauses[0] < 1


def test_empty_catalogue_still_checks_amendments_without_a_statement_write(
    engine, monkeypatch
):
    amendments = []
    monkeypatch.setattr(
        notices.filings,
        "fetch_catalogue",
        lambda *a: (SimpleNamespace(status_code=200, json=lambda: {}), [], []),
    )
    monkeypatch.setattr(notices, "parse_catalogue_statements", lambda *a: ([], []))
    monkeypatch.setattr(
        notices,
        "record_catalogue_statements",
        lambda *a: pytest.fail("unnecessary write lock"),
    )
    monkeypatch.setattr(
        notices, "parse_catalogue_notice_amendments", lambda *a: {(2026, 42): 2}
    )
    monkeypatch.setattr(
        notices,
        "record_notice_amendment",
        lambda *a, **kw: amendments.append(kw["board_notice_id"]),
    )
    monkeypatch.setattr(
        notices, "fetch_missing_statement_pdfs", lambda *a, **k: (0, [], [])
    )
    with Session(engine) as db:
        result = notices.scan_catalogues_for_statements(
            db,
            None,
            None,
            filers=[("kind", "123")],
            segment="2025-26",
            scope="all only 123",
            dry_run=False,
            spacing_seconds=0,
        )
        assert result.catalogues_read == 1
        assert amendments == [42]


def test_statement_completion_uses_the_actual_catalogue_requests(engine):
    from uuid import uuid4

    from alethical.pipeline.campaign_notice_reference import (
        NoticeFiler,
        NoticeReference,
    )

    now = datetime.now(UTC)
    kind = schema.CampaignFinanceFilerKind
    original = NoticeReference(
        uuid4(),
        None,
        (
            NoticeFiler(kind.candidate_committee, "999991", "House", "1A", "Old"),
            NoticeFiler(kind.party_unit, "999992", None, None, None, uuid4()),
        ),
        {},
    )
    with Session(engine) as db:
        snapshot = schema.CampaignFinanceFilingSnapshot(
            fetch_started_at=now,
            fetch_completed_at=now,
            status=schema.CampaignFinanceSnapshotStatus.loaded,
            filer_count=2,
        )
        db.add(snapshot)
        db.flush()
        pointer = db.get(schema.CampaignFinanceFilingCurrentSnapshot, True)
        if pointer is None:
            pointer = schema.CampaignFinanceFilingCurrentSnapshot(id=True)
            db.add(pointer)
        pointer.snapshot_id = snapshot.id
        party = schema.CampaignFinanceFiler(
            snapshot_id=snapshot.id,
            registration_number="999992",
            name="Now listed",
            kind=kind.party_unit,
        )
        candidate = schema.CampaignFinanceFiler(
            snapshot_id=snapshot.id,
            registration_number="999991",
            name="New",
            kind=kind.candidate_committee,
        )
        db.add_all([party, candidate])
        db.flush()
        # Name, order and retention changed, but these requests did not.
        assert original.statement_catalogues_current(db)
        assert not original.still_current(db)
        assert not original.still_current(db, require_payments=True)
        snapshot.filer_count = 3
        assert not original.statement_catalogues_current(db)
        snapshot.filer_count = 2
        party.kind = kind.candidate_committee
        assert not original.statement_catalogues_current(db)
        party.kind = kind.party_unit
        candidate.registration_number = "999993"
        assert not original.statement_catalogues_current(db)
        candidate.registration_number = "999991"
        candidate.retained_from_snapshot_id = snapshot.id
        snapshot.filer_count = 1
        assert original.statement_catalogues_current(db)
        db.delete(candidate)
        assert not original.statement_catalogues_current(db)
        pointer.snapshot_id = None
        assert not original.statement_catalogues_current(db)


def test_ballot_write_waits_for_statement_and_rechecks_before_saving(
    engine, monkeypatch
):
    from alethical.pipeline import notice_collection_lock as lock

    events = []
    with Session(engine) as ballot, Session(engine) as other:
        with hold_notice_writer(other):

            def release(seconds):
                assert not ballot.in_transaction()
                events.append("wait")
                other.execute(
                    delete(schema.CampaignFinanceRefreshState).where(
                        schema.CampaignFinanceRefreshState.key == KEY
                    )
                )
                other.commit()

            monkeypatch.setattr(lock, "sleep", release)
            with pytest.raises(ValueError, match="published ballot references changed"):
                notices.record_window_exclusions(
                    ballot,
                    election_year=2026,
                    filers=[],
                    sub_types={},
                    primary=[],
                    general=[],
                    dry_run=False,
                    completion_check=lambda: events.append("recheck") or False,
                )
            assert events == ["wait", "recheck"]
