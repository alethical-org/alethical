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
            db, workspace.Search, owner, limit, cursor, workspace.search_info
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
