"""The published Board rows behind the two state parties and House campaign spending."""

from __future__ import annotations

from datetime import date

from fastapi import HTTPException
from sqlalchemy import and_, case, func, literal, or_, select
from sqlalchemy.orm import Session

from alethical.api.services.finance_investigations import BOARD
from alethical.api.services.finance_role_records import finding
from alethical.api.services.investigation_documents import original_board_citation
from alethical.db import models as m
from alethical.pipeline import campaign_finance_filings as filings
from alethical.pipeline import campaign_finance_reader as reader
from alethical.pipeline.campaign_finance_filing_calendars import (
    printed_period_start_for_end,
)

PARTIES = {"dfl": ("20003", "DFL"), "republican": ("20008", "Republican")}
INCOMPLETE_DONORS = (
    "No verified ranking: a contribution is missing its amount, date or donor"
)
FIRST = date(2026, 1, 1)
LAST = date(2026, 12, 31)
Contribution = m.CampaignFinanceContributionRow
Expense = m.CampaignFinanceExpenditureRow
Dataset = m.CampaignFinanceDataset

# The Board's Purpose column often starts with a filed category followed by a
# colon and free text. Only map known labels or exact descriptions.
# A payee's identity or usual business never assigns a category to a payment.
PURPOSES = {
    "Advertising": (
        "advertising",
        "advertising - general",
        "advertising - print",
        "advertising - radio",
        "advertising - billboard",
        "advertising - television",
        "advertisement",
        "advertisements",
        "ads",
        "digital advertising",
        "digital ads",
        "cable tv ad buy",
        "online advertising",
        "radio advertising",
        "radio ads",
        "newspaper advertising",
        "facebook ads",
        "social media advertising",
        "tv advertising",
        "yard signs",
        "lawn signs",
    ),
    "Printing and mail": (
        "printing and photocopying",
        "postage/ delivery",
        "mailing / voter list rent/purchase",
        "printing",
        "postage",
        "mailing",
        "direct mail",
        "lit pieces",
        "literature",
        "campaign literature",
        "mailers",
        "printing and postage",
        "mailers - printing and postage",
    ),
    "Consultants": (
        "consulting",
        "consulting services",
        "campaign consulting",
        "field consultant",
        "campaign consultant",
        "political consulting",
    ),
    "Events and fundraising": (
        "fundraising",
        "fundraiser",
        "fundraiser venue",
        "event food",
        "event space",
        "fundraising event",
        "parade and event fees",
        "event rental",
        "event catering",
    ),
    "Staff": (
        "employee expense",
        "staff wages",
        "wages",
        "payroll",
        "salary",
        "salaries",
        "staff salary",
        "staff salaries",
    ),
    "Office and travel": (
        "office supplies",
        "automobile expense",
        "airfare / public transportation",
        "lodging",
        "telephone",
        "internet access and web hosting",
        "office rent",
        "office expenses",
        "travel",
        "mileage",
        "mileage reimbursement",
        "gas for doors",
        "office equipment",
    ),
}
CATEGORIES = frozenset([*PURPOSES, "Uncategorized"])


def _error():
    raise HTTPException(422, "Choose a result in this ranking")


def _filing_scope(db, release, party):
    """One cutoff per filer. A scheduled but unfiled report cannot extend coverage."""
    dataset = Dataset.contributions if party else Dataset.expenditures
    paired = release.paired_filings(dataset)
    filer = m.CampaignFinanceFiler
    report = m.CampaignFinanceFilingReport
    copied = release.copied_at(dataset)
    if copied is None:
        return {}, []
    memo = filings.pinned_memo(db)
    if memo is not None and "snapshot" in memo:
        live = memo["snapshot"]
        current = live.id if live else None
        current_is_paired = current == paired
    else:
        pointer = m.CampaignFinanceFilingCurrentSnapshot
        current = (
            select(pointer.snapshot_id).where(pointer.id.is_(True)).scalar_subquery()
        )
        current_is_paired = False
    snapshot = current
    if paired and not current_is_paired:
        # An older paired snapshot is usable until its filer rows are pruned.
        held = (
            select(filer.snapshot_id)
            .where(filer.snapshot_id == paired)
            .limit(1)
            .correlate(None)
            .scalar_subquery()
        )
        snapshot = func.coalesce(held, current)
    # The Board puts a nominal Dec 31 cutoff on a closing year-end report
    # filed months earlier. A closed registration can cover only its lifetime.
    cutoff = func.least(report.cut_off_date, filer.termination_date)
    conditions = [
        cutoff <= copied.date(),
        report.effective_amendment_index.is_not(None),
        report.filing_year == FIRST.year,
        report.cut_off_date.between(FIRST, LAST),
    ]
    if not paired or not current_is_paired:
        # Independently refreshed files: only accept a report demonstrably held when
        # the row file was copied. Otherwise its later cutoff could overstate coverage.
        conditions.append(
            or_(
                filer.snapshot_id == paired,
                report.filed_date < copied.date(),
                filer.captured_at <= copied,
                and_(
                    filer.captured_at.is_(None),
                    m.CampaignFinanceFilingSnapshot.fetch_completed_at <= copied,
                ),
            )
        )
    candidates = [filer.snapshot_id == snapshot]
    if party:
        candidates += [
            filer.kind == m.CampaignFinanceFilerKind.party_unit,
            filer.registration_number.in_([p[0] for p in PARTIES.values()]),
        ]
    else:
        candidates += [
            filer.kind == m.CampaignFinanceFilerKind.candidate_committee,
            filer.office == "House",
            or_(filer.termination_date.is_(None), filer.termination_date >= FIRST),
            or_(filer.registration_date.is_(None), filer.registration_date <= LAST),
        ]
    statement = (
        select(
            filer.registration_number,
            filer.name,
            filer.termination_date,
            func.max(report.cut_off_date),
            func.bool_or(report.special_election),
        )
        .join(
            m.CampaignFinanceFilingSnapshot,
            m.CampaignFinanceFilingSnapshot.id == filer.snapshot_id,
        )
        .outerjoin(
            report,
            and_(
                report.snapshot_id == filer.snapshot_id,
                report.registration_number == filer.registration_number,
                *conditions,
            ),
        )
        .where(*candidates)
        .group_by(filer.registration_number, filer.name, filer.termination_date)
        .order_by(filer.name, filer.registration_number)
    )
    coverage, missing = {}, []
    for number, name, terminated, end, special in db.execute(statement):
        if end:
            coverage[number] = (
                None if special else printed_period_start_for_end(end),
                min(end, terminated or end),
            )
        else:
            missing.append(
                {"label": name, "reason": "No filing available for this period"}
            )
    return coverage, missing


def _period(coverage):
    dates = list(coverage.values())
    starts = {start for start, _ in dates}
    ends = {end for _, end in dates}
    start = next(iter(starts)) if len(starts) == 1 else None
    end = max(ends) if ends else None
    result = {
        "from_date": start.isoformat() if start else None,
        "to_date": end.isoformat() if end else None,
    }
    if len(ends) > 1:
        result["note"] = (
            f"Campaign filing cutoffs range from {min(ends):%b %d, %Y} to {max(ends):%b %d, %Y}"
        )
    return result


def _donor_key():
    # Registration numbers have namespaces (a lobbyist number is not a fund
    # number), and '0' is a missing identifier in the Board's file.
    reg, kind = Contribution.contrib_reg_num, Contribution.contrib_type
    known = kind.in_(
        ("Lobbyist", "Party Unit", "Political Committee/Fund", "Candidate Committee")
    )
    return case(
        (
            and_(known, reg.is_not(None), reg.not_in(("", "0"))),
            func.concat("reg:", kind, ":", reg),
        ),
        else_=func.concat(
            "name:", func.coalesce(kind, ""), ":", Contribution.contributor
        ),
    )


def _vendor_key():
    return case(
        (Expense.vendor_name.is_(None), literal("unnamed")),
        else_=func.concat("name:", Expense.vendor_name),
    )


def _category():
    purpose = func.lower(func.btrim(Expense.purpose))
    heading = func.btrim(func.split_part(purpose, ":", 1))
    # A generic category such as "Other services: Campaign consulting" may
    # have a specific, unambiguous description. Unknown combinations stay in
    # Uncategorized rather than guessing from fragments of a sentence.
    description = case(
        (
            heading.in_(
                ("other services", "miscellaneous", "other miscellaneous spending")
            ),
            func.btrim(func.substr(purpose, func.strpos(purpose, ":") + 1)),
        ),
        else_=heading,
    )
    return case(
        *[(description.in_(terms), label) for label, terms in PURPOSES.items()],
        else_="Uncategorized",
    )


def _ranked(db, conditions, key, label, value, offset, limit):
    total = func.sum(value)
    rows = db.execute(
        select(key, func.min(label), total, func.count(), func.count().over())
        .where(*conditions)
        .group_by(key)
        .order_by(total.desc(), func.min(label), key)
        .offset(offset)
        .limit(limit)
    ).all()
    return [
        {"key": k, "label": name, "amounts": {"total": str(amount)}, "count": n}
        for k, name, amount, n, _ in rows
    ], (
        rows[0][4]
        if rows
        else db.scalar(
            select(func.count()).select_from(
                select(key).where(*conditions).group_by(key).subquery()
            )
        )
    )


def _party_conditions(release, cutoffs):
    eligible = [
        and_(
            Contribution.recipient_reg_num == number,
            or_(
                Contribution.receipt_date.is_(None),
                Contribution.receipt_date.between(FIRST, end),
            ),
        )
        for number, end in cutoffs.items()
    ]
    return [
        Contribution.snapshot_id == release.contributions.snapshot_id,
        or_(*eligible),
        Contribution.year == FIRST.year,
        Contribution.receipt_type == "Contribution",
        Contribution.recipient_type == "PTU",
        Contribution.recipient_subtype == "SPU",
    ]


def _party_page(db, conditions, unknown, offset, limit):
    """Rank donors within each party and check the entire party before paging."""
    number, donor = Contribution.recipient_reg_num, _donor_key()
    amount, label = func.sum(Contribution.amount), func.min(Contribution.contributor)
    ranked = (
        select(
            number.label("party"),
            donor.label("donor"),
            label.label("name"),
            amount.label("amount"),
            func.count().label("receipts"),
            func.bool_or(func.bool_or(unknown))
            .over(partition_by=number)
            .label("missing"),
            func.count().over(partition_by=number).label("donors"),
            func.row_number()
            .over(partition_by=number, order_by=(amount.desc(), label, donor))
            .label("position"),
        )
        .where(*conditions)
        .group_by(number, donor)
        .subquery()
    )
    # Row one carries the count and completeness even beyond the last page.
    position = ranked.c.position
    rows = db.execute(
        select(ranked)
        .where(or_(position == 1, position.between(offset + 1, offset + limit)))
        .order_by(ranked.c.party, position)
    )
    pages = {}
    for row in rows:
        page = pages.setdefault(row.party, {"rows": [], "total": row.donors})
        if row.missing:
            page.update(
                total=0,
                note=INCOMPLETE_DONORS,
            )
        elif offset < row.position <= offset + limit:
            page["rows"].append(
                {
                    "key": row.donor,
                    "label": row.name,
                    "amounts": {"total": str(row.amount)},
                    "count": row.receipts,
                }
            )
    return pages


def _house_conditions(release, coverage):
    # Group cutoffs that are equal: a handful of IN lists rather than an OR per filer.
    by_end = {}
    for reg, (_, end) in coverage.items():
        by_end.setdefault(end, []).append(reg)
    eligible = [
        and_(
            Expense.committee_reg_num.in_(regs),
            or_(
                Expense.transaction_date.is_(None),
                Expense.transaction_date.between(FIRST, end),
            ),
        )
        for end, regs in by_end.items()
    ]
    return [
        Expense.snapshot_id == release.expenditures.snapshot_id,
        Expense.year == FIRST.year,
        Expense.entity_type == "PCC",
        Expense.type == "Campaign Expenditure",
        or_(Expense.in_kind.is_(None), func.lower(Expense.in_kind) != "yes"),
        or_(*eligible) if eligible else literal(False),
    ]


def _evidence(row, release, party, coverage):
    dataset = Dataset.contributions if party else Dataset.expenditures
    file = release.file_for(dataset)
    copied = release.copied_at(dataset)
    if party:
        payer, recipient = row.contributor, row.recipient
        reg, day, amount = row.recipient_reg_num, row.receipt_date, row.amount
        fields = {
            "payer": payer,
            "recipient_registration": reg,
            "contribution_type": row.contrib_type,
            "in_kind": row.in_kind,
        }
        kind, download = "contribution", "Contribution"
    else:
        payer, recipient = row.committee_name, row.vendor_name
        reg, day, amount = (
            row.committee_reg_num,
            row.transaction_date,
            row.amount - row.unpaid_amount,
        )
        fields = {
            "payer": payer,
            "payer_registration": reg,
            "purpose_as_filed": row.purpose,
            "reported_amount": str(row.amount),
            "unpaid_amount": str(row.unpaid_amount),
        }
        kind, download = "payment", "Expenditure"
    fields.update(
        {
            "payee_as_filed": recipient,
            "date": day.isoformat(),
            "payment_date": day.isoformat(),
            "amount": str(amount),
            "filing_year": row.year,
            **_period({reg: coverage[reg]}),
        }
    )
    key = f"{file.snapshot_id}:{row.row_number}"
    citations = [
        {
            "source": BOARD,
            "locator": f"{download} download, record {row.row_number}",
            "source_url": file.source_url,
            "source_version": str(file.snapshot_id),
            "retrieved_at": copied.isoformat() if copied else None,
        }
    ]
    if not party and (
        original := original_board_citation(row, source_dataset=dataset.value)
    ):
        citations.append(original.model_dump(mode="json"))
    record = finding(
        key,
        kind,
        f"{payer} → {recipient or 'Vendor name not reported'}",
        fields,
        citations,
    )
    if not party:
        source = citations[0]
        record["export_rows"]["payment"] = [
            {
                **fields,
                "scope_and_period": f"Minnesota House campaigns, {row.year} through {fields['to_date']}",
                "match_basis": "Paid campaign expenditure",
                "source": BOARD,
                "source_url": source["source_url"],
                "source_retrieved": source["retrieved_at"],
                "row_or_page_locator": source["locator"],
                "filing_version": source["source_version"],
            }
        ]
    return record


def _details(db, release, conditions, party, coverage, ids, offset, limit):
    model = Contribution if party else Expense
    day = Contribution.receipt_date if party else Expense.transaction_date
    file = release.contributions if party else release.expenditures
    if ids is not None:
        row_numbers = []
        for key in ids:
            prefix, _, suffix = key.partition(":")
            if (
                prefix == str(file.snapshot_id)
                and suffix.isascii()
                and suffix.isdigit()
                and len(suffix) <= 10
            ):
                n = int(suffix)
                if n < 2**31 and key == f"{file.snapshot_id}:{n}":
                    row_numbers.append(n)
        conditions.append(model.row_number.in_(row_numbers))
    items = db.execute(
        select(model, func.count().over())
        .where(*conditions)
        .order_by(day, model.row_number)
        .offset(offset)
        .limit(limit)
    ).all()
    count = (
        items[0][1]
        if items
        else db.scalar(select(func.count()).select_from(model).where(*conditions))
    )
    return [_evidence(row, release, party, coverage) for row, _ in items], count


def read_ranking(
    db: Session,
    release: reader.Release | None,
    kind: str,
    *,
    group=None,
    key=None,
    measure=None,
    offset=0,
    limit=50,
    ids: set[str] | None = None,
):
    party = kind == "party-donors"
    if kind not in {"party-donors", "house-spending"} or measure not in {None, "total"}:
        _error()
    base = {
        "groups": [],
        "records": [],
        "total": 0,
        "source_version": str(release.id) if release else None,
    }
    coverage, missing = _filing_scope(db, release, party) if release else ({}, [])
    if party:
        if (
            (group and group not in PARTIES)
            or (key and not group)
            or (measure and not key)
        ):
            _error()
        cutoffs = {
            number: coverage[number][1]
            for slug, (number, _) in PARTIES.items()
            if number in coverage and (not group or slug == group)
        }
        unknown = or_(
            Contribution.amount.is_(None),
            Contribution.receipt_date.is_(None),
            Contribution.contributor.is_(None),
            Contribution.contributor == "",
        )
        conditions = _party_conditions(release, cutoffs) if cutoffs else []
        pages = (
            _party_page(db, conditions, unknown, offset, limit)
            if cutoffs and not key
            else {}
        )
        for slug, (number, name) in PARTIES.items():
            if group and slug != group:
                continue
            period = _period({number: coverage[number]} if number in coverage else {})
            section = {"key": slug, "label": name, **period, "rows": [], "total": 0}
            if number not in coverage:
                section["note"] = "No verified ranking for this period"
            elif not key:
                section.update(pages.get(number, {}))
            else:
                if db.scalar(select(select(1).where(*conditions, unknown).exists())):
                    section["note"] = INCOMPLETE_DONORS
                    base["groups"].append(section)
                    continue
                conditions.append(_donor_key() == key)
                records, n = _details(
                    db, release, conditions, True, coverage, ids, offset, limit
                )
                label = db.scalar(
                    select(func.min(Contribution.contributor)).where(*conditions)
                )
                return {
                    **base,
                    **period,
                    "records": records,
                    "total": n,
                    "title": f"{label or 'Donor'} → {name}",
                }
            base["groups"].append(section)
        base["total"] = max((s["total"] for s in base["groups"]), default=0)
        base["note"] = (
            "Itemized contributions, including in-kind gifts. Donors without a registration are grouped by exact filed name and contributor type."
        )
        return base

    vendor_group = group is not None and group.startswith("vendors:")
    category = group.removeprefix("vendors:") if vendor_group else key
    if (
        (group not in (None, "categories") and not vendor_group)
        or (category is not None and category not in CATEGORIES)
        or (measure and not key)
        or (key and not group)
    ):
        _error()
    period = _period(coverage)
    base.update(period)
    if not release or not coverage:
        return {
            **base,
            "note": "No verified ranking for this period",
            "excluded": missing,
        }
    spend = Expense.amount - Expense.unpaid_amount
    conditions = _house_conditions(release, coverage)
    unknown = or_(
        Expense.amount.is_(None),
        Expense.unpaid_amount.is_(None),
        Expense.transaction_date.is_(None),
        Expense.in_kind.is_(None),
        func.lower(Expense.in_kind) != "no",
    )
    if not category:
        # The category list is bounded. Keep unknown rows as their own group
        # so even an incomplete, wholly unpaid expense still withholds the answer.
        bucket = case((unknown, None), else_=_category())
        amount = func.sum(spend)
        category_totals = db.execute(
            select(bucket, amount, func.count())
            .where(*conditions, or_(unknown, Expense.amount != Expense.unpaid_amount))
            .group_by(bucket)
            .order_by(amount.desc(), bucket)
        ).all()
        incomplete = any(label is None for label, _, _ in category_totals)
    else:
        incomplete = db.scalar(select(select(1).where(*conditions, unknown).exists()))
    if incomplete:
        return {
            **base,
            "note": "No verified ranking: a campaign expense is missing its date or the amount paid",
            "excluded": missing,
        }
    conditions.append(Expense.amount != Expense.unpaid_amount)
    if category:
        conditions.append(_category() == category)
    if vendor_group and key:
        conditions.append(_vendor_key() == key)
    if measure or (vendor_group and key):
        records, n = _details(
            db, release, conditions, False, coverage, ids, offset, limit
        )
        title = category + " · payments"
        if vendor_group:
            title = (
                db.scalar(select(func.min(Expense.vendor_name)).where(*conditions))
                or "Vendor name not reported"
            )
        return {**base, "records": records, "total": n, "title": title}
    if category:
        slug, label = "vendors:" + category, category + " vendors"
        rows, n = _ranked(
            db,
            conditions,
            _vendor_key(),
            func.coalesce(Expense.vendor_name, "Vendor name not reported"),
            spend,
            offset,
            limit,
        )
    else:
        slug, label = "categories", "Expense categories"
        base["excluded"] = missing
        n = len(category_totals)
        rows = [
            {
                "key": name,
                "label": name,
                "amounts": {"total": str(total)},
                "count": count,
            }
            for name, total, count in category_totals[offset : offset + limit]
        ]
        for row in rows:
            if row["key"] == "Uncategorized":
                row["note"] = "Purpose as filed matched no category"
    base.update(
        {
            "total": n,
            "groups": [
                {"key": slug, "label": label, **period, "rows": rows, "total": n}
            ],
            "title": label,
        }
    )
    return base
