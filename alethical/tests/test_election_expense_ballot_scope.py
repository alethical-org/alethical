"""An older federal/local ballot cannot take the independently checked Board report offline."""

# ruff: noqa: F401,F811
import csv
import io

import pytest
from fastapi import HTTPException

from alethical.api.services import election_expense_analytics as expenses
from alethical.db import models as m
from alethical.tests.finance_fixtures import finance_db
from alethical.tests.test_election_comparison_reads import KEY
from alethical.tests.test_election_expense_analytics import retained_read_store
from alethical.tests.test_election_external_finance import external
from alethical.tests.test_election_external_finance_reads import checked
from alethical.tests.test_election_finance_reads import comparison
from alethical.tests.test_election_outside_spending import spending


@pytest.fixture
def db(finance_db):
    return finance_db


@pytest.fixture
def ballots(db, comparison, external, monkeypatch):
    # One transaction contains two independent, source-backed copies of the same election.
    store, _, _ = retained_read_store(db, comparison)
    monkeypatch.setattr(expenses, "raw_file_store_from_env", lambda: store)
    board = expenses.report(db, election_key=KEY)
    checked(db, external)
    external.snapshot.first_published_at = external.snapshot.fetched_at
    db.flush()
    store.objects.update(external.store.objects)
    return board, external


def test_board_expenses_stay_available_with_other_ballot(db, ballots, monkeypatch):
    board, external = ballots
    monkeypatch.setattr(
        expenses.external,
        "bulk_finance",
        lambda *a, **kw: pytest.fail("read another ballot's originals"),
    )
    args = {"election_key": KEY}
    report = expenses.report(db, **args)
    assert report["external_status"] == "snapshot_mismatch"
    assert report["snapshot_id"] == board["snapshot_id"] != external.snapshot.id
    assert report["version"] != board["version"]
    assert (
        report["external_generation_id"] is None and report["external_version"] is None
    )
    assert report["authority_reports"] == report["authority_summary"] == []
    for key in ("summary", "account_reports", "report_options", "candidates"):
        assert report[key] == board[key]
    assert report["summary"]["source_report_totals"]["amounts"]["total"] == "7.00"
    pins = {"snapshot_id": report["snapshot_id"], "version": report["version"]}
    for reader in (expenses.report, expenses.payees, expenses.payments):
        assert reader(db, **args, **pins)["external_status"] == "snapshot_mismatch"
    selected = expenses.report(db, **args, selected_only=True, report_keys=["1" * 64])
    assert [r["report_key"] for r in selected["account_reports"]] == ["1" * 64]
    body, _ = expenses.export(db, **args, **pins, format="csv")
    rows = list(csv.DictReader(io.StringIO(body)))
    metadata = {
        r["Metadata field"]: r["Metadata value"]
        for r in rows
        if r["Row type"] == "Metadata"
    }
    assert metadata["External status"] == "snapshot_mismatch"
    assert "different" in metadata["Federal and local report coverage"]
    assert [
        r["Report total USD"] for r in rows if r["Row type"] == "Account report"
    ] == ["7.00"]
    assert not any(r["Row type"].startswith("External") for r in rows)
    # Both a missing filing and an excluded payee must refuse the request, even in a mixed selection.
    external_key = external.g["reports"][0]["report_key"]
    excluded = expenses._external_identity(external.g["payments"][0])[0]
    assert excluded
    for bad in (
        {"report_keys": ["1" * 64, external_key]},
        {"excluded_payee_ids": [excluded]},
    ):
        with pytest.raises(HTTPException) as failure:
            expenses.report(db, **args, **bad)
        assert failure.value.status_code == 422
        assert "Federal and local filings" in failure.value.detail["detail"]
        with pytest.raises(HTTPException) as stale:
            expenses.export(db, **args, **pins, **bad, format="csv")
        assert stale.value.status_code == 409
    with pytest.raises(HTTPException) as unavailable:
        expenses.payments(db, **args, **pins, authority="fec")
    assert unavailable.value.status_code == 422
    assert "different version" in unavailable.value.detail["detail"]
    with pytest.raises(HTTPException) as stale:
        expenses.payees(db, **args, version=board["version"])
    assert stale.value.status_code == 409


def test_expense_pin_and_export_refuse_after_ballots_align(db, ballots):
    board, external = ballots
    report = expenses.report(db, election_key=KEY)
    current = db.get(m.ElectionComparisonCurrent, KEY)
    current.snapshot_id = external.snapshot.id
    db.flush()
    fresh = expenses.report(db, election_key=KEY)
    assert fresh["external_status"] == "published"
    assert fresh["external_generation_id"] == external.g["id"]
    for kwargs in (
        {"snapshot_id": board["snapshot_id"]},
        {"version": report["version"]},
    ):
        with pytest.raises(HTTPException) as stale:
            expenses.export(db, election_key=KEY, format="csv", **kwargs)
        assert stale.value.status_code == 409


def test_external_pointer_change_during_board_only_read_refuses(
    db, ballots, monkeypatch
):
    original = expenses._join_external
    read_status = []

    def change(*args, **kwargs):
        data = original(*args, **kwargs)
        read_status.append(data["snapshot_id"])
        db.delete(db.get(m.ElectionExternalFinanceCurrent, KEY))
        db.flush()
        return data

    monkeypatch.setattr(expenses, "_join_external", change)
    with pytest.raises(HTTPException) as stale:
        expenses.report(db, election_key=KEY)
    assert stale.value.status_code == 409
    assert read_status == [ballots[0]["snapshot_id"]]
