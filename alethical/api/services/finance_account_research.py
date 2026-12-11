"""Campaign finance research by filed account, giver and transaction kind."""

import copy
import threading
import time
from datetime import date
from sqlalchemy import case, func, select, or_, and_, literal
from alethical.api.services import committee_finance, finance_payment_kinds as kinds
from alethical.api.services.campaign_finance_register import name_words_contain
from alethical.db import models as m
from alethical.pipeline.campaign_finance_filings import live_filings_snapshot
from alethical.pipeline.campaign_finance_reader import ReleaseNoLongerHeld

G, E, Independent = (
    m.CampaignFinanceContributionRow,
    m.CampaignFinanceExpenditureRow,
    m.CampaignFinanceIndependentExpenditureRow,
)
F, R = m.CampaignFinanceFiler, m.CampaignFinanceFilingReport
CATEGORIES = {
    "candidate-committees": "candidate_committee",
    "pacs": "political_committee_or_fund",
    "party-units": "party_unit",
}
SUBTYPES = {
    "PC": "General purpose political committee",
    "PF": "General purpose political fund",
    "IEC": "Independent expenditure political committee",
    "IEF": "Independent expenditure political fund",
    "BC": "Ballot question political committee",
    "BF": "Ballot question political fund",
}
GROUPS = {
    "individuals": ("Individual",),
    "lobbyists": ("Lobbyist",),
    "pacs": (
        "Political Committee",
        "Political Fund",
        "Political Committee or Fund",
        "Political Committee/Fund",
    ),
    "candidate": ("Candidate Committee", "Principal Campaign Committee"),
    "party": ("Political Party Unit", "Party Unit"),
}


def _group():
    return case(*[(G.contrib_type.in_(v), k) for k, v in GROUPS.items()], else_="other")


def _measure(n, known, total):
    return {
        "records": n,
        "missing": n - known,
        "amount": str(total) if total is not None else None,
    }


def _summary(db, amount, where):
    return _measure(
        *db.execute(
            select(func.count(), func.count(amount), func.sum(amount)).where(*where)
        ).one()
    )


def _overview_metrics(db, gw, ew, iw):
    def totals(label, amount):
        return select(label, func.count(), func.count(amount), func.sum(amount))

    # ROLLUP returns the purchase subtotal and the total over all expenses from
    # the same scan. The total survives even in a year with no expenses.
    expense = (
        select(E.amount, kinds.vendor_expense(E).label("purchase"))
        .where(*ew)
        .subquery()
    )
    purchase = expense.c.purchase
    label = case(
        (func.grouping(purchase) == 1, "all-expenses"),
        (purchase, "purchases"),
        else_="other",
    )
    query = (
        totals(literal("contributions"), G.amount)
        .where(*gw)
        .union_all(
            totals(literal("independent"), Independent.amount).where(*iw),
            totals(label, expense.c.amount).group_by(func.rollup(purchase)),
        )
    )
    metrics = {"purchases": _measure(0, 0, None)}
    for key, n, known, total in db.execute(query):
        if key != "other":
            metrics[key] = _measure(n, known, total)
    return metrics


def _filters(q, name, *other):
    if not q:
        return []
    return [
        or_(
            name_words_contain(name, q),
            *(c.icontains(q, autoescape=True) for c in other),
        )
    ]


def expense_category(category):
    where = []
    if category == "purchases":
        where.append(kinds.vendor_expense(E))
    if category == "contributions-and-refunds":
        where.append(
            kinds.payment_kind(E).in_(
                [
                    "refund",
                    "committee_transfer",
                    "contribution",
                    "in_kind_transfer",
                    "transfer",
                ]
            )
        )
    return where


def _release(db):
    try:
        return committee_finance.current_release(db)
    except ReleaseNoLongerHeld:
        return None


def _eligible_accounts(filings, year):
    catalogue = (
        select(R.registration_number.label("reg"), func.count().label("filings"))
        .where(
            R.snapshot_id == filings.id,
            R.filing_year == year,
            R.effective_amendment_index.is_not(None),
        )
        .group_by(R.registration_number)
        .subquery()
    )
    where = [F.snapshot_id == filings.id]
    stmt = select(
        F.registration_number,
        F.name,
        F.kind,
        F.registration_date,
        F.termination_date,
        F.retained_from_snapshot_id,
        func.coalesce(catalogue.c.filings, 0).label("filings"),
    ).outerjoin(catalogue, catalogue.c.reg == F.registration_number)
    # Account presence in a year comes from a dated registration or report. An undated closed record is not assumed open.
    where.extend(
        [
            or_(
                F.registration_date <= date(year, 12, 31),
                catalogue.c.reg.is_not(None),
                and_(
                    F.registration_date.is_(None),
                    F.retained_from_snapshot_id.is_(None),
                    year == date.today().year,
                ),
            ),
            or_(
                F.termination_date.is_(None),
                F.termination_date >= date(year, 1, 1),
                catalogue.c.reg.is_not(None),
            ),
        ]
    )
    return stmt.where(*where)


def _account_counts(db, filings, year):
    if not filings:
        return dict.fromkeys(CATEGORIES)
    accounts = _eligible_accounts(filings, year).subquery()
    counts = dict(
        db.execute(
            select(accounts.c.kind, func.count()).group_by(accounts.c.kind)
        ).all()
    )
    return {
        key: counts.get(m.CampaignFinanceFilerKind(kind), 0)
        for key, kind in CATEGORIES.items()
    }


def account_version(filings, release, q, subtype):
    if filings is None:
        return None
    if q or subtype:
        return f"{filings.id}:{release.id if release else 'none'}"
    return str(filings.id)


def account_query(filings, release, year, kind, subtype, q):
    stmt = _eligible_accounts(filings, year)
    where = [F.kind == m.CampaignFinanceFilerKind(CATEGORIES[kind])] if kind else []
    sub = literal(None).label("subtype")
    if release and (kind == "pacs" or subtype or q):
        # The newest dated source row carrying the filer's subtype; undocumented codes stay unspecified.
        subquery = (
            select(E.entity_sub_type)
            .where(
                E.snapshot_id == release.expenditures.snapshot_id,
                E.committee_reg_num == F.registration_number,
                E.year <= year,
                E.entity_sub_type.in_(SUBTYPES),
            )
            .order_by(
                E.year.desc(),
                E.transaction_date.desc().nulls_last(),
                E.row_number.desc(),
            )
            .limit(1)
            .correlate(F)
            .scalar_subquery()
        )
        sub = subquery.label("subtype")
        if subtype:
            where.append(subquery == subtype)
    if q:
        matching = [
            code for code, label in SUBTYPES.items() if q.casefold() in label.casefold()
        ]
        where.append(
            or_(
                F.name.icontains(q, autoescape=True),
                F.registration_number.icontains(q.lstrip("#"), autoescape=True),
                sub.in_(matching),
            )
        )
    return stmt.add_columns(sub).where(*where)


def _accounts(db, filings, release, year, kind, subtype, q, limit, offset):
    if not filings:
        return {"rows": [], "total": None, "more": False}
    if kind and kind not in CATEGORIES:
        return {"rows": [], "total": 0, "more": False}
    query = account_query(filings, release, year, kind, subtype, q)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = []
    for r in db.execute(
        query.order_by(F.name, F.registration_number).limit(limit).offset(offset)
    ):
        rows.append(
            {
                "registration": r.registration_number,
                "name": r.name,
                "kind": r.kind.value,
                "subtype": SUBTYPES.get(r.subtype),
                "filings": r.filings,
                "status": "Terminated"
                if r.termination_date and r.termination_date <= date(year, 12, 31)
                else "No longer listed"
                if r.retained_from_snapshot_id
                else "Registered",
            }
        )
    return {"rows": rows, "total": total, "more": offset + len(rows) < total}


# Overview totals for 1 published release, register and year. A new publish
# moves the ids and starts a fresh entry. The API runs 1 process, so every reader
# after the first, and the first after a warm start, skips the 170,000-row count.
# The date is in the key because account presence in the current year depends on
# today's date. Operators also change a live register in place, by restoring a
# dropped committee-year (restore_lost_filer_years) or filling in report filing dates
# (scripts/backfill_campaign_finance_filed_dates.py), so a saved answer also expires
# after 30 minutes and those changes show within half an hour.
OVERVIEW_SAVED_SECONDS = 30 * 60
_overview_saved: dict[tuple, tuple] = {}
_overview_lock = threading.Lock()


def clear_saved_overviews() -> None:
    with _overview_lock:
        _overview_saved.clear()


def _overview_totals(db, release, filings, year, gw, ew, iw):
    key = (release.id, filings.id if filings else None, year, date.today())
    with _overview_lock:
        held = _overview_saved.get(key)
    if held is not None and time.monotonic() - held[0] < OVERVIEW_SAVED_SECONDS:
        _, counts, metrics, dated = held
        return dict(counts), copy.deepcopy(metrics), dated
    counts = _account_counts(db, filings, year)
    metrics = _overview_metrics(db, gw, ew, iw)
    dated = (
        tuple(
            db.execute(
                select(E.transaction_date, E.amount)
                .where(*ew, kinds.sourced_in_kind_transfer(E))
                .distinct()
            ).all()
        )
        if year == 2026
        else ()
    )
    with _overview_lock:
        # Entries for an earlier release or register are never read again.
        for old in [k for k in _overview_saved if k[:2] != key[:2] or k[3] != key[3]]:
            del _overview_saved[old]
        if len(_overview_saved) < 64:
            _overview_saved[key] = (
                time.monotonic(),
                dict(counts),
                copy.deepcopy(metrics),
                dated,
            )
    return counts, metrics, dated


def warm_overview() -> None:
    """Count this year's overview when the server starts, then again before each
    saved answer expires, so a reader opening the Overview finds it counted."""
    from alethical.db.session import get_session_factory

    def count(fresh):
        try:
            with get_session_factory()() as db:
                committee_finance.pin_to_one_view(db)
                if fresh:
                    clear_saved_overviews()
                read(db, tab="overview", year=None)
                db.rollback()
        except Exception:  # noqa: BLE001 - the next reader counts it instead
            pass

    def run():
        count(fresh=False)
        while True:
            time.sleep(OVERVIEW_SAVED_SECONDS - 5 * 60)
            count(fresh=True)

    threading.Thread(target=run, daemon=True).start()


def read(
    db, *, tab, year, q="", category="", subtype="", sort="newest", offset=0, limit=25
):
    year = year or date.today().year
    release = _release(db)
    filings = live_filings_snapshot(db)
    output = {
        "source_version": str(release.id) if release else None,
        "year": year,
        "rows": [],
        "total": None,
        "more": False,
    }
    if tab in (*CATEGORIES, "all-accounts"):
        return {
            **output,
            "source_version": str(filings.id) if filings else None,
            "report_version": account_version(filings, release, q, subtype),
            **_accounts(
                db,
                filings,
                release,
                year,
                tab if tab in CATEGORIES else category,
                subtype,
                q,
                limit,
                offset,
            ),
        }
    if not release:
        return output
    gw = [
        G.snapshot_id == release.contributions.snapshot_id,
        G.year == year,
        G.receipt_type == "Contribution",
    ]
    ew = [E.snapshot_id == release.expenditures.snapshot_id, E.year == year]
    iw = [
        Independent.snapshot_id == release.independent_expenditures.snapshot_id,
        Independent.transaction_date >= date(year, 1, 1),
        Independent.transaction_date <= date(year, 12, 31),
    ]
    if tab == "contributions" and category == "between":
        from alethical.api.services.finance_transfer_accounts import read as transfers

        return {**output, **transfers(db, release, year, q, offset, limit)}
    if tab == "overview":
        counts, metrics, dated = _overview_totals(
            db, release, filings, year, gw, ew, iw
        )
        # The recipient may mirror a receipt in an expense schedule. Corroborate
        # only those distinct dated amounts, each against an effective party filing.
        # Party filings change apart from a release, so this check is never saved.
        amounts = []
        if year == 2026:
            from alethical.api.services.finance_vendor_research import (
                _corroborated_party_purchases,
            )

            if dated:
                held = _corroborated_party_purchases(db)
                amounts = [amount for day, amount in dated if (day, amount) in held]
        confirmed = {
            "records": len(amounts),
            "amount": str(sum(amounts)) if amounts else None,
            "missing": 0,
        }
        return {
            **output,
            "accounts": counts,
            "metrics": {**metrics, "between": confirmed},
            "sources": [
                {"name": name, "url": slot.source_url}
                for name, slot in (
                    ("Contribution file", release.contributions),
                    ("Expenditure file", release.expenditures),
                    ("Independent expenditure file", release.independent_expenditures),
                )
                if slot.source_url
            ],
        }
    if tab == "contributions" and not category:
        grouping = _group()
        qs = _filters(q, G.contributor, G.recipient)
        result = db.execute(
            select(grouping, func.count(), func.sum(G.amount), func.count(G.amount))
            .where(*gw, *qs)
            .group_by(grouping)
        )
        return {
            **output,
            "groups": [
                {
                    "key": key,
                    "records": n,
                    "missing": n - known,
                    "amount": str(amt) if amt is not None else None,
                }
                for key, n, amt, known in result
            ],
        }
    if tab == "contributions":
        model = G
        when = G.receipt_date
        where = gw + (_filters(q, G.contributor, G.recipient))
        src = release.contributions.source_url
        if category != "all":
            where.append(_group() == category)
    elif category == "independent":
        model = Independent
        when = Independent.transaction_date
        where = iw + _filters(
            q, Independent.vendor_name, Independent.spender, Independent.purpose
        )
        src = release.independent_expenditures.source_url
    else:
        model = E
        when = E.transaction_date
        where = ew + _filters(q, E.vendor_name, E.committee_name, E.purpose)
        src = release.expenditures.source_url
        where.extend(expense_category(category))
    stats = _summary(db, model.amount, where)
    result = db.scalars(
        select(model)
        .where(*where)
        .order_by(
            (model.amount if sort == "amount" else when).desc().nulls_last(),
            when.desc().nulls_last(),
            model.row_number,
        )
        .limit(limit)
        .offset(offset)
    ).all()
    rows = []
    names = {r.vendor_name for r in result if model is not G and r.vendor_name}
    named = {}
    if names and filings:
        for ip, name in db.execute(
            select(F.registration_number, F.name).where(
                F.snapshot_id == filings.id, F.name.in_(names)
            )
        ):
            named[name] = ip if name not in named else None
    for r in result:
        row = {
            "key": r.row_number,
            "amount": str(r.amount) if r.amount is not None else None,
            "date": r.receipt_date if model is G else r.transaction_date,
            "source": src,
        }
        if model is G:
            row.update(
                payer=r.contributor,
                payer_id=r.contrib_reg_num
                if r.contrib_type not in ("Individual", "Lobbyist")
                else None,
                payee=r.recipient,
                payee_id=r.recipient_reg_num,
                purpose=r.receipt_type,
                kind=r.contrib_type,
            )
        elif model is Independent:
            row.update(
                payer=r.spender,
                payer_id=r.spender_reg_num,
                payee=r.vendor_name,
                payee_id=named.get(r.vendor_name),
                purpose=r.purpose,
                kind=r.type,
                beneficiary=r.affected_committee_name,
                beneficiary_id=r.affected_committee_reg_num,
            )
        else:
            row.update(
                payer=r.committee_name,
                payer_id=r.committee_reg_num,
                payee=r.vendor_name,
                payee_id=r.affected_committee_reg_num
                if r.vendor_name == r.affected_committee_name
                else named.get(r.vendor_name),
                purpose=r.purpose,
                kind=r.type,
                in_kind=r.in_kind,
                unpaid=str(r.unpaid_amount) if r.unpaid_amount is not None else None,
            )
        rows.append(row)
    return {
        **output,
        "rows": rows,
        "total": stats["records"],
        "more": offset + len(rows) < stats["records"],
        "measure": stats,
    }
