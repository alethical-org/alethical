"""User paths for office discovery and for reading then freezing a chart's evidence."""

from datetime import UTC, date, datetime
from decimal import Decimal

from fastapi import HTTPException
import pytest

from alethical.api.services import finance_people, finance_profile_geography as geo
from alethical.api.services.finance_candidate_offices import classify
from alethical.db.models import CandidateRecord
from alethical.tests import test_committee_donor_states as donor_fixtures

db = donor_fixtures.db
reference = donor_fixtures.reference


def test_chart_preserves_rows_precision_unknowns_and_zero(db, reference, monkeypatch):
    monkeypatch.setattr(geo, "load_zip_state_reference", lambda: reference)
    donor_fixtures._seed_rows(
        db,
        [
            {"amount": Decimal("4.25")},
            {"amount": Decimal("6.30"), "contrib_zip": "44444"},
            {"amount": Decimal("200.00"), "in_kind": "Yes"},
            {"amount": Decimal("52.00"), "receipt_type": "Loan Payable"},
        ],
    )
    chart = geo.read(db, "17868", 2025, "minnesota", 0, 25, None)
    assert chart["total"] == 1
    assert chart["rows"][0]["row_number"] == 900001
    assert "contrib_zip" not in chart["rows"][0]
    assert chart["groups"] == [
        {"key": "minnesota", "label": "Minnesota", "amount": "4.2500", "count": 1},
        {
            "key": "other_states",
            "label": "Outside Minnesota",
            "amount": "0",
            "count": 0,
        },
        {"key": "unknown", "label": "Unknown location", "amount": "6.3000", "count": 1},
    ]
    scope = {"kind": "donor_geography", "registration": "17868", "year": 2025}
    finding = geo.resolve_findings(
        db, scope, chart["source_version"], [chart["finding_id"]]
    )["findings"][0]
    assert finding["export_rows"]["chart"] == chart["csv"]
    assert chart["csv"][0]["denominator"] == "10.5500"
    assert (
        geo.read(db, "17868", 2025, "other_states", 0, 10, chart["source_version"])[
            "total"
        ]
        == 0
    )
    with pytest.raises(HTTPException) as stale:
        geo.read(db, "17868", 2025, "minnesota", 0, 25, "old")
    assert stale.value.status_code == 409
    with pytest.raises(HTTPException) as missing:
        geo.read(db, "17868", 2012, None, 0, 25, None)
    assert missing.value.status_code == 404


def test_local_office_browsing_and_text_find_identical_source_records(db):
    for i, office, place in [
        (1, "Council Member (Breezy Point)", "Breezy Point"),
        (2, "Mayor (Breezy Point)", "Breezy Point"),
        (3, "Council Member (Oak Vale)", "Oak Vale"),
    ]:
        db.add(
            CandidateRecord(
                id=f"office-example-{i}",
                election_id="example",
                election_date=date(2026, 11, 3),
                source_sha256="e" * 64,
                checked_at=datetime.now(UTC),
                public_payload={
                    "candidate": {"id": f"office-example-{i}", "name": f"Example {i}"},
                    "office": office,
                    "votingArea": place,
                    "source": {"retained": True},
                },
            )
        )
    db.flush()
    typed = finance_people.directory(
        db, type="candidates", query="Breezy Point council"
    )
    browsed = finance_people.directory(
        db,
        type="candidates",
        office_level="Local",
        office_group="City or township",
        office_choice="City council",
        place="Breezy Point",
    )
    assert [row["id"] for row in typed["rows"]] == [
        row["id"] for row in browsed["rows"]
    ]
    assert "office-example-1" in {row["id"] for row in typed["rows"]}
    assert all(
        row["office"] == "Council Member (Breezy Point)" for row in typed["rows"]
    )
    assert "Oak Vale" in browsed["places"]
    assert classify("At Large Member") == ("Other filed offices", "", "At Large Member")
    db.rollback()


def test_opening_chart_gets_row_counts_from_the_eligibility_read(
    db,
    reference,
    monkeypatch,
):
    from sqlalchemy import event

    monkeypatch.setattr(geo, "load_zip_state_reference", lambda: reference)
    donor_fixtures._seed_rows(
        db,
        [
            {"amount": Decimal("25.13")},
            {"amount": Decimal("0.00"), "contrib_zip": "22222"},
        ],
    )
    statements = []
    connection = db.connection()

    def capture(conn, cursor, statement, parameters, context, many):
        statements.append(statement.lower())

    event.listen(connection, "before_cursor_execute", capture)
    try:
        chart = geo.read(db, "17868", 2025, None, 0, 25, None)
    finally:
        event.remove(connection, "before_cursor_execute", capture)
    assert [g["count"] for g in chart["groups"]] == [1, 1, 0]
    assert [row["denominator"] for row in chart["csv"]] == ["25.1300"] * 3
    profile_scans = [s for s in statements if "from cf_contribution_row" in s]
    assert len(profile_scans) == 1, (
        f"{len(profile_scans)} contribution data scans across {len(statements)} statements"
    )


def test_chart_with_only_unknown_addresses_or_zero_denom(db, reference, monkeypatch):
    monkeypatch.setattr(geo, "load_zip_state_reference", lambda: reference)
    donor_fixtures._seed_rows(db, [{"amount": Decimal("10.00"), "contrib_zip": ""}])
    chart = geo.read(db, "17868", 2025, None, 0, 25, None)
    assert chart["all_rows"] == 1
    assert chart["outside_state_share"] is None
    assert chart["csv"][2]["share_of_in_scope_dollars"] == "1"
    assert all(r["outside_state_share"] is None for r in chart["csv"])
    # Keep the source row as a genuine recorded zero, distinct from an absent row.
    from sqlalchemy import text

    db.execute(
        text(
            "UPDATE cf_contribution_row SET amount=0 WHERE recipient_reg_num='17868' AND year=2025"
        )
    )
    chart = geo.read(db, "17868", 2025, None, 0, 25, None)
    assert chart["all_rows"] == 1 and Decimal(chart["denominator"]) == 0
    assert all(r["share_of_in_scope_dollars"] is None for r in chart["csv"])
