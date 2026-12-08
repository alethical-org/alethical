"""Public record matches for the signed-in research dashboard."""

from urllib.parse import quote, urlencode

from sqlalchemy import or_, select, tuple_

from alethical.api.services import (
    campaign_finance_register,
    finance_people,
    finance_role_records,
)
from alethical.db import models as m

TYPES = {
    "candidate_committee": "Candidate committee",
    "political_committee_or_fund": "Committee or fund",
    "party_unit": "Party unit",
}
ROLES = {
    "donor_name": "Donor",
    "payee_name": "Vendor",
    "independent_payee_name": "Vendor",
    "principal": "Lobbying entity",
    "lobbyist": "Lobbyist",
    "legislator": "Legislator",
}


def lookup(db, query, money, limit):
    """Attach roles only through a held identifier or a record-level confirmation."""
    registered = {}
    printed = {}
    people = finance_people.directory(db, query=query, limit=limit, rows_only=True)
    candidates = people["rows"]
    identifiers = set()
    entries = []
    for row in candidates:
        kind = row["kind"]
        person_ids = row.get("person_links", [])
        if kind == "person":
            ref = ("public_person", row["id"])
        elif len(person_ids) == 1:
            ref = ("public_person", str(person_ids[0]["id"]))
        else:
            ref = (kind, row.get("slug") or row["id"])
        identifiers.add(ref)
        path = {
            "public_person": "/people/",
            "candidate": "/candidates/",
            "legislator": "/legislators/",
        }[ref[0]] + quote(str(ref[1]), safe="")
        role = {
            "person": "Person",
            "candidate": "Candidate",
            "legislator": "Legislator",
        }[kind]
        detail = " · ".join(
            str(x)
            for x in (row.get("office"), row.get("voting_area"), row.get("year"))
            if x
        )
        if kind == "legislator" and row.get("periods"):
            for period in row["periods"]:
                entries.append(
                    (
                        ref,
                        row["name"],
                        path,
                        "Person",
                        role,
                        " · ".join(
                            str(value)
                            for value in (
                                period["chamber"].title(),
                                period["district"],
                                period["session"],
                            )
                            if value
                        ),
                        period["source_url"],
                    )
                )
            continue
        entries.append(
            (
                ref,
                row["name"],
                path,
                "Person",
                role,
                detail,
                (row.get("source") or {}).get("url"),
            )
        )

    def card(bucket, key, name, path, kind, role=None, detail=None, source=None):
        item = bucket.setdefault(
            key, {"name": name, "path": path, "type": kind, "roles": []}
        )
        if role:
            fact = {"role": role, "detail": detail, "source": source}
            if fact not in item["roles"]:
                item["roles"].append(fact)
        return item

    number = query.removeprefix("#")
    if number.isascii() and number.isdigit():
        entry = campaign_finance_register.register_entry(db, number)
        if entry.state == "reported" and entry.name:
            item = card(
                registered,
                ("account", number),
                entry.name,
                "/money/committees/" + number,
                TYPES.get(entry.kind, "Account"),
            )
            item["registration"] = number
    for group in money["groups"]:
        for r in group["results"]:
            kind = r["kind"]
            name = r.get("name") or r.get("full_name") or ""
            if kind == "committee":
                number = str(r["registration_number"])
                account = card(
                    registered,
                    ("account", number),
                    name,
                    "/money/committees/" + quote(number, safe=""),
                    TYPES.get(r["filer_kind"], "Account"),
                )
                account["registration"] = number
            elif kind in {"principal", "lobbyist"}:
                number = str(
                    r["entity_id"] if kind == "principal" else r["registration_number"]
                )
                ref = (kind, number)
                identifiers.add(ref)
                url = (
                    "/lobbying/"
                    + ("principals/" if kind == "principal" else "lobbyists/")
                    + quote(number, safe="")
                )
                if kind == "principal" and not r.get("linkable", True):
                    url = "/research/lobbying?" + urlencode(
                        {
                            "tab": "registrations",
                            "subject_kind": "client",
                            "subject": number,
                        }
                    )
                role = ROLES[kind]
                entries.append(
                    (
                        ref,
                        name,
                        url,
                        "Organization" if kind == "principal" else "Person",
                        role,
                        str(r.get("latest_reported_year") or "") or None,
                        None,
                    )
                )
            elif kind == "payment_name" and r["role"] in {
                "contributor",
                "vendor",
                "independent_vendor",
            }:
                role = "donor" if r["role"] == "contributor" else "payee"
                path = "/money/names?" + urlencode({"q": name, "role": role})
                card(
                    printed,
                    (role, name),
                    name,
                    path,
                    "Identity unconfirmed",
                    "Donor name" if role == "donor" else "Payee name",
                )

    entity = m.IdentityEntity
    claim = m.IdentityConfirmation
    matched = select(entity.id).where(entity.name.icontains(query, autoescape=True))
    match_claim = claim.record_key.icontains(query, autoescape=True)
    if identifiers:
        match_claim = or_(
            match_claim, tuple_(claim.record_kind, claim.record_key).in_(identifiers)
        )
    matches = (
        select(entity)
        .where(
            entity.status == "active",
            or_(
                entity.id.in_(matched),
                entity.id.in_(select(claim.entity_id).where(claim.active, match_claim)),
            ),
        )
        .order_by(entity.name, entity.id)
        .limit(limit)
    )
    entities = db.scalars(matches).all()
    by_id = {}
    owners = {}
    for e in entities:
        path = ("/people/" if e.kind == "person" else "/organizations/") + str(e.id)
        by_id[e.id] = card(
            registered, ("identity", str(e.id)), e.name, path, e.kind.capitalize()
        )
    for c in (
        db.scalars(
            select(claim)
            .where(claim.active, claim.entity_id.in_(by_id))
            .order_by(claim.id)
        )
        if by_id
        else []
    ):
        ref = (c.record_kind, c.record_key)
        owners[ref] = c.entity_id
        role = ROLES.get(c.record_kind)
        if role:
            fact = {
                "role": role,
                "detail": c.evidence_locator or c.relation,
                "source": c.evidence_url,
            }
            if fact not in by_id[c.entity_id]["roles"]:
                by_id[c.entity_id]["roles"].append(fact)
    for ref, name, path, kind, role, detail, source in entries:
        owner = owners.get(ref)
        if owner:
            item = by_id[owner]
            card(
                registered,
                ("identity", str(owner)),
                item["name"],
                item["path"],
                kind,
                role,
                detail,
                source,
            )
        else:
            card(registered, ref, name, path, kind, role, detail, source)
    for row in finance_role_records.catalog()["appointments"]:
        if not finance_role_records.appointed(
            finance_role_records.RoleScope(q=query), row
        ):
            continue
        confirmed = finance_role_records.confirmed_person(row["person_id"])
        card(
            registered if confirmed else printed,
            ("officer", row["person_id"]),
            row["name_as_filed"],
            "/money/officers/" + quote(row["person_id"], safe=""),
            "Person" if confirmed else "Identity unconfirmed",
            row["role"],
            row["committee"] + " · " + row["period"],
            finance_role_records.citation(row["source"])["source_url"],
        )
    return {
        "confirmed": list(registered.values()),
        "printed": list(printed.values()),
        "partial": any(g["state"] == "unavailable" for g in money["groups"]),
        "more": any(g["has_more"] for g in money["groups"])
        or people["total"] > len(candidates)
        or len(entities) == limit,
    }
