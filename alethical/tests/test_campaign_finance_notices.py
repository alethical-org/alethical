"""Large-contribution notices and disclosure statements (#2347).

Each test is one way the committee page could say something false: a notice drawn
under a window that does not apply, a gift called unmatched because of letter case, a
statement attached to the wrong gift, a notice amount added into a figure, or a
statement listed as a filed report. Fixture texts are the real outputs of the Board's
PDFs as ``pypdf`` reads them, measured on 23 Sep 2026.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select, text

from alethical.api.services import committee_notices as service
from alethical.db import models
from alethical.db.session import get_session_factory
from alethical.pipeline import campaign_finance_filings as filings
from alethical.pipeline import campaign_finance_notices as notices
from alethical.tests.test_campaign_finance_payments import Published, _receipt
from alethical.tests.test_campaign_finance_payments import _clear as _clear_release
from alethical.tests.test_committee_filings_list import (
    _clear as _clear_filings,
    _filer,
    _filings_snapshot,
    _report,
)

FilerKind = models.CampaignFinanceFilerKind
RESTORE_SANITY = "41412"

BOARD_LAYOUT = """
Large Contribution Notice
Committee Information
Committee: Restore Sanity (41412)
Treasurer: Gantt, Charles
Period: 07/21/2026 through 08/10/2026
Submission date: August 07, 2026
Received by the Board August 07, 2026
Contributor, Lender, or Endorser Information
Contribution received from
Name: HEAD, MARTHA M
Employer: INVESTOR
City: MINNETONKA State: MN Zip code: 55305
Date: 08/06/2026 Amount: 50,000.00
Inkind: No Description:
Loan: No
Campaign Finance Reporter Online 1.0.4439 XSD Version: 2.6 Printed 08/07/2026
Page 1
"""

SECOND_LAYOUT = """
24 Hour Notice
Committee: Keith Ellison for Attorney General
Treasurer: Dan McGrath
Period: 7/21/2026 through 8/11/2026
Contribution received from
Contributor, Lender, or Endorser Information
Submission Date: August 11, 2026
Candidate / Committee Information
Date: 8/10/2026 Amount: $1,787.50
Inkind: No Description:
Loan: No
Name: United Food & Commercial Workers Council
6
City: Itasca State: IL Zip Code: 60143
Name: United Food & Commercial Workers Council
6
"""

UNREGISTERED_LABEL = """
24 Hour Notice
Committee: Minnesota Leadership Committee
Treasurer: Emanuel Banks
Period: 7/21/2026 through 8/11/2026
Submission Date: August 11, 2026
Committee Information
Date: 8/10/2026 Amount: $142,000.00
Inkind: No Description:
Loan: No
Unregistered: Democratic Legislative Campaign
Committee
City: Washington State: DC Zip Code: 20005
"""

PERSONAL_FORM = """
2026 Large_Candidate_Contribution_Notice
REPORT OF LARGE PERSONAL CONTRIBUTION OR LOAN
Recipient principal campaign committee
Committee name Registration no.
Candidate name  Date of contribution or loan
Amount: $
John Krhin for Governor 19304
John Krhin 08/10/2026
3,000.00
krhin4gov@gmail.com
"""

IN_KIND = """
Large Contribution Notice
Committee: Some Committee (18001)
Received by the Board July 23, 2026
Contributor, Lender, or Endorser Information
Name: Goodno, Kevin P (Registered Id: 1786 )
City: Moorhead State: MN Zip code: 56560
Date: 07/23/2026 Amount: 66.91
Inkind: Yes Description: Coffee and
pasties
Loan: No
"""

NOTICE_PAGE = """
<h2>Complete a Filing</h2>
<h2 class="branded">Click on the date to view the notice</h2>
<div class="pdf-reports"><div class="candidate-reports col-md-6"><h2>Candidate Committee</h2><dl>
<dt>Bertschinger, Sara House Committee</dt><dd><a href="javascript:viewNoticePDF('26','notice','PrePrimary',0,19336,'260803_150925');">08/03/2026</a></dd>
</dl></div><div class="pcf-reports col-md-6"><h2>Political Committee/Political Fund</h2><dl>
<dt>Restore Sanity - 41412</dt>
<dd><a href="javascript:viewNoticePDF('26','notice','PrePrimary',0,41412,'260806_140546');">08/06/2026</a></dd>
<dd><a href="javascript:viewNoticePDF('26','notice','PrePrimary',0,41412,'260806_140546_N1');">08/06/2026</a></dd>
</dl></div></div>
<h2>Footer heading</h2>
"""


def _catalogue(registration: str = RESTORE_SANITY) -> dict:
    """Restore Sanity's 2026 catalogue shape, measured 23 Sep 2026: 4 reports, each
    listing its own statements numbered from 1, and every disclosure row saying
    ``ReportType: D`` whatever report it sits under."""

    def report(code: str, name: str, cut_off: str) -> dict:
        return {
            "RegisteredEntityID": registration,
            "ReportType": code,
            "FilingYear": "2026",
            "ReportName": name,
            "CutOffDate": f"{cut_off} 00:00:00",
            "SpecialElectionindicator": "0",
            "amendments": ["0"],
        }

    def statement(number: int, name: str) -> dict:
        return {
            "RegisteredEntityID": registration,
            "ReportType": "D",
            "FilingYear": "2026",
            "ReportName": name,
            "CutOffDate": "2026-09-15 00:00:00",
            "SpecialElectionindicator": "0",
            "fileName": f"{registration}_D{number}.pdf",
            "amendments": [str(number)],
        }

    q1, june = "2026 1st Quarter Report", "2026 June Report"
    pre, sept = "2026 Pre-Primary Report", "2026 September Report"
    return {
        "data": {
            "pdfs": {
                "a": report("A", q1, "2026-03-31"),
                "b": report("B", june, "2026-05-31"),
                "c": report("C", pre, "2026-07-20"),
                "d": report("D", sept, "2026-09-15"),
            },
            "notices": {
                "n1": {
                    "RegisteredEntityID": registration,
                    "FilingYear": "2026",
                    "ReportName": "2026 Pre-Primary Report",
                    "fileName": f"{registration}_260806_140546_N1.pdf",
                    "amendments": ["0"],
                },
                "placeholder": {
                    "RegisteredEntityID": registration,
                    "FilingYear": "2026",
                    "ReportName": "2026 Pre-General Report",
                    "fileName": "2026 Pre-General Report",
                },
            },
            "disclosure": {
                "q1-1": statement(1, q1),
                "q1-2": statement(2, q1),
                "june-1": statement(1, june),
                "sept-1": statement(1, sept),
                "sept-4": statement(4, sept),
                "orphan": statement(1, "2026 Report Nobody Catalogued"),
            },
        }
    }


# --- Reading the sources -----------------------------------------------------------


def test_the_notice_page_is_read_by_group_and_ignores_later_headings():
    listed, errors = notices.parse_notice_list(NOTICE_PAGE)
    assert errors == []
    assert [
        (n.filer_kind, n.registration_number, n.board_notice_id) for n in listed
    ] == [
        (FilerKind.candidate_committee, "19336", "260803_150925"),
        (FilerKind.political_committee_or_fund, RESTORE_SANITY, "260806_140546"),
        (FilerKind.political_committee_or_fund, RESTORE_SANITY, "260806_140546_N1"),
    ]
    assert listed[1].committee_name_as_listed == "Restore Sanity - 41412"
    assert listed[1].filing_year == 2026
    assert listed[1].listed_on == date(2026, 8, 6)
    assert listed[2].pdf_url == (
        "https://cfb.mn.gov/rptViewer/Main.php?do=viewPDF&year=26&type=notice"
        "&period=PrePrimary&se=0&regnum=41412&date=260806_140546_N1"
    )


def test_a_link_the_page_carries_but_the_reader_missed_is_an_error():
    page = NOTICE_PAGE.replace(
        "</dl></div></div>",
        "<p>javascript:viewNoticePDF('26','notice','PreGeneral',0,1,'x');</p></dl></div></div>",
    )
    _listed, errors = notices.parse_notice_list(page)
    assert errors and "3 were read" in errors[0]


def test_the_boards_own_layout_reads_every_field():
    notice = notices.parse_notice_text(BOARD_LAYOUT)
    assert notice.errors == []
    assert notice.contributor_name == "HEAD, MARTHA M"
    assert notice.employer == "INVESTOR"
    assert (notice.city, notice.state, notice.zip_code) == ("MINNETONKA", "MN", "55305")
    assert notice.contribution_date == date(2026, 8, 6)
    assert notice.received_on == date(2026, 8, 7)
    assert notice.amount == Decimal("50000.00")
    assert notice.in_kind is False and notice.loan is False
    assert notice.registration_number == RESTORE_SANITY
    assert notice.amended is False


def test_the_second_layout_joins_a_wrapped_name_and_leaves_received_blank():
    notice = notices.parse_notice_text(SECOND_LAYOUT)
    assert notice.errors == []
    assert notice.contributor_name == "United Food & Commercial Workers Council 6"
    assert notice.contribution_date == date(2026, 8, 10)
    assert notice.amount == Decimal("1787.50")
    # This layout prints no date received by the Board. It stays missing: the
    # submission date is a different fact and is never printed in its place.
    assert notice.received_on is None
    assert notice.submitted_on == date(2026, 8, 11)


def test_an_unregistered_donor_label_and_a_one_word_second_line():
    notice = notices.parse_notice_text(UNREGISTERED_LABEL)
    assert notice.errors == []
    assert notice.contributor_name == "Democratic Legislative Campaign Committee"


def test_a_candidates_personal_contribution_form_is_read():
    notice = notices.parse_notice_text(PERSONAL_FORM)
    assert notice.errors == []
    assert notice.contributor_name == "John Krhin"
    assert notice.amount == Decimal("3000.00")
    assert notice.contribution_date == date(2026, 8, 10)


def test_donated_goods_keep_their_description_and_registered_ids_are_split_off():
    notice = notices.parse_notice_text(IN_KIND)
    assert notice.in_kind is True
    assert notice.in_kind_description == "Coffee and pasties"
    assert notice.contributor_name == "Goodno, Kevin P"
    assert notice.contributor_registration_number == "1786"


def test_a_notice_missing_its_amount_is_an_error_and_never_served():
    notice = notices.parse_notice_text(BOARD_LAYOUT.replace("Amount: 50,000.00", ""))
    assert "could not read the amount" in notice.errors


def test_a_statement_is_its_report_and_number_and_takes_that_reports_period_code():
    statements, errors = notices.parse_catalogue_statements(
        _catalogue(), RESTORE_SANITY
    )
    assert [(s.report_period, s.number, s.report_name) for s in statements] == [
        ("A", 1, "2026 1st Quarter Report"),
        ("A", 2, "2026 1st Quarter Report"),
        ("B", 1, "2026 June Report"),
        ("D", 1, "2026 September Report"),
        ("D", 4, "2026 September Report"),
    ]
    # Statement 1 of 3 different reports is 3 different documents, and the code comes
    # from the matching report row, never from the disclosure row's own "D".
    assert statements[0].report_cut_off == date(2026, 3, 31)
    # A statement under a report the catalogue gives no period code is never guessed.
    assert len(errors) == 1 and "no period code" in errors[0]
    marks = notices.parse_catalogue_notice_amendments(_catalogue(), RESTORE_SANITY)
    assert marks == {(2026, "260806_140546_N1"): 0}


@pytest.mark.parametrize("side", ["pdfs", "disclosure"])
@pytest.mark.parametrize("flag", [None, "2", True, {}, "missing"])
def test_statement_requires_an_explicit_election_on_both_sides(side, flag):
    data = _catalogue()["data"]
    report = data["pdfs"]["b"]
    statement = data["disclosure"]["june-1"]
    # "2" used to be guessed special. A missing value was guessed regular.
    if flag == "2":
        report["SpecialElectionindicator"] = statement["SpecialElectionindicator"] = "1"
    row = report if side == "pdfs" else statement
    if flag == "missing":
        del row["SpecialElectionindicator"]
    else:
        row["SpecialElectionindicator"] = flag
    statements, errors = notices.parse_catalogue_statements(
        {"data": data}, RESTORE_SANITY
    )
    assert {s.report_period for s in statements} == {"A", "D"}
    assert len(errors) == 2


@pytest.mark.parametrize(
    "side,field",
    [
        ("pdfs", "RegisteredEntityID"),
        ("pdfs", "ReportType"),
        ("pdfs", "ReportName"),
        ("disclosure", "RegisteredEntityID"),
        ("disclosure", "fileName"),
        ("disclosure", "ReportName"),
    ],
)
def test_unreadable_fields_leave_other_statements_available(side, field):
    data = _catalogue()["data"]
    data[side]["b" if side == "pdfs" else "june-1"][field] = {"bad": True}
    statements, errors = notices.parse_catalogue_statements(
        {"data": data}, RESTORE_SANITY
    )
    assert {s.report_period for s in statements} == {"A", "D"}
    assert len(errors) == 2


def test_unknown_election_cannot_disambiguate_a_second_report():
    data = _catalogue()["data"]
    data["pdfs"]["other"] = dict(
        data["pdfs"]["b"], ReportType="S", SpecialElectionindicator="?"
    )
    statements, errors = notices.parse_catalogue_statements(
        {"data": data}, RESTORE_SANITY
    )
    assert {s.report_period for s in statements} == {"A", "D"}
    assert len(errors) == 2


def test_2_reports_sharing_a_name_make_the_code_ambiguous():
    catalogue = _catalogue()
    catalogue["data"]["pdfs"]["dup"] = dict(
        catalogue["data"]["pdfs"]["b"], ReportType="S", CutOffDate="2026-06-30 00:00:00"
    )
    statements, errors = notices.parse_catalogue_statements(catalogue, RESTORE_SANITY)
    assert ("B", 1) not in {(s.report_period, s.number) for s in statements}
    assert any("2 period codes" in error for error in errors)


def test_filed_reports_never_list_a_statement_or_a_notice():
    """Q6: the Filed reports tab reads only ``data.pdfs``, so neither kind is a report."""
    reports, errors = filings.parse_catalogue_payload(_catalogue(), RESTORE_SANITY)
    assert errors == []
    assert sorted(r.report_name for r in reports) == [
        "2026 1st Quarter Report",
        "2026 June Report",
        "2026 Pre-Primary Report",
        "2026 September Report",
    ]


def test_statement_pdf_address():
    assert notices.statement_pdf_url(2026, RESTORE_SANITY, "A", 2) == (
        "https://cfb.mn.gov/rptViewer/Main.php?do=viewPDF&year=26&type=disclosure"
        "&period=A&regnum=41412&disc=2"
    )


# --- Which windows apply -----------------------------------------------------------

PRIMARY = notices.parse_candidate_file(
    (
        "02270301;Brady Rouhoff;0227;State Representative District 20B;88;03;R\r\n"
        "02270302;Sara Bertschinger;0227;State Representative District 20B;88;03;R\r\n"
        "02270402;Steve Holm;0227;State Representative District 20B;88;04;DFL\r\n"
        "03310306;Lisa Demuth and Ryan Wilson;0331;Governor & Lt Governor;88;03;R\r\n"
        "03310304;Mike Lindell and Phillip C Parrish;0331;Governor & Lt Governor;88;03;R\r\n"
    ).encode("latin-1")
)
GENERAL = notices.parse_candidate_file(
    (
        "02270401;Steve Holm;0227;State Representative District 20B;88;04;DFL\r\n"
        "02270302;Sara Bertschinger;0227;State Representative District 20B;88;03;R\r\n"
        "03310303;Lisa Demuth and Ryan Wilson;0331;Governor & Lt Governor;88;03;R\r\n"
    ).encode("latin-1")
)


def _exclusions(office, district, name):
    return notices.window_exclusions_for_candidate(
        office=office,
        district=district,
        candidate_name=name,
        primary=PRIMARY,
        general=GENERAL,
    )


def test_a_primary_loser_has_no_october_window():
    assert [w for w, _, _ in _exclusions("House", "20B", "Rouhoff, Brady")] == [
        notices.PRE_GENERAL
    ]
    assert [w for w, _, _ in _exclusions("Governor", None, "Lindell, Mike")] == [
        notices.PRE_GENERAL
    ]


def test_an_unopposed_primary_candidate_has_no_primary_window():
    assert [w for w, _, _ in _exclusions("House", "20B", "Holm, Steve")] == [
        notices.PRE_PRIMARY
    ]


def test_a_nominee_keeps_both_and_an_unfound_candidate_keeps_both():
    assert _exclusions("House", "20B", "Bertschinger, Sara") == []
    assert _exclusions("Governor", None, "Demuth, Lisa") == []
    assert _exclusions("House", "20B", "Nobody, Someone") == []
    assert _exclusions("District Court", "1", "Judge, A") == []


# --- The collector and the page's service ------------------------------------------


class MemoryStore:
    def __init__(self):
        self.objects: dict[str, bytes] = {}

    def put_and_verify(self, key, path, expected_sha256):
        with open(path, "rb") as handle:
            self.objects[key] = handle.read()

    def get(self, key, destination, max_bytes=None):
        with open(destination, "wb") as handle:
            handle.write(self.objects[key])


NOTICE_TABLES = (
    "cf_disclosure_statement_source",
    "cf_disclosure_statement_reading",
    "cf_disclosure_statement",
    "cf_statement_scan",
    "cf_notice_window_exclusion",
    "cf_contribution_notice",
    "cf_notice_list_copy",
)


def _clear(session) -> None:
    session.rollback()
    for table in NOTICE_TABLES:
        session.execute(text(f"DELETE FROM {table}"))
    session.commit()
    _clear_release(session)
    _clear_filings(session)


@pytest.fixture()
def db(seed_database: None):
    session = get_session_factory()()
    _clear(session)
    try:
        yield session
    finally:
        _clear(session)
        session.close()


def _collect(db, monkeypatch, texts: dict[str, str], page: str = NOTICE_PAGE, now=None):
    monkeypatch.setattr(
        notices,
        "fetch_pdf",
        lambda http, url, cache, name: (url.encode() + b"%PDF", None),
    )
    monkeypatch.setattr(
        notices,
        "pdf_text",
        lambda body: texts[body.decode().split("date=")[1][: -len("%PDF")]],
    )
    store = MemoryStore()
    report = notices.collect_notices(
        db,
        None,
        store,
        dry_run=False,
        page_body=page.encode(),
        now=now or datetime(2026, 9, 23, 18, 0, tzinfo=UTC),
    )
    return report, store


RESTORE_TEXTS = {
    "260803_150925": BOARD_LAYOUT.replace(
        "Restore Sanity (41412)", "Bertschinger (19336)"
    ),
    "260806_140546": BOARD_LAYOUT,
    "260806_140546_N1": BOARD_LAYOUT.replace(
        "HEAD, MARTHA M", "MADURO DISTRIBUTORS INC"
    )
    .replace("Employer: INVESTOR\n", "")
    .replace("50,000.00", "15,000.00"),
}


def test_the_collector_keeps_each_pdf_once_and_dates_the_copy(db, monkeypatch):
    report, store = _collect(db, monkeypatch, RESTORE_TEXTS)
    assert report.ok and report.new == 3 and report.parse_failures == []
    assert len(store.objects) == 3
    copy = service.latest_notice_copy(db)
    assert copy.notice_count == 3 and copy.covered_years == [2026]

    calls = []
    monkeypatch.setattr(
        notices,
        "fetch_pdf",
        lambda *args: calls.append(args) or (None, "should not fetch"),
    )
    again = notices.collect_notices(
        db, None, store, dry_run=False, page_body=NOTICE_PAGE.encode()
    )
    assert again.already_held == 3 and again.new == 0 and calls == []


def test_a_failed_page_read_keeps_the_records_and_moves_no_copy_date(db, monkeypatch):
    _collect(db, monkeypatch, RESTORE_TEXTS)
    before = service.latest_notice_copy(db).fetched_at
    report = notices.collect_notices(
        db, None, MemoryStore(), dry_run=False, page_body=b"<html>maintenance</html>"
    )
    assert not report.ok
    assert service.latest_notice_copy(db).fetched_at == before
    assert db.execute(text("SELECT count(*) FROM cf_contribution_notice")).scalar() == 3


def test_a_dry_run_writes_nothing(db, monkeypatch):
    monkeypatch.setattr(notices, "fetch_pdf", lambda *a: (b"x%PDF", None))
    monkeypatch.setattr(notices, "pdf_text", lambda body: BOARD_LAYOUT)
    report = notices.collect_notices(
        db, None, None, dry_run=True, page_body=NOTICE_PAGE.encode()
    )
    assert report.new == 3
    assert db.execute(text("SELECT count(*) FROM cf_contribution_notice")).scalar() == 0
    assert service.latest_notice_copy(db) is None


def _restore_sanity_money(db, *, september_report=True):
    published = Published(db)
    _receipt(
        db,
        published.contributions,
        reg_num=RESTORE_SANITY,
        contributor="Head, Martha M",
        amount="50000",
        on=date(2026, 8, 6),
        year=2026,
        name="Restore Sanity",
    )
    db.commit()
    snapshot = _filings_snapshot(db)
    _filer(
        db,
        snapshot,
        RESTORE_SANITY,
        kind=FilerKind.political_committee_or_fund,
        name="Restore Sanity",
    )
    if september_report:
        _report(
            db,
            snapshot,
            RESTORE_SANITY,
            report_name="2026 September Report",
            cut_off=date(2026, 9, 15),
        )
    return published


def test_notice_status_matches_ignoring_case_and_says_so_when_it_cannot(
    db, monkeypatch, client
):
    _collect(db, monkeypatch, RESTORE_TEXTS)
    published = _restore_sanity_money(db)
    body = client.get(f"/api/v1/committees/{RESTORE_SANITY}/notices?year=2026").json()[
        "data"
    ]
    assert body["release_id"] == str(published.release.id)
    assert body["contributions_snapshot_id"] == str(published.contributions.id)
    assert body["state"] == "listed"
    assert body["threshold"] == service.THRESHOLD_COMMITTEE
    assert body["copied_on"] == "2026-09-23"
    windows = body["windows"]
    assert [w["key"] for w in windows] == [notices.PRE_PRIMARY, notices.PRE_GENERAL]
    assert (windows[0]["start"], windows[0]["end"]) == ("2026-07-21", "2026-08-10")
    rows = {n["contributor"]: n for n in windows[0]["notices"]}
    head = rows["HEAD, MARTHA M"]
    assert head["status"] == "matched"
    assert head["matched_payment"]["contributor"] == "Head, Martha M"
    # Maduro's gift falls inside the September report and no row matches it exactly.
    assert rows["MADURO DISTRIBUTORS INC"]["status"] == "no_exact_match"
    assert windows[1]["notices"] == []
    # The officer is never served.
    assert "Gantt" not in json.dumps(body)
    assert "treasurer" not in json.dumps(body)


@pytest.mark.parametrize(
    "head_received,maduro_received,maduro_contribution,expected",
    [
        (
            "August 07, 2026",
            None,
            "08/06/2026",
            ["HEAD, MARTHA M", "MADURO DISTRIBUTORS INC"],
        ),
        (
            None,
            "August 07, 2026",
            "08/06/2026",
            ["MADURO DISTRIBUTORS INC", "HEAD, MARTHA M"],
        ),
        (None, None, "08/06/2026", ["HEAD, MARTHA M", "MADURO DISTRIBUTORS INC"]),
        (
            "August 07, 2026",
            "August 08, 2026",
            "08/06/2026",
            ["MADURO DISTRIBUTORS INC", "HEAD, MARTHA M"],
        ),
        (
            "August 07, 2026",
            "August 07, 2026",
            "08/06/2026",
            ["HEAD, MARTHA M", "MADURO DISTRIBUTORS INC"],
        ),
        (
            "August 07, 2026",
            None,
            "08/08/2026",
            ["MADURO DISTRIBUTORS INC", "HEAD, MARTHA M"],
        ),
    ],
)
def test_notice_date_order_keeps_missing_received_dates_and_exact_matching(
    db,
    monkeypatch,
    client,
    head_received,
    maduro_received,
    maduro_contribution,
    expected,
):
    texts = dict(RESTORE_TEXTS)
    for identifier, received in (
        ("260806_140546", head_received),
        ("260806_140546_N1", maduro_received),
    ):
        texts[identifier] = texts[identifier].replace(
            "Received by the Board August 07, 2026\n",
            f"Received by the Board {received}\n" if received else "",
        )
    texts["260806_140546_N1"] = texts["260806_140546_N1"].replace(
        "Date: 08/06/2026", f"Date: {maduro_contribution}"
    )
    collected, _store = _collect(db, monkeypatch, texts)
    assert collected.ok and collected.parse_failures == []
    _restore_sanity_money(db)

    response = client.get(f"/api/v1/committees/{RESTORE_SANITY}/notices?year=2026")
    assert response.status_code == 200
    body = response.json()["data"]
    rows = body["windows"][0]["notices"]
    assert len(rows) == 2
    assert [row["contributor"] for row in rows] == expected
    by_name = {row["contributor"]: row for row in rows}
    head, maduro = by_name["HEAD, MARTHA M"], by_name["MADURO DISTRIBUTORS INC"]
    assert head["received_on"] == ("2026-08-07" if head_received else None)
    assert maduro["received_on"] == (
        datetime.strptime(maduro_received, "%B %d, %Y").date().isoformat()
        if maduro_received
        else None
    )
    assert head["contribution_date"] == "2026-08-06"
    assert (
        maduro["contribution_date"]
        == datetime.strptime(maduro_contribution, "%m/%d/%Y").date().isoformat()
    )
    assert head["status"] == "matched" and head["matched_payment"] is not None
    assert maduro["status"] == "no_exact_match" and maduro["matched_payment"] is None
    assert Decimal(head["amount"]) == Decimal("50000")
    assert Decimal(maduro["amount"]) == Decimal("15000")
    pdf_prefix = (
        "https://cfb.mn.gov/rptViewer/Main.php?do=viewPDF&year=26&type=notice"
        "&period=PrePrimary&se=0&regnum=41412&date="
    )
    assert head["pdf_url"] == pdf_prefix + "260806_140546"
    assert maduro["pdf_url"] == pdf_prefix + "260806_140546_N1"


@pytest.mark.parametrize("missing_received", [False, True])
def test_notices_with_equal_dates_and_amount_have_stable_id_order(
    db, monkeypatch, missing_received
):
    texts = dict(RESTORE_TEXTS)
    texts["260806_140546_N1"] = texts["260806_140546_N1"].replace(
        "15,000.00", "50,000.00"
    )
    if missing_received:
        texts = {
            identifier: body.replace("Received by the Board August 07, 2026\n", "")
            for identifier, body in texts.items()
        }
    collected, _store = _collect(db, monkeypatch, texts)
    assert collected.ok
    original_scalars = db.scalars
    rows = original_scalars(
        select(models.CampaignFinanceContributionNotice).where(
            models.CampaignFinanceContributionNotice.registration_number
            == RESTORE_SANITY
        )
    ).all()
    assert len(rows) == 2
    expected_ids = sorted((str(row.id) for row in rows), reverse=True)

    for ordered in (rows, list(reversed(rows))):

        class NoticeRows:
            def all(self):
                return list(ordered)

        def scalars(statement, *args, **kwargs):
            if (
                statement.column_descriptions[0].get("entity")
                is models.CampaignFinanceContributionNotice
            ):
                return NoticeRows()
            return original_scalars(statement, *args, **kwargs)

        monkeypatch.setattr(db, "scalars", scalars)
        answer = service.committee_notices(
            db,
            registration_number=RESTORE_SANITY,
            year=2026,
            contributions_snapshot_id=None,
            kind=FilerKind.political_committee_or_fund,
            office=None,
        )
        assert [notice.id for notice in answer.windows[0].notices] == expected_ids


def test_a_gift_after_the_latest_report_is_not_yet_on_a_report(db, monkeypatch, client):
    _collect(db, monkeypatch, RESTORE_TEXTS)
    _restore_sanity_money(db, september_report=False)
    snapshot = filings.live_filings_snapshot(db)
    _report(db, snapshot, RESTORE_SANITY, cut_off=date(2026, 7, 20))
    body = client.get(f"/api/v1/committees/{RESTORE_SANITY}/notices?year=2026").json()[
        "data"
    ]
    assert body["report_covered_through"] == "2026-07-20"
    rows = {n["contributor"]: n["status"] for n in body["windows"][0]["notices"]}
    assert rows["MADURO DISTRIBUTORS INC"] == "not_yet_on_a_report"
    assert rows["HEAD, MARTHA M"] == "matched"


def test_without_a_known_report_end_no_notice_claims_to_follow_one(
    db, monkeypatch, client
):
    _collect(db, monkeypatch, RESTORE_TEXTS)
    _restore_sanity_money(db, september_report=False)
    body = client.get(f"/api/v1/committees/{RESTORE_SANITY}/notices?year=2026").json()[
        "data"
    ]
    assert body["report_covered_through"] is None
    rows = {n["contributor"]: n["status"] for n in body["windows"][0]["notices"]}
    assert rows["MADURO DISTRIBUTORS INC"] == "no_exact_match"


def test_no_copy_yet_is_never_held_for_a_day(db, client):
    _restore_sanity_money(db)
    answer = client.get(f"/api/v1/committees/{RESTORE_SANITY}/notices?year=2026")
    assert answer.json()["data"]["state"] == "unavailable"
    assert "stale-while-revalidate=86400" not in answer.headers.get("cache-control", "")


def test_the_card_is_absent_for_a_party_unit_and_for_an_uncovered_year(
    db, monkeypatch, client
):
    _collect(db, monkeypatch, RESTORE_TEXTS)
    _restore_sanity_money(db)
    snapshot = filings.live_filings_snapshot(db)
    _filer(db, snapshot, "20003", kind=FilerKind.party_unit, name="MN DFL")
    party = service.committee_notices(
        db,
        registration_number="20003",
        year=2026,
        contributions_snapshot_id=None,
        kind=FilerKind.party_unit,
        office=None,
    )
    assert party.state == "no_windows" and party.windows == ()
    body = client.get(f"/api/v1/committees/{RESTORE_SANITY}/notices?year=2025").json()[
        "data"
    ]
    assert body["state"] == "not_covered" and body["windows"] == []


def test_an_excluded_window_is_not_drawn(db, monkeypatch):
    _collect(db, monkeypatch, RESTORE_TEXTS)
    db.add(
        models.CampaignFinanceNoticeWindowExclusion(
            registration_number="99999",
            election_year=2026,
            window=notices.PRE_GENERAL,
            reason="not_on_general_ballot",
            source_url=notices.GENERAL_CANDIDATES_URL,
            determined_at=datetime(2026, 9, 23, tzinfo=UTC),
        )
    )
    db.commit()
    answer = service.committee_notices(
        db,
        registration_number="99999",
        year=2026,
        contributions_snapshot_id=None,
        kind=FilerKind.candidate_committee,
        office="House",
    )
    assert [w.key for w in answer.windows] == [notices.PRE_PRIMARY]
    assert answer.threshold == service.THRESHOLD_HALF_LIMIT


def test_no_route_adds_a_notice_amount_into_money_in(db, monkeypatch, client):
    _collect(db, monkeypatch, RESTORE_TEXTS)
    _restore_sanity_money(db)
    payments = client.get(
        f"/api/v1/committees/{RESTORE_SANITY}/payments?direction=received&year=2026"
    ).json()["data"]
    # The notice for this same gift exists; the list still holds exactly the 1 row.
    assert len(payments["payments"]) == 1
    assert Decimal(str(payments["payments"][0]["amount"])) == Decimal("50000")


# --- Statements --------------------------------------------------------------------


REPORTS = {
    "A": ("2026 1st Quarter Report", date(2026, 3, 31)),
    "B": ("2026 June Report", date(2026, 5, 31)),
    "C": ("2026 Pre-Primary Report", date(2026, 7, 20)),
    "D": ("2026 September Report", date(2026, 9, 15)),
}


def _statement(db, number, *, reading=None, held=True, period="D"):
    name, cut_off = REPORTS[period]
    row = models.CampaignFinanceDisclosureStatement(
        recipient_registration_number=RESTORE_SANITY,
        filing_year=2026,
        report_period=period,
        report_name=name,
        report_cut_off=cut_off,
        statement_number=number,
        listed_under_reports=[name],
        first_listed_at=datetime(2026, 9, 23, tzinfo=UTC),
        last_listed_at=datetime(2026, 9, 23, tzinfo=UTC),
        document_hash="a" * 64 if held else None,
        object_key=f"campaign-finance/disclosure-statement/{period}{number}.pdf.gz"
        if held
        else None,
        compressed_hash="b" * 64 if held else None,
    )
    db.add(row)
    db.flush()
    if reading is not None:
        reading.statement_id = row.id
        db.add(reading)
    db.commit()
    return row


def _read(donor, on, amount, *, state="read", repeat_of=None):
    reading = models.CampaignFinanceDisclosureStatementReading(
        state=models.DisclosureStatementReadingState(state),
        donor_name=donor,
        recipient_name="Restore Sanity",
        repeat_of_period=repeat_of[0] if repeat_of else None,
        repeat_of_number=repeat_of[1] if repeat_of else None,
        gift_date=on,
        gift_amount=Decimal(amount),
        reviewed_by="Alethical, LLC",
        evidence="test",
        document_hash_read="a" * 64,
    )
    if state == "read":
        reading.box = 3
        reading.line_a = Decimal(amount)
        reading.signed_on = date(2026, 9, 20)
        reading.received_on = date(2026, 9, 21)
        reading.sources.append(
            models.CampaignFinanceDisclosureStatementSource(
                position=1,
                name="Uihlein, Richard E.",
                city="Lake Bluff",
                state="IL",
                amount=Decimal(amount),
            )
        )
    return reading


def test_a_statement_the_board_does_not_hold_is_kept_listed_and_fails_nothing(
    db, monkeypatch
):
    served, missing, broken = (_statement(db, n, held=False) for n in (1, 2, 3))
    answers = {
        1: b"%PDF-1.4 scanned statement",
        2: b"Requested file not found.",
        3: b"<html>maintenance</html>",
    }
    monkeypatch.setattr(notices, "PDF_SPACING_SECONDS", 0)
    monkeypatch.setattr(
        notices,
        "get_bytes",
        lambda http, url: (200, answers[int(url.rsplit("disc=", 1)[1])]),
    )
    fetched, failures, not_served = notices.fetch_missing_statement_pdfs(
        db, None, MemoryStore()
    )
    assert fetched == 1
    assert len(not_served) == 1 and "disc=2" in not_served[0]
    assert len(failures) == 1 and "disc=3" in failures[0]
    for row in (served, missing, broken):
        db.refresh(row)
    assert served.document_hash is not None
    assert missing.document_hash is None and broken.document_hash is None


def test_a_statement_attaches_only_to_the_gift_it_names(db, client):
    published = Published(db)
    kw = dict(
        reg_num=RESTORE_SANITY,
        year=2026,
        name="Restore Sanity",
        contributor_type="Other",
    )
    named = _receipt(
        db,
        published.contributions,
        contributor="RESTORATION OF AMERICA PAC",
        amount="5000000",
        on=date(2026, 8, 27),
        **kw,
    )
    _receipt(
        db,
        published.contributions,
        contributor="RESTORATION OF AMERICA PAC",
        amount="1095000",
        on=date(2026, 3, 17),
        **kw,
    )
    rslc = _receipt(
        db,
        published.contributions,
        contributor="Republican State Leadership Committee",
        amount="50000",
        on=date(2026, 8, 28),
        **kw,
    )
    db.commit()
    _statement(
        db, 2, reading=_read("Restoration of America PAC", date(2026, 8, 27), "5000000")
    )
    _statement(
        db,
        1,
        reading=_read(
            "Republican State Leadership Committee",
            date(2026, 8, 28),
            "50000",
            state="gift_identified",
        ),
    )
    # Listed but read by nobody: attaches to nothing.
    unread = _statement(db, 1, period="B")
    # A reading whose gift is dated a day off matches no row.
    off_by_a_day = _statement(
        db,
        1,
        period="A",
        reading=_read("Restoration of America PAC", date(2026, 3, 18), "1095000"),
    )
    # A repeat of an earlier document is kept and never shown, linked or not.
    _statement(
        db,
        2,
        period="C",
        reading=_read(
            "Restoration of America PAC",
            date(2026, 3, 18),
            "1095000",
            repeat_of=("A", 1),
        ),
    )
    db.add(
        models.CampaignFinanceStatementScan(
            started_at=datetime(2026, 9, 23, 17, tzinfo=UTC),
            completed_at=datetime(2026, 9, 23, 18, tzinfo=UTC),
            catalogues_read=1,
            statements_listed=4,
            scope="test",
        )
    )
    db.commit()

    body = client.get(
        f"/api/v1/committees/{RESTORE_SANITY}/payments?direction=received&year=2026"
    ).json()["data"]
    attached = {s["record_number"]: s for s in body["disclosure_statements"]}
    assert set(attached) == {named, rslc}
    assert attached[named]["state"] == "read"
    assert attached[named]["pdf_url"].endswith("period=D&regnum=41412&disc=2")
    assert attached[rslc]["state"] == "gift_identified"
    assert body["statements_copied_on"] == "2026-09-22"

    detail = client.get(
        f"/api/v1/campaign-finance/disclosure-statements/{attached[named]['statement_id']}"
    ).json()["data"]
    assert detail["box"] == 3
    assert [(s["name"], s["city"], s["state"]) for s in detail["sources"]] == [
        ("Uihlein, Richard E.", "Lake Bluff", "IL")
    ]
    assert Decimal(str(detail["sources"][0]["amount"])) == Decimal("5000000")
    assert detail["line_b"] is None and detail["line_c"] is None
    assert "zip" not in json.dumps(detail).lower()

    held = client.get(
        f"/api/v1/campaign-finance/disclosure-statements/{attached[rslc]['statement_id']}"
    ).json()["data"]
    assert held["state"] == "gift_identified"
    assert held["sources"] == [] and held["box"] is None

    # The statements that match no row, known without the payment list.
    listed = client.get(
        f"/api/v1/committees/{RESTORE_SANITY}/disclosure-statements?year=2026"
    ).json()["data"]
    assert listed["state"] == "listed"
    by_id = {item["id"]: item for item in listed["statements"]}
    assert set(by_id) == {str(unread.id), str(off_by_a_day.id)}
    assert by_id[str(unread.id)]["state"] == "not_read"
    assert by_id[str(unread.id)]["donor_name"] is None
    assert by_id[str(unread.id)]["gift_amount"] is None
    assert by_id[str(unread.id)]["pdf_url"].endswith("period=B&regnum=41412&disc=1")
    assert by_id[str(off_by_a_day.id)]["donor_name"] == "Restoration of America PAC"
    # Earliest report first.
    assert [item["report_period"] for item in listed["statements"]] == ["A", "B"]
    assert listed["copied_on"] == "2026-09-22"


def test_matching_reads_the_whole_year_not_the_page_a_reader_is_on(db, client):
    published = Published(db)
    kw = dict(
        reg_num=RESTORE_SANITY,
        year=2026,
        name="Restore Sanity",
        contributor_type="Other",
    )
    for day in range(1, 4):
        _receipt(
            db,
            published.contributions,
            contributor=f"Donor {day}",
            amount="10",
            on=date(2026, 1, day),
            **kw,
        )
    late = _receipt(
        db,
        published.contributions,
        contributor="SAM NUTRITION",
        amount="5000",
        on=date(2026, 4, 21),
        **kw,
    )
    db.commit()
    _statement(
        db, 1, period="B", reading=_read("SAM Nutrition", date(2026, 4, 21), "5000")
    )
    first_page = client.get(
        f"/api/v1/committees/{RESTORE_SANITY}/payments?direction=received&year=2026&limit=2&sort=amount"
    ).json()["data"]
    assert [s["record_number"] for s in first_page["disclosure_statements"]] == [late]
    later = client.get(
        f"/api/v1/committees/{RESTORE_SANITY}/payments?direction=received&year=2026&limit=2&offset=2&sort=amount"
    ).json()["data"]
    assert later["disclosure_statements"] == []
    listed = client.get(
        f"/api/v1/committees/{RESTORE_SANITY}/disclosure-statements?year=2026"
    ).json()["data"]
    assert listed["statements"] == [] and listed["copied_on"] is None


def test_with_no_payment_rows_every_statement_stays_listed(db):
    _statement(
        db, 2, reading=_read("Restoration of America PAC", date(2026, 8, 27), "5000000")
    )
    links = service.statement_links(db, RESTORE_SANITY, 2026, None)
    assert links.linked == {} and len(links.unlinked) == 1


def test_made_payments_carry_no_statements(db, client):
    _restore_sanity_money(db)
    _statement(db, 2, reading=_read("Head, Martha M", date(2026, 8, 6), "50000"))
    made = client.get(
        f"/api/v1/committees/{RESTORE_SANITY}/payments?direction=made&year=2026"
    )
    assert made.status_code == 200
    assert made.json()["data"]["disclosure_statements"] == []
    received = client.get(
        f"/api/v1/committees/{RESTORE_SANITY}/payments?direction=received&year=2026"
    ).json()["data"]
    assert len(received["disclosure_statements"]) == 1


def test_a_reading_is_refused_when_the_kept_images_differ(db):
    statement = _statement(db, 3)
    store = MemoryStore()
    reading = notices.reading_from_json(
        {
            "recipient_registration_number": RESTORE_SANITY,
            "filing_year": 2026,
            "report_period": "D",
            "statement_number": 3,
            "image_fingerprint": "not-the-images",
            "state": "gift_identified",
            "donor_name": "Restoration of America PAC",
            "gift_date": "2026-09-15",
            "gift_amount": "5000000.00",
            "evidence": "test",
        },
        "Alethical, LLC",
    )
    import gzip
    import hashlib

    body = gzip.compress(b"%PDF-1.4 not an image pdf", mtime=0)
    store.objects[statement.object_key] = body
    statement.compressed_hash = hashlib.sha256(body).hexdigest()
    db.commit()

    def fingerprint(_body):
        return "the-real-images"

    original = notices.statement_image_fingerprint
    notices.statement_image_fingerprint = fingerprint
    try:
        outcome = notices.record_statement_reading(db, store, reading, dry_run=False)
    finally:
        notices.statement_image_fingerprint = original
    assert outcome.startswith("refused") and "images" in outcome
    assert (
        db.execute(
            text("SELECT count(*) FROM cf_disclosure_statement_reading")
        ).scalar()
        == 0
    )


def test_a_read_statement_must_name_its_box():
    with pytest.raises(ValueError):
        notices.reading_from_json(
            {
                "recipient_registration_number": RESTORE_SANITY,
                "filing_year": 2026,
                "report_period": "D",
                "statement_number": 2,
                "image_fingerprint": "x",
                "state": "read",
                "donor_name": "Restoration of America PAC",
                "gift_date": "2026-08-27",
                "gift_amount": "5000000.00",
                "evidence": "test",
            },
            "Alethical, LLC",
        )


def test_the_launch_readings_file_is_well_formed():
    from pathlib import Path

    path = (
        Path(__file__).resolve().parents[1]
        / "pipeline"
        / "data"
        / "disclosure_statement_readings.json"
    )
    items = json.loads(path.read_text())["readings"]
    readings = {
        (r.report_period, r.statement_number): r
        for r in (notices.reading_from_json(item, "Alethical, LLC") for item in items)
    }
    assert set(readings) == {
        ("A", 1),
        ("A", 2),
        ("B", 1),
        ("B", 2),
        ("C", 1),
        ("C", 2),
        ("C", 3),
        ("D", 1),
        ("D", 2),
        ("D", 3),
        ("D", 4),
    }
    # Restoration of America PAC's 5 gifts each carry 1 read statement, and every one
    # prints its source exactly as the filing spells it.
    roa = [r for r in readings.values() if r.donor_name == "Restoration of America PAC"]
    assert sorted(r.gift_date for r in roa) == [
        date(2026, 3, 17),
        date(2026, 6, 17),
        date(2026, 7, 21),
        date(2026, 8, 27),
        date(2026, 9, 15),
    ]
    for reading in roa:
        assert reading.state == "read" and reading.box == 3
        assert reading.sources == (
            ("Uihlein, Richard, E.", "Lake Bluff", "IL", reading.gift_amount),
        )
        assert reading.line_a == reading.gift_amount
        assert reading.line_b is None and reading.line_c is None
    # The 2 copies of the North Metro statement are 1 statement, shown once.
    repeat = readings[("C", 2)]
    assert (repeat.repeat_of_period, repeat.repeat_of_number) == ("B", 2)
    assert notices.repeats_match(readings[("B", 2)], repeat)
    # Held, not read: the 2 Republican State Leadership Committee statements.
    assert readings[("D", 1)].state == "gift_identified"
    assert readings[("C", 1)].state == "gift_identified"
    # No read statement guesses a date the form does not state.
    assert (
        readings[("B", 2)].signed_on is None and readings[("B", 2)].received_on is None
    )


def test_refresh_existing_detects_same_url_correction_and_keeps_old_bytes(
    db, monkeypatch
):
    report, store = _collect(db, monkeypatch, RESTORE_TEXTS)
    old_hashes = set(
        db.scalars(select(models.CampaignFinanceContributionNotice.document_hash))
    )
    old_objects = set(store.objects)
    monkeypatch.setattr(notices, "fetch_pdf", lambda *a: (b"changed PDF", None))
    monkeypatch.setattr(notices, "pdf_text", lambda body: BOARD_LAYOUT)
    report = notices.collect_notices(
        db,
        None,
        store,
        dry_run=False,
        page_body=NOTICE_PAGE.encode(),
        refresh_existing=True,
    )
    assert report.changed == 3 and report.new == 0
    assert old_objects <= set(store.objects)
    assert not old_hashes.intersection(
        db.scalars(select(models.CampaignFinanceContributionNotice.document_hash))
    )
    report = notices.collect_notices(
        db,
        None,
        store,
        dry_run=False,
        page_body=NOTICE_PAGE.encode(),
        refresh_existing=True,
    )
    assert report.changed == 0 and report.already_held == 3


def test_statement_correction_hides_old_review_until_matching_bytes_are_reviewed(
    db, monkeypatch
):
    row = _statement(db, 1, reading=_read("Old donor", date(2026, 1, 1), "10"))
    assert service.statement_detail(db, row.id) is not None
    monkeypatch.setattr(notices, "fetch_pdf", lambda *a: (b"%PDF changed scan", None))
    fetched, failures, _ = notices.fetch_missing_statement_pdfs(
        db,
        None,
        MemoryStore(),
        refresh_existing=True,
    )
    assert fetched == 1 and not failures
    assert service.statement_detail(db, row.id) is None
    result = service.statement_links(db, RESTORE_SANITY, 2026, None)
    assert not result.linked
    assert result.unlinked[0].state == "not_read"


def test_statement_copy_date_uses_exact_displayed_records_not_newer_unrelated_scan(db):
    from alethical.api.services.committee_notices import statements_copied_on
    from sqlalchemy import update

    first = _statement(db, 1, period="A")
    second = _statement(db, 2, period="B")
    db.add(
        models.CampaignFinanceStatementScan(
            started_at=datetime(2026, 10, 24, 15, tzinfo=UTC),
            completed_at=datetime(2026, 10, 24, 16, tzinfo=UTC),
            catalogues_read=1,
            statements_listed=1,
            scope="an unrelated subset",
        )
    )
    db.commit()
    # Listing fixture was copied at midnight UTC, September22 in Minnesota.
    assert statements_copied_on(db, [str(first.id)]) == date(2026, 9, 22)
    db.execute(
        update(models.CampaignFinanceDisclosureStatement)
        .where(models.CampaignFinanceDisclosureStatement.id == second.id)
        .values(last_listed_at=datetime(2026, 10, 9, 15, tzinfo=UTC))
    )
    db.commit()
    assert statements_copied_on(db, [str(first.id), str(second.id)]) is None


def test_missing_statement_recheck_distinguishes_an_older_retained_copy(
    db, monkeypatch
):
    missing = _statement(db, 1, held=False)
    retained = _statement(db, 2, held=True)
    monkeypatch.setattr(notices, "PDF_SPACING_SECONDS", 0)
    monkeypatch.setattr(
        notices, "get_bytes", lambda *args: (200, b"Requested file not found.")
    )
    report = notices.scan_catalogues_for_statements(
        db,
        None,
        MemoryStore(),
        filers=[],
        segment=(2025, 2026),
        scope="all",
        dry_run=False,
        refresh_existing=True,
    )
    assert len(report.not_served) == 2
    assert report.not_served_with_copy == 1
    assert not report.failures
    db.refresh(missing)
    db.refresh(retained)
    assert missing.document_hash is None and retained.document_hash == "a" * 64


def test_held_notices_share_a_fenced_write_and_keep_unread_fields_visible(
    db, monkeypatch
):
    from sqlalchemy import event

    _, store = _collect(db, monkeypatch, RESTORE_TEXTS)
    notice = models.CampaignFinanceContributionNotice
    row = db.scalar(select(notice).where(notice.registration_number == RESTORE_SANITY))
    row.parse_error = "missing required field"
    db.commit()
    calls = []
    engine = db.get_bind()

    def count_writers(conn, cursor, statement, parameters, context, executemany):
        if (
            "INSERT INTO cf_refresh_state" in statement
            and "notice_statement_writer" in str(parameters)
        ):
            calls.append(1)

    event.listen(engine, "before_cursor_execute", count_writers)
    try:
        page = NOTICE_PAGE.replace("Restore Sanity - 41412", "New spelling")
        monkeypatch.setattr(notices, "fetch_pdf", lambda *a: pytest.fail("unchanged"))
        result = notices.collect_notices(
            db, None, store, dry_run=False, page_body=page.encode()
        )
    finally:
        event.remove(engine, "before_cursor_execute", count_writers)
    assert len(calls) == 1
    assert result.already_held == 3 and len(result.parse_failures) == 1
    assert row.committee_name_as_listed == "New spelling"
    assert row.parse_error == "missing required field"


@pytest.mark.parametrize(
    "page",
    [
        "<h2>Candidate Committee</h2>",
        NOTICE_PAGE.replace("260806_140546_N1", "260806_140546").replace(
            "08/06/2026", "08/07/2026", 1
        ),
    ],
)
def test_suspicious_notice_list_cannot_replace_complete_copy(db, monkeypatch, page):
    _, store = _collect(db, monkeypatch, RESTORE_TEXTS)
    before = service.latest_notice_copy(db)
    assert before is not None
    report = notices.collect_notices(
        db, None, store, dry_run=False, page_body=page.encode()
    )
    assert report.page_errors
    assert service.latest_notice_copy(db) is before


def test_identical_repeated_link_is_one_notice_across_retries(db, monkeypatch):
    page = NOTICE_PAGE.replace("260806_140546_N1", "260806_140546")
    first, store = _collect(db, monkeypatch, RESTORE_TEXTS, page=page)
    assert first.ok and first.new == 2 and len(store.objects) == 2
    second = notices.collect_notices(
        db, None, store, dry_run=False, page_body=page.encode()
    )
    assert second.ok and second.new == 0 and second.already_held == 2
    copy = service.latest_notice_copy(db)
    assert second.repeated_links == 1 and copy is not None and copy.notice_count == 2


def test_failed_new_notice_after_held_batch_retries_without_advancing_copy(
    db, monkeypatch
):
    from alethical.pipeline import notice_collection_lock as lock

    _, store = _collect(db, monkeypatch, RESTORE_TEXTS)
    before = service.latest_notice_copy(db)
    assert before is not None
    page = NOTICE_PAGE.replace(
        "</dl></div></div>",
        next(
            line for line in NOTICE_PAGE.splitlines() if "260806_140546_N1" in line
        ).replace("260806_140546_N1", "260806_140546_N2")
        + "</dl></div></div>",
    )
    calls = []

    def fail(*args):
        calls.append(args[-1])
        return None, "missing"

    monkeypatch.setattr(notices, "fetch_pdf", fail)
    report = notices.collect_notices(
        db, None, store, dry_run=False, page_body=page.encode()
    )
    assert not report.ok and len(calls) == 1 and report.already_held == 3
    assert service.latest_notice_copy(db) is before
    assert not db.info[lock.INFO_KEY]
    monkeypatch.setattr(notices, "fetch_pdf", lambda *a: (b"recovered", None))
    monkeypatch.setattr(notices, "pdf_text", lambda *a: BOARD_LAYOUT)
    report = notices.collect_notices(
        db, None, store, dry_run=False, page_body=page.encode()
    )
    assert report.ok and report.new == 1 and report.already_held == 3
    assert service.latest_notice_copy(db) is not before


def test_statement_pdf_download_leaves_shared_notice_writer_free(db, monkeypatch):
    from alethical.pipeline.notice_collection_lock import KEY, INFO_KEY

    _statement(db, 1, held=False)

    def fetch(*args):
        owners = db.info[INFO_KEY]
        assert "statement_collector" in owners and KEY not in owners
        return b"%PDF replacement", None

    monkeypatch.setattr(notices, "fetch_pdf", fetch)
    assert notices.fetch_missing_statement_pdfs(db, None, MemoryStore()) == (1, [], [])


def test_slow_notice_download_cannot_replace_a_newer_amendment(db, monkeypatch):
    from alethical.pipeline.notice_collection_lock import (
        hold_notice_writer,
        notice_commit,
    )

    _, store = _collect(db, monkeypatch, RESTORE_TEXTS)
    model = models.CampaignFinanceContributionNotice

    def fetch(*args):
        with get_session_factory()() as newer, hold_notice_writer(newer):
            for row in newer.scalars(select(model)):
                row.document_hash = "a" * 64
                row.amendment_index = (row.amendment_index or 0) + 1
            notice_commit(newer)
        return b"%PDF older", None

    monkeypatch.setattr(notices, "fetch_pdf", fetch)
    monkeypatch.setattr(notices, "pdf_text", lambda body: BOARD_LAYOUT)
    report = notices.collect_notices(
        db,
        None,
        store,
        dry_run=False,
        page_body=NOTICE_PAGE.encode(),
        refresh_existing=True,
    )
    assert report.fetch_failures and not report.ok
    db.expire_all()
    assert set(db.scalars(select(model.document_hash))) == {"a" * 64}


def test_late_statement_download_preserves_newer_copy(db, monkeypatch):
    from alethical.pipeline.notice_collection_lock import (
        hold_notice_writer,
        notice_commit,
    )

    row = _statement(db, 1, held=False)

    def fetch(*args):
        with get_session_factory()() as newer, hold_notice_writer(newer):
            saved = newer.get(models.CampaignFinanceDisclosureStatement, row.id)
            saved.document_hash = "b" * 64
            notice_commit(newer)
        return b"%PDF older", None

    monkeypatch.setattr(notices, "fetch_pdf", fetch)
    fetched, failed, _ = notices.fetch_missing_statement_pdfs(db, None, MemoryStore())
    assert not fetched and len(failed) == 1
    db.refresh(row)
    assert row.document_hash == "b" * 64
