"""What each money read is allowed to ask the database for ([#1966]).

Net: the money pages were slow because of *what* they asked for, not because anything
was broken. Answering about 1 committee read every filing in Minnesota; answering about
1 office read every contribution in the state; the outside-spending record asked 8
separate questions where 1 does. Each of those is invisible in an ordinary test, because
the answers were all correct -- only the reader waited.

So these tests count and inspect the requests rather than the answers. They fail on the
attempt (a statewide sweep, a second trip) rather than on the harm (a slow page), which
is the only way a speed rule survives: nothing else in the suite would notice the sweep
coming back.

**No test here has a time limit in it, deliberately.** A seeded test database holds a few
rows on the same machine as the tests, so it cannot reproduce the distance between our
server and our database, and a wall-clock assertion here would measure the laptop it ran
on. The times live in the pull request and on the issue, measured against production.

Needs the local Postgres on port 54329.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import event, text

from alethical.api.services import campaign_finance_payments as payments_service
from alethical.api.services import campaign_finance_races as races_service
from alethical.api.services import committee_finance as committee_service
from alethical.api.services import legislator_finance as legislator_service
from alethical.api.services import outside_spending as outside_spending_service
from alethical.api.services.committee_donor_states import donor_states
from alethical.api.services.committee_refunds import refunds_for_committee
from alethical.api.services.committee_stated_by_kind import stated_by_kind
from alethical.api.services.committee_stated_spending import stated_spending_for_year
from alethical.api.services.committee_stated_split import stated_split_for_year
from alethical.db import models
from alethical.db.session import get_engine, get_session_factory
from alethical.pipeline import campaign_finance_filings as filings
from alethical.pipeline import campaign_finance_reader as reader
from alethical.tests.filed_figures import (
    clear_filings_snapshots,
    publish_filings_snapshot,
)

Dataset = models.CampaignFinanceDataset
SnapshotStatus = models.CampaignFinanceSnapshotStatus
ReleaseStatus = models.CampaignFinanceReleaseStatus
FilerKind = models.CampaignFinanceFilerKind

SENATE_COMMITTEE = "18466"
HOUSE_COMMITTEE = "18129"
SPENDING_FUND = "30558"

CF_TABLES = (
    "cf_contribution_row",
    "cf_expenditure_row",
    "cf_independent_expenditure_row",
    "cf_fetch_observation",
    "cf_snapshot_body",
)


def _clear(session) -> None:
    session.rollback()
    clear_filings_snapshots(session)
    session.execute(text("UPDATE cf_current_release SET release_id = NULL"))
    session.execute(text("DELETE FROM cf_release"))
    for table in CF_TABLES:
        session.execute(text(f"DELETE FROM {table}"))
    session.execute(text("DELETE FROM cf_snapshot"))
    session.execute(text("DELETE FROM legislator_campaign_committee"))
    session.commit()


@pytest.fixture()
def db(seed_database: None):
    session = get_session_factory()()
    _clear(session)
    try:
        yield session
    finally:
        _clear(session)
        session.close()


def _snapshot(db, dataset: Dataset, *, row_count: int = 0):
    marker = f"{dataset.value}-{uuid.uuid4()}"
    snapshot = models.CampaignFinanceSnapshot(
        dataset=dataset,
        download_id="-1811203041",
        source_url=f"https://cfb.mn.gov/reports/{dataset.value}.csv",
        content_hash=hashlib.sha256(marker.encode()).hexdigest(),
        record_set_hash=hashlib.sha256(f"records-{marker}".encode()).hexdigest(),
        byte_size=1024,
        row_count=row_count,
        status=SnapshotStatus.loaded,
    )
    db.add(snapshot)
    db.flush()
    return snapshot


@pytest.fixture()
def published(db):
    """A published release with 2 committees' money, and a register that lists them."""
    contributions = _snapshot(db, Dataset.contributions)
    expenditures = _snapshot(db, Dataset.expenditures)
    independent = _snapshot(db, Dataset.independent_expenditures, row_count=2)
    release = models.CampaignFinanceRelease(
        contributions_snapshot_id=contributions.id,
        expenditures_snapshot_id=expenditures.id,
        independent_expenditures_snapshot_id=independent.id,
        status=ReleaseStatus.published,
        fetch_started_at=datetime(2026, 8, 12, 2, 52, tzinfo=UTC),
        fetch_completed_at=datetime(2026, 8, 12, 2, 54, tzinfo=UTC),
        published_at=datetime(2026, 8, 12, 2, 56, tzinfo=UTC),
    )
    db.add(release)
    db.flush()
    db.execute(
        text(
            "INSERT INTO cf_current_release (id, release_id) VALUES (true, :rid) "
            "ON CONFLICT (id) DO UPDATE SET release_id = EXCLUDED.release_id"
        ),
        {"rid": release.id},
    )
    for row_number, (committee, name) in enumerate(
        (
            (SENATE_COMMITTEE, "Port, Lindsey Senate Committee"),
            (HOUSE_COMMITTEE, "Stephenson, Zachary House Committee"),
        ),
        start=1,
    ):
        db.add(
            models.CampaignFinanceContributionRow(
                snapshot_id=contributions.id,
                row_number=row_number,
                recipient=name,
                recipient_reg_num=committee,
                recipient_type="PCC",
                contributor="Giver, Ada",
                contrib_type="I",
                receipt_type="Contribution",
                year=2026,
                receipt_date=date(2026, 3, 1),
                amount=Decimal("250.00"),
            )
        )
        db.add(
            models.CampaignFinanceIndependentExpenditureRow(
                snapshot_id=independent.id,
                row_number=row_number,
                spender="Education Minn PAC",
                spender_reg_num=SPENDING_FUND,
                spender_type="PCF",
                affected_committee_name=name,
                affected_committee_reg_num=committee,
                for_against="For",
                year=2026,
                transaction_date=date(2026, 6, 1),
                type="Independent Expenditure",
                amount=Decimal("1000.00"),
                unpaid_amount=Decimal("0"),
                in_kind="No",
                purpose="Advertising - Print: Direct Mail",
                vendor_name="A Mail House",
            )
        )
    db.commit()
    snapshot_id = publish_filings_snapshot(
        db,
        filings=[
            (
                SENATE_COMMITTEE,
                2026,
                "individuals_contributions",
                Decimal("8600.00"),
                date(2026, 12, 31),
            ),
            (
                SENATE_COMMITTEE,
                2026,
                "total_expenditures",
                Decimal("4200.00"),
                date(2026, 12, 31),
            ),
            (
                HOUSE_COMMITTEE,
                2026,
                "individuals_contributions",
                Decimal("1500.00"),
                date(2026, 12, 31),
            ),
            (
                SENATE_COMMITTEE,
                2025,
                "individuals_contributions",
                Decimal("900.00"),
                date(2025, 12, 31),
            ),
        ],
    )
    for committee, office, district in (
        (SENATE_COMMITTEE, "Senate", "41"),
        (HOUSE_COMMITTEE, "House", "35A"),
    ):
        db.add(
            models.CampaignFinanceFiler(
                snapshot_id=snapshot_id,
                registration_number=committee,
                kind=FilerKind.candidate_committee,
                name=f"Committee {committee}",
                office=office,
                district=district,
                is_incumbent=True,
            )
        )
    db.commit()
    return release


class Statements:
    """Every statement one call sent, in order, as its SQL text."""

    def __init__(self) -> None:
        self.sent: list[str] = []

    def __enter__(self) -> "Statements":
        event.listen(get_engine(), "before_cursor_execute", self._record)
        return self

    def __exit__(self, *_exc) -> None:
        event.remove(get_engine(), "before_cursor_execute", self._record)

    def _record(self, _conn, _cursor, statement, *_rest) -> None:
        self.sent.append(statement)

    def touching(self, table: str) -> list[str]:
        return [statement for statement in self.sent if table in statement]


def test_the_outside_spending_record_is_read_in_one_request(db, published) -> None:
    """One request for the rows, the figures, the counts and the link flags together.

    It used to be 8, and 2 of them were the whole cost of the page: the figures called
    the same text-tidying function on every row 4 times over, and the
    committees-we-cannot-link count re-asked all 41,130 rows instead of the 1,131
    committees they name. Together they were 2.7 s of a 2.9 s answer on production.
    """
    release = committee_service.current_release(db)
    with Statements() as sent:
        page = outside_spending_service.outside_spending(db, release)
    assert page.state == "reported"
    assert page.total_rows == 2
    rows_read = sent.touching("cf_independent_expenditure_row")
    assert len(rows_read) == 1, rows_read
    # The other is resolving which register is live, which every money read asks and
    # which answers in 1 request.
    assert len(sent.sent) == 2, sent.sent


def test_a_filtered_outside_spending_page_still_reads_the_record_once(
    db, published
) -> None:
    """The subject's own heading costs extra lookups; the record itself still costs 1."""
    release = committee_service.current_release(db)
    with Statements() as sent:
        page = outside_spending_service.outside_spending(
            db, release, about=SENATE_COMMITTEE
        )
    assert page.about is not None
    assert len(sent.touching("cf_independent_expenditure_row")) == 2, sent.sent
    # The second is the subject heading's own name lookup, which asks a different
    # question: what this committee is called on the rows filed about it.


def test_a_committee_reads_only_its_own_filing(db, published, monkeypatch) -> None:
    """1 committee, 1 year, 1 narrowed read -- never the whole state's filings.

    Money in and money out are 2 lines of the same filed report, so they share one read.
    The statewide sweep returned 55,845 figure rows on the live snapshot and a committee
    page was building all of them twice to print 2 numbers.
    """
    calls: list[tuple[list[str], list[int] | None]] = []
    real = filings.reported_totals_for

    def spy(session, registration_numbers, years=None):
        calls.append(
            (sorted(registration_numbers), None if years is None else sorted(years))
        )
        return real(session, registration_numbers, years=years)

    def refuse(*_args, **_kwargs):
        raise AssertionError("a committee request must never read every filing")

    monkeypatch.setattr(filings, "reported_totals_for", spy)
    monkeypatch.setattr(filings, "filings_context", refuse)
    release = committee_service.current_release(db)
    finance = committee_service.committee_finance(
        db, release, registration_number=SENATE_COMMITTEE, year=2026
    )
    assert finance is not None
    assert finance.money_in.reported_total == Decimal("8600.00")
    assert finance.money_out.reported_total == Decimal("4200.00")
    assert calls == [([SENATE_COMMITTEE], [2026])]


def test_a_race_page_reads_only_the_committees_it_lists(db, published, monkeypatch):
    """An office filter narrows the money reads, and the office chips still count all.

    Filtering to one office used to cost exactly what listing every office cost, which
    is what a 775-byte answer taking the same 1.26 s as a 277 KB one was telling us.
    """
    calls: list[tuple[list[str], list[int] | None]] = []
    real = filings.reported_totals_for

    def spy(session, registration_numbers, years=None):
        calls.append(
            (sorted(registration_numbers), None if years is None else sorted(years))
        )
        return real(session, registration_numbers, years=years)

    def refuse(*_args, **_kwargs):
        raise AssertionError("a race page must never read every filing")

    monkeypatch.setattr(filings, "reported_totals_for", spy)
    monkeypatch.setattr(filings, "filings_context", refuse)
    release = committee_service.current_release(db)
    with Statements() as sent:
        page = races_service.races(db, year=2026, office="Senate", release=release)

    assert calls == [([SENATE_COMMITTEE], [2026])]
    assert [contest.office for contest in page.contests] == ["Senate"]
    # The chips still label themselves from the whole register, unfiltered.
    assert dict(page.offices) == {"House": 1, "Senate": 1}
    assert page.committee_count == 2

    named = [
        statement
        for statement in sent.touching("cf_contribution_row")
        if "recipient_reg_num = ANY" in statement
    ]
    assert len(named) == 1, sent.sent


def test_a_race_page_still_says_a_year_it_holds_nothing_of_is_covered(
    db, published
) -> None:
    """The coverage question stays statewide, and narrowing the rest must not narrow it.

    A year we hold contributions for is a year we hold, even when no committee on this
    page has a row in it. Read from the listed committees alone, the Governor's empty
    2026 would read "we have nothing for this year" instead of "nobody has filed yet".
    """
    release = committee_service.current_release(db)
    db.execute(
        text(
            "UPDATE cf_contribution_row SET recipient_reg_num = '99999' "
            " WHERE snapshot_id = :snapshot"
        ),
        {"snapshot": release.contributions.snapshot_id},
    )
    db.commit()
    page = races_service.races(db, year=2026, office="Senate", release=release)
    committee = page.contests[0].committees[0]
    assert committee.named.state == "not_reported"
    assert committee.named.total is None


def test_resolving_the_live_register_costs_one_request(db, published) -> None:
    """Which register is live is 1 question, so it is 1 request.

    Every money read asks it, and several of them ask it twice, so a second trip here is
    a second trip on the committee page, the races page, the search page and the
    outside-spending page alike. It is the distance to the database that makes this
    worth a test rather than the work, which is a single-row lookup either way.
    """
    with Statements() as sent:
        snapshot = filings.live_filings_snapshot(db)

    assert snapshot is not None
    pointer_reads = sent.touching("cf_filing_current")
    assert len(pointer_reads) == 1, (
        "Resolving the live register sent "
        f"{len(pointer_reads)} requests: {pointer_reads}"
    )
    assert len(sent.sent) == 1, sent.sent


def test_the_live_register_is_read_from_the_database_every_time(db, published) -> None:
    """The answer is never taken from memory, which is what makes publishing safe.

    Publishing moves the pointer with a statement rather than through the object, and
    the session does not expire objects on commit, so a resolver that trusted what it
    already held would keep naming the register that was live before the publish -- and
    the pruning that follows a publish would then delete the rows just published.
    """
    first = filings.live_filings_snapshot(db)
    assert first is not None

    db.execute(text("UPDATE cf_filing_current SET snapshot_id = NULL WHERE id"))
    db.commit()

    assert filings.live_filings_snapshot(db) is None


def test_a_person_search_reads_its_rows_and_its_count_together(db, published) -> None:
    """The matched members and how many there are come off one walk, so they cost one trip."""
    from alethical.api.services import campaign_finance_search as search_service

    with Statements() as sent:
        group = search_service._people_group(db, "a", limit=5)

    member_reads = [s for s in sent.sent if "legislator_service_period" in s]
    assert len(member_reads) == 1, member_reads
    assert group.total is not None


def test_a_committee_payments_page_costs_two_requests(db, published) -> None:
    """The rows and their count ride together, and the link check is 1 existence test.

    It used to be 3, and the third was the whole cost of the page: asking which of the
    counterparty numbers this release holds as a filer walked every row those filers had
    ever filed (72,951 rows for one page of a party unit's donations, 2.0 s on
    production) where one hit per number answers it (45 ms). The count now rides on the
    rows as a window rather than re-walking the same filter a round trip later.
    """
    release = committee_service.current_release(db)
    db.add(
        models.CampaignFinanceContributionRow(
            snapshot_id=release.contributions.snapshot_id,
            row_number=90,
            recipient="Port, Lindsey Senate Committee",
            recipient_reg_num=SENATE_COMMITTEE,
            recipient_type="PCC",
            contributor="Stephenson, Zachary House Committee",
            contrib_reg_num=HOUSE_COMMITTEE,
            contrib_type="PCC",
            receipt_type="Contribution",
            year=2026,
            receipt_date=date(2026, 4, 1),
            amount=Decimal("500.00"),
        )
    )
    db.commit()
    with Statements() as sent:
        page = payments_service.payments_received(
            db, release, registration_number=SENATE_COMMITTEE, year=2026
        )
    assert page.state == "reported"
    assert len(page.payments) == 2
    assert page.total_payments == 2
    assert page.linkable_registration_numbers == frozenset({HOUSE_COMMITTEE})
    assert len(sent.sent) == 2, sent.sent
    rows_read, link_check = sent.sent
    assert "count(*) OVER ()" in rows_read
    assert "EXISTS" in link_check and "DISTINCT" not in link_check


def test_a_pinned_read_resolves_the_live_register_once(db, published) -> None:
    """Inside one pinned request the pointer cannot move, so it is read once.

    A committee page asked which register is live 3 times and a legislator's money tab
    6 times, a round trip each, and every answer was the same because ``REPEATABLE
    READ`` guarantees it. The memo dies with the transaction: the next one asks again,
    which is what keeps the loader's publish-then-read safe.
    """
    committee_service.pin_to_one_view(db)
    with Statements() as sent:
        first = filings.live_filings_snapshot(db)
        second = filings.live_filings_snapshot(db)
        copied_at = committee_service.filings_copied_at(db)
    assert first is not None and second is first
    assert copied_at == first.fetch_completed_at
    assert len(sent.touching("cf_filing_current")) == 1, sent.sent

    db.commit()
    with Statements() as sent:
        filings.live_filings_snapshot(db)
    assert len(sent.touching("cf_filing_current")) == 1, sent.sent


def test_an_unpinned_read_asks_the_database_every_time(db, published) -> None:
    """Without the pin there is no promise the pointer stayed put, so nothing is reused."""
    with Statements() as sent:
        filings.live_filings_snapshot(db)
        filings.live_filings_snapshot(db)
    assert len(sent.touching("cf_filing_current")) == 2, sent.sent


def test_a_legislator_year_reads_its_confirmed_links_once(db, published) -> None:
    """Whether anyone reviewed them, which committees cover the year and which do not
    are 3 questions about the same few rows, so they cost 1 read.

    The money tab asks this route once per year, 11 times a visit, so every trip saved
    here is saved 11 times over.
    """
    legislator_id = db.execute(text("SELECT id FROM legislator LIMIT 1")).scalar_one()
    db.add(
        models.LegislatorCampaignCommittee(
            legislator_id=legislator_id,
            registration_number=SENATE_COMMITTEE,
            decision=models.CommitteeLinkReviewDecision.confirmed,
            committee_name_as_reviewed="Port, Lindsey Senate Committee",
            office_as_reviewed="Senate",
            reviewed_by="a person",
        )
    )
    db.commit()
    release = committee_service.current_release(db)
    with Statements() as sent:
        finance = legislator_service.legislator_finance(
            db, release, legislator_id=legislator_id, year=2026
        )
    assert finance.link_state == legislator_service.LINK_CONFIRMED
    assert [entry.registration_number for entry in finance.committees] == [
        SENATE_COMMITTEE
    ]
    assert len(sent.touching("legislator_campaign_committee")) == 1, sent.touching(
        "legislator_campaign_committee"
    )


def test_pinning_a_request_to_one_view_sends_no_statement(db, published) -> None:
    """The isolation level rides inside ``BEGIN`` rather than costing a trip of its own.

    Every money read pins itself first, so a ``SET TRANSACTION`` statement here was a
    round trip on every one of them, about 35 ms from Railway. The level is still the
    pinned one while the transaction is open, which is what the pin is for.
    """
    with Statements() as sent:
        committee_service.pin_to_one_view(db)
    assert sent.sent == [], sent.sent
    assert db.scalar(text("SHOW transaction_isolation")) == "repeatable read"
    db.rollback()
    assert db.scalar(text("SHOW transaction_isolation")) == "read committed"


def _confirm(db, legislator_id, number: str, name: str, office: str) -> None:
    db.add(
        models.LegislatorCampaignCommittee(
            legislator_id=legislator_id,
            registration_number=number,
            decision=models.CommitteeLinkReviewDecision.confirmed,
            committee_name_as_reviewed=name,
            office_as_reviewed=office,
            reviewed_by="a person",
        )
    )


def test_a_legislator_year_reads_each_shared_record_once(db, published) -> None:
    """The register row, the report catalogue and the outside-spending rows cost 1 trip
    each per committee, and the payment dates ride with the cash figure.

    Measured on production before this, 17 Sep 2026: the committee's ``cf_filer`` row
    was read 3 times a year-request (its kind, its office and closing date, its
    registration date), its ``cf_filing_report`` rows twice (the filing calendar, then
    the correction count), the outside-spending file twice (does the year have any row,
    then the committee's rows) and its contribution rows separately for the dates and
    for the cash. 6 trips of 30, on a route that is nearly all trips.
    """
    legislator_id = db.execute(text("SELECT id FROM legislator LIMIT 1")).scalar_one()
    _confirm(
        db, legislator_id, SENATE_COMMITTEE, "Port, Lindsey Senate Committee", "Senate"
    )
    db.commit()
    committee_service.pin_to_one_view(db)
    release = committee_service.current_release(db)
    with Statements() as sent:
        finance = legislator_service.legislator_finance(
            db, release, legislator_id=legislator_id, year=2026
        )
    assert [entry.registration_number for entry in finance.committees] == [
        SENATE_COMMITTEE
    ]
    assert len(sent.touching("cf_filer ")) == 1, sent.touching("cf_filer ")
    catalogue = [s for s in sent.sent if s.startswith("SELECT cf_filing_report.")]
    assert len(catalogue) == 1, catalogue
    assert len(sent.touching("cf_independent_expenditure_row")) == 1, sent.touching(
        "cf_independent_expenditure_row"
    )
    dates_and_cash = [s for s in sent.sent if "min(receipt_date)" in s]
    assert len(dates_and_cash) == 1 and "FILTER" in dates_and_cash[0], sent.sent
    assert not [
        s
        for s in sent.sent
        if "coalesce(sum(amount), 0), count(*) " in s
        and "receipt_type = " in s
        and "GROUP BY year ORDER BY year" in s
    ], "the cash figure must ride with the payment dates"
    # A year without an agreeing split verdict skips both donor breakdown reads.
    assert len(sent.sent) == 13, sent.sent


def test_committee_skips_breakdown_queries_without_a_matching_verdict(
    db, published, client
):
    with Statements() as sent:
        response = client.get(
            f"/api/v1/committees/{SENATE_COMMITTEE}/finance",
            params={"year": 2026, "include_confirmation": "false"},
        )
    assert response.status_code == 200
    page = response.json()["data"]
    assert page["split"]["state"] == "shown"
    assert page["split"]["stated_split_state"] == "not_checked"
    assert "stated_by_kind" not in page and "donor_states" not in page
    assert not sent.touching("WITH figures AS")
    assert not sent.touching("held.unreadable")
    # No reason for a refused subtraction is needed for a displayed split.
    assert not any(
        "FROM cf_filing_report " in q and "cf_filing." not in q for q in sent.sent
    )


def test_a_year_that_lists_no_committee_reads_the_report_catalogue_once(
    db, published
) -> None:
    """A year every confirmed committee is left out of still asks the catalogue, once.

    Which years a committee is listed for depends on whether the Board's report list
    holds a report for it (``filed_years``), so a year with nothing listed now asks that
    1 question where it asked nothing before (#2736). It must stay 1 statement for every
    committee, never 1 per committee or per helper.
    """
    legislator_id = db.execute(text("SELECT id FROM legislator LIMIT 1")).scalar_one()
    db.add(
        models.LegislatorCampaignCommittee(
            legislator_id=legislator_id,
            registration_number=SENATE_COMMITTEE,
            decision=models.CommitteeLinkReviewDecision.confirmed,
            committee_name_as_reviewed="Port, Lindsey Senate Committee",
            office_as_reviewed="Senate",
            first_year_as_reviewed="2015",
            last_year_as_reviewed="2016",
            reviewed_by="a person",
        )
    )
    db.commit()
    committee_service.pin_to_one_view(db)
    release = committee_service.current_release(db)
    with Statements() as sent:
        finance = legislator_service.legislator_finance(
            db, release, legislator_id=legislator_id, year=2019
        )
    assert finance.committees == ()
    assert [
        entry.registration_number for entry in finance.committees_outside_this_year
    ] == [SENATE_COMMITTEE]
    catalogue = [s for s in sent.sent if s.startswith("SELECT cf_filing_report.")]
    assert len(catalogue) == 1, catalogue
    # The links, the snapshot pointer, the catalogue and the register row.
    assert len(sent.sent) == 4, sent.sent


def test_a_span_of_years_reads_each_dataset_once(db, published) -> None:
    """The year buttons' request reads every dataset once for the whole span.

    12 per-year requests for the same answer were 12 reads of every dataset; here the
    filed totals and the report catalogue are 1 statement each for every committee
    and all 12 years, the contribution rows, the payment dates and cash, and the
    stated verdicts are 1 statement per committee for all 12 years, and which years the
    download reaches is 1 existence test over the span.
    """
    legislator_id = db.execute(text("SELECT id FROM legislator LIMIT 1")).scalar_one()
    _confirm(
        db, legislator_id, SENATE_COMMITTEE, "Port, Lindsey Senate Committee", "Senate"
    )
    _confirm(
        db,
        legislator_id,
        HOUSE_COMMITTEE,
        "Stephenson, Zachary House Committee",
        "House",
    )
    db.commit()
    committee_service.pin_to_one_view(db)
    release = committee_service.current_release(db)
    years = list(range(2015, 2027))
    with Statements() as sent:
        states = legislator_service.legislator_year_states(
            db, release, legislator_id=legislator_id, years=years
        )
    assert [entry.year for entry in states.years] == years
    assert all(
        [c.registration_number for c in entry.committees]
        == [HOUSE_COMMITTEE, SENATE_COMMITTEE]
        for entry in states.years
    )
    assert len(sent.touching("cf_filing_figure")) == 1, sent.touching(
        "cf_filing_figure"
    )
    catalogue = [s for s in sent.sent if s.startswith("SELECT cf_filing_report.")]
    assert len(catalogue) == 1, catalogue
    verdicts = [s for s in sent.sent if "FROM cf_stated_split" in s]
    assert len(verdicts) == 2, verdicts
    # Per committee: its rows by year with its dates and cash by year, 1 statement
    # (``committee_finance.money_rows``). Once for the span: which numbers the release
    # holds at all, and which years the download reaches.
    assert len(sent.touching("cf_contribution_row")) == 2 + 2, sent.touching(
        "cf_contribution_row"
    )
    assert len(sent.sent) == 9, sent.sent


def test_a_pinned_release_read_answers_3_questions_in_one_statement(
    db, published
) -> None:
    """Resolving the release also resolves the register and the withheld filer-years.

    Before 18 Sep 2026 every money read spent 3 trips before its first figure: the
    release pointer, the filings pointer, and the release's recorded checks. Pinned,
    the 3 ride on 1 statement, and the 2 later asks send nothing. The answers must be
    the ones the 3 separate reads give, which is what the second half pins.
    """
    committee_service.pin_to_one_view(db)
    with Statements() as sent:
        release = committee_service.current_release(db)
    assert len(sent.sent) == 1, sent.sent
    assert "cf_filing_snapshot" in sent.sent[0] and "validation_json" in sent.sent[0]
    # Both active pointers are singletons. An unbounded join can be costed as
    # tens of thousands of releases and trigger compilation before the first row.
    assert "LIMIT" in sent.sent[0]
    with Statements() as later:
        snapshot = filings.live_filings_snapshot(db)
        withheld = committee_service.withheld_filer_years(db, release)
    assert later.sent == [], later.sent
    assert snapshot is not None
    db.rollback()
    # The same 3 answers, each read the separate way in an unpinned session.
    assert release == committee_service.current_release(db)
    assert snapshot.id == filings.live_filings_snapshot(db).id
    assert withheld == reader.filer_years_that_must_not_show_a_split(db, release)


def test_a_pinned_release_read_remembers_a_missing_register(db, published) -> None:
    """With no filings snapshot published, the fold says so once and asks no more."""
    clear_filings_snapshots(db)
    db.commit()
    committee_service.pin_to_one_view(db)
    with Statements() as sent:
        release = committee_service.current_release(db)
        snapshot = filings.live_filings_snapshot(db)
    assert release is not None and snapshot is None
    assert len(sent.sent) == 1, sent.sent


def _add_payments_out(db, release) -> None:
    """3 payments out for the Senate committee in 2026, 1 of them goods rather than cash."""
    for row_number, (amount, in_kind, kind) in enumerate(
        (
            (Decimal("400.00"), "No", "Campaign Expenditure"),
            (Decimal("125.50"), "Yes", "Campaign Expenditure"),
            (Decimal("75.00"), "No", "General Expenditure"),
        ),
        start=1,
    ):
        db.add(
            models.CampaignFinanceExpenditureRow(
                snapshot_id=release.expenditures_snapshot_id,
                row_number=row_number,
                committee_reg_num=SENATE_COMMITTEE,
                committee_name="Port, Lindsey Senate Committee",
                entity_type="PCC",
                vendor_name=f"Vendor {row_number}",
                amount=amount,
                unpaid_amount=Decimal("0"),
                transaction_date=date(2026, 4, row_number),
                year=2026,
                type=kind,
                in_kind=in_kind,
                purpose="Printing",
            )
        )
    db.commit()


def test_a_committee_year_reads_its_money_rows_in_one_statement(db, published) -> None:
    """Money in, money out, the in-kind figure and the split's dates and cash: 1 read.

    4 statements per committee-year before 18 Sep 2026, over the same 2 tables under
    the same 2 keys. The fold's 4 branches must return exactly what the 4 separate
    reads return, so a page cannot print a different figure for having read faster.
    """
    _add_payments_out(db, published)
    committee_service.pin_to_one_view(db)
    release = committee_service.current_release(db)
    with Statements() as sent:
        finance = committee_service.committee_finance(
            db, release, registration_number=SENATE_COMMITTEE, year=2026
        )
        split_facts = legislator_service.named_payment_facts(
            db, release, registration_number=SENATE_COMMITTEE, years=[2026]
        )
    folded = [statement for statement in sent.sent if "'in_kind_out'" in statement]
    assert len(folded) == 1, sent.sent
    assert len(sent.touching("cf_contribution_row")) == 1, sent.touching(
        "cf_contribution_row"
    )
    assert finance is not None
    assert finance.money_in.itemized_contribution_total == Decimal("250.00")
    assert finance.money_out.itemized_payment_total == Decimal("600.50")
    assert finance.money_out.itemized_payments == 3
    assert finance.money_out.in_kind_total == Decimal("125.50")
    assert [entry.expenditure_type for entry in finance.money_out.by_type] == [
        "Campaign Expenditure",
        "General Expenditure",
    ]
    assert split_facts[2026].first_payment_on == date(2026, 3, 1)
    assert split_facts[2026].cash_total == Decimal("250.00")
    assert split_facts[2026].cash_rows == 1
    # The 4 separate reads agree with the fold, field for field.
    rows = reader.money_rows(db, release, SENATE_COMMITTEE, [2026])
    assert list(rows.money_in) == reader.money_in(
        db, release, SENATE_COMMITTEE, years=[2026]
    )
    assert list(rows.money_out) == reader.money_out(
        db, release, SENATE_COMMITTEE, years=[2026]
    )
    assert list(rows.in_kind_out) == reader.expenditure_in_kind(
        db, release, SENATE_COMMITTEE, years=[2026]
    )
    cash = reader.contribution_cash(db, release, SENATE_COMMITTEE, years=[2026])
    assert [
        (f.year, f.cash_total, f.cash_rows) for f in rows.contribution_facts.values()
    ] == [(entry.year, entry.total, entry.rows) for entry in cash]
    dates = legislator_service.payment_dates(
        db, release, registration_number=SENATE_COMMITTEE, year=2026
    )
    assert (
        rows.contribution_facts[2026].first_payment_on,
        rows.contribution_facts[2026].last_payment_on,
    ) == dates


def test_an_empty_payments_file_is_still_checked_for_pruning(db, published) -> None:
    """A committee with no payment rows still gets the is-it-gone check, once."""
    committee_service.pin_to_one_view(db)
    release = committee_service.current_release(db)
    with Statements() as sent:
        finance = committee_service.committee_finance(
            db, release, registration_number=SENATE_COMMITTEE, year=2026
        )
    # ``unavailable``: this fixture's payments file holds no row for any year.
    assert finance is not None and finance.money_out.state == "unavailable"
    pruning_checks = [
        s for s in sent.sent if s.startswith("SELECT cf_expenditure_row.row_number")
    ]
    # The question the separate read asked on this path: does the file reach the
    # year at all. (The is-it-gone check asks nothing of a snapshot that published 0
    # rows, here as before the fold.)
    assert len(pruning_checks) == 1, sent.sent


def test_both_stored_verdicts_are_read_in_one_statement(db, published) -> None:
    """The money-out verdict and the money-in verdict come back on 1 read, remembered."""
    filings_id = filings.live_filings_snapshot(db).id
    db.add(
        models.CampaignFinanceStatedSplit(
            snapshot_id=published.contributions_snapshot_id,
            registration_number=SENATE_COMMITTEE,
            filing_year=2026,
            filings_snapshot_id=filings_id,
            status=models.CampaignFinanceStatedSplitStatus.agrees,
            reason="the filing itemizes $250.00 and our rows hold $250.00",
            stated_itemized=Decimal("250.00"),
            ours_itemized=Decimal("250.00"),
            cut_off_date=date(2026, 12, 31),
            checked_at=datetime(2026, 8, 13, 12, 0, tzinfo=UTC),
        )
    )
    db.add(
        models.CampaignFinanceStatedSpending(
            snapshot_id=published.expenditures_snapshot_id,
            registration_number=SENATE_COMMITTEE,
            filing_year=2026,
            filings_snapshot_id=filings_id,
            status=models.CampaignFinanceStatedSpendingStatus.disagrees,
            reason="the filing itemizes $4,200.00 and our rows hold none of it",
            stated_itemized=Decimal("4200.00"),
            stated_itemized_paid=Decimal("4100.00"),
            ours_itemized=Decimal("0"),
            checked_at=datetime(2026, 8, 13, 12, 5, tzinfo=UTC),
        )
    )
    db.commit()
    committee_service.pin_to_one_view(db)
    release = committee_service.current_release(db)
    with Statements() as sent:
        spending = stated_spending_for_year(db, release, SENATE_COMMITTEE, 2026)
        split = stated_split_for_year(db, release, SENATE_COMMITTEE, 2026)
    assert len(sent.sent) == 1, sent.sent
    assert "cf_stated_spending" in sent.sent[0] and "cf_stated_split" in sent.sent[0]
    assert (spending.status, spending.stated_itemized_paid) == (
        "disagrees",
        Decimal("4100.00"),
    )
    assert (split.status, split.stated_itemized, split.cut_off_date) == (
        "agrees",
        Decimal("250.00"),
        date(2026, 12, 31),
    )


def test_the_side_blocks_cost_one_statement_each(db, published) -> None:
    """Refunds, donors by state and the filed lines by kind: 1 statement apiece.

    3, 2 and 2 statements before 18 Sep 2026. The values these return are pinned by
    their own test files; this pins only what each costs.
    """
    committee_service.pin_to_one_view(db)
    release = committee_service.current_release(db)
    filings.filer_records(db, [SENATE_COMMITTEE])
    with Statements() as sent:
        refunds_for_committee(db, registration_number=SENATE_COMMITTEE)
    assert len(sent.sent) == 1, sent.sent
    assert "cf_refund_not_published" in sent.sent[0]
    with Statements() as sent:
        donor_states(db, release, SENATE_COMMITTEE, 2026)
    assert len(sent.sent) == 1, sent.sent
    with Statements() as sent:
        stated_by_kind(db, release, SENATE_COMMITTEE, 2026)
    assert len(sent.sent) == 1, sent.sent


def test_live_finance_metadata_does_not_transfer_validation_bodies(db, published):
    """Keep the directory-copy date, without validation or failure bodies."""
    with Statements() as sent:
        filings.live_filings_snapshot(db)
    selection = sent.sent[0].split("FROM")[0]
    assert "validation_json" not in selection
    assert "measurements" in selection
    assert "error_text" not in selection

    db.rollback()
    committee_service.pin_to_one_view(db)
    with Statements() as sent:
        committee_service.current_release(db)
    assert "cf_filing_snapshot.validation_json" not in sent.sent[0]
    assert "cf_filing_snapshot.measurements" in sent.sent[0]
    assert "cf_filing_snapshot.error_text" not in sent.sent[0]


def test_repeated_release_resolution_reuses_only_the_pinned_transaction(db, published):
    committee_service.pin_to_one_view(db)
    with Statements() as sent:
        first = committee_service.current_release(db)
        second = reader.live_release(db)
        third = committee_service.current_release(db)
    assert first is second is third
    assert len(sent.touching("cf_current_release")) == 1

    db.commit()
    with Statements() as sent:
        reader.live_release(db)
        reader.live_release(db)
    assert len(sent.touching("cf_current_release")) == 2


def test_reported_reader_helpers_never_load_statewide_figures(db, published):
    with Statements() as sent:
        reader.reported_contributions(db, SENATE_COMMITTEE, [2026])
        reader.reported_expenditures(db, SENATE_COMMITTEE, [2026])
    figure_reads = sent.touching("cf_filing_figure")
    assert figure_reads
    assert all("registration_number IN" in sql for sql in figure_reads)


def test_pinned_reported_totals_are_reused_and_expire_with_transaction(db, published):
    committee_service.pin_to_one_view(db)
    with Statements() as sent:
        first = filings.reported_totals_for(db, [SENATE_COMMITTEE], [2026])
        second = filings.reported_totals_for(db, [SENATE_COMMITTEE], iter([2026]))
        other_year = filings.reported_totals_for(db, [SENATE_COMMITTEE], [2025])
    assert first is second
    assert other_year is not first
    assert len(sent.touching("cf_filing_figure")) == 2

    db.commit()
    with Statements() as sent:
        third = filings.reported_totals_for(db, [SENATE_COMMITTEE], [2026])
    assert third is not first
    assert len(sent.touching("cf_filing_figure")) == 1


def test_payee_registration_check_does_not_read_statewide_filing_totals(db, published):
    release = reader.live_release(db)
    with Statements() as sent:
        reader.resolve_payees(db, release, SENATE_COMMITTEE, [2026])
    assert not sent.touching("cf_filing_figure")
    assert not sent.touching("cf_filing_report")
