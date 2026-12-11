"""Rank individual gifts and outgoing refunds without promoting a spelling to a person."""

from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy import String, and_, case, cast, func, literal, or_, select

from alethical.api.services import committee_finance, identity_confirmations
from alethical.api.services.campaign_finance_register import name_words_contain
from alethical.db import models as m


def confirmed_rows(db, kind, snapshot, year):
    """Evaluate fingerprints only for spellings with an active reviewed decision."""
    claims, records = m.IdentityConfirmation, m.IdentityConfirmedRecord
    owners = db.scalars(
        select(claims.entity_id)
        .where(claims.active, claims.record_kind == kind)
        .distinct()
    ).all()
    if not owners:
        return None
    canonical = {owner: identity_confirmations._today(db, owner).id for owner in owners}
    redirects = {old: new for old, new in canonical.items() if old != new}
    owner = (
        case(redirects, value=claims.entity_id, else_=claims.entity_id)
        if redirects
        else claims.entity_id
    )
    person = m.IdentityEntity
    printed = identity_confirmations._PRINTED[kind]
    rows = printed.model
    matched = (
        select(rows.row_number.label("row_number"), person.id, person.name, person.kind)
        .select_from(claims)
        .join(records, (records.confirmation_id == claims.id) & records.active)
        .join(
            rows,
            (printed.name == claims.record_key)
            & (rows.snapshot_id == snapshot)
            & (printed.fingerprint(kind) == records.fingerprint),
        )
        .join(person, person.id == owner)
        .where(claims.active, claims.record_kind == kind, person.status == "active")
    )
    if year is not None:
        matched = matched.where(rows.year == year)
    return matched.cte("confirmed_" + kind).prefix_with("MATERIALIZED")


def _rows(db, release, scope, *, refunds, refund_filter):
    g, e = m.CampaignFinanceContributionRow, m.CampaignFinanceExpenditureRow
    model, filed, source, kind = (
        (e, e.vendor_name, release.expenditures, "payee_name")
        if refunds
        else (g, g.contributor, release.contributions, "donor_name")
    )
    matched = confirmed_rows(db, kind, source.snapshot_id, scope.year)
    person_id = cast(literal(None), String)
    title = filed
    unresolved = filed
    if matched is not None:
        is_person = matched.c.kind == "person"
        person_id = case((is_person, cast(matched.c.id, String)))
        title = case((is_person, matched.c.name), else_=filed)
        unresolved = case((is_person, None), else_=filed)
    stmt = (
        select(
            title.label("title"),
            person_id.label("person_id"),
            unresolved.label("filed_name"),
            model.amount.label("amount"),
            literal(refunds).label("refund"),
            (literal(None, String) if refunds else func.lower(g.in_kind)).label("form"),
            (literal(None, String) if refunds else g.recipient_reg_num).label(
                "registration"
            ),
            (literal(None, String) if refunds else g.contrib_employer_name).label(
                "employer"
            ),
        )
        .select_from(model)
        .where(model.snapshot_id == source.snapshot_id)
    )
    if matched is not None:
        stmt = stmt.outerjoin(matched, matched.c.row_number == model.row_number)
    if scope.year:
        stmt = stmt.where(model.year == scope.year)
    if refunds:
        stmt = stmt.where(refund_filter(e), filed.is_not(None))
        if matched is not None:
            stmt = stmt.where(or_(matched.c.kind.is_(None), matched.c.kind == "person"))
    else:
        stmt = stmt.where(
            g.contrib_type.in_(["Individual", "Lobbyist"]),
            g.receipt_type == "Contribution",
        )
    if scope.q:
        matches = [name_words_contain(filed, scope.q)]
        if not refunds:
            matches.append(g.contrib_employer_name.icontains(scope.q, autoescape=True))
        if matched is not None:
            matches.append(name_words_contain(matched.c.name, scope.q))
        stmt = stmt.where(or_(*matches))
    return stmt, matched is not None


def ranking(db, release, scope, refund_filter, *, gifts_covered):
    gifts, split = _rows(db, release, scope, refunds=False, refund_filter=refund_filter)
    refunds, _ = _rows(db, release, scope, refunds=True, refund_filter=refund_filter)
    ranked_gifts = gifts
    if not scope.q and scope.year is None:
        # Most contribution rows qualify. Read them in filing order through the
        # primary key rather than revisiting scattered pages in employer order.
        # OFFSET 0 keeps this scan separate from the grouping above it. The
        # detail lookup below still uses its selective name index.
        ranked_gifts = select(
            gifts.order_by(m.CampaignFinanceContributionRow.row_number)
            .offset(0)
            .subquery()
        )
    rows = ranked_gifts.union_all(refunds).subquery()
    c = rows.c
    gift = ~c.refund
    fields = {}
    for key, predicate in [
        ("total_giving", gift),
        ("cash", and_(gift, c.form == "no")),
        ("in_kind_value", and_(gift, c.form == "yes")),
        ("refunds", c.refund),
    ]:
        fields[key] = func.sum(c.amount).filter(predicate)
        fields[key + "_missing"] = func.count().filter(predicate & c.amount.is_(None))
        if key != "total_giving":
            fields[key + "_count"] = func.count().filter(predicate)
    # An unknown payment form still has a reported gift amount. Never assign it to cash.
    unknown = gift & or_(c.form.is_(None), c.form.not_in(["yes", "no"]))
    fields["unclassified_gifts"] = func.count().filter(unknown)
    fields["itemized_amount"] = fields["total_giving"]  # saved scopes and older readers
    fields["records"] = func.count().filter(gift)
    fields["rows_without_registration"] = func.count().filter(
        gift & c.registration.is_(None)
    )
    key = case(
        (c.person_id.is_not(None), literal("person-") + c.person_id),
        else_=func.md5(cast(func.jsonb_build_array(c.filed_name), String)),
    )
    refund_held = bool(
        committee_finance._covers_year(
            db, release, release.expenditures.dataset, scope.year
        )
        if scope.year
        else release.expenditures.row_count
        or db.scalar(
            select(m.CampaignFinanceExpenditureRow.row_number)
            .where(
                m.CampaignFinanceExpenditureRow.snapshot_id
                == release.expenditures.snapshot_id
            )
            .limit(1)
        )
    )
    ranked = select(
        key.label("key"),
        func.coalesce(c.title, "Not given").label("title"),
        c.person_id,
        c.filed_name.label("_filed_name"),
        literal(split).label("_split"),
        literal(str(release.id)).label("_money_version"),
        literal(release.expenditures.source_url).label("_refund_source"),
        literal(release.copied_at(release.expenditures.dataset)).label(
            "_refund_retrieved"
        ),
        literal(refund_held).label("refunds_covered"),
        literal(gifts_covered).label("gifts_covered"),
        *(expression.label(label) for label, expression in fields.items()),
    ).group_by(c.person_id, c.title, c.filed_name)
    return ranked, gifts.subquery()


def add_gift_details(db, rows, gifts):
    """Count distinct recipients and retain exact employer spellings for the visible groups."""
    if not rows:
        return []
    c = gifts.c
    names = {
        r["_filed_name"]
        for r in rows
        if not r["person_id"] and r["_filed_name"] is not None
    }
    people = {r["person_id"] for r in rows if r["person_id"]}
    clauses = []
    if names:
        clauses.append(c.person_id.is_(None) & c.filed_name.in_(names))
    if people:
        clauses.append(c.person_id.in_(people))
    if any(r["person_id"] is None and r["_filed_name"] is None for r in rows):
        clauses.append(c.person_id.is_(None) & c.filed_name.is_(None))
    details = {
        (person_id, spelling): (count, employers or [])
        for person_id, spelling, count, employers in db.execute(
            select(
                c.person_id,
                c.filed_name,
                func.count(func.distinct(c.registration)).label(
                    "recipient_registrations"
                ),
                func.array_agg(
                    aggregate_order_by(func.distinct(c.employer), c.employer)
                ).filter(c.employer.is_not(None)),
            )
            .where(or_(*clauses))
            .group_by(c.person_id, c.filed_name)
        )
    }
    enriched = []
    for row in rows:
        count, employers = details.get((row["person_id"], row["_filed_name"]), (0, []))
        enriched.append(
            dict(
                row,
                recipient_registrations=count,
                _employers=employers,
                employer_as_filed=" · ".join(employers) or None,
            )
        )
    return enriched
