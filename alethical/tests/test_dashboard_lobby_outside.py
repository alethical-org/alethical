"""Dashboard totals, their source rows and their evidence boundaries."""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from alethical.api.services import dashboard_lobby_outside as dashboard
from alethical.db import models as m
from alethical.tests.test_outside_spending import (
    CANDIDATE,
    FUND,
    Published,
    _filer,
    _independent,
    _register,
    _release,
    db as finance_db,
)
from scripts.dashboard_lobby_outside_registrations import extract


db = finance_db
LOBBYIST = "lobbyist-donors"
OUTSIDE = "outside-spending"


def test_direction_totals_keep_zero_unknown_original_rows_and_filter_selection(db):
    register = _register(db)
    _filer(db, register, CANDIDATE, name="State campaign", office="House")
    published = Published(db, published_rows=6)
    for amount, direction in [("5", "For"), ("-5", "For"), ("7", "Against"), ("3", "")]:
        _independent(
            db, published.independent, year=2026, amount=amount, direction=direction
        )
    _independent(
        db,
        published.independent,
        year=2026,
        spender="Other",
        spender_reg="100",
        amount="1",
    )
    _independent(db, published.independent, year=2026, about="unknown", amount="600")
    db.commit()
    release = _release(db)

    page = dashboard.read_ranking(db, release, OUTSIDE, limit=1)
    group = page["groups"][0]
    assert group["total"] == page["total"] == 2
    row = group["rows"][0]
    assert row["key"] == f"reg:{FUND}"
    assert row["counts"] == {"support": 2, "oppose": 1, "unreported": 1}
    assert {k: Decimal(v) for k, v in row["amounts"].items()} == {
        "support": 0,
        "oppose": 7,
        "unreported": 3,
    }
    following = dashboard.read_ranking(db, release, OUTSIDE, limit=1, offset=1)[
        "groups"
    ][0]["rows"][0]
    assert following["counts"]["oppose"] == 0
    kwargs = dict(group=group["key"], key=row["key"])
    all_rows = dashboard.read_ranking(db, release, OUTSIDE, measure="total", **kwargs)
    assert all_rows["total"] == 4
    against = dashboard.read_ranking(db, release, OUTSIDE, measure="oppose", **kwargs)[
        "records"
    ][0]
    unknown = dashboard.read_ranking(
        db, release, OUTSIDE, measure="unreported", **kwargs
    )["records"][0]
    assert against["fields"]["direction"] == "Oppose"
    assert unknown["fields"]["direction"] == "Direction not reported"
    assert unknown["citations"][0]["source_url"].endswith(
        "independent_expenditures.csv"
    )
    chosen = dashboard.read_ranking(
        db,
        release,
        OUTSIDE,
        measure="unreported",
        ids={unknown["id"], against["id"]},
        **kwargs,
    )
    assert chosen["records"] == [unknown]
    with pytest.raises(HTTPException) as err:
        dashboard.read_ranking(
            db, release, OUTSIDE, group="outside-incomplete", key=row["key"]
        )
    assert err.value.status_code == 404
    published.independent.row_count += 1
    db.commit()
    with pytest.raises(HTTPException) as err:
        dashboard.read_ranking(db, _release(db), OUTSIDE)
    assert err.value.status_code == 503


def test_spender_omitted_from_download_uses_only_its_exact_board_registration(db):
    register = _register(db)
    _filer(db, register, CANDIDATE, name="State campaign", office="House")
    _filer(
        db,
        register,
        "30809",
        name="Filed name",
        kind=m.CampaignFinanceFilerKind.political_committee_or_fund,
    )
    published = Published(db, published_rows=2)
    for reg in ("30809", "40000"):
        _independent(db, published.independent, year=2026, spender="", spender_reg=reg)
    db.commit()
    release = _release(db)
    rows = dashboard.read_ranking(db, release, OUTSIDE)["groups"][0]["rows"]
    assert {r["key"]: r["label"] for r in rows} == {
        "reg:30809": "Filed name",
        "reg:40000": "Spender registration 40000",
    }
    detail = dashboard.read_ranking(
        db, release, OUTSIDE, group="outside", key="reg:30809", measure="total"
    )
    assert (
        detail["title"] == "Filed name"
        and detail["records"][0]["fields"]["payer"] == "Filed name"
    )


def test_missing_amount_withholds_spender_and_directs_to_rows(db):
    register = _register(db)
    _filer(db, register, CANDIDATE, name="State campaign", office="House")
    published = Published(db, published_rows=2)
    _independent(db, published.independent, year=2026, amount="20")
    _independent(db, published.independent, year=2026, amount=None)
    db.commit()
    release = _release(db)
    ranked, withheld = dashboard.read_ranking(db, release, OUTSIDE)["groups"]
    assert ranked["total"] == 0
    assert withheld["rows"][0]["amounts"]["support"] is None
    detail = dashboard.read_ranking(
        db,
        release,
        OUTSIDE,
        group=withheld["key"],
        key=f"reg:{FUND}",
        measure="support",
    )
    assert detail["total"] == 2 and detail["records"][1]["fields"]["amount"] is None


def test_registration_evidence_proves_only_covered_dates_and_identifiers():
    evidence = {
        "checked_at": "2026-08-15",
        "registrations": {
            "10": [
                {"start": "2026-06-01", "end": "2026-06-15"},
                {"start": "2026-07-01", "end": None},
            ]
        },
    }
    for when in ["2026-06-01", "2026-06-15", "2026-07-01", "2026-08-15"]:
        assert dashboard.interval_for_gift(evidence, "10", date.fromisoformat(when))
    for when in ["2026-05-31", "2026-06-16", "2026-08-16"]:
        assert (
            dashboard.interval_for_gift(evidence, "10", date.fromisoformat(when))
            is None
        )
    assert dashboard.interval_for_gift(evidence, "11", date(2026, 7, 1)) is None
    with pytest.raises(ValueError, match="differs from requested"):
        extract([{"LobbyistRegisteredEntityID": "11"}], "10", date(2026, 7, 1))


def test_one_unverified_gift_withholds_whole_donor_with_a_specific_reason(
    db, monkeypatch
):
    register = _register(db)
    _filer(db, register, CANDIDATE, name="State campaign", office="House")
    published = Published(db)
    gift = m.CampaignFinanceContributionRow
    for no, ident, name, when, amount in [
        (1, "10", "A, Ada", date(2026, 5, 1), "50.32"),
        (2, "10", "A, Ada", date(2026, 5, 3), "20.21"),
        (3, "11", "B, Bea", date(2026, 5, 2), "75"),
        (4, "11", "B, Bea", date(2026, 7, 12), "100"),
        (5, "12", "Different person", date(2026, 5, 1), "150"),
    ]:
        db.add(
            gift(
                snapshot_id=published.contributions.id,
                row_number=no,
                recipient_reg_num=CANDIDATE,
                recipient="State campaign",
                recipient_type="PCC",
                contrib_reg_num=ident,
                contributor=name,
                receipt_type="Contribution",
                contrib_type="Lobbyist",
                amount=Decimal(amount),
                receipt_date=when,
                year=2026,
            )
        )
    published.contributions.row_count = 5
    db.add(
        m.CampaignFinanceStatedSplit(
            snapshot_id=published.contributions.id,
            filings_snapshot_id=register.id,
            registration_number=CANDIDATE,
            filing_year=2026,
            cut_off_date=date(2026, 6, 30),
            status=m.CampaignFinanceStatedSplitStatus.agrees,
            self_test="passed",
            amendment_index=1,
            reason="test filing",
            checked_at=datetime.now(UTC),
            stated_itemized=Decimal("295.53"),
            ours_itemized=Decimal("295.53"),
        )
    )
    db.commit()
    evidence = {
        "viewer": "https://cfb.mn.gov/lobbyists/",
        "checked_at": "2026-08-15",
        "registrations": {
            ident: [
                {
                    "start": "2026-04-30",
                    "end": None,
                    "organization": "Example",
                    "organization_id": "100",
                    "name": name,
                }
            ]
            for ident, name in [("10", "A, Ada"), ("11", "B, Bea"), ("12", "C, Cyd")]
        },
    }
    monkeypatch.setattr(
        dashboard, "registration_evidence", lambda: (evidence, "fixture")
    )
    release = _release(db)
    ranked, withheld = dashboard.read_ranking(db, release, LOBBYIST)["groups"]
    assert ranked["total"] == 1 and withheld["total"] == 2
    qualifying = ranked["rows"][0]
    total = Decimal(qualifying["amounts"]["total"])
    assert total == Decimal("70.53") and qualifying["count"] == 2
    amounts = {r["key"]: r for r in withheld["rows"]}
    assert amounts["reg:11"]["amounts"]["total"] is None
    assert "name differs" in amounts["reg:12"]["note"]
    rows = dashboard.read_ranking(
        db, release, LOBBYIST, group="lobbyists", key="reg:10", measure="total"
    )["records"]
    assert sum(Decimal(r["fields"]["amount"]) for r in rows) == total
    assert all(len(r["citations"]) == 2 for r in rows)
    assert rows[0]["fields"]["filing_cutoff"] == "2026-06-30"
    assert (
        dashboard.read_ranking(
            db, release, LOBBYIST, group="lobbyists", key="reg:10", ids={rows[1]["id"]}
        )["records"]
        == rows[1:]
    )
    db.scalar(select(m.CampaignFinanceStatedSplit)).amendment_index = None
    db.commit()
    assert dashboard.read_ranking(db, release, LOBBYIST)["groups"][0]["total"] == 0


def test_printed_regular_period_is_distinct_from_later_download_dates(db):
    """A late payment can be in the download while outside the regular report."""
    register = _register(db)
    _filer(db, register, CANDIDATE, name="State campaign", office="House")
    published = Published(db, published_rows=2)
    db.add_all(
        [
            m.CampaignFinanceFilingReport(
                snapshot_id=register.id,
                row_number=idx,
                registration_number=FUND,
                filing_year=2026,
                report_type="PP",
                cut_off_date=end,
                special_election=False,
                effective_amendment_index=1,
            )
            for idx, end in enumerate((date(2026, 7, 20), date(2026, 12, 31)), start=1)
        ]
    )
    _independent(db, published.independent, year=2026, on=date(2026, 7, 1))
    _independent(db, published.independent, year=2026, on=date(2026, 8, 3))
    db.commit()
    release = replace(_release(db), filing_snapshot_id=register.id)
    group = dashboard.read_ranking(db, release, OUTSIDE)["groups"][0]
    assert group["from_date"] == "2026-01-01"
    assert group["to_date"] == "2026-07-20"
    assert "Board download payment dates Jul 1 to Aug 3, 2026" in group["note"]
    details = dashboard.read_ranking(
        db, release, OUTSIDE, group="outside", key=f"reg:{FUND}", measure="support"
    )
    assert details["records"][1]["fields"]["filing_cutoff"] == "2026-07-20"
    assert "after the regular filing cutoff" in details["note"]


def test_donor_detail_follows_reviewed_identity_and_preserves_unidentified_rows(
    db, monkeypatch
):
    register = _register(db)
    _filer(db, register, CANDIDATE, name="State campaign", office="House")
    published = Published(db)
    source = published.contributions
    # The donor proof reassigns an Individual row filed without a reliable
    # contributor number to the checked registration. A different Lobbyist row
    # lacks any number and must remain reachable without picking a name.
    for n, kind, donor in [(1, "Individual", "20"), (2, "Lobbyist", None)]:
        db.add(
            m.CampaignFinanceContributionRow(
                snapshot_id=source.id,
                row_number=n,
                recipient_reg_num=CANDIDATE,
                recipient="State campaign",
                recipient_type="PCC",
                contributor="Donor",
                contrib_reg_num=donor,
                contrib_type=kind,
                receipt_type="Contribution",
                amount=Decimal("10"),
                receipt_date=date(2026, 5, 1),
                year=2026,
            )
        )
    source.row_count = 2
    db.commit()
    monkeypatch.setattr(
        dashboard,
        "active_evidence",
        lambda *args: {
            "recipients": [
                {
                    "year": 2026,
                    "registration_number": CANDIDATE,
                    "donors": {"10": {"status": "agrees", "row_numbers": [1]}},
                }
            ]
        },
    )
    release = _release(db)
    group = "lobbyists-unverified"
    expected = dashboard.read_ranking(db, release, LOBBYIST)["groups"][1]
    assert {row["key"] for row in expected["rows"]} == {"reg:10", "row:2"}
    corrected = dashboard.read_ranking(db, release, LOBBYIST, group=group, key="reg:10")
    assert [r["fields"]["payer_registration"] for r in corrected["records"]] == ["10"]
    unidentified = dashboard.read_ranking(
        db, release, LOBBYIST, group=group, key="row:2"
    )
    assert (
        unidentified["total"] == 1
        and unidentified["records"][0]["fields"]["payer_registration"] is None
    )
    for wrong_key in ("reg:20", "row:1"):
        with pytest.raises(HTTPException) as err:
            dashboard.read_ranking(db, release, LOBBYIST, group=group, key=wrong_key)
        assert err.value.status_code == 404


def test_manifest_does_not_allow_reading_an_already_pruned_source(db):
    _register(db)
    Published(db, published_rows=1)
    release = _release(db)
    source = replace(release.independent_expenditures, checks=[])
    manifest_release = replace(release, independent_expenditures=source)
    with pytest.raises(HTTPException) as err:
        dashboard.read_ranking(db, manifest_release, OUTSIDE)
    assert err.value.status_code == 503
