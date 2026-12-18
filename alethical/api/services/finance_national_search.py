"""Alethical.AI Media buys search over every indexed FCC filing, read from local disk.

The active release names one verified SQLite file in private R2. The API copies it
to local disk once, checks its SHA-256 and then answers every search there, so the
filing rows never cross Supabase. The active release itself is read from Supabase at
most once per 30 seconds per process, so an activation takes effect within 30
seconds. Until the copy is ready, reads answer 503 and the page offers a retry.
"""

from __future__ import annotations

import gzip
import hashlib
import heapq
import json
import logging
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import time
import unicodedata
from dataclasses import dataclass, field
from itertools import islice
from pathlib import Path
from typing import Literal
from weakref import ReferenceType, ref

from sqlalchemy import select
from sqlalchemy.orm import Session

from alethical.api.problems import problem_exception
from alethical.db.models import NationalFCCSearchRelease as Release

log = logging.getLogger(__name__)
FORMAT = 2
PAGE_SIZE = 25
PREVIEW_SIZE = 5
MAX_PAGE = 2_000_000  # All years exceeds the former 2.5 million filing limit.
RELEASE_TTL_SECONDS = 30.0
LOAD_RETRY_SECONDS = 30.0
SERVICE_LABEL = {
    "TV": "TV",
    "FM": "FM radio",
    "AM": "AM radio",
    "CABLE": "Cable",
    "DBS": "Satellite TV",
    "SDARS": "Satellite radio",
}
PDF_STATE = {0: "unchecked", 1: "saved", 2: "unavailable"}
WORD = re.compile(r"[0-9A-Za-zÀ-￿]+")
# The search file's tokenizer splits on every character that is not a letter or a
# number, so each typed word is matched as those pieces.
TOKEN = re.compile(r"[^\W_]+")
UUID = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
OBJECT_KEY = re.compile(
    r"fcc-national/v1/search/sha256/([a-f0-9]{2})/([a-f0-9]{64})\.sqlite\.gz"
)


class _FilePin:
    """Lives as long as any Ready for these bytes is still serving a request."""


@dataclass(frozen=True)
class Ready:
    release_id: str
    path: Path
    meta: dict
    _pin: _FilePin = field(default_factory=_FilePin, repr=False, compare=False)


class SearchFiles:
    """One verified local copy per release; the previous copy serves until a new one is ready."""

    def __init__(self, root: Path, clock=time.monotonic):
        self.root = root
        self.clock = clock
        self.lock = threading.RLock()
        self.ready: Ready | None = None
        self.loading: str | None = None
        self.failed: str | None = None
        self.retry_not_before = 0.0
        self._retired: tuple[Path, ReferenceType[_FilePin]] | None = None
        self._retry_cleanup_at = 0.0
        self.release = None
        self.release_read_at: float | None = None

    def _active(self, db: Session):
        """The active release, read from the database at most once per 30 seconds."""
        now = self.clock()
        with self.lock:
            if (
                self.release_read_at is not None
                and now - self.release_read_at < RELEASE_TTL_SECONDS
            ):
                return self.release
        release = db.execute(
            select(
                Release.release_id,
                Release.object_key,
                Release.sqlite_sha256,
                Release.stored_sha256,
            ).where(Release.active)
        ).one_or_none()
        with self.lock:
            self.release, self.release_read_at = release, now
        return release

    def current(self, db: Session) -> Ready:
        release = self._active(db)
        if release is None:
            raise LookupError("No search release")
        with self.lock:
            self._prune_retired()
            ready = self.ready
            if ready is not None and ready.release_id == release.release_id:
                # A rollback can make the verified copy current again.
                self.failed = None
                self.retry_not_before = 0.0
                return ready
            # One writer at a time. A failed grant lookup or thread start never
            # reaches _load, so it must release its own claim for the next try.
            if (
                self.loading is None
                and self._retired is None
                and self.clock() >= self.retry_not_before
            ):
                self.loading = release.release_id
                try:
                    store = _member_store(db)
                    threading.Thread(
                        target=self._load, args=(release, store), daemon=True
                    ).start()
                except Exception as error:
                    self._record_load_failure(error)
            loading = self.loading is not None
        if ready is not None:
            return ready
        if not loading:
            raise problem_exception(
                503, "Search unavailable", "Filings could not be loaded. Try again."
            )
        raise problem_exception(
            503,
            "Search is starting",
            "Filings are loading. Try again in a moment.",
            type_slug="search-loading",
        )

    def _record_load_failure(self, error: Exception) -> None:
        # Called with the lock held. Keep the failure visible until verified
        # bytes are served, and bound retries triggered by reader traffic.
        self.loading = None
        self.failed = type(error).__name__
        self.retry_not_before = self.clock() + LOAD_RETRY_SECONDS

    def _last_reader_finished(self, pin: ReferenceType[_FilePin]) -> None:
        with self.lock:
            if self._retired is not None and self._retired[1] is pin:
                self._prune_retired()

    def _prune_retired(self) -> None:
        # Called with the lock held. Cap the cache at one retired copy even
        # when the OS temporarily refuses to remove a file.
        if self._retired is None or self.clock() < self._retry_cleanup_at:
            return
        path, pin = self._retired
        if pin() is not None:
            return
        try:
            path.unlink(missing_ok=True)
        except OSError as error:
            self._retry_cleanup_at = self.clock() + LOAD_RETRY_SECONDS
            log.warning(
                "Old national FCC search file could not be removed: %s",
                type(error).__name__,
            )
            return
        self._retired = None

    def _load(self, release, store) -> None:
        try:
            match = OBJECT_KEY.fullmatch(release.object_key)
            if not match or not re.fullmatch(r"[a-f0-9]{64}", release.sqlite_sha256):
                raise ValueError("The search release names an unexpected object")
            self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
            if self.root.is_symlink() or self.root.stat().st_uid != os.getuid():
                raise PermissionError(
                    "Search cache directory is not owned by the service"
                )
            # Fixed slots cap full-size candidates across failed loads and
            # restarts. Honor the old content-addressed cache on a cold start.
            slots = (self.root / "slot-a.sqlite", self.root / "slot-b.sqlite")
            current = self.ready
            candidates = (
                (current.path,)
                if current
                else (*slots, self.root / f"{release.sqlite_sha256}.sqlite")
            )
            target = next(
                (path for path in candidates if _verified(path, release.sqlite_sha256)),
                None,
            )
            if target is None:
                target = slots[1] if current and current.path == slots[0] else slots[0]
                if not _verified(target, release.sqlite_sha256):
                    _download(store, release, target)
            meta = _meta(target)
            if meta.get("format") != FORMAT:
                raise ValueError("The search file has a format this server cannot read")
        except Exception as error:  # noqa: BLE001 - reported, the old copy keeps serving
            log.warning(
                "National FCC search file did not load: %s", type(error).__name__
            )
            with self.lock:
                self._record_load_failure(error)
            return
        with self.lock:
            previous = self.ready
            if previous and previous.path == target:
                self.ready = Ready(release.release_id, target, meta, previous._pin)
            else:
                self.ready = Ready(release.release_id, target, meta)
                if previous:
                    self._retired = (
                        previous.path,
                        ref(previous._pin, self._last_reader_finished),
                    )
            self.loading = None
            self.failed = None
            self.retry_not_before = 0.0


def _member_store(db):
    from alethical.pipeline.national_fcc_read_grant import member_file_store

    try:
        return member_file_store(db)
    except Exception:  # noqa: BLE001
        raise problem_exception(
            503, "Search unavailable", "Filings could not be loaded. Try again."
        ) from None


def _digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _verified(path: Path, digest: str) -> bool:
    return path.is_file() and _digest(path) == digest


def _download(store, release, target: Path) -> None:
    # A process interruption can leave staging files. Reuse these exact paths
    # so repeated restarts cannot accumulate new copies of partial downloads.
    staging = target.parent / ".search-download"
    staging.mkdir(mode=0o700, exist_ok=True)
    if staging.is_symlink() or staging.stat().st_uid != os.getuid():
        raise PermissionError("Invalid search staging directory")
    packed = staging / "search.sqlite.gz"
    unpacked = staging / "search.sqlite"
    try:
        for path in (packed, unpacked):
            path.unlink(missing_ok=True)
        packed_hash = hashlib.sha256()
        with packed.open("xb") as out:
            body = store._client.get_object(
                Bucket=store.bucket, Key=release.object_key
            )["Body"]
            try:
                while block := body.read(1 << 20):
                    packed_hash.update(block)
                    out.write(block)
            finally:
                body.close()
        if packed_hash.hexdigest() != release.stored_sha256:
            raise ValueError("Stored search file failed verification")
        with gzip.open(packed, "rb") as src, unpacked.open("xb") as dst:
            shutil.copyfileobj(src, dst, 1 << 20)
        if _digest(unpacked) != release.sqlite_sha256:
            raise ValueError("Unpacked search file failed verification")
        os.replace(unpacked, target)
    finally:
        for path in (packed, unpacked):
            try:
                path.unlink(missing_ok=True)
            except OSError as error:
                log.warning(
                    "Could not remove staged national FCC search file: %s",
                    type(error).__name__,
                )


def _meta(path: Path) -> dict:
    with _open(path) as db:
        return {k: json.loads(v) for k, v in db.execute("SELECT key, value FROM meta")}


def _open(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    db.row_factory = sqlite3.Row
    return db


FILES = SearchFiles(
    Path(os.environ.get("ALETHICAL_FCC_SEARCH_DIR") or tempfile.gettempdir())
    / "alethical-fcc-search"
)


# A new server reports ready once its search file is loaded, so a deploy or
# restart keeps the previous server answering searches meanwhile. After this
# long it reports ready anyway and searches answer "Filings are loading".
WARM_GRACE_SECONDS = 240
_warm = {"started": None, "no_release": False}


def warm() -> None:
    """Start copying the active search file when the server starts."""
    from alethical.db.session import get_session_factory

    _warm["started"] = time.monotonic()

    def run():
        try:
            with get_session_factory()() as db:
                FILES.current(db)
        except LookupError:
            _warm["no_release"] = True
        except Exception:  # noqa: BLE001 - a search request retries the load
            pass

    threading.Thread(target=run, daemon=True).start()


def ready_for_traffic(now: float | None = None) -> bool:
    started = _warm["started"]
    if started is None or _warm["no_release"] or FILES.ready is not None:
        return True
    if FILES.failed and FILES.loading is None:
        return True
    return (
        now if now is not None else time.monotonic()
    ) - started >= WARM_GRACE_SECONDS


# ------------------------------------------------------------------ queries


def _words(query: str) -> list[str]:
    return [t for w in WORD.findall(query) for t in TOKEN.findall(w)][:12]


def _expression(words) -> str | None:
    return " AND ".join(f'"{w}"*' for w in words) or None


def match_expression(query: str) -> str | None:
    """Every typed word must start a word in the labels."""
    return _expression(_words(query))


def _fold(word: str) -> str:
    """The tokenizer's own case and accent folding."""
    return "".join(
        c
        for c in unicodedata.normalize("NFD", word.lower())
        if not unicodedata.combining(c)
    )


def filing_terms(query: str) -> tuple[list[str], list[str]]:
    """Split the typed words for the filing index.

    Every folder path starts "Political Files/<year>", so the index leaves out those
    3 words: a word that starts "political" or "files" matches every filing, and a
    word that starts the year matches every filing of that year. Returns the words
    the index must match and the words that can only start a year.
    """
    indexed, year_words = [], []
    for word in _words(query):
        folded = _fold(word)
        if "political".startswith(folded) or "files".startswith(folded):
            continue
        (year_words if folded.isdigit() and len(folded) <= 4 else indexed).append(word)
    return indexed, year_words


def filing_expression(query: str, year: int) -> str | None:
    indexed, year_words = filing_terms(query)
    words = [*indexed, *(w for w in year_words if not str(year).startswith(_fold(w)))]
    return _expression(words)


def _page(page: int) -> int:
    return min(MAX_PAGE, max(1, page))


def about(meta: dict) -> dict:
    return {
        "filings": meta["filings"],
        "index_through": meta["index_through"],
        "saved": meta["saved"],
        "saved_updated": meta["saved_updated"],
        "complete": meta["unchecked"] == 0,
    }


def _years(db) -> list[int]:
    return [r[0] for r in db.execute("SELECT year FROM years ORDER BY year DESC")]


def _text(value):
    """A file or download ID as the FCC writes it."""
    if isinstance(value, bytes) and len(value) == 16:
        h = value.hex()
        return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}"
    return value


def _compact(value: str):
    return bytes.fromhex(value.replace("-", "")) if UUID.fullmatch(value) else value


def _day(value) -> str | None:
    if value is None:
        return None
    text = f"{value:08d}"
    return f"{text[:4]}-{text[4:6]}-{text[6:]}"


def _key(r) -> str:
    return f"{r['service']}|{r['entity_id']}|{_text(r['file_id'])}"


ROW_SOURCE = "filings f JOIN folders d ON d.id = f.folder_id JOIN outlets o ON o.id = f.outlet_id"
FILING_FIELDS = (
    "f.id, f.file_id, f.name, f.uploaded, f.pdf, f.mn_key, f.sha256, d.path AS folder,"
    " o.name AS station, o.service, o.entity_id"
)


def _filing_row(r, include_hash=False) -> dict:
    return {
        "key": _key(r),
        "name": r["name"],
        "folder": r["folder"],
        "station": r["station"],
        "service": SERVICE_LABEL.get(r["service"], r["service"]),
        "uploaded": _day(r["uploaded"]),
        "file_id": _text(r["file_id"]),
        "pdf": PDF_STATE[r["pdf"]],
        **(
            {"_content_hash": r["sha256"].hex() if r["sha256"] else None}
            if include_hash
            else {}
        ),
        "minnesota_key": r["mn_key"],
    }


def _rows_by_id(db, ids: list[int], fields: str) -> list:
    if not ids:
        return []
    found = {
        r["id"]: r
        for r in db.execute(
            f"SELECT {fields} FROM {ROW_SOURCE} WHERE f.id IN"
            f" ({','.join('?' * len(ids))})",
            ids,
        )
    }
    return [found[i] for i in ids]


SORT_IN_MEMORY = 20_000


FileYear = int | Literal["all"]


def _annual_matches(db, year, first, last, order, filters, expression, offset):
    """One ordered cursor over the index, plus its exact size before pagination."""
    words = f"filings_fts_{int(year)}"
    value = "f.name" if order == "name_rank" else "f.uploaded"
    if not filters and not expression:
        # Both indexes are contiguous inside one year. Seek directly, even on deep pages.
        return db.execute(
            f"SELECT f.id, {value} FROM filings f WHERE f.{order} BETWEEN ? AND ? ORDER BY f.{order}",
            (first + offset, last),
        ), last - first + 1
    if not filters and order == "id":
        # Walk the FTS row ids directly instead of materializing every hit.
        match = f"FROM {words} WHERE {words} MATCH ?"
        total = db.execute(f"SELECT count(*) {match}", (expression,)).fetchone()[0]
        cursor = db.execute(
            f"SELECT rowid, (SELECT uploaded FROM filings WHERE id={words}.rowid)"
            f" {match} ORDER BY rowid LIMIT -1 OFFSET ?",
            (expression, offset),
        )
        return cursor, total
    where = [f"f.{order} BETWEEN ? AND ?", *filters]
    args = [first, last]
    if expression:
        where.append(f"f.id IN (SELECT rowid FROM {words} WHERE {words} MATCH ?)")
        args.append(expression)
    total = db.execute(
        f"SELECT count(*) FROM filings f WHERE {' AND '.join(where)}", args
    ).fetchone()[0]
    # Sort small name searches in memory. Walk the name index for broad searches.
    hint = ""
    if expression and order == "name_rank" and total > SORT_IN_MEMORY:
        hint = " INDEXED BY filings_name"
        where[-1] = "+" + where[-1]
    cursor = db.execute(
        f"SELECT f.id, {value} FROM filings f{hint} WHERE {' AND '.join(where)}"
        f" ORDER BY f.{order} LIMIT -1 OFFSET ?",
        (*args, offset),
    )
    return cursor, total


def filing_ids(db, *, q, year: FileYear, doctype, pdf_only, sort, offset=0):
    """Merge per-year indexes before paging. Upload dates can cross folder years."""
    order = "name_rank" if sort == "name" else "id"
    filters = []
    if doctype == "orders":
        filters.append("f.orderish = 1")
    if pdf_only:
        filters.append("f.pdf = 1")
    streams = []
    total = 0
    for y, first, last in db.execute(
        "SELECT year, first_id, last_id FROM years ORDER BY year DESC"
    ):
        if year != "all" and year != y:
            continue
        cursor, count = _annual_matches(
            db,
            y,
            first,
            last,
            order,
            filters,
            filing_expression(q, y),
            0 if year == "all" else offset,
        )
        total += count
        streams.append(cursor)
    if offset >= total:
        return iter(()), total
    if year != "all":
        return (row[0] for row in streams[0]), total
    # One head per year in memory. Equal keys keep newest folder year first,
    # then source order. Undated filings sort after dated ones.
    rows = heapq.merge(
        *streams,
        key=(lambda row: row[1]) if sort == "name" else (lambda row: -(row[1] or 0)),
    )
    return (row[0] for row in islice(rows, offset, None)), total


def filings(
    ready: Ready,
    *,
    q: str,
    year: FileYear,
    doctype: str,
    pdf_only: bool,
    sort: str,
    page: int,
    include_hash: bool = False,
    preview: bool = False,
) -> dict:
    page = _page(page)
    size = PREVIEW_SIZE if preview else PAGE_SIZE
    offset = (page - 1) * PAGE_SIZE
    with _open(ready.path) as db:
        years = _years(db)
        ids, total = filing_ids(
            db,
            q=q,
            year=year,
            doctype=doctype,
            pdf_only=pdf_only,
            sort=sort,
            offset=offset,
        )
        rows = _rows_by_id(db, list(islice(ids, size)), FILING_FIELDS)
    return {
        "tab": "all-filings",
        "q": q,
        "year": year,
        "years": years,
        "page": page,
        "page_size": PAGE_SIZE,
        "total": total,
        "rows": [_filing_row(r, include_hash) for r in rows],
        "about": about(ready.meta),
    }


def _directory_query(db, *, table, fields, joins, where, args, sort, page):
    """A normal directory page, or the matching ordered stream for saved reports."""
    clause = " WHERE " + " AND ".join(where) if where else ""
    query = f"SELECT {fields} FROM {table} {joins}{clause} ORDER BY {sort}"
    if page is None:
        return db.execute(query, args), None
    total = db.execute(f"SELECT count(*) FROM {table}{clause}", args).fetchone()[0]
    return db.execute(
        query + " LIMIT ? OFFSET ?", (*args, PAGE_SIZE, (page - 1) * PAGE_SIZE)
    ), total


def advertiser_rows(db, *, q, year: FileYear, page=None):
    where, args = [], []
    if year != "all":
        where.append("d.year = ?")
        args.append(year)
    expression = match_expression(q)
    if expression:
        where.append(
            "d.id IN (SELECT rowid FROM folders_fts WHERE folders_fts MATCH ?)"
        )
        args.append(expression)
    rows, total = _directory_query(
        db,
        table="folders d",
        fields="d.id, d.year, d.label, d.path, d.filings, d.with_pdf, o.name AS station, o.service",
        joins="JOIN outlets o ON o.id = d.outlet_id",
        where=where,
        args=args,
        sort="d.label COLLATE NOCASE, d.id",
        page=page,
    )
    return (
        {
            "key": f"folder-{r['id']}",
            **({"year": r["year"]} if year == "all" else {}),
            "label": r["label"],
            "folder": r["path"],
            "station": r["station"],
            "service": SERVICE_LABEL.get(r["service"], r["service"]),
            "filings": r["filings"],
            "with_pdf": r["with_pdf"],
        }
        for r in rows
    ), total


def outlet_rows(db, *, q, year: FileYear, page=None):
    where, args = [], []
    expression = match_expression(q)
    if expression:
        where.append(
            "o.id IN (SELECT rowid FROM outlets_fts WHERE outlets_fts MATCH ?)"
        )
        args.append(expression)
    # The search builder places each filing in exactly one outlet/year. Sum
    # filings, never unique PDF contents, and retain one row per outlet.
    period = "" if year == "all" else f" AND y.year = {int(year)}"
    rows, total = _directory_query(
        db,
        table="outlets o",
        fields="o.id, o.name, o.service, o.ident, o.place, o.years, o.mn_station,"
        f" (SELECT sum(y.filings) FROM outlet_years y WHERE y.outlet_id=o.id{period}) AS filings,"
        f" (SELECT sum(y.with_pdf) FROM outlet_years y WHERE y.outlet_id=o.id{period}) AS with_pdf",
        joins="",
        where=where,
        args=args,
        sort="o.name COLLATE NOCASE, o.id",
        page=page,
    )
    return (
        {
            "key": f"outlet-{r['id']}",
            "name": r["name"],
            "service": SERVICE_LABEL.get(r["service"], r["service"]),
            "ident": r["ident"],
            "place": r["place"],
            "years": [int(y) for y in r["years"].split(",") if y],
            "filings": r["filings"] or 0,
            "with_pdf": r["with_pdf"] or 0,
            "minnesota_station": r["mn_station"],
        }
        for r in rows
    ), total


def _directory(ready, tab, reader, q, year, page):
    page = _page(page)
    with _open(ready.path) as db:
        rows, total = reader(db, q=q, year=year, page=page)
        return {
            "tab": tab,
            "q": q,
            "year": year,
            "years": _years(db),
            "page": page,
            "page_size": PAGE_SIZE,
            "total": total,
            "rows": list(rows),
        }


def advertisers(ready: Ready, *, q: str, year: FileYear, page: int) -> dict:
    return _directory(ready, "advertisers", advertiser_rows, q, year, page)


def outlets(ready: Ready, *, q: str, year: FileYear, page: int) -> dict:
    return _directory(ready, "stations-and-providers", outlet_rows, q, year, page)


def _by_key(db, key: str, extra: str = ""):
    """One filing by its record key, through the (outlet, file ID) index."""
    parts = key.split("|", 2)
    if len(parts) != 3:
        return None
    service, entity, file_id = parts
    return db.execute(
        "SELECT f.*, d.path AS folder, d.year, o.name AS station, o.service,"
        f" o.entity_id, o.ident, o.place, o.mn_station FROM {ROW_SOURCE}"
        f" WHERE o.service = ? AND o.entity_id = ? AND f.file_id = ? {extra}",
        (service, entity, _compact(file_id)),
    ).fetchone()


def filing(ready: Ready, key: str) -> dict:
    with _open(ready.path) as db:
        r = _by_key(db, key)
    if r is None:
        raise LookupError("Filing not indexed")
    manager = _text(r["manager"])
    return {
        "key": _key(r),
        "name": r["name"],
        "folder": r["folder"],
        "year": r["year"],
        "station": r["station"],
        "service": SERVICE_LABEL.get(r["service"], r["service"]),
        "ident": r["ident"],
        "place": r["place"],
        "file_id": _text(r["file_id"]),
        "uploaded": _day(r["uploaded"]),
        "pdf": PDF_STATE[r["pdf"]],
        "saved_on": r["saved_on"],
        "pages": r["pages"],
        "content_hash": r["sha256"].hex() if r["sha256"] is not None else None,
        "has_text": bool(r["text_key"]),
        "minnesota_key": r["mn_key"],
        "source_url": (
            f"https://files.fcc.gov/download/{manager}.pdf"
            if UUID.fullmatch(manager or "")
            else None
        ),
    }


def saved_national(ready: Ready, q: str, page: int, preview: bool) -> dict:
    """Saved national originals that open in the national file reader."""
    # key_rank orders exactly the saved filings with a SHA-256 by record key.
    where = ["f.key_rank IS NOT NULL"]
    args: list = []
    indexed, year_words = filing_terms(q)
    fts = "(SELECT rowid FROM originals_fts WHERE originals_fts MATCH ?)"
    # Walk the saved originals in key order and check each against the words.
    if indexed:
        where.append(f"+f.id IN {fts}")
        args.append(_expression(indexed))
    for word in year_words:
        where.append(
            f"(+f.id IN {fts} OR f.folder_id IN"
            " (SELECT id FROM folders WHERE substr(year, 1, ?) = ?))"
        )
        args += [_expression([word]), len(word), _fold(word)]
    clause = " AND ".join(where)
    page = _page(page)
    with _open(ready.path) as db:
        ids = [
            r[0]
            for r in db.execute(
                f"SELECT f.id FROM filings f INDEXED BY filings_originals WHERE {clause}"
                " ORDER BY f.key_rank LIMIT ? OFFSET ?",
                (*args, PREVIEW_SIZE if preview else PAGE_SIZE, (page - 1) * PAGE_SIZE),
            )
        ]
        rows = _rows_by_id(
            db,
            ids,
            "f.id, f.file_id, f.name, f.sha256, d.path AS folder, d.year,"
            " o.name AS station, o.service, o.entity_id",
        )
        total = db.execute(
            f"SELECT count(*) FROM filings f INDEXED BY filings_originals WHERE {clause}",
            args,
        ).fetchone()[0]
    return {
        "total": total,
        "rows": [
            {
                "record_key": _key(r),
                "name": r["name"],
                "folder": r["folder"],
                "year": r["year"],
                "sha256": r["sha256"].hex(),
                "station": r["station"],
                "service": r["service"],
            }
            for r in rows
        ],
    }


def original_record(ready: Ready, key: str) -> dict:
    """A saved national original in the same shape as an archive release row."""
    with _open(ready.path) as db:
        r = _by_key(db, key, "AND f.pdf = 1 AND f.sha256 IS NOT NULL")
    if r is None:
        raise LookupError("No saved original")
    sha = r["sha256"].hex()
    manager = _text(r["manager"])
    return {
        "record_key": _key(r),
        "title": r["name"],
        "station_name": r["station"],
        "service": r["service"],
        "state": (r["place"] or "").rsplit(", ", 1)[-1] or None,
        "folder_path": r["folder"],
        "file_year": r["year"],
        "file_id": _text(r["file_id"]),
        "content_hash": sha,
        "byte_size": r["bytes"],
        "page_count": r["pages"],
        "object_key": f"fcc-national/v1/originals/sha256/{sha[:2]}/{sha}.pdf",
        "text_object_key": r["text_key"],
        "source_url": f"https://files.fcc.gov/download/{manager}.pdf"
        if manager
        else "",
    }
