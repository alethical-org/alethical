"""Private administrator archive access and separate approved-copy projections."""

from __future__ import annotations

from alethical.pipeline.campaign_finance_reader import source_copy_date

import hashlib
import json
import re
from collections import defaultdict
from functools import partial, wraps
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID
from types import SimpleNamespace
from urllib.parse import quote

from sqlalchemy import func, literal_column, select, text, true, tuple_
from sqlalchemy.orm import Session

from alethical.db import models as m
from alethical.api.services.tv_ad_review import (
    _folder_observations,
    original_page_count,
)
from alethical.pipeline.fcc_document_text import EXTRACTOR_VERSION
from alethical.api.services.campaign_finance_races import contest_anchor
from alethical.pipeline import fcc_expense_links
from alethical.pipeline.fcc_public_files import DEFAULT_STATIONS

STATIONS = {s.facility_id: s for s in DEFAULT_STATIONS}


def projection(function=None, *, scope=None):
    if function is None:
        return partial(projection, scope=scope)

    @wraps(function)
    def read(db, *args, **kwargs):
        include_archive = kwargs.pop("include_archive", False)
        # Alethical.AI's reading (finance_media_buys.py): every current file
        # as its original, with every check on that exact version. Off by default.
        originals = kwargs.pop("originals", False)
        previous = db.info.get("tv_projection")
        if previous is not None:
            return function(db, *args, **kwargs)
        document_query = _documents(db)
        if scope:
            key = args[0] if args else kwargs["key"]
            if scope == "station":
                station = next(
                    (s for s in DEFAULT_STATIONS if key in (s.slug, s.call_sign)), None
                )
                if station is None:
                    raise LookupError("Not found")
                document_query = document_query.where(
                    m.FCCDocument.facility_id == station.facility_id
                )
            else:
                facility, identifier = identity(key)
                # Include every version of files ever in the relevant folders. A
                # source can move folders, and an older approved copy can still
                # refer to its original folder. Current selection happens below.
                folder_ids = (
                    select(m.FCCDocument.folder_id).where(
                        m.FCCDocument.facility_id == facility,
                        m.FCCDocument.file_id == identifier,
                    )
                    if scope == "file"
                    else [identifier]
                )
                file_ids = select(m.FCCDocument.file_id).where(
                    m.FCCDocument.facility_id == facility,
                    m.FCCDocument.folder_id.in_(folder_ids),
                )
                document_query = document_query.where(
                    m.FCCDocument.facility_id == facility,
                    m.FCCDocument.file_id.in_(file_ids),
                )
        documents = list(db.scalars(document_query))
        versions = defaultdict(int)
        current = {}
        for d in documents:
            file_identity = (d.facility_id, d.file_id)
            versions[file_identity] += 1
            prior = current.get(file_identity)
            if prior is None or (
                d.last_downloaded_at,
                d.last_seen_at,
                d.content_hash,
            ) > (prior.last_downloaded_at, prior.last_seen_at, prior.content_hash):
                current[file_identity] = d
        facts = defaultdict(list)
        for f in db.scalars(
            select(m.TVAdFact)
            .join(m.TVAdPublication, m.TVAdFact.publication_id == m.TVAdPublication.id)
            .where(
                m.TVAdPublication.status == "approved",
                m.TVAdPublication.facility_id.in_(STATIONS),
            )
            .order_by(m.TVAdFact.checked_at, m.TVAdFact.id)
        ):
            facts[f.publication_id].append(f)
        db.info["tv_projection"] = {
            "documents": {
                (d.facility_id, d.file_id, d.content_hash): d for d in documents
            },
            "versions": versions,
            "current": current,
            "facts": facts,
            "include_archive": include_archive or originals,
            "originals": originals,
            "document_query": document_query,
            "scoped": bool(scope),
        }
        try:
            return function(db, *args, **kwargs)
        finally:
            db.info.pop("tv_projection", None)

    return read


def iso(value):
    return value.isoformat() if isinstance(value, (date, datetime)) else value


def identity(key: str) -> tuple[str, str]:
    for station in DEFAULT_STATIONS:
        prefix = station.slug + "-"
        if key.startswith(prefix) and key[len(prefix) :] and len(key) <= 220:
            return station.facility_id, key[len(prefix) :]
    raise LookupError("Not found")


def file_key(facility_id: str, file_id: str) -> str:
    return STATIONS[facility_id].slug + "-" + file_id


def _documents(db, facility_id=None):
    query = select(m.FCCDocument).where(m.FCCDocument.facility_id.in_(STATIONS))
    if facility_id:
        query = query.where(m.FCCDocument.facility_id == facility_id)
    return query


def counts(
    db: Session, facility_id: str | None = None, *, originals: bool = False
) -> dict:
    """Different denominators deliberately remain separate; never sum these.

    ``originals`` is Alethical.AI's reading: a file counts as connected when any
    version of it holds a standing connection, from a non-draft copy of it,
    published or not, or from Alethical.AI's own checks."""
    params = {"station": facility_id, "reader": EXTRACTOR_VERSION}
    row = (
        db.execute(
            text("""
    WITH docs AS (
      SELECT * FROM fcc_document WHERE facility_id IN ('28010','23079','68883')
      AND (CAST(:station AS text) IS NULL OR facility_id=:station)
    ), latest AS (
      SELECT DISTINCT ON (facility_id,file_id) * FROM docs
      ORDER BY facility_id,file_id,last_downloaded_at DESC,last_seen_at DESC,content_hash
    ), outcomes AS (
      SELECT DISTINCT ON (facility_id,details->>'file_id') facility_id,details->>'file_id' file_id,status
      FROM fcc_observation WHERE kind='file' AND status IN ('stored','failed','unavailable')
      AND details->>'file_id' IS NOT NULL AND facility_id IN ('28010','23079','68883')
      AND (CAST(:station AS text) IS NULL OR facility_id=:station)
      ORDER BY facility_id,details->>'file_id',observed_at DESC,scan_id DESC
    ) SELECT
      (SELECT count(*) FROM latest) station_files_held,
      (SELECT count(DISTINCT content_hash) FROM docs) unique_file_contents,
      (SELECT count(*) FROM latest d JOIN fcc_extraction e ON e.content_hash=d.content_hash
        AND e.version=:reader WHERE e.status IN ('partial','failed','unreadable','needs_ocr')
        OR EXISTS (SELECT 1 FROM fcc_page p WHERE p.content_hash=e.content_hash
          AND p.version=e.version AND p.status IN ('partial','failed','unreadable','needs_ocr'))) text_read_failures,
      (SELECT count(*) FROM outcomes WHERE status IN ('failed','unavailable')) download_failures
    """),
            params,
        )
        .mappings()
        .one()
    )
    approved = _approved(db, facility_id)
    ids = [p.id for p in approved]
    checked = set()
    if originals:
        query = (
            select(m.TVAdPublication.facility_id, m.TVAdPublication.file_id)
            .join(
                m.TVAdConnection,
                m.TVAdConnection.publication_id == m.TVAdPublication.id,
            )
            .where(
                m.TVAdPublication.status != "draft",
                m.TVAdPublication.facility_id.in_(STATIONS),
                m.TVAdConnection.scope == "file",
                m.TVAdConnection.status == "checked",
                ~select(m.FinanceTVCopyWithdrawal.id)
                .where(m.FinanceTVCopyWithdrawal.connection_id == m.TVAdConnection.id)
                .exists(),
            )
        )
        finance = select(
            m.FinanceTVConnection.facility_id, m.FinanceTVConnection.file_id
        ).where(
            m.FinanceTVConnection.facility_id.in_(STATIONS),
            m.FinanceTVConnection.withdrawn_at.is_(None),
        )
        if facility_id:
            query = query.where(m.TVAdPublication.facility_id == facility_id)
            finance = finance.where(m.FinanceTVConnection.facility_id == facility_id)
        checked = {tuple(row) for row in db.execute(query.union(finance))}
    elif ids:
        by_id = {p.id: (p.facility_id, p.file_id) for p in approved}
        for c in db.scalars(
            select(m.TVAdConnection).where(
                m.TVAdConnection.publication_id.in_(ids),
                m.TVAdConnection.scope == "file",
                m.TVAdConnection.status == "checked",
                m.TVAdConnection.publication_approved.is_(True),
            )
        ):
            checked.add(by_id[c.publication_id])
    return {
        **dict(row),
        "files_with_approved_copy": len({(p.facility_id, p.file_id) for p in approved}),
        "checked_connection_files": len(checked),
    }


def _approved(db, facility_id=None):
    query = select(m.TVAdPublication).where(
        m.TVAdPublication.status == "approved",
        m.TVAdPublication.facility_id.in_(STATIONS),
    )
    if facility_id:
        query = query.where(m.TVAdPublication.facility_id == facility_id)
    return list(
        db.scalars(
            query.order_by(m.TVAdPublication.created_at.desc(), m.TVAdPublication.id)
        )
    )


def _document(db, p):
    key = (p.facility_id, p.file_id, p.content_hash)
    cache = db.info.get("tv_projection")
    return (
        cache["documents"][key]
        if cache and key in cache["documents"]
        else db.get(m.FCCDocument, key)
    )


def _originals(db):
    return db.info.get("tv_projection", {}).get("originals", False)


def _shown(db, check):
    """A standing check this reading shows: a published one, or, reading
    originals, every one."""
    return check.status == "checked" and (check.publication_approved or _originals(db))


def _original_checks(db, files=None):
    """Facts and file connections on each exact version, in Alethical.AI's reading:
    from every non-draft copy of it (a check of a copy is a check of its
    original) and Alethical.AI's own checks, in the order they were made.

    Read only for the files this projection covers, or for ``files`` ((station,
    FCC file id) pairs) when the first caller to read checks names them: a read
    that shows a few files reads only those files' checks."""
    cache = db.info["tv_projection"]
    if "original_checks" in cache:
        return cache["original_checks"]
    facts, connections = defaultdict(list), defaultdict(list)
    cache["original_checks"] = {"facts": facts, "connections": connections}
    if files is not None and not files:
        return cache["original_checks"]

    def held(model):
        """Rows of these stations, for the files this read covers."""
        pair = tuple_(model.facility_id, model.file_id)
        conditions = [model.facility_id.in_(STATIONS)]
        if files is not None:
            conditions.append(pair.in_(sorted(files)))
        elif cache["scoped"]:
            conditions.append(
                pair.in_(
                    cache["document_query"].with_only_columns(
                        m.FCCDocument.facility_id, m.FCCDocument.file_id
                    )
                )
            )
        return conditions

    version = (
        m.TVAdPublication.facility_id,
        m.TVAdPublication.file_id,
        m.TVAdPublication.content_hash,
    )
    copies = (m.TVAdPublication.status != "draft", *held(m.TVAdPublication))
    for fact, withdrawal, *identity_ in db.execute(
        select(m.TVAdFact, m.FinanceTVCopyWithdrawal, *version)
        .join(m.TVAdPublication, m.TVAdFact.publication_id == m.TVAdPublication.id)
        .outerjoin(
            m.FinanceTVCopyWithdrawal,
            m.FinanceTVCopyWithdrawal.fact_id == m.TVAdFact.id,
        )
        .where(*copies)
    ):
        facts[tuple(identity_)].append(_copy_check_view(fact, withdrawal))
    for connection, withdrawal, *identity_ in db.execute(
        select(m.TVAdConnection, m.FinanceTVCopyWithdrawal, *version)
        .join(
            m.TVAdPublication,
            m.TVAdConnection.publication_id == m.TVAdPublication.id,
        )
        .outerjoin(
            m.FinanceTVCopyWithdrawal,
            m.FinanceTVCopyWithdrawal.connection_id == m.TVAdConnection.id,
        )
        .where(*copies, m.TVAdConnection.scope == "file")
    ):
        connections[tuple(identity_)].append(_copy_check_view(connection, withdrawal))
    for fact in _finance_facts(
        db.scalars(select(m.FinanceTVFact).where(*held(m.FinanceTVFact)))
    ):
        facts[fact.version].append(fact)
    for connection in db.scalars(
        select(m.FinanceTVConnection).where(*held(m.FinanceTVConnection))
    ):
        view = _finance_connection(connection)
        connections[view.version].append(view)
    for checks in (*facts.values(), *connections.values()):
        checks.sort(key=lambda check: (check.checked_at, check.id))
    return cache["original_checks"]


def _copy_check_view(row, withdrawal):
    """An Alethical.AI-only view; never assign to an ORM object the public reader uses."""
    if withdrawal is None:
        return row
    values = {column.key: getattr(row, column.key) for column in row.__table__.columns}
    values.update(status="withdrawn", withdrawn_at=withdrawal.withdrawn_at)
    return SimpleNamespace(**values)


def _finance_facts(rows):
    """Alethical.AI's own facts as the readers see any check. Rows never change, so
    a corrected fact reads as withdrawn when its correction was made, and each
    fact carries its earlier values, ending at 1 that was itself withdrawn."""
    rows = list(rows)
    by_id = {row.id: row for row in rows}
    successor = {row.supersedes_id: row for row in rows if row.supersedes_id}
    views = []
    for row in rows:
        history, current, seen = [], row, set()
        while current.supersedes_id in by_id and current.supersedes_id not in seen:
            seen.add(current.supersedes_id)
            old = by_id[current.supersedes_id]
            if old.withdrawn_at is not None:
                break
            history.append(
                {
                    "value": _money(old.value)
                    if old.field.endswith("_amount")
                    else old.value,
                    "corrected_at": iso(current.checked_at),
                }
            )
            current = old
        replaced = successor.get(row.id)
        views.append(
            SimpleNamespace(
                **{
                    column: getattr(row, column)
                    for column in (
                        "id",
                        "field",
                        "value",
                        "organization_name",
                        "agency_address_reviewed",
                        "qualifier",
                        "role",
                        "page",
                        "quote",
                        "checked_at",
                        "supersedes_id",
                    )
                },
                version=(row.facility_id, row.file_id, row.content_hash),
                status="withdrawn" if replaced or row.withdrawn_at else "checked",
                withdrawn_at=replaced.checked_at if replaced else row.withdrawn_at,
                publication_approved=False,
                history_publication_approved=False,
                history=history,
                finance=True,
            )
        )
    return views


def _finance_connection(row):
    """An Alethical.AI connection as the readers see any file connection."""
    return SimpleNamespace(
        **{
            column: getattr(row, column)
            for column in (
                "id",
                "kind",
                "target_id",
                "target_snapshot",
                "page",
                "quote",
                "checked_at",
                "withdrawn_at",
            )
        },
        version=(row.facility_id, row.file_id, row.content_hash),
        status="withdrawn" if row.withdrawn_at else "checked",
        scope="file",
        publication_id=None,
        publication_approved=False,
        finance=True,
    )


def _facts(db, publication_id):
    if not isinstance(publication_id, UUID):
        # A held original (its id is its exact version) has checks only in
        # Alethical.AI's reading.
        if _originals(db):
            return _original_checks(db)["facts"].get(publication_id, [])
        return []
    cache = db.info.get("tv_projection")
    if cache is not None:
        return cache["facts"].get(publication_id, [])
    return list(
        db.scalars(
            select(m.TVAdFact)
            .where(m.TVAdFact.publication_id == publication_id)
            .order_by(m.TVAdFact.checked_at, m.TVAdFact.id)
        )
    )


# Printed form labels where the field name is not the words on the document.
FACT_LABELS = {"billing_recipient": "Bill to", "requested_by": "Requested by"}


def _fact_kind(field):
    return FACT_LABELS.get(field) or field.replace("_", " ").capitalize()


def _fact_payload(db, fact, version_id):
    if fact.status == "withdrawn":
        return {
            "id": str(fact.id),
            "kind": _fact_kind(fact.field),
            "status": "withdrawn",
            "withdrawn_at": iso(fact.withdrawn_at),
            "version_id": version_id,
        }
    return {
        "id": str(fact.id),
        "kind": _fact_kind(fact.field),
        "value": _money(fact.value) if fact.field.endswith("_amount") else fact.value,
        "qualifier": getattr(fact, "qualifier", None),
        "role": getattr(fact, "role", None),
        "quote": fact.quote,
        "page": fact.page,
        "version_id": version_id,
        "checked_at": iso(fact.checked_at),
        "status": "checked",
        # An Alethical.AI fact carries its own history; a copy's fact walks its rows.
        "history": fact.history
        if getattr(fact, "finance", False)
        else _fact_history(db, fact),
    }


def _row(db, p):
    doc = _document(db, p)
    facts = _facts(db, p.id) if p.status == "approved" or _originals(db) else []
    kind = next(
        (f.value for f in facts if f.field == "document_kind" and _shown(db, f)),
        None,
    )
    current = (
        db.info["tv_projection"]["current"].get((p.facility_id, p.file_id))
        if (p.facility_id, p.file_id)
        in db.info.get("tv_projection", {}).get("current", {})
        else db.scalar(
            _documents(db, p.facility_id)
            .where(m.FCCDocument.file_id == p.file_id)
            .order_by(
                m.FCCDocument.last_downloaded_at.desc(),
                m.FCCDocument.last_seen_at.desc(),
                m.FCCDocument.content_hash.desc(),
            )
            .limit(1)
        )
    )
    return {
        "source_changed": current is not None
        and current.content_hash != p.content_hash,
        "key": file_key(p.facility_id, p.file_id),
        "name": p.safe_title,
        "label": p.safe_title,
        "folder_label": p.safe_folder,
        "station": STATIONS[p.facility_id].call_sign,
        "year": doc.year,
        "category": p.category,
        "kind": kind,
        "uploaded_at": doc.uploaded_at,
        **({"first_saved_at": iso(doc.first_seen_at)} if _originals(db) else {}),
        "version_id": p.content_hash,
        "copy_id": None if p.status == "archive" else str(p.id),
        "airing_periods": [
            f.value for f in facts if _shown(db, f) and f.field == "scheduled_airing"
        ],
        "version_count": db.info["tv_projection"]["versions"][
            (p.facility_id, p.file_id)
        ]
        if (p.facility_id, p.file_id)
        in db.info.get("tv_projection", {}).get("versions", {})
        else db.scalar(
            select(func.count())
            .select_from(m.FCCDocument)
            .where(
                m.FCCDocument.facility_id == p.facility_id,
                m.FCCDocument.file_id == p.file_id,
            )
        ),
    }


def _latest_copies(db, facility_id=None, *, metadata=True):
    """Most recently downloaded source, then newest approved derivative of that body."""
    cache = db.info.get("tv_projection", {})
    if cache.get("originals"):
        # Alethical.AI: every current file as the station filed it, never a copy.
        return sorted(
            (
                _archive_copy(doc)
                for doc in cache["current"].values()
                if not facility_id or doc.facility_id == facility_id
            ),
            key=lambda p: (p.safe_title.casefold(), file_key(p.facility_id, p.file_id)),
        )
    query = select(m.TVAdPublication).where(
        m.TVAdPublication.facility_id.in_(STATIONS),
        m.TVAdPublication.status != "withdrawn",
    )
    query = query.where(
        m.TVAdPublication.metadata_approved.is_(True)
        if metadata
        else m.TVAdPublication.status == "approved"
    )
    if facility_id:
        query = query.where(m.TVAdPublication.facility_id == facility_id)
    if cache.get("scoped"):
        # The scope query includes complete file histories, never just one body.
        scope_docs = cache["document_query"].subquery()
        query = query.where(
            select(scope_docs.c.file_id)
            .where(
                scope_docs.c.facility_id == m.TVAdPublication.facility_id,
                scope_docs.c.file_id == m.TVAdPublication.file_id,
            )
            .exists()
        )
    copies = list(db.scalars(query))
    copies.sort(
        key=lambda p: (_document(db, p).last_downloaded_at, p.created_at, str(p.id)),
        reverse=True,
    )
    found = {}
    for p in copies:
        found.setdefault((p.facility_id, p.file_id), p)
    if metadata and _archive_access(db):
        # Access to a source is not an approval. Use current held bytes even when
        # an older version has a publishable derivative.
        for key, doc in db.info["tv_projection"]["current"].items():
            if facility_id and doc.facility_id != facility_id:
                continue
            copy = found.get(key)
            if (
                copy is None
                or copy.content_hash != doc.content_hash
                or copy.status != "approved"
            ):
                found[key] = _archive_copy(doc)
    return sorted(
        found.values(),
        key=lambda p: (p.safe_title.casefold(), file_key(p.facility_id, p.file_id)),
    )


def _representative(copies, document):
    """The file a folder row describes itself by: an approved copy before a held
    original, then the most recently downloaded, never whichever sorts first."""

    def rank(p):
        downloaded = document(p).last_downloaded_at
        return (
            p.status == "approved",
            downloaded.timestamp() if downloaded else float("-inf"),
        )

    return max(copies, key=rank)


def _archive_access(db):
    return db.info.get("tv_projection", {}).get("include_archive", False)


def _archive_copy(doc):
    parts = doc.folder_path.split("/")
    category = next(
        (
            part
            for part in parts[1:]
            if part.casefold()
            in {"federal", "state", "local", "non-candidate issue ads", "terms"}
        ),
        "",
    )
    return SimpleNamespace(
        id=(doc.facility_id, doc.file_id, doc.content_hash),
        facility_id=doc.facility_id,
        file_id=doc.file_id,
        content_hash=doc.content_hash,
        status="archive",
        safe_title=doc.name,
        safe_folder=parts[-1],
        category=category.capitalize(),
        safe_pages=[],
    )


def _source_pages(db, content_hash):
    cache = db.info.get("tv_projection", {})
    if "source_pages" in cache:
        return cache["source_pages"].get(content_hash, [])
    return list(
        db.scalars(
            select(m.FCCPage)
            .where(
                m.FCCPage.content_hash == content_hash,
                m.FCCPage.version == EXTRACTOR_VERSION,
            )
            .order_by(m.FCCPage.page)
        )
    )


def _agency_names(db, copy):
    checked = {
        f.value
        for f in _facts(db, copy.id)
        if f.field == "agency_name" and _shown(db, f)
    }
    result = {name: False for name in checked}
    if _archive_access(db):
        cache = db.info["tv_projection"]
        if "extractions" not in cache:
            cache["extractions"] = {
                row.content_hash: row.facts
                for row in db.execute(
                    select(m.FCCExtraction.content_hash, m.FCCExtraction.facts).where(
                        m.FCCExtraction.version == EXTRACTOR_VERSION,
                        m.FCCExtraction.facts.contains([{"field": "agency_name"}]),
                    )
                )
            }
        for f in cache["extractions"].get(copy.content_hash, []):
            if (
                f.get("field") == "agency_name"
                and isinstance(f.get("value"), str)
                and f["value"].strip()
            ):
                result.setdefault(f["value"], True)
    return result


def _file_versions(db, copy):
    """The copy a list shows for a file, then, in Alethical.AI's reading, each older
    version of the same file that holds a check, newest first: a check on an
    earlier version stays in Alethical.AI's lists, under that version's own row."""
    if not _originals(db):
        return [copy]
    cache = db.info["tv_projection"]
    if "file_versions" not in cache:
        index = defaultdict(list)
        for d in cache["documents"].values():
            index[(d.facility_id, d.file_id)].append(d)
        for docs in index.values():
            docs.sort(
                key=lambda d: (d.last_downloaded_at, d.last_seen_at, d.content_hash),
                reverse=True,
            )
        cache["file_versions"] = index
    checks = _original_checks(db)
    return [
        copy,
        *(
            _archive_copy(d)
            for d in cache["file_versions"].get((copy.facility_id, copy.file_id), [])
            if d.content_hash != copy.content_hash
            and (
                (d.facility_id, d.file_id, d.content_hash) in checks["facts"]
                or (d.facility_id, d.file_id, d.content_hash) in checks["connections"]
            )
        ),
    ]


def agency_checked_at(db, version, name):
    """When the shown ``agency_name`` check for this name on this exact version was
    made, or None.

    Only that version's own shown check counts, never another version's, an
    address check or the latest of several: several shown checks for 1 name that
    disagree on the time give no date.
    """
    times = agency_check_times(db, version, name)
    return times.pop() if len(times) == 1 else None


def agency_check_times(db, version, name):
    """Every time a shown ``agency_name`` check for this name was made on this version."""
    return {
        f.checked_at
        for f in _facts(db, version.id)
        if f.field == "agency_name" and f.value == name and _shown(db, f)
    }


def _names_by_version(db, copy):
    """Each agency name a file prints, with the version a list shows it under and
    whether it is unchecked there: the shown copy's checked and machine-read
    names, then, in Alethical.AI's reading, a name the shown copy leaves unchecked or
    lacks but an older version checked, under that version."""
    names = {name: (copy, pending) for name, pending in _agency_names(db, copy).items()}
    for older in _file_versions(db, copy)[1:]:
        for f in _facts(db, older.id):
            if (
                f.field == "agency_name"
                and _shown(db, f)
                and names.get(f.value, (None, True))[1]
            ):
                names[f.value] = (older, False)
    return names


def _upload_date(raw):
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%m/%d/%Y %I:%M %p"):
        try:
            return datetime.strptime((raw or "").strip(), fmt)
        except ValueError:
            pass
    return datetime.min


def sources(db: Session, station: str | None = None):
    stations = [
        s for s in DEFAULT_STATIONS if not station or station in (s.call_sign, s.slug)
    ]
    facilities = [s.facility_id for s in stations]
    copies, uploads = {}, defaultdict(list)
    for facility, raw, latest in db.execute(
        select(
            m.FCCDocument.facility_id,
            m.FCCDocument.uploaded_at,
            func.max(m.FCCDocument.last_downloaded_at),
        )
        .where(m.FCCDocument.facility_id.in_(facilities))
        .group_by(m.FCCDocument.facility_id, m.FCCDocument.uploaded_at)
    ):
        copies[facility] = max(latest, copies.get(facility, latest))
        parsed = _upload_date(raw)
        if parsed != datetime.min:
            uploads[facility].append(parsed.date())
    listed = dict(
        db.execute(
            select(m.FCCObservation.facility_id, func.max(m.FCCObservation.observed_at))
            .where(
                m.FCCObservation.facility_id.in_(facilities),
                m.FCCObservation.kind == "folder",
                m.FCCObservation.status == "stored",
            )
            .group_by(m.FCCObservation.facility_id)
        ).all()
    )
    return {
        "stations": [
            {
                "call_sign": s.call_sign,
                "facility_id": s.facility_id,
                "fcc_url": s.root_url,
                "newest_upload": iso(max(uploads[s.facility_id]))
                if uploads[s.facility_id]
                else None,
                "last_list_check": iso(listed.get(s.facility_id)),
                "last_file_copy": iso(copies.get(s.facility_id)),
            }
            for s in stations
        ],
        "text_reader_version": EXTRACTOR_VERSION,
    }


@projection
def recent(db):
    copies = _latest_copies(db)
    shown = {}
    for station in DEFAULT_STATIONS:
        group = [p for p in copies if p.facility_id == station.facility_id]
        group.sort(
            key=lambda p: (
                _upload_date(_document(db, p).uploaded_at),
                file_key(p.facility_id, p.file_id),
            ),
            reverse=True,
        )
        shown[station.call_sign] = group[:3]
    if _originals(db):
        # Only the files shown need their checks read.
        _original_checks(
            db, {(p.facility_id, p.file_id) for group in shown.values() for p in group}
        )
    return {
        "stations": [
            {"call_sign": call_sign, "files": [_row(db, p) for p in group]}
            for call_sign, group in shown.items()
        ]
    }


def agency_key(name):
    return hashlib.sha256(name.encode()).hexdigest()


def _like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def folder_name_matches(query: str, label: str) -> bool:
    """Match equivalent word separators without changing a filed folder name."""
    query, label = query.casefold(), label.casefold()
    if query in label:
        return True
    words = re.sub(r"[-\s]+", " ", query).strip()
    return " " in words and words in re.sub(r"[-\s]+", " ", label)


@projection
def browse(
    db,
    *,
    tab="folders",
    q="",
    station="",
    year=None,
    category="",
    page=1,
    default_year=False,
    search_scope="files",
    name_match=None,
    direct_name=None,
):
    # These controls exist only in folder browsing; hidden constraints must not filter other tabs.
    if tab != "folders":
        station, year, category = "", None, ""
    copies = _latest_copies(db)
    docs = {p.id: _document(db, p) for p in copies}
    folders = _folders(db)
    years = sorted(
        {d.year for d in docs.values() if d.year}
        | {y for y, c in map(_folder_date_parts, folders) if y},
        reverse=True,
    )
    if default_year and tab == "folders" and not q and year is None and years:
        year = years[0]
    categories = sorted(
        {p.category for p in copies if p.category}
        | {c for y, c in map(_folder_date_parts, folders) if c}
    )
    selected = [
        p
        for p in copies
        if (not station or STATIONS[p.facility_id].call_sign == station)
        and (not year or docs[p.id].year == year)
        and (not category or p.category == category)
    ]
    # Count the same safe folder identities available through folder browsing,
    # including reviewed empty folders, once per station and year.
    folder_years = {
        (f.facility_id, f.folder_id): _folder_date_parts(f)[0] for f in folders
    }
    folder_years.update(
        {(p.facility_id, docs[p.id].folder_id): docs[p.id].year for p in copies}
    )
    rows = []
    tab_search = _originals(db) and search_scope == "tab"
    if q and not tab_search:
        if _archive_access(db):
            page_cache = defaultdict(list)
            hashes = {p.content_hash for p in selected if p.status == "archive"}
            if hashes:
                page_query = select(
                    m.FCCPage.content_hash, m.FCCPage.page, m.FCCPage.text
                ).where(
                    m.FCCPage.content_hash.in_(hashes),
                    m.FCCPage.version == EXTRACTOR_VERSION,
                )
                if q.isascii():
                    # An indexed candidate search; Python below still owns exact
                    # Unicode casefold matching and excerpt selection. A page
                    # without a casefold-expanding character matches only if it
                    # holds the whole name, which the trigram index finds at
                    # once. The few pages holding one (ß -> ss, ﬂ -> fl) come
                    # from their own small index, narrowed by the longest run of
                    # the name those characters cannot produce.
                    needle = max(re.split("[afhijklnstwy]", q.casefold()), key=len)
                    expanding = m.FCCPage.text.op("~")(
                        literal_column(f"'{m.FCC_CASEFOLD_EXPANSION_PATTERN}'")
                    )
                    candidates = [
                        page_query.where(
                            m.FCCPage.text.ilike(f"%{_like(q)}%", escape="\\")
                        ),
                        page_query.where(expanding).where(
                            m.FCCPage.text.ilike(f"%{_like(needle)}%", escape="\\")
                        ),
                    ]
                else:
                    candidates = [page_query]
                seen = set()
                for candidate in candidates:
                    for part in db.execute(candidate):
                        if (part.content_hash, part.page) not in seen:
                            seen.add((part.content_hash, part.page))
                            page_cache[part.content_hash].append(part)
                for parts in page_cache.values():
                    parts.sort(key=lambda part: part.page)
            db.info["tv_projection"]["source_pages"] = page_cache
        query = q.casefold()
        for p in selected:
            row = _row(db, p)
            match = None
            discovery_rank = 0
            for label, value, shown in [
                # The row's own title already shows the matching name.
                ("Matched the file name", p.safe_title, None),
                (
                    "Matched the folder label",
                    p.safe_folder,
                    f"Folder “{p.safe_folder}”",
                ),
            ]:
                if query in value.casefold():
                    match = (label, shown, False)
                    break
            if match is None:
                for fact in _facts(db, p.id):
                    if _shown(db, fact) and query in fact.value.casefold():
                        match = (
                            "Matched a checked fact",
                            f"{_fact_kind(fact.field)}: {fact.value}",
                            False,
                        )
                        break
            if match is None:
                parts = p.safe_pages if p.status == "approved" else []
                if p.status == "archive":
                    parts = [
                        {"page": part.page, "text": part.text}
                        for part in _source_pages(db, p.content_hash)
                    ]
                for part in parts:
                    value = part.get("text") or ""
                    idx = value.casefold().find(query)
                    if idx >= 0:
                        start, end = max(0, idx - 80), idx + len(q) + 160
                        match = (
                            f"Matched the file text, page {part['page']}",
                            ("…" if start else "")
                            + value[start:end]
                            + ("…" if end < len(value) else ""),
                            True,
                        )
                        break
            if match is None:
                # Alethical.AI: a checked fact on an older version, under its own row.
                for older in _file_versions(db, p)[1:]:
                    fact = next(
                        (
                            f
                            for f in _facts(db, older.id)
                            if _shown(db, f) and query in f.value.casefold()
                        ),
                        None,
                    )
                    if fact is not None:
                        row = _row(db, older)
                        match = (
                            "Matched a checked fact",
                            f"{_fact_kind(fact.field)}: {fact.value}",
                            False,
                        )
                        break
            if (
                match is None
                and _originals(db)
                and folder_name_matches(q, p.safe_folder)
            ):
                match = ("Matched the folder label", f"Folder “{p.safe_folder}”", False)
            if match is None and name_match:
                # Alethical.AI discovery can find a held machine-read agency spelling;
                # it never marks that text checked or rewrites a file's source key.
                matches = [
                    (
                        not direct_name(q, agency) if direct_name else False,
                        index,
                        agency,
                        version,
                    )
                    for index, version in enumerate(_file_versions(db, p))
                    for agency in _agency_names(db, version)
                    if name_match(q, agency)
                ]
                if matches:
                    discovery_rank, _, agency, version = min(
                        matches, key=lambda item: item[:3]
                    )
                    row = _row(db, version)
                    match = ("Matched an agency name", f"Agency: {agency}", False)
            if match:
                rows.append(
                    {
                        **row,
                        "match_label": match[0],
                        "excerpt": match[1],
                        "text_match": match[2],
                        "_discovery_rank": discovery_rank,
                    }
                )
    elif tab == "folders":
        groups = defaultdict(list)
        for p in selected:
            groups[(p.facility_id, docs[p.id].folder_id)].append(p)
        for (facility, folder), group in groups.items():
            p = _representative(group, lambda c: docs[c.id])
            rows.append(
                {
                    "key": file_key(facility, folder),
                    "label": p.safe_folder,
                    "station": STATIONS[facility].call_sign,
                    "year": docs[p.id].year,
                    "category": p.category,
                    "file_count": len(group),
                }
            )
        represented = {row["key"] for row in rows}
        for f in folders:
            y, c = _folder_date_parts(f)
            key = file_key(f.facility_id, f.folder_id)
            if (
                key in represented
                or (station and STATIONS[f.facility_id].call_sign != station)
                or (year and y != year)
                or (category and c != category)
            ):
                continue
            rows.append(
                {
                    "key": key,
                    "label": f.safe_label,
                    "station": STATIONS[f.facility_id].call_sign,
                    "year": y,
                    "category": c,
                    "file_count": 0,
                }
            )
    elif tab == "agencies":
        groups = defaultdict(set)
        unchecked = defaultdict(bool)
        for p in selected:
            for name, (_, pending) in _names_by_version(db, p).items():
                groups[name].add((p.facility_id, p.file_id))
                unchecked[name] |= pending
        rows = [
            {
                "key": agency_key(name),
                "label": name,
                "file_count": len(ids),
                "unchecked": unchecked[name],
                "stations": sorted(
                    {STATIONS[facility].call_sign for facility, _ in ids}
                ),
            }
            for name, ids in groups.items()
        ]
    elif tab == "stations":
        rows = [
            {
                "key": s.slug,
                "label": s.call_sign,
                "station": s.call_sign,
                **(
                    {
                        "years": sorted(
                            {
                                y
                                for (facility, _), y in folder_years.items()
                                if facility == s.facility_id and y is not None
                            },
                            reverse=True,
                        )
                    }
                    if _originals(db)
                    else {}
                ),
                "folder_count": sum(
                    facility == s.facility_id for facility, _ in folder_years
                ),
                "file_count": len(
                    [p for p in selected if p.facility_id == s.facility_id]
                ),
            }
            for s in DEFAULT_STATIONS
        ]
    elif tab == "years":
        rows = [
            {
                "key": str(y),
                "label": str(y),
                "year": y,
                "folder_count": sum(
                    folder_year == y for folder_year in folder_years.values()
                ),
                "file_count": len([p for p in selected if docs[p.id].year == y]),
            }
            for y in years
        ]
    else:
        raise ValueError("Unknown browse view")
    if q and tab_search:
        if tab == "folders":
            rows = [row for row in rows if folder_name_matches(q, row["label"])]
        elif name_match and tab == "agencies":
            rows = [row for row in rows if name_match(q, row["label"])]
        else:
            rows = [row for row in rows if q.casefold() in row["label"].casefold()]
    tab_counts = {}
    if _originals(db):
        tab_counts = {
            "folders": len(folder_years),
            "agencies": len(
                {name for p in copies for name in _names_by_version(db, p)}
            ),
            "stations": len(DEFAULT_STATIONS),
            "years": len(years),
        }
    rows.sort(
        key=lambda r: (
            r.get("_discovery_rank", 0),
            not direct_name(q, r["label"])
            if direct_name and q and tab_search and tab == "agencies"
            else False,
            r["label"].casefold(),
            r["key"],
        )
    )
    total = len(rows)
    rows = rows[:500]
    for row in rows:
        row.pop("_discovery_rank", None)
    return {
        "tab": tab,
        "q": q,
        "station": station,
        "year": year,
        "category": category,
        "page": page,
        "page_size": 12,
        "total": min(total, 500),
        "capped": total > 500,
        "rows": rows[(page - 1) * 12 : page * 12],
        "years": years,
        "categories": categories,
        **({"tab_counts": tab_counts} if _originals(db) else {}),
    }


def _printed_role(role):
    """A printed role as a line: "Advertiser, as printed"."""
    role = (role or "").strip()
    return f"{role[:1].upper()}{role[1:]}, as printed" if role else ""


def _candidate_role(role, page=None):
    """Plain words for a candidate connection's role; never the stored code."""
    if role in ("advertiser", "payer"):
        return f"{role.capitalize()}, as printed"
    return f"Named on page {page}" if page else "Named on the file"


def _election_name(snapshot):
    """ "2026 general election", from the checked election's own year and stage."""
    year, stage = snapshot.get("year"), snapshot.get("election_stage")
    return f"{year} {stage} election" if year and stage else ""


def _race_seat(snapshot):
    """The seat as the race page names it ("House District 99A"), when the check
    established the campaign-money contest; otherwise the checked office as stored."""
    context = snapshot.get("money_context") or {}
    office, district = context.get("office"), context.get("district")
    if office in ("House", "Senate") and district:
        return f"{office} District {district}"
    return snapshot.get("label", "")


def _race_href(snapshot):
    """The race page for a checked election connection, only when the check also
    established the campaign-money contest; never a page guessed from a name."""
    context = snapshot.get("money_context") or {}
    if not context.get("office") or not context.get("year"):
        return ""
    anchor = contest_anchor(context["office"], context.get("district"))
    return f"/money/races/{quote(anchor)}?year={context['year']}"


def _role_line(kind, snapshot, page=None):
    if kind == "candidate":
        return _candidate_role(snapshot.get("role"), page)
    if kind in ("committee", "principal"):
        return _printed_role(snapshot.get("role"))
    return snapshot.get("role", "")


def _connection_payload(db, c, version_id, key):
    if c.status == "withdrawn":
        return {
            "id": str(c.id),
            "kind": c.kind,
            "status": "withdrawn",
            "withdrawn_at": iso(c.withdrawn_at),
            "version_id": version_id,
        }
    snapshot = c.target_snapshot or {}
    label, href = snapshot.get("label", c.target_id), snapshot.get("href", "")
    if c.kind == "election":
        label = " · ".join(
            part for part in (_election_name(snapshot), _race_seat(snapshot)) if part
        )
        href = _race_href(snapshot)
    item = {
        "id": str(c.id),
        "kind": c.kind,
        "label": label,
        "href": href,
        # The file page prints "{role} on page {n}" with the page as its link.
        "role": "Named"
        if c.kind == "candidate" and snapshot.get("role") == "named" and c.page
        else _role_line(c.kind, snapshot),
        "quote": c.quote,
        "page": c.page,
        "version_id": version_id,
        "checked_at": iso(c.checked_at),
        "status": "checked",
    }
    if c.kind == "expense":
        item.update(
            reported_amount=_money(snapshot.get("source_row", {}).get("amount"))
            if snapshot.get("source_row", {}).get("amount") is not None
            else None,
            reported_date=snapshot.get("source_row", {}).get("transaction_date"),
            source_changed=_expense_changed(db, c),
            href=f"/money/ads/files/{quote(key)}?version={version_id}&copy={c.publication_id}&expense={c.id}",
            evidence_label=f"Row {snapshot.get('source_row_number')} in Alethical’s saved copy of the Campaign Finance Board records",
        )
    return item


@projection(scope="file")
def file_detail(db, key, version=None, copy_id=None):
    facility, file_id = identity(key)
    docs = list(
        db.scalars(
            _documents(db, facility)
            .where(m.FCCDocument.file_id == file_id)
            .order_by(m.FCCDocument.first_seen_at.desc(), m.FCCDocument.content_hash)
        )
    )
    if not docs:
        raise LookupError("Not found")
    pubs = list(
        db.scalars(
            select(m.TVAdPublication)
            .where(
                m.TVAdPublication.facility_id == facility,
                m.TVAdPublication.file_id == file_id,
            )
            .order_by(m.TVAdPublication.created_at.desc())
        )
    )
    by_hash: dict[str, m.TVAdPublication] = {}
    for p in pubs:
        if p.status != "withdrawn" and p.metadata_approved:
            by_hash.setdefault(p.content_hash, p)
    current_docs = sorted(
        docs,
        key=lambda d: (d.last_downloaded_at, d.last_seen_at, d.content_hash),
        reverse=True,
    )
    selected = (
        by_hash.get(version)
        if version
        else next(
            (
                by_hash[d.content_hash]
                for d in current_docs
                if d.content_hash in by_hash
            ),
            None,
        )
    )
    if copy_id is not None:
        exact = next(
            (
                p
                for p in pubs
                if p.id == copy_id and (not version or p.content_hash == version)
            ),
            None,
        )
        if exact is None:
            raise LookupError("Not found")
        if exact.status == "withdrawn":
            return {
                "key": key,
                "copy_status": "withdrawn",
                "withdrawn_at": iso(exact.withdrawn_at),
                "versions": [],
            }
        selected = exact if exact.metadata_approved else None
    if _archive_access(db) and copy_id is None:
        requested = (
            next((d for d in docs if d.content_hash == version), None)
            if version
            else current_docs[0]
        )
        if requested is None:
            raise LookupError("Not found")
        if (
            selected is None
            or selected.content_hash != requested.content_hash
            or selected.status != "approved"
        ):
            return _archive_detail(db, key, requested, docs, current_docs[0], pubs)
    versions = [
        {
            "id": d.content_hash,
            "first_saved_at": iso(d.first_seen_at),
            "uploaded_at": d.uploaded_at,
            "status": _version_status(d.content_hash, pubs)
            if _archive_access(db)
            else (
                by_hash[d.content_hash].status
                if d.content_hash in by_hash
                else "withdrawn"
                if any(
                    p.content_hash == d.content_hash and p.status == "withdrawn"
                    for p in pubs
                )
                else "pending"
            ),
        }
        for d in docs
    ]
    if not selected:
        withdrawn = next(
            (
                p
                for p in pubs
                if p.status == "withdrawn"
                and (not version or p.content_hash == version)
            ),
            None,
        )
        if withdrawn:
            return {
                "key": key,
                "copy_status": "withdrawn",
                "withdrawn_at": iso(withdrawn.withdrawn_at),
                "versions": versions,
            }
        # Unapproved listing names/labels are not a safe title or metadata fallback.
        raise LookupError("Not found")
    doc = _document(db, selected)
    approved = selected.status == "approved"
    facts = [
        _fact_payload(db, f, selected.content_hash)
        for f in _facts(db, selected.id)
        if approved and (f.publication_approved or f.status == "withdrawn")
    ]
    date_fields = {"Invoice date", "Scheduled airing", "Start date", "End date"}
    connections = [
        _connection_payload(db, c, selected.content_hash, key)
        for c in db.scalars(
            select(m.TVAdConnection)
            .where(
                m.TVAdConnection.publication_id == selected.id,
                m.TVAdConnection.scope == "file",
            )
            .order_by(m.TVAdConnection.checked_at, m.TVAdConnection.id)
        )
        if approved and (c.publication_approved or c.status == "withdrawn")
    ]
    artifacts = {part["page"]: part for part in selected.artifacts.get("pages", [])}
    pages = (
        [
            {
                "number": part["page"],
                "text": part.get("text"),
                "text_status": {
                    "readable": "ready",
                    "unreadable": "failed",
                    "not_read": "pending",
                }.get(part.get("text_status"), part.get("text_status", "ready")),
                "image_path": f"/ads/files/{quote(key)}/pages/{part['page']}?version={selected.content_hash}&copy={selected.id}"
                if part["page"] in artifacts
                else None,
            }
            for part in selected.safe_pages
        ]
        if approved
        else []
    )
    other = [
        _row(db, p)
        for p in _latest_copies(db, facility)
        if p.file_id != file_id and _document(db, p).folder_id == doc.folder_id
    ][:12]
    return {
        **_row(db, selected),
        "agencies": _file_agencies(db, selected),
        "folder": {
            "key": file_key(facility, doc.folder_id),
            "label": selected.safe_folder,
        },
        "fcc_url": doc.url,
        "fcc_available": _fcc_available(db, facility, file_id),
        "versions": versions,
        "version_id": selected.content_hash,
        "copy_id": str(selected.id),
        "copy_status": "approved" if approved else "not_ready",
        "page_count": len(pages),
        "pages": pages,
        "facts": [f for f in facts if f["kind"] not in date_fields],
        "dates": [f for f in facts if f["kind"] in date_fields],
        "connections": [c for c in connections if c["kind"] != "related_document"],
        "related": _related(db, selected),
        "other_files": other,
        "source_changed": current_docs[0].content_hash != selected.content_hash,
        "current_source_version": current_docs[0].content_hash,
        "newest_approved_version": next(
            (
                d.content_hash
                for d in current_docs
                if d.content_hash in by_hash
                and by_hash[d.content_hash].status == "approved"
            ),
            None,
        ),
    }


def _file_agencies(db, copy):
    """Each printed agency name on this file, with its page of files printing it."""
    return [
        {"key": agency_key(name), "name": name, "unchecked": pending}
        for name, pending in sorted(_agency_names(db, copy).items())
    ]


def _version_status(content_hash, pubs):
    return (
        "approved"
        if any(p.content_hash == content_hash and p.status == "approved" for p in pubs)
        else "archive"
    )


def _archive_detail(db, key, doc, docs, current, pubs):
    pages = _source_pages(db, doc.content_hash)
    # Text extraction is optional; source pages remain usable before extraction.
    count = max((p.page for p in pages), default=0) or original_page_count(
        db, doc.facility_id, doc.file_id, doc.content_hash
    )
    numbers = range(1, count + 1)
    text_by_page = {p.page: p for p in pages}
    copy = _archive_copy(doc)
    return {
        **_row(db, copy),
        "agencies": _file_agencies(db, copy),
        "folder": {
            "key": file_key(doc.facility_id, doc.folder_id),
            "label": copy.safe_folder,
        },
        "fcc_url": doc.url,
        "fcc_available": _fcc_available(db, doc.facility_id, doc.file_id),
        "versions": [
            {
                "id": d.content_hash,
                "first_saved_at": iso(d.first_seen_at),
                "uploaded_at": d.uploaded_at,
                "status": _version_status(d.content_hash, pubs),
            }
            for d in docs
        ],
        "copy_status": "archive",
        "page_count": len(numbers),
        "pages": [
            {
                "number": n,
                "text": text_by_page[n].text if n in text_by_page else None,
                "text_status": "ready"
                if n in text_by_page and text_by_page[n].status == "readable"
                else "partial"
                if n in text_by_page and text_by_page[n].text
                else "pending",
                "image_path": f"/ads/files/{quote(key)}/source-pages/{n}?version={doc.content_hash}",
            }
            for n in numbers
        ],
        "facts": [],
        "dates": [],
        "connections": [],
        "related": [],
        "other_files": [
            _row(db, p)
            for p in _latest_copies(db, doc.facility_id)
            if p.file_id != doc.file_id and _document(db, p).folder_id == doc.folder_id
        ][:12],
        "current_source_version": current.content_hash,
        "newest_approved_version": next(
            (p.content_hash for p in pubs if p.status == "approved"), None
        ),
    }


def approved_media(db, key, version, copy_id):
    facility, file_id = identity(key)
    p = db.get(m.TVAdPublication, copy_id, populate_existing=True)
    if (
        p is None
        or p.status not in ("approved", "withdrawn")
        or (p.facility_id, p.file_id, p.content_hash) != (facility, file_id, version)
    ):
        raise LookupError("Not found")
    return p


def _folders(db, facility_id=None):
    if _originals(db):
        # A folder approval is alethical.com's public-copy step; Alethical.AI names
        # each folder as its files' station folder does.
        return []
    query = select(m.TVAdFolderApproval).where(
        m.TVAdFolderApproval.status == "approved",
        m.TVAdFolderApproval.facility_id.in_(STATIONS),
    )
    if facility_id:
        query = query.where(m.TVAdFolderApproval.facility_id == facility_id)
    result = {}
    for row in db.scalars(
        query.order_by(m.TVAdFolderApproval.created_at.desc(), m.TVAdFolderApproval.id)
    ):
        result.setdefault((row.facility_id, row.folder_id), row)
    return list(result.values())


def _folder_date_parts(folder):
    return folder.year, folder.category


@projection(scope="folder")
def folder_detail(db, key):
    facility, folder_id = identity(key)
    copies = [
        p
        for p in _latest_copies(db, facility)
        if _document(db, p).folder_id == folder_id
    ]
    folder = next((f for f in _folders(db, facility) if f.folder_id == folder_id), None)
    if not copies and folder is None:
        raise LookupError("Not found")
    first = _representative(copies, lambda c: _document(db, c)) if copies else None
    doc = _document(db, first) if first else None
    if folder:
        year, category = _folder_date_parts(folder)
        label = folder.safe_label
    else:
        assert doc is not None and first is not None
        year, category = doc.year, first.category
        label = first.safe_folder
    relationship = None
    if folder:
        relationship = db.scalar(
            select(m.TVAdConnection)
            .where(
                m.TVAdConnection.facility_id == facility,
                m.TVAdConnection.folder_id == folder_id,
                m.TVAdConnection.folder_content_hash == folder.content_hash,
                m.TVAdConnection.scope == "folder",
                m.TVAdConnection.status == "checked",
                ~select(m.FinanceTVCopyWithdrawal.id)
                .where(m.FinanceTVCopyWithdrawal.connection_id == m.TVAdConnection.id)
                .exists()
                if _originals(db)
                else true(),
                m.TVAdConnection.publication_approved.is_(True),
            )
            .order_by(m.TVAdConnection.checked_at.desc())
            .limit(1)
        )
    elif _originals(db):
        relationship = db.scalar(
            select(m.TVAdConnection)
            .where(
                m.TVAdConnection.facility_id == facility,
                m.TVAdConnection.folder_id == folder_id,
                m.TVAdConnection.scope == "folder",
                m.TVAdConnection.status == "checked",
                ~select(m.FinanceTVCopyWithdrawal.id)
                .where(m.FinanceTVCopyWithdrawal.connection_id == m.TVAdConnection.id)
                .exists()
                if _originals(db)
                else true(),
            )
            .order_by(m.TVAdConnection.checked_at.desc(), m.TVAdConnection.id)
            .limit(1)
        )
    source = (
        sorted(
            _folder_observations(db, facility, folder_id, folder.content_hash),
            key=lambda row: (row.observed_at, str(row.scan_id)),
            reverse=True,
        )[0].url
        if folder
        else STATIONS[facility].root_url
    )
    return {
        "key": key,
        "label": label,
        "station": STATIONS[facility].call_sign,
        "year": year,
        "category": category,
        "fcc_url": source,
        "relationship": _connection_payload(
            db, relationship, relationship.folder_content_hash, key
        )
        if relationship
        else None,
        "files": [_row(db, p) for p in copies],
    }


@projection
def agency_detail(db, key):
    groups = defaultdict(list)
    name = None
    # One entry per identical printed address, listing every file that prints it.
    addresses = {}
    unchecked = False
    for current in _latest_copies(db):
        candidates = _names_by_version(db, current)
        candidate = next((name for name in candidates if agency_key(name) == key), None)
        if candidate is None:
            continue
        name = candidate
        p, pending = candidates[name]
        facts = [f for f in _facts(db, p.id) if _shown(db, f)]
        unchecked |= pending
        row = {
            **_row(db, p),
            "agency_unchecked": pending,
            "agency_checked_at": None
            if pending
            else iso(agency_checked_at(db, p, name)),
        }
        groups[(row["station"], row["year"])].append(row)
        for f in facts:
            if (
                f.field == "organization_address"
                and getattr(f, "agency_address_reviewed", False)
                and getattr(f, "organization_name", None) == name
            ):
                entry = addresses.setdefault(
                    f.value, {"address": f.value, "roles": [], "evidence": []}
                )
                entry["roles"].append(f.role)
                entry["evidence"].append(
                    {
                        "file_key": row["key"],
                        "file_name": row["name"],
                        "version_id": p.content_hash,
                        "copy_id": str(p.id),
                        "page": f.page,
                        "uploaded_at": row["uploaded_at"],
                        "checked_at": iso(f.checked_at),
                        **({"quote": f.quote} if _originals(db) else {}),
                        "role": f.role,
                    }
                )
    if name is None:
        raise LookupError("Not found")
    return {
        "key": key,
        "name": name,
        "unchecked": unchecked,
        "payments_href": _payments_href(name, "vendor"),
        "independent_payments_href": _payments_href(name, "independent_vendor"),
        "groups": [
            {"station": station, "year": year, "files": files}
            for (station, year), files in groups.items()
        ],
        "addresses": [
            {
                "address": entry["address"],
                # A role shared by every file is stated once for the address;
                # differing roles stay beside the file that prints each.
                "role": entry["roles"][0] if len(set(entry["roles"])) == 1 else None,
                "evidence": [
                    {**source, "role": None}
                    if len(set(entry["roles"])) == 1
                    else source
                    for source in entry["evidence"]
                ],
            }
            for entry in addresses.values()
        ],
    }


def _payments_href(name, role):
    """Campaign payments under this exact printed name, for one paid-to role."""
    return f"/money/payments?name={quote(name)}&role={role}"


@projection(scope="station")
def station_detail(db, key):
    station = next((s for s in DEFAULT_STATIONS if key in (s.slug, s.call_sign)), None)
    if station is None:
        raise LookupError("Not found")
    # Only approved folder labels/categories are grouped; catalogue totals stay separately labelled.
    copies = _latest_copies(db, station.facility_id)
    grouped = defaultdict(lambda: defaultdict(set))
    files = defaultdict(set)
    for p in copies:
        d = _document(db, p)
        grouped[d.year][p.category].add(d.folder_id)
        files[d.year].add(d.file_id)
    for f in _folders(db, station.facility_id):
        y, c = _folder_date_parts(f)
        grouped[y][c].add(f.folder_id)
    observations = (
        db.execute(
            text("""SELECT DISTINCT ON (url) status FROM fcc_observation
        WHERE facility_id=:id AND kind='folder' ORDER BY url,observed_at DESC,scan_id DESC"""),
            {"id": station.facility_id},
        )
        .scalars()
        .all()
    )
    dates = sources(db, station.call_sign)["stations"][0]
    return {
        **dates,
        "counts": counts(db, station.facility_id, originals=_originals(db)),
        # Folders holding saved records, the same unit as the Stations tab and this
        # page's year table; FCC folder pages we listed (including empty, year and
        # office folders) only feed "Folders we couldn't list".
        "folder_count": len(
            {
                folder
                for cats in grouped.values()
                for ids in cats.values()
                for folder in ids
            }
        ),
        "folder_failures": sum(s == "failed" for s in observations),
        "years": [
            {
                "year": year,
                "categories": [
                    {"name": name, "count": len(ids)}
                    for name, ids in sorted(
                        cats.items(), key=lambda item: item[0] or ""
                    )
                ],
                "file_count": len(files[year]),
            }
            for year, cats in sorted(
                grouped.items(), key=lambda x: x[0] or 0, reverse=True
            )
        ],
    }


def _joined(lines):
    return " · ".join(dict.fromkeys(line for line in lines if line))


def _candidate_committees(db, candidate_id):
    """The committees confirmed as this candidate's: the candidate's confirmed
    legislator, then that legislator's confirmed committees. Names alone never
    connect them, so an unconfirmed candidate has none."""
    from zoneinfo import ZoneInfo

    from alethical.api.services.candidate_legislators import confirmed_legislator
    from alethical.api.services.legislator_finance import confirmed_committee_links

    record = db.get(m.CandidateRecord, candidate_id)
    if record is None:
        return []
    person = confirmed_legislator(
        db,
        record.public_payload,
        today=datetime.now(ZoneInfo("America/Chicago")).date(),
    )
    if not person:
        return []
    return [
        (link.registration_number, link.committee_name)
        for link in confirmed_committee_links(db, UUID(person["id"]))
    ]


def _committee_identity(db, registration_number):
    """The register's own name, office and district for a committee, if held."""
    pointer = db.get(m.CampaignFinanceFilingCurrentSnapshot, True)
    filer = (
        db.get(m.CampaignFinanceFiler, (pointer.snapshot_id, registration_number))
        if pointer and pointer.snapshot_id
        else None
    )
    if filer is None:
        return None
    return {"name": filer.name, "office": filer.office, "district": filer.district}


def _lookup_checks(db, p, kind, target, race_context, committees):
    """1 version's standing file connections, those a connection lookup names,
    and those naming each of a candidate's confirmed committees."""
    checked = (
        [
            c
            for c in _original_checks(db)["connections"].get(p.id, [])
            if c.status == "checked"
        ]
        if _originals(db)
        else list(
            db.scalars(
                select(m.TVAdConnection).where(
                    m.TVAdConnection.publication_id == p.id,
                    m.TVAdConnection.scope == "file",
                    m.TVAdConnection.status == "checked",
                    m.TVAdConnection.publication_approved.is_(True),
                )
            )
        )
    )
    if kind == "name":
        matches = [
            f
            for f in _facts(db, p.id)
            if f.field == "agency_name" and f.value == target and _shown(db, f)
        ]
    elif kind == "race":
        matches = [
            c
            for c in checked
            if c.kind == "election"
            and (c.target_snapshot or {}).get("money_context") == race_context
        ]
    else:
        matches = [c for c in checked if c.kind == kind and c.target_id == target]
    hits = {
        registration_number: [
            c
            for c in checked
            if c.kind == "committee" and c.target_id == registration_number
        ]
        for registration_number, _ in committees
    }
    return checked, matches, hits


def _connected_files(db, kind, target, registrations, *, targets=None):
    """Every file (station, FCC file id) holding a check, on any version, that a
    connection lookup could match: from copies and Alethical.AI's own checks alike."""
    copy = m.TVAdPublication
    copies = (copy.status != "draft", copy.facility_id.in_(STATIONS))
    if kind == "name":
        query = (
            select(copy.facility_id, copy.file_id)
            .join(m.TVAdFact, m.TVAdFact.publication_id == copy.id)
            .where(
                *copies,
                m.TVAdFact.field == "agency_name",
                m.TVAdFact.value == target,
            )
            .union(
                select(m.FinanceTVFact.facility_id, m.FinanceTVFact.file_id).where(
                    m.FinanceTVFact.facility_id.in_(STATIONS),
                    m.FinanceTVFact.field == "agency_name",
                    m.FinanceTVFact.value == target,
                )
            )
        )
    else:

        def names(model):
            if targets is not None:
                return tuple_(model.kind, model.target_id).in_(sorted(targets))
            condition = (
                model.kind == "election"
                if kind == "race"
                else (model.kind == kind) & (model.target_id == target)
            )
            if registrations:
                condition |= (model.kind == "committee") & model.target_id.in_(
                    registrations
                )
            return condition

        query = (
            select(copy.facility_id, copy.file_id)
            .join(m.TVAdConnection, m.TVAdConnection.publication_id == copy.id)
            .where(
                *copies,
                m.TVAdConnection.scope == "file",
                names(m.TVAdConnection),
            )
            .union(
                select(
                    m.FinanceTVConnection.facility_id, m.FinanceTVConnection.file_id
                ).where(
                    m.FinanceTVConnection.facility_id.in_(STATIONS),
                    names(m.FinanceTVConnection),
                )
            )
        )
    return {tuple(row) for row in db.execute(query)}


def _profile_connected(db, profile_groups):
    """Read each file once, retaining each group's newest checked exact version."""
    if not _originals(db):
        raise ValueError("Profile connections require the Alethical.AI reading")
    targets = set().union(*(group.targets for group in profile_groups))
    files, groups = [], [[] for _ in profile_groups]
    if targets:
        _original_checks(db, _connected_files(db, None, None, [], targets=targets))
        for current in _latest_copies(db, metadata=False):
            remaining = set(range(len(profile_groups)))
            first = None
            for version in _file_versions(db, current):
                checked, _, _ = _lookup_checks(db, version, None, None, None, [])
                for index in sorted(remaining):
                    group = profile_groups[index]
                    matches = [
                        c for c in checked if (c.kind, c.target_id) in group.targets
                    ]
                    if not matches:
                        continue
                    row = {
                        **_row(db, version),
                        "page": _cited_page(matches),
                        "role": _joined(
                            _candidate_role(
                                (c.target_snapshot or {}).get("role"), c.page
                            )
                            if c.kind == "candidate"
                            else _role_line(c.kind, c.target_snapshot or {})
                            for c in matches
                        ),
                    }
                    groups[index].append(row)
                    first = first or row
                    remaining.remove(index)
                if not remaining:
                    break
            if first is not None:
                files.append(first)
    return {
        "agency_key": None,
        "exact_name_count": len(files),
        "files": files,
        "total": len(files),
        "groups": [
            {"label": group.label, "kind": group.kind, "files": rows}
            for group, rows in zip(profile_groups, groups)
            if rows
        ],
    }


@projection
def connected(db, kind, target, *, profile_groups=None):
    if profile_groups is not None:
        return _profile_connected(db, profile_groups)
    rows = []
    groups = defaultdict(list)
    race_context = None
    if kind == "race":
        try:
            race_context = json.loads(target)
        except (ValueError, TypeError):
            raise ValueError("Invalid race context") from None
        if not isinstance(race_context, dict) or set(race_context) != {
            "office",
            "district",
            "year",
        }:
            raise ValueError("Invalid race context")
        if not isinstance(race_context["office"], str) or not isinstance(
            race_context["year"], int
        ):
            raise ValueError("Invalid race context")
    committees = _candidate_committees(db, target) if kind == "candidate" else []
    # Files bought or named by the candidate's own committee come first, and are
    # never mixed with files that merely print the candidate's name.
    # Keyed by registration number: 2 committees may share a reviewed name.
    labels = {}
    for registration_number, name in committees:
        labels[("committee", registration_number)] = (
            f"Files with a checked connection to {name}"
        )
        groups[("committee", registration_number)]
    named = "Station files that name this candidate"
    if _originals(db):
        # Read checks only for the files holding 1 this lookup could match.
        _original_checks(
            db, _connected_files(db, kind, target, [r for r, _ in committees])
        )
    for current in _latest_copies(db, metadata=False):
        # In Alethical.AI's reading a file matches on any version, under the row of
        # the newest version holding a check this lookup names.
        for p in _file_versions(db, current):
            checked, matches, hits = _lookup_checks(
                db, p, kind, target, race_context, committees
            )
            if matches or any(hits.values()):
                break
        row = None
        for registration_number, name in committees:
            if hits[registration_number]:
                row = row or _row(db, p)
                groups[("committee", registration_number)].append(
                    {
                        **row,
                        **(
                            {"page": _cited_page(hits[registration_number])}
                            if _originals(db)
                            else {}
                        ),
                        "role": _joined(
                            _printed_role((c.target_snapshot or {}).get("role"))
                            for c in hits[registration_number]
                        ),
                    }
                )
        if not matches:
            if row:
                if _originals(db):
                    row = {
                        **row,
                        "page": _cited_page(
                            [c for group in hits.values() for c in group]
                        ),
                    }
                rows.append(row)
            continue
        row = row or _row(db, p)
        if _originals(db):
            row = {**row, "page": _cited_page(matches)}
        snapshots = [(getattr(c, "target_snapshot", {}) or {}, c) for c in matches]
        if kind == "race":
            for label in sorted(
                {
                    str(s.get("election_stage", "")).capitalize() + " election"
                    for s, _ in snapshots
                }
            ):
                groups[label].append(
                    {
                        **row,
                        "role": label,
                        **(
                            {
                                "page": _cited_page(
                                    [
                                        c
                                        for s, c in snapshots
                                        if str(s.get("election_stage", "")).capitalize()
                                        + " election"
                                        == label
                                    ]
                                )
                            }
                            if _originals(db)
                            else {}
                        ),
                    }
                )
        elif kind == "candidate":
            groups[named].append(
                {
                    **row,
                    "role": _joined(
                        _candidate_role(s.get("role"), getattr(c, "page", None))
                        for s, c in snapshots
                    ),
                }
            )
        else:
            groups[""].append(
                {
                    **row,
                    "role": _joined(_role_line(kind, s) for s, _ in snapshots),
                    "election": _joined(
                        _election_name(c.target_snapshot or {})
                        for c in checked
                        if c.kind == "election"
                    )
                    or None,
                }
            )
        rows.append(row)
    result = {
        "agency_key": agency_key(target) if kind == "name" and rows else None,
        "exact_name_count": len(rows),
        "files": rows,
        "total": len(rows),
        "groups": [
            {
                "label": labels.get(key, key),
                "files": items,
                **(
                    {
                        "kind": "committee"
                        if kind == "committee"
                        or isinstance(key, tuple)
                        and key[0] == "committee"
                        else "named"
                    }
                    if _originals(db)
                    else {}
                ),
            }
            for key, items in groups.items()
            if items
        ],
    }
    if kind == "committee":
        result["committee"] = _committee_identity(db, target)
    return result


def _cited_page(checks):
    """A held page cited by these checks; no guessed first page."""
    pages = [c.page for c in checks if getattr(c, "page", None) is not None]
    return min(pages) if pages else None


def _fcc_available(db, facility, file_id):
    status = db.scalar(
        select(m.FCCObservation.status)
        .where(
            m.FCCObservation.facility_id == facility,
            m.FCCObservation.kind == "file",
            m.FCCObservation.details["file_id"].astext == file_id,
            m.FCCObservation.status.in_(["stored", "failed", "unavailable"]),
        )
        .order_by(m.FCCObservation.observed_at.desc(), m.FCCObservation.scan_id.desc())
        .limit(1)
    )
    return status == "stored"


def _related(db, publication):
    rows = []
    for c in db.scalars(
        select(m.TVAdConnection).where(
            m.TVAdConnection.publication_id == publication.id,
            m.TVAdConnection.kind == "related_document",
            m.TVAdConnection.status == "checked",
            m.TVAdConnection.publication_approved.is_(True),
        )
    ):
        target = db.get(m.TVAdPublication, UUID(c.target_id), populate_existing=True)
        if target is None or target.status != "approved":
            continue
        row = _row(db, target)
        rows.append({**row, "reference": c.quote, "checked_at": iso(c.checked_at)})
    return rows


def _expense_link(db, c):
    snapshot = c.target_snapshot or {}
    raw = snapshot.get("expense_link_id")
    if not raw:
        return None
    try:
        link = db.get(m.FCCExpenseLink, UUID(raw), populate_existing=True)
    except ValueError:
        return None
    p = db.get(m.TVAdPublication, c.publication_id, populate_existing=True)
    if (
        link is None
        or p is None
        or link.status != "accepted"
        or link.content_hash != p.content_hash
        or any(
            str(snapshot.get(key)) != str(getattr(link, key))
            for key in (
                "source_dataset",
                "source_snapshot_id",
                "source_content_hash",
                "source_row_number",
                "extraction_version",
            )
        )
        or snapshot.get("source_row") != link.source_row
        or (
            snapshot.get("facility_id"),
            snapshot.get("file_id"),
            snapshot.get("content_hash"),
        )
        != (p.facility_id, p.file_id, p.content_hash)
    ):
        return None
    return link


def _expense_changed(db, c):
    link = _expense_link(db, c)
    return link is None or not fcc_expense_links.link_state(db, link)["current"]


def _money(value):
    try:
        number = Decimal(str(value).replace("$", "").replace(",", ""))
        if number.is_finite():
            whole = int(number)
            return f"−${abs(whole):,}" if whole < 0 else f"${whole:,}"
    except (ValueError, InvalidOperation):
        pass
    return str(value)


def expense_detail(db, connection_id):
    c = db.get(m.TVAdConnection, connection_id, populate_existing=True)
    if (
        c is None
        or c.kind != "expense"
        or c.status != "checked"
        or not c.publication_approved
    ):
        raise LookupError()
    p = db.get(m.TVAdPublication, c.publication_id, populate_existing=True)
    if p is None or p.status != "approved":
        raise LookupError()
    # Keep the exact reviewed row even when an archive match later changes.
    evidence = c.target_snapshot or {}
    try:
        snapshot_id = UUID(evidence["source_snapshot_id"])
    except (ValueError, KeyError):
        raise LookupError() from None
    snapshot = db.get(m.CampaignFinanceSnapshot, snapshot_id)
    body = db.get(m.CampaignFinanceSnapshotBody, snapshot_id)
    if (
        snapshot is None
        or body is None
        or snapshot.content_hash != evidence.get("source_content_hash")
    ):
        raise LookupError()
    row = evidence.get("source_row", {})
    labels = {
        "committee_name": "Committee",
        "spender": "Spender",
        "vendor_name": "Vendor",
        "payee": "Payee",
        "recipient": "Recipient",
        "amount": "Reported amount",
        "transaction_date": "Reported date",
        "date": "Reported date",
        "purpose": "Purpose",
        "description": "Description",
        "registration_number": "Registration number",
    }
    fields = [
        {
            "label": label,
            "value": _money(row[key]) if key == "amount" else str(row[key]),
        }
        for key, label in labels.items()
        if row.get(key) is not None
    ]
    return {
        "id": str(c.id),
        "label": "Reported campaign expense",
        "dataset": evidence["source_dataset"],
        "source_date": iso(source_copy_date(db, snapshot.dataset, snapshot.id))
        if snapshot
        else None,
        "source_url": snapshot.source_url if snapshot else None,
        "source_changed": _expense_changed(db, c),
        "fields": fields,
        "checked_at": iso(c.checked_at),
        "evidence": {"page": c.page, "quote": c.quote, "version_id": p.content_hash},
        "file": {
            "key": file_key(p.facility_id, p.file_id),
            "name": p.safe_title,
            "copy_id": str(p.id),
            "version_id": p.content_hash,
        },
    }


def _fact_history(db, fact):
    result = []
    seen = set()
    current = fact
    while current.supersedes_id and current.supersedes_id not in seen:
        seen.add(current.supersedes_id)
        old = db.get(m.TVAdFact, current.supersedes_id)
        if (
            old is None
            or (
                _originals(db)
                and db.scalar(
                    select(m.FinanceTVCopyWithdrawal.id).where(
                        m.FinanceTVCopyWithdrawal.fact_id == old.id
                    )
                )
            )
            or old.publication_id != fact.publication_id
            or not (old.history_publication_approved or _originals(db))
        ):
            break
        result.append(
            {
                "value": _money(old.value)
                if old.field.endswith("_amount")
                else old.value,
                "corrected_at": iso(current.checked_at),
            }
        )
        current = old
    return result
