"""What the second copy of every stored source file must guarantee (#1402).

Minnesota's Campaign Finance Board publishes no archive, so a stored download is not
re-fetchable: asking again returns a different file. That makes a silent gap in the
second copy unrecoverable rather than inconvenient, and every test here stands in for
one way the gap could open without anybody noticing.

The two that matter most:

* **A file the database never heard of is still copied.** One bucket serves every
  database, so a local run's downloads sit beside production's. Measured 12 August
  2026: 12 objects stored, 3 named by a production row. A mirror driven off the rows
  would have quietly protected a quarter of the store while reporting success.
* **A copy is only recorded once it has been read back.** ``mirrored_at`` is the
  column anybody would trust to answer "is this backed up", so it has to mean the
  bytes were fetched out of the second store and hashed, not that an upload returned
  200.

Needs the local Postgres on port 54329.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
import uuid
from pathlib import Path
from typing import Iterator, Optional

import pytest
from sqlalchemy import text

from alethical.db import models as schema
from alethical.db.session import get_session_factory
from alethical.pipeline import raw_file_mirror as mirror_module
from alethical.pipeline.raw_file_mirror import (
    ALREADY_MIRRORED,
    ALREADY_PRESENT,
    COPIED,
    CONFIRMED,
    FAILED,
    body_tables,
    format_report,
    mirror_raw_files,
)


class MemoryStore:
    """Stands in for a bucket, with the real store's read-back check.

    ``put_and_verify`` reproduces ``RawFileStore``'s contract exactly, including the
    part that carries the weight: an object already present is *verified* rather than
    re-uploaded, so a store holding different bytes under the same key raises instead
    of being silently accepted.
    """

    def __init__(self, objects: Optional[dict[str, bytes]] = None) -> None:
        self.bucket = "fake"
        self.objects: dict[str, bytes] = dict(objects or {})
        self.refuse: set[str] = set()
        self.uploads: list[str] = []

    def list_objects(self, *, exclude_root_prefix: str | None = None) -> dict[str, int]:
        return {
            key: len(value)
            for key, value in self.objects.items()
            if not exclude_root_prefix or not key.startswith(exclude_root_prefix)
        }

    def size(self, key: str) -> Optional[int]:
        stored = self.objects.get(key)
        return None if stored is None else len(stored)

    def exists(self, key: str) -> bool:
        return key in self.objects

    def put_and_verify(self, key: str, path: str, expected_sha256: str) -> None:
        if key in self.refuse:
            raise RuntimeError("the second store refused this object")
        if key not in self.objects:
            self.objects[key] = Path(path).read_bytes()
            self.uploads.append(key)
        stored = hashlib.sha256(self.objects[key]).hexdigest()
        if stored != expected_sha256:
            raise RuntimeError(
                f"{key} read back as {stored} but the bytes we uploaded hash to "
                f"{expected_sha256}"
            )

    def get(self, key: str, destination: str, *, max_bytes: int | None = None) -> None:
        if max_bytes is not None and len(self.objects[key]) > max_bytes:
            raise RuntimeError("Object grew beyond its inventory size; read refused.")
        Path(destination).write_bytes(self.objects[key])


BODIES = {
    "campaign-finance/contributions/aaa.csv.gz": b"contribution bytes",
    "campaign-finance/expenditures/bbb.csv.gz": b"expenditure bytes",
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture()
def db(seed_database: None) -> Iterator:
    session = get_session_factory()()
    _clear(session)
    try:
        yield session
    finally:
        _clear(session)
        session.close()


def _clear(session) -> None:
    session.rollback()
    session.execute(text("DELETE FROM cf_snapshot_body"))
    session.execute(text("DELETE FROM cf_report_document"))
    session.execute(text("DELETE FROM cf_snapshot"))
    session.execute(text("DELETE FROM cf_filing_snapshot"))
    session.commit()


def add_body(session, key: str, data: bytes, *, compressed_hash: str = "") -> None:
    """Record a snapshot and the body row that names one stored object."""
    snapshot = schema.CampaignFinanceSnapshot(
        id=uuid.uuid4(),
        dataset=schema.CampaignFinanceDataset.contributions,
        download_id="-1",
        source_url="https://cfb.mn.gov/",
        content_hash=sha(data),
        byte_size=len(data),
        status=schema.CampaignFinanceSnapshotStatus.loaded,
        validation_json={},
    )
    session.add(snapshot)
    session.flush()
    session.add(
        schema.CampaignFinanceSnapshotBody(
            snapshot_id=snapshot.id,
            object_key=key,
            compressed_hash=compressed_hash or sha(data),
            compressed_byte_size=len(data),
            compression="gzip",
        )
    )
    session.commit()


def run(db, source: MemoryStore, mirror: MemoryStore, tmp_path):
    return mirror_raw_files(db, source, mirror, str(tmp_path), log=lambda message: None)


def mirrored_at(db, key: str):
    db.expire_all()
    body = db.query(schema.CampaignFinanceSnapshotBody).filter_by(object_key=key).one()
    return body.mirrored_at


def test_every_stored_file_reaches_the_second_copy_and_the_row_records_when(
    db, tmp_path
) -> None:
    """The whole point: 2 places, and the database can say so.

    Without the recorded time, "is this backed up" is answerable only by asking
    Cloudflare, which is exactly the question nobody thinks to ask until the day it
    matters.
    """
    source = MemoryStore(BODIES)
    mirror = MemoryStore()
    for key, data in BODIES.items():
        add_body(db, key, data)

    report = run(db, source, mirror, tmp_path)

    assert mirror.objects == BODIES
    assert len(report.of(COPIED)) == 2
    assert not report.failures
    for key in BODIES:
        assert mirrored_at(db, key) is not None


def test_a_file_no_row_names_is_copied_too(db, tmp_path) -> None:
    """One bucket serves every database, so the rows are not the work list.

    Production named 3 of the 12 objects actually stored on 12 August 2026. The 9
    others are real downloads of dated Minnesota files, just as unrepeatable as the
    3, and a rows-driven job would have skipped them while reporting success.
    """
    source = MemoryStore(BODIES)
    mirror = MemoryStore()
    add_body(
        db,
        "campaign-finance/contributions/aaa.csv.gz",
        BODIES["campaign-finance/contributions/aaa.csv.gz"],
    )

    report = run(db, source, mirror, tmp_path)

    assert mirror.objects == BODIES
    assert report.unrecorded_keys == ["campaign-finance/expenditures/bbb.csv.gz"]
    assert "no row in this database names them" in format_report(report)


def test_running_it_twice_copies_nothing_the_second_time(db, tmp_path) -> None:
    """Safe to schedule daily: a copy that already happened is skipped, not repeated.

    Checked on the uploads the store actually received, because a re-upload of
    identical bytes is invisible in the resulting objects and would still be paid for
    in time and transfer on every run forever.
    """
    source = MemoryStore(BODIES)
    mirror = MemoryStore()
    for key, data in BODIES.items():
        add_body(db, key, data)

    run(db, source, mirror, tmp_path)
    assert len(mirror.uploads) == 2
    second = run(db, source, mirror, tmp_path)

    assert len(mirror.uploads) == 2
    assert len(second.of(ALREADY_MIRRORED)) == 2
    assert not second.failures


def test_an_unrecorded_file_not_due_for_a_hash_check_is_not_read_again(
    db, tmp_path
) -> None:
    """Presence and size suffice between the rotating 28-day hash checks.

    Fix the day so this test does not enter the due-date path when the calendar
    reaches either fixture key. The rotation has its own tests below.
    """
    source = MemoryStore(BODIES)
    mirror = MemoryStore(BODIES)

    report = mirror_raw_files(
        db,
        source,
        mirror,
        str(tmp_path),
        now=datetime(2026, 9, 13, tzinfo=timezone.utc),
        log=lambda message: None,
    )

    assert len(report.of(ALREADY_PRESENT)) == 2
    assert mirror.uploads == []
    assert report.verification_bytes == 0


def test_a_different_file_under_the_same_name_is_refused_never_overwritten(
    db, tmp_path
) -> None:
    """A key is a hash of the file's contents, so two byte counts cannot both be right.

    Overwriting would resolve it by destroying one of them, and a stored body may be
    the only record of what the Board published that day.
    """
    key = "campaign-finance/contributions/aaa.csv.gz"
    source = MemoryStore({key: b"the real download"})
    mirror = MemoryStore({key: b"something else entirely, of a different length"})
    add_body(db, key, b"the real download")

    report = run(db, source, mirror, tmp_path)

    assert mirror.objects[key] == b"something else entirely, of a different length"
    assert [f.key for f in report.failures] == [key]
    assert "one name is claiming two different files" in report.failures[0].detail
    assert mirrored_at(db, key) is None


def test_one_file_failing_does_not_stop_the_others_and_is_reported(
    db, tmp_path
) -> None:
    """A backup that silently stops is worse than none, because it is trusted."""
    source = MemoryStore(BODIES)
    mirror = MemoryStore()
    mirror.refuse.add("campaign-finance/contributions/aaa.csv.gz")
    for key, data in BODIES.items():
        add_body(db, key, data)

    report = run(db, source, mirror, tmp_path)

    assert [f.key for f in report.failures] == [
        "campaign-finance/contributions/aaa.csv.gz"
    ]
    assert "campaign-finance/expenditures/bbb.csv.gz" in mirror.objects
    assert mirrored_at(db, "campaign-finance/expenditures/bbb.csv.gz") is not None
    assert mirrored_at(db, "campaign-finance/contributions/aaa.csv.gz") is None
    assert "Failures:" in format_report(report)


def test_a_copy_that_reads_back_wrong_is_never_recorded_as_mirrored(
    db, tmp_path
) -> None:
    """``mirrored_at`` has to mean read back and confirmed, not upload accepted.

    A store that accepts bytes and hands back different ones is the failure a
    recorded time would otherwise hide completely, because every other signal in the
    run says success.
    """
    key = "campaign-finance/contributions/aaa.csv.gz"
    source = MemoryStore({key: b"the real download"})
    mirror = MemoryStore()
    add_body(db, key, b"the real download")

    real_put = mirror.put_and_verify

    def truncating_put(k: str, path: str, expected: str) -> None:
        Path(path).write_bytes(b"trunc")
        real_put(k, path, expected)

    mirror.put_and_verify = truncating_put  # type: ignore[method-assign]
    report = run(db, source, mirror, tmp_path)

    assert [f.key for f in report.failures] == [key]
    assert mirrored_at(db, key) is None


def test_a_primary_file_that_lost_its_bytes_is_not_copied_at_all(db, tmp_path) -> None:
    """Copying a body that no longer matches its row would make a second wrong copy.

    Worse, it would then be recorded as backed up, so the corruption gains a
    confirmation instead of an alert.
    """
    key = "campaign-finance/contributions/aaa.csv.gz"
    source = MemoryStore({key: b"bytes that changed under us"})
    mirror = MemoryStore()
    add_body(db, key, b"bytes that changed under us", compressed_hash=sha(b"original"))

    report = run(db, source, mirror, tmp_path)

    assert mirror.objects == {}
    assert [f.key for f in report.failures] == [key]
    assert "not the file the database says it is" in report.failures[0].detail
    assert mirrored_at(db, key) is None


def test_the_temporary_copy_is_removed_even_when_the_upload_fails(db, tmp_path) -> None:
    """A runner that fills its disk over a long run fails in a way nobody links back.

    The whole store is 115 MB today and grows 7 to 10 GB a year, so one leaked body
    per failure is a real amount rather than a tidy-up.
    """
    key = "campaign-finance/contributions/aaa.csv.gz"
    source = MemoryStore({key: b"the real download"})
    mirror = MemoryStore()
    mirror.refuse.add(key)
    add_body(db, key, b"the real download")

    run(db, source, mirror, tmp_path)

    assert list(tmp_path.iterdir()) == []


def test_a_run_with_nothing_to_do_succeeds_quietly(db, tmp_path) -> None:
    """An empty source is not a failure — the loader may simply not have run yet."""
    report = run(db, MemoryStore(), MemoryStore(), tmp_path)

    assert report.outcomes == []
    assert not report.failures
    assert "failed:               0" in format_report(report)


def test_a_copy_already_there_is_confirmed_rather_than_re_uploaded(
    db, tmp_path
) -> None:
    """A run that finished copying but died before recording it must still record it.

    Otherwise the object is in both places and the database says forever that it is
    not, which is the state that makes somebody re-copy 115 MB to answer a question
    the row should have answered.
    """
    key = "campaign-finance/contributions/aaa.csv.gz"
    data = b"the real download"
    source = MemoryStore({key: data})
    mirror = MemoryStore({key: data})
    add_body(db, key, data)

    report = run(db, source, mirror, tmp_path)

    assert len(report.of(CONFIRMED)) == 1
    assert mirror.uploads == []
    assert mirrored_at(db, key) is not None


def test_the_failed_action_name_is_what_the_report_counts(db, tmp_path) -> None:
    """Guards the one string the scheduled job's alert depends on."""
    assert FAILED == "failed"
    assert mirror_module.FAILED == FAILED


# --- Every table that holds a stored body, not just the first one (#1501) ------


def test_every_table_holding_a_stored_body_is_found_by_the_schema_walk() -> None:
    """Every retained public-source body is discovered rather than listed.

    This job was written for ``cf_snapshot_body`` alone. By the time anybody checked,
    ``cf_filing_snapshot`` held 2 totals archives with 0 rows recording a second copy,
    and ``cf_report_document``'s documents were not being kept at all. Naming tables in
    the job is what let that happen, so the assertion here is that the *schema* is the
    work list.

    ``published_source_copy`` is the fourth kind, and the proof that discovery works:
    our own copy of every source the published research and guides cite (#1798) is
    covered by this job with no edit to it at all, because its table names the same 3
    columns. ``lobbying_expenditure_snapshot`` is the fifth: the Board's lobbying
    principal-expenditure download (#1862), body columns folded onto the snapshot the
    way ``cf_filing_snapshot``'s are. ``cf_refund_summary`` is the sixth: one copy of each
    yearly Political Contribution Refund summary PDF (#2147), which the Board publishes in
    no other form, and which was likewise covered the day it shipped by naming the same 3
    columns and editing nothing in the job.
    """
    found = {model.__tablename__ for model in body_tables()}

    assert found == {
        "fcc_source_body",
        "election_result_source",
        "lobbyist_donation_evidence",
        "cf_snapshot_body",
        "cf_filing_snapshot",
        "cf_report_document",
        "published_source_copy",
        # Large-contribution notices and disclosure statements (#2347): each PDF is
        # fetched once from a route the Board's robots.txt disallows, so its kept copy
        # is the only one we will ever have.
        "cf_contribution_notice",
        "cf_disclosure_statement",
        "lobbying_expenditure_snapshot",
        "cf_refund_summary",
    }


def test_private_objects_never_join_source_archive_even_with_matching_columns(
    monkeypatch,
) -> None:
    """Column names alone must not send private originals into the source archive."""
    from types import SimpleNamespace

    from sqlalchemy import Column, MetaData, Table, Text

    metadata = MetaData()
    source = SimpleNamespace(
        __tablename__="new_source_body",
        __table__=Table(
            "new_source_body",
            metadata,
            *[Column(c, Text) for c in mirror_module.BODY_COLUMNS],
        ),
    )
    private = SimpleNamespace(
        __tablename__="private_body",
        __table__=Table(
            "private_body",
            metadata,
            *[Column(c, Text) for c in mirror_module.BODY_COLUMNS],
            info={"object_store": "private_mail"},
        ),
    )
    monkeypatch.setattr(
        mirror_module,
        "schema",
        SimpleNamespace(
            Base=SimpleNamespace(
                registry=SimpleNamespace(
                    mappers=[
                        SimpleNamespace(class_=source),
                        SimpleNamespace(class_=private),
                    ]
                )
            )
        ),
    )
    assert body_tables() == [source]


def test_a_stored_body_missing_a_mirror_column_fails_this_test_by_name() -> None:
    """The one way the schema walk could silently miss a body: a differently-named column.

    Discovery covers a future table for free, and only while its columns are named the
    same. A table that gains an ``object_key`` and no ``mirrored_at`` would be invisible
    to the copy job and to every count it prints, which is precisely the failure that
    reads as success. Private mail and private policy-ad files name their separate
    stores explicitly and must carry their own hash/verification proof instead. National FCC originals carry a
    verified import receipt and a reference to the matching delivery manifest.
    Unknown storage policies fail;
    new source bodies still require the original mirror columns by default.
    """
    from alethical.db import models as models_module

    incomplete = []
    for mapper in models_module.Base.registry.mappers:
        table = mapper.class_.__table__
        if "object_key" not in table.columns:
            continue
        policy = table.info.get("object_store", "raw_source")
        assert policy in {
            "raw_source",
            "private_mail",
            "national_fcc_archive",
            "national_fcc_search",
            "private_policy_ads",
        }, f"{table.name}: unknown object store"
        if policy == "private_mail":
            assert table.name == "mail_upload_image", (
                "New private storage needs its own verified backup path"
            )
            columns = ("object_key", "sha256", "verified_at", "selected")
            assert mapper.class_ not in body_tables()
        elif policy == "national_fcc_archive":
            assert mapper.class_ is schema.NationalFCCOriginal
            columns = ("snapshot_id", "object_key", "content_hash", "byte_size")
            assert {fk.target_fullname for fk in table.c.snapshot_id.foreign_keys} == {
                "national_fcc_snapshot.snapshot_id"
            }
            assert {
                "import_sha256",
                "source_manifest_object_key",
                "index_sha256",
            } <= set(schema.NationalFCCSnapshot.__table__.columns.keys())
            assert mapper.class_ not in body_tables()
        elif policy == "national_fcc_search":
            # A rebuildable search file in private R2, verified by both digests.
            assert mapper.class_ is schema.NationalFCCSearchRelease
            columns = ("object_key", "sqlite_sha256", "stored_sha256", "stored_bytes")
            assert mapper.class_ not in body_tables()
        elif policy == "private_policy_ads":
            # Customers' private ad files: verified by SHA-256 on upload, never
            # copied into the public source archive.
            assert table.name in {"policy_ad_file", "profile_own_video"}, (
                "New private storage needs its own verified backup path"
            )
            columns = ("object_key", "sha256", "size_bytes")
            assert mapper.class_ not in body_tables()
        else:
            columns = mirror_module.BODY_COLUMNS
        missing = [column for column in columns if column not in table.columns]
        if missing:
            incomplete.append(f"{table.name} is missing {', '.join(missing)}")

    assert incomplete == [], (
        "these tables hold a stored object and cannot be copied to the second place: "
        + "; ".join(incomplete)
    )


def add_report_document(session, key: str, data: bytes) -> None:
    """Record one stored report document, the third kind of body."""
    session.add(
        schema.CampaignFinanceReportDocument(
            document_hash=sha(data + b"-raw"),
            object_key=key,
            byte_size=len(data),
            compressed_hash=sha(data),
            compressed_byte_size=len(data),
            compression="gzip",
            registration_number="20010",
            filing_year=2025,
            report_type="B",
            amendment_index=0,
        )
    )
    session.commit()


def add_filing_archive(
    session, key: str, data: bytes, *, with_hash: bool = True
) -> None:
    """Record one totals archive, whose hash column is nullable."""
    session.execute(
        text(
            "INSERT INTO cf_filing_snapshot (id, fetch_started_at, fetch_completed_at,"
            " status, measurements, validation_json, compression, object_key,"
            " compressed_hash, compressed_byte_size, created_at, updated_at)"
            " VALUES (:id, now(), now(), 'loaded', '{}', '{}', 'gzip', :key, :hash,"
            " :size, now(), now())"
        ),
        {
            "id": uuid.uuid4(),
            "key": key,
            "hash": sha(data) if with_hash else None,
            "size": len(data),
        },
    )
    session.commit()


def test_a_report_document_and_a_totals_archive_both_reach_the_second_copy(
    db, tmp_path
) -> None:
    """The 2 kinds of body that were never copied, in one run with the kind that was.

    Production on 13 August 2026: 3 bulk downloads recorded as copied, 2 totals archives
    recorded as copied never, and 1,277 report documents that did not exist. All 3 kinds
    are now one work list.
    """
    document_key = "campaign-finance/report-document/ddd.pdf.gz"
    archive_key = "campaign-finance/filings/eee.jsonl.gz"
    objects = {
        **BODIES,
        document_key: b"document bytes",
        archive_key: b"archive bytes",
    }
    source = MemoryStore(objects)
    mirror = MemoryStore()
    for key, data in BODIES.items():
        add_body(db, key, data)
    add_report_document(db, document_key, b"document bytes")
    add_filing_archive(db, archive_key, b"archive bytes")

    report = run(db, source, mirror, tmp_path)

    assert mirror.objects == objects
    assert len(report.of(COPIED)) == 4
    assert report.unrecorded_keys == []
    assert not report.failures
    db.expire_all()
    document = db.query(schema.CampaignFinanceReportDocument).one()
    assert document.mirrored_at is not None
    assert db.execute(
        text("SELECT mirrored_at IS NOT NULL FROM cf_filing_snapshot")
    ).scalar()


def test_an_archive_that_records_no_hash_is_still_copied(db, tmp_path) -> None:
    """``cf_filing_snapshot.compressed_hash`` is nullable, and NULL is not a reason to skip.

    Refusing a row that records no hash would leave that object with one copy forever,
    which is the outcome this whole job exists to prevent. It is verified against the
    bytes just read out of the primary store instead.
    """
    archive_key = "campaign-finance/filings/eee.jsonl.gz"
    source = MemoryStore({archive_key: b"archive bytes"})
    mirror = MemoryStore()
    add_filing_archive(db, archive_key, b"archive bytes", with_hash=False)

    report = run(db, source, mirror, tmp_path)

    assert mirror.objects == {archive_key: b"archive bytes"}
    assert len(report.of(COPIED)) == 1
    assert not report.failures
    assert db.execute(
        text("SELECT mirrored_at IS NOT NULL FROM cf_filing_snapshot")
    ).scalar()


def test_a_row_naming_no_object_yet_is_not_counted_as_a_gap(db, tmp_path) -> None:
    """A run whose archive is still being written has a NULL ``object_key``.

    Reading that as an object to copy would fail every run with a key of ``None``, and
    reading it as a missing backup would report a permanent false alarm.
    """
    db.execute(
        text(
            "INSERT INTO cf_filing_snapshot (id, fetch_started_at, fetch_completed_at,"
            " status, measurements, validation_json, compression, created_at, updated_at)"
            " VALUES (:id, now(), now(), 'fetched', '{}', '{}', 'gzip', now(), now())"
        ),
        {"id": uuid.uuid4()},
    )
    db.commit()

    report = run(db, MemoryStore(), MemoryStore(), tmp_path)

    assert report.outcomes == []
    assert not report.failures


def test_a_previously_copied_file_is_repaired_after_the_second_copy_disappears(
    db, tmp_path
) -> None:
    key, data = next(iter(BODIES.items()))
    source, mirror = MemoryStore({key: data}), MemoryStore()
    add_body(db, key, data)
    run(db, source, mirror, tmp_path)
    del mirror.objects[key]

    report = run(db, source, mirror, tmp_path)

    assert mirror.objects.get(key) == data
    assert len(report.of(COPIED)) == 1
    assert not report.failures


def test_a_row_whose_primary_file_disappeared_is_a_failure(db, tmp_path) -> None:
    key, data = next(iter(BODIES.items()))
    source, mirror = MemoryStore({key: data}), MemoryStore()
    add_body(db, key, data)
    run(db, source, mirror, tmp_path)
    del source.objects[key]

    report = run(db, source, mirror, tmp_path)

    assert [failure.key for failure in report.failures] == [key]
    assert mirror.objects[key] == data


def test_old_same_size_corruption_is_found_without_overwriting(db, tmp_path) -> None:
    key, data = next(iter(BODIES.items()))
    source, mirror = MemoryStore({key: data}), MemoryStore()
    add_body(db, key, data)
    before = datetime.now(timezone.utc) - timedelta(days=8)
    mirror_raw_files(db, source, mirror, str(tmp_path), now=before)
    mirror.objects[key] = b"x" * len(data)

    report = run(db, source, mirror, tmp_path)

    assert [failure.key for failure in report.failures] == [key]
    assert mirror.objects[key] == b"x" * len(data)
    assert mirrored_at(db, key) == before
    assert list(tmp_path.iterdir()) == []


def test_old_correct_copy_gets_a_new_hash_confirmation(db, tmp_path) -> None:
    key, data = next(iter(BODIES.items()))
    source, mirror = MemoryStore({key: data}), MemoryStore()
    add_body(db, key, data)
    before = datetime.now(timezone.utc) - timedelta(days=8)
    mirror_raw_files(db, source, mirror, str(tmp_path), now=before)

    report = run(db, source, mirror, tmp_path)

    assert len(report.of(CONFIRMED)) == 1
    assert report.verification_bytes == 2 * len(data)
    assert mirrored_at(db, key) > before
    assert len(mirror.uploads) == 1


def test_audit_finds_missing_and_corrupt_copies_without_changing_anything(
    db, tmp_path
) -> None:
    source, mirror = MemoryStore(BODIES), MemoryStore()
    for key, data in BODIES.items():
        add_body(db, key, data)
    run(db, source, mirror, tmp_path)
    keys = list(BODIES)
    stamps = {key: mirrored_at(db, key) for key in keys}
    del mirror.objects[keys[0]]
    mirror.objects[keys[1]] = b"x" * len(BODIES[keys[1]])
    before = dict(mirror.objects)

    report = mirror_raw_files(
        db, source, mirror, str(tmp_path), audit_only=True, verify_all=True
    )

    assert len(report.failures) == 2
    assert mirror.objects == before
    assert source.objects == BODIES
    assert {key: mirrored_at(db, key) for key in keys} == stamps


def test_old_copy_hash_reads_respect_the_combined_byte_budget(db, tmp_path) -> None:
    source, mirror = MemoryStore(BODIES), MemoryStore()
    for key, data in BODIES.items():
        add_body(db, key, data)
    run(db, source, mirror, tmp_path)
    budget = 2 * max(map(len, BODIES.values()))

    report = mirror_raw_files(
        db,
        source,
        mirror,
        str(tmp_path),
        audit_only=True,
        verify_all=True,
        verify_max_bytes=budget,
    )

    assert len(report.of(CONFIRMED)) == 1
    assert report.verification_bytes <= budget
    assert report.verification_deferred == 1
    assert not report.failures


def test_old_copy_size_change_is_found_before_its_next_hash_check(db, tmp_path) -> None:
    key, data = next(iter(BODIES.items()))
    source, mirror = MemoryStore({key: data}), MemoryStore()
    add_body(db, key, data)
    run(db, source, mirror, tmp_path)
    mirror.objects[key] = b"short"

    report = run(db, source, mirror, tmp_path)

    assert [failure.key for failure in report.failures] == [key]
    assert mirror.objects[key] == b"short"


def test_full_audit_checks_objects_no_database_row_names(db, tmp_path) -> None:
    source, mirror = MemoryStore(BODIES), MemoryStore(BODIES)
    key = next(iter(BODIES))
    mirror.objects[key] = b"x" * len(BODIES[key])

    report = mirror_raw_files(
        db, source, mirror, str(tmp_path), audit_only=True, verify_all=True
    )

    assert [failure.key for failure in report.failures] == [key]
    assert len(report.of(CONFIRMED)) == 1
    assert mirror.uploads == []


def test_audit_read_refuses_growth_after_inventory(tmp_path):
    from io import BytesIO
    from types import SimpleNamespace

    from alethical.pipeline.raw_file_store import RawFileStore

    body = BytesIO(b"larger than listed")
    store = RawFileStore(
        SimpleNamespace(
            get_object=lambda **kwargs: {"Body": body, "ContentLength": 18}
        ),
        bucket="fake",
    )
    with pytest.raises(RuntimeError, match="grew beyond"):
        store.get("key", str(tmp_path / "body"), max_bytes=1)
    assert body.closed
    assert not (tmp_path / "body").exists()


def test_audit_read_rejects_truncated_response(tmp_path):
    from io import BytesIO
    from types import SimpleNamespace

    from alethical.pipeline.raw_file_store import RawFileStore

    body = BytesIO(b"short")
    store = RawFileStore(
        SimpleNamespace(get_object=lambda **kwargs: {"Body": body, "ContentLength": 6}),
        bucket="fake",
    )
    with pytest.raises(RuntimeError, match="ended before"):
        store.get("key", str(tmp_path / "body"), max_bytes=6)
    assert body.closed


def test_cli_full_audit_exits_failure_when_budget_defers_hashes(db, monkeypatch):
    from alethical.db.session import database_url_for_target
    from scripts import mirror_raw_files as command

    key, data = next(iter(BODIES.items()))
    add_body(db, key, data)
    source, mirror = MemoryStore({key: data}), MemoryStore({key: data})
    local_url = database_url_for_target("local")
    monkeypatch.setattr(command, "raw_file_store_from_env", lambda: source)
    monkeypatch.setattr(command, "mirror_file_store_from_env", lambda: mirror)
    monkeypatch.setattr(command, "database_url_for_target", lambda target: local_url)
    monkeypatch.setattr(
        "sys.argv",
        [
            "mirror_raw_files.py",
            "--target",
            "local",
            "--audit",
            "--verify-all",
            "--verify-max-mib",
            "0",
        ],
    )
    assert command.main() == 1
    assert mirrored_at(db, key) is None
    assert mirror.uploads == []


def test_mirror_only_object_is_reported_and_preserved(db, tmp_path):
    source, mirror = MemoryStore(), MemoryStore({"orphan": b"saved"})
    report = run(db, source, mirror, tmp_path)
    assert [failure.key for failure in report.failures] == ["orphan"]
    assert mirror.objects == {"orphan": b"saved"}
    assert mirror.uploads == []


def test_existing_unconfirmed_object_obeys_zero_read_budget(db, tmp_path):
    key, data = next(iter(BODIES.items()))
    add_body(db, key, data)
    source, mirror = MemoryStore({key: data}), MemoryStore({key: data})
    source.get = lambda *args, **kwargs: pytest.fail("read despite zero budget")
    mirror.get = lambda *args, **kwargs: pytest.fail("read despite zero budget")
    report = mirror_raw_files(
        db, source, mirror, str(tmp_path), verify_all=True, verify_max_bytes=0
    )
    assert report.verification_deferred == 1
    assert report.verification_bytes == 0
    assert mirrored_at(db, key) is None
    assert not report.failures


def test_unrecorded_cohort_rotates_first_key_between_cycles(db, tmp_path):
    now = datetime(2026, 9, 7, tzinfo=timezone.utc)
    cohort = now.date().toordinal() % 28
    keys = [
        str(n) for n in range(1000) if int(sha(str(n).encode()), 16) % 28 == cohort
    ][:3]
    source, mirror = (
        MemoryStore({key: b"x" for key in keys}),
        MemoryStore({key: b"x" for key in keys}),
    )
    checked = set()
    for cycle in range(len(keys)):
        report = mirror_raw_files(
            db,
            source,
            mirror,
            str(tmp_path),
            verify_max_bytes=2,
            now=now + timedelta(days=28 * cycle),
        )
        checked.update(result.key for result in report.of(CONFIRMED))
        assert report.verification_bytes == 2
    assert checked == set(keys)
