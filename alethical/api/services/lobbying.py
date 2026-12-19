"""Current registrations and dated spending, read from one published pair.

The number joins records. Aggregates retain filing scope and coverage, with
only verified amounts eligible for ranking. Explicit projections keep contact
fields out.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import String, and_, case, cast, func, or_, select, union_all
from sqlalchemy.orm import Session

from alethical.api.services import lobbying_donations
from alethical.api.services.campaign_finance_register import name_words_contain
from alethical.api.services.committee_finance import current_release
from alethical.api.services.lobbying_donations import annual_donations
from alethical.db import models as schema
from alethical.pipeline.campaign_finance_reader import (
    ReleaseNoLongerHeld,
    _refuse_if_rows_are_gone,
)

REPORTED = "reported"
NOT_REPORTED = "not_reported"
UNAVAILABLE = "unavailable"
MAX_LIST_ROWS = 50
MONEY_COLUMNS = (
    "puc_lobbying_amount",
    "legislative_lobbying_amount",
    "administrative_lobbying_amount",
    "mgu_lobbying_amount",
    "general_lobbying_amount",
    "total_spent",
)


@dataclass(frozen=True)
class PublishedPair:
    id: UUID
    expenditure_snapshot_id: UUID
    lobbyist_snapshot_id: UUID
    copied_at: datetime
    expenditure_source_url: str
    lobbyist_source_url: str
    roster_observed_at: datetime | None = None


def published_pair(db: Session) -> PublishedPair | None:
    """Resolve the pair once; reject pruned copies instead of claiming an absence."""
    release = schema.LobbyingRelease
    spending = schema.LobbyingExpenditureSnapshot
    active = schema.LobbyistSnapshot

    # The pointer, the 2 snapshots it names and the 3 row counts that prove their rows
    # are still held, in one statement. Every lobbying read starts here, and the database
    # is a region away, so the 3 counts ride along as scalar subqueries rather than
    # costing 3 more trips (about 100 ms of a 400 ms answer, 17 Sep 2026).
    def held_rows(model, snapshot_id):
        return (
            select(func.count())
            .select_from(model)
            .where(model.snapshot_id == snapshot_id)
            .scalar_subquery()
        )

    row = db.execute(
        select(
            release,
            spending,
            active,
            held_rows(schema.LobbyingExpenditureRow, spending.id),
            held_rows(schema.LobbyistRow, active.id),
            held_rows(schema.LobbyistAssociation, active.id),
        )
        .join(
            schema.LobbyingCurrentRelease,
            schema.LobbyingCurrentRelease.release_id == release.id,
        )
        .join(spending, spending.id == release.expenditure_snapshot_id)
        .join(active, active.id == release.lobbyist_snapshot_id)
        .where(schema.LobbyingCurrentRelease.id.is_(True))
    ).one_or_none()
    if row is None:
        return None
    release_row, spending_row, active_row, spending_held, active_held, links_held = row
    loaded = schema.CampaignFinanceSnapshotStatus.loaded
    if spending_row.status != loaded or active_row.status != loaded:
        return None
    for held, snapshot in ((spending_held, spending_row), (active_held, active_row)):
        if snapshot.row_count is None or held != snapshot.row_count:
            return None
    if links_held != active_row.association_count:
        return None
    return PublishedPair(
        id=release_row.id,
        expenditure_snapshot_id=spending_row.id,
        lobbyist_snapshot_id=active_row.id,
        copied_at=release_row.copied_at,
        expenditure_source_url=spending_row.source_url,
        lobbyist_source_url=active_row.source_url,
        roster_observed_at=active_row.fetch_completed_at,
    )


def _stamp(pair: PublishedPair | None) -> dict:
    return {
        "release_id": str(pair.id) if pair else None,
        "copied_at": pair.copied_at if pair else None,
        "sources": {
            "expenditures": pair.expenditure_source_url if pair else None,
            "lobbyists": pair.lobbyist_source_url if pair else None,
        },
    }


def _latest_year(
    db: Session, pair: PublishedPair, entity_id: int | None = None
) -> int | None:
    return db.scalar(_latest_year_query(pair, entity_id))


def _latest_year_query(pair: PublishedPair, entity_id: int | None = None):
    row = schema.LobbyingExpenditureRow
    return select(func.max(row.report_year)).where(
        row.snapshot_id == pair.expenditure_snapshot_id,
        or_(*(getattr(row, name).is_not(None) for name in MONEY_COLUMNS)),
        *((row.entity_id == str(entity_id),) if entity_id is not None else ()),
    )


def spending_coverage(db: Session, pair: PublishedPair, entity_id: int | None = None):
    """Read the file years and both most recent nonblank years in one trip."""
    row = schema.LobbyingExpenditureRow
    stated = or_(*(getattr(row, name).is_not(None) for name in MONEY_COLUMNS))
    coverage = db.execute(
        select(
            row.report_year,
            func.count().filter(stated),
            func.count().filter(stated, row.entity_id == str(entity_id))
            if entity_id is not None
            else cast(None, row.report_year.type),
        )
        .where(
            row.snapshot_id == pair.expenditure_snapshot_id,
            row.report_year.is_not(None),
        )
        .group_by(row.report_year)
        .order_by(row.report_year.desc())
    ).all()
    return (
        [y for y, _, _ in coverage],
        next((y for y, n, _ in coverage if n), None),
        next((y for y, _, n in coverage if n), None),
    )


def _principal_names(pair: PublishedPair, *, include_representation=False):
    """One ID, the newest spending name, or an as-filed list name if unresolved."""
    spending = schema.LobbyingExpenditureRow
    association = schema.LobbyistAssociation
    choices = union_all(
        select(
            spending.entity_id.label("entity_id"),
            spending.principal.label("name"),
            spending.report_year.label("year"),
            spending.row_number.label("position"),
            cast(0, String).label("source"),
        ).where(
            spending.snapshot_id == pair.expenditure_snapshot_id,
            spending.entity_id.is_not(None),
        ),
        select(
            cast(association.entity_id, String).label("entity_id"),
            association.principal_name.label("name"),
            cast(None, schema.LobbyingExpenditureRow.report_year.type).label("year"),
            association.position.label("position"),
            cast(1, String).label("source"),
        ).where(association.snapshot_id == pair.lobbyist_snapshot_id),
    ).subquery()
    ranked = select(
        choices,
        func.row_number()
        .over(
            partition_by=choices.c.entity_id,
            order_by=(
                choices.c.source,
                choices.c.year.desc().nulls_last(),
                choices.c.position.desc(),
                choices.c.name,
            ),
        )
        .label("choice"),
    )
    if include_representation:
        # One source in this partition can be a registration even if the
        # spending-file name wins. No second pass through the register.
        ranked = ranked.add_columns(
            (
                func.max(choices.c.source).over(partition_by=choices.c.entity_id) == "1"
            ).label("represented")
        )
    ranked = ranked.subquery()
    latest = (
        select(func.max(spending.report_year))
        .where(
            spending.snapshot_id == pair.expenditure_snapshot_id,
            spending.entity_id == ranked.c.entity_id,
            or_(*(getattr(spending, name).is_not(None) for name in MONEY_COLUMNS)),
        )
        .scalar_subquery()
    )
    return (
        select(
            ranked.c.entity_id,
            ranked.c.name,
            ranked.c.source,
            latest.label("latest_reported_year"),
            *((ranked.c.represented,) if include_representation else ()),
        )
        .where(ranked.c.choice == 1)
        .subquery()
    )


@lru_cache(maxsize=1)
def client_classifications():
    """Source-linked client descriptions, independent of spending and representation."""
    root = Path(__file__).resolve().parents[2] / "data"
    classes = json.loads((root / "lobbying_client_classes.json").read_text())
    # Only exact Board registrations naming a city whose legal status appears in the Census roster.
    municipalities = json.loads((root / "lobbying_municipal_clients.json").read_text())
    for key, filed, geoid in municipalities["accounts"]:
        classes.setdefault(
            key,
            {
                "type": "Public body",
                "industry": None,
                "source": municipalities["source"],
                "basis": f"The Board lists {filed}. The US Census lists the incorporated Minnesota city under geographic ID {geoid}",
            },
        )
    return classes


CLIENT_TYPES = (
    "Association",
    "Company",
    "Union",
    "Public body",
    "Individual",
    "Other or unclassified",
)


def classification_options():
    return {
        "types": CLIENT_TYPES,
        "industries": sorted(
            {r["industry"] for r in client_classifications().values() if r["industry"]}
        ),
    }


def matching_client_descriptions(query):
    term = query.strip().casefold()
    return [
        key
        for key, r in client_classifications().items()
        if any(term in (r[k] or "").casefold() for k in ("type", "industry"))
    ]


def client_filters(entity_id, client_type, industry):
    classes = client_classifications()
    filters = []
    if client_type == "Other or unclassified":
        filters.append(
            ~entity_id.in_(
                [
                    k
                    for k, r in classes.items()
                    if r["type"] and r["type"] != client_type
                ]
            )
        )
    elif client_type:
        filters.append(
            entity_id.in_([k for k, r in classes.items() if r["type"] == client_type])
        )
    if industry:
        filters.append(
            entity_id.in_([k for k, r in classes.items() if r["industry"] == industry])
        )
    return filters


def principal_name_match(column, query):
    """Look within one filed name. Allow the same state abbreviation as Research."""
    expanded = re.sub(r"\bmn\b", "Minnesota", query, flags=re.I)
    short = re.sub(r"\bminnesota\b", "MN", expanded, flags=re.I)
    match = name_words_contain(column, expanded)
    if short == expanded:
        return match
    # Only a standalone MN means Minnesota. Alumni contains those letters.
    has_mn = func.lower(column).regexp_match(r"(^|[^a-z0-9_])mn([^a-z0-9_]|$)")
    return or_(match, and_(has_mn, name_words_contain(column, short)))


def registered_principal_match(pair, names, query):
    """Match one current spelling at a time, under its published entity ID."""
    a = schema.LobbyistAssociation
    aliases = select(cast(a.entity_id, String)).where(
        a.snapshot_id == pair.lobbyist_snapshot_id,
        principal_name_match(a.principal_name, query),
    )
    return or_(principal_name_match(names.name, query), names.entity_id.in_(aliases))


def _registered_names(db, pair, rows):
    registered_names: dict[int, set[str]] = {}
    if rows:
        association = schema.LobbyistAssociation
        for entity_id, name in db.execute(
            select(association.entity_id, association.principal_name)
            .where(
                association.snapshot_id == pair.lobbyist_snapshot_id,
                association.entity_id.in_([int(row.entity_id) for row in rows]),
            )
            .distinct()
        ):
            registered_names.setdefault(entity_id, set()).add(name)
    return registered_names


def principal_search_page(db, pair, *, query, name_match, limit, registered=False):
    """Record lookup displays the latest year and source link, without yearly amounts."""
    if pair is None:
        return {
            "state": UNAVAILABLE,
            "principals": [],
            "total": None,
            "has_more": False,
        }
    names = _principal_names(pair)
    match = (
        registered_principal_match(pair, names.c, query.strip())
        if registered
        else (name_match or principal_name_match)(names.c.name, query.strip())
    )
    rows = db.execute(
        select(
            names,
            func.count().over().label("total"),
            _latest_year_query(pair).scalar_subquery().label("source_year"),
        )
        .where(match)
        .order_by(
            *((name_words_contain(names.c.name, query).desc(),) if name_match else ()),
            names.c.name,
            names.c.entity_id,
        )
        .limit(limit)
    ).all()
    total = rows[0].total if rows else 0
    spellings = _registered_names(db, pair, rows) if registered else {}
    return {
        "state": REPORTED if rows else NOT_REPORTED,
        "principals": [
            {
                "name": row.name,
                "entity_id": int(row.entity_id),
                **(
                    {
                        "registered_names": sorted(
                            spellings.get(int(row.entity_id), set()) - {row.name}
                        )
                    }
                    if registered
                    else {}
                ),
                "linkable": row.source == "0",
                "state": REPORTED if row.source == "0" else "no_spending_rows",
                "latest_reported_year": row.latest_reported_year,
            }
            for row in rows
        ],
        "total": total,
        "has_more": len(rows) < total,
        "latest_reported_year": rows[0].source_year if rows else None,
    }


def _spending_figures(pair, selected_year, all_years):
    """Group by the filed year before ordering the whole filtered directory."""
    spending = schema.LobbyingExpenditureRow
    annual = (
        select(
            spending.entity_id,
            func.count().label("rows"),
            case(
                (
                    and_(func.count() == 1, spending.report_year.is_not(None)),
                    func.max(spending.total_spent),
                ),
            ).label("total_spent"),
        )
        .where(
            spending.snapshot_id == pair.expenditure_snapshot_id,
            *((spending.report_year == selected_year,) if not all_years else ()),
        )
        .group_by(spending.entity_id, spending.report_year)
        .subquery()
    )
    if not all_years:
        return annual
    # A missing year never contributes zero. Ambiguous reports cannot be combined.
    valid_years = func.count(annual.c.total_spent)
    return (
        select(
            annual.c.entity_id,
            func.sum(annual.c.rows).label("rows"),
            valid_years.label("reported_years"),
            case((valid_years == func.count(), func.sum(annual.c.total_spent))).label(
                "total_spent"
            ),
        )
        .group_by(annual.c.entity_id)
        .subquery()
    )


def principals_page(
    db: Session,
    pair: PublishedPair | None,
    *,
    limit: int,
    offset: int,
    query: str = "",
    year: int | None = None,
    sort: str = "name",
    all_years: bool = False,
    registered: bool = False,
    include_classifications: bool = False,
    client_type: str = "",
    industry: str = "",
    name_match=None,
    prefer_direct: bool = False,
) -> dict:
    classes = client_classifications() if include_classifications else {}
    options = classification_options() if include_classifications else {}
    base = {
        **({"classification_options": options} if include_classifications else {}),
        **({"scope": "all"} if all_years else {}),
        **_stamp(pair),
        "limit": limit,
        "offset": offset,
        "q": query,
        "matched_on": "name_and_likely_spellings"
        if name_match
        else "words_in_the_filed_name"
        if query.strip()
        else "substring_of_the_filed_name",
        "year": year,
        "sort": sort,
        "years": [],
    }
    if pair is None:
        return {
            **base,
            "state": UNAVAILABLE,
            "principals": [],
            "total": None,
            "has_more": False,
            "latest_reported_year": None,
        }
    names = _principal_names(pair)
    years, latest, _ = spending_coverage(db, pair)
    selected_year = None if all_years else (year if year is not None else latest)
    base.update(year=selected_year, years=years)
    figures = _spending_figures(pair, selected_year, all_years)
    reported_total = figures.c.total_spent
    order = (
        (reported_total.desc().nulls_last(),)
        if sort == "spending_desc"
        else (reported_total.asc().nulls_last(),)
        if sort == "spending_asc"
        else ()
    )
    where = (
        (
            registered_principal_match(pair, names.c, query.strip())
            if registered
            else (name_match or principal_name_match)(names.c.name, query.strip()),
        )
        if query.strip()
        else ()
    )
    if include_classifications and query.strip():
        described = matching_client_descriptions(query)
        if described:
            where = (or_(*where, names.c.entity_id.in_(described)),)
    if client_type or industry:
        where += tuple(client_filters(names.c.entity_id, client_type, industry))
    rows = db.execute(
        select(
            names,
            func.count().over().label("matched_total"),
            figures.c.rows.label("spending_rows"),
            *((figures.c.reported_years,) if all_years else ()),
            reported_total.label("total_spent"),
        )
        .outerjoin(figures, figures.c.entity_id == names.c.entity_id)
        .where(*where)
        .order_by(
            *(
                (name_words_contain(names.c.name, query).desc(),)
                if prefer_direct and query
                else ()
            ),
            *order,
            names.c.name,
            names.c.entity_id,
        )
        .limit(limit)
        .offset(offset)
    ).all()
    # Avoid walking the name directory a second time on every page. Only a
    # request beyond the final match needs a separate count.
    total = rows[0].matched_total if rows else 0
    if offset and not rows:
        total = db.execute(
            select(func.count()).select_from(names).where(*where)
        ).scalar_one()
    registered_names = _registered_names(db, pair, rows)
    return {
        **base,
        "state": REPORTED if total else NOT_REPORTED,
        "total": total,
        "has_more": offset + len(rows) < total,
        "latest_reported_year": latest,
        "principals": [
            {
                "entity_id": int(row.entity_id),
                **(
                    {"classification": classes.get(str(row.entity_id))}
                    if include_classifications
                    else {}
                ),
                "name": row.name,
                "registered_names": sorted(
                    name
                    for name in registered_names.get(int(row.entity_id), ())
                    if name != row.name
                ),
                "state": REPORTED if row.source == "0" else "no_spending_rows",
                "linkable": row.source == "0",
                "latest_reported_year": row.latest_reported_year,
                "spending_year": selected_year,
                **({"reported_years": row.reported_years or 0} if all_years else {}),
                "total_spent": str(row.total_spent)
                if row.total_spent is not None
                else None,
                "spending_state": (
                    "ambiguous"
                    if row.spending_rows
                    and (
                        row.total_spent is None if all_years else row.spending_rows > 1
                    )
                    else REPORTED
                    if row.spending_rows
                    else NOT_REPORTED
                ),
            }
            for row in rows
        ],
    }


def registration_query(value):
    """Normalize only for search. Preserve the source identifier on every record."""
    digits = value.strip().removeprefix("#").strip()
    return (
        (digits.lstrip("0") or "0") if digits.isascii() and digits.isdigit() else None
    )


def _lobbyist_names(pair, query, name_match, prefer_direct, *, include_number=False):
    lobbyist = schema.LobbyistRow
    association = schema.LobbyistAssociation
    where = [lobbyist.snapshot_id == pair.lobbyist_snapshot_id]
    if query.strip():
        match = (name_match or name_words_contain)(lobbyist.name, query.strip())
        if include_number and name_match is None:
            match = or_(
                match, name_words_contain(lobbyist.formatted_name, query.strip())
            )
        number = registration_query(query)
        if include_number and number:
            match = or_(match, func.ltrim(lobbyist.registration_number, "0") == number)
        where.append(match)
    # One set-based join keeps people with no current client and counts a
    # repeated client only once, without another query for the selected page.
    return (
        select(
            lobbyist.registration_number,
            lobbyist.name,
            lobbyist.formatted_name,
            func.count(func.distinct(association.entity_id)).label("principal_count"),
        )
        .outerjoin(
            association,
            and_(
                association.snapshot_id == pair.lobbyist_snapshot_id,
                association.registration_number == lobbyist.registration_number,
            ),
        )
        .where(*where)
        .group_by(lobbyist.registration_number, lobbyist.name, lobbyist.formatted_name)
        .order_by(
            *(
                (name_words_contain(lobbyist.name, query).desc(),)
                if prefer_direct and query
                else ()
            ),
            lobbyist.name,
            lobbyist.registration_number,
        )
    )


def lobbyist_search_page(db, pair, *, query, limit, name_match=None):
    """Name search needs affiliations and the total, even when the page fills."""
    if pair is None:
        return {"state": UNAVAILABLE, "lobbyists": [], "total": None, "has_more": False}
    names = _lobbyist_names(
        pair, query, name_match, bool(name_match), include_number=True
    )
    rows = (
        db.execute(names.add_columns(func.count().over().label("total")).limit(limit))
        .mappings()
        .all()
    )
    total = rows[0]["total"] if rows else 0
    return {
        "state": REPORTED if rows else NOT_REPORTED,
        "lobbyists": [dict(row) for row in rows],
        "total": total,
        "has_more": len(rows) < total,
    }


def lobbyists_page(
    db: Session,
    pair: PublishedPair | None,
    *,
    limit: int,
    offset: int,
    query: str = "",
    year: int | None = None,
    sort: str = "name",
    name_match=None,
    prefer_direct: bool = False,
    filing_scope: bool = False,
) -> dict:
    base = {
        **_stamp(pair),
        "limit": limit,
        "offset": offset,
        "q": query,
        "matched_on": "name_and_likely_spellings"
        if name_match
        else "words_in_the_filed_name"
        if query.strip()
        else "substring_of_the_filed_name",
        "sort": sort,
        "requested_year": year,
    }
    if filing_scope:
        base["scope"] = "filing"
        base["matched_on"] = "name_or_registration_number"
    if pair is None:
        return {
            **base,
            "state": UNAVAILABLE,
            "lobbyists": [],
            "total": None,
            "has_more": False,
            "donations": {
                "state": UNAVAILABLE,
                "year": year,
                "available_years": [],
                "release_id": None,
                "copied_at": None,
                "source_url": None,
                "eligible_count": None,
            },
        }
    donations = annual_donations(
        db, pair.lobbyist_snapshot_id, include_current=filing_scope
    )
    years = donations.metadata["available_years"]
    # Preserve the legacy completed-year directory for existing consumers.
    selected_year = (
        year if filing_scope or year is not None else (years[0] if years else None)
    )
    summaries = (
        lobbying_donations.donor_summaries(donations, year) if filing_scope else {}
    )
    available = donations.metadata["state"] == REPORTED
    # The roster is small; fetch projected names once and order the whole match
    # set, never just the current page. Source names and numbers break amount ties.
    rows = db.execute(
        _lobbyist_names(
            pair,
            query,
            name_match,
            prefer_direct,
            include_number=filing_scope,
        )
    ).all()
    total = len(rows)
    people = []
    for row in rows:
        key = (row.registration_number, selected_year)
        summary = summaries.get(row.registration_number, {})
        amount = (
            summary.get("contributions") if filing_scope else donations.amounts.get(key)
        )
        absent = (
            not summary
            if filing_scope
            else selected_year is not None and key not in donations.amounts
        )
        state = (
            REPORTED
            if amount is not None
            else "no_records"
            if available and absent
            else UNAVAILABLE
        )
        people.append(
            {
                **dict(row._mapping),
                "donation_amount": str(amount) if amount is not None else None,
                "donation_state": state,
                **(
                    {
                        "partial_contributions": summary.get("partial_contributions"),
                        "recipient_count": summary.get("recipient_count"),
                    }
                    if filing_scope
                    else {}
                ),
            }
        )
    if sort == "documented" and filing_scope:
        people.sort(
            key=lambda person: lobbying_donations.documented_order(
                person["donation_amount"], person["partial_contributions"]
            )
        )
    elif sort in {"donations_desc", "donations_asc"}:
        # Python's stable sort retains the database's name/registration ordering.
        people.sort(
            key=lambda person: (
                person["donation_amount"] is None,
                person.get("partial_contributions") is None,
                Decimal(person["donation_amount"] or "0")
                * (-1 if sort == "donations_desc" else 1),
            )
        )
    eligible = sum(person["donation_state"] == REPORTED for person in people)
    page = people[offset : offset + limit]
    return {
        **base,
        "state": REPORTED if total else NOT_REPORTED,
        "total": total,
        "has_more": offset + len(page) < total,
        "donations": {
            **donations.metadata,
            "year": selected_year,
            "eligible_count": eligible if available else None,
            **(
                {
                    "current_year": lobbying_donations.last_completed_year() + 1,
                    "partial_count": sum(
                        p["partial_contributions"] is not None for p in people
                    )
                    if available
                    else None,
                }
                if filing_scope
                else {}
            ),
        },
        "lobbyists": page,
    }


def sitemap_records(db: Session, pair: PublishedPair | None) -> dict:
    """Every lobbying record page worth a sitemap entry, from one published pair.

    Two lists, each A to Z by the filed name, carrying only what an address needs:

    * ``principals`` -- every organisation with at least 1 row in the Board's
      spending file. That is the same test the directory uses for ``linkable``:
      a principal that appears only on a lobbyist's association list has no page
      to open, so it is left out rather than advertised as a 404.
    * ``lobbyists`` -- every lobbyist on the Board's current registration list.
      A registration number absent from that list still answers, but its page
      says so and carries ``noindex``, so it is not listed either.

    No dates. The pair has 1 copy date for every row, and Google trusts ``lastmod``
    site-wide only when it is consistently accurate, so a shared fetch date copied
    onto thousands of entries is worse than none (the same reasoning as the
    committee sitemap in ``alethical/api/routers/public.py``).

    Empty lists when no pair is published, so the sitemap section is empty rather
    than a 503 that takes the other sections' reader with it.
    """
    if pair is None:
        return {**_stamp(pair), "state": UNAVAILABLE, "principals": [], "lobbyists": []}
    spending = schema.LobbyingExpenditureRow
    newest = func.row_number().over(
        partition_by=spending.entity_id,
        order_by=(spending.report_year.desc().nulls_last(), spending.row_number.desc()),
    )
    named = (
        select(spending.entity_id, spending.principal, newest.label("choice"))
        .where(
            spending.snapshot_id == pair.expenditure_snapshot_id,
            spending.entity_id.is_not(None),
        )
        .subquery()
    )
    principals = db.execute(
        select(named.c.entity_id, named.c.principal)
        .where(named.c.choice == 1)
        .order_by(named.c.principal, named.c.entity_id)
    ).all()
    lobbyist = schema.LobbyistRow
    lobbyists = db.execute(
        select(lobbyist.registration_number, lobbyist.name)
        .where(lobbyist.snapshot_id == pair.lobbyist_snapshot_id)
        .order_by(lobbyist.name, lobbyist.registration_number)
    ).all()
    return {
        **_stamp(pair),
        "state": REPORTED,
        "principals": [
            {"entity_id": int(entity_id), "name": name}
            for entity_id, name in principals
        ],
        "lobbyists": [
            {"registration_number": number, "name": name} for number, name in lobbyists
        ],
    }


def summary(db: Session, pair: PublishedPair | None) -> dict:
    base = _stamp(pair)
    if pair is None:
        return {
            **base,
            "state": UNAVAILABLE,
            "registered_lobbyists": None,
            "principals_reporting": None,
            "latest_reported_year": None,
            "first_year": None,
            "last_year": None,
        }
    row = schema.LobbyingExpenditureRow
    # Keep blank years in the date range, but count organizations only for the
    # latest year with a stated figure. The roster count is independent of spending.
    stated = or_(*(getattr(row, name).is_not(None) for name in MONEY_COLUMNS))
    latest_year = _latest_year_query(pair).correlate(None).scalar_subquery()
    people = schema.LobbyistRow
    roster_size = (
        select(func.count())
        .select_from(people)
        .where(people.snapshot_id == pair.lobbyist_snapshot_id)
        .scalar_subquery()
    )
    first_year, last_year, latest, principals, lobbyists = db.execute(
        select(
            func.min(row.report_year),
            func.max(row.report_year),
            func.max(row.report_year).filter(stated),
            func.count(func.distinct(row.entity_id)).filter(
                stated, row.report_year == latest_year
            ),
            roster_size,
        ).where(row.snapshot_id == pair.expenditure_snapshot_id)
    ).one()
    return {
        **base,
        "first_year": first_year,
        "last_year": last_year,
        "state": REPORTED,
        "registered_lobbyists": lobbyists,
        "principals_reporting": principals,
        "latest_reported_year": latest,
    }


def principal(db: Session, pair: PublishedPair | None, entity_id: int) -> dict:
    base = {**_stamp(pair), "entity_id": entity_id}
    if pair is None:
        return {
            **base,
            "state": UNAVAILABLE,
            "name": None,
            "latest_reported_year": None,
            "source_latest_year": None,
            "spending": {"state": UNAVAILABLE, "rows": []},
            "lobbyists": {"state": UNAVAILABLE, "rows": [], "total": None},
        }
    row = schema.LobbyingExpenditureRow
    spending = db.execute(
        select(
            row.principal,
            row.report_year,
            row.row_number,
            *(getattr(row, name) for name in MONEY_COLUMNS),
        )
        .where(
            row.snapshot_id == pair.expenditure_snapshot_id,
            row.entity_id == str(entity_id),
        )
        .order_by(row.report_year.desc().nulls_last(), row.row_number.desc())
    ).all()
    association = schema.LobbyistAssociation
    lobbyist = schema.LobbyistRow
    registered = db.execute(
        select(
            lobbyist.registration_number,
            lobbyist.name,
            lobbyist.formatted_name,
            association.principal_name,
        )
        .join(
            association,
            (association.snapshot_id == lobbyist.snapshot_id)
            & (association.registration_number == lobbyist.registration_number),
        )
        .where(
            lobbyist.snapshot_id == pair.lobbyist_snapshot_id,
            association.entity_id == entity_id,
        )
        .distinct()
        .order_by(
            lobbyist.name, lobbyist.registration_number, association.principal_name
        )
    ).all()
    name = spending[0].principal if spending else None
    source_years, source_latest_year, latest_reported_year = spending_coverage(
        db, pair, entity_id
    )
    return {
        **base,
        "state": REPORTED if spending else "no_spending_rows",
        "name": name,
        "latest_reported_year": latest_reported_year,
        "source_latest_year": source_latest_year,
        "source_years": source_years,
        "spending": {
            "state": REPORTED if spending else "no_spending_rows",
            "rows": [
                {
                    "year": item.report_year,
                    "record_number": item.row_number,
                    **{
                        key: str(getattr(item, key))
                        if getattr(item, key) is not None
                        else None
                        for key in MONEY_COLUMNS
                    },
                }
                for item in spending
            ],
        },
        "lobbyists": {
            "state": REPORTED if registered else NOT_REPORTED,
            "total": len({item.registration_number for item in registered}),
            "rows": [
                {
                    "registration_number": item.registration_number,
                    "name": item.name,
                    "formatted_name": item.formatted_name,
                    "principal_name_as_listed": item.principal_name,
                    "principal_name_differs": name is not None
                    and item.principal_name != name,
                }
                for item in registered
            ],
        },
    }


def _contributions(
    db: Session,
    registration_number: str,
    donation_year: int | None = None,
    *,
    show_partial: bool = False,
) -> dict:
    try:
        release = current_release(db)
    except ReleaseNoLongerHeld:
        release = None
    if release is None:
        return {
            "state": UNAVAILABLE,
            "years": [],
            "payment_count": None,
            "committee_count": None,
            "release_id": None,
            "copied_at": None,
            "source_url": None,
        }
    row = schema.CampaignFinanceContributionRow
    evidence = lobbying_donations.read_evidence(db, release.contributions)
    if (evidence is not None or show_partial) and not lobbying_donations.rows_are_held(
        db, release.contributions
    ):
        return {
            "state": UNAVAILABLE,
            "years": [],
            "payment_count": None,
            "committee_count": None,
            "release_id": str(release.id),
            "copied_at": release.copied_at(release.contributions.dataset),
            "source_url": release.contributions.source_url,
        }
    missing_years = {
        item["year"]
        for item in (evidence or {}).get("unresolved_donors", [])
        if item["donor_registration_number"] == registration_number
        and (donation_year is None or item["year"] == donation_year)
    }
    proof_numbers = lobbying_donations.proof_associations(evidence, registration_number)
    columns = (
        "row_number",
        "recipient_reg_num",
        "recipient",
        "recipient_type",
        "contributor",
        "contrib_reg_num",
        *(("contrib_employer_name",) if not show_partial else ()),
        "amount",
        "receipt_date",
        "year",
        "in_kind",
        "in_kind_descr",
    )
    rows = db.execute(
        select(*(getattr(row, column) for column in columns))
        .where(
            row.snapshot_id == release.contributions.snapshot_id,
            *((row.year == donation_year,) if donation_year is not None else ()),
            or_(
                and_(
                    row.contrib_reg_num == registration_number,
                    row.contrib_type == "Lobbyist",
                ),
                and_(
                    row.row_number.in_(proof_numbers),
                    or_(row.contrib_reg_num.is_(None), row.contrib_reg_num == ""),
                    row.contrib_type.in_(("Lobbyist", "Individual")),
                ),
            ),
            row.receipt_type == "Contribution",
        )
        .order_by(
            row.year.desc().nulls_last(),
            row.receipt_date.desc().nulls_last(),
            row.row_number.desc(),
        )
    ).all()
    if proof_numbers:
        today = lobbying_donations.local_date()
        rows = [
            item
            for item in rows
            if item.contrib_reg_num
            or lobbying_donations.matches_proof(
                item, proof_numbers[item.row_number], today
            )
        ]
    if show_partial and evidence:
        observed_years = {item.year for item in rows}
        missing_years.update(
            recipient["year"]
            for recipient in evidence["recipients"]
            if registration_number in recipient["donors"]
            and recipient["year"] not in observed_years
            and (donation_year is None or donation_year == recipient["year"])
        )
    missing_matches = bool(missing_years)
    if missing_matches and (not show_partial or not rows):
        # The new read labels unresolved donor matches instead of presenting the
        # independently attributed rows as a complete list. Preserve old readers.
        return {
            "state": UNAVAILABLE,
            "years": [_unavailable_year(y) for y in sorted(missing_years, reverse=True)]
            if show_partial
            else [],
            "payment_count": None,
            "committee_count": None,
            "release_id": str(release.id),
            "copied_at": release.copied_at(release.contributions.dataset),
            "source_url": release.contributions.source_url,
            **({"missing_matches": True} if show_partial else {}),
            "evidence_id": evidence["id"],
            "evidence_checked_at": evidence["checked_at"],
        }
    if not rows and not show_partial:
        try:
            _refuse_if_rows_are_gone(
                db, release, schema.CampaignFinanceDataset.contributions
            )
        except ReleaseNoLongerHeld:
            return {
                "state": UNAVAILABLE,
                "years": [],
                "payment_count": None,
                "committee_count": None,
                "release_id": str(release.id),
                "copied_at": release.copied_at(release.contributions.dataset),
                "source_url": release.contributions.source_url,
            }
    numbers = sorted(
        {
            item.recipient_reg_num
            for item in rows
            if item.recipient_reg_num and item.recipient_reg_num != "0"
        }
    )
    # These numbers are recipients already observed in this pinned contribution
    # snapshot, which proves they have held committee rows. Re-reading all their
    # donations and expenditures to establish that same fact takes seconds.
    linkable = frozenset(numbers)
    filer = schema.CampaignFinanceFiler
    current = schema.CampaignFinanceFilingCurrentSnapshot
    # The Board register describes a candidate's registered office. It is
    # not proof of the district they sought in any earlier filing year.
    register = {}
    if numbers:
        for entry in db.execute(
            select(
                filer.registration_number,
                filer.kind,
                filer.office,
                filer.district,
                filer.retained_from_snapshot_id,
            )
            .join(current, current.snapshot_id == filer.snapshot_id)
            .where(current.id.is_(True), filer.registration_number.in_(numbers))
        ):
            info = {"kind": entry.kind.name}
            if (
                show_partial
                and entry.kind == schema.CampaignFinanceFilerKind.candidate_committee
                and entry.retained_from_snapshot_id is None
                and entry.office
            ):
                info.update(
                    registered_office=entry.office, registered_district=entry.district
                )
            register[entry.registration_number] = info
    years: dict[int | None, dict] = {}
    today = lobbying_donations.local_date()
    for item in rows:
        year = years.setdefault(
            item.year, {"year": item.year, "payment_count": 0, "committees": {}}
        )
        # A missing number is not an identity shared by every unnamed recipient.
        number = item.recipient_reg_num if item.recipient_reg_num in linkable else None
        key = number or (None, item.recipient or item.row_number)
        group = year["committees"].setdefault(
            key,
            {
                "registration_number": number
                if show_partial
                else item.recipient_reg_num,
                "name": item.recipient,
                **register.get(number, {"kind": None}),
                "recipient_type": item.recipient_type,
                "linkable": item.recipient_reg_num in linkable,
                "payments": [],
                "payment_count": 0,
            },
        )
        group["payments"].append(
            {
                "record_number": item.row_number,
                "contributor_name": item.contributor,
                "employer": None if show_partial else item.contrib_employer_name,
                "amount": str(item.amount) if item.amount is not None else None,
                "received_on": item.receipt_date,
                **(
                    {"excluded_date": True}
                    if show_partial
                    and item.receipt_date
                    and item.year is not None
                    and (
                        item.receipt_date.year != item.year or item.receipt_date > today
                    )
                    else {}
                ),
                "in_kind": item.in_kind,
                "in_kind_description": item.in_kind_descr,
                "identity_basis": "official_report"
                if item.row_number in proof_numbers and not item.contrib_reg_num
                else "source_registration_number",
            }
        )
        group["payment_count"] += 1
        year["payment_count"] += 1
    return {
        "state": REPORTED if rows else NOT_REPORTED,
        "evidence_id": evidence["id"] if evidence else None,
        "evidence_checked_at": evidence["checked_at"] if evidence else None,
        "payment_count": len(rows),
        **({"missing_matches": missing_matches} if show_partial else {}),
        "committee_count": len(numbers),
        "release_id": str(release.id),
        "copied_at": release.copied_at(release.contributions.dataset),
        "source_url": release.contributions.source_url,
        "years": [
            {
                **year,
                "committee_count": len(year["committees"]),
                "committees": list(year["committees"].values()),
            }
            for year in years.values()
        ],
    }


def lobbyist(
    db: Session,
    pair: PublishedPair | None,
    registration_number: str,
    *,
    donation_year: int | None = None,
    show_partial: bool = False,
) -> dict:
    base = {**_stamp(pair), "registration_number": registration_number}
    contributions = _contributions(
        db, registration_number, donation_year, show_partial=show_partial
    )
    if pair is None:
        return {
            **base,
            "state": UNAVAILABLE,
            "name": None,
            "formatted_name": None,
            "principals": {"state": UNAVAILABLE, "rows": [], "total": None},
            "contributions": contributions,
        }
    row = schema.LobbyistRow
    person = db.execute(
        select(
            row.name,
            row.formatted_name,
            _latest_year_query(pair).scalar_subquery().label("latest_year"),
        ).where(
            row.snapshot_id == pair.lobbyist_snapshot_id,
            row.registration_number == registration_number,
        )
    ).one_or_none()
    association = schema.LobbyistAssociation
    spending = schema.LobbyingExpenditureRow
    spending_name = (
        select(spending.principal)
        .where(
            spending.snapshot_id == pair.expenditure_snapshot_id,
            spending.entity_id == cast(association.entity_id, String),
        )
        .order_by(spending.report_year.desc().nulls_last(), spending.row_number.desc())
        .limit(1)
        .scalar_subquery()
    )
    resolves = (
        select(spending.row_number)
        .where(
            spending.snapshot_id == pair.expenditure_snapshot_id,
            spending.entity_id == cast(association.entity_id, String),
        )
        .exists()
    )
    associations = db.execute(
        select(
            association.entity_id,
            association.principal_name,
            association.position,
            spending_name.label("spending_name"),
            resolves.label("linkable"),
        )
        .where(
            association.snapshot_id == pair.lobbyist_snapshot_id,
            association.registration_number == registration_number,
        )
        .order_by(association.position)
    ).all()
    return {
        **base,
        "state": REPORTED if person else "not_registered_today",
        "name": person.name if person else None,
        "formatted_name": person.formatted_name if person else None,
        "latest_reported_year": person.latest_year
        if person
        else _latest_year(db, pair),
        "principals": {
            "state": REPORTED if associations else "not_registered_today",
            "total": len({item.entity_id for item in associations}),
            "rows": [
                {
                    "entity_id": item.entity_id,
                    "name": item.principal_name,
                    "spending_name": item.spending_name,
                    "position": item.position,
                    "linkable": item.linkable,
                    "state": REPORTED if item.linkable else "no_spending_rows",
                }
                for item in associations
            ],
        },
        "contributions": contributions,
    }


def _unavailable_year(year):
    return dict(
        year=year,
        payment_count=None,
        committee_count=None,
        committees=[],
        **lobbying_donations.summary({}, UNAVAILABLE),
    )


def lobbyist_filing_profile(
    db: Session, pair: PublishedPair | None, number: str
) -> dict:
    """Keep the existing public projection. Only add public, source-bound sums."""
    profile = lobbyist(db, pair, number, show_partial=True)
    raw = profile["contributions"]
    raw["current_year"] = lobbying_donations.last_completed_year() + 1
    raw["all_years"] = lobbying_donations.summary({}, UNAVAILABLE)
    if not pair or profile["state"] != REPORTED or raw["state"] != REPORTED:
        if raw["state"] == NOT_REPORTED:
            raw["all_years"] = lobbying_donations.summary({}, NOT_REPORTED)
        return profile
    gifts = annual_donations(
        db,
        pair.lobbyist_snapshot_id,
        include_current=True,
        registration=number,
    )
    if not lobbying_donations.same_source(raw, gifts.metadata):
        raw["missing_matches"] = True
        return profile
    totals = lobbying_donations.donor_profile_summary(gifts, number, raw)
    raw["all_years"] = totals["all_years"]
    annual = {item["year"]: item for item in totals["annual_summaries"]}
    for group in raw["years"]:
        year = group["year"]
        group.update(annual.get(year, lobbying_donations.summary({}, UNAVAILABLE)))
        for committee in group["committees"]:
            key = (number, year, committee["registration_number"])
            amount = gifts.by_recipient.get(key)
            values = [payment["amount"] for payment in committee["payments"]]
            verified = (
                amount is not None
                and values
                and None not in values
                and amount == sum(map(Decimal, values), Decimal(0))
            )
            partial = gifts.documented_by_recipient.get(key)
            committee.update(
                contributions=str(amount) if verified else None,
                partial_contributions=str(partial)
                if partial is not None and not verified
                else None,
            )
        # Profile rows follow the displayed amount, keeping each subtotal labeled.
        group["committees"].sort(
            key=lambda c: (
                *lobbying_donations.documented_order(
                    c["contributions"], c["partial_contributions"]
                ),
                c["name"] or "",
                c["registration_number"] or "",
            )
        )
    # Unresolved-only years must remain selectable without implying a zero.
    absent = annual.keys() - {group["year"] for group in raw["years"]}
    if absent:
        raw["years"].extend(_unavailable_year(y) for y in absent)
        raw["years"].sort(key=lambda group: group["year"] or 0, reverse=True)
    return profile
