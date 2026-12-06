"""Individual observations of an earlier Board roster; no implicit dates of termination."""

from sqlalchemy import exists, select
from sqlalchemy.orm import Session, aliased

from alethical.db import models as m


def observations(db: Session, ident: str, *, principal: bool, offset: int, limit: int):
    assoc, person = m.LobbyistAssociation, m.LobbyistRow
    snapshot, release, active = (
        m.LobbyistSnapshot,
        m.LobbyingRelease,
        m.LobbyingCurrentRelease,
    )
    active_roster = (
        select(release.lobbyist_snapshot_id)
        .join(active, active.release_id == release.id)
        .where(active.id.is_(True))
        .scalar_subquery()
    )
    current_snapshot, current_assoc = aliased(snapshot), aliased(assoc)
    active_date = (
        select(current_snapshot.fetch_completed_at)
        .where(current_snapshot.id == active_roster)
        .scalar_subquery()
    )
    still_listed = exists().where(
        current_assoc.snapshot_id == active_roster,
        current_assoc.registration_number == assoc.registration_number,
        current_assoc.entity_id == assoc.entity_id,
    )
    published = exists().where(release.lobbyist_snapshot_id == snapshot.id)
    rows = db.execute(
        select(
            snapshot.id,
            snapshot.fetch_completed_at,
            snapshot.source_url,
            assoc.entity_id,
            assoc.registration_number,
            assoc.principal_name,
            person.formatted_name,
            person.name,
        )
        .select_from(assoc)
        .join(
            person,
            (person.snapshot_id == assoc.snapshot_id)
            & (person.registration_number == assoc.registration_number),
        )
        .join(snapshot, snapshot.id == assoc.snapshot_id)
        .where(
            assoc.entity_id == int(ident)
            if principal
            else assoc.registration_number == ident,
            published,
            snapshot.fetch_completed_at < active_date,
            ~still_listed,
        )
        .distinct()
        .order_by(
            snapshot.fetch_completed_at.desc(),
            snapshot.id,
            assoc.registration_number,
            assoc.entity_id,
            assoc.principal_name,
            person.formatted_name,
            person.name,
        )
        .offset(offset)
        .limit(limit + 1)
    ).all()
    return {
        "rows": [
            {
                "snapshot_id": str(r.id),
                "copied_at": r.fetch_completed_at,
                "source_url": r.source_url,
                "entity_id": r.entity_id,
                "registration_number": r.registration_number,
                "principal_name": r.principal_name,
                "lobbyist_name": r.formatted_name or r.name,
            }
            for r in rows[:limit]
        ],
        "next_offset": offset + limit if len(rows) > limit else None,
    }
