"""Display groups for held officer listings. Never use these keys as person IDs for identity matching."""

from collections import defaultdict
from hashlib import sha256
import json
import re


GROUP_PREFIX = "officer-listing-"
_SUFFIX = re.compile(r"(?:jr|sr|ii|iii|iv|v)\.?", re.I)


def written_name(name):
    """Reverse only an explicit surname, given-name list, without discarding name parts."""
    if name.count(",") == 1:
        last, first = (part.strip() for part in name.split(","))
        if last and first and not _SUFFIX.fullmatch(first):
            return first + " " + last
    return name


def name_key(name):
    return " ".join(written_name(name).casefold().replace(".", " ").split())


def search_tokens(text):
    return text.casefold().replace(",", " ").replace(".", " ").split()


def evidence_year(row):
    if row.get("listing_year"):
        return row["listing_year"]
    if row.get("observation_date"):
        return int(row["observation_date"][:4])
    years = re.findall(r"\b(?:19|20)\d{2}\b", row["period"])
    return int(years[0]) if len(years) == 1 else None


def source_record(row):
    return {
        "id": "appointment:" + row["id"],
        "name": row["name_as_filed"],
        "period": row["period"],
        "citations": row["citations"],
    }


def source_records(row):
    return row.get("_officer_records") or [source_record(row)]


def pack_records(records):
    """Deduplicate only fully identical citation objects. URLs can share pages or change versions."""
    citations = []
    seen = set()
    for part in records:
        for c in part["citations"]:
            key = tuple(sorted(c.items()))
            if key not in seen:
                citations.append(c)
                seen.add(key)
    return citations


def make_groups(rows, confirmed, order):
    singles = []
    groups = defaultdict(list)
    for row in rows:
        year = evidence_year(row)
        name = name_key(row["name_as_filed"])
        if (
            not row["registration"]
            or not year
            or not name
            or confirmed(row["person_id"])
            or row.get("supported_start")
            or row.get("supported_end")
        ):
            # A hand-checked row without dates stays under every year: never give it
            # a listing year here.
            singles.append(row)
            continue
        groups[
            (row["jurisdiction"], row["registration"], row["role"], year, name)
        ].append(row)
    for key, members in groups.items():
        # Stable across refreshes, changes in source order, or gaining another filing.
        gid = (
            GROUP_PREFIX
            + sha256(json.dumps(key, ensure_ascii=False).encode()).hexdigest()
        )
        members.sort(key=lambda r: (not r["id"].startswith("board-page-"), r["id"]))
        primary = members[0]
        parts = [p for member in members for p in source_records(member)]
        observation = max(
            (r.get("observation_date") or "" for r in members), default=""
        )
        # A card groups a written name for one registration, role and observation
        # year. Its latest observed day is never an appointment start or end.
        result = {
            **primary,
            "id": gid,
            "person_id": gid,
            "name_as_filed": (
                primary["name_as_filed"]
                if primary["id"].startswith("board-page-")
                else written_name(primary["name_as_filed"])
            ),
            # Only official listings belong to 1 year; a group holding a hand-checked
            # appointment without dates stays under every year, as that appointment does.
            "listing_year": key[3]
            if all(m.get("listing_year") for m in members)
            else None,
            "observation_date": observation or None,
            "period": (
                f"Listed in {key[3]} · service dates unconfirmed"
                if len(parts) > 1
                else primary["period"]
            ),
            "_officer_records": parts,
            "citations": pack_records(parts),
        }
        if len(parts) > 1:
            # The primary member's kind and count describe that source alone.
            for field in ("record", "records"):
                result.pop(field, None)
        singles.append(result)
    return sorted(singles, key=order)
