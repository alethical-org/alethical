"""Group only versions of the same source event across one reader's follows."""

from typing import Any

from sqlalchemy import case, func, select, and_

from alethical.api.services import finance_tracking as tracking

Watch, Activity = tracking.Watch, tracking.Activity


def find_watch(db, owner, role, kind, key):
    watch = db.scalar(
        select(Watch).where(
            Watch.owner == owner,
            Watch.role == role,
            Watch.subject_kind == kind,
            Watch.subject_key == key,
        )
    )
    return tracking.info(watch, db) if watch else None


def feed(db, owner, group, summary, history_page, new_page, follows_page):
    group = {
        "pacs": "accounts",
        "candidates": "accounts",
        "parties": "accounts",
        "spellings": "all",
    }.get(group, group)
    group_key = case(
        (Watch.role == "vendor", "vendors"),
        (Watch.role == "treasurer", "treasurers"),
        (Watch.subject_kind == "registration", "accounts"),
        (Watch.path.startswith("/organizations/"), "orgs"),
        else_="donors",
    )
    keys = ("donors", "treasurers", "accounts", "orgs", "vendors")
    group = group if group in keys else "all"
    rows = (
        select(
            Activity.id,
            Activity.observed_at,
            Activity.alert,
            Watch.id.label("watch_id"),
            group_key.label("category"),
            Activity.record["event_key"].astext.label("event_key"),
            Activity.version_key,
            Activity.fingerprint,
            Activity.occurrence,
        )
        .join(Watch, and_(Activity.watch_id == Watch.id, Activity.owner == Watch.owner))
        .where(Activity.owner == owner)
        .subquery()
    )
    versions = (
        rows.c.event_key,
        rows.c.version_key,
        rows.c.fingerprint,
        rows.c.occurrence,
    )
    groups = (
        select(
            *versions,
            func.max(rows.c.observed_at).label("observed"),
            func.bool_or(rows.c.alert).label("fresh"),
            *[func.bool_or(rows.c.category == k).label(k) for k in keys],
        )
        .group_by(*versions)
        .subquery()
    )
    counts = db.execute(
        select(
            func.count(), *[func.count().filter(groups.c[k]) for k in keys]
        ).select_from(groups)
    ).one()
    totals = dict(zip(("all", *keys), counts, strict=True))
    applicable = (
        select(groups) if group == "all" else select(groups).where(groups.c[group])
    )

    def section(fresh, page, size, include):
        matched = applicable.where(groups.c.fresh == fresh)
        count = db.scalar(select(func.count()).select_from(matched.subquery()))
        if not include or not count:
            return {"total": count, "items": []}
        page = min(page, (count + size - 1) // size)
        selected = (
            matched.order_by(
                groups.c.observed.desc(),
                groups.c.event_key,
                groups.c.version_key,
                groups.c.fingerprint,
                groups.c.occurrence,
            )
            .limit(size)
            .offset((page - 1) * size)
            .subquery()
        )
        selected_rows = (
            select(Activity, Watch)
            .join(
                Watch,
                and_(Watch.id == Activity.watch_id, Watch.owner == Activity.owner),
            )
            .join(
                selected,
                and_(
                    Activity.record["event_key"].astext == selected.c.event_key,
                    Activity.version_key == selected.c.version_key,
                    Activity.fingerprint == selected.c.fingerprint,
                    Activity.occurrence == selected.c.occurrence,
                ),
            )
            .where(Activity.owner == owner)
            .order_by(
                selected.c.observed.desc(),
                selected.c.event_key,
                selected.c.version_key,
                selected.c.fingerprint,
                selected.c.occurrence,
                Activity.alert.desc(),
                Activity.match,
                Activity.id,
            )
        )
        out: dict[tuple, dict[str, Any]] = {}
        for a, w in db.execute(selected_rows):
            key = (a.record["event_key"], a.version_key, a.fingerprint, a.occurrence)
            if key not in out:
                prior = (
                    db.get(Activity, (owner, a.previous_id)) if a.previous_id else None
                )
                out[key] = {
                    **tracking.public_record(a.record),
                    "id": str(a.id),
                    "kind": a.kind,
                    "observed_at": a.observed_at,
                    "first_seen": a.first_seen,
                    "reasons": [],
                    "previous": tracking.public_record(prior.record) if prior else None,
                }
            out[key]["reasons"].append(
                {
                    "role": w.role,
                    "match": a.record.get("matched_role", a.match),
                    "label": w.label,
                    "path": w.path,
                    "subject_kind": w.subject_kind,
                }
            )
        return {"total": count, "items": list(out.values()), "page": page}

    size = 5 if summary else 20
    watches = tracking.watches(db, owner, None, size, (follows_page - 1) * size)
    return {
        "watches": watches,
        "counts": totals,
        "sources": tracking.source_status(db),
        "new": section(True, new_page, 3 if summary else 10, True),
        "history": section(False, history_page, 10, not summary),
    }
