"""Names on public Minnesota rosters are search terms, never proof of service."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from alethical.db.models import Jurisdiction, Legislator, LegislatorServicePeriod

# The 94th service records and the 95th preview (including its separate
# departure notice). Keep both spellings after the preview is retired.
_NAMES: dict[str, list[str]] = json.loads(
    (
        Path(__file__).resolve().parents[1] / "data/legislator_search_names.json"
    ).read_text(encoding="utf-8")
)


class Profile(NamedTuple):
    id: UUID
    slug: str
    name: str


# Match only a held Minnesota service record, never a name, district or
# bill-author placeholder. Keep the Library destination for ambiguous IDs.
_OFFICIAL_PROFILE = re.compile(
    r"https?://(?:www\.house\.mn\.gov/members/profile/|"
    r"www\.house\.leg\.state\.mn\.us/members/members\.asp\?id=|"
    r"www\.senate\.leg\.state\.mn\.us/members/member_bio\.php\?leg_id=|"
    r"www\.senate\.mn/members/member_bio\.html\?leg_id=|"
    r"www\.lrl\.mn\.gov/legdb/fulldetail\?id=)(\d+)",
    re.I,
)


def official_profiles(db: Session) -> dict[str, Profile]:
    return profiles_and_numbers(db)[0]


def profiles_and_numbers(db: Session) -> tuple[dict[str, Profile], set[str]]:
    """Each settled profile, and every state number on file including unsettled ones."""
    profiles: dict[str, set[Profile]] = defaultdict(set)
    ids: dict[UUID, set[str]] = defaultdict(set)
    for url, id_, slug, name in db.execute(
        select(
            LegislatorServicePeriod.profile_url,
            Legislator.id,
            Legislator.slug,
            Legislator.full_name,
        )
        .join(Legislator, Legislator.id == LegislatorServicePeriod.legislator_id)
        .join(Jurisdiction, Jurisdiction.id == Legislator.jurisdiction_id)
        .where(Jurisdiction.slug == "minnesota")
        .distinct()
    ):
        if match := _OFFICIAL_PROFILE.fullmatch(url or ""):
            profiles[match[1]].add(Profile(id_, slug, name))
            ids[id_].add(match[1])
    # Neither a shared state ID nor conflicting IDs on a profile can lend a name.
    settled = {
        key: p
        for key, rows in profiles.items()
        if len(rows) == 1
        for p in rows
        if len(ids[p.id]) == 1
    }
    return settled, set(profiles)


def search_names(db: Session) -> dict[UUID, list[str]]:
    return {
        profile.id: [name for name in _NAMES[number] if name != profile.name]
        for number, profile in official_profiles(db).items()
        if number in _NAMES
    }


def matching_ids(query: str, names: dict[UUID, list[str]]) -> list[UUID]:
    # Keep the words together on one recorded name, in either name order.
    words = re.findall(r"[^\s,\-]+", query.casefold())
    if not words:
        return []
    return [
        id_
        for id_, variants in names.items()
        if any(all(word in name.casefold() for word in words) for name in variants)
    ]
