"""Keep the exact source rows shown in Payments under this name."""

from uuid import UUID
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select

from alethical.api.services import (
    committee_finance,
    finance_payments_under_name as names,
    identity_confirmations as identities,
    investigation_documents,
)
from alethical.api.services.finance_workspace_evidence import (
    MAX_SNAPSHOT_FINDINGS,
    bounded_findings,
)
from alethical.pipeline.campaign_finance import SPEC_BY_DATASET
from alethical.pipeline.campaign_finance_reader import ReleaseNoLongerHeld


class PrintedPayments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["printed_payments"]
    role: names.Role
    name: str = Field(min_length=1, max_length=200, pattern=r"^[^\x00]+$")
    year: int | None = Field(default=None, ge=2015, le=2100)
    filer: str | None = Field(
        default=None, min_length=1, max_length=80, pattern=r"^[^\x00]+$"
    )


def resolve(db, scope, version, ids):
    try:
        selected = PrintedPayments.model_validate(scope)
        expected = UUID(version) if version else None
        numbers = (
            [int(key.rsplit(":", 1)[1]) for key in ids] if ids is not None else None
        )
        if numbers and any(number < 1 or number > 2147483647 for number in numbers):
            raise ValueError
    except (ValidationError, ValueError, IndexError) as exc:
        raise HTTPException(422, "Choose a payment from this list") from exc
    try:
        release = committee_finance.current_release(db)
    except ReleaseNoLongerHeld:
        release = None
    if release is None or (expected is not None and release.id != expected):
        raise HTTPException(409, "The source changed. Review the results again.")
    printed = identities._PRINTED[names.ROLES[selected.role][2]]
    model = printed.model
    source = release.file_for(printed.dataset)
    snapshot = str(source.snapshot_id)
    column = SPEC_BY_DATASET[printed.dataset].filer_attribute
    query = select(model, names._excerpt(printed)).where(
        model.snapshot_id == source.snapshot_id, printed.name == selected.name
    )
    if selected.year is not None:
        query = query.where(model.year == selected.year)
    if selected.filer is not None:
        query = query.where(getattr(model, column) == selected.filer)
    if numbers is not None:
        query = query.where(model.row_number.in_(numbers))
    rows = db.execute(
        query.order_by(model.row_number).limit(MAX_SNAPSHOT_FINDINGS + 1)
    ).all()
    requested = set(ids) if ids is not None else None
    findings = []
    copied = release.copied_at(printed.dataset)
    for row, excerpt in bounded_findings(rows):
        key = f"{printed.dataset.value}:{snapshot}:{row.row_number}"
        if requested is not None and key not in requested:
            continue
        evidence_key = f"{snapshot}:{row.row_number}"
        if selected.role == "independent_vendor":
            evidence_key = f"independent:{evidence_key}"
        facts = dict(excerpt)
        receipt = selected.role in {"employer", "contributor"}
        payer = (
            facts.get("Contributor")
            if receipt
            else facts.get("Committee name") or facts.get("Spender")
        )
        payee = facts.get("Recipient") if receipt else facts.get("Vendor name")
        citation = {
            "source": "Minnesota Campaign Finance and Public Disclosure Board",
            "source_url": source.source_url,
            "source_version": snapshot,
            "retrieved_at": copied.isoformat() if copied else None,
            "locator": f"{printed.dataset.value} · Record {row.row_number}",
        }
        citations = [citation]
        original = investigation_documents.original_board_citation(
            row, source_dataset=printed.dataset.value
        )
        if original:
            citations.append(original.model_dump(mode="json"))
        export = {
            "evidence_key": evidence_key,
            "payer": payer,
            "payer_registration": facts.get("Contrib Reg Num")
            if receipt
            else getattr(row, column),
            "payee_as_filed": payee,
            "amount": facts.get("Amount"),
            "payment_date": facts.get("Receipt date") if receipt else facts.get("Date"),
            "purpose_as_filed": facts.get("Purpose"),
            "scope_and_period": facts.get("Year"),
            "match_basis": f"Exact filed {selected.role.replace('_', ' ')} name",
            "source": citation["source"],
            "source_url": source.source_url,
            "source_retrieved": citation["retrieved_at"],
            "row_or_page_locator": citation["locator"],
            "filing_version": snapshot,
        }
        findings.append(
            {
                "id": key,
                "evidence_key": evidence_key,
                "kind": "contribution" if receipt else "payment",
                "title": f"{payer or 'Payer not reported'} → {payee or 'Payee not reported'}",
                "fields": facts,
                "citations": citations,
                "qualifications": [],
                "export_rows": {"payment": [export]},
            }
        )
    return {
        "scope": scope,
        "source_version": str(release.id),
        "findings": findings,
        "gaps": [],
    }
