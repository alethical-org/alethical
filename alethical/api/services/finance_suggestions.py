"""The Alethical.AI dropdown's names and links, without full-directory calculations.

Name matching, source eligibility and ordering stay shared with complete searches.
Bill suggestions use literal words; the full bill search retains spelling expansion.
Counts, donation totals and bill-card details are not part of this projection.
Every group reads the same pinned database view; missing sources stay unavailable.
"""

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import load_only, selectinload

from alethical.api.routers.public import (
    BILL_SEARCH_COLUMNS,
    bill_number_clause,
    get_session_by_slug,
    search_words,
)
from alethical.api.serializers import ai_analysis_payload
from alethical.api.services import campaign_finance_register as register
from alethical.api.services import campaign_finance_search as search
from alethical.api.services import committee_finance, lobbying
from alethical.api.services.finance_name_matching import (
    indexed_discovery_match,
    prepare_discovery_match,
)
from alethical.db import models as m
from alethical.pipeline import campaign_finance_name_summary as summaries
from alethical.pipeline.campaign_finance_reader import ReleaseNoLongerHeld


def _group(kind, rows=(), *, reason=None):
    return {
        "kind": kind,
        "state": "unavailable" if reason else "reported" if rows else "not_reported",
        "reason": reason,
        "results": list(rows),
    }


def _money_answer(state, groups, limit):
    # Every raw group is already read up to the requested limit. A shorter result
    # proves exhaustion without a COUNT; a full page must still use full search.
    for group in groups:
        group["complete"] = (
            group["state"] in ("reported", "not_reported")
            and len(group["results"]) < limit
        )
    return {"state": state, "groups": groups}


def money(db, typed: str, limit: int):
    committee_finance.pin_to_one_view(db)
    if len(typed) < search.MIN_QUERY_LENGTH:
        return _money_answer(
            "unavailable",
            [
                _group(kind, reason=search.QUERY_TOO_SHORT)
                for kind in (
                    search.PEOPLE,
                    search.COMMITTEES,
                    search.GAVE,
                    search.GOT_PAID,
                    search.GOT_PAID_INDEPENDENT,
                    search.LOBBYISTS,
                    search.PRINCIPALS,
                )
            ],
            limit,
        )
    try:
        release = committee_finance.current_release(db)
    except ReleaseNoLongerHeld:
        release = None
    groups = [_people(db, typed, limit), _committees(db, typed, limit)]
    groups.extend(_payment_names(db, release, typed, limit))
    pair = lobbying.published_pair(db)
    groups.extend(_lobbying(db, pair, typed, limit))
    return _money_answer("reported", groups, limit)


def _people(db, typed, limit):
    session_id = db.scalar(
        select(m.LegislativeSession.id).where(m.LegislativeSession.is_current.is_(True))
    )
    if session_id is None:
        return _group(search.PEOPLE, reason=search.NO_CURRENT_SESSION)
    person, service, district, chamber = (
        m.Legislator,
        m.LegislatorServicePeriod,
        m.District,
        m.Chamber,
    )
    rows = db.execute(
        select(
            person.id,
            person.full_name,
            chamber.slug.label("chamber"),
            district.code.label("district_code"),
        )
        .join(service, service.legislator_id == person.id)
        .join(district, district.id == service.district_id)
        .join(chamber, chamber.id == service.chamber_id)
        .where(
            service.session_id == session_id,
            service.is_current.is_(True),
            district.code.not_like("%-unknown"),
            indexed_discovery_match(person.full_name, typed),
        )
        .order_by(
            register.name_words_contain(person.full_name, typed).desc(),
            person.sort_name,
            person.id,
        )
        .limit(limit)
    ).all()
    return _group(
        search.PEOPLE,
        [{"kind": "person", **dict(row._mapping), "id": str(row.id)} for row in rows],
    )


def _committees(db, typed, limit):
    # This shared read preserves the register's replaced-row guard and its exact
    # current-only population. Directory filters and subtype inference are unused.
    summary = register.register_summary(db)
    if summary.state != "reported":
        return _group(search.COMMITTEES, reason=summary.reason)
    filer = m.CampaignFinanceFiler
    named = indexed_discovery_match(filer.name, typed)
    number = register.exact_registration_number(typed)
    if number is not None:
        # Matches the complete committee search: a whole registration number names its
        # current committee, and a partial number names nothing.
        named = or_(named, filer.registration_number == number)
    rows = db.execute(
        select(filer.registration_number, filer.name, filer.kind)
        .where(
            filer.snapshot_id == summary.snapshot_id,
            filer.retained_from_snapshot_id.is_(None),
            named,
        )
        .order_by(*register._committee_order(filer, register.SORT_BY_NAME, typed))
        .limit(limit)
    ).all()
    return _group(
        search.COMMITTEES,
        [
            {
                "kind": "committee",
                "registration_number": row.registration_number,
                "name": row.name,
                "filer_kind": row.kind.value,
            }
            for row in rows
        ],
    )


def _payment_names(db, release, typed, limit):
    if release is None:
        return [
            _group(kind, reason=search.NO_RELEASE) for kind, *_ in search._NAME_GROUPS
        ]
    held = search.summary_source_counts(db, release)
    name_match = prepare_discovery_match(db, typed)
    groups = []
    for kind, role, dataset, model, column in search._NAME_GROUPS:
        file = release.file_for(dataset)
        if kind in held:
            if held[kind] != file.row_count:
                groups.append(_group(kind, reason="incomplete_source"))
                continue
            summary = summaries.Summary
            column = summary.name
            stmt = select(column.label("name")).where(
                summary.snapshot_id == file.snapshot_id,
                summary.record_kind == search.SUMMARY_KINDS[kind],
            )
        else:
            stmt = (
                select(column.label("name"))
                .where(model.snapshot_id == file.snapshot_id, column.is_not(None))
                .group_by(column)
            )
        candidates = search.direct_names_first(stmt, column, typed, name_match, limit)
        names = db.scalars(
            select(candidates.c.name)
            .order_by(candidates.c.direct.desc(), candidates.c.name)
            .limit(limit)
        ).all()
        groups.append(
            _group(
                kind,
                [
                    {"kind": "payment_name", "role": role, "name": name}
                    for name in names
                ],
            )
        )
    return groups


def _lobbying(db, pair, typed, limit):
    if pair is None:
        return [
            _group(kind, reason="no_lobbying_release")
            for kind in (search.LOBBYISTS, search.PRINCIPALS)
        ]
    lobbyist = m.LobbyistRow
    rows = db.execute(
        select(lobbyist.registration_number, lobbyist.name)
        .where(
            lobbyist.snapshot_id == pair.lobbyist_snapshot_id,
            indexed_discovery_match(lobbyist.name, typed),
        )
        .order_by(
            register.name_words_contain(lobbyist.name, typed).desc(),
            lobbyist.name,
            lobbyist.registration_number,
        )
        .limit(limit)
    ).all()
    people = _group(
        search.LOBBYISTS, [{"kind": "lobbyist", **dict(row._mapping)} for row in rows]
    )
    names = lobbying._principal_names(pair)
    rows = db.execute(
        select(names.c.entity_id, names.c.name)
        .where(indexed_discovery_match(names.c.name, typed))
        .order_by(
            register.name_words_contain(names.c.name, typed).desc(),
            names.c.name,
            names.c.entity_id,
        )
        .limit(limit)
    ).all()
    return [
        people,
        _group(
            search.PRINCIPALS,
            [
                {"kind": "principal", "entity_id": int(row.entity_id), "name": row.name}
                for row in rows
            ],
        ),
    ]


def bills(db, typed: str, limit: int):
    if len(typed) < search.MIN_QUERY_LENGTH:
        return []
    session = get_session_by_slug(db, None)
    rows = _bill_suggestions(db, session, typed, limit)
    if rows:
        return rows
    # A new Legislature takes office before its first bills are filed, and its
    # numbers start over. Until it holds a match, the last Legislature's bills stay
    # findable; each suggestion carries its full key, so it opens that bill.
    previous = db.scalar(
        select(m.LegislativeSession).where(
            m.LegislativeSession.jurisdiction_id == session.jurisdiction_id,
            m.LegislativeSession.session_number == session.session_number - 1,
            m.LegislativeSession.session_type == m.SessionType.regular,
        )
    )
    return _bill_suggestions(db, previous, typed, limit) if previous else []


def _bill_suggestions(db, session, typed: str, limit: int):
    number = bill_number_clause(typed)
    stmt = m.bill_list_stmt(
        session.id, text_query=typed if number is None else None, directory=True
    )
    # A name fragment must not expand into unrelated bill words. Each significant
    # word matches literally in any of the same three bill text fields. The shared
    # contains predicate escapes %, _ and backslash instead of treating wildcards
    # as a request for unrelated results.
    clause = (
        number
        if number is not None
        else and_(
            *(
                or_(
                    *(
                        register.name_contains(column, word)
                        for column in BILL_SEARCH_COLUMNS
                    )
                )
                for word in search_words(typed)
            )
        )
    )
    if clause is not None:
        stmt = stmt.where(clause)
    stmt = stmt.options(
        load_only(
            m.Bill.bill_key, m.Bill.file_type, m.Bill.file_number, m.Bill.description
        ),
        selectinload(
            m.Bill.enrichments.and_(
                m.AIEnrichment.enrichment_type == m.EnrichmentType.bill_summary,
                m.AIEnrichment.is_current.is_(True),
            )
        ),
    ).limit(limit)
    rows = []
    for bill in db.scalars(stmt):
        analysis = ai_analysis_payload(bill.enrichments)
        rows.append(
            {
                "id": bill.bill_key,
                "file_type": bill.file_type,
                "file_number": bill.file_number,
                # The Legislature's short description names a bill with no
                # current summary, which is now listed too (#2761).
                "description": (bill.description or "").strip() or None,
                "summary_available": bool(analysis and analysis.summary),
                "ai_analysis": {"short_title": analysis.short_title}
                if analysis
                else None,
            }
        )
    return rows
