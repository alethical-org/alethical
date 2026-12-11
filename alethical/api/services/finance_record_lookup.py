"""Public record matches for the signed-in research dashboard."""

from functools import lru_cache
from urllib.parse import quote, urlencode

from fastapi import HTTPException
from sqlalchemy import or_, select, tuple_

from alethical.api.services import (
    campaign_finance_register,
    dashboard_lobby_outside,
    finance_filing_flow,
    finance_pcr_accounts,
    finance_people,
    finance_role_records,
    investigation_documents,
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


@lru_cache(maxsize=1)
def _chamber_records():
    """The source-supported bridge used on the Chamber's profile and filing chart."""
    flow = finance_filing_flow.read(ids=["contribution"])
    payment = flow["findings"][0]
    facts = payment["fields"]
    path = facts["from_path"]
    number = path.rsplit("/", 1)[-1]
    registration = dashboard_lobby_outside.registration_evidence()[0]
    filed = {
        row["organization"]
        for records in registration["registrations"].values()
        for row in records
        if row["organization_id"] == number
    }
    names = [facts["from_name"], *sorted(filed - {facts["from_name"]})]
    proof = payment["citations"][0]
    original = (
        "/research/documents/"
        + quote(proof["document_id"], safe="")
        + "?"
        + urlencode({"page": proof["pdf_page"], "version": proof["source_version"]})
    )
    roles = []
    if filed:
        roles.append(
            (
                "Lobbying entity",
                " · ".join(sorted(filed)) + " · State entity ID " + number,
                registration["viewer"],
            )
        )
    roles.append(
        ("Donor", facts["to_name"] + " · " + facts["period_end"][:4], original)
    )
    case = investigation_documents.lookup_document_case("hf5-chamber")
    if case:
        for item in case.findings:
            if item.fields.get("party") == names[0] and item.citations:
                roles.append(
                    (
                        "Bill position",
                        str(item.fields["stance"]) + " · " + str(item.fields["date"]),
                        item.citations[0].source_url,
                    )
                )
    return names, number, path, roles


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

    # Keep the narrow documented name bridge ahead of fuzzy money suggestions.
    preferred = []
    words = query.casefold().replace(",", " ").split()
    chamber_query = any(
        len(word) >= 3 and ("chamber".startswith(word) or "commerce".startswith(word))
        for word in words
    )
    incomplete = False
    if chamber_query:
        try:
            names, number, path, documented_roles = _chamber_records()
        except HTTPException:
            # A source change can disable the checked bridge without hiding other matches.
            incomplete = True
            names = []
        if any(all(word in name.casefold() for word in words) for name in names):
            ref = ("principal", number)
            identifiers.add(ref)
            entries = [e for e in entries if e[0] != ref]
            for role, detail, source in documented_roles:
                entries.append(
                    (ref, names[0], path, "Organization", role, detail, source)
                )
            preferred.append(ref)
    for registration in finance_role_records.catalog()["documented_accounts"]:
        account = finance_role_records.documented_account(registration)
        if query.lstrip("#") != registration and not (
            words and all(word in account["name"].casefold() for word in words)
        ):
            continue
        key = ("account", registration)
        if key not in registered:
            listed = campaign_finance_register.register_entry(db, registration)
            title = (
                listed.name
                if listed.state == "reported" and listed.name
                else account["name"]
            )
            item = card(
                registered,
                key,
                title,
                "/money/committees/" + registration,
                account["type"],
            )
            item["registration"] = registration
        card(
            registered,
            key,
            account["name"],
            "/money/committees/" + registration,
            account["type"],
            "Committee",
            account["jurisdiction"] + " · " + str(account["year"]),
            account["citation"]["source_url"],
        )
        if query.removeprefix("#") == registration or account[
            "name"
        ].casefold().startswith(query.casefold()):
            preferred.append(key)
    for registration in sorted(set(finance_pcr_accounts.DEMUTH.values())):
        name = finance_pcr_accounts.documented_account_name(registration)
        if not name:
            continue
        key = ("account", registration)
        exact_id = query.removeprefix("#") == registration
        matched_name = words and all(w in name.casefold() for w in words)
        if key not in registered and not (exact_id or matched_name):
            continue
        listed = campaign_finance_register.register_entry(db, registration)
        path = "/money/committees/" + registration
        item = card(
            registered,
            key,
            name,
            path,
            "Candidate committee",
            "Public subsidy agreement",
            name,
            finance_pcr_accounts.AGREEMENTS + registration + "/",
        )
        item.update(name=name, registration=registration)
        if listed.state == "reported" and listed.name and listed.name != name:
            card(
                registered,
                key,
                name,
                path,
                "Candidate committee",
                "Board register",
                listed.name,
                "https://cfb.mn.gov/reports-and-data/viewers/campaign-finance/candidates/"
                + registration
                + "/",
            )
        if exact_id or matched_name and any(t in {"lisa", "demuth"} for t in words):
            preferred.append(key)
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
    preferred = [
        ("identity", str(owners[key])) if key in owners else key for key in preferred
    ]
    listed = 0
    officers_more = False
    officer_scope = finance_role_records.RoleScope(q=query, grouped=True)
    for row in finance_role_records.display_appointments(db):
        if not finance_role_records.appointed(officer_scope, row):
            continue
        # Official listings can name hundreds of people for a common surname. The
        # officer directory holds all of them; search shows the first page.
        if "source" not in row:
            listed += 1
            if listed > limit:
                officers_more = True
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
            row["citations"][0]["source_url"],
        )
    return {
        "confirmed": [registered[k] for k in preferred if k in registered]
        + [item for k, item in registered.items() if k not in preferred],
        "printed": list(printed.values()),
        "partial": incomplete
        or any(g["state"] == "unavailable" for g in money["groups"]),
        "more": officers_more
        or any(g["has_more"] for g in money["groups"])
        or people["total"] > len(candidates)
        or len(entities) == limit,
    }
