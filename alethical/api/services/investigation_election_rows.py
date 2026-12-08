"""Reader links for candidacies on one page of published election returns."""

from collections import defaultdict
from datetime import datetime
from hashlib import sha256
from urllib.parse import quote
from zoneinfo import ZoneInfo

from sqlalchemy import select, tuple_

from alethical.api.services import candidate_legislators, election_analytics
from alethical.api.services.election_source_io import outcome_map
from alethical.db import models as m
from alethical.pipeline.campaign_finance_filings import live_filings_snapshot


def _filing_key(candidate):
    # Historical candidacies use the SHA-256 of the original SOS catalogue identity.
    # A matching display name, office, or registration alone is insufficient.
    stable = candidate.get("candidate_stable_id")
    if stable and not candidate.get("is_write_in_aggregate"):
        return sha256(stable.encode()).hexdigest()
    return None


def _race_records(db, rows):
    keys = [(r["_snapshot"], r["_race_id"]) for r in rows]
    return {
        (r.snapshot_id, r.id): r
        for r in db.scalars(
            select(m.ElectionComparisonRace).where(
                tuple_(
                    m.ElectionComparisonRace.snapshot_id, m.ElectionComparisonRace.id
                ).in_(keys)
            )
        )
    }


def selected_candidates(db, rows, findings, wanted, *, results):
    """Expand only explicit, source-version-pinned ballot selections. Old race IDs stay valid."""
    races = _race_records(db, rows)
    records = []
    for row, race in zip(rows, findings, strict=True):
        if race["id"] in wanted:
            records.append(race)
        ballot = races[row["_snapshot"], row["_race_id"]].payload["candidates"]
        for index, candidate in enumerate(ballot):
            suffix = f":candidate:{index}"
            key = race["id"] + suffix
            if key not in wanted:
                continue
            fields = {
                k: v
                for k, v in race["fields"].items()
                if k not in {"candidate_names", "reported_votes"}
            }
            fields.update(
                race=race["title"],
                candidate=candidate["name"],
                party=candidate.get("party"),
            )
            if results:
                fields["votes"] = candidate.get("votes")
            citation = race["citations"][0]
            record = dict(
                id=key,
                evidence_key=race["evidence_key"] + suffix,
                kind=race["kind"],
                title=f"{candidate['name']} · {race['title']}",
                fields=fields,
                citations=[
                    dict(
                        citation, locator=f"{citation['locator']} · {candidate['name']}"
                    )
                ],
                qualifications=race["qualifications"],
                export_rows={},
            )
            records.append(record)
    return records


def add_candidates(db, rows, findings, *, results):
    races = _race_records(db, rows)
    groups = defaultdict(list)
    for r in rows:
        key = (r["_snapshot"], r["_race_id"])
        groups[(r["election"], r["_snapshot"])].append(races[key])

    account_names = {}
    accounts = {}
    outcomes = {}
    if results:
        for (_, snapshot), group in groups.items():
            checked = outcome_map(
                db, snapshot_id=snapshot, race_ids=[r.id for r in group]
            )
            outcomes.update(
                {(snapshot, race_id): facts for race_id, facts in checked.items()}
            )
    else:
        for (election, snapshot), group in groups.items():
            matches, _ = election_analytics._bulk_accounts(
                db, election, group, page_only=True
            )
            accounts.update({(snapshot, *key): info for key, info in matches.items()})
        numbers = {
            a["registration_number"]
            for decision in accounts.values()
            for a in decision["accounts"]
        }
        register = live_filings_snapshot(db) if numbers else None
        if register:
            filer = m.CampaignFinanceFiler
            account_names = dict(
                db.execute(
                    select(filer.registration_number, filer.name).where(
                        filer.snapshot_id == register.id,
                        filer.registration_number.in_(numbers),
                    )
                ).all()
            )

    ids = {
        key
        for race in races.values()
        for c in race.payload["candidates"]
        if (key := _filing_key(c))
    }
    files = (
        {
            row.id: row
            for row in db.scalars(
                select(m.CandidateRecord).where(m.CandidateRecord.id.in_(ids))
            )
        }
        if ids
        else {}
    )
    today = datetime.now(ZoneInfo("America/Chicago")).date()
    for source, finding in zip(rows, findings, strict=True):
        race_key = (source["_snapshot"], source["_race_id"])
        race = races[race_key]
        candidates = []
        for index, filed in enumerate(race.payload["candidates"]):
            cid = filed.get("candidate_id")
            entry = {
                "selection_id": f"{finding['id']}:candidate:{index}",
                "name": filed["name"],
                "party": filed.get("party"),
                "write_in": bool(filed.get("is_write_in_aggregate")),
            }
            profile = files.get(_filing_key(filed))
            if (
                profile
                and profile.election_date == source["election_date"]
                and profile.public_payload.get("candidate", {}).get("id") == profile.id
                and profile.public_payload["candidate"].get("name") == filed["name"]
            ):
                entry["path"] = "/candidates/" + profile.id
                if not results:
                    member = candidate_legislators.confirmed_legislator(
                        db, profile.public_payload, today=today
                    )
                    if member:
                        entry["service"] = "/legislators/" + quote(
                            member["slug"], safe=""
                        )
            if results:
                entry["votes"] = filed.get("votes")
                outcome = outcomes.get(race_key, {}).get("candidates", {}).get(cid, {})
                evidence = outcome.get("evidence", [])
                official = next((e["url"] for e in evidence if e.get("url")), None)
                certified = official and outcome.get("outcome_status") == "certified"
                entry["outcome"] = outcome.get("outcome") if certified else None
                if entry["outcome"]:
                    entry["outcome_source"] = official
            else:
                match = accounts.get((*race_key, cid), {})
                entry["accounts"] = [
                    {
                        "name": account_names.get(number, f"Account #{number}"),
                        "path": "/money/committees/" + quote(number, safe=""),
                    }
                    for account in match.get("accounts", [])
                    if (number := account["registration_number"])
                ]
                if any(
                    gap["state"] == "sources_unavailable"
                    for gap in match.get("gaps", [])
                ):
                    entry["account_evidence_unavailable"] = True
            candidates.append(entry)
        finding["candidates"] = candidates
