"""The money section's front door: one typed name, matched against 4 kinds of record.

Net: a reader types a name and gets back what that name **is** in these records -- a
sitting legislator, a registered committee, a name on a received-payment record, or a
name on a spending record. Grouped by that, because the results lead to different places
and only identified records have a page of their own.

**The public default matches exactly what was typed.** Alethical.AI passes its own
name predicate for discovery, keeping each result and identifier separate. The
remaining description applies to the default public reader. Case-insensitive containment of the reader's string, nothing else:
no closest spelling, no similarity score, no "did you mean". This is not caution, it is
the measurement: 178 registered filer names sit a single character apart from another
registered name, and every one of those pairs is a different organisation -- the Green
Party and the Republican Party of the same district among them
([#1661](https://github.com/alethical-org/alethical/issues/1661)). A correction on this
data does not fix a typo, it silently swaps one organisation's money for another's, and
the reader has nothing on screen that could tell them. The rule lives in
``campaign_finance_register.name_contains``, which is imported rather than re-implemented
so a second copy cannot drift looser.

## Four groups, and why a person is only sometimes a person

* ``people`` -- the **200 sitting legislators**, and only them. A person is a result here
  only where we hold a record of them beyond these filings. Everyone else who appears on
  a filing resolves to what they filed, because a page about a donor would be a page
  about a *spelling* that still looks like a page about a human being
  (``docs/architecture/campaign-finance-system-design.md`` §5, and the campaign money IA).
* ``committees`` -- the register, which is the one group whose rows carry an identifier
  that survives a name change: a registration number.
* ``gave`` -- distinct names in the received-payments download, with how many records
  carry each. The file includes contributions, loans, and other receipt types. A private
  contributor's name is searchable and is deliberately **not** a profile.
* ``got_paid`` and ``got_paid_independent`` -- distinct vendor names, from the
  expenditures download and the independent-expenditures download. **Two groups, never
  one row with one count.** They are 2 separate filings, and 491 rows of the independent
  file share a spender, vendor, amount and date with an expenditures row; whether that is
  one payment filed twice or two payments that coincide is not established, so a combined
  count would resolve it by inventing payments (``campaign_finance_payments``).

Every group is returned on every answer, in a fixed order, even when it is empty -- so a
caller can never read a missing group as "no matches" when it meant "we did not look".

**The employer column is deliberately not searched, and there is no group for it.** It is
free text on a received-payment record, and its 4 commonest values in the live release are "Not
Employed" (67,342 rows), "Retired" (36,517), "Self employed Retired" (16,788) and
"Lawyer" (9,276). A search for "retired" returning a result row would present a status as
an entity somebody could open.

## Two things that are counted, and one that is capped

Each name row carries ``payment_count``: how many payments in that one download carry
that exact string. It is a count of records, never an amount, and it is never added
across groups.

Each group carries ``total``, the number of distinct names that matched. On the 3 name
groups that count is **exact up to ``COUNTED_UP_TO``** and ``None`` beyond it, with
``at_least`` saying how far the count got. A broad query genuinely matches thousands of
names, and a capped number printed as a total is a fabricated fact in the largest type on
the page (``.claude/rules/grounded-answers.md`` rule 11). ``None`` with an ``at_least``
beside it is the honest shape, and it is not the same as 0.

## Speed, and why the minimum length is 3

The rows a group draws and the count beside them come off one statement, because they
are one walk of the names: the drawn rows are the first few of the names the count
walks. What that walk costs is on ``COUNTED_UP_TO`` below, along with the measurement
that says it is still the slowest money read we serve.

The 3 name columns carry indexes as of migration ``0040_cf_name_indexes``: 2 trigram
indexes for the substring match here, and 3 B-tree indexes for the exact-name lookups in
``campaign_finance_payments``. Measured on production before and after, warm: a donor-name
substring went from 431 ms to 5.7 ms, a vendor-name substring from 286 ms to 1.9 ms
([#1486](https://github.com/alethical-org/alethical/issues/1486)).

A trigram index cannot answer a query shorter than 3 characters -- there is no whole
trigram in "ab" to look up -- so a 1 or 2 character query would fall back to reading all
583,152 contribution rows, and would match tens of thousands of names on the way. Below
``MIN_QUERY_LENGTH`` the answer is ``unavailable`` with ``QUERY_TOO_SHORT``, which is a
served state rather than an error: the page says "type at least 3 characters", never
"nothing found", which would be a false claim about the records.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
from datetime import date, datetime
from typing import Optional
from uuid import UUID

from sqlalchemy import func, literal, select, union_all
from sqlalchemy.orm import Session

from alethical.api.services import lobbying
from alethical.pipeline import campaign_finance_name_summary as name_summary
from alethical.api.services.campaign_finance_register import (
    CommitteeRow,
    CommitteesPage,
    committees,
    name_contains,
    name_words_contain,
)
from alethical.api.services.committee_finance import NOT_REPORTED
from alethical.api.services.independent_spending import REPORTED, UNAVAILABLE
from alethical.db import models as schema

Dataset = schema.CampaignFinanceDataset

#: The shortest query the trigram indexes can answer. Below this the search would read
#: every row of a 583,152-row file and match tens of thousands of names.
MIN_QUERY_LENGTH = 3
#: How far a group's distinct-name count is carried before it gives up and says
#: ``at_least`` instead. Well above anything a page draws.
#:
#: **It is the count, not the rows, that decides what a search costs**, and the cost
#: swings on how rare the typed string is. Postgres answers this by walking the name
#: index in alphabetical order and stopping once it holds this many names, which is
#: instant for a string thousands of names carry and slow for a rare one, because a rare
#: one is only found by walking the index to the end of the alphabet
#: ([#1966](https://github.com/alethical-org/alethical/issues/1966)).
#:
#: The alternative is to gather the whole match set through the trigram index and count
#: the names in it, which costs what the match set costs rather than what the alphabet
#: costs. Measured on production, 7 Sep 2026, warm, contributor names, this shape
#: against the walk above:
#:
#: ===========  ==========  ==========
#: typed        the walk    the gather
#: ===========  ==========  ==========
#: "education"      838 ms       19 ms
#: "minnesota"      726 ms       30 ms
#: "smith"           39 ms       20 ms
#: "mar"             47 ms      374 ms
#: "joh"             78 ms      116 ms
#: "the"             98 ms      150 ms
#: ===========  ==========  ==========
#:
#: So the 2 shapes fail in opposite directions and neither is right on its own: the walk
#: is slow when few names match, the gather is slow when many rows do. Across 14 strings
#: on all 3 columns the gather is 36% cheaper in total and halves the worst case, and it
#: is 8 times dearer on "mar" -- a fragment of many real names -- so it is not taken.
#: Both sites now reuse the exact counts built with each payment file.
#: The raw walk remains the fallback for files without a complete name list.
COUNTED_UP_TO = 200
#: Rows per group at most. Screen B draws 5 per group and links out for the rest.
MAX_PER_GROUP = 50

#: The query is shorter than a trigram index can answer. Ours, not the reader's fault,
#: and never rendered as "nothing found".
QUERY_TOO_SHORT = "query_too_short"
#: No download release is published, so the 3 name groups have nothing to read.
NO_RELEASE = "no_release"
#: No legislative session is marked current, so there is no set of sitting members.
NO_CURRENT_SESSION = "no_current_legislative_session"

#: What the match is, served on every answer so a caller never has to assume, and so a
#: page can say in its own words that nothing was corrected.
MATCHED_ON = "substring_of_the_filed_name"

#: Group keys, in the order they are returned. Fixed rather than derived, because the
#: order is a reading order the page depends on: who this is, then what they registered,
#: then what they filed.
PEOPLE = "people"
COMMITTEES = "committees"
GAVE = "gave"
GOT_PAID = "got_paid"
GOT_PAID_INDEPENDENT = "got_paid_independent"
LOBBYISTS = "lobbyists"
PRINCIPALS = "principals"

#: Which column of which download each name group reads, and the ``role`` a caller hands
#: straight back to ``/campaign-finance/payments-under-name`` to open that name's
#: payments. Kept in one place so a group and the role it opens cannot drift apart.
_NAME_GROUPS = (
    (
        GAVE,
        "contributor",
        Dataset.contributions,
        schema.CampaignFinanceContributionRow,
        schema.CampaignFinanceContributionRow.contributor,
    ),
    (
        GOT_PAID,
        "vendor",
        Dataset.expenditures,
        schema.CampaignFinanceExpenditureRow,
        schema.CampaignFinanceExpenditureRow.vendor_name,
    ),
    (
        GOT_PAID_INDEPENDENT,
        "independent_vendor",
        Dataset.independent_expenditures,
        schema.CampaignFinanceIndependentExpenditureRow,
        schema.CampaignFinanceIndependentExpenditureRow.vendor_name,
    ),
)


@dataclass(frozen=True)
class PersonResult:
    """One sitting legislator, the only kind of person that is a result here."""

    id: str
    slug: Optional[str]
    full_name: str
    chamber: Optional[str]
    district_code: Optional[str]
    party: Optional[str]


@dataclass(frozen=True)
class PaymentNameResult:
    """One printed name a payment was filed under, and how many carry it.

    ``payment_count`` counts records in **one** download, never across the 3. ``role`` is
    verbatim what ``/campaign-finance/payments-under-name`` takes, so a caller opens this
    name's payments without translating anything.

    The name is not an entity: no registration number, no page, and nothing here claims
    that 2 spellings are the same person or business.
    """

    name: str
    role: str
    payment_count: int


@dataclass(frozen=True)
class LobbyingNameResult:
    """An exact filed name with the source's own identifier and link state."""

    kind: str
    name: str
    registration_number: str | None = None
    entity_id: int | None = None
    principal_count: int | None = None
    latest_reported_year: int | None = None
    source_latest_year: int | None = None
    linkable: bool = True
    state: str = REPORTED


@dataclass(frozen=True)
class ResultGroup:
    """One group of results, with its own state so one gap cannot blank the others.

    ``total`` is the number of distinct matches. It is ``None`` when the count was
    capped, and ``at_least`` then says how far it got -- never a capped number wearing
    the word total. A ``total`` of 0 is a measured zero: we searched and nothing carried
    that string, which is a fact about the spelling and our records rather than about any
    person's giving.
    """

    kind: str
    state: str
    results: tuple[object, ...]
    total: Optional[int]
    at_least: Optional[int]
    has_more: bool
    reason: Optional[str]
    fetched_at: Optional[datetime] = None


@dataclass(frozen=True)
class SearchAnswer:
    """One search, pinned to the register and the release it read.

    Both are named because they are 2 separate copies of Minnesota's data taken by 2
    separate runs: the register behind ``committees``, the downloads behind the 3 name
    groups (``campaign_finance_register``). One date standing in for both would date half
    the answer wrongly.
    """

    state: str
    query: str
    matched_on: str
    min_query_length: int
    counted_up_to: int
    groups: tuple[ResultGroup, ...]
    as_of: Optional[date]
    snapshot_id: Optional[UUID]
    release_id: Optional[UUID]
    fetched_at: Optional[datetime]
    reason: Optional[str]
    lobbying_release_id: Optional[UUID] = None
    lobbying_copied_at: Optional[datetime] = None


def _empty_group(kind: str, *, state: str, reason: Optional[str]) -> ResultGroup:
    """A group that could not be searched. Its total is ``None``, never 0."""
    return ResultGroup(
        kind=kind,
        state=state,
        results=(),
        total=None,
        at_least=None,
        has_more=False,
        reason=reason,
    )


def _too_short(query: str, *, only_committees: bool = False) -> SearchAnswer:
    return SearchAnswer(
        state=UNAVAILABLE,
        query=query,
        matched_on=MATCHED_ON,
        min_query_length=MIN_QUERY_LENGTH,
        counted_up_to=COUNTED_UP_TO,
        groups=tuple(
            _empty_group(kind, state=UNAVAILABLE, reason=QUERY_TOO_SHORT)
            for kind in (
                PEOPLE,
                COMMITTEES,
                GAVE,
                GOT_PAID,
                GOT_PAID_INDEPENDENT,
                LOBBYISTS,
                PRINCIPALS,
            )
            if not only_committees or kind == COMMITTEES
        ),
        as_of=None,
        snapshot_id=None,
        release_id=None,
        fetched_at=None,
        reason=QUERY_TOO_SHORT,
    )


def search(
    db: Session,
    release,
    *,
    query: str,
    limit: int,
    name_match=None,
    only_committees: bool = False,
    page_only: bool = False,
    exact_registration: bool = False,
) -> SearchAnswer:
    """Search one typed name across the 4 kinds of record, grouped by what each one is.

    ``release`` is the download release the caller already resolved and pinned, passed in
    rather than resolved again here: resolving twice inside one request is how a response
    ends up describing 2 different releases (``committee_finance.pin_to_one_view``).
    ``None`` is a real state on a fresh database and empties the 3 name groups with
    ``NO_RELEASE`` while the register and the legislators still answer.
    """
    typed = query.strip()
    if len(typed) < MIN_QUERY_LENGTH:
        return _too_short(query, only_committees=only_committees)
    # The same release the name groups read, so a committee's finer kind here and on
    # the committees list are read from one set of downloads rather than two.
    register = committees(
        db,
        limit=limit,
        offset=0,
        query=typed,
        release=release,
        name_match=name_match,
        prefer_direct=name_match is not None,
        exact_registration=exact_registration,
    )
    committee = _committees_group(register)
    # Record lookup renders the returned rows and only asks whether more exist.
    counted_up_to = min(limit, COUNTED_UP_TO) if page_only else COUNTED_UP_TO
    if only_committees:
        groups, pair = [committee], None
    else:
        groups, pair = _all_groups(
            db, release, typed, limit, name_match, committee, counted_up_to, page_only
        )
    return SearchAnswer(
        # The answer as a whole is reported whenever anything could be searched. Each
        # group carries its own state, so a missing release empties 3 groups rather than
        # refusing the register and the legislators alongside them.
        state=REPORTED,
        query=typed,
        matched_on="name_and_likely_spellings" if name_match else MATCHED_ON,
        min_query_length=MIN_QUERY_LENGTH,
        counted_up_to=counted_up_to,
        groups=tuple(groups),
        lobbying_release_id=pair.id if pair else None,
        lobbying_copied_at=pair.copied_at if pair else None,
        as_of=register.as_of,
        snapshot_id=register.snapshot_id,
        release_id=getattr(release, "id", None),
        # This dates the exact release read by the 3 campaign payment-name groups.
        # It must travel with this answer rather than come from a separate summary
        # request, which could resolve a newer release between the 2 reads.
        fetched_at=getattr(release, "fetched_at", None),
        reason=None,
    )


SUMMARY_KINDS = {
    GAVE: "donor_name",
    GOT_PAID: "payee_name",
    GOT_PAID_INDEPENDENT: "independent_payee_name",
}


def summary_source_counts(db, release):
    """Check the original file and its name list in the same pinned read.

    Return the held count for usable lists and incomplete sources. Omit
    fallback groups so both sites search their original rows instead.
    """
    checks = []
    summary, build = name_summary.Summary, name_summary.Build
    for kind, _, dataset, model, _ in _NAME_GROUPS:
        file = release.file_for(dataset)
        sid, key = file.snapshot_id, SUMMARY_KINDS[kind]
        checks.append(
            select(
                literal(kind).label("kind"),
                select(func.count())
                .select_from(model)
                .where(model.snapshot_id == sid)
                .scalar_subquery()
                .label("held"),
                select(build.row_count)
                .where(build.snapshot_id == sid, build.record_kind == key)
                .scalar_subquery()
                .label("expected"),
                select(func.count())
                .select_from(summary)
                .where(summary.snapshot_id == sid, summary.record_kind == key)
                .scalar_subquery()
                .label("names"),
            )
        )
    counts = {}
    files = {kind: release.file_for(dataset) for kind, _, dataset, _, _ in _NAME_GROUPS}
    for kind, held, expected, names in db.execute(union_all(*checks)):
        file = files[kind]
        if expected is None and file.checks is None:
            # Legacy raw-only files predate the per-file manifest.
            continue
        if held != file.row_count or (expected is not None and expected == names):
            counts[kind] = held
        elif expected != names:
            logging.getLogger(__name__).warning(
                "Incomplete payment name list for %s, reading source rows", kind
            )
    return counts


def direct_names_first(stmt, column, typed, name_match, limit):
    """Take direct names first and only walk spelling matches for unfilled places."""
    direct_match = name_words_contain(column, typed)
    direct = (
        stmt.where(direct_match, name_match(column, typed))
        .order_by(column)
        .limit(limit)
        .cte("direct_names")
    )
    direct_count = select(func.count()).select_from(direct).scalar_subquery()
    indirect = (
        stmt.where(direct_count < limit, ~direct_match, name_match(column, typed))
        .order_by(column)
        .limit(limit - direct_count)
        .subquery()
    )
    return union_all(
        select(direct, literal(True).label("direct")),
        select(indirect, literal(False).label("direct")),
    ).subquery()


def _all_groups(
    db, release, typed, limit, name_match, committee, counted_up_to, page_only
):
    groups = [
        _people_group(db, typed, limit=limit, name_match=name_match),
        committee,
    ]
    held = summary_source_counts(db, release) if release is not None else {}
    for kind, role, dataset, model, column in _NAME_GROUPS:
        groups.append(
            _name_group(
                db,
                release,
                typed,
                limit=limit,
                kind=kind,
                role=role,
                dataset=dataset,
                model=model,
                column=column,
                held=held.get(kind),
                counted_up_to=counted_up_to,
                name_match=name_match,
            )
        )
    pair = lobbying.published_pair(db)
    for kind, page, key in (
        (
            LOBBYISTS,
            lobbying.lobbyist_search_page(
                db, pair, limit=limit, query=typed, name_match=name_match
            ),
            "lobbyists",
        ),
        (
            PRINCIPALS,
            lobbying.principal_search_page(
                db, pair, limit=limit, query=typed, name_match=name_match
            )
            if page_only
            else lobbying.principals_page(
                db,
                pair,
                limit=limit,
                offset=0,
                query=typed,
                name_match=name_match,
                prefer_direct=name_match is not None,
            ),
            "principals",
        ),
    ):
        groups.append(
            ResultGroup(
                kind=kind,
                state=page["state"],
                total=page["total"],
                at_least=None,
                has_more=page["has_more"],
                reason="no_lobbying_release" if pair is None else None,
                results=tuple(
                    LobbyingNameResult(
                        kind="lobbyist" if kind == LOBBYISTS else "principal",
                        name=row["name"],
                        registration_number=row.get("registration_number"),
                        entity_id=row.get("entity_id"),
                        principal_count=row.get("principal_count"),
                        latest_reported_year=row.get("latest_reported_year"),
                        source_latest_year=page.get("latest_reported_year"),
                        linkable=row.get("linkable", True),
                        state=row.get("state", REPORTED),
                    )
                    for row in page[key]
                ),
            )
        )
    return groups, pair


def _committees_group(register: CommitteesPage) -> ResultGroup:
    """The register's own matches, reusing the committees list rather than re-querying.

    Same rows, same order, same matching rule as ``/campaign-finance/committees``, so the
    "see all N committees" link on the results page opens a list that agrees with the
    group it came from.
    """
    if register.state != REPORTED:
        return _empty_group(COMMITTEES, state=register.state, reason=register.reason)
    return ResultGroup(
        kind=COMMITTEES,
        state=REPORTED if register.committees else NOT_REPORTED,
        results=register.committees,
        total=register.total,
        at_least=None,
        has_more=register.has_more,
        reason=None,
    )


def _people_group(
    db: Session, typed: str, *, limit: int, name_match=None
) -> ResultGroup:
    """Sitting legislators whose name contains what was typed.

    Filtered exactly as the legislator directory filters itself, including its exclusion
    of the placeholder ``-unknown`` districts, so a member findable here is a member the
    directory lists. Anyone who has left office is not a result: their money is still in
    the filings and reachable through the committee that filed it, but a person result
    promises a profile, and we hold one only for sitting members.
    """
    session_id = db.scalar(
        select(schema.LegislativeSession.id).where(
            schema.LegislativeSession.is_current.is_(True)
        )
    )
    if session_id is None:
        return _empty_group(PEOPLE, state=UNAVAILABLE, reason=NO_CURRENT_SESSION)
    legislator = schema.Legislator
    service = schema.LegislatorServicePeriod
    district = schema.District
    chamber = schema.Chamber
    # One row per person without deduplicating, because the database already guarantees
    # it: `uq_legislator_service_period_one_current` is unique on (legislator, session)
    # where `is_current`, and this query filters on both. A DISTINCT here would be
    # guarding a state the schema forbids.
    matched = (
        select(
            legislator.id.label("id"),
            legislator.slug.label("slug"),
            legislator.full_name.label("full_name"),
            legislator.sort_name.label("sort_name"),
            chamber.slug.label("chamber"),
            district.code.label("district_code"),
            service.party.label("party"),
        )
        .join(service, service.legislator_id == legislator.id)
        .join(district, district.id == service.district_id)
        .join(chamber, chamber.id == service.chamber_id)
        .where(
            service.session_id == session_id,
            service.is_current.is_(True),
            district.code.not_like("%-unknown"),
            (name_match or name_contains)(legislator.full_name, typed),
        )
        .subquery()
    )
    # The count travels on the rows rather than in a second statement. A window with
    # no PARTITION counts the whole matched set before ``LIMIT`` trims it, so the total
    # is the same number the separate count returned, one round trip earlier -- and the
    # database is in a different region from the server, so a saved trip is real time
    # (#1966). No matches means no row to carry it, which is a true 0 rather than a
    # missing figure: we searched and nothing matched.
    stmt = (
        select(matched, func.count().over().label("matched_total"))
        .order_by(
            *(
                (name_words_contain(matched.c.full_name, typed).desc(),)
                if name_match
                else ()
            ),
            matched.c.sort_name.asc(),
            matched.c.id.asc(),
        )
        .limit(limit + 1)
    )
    rows = db.execute(stmt).all()
    total = int(rows[0].matched_total) if rows else 0
    return ResultGroup(
        kind=PEOPLE,
        state=REPORTED if rows else NOT_REPORTED,
        results=tuple(
            PersonResult(
                id=str(row.id),
                slug=row.slug,
                full_name=row.full_name,
                chamber=row.chamber,
                district_code=row.district_code,
                party=row.party,
            )
            for row in rows[:limit]
        ),
        total=total,
        at_least=None,
        has_more=len(rows) > limit,
        reason=None,
    )


def _name_group(
    db: Session,
    release,
    typed: str,
    *,
    limit: int,
    kind: str,
    role: str,
    dataset: Dataset,
    model,
    column,
    held: int | None = None,
    counted_up_to: int = COUNTED_UP_TO,
    name_match=None,
) -> ResultGroup:
    """Distinct printed names in one download, with how many payments carry each.

    One download, never 2 added together (see this module's docstring). The rows are the
    distinct strings themselves, alphabetical, which is the only order that is both
    stable while a reader pages and free of any suggestion that one name matters more
    than another.
    """
    if release is None:
        return _empty_group(kind, state=UNAVAILABLE, reason=NO_RELEASE)
    snapshot_id = release.file_for(dataset).snapshot_id
    matches = (
        column.is_not(None),
        model.snapshot_id == snapshot_id,
        (name_match or name_contains)(column, typed),
    )
    # The rows and the count come off one pass, because they are the same pass: the
    # names a page draws are the first few of the names the count walks. Two statements
    # walked it twice, and the second walk was the more expensive one -- a donor-name
    # search cost 105 ms for its 5 rows and a further 737 ms for its total on the live
    # release ([#1966](https://github.com/alethical-org/alethical/issues/1966)).
    #
    # Counted through a bounded scan rather than a plain COUNT(DISTINCT): a broad query
    # matches thousands of names and counting all of them costs a second of a reader's
    # time for a number no page prints. Fetching one past the cap is what tells an exact
    # total from a capped one.
    names = (
        select(column.label("name"), func.count().label("payments"))
        .where(*matches)
        .group_by(column)
        .order_by(
            *((name_words_contain(column, typed).desc(),) if name_match else ()),
            column.asc(),
        )
        .limit(counted_up_to + 1)
        .cte("names")
    )
    # All counts belong to this immutable file and exact printed spelling.
    # Public search keeps literal containment and alphabetical order. Only
    # Alethical.AI evaluates likely spellings and ranks direct matches first.
    if held is not None:
        if held != release.file_for(dataset).row_count:
            return _empty_group(kind, state=UNAVAILABLE, reason="incomplete_source")
        summary = name_summary.Summary
        stmt = select(summary.name, summary.records.label("payments")).where(
            summary.snapshot_id == snapshot_id,
            summary.record_kind == SUMMARY_KINDS[kind],
        )
        if name_match is None:
            names = (
                stmt.where(name_contains(summary.name, typed))
                .order_by(summary.name)
                .limit(counted_up_to + 1)
                .cte("names")
            )
        elif counted_up_to == limit:
            candidates = direct_names_first(
                stmt, summary.name, typed, name_match, counted_up_to + 1
            )
            names = select(candidates.c.name, candidates.c.payments).cte("names")
        else:
            names = (
                stmt.where(name_match(summary.name, typed))
                .order_by(name_words_contain(summary.name, typed).desc(), summary.name)
                .limit(counted_up_to + 1)
                .cte("names")
            )
    counted_names = select(func.count()).select_from(names).scalar_subquery()
    served = db.execute(
        select(names.c.name, names.c.payments, counted_names.label("counted"))
        .order_by(
            *((name_words_contain(names.c.name, typed).desc(),) if name_match else ()),
            names.c.name.asc(),
        )
        .limit(limit + 1)
    ).all()
    counted = served[0].counted if served else 0
    rows = [(row.name, row.payments) for row in served]
    capped = counted > counted_up_to
    return ResultGroup(
        kind=kind,
        fetched_at=release.copied_at(dataset),
        state=REPORTED if rows else NOT_REPORTED,
        results=tuple(
            PaymentNameResult(name=name, role=role, payment_count=count)
            for name, count in rows[:limit]
        ),
        total=None if capped else counted,
        at_least=counted_up_to if capped else None,
        has_more=len(rows) > limit,
        reason=None,
    )


__all__ = [
    "COMMITTEES",
    "COUNTED_UP_TO",
    "CommitteeRow",
    "GAVE",
    "GOT_PAID",
    "GOT_PAID_INDEPENDENT",
    "MAX_PER_GROUP",
    "MIN_QUERY_LENGTH",
    "NO_RELEASE",
    "PEOPLE",
    "PaymentNameResult",
    "PersonResult",
    "QUERY_TOO_SHORT",
    "ResultGroup",
    "SearchAnswer",
    "search",
]
