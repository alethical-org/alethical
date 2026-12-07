"""Read an investigation and its evidence in the signed-in research app."""

from decimal import Decimal
from typing import Literal
from alethical.api.finance_source_routes import FinanceSourceRoute
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from alethical.api.services import (
    committee_finance,
    dashboard_rankings,
    finance_filing_flow,
    finance_investigations,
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
    q: str = Query("", max_length=200, pattern=r"^[^\x00]*$"),
    sort: vendors.Sort = "amount",
    amount: vendors.AmountFilter = "any",
    confirmed: bool = False,
    payment_type: str | None = Query(None, max_length=200),
    min_amount: Decimal | None = Query(None, ge=-(10**12), le=10**12),
    max_amount: Decimal | None = Query(None, ge=-(10**12), le=10**12),
    version: str | None = Query(None, pattern=r"^[0-9a-f]{16}$"),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0, le=2147483647),
    db: Session = Depends(get_db),
):
    return {
        "data": vendors.ranking(
            db,
            category=category,
            year=year,
            q=q,
            sort=sort,
            amount=amount,
            confirmed=confirmed,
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
    db: Session = Depends(get_db),
):
    return {"data": vendors.compare(db, name=q.strip(), year=year, version=version)}


@router.get("/investigations/unclear-payees")
def unclear_payees(
    category: vendors.Category,
    year: int = Query(ge=1900, le=2200),
    payment_type: str | None = Query(None, max_length=200),
    offset: int = Query(0, ge=0, le=2147483647),
    db: Session = Depends(get_db),
):
    return {"data": vendors.unclear(db, category, year, payment_type, offset)}
