"""Read an investigation and its evidence in the signed-in research app."""

from decimal import Decimal
from typing import Literal
from uuid import UUID
from alethical.api.finance_source_routes import FinanceSourceRoute
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from alethical.api.services import (
    committee_finance,
    dashboard_rankings,
    finance_filing_flow,
    finance_investigations,
    finance_payment_kinds as kinds,
    finance_vendor_research as research,
)
from alethical.api.services import investigation_vendors as vendors
from alethical.db.session import get_db

router = APIRouter(route_class=FinanceSourceRoute)


@router.get("/investigations")
def read_investigation(
    q: str = Query(min_length=1, max_length=200, pattern=r"^[^\x00]+$"),
    kind: Literal["payee", "purpose"] | None = None,
    year: int | None = Query(None, ge=1900, le=2200),
    payer: str | None = Query(None, min_length=1, max_length=20),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0, le=2147483647),
    version: str | None = Query(None, max_length=128),
    db: Session = Depends(get_db),
):
    committee_finance.pin_to_one_view(db)
    scope = (
        finance_investigations.Scope(kind=kind, term=q, year=year, payer=payer)
        if kind
        else finance_investigations.interpret(q, year, payer)
    )
    return {
        "data": finance_investigations.answer(
            db, scope, limit=limit, offset=offset, version=version
        )
    }


@router.get("/investigations/dashboard-rankings/{kind}")
def dashboard_ranking(
    kind: dashboard_rankings.Kind,
    group: str | None = Query(None, max_length=512, pattern=r"^[^\x00]+$"),
    key: str | None = Query(None, max_length=512, pattern=r"^[^\x00]+$"),
    measure: dashboard_rankings.Measure | None = None,
    offset: int = Query(0, ge=0, le=2147483647),
    limit: int = Query(50, ge=1, le=100),
    version: str | None = Query(None, pattern=r"^[0-9a-f]{16}$"),
    db: Session = Depends(get_db),
):
    return {
        "data": dashboard_rankings.read(
            db,
            kind,
            group=group,
            key=key,
            measure=measure,
            offset=offset,
            limit=limit,
            version=version,
        )
    }


@router.get("/investigations/filing-flow/pro-jobs-majority")
def pro_jobs_filing_flow():
    return {"data": finance_filing_flow.read()}


@router.get("/investigations/vendor-ranking")
def vendor_ranking(
    category: vendors.Category = "expenditures",
    year: int | None = Query(None, ge=1900, le=2200),
    all_years: bool = False,
    q: str = Query("", max_length=200, pattern=r"^[^\x00]*$"),
    sort: vendors.Sort = "amount",
    amount: vendors.AmountFilter = "any",
    confirmed: bool = False,
    service: kinds.Service | None = None,
    payer: str | None = Query(None, min_length=1, max_length=20, pattern=r"^[^\x00]+$"),
    house: bool = False,
    payment_type: str | None = Query(None, max_length=200),
    min_amount: Decimal | None = Query(None, ge=-(10**12), le=10**12),
    max_amount: Decimal | None = Query(None, ge=-(10**12), le=10**12),
    version: str | None = Query(None, pattern=r"^[0-9a-f]{16}$"),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0, le=2147483647),
    db: Session = Depends(get_db),
):
    if all_years and year is not None:
        raise HTTPException(422, "Choose a single filing year or all years")
    return {
        "data": vendors.ranking(
            db,
            category=category,
            year=year,
            all_years=all_years,
            q=q,
            sort=sort,
            amount=amount,
            confirmed=confirmed,
            service=service,
            payer=payer,
            house=house,
            payment_type=payment_type,
            min_amount=min_amount,
            max_amount=max_amount,
            version=version,
            limit=limit,
            offset=offset,
        )
    }


@router.get("/investigations/vendor-names")
def vendor_names(
    q: str = Query(min_length=1, max_length=200, pattern=r"^[^\x00]+$"),
    year: int | None = Query(None, ge=1900, le=2200),
    version: str | None = Query(None, pattern=r"^[0-9a-f]{16}$"),
    payment_entity: UUID | None = None,
    payment_offset: int = Query(0, ge=0, le=2147483647),
    db: Session = Depends(get_db),
):
    return {
        "data": vendors.compare(
            db,
            name=q.strip(),
            year=year,
            version=version,
            payment_entity=payment_entity,
            payment_offset=payment_offset,
        )
    }


@router.get("/investigations/unclear-payees")
def unclear_payees(
    category: vendors.Category,
    year: int | None = Query(None, ge=1900, le=2200),
    all_years: bool = False,
    service: kinds.Service | None = None,
    payer: str | None = Query(None, min_length=1, max_length=20, pattern=r"^[^\x00]+$"),
    house: bool = False,
    payment_type: str | None = Query(None, max_length=200),
    offset: int = Query(0, ge=0, le=2147483647),
    db: Session = Depends(get_db),
):
    if all_years != (year is None):
        raise HTTPException(422, "Choose a single filing year or all years")
    return {
        "data": vendors.unclear(
            db,
            category,
            year,
            payment_type,
            offset,
            service=service,
            payer=payer,
            house=house,
        )
    }


@router.get("/investigations/vendor-services")
def vendor_services(
    category: vendors.Category = "expenditures", db: Session = Depends(get_db)
):
    return {"data": research.controls(db, category=category)}


@router.get("/investigations/vendor-payments")
def vendor_payments(
    year: int | None = Query(None, ge=1900, le=2200),
    all_years: bool = False,
    group: Literal["payers", "records"] = "records",
    category: vendors.Category = "expenditures",
    service: kinds.Service | None = None,
    q: str = Query("", max_length=200, pattern=r"^[^\x00]*$"),
    payer: str | None = Query(None, min_length=1, max_length=20, pattern=r"^[^\x00]+$"),
    vendor: str | None = Query(
        None, min_length=1, max_length=512, pattern=r"^[^\x00]+$"
    ),
    payment_type: str | None = Query(
        None, min_length=1, max_length=200, pattern=r"^[^\x00]+$"
    ),
    house: bool = False,
    version: str | None = Query(None, pattern=r"^[0-9a-f]{16}$"),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0, le=2147483647),
    db: Session = Depends(get_db),
):
    if all_years and year is not None:
        raise HTTPException(422, "Choose a single filing year or all years")
    return {
        "data": research.read(
            db,
            view="vendors",
            year=year,
            all_years=all_years,
            group=group,
            category=category,
            service=service,
            q=q,
            payer=payer,
            vendor=vendor,
            payment_type=payment_type,
            house=house,
            version=version,
            limit=limit,
            offset=offset,
        )
    }


@router.get("/investigations/committee-transfers")
def committee_transfers(
    year: int | None = Query(None, ge=1900, le=2200),
    q: str = Query("", max_length=200, pattern=r"^[^\x00]*$"),
    payer: str | None = Query(None, min_length=1, max_length=20, pattern=r"^[^\x00]+$"),
    version: str | None = Query(None, pattern=r"^[0-9a-f]{16}$"),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0, le=2147483647),
    db: Session = Depends(get_db),
):
    return {
        "data": research.read(
            db,
            view="transfers",
            year=year,
            q=q,
            payer=payer,
            version=version,
            limit=limit,
            offset=offset,
        )
    }


@router.get("/investigations/out-of-state-campaigns")
def out_of_state_campaigns(
    year: int | None = Query(None, ge=1900, le=2200),
    group: research.Group = "states",
    include_other: bool = False,
    q: str = Query("", max_length=200, pattern=r"^[^\x00]*$"),
    state: str | None = Query(None, pattern=r"^[A-Z]{2}$"),
    campaign: str | None = Query(
        None, min_length=1, max_length=512, pattern=r"^[^\x00]+$"
    ),
    payer: str | None = Query(None, min_length=1, max_length=20, pattern=r"^[^\x00]+$"),
    version: str | None = Query(None, pattern=r"^[0-9a-f]{16}$"),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0, le=2147483647),
    db: Session = Depends(get_db),
):
    return {
        "data": research.read(
            db,
            view="campaigns",
            include_other=include_other,
            year=year,
            group=group,
            state=state,
            campaign=campaign,
            q=q,
            payer=payer,
            version=version,
            limit=limit,
            offset=offset,
        )
    }


@router.get("/investigations/approved-spending")
def approved_spending(
    all_years: bool = False,
    year: int | None = Query(None, ge=1990, le=2200),
    payer: str | None = Query(None, pattern=r"^\d{1,20}$"),
    candidate: str | None = Query(None, pattern=r"^\d{1,20}$"),
    vendor: str | None = Query(
        None, min_length=1, max_length=512, pattern=r"^[^\x00]+$"
    ),
    q: str = Query("", max_length=200, pattern=r"^[^\x00]*$"),
    filing: str | None = Query(None, pattern=r"^[0-9a-f]{64}$"),
    series: Literal["regular", "special"] | None = None,
    sort: Literal["newest", "amount", "filing"] = "newest",
    version: str | None = Query(None, pattern=r"^[0-9a-f]{16}$"),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0, le=2147483647),
    db: Session = Depends(get_db),
):
    from alethical.api.services.finance_approved_spending import lookup

    return {
        "data": lookup(
            db,
            year=year,
            all_years=all_years,
            payer=payer,
            candidate=candidate,
            vendor=vendor,
            q=q,
            filing=filing,
            series=series,
            sort=sort,
            version=version,
            limit=limit,
            offset=offset,
        )
    }


@router.get("/investigations/account-research")
def account_research(
    tab: Literal[
        "overview",
        "all-accounts",
        "candidate-committees",
        "pacs",
        "party-units",
        "contributions",
        "expenditures",
    ],
    year: int | None = Query(None, ge=1990, le=2200),
    q: str = Query("", max_length=200, pattern=r"^[^\x00]*$"),
    category: str = Query("", max_length=40),
    subtype: str = Query("", max_length=10),
    sort: Literal["newest", "amount"] = "newest",
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0, le=2147483647),
    version: str | None = Query(None, max_length=128),
    db: Session = Depends(get_db),
):
    from alethical.api.services import finance_account_research

    committee_finance.pin_to_one_view(db)
    data = finance_account_research.read(
        db,
        tab=tab,
        year=year,
        q=q,
        category=category,
        subtype=subtype,
        sort=sort,
        limit=limit,
        offset=offset,
    )
    if version and data.get("source_version") != version:
        raise HTTPException(
            409, "The published records changed. Return to the first page"
        )
    return {"data": data}


@router.get("/investigations/pcr-accounts")
def pcr_accounts(
    tab: Literal[
        "overview",
        "candidate-committees",
        "party-units",
        "reported-contributions",
        "trends",
        "sources-and-coverage",
        "history",
    ],
    year: int | None = Query(None, ge=1990, le=2200),
    reg: str | None = Query(None, pattern=r"^\d{1,20}$"),
    q: str = Query("", max_length=200, pattern=r"^[^\x00]*$"),
    sort: Literal["newest", "amount", "name"] = "amount",
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0, le=2147483647),
    version: str | None = Query(None, max_length=128),
    db: Session = Depends(get_db),
):
    from alethical.api.services import finance_pcr_accounts

    committee_finance.pin_to_one_view(db)
    data = finance_pcr_accounts.read(
        db, tab=tab, year=year, reg=reg, q=q, sort=sort, limit=limit, offset=offset
    )
    if version and data.get("source_version") != version:
        raise HTTPException(
            409, "The published records changed. Return to the first page"
        )
    return {"data": data}
