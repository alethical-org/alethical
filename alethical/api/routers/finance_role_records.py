"""Read role and payment evidence inside the existing signed-in Alethical.AI boundary."""

from typing import Annotated
from alethical.api.finance_source_routes import FinanceSourceRoute
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from alethical.api.services import committee_finance, finance_role_records
from alethical.db.session import get_db

router = APIRouter(route_class=FinanceSourceRoute)


@router.get("/role-records")
def role_records(
    scope: Annotated[finance_role_records.RoleScope, Depends()],
    offset: int = Query(0, ge=0, le=2147483647),
    limit: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    committee_finance.pin_to_one_view(db)
    return {"data": finance_role_records.read(db, scope, offset=offset, limit=limit)}
