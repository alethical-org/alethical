"""Signed subtotals stay visible without entering either site's verified ranking."""

from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest

from alethical.api.services import lobbying, lobbying_donations as giving
from alethical.api.services import lobbying_research as research
from alethical.api.services import lobbyist_donation_evidence
from alethical.db import models as m
from alethical.tests.test_lobbying_research import roster as research_roster


@pytest.fixture
def roster(monkeypatch):
    yield from research_roster.__wrapped__(monkeypatch)


@pytest.fixture
def giving_source(roster, monkeypatch):
    class BoolAnd:
        def __init__(self):
            self.ok = True

        def step(self, value):
            self.ok = self.ok and bool(value)

        def finalize(self):
            return self.ok

    sql = roster.connection().connection.driver_connection
    sql.create_aggregate("bool_and", 1, BoolAnd)
    sql.create_function(
        "make_date", 3, lambda y, m, d: date(y, m, d).isoformat() if y else None
    )
    source = SimpleNamespace(
        snapshot_id=uuid4(), row_count=0, source_url="test", dataset="receipts"
    )
    release = SimpleNamespace(
        contributions=source, id=uuid4(), copied_at=lambda dataset: None
    )
    for service in (lobbying, giving):
        monkeypatch.setattr(service, "current_release", lambda db: release)
    for service in (lobbyist_donation_evidence, giving):
        monkeypatch.setattr(service, "active_evidence", lambda *args: None)
    filings = uuid4()
    roster.add(m.CampaignFinanceFilingCurrentSnapshot(snapshot_id=filings))
    roster.add(
        m.CampaignFinanceStatedSplit(
            snapshot_id=source.snapshot_id,
            registration_number="20",
            filing_year=2024,
            filings_snapshot_id=filings,
            status=m.CampaignFinanceStatedSplitStatus.agrees,
            self_test="passed",
            cut_off_date=date(2024, 12, 31),
            reason="Synthetic comparison",
            checked_at=datetime.now(UTC),
            stated_itemized=500,
            ours_itemized=500,
        )
    )

    def add(donor, year, recipient, amount, **kw):
        source.row_count += 1
        roster.add(
            m.CampaignFinanceContributionRow(
                snapshot_id=source.snapshot_id,
                row_number=source.row_count,
                year=year,
                receipt_type="Contribution",
                recipient_reg_num=recipient,
                recipient="Committee " + str(recipient),
                recipient_type="Political Fund",
                contrib_reg_num=donor,
                contrib_type="Lobbyist",
                amount=amount,
                receipt_date=kw.get("day", date(year, 2, 1)),
                **({"in_kind": "Yes"} if kw.get("in_kind") else {}),
            )
        )

    return source, add


def test_rank_only_verified_but_show_documented_rows_and_years(roster, giving_source):
    source, add = giving_source
    add("5013", 2024, "20", 500)
    add("444", 2024, "33", 50000)
    add("444", 2024, "33", 50000, in_kind=True)
    add("444", 2024, "33", -5)
    add("444", 2024, "33", None)
    add("444", 2023, "33", 5)
    add("444", 2023, "34", 10)
    add("444", 2023, "34", 99, day=date(2024, 1, 2))
    add("444", 2023, None, 999)
    order = dict(view="lobbyists", sort="contributions", limit=1)
    page = research.directory(roster, **order)
    assert page["finance"]["eligible_count"] == 1
    assert page["finance"]["partial_count"] == 1
    narrowed = research.directory(roster, **order, q="Abel")["finance"]
    assert narrowed["eligible_count"] == 0 and narrowed["partial_count"] == 1
    first = page["rows"][0]
    second = research.directory(roster, offset=1, **order)["rows"][0]
    assert first["id"] == "5013" and Decimal(first["contributions"]) == 500
    assert first["partial_contributions"] is None
    assert second["id"] == "444" and second["contributions"] is None
    assert Decimal(second["partial_contributions"]) == 100010
    assert second["recipient_count"] is None
    recorded = dict(order, sort="documented")
    assert research.directory(roster, **recorded)["rows"][0] == second
    assert research.directory(roster, **recorded, offset=1)["rows"][0] == first
    assert research.directory(roster, **recorded, year=2023)["rows"][0]["id"] == "444"
    assert research.directory(roster, view="lobbyists")["rows"][0]["id"] == "444"
    detail = research.person_profile(roster, "444", 2024)["contributions"]
    assert detail["contributions"] is None
    assert Decimal(detail["partial_contributions"]) == 99995
    assert detail["recipient_count"] == 1
    assert (
        detail["all_years"]["partial_contributions"] == second["partial_contributions"]
    )
    assert [y["year"] for y in detail["annual_summaries"]] == [2024, 2023]
    (recipient,) = detail["recipients"]
    assert recipient["amount"] is None and Decimal(recipient["partial_amount"]) == 99995
    assert recipient["recipient_type"] == "Political Fund"
    assert len(recipient["payments"]) == 4
    assert all(p["year"] == 2024 for p in recipient["payments"])

    cross = research.person_profile(roster, "444", 2023)["contributions"]["recipients"]
    assert [r["registration_number"] for r in cross] == ["34", "33"]
    excluded = [
        p["amount"] for r in cross for p in r["payments"] if p.get("excluded_date")
    ]
    assert list(map(Decimal, excluded)) == [99]
    # A profile query cannot return another lobbyist's evidence or amounts.
    pair = lobbying.published_pair(roster)
    gifts = giving.annual_donations(
        roster, pair.lobbyist_snapshot_id, include_current=True, registration="5013"
    )
    assert set(gifts.amounts) == {("5013", 2024)}
    assert set(gifts.documented_by_recipient) == {("5013", 2024, "20")}
    source.row_count += 1
    unavailable = research.person_profile(roster, "444")["contributions"]
    assert unavailable["contribution_status"] == "unavailable"
    assert unavailable["partial_contributions"] is None
    assert unavailable["all_years"]["partial_contributions"] is None


def test_donor_proof_cannot_drop_signed_or_duplicate_rows(
    roster, giving_source, monkeypatch
):
    _, add = giving_source
    add("444", 2024, "33", 200)
    add("444", 2024, "33", 100)
    add("444", 2024, "33", -100)
    proof = dict(status="agrees", row_numbers=[1])
    evidence = dict(
        id="proof",
        checked_at=datetime.now(UTC),
        recipients=[dict(registration_number="33", year=2024, donors={"444": proof})],
    )
    for service in (lobbyist_donation_evidence, giving):
        monkeypatch.setattr(service, "active_evidence", lambda *args: evidence)

    def scope():
        return research.person_profile(roster, "444")["contributions"]

    # Same sum, missing two payments. It remains a subtotal.
    partial = scope()
    assert partial["contributions"] is None
    assert Decimal(partial["partial_contributions"]) == 200
    proof["row_numbers"] = [1, 2, 3]
    assert Decimal(scope()["contributions"]) == 200
    evidence["withheld_recipients"] = [dict(year=2024, registration_number="33")]
    # A new donor-specific proof can supersede a withdrawn committee comparison.
    assert Decimal(scope()["contributions"]) == 200
    proof["status"] = "disagrees"
    assert scope()["contributions"] is None


def test_missing_is_not_zero_and_stale_itemization_cannot_supply_a_header():
    assert (
        giving.summary({(2024, "33"): None}, "reported")["partial_contributions"]
        is None
    )
    assert (
        giving.summary({(2024, "33"): Decimal(0)}, "reported")["contributions"] == "0"
    )
    gifts = giving.DonationYears(
        {"state": "reported", "release_id": "current"},
        {},
        {("444", 2024, "33"): None},
        {("444", 2024, "33"): Decimal(25)},
    )
    stale = dict(state="reported", release_id="old", years=[])
    results = giving.donor_profile_summary(gifts, "444", stale)
    assert results["all_years"]["contribution_status"] == "unavailable"
    assert results["all_years"]["partial_contributions"] is None
    assert not results["annual_summaries"]


def test_open_year_proof_needs_a_real_date_within_the_filing_year(
    roster, giving_source, monkeypatch
):
    monkeypatch.setattr(giving, "local_date", lambda: date(2026, 3, 5))
    _, add = giving_source
    add("444", 2026, "33", 50, day=date(2026, 3, 6))
    proof = dict(status="agrees", row_numbers=[1])
    evidence = dict(
        id="proof",
        checked_at=datetime.now(UTC),
        recipients=[dict(registration_number="33", year=2026, donors={"444": proof})],
    )
    monkeypatch.setattr(giving, "active_evidence", lambda *args: evidence)
    payment = roster.query(m.CampaignFinanceContributionRow).one()
    for day in [date(2026, 3, 6), None, date(2025, 12, 31)]:
        payment.receipt_date = day
        row = research.directory(roster, view="lobbyists", q="444")["rows"][0]
        assert row["contributions"] is None
        if day:
            assert row["partial_contributions"] is None
    payment.receipt_date = date(2026, 3, 5)
    assert (
        Decimal(
            research.person_profile(roster, "444")["contributions"]["contributions"]
        )
        == 50
    )


def test_proof_cannot_assign_an_individual_to_two_donors_or_the_wrong_recipient(
    roster, giving_source, monkeypatch
):
    _, add = giving_source
    add(None, 2024, "33", 250)
    proof = dict(status="agrees", row_numbers=[1])
    recipient = dict(
        registration_number="33", year=2024, donors={"444": proof, "5013": proof}
    )
    evidence = dict(id="proof", checked_at=datetime.now(UTC), recipients=[recipient])
    monkeypatch.setattr(giving, "active_evidence", lambda *args: evidence)
    for number in ["444", "5013"]:
        profile = research.person_profile(roster, number)["contributions"]
        assert profile["recipients"] == [] and profile["contributions"] is None
    recipient["donors"].pop("5013")
    recipient["registration_number"] = "99"
    assert research.person_profile(roster, "444")["contributions"]["recipients"] == []
    recipient["registration_number"] = "33"
    valid = research.person_profile(roster, "444")["contributions"]
    assert Decimal(valid["contributions"]) == 250
    assert valid["recipients"][0]["payments"][0]["identity_basis"] == "official_report"


def test_registration_metadata_is_only_current_candidate_office(roster, giving_source):
    _, add = giving_source
    snapshot = roster.query(m.CampaignFinanceFilingCurrentSnapshot).one().snapshot_id
    for number, kind, retained in [
        ("20", m.CampaignFinanceFilerKind.candidate_committee, None),
        ("21", m.CampaignFinanceFilerKind.candidate_committee, uuid4()),
        ("22", m.CampaignFinanceFilerKind.party_unit, None),
    ]:
        add("444", 2024, number, 500)
        roster.add(
            m.CampaignFinanceFiler(
                snapshot_id=snapshot,
                registration_number=number,
                office="House",
                district="25B",
                name="Test filer",
                kind=kind,
                retained_from_snapshot_id=retained,
            )
        )
    for payment in roster.query(m.CampaignFinanceContributionRow):
        payment.contrib_employer_name = "Private"
    pair = lobbying.published_pair(roster)
    public = lobbying.lobbyist_filing_profile(roster, pair, "444")["contributions"]
    private = research.person_profile(roster, "444")["contributions"]
    for recipients in [public["years"][0]["committees"], private["recipients"]]:
        assert len(recipients) == 3
        for item in recipients:
            assert not item["payments"][0].get("employer")
            if item["registration_number"] == "20":
                assert (item["registered_office"], item["registered_district"]) == (
                    "House",
                    "25B",
                )
            else:
                assert not item.get("registered_office") and not item.get(
                    "registered_district"
                )


def test_proof_and_source_count_are_reused_only_in_one_pinned_read(
    roster, giving_source, monkeypatch
):
    from alethical.pipeline.campaign_finance_filings import mark_pinned_read

    source, add = giving_source
    add("444", 2024, "20", 500)
    roster.flush()
    calls = []
    monkeypatch.setattr(giving, "active_evidence", lambda *args: calls.append("proof"))
    scalar = roster.scalar

    def tracked(statement, *args, **kwargs):
        if "count(*)" in str(statement) and "cf_contribution_row" in str(statement):
            calls.append("count")
        return scalar(statement, *args, **kwargs)

    monkeypatch.setattr(roster, "scalar", tracked)
    mark_pinned_read(roster)
    profile = research.person_profile(roster, "444")["contributions"]
    assert Decimal(profile["contributions"]) == 500
    assert calls.count("count") == calls.count("proof") == 1
    roster.commit()
    roster.query(m.CampaignFinanceContributionRow).delete()
    assert giving.rows_are_held(roster, source) is False
    giving.read_evidence(roster, source)
    assert calls.count("count") == calls.count("proof") == 2


def test_october_receipt_cannot_rank_against_july_cutoff(
    roster, giving_source, monkeypatch
):
    monkeypatch.setattr(giving, "local_date", lambda: date(2026, 12, 17))
    _, add = giving_source
    split = roster.query(m.CampaignFinanceStatedSplit).one()
    split.filing_year = 2026
    split.cut_off_date = date(2026, 7, 20)
    add("444", 2026, "20", 100, day=date(2026, 6, 1))
    add("444", 2026, "20", 400, day=date(2026, 10, 5))
    for year in (2026, None):
        directory = research.directory(roster, view="lobbyists", q="444", year=year)
        assert directory["finance"]["eligible_count"] == 0
        profile = research.person_profile(roster, "444", year)["contributions"]
        for summary in (directory["rows"][0], profile, profile["all_years"]):
            assert summary["contributions"] is None
            assert Decimal(summary["partial_contributions"]) == 500
    split.cut_off_date = date(2026, 10, 5)
    assert (
        Decimal(
            research.person_profile(roster, "444", 2026)["contributions"][
                "contributions"
            ]
        )
        == 500
    )


def test_duplicate_proofs_never_rank_last_claim_when_itemization_would_include_both(
    roster, giving_source, monkeypatch
):
    _, add = giving_source
    add(None, 2024, "33", 125)
    add(None, 2024, "33", 200)
    evidence = dict(
        id="dup",
        checked_at=datetime.now(UTC),
        recipients=[
            dict(
                registration_number="33",
                year=2024,
                donors={"444": dict(status="agrees", row_numbers=[i])},
            )
            for i in (1, 2)
        ],
    )
    monkeypatch.setattr(giving, "active_evidence", lambda *args: evidence)
    directory = research.directory(
        roster, view="lobbyists", sort="contributions", year=2024
    )
    assert directory["finance"]["eligible_count"] == 0
    profile = research.person_profile(roster, "444", 2024)["contributions"]
    assert profile["contributions"] is None and not profile["recipients"]


def test_late_itemization_mismatch_keeps_documented_subtotal():
    key = (2024, "33")
    metadata = dict(state="reported", release_id="release")
    raw = dict(
        **metadata,
        years=[
            dict(
                year=2024,
                committees=[
                    dict(
                        registration_number="33",
                        name="Recipient",
                        linkable=True,
                        payments=[
                            dict(
                                record_number=1,
                                amount="125",
                                received_on=date(2024, 2, 1),
                            ),
                        ],
                    ),
                ],
            )
        ],
    )
    ranked = research._ranked(
        raw, {key: Decimal(300)}, metadata, {}, 2024, {key: Decimal(125)}
    )
    assert ranked["contributions"] is None
    assert ranked["partial_contributions"] == "125"
    assert ranked["recipients"][0]["partial_amount"] == "125"


def test_identity_only_proof_adds_to_reconciled_rows_once_on_both_sites(
    roster, giving_source, monkeypatch
):
    _, add = giving_source
    add("444", 2024, "20", 300)
    add(None, 2024, "20", 200)
    proof = dict(status="agrees", row_numbers=[2])
    evidence = dict(
        id="identity-only",
        checked_at=datetime.now(UTC),
        recipients=[dict(registration_number="20", year=2024, donors={"444": proof})],
    )
    monkeypatch.setattr(giving, "active_evidence", lambda *args: evidence)
    pair = lobbying.published_pair(roster)
    for numbers in ([2], [1, 2]):
        proof["row_numbers"] = numbers
        directory = research.directory(roster, view="lobbyists", sort="contributions")
        public = lobbying.lobbyists_page(
            roster,
            pair,
            query="",
            offset=0,
            limit=1,
            sort="donations_desc",
            filing_scope=True,
        )
        profile = research.person_profile(roster, "444")["contributions"]
        itemized = profile["recipients"][0]["payments"]
        assert len(itemized) == 2
        assert sum(Decimal(p["amount"]) for p in itemized) == 500
        assert Decimal(directory["rows"][0]["contributions"]) == 500
        assert Decimal(public["lobbyists"][0]["donation_amount"]) == 500
        assert Decimal(profile["all_years"]["contributions"]) == 500
    proof["row_numbers"] = [2]
    evidence["withheld_recipients"] = [dict(registration_number="20", year=2024)]
    assert (
        research.directory(roster, view="lobbyists")["finance"]["eligible_count"] == 0
    )


def test_legacy_completed_year_preserves_source_year_for_prior_dated_receipt(
    roster, giving_source
):
    _, add = giving_source
    add("444", 2024, "20", 500, day=date(2023, 12, 1))
    pair = lobbying.published_pair(roster)
    legacy = giving.annual_donations(roster, pair.lobbyist_snapshot_id)
    assert legacy.amounts["444", 2024] == 500
    assert legacy.metadata["available_years"] == [2024]
    assert (
        research.directory(roster, view="lobbyists")["finance"]["eligible_count"] == 0
    )


def test_documented_order_compares_cents_before_formatting_and_never_guesses_zero():
    entries = [
        (None, None),
        (None, "-7"),
        (None, "0"),
        ("0.01", None),
        (None, "0.99"),
        ("0", None),
        ("-2", None),
    ]
    assert sorted(entries, key=lambda pair: giving.documented_order(*pair)) == [
        (None, "0.99"),
        ("0.01", None),
        ("0", None),
        (None, "0"),
        ("-2", None),
        (None, "-7"),
        (None, None),
    ]


def test_profiles_order_by_displayed_amount_with_verified_tie_break(
    roster, giving_source
):
    _, add = giving_source
    add("5013", 2024, "20", 500)
    add("5013", 2024, "10", 500)
    add("5013", 2024, "33", 6000)
    add("5013", 2024, "40", None)
    add("5013", 2024, "50", -100)
    pair = lobbying.published_pair(roster)
    public = lobbying.lobbyist_filing_profile(roster, pair, "5013")["contributions"]
    signed = research.person_profile(roster, "5013", 2024)["contributions"]
    for rows, verified, partial in (
        (public["years"][0]["committees"], "contributions", "partial_contributions"),
        (signed["recipients"], "amount", "partial_amount"),
    ):
        assert [r["registration_number"] for r in rows] == [
            "33",
            "20",
            "10",
            "50",
            "40",
        ]
        assert rows[0][verified] is None and Decimal(rows[0][partial]) == 6000
        assert Decimal(rows[1][verified]) == 500 and rows[1][partial] is None
        assert rows[-1][verified] is rows[-1][partial] is None
