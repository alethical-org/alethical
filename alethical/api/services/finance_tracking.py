"""Private payment watches reconciled in the transaction publishing the Board's files."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import Field, field_validator, model_validator
from sqlalchemy import case, delete, func, select, text

from alethical.api.finance_workspace_schemas import Input
from alethical.api.services import finance_tracking_sources as sources
from alethical.api.services import finance_tracking_notices as notices
from alethical.api.services.finance_workspace import owned
from alethical.db import models as m
from alethical.pipeline import campaign_finance as finance

Role = Literal["donor", "vendor", "committee", "treasurer"]
Watch = m.FinanceTrackingWatch
Activity = m.FinanceTrackingActivity


class Create(Input):
    role: Role
    subject_kind: Literal["identity", "registration", "spelling", "officer"]
    subject_key: str = Field(min_length=1, max_length=500)
    mentions: bool = False

    @model_validator(mode="after")
    def allowed(self):
        if (
            not self.subject_key.strip()
            or (self.role == "treasurer") != (self.subject_kind == "officer")
            or (self.role == "committee" and self.subject_kind != "registration")
            or (self.mentions and self.role != "vendor")
            or (self.subject_kind == "registration" and self.role == "vendor")
        ):
            raise ValueError("Choose a valid donor or vendor subscription")
        return self


class Update(Input):
    paused: bool | None = None
    mentions: bool | None = None

    @model_validator(mode="after")
    def changes(self):
        if self.paused is None and self.mentions is None:
            raise ValueError("Choose a tracking change")
        return self


class Proof(Input):
    document_url: str
    locator: str = Field(min_length=1)
    basis: str = Field(min_length=1)

    @field_validator("document_url")
    @classmethod
    def official(cls, url):
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not (parsed.hostname or "").endswith(".mn.gov"):
            raise ValueError("A Minnesota source document is required")
        return url


class VendorAlias(Proof):
    entity_id: UUID
    name: str = Field(min_length=1)


class ShortenedMention(Proof):
    """A shorter bulk description tied by all its fields to a checked original filing."""

    filed_vendor_name: str = Field(min_length=1)
    document_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    term: str = Field(min_length=1)
    source_rows: dict[str, str] = Field(min_length=1)


class Change(Proof):
    """Both coordinates refer to immutable accepted source copies, never a name/amount guess."""

    kind: Literal["correction", "refund", "withdrawal"]
    before_snapshot: UUID
    before_row: int = Field(ge=1)
    after_snapshot: UUID
    after_row: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def valid_rows(self):
        if (self.after_row is None) != (
            self.kind == "withdrawal"
        ) or self.before_snapshot == self.after_snapshot:
            raise ValueError(
                "Name both row versions or the release documenting a withdrawal"
            )
        return self


class NoticeDonor(Proof):
    notice_key: str = Field(min_length=1)
    document_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    entity_id: UUID


class Evidence(Input):
    vendor_aliases: list[VendorAlias]
    changes: list[Change]
    notice_donors: list[NoticeDonor] = Field(default_factory=list)
    shortened_mentions: list[ShortenedMention] = Field(default_factory=list)

    @model_validator(mode="after")
    def unambiguous_evidence(self):
        aliases = [a.name for a in self.vendor_aliases]
        after = [
            (c.after_snapshot, c.after_row)
            for c in self.changes
            if c.after_row is not None
        ]
        notices = [(n.notice_key, n.document_hash) for n in self.notice_donors]
        if any(len(values) != len(set(values)) for values in (aliases, after, notices)):
            raise ValueError(
                "A checked record or vendor spelling cannot identify two different sources"
            )
        return self


@lru_cache(maxsize=1)
def reviewed():
    path = (
        Path(__file__).resolve().parents[2] / "data" / "finance_tracking_evidence.json"
    )
    return Evidence.model_validate_json(path.read_text())


def _lock(db, owner):
    # Mutations see either side of a completed publication, never its half-seeded baseline.
    db.execute(
        text("SELECT pg_advisory_xact_lock_shared(:key)"),
        {"key": finance.PUBLISH_LOCK_KEY},
    )
    notices.lock_reader(db)
    from alethical.api.services import finance_tracking_approved

    finance_tracking_approved.lock(db, shared=True)
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:owner, 49367))"),
        {"owner": owner},
    )


def info(w, db=None):
    fields = {
        k: getattr(w, k)
        for k in (
            "id",
            "role",
            "subject_kind",
            "subject_key",
            "label",
            "path",
            "mentions",
            "paused",
            "created_at",
            "baseline_release_id",
        )
    }
    if db is not None:
        release = db.get_one(m.CampaignFinanceRelease, w.baseline_release_id)
        fields["baseline_at"] = release.published_at or release.fetch_completed_at
    return fields


def create(db, owner, body):
    _lock(db, owner)
    release = finance.live_release(db)
    if release is None:
        raise HTTPException(503, "The published filing baseline is unavailable")
    resolved = sources.subject(
        db,
        release,
        body.role,
        body.subject_kind,
        body.subject_key,
        reviewed().vendor_aliases,
    )
    if not resolved:
        raise HTTPException(404, "This follow is unavailable for the published records")
    key, label, path = resolved
    existing = db.scalar(
        select(Watch).where(
            Watch.owner == owner,
            Watch.role == body.role,
            Watch.subject_kind == body.subject_kind,
            Watch.subject_key == key,
        )
    )
    if existing:
        return info(existing, db)
    watch = Watch(
        owner=owner,
        role=body.role,
        subject_kind=body.subject_kind,
        subject_key=key,
        label=label,
        path=path,
        paused=False,
        mentions=body.mentions,
        baseline_release_id=release.id,
        last_release_id=release.id,
    )
    db.add(watch)
    db.flush()
    reconcile(db, watch, release, baseline=True)
    notices.seed(db, watch)
    from alethical.api.services import finance_tracking_approved

    finance_tracking_approved.seed(db, watch)
    db.commit()
    return info(watch, db)


def update(db, owner, ident, body):
    _lock(db, owner)
    watch = owned(db, Watch, owner, ident, lock=True)
    if body.mentions is not None and watch.mentions != body.mentions:
        if watch.role != "vendor":
            raise HTTPException(422, "Description mentions are available for vendors")
        watch.mentions = body.mentions
        if body.mentions:
            release = finance.live_release(db)
            if release is None:
                raise HTTPException(503, "The published filing baseline is unavailable")
            reconcile(db, watch, release, baseline=True, mentions_only=True)
    if body.paused is not None:
        watch.paused = body.paused
    db.commit()
    return info(watch, db)


def remove(db, owner, ident):
    _lock(db, owner)
    db.execute(delete(Watch).where(Watch.owner == owner, Watch.id == ident))
    db.commit()


def _page(db, statement, limit, offset):
    total = db.scalar(
        select(func.count()).select_from(statement.order_by(None).subquery())
    )
    return db.scalars(statement.limit(limit).offset(offset)).all(), total


def group_key():
    return case(
        (Watch.role == "vendor", "vendors"),
        (Watch.role == "treasurer", "treasurers"),
        (Watch.subject_kind == "registration", "accounts"),
        (Watch.path.startswith("/organizations/"), "orgs"),
        else_="donors",
    )


def watches(db, owner, role, limit, offset, group=None):
    stmt = select(Watch).where(Watch.owner == owner)
    if role:
        stmt = stmt.where(Watch.role == role)
    if group:
        stmt = stmt.where(group_key() == group)
    rows, total = _page(
        db, stmt.order_by(Watch.created_at.desc(), Watch.id.desc()), limit, offset
    )
    return {"items": [info(w, db) for w in rows], "total": total}


def public_record(record):
    """Batch reconciliation identifiers are internal provenance."""
    return {
        k: v
        for k, v in record.items()
        if k not in {"tracking_batch", "tracking_catalogue_batch"}
    }


def activity(db, owner, role, watch_id, alerts_only, limit, offset):
    stmt = (
        select(Activity)
        .join(Watch, (Watch.id == Activity.watch_id) & (Watch.owner == Activity.owner))
        .where(Activity.owner == owner)
    )
    if role:
        stmt = stmt.where(Watch.role == role)
    if watch_id:
        stmt = stmt.where(Activity.watch_id == watch_id)
    if alerts_only:
        stmt = stmt.where(Activity.alert)
    rows, total = _page(
        db,
        stmt.order_by(Activity.observed_at.desc(), Activity.id.desc()),
        limit,
        offset,
    )
    prior_ids = {r.previous_id for r in rows if r.previous_id}
    prior_rows = (
        {
            r.id: public_record(r.record)
            for r in db.scalars(
                select(Activity).where(
                    Activity.owner == owner, Activity.id.in_(prior_ids)
                )
            )
        }
        if prior_ids
        else {}
    )
    items = [
        {
            **public_record(r.record),
            "id": r.id,
            "watch_id": r.watch_id,
            "role": r.record["watch_role"],
            "kind": r.kind,
            "match": r.match,
            "alert": r.alert,
            "active": r.active,
            "first_seen": r.first_seen,
            "observed_at": r.observed_at,
            "previous_id": r.previous_id,
            "previous": prior_rows.get(r.previous_id),
        }
        for r in rows
    ]
    return {"items": items, "total": total, "sources": source_status(db)}


def source_status(db):
    from alethical.db.approved_spending import ApprovedReport

    latest_approved = db.execute(
        select(ApprovedReport.indexed_at, ApprovedReport.id)
        .order_by(ApprovedReport.indexed_at.desc(), ApprovedReport.id.desc())
        .limit(1)
    ).first()
    release = finance.live_release(db)
    manifests = release.file_manifest if release else {}
    from alethical.pipeline.campaign_finance_refresh import state_get

    held = state_get(db, "payment_file_holds") or {}
    return {
        **{
            s.value: {
                "checked_at": manifests.get(s.value, {}).get("copied_at"),
                "check_held": s.value in held,
                "version": str(getattr(release, s.value + "_snapshot_id"))
                if release
                else None,
            }
            for s in m.CampaignFinanceDataset
        },
        "large_contribution_notices": notices.source_status(db),
        "party_approved_spending": {
            "checked_at": latest_approved.indexed_at if latest_approved else None,
            "version": latest_approved.id if latest_approved else None,
        },
    }


def _add(
    db,
    watch,
    release,
    key,
    evidence,
    kind,
    when,
    *,
    previous=None,
    first_seen=None,
    known,
    snapshot_id,
    active=True,
    notify=True,
):
    fp, occurrence, match = key
    existing = known.get((key, active))
    if existing is not None:
        existing.active = active
        if active:
            existing.last_snapshot_id = snapshot_id
            existing.last_row_number = evidence["row_number"]
        return existing
    record = {
        **evidence,
        "event_key": f"{evidence['dataset']}:{fp}:{occurrence}",
        "watch_role": watch.role,
    }
    if previous:
        if kind == "refund":
            record["related_event_key"] = previous.record["event_key"]
        else:
            record["event_key"] = previous.record["event_key"]
    event = Activity(
        id=uuid4(),
        owner=watch.owner,
        watch_id=watch.id,
        release_id=release.id,
        version_key=str(snapshot_id),
        dataset=evidence["dataset"],
        fingerprint=fp,
        occurrence=occurrence,
        match=match,
        record=record,
        kind=kind,
        active=active,
        alert=notify and not watch.paused,
        observed_at=when,
        first_seen=first_seen,
        previous_id=previous.id if previous else None,
        last_snapshot_id=UUID(evidence["source_version"]),
        last_row_number=evidence["row_number"],
    )
    db.add(event)
    return event


def reconcile(
    db, watch, release, *, previous=None, baseline=False, mentions_only=False
):
    proof = reviewed()
    kinds = (
        [sources.DONOR]
        if watch.role == "donor"
        else sources.VENDORS
        if watch.role == "vendor"
        else [sources.DONOR, *sources.VENDORS]
    )
    for kind in kinds:
        dataset = sources.identities._PRINTED[kind].dataset.value
        slot = dataset + "_snapshot_id"
        snapshot_id = getattr(release, slot)
        if previous and getattr(previous, slot) == snapshot_id:
            continue
        snap = db.get(m.CampaignFinanceSnapshot, snapshot_id)
        when = release.published_at or release.fetch_completed_at
        stmt = select(Activity).where(
            Activity.owner == watch.owner,
            Activity.watch_id == watch.id,
            Activity.dataset == dataset,
            Activity.active,
        )
        if mentions_only:
            stmt = stmt.where(Activity.match == "mention")
        elif not watch.mentions:
            stmt = stmt.where(Activity.match == "direct")
        current = {(r.fingerprint, r.occurrence, r.match): r for r in db.scalars(stmt)}
        same_version = select(Activity).where(
            Activity.owner == watch.owner,
            Activity.watch_id == watch.id,
            Activity.dataset == dataset,
            Activity.version_key == str(snapshot_id),
        )
        known = {
            (
                (r.fingerprint, r.occurrence, r.match),
                r.kind not in {"no_longer_reported", "withdrawal"},
            ): r
            for r in db.scalars(same_version)
        }
        old_locs = {
            (r.last_snapshot_id, r.last_row_number): r for r in current.values()
        }
        links = [
            p
            for p in proof.changes
            if p.after_snapshot == snapshot_id
            and (p.before_snapshot, p.before_row) in old_locs
        ]
        # Re-evaluate row-level identity claims against the previous published copy.
        # A newly confirmed old row enters history; revoking a claim is no withdrawal.
        previous_scope = None
        if previous and watch.subject_kind == "identity":
            previous_scope = {
                key
                for key, _ in sources.source_records(
                    db,
                    previous,
                    watch,
                    kind,
                    proof.vendor_aliases,
                    shortened_mentions=proof.shortened_mentions,
                )
            }
        additions = {}
        documented_rows = [p.after_row for p in links if p.after_row is not None]
        documented_rows.extend(sources.carried_numbers(db, kind, snapshot_id, current))
        for key, evidence in sources.source_records(
            db,
            release,
            watch,
            kind,
            proof.vendor_aliases,
            documented_rows=documented_rows,
            shortened_mentions=proof.shortened_mentions,
        ):
            if mentions_only and key[2] != "mention":
                continue
            held = current.pop(key, None)
            if held is not None:
                held.last_snapshot_id = snapshot_id
                held.last_row_number = evidence["row_number"]
            else:
                additions[evidence["row_number"]] = (key, evidence)
        for link in links:
            prior = old_locs[(link.before_snapshot, link.before_row)]
            key = (prior.fingerprint, prior.occurrence, prior.match)
            correction = link.kind in {"correction", "withdrawal"}
            if correction and key not in current:
                continue
            new_key = key
            if link.kind == "withdrawal":
                evidence = dict(prior.record)
            elif link.after_row not in additions:
                continue
            else:
                new_key, evidence = additions.pop(link.after_row)
            evidence["change_evidence"] = link.model_dump(mode="json")
            if correction:
                current.pop(key)
                prior.active = False
            active = link.kind != "withdrawal"
            _add(
                db,
                watch,
                release,
                new_key if active else key,
                evidence,
                link.kind,
                when,
                previous=prior,
                known=known,
                snapshot_id=snapshot_id,
                first_seen=prior.first_seen if correction else when,
                active=active,
                notify=not baseline,
            )
        for key, evidence in additions.values():
            historical = baseline or (
                previous_scope is not None and key in previous_scope
            )
            event_kind = "history" if historical else "new"
            _add(
                db,
                watch,
                release,
                key,
                evidence,
                event_kind,
                when,
                known=known,
                snapshot_id=snapshot_id,
                first_seen=None if historical else when,
                notify=not historical,
            )
        for key, prior in current.items():
            # Absence from a missing coverage year cannot remove a transaction.
            year = prior.record.get("filing_year")
            if (
                year is None
                or not snap.rows_by_year
                or str(year) not in snap.rows_by_year
            ):
                continue
            prior.active = False
            if baseline or (previous_scope is not None and key not in previous_scope):
                continue
            evidence = {**prior.record, "absent_from_source_version": str(snapshot_id)}
            _add(
                db,
                watch,
                release,
                key,
                evidence,
                "no_longer_reported",
                when,
                previous=prior,
                known=known,
                snapshot_id=snapshot_id,
                first_seen=prior.first_seen,
                active=False,
                notify=not baseline,
            )
    watch.last_release_id = release.id


def published(db, release, previous, *, restoring=False):
    # Both publication and pruning already serialize on PUBLISH_LOCK_KEY.
    if previous and all(
        getattr(previous, col) == getattr(release, col)
        for col in finance.RELEASE_SNAPSHOT_COLUMN.values()
    ):
        return
    for watch in db.scalars(select(Watch).order_by(Watch.owner, Watch.id)).yield_per(
        200
    ):
        if watch.last_release_id != release.id:
            reconcile(db, watch, release, previous=previous, baseline=restoring)
