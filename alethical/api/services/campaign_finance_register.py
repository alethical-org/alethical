"""What our campaign-finance records hold right now, counted rather than pasted.

Net: the ``/money`` landing page opens with 5 lane cards, 4 of them carrying a count, a
"files last copied" date and a list of the newest filings we hold. Every one of those is a
count or a date over the live data, so the page cannot say 1,336 registered filers on a
day the register holds 1,603 -- which is exactly what a pasted figure did once
(the data census in [#1661](https://github.com/alethical-org/alethical/issues/1661)).
The current display contract lives in
``docs/product-onboarding/campaign-money-section-guide.md``.

**The 4 counts are 4 different populations, and each names its own.** Sitting members
and confirmed links come from tables we own; registered filers and contests come from the
Board's register; independent-expenditure rows come from the bulk downloads. A contest is
the race page's own grouping, one office-and-district pair among the candidate committees
the register gives an office to (``campaign_finance_races``), counted here with the same
filter so the card and the page it opens cannot disagree. The independent-expenditure
count is the number of rows in that download, the same population
``/campaign-finance/outside-spending`` reads with no filter.

**Nothing here sums money, and nothing here can be made to.** No function returns an
amount, so no total across members or filers exists to be printed, sorted or ranked
(``.claude/rules/grounded-answers.md`` rule 12, and §7's ban on ranking members whose
filing calendars differ).

**Two different copies of Minnesota's data sit behind one page, so both are named.** The
3 bulk downloads are one release with its own fetch date (``cf_release``, resolved by
``alethical/api/services/committee_finance.py``); the register of filers and the report
catalogue are a separate run with its own fetch date (``cf_filing_snapshot``, loaded by
[#1408](https://github.com/alethical-org/alethical/issues/1408)). They are copied on the
same day today and they are still 2 sources, so a caller gets a date for each rather than
one date standing in for both.

**A count we cannot compute is ``None``, never 0.** Three separate ways of holding no
number, each with its own reason: no filings snapshot is published at all, the snapshot's
rows have been replaced under us, and no legislative session is current. A zero we
genuinely measured -- 0 sitting members with a confirmed committee -- is served as ``0``,
because the confirmation log is ours and its emptiness is a fact we know (rule 12,
missing-versus-zero).

**The report catalogue is a schedule, not a filing record**, and that is the trap on this
surface. The Board lists a report from the moment its filing period opens, filed or not:
7 of the 1,261 catalogued 2026 pre-primary reports were unfiled when the calendars module
measured them. An unfiled report carries no amendment record while every filed one
carries at least ``['0']`` (``docs/architecture/campaign-finance-system-design.md`` §9.6),
so ``recent_filings`` returns only rows that carry one. Without that filter a "filings as
they arrive" module would print a report as filed under a named politician who has not
filed it.

**A filing date is held per report where the Board's own document states one, and it is
never invented where it does not** ([#1670](https://github.com/alethical-org/alethical/issues/1670)).
The catalogue serves 17 fields per report and none of them is a filing date (§9.6's field
list), so it arrives from a separate read of the report document, which prints
``Received by the Board July 24, 2026`` on its own line. ``filed_date`` is therefore NULL
on a great many rows -- the Board serves no document before 2023 for most reports, answers
HTTP 200 with an HTML page when it will not serve one, and serves some documents as scans
carrying no text (§9.4).

So the order is **mixed and says which mix it is**: rows sort by the filing date where
there is one and by the period end where there is not, and ``ordered_by`` names that
rather than letting a caller read a chronology of arrivals into a list that is partly one.
A NULL filing date is served as NULL and is never filled in from the period end -- a
period end relabelled "filed on" is a fabricated fact about a named committee, which is
the whole reason #1670 was filed rather than closed inline.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Literal, Optional
from uuid import UUID

from sqlalchemy import (
    Numeric,
    and_,
    Select,
    case,
    cast,
    func,
    literal,
    or_,
    select,
    true,
    union_all,
)
from sqlalchemy.orm import Session, aliased

from alethical.api.services.independent_spending import REPORTED, UNAVAILABLE
from alethical.db import models as schema
from alethical.pipeline.campaign_finance_filing_calendars import (
    printed_period_start_for_end,
)
from alethical.pipeline.campaign_finance_filings import (
    catalogued_reports_for,
    live_filings_snapshot,
)
from alethical.pipeline.campaign_finance_reader import Dataset

#: No filings snapshot is published, so the register and the catalogue can say nothing.
#: A fact about us: production held none until #1408's loader was first run.
NO_FILINGS_SNAPSHOT = "no_filings_snapshot"
#: The published snapshot recorded rows and holds none now, so its rows were replaced
#: under this read. Refused rather than counted, because counting would report the
#: register as empty on the strength of our own pruning.
ROWS_REPLACED = "rows_replaced"
#: No legislative session is marked current, so there is no set of sitting members to
#: count and no denominator for the confirmed ones.
NO_CURRENT_SESSION = "no_current_legislative_session"
#: No download release is published, so there is no independent-expenditure file to count
#: rows in. A fact about us: a fresh database holds none until the first publish.
NO_DOWNLOAD_RELEASE = "no_download_release"
#: The period start came off one of the Board's own transcribed disclosure calendars.
#: The only source this module will name for a start; there is deliberately no value
#: meaning "we worked it out".
BOARD_CALENDAR = "board_calendar"
#: The order when no row in the filtered set carries a filing date, so the order
#: genuinely is the period end and nothing else. Named once because the string appears in
#: several returns and a drifting copy would tell a caller the order changed.
ORDERED_BY_PERIOD_END = "period_end"
#: The order when some rows carry a filing date and some do not, which is the ordinary
#: state and will stay so: the Board serves no document for most reports before 2023
#: (§9.4), so those rows can never have one. Named as the mix it is rather than as
#: ``filed_date``, because a caller told the list is in filing order would read the
#: undated rows as having arrived when their period closed.
ORDERED_BY_FILED_DATE_THEN_PERIOD_END = "filed_date_then_period_end"
#: The default order of the committees list, served on every page so a caller never has
#: to assume one. Alphabetical by the name as filed.
ORDERED_BY_NAME = "name"
#: The other order the committees list offers: the Board's registration number, ascending
#: in numeric order. Served as the order a page came back in, beside ``ORDERED_BY_NAME``.
ORDERED_BY_REGISTRATION_NUMBER = "registration_number"
#: The values of the committees list's ``sort`` parameter, which are the only 2 orders it
#: offers. Neither is an amount and none ever will be: ordering 1,603 filers by money
#: would rank filing calendars rather than fundraising, because these filers file to
#: different ones (§7).
CommitteeSort = Literal["name", "registration"]
RegistrationStatus = Literal["open", "terminated", "not_listed", "all"]
SORT_BY_NAME: CommitteeSort = "name"
SORT_BY_REGISTRATION: CommitteeSort = "registration"


def _utc_today() -> date:
    """Today in UTC, matching how a snapshot's fetch window is stored.

    Same reason as ``committee_filing_schedule._utc_today``: both sides of a date
    comparison have to be measured the same way, and a local ``date.today()`` sits a day
    behind a UTC-stored date for the hours either side of midnight UTC.
    """
    return datetime.now(UTC).date()


#: Rows fetched per page at most. The landing draws 5; the ceiling is here so a caller
#: cannot ask for the whole catalogue (36,655 rows in the live snapshot) in one response.
MAX_FILINGS = 100

#: Committees fetched per page at most. Screen A draws 8 and pages by 8; the ceiling
#: stops a caller pulling the whole register (1,603 filers) into one response.
MAX_COMMITTEES = 100


@dataclass(frozen=True)
class CommitteeRow:
    """One registered filer, exactly as the Board's own directory lists them.

    **No amount, and there is no version of this row that carries one.** These filers
    file to different calendars, so 2 dollar figures side by side on a list would set one
    period against another (``.claude/rules/grounded-answers.md`` rule 12, and
    ``docs/architecture/campaign-finance-system-design.md`` §7). Money lives on each
    committee's own page, where the period it belongs to is stated.

    ``office`` and ``district`` are ``None`` on most rows and that is the register's
    shape, not a gap in our copy. The Board publishes 3 lists of different widths: a
    candidate row carries office, district and party; a party-unit row and a
    committee-or-fund row carry name, registration number and 2 dates
    ([#1661](https://github.com/alethical-org/alethical/issues/1661) measured 778 of
    1,603 rows carrying an office and 0 party units carrying one). A party unit's
    geography exists only inside its printed name, and reading it out of the name is a
    mapping a person confirms rather than a column we hold, so nothing here derives one.

    ``is_closed`` is exactly "the register carries a termination date for this filer",
    which is why the date is served beside the flag rather than behind it: a closed
    committee with no date would be a claim we could not show the evidence for.
    """

    registration_number: str
    name: str
    kind: str
    office: Optional[str]
    district: Optional[str]
    is_closed: bool
    termination_date: Optional[date]
    registration_date: Optional[date]
    party: Optional[str]
    registration_status: str
    retained: bool
    captured_at: Optional[datetime]
    retained_from_snapshot_id: Optional[UUID]
    #: The Board's own sub-type code from this filer's money rows, where one carries a
    #: documented code. It carries 2 different things, both of which exist nowhere else:
    #: the **finer kind** of a committee or fund, since the register's 3 lists carry no
    #: marker separating a ballot-question committee from a political fund (§9.7); and
    #: **which layer of a party** a party unit is, on the 10 party units the Board marks
    #: `CAU` (legislative caucus) or `SPU` (state party committee).
    #:
    #: A **code, never a label**: the wording a reader sees is owned once, by
    #: ``committeeEyebrow`` in ``apps/frontend/src/lib/committeeMoney.ts``, so this list
    #: and the committee page cannot label the same filer 2 different ways. ``None`` for
    #: the 33 registered filers with no money row and the 73 carrying the undocumented
    #: `PCN` and `PFN` codes, and a caller renders those at the register's kind.
    #:
    #: ``None`` is also the answer for the other 289 party units, and it means Minnesota
    #: publishes no layer for them rather than that we failed to read one: 285 of the 289
    #: have money rows and the Board leaves this column blank on every one of them. A
    #: caller prints "party unit" there and never a layer read out of the filer's name.
    sub_type: Optional[str]
    matched_earlier_name: str | None = None


@dataclass(frozen=True)
class CommitteesPage:
    """One page of the register, with both totals a screen needs.

    ``total`` and ``register_total`` are different numbers on purpose. ``total`` counts
    the filter the rows came from, so "showing 8 of 778 candidate committees" is true of
    the list a reader is looking at; ``register_total`` counts the whole register, so the
    lane card can say 1,603 whatever filter is applied. A single total would make one of
    those 2 sentences false.

    ``by_kind`` is unfiltered for the same reason: the 3 filter chips label themselves
    from it, and counts that changed when a filter was applied would read as the filter
    having found fewer of a kind than exist.
    """

    state: str
    ordered_by: str
    committees: tuple[CommitteeRow, ...]
    limit: int
    offset: int
    has_more: bool
    total: Optional[int]
    register_total: Optional[int]
    by_kind: Optional[dict[str, int]]
    as_of: Optional[date]
    snapshot_id: Optional[UUID]
    #: Which download release the rows' ``sub_type`` codes were read from. A second
    #: source behind one page, named rather than left implicit: the rows themselves come
    #: from the register snapshot and only that one field comes from here, so a caller
    #: can see the 2 apart. ``None`` when no release is held, which empties every
    #: ``sub_type`` and nothing else.
    release_id: Optional[UUID]
    reason: Optional[str]
    candidate_parties: Optional[tuple[str, ...]]
    held_by_kind: Optional[dict[str, int]]
    held_register_total: Optional[int]


@dataclass(frozen=True)
class RegisterSummary:
    """How many filers Minnesota's register holds, in total and per kind.

    ``by_kind`` carries all 3 of the Board's filer kinds whenever the state is
    ``reported``, including a kind with no rows: the register is loaded whole per
    snapshot, so a kind counting 0 is a measured zero rather than a gap. It is ``None``
    with the whole block when nothing could be counted.
    """

    state: str
    filer_count: Optional[int]
    by_kind: Optional[dict[str, int]]
    as_of: Optional[date]
    snapshot_id: Optional[UUID]
    reason: Optional[str]


@dataclass(frozen=True)
class ConfirmationState:
    """How far the member-to-committee confirmation has got, for the whole set.

    The only figure on the product that speaks about all 200 sitting members at once
    (``Campaign money IA.dc.html``, section 01). Every per-member surface speaks about
    that member alone, which is why nothing here is keyed on a legislator.

    ``newest_confirmation_at`` dates the count and is ``None`` while no confirmation
    exists, which is today's state. A ``None`` date beside a count of 0 is not a gap: it
    is what "nobody has started" looks like.
    """

    state: str
    confirmed_member_count: Optional[int]
    sitting_member_count: Optional[int]
    newest_confirmation_at: Optional[datetime]
    reason: Optional[str]


@dataclass(frozen=True)
class ContestCount:
    """How many contests the race page groups the register's candidate committees into.

    One office-and-district pair is one contest, exactly as ``campaign_finance_races``
    groups them: the Board's register supplies the office and, for most committees, the
    district, so this is a grouping Minnesota already made rather than one we infer
    (222 on the live register). ``None`` with the register's own reason when the
    register cannot be counted, because the contests are read off the same snapshot.
    """

    state: str
    contest_count: Optional[int]
    as_of: Optional[date]
    snapshot_id: Optional[UUID]
    reason: Optional[str]


@dataclass(frozen=True)
class IndependentExpenditureRowCount:
    """How many rows the independent-expenditures download holds in the published release.

    The same population ``/campaign-finance/outside-spending`` reads with no filter
    (41,130 rows in the live release), so the card's number and the page it opens count
    the same thing. A row count and never an amount: the file's total is served only by
    that page, as one subject's own figure (rule 12).
    """

    state: str
    row_count: Optional[int]
    release_id: Optional[UUID]
    reason: Optional[str]


@dataclass(frozen=True)
class Freshness:
    """When each copy of Minnesota's data was last taken.

    ``downloads_fetched_at`` is the landing's "files last copied" date (#861). It is
    never the period a figure covers: every period ends earlier, and the 2 are different
    claims.
    """

    downloads_fetched_at: Optional[datetime]
    payment_copied_at: dict[str, Optional[datetime]]
    register_fetched_at: Optional[datetime]
    release_id: Optional[UUID]


@dataclass(frozen=True)
class FilingRow:
    """One filed report, with no amount of any kind.

    ``period_start`` is ``None`` far more often than it is populated, and that is the
    designed row rather than a defect: it reads "covers through {period_end}". It is
    populated only from a Board calendar (``period_start_source``), and never for a filer
    with a special-election report in that year, whose period does not open on 1 January.

    ``filed_date`` is the day the Board received this report's effective version, and it
    is ``None`` wherever the Board's document does not state one (#1670). **A ``None``
    here means a page prints no filed date on that row** -- not that the report was
    unfiled, and never the period end wearing a "filed" label.
    """

    registration_number: str
    filer_name: str
    filer_kind: str
    report_name: str
    report_type: str
    filing_year: int
    period_end: Optional[date]
    period_start: Optional[date]
    period_start_source: Optional[str]
    filed_date: Optional[date]
    special_election: bool
    amendment_count: Optional[int]
    effective_amendment_index: Optional[int]


@dataclass(frozen=True)
class FilingsPage:
    """One page of the newest filings we hold, newest by period end.

    ``ordered_by`` is served rather than assumed, because the order is a mix: rows with a
    filing date sort by it and rows without sort by their period end (see this module's
    docstring). A caller may label a row "filed on" **only** where that row's own
    ``filed_date`` is populated.
    """

    state: str
    ordered_by: str
    #: The day a report's period must have ended on or before to appear here. Served
    #: because without it a caller cannot tell why the newest row is not dated today.
    periods_ended_on_or_before: Optional[date]
    filings: tuple[FilingRow, ...]
    limit: int
    offset: int
    has_more: bool
    #: How many filings the rows are a slice of, counted over the identical filter --
    #: the same 4 exclusions and the same ended-periods cutoff
    #: ([#1677](https://github.com/alethical-org/alethical/issues/1677)). Without it a
    #: landing showing 5 rows beginning "100 Percent Future Fund" reads as a shortlist of
    #: the newest or the biggest, which is a claim these rows do not make: over 1,200
    #: filers share the period end of 20 July 2026, so the list is one enormous tie
    #: broken alphabetically. ``None`` whenever the state is not ``reported``, never 0.
    total: Optional[int]
    #: The newest period any filing here covers, and how many filings cover it -- the 2
    #: served together as one block, deliberately, because a count of filings is
    #: meaningless without the period it counts them for
    #: (``.claude/rules/grounded-answers.md`` rule 12: every total states the period it
    #: covers). This is the number the landing's "N committees filed for this period"
    #: sentence needs, and ``total`` is **not** it: measured on production 20 Aug 2026,
    #: 1,203 filings carry the newest period end of 20 Jul 2026 while ``total`` counts
    #: all 33,612 ended filed reports we hold, so printing ``total`` in that sentence
    #: would overstate one period 28-fold. Both are honest; they answer different
    #: questions, and they are named apart so neither can wear the other's label.
    #: ``None`` for all 3 whenever the state is not ``reported``, never 0.
    #:
    #: **Two counts of the same period, because the sentence says committees and the
    #: rows are filings.** A committee can appear on 2 rows for one period end by filing
    #: 2 different reports that both close that day, and then a count of documents is
    #: larger than a count of committees while looking exactly like it. Amendments are
    #: **not** how that happens: the loader folds a report's whole amendment list onto
    #: its single catalogue row as ``amendment_count`` and ``effective_amendment_index``
    #: (``alethical/pipeline/campaign_finance_filings.py``), so an amended report is one
    #: row however many times it was amended.
    #:
    #: Measured on production 20 Aug 2026, and it is a fact about the data rather than a
    #: rule: the 2 are **identical on every period sampled** -- 1,203 of each on the
    #: newest period end of 20 Jul 2026, and no divergence in 3,000 filings across the
    #: 25 next-newest periods. They are still served apart, because "identical today" is
    #: not "cannot differ", and the page's sentence names committees.
    newest_period_end: Optional[date]
    newest_period_filing_count: Optional[int]
    newest_period_committee_count: Optional[int]
    as_of: Optional[date]
    snapshot_id: Optional[UUID]
    reason: Optional[str]


def _as_utc(value: Optional[datetime]) -> Optional[datetime]:
    """Normalize a stored instant to UTC before anything reads a day off it.

    Not housekeeping. Postgres hands a ``timestamptz`` back in the *session's* timezone,
    so the same instant arrives as ``06:40+00:00`` or ``02:40-04:00`` depending on the
    connection -- and a page printing the second one as "files last copied" can name the
    wrong day for any run completed in the small hours. The download release already
    normalizes for exactly this reason (``Release.fetched_at`` in
    ``alethical/pipeline/campaign_finance_reader.py``, found by the #1332 session), and
    every date this module serves is a date a reader sees. Caught here by
    ``test_each_copy_of_the_data_carries_its_own_date``.
    """
    return value.astimezone(UTC) if value is not None else None


def _snapshot_date(snapshot) -> Optional[date]:
    """The day the report catalogue and totals were copied, as a calendar date.

    Read off ``fetch_completed_at``, the end of the run's fetch window rather than an
    instant, matching what ``cf_release`` serves for the downloads. In UTC, because the
    calendar day depends on the zone the instant is read in.
    """
    completed = _as_utc(getattr(snapshot, "fetch_completed_at", None))
    return completed.date() if completed is not None else None


def _register_completed_at(snapshot) -> Optional[datetime]:
    """Date the directory bytes were copied, including reuse in a newer filings run."""
    captured = (getattr(snapshot, "measurements", None) or {}).get(
        "directory_fetch_completed_at"
    )
    if captured is None:
        # Earlier snapshots copied the directory in the same fetch as their reports.
        return _as_utc(getattr(snapshot, "fetch_completed_at", None))
    try:
        return _as_utc(datetime.fromisoformat(captured))
    except (TypeError, ValueError):
        return None


def _register_date(snapshot) -> Optional[date]:
    completed = _register_completed_at(snapshot)
    return completed.date() if completed is not None else None


def register_summary(db: Session) -> RegisterSummary:
    """Count the register of filers, live, in total and per kind.

    One grouped count over ``cf_filer`` for the published snapshot. The lane card and its
    filters read this, so a filter cannot advertise a kind the register does not hold.

    Refuses rather than reporting 0 when the snapshot published filers and holds none
    now: those rows survive exactly one further publish, so an empty count on a
    populated snapshot means we are reading a set that has been replaced, and "the
    register is empty" is a claim about Minnesota we would be making about ourselves.
    """
    snapshot = live_filings_snapshot(db)
    if snapshot is None:
        return RegisterSummary(
            state=UNAVAILABLE,
            filer_count=None,
            by_kind=None,
            as_of=None,
            snapshot_id=None,
            reason=NO_FILINGS_SNAPSHOT,
        )
    # The current register only: a filer retained from an earlier snapshot after the
    # Board dropped it (D1, #2344) keeps its page and is not one of the "registered
    # filers" this count and the list beneath it describe.
    counted = db.execute(
        select(schema.CampaignFinanceFiler.kind, func.count())
        .where(
            schema.CampaignFinanceFiler.snapshot_id == snapshot.id,
            schema.CampaignFinanceFiler.retained_from_snapshot_id.is_(None),
        )
        .group_by(schema.CampaignFinanceFiler.kind)
    ).all()
    return _register_summary_from_counts(snapshot, counted)


def _register_summary_from_counts(snapshot, counted) -> RegisterSummary:
    """The current-register answer, shared with the directory's wider count read."""
    total = sum(count for _, count in counted)
    if total == 0 and (snapshot.filer_count or 0) > 0:
        return RegisterSummary(
            state=UNAVAILABLE,
            filer_count=None,
            by_kind=None,
            as_of=_register_date(snapshot),
            snapshot_id=snapshot.id,
            reason=ROWS_REPLACED,
        )
    by_kind = {kind.value: 0 for kind in schema.CampaignFinanceFilerKind}
    for kind, count in counted:
        # The driver hands back the enum member; a raw value would arrive as a string.
        by_kind[kind.value if hasattr(kind, "value") else str(kind)] = count
    return RegisterSummary(
        state=REPORTED,
        filer_count=total,
        by_kind=by_kind,
        as_of=_register_date(snapshot),
        snapshot_id=snapshot.id,
        reason=None,
    )


def _contests_stmt(snapshot_id: UUID) -> Select:
    """Count the distinct office-and-district pairs the register's candidates registered.

    Mirrors the grouping in ``campaign_finance_races.races`` clause for clause: candidate
    committees on the published snapshot that the register gives an office to, grouped by
    office and district. ``DISTINCT`` treats 2 NULL districts as one group, exactly as the
    race page's own grouping does for a statewide office, so the Governor's race is 1
    contest here as it is there.
    """
    filer = schema.CampaignFinanceFiler
    contests = (
        select(filer.office, filer.district)
        .where(
            filer.snapshot_id == snapshot_id,
            filer.kind == schema.CampaignFinanceFilerKind.candidate_committee,
            filer.office.is_not(None),
        )
        .distinct()
        .subquery()
    )
    return select(func.count()).select_from(contests)


def _contests_refusal(summary: RegisterSummary) -> Optional[ContestCount]:
    """The answer when the register itself could not be counted, or ``None`` to count.

    Refuses in the same 2 cases the register count refuses, with the register's own
    reason, because the contests are read off the same rows.
    """
    if summary.state == REPORTED:
        return None
    return ContestCount(
        state=summary.state,
        contest_count=None,
        as_of=summary.as_of,
        snapshot_id=summary.snapshot_id,
        reason=summary.reason,
    )


def contest_count(
    db: Session, *, summary: Optional[RegisterSummary] = None
) -> ContestCount:
    """Count the race page's contests, live, off the published register.

    ``summary`` is the register count a caller has already read, passed in rather than
    re-read: the ``/money`` landing counts the register for its own lane card and this
    read wants the same answer, so asking a second time is a second crossing of the
    distance to the database for a number already in hand
    ([#1966](https://github.com/alethical-org/alethical/issues/1966)). Read here when a
    caller has none, which keeps ``contest_count(db)`` answering on its own.
    """
    summary = register_summary(db) if summary is None else summary
    refusal = _contests_refusal(summary)
    if refusal is not None:
        return refusal
    count = db.scalar(_contests_stmt(summary.snapshot_id)) or 0
    return ContestCount(
        state=REPORTED,
        contest_count=count,
        as_of=summary.as_of,
        snapshot_id=summary.snapshot_id,
        reason=None,
    )


def _independent_expenditure_source(release, release_no_longer_held: bool):
    """The file to count rows in, or the answer that stands in place of counting.

    Exactly one of the 2 is ever set. ``release_no_longer_held`` is the caller saying the
    published release names a pruned snapshot (``ReleaseNoLongerHeld``), which is the same
    ``rows_replaced`` gap the register count reports rather than a count of 0.
    """
    if release_no_longer_held:
        return None, IndependentExpenditureRowCount(
            state=UNAVAILABLE, row_count=None, release_id=None, reason=ROWS_REPLACED
        )
    if release is None:
        return None, IndependentExpenditureRowCount(
            state=UNAVAILABLE,
            row_count=None,
            release_id=None,
            reason=NO_DOWNLOAD_RELEASE,
        )
    return release.file_for(Dataset.independent_expenditures), None


def _independent_expenditure_rows_stmt(source) -> Select:
    row = schema.CampaignFinanceIndependentExpenditureRow
    return select(func.count()).where(row.snapshot_id == source.snapshot_id)


def _independent_expenditure_answer(
    count: int, *, source, release
) -> IndependentExpenditureRowCount:
    """What a counted number means, once the rows have been counted.

    Refuses when the snapshot published rows and holds none now: those rows survive
    exactly one further publish, so an empty count against a populated snapshot means we
    are reading a replaced set.
    """
    if count == 0 and source.row_count > 0:
        return IndependentExpenditureRowCount(
            state=UNAVAILABLE,
            row_count=None,
            release_id=release.id,
            reason=ROWS_REPLACED,
        )
    return IndependentExpenditureRowCount(
        state=REPORTED, row_count=count, release_id=release.id, reason=None
    )


def independent_expenditure_row_count(
    db: Session, release, *, release_no_longer_held: bool = False
) -> IndependentExpenditureRowCount:
    """Count the independent-expenditures rows of the published release, live.

    ``release`` is the download release the caller already resolved, or ``None`` when
    nothing is published.
    """
    source, refusal = _independent_expenditure_source(release, release_no_longer_held)
    if refusal is not None:
        return refusal
    count = db.scalar(_independent_expenditure_rows_stmt(source)) or 0
    return _independent_expenditure_answer(count, source=source, release=release)


def contests_and_independent_expenditure_rows(
    db: Session,
    release,
    *,
    summary: RegisterSummary,
    release_no_longer_held: bool = False,
) -> tuple[ContestCount, IndependentExpenditureRowCount]:
    """The landing's last 2 counts, in one request instead of 2.

    Two counts of 2 unrelated populations -- the register's contests and the rows of the
    independent-expenditures download -- and they ride together only because one page
    needs both. Each is the same count it would be on its own, sent as its own column, so
    neither can be read off the other's rows.

    **Their 2 refusals stay separate and are settled before anything is counted**, which
    is what keeps this from averaging them: contests refuse when the register could not be
    counted, with the register's own reason, and the rows refuse when no download release
    is published or the one we resolved has been replaced. A half that has already refused
    contributes no column, and when both have refused nothing is sent at all.
    """
    contests_refusal = _contests_refusal(summary)
    source, rows_refusal = _independent_expenditure_source(
        release, release_no_longer_held
    )
    columns = []
    if contests_refusal is None:
        columns.append(_contests_stmt(summary.snapshot_id).scalar_subquery())
    if rows_refusal is None:
        columns.append(_independent_expenditure_rows_stmt(source).scalar_subquery())
    counted = list(db.execute(select(*columns)).one()) if columns else []
    if contests_refusal is not None:
        contests = contests_refusal
    else:
        contests = ContestCount(
            state=REPORTED,
            contest_count=counted.pop(0) or 0,
            as_of=summary.as_of,
            snapshot_id=summary.snapshot_id,
            reason=None,
        )
    if rows_refusal is not None:
        rows = rows_refusal
    else:
        rows = _independent_expenditure_answer(
            counted.pop(0) or 0, source=source, release=release
        )
    return contests, rows


#: The register is held and this number is on none of its 3 lists. A fact about our
#: copy of the Board's register, never "no such committee": the number may be newer
#: than our copy, or mistyped by a digit.
NOT_REGISTERED = "not_registered"


@dataclass(frozen=True)
class RegisterEntry:
    """One filer as the Board's registered-filer directory lists them, or why not.

    What a committee page's header reads: the register's own kind (its verbatim label
    is the only kind a page may print -- data census
    [#1661](https://github.com/alethical-org/alethical/issues/1661)), the office and
    district a candidate registered for, and the termination date that makes a closed
    committee its own display state rather than an empty year
    (``docs/architecture/campaign-finance-system-design.md`` §7).

    ``party``, ``office`` and ``district`` are legitimately empty for party units and
    committees-or-funds -- the Board's own lists carry them only for candidates -- so
    their absence is never a gap to fill. ``termination_date`` empty on a listed filer
    means the Board lists the committee as open.

    ``retained`` is a filer the Board's current register no longer lists, kept from an
    earlier copy (D1 on #2344). Its ``copied_on`` is the day that earlier copy was read,
    and it is the date every figure on its page carries; ``as_of`` stays the current
    register's date, which is the day the register was seen not to list it. With no
    ``termination_date`` the page says the committee is no longer on the register as of
    ``as_of``, and nothing about why.
    """

    state: str
    kind: Optional[str]
    name: Optional[str]
    party: Optional[str]
    office: Optional[str]
    district: Optional[str]
    registration_date: Optional[date]
    termination_date: Optional[date]
    as_of: Optional[date]
    reason: Optional[str]
    retained: bool = False
    copied_on: Optional[date] = None


def register_entry(db: Session, registration_number: str) -> RegisterEntry:
    """Whether the Board's register we hold lists this number, and what it says.

    Three answers, each a different sentence on a page. ``reported`` -- the register
    lists it, fields attached. ``not_registered`` -- our copy of the register is held
    and does not carry this number, which is a fact about our copy rather than about
    the committee. ``unavailable`` -- we hold no register to ask (no snapshot, or its
    rows were replaced under this read), so nothing may be said either way.
    """
    snapshot = live_filings_snapshot(db)
    if snapshot is None:
        return RegisterEntry(
            state=UNAVAILABLE,
            kind=None,
            name=None,
            party=None,
            office=None,
            district=None,
            registration_date=None,
            termination_date=None,
            as_of=None,
            reason=NO_FILINGS_SNAPSHOT,
        )
    filer = db.execute(
        select(schema.CampaignFinanceFiler).where(
            schema.CampaignFinanceFiler.snapshot_id == snapshot.id,
            schema.CampaignFinanceFiler.registration_number == registration_number,
        )
    ).scalar_one_or_none()
    if filer is None:
        # Absence from a replaced set says nothing; absence from a populated register
        # is the real answer. Same guard as `register_summary`.
        held = db.scalar(
            select(schema.CampaignFinanceFiler.registration_number)
            .where(schema.CampaignFinanceFiler.snapshot_id == snapshot.id)
            .limit(1)
        )
        if held is None and (snapshot.filer_count or 0) > 0:
            return RegisterEntry(
                state=UNAVAILABLE,
                kind=None,
                name=None,
                party=None,
                office=None,
                district=None,
                registration_date=None,
                termination_date=None,
                as_of=_register_date(snapshot),
                reason=ROWS_REPLACED,
            )
        return RegisterEntry(
            state=NOT_REGISTERED,
            kind=None,
            name=None,
            party=None,
            office=None,
            district=None,
            registration_date=None,
            termination_date=None,
            as_of=_register_date(snapshot),
            reason=None,
        )
    kind = filer.kind
    return RegisterEntry(
        state=REPORTED,
        kind=kind.value if hasattr(kind, "value") else str(kind),
        name=filer.name,
        party=filer.party,
        office=filer.office,
        district=filer.district,
        registration_date=filer.registration_date,
        termination_date=filer.termination_date,
        as_of=_register_date(snapshot),
        reason=None,
        retained=filer.retained_from_snapshot_id is not None,
        copied_on=filer_copied_on(snapshot, filer),
    )


def filer_copied_at(snapshot, filer) -> Optional[datetime]:
    """The instant the Board answered about this filer.

    The filer's own ``captured_at`` when it carries one, else the snapshot's
    fetch-completion time, which is what every row written before that column existed
    means. For a retained filer this is the earlier copy's date, never today's.
    """
    captured = getattr(filer, "captured_at", None)
    return _as_utc(captured if captured is not None else snapshot.fetch_completed_at)


def filer_copied_on(snapshot, filer) -> Optional[date]:
    copied = filer_copied_at(snapshot, filer)
    return copied.date() if copied is not None else None


def name_contains(column, typed: str):
    """Match a filed name against exactly what somebody typed, and nothing else.

    Case-insensitive containment of the typed string. **No closest-spelling match, no
    did-you-mean, no similarity score, ever** -- and this is the one rule on this surface
    that is not a preference. 178 registered filer names sit a single character apart
    from another registered name, and every one of those pairs is a different
    organisation: the Green Party and the Republican Party of the same district are 2 of
    them. A helpful correction would hand a reader one organisation's money under
    another's name, silently, with nothing on screen to tell them
    ([#1661](https://github.com/alethical-org/alethical/issues/1661)).

    The typed string is escaped rather than passed through, so a reader typing ``%`` or
    ``_`` searches for that character instead of matching everything.
    """
    escaped = typed.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return column.ilike(f"%{escaped}%", escape="\\")


def exact_registration_number(typed: str) -> str | None:
    """The registration number a reader typed whole, such as "19287" or "#19287".

    Only an exact number names a committee: a partial number or any other text returns
    ``None``, so "1928" never offers committee 19287.
    """
    number = typed.strip().removeprefix("#")
    return number if number.isascii() and number.isdigit() else None


def name_words_contain(column, typed: str):
    """Literal name words in any order, for Alethical.AI discovery's direct ranking."""
    if any(char in typed for char in "%_\\"):
        return name_contains(column, typed)
    words = re.findall(r"[^\W_]+", typed.casefold())
    return (
        and_(*(name_contains(column, word) for word in words))
        if words
        else name_contains(column, typed)
    )


#: The 6 codes that name a **finer kind of committee or fund** than the register's own 3
#: lists can. These are the codes that make a ballot-question committee knowable at all.
FINER_KIND_SUB_TYPES = frozenset({"PC", "PF", "IEC", "IEF", "BC", "BF"})

#: The 2 codes that name **which layer of a party organisation a party unit is**, and the
#: only 2 of the Board's 7 layers that exist as data anywhere
#: ([#1661](https://github.com/alethical-org/alethical/issues/1661) §2). `CAU` is a
#: legislative caucus and `SPU` is a state party committee.
#:
#: **What establishes those 2 readings is the whole population, not a sample.** Measured
#: on the live release and register, 26 Aug 2026: every one of the 4 `CAU` filers is one
#: of Minnesota's 4 legislative caucuses (20006 DFL House Caucus, 20011 DFL Senate
#: Caucus, 20010 HRCC, 20013 Senate Victory Fund), and every one of the 6 `SPU` filers is
#: a party's own state committee (20003 MN DFL State Central Committee, 20008 Republican
#: Party of Minn, 40858 Libertarian Party of Minn, 20905 Legal Marijuana Now Party, 20839
#: Grassroots-Legalize Cannabis Party, 20711 Forward Independence). 4 of 4 and 6 of 6,
#: with nothing left over to be wrong about.
#:
#: **And neither code can land on anything that is not a party unit.** Across the whole
#: live release, 0 of the 1,304 registered candidate committees and committees-or-funds
#: carry either code, and 0 registration numbers absent from the register carry either
#: one -- so serving these cannot relabel a committee as party machinery.
PARTY_LAYER_SUB_TYPES = frozenset({"CAU", "SPU"})

#: Every code anything may act on. `PCN`, `PFN` and `BCN` also appear and are
#: **documented nowhere** -- not by the Board, whose data-downloads page publishes no
#: legend and whose handbooks do not name them, and not by us (#1661). They are dropped
#: here rather than served, because a code reaching a surface is a code somebody
#: eventually expands, and there is no expansion to give: their behaviour establishes
#: only that they are general-purpose rather than independent-expenditure.
DOCUMENTED_SUB_TYPES = FINER_KIND_SUB_TYPES | PARTY_LAYER_SUB_TYPES


def sub_types_for(db: Session, release, registration_numbers) -> dict[str, str]:
    """The Board's sub-type code for each of these filers, where a money row carries one.

    **The register itself distinguishes 3 kinds and this is the only finer signal there
    is.** Independent-expenditure committees, ballot-question committees and political
    funds all arrive on one register list carrying no type marker at all (§9.7), so a
    ballot-question filer is knowable only from the code its own money rows carry. On the
    live release 493 of the 526 registered committees and funds carry one; the other 33
    have no money row anywhere, which is ordinary for a newly registered filer (#1661).

    **The same column is also the only place a party unit's layer exists**, and it names
    2 of the Board's 7 layers: `CAU` a legislative caucus, `SPU` a state party committee,
    on 10 of the 299 registered party units. The remaining 289 are not a hole in our copy
    and not a filer that has yet to file -- 285 of them have money rows in the live
    release and the Board leaves this column **blank on all 66,486 of those rows**, and
    the last 4 have no money row at all. So for congressional-district, county,
    legislative-district, municipal and precinct party units the answer is that Minnesota
    publishes no layer, and the honest thing a page can print is the register's own word,
    "party unit".

    **A party unit's printed name is not a substitute, and the register itself is what
    disproves it.** 21 registered filers are named exactly `Nth Congressional District
    <party>`, and **3 of those 21 are not party units** -- 20733 and 20726, the Green
    Party's 4th and 5th district organisations, and 41427, all 3 registered as political
    committees or funds. A layer read off a name would therefore publish our reading of
    an organisation in the Board's voice, and would already be wrong about 3 named
    political organisations. Nothing here derives a layer from a name
    (``.claude/rules/grounded-answers.md`` rule 3).

    **The code is returned, never a label.** The vocabulary a reader sees is owned in one
    place -- ``committeeEyebrow`` in ``apps/frontend/src/lib/committeeMoney.ts``, which
    the committee page already ships -- so the list and the committee page cannot print
    2 different kinds for the same filer. A second expansion written here would be that
    divergence rather than a guard against it, and it would start out disagreeing: that
    function deliberately expands ``BC`` and ``BF`` only, leaving the rest at the
    register's own wording, on the ground that any further expansion would be ours rather
    than the register's.

    Read in the same preference order as ``committee_finance.find_committee``, so 2
    surfaces asking the same question of the same filer get the same answer:
    expenditures, then contributions, then independent expenditures. Order matters only
    in theory -- 0 registration numbers carry 2 different sub-type codes, re-checked
    across all 3 files and every filer on the live release rather than the expenditure
    file alone -- and it is fixed anyway rather than left to whichever query returns
    first.

    **All 3 files are asked in one request, and the preference decides the answer here
    rather than in the order the questions were asked.** Each file's rows come back
    carrying the file's own rank, and the lowest rank wins per filer, which is the same
    answer asking them one after another gave and costs 1 crossing of the distance to the
    database instead of 3 ([#1966](https://github.com/alethical-org/alethical/issues/1966)).

    Scoped to the page's own filers, so the cost is a lookup for 25 rows rather than a
    scan that grows with the register. ``{}`` when no release is held: the sub-type is a
    label on top of the register rather than the register itself, so its absence leaves
    every row at its register kind instead of emptying the list.
    """
    numbers = tuple(registration_numbers)
    if not numbers or release is None:
        return {}
    rows = db.execute(_filed_type_rows(release, numbers)).all()
    found: dict[str, str] = {}
    for registration_number, sub_type, _preference in sorted(
        rows, key=lambda row: (row[2], row[1])
    ):
        found.setdefault(registration_number, sub_type)
    return found


def _filed_type_sources():
    expenditure = schema.CampaignFinanceExpenditureRow
    contribution = schema.CampaignFinanceContributionRow
    independent = schema.CampaignFinanceIndependentExpenditureRow
    return (
        (
            Dataset.expenditures,
            expenditure,
            expenditure.committee_reg_num,
            expenditure.entity_sub_type,
        ),
        (
            Dataset.contributions,
            contribution,
            contribution.recipient_reg_num,
            contribution.recipient_subtype,
        ),
        (
            Dataset.independent_expenditures,
            independent,
            independent.spender_reg_num,
            independent.spender_sub_type,
        ),
    )


def _registered_sub_type(release, filer):
    """Look up this registration in source order, stopping at its first documented code."""
    return func.coalesce(
        *(
            select(func.min(code))
            .where(
                model.snapshot_id == release.file_for(dataset).snapshot_id,
                registration == filer.c.registration_number,
                code.in_(DOCUMENTED_SUB_TYPES),
            )
            .correlate(filer)
            .scalar_subquery()
            for dataset, model, registration, code in _filed_type_sources()
        )
    )


def _filed_type_rows(release, numbers=None):
    return union_all(
        *(
            select(
                key_column.label("registration_number"),
                sub_type_column.label("sub_type"),
                literal(rank).label("preference"),
            )
            .where(
                model.snapshot_id == release.file_for(dataset).snapshot_id,
                *([key_column.in_(numbers)] if numbers is not None else []),
                sub_type_column.in_(DOCUMENTED_SUB_TYPES),
            )
            .distinct()
            for rank, (dataset, model, key_column, sub_type_column) in enumerate(
                _filed_type_sources()
            )
        )
    )


def committees(
    db: Session,
    *,
    limit: int,
    offset: int,
    kind: Optional[str] = None,
    query: Optional[str] = None,
    release=None,
    sort: CommitteeSort = SORT_BY_NAME,
    status: RegistrationStatus | None = None,
    search_registration: bool = False,
    party: str | None = None,
    name_match=None,
    filed_type: str | None = None,
    earlier_names: bool = False,
    prefer_direct: bool = False,
    exact_registration: bool = False,
) -> CommitteesPage:
    """One page of the register, ordered by the filed name, A to Z, unless ``sort`` says
    otherwise.

    **2 orders, both over the register's own columns, and never one over money.** Not a
    simplification to revisit: any order over money would compare filers who file to
    different calendars, and 2 periods on this register can end nearly 7 months apart
    (§7). ``name`` is the default and the order every caller that passes no ``sort`` has
    always received. ``registration`` is the Board's registration number in numeric
    order, so 9999 comes before 10000 although the column is text.

    **Each order is a total order, so paging through either one never repeats or skips a
    filer.** Names use registration number as a final key, including retained rows
    whose name can match another copy. A registration
    number is the table's key within a snapshot, so it is unique by construction; its
    numeric reading is the first key and the text itself is the second, which settles
    2 spellings of one number (``007`` and ``7``).

    **A number with anything but digits in it reads as no number and goes after every
    numeric one.** The loader keeps whatever the Board printed and checks only that it is
    not empty, so the column's type promises nothing. The live register read on 28 Oct
    2026 held 1,607 numbers, every one 5 digits with no leading zero: the guard is not an
    observation of today's data.

    ``kind`` filters to one of the Board's 3 register kinds. There are only 3, and that
    is the source's shape rather than something our loader dropped: independent-
    expenditure committees, ballot-question committees and political funds all arrive on
    a single list carrying no type marker (§9.7). A caller must not offer a finer filter.

    ``query`` is the screen's "find a committee by name" box. The public default
    uses ``name_contains``. Alethical.AI may pass its discovery predicate; identifiers,
    filters and selected sort still apply to each separate registered committee.
    Only search suggestions set ``prefer_direct``; directory sorts remain absolute.

    Refuses rather than reporting an empty register when the snapshot published filers
    and holds none now, the same reasoning as ``register_summary``: those rows survive
    exactly one further publish, so an empty read on a populated snapshot means we are
    looking at a set that has been replaced, and "Minnesota registers nobody" is a claim
    about the state we would be making about ourselves.
    """
    ordered_by = (
        ORDERED_BY_REGISTRATION_NUMBER
        if sort == SORT_BY_REGISTRATION
        else ORDERED_BY_NAME
    )
    snapshot = live_filings_snapshot(db)
    if snapshot is None:
        return CommitteesPage(
            state=UNAVAILABLE,
            ordered_by=ordered_by,
            committees=(),
            limit=limit,
            offset=offset,
            has_more=False,
            total=None,
            register_total=None,
            by_kind=None,
            as_of=None,
            snapshot_id=None,
            release_id=None,
            reason=NO_FILINGS_SNAPSHOT,
            candidate_parties=None,
            held_by_kind=None,
            held_register_total=None,
        )
    filer = schema.CampaignFinanceFiler
    # One grouped read supplies current-only totals, full-directory counts and
    # source-held candidate parties without another register query per request.
    retained = filer.retained_from_snapshot_id.is_not(None)
    held_groups = db.execute(
        select(filer.kind, filer.party, retained, func.count())
        .where(filer.snapshot_id == snapshot.id)
        .group_by(filer.kind, filer.party, retained)
    ).all()
    current_counts = {kind: 0 for kind in schema.CampaignFinanceFilerKind}
    held_by_kind = {kind.value: 0 for kind in schema.CampaignFinanceFilerKind}
    for held_kind, _, is_retained, count in held_groups:
        held_by_kind[held_kind.value] += count
        if not is_retained:
            current_counts[held_kind] += count
    summary = _register_summary_from_counts(snapshot, current_counts.items())
    if summary.state != REPORTED:
        # The register itself could not be counted, so a page of it would be a slice of
        # a set we just refused to describe. Carries the summary's own reason rather
        # than a second one, so a caller sees one explanation for both.
        return CommitteesPage(
            state=summary.state,
            ordered_by=ordered_by,
            committees=(),
            limit=limit,
            offset=offset,
            has_more=False,
            total=None,
            register_total=None,
            by_kind=None,
            as_of=summary.as_of,
            snapshot_id=summary.snapshot_id,
            release_id=None,
            reason=summary.reason,
            candidate_parties=None,
            held_by_kind=None,
            held_register_total=None,
        )
    # Keep exact filed strings, including case and surrounding spaces. Options
    # describe all held candidates, independent of the selected filters or page.
    candidate_parties = tuple(
        sorted(
            {
                held_party
                for held_kind, held_party, _, _ in held_groups
                if held_kind == schema.CampaignFinanceFilerKind.candidate_committee
                and held_party is not None
                and held_party != ""
            }
        )
    )
    # Keep the existing default population. Explicit retained/all filters expose
    # older copies without changing the current-register headline and kind counts.
    filters = [filer.snapshot_id == snapshot.id]
    if status == "not_listed":
        filters.append(filer.retained_from_snapshot_id.is_not(None))
    elif status != "all":
        filters.append(filer.retained_from_snapshot_id.is_(None))
        if status == "open":
            filters.append(filer.termination_date.is_(None))
        elif status == "terminated":
            filters.append(filer.termination_date.is_not(None))
    if kind is not None:
        filters.append(filer.kind == schema.CampaignFinanceFilerKind(kind))
    if kind == "candidate_committee" and party is not None:
        filters.append(filer.party == party)
    earlier_matches = None
    matched_earlier_name = literal(None)
    if query:
        match = name_match or name_contains
        named = match(filer.name, query)
        if earlier_names:
            prior = aliased(schema.CampaignFinanceFiler)
            version = schema.CampaignFinanceFilingSnapshot
            # Latest matching earlier spelling per registration. Resolve the list
            # once so the result and the displayed name use the same held row.
            earlier_matches = (
                select(prior.registration_number, prior.name)
                .select_from(prior)
                .join(version, version.id == prior.snapshot_id)
                .join(filer, filer.registration_number == prior.registration_number)
                .where(
                    *filters,
                    prior.name != filer.name,
                    version.status == schema.CampaignFinanceSnapshotStatus.loaded,
                    version.fetch_completed_at < snapshot.fetch_completed_at,
                    match(prior.name, query),
                )
                .distinct(prior.registration_number)
                .order_by(
                    prior.registration_number,
                    version.fetch_completed_at.desc(),
                    prior.name,
                )
                .subquery()
            )
            matched_earlier_name = earlier_matches.c.name
            named = or_(named, matched_earlier_name.is_not(None))
        number = exact_registration_number(query) if exact_registration else None
        if search_registration:
            named = or_(named, name_contains(filer.registration_number, query))
        elif number is not None:
            named = or_(named, filer.registration_number == number)
        filters.append(named)
    matching_filers = select(
        filer.registration_number,
        filer.name,
        filer.kind,
        filer.office,
        filer.district,
        filer.termination_date,
        filer.registration_date,
        filer.party,
        filer.retained_from_snapshot_id,
        filer.captured_at,
        matched_earlier_name.label("matched_earlier_name"),
    ).where(*filters)
    if earlier_matches is not None:
        matching_filers = matching_filers.select_from(filer).outerjoin(
            earlier_matches,
            earlier_matches.c.registration_number == filer.registration_number,
        )
    if filed_type:
        if release is None:
            matching_filers = matching_filers.where(literal(False))
        else:
            numbers = None
            if query:
                # Match names (including earlier names) once, then use those same
                # registrations for both the directory and its three money sources.
                eligible = matching_filers.cte("matching_filers")
                filer = eligible.c
                numbers = select(filer.registration_number)
                matching_filers = select(eligible)
            rows_by_type = _filed_type_rows(release, numbers).subquery()
            by_registration = (
                select(rows_by_type.c.registration_number, rows_by_type.c.sub_type)
                .distinct(rows_by_type.c.registration_number)
                .order_by(
                    rows_by_type.c.registration_number,
                    rows_by_type.c.preference,
                    rows_by_type.c.sub_type,
                )
                .subquery()
            )
            # Test membership as a boolean so PostgreSQL builds the matching set
            # once. Joining on its estimate of one matching type repeatedly scans the
            # register for broad searches (millions of name checks for 2,000 filers).
            matching_types = select(by_registration.c.registration_number).where(
                by_registration.c.sub_type == filed_type
            )
            matching_filers = matching_filers.where(
                filer.registration_number.in_(matching_types).is_(True)
            )
    page_stmt = (
        matching_filers.add_columns(
            # How many filers the filter matched, counted over the whole filtered set
            # before the page was cut out of it, so "showing 8 of 778" rides back with
            # the 8 rather than costing a second crossing of the distance to the database
            # ([#1966](https://github.com/alethical-org/alethical/issues/1966)). The same
            # shape ``paginated_scalars_with_total`` uses in
            # ``alethical/api/routers/public.py``, including its one caveat: a page with
            # no rows only needs a separate count when the offset skipped matches.
            func.count().over().label("matched_total"),
        )
        .order_by(*_committee_order(filer, sort, query if prefer_direct else None))
        .limit(limit + 1)
        .offset(offset)
        .subquery()
    )
    # Select the page first: calculating types before OFFSET would read the money
    # files for every skipped registration as well. A type filter already proved its value.
    sub_type = (
        _registered_sub_type(release, page_stmt)
        if release is not None and not filed_type
        else literal(filed_type)
    )
    rows = db.execute(
        select(page_stmt, sub_type.label("sub_type")).order_by(
            *_committee_order(page_stmt.c, sort, query if prefer_direct else None)
        )
    ).all()
    has_more = len(rows) > limit
    page = rows[:limit]
    total = rows[0].matched_total if rows else 0
    if not rows and offset:
        total = (
            db.scalar(select(func.count()).select_from(matching_filers.subquery())) or 0
        )
    return CommitteesPage(
        state=REPORTED,
        ordered_by=ordered_by,
        committees=tuple(_committee_row(row) for row in page),
        limit=limit,
        offset=offset,
        has_more=has_more,
        total=total,
        register_total=summary.filer_count,
        by_kind=summary.by_kind,
        as_of=summary.as_of,
        snapshot_id=summary.snapshot_id,
        release_id=getattr(release, "id", None),
        reason=None,
        candidate_parties=candidate_parties,
        held_by_kind=held_by_kind,
        held_register_total=sum(held_by_kind.values()),
    )


def _committee_order(
    filer, sort: CommitteeSort, preferred_name: str | None = None
) -> tuple:
    """The ``ORDER BY`` terms for one of the committees list's 2 orders."""
    direct = (
        (name_words_contain(filer.name, preferred_name).desc(),)
        if preferred_name
        else ()
    )
    number = exact_registration_number(preferred_name or "")
    if number is not None:
        direct = ((filer.registration_number == number).desc(), *direct)
    if sort == SORT_BY_REGISTRATION:
        number = filer.registration_number
        return (
            *direct,
            # Digits only, read as a number, so the text "9999" sorts below "10000".
            # The ``CASE`` keeps the cast from ever seeing a value with a letter in it,
            # and ``numeric`` rather than ``bigint`` because the column allows 20
            # characters, which overflows a 64-bit integer.
            case((number.regexp_match("^[0-9]+$"), cast(number, Numeric)))
            .asc()
            .nulls_last(),
            number.asc(),
        )
    return (*direct, filer.name.asc(), filer.registration_number.asc())


def _committee_row(row) -> CommitteeRow:
    (
        registration_number,
        name,
        kind,
        office,
        district,
        termination_date,
        registration_date,
        party,
        retained_from,
        captured_at,
    ) = row[:10]
    return CommitteeRow(
        registration_number=registration_number,
        name=name,
        kind=kind.value if hasattr(kind, "value") else str(kind),
        office=office,
        district=district,
        # Read off the date rather than stored separately, so the flag and the evidence
        # for it can never disagree.
        is_closed=termination_date is not None,
        termination_date=termination_date,
        registration_date=registration_date,
        party=party,
        registration_status=(
            "not_listed"
            if retained_from is not None
            else "terminated"
            if termination_date is not None
            else "open"
        ),
        retained=retained_from is not None,
        retained_from_snapshot_id=retained_from,
        captured_at=captured_at,
        sub_type=row.sub_type,
        matched_earlier_name=row[10],
    )


def _sitting_members_stmt(session_id) -> Select:
    """The sitting members, filtered exactly as the legislator directory filters them.

    Mirrors ``legislator_directory_stmt`` (``alethical/db/models.py``) clause for clause,
    including its exclusion of the placeholder ``-unknown`` districts, so the lane's
    count and the directory it opens cannot describe different populations.

    ``session_id`` is the current session's id, either read already or as a subquery that
    reads it inside the same statement. Either way the clause is the same comparison, so
    the 2 callers cannot come to filter on different members.

    **Counted as people, once each.** The directory's own total counts rows of this join,
    which is the same number unless one member holds 2 current service periods in a
    single session -- the directory would list them twice and this counts them once. The
    lane says "members", so people is the honest unit.
    """
    return (
        select(schema.LegislatorServicePeriod.legislator_id)
        .join(
            schema.District,
            schema.District.id == schema.LegislatorServicePeriod.district_id,
        )
        .where(
            schema.LegislatorServicePeriod.session_id == session_id,
            schema.LegislatorServicePeriod.is_current.is_(True),
            schema.District.code.not_like("%-unknown"),
        )
        .distinct()
    )


def legislator_committee_confirmations(db: Session) -> ConfirmationState:
    """How many sitting members have a committee a person has confirmed is theirs.

    Both halves come from tables we own, so this answers with no reference to any
    snapshot: the sitting set from the current session's service periods, the confirmed
    links from ``legislator_campaign_committee``, whose rows exist only where a reviewer
    wrote one (``docs/architecture/campaign-finance-system-design.md`` §5, Identity).

    Rejections are stored in that same table and are deliberately not counted here: "we
    looked and it is not theirs" is not a confirmed link, and folding the 2 together
    would report review activity as progress.

    ``None`` for both counts when no session is current, because the confirmed count is
    only meaningful against the set it is out of, and a bare "0 confirmed" with no
    denominator invites a page to invent one.

    **All 4 answers arrive in one request**, because 4 of them cost 4 crossings of the
    distance between our server and our database and the work itself is trivial
    ([#1966](https://github.com/alethical-org/alethical/issues/1966)). The current session
    and the sitting set are named once each, as ``WITH`` blocks the 3 counts read, so the
    3 figures are counted over one set rather than over 3 reads that could land either
    side of a roster change. Whether a session is current is the session id coming back
    at all, which is what keeps "no session is current" a separate answer from "a session
    is current and nobody is sitting in it" -- both would count 0 members otherwise.
    """
    current_session = (
        select(schema.LegislativeSession.id)
        .where(schema.LegislativeSession.is_current.is_(True))
        # Exactly what reading the id on its own returned: the first row this filter
        # matches. A second session marked current would widen the sitting set without
        # it, which would be a different population from the one the directory lists.
        .limit(1)
        .cte("current_legislative_session")
    )
    session_id = select(current_session.c.id).scalar_subquery()
    sitting = _sitting_members_stmt(session_id).cte("sitting_members")
    confirmed = (
        select(
            schema.LegislatorCampaignCommittee.legislator_id,
            schema.LegislatorCampaignCommittee.reviewed_at,
        )
        .where(
            schema.LegislatorCampaignCommittee.decision
            == schema.CommitteeLinkReviewDecision.confirmed,
            schema.LegislatorCampaignCommittee.legislator_id.in_(
                select(sitting.c.legislator_id)
            ),
        )
        .cte("confirmed_committee_links")
    )
    found_session, sitting_count, confirmed_count, reviewed_at = db.execute(
        select(
            session_id.label("session_id"),
            select(func.count()).select_from(sitting).scalar_subquery(),
            select(
                func.count(func.distinct(confirmed.c.legislator_id))
            ).scalar_subquery(),
            select(func.max(confirmed.c.reviewed_at)).scalar_subquery(),
        )
    ).one()
    if found_session is None:
        return ConfirmationState(
            state=UNAVAILABLE,
            confirmed_member_count=None,
            sitting_member_count=None,
            newest_confirmation_at=None,
            reason=NO_CURRENT_SESSION,
        )
    sitting_count = sitting_count or 0
    confirmed_count = confirmed_count or 0
    newest = _as_utc(reviewed_at)
    return ConfirmationState(
        state=REPORTED,
        confirmed_member_count=confirmed_count,
        sitting_member_count=sitting_count,
        newest_confirmation_at=newest,
        reason=None,
    )


def freshness(db: Session, release) -> Freshness:
    """One date per copy of the data, each named for the copy it belongs to.

    ``release`` is the download release the caller already resolved, passed in rather
    than re-resolved: resolving it twice inside one request is how a response ends up
    describing 2 different releases (``committee_finance.pin_to_one_view``). ``None``
    means nothing is published, which is a fact about us.
    """
    snapshot = live_filings_snapshot(db)
    return Freshness(
        downloads_fetched_at=_as_utc(getattr(release, "fetched_at", None)),
        payment_copied_at=release.payment_copied_at if release else {},
        register_fetched_at=_register_completed_at(snapshot),
        release_id=getattr(release, "id", None),
    )


@dataclass(frozen=True)
class SitemapCommittee:
    """One committee whose own page is worth listing in the sitemap."""

    registration_number: str
    name: str


def committees_worth_indexing(db: Session) -> tuple[SitemapCommittee, ...]:
    """Every registered filer whose own page carries a filed record, A to Z by name.

    **Not the whole register.** A committee page is worth a sitemap entry when it has
    something on it: a report the Board's catalogue records as filed, or a year of
    reported figures we hold. A filer with neither draws its register row and its
    "no figures cover this year" state and nothing else, and Google's own guidance is
    that a page has to carry original information to be worth listing
    (``docs/architecture/page-metadata-for-search-and-sharing-decisions.md`` §20.5
    rule 4). Those pages still work, still say plainly what our records hold for them,
    and are still reachable from the register's own numbered pages -- they are simply
    not advertised.

    ``effective_amendment_index IS NOT NULL`` is what "filed" means, the same positive
    signal ``recent_filings`` reads: the catalogue lists a report from the moment its
    period opens, and every filed report carries at least ``['0']`` while an unfiled one
    carries none (design doc §9.6). Reported figures count on their own because a
    committee can carry a year of totals whose report rows predate the catalogue's
    amendment record.

    Returns an empty tuple when no filings snapshot is published, which a caller renders
    as "no committee sitemap today" rather than as an empty register.
    """
    snapshot = live_filings_snapshot(db)
    if snapshot is None:
        return ()
    filer = schema.CampaignFinanceFiler
    report = schema.CampaignFinanceFilingReport
    filing = schema.CampaignFinanceFiling
    filed_reports = select(report.registration_number).where(
        report.snapshot_id == snapshot.id,
        report.effective_amendment_index.is_not(None),
    )
    reported_years = select(filing.registration_number).where(
        filing.snapshot_id == snapshot.id
    )
    rows = db.execute(
        select(filer.registration_number, filer.name)
        .where(
            filer.snapshot_id == snapshot.id,
            filer.registration_number.in_(filed_reports.union(reported_years)),
        )
        .order_by(filer.name.asc(), filer.registration_number.asc())
    ).all()
    return tuple(
        SitemapCommittee(registration_number=registration_number, name=name)
        for registration_number, name in rows
    )


def _filed_date_order(report):
    """The ORDER BY that puts the newest arrival first without inventing an arrival.

    ``COALESCE(filed_date, cut_off_date)`` rather than ``filed_date DESC NULLS LAST``,
    and the difference is what a reader sees. Sinking every undated row below every dated
    one would drop a 2026 report whose document is an unreadable scan to the bottom of a
    feed of the newest filings, behind dated reports from 2023. Coalescing keeps it near
    where it belongs, because a report is always filed *after* its period closes, so the
    period end is *usually* the earliest the filing can have been. Not always: a terminating
    committee files its final report at termination, so 7 of the 3,735 dated reports on production
    are received before their period closes, every one a terminated filer (31 Aug 2026). That does
    not change what this ordering does — it is still the best available place for an undated row —
    only what may be asserted about it.

    This is a **ranking** fallback and never a displayed one: the served ``filed_date``
    stays NULL, so no row can print a period end as the day it was filed. That
    distinction is pinned by
    ``test_a_report_with_no_filed_date_is_never_dated_from_its_period_end``.
    """
    return func.coalesce(report.filed_date, report.cut_off_date).desc()


def _order_name(db: Session, report, filters, joined_to_filer) -> str:
    """Whether any row this page is drawn from carries a filing date.

    **The filer join is part of the filter, not decoration**, exactly as it is for the
    rows and for the count: it is what drops a report whose filer the register does not
    hold. Without it this could answer "some rows are dated" on the strength of a row the
    caller can never see, and the page would then print an arrival order over rows that
    have none. 0 report rows are in that state on the live snapshot (measured 31 Aug
    2026), so this is the shape being right rather than a fault being fixed — and it is
    what lets the served name be described as coming from the identical filter the rows
    use, which is the claim `backend-api-system-design.md` makes for it.
    """
    present = db.scalar(
        select(report.row_number)
        .join(*joined_to_filer)
        .where(*filters, report.filed_date.is_not(None))
        .limit(1)
    )
    return (
        ORDERED_BY_FILED_DATE_THEN_PERIOD_END
        if present is not None
        else ORDERED_BY_PERIOD_END
    )


def recent_filings(
    db: Session, *, limit: int, offset: int, as_of: Optional[date] = None
) -> FilingsPage:
    """The filed reports we hold with the latest periods, newest period end first.

    Three deliberate exclusions, each of which would otherwise put a false row on a
    landing page under a named politician's committee:

    * **Reports nobody has filed.** The catalogue lists a report when its period opens,
      so ``effective_amendment_index IS NULL`` -- no version history -- is what an
      unfiled report looks like (§9.6). Those are dropped. It also drops genuinely filed
      reports from 2002 to 2007, whose amendment record the catalogue does not serve;
      that is the safe direction on a feed of the newest filings, and rule 11 forbids
      claiming a list is complete in either case.
    * **Reports with no period end.** Nothing places them on a feed of the newest
      filings: a filing date is held for only a minority of reports (§9.4), so a row
      with neither cannot be ordered at all. The committee's own page lists them last
      rather than dropping them.
    * **A filer the register does not hold.** The name comes from ``cf_filer`` in the
      same snapshot, and a nameless row is not worth showing.
    * **Reports whose period has not ended yet.** Found on production the day this
      shipped: the 5 newest rows were 2026 year-end reports covering "1 Jan - 31 Dec
      2026", read on 19 August. They are real filings -- a terminating committee files its
      final report at termination rather than waiting for the period to close, and Paul
      Novotny's is the measured case (§9.8) -- and there were 7 of them against 1,261
      catalogued 2026 pre-primary reports. But a list of the newest filings whose top row
      covers 4 months of the future reads as an error or as a claim about money nobody has
      raised yet, and the ordering key is the whole reason: with no filing date, "newest"
      can only be the latest period, and a period that has not ended sorts above every
      period that has. So this list is the filings whose periods have **ended**, and the
      cutoff is served as ``periods_ended_on_or_before`` so a caller can see why the top
      row is not today's date.

    ``as_of`` is a parameter rather than a call to the clock inside the query, so a test
    fixes the day instead of racing it. It is a UTC date, matching how a snapshot's fetch
    window is stored.

    ``limit + 1`` is fetched to answer ``has_more`` without a second count, the same
    shape ``campaign_finance_payments`` uses.
    """
    as_of = as_of or _utc_today()
    snapshot = live_filings_snapshot(db)
    if snapshot is None:
        return FilingsPage(
            state=UNAVAILABLE,
            ordered_by=ORDERED_BY_PERIOD_END,
            periods_ended_on_or_before=as_of,
            filings=(),
            limit=limit,
            offset=offset,
            has_more=False,
            total=None,
            newest_period_end=None,
            newest_period_filing_count=None,
            newest_period_committee_count=None,
            as_of=None,
            snapshot_id=None,
            reason=NO_FILINGS_SNAPSHOT,
        )
    report = schema.CampaignFinanceFilingReport
    filer = schema.CampaignFinanceFiler
    # Built once and handed to both the rows and the count below, so the number a page
    # prints can never describe a different set from the rows under it (#1677). The join
    # is part of the filter, not decoration: it is what drops a report whose filer the
    # register does not hold.
    filed_and_ended = (
        report.snapshot_id == snapshot.id,
        # Not an optimization, and never remove it to widen the feed. An amendment
        # record is the Board's own positive signal that a report was FILED: every
        # filed report carries at least ['0'] and a report nobody has filed carries
        # none (`docs/architecture/campaign-finance-system-design.md` §9.6). The
        # catalogue is a schedule, so without this line the feed prints a report as
        # filed under a named politician's committee that has not filed it. §9.6 also
        # rules that this must be read from the version history and never inferred
        # from a failed document download, which is what this column stores.
        report.effective_amendment_index.is_not(None),
        report.cut_off_date.is_not(None),
        report.cut_off_date <= as_of,
    )
    joined_to_filer = (
        filer,
        (filer.snapshot_id == report.snapshot_id)
        & (filer.registration_number == report.registration_number),
    )
    # Everything this page needs about the set the rows came from, carried back on the
    # rows themselves ([#1966](https://github.com/alethical-org/alethical/issues/1966)).
    # Each is counted over the identical filter it was counted over before, and each is
    # its own column, so no figure is read off another's rows:
    #
    # * ``count(*) OVER ()`` is the filtered total, counted over the whole set before the
    #   page was cut out of it.
    # * ``bool_or(filed_date IS NOT NULL) OVER ()`` is the question ``_order_name`` asks:
    #   does any row in the filtered set carry a filing date.
    # * the joined ``newest_period`` block is the same grouped count, and it is joined
    #   rather than counted per row so it is computed once. It returns exactly 1 row
    #   whenever the filter matches anything, and no row when it matches nothing -- which
    #   is the case where this query returns nothing anyway.
    # * ``special_election_year`` asks per row exactly what
    #   ``_special_election_filer_years`` asks in a set: does this filer have a
    #   special-election report in this year.
    newest_period = (
        select(
            report.cut_off_date.label("period_end"),
            func.count().label("filing_count"),
            func.count(func.distinct(report.registration_number)).label(
                "committee_count"
            ),
        )
        .select_from(report)
        .join(*joined_to_filer)
        .where(*filed_and_ended)
        .group_by(report.cut_off_date)
        .order_by(report.cut_off_date.desc())
        .limit(1)
        .subquery("newest_period")
    )
    special = aliased(report)
    rows = db.execute(
        select(
            report.registration_number,
            report.filing_year,
            report.report_type,
            report.report_name,
            report.cut_off_date,
            report.special_election,
            report.effective_amendment_index,
            report.amendment_count,
            report.filed_date,
            filer.name,
            filer.kind,
            select(literal(1))
            .where(
                special.snapshot_id == snapshot.id,
                special.registration_number == report.registration_number,
                special.filing_year == report.filing_year,
                special.special_election.is_(True),
            )
            .exists()
            .label("special_election_year"),
            func.count().over().label("filtered_total"),
            func.bool_or(report.filed_date.is_not(None)).over().label("any_filed_date"),
            newest_period.c.period_end,
            newest_period.c.filing_count,
            newest_period.c.committee_count,
        )
        .join(*joined_to_filer)
        .join(newest_period, true())
        .where(*filed_and_ended)
        .order_by(
            _filed_date_order(report),
            filer.name.asc(),
            report.registration_number.asc(),
            report.row_number.asc(),
        )
        .limit(limit + 1)
        .offset(offset)
    ).all()
    if not rows and offset == 0 and (snapshot.report_count or 0) > 0:
        # An empty page has 2 causes and they are different facts: the snapshot's rows
        # have been replaced under this read, or every row it holds was filtered out by
        # the 4 exclusions above (a catalogue of nothing but unfiled, undated or
        # not-yet-ended reports).
        # Only the first is a refusal, so the rows are probed unfiltered rather than
        # inferred from the filtered count -- the same shape as
        # ``_refuse_if_rows_are_gone`` in the reader, and caught here by
        # ``test_a_report_with_no_period_end_is_left_out_rather_than_undated``.
        present = db.scalar(
            select(report.row_number).where(report.snapshot_id == snapshot.id).limit(1)
        )
        if present is None:
            return FilingsPage(
                state=UNAVAILABLE,
                ordered_by=ORDERED_BY_PERIOD_END,
                periods_ended_on_or_before=as_of,
                filings=(),
                limit=limit,
                offset=offset,
                has_more=False,
                total=None,
                newest_period_end=None,
                newest_period_filing_count=None,
                newest_period_committee_count=None,
                as_of=_snapshot_date(snapshot),
                snapshot_id=snapshot.id,
                reason=ROWS_REPLACED,
            )
    has_more = len(rows) > limit
    page = rows[:limit]
    filings = tuple(
        _filing_row(row[:11], special_election_year=row.special_election_year)
        for row in page
    )
    if rows:
        carrier = rows[0]
        total = carrier.filtered_total
        ordered_by = (
            ORDERED_BY_FILED_DATE_THEN_PERIOD_END
            if carrier.any_filed_date
            else ORDERED_BY_PERIOD_END
        )
        newest = (carrier.period_end, carrier.filing_count, carrier.committee_count)
    else:
        # No row came back to carry them, which is an offset past the end of the set or a
        # filter that matched nothing. Rare, and each figure is then asked for on its own
        # rather than guessed at: a page past the end says nothing about how many rows the
        # set holds.
        total = (
            db.scalar(
                select(func.count())
                .select_from(report)
                .join(*joined_to_filer)
                .where(*filed_and_ended)
            )
            or 0
        )
        ordered_by = _order_name(db, report, filed_and_ended, joined_to_filer)
        newest = db.execute(
            select(
                report.cut_off_date,
                func.count(),
                func.count(func.distinct(report.registration_number)),
            )
            .select_from(report)
            .join(*joined_to_filer)
            .where(*filed_and_ended)
            .group_by(report.cut_off_date)
            .order_by(report.cut_off_date.desc())
            .limit(1)
        ).first()
    return FilingsPage(
        state=REPORTED,
        ordered_by=ordered_by,
        periods_ended_on_or_before=as_of,
        filings=filings,
        limit=limit,
        offset=offset,
        has_more=has_more,
        total=total,
        newest_period_end=newest[0] if newest else None,
        newest_period_filing_count=newest[1] if newest else None,
        newest_period_committee_count=newest[2] if newest else None,
        as_of=_snapshot_date(snapshot),
        snapshot_id=snapshot.id,
        reason=None,
    )


@dataclass(frozen=True)
class CommitteeFilingsPage:
    """One committee's filed reports, the whole history the catalogue records.

    The same row shape as the landing feed (``FilingRow``), because both lists make the
    same claims and must break in the same places. Two deliberate differences from
    ``FilingsPage``:

    * **No ended-periods cutoff.** A terminating committee files its final report at
      termination, before the period closes — filer 18472's 2026 year-end is a real,
      filed report read in August 2026 (§9.4's sixth filer) — and on the committee's own
      page that report is the newest thing it has filed, not noise at the top of a feed.
    * **A filed report with no period end is listed, last, rather than dropped.** The
      landing drops it because a "newest" feed cannot place it; a committee's own history
      leaving it out would hide a real filing. The row then carries no period line
      (0 such rows in the live snapshot, measured 19 Aug 2026 — this is the safe shape,
      not a live state).

    ``catalogued_without_record`` counts this filer's catalogue rows that carry no
    amendment record — either never filed (the catalogue is a schedule) or too old for
    the Board to serve a version history (ordinary before 2008, §9.6) — so the page can
    say the list's boundary out loud instead of implying it lists every report ever
    filed. ``None`` when the state is not ``reported``, never 0.
    """

    state: str
    ordered_by: str
    filings: tuple[FilingRow, ...]
    limit: int
    offset: int
    has_more: bool
    total: Optional[int]
    catalogued_without_record: Optional[int]
    as_of: Optional[date]
    snapshot_id: Optional[UUID]
    reason: Optional[str]


def committee_filings(
    db: Session, registration_number: str, *, limit: int, offset: int
) -> CommitteeFilingsPage:
    """Every report this committee is recorded as having filed, newest period first.

    The same honesty rules as ``recent_filings``, scoped to one filer:

    * **Only reports somebody actually filed.** The catalogue lists a report the moment
      its filing period opens, so rows with no amendment record are excluded (§9.6's
      rule: every filed report carries at least ``['0']``). They are counted in
      ``catalogued_without_record`` instead, because for pre-2008 rows the missing
      record means "the Board serves no history", not "never filed", and the page must
      not pretend the boundary away.
    * **Ordered newest arrival first, and it says which order that is.** A row sorts by
      its filing date where the Board's document states one and by its period end where
      it does not ([#1670](https://github.com/alethical-org/alethical/issues/1670)), so
      ``ordered_by`` is served and a caller may print "filed on" beside a row **only**
      where that row's own ``filed_date`` is populated. Most of a committee's history
      will carry none: the Board serves no document before 2023 for most reports (§9.4).
    * **A period start comes off a Board calendar or not at all**, and never for a
      filer-year that carries a special-election report, whose year does not open on
      1 January (§9.5).

    An empty page for a real committee is ``reported`` with 0 rows: the register lists
    filers whose catalogued reports all lack an amendment record (filer 18684 holds 7
    catalogued rows and 0 filed ones in the live snapshot), and that is a fact about the
    catalogue, not a fault of ours. ``unavailable`` is reserved for our own gaps: no
    filings snapshot loaded, or the snapshot's rows replaced under this read.
    """
    snapshot = live_filings_snapshot(db)
    if snapshot is None:
        return CommitteeFilingsPage(
            state=UNAVAILABLE,
            ordered_by=ORDERED_BY_PERIOD_END,
            filings=(),
            limit=limit,
            offset=offset,
            has_more=False,
            total=None,
            catalogued_without_record=None,
            as_of=None,
            snapshot_id=None,
            reason=NO_FILINGS_SNAPSHOT,
        )
    report = schema.CampaignFinanceFilingReport
    filer = schema.CampaignFinanceFiler
    filed_for_this_committee = (
        report.snapshot_id == snapshot.id,
        report.registration_number == registration_number,
        # The amendment-record rule, same as the landing feed: the Board's own positive
        # signal that a report was FILED (§9.6). Never inferred from a failed document
        # download, which is what this column stores.
        report.effective_amendment_index.is_not(None),
    )
    joined_to_filer = (
        filer,
        (filer.snapshot_id == report.snapshot_id)
        & (filer.registration_number == report.registration_number),
    )
    rows = db.execute(
        select(
            report.registration_number,
            report.filing_year,
            report.report_type,
            report.report_name,
            report.cut_off_date,
            report.special_election,
            report.effective_amendment_index,
            report.amendment_count,
            report.filed_date,
            filer.name,
            filer.kind,
        )
        .join(*joined_to_filer)
        .where(*filed_for_this_committee)
        .order_by(
            # A row with neither a filing date nor a period end sorts last rather than
            # being dropped: it is a real filing we simply cannot place, and its row
            # carries no period line.
            _filed_date_order(report).nulls_last(),
            report.filing_year.desc(),
            report.row_number.asc(),
        )
        .limit(limit + 1)
        .offset(offset)
    ).all()
    if not rows and offset == 0 and (snapshot.report_count or 0) > 0:
        # Empty has 2 causes and only one is a refusal: the snapshot's rows were
        # replaced under this read, or this committee genuinely has no filed report in
        # the catalogue. Probed unfiltered, the same shape as ``recent_filings``.
        present = db.scalar(
            select(report.row_number).where(report.snapshot_id == snapshot.id).limit(1)
        )
        if present is None:
            return CommitteeFilingsPage(
                state=UNAVAILABLE,
                ordered_by=ORDERED_BY_PERIOD_END,
                filings=(),
                limit=limit,
                offset=offset,
                has_more=False,
                total=None,
                catalogued_without_record=None,
                as_of=_snapshot_date(snapshot),
                snapshot_id=snapshot.id,
                reason=ROWS_REPLACED,
            )
    has_more = len(rows) > limit
    page = rows[:limit]
    special_years = _special_election_filer_years(
        db, snapshot.id, {registration_number}
    )
    filings = tuple(
        _filing_row(row, special_election_year=(row[0], row[1]) in special_years)
        for row in page
    )
    total = (
        db.scalar(
            select(func.count())
            .select_from(report)
            .join(*joined_to_filer)
            .where(*filed_for_this_committee)
        )
        or 0
    )
    ordered_by = _order_name(db, report, filed_for_this_committee, joined_to_filer)
    without_record = (
        db.scalar(
            select(func.count())
            .select_from(report)
            .where(
                report.snapshot_id == snapshot.id,
                report.registration_number == registration_number,
                report.effective_amendment_index.is_(None),
            )
        )
        or 0
    )
    return CommitteeFilingsPage(
        state=REPORTED,
        ordered_by=ordered_by,
        filings=filings,
        limit=limit,
        offset=offset,
        has_more=has_more,
        total=total,
        catalogued_without_record=without_record,
        as_of=_snapshot_date(snapshot),
        snapshot_id=snapshot.id,
        reason=None,
    )


def _special_election_filer_years(
    db: Session, snapshot_id: UUID, registrations: set[str]
) -> set[tuple[str, int]]:
    """Which filer-years on this page carry a special-election report.

    A candidate who ran in a special election files a whole second report series, and
    their regular report's period does not open on 1 January: filer 19223 reports from
    11 July 2025 (§9.5). So a printed calendar start is wrong for them, and this is what
    withholds it. Scoped to the page's own filers, so the cost does not grow with the
    catalogue.
    """
    if not registrations:
        return set()
    report = schema.CampaignFinanceFilingReport
    return {
        (registration, year)
        for registration, year in db.execute(
            select(report.registration_number, report.filing_year)
            .where(
                report.snapshot_id == snapshot_id,
                report.registration_number.in_(registrations),
                report.special_election.is_(True),
            )
            .distinct()
        ).all()
    }


def _filing_row(row, *, special_election_year: bool) -> FilingRow:
    """One served row, with its period start withheld where the year is not a plain one.

    ``special_election_year`` is "this filer filed a special-election report in this
    row's year", which the landing feed answers per row inside its own read and a
    committee's own page answers for its 1 filer in a set
    (``_special_election_filer_years``). Both ask the identical question of the identical
    rows; only where the asking happens differs.
    """
    (
        registration_number,
        filing_year,
        report_type,
        report_name,
        cut_off_date,
        special_election,
        effective_amendment_index,
        amendment_count,
        filed_date,
        filer_name,
        filer_kind,
    ) = row
    start = None
    if not special_election_year:
        start = printed_period_start_for_end(cut_off_date)
    return FilingRow(
        registration_number=registration_number,
        filer_name=filer_name,
        filer_kind=filer_kind.value
        if hasattr(filer_kind, "value")
        else str(filer_kind),
        report_name=report_name or "",
        report_type=report_type,
        filing_year=filing_year,
        period_end=cut_off_date,
        period_start=start,
        period_start_source=BOARD_CALENDAR if start is not None else None,
        # Passed straight through, never defaulted. `or cut_off_date` here is the one
        # line that would turn this whole module into a liar (#1670).
        filed_date=filed_date,
        special_election=special_election,
        amendment_count=amendment_count,
        effective_amendment_index=effective_amendment_index,
    )


def report_corrections(
    db: Session, registration_number: str, year: int
) -> Optional[int]:
    """How many times this committee-year's report has been corrected after filing.

    The Board's catalogue keeps a version history per report, and
    ``effective_amendment_index`` is the version that counts: ``0`` is the report as
    first filed, ``1`` and above mean the committee filed it again with different
    figures. This returns the highest index across the year's reports, because a
    Minnesota report restates the whole year, so the year's latest version is the
    year's figures.

    Three answers and they are not interchangeable:

    * A number **above 0** -- the committee corrected itself, and any figure of ours
      that predates the correction is a figure of the superseded version.
    * ``0`` -- every report of this year is still on its first version, so a
      disagreement between 2 of our figures cannot be blamed on a correction.
    * ``None`` -- we hold no version history for this committee-year at all: no
      filings snapshot, no catalogued report, or a report nobody has filed yet (the
      catalogue lists a report when its period opens, and an unfiled one carries no
      version history at all, §9.6). Never read as "never corrected": a count we
      cannot compute is absent, never 0
      (``.claude/rules/grounded-answers.md`` rule 12).

    Measured on the live catalogue, 19 Aug 2026: of 15,988 committee-years, 5,402
    carry a correction, 8,898 are still on their first version, and 1,688 carry no
    version history. So this separates a third of the population rather than being
    true of everything.
    """
    # The same catalogue read the filing schedule makes for this committee-year, so
    # inside a pinned request whichever asks second costs no trip
    # (``catalogued_reports_for``). The highest index across the year's reports, and
    # ``None`` when no report carries one, exactly as ``max`` over the rows would be.
    reports = catalogued_reports_for(db, [registration_number], [year]).get(
        (registration_number, year)
    )
    if not reports:
        return None
    indexes = [
        report.effective_amendment_index
        for report in reports
        if report.effective_amendment_index is not None
    ]
    return max(indexes) if indexes else None
