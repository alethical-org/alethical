"""Citable individual payments from Money by race, within the selected race and filters."""

from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from alethical.api.services import election_finance_reads
from alethical.api.services.election_comparison_export import source_page_url
from alethical.api.services.finance_workspace_evidence import (
    MAX_SNAPSHOT_FINDINGS,
    bounded_findings,
)

BOARD = "Minnesota Campaign Finance and Public Disclosure Board"


class RacePayments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["race_payments"]
    election_key: str = Field(pattern=r"^mn-\d{4}-\d{2}-\d{2}-general$")
    race_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    candidate_id: str = Field(min_length=1, max_length=64, pattern=r"^[^\x00]+$")
    snapshot_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    spender_type: Literal["PCF", "PTU", "other"] | None = None
    direction: Literal["For", "Against", "unknown"] | None = None
    scope: Literal["attributed", "outside_reviewed_period"]


def _account_citations(account, result):
    citations = []
    for item in account["evidence"]:
        kind = item["kind"]
        source_type = (
            "election"
            if kind == "ballot"
            else "report"
            if kind in {"report_cover", "report_excerpt"}
            else "finance"
        )
        pins = (
            {"snapshot_id": result["snapshot_id"]}
            if source_type == "election"
            else {"collection_id": item.get("collection_id") or result["collection_id"]}
        )
        url = item.get("url")
        held = (
            item["sha256"] in result["election_source_hashes"]
            if source_type == "election"
            else item.get("source_state") == "available"
        )
        if held and all(pins.values()):
            url = source_page_url(
                item.get("source_election_key") or result["election_key"],
                item["sha256"],
                source_type,
                **pins,
            )
        locators = [f"Registration {account['registration_number']}"]
        if isinstance(item.get("locator"), str):
            locators.append(item["locator"])
        line = item.get("row_number") or item.get("source_row")
        if line:
            locators.append(f"Row {line}")
        if item.get("lines"):
            locators.append("Lines " + ", ".join(map(str, item["lines"])))
        citations.append(
            {
                "source": kind.replace("_", " ").capitalize(),
                "source_url": url,
                "source_version": item["sha256"],
                "locator": " · ".join(locators),
                "pdf_page": item.get("page"),
            }
        )
    return citations


def resolve(db, scope, version, ids):
    try:
        filters = RacePayments.model_validate(scope)
        numbers = None if ids is None else [int(key.rsplit(":", 1)[1]) for key in ids]
        if numbers and any(n < 1 or n > 2147483647 for n in numbers):
            raise ValueError
    except (ValidationError, ValueError, IndexError) as exc:
        raise HTTPException(422, "Choose a payment from this race") from exc
    result = election_finance_reads.outside_records(
        db,
        **filters.model_dump(exclude={"kind"}),
        version=version,
        offset=0,
        limit=MAX_SNAPSHOT_FINDINGS + 1,
        record_numbers=numbers,
        include_accounts=True,
    )
    source = result["payment_source"]
    findings = []
    requested = set(ids) if ids is not None else None
    for row in bounded_findings(result["rows"]):
        number = row["row_number"]
        key = f"independent:{source['snapshot_id']}:{number}"
        if requested is not None and key not in requested:
            continue
        fields = row["fields"]
        locator = f"Independent expenditure file · Record {number}"
        citation = {
            "source": BOARD,
            "source_url": source["source_url"],
            "original_url": source_page_url(
                result["election_key"],
                source["content_hash"],
                "outside",
                election_snapshot_id=result["snapshot_id"],
                version=result["payment_version"],
                release_id=result["payment_release_id"],
            ),
            "source_version": source["content_hash"],
            "retrieved_at": source["copied_at"],
            "locator": locator,
        }
        account = result["reviewed_accounts"][fields["Affected Cmte Reg Num"]]
        candidate = result["candidate_name"] or filters.candidate_id
        period = f"{account['period_start']} to {account['period_end']}"
        attribution = f"{candidate} · Registration {account['registration_number']} · Checked period {period}"
        match = (
            "Outside checked account dates; excluded from candidate totals"
            if row["resolution"] == "outside_checked_period"
            else "Within checked account dates"
        )
        account_citations = _account_citations(account, result)
        findings.append(
            {
                "id": key,
                "evidence_key": key,
                "kind": "payment",
                "title": f"{fields.get('Spender') or 'Spender not reported'} · Outside spending payment",
                "fields": fields,
                "citations": [citation, *account_citations],
                "qualifications": [attribution, match],
                "export_rows": {
                    "payment": [
                        {
                            "evidence_key": key,
                            "payer": fields.get("Spender"),
                            "payer_registration": fields.get("Spender Reg Num"),
                            "payee_as_filed": fields.get("Vendor name"),
                            "amount": fields.get("Amount"),
                            "purpose_as_filed": fields.get("Purpose"),
                            "scope_and_period": fields.get("Year"),
                            "match_basis": f"{attribution} · {match}",
                            "payment_date": fields.get("Date"),
                            "source": BOARD,
                            "source_link": source["source_url"],
                            "row_locator": locator,
                            "source_version": source["content_hash"],
                            "source_retrieved": source["copied_at"],
                        }
                    ]
                },
            }
        )
    return {
        "scope": scope,
        "source_version": result["version"],
        "findings": findings,
        "gaps": [],
    }
