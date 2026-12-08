"""Source-backed investigations. A source locator belongs to one retained document.

The catalogue is shipped with the code. It is read only on a documentary request;
Home and ordinary name searches do not read PDFs or contact an outside service.
"""

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from alethical.db.models import CampaignFinanceExpenditureRow

ROOT = Path(__file__).resolve().parents[2] / "data" / "investigation_documents"
DOCUMENT_PATH = "/api/v1/finance/investigations/documents"
Scalar = str | int | bool | None


class DocumentCitation(BaseModel):
    source: str
    source_url: str
    original_url: str
    link_purpose: str
    retrieved_at: str
    source_version: str
    locator: str
    document_id: str
    pdf_page: int | None


class DocumentaryFinding(BaseModel):
    id: str
    evidence_key: str
    kind: str
    title: str
    fields: dict[str, Scalar]
    citations: list[DocumentCitation]
    qualifications: list[str]
    export_rows: dict[str, list[dict[str, Scalar]]] = Field(default_factory=dict)


class DocumentaryRelation(BaseModel):
    subject: str
    relation: str
    object: str
    basis: list[str]


class UnverifiedComparison(BaseModel):
    description: str
    gap: str


class DocumentaryCase(BaseModel):
    title: str
    source_version: str
    findings: list[DocumentaryFinding]
    gaps: list[str]
    relations: list[DocumentaryRelation]
    comparison: UnverifiedComparison | None = None


@dataclass(frozen=True)
class OriginalDocument:
    body: bytes
    sha256: str
    filename: str


class OriginalUnavailable(Exception):
    """An expected local original is missing or failed integrity validation."""


@lru_cache(maxsize=1)
def _catalog() -> dict:
    return json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))


def case_scope(case_key: str) -> dict:
    """A preserved filing's own scope, when the documentary case records one."""
    return _catalog()["cases"].get(case_key, {}).get("scope", {})


def _citation(ref: dict) -> DocumentCitation:
    key = ref["document_id"]
    source = _catalog()["documents"][key]
    page = ref["pdf_page"]
    official = source["official_url"]
    original = official
    if source["retained"]:
        original = f"{DOCUMENT_PATH}/{key}?version={source['sha256']}"
    if page is not None:
        original += f"#page={page}"
    # The Board viewer requires a form POST. Its bare address cannot open a filing.
    source_url = original if "official_viewer_parameters" in source else official
    return DocumentCitation(
        source=source["title"],
        source_url=source_url,
        original_url=original,
        link_purpose="Open original page" if page else "Open source records",
        retrieved_at=source["retrieved_at"],
        source_version=source["sha256"],
        locator=ref["locator"],
        document_id=key,
        pdf_page=page,
    )


def advertising_candidacy(candidate_id: str):
    """Only a verified ticket plus its separately documented campaign registration."""
    from alethical.api.services.candidate_legislators import reviewed_links

    scope = _catalog()["advertising_candidacies"].get(candidate_id)
    entry = reviewed_links().get(candidate_id)
    if (
        not scope
        or not entry
        or not all(
            entry.get(k) == scope[field]
            for k, field in (
                ("candidate_name", "candidate_name"),
                ("election_id", "election_id"),
                ("election_date", "election_date"),
                ("office", "ticket_office"),
            )
        )
    ):
        return {"registrations": []}
    return {
        "registrations": [
            {
                "registration": scope["registration"],
                "name": scope["name"],
                "year": int(scope["election_date"][:4]),
                "citation": _citation(scope["citation"]).model_dump(),
            }
        ]
    }


def lookup_document_case(
    case_key: str, *, board_snapshot_id: UUID | str | None = None
) -> DocumentaryCase | None:
    """Resolve a named case and its verified sources.

    Pass the expenditure snapshot UUID only after checking the published
    release matches the catalogue's captured release. This lets the workspace
    deduplicate the same payment found through this case and the live reader.
    Without the captured snapshot, the retained filing is independent evidence.
    """
    catalog = _catalog()
    case = catalog["cases"].get(case_key)
    if case is None:
        return None
    findings = []
    for key in case["finding_ids"]:
        raw = catalog["findings"][key]
        evidence_key = f"documentary:{key}"
        if board_snapshot_id is not None and "board_download_record" in raw:
            evidence_key = f"{board_snapshot_id}:{raw['board_download_record']}"
        findings.append(
            DocumentaryFinding(
                **{
                    k: v
                    for k, v in raw.items()
                    if k not in {"citations", "board_download_record"}
                },
                id=key,
                evidence_key=evidence_key,
                citations=[_citation(ref) for ref in raw["citations"]],
            )
        )
    result = DocumentaryCase(
        title=case["title"],
        source_version="",
        findings=findings,
        gaps=[
            *case["gaps"],
            *([case["comparison"]["gap"]] if case.get("comparison") else []),
        ],
        comparison=case.get("comparison"),
        relations=case["relations"],
    )
    result.source_version = hashlib.sha256(
        result.model_dump_json().encode()
    ).hexdigest()
    return result


def original_board_citation(
    row: Mapping[str, Any] | CampaignFinanceExpenditureRow, *, source_dataset: str
) -> DocumentCitation | None:
    """Match a printed filing row to its expenditure.

    Accept either the ORM field names or the public payments reader's aliases.
    Match registration, year, exact payee and locality from the bulk download, date, purpose,
    type, in-kind flag, total and unpaid amount. The original then supports its
    own printed Paid, Unpaid, In Kind and Total columns at the cited page. A
    missing amount, different dataset, ambiguous match or changed value gives
    no citation. Download row numbers are not stable across source releases.
    """
    if source_dataset != "expenditures":
        return None

    def read(name: str, alias: str | None = None):
        if isinstance(row, Mapping):
            return row.get(name, row.get(alias) if alias else None)
        return getattr(row, name, None)

    try:
        amount = Decimal(str(read("amount")))
        unpaid = Decimal(str(read("unpaid_amount")))
    except (InvalidOperation, ValueError):
        return None
    if not amount.is_finite() or not unpaid.is_finite():
        return None
    identity = {
        "registration": read("committee_reg_num", "committee_registration_number"),
        "vendor": read("vendor_name"),
        "vendor_city": read("vendor_city"),
        "vendor_state": read("vendor_state"),
        "year": read("year"),
        "date": str(read("transaction_date", "paid_on")),
        "type": read("type", "expenditure_type"),
        "purpose": read("purpose"),
        "in_kind": read("in_kind"),
    }
    matches = [
        candidate
        for candidate in _catalog()["board_rows"]
        if all(candidate[field] == value for field, value in identity.items())
        and Decimal(candidate["amount"]) == amount
        and Decimal(candidate["unpaid"]) == unpaid
    ]
    return _citation(matches[0]["citation"]) if len(matches) == 1 else None


def catalog_source(document_id: str) -> dict | None:
    return _catalog()["documents"].get(document_id)


def reader_can_open(source: dict) -> bool:
    return source.get("reader_reviewed_sha256") == source["sha256"]


def document_original(document_id: str) -> OriginalDocument | None:
    """Return only a known, intact retained PDF. Outside sources have public links."""
    source = _catalog()["documents"].get(document_id)
    if not source or not source["retained"]:
        return None
    filename = f"{document_id}.pdf"
    try:
        body = (ROOT / filename).read_bytes()
    except OSError as exc:
        raise OriginalUnavailable(document_id) from exc
    if (
        not body.startswith(b"%PDF-")
        or hashlib.sha256(body).hexdigest() != source["sha256"]
    ):
        raise OriginalUnavailable(document_id)
    return OriginalDocument(body=body, sha256=source["sha256"], filename=filename)
