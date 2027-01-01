"""Fetch the Board's own per-filer figures and its registered-filer directory (#1408).

Net: ask Minnesota what each committee itself reported, and keep the answer beside
the payments we already hold, so a page can show both numbers and say what the
difference between them is. Without this, the only totals we can print are the sums
of the payments the state happened to itemize, which understate every committee by
roughly 4 dollars in 10.

Why it is a second pipeline rather than more of ``campaign_finance.py``: that one
downloads 3 whole files and replaces 3 whole tables, and this one asks about one
filer at a time across ~1,600 filers. What they share is the shape of the promise —
a dated set that is checked before anything is published, published by replacing the
previous set entirely, and traceable back to the exact bytes the Board served.

Three routes, all undocumented, all answering **HTTP 200 to several kinds of
failure**. Measured 12 August 2026 unless stated:

1. **The registered-filer directory**, ``POST https://cfb.mn.gov/reports/api/``. One
   call per filer kind. Omit ``data[params][0]=all`` and it returns the JSON literal
   ``false``.
2. **A filer's report catalogue**, ``tabname=reports_data`` on the viewer endpoint.
   One call per filer, all years, whatever segment is asked for. This is where a
   period end (``CutOffDate``), the amendment list and the special-election flag come
   from.
3. **A filer's reported figures**, ``tabname=financial`` on the same endpoint. Money
   inside an HTML table inside JSON.

**Six ways these routes fail while answering 200**, each measured and each guarded
here rather than trusted:

* A GET with the same parameters returns ``{"tabcontent": "<p>No information found
  for </p>"}``.
* Omitting the ``year_data`` pair returns ``Data not available for `` with no year.
* A filer id nobody registered returns ``Data not available for <year>`` per year and
  no table at all.
* **The wrong viewer for the filer's kind returns exactly that same empty answer.**
  Filer 11880 is a candidate committee; asked through the party-unit or the
  committee-and-fund viewer it returns 200 with no table. This is why the filer's
  kind is read from the directory and never guessed, and why a missing block is
  corroborated against the catalogue before anyone writes "Not reported".
* **``year`` is ignored — the election segment decides which 2 years come back.**
  ``year=2025`` with the segment 2020–2021 returns 2021 and 2020, correctly labelled
  and not what was asked for. So the answer is checked against the years requested,
  never assumed from the request.
* A missing or wrongly-named cookie returns **403** with an Apache error page.
  ``Cookie: PHPSESSID=`` with an empty value is accepted; ``Cookie: x=y`` is not. The
  value is never checked, which is an observed effect and not a published contract.

**One call returns both years of the segment**, as 2 tables, so a filer costs 1
request per 2-year window rather than 2.

Design: ``docs/architecture/campaign-finance-system-design.md`` §9 (Filed reports:
where the official totals come from). Display rules that turn on these figures: §7
and ``.claude/rules/grounded-answers.md`` rule 12.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import html
import itertools
import json
import os
import re
import tempfile
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Iterable, Optional, Sequence

import requests
from sqlalchemy import and_, delete, func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, defer

from alethical.db import models as schema
from alethical.pipeline.raw_file_store import sha256_of_file

FilerKind = schema.CampaignFinanceFilerKind
SnapshotStatus = schema.CampaignFinanceSnapshotStatus
ReconcileOutcome = schema.CampaignFinanceReconcileOutcome

USER_AGENT = "Alethical Campaign Finance Filings/0.1 (+https://alethical.com)"
# Split into a base and 2 paths so a test can serve the same 3 routes over a real
# socket, which is how the download loader's landing page is already handled. Nothing
# in the run guesses an address: both paths are built from whichever base it is given.
BOARD_BASE_URL = "https://cfb.mn.gov"
FILER_DIRECTORY_PATH = "/reports/api/"
VIEWER_PATH = "/reports-and-data/viewers/campaign-finance/{viewer}/api"
# Empty on purpose. The server requires a cookie *named* PHPSESSID and never reads
# its value: an empty value answers 200 and `Cookie: x=y` answers 403. Sending a
# made-up value would look like a session we do not have.
SESSION_COOKIE = "PHPSESSID="
REQUEST_TIMEOUT_SECONDS = 60
FILING_BATCH_SIZE = 200
# The spacing used throughout #1337's investigation, which drew no refusal across
# roughly 1,200 requests in 2 hours. That is an observation about one day, not a rate
# limit the Board has told us, so it stays conservative rather than being tuned down.
REQUEST_SPACING_SECONDS = 0.25
# A server error or a rate limit: the Board answered, so 3 tries and then stop. The
# pause is 5 seconds, or what the Board's own Retry-After header asks for when it sends
# one, up to 2 minutes. An answer asking for longer than that is final for this run:
# honouring it means not asking again sooner, and the next day's run tries again (#2350).
MAX_ATTEMPTS = 3
RETRY_PAUSE_SECONDS = 5
MAX_RETRY_AFTER_SECONDS = 120
# A request that never left the machine: retried much longer, because a 48-minute run
# has to survive one network blip to be worth starting, and re-asking cannot duplicate
# anything. The pauses sum to about 2 minutes.
CONNECTION_RETRY_PAUSES = (5, 10, 20, 40, 60)
MAX_CONNECTION_ATTEMPTS = len(CONNECTION_RETRY_PAUSES) + 1

VIEWER_BY_KIND = {
    FilerKind.candidate_committee: "candidates",
    FilerKind.party_unit: "party-unit",
    FilerKind.political_committee_or_fund: "political-committee-fund",
}
DIRECTORY_ACTION_BY_KIND = {
    FilerKind.candidate_committee: "all-registered-candidates",
    FilerKind.party_unit: "all-registered-ptus",
    FilerKind.political_committee_or_fund: "all-registered-pcfs",
}
# The Board's lists of recently terminated registrations, same route and form as the
# directory. They are how a committee that has already left the current register gets a
# termination date it never carried while listed: Action 4 Liberty PAC (41173) left the
# register between our 12 Aug and 23 Sep 2026 copies and appears here with 19 Aug 2026
# (D1 on [#2344](https://github.com/alethical-org/alethical/issues/2344)). Reading them
# is best effort: the party-unit list errored on the Board's side on 23 Sep 2026, and a
# failed read costs a retained committee its date, never the run.
TERMINATIONS_ACTION_BY_KIND = {
    FilerKind.candidate_committee: "recent-candidate-terminations",
    FilerKind.party_unit: "recent-ptu-terminations",
    FilerKind.political_committee_or_fund: "recent-pcf-terminations",
}

TAG = re.compile(r"<[^>]+>")
TABLE_ROW = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S)
ROW_HEADER = re.compile(r"<th\b([^>]*)>(.*?)</th>", re.S)
ROW_VALUE = re.compile(r"<td\b([^>]*)>(.*?)</td>", re.S)
LEADING_YEAR = re.compile(r"^(\d{4})\b")
# "Data not available for 2025" and "No information found for Financial" are how this
# route says no, at HTTP 200. The year is captured because it says *which* year is
# missing, which is what separates "this filer filed nothing for 2024" from "this
# whole request was wrong".
NO_DATA_FOR = re.compile(r"(?:Data not available|No information found) for\s*(\d{4})?")
# `as of 12/31/2025`, and the date is not always 31 December -- one committee-year
# reads 11/16/2025 -- so 3 of the labels are matched on their stem and the served
# date is kept beside the stem rather than parsed out of it.
AS_OF_SUFFIX = re.compile(r"\s+as of\s+\d{1,2}/\d{1,2}/\d{4}\s*$")
MONEY = re.compile(r"^\(?-?\$-?([\d,]+(?:\.\d+)?)\)?$")
US_DATE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")

MAX_REPORTED_ERRORS = 8


# --- What a filer's figures look like ----------------------------------------
#
# The label sets below are a contract in code, and an unknown, missing or repeated
# label stops a release (§9.3). That only works if the sets are the real
# populations rather than a sample. PARTY_UNIT_LINES started from a 12-of-each-kind
# sample (design §9.9), then the first full production run measured every
# registered filer of every kind — 1,603 filers, zero unknown labels (issue #1408,
# 2026-08-12, docs/product-onboarding/data-ingestion-onboarding.md §H2) — and a
# later read of the current register — 299 party units and 529 committees or
# funds, 2026-08-25 (issue #1757) — found the same thing again.


@dataclass(frozen=True)
class Line:
    """One labelled line of a filer's reported figures.

    ``key`` is ours and never changes; ``stem`` is the Board's wording with any
    "as of <date>" suffix removed. ``money`` is false for the one line whose value
    is a date rather than an amount.
    """

    key: str
    stem: str
    money: bool = True
    dated: bool = False


_SHARED_OPENING = (
    Line("beginning_cash_balance", "Beginning cash balance", dated=True),
    Line("most_recent_report_through", "Most recent report through", money=False),
)
_SHARED_CLOSING = (
    Line("total_expenditures", "Total expenditures"),
    Line("ending_cash_balance", "Ending cash balance", dated=True),
    Line("unpaid_bills_and_loans", "Unpaid bills and loans", dated=True),
)

# A candidate committee reports its money in by contributor type, which is what makes
# the reconciliation in this module possible per schedule rather than in aggregate.
#
# **"Party unit contributions" is narrower than the line it labels, so never name a
# reader-facing figure after it.** The line totals the filed report's `Schedule A1 -
# PTY/TERM PCC`, whose printed heading is "Contributions from Political Party Units and
# Terminating Candidate Committees" -- so a candidate's own committee winding down and
# transferring its balance sits here, correctly, under a name covering half of it. All
# 580 stored candidate-committee reports that print the schedule print that heading, and
# on 65 of the 74 filer-years carrying candidate-committee cash and no party-unit cash
# this line equals the candidate-committee money to the cent (§9.1, #1836).
CANDIDATE_LINES = (
    *_SHARED_OPENING,
    Line("individuals_contributions", "Individuals contributions"),
    Line("lobbyist_contributions", "Lobbyist contributions"),
    Line("committee_fund_contributions", "Committee/fund contributions"),
    Line("party_unit_contributions", "Party unit contributions"),
    Line("other_contributions", "Other contributions"),
    Line("public_subsidy_payments", "Public subsidy payments"),
    Line("loans_payable_income", "Loans payable income"),
    Line("miscellaneous_income", "Miscellaneous income"),
    Line("total_receipts", "Total receipts"),
    Line("campaign_expenditures", "Campaign expenditures"),
    Line("noncampaign_disbursements", "Noncampaign disbursements"),
    Line("other_expenditures", "Other expenditures"),
    *_SHARED_CLOSING,
)

# A party unit and a committee or fund share one set, and it carries a single
# "Contributions received" line where a candidate carries 5. So for those kinds
# there is one number to agree on rather than 5, which still catches a broken
# parser but can no longer say which schedule broke (§9.4).
PARTY_UNIT_LINES = (
    *_SHARED_OPENING,
    Line("contributions_received", "Contributions received"),
    Line("loans_payable_income", "Loans payable income"),
    Line("miscellaneous_income", "Miscellaneous income"),
    Line("total_receipts", "Total receipts"),
    Line("general_expenditures", "General expenditures"),
    Line("contributions_to_candidate", "Contributions to candidate"),
    Line("approved_expenditures", "Approved expenditures"),
    Line("contributions_to_party_units", "Contributions to party units"),
    Line("contributions_to_committee_funds", "Contributions to committee / funds"),
    Line("independent_expenditure", "Independent expenditure"),
    Line("ballot_question_expenditure", "Ballot question expenditure"),
    *_SHARED_CLOSING,
)

LINES_BY_KIND: dict[FilerKind, tuple[Line, ...]] = {
    FilerKind.candidate_committee: CANDIDATE_LINES,
    FilerKind.party_unit: PARTY_UNIT_LINES,
    FilerKind.political_committee_or_fund: PARTY_UNIT_LINES,
}

# The lines that add up to the money a filer reported taking in from contributors,
# which is the figure our itemized rows are compared against. Deliberately not
# "total receipts": that also carries public subsidy, loan income and miscellaneous
# income, none of which is a contribution and none of which appears in the itemized
# contributions download.
CONTRIBUTION_LINE_KEYS: dict[FilerKind, tuple[str, ...]] = {
    FilerKind.candidate_committee: (
        "individuals_contributions",
        "lobbyist_contributions",
        "committee_fund_contributions",
        "party_unit_contributions",
        "other_contributions",
    ),
    FilerKind.party_unit: ("contributions_received",),
    FilerKind.political_committee_or_fund: ("contributions_received",),
}


class CampaignFinanceFilingsRefusal(RuntimeError):
    """Raised when the run must stop without publishing."""


# --- Reading a response -------------------------------------------------------


@dataclass
class YearFigures:
    """One year's block of figures for one filer, as the Board rendered it."""

    year: int
    heading: str
    reported_through: Optional[date] = None
    amounts: dict[str, Decimal] = field(default_factory=dict)
    served_labels: dict[str, str] = field(default_factory=dict)


@dataclass
class FinancialTab:
    years: dict[int, YearFigures] = field(default_factory=dict)
    unavailable_years: set[int] = field(default_factory=set)
    unavailable_without_year: bool = False
    errors: list[str] = field(default_factory=list)


def _clean(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(TAG.sub(" ", fragment))).strip()


def parse_money(value: str) -> Optional[Decimal]:
    """``$1,234.56`` to a Decimal, or None when it is not money at all.

    Kept strict on purpose. This route puts money in an HTML cell with no type of
    any kind, so the only thing standing between "$12,875.00" and a heading that
    happened to land in a value cell is that one of them parses and the other does
    not.
    """
    text_value = value.strip()
    match = MONEY.match(text_value)
    if match is None:
        return None
    try:
        amount = Decimal(match.group(1).replace(",", ""))
    except InvalidOperation:  # pragma: no cover - the pattern already bounds this
        return None
    # The digits group cannot contain a minus sign, so any minus anywhere in the
    # string is this value's sign, wherever the source chose to put it. Brackets are
    # the accountant's negative and mean the same thing.
    negative = text_value.startswith("(") or "-" in text_value
    return -amount if negative else amount


def parse_us_date(value: str) -> Optional[date]:
    match = US_DATE.match(value.strip())
    if match is None:
        return None
    month, day, year = (int(part) for part in match.groups())
    try:
        return date(year, month, day)
    except ValueError:
        return None


def parse_financial_tab(
    payload: Any, kind: FilerKind, requested_years: Sequence[int]
) -> FinancialTab:
    """Read one ``tabname=financial`` response, or say exactly why it cannot be read.

    Everything this function refuses is something the route answers 200 to, so its
    errors are the difference between a checked release and a plausible-looking
    wrong one. A response with the right shape but an unknown, missing or repeated
    label is an error here rather than a partially-read block, because a label we do
    not recognise may be the one carrying the money.
    """
    tab = FinancialTab()
    if not isinstance(payload, dict) or "tabcontent" not in payload:
        got = type(payload).__name__
        tab.errors.append(
            f"the response is not an object carrying tabcontent (got {got}: "
            f"{str(payload)[:80]!r})"
        )
        return tab
    markup = payload["tabcontent"]
    if not isinstance(markup, str):
        tab.errors.append(f"tabcontent is {type(markup).__name__}, not a string")
        return tab

    for match in NO_DATA_FOR.finditer(_clean(markup)):
        if match.group(1):
            tab.unavailable_years.add(int(match.group(1)))
        else:
            tab.unavailable_without_year = True

    expected = {line.stem: line for line in LINES_BY_KIND[kind]}
    for chunk in markup.split("<table")[1:]:
        chunk = chunk.split("</table>")[0]
        block, error = _parse_year_block(chunk, expected)
        if error is not None:
            tab.errors.append(error)
            continue
        if block.year in tab.years:
            tab.errors.append(f"{block.year} appears in more than one table")
            continue
        tab.years[block.year] = block

    for year in requested_years:
        if year in tab.years or year in tab.unavailable_years:
            continue
        tab.errors.append(
            f"{year} was requested and the response neither carries a block for it "
            "nor says data is unavailable for it"
        )
    for year in tab.years:
        if year not in requested_years:
            tab.errors.append(
                f"the response carries a block for {year}, which was not requested "
                f"(asked for {', '.join(str(item) for item in requested_years)})"
            )
    if tab.unavailable_without_year:
        tab.errors.append(
            "the response says data is unavailable without naming a year, which is "
            "how this route answers a request missing its year_data pair"
        )
    return tab


def _parse_year_block(
    chunk: str, expected: dict[str, Line]
) -> tuple[YearFigures, Optional[str]]:
    """One ``<table>`` of one year's figures.

    The markup is invalid and that is load-bearing to work around rather than to
    tidy: a spacer row is served as ``<td colspan="2"></th>``, a ``<td>`` closed by
    ``</th>``. Rows are therefore classified by whether they hold a header cell and
    a value cell at all, which leaves the spacer matching neither and skips it
    without a rule that names it.
    """
    heading = ""
    year: Optional[int] = None
    figures: dict[str, Decimal] = {}
    served: dict[str, str] = {}
    reported_through: Optional[date] = None
    seen: list[str] = []
    for row in TABLE_ROW.findall(chunk):
        headers = ROW_HEADER.findall(row)
        values = ROW_VALUE.findall(row)
        if len(headers) == 1 and not values:
            if year is not None:
                continue
            heading = _clean(headers[0][1])
            found = LEADING_YEAR.match(heading)
            if found is None:
                return YearFigures(0, heading), (
                    f"a table heading does not start with a 4-digit year: {heading!r}"
                )
            year = int(found.group(1))
            continue
        if not headers or not values:
            continue
        if len(headers) != 1 or len(values) != 1:
            return YearFigures(year or 0, heading), (
                f"a row in the {heading or 'unlabelled'} block carries "
                f"{len(headers)} header cells and {len(values)} value cells"
            )
        label = _clean(headers[0][1])
        raw_value = _clean(values[0][1])
        stem = AS_OF_SUFFIX.sub("", label)
        line = expected.get(stem)
        if line is None:
            return YearFigures(year or 0, heading), (
                f"{heading or 'a block'} carries a label this design does not know: "
                f"{label!r}"
            )
        if line.key in seen:
            return YearFigures(year or 0, heading), (
                f"{heading or 'a block'} repeats the label {label!r}"
            )
        seen.append(line.key)
        served[line.key] = label
        if line.money:
            amount = parse_money(raw_value)
            if amount is None:
                return YearFigures(year or 0, heading), (
                    f"{label!r} in {heading or 'a block'} does not hold money: "
                    f"{raw_value!r}"
                )
            figures[line.key] = amount
        else:
            reported_through = parse_us_date(raw_value)
            if reported_through is None:
                return YearFigures(year or 0, heading), (
                    f"{label!r} in {heading or 'a block'} does not hold a date: "
                    f"{raw_value!r}"
                )
    if year is None:
        return YearFigures(0, heading), "a table carries no year heading"
    # The block says which year it is and the report-through date says what the figures
    # actually cover, and nothing in the response makes them agree. A block labelled
    # 2025 whose figures run through 31 December 2024 parses perfectly and then poisons
    # everything downstream: the reconciliation bounds our 2025 rows at a 2024 date,
    # finds none inside it, and skips that committee while reporting that it passed.
    # Measured across all 3,630 filer-years the Board served on 12 Aug 2026, every
    # report-through date falls inside its own block's year and none is absent, so this
    # is a contract the source keeps rather than a tolerance we are imposing.
    if reported_through is not None and reported_through.year != year:
        return YearFigures(year, heading), (
            f"the {heading} block reports through {reported_through.isoformat()}, "
            f"which is not in {year}. The figures and the year they are labelled with "
            "disagree, so neither can be trusted"
        )
    missing = [line.stem for line in expected.values() if line.key not in seen]
    if missing:
        return YearFigures(year, heading), (
            f"{heading} is missing {len(missing)} label(s): {', '.join(missing[:4])}"
        )
    return (
        YearFigures(
            year=year,
            heading=heading,
            reported_through=reported_through,
            amounts=figures,
            served_labels=served,
        ),
        None,
    )


@dataclass
class CatalogueReport:
    """One report as the Board's own catalogue lists it."""

    registration_number: str
    filing_year: int
    report_type: str
    report_name: str
    cut_off_date: Optional[date]
    special_election: bool
    # Both None when the catalogue carries no amendment record for this report, which
    # is ordinary on old reports rather than a fault: measured on filer 20008, 5 of its
    # 64 reports serve `amendments: null`, all of them from 2004, 2006 and 2007.
    # Recorded as unknown rather than as index 0, because 0 would assert that the
    # original version is the effective one and §9.4 is explicit that a missing
    # amendment marker in an older year means the document is unavailable, never that
    # the report was never amended.
    effective_amendment_index: Optional[int]
    amendment_count: Optional[int]
    termination_date: Optional[date]
    amendment_indexes: tuple[int, ...] = ()


def _is_empty_php_array(value: Any) -> bool:
    """Whether this is PHP's ``[]``, which is how this route spells "none".

    Narrow on purpose. ``[]`` means the collection is empty; a **non-empty** list where
    an object belongs is a shape nothing here has seen, and reading it as "none" would
    throw real reports away without a word.
    """
    return isinstance(value, list) and not value


def _registration_id(value: Any) -> str:
    # Keep leading zeros in text. Never coerce flags or structures into IDs.
    return value.strip() if isinstance(value, str) else ""


def _special_election(row: dict) -> Optional[bool]:
    """A missing or damaged flag cannot identify either election kind."""
    flag = row.get("SpecialElectionindicator")
    return flag == "1" if flag in ("0", "1") else None


def parse_catalogue_payload(
    payload: Any, registration_number: str
) -> tuple[list[CatalogueReport], list[str]]:
    """Read one ``tabname=reports_data`` response.

    Two traps live in this payload and both are the kind that produce a plausible
    wrong answer rather than an error:

    * ``amendments`` is highest-first in 366 of 367 multi-version reports, and the
      exception repeats its entries (``['1','0','1','0']``), so the effective
      version is the **maximum after deduplicating** rather than the first entry.
    * ``TerminationDate`` belongs to the registration and is copied onto every
      report row, including reports filed years before it. Read as "this report
      terminated the committee" it is wrong on 15 of one filer's 16 rows, so it is
      stored once per filer rather than per report.

    **A registered filer that has filed nothing is ordinary, and it arrives as an empty
    LIST where a filer with reports sends an object.** This route is PHP, and PHP encodes
    an empty array as ``[]`` and a populated associative array as ``{}`` — so "none"
    and "some" come back as different JSON types, at both levels. Measured on the first
    full production run: 39 of 1,603 registered filers, all recently registered, and
    treating any of them as a failure quarantined the entire release. An empty list is
    therefore read as zero reports; a **non-empty** list stays an error, because that
    would be a shape nothing here has ever seen.

    ``notices`` and ``disclosure`` are deliberately not read, and **not for the reason an
    earlier version of this docstring gave.** It said ``notices`` held reports the Board
    had noticed as due, on the strength of filer 41430's empty ``pdfs`` beside 2
    ``notices`` rows, and offered it as the likelier home of a "this report is late"
    signal. Measured for
    [#1375](https://github.com/alethical-org/alethical/issues/1375), it is neither.

    ``notices`` holds a filer's **next-business-day notices of large contributions**, a
    separate filing the Board's disclosure calendars print for candidates and for
    committees and funds. Across the 38 sitting-legislator committees with no 2026 report,
    **60 of 60 rows carry a machine filename and** ``amendments: ['0']`` -- all filed
    documents, every one from an election year between 2010 and 2024, and not one about the
    current year. 41430's own first row is filed too (``41430_260723_155752.pdf``). A
    placeholder for a notice period nothing was filed in repeats the report's name where
    the filename belongs and carries no ``amendments`` key; every row of either shape
    carries ``CutOffDate: null``, which is the tell that none of them is a due report.

    So the reason to skip them is unchanged -- this table records periodic reports and a
    notice is not one -- but reading ``notices`` as "late" would have printed *late*
    against 16-year-old filings. Mechanics in
    ``docs/product-onboarding/data-ingestion-onboarding.md``.
    """
    errors: list[str] = []
    if not isinstance(payload, dict):
        errors.append(
            f"the catalogue for {registration_number} is not an object "
            f"(got {type(payload).__name__}: {str(payload)[:80]!r})"
        )
        return [], errors
    data = payload.get("data")
    if _is_empty_php_array(data):
        # Registered, and has filed nothing. Not a failure, and not silence either: the
        # filer still gets its directory row, and every filer-year it has no figures for
        # is counted by the empty-answer check.
        return [], errors
    if not isinstance(data, dict):
        errors.append(
            f"the catalogue for {registration_number} is not an object carrying data "
            f"(got {type(data).__name__}: {str(payload)[:80]!r})"
        )
        return [], errors
    rows = data.get("pdfs")
    if _is_empty_php_array(rows):
        return [], errors
    if not isinstance(rows, dict):
        errors.append(
            f"the catalogue for {registration_number} carries no pdfs object "
            f"(got {type(rows).__name__}: {str(rows)[:80]!r})"
        )
        return [], errors

    reports: list[CatalogueReport] = []
    for raw in rows.values():
        if not isinstance(raw, dict):
            errors.append(
                f"a catalogue entry for {registration_number} is not an object"
            )
            continue
        served_id = _registration_id(raw.get("RegisteredEntityID"))
        if served_id != registration_number:
            errors.append(
                f"asked the catalogue for {registration_number} and a row came back "
                f"for {served_id!r}"
            )
            continue
        if any(
            raw.get(key) is not None and not isinstance(raw[key], str)
            for key in ("ReportType", "ReportName")
        ):
            errors.append(
                f"a report for {registration_number} has unreadable type or name"
            )
            continue
        election = _special_election(raw)
        if election is None:
            errors.append(
                f"a report for {registration_number} has unreadable election kind"
            )
            continue
        year = _int_or_none(raw.get("FilingYear"))
        if year is None:
            errors.append(
                f"a catalogue row for {registration_number} carries no filing year"
            )
            continue
        served_amendments = raw.get("amendments")
        amendments = _amendment_indexes(served_amendments)
        if served_amendments is not None and not amendments:
            # A null list is ordinary on an old report. A supplied list must be
            # readable in full or a discarded entry could be the latest version.
            errors.append(
                f"{registration_number}'s {year} {raw.get('ReportType')} report serves "
                f"an amendment list this design cannot read: {served_amendments!r}"
            )
            continue
        reports.append(
            CatalogueReport(
                registration_number=registration_number,
                filing_year=year,
                report_type=(raw.get("ReportType") or "").strip(),
                report_name=(raw.get("ReportName") or "").strip(),
                cut_off_date=_timestamp_date(raw.get("CutOffDate")),
                special_election=election,
                effective_amendment_index=max(amendments) if amendments else None,
                amendment_count=len(amendments) if amendments else None,
                termination_date=_timestamp_date(raw.get("TerminationDate")),
                amendment_indexes=tuple(sorted(set(amendments), reverse=True)),
            )
        )
    return reports, errors


def _amendment_indexes(value: Any) -> list[int]:
    if not isinstance(value, list):
        return []
    found: set[int] = set()
    for entry in value:
        index = _int_or_none(entry)
        if index is None or index < 0:
            return []
        found.add(index)
    return sorted(found)


def _int_or_none(value: Any) -> Optional[int]:
    if value is None:
        return None
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _timestamp_date(value: Any) -> Optional[date]:
    """``2026-07-20 00:00:00`` to a date. Null and empty both mean absent."""
    if not value:
        return None
    head = str(value).strip().split(" ")[0]
    try:
        return date.fromisoformat(head)
    except ValueError:
        return None


@dataclass
class DirectoryFiler:
    registration_number: str
    kind: FilerKind
    name: str
    candidate_name: Optional[str] = None
    party: Optional[str] = None
    office: Optional[str] = None
    district: Optional[str] = None
    registration_date: Optional[date] = None
    termination_date: Optional[date] = None
    is_incumbent: bool = False


def grid_shape_error(payload: Any, *, register: bool = False) -> Optional[str]:
    """Validate the same rows at discovery, direct collection and archive replay.

    A report or closure list can be empty. A statewide register must identify
    each filer, and a grouped row cannot claim a different registration.
    """
    if not isinstance(payload, dict):
        return f"not a grid: got {type(payload).__name__} where an object was expected"
    if not isinstance(payload.get("cols"), list):
        return "not a grid: no 'cols' list"
    if not isinstance(payload.get("data"), (dict, list)):
        return "not a grid: no 'data' rows"
    columns = payload["cols"]
    if (
        not columns
        or any(not isinstance(column, str) or not column.strip() for column in columns)
        or len(set(columns)) != len(columns)
    ):
        return "not a grid: blank or duplicate column"
    data = payload["data"]
    groups = data.items() if isinstance(data, dict) else [(None, data)]
    id_column = (
        columns.index("RegisteredEntityID") if "RegisteredEntityID" in columns else None
    )
    if register and (not isinstance(data, dict) or not data or id_column is None):
        return "not a grid: empty or unidentified statewide register"
    text_columns = (
        [
            index
            for index, column in enumerate(columns)
            if column
            in {
                "RegisteredEntityFullName",
                "CandidateFullName",
                "Party",
                "OfficeSoughtFullName",
                "District",
            }
        ]
        if register
        else []
    )
    for key, rows in groups:
        if not isinstance(rows, list) or (key is not None and not rows):
            return "not a grid: invalid row group"
        for row in rows:
            if not isinstance(row, list) or len(row) != len(columns):
                return f"not a grid: invalid row against {len(columns)} columns"
            if register and any(
                row[i] is not None and not isinstance(row[i], str) for i in text_columns
            ):
                return "not a grid: invalid directory text"
            if register and any(isinstance(cell, (dict, list)) for cell in row):
                return "not a grid: nested row value"
            if id_column is not None:
                registration = _registration_id(row[id_column])
                if not registration:
                    return "not a grid: missing registration number"
                if key is not None and registration != key:
                    return "not a grid: registration number disagrees with group"
    return None


def parse_directory_payload(
    payload: Any, kind: FilerKind
) -> tuple[list[DirectoryFiler], list[str]]:
    """Read one registered-filer list.

    **The 3 lists are not the same width, and the design's field list describes only
    the widest.** A candidate row carries 11 columns including party, office and
    district; a party-unit row and a committee-or-fund row carry 4 — name,
    registration number, registration date and termination date. So party, office
    and district are legitimately absent for two of the three kinds rather than
    missing, and nothing may treat their absence as a gap to fill.
    """
    errors: list[str] = []
    if not isinstance(payload, dict) or "cols" not in payload or "data" not in payload:
        errors.append(
            f"the {DIRECTORY_ACTION_BY_KIND[kind]} list did not return its usual shape "
            f"(got {type(payload).__name__}: {str(payload)[:80]!r}). Omitting "
            "data[params][0]=all returns the literal false, which lands here"
        )
        return [], errors
    problem = grid_shape_error(payload, register=True)
    if problem:
        return [], [f"the {DIRECTORY_ACTION_BY_KIND[kind]} list is {problem}"]
    columns = payload["cols"]
    filers: list[DirectoryFiler] = []
    for group in payload["data"].values():
        for raw in group:
            row = dict(zip(columns, raw))
            registration = _registration_id(row["RegisteredEntityID"])
            filers.append(
                DirectoryFiler(
                    registration_number=registration,
                    kind=kind,
                    name=(row.get("RegisteredEntityFullName") or "").strip(),
                    candidate_name=(row.get("CandidateFullName") or "").strip() or None,
                    party=(row.get("Party") or "").strip() or None,
                    office=(row.get("OfficeSoughtFullName") or "").strip() or None,
                    district=(row.get("District") or "").strip() or None,
                    registration_date=_timestamp_date(row.get("RegistrationDate")),
                    termination_date=_timestamp_date(row.get("TerminationDate")),
                    is_incumbent=str(row.get("Incumbent") or "") == "1",
                )
            )
    return filers, errors


# --- Asking the Board ---------------------------------------------------------


@dataclass
class Response:
    """One request and the exact bytes that came back."""

    url: str
    form: dict[str, str]
    status_code: int
    body: bytes
    content_hash: str
    started_at: datetime
    completed_at: datetime

    def json(self) -> Any:
        try:
            return json.loads(self.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None


def http_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Cookie": SESSION_COOKIE})
    return session


def retry_after_seconds(
    value: Optional[str], *, now: Optional[datetime] = None
) -> Optional[float]:
    """A Retry-After header in seconds, from either of its 2 forms, or None."""
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        from email.utils import parsedate_to_datetime

        when = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return max(0.0, (when - (now or datetime.now(UTC))).total_seconds())


def pause_before_retry(response: Any, attempt: int) -> Optional[float]:
    """How long to wait before asking the Board again, or None when this answer is final.

    Shared by every request to the Board: the filings route (:func:`post_form`), the
    notices downloads (``campaign_finance_notices.get_bytes``), the payments landing
    page (``campaign_finance.resolve_downloads``) and the payment files
    (``campaign_finance.fetch_download``), so all of them retry the same way. Only a server error or a rate limit is retried, 3
    attempts in all. The Board's own Retry-After wins over the fixed pause, and an
    answer asking for more than :data:`MAX_RETRY_AFTER_SECONDS` stops the retries: a
    passing outage clears within the pause, and a long one belongs to tomorrow's run.
    """
    status = response.status_code
    if attempt >= MAX_ATTEMPTS or not (status == 429 or status >= 500):
        return None
    asked = retry_after_seconds((response.headers or {}).get("Retry-After"))
    if asked is None:
        return float(RETRY_PAUSE_SECONDS)
    if asked > MAX_RETRY_AFTER_SECONDS:
        return None
    return asked


def post_form(http: requests.Session, url: str, form: dict[str, str]) -> Response:
    """One form POST, retried on a server error, with its bytes kept.

    A 403 is **not** retried. It is what this route returns when the cookie is
    missing or wrongly named, and repeating the same request cannot fix that; a
    retry loop there would turn one clear failure into 3 slow ones.

    **A request that never left the machine is retried far longer than one the server
    answered badly**, and the difference is the whole point. A full run makes about
    4,800 requests over roughly 48 minutes, so it only has to survive one dropped
    Wi-Fi connection or one sleeping laptop to be worth running at all. The first
    production run died at filer 500 of 1,603 on
    ``socket.gaierror: nodename nor servname provided`` — the host lost DNS, so the
    Board and the database both became unreachable at once and 13 minutes of requests
    were thrown away. 3 attempts 5 seconds apart tolerate 15 seconds of that; the
    backoff below tolerates about 2 minutes, which covers an ordinary blip.

    A connection error is always safe to retry, however many times: the request never
    reached the Board, so nothing can be duplicated by asking again. A 5xx or a 429 is
    different and stays at 3 attempts, because the server did answer and hammering it is
    rude; :func:`pause_before_retry` says how long to wait and when to stop.
    """
    started_at = datetime.now(UTC)
    last_error: Optional[Exception] = None
    for attempt in range(1, MAX_CONNECTION_ATTEMPTS + 1):
        try:
            response = http.post(url, data=form, timeout=REQUEST_TIMEOUT_SECONDS)
        except requests.RequestException as error:
            last_error = error
            if attempt == MAX_CONNECTION_ATTEMPTS:
                raise
            time.sleep(CONNECTION_RETRY_PAUSES[attempt - 1])
            continue
        pause = pause_before_retry(response, attempt)
        if pause is not None:
            time.sleep(pause)
            continue
        body = response.content
        return Response(
            url=url,
            form=dict(form),
            status_code=response.status_code,
            body=body,
            content_hash=hashlib.sha256(body).hexdigest(),
            started_at=started_at,
            completed_at=datetime.now(UTC),
        )
    raise last_error or RuntimeError(f"{url} could not be reached")  # pragma: no cover


def directory_form(kind: FilerKind) -> dict[str, str]:
    return {
        "action": "grid_data",
        "data[action]": DIRECTORY_ACTION_BY_KIND[kind],
        "data[type]": "current-lists",
        # Omitting this returns the JSON literal `false` rather than an error, so it
        # is not optional and its absence is a silent failure (§9.7).
        "data[params][0]": "all",
    }


def viewer_form(
    registration_number: str, segment: tuple[int, int], tabname: str
) -> dict[str, str]:
    """The body for one viewer call.

    ``year`` is sent because the route expects the field, and it is set to the
    segment's end rather than to a year we want, because **the route ignores it**:
    the segment alone decides which 2 years come back. Sending a year that looked
    meaningful would invite the next reader to trust it.
    """
    start, end = segment
    return {
        "id": registration_number,
        "year": str(end),
        "year_data[ElectionSegmentStartDate]": str(start),
        "year_data[ElectionSegmentEndDate]": str(end),
        "tabname": tabname,
    }


def segment_for_year(year: int) -> tuple[int, int]:
    """The 2-year election segment a calendar year sits in.

    Minnesota's segments run from an even year to the odd year after it, so 2024 and
    2025 are one segment and 2026 and 2027 are the next.
    """
    start = year - (year % 2)
    return start, start + 1


def segments_for_years(years: Iterable[int]) -> list[tuple[int, int]]:
    return sorted({segment_for_year(year) for year in years})


def directory_url(base_url: str = BOARD_BASE_URL) -> str:
    return f"{base_url.rstrip('/')}{FILER_DIRECTORY_PATH}"


def viewer_url(kind: FilerKind, base_url: str = BOARD_BASE_URL) -> str:
    return f"{base_url.rstrip('/')}{VIEWER_PATH}".format(viewer=VIEWER_BY_KIND[kind])


def fetch_directory(
    http: requests.Session, kind: FilerKind, base_url: str = BOARD_BASE_URL
) -> tuple[Response, list[DirectoryFiler], list[str]]:
    response = post_form(http, directory_url(base_url), directory_form(kind))
    if response.status_code != 200:
        return (
            response,
            [],
            [
                f"the {DIRECTORY_ACTION_BY_KIND[kind]} list answered HTTP "
                f"{response.status_code}"
                + (
                    " — this route answers 403 when the PHPSESSID cookie is missing or "
                    "wrongly named"
                    if response.status_code == 403
                    else ""
                )
            ],
        )
    filers, errors = parse_directory_payload(response.json(), kind)
    return response, filers, errors


def terminations_form(kind: FilerKind) -> dict[str, str]:
    return {
        "action": "grid_data",
        "data[action]": TERMINATIONS_ACTION_BY_KIND[kind],
        "data[type]": "current-lists",
        "data[params][0]": "all",
    }


def parse_terminations_payload(
    payload: Any, kind: FilerKind
) -> tuple[dict[str, date], list[str]]:
    """Registration number to termination date, from one recent-terminations list.

    The list is the directory's shape (``cols`` plus ``data`` grouped by registration)
    and carries ``RegisteredEntityID`` and ``TerminationDate`` on every kind. An empty
    list (``[]``, which the party-unit route served on 23 Sep 2026) is no terminations
    rather than an error. Missing identities or dates prevent the list from
    proving a closure, even beside an otherwise valid entry.
    """
    if payload == []:
        return {}, []
    if not isinstance(payload, dict) or "cols" not in payload or "data" not in payload:
        return {}, [
            f"the {TERMINATIONS_ACTION_BY_KIND[kind]} list is not a grid "
            f"({type(payload).__name__})"
        ]
    columns = payload["cols"]
    if (
        not isinstance(columns, list)
        or not all(isinstance(label, str) for label in columns)
        or columns.count("RegisteredEntityID") != 1
        or columns.count("TerminationDate") != 1
    ):
        return {}, [
            f"the {TERMINATIONS_ACTION_BY_KIND[kind]} list does not carry "
            "RegisteredEntityID and TerminationDate"
        ]
    malformed = [
        f"malformed closure evidence on the {TERMINATIONS_ACTION_BY_KIND[kind]} list"
    ]
    if grid_shape_error(payload):
        return {}, malformed
    groups = payload["data"]
    rows = (
        [row for group in groups.values() for row in group]
        if isinstance(groups, dict)
        else groups
    )
    dated: dict[str, date] = {}
    for row in rows:
        record = dict(zip(columns, row))
        registration = _registration_id(record.get("RegisteredEntityID"))
        ended = _timestamp_date(record.get("TerminationDate"))
        if not registration or ended is None:
            return {}, malformed
        if registration in dated and dated[registration] != ended:
            return {}, [
                f"conflicting closure dates on the {TERMINATIONS_ACTION_BY_KIND[kind]} list"
            ]
        dated[registration] = ended
    return dated, []


def fetch_terminations(
    http: requests.Session, kind: FilerKind, base_url: str = BOARD_BASE_URL
) -> tuple[Response, dict[str, date], list[str]]:
    response = post_form(http, directory_url(base_url), terminations_form(kind))
    if response.status_code != 200:
        return (
            response,
            {},
            [
                f"the {TERMINATIONS_ACTION_BY_KIND[kind]} list answered HTTP "
                f"{response.status_code}"
            ],
        )
    try:
        payload = response.json()
    except ValueError as error:
        return response, {}, [f"the {TERMINATIONS_ACTION_BY_KIND[kind]} list: {error}"]
    dated, errors = parse_terminations_payload(payload, kind)
    return response, dated, errors


def fetch_catalogue(
    http: requests.Session,
    kind: FilerKind,
    registration_number: str,
    segment: tuple[int, int],
    base_url: str = BOARD_BASE_URL,
) -> tuple[Response, list[CatalogueReport], list[str]]:
    response = post_form(
        http,
        viewer_url(kind, base_url),
        viewer_form(registration_number, segment, "reports_data"),
    )
    if response.status_code != 200:
        return (
            response,
            [],
            [f"{registration_number}'s catalogue answered HTTP {response.status_code}"],
        )
    reports, errors = parse_catalogue_payload(response.json(), registration_number)
    return response, reports, errors


def fetch_figures(
    http: requests.Session,
    kind: FilerKind,
    registration_number: str,
    segment: tuple[int, int],
    base_url: str = BOARD_BASE_URL,
) -> tuple[Response, FinancialTab]:
    response = post_form(
        http,
        viewer_url(kind, base_url),
        viewer_form(registration_number, segment, "financial"),
    )
    if response.status_code != 200:
        tab = FinancialTab()
        tab.errors.append(
            f"{registration_number}'s figures answered HTTP {response.status_code}"
        )
        return response, tab
    return response, parse_financial_tab(response.json(), kind, list(segment))


# --- Keeping the bytes --------------------------------------------------------


class ResponseArchive:
    """Every response of one run, in one gzipped JSON Lines file.

    One object per run rather than one per response, because a run makes about
    4,800 requests and 4,800 tiny objects would cost more to store and to audit
    than the evidence is worth. Each line carries the response's own sha256 and its
    body base64-encoded, so a figure traces to a specific line and that line's bytes
    can be proved to be the ones the figure was read from.

    **Base64 rather than the decoded text**, for the same reason
    ``campaign_finance.py`` hashes response bytes and never decoded text: a
    truncated or mis-encoded response is exactly the evidence worth keeping, and
    decoding it before storing it would quietly repair it.
    """

    def __init__(self, path: str) -> None:
        self._path = path
        self._raw = open(path, "wb")
        # mtime=0 and filename="" for the same reason campaign_finance.py sets them:
        # without both, identical input compresses to different bytes each run, once
        # from the timestamp in the gzip header and once from the output file's own
        # basename, which would make the archive's hash depend on a temporary path.
        self._handle = gzip.GzipFile(filename="", mode="wb", mtime=0, fileobj=self._raw)
        self._lines = 0

    def write(self, kind: str, response: Response, **extra: Any) -> int:
        """Append one response and return its 1-based line number."""
        self._lines += 1
        record = {
            "line": self._lines,
            "what": kind,
            "url": response.url,
            "form": response.form,
            "status": response.status_code,
            "sha256": response.content_hash,
            "bytes": len(response.body),
            "started_at": response.started_at.isoformat(),
            "completed_at": response.completed_at.isoformat(),
            "body_base64": base64.b64encode(response.body).decode("ascii"),
            **extra,
        }
        self._handle.write(json.dumps(record, sort_keys=True).encode("utf-8") + b"\n")
        return self._lines

    def close(self) -> tuple[str, int, int]:
        """Finish the file and return its hash, its size and its line count."""
        self._handle.close()
        self._raw.close()
        return sha256_of_file(self._path), os.path.getsize(self._path), self._lines

    @property
    def path(self) -> str:
        return self._path

    @property
    def line_count(self) -> int:
        return self._lines


def archive_object_key(content_hash: str) -> str:
    return f"campaign-finance/filings/{content_hash}.jsonl.gz"


def read_archive_line(path: str, line_number: int) -> Optional[dict]:
    """One record back out of an archive, for tracing a published figure."""
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for index, line in enumerate(handle, start=1):
            if index == line_number:
                return json.loads(line)
    return None


def saved_directory_responses(path: str) -> dict[FilerKind, Response]:
    """Read all 3 intact directory responses from a retained run.

    A historical refresh can keep the held register's full scope when a newer
    register omits closed filers whose reports we still publish. Only the directory
    is reused; catalogues and financial segments are fetched normally. Original
    response bytes, hashes and dates are retained in the new run's ordinary archive.
    """
    found: dict[FilerKind, Response] = {}
    try:
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            for line in handle:
                record = json.loads(line)
                what = record.get("what", "")
                if not what.startswith("directory:"):
                    continue
                kind = FilerKind(what.split(":", 1)[1])
                body = _bytes_of(record)
                if kind in found or body is None or record.get("status") != 200:
                    raise ValueError(f"duplicate or invalid {kind.value} response")
                _, errors = parse_directory_payload(json.loads(body), kind)
                if errors:
                    raise ValueError("; ".join(errors))
                found[kind] = Response(
                    url=record["url"],
                    form=record["form"],
                    status_code=record["status"],
                    body=body,
                    content_hash=record["sha256"],
                    started_at=datetime.fromisoformat(record["started_at"]),
                    completed_at=datetime.fromisoformat(record["completed_at"]),
                )
        if set(found) != set(FilerKind):
            raise ValueError("the archive must contain each of the 3 directory kinds")
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise CampaignFinanceFilingsRefusal(
            f"Cannot use the saved directory: {error}"
        ) from error
    return found


# --- What the run collected ---------------------------------------------------


@dataclass
class Check:
    name: str
    status: str  # "passed" | "failed" | "not_run" | "overridden"
    detail: str

    @property
    def blocks_publication(self) -> bool:
        return self.status == "failed"

    def as_json(self) -> dict[str, str]:
        return {"name": self.name, "status": self.status, "detail": self.detail}


@dataclass
class ParsedFiling:
    """One filer-year of figures, ready to be written."""

    registration_number: str
    kind: FilerKind
    filing_year: int
    segment: tuple[int, int]
    block_heading: str
    reported_through: Optional[date]
    amounts: dict[str, Decimal]
    served_labels: dict[str, str]
    response_hash: str
    archive_line: int

    @property
    def reported_contributions(self) -> Decimal:
        """What this filer said it took in from contributors.

        Deliberately not total receipts: that also carries public subsidy money, loan
        income and miscellaneous income, none of which is a contribution and none of
        which appears in the itemized contributions download, so comparing our rows
        against it would understate our own coverage every time.
        """
        return sum(
            (
                self.amounts.get(key, Decimal("0"))
                for key in CONTRIBUTION_LINE_KEYS[self.kind]
            ),
            Decimal("0"),
        )


# --- Named waivers ---------------------------------------------------------------
#
# A quarantined totals snapshot publishes only through an exception an operator names
# check by check: the record hash says WHICH figures were reviewed, the waivers say WHAT
# was reviewed about them, and nothing outside that list is ever waived, at the first
# validation and again inside the publish lock (Codex, 23 Sep 2026, on
# [#2344](https://github.com/alethical-org/alethical/issues/2344)). A lost filer-year
# is waived by its exact registration/year pair, and publishing then RETAINS the last
# figures held for it, dated to when they were read, rather than dropping them
# (`docs/architecture/campaign-finance-system-design.md` §7: when the totals route fails,
# keep the last accepted figures and their existing date).

FILINGS_WAIVER_KEY = re.compile(r"^[a-z_]+(:[A-Za-z0-9_./-]+)?$")


def parse_filings_waivers(values: Iterable[str]) -> frozenset[str]:
    """``check`` or ``check:registration/year`` keys, checked for shape."""
    keys = set()
    for value in values:
        key = value.strip()
        if not key:
            continue
        if not FILINGS_WAIVER_KEY.match(key):
            raise CampaignFinanceFilingsRefusal(
                f"--waive {value!r} is not check or check:registration/year"
            )
        keys.add(key)
    return frozenset(keys)


@dataclass(frozen=True)
class FilingsWaivers:
    keys: frozenset[str] = frozenset()
    decision: str = ""

    def keys_for(self, check: str) -> list[str]:
        return sorted(
            key for key in self.keys if key == check or key.startswith(check + ":")
        )

    def uncovered(
        self, check: str, qualifiers: Iterable[str] = ()
    ) -> Optional[list[str]]:
        wanted = list(qualifiers)
        if wanted:
            missing = [
                f"{check}:{qualifier}"
                for qualifier in wanted
                if f"{check}:{qualifier}" not in self.keys
            ]
            return None if not missing else missing
        return None if check in self.keys else [check]


NO_FILINGS_WAIVERS = FilingsWaivers()


@dataclass
class FilingsRun:
    """Everything one run read, and what the checks made of it."""

    years: list[int]
    segments: list[tuple[int, int]]
    fetch_started_at: datetime
    fetch_completed_at: Optional[datetime] = None
    filers: list[DirectoryFiler] = field(default_factory=list)
    reports: list[CatalogueReport] = field(default_factory=list)
    filings: list[ParsedFiling] = field(default_factory=list)
    # Filer-years we asked for and the Board said it had nothing for. Kept as a list
    # rather than a count because a jump in it is how a changed route or a wrong
    # viewer would show, and an operator needs to see which filers.
    without_figures: list[tuple[str, int]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    requested_filers: int = 0
    # The directory may be reused while catalogues and figures are fetched anew.
    directory_fetch_completed_at: Optional[datetime] = None
    # Registration number to termination date, from the Board's 3 recent-terminations
    # lists. Read best effort: a list that could not be read is named in
    # ``termination_list_errors`` and blocks nothing, unless a still-listed committee loses figures
    # and needs a second source for its closure date.
    recent_terminations: dict[str, date] = field(default_factory=dict)
    termination_list_errors: list[str] = field(default_factory=list)
    termination_sources: dict[str, set[FilerKind]] = field(default_factory=dict)
    # Filers the published snapshot carries and the Board's current register no longer
    # lists, filled by ``validate_filings``: kept with their own capture dates rather
    # than dropped. ``retained_dated`` are the ones a termination date is known for,
    # from the row we hold or from the recent-terminations lists.
    retained: list[str] = field(default_factory=list)
    retained_dated: list[str] = field(default_factory=list)
    # Filer-years of listed filers whose figures the Board stopped serving, each waived
    # by its exact registration/year, and filer-years already retained in the published
    # snapshot that the Board still serves nothing for. Both are copied forward by
    # ``publish_filings`` with their original capture date and source.
    retained_filer_years: list[tuple[str, int]] = field(default_factory=list)
    carried_filer_years: list[tuple[str, int]] = field(default_factory=list)
    # Newly empty closing years confirmed by both Board lists, separately
    # recorded so they can never be mistaken for an operator exception.
    closed_filer_years: list[tuple[str, int]] = field(default_factory=list)
    # Whether --only-filers narrowed this run. Such a run may never publish, and it also
    # cannot check the pinned canary figures for filers it did not ask about, so the two
    # facts have to be told apart from a full run that lost a filer.
    narrowed: bool = False
    record_set_hash: str = ""
    checks: list[Check] = field(default_factory=list)
    snapshot_id: Optional[uuid.UUID] = None
    unchanged: bool = False
    # Set by `publish_filings` and nowhere else, so a caller reads one fact rather
    # than reassembling it from `snapshot_id`, `unchanged`, `blocked` and `dry_run` --
    # `snapshot_id` is set at fetch time, including on a run that is later
    # quarantined. Named to match `CampaignFinanceReport.published` in
    # `campaign_finance.py`, so both loaders answer "did anything go live?" the same
    # way and their scripts read the same word (#1979).
    published: bool = False
    archive_key: Optional[str] = None
    archive_hash: Optional[str] = None
    archive_size: Optional[int] = None
    response_count: int = 0

    @property
    def blocked(self) -> list[Check]:
        return [check for check in self.checks if check.blocks_publication]

    @property
    def reported_contributions_sum(self) -> Decimal:
        return sum(
            (filing.reported_contributions for filing in self.filings), Decimal("0")
        )

    @property
    def figure_count(self) -> int:
        return sum(len(filing.amounts) for filing in self.filings)

    @property
    def missing_figure_share(self) -> float:
        asked = len(self.filings) + len(self.without_figures)
        if asked <= 0:
            return 0.0
        return len(self.without_figures) / asked

    def missing_figure_share_by_kind(self) -> dict[FilerKind, float]:
        """The share of asked-for filer-years with no figures, per filer kind.

        Counted only over the years actually asked for, matching ``without_figures``:
        one request returns both years of its segment, and the extra year it brings back
        was never requested, so counting it here would compare an asked-for denominator
        against a wider numerator.
        """
        kind_by_registration = {
            filer.registration_number: filer.kind for filer in self.filers
        }
        asked: dict[FilerKind, int] = {}
        empty: dict[FilerKind, int] = {}
        for filing in self.filings:
            if filing.filing_year not in self.years:
                continue
            asked[filing.kind] = asked.get(filing.kind, 0) + 1
        for registration, _ in self.without_figures:
            kind = kind_by_registration.get(registration)
            if kind is None:  # pragma: no cover - every target came from the directory
                continue
            asked[kind] = asked.get(kind, 0) + 1
            empty[kind] = empty.get(kind, 0) + 1
        return {
            kind: empty.get(kind, 0) / count for kind, count in asked.items() if count
        }

    def compute_record_set_hash(
        self, *, include_termination_sources: bool = True
    ) -> str:
        """A hash over the figures, sorted, so nothing about request order reaches it.

        The archive's own hash cannot do this job: response bodies carry timings and
        no ordering guarantee, so every run would look like new data and publish a
        new snapshot even when not one filer had moved.

        **A run whose responses could not be read gets no hash**, and the column is
        nullable for exactly that reason. Hashing it anyway would give every broken run
        the same value — the hash of no figures at all — so two unrelated failures would
        collide on one snapshot row and the second one's responses would never be kept.
        Losing the evidence of a failure is the one thing retention exists to prevent.
        """
        if self.errors:
            self.record_set_hash = ""
            return ""
        # **Every stored fact, plus the scope that was asked for**, not just the money.
        # Codex found the amount-only version at maximum reasoning effort: an equal hash
        # is what makes a run reuse an earlier snapshot and rebuild its rows from that
        # snapshot's archive, so anything left out of the hash is a fact that can differ
        # between the two while the reuse still happens. Two runs covering different
        # years, or reporting through different dates, or disagreeing about which
        # committee has closed, hashed identically — and then the older archive's rows
        # were written under the newer run's scope.
        lines: list[str] = [
            f"years|{','.join(str(year) for year in sorted(self.years))}"
        ]
        lines += [f"segment|{start}|{end}" for start, end in sorted(self.segments)]
        for filer in self.filers:
            lines.append(
                "filer|"
                + "|".join(
                    (
                        filer.registration_number,
                        filer.kind.value,
                        filer.name,
                        filer.candidate_name or "",
                        filer.party or "",
                        filer.office or "",
                        filer.district or "",
                        filer.registration_date.isoformat()
                        if filer.registration_date
                        else "",
                        filer.termination_date.isoformat()
                        if filer.termination_date
                        else "",
                        "incumbent" if filer.is_incumbent else "",
                    )
                )
            )
        for report in self.reports:
            lines.append(
                "report|"
                + "|".join(
                    (
                        report.registration_number,
                        str(report.filing_year),
                        report.report_type,
                        report.report_name,
                        report.cut_off_date.isoformat() if report.cut_off_date else "",
                        "special" if report.special_election else "",
                        str(report.effective_amendment_index)
                        if report.effective_amendment_index is not None
                        else "",
                        str(report.amendment_count)
                        if report.amendment_count is not None
                        else "",
                    )
                )
            )
        for filing in self.filings:
            lines.append(
                "filing|"
                + "|".join(
                    (
                        filing.registration_number,
                        str(filing.filing_year),
                        filing.kind.value,
                        f"{filing.segment[0]}-{filing.segment[1]}",
                        filing.block_heading,
                        filing.reported_through.isoformat()
                        if filing.reported_through
                        else "",
                    )
                )
            )
            for key, amount in sorted(filing.amounts.items()):
                lines.append(
                    f"figure|{filing.registration_number}|{filing.filing_year}"
                    f"|{key}|{amount}|{filing.served_labels.get(key, '')}"
                )
        # The empty answers too: "this filer-year reported nothing" is a fact a page
        # renders, and 2 runs disagreeing about it are not the same set.
        for registration, year in self.without_figures:
            lines.append(f"empty|{registration}|{year}")
        # And the recent terminations, because they are the one source of a date for a
        # committee that has left the register: 2 runs disagreeing about one are not the
        # same set, and a run that could read them must publish what it read.
        for registration, ended in self.recent_terminations.items():
            lines.append(f"termination|{registration}|{ended.isoformat()}")
            # The date alone cannot authorize a closing-year carry. Without
            # the list identities a fresh conflict can reuse an older matching
            # archive, or a corrected source can keep replaying a conflict.
            if include_termination_sources:
                for kind in self.termination_sources.get(registration, ()):
                    lines.append(f"termination-source|{registration}|{kind.value}")
        digest = hashlib.sha256()
        for line in sorted(lines):
            digest.update(line.encode("utf-8"))
            digest.update(b"\n")
        self.record_set_hash = digest.hexdigest()
        return self.record_set_hash

    def summary(self) -> str:
        parts = [
            f"  {len(self.filers):,} registered filers "
            f"({', '.join(f'{kind.value} {sum(1 for f in self.filers if f.kind is kind)}' for kind in FilerKind)})",
            f"  {len(self.filings):,} filer-years of figures, {self.figure_count:,} figures",
            f"  {len(self.reports):,} catalogued reports",
            f"  {len(self.without_figures):,} filer-years the Board had nothing for "
            f"({self.missing_figure_share:.2%})",
            f"  reported contributions total {self.reported_contributions_sum}",
            f"  records {self.record_set_hash or '(unhashed)'}",
        ]
        if self.recent_terminations or self.termination_list_errors:
            parts.append(
                f"  {len(self.recent_terminations):,} recent terminations read"
                + (
                    f"; not read: {'; '.join(self.termination_list_errors)}"
                    if self.termination_list_errors
                    else ""
                )
            )
        for check in self.checks:
            if check.status != "passed" or check.name.startswith("former_filers"):
                parts.append(f"      {check.status}: {check.name} — {check.detail}")
        return "\n".join(parts)


# --- How much movement is too much -------------------------------------------
#
# These bands are a guess and are stated as one, exactly as the download loader's
# are. What is measured is one day: 778 candidates, 299 party units and 526
# committees and funds on 12 August 2026, against 777, 299 and 526 on 11 August.
# They tighten once there are a few weeks of real deltas.


@dataclass(frozen=True)
class Band:
    shrink: float
    growth: float

    def contains(self, candidate: float, baseline: float) -> bool:
        if baseline <= 0:
            return True
        change = (candidate - baseline) / baseline
        return -self.shrink <= change <= self.growth


# Asymmetric on purpose. A registered-filer list *grows* through an election year as
# candidates register, and there is no honest ceiling on that; a list that shrinks is
# the truncation this check exists to catch.
FILER_COUNT_BAND = Band(shrink=0.02, growth=0.50)
FILING_COUNT_BAND = Band(shrink=0.02, growth=0.50)
# Money in a closed year does not move much and money in the current year only rises,
# so a fall is the signal. Wider on growth than the download loader's 10% because a
# single quarter's reports landing across 1,600 filers is a real step.
REPORTED_SUM_BAND = Band(shrink=0.01, growth=0.40)
# How far the share of filer-years with no figures may move between runs.
MISSING_FIGURE_SHARE_TOLERANCE = 0.05
# The ceiling one filer *kind* may never pass, whatever the previous run said, and the
# only thing standing between us and the failure that looks most like real data:
# **asking the wrong viewer for a filer's kind returns 200 with no table**, so a route
# change that broke the kind-to-viewer mapping would read as "no filer of that kind
# reported anything" rather than as an error.
#
# Per kind rather than across the run, for two measured reasons. Empty answers are
# ordinary and their share is nowhere near uniform — measured across all 1,603
# registered filers on 12 August 2026, the share with no figures runs 1.0% for party
# units, 7.0% to 23.0% for committees and funds, and 32.5% to 46.3% for candidate
# committees, which is 21.7% across a default 2-year run. So a ceiling low enough to be
# meaningful for party units would quarantine every honest run, and one high enough for
# candidates could hide a whole kind going dark behind two healthy ones. 75% sits above
# the worst kind ever measured and far below the 100% a broken viewer produces.
MAX_MISSING_FIGURE_SHARE_PER_KIND = 0.75


# The standing test filer-years §9.3 requires: a fixed set that must still return the
# figures recorded in the design, which is what detects a silently changed amendment
# resolution rule. All 4 verified live on 12 August 2026.
#
# **These are a canary, not a fixture.** A filer really can amend a closed year, and
# then this check fails, an operator reads why, confirms the amendment against the
# Board's own documents, and publishes by naming the record hash — and updates the
# figure here in the same change. That cost is the point: an amendment we cannot see
# and a route that quietly stopped resolving amendments look identical from here, and
# only a person can tell them apart.
STANDING_TEST_FIGURES: tuple[tuple[FilerKind, str, int, str, Decimal], ...] = (
    # A plain candidate committee, and the extreme case behind §7's two-number rule:
    # one $1,000 named payment against this whole reported total.
    (
        FilerKind.candidate_committee,
        "11880",
        2025,
        "total_receipts",
        Decimal("13900.48"),
    ),
    # §9.6's first amendment case. Amendment #2 states this; the original and
    # amendment #1 state $646,371.22, so a route that stopped preferring the highest
    # version would return the older figure here.
    (
        FilerKind.party_unit,
        "20008",
        2025,
        "general_expenditures",
        Decimal("647671.22"),
    ),
    (
        FilerKind.party_unit,
        "20008",
        2025,
        "contributions_received",
        Decimal("748643.94"),
    ),
    # §9.6's second amendment case. Amendments #1 to #3 state $2,600.00 itemized plus
    # $2,269.59 non-itemized; the original states $2,194.59 non-itemized.
    (
        FilerKind.candidate_committee,
        "15667",
        2024,
        "individuals_contributions",
        Decimal("4869.59"),
    ),
    # The special-election gap itself. This filer's true 2024 receipts across both
    # report series are $283,287.13 and the route returns the regular series alone, so
    # if this figure ever rises the route has started covering both series and §9.5's
    # whole exclusion needs revisiting.
    (
        FilerKind.candidate_committee,
        "18453",
        2024,
        "total_receipts",
        Decimal("317.20"),
    ),
)


# --- Checking it before anything is published ---------------------------------


def _comparable_missing_share(run: FilingsRun, baseline: Any) -> tuple[float, str]:
    """Compare the same requested years when January adds a reporting year.

    Keep the full check for a narrowed run, a gap or an incomplete baseline.
    The per-kind ceiling, published pairs, filing count and money checks still
    cover everything returned, including early figures in the added year.
    """
    previous = getattr(baseline, "years", None)
    if (
        not isinstance(previous, list)
        or not previous
        or not all(type(year) is int for year in previous)
        or previous != sorted(set(previous))
        or previous[-1] - previous[0] + 1 != len(previous)
        or run.years != [*previous, previous[-1] + 1]
        or not baseline.filer_count
        or (baseline.filing_count or 0) + baseline.filer_years_without_figures
        != baseline.filer_count * len(previous)
    ):
        return run.missing_figure_share, ""
    expected = {(f.registration_number, y) for f in run.filers for y in previous}
    reported = [
        (f.registration_number, f.filing_year)
        for f in run.filings
        if f.filing_year in previous
    ]
    empty = [key for key in run.without_figures if key[1] in previous]
    if (
        not expected
        or len(reported) + len(empty) != len(expected)
        or set(reported).union(empty) != expected
    ):
        return run.missing_figure_share, ""
    return len(empty) / len(expected), (
        f" for {previous[0]} through {previous[-1]} "
        f"({run.missing_figure_share:.2%} empty across all requested years)"
    )


def validate_filings(
    run: FilingsRun,
    baseline: Optional[Any],
    baseline_filer_years: Optional[set[tuple[str, int]]],
    *,
    operator_approved: bool,
    baseline_filers: Optional[dict[str, Optional[date]]] = None,
    waivers: FilingsWaivers = NO_FILINGS_WAIVERS,
    baseline_retained_filer_years: Optional[set[tuple[str, int]]] = None,
) -> list[Check]:
    """Compare a run against the published snapshot, and refuse what cannot be read.

    ``operator_approved`` says the run's exact record hash was named; ``waivers`` says
    which failed comparison checks, and for which registration/year pairs, that
    operator reviewed. A failed comparison is overridden only when both hold and the
    waiver covers every affected pair. ``baseline_retained_filer_years`` are the
    published filer-years that are themselves retained copies; one the Board still
    serves nothing for is carried forward, not lost again.

    ``operator_approved`` waives the comparison checks only, for an operator who has
    named the exact record hash they reviewed. It never waives a structural one: a
    response that did not parse, a label nobody knows, a value that is not money, and
    a share of empty answers above the ceiling are not judgement calls, and no flag
    lets one through.

    ``baseline_filers`` is every filer the published snapshot carries, with the
    termination date it holds for each. A published filer the Board's current register
    no longer lists is **retained, not lost** (D1 on #2344): its filer-years leave the
    lost-figures check and it is named on ``run.retained`` for ``publish_filings`` to
    copy forward with its own capture date.
    """
    checks: list[Check] = []
    listed_now = {filer.registration_number for filer in run.filers}
    former = (
        sorted(set(baseline_filers) - listed_now) if baseline_filers is not None else []
    )
    run.retained = former
    run.retained_dated = [
        registration
        for registration in former
        if (baseline_filers or {}).get(registration) is not None
        or registration in run.recent_terminations
    ]

    def add(
        name: str,
        ok: bool,
        detail: str,
        *,
        comparison: bool = False,
        qualifiers: Iterable[str] = (),
    ) -> None:
        if ok:
            checks.append(Check(name, "passed", detail))
            return
        if comparison and operator_approved:
            missing = waivers.uncovered(name, qualifiers)
            if missing is None:
                checks.append(
                    Check(
                        name,
                        "overridden",
                        f"{detail} — waived by an operator who named this record "
                        f"hash and {', '.join(waivers.keys_for(name))}",
                    )
                )
                return
            checks.append(
                Check(name, "failed", f"{detail}. Not waived: {', '.join(missing)}")
            )
            return
        checks.append(Check(name, "failed", detail))

    by_kind = {
        kind: sum(1 for filer in run.filers if filer.kind is kind) for kind in FilerKind
    }
    add(
        "every_registered_filer_list_was_read",
        all(count > 0 for count in by_kind.values()),
        ", ".join(f"{kind.value} {count}" for kind, count in by_kind.items())
        + ". An empty list is how this route answers a request missing "
        "data[params][0]=all, which returns the literal false",
    )
    add(
        "every_response_was_read",
        not run.errors,
        "; ".join(run.errors[:MAX_REPORTED_ERRORS])
        or f"{run.response_count:,} responses, every label known and every value typed",
    )
    per_kind = run.missing_figure_share_by_kind()
    over = [
        f"{kind.value} {share:.1%}"
        for kind, share in sorted(per_kind.items(), key=lambda item: item[0].value)
        if share > MAX_MISSING_FIGURE_SHARE_PER_KIND
    ]
    add(
        "no_filer_kind_came_back_mostly_empty",
        not over,
        (
            "above the "
            f"{MAX_MISSING_FIGURE_SHARE_PER_KIND:.0%} ceiling: {', '.join(over)}. "
            "Asking the wrong viewer for a filer's kind returns exactly this empty "
            "answer at HTTP 200, so a broken kind mapping reads as nobody of that kind "
            "having reported anything"
            if over
            else ", ".join(
                f"{kind.value} {share:.1%} empty"
                for kind, share in sorted(
                    per_kind.items(), key=lambda item: item[0].value
                )
            )
            or "no filers were asked about"
        ),
    )
    # Only the pinned filers this run actually asked about. A run narrowed with
    # --only-filers must not fail because it did not fetch a filer it was told to
    # leave out, and a full run asks about every filer in the directory so nothing is
    # skipped there. Skipped rather than passed, and counted in the detail, so a
    # narrowed run cannot read as having checked them.
    asked = {filing.registration_number for filing in run.filings} | {
        registration for registration, _ in run.without_figures
    }
    covered_years = {year for segment in run.segments for year in segment}
    applicable = [
        pinned
        for pinned in STANDING_TEST_FIGURES
        if pinned[1] in asked and pinned[2] in covered_years
    ]
    mismatched = [
        f"{registration} {year} {key} is {found} and should be {expected}"
        for _, registration, year, key, expected in applicable
        for found in [_figure_in_run(run, registration, year, key)]
        if found != expected
    ]
    skipped = len(STANDING_TEST_FIGURES) - len(applicable)
    if mismatched:
        add(
            "standing_test_filer_years_still_match",
            False,
            "; ".join(mismatched[:MAX_REPORTED_ERRORS])
            + ". Either a filer amended a closed year, which is ordinary and wants the "
            "figure updated in STANDING_TEST_FIGURES, or the route stopped resolving "
            "amendments the way it did, which is not. Read the Board's own documents "
            "before waiving this",
            comparison=True,
        )
    elif skipped:
        # **Not "passed".** Codex found this: with nothing applicable, there were no
        # mismatches, so the check reported success having compared nothing — and
        # `summary()` prints only checks that did not pass, so the line saying "0 pinned
        # figures" was invisible. A canary that cannot fire has not confirmed anything.
        checks.append(
            Check(
                "standing_test_filer_years_still_match",
                "not_run",
                f"{len(applicable)} of {len(STANDING_TEST_FIGURES)} pinned figures "
                f"could be checked; {skipped} belong to filers or years this run did "
                "not ask about, so the amendment-resolution canary did not fire",
            )
        )
    else:
        add(
            "standing_test_filer_years_still_match",
            True,
            f"all {len(applicable)} pinned figures unchanged, including both "
            "amendment-resolution cases",
            comparison=True,
        )
    # A pinned filer missing from the directory of a run that asked about everything is
    # not a skip, it is the directory having lost a filer we depend on. Structural,
    # because no hash may wave it through.
    if not run.narrowed:
        vanished = sorted(
            {
                registration
                for _, registration, _, _, _ in STANDING_TEST_FIGURES
                if registration not in asked
            }
        )
        add(
            "every_pinned_filer_is_still_in_the_directory",
            not vanished,
            f"{', '.join(vanished)} no longer appear in the Board's registered-filer "
            "lists, so the pinned figures that detect a changed amendment rule cannot "
            "be checked at all"
            if vanished
            else f"all {len({pinned[1] for pinned in STANDING_TEST_FIGURES})} pinned "
            "filers are still listed",
        )

    add(
        "previous_snapshot_to_compare_against",
        baseline is not None,
        "no filings snapshot is published yet, so there is nothing to compare "
        "against. Review the counts and publish by naming the record hash",
        comparison=True,
    )
    if baseline is None:
        return checks

    add(
        "filer_count_within_band",
        FILER_COUNT_BAND.contains(len(run.filers), baseline.filer_count or 0),
        f"{len(run.filers):,} registered filers against {baseline.filer_count:,} "
        "published",
        comparison=True,
    )
    add(
        "filing_count_within_band",
        FILING_COUNT_BAND.contains(len(run.filings), baseline.filing_count or 0),
        f"{len(run.filings):,} filer-years against {baseline.filing_count:,} published",
        comparison=True,
    )
    add(
        "reported_contributions_within_band",
        REPORTED_SUM_BAND.contains(
            float(run.reported_contributions_sum),
            float(baseline.reported_contributions_sum or 0),
        ),
        f"{run.reported_contributions_sum} against "
        f"{baseline.reported_contributions_sum} published",
        comparison=True,
    )
    was = baseline.filer_years_without_figures
    if was is not None and (baseline.filing_count or 0) + was > 0:
        published_share = was / ((baseline.filing_count or 0) + was)
        comparable_share, scope = _comparable_missing_share(run, baseline)
        add(
            "filer_years_without_figures_share_steady",
            abs(comparable_share - published_share) <= MISSING_FIGURE_SHARE_TOLERANCE,
            f"{comparable_share:.2%} of filer-years came back empty against "
            f"{published_share:.2%} published{scope}",
            comparison=True,
        )
    if baseline_filer_years is not None:
        now = {
            (filing.registration_number, filing.filing_year) for filing in run.filings
        }
        retained_now = set(former)
        already_retained = baseline_retained_filer_years or set()
        carried = sorted(
            pair
            for pair in (baseline_filer_years - now) & already_retained
            if pair[0] not in retained_now
        )
        # A committee can still appear on the register after closing. Only
        # retain an explicitly empty response in the closing year when the
        # register and the separate termination list name the same past date.
        # Never excuse a missing request, earlier year or other missing data.
        as_of = run.fetch_started_at.astimezone(ZoneInfo("America/Chicago")).date()
        confirmed = {
            (f.registration_number, f.termination_date.year)
            for f in run.filers
            if f.termination_date is not None
            and f.termination_date <= as_of
            and (not f.registration_date or f.registration_date <= f.termination_date)
            and run.termination_sources.get(f.registration_number) == {f.kind}
            and run.recent_terminations.get(f.registration_number) == f.termination_date
        }
        closed = (
            confirmed
            & set(run.without_figures)
            & (baseline_filer_years - now - already_retained)
        )
        run.closed_filer_years = sorted(closed)
        if closed:
            add(
                "closed_filer_years_retained",
                True,
                "Board register and termination list agree. Keeping original figures and dates for "
                + ", ".join(f"{number}/{year}" for number, year in sorted(closed)),
            )
        lost = sorted(
            (registration, year)
            for registration, year in baseline_filer_years - now
            if registration not in retained_now
            and (registration, year) not in already_retained
            and (registration, year) not in closed
        )
        run.carried_filer_years = carried
        add(
            "no_published_filer_year_lost_its_figures",
            not lost,
            (
                f"{len(lost)} filer-year(s) had figures and now have none: "
                + ", ".join(f"{registration} {year}" for registration, year in lost[:6])
                + ". Waiving a pair keeps its last figures with their own date"
            )
            if lost
            else f"all {len(baseline_filer_years):,} published filer-years still "
            "carry figures"
            + (f" ({len(former)} belong to retained former filers)" if former else "")
            + (
                f"; {len(carried)} retained filer-year(s) the Board still serves "
                "nothing for are carried forward"
                if carried
                else ""
            ),
            comparison=True,
            qualifiers=[f"{registration}/{year}" for registration, year in lost],
        )
        run.retained_filer_years = (
            lost if lost and checks[-1].status == "overridden" else []
        )
    if baseline_filers is not None:
        undated = [one for one in former if one not in set(run.retained_dated)]
        checks.append(
            Check(
                "former_filers_retained_with_their_own_copy_dates",
                "passed",
                (
                    f"{len(former)} published filer(s) are no longer on the Board's "
                    f"register and are retained: {len(run.retained_dated)} with a "
                    "termination date the Board supplies, "
                    f"{len(undated)} no longer listed with no date"
                    + (f" ({', '.join(undated[:10])})" if undated else "")
                    + (
                        ". Termination lists not read: "
                        + "; ".join(run.termination_list_errors)
                        if run.termination_list_errors
                        else ""
                    )
                )
                if former
                else "every published filer is still on the Board's register",
            )
        )
    return checks


def _figure_in_run(
    run: FilingsRun, registration_number: str, year: int, line_key: str
) -> Optional[Decimal]:
    for filing in run.filings:
        if (
            filing.registration_number == registration_number
            and filing.filing_year == year
        ):
            return filing.amounts.get(line_key)
    return None


# --- What the download loader's checks read -----------------------------------


@dataclass(frozen=True)
class FilingsContext:
    """The published filings, in the shape the download loader's 2 checks need.

    Read once per run rather than queried per filer, because both checks sweep every
    filer-year at once and neither has any use for a single one.
    """

    snapshot_id: uuid.UUID
    fetch_completed_at: datetime
    years: tuple[int, ...]
    known_registrations: frozenset[str]
    reported_contributions: dict[tuple[str, int], Decimal]
    #: The filing's own "Total expenditures" line, per filer-year. The filing's whole
    #: money-out figure — it includes money given to other committees, which the
    #: category lines do not sum to (§9.5, bundle 14) — and rule 12's second number
    #: for the money-out card, exactly as ``reported_contributions`` is for money in.
    reported_expenditures: dict[tuple[str, int], Decimal]
    reported_through: dict[tuple[str, int], date]
    # Filer-years the totals route cannot speak for, because the filer also filed a
    # special-election series that the route does not return. Excluded from the
    # reconciliation rather than failed by it: §9.5 measured the cause and §7 says
    # those years read "Not reported" until both series are assembled.
    special_election_filer_years: frozenset[tuple[str, int]]

    def contribution_cutoffs(self) -> dict[tuple[str, int], date]:
        """The date each filer-year's reported figure runs to, for filer-years we can
        compare at all."""
        return {
            filer_year: through
            for filer_year, through in self.reported_through.items()
            if filer_year not in self.special_election_filer_years
        }


def _fold_figure_rows(
    rows: Iterable[tuple[str, int, Any, Optional[date], str, Decimal]],
) -> tuple[
    dict[tuple[str, int], Decimal],
    dict[tuple[str, int], Decimal],
    dict[tuple[str, int], date],
]:
    """Turn filing-and-figure rows into the 3 per-filer-year dictionaries.

    The statewide reader uses the same CONTRIBUTION_LINE_KEYS mapping as the
    narrowed reported_totals_for query. Which lines add up to "contributions" differs by
    filer kind and deliberately excludes public subsidy, loan income and miscellaneous
    income; a second copy of that mapping is how the 2 readers would drift into
    disagreeing about one committee's own reported figure.
    """
    contributions: dict[tuple[str, int], Decimal] = {}
    expenditures: dict[tuple[str, int], Decimal] = {}
    through: dict[tuple[str, int], date] = {}
    for registration, year, kind, reported_through, line_key, amount in rows:
        filer_year = (registration, year)
        if reported_through is not None:
            through[filer_year] = reported_through
        if line_key in CONTRIBUTION_LINE_KEYS[kind]:
            contributions[filer_year] = (
                contributions.get(filer_year, Decimal("0")) + amount
            )
        if line_key == "total_expenditures":
            expenditures[filer_year] = (
                expenditures.get(filer_year, Decimal("0")) + amount
            )
    return contributions, expenditures, through


def filings_context(db: Session) -> Optional[FilingsContext]:
    """Read the live filings snapshot, or None when none is published.

    Every filer-year in the snapshot, which is what the download loader's own checks
    need. A request about one committee, or about the committees one page shows, reads
    ``reported_totals_for`` instead: this one returned 55,845 figure rows on the live
    snapshot, and a committee page was building all of them twice to print 2 numbers
    ([#1966](https://github.com/alethical-org/alethical/issues/1966)).
    """
    snapshot = live_filings_snapshot(db)
    if snapshot is None:
        return None
    registrations = frozenset(
        db.scalars(
            select(schema.CampaignFinanceFiler.registration_number).where(
                schema.CampaignFinanceFiler.snapshot_id == snapshot.id
            )
        ).all()
    )
    special = frozenset(
        (registration, year)
        for registration, year in db.execute(
            select(
                schema.CampaignFinanceFilingReport.registration_number,
                schema.CampaignFinanceFilingReport.filing_year,
            )
            .where(
                schema.CampaignFinanceFilingReport.snapshot_id == snapshot.id,
                schema.CampaignFinanceFilingReport.special_election.is_(True),
            )
            .distinct()
        ).all()
    )
    rows = db.execute(
        select(
            schema.CampaignFinanceFiling.registration_number,
            schema.CampaignFinanceFiling.filing_year,
            schema.CampaignFinanceFiling.filer_kind,
            schema.CampaignFinanceFiling.reported_through,
            schema.CampaignFinanceFilingFigure.line_key,
            schema.CampaignFinanceFilingFigure.amount,
        )
        .join(
            schema.CampaignFinanceFilingFigure,
            schema.CampaignFinanceFilingFigure.filing_id
            == schema.CampaignFinanceFiling.id,
        )
        .where(schema.CampaignFinanceFiling.snapshot_id == snapshot.id)
    ).all()
    contributions, expenditures, through = _fold_figure_rows(rows)
    return FilingsContext(
        snapshot_id=snapshot.id,
        fetch_completed_at=snapshot.fetch_completed_at,
        years=tuple(snapshot.years or ()),
        known_registrations=registrations,
        reported_contributions=contributions,
        reported_expenditures=expenditures,
        reported_through=through,
        special_election_filer_years=special,
    )


@dataclass(frozen=True)
class ReportedTotalsContext:
    """The filed figures for the committees one request is about, and nothing else.

    The same 4 dictionaries ``FilingsContext`` carries, read for named registration
    numbers and, where the caller names them, named years. What it deliberately leaves
    out is ``known_registrations`` -- every registration number in the snapshot -- which
    is the download loader's question and never a reader's.

    ``special_election_filer_years`` covers only the filer-years returned here. Both
    readers of it check it beside a figure this same read produced, so a filer-year with
    no filing of its own could never be looked up in it.
    """

    snapshot_id: uuid.UUID
    reported_contributions: dict[tuple[str, int], Decimal]
    reported_expenditures: dict[tuple[str, int], Decimal]
    reported_through: dict[tuple[str, int], date]
    special_election_filer_years: frozenset[tuple[str, int]]


def reported_totals_for(
    db: Session,
    registration_numbers: Iterable[str],
    years: Optional[Iterable[int]] = None,
) -> Optional[ReportedTotalsContext]:
    """What these committees' own filings report, for these years, in one statement.

    The narrow twin of ``filings_context``: same snapshot, same line-key rules
    (``CONTRIBUTION_LINE_KEYS``), same meaning -- a filer-year missing from the result is
    "not reported" and never a zero. It exists because reading every filing in
    Minnesota to answer about 1 committee was the largest cost on the committee page
    and the second largest on the races page
    ([#1966](https://github.com/alethical-org/alethical/issues/1966)).

    ``None`` when no filings snapshot is published, exactly as ``filings_context``
    returns ``None``, and a caller must render that as "not reported" rather than as a
    figure. An empty ``registration_numbers`` reads nothing and returns empty
    dictionaries, which is a different answer from ``None``: we hold a register and
    were asked about nobody.

    Whether a filer-year is a special-election one is read per filing rather than as a
    separate sweep, so the whole answer is one round trip.
    """
    snapshot = live_filings_snapshot(db)
    if snapshot is None:
        return None
    wanted = sorted({number for number in registration_numbers if number})
    wanted_years = tuple(sorted(set(years))) if years is not None else None
    memo = _pinned_read(db)
    held = memo.setdefault("reported_totals", {}) if memo is not None else {}
    key = (snapshot.id, tuple(wanted), wanted_years)
    if key in held:
        return held[key]
    if not wanted:
        return ReportedTotalsContext(
            snapshot_id=snapshot.id,
            reported_contributions={},
            reported_expenditures={},
            reported_through={},
            special_election_filer_years=frozenset(),
        )
    filing = schema.CampaignFinanceFiling
    report = schema.CampaignFinanceFilingReport
    special_series = (
        select(report.row_number)
        .where(
            report.snapshot_id == filing.snapshot_id,
            report.registration_number == filing.registration_number,
            report.filing_year == filing.filing_year,
            report.special_election.is_(True),
        )
        .exists()
    )
    figure = schema.CampaignFinanceFilingFigure
    contribution_line = or_(
        *(
            and_(filing.filer_kind == kind, figure.line_key.in_(keys))
            for kind, keys in CONTRIBUTION_LINE_KEYS.items()
        )
    )
    # Each filing is unique per snapshot, registration and year. Keep all its lines
    # in the group so dates and special-election coverage survive missing totals.
    # An empty filtered SUM is NULL; a filed zero remains exactly zero.
    statement = (
        select(
            filing.registration_number,
            filing.filing_year,
            filing.reported_through,
            func.sum(figure.amount).filter(contribution_line),
            func.sum(figure.amount).filter(figure.line_key == "total_expenditures"),
            special_series,
        )
        .join(figure, figure.filing_id == filing.id)
        .group_by(filing.id)
        .where(
            filing.snapshot_id == snapshot.id,
            filing.registration_number.in_(wanted),
        )
    )
    if wanted_years is not None:
        statement = statement.where(filing.filing_year.in_(wanted_years))
    contributions = {}
    expenditures = {}
    through = {}
    special = set()
    for reg, year, end, receipts, spent, is_special in db.execute(statement):
        filer_year = (reg, year)
        if receipts is not None:
            contributions[filer_year] = receipts
        if spent is not None:
            expenditures[filer_year] = spent
        if end is not None:
            through[filer_year] = end
        if is_special:
            special.add(filer_year)
    result = ReportedTotalsContext(
        snapshot_id=snapshot.id,
        reported_contributions=contributions,
        reported_expenditures=expenditures,
        reported_through=through,
        special_election_filer_years=frozenset(special),
    )
    if memo is not None:
        held[key] = result
    return result


# --- Writing it ---------------------------------------------------------------

# One key for the whole publish, so two overlapping runs queue instead of colliding.
# A different number from the download loader's, so a filings publish and a download
# publish do not block each other; they touch different tables and neither reads the
# other's rows inside its own transaction.
PUBLISH_LOCK_KEY = 610312263011
# How many superseded snapshots keep their rows. One, for exactly the reason the
# download loader keeps one: a request that resolved the previous snapshot a moment
# before a publish still finds its rows instead of an empty page, and a page renders
# an empty page as "this committee reported nothing".
KEEP_SUPERSEDED_GENERATIONS = 1


#: ``Session.info`` key under which a pinned read remembers its transaction.
_PINNED_READ = "campaign_finance_pinned_read"


def mark_pinned_read(db: Session) -> None:
    """Record that this transaction reads one instant of the database.

    Called by the API's ``pin_to_one_view`` straight after ``SET TRANSACTION ISOLATION
    LEVEL REPEATABLE READ``. Inside such a transaction the live-register pointer cannot
    move between statements, so ``live_filings_snapshot`` may answer from the first read
    rather than asking again: a committee page asked it 3 times and a legislator's money
    tab 6 times, at a round trip each (17 Sep 2026). The memo is keyed on the transaction
    object itself, so it dies with the transaction and a later one asks afresh.

    The loader never calls this. It publishes by moving the pointer with a statement and
    then reads the pointer back in the same session, and there the memo would hand it
    the register that was live *before* the publish -- the exact hazard the docstring
    below describes.
    """
    transaction = db.get_transaction()
    if transaction is not None:
        db.info[_PINNED_READ] = {"transaction": transaction}


def _pinned_read(db: Session) -> Optional[dict]:
    memo = db.info.get(_PINNED_READ)
    if memo is None or memo["transaction"] is not db.get_transaction():
        return None
    return memo


def pinned_memo(db: Session) -> Optional[dict]:
    """The memo of this pinned transaction, or ``None`` outside one.

    Anything a money read remembers for the rest of its request lives here, keyed by
    the reader that stored it: the live filings snapshot (``"snapshot"``), the
    committees' register rows (``"filers"``), the report catalogue
    (``"catalogued_reports"``), the release's withheld filer-years
    (``"withheld_filer_years"``), a committee-year's money rows (``"money_rows"``)
    and its stored verdicts (``"verdicts"``). The payment release
    (``"payment_release"``) and requested committees' filing totals
    (``"reported_totals"``) are reused under the same rule. Every entry is safe
    only because the transaction is ``REPEATABLE READ``: the database would answer identically anyway.
    """
    return _pinned_read(db)


def live_filings_snapshot(db: Session) -> Optional[Any]:
    """Which filings snapshot is live, read from the database rather than from memory.

    One statement, joining the pointer to the snapshot it names. Every money read calls
    this, several of them twice, and the database is in a different region from the
    server, so each round trip saved here is saved on every one of those pages
    ([#1966](https://github.com/alethical-org/alethical/issues/1966)). Inside a
    transaction marked by ``mark_pinned_read`` the first answer is reused, because a
    ``REPEATABLE READ`` transaction would read the same pointer again anyway.

    The pointer is never taken from the identity map: it is read as a join condition, so
    its value comes from the database on every call. ``populate_existing=True`` gives the
    snapshot the same treatment. Both matter for the same reason the download loader
    needs them: publishing moves the pointer with a statement rather than through the
    object, and this repo's session factory sets ``expire_on_commit=False``, so a caller
    still holding either object would get the value it had *before* the publish — and
    pruning on a stale pointer deletes the rows of the snapshot just published.

    ``None`` when no pointer row exists, when it names no snapshot, and when the snapshot
    it names is gone — the same 3 answers, because a caller can act on none of them.
    """
    memo = _pinned_read(db)
    if memo is not None and "snapshot" in memo:
        return memo["snapshot"]
    pointer = schema.CampaignFinanceFilingCurrentSnapshot
    snapshot = schema.CampaignFinanceFilingSnapshot
    live = db.execute(
        select(snapshot)
        .join(pointer, pointer.snapshot_id == snapshot.id)
        .where(pointer.id.is_(True))
        # Validation and failure bodies can be large. Keep measurements here:
        # register readers need its directory-copy date without another round trip.
        # A loader that needs the other diagnostics loads them explicitly.
        .options(
            defer(snapshot.validation_json),
            defer(snapshot.error_text),
        )
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if memo is not None:
        memo["snapshot"] = live
    return live


@dataclass(frozen=True)
class FilerRecord:
    """The columns of one register row that a money page reads about a committee.

    One projection of ``cf_filer`` for the 4 questions a legislator's money tab asks of
    it -- which kind of filer this is, which office it seeks, when it registered and
    whether it has closed -- so they ride on one read rather than 3 (17 Sep 2026).
    """

    registration_number: str
    kind: Any
    office: Optional[str]
    registration_date: Optional[date]
    termination_date: Optional[date]
    # When the Board answered about this filer, and which snapshot's run captured it
    # when it is retained from an earlier copy (D1, #2344). ``None`` for both on a
    # filer the current register lists, read in the live snapshot's own run.
    captured_at: Optional[datetime] = None
    retained_from_snapshot_id: Optional[uuid.UUID] = None

    @property
    def retained(self) -> bool:
        return self.retained_from_snapshot_id is not None


def filer_records(
    db: Session, registration_numbers: Iterable[str]
) -> dict[str, FilerRecord]:
    """Each committee's register row from the live snapshot, in one statement.

    A missing number is a missing key rather than a guessed row: the filer list we hold
    not carrying a committee is our gap, and a caller words it as ours. ``{}`` when no
    register is published, for the same reason.

    Inside a transaction marked by ``mark_pinned_read`` every row read is remembered,
    absence included, and a later call asks only about numbers not yet seen. A
    legislator's money tab read the same committee's row 3 times a year-request, once
    per module that needed one column of it, at a round trip each.
    """
    wanted = sorted({number for number in registration_numbers if number})
    if not wanted:
        return {}
    snapshot = live_filings_snapshot(db)
    if snapshot is None:
        return {}
    memo = _pinned_read(db)
    held: dict[str, Optional[FilerRecord]] = (
        memo.setdefault("filers", {}) if memo is not None else {}
    )
    missing = [number for number in wanted if number not in held]
    if missing:
        filer = schema.CampaignFinanceFiler
        rows = db.execute(
            select(
                filer.registration_number,
                filer.kind,
                filer.office,
                filer.registration_date,
                filer.termination_date,
                filer.captured_at,
                filer.retained_from_snapshot_id,
            ).where(
                filer.snapshot_id == snapshot.id,
                filer.registration_number.in_(missing),
            )
        ).all()
        for number in missing:
            held[number] = None
        for number, kind, office, registered, terminated, captured, source in rows:
            held[number] = FilerRecord(
                number, kind, office, registered, terminated, captured, source
            )
    return {
        number: record for number in wanted if (record := held.get(number)) is not None
    }


@dataclass(frozen=True)
class CataloguedReportRecord:
    """One report as the Board's catalogue lists it, with its version history."""

    filing_year: int
    report_name: Optional[str]
    special_election: bool
    effective_amendment_index: Optional[int]


def catalogued_reports_for(
    db: Session, registration_numbers: Iterable[str], years: Iterable[int]
) -> dict[tuple[str, int], tuple[CataloguedReportRecord, ...]]:
    """The reports the Board has scheduled for these committees in these years.

    One read for the whole product of numbers and years, and a filer-year with no
    catalogued report is present with an empty tuple, so a caller can tell "we asked"
    from "we did not". ``{}`` when no register is published.

    Two questions used to be asked of the same rows a round trip apart on every
    committee-year of a legislator's money tab: which reports are scheduled (the
    filing calendar) and how many times the year's report was corrected (the split's
    explanation of a figure that will not subtract). Inside a transaction marked by
    ``mark_pinned_read`` the rows read are remembered per filer-year, so whichever of
    the 2 asks first pays the trip and the other asks nothing.
    """
    numbers = sorted({number for number in registration_numbers if number})
    wanted_years = sorted({int(year) for year in years})
    if not numbers or not wanted_years:
        return {}
    snapshot = live_filings_snapshot(db)
    if snapshot is None:
        return {}
    memo = _pinned_read(db)
    held: dict[tuple[str, int], tuple[CataloguedReportRecord, ...]] = (
        memo.setdefault("catalogued_reports", {}) if memo is not None else {}
    )
    missing = [
        (number, year)
        for number in numbers
        for year in wanted_years
        if (number, year) not in held
    ]
    if missing:
        missing_numbers = sorted({number for number, _ in missing})
        missing_years = sorted({year for _, year in missing})
        report = schema.CampaignFinanceFilingReport
        rows = db.execute(
            select(
                report.registration_number,
                report.filing_year,
                report.report_name,
                report.special_election,
                report.effective_amendment_index,
            )
            .where(
                report.snapshot_id == snapshot.id,
                report.registration_number.in_(missing_numbers),
                report.filing_year.in_(missing_years),
            )
            .order_by(report.row_number)
        ).all()
        read: dict[tuple[str, int], list[CataloguedReportRecord]] = {
            (number, year): [] for number in missing_numbers for year in missing_years
        }
        for number, year, name, special, amendment in rows:
            read[(number, int(year))].append(
                CataloguedReportRecord(int(year), name, bool(special), amendment)
            )
        for key, found in read.items():
            held[key] = tuple(found)
    return {
        (number, year): held[(number, year)]
        for number in numbers
        for year in wanted_years
    }


def ensure_filings_pointer_row(db: Session) -> None:
    """``SELECT ... FOR UPDATE`` locks nothing when there is no row, so the very first
    two concurrent runs would not see each other without this."""
    db.execute(
        text(
            "INSERT INTO cf_filing_current (id, snapshot_id) VALUES (true, NULL) "
            "ON CONFLICT (id) DO NOTHING"
        )
    )
    db.commit()


def published_filers(db: Session, snapshot_id: uuid.UUID) -> dict[str, Optional[date]]:
    """Every filer a snapshot carries, with the termination date held for each."""
    return {
        registration: ended
        for registration, ended in db.execute(
            select(
                schema.CampaignFinanceFiler.registration_number,
                schema.CampaignFinanceFiler.termination_date,
            ).where(schema.CampaignFinanceFiler.snapshot_id == snapshot_id)
        ).all()
    }


def carried_filed_dates(db: Session, snapshot_id: uuid.UUID) -> dict[tuple, date]:
    """Unambiguous receipt dates in the old snapshot, keyed by report edition."""
    report = schema.CampaignFinanceFilingReport
    identity = (
        report.registration_number,
        report.filing_year,
        report.report_type,
        report.report_name,
        report.cut_off_date,
        report.special_election,
        report.effective_amendment_index,
    )
    rows = db.execute(
        select(*identity, func.min(report.filed_date))
        .where(
            report.snapshot_id == snapshot_id,
            report.filed_date.is_not(None),
            report.effective_amendment_index.is_not(None),
        )
        .group_by(*identity)
        .having(func.count(func.distinct(report.filed_date)) == 1)
    ).all()
    return {tuple(row[:-1]): row[-1] for row in rows}


def published_retained_filer_years(
    db: Session, snapshot_id: uuid.UUID
) -> set[tuple[str, int]]:
    """The filer-years of a snapshot that are themselves retained copies."""
    return {
        (registration, year)
        for registration, year in db.execute(
            select(
                schema.CampaignFinanceFiling.registration_number,
                schema.CampaignFinanceFiling.filing_year,
            ).where(
                schema.CampaignFinanceFiling.snapshot_id == snapshot_id,
                schema.CampaignFinanceFiling.retained_from_snapshot_id.is_not(None),
            )
        ).all()
    }


def published_filer_years(db: Session, snapshot_id: uuid.UUID) -> set[tuple[str, int]]:
    return {
        (registration, year)
        for registration, year in db.execute(
            select(
                schema.CampaignFinanceFiling.registration_number,
                schema.CampaignFinanceFiling.filing_year,
            ).where(schema.CampaignFinanceFiling.snapshot_id == snapshot_id)
        ).all()
    }


def find_filings_snapshot(db: Session, record_set_hash: str) -> Optional[Any]:
    if not record_set_hash:
        return None
    return db.scalars(
        select(schema.CampaignFinanceFilingSnapshot).where(
            schema.CampaignFinanceFilingSnapshot.record_set_hash == record_set_hash
        )
    ).one_or_none()


def record_filings_fetch(
    db: Session,
    run: FilingsRun,
    store: Any,
    archive_path: str,
    ingestion_run_id: Optional[uuid.UUID],
) -> tuple[uuid.UUID, bool]:
    """Store the archive and record the run, then commit — before any validation.

    Its own transaction for the same reason the download loader's is: a failure record
    written inside the transaction that later fails rolls back with it, which quietly
    turns "the bad run is on the record" into "the bad run never happened". A run whose
    responses could not be read is stored and recorded here too.
    """
    # A run with no hash could not be read, so it is never matched against an earlier
    # one: it gets its own snapshot row and its own retained archive.
    existing = find_filings_snapshot(db, run.record_set_hash)
    if existing is not None:
        # This run's archive is NOT uploaded, because one body is kept per distinct set
        # of figures rather than per run. So the run must stop describing its own
        # archive: the line numbers it collected belong to a file nobody kept, and
        # writing them would point every published figure at the wrong response in the
        # archive that *was* kept. The caller rebuilds from the retained one.
        run.archive_key = existing.object_key
        run.archive_hash = existing.compressed_hash
        run.archive_size = existing.compressed_byte_size
        run.response_count = existing.response_count or 0
        return existing.id, True
    key = archive_object_key(run.archive_hash or "")
    store.put_and_verify(key, archive_path, run.archive_hash)
    run.archive_key = key
    snapshot = schema.CampaignFinanceFilingSnapshot(
        fetch_started_at=run.fetch_started_at,
        fetch_completed_at=run.fetch_completed_at or datetime.now(UTC),
        status=SnapshotStatus.quarantined if run.errors else SnapshotStatus.fetched,
        record_set_hash=run.record_set_hash or None,
        years=list(run.years),
        segments=[list(segment) for segment in run.segments],
        filer_count=len(run.filers),
        report_count=len(run.reports),
        filing_count=len(run.filings),
        figure_count=run.figure_count,
        filer_years_without_figures=len(run.without_figures),
        reported_contributions_sum=run.reported_contributions_sum,
        measurements=_measurements_json(run),
        validation_json={},
        error_text="; ".join(run.errors[:MAX_REPORTED_ERRORS]) or None,
        ingestion_run_id=ingestion_run_id,
        object_key=key,
        compressed_hash=run.archive_hash,
        compressed_byte_size=run.archive_size,
        compression="gzip",
        response_count=run.response_count,
    )
    db.add(snapshot)
    try:
        db.commit()
    except IntegrityError:
        # Two runs can reach here with the same figures and both find nothing. The
        # unique index on the record hash decides, so the loser re-reads rather than
        # dying with a traceback.
        db.rollback()
        existing = find_filings_snapshot(db, run.record_set_hash)
        if existing is None:  # pragma: no cover - the index is what conflicted
            raise
        return existing.id, True
    return snapshot.id, False


def rebuild_run_from_retained_archive(
    db: Session,
    run: FilingsRun,
    snapshot: Any,
    store: Any,
    directory: str,
    *,
    allow_legacy_hash: bool = False,
) -> None:
    """Replace what this run collected with what the kept archive holds, and prove it.

    Needed whenever the figures were already on file, which is the **ordinary** path
    rather than an edge case: a first import quarantines for want of anything to compare
    against, and the operator's second run to publish it takes exactly this branch.

    The reason it cannot be skipped is the same one ``campaign_finance.py`` gives for
    rebuilding a pruned set's rows from its retained body: ``cf_filing.archive_line``
    points at a line of the archive we kept, and this run's own responses were numbered
    against an archive nobody kept. Two runs happen to make the same requests in the
    same order today; a run narrowed with ``--only-filers``, or one where a filer came
    back empty this time and not last time, numbers them differently, and then every
    published figure cites the wrong response.

    Three separate integrity checks, and the first version of this function claimed the
    third alone was "a full integrity check of the stored object". It was not, which
    Codex found at maximum reasoning effort: the record hash covered amounts only, so a
    retained response whose coverage date had been altered still matched, and the
    altered date was written beside a response hash that no longer described its own
    bytes. So all three are done here:

    1. **The compressed object hashes to what the snapshot recorded.** ``store.get``
       only writes bytes to disk; nothing in it verifies them.
    2. **Every archived response body hashes to the hash stored on its own line**, so a
       line cannot claim to be evidence for bytes it does not hold.
    3. **The rebuilt records hash to the snapshot's record hash**, which now covers every
       stored fact rather than the money alone.
    """
    if not snapshot.object_key:
        raise CampaignFinanceFilingsRefusal(
            f"filings snapshot {snapshot.id} holds these figures but kept no archive, "
            "so a published figure could not be traced to the response it came from."
        )
    compressed_path = os.path.join(directory, "retained.jsonl.gz")
    filers: list[DirectoryFiler] = []
    reports: list[CatalogueReport] = []
    rebuilt: list[ParsedFiling] = []
    empties: list[tuple[str, int]] = []
    errors: list[str] = []
    directory_completed: list[datetime] = []
    # Reading the object is itself a check on it. A truncated or damaged archive fails
    # inside gzip or inside json, and letting either escape as a stdlib error would hand
    # an operator a stack trace instead of the name of the object that is broken.
    try:
        store.get(snapshot.object_key, compressed_path)
        stored_hash = sha256_of_file(compressed_path)
        if snapshot.compressed_hash and stored_hash != snapshot.compressed_hash:
            raise CampaignFinanceFilingsRefusal(
                f"the kept archive {snapshot.object_key} hashes to {stored_hash} and "
                f"filings snapshot {snapshot.id} recorded {snapshot.compressed_hash}. "
                "The stored bytes are not the ones we vouched for, so nothing in them "
                "may be republished. Investigate the store; this archive is the only "
                "record of what the Board served on that date"
            )
        with gzip.open(compressed_path, "rt", encoding="utf-8") as handle:
            records = [json.loads(line) for line in handle if line.strip()]
    except CampaignFinanceFilingsRefusal:
        raise
    except Exception as error:
        raise CampaignFinanceFilingsRefusal(
            f"the kept archive {snapshot.object_key} for filings snapshot "
            f"{snapshot.id} could not be read back, so no figure in it can be traced "
            f"to a response: {type(error).__name__}: {error}. The archive is the only "
            "record of what the Board served on that date, so investigate the store "
            "rather than re-running over it"
        ) from error

    # Line by line, the bytes must hash to the hash that line carries. Checked once
    # here rather than per use, so a line that is not evidence for its own bytes is
    # named as that rather than reappearing later as "this response is not an object".
    for record in records:
        body = _bytes_of(record)
        if body is None:
            errors.append(
                f"line {record.get('line')} of the kept archive does not hash to the "
                f"fingerprint recorded on it ({record.get('sha256')}), so it is not "
                "evidence for anything read from it"
            )

    for record in records:
        what = record.get("what") or ""
        if not what.startswith("directory:"):
            continue
        kind = FilerKind(what.split(":", 1)[1])
        directory_completed.append(datetime.fromisoformat(record["completed_at"]))
        payload = _payload_of(record)
        found, problems = parse_directory_payload(payload, kind)
        filers.extend(found)
        errors.extend(problems)
    kind_by_registration = {filer.registration_number: filer.kind for filer in filers}

    terminations: dict[str, date] = {}
    termination_sources: dict[str, set[FilerKind]] = {}
    termination_errors: list[str] = []
    for record in records:
        what = record.get("what") or ""
        if not what.startswith("terminations:"):
            continue
        kind = FilerKind(what.split(":", 1)[1])
        if int(record.get("status") or 0) != 200:
            termination_errors.append(
                f"the {TERMINATIONS_ACTION_BY_KIND[kind]} list answered HTTP "
                f"{record.get('status')}"
            )
            continue
        dated, problems = parse_terminations_payload(_payload_of(record), kind)
        for number in dated:
            termination_sources.setdefault(number, set()).add(kind)
        terminations.update(dated)
        termination_errors.extend(problems)

    for record in records:
        what = record.get("what") or ""
        registration = record.get("registration") or record.get("form", {}).get(
            "id", ""
        )
        kind = kind_by_registration.get(registration)
        if kind is None:
            if what in ("catalogue", "figures"):
                errors.append(
                    f"the kept archive holds a {what} response for {registration!r}, "
                    "which its own directory lists do not name"
                )
            continue
        payload = _payload_of(record)
        if what == "catalogue":
            found_reports, problems = parse_catalogue_payload(payload, registration)
            reports.extend(found_reports)
            errors.extend(problems)
            continue
        if what != "figures":
            continue
        segment = tuple(record.get("segment") or ())
        if len(segment) != 2:
            errors.append(
                f"the kept archive's figures response for {registration} names no "
                "2-year segment, so its years cannot be checked against the request"
            )
            continue
        tab = parse_financial_tab(payload, kind, list(segment))
        errors.extend(f"{registration}: {problem}" for problem in tab.errors)
        # The filer-years the Board had nothing for, rebuilt by the same rule the fetch
        # uses: counted only for a year that was asked for, because one request brings
        # back both years of its segment and the extra one was never requested.
        #
        # Rebuilt rather than inherited so this function's output depends only on the
        # archive. Today's caller has just fetched and already holds the same list, so
        # leaving it alone would happen to work — which is exactly why it is done here:
        # ``publish_stored_filings`` publishes without fetching at all, and there the
        # run object has nothing to inherit. "This filer-year reported nothing" is a
        # fact the record hash covers, so a run missing them hashes differently from the
        # run that stored them and refuses itself.
        for year in segment:
            if year in run.years and year not in tab.years:
                empties.append((registration, int(year)))
        for year, block in sorted(tab.years.items()):
            rebuilt.append(
                ParsedFiling(
                    registration_number=registration,
                    kind=kind,
                    filing_year=year,
                    segment=(int(segment[0]), int(segment[1])),
                    block_heading=block.heading,
                    reported_through=block.reported_through,
                    amounts=block.amounts,
                    served_labels=block.served_labels,
                    response_hash=record["sha256"],
                    # The archive's own line number, which is the whole point.
                    archive_line=int(record["line"]),
                )
            )

    was = run.record_set_hash
    run.filers = filers
    run.directory_fetch_completed_at = max(directory_completed, default=None)
    run.reports = reports
    run.filings = rebuilt
    run.without_figures = empties
    run.recent_terminations = terminations
    run.termination_sources = termination_sources
    run.termination_list_errors = termination_errors
    run.errors = errors
    run.compute_record_set_hash()
    if (
        allow_legacy_hash
        and not errors
        and run.record_set_hash != snapshot.record_set_hash
    ):
        # Only an explicit replay of a named archive can use the old digest.
        # Still validate the actual sources reconstructed from its checked bytes.
        run.compute_record_set_hash(include_termination_sources=False)
    if errors or run.record_set_hash != snapshot.record_set_hash:
        raise CampaignFinanceFilingsRefusal(
            f"the kept archive {snapshot.object_key} no longer reproduces the figures "
            f"recorded against filings snapshot {snapshot.id}. Refusing to publish "
            "figures we cannot trace: "
            + ("; ".join(errors[:MAX_REPORTED_ERRORS]) or f"hash was {was}")
        )


def _bytes_of(record: dict) -> Optional[bytes]:
    """One archived response's exact bytes, or None if they do not match their hash.

    A line is the evidence for every figure read from it, and evidence that does not
    match its own fingerprint is not evidence. Separate from ``_payload_of`` so the
    caller can say *which* of the two went wrong: bytes that fail their hash and bytes
    that are not JSON are different problems with different causes.
    """
    try:
        body = base64.b64decode(record["body_base64"])
    except (KeyError, ValueError):
        return None
    if hashlib.sha256(body).hexdigest() != record.get("sha256"):
        return None
    return body


def _payload_of(record: dict) -> Any:
    """One archived response's body, back as the object it was."""
    body = _bytes_of(record)
    if body is None:
        return None
    try:
        return json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None


def _measurements_json(run: FilingsRun) -> dict:
    return {
        "requested_filers": run.requested_filers,
        "directory_fetch_completed_at": (
            run.directory_fetch_completed_at.isoformat()
            if run.directory_fetch_completed_at is not None
            else None
        ),
        "filers_by_kind": {
            kind.value: sum(1 for filer in run.filers if filer.kind is kind)
            for kind in FilerKind
        },
        "filings_by_year": {
            str(year): sum(1 for filing in run.filings if filing.filing_year == year)
            for year in sorted({filing.filing_year for filing in run.filings})
        },
        "missing_figure_share": round(run.missing_figure_share, 6),
        "filer_years_without_figures": [
            f"{registration}:{year}" for registration, year in run.without_figures[:200]
        ],
        "errors": run.errors[:50],
    }


def publish_filings(
    db: Session,
    run: FilingsRun,
    *,
    ingestion_run_id: Optional[uuid.UUID],
    notes: Optional[str],
    approved_hash: Optional[str] = None,
    waivers: FilingsWaivers = NO_FILINGS_WAIVERS,
    expected_baseline_snapshot_id: Optional[uuid.UUID] = None,
) -> uuid.UUID:
    """Write the rows and move the live pointer, in one transaction.

    The pointer is taken with ``FOR UPDATE``, the live snapshot re-read inside the
    lock, a candidate whose fetch window opened before it refused, **and the comparison
    checks re-run against what is live now** — because being newer is not the same as
    having been compared. Without the re-run, two overlapping runs each compare against
    the same older snapshot and the second publishes numbers that were never measured
    against anything that was ever live.
    """
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": PUBLISH_LOCK_KEY})
    pointer = db.execute(
        text("SELECT snapshot_id FROM cf_filing_current WHERE id = true FOR UPDATE")
    ).one_or_none()
    current_id = pointer[0] if pointer is not None else None
    current = (
        db.get(schema.CampaignFinanceFilingSnapshot, current_id, populate_existing=True)
        if current_id
        else None
    )
    # 2 runs that read the same figures share 1 snapshot. If the other one published it
    # while this one ran, the figures are already live and rewriting them would replace
    # the rows readers are using, and drop the filers kept from earlier registers and
    # the filing dates filled in since, because both are only carried forward below
    # when the live snapshot and this one differ.
    if current is not None and current.id == run.snapshot_id:
        run.unchanged = True
        db.commit()
        return current.id
    if current is not None and current.fetch_started_at > run.fetch_started_at:
        raise CampaignFinanceFilingsRefusal(
            "Refusing to publish: the live filings snapshot was fetched starting "
            f"{current.fetch_started_at.isoformat()}, after this run started "
            f"{run.fetch_started_at.isoformat()}. Replacing newer figures with older "
            "ones is the one thing the pointer row exists to prevent."
        )
    if expected_baseline_snapshot_id is not None and (
        (current.id if current is not None else None) != expected_baseline_snapshot_id
    ):
        raise CampaignFinanceFilingsRefusal(
            "Refusing to publish: the checks and the operator's waivers were made "
            f"against filings snapshot {expected_baseline_snapshot_id}, and "
            f"{current.id if current is not None else 'none'} is live now. Re-run to "
            "compare against what is actually published."
        )
    rechecked = validate_filings(
        run,
        current,
        published_filer_years(db, current.id) if current is not None else None,
        operator_approved=bool(
            run.record_set_hash and run.record_set_hash == (approved_hash or "")
        ),
        baseline_filers=published_filers(db, current.id)
        if current is not None
        else None,
        waivers=waivers,
        baseline_retained_filer_years=(
            published_retained_filer_years(db, current.id)
            if current is not None
            else None
        ),
    )
    failed = [check for check in rechecked if check.blocks_publication]
    if failed:
        raise CampaignFinanceFilingsRefusal(
            "Refusing to publish: this run passed its checks against the snapshot that "
            "was live when it started and fails them against the one that is live now, "
            "so another run published in between. "
            + "; ".join(f"{check.name}: {check.detail}" for check in failed)
            + ". Re-run to compare against what is actually published."
        )
    run.checks = rechecked

    snapshot = db.get(schema.CampaignFinanceFilingSnapshot, run.snapshot_id)
    if snapshot is None:  # pragma: no cover - written moments ago
        raise CampaignFinanceFilingsRefusal(
            "the filings snapshot vanished before publish"
        )
    if snapshot.record_set_hash != run.record_set_hash:  # pragma: no cover
        raise CampaignFinanceFilingsRefusal(
            f"filings snapshot {snapshot.id} no longer holds the figures this run "
            "validated"
        )

    # Keep the publication lock while rolling back partial candidate rows.
    # A missing required copy must leave durable evidence, never a half-load.
    candidate_rows = db.begin_nested()
    # Rewritten rather than assumed absent: a snapshot whose rows were pruned and is
    # being published again reaches here with a `loaded` status and no rows.
    for table in (
        schema.CampaignFinanceFilingFigure,
        schema.CampaignFinanceFiling,
        schema.CampaignFinanceFilingReport,
        schema.CampaignFinanceFiler,
    ):
        if table is schema.CampaignFinanceFilingFigure:
            db.execute(
                delete(table).where(
                    table.filing_id.in_(
                        select(schema.CampaignFinanceFiling.id).where(
                            schema.CampaignFinanceFiling.snapshot_id == snapshot.id
                        )
                    )
                )
            )
        else:
            db.execute(delete(table).where(table.snapshot_id == snapshot.id))

    for filer in run.filers:
        db.add(
            schema.CampaignFinanceFiler(
                snapshot_id=snapshot.id,
                registration_number=filer.registration_number,
                kind=filer.kind,
                name=filer.name,
                candidate_name=filer.candidate_name,
                party=filer.party,
                office=filer.office,
                district=filer.district,
                registration_date=filer.registration_date,
                termination_date=filer.termination_date,
                is_incumbent=filer.is_incumbent,
                # The snapshot's own fetch window, not this run's: a stored set is
                # published by a later run whose clock says nothing about when the
                # Board answered.
                captured_at=snapshot.fetch_completed_at,
                retained_from_snapshot_id=None,
                termination_source=(
                    TERMINATION_FROM_REGISTER if filer.termination_date else None
                ),
            )
        )
    # The catalogue serves no filing date; ``filed_date`` comes from a separate read of
    # the report document (``scripts/backfill_campaign_finance_filed_dates.py``, #1670)
    # and used to be lost on every replacement: 3,735 of 36,655 report rows carried one
    # on 12 Aug 2026 and 37 of 37,214 after the 23 Sep refresh (#2344). It is a fact
    # about the document, keyed by the document's own identity (filer, year, type, name,
    # period end, election type and effective version), so it is carried forward when the new
    # catalogue lists that same version. A changed effective version is a different
    # document and starts blank, as it should. Never filled from ``cut_off_date``: a
    # period end relabelled as a filing date is a fabricated fact about a committee.
    filed_dates = (
        carried_filed_dates(db, current.id)
        if current is not None and current.id != snapshot.id
        else {}
    )
    for row_number, report in enumerate(run.reports, start=1):
        db.add(
            schema.CampaignFinanceFilingReport(
                snapshot_id=snapshot.id,
                row_number=row_number,
                registration_number=report.registration_number,
                filing_year=report.filing_year,
                report_type=report.report_type,
                report_name=report.report_name,
                cut_off_date=report.cut_off_date,
                special_election=report.special_election,
                effective_amendment_index=report.effective_amendment_index,
                amendment_count=report.amendment_count,
                filed_date=filed_dates.get(
                    (
                        report.registration_number,
                        report.filing_year,
                        report.report_type,
                        report.report_name,
                        report.cut_off_date,
                        report.special_election,
                        report.effective_amendment_index,
                    )
                ),
            )
        )
    # Let the relationship bind each amount to its parent. Flush bounded
    # groups inside the same savepoint, including the final short group,
    # so the retention checks see every row before the pointer can move.
    for batch in itertools.batched(run.filings, FILING_BATCH_SIZE):
        for filing in batch:
            row = schema.CampaignFinanceFiling(
                snapshot_id=snapshot.id,
                registration_number=filing.registration_number,
                filer_kind=filing.kind,
                filing_year=filing.filing_year,
                segment_start=filing.segment[0],
                segment_end=filing.segment[1],
                block_heading=filing.block_heading,
                reported_through=filing.reported_through,
                response_hash=filing.response_hash,
                archive_line=filing.archive_line,
                captured_at=snapshot.fetch_completed_at,
                retained_from_snapshot_id=None,
            )
            for line_key, amount in filing.amounts.items():
                row.figures.append(
                    schema.CampaignFinanceFilingFigure(
                        line_key=line_key,
                        label_as_served=filing.served_labels.get(line_key, ""),
                        amount=amount,
                    )
                )
            db.add(row)
        db.flush()

    retained = (
        retain_former_filers(
            db,
            source=current,
            target_snapshot_id=snapshot.id,
            run=run,
            next_report_row_number=len(run.reports) + 1,
            terminations_snapshot_id=snapshot.id,
        )
        if current is not None and current.id != snapshot.id
        else 0
    )
    pairs = [
        *run.retained_filer_years,
        *run.carried_filer_years,
        *run.closed_filer_years,
    ]
    retained_years = retain_filer_years(
        db,
        target_snapshot_id=snapshot.id,
        pairs=pairs,
        exclude_snapshot_id=snapshot.id,
    )

    if retained_years != len(pairs):
        candidate_rows.rollback()
        reason = "A required older filing could not be retained"
        run.checks.append(Check("all_required_years_retained", "failed", reason))
        if snapshot.status != SnapshotStatus.loaded:
            quarantine_filings(db, run)
        raise CampaignFinanceFilingsRefusal(reason)
    candidate_rows.commit()

    snapshot.status = SnapshotStatus.loaded
    snapshot.validation_json = {"checks": [check.as_json() for check in run.checks]}
    snapshot.error_text = None
    snapshot.measurements = {
        **(snapshot.measurements or {}),
        "retained_former_filers": retained,
        "retained_former_filers_dated": len(run.retained_dated),
        "retained_filer_years": [
            f"{registration}/{year}" for registration, year in run.retained_filer_years
        ],
        "closed_filer_years": [
            f"{registration}/{year}" for registration, year in run.closed_filer_years
        ],
        "carried_filer_years": len(run.carried_filer_years),
        "retained_filer_year_rows": retained_years,
    }
    if notes:
        snapshot.measurements = {**(snapshot.measurements or {}), "notes": notes}
    # The snapshot this one replaces keeps its `loaded` status and its rows until
    # `prune_filings` takes them, so the pointer alone says which set is live. There is
    # deliberately no "superseded" status here: a status saying loaded with no rows is
    # the one state that would be reused as "unchanged" and publish nothing.
    db.execute(
        text("UPDATE cf_filing_current SET snapshot_id = :snapshot WHERE id = true"),
        {"snapshot": snapshot.id},
    )
    # Keep the retry work durable even if pruning or the caller dies next.
    from alethical.pipeline.campaign_finance_refresh import stage_publication_followups
    from alethical.pipeline.cache_purge import when_a_filings_release_lands

    stage_publication_followups(db, when_a_filings_release_lands())
    db.commit()
    run.published = True
    return snapshot.id


TERMINATION_FROM_REGISTER = "register"
TERMINATION_FROM_RECENT_LIST = "recent-terminations-list"


def retain_former_filers(
    db: Session,
    *,
    source: Any,
    target_snapshot_id: uuid.UUID,
    run: FilingsRun,
    next_report_row_number: int,
    terminations_snapshot_id: Optional[uuid.UUID] = None,
) -> int:
    """Copy every published filer the Board's register no longer lists into the new
    snapshot, with its rows, figures, report versions and its own capture date.

    D1 on [#2344](https://github.com/alethical-org/alethical/issues/2344): a committee
    that leaves the register keeps its page rather than vanishing from ours, and nothing
    is invented about why it left. Three rules, each carried by a column:

    * ``captured_at`` is the day the Board answered about this filer, copied forward
      unchanged, so a retained figure never reads as copied today. A row from before
      this column existed takes its snapshot's fetch-completion time, which is the date
      every page printed for it then.
    * ``retained_from_snapshot_id`` names the snapshot whose run captured the filer,
      copied forward unchanged, so ``cf_filing.archive_line`` still points into the
      archive that holds the response. It is the one fact that says a row is retained.
    * ``termination_date`` is the date we held, else the Board's recent-terminations
      list, else nothing. A retained filer with no date is one the register no longer
      lists, and a page says exactly that.

    The set to copy is decided against ``source``, the snapshot that is live inside the
    publish lock, by the same rule ``validate_filings`` reported on: every filer it
    carries that ``run.filers`` does not. Retention therefore survives any number of
    refreshes: a filer retained in the source is copied again with its original date.
    """
    listed_now = {filer.registration_number for filer in run.filers}
    filer_table = schema.CampaignFinanceFiler
    former_rows = (
        db.execute(
            select(filer_table).where(
                filer_table.snapshot_id == source.id,
                filer_table.registration_number.not_in(listed_now)
                if listed_now
                else True,
            )
        )
        .scalars()
        .all()
    )
    if not former_rows:
        return 0
    former = {row.registration_number for row in former_rows}
    for row in former_rows:
        # A termination date learned from the Board's recent-terminations list names
        # the snapshot whose archive holds that list, so the date has its own source
        # evidence and never appears supported by the older register row alone.
        from_list = (
            row.termination_date is None
            and row.registration_number in run.recent_terminations
        )
        db.add(
            schema.CampaignFinanceFiler(
                snapshot_id=target_snapshot_id,
                registration_number=row.registration_number,
                kind=row.kind,
                name=row.name,
                candidate_name=row.candidate_name,
                party=row.party,
                office=row.office,
                district=row.district,
                registration_date=row.registration_date,
                termination_date=(
                    row.termination_date
                    or run.recent_terminations.get(row.registration_number)
                ),
                is_incumbent=row.is_incumbent,
                captured_at=row.captured_at or source.fetch_completed_at,
                retained_from_snapshot_id=row.retained_from_snapshot_id or source.id,
                termination_source=(
                    f"{TERMINATION_FROM_RECENT_LIST}:{terminations_snapshot_id}"
                    if from_list
                    else (
                        row.termination_source
                        or (TERMINATION_FROM_REGISTER if row.termination_date else None)
                    )
                ),
            )
        )
    report_table = schema.CampaignFinanceFilingReport
    reports = (
        db.execute(
            select(report_table)
            .where(
                report_table.snapshot_id == source.id,
                report_table.registration_number.in_(former),
            )
            .order_by(report_table.row_number)
        )
        .scalars()
        .all()
    )
    row_number = next_report_row_number
    for report in reports:
        db.add(
            schema.CampaignFinanceFilingReport(
                snapshot_id=target_snapshot_id,
                row_number=row_number,
                registration_number=report.registration_number,
                filing_year=report.filing_year,
                report_type=report.report_type,
                report_name=report.report_name,
                cut_off_date=report.cut_off_date,
                special_election=report.special_election,
                effective_amendment_index=report.effective_amendment_index,
                amendment_count=report.amendment_count,
                filed_date=report.filed_date,
            )
        )
        row_number += 1
    filing_table = schema.CampaignFinanceFiling
    filings = (
        db.execute(
            select(filing_table).where(
                filing_table.snapshot_id == source.id,
                filing_table.registration_number.in_(former),
            )
        )
        .scalars()
        .all()
    )
    for filing in filings:
        _copy_filing(
            db,
            filing,
            target_snapshot_id=target_snapshot_id,
            captured_at=filing.captured_at or source.fetch_completed_at,
            retained_from_snapshot_id=filing.retained_from_snapshot_id or source.id,
        )
    return len(former_rows)


def _copy_filing(
    db: Session,
    filing: Any,
    *,
    target_snapshot_id: uuid.UUID,
    captured_at: Optional[datetime],
    retained_from_snapshot_id: Optional[uuid.UUID],
) -> None:
    copy = schema.CampaignFinanceFiling(
        snapshot_id=target_snapshot_id,
        registration_number=filing.registration_number,
        filer_kind=filing.filer_kind,
        filing_year=filing.filing_year,
        segment_start=filing.segment_start,
        segment_end=filing.segment_end,
        block_heading=filing.block_heading,
        reported_through=filing.reported_through,
        response_hash=filing.response_hash,
        archive_line=filing.archive_line,
        captured_at=captured_at,
        retained_from_snapshot_id=retained_from_snapshot_id,
    )
    db.add(copy)
    db.flush()
    for figure in filing.figures:
        db.add(
            schema.CampaignFinanceFilingFigure(
                filing_id=copy.id,
                line_key=figure.line_key,
                label_as_served=figure.label_as_served,
                amount=figure.amount,
            )
        )


def newest_held_filing(
    db: Session,
    registration_number: str,
    filing_year: int,
    *,
    exclude_snapshot_id: Optional[uuid.UUID] = None,
) -> Optional[Any]:
    """The newest figures we hold for a filer-year, from any loaded snapshot with rows.

    Newest by the snapshot's fetch window. A retained copy carries its original capture
    date, so a copy and its original rank the same and either answers the same figures.
    """
    filing = schema.CampaignFinanceFiling
    snapshot = schema.CampaignFinanceFilingSnapshot
    statement = (
        select(filing)
        .join(snapshot, snapshot.id == filing.snapshot_id)
        .where(
            filing.registration_number == registration_number,
            filing.filing_year == filing_year,
            snapshot.status == SnapshotStatus.loaded,
        )
        .order_by(snapshot.fetch_completed_at.desc())
        .limit(1)
    )
    if exclude_snapshot_id is not None:
        statement = statement.where(filing.snapshot_id != exclude_snapshot_id)
    return db.execute(statement).scalars().first()


def retain_filer_years(
    db: Session,
    *,
    target_snapshot_id: uuid.UUID,
    pairs: Sequence[tuple[str, int]],
    exclude_snapshot_id: Optional[uuid.UUID] = None,
) -> int:
    """Copy the newest held figures for each named filer-year into the target snapshot,
    with the date they were read and the snapshot whose run read them.

    Per filer-year provenance, because one committee can carry a 2026 figure read on
    12 Aug beside 2024 and 2025 figures read on 23 Sep, and a committee-wide date would
    misdate one of them. This helper counts actual copies. The publisher requires
    one copy per pair or rolls back the candidate rows and holds publication.
    """
    copied = 0
    for registration, year in pairs:
        held = newest_held_filing(
            db, registration, year, exclude_snapshot_id=exclude_snapshot_id
        )
        if held is None:
            continue
        origin = db.get(schema.CampaignFinanceFilingSnapshot, held.snapshot_id)
        _copy_filing(
            db,
            held,
            target_snapshot_id=target_snapshot_id,
            captured_at=held.captured_at
            or (origin.fetch_completed_at if origin is not None else None),
            retained_from_snapshot_id=held.retained_from_snapshot_id
            or held.snapshot_id,
        )
        copied += 1
    return copied


def restore_lost_filer_years(
    db: Session,
    pairs: Sequence[tuple[str, int]],
    *,
    decision: str,
    log=print,
) -> int:
    """Put back, into the published snapshot, figures for filer-years it lacks but an
    earlier snapshot still holds, dated to when they were read.

    The one-time forward correction for a filer-year that was dropped before retention
    existed (Harding, Zac Gov Committee 19448's 2026, [#2344]). Additive and reversible:
    the copied rows are the only change, and deleting them puts the snapshot back as it
    was. Under the publish lock, so it cannot interleave with a publish. Refuses a pair
    the published snapshot already carries, and skips a pair nothing holds.
    """
    if not decision.strip():
        raise CampaignFinanceFilingsRefusal(
            "Refusing to restore: --decision is required, so the snapshot's notes say "
            "why these figures were put back and where the evidence is."
        )
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": PUBLISH_LOCK_KEY})
    live = live_filings_snapshot(db)
    if live is None:
        raise CampaignFinanceFilingsRefusal("no filings snapshot is published")
    present = published_filer_years(db, live.id)
    to_restore = []
    for registration, year in pairs:
        if (registration, year) in present:
            raise CampaignFinanceFilingsRefusal(
                f"Refusing to restore {registration}/{year}: the published snapshot "
                "already carries figures for it"
            )
        to_restore.append((registration, year))
    copied = retain_filer_years(
        db, target_snapshot_id=live.id, pairs=to_restore, exclude_snapshot_id=live.id
    )
    restored = [f"{r}/{y}" for r, y in to_restore]
    live.measurements = {
        **(live.measurements or {}),
        "restored_filer_years": [
            *((live.measurements or {}).get("restored_filer_years") or []),
            *restored,
        ],
        "notes": (
            ((live.measurements or {}).get("notes") or "")
            + f"\nrestored {copied} filer-year(s) {', '.join(restored)} from earlier "
            f"snapshots on {datetime.now(UTC).isoformat()}: {decision.strip()}"
        ).strip(),
    }
    if copied:
        from alethical.pipeline.campaign_finance_refresh import (
            stage_publication_followups,
        )
        from alethical.pipeline.cache_purge import when_a_filings_release_lands

        stage_publication_followups(db, when_a_filings_release_lands())
    db.commit()
    log(f"restored {copied} of {len(to_restore)} filer-year(s) into snapshot {live.id}")
    return copied


def prune_filings(db: Session) -> tuple[int, int]:
    """Delete the rows of every filings snapshot the live pointer does not name.

    Takes the same lock ``publish_filings`` takes, which is what makes it safe outside
    the publish transaction: without it, this transaction can read the pointer, build
    its keep-list, and then have a newer snapshot commit in the gap — and the newer
    snapshot is absent from the list already built, so this would delete the rows of
    the set that is live.
    """
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": PUBLISH_LOCK_KEY})
    live = live_filings_snapshot(db)
    # Newest first by the data's own recency rather than by when the row was written,
    # so a run that fetched older figures and published later cannot displace a newer
    # set from the one spare generation.
    loaded = db.scalars(
        select(schema.CampaignFinanceFilingSnapshot)
        .where(schema.CampaignFinanceFilingSnapshot.status == SnapshotStatus.loaded)
        .order_by(schema.CampaignFinanceFilingSnapshot.fetch_completed_at.desc())
    ).all()
    releases = db.scalars(
        select(schema.CampaignFinanceRelease).where(
            schema.CampaignFinanceRelease.status
            == schema.CampaignFinanceReleaseStatus.published
        )
    ).all()
    releases += db.scalars(
        select(schema.CampaignFinanceRelease)
        .where(
            schema.CampaignFinanceRelease.status
            == schema.CampaignFinanceReleaseStatus.superseded
        )
        .order_by(schema.CampaignFinanceRelease.superseded_at.desc())
        .limit(1)
    ).all()
    paired = set()
    for release in releases:
        if release.file_manifest:
            paired.update(
                uuid.UUID(entry["filing_snapshot_id"])
                for entry in release.file_manifest.values()
                if entry.get("filing_snapshot_id")
            )
        elif release.filing_snapshot_id:
            paired.add(release.filing_snapshot_id)
    stale: list[Any] = []
    spared = 0
    for snapshot in loaded:
        if (live is not None and snapshot.id == live.id) or snapshot.id in paired:
            continue
        if spared < KEEP_SUPERSEDED_GENERATIONS:
            spared += 1
            continue
        stale.append(snapshot)

    snapshots = 0
    rows = 0
    for snapshot in stale:
        rows += (
            db.execute(
                delete(schema.CampaignFinanceFilingFigure).where(
                    schema.CampaignFinanceFilingFigure.filing_id.in_(
                        select(schema.CampaignFinanceFiling.id).where(
                            schema.CampaignFinanceFiling.snapshot_id == snapshot.id
                        )
                    )
                )
            ).rowcount
            or 0
        )
        for table in (
            schema.CampaignFinanceFiling,
            schema.CampaignFinanceFilingReport,
            schema.CampaignFinanceFiler,
        ):
            rows += (
                db.execute(
                    delete(table).where(table.snapshot_id == snapshot.id)
                ).rowcount
                or 0
            )
        # The status change and the delete share a transaction on purpose: a snapshot
        # left saying `loaded` with no rows would be reused as "unchanged" the next
        # time the Board serves those exact figures, and would publish nothing.
        snapshot.status = SnapshotStatus.pruned
        snapshots += 1
    db.commit()
    return snapshots, rows


def quarantine_filings(db: Session, run: FilingsRun) -> None:
    snapshot = db.get(schema.CampaignFinanceFilingSnapshot, run.snapshot_id)
    if snapshot is None:  # pragma: no cover
        return
    if snapshot.status != SnapshotStatus.loaded:
        snapshot.status = SnapshotStatus.quarantined
    snapshot.validation_json = {"checks": [check.as_json() for check in run.checks]}
    snapshot.error_text = (
        "; ".join(check.detail for check in run.blocked)[:4000] or None
    )
    db.commit()


# --- The whole cycle ----------------------------------------------------------


def default_years(today: date) -> list[int]:
    """The years a page shows: this calendar year and the one before it.

    Both, not just this one, because in an election year a member not on the ballot
    files nothing covering the current year until the following February, so the
    previous year is the only one with a complete figure for them (§7).
    """
    return [today.year - 1, today.year]


def load_campaign_finance_filings(
    db: Session,
    *,
    http: Optional[requests.Session] = None,
    store: Any = None,
    dry_run: bool = False,
    years: Optional[Sequence[int]] = None,
    only_filers: Optional[Sequence[str]] = None,
    directory_archive: Optional[str] = None,
    publish_hash: Optional[str] = None,
    waive: Optional[Iterable[str]] = None,
    decision: str = "",
    base_url: str = BOARD_BASE_URL,
    spacing_seconds: float = REQUEST_SPACING_SECONDS,
    today: Optional[date] = None,
    before_publish: Optional[Callable[[], Optional[str]]] = None,
    log=print,
) -> FilingsRun:
    """Run the whole cycle once and report what happened.

    ``before_publish`` is the caller's last word before the pointer moves: called once,
    right before ``publish_filings``, and a sentence back means "do not". The daily
    refresh uses it to prove it still holds the run-wide lease (D3, #2344); a run refused
    this way is quarantined with that sentence, and the previous snapshot stays live.

    ``publish_hash`` is how an operator publishes a run the comparison checks
    quarantined, including the very first one, which has nothing to compare against.
    The record hash rather than the archive's hash, because the archive's bytes carry
    request timings and change every run while the figures do not.

    ``only_filers`` narrows the run to named registration numbers, which is what makes
    a scoped live check possible. Each filer costs 1 catalogue request plus 1 request
    per distinct 2-year segment. A 2022 through 2026 run over 1,603 filers costs 6,412
    filer requests before retries, plus 3 directory reads unless their archive is used.
    """
    # Read and prove every directory response before any request or database write.
    saved_directory = (
        saved_directory_responses(directory_archive) if directory_archive else None
    )
    waivers = FilingsWaivers(
        keys=parse_filings_waivers(waive or ()), decision=decision.strip()
    )
    if publish_hash and not waivers.decision:
        raise CampaignFinanceFilingsRefusal(
            "Refusing to run: --publish-hash needs --decision, the operator's own "
            "words or the address of the issue comment recording the exception."
        )
    http = http or http_session()
    years = sorted(
        {int(year) for year in (years or default_years(today or date.today()))}
    )
    segments = segments_for_years(years)
    run = FilingsRun(
        years=list(years), segments=segments, fetch_started_at=datetime.now(UTC)
    )

    with tempfile.TemporaryDirectory(prefix="alethical-cf-filings-") as directory:
        archive = ResponseArchive(os.path.join(directory, "responses.jsonl.gz"))

        ingestion_run_id = None
        if not dry_run:
            ensure_filings_pointer_row(db)
            ingestion = schema.IngestionRun(
                adapter="minnesota_campaign_finance_filings",
                target_type="campaign_finance_filing_snapshot",
                status=schema.IngestionStatus.running,
                stats={},
            )
            db.add(ingestion)
            db.commit()
            ingestion_run_id = ingestion.id
            store = store or _store_from_env()

        wanted = {str(number).strip() for number in (only_filers or ())}
        # A narrowed run may never publish, and refusing here rather than at the end is
        # deliberate: the run would otherwise spend its requests before finding out.
        #
        # Codex found this at maximum reasoning effort and it is the worst defect it
        # found. A published snapshot **replaces** the previous one, so publishing a
        # 2-filer run makes those 2 filers the entire live set: every other committee's
        # reported total disappears, and the download loader's next run then compares
        # its 583,000 payment rows against a directory of 2. Worse, the per-kind
        # empty-answer guard cannot see it, because a kind nobody asked about
        # contributes no filer-years to its own share — so the exact check meant to
        # catch a whole kind going dark is silent when a kind is simply absent.
        # ``--only-filers`` exists to make a scoped live check cheap, and a scoped
        # check is the one thing that must never become a release.
        if wanted and not dry_run:
            raise CampaignFinanceFilingsRefusal(
                f"Refusing to run: --only-filers narrows this run to "
                f"{len(wanted)} filer(s), and publishing replaces the whole live set, "
                "so it would delete every other committee's reported total. Add "
                "--dry-run to check these filers, or drop --only-filers to publish."
            )
        for kind in FilerKind:
            if saved_directory is None:
                response, filers, errors = fetch_directory(http, kind, base_url)
            else:
                response = saved_directory[kind]
                filers, errors = parse_directory_payload(response.json(), kind)
            archive.write(f"directory:{kind.value}", response)
            run.directory_fetch_completed_at = max(
                run.directory_fetch_completed_at or response.completed_at,
                response.completed_at,
            )
            run.errors.extend(errors)
            run.filers.extend(filers)
            log(
                f"{kind.value}: {len(filers):,} registered filers"
                + (f", {len(errors)} error(s)" if errors else "")
            )
            if saved_directory is None:
                time.sleep(spacing_seconds)

        if saved_directory is None:
            for kind in FilerKind:
                response, dated, errors = fetch_terminations(http, kind, base_url)
                archive.write(f"terminations:{kind.value}", response)
                for number in dated:
                    run.termination_sources.setdefault(number, set()).add(kind)
                run.recent_terminations.update(dated)
                run.termination_list_errors.extend(errors)
                log(
                    f"{TERMINATIONS_ACTION_BY_KIND[kind]}: {len(dated)} dated "
                    "termination(s)"
                    + (f", not read: {'; '.join(errors)}" if errors else "")
                )
                time.sleep(spacing_seconds)

        seen: set[str] = set()
        for filer in run.filers:
            if filer.registration_number in seen:
                run.errors.append(
                    f"{filer.registration_number} appears in more than one registered "
                    "filer list, so its kind is ambiguous and the viewer to ask for it "
                    "cannot be decided"
                )
            seen.add(filer.registration_number)

        targets = [
            filer
            for filer in run.filers
            if not wanted or filer.registration_number in wanted
        ]
        run.requested_filers = len(targets)
        run.narrowed = bool(wanted)
        missing_names = wanted - {filer.registration_number for filer in targets}
        if missing_names:
            run.errors.append(
                "asked for registration number(s) the directory does not list: "
                + ", ".join(sorted(missing_names))
            )
        log(
            f"{len(targets):,} filers to ask about, {len(segments)} segment(s) each, "
            f"about {len(targets) * (1 + len(segments)):,} requests"
        )

        for index, filer in enumerate(targets, start=1):
            response, reports, errors = fetch_catalogue(
                http, filer.kind, filer.registration_number, segments[-1], base_url
            )
            archive.write("catalogue", response, registration=filer.registration_number)
            run.errors.extend(errors)
            run.reports.extend(reports)
            time.sleep(spacing_seconds)

            for segment in segments:
                response, tab = fetch_figures(
                    http, filer.kind, filer.registration_number, segment, base_url
                )
                line = archive.write(
                    "figures",
                    response,
                    registration=filer.registration_number,
                    segment=list(segment),
                )
                run.errors.extend(
                    f"{filer.registration_number}: {error}" for error in tab.errors
                )
                for year in segment:
                    block = tab.years.get(year)
                    if block is None:
                        # Counted as missing only for a year we asked for. One request
                        # returns both years of its segment, so asking about 2025 also
                        # brings back 2024 and asking about 2026 also brings back 2027 —
                        # and 2027 has not happened, so counting its absence would put
                        # the empty-answer share near 100% every run and swamp the one
                        # signal that check exists to carry.
                        if year in years:
                            run.without_figures.append(
                                (filer.registration_number, year)
                            )
                        continue
                    # Kept whatever year it is. The extra year arrives in the same
                    # response at no extra cost, and discarding it would throw away real
                    # history — and with it the pinned closed-year figures that detect a
                    # changed amendment rule.
                    run.filings.append(
                        ParsedFiling(
                            registration_number=filer.registration_number,
                            kind=filer.kind,
                            filing_year=year,
                            segment=segment,
                            block_heading=block.heading,
                            reported_through=block.reported_through,
                            amounts=block.amounts,
                            served_labels=block.served_labels,
                            response_hash=response.content_hash,
                            archive_line=line,
                        )
                    )
                time.sleep(spacing_seconds)

            if index % 100 == 0:
                log(
                    f"  {index:,}/{len(targets):,} filers, "
                    f"{len(run.filings):,} filer-years, {len(run.errors)} error(s)"
                )

        run.fetch_completed_at = datetime.now(UTC)
        run.archive_hash, run.archive_size, run.response_count = archive.close()
        run.compute_record_set_hash()
        log(run.summary())

        if not dry_run:
            run.snapshot_id, reused = record_filings_fetch(
                db, run, store, archive.path, ingestion_run_id
            )
            if reused:
                log(
                    "these figures were already on file; rebuilding from the archive "
                    "that was kept, so every figure cites a response we still hold"
                )
                rebuild_run_from_retained_archive(
                    db,
                    run,
                    db.get(schema.CampaignFinanceFilingSnapshot, run.snapshot_id),
                    store,
                    directory,
                )

        live = live_filings_snapshot(db)
        run.unchanged = bool(
            live is not None
            and run.record_set_hash
            and live.record_set_hash == run.record_set_hash
        )
        if run.unchanged:
            log("the published snapshot already holds these figures")
            _finish_filings_run(db, ingestion_run_id, run, dry_run)
            return run

        run.checks = validate_filings(
            run,
            live,
            published_filer_years(db, live.id) if live is not None else None,
            operator_approved=bool(
                run.record_set_hash and run.record_set_hash == (publish_hash or "")
            ),
            baseline_filers=published_filers(db, live.id) if live is not None else None,
            waivers=waivers,
            baseline_retained_filer_years=(
                published_retained_filer_years(db, live.id)
                if live is not None
                else None
            ),
        )
        if run.blocked:
            if not dry_run:
                quarantine_filings(db, run)
                _finish_filings_run(db, ingestion_run_id, run, dry_run)
            log(
                "quarantined. Nothing was published and the previous snapshot is "
                "still live."
            )
            return run
        if dry_run:
            log("dry run: nothing was written")
            return run

        refused = before_publish() if before_publish is not None else None
        if refused:
            run.checks.append(Check("caller_allows_publish", "failed", refused))
            quarantine_filings(db, run)
            _finish_filings_run(db, ingestion_run_id, run, dry_run)
            log(f"not published: {refused}. The previous snapshot is still live.")
            return run

        waived = waived_checks_note(run, waivers, live)
        if waived:
            log(waived)
        publish_filings(
            db,
            run,
            ingestion_run_id=ingestion_run_id,
            notes=(
                f"published by an operator naming the reviewed record hash "
                f"{publish_hash}" + (f"\n{waived}" if waived else "")
                if publish_hash
                else None
            ),
            approved_hash=publish_hash,
            waivers=waivers,
            expected_baseline_snapshot_id=live.id if live is not None else None,
        )
        if run.unchanged:
            log("another run published these figures first; nothing to do")
            _finish_filings_run(db, ingestion_run_id, run, dry_run)
            return run
        snapshots, rows = prune_filings(db)
        log(
            f"published filings snapshot {run.snapshot_id}; pruned {rows:,} rows from "
            f"{snapshots} superseded snapshot(s)"
        )
        _finish_filings_run(db, ingestion_run_id, run, dry_run)
        return run


def publish_stored_filings(
    db: Session,
    record_set_hash: str,
    *,
    store: Any = None,
    waive: Optional[Iterable[str]] = None,
    decision: str = "",
    log=print,
) -> FilingsRun:
    """Publish a set of figures already on file, from the bytes we kept, without fetching.

    **Why this exists rather than "just run it again".** A first run has nothing to
    compare against, so it quarantines by design and an operator publishes it by naming
    the record hash they reviewed. Doing that by re-running means a second 48-minute
    fetch — and in an election season the two may never agree, because filings land
    daily and each fetch produces a different hash from the one before it. The set the
    operator reviewed would then be unpublishable for as long as filings keep arriving.

    It is safe precisely because it fetches nothing: everything published here comes out
    of the archive stored at fetch time, whose object hash, per-response hashes and
    record hash are all verified before a row is written. Naming a hash that is not on
    file is a refusal rather than a fetch.

    The checks all run again against whatever is live now, because a stored set is not
    a reviewed set: what an operator waives is the comparison against a *previous*
    snapshot, never a structural failure.
    """
    snapshot = find_filings_snapshot(db, record_set_hash)
    if snapshot is None:
        raise CampaignFinanceFilingsRefusal(
            f"No filings snapshot holds the record hash {record_set_hash!r}. This "
            "publishes a set already on file and never fetches, so the hash has to be "
            "one a previous run printed, in full."
        )
    ensure_filings_pointer_row(db)
    run = FilingsRun(
        years=[int(year) for year in (snapshot.years or [])],
        segments=[(int(start), int(end)) for start, end in (snapshot.segments or [])],
        fetch_started_at=snapshot.fetch_started_at,
        fetch_completed_at=snapshot.fetch_completed_at,
    )
    run.snapshot_id = snapshot.id
    run.record_set_hash = snapshot.record_set_hash or ""
    run.archive_key = snapshot.object_key
    run.archive_hash = snapshot.compressed_hash
    run.archive_size = snapshot.compressed_byte_size
    run.response_count = snapshot.response_count or 0

    with tempfile.TemporaryDirectory(
        prefix="alethical-cf-filings-publish-"
    ) as directory:
        store = store or _store_from_env()
        log(f"rebuilding filings snapshot {snapshot.id} from {snapshot.object_key}")
        rebuild_run_from_retained_archive(
            db, run, snapshot, store, directory, allow_legacy_hash=True
        )
        log(run.summary())

        live = live_filings_snapshot(db)
        if live is not None and live.id == snapshot.id:
            log("this snapshot is already the live one; nothing to do")
            run.unchanged = True
            return run
        # Naming a stored hash waives the comparison checks, and only those. What was
        # waived is printed here and written into the snapshot's notes, check by
        # check, so the record of the publish says what the exception was for and not
        # only that one was taken.
        waivers = FilingsWaivers(
            keys=parse_filings_waivers(waive or ()), decision=decision.strip()
        )
        if not waivers.decision:
            raise CampaignFinanceFilingsRefusal(
                "Refusing to publish: --publish-stored-hash needs --decision, the "
                "operator's own words or the address of the issue comment recording "
                "the exception."
            )
        run.checks = validate_filings(
            run,
            live,
            published_filer_years(db, live.id) if live is not None else None,
            operator_approved=True,
            baseline_filers=published_filers(db, live.id) if live is not None else None,
            waivers=waivers,
            baseline_retained_filer_years=(
                published_retained_filer_years(db, live.id)
                if live is not None
                else None
            ),
        )
        if run.blocked:
            quarantine_filings(db, run)
            log(
                "quarantined. Nothing was published and the previous snapshot is "
                "still live."
            )
            return run
        waived = waived_checks_note(run, waivers, live)
        log(waived or "no comparison check needed waiving")
        publish_filings(
            db,
            run,
            ingestion_run_id=None,
            notes=(
                "published from the stored archive by an operator naming the reviewed "
                f"record hash {record_set_hash}" + (f"\n{waived}" if waived else "")
            ),
            approved_hash=record_set_hash,
            waivers=waivers,
            expected_baseline_snapshot_id=live.id if live is not None else None,
        )
        if run.unchanged:
            log("another run published this snapshot first; nothing to do")
            return run
        snapshots, rows = prune_filings(db)
        log(
            f"published filings snapshot {snapshot.id} from its kept archive; pruned "
            f"{rows:,} rows from {snapshots} superseded snapshot(s)"
        )
        return run


def waived_checks_note(
    run: FilingsRun,
    waivers: FilingsWaivers = NO_FILINGS_WAIVERS,
    baseline: Any = None,
) -> str:
    """The record of the exception this snapshot published under.

    Empty when nothing was waived. Otherwise the candidate record hash, the snapshot the
    checks compared against, every waiver key the operator named, the operator's
    decision text, and every comparison check that was overridden with its detail.
    ``operator_approved=True`` on its own says an exception was taken and not what for.
    """
    waived = [check for check in run.checks if check.status == "overridden"]
    if not waived:
        return ""
    lines = [
        f"waived {len(waived)} comparison check(s) by naming this record hash:",
        f"  candidate records {run.record_set_hash}",
    ]
    if baseline is not None:
        lines.append(f"  compared against filings snapshot {baseline.id}")
    lines.append(
        "  waivers named: "
        + (", ".join(sorted(waivers.keys)) if waivers.keys else "none")
    )
    if waivers.decision:
        lines.append(f"  operator's decision: {waivers.decision}")
    if run.retained_filer_years:
        lines.append(
            "  filer-years retained with their own dates: "
            + ", ".join(f"{r}/{y}" for r, y in run.retained_filer_years)
        )
    lines += [f"  {check.name}: {check.detail}" for check in waived]
    return "\n".join(lines)


def _finish_filings_run(
    db: Session, run_id: Optional[uuid.UUID], run: FilingsRun, dry_run: bool
) -> None:
    if run_id is None or dry_run:
        return
    ingestion = db.get(schema.IngestionRun, run_id)
    if ingestion is None:  # pragma: no cover
        return
    ingestion.status = (
        schema.IngestionStatus.failed
        if run.blocked
        else schema.IngestionStatus.succeeded
    )
    ingestion.finished_at = datetime.now(UTC)
    ingestion.stats = {
        "snapshot_id": str(run.snapshot_id) if run.snapshot_id else None,
        "unchanged": run.unchanged,
        "filers": len(run.filers),
        "filings": len(run.filings),
        "figures": run.figure_count,
        "reports": len(run.reports),
        "filer_years_without_figures": len(run.without_figures),
        "quarantined": [check.name for check in run.blocked],
    }
    db.commit()


def _store_from_env():
    from alethical.pipeline.raw_file_store import raw_file_store_from_env

    return raw_file_store_from_env()
