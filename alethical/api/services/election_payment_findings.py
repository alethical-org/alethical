"""Citable individual payments from Money by race, within the selected race and filters."""

from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from alethical.api.services import election_finance_reads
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
            "source_version": source["content_hash"],
            "retrieved_at": source["copied_at"],
            "locator": locator,
        }
        findings.append(
            {
                "id": key,
                "evidence_key": key,
                "kind": "payment",
                "title": f"{fields.get('Spender') or 'Spender not reported'} · Outside spending payment",
                "fields": fields,
                "citations": [citation],
                "qualifications": [
                    "Outside checked account dates; excluded from candidate totals"
                ]
                if row["resolution"] == "outside_checked_period"
                else [],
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
                            "match_basis": row["resolution"].replace("_", " "),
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
