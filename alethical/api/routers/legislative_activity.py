"""Signed-in legislative activity for Minnesota."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from alethical.api.finance_access import require_finance_read
from alethical.api.finance_source_routes import FinanceSourceRoute
from alethical.api.problems import problem_exception
from alethical.api.services import committee_finance, legislative_activity
from alethical.db.session import get_db

router = APIRouter(
    prefix="/finance/research/legislative-activity",
    route_class=FinanceSourceRoute,
    dependencies=[Depends(require_finance_read)],
)


@router.get("")
def recent_legislative_activity(
    period: Literal["today", "yesterday", "custom"] = "today",
    start_date: date | None = None,
    end_date: date | None = None,
    chamber: Literal["", "house", "senate"] = "",
    topic: str = Query("", max_length=120, pattern=r"^[^\x00]*$"),
    committee: str = Query(
        "",
        pattern=r"^(?:[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}|(?:house|senate):\d{1,3}:\d{1,10})?$",
    ),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0, le=2147483647),
    version: str | None = Query(None, pattern=r"^[0-9a-f]{64}$"),
    db: Session = Depends(get_db),
):
    try:
        start, end = legislative_activity.date_range(period, start_date, end_date)
    except ValueError as exc:
        raise problem_exception(422, "Invalid dates", str(exc)) from exc
    committee_finance.pin_to_one_view(db)
    data = legislative_activity.read(
        db,
        start=start,
        end=end,
        chamber=chamber,
        topic=topic,
        committee=committee,
        limit=limit,
        offset=offset,
    )
    if (version is not None and version != data["source_version"]) or (
        offset and not data["events"]
    ):
        raise problem_exception(
            409,
            "Conflict",
            "These records changed. Reload the list.",
            type_slug="records-changed",
        )
    return {"data": data}
