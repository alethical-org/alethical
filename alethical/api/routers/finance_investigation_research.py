"""Browse the same evidence a signed-in user can save to a report."""

from alethical.api.finance_source_routes import FinanceSourceRoute
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from alethical.api.finance_access import require_finance_read
from alethical.api.services import committee_finance, investigation_research as research
from alethical.db.session import get_db

router = APIRouter(
    route_class=FinanceSourceRoute,
    prefix="/finance/research",
    dependencies=[Depends(require_finance_read)],
)


@router.get("/bills/documented-authors")
def documented_authors(db: Session = Depends(get_db)):
    return {"data": {"authors": research.documented_bill_authors(db)}}


@router.get("/{topic}")
def research_topic(
    topic: str,
    tab: str = "",
    q: str = Query("", max_length=200, pattern=r"^[^\x00]*$"),
    year: int | None = Query(None, ge=1900, le=2100),
    session: str = Query(
        "", pattern=r"^(?:[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12})?$"
    ),
    chamber: str = Query("", pattern=r"^(house|senate)?$"),
    payer: str = Query("", max_length=30),
    subject_kind: str = "",
    subject: str = Query("", max_length=500),
    account_type: str = "",
    recipient: str = Query("", max_length=1500, pattern="^[^\x00]*$"),
    gifts_only: bool = False,
    client_type: str = Query("", max_length=80),
    industry: str = Query("", max_length=100),
    doctype: str = "all",
    sort: str = "",
    pdf_only: bool = False,
    navigation_only: bool = False,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0, le=2147483647),
    version: str | None = Query(None, max_length=128),
    db: Session = Depends(get_db),
):
    scope = research.ResearchScope(
        topic=topic,
        tab=tab,
        q=q,
        year=year,
        payer=payer,
        session=session,
        chamber=chamber,
        subject_kind=subject_kind,
        subject=subject,
        account_type=account_type,
        recipient=recipient,
        gifts_only=gifts_only,
        client_type=client_type,
        industry=industry,
        doctype=doctype,
        sort=sort,
        pdf_only=pdf_only,
    )
    if navigation_only:
        scope = research.check(scope)
        return {"data": research.navigation(scope)}
    committee_finance.pin_to_one_view(db)
    return {
        "data": research.read(db, scope, limit=limit, offset=offset, version=version)
    }
