"""Vendor spending and separately sourced committee-to-committee research."""

from decimal import Decimal
from typing import Literal

from sqlalchemy import case, func, literal, or_, select

from alethical.api.services import (
    finance_approved_spending,
    finance_payment_kinds as kinds,
)
from alethical.api.services import investigation_vendors as vendors
from alethical.db import models as m

Expense = m.CampaignFinanceExpenditureRow
Group = Literal["states", "campaigns", "payers", "records"]
# Each entry is a dated registration lookup, never a rule assigning a campaign
# from the state in a payee's address. Match the exact printed name, year and
# jurisdiction corroborated in the Board row before attaching the registration.
CAMPAIGNS = (
    {
        "campaign": "Rob Sand for Iowa",
        "state": "IA",
        "registration": "5185",
        "year": 2026,
        "office": "Governor",
        "source": (
            "https://iecdbblobstorage.blob.core.windows.net/reports-prod/"
            "5185_DR1_05-12-2025T14.00.01.315.pdf#page=1"
        ),
    },
)
Coverage = "Minnesota itemized records with a recipient campaign verified in another state's filing"


def _money(value):
    return str(value) if value is not None else None


def _years(db, source, model):
    if source is None:
        return []
    measured = db.scalar(
        select(m.CampaignFinanceSnapshot.rows_by_year).where(
            m.CampaignFinanceSnapshot.id == source.snapshot_id
        )
    )
    if measured is not None:
        return sorted(
            [int(year) for year, count in measured.items() if count], reverse=True
        )
    return list(
        db.scalars(
            select(model.year)
            .where(model.snapshot_id == source.snapshot_id, model.year.is_not(None))
            .distinct()
            .order_by(model.year.desc())
        )
    )


def controls(db, *, category="expenditures"):
    token, source, _, printed = vendors.source_scope(db, category, None)
    # The filter dictionary describes the supported service groups. Loading or
    # changing a question filter never runs a ranking or retrieves payments.
    return {
        "version": token,
        "state": "reported" if source else "unavailable",
        "services": [
            {"key": k, "label": label} for k, label in kinds.SERVICE_LABELS.items()
        ],
        "years": _years(db, source, printed.model),
    }


def _serialized(row):
    return {
        key: str(value) if isinstance(value, Decimal) else value
        for key, value in row.items()
    }


def _corroborated_party_purchases(db):
    """The recipient's p.225 identifies this agency and party, alongside its p.216 receipt."""
    search = finance_approved_spending.lookup(
        db,
        year=2026,
        payer="20008",
        candidate="19287",
        vendor="Strategic Media Services, Inc.",
        limit=100,
        rows_only=True,
    )
    matches = {}
    for row in search["rows"]:
        key = row["date"], Decimal(row["paid"])
        if (
            row["report_type"] == "E"
            and row["amendment"] == 0
            and row["purpose"] == "Advertising - general: PLACED MEDIA"
            and Decimal(row["unpaid"]) == 0
            and key in kinds.DEMUTH_IN_KIND
        ):
            matches.setdefault(key, []).append(row)
    return {
        key: entries[0]
        for key, entries in matches.items()
        if len(entries) == 1 and not search["has_more"]
    }


def read(
    db,
    *,
    view,
    category="expenditures",
    year=None,
    all_years=False,
    group="records",
    q="",
    service=None,
    payer=None,
    vendor=None,
    payment_type=None,
    house=False,
    state=None,
    campaign=None,
    include_other=False,
    version=None,
    limit=25,
    offset=0,
):
    token, source, _, printed = vendors.source_scope(db, category, version, house=house)
    model = printed.model
    years = _years(db, source, model)
    scoped_year = (
        None if all_years else year if year is not None else next(iter(years), None)
    )
    result = {
        "state": "unavailable",
        "version": token,
        "year": scoped_year,
        "years": years,
        "source": source.source_url if source else None,
        "snapshot_id": str(source.snapshot_id) if source else None,
        "rows": [],
        "records": None,
        "payers": None,
        "total": None,
        "amount": None,
        "has_more": False,
    }
    if view == "campaigns":
        result.update(
            coverage=Coverage,
            registrations=[
                r
                for r in CAMPAIGNS
                if r["year"] == scoped_year
                and (not state or r["state"] == state)
                and (not campaign or r["campaign"] == campaign)
            ],
        )
    if not source or (not all_years and scoped_year not in years):
        return result

    if category == "independent":
        registration, payer_name = model.spender_reg_num, model.spender
    else:
        registration, payer_name = model.committee_reg_num, model.committee_name
    conditions = [model.snapshot_id == source.snapshot_id]
    if not all_years:
        conditions.append(model.year == scoped_year)
    if payer:
        conditions.append(registration == payer)
    if view == "vendors":
        conditions.extend(
            vendors.vendor_filters(
                model,
                registration,
                year=scoped_year,
                service=service,
                payer=None,
                house=house,
            )
        )
        if vendor:
            conditions.append(model.vendor_name == vendor)
        if payment_type:
            conditions.append(model.type == payment_type)
    elif view == "transfers":
        conditions.append(
            kinds.payment_kind(model).in_(("committee_transfer", "in_kind_transfer"))
        )
    else:
        # A postal address or an unregistered-association subtype alone never
        # proves that a recipient ran for office in another state.
        registrations = result["registrations"]
        conditions += [
            or_(
                literal(False),
                *(
                    (model.vendor_name == r["campaign"])
                    & (model.vendor_state == r["state"])
                    for r in registrations
                ),
            ),
        ]

    if q.strip():
        term = q.strip()
        columns = (
            (payer_name, registration)
            if view == "vendors" and group == "payers"
            else (payer_name, registration, model.vendor_name, model.purpose)
        )
        conditions.append(
            or_(*(col.icontains(term, autoescape=True) for col in columns))
        )

    group_keys = []
    columns = []
    if group == "payers":
        # One registered payer can have several spellings. Preserve separate
        # unresolved names; never claim two unnamed registrations are the same.
        printed_when_unregistered = case((registration.is_(None), payer_name))
        group_keys = [registration, printed_when_unregistered]
        columns = [
            registration.label("registration"),
            func.min(payer_name).label("payer"),
        ]
    elif group == "states":
        group_keys = [model.vendor_state]
        columns = [model.vendor_state.label("state")]
    elif group == "campaigns":
        group_keys = [model.vendor_state, model.vendor_name]
        columns = [
            model.vendor_state.label("state"),
            model.vendor_name.label("campaign"),
        ]

    row_conditions = list(conditions)
    if view == "campaigns":
        contribution = kinds.payment_kind(model).in_(
            ("contribution", "committee_transfer")
        )
        conditions.append(contribution)
        if not (include_other and group == "records"):
            row_conditions.append(contribution)
    net = vendors._net(model)
    count, total_amount, payers = db.execute(
        select(func.count(), net, func.count(registration.distinct())).where(
            *conditions
        )
    ).one()
    if group == "records":
        raw = db.execute(
            select(
                model,
                kinds.reported_service(model),
                kinds.service_group(model),
                kinds.payment_kind(model),
            )
            .where(*row_conditions)
            .order_by(model.transaction_date.desc().nulls_last(), model.row_number)
            .offset(offset)
            .limit(limit)
        )
        rows = []
        corroborated = None
        for obj, filed_service, service_key, kind in raw:
            original = None
            if kind == "in_kind_transfer":
                original = kinds.DEMUTH_REPORT + "#page=225"
            payee = obj.vendor_name
            row = {
                "number": obj.row_number,
                "payer": getattr(obj, payer_name.key),
                "registration": getattr(obj, registration.key),
                "payee": payee,
                "date": obj.transaction_date,
                "year": obj.year,
                "amount": _money(obj.amount),
                "unpaid_amount": _money(obj.unpaid_amount),
                "in_kind": obj.in_kind,
                "in_kind_description": obj.in_kind_descr,
                "type": obj.type,
                "purpose": obj.purpose,
                "reported_service": filed_service,
                "service": service_key,
                "service_basis": "filed_category"
                if filed_service and filed_service.lower() in kinds.FILED_SERVICE
                else "unspecified"
                if service_key == "unspecified"
                else "derived_from_purpose",
                "kind": kind,
                "source": source.source_url,
                "snapshot_id": str(source.snapshot_id),
                "locator": f"Board download, record {obj.row_number}",
            }
            if view == "transfers":
                in_kind = kind == "in_kind_transfer"
                # The filing's expenditure mirror shows the party in its payee column;
                # the receipt schedule establishes which committee provided the ads.
                row.update(
                    sender=payee if in_kind else obj.committee_name,
                    sender_registration="20008" if in_kind else obj.committee_reg_num,
                    recipient=obj.committee_name
                    if in_kind
                    else (obj.affected_committee_name or payee),
                    recipient_registration=obj.committee_reg_num
                    if in_kind
                    else obj.affected_committee_reg_num,
                    vendor_match="Vendor payment unverified",
                    source_original=original,
                    receipt_original=kinds.DEMUTH_REPORT + "#page=216"
                    if in_kind
                    else None,
                )
                if in_kind:
                    if corroborated is None:
                        corroborated = _corroborated_party_purchases(db)
                    purchase = corroborated.get((obj.transaction_date, obj.amount))
                    row.update(
                        cash_paid="0",
                        in_kind_amount=_money(obj.amount),
                        related_party_purchase=purchase,
                    )
                    if purchase:
                        row["vendor_match"] = (
                            "Party reported a vendor payment for this campaign"
                        )
            rows.append(row)
        total = (
            db.scalar(select(func.count()).select_from(model).where(*row_conditions))
            if view == "campaigns" and include_other
            else count
        )
    else:
        groups = (
            select(
                *columns,
                net.label("amount"),
                func.count().label("records"),
                func.count(registration.distinct()).label("payers"),
            )
            .where(*conditions)
            .group_by(*group_keys)
            .subquery()
        )
        total = db.scalar(select(func.count()).select_from(groups))
        order = [
            groups.c.amount.desc().nulls_last(),
            *[groups.c[col.name].asc().nulls_last() for col in columns],
        ]
        rows = [
            _serialized(r)
            for r in db.execute(
                select(groups).order_by(*order).limit(limit).offset(offset)
            ).mappings()
        ]
    # The original research resolver verifies a selected row against its published release.
    # Keep this separate from the paging token, which also covers identity decisions.
    from alethical.api.services import committee_finance

    release = (
        committee_finance.current_release(db)
        if view == "vendors" and group == "records" and category == "expenditures"
        else None
    )
    return {
        **result,
        "research_version": str(release.id) if release else None,
        "state": "reported" if count else "not_reported",
        "rows": rows,
        "records": count,
        "total": total,
        "payers": payers,
        "amount": _money(total_amount),
        "has_more": offset + len(rows) < total,
    }
