"""Official dated actions supplement, but never replace, full reconciliation."""

from datetime import date
from urllib.parse import parse_qs, urlsplit

import pytest

from alethical.pipeline import minnesota as source


def xml(number, kind="HF"):
    return f"<BILL_RESULT><FILE_TYPE>{kind}</FILE_TYPE><FILE_NUMBER>{number}</FILE_NUMBER><DESCRIPTION>Same wording</DESCRIPTION><STATUS_XML_URI>api.revisor.mn.gov/bills/v1/94/2026/0/{kind}/{number}/</STATUS_XML_URI><LATEST_TEXT_HTML_URI>www.revisor.mn.gov/bills/94/2026/0/{kind}/{number}/versions/latest/</LATEST_TEXT_HTML_URI></BILL_RESULT>"


def body(*rows):
    return (
        "<SEARCH_RESULTS><API_INFO>Web service API information: www.revisor.mn.gov/bills/service</API_INFO>"
        + "".join(rows)
        + "</SEARCH_RESULTS>"
    )


def test_both_chamber_views_are_required_and_dedupe_exact_bill_ids(monkeypatch):
    calls = []

    def fetch(http, url):
        query = parse_qs(urlsplit(url).query)
        calls.append(query)
        return (
            body(xml(1), xml(2, "SF"))
            if query["body"] == ["House"]
            else body(xml(2, "SF"), xml(3, "SF"))
        )

    monkeypatch.setattr(source, "fetch_text", fetch)
    result = source.discover_recent_action_bills(
        None, session_code="0942026", start=date(2026, 5, 1), end=date(2026, 5, 3)
    )
    assert {item.file_type + str(item.file_number) for item in result} == {
        "HF1",
        "SF2",
        "SF3",
    }
    assert {call["body"][0] for call in calls} == {"House", "Senate"}
    assert all(call["biennium[]"] == ["LS94"] for call in calls)


def test_single_day_cap_is_incomplete_even_when_envelope_is_valid(monkeypatch):
    monkeypatch.setattr(
        source, "fetch_text", lambda *a: body(*(xml(n) for n in range(1, 501)))
    )
    with pytest.raises(source.MinnesotaIngestionError, match="single-day cap"):
        source.discover_recent_action_bills(
            None, session_code="0942026", start=date(2026, 5, 1), end=date(2026, 5, 1)
        )


def test_capped_windows_split_dates_without_silently_dropping_a_day(monkeypatch):
    dates = []

    def fetch(http, url):
        query = parse_qs(urlsplit(url).query)
        left, right = query["fromDate"][0], query["toDate"][0]
        if left != right:
            return body(*(xml(n) for n in range(1, 501)))
        dates.append(left)
        return body(xml(int(left.split("/")[1])))

    monkeypatch.setattr(source, "fetch_text", fetch)
    result = source.discover_recent_action_bills(
        None, session_code="0942026", start=date(2026, 5, 1), end=date(2026, 5, 2)
    )
    assert set(dates) == {"05/01/26", "05/02/26"}
    assert len(result) == 2


def test_unknown_session_in_action_response_is_not_filed_under_current_session(
    monkeypatch,
):
    monkeypatch.setattr(
        source,
        "fetch_text",
        lambda *a: body(xml(1).replace("/94/2026/0/", "/94/2026/2/")),
    )
    with pytest.raises(ValueError, match="No legislative session mapped"):
        source.discover_recent_action_bills(
            None, session_code="0942026", start=date(2026, 5, 1), end=date(2026, 5, 1)
        )


@pytest.mark.parametrize("kind", ["HR", "SR", "HC", "SC"])
def test_daily_resolution_does_not_hide_special_session_bills(monkeypatch, kind):
    def special(n, file_type):
        return xml(n, file_type).replace("/94/2026/0/", "/94/2025/1/")

    def fetch(_, url):
        chamber = parse_qs(urlsplit(url).query)["body"][0]
        return body(special(1, kind), special(1, "HF" if chamber == "House" else "SF"))

    monkeypatch.setattr(source, "fetch_text", fetch)
    day = date(2025, 6, 9)
    items = source.discover_recent_action_bills(
        None, session_code="1942025", start=day, end=day
    )
    assert {(i.session_code, i.file_type, i.file_number) for i in items} == {
        ("1942025", "HF", 1),
        ("1942025", "SF", 1),
    }


@pytest.mark.parametrize(
    "row",
    [
        xml(1, "HR").replace("/HR/1/", "/HF/1/"),
        xml(1, "SR").replace("/SR/1/versions/", "/SF/1/versions/"),
        xml(1, "ZZ"),
    ],
)
def test_unknown_or_mismatched_resolution_still_fails(monkeypatch, row):
    monkeypatch.setattr(source, "fetch_text", lambda *args: body(xml(2), row))
    day = date(2026, 5, 1)
    with pytest.raises(
        source.MinnesotaIngestionError, match="invalid official bill identity"
    ):
        source.discover_recent_action_bills(
            None, session_code="0942026", start=day, end=day
        )


def test_chamber_specific_descriptions_use_originating_chamber(monkeypatch):
    def fetch(_, url):
        chamber = parse_qs(urlsplit(url).query)["body"][0]
        return body(xml(1), xml(1, "SF")).replace("Same wording", chamber)

    monkeypatch.setattr(source, "fetch_text", fetch)
    day = date(2026, 5, 1)
    items = source.discover_recent_action_bills(
        None, session_code="0942026", start=day, end=day
    )
    assert {i.file_type: i.description for i in items} == {
        "HF": "House",
        "SF": "Senate",
    }


def test_real_identity_disagreement_is_not_a_wording_difference(monkeypatch):
    def fetch(_, url):
        if parse_qs(urlsplit(url).query)["body"] == ["Senate"]:
            return body(xml(1).replace("versions/latest/", "versions/other/"))
        return body(xml(1))

    monkeypatch.setattr(source, "fetch_text", fetch)
    day = date(2026, 5, 1)
    with pytest.raises(source.MinnesotaIngestionError, match="disagree"):
        source.discover_recent_action_bills(
            None, session_code="0942026", start=day, end=day
        )


def test_conflicting_rows_in_one_view_are_not_chamber_differences(monkeypatch):
    def fetch(_, url):
        if parse_qs(urlsplit(url).query)["body"] == ["House"]:
            return body(xml(1))
        return body(xml(1).replace("Same wording", "Other"), xml(1))

    monkeypatch.setattr(source, "fetch_text", fetch)
    day = date(2026, 5, 1)
    with pytest.raises(source.MinnesotaIngestionError, match="disagree"):
        source.discover_recent_action_bills(
            None, session_code="0942026", start=day, end=day
        )


def test_regular_adjournment_concurrent_resolution_keeps_house_bill(monkeypatch):
    # Minnesota House search, May 14-19, 2025. The bill search also lists HC 2.
    response = body(xml(2, "HC"), xml(2)).replace("/94/2026/0/", "/94/2025/0/")
    monkeypatch.setattr(source, "fetch_text", lambda *a: response)
    rows = source.discover_recent_action_bills(
        None, session_code="0942025", start=date(2025, 5, 14), end=date(2025, 5, 19)
    )
    assert [(row.file_type, row.file_number) for row in rows] == [("HF", 2)]


@pytest.mark.parametrize(
    "other",
    ["<ERROR>Try again</ERROR>", "<NEW_ROWS/>", "service failure", "<API_INFO/>"],
)
def test_unexpected_search_response_cannot_pass_as_no_bills(other):
    with pytest.raises(source.MinnesotaIngestionError, match="unreadable"):
        source.parse_bill_search_results(
            f"<SEARCH_RESULTS><API_INFO>Web service API information: www.revisor.mn.gov/bills/service</API_INFO>{other}</SEARCH_RESULTS>",
            chamber="House",
            session_code="0952027",
        )


def test_service_message_is_not_an_empty_listing():
    with pytest.raises(source.MinnesotaIngestionError, match="unreadable"):
        source.parse_bill_search_results(
            "<SEARCH_RESULTS><API_INFO>Service unavailable</API_INFO></SEARCH_RESULTS>",
            chamber="House",
            session_code="0952027",
        )


@pytest.mark.parametrize(
    "part", ["wrong year", "special", "wrong status", "wrong text"]
)
def test_full_inventory_never_attributes_another_bills_links(monkeypatch, part):
    row = xml(1)
    if part == "wrong year":
        row = row.replace("/94/2026/0/", "/94/2027/0/")
    elif part == "special":
        row = row.replace("/94/2026/0/", "/94/2025/1/")
    elif part == "wrong status":
        row = row.replace("/HF/1/", "/HF/2/", 1)
    else:
        row = row.replace("/HF/1/versions/", "/SF/1/versions/")

    def fetch(_, url):
        return (
            body(row) if parse_qs(urlsplit(url).query)["body"] == ["House"] else body()
        )

    monkeypatch.setattr(source, "fetch_text", fetch)
    with pytest.raises(source.MinnesotaIngestionError, match="invalid or duplicate"):
        source.discover_complete_session_bills(None, session_code="0942026")


def test_identical_bad_text_links_from_both_views_are_still_wrong(monkeypatch):
    row = xml(1).replace("/HF/1/versions/", "/HF/2/versions/")
    monkeypatch.setattr(source, "fetch_text", lambda *args: body(row))
    day = date(2026, 5, 1)
    with pytest.raises(
        source.MinnesotaIngestionError, match="invalid official bill identity"
    ):
        source.discover_recent_action_bills(
            None, session_code="0942026", start=day, end=day
        )
