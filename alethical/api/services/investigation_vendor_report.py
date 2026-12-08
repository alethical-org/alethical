"""Freeze a verified vendor total, its match decisions and its distinct Board payments."""

from itertools import batched
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select

from alethical.api.services import committee_finance, finance_investigations as answers
from alethical.api.services import investigation_vendors as vendors
from alethical.api.services.finance_workspace_evidence import bounded_findings


class Scope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["vendor_combined"]
    term: str = Field(min_length=1, max_length=200, pattern=r"^[^\x00]+$")
    entity: UUID
    year: int | None = Field(default=None, ge=1900, le=2200)


def comparison(db, scope, version):
    try:
        spec = Scope.model_validate(scope)
    except ValidationError as exc:
        raise HTTPException(
            422, "Choose a filed name, verified business and period"
        ) from exc
    result = vendors.compare(db, name=spec.term, year=spec.year, version=version)
    group = next((g for g in result["verified"] if g["id"] == str(spec.entity)), None)
    if version is not None and group is None:
        raise HTTPException(
            422, "This business has no confirmed payments for the filed name and period"
        )
    return spec, result, group


def pages(db, spec, result, group, ids=None):
    if not group:
        if ids:
            raise HTTPException(
                422, "This selection is outside the verified comparison"
            )
        return
    records = {n: e for e in group["evidence"] for n in e["row_numbers"]}
    release = committee_finance.current_release(db)
    payment_ids = {f"{result['snapshot']}:{n}": n for n in records}
    chosen = set(ids) if ids is not None else None
    key = group["finding_id"]
    if chosen is not None and chosen - {key} - payment_ids.keys():
        raise HTTPException(422, "This selection is outside the verified comparison")
    if chosen is None or key in chosen:
        yield [
            {
                "id": key,
                "evidence_key": f"{key}:{result['version']}",
                "kind": "vendor_comparison",
                "title": "Verified combined · " + group["name"],
                "fields": {
                    "amount": group["amount"],
                    "distinct_payments": len(records),
                    "filed_spellings": ", ".join(
                        sorted({e["name"] for e in group["evidence"]})
                    ),
                    "period": str(spec.year) if spec.year else "All held filing years",
                },
                "citations": [
                    {
                        "source": "Minnesota Campaign Finance Board expenditure download",
                        "source_url": e["source"],
                        "source_version": e["source_version"],
                        "locator": "Match evidence, record " + str(e["locator"]),
                    }
                    for e in group["evidence"]
                ],
                "qualifications": [
                    f"“{e['name']}” · {e['basis']} · Filed wording: “{e['quote']}”"
                    for e in group["evidence"]
                ],
            }
        ]
    numbers = sorted(
        n for ident, n in payment_ids.items() if chosen is None or ident in chosen
    )
    for batch in batched(numbers, 250):
        rows = db.scalars(
            select(answers.Expense)
            .where(
                answers.Expense.snapshot_id == release.expenditures.snapshot_id,
                answers.Expense.row_number.in_(batch),
            )
            .order_by(answers.Expense.row_number)
        ).all()
        if len(rows) != len(batch):
            raise HTTPException(409, "Some confirmed payment rows are unavailable")
        findings = []
        for row in rows:
            finding = answers._finding(
                row,
                release,
                answers.Scope(kind="payee", term=row.vendor_name, year=spec.year),
            )
            finding["export_rows"]["payment"][0]["match_basis"] = records[
                row.row_number
            ]["basis"]
            findings.append(finding)
        yield findings


def resolve(db, scope, version, ids):
    spec, result, group = comparison(db, scope, version)
    findings = []
    for page in pages(db, spec, result, group, ids):
        findings.extend(page)
        bounded_findings(findings)
    return {
        "scope": spec.model_dump(mode="json"),
        "source_version": result["version"],
        "findings": findings,
        "gaps": [],
    }
