"""A party's B2B rows keep their beneficiary, source edition and printed totals."""

# ruff: noqa: F811
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from uuid import uuid4

import pytest
from dataclasses import replace
from sqlalchemy import func, select

from alethical.api.services.finance_approved_spending import lookup
from alethical.db.approved_spending import ApprovedReport
from alethical.db.session import get_db
from alethical.pipeline.party_approved_index import Edition, publish, record_catalogue
from alethical.pipeline.party_approved_spending import (
    UnreadableSchedule,
    parse_pages,
    parse_pdf,
)
from alethical.tests.finance_fixtures import finance_api, finance_db  # noqa: F401

URL = "/api/v1/finance/investigations/approved-spending"
DAY = date(2026, 10, 19)
ORIGINAL = Edition("20003", 2026, "E", False, 0, DAY)
AMENDED = Edition("20003", 2026, "E", False, 1, DAY)
COVER = """Period Covered: 01/01/2026 through 10/19/2026
Registration Number: 20003
Committee Name: State Party"""
HEAD = """Schedule B2B - CAN Approved Expenditures for Candidate Committees
Affected Committee: Example House Committee (Registered Id: 19069)
Vendor: Four Lions Media
Date  Purpose of expenditure         Paid        Unpaid       Total
10/11/2026    Direct mail         12.50       2.00       14.50"""
TAIL = """10/11/2026    Direct mail         12.50       2.00       14.50
Affected Committee: Other House Committee (Registered Id: 19444)
Vendor: Printer
10/19/2026    Printing        5.00   0.00    5.00
Total of itemized   30.00   4.00    34.00
Total of non-itemized 0.00 0.00 0.00
Totals  30.00 4.00 34.00
Schedule B3A - IE Independent Expenditures
10/19/2026   Digital Ads   777.00   0.00   777.00"""


def parse(pages=None, *, cover=COVER):
    pages = [cover, HEAD, TAIL] if pages is None else pages
    return parse_pages(
        pages,
        digest=sha256("\n".join(pages).encode()).hexdigest(),
        payer="20003",
        year=2026,
    )


def get(api, **params):
    api.app.dependency_overrides[get_db]().connection()
    r = api.get(URL, params=params)
    assert r.status_code == 200, r.text
    return r.json()["data"]


def test_reader_carries_context_and_keeps_repeated_filed_rows():
    d = parse()
    assert [
        (r.page, r.candidate, r.vendor, str(r.paid), str(r.unpaid)) for r in d.rows
    ] == [
        (2, "19069", "Four Lions Media", "12.50", "2.00"),
        (3, "19069", "Four Lions Media", "12.50", "2.00"),
        (3, "19444", "Printer", "5.00", "0.00"),
    ]
    assert d.non_itemized == (0, 0, 0)


@pytest.mark.parametrize(
    "pages",
    [
        [
            COVER,
            HEAD,
            TAIL.replace(
                "Total of itemized   30.00   4.00    34.00",
                "Total of itemized 31.00 4.00 35.00",
            ),
        ],
        [COVER, HEAD.replace("Registered Id: 19069", "Missing Id"), TAIL],
        [COVER.replace("20003", "20006"), HEAD, TAIL],
        [COVER, HEAD.replace("10/11/2026", "11/11/2026"), TAIL],
        [COVER, HEAD.replace("10/11/2026", "13/44/2026"), TAIL],
        [COVER, HEAD.replace("Vendor: Four Lions Media", "Vendor:"), TAIL],
        [COVER, "", HEAD, TAIL],
        [COVER, HEAD, TAIL.replace("12.50       2.00       14.50", "12.50 2.00 13.50")],
        [COVER + "\n7B Sch. B2B - CAN 50.00 0.00 50.00"],
    ],
)
def test_unresolved_or_incomplete_documents_are_never_published_as_zero(pages):
    with pytest.raises(UnreadableSchedule):
        parse(pages)


def test_explicit_zero_summary_with_no_schedule_is_a_real_checked_zero():
    d = parse([COVER + "\n7B     Sch. B2B - CAN        0.00        0.00          0.00"])
    assert not d.schedule and not d.rows


def test_unreadable_pdf_is_unavailable():
    with pytest.raises(UnreadableSchedule):
        parse_pdf(b"%PDF-123 broken", payer="20003", year=2026)


def test_support_is_separate_from_approved_rows_and_receipt_requires_source_match(
    finance_db, finance_api
):
    support = """Schedule B2A - CAN Contributions to Candidates
Affected Committee: Example House Committee (Registered Id: 19069)
10/19/2026   Consulting Services    0.00   500.00    500.00
Total of itemized   0.00 500.00 500.00"""
    d = parse([COVER, support, HEAD, TAIL])
    assert d.support_state == "checked" and len(d.support_rows) == 1
    ident, _ = publish(finance_db, AMENDED, d, uuid4())
    finance_db.flush()
    looked_up = get(finance_api, filing=ident, candidate="19069")
    assert looked_up["records"] == 2 and looked_up["paid"] == "25.00"
    (other,) = looked_up["related_support"]
    assert (
        other["candidate_receipts"] == []
    )  # Same names and period, different filed records.
    (row,) = other["direct_contributions"]
    assert row["purpose"] == "Consulting Services" and row["in_kind"] == "500.00"
    assert row["page"] == 2 and row["source"].endswith("#page=2")
    damaged = parse(
        [COVER, support.replace("0.00 500.00 500.00", "0.00 400.00 400.00"), HEAD, TAIL]
    )
    assert (
        len(damaged.rows) == 3
        and damaged.support_state == "unavailable"
        and not damaged.support_rows
    )


def test_only_current_amendment_counts_and_previous_edition_stays_readable(
    finance_db, finance_api
):
    batch = uuid4()
    old = parse([COVER, HEAD.replace("Four Lions Media", "Former payee"), TAIL])
    old_id, _ = publish(finance_db, ORIGINAL, old, batch)
    d = parse()
    new_id, created = publish(finance_db, AMENDED, d, batch)
    assert created and publish(finance_db, AMENDED, d, uuid4()) == (new_id, False)
    assert publish(finance_db, AMENDED, replace(d, digest="1" * 64), uuid4()) == (
        new_id,
        False,
    )
    with pytest.raises(UnreadableSchedule):
        publish(
            finance_db,
            ORIGINAL,
            parse(
                [
                    COVER
                    + "\n✔ Amendment   This report amends a previously filed report",
                    HEAD,
                    TAIL,
                ]
            ),
            batch,
        )
    record_catalogue(
        finance_db,
        payer="20003",
        year=2026,
        checked_at=datetime.now(UTC),
        editions=[AMENDED],
        batch=batch,
    )
    finance_db.flush()
    opts = {"year": 2026, "candidate": "19069", "vendor": "Four Lions Media"}
    # A corroboration must use the same current edition and printed rows,
    # refusing an incomplete page even when its last row would match.
    for limit, more in ((1, True), (2, False)):
        expected = lookup(finance_db, payer="20003", **opts, limit=limit)
        assert lookup(
            finance_db, payer="20003", **opts, limit=limit, rows_only=True
        ) == {
            "rows": expected["rows"],
            "has_more": more,
        }
    assert lookup(finance_db, year=1995, payer="20003", limit=1, rows_only=True) == {
        "rows": [],
        "has_more": False,
    }
    a = get(finance_api, **opts, limit=1)
    assert a["state"] == "reported" and a["records"] == 2 and a["has_more"]
    assert (a["paid"], a["unpaid"], a["total"]) == ("25.00", "4.00", "29.00")
    (r,) = a["rows"]
    assert (
        r["filing"] == new_id
        and r["amendment"] == 1
        and r["source"].endswith("#page=2")
    )
    assert (
        get(finance_api, **opts, limit=1, offset=1, version=a["version"])["rows"][0][
            "page"
        ]
        == 3
    )
    old_lookup = get(finance_api, filing=old_id, vendor="Former payee")
    assert old_lookup["records"] == 2
    assert [r["filing"] for r in old_lookup["other_editions"]] == [new_id]
    assert get(finance_api, payer="20003", candidate="19069")["filing"] is None
    assert get(finance_api, payer="20003", candidate="19069")["year"] == 2026
    assert finance_api.get(URL, params={"sort": "filing"}).status_code == 422
    sorted_rows = get(finance_api, filing=new_id, sort="filing")["rows"]
    assert [r["ordinal"] for r in sorted_rows] == [1, 2, 3]
    assert get(finance_api, filing=new_id, sort="amount")["rows"][0]["total"] == "14.50"
    assert (
        finance_api.get(URL, params={**opts, "version": "0000000000000000"}).status_code
        == 409
    )
    assert finance_db.scalar(select(func.count()).select_from(ApprovedReport)) == 2


def test_missing_newer_edition_and_overlapping_predecessor_never_double_count(
    finance_db, finance_api
):
    batch = uuid4()
    spring = Edition("20003", 2026, "C", False, 0, date(2026, 7, 20))
    early = parse(
        [
            COVER.replace("10/19/2026", "07/20/2026")
            + "\n7B Sch. B2B - CAN   0.00 0.00 0.00"
        ]
    )
    publish(finance_db, spring, early, batch)
    publish(finance_db, ORIGINAL, parse(), batch)
    record_catalogue(
        finance_db,
        payer="20003",
        year=2026,
        checked_at=datetime.now(UTC),
        editions=[spring, AMENDED],
        batch=batch,
    )
    finance_db.flush()
    missing = get(finance_api, year=2026, payer="20003")
    assert missing["state"] == "unavailable" and missing["paid"] is None
    assert missing["coverage"]["missing"] == 1
    publish(finance_db, AMENDED, parse(), batch)
    finance_db.flush()
    ready = get(finance_api, year=2026, payer="20003")
    assert ready["records"] == 3 and ready["coverage"]["superseded"] == 1
    assert ready["paid"] == "30.00"


def test_resuming_same_batch_observes_a_new_unknown_amendment(finance_db, finance_api):
    batch = uuid4()
    now = datetime.now(UTC)
    publish(finance_db, AMENDED, parse(), batch)
    for t, edition in [
        (now, AMENDED),
        (now + timedelta(seconds=3), replace(AMENDED, amendment=None)),
        (now + timedelta(seconds=1), AMENDED),
    ]:
        record_catalogue(
            finance_db,
            payer="20003",
            year=2026,
            checked_at=t,
            editions=[edition],
            batch=batch,
        )
    finance_db.flush()
    missing = get(finance_api, year=2026, payer="20003")
    assert (
        missing["state"] == "unavailable"
        and missing["paid"] is None
        and missing["coverage"]["missing"] == 1
    )


def test_index_discovers_a_new_party_and_only_requests_listed_amendments(
    finance_db, monkeypatch
):
    from types import SimpleNamespace
    from alethical.pipeline.campaign_finance_filings import (
        CatalogueReport,
        DirectoryFiler,
    )
    from alethical.db import models as m
    from scripts import index_party_approved_spending as cli

    party = DirectoryFiler(
        "20003", m.CampaignFinanceFilerKind.party_unit, "State Party"
    )
    report = CatalogueReport(
        "20003", 2026, "E", "Pre-general", DAY, False, 3, 2, None, (3, 0)
    )
    monkeypatch.setattr(cli, "fetch_directory", lambda *_: (None, [party], []))
    monkeypatch.setattr(cli, "fetch_catalogue", lambda *_: (None, [report], []))
    amendments = []

    def fetch(_http, **form):
        amendments.append(form["amendment_index"])
        return SimpleNamespace(body=b"original"), cli.DocumentOutcome.served, ""

    monkeypatch.setattr(cli, "fetch_document", fetch)
    monkeypatch.setattr(cli, "parse_pdf", lambda *_args, **_kwargs: parse())
    result = cli.run(
        finance_db, year=2026, history=True, apply=True, read_http=object()
    )
    assert result["published"] == 2 and sorted(amendments) == [0, 3]


@pytest.mark.parametrize(
    "boundary",
    [
        "Total for Four Lions Media 12.50 2.00 14.50",
        "Total for Example House Committee 12.50 2.00 14.50\nVendor: Next Vendor",
        "Next Vendor",
        "Unlabeled beneficiary\nVendor: Next Vendor",
        "Schedule B2B - CAN Approved Expenditures for Candidate Committees",
    ],
)
def test_reconciling_rows_cannot_inherit_closed_or_ambiguous_group(boundary):
    with pytest.raises(UnreadableSchedule):
        parse([COVER, HEAD + "\n" + boundary + "\n" + TAIL])


def test_unlabeled_group_on_a_continuation_page_cannot_inherit_previous_headers():
    with pytest.raises(UnreadableSchedule, match="Unresolved vendor or beneficiary"):
        parse([COVER, HEAD + "\nPage 2", "State Party\nNext Vendor\n" + TAIL])


def test_same_vendor_can_continue_across_a_page_and_then_close_before_next_vendor():
    last = """Schedule B2B - CAN Approved Expenditures for Candidate Committees
                 State Party
Date          Purpose of expenditure         Paid        Unpaid       Total
10/11/2026    Direct mail         12.50       2.00       14.50
              for the campaign
Total for Four Lions Media 25.00 4.00 29.00
Vendor: Printer
10/19/2026    Printing        5.00   0.00    5.00
Total for Printer 5.00 0.00 5.00
Total for Example House Committee 30.00 4.00 34.00
Total of itemized 30.00 4.00 34.00"""
    d = parse([COVER, HEAD, last])
    assert [row.vendor for row in d.rows] == [
        "Four Lions Media",
        "Four Lions Media",
        "Printer",
    ]
    assert d.rows[1].purpose == "Direct mail for the campaign"
    assert all(row.candidate == "19069" for row in d.rows)


def test_missing_non_itemized_printed_amount_cannot_hide_positive_summary():
    with pytest.raises(UnreadableSchedule, match="summary line 7B"):
        parse(
            [
                COVER + "\n7B Sch. B2B - CAN 32.00 4.00 36.00",
                HEAD,
                TAIL.replace("Total of non-itemized 0.00 0.00 0.00\n", ""),
            ]
        )


def test_unrecognized_money_lines_cannot_cancel_to_a_verified_zero():
    schedule = """Schedule B2B - CAN Approved Expenditures for Candidate Committees
Affected Committee: Example House Committee (Registered Id: 19069)
Vendor: Four Lions Media
2026-10-11    Direct mail    12.50   0.00    12.50
2026-10-12    Refund        -12.50   0.00   -12.50
Total of itemized 0.00 0.00 0.00"""
    with pytest.raises(UnreadableSchedule, match="Unrecognized amount"):
        parse([COVER, schedule])


def test_direct_contribution_beneficiary_cannot_continue_after_its_subtotal():
    support = """Schedule B2A - CAN Contributions to Candidates
Affected Committee: Example House Committee (Registered Id: 19069)
10/19/2026    Direct contribution    50.00   0.00    50.00
Total for Example House Committee 50.00 0.00 50.00
10/19/2026    Direct contribution    80.00   0.00    80.00
Total of itemized 130.00 0.00 130.00"""
    d = parse([COVER, support, HEAD, TAIL])
    assert len(d.rows) == 3
    assert d.support_state == "unavailable" and not d.support_rows


@pytest.mark.parametrize(
    "location", ["  Minneapolis, MN 554142500", "    Washington, DC 20005-3819"]
)
def test_vendor_location_after_a_named_header_preserves_its_transactions(location):
    with_location = HEAD.replace(
        "Vendor: Four Lions Media", f"Vendor: Four Lions Media\n{location}"
    )
    original, with_address = parse(), parse([COVER, with_location, TAIL])
    assert with_address.rows == [
        replace(row, line=row.line + 1) if row.page == 2 else row
        for row in original.rows
    ]
    assert with_address.non_itemized == original.non_itemized


@pytest.mark.parametrize(
    "header",
    [
        HEAD.replace(
            "Vendor: Four Lions Media", "Vendor:\n  Minneapolis, MN 554142500"
        ),
        HEAD + "\n  Minneapolis, MN 554142500",
        HEAD.replace(
            "Vendor: Four Lions Media",
            "Vendor: Four Lions Media\nUnlabeled vendor\n  Minneapolis, MN 554142500",
        ),
    ],
)
def test_vendor_location_cannot_open_or_replace_a_vendor_group(header):
    with pytest.raises(UnreadableSchedule, match="Unresolved vendor or beneficiary"):
        parse([COVER, header, TAIL])


def test_independent_vendor_and_recipient_controls_prevent_compensating_errors():
    groups = """Schedule B2B - CAN Approved Expenditures for Candidate Committees
Affected Committee: Example House Committee (Registered Id: 19069)
  Saint Paul, MN 55101
Vendor: First Press
  Minneapolis, MN 55401
10/11/2026    Print    10.00 2.00 12.00
Total for First Press 10.00 2.00 12.00
Vendor: Second Press
  Washington, DC 20005-3819
10/12/2026    Print    20.00 1.00 21.00
Total for Second Press 20.00 1.00 21.00
Total for Example, for House 30.00 3.00 33.00
Total of itemized 30.00 3.00 33.00
Total of non-itemized 1.00 1.00 2.00
Totals 31.00 4.00 35.00"""
    assert [r.vendor for r in parse([COVER, groups]).rows] == [
        "First Press",
        "Second Press",
    ]
    # Both rows and the schedule as a whole still reconcile.
    for wrong in (
        groups.replace(
            "Print    10.00 2.00 12.00", "Print    11.00 2.00 13.00"
        ).replace("Print    20.00 1.00 21.00", "Print    19.00 1.00 20.00"),
        groups.replace("for House 30.00 3.00", "for House 29.00 4.00"),
        groups.replace("Totals 31.00 4.00 35.00", "Totals 32.00 4.00 36.00"),
        groups.replace(
            "Total of itemized", "Total other 5.00 0.00 5.00\nTotal of itemized"
        ),
    ):
        with pytest.raises(UnreadableSchedule):
            parse([COVER, wrong])


@pytest.mark.parametrize(
    "vendor",
    [
        "Vendor: Minneapolis, MN 55401",
        "Vendor: Four Lions Media\n  Minneapolis, MN 55401\n  Saint Paul, MN 55101",
    ],
)
def test_city_state_zip_never_serves_as_vendor_name(vendor):
    with pytest.raises(UnreadableSchedule):
        parse([COVER, HEAD.replace("Vendor: Four Lions Media", vendor), TAIL])


def test_two_summary_lines_cannot_hide_a_missing_schedule():
    zero = "7B Sch. B2B - CAN 0.00 0.00 0.00"
    positive = "7B Sch. B2B - CAN 10.00 0.00 10.00"
    with pytest.raises(UnreadableSchedule):
        parse([COVER, zero, positive])


@pytest.mark.parametrize(
    "boundary",
    ["Total 50.00 0.00 50.00", "Total for Example House Committee 60.00 0.00 60.00"],
)
def test_bad_support_subtotals_only_withhold_the_support_schedule(boundary):
    support = f"""Schedule B2A - CAN Contributions to Candidates
Affected Committee: Example House Committee (Registered Id: 19069)
10/19/2026    Direct contribution    50.00   0.00    50.00
{boundary}
10/19/2026    Direct contribution    80.00   0.00    80.00
Total of itemized 130.00 0.00 130.00"""
    result = parse([COVER, support, HEAD, TAIL])
    assert result.rows == [replace(r, page=r.page + 1) for r in parse().rows]
    assert result.support_state == "unavailable" and not result.support_rows


def test_unknown_beneficiary_before_first_vendor_cannot_reuse_last_name():
    ambiguous = HEAD.replace(
        "Vendor: Four Lions Media",
        "  Minneapolis, MN 55401\nNext House Committee\nVendor: Four Lions Media",
    )
    with pytest.raises(UnreadableSchedule):
        parse([COVER, ambiguous, TAIL])


def test_pdf_reader_boundary_does_not_hide_errors_in_our_own_parser(monkeypatch):
    from types import SimpleNamespace
    from alethical.pipeline import party_approved_spending as reader

    monkeypatch.setattr(reader, "PdfReader", lambda _: SimpleNamespace(pages=[]))

    def broken(*args, **kwargs):
        raise AssertionError("internal parser fault")

    monkeypatch.setattr(reader, "parse_pages", broken)
    with pytest.raises(AssertionError, match="internal parser fault"):
        parse_pdf(b"raw", payer="20003", year=2026)


def test_line_prefix_does_not_hide_a_conflicting_summary_or_zero():
    zero = "Line 7B Sch. B2B - CAN 0.00 0.00 0.00"
    assert not parse([COVER, zero]).schedule
    with pytest.raises(UnreadableSchedule, match="summary line 7B"):
        parse([COVER, zero, HEAD, TAIL])
    with pytest.raises(UnreadableSchedule, match="Multiple summary"):
        parse([COVER, zero, "7B Sch. B2B - CAN 0.00 0.00 0.00"])


@pytest.mark.parametrize("repeat", ["vendor", "both"])
def test_repeated_page_headers_keep_the_open_group_for_its_subtotals(repeat):
    schedule, committee, vendor, labels, row = HEAD.splitlines()
    repeated = [schedule, " State Party"]
    if repeat == "both":
        repeated.append(committee)
    repeated.extend([vendor, labels, row])
    tail = """Total for Four Lions Media 25.00 4.00 29.00
Total for Example House Committee 25.00 4.00 29.00
Total of itemized 25.00 4.00 29.00"""
    final = "\n".join([*repeated, tail])
    assert [r.page for r in parse([COVER, HEAD, final]).rows] == [2, 3]
    with pytest.raises(UnreadableSchedule, match="group subtotal"):
        parse([COVER, HEAD, final.replace("25.00 4.00 29.00", "12.50 2.00 14.50", 1)])


def test_repeated_support_page_heading_keeps_the_open_recipient():
    support = """Schedule B2A - CAN Contributions to Candidates
Affected Committee: Example House Committee (Registered Id: 19069)
10/19/2026    Direct contribution    50.00   0.00    50.00"""
    tail = "\nTotal 100.00 0.00 100.00\nTotal of itemized 100.00 0.00 100.00"
    result = parse([COVER, support, support + tail, HEAD, TAIL])
    assert result.support_state == "checked"
    assert [r["page"] for r in result.support_rows] == [2, 3]


def test_indented_page_footer_cannot_become_the_purchase_purpose():
    page = (
        HEAD + "\n              for the campaign\n                               2 of 4"
    )
    result = parse([COVER, page, TAIL])
    assert result.rows[0].purpose == "Direct mail for the campaign"


@pytest.mark.parametrize("missing", ["", "              Another Vendor\n"])
def test_new_table_on_same_page_without_a_vendor_is_not_a_continuation(missing):
    labels = HEAD.splitlines()[-2]
    with pytest.raises(UnreadableSchedule):
        parse([COVER, f"{HEAD}\n{missing}{labels}\n{TAIL}"])


def test_registered_vendor_with_a_comma_subtotal_needs_both_checked_controls():
    group = """Schedule B2B - CAN Approved Expenditures for Candidate Committees
Affected Committee: Example House Committee (Registered Id: 19069)
  Kent, MN 56553
Vendor: Example House Committee (Registered Id: 19069)
  Kent, MN 56553
Date            Purpose of expenditure       Paid       Unpaid       Total
04/14/2026      Contribution to local committee    400.00 0.00 400.00
06/09/2026      Contribution to local committee    600.00 0.00 600.00
Total for , 1,000.00 0.00 1,000.00

Total for Example House Committee 1,000.00 0.00 1,000.00
Total of itemized 1,000.00 0.00 1,000.00"""
    rows = parse([COVER, group]).rows
    assert [(r.candidate, r.vendor, r.total) for r in rows] == [
        ("19069", "Example House Committee (Registered Id: 19069)", 400),
        ("19069", "Example House Committee (Registered Id: 19069)", 600),
    ]
    for damaged in (
        group.replace("Vendor: Example", "Vendor: Another"),
        group.replace("Id: 19069)", "Id: 22222)", 1),
        group.replace(
            "Total for , 1,000.00 0.00 1,000.00", "Total for , 1.00 0.00 1.00"
        ),
        group.replace("Total for Example", "Total for Another"),
        group.replace("Total for Example House Committee 1,000.00 0.00 1,000.00", ""),
        group.replace("Total for Example", "Vendor: More\nTotal for Example"),
    ):
        with pytest.raises(UnreadableSchedule):
            parse([COVER, damaged])


def test_approved_all_years_retains_each_year_for_the_same_party(
    finance_db, finance_api
):
    for year in (2025, 2026):
        batch = uuid4()
        edition = replace(ORIGINAL, year=year, cutoff=DAY.replace(year=year))
        pages = [page.replace("2026", str(year)) for page in [COVER, HEAD, TAIL]]
        doc = parse_pages(
            pages,
            digest=sha256("\n".join(pages).encode()).hexdigest(),
            payer=edition.payer,
            year=year,
        )
        publish(finance_db, edition, doc, batch)
        record_catalogue(
            finance_db,
            payer=edition.payer,
            year=year,
            checked_at=datetime.now(UTC),
            editions=[edition],
            batch=batch,
        )
    finance_db.flush()
    opts = dict(all_years=True, vendor="Four Lions Media")
    combined = get(finance_api, **opts)
    assert combined["year"] is None and combined["all_years"]
    assert [row["year"] for row in combined["rows"]] == [2026, 2026, 2025, 2025]
    assert [group["year"] for group in combined["groups"]] == [2026, 2025]
    assert combined["paid"] == "50.00"
    assert get(finance_api, year=2025, vendor=opts["vendor"])["paid"] == "25.00"
    assert finance_api.get(URL, params={**opts, "year": 2026}).status_code == 422
    assert (
        finance_api.get(
            URL, params={**opts, "filing": combined["rows"][0]["filing"]}
        ).status_code
        == 422
    )
