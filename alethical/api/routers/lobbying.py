"""Public reads for the Board's paired lobbying sources."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy.orm import Session

from alethical.api.schemas import DetailResponse
from alethical.api.services import lobbying, lobbying_spending
from alethical.api.services.committee_finance import pin_to_one_view
from alethical.api.services.lobbying_donations import last_completed_year
from alethical.db.session import get_db

router = APIRouter(prefix="/lobbying")


def _pair(db: Session):
    pin_to_one_view(db)
    return lobbying.published_pair(db)


@router.get("/summary", response_model=DetailResponse)
def summary(db: Session = Depends(get_db)):
    return DetailResponse(data=lobbying.summary(db, _pair(db)))


@router.get("/sitemap", response_model=DetailResponse)
def sitemap(db: Session = Depends(get_db)):
    """Every principal and lobbyist page worth listing, for the site's sitemap.

    One request instead of paging both directories 50 rows at a time (about 70
    round trips for the principals alone). Only the identity an address needs:
    the caller builds each address with the one slug function the app's router
    accepts, so this can never advertise an address that answers 404.
    """
    return DetailResponse(data=lobbying.sitemap_records(db, _pair(db)))


@router.get("/principals", response_model=DetailResponse)
def principals(
    limit: int = Query(default=50, ge=1, le=lobbying.MAX_LIST_ROWS),
    offset: int = Query(default=0, ge=0),
    q: str = Query(default="", max_length=200, pattern=r"^[^\x00]*$"),
    year: int | None = Query(default=None, ge=2009, le=2100),
    scope: Literal["all"] | None = None,
    sort: Literal["name", "spending_desc", "spending_asc"] = "name",
    db: Session = Depends(get_db),
):
    if scope == "all" and year is not None:
        raise HTTPException(status_code=422, detail="Choose one year or all years.")
    return DetailResponse(
        data=lobbying.principals_page(
            db,
            _pair(db),
            limit=limit,
            offset=offset,
            query=q,
            year=year,
            sort=sort,
            all_years=scope == "all",
        )
    )


@router.get("/lobbyists", response_model=DetailResponse)
def lobbyists(
    limit: int = Query(default=50, ge=1, le=lobbying.MAX_LIST_ROWS),
    offset: int = Query(default=0, ge=0),
    q: str = Query(default="", max_length=200, pattern=r"^[^\x00]*$"),
    year: int | None = Query(default=None, ge=2015),
    scope: Literal["filing"] | None = None,
    # The directory opens on the dollar order, so the served default matches what a
    # reader sees at the bare address and neither side has to spell it out.
    sort: Literal[
        "name", "donations_desc", "donations_asc", "documented"
    ] = "donations_desc",
    db: Session = Depends(get_db),
):
    if sort == "documented" and not scope:
        raise HTTPException(422, "Documented amounts require filing scope.")
    if scope and year is not None and year > last_completed_year() + 1:
        raise HTTPException(
            status_code=422, detail="Choose a current or earlier filing year."
        )
    if not scope and year is not None and year > last_completed_year():
        raise HTTPException(status_code=422, detail="Choose a completed calendar year.")
    return DetailResponse(
        data=lobbying.lobbyists_page(
            db,
            _pair(db),
            limit=limit,
            offset=offset,
            query=q,
            year=year,
            sort=sort,
            filing_scope=scope == "filing",
        )
    )


@router.get("/principals/{entity_id}", response_model=DetailResponse)
def principal(entity_id: int, db: Session = Depends(get_db)):
    data = lobbying.principal(db, _pair(db), entity_id)
    if data["spending"]["rows"]:
        summary = lobbying_spending.all_years(
            data["spending"]["rows"], len(data["source_years"])
        )
        data["spending"]["all_years"] = {
            key: summary[key]
            for key in ("spending", "available_years", "reported_years")
        }
    return DetailResponse(data=data)


@router.get("/lobbyists/{registration_number}", response_model=DetailResponse)
def lobbyist(
    registration_number: str = Path(min_length=1, max_length=20, pattern=r"^[0-9]+$"),
    scope: Literal["filing"] | None = None,
    db: Session = Depends(get_db),
):
    if int(registration_number) == 0:
        raise HTTPException(
            status_code=422, detail="Registration number must identify a lobbyist."
        )
    pair = _pair(db)
    if scope == "filing":
        return DetailResponse(
            data=lobbying.lobbyist_filing_profile(db, pair, registration_number)
        )
    return DetailResponse(data=lobbying.lobbyist(db, pair, registration_number))


@router.get("/{kind}/{ident}/earlier-registrations", response_model=DetailResponse)
def earlier_registrations(
    kind: Literal["principals", "lobbyists"],
    ident: str = Path(min_length=1, max_length=20, pattern=r"^[0-9]+$"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
):
    from alethical.api.services.lobbying_registration_history import observations

    if kind == "principals" and int(ident) > 2147483647:
        raise HTTPException(422, "This principal number is outside the Board's range")
    return DetailResponse(
        data=observations(
            db, ident, principal=kind == "principals", offset=offset, limit=limit
        )
    )
