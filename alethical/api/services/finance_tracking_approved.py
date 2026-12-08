"""Track authoritative Schedule B2B rows separately from ordinary expense records."""

from collections import Counter, defaultdict
from datetime import UTC, datetime
from hashlib import sha256
import json
from uuid import UUID, uuid4

from sqlalchemy import func, select, text, delete, tuple_, or_, cast, Text
from sqlalchemy.dialects.postgresql import ARRAY

from alethical.api.services import (
    finance_tracking_accounts as accounts,
    finance_tracking_sources as sources,
)
from alethical.api.services.finance_approved_spending import current_reports
from alethical.db import models as m
from alethical.db.approved_spending import (
    ApprovedCatalogue,
    ApprovedReport as Report,
    ApprovedRow as Row,
)
from alethical.pipeline.party_approved_index import effective_catalogue

DATASET = "party_approved_spending"
LOCK = 610312263100


def lock(db, shared=False):
    statement = (
        "SELECT pg_advisory_xact_lock_shared(:key)"
        if shared
        else "SELECT pg_advisory_xact_lock(:key)"
    )
    db.execute(text(statement), {"key": LOCK})


def _reports(db, payer, year, *, excluding_batch=None, selected_batches=None):
    query = select(Report).where(Report.payer == payer, Report.year == year)
    if excluding_batch is not None:
        query = query.where(Report.batch_id != excluding_batch)
    held = db.scalars(query.order_by(Report.indexed_at.desc(), Report.id.desc())).all()
    editions = effective_catalogue(
        db,
        year=year,
        payer=payer,
        excluding_batch=excluding_batch,
        selected_batches=selected_batches,
    )
    return current_reports(editions, held)


def _names(db, watch):
    if watch.role != "vendor":
        return set()
    if watch.subject_kind == "spelling":
        return {watch.subject_key}
    from alethical.api.services.finance_tracking import reviewed

    entity = sources.entity_for(db, watch.subject_key)
    if not entity:
        return set()
    ids = {entity.id, *sources.identities._merged_in(db, entity.id)}
    return {p.name for p in reviewed().vendor_aliases if p.entity_id in ids}


def _reason(watch, payer, row, vendors):
    if watch.role == "committee":
        if watch.subject_key == payer:
            return "paying_party"
        if watch.subject_key == row.candidate:
            return "beneficiary"
    if watch.role == "treasurer" and accounts.officer_proof(
        watch.subject_key, payer, row.reported_date
    ):
        return "treasurer"
    if watch.role == "vendor" and row.vendor in vendors:
        return "vendor"
    return None


def _sync(
    db,
    watch,
    payer,
    year,
    ids,
    status,
    observed,
    *,
    baseline=False,
    batch=None,
    catalogue_batch=None,
    restore=False,
):
    from alethical.api.services.finance_tracking import Activity

    if watch.role not in {"committee", "vendor", "treasurer"}:
        return
    names = _names(db, watch)
    rows = (
        select(Report, Row).join(Row, Row.filing == Report.id).where(Report.id.in_(ids))
    )
    if watch.role == "vendor":
        rows = rows.where(Row.vendor.in_(names))
    elif watch.role == "committee" and watch.subject_key != payer:
        rows = rows.where(Row.candidate == watch.subject_key)
    elif watch.role == "treasurer" and payer not in {
        a["registration"] for a in accounts.terms(watch.subject_key)
    }:
        return
    prior = db.scalars(
        select(Activity).where(
            Activity.owner == watch.owner,
            Activity.watch_id == watch.id,
            Activity.dataset == DATASET,
            Activity.active,
            Activity.record["paying_party_registration"].astext == payer,
            Activity.record["filing_year"].astext == str(year),
        )
    )
    old = {(r.fingerprint, r.occurrence): r for r in prior}
    counts = Counter()
    for report, row in db.execute(
        rows.order_by(Report.period_end, Report.id, Row.ordinal)
    ):
        reason = _reason(watch, payer, row, names)
        if not reason:
            continue
        money = {
            "paying_party_registration": payer,
            "beneficiary_registration": row.candidate,
            "beneficiary": row.candidate_name,
            "payer": report.payer_name,
            "payee": row.vendor,
            "transaction_date": row.reported_date.isoformat(),
            "purpose": row.purpose,
            "amount": str(row.total),
            "paid": str(row.paid),
            "unpaid_amount": str(row.unpaid),
            "filing_year": year,
        }
        fingerprint = sha256(json.dumps(money, sort_keys=True).encode()).hexdigest()
        counts[fingerprint] += 1
        count = counts[fingerprint]
        if old.pop((fingerprint, count), None):
            continue
        replay_query = select(Activity).where(
            Activity.owner == watch.owner,
            Activity.watch_id == watch.id,
            Activity.dataset == DATASET,
            Activity.fingerprint == fingerprint,
            Activity.occurrence == count,
            Activity.kind.in_(["new", "history"]),
        )
        if restore:
            # A surviving earlier filing can be the first source for a repeated row.
            # Keep its original notification and observation date.
            replay_query = replay_query.join(Report, Report.id == Activity.version_key)
        else:
            replay_query = replay_query.where(Activity.version_key == report.id)
        replay = db.scalar(
            replay_query.order_by(Activity.observed_at.desc(), Activity.id).limit(1)
        )
        if replay:
            replay.active = True
            continue
        record = {
            **money,
            "watch_role": watch.role,
            "tracking_batch": str(batch) if batch else None,
            "tracking_catalogue_batch": str(catalogue_batch)
            if catalogue_batch
            else None,
            "event_key": f"{DATASET}:{fingerprint}:{count}",
            "dataset": DATASET,
            "source_version": report.doc_hash,
            "source_url": report.source_url.split("#")[0] + f"#page={row.page}",
            "row_number": row.line,
            "payer_path": sources.committee_path(payer),
            "payee_path": sources.name_path(row.vendor, "vendor"),
            "beneficiary_path": sources.committee_path(row.candidate),
            "matched_role": reason,
            "amendment": report.amendment,
        }
        db.add(
            Activity(
                owner=watch.owner,
                id=uuid4(),
                watch_id=watch.id,
                release_id=None,
                version_key=report.id,
                dataset=DATASET,
                fingerprint=fingerprint,
                occurrence=count,
                kind="history" if baseline else "new",
                match=reason,
                active=True,
                alert=not baseline and not watch.paused,
                observed_at=report.indexed_at if restore else observed,
                first_seen=None if baseline else observed,
                record=record,
                last_snapshot_id=UUID(report.doc_hash[:32]),
                last_row_number=row.ordinal,
            )
        )
    if (
        (baseline and not restore)
        or status["missing"]
        or status["overlapping"]
        or not ids
        or not old
    ):
        return
    periods = db.execute(
        select(Report.id, Report.period_start, Report.period_end).where(
            Report.id.in_(ids)
        )
    ).all()
    for held in old.values():
        day = held.record["transaction_date"]
        covering = sorted(
            r.id
            for r in periods
            if r.period_start.isoformat() <= day <= r.period_end.isoformat()
        )
        if not covering:
            continue
        successor = sha256(json.dumps(covering).encode()).hexdigest()
        held.active = False
        if restore:
            continue
        prior_version = db.scalar(
            select(Activity.id)
            .where(
                Activity.owner == watch.owner,
                Activity.watch_id == watch.id,
                Activity.dataset == DATASET,
                Activity.version_key == successor,
                Activity.fingerprint == held.fingerprint,
                Activity.occurrence == held.occurrence,
                Activity.kind == "no_longer_reported",
            )
            .limit(1)
        )
        if prior_version:
            continue
        db.add(
            Activity(
                owner=watch.owner,
                id=uuid4(),
                watch_id=watch.id,
                version_key=successor,
                dataset=DATASET,
                fingerprint=held.fingerprint,
                occurrence=held.occurrence,
                kind="no_longer_reported",
                match=held.match,
                active=False,
                alert=not watch.paused,
                observed_at=observed,
                first_seen=held.first_seen,
                previous_id=held.id,
                record={
                    **held.record,
                    "absent_from_editions": covering,
                    "tracking_batch": str(batch) if batch else None,
                    "tracking_catalogue_batch": str(catalogue_batch)
                    if catalogue_batch
                    else None,
                },
                last_snapshot_id=held.last_snapshot_id,
                last_row_number=held.last_row_number,
            )
        )


def seed(db, watch):
    if watch.role == "donor":
        return
    for payer, year, when in db.execute(
        select(Report.payer, Report.year, func.max(Report.indexed_at)).group_by(
            Report.payer, Report.year
        )
    ):
        selected = {}
        ids, status = _reports(db, payer, year, selected_batches=selected)
        _sync(
            db,
            watch,
            payer,
            year,
            ids,
            status,
            when,
            baseline=True,
            catalogue_batch=selected.get(payer),
        )


def published(db, report):
    selected = {}
    ids, status = _reports(db, report.payer, report.year, selected_batches=selected)
    if report.id not in ids:
        return
    first = not db.scalar(
        select(Report.id)
        .where(
            Report.payer == report.payer,
            Report.year == report.year,
            Report.id != report.id,
        )
        .limit(1)
    )
    for watch in db.scalars(
        select(m.FinanceTrackingWatch).where(
            m.FinanceTrackingWatch.role.in_(["vendor", "committee", "treasurer"])
        )
    ):
        _sync(
            db,
            watch,
            report.payer,
            report.year,
            ids,
            status,
            report.indexed_at,
            baseline=first,
            batch=report.batch_id,
            catalogue_batch=selected.get(report.payer),
        )


def subject(db, role, key):
    """Allow a filed account or vendor that appears only on a current approved schedule."""
    if role == "committee":
        paid = select(Report.payer, Report.year).where(Report.payer == key)
        received = (
            select(Report.payer, Report.year)
            .join(Row, Row.filing == Report.id)
            .where(Row.candidate == key)
        )
        periods = paid.union(received)
    else:
        periods = (
            select(Report.payer, Report.year)
            .join(Row, Row.filing == Report.id)
            .where(Row.vendor == key)
            .distinct()
        )
    for payer, year in db.execute(periods):
        ids, _ = _reports(db, payer, year)
        if not ids:
            continue
        if role == "committee":
            if payer == key:
                label = db.scalar(
                    select(Report.payer_name).where(Report.id.in_(ids)).limit(1)
                )
            else:
                label = db.scalar(
                    select(Row.candidate_name)
                    .where(Row.filing.in_(ids), Row.candidate == key)
                    .limit(1)
                )
            if label:
                return key, label, sources.committee_path(key)
        elif db.scalar(
            select(Row.filing).where(Row.filing.in_(ids), Row.vendor == key).limit(1)
        ):
            return key, key, sources.name_path(key, "vendor")
    return None


def catalogue_changed(db, payer, year, checked_at, previous_ids, batch):
    ids, status = _reports(db, payer, year)
    if not ids or set(ids) == set(previous_ids):
        return
    for watch in db.scalars(
        select(m.FinanceTrackingWatch).where(
            m.FinanceTrackingWatch.role.in_(["vendor", "committee", "treasurer"])
        )
    ):
        _sync(
            db,
            watch,
            payer,
            year,
            ids,
            status,
            checked_at,
            baseline=not previous_ids,
            batch=batch,
            catalogue_batch=batch,
        )


def rollback_batch(db, batch, *, apply=False):
    """Plan or undo only this batch. Caller owns the transaction and its commit."""
    lock(db, shared=not apply)
    Activity, Watch = m.FinanceTrackingActivity, m.FinanceTrackingWatch
    editions = db.execute(
        select(Report.id, Report.payer, Report.year).where(Report.batch_id == batch)
    ).all()
    by_scope = defaultdict(list)
    for edition in editions:
        by_scope[edition.payer, edition.year].append(edition.id)
    checks = db.execute(
        select(ApprovedCatalogue.payer, ApprovedCatalogue.year).where(
            ApprovedCatalogue.batch_id == batch
        )
    ).all()
    scopes = {(r.payer, r.year) for r in [*editions, *checks]}
    result = {
        "report_editions": len(editions),
        "payment_rows": db.scalar(
            select(func.count())
            .select_from(Row)
            .join(Report, Row.filing == Report.id)
            .where(Report.batch_id == batch)
        ),
        "catalogue_reads": len(checks),
        "following_entries": 0,
        "following_alerts": 0,
        "payer_years": len(scopes),
    }
    relevant = Watch.role.in_(["vendor", "committee", "treasurer"])
    has_watches = bool(scopes and db.scalar(select(Watch.id).where(relevant).limit(1)))
    recheck = []
    for payer, year in sorted(scopes) if has_watches else []:
        ids = by_scope[payer, year]
        survivors, _ = _reports(db, payer, year, excluding_batch=batch)
        scope = (
            Activity.dataset == DATASET,
            Activity.record["paying_party_registration"].astext == payer,
            Activity.record["filing_year"].astext == str(year),
        )
        # Direct evidence, source editions that established a removal, or the
        # catalogue change that introduced an event can each be rolled back.
        ruled_out = or_(
            Activity.version_key.in_(ids),
            Activity.record["absent_from_editions"].has_any(cast(ids, ARRAY(Text))),
            Activity.record["tracking_batch"].astext == str(batch),
            (Activity.record["tracking_catalogue_batch"].astext == str(batch))
            & Activity.version_key.not_in(survivors),
        )
        affected = select(Activity.owner, Activity.id).where(*scope, ruled_out)
        # A withdrawal points to its own watch's previous evidence. Never leave
        # it linking to a removed observation; no public or private rows escape.
        predicate = or_(
            ruled_out, tuple_(Activity.owner, Activity.previous_id).in_(affected)
        )
        total, alerts = db.execute(
            select(func.count(), func.count().filter(Activity.alert)).where(
                *scope, predicate
            )
        ).one()
        result["following_entries"] += total
        result["following_alerts"] += alerts
        if apply:
            current, _ = _reports(db, payer, year)
            if total or set(current) != set(survivors):
                recheck.append((payer, year))
        if apply and total:
            db.execute(
                delete(Activity)
                .where(*scope, predicate)
                .execution_options(synchronize_session=False)
            )
    if not apply or not scopes:
        return result
    db.execute(delete(Report).where(Report.batch_id == batch))
    db.execute(delete(ApprovedCatalogue).where(ApprovedCatalogue.batch_id == batch))
    # The same global lock is held by publishers and watch changes. Reconnect
    # surviving rows to their earlier observations without issuing fresh alerts.
    observed = datetime.now(UTC)
    watches = list(db.scalars(select(Watch).where(relevant))) if recheck else []
    for payer, year in recheck:
        selected = {}
        surviving, status = _reports(db, payer, year, selected_batches=selected)
        for watch in watches:
            _sync(
                db,
                watch,
                payer,
                year,
                surviving,
                status,
                observed,
                baseline=True,
                restore=True,
                catalogue_batch=selected.get(payer),
            )
    db.flush()
    return result
