"""Advertising as filed, tied to one registration and one or all source years."""

from __future__ import annotations

import re

from sqlalchemy import func, or_, select

from alethical.api.services import (
    finance_payment_kinds as kinds,
    finance_versions,
    finance_tracking,
    finance_tracking_sources as watch_sources,
    investigation_documents as documents,
    investigation_vendors as vendors,
)
from alethical.api.services.finance_payment_invoices import matching_invoices
from alethical.api.services.finance_vendor_research import _years


def _row(row, source, *, independent=False):
    citation = (
        None
        if independent
        else documents.original_board_citation(row, source_dataset="expenditures")
    )
    return {
        "number": row.row_number,
        "year": row.year,
        "payer": row.spender if independent else row.committee_name,
        "registration": row.spender_reg_num if independent else row.committee_reg_num,
        "affected": row.affected_committee_name,
        "affected_registration": row.affected_committee_reg_num,
        "position": row.for_against if independent else None,
        "payee": row.vendor_name,
        "date": row.transaction_date,
        "amount": str(row.amount) if row.amount is not None else None,
        "unpaid": str(row.unpaid_amount) if row.unpaid_amount is not None else None,
        "purpose": row.purpose,
        "in_kind": row.in_kind,
        "citation": citation.model_dump() if citation else None,
        "locator": f"Board download, record {row.row_number}",
        "source": source.source_url,
    }


def _payment_clue(purpose, case):
    """An explicit filed order/invoice reference is a lead, never a checked link."""
    if not purpose or not case:
        return None
    for finding in case.findings:
        for kind, field in (
            ("invoice", "invoice_number"),
            ("order|contract", "order_number"),
        ):
            number = finding.fields.get(field)
            if not number:
                continue
            match = re.search(
                r"\b(?:"
                + kind
                + r")\s*(?:no\.?\s*|#\s*)?"
                + re.escape(str(number))
                + r"(?![\w-])",
                purpose,
                re.I,
            )
            if match:
                return {
                    "reference": match.group(),
                    "station_document": finding.title,
                    "citation": finding.citations[0].model_dump(),
                }
    return None


def advertising(
    db,
    *,
    registration,
    year,
    direction,
    offset,
    limit,
    version,
    originals,
    numbers=None,
    all_years=False,
):
    independent = direction != "committee"
    _, source, _, printed = vendors.source_scope(
        db, "independent" if independent else "expenditures", None
    )
    token = finance_versions.check(db, version, "money", "invoice_links")
    model = printed.model
    years = _years(db, source, model)
    scoped_year = None if all_years else year or next(iter(years), None)
    result = dict(
        version=token,
        year=scoped_year,
        years=years,
        direction=direction,
        registration=registration,
        state="unavailable",
        records=None,
        amount=None,
        rows=[],
        has_more=False,
    )
    if not source or (not all_years and scoped_year not in years):
        return result
    target = (
        model.affected_committee_reg_num
        if direction == "about"
        else model.spender_reg_num
        if independent
        else model.committee_reg_num
    )
    conditions = [
        model.snapshot_id == source.snapshot_id,
        target == registration,
        kinds.vendor_expense(model),
        kinds.service_group(model) == "advertising",
    ]
    if not all_years:
        conditions.append(model.year == scoped_year)
    if numbers is not None:
        conditions.append(model.row_number.in_(numbers))
    count, amount = db.execute(
        select(func.count(), vendors._net(model)).where(*conditions)
    ).one()
    rows = [
        _row(row, source, independent=independent)
        for row in db.scalars(
            select(model)
            .where(*conditions)
            .order_by(model.transaction_date.desc().nulls_last(), model.row_number)
            .offset(offset)
            .limit(limit)
        )
    ]
    if not independent:
        scope = documents.case_scope("kstp-511377")
        eligible = [
            row for row in rows if scope == {"year": row["year"], "payer": registration}
        ]
        if eligible:
            case = documents.lookup_document_case("kstp-511377")
            for row in eligible:
                row["payment_clue"] = _payment_clue(row["purpose"], case)
    if originals and not independent:
        exact = matching_invoices(
            db,
            snapshot_id=source.snapshot_id,
            row_numbers=[row["number"] for row in rows],
        )
        for row in rows:
            row["invoice"] = exact.get(row["number"])
    result.update(
        state="reported" if count else "not_reported",
        records=count,
        amount=str(amount) if amount is not None else None,
        rows=rows,
        file={
            "dataset": source.dataset.value,
            "snapshot": str(source.snapshot_id),
            "source_url": source.source_url,
            "copied_at": source.copied_at.isoformat() if source.copied_at else None,
        },
        has_more=offset + len(rows) < count,
    )
    return result


def mentions(db, *, vendor, year, offset, limit, version, all_years=False):
    token, source, _, printed = vendors.source_scope(db, "expenditures", version)
    model = printed.model
    years = _years(db, source, model)
    scoped_year = None if all_years else year or next(iter(years), None)
    result = dict(
        version=token,
        year=scoped_year,
        state="unavailable",
        records=None,
        rows=[],
        has_more=False,
    )
    if not source or (not all_years and scoped_year not in years):
        return result
    proofs = {
        fp: proof
        for proof in finance_tracking.reviewed().shortened_mentions
        if proof.filed_vendor_name == vendor
        for fp in proof.source_rows.values()
    }
    terms = watch_sources.mention_terms([vendor])
    strings = set(terms) | {p.term for p in proofs.values()}
    conditions = [
        model.snapshot_id == source.snapshot_id,
        model.vendor_name.is_distinct_from(vendor),
        or_(
            *(
                col.icontains(word, autoescape=True)
                for word in strings
                for col in (model.purpose, model.in_kind_descr)
            )
        ),
    ]
    if not all_years:
        conditions.append(model.year == scoped_year)
    pattern = re.compile(
        r"(?<!\w)(?:" + "|".join(re.escape(t) for t in terms) + r")(?!\w)", re.I
    )
    count, rows = 0, []
    broad = (
        select(model)
        .where(*conditions)
        .order_by(model.transaction_date.desc().nulls_last(), model.row_number)
    )
    for row in db.scalars(broad).yield_per(500):
        texts = [row.purpose or "", row.in_kind_descr or ""]
        if not any(pattern.search(t) for t in texts):
            proof = proofs.get(watch_sources.row_fingerprint(row, model))
            if not proof or not any(
                proof.term.casefold() in t.casefold() for t in texts
            ):
                continue
        if offset <= count < offset + limit:
            rows.append(_row(row, source))
        count += 1
    return {
        **result,
        "state": "reported" if count else "not_reported",
        "records": count,
        "rows": rows,
        "has_more": offset + len(rows) < count,
    }
