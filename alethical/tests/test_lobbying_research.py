"""Finance directory invariants using the real mapped names and spending tables."""

from datetime import date, datetime, UTC
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from alethical.api.services import lobbying_research as research
from alethical.api.services import lobbying, lobbying_donations, investigation_research
from alethical.db import models as m


@pytest.fixture
def roster(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    for model in (
        m.LobbyistRow,
        m.LobbyistAssociation,
        m.LobbyingExpenditureRow,
        m.CampaignFinanceExpenditureRow,
        m.CampaignFinanceStatedSpending,
        m.CampaignFinanceContributionRow,
        m.CampaignFinanceStatedSplit,
        m.CampaignFinanceFiler,
        m.CampaignFinanceFilingReport,
        m.CampaignFinanceFilingCurrentSnapshot,
    ):
        model.__table__.create(engine)
    pair = lobbying.PublishedPair(
        uuid4(),
        uuid4(),
        uuid4(),
        datetime.now(UTC),
        "https://example.org/spending",
        "https://example.org/register",
    )
    monkeypatch.setattr(lobbying, "published_pair", lambda db: pair)
    monkeypatch.setattr(
        research.lobbying_registration_history,
        "observations",
        lambda *a, **kw: dict(rows=[], next_offset=None),
    )
    with Session(engine) as db:
        for number, name in (("5013", "Cook, Brian"), ("444", "Abel, Tom")):
            db.add(
                m.LobbyistRow(
                    snapshot_id=pair.lobbyist_snapshot_id,
                    registration_number=number,
                    name=name,
                    formatted_name=" ".join(reversed(name.split(", "))),
                )
            )
        for i, (key, name) in enumerate(
            (
                (444, "MN Chamber of Commerce"),
                (222, "Test Zero"),
                (333, "Test Blank"),
                (555, "Test Roster Only"),
                (666, "Test Duplicate"),
            ),
            1,
        ):
            db.add(
                m.LobbyistAssociation(
                    snapshot_id=pair.lobbyist_snapshot_id,
                    registration_number="5013",
                    position=i,
                    entity_id=key,
                    principal_name=name,
                )
            )
        for n, (key, name, amount) in enumerate(
            (
                (444, "Minnesota Chamber of Commerce", 2970600),
                (222, "Test Zero", 0),
                (333, "Test Blank", None),
                (777, "Test Spending Only", 100),
                (666, "Test Duplicate", 15),
                (666, "Test Duplicate", 5),
            ),
            1,
        ):
            db.add(
                m.LobbyingExpenditureRow(
                    snapshot_id=pair.expenditure_snapshot_id,
                    row_number=n,
                    report_year=2024,
                    entity_id=str(key),
                    principal=name,
                    total_spent=amount,
                )
            )
        db.flush()
        yield db


@pytest.mark.parametrize(
    "query", ["chamber", "MN Chamber", "Minnesota Chamber of Commerce"]
)
def test_overview_returns_names_instead_of_years(roster, query):
    result = research.directory(roster, view="overview", q=query)
    assert result["total"] == 1
    row = result["rows"][0]
    assert row["path"] == "/lobbying/principals/444"
    assert row["name"] == "Minnesota Chamber of Commerce"
    src = investigation_research._lobby(
        roster,
        investigation_research.ResearchScope(topic="lobbying", tab="overview", q=query),
    )
    assert roster.execute(src.statement).mappings().one()["_path"] == row["path"]


def test_browse_and_matched_card_have_same_population(roster):
    src = investigation_research._lobby(
        roster, investigation_research.ResearchScope(topic="lobbying", tab="overview")
    )
    card = roster.execute(src.statement).mappings().one()
    assert card["title"] == "2024"
    query = dict(
        view="associations",
        year=2024,
        represented=True,
        sort="spending",
        reporting_status="reported",
    )
    result = research.directory(roster, **query)
    assert result["total"] == card["represented_with_spending"] == 3
    chamber, zero, duplicate = result["rows"]
    assert Decimal(chamber["spending"]) == 2970600
    assert Decimal(zero["spending"]) == 0
    assert duplicate["spending"] is None and len(duplicate["filings"]) == 2
    assert research.directory(roster, **query, limit=1, offset=1)["rows"] == [zero]
    query["reporting_status"] = "missing"
    missing = research.directory(roster, **query)
    assert missing["total"] == 2
    assert all(r["explanation"] for r in missing["rows"])
    assert (
        research.directory(roster, view="associations", represented=True)["total"]
        == card["represented_organizations"]
    )
    assert (
        research.directory(
            roster, view="associations", client_type="Association", q="Chamber"
        )["total"]
        == 1
    )


def test_overview_all_years_counts_each_represented_reporter_once(roster):
    pair = lobbying.published_pair(roster)
    for number, key in enumerate(("444", "555"), 20):
        roster.add(
            m.LobbyingExpenditureRow(
                snapshot_id=pair.expenditure_snapshot_id,
                row_number=number,
                report_year=2023,
                entity_id=key,
                principal="Earlier name",
                legislative_lobbying_amount=50,
            )
        )
    roster.flush()
    scope = {"topic": "lobbying", "tab": "overview"}
    page = investigation_research.read(roster, scope)
    assert {
        row["title"]: row["fields"]["represented_with_spending"]
        for row in page["findings"]
    } == {"2023": 2, "2024": 3}
    assert page["lobbying_all_years"] == {
        "registered_lobbyists": 2,
        "represented_organizations": 5,
        "represented_with_spending": 4,
    }
    # Includes category-only reports, an explicit zero and a repeated filing.
    # Blank rows and organizations outside the register are excluded.
    matches = research.directory(
        roster,
        view="associations",
        year="all",
        represented=True,
        reporting_status="reported",
    )
    assert {row["id"] for row in matches["rows"]} == {"222", "444", "555", "666"}
    assert page["lobbying_all_years"]["represented_with_spending"] == matches["total"]
    assert "lobbying_all_years" not in investigation_research.read(
        roster, {**scope, "year": 2024}
    )


def test_registration_and_search_paths(roster):
    row = research.directory(roster, view="registrations", q="Chamber")["rows"][0]
    assert row["association_path"] == "/lobbying/principals/444"
    assert (
        row["path"]
        == research.directory(roster, view="overview", q="Brian Cook")["rows"][0][
            "path"
        ]
    )
    assert research.directory(roster, view="overview", q="%")["total"] == 0
    assert research.directory(roster, view="overview", q="444")["total"] == 2


def test_profile_separates_affiliates_and_handles_register_only(roster):
    result = research.association_profile(roster, 444)
    assert result["campaign"]["contributions"] is None
    assert result["campaign"]["accounts"] == []
    assert [r["registration_number"] for r in result["campaign"]["related"]] == [
        "70001",
        "41047",
    ]
    assert result["activity"][0]["sources"]
    assert result["lobbyists"]["rows"][0]["path"] == "/lobbying/lobbyists/5013"
    other = research.association_profile(roster, 555)
    assert other["name"] == "Test Roster Only"
    assert other["annual"]["explanation"]


def test_verified_account_only_counts_outgoing_gifts_once(roster, monkeypatch):
    snapshot = uuid4()
    source = SimpleNamespace(
        snapshot_id=snapshot, row_count=4, source_url="test", dataset="expenses"
    )
    release = SimpleNamespace(
        expenditures=source, id=uuid4(), copied_at=lambda dataset: None
    )
    monkeypatch.setattr(
        research.committee_finance, "current_release", lambda db: release
    )
    monkeypatch.setattr(
        research, "OWNED_ACCOUNTS", {("444", 2024): {"123": "test proof"}}
    )
    filings = uuid4()
    roster.add(m.CampaignFinanceFilingCurrentSnapshot(snapshot_id=filings))
    check = m.CampaignFinanceStatedSpending(
        snapshot_id=snapshot,
        registration_number="123",
        filing_year=2024,
        filings_snapshot_id=filings,
        status=m.CampaignFinanceStatedSpendingStatus.agrees,
        self_test="passed",
        cut_off_date=date(2024, 12, 31),
        reason="Test proof",
        checked_at=datetime.now(UTC),
        stated_itemized=215,
        ours_itemized=215,
    )
    roster.add(check)
    for n, (reg, kind, amount) in enumerate(
        (
            ("123", "Contribution", 70),
            ("123", "Contribution", -5),
            ("123", "Expense", 150),
            ("70001", "Contribution", 1000),
        ),
        1,
    ):
        roster.add(
            m.CampaignFinanceExpenditureRow(
                snapshot_id=snapshot,
                row_number=n,
                committee_reg_num=reg,
                type=kind,
                transaction_date=date(2024, 5, 3),
                amount=amount,
                year=2024,
            )
        )
    row = research.directory(roster, view="associations", sort="contributions")["rows"][
        0
    ]
    assert row["id"] == "444" and Decimal(row["contributions"]) == 65
    check.filings_snapshot_id = uuid4()
    assert (
        research.association_profile(roster, 444)["campaign"]["contributions"] is None
    )
    check.filings_snapshot_id = filings
    source.row_count += 1
    assert (
        research.association_profile(roster, 444)["campaign"]["contributions"] is None
    )


def test_all_years_deduplicates_recipients_and_withholds_unproved_totals(
    roster, monkeypatch
):
    gifts = lobbying_donations.DonationYears(
        {"state": "reported", "release_id": "test", "available_years": [2024, 2023]},
        {},
        {
            ("5013", 2023, "A"): Decimal("50"),
            ("5013", 2024, "A"): Decimal("-10"),
            ("5013", 2024, "B"): Decimal("25"),
            ("444", 2024, "A"): None,
            ("444", 2023, "A"): Decimal("999"),
        },
    )
    monkeypatch.setattr(
        lobbying_donations, "annual_donations", lambda db, snapshot, **kw: gifts
    )
    for view in ("lobbyists", "overview"):
        by_number = research.directory(roster, view=view, q="#005013")["rows"]
        assert [item["id"] for item in by_number] == ["5013"]
    rows = research.directory(roster, view="lobbyists", sort="contributions")["rows"]
    assert rows[0]["contributions"] == "65" and rows[0]["recipient_count"] == 2
    assert rows[1]["contributions"] is None and rows[1]["recipient_count"] == 1
    assert (
        research.directory(roster, view="lobbyists", year=2024, q="Brian")["rows"][0][
            "contributions"
        ]
        == "15"
    )
    raw = dict(
        state="reported",
        release_id="test",
        years=[
            dict(
                year=y,
                committees=[
                    dict(
                        registration_number=n,
                        name=n,
                        linkable=True,
                        payments=[
                            dict(
                                record_number=i,
                                amount=str(amount),
                                received_on=date(y, 1, 1),
                            )
                        ],
                    )
                ],
            )
            for i, ((d, y, n), amount) in enumerate(gifts.by_recipient.items(), 1)
            if d == "5013"
        ],
    )
    monkeypatch.setattr(lobbying, "_contributions", lambda db, number, year, **kw: raw)
    result = research.person_profile(roster, "5013")
    first, second = result["contributions"]["recipients"]
    assert first["amount"] == "40" and second["amount"] == "25"
    assert "year=2024" in first["payments"][1]["path"]
    assert "record_number=2" in first["payments"][1]["path"]
    assert result["activity"][0]["registration"] == "5013"
    raw["years"].pop()
    assert (
        research.person_profile(roster, "5013")["contributions"]["contributions"]
        is None
    )


def test_board_filing_chooses_effective_amendment_and_rejects_ambiguity(roster):
    snapshot = uuid4()
    roster.add(m.CampaignFinanceFilingCurrentSnapshot(snapshot_id=snapshot))
    roster.add(
        m.CampaignFinanceFiler(
            snapshot_id=snapshot,
            registration_number="17868",
            name="Test committee",
            kind=m.CampaignFinanceFilerKind.candidate_committee,
        )
    )

    def add(n, special):
        roster.add(
            m.CampaignFinanceFilingReport(
                snapshot_id=snapshot,
                registration_number="17868",
                row_number=n,
                filing_year=2024,
                report_type="Y",
                special_election=special,
                cut_off_date=date(2024, 12, 31),
                effective_amendment_index=2,
            )
        )

    add(1, False)
    keys = {(2024, "17868")}
    link, cutoff = research._filings(roster, keys)[2024, "17868"]
    assert cutoff == date(2024, 12, 31)
    assert "amend=2" in link and "regnum=17868" in link
    add(2, True)
    assert not research._filings(roster, keys)


def test_routes_and_saved_research_share_names(roster, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from alethical.api.routers import finance_investigation_research as routes

    app = FastAPI()
    app.include_router(routes.router)
    app.dependency_overrides[routes.get_db] = lambda: roster
    app.dependency_overrides[routes.require_finance_read] = lambda: None
    monkeypatch.setattr(routes.committee_finance, "pin_to_one_view", lambda db: None)
    root = "/finance/research/lobbying"
    with TestClient(app) as client:
        response = client.get(root, params={"tab": "overview", "q": "Chamber"})
        assert response.status_code == 200, response.text
        data = response.json()["data"]
        finding = data["findings"][0]
        assert finding["path"] == "/lobbying/principals/444"
        assert finding["citations"][0]["source_url"].endswith("spending")
        frozen = investigation_research.read(
            roster,
            {"topic": "lobbying", "tab": "overview", "q": "Chamber"},
            ids=[finding["id"]],
            version=data["source_version"],
            freeze=True,
        )
        assert frozen["findings"][0]["evidence_key"] == finding["evidence_key"]
        assert client.get(root + "/directory?q=Chamber").json()["data"]["total"] == 1
        assert (
            client.get(root + "/directory?view=lobbyists&sort=spending").status_code
            == 422
        )
        assert (
            client.get(root + "/principals/444").json()["data"]["name"]
            == finding["title"]
        )
        assert client.get(root + "/principals/9999").status_code == 404
        assert (
            client.get(root + "/principals/444?year=all").json()["data"]["year"] is None
        )
        assert (
            client.get(root + "/directory?view=associations&year=all").json()["data"][
                "year"
            ]
            is None
        )
        assert (
            client.get(root + "/directory?view=lobbyists&year=all").status_code == 422
        )
        assert (
            client.get(root + "/directory?view=associations&year=1799").status_code
            == 422
        )
        monkeypatch.setattr(lobbying, "published_pair", lambda db: None)
        assert client.get(root + "/directory").status_code == 503


def test_future_year_is_not_misreported_as_no_gifts(roster):
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        research.directory(
            roster, view="lobbyists", year=lobbying_donations.last_completed_year() + 2
        )
    assert exc.value.status_code == 422


def test_documented_program_evidence_only_in_matching_year(roster):
    campaign = research.association_profile(roster, 444, 2022)["campaign"]
    pac, program = campaign["related"]
    assert not pac["documented_flow"]
    assert program["documented_flow"].endswith("/pro-jobs-majority")
    assert program["expenses"].endswith("year=2022&direction=made")
    assert program["received"].endswith("year=2022&direction=received")
    assert not research.association_profile(roster, 444, 2024)["campaign"]["related"][
        1
    ]["documented_flow"]


def test_current_receipts_use_only_compared_period_without_changing_public_order(
    roster, monkeypatch
):
    # Adapt SQLite's missing Postgres aggregate and date helpers for this SQL test.
    class BoolAnd:
        def __init__(self):
            self.ok = True

        def step(self, v):
            self.ok = self.ok and bool(v)

        def finalize(self):
            return self.ok

    connection = roster.connection().connection.driver_connection
    connection.create_aggregate("bool_and", 1, BoolAnd)
    connection.create_function(
        "make_date", 3, lambda y, m, d: date(y, m, d).isoformat() if y else None
    )
    current = lobbying_donations.last_completed_year() + 1
    cutoff = date(current, 1, 1)
    snapshot, filings = uuid4(), uuid4()
    source = SimpleNamespace(
        snapshot_id=snapshot, row_count=4, source_url="test", dataset="receipts"
    )
    release = SimpleNamespace(
        contributions=source, id=uuid4(), copied_at=lambda dataset: None
    )
    monkeypatch.setattr(lobbying_donations, "current_release", lambda db: release)
    monkeypatch.setattr(lobbying_donations, "active_evidence", lambda *args: None)
    monkeypatch.setattr(lobbying, "current_release", lambda db: release)
    from alethical.api.services import lobbyist_donation_evidence

    monkeypatch.setattr(
        lobbyist_donation_evidence, "active_evidence", lambda *args: None
    )
    roster.add(m.CampaignFinanceFilingCurrentSnapshot(snapshot_id=filings))
    check = m.CampaignFinanceStatedSplit(
        snapshot_id=snapshot,
        registration_number="17868",
        filing_year=current,
        filings_snapshot_id=filings,
        status=m.CampaignFinanceStatedSplitStatus.agrees,
        self_test="passed",
        cut_off_date=cutoff,
        reason="Test proof",
        checked_at=datetime.now(UTC),
        stated_itemized=175,
        ours_itemized=175,
    )
    roster.add(check)
    payments = []
    for n, amount in enumerate((100, 100, -25, 500), 1):
        payment = m.CampaignFinanceContributionRow(
            snapshot_id=snapshot,
            row_number=n,
            year=current,
            receipt_type="Contribution" if n < 4 else "Loan Payable",
            recipient_reg_num="17868",
            contrib_reg_num="5013",
            contrib_type="Lobbyist",
            amount=amount,
            receipt_date=cutoff,
        )
        roster.add(payment)
        payments.append(payment)
    pair = lobbying.published_pair(roster)
    assert (
        lobbying_donations.annual_donations(roster, pair.lobbyist_snapshot_id).amounts
        == {}
    )

    def read():
        return research.directory(roster, view="lobbyists", q="Cook", year=current)

    data = read()
    assert data["from_year"] == data["through_year"] == data["partial_year"] == current
    assert Decimal(data["rows"][0]["contributions"]) == 175
    assert data["rows"][0]["recipient_count"] == 1
    profile = research.person_profile(roster, "5013", current)
    assert profile["partial_year"] == current
    assert Decimal(profile["contributions"]["contributions"]) == 175
    recipient = profile["contributions"]["recipients"][0]
    assert len(recipient["payments"]) == 3
    assert "record_number=3" in recipient["payments"][0]["path"]
    assert "tab=" not in recipient["payments"][0]["transaction_api"]
    unknown = m.CampaignFinanceContributionRow(
        snapshot_id=snapshot,
        row_number=5,
        year=None,
        receipt_type="Contribution",
        recipient_reg_num="17868",
        contrib_reg_num="5013",
        contrib_type="Lobbyist",
        amount=15,
        receipt_date=cutoff,
    )
    roster.add(unknown)
    source.row_count += 1
    assert (
        lobbying_donations.annual_donations(roster, pair.lobbyist_snapshot_id).amounts
        == {}
    )
    for scope in [
        research.directory(roster, view="lobbyists", q="Cook")["rows"][0],
        research.person_profile(roster, "5013")["contributions"],
    ]:
        assert scope["contributions"] is None
        assert scope["contribution_status"] == "incomplete"
        assert scope["recipient_count"] == 1
    assert Decimal(read()["rows"][0]["contributions"]) == 175
    assert (
        Decimal(
            research.person_profile(roster, "5013", current)["contributions"][
                "contributions"
            ]
        )
        == 175
    )
    roster.delete(unknown)
    source.row_count -= 1
    unresolved = {
        "id": "earlier-year",
        "checked_at": datetime.now(UTC),
        "recipients": [],
        "unresolved_donors": [
            dict(
                donor_registration_number="5013",
                recipient_registration_number="17868",
                year=current - 1,
            )
        ],
    }
    monkeypatch.setattr(lobbying_donations, "active_evidence", lambda *args: unresolved)
    monkeypatch.setattr(
        lobbyist_donation_evidence, "active_evidence", lambda *args: unresolved
    )
    assert (
        Decimal(
            research.person_profile(roster, "5013", current)["contributions"][
                "contributions"
            ]
        )
        == 175
    )
    assert (
        research.person_profile(roster, "5013")["contributions"]["contributions"]
        is None
    )
    assert (
        research.directory(roster, view="lobbyists", q="Cook")["rows"][0][
            "contribution_status"
        ]
        == "incomplete"
    )
    assert (
        research.directory(roster, view="lobbyists", q="Cook")["rows"][0][
            "recipient_count"
        ]
        is None
    )
    assert research.directory(roster, view="lobbyists")["partial_year"] == current
    for outside in [date(current - 1, 12, 31), date(current, 1, 2), None]:
        payments[1].receipt_date = outside
        assert read()["rows"][0]["contribution_status"] == "incomplete"
    payments[1].receipt_date = cutoff
    check.filings_snapshot_id = uuid4()
    assert read()["rows"][0]["contributions"] is None
    check.filings_snapshot_id = filings
    source.row_count += 1
    assert read()["rows"][0]["contribution_status"] == "unavailable"


def test_current_profile_only_returns_safe_fields_and_matching_report_dates(roster):
    y = 2026
    key = (y, "123")
    raw = dict(
        state="reported",
        release_id="same",
        years=[
            dict(
                year=y,
                committees=[
                    dict(
                        name="Recipient",
                        registration_number="123",
                        linkable=True,
                        payments=[
                            dict(
                                record_number=i,
                                amount="10",
                                received_on=date(y, 3, 31) if i == 1 else date(y, 4, 1),
                                contrib_zip="99999",
                                employer="private",
                            )
                            for i in (1, 2)
                        ],
                    )
                ],
            )
        ],
    )
    metadata = dict(state="reported", release_id="same")
    result = research._ranked(
        raw, {key: None}, metadata, {key: ("https://example.org", date(y, 3, 31))}, y
    )
    assert result["contribution_status"] == "incomplete"
    first, second = result["recipients"][0]["payments"]
    assert first["filing_status"] == "interim_report" and not second["filing_url"]
    assert "employer" not in first and "contrib_zip" not in first
    # A regular year-end statement covers both spring receipts. An unknown
    # reporting period cannot supply a verified link, even with a late cutoff.
    for day, expected in [
        (date(y, 12, 31), "https://example.org"),
        (date(y, 12, 30), None),
    ]:
        checked = research._ranked(
            raw, {key: None}, metadata, {key: ("https://example.org", day)}, y
        )
        assert all(
            p["filing_url"] == expected for p in checked["recipients"][0]["payments"]
        )
    raw["evidence_id"] = "stale"
    assert not research._ranked(raw, {key: None}, metadata, {}, y)["recipients"]


def test_history_links_only_to_profiles_available_in_current_sources(
    roster, monkeypatch
):
    def history(db, ident, *, principal, **kwargs):
        if principal:
            return dict(
                rows=[
                    dict(registration_number="5013"),
                    dict(registration_number="99999"),
                ],
                next_offset=None,
            )
        return dict(
            rows=[dict(entity_id=444), dict(entity_id=555), dict(entity_id=8888)],
            next_offset=None,
        )

    monkeypatch.setattr(research.lobbying_registration_history, "observations", history)
    monkeypatch.setattr(
        lobbying_donations,
        "annual_donations",
        lambda *a, **kw: lobbying_donations.DonationYears(
            {"state": "unavailable", "available_years": []}, {}
        ),
    )
    monkeypatch.setattr(
        lobbying, "_contributions", lambda *a, **kw: dict(state="unavailable")
    )
    assert [
        r["path"]
        for r in research.person_profile(roster, "5013")["past_organizations"]["rows"]
    ] == ["/lobbying/principals/444", "/lobbying/principals/555", None]
    assert [
        r["path"]
        for r in research.association_profile(roster, 444)["past_lobbyists"]["rows"]
    ] == ["/lobbying/lobbyists/5013", None]


def test_research_routes_check_access_and_protect_nested_file_links(
    roster, monkeypatch
):
    from fastapi import FastAPI, Request
    from fastapi.testclient import TestClient
    from alethical.api.routers import finance_investigation_research as routes
    from alethical.api.services.finance_reader_sources import (
        BOARD_DIRECTORY,
        ReaderSources,
    )

    root = "/finance/research/lobbying"
    app = FastAPI()
    app.include_router(routes.router)
    app.dependency_overrides[routes.get_db] = lambda: roster
    monkeypatch.setattr(routes.committee_finance, "pin_to_one_view", lambda db: None)
    # No business data should be requested until a finance account is verified.
    from alethical.api.auth import get_auth_service

    app.dependency_overrides[get_auth_service] = lambda: None

    def reader(request: Request):
        request.state.finance_reader_sources = ReaderSources(roster)

    direct = "https://cfb.mn.gov/rptViewer/Main.php?do=viewPDF"
    restricted = "https://cfb.mn.gov/?download=123"
    monkeypatch.setattr(
        research,
        "person_profile",
        lambda *a: dict(
            sources={
                "lobbyists": restricted,
                "expenditures": "https://example.org/open",
            },
            activity=[dict(sources=[dict(url=direct)])],
            past_organizations=dict(rows=[dict(source_url=restricted)]),
            campaign=dict(
                accounts=[research._account("123", 2024, "owned", direct)],
                related=[
                    research._account(
                        "456", 2024, "related_fund", dict(citations=[dict(url=direct)])
                    )
                ],
                source=dict(source_url=restricted),
            ),
            contributions=dict(
                recipients=[
                    dict(
                        payments=[
                            dict(filing_url=direct, filing_status="year_end_report")
                        ]
                    )
                ]
            ),
        ),
    )
    with TestClient(app) as client:
        for path in ("/directory", "/principals/444", "/lobbyists/5013"):
            assert client.get(root + path).status_code == 401
        app.dependency_overrides[routes.require_finance_read] = reader
        data = client.get(root + "/lobbyists/5013").json()["data"]
        assert data["sources"] == dict(
            lobbyists=None, expenditures="https://example.org/open"
        )
        assert data["contributions"]["recipients"][0]["payments"] == [
            dict(filing_url=None, filing_status="restricted")
        ]
        assert data["activity"][0]["sources"][0]["url"] == BOARD_DIRECTORY
        assert data["past_organizations"]["rows"][0]["source_url"] == BOARD_DIRECTORY
        assert data["campaign"]["accounts"][0]["proof"]["source_url"] == BOARD_DIRECTORY
        assert restricted not in str(data) and direct not in str(data)
        app.dependency_overrides[routes.require_finance_read] = lambda: None
        data = client.get(root + "/lobbyists/5013").json()["data"]
        assert data["sources"]["lobbyists"] == restricted
        assert data["campaign"]["accounts"][0]["proof"]["source_url"] == direct
        assert data["past_organizations"]["rows"][0]["source_url"] == restricted
        assert (
            data["contributions"]["recipients"][0]["payments"][0]["filing_url"]
            == direct
        )


def test_combined_spending_is_ranked_before_paging_and_preserves_coverage(roster):
    pair = lobbying.published_pair(roster)
    roster.add(
        m.LobbyingExpenditureRow(
            snapshot_id=pair.expenditure_snapshot_id,
            row_number=20,
            report_year=2023,
            entity_id="777",
            principal="Test Spending Only",
            total_spent=3000000,
        )
    )
    roster.flush()
    query = dict(view="associations", year="all", sort="spending")
    result = research.directory(roster, **query, limit=1)
    assert result["year"] is None and result["source_years"] == [2024, 2023]
    first = result["rows"][0]
    assert first["id"] == "777" and Decimal(first["spending"]) == 3000100
    assert [row["year"] for row in first["filings"]] == [2024, 2023]
    assert first["reported_years"] == first["available_years"] == 2
    profile = research.association_profile(roster, 777, "all")
    assert profile["annual"]["spending"] == first["spending"]
    assert profile["year"] is None
    assert profile["source_years"] == result["source_years"]
    rows = research.directory(roster, **query, offset=1)["rows"]
    assert rows[0]["reported_years"] == 1 and "1 of 2" in rows[0]["explanation"]
    assert Decimal(rows[1]["spending"]) == 0
    assert all(r["spending"] is None for r in rows[2:])
    duplicate = next(r for r in rows if r["id"] == "666")
    assert len(duplicate["filings"]) == 2
    assert duplicate["reporting_status"] == "reported"
    assert research.directory(roster, **query, reporting_status="missing")["total"] == 2
    assert research.directory(roster, view="associations")["year"] == 2024


def test_combined_spending_keeps_undated_filings_and_withholds_ambiguous_totals(roster):
    pair = lobbying.published_pair(roster)
    roster.add(
        m.LobbyingExpenditureRow(
            snapshot_id=pair.expenditure_snapshot_id,
            row_number=21,
            report_year=None,
            entity_id="444",
            principal="Minnesota Chamber of Commerce",
            total_spent=300,
        )
    )
    roster.flush()
    rows = research.directory(roster, view="associations", year="all")["rows"]
    for key, years in (("444", 1), ("666", 0)):
        row = next(r for r in rows if r["id"] == key)
        profile = research.association_profile(roster, int(key), "all")["annual"]
        for result in (row, profile):
            assert result["reported_years"] == years
            assert len(result["filings"]) == 2
            assert result["spending"] is None
    assert (
        research.association_profile(roster, 444, 2024)["annual"]["spending"]
        is not None
    )
