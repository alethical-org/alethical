"""An older active-list observation cannot prove an appointment ended."""

from datetime import timedelta

from alethical.db import models
from alethical.tests import test_lobbying_api as fixtures

db = fixtures.db


def test_roster_observations_exclude_current_and_later_copies(client, db):
    earlier, _, _ = fixtures._pair(db)
    current, _, active = fixtures._pair(db)
    later, _, _ = fixtures._pair(db)
    earlier.fetch_completed_at -= timedelta(days=1)
    earlier.fetch_started_at = earlier.fetch_completed_at
    later.fetch_completed_at += timedelta(days=1)
    for snapshot in (earlier, later):
        db.add(
            models.LobbyistAssociation(
                snapshot_id=snapshot.id,
                registration_number="141",
                position=9000,
                principal_name="Prior example",
                entity_id=987654,
            )
        )
    db.get(models.LobbyingCurrentRelease, True).release_id = active.id
    db.commit()
    for url in ("principals/987654", "lobbyists/141"):
        data = fixtures._get(client, f"{url}/earlier-registrations")
        assert [(r["snapshot_id"], r["principal_name"]) for r in data["rows"]] == [
            (str(earlier.id), "Prior example")
        ]
        assert data["rows"][0]["source_url"] == earlier.source_url
        assert data["next_offset"] is None
    assert current.id != earlier.id
