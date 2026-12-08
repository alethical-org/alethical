"""Cited investigation results. A report selects from exactly the same pinned scope."""

from __future__ import annotations

import re
from collections.abc import Sequence
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from alethical.api.services import (
    committee_finance,
    investigation_documents as documents,
)
from alethical.api.services.finance_workspace_evidence import (
    MAX_SNAPSHOT_FINDINGS,
    bounded_findings,
)
from alethical.db import models as m
from alethical.pipeline import campaign_finance_reader as reader

Expense = m.CampaignFinanceExpenditureRow
BOARD = "Minnesota Campaign Finance and Public Disclosure Board"
DATASET = m.CampaignFinanceDataset.expenditures
PAYEE_QUESTION = re.compile(
    r"^(?:(?:which|what) (?:committees|campaigns|registrations|payers)|who) "
    r"(?:paid|reported payments to) ",
    re.I,
)
SERVICE_QUESTION = re.compile(
    r"^(?:who (?:paid|spent)|payments|spending) (?:on|for) ", re.I
)
DOCUMENT_TERMS = {
    "kstp-511377": (
        "kstp 511377",
        "kstp 511377-1",
        "kstp agreement 511377",
        "kstp contract 511377",
        "kstp order 511377",
        "kstp invoice 511377-1",
        "511377-1",
    ),
    "kstp-airtime": (
        "kstp",
        "kstp airtime",
        "kstp order 510114",
        "kstp invoice 510114-1",
        "kstp-tv",
        "what did kstp charge for airtime",
        "can i verify the commission on this buy",
    ),
    "johnson-olympic-2020": (
        "olympic media",
        "olympic media llc",
        "lacy johnson olympic media",
    ),
    "pro-jobs-majority": ("pro jobs majority",),
    "transportation-representation": ("transportation", "transportation industry"),
    "david-neal": ("david neal",),
    "suite-730": (
        "suite 730",
        "strategic media services",
        "strategic media services inc",
    ),
    "hf5-chamber": ("hf 5", "hf5", "minnesota chamber of commerce"),
    "nebomedia-name-history": (
        "nebomedia",
        "nebomedia inc",
        "mhb media",
        "mhb media inc",
    ),
}


class Scope(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Literal["payee", "purpose", "document"]
    term: str = Field(min_length=1, max_length=200, pattern=r"^[^\x00]+$")
    year: int | None = Field(default=None, ge=1900, le=2200)
    payer: str | None = Field(default=None, max_length=20, pattern=r"^[^\x00]+$")


def _document_scope(term: str, year: int | None, payer: str | None) -> Scope | None:
    fixed = documents.case_scope(term)
    if (year is not None and "year" in fixed and year != fixed["year"]) or (
        payer is not None and "payer" in fixed and payer != fixed["payer"]
    ):
        return None
    return Scope(kind="document", term=term, **fixed)


def interpret(
    q: str, year: int | None = None, payer: str | None = None
) -> Scope | None:
    term = q.strip().strip('“”"').rstrip("?!.,").strip()
    if not term:
        return None
    key = " ".join(term.casefold().split())
    for case_key, aliases in DOCUMENT_TERMS.items():
        if key in aliases:
            return _document_scope(case_key, year, payer)
    term = " ".join(term.split())
    service = SERVICE_QUESTION.match(term)
    prefix = service or PAYEE_QUESTION.match(term)
    if prefix:
        term = term[prefix.end() :]
        if not service:
            term = re.split(r", *for what\b", term, maxsplit=1, flags=re.I)[0]
        term = term.strip().strip('“”"')
        parts = term.rsplit(" ", 2)
        if (
            len(parts) == 3
            and parts[1].lower() in {"during", "in", "for"}
            and re.fullmatch(r"[0-9]{4}", parts[2])
        ):
            if not 1900 <= int(parts[2]) <= 2200:
                return None
            year = year if year is not None else int(parts[2])
            term = parts[0].strip()
    elif key == "videography":
        return Scope(kind="purpose", term=term, year=year, payer=payer)
    elif len(term.split()) > 10 or key.startswith(
        ("what ", "how ", "why ", "which ", "who ")
    ):
        return None
    if not term:
        return None
    return Scope(
        kind="purpose" if service else "payee", term=term, year=year, payer=payer
    )


def _scope(scope: dict) -> Scope:
    try:
        return Scope.model_validate(scope)
    except ValidationError as exc:
        raise HTTPException(422, "This investigation scope could not be read") from exc


def _case(
    db: Session, scope: Scope, version: str | None, ids: Sequence[str] | None = None
) -> dict:
    pinned_scope = _document_scope(scope.term, scope.year, scope.payer)
    if pinned_scope is None:
        raise HTTPException(
            422, "This filing is outside the selected year or committee"
        )
    board_snapshot_id = None
    if scope.term == "kstp-airtime":
        release = committee_finance.current_release(db)
        if release and str(release.id) == "e18ad741-b082-449d-8243-75d9931a7f75":
            board_snapshot_id = release.expenditures.snapshot_id
    case = documents.lookup_document_case(
        scope.term, board_snapshot_id=board_snapshot_id
    )
    if not case:
        raise HTTPException(404, "This source is not held")
    data = case.model_dump(mode="json")
    if version is not None and version != data["source_version"]:
        raise HTTPException(409, "The sources changed. Open the investigation again")
    findings = data["findings"]
    if ids is not None:
        wanted = set(ids)
        findings = [f for f in findings if f["id"] in wanted]
        if len(findings) != len(wanted):
            raise HTTPException(422, "A selected finding is outside this investigation")
    return {
        **data,
        "findings": findings,
        "scope": pinned_scope.model_dump(),
        "total": len(data["findings"]),
        "state": "reported",
    }


def _release(db, version):
    try:
        release = committee_finance.current_release(db)
        if release:
            reader._refuse_if_rows_are_gone(db, release, DATASET)
    except reader.ReleaseNoLongerHeld:
        release = None
    if version is not None and (not release or str(release.id) != version):
        raise HTTPException(
            409, "The Board’s file changed. Open the investigation again"
        )
    return release


def _conditions(release, scope):
    conditions = [Expense.snapshot_id == release.expenditures.snapshot_id]
    if scope.kind == "payee":
        conditions.append(Expense.vendor_name == scope.term)
    else:
        conditions.append(Expense.purpose.icontains(scope.term, autoescape=True))
    if scope.year is not None:
        conditions.append(Expense.year == scope.year)
    if scope.payer:
        conditions.append(Expense.committee_reg_num == scope.payer)
    return conditions


def _finding(row, release, scope):
    version = str(release.id)
    key = f"{release.expenditures.snapshot_id}:{row.row_number}"
    when = row.transaction_date.isoformat() if row.transaction_date else None
    value = str(row.amount) if row.amount is not None else None
    copied = release.copied_at(DATASET)
    source = {
        "source": BOARD,
        "source_url": release.expenditures.source_url,
        "source_version": version,
        "retrieved_at": copied.isoformat() if copied else None,
        "locator": f"Board expenditure download, record {row.row_number}",
    }
    fields = {
        "payer": row.committee_name,
        "payer_registration": row.committee_reg_num,
        "payee_as_filed": row.vendor_name,
        "payment_date": when,
        "amount": value,
        "purpose_as_filed": row.purpose,
        "filing_year": row.year,
        "unpaid_amount": str(row.unpaid_amount)
        if row.unpaid_amount is not None
        else None,
        "in_kind": row.in_kind,
        "transaction_type": row.type,
    }
    citations = [source]
    original = documents.original_board_citation(
        row,
        source_dataset=DATASET.value,
    )
    if original:
        citations.append(original.model_dump(mode="json"))
    basis = (
        "Exact filed name"
        if scope.kind == "payee"
        else "Filed purpose contains the search text"
    )
    export = {
        **fields,
        "scope_and_period": str(scope.year) if scope.year else "All held filing years",
        "match_basis": basis,
        "source": BOARD,
        "source_link": source["source_url"],
        "row_locator": "; ".join(c["locator"] for c in citations),
        "source_retrieved": source["retrieved_at"],
        "source_version": version,
    }
    return {
        "id": key,
        "evidence_key": key,
        "kind": "payment",
        "title": f"{row.committee_name or 'Payer not given'} → {row.vendor_name or 'Recipient name unclear'}",
        "fields": fields,
        "citations": citations,
        "qualifications": [] if original else ["Original filing row not verified"],
        "export_rows": {"payment": [export]},
    }


def resolve_findings(
    db: Session,
    scope: dict,
    source_version: str | None,
    ids: Sequence[str] | None = None,
) -> dict:
    if scope.get("kind") == "advertising":
        from alethical.api.services import finance_advertising_findings

        return finance_advertising_findings.resolve(db, scope, source_version, ids)
    if scope.get("kind") == "printed_payments":
        from alethical.api.services import printed_payment_findings

        return printed_payment_findings.resolve(db, scope, source_version, ids)
    if scope.get("kind") == "race_payments":
        from alethical.api.services import election_payment_findings

        return election_payment_findings.resolve(db, scope, source_version, ids)
    if scope.get("kind") == "vendor_combined":
        from alethical.api.services import investigation_vendor_report

        return investigation_vendor_report.resolve(db, scope, source_version, ids)
    if scope.get("kind") == "dashboard_ranking":
        from alethical.api.services import dashboard_rankings

        return dashboard_rankings.resolve_findings(db, scope, source_version, ids)
    if scope.get("kind") == "filing_flow":
        from alethical.api.services import finance_filing_flow

        if scope != finance_filing_flow.SCOPE:
            raise HTTPException(422, "This filing chart scope could not be read")
        return finance_filing_flow.read(source_version, ids)
    if scope.get("kind") == "role_records":
        from alethical.api.services import finance_role_records

        return finance_role_records.resolve_findings(db, scope, source_version, ids)
    if scope.get("kind") == "donor_geography":
        from alethical.api.services import finance_profile_geography

        return finance_profile_geography.resolve_findings(
            db, scope, source_version, ids
        )
    if scope.get("kind") == "research":
        from alethical.api.services import investigation_research

        return investigation_research.resolve_findings(db, scope, source_version, ids)
    spec = _scope(scope)
    if spec.kind == "document":
        return _case(db, spec, source_version, ids)
    release = _release(db, source_version)
    if release is None:
        raise HTTPException(409, "Open the current records before saving")
    conditions = _conditions(release, spec)
    wanted = set(ids) if ids is not None else None
    if wanted is not None:
        numbers = []
        try:
            for key in wanted:
                snapshot, number = key.split(":")
                if UUID(snapshot) != release.expenditures.snapshot_id:
                    raise ValueError
                numbers.append(int(number))
        except (ValueError, TypeError) as exc:
            raise HTTPException(
                422, "A selected record is outside this source file"
            ) from exc
        conditions.append(Expense.row_number.in_(numbers))
    rows = bounded_findings(
        db.scalars(
            select(Expense)
            .where(*conditions)
            .order_by(Expense.row_number)
            .limit(MAX_SNAPSHOT_FINDINGS + 1)
        ).all()
    )
    findings = [_finding(row, release, spec) for row in rows]
    if wanted is not None and {r["id"] for r in findings} != wanted:
        raise HTTPException(422, "A selected record is outside this investigation")
    return {
        "scope": spec.model_dump(),
        "source_version": str(release.id),
        "findings": findings,
        "gaps": [],
    }


def answer(
    db, spec: Scope | None, *, limit: int, offset: int, version: str | None
) -> dict:
    if spec is None:
        return {"state": "search", "findings": []}
    if spec.kind == "document":
        return _case(db, spec, version)
    release = _release(db, version)
    if not release:
        return {"state": "unavailable", "findings": [], "scope": spec.model_dump()}
    snapshot = release.expenditures.snapshot_id
    if spec.year and not committee_finance._covers_year(
        db, release, DATASET, spec.year
    ):
        return {"state": "unavailable", "scope": spec.model_dump(), "findings": []}
    if spec.kind == "payee":
        # An exact printed spelling takes the indexed path. Only a miss needs a
        # spelling lookup; different printed names still require a choice.
        exact = db.scalar(
            select(Expense.row_number)
            .where(Expense.snapshot_id == snapshot, Expense.vendor_name == spec.term)
            .limit(1)
        )
        if exact is None:
            spellings = list(
                db.scalars(
                    select(Expense.vendor_name)
                    .distinct()
                    .where(
                        Expense.snapshot_id == snapshot,
                        Expense.vendor_name.ilike(
                            spec.term.replace("\\", "\\\\")
                            .replace("%", "\\%")
                            .replace("_", "\\_"),
                            escape="\\",
                        ),
                    )
                    .order_by(Expense.vendor_name)
                    .limit(11)
                )
            )
            if len(spellings) == 1:
                spec = spec.model_copy(update={"term": spellings[0]})
            elif spellings:
                return {
                    "state": "ambiguous",
                    "choices": spellings,
                    "scope": spec.model_dump(),
                    "findings": [],
                }
            else:
                return {
                    "state": "no_matches",
                    "scope": spec.model_dump(),
                    "findings": [],
                }
    conditions = _conditions(release, spec)
    n, known, total, start, end, payers = db.execute(
        select(
            func.count(),
            func.count(Expense.amount),
            func.sum(Expense.amount),
            func.min(Expense.transaction_date),
            func.max(Expense.transaction_date),
            func.count(distinct(Expense.committee_reg_num)),
        ).where(*conditions)
    ).one()
    payer_options = db.execute(
        select(Expense.committee_reg_num, func.max(Expense.committee_name))
        .where(
            *_conditions(release, spec.model_copy(update={"payer": None})),
            Expense.committee_reg_num.is_not(None),
        )
        .group_by(Expense.committee_reg_num)
        .order_by(func.max(Expense.committee_name), Expense.committee_reg_num)
        .limit(101)
    ).all()
    rows = db.scalars(
        select(Expense)
        .where(*conditions)
        .order_by(Expense.transaction_date.desc().nulls_last(), Expense.row_number)
        .offset(offset)
        .limit(limit)
    )
    gap = []
    if known != n:
        gap.append(f"Amount not given for {n - known} of {n} records")
    state = "reported" if n else "no_matches"
    findings = [_finding(row, release, spec) for row in rows]
    paid_confirmed = (
        n > 0
        and n == len(findings)
        and all(
            len(item["citations"]) > 1
            and item["fields"]["unpaid_amount"] is not None
            and Decimal(item["fields"]["unpaid_amount"]) == 0
            and item["fields"]["in_kind"] == "No"
            for item in findings
        )
    )
    return {
        "state": state,
        "scope": spec.model_dump(),
        "source_version": str(release.id),
        "total": n,
        "amount": str(total) if total is not None else None,
        "amount_count": known,
        "registrations": payers,
        "paid_confirmed": paid_confirmed,
        "payer_options": [
            {"value": v, "label": label or v} for v, label in payer_options[:100]
        ],
        "more_payers": len(payer_options) > 100,
        "first_date": start,
        "last_date": end,
        "offset": offset,
        "has_more": offset + limit < n,
        "gaps": gap,
        "findings": findings,
    }
