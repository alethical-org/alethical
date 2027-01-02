"""Public roster views that do not change who serves in the current Legislature."""

from __future__ import annotations

import json
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from alethical.api.services import finance_versions, roster_names
from alethical.api.services.finance_people import directory, read_time
from alethical.db.models import (
    Chamber,
    District,
    Jurisdiction,
    LegislativeSession,
    LegislatorServicePeriod,
    SessionType,
)
from alethical.db.session import get_db
from alethical.pipeline.minnesota import slugify

router = APIRouter(prefix="/legislator-rosters")
# Far above the 201 seats that can turn over in one election.
_ALL_FORMER = 5000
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


def unconfirmed_51a(db: Session) -> bool:
    """The 95th has no confirmed representative on file for House 51A.

    Use all current periods, regardless of the reader's filters or page.
    """
    occupied = (
        select(LegislatorServicePeriod.id)
        .join(District, District.id == LegislatorServicePeriod.district_id)
        .join(Chamber, Chamber.id == LegislatorServicePeriod.chamber_id)
        .where(
            LegislatorServicePeriod.session_id == LegislativeSession.id,
            LegislatorServicePeriod.is_current.is_(True),
            Chamber.slug == "house",
            District.code == "51A",
        )
        .exists()
    )
    return bool(
        db.scalar(
            select(LegislativeSession.id)
            .join(Jurisdiction, Jurisdiction.id == LegislativeSession.jurisdiction_id)
            .where(
                Jurisdiction.slug == "minnesota",
                LegislativeSession.session_number == 95,
                LegislativeSession.session_type == SessionType.regular,
                LegislativeSession.is_current.is_(True),
                ~occupied,
            )
        )
    )


# A few periods store a party's full name, 1 of them the name Minnesota
# Republicans used from 1975 to 1995. It is the same party.
_PARTY_CODES = {
    "republican": "R",
    "independent republican": "R",
    "independent-republican": "R",
    "democratic-farmer-labor": "DFL",
    "independent": "I",
}


def party_code(party: str | None) -> str | None:
    return _PARTY_CODES.get(party.strip().casefold(), party) if party else party


def _bill_counts(db: Session, legislator_ids) -> dict[str, int]:
    """The same authored and co-authored count a Current card prints."""
    from alethical.api.routers.public import authored_bill_counts

    return {
        id_: total
        for id_, (total, _) in authored_bill_counts(db, legislator_ids).items()
    }


def incoming_profile(db: Session, slug: str) -> dict | str | None:
    """A new member's page before they are seated, at their later address.

    Once the real roster is promoted this answers with the slug of the profile
    that carries the same state member number, or nothing.
    """
    row = next(
        (r for r in _incoming_snapshot()["members"] if slugify(r["name"]) == slug), None
    )
    if row is None:
        return None
    profiles, numbers = roster_names.profiles_and_numbers(db)
    if row["member_id"] in numbers:
        profile = profiles.get(row["member_id"])
        return profile.slug if profile and profile.slug != slug else None
    if incoming_roster_status(db, read_time()) == "promoted":
        return None
    return {
        "id": slug,
        "slug": slug,
        "full_name": row["name"],
        "incoming_service": {
            "chamber": row["chamber"],
            "district": row["district_code"],
            "party": row["party"],
            "photo_url": row["photo_url"],
            "term_start": _incoming_snapshot()["term_start"],
            "record_url": row["record_url"],
        },
    }


@router.get("/incoming")
def incoming_roster(response: Response, db: Session = Depends(get_db)) -> dict:
    status = incoming_roster_status(db, read_time())
    response.headers["Cache-Control"] = "no-store"
    if status == "promoted":
        return {"data": None}
    snapshot = _incoming_snapshot()
    profiles, numbers = roster_names.profiles_and_numbers(db)
    counts = _bill_counts(
        db,
        [
            profiles[row["member_id"]].id
            for row in snapshot["members"]
            if row["member_id"] in profiles
        ],
    )
    members = []
    for row in snapshot["members"]:
        profile = profiles.get(row["member_id"])
        member = {
            **row,
            # A number on file that no single profile settles names no page.
            "profile_slug": profile.slug
            if profile
            else None
            if row["member_id"] in numbers
            else slugify(row["name"]),
            # Without a held profile there is no count, which is not a zero.
            "bill_count": counts.get(str(profile.id), 0) if profile else None,
        }
        if profile and profile.name != row["name"]:
            member["search_names"] = [profile.name]
        members.append(member)
    return {"data": {**snapshot, "members": members, "status": status}}


@router.get("/past")
def past_roster(
    response: Response,
    q: str = Query("", max_length=200, pattern=r"^[^\x00]*$"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    chamber: Literal["house", "senate"] | None = None,
    party: Literal["DFL", "R", "I"] | None = None,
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
    # The list is every former member held, a few dozen people. Read it once so
    # the chamber counts, the filters and the pages all describe the same rows.
    found = directory(
        db,
        now=now,
        type="legislators",
        service="former",
        query=q,
        limit=_ALL_FORMER,
        rows_only=True,
    )
    rows = sorted(
        (
            (row, period)
            for row in found["rows"]
            # A district can match an earlier term. Keep its own seat and dates.
            for period in (row["matching_periods"] or row["periods"])[:1]
            if party is None or party_code(period["party"]) == party
        ),
        key=lambda pair: (pair[0]["name"].casefold(), pair[0]["id"]),
    )
    chamber_counts = {
        name: sum(period["chamber"] == name for _, period in rows)
        for name in ("house", "senate")
    }
    rows = [pair for pair in rows if chamber is None or pair[1]["chamber"] == chamber]
    shown = rows[offset : offset + limit]
    counts = _bill_counts(db, [UUID(row["id"]) for row, _ in shown])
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
                    "party": party_code(period["party"]),
                    "photo_url": period["photo_url"],
                    "start_date": period["start_date"],
                    "end_date": period["end_date"],
                    # A district search can match an earlier term, whose end
                    # is not this person's last day of service.
                    "later_service": period != row["periods"][0],
                    "bill_count": counts.get(row["id"], 0),
                }
                for row, period in shown
            ],
            "total": len(rows),
            "chamber_counts": chamber_counts,
        }
    }
