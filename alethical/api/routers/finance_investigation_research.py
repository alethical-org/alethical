"""Browse the same evidence a signed-in user can save to a report."""

from typing import Annotated, Literal

from pydantic import Field

from alethical.api.services import lobbying_research as lobbying
from alethical.api.finance_source_routes import FinanceSourceRoute
from fastapi import APIRouter, Depends, Path, Query, Request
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
    all_years: bool = False,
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
        all_years=all_years,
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


def _lobbying_response(request, data):
    """The pair's source keys are dataset names, not the usual *_url fields."""
    access = getattr(request.state, "finance_reader_sources", None)
    if access is not None:
        for name, url in data["sources"].items():
            if access.replacement(url):
                data["sources"][name] = None
        # A publisher's directory cannot stand in for an individual filing.
        for recipient in data.get("contributions", {}).get("recipients", []):
            for payment in recipient["payments"]:
                if access.replacement(payment["filing_url"]):
                    payment.update(filing_url=None, filing_status="restricted")
    return {"data": data}


SpendingYear = Annotated[int, Field(ge=1900, le=2100)] | Literal["all"]


@router.get("/lobbying/directory")
def lobbying_directory(
    request: Request,
    view: Literal[
        "overview", "lobbyists", "associations", "registrations"
    ] = "overview",
    q: str = Query("", max_length=200, pattern=r"^[^\x00]*$"),
    year: SpendingYear | None = Query(None),
    sort: Literal["name", "contributions", "spending", "documented"] = "name",
    client_type: str = Query("", max_length=80),
    industry: str = Query("", max_length=100),
    reporting_status: Literal["", "reported", "missing"] = "",
    represented: bool = False,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0, le=2147483647),
    db: Session = Depends(get_db),
):
    """Omit year for all observed donation years or the latest annual spending year."""
    committee_finance.pin_to_one_view(db)
    return _lobbying_response(
        request,
        lobbying.directory(
            db,
            view=view,
            q=q,
            year=year,
            sort=sort,
            client_type=client_type,
            industry=industry,
            reporting_status=reporting_status,
            represented=represented,
            limit=limit,
            offset=offset,
        ),
    )


@router.get("/lobbying/lobbyists/{number}")
def lobbying_person(
    request: Request,
    number: str = Path(max_length=20, pattern=r"^[0-9]+$"),
    year: int | None = Query(None, ge=1900, le=2100),
    history_offset: int = Query(0, ge=0, le=2147483647),
    db: Session = Depends(get_db),
):
    committee_finance.pin_to_one_view(db)
    return _lobbying_response(
        request, lobbying.person_profile(db, number, year, history_offset)
    )


@router.get("/lobbying/principals/{entity_id}")
def lobbying_association(
    request: Request,
    entity_id: int = Path(ge=1, le=2147483647),
    year: SpendingYear | None = Query(None),
    history_offset: int = Query(0, ge=0, le=2147483647),
    db: Session = Depends(get_db),
):
    committee_finance.pin_to_one_view(db)
    return _lobbying_response(
        request, lobbying.association_profile(db, entity_id, year, history_offset)
    )
