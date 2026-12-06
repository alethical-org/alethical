"""Source rows for the committee-year's checked, itemized individual cash chart."""

from __future__ import annotations

from decimal import Decimal
from hashlib import sha256
from typing import Literal, Sequence

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from alethical.api.services import committee_finance
from alethical.api.services.committee_donor_states import donor_state_evidence
from alethical.api.services.zip_state_reference import load_zip_state_reference
from alethical.db.models import CampaignFinanceContributionRow as Contribution
from alethical.pipeline import campaign_finance_reader as reader

Group = Literal["minnesota", "other_states", "unknown"]
LABELS = {
    "minnesota": "Minnesota",
    "other_states": "Outside Minnesota",
    "unknown": "Unknown location",
}
BASIS = "Itemized individual cash contributions, grouped by the ZIP on the contribution record"
BOARD = "Minnesota Campaign Finance and Public Disclosure Board"


def _read(db, registration, year, version):
    release = committee_finance.current_release(db)
    ref = load_zip_state_reference()
    evidence = (
        donor_state_evidence(db, release, registration, year)
        if release and ref
        else None
    )
    if not evidence or not ref or not release:
        raise HTTPException(
            409 if version else 404,
            "Contribution geography unavailable for this committee and year",
        )
    geography, counts = evidence
    snapshot = str(release.contributions.snapshot_id)
    # Both a replacement contribution file and a revised ZIP map invalidate a saved selection.
    token = sha256(f"{release.id}:{snapshot}:{ref.content_hash}".encode()).hexdigest()
    if version and token != version:
        raise HTTPException(
            409, "These contribution records changed. Open the chart again."
        )
    copied = release.copied_at(reader.Dataset.contributions)
    source = {
        "source": BOARD,
        "source_url": release.contributions.source_url,
        "source_version": snapshot,
        "retrieved_at": copied.isoformat() if copied else None,
        "locator": f"Registration {registration}, filing year {year}, itemized individual cash contributions",
    }
    groups = [
        {
            "key": group,
            "label": label,
            "amount": str(getattr(geography.summary, group).cash_total),
            "count": counts[group],
        }
        for group, label in LABELS.items()
    ]
    return (
        release,
        ref,
        {
            "source_version": token,
            "groups": groups,
            "source": source,
            "reference": ref.public_metadata(),
            "finding_id": f"chart:{registration}:{year}",
            "registration": registration,
            "year": year,
        },
    )


def read(
    db: Session,
    registration: str,
    year: int,
    group: Group | None,
    offset: int,
    limit: int,
    version: str | None,
):
    release, ref, chart = _read(db, registration, year, version)
    # The existing reconciled chart uses this same file, scope, and ZIP reference.
    # Stream only this committee-year's contributing rows and retain a single page.
    rows = []
    if group:
        records = db.execute(
            select(
                Contribution.row_number,
                Contribution.contributor,
                Contribution.amount,
                Contribution.receipt_date,
                Contribution.contrib_zip,
            )
            .where(
                Contribution.snapshot_id == release.contributions.snapshot_id,
                Contribution.recipient_reg_num == registration,
                Contribution.year == year,
                Contribution.contrib_type == "Individual",
                Contribution.receipt_type == "Contribution",
                func.lower(Contribution.in_kind) == "no",
            )
            .order_by(Contribution.row_number)
            .execution_options(yield_per=256)
        )
        matched_rows = 0
        for record in records:
            state = ref.state_for(record.contrib_zip)
            key = (
                "minnesota" if state == "MN" else "other_states" if state else "unknown"
            )
            if key != group:
                continue
            if offset <= matched_rows < offset + limit:
                rows.append(
                    {
                        "row_number": record.row_number,
                        "contributor": record.contributor,
                        "amount": str(record.amount),
                        "date": record.receipt_date,
                        "state": state,
                    }
                )
            matched_rows += 1
            if len(rows) == limit:
                break
        records.close()
    source = chart["source"]
    total = sum(Decimal(v["amount"]) for v in chart["groups"])
    outside = Decimal(
        next(g["amount"] for g in chart["groups"] if g["key"] == "other_states")
    )
    all_rows = sum(g["count"] for g in chart["groups"])
    known_rows = sum(g["count"] for g in chart["groups"] if g["key"] != "unknown")
    outside_share = str(outside / total) if total and known_rows else None
    chart_rows = [
        {
            "chart": "Contribution geography",
            "basis_and_period": f"{BASIS}, filing year {year}",
            "group": g["label"],
            "rows_behind_group": g["count"],
            "share_of_in_scope_dollars": str(Decimal(g["amount"]) / total)
            if total
            else None,
            "outside_state_share": outside_share,
            "all_contribution_rows": all_rows,
            "coverage": "Itemized individual cash only",
            "amount": g["amount"],
            "denominator": str(total),
            "measure": "Itemized individual cash",
            "registration": registration,
            "filing_year": year,
            "basis": BASIS,
            "source": source["source"],
            "source_url": source["source_url"],
            "row_locator": source["locator"],
            "source_version": source["source_version"],
            "zip_reference": ref.source_url,
            "zip_reference_version": ref.content_hash,
        }
        for g in chart["groups"]
    ]
    return {
        **chart,
        "group": group,
        "offset": offset,
        "total": sum(
            g["count"] for g in chart["groups"] if not group or g["key"] == group
        ),
        "rows": rows,
        "csv": chart_rows,
        "denominator": str(total),
        "all_rows": all_rows,
        "outside_state_share": outside_share,
    }


def resolve_findings(
    db: Session, scope: dict, version: str | None, ids: Sequence[str] | None = None
):
    reg, year = scope.get("registration"), scope.get("year")
    if (
        not isinstance(reg, str)
        or not reg
        or len(reg) > 20
        or not isinstance(year, int)
        or not 1900 <= year <= 2200
    ):
        raise HTTPException(422, "Choose a committee and filing year")
    chart = read(db, reg, year, None, 0, 1, version)
    key = chart["finding_id"]
    if ids is not None and set(ids) != {key}:
        raise HTTPException(422, "This chart is outside the selected scope")
    ref = chart["reference"]
    source = chart["source"]
    finding = {
        "id": key,
        "evidence_key": f"{key}:{chart['source_version']}",
        "kind": "chart",
        "title": f"Contribution geography · registration {reg} · {year}",
        "fields": {
            **{g["label"]: g["amount"] for g in chart["groups"]},
            "in_scope_total": chart["denominator"],
            "contribution_count": chart["all_rows"],
        },
        "citations": [
            source,
            {
                "source": "ZIP-to-state reference",
                "source_url": ref["source_url"],
                "source_version": ref["content_hash"],
                "retrieved_at": ref["copied_at"],
                "locator": ref["as_of"],
            },
        ],
        "qualifications": [BASIS]
        + (
            ["No contributions in scope"]
            if not chart["all_rows"]
            else ["In-scope contributions total $0; percentage unavailable"]
            if not Decimal(chart["denominator"])
            else [
                "Outside-state share undetermined because every contribution has an unknown location"
            ]
            if chart["outside_state_share"] is None
            else []
        ),
        "export_rows": {"chart": chart["csv"]},
    }
    return {
        "scope": {"kind": "donor_geography", "registration": reg, "year": year},
        "source_version": chart["source_version"],
        "findings": [finding],
        "gaps": [],
    }
