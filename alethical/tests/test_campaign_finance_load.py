"""What the campaign-finance loader must guarantee about Minnesota's downloads (#1328).

Every test here stands in for a way this import could publish something false, and
each one names the failure it prevents. The two that matter most:

* **Running the same import twice changes nothing.** That is the whole reason for
  replacing whole sets instead of merging rows: the system this replaces merged, and
  241,258 of its 954,188 money rows ended up repeating another row's fingerprint.
* **A bad download is kept and never published.** A half-download that looks like
  real data is the failure most likely to go unnoticed, and the Board's own error
  page arrives as HTTP 200.

Fixtures are tiny hand-written CSVs, never the real 583,152 rows: §8 of
`docs/architecture/campaign-finance-system-design.md` is explicit that every count
in that document is a measurement of one day and never a requirement to assert. What
the fixtures *do* reproduce verbatim are the source's awkward shapes — its
backslash-escaped quotes, a newline inside a quoted field, 4-decimal amounts, a zip
with a leading zero, two identical payments, and a registration number whose type
contradicts its numeric band.

The Board is faked by a local HTTP server rather than by stubbing ``requests``, so
the real download path runs: the landing page is parsed, the negative download
number is resolved from it, ``Content-Disposition`` is read off a real response, and
the body arrives over a real socket.

Needs the local Postgres on port 54329.
"""

from __future__ import annotations

import re
import copy

import hashlib
import threading
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Iterable, Iterator, Optional
from urllib.parse import parse_qs, urlparse

import pytest
from sqlalchemy import func, select, text

from alethical.db import models
from alethical.db.session import get_session_factory
from alethical.pipeline import campaign_finance as cf
from alethical.pipeline import campaign_finance_filings as filings_pipeline

Dataset = models.CampaignFinanceDataset
SnapshotStatus = models.CampaignFinanceSnapshotStatus
ReleaseStatus = models.CampaignFinanceReleaseStatus

# The real numbers, negative on purpose: a `\d+` pattern drops the minus sign and
# resolves a different file, so the fixtures keep the trap in place.
DOWNLOAD_IDS = {
    Dataset.contributions: "-2113865252",
    Dataset.expenditures: "-1890073264",
    Dataset.independent_expenditures: "-617535497",
}

CONTRIBUTION_ROWS = [
    '19200,"Olson, Rick Senate Committee",PCC,,250.0000,2025-07-10,2025,'
    '"Smith, Jane",,Individual,Contribution,No,,0212,Retired',
    # Two legitimately identical payments: same donor, same day, same amount. Both
    # must survive, because the state publishes repeats and nothing available to us
    # can tell a genuine repeat from a re-import.
    '19200,"Olson, Rick Senate Committee",PCC,,30.0000,2025-08-31,2025,'
    '"Wivoda, Zachary",,Individual,Contribution,No,,55372,',
    '19200,"Olson, Rick Senate Committee",PCC,,30.0000,2025-08-31,2025,'
    '"Wivoda, Zachary",,Individual,Contribution,No,,55372,',
    # 4 decimal places, finer than a cent, and it must not be rounded.
    '19200,"Olson, Rick Senate Committee",PCC,,1234.5678,2025-06-01,2025,'
    '"Penny, Paula",,Individual,Contribution,No,,55401,Teacher',
    # The source's own backslash-escaped quote, which RFC 4180 does not allow. The
    # default reader keeps this record; strict parsing rejects it and takes real
    # money with it.
    '19200,"Olson, Rick Senate Committee",PCC,,6.4900,2025-07-10,2025,'
    '"Prime, Amazon",,Individual,Contribution,Yes,'
    '"Amazon.com, 1.5\\" Micro Rod",55372,retired',
    # A newline inside a quoted field, so a line count is not a row count.
    '19200,"Olson, Rick Senate Committee",PCC,,15.0000,2025-05-03,2025,'
    '"Phillippe, Janet",,Individual,Contribution,Yes,"A book\nby Michelle Obama",'
    "55446,retired",
    # Registration 40858 with type PTU contradicts the numeric band people assume
    # (30000+ meaning a committee or fund). The file's type column is what we keep.
    '40858,"Libertarian Party of Minnesota",PTU,,500.0000,2025-04-04,2025,'
    '"Doe, John",,Individual,Contribution,No,,55102,',
    # Year disagreeing with the row's own date year, which happens on 702 rows
    # across the 3 real files. Both are stored and neither is derived.
    '19200,"Olson, Rick Senate Committee",PCC,,75.0000,2026-01-04,2025,'
    '"Newyear, Nora",,Individual,Contribution,No,,55101,',
    # Not a contribution at all: 1.2% of rows in the "itemized contributions" file
    # carry another receipt type, and the filing reports them on other schedules.
    '19200,"Olson, Rick Senate Committee",PCC,,5000.0000,2025-03-01,2025,'
    '"Olson, Rick",,Self,Miscellaneous,No,,55372,',
    # A negative amount, which the file does carry.
    '19200,"Olson, Rick Senate Committee",PCC,,-40.0000,2025-02-01,2025,'
    '"Refund, Ray",,Individual,Contribution,No,,55372,',
]

EXPENDITURE_ROWS = [
    '19004,"Hutchinson, Michael House Committee",PCC,,KnuFunK,Rochester,MN,55902,'
    '400.0000,.0000,2024-11-01,"Parade and Event Fees",2024,'
    '"Campaign Expenditure",,No,,',
    # A party unit files the same kind of spending under a different Type label, so
    # filtering on either label alone drops a whole kind of filer.
    '20010,"House Republican Campaign Cmte",PTU,,"Seven Corners Print",St. Paul,MN,'
    '55108,853.1800,.0000,2024-07-02,"Printing",2024,"General Expenditure",,No,'
    '"Olson, Rick Senate Committee",19200',
    '19004,"Hutchinson, Michael House Committee",PCC,,"Rising Tide Media",'
    "Salt Lake City,UT,84106,1000.0000,250.0000,2025-04-04,"
    '"Advertising - general",2025,"Non-Campaign Disbursement",,No,,',
]

INDEPENDENT_ROWS = [
    # 18488 really is Senator Omar Fateh's Senate committee, checked against the live
    # file rather than assumed: this fixture first paired that name with 18466, which
    # is Senator Lindsey Port's, and a fixture that puts one named person's number
    # beside another's is the exact confusion §5 exists to prevent.
    '"Alliance for a Better MN",30161,PCF,,"Fateh, Omar Senate Committee",18488,'
    'Against,2025,2025-09-10,"Independent Expenditure",1500.00,.00,No,,Mailers,'
    '"Print Co",Minneapolis,MN,55401',
    # The independent file prints 2 decimals and sometimes omits the integer part.
    '"Committee for a Better Tomorrow",30999,PCF,,'
    '"Olson, Rick Senate Committee",19200,For,2026,2026-02-14,'
    '"Independent Expenditure",.51,.00,No,,"Digital ads","Ad Shop",Duluth,MN,55802',
]

DEFAULT_ROWS = {
    Dataset.contributions: CONTRIBUTION_ROWS,
    Dataset.expenditures: EXPENDITURE_ROWS,
    Dataset.independent_expenditures: INDEPENDENT_ROWS,
}


def csv_bytes(spec: cf.DatasetSpec, rows: list[str]) -> bytes:
    """The pinned header line plus these records, CRLF-terminated like the source."""
    return ("\r\n".join([spec.header_line, *rows]) + "\r\n").encode("utf-8")


# --- The Board, faked over a real socket -------------------------------------


@dataclass
class FakeBoard:
    bodies: dict[Dataset, bytes] = field(default_factory=dict)
    filenames: dict[Dataset, str] = field(default_factory=dict)
    headings: dict[Dataset, str] = field(default_factory=dict)
    download_ids: dict[Dataset, str] = field(default_factory=dict)
    content_types: dict[Dataset, str] = field(default_factory=dict)
    status_codes: dict[Dataset, int] = field(default_factory=dict)
    port: int = 0

    def __post_init__(self) -> None:
        for spec in cf.DATASETS:
            self.bodies.setdefault(
                spec.dataset, csv_bytes(spec, list(DEFAULT_ROWS[spec.dataset]))
            )
            self.filenames.setdefault(
                spec.dataset,
                f"All - {spec.disposition_marker} Of Over $200 - Campaign Finance.csv",
            )
            self.headings.setdefault(spec.dataset, spec.heading.title())
            self.download_ids.setdefault(spec.dataset, DOWNLOAD_IDS[spec.dataset])
            self.content_types.setdefault(spec.dataset, "application/octet-stream")
            self.status_codes.setdefault(spec.dataset, 200)

    def set_rows(self, dataset: Dataset, rows: list[str]) -> None:
        self.bodies[dataset] = csv_bytes(cf.SPEC_BY_DATASET[dataset], rows)

    @property
    def landing_page(self) -> str:
        return f"http://127.0.0.1:{self.port}/landing"

    def dataset_for_download(self, number: str) -> Optional[Dataset]:
        for dataset, value in self.download_ids.items():
            if value == number:
                return dataset
        return None

    def landing_html(self) -> str:
        sections = []
        for spec in cf.DATASETS:
            number = self.download_ids[spec.dataset]
            sections.append(
                f"<h1>{self.headings[spec.dataset]}</h1>"
                "<table>"
                "<tr><th>Filer category</th><th>File</th></tr>"
                # A decoy category row above the one we want, so the resolver has
                # to read the labels rather than take the first link it sees.
                '<tr><td>Candidate</td><td><a class="csvFile" '
                'href="/files/?download=-999000111">Candidate</a></td></tr>'
                f'<tr><td>All</td><td><a class="csvFile" '
                f'href="/files/?download={number}">All</a></td></tr>'
                "</table>"
            )
        # A section we must not confuse with the 3 we want.
        sections.append(
            "<h1>Lobbyist disbursements</h1><table><tr><td>All</td><td>"
            '<a class="csvFile" href="/files/?download=-42">All</a></td></tr></table>'
        )
        return "<html><body>" + "".join(sections) + "</body></html>"


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler's name
        board: FakeBoard = self.server.board  # type: ignore[attr-defined]
        parsed = urlparse(self.path)
        if parsed.path == "/landing":
            body = board.landing_html().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        number = parse_qs(parsed.query).get("download", [""])[0]
        dataset = board.dataset_for_download(number)
        if dataset is None:
            # What the Board really does with a number that no longer resolves:
            # HTTP 200 and an HTML error page typed as a download.
            body = b"<!DOCTYPE html><html><body>Page not available</body></html>"
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        status = board.status_codes[dataset]
        if status >= 500:
            board.status_codes[dataset] = 200  # the next attempt succeeds
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body = board.bodies[dataset]
        self.send_response(200)
        self.send_header("Content-Type", board.content_types[dataset])
        self.send_header(
            "Content-Disposition",
            f'attachment; filename="{board.filenames[dataset]}"',
        )
        # No Content-Length and a chunked transfer, exactly like the source: nothing
        # in the response tells you the file arrived whole.
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        self.wfile.write(b"%X\r\n" % len(body) + body + b"\r\n0\r\n\r\n")

    def log_message(self, *args: object) -> None:
        return


class MemoryStore:
    """Stands in for the private Supabase bucket, with the same read-back check."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def exists(self, key: str) -> bool:
        return key in self.objects

    def put_and_verify(self, key: str, path: str, expected_sha256: str) -> None:
        data = Path(path).read_bytes()
        if hashlib.sha256(data).hexdigest() != expected_sha256:
            raise RuntimeError("stored bytes do not hash to what was uploaded")
        self.objects[key] = data

    def get(self, key: str, destination: str) -> None:
        Path(destination).write_bytes(self.objects[key])


CF_TABLES = (
    "cf_contribution_row",
    "cf_expenditure_row",
    "cf_independent_expenditure_row",
    "cf_fetch_observation",
    "cf_snapshot_body",
    # Kept documents (#1501). No foreign key ties one to a snapshot -- a document
    # outlives the payment rows it was compared against on purpose -- so nothing else
    # would remove them and the next test would inherit them as already kept.
    "cf_report_document",
)
# The filings tables too, because these tests now seed one to turn the 2 checks that
# read Minnesota's own figures on. Leaving one behind would silently change what the
# next test's checks compare against.
CF_FILING_TABLES = (
    "cf_filing_figure",
    "cf_filing",
    "cf_filing_report",
    "cf_filer",
    "cf_filing_snapshot",
)


def _clear(session) -> None:
    session.rollback()
    session.execute(text("DELETE FROM cf_refresh_state WHERE key != 'full_run_lease'"))
    session.execute(text("UPDATE cf_current_release SET release_id = NULL"))
    session.execute(text("DELETE FROM cf_release"))
    for table in CF_TABLES:
        session.execute(text(f"DELETE FROM {table}"))
    session.execute(text("DELETE FROM cf_snapshot"))
    session.execute(text("UPDATE cf_filing_current SET snapshot_id = NULL"))
    for table in CF_FILING_TABLES:
        session.execute(text(f"DELETE FROM {table}"))
    session.commit()


@pytest.fixture()
def db(seed_database: None):
    session = get_session_factory()()
    _clear(session)
    try:
        yield session
    finally:
        _clear(session)
        session.close()


@pytest.fixture()
def board() -> Iterator[FakeBoard]:
    fake = FakeBoard()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    server.board = fake  # type: ignore[attr-defined]
    fake.port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield fake
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.fixture()
def store() -> MemoryStore:
    return MemoryStore()


def run(db, board: FakeBoard, store: MemoryStore, **kwargs) -> cf.LoadReport:
    return cf.load_campaign_finance(
        db,
        store=store,
        landing_page=board.landing_page,
        log=lambda message: None,
        **kwargs,
    )


def publish_first(
    db, board: FakeBoard, store: MemoryStore, waive: Iterable[str] = ()
) -> cf.LoadReport:
    """Get a first set live.

    There is deliberately no first-load exception: a first import has nothing to
    compare against, so it quarantines like any other and an operator publishes it
    by naming the exact 3 hashes they reviewed and the exact checks they reviewed.
    This helper is that operator; ``waive`` adds any check beyond the first-import
    ones a test's fixture makes fail.
    """
    first = run(db, board, store)
    assert first.refusal is not None
    hashes = [
        outcome.measurements.record_set_hash
        for outcome in first.outcomes
        if outcome.measurements
    ]
    published = run(
        db,
        board,
        store,
        publish_hashes=hashes,
        waive=[*FIRST_IMPORT_WAIVERS, *waive],
        decision="test: first import",
    )
    assert published.published, published.summary()
    return published


def failed_comparison_waivers(report: cf.LoadReport) -> list[str]:
    """Every failed comparison check of a quarantined run, as the waiver keys an
    operator would name after reviewing them, qualifiers included."""
    keys: list[str] = []
    for outcome in report.outcomes:
        for check in outcome.blocked:
            if check.name == "no_published_year_lost_rows":
                for year in re.findall(r"(\d{4}) fell from", check.detail):
                    keys.append(f"{outcome.spec.key}/{check.name}:{year}")
            elif check.filer_years:
                keys.extend(
                    f"{outcome.spec.key}/{check.name}:{fy.replace(':', '/')}"
                    for fy in check.filer_years
                )
            else:
                keys.append(f"{outcome.spec.key}/{check.name}")
    return keys


# What a first import has to waive: each file has no published release to compare
# against, and that is a comparison check like any other.
FIRST_IMPORT_WAIVERS = [
    f"{spec.key}/previous_release_to_compare_against" for spec in cf.DATASETS
]


def contribution_rows(db, snapshot_id) -> list[models.CampaignFinanceContributionRow]:
    return list(
        db.scalars(
            select(models.CampaignFinanceContributionRow)
            .where(models.CampaignFinanceContributionRow.snapshot_id == snapshot_id)
            .order_by(models.CampaignFinanceContributionRow.row_number)
        )
    )


def snapshot_of(db, release, dataset: Dataset) -> models.CampaignFinanceSnapshot:
    column = cf.RELEASE_SNAPSHOT_COLUMN[dataset]
    return db.get(models.CampaignFinanceSnapshot, getattr(release, column))


def live(db) -> Optional[models.CampaignFinanceRelease]:
    db.expire_all()
    return cf.live_release(db)


# --- The pinned contract ----------------------------------------------------


def test_each_pinned_header_line_parses_to_its_own_column_list() -> None:
    """The header is a contract in code, not something learned from a download.

    Taking it from the previous snapshot would make one bad first import the
    permanent standard. This keeps the pinned line and the pinned column list from
    drifting apart, which is the only way the contract could quietly become wrong.
    """
    import csv
    import io

    for spec in cf.DATASETS:
        parsed = next(csv.reader(io.StringIO(spec.header_line)))
        assert parsed == [column.source for column in spec.columns], spec.key


def test_row_tables_hold_only_the_source_columns_plus_snapshot_and_record_number() -> (
    None
):
    """Nothing human may live on an imported row.

    The published set is rebuilt on every load, so a note stored here is silently
    destroyed the next time the Board's file grows. A human decision belongs on a
    table keyed by durable identifiers instead (§4.4). This asserts there is
    nowhere on these tables for one to be put — including no timestamp, which
    someone would eventually read as data.
    """
    for spec in cf.DATASETS:
        actual = {column.name for column in spec.table.__table__.columns}
        expected = {"snapshot_id", "row_number", *spec.attributes}
        assert actual == expected, spec.key


# --- Resolving the download links -------------------------------------------


def test_negative_download_numbers_resolve_from_the_landing_page(board) -> None:
    """All 3 numbers are negative, and a `\\d+` pattern resolves a different file."""
    http = cf._http_session()
    resolved = cf.resolve_downloads(http, board.landing_page)
    for spec in cf.DATASETS:
        assert resolved[spec.dataset].download_id == DOWNLOAD_IDS[spec.dataset]
        assert resolved[spec.dataset].download_id.startswith("-")


def test_a_renamed_dataset_heading_stops_the_run(board) -> None:
    """Loudly, because silently resolving a different file is the worst outcome."""
    board.headings[Dataset.contributions] = "Itemized gifts received of over $200"
    with pytest.raises(cf.CampaignFinanceRefusal) as refusal:
        cf.resolve_downloads(cf._http_session(), board.landing_page)
    assert "contributions" in str(refusal.value)


def test_a_server_error_is_retried_rather_than_treated_as_a_moved_link(
    db, board, store
) -> None:
    """The contributions download answered HTTP 500 once and succeeded on retry."""
    board.status_codes[Dataset.contributions] = 500
    cf.RETRY_PAUSE_SECONDS, original = 0, cf.RETRY_PAUSE_SECONDS
    try:
        report = run(db, board, store, dry_run=True)
    finally:
        cf.RETRY_PAUSE_SECONDS = original
    contributions = report.outcomes[0]
    assert contributions.fetched.content_error is None
    assert contributions.measurements is not None
    assert contributions.measurements.row_count == len(CONTRIBUTION_ROWS)


# --- What the rows must survive as ------------------------------------------


def test_two_identical_payments_both_survive_and_differ_only_by_record_number(
    db, board, store
) -> None:
    """Same donor, same day, same amount happens in real filings.

    A single official download carries 20,524 rows identical to another row, one of
    them repeated 119 times, so any key built from a row's contents would delete
    money the Board published.
    """
    report = publish_first(db, board, store)
    release = db.get(models.CampaignFinanceRelease, report.release_id)
    rows = contribution_rows(db, snapshot_of(db, release, Dataset.contributions).id)

    twins = [row for row in rows if row.contributor == "Wivoda, Zachary"]
    assert len(twins) == 2
    first, second = twins
    assert first.row_number != second.row_number
    for attribute in cf.SPEC_BY_DATASET[Dataset.contributions].attributes:
        assert getattr(first, attribute) == getattr(second, attribute)

    snapshot = snapshot_of(db, release, Dataset.contributions)
    assert snapshot.row_count == len(CONTRIBUTION_ROWS)
    assert snapshot.distinct_row_count == len(CONTRIBUTION_ROWS) - 1


def test_a_four_decimal_amount_round_trips_exactly(db, board, store) -> None:
    """4 expenditure rows are finer than a cent, so 2 decimals would round money."""
    report = publish_first(db, board, store)
    release = db.get(models.CampaignFinanceRelease, report.release_id)
    rows = contribution_rows(db, snapshot_of(db, release, Dataset.contributions).id)
    penny = next(row for row in rows if row.contributor == "Penny, Paula")
    assert penny.amount == Decimal("1234.5678")


def test_a_zip_with_a_leading_zero_keeps_it(db, board, store) -> None:
    """9,007 zips are shorter than 5 characters, so a numeric zip loses the zero."""
    report = publish_first(db, board, store)
    release = db.get(models.CampaignFinanceRelease, report.release_id)
    rows = contribution_rows(db, snapshot_of(db, release, Dataset.contributions).id)
    assert next(
        row for row in rows if row.contributor == "Smith, Jane"
    ).contrib_zip == ("0212")


def test_a_type_that_contradicts_its_registration_band_keeps_the_files_type(
    db, board, store
) -> None:
    """4,672 real rows carry a type that disagrees with their number's band.

    The Libertarian Party of Minnesota is registration 40858 with type PTU, where
    the band rule people assume would call 30000 and above a committee or fund. The
    file's own type column is what to believe, and nothing here may "correct" it.
    """
    report = publish_first(db, board, store)
    release = db.get(models.CampaignFinanceRelease, report.release_id)
    rows = contribution_rows(db, snapshot_of(db, release, Dataset.contributions).id)
    libertarians = next(row for row in rows if row.recipient_reg_num == "40858")
    assert libertarians.recipient_type == "PTU"


def test_the_sources_backslash_escaped_quote_keeps_its_record(db, board, store) -> None:
    """Strict parsing rejects 35 records of real money across the 3 files.

    So the record is kept as the default reader reads it and counted, never
    repaired: no mechanical rule reads both this and the expenditure rows where the
    same 2 characters are literal data.
    """
    report = publish_first(db, board, store)
    release = db.get(models.CampaignFinanceRelease, report.release_id)
    snapshot = snapshot_of(db, release, Dataset.contributions)
    rows = contribution_rows(db, snapshot.id)
    amazon = next(row for row in rows if row.contributor == "Prime, Amazon")
    assert amazon.amount == Decimal("6.4900")
    assert amazon.contrib_zip == "55372"
    assert snapshot.malformed_quote_record_count == 1


def test_a_newline_inside_a_quoted_field_does_not_shift_the_record_count(
    db, board, store
) -> None:
    """720 newlines sit inside quoted fields in the real files."""
    report = publish_first(db, board, store)
    release = db.get(models.CampaignFinanceRelease, report.release_id)
    rows = contribution_rows(db, snapshot_of(db, release, Dataset.contributions).id)
    assert len(rows) == len(CONTRIBUTION_ROWS)
    assert [row.row_number for row in rows] == list(range(1, len(rows) + 1))
    wrapped = next(row for row in rows if row.contributor == "Phillippe, Janet")
    assert wrapped.in_kind_descr == "A book\nby Michelle Obama"


def test_year_and_the_rows_own_date_are_both_stored(db, board, store) -> None:
    """They disagree on 702 real rows, so neither may be derived from the other."""
    report = publish_first(db, board, store)
    release = db.get(models.CampaignFinanceRelease, report.release_id)
    rows = contribution_rows(db, snapshot_of(db, release, Dataset.contributions).id)
    disagreeing = next(row for row in rows if row.contributor == "Newyear, Nora")
    assert disagreeing.year == 2025
    assert disagreeing.receipt_date.isoformat() == "2026-01-04"


def test_every_row_carries_its_date_and_a_traceable_record_number(
    db, board, store
) -> None:
    """The retired build lost half its dates while the source dates every row."""
    report = publish_first(db, board, store)
    release = db.get(models.CampaignFinanceRelease, report.release_id)
    for spec in cf.DATASETS:
        snapshot = snapshot_of(db, release, spec.dataset)
        date_attribute = next(
            column.attribute for column in spec.columns if column.kind == "date"
        )
        rows = list(
            db.scalars(select(spec.table).where(spec.table.snapshot_id == snapshot.id))
        )
        assert rows
        assert all(getattr(row, date_attribute) is not None for row in rows)
        assert snapshot.blank_date_count == 0
        assert sorted(row.row_number for row in rows) == list(range(1, len(rows) + 1))


# --- Running it twice -------------------------------------------------------


def test_running_the_same_import_twice_reconfirms_dates_without_changing_rows(
    db, board, store
) -> None:
    """The whole point of replacing sets rather than merging rows.

    What may grow is the record of *what we checked and when*: a second run adds one
    append-only fetch observation per dataset. What may not change is anything
    published — the live release, every row, and every measurement derived from them.
    """
    first = publish_first(db, board, store)
    before = _published_state(db)

    second = run(db, board, store)
    assert second.published
    assert not second.requires_recheck
    assert second.release_id != first.release_id

    assert {**_published_state(db), "release": before["release"]} == before
    assert live(db).id != first.release_id
    snapshots = db.scalars(select(models.CampaignFinanceSnapshot)).all()
    assert len(snapshots) == 3
    observations = db.scalars(select(models.CampaignFinanceFetchObservation)).all()
    # 2 runs that fetched, plus the quarantined first attempt in publish_first.
    assert len(observations) == 9
    assert [
        observation
        for observation in observations
        if observation.reused_existing_snapshot
    ]


def test_the_same_records_in_a_different_order_reconfirm_without_new_rows(
    db, board, store
) -> None:
    """The Board's export shuffles, and this is the test that stops it costing us.

    Measured 11 Aug 2026: 3 downloads of the independent-expenditures file seconds
    apart returned 3 different sha256 hashes at an identical byte size, holding an
    identical multiset of 41,130 records with 35,905 of the 41,130 positions
    differing; the contributions file behaved the same way with 511,066 of 583,152
    positions differing. Keyed on the bytes, every run would publish a new release,
    renumber every row, and prune the set it had just replaced.
    """
    first = publish_first(db, board, store)
    before = _published_state(db)
    stored_objects = dict(store.objects)

    board.set_rows(Dataset.contributions, list(reversed(CONTRIBUTION_ROWS)))
    shuffled = run(db, board, store)

    assert shuffled.published
    assert not shuffled.requires_recheck
    assert live(db).id != first.release_id
    assert {**_published_state(db), "release": before["release"]} == before
    # One snapshot per dataset still, and no second copy of the same records in the
    # store: what is kept is one body per distinct record set, not per download.
    assert len(db.scalars(select(models.CampaignFinanceSnapshot)).all()) == 3
    assert store.objects == stored_objects
    # The reshuffled download's own byte hash is on the record even though its bytes
    # were not kept, so the shuffling stays measurable.
    observed = {
        observation.content_hash
        for observation in db.scalars(
            select(models.CampaignFinanceFetchObservation).where(
                models.CampaignFinanceFetchObservation.dataset == Dataset.contributions
            )
        )
    }
    assert shuffled.outcomes[0].fetched.content_hash in observed
    assert len(observed) >= 2


def test_reloading_a_pruned_set_uses_the_kept_file_so_record_numbers_still_point_right(
    db, board, store
) -> None:
    """A citation names a record number in one specific dated download.

    So when a set's rows have been pruned and it is published again, the rows are
    rebuilt from the bytes we kept, never from today's download — today's download
    holds the same records in a different order, and numbering from it would leave
    every citation pointing at the wrong line of the file a reader is shown.
    """
    published = publish_first(db, board, store)
    release = db.get(models.CampaignFinanceRelease, published.release_id)
    original_snapshot = snapshot_of(db, release, Dataset.contributions)
    original_order = [
        (row.row_number, row.contributor)
        for row in contribution_rows(db, original_snapshot.id)
    ]

    # Two genuinely different sets, so the first is 2 generations back and pruned.
    for replacement in ("Nurse", "Baker"):
        board.set_rows(
            Dataset.contributions,
            [row.replace("Retired", replacement) for row in CONTRIBUTION_ROWS],
        )
        run(db, board, store)
    db.expire_all()
    assert original_snapshot.status == SnapshotStatus.pruned

    # Now the first set's records come back, shuffled, as this source does.
    board.set_rows(Dataset.contributions, list(reversed(CONTRIBUTION_ROWS)))
    again = run(db, board, store)
    assert again.published

    restored = snapshot_of(
        db,
        db.get(models.CampaignFinanceRelease, again.release_id),
        Dataset.contributions,
    )
    assert restored.id == original_snapshot.id
    rebuilt = [
        (row.row_number, row.contributor) for row in contribution_rows(db, restored.id)
    ]
    assert rebuilt == original_order


def test_a_kept_body_that_no_longer_reproduces_its_records_stops_the_run(
    db, board, store
) -> None:
    """Rebuilding from the store is also a full integrity check of the object.

    If the retained bytes have been altered or truncated, this is where it stops,
    rather than publishing rows whose numbers point at something else.
    """
    published = publish_first(db, board, store)
    release = db.get(models.CampaignFinanceRelease, published.release_id)
    snapshot = snapshot_of(db, release, Dataset.contributions)
    body = db.get(models.CampaignFinanceSnapshotBody, snapshot.id)

    for replacement in ("Nurse", "Baker"):
        board.set_rows(
            Dataset.contributions,
            [row.replace("Retired", replacement) for row in CONTRIBUTION_ROWS],
        )
        run(db, board, store)

    import gzip as gziplib

    store.objects[body.object_key] = gziplib.compress(
        csv_bytes(
            cf.SPEC_BY_DATASET[Dataset.contributions], list(CONTRIBUTION_ROWS[:3])
        ),
        mtime=0,
    )
    board.set_rows(Dataset.contributions, list(reversed(CONTRIBUTION_ROWS)))
    with pytest.raises(cf.CampaignFinanceRefusal) as refusal:
        run(db, board, store)
    assert "no longer reproduces the records" in str(refusal.value)


def _published_state(db) -> dict:
    """Everything a reader could see, as comparable values."""
    db.expire_all()
    release = cf.live_release(db)
    state: dict = {"release": None if release is None else str(release.id)}
    for spec in cf.DATASETS:
        snapshot = snapshot_of(db, release, spec.dataset)
        state[spec.key] = {
            "hash": snapshot.content_hash,
            "rows": snapshot.row_count,
            "amount_sum": str(snapshot.amount_sum),
            "distinct": snapshot.distinct_row_count,
            "by_year": snapshot.rows_by_year,
            "status": snapshot.status.value,
        }
        state[f"{spec.key}_rows"] = [
            tuple(
                str(getattr(row, attribute))
                for attribute in ("row_number", *spec.attributes)
            )
            for row in db.scalars(
                select(spec.table)
                .where(spec.table.snapshot_id == snapshot.id)
                .order_by(spec.table.row_number)
            )
        ]
    return state


# --- What a bad download must do --------------------------------------------


def test_a_truncated_download_is_kept_quarantined_and_the_previous_set_stays_live(
    db, board, store
) -> None:
    """A half-download that looks like real data is the failure most likely to hide.

    A parse error can never be the guard here, because the files are not valid CSV
    to begin with, so the row-count and byte-size bands are all there is.
    """
    first = publish_first(db, board, store)
    before = _published_state(db)

    board.set_rows(Dataset.contributions, CONTRIBUTION_ROWS[:2])
    report = run(db, board, store)

    assert report.refusal is not None
    assert report.published
    assert Dataset.contributions in [
        outcome.spec.dataset for outcome in report.quarantined
    ]
    assert [outcome.spec.key for outcome in report.quarantined] == ["contributions"]
    failed = {check.name for outcome in report.quarantined for check in outcome.blocked}
    assert "row_count_within_band" in failed

    assert live(db).id != first.release_id
    assert {**_published_state(db), "release": before["release"]} == before

    truncated = db.scalars(
        select(models.CampaignFinanceSnapshot).where(
            models.CampaignFinanceSnapshot.record_set_hash
            == report.outcomes[0].measurements.record_set_hash
        )
    ).one()
    assert truncated.status == SnapshotStatus.quarantined
    assert "row_count_within_band" in str(truncated.validation_json)
    # Kept, not discarded: the bytes are what a diagnosis reads, and the Board
    # publishes no archive to re-fetch them from.
    body = db.get(models.CampaignFinanceSnapshotBody, truncated.id)
    assert body is not None
    assert store.exists(body.object_key)


def test_a_duplicated_download_is_quarantined_too(db, board, store) -> None:
    """Growth quarantines as well as shrinkage.

    A file duplicated end to end passes every check that only watches for a fall,
    and publishing it would roughly double the money on every page.
    """
    publish_first(db, board, store)
    board.set_rows(Dataset.contributions, CONTRIBUTION_ROWS * 2)
    report = run(db, board, store)

    assert report.refusal is not None
    failed = {check.name for outcome in report.quarantined for check in outcome.blocked}
    assert "row_count_within_band" in failed
    assert "amount_sum_within_band" in failed


def test_an_html_error_page_answered_as_a_download_is_refused(db, board, store) -> None:
    """A stale download number answers HTTP 200 with a 39 KB HTML error page."""
    board.download_ids[Dataset.contributions] = "-1"
    board.bodies[Dataset.contributions] = (
        b"<!DOCTYPE html><html><body>Page not available</body></html>"
    )
    report = run(db, board, store, dry_run=True)
    contributions = report.outcomes[0]
    assert contributions.fetched.content_error is not None
    assert "first line is not the expected column header" in (
        contributions.fetched.content_error
    )
    assert report.refusal is not None


def test_a_download_that_does_not_name_the_file_is_refused(db, board, store) -> None:
    """The Content-Disposition filename is the other half of the content check."""
    board.filenames[Dataset.expenditures] = "All - Something Else.csv"
    report = run(db, board, store, dry_run=True)
    expenditures = report.outcomes[1]
    assert expenditures.fetched.content_error is not None
    assert "did not name the expenditures file" in expenditures.fetched.content_error


@pytest.mark.parametrize(
    ("bad_date", "why"),
    [
        ("44196", "a spreadsheet serial, which the retired build stored as a date"),
        ("2026-31-03", "well shaped and not a real calendar date"),
        ("2025/07/10", "a plausible format the source does not use"),
    ],
)
def test_a_date_that_is_not_an_iso_calendar_date_stops_the_run(
    db, board, store, bad_date: str, why: str
) -> None:
    rows = list(CONTRIBUTION_ROWS)
    rows[0] = rows[0].replace("2025-07-10", bad_date)
    board.set_rows(Dataset.contributions, rows)
    report = run(db, board, store, dry_run=True)
    contributions = report.outcomes[0]
    assert contributions.measurements is not None
    assert contributions.measurements.errors, why
    assert "parses_completely" in {check.name for check in contributions.blocked}


def test_a_blank_date_in_a_dataset_that_had_none_stops_the_run(
    db, board, store
) -> None:
    """§4.3's own wording. The retired build lost half its dates."""
    publish_first(db, board, store)
    rows = list(CONTRIBUTION_ROWS)
    rows[0] = rows[0].replace(",2025-07-10,", ",,")
    board.set_rows(Dataset.contributions, rows)
    report = run(db, board, store)
    assert "no_new_blank_dates_or_amounts" in {
        check.name for outcome in report.quarantined for check in outcome.blocked
    }


def test_an_amount_finer_than_the_column_stops_the_run_rather_than_rounding(
    db, board, store
) -> None:
    """A 5-decimal value means the source changed. Rounding it moves real money."""
    rows = list(CONTRIBUTION_ROWS)
    rows[0] = rows[0].replace(",250.0000,", ",250.00001,")
    board.set_rows(Dataset.contributions, rows)
    report = run(db, board, store, dry_run=True)
    errors = report.outcomes[0].measurements.errors  # type: ignore[union-attr]
    assert any("decimal places" in error for error in errors)


def test_a_record_with_the_wrong_number_of_fields_stops_the_run(
    db, board, store
) -> None:
    rows = list(CONTRIBUTION_ROWS)
    rows.append("19200,too,few,fields")
    board.set_rows(Dataset.contributions, rows)
    report = run(db, board, store, dry_run=True)
    errors = report.outcomes[0].measurements.errors  # type: ignore[union-attr]
    assert any("fields, expected 15" in error for error in errors)


def test_naming_the_hashes_never_waives_a_structural_check(db, board, store) -> None:
    """An operator can accept a set the comparisons flagged, and nothing more.

    A header that does not match, a record with the wrong field count, a date that
    is not a date and an amount that would have to be rounded are not judgement
    calls, so there is no flag that lets one through.
    """
    rows = list(CONTRIBUTION_ROWS)
    rows[0] = rows[0].replace("2025-07-10", "44196")
    board.set_rows(Dataset.contributions, rows)
    first = run(db, board, store)
    hashes = [
        outcome.measurements.record_set_hash if outcome.measurements else ""
        for outcome in first.outcomes
    ]
    second = run(
        db,
        board,
        store,
        publish_hashes=hashes,
        waive=FIRST_IMPORT_WAIVERS,
        decision="test",
    )
    assert not second.published
    assert "parses_completely" in {
        check.name for outcome in second.quarantined for check in outcome.blocked
    }


# --- Releases -----------------------------------------------------------------


def test_one_file_changing_while_two_do_not_publishes_a_set_from_this_run(
    db, board, store
) -> None:
    """Files fetched on different days must never be shown together.

    So a release names the 3 snapshots this run confirmed, and the 2 unchanged ones
    are current data rather than stale: this run downloaded them and checked their
    bytes, which the fetch observations record.
    """
    first = publish_first(db, board, store)
    rows = list(CONTRIBUTION_ROWS)
    # Changed without changing the record count, because a fixture of 10 rows
    # cannot gain one without leaving the row-count band.
    rows[0] = rows[0].replace("Retired", "Teacher")
    board.set_rows(Dataset.contributions, rows)

    second = run(db, board, store)
    assert second.published
    assert second.release_id != first.release_id

    release = db.get(models.CampaignFinanceRelease, second.release_id)
    run_id = release.ingestion_run_id
    for spec in cf.DATASETS:
        snapshot = snapshot_of(db, release, spec.dataset)
        confirmed_this_run = db.scalars(
            select(models.CampaignFinanceFetchObservation).where(
                models.CampaignFinanceFetchObservation.snapshot_id == snapshot.id,
                models.CampaignFinanceFetchObservation.ingestion_run_id == run_id,
            )
        ).all()
        assert len(confirmed_this_run) == 1, spec.key

    old = db.get(models.CampaignFinanceRelease, first.release_id)
    assert old.status == ReleaseStatus.superseded
    assert live(db).id == second.release_id
    # The set it replaced keeps its rows for one generation, so a request that
    # resolved it a moment ago still finds them. See the grace-window test below.
    superseded = snapshot_of(db, old, Dataset.contributions)
    assert superseded.status == SnapshotStatus.loaded
    assert db.get(models.CampaignFinanceSnapshotBody, superseded.id) is not None
    assert len(contribution_rows(db, superseded.id)) == len(CONTRIBUTION_ROWS)
    # The 2 unchanged files keep their rows, because the new release still names them.
    for dataset in (Dataset.expenditures, Dataset.independent_expenditures):
        kept = snapshot_of(db, release, dataset)
        assert kept.status == SnapshotStatus.loaded
        assert (
            db.scalars(
                select(cf.SPEC_BY_DATASET[dataset].table).where(
                    cf.SPEC_BY_DATASET[dataset].table.snapshot_id == kept.id
                )
            ).first()
            is not None
        )


def test_prune_reads_the_pointer_from_the_database_not_from_memory(
    db, board, store
) -> None:
    """Otherwise pruning deletes the rows of the release it just published.

    ``publish()`` moves the live pointer with a statement rather than through the
    object, and this repo's session factory sets ``expire_on_commit=False``. So a
    caller still holding the pointer object sees the value it had before the publish,
    ``live_release()`` answers "nothing is live", and pruning concludes that every
    loaded snapshot is unreferenced. Measured while writing this: 3 snapshots and
    every row pruned, moments after being published.

    This test holds that reference on purpose. Without it the defect hides, because
    the identity map holds objects weakly — an unreferenced pointer is collected and
    the next read goes to the database anyway. A bug that depends on
    garbage-collection timing is worse than one that always fires.
    """
    cf.ensure_pointer_row(db)
    pointer = db.get(models.CampaignFinanceCurrentRelease, True)
    assert pointer.release_id is None

    published = publish_first(db, board, store)

    assert published.pruned_rows == 0, "the set just published must not be pruned"
    # Read through the same still-referenced object the loader used.
    assert cf.live_release(db).id == published.release_id
    release = db.get(models.CampaignFinanceRelease, published.release_id)
    for spec in cf.DATASETS:
        snapshot = snapshot_of(db, release, spec.dataset)
        assert snapshot.status == SnapshotStatus.loaded
        assert (
            db.scalars(
                select(spec.table).where(spec.table.snapshot_id == snapshot.id)
            ).first()
            is not None
        ), f"{spec.key}: the live release lost its rows"


def test_the_replaced_set_keeps_its_rows_for_one_generation_then_loses_them(
    db, board, store
) -> None:
    """Deleting the old rows the instant a new set lands would empty a live page.

    A reader resolves the live release in one statement and asks for rows in the
    next, and each statement sees the newest committed state. So a request that
    started moments before a publish would find **zero rows** for a release that was
    live when it started, and a page renders that as "this committee has no
    payments" — the missing-versus-zero failure `.claude/rules/grounded-answers.md`
    rule 12 forbids. One spare generation is 241 MB measured on the full 11 Aug 2026
    set; the next publish removes it, so nothing accumulates.
    """
    first = publish_first(db, board, store)
    generation_1 = snapshot_of(
        db,
        db.get(models.CampaignFinanceRelease, first.release_id),
        Dataset.contributions,
    )

    board.set_rows(
        Dataset.contributions,
        [row.replace("Retired", "Nurse") for row in CONTRIBUTION_ROWS],
    )
    run(db, board, store)
    db.expire_all()
    assert generation_1.status == SnapshotStatus.loaded
    assert len(contribution_rows(db, generation_1.id)) == len(CONTRIBUTION_ROWS)

    board.set_rows(
        Dataset.contributions,
        [row.replace("Retired", "Baker") for row in CONTRIBUTION_ROWS],
    )
    third = run(db, board, store)
    assert third.published
    db.expire_all()
    # Now 2 generations back, so its rows go and its body and measurements stay.
    assert generation_1.status == SnapshotStatus.pruned
    assert contribution_rows(db, generation_1.id) == []
    assert db.get(models.CampaignFinanceSnapshotBody, generation_1.id) is not None
    assert generation_1.row_count == len(CONTRIBUTION_ROWS)
    assert third.pruned_snapshots == 1


def test_a_republished_set_whose_rows_were_pruned_is_reloaded_not_reused(
    db, board, store
) -> None:
    """The Board can republish byte-identical files.

    A pruned snapshot still carries the hash, so treating it as "unchanged" would
    publish a dataset with no rows at all. It is marked pruned and reloaded instead.
    """
    original_rows = list(CONTRIBUTION_ROWS)
    publish_first(db, board, store)
    for replacement in ("Teacher", "Baker"):
        changed = list(original_rows)
        changed[0] = changed[0].replace("Retired", replacement)
        board.set_rows(Dataset.contributions, changed)
        run(db, board, store)

    # Back to the exact original records, whose snapshot is now pruned.
    board.set_rows(Dataset.contributions, original_rows)
    third = run(db, board, store)
    assert third.published

    release = db.get(models.CampaignFinanceRelease, third.release_id)
    snapshot = snapshot_of(db, release, Dataset.contributions)
    assert snapshot.status == SnapshotStatus.loaded
    assert len(contribution_rows(db, snapshot.id)) == len(original_rows)


def test_a_snapshot_saying_loaded_with_no_rows_is_reloaded_rather_than_reused(
    db, board, store
) -> None:
    """ "Already loaded" has to mean the rows are really there.

    Pruning is written so this state cannot arise from pruning — the delete and the
    status change share one transaction, which
    ``test_one_file_changing_while_two_do_not_publishes_a_set_from_this_run``
    pins. This covers every other way it could arise: a hand-run delete, a restore
    from a partial dump, a future migration. The rows are counted rather than
    trusted, because publishing a dataset with nothing in it would read as "this
    committee raised no money".
    """
    published = publish_first(db, board, store)
    release = db.get(models.CampaignFinanceRelease, published.release_id)
    snapshot = snapshot_of(db, release, Dataset.contributions)
    assert snapshot.status == SnapshotStatus.loaded

    db.execute(
        text("DELETE FROM cf_contribution_row WHERE snapshot_id = :id"),
        {"id": snapshot.id},
    )
    db.commit()

    again = run(db, board, store)
    assert not again.no_change, "the unchanged shortcut must not reuse rowless rows"
    assert again.published
    restored = snapshot_of(
        db,
        db.get(models.CampaignFinanceRelease, again.release_id),
        Dataset.contributions,
    )
    assert restored.content_hash == snapshot.content_hash
    assert len(contribution_rows(db, restored.id)) == len(CONTRIBUTION_ROWS)


def test_publishing_refuses_a_candidate_older_than_the_live_release(
    db, board, store
) -> None:
    """Two overlapping imports let the slower one replace newer data with older.

    A "one published release" rule limits quantity, not age, so the pointer row is
    taken with FOR UPDATE and the fetch window compared inside the lock.
    """
    from datetime import UTC, datetime, timedelta

    published = publish_first(db, board, store)
    live_release = db.get(models.CampaignFinanceRelease, published.release_id)

    board.set_rows(
        Dataset.contributions,
        [row.replace("Retired", "Nurse") for row in CONTRIBUTION_ROWS],
    )
    candidate = run(db, board, store, dry_run=True)
    assert candidate.refusal is None
    # Give the candidate real snapshots, then try to publish it as though its fetch
    # had started before the live release's did.
    staged = run(db, board, store)
    assert staged.published
    # Recency belongs to the candidate's own file, not an unrelated release window.
    staged.outcomes[0].fetched.started_at -= timedelta(hours=1)
    with pytest.raises(cf.CampaignFinanceRefusal) as refusal:
        cf.publish(
            db,
            staged.outcomes,
            fetch_started_at=live_release.fetch_started_at - timedelta(hours=1),
            fetch_completed_at=datetime.now(UTC),
            ingestion_run_id=None,
            notes=None,
        )
    assert "accepted file was fetched after this candidate" in str(refusal.value)


# --- The checks that read Minnesota's own figures -----------------------------
#
# These 2 were recorded as permanently not-run until #1408 stored the Board's own
# per-filer totals and its registered-filer list. They now run, and they are the only
# checks here that watch one committee's money rather than the whole file's shape --
# which is what a file with 2 committees' amounts swapped between them slipped past.


# Every filer the 3 fixture files name, so a seeded directory looks like one that
# really lists Minnesota's registrants. Without all of them the unknown-number check
# reads the fixture as a shifted column, which is the check working and the fixture
# lying.
FIXTURE_REGISTRATIONS = {"19200", "40858", "19004", "20010", "30161", "30999"}


def seed_filings_snapshot(
    db,
    *,
    reported: dict[tuple[str, int], str],
    reported_through: Optional[dict[tuple[str, int], date]] = None,
    registrations: Optional[set[str]] = None,
    special_election: Optional[set[tuple[str, int]]] = None,
    years: tuple[int, ...] = (2025,),
) -> models.CampaignFinanceFilingSnapshot:
    """Publish a filings snapshot directly, so these tests do not need the Board.

    The fetching side is covered by ``test_campaign_finance_filings.py``. What matters
    here is only what the download loader reads out of a published one.
    """
    now = datetime.now(UTC)
    snapshot = models.CampaignFinanceFilingSnapshot(
        fetch_started_at=now,
        fetch_completed_at=now,
        status=SnapshotStatus.loaded,
        record_set_hash=uuid.uuid4().hex + uuid.uuid4().hex[:32],
        years=list(years),
        segments=[[2024, 2025]],
        measurements={},
        validation_json={},
        compression="gzip",
    )
    db.add(snapshot)
    db.flush()
    for registration in sorted(
        registrations if registrations is not None else FIXTURE_REGISTRATIONS
    ):
        db.add(
            models.CampaignFinanceFiler(
                snapshot_id=snapshot.id,
                registration_number=registration,
                kind=models.CampaignFinanceFilerKind.candidate_committee,
                name=f"Committee {registration}",
                is_incumbent=False,
            )
        )
    for row_number, (filer_year, _) in enumerate(sorted(reported.items()), start=1):
        registration, year = filer_year
        db.add(
            models.CampaignFinanceFilingReport(
                snapshot_id=snapshot.id,
                row_number=row_number,
                registration_number=registration,
                filing_year=year,
                report_type="YE",
                report_name=f"{year} Year-End Report",
                cut_off_date=date(year, 12, 31),
                special_election=filer_year in (special_election or set()),
                effective_amendment_index=0,
                amendment_count=1,
            )
        )
    for (registration, year), amount in sorted(reported.items()):
        filing = models.CampaignFinanceFiling(
            snapshot_id=snapshot.id,
            registration_number=registration,
            filer_kind=models.CampaignFinanceFilerKind.candidate_committee,
            filing_year=year,
            segment_start=2024,
            segment_end=2025,
            block_heading=f"{year} - Election year",
            reported_through=(reported_through or {}).get(
                (registration, year), date(year, 12, 31)
            ),
            response_hash="0" * 64,
            archive_line=1,
        )
        db.add(filing)
        db.flush()
        db.add(
            models.CampaignFinanceFilingFigure(
                filing_id=filing.id,
                line_key="individuals_contributions",
                label_as_served="Individuals contributions",
                amount=Decimal(amount),
            )
        )
    db.execute(
        text(
            "INSERT INTO cf_filing_current (id, snapshot_id) VALUES (true, :snapshot) "
            "ON CONFLICT (id) DO UPDATE SET snapshot_id = :snapshot"
        ),
        {"snapshot": snapshot.id},
    )
    db.commit()
    return snapshot


def contributions_checks(report: cf.LoadReport) -> dict[str, cf.Check]:
    outcome = next(
        outcome
        for outcome in report.outcomes
        if outcome.spec.dataset is Dataset.contributions
    )
    return {check.name: check for check in outcome.checks}


def test_the_two_checks_say_they_did_not_run_when_no_filings_are_published(
    db, board, store
) -> None:
    """Not run, with the command that fixes it. Never as passed.

    This is the honest state of a database that holds payments and no reported totals,
    and it names ``scripts/load_campaign_finance_filings.py`` rather than leaving an
    operator to work out what is missing.
    """
    report = run(db, board, store, dry_run=True)
    for outcome in report.outcomes:
        recorded = {check.name: check for check in outcome.checks}
        for name in (
            "reported_totals_reconcile",
            "registration_numbers_resolve_to_a_known_filer",
        ):
            assert recorded[name].status == "not_run"
            assert "load_campaign_finance_filings" in recorded[name].detail
            assert not recorded[name].blocks_publication


def test_itemized_rows_that_fit_inside_the_reported_total_pass(
    db, board, store
) -> None:
    seed_filings_snapshot(db, reported={("19200", 2025): "2000.00"})
    report = run(db, board, store, dry_run=True)
    check = contributions_checks(report)["reported_totals_reconcile"]
    assert check.status == "passed", check.detail
    assert "1 of 1 comparable filer-years compared" in check.detail


def test_itemized_rows_that_exceed_the_reported_total_stop_the_run(
    db, board, store
) -> None:
    """A negative amount of unnamed money is a failed reconciliation, not a figure to
    clamp -- and it is what a file with 2 committees' amounts swapped would produce."""
    seed_filings_snapshot(db, reported={("19200", 2025): "1500.00"})
    report = run(db, board, store)
    check = contributions_checks(report)["reported_totals_reconcile"]
    assert check.status == "failed", check.detail
    assert "19200 2025" in check.detail
    assert report.refusal is not None
    assert db.scalars(select(models.CampaignFinanceRelease)).all() == []


def test_a_failing_filer_year_is_named_so_a_page_can_withhold_that_one(
    db, board, store
) -> None:
    """§7 withholds the split per filer-year, not per release.

    Picking which committee to withhold out of a sentence is not something a page can
    do, so the filer-years are recorded as data beside the prose.
    """
    seed_filings_snapshot(db, reported={("19200", 2025): "1500.00"})
    report = run(db, board, store, dry_run=True)
    check = contributions_checks(report)["reported_totals_reconcile"]
    assert check.status == "failed"
    assert check.filer_years == ("19200:2025",)
    assert check.as_json()["filer_years"] == ["19200:2025"]


def test_naming_the_hashes_waives_the_reconciliation_but_still_names_the_filers(
    db, board, store
) -> None:
    """Because 3 committees Minnesota contradicts itself about must not freeze
    583,196 payment rows forever (#1477).

    A frozen corpus is its own harm. What may never be waived is the record of which
    filer-years failed, so those and only those withhold their split.
    """
    seed_filings_snapshot(db, reported={("19200", 2025): "1500.00"})
    published = publish_first(
        db, board, store, waive=["contributions/reported_totals_reconcile:19200/2025"]
    )
    check = contributions_checks(published)["reported_totals_reconcile"]
    assert check.status == "overridden"
    assert check.filer_years == ("19200:2025",)
    assert "must not publish a split" in check.detail
    # And it really did publish, which is the point.
    assert published.published

    release = db.get(models.CampaignFinanceRelease, published.release_id)
    snapshot = snapshot_of(db, release, Dataset.contributions)
    recorded = {c["name"]: c for c in snapshot.validation_json["checks"]}
    assert recorded["reported_totals_reconcile"]["filer_years"] == ["19200:2025"]


def test_a_structural_check_is_still_never_waived_by_naming_hashes(
    db, board, store
) -> None:
    """The waiver above must not have widened into one that covers everything."""
    seed_filings_snapshot(db, reported={("19200", 2025): "2000.00"})
    board.set_rows(
        Dataset.contributions,
        [CONTRIBUTION_ROWS[0].replace("2025-07-10", "not-a-date")],
    )
    first = run(db, board, store)
    hashes = [
        outcome.measurements.record_set_hash
        for outcome in first.outcomes
        if outcome.measurements
    ]
    waived = run(
        db,
        board,
        store,
        publish_hashes=hashes,
        waive=FIRST_IMPORT_WAIVERS,
        decision="test",
    )
    assert waived.refusal is not None
    assert not waived.published


def test_the_comparison_stops_at_the_date_the_reported_figure_runs_to(
    db, board, store
) -> None:
    """The itemized download runs ahead of the figure, and one fixture row proves it.

    A $75.00 payment dated 4 January 2026 carries ``Year`` 2025, so it belongs to the
    2025 file year while sitting outside a figure that runs to 31 December 2025.
    Counting it would compare a year's whole sum against a figure covering less than the
    year and call the difference an error: with the bound applied our rows total
    $1,504.5678 and without it $1,579.5678.
    """
    seed_filings_snapshot(db, reported={("19200", 2025): "1550.00"})
    report = run(db, board, store, dry_run=True)
    assert contributions_checks(report)["reported_totals_reconcile"].status == "passed"

    measured = next(
        outcome.measurements
        for outcome in report.outcomes
        if outcome.spec.dataset is Dataset.contributions
    )
    assert measured.contribution_cash_through_cutoff[("19200", 2025)] == Decimal(
        "1504.5678"
    )
    assert measured.contribution_cash_by_filer_year[("19200", 2025)] == Decimal(
        "1579.5678"
    )
    assert measured.contribution_rows_after_cutoff == 1
    assert measured.contribution_cash_after_cutoff == Decimal("75.0000")


def test_in_kind_payments_are_left_out_of_the_comparison(db, board, store) -> None:
    """The reported contributions figure excludes them, and the filing states them
    separately, so folding them in manufactures failures."""
    seed_filings_snapshot(db, reported={("19200", 2025): "1510.00"})
    report = run(db, board, store, dry_run=True)
    assert contributions_checks(report)["reported_totals_reconcile"].status == "passed"
    measured = next(
        outcome.measurements
        for outcome in report.outcomes
        if outcome.spec.dataset is Dataset.contributions
    )
    assert measured.contribution_in_kind_by_filer_year[("19200", 2025)] == Decimal(
        "21.4900"
    )


def test_a_special_election_filer_year_is_excluded_while_the_others_are_compared(
    db, board, store
) -> None:
    """Such a filer files a second report series the totals route does not return, so
    its regular figures are a part of the year and not the year (§9.5).

    Its reported total here is $1.00 against $1,504.5678 of our rows, so if it were
    compared it would fail loudly. Another filer is seeded alongside it, because a test
    where the only candidate is excluded proves the exclusion and not that anything is
    still being checked.
    """
    seed_filings_snapshot(
        db,
        reported={("19200", 2025): "1.00", ("40858", 2025): "600.00"},
        special_election={("19200", 2025)},
    )
    report = run(db, board, store, dry_run=True)
    check = contributions_checks(report)["reported_totals_reconcile"]
    assert check.status == "passed", check.detail
    assert "1 of 1 comparable filer-years compared" in check.detail
    assert "1 special-election filer-years excluded" in check.detail


def test_when_every_reported_filer_year_is_special_election_the_check_says_so(
    db, board, store
) -> None:
    """Not "passed", which it did not earn, and not the no-rows reason either."""
    seed_filings_snapshot(
        db,
        reported={("19200", 2025): "1.00"},
        special_election={("19200", 2025)},
    )
    report = run(db, board, store, dry_run=True)
    check = contributions_checks(report)["reported_totals_reconcile"]
    assert check.status == "not_run"
    assert "special-election" in check.detail
    assert "regular report series" in check.detail


def test_a_registration_number_the_directory_does_not_list_is_reported_not_fatal(
    db, board, store
) -> None:
    """Filers deregister, so some absence is ordinary. §4.3 asks for it to be reported
    as new."""
    seed_filings_snapshot(
        db,
        reported={("19200", 2025): "2000.00"},
        registrations={"19200", "40858"},
    )
    report = run(db, board, store, dry_run=True)
    check = contributions_checks(report)[
        "registration_numbers_resolve_to_a_known_filer"
    ]
    assert check.status == "passed", check.detail
    assert "0 of 2 filer registration numbers" in check.detail
    assert "are new to the Board's directory" in check.detail


def test_almost_every_registration_number_being_unknown_stops_the_run(
    db, board, store
) -> None:
    """What a shifted column looks like, and the only thing the ceiling is for."""
    seed_filings_snapshot(
        db, reported={("99999", 2025): "1.00"}, registrations={"99999"}
    )
    report = run(db, board, store)
    check = contributions_checks(report)[
        "registration_numbers_resolve_to_a_known_filer"
    ]
    assert check.status == "failed", check.detail
    assert "ceiling" in check.detail
    assert report.refusal is not None


def test_the_unknown_filer_check_reads_only_the_2_newest_published_years() -> None:
    """The register lists current filers, so the share of unknown numbers is a function
    of a year's age: 0.8% for 2026 and 31.7% for 2022 on 23 Sep 2026. Asked over 5
    years the check failed a publish for nothing but reach; asked over the newest 2 it
    still reads a shifted column as almost every number unknown."""
    measured = cf.Measurements()
    measured.filer_numbers_by_year = {
        2022: {"10601", "11763", "14863", "15501"},
        2023: {"10601", "11763"},
        2025: {"19200", "40858"},
        2026: {"19200", "40858", "41412"},
    }

    class Filings:
        years = (2022, 2023, 2024, 2025, 2026)
        known_registrations = frozenset({"19200", "40858", "41412"})

    spec = cf.DATASETS[0]
    check = cf._registrations_resolve(spec, measured, Filings())
    assert check.status == "passed", check.detail
    assert "0 of 3 filer registration numbers in 2025, 2026" in check.detail

    # A shifted column in the newest years still fails.
    measured.filer_numbers_by_year[2026] = {"Individual", "Retired", "Teacher"}
    measured.filer_numbers_by_year[2025] = {"Individual"}
    check = cf._registrations_resolve(spec, measured, Filings())
    assert check.status == "failed", check.detail
    assert "ceiling" in check.detail


def test_the_contributor_side_of_a_row_is_counted_and_never_checked(
    db, board, store
) -> None:
    """A contributor can be a person or a committee registered somewhere else, and
    65.3% of them are unknown to Minnesota's directory as a matter of course."""
    seed_filings_snapshot(db, reported={("19200", 2025): "2000.00"})
    report = run(db, board, store, dry_run=True)
    check = contributions_checks(report)[
        "registration_numbers_resolve_to_a_known_filer"
    ]
    assert check.status == "passed"
    assert "not checked" in check.detail


def test_the_split_against_each_filings_own_stated_subtotal_is_still_not_run(
    db, board, store
) -> None:
    """The half that catches our rows being SHORT, which needs the report documents.

    Recorded as not run with its reason and its issue, never as passed, because a
    shortfall in our rows lands in the derived non-itemized figure and reads as
    ordinary small-donor money.
    """
    seed_filings_snapshot(db, reported={("19200", 2025): "2000.00"})
    report = run(db, board, store, dry_run=True)
    check = contributions_checks(report)["reported_itemized_split_matches_ours"]
    assert check.status == "not_run"
    assert "#1433" in check.detail


def test_a_filer_year_the_check_could_not_compare_is_counted_not_hidden(
    db, board, store
) -> None:
    """Codex found the version that silently skipped these.

    A filer-year with a reported total and rows in the file, but no row inside the
    period that total covers, vanished from the comparison while the check reported
    "passed, 1 filer-year compared" — and the committee whose rows exceeded its total
    was the one that vanished. So every filer-year the check could not compare is
    counted and told apart by reason.
    """
    seed_filings_snapshot(
        db,
        reported={("19200", 2025): "2000.00", ("19004", 2025): "500.00"},
        # 19004 has expenditure rows in the fixture and no contribution rows at all,
        # which is the shape #1433 exists for: the filing may itemize money we lack.
        reported_through={("19200", 2025): date(2025, 12, 31)},
    )
    report = run(db, board, store, dry_run=True)
    check = contributions_checks(report)["reported_totals_reconcile"]
    assert check.status == "passed", check.detail
    assert "1 of 2 comparable filer-years compared" in check.detail
    assert "1 hold no itemized row of ours at all" in check.detail
    assert "#1433" in check.detail


def test_a_run_refuses_when_the_reported_figures_moved_while_it_downloaded(
    db, board, store
) -> None:
    """The hazard the release lock cannot see, and Codex's fourth finding.

    The 2 pipelines take different locks on purpose, so a filings run can publish new
    figures during the ~90 seconds a download run spends fetching. The comparison then
    still holds against the figures that were live when it ran, while the pair a reader
    is shown is these rows beside figures nothing has compared them to.
    """
    seed_filings_snapshot(db, reported={("19200", 2025): "2000.00"})
    stale_context = filings_pipeline.filings_context(db)
    assert stale_context is not None
    first = run(db, board, store)
    hashes = [
        outcome.measurements.record_set_hash
        for outcome in first.outcomes
        if outcome.measurements
    ]

    # A filings run publishes a newer set of figures in the gap between this run reading
    # the figures and this run publishing its rows.
    seed_filings_snapshot(db, reported={("19200", 2025): "2500.00"})

    # And this run is still holding the figures it read before that happened, which is
    # exactly what a real run holds: the context is read once, before the downloads.
    def stale(_db):
        return stale_context

    original = cf.filings_context
    cf.filings_context = stale
    try:
        with pytest.raises(cf.CampaignFinanceRefusal, match="no longer the live one"):
            cf.load_campaign_finance(
                db,
                store=store,
                landing_page=board.landing_page,
                log=lambda message: None,
                publish_hashes=hashes,
                waive=FIRST_IMPORT_WAIVERS,
                decision="test",
            )
    finally:
        cf.filings_context = original
    assert db.scalars(select(models.CampaignFinanceRelease)).all() == []


def test_a_published_release_records_which_figures_it_was_checked_against(
    db, board, store
) -> None:
    """So the pair is auditable rather than only guarded."""
    snapshot = seed_filings_snapshot(db, reported={("19200", 2025): "2000.00"})
    report = publish_first(db, board, store)
    release = db.get(models.CampaignFinanceRelease, report.release_id)
    assert release.filing_snapshot_id == snapshot.id


def test_a_published_set_says_what_it_has_not_been_compared_with(
    db, board, store
) -> None:
    """The line an operator reads at the end of a run.

    A released set that reads as fully checked is worse than one that says where it
    stops, so the remaining gap is named every time.
    """
    seed_filings_snapshot(db, reported={("19200", 2025): "2000.00"})
    report = publish_first(db, board, store)
    line = report.reconciliation_line()
    assert line.startswith("compared against Minnesota's own figures")
    assert "#1433" in line
    assert "SHORT" in line
    assert line in report.summary()


def test_a_published_snapshot_records_the_checks_it_passed(db, board, store) -> None:
    report = publish_first(db, board, store)
    release = db.get(models.CampaignFinanceRelease, report.release_id)
    snapshot = snapshot_of(db, release, Dataset.contributions)
    names = {
        check["name"]: check["status"] for check in snapshot.validation_json["checks"]
    }
    assert names["download_is_the_expected_file"] == "passed"
    assert names["parses_completely"] == "passed"
    assert names["previous_release_to_compare_against"] == "overridden"
    assert names["reported_totals_reconcile"] == "not_run"
    assert release.notes is not None and snapshot.record_set_hash in release.notes


def test_publication_measures_only_the_contribution_file(db, board, store) -> None:
    report = publish_first(db, board, store)
    release = db.get(models.CampaignFinanceRelease, report.release_id)
    gifts = snapshot_of(db, release, Dataset.contributions)
    assert (
        sum(group["records"] for group in gifts.contribution_type_totals)
        == gifts.row_count
    )
    assert (
        sum(
            Decimal(group["itemized_amount"])
            for group in gifts.contribution_type_totals
        )
        == gifts.amount_sum
    )
    assert (
        snapshot_of(db, release, Dataset.expenditures).contribution_type_totals is None
    )


def test_a_dry_run_writes_nothing(db, board, store) -> None:
    report = run(db, board, store, dry_run=True)
    assert report.dry_run
    assert not report.published
    assert db.scalars(select(models.CampaignFinanceSnapshot)).all() == []
    assert store.objects == {}


# --- What Codex found at max reasoning effort --------------------------------
#
# Each of the 4 below is a defect a review found in working, passing code, and
# each is written as the sequence that produces it rather than as a description of
# the fix, so a later rewrite has to keep the property and not just the wording.


def test_two_records_that_differ_only_in_where_a_control_character_falls() -> None:
    """A separator inside a field made 2 different records hash identically.

    Codex demonstrated it: joining the fields with one byte means ``["A\\x1fB", "C"]``
    and ``["A", "B\\x1fC"]`` produce the same bytes to hash, so a changed file would
    be found on file as unchanged and the change would be lost in silence. The parser
    rejects only NUL, so every other control character arrives here as ordinary text.
    Each field's own length is hashed first, which no rearrangement can fake.
    """
    left = cf._record_fingerprint(["A\x1fB", "C"])
    right = cf._record_fingerprint(["A", "B\x1fC"])
    assert left != right
    # And the ordinary property still holds: the same record hashes the same.
    assert cf._record_fingerprint(["A", "B"]) == cf._record_fingerprint(["A", "B"])


def test_identical_bytes_compress_identically_whatever_the_file_is_called(
    tmp_path,
) -> None:
    """``mtime=0`` alone was not enough, which is Codex's finding.

    ``gzip`` also writes the output file's own basename into the header, so the same
    input written to 2 differently-named files compressed to 2 different hashes.
    Measured here rather than argued. The compressed hash has to be a property of the
    download, never of a temporary path on the machine that happened to fetch it.
    """
    source = tmp_path / "same-input.csv"
    source.write_bytes(b"a,b,c\n" * 500)
    first, first_size = cf.gzip_to(str(source), str(tmp_path / "one.csv.gz"))
    second, second_size = cf.gzip_to(str(source), str(tmp_path / "two.csv.gz"))
    assert first == second
    assert first_size == second_size


def test_pruning_waits_for_the_lock_a_publish_holds(db, board, store) -> None:
    """Otherwise pruning deletes the rows of a set another import just published.

    Codex found the sequence, and it ends with the live release holding no rows at
    all: run A publishes and commits, releasing the lock; run A reads the pointer to
    decide what to keep; run B publishes a newer set; run A's next statement sees B's
    snapshots, which are absent from the list A already built, and deletes their rows.
    Each statement in a normal transaction gets a fresh view, so a keep-list built one
    statement earlier is already out of date.

    Proved by holding that lock from a second connection and showing pruning waits
    rather than proceeding on a stale read. A wait is the whole fix: it makes the
    pointer read below un-overtakeable.
    """
    publish_first(db, board, store)

    holder = get_session_factory()()
    try:
        holder.execute(
            text("SELECT pg_advisory_xact_lock(:key)"), {"key": cf.PUBLISH_LOCK_KEY}
        )
        db.commit()
        db.execute(text("SET LOCAL lock_timeout = '750ms'"))
        with pytest.raises(Exception) as blocked:
            cf.prune(db)
        assert "lock" in str(blocked.value).lower()
    finally:
        holder.rollback()
        holder.close()
        db.rollback()

    # With the lock free it runs, and takes nothing that is live.
    assert cf.prune(db) == (0, 0)


def test_publishing_rechecks_the_bands_against_the_release_it_finds_in_the_lock(
    db, board, store, monkeypatch
) -> None:
    """Being newer is not the same as having been compared.

    Codex's sequence: 2 runs both read a live release of 100 rows, the first publishes
    105 and passes the growth limit, and the second — which started later, so the age
    check waves it through — publishes its 100 rows, a 4.8% fall from what is now live
    against a limit of 0.5%. Its numbers were never compared with anything that was
    ever published.

    Simulated by pinning the *outer* validation to the release that was live when the
    run started while a newer one is really live, which is exactly the state 2
    overlapping runs produce. The re-check inside the lock is what refuses it.
    """
    first = publish_first(db, board, store)
    stale_baselines = cf.baseline_snapshots(db)

    # A second set whose total is 9.5% higher: inside the 10% growth limit, so it
    # publishes normally. Same row count, so only the money moves.
    raised = [row.replace(",500.0000,", ",1175.0000,") for row in CONTRIBUTION_ROWS]
    assert raised != CONTRIBUTION_ROWS
    board.set_rows(Dataset.contributions, raised)
    second = run(db, board, store)
    assert second.published, second.summary()
    assert second.release_id != first.release_id

    # Now a set carrying the first release's money again, with one donor's name spelled
    # differently so it is genuinely a new set rather than the unchanged one. Against
    # the release this run thinks is live every band passes; against the release that
    # really is live its total is 9% lower, and the limit is 1%.
    board.set_rows(
        Dataset.contributions,
        [row.replace("Smith", "Smyth") for row in CONTRIBUTION_ROWS],
    )
    monkeypatch.setattr(cf, "baseline_snapshots", lambda _db: stale_baselines)
    with pytest.raises(cf.CampaignFinanceRefusal) as refusal:
        run(db, board, store)
    message = str(refusal.value)
    assert "amount_sum_within_band" in message
    assert "another import published in between" in message
    assert live(db).id == second.release_id, "the newer set must stay live"


def test_measurements_record_what_the_checks_compare(db, board, store) -> None:
    """Kept on the snapshot rather than recomputed from rows.

    That is what lets a superseded set's rows be pruned without losing the ability
    to check the next download.
    """
    report = publish_first(db, board, store)
    release = db.get(models.CampaignFinanceRelease, report.release_id)
    snapshot = snapshot_of(db, release, Dataset.contributions)
    assert snapshot.row_count == len(CONTRIBUTION_ROWS)
    assert snapshot.distinct_row_count == len(CONTRIBUTION_ROWS) - 1
    assert snapshot.negative_amount_sum == Decimal("-40.0000")
    assert snapshot.rows_by_year == {"2025": len(CONTRIBUTION_ROWS)}
    assert snapshot.distinct_filer_count == 2
    assert snapshot.column_names == [
        column.source for column in cf.SPEC_BY_DATASET[Dataset.contributions].columns
    ]
    assert snapshot.blank_counts_by_column["Contrib Reg Num"] == len(CONTRIBUTION_ROWS)
    # Added up by hand from the fixture above, on purpose: a total computed by
    # re-parsing the fixture would only prove the parser agrees with itself.
    # 250 + 30 + 30 + 1234.5678 + 6.49 + 15 + 500 + 75 + 5000 - 40.
    assert snapshot.amount_sum == Decimal("7101.0578")


# --- The 3-bin table behind a failed row-loss check (D2, #2344) ----------------
#
# The repeated-row truncation, same-date/amount collision, changed payment type, and
# concentrated small-committee loss tests demonstrate that the diagnostic categories
# do not prove safety. Cases exceeding the existing net year-loss threshold remain
# blocked unless covered by an exact reviewed exception. Separate cases below document
# below-threshold and offsetting-loss limits without claiming the unchanged safeguard
# catches them. The table sorts the vanished rows for a person to read; it changes no
# verdict.


def _spending_row(
    committee: str,
    vendor: str,
    amount: str,
    day: str,
    *,
    kind: str = "Campaign Expenditure",
) -> str:
    return (
        f'{committee},"Committee {committee}",PCC,,"{vendor}",Rochester,MN,55902,'
        f'{amount},.0000,{day},"Printing",2024,"{kind}",,No,,'
    )


def _big_committee_2024(count: int = 40) -> list[str]:
    return [
        _spending_row(
            "19004", f"Vendor {index:03d}", f"{100 + index}.0000", "2024-06-01"
        )
        for index in range(count)
    ]


def _small_committee_2024(count: int = 30) -> list[str]:
    return [
        _spending_row("20010", f"Shop {index:03d}", f"{50 + index}.0000", "2024-09-15")
        for index in range(count)
    ]


def _row_loss_check(report: cf.LoadReport) -> cf.Check:
    spending = next(
        outcome
        for outcome in report.outcomes
        if outcome.spec.dataset is Dataset.expenditures
    )
    return next(
        check
        for check in spending.checks
        if check.name == "no_published_year_lost_rows"
    )


def _publish_2024(db, board, store, rows: list[str]) -> cf.LoadReport:
    board.set_rows(Dataset.expenditures, rows)
    return publish_first(db, board, store)


def test_a_truncated_export_with_repeated_rows_still_blocks_and_the_table_says_why(
    db, board, store
) -> None:
    """30 exact copies vanish from a year of 60 rows: the loss is over the limit, so it
    blocks, and every vanished row lands in "fewer identical copies"."""
    distinct = _big_committee_2024(30)
    _publish_2024(db, board, store, distinct * 2)

    board.set_rows(Dataset.expenditures, distinct)
    report = run(db, board, store)

    assert report.refusal is not None and Dataset.expenditures in [
        outcome.spec.dataset for outcome in report.quarantined
    ]
    check = _row_loss_check(report)
    assert check.status == "failed"
    assert "2024 fell from 60 rows to 30" in check.detail
    assert check.investigation is not None
    assert (
        "30 fewer identical copies, 0 possible replacements, 0 unmatched ($0.00)"
        in (check.investigation)
    )
    assert "Investigation aid only" in check.investigation
    # Printed for the operator and stored with the quarantined snapshot.
    assert "fewer identical copies" in report.summary()
    quarantined = next(
        outcome
        for outcome in report.quarantined
        if outcome.spec.dataset is Dataset.expenditures
    )
    snapshot = db.get(models.CampaignFinanceSnapshot, quarantined.snapshot_id)
    assert snapshot.status == SnapshotStatus.quarantined
    stored = next(
        one
        for one in snapshot.validation_json["checks"]
        if one["name"] == "no_published_year_lost_rows"
    )
    assert "30 fewer identical copies" in stored["investigation"]


def test_a_same_date_same_amount_collision_pairs_one_to_one_and_still_blocks(
    db, board, store
) -> None:
    """30 pairs of published rows share a committee, day and amount, and 1 added row
    could be claimed by either. Pairing is one-to-one, so each added row explains 1
    vanished row and the other 30 stay unmatched. The year halves, so it blocks."""
    pairs = []
    for index in range(30):
        pairs.append(
            _spending_row(
                "19004", f"Vendor A {index:03d}", f"{100 + index}.0000", "2024-06-01"
            )
        )
        pairs.append(
            _spending_row(
                "19004", f"Vendor B {index:03d}", f"{100 + index}.0000", "2024-06-01"
            )
        )
    _publish_2024(db, board, store, pairs)

    merged = [
        _spending_row(
            "19004", f"Vendor C {index:03d}", f"{100 + index}.0000", "2024-06-01"
        )
        for index in range(30)
    ]
    board.set_rows(Dataset.expenditures, merged)
    report = run(db, board, store)

    assert report.refusal is not None and Dataset.expenditures in [
        outcome.spec.dataset for outcome in report.quarantined
    ]
    check = _row_loss_check(report)
    assert check.status == "failed"
    assert "2024 fell from 60 rows to 30" in check.detail
    assert "0 fewer identical copies, 30 possible replacements, 30 unmatched" in (
        check.investigation or ""
    )


def test_a_changed_payment_type_is_a_changed_row_and_still_blocks(
    db, board, store
) -> None:
    """All 18 fields count. 30 rows published twice come back once each with a changed
    Type label: not one is an identical copy of what was published, so none reads as
    "fewer identical copies". Each is a possible replacement, its twin is unmatched,
    the year halves, and it blocks."""
    distinct = _big_committee_2024(30)
    _publish_2024(db, board, store, distinct * 2)

    retyped = [
        _spending_row(
            "19004",
            f"Vendor {index:03d}",
            f"{100 + index}.0000",
            "2024-06-01",
            kind="General Expenditure",
        )
        for index in range(30)
    ]
    board.set_rows(Dataset.expenditures, retyped)
    report = run(db, board, store)

    assert report.refusal is not None and Dataset.expenditures in [
        outcome.spec.dataset for outcome in report.quarantined
    ]
    check = _row_loss_check(report)
    assert check.status == "failed"
    assert "0 fewer identical copies, 30 possible replacements, 30 unmatched" in (
        check.investigation or ""
    )


def test_a_loss_concentrated_in_one_small_committee_is_unmatched_and_still_blocks(
    db, board, store
) -> None:
    """A small committee's 30 rows vanish with nothing in their place. They are
    unmatched, their dollars are summed, the committee is named, and it blocks."""
    big, small = _big_committee_2024(40), _small_committee_2024(30)
    _publish_2024(db, board, store, big + small)

    board.set_rows(Dataset.expenditures, big)
    report = run(db, board, store)

    assert report.refusal is not None and Dataset.expenditures in [
        outcome.spec.dataset for outcome in report.quarantined
    ]
    check = _row_loss_check(report)
    assert check.status == "failed"
    table = check.investigation or ""
    assert "0 fewer identical copies, 0 possible replacements, 30 unmatched" in table
    # 50 + 51 + … + 79
    assert "($1,935.00)" in table
    assert "committees with unmatched rows (1): 20010" in table


def test_publishing_over_a_row_loss_by_naming_the_hashes_records_what_was_waived(
    db, board, store
) -> None:
    """The exception is named in the release notes: the hashes, then every waived check
    with its detail, then the table marked as an aid and never a reason."""
    big, small = _big_committee_2024(40), _small_committee_2024(30)
    _publish_2024(db, board, store, big + small)
    board.set_rows(Dataset.expenditures, big)
    blocked = run(db, board, store)
    assert blocked.refusal is not None

    hashes = [
        outcome.measurements.record_set_hash
        for outcome in blocked.outcomes
        if outcome.measurements
    ]
    waivers = failed_comparison_waivers(blocked)
    assert "expenditures/no_published_year_lost_rows:2024" in waivers
    published = run(
        db,
        board,
        store,
        publish_hashes=hashes,
        waive=waivers,
        decision="test: https://github.com/alethical-org/alethical/issues/2344#example",
    )
    assert published.published, published.summary()
    release = db.get(models.CampaignFinanceRelease, published.release_id)
    assert release.notes is not None
    assert "waivers named: " in release.notes
    assert "operator's decision: test: https://github.com" in release.notes
    assert "compared against release " in release.notes
    assert "candidate expenditures: records " in release.notes
    assert (
        "waived expenditures/no_published_year_lost_rows: 2024 fell from 70 rows to 40"
        in (release.notes)
    )
    assert "waived expenditures/row_count_within_band" in release.notes
    assert "investigation aid only, never a reason to publish" in release.notes
    assert "committees with unmatched rows (1): 20010" in release.notes


def test_an_automatic_publish_records_who_published_it_and_a_true_pass_sentence(
    db, board, store
) -> None:
    """A release published with no hash named still says who published it and what it
    was compared against, and a passed comparison never carries a failure sentence
    (#2363)."""
    first = publish_first(db, board, store)
    rows = list(CONTRIBUTION_ROWS)
    rows[0] = rows[0].replace("Retired", "Teacher")
    board.set_rows(Dataset.contributions, rows)
    second = run(db, board, store)
    assert second.published
    release = db.get(models.CampaignFinanceRelease, second.release_id)
    assert release.notes is not None
    assert release.notes.startswith("published with no hash named")
    assert f"compared against release {first.release_id}" in release.notes
    assert "candidate contributions: records " in release.notes
    assert "waivers named" not in release.notes
    for outcome in second.outcomes:
        previous = next(
            check
            for check in outcome.checks
            if check.name == "previous_release_to_compare_against"
        )
        assert previous.status == "passed"
        assert "nothing to compare against" not in previous.detail


def test_a_loss_under_the_threshold_publishes_and_the_table_is_not_computed(
    db, board, store
) -> None:
    """A documented limit, not a safeguard: 20 rows vanishing from a year of 60 is
    under the larger of 25 rows or 1%, so nothing blocks and no table is drawn. The
    rows are unexplained all the same."""
    rows = _big_committee_2024(60)
    _publish_2024(db, board, store, rows)
    board.set_rows(Dataset.expenditures, rows[20:])
    report = run(db, board, store)
    check = _row_loss_check(report)
    assert check.status == "passed"
    assert check.investigation is None


def test_an_offsetting_loss_keeps_the_count_and_passes_the_year_check(
    db, board, store
) -> None:
    """A documented limit: 30 rows vanish and 30 unrelated rows arrive, so the year's
    count is unchanged and the year check cannot see the swap. Only the whole-file
    bands (amount, repeat share) can, and only when the swap moves them."""
    rows = _big_committee_2024(60)
    _publish_2024(db, board, store, rows)
    swapped = [
        _spending_row(
            "19004", f"Other {index:03d}", f"{100 + index}.0000", "2024-06-02"
        )
        for index in range(30)
    ]
    board.set_rows(Dataset.expenditures, swapped + rows[30:])
    report = run(db, board, store)
    assert _row_loss_check(report).status == "passed"


# --- Named waivers: exact check, exact year, exact committee-year -----------------


def test_a_waiver_for_the_wrong_year_does_not_waive_a_row_loss(
    db, board, store
) -> None:
    """Naming the hashes says which files were reviewed; the waiver says which
    failure. A 2024 loss waived as 2025 still blocks, and the detail says what is
    not waived, so the operator sees exactly what to review."""
    big, small = _big_committee_2024(40), _small_committee_2024(30)
    _publish_2024(db, board, store, big + small)
    board.set_rows(Dataset.expenditures, big)
    blocked = run(db, board, store)
    hashes = [
        o.measurements.record_set_hash for o in blocked.outcomes if o.measurements
    ]
    waivers = [
        key.replace(":2024", ":2025") if key.endswith(":2024") else key
        for key in failed_comparison_waivers(blocked)
    ]
    still = run(db, board, store, publish_hashes=hashes, waive=waivers, decision="t")
    assert Dataset.expenditures in [
        outcome.spec.dataset for outcome in still.quarantined
    ]
    check = _row_loss_check(still)
    assert check.status == "failed"
    assert "Not waived: expenditures/no_published_year_lost_rows:2024" in check.detail


def test_a_waiver_never_covers_a_check_it_does_not_name(db, board, store) -> None:
    """Waiving the row loss alone leaves the row-count band failed, so the set stays
    quarantined: nothing outside the named list is ever waived."""
    big, small = _big_committee_2024(40), _small_committee_2024(30)
    _publish_2024(db, board, store, big + small)
    board.set_rows(Dataset.expenditures, big)
    blocked = run(db, board, store)
    hashes = [
        o.measurements.record_set_hash for o in blocked.outcomes if o.measurements
    ]
    only_loss = run(
        db,
        board,
        store,
        publish_hashes=hashes,
        waive=["expenditures/no_published_year_lost_rows:2024"],
        decision="t",
    )
    assert Dataset.expenditures in [
        outcome.spec.dataset for outcome in only_loss.quarantined
    ]
    names = {check.name for o in only_loss.quarantined for check in o.blocked}
    assert "row_count_within_band" in names
    assert "no_published_year_lost_rows" not in names


def test_a_reconciliation_waiver_names_every_committee_year_or_none_are_waived(
    db, board, store
) -> None:
    seed_filings_snapshot(db, reported={("19200", 2025): "1500.00"})
    first = run(db, board, store)
    hashes = [o.measurements.record_set_hash for o in first.outcomes if o.measurements]
    wrong = run(
        db,
        board,
        store,
        publish_hashes=hashes,
        waive=[
            *FIRST_IMPORT_WAIVERS,
            "contributions/reported_totals_reconcile:19200/2024",
        ],
        decision="t",
    )
    assert not wrong.published
    check = contributions_checks(wrong)["reported_totals_reconcile"]
    assert check.status == "failed"
    assert (
        "Not waived: contributions/reported_totals_reconcile:19200/2025" in check.detail
    )


def test_naming_hashes_without_a_decision_is_refused_before_any_download(
    db, board, store
) -> None:
    with pytest.raises(cf.CampaignFinanceRefusal, match="--decision"):
        cf.load_campaign_finance(
            db,
            store=store,
            landing_page=board.landing_page,
            log=lambda message: None,
            publish_hashes=["a", "b", "c"],
        )
    assert board.requests_seen == [] if hasattr(board, "requests_seen") else True


def test_a_malformed_waiver_key_is_refused() -> None:
    with pytest.raises(cf.CampaignFinanceRefusal, match="not dataset/check"):
        cf.parse_waivers(["no_published_year_lost_rows"])
    assert cf.parse_waivers(["expenditures/no_published_year_lost_rows:2024", " "]) == {
        "expenditures/no_published_year_lost_rows:2024"
    }


def test_waivers_cover_only_when_every_qualifier_is_named() -> None:
    waivers = cf.Waivers(
        keys=frozenset({"expenditures/no_published_year_lost_rows:2024"})
    )
    assert (
        waivers.uncovered("expenditures", "no_published_year_lost_rows", ["2024"])
        is None
    )
    assert waivers.uncovered(
        "expenditures", "no_published_year_lost_rows", ["2024", "2025"]
    ) == ["expenditures/no_published_year_lost_rows:2025"]
    assert waivers.uncovered("expenditures", "row_count_within_band") == [
        "expenditures/row_count_within_band"
    ]
    assert (
        cf.Waivers(keys=frozenset({"expenditures/row_count_within_band"})).uncovered(
            "expenditures", "row_count_within_band"
        )
        is None
    )


def test_the_callers_last_word_before_publish_can_refuse_and_nothing_goes_live(
    db, board, store
) -> None:
    """The daily refresh's fail-closed lease gate (D3, #2344), at the loader.

    Asked right before the pointer moves, after every check has passed and the
    comparison checks have been waived by the operator's hashes, so nothing earlier
    can have stopped the run. A sentence back quarantines the set with that sentence;
    ``None`` back publishes it.
    """
    first = run(db, board, store)
    assert first.refusal is not None
    hashes = [
        outcome.measurements.record_set_hash
        for outcome in first.outcomes
        if outcome.measurements
    ]
    asked: list[int] = []

    def refuse() -> str:
        asked.append(1)
        return "the run-wide lease is held by another run, not by this run"

    refused = run(
        db,
        board,
        store,
        publish_hashes=hashes,
        waive=FIRST_IMPORT_WAIVERS,
        decision="test",
        before_publish=refuse,
    )
    assert asked == [1]
    assert not refused.published
    assert refused.refusal is not None and refused.refusal.startswith(
        "not published: the run-wide lease is held by another run"
    )
    assert cf.live_release(db) is None
    for outcome in refused.outcomes:
        assert [check.name for check in outcome.blocked] == ["caller_allows_publish"]
        snapshot = db.get(models.CampaignFinanceSnapshot, outcome.snapshot_id)
        assert snapshot.status == models.CampaignFinanceSnapshotStatus.quarantined
        assert "not by this run" in snapshot.error_text

    published = run(
        db,
        board,
        store,
        publish_hashes=hashes,
        waive=FIRST_IMPORT_WAIVERS,
        decision="test",
        before_publish=lambda: None,
    )
    assert published.published, published.summary()
    assert cf.live_release(db).id == published.release_id


@pytest.mark.parametrize("delta", [Decimal("0.01"), Decimal("-0.01")])
def test_changed_itemized_amount_cannot_reuse_a_previous_reconcile_waiver(
    db, board, store, delta
) -> None:
    """A ruling covers both figures, even when only our payment sum moves a cent."""
    seed_filings_snapshot(db, reported={("19200", 2025): "1500.00"})
    published = publish_first(
        db, board, store, waive=["contributions/reported_totals_reconcile:19200/2025"]
    )
    previous = contributions_checks(published)["reported_totals_reconcile"]
    old_pair = previous.figures["19200:2025"]
    rows = list(CONTRIBUTION_ROWS)
    rows[0] = rows[0].replace("250.0000", f"{Decimal('250.0000') + delta:.4f}")
    board.set_rows(Dataset.contributions, rows)

    changed = run(db, board, store)

    check = contributions_checks(changed)["reported_totals_reconcile"]
    new_pair = check.figures["19200:2025"]
    assert check.status == "failed", check.detail
    assert check.blocks_publication
    assert Dataset.contributions in [
        outcome.spec.dataset for outcome in changed.quarantined
    ]
    assert (
        cf.live_release(db).contributions_snapshot_id
        == db.get(
            models.CampaignFinanceRelease, published.release_id
        ).contributions_snapshot_id
    )
    assert new_pair["reported"] == old_pair["reported"] == "1500.00"
    assert Decimal(new_pair["ours"]) == Decimal(old_pair["ours"]) + delta
    assert f"then {old_pair['ours']} against 1500.00" in check.detail
    assert f"now {new_pair['ours']} against 1500.00" in check.detail


def test_a_reconcile_committee_year_waived_on_the_published_release_is_carried_not_failed(
    db, board, store
) -> None:
    """The daily job's first run quarantined on the 6 committee-years a person had
    waived the night before. A pair already waived on the live release, split already
    withheld, is carried forward; only a new pair fails and needs its own waiver."""
    seed_filings_snapshot(db, reported={("19200", 2025): "1500.00"})
    published = publish_first(
        db, board, store, waive=["contributions/reported_totals_reconcile:19200/2025"]
    )
    assert contributions_checks(published)["reported_totals_reconcile"].status == (
        "overridden"
    )

    # The same disagreement on the next download: carried, reported, not blocking,
    # and still recorded so the split stays withheld.
    rows = list(CONTRIBUTION_ROWS)
    # One employer field changes, so the records hash differently and the row count,
    # amount sum and repeat share all stay inside their bands.
    rows[0] = rows[0].replace("Retired", "Teacher")
    board.set_rows(Dataset.contributions, rows)
    again = run(db, board, store)
    check = contributions_checks(again)["reported_totals_reconcile"]
    assert check.status == "reported", check.detail
    assert check.filer_years == ("19200:2025",)
    assert "already waived on the published release" in check.detail
    assert not check.blocks_publication
    assert again.published, again.summary()
    release = db.get(models.CampaignFinanceRelease, again.release_id)
    snapshot = snapshot_of(db, release, Dataset.contributions)
    recorded = {c["name"]: c for c in snapshot.validation_json["checks"]}
    assert recorded["reported_totals_reconcile"]["filer_years"] == ["19200:2025"]
    # The 2 figures the person ruled on ride with the pair, to the cent.
    figures = recorded["reported_totals_reconcile"]["figures"]
    assert figures["19200:2025"]["reported"] == "1500.00"
    ours_then = figures["19200:2025"]["ours"]
    assert Decimal(ours_then) > Decimal("1500.00")

    # The filer's own figure moves (a new report) while our rows still exceed it: the
    # same committee-year is a NEW disagreement, not a carried one, and blocks.
    seed_filings_snapshot(db, reported={("19200", 2025): "1400.00"})
    rows.append(
        '40858,"Libertarian Party of Minnesota",PTU,,20.0000,2025-04-06,2025,'
        '"Roe, Jane",,Individual,Contribution,No,,55102,'
    )
    board.set_rows(Dataset.contributions, rows)
    moved = run(db, board, store)
    check = contributions_checks(moved)["reported_totals_reconcile"]
    assert check.status == "failed", check.detail
    assert check.filer_years == ("19200:2025",)
    assert "waived on the published release against different figures" in check.detail
    assert f"then {ours_then} against 1500.00" in check.detail
    assert f"now {ours_then} against 1400.00" in check.detail
    assert Dataset.contributions in [
        outcome.spec.dataset for outcome in moved.quarantined
    ]
    seed_filings_snapshot(db, reported={("19200", 2025): "1500.00"})

    # A release that recorded the pair without its figures says nothing about what was
    # waived, so the pair is treated as new and blocks until a person names it again.
    checks = list(snapshot.validation_json["checks"])
    for entry in checks:
        if entry["name"] == "reported_totals_reconcile":
            entry.pop("figures")
    accepted_release = live(db)
    manifest = copy.deepcopy(accepted_release.file_manifest)
    manifest["contributions"]["checks"] = copy.deepcopy(checks)
    accepted_release.file_manifest = manifest
    db.commit()
    rows.append(
        '40858,"Libertarian Party of Minnesota",PTU,,30.0000,2025-04-07,2025,'
        '"Poe, Jane",,Individual,Contribution,No,,55102,'
    )
    board.set_rows(Dataset.contributions, rows)
    unrecorded = run(db, board, store)
    check = contributions_checks(unrecorded)["reported_totals_reconcile"]
    assert check.status == "failed", check.detail
    assert "waived with no figures recorded" in check.detail
    assert Dataset.contributions in [
        outcome.spec.dataset for outcome in unrecorded.quarantined
    ]
    for entry in checks:
        if entry["name"] == "reported_totals_reconcile":
            entry["figures"] = figures
    manifest = copy.deepcopy(live(db).file_manifest)
    manifest["contributions"]["checks"] = copy.deepcopy(checks)
    live(db).file_manifest = manifest
    db.commit()

    # A NEW committee-year over its reported figure still fails, naming only the new
    # one as needing a waiver; waiving that one publishes and records both.
    seed_filings_snapshot(
        db, reported={("19200", 2025): "1500.00", ("40858", 2025): "100.00"}
    )
    rows[0] = rows[0].replace("Teacher", "Nurse")  # a changed file, not a no-op run
    board.set_rows(Dataset.contributions, rows)
    blocked = run(db, board, store)
    check = contributions_checks(blocked)["reported_totals_reconcile"]
    assert check.status == "failed"
    assert check.filer_years == ("40858:2025",)
    assert "1 were already waived on the published release" in check.detail
    assert "1 are new and need a named waiver: 40858:2025" in check.detail
    hashes = [
        o.measurements.record_set_hash for o in blocked.outcomes if o.measurements
    ]
    waived = run(
        db,
        board,
        store,
        publish_hashes=hashes,
        waive=[
            *[k for k in failed_comparison_waivers(blocked) if "reconcile" not in k],
            "contributions/reported_totals_reconcile:40858/2025",
        ],
        decision="test",
    )
    assert waived.published, waived.summary()
    check = contributions_checks(waived)["reported_totals_reconcile"]
    assert check.status == "overridden"
    assert set(check.filer_years) == {"40858:2025", "19200:2025"}


def test_publication_crash_before_pruning_keeps_retry_work(
    db, board, store, monkeypatch
):
    from alethical.pipeline import campaign_finance_refresh as refresh
    from alethical.pipeline.campaign_finance_recheck import RecheckReport, CheckOutcome

    publish_first(db, board, store)
    refresh.state_update(
        db, delete_keys=[refresh.CLEARING_PENDING_KEY, refresh.RECHECK_PENDING_KEY]
    )
    rows = list(CONTRIBUTION_ROWS)
    rows[0] = rows[0].replace("Retired", "Teacher")
    board.set_rows(Dataset.contributions, rows)
    original_prune = cf.prune

    def interrupted(*args, **kwargs):
        raise RuntimeError("stopped immediately after publish commit")

    monkeypatch.setattr(cf, "prune", interrupted)
    with pytest.raises(RuntimeError, match="immediately after publish commit"):
        run(db, board, store)
    db.rollback()
    live = refresh.live_versions(db)
    assert (
        refresh.state_get(db, refresh.RECHECK_PENDING_KEY)["payments_release_id"]
        == live.payments_release_id
    )
    assert refresh.state_get(db, refresh.CLEARING_PENDING_KEY)
    monkeypatch.setattr(cf, "prune", original_prune)
    accepted_ids = tuple(
        getattr(cf.live_release(db), column)
        for column in cf.RELEASE_SNAPSHOT_COLUMN.values()
    )
    before_rows = tuple(
        db.execute(
            text(f"SELECT count(*) FROM {table} WHERE snapshot_id = :snapshot"),
            {"snapshot": snapshot},
        ).scalar_one()
        for table, snapshot in zip(CF_TABLES[:3], accepted_ids)
    )
    owed = refresh.state_get(db, refresh.RECHECK_PENDING_KEY)
    again = run(db, board, store)
    # An identical complete reread renews only the copy date: it publishes, owes no
    # new check, and keeps the original check owed by the interrupted publication.
    assert again.published and not again.requires_recheck
    assert (
        tuple(
            getattr(cf.live_release(db), column)
            for column in cf.RELEASE_SNAPSHOT_COLUMN.values()
        )
        == accepted_ids
    )
    assert (
        tuple(
            db.execute(
                text(f"SELECT count(*) FROM {table} WHERE snapshot_id = :snapshot"),
                {"snapshot": snapshot},
            ).scalar_one()
            for table, snapshot in zip(CF_TABLES[:3], accepted_ids)
        )
        == before_rows
    )
    kept = refresh.state_get(db, refresh.RECHECK_PENDING_KEY)
    assert kept["payments_release_id"] == refresh.live_versions(db).payments_release_id
    assert kept["pending_files"] == owed["pending_files"]
    assert kept["after"] == owed["after"]
    for dataset, owed_file in owed["payment_files"].items():
        # Same exact file and checks; only the renewed copy's receipt and dates move.
        assert kept["payment_files"][dataset]["snapshot_id"] == owed_file["snapshot_id"]
        assert kept["payment_files"][dataset]["checks"] == owed_file["checks"]
    clears, checks = [], []

    def recheck(*args, **kwargs):
        checks.append(True)
        return RecheckReport(
            years=refresh.recheck_years(),
            outcomes=[
                CheckOutcome(name="money in", verdicts=1),
                CheckOutcome(name="money out", verdicts=1),
            ],
        )

    result = refresh.finish_manual_publication(
        db,
        refresh.when_a_money_download_release_lands(),
        published=False,
        clear=lambda clearing, **kw: clears.append(clearing.event),
        recheck=recheck,
    )
    assert result.ok and checks == [True] and clears
    assert refresh.state_get(db, refresh.RECHECK_PENDING_KEY) is None
    assert refresh.state_get(db, refresh.CLEARING_PENDING_KEY) is None


def test_publishing_writes_the_graph_summary_and_pruning_removes_it(
    db, board, store
) -> None:
    """The Alethical.AI graph's groups are written with the rows and go with them.

    Written inside the publish transaction, so the live pointer never names a
    snapshot without its summary; counted against the raw rows the graph reads,
    so a row the graph leaves out (the Miscellaneous receipt) is left out here
    too and 2 identical payments count as 2.
    """
    from alethical.pipeline import campaign_finance_graph_summary as graph_summary

    first = publish_first(db, board, store)
    release = db.get(models.CampaignFinanceRelease, first.release_id)
    generation_1 = snapshot_of(db, release, Dataset.contributions)
    for spec in cf.DATASETS:
        snapshot = snapshot_of(db, release, spec.dataset)
        summary_rows = db.scalars(
            select(models.CampaignFinanceGraphMoneySummary).where(
                models.CampaignFinanceGraphMoneySummary.snapshot_id == snapshot.id
            )
        ).all()
        assert summary_rows, f"{spec.key}: no summary was written at publish"
        inputs = graph_summary.GRAPH_INPUTS[spec.dataset]
        eligible = db.scalar(
            select(func.count())
            .select_from(spec.table)
            .where(spec.table.snapshot_id == snapshot.id, *inputs.eligible())
        )
        assert sum(row.record_count for row in summary_rows) == eligible
    gifts = {
        row.printed_name: row
        for row in db.scalars(
            select(models.CampaignFinanceGraphMoneySummary).where(
                models.CampaignFinanceGraphMoneySummary.snapshot_id == generation_1.id
            )
        )
    }
    assert "Olson, Rick" not in gifts, "a Miscellaneous receipt is not a contribution"
    assert (
        gifts["Wivoda, Zachary"].record_count,
        gifts["Wivoda, Zachary"].amount_sum,
    ) == (
        2,
        Decimal("60"),
    )
    assert gifts["Refund, Ray"].amount_sum == Decimal("-40")

    board.set_rows(
        Dataset.contributions,
        [row.replace("Retired", "Nurse") for row in CONTRIBUTION_ROWS],
    )
    run(db, board, store)
    board.set_rows(
        Dataset.contributions,
        [row.replace("Retired", "Baker") for row in CONTRIBUTION_ROWS],
    )
    third = run(db, board, store)
    assert third.published and third.pruned_snapshots == 1
    db.expire_all()
    assert generation_1.status == SnapshotStatus.pruned
    assert (
        db.scalar(
            select(func.count())
            .select_from(models.CampaignFinanceGraphMoneySummary)
            .where(
                models.CampaignFinanceGraphMoneySummary.snapshot_id == generation_1.id
            )
        )
        == 0
    )
    live_now = live(db)
    assert graph_summary.held(
        db,
        [getattr(live_now, column) for column in cf.RELEASE_SNAPSHOT_COLUMN.values()],
    ) == {getattr(live_now, column) for column in cf.RELEASE_SNAPSHOT_COLUMN.values()}


def test_rolling_back_writes_any_graph_summary_the_restored_release_lacks(
    db, board, store
) -> None:
    """A restored release's files get their summary before the pointer moves back.

    A release published before the summary existed, or whose summary was cleared,
    still answers through the raw rows; rollback writes the missing summary in the
    same transaction that restores the pointer, so the graph reads it at once.
    """
    from alethical.pipeline import campaign_finance_graph_summary as graph_summary

    summary = models.CampaignFinanceGraphMoneySummary
    first = publish_first(db, board, store)
    release = db.get(models.CampaignFinanceRelease, first.release_id)
    slots = {
        spec.dataset: getattr(release, cf.RELEASE_SNAPSHOT_COLUMN[spec.dataset])
        for spec in cf.DATASETS
    }
    before = {
        snapshot_id: db.scalar(
            select(func.count())
            .select_from(summary)
            .where(summary.snapshot_id == snapshot_id)
        )
        for snapshot_id in slots.values()
    }
    board.set_rows(
        Dataset.contributions,
        [row.replace("250.0000", "251.0000") for row in CONTRIBUTION_ROWS],
    )
    assert run(db, board, store).published
    db.execute(
        summary.__table__.delete().where(
            summary.snapshot_id == slots[Dataset.contributions]
        )
    )
    db.commit()
    assert slots[Dataset.contributions] not in graph_summary.held(db, slots.values())

    cf.rollback_release(db, first.release_id)
    db.expire_all()
    assert live(db).id == first.release_id
    assert graph_summary.held(db, slots.values()) == set(slots.values())
    for snapshot_id, count in before.items():
        assert (
            db.scalar(
                select(func.count())
                .select_from(summary)
                .where(summary.snapshot_id == snapshot_id)
            )
            == count
        )


def test_publishing_writes_the_name_summary_and_pruning_and_rollback_keep_it(
    db, board, store
) -> None:
    """The identity queue's per-name totals are written, removed and restored with
    the rows they total, each (file, kind) with its completion marker."""
    from alethical.pipeline import campaign_finance_name_summary as name_summary

    summary = models.CampaignFinanceIdentityNameSummary
    first = publish_first(db, board, store)
    release = db.get(models.CampaignFinanceRelease, first.release_id)
    generation_1 = snapshot_of(db, release, Dataset.contributions)
    for spec in cf.DATASETS:
        snapshot = snapshot_of(db, release, spec.dataset)
        assert name_summary.held(db, spec.dataset, [snapshot.id]) == {snapshot.id}
        for kind in name_summary.kinds_for(spec.dataset):
            names = name_summary.NAME_KINDS[kind]
            distinct = db.scalar(
                select(func.count(func.distinct(names.name))).where(
                    *name_summary.named(kind, snapshot.id)
                )
            )
            rows = db.scalars(
                select(summary).where(
                    summary.snapshot_id == snapshot.id, summary.record_kind == kind
                )
            ).all()
            assert len(rows) == distinct, f"{kind}: 1 row per exact printed name"
            assert sum(row.records for row in rows) == db.scalar(
                select(func.count())
                .select_from(spec.table)
                .where(*name_summary.named(kind, snapshot.id))
            )
    totals = {
        row.name: row
        for row in db.scalars(
            select(summary).where(
                summary.snapshot_id == generation_1.id,
                summary.record_kind == "donor_name",
            )
        )
    }
    assert totals["Refund, Ray"].amount == Decimal("-40")

    board.set_rows(
        Dataset.contributions,
        [row.replace("Retired", "Nurse") for row in CONTRIBUTION_ROWS],
    )
    run(db, board, store)
    board.set_rows(
        Dataset.contributions,
        [row.replace("Retired", "Baker") for row in CONTRIBUTION_ROWS],
    )
    third = run(db, board, store)
    assert third.published and third.pruned_snapshots == 1
    db.expire_all()
    assert generation_1.status == SnapshotStatus.pruned
    assert not name_summary.complete(
        db, [(generation_1.id, kind) for kind in ("donor_name", "employer_name")]
    )
    assert (
        db.scalar(
            select(func.count())
            .select_from(summary)
            .where(summary.snapshot_id == generation_1.id)
        )
        == 0
    )

    # A restored release whose totals were cleared gets them back before the
    # pointer moves.
    second_release = live(db)
    slots = {
        spec.dataset: getattr(second_release, cf.RELEASE_SNAPSHOT_COLUMN[spec.dataset])
        for spec in cf.DATASETS
    }
    board.set_rows(
        Dataset.expenditures,
        [
            row.replace("Parade and Event Fees", "Event Fees")
            for row in EXPENDITURE_ROWS
        ],
    )
    assert run(db, board, store).published
    name_summary.remove(db, slots[Dataset.contributions])
    db.commit()
    cf.rollback_release(db, second_release.id)
    db.expire_all()
    assert live(db).id == second_release.id
    for dataset, snapshot_id in slots.items():
        assert name_summary.held(db, dataset, [snapshot_id]) == {snapshot_id}
