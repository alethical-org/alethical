"""Private workspace. Use only the verified ordinary Alethical.AI account as owner."""

from typing import Annotated, Literal
from uuid import UUID

from alethical.api.finance_source_routes import FinanceSourceRoute
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from alethical.api import finance_workspace_schemas as schemas
from alethical.api.finance_access import require_finance_access
from alethical.api.services import finance_tracking as tracking
from alethical.api.services import finance_workspace as workspace
from alethical.api.services import workspace_saved_searches as searches
from alethical.api.services.finance_access import FinanceAccount
from alethical.db.session import get_db


def named_owner(
    account: Annotated[FinanceAccount, Depends(require_finance_access)],
) -> str:
    return account.provider_subject


router = APIRouter(route_class=FinanceSourceRoute, prefix="/workspace")
DB = Annotated[Session, Depends(get_db)]
Owner = Annotated[str, Depends(named_owner)]
Limit = Annotated[int, Query(ge=1, le=100)]
Cursor = Annotated[str | None, Query(max_length=512)]


def library_owner(owner: Owner, db: DB):
    searches.move_older_saves(db, owner)
    # The endpoint starts its own read or repeatable-read write transaction.
    db.commit()
    return owner


LibraryOwner = Annotated[str, Depends(library_owner)]


@router.get("/summary")
def home(owner: LibraryOwner, db: DB):
    return {"data": workspace.home(db, owner)}


@router.get("/saved-searches")
def saved_searches(
    owner: LibraryOwner, db: DB, limit: Limit = 30, cursor: Cursor = None
):
    return {
        "data": workspace.page(
            db,
            workspace.Search,
            owner,
            limit,
            cursor,
            workspace.search_info,
            tag="search",
        )
    }


@router.get("/saved-searches/status")
def search_status(
    position: Annotated[str, Query(max_length=4096)],
    owner: LibraryOwner,
    db: DB,
    matter_id: UUID | None = None,
):
    try:
        position = schemas.local_path(position)
    except ValueError:
        return {"data": {"saved": False}}
    key = searches.search_key({"position": position}, matter_id)
    ident = db.scalar(
        select(workspace.Search.id).where(
            workspace.Search.owner == owner, workspace.Search.scope_key == key
        )
    )
    return {"data": {"saved": ident is not None}}


@router.post("/saved-searches")
def create_search(body: schemas.SaveSearch, owner: LibraryOwner, db: DB):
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
def save_investigation(body: schemas.SaveInvestigation, owner: LibraryOwner, db: DB):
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
def investigation(ident: UUID, owner: LibraryOwner, db: DB):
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
    owner: LibraryOwner,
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


@router.delete("/reports/{ident}", status_code=204)
def delete_draft(ident: UUID, body: schemas.DeleteDraft, owner: Owner, db: DB):
    workspace.mutate(
        db,
        owner,
        f"delete-draft/{ident}",
        body,
        lambda: workspace.delete_draft(db, owner, ident, body.expected_revision),
    )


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
    return {"data": workspace.detail(db, report, number)}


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
    return workspace.detail(db, report, version, include_excluded=True)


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
    request: Request,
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
    reader_sources = getattr(request.state, "finance_reader_sources", None)
    if reader_sources is not None:
        report = reader_sources.export_links().project(report)
    pdf = format == "pdf"
    stream = (
        output.pdf_output(db, owner, report, reader_sources=reader_sources)
        if pdf
        else output.csv_output(db, owner, report, format, reader_sources=reader_sources)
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


@router.get("/tracking")
def tracked_records(
    owner: Owner,
    db: DB,
    role: tracking.Role | None = None,
    group: Literal["accounts", "donors", "vendors", "orgs", "treasurers"] | None = None,
    limit: Limit = 30,
    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
):
    return {"data": tracking.watches(db, owner, role, limit, offset, group)}


@router.get("/tracking/subject")
def tracking_subject(
    owner: Owner, db: DB, role: tracking.Role, subject_kind: str, subject_key: str
):
    from alethical.api.services.finance_tracking_feed import find_watch

    return {"data": {"watch": find_watch(db, owner, role, subject_kind, subject_key)}}


@router.get("/tracking/feed")
def tracking_feed(
    owner: Owner,
    db: DB,
    group: str = "all",
    summary: bool = False,
    history_page: Annotated[int, Query(ge=1, le=1000000)] = 1,
    new_page: Annotated[int, Query(ge=1, le=1000000)] = 1,
    follows_page: Annotated[int, Query(ge=1, le=1000000)] = 1,
):
    from alethical.api.services.finance_tracking_feed import feed

    return {
        "data": feed(db, owner, group, summary, history_page, new_page, follows_page)
    }


@router.post("/tracking")
def start_tracking(body: tracking.Create, owner: Owner, db: DB):
    return {"data": tracking.create(db, owner, body)}


@router.get("/tracking/activity")
def tracking_activity(
    owner: Owner,
    db: DB,
    role: tracking.Role | None = None,
    watch_id: UUID | None = None,
    alerts_only: bool = False,
    limit: Limit = 30,
    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
):
    return {
        "data": tracking.activity(db, owner, role, watch_id, alerts_only, limit, offset)
    }


@router.patch("/tracking/{ident}")
def change_tracking(ident: UUID, body: tracking.Update, owner: Owner, db: DB):
    return {"data": tracking.update(db, owner, ident, body)}


@router.delete("/tracking/{ident}", status_code=204)
def stop_tracking(ident: UUID, owner: Owner, db: DB):
    tracking.remove(db, owner, ident)
