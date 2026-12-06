"""The three distinct relationships documented by the September 2022 Board filing."""

from collections.abc import Sequence
from urllib.parse import quote

from fastapi import HTTPException

from alethical.api.services.finance_workspace_evidence import digest
from alethical.api.services.investigation_documents import lookup_document_case

CASE = "pro-jobs-majority"
SCOPE = {
    "kind": "filing_flow",
    "registration": "41047",
    "document": "board-41047-2022-D-0",
}


def read(version: str | None = None, ids: Sequence[str] | None = None) -> dict:
    case = lookup_document_case(CASE)
    if not case:
        raise HTTPException(404, "This filing is unavailable")
    by_id = {row.id: row for row in case.findings}
    receipt = by_id["chamber-pro-jobs-2022-contributions"]
    expense = by_id["pro-jobs-2022-arena-abeler"]
    a, b = receipt.fields, expense.fields
    # A shared name alone cannot bind two filings or a candidate to this chart.
    if (
        a["registration"] != SCOPE["registration"]
        or a["contributor"] != "Minnesota Chamber of Commerce"
        or b["affected_registration"] != "17868"
        or b["direction"] != "For"
        or any(
            a[k] != b[k]
            for k in ("registration", "period_start", "period_end", "amendment_index")
        )
        or not receipt.citations
        or not expense.citations
        or any(
            c.document_id != SCOPE["document"]
            for c in [*receipt.citations, *expense.citations]
        )
        or receipt.citations[0].source_version != expense.citations[0].source_version
    ):
        raise HTTPException(
            503, "The source links for this filing chart could not be verified"
        )
    committee_path = f"/money/committees/{a['registration']}"
    vendor_path = f"/money/names/{quote(str(b['payee']), safe='')}"
    chamber = (a["contributor"], "/lobbying/principals/444")
    committee = (a["committee"], committee_path)
    vendor = (b["payee"], vendor_path)
    # The retained officeholder record identifies affected registration 17868.
    # The payee route is the as-filed ledger; no vendor identity merge is implied.
    candidate = ("Jim Abeler", "/legislators/jim-abeler")
    steps = [
        (
            "contribution",
            receipt,
            chamber,
            committee,
            "Contributed to",
            {
                "cash": a["cash"],
                "in_kind": a["in_kind"],
                "amount": a["combined_contribution"],
                "denominator": a["contributions_received"],
                "share": a["share_of_contributions"],
                "calculation": a["calculation"],
            },
            "Schedule A1-CR",
        ),
        (
            "payment",
            expense,
            committee,
            vendor,
            "Paid",
            {
                "amount": b["paid"],
                "direction": b["direction"],
                "affected_registration": b["affected_registration"],
                "candidate_committee": b["candidate_committee"],
                "payment_date": b["date"],
                "purpose": b["purpose"],
            },
            "Schedule B3",
        ),
        (
            "purpose",
            expense,
            vendor,
            candidate,
            "Mail ads supporting (electoral purpose recorded)",
            {
                "amount": None,
                "payment_date": b["date"],
                "purpose": b["purpose"],
                "direction": b["direction"],
                "affected_registration": b["affected_registration"],
                "candidate_committee": b["candidate_committee"],
            },
            "Schedule B3",
        ),
    ]
    findings = []
    for key, record, start, end, relation, details, schedule in steps:
        citations = [c.model_dump(mode="json") for c in record.citations]
        primary = citations[0]
        fields = {
            "relationship": relation,
            "from_name": start[0],
            "to_name": end[0],
            "from_path": start[1],
            "to_path": end[1],
            "period_start": record.fields["period_start"],
            "period_end": record.fields["period_end"],
            "amendment_index": record.fields["amendment_index"],
            "schedule": schedule,
            "registration": record.fields["registration"],
            **details,
        }
        exported = {
            "chart": "Money flow",
            "from_name": start[0],
            "relationship": relation,
            "to_name": end[0],
            **{
                k: v
                for k, v in fields.items()
                if k
                not in {"from_name", "to_name", "from_path", "to_path", "relationship"}
            },
            "source": primary["source"],
            "source_link": primary["original_url"],
            "pdf_page": primary["pdf_page"],
            "row_locator": primary["locator"],
            "source_version": primary["source_version"],
        }
        findings.append(
            {
                "id": key,
                "evidence_key": f"filing_flow:{SCOPE['document']}:{key}",
                "kind": "filing_flow",
                "title": f"{start[0]} · {relation} · {end[0]}",
                "fields": fields,
                "citations": citations,
                "qualifications": [],
                "export_rows": {"chart": [exported]},
            }
        )
    source_version = digest({"findings": findings, "gaps": case.gaps})
    if version is not None and version != source_version:
        raise HTTPException(409, "The source changed. Open the filing chart again.")
    if ids is not None:
        wanted = set(ids)
        findings = [finding for finding in findings if finding["id"] in wanted]
        if len(findings) != len(wanted):
            raise HTTPException(422, "A selected relationship is outside this filing")
    # The receipt ledger is the whole A1-CR schedule, while the chart follows
    # only the Chamber branch. Preserve the original three selectable edges.
    receipts = lookup_document_case("pro-jobs-receipts") if ids is None else None
    return {
        "original": {
            "page_count": 20,
            "row_locators": {
                "payment": f"Schedule B3, first entry, paid to {b['payee']}, September 20, 2022",
                "purpose": f"Schedule B3, first entry, affected committee {b['candidate_committee']}, registration {b['affected_registration']}, For checked",
            },
        },
        "scope": SCOPE,
        "receipts": [
            r.model_dump(mode="json", include={"id", "fields", "citations"})
            for r in receipts.findings
        ]
        if receipts
        else [],
        "source_version": source_version,
        "findings": findings,
        "gaps": case.gaps,
    }
