"""Private FCC archive: retained versions, honest gaps, and checked evidence."""

from __future__ import annotations

import gzip
import hashlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from alethical.db import models as m
from alethical.db.session import get_session_factory
from alethical.pipeline import fcc_archive as archive
from alethical.pipeline.fcc_document_text import Extraction, Fact, PageText
from alethical.pipeline.fcc_public_files import (
    FCCFetchError,
    FileListing,
    FolderListing,
    Station,
)
from alethical.tests.test_raw_file_mirror import MemoryStore

STATION = Station("28010", "KSTP-TV", "kstp-tv")
ROOT = STATION.root_url
PATH = "political-files/2026/state/example"
PDF = b"%PDF-1.3\nfirst public FCC document"
FILE = FileListing(
    "record-1",
    "folder-1",
    PATH,
    "Example invoice",
    "https://publicfiles.fcc.gov/api/manager/download/folder-1/pdf-1.pdf",
    "10/08/2026 9:00 AM",
)


@pytest.fixture()
def db(seed_database):
    session = get_session_factory()()

    def clear():
        session.rollback()
        for model in (
            m.FCCExpenseLink,
            m.FCCPage,
            m.FCCExtraction,
            m.FCCDocument,
            m.FCCObservation,
            m.FCCScan,
            m.FCCSourceBody,
        ):
            session.execute(delete(model))
        session.commit()

    clear()
    try:
        yield session
    finally:
        clear()
        session.close()


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def digest(body):
    return hashlib.sha256(body).hexdigest()


def factory(
    files=(FILE,),
    *,
    bodies=None,
    children=(),
    folder_failure=None,
    download_failure=None,
    downloaded=None,
):
    """Deterministic source with separately visible listing/download failures."""
    bodies = bodies or {file.file_id: PDF for file in files}

    class Client:
        last_download_url = None

        def read_folder(self, url, path):
            if folder_failure and url == folder_failure:
                raise RuntimeError("source folder unavailable")
            if url == ROOT:
                return FolderListing(
                    url,
                    path,
                    b"FCC listing " + repr(files).encode(),
                    list(files),
                    list(children),
                )
            return FolderListing(url, path, b"empty child", [], [])

        def download(self, file):
            if downloaded is not None:
                downloaded.append(file.file_id)
            if file.file_id == download_failure:
                raise RuntimeError("source PDF unavailable")
            self.last_download_url = "https://files.fcc.gov/download/example.pdf"
            return bodies[file.file_id]

        def close(self):
            pass

    return Client


def collect(db, store, client_factory, **kwargs):
    return archive.collect(
        db,
        store,
        stations=(STATION,),
        workers=1,
        client_factory=client_factory,
        **kwargs,
    )


def test_immutable_body_round_trip_and_stable_gzip(db):
    store = MemoryStore()
    key = archive.archive_body(db, store, PDF)
    db.commit()
    row = db.get(m.FCCSourceBody, key)
    assert row.content_hash == digest(PDF)
    assert row.byte_size == len(PDF)
    assert row.object_key == f"fcc/political-files/{digest(PDF)}.gz"
    compressed = store.objects[row.object_key]
    assert compressed[3] == 0  # No filename is embedded in the gzip header.
    assert compressed[4:8] == bytes(4)  # No clock-dependent timestamp.
    assert compressed[9] == 255  # Stable across Mac and Linux.
    assert gzip.decompress(compressed) == PDF
    assert row.compressed_hash == digest(store.objects[row.object_key])
    assert archive.read_body(store, row) == PDF
    assert archive.archive_body(db, store, PDF) == key
    db.commit()
    assert count(db, m.FCCSourceBody) == 1
    assert store.uploads == [row.object_key]


def test_storage_must_succeed_before_body_reference_exists(db):
    class RefusingStore(MemoryStore):
        def put_and_verify(self, key, path, expected_sha256):
            assert count(db, m.FCCSourceBody) == 0
            raise RuntimeError("upload failed")

    with pytest.raises(RuntimeError, match="upload failed"):
        archive.archive_body(db, RefusingStore(), PDF)
    db.rollback()
    assert count(db, m.FCCSourceBody) == 0


def test_same_content_download_restores_missing_stored_object(db):
    store = MemoryStore()
    key = archive.archive_body(db, store, PDF)
    db.commit()
    row = db.get(m.FCCSourceBody, key)
    del store.objects[row.object_key]
    assert archive.archive_body(db, store, PDF) == key
    db.commit()
    assert archive.read_body(store, row) == PDF


def test_existing_corrupt_object_is_not_silently_replaced(db):
    store = MemoryStore()
    key = archive.archive_body(db, store, PDF)
    db.commit()
    row = db.get(m.FCCSourceBody, key)
    store.objects[row.object_key] = b"wrong body"
    with pytest.raises((RuntimeError, ValueError)):
        archive.archive_body(db, store, PDF)
    assert store.objects[row.object_key] == b"wrong body"


@pytest.mark.parametrize(
    "corruption", ["changed", "grew", "decompressed_hash", "decompressed_size"]
)
def test_restored_body_validates_both_fingerprints_and_bounded_size(db, corruption):
    store = MemoryStore()
    key = archive.archive_body(db, store, PDF)
    db.commit()
    row = db.get(m.FCCSourceBody, key)
    if corruption == "changed":
        original = store.objects[row.object_key]
        store.objects[row.object_key] = bytes([original[0] ^ 1]) + original[1:]
    elif corruption == "grew":
        store.objects[row.object_key] += b"extra"
    elif corruption == "decompressed_hash":
        row.content_hash = "a" * 64
    else:
        row.byte_size -= 1
    with pytest.raises((RuntimeError, ValueError)):
        archive.read_body(store, row)


def test_collect_replays_unchanged_listing_and_retains_changed_pdf_version(db):
    store = MemoryStore()
    downloaded = []
    source = factory(downloaded=downloaded)
    first = collect(db, store, source)
    second = collect(db, store, source)
    changed = collect(
        db,
        store,
        factory(bodies={FILE.file_id: PDF + b"changed"}),
        refresh_existing=True,
    )
    assert first["status"] == second["status"] == changed["status"] == "complete"
    assert first["files_stored"] == 1 and second["files_reused"] == 1
    assert downloaded == [FILE.file_id]
    documents = db.scalars(select(m.FCCDocument)).all()
    assert len(documents) == 2
    assert {row.content_hash for row in documents} == {
        digest(PDF),
        digest(PDF + b"changed"),
    }
    for document in documents:
        assert document.year == 2026
        assert archive.read_body(
            store, db.get(m.FCCSourceBody, document.content_hash)
        ).startswith(b"%PDF-")
    observations = db.scalars(
        select(m.FCCObservation).where(m.FCCObservation.kind == "file")
    ).all()
    assert len(observations) == 3
    assert any(row.details.get("effective_url") for row in observations)


def test_retained_file_count_includes_earlier_listings_and_counts_each_file_once(db):
    store = MemoryStore()
    earlier = replace(FILE, file_id="earlier-listing-only")
    collect(db, store, factory(files=(FILE, earlier)))
    scan = collect(
        db,
        store,
        factory(bodies={FILE.file_id: PDF + b"changed"}),
        refresh_existing=True,
    )

    coverage = archive.status(db)
    assert coverage["latest_scan"]["id"] == scan["scan_id"]
    assert coverage["latest_scan"]["counts"]["listed_files"] == 1
    assert coverage["retained_file_records"] == 2
    assert coverage["document_versions"] == 3


def test_missing_cached_object_cannot_report_successful_reuse(db):
    store = MemoryStore()
    collect(db, store, factory())
    document = db.scalar(select(m.FCCDocument))
    row = db.get(m.FCCSourceBody, document.content_hash)
    del store.objects[row.object_key]
    result = collect(db, store, factory())
    # Either repair from source or record a failure. Metadata alone proves neither.
    assert result.get("files_reused", 0) == 0
    if result["status"] == "complete":
        assert archive.read_body(store, row) == PDF
    else:
        assert result["status"] == "incomplete" and result["files_failed"] == 1


def test_week_old_body_is_downloaded_again_even_when_label_did_not_change(db):
    store = MemoryStore()
    collect(db, store, factory())
    document = db.scalar(select(m.FCCDocument))
    document.last_downloaded_at = archive.now() - timedelta(days=8)
    db.commit()
    downloaded = []
    result = collect(db, store, factory(downloaded=downloaded))
    assert result["files_stored"] == 1
    assert downloaded == [FILE.file_id]


def test_removed_source_file_and_failed_folder_preserve_prior_evidence(db):
    store = MemoryStore()
    collect(db, store, factory())
    empty = collect(db, store, factory(files=()))
    assert empty["status"] == "complete" and empty["listed_files"] == 0
    child = ROOT + "/2026/missing"
    failed = collect(
        db,
        store,
        factory(
            children=((child, "political-files/2026/missing"),), folder_failure=child
        ),
    )
    assert failed["status"] == "incomplete" and failed["folders_failed"] == 1
    assert count(db, m.FCCDocument) == 1
    observation = db.scalar(
        select(m.FCCObservation).where(m.FCCObservation.url == child)
    )
    assert observation.status == "failed" and observation.content_hash is None


def test_duplicate_rows_dedupe_record_id_but_identical_urls_keep_distinct_records(db):
    second = replace(FILE, file_id="record-2")
    result = collect(db, MemoryStore(), factory(files=(FILE, FILE, second)))
    assert result["listed_rows"] == 3 and result["listed_files"] == 2
    assert result["files_stored"] == 2
    assert count(db, m.FCCDocument) == 2
    assert count(db, m.FCCSourceBody) == 2  # 1 listing and 1 shared PDF.
    observations = db.scalars(
        select(m.FCCObservation).where(m.FCCObservation.kind == "file")
    ).all()
    assert len(observations) == 2 and len({row.url for row in observations}) == 2


def test_file_limit_is_limited_and_download_failure_is_incomplete(db):
    second = replace(FILE, file_id="record-2")
    third = replace(FILE, file_id="record-3")
    source = factory(files=(FILE, second, third))
    limited = collect(db, MemoryStore(), source, max_files=1)
    assert limited["status"] == "limited"
    assert limited["listed_files"] == 3 and limited["files_stored"] == 1
    failed = collect(
        db, MemoryStore(), factory(files=(second,), download_failure=second.file_id)
    )
    assert failed["status"] == "incomplete" and failed["files_failed"] == 1
    observation = db.scalar(
        select(m.FCCObservation).where(
            m.FCCObservation.scan_id == failed["scan_id"],
            m.FCCObservation.kind == "file",
        )
    )
    assert observation.status == "failed" and observation.content_hash is None


def test_missing_download_link_keeps_siblings_and_explicit_source_gap(db):
    unavailable = replace(
        FILE,
        file_id="record-unavailable",
        url=None,
        source_folder_url=ROOT,
        unavailable_reason="FCC lists this record without a public download link",
    )
    downloaded = []
    store = MemoryStore()
    result = collect(
        db, store, factory(files=(FILE, unavailable), downloaded=downloaded)
    )
    assert result["status"] == "incomplete"
    assert result["listed_files"] == 2
    assert result["files_stored"] == result["files_unavailable"] == 1
    assert result.get("folders_failed", 0) == result.get("files_failed", 0) == 0
    assert downloaded == [FILE.file_id]
    assert count(db, m.FCCDocument) == 1
    source_gap = archive.gaps(db)["source_failures"]
    assert len(source_gap) == 1
    assert source_gap[0]["status"] == "unavailable"
    assert source_gap[0]["url"] == ROOT + "#fcc-file=record-unavailable"
    assert source_gap[0]["details"]["url"] is None
    assert source_gap[0]["details"]["name"] == unavailable.name
    assert source_gap[0]["error"] == unavailable.unavailable_reason

    # A later real download link resolves the current gap, preserving the old one.
    restored = replace(unavailable, url=FILE.url, unavailable_reason=None)
    rerun = collect(db, store, factory(files=(FILE, restored)))
    assert rerun["status"] == "complete"
    assert archive.gaps(db)["source_failures"] == []
    assert count(db, m.FCCDocument) == 2
    retained = db.scalar(
        select(m.FCCObservation).where(
            m.FCCObservation.scan_id == result["scan_id"],
            m.FCCObservation.status == "unavailable",
        )
    )
    assert retained is not None and retained.content_hash is None


def reading(text="Example committee bought 100% of unit_A", *, version=None):
    kwargs = {} if version is None else {"version": version}
    return Extraction(
        [PageText(1, text, "native", "read")],
        "invoice",
        [Fact("invoice_id", "510114", 1, "Invoice: 510114")],
        "pending_review",
        **kwargs,
    )


def test_saved_extraction_is_replayable_versioned_and_keeps_quotes(db):
    store = MemoryStore()
    key = archive.archive_body(db, store, PDF)
    extraction = reading()
    archive.save_extraction(db, key, extraction)
    db.commit()
    archive.save_extraction(db, key, extraction)
    archive.save_extraction(db, key, reading(version="next-reader"))
    db.commit()
    assert count(db, m.FCCExtraction) == count(db, m.FCCPage) == 2
    row = db.get(m.FCCExtraction, (key, extraction.version))
    assert row.facts[0]["quote"] == "Invoice: 510114" and row.facts[0]["page"] == 1
    status = archive.status(db)
    assert status["extraction_version"] == extraction.version
    assert status["readings"] == {"pending_review": 1}
    assert status["older_readings_retained"] == 1


def test_search_quotes_source_page_and_escapes_pattern_characters(db):
    store = MemoryStore()
    collect(db, store, factory())
    archive.save_extraction(db, digest(PDF), reading(r"100% of unit_A at path\invoice"))
    db.commit()
    result = archive.search(db, "100%", station="KSTP-TV", year=2026)
    assert len(result) == 1
    assert result[0]["url"] == FILE.url and result[0]["page"] == 1
    assert result[0]["reading_status"] == "pending_review"
    assert result[0]["draft_facts"][0]["quote"] == "Invoice: 510114"
    assert archive.search(db, "unit_A")
    assert archive.search(db, "unitXA") == []
    assert archive.search(db, r"path\invoice")
    assert archive.search(db, "pathinvoice") == []
    assert archive.search(db, "100%", station="KARE") == []
    assert archive.search(db, "100%", year=2025) == []


def test_mirror_only_records_backed_up_after_read_back_and_replay_skips(db):
    store, mirror = MemoryStore(), MemoryStore()
    key = archive.archive_body(db, store, PDF)
    db.commit()
    assert archive.mirror_bodies(db, store, mirror) == {"copied": 1}
    row = db.get(m.FCCSourceBody, key)
    assert row.mirrored_at is not None
    assert archive.read_body(mirror, row) == PDF
    assert archive.mirror_bodies(db, store, mirror) == {}


@pytest.mark.parametrize(
    "failure", ["primary_missing", "primary_corrupt", "mirror_corrupt"]
)
def test_mirror_failure_keeps_backup_claim_unset(db, failure):
    store, mirror = MemoryStore(), MemoryStore()
    key = archive.archive_body(db, store, PDF)
    db.commit()
    row = db.get(m.FCCSourceBody, key)
    if failure == "primary_missing":
        del store.objects[row.object_key]
    elif failure == "primary_corrupt":
        store.objects[row.object_key] = b"corrupt"
    else:
        mirror.objects[row.object_key] = b"corrupt"
    assert archive.mirror_bodies(db, store, mirror) == {"failed": 1}
    assert db.get(m.FCCSourceBody, key).mirrored_at is None


def test_concurrent_documents_share_verified_body_without_losing_records(db):
    second = replace(FILE, file_id="record-2")
    store = MemoryStore()
    result = archive.collect(
        db,
        store,
        stations=(STATION,),
        workers=2,
        client_factory=factory(files=(FILE, second)),
    )
    assert result["status"] == "complete" and result["files_stored"] == 2
    assert count(db, m.FCCDocument) == 2
    assert count(db, m.FCCSourceBody) == 2
    assert archive.read_body(store, db.get(m.FCCSourceBody, digest(PDF))) == PDF


def test_unreadable_extraction_keeps_error_and_does_not_invent_page_text(db):
    store = MemoryStore()
    key = archive.archive_body(db, store, PDF)
    result = Extraction(
        [], "unknown", [], "unreadable", errors=["reader_process_failed"]
    )
    archive.save_extraction(db, key, result)
    db.commit()
    row = db.get(m.FCCExtraction, (key, result.version))
    assert row.status == "unreadable" and row.errors == ["reader_process_failed"]
    assert row.facts == [] and count(db, m.FCCPage) == 0


def test_historical_non_candidate_folder_is_traversed_without_name_filter(db):
    child_path = "political-files/2010/non-candidate-issue-ads/unknown-name"
    child_url = ROOT + "/2010/non-candidate-issue-ads/unknown-name/folder-2"
    historical = replace(FILE, folder_path=child_path, name="Unfamiliar advertiser")
    base = factory(files=(historical,))

    class HistoricalClient(base):
        def read_folder(self, url, path):
            if url == ROOT:
                return FolderListing(
                    url, path, b"historical root", [], [(child_url, child_path)]
                )
            assert url == child_url and path == child_path
            return FolderListing(
                url, path, b"historical file listing", [historical], []
            )

    result = collect(db, MemoryStore(), HistoricalClient)
    assert result["status"] == "complete" and result["folders_stored"] == 2
    document = db.scalar(select(m.FCCDocument))
    assert document.year == 2010 and document.folder_path == child_path


def test_bounded_scans_eventually_download_every_distinct_record(db):
    files = tuple(replace(FILE, file_id=f"record-{number}") for number in range(3))
    store, downloaded = MemoryStore(), []
    for _ in files:
        result = collect(db, store, factory(files, downloaded=downloaded), max_files=1)
        assert result["status"] == "limited" and result["files_stored"] == 1
    assert len(downloaded) == len(set(downloaded)) == 3
    assert {row.file_id for row in db.scalars(select(m.FCCDocument))} == {
        file.file_id for file in files
    }


def test_cross_category_folder_link_preserves_actual_path_and_stops_cycles(db):
    state_url, local_url = ROOT + "/2026/state/state-id", ROOT + "/2026/local/local-id"
    visited = []
    local_file = replace(FILE, folder_path="political-files/2026/local/example")
    Base = factory(files=(local_file,))

    class Client(Base):
        def read_folder(self, url, path):
            visited.append(url)
            if url == ROOT:
                children = [(state_url, "political-files/2026/state")]
            elif url == state_url:
                children = [(local_url, local_file.folder_path)]
            else:
                assert url == local_url and path == local_file.folder_path
                return FolderListing(
                    url,
                    path,
                    b"local source",
                    [local_file],
                    [(ROOT, "political-files")],
                )
            return FolderListing(url, path, url.encode(), [], children)

    result = collect(db, MemoryStore(), Client)
    assert result["status"] == "complete"
    assert visited == [ROOT, state_url, local_url]
    assert result["folders_stored"] == 3 and result["files_stored"] == 1
    assert db.scalar(select(m.FCCDocument)).folder_path == local_file.folder_path


def test_failed_first_record_does_not_starve_unseen_records(db):
    second = replace(FILE, file_id="record-2")
    store, downloaded = MemoryStore(), []
    source = factory(
        (FILE, second), download_failure=FILE.file_id, downloaded=downloaded
    )
    first = collect(db, store, source, max_files=1)
    second_run = collect(db, store, source, max_files=1)
    assert first["files_failed"] == 1
    assert second_run["files_stored"] == 1
    assert downloaded == [FILE.file_id, second.file_id]
    assert db.scalar(select(m.FCCDocument)).file_id == second.file_id


def test_changed_known_record_is_prioritized_over_fresh_cached_record(db):
    second = replace(FILE, file_id="record-2")
    store = MemoryStore()
    collect(db, store, factory((FILE, second)))
    changed = replace(second, uploaded_at="10/09/2026 9:00 AM")
    downloaded = []
    result = collect(
        db, store, factory((FILE, changed), downloaded=downloaded), max_files=1
    )
    assert result["files_stored"] == 1 and result.get("files_reused", 0) == 0
    assert downloaded == [changed.file_id]


def test_bounded_failed_downloads_rotate_by_oldest_attempt(db):
    second = replace(FILE, file_id="record-2")
    downloaded = []

    class RefusingClient(factory((FILE, second))):
        def download(self, file):
            downloaded.append(file.file_id)
            raise FCCFetchError(file.url, "HTTP 503", 503)

    store = MemoryStore()
    for _ in range(3):
        result = collect(db, store, RefusingClient, max_files=1)
        assert result["files_failed"] == 1
    assert downloaded == [FILE.file_id, second.file_id, FILE.file_id]


@pytest.mark.parametrize("old_status", ["needs_ocr", "partial"])
def test_retry_replaces_failed_reading_and_preserves_full_attempt(db, old_status):
    key = archive.archive_body(db, MemoryStore(), PDF)
    old = Extraction(
        [PageText(1, "Old invoice: 100", "native", "read", "old_page_error")],
        "order",
        [Fact("order_id", "100", 1, "Old invoice: 100")],
        old_status,
        errors=["old_reader_error"],
    )
    assert archive.save_extraction(db, key, old)
    db.commit()
    assert not archive.save_extraction(db, key, reading())
    assert archive.save_extraction(db, key, reading(), retry_failed=True)
    db.commit()
    row = db.get(m.FCCExtraction, (key, old.version))
    assert row.status == "pending_review" and row.document_kind == "invoice"
    assert row.errors == [] and row.facts[0]["value"] == "510114"
    assert len(row.attempts) == 1
    previous = row.attempts[0]
    assert previous["saved_at"]
    assert previous["status"] == old_status and previous["document_kind"] == "order"
    assert previous["errors"] == ["old_reader_error"]
    assert previous["facts"] == [
        {"field": "order_id", "value": "100", "page": 1, "quote": "Old invoice: 100"}
    ]
    assert previous["pages"] == [
        dict(
            page=1,
            text="Old invoice: 100",
            method="native",
            status="read",
            error="old_page_error",
        )
    ]
    assert count(db, m.FCCPage) == 1
    assert db.scalar(select(m.FCCPage)).text == reading().pages[0].text


def test_successful_reading_cannot_be_overwritten_by_retry(db):
    key = archive.archive_body(db, MemoryStore(), PDF)
    original = reading()
    archive.save_extraction(db, key, original)
    db.commit()
    assert not archive.save_extraction(
        db, key, reading("replacement"), retry_failed=True
    )
    db.commit()
    row = db.get(m.FCCExtraction, (key, original.version))
    assert row.status == "pending_review" and row.attempts == []
    assert db.scalar(select(m.FCCPage)).text == original.pages[0].text


def test_repeated_failed_reading_retries_keep_every_prior_attempt(db):
    key = archive.archive_body(db, MemoryStore(), PDF)
    for number, state in enumerate(("needs_ocr", "partial", "pending_review")):
        extraction = replace(reading(f"Attempt {number}"), status=state)
        assert archive.save_extraction(db, key, extraction, retry_failed=True)
        db.commit()
    row = db.get(m.FCCExtraction, (key, extraction.version))
    assert [attempt["status"] for attempt in row.attempts] == ["needs_ocr", "partial"]
    assert [attempt["pages"][0]["text"] for attempt in row.attempts] == [
        "Attempt 0",
        "Attempt 1",
    ]
    assert db.scalar(select(m.FCCPage)).text == "Attempt 2"


def test_expense_link_prevents_failed_reading_replacement(db):
    key = archive.archive_body(db, MemoryStore(), PDF)
    failed = replace(reading("Original partial text"), status="partial")
    archive.save_extraction(db, key, failed)
    db.flush()
    db.add(
        m.FCCExpenseLink(
            content_hash=key,
            extraction_version=failed.version,
            source_dataset="cfb",
            source_snapshot_id=uuid4(),
            source_content_hash="b" * 64,
            source_row_number=1,
            source_row={"vendor": "KSTP-TV"},
            status="suggested",
            evidence="The saved source row names KSTP-TV",
        )
    )
    db.commit()
    assert not archive.save_extraction(db, key, reading(), retry_failed=True)
    db.commit()
    row = db.get(m.FCCExtraction, (key, failed.version))
    assert row.status == "partial" and row.attempts == []
    assert db.scalar(select(m.FCCPage)).text == "Original partial text"


def test_concurrent_same_version_save_does_not_abort_or_duplicate_pages(db):
    key = archive.archive_body(db, MemoryStore(), PDF)
    db.commit()
    barrier = Barrier(2)
    engine = db.get_bind()

    def save():
        with Session(engine) as session:
            barrier.wait(timeout=10)
            saved = archive.save_extraction(session, key, reading())
            session.commit()
            # Losing the race must leave this transaction usable.
            assert (
                session.scalar(select(func.count()).select_from(m.FCCExtraction)) == 1
            )
            return saved

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(save) for _ in range(2)]
        assert sorted(future.result(timeout=20) for future in futures) == [False, True]
    assert count(db, m.FCCExtraction) == count(db, m.FCCPage) == 1


def test_search_exact_field_value_and_kind_filters_keep_literal_text(db):
    store = MemoryStore()
    collect(db, store, factory())
    archive.save_extraction(db, digest(PDF), reading())
    db.commit()
    filters = dict(kind="invoice", field="invoice_id", value="510114")
    assert len(archive.search(db, "", **filters)) == 1
    assert len(archive.search(db, "100%", **filters)) == 1
    assert archive.search(db, "unitXA", **filters) == []
    assert archive.search(db, "", **{**filters, "kind": "order"}) == []
    assert archive.search(db, "", **{**filters, "value": "510"}) == []
    assert archive.search(db, "", **{**filters, "field": "order_id"}) == []
    with pytest.raises(ValueError):
        archive.search(db, "invoice", field="invoice_id")
    with pytest.raises(ValueError):
        archive.search(db, "")


def test_source_failure_retains_http_reason_without_request_url(db):
    class RefusingClient(factory()):
        def download(self, file):
            raise FCCFetchError(file.url + "?private=never-log", "HTTP 403", 403)

    result = collect(db, MemoryStore(), RefusingClient)
    observation = db.scalar(
        select(m.FCCObservation).where(m.FCCObservation.kind == "file")
    )
    assert result["files_failed"] == 1
    assert observation.error == "FCCFetchError: HTTP 403"


def test_storage_failure_never_retains_credentials_in_observation_or_progress(db):
    class RefusingStore(MemoryStore):
        def put_and_verify(self, key, path, expected_sha256):
            if key == f"fcc/political-files/{digest(PDF)}.gz":
                raise RuntimeError(
                    "private-password and private-token are test-only failure markers"
                )
            return super().put_and_verify(key, path, expected_sha256)

    progress = []
    result = collect(db, RefusingStore(), factory(), log=progress.append)
    observation = db.scalar(
        select(m.FCCObservation).where(m.FCCObservation.kind == "file")
    )
    assert result["files_failed"] == 1 and observation.error == "RuntimeError"
    assert "private-password" not in repr([result, progress, observation.error])
    assert "private-token" not in repr([result, progress, observation.error])


def test_incremental_unchanged_inventory_does_not_read_cached_bodies(db, monkeypatch):
    files = tuple(replace(FILE, file_id=f"record-{n}") for n in range(3))
    store = MemoryStore()
    collect(db, store, factory(files))
    before = {
        row.file_id: row.last_downloaded_at for row in db.scalars(select(m.FCCDocument))
    }

    def unexpected_read(*args):
        raise AssertionError("Unchanged listing must not claim a new body check")

    monkeypatch.setattr(archive, "read_body", unexpected_read)
    downloaded = []
    result = collect(
        db, store, factory(files, downloaded=downloaded), incremental=True, max_files=1
    )
    assert result["status"] == "complete"
    assert result["files_unchanged"] == result["listed_files"] == 3
    assert result["files_due"] == 0 and downloaded == []
    unchanged = db.scalars(
        select(m.FCCObservation).where(m.FCCObservation.status == "unchanged")
    ).all()
    assert len(unchanged) == 3
    assert all(row.details["body_checked_this_scan"] is False for row in unchanged)
    db.expire_all()
    for row in db.scalars(select(m.FCCDocument)):
        assert row.last_downloaded_at == before[row.file_id]
        assert row.last_seen_at > row.last_downloaded_at


def test_incremental_bound_preserves_metadata_for_every_file_and_unlinked_gap(db):
    files = tuple(replace(FILE, file_id=f"record-{n}") for n in range(3))
    gap = replace(
        FILE,
        file_id="gap",
        url=None,
        source_folder_url=ROOT,
        unavailable_reason="No public download link",
    )
    result = collect(
        db, MemoryStore(), factory((*files, gap)), incremental=True, max_files=1
    )
    observations = db.scalars(
        select(m.FCCObservation).where(m.FCCObservation.kind == "file")
    ).all()
    assert result["status"] == "incomplete"
    assert result["listed_files"] == 4
    assert result["files_due"] == 3 and result["files_deferred"] == 2
    assert result["files_stored"] == result["files_unavailable"] == 1
    assert {row.details["file_id"] for row in observations} == {
        file.file_id for file in (*files, gap)
    }
    assert all(
        row.content_hash is None for row in observations if row.status == "deferred"
    )
    assert count(db, m.FCCDocument) == 1


def test_incremental_reserves_oldest_work_despite_continued_new_arrivals(db):
    old = tuple(replace(FILE, file_id=f"old-{n}") for n in range(3))
    store = MemoryStore()
    collect(db, store, factory(old))
    for row in db.scalars(select(m.FCCDocument)):
        row.last_downloaded_at -= timedelta(days=8)
    db.commit()
    files = list(old)
    refreshed = []
    for run in range(3):
        files.extend(replace(FILE, file_id=f"new-{run}-{n}") for n in range(3))
        downloaded = []
        result = collect(
            db,
            store,
            factory(tuple(files), downloaded=downloaded),
            incremental=True,
            max_files=2,
        )
        assert len(downloaded) == 2 and result["files_deferred"] > 0
        assert any(file_id.startswith("new-") for file_id in downloaded)
        refreshed.extend(
            file_id for file_id in downloaded if file_id.startswith("old-")
        )
    assert set(refreshed) == {file.file_id for file in old}


def test_incremental_oldest_work_uses_database_clock_when_runner_clock_lags(
    db, monkeypatch
):
    store = MemoryStore()
    collect(db, store, factory())
    db.scalar(select(m.FCCDocument)).last_downloaded_at -= timedelta(days=9)
    db.commit()
    lagging_clock = archive.now() - timedelta(days=1)
    monkeypatch.setattr(archive, "now", lambda: lagging_clock)
    arrivals = tuple(replace(FILE, file_id=f"new-{n}") for n in range(3))
    downloaded = []
    collect(
        db,
        store,
        factory((FILE, *arrivals), downloaded=downloaded),
        incremental=True,
        max_files=2,
    )
    assert FILE.file_id in downloaded
    assert len(downloaded) == 2


def test_incremental_due_same_label_replacement_retains_versions(db):
    store = MemoryStore()
    collect(db, store, factory())
    previous = db.scalar(select(m.FCCDocument))
    previous.last_downloaded_at -= timedelta(days=8)
    db.commit()
    result = collect(
        db,
        store,
        factory(bodies={FILE.file_id: PDF + b" replacement"}),
        incremental=True,
        max_files=1,
    )
    assert result["files_stored"] == 1
    assert result["oldest_due_age_seconds"] >= 86400
    assert count(db, m.FCCDocument) == 2


@pytest.mark.parametrize(
    "field,value",
    [
        ("size_bytes", 900),
        ("size_label", "900 KB"),
        ("folder_path", "political-files/2025/state/moved"),
    ],
)
def test_incremental_metadata_changes_remain_due_after_deferral(db, field, value):
    other = replace(FILE, file_id="older-attempt")
    store = MemoryStore()
    collect(db, store, factory((other,)))
    collect(db, store, factory())
    changed = replace(FILE, **{field: value})
    other_changed = replace(other, name="Updated other invoice")
    first = collect(
        db, store, factory((other_changed, changed)), incremental=True, max_files=1
    )
    assert first["files_deferred"] == 1
    downloaded = []
    second = collect(
        db,
        store,
        factory((other_changed, changed), downloaded=downloaded),
        incremental=True,
        max_files=1,
    )
    assert second["status"] == "complete"
    assert downloaded == [FILE.file_id]


@pytest.mark.parametrize(
    "http_status,expected",
    [
        (401, "unavailable"),
        (403, "unavailable"),
        (404, "unavailable"),
        (410, "unavailable"),
        (429, "failed"),
        (503, "failed"),
        (None, "failed"),
    ],
)
def test_incremental_source_gap_classification_is_narrow(db, http_status, expected):
    class RefusingClient(factory()):
        def download(self, file):
            raise FCCFetchError(file.url, "source failure", http_status)

    result = collect(db, MemoryStore(), RefusingClient, incremental=True)
    assert result["status"] == "incomplete"
    assert result["files_" + expected] == 1


def test_incremental_storage_error_is_not_a_source_gap(db):
    class RefusingStore(MemoryStore):
        def put_and_verify(self, key, path, expected_sha256):
            if key == f"fcc/political-files/{digest(PDF)}.gz":
                raise RuntimeError("storage failed")
            return super().put_and_verify(key, path, expected_sha256)

    result = collect(db, RefusingStore(), factory(), incremental=True)
    assert result["files_failed"] == 1
    assert result.get("files_unavailable", 0) == 0


def test_incremental_missing_link_recovery_downloads_and_failed_folder_preserves(db):
    store = MemoryStore()
    missing = replace(FILE, url=None, source_folder_url=ROOT)
    first = collect(db, store, factory((missing,)), incremental=True, max_files=1)
    assert first["files_unavailable"] == 1
    second = collect(db, store, factory(), incremental=True, max_files=1)
    assert second["files_stored"] == 1
    failed = collect(db, store, factory(folder_failure=ROOT), incremental=True)
    assert failed["status"] == "incomplete" and failed["folders_failed"] == 1
    assert count(db, m.FCCDocument) == 1


def test_extraction_prefers_oldest_archived_body_over_hash_order(db, monkeypatch):
    from alethical.pipeline import fcc_document_text

    files = (FILE, replace(FILE, file_id="record-2"))
    store = MemoryStore()
    collect(
        db,
        store,
        factory(files, bodies={FILE.file_id: PDF, "record-2": PDF + b"second"}),
    )
    document_hashes = sorted(db.scalars(select(m.FCCDocument.content_hash)).all())
    oldest_hash = document_hashes[-1]
    db.get(m.FCCSourceBody, oldest_hash).created_at -= timedelta(days=1)
    db.commit()
    read_hashes = []

    def read_document(body, name):
        read_hashes.append(digest(body))
        return Extraction(
            pages=[PageText(1, "Example text", "test", "extracted")],
            document_kind="unknown",
            facts=[],
            status="pending_review",
        )

    monkeypatch.setattr(fcc_document_text, "extract_document", read_document)
    result = archive.extract_pending(db, store, limit=1, workers=1)
    assert result == {"pending_review": 1}
    assert read_hashes == [oldest_hash]


def test_incremental_transient_failure_retry_rotates_with_bounded_work(db):
    files = tuple(replace(FILE, file_id=f"record-{n}") for n in range(3))
    downloaded = []

    class RefusingClient(factory(files)):
        def download(self, file):
            downloaded.append(file.file_id)
            raise FCCFetchError(file.url, "HTTP 503", 503)

    store = MemoryStore()
    for _ in range(4):
        result = collect(db, store, RefusingClient, incremental=True, max_files=1)
        assert result["files_failed"] == 1 and result["files_deferred"] == 2
    assert set(downloaded[:3]) == {file.file_id for file in files}
    assert downloaded[3] == downloaded[0]


@pytest.mark.parametrize(
    "failure_status,errors",
    [
        ("unreadable", ["reader_process_unavailable"]),
        ("unreadable", ["reader_process_failed"]),
        ("unreadable", ["reader_output_invalid"]),
        ("needs_ocr", ["local_ocr_unavailable"]),
    ],
)
def test_operational_retry_recovers_and_retains_history(
    db, monkeypatch, failure_status, errors
):
    from alethical.pipeline import fcc_document_text

    store = MemoryStore()
    collect(db, store, factory())
    failed = replace(
        reading("Prior reader result"), status=failure_status, errors=errors
    )
    archive.save_extraction(db, digest(PDF), failed)
    db.commit()
    assert archive.status(db)["reading_operational_failures"] == 1
    monkeypatch.setattr(fcc_document_text, "extract_document", lambda *args: reading())
    assert archive.extract_pending(db, store) == {}
    assert archive.extract_pending(db, store, retry_operational=True) == {
        "pending_review": 1
    }
    row = db.get(m.FCCExtraction, (digest(PDF), failed.version))
    assert row.status == "pending_review" and len(row.attempts) == 1
    assert row.attempts[0]["errors"] == errors
    assert row.attempts[0]["pages"][0]["text"] == "Prior reader result"
    assert archive.status(db)["reading_operational_failures"] == 0


def test_operational_retry_stops_after_3_retries_but_failure_stays_visible(
    db, monkeypatch
):
    from alethical.pipeline import fcc_document_text

    store = MemoryStore()
    collect(db, store, factory())
    failed = replace(reading(), status="unreadable", errors=["reader_process_failed"])
    archive.save_extraction(db, digest(PDF), failed)
    db.commit()
    monkeypatch.setattr(fcc_document_text, "extract_document", lambda *args: failed)
    for _ in range(3):
        assert archive.extract_pending(db, store, retry_operational=True) == {
            "unreadable": 1
        }
    assert archive.extract_pending(db, store, retry_operational=True) == {}
    row = db.get(m.FCCExtraction, (digest(PDF), failed.version))
    assert len(row.attempts) == 3
    assert archive.status(db)["reading_operational_failures"] == 1
    assert not archive.save_extraction(
        db, digest(PDF), reading(), retry_operational=True
    )
    db.commit()
    monkeypatch.setattr(fcc_document_text, "extract_document", lambda *args: reading())
    assert archive.extract_pending(db, store, retry_failed=True) == {
        "pending_review": 1
    }
    assert len(db.get(m.FCCExtraction, (digest(PDF), failed.version)).attempts) == 4


def test_operational_retry_keeps_linked_and_source_limited_readings(db, monkeypatch):
    from alethical.pipeline import fcc_document_text

    store = MemoryStore()
    files = (FILE, replace(FILE, file_id="record-2"))
    second_pdf = PDF + b"second"
    collect(
        db, store, factory(files, bodies={FILE.file_id: PDF, "record-2": second_pdf})
    )
    failed = replace(reading(), status="unreadable", errors=["reader_process_failed"])
    source_gap = replace(reading(), status="partial", errors=["document_time_limit"])
    archive.save_extraction(db, digest(PDF), failed)
    archive.save_extraction(db, digest(second_pdf), source_gap)
    db.flush()
    db.add(
        m.FCCExpenseLink(
            content_hash=digest(PDF),
            extraction_version=failed.version,
            source_dataset="cfb",
            source_snapshot_id=uuid4(),
            source_content_hash="b" * 64,
            source_row_number=1,
            source_row={"vendor": "KSTP-TV"},
            status="suggested",
            evidence="The saved source row names KSTP-TV",
        )
    )
    db.commit()

    def unexpected_read(*args):
        raise AssertionError("Protected or source-limited reading must stay unchanged")

    monkeypatch.setattr(fcc_document_text, "extract_document", unexpected_read)
    assert archive.extract_pending(db, store, retry_operational=True) == {}
    assert not archive.save_extraction(
        db, digest(PDF), reading(), retry_operational=True
    )
    assert archive.status(db)["reading_operational_failures"] == 1


def test_operational_retry_prioritizes_fresh_unread_before_old_retry(db, monkeypatch):
    from alethical.pipeline import fcc_document_text

    store = MemoryStore()
    files = (FILE, replace(FILE, file_id="record-2"))
    second_pdf = PDF + b"second"
    collect(
        db, store, factory(files, bodies={FILE.file_id: PDF, "record-2": second_pdf})
    )
    failed = replace(reading(), status="unreadable", errors=["reader_process_failed"])
    archive.save_extraction(db, digest(PDF), failed)
    db.get(m.FCCSourceBody, digest(PDF)).created_at -= timedelta(days=1)
    db.commit()
    read_hashes = []

    def reader(body, name):
        read_hashes.append(digest(body))
        return reading()

    monkeypatch.setattr(fcc_document_text, "extract_document", reader)
    assert archive.extract_pending(db, store, limit=1, retry_operational=True) == {
        "pending_review": 1
    }
    assert read_hashes == [digest(second_pdf)]
    assert archive.status(db)["reading_operational_failures"] == 1


def test_operational_failure_total_is_not_truncated_and_excludes_old_readers(db):
    store = MemoryStore()
    failed = replace(reading(), status="unreadable", errors=["reader_output_invalid"])
    for number in range(101):
        key = archive.archive_body(db, store, PDF + str(number).encode())
        archive.save_extraction(db, key, failed)
    archive.save_extraction(db, key, replace(failed, version="old-reader"))
    db.commit()
    assert len(archive.gaps(db)["reading_gaps"]) == 100
    assert archive.status(db)["reading_operational_failures"] == 101


def test_operational_retry_recovers_mixed_partial_pdf_with_missing_ocr(db, monkeypatch):
    from alethical.pipeline import fcc_document_text

    store = MemoryStore()
    collect(db, store, factory())
    partial = replace(
        reading(),
        status="partial",
        errors=[],
        pages=[
            PageText(1, "Readable native text", "native", "extracted"),
            PageText(2, "", "ocr", "needs_ocr", "local_ocr_unavailable"),
        ],
    )
    archive.save_extraction(db, digest(PDF), partial)
    db.commit()
    assert archive.status(db)["reading_operational_failures"] == 1
    monkeypatch.setattr(fcc_document_text, "extract_document", lambda *args: reading())
    assert archive.extract_pending(db, store, retry_operational=True) == {
        "pending_review": 1
    }
    row = db.get(m.FCCExtraction, (digest(PDF), partial.version))
    assert row.attempts[0]["pages"][1]["status"] == "needs_ocr"
    assert archive.status(db)["reading_operational_failures"] == 0


@pytest.mark.parametrize(
    "page_error,operational",
    [
        ("local_ocr_unavailable", True),
        ("image_coverage_unreadable;local_ocr_unavailable;other_error", True),
        ("local_ocr_unavailable;other_error", True),
        ("image_coverage_unreadable;local_ocr_unavailable", True),
        ("not_local_ocr_unavailable", False),
        ("local_ocr_unavailable_elsewhere", False),
        ("local_ocr_time_limit", True),
        ("image_coverage_unreadable;local_ocr_time_limit", True),
        ("local_ocr_time_limit_elsewhere", False),
        ("local_ocr_no_text", False),
        ("document_time_limit", False),
    ],
)
def test_operational_retry_recovers_native_partial_page_with_a_retryable_ocr_error(
    db, monkeypatch, page_error, operational
):
    from alethical.pipeline import fcc_document_text

    store = MemoryStore()
    collect(db, store, factory())
    partial = replace(
        reading(),
        status="partial",
        errors=[],
        pages=[
            PageText(
                1, "Readable native text beside image", "native", "partial", page_error
            )
        ],
    )
    archive.save_extraction(db, digest(PDF), partial)
    db.commit()
    assert archive.status(db)["reading_operational_failures"] == int(operational)
    monkeypatch.setattr(fcc_document_text, "extract_document", lambda *args: reading())
    result = archive.extract_pending(db, store, retry_operational=True)
    assert result == ({"pending_review": 1} if operational else {})
    row = db.get(m.FCCExtraction, (digest(PDF), partial.version))
    if operational:
        assert row.attempts[0]["pages"][0]["error"] == page_error
        assert (
            row.attempts[0]["pages"][0]["text"] == "Readable native text beside image"
        )
    else:
        assert row.status == "partial" and row.attempts == []
    assert archive.status(db)["reading_operational_failures"] == 0


def test_incremental_listing_is_due_when_its_newest_baseline_names_another_body(db):
    """A recent, unchanged listing is still due when its newest baseline's body
    differs from the retained document's."""
    store = MemoryStore()
    collect(db, store, factory())
    other = archive.archive_body(db, store, PDF + b" seen elsewhere")
    scan = m.FCCScan(status="complete", stations=[])
    db.add(scan)
    db.flush()
    archive.observe(
        db,
        scan.id,
        FILE.url + "#fcc-file=" + FILE.file_id,
        STATION.facility_id,
        "file",
        "unchanged",
        content_hash=other,
        details=asdict(FILE),
    )
    db.commit()
    downloaded = []
    result = collect(db, store, factory(downloaded=downloaded), incremental=True)
    assert downloaded == [FILE.file_id]
    assert result["files_stored"] == 1


def _seed_file_history(db):
    """Observations that tell apart every rule the collector's per-file reads keep.

    Scan "early" starts first but observes its files last, so a file's first
    listing is the earliest scan start, not its earliest observation.
    """
    start = archive.now().replace(microsecond=0) - timedelta(days=30)
    scans = {}
    for name, offset in (("s1", 0), ("s2", 60), ("s3", 120), ("early", -60)):
        scan = m.FCCScan(
            status="complete",
            stations=[],
            started_at=start + timedelta(minutes=offset),
        )
        db.add(scan)
        scans[name] = scan
    for tag in ("h1", "h2", "h3"):
        db.add(
            m.FCCSourceBody(
                content_hash=digest(tag.encode()),
                object_key=tag,
                byte_size=1,
                compressed_hash=digest(tag.encode()),
                compressed_byte_size=1,
            )
        )
    db.flush()
    rows = (
        # A: an unchanged listing and a deferral never count as attempts.
        (
            "28010",
            "a",
            "s1",
            "stored",
            10,
            "h1",
            {"size_bytes": 100, "size_label": "1 KB"},
        ),
        (
            "28010",
            "a",
            "s2",
            "unchanged",
            70,
            "h1",
            {"size_bytes": 100, "size_label": "1 KB"},
        ),
        ("28010", "a", "s3", "deferred", 130, None, {}),
        # B: a reused body is an attempt and a baseline.
        (
            "28010",
            "b",
            "s1",
            "stored",
            10,
            "h1",
            {"size_bytes": 5, "size_label": "5 B"},
        ),
        (
            "28010",
            "b",
            "s2",
            "reused",
            71,
            "h2",
            {"size_bytes": None, "size_label": "2 KB"},
        ),
        # C: 2 baselines observed at the same moment; the later scan id wins.
        ("28010", "c", "s2", "stored", 90, "h1", {"size_label": "c1"}),
        ("28010", "c", "s3", "unchanged", 90, "h3", {"size_label": "c3"}),
        # D: first listed by the scan that started earliest.
        ("23079", "d", "s1", "stored", 5, "h1", {}),
        ("23079", "d", "early", "unchanged", 300, "h1", {"size_bytes": 7}),
        # E: only deferred, so no attempt and no baseline, but listed.
        ("23079", "e", "s1", "deferred", 20, None, {}),
        ("23079", "e", "s2", "deferred", 80, None, {}),
        # F: failures and source gaps are attempts but never baselines.
        ("68883", "f", "s1", "stored", 10, "h2", {"size_bytes": 9}),
        ("68883", "f", "s2", "failed", 80, None, {}),
        ("68883", "f", "s3", "unavailable", 140, None, {}),
        # G: the same file id at another station is another file.
        ("68883", "a", "s3", "unchanged", 125, "h3", {"size_label": "other"}),
    )
    for facility, file_id, scan, status, minute, body, extra in rows:
        db.add(
            m.FCCObservation(
                scan_id=scans[scan].id,
                url=f"https://example.test/{facility}/{file_id}#fcc-file={file_id}",
                facility_id=facility,
                kind="file",
                status=status,
                observed_at=start + timedelta(minutes=minute),
                content_hash=digest(body.encode()) if body else None,
                details={"file_id": file_id, **extra},
            )
        )
    # A folder that happens to carry a file id is never a file observation.
    db.add(
        m.FCCObservation(
            scan_id=scans["s3"].id,
            url="https://example.test/folder",
            facility_id="28010",
            kind="folder",
            status="stored",
            observed_at=start + timedelta(minutes=500),
            details={"file_id": "a"},
        )
    )
    db.commit()
    return start, scans


def test_per_file_history_reads_match_grouping_every_observation(db):
    """The listed-file lookups return what grouping every observation returned."""
    start, scans = _seed_file_history(db)
    observation = m.FCCObservation
    file_id = observation.details["file_id"].astext
    identities = [
        ("28010", "a"),
        ("28010", "b"),
        ("28010", "c"),
        ("23079", "d"),
        ("23079", "e"),
        ("68883", "f"),
        ("68883", "a"),
        ("28010", "never-observed"),
    ]

    def found(read):
        return {
            (row[0], row[1]): tuple(row[2:])
            for row in archive.for_listed_files(db, identities, read)
        }

    attempts = {
        (facility, key): (saved_at,)
        for facility, key, saved_at in db.execute(
            select(observation.facility_id, file_id, func.max(observation.observed_at))
            .where(
                observation.kind == "file",
                observation.status.not_in(("unchanged", "deferred")),
            )
            .group_by(observation.facility_id, file_id)
        )
    }
    baselines = {
        (row.facility_id, row.details.get("file_id")): (
            row.content_hash,
            row.details.get("size_bytes"),
            row.details.get("size_label"),
        )
        for row in db.scalars(
            select(observation)
            .where(
                observation.kind == "file",
                observation.status.in_(("stored", "reused", "unchanged")),
            )
            .distinct(observation.facility_id, file_id)
            .order_by(
                observation.facility_id,
                file_id,
                observation.observed_at.desc(),
                observation.scan_id.desc(),
            )
        )
    }
    first_listed = {
        (facility, key): (listed_at,)
        for facility, key, listed_at in db.execute(
            select(observation.facility_id, file_id, func.min(m.FCCScan.started_at))
            .join(m.FCCScan, m.FCCScan.id == observation.scan_id)
            .where(observation.kind == "file")
            .group_by(observation.facility_id, file_id)
        )
    }
    assert found(archive.LATEST_ATTEMPT) == attempts
    assert found(archive.LATEST_BASELINE) == baselines
    assert found(archive.FIRST_LISTED) == first_listed
    # The rules each row above exists to hold, stated directly.
    assert attempts[("28010", "a")] == (start + timedelta(minutes=10),)
    assert attempts[("28010", "b")] == (start + timedelta(minutes=71),)
    assert attempts[("68883", "f")] == (start + timedelta(minutes=140),)
    assert ("23079", "e") not in attempts and ("68883", "a") not in attempts
    assert baselines[("28010", "b")] == (digest(b"h2"), None, "2 KB")
    assert baselines[("68883", "f")] == (digest(b"h2"), 9, None)
    assert baselines[("68883", "a")] == (digest(b"h3"), None, "other")
    assert ("23079", "e") not in baselines
    later = max(scans["s2"].id, scans["s3"].id)
    assert baselines[("28010", "c")][0] == digest(
        b"h3" if later == scans["s3"].id else b"h1"
    )
    assert first_listed[("23079", "d")] == (scans["early"].started_at,)
    assert first_listed[("23079", "e")] == (scans["s1"].started_at,)
    assert ("28010", "never-observed") not in found(archive.FIRST_LISTED)
    assert archive.for_listed_files(db, [], archive.LATEST_ATTEMPT) == []


def test_reviewed_gap_retries_recovers_then_refuses_again(db, monkeypatch):
    """A real saved version permanently disqualifies a previous refusal."""
    from alethical.pipeline import fcc_document_text, fcc_refresh
    from scripts.refresh_fcc_records import outcome

    key = archive.file_key(STATION.facility_id, FILE.file_id)
    reviewed = {key: "http_401"}
    attempts = []
    store = MemoryStore()

    class Refused(factory()):
        def download(self, file):
            attempts.append(file.file_id)
            raise FCCFetchError(file.url, "HTTP 401", 401)

    monkeypatch.setattr(fcc_refresh, "DEFAULT_STATIONS", (STATION,))
    monkeypatch.setattr(fcc_refresh, "acknowledged_gaps", lambda: reviewed)
    monkeypatch.setattr(fcc_document_text, "extract_document", lambda *args: reading())
    mirror = MemoryStore()

    def run(client):
        monkeypatch.setattr(fcc_refresh, "FCCClient", lambda **kwargs: client())
        result = fcc_refresh.refresh(db, store, mirror, workers=1)
        return outcome(result, int(result["needs_attention"]), reviewed)

    assert run(Refused)[1]["status"] == "current_with_gaps"
    assert run(Refused)[0] == 0
    assert attempts == [FILE.file_id, FILE.file_id]
    assert run(factory(files=()))[0] == 2
    assert run(factory())[1]["status"] == "complete"
    assert run(factory())[0] == 0
    db.scalar(select(m.FCCDocument)).last_downloaded_at = archive.now() - timedelta(
        days=8
    )
    db.commit()
    assert run(Refused)[0] == 2
