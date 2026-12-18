"""Convert the earlier private saves and keep repeat saves of one search together."""

from urllib.parse import parse_qsl, urlencode, urlsplit

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from alethical.api import finance_workspace_schemas as schemas
from alethical.api.services import finance_workspace_evidence as evidence
from alethical.db.models import (
    WorkspaceInvestigation,
    WorkspaceReport,
    WorkspaceSavedSearch,
)

_DISPLAY_PARAMS = {
    "from",
    "back",
    "savedInvestigation",
    "saved",
    "version",
    "rankVersion",
    "offset",
    "rankOffset",
    "pageYear",
    "through",
    "apage",
    "aversion",
    "rowpage",
    "pages",
    "rankBack",
    "page",
    "select",
    "focus",
}


def rerun_position(position):
    url = urlsplit(position)
    params = sorted((k, v) for k, v in parse_qsl(url.query) if k not in _DISPLAY_PARAMS)
    return url.path + ("?" + urlencode(params) if params else "")


def search_key(context, matter_id=None):
    return evidence.digest([rerun_position(context["position"]), matter_id])


def move_older_saves(db, owner):
    """Catch saves made before the upgrade or by a server still on the prior release."""
    searches = db.scalars(
        select(WorkspaceSavedSearch)
        .where(
            WorkspaceSavedSearch.owner == owner,
            WorkspaceSavedSearch.scope_key.is_(None),
        )
        .order_by(WorkspaceSavedSearch.created_at, WorkspaceSavedSearch.id)
        .with_for_update()
    ).all()
    for row in searches:
        key = search_key(row.context, row.matter_id)
        existing = db.scalar(
            select(WorkspaceSavedSearch.id).where(
                WorkspaceSavedSearch.owner == owner,
                WorkspaceSavedSearch.scope_key == key,
            )
        )
        # A reader could previously save equivalent searches independently. Keep
        # their IDs, created dates and remove actions without making another copy.
        row.scope_key = evidence.digest([key, row.id]) if existing else key
        db.flush()
    old = db.scalars(
        select(WorkspaceInvestigation)
        .where(
            WorkspaceInvestigation.owner == owner,
            WorkspaceInvestigation.saved_search_id.is_(None),
        )
        .order_by(WorkspaceInvestigation.created_at, WorkspaceInvestigation.id)
        .with_for_update()
    ).all()
    for item in old:
        convert(db, item)
    return bool(searches or old)


def find_or_create(db, owner, context, matter_id=None, created_at=None):
    context = {**context, "position": rerun_position(context["position"])}
    key = search_key(context, matter_id)
    values = dict(owner=owner, context=context, matter_id=matter_id, scope_key=key)
    if created_at is not None:
        values["created_at"] = created_at
    model = WorkspaceSavedSearch
    db.execute(
        insert(model)
        .values(**values)
        .on_conflict_do_nothing(index_elements=["owner", "scope_key"])
    )
    return db.scalars(
        select(model).where(model.owner == owner, model.scope_key == key)
    ).one()


def convert(db, item):
    """Keep the original save intact. A removed converted item stays removed."""
    if item.saved_search_id:
        return
    search = find_or_create(db, item.owner, item.context, created_at=item.created_at)
    item.saved_search_id = search.id
    if not item.picks:
        return
    draft = evidence.empty()
    context = schemas.Context.model_validate(item.context)
    cid = evidence.add_context(draft, context)
    for pick in item.picks:
        group = schemas.Selection(
            context=context,
            source_version=item.source_version,
            ids=[pick["id"]],
            mode="selected",
        )
        try:
            evidence.add_groups(db, draft, [group], [], item.owner)
        except HTTPException as exc:
            if exc.status_code not in {400, 404, 409, 422}:
                raise
            # The old save only stored the displayed title, detail and row ID.
            # Preserve all three when that exact source version cannot be read.
            key = evidence.digest([cid, item.source_version, pick["id"]])
            draft["findings"].append(
                evidence.safe_finding(
                    {
                        "id": key,
                        "source_id": pick["id"],
                        "context_ids": [cid],
                        "kind": "saved_row",
                        "title": pick["title"],
                        "fields": {"detail": pick["detail"]}
                        if pick.get("detail")
                        else {},
                        "qualifications": ["No public link held for this source"],
                    }
                )
            )
    group_info = {"context_id": cid, "source_version": item.source_version}
    if group_info not in draft["groups"]:
        draft["groups"].append(group_info)
    report = WorkspaceReport(
        owner=item.owner,
        title=context.question or "Report draft",
        status="draft",
        revision=1,
        latest_version=0,
        created_at=item.created_at,
        updated_at=item.created_at,
        finding_count=evidence.count_findings(draft),
        draft=draft,
    )
    db.add(report)
    db.flush()
    item.report_id = report.id
