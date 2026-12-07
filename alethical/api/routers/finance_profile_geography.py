"""Drill from a checked chart to its source contribution rows."""

from alethical.api.finance_source_routes import FinanceSourceRoute
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from alethical.api.services import committee_finance, finance_profile_geography
from alethical.db.session import get_db

router = APIRouter(route_class=FinanceSourceRoute)


@router.get("/profiles/contribution-geography")
def read_contribution_geography(
    registration: str = Query(min_length=1, max_length=20, pattern=r"^[^\x00]+$"),
    year: int = Query(ge=1900, le=2200),
    group: finance_profile_geography.Group | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    version: str | None = Query(None, max_length=128),
    db: Session = Depends(get_db),
):
    committee_finance.pin_to_one_view(db)
    return {
        "data": finance_profile_geography.read(
            db, registration, year, group, offset, limit, version
        )
    }
