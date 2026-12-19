"""Public roster views that do not change who serves in the current Legislature."""

from __future__ import annotations

import json
from datetime import datetime
from functools import cache
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from alethical.api.services import finance_versions
from alethical.api.services.finance_people import directory, read_time
from alethical.db.models import Jurisdiction, LegislativeSession, SessionType
from alethical.db.session import get_db

router = APIRouter(prefix="/legislator-rosters")
_INCOMING = (
    Path(__file__).resolve().parents[1] / "data" / "incoming_legislature_95.json"
)


@cache
def _incoming_snapshot() -> dict:
    return json.loads(_INCOMING.read_text(encoding="utf-8"))


def incoming_status(now: datetime | None = None) -> str:
    today = (
        (now or read_time()).astimezone(ZoneInfo("America/Chicago")).date().isoformat()
    )
    return "scheduled" if today < _incoming_snapshot()["term_start"] else "pending"


def verification_pending(session: LegislativeSession) -> bool:
    return session.is_current and current_roster_pending(session.year_start)


def current_roster_pending(year_start: int) -> bool:
    return (
        year_start < int(_incoming_snapshot()["term_start"][:4])
        and incoming_status() == "pending"
    )


def incoming_roster_status(db: Session, now: datetime) -> str:
    snapshot = _incoming_snapshot()
    # The roster may stay unchanged if the sources disagree on term day.
    # Hide the preview only after the real roster promotion has committed.
    promoted = db.scalar(
        select(LegislativeSession.id)
        .join(Jurisdiction, Jurisdiction.id == LegislativeSession.jurisdiction_id)
        .where(
            Jurisdiction.slug == "minnesota",
            LegislativeSession.session_type == SessionType.regular,
            LegislativeSession.year_start >= int(snapshot["term_start"][:4]),
            LegislativeSession.is_current.is_(True),
        )
    )
    return "promoted" if promoted else incoming_status(now)


@router.get("/incoming")
def incoming_roster(response: Response, db: Session = Depends(get_db)) -> dict:
    status = incoming_roster_status(db, read_time())
    response.headers["Cache-Control"] = "no-store"
    data = None if status == "promoted" else {**_incoming_snapshot(), "status": status}
    return {"data": data}


@router.get("/past")
def past_roster(
    response: Response,
    q: str = Query("", max_length=200, pattern=r"^[^\x00]*$"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    version: str | None = Query(None, pattern=r"^[0-9a-f]{16}$"),
    db: Session = Depends(get_db),
) -> dict:
    now = read_time()
    token = finance_versions.check(
        db,
        version,
        "roster",
        on_date=now.astimezone(ZoneInfo("America/Chicago")).date(),
    )
    members = directory(
        db,
        now=now,
        type="legislators",
        service="former",
        query=q,
        limit=limit,
        offset=offset,
        rows_only=True,
    )
    response.headers["Cache-Control"] = "no-store"
    return {
        "data": {
            "version": token,
            "members": [
                {
                    "id": row["id"],
                    "slug": row["slug"],
                    "name": row["name"],
                    "chamber": period["chamber"],
                    "district": period["district"],
                    "start_date": period["start_date"],
                    "end_date": period["end_date"],
                }
                for row in members["rows"]
                # A district can match an earlier term. Keep its own seat and dates.
                for period in (row["matching_periods"] or row["periods"])[:1]
            ],
            "total": members["total"],
        }
    }
