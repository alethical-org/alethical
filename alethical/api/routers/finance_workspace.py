"""Private workspace. Use only the verified ordinary Finance account as owner."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import delete
from sqlalchemy.orm import Session

from alethical.api import finance_workspace_schemas as schemas
from alethical.api.finance_access import require_finance_access
from alethical.api.problems import problem_exception
from alethical.api.services import finance_workspace as workspace
from alethical.api.services.finance_access import FinanceAccount
from alethical.db.session import get_db


def named_owner(
    account: Annotated[FinanceAccount, Depends(require_finance_access)],
) -> str:
    if not account.can_edit:
        raise problem_exception(
            403,
            "Forbidden",
            "This account can only view and research records.",
            type_slug="finance-read-only",
        )
    return account.provider_subject


router = APIRouter(prefix="/workspace")
DB = Annotated[Session, Depends(get_db)]
Owner = Annotated[str, Depends(named_owner)]
Limit = Annotated[int, Query(ge=1, le=100)]
Cursor = Annotated[str | None, Query(max_length=512)]


@router.get("/summary")
def home(owner: Owner, db: DB):
    return {"data": workspace.home(db, owner)}


@router.get("/saved-searches")
def saved_searches(owner: Owner, db: DB, limit: Limit = 30, cursor: Cursor = None):
    return {
        "data": workspace.page(
            db,
            workspace.Search,
            owner,
            limit,
            cursor,
            workspace.search_info,
            filters=(workspace.is_followed_race().is_not(True),),
            tag="search",
        )
    }


@router.post("/saved-searches")
def create_search(body: schemas.SaveSearch, owner: Owner, db: DB):
    return {
        "data": workspace.mutate(
            db,
            owner,
            "save-search",
            body,
            lambda: workspace.save_search(db, owner, body),
        )
    }


@router.delete("/saved-searches/{ident}", status_code=204)
def remove_search(ident: UUID, owner: Owner, db: DB):
    db.execute(
        delete(workspace.Search).where(
            workspace.Search.owner == owner, workspace.Search.id == ident
        )
    )
    db.commit()


@router.get("/investigation-library")
def investigation_library(
    owner: Owner, db: DB, limit: Limit = 30, cursor: Cursor = None
):
    return {"data": workspace.investigation_library(db, owner, limit, cursor)}


@router.get("/followed-races")
def followed_races(owner: Owner, db: DB, limit: Limit = 30, cursor: Cursor = None):
    return {
        "data": workspace.page(
            db,
            workspace.Search,
            owner,
            limit,
            cursor,
            workspace.search_info,
            filters=(workspace.is_followed_race(),),
            tag="followed-races",
        )
    }


@router.delete("/followed-races/{ident}", status_code=204)
def unfollow_race(ident: UUID, owner: Owner, db: DB):
    db.execute(
        delete(workspace.Search).where(
            workspace.Search.owner == owner,
            workspace.Search.id == ident,
            workspace.is_followed_race(),
        )
    )
    db.commit()


@router.get("/investigations")
def investigations(owner: Owner, db: DB, limit: Limit = 30, cursor: Cursor = None):
    return {
        "data": workspace.page(
            db,
            workspace.Investigation,
            owner,
            limit,
            cursor,
            workspace.investigation_info,
        )
    }


@router.post("/investigations")
def save_investigation(body: schemas.SaveInvestigation, owner: Owner, db: DB):
    return {
        "data": workspace.mutate(
            db,
            owner,
            "save-investigation",
            body,
            lambda: workspace.save_investigation(db, owner, body),
        )
    }


@router.get("/investigations/{ident}")
def investigation(ident: UUID, owner: Owner, db: DB):
    return {
        "data": workspace.investigation_info(
            workspace.owned(db, workspace.Investigation, owner, ident)
        )
    }


@router.post("/report-options")
def report_options(body: schemas.ReportSelection, owner: Owner, db: DB):
    return {"data": workspace.report_options(db, owner, body)}


@router.post("/assemble-report")
def assemble_report(body: schemas.AssembleReport, owner: Owner, db: DB):
    return {
        "data": workspace.mutate(
            db,
            owner,
            "assemble-report",
            body,
            lambda: workspace.assemble_report(db, owner, body),
        )
    }


@router.get("/reports")
def reports(
    owner: Owner,
    db: DB,
    limit: Limit = 30,
    cursor: Cursor = None,
    status: Literal["draft", "saved"] | None = None,
):
    if status == "saved":
        return {"data": workspace.saved_reports(db, owner, limit, cursor)}
    filters = (workspace.Report.status == "draft",) if status == "draft" else ()
    return {
        "data": workspace.page(
            db,
            workspace.Report,
            owner,
            limit,
            cursor,
            workspace.summary,
            filters=filters,
            tag=status or "",
        )
    }


@router.post("/reports")
def create_report(body: schemas.CreateReport, owner: Owner, db: DB):
    return {
        "data": workspace.mutate(
            db,
            owner,
            "create-report",
            body,
            lambda: workspace.create_report(db, owner, body),
        )
    }


@router.get("/reports/{ident}")
def report(ident: UUID, owner: Owner, db: DB):
    return {
        "data": workspace.detail(
            db, workspace.owned(db, workspace.Report, owner, ident)
        )
    }


@router.post("/reports/{ident}/draft")
def copy_version_to_draft(ident: UUID, body: schemas.StartDraft, owner: Owner, db: DB):
    return {
        "data": workspace.mutate(
            db,
            owner,
            f"start-draft/{ident}",
            body,
            lambda: workspace.start_draft(db, owner, ident, body),
        )
    }


@router.put("/reports/{ident}/draft")
def edit_report(ident: UUID, body: schemas.EditDraft, owner: Owner, db: DB):
    return {
        "data": workspace.mutate(
            db,
            owner,
            f"edit/{ident}",
            body,
            lambda: workspace.edit(db, owner, ident, body),
        )
    }


@router.post("/reports/{ident}/versions")
def save_version(ident: UUID, body: schemas.SaveVersion, owner: Owner, db: DB):
    return {
        "data": workspace.mutate(
            db,
            owner,
            f"version/{ident}",
            body,
            lambda: workspace.freeze(db, owner, ident, body),
        )
    }


@router.get("/reports/{ident}/versions/{number}")
def version(ident: UUID, number: int, owner: Owner, db: DB):
    report = workspace.owned(db, workspace.Report, owner, ident)
    return {
        "data": workspace.detail(db, report, workspace.version_row(db, report, number))
    }


@router.get("/reports/{ident}/versions/{number}/changes")
def check_newer(ident: UUID, number: int, owner: Owner, db: DB):
    return {"data": workspace.changes(db, owner, ident, number)}


@router.get("/matters")
def matters(owner: Owner, db: DB, limit: Limit = 30, cursor: Cursor = None):
    return {"data": workspace.matters(db, owner, limit, cursor)}


@router.post("/matters")
def create_matter(body: schemas.CreateMatter, owner: Owner, db: DB):
    return {
        "data": workspace.mutate(
            db,
            owner,
            "create-matter",
            body,
            lambda: workspace.create_matter(db, owner, body),
        )
    }


@router.get("/matters/{ident}")
def matter(ident: UUID, owner: Owner, db: DB):
    return {"data": workspace.matter_detail(db, owner, ident)}


@router.get("/watchlists")
def watchlists(owner: Owner, db: DB, limit: Limit = 30, cursor: Cursor = None):
    return {"data": workspace.watchlists(db, owner, limit, cursor)}


@router.post("/watchlists")
def create_watchlist(body: schemas.CreateWatchlist, owner: Owner, db: DB):
    return {
        "data": workspace.mutate(
            db,
            owner,
            "create-watch",
            body,
            lambda: workspace.create_watch(db, owner, body),
        )
    }


@router.get("/watchlists/{ident}")
def watchlist(ident: UUID, owner: Owner, db: DB):
    return {"data": workspace.watch_detail(db, owner, ident)}


@router.post("/watchlists/{ident}/subjects")
def add_subject(ident: UUID, body: schemas.AddSubject, owner: Owner, db: DB):
    return {
        "data": workspace.mutate(
            db,
            owner,
            f"add-subject/{ident}",
            body,
            lambda: workspace.add_subject(db, owner, ident, body),
        )
    }


@router.post("/evidence-sets")
def prepare_evidence(body: schemas.PrepareSet, owner: Owner, db: DB):
    from alethical.api.services import finance_large_evidence as bulk

    reply = workspace.mutate(
        db, owner, "prepare-evidence", body, lambda: bulk.prepare(db, owner, body)
    )
    return evidence_status(UUID(str(reply["id"])), owner, db)


@router.get("/evidence-sets/{ident}")
def evidence_status(ident: UUID, owner: Owner, db: DB):
    from alethical.api.services import finance_large_evidence as bulk

    row = bulk.require(db, owner, ident)
    result = bulk.status(row)
    if row.status == "pending":
        bulk.schedule(owner, ident)
    return {"data": result}


def report_content(db, owner, ident, version):
    report = workspace.owned(db, workspace.Report, owner, ident)
    frozen = workspace.version_row(db, report, version) if version else None
    detail = workspace.detail(db, report, frozen)
    storage = frozen.snapshot if frozen else report.draft
    if "excluded_members" in storage:
        detail["excluded_members"] = storage["excluded_members"]
    return detail


@router.get("/reports/{ident}/evidence-sets/{set_id}")
def report_set(
    ident: UUID,
    set_id: UUID,
    owner: Owner,
    db: DB,
    version: Annotated[int | None, Query(ge=1)] = None,
    after: Annotated[int | None, Query(ge=0)] = None,
    limit: Limit = 25,
):
    from alethical.api.services import finance_large_evidence as bulk

    report = report_content(db, owner, ident, version)
    groups = {g["id"]: g for g in report.get("evidence_sets", [])}
    if str(set_id) not in groups:
        raise workspace.not_found()
    page = list(
        bulk.frozen_rows(db, owner, report, set_id=set_id, after=after, limit=limit + 1)
    )
    return {
        "data": {
            "items": [f for _, f in page[:limit]],
            "count": groups[str(set_id)]["added_count"],
            "next_after": page[limit - 1][0] if len(page) > limit else None,
        }
    }


@router.get("/reports/{ident}/output")
def report_output(
    ident: UUID,
    owner: Owner,
    db: DB,
    format: Literal["pdf", "payment", "chart", "filing_changes"],
    version: Annotated[int | None, Query(ge=1)] = None,
):
    from fastapi import HTTPException
    from fastapi.responses import StreamingResponse
    from alethical.api.services import finance_workspace_output as output

    report = report_content(db, owner, ident, version)
    if format != "pdf" and format not in report["export_kinds"]:
        raise HTTPException(422, "This report has no rows for that output")
    pdf = format == "pdf"
    stream = (
        output.pdf_output(db, owner, report)
        if pdf
        else output.csv_output(db, owner, report, format)
    )
    suffix = "pdf" if pdf else "csv"
    return StreamingResponse(
        output.chunks(stream),
        media_type="application/pdf" if pdf else "text/csv; charset=utf-8",
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'attachment; filename="Alethical-report-{ident}.{suffix}"',
        },
    )
