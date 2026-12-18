"""Snapshot the sources shown for an advertising expense, in-kind gift, or station buy."""

from typing import Annotated, Literal
from urllib.parse import quote, urlencode

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from alethical.api.services import finance_advertising, investigation_documents
from alethical.api.services.finance_workspace_evidence import (
    MAX_SNAPSHOT_FINDINGS,
    bounded_findings,
    digest,
)


class AdvertisingScope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["advertising"]
    registration: str = Field(min_length=1, max_length=20, pattern=r"^[^\x00]+$")
    year: Annotated[int, Field(ge=1900, le=2200)] | Literal["all"]
    group: Literal["committee", "independent", "about", "gifts", "orders"]


def _station_buy(case):
    relation = next(r for r in case.relations if r.relation == "bills_against_order")
    by_id = {finding.id: finding for finding in case.findings}
    invoice, order = by_id[relation.subject], by_id[relation.object]
    number = order.fields["order_number"]
    key = f"station-buy:kstp:{number}"
    return {
        "id": key,
        "evidence_key": key,
        "title": f"KSTP-TV order {number} · Invoice {invoice.fields['invoice_number']}",
        "kind": "station",
        "fields": {
            **order.fields,
            **invoice.fields,
            "match_basis": "Same campaign and agency",
        },
        "citations": [c.model_dump() for f in (order, invoice) for c in f.citations],
        "qualifications": [
            *relation.basis,
            *order.qualifications,
            *invoice.qualifications,
            "No specific campaign payment has been linked to this station buy",
        ],
    }


def documents_for(registration, year, group):
    findings = []
    if registration == "19287" and year == 2026:
        case = investigation_documents.lookup_document_case("kstp-511377")
        if group == "orders":
            findings = [
                _station_buy(case),
                _station_buy(
                    investigation_documents.lookup_document_case("kstp-airtime")
                ),
            ]
        else:
            gift = next(
                f for f in case.findings if f.id == "demuth-party-tv-in-kind-sep29"
            )
            findings = [gift.model_dump(mode="json")]
    return {
        "scope": {
            "kind": "advertising",
            "registration": registration,
            "year": year,
            "group": group,
        },
        "source_version": digest(findings),
        "findings": findings,
        "gaps": [],
    }


def _expense(row, source, scope):
    prefix = "" if scope.group == "committee" else "independent:"
    key = f"{prefix}{source['snapshot']}:{row['number']}"
    citation = {
        "source": "Minnesota Campaign Finance and Public Disclosure Board",
        "source_url": source["source_url"],
        "locator": row["locator"],
        "source_version": source["snapshot"],
        "retrieved_at": source["copied_at"],
    }
    citations = [citation]
    if row["citation"]:
        citations.append(row["citation"])
    qualification = "No station invoice linked to this expense"
    if invoice := row.get("invoice"):
        search = {"version": invoice["version"]}
        if invoice["page"]:
            search["page"] = str(invoice["page"])
        url = (
            "/media-buys/files/"
            + quote(invoice["key"], safe="")
            + "?"
            + urlencode(search)
        )
        citations.append(
            {
                "source": "Linked station invoice",
                "source_url": url,
                "source_version": invoice["version"],
                "locator": f"Page {invoice['page']}"
                if invoice["page"]
                else "Station file",
            }
        )
        qualification = "Confirmed payment match"
    elif clue := row.get("payment_clue"):
        citations.append(clue["citation"])
        qualification = (
            f"Possible payment match · The filed purpose names “{clue['reference']}”"
        )
    row = {**row, "date": str(row["date"]) if row["date"] else None}
    fields = {
        key: value
        for key, value in row.items()
        if key
        in {
            "payer",
            "payee",
            "registration",
            "affected",
            "affected_registration",
            "amount",
            "unpaid",
            "purpose",
            "position",
            "date",
            "in_kind",
        }
    }
    return {
        "id": key,
        "evidence_key": key,
        "kind": "payment",
        "title": f"{row['payee'] or 'Payee not listed'} · {row['locator']}",
        "fields": fields,
        "qualifications": [qualification],
        "citations": citations,
        "export_rows": {
            "payment": [
                {
                    "evidence_key": key,
                    "payer": row["payer"],
                    "payer_registration": row["registration"],
                    "payee_as_filed": row["payee"],
                    "amount": row["amount"],
                    "payment_date": row["date"],
                    "purpose_as_filed": row["purpose"],
                    "scope_and_period": str(row["year"])
                    if row["year"]
                    else "Filing year unavailable",
                    "match_basis": qualification,
                    "source": citation["source"],
                    "source_link": source["source_url"],
                    "row_locator": row["locator"],
                    "source_version": source["snapshot"],
                    "source_retrieved": source["copied_at"],
                }
            ]
        },
    }


def resolve(db, scope, version, ids):
    try:
        spec = AdvertisingScope.model_validate(scope)
    except ValidationError as exc:
        raise HTTPException(422, "Choose findings from this advertising list") from exc
    wanted = set(ids) if ids is not None else None
    if spec.group in {"orders", "gifts"}:
        if spec.year == "all":
            raise HTTPException(422, "Choose a filing year for this document")
        result = documents_for(spec.registration, spec.year, spec.group)
        if version and version != result["source_version"]:
            raise HTTPException(
                409, "The sources changed. Open the advertising records again"
            )
        if wanted is not None:
            result["findings"] = [f for f in result["findings"] if f["id"] in wanted]
        return result
    try:
        numbers = (
            None if wanted is None else [int(key.rsplit(":", 1)[1]) for key in wanted]
        )
        if numbers and any(n < 1 or n > 2147483647 for n in numbers):
            raise ValueError
    except (ValueError, IndexError) as exc:
        raise HTTPException(422, "Choose a payment from this advertising list") from exc
    page = finance_advertising.advertising(
        db,
        registration=spec.registration,
        year=None if spec.year == "all" else spec.year,
        all_years=spec.year == "all",
        direction=spec.group,
        offset=0,
        limit=MAX_SNAPSHOT_FINDINGS + 1,
        version=version,
        originals=True,
        numbers=numbers,
    )
    findings = [
        _expense(row, page["file"], spec) for row in bounded_findings(page["rows"])
    ]
    return {
        "scope": scope,
        "source_version": page["version"],
        "gaps": [],
        "findings": [f for f in findings if wanted is None or f["id"] in wanted],
    }
