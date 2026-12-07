"""Versioned 2026 Dashboard answers and the same records used in saved reports."""

from collections.abc import Sequence
from typing import Literal, get_args

from fastapi import HTTPException
from sqlalchemy.orm import Session

from alethical.api.services import (
    committee_finance,
    dashboard_lobby_outside,
    dashboard_party_house,
    finance_versions,
)
from alethical.api.services.finance_workspace_evidence import MAX_SNAPSHOT_FINDINGS

Kind = Literal["party-donors", "house-spending", "lobbyist-donors", "outside-spending"]
Measure = Literal["total", "support", "oppose", "unreported"]


def read(
    db: Session,
    kind: Kind,
    *,
    group: str | None = None,
    key: str | None = None,
    measure: Measure | None = None,
    offset: int = 0,
    limit: int = 50,
    version: str | None = None,
    ids: set[str] | None = None,
) -> dict:
    if kind not in get_args(Kind) or (
        bool(group) != bool(key) or (measure and not key)
    ):
        raise HTTPException(422, "Unknown ranking or record selection")
    if measure and (
        measure not in get_args(Measure)
        or (kind != "outside-spending" and measure != "total")
    ):
        raise HTTPException(422, "Unknown amount for this ranking")
    if kind == "lobbyist-donors":
        token = finance_versions.check(
            db,
            version,
            "money",
            "filing_register",
            "candidate_gift_proof",
            source_digest=dashboard_lobby_outside.registration_evidence()[1],
        )
        release = committee_finance.current_release(db)
    else:
        release, token = finance_versions.check_money_release(db, version)
    service = (
        dashboard_party_house
        if kind in ("party-donors", "house-spending")
        else dashboard_lobby_outside
    )
    result = service.read_ranking(
        db,
        release,
        kind,
        group=group,
        key=key,
        measure=measure,
        offset=offset,
        limit=limit,
        ids=ids,
    )
    return {**result, "source_version": token}


def record_page(
    db, scope: dict, version: str | None, *, offset: int, limit: int, ids=None
):
    if (
        scope.get("year") != 2026
        or scope.get("ranking") not in get_args(Kind)
        or scope.get("measure") not in get_args(Measure)
        or any(
            not isinstance(scope.get(field), str) or not 0 < len(scope[field]) <= 512
            for field in ("group", "key")
        )
    ):
        raise HTTPException(
            422, "Open the contributing records before adding a finding"
        )
    return read(
        db,
        scope["ranking"],
        group=scope["group"],
        key=scope["key"],
        measure=scope["measure"],
        version=version,
        ids=set(ids) if ids is not None else None,
        limit=limit,
        offset=offset,
    )


def resolve_findings(db, scope: dict, version: str | None, ids: Sequence[str] | None):
    data = record_page(
        db, scope, version, ids=ids, offset=0, limit=MAX_SNAPSHOT_FINDINGS + 1
    )
    if ids is None and data["total"] > MAX_SNAPSHOT_FINDINGS:
        raise HTTPException(413, "Select up to 1,000 records at a time")
    return {
        "source_version": data["source_version"],
        "findings": data["records"],
        "gaps": [data["note"]] if data.get("note") else [],
    }
