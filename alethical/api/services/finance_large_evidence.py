"""Freeze a complete result in bounded batches; publish it only after the last row.

A second request, or a restarted process, may claim the unfinished set. PostgreSQL
serializes builders for one set; a process loss rolls back the partial collection.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import json
import logging
from threading import Lock
from uuid import UUID
import zlib

from fastapi import HTTPException
from sqlalchemy import exists, func, insert, not_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import aliased

from alethical.api.services import committee_finance
from alethical.api.services import finance_workspace_evidence as evidence
from alethical.db.models import (
    WorkspaceEvidenceSet as FrozenSet,
    WorkspaceEvidenceMember as Member,
)
from alethical.db.session import get_session_factory

log = logging.getLogger(__name__)
KINDS = {"payment": 1, "chart": 2, "filing_changes": 4}
executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="finance-evidence")
_pending = set()
_guard = Lock()


def key_hash(key):
    return sha256(key.encode()).hexdigest()


def status(row):
    return {
        "id": row.id,
        "status": row.status,
        "finding_count": row.finding_count,
        "error": row.error,
    }


def require(db, owner, ident):
    row = db.get(FrozenSet, (owner, ident))
    if row is None:
        raise HTTPException(404, "This evidence set is not held")
    return row


def prepare(db, owner, body):
    scope = body.context.scope
    if scope.get("kind") not in {
        "research",
        "payee",
        "purpose",
        "role_records",
        "dashboard_ranking",
        "vendor_combined",
    }:
        raise HTTPException(422, "This source does not use large collections")
    fp = evidence.digest([scope, body.source_version])
    db.execute(
        pg_insert(FrozenSet)
        .values(
            owner=owner,
            fingerprint=fp,
            scope=scope,
            source_version=body.source_version,
            status="pending",
            gaps=[],
            summary={},
            finding_count=0,
        )
        .on_conflict_do_nothing(index_elements=["owner", "fingerprint"])
    )
    row = db.scalar(
        select(FrozenSet).where(FrozenSet.owner == owner, FrozenSet.fingerprint == fp)
    )
    if row.status == "failed":
        row.status = "pending"
        row.error = None
    return status(row)


def source_pages(db, scope, version, on_gaps):
    if scope["kind"] == "vendor_combined":
        from alethical.api.services import investigation_vendor_report as verified

        spec, result, group = verified.comparison(db, scope, version)
        yield from verified.pages(db, spec, result, group)
        return
    if scope["kind"] == "dashboard_ranking":
        from alethical.api.services.dashboard_rankings import record_page

        offset = 0
        while True:
            data = record_page(db, scope, version, offset=offset, limit=250)
            if not offset and data.get("note"):
                on_gaps([data["note"]])
            rows = data["records"]
            if rows:
                yield rows
                offset += len(rows)
            if offset >= data["total"]:
                return
            if not rows:
                raise HTTPException(409, "Some contributing records could not be saved")
    if scope["kind"] == "research":
        from alethical.api.services.investigation_research import iter_snapshot_pages

        yield from iter_snapshot_pages(db, scope, version, on_gaps=on_gaps)
        return
    if scope["kind"] == "role_records":
        from alethical.api.services import finance_role_records as roles

        s = roles.RoleScope.model_validate(scope)
        page = 0
        while True:
            data = roles.read(db, s, version, offset=page, limit=250)
            if page == 0:
                on_gaps(data["gaps"])
            if not data["findings"]:
                return
            yield data["findings"]
            page += len(data["findings"])
            if page >= data["total"]:
                return
    else:
        from alethical.api.services import finance_investigations as answers

        s = answers._scope(scope)
        release = answers._release(db, version)
        if not release:
            raise HTTPException(409, "This source version is unavailable")
        rows = db.scalars(
            select(answers.Expense)
            .where(*answers._conditions(release, s))
            .order_by(answers.Expense.row_number)
            .execution_options(yield_per=250)
        )
        try:
            for batch in rows.partitions(250):
                yield [answers._finding(row, release, s) for row in batch]
        finally:
            rows.close()


def encoded(owner, ident, pos, raw):
    finding = evidence.safe_finding(raw)
    fin_key = finding["evidence_key"]
    finding["source_id"] = finding["id"]
    finding["id"] = fin_key
    totals, kinds = evidence.totals({"findings": [finding]})
    payment_rows = finding.get("export_rows", {}).get("payment", [])
    total = totals[0] if totals else {}
    return {
        "owner": owner,
        "set_id": ident,
        "position": pos,
        "key_hash": key_hash(fin_key),
        "packed_finding": zlib.compress(
            json.dumps(finding, ensure_ascii=False, separators=(",", ":")).encode(),
            level=2,
        ),
        "amount": total.get("amount"),
        "known_count": total.get("count", 0),
        "missing_count": total.get("missing_count", len(payment_rows)),
        "kinds": sum(KINDS[k] for k in kinds),
    }


def run(owner, ident, session_factory=None):
    factory = session_factory or get_session_factory()
    try:
        with factory() as db:
            committee_finance.pin_to_one_view(db)
            # A try-lock makes duplicate workers cheap without holding up report reads.
            key = int.from_bytes(ident.bytes[:8], "big", signed=True)
            if not db.scalar(select(func.pg_try_advisory_xact_lock(key))):
                return
            row = require(db, owner, ident)
            if row.status != "pending":
                return
            count = 0
            total, known, missing, kinds = Decimal("0"), 0, 0, 0
            columns = {key: [] for key in KINDS}
            pages = source_pages(
                db,
                row.scope,
                row.source_version,
                lambda gaps: setattr(row, "gaps", gaps),
            )
            with closing(pages):
                for batch in pages:
                    items = [
                        encoded(owner, ident, count + i, f) for i, f in enumerate(batch)
                    ]
                    for item, finding in zip(items, batch, strict=True):
                        total += Decimal(item["amount"] or "0")
                        known += item["known_count"]
                        missing += item["missing_count"]
                        kinds |= item["kinds"]
                        for kind, rows in finding.get("export_rows", {}).items():
                            if kind in columns:
                                for entry in rows:
                                    columns[kind].extend(
                                        key for key in entry if key not in columns[kind]
                                    )
                    if items:
                        db.execute(insert(Member), items)
                    count += len(items)
            row.summary = {
                "amount": str(total),
                "known": known,
                "missing": missing,
                "kinds": kinds,
                "columns": columns,
            }
            row.finding_count = count
            row.status = "ready"
            db.commit()
    except Exception as exc:
        log.exception("Private evidence preparation failed")
        with factory() as db:
            row = require(db, owner, ident)
            if row.status == "pending":
                row.status = "failed"
                row.error = (
                    exc.detail
                    if isinstance(exc, HTTPException) and isinstance(exc.detail, str)
                    else "Couldn’t prepare all records. Try again."
                )
                db.commit()


def schedule(owner, ident):
    ticket = (owner, ident)
    with _guard:
        if ticket in _pending or len(_pending) >= 8:
            return
        _pending.add(ticket)

    def work():
        try:
            run(owner, ident)
        finally:
            with _guard:
                _pending.discard(ticket)

    executor.submit(work)


def visible_conditions(owner, set_id, prior, inline):
    conditions = [Member.owner == owner, Member.set_id == set_id]
    if prior:
        other = aliased(Member)
        conditions.append(
            not_(
                exists(
                    select(1).where(
                        other.owner == owner,
                        other.set_id.in_(prior),
                        other.key_hash == Member.key_hash,
                    )
                )
            )
        )
    if inline:
        conditions.append(Member.key_hash.not_in(inline))
    return conditions


def summary_for(db, owner, set_id, prior, inline):
    if not prior and not inline:
        record = require(db, owner, set_id)
        totals = record.summary
        return (
            record.finding_count,
            Decimal(totals["amount"]),
            totals["known"],
            totals["missing"],
            totals["kinds"],
        )
    conditions = visible_conditions(owner, set_id, prior, inline)
    count, amount, known, missing, kinds = db.execute(
        select(
            func.count(),
            func.sum(Member.amount),
            func.sum(Member.known_count),
            func.sum(Member.missing_count),
            func.bit_or(Member.kinds),
        ).where(*conditions)
    ).one()
    return count, amount or 0, int(known or 0), int(missing or 0), kinds or 0


def context_ids(group):
    # Earlier snapshots stored just the first question on each attachment.
    return group.get("context_ids") or [group["context_id"]]


def attach(db, owner, draft, group, cid):
    collection = require(db, owner, group.evidence_set_id)
    if (
        collection.status != "ready"
        or collection.scope != group.context.scope
        or collection.source_version != group.source_version
    ):
        raise HTTPException(409, "This complete result is not ready for this scope")
    sets = draft.setdefault("evidence_sets", [])
    for item in sets:
        if item["id"] == str(collection.id):
            item["context_ids"] = list(dict.fromkeys([*context_ids(item), cid]))
            return collection.finding_count
    sets.append(
        {
            "id": str(collection.id),
            "count": collection.finding_count,
            "context_id": cid,
            "context_ids": [cid],
        }
    )
    for gap in collection.gaps:
        if gap not in draft["gaps"]:
            draft["gaps"].append(gap)
    return collection.finding_count


def prepare_summary(db, owner, draft):
    previous = []
    by_hash = {key_hash(f["evidence_key"]): f for f in draft["findings"]}
    inline = set(by_hash) | set(draft.get("excluded_members", []))
    groups = {
        UUID(item["id"]): context_ids(item) for item in draft.get("evidence_sets", [])
    }
    if by_hash and groups:
        # An inline finding can also occur in multiple large selections. Merge its
        # matching contexts in a single indexed read without loading packed rows.
        for key, ident in db.execute(
            select(Member.key_hash, Member.set_id).where(
                Member.owner == owner,
                Member.set_id.in_(groups),
                Member.key_hash.in_(by_hash),
            )
        ):
            ids = by_hash[key]["context_ids"]
            ids.extend(cid for cid in groups[ident] if cid not in ids)
    count, amount, known, missing, kinds = 0, 0, 0, 0, 0
    for item in draft.get("evidence_sets", []):
        ident = UUID(item["id"])
        new, subtotal, n, m, k = summary_for(db, owner, ident, previous, inline)
        count += new
        amount += subtotal
        known += n
        missing += m
        kinds |= k
        item["added_count"] = new
        previous.append(ident)
    draft["bulk_summary"] = {
        "count": count,
        "amount": str(amount),
        "known_count": known,
        "missing_count": missing,
        "kinds": [k for k, bit in KINDS.items() if kinds & bit],
    }
    return len(draft["findings"]) + count


def frozen_rows(db, owner, draft, set_id=None, offset=0, limit=None, after=None):
    prior = []
    inline = {key_hash(f["evidence_key"]) for f in draft["findings"]} | set(
        draft.get("excluded_members", [])
    )
    groups = {
        UUID(group["id"]): context_ids(group)
        for group in draft.get("evidence_sets", [])
    }
    for ident, ids in groups.items():
        if set_id is None or set_id == ident:
            conditions = visible_conditions(owner, ident, prior, inline)
            if after is not None:
                conditions.append(Member.position > after)
            query = select(Member.position, Member.packed_finding)
            # Earlier groups' rows are already excluded. For this unique row,
            # carry the questions from any later groups containing that same key.
            later = [other for other in groups if other != ident and other not in prior]
            if later:
                other = aliased(Member)
                overlaps = (
                    select(func.array_agg(other.set_id))
                    .where(
                        other.owner == owner,
                        other.set_id.in_(later),
                        other.key_hash == Member.key_hash,
                    )
                    .correlate(Member)
                    .scalar_subquery()
                )
                query = query.add_columns(overlaps)
            query = query.where(*conditions).order_by(Member.position)
            rows = db.execute(
                query.offset(offset).limit(limit).execution_options(yield_per=250)
            )
            try:
                for position, packed, *overlaps in rows:
                    finding = json.loads(zlib.decompress(packed))
                    matched = set(overlaps[0] or []) if overlaps else set()
                    finding["context_ids"] = list(
                        dict.fromkeys(
                            [
                                *ids,
                                *(
                                    cid
                                    for other in later
                                    if other in matched
                                    for cid in groups[other]
                                ),
                            ]
                        )
                    )
                    yield position, finding
            finally:
                rows.close()
        prior.append(ident)


def remove_members(db, owner, draft, identifiers):
    """Exclude the requested evidence from every intersecting saved group."""
    if not identifiers:
        return set()
    hashes = {key_hash(key): key for key in identifiers}
    sets = [UUID(item["id"]) for item in draft.get("evidence_sets", [])]
    excluded = set(draft.get("excluded_members", []))
    matched = (
        set(
            db.scalars(
                select(Member.key_hash)
                .distinct()
                .where(
                    Member.owner == owner,
                    Member.set_id.in_(sets),
                    Member.key_hash.in_(hashes.keys()),
                )
            )
        )
        - excluded
    )
    if matched:
        draft["excluded_members"] = sorted(excluded | matched)
    return {hashes[key] for key in matched}
