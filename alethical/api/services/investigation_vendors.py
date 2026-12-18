"""Rank filed payee names and compare only the records covered by identity evidence."""

from decimal import Decimal
from typing import Literal

from sqlalchemy import case, distinct, exists, func, literal, select, true, or_

from alethical.api.services import (
    committee_finance,
    finance_versions,
    finance_payment_kinds as kinds,
    identity_confirmations as identities,
)
from alethical.api.services.campaign_finance_register import name_words_contain
from alethical.db import models as m
from alethical.pipeline import campaign_finance_reader as reader

Category = Literal["expenditures", "independent"]
Sort = Literal["amount", "payers", "name", "amount_smallest", "records"]
AmountFilter = Literal["any", "ge1k", "ge10k", "lt1k"]


def source_scope(db, category, version, *, house=False):
    committee_finance.pin_to_one_view(db)
    marks = ("money", "identity", "filing_register") if house else ("money", "identity")
    token = finance_versions.check(db, version, *marks)
    release = committee_finance.current_release(db)
    key = "independent_payee_name" if category == "independent" else "payee_name"
    printed = identities._PRINTED[key]
    if not release:
        return token, None, key, printed
    try:
        reader._refuse_if_rows_are_gone(db, release, printed.dataset)
    except reader.ReleaseNoLongerHeld:
        return token, None, key, printed
    return token, release.file_for(printed.dataset), key, printed


def _confirmed_rows(db, key, printed, snapshot, year, conditions=(), *, detail=()):
    """Match the exact row fingerprint. An approved spelling alone proves nothing."""
    model = printed.model
    decision, record = m.IdentityConfirmation, m.IdentityConfirmedRecord
    stmt = (
        select(
            model.row_number,
            model.vendor_name,
            model.amount,
            decision.id.label("decision_id"),
            decision.entity_id,
            decision.basis,
            decision.evidence_locator,
            decision.evidence_url,
            *detail,
        )
        .select_from(decision)
        .join(record, (record.confirmation_id == decision.id) & record.active)
        .join(
            model,
            (model.vendor_name == decision.record_key)
            & (record.fingerprint == printed.fingerprint(key)),
        )
        .where(
            decision.record_kind == key,
            decision.active,
            model.snapshot_id == snapshot,
            kinds.vendor_expense(model),
            *conditions,
        )
    )
    if year is not None:
        stmt = stmt.where(model.year == year)
    return stmt.subquery()


def _net(model):
    return case(
        (func.count(model.amount) == func.count(), func.sum(model.amount)), else_=None
    )


def vendor_filters(model, filer, *, year, service, payer, house):
    conditions = [kinds.vendor_expense(model)]
    if service is not None:
        conditions.append(kinds.service_group(model) == service)
    if payer is not None:
        conditions.append(filer == payer)
    if house:
        from datetime import date

        registered = m.CampaignFinanceFiler
        current = m.CampaignFinanceFilingCurrentSnapshot
        in_office = select(registered.registration_number).where(
            registered.snapshot_id
            == select(current.snapshot_id).where(current.id).scalar_subquery(),
            registered.kind == m.CampaignFinanceFilerKind.candidate_committee,
            registered.office == "House",
        )
        if year is not None:
            in_office = in_office.where(
                or_(
                    registered.registration_date.is_(None),
                    registered.registration_date <= date(year, 12, 31),
                ),
                or_(
                    registered.termination_date.is_(None),
                    registered.termination_date >= date(year, 1, 1),
                ),
            )
            conditions.append(filer.in_(in_office))
        else:
            # Correlate by registration first, then check eligibility in the row's year.
            in_office = in_office.where(
                registered.registration_number == filer,
                model.year.is_not(None),
                or_(
                    registered.registration_date.is_(None),
                    func.extract("year", registered.registration_date) <= model.year,
                ),
                or_(
                    registered.termination_date.is_(None),
                    func.extract("year", registered.termination_date) >= model.year,
                ),
            )
            conditions.append(in_office.exists())
    return conditions


def ranking(
    db,
    *,
    category: Category,
    year,
    q,
    sort: Sort,
    amount: AmountFilter,
    confirmed,
    version,
    limit,
    offset,
    all_years=False,
    payment_type=None,
    min_amount=None,
    max_amount=None,
    service=None,
    payer=None,
    house=False,
):
    token, source, key, printed = source_scope(db, category, version, house=house)
    base = {
        "version": token,
        "state": "unavailable",
        "rows": [],
        "years": [],
        "year": year,
        "has_more": False,
    }
    if not source:
        return base
    model = printed.model
    snapshot = source.snapshot_id
    measured, active = db.execute(
        select(
            m.CampaignFinanceSnapshot.rows_by_year,
            exists().where(
                m.IdentityConfirmation.active, m.IdentityConfirmation.record_kind == key
            ),
        ).where(m.CampaignFinanceSnapshot.id == snapshot)
    ).one()
    if measured is None:
        # Older files without this measurement still use their exact rows.
        years = list(
            db.scalars(
                select(model.year)
                .distinct()
                .where(model.snapshot_id == snapshot, model.year.is_not(None))
                .order_by(model.year.desc())
            )
        )
    else:
        years = sorted((int(y) for y, count in measured.items() if count), reverse=True)
    if not all_years:
        year = year if year is not None else next(iter(years), None)
        if year is None or year not in years:
            return {**base, "years": years}
    filer = (
        model.spender_reg_num if category == "independent" else model.committee_reg_num
    )
    filters = vendor_filters(
        model, filer, year=year, service=service, payer=payer, house=house
    )
    clause = [model.snapshot_id == snapshot, *filters]
    if not all_years:
        clause.append(model.year == year)
    if payment_type:
        clause.append(model.type == payment_type)
    # Source row numbers belong to the one current physical file. A replacement
    # snapshot is never stacked on its predecessor.
    name = case(
        (model.vendor_name.op("~")("[[:alnum:]]"), model.vendor_name), else_=None
    )
    scoped = (
        select(
            name.label("name"),
            func.count().label("records"),
            _net(model).label("net"),
            func.count(distinct(filer)).label("payers"),
        )
        .where(*clause)
        .group_by(name)
        .cte("payees")
    )
    denominator = (
        select(
            func.sum(scoped.c.net).label("scope_net"),
            func.count().filter(scoped.c.net.is_(None)).label("unknown"),
        )
        .select_from(scoped)
        .subquery()
    )
    checked = literal(0)
    stmt = select(scoped)
    if active:
        matched = _confirmed_rows(db, key, printed, snapshot, year, clause)
        counts = (
            select(matched.c.vendor_name, func.count().label("n"))
            .group_by(matched.c.vendor_name)
            .subquery()
        )
        stmt = stmt.outerjoin(counts, counts.c.vendor_name == scoped.c.name)
        checked = func.coalesce(counts.c.n, 0)
    stmt = stmt.add_columns(checked.label("checked"))
    if confirmed:
        stmt = stmt.where(checked > 0)
    if q.strip():
        matches = name_words_contain(scoped.c.name, q.strip())
        if active:
            claims = (
                select(matched.c.vendor_name)
                .join(m.IdentityEntity, m.IdentityEntity.id == matched.c.entity_id)
                .where(name_words_contain(m.IdentityEntity.name, q.strip()))
            )
            matches = or_(matches, scoped.c.name.in_(claims))
        stmt = stmt.where(matches)
    if min_amount is not None:
        stmt = stmt.where(scoped.c.net >= min_amount)
    if max_amount is not None:
        stmt = stmt.where(scoped.c.net <= max_amount)
    if amount != "any":
        threshold = 10000 if amount == "ge10k" else 1000
        stmt = stmt.where(
            scoped.c.net < threshold if amount == "lt1k" else scoped.c.net >= threshold
        )
    ordering = {
        "name": [],
        "amount_smallest": [scoped.c.net.asc().nulls_last()],
        "records": [scoped.c.records.desc()],
        "amount": [scoped.c.net.desc().nulls_last()],
        "payers": [scoped.c.payers.desc(), scoped.c.net.desc().nulls_last()],
    }[sort]
    # Materialize the grouped scope once. The full denominator survives a page
    # with no matches and is independent of every display-only filter.
    sort_keys = [*ordering, scoped.c.name.asc().nulls_last()]
    page = (
        stmt.add_columns(func.row_number().over(order_by=sort_keys).label("position"))
        .order_by(*sort_keys)
        .offset(offset)
        .limit(limit + 1)
        .subquery()
    )
    result = db.execute(
        select(denominator, page)
        .select_from(denominator.outerjoin(page, true()))
        .order_by(page.c.position)
    ).all()
    overall, unknown = result[0].scope_net, result[0].unknown
    values = [r for r in result if r.position is not None]

    def entry(row):
        share = (
            None
            if unknown or not overall or row.net is None
            else str((100 * row.net / overall).quantize(Decimal("0.1")))
        )
        return {
            "name": row.name,
            "records": row.records,
            "amount": str(row.net) if row.net is not None else None,
            "payers": row.payers,
            "checked": row.checked,
            "share": share,
        }

    return {
        **base,
        "state": "reported",
        "years": years,
        "year": year,
        "scope_amount": str(overall) if overall is not None and not unknown else None,
        "source": source.source_url,
        "rows": [entry(v) for v in values[:limit]],
        "has_more": len(values) > limit,
    }


def compare(db, *, name, year, version, payment_entity=None, payment_offset=0):
    token, source, key, printed = source_scope(db, "expenditures", version)
    base = {
        "version": token,
        "name": name,
        "year": year,
        "state": "unavailable",
        "matches": [],
        "alternatives": [],
        "verified": [],
        "by_year": [],
    }
    if not source:
        return base
    model = printed.model
    clause = [model.snapshot_id == source.snapshot_id, kinds.vendor_expense(model)]
    # A year with no match is different from a filed zero or a missing amount.
    # Group the exact indexed spelling once. Keep undated rows in all-year totals.
    years = db.execute(
        select(model.year, func.count().label("records"), _net(model).label("amount"))
        .where(*clause, model.vendor_name == name)
        .group_by(model.year)
        .order_by(model.year.desc().nulls_last())
    ).all()
    selected = [group for group in years if year is None or group.year == year]
    count = sum(group.records for group in selected)
    net = (
        sum(group.amount for group in selected)
        if selected and all(group.amount is not None for group in selected)
        else None
    )
    if year is not None:
        clause.append(model.year == year)
    matches = list(
        db.execute(
            select(model.vendor_name, func.count(), _net(model))
            .group_by(model.vendor_name)
            .where(*clause, model.vendor_name.icontains(name, autoescape=True))
            .order_by(model.vendor_name)
            .limit(31)
        )
    )
    result = {
        **base,
        "state": "reported",
        "records": count,
        "snapshot": str(source.snapshot_id),
        "amount": str(net) if net is not None else None,
        "by_year": [
            {
                "year": g.year,
                "records": g.records,
                "amount": str(g.amount) if g.amount is not None else None,
            }
            for g in years
        ],
        "source": source.source_url,
        "alternatives": [
            {
                "name": spelling,
                "records": count,
                "amount": str(net) if net is not None else None,
            }
            for spelling, count, net in matches
            if spelling != name
        ][:30],
    }
    if not count:
        return result
    confirmation = m.IdentityConfirmation
    # A match can cite an older Board copy than the payment is displayed in.
    evidence_url = (
        select(m.CampaignFinanceSnapshot.source_url)
        .where(m.CampaignFinanceSnapshot.id == confirmation.evidence_snapshot_id)
        .correlate(confirmation)
        .scalar_subquery()
        .label("board_evidence_url")
    )
    matched = _confirmed_rows(
        db,
        key,
        printed,
        source.snapshot_id,
        year,
        detail=(
            model.committee_name,
            model.committee_reg_num,
            model.transaction_date,
            confirmation.evidence_snapshot_id,
            confirmation.evidence_quote,
            evidence_url,
        ),
    )
    # _today follows explicit merges. Find confirmed payments by standing identity,
    # then group by the actual decision that explains each component of its total.
    entity_ids = db.scalars(
        select(matched.c.entity_id).where(matched.c.vendor_name == name).distinct()
    ).all()
    if not entity_ids:
        return result
    wanted = {identities._today(db, i).id for i in entity_ids}
    ids = db.scalars(
        select(m.IdentityConfirmation.entity_id)
        .distinct()
        .where(m.IdentityConfirmation.active, m.IdentityConfirmation.record_kind == key)
    ).all()
    standing = {i: identities._today(db, i) for i in ids}
    for target in sorted(wanted):
        offset = payment_offset if payment_entity == target else 0
        members = [i for i, v in standing.items() if v.id == target]
        rows = db.execute(
            select(matched)
            .where(matched.c.entity_id.in_(members))
            .order_by(matched.c.vendor_name, matched.c.row_number)
        ).mappings()
        evidence = {}
        net = Decimal(0)
        incomplete = False
        total = 0
        payments = []
        for row in rows:
            total += 1
            if offset < total <= offset + 25:
                payments.append(
                    {
                        "row_number": row["row_number"],
                        "name": row["vendor_name"],
                        "payer": row["committee_name"],
                        "registration": row["committee_reg_num"],
                        "date": row["transaction_date"],
                        "amount": str(row["amount"])
                        if row["amount"] is not None
                        else None,
                    }
                )
            if row["amount"] is None:
                incomplete = True
            else:
                net += row["amount"]
            ident = row["decision_id"]
            if ident not in evidence:
                evidence[ident] = {
                    "name": row["vendor_name"],
                    "basis": row["basis"],
                    "locator": row["evidence_locator"],
                    "source": row["evidence_url"] or row["board_evidence_url"],
                    "source_version": str(row["evidence_snapshot_id"])
                    if row["evidence_snapshot_id"]
                    else None,
                    "quote": row["evidence_quote"],
                    "row_numbers": [],
                }
            evidence[ident]["row_numbers"].append(row["row_number"])
        result["verified"].append(
            {
                "id": str(target),
                "finding_id": f"vendor-combined:{target}:{year or 'all'}",
                "name": standing[members[0]].name,
                "records": total,
                "amount": None if incomplete else str(net),
                "evidence": list(evidence.values()),
                "payments": payments,
                "payment_offset": offset,
                "has_more": offset + 25 < total,
            }
        )
    return result


def unclear(
    db, category, year, payment_type, offset, *, service=None, payer=None, house=False
):
    _, source, _, printed = source_scope(db, category, None, house=house)
    if not source:
        return {"rows": [], "source": None, "has_more": False}
    m = printed.model
    filer = m.spender if category == "independent" else m.committee_name
    registration = (
        m.spender_reg_num if category == "independent" else m.committee_reg_num
    )
    stmt = select(m.row_number, m.vendor_name, filer, m.amount, m.type).where(
        m.snapshot_id == source.snapshot_id,
        *vendor_filters(
            m, registration, year=year, service=service, payer=payer, house=house
        ),
        or_(m.vendor_name.is_(None), ~m.vendor_name.op("~")("[[:alnum:]]")),
    )
    if year is not None:
        stmt = stmt.where(m.year == year)
    if payment_type:
        stmt = stmt.where(m.type == payment_type)
    results = db.execute(stmt.order_by(m.row_number).offset(offset).limit(26)).all()
    return {
        "source": source.source_url,
        "rows": [
            {
                "number": i,
                "name": name,
                "payer": payer,
                "amount": str(a) if a is not None else None,
                "type": t,
            }
            for i, name, payer, a, t in results[:25]
        ],
        "has_more": len(results) > 25,
    }
