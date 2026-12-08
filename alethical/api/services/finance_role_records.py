"""Source-backed office listings, documented affiliations and committee transfers."""

from functools import lru_cache
from datetime import date
from pathlib import Path
from typing import Literal
import json

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, select, or_

from alethical.api.services import committee_finance, investigation_documents
from alethical.api.services.finance_workspace_evidence import bounded_findings, digest
from alethical.db.models import CampaignFinanceExpenditureRow as Payment


class RoleScope(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Literal["role_records"] = "role_records"
    view: Literal["officers", "connections", "transfers", "caucus"] = "officers"
    q: str = Field("", max_length=200, pattern=r"^[^\x00]*$")
    person: str = Field("", max_length=200)
    committee: str = Field("", max_length=30)
    role: Literal["", "Chair", "Treasurer", "Deputy treasurer"] = ""
    jurisdiction: Literal["", "Minnesota", "Federal"] = ""
    relation: Literal["owned", "other"] = "owned"
    during: bool = True
    year: int | None = Field(None, ge=1900, le=2100)
    cutoff: date | None = None
    direction: Literal["received", "sent"] = "received"


@lru_cache(maxsize=1)
def catalog():
    return json.loads(
        (Path(__file__).resolve().parents[2] / "data/roles/officers.json").read_text()
    )


def confirmed_person(key):
    return key in catalog()["confirmed_person_ids"]


def citation(key):
    if ref := catalog()["document_sources"].get(key):
        return investigation_documents._citation(ref).model_dump()
    source, url, locator, retrieved, sha = catalog()["sources"][key]
    return {
        "source": source,
        "source_url": url,
        "locator": locator,
        "retrieved_at": retrieved,
        "source_version": "sha256:" + sha,
        "original_url": url,
    }


def officer_profile(person):
    appointments = catalog()["appointments"]
    first = next((row for row in appointments if row["person_id"] == person), None)
    if first is None:
        return None
    name = first["name_as_filed"]
    profile = {"name": name}
    evidence = catalog().get("person_evidence", {}).get(person)
    if evidence and confirmed_person(person):
        profile.update(
            identity_source=citation(evidence["source"]),
            giving=evidence["giving"],
            same_name=[
                {
                    "committee": row["committee"],
                    "role": row["role"],
                    "period": row["period"],
                    "source": citation(row["source"]),
                }
                for row in appointments
                if row["person_id"] != person
                and row["name_as_filed"].casefold() == name.casefold()
            ],
        )
    return profile


def documented_account(registration):
    row = catalog()["documented_accounts"].get(registration)
    if row is None:
        return None
    evidence = {**citation(row["source"]), "locator": row["locator"], "pdf_page": 1}
    return {
        "registration": registration,
        "name": row["name"],
        "type": row["type"],
        "jurisdiction": row["jurisdiction"],
        "year": row["year"],
        "citation": evidence,
    }


def fund_connection(registration):
    row = catalog()["fund_connections"].get(registration)
    if not row:
        return None
    appointment = next(
        a for a in catalog()["appointments"] if a["id"] == row["appointment"]
    )
    return {
        **{
            k: row[k]
            for k in ("registration", "fund", "principal_id", "principal", "heading")
        },
        "signer": appointment["name_as_filed"],
        "printed_role": appointment["role"] + ", " + appointment["committee"],
        "other_role": appointment["other_role_as_signed"],
        "date": appointment["observation_date"],
        "citation": citation(appointment["source"]),
        "council_records": [
            {
                "label": item["label"],
                "detail": item["detail"],
                "citation": citation(item["source"]),
            }
            for item in row["council_records"]
        ],
    }


def finding(key, kind, title, fields, citations, qualifications=()):
    return {
        "id": key,
        "evidence_key": key,
        "kind": kind,
        "title": title,
        "fields": fields,
        "citations": citations,
        "qualifications": list(qualifications),
        "export_rows": {},
    }


def appointed(s, row):
    if (
        s.committee
        and row["registration"] != s.committee
        or s.person
        and row["person_id"] != s.person
    ):
        return False
    if (
        s.jurisdiction
        and row["jurisdiction"] != s.jurisdiction
        or s.role
        and row["role"] != s.role
    ):
        return False
    terms = s.q.lstrip("#").casefold().split()
    haystack = " ".join(
        str(row[k] or "")
        for k in ("name_as_filed", "registration", "committee", "role", "period")
    ).casefold()
    if any(term not in haystack for term in terms):
        return False
    if (
        row["supported_start"]
        and s.year
        and not (
            row["supported_start"][:4]
            <= str(s.year)
            <= (row["supported_end"] or "9999")[:4]
        )
    ):
        return False
    return not (
        row["supported_start"]
        and s.cutoff
        and not (
            row["supported_start"]
            <= s.cutoff.isoformat()
            <= (row["supported_end"] or "9999")
        )
    )


def officers(s):
    source = catalog()
    if s.view == "connections":
        result = []
        if (
            s.relation == "other"
            and not s.during
            and not s.committee
            and s.jurisdiction in ("", "Federal")
            and s.year in (None, 2026)
            and s.role in ("", "Treasurer")
            and s.person in ("", "thomas-datwyler-gryder")
            and all(
                w in "thomas datwyler axcapital scott gryder for congress treasurer"
                for w in s.q.casefold().split()
            )
        ):
            result.append(
                finding(
                    "officer-affiliation:gryder-axcapital",
                    "officer_affiliation",
                    "Scott Gryder for Congress paid AxCapital",
                    {
                        "officer": "Thomas Datwyler",
                        "role": "Treasurer",
                        "company": "AxCapital",
                        "jurisdiction": "Federal",
                        "person_id": "thomas-datwyler-gryder",
                        "amount": "255.00",
                        "payment_date": "2026-08-07",
                        "purpose": "Compliance consulting",
                        "relationship": "Company leadership",
                        "company_role": "CEO",
                    },
                    [
                        citation(k)
                        for k in ("gryder", "gryder-disbursement", "axcapital")
                    ],
                    [
                        "The company identifies Thomas Datwyler as CEO. The evidence does not date that role to the payment or establish ownership."
                    ],
                )
            )
        gaps = (
            [
                "No dated ownership and service overlap has been established in these records"
            ]
            if s.relation == "owned"
            else ([] if result else ["No documented affiliation matches this scope"])
        )
    else:
        result = []
        for row in source["appointments"]:
            if appointed(s, row):
                fields = {
                    key: value
                    for key, value in row.items()
                    if key
                    not in (
                        "id",
                        "source",
                        "supported_start",
                        "supported_end",
                        "activity_start",
                        "activity_end",
                    )
                }
                fields["supported_start"] = row["supported_start"]
                fields["supported_end"] = row["supported_end"]
                fields["identity_confirmed"] = confirmed_person(row["person_id"])
                fields["service_status"] = (
                    "former"
                    if row["supported_end"]
                    else "current"
                    if row["supported_start"]
                    else "listed"
                )
                unknown = bool(s.year or s.cutoff) and not row["supported_start"]
                fields["date_basis"] = (
                    "Service dates unconfirmed" if unknown else row["period"]
                )
                result.append(
                    finding(
                        "appointment:" + row["id"],
                        "appointment",
                        row["name_as_filed"],
                        fields,
                        [citation(row["source"])],
                    )
                )
        gaps = [] if result else ["Officer information unavailable for this period"]
    versions = {
        key: citation(key)["source_version"] for key in source["document_sources"]
    }
    return result, gaps, digest([source, versions])


def unavailable_officers(scope):
    if scope.view != "officers" or scope.person or scope.jurisdiction == "Federal":
        return []
    missing = []
    for row in catalog()["unavailable_roles"]:
        roles = [r for r in row["roles"] if not scope.role or scope.role == r]
        words = scope.q.lstrip("#").casefold().split()
        label = " ".join([row["committee"], row["registration"], *roles]).casefold()
        if (
            not roles
            or (scope.committee and row["registration"] != scope.committee)
            or (scope.year and row["year"] != scope.year)
            or (scope.cutoff and scope.cutoff.year != row["year"])
            or any(w not in label for w in words)
        ):
            continue
        missing.append(
            {
                "committee": row["committee"],
                "registration": row["registration"],
                "roles": roles,
                "year": row["year"],
                "citation": citation(row["source"]),
            }
        )
    return missing


def transfers(db, s, ids, offset, limit):
    if not s.committee:
        raise HTTPException(422, "Choose a committee")
    release = committee_finance.current_release(db)
    if not release:
        return (
            [],
            0,
            ["No Board expenditure download is available for this scope"],
            "no-release",
        )
    file = release.expenditures
    stmt = select(Payment).where(
        Payment.snapshot_id == file.snapshot_id,
        Payment.type == "Contribution",
        Payment.affected_committee_reg_num.is_not(None),
        Payment.committee_reg_num.is_not(None),
        (
            Payment.committee_reg_num
            if s.direction == "sent"
            else Payment.affected_committee_reg_num
        )
        == s.committee,
    )
    if s.year:
        stmt = stmt.where(Payment.year == s.year)
    if s.cutoff:
        stmt = stmt.where(Payment.transaction_date <= s.cutoff)
    if s.q:
        name = (
            Payment.affected_committee_name
            if s.direction == "sent"
            else Payment.committee_name
        )
        reg = (
            Payment.affected_committee_reg_num
            if s.direction == "sent"
            else Payment.committee_reg_num
        )
        stmt = stmt.where(
            or_(name.icontains(s.q, autoescape=True), reg == s.q.lstrip("#"))
        )
    if ids is not None:
        prefix = f"transfer:{file.snapshot_id}:"
        if not all(
            i.startswith(prefix)
            and i[len(prefix) :].isascii()
            and i[len(prefix) :].isdecimal()
            and len(i[len(prefix) :]) <= 9
            for i in ids
        ):
            raise HTTPException(422, "Selected transfers do not belong to this source")
        stmt = stmt.where(Payment.row_number.in_([int(i[len(prefix) :]) for i in ids]))
    count = db.scalar(select(func.count()).select_from(stmt.subquery()))
    if limit is None:
        bounded_findings(range(count))
    rows = db.scalars(
        stmt.order_by(Payment.transaction_date.desc().nulls_last(), Payment.row_number)
        .offset(offset)
        .limit(limit)
    )
    findings = []
    for r in rows:
        key = f"transfer:{file.snapshot_id}:{r.row_number}"
        citations = [
            {
                "source": "Minnesota Campaign Finance Board",
                "source_url": file.source_url,
                "locator": f"Expenditure download, record {r.row_number}",
                "retrieved_at": file.copied_at.isoformat() if file.copied_at else None,
                "source_version": str(file.snapshot_id),
            }
        ]
        fields = {
            "payer": r.committee_name,
            "payer_registration": r.committee_reg_num,
            "recipient": r.affected_committee_name,
            "recipient_registration": r.affected_committee_reg_num,
            "reported_amount": str(r.amount) if r.amount is not None else None,
            "unpaid_amount": str(r.unpaid_amount)
            if r.unpaid_amount is not None
            else None,
            "payment_date": r.transaction_date.isoformat()
            if r.transaction_date
            else None,
            "filing_year": r.year,
            "transaction_type": r.type,
            "purpose": r.purpose,
            "in_kind": r.in_kind,
        }
        findings.append(
            finding(
                key,
                "transfer",
                r.committee_name
                if s.direction == "received"
                else r.affected_committee_name,
                fields,
                citations,
            )
        )
    return (
        findings,
        count,
        [
            "These are payer-reported transfers. A matching recipient filing has not been established for each row."
        ],
        str(file.snapshot_id),
    )


def read(db, s, version=None, ids=None, offset=0, limit=25):
    if s.view == "caucus":
        from alethical.api.services.finance_caucus_comparison import compare

        return compare(db, s, version, ids, offset, limit)
    if s.view == "transfers":
        findings, count, gaps, stamp = transfers(db, s, ids, offset, limit)
    else:
        findings, gaps, stamp = officers(s)
        if ids is not None:
            selected = set(ids)
            findings = [f for f in findings if f["id"] in selected]
        count = len(findings)
        findings = findings[offset : None if limit is None else offset + limit]
    if version is not None and stamp != version:
        raise HTTPException(409, "The source changed. Open these records again")
    if ids is not None and set(ids) != {f["id"] for f in findings}:
        raise HTTPException(422, "A selected finding is outside this scope")
    return {
        **(
            {
                "documented_account": documented_account(s.committee),
                "fund_connection": fund_connection(s.committee),
            }
            if s.view == "officers" and s.committee
            else {}
        ),
        **(
            {"unavailable_officers": unavailable_officers(s)}
            if s.view == "officers"
            else {}
        ),
        **(
            {"person_profile": officer_profile(s.person)}
            if s.view == "officers" and s.person
            else {}
        ),
        "scope": s.model_dump(mode="json"),
        "source_version": stamp,
        "findings": findings,
        "gaps": gaps,
        "total": count,
    }


def resolve_findings(db, scope, source_version, ids=None):
    try:
        spec = RoleScope.model_validate(scope)
    except ValidationError as err:
        raise HTTPException(422, "Invalid role or transfer scope") from err
    return read(db, spec, source_version, ids, limit=None)
