"""Named-account workspace writes and reads. No private object is looked up by ID alone."""

from __future__ import annotations

from base64 import urlsafe_b64decode, urlsafe_b64encode
from copy import deepcopy
from datetime import datetime, timezone
import json
from uuid import UUID

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import case, func, literal, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from alethical.api import finance_workspace_schemas as schemas
from alethical.api.services import committee_finance
from alethical.api.services import finance_workspace_evidence as evidence
from alethical.api.services.finance_workspace_subjects import observation
from alethical.db.models import (
    FinanceTrackingWatch,
    WorkspaceInvestigation as Investigation,
    WorkspaceMatter as Matter,
    WorkspaceReport as Report,
    WorkspaceReportVersion as Version,
    WorkspaceRequest as Receipt,
    WorkspaceSavedSearch as Search,
    WorkspaceWatchlist as Watch,
    WorkspaceWatchSubject as Subject,
)


def now():
    return datetime.now(timezone.utc)


def not_found():
    return HTTPException(404, "This record is not held")


def conflict():
    return HTTPException(409, "This draft or source changed. Reload it and try again.")


def mutate(db: Session, owner, operation, body, work):
    """Atomic receipt and changes; recover a concurrent retry under a fresh snapshot."""
    fingerprint = evidence.digest([operation, body.model_dump(mode="json")])
    for attempt in range(3):
        try:
            committee_finance.pin_to_one_view(db)
            inserted = db.scalar(
                insert(Receipt)
                .values(owner=owner, id=body.request_id, digest=fingerprint, result={})
                .on_conflict_do_nothing(index_elements=["owner", "id"])
                .returning(Receipt.id)
            )
            receipt = db.get(Receipt, (owner, body.request_id))
            if inserted is None:
                if not receipt or receipt.digest != fingerprint:
                    raise conflict()
                result = receipt.result
            else:
                result = jsonable_encoder(work())
                receipt.result = result
            db.commit()
            return result
        except DBAPIError as error:
            db.rollback()
            if getattr(error.orig, "sqlstate", None) not in {"40001", "40P01"}:
                raise
            if attempt == 2:
                raise conflict() from error
        except Exception:
            db.rollback()
            raise


def owned(db, model, owner, ident, *, lock=False):
    statement = select(model).where(model.owner == owner, model.id == ident)
    if lock:
        statement = statement.with_for_update()
    item = db.scalar(statement)
    if item is None:
        raise not_found()
    return item


def matter_exists(db, owner, ident):
    if ident is not None:
        owned(db, Matter, owner, ident)


def page(db, model, owner, limit, cursor, payload, *, filters=(), tag=""):
    col = Report.updated_at if model is Report else model.created_at
    query = select(model).where(model.owner == owner, *filters)
    key = evidence.digest([owner, model.__tablename__, tag])[:16]
    return result_page(
        db,
        query,
        col,
        model.id,
        key,
        limit,
        cursor,
        lambda row: (payload(row[0]), getattr(row[0], col.key), row[0].id),
    )


def result_page(db, query, date_column, id_column, key, limit, cursor, read):
    if cursor:
        try:
            marker, day, ident = json.loads(urlsafe_b64decode(cursor))
            stamp = datetime.fromisoformat(day)
            if marker != key or stamp.tzinfo is None:
                raise ValueError
            query = query.where(
                tuple_(date_column, id_column) < tuple_(stamp, UUID(ident))
            )
        except (TypeError, ValueError, UnicodeError) as exc:
            raise HTTPException(422, "Invalid list position") from exc
    rows = db.execute(
        query.order_by(date_column.desc(), id_column.desc()).limit(limit + 1)
    ).all()
    items = [read(row) for row in rows[:limit]]
    next_cursor = None
    if len(rows) > limit:
        _, stamp, ident = items[-1]
        next_cursor = urlsafe_b64encode(
            json.dumps([key, stamp.isoformat(), str(ident)]).encode()
        ).decode()
    return {"items": [item[0] for item in items], "next_cursor": next_cursor}


def saved_reports(db, owner, limit, cursor=None):
    query = (
        select(Report, Version)
        .join(
            Version,
            (Version.owner == Report.owner)
            & (Version.report_id == Report.id)
            & (Version.version == Report.latest_version),
        )
        .where(Report.owner == owner)
    )

    def read(row):
        report, version = row
        item = {
            **summary(report),
            "title": version.title,
            "status": "saved",
            "updated_at": version.as_of,
            "finding_count": version.finding_count,
        }
        return item, version.as_of, report.id

    page_data = result_page(
        db,
        query,
        Version.as_of,
        Report.id,
        evidence.digest([owner, "saved"])[:16],
        limit,
        cursor,
        read,
    )
    if page_data["items"]:
        items = {item["id"]: item for item in page_data["items"]}
        rows = db.execute(
            select(Version.report_id, Version.version, Version.as_of)
            .where(Version.owner == owner, Version.report_id.in_(items))
            .order_by(Version.report_id, Version.version.desc())
        )
        for report_id, version, as_of in rows:
            items[report_id].setdefault("versions", []).append(
                {"version": version, "as_of": as_of}
            )
    return page_data


def search_info(item):
    return {
        "id": item.id,
        "context": item.context,
        "matter_id": item.matter_id,
        "saved_at": item.created_at,
    }


def save_search(db, owner, body):
    matter_exists(db, owner, body.matter_id)
    item = Search(
        owner=owner,
        context=body.context.model_dump(mode="json"),
        matter_id=body.matter_id,
    )
    db.add(item)
    db.flush()
    return search_info(item)


def investigation_info(item):
    return {
        "id": item.id,
        "context": item.context,
        "source_version": item.source_version,
        "picks": item.picks,
        "scroll_y": item.scroll_y,
        "saved_at": item.created_at,
    }


def save_investigation(db, owner, body):
    item = Investigation(
        owner=owner,
        context=body.context.model_dump(mode="json"),
        source_version=body.source_version,
        picks=[row.model_dump(exclude_none=True) for row in body.picks],
        scroll_y=body.scroll_y,
    )
    db.add(item)
    db.flush()
    return investigation_info(item)


def is_followed_race():
    return Search.context["scope"]["kind"].as_string() == "race_watch"


def investigation_library(db, owner, limit, cursor):
    # Window counts cover matching titles beyond this page. Only the first pick
    # is needed to tell two saves apart; the detail route loads the full set.
    saved = select(
        Investigation.id.label("id"),
        Investigation.created_at.label("saved_at"),
        Investigation.context.label("context"),
        literal("investigation").label("kind"),
        func.jsonb_array_length(Investigation.picks).label("pick_count"),
        Investigation.picks[0]["title"].as_string().label("first_pick"),
        func.count()
        .over(partition_by=Investigation.context["question"].as_string())
        .label("twins"),
    ).where(Investigation.owner == owner)
    follows = select(
        Search.id,
        Search.created_at,
        Search.context,
        literal("race"),
        literal(0),
        literal(None),
        literal(0),
    ).where(Search.owner == owner, is_followed_race())
    records = saved.union_all(follows).subquery()

    def read(row):
        return dict(row._mapping), row.saved_at, row.id

    return result_page(
        db,
        select(records),
        records.c.saved_at,
        records.c.id,
        evidence.digest([owner, "investigation-library"])[:16],
        limit,
        cursor,
        read,
    )


def summary(item):
    return {
        "id": item.id,
        "title": item.title,
        "status": item.status,
        "revision": item.revision,
        "latest_version": item.latest_version or None,
        "updated_at": item.updated_at,
        "matter_id": item.matter_id,
        "finding_count": item.finding_count,
    }


def home(db, owner):
    search_count, report_count, investigation_count, followed_count, tracking_count = (
        db.execute(
            select(
                select(func.count())
                .select_from(Search)
                .where(Search.owner == owner, is_followed_race().is_not(True))
                .scalar_subquery(),
                select(func.count())
                .select_from(Report)
                .where(Report.owner == owner)
                .scalar_subquery(),
                select(func.count())
                .select_from(Investigation)
                .where(Investigation.owner == owner)
                .scalar_subquery(),
                select(func.count())
                .select_from(Search)
                .where(Search.owner == owner, is_followed_race())
                .scalar_subquery(),
                select(func.count())
                .select_from(FinanceTrackingWatch)
                .where(FinanceTrackingWatch.owner == owner)
                .scalar_subquery(),
            )
        ).one()
    )

    def recent(where):
        return [
            summary(r)
            for r in db.scalars(
                select(Report)
                .where(Report.owner == owner, where)
                .order_by(Report.updated_at.desc(), Report.id.desc())
                .limit(5)
            )
        ]

    return {
        "following_count": tracking_count,
        "saved_search_count": search_count,
        "report_count": report_count + investigation_count + followed_count,
        "recent_drafts": recent(Report.status == "draft"),
        "recent_versions": saved_reports(db, owner, 5)["items"],
    }


def version_info(v):
    return {
        "version": v.version,
        "title": v.title,
        "finding_count": v.finding_count,
        "as_of": v.as_of,
    }


def version_row(db, report, num):
    row = db.get(Version, (report.owner, report.id, num))
    if not row:
        raise not_found()
    return row


def detail(db, report, version=None, mutation=None, *, include_excluded=False):
    if version is None and report.status == "saved":
        version = report.latest_version
    query = select(Version.version, Version.title, Version.finding_count, Version.as_of)
    if version is not None:
        # The version picker needs only headers. Read the requested snapshot in
        # the same round trip and leave every other version's large JSON in storage.
        query = query.add_columns(
            case((Version.version == version, Version.snapshot)).label("snapshot")
        )
    history = db.execute(
        query.where(
            Version.owner == report.owner, Version.report_id == report.id
        ).order_by(Version.version.desc())
    ).all()
    if version is not None:
        selected = next((r for r in history if r.version == version), None)
        if selected is None:
            raise not_found()
        result = {
            **summary(report),
            **selected.snapshot,
            "version": selected.version,
            "as_of": selected.as_of,
            "status": "saved",
        }
    else:
        result = {**summary(report), **report.draft, "version": None, "as_of": None}
    computed, kinds = evidence.totals(result)
    result.update(
        totals=computed, export_kinds=kinds, versions=[version_info(r) for r in history]
    )
    result.pop("groups", None)
    result.pop("bulk_summary", None)
    if not include_excluded:
        result.pop("excluded_members", None)
    if mutation:
        result["mutation"] = mutation
    return result


def report_options(db, owner, body):
    committee_finance.pin_to_one_view(db)
    draft = evidence.empty()
    if body.report_id:
        target = owned(db, Report, owner, body.report_id)
        if target.status != "draft" or target.revision != body.expected_revision:
            raise conflict()
        draft = deepcopy(target.draft)
    evidence.add_groups(db, draft, body.groups, [], owner)
    totals, kinds = evidence.totals(draft)
    return {
        "count": evidence.count_findings(draft),
        "export_kinds": kinds,
        "totals": totals,
    }


def assemble_report(db, owner, body):
    if body.report_id:
        saved = edit(
            db,
            owner,
            body.report_id,
            schemas.EditDraft(
                request_id=body.request_id,
                expected_revision=body.expected_revision,
                add_groups=body.groups,
            ),
        )
    else:
        saved = create_report(
            db,
            owner,
            schemas.CreateReport(
                request_id=body.request_id, title=body.title, groups=body.groups
            ),
        )
    return freeze(
        db,
        owner,
        saved["id"],
        schemas.SaveVersion(
            request_id=body.request_id, expected_revision=saved["revision"]
        ),
    )


def create_report(db, owner, body):
    matter_exists(db, owner, body.matter_id)
    draft = evidence.empty()
    counts = evidence.add_groups(db, draft, body.groups, body.contexts, owner)
    report = Report(
        owner=owner,
        title=body.title,
        matter_id=body.matter_id,
        status="draft",
        revision=1,
        latest_version=0,
        updated_at=now(),
        finding_count=evidence.count_findings(draft),
        draft=draft,
    )
    db.add(report)
    db.flush()
    return detail(db, report, mutation=counts)


def edit(db, owner, report_id, body):
    report = owned(db, Report, owner, report_id, lock=True)
    if report.revision != body.expected_revision or report.status != "draft":
        raise conflict()
    draft = deepcopy(report.draft)
    remove = set(body.remove_finding_ids)
    from alethical.api.services import finance_large_evidence as bulk

    removed_members = (
        bulk.remove_members(db, owner, draft, remove)
        if draft.get("evidence_sets")
        else set()
    )
    if not remove.issubset({f["id"] for f in draft["findings"]} | removed_members):
        raise HTTPException(422, "An item does not belong to this draft")
    draft["findings"] = [f for f in draft["findings"] if f["id"] not in remove]
    if remove and draft.get("evidence_sets"):
        bulk.prepare_summary(db, owner, draft)
    counts = evidence.add_groups(db, draft, body.add_groups, body.contexts, owner)
    counts["removed"] = len(remove)
    if body.title is not None:
        report.title = body.title
    if "matter_id" in body.model_fields_set:
        matter_exists(db, owner, body.matter_id)
        report.matter_id = body.matter_id
    report.draft = draft
    report.finding_count = evidence.count_findings(draft)
    report.status = "draft"
    report.revision += 1
    report.updated_at = now()
    db.flush()
    return detail(db, report, mutation=counts)


def delete_draft(db, owner, ident, expected_revision):
    report = owned(db, Report, owner, ident, lock=True)
    if (
        report.status != "draft"
        or report.revision != expected_revision
        or report.latest_version != 0
    ):
        raise conflict()
    saved_versions = select(Version.version).where(
        Version.owner == owner, Version.report_id == ident
    )
    if db.scalar(select(saved_versions.exists())):
        raise conflict()
    db.delete(report)
    return {"deleted": True}


def changes(db, owner, ident, number):
    committee_finance.pin_to_one_view(db)
    report = owned(db, Report, owner, ident)
    version = version_row(db, report, number)
    _, diff, gaps, checked = evidence.updated(db, version.snapshot)
    return {
        "base_version": number,
        "checked_at": now(),
        "checked_revision": checked,
        "changes": diff,
        "gaps": gaps,
    }


def freeze(db, owner, ident, body):
    report = owned(db, Report, owner, ident, lock=True)
    if report.revision != body.expected_revision:
        raise conflict()
    draft = deepcopy(report.draft)
    if body.checked_revision is not None:
        if report.status != "saved" or body.base_version != report.latest_version:
            raise conflict()
        frozen = version_row(db, report, body.base_version).snapshot
        draft, diff, _, checked = evidence.updated(db, frozen)
        if checked != body.checked_revision or not any(
            c["status"] == "changed" for c in diff
        ):
            raise conflict()
        draft["changes"] = diff
    elif body.base_version is not None or report.status != "draft":
        raise conflict()
    numbered = report.latest_version + 1
    stamp = now()
    snapshot = {
        **draft,
        "title": report.title,
        "matter_id": str(report.matter_id) if report.matter_id else None,
        "finding_count": evidence.count_findings(draft),
    }
    item = Version(
        owner=owner,
        report_id=ident,
        version=numbered,
        as_of=stamp,
        title=report.title,
        finding_count=evidence.count_findings(draft),
        snapshot=snapshot,
    )
    report.latest_version = numbered
    report.status = "saved"
    report.updated_at = stamp
    report.revision += 1
    report.finding_count = evidence.count_findings(draft)
    report.draft = draft
    db.add(item)
    db.flush()
    return detail(db, report, item.version)


def matter_info(item, count=0):
    return {
        "id": item.id,
        "name": item.name,
        "type": item.type,
        "parent_client_id": item.parent_client_id,
        "created_at": item.created_at,
        "report_count": count,
    }


def matter_counts(db, owner, ids):
    return (
        dict(
            db.execute(
                select(Report.matter_id, func.count())
                .where(Report.owner == owner, Report.matter_id.in_(ids))
                .group_by(Report.matter_id)
            ).all()
        )
        if ids
        else {}
    )


def matters(db, owner, limit, cursor):
    result = page(db, Matter, owner, limit, cursor, matter_info)
    counts = matter_counts(db, owner, [m["id"] for m in result["items"]])
    for item in result["items"]:
        item["report_count"] = counts.get(item["id"], 0)
    return result


def create_matter(db, owner, body):
    if body.parent_client_id:
        parent = owned(db, Matter, owner, body.parent_client_id)
        if body.type == "client" or parent.type != "client":
            raise HTTPException(422, "Choose a client as the parent")
    item = Matter(
        owner=owner,
        name=body.name,
        type=body.type,
        parent_client_id=body.parent_client_id,
    )
    db.add(item)
    db.flush()
    return matter_info(item)


def matter_detail(db, owner, ident):
    item = owned(db, Matter, owner, ident)
    kids = db.scalars(
        select(Matter)
        .where(Matter.owner == owner, Matter.parent_client_id == ident)
        .order_by(Matter.name, Matter.id)
    ).all()
    counts = matter_counts(db, owner, [k.id for k in kids])
    reports = [
        summary(x)
        for x in db.scalars(
            select(Report)
            .where(Report.owner == owner, Report.matter_id == ident)
            .order_by(Report.updated_at.desc())
        )
    ]
    searches = [
        search_info(x)
        for x in db.scalars(
            select(Search)
            .where(Search.owner == owner, Search.matter_id == ident)
            .order_by(Search.created_at.desc())
        )
    ]
    return {
        **matter_info(item, len(reports)),
        "children": [matter_info(k, counts.get(k.id, 0)) for k in kids],
        "reports": reports,
        "saved_searches": searches,
    }


def watch_info(item, count=0):
    return {
        "id": item.id,
        "name": item.name,
        "revision": item.revision,
        "created_at": item.created_at,
        "subject_count": count,
    }


def watchlists(db, owner, limit, cursor):
    result = page(db, Watch, owner, limit, cursor, watch_info)
    ids = [w["id"] for w in result["items"]]
    if ids:
        counts = dict(
            db.execute(
                select(Subject.watchlist_id, func.count())
                .where(Subject.owner == owner, Subject.watchlist_id.in_(ids))
                .group_by(Subject.watchlist_id)
            ).all()
        )
        for item in result["items"]:
            item["subject_count"] = counts.get(item["id"], 0)
    return result


def create_watch(db, owner, body):
    item = Watch(owner=owner, name=body.name, revision=1)
    db.add(item)
    db.flush()
    return watch_info(item)


def watch_detail(db, owner, ident):
    watch = owned(db, Watch, owner, ident)
    subjects = []
    updates = []
    gaps = []
    for row in db.scalars(
        select(Subject)
        .where(Subject.owner == owner, Subject.watchlist_id == ident)
        .order_by(Subject.added_at, Subject.subject_id)
    ):
        ref = {"kind": row.kind, "id": row.subject_id}
        subjects.append(
            {**ref, "label": row.label, "path": row.path, "added_at": row.added_at}
        )
        current = observation(db, row.kind, row.subject_id)
        if current is None:
            gaps.append(f"Current records for {row.label} are unavailable")
        elif current["hash"] != row.baseline["hash"]:
            stamp = current["observed_at"]
            if stamp and datetime.fromisoformat(stamp) > row.added_at:
                updates.append(
                    {
                        "subject": ref,
                        "title": f"Updated record for {row.label}",
                        "observed_at": stamp,
                        "path": row.path,
                        "citation": current["citation"],
                    }
                )
            else:
                gaps.append(f"The change date for {row.label} is unavailable")
    return {
        **watch_info(watch, len(subjects)),
        "subjects": subjects,
        "updates": sorted(updates, key=lambda u: u["observed_at"], reverse=True),
        "gaps": gaps,
    }


def add_subject(db, owner, ident, body):
    watch = owned(db, Watch, owner, ident, lock=True)
    subject = body.subject
    if db.get(Subject, (owner, ident, subject.kind, subject.id)):
        return watch_detail(db, owner, ident)
    if watch.revision != body.expected_revision:
        raise conflict()
    seen = observation(db, subject.kind, subject.id)
    if seen is None:
        raise not_found()
    db.add(
        Subject(
            owner=owner,
            watchlist_id=ident,
            kind=subject.kind,
            subject_id=subject.id,
            label=seen["label"],
            path=seen["path"],
            added_at=now(),
            baseline=seen,
        )
    )
    watch.revision += 1
    db.flush()
    return watch_detail(db, owner, ident)


def start_draft(db, owner, ident, body):
    report = owned(db, Report, owner, ident, lock=True)
    if report.status == "draft" or report.revision != body.expected_revision:
        raise conflict()
    original = version_row(db, report, body.base_version).snapshot
    report.draft = {
        k: deepcopy(original[k])
        for k in (
            "contexts",
            "findings",
            "groups",
            "gaps",
            "evidence_sets",
            "bulk_summary",
            "excluded_members",
        )
        if k in original
    }
    report.title = original["title"]
    report.matter_id = UUID(original["matter_id"]) if original["matter_id"] else None
    report.finding_count = evidence.count_findings(report.draft)
    report.status = "draft"
    report.revision += 1
    report.updated_at = now()
    db.flush()
    return detail(db, report)
