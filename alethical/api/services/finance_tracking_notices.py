"""Retain in-app notice versions after a complete Board list or checked amendment."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
import hashlib
from uuid import UUID, uuid4

from pydantic import BaseModel

from sqlalchemy import select, text

from alethical.api.services import (
    finance_tracking_sources as sources,
    finance_tracking_accounts as accounts,
)
from alethical.api.services.committee_notices import latest_notice_copy
from alethical.db import models as m
from alethical.pipeline.campaign_finance_notices import notice_pdf_url

DATASET = "large_contribution_notices"
LOCK_KEY = 610312263099
Notice = m.CampaignFinanceContributionNotice
Watch = m.FinanceTrackingWatch
Activity = m.FinanceTrackingActivity


class NoticeCopy(BaseModel):
    """Only facts required to attribute and display the accepted notice PDF."""

    id: UUID
    document_hash: str
    registration_number: str
    filing_year: int
    notice_period: str
    special_election: bool
    board_notice_id: str
    committee_name_as_listed: str | None
    committee_name_as_filed: str | None
    contributor_name: str | None
    contributor_registration_number: str | None
    amendment_index: int | None
    contribution_date: date
    submitted_on: date | None
    amount: Decimal
    in_kind: bool | None
    loan: bool | None
    in_kind_description: str | None
    first_listed_at: datetime
    accepted_at: datetime


def lock_reader(db):
    db.execute(text("SELECT pg_advisory_xact_lock_shared(:key)"), {"key": LOCK_KEY})


def source_status(db):
    latest = latest_notice_copy(db)
    return {
        "checked_at": latest.fetched_at if latest else None,
        "version": latest.page_sha256 if latest else None,
        "covered_years": latest.covered_years if latest else [],
    }


def _source_url(notice):
    return notice_pdf_url(
        f"{notice.filing_year % 100:02d}",
        notice.notice_period,
        notice.special_election,
        notice.registration_number,
        notice.board_notice_id,
    )


def _notice_key(n):
    return f"{n.registration_number}:{n.filing_year}:{n.notice_period}:{int(n.special_election)}:{n.board_notice_id}"


def _entity_group(db, entity_id):
    entity = sources.entity_for(db, str(entity_id))
    return [entity.id, *sources.identities._merged_in(db, entity.id)] if entity else []


def _registrations(db, ids):
    claim = m.IdentityConfirmation
    return list(
        db.scalars(
            select(claim.record_key).where(
                claim.active, claim.record_kind == "committee", claim.entity_id.in_(ids)
            )
        )
    )


def _giver_matches(db, notice):
    # Notice PDFs use multiple registration-number namespaces, including lobbyists.
    # The same number AND the same registered committee name must be independently held.
    from alethical.api.services.finance_tracking import reviewed

    known = {}
    for proof in reviewed().notice_donors:
        if (
            proof.notice_key == _notice_key(notice)
            and proof.document_hash == notice.document_hash
        ):
            for key in _entity_group(db, proof.entity_id):
                known[("identity", str(key))] = proof.model_dump(mode="json")
    if not notice.contributor_registration_number:
        return known
    filer = m.CampaignFinanceFiler
    pointer = m.CampaignFinanceFilingCurrentSnapshot
    filing = db.scalar(
        select(filer)
        .join(pointer, pointer.snapshot_id == filer.snapshot_id)
        .where(
            pointer.id,
            filer.registration_number == notice.contributor_registration_number,
            filer.name == notice.contributor_name,
            filer.retained_from_snapshot_id.is_(None),
        )
        .limit(1)
    )
    if filing:
        proof = {
            "registration_number": filing.registration_number,
            "registered_name": filing.name,
            "filing_snapshot": str(filing.snapshot_id),
        }
        known[("registration", filing.registration_number)] = proof
        claim = m.IdentityConfirmation
        for cid in db.scalars(
            select(claim.entity_id).where(
                claim.active,
                claim.record_kind == "committee",
                claim.record_key == filing.registration_number,
            )
        ):
            for key in _entity_group(db, cid):
                known.setdefault(("identity", str(key)), proof)
    return known


def _read(db, watch, n, *, baseline, givers):
    fingerprint = hashlib.sha256(_notice_key(n).encode()).hexdigest()
    history = select(Activity).where(
        Activity.owner == watch.owner,
        Activity.watch_id == watch.id,
        Activity.dataset == DATASET,
        Activity.fingerprint == fingerprint,
    )
    version = n.document_hash + ":" + str(n.amendment_index or 0)
    held = db.scalar(history.where(Activity.version_key == version).limit(1))
    if held is not None:
        return
    prior = db.scalar(
        history.order_by(Activity.observed_at.desc(), Activity.id.desc()).limit(1)
    )
    receiver = watch.role == "committee" and watch.subject_key == n.registration_number
    proof = (
        givers.get((watch.subject_kind, watch.subject_key))
        if watch.role == "donor"
        else None
    )
    officer = (
        accounts.officer_proof(watch.subject_key, n.registration_number, n.submitted_on)
        if watch.role == "treasurer"
        else None
    )
    giver = proof is not None
    if not receiver and not giver and not officer and not (prior and prior.active):
        return
    match = (
        "treasurer"
        if officer
        else "receipt"
        if receiver
        else "giver"
        if giver
        else "prior_giver"
    )
    when = n.accepted_at
    record = {
        "watch_role": watch.role,
        "event_key": f"notice:{_notice_key(n)}",
        "dataset": DATASET,
        "source_version": n.document_hash,
        "source_url": _source_url(n),
        "row_number": None,
        "board_notice_id": n.board_notice_id,
        "filing_year": n.filing_year,
        "amendment": n.amendment_index,
        "transaction_date": n.contribution_date.isoformat(),
        "submitted_on": n.submitted_on.isoformat() if n.submitted_on else None,
        "payer": n.contributor_name,
        "payee": n.committee_name_as_filed or n.committee_name_as_listed,
        "payer_path": watch.path if giver else None,
        "payee_path": sources.committee_path(n.registration_number),
        "amount": str(n.amount),
        "in_kind": n.in_kind,
        "loan": n.loan,
        "purpose": n.in_kind_description,
        "counts_toward_payment_total": False,
    }
    if officer:
        record["officer_evidence"] = officer
    if proof:
        record["identity_evidence"] = proof
    kind = "notice"
    notify = not baseline and not watch.paused
    if prior:
        prior.active = False
        changed = any(
            prior.record.get(k) != record[k]
            for k in (
                "payer",
                "payee",
                "amount",
                "transaction_date",
                "in_kind",
                "loan",
                "purpose",
            )
        )
        kind = "notice_correction" if changed else "notice_revision"
        notify = notify and (
            changed or (prior.record.get("amendment") or 0) != (n.amendment_index or 0)
        )
    db.add(
        Activity(
            id=uuid4(),
            owner=watch.owner,
            watch_id=watch.id,
            release_id=None,
            version_key=version,
            dataset=DATASET,
            fingerprint=fingerprint,
            occurrence=1,
            match=match,
            record=record,
            kind=kind,
            active=bool(giver or receiver or officer),
            alert=notify,
            observed_at=when,
            first_seen=n.first_listed_at,
            previous_id=prior.id if prior else None,
            last_snapshot_id=n.id,
            last_row_number=1,
        )
    )


def _valid():
    return select(Notice).where(
        Notice.parse_error.is_(None),
        Notice.document_hash.is_not(None),
        Notice.contribution_date.is_not(None),
        Notice.amount.is_not(None),
    )


def seed(db, watch):
    if watch.role == "vendor" or watch.subject_kind == "spelling":
        return
    # A later, incomplete collector pass can already have rewritten the source row.
    # Seed the last accepted evidence even while that next pass is still in progress.
    stmt = select(Notice.tracking_copy).where(Notice.tracking_copy.is_not(None))
    if watch.role == "treasurer":
        regs = [
            a["registration"]
            for a in accounts.terms(watch.subject_key)
            if a.get("activity_start") and a.get("activity_end")
        ]
        stmt = stmt.where(Notice.registration_number.in_(regs))
    elif watch.role == "committee":
        stmt = stmt.where(Notice.registration_number == watch.subject_key)
    elif watch.subject_kind == "registration":
        stmt = stmt.where(
            Notice.tracking_copy["contributor_registration_number"].astext
            == watch.subject_key
        )
    else:
        from alethical.api.services.finance_tracking import reviewed

        group = _entity_group(db, watch.subject_key)
        hashes = [
            p.document_hash for p in reviewed().notice_donors if p.entity_id in group
        ]
        regs = _registrations(db, group)
        if not hashes and not regs:
            return
        stmt = stmt.where(
            Notice.tracking_copy["document_hash"].astext.in_(hashes)
            | Notice.tracking_copy["contributor_registration_number"].astext.in_(regs)
        )
    for source in db.scalars(stmt):
        notice = NoticeCopy.model_validate(source)
        givers = _giver_matches(db, notice) if watch.role == "donor" else {}
        _read(db, watch, notice, baseline=True, givers=givers)


def completed(db, *, as_of: datetime, amended=None):
    """Serialize accepted source versions with changes to subscriptions."""
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": LOCK_KEY})
    eligible = select(Watch).where(
        Watch.role.in_(["committee", "donor", "treasurer"]),
        Watch.subject_kind != "spelling",
    )
    has_watches = db.scalar(select(eligible.exists()))
    last = latest_notice_copy(db)
    stmt = _valid()
    if amended is not None:
        stmt = stmt.where(Notice.id == amended.id)
    else:
        stmt = stmt.where(Notice.fetched_at <= as_of)
        if last:
            # Failed collection leaves the old complete checkpoint intact. The next
            # success considers those already-held PDFs too, including older gifts.
            stmt = stmt.where(Notice.fetched_at >= last.fetched_at)
    for raw in db.scalars(stmt).yield_per(250):
        source = raw.tracking_copy
        if source and (source["document_hash"], source["amendment_index"]) == (
            raw.document_hash,
            raw.amendment_index,
        ):
            continue
        values = {
            key: getattr(raw, key)
            for key in NoticeCopy.model_fields
            if key != "accepted_at"
        }
        notice = NoticeCopy(**values, accepted_at=as_of)
        raw.tracking_copy = notice.model_dump(mode="json")
        if not has_watches:
            continue
        source_key = _notice_key(notice)
        fp = hashlib.sha256(source_key.encode()).hexdigest()
        earlier = select(Activity.watch_id).where(
            Activity.dataset == DATASET,
            Activity.fingerprint == fp,
            Activity.owner == Watch.owner,
        )
        givers = _giver_matches(db, notice)
        checked_ids = [key for kind, key in givers if kind == "identity"]
        matched = eligible.where(
            (
                (Watch.role == "committee")
                & (Watch.subject_key == notice.registration_number)
            )
            | (
                (Watch.subject_kind == "registration")
                & (Watch.subject_key == notice.contributor_registration_number)
            )
            | ((Watch.subject_kind == "identity") & Watch.subject_key.in_(checked_ids))
            | (Watch.role == "treasurer")
            | Watch.id.in_(earlier)
        )
        for watch in db.scalars(matched):
            _read(db, watch, notice, baseline=last is None, givers=givers)
