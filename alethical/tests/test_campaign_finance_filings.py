"""What the Board's own figures and filer list must survive as, and what must stop a run.

Net: the routes behind these tests are undocumented and answer **HTTP 200 to at least 6
kinds of failure**, so almost every test here is a fake Board answering 200 with
something wrong and an assertion that the run refuses it. A test asserting the happy
path would pass against a route that had silently started returning nothing.

The fake Board is served over a real socket rather than by patching ``requests``,
matching ``test_campaign_finance_load.py``: the failures worth catching are in how a
real response is read, and a patched client cannot produce a 403 with an Apache error
page or a chunked body.
"""

from __future__ import annotations

import hashlib
import gzip
import json
import threading
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Iterator, Optional
from urllib.parse import parse_qs, urlparse

import pytest
import requests
from sqlalchemy import delete, func, select, text

from alethical.db import models
from alethical.db.session import get_session_factory
from alethical.pipeline import campaign_finance_filings as filings

FilerKind = models.CampaignFinanceFilerKind

# One candidate committee, one party unit and one committee-or-fund, so both label sets
# and all 3 viewers are exercised by the default fixture rather than by a special case.
DIRECTORY_ROWS: dict[FilerKind, list[dict[str, Any]]] = {
    FilerKind.candidate_committee: [
        {
            "RegisteredEntityFullName": "Marty, John Senate Committee",
            "RegisteredEntityID": "11880",
            "Party": "DFL",
            "OfficeSoughtFullName": "Senate",
            "District": "40",
            "RegistrationDate": "1994-01-01 00:00:00.000",
            "TerminationDate": None,
            "Incumbent": "1",
            "CandidateFullName": "Marty, John",
            "DistrictKey": "40",
            "OfficeKey": "Senate",
        },
        # The 2 pinned canary filers whose figures are not the fixture default. They
        # have to be in the directory: a run that asks about everything and cannot find
        # a pinned filer has lost the canary that detects a changed amendment rule.
        {
            "RegisteredEntityFullName": "Dibble, Scott Senate Committee",
            "RegisteredEntityID": "15667",
            "Party": "DFL",
            "OfficeSoughtFullName": "Senate",
            "District": "61",
            "RegistrationDate": "2002-01-01 00:00:00.000",
            "TerminationDate": None,
            "Incumbent": "1",
            "CandidateFullName": "Dibble, Scott",
            "DistrictKey": "61",
            "OfficeKey": "Senate",
        },
        {
            "RegisteredEntityFullName": "Johnson Stewart, Ann Senate Committee",
            "RegisteredEntityID": "18453",
            "Party": "DFL",
            "OfficeSoughtFullName": "Senate",
            "District": "44",
            "RegistrationDate": "2020-01-01 00:00:00.000",
            "TerminationDate": None,
            "Incumbent": "1",
            "CandidateFullName": "Johnson Stewart, Ann",
            "DistrictKey": "44",
            "OfficeKey": "Senate",
        },
        {
            "RegisteredEntityFullName": "Novotny, Paul House Committee",
            "RegisteredEntityID": "18999",
            "Party": "RPM",
            "OfficeSoughtFullName": "House",
            "District": "30B",
            "RegistrationDate": "2020-06-01 00:00:00.000",
            # A closed committee, which §7 makes a display state of its own.
            "TerminationDate": "2026-07-28 00:00:00.000",
            "Incumbent": "1",
            "CandidateFullName": "Novotny, Paul",
            "DistrictKey": "30B",
            "OfficeKey": "House",
        },
    ],
    # 4 columns, not 11. The party-unit and committee-or-fund lists really are narrower,
    # so party, office and district are absent rather than empty.
    FilerKind.party_unit: [
        {
            "RegisteredEntityFullName": "Republican Party of Minnesota",
            "RegisteredEntityID": "20008",
            "RegistrationDate": "1974-06-28 00:00:00.000",
            "TerminationDate": None,
        }
    ],
    FilerKind.political_committee_or_fund: [
        {
            "RegisteredEntityFullName": "Green Party of Minn",
            "RegisteredEntityID": "20724",
            "RegistrationDate": "1997-05-27 00:00:00.000",
            "TerminationDate": None,
        }
    ],
}

CANDIDATE_AMOUNTS = {
    "Beginning cash balance": "$25,160.91",
    "Individuals contributions": "$12,875.00",
    "Lobbyist contributions": "$0.00",
    "Committee/fund contributions": "$0.00",
    "Party unit contributions": "$1,000.00",
    "Other contributions": "$0.00",
    "Public subsidy payments": "$0.00",
    "Loans payable income": "$0.00",
    "Miscellaneous income": "$25.48",
    "Total receipts": "$13,900.48",
    "Campaign expenditures": "$1,388.17",
    "Noncampaign disbursements": "$783.98",
    "Other expenditures": "$0.00",
    "Total expenditures": "$7,172.15",
    "Ending cash balance": "$31,889.24",
    "Unpaid bills and loans": "$0.00",
}
PARTY_UNIT_AMOUNTS = {
    "Beginning cash balance": "$2,130.77",
    "Contributions received": "$748,643.94",
    "Loans payable income": "$0.00",
    "Miscellaneous income": "$5.99",
    "Total receipts": "$748,649.93",
    "General expenditures": "$647,671.22",
    "Contributions to candidate": "$0.00",
    "Approved expenditures": "$0.00",
    "Contributions to party units": "$72,600.00",
    "Contributions to committee / funds": "$0.00",
    "Independent expenditure": "$0.00",
    "Ballot question expenditure": "$0.00",
    "Total expenditures": "$720,271.22",
    "Ending cash balance": "$30,509.48",
    "Unpaid bills and loans": "$0.00",
}
DATED_LABELS = (
    "Beginning cash balance",
    "Ending cash balance",
    "Unpaid bills and loans",
)


# --- The Board, faked over a real socket -------------------------------------


@dataclass
class FakeBoard:
    """The 3 routes, and every way this fixture can be told to answer wrongly."""

    port: int = 0
    # Per (registration, year) overrides of one label's served value.
    amount_overrides: dict[tuple[str, int], dict[str, str]] = field(
        default_factory=dict
    )
    # Registrations to answer with no financial block at all, which is what a wrong
    # viewer and an unregistered filer both produce.
    empty_filers: set[str] = field(default_factory=set)
    unavailable_years: set[int] = field(default_factory=set)
    directory_status: dict[FilerKind, int] = field(default_factory=dict)
    # Answer the directory with the JSON literal `false`, as omitting a parameter does.
    directory_returns_false: set[FilerKind] = field(default_factory=set)
    figures_status: int = 200
    figures_status_uses: int = 0
    extra_label: Optional[str] = None
    drop_label: Optional[str] = None
    repeat_label: Optional[str] = None
    unreadable_amendments: bool = False
    null_amendments: bool = False
    special_election_filers: set[str] = field(default_factory=set)
    # Registered filers that have filed nothing, and which of the 2 shapes the Board
    # uses to say so: an empty `data`, or an empty `pdfs` beside noticed-but-unfiled
    # reports. Both are real, both measured in production.
    no_reports_empty_data: set[str] = field(default_factory=set)
    no_reports_with_notices: set[str] = field(default_factory=set)
    reported_through: dict[tuple[str, int], str] = field(default_factory=dict)
    pdfs_is_a_nonempty_list: set[str] = field(default_factory=set)
    requests_seen: list[tuple[str, dict[str, str]]] = field(default_factory=list)
    # Registrations to leave out of the current register, which is what the Board does
    # once a committee has terminated: it drops off the current list rather than being
    # listed with a date (D1, #2344).
    dropped_filers: set[str] = field(default_factory=set)
    # Registrations to list with no TerminationDate, whatever the fixture row says.
    undated_filers: set[str] = field(default_factory=set)
    # What the 3 recent-terminations lists answer, per kind. Empty means the real
    # route's `[]`. A status other than 200 makes that list unreadable.
    terminations: dict[FilerKind, list[dict[str, Any]]] = field(default_factory=dict)
    terminations_status: dict[FilerKind, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # Serve the pinned canary figures the shipped code checks for, so the default
        # fixture is a Board a full run can legitimately publish from.
        for filer_year, amounts in {
            ("15667", 2024): {"Individuals contributions": "$4,869.59"},
            ("18453", 2024): {"Total receipts": "$317.20"},
        }.items():
            self.amount_overrides.setdefault(filer_year, {}).update(amounts)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def kind_for(self, registration: str) -> Optional[FilerKind]:
        for kind, rows in DIRECTORY_ROWS.items():
            if any(row["RegisteredEntityID"] == registration for row in rows):
                return kind
        return None

    def directory_payload(self, kind: FilerKind) -> Any:
        if kind in self.directory_returns_false:
            return False
        rows = [
            {**row, "TerminationDate": None}
            if row["RegisteredEntityID"] in self.undated_filers
            else row
            for row in DIRECTORY_ROWS[kind]
            if row["RegisteredEntityID"] not in self.dropped_filers
        ]
        columns = list(DIRECTORY_ROWS[kind][0])
        return {
            "cols": columns,
            # Keyed by registration with a *list* of rows per key, which is the shape
            # the real route uses and the reason a flat-array reader finds nothing.
            "data": {
                row["RegisteredEntityID"]: [[row[name] for name in columns]]
                for row in rows
            },
        }

    def financial_payload(self, registration: str, segment: tuple[int, int]) -> Any:
        if registration in self.empty_filers:
            blocks = "".join(
                f'<div class="col-md-6">Data not available for {year}</div>'
                for year in segment
            )
            return {"tabcontent": f'<div class="row">{blocks}</div>'}
        kind = self.kind_for(registration)
        base = (
            CANDIDATE_AMOUNTS
            if kind is FilerKind.candidate_committee
            else PARTY_UNIT_AMOUNTS
        )
        tables = []
        for year in segment:
            if year in self.unavailable_years:
                tables.append(f"<div>Data not available for {year}</div>")
                continue
            amounts = dict(base)
            amounts.update(self.amount_overrides.get((registration, year), {}))
            if self.drop_label:
                amounts.pop(self.drop_label, None)
            through = self.reported_through.get((registration, year), f"12/31/{year}")
            rows = [f'<tr><th colspan="2">{year} - Election year</th></tr>']
            for label, value in amounts.items():
                shown = f"{label} as of {through}" if label in DATED_LABELS else label
                rows.append(f"<tr><th>{shown}</th><td>{value}</td></tr>")
                if label == "Beginning cash balance":
                    rows.append(
                        f"<tr><th>Most recent report through</th><td>{through}</td></tr>"
                    )
                    # The spacer row exactly as served: a <td> closed by </th>. Invalid
                    # markup, and the reason rows are classified by which cells they
                    # hold rather than by a rule naming this row.
                    rows.append('<tr class="divider"><td colspan="2"></th></tr>')
            if self.extra_label:
                rows.append(f"<tr><th>{self.extra_label}</th><td>$1.00</td></tr>")
            if self.repeat_label:
                rows.append(f"<tr><th>{self.repeat_label}</th><td>$2.00</td></tr>")
            tables.append(
                '<div class="table-responsive col-md-6">'
                f'<table class="spec-spreadsheet">{"".join(rows)}</table></div>'
            )
        return {"tabcontent": f'<div class="row">{"".join(tables)}</div>'}

    def catalogue_payload(self, registration: str, segment: tuple[int, int]) -> Any:
        # PHP encodes an empty array as [] and a populated associative array as {}, so
        # "this filer has filed nothing" arrives as a different JSON *type*.
        if registration in self.no_reports_empty_data:
            return {
                "data": [],
                "tabcontent": "<p>No information found for Reports and Data</p>",
            }
        if registration in self.no_reports_with_notices:
            return {
                "data": {
                    "pdfs": [],
                    # Reports the Board has noticed as due and this filer has not filed.
                    # One of them carries no `amendments` key at all.
                    "notices": {
                        "abc": {
                            "RegisteredEntityID": registration,
                            "ReportType": "C",
                            "FilingYear": str(max(segment)),
                            "ReportName": "2026 Pre-Primary Report",
                            "NoticePeriod": "1",
                            "CutOffDate": f"{max(segment)}-07-20 00:00:00",
                            "SpecialElectionindicator": "0",
                            "amendments": ["0"],
                        },
                        "def": {
                            "RegisteredEntityID": registration,
                            "ReportType": "E",
                            "FilingYear": str(max(segment)),
                            "ReportName": "2026 Pre-General Report",
                            "NoticePeriod": "1",
                            "SpecialElectionindicator": "0",
                        },
                    },
                    "disclosure": [],
                },
                "tabcontent": "<div>Large pre-election contributions</div>",
            }
        if registration in self.pdfs_is_a_nonempty_list:
            return {"data": {"pdfs": [{"RegisteredEntityID": registration}]}}
        if self.unreadable_amendments:
            amendments: Any = ["not-a-number"]
        elif self.null_amendments:
            amendments = None
        else:
            amendments = ["1", "0", "1", "0"]
        reports = {}
        for offset, year in enumerate(sorted(segment)):
            reports[f"hash{offset}"] = {
                "RegisteredEntityID": registration,
                "RegisteredEntityType": "PCC",
                "ReportType": "YE",
                "FilingYear": str(year),
                "as_2DigitYear": str(year)[2:],
                "ReportName": f"{year} Year-End Report",
                "PrePrimaryReport": "0",
                "PreGeneralReport": "0",
                "YearEndReport": "1",
                "SpecialElectionindicator": "0",
                "SpecialElectionDistrict": "N/A",
                "TerminationDate": None,
                "TerminationYear": None,
                "District": "40",
                "NoticePeriod": "1",
                "CutOffDate": f"{year}-12-31 00:00:00",
                "amendments": amendments,
            }
        if registration in self.special_election_filers:
            year = max(segment)
            reports["special"] = {
                "RegisteredEntityID": registration,
                "RegisteredEntityType": "PCC",
                "ReportType": "YE",
                "FilingYear": str(year),
                "as_2DigitYear": str(year)[2:],
                "ReportName": f"Special Election: {year} Election Cycle Final Report",
                "PrePrimaryReport": "0",
                "PreGeneralReport": "0",
                "YearEndReport": "1",
                "SpecialElectionindicator": "1",
                "SpecialElectionDistrict": "40",
                "TerminationDate": None,
                "TerminationYear": None,
                "District": "40",
                "NoticePeriod": "1",
                "CutOffDate": f"{year}-10-01 00:00:00",
                "amendments": ["0"],
            }
        return {"data": {"pdfs": reports}, "tabcontent": "<p>reports</p>"}


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler's name
        board: FakeBoard = self.server.board  # type: ignore[attr-defined]
        length = int(self.headers.get("Content-Length") or 0)
        form = {
            key: values[0]
            for key, values in parse_qs(self.rfile.read(length).decode("utf-8")).items()
        }
        path = urlparse(self.path).path
        board.requests_seen.append((path, form))

        # The cookie gate, exactly as measured: a cookie *named* PHPSESSID is required
        # and its value is never read, so `x=y` gets an Apache 403 page and an empty
        # PHPSESSID gets through.
        if "PHPSESSID" not in (self.headers.get("Cookie") or ""):
            self._send(
                403,
                b"<html><head><title>403 Forbidden</title></head></html>",
                "text/html",
            )
            return

        if path == filings.FILER_DIRECTORY_PATH:
            kind = next(
                (
                    candidate
                    for candidate, action in filings.DIRECTORY_ACTION_BY_KIND.items()
                    if action == form.get("data[action]")
                ),
                None,
            )
            if kind is None:
                ended_kind = next(
                    (
                        candidate
                        for candidate, action in (
                            filings.TERMINATIONS_ACTION_BY_KIND.items()
                        )
                        if action == form.get("data[action]")
                    ),
                    None,
                )
                if ended_kind is not None:
                    status = board.terminations_status.get(ended_kind, 200)
                    if status != 200:
                        self._send(status, b"nope", "text/plain")
                        return
                    rows = board.terminations.get(ended_kind) or []
                    if not rows:
                        self._json(200, [])
                        return
                    columns = list(rows[0])
                    self._json(
                        200,
                        {
                            "cols": columns,
                            "data": {
                                row["RegisteredEntityID"]: [
                                    [row[name] for name in columns]
                                ]
                                for row in rows
                            },
                        },
                    )
                    return
                self._json(200, [])
                return
            status = board.directory_status.get(kind, 200)
            if status != 200:
                self._send(status, b"nope", "text/plain")
                return
            if form.get("data[params][0]") != "all":
                # The real route's answer to a missing parameter: the literal false.
                self._json(200, False)
                return
            self._json(200, board.directory_payload(kind))
            return

        registration = form.get("id", "")
        segment = (
            int(form["year_data[ElectionSegmentStartDate]"]),
            int(form["year_data[ElectionSegmentEndDate]"]),
        )
        if form.get("tabname") == "reports_data":
            self._json(200, board.catalogue_payload(registration, segment))
            return
        if board.figures_status != 200 and board.figures_status_uses > 0:
            board.figures_status_uses -= 1
            self._send(board.figures_status, b"", "text/plain")
            return
        self._json(200, board.financial_payload(registration, segment))

    def do_GET(self) -> None:  # noqa: N802
        # A GET with the same parameters is one of the silent failures, so the fake
        # answers it the way the real route does rather than refusing it.
        self._json(200, {"tabcontent": "<p>No information found for </p>"})

    def _json(self, status: int, payload: Any) -> None:
        self._send(status, json.dumps(payload).encode("utf-8"), "application/json")

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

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


def _clear(session) -> None:
    session.rollback()
    session.execute(text("DELETE FROM cf_refresh_state"))
    session.execute(text("UPDATE cf_filing_current SET snapshot_id = NULL"))
    for table in (
        "cf_filing_figure",
        "cf_filing",
        "cf_filing_report",
        "cf_filer",
        "cf_filing_snapshot",
    ):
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


def run(db, board: FakeBoard, store: MemoryStore, **kwargs) -> filings.FilingsRun:
    kwargs.setdefault("years", [2024, 2025])
    return filings.load_campaign_finance_filings(
        db,
        store=store,
        base_url=board.base_url,
        spacing_seconds=0.0,
        log=lambda message: None,
        **kwargs,
    )


def publish_first(
    db, board: FakeBoard, store: MemoryStore, **kwargs
) -> filings.FilingsRun:
    """Get a first snapshot live.

    There is deliberately no first-run exception: a first run has nothing to compare
    against, so it quarantines like any other and an operator publishes it by naming
    the record hash they reviewed. This helper is that operator.
    """
    first = run(db, board, store, **kwargs)
    assert first.blocked, first.summary()
    waive = ["previous_snapshot_to_compare_against", *kwargs.pop("waive", [])]
    published = run(
        db,
        board,
        store,
        publish_hash=first.record_set_hash,
        waive=waive,
        decision="test: first run",
        **kwargs,
    )
    assert not published.blocked, published.summary()
    return published


# The 3 whole-run bands a 6-filer fixture trips whenever 1 filer moves, which a
# 1,611-filer register never would. Tests that drop or blank a filer waive exactly these.
BAND_WAIVERS = [
    "filer_count_within_band",
    "filing_count_within_band",
    "reported_contributions_within_band",
    "filer_years_without_figures_share_steady",
]


def figures_of(db, snapshot_id, registration: str, year: int) -> dict[str, Decimal]:
    filing = db.scalars(
        select(models.CampaignFinanceFiling).where(
            models.CampaignFinanceFiling.snapshot_id == snapshot_id,
            models.CampaignFinanceFiling.registration_number == registration,
            models.CampaignFinanceFiling.filing_year == year,
        )
    ).one()
    return {figure.line_key: figure.amount for figure in filing.figures}


def checks_of(run_result: filings.FilingsRun) -> dict[str, filings.Check]:
    return {check.name: check for check in run_result.checks}


# --- Reading a response ------------------------------------------------------


def test_the_spacer_row_the_board_serves_as_invalid_markup_is_not_read_as_a_figure(
    board,
) -> None:
    """``<td colspan="2"></th>`` is a real row in every response.

    A reader that paired header cells with value cells across row boundaries would
    glue the year heading onto the first label, which is exactly what a naive pass
    over the whole document does.
    """
    tab = filings.parse_financial_tab(
        board.financial_payload("11880", (2024, 2025)),
        FilerKind.candidate_committee,
        [2024, 2025],
    )
    assert tab.errors == []
    assert sorted(tab.years) == [2024, 2025]
    block = tab.years[2025]
    assert block.heading == "2025 - Election year"
    assert block.amounts["total_receipts"] == Decimal("13900.48")
    # The year heading stayed a heading. Glued onto the first label instead, it reads
    # "2025 - Election year ... Beginning cash balance as of 1/1/2025", which is what a
    # reader that spans row boundaries produces.
    assert not any("Election year" in label for label in block.served_labels.values())
    assert block.served_labels["beginning_cash_balance"].startswith(
        "Beginning cash balance as of"
    )
    # And every money line was read, so the spacer rows were skipped rather than
    # consuming their neighbours.
    assert len(block.amounts) == 16


def test_a_dated_label_matches_on_its_stem_and_keeps_the_date_it_was_served_with(
    board,
) -> None:
    """The date is not always 31 December, so the whole string is never the key."""
    board.reported_through[("11880", 2025)] = "11/16/2025"
    tab = filings.parse_financial_tab(
        board.financial_payload("11880", (2024, 2025)),
        FilerKind.candidate_committee,
        [2024, 2025],
    )
    assert tab.errors == []
    block = tab.years[2025]
    assert block.reported_through == date(2025, 11, 16)
    assert block.served_labels["ending_cash_balance"] == (
        "Ending cash balance as of 11/16/2025"
    )
    assert block.amounts["ending_cash_balance"] == Decimal("31889.24")


@pytest.mark.parametrize(
    "served, expected",
    [
        ("$1,234.56", Decimal("1234.56")),
        ("$0.00", Decimal("0")),
        ("-$1,234.56", Decimal("-1234.56")),
        ("$-1,234.56", Decimal("-1234.56")),
        ("($1,234.56)", Decimal("-1234.56")),
    ],
)
def test_money_parses_however_the_source_writes_the_sign(served, expected) -> None:
    assert filings.parse_money(served) == expected


@pytest.mark.parametrize(
    "served", ["", "n/a", "2025 - Election year", "12/31/2025", "$"]
)
def test_a_value_that_is_not_money_is_refused_rather_than_guessed(served) -> None:
    assert filings.parse_money(served) is None


def test_a_label_this_design_does_not_know_stops_the_read(board) -> None:
    board.extra_label = "Cryptocurrency contributions"
    tab = filings.parse_financial_tab(
        board.financial_payload("11880", (2024, 2025)),
        FilerKind.candidate_committee,
        [2024, 2025],
    )
    assert any("does not know" in error for error in tab.errors)


def test_a_missing_label_stops_the_read(board) -> None:
    board.drop_label = "Total receipts"
    tab = filings.parse_financial_tab(
        board.financial_payload("11880", (2024, 2025)),
        FilerKind.candidate_committee,
        [2024, 2025],
    )
    assert any("missing" in error for error in tab.errors)


def test_a_repeated_label_stops_the_read(board) -> None:
    board.repeat_label = "Total receipts"
    tab = filings.parse_financial_tab(
        board.financial_payload("11880", (2024, 2025)),
        FilerKind.candidate_committee,
        [2024, 2025],
    )
    assert any("repeats" in error for error in tab.errors)


def test_a_block_for_a_year_nobody_asked_for_stops_the_read(board) -> None:
    """The route ignores its own ``year`` field and answers from the segment alone.

    So a request naming 2026 with the segment 2020-2021 gets 2021 and 2020 back,
    correctly labelled and not what was wanted. Only checking the years against the
    request catches it.
    """
    tab = filings.parse_financial_tab(
        board.financial_payload("11880", (2020, 2021)),
        FilerKind.candidate_committee,
        [2024, 2025],
    )
    assert any("not requested" in error for error in tab.errors)
    assert any("neither carries a block" in error for error in tab.errors)


def test_a_response_that_is_not_an_object_carrying_tabcontent_stops_the_read() -> None:
    for payload in ([], False, None, {"other": 1}, {"tabcontent": 3}):
        tab = filings.parse_financial_tab(
            payload, FilerKind.candidate_committee, [2025]
        )
        assert tab.errors, payload


def test_an_empty_answer_names_the_years_it_has_nothing_for(board) -> None:
    """A filer nobody registered, and a wrong viewer, both produce exactly this."""
    board.empty_filers.add("11880")
    tab = filings.parse_financial_tab(
        board.financial_payload("11880", (2024, 2025)),
        FilerKind.candidate_committee,
        [2024, 2025],
    )
    assert tab.errors == []
    assert tab.years == {}
    assert tab.unavailable_years == {2024, 2025}


def test_an_answer_with_no_year_at_all_is_the_missing_parameter_failure() -> None:
    tab = filings.parse_financial_tab(
        {"tabcontent": '<div class="col-md-12">Data not available for </div>'},
        FilerKind.candidate_committee,
        [2025],
    )
    assert any("without naming a year" in error for error in tab.errors)


# --- The filer directory -----------------------------------------------------


def test_the_directory_literal_false_is_read_as_a_failure_not_as_no_filers() -> None:
    found, errors = filings.parse_directory_payload(False, FilerKind.party_unit)
    assert found == []
    assert any("data[params][0]=all" in error for error in errors)


@pytest.mark.parametrize(
    ("columns", "group"),
    [
        (["RegisteredEntityID", "TerminationDate"], [["20008", "2026-09-01"]]),
        (["RegisteredEntityID", "TerminationDate"], [None]),
        (["RegisteredEntityID", "TerminationDate"], []),
        (
            ["RegisteredEntityID", "RegisteredEntityID", "TerminationDate"],
            [["11880", "20008", "2026-09-01"]],
        ),
        (
            ["RegisteredEntityID", "TerminationDate"],
            [["11880", {"date": "2026-09-01"}]],
        ),
    ],
)
def test_conflicting_or_damaged_board_group_never_identifies_a_filer_or_closure(
    columns, group
):
    payload = {"cols": columns, "data": {"11880": group}}
    for parse in (filings.parse_directory_payload, filings.parse_terminations_payload):
        rows, errors = parse(payload, FilerKind.candidate_committee)
        assert errors and not rows


def test_directory_requires_a_nonempty_register_but_closures_can_be_empty():
    empty = {"cols": ["RegisteredEntityID", "TerminationDate"], "data": {}}
    filers, errors = filings.parse_directory_payload(
        empty, FilerKind.candidate_committee
    )
    assert errors and not filers
    assert filings.parse_terminations_payload(empty, FilerKind.candidate_committee) == (
        {},
        [],
    )


def test_grouped_termination_cannot_close_another_registration():
    payload = {
        "cols": ["RegisteredEntityID", "TerminationDate"],
        "data": {"11880": [["20008", "2026-09-01 00:00:00.000"]]},
    }
    dates, errors = filings.parse_terminations_payload(payload, FilerKind.party_unit)
    assert errors and not dates


def test_the_two_narrow_lists_have_no_party_or_district_and_that_is_not_a_gap(
    board,
) -> None:
    found, errors = filings.parse_directory_payload(
        board.directory_payload(FilerKind.party_unit), FilerKind.party_unit
    )
    assert errors == []
    assert [filer.registration_number for filer in found] == ["20008"]
    assert found[0].party is None and found[0].district is None
    assert found[0].registration_date == date(1974, 6, 28)


def test_a_candidate_row_carries_the_11_columns_the_narrow_lists_do_not(board) -> None:
    found, errors = filings.parse_directory_payload(
        board.directory_payload(FilerKind.candidate_committee),
        FilerKind.candidate_committee,
    )
    assert errors == []
    marty = next(filer for filer in found if filer.registration_number == "11880")
    assert marty.party == "DFL"
    assert marty.district == "40"
    assert marty.office == "Senate"
    assert marty.is_incumbent is True
    closed = next(filer for filer in found if filer.registration_number == "18999")
    assert closed.termination_date == date(2026, 7, 28)


def test_a_row_whose_width_disagrees_with_the_columns_is_refused() -> None:
    payload = {"cols": ["RegisteredEntityID", "Party"], "data": {"1": [["1"]]}}
    found, errors = filings.parse_directory_payload(payload, FilerKind.party_unit)
    assert found == []
    assert any("against 2 columns" in error for error in errors)


# --- The report catalogue ----------------------------------------------------


def test_a_duplicated_amendment_list_is_deduplicated_before_the_maximum(board) -> None:
    """One real report's list reads ``['1','0','1','0']``.

    Counted without deduplicating it would claim 4 versions of a 2-version report.
    """
    reports, errors = filings.parse_catalogue_payload(
        board.catalogue_payload("11880", (2024, 2025)), "11880"
    )
    assert errors == []
    assert {report.effective_amendment_index for report in reports} == {1}
    assert {report.amendment_count for report in reports} == {2}


def test_no_amendment_list_is_recorded_as_unknown_rather_than_as_version_zero(
    board,
) -> None:
    """5 of one real filer's 64 reports serve ``amendments: null``, all pre-2008.

    Recording 0 would assert the original version is effective, and §9.4 is explicit
    that a missing marker in an older year means the document is unavailable.
    """
    board.null_amendments = True
    reports, errors = filings.parse_catalogue_payload(
        board.catalogue_payload("11880", (2024, 2025)), "11880"
    )
    assert errors == []
    assert reports
    assert all(report.effective_amendment_index is None for report in reports)
    assert all(report.amendment_count is None for report in reports)


@pytest.mark.parametrize("shape", ["empty_data", "empty_pdfs_with_notices"])
def test_a_registered_filer_that_has_filed_nothing_is_ordinary(board, shape) -> None:
    """39 of 1,603 real filers, and treating any one as a failure blocks the release.

    This route is PHP, which encodes an empty array as ``[]`` and a populated
    associative array as ``{}``, so "no reports" and "some reports" arrive as different
    JSON *types* — at both levels. The first full production run quarantined on exactly
    this, having read 55,845 figures perfectly.
    """
    if shape == "empty_data":
        board.no_reports_empty_data.add("11880")
    else:
        board.no_reports_with_notices.add("11880")
    reports, errors = filings.parse_catalogue_payload(
        board.catalogue_payload("11880", (2024, 2025)), "11880"
    )
    assert errors == []
    assert reports == []


def test_the_notices_collection_is_never_counted_as_a_filed_report(
    board,
) -> None:
    """One real filer carries an empty filed-report list beside 2 ``notices`` rows.

    A notice is a next-business-day report of a large contribution, not a periodic report
    (measured for #1375; mechanics in ``parse_catalogue_payload``). Counting one would let
    a page say a committee reported in a period it never reported in.

    Renamed from ``..._the_board_has_noticed_but_nobody_filed_...``: that name asserted
    the notices were unfiled, and 60 of 60 rows across 38 legislator committees turn out
    to be filed documents. The behaviour it pins is unchanged and still right.
    """
    board.no_reports_with_notices.add("11880")
    payload = board.catalogue_payload("11880", (2024, 2025))
    assert payload["data"]["notices"]
    reports, errors = filings.parse_catalogue_payload(payload, "11880")
    assert errors == []
    assert reports == []


def test_a_nonempty_list_where_the_filed_reports_belong_is_still_an_error(
    board,
) -> None:
    """ "None" is spelled as an empty list, so only an EMPTY one may be read as none.

    A populated list is a shape nothing has ever seen here, and reading it as "no
    reports" would throw real filings away without a word.
    """
    board.pdfs_is_a_nonempty_list.add("11880")
    reports, errors = filings.parse_catalogue_payload(
        board.catalogue_payload("11880", (2024, 2025)), "11880"
    )
    assert reports == []
    assert any("carries no pdfs object" in error for error in errors)


def test_a_run_publishes_with_filers_that_have_filed_nothing(db, board, store) -> None:
    """The end-to-end version, because the unit test above passed while the run failed."""
    board.no_reports_empty_data.add("18999")
    board.no_reports_with_notices.add("20724")
    published = publish_first(db, board, store)
    assert not published.blocked, published.summary()
    assert published.errors == []
    # The filers are still on the record, with their own directory rows.
    kept = db.scalars(
        select(models.CampaignFinanceFiler.registration_number).where(
            models.CampaignFinanceFiler.snapshot_id == published.snapshot_id
        )
    ).all()
    assert {"18999", "20724"} <= set(kept)
    # And neither contributed a catalogued report.
    for registration in ("18999", "20724"):
        assert (
            db.scalar(
                select(func.count())
                .select_from(models.CampaignFinanceFilingReport)
                .where(
                    models.CampaignFinanceFilingReport.snapshot_id
                    == published.snapshot_id,
                    models.CampaignFinanceFilingReport.registration_number
                    == registration,
                )
            )
            == 0
        )


def test_an_amendment_list_that_is_there_and_unreadable_is_an_error(board) -> None:
    board.unreadable_amendments = True
    reports, errors = filings.parse_catalogue_payload(
        board.catalogue_payload("11880", (2024, 2025)), "11880"
    )
    assert reports == []
    assert any("cannot read" in error for error in errors)


@pytest.mark.parametrize("amendments", [["0", "unreadable"], ["0", "-1"], ["0", True]])
def test_a_partly_unreadable_amendment_list_does_not_select_an_old_report(
    board, amendments
) -> None:
    payload = board.catalogue_payload("11880", (2024, 2025))
    for row in payload["data"]["pdfs"].values():
        row["amendments"] = amendments

    reports, errors = filings.parse_catalogue_payload(payload, "11880")
    assert not reports
    assert errors and all("amendment list" in error for error in errors)


@pytest.mark.parametrize("field", ["RegisteredEntityID", "ReportType", "ReportName"])
def test_bad_catalogue_field_is_a_read_error_without_losing_the_other_row(board, field):
    payload = board.catalogue_payload("11880", (2024, 2025))
    next(iter(payload["data"]["pdfs"].values()))[field] = {"broken": True}
    reports, errors = filings.parse_catalogue_payload(payload, "11880")
    assert errors and len(reports) == 1


def test_catalogue_requires_the_original_registration_text(board):
    payload = board.catalogue_payload("11880", (2024, 2025))
    next(iter(payload["data"]["pdfs"].values()))["RegisteredEntityID"] = 11880
    reports, errors = filings.parse_catalogue_payload(payload, "11880")
    assert errors and len(reports) == 1


@pytest.mark.parametrize("flag", [None, True, "2", [], "missing"])
def test_unreadable_election_kind_cannot_become_a_regular_filing(board, flag):
    payload = board.catalogue_payload("11880", (2024, 2025))
    row = next(iter(payload["data"]["pdfs"].values()))
    if flag == "missing":
        del row["SpecialElectionindicator"]
    else:
        row["SpecialElectionindicator"] = flag
    reports, errors = filings.parse_catalogue_payload(payload, "11880")
    assert len(reports) == 1 and errors
    assert all(report.filing_year != int(row["FilingYear"]) for report in reports)


def test_a_catalogue_row_for_a_different_filer_is_refused(board) -> None:
    payload = board.catalogue_payload("11880", (2024, 2025))
    next(iter(payload["data"]["pdfs"].values()))["RegisteredEntityID"] = "99999"
    reports, errors = filings.parse_catalogue_payload(payload, "11880")
    assert any("came back for" in error for error in errors)
    assert len(reports) == 1


# --- Asking the Board --------------------------------------------------------


def test_a_missing_cookie_gets_403_and_is_not_retried(board) -> None:
    """Retrying cannot fix a cookie, so a retry loop would make one failure 3 slow ones."""
    session = filings.http_session()
    session.headers["Cookie"] = "x=y"
    response, found, errors = filings.fetch_directory(
        session, FilerKind.party_unit, board.base_url
    )
    assert response.status_code == 403
    assert found == []
    assert any("PHPSESSID" in error for error in errors)
    assert len(board.requests_seen) == 1


def test_a_dropped_network_is_retried_for_about_two_minutes(monkeypatch) -> None:
    """A 48-minute run has to survive one blip to be worth starting.

    The first production run died at filer 500 of 1,603 because the host lost DNS, so
    13 minutes of requests were thrown away by 15 seconds of intolerance. Re-asking is
    always safe here: a request that never left the machine cannot have been duplicated.
    """
    slept: list[float] = []
    monkeypatch.setattr(filings.time, "sleep", slept.append)
    attempts = {"n": 0}

    def flaky(url, data=None, timeout=None):
        attempts["n"] += 1
        if attempts["n"] < 4:
            raise requests.ConnectionError("nodename nor servname provided")
        return _Answered(200, b'{"tabcontent":"ok"}')

    session = filings.http_session()
    monkeypatch.setattr(session, "post", flaky)
    response = filings.post_form(session, "http://example.test/api", {"id": "1"})
    assert response.status_code == 200
    assert attempts["n"] == 4
    assert slept == [5, 10, 20]
    # And a network that never comes back still stops the run rather than publishing a
    # partial set.
    attempts["n"] = 0

    def dead(url, data=None, timeout=None):
        attempts["n"] += 1
        raise requests.ConnectionError("nodename nor servname provided")

    monkeypatch.setattr(session, "post", dead)
    with pytest.raises(requests.ConnectionError):
        filings.post_form(session, "http://example.test/api", {"id": "1"})
    assert attempts["n"] == filings.MAX_CONNECTION_ATTEMPTS


@dataclass
class _Answered:
    """The 2 attributes ``post_form`` reads off a response."""

    status_code: int
    content: bytes


def test_a_server_error_is_retried(board, monkeypatch) -> None:
    monkeypatch.setattr(filings, "RETRY_PAUSE_SECONDS", 0)
    board.figures_status = 500
    board.figures_status_uses = 1
    response, tab = filings.fetch_figures(
        filings.http_session(),
        FilerKind.candidate_committee,
        "11880",
        (2024, 2025),
        board.base_url,
    )
    assert response.status_code == 200
    assert tab.errors == []


def test_the_year_field_is_sent_but_the_segment_is_what_decides() -> None:
    """Recorded as a test because the field looks meaningful and is not."""
    form = filings.viewer_form("11880", (2024, 2025), "financial")
    assert form["year_data[ElectionSegmentStartDate]"] == "2024"
    assert form["year_data[ElectionSegmentEndDate]"] == "2025"
    assert form["year"] == "2025"


@pytest.mark.parametrize(
    "year, expected",
    [(2024, (2024, 2025)), (2025, (2024, 2025)), (2026, (2026, 2027))],
)
def test_a_year_resolves_to_the_election_segment_it_sits_in(year, expected) -> None:
    assert filings.segment_for_year(year) == expected


def test_asking_about_two_years_of_one_segment_costs_one_request(
    db, board, store
) -> None:
    result = run(db, board, store, dry_run=True, only_filers=["11880"])
    figures = [
        form for path, form in board.requests_seen if form.get("tabname") == "financial"
    ]
    assert len(figures) == 1
    assert sorted(filing.filing_year for filing in result.filings) == [2024, 2025]


# --- Keeping the bytes -------------------------------------------------------


def saved_directory(
    board: FakeBoard, path: Path, *, captured: datetime | None = None
) -> Path:
    archive = filings.ResponseArchive(str(path))
    for kind in FilerKind:
        response, _, errors = filings.fetch_directory(
            filings.http_session(), kind, board.base_url
        )
        assert not errors
        if captured is not None:
            response.started_at = captured
            response.completed_at = captured
        archive.write(f"directory:{kind.value}", response)
    archive.close()
    board.requests_seen.clear()
    return path


def test_saved_directory_keeps_scope_but_fetches_every_catalogue_and_segment(
    db, board, store, tmp_path
) -> None:
    captured = datetime(2026, 8, 12, 6, 0, tzinfo=UTC)
    held = saved_directory(board, tmp_path / "directory.jsonl.gz", captured=captured)
    originals = filings.saved_directory_responses(str(held))
    board.directory_returns_false.update(FilerKind)
    first = run(db, board, store, directory_archive=str(held))
    assert first.directory_fetch_completed_at == captured
    first_snapshot = db.get(models.CampaignFinanceFilingSnapshot, first.snapshot_id)
    assert (
        first_snapshot.measurements["directory_fetch_completed_at"]
        == captured.isoformat()
    )
    assert first_snapshot.fetch_completed_at > captured
    assert first.requested_filers == sum(map(len, DIRECTORY_ROWS.values()))
    assert len(board.requests_seen) == first.requested_filers * 2
    assert first.response_count == len(board.requests_seen) + 3
    retained = tmp_path / "retained.jsonl.gz"
    retained.write_bytes(store.objects[first.archive_key])
    assert filings.saved_directory_responses(str(retained)) == originals

    # It remains the ordinary full replacement and can publish after its checks.
    published = filings.publish_stored_filings(
        db,
        first.record_set_hash,
        store=store,
        waive=["previous_snapshot_to_compare_against"],
        decision="test",
        log=lambda _: None,
    )
    assert published.published
    assert published.directory_fetch_completed_at == captured
    assert (
        filings.live_filings_snapshot(db).measurements["directory_fetch_completed_at"]
        == captured.isoformat()
    )
    board.empty_filers.add("18999")
    replacement = run(db, board, store, directory_archive=str(held))
    assert (
        checks_of(replacement)["no_published_filer_year_lost_its_figures"].status
        == "failed"
    )
    assert not replacement.published


def test_a_fresh_directory_dates_its_own_source_responses(db, board, store, tmp_path):
    result = run(db, board, store)
    path = tmp_path / "fresh-directory.jsonl.gz"
    path.write_bytes(store.objects[result.archive_key])
    responses = filings.saved_directory_responses(str(path))
    completed = max(response.completed_at for response in responses.values())
    assert result.fetch_started_at <= completed <= result.fetch_completed_at
    snapshot = db.get(models.CampaignFinanceFilingSnapshot, result.snapshot_id)
    assert (
        snapshot.measurements["directory_fetch_completed_at"] == completed.isoformat()
    )


@pytest.mark.parametrize("damage", ["missing", "duplicate", "hash"])
def test_saved_directory_must_be_complete_and_intact_before_any_request(
    db, board, store, tmp_path, damage
) -> None:
    path = saved_directory(board, tmp_path / "directory.jsonl.gz")
    with gzip.open(path, "rt") as handle:
        records = [json.loads(line) for line in handle]
    if damage == "missing":
        records.pop()
    elif damage == "duplicate":
        records.append(records[0])
    else:
        records[0]["sha256"] = "0" * 64
    with gzip.open(path, "wt") as handle:
        for record in records:
            handle.write(json.dumps(record) + "\n")
    with pytest.raises(filings.CampaignFinanceFilingsRefusal, match="saved directory"):
        run(db, board, store, directory_archive=str(path))
    assert board.requests_seen == []
    assert store.objects == {}


def test_every_response_is_kept_and_each_figure_names_the_line_it_came_from(
    db, board, store
) -> None:
    result = publish_first(db, board, store)
    assert len(store.objects) == 1
    key = next(iter(store.objects))
    assert key == filings.archive_object_key(result.archive_hash)

    archive = Path(store.objects and "archive.jsonl.gz")
    archive.write_bytes(store.objects[key])
    try:
        filing = db.scalars(
            select(models.CampaignFinanceFiling).where(
                models.CampaignFinanceFiling.snapshot_id == result.snapshot_id,
                models.CampaignFinanceFiling.registration_number == "11880",
                models.CampaignFinanceFiling.filing_year == 2025,
            )
        ).one()
        record = filings.read_archive_line(str(archive), filing.archive_line)
        assert record is not None
        assert record["sha256"] == filing.response_hash
        # The bytes in the archive really are the ones the figure was read from, so a
        # published number can be traced to a response rather than to a claim.
        import base64

        body = base64.b64decode(record["body_base64"])
        assert hashlib.sha256(body).hexdigest() == filing.response_hash
        assert b"13,900.48" in body
    finally:
        archive.unlink(missing_ok=True)


def test_a_second_run_publishing_the_same_figures_cites_the_archive_that_was_kept(
    db, board, store
) -> None:
    """The ordinary publish path, and the one where the line numbers can go wrong.

    A first run quarantines for want of anything to compare against, so the run that
    actually publishes is a second one — and its own responses were numbered against an
    archive nobody kept. Every published figure must cite a line of the archive that
    exists.
    """
    first = run(db, board, store)
    assert first.blocked
    kept = set(store.objects)
    assert len(kept) == 1

    published = run(
        db,
        board,
        store,
        publish_hash=first.record_set_hash,
        waive=["previous_snapshot_to_compare_against"],
        decision="test",
    )
    assert not published.blocked, published.summary()
    # No second object: one archive per distinct set of figures.
    assert set(store.objects) == kept
    assert published.archive_hash == first.archive_hash

    archive = Path("kept.jsonl.gz")
    archive.write_bytes(store.objects[next(iter(kept))])
    try:
        rows = db.scalars(
            select(models.CampaignFinanceFiling).where(
                models.CampaignFinanceFiling.snapshot_id == published.snapshot_id
            )
        ).all()
        assert rows
        for row in rows:
            record = filings.read_archive_line(str(archive), row.archive_line)
            assert record is not None, row.archive_line
            assert record["sha256"] == row.response_hash
            assert record["form"]["id"] == row.registration_number
    finally:
        archive.unlink(missing_ok=True)


def test_a_stored_set_publishes_from_its_kept_bytes_without_fetching_again(
    db, board, store
) -> None:
    """The intended path for a first run, and the only one that converges.

    A first run quarantines for want of anything to compare against. Publishing it by
    re-running costs a second 48-minute fetch, and in an election season the two may
    never agree, because filings land daily and each fetch hashes differently. This
    publishes the reviewed set from the responses kept at fetch time.

    A filer with no figures is included on purpose: "this filer-year reported nothing"
    is a fact the record hash covers, so a rebuild that dropped them would hash
    differently and refuse itself. Nothing else in this run has fetched, so the list can
    only come from the archive.
    """
    board.empty_filers.add("18999")
    first = run(db, board, store)
    assert first.blocked
    assert ("18999", 2025) in first.without_figures
    requests_before = len(board.requests_seen)

    published = filings.publish_stored_filings(
        db,
        first.record_set_hash,
        store=store,
        waive=["previous_snapshot_to_compare_against"],
        decision="test",
        log=lambda message: None,
    )
    assert not published.blocked, published.summary()
    # Not one request was made.
    assert len(board.requests_seen) == requests_before
    # The empty filer-years came back out of the archive, so the guard against a whole
    # filer kind going dark had something to read.
    assert sorted(published.without_figures) == sorted(first.without_figures)
    check = checks_of(published)["no_filer_kind_came_back_mostly_empty"]
    assert check.status == "passed"
    assert "candidate_committee 25.0% empty" in check.detail

    assert filings.live_filings_snapshot(db).id == first.snapshot_id
    assert figures_of(db, first.snapshot_id, "11880", 2025)["total_receipts"] == (
        Decimal("13900.48")
    )
    snapshot = db.get(models.CampaignFinanceFilingSnapshot, first.snapshot_id)
    assert snapshot.status is models.CampaignFinanceSnapshotStatus.loaded
    assert snapshot.filer_years_without_figures == len(first.without_figures)
    from alethical.pipeline import campaign_finance_refresh as refresh

    assert refresh.state_get(db, refresh.RECHECK_PENDING_KEY)[
        "filings_snapshot_id"
    ] == str(first.snapshot_id)
    assert refresh.state_get(db, refresh.CLEARING_PENDING_KEY)


def test_publishing_a_stored_hash_nobody_stored_is_a_refusal_not_a_fetch(
    db, board, store
) -> None:
    with pytest.raises(filings.CampaignFinanceFilingsRefusal, match="never fetches"):
        filings.publish_stored_filings(
            db, "0" * 64, store=store, log=lambda message: None
        )
    assert board.requests_seen == []


def test_publishing_a_stored_set_still_runs_the_structural_checks(
    db, board, store
) -> None:
    """What an operator waives is the comparison against an earlier snapshot, never a
    structural failure. So a stored set whose responses could not be read has no hash to
    name in the first place, and one that can be read is still checked against what is
    live now."""
    board.empty_filers.update(
        row["RegisteredEntityID"]
        for row in DIRECTORY_ROWS[FilerKind.candidate_committee]
    )
    first = run(db, board, store)
    assert first.blocked
    published = filings.publish_stored_filings(
        db,
        first.record_set_hash,
        store=store,
        waive=["previous_snapshot_to_compare_against"],
        decision="test",
        log=lambda message: None,
    )
    assert published.blocked
    assert (
        checks_of(published)["no_filer_kind_came_back_mostly_empty"].status == "failed"
    )
    assert filings.live_filings_snapshot(db) is None


def test_two_runs_that_could_not_be_read_each_keep_their_own_responses(
    db, board, store
) -> None:
    """A broken run gets no record hash, so 2 unrelated failures cannot collide.

    Hashed the same way a good run is, every unreadable run would produce the hash of
    no figures at all, share one snapshot row, and the second one's responses would
    never be stored — losing exactly the evidence retention exists to keep.
    """
    board.extra_label = "Cryptocurrency contributions"
    first = run(db, board, store)
    assert first.blocked
    assert first.record_set_hash == ""

    board.extra_label = "Something else entirely"
    second = run(db, board, store)
    assert second.blocked
    assert second.snapshot_id != first.snapshot_id
    assert len(store.objects) == 2
    stored = db.scalars(select(models.CampaignFinanceFilingSnapshot)).all()
    assert {snapshot.record_set_hash for snapshot in stored} == {None}
    assert all(
        snapshot.status is models.CampaignFinanceSnapshotStatus.quarantined
        for snapshot in stored
    )


def test_an_archive_that_no_longer_reproduces_its_figures_stops_the_run(
    db, board, store
) -> None:
    first = run(db, board, store)
    assert first.blocked
    key = next(iter(store.objects))
    # Truncate the kept archive, which is what a damaged or partial object looks like.
    store.objects[key] = store.objects[key][: len(store.objects[key]) // 2]
    with pytest.raises(
        filings.CampaignFinanceFilingsRefusal, match="not the ones we vouched for"
    ) as raised:
        run(
            db,
            board,
            store,
            publish_hash=first.record_set_hash,
            waive=["previous_snapshot_to_compare_against"],
            decision="test",
        )
    # Named, so an operator knows which object to look at rather than reading a stack
    # trace out of gzip. Caught by the object's own fingerprint, which fires before
    # anything tries to decompress it.
    assert key in str(raised.value)


def test_an_archived_response_that_does_not_match_its_own_fingerprint_stops_the_run(
    db, board, store
) -> None:
    """An intact object whose contents are not the evidence they claim to be.

    The object's own fingerprint catches anything that changes its bytes, so this
    doctors the archive **and** re-records its fingerprint, which is what a
    mis-written archive looks like rather than a damaged one. What has to catch it then
    is the per-response fingerprint on each line: a line is the evidence for every
    figure read from it, and evidence that does not match its own hash is not evidence.
    """
    first = run(db, board, store)
    assert first.blocked
    key = next(iter(store.objects))
    import base64
    import gzip as gziplib

    lines = gziplib.decompress(store.objects[key]).decode("utf-8").splitlines()
    rewritten = []
    doctored = 0
    for line in lines:
        record = json.loads(line)
        if (
            doctored == 0
            and record["what"] == "figures"
            and b"13,900.48" in base64.b64decode(record["body_base64"])
        ):
            body = base64.b64decode(record["body_base64"]).replace(
                b"13,900.48", b"99,900.48"
            )
            # The line's own recorded sha256 is deliberately left alone, which is the
            # discrepancy this test exists to catch.
            record["body_base64"] = base64.b64encode(body).decode("ascii")
            doctored += 1
        rewritten.append(json.dumps(record, sort_keys=True))
    assert doctored == 1
    store.objects[key] = gziplib.compress(
        ("\n".join(rewritten) + "\n").encode("utf-8"), mtime=0
    )
    snapshot = db.get(models.CampaignFinanceFilingSnapshot, first.snapshot_id)
    snapshot.compressed_hash = hashlib.sha256(store.objects[key]).hexdigest()
    db.commit()

    with pytest.raises(
        filings.CampaignFinanceFilingsRefusal, match="no longer reproduces"
    ) as raised:
        run(
            db,
            board,
            store,
            publish_hash=first.record_set_hash,
            waive=["previous_snapshot_to_compare_against"],
            decision="test",
        )
    assert "does not hash to the fingerprint recorded on it" in str(raised.value)


def test_the_archive_compresses_identically_whatever_the_file_is_called(
    tmp_path,
) -> None:
    """Without ``mtime=0`` and ``filename=""`` the same run hashes differently twice."""
    hashes = set()
    for name in ("a.jsonl.gz", "b.jsonl.gz"):
        archive = filings.ResponseArchive(str(tmp_path / name))
        archive.write(
            "test",
            filings.Response(
                url="http://example.test",
                form={"id": "1"},
                status_code=200,
                body=b'{"tabcontent":"x"}',
                content_hash="deadbeef",
                started_at=datetime(2026, 8, 12, tzinfo=UTC),
                completed_at=datetime(2026, 8, 12, tzinfo=UTC),
            ),
        )
        hashes.add(archive.close()[0])
    assert len(hashes) == 1


# --- Publishing and replacing ------------------------------------------------


def test_a_first_run_quarantines_and_publishes_only_when_its_hash_is_named(
    db, board, store
) -> None:
    first = run(db, board, store)
    assert first.blocked
    assert checks_of(first)["previous_snapshot_to_compare_against"].status == "failed"
    assert db.scalars(select(models.CampaignFinanceFiling)).all() == []

    published = run(
        db,
        board,
        store,
        publish_hash=first.record_set_hash,
        waive=["previous_snapshot_to_compare_against"],
        decision="test",
    )
    assert not published.blocked
    assert figures_of(db, published.snapshot_id, "11880", 2025)["total_receipts"] == (
        Decimal("13900.48")
    )
    snapshot = db.get(models.CampaignFinanceFilingSnapshot, published.snapshot_id)
    assert snapshot.status is models.CampaignFinanceSnapshotStatus.loaded
    assert filings.live_filings_snapshot(db).id == published.snapshot_id


def test_running_it_twice_on_unchanged_figures_publishes_nothing_new(
    db, board, store
) -> None:
    published = publish_first(db, board, store)
    again = run(db, board, store)
    assert again.unchanged
    assert filings.live_filings_snapshot(db).id == published.snapshot_id
    assert (
        db.scalar(
            select(models.CampaignFinanceFilingSnapshot.id).where(
                models.CampaignFinanceFilingSnapshot.record_set_hash
                == again.record_set_hash
            )
        )
        == published.snapshot_id
    )


def test_a_figure_changing_makes_a_new_snapshot_and_replaces_the_old_one(
    db, board, store
) -> None:
    first = publish_first(db, board, store)
    board.amount_overrides[("11880", 2025)] = {
        "Individuals contributions": "$13,000.00"
    }
    second = run(db, board, store)
    assert not second.blocked, second.summary()
    assert second.snapshot_id != first.snapshot_id
    assert filings.live_filings_snapshot(db).id == second.snapshot_id
    assert figures_of(db, second.snapshot_id, "11880", 2025)[
        "individuals_contributions"
    ] == Decimal("13000.00")


def test_the_replaced_snapshot_keeps_its_rows_for_one_generation_then_loses_them(
    db, board, store
) -> None:
    """A reader resolves the live snapshot in one statement and its rows in the next.

    Deleting the previous rows the instant a new set lands hands a request that
    started moments earlier zero rows, which a page renders as "this committee
    reported nothing".
    """
    first = publish_first(db, board, store)
    board.amount_overrides[("11880", 2025)] = {
        "Individuals contributions": "$13,001.00"
    }
    second = run(db, board, store)
    assert not second.blocked
    assert figures_of(db, first.snapshot_id, "11880", 2025)

    board.amount_overrides[("11880", 2025)] = {
        "Individuals contributions": "$13,002.00"
    }
    third = run(db, board, store)
    assert not third.blocked
    assert (
        db.get(models.CampaignFinanceFilingSnapshot, first.snapshot_id).status
        is models.CampaignFinanceSnapshotStatus.pruned
    )
    assert (
        db.scalars(
            select(models.CampaignFinanceFiling).where(
                models.CampaignFinanceFiling.snapshot_id == first.snapshot_id
            )
        ).all()
        == []
    )
    # And the one it just replaced still has its rows.
    assert figures_of(db, second.snapshot_id, "11880", 2025)


def test_publishing_refuses_a_run_older_than_the_live_snapshot(
    db, board, store
) -> None:
    publish_first(db, board, store)
    stale = filings.FilingsRun(
        years=[2025],
        segments=[(2024, 2025)],
        fetch_started_at=datetime.now(UTC) - timedelta(days=1),
    )
    # A different set of figures: the live set itself is already published, which is
    # not a refusal (see the duplicate-import test).
    stale.snapshot_id = uuid.uuid4()
    stale.record_set_hash = "a-different-set"
    with pytest.raises(filings.CampaignFinanceFilingsRefusal, match="older"):
        filings.publish_filings(db, stale, ingestion_run_id=None, notes=None)


def test_a_dry_run_writes_nothing(db, board, store) -> None:
    result = run(db, board, store, dry_run=True)
    assert result.filings
    assert db.scalars(select(models.CampaignFinanceFilingSnapshot)).all() == []
    assert store.objects == {}


# --- What must stop a run ----------------------------------------------------


def test_a_directory_list_answering_the_literal_false_stops_the_run(
    db, board, store
) -> None:
    board.directory_returns_false.add(FilerKind.party_unit)
    result = run(db, board, store, publish_hash="anything", decision="test")
    assert result.blocked
    assert checks_of(result)["every_registered_filer_list_was_read"].status == "failed"
    assert checks_of(result)["every_response_was_read"].status == "failed"


def test_a_whole_filer_kind_coming_back_empty_stops_even_with_a_named_hash(
    db, board, store
) -> None:
    """This is the wrong-viewer failure, and it is why the ceiling is not waivable.

    Asking the wrong viewer for a filer's kind returns 200 with no table, so a broken
    kind mapping reads as nobody of that kind having reported anything. Checked per
    kind rather than across the run: empty answers are ordinary and their share is
    nowhere near uniform, so a run-wide ceiling could hide one kind going dark behind
    two healthy ones.
    """
    board.empty_filers.update(
        row["RegisteredEntityID"]
        for row in DIRECTORY_ROWS[FilerKind.candidate_committee]
    )
    result = run(db, board, store)
    check = checks_of(result)["no_filer_kind_came_back_mostly_empty"]
    assert check.status == "failed"
    assert "candidate_committee" in check.detail
    waived = run(
        db,
        board,
        store,
        publish_hash=result.record_set_hash,
        waive=["previous_snapshot_to_compare_against"],
        decision="test",
    )
    assert checks_of(waived)["no_filer_kind_came_back_mostly_empty"].status == "failed"
    assert waived.blocked


def test_one_filer_of_a_kind_coming_back_empty_is_ordinary(db, board, store) -> None:
    """Measured across all 1,603 registered filers, 21.7% of asked-for filer-years
    legitimately come back empty, and 46.3% for candidate committees in one year."""
    board.empty_filers.add("18999")
    result = run(db, board, store)
    check = checks_of(result)["no_filer_kind_came_back_mostly_empty"]
    assert check.status == "passed", check.detail
    assert "candidate_committee 25.0% empty" in check.detail


def test_naming_a_hash_never_waives_a_structural_check(db, board, store) -> None:
    board.extra_label = "Cryptocurrency contributions"
    result = run(db, board, store)
    waived = run(
        db,
        board,
        store,
        publish_hash=result.record_set_hash,
        waive=["previous_snapshot_to_compare_against"],
        decision="test",
    )
    assert checks_of(waived)["every_response_was_read"].status == "failed"
    assert waived.blocked


def test_a_pinned_figure_changing_stops_the_run_and_says_why(db, board, store) -> None:
    """The canary for a silently changed amendment-resolution rule."""
    published = publish_first(db, board, store)
    assert (
        checks_of(published)["standing_test_filer_years_still_match"].status == "passed"
    )
    board.amount_overrides[("11880", 2025)] = {"Total receipts": "$99,999.00"}
    result = run(db, board, store)
    check = checks_of(result)["standing_test_filer_years_still_match"]
    assert check.status == "failed"
    assert "amended a closed year" in check.detail


def test_a_filer_year_losing_its_figures_stops_the_run(db, board, store) -> None:
    publish_first(db, board, store)
    board.empty_filers.add("18999")
    result = run(db, board, store)
    check = checks_of(result)["no_published_filer_year_lost_its_figures"]
    assert check.status == "failed"
    assert "18999" in check.detail


def test_a_run_narrowed_to_filers_the_directory_does_not_list_says_so(
    db, board, store
) -> None:
    result = run(db, board, store, dry_run=True, only_filers=["11880", "404404"])
    assert any("404404" in error for error in result.errors)
    assert checks_of(result)["every_response_was_read"].status == "failed"


def test_a_narrowed_run_does_not_claim_to_have_checked_the_pinned_figures_it_skipped(
    db, board, store
) -> None:
    result = run(db, board, store, dry_run=True, only_filers=["11880"])
    check = checks_of(result)["standing_test_filer_years_still_match"]
    # not_run, never passed: with only some canaries applicable the check compared less
    # than it claims to, and summary() prints only what did not pass, so "passed" would
    # have hidden the line saying so.
    assert check.status == "not_run"
    assert "did not fire" in check.detail
    # And the missing-from-the-directory check does not fire on a narrowed run, because
    # not asking about a filer is not the same as the Board having dropped it.
    assert "every_pinned_filer_is_still_in_the_directory" not in checks_of(result)


# --- What Codex found at max reasoning effort --------------------------------
#
# 6 defects, every one a way a figure that misstates a named committee's money reached
# publication with every check reporting success. Each has a test here because each was
# invisible to the 57 tests that already passed.


def test_a_block_whose_coverage_date_is_not_in_its_own_year_stops_the_read(
    board,
) -> None:
    """The one that poisons everything downstream.

    A block labelled 2025 reporting through 31 December 2024 parses perfectly. The
    reconciliation then bounds our 2025 rows at a 2024 date, finds none inside it, and
    skips that committee — while reporting that it passed. Measured across all 3,630
    filer-years the Board served, every coverage date falls inside its own block's year,
    so this is a contract the source keeps.
    """
    board.reported_through[("11880", 2025)] = "12/31/2024"
    tab = filings.parse_financial_tab(
        board.financial_payload("11880", (2024, 2025)),
        FilerKind.candidate_committee,
        [2024, 2025],
    )
    assert any("which is not in 2025" in error for error in tab.errors)


def test_a_narrowed_run_cannot_publish_at_all(db, board, store) -> None:
    """The worst of the 6.

    Publishing replaces the whole live set, so a 2-filer run would make those 2 filers
    every committee we hold a reported total for — and the per-kind empty-answer guard
    cannot see it, because a kind nobody asked about contributes nothing to its own
    share. Refused before any request is spent rather than at the end.
    """
    with pytest.raises(filings.CampaignFinanceFilingsRefusal, match="only-filers"):
        run(db, board, store, only_filers=["11880"])
    assert db.scalars(select(models.CampaignFinanceFilingSnapshot)).all() == []
    assert store.objects == {}
    # And a named hash cannot buy its way past it either.
    with pytest.raises(filings.CampaignFinanceFilingsRefusal, match="only-filers"):
        run(
            db,
            board,
            store,
            only_filers=["11880"],
            publish_hash="anything",
            decision="test",
        )
    # A narrowed dry run is exactly what the flag is for, and still works.
    checked = run(db, board, store, dry_run=True, only_filers=["11880"])
    assert {filing.registration_number for filing in checked.filings} == {"11880"}


@pytest.mark.parametrize(
    "change",
    [
        "years",
        "reported_through",
        "termination_date",
        "served_label",
        "empty_filer",
        "catalogue_cutoff",
    ],
)
def test_two_runs_differing_in_any_stored_fact_do_not_share_one_identity(
    db, board, store, change
) -> None:
    """An equal record hash is what makes a run reuse an earlier snapshot's archive.

    So anything the hash leaves out is a fact that can differ between the two while the
    reuse still happens, and then the older archive's rows are written under the newer
    run's scope. The amount-only version hashed all 6 of these identically.
    """
    first = run(db, board, store, dry_run=True)
    if change == "years":
        second = run(db, board, store, dry_run=True, years=[2025])
    elif change == "reported_through":
        board.reported_through[("11880", 2025)] = "6/30/2025"
        second = run(db, board, store, dry_run=True)
    elif change == "termination_date":
        monkeyed = [dict(row) for row in DIRECTORY_ROWS[FilerKind.candidate_committee]]
        monkeyed[0]["TerminationDate"] = "2026-07-01 00:00:00.000"
        DIRECTORY_ROWS[FilerKind.candidate_committee] = monkeyed
        try:
            second = run(db, board, store, dry_run=True)
        finally:
            DIRECTORY_ROWS[FilerKind.candidate_committee] = [
                {
                    **row,
                    "TerminationDate": None if index == 0 else row["TerminationDate"],
                }
                for index, row in enumerate(monkeyed)
            ]
    elif change == "served_label":
        board.reported_through[("20008", 2024)] = "11/16/2024"
        second = run(db, board, store, dry_run=True)
    elif change == "empty_filer":
        board.empty_filers.add("18999")
        second = run(db, board, store, dry_run=True)
    else:
        board.null_amendments = True
        second = run(db, board, store, dry_run=True)
    assert first.record_set_hash
    assert second.record_set_hash
    assert first.record_set_hash != second.record_set_hash, change


# --- What the download loader reads ------------------------------------------


def test_the_context_gives_the_download_loader_the_totals_dates_and_special_years(
    db, board, store
) -> None:
    board.special_election_filers.add("18999")
    published = publish_first(db, board, store)
    context = filings.filings_context(db)
    assert context is not None
    assert context.snapshot_id == published.snapshot_id
    assert "20008" in context.known_registrations
    # A candidate's reported contributions are the 5 contributor-type lines summed, not
    # total receipts, which also carries subsidy and miscellaneous income.
    assert context.reported_contributions[("11880", 2025)] == Decimal("13875.00")
    # A party unit's are its single combined line.
    assert context.reported_contributions[("20008", 2025)] == Decimal("748643.94")
    assert context.reported_through[("11880", 2025)] == date(2025, 12, 31)
    assert ("18999", 2025) in context.special_election_filer_years
    # And a filer-year the route cannot speak for is left out of the cutoffs entirely,
    # so no comparison is even attempted for it.
    assert ("18999", 2025) not in context.contribution_cutoffs()
    assert ("11880", 2025) in context.contribution_cutoffs()


def test_the_context_is_none_when_nothing_is_published(db) -> None:
    assert filings.filings_context(db) is None


def test_a_registration_number_in_two_lists_is_an_error_not_a_coin_toss(
    db, board, store, monkeypatch
) -> None:
    """Its kind decides which viewer answers for it, and the wrong one returns nothing."""
    monkeypatch.setitem(
        DIRECTORY_ROWS,
        FilerKind.party_unit,
        DIRECTORY_ROWS[FilerKind.party_unit]
        + [
            {
                "RegisteredEntityFullName": "Marty, John Senate Committee",
                "RegisteredEntityID": "11880",
                "RegistrationDate": "1994-01-01 00:00:00.000",
                "TerminationDate": None,
            }
        ],
    )
    result = run(db, board, store, dry_run=True)
    assert any(
        "more than one registered filer list" in error for error in result.errors
    )


# --- A committee that leaves the register is retained (D1, #2344) ----------------


def refresh(db, board: FakeBoard, store: MemoryStore) -> filings.FilingsRun:
    """One refresh, published. The fixture holds 6 filers, so dropping 1 is a 17% fall
    that trips the count bands a 1,603-filer register never would; an operator names
    the hash, exactly as for a first run. Whether the lost-figures check passed is
    asserted on the first pass, where nothing is waived."""
    first = run(db, board, store)
    if not first.blocked:
        return first
    assert {check.name for check in first.blocked} <= set(BAND_WAIVERS), first.summary()
    assert checks_of(first)["no_published_filer_year_lost_its_figures"].status == (
        "passed"
    ), first.summary()
    published = run(
        db,
        board,
        store,
        publish_hash=first.record_set_hash,
        waive=BAND_WAIVERS,
        decision="test: refresh",
    )
    assert not published.blocked, published.summary()
    return published


def _filer_row(db, snapshot_id, registration: str) -> models.CampaignFinanceFiler:
    return db.scalars(
        select(models.CampaignFinanceFiler).where(
            models.CampaignFinanceFiler.snapshot_id == snapshot_id,
            models.CampaignFinanceFiler.registration_number == registration,
        )
    ).one()


def test_a_filer_dropped_from_the_register_is_retained_through_2_refreshes(
    db, board, store
) -> None:
    """The Board drops a terminated committee off its current list. Its page, rows,
    figures, report versions and copy date stay ours, dated to the day the Board
    answered about it, through this refresh and the next."""
    first = publish_first(db, board, store)
    first_snapshot = db.get(models.CampaignFinanceFilingSnapshot, first.snapshot_id)
    before = _filer_row(db, first.snapshot_id, "18999")
    assert before.retained_from_snapshot_id is None
    assert before.captured_at == first_snapshot.fetch_completed_at
    reports_before = db.scalars(
        select(models.CampaignFinanceFilingReport).where(
            models.CampaignFinanceFilingReport.snapshot_id == first.snapshot_id,
            models.CampaignFinanceFilingReport.registration_number == "18999",
        )
    ).all()
    figures_before = figures_of(db, first.snapshot_id, "18999", 2025)
    assert reports_before and figures_before

    board.dropped_filers.add("18999")
    board.amount_overrides[("11880", 2025)] = {"Individuals contributions": "$1.00"}
    second = refresh(db, board, store)
    assert second.published
    # Not lost: the lost-figures check reads the dropped filer as retained.
    assert checks_of(second)["no_published_filer_year_lost_its_figures"].status == (
        "passed"
    )
    retained = checks_of(second)["former_filers_retained_with_their_own_copy_dates"]
    assert retained.status == "passed"
    assert "1 published filer(s) are no longer on the Board's register" in (
        retained.detail
    )
    assert "1 with a termination date the Board supplies" in retained.detail
    assert second.retained == ["18999"]
    kept = _filer_row(db, second.snapshot_id, "18999")
    assert kept.retained_from_snapshot_id == first.snapshot_id
    assert kept.captured_at == first_snapshot.fetch_completed_at
    assert kept.termination_date == date(2026, 7, 28)
    assert figures_of(db, second.snapshot_id, "18999", 2025) == figures_before
    assert len(
        db.scalars(
            select(models.CampaignFinanceFilingReport).where(
                models.CampaignFinanceFilingReport.snapshot_id == second.snapshot_id,
                models.CampaignFinanceFilingReport.registration_number == "18999",
            )
        ).all()
    ) == len(reports_before)
    # Fresh filers carry this run's own date and no retention marker.
    fresh = _filer_row(db, second.snapshot_id, "11880")
    assert fresh.retained_from_snapshot_id is None
    assert (
        fresh.captured_at
        == db.get(
            models.CampaignFinanceFilingSnapshot, second.snapshot_id
        ).fetch_completed_at
    )

    board.amount_overrides[("11880", 2025)] = {"Individuals contributions": "$2.00"}
    third = refresh(db, board, store)
    again = _filer_row(db, third.snapshot_id, "18999")
    # Still pointing at the run that captured it, still dated to that day.
    assert again.retained_from_snapshot_id == first.snapshot_id
    assert again.captured_at == first_snapshot.fetch_completed_at
    assert figures_of(db, third.snapshot_id, "18999", 2025) == figures_before
    # The snapshot's own filer count is what the register listed, not what it holds.
    assert db.get(
        models.CampaignFinanceFilingSnapshot, third.snapshot_id
    ).filer_count == len(DIRECTORY_ROWS[FilerKind.candidate_committee]) - 1 + len(
        DIRECTORY_ROWS[FilerKind.party_unit]
    ) + len(DIRECTORY_ROWS[FilerKind.political_committee_or_fund])
    assert (
        db.get(models.CampaignFinanceFilingSnapshot, third.snapshot_id).measurements[
            "retained_former_filers"
        ]
        == 1
    )


@pytest.mark.parametrize("compared_against_previous", [True, False])
def test_a_duplicate_import_finishing_late_leaves_the_live_register_alone(
    db, board, store, compared_against_previous
) -> None:
    """2 imports of the same figures share 1 snapshot. When one publishes it while the
    other is still running, the late one finds its own snapshot already live and writes
    nothing. Rewriting it would replace the rows readers are using and drop the filers
    kept from earlier registers, because retention only runs when the live snapshot
    and the new one differ. It is not an error either: the figures are on the site."""
    first = publish_first(db, board, store)
    board.dropped_filers.add("18999")
    board.amount_overrides[("11880", 2025)] = {"Individuals contributions": "$1.00"}
    late = refresh(db, board, store)
    assert late.published and late.retained == ["18999"]

    def rows_of(table):
        # A row's transaction stamp changes whenever it is deleted and written again.
        return set(
            db.execute(
                text(f"SELECT xmin::text FROM {table} WHERE snapshot_id = :s"),
                {"s": late.snapshot_id},
            ).scalars()
        )

    tables = ("cf_filer", "cf_filing_report", "cf_filing")
    before = {table: rows_of(table) for table in tables}
    late.published = False
    late.unchanged = False

    published_id = filings.publish_filings(
        db,
        late,
        ingestion_run_id=None,
        notes=None,
        expected_baseline_snapshot_id=(
            first.snapshot_id if compared_against_previous else None
        ),
    )

    assert {table: rows_of(table) for table in tables} == before
    kept = _filer_row(db, late.snapshot_id, "18999")
    assert kept.retained_from_snapshot_id == first.snapshot_id
    assert published_id == late.snapshot_id
    assert filings.live_filings_snapshot(db).id == late.snapshot_id
    assert late.unchanged and not late.published


def test_a_retained_filer_takes_its_date_from_the_recent_terminations_list(
    db, board, store
) -> None:
    """Action 4 Liberty PAC's shape: listed with no date, then gone, then named on the
    Board's recent-terminations list. The list's date is the one the page gets."""
    board.undated_filers.add("18999")
    first = publish_first(db, board, store)
    assert _filer_row(db, first.snapshot_id, "18999").termination_date is None

    board.dropped_filers.add("18999")
    board.terminations[FilerKind.candidate_committee] = [
        {
            "RegisteredEntityFullName": "Closed, Casey House Committee",
            "RegisteredEntityID": "18999",
            "Party": "DFL",
            "District": "1A",
            "RegistrationDate": "2022-01-01 00:00:00.000",
            "TerminationDate": "2026-08-19 00:00:00.000",
            "DistrictKey": "1A",
            "CandidateFullName": "Closed, Casey",
            "OfficeKey": "House",
        }
    ]
    second = refresh(db, board, store)
    assert second.recent_terminations == {"18999": date(2026, 8, 19)}
    kept = _filer_row(db, second.snapshot_id, "18999")
    assert kept.termination_date == date(2026, 8, 19)
    assert kept.retained_from_snapshot_id == first.snapshot_id
    assert "1 with a termination date the Board supplies" in (
        checks_of(second)["former_filers_retained_with_their_own_copy_dates"].detail
    )


def test_a_retained_filer_nobody_dates_is_reported_as_no_longer_listed(
    db, board, store
) -> None:
    board.undated_filers.add("18999")
    first = publish_first(db, board, store)
    board.dropped_filers.add("18999")
    board.amount_overrides[("11880", 2025)] = {"Individuals contributions": "$1.00"}
    second = refresh(db, board, store)
    detail = checks_of(second)[
        "former_filers_retained_with_their_own_copy_dates"
    ].detail
    assert "0 with a termination date the Board supplies" in detail
    assert "1 no longer listed with no date (18999)" in detail
    kept = _filer_row(db, second.snapshot_id, "18999")
    assert kept.termination_date is None
    assert kept.retained_from_snapshot_id == first.snapshot_id


def test_an_unreadable_terminations_list_blocks_nothing_and_is_named(
    db, board, store
) -> None:
    """The party-unit list errored on the Board's side on 23 Sep 2026. A retained
    committee loses its date, never the run."""
    board.undated_filers.add("18999")
    publish_first(db, board, store)
    board.terminations_status[FilerKind.party_unit] = 500
    board.dropped_filers.add("18999")
    board.amount_overrides[("11880", 2025)] = {"Individuals contributions": "$1.00"}
    second = refresh(db, board, store)
    assert second.termination_list_errors == [
        "the recent-ptu-terminations list answered HTTP 500"
    ]
    assert "Termination lists not read" in (
        checks_of(second)["former_filers_retained_with_their_own_copy_dates"].detail
    )


def test_the_recent_terminations_are_in_the_record_hash_and_the_archive(
    db, board, store
) -> None:
    """A newly dated termination is a change worth publishing, so it is hashed; and a
    stored set rebuilt from its archive reproduces that hash, terminations included."""
    first = publish_first(db, board, store)
    board.terminations[FilerKind.candidate_committee] = [
        {
            "RegisteredEntityFullName": "Gone, Committee",
            "RegisteredEntityID": "40404",
            "RegistrationDate": "2020-01-01 00:00:00.000",
            "TerminationDate": "2026-09-01 00:00:00.000",
        }
    ]
    second = run(db, board, store)
    assert second.record_set_hash != first.record_set_hash
    assert not second.unchanged
    # The publish path rebuilds from the kept archive (the hash was on file after the
    # quarantine-free first pass through record_filings_fetch), so getting here with
    # the same hash proves the archive's terminations lines reproduce it.
    assert second.published, second.summary()
    republished = filings.publish_stored_filings(
        db,
        second.record_set_hash,
        store=store,
        waive=["previous_snapshot_to_compare_against"],
        decision="test",
        log=lambda message: None,
    )
    assert republished.record_set_hash == second.record_set_hash


# --- Named waivers, and a lost filer-year keeps its figures (Codex on #2344) --------


def test_a_lost_filer_year_blocks_until_its_exact_pair_is_waived_then_is_retained(
    db, board, store
) -> None:
    """Harding, Zac Gov Committee's shape: still listed, reports still catalogued, and
    the Board's figures route answers "Data not available". Unwaived it blocks; waived
    as the wrong pair it blocks; waived as the exact pair it publishes and the last
    figures stay, dated to when they were read and pointing at the snapshot that read
    them, beside the other years read today."""
    first = publish_first(db, board, store)
    first_snapshot = db.get(models.CampaignFinanceFilingSnapshot, first.snapshot_id)
    before = figures_of(db, first.snapshot_id, "18999", 2025)
    assert before

    board.empty_filers.add("18999")
    board.amount_overrides[("11880", 2025)] = {"Individuals contributions": "$1.00"}
    blocked = run(db, board, store)
    check = checks_of(blocked)["no_published_filer_year_lost_its_figures"]
    assert check.status == "failed"
    assert "18999 2024" in check.detail and "18999 2025" in check.detail

    wrong = run(
        db,
        board,
        store,
        publish_hash=blocked.record_set_hash,
        waive=[*BAND_WAIVERS, "no_published_filer_year_lost_its_figures:18999/2025"],
        decision="test",
    )
    assert wrong.blocked
    assert "Not waived: no_published_filer_year_lost_its_figures:18999/2024" in (
        checks_of(wrong)["no_published_filer_year_lost_its_figures"].detail
    )

    published = run(
        db,
        board,
        store,
        publish_hash=blocked.record_set_hash,
        waive=[
            *BAND_WAIVERS,
            "no_published_filer_year_lost_its_figures:18999/2024",
            "no_published_filer_year_lost_its_figures:18999/2025",
        ],
        decision="test: https://github.com/alethical-org/alethical/issues/2344#example",
    )
    assert published.published, published.summary()
    assert published.retained_filer_years == [("18999", 2024), ("18999", 2025)]
    assert figures_of(db, published.snapshot_id, "18999", 2025) == before
    kept = db.scalars(
        select(models.CampaignFinanceFiling).where(
            models.CampaignFinanceFiling.snapshot_id == published.snapshot_id,
            models.CampaignFinanceFiling.registration_number == "18999",
            models.CampaignFinanceFiling.filing_year == 2025,
        )
    ).one()
    assert kept.retained_from_snapshot_id == first.snapshot_id
    assert kept.captured_at == first_snapshot.fetch_completed_at
    fresh = db.scalars(
        select(models.CampaignFinanceFiling).where(
            models.CampaignFinanceFiling.snapshot_id == published.snapshot_id,
            models.CampaignFinanceFiling.registration_number == "11880",
            models.CampaignFinanceFiling.filing_year == 2025,
        )
    ).one()
    assert fresh.retained_from_snapshot_id is None
    assert fresh.captured_at == (
        db.get(
            models.CampaignFinanceFilingSnapshot, published.snapshot_id
        ).fetch_completed_at
    )
    snapshot = db.get(models.CampaignFinanceFilingSnapshot, published.snapshot_id)
    assert snapshot.measurements["retained_filer_years"] == ["18999/2024", "18999/2025"]
    assert "waivers named: " in snapshot.measurements["notes"]
    assert (
        "operator's decision: test: https://github.com"
        in snapshot.measurements["notes"]
    )
    assert "compared against filings snapshot " in snapshot.measurements["notes"]

    # Carried forward on the next 2 refreshes without a new waiver: still empty at the
    # Board, still dated to the first read, and no longer "lost".
    for amount in ("$2.00", "$3.00"):
        board.amount_overrides[("11880", 2025)] = {"Individuals contributions": amount}
        again = run(db, board, store)
        lost_again = checks_of(again)["no_published_filer_year_lost_its_figures"]
        assert lost_again.status == "passed", again.summary()
        assert "2 retained filer-year(s)" in lost_again.detail
        if again.blocked:
            again = run(
                db,
                board,
                store,
                publish_hash=again.record_set_hash,
                waive=BAND_WAIVERS,
                decision="test",
            )
        assert again.published, again.summary()
        carried = db.scalars(
            select(models.CampaignFinanceFiling).where(
                models.CampaignFinanceFiling.snapshot_id == again.snapshot_id,
                models.CampaignFinanceFiling.registration_number == "18999",
                models.CampaignFinanceFiling.filing_year == 2025,
            )
        ).one()
        assert carried.retained_from_snapshot_id == first.snapshot_id
        assert carried.captured_at == first_snapshot.fetch_completed_at
        assert figures_of(db, again.snapshot_id, "18999", 2025) == before

    # And the moment the Board serves figures again, the fresh ones replace the copy.
    board.empty_filers.discard("18999")
    board.amount_overrides[("18999", 2025)] = {"Individuals contributions": "$9.00"}
    back = run(db, board, store)
    if back.blocked:
        back = run(
            db,
            board,
            store,
            publish_hash=back.record_set_hash,
            waive=BAND_WAIVERS,
            decision="test",
        )
    assert back.published, back.summary()
    replaced = db.scalars(
        select(models.CampaignFinanceFiling).where(
            models.CampaignFinanceFiling.snapshot_id == back.snapshot_id,
            models.CampaignFinanceFiling.registration_number == "18999",
            models.CampaignFinanceFiling.filing_year == 2025,
        )
    ).one()
    assert replaced.retained_from_snapshot_id is None
    assert figures_of(db, back.snapshot_id, "18999", 2025)[
        "individuals_contributions"
    ] == (Decimal("9.00"))


def test_restoring_a_dropped_filer_year_copies_the_newest_held_figures_with_their_date(
    db, board, store
) -> None:
    """The one-time forward correction for a filer-year dropped before retention
    existed: put back into the published snapshot, dated to the read that produced
    it, refusing a pair already present, and reversible by deleting the copied rows."""
    first = publish_first(db, board, store)
    first_snapshot = db.get(models.CampaignFinanceFilingSnapshot, first.snapshot_id)
    before = figures_of(db, first.snapshot_id, "18999", 2025)

    # The dropped pair: published without 18999's figures under an explicit waiver of
    # the old kind (simulated by deleting the retained copy after publishing).
    board.empty_filers.add("18999")
    board.amount_overrides[("11880", 2025)] = {"Individuals contributions": "$1.00"}
    blocked = run(db, board, store)
    published = run(
        db,
        board,
        store,
        publish_hash=blocked.record_set_hash,
        waive=[
            *BAND_WAIVERS,
            "no_published_filer_year_lost_its_figures:18999/2024",
            "no_published_filer_year_lost_its_figures:18999/2025",
        ],
        decision="test",
    )
    assert published.published
    db.execute(
        delete(models.CampaignFinanceFiling).where(
            models.CampaignFinanceFiling.snapshot_id == published.snapshot_id,
            models.CampaignFinanceFiling.registration_number == "18999",
        )
    )
    db.commit()
    assert (
        db.scalars(
            select(models.CampaignFinanceFiling).where(
                models.CampaignFinanceFiling.snapshot_id == published.snapshot_id,
                models.CampaignFinanceFiling.registration_number == "18999",
            )
        ).first()
        is None
    )

    with pytest.raises(filings.CampaignFinanceFilingsRefusal, match="--decision"):
        filings.restore_lost_filer_years(db, [("18999", 2025)], decision="")
    with pytest.raises(filings.CampaignFinanceFilingsRefusal, match="already carries"):
        filings.restore_lost_filer_years(db, [("11880", 2025)], decision="t")

    from alethical.pipeline import campaign_finance_refresh as refresh

    refresh.state_update(
        db, delete_keys=[refresh.RECHECK_PENDING_KEY, refresh.CLEARING_PENDING_KEY]
    )
    restored = filings.restore_lost_filer_years(
        db,
        [("18999", 2025), ("40404", 2025)],
        decision="test: put back",
        log=lambda m: None,
    )
    assert restored == 1  # 40404 is held nowhere, so there was nothing to restore
    assert refresh.state_get(db, refresh.RECHECK_PENDING_KEY)[
        "filings_snapshot_id"
    ] == str(published.snapshot_id)
    assert refresh.state_get(db, refresh.CLEARING_PENDING_KEY)

    assert figures_of(db, published.snapshot_id, "18999", 2025) == before
    row = db.scalars(
        select(models.CampaignFinanceFiling).where(
            models.CampaignFinanceFiling.snapshot_id == published.snapshot_id,
            models.CampaignFinanceFiling.registration_number == "18999",
        )
    ).one()
    assert row.retained_from_snapshot_id == first.snapshot_id
    assert row.captured_at == first_snapshot.fetch_completed_at
    live = db.get(models.CampaignFinanceFilingSnapshot, published.snapshot_id)
    assert live.measurements["restored_filer_years"] == ["18999/2025", "40404/2025"]
    assert "test: put back" in live.measurements["notes"]


def test_a_termination_date_names_its_source(db, board, store) -> None:
    """A date the current list carried says so; a date read from the recent-terminations
    list names the snapshot whose archive holds that list, so it never appears
    supported by the older register row alone."""
    first = publish_first(db, board, store)
    listed = _filer_row(db, first.snapshot_id, "18999")
    assert listed.termination_date == date(2026, 7, 28)
    assert listed.termination_source == "register"
    assert _filer_row(db, first.snapshot_id, "11880").termination_source is None

    board.undated_filers.add("18999")
    second = refresh(db, board, store)
    assert _filer_row(db, second.snapshot_id, "18999").termination_source is None

    board.dropped_filers.add("18999")
    board.terminations[FilerKind.candidate_committee] = [
        {
            "RegisteredEntityFullName": "Closed, Casey House Committee",
            "RegisteredEntityID": "18999",
            "Party": "DFL",
            "District": "1A",
            "RegistrationDate": "2022-01-01 00:00:00.000",
            "TerminationDate": "2026-08-19 00:00:00.000",
            "DistrictKey": "1A",
            "CandidateFullName": "Closed, Casey",
            "OfficeKey": "House",
        }
    ]
    third = refresh(db, board, store)
    kept = _filer_row(db, third.snapshot_id, "18999")
    assert kept.termination_date == date(2026, 8, 19)
    assert kept.termination_source == f"recent-terminations-list:{third.snapshot_id}"
    # Carried unchanged on the next refresh, still naming the list's snapshot.
    board.amount_overrides[("11880", 2025)] = {"Individuals contributions": "$7.00"}
    fourth = refresh(db, board, store)
    assert _filer_row(db, fourth.snapshot_id, "18999").termination_source == (
        f"recent-terminations-list:{third.snapshot_id}"
    )


def test_publishing_a_stored_hash_needs_a_decision_and_waives_only_named_checks(
    db, board, store
) -> None:
    first = run(db, board, store)
    assert first.blocked
    with pytest.raises(filings.CampaignFinanceFilingsRefusal, match="--decision"):
        filings.publish_stored_filings(
            db, first.record_set_hash, store=store, log=lambda message: None
        )
    unnamed = filings.publish_stored_filings(
        db, first.record_set_hash, store=store, decision="t", log=lambda message: None
    )
    assert unnamed.blocked
    assert "Not waived: previous_snapshot_to_compare_against" in (
        checks_of(unnamed)["previous_snapshot_to_compare_against"].detail
    )
    named = filings.publish_stored_filings(
        db,
        first.record_set_hash,
        store=store,
        waive=["previous_snapshot_to_compare_against"],
        decision="t",
        log=lambda message: None,
    )
    assert named.published


@pytest.mark.parametrize(
    "changed_field", ["effective_amendment_index", "special_election"]
)
def test_a_report_documents_filed_date_survives_the_next_refresh_unless_its_version_changed(
    db, board, store, changed_field
) -> None:
    """The filing date is read off the report document by a separate pass and is a
    fact about that document, so the next snapshot keeps it for the same document
    version and starts blank for a new version. 3,735 dates were lost on 23 Sep 2026
    before this."""
    first = publish_first(db, board, store)
    reports = db.scalars(
        select(models.CampaignFinanceFilingReport).where(
            models.CampaignFinanceFilingReport.snapshot_id == first.snapshot_id,
            models.CampaignFinanceFilingReport.registration_number == "11880",
        )
    ).all()
    assert len(reports) >= 2
    reports[0].filed_date = date(2026, 7, 24)
    reports[1].filed_date = date(2026, 4, 14)
    db.commit()
    kept_key = (reports[0].filing_year, reports[0].report_type)
    changed_key = (reports[1].filing_year, reports[1].report_type)

    board.amount_overrides[("11880", 2025)] = {"Individuals contributions": "$1.00"}
    board.amended_reports = getattr(board, "amended_reports", set())
    second = refresh(db, board, store)
    after = {
        (row.filing_year, row.report_type): row
        for row in db.scalars(
            select(models.CampaignFinanceFilingReport).where(
                models.CampaignFinanceFilingReport.snapshot_id == second.snapshot_id,
                models.CampaignFinanceFilingReport.registration_number == "11880",
            )
        ).all()
    }
    assert after[kept_key].filed_date == date(2026, 7, 24)
    assert after[changed_key].filed_date == date(2026, 4, 14)
    # Different versions and special-election editions are different documents.
    row = after[changed_key]
    if changed_field == "special_election":
        row.special_election = not row.special_election
    else:
        row.effective_amendment_index = (row.effective_amendment_index or 0) + 1
    db.commit()
    board.amount_overrides[("11880", 2025)] = {"Individuals contributions": "$2.00"}
    third = refresh(db, board, store)
    again = {
        (row.filing_year, row.report_type): row
        for row in db.scalars(
            select(models.CampaignFinanceFilingReport).where(
                models.CampaignFinanceFilingReport.snapshot_id == third.snapshot_id,
                models.CampaignFinanceFilingReport.registration_number == "11880",
            )
        ).all()
    }
    assert again[kept_key].filed_date == date(2026, 7, 24)
    assert again[changed_key].filed_date is None


def test_the_callers_last_word_before_publish_can_refuse_and_nothing_goes_live(
    db, board, store
) -> None:
    """The daily refresh's fail-closed lease gate (D3, #2344), at the loader.

    Asked right before the pointer moves, after every check has passed and the
    comparison checks have been waived by the operator's hash, so nothing earlier can
    have stopped the run. A sentence back quarantines the run with that sentence;
    ``None`` back publishes it.
    """
    first = run(db, board, store)
    assert first.blocked, first.summary()
    asked: list[int] = []

    def refuse() -> str:
        asked.append(1)
        return "the run-wide lease is held by another run, not by this run"

    refused = run(
        db,
        board,
        store,
        publish_hash=first.record_set_hash,
        waive=["previous_snapshot_to_compare_against"],
        decision="test",
        before_publish=refuse,
    )
    assert asked == [1]
    assert not refused.published
    assert [check.name for check in refused.blocked] == ["caller_allows_publish"]
    assert filings.live_filings_snapshot(db) is None
    snapshot = db.get(models.CampaignFinanceFilingSnapshot, refused.snapshot_id)
    assert snapshot.status == models.CampaignFinanceSnapshotStatus.quarantined
    assert "not by this run" in snapshot.error_text

    published = run(
        db,
        board,
        store,
        publish_hash=first.record_set_hash,
        waive=["previous_snapshot_to_compare_against"],
        decision="test",
        before_publish=lambda: None,
    )
    assert published.published, published.summary()
    assert filings.live_filings_snapshot(db).id == published.snapshot_id


def test_publication_crash_before_pruning_keeps_retry_work(
    db, board, store, monkeypatch
):
    from alethical.pipeline import campaign_finance_refresh as refresh
    from alethical.pipeline.campaign_finance_recheck import RecheckReport, CheckOutcome

    publish_first(db, board, store)
    refresh.state_update(
        db, delete_keys=[refresh.CLEARING_PENDING_KEY, refresh.RECHECK_PENDING_KEY]
    )
    board.amount_overrides[("11880", 2025)] = {
        "Individuals contributions": "$13,000.00"
    }
    original_prune = filings.prune_filings

    def interrupted(*args, **kwargs):
        raise RuntimeError("stopped immediately after publish commit")

    monkeypatch.setattr(filings, "prune_filings", interrupted)
    with pytest.raises(RuntimeError, match="immediately after publish commit"):
        run(db, board, store)
    db.rollback()
    live = refresh.live_versions(db)
    assert (
        refresh.state_get(db, refresh.RECHECK_PENDING_KEY)["filings_snapshot_id"]
        == live.filings_snapshot_id
    )
    assert refresh.state_get(db, refresh.CLEARING_PENDING_KEY)
    monkeypatch.setattr(filings, "prune_filings", original_prune)
    again = run(db, board, store)
    assert not again.published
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


def _mark_closed(monkeypatch, board, day="2025-12-03"):
    kind = FilerKind.candidate_committee
    row = next(r for r in DIRECTORY_ROWS[kind] if r["RegisteredEntityID"] == "18999")
    monkeypatch.setitem(row, "TerminationDate", f"{day} 00:00:00.000")
    board.terminations[kind] = [dict(row)]
    board.empty_filers.add("18999")


def test_matching_closure_retains_only_year_of_termination(
    db, board, store, monkeypatch
):
    first = publish_first(db, board, store)
    _mark_closed(monkeypatch, board)
    attempt = run(db, board, store)
    assert attempt.blocked
    check = checks_of(attempt)["no_published_filer_year_lost_its_figures"]
    assert check.status == "failed"
    assert "18999 2024" in check.detail and "18999 2025" not in check.detail
    assert attempt.closed_filer_years == [("18999", 2025)]
    published = run(
        db,
        board,
        store,
        publish_hash=attempt.record_set_hash,
        waive=[*BAND_WAIVERS, "no_published_filer_year_lost_its_figures:18999/2024"],
        decision="test: older year only",
    )
    assert not published.blocked, published.summary()
    assert published.retained_filer_years == [("18999", 2024)]
    assert published.closed_filer_years == [("18999", 2025)]
    assert figures_of(db, published.snapshot_id, "18999", 2025) == figures_of(
        db, first.snapshot_id, "18999", 2025
    )
    held = filings.newest_held_filing(db, "18999", 2025)
    assert held.retained_from_snapshot_id == first.snapshot_id
    assert (
        held.captured_at
        == db.get(
            models.CampaignFinanceFilingSnapshot, first.snapshot_id
        ).fetch_completed_at
    )
    assert db.get(
        models.CampaignFinanceFilingSnapshot, published.snapshot_id
    ).measurements["closed_filer_years"] == ["18999/2025"]


@pytest.mark.parametrize("reason", ["no-list", "different", "later", "no-register"])
def test_unconfirmed_closure_never_releases_missing_figures(
    db, board, store, monkeypatch, reason
):
    publish_first(db, board, store)
    _mark_closed(
        monkeypatch, board, "2099-01-01" if reason == "later" else "2025-12-03"
    )
    rows = board.terminations[FilerKind.candidate_committee]
    if reason == "no-list":
        rows.clear()
    if reason == "different":
        rows[0]["TerminationDate"] = "2025-12-04 00:00:00.000"
    if reason == "no-register":
        board.undated_filers.add("18999")
    attempt = run(db, board, store)
    assert (
        checks_of(attempt)["no_published_filer_year_lost_its_figures"].status
        == "failed"
    )
    assert (
        "18999 2025"
        in checks_of(attempt)["no_published_filer_year_lost_its_figures"].detail
    )


@pytest.mark.parametrize("same_kind_list_present", [True, False])
def test_other_kind_cannot_prove_closure(
    db, board, store, monkeypatch, same_kind_list_present
):
    publish_first(db, board, store)
    _mark_closed(monkeypatch, board)
    rows = board.terminations[FilerKind.candidate_committee]
    board.terminations[FilerKind.political_committee_or_fund] = [dict(rows[0])]
    if not same_kind_list_present:
        rows.clear()
    attempt = run(db, board, store)
    assert not attempt.closed_filer_years
    assert (
        "18999 2025"
        in checks_of(attempt)["no_published_filer_year_lost_its_figures"].detail
    )


def test_disagreeing_closures_do_not_pick_last_row():
    dated, errors = filings.parse_terminations_payload(
        {
            "cols": ["RegisteredEntityID", "TerminationDate"],
            "data": {
                "18999": [
                    ["18999", "2025-12-02 00:00:00.000"],
                    ["18999", "2025-12-03 00:00:00.000"],
                ]
            },
        },
        FilerKind.candidate_committee,
    )
    assert errors and not dated


def _hide_only_closing_year(monkeypatch, board, *, explicit=True):
    import re

    financial = board.financial_payload

    def answer(registration, segment):
        body = financial(registration, segment)
        if registration != "18999" or 2025 not in segment:
            return body
        text = re.sub(
            r'<table class="spec-spreadsheet"><tr><th colspan="2">2025.*?</table>',
            "<div>Data not available for 2025</div>" if explicit else "",
            body["tabcontent"],
            count=1,
        )
        return {"tabcontent": text}

    monkeypatch.setattr(board, "financial_payload", answer)


def test_healthy_closure_publishes_without_waiver_and_does_not_redate(
    db,
    board,
    store,
    monkeypatch,
):
    from alethical.api.services.committee_finance import filings_copied_at

    kind = FilerKind.candidate_committee
    rows = DIRECTORY_ROWS[kind]
    monkeypatch.setitem(
        DIRECTORY_ROWS,
        kind,
        [
            *rows,
            *(dict(rows[0], RegisteredEntityID=str(i)) for i in range(25000, 25100)),
        ],
    )
    first = publish_first(db, board, store)
    old_date = filings_copied_at(db, "18999", 2025)
    before = figures_of(db, first.snapshot_id, "18999", 2025)
    _mark_closed(monkeypatch, board)
    board.empty_filers.clear()
    _hide_only_closing_year(monkeypatch, board)

    refreshed = run(db, board, store)
    assert refreshed.published, refreshed.summary()
    assert refreshed.closed_filer_years == [("18999", 2025)]
    assert not refreshed.retained_filer_years
    assert filings_copied_at(db, "18999", 2024) > old_date
    assert filings_copied_at(db, "18999", 2025) == old_date
    assert figures_of(db, refreshed.snapshot_id, "18999", 2025) == before


def test_closing_year_still_refuses_malformed_figures(
    db,
    board,
    store,
    monkeypatch,
):
    first = publish_first(db, board, store)
    _mark_closed(monkeypatch, board)
    board.empty_filers.clear()
    _hide_only_closing_year(monkeypatch, board, explicit=False)
    attempt = run(db, board, store)
    assert checks_of(attempt)["every_response_was_read"].status == "failed"
    assert filings.live_filings_snapshot(db).id == first.snapshot_id


@pytest.mark.parametrize("ambiguous_first", [True, False])
def test_reusing_archive_never_substitutes_another_closure_source(
    db, board, store, monkeypatch, ambiguous_first
):
    publish_first(db, board, store)
    _mark_closed(monkeypatch, board)
    kind = FilerKind.candidate_committee
    other = FilerKind.political_committee_or_fund
    row = board.terminations[kind][0]

    def check(ambiguous):
        board.terminations[other] = [dict(row)] if ambiguous else []
        result = run(db, board, store)
        # The missing 2024 figures hold both attempts. Check the 2025 treatment separately.
        assert result.blocked
        assert result.closed_filer_years == ([] if ambiguous else [("18999", 2025)])
        return result

    first = check(ambiguous_first)
    second = check(not ambiguous_first)
    assert first.record_set_hash != second.record_set_hash


def test_named_legacy_archive_still_replays_but_fresh_run_cannot_reuse_it(
    db, board, store, monkeypatch
):
    publish_first(db, board, store)
    _mark_closed(monkeypatch, board)
    original = filings.FilingsRun.compute_record_set_hash
    with monkeypatch.context() as legacy:
        legacy.setattr(
            filings.FilingsRun,
            "compute_record_set_hash",
            lambda self: original(self, include_termination_sources=False),
        )
        held = run(db, board, store)
    replay = filings.publish_stored_filings(
        db, held.record_set_hash, store=store, decision="test", log=lambda message: None
    )
    assert replay.record_set_hash == held.record_set_hash and replay.blocked
    assert replay.closed_filer_years == [("18999", 2025)]
    fresh = run(db, board, store)
    assert fresh.record_set_hash != held.record_set_hash
    assert fresh.closed_filer_years == replay.closed_filer_years


@pytest.mark.parametrize(
    "columns,rows",
    [
        (
            ["RegisteredEntityID", "TerminationDate"],
            {"18999": [["18999", "2025-12-03", "surplus"]]},
        ),
        (
            ["RegisteredEntityID", "TerminationDate", "TerminationDate"],
            {"18999": [["18999", "2025-11-03", "2025-12-03"]]},
        ),
        (["RegisteredEntityID", "TerminationDate"], {"18999": None}),
        (
            ["RegisteredEntityID", "TerminationDate"],
            [["18999", "2025-12-03"], ["18999", "bad date"]],
        ),
        (
            ["RegisteredEntityID", "TerminationDate"],
            [["18999", "2025-12-03"], ["18999", None]],
        ),
        (
            ["RegisteredEntityID", "TerminationDate"],
            [["18999", "2025-12-03"], [None, "2025-12-04"]],
        ),
        (["RegisteredEntityID", "TerminationDate"], None),
    ],
)
def test_malformed_list_never_proves_a_closure_or_crashes_the_loader(columns, rows):
    dated, errors = filings.parse_terminations_payload(
        {"cols": columns, "data": rows}, FilerKind.candidate_committee
    )
    assert errors and not dated


def test_missing_retained_year_quarantines_without_partial_rows(
    db, board, store, monkeypatch
):
    kind = FilerKind.candidate_committee
    rows = DIRECTORY_ROWS[kind]
    monkeypatch.setitem(
        DIRECTORY_ROWS,
        kind,
        [
            *rows,
            *(dict(rows[0], RegisteredEntityID=str(i)) for i in range(25000, 25100)),
        ],
    )
    first = publish_first(db, board, store)
    before = figures_of(db, first.snapshot_id, "18999", 2025)
    assert before
    _mark_closed(monkeypatch, board)
    board.empty_filers.clear()
    _hide_only_closing_year(monkeypatch, board)
    monkeypatch.setattr(filings, "newest_held_filing", lambda *a, **kw: None)
    with pytest.raises(
        filings.CampaignFinanceFilingsRefusal, match="required older filing"
    ):
        run(db, board, store)
    db.rollback()
    assert filings.live_filings_snapshot(db).id == first.snapshot_id
    assert figures_of(db, first.snapshot_id, "18999", 2025) == before
    snapshot = db.scalars(
        select(models.CampaignFinanceFilingSnapshot).where(
            models.CampaignFinanceFilingSnapshot.id != first.snapshot_id
        )
    ).one()
    assert snapshot.status == models.CampaignFinanceSnapshotStatus.quarantined
    assert "required older filing" in snapshot.error_text
    assert any(
        c["name"] == "all_required_years_retained" and c["status"] == "failed"
        for c in snapshot.validation_json["checks"]
    )
    assert (
        db.scalars(
            select(models.CampaignFinanceFiling).where(
                models.CampaignFinanceFiling.snapshot_id == snapshot.id
            )
        ).first()
        is None
    )


def test_unreadable_archived_termination_response_does_not_mean_empty():
    assert filings.parse_terminations_payload([], FilerKind.candidate_committee) == (
        {},
        [],
    )
    dated, errors = filings.parse_terminations_payload(
        None, FilerKind.candidate_committee
    )
    assert errors and not dated


def test_recovery_proof_checks_prior_archive_format_without_changing_publication(
    db, board, store, monkeypatch
):
    from types import SimpleNamespace
    from alethical.pipeline import campaign_finance_rollback as recovery

    board.terminations[FilerKind.candidate_committee] = [
        {
            "RegisteredEntityFullName": "Gone, Committee",
            "RegisteredEntityID": "40404",
            "RegistrationDate": "2020-01-01 00:00:00.000",
            "TerminationDate": "2026-09-01 00:00:00.000",
        }
    ]
    first = publish_first(db, board, store)
    snapshot = db.get(models.CampaignFinanceFilingSnapshot, first.snapshot_id)
    current = snapshot.record_set_hash
    first.compute_record_set_hash(include_termination_sources=False)
    assert first.record_set_hash != current
    snapshot.record_set_hash = first.record_set_hash
    db.flush()
    monkeypatch.setattr(
        recovery,
        "live_versions",
        lambda _: SimpleNamespace(
            filings_snapshot_id=str(first.snapshot_id), payments_release_id="unchanged"
        ),
    )
    proof = recovery.capture_baseline(db, store)
    assert proof["baseline_hash"] == first.record_set_hash
    assert proof["archives"]
    assert filings.live_filings_snapshot(db).id == first.snapshot_id
    snapshot.record_set_hash = "0" * 64
    db.flush()
    with pytest.raises(filings.CampaignFinanceFilingsRefusal):
        recovery.capture_baseline(db, store)


def test_publish_groups_filings_without_mixing_their_figures(
    db, board, store, monkeypatch
):
    from sqlalchemy import event

    monkeypatch.setattr(filings, "FILING_BATCH_SIZE", 5)
    batches = []

    def count_writes(session, context):
        parents = sum(
            isinstance(row, models.CampaignFinanceFiling) for row in session.new
        )
        if parents:
            batches.append(parents)

    event.listen(db, "after_flush", count_writes)
    try:
        published = publish_first(db, board, store)
    finally:
        event.remove(db, "after_flush", count_writes)
    count = len(published.filings)
    full, tail = divmod(count, 5)
    assert batches == [5] * full + ([tail] if tail else [])
    assert full and tail
    # Read from a different connection to check what was actually committed.
    with get_session_factory()() as reader:
        rows = reader.scalars(
            select(models.CampaignFinanceFiling).where(
                models.CampaignFinanceFiling.snapshot_id == published.snapshot_id
            )
        ).all()
        assert len(rows) == count
        assert {
            (row.registration_number, row.filing_year): {
                v.line_key: (v.label_as_served, v.amount) for v in row.figures
            }
            for row in rows
        } == {
            (f.registration_number, f.filing_year): {
                k: (f.served_labels.get(k, ""), v) for k, v in f.amounts.items()
            }
            for f in published.filings
        }


def test_interrupted_filing_batch_leaves_no_partial_publication(
    db, board, store, monkeypatch
):
    from sqlalchemy import event

    first = publish_first(db, board, store)
    board.amount_overrides[("11880", 2025)] = {
        "Individuals contributions": "$13,000.00"
    }
    monkeypatch.setattr(filings, "FILING_BATCH_SIZE", 2)
    seen = []

    def interrupt(session, context):
        group = [r for r in session.new if isinstance(r, models.CampaignFinanceFiling)]
        if not group:
            return
        seen.append(group[0].snapshot_id)
        if len(seen) == 2:
            with get_session_factory()() as reader:
                assert filings.live_filings_snapshot(reader).id == first.snapshot_id
                assert (
                    reader.scalar(
                        select(func.count())
                        .select_from(models.CampaignFinanceFiling)
                        .where(models.CampaignFinanceFiling.snapshot_id == seen[0])
                    )
                    == 0
                )
            raise RuntimeError("interrupted filing batch")

    event.listen(db, "after_flush", interrupt)
    try:
        with pytest.raises(RuntimeError, match="interrupted filing batch"):
            run(db, board, store)
    finally:
        event.remove(db, "after_flush", interrupt)
        db.rollback()
    assert len(seen) == 2
    assert filings.live_filings_snapshot(db).id == first.snapshot_id
    assert (
        db.scalar(
            select(func.count())
            .select_from(models.CampaignFinanceFiling)
            .where(models.CampaignFinanceFiling.snapshot_id == seen[0])
        )
        == 0
    )
    retry = run(db, board, store)
    assert retry.published
    assert figures_of(db, retry.snapshot_id, "11880", 2025)[
        "individuals_contributions"
    ] == Decimal("13000.00")


@pytest.mark.parametrize("missing_previous_year", [True, False])
def test_january_expansion_distinguishes_empty_new_year_from_missing_totals(
    db, board, store, missing_previous_year
):
    board.unavailable_years = {2027}
    old = publish_first(db, board, store, years=[2024, 2025, 2026])
    if missing_previous_year:
        board.unavailable_years.add(2026)
    result = run(db, board, store, years=[2024, 2025, 2026, 2027])
    checks = checks_of(result)
    share = checks["filer_years_without_figures_share_steady"]
    assert result.missing_figure_share >= 0.25
    assert share.blocks_publication is missing_previous_year, share.detail
    if missing_previous_year:
        assert checks["no_published_filer_year_lost_its_figures"].blocks_publication
        assert checks["reported_contributions_within_band"].blocks_publication
        assert result.blocked
    else:
        assert not result.blocked, result.summary()
        assert result.reported_contributions_sum == old.reported_contributions_sum
        assert {year for _, year in result.without_figures} == {2027}


def test_rollover_uses_full_comparison_when_coverage_is_uncertain():
    from types import SimpleNamespace

    baseline = SimpleNamespace(
        years=[2026], filer_count=1, filing_count=1, filer_years_without_figures=0
    )
    report = SimpleNamespace(registration_number="1", filing_year=2026)
    sample = filings.FilingsRun(
        years=[2026, 2027],
        segments=[(2026, 2027)],
        fetch_started_at=datetime(2027, 1, 1, tzinfo=UTC),
        filers=[SimpleNamespace(registration_number="1")],
        filings=[report],
        without_figures=[("1", 2027)],
    )
    compare = filings._comparable_missing_share
    assert compare(sample, baseline)[0] == 0
    for years in (None, [], ["2026"], [2025], [2025, 2026, 2027]):
        baseline.years = years
        assert compare(sample, baseline) == (0.5, "")
    baseline.years = [2026]
    baseline.filing_count = 2
    assert compare(sample, baseline) == (0.5, "")
    baseline.filing_count = 1
    sample.filers.append(SimpleNamespace(registration_number="2"))
    assert compare(sample, baseline) == (0.5, "")
    sample.without_figures.extend([("2", 2026), ("2", 2027)])
    # A new registration with a genuine empty prior year remains in the share.
    assert compare(sample, baseline)[0] == 0.5
    sample.without_figures.append(("2", 2026))
    assert compare(sample, baseline) == (sample.missing_figure_share, "")


def test_january_fewer_than_five_percent_missing_still_blocks_a_lost_published_pair():
    from types import SimpleNamespace

    old = SimpleNamespace(
        years=[2026],
        filer_count=100,
        filing_count=100,
        filer_years_without_figures=0,
        reported_contributions_sum=Decimal("0"),
    )
    kind = FilerKind.party_unit
    sample = filings.FilingsRun(
        years=[2026, 2027],
        segments=[(2026, 2027)],
        fetch_started_at=datetime(2027, 1, 1, 10, tzinfo=UTC),
        filers=[
            SimpleNamespace(
                registration_number=str(i), kind=kind, termination_date=None
            )
            for i in range(100)
        ],
        filings=[
            SimpleNamespace(
                registration_number=str(i),
                kind=kind,
                filing_year=2026,
                reported_contributions=Decimal("0"),
            )
            for i in range(1, 100)
        ],
        without_figures=[("0", 2026)] + [(str(i), 2027) for i in range(100)],
    )
    checked = {
        item.name: item
        for item in filings.validate_filings(
            sample, old, {(str(i), 2026) for i in range(100)}, operator_approved=False
        )
    }
    assert not checked["filer_years_without_figures_share_steady"].blocks_publication
    assert checked["no_published_filer_year_lost_its_figures"].blocks_publication
