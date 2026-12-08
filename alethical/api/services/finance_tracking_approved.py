"""Track authoritative Schedule B2B rows separately from ordinary expense records."""

from collections import Counter
from hashlib import sha256
import json
from uuid import UUID, uuid4

from sqlalchemy import func, select, text

from alethical.api.services import (
    finance_tracking_accounts as accounts,
    finance_tracking_sources as sources,
)
from alethical.api.services.finance_approved_spending import current_reports
from alethical.db import models as m
from alethical.db.approved_spending import ApprovedReport as Report, ApprovedRow as Row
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


def _reports(db, payer, year):
    held = db.scalars(
        select(Report)
        .where(Report.payer == payer, Report.year == year)
        .order_by(Report.indexed_at.desc(), Report.id.desc())
    ).all()
    return current_reports(effective_catalogue(db, year=year, payer=payer), held)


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


def _sync(db, watch, payer, year, ids, status, observed, *, baseline=False):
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
        replay = db.scalar(
            select(Activity)
            .where(
                Activity.owner == watch.owner,
                Activity.watch_id == watch.id,
                Activity.dataset == DATASET,
                Activity.version_key == report.id,
                Activity.fingerprint == fingerprint,
                Activity.occurrence == count,
                Activity.kind.in_(["new", "history"]),
            )
            .limit(1)
        )
        if replay:
            replay.active = True
            continue
        record = {
            **money,
            "watch_role": watch.role,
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
                observed_at=observed,
                first_seen=None if baseline else observed,
                record=record,
                last_snapshot_id=UUID(report.doc_hash[:32]),
                last_row_number=row.ordinal,
            )
        )
    if baseline or status["missing"] or status["overlapping"] or not ids:
        return
    successor = sha256(json.dumps(sorted(ids)).encode()).hexdigest()
    for held in old.values():
        held.active = False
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
                record={**held.record, "absent_from_editions": ids},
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
        ids, status = _reports(db, payer, year)
        _sync(db, watch, payer, year, ids, status, when, baseline=True)


def published(db, report):
    ids, status = _reports(db, report.payer, report.year)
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


def catalogue_changed(db, payer, year, checked_at, previous_ids):
    ids, status = _reports(db, payer, year)
    if not ids or set(ids) == set(previous_ids):
        return
    for watch in db.scalars(
        select(m.FinanceTrackingWatch).where(
            m.FinanceTrackingWatch.role.in_(["vendor", "committee", "treasurer"])
        )
    ):
        _sync(
            db, watch, payer, year, ids, status, checked_at, baseline=not previous_ids
        )
