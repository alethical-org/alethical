"""Release checks never turn source drift into unreviewed public records."""

from __future__ import annotations

from datetime import date
import hashlib
import io
import json
from pathlib import Path
import zipfile
from types import SimpleNamespace

import pytest

from alethical.pipeline import supporting_source_checks as checks


@pytest.fixture(autouse=True)
def skip_waits(monkeypatch):
    monkeypatch.setattr(checks.time, "sleep", lambda _: None)


def district_zip(chamber, *, missing=False):
    codes = (
        [str(n) for n in range(1, 68)]
        if chamber == "senate"
        else [f"{n}{letter}" for n in range(1, 68) for letter in "AB"]
    )
    if missing:
        codes.pop()
    payload = {
        "type": "FeatureCollection",
        "crs": {"properties": {"name": "EPSG:26915"}},
        "features": [
            {
                "properties": {"DISTRICT": code},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[1, 2], [2, 3], [3, 2], [1, 2]]],
                },
            }
            for code in codes
        ],
    }
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("districts.json", json.dumps(payload))
    return output.getvalue()


def index():
    return b"""<option value="https://gis.lcc.mn.gov/data/geojson/L2012_0hse.zip">old</option>
    <option value="https://gis.lcc.mn.gov/data/geojson/L2023_0hse.zip">house</option>
    <option value="https://gis.lcc.mn.gov/data/geojson/L2023_0sen.zip">senate</option>"""


def test_maps_compare_both_downloads_and_stage_changed_bytes():
    bodies = {"house": district_zip("house"), "senate": district_zip("senate")}

    def fetch(url):
        return (
            index()
            if url == checks.MAP_INDEX
            else bodies["house" if "hse" in url else "senate"]
        )

    approved = {key: hashlib.sha256(body).hexdigest() for key, body in bodies.items()}
    assert [r.status for r in checks.check_maps(approved, fetch)] == [
        "unchanged",
        "unchanged",
    ]
    approved["house"] = "old-reviewed-hash"
    results = checks.check_maps(approved, fetch)
    assert results[0].status == "review_required"
    assert results[0].evidence["districts"] == 134
    assert results[1].evidence["districts"] == 67


def _archive_map(raw, *, compress=zipfile.ZIP_STORED, sidecar=b"reviewed elections"):
    archive_bytes = io.BytesIO()
    with zipfile.ZipFile(archive_bytes, "w", compression=compress) as archive:
        archive.writestr("map.geojson", raw)
        archive.writestr("boundary-notes.txt", sidecar)
    return archive_bytes.getvalue()


def _map_finding(house, index_body=None):
    return checks.check_maps(
        {"house": "reviewed-original", "senate": "reviewed-original"},
        lambda url: (
            (index_body or index())
            if url == checks.MAP_INDEX
            else house
            if "_0hse" in url
            else district_zip("senate")
        ),
    )[0]


def _house_payload():
    with zipfile.ZipFile(io.BytesIO(district_zip("house"))) as archive:
        payload = json.loads(archive.read("districts.json"))
    payload["crs"]["properties"]["name"] = "EPSG:4326"
    for feature in payload["features"]:
        feature["geometry"]["coordinates"] = [
            [[-94, 47], [-93, 48], [-92, 47], [-94, 47]]
        ]
    return payload


def test_map_repackaging_keeps_the_same_outstanding_review_and_raw_evidence():
    payload = _house_payload()
    first = _map_finding(_archive_map(json.dumps(payload)))
    new = _map_finding(
        _archive_map(
            json.dumps(payload, sort_keys=True, indent=2), compress=zipfile.ZIP_DEFLATED
        )
    )
    assert first.status == new.status == "review_required"
    assert first.evidence["sha256"] != new.evidence["sha256"]
    assert first.evidence["content_sha256"] == new.evidence["content_sha256"]
    assert first.document()["finding_key"] == new.document()["finding_key"]


@pytest.mark.parametrize(
    "change", ["geometry", "crs", "district", "id", "metadata", "sidecar"]
)
def test_map_material_changes_open_a_different_review(change):
    payload = _house_payload()
    first = _map_finding(_archive_map(json.dumps(payload)))
    sidecar = b"reviewed elections"
    feature = payload["features"][0]
    if change == "geometry":
        feature["geometry"]["coordinates"][0][1][0] = -93.01
    elif change == "crs":
        payload["crs"]["properties"]["name"] = "urn:ogc:def:crs:OGC:1.3:CRS84"
    elif change == "district":
        feature["properties"]["DISTRICT"] = "01A"
    elif change == "id":
        feature["id"] = "different"
    elif change == "metadata":
        payload["election_boundary_vintage"] = "different"
    else:
        sidecar = b"changed election boundary definition"
    changed = _map_finding(_archive_map(json.dumps(payload), sidecar=sidecar))
    assert changed.status == "review_required"
    assert changed.document()["finding_key"] != first.document()["finding_key"]


def test_map_digest_preserves_more_coordinate_precision_than_geometry_validation():
    raw = json.dumps(_house_payload())
    original = _map_finding(_archive_map(raw))
    equivalent = _map_finding(_archive_map(raw.replace("-93,", "-93.0,", 1)))
    shifted = _map_finding(
        _archive_map(raw.replace("-93,", "-93.00000000000000001,", 1))
    )
    assert original.document()["finding_key"] == equivalent.document()["finding_key"]
    assert original.document()["finding_key"] != shifted.document()["finding_key"]


def test_map_export_review_applies_to_the_packaged_map():
    root = Path(__file__).resolve().parents[2]
    held = root / "alethical/api/data/legislative_districts_2022.geojson.gz"
    assert hashlib.sha256(held.read_bytes()).hexdigest() == (
        "2a26565bb90dbea436c89ddef35e94d714a51246fc42276ee3891601f15f7220"
    )


@pytest.mark.parametrize(
    "scenario,expected",
    [
        ("matching_pair", "unchanged"),
        ("unlisted_shapefile", "review_required"),
        ("changed_shapefile", "review_required"),
        ("changed_geojson", "review_required"),
        ("unavailable_shapefile", "unavailable"),
    ],
)
def test_known_map_export_requires_the_reviewed_companion(
    monkeypatch, scenario, expected
):
    geojson = _archive_map(json.dumps(_house_payload()))
    _, content_sha256 = checks._map_archive(geojson)
    shape_bytes = b"reviewed companion file"
    shape_url = (
        "https://gis.lcc.mn.gov/data/Redist2020/Plans/legislative/L2023/L2023_0hse.zip"
    )
    monkeypatch.setattr(
        checks,
        "REVIEWED_MAP_EXPORTS",
        {
            "house": SimpleNamespace(
                geojson_content_sha256=content_sha256,
                shapefile_sha256=hashlib.sha256(shape_bytes).hexdigest(),
                differing_districts=(),
            ),
        },
        raising=False,
    )
    calls = []

    def fetch(url):
        calls.append(url)
        if url == checks.MAP_INDEX:
            companion = f'<option value="{shape_url}">Shapefile</option>'.encode()
            return index() if scenario == "unlisted_shapefile" else index() + companion
        if url == shape_url:
            if scenario == "unavailable_shapefile":
                raise checks.SourceUnavailable("Source returned HTTP 503")
            return (
                b"changed shapefile" if scenario == "changed_shapefile" else shape_bytes
            )
        if "hse" in url:
            if scenario == "changed_geojson":
                return _archive_map(json.dumps(_house_payload()), sidecar=b"new legend")
            return geojson
        return district_zip("senate")

    house, _ = checks.check_maps({"house": "legacy", "senate": "legacy"}, fetch)
    assert house.status == expected
    assert (shape_url in calls) == (
        scenario not in {"unlisted_shapefile", "changed_geojson"}
    )


@pytest.mark.parametrize("new_plan", ["L2024_0hse", "L2023_1hse"])
def test_map_new_plan_can_need_review_even_with_identical_archive_bytes(new_plan):
    bodies = {chamber: district_zip(chamber) for chamber in ("house", "senate")}
    hashes = {
        chamber: hashlib.sha256(body).hexdigest() for chamber, body in bodies.items()
    }
    replacement_index = (
        index()
        + (
            f'<option value="https://gis.lcc.mn.gov/data/geojson/{new_plan}.zip">new</option>'
        ).encode()
    )
    house, senate = checks.check_maps(
        hashes,
        lambda url: (
            replacement_index
            if url == checks.MAP_INDEX
            else bodies["house" if "hse" in url else "senate"]
        ),
    )
    assert house.status == "review_required"
    assert house.evidence["url"].endswith(f"/{new_plan}.zip")
    assert senate.status == "unchanged"


def test_unreadable_map_cannot_share_a_normalized_review_hash():
    raw = json.dumps(_house_payload()).replace(
        '"type": "FeatureCollection"',
        '"type": "FeatureCollection", "type": "FeatureCollection"',
        1,
    )
    result = _map_finding(_archive_map(raw))
    assert result.status == "unavailable"
    assert "duplicate keys" in result.detail
    assert "content_sha256" not in result.evidence


def test_missing_map_district_is_failure_not_new_release():
    def fetch(url):
        return (
            index()
            if url == checks.MAP_INDEX
            else district_zip("house" if "hse" in url else "senate", missing=True)
        )

    results = checks.check_maps({"house": "old", "senate": "old"}, fetch)
    assert all(r.status == "unavailable" for r in results)


def test_changed_index_cannot_silently_check_nothing():
    results = checks.check_maps({}, lambda _: b"<html>Loading...</html>")
    assert len(results) == 1 and results[0].status == "unavailable"


def test_ballot_check_uses_no_address_and_warns_before_election_ends():
    seen = []

    def fetch(url):
        seen.append(url)
        if url == checks.BALLOT_HOME:
            return b'<script src="main-ABC123.js"></script>'
        return b"/api/Streets/GetStreets /api/PollingPlaceData/GetPollingPlaceData prodAddressRangeId ElectionId"

    election = {"id": "8334", "date": "2026-11-03"}
    result = checks.check_ballot_contract(election, date(2026, 10, 7), fetch)
    assert result.status == "review_required"
    assert result.evidence["days_until_election"] == 27
    assert all("?" not in url for url in seen)
    assert (
        checks.check_ballot_contract(election, date(2026, 11, 3), fetch).status
        == "review_required"
    )
    assert (
        checks.check_ballot_contract(election, date(2026, 8, 1), fetch).status
        == "unchanged"
    )
    # 6 weeks after election day the app still answers for the old election;
    # that must stay flagged until a newer election is reviewed.
    ended = checks.check_ballot_contract(election, date(2026, 12, 15), fetch)
    assert ended.status == "review_required"
    assert "has ended" in ended.detail
    assert ended.evidence["days_until_election"] == -42


ELECTION = {"id": "8334", "date": "2026-11-03", "type": "general"}
REGULAR_DATES = b"""
<h2>Future Election Dates</h2>
<table>
<tr><th>Year</th><th>Precinct Caucus*</th><th>March Township</th><th>Primary</th><th>General Election</th></tr>
<tr><th>2026</th><td>2/3/26</td><td>3/10/26</td><td>8/11/26</td><td>11/3/26</td></tr>
<tr><th>2027</th><td>no statewide caucus</td><td>3/9/27</td><td>8/10/27</td><td>11/2/27</td></tr>
<tr><th>2028**</th><td>2/29/28</td><td>3/14/28</td><td>8/8/28</td><td>11/7/28</td></tr>
</table>
"""
SPECIAL_DATES = b"""
<h2>Upcoming Special Elections</h2>
<p>The Office of the Secretary of State has been notified of the following special elections.</p>
<ul><li><a href="/sample-ballot">What's on My Ballot</a> will list upcoming elections for a particular address</li></ul>
<!--<h3>December 20, 2026</h3><ul><li>Old Office (Vacancy)</li></ul>-->
<h3>February 9, 2027</h3>
<ul>
<li>Special Primary Fillmore County Commissioner District 3 (Vacancy)</li>
<li>Special Election City of Bricelyn (Vacancy)</li>
<li>Special Election House District 6A (Vacancy)</li>
<li>Special Election City of Columbus (Question)</li>
</ul>
<h2>Special Election Dates</h2>
<h3>April 13, 2027</h3><ul><li>Uniform date; no announced election</li></ul>
"""
NO_SPECIAL_DATES = b"""
<h2>Upcoming Special Elections</h2>
<p>Most special elections occurring on August 11 or November 3, 2026 will not be listed here.</p>
<ul><li>What's on My Ballot will list upcoming elections for a particular address</li></ul>
<h2>Special Election Dates</h2>
"""


# Written out rather than imported, so these tests fail on a version without
# the Library fallback for that reason and not for a missing name.
LIBRARY_URL = "https://www.lrl.mn.gov/history/spelect"
# The Library's page as served: its last announcement sits inside an HTML
# comment because those special elections have been held.
LIBRARY_PAGE = (
    Path(__file__).parent / "fixtures" / "lrl_special_elections.html"
).read_bytes()
LIBRARY_ANNOUNCED = LIBRARY_PAGE.replace(
    b"when a special election is pending.--><!--",
    b"when a special election is pending.-->",
).replace(b"</p>\n--><!-- -->", b"</p>\n<!-- -->")
CAPTCHA = (
    b"<html><head><title>Radware Captcha Page</title></head><body>"
    b"<p>please request unblock to site.</p></body></html>"
)


def candidate_fetch(url):
    return {
        checks.BALLOT_HOME: b'<script src="main-ABC123.js"></script>',
        checks.BALLOT_HOME
        + "main-ABC123.js": b"/api/Streets/GetStreets /api/PollingPlaceData/GetPollingPlaceData prodAddressRangeId ElectionId",
        checks.CALENDAR_URL: REGULAR_DATES,
        checks.SPECIAL_CALENDAR_URL: SPECIAL_DATES,
    }[url]


def test_candidates_review_a_legislature_contest_and_record_local_ones():
    seen = []

    def fetch(url):
        seen.append(url)
        return candidate_fetch(url)

    approved = dict(ELECTION)
    contract, regular, special = checks.check_candidate_elections(
        approved, date(2026, 12, 15), fetch
    )
    assert seen == [
        checks.BALLOT_HOME,
        checks.BALLOT_HOME + "main-ABC123.js",
        checks.CALENDAR_URL,
        checks.SPECIAL_CALENDAR_URL,
    ]
    assert approved == ELECTION
    # The reviewed November 2026 election has ended, so the mapping stays
    # flagged; the regular calendar itself has nothing due.
    assert contract.status == "review_required"
    assert regular.status == "unchanged"
    assert special.status == "review_required"
    assert [
        (item["date"], item["kind"], item["scope"])
        for item in special.evidence["review_elections"]
    ] == [("2027-02-09", "special election", "legislature")]
    assert len(special.evidence["calendar_elections"]) == 4
    assert special.evidence["recorded_scopes"] == {"legislature": 1, "local": 3}
    # The odd-year 2027 dates serve local units only: recorded, never reviewed.
    first = next(iter(regular.evidence["calendar_elections"]))
    assert (first["date"], first["scope"]) == ("2027-08-10", "local")


def test_new_local_announcement_does_not_reopen_an_open_legislature_review():
    def fetch(url):
        if url == checks.SPECIAL_CALENDAR_URL:
            return SPECIAL_DATES.replace(
                b"<li>Special Election City of Bricelyn (Vacancy)</li>",
                b"<li>Special Election City of Bricelyn (Vacancy)</li>"
                b"<li>Special Election City of Ely (Vacancy)</li>",
            )
        return candidate_fetch(url)

    before = checks.check_candidate_elections(
        ELECTION, date(2026, 12, 15), candidate_fetch
    )
    after = checks.check_candidate_elections(ELECTION, date(2026, 12, 15), fetch)
    assert after[2].evidence["recorded_scopes"] == {"legislature": 1, "local": 4}
    assert before[2].document()["finding_key"] == after[2].document()["finding_key"]


def test_federal_special_is_recorded_but_not_candidate_review():
    def fetch(url):
        if url == checks.SPECIAL_CALENDAR_URL:
            return SPECIAL_DATES.replace(
                b"<li>Special Election House District 6A (Vacancy)</li>",
                b"<li>Special Election U.S. Representative Congressional District 7 (Vacancy)</li>",
            )
        return candidate_fetch(url)

    _, _, special = checks.check_candidate_elections(
        ELECTION, date(2026, 12, 15), fetch
    )
    assert special.status == "unchanged"
    assert special.evidence["recorded_scopes"] == {"federal": 1, "local": 3}


def test_even_year_regular_dates_are_reviewed_only_inside_the_window():
    far, near, odd_year = [
        checks.check_candidate_elections(ELECTION, today, candidate_fetch)[1]
        for today in (date(2028, 6, 8), date(2028, 6, 10), date(2027, 7, 1))
    ]
    assert far.status == "unchanged"
    assert near.status == "review_required"
    assert [
        (item["date"], item["scope"]) for item in near.evidence["review_elections"]
    ] == [("2028-08-08", "legislature")]
    assert odd_year.status == "unchanged"
    assert odd_year.evidence["recorded_scopes"] == {"legislature": 2, "local": 2}


RESULTS_STYLE_SPECIALS = b"""
<h2>Upcoming Special Elections</h2>
<p>The Office of the Secretary of State has been notified of the following special elections.</p>
<h3>February 9, 2027</h3>
<ul>
<li>State House Districts 47A and 64A Special Election</li>
<li>State Representative District 23B Special Election</li>
<li>State Senator District 6 Special Primary</li>
<li>Senate District 60 Special Election</li>
<li>Minnesota House of Representatives District 12B Special Election</li>
<li>United States Senator Special Election</li>
<li>Special Election U.S. Representative Congressional District 7 (Vacancy)</li>
<li>Special Election Lighthouse Township Supervisor (Vacancy)</li>
<li>Special Election City of Columbus (Question)</li>
</ul>
<h2>Special Election Dates</h2>
"""


def test_results_style_labels_parse_with_the_right_scope_and_kind():
    from alethical.pipeline.candidate_election_calendar import special_elections

    parsed = {
        item.label: (item.kind, item.scope)
        for item in special_elections(RESULTS_STYLE_SPECIALS)
    }
    assert parsed == {
        "State House Districts 47A and 64A Special Election": (
            "special election",
            "legislature",
        ),
        "State Representative District 23B Special Election": (
            "special election",
            "legislature",
        ),
        "State Senator District 6 Special Primary": ("special primary", "legislature"),
        "Senate District 60 Special Election": ("special election", "legislature"),
        "Minnesota House of Representatives District 12B Special Election": (
            "special election",
            "legislature",
        ),
        "United States Senator Special Election": ("special election", "federal"),
        "Special Election U.S. Representative Congressional District 7 (Vacancy)": (
            "special election",
            "federal",
        ),
        "Special Election Lighthouse Township Supervisor (Vacancy)": (
            "special election",
            "local",
        ),
        "Special Election City of Columbus (Question)": ("ballot question", "local"),
    }


def test_results_style_legislature_labels_prompt_review():
    def fetch(url):
        return (
            RESULTS_STYLE_SPECIALS
            if url == checks.SPECIAL_CALENDAR_URL
            else candidate_fetch(url)
        )

    _, _, special = checks.check_candidate_elections(
        ELECTION, date(2026, 12, 15), fetch
    )
    assert special.status == "review_required"
    assert special.evidence["recorded_scopes"] == {
        "federal": 2,
        "legislature": 5,
        "local": 2,
    }
    assert len(special.evidence["review_elections"]) == 5


@pytest.mark.parametrize(
    "label",
    [
        "Special Election Representative (Vacancy)",
        "State Senator Special Election",
        "Legislative Seat Special Election",
    ],
)
def test_legislative_label_without_a_district_stops_the_check(label):
    from alethical.pipeline.candidate_election_calendar import special_elections

    body = SPECIAL_DATES.replace(
        b"<li>Special Election House District 6A (Vacancy)</li>",
        b"<li>" + label.encode() + b"</li>",
    )
    with pytest.raises(ValueError, match="legislative office"):
        special_elections(body)


@pytest.mark.parametrize(
    "bad_source", [checks.CALENDAR_URL, checks.SPECIAL_CALENDAR_URL]
)
def test_bot_check_page_is_reported_as_unavailable_not_quiet(bad_source):
    captcha = (
        b"<html><head><title>Radware Captcha Page</title></head><body>"
        b"<h2>Upcoming Special Elections</h2><h2>Future Election Dates</h2>"
        b"<p>please request unblock to site.</p></body></html>"
    )

    def fetch(url):
        if url == LIBRARY_URL:
            raise checks.SourceUnavailable("Source returned HTTP 503")
        return captcha if url == bad_source else candidate_fetch(url)

    results = checks.check_candidate_elections(ELECTION, date(2026, 12, 15), fetch)
    failures = [result for result in results if result.status == "unavailable"]
    assert [failure.evidence["source_url"] for failure in failures] == [bad_source]
    assert "bot check" in failures[0].detail


def test_legislature_special_is_reviewed_as_soon_as_listed_until_it_passes():
    early, warning, tomorrow, ended = [
        checks.check_candidate_elections(ELECTION, today, candidate_fetch)
        for today in (
            date(2026, 10, 1),
            date(2026, 12, 11),
            date(2026, 12, 12),
            date(2027, 2, 10),
        )
    ]
    assert [items[2].status for items in (early, warning, tomorrow, ended)] == [
        "review_required",
        "review_required",
        "review_required",
        "unchanged",
    ]
    assert early[2].document()["finding_key"] == tomorrow[2].document()["finding_key"]
    assert ended[2].evidence["calendar_elections"] == []


def test_regular_date_is_flagged_before_review_window_when_approved_date_disagrees():
    supported = ELECTION | {"date": "2026-11-04"}
    _, regular, _ = checks.check_candidate_elections(
        supported, date(2026, 8, 1), candidate_fetch
    )
    assert regular.status == "review_required"
    assert "differs" in regular.detail
    assert {
        "date": "2026-11-03",
        "kind": "general",
        "label": "",
        "scope": "legislature",
    } in regular.evidence["review_elections"]


def test_question_only_special_is_not_candidate_review():
    def fetch(url):
        if url == checks.SPECIAL_CALENDAR_URL:
            return (
                SPECIAL_DATES.replace(
                    b"<li>Special Primary Fillmore County Commissioner District 3 (Vacancy)</li>",
                    b"",
                )
                .replace(b"<li>Special Election City of Bricelyn (Vacancy)</li>", b"")
                .replace(b"<li>Special Election House District 6A (Vacancy)</li>", b"")
            )
        return candidate_fetch(url)

    _, _, special = checks.check_candidate_elections(
        ELECTION, date(2026, 12, 15), fetch
    )
    assert special.status == "unchanged"
    assert special.evidence["calendar_elections"][0]["kind"] == "ballot question"


@pytest.mark.parametrize(
    "bad_source", [checks.CALENDAR_URL, checks.SPECIAL_CALENDAR_URL]
)
def test_invalid_calendar_after_reviewed_election_marks_only_that_check_unavailable(
    bad_source,
):
    def fetch(url):
        return b"<html>Loading...</html>" if url == bad_source else candidate_fetch(url)

    results = checks.check_candidate_elections(ELECTION, date(2026, 12, 15), fetch)
    failures = [result for result in results if result.status == "unavailable"]
    assert len(failures) == 1
    assert failures[0].evidence["source_url"] == bad_source


def test_incomplete_special_calendar_cannot_look_quiet():
    from alethical.pipeline.candidate_election_calendar import special_elections

    truncated = SPECIAL_DATES.split(b"<h3>", 1)[0]
    with pytest.raises(ValueError, match="no matching end"):
        special_elections(truncated)


def test_candidate_job_retains_calendar_findings_after_source_failure():
    from alethical.pipeline.record_refresh import jobs

    job = jobs()["candidates"]
    assert job.capture_json
    assert job.review_exit == 2


def test_candidate_check_requires_regular_calendar_with_a_future_date():
    _, regular, _ = checks.check_candidate_elections(
        ELECTION, date(2028, 11, 8), candidate_fetch
    )
    assert regular.status == "unavailable"


def test_calendar_with_only_official_notice_and_sample_ballot_link_is_readable():
    assert checks.special_elections(NO_SPECIAL_DATES) == []


@pytest.mark.parametrize(
    "mode, expected",
    [("quiet", 0), ("announced", 2), ("incomplete", 1)],
)
def test_candidate_command_reports_review_and_source_failure(
    monkeypatch, capsys, mode, expected
):
    from scripts import check_supporting_sources as script

    def fetch(url):
        if url == checks.SPECIAL_CALENDAR_URL:
            if mode == "quiet":
                return NO_SPECIAL_DATES
            if mode == "incomplete":
                return b"<h2>Upcoming Special Elections</h2>"
        return candidate_fetch(url)

    monkeypatch.setattr("sys.argv", ["check", "--source", "candidates"])
    monkeypatch.setattr(
        script,
        "check_candidate_elections",
        # A quiet run needs a reviewed election that has not ended yet.
        lambda election, today: checks.check_candidate_elections(
            {**ELECTION, "date": "2027-11-02"} if mode == "quiet" else ELECTION,
            date(2026, 12, 15),
            fetch,
        ),
    )
    assert script.main() == expected
    payload = json.loads(capsys.readouterr().out)
    assert len(payload["results"]) == 3
    assert payload["published"] is False


def test_ballot_html_shell_is_not_proof_of_working_contract():
    result = checks.check_ballot_contract(
        {"date": "2026-11-03"}, date(2026, 10, 7), lambda _: b"<html>Loading</html>"
    )
    assert result.status == "unavailable"


def test_zip_review_waits_for_huds_published_target_month_and_crosses_year():
    result = checks.check_zip_reference(date(2026, 6, 30), date(2026, 10, 7))
    assert result.status == "not_due"
    assert result.evidence["review_on"] == "2026-10-31"
    result = checks.check_zip_reference(date(2026, 9, 30), date(2027, 1, 31))
    assert result.status == "review_required"
    assert result.evidence["next_quarter_end"] == "2026-12-31"
    assert "availability has not been established" in result.detail


def test_zip_reference_does_not_accept_a_copy_date_as_coverage():
    with pytest.raises(ValueError, match="quarter-end"):
        checks.check_zip_reference(date(2026, 9, 13), date(2026, 10, 7))


def test_source_check_never_follows_an_unapproved_host(monkeypatch):
    monkeypatch.setattr(
        checks.requests,
        "get",
        lambda *args, **kwargs: pytest.fail("unexpected network call"),
    )
    for url in (
        "http://gis.lcc.mn.gov/file",
        "https://evil.example/map.zip",
        "https://user:secret@gis.lcc.mn.gov/file",
        checks.CALENDAR_URL + "?address=private",
        "https://www.sos.mn.gov/unreviewed-path",
    ):
        with pytest.raises(checks.SourceUnavailable):
            checks.fetch_public(url)


class _Response:
    def __init__(self, status_code, headers=None):
        self.status_code = status_code
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def iter_content(self, _size):
        return iter(())


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_bot_check_redirect_is_named_in_the_exhausted_read(monkeypatch, status):
    """The calendar host sends a distrusted reader to its bot manager with a
    redirect, not a page; the finding must say so, not just count the reads."""
    monkeypatch.setattr(checks.time, "sleep", lambda _seconds: None)
    sent = []

    def get(url, **_kwargs):
        sent.append(url)
        return _Response(
            status,
            {"Location": "https://validate.perfdrive.com/?ssc=" + url},
        )

    monkeypatch.setattr(checks.requests, "get", get)
    with pytest.raises(checks.SourceUnavailable) as caught:
        checks.fetch_public(checks.SPECIAL_CALENDAR_URL)
    assert str(caught.value) == (
        "Source unavailable after 3 bounded reads: Source answered with a bot"
        " check redirect (validate.perfdrive.com) instead of the page"
    )
    assert sent == [checks.SPECIAL_CALENDAR_URL] * 3

    def fetch(url):
        if url == LIBRARY_URL:
            raise checks.SourceUnavailable("Source returned HTTP 503")
        if url == checks.SPECIAL_CALENDAR_URL:
            return checks.fetch_public(url)
        return candidate_fetch(url)

    results = checks.check_candidate_elections(ELECTION, date(2026, 12, 15), fetch)
    failures = [result for result in results if result.status == "unavailable"]
    assert [f.evidence["source_url"] for f in failures] == [checks.SPECIAL_CALENDAR_URL]
    assert "bot check redirect" in failures[0].detail


@pytest.mark.parametrize(
    ("status", "location"),
    [
        (302, "https://[bad"),
        (302, "https://validate.perfdrive.com.other.example/?secret=1"),
        (302, "/relative"),
        (302, ""),
        (304, "https://validate.perfdrive.com/"),
        (503, "https://validate.perfdrive.com/"),
    ],
)
def test_invalid_or_unrelated_location_keeps_http_status(monkeypatch, status, location):
    monkeypatch.setattr(checks.time, "sleep", lambda _seconds: None)
    sent = []

    def get(url, **kwargs):
        assert kwargs["allow_redirects"] is False
        sent.append(url)
        return _Response(status, {"Location": location})

    monkeypatch.setattr(checks.requests, "get", get)
    with pytest.raises(checks.SourceUnavailable) as caught:
        checks.fetch_public(checks.CALENDAR_URL)
    assert str(caught.value).endswith(f"3 bounded reads: Source returned HTTP {status}")
    assert sent == [checks.CALENDAR_URL] * 3


def test_invalid_redirect_while_preparing_response_is_bounded(monkeypatch):
    monkeypatch.setattr(checks.time, "sleep", lambda _seconds: None)

    def get(url, **kwargs):
        raise ValueError("malformed redirect with private query")

    monkeypatch.setattr(checks.requests, "get", get)
    with pytest.raises(checks.SourceUnavailable, match=r"3 bounded reads: ValueError$"):
        checks.fetch_public(checks.CALENDAR_URL)


def test_exhausted_read_keeps_its_last_reason(monkeypatch):
    monkeypatch.setattr(checks.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(
        checks.requests,
        "get",
        lambda url, **_kwargs: _Response(302, {"Location": "https://www.sos.mn.gov/"}),
    )
    with pytest.raises(
        checks.SourceUnavailable, match=r"3 bounded reads: Source returned HTTP 302$"
    ):
        checks.fetch_public(checks.CALENDAR_URL)
    monkeypatch.setattr(
        checks.requests,
        "get",
        lambda url, **_kwargs: (_ for _ in ()).throw(checks.requests.ConnectTimeout()),
    )
    with pytest.raises(
        checks.SourceUnavailable, match=r"3 bounded reads: ConnectTimeout$"
    ):
        checks.fetch_public(checks.CALENDAR_URL)


def test_map_rejects_duplicate_district_even_when_row_count_matches():
    body = district_zip("senate")
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        payload = json.loads(archive.read("districts.json"))
    payload["features"][-1]["properties"]["DISTRICT"] = "1"
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("districts.json", json.dumps(payload))
    with pytest.raises(checks.SourceUnavailable, match="missing districts or repeats"):
        checks.map_payload(output.getvalue(), "senate")


def test_election_countdown_and_script_rebuild_do_not_repeat_review_alert():
    first = checks.CheckResult(
        "candidate-ballot",
        "review_required",
        "Review mapping",
        {
            "supported_election": {"id": "8334"},
            "days_until_election": 27,
            "script_url": "main-A.js",
        },
    )
    next_day = checks.CheckResult(
        "candidate-ballot",
        "review_required",
        "Review mapping",
        {
            "supported_election": {"id": "8334"},
            "days_until_election": 26,
            "script_url": "main-B.js",
        },
    )
    assert first.document()["finding_key"] == next_day.document()["finding_key"]
    next_day.evidence["supported_election"] = {"id": "new-reviewed-id"}
    assert first.document()["finding_key"] != next_day.document()["finding_key"]


def test_library_announcement_lists_scheduled_legislative_specials_with_writs():
    from alethical.pipeline.candidate_election_calendar import (
        library_special_elections,
    )

    assert LIBRARY_ANNOUNCED != LIBRARY_PAGE
    events = library_special_elections(LIBRARY_ANNOUNCED, date(2026, 1, 2))
    elections = [item for item in events if item.day == date(2026, 1, 27)]
    assert [(item.label, item.kind, item.scope, item.links) for item in elections] == [
        (
            f"House District {seat}",
            "special election",
            "legislature",
            (
                "https://www.lrl.mn.gov/archive/elections/writs/"
                f"writ_of_special_election_20251117_{seat}.pdf",
            ),
        )
        for seat in ("47A", "64A")
    ]
    # The primaries sentence names no seat; it applies to both announced seats.
    assert [(item.day, item.kind) for item in events if item not in elections] == [
        (date(2025, 12, 16), "special primary")
    ] * 2


def test_library_page_without_an_announcement_schedules_nothing():
    from alethical.pipeline.candidate_election_calendar import (
        library_special_elections,
    )

    assert library_special_elections(LIBRARY_PAGE, date(2026, 12, 16)) == []


def test_library_page_without_the_table_or_announcement_is_unreadable():
    from alethical.pipeline.candidate_election_calendar import (
        library_special_elections,
    )

    without_table = LIBRARY_PAGE.split(b"<table", 1)[0] + b"</body></html>"
    with pytest.raises(
        ValueError, match="Library special elections page is unreadable"
    ):
        library_special_elections(without_table, date(2026, 12, 16))


def test_bot_checked_special_calendar_reads_the_library_and_still_asks_review():
    seen = []

    def fetch(url):
        seen.append(url)
        if url == checks.SPECIAL_CALENDAR_URL:
            return CAPTCHA
        if url == LIBRARY_URL:
            return LIBRARY_ANNOUNCED
        return candidate_fetch(url)

    *_, special = checks.check_candidate_elections(ELECTION, date(2026, 1, 2), fetch)
    assert seen[-2:] == [checks.SPECIAL_CALENDAR_URL, LIBRARY_URL]
    assert special.source == "candidate-special-calendar"
    assert special.status == "review_required"
    assert special.detail == (
        "Secretary of State special-election calendar answered a bot check;"
        " the Legislative Reference Library lists 2 scheduled legislative special"
        " elections (House District 47A special election on 2026-01-27;"
        " House District 64A special election on 2026-01-27);"
        " county, city and school special elections are unchecked"
    )
    assert [item["label"] for item in special.evidence["review_elections"]] == [
        "House District 47A",
        "House District 64A",
    ]

    def quiet(url):
        return LIBRARY_PAGE if url == LIBRARY_URL else fetch(url)

    *_, special = checks.check_candidate_elections(ELECTION, date(2026, 12, 15), quiet)
    assert special.status == "review_required"
    assert special.detail == (
        "Secretary of State special-election calendar answered a bot check;"
        " the Legislative Reference Library lists no scheduled legislative special"
        " elections; county, city and school special elections are unchecked"
    )
    # The bot check's redirect and its page are the same outstanding review.
    redirected = checks.CheckResult(
        special.source,
        special.status,
        special.detail,
        {**special.evidence, "blocked_reason": "a different bot check wording"},
    )
    assert redirected.document()["finding_key"] == special.document()["finding_key"]


def test_bot_checked_special_calendar_and_failed_library_keep_both_reasons():
    def fetch(url):
        if url == checks.SPECIAL_CALENDAR_URL:
            return CAPTCHA
        if url == LIBRARY_URL:
            return b"<html><body><p>Page moved</p></body></html>"
        return candidate_fetch(url)

    *_, special = checks.check_candidate_elections(ELECTION, date(2026, 12, 15), fetch)
    assert special.status == "unavailable"
    assert "bot check" in special.detail
    assert "Library special elections page is unreadable" in special.detail
    assert special.evidence["source_url"] == checks.SPECIAL_CALENDAR_URL


def _writ(seat):
    return (
        "https://www.lrl.mn.gov/archive/elections/writs/"
        f"writ_of_special_election_20251117_{seat}.pdf"
    )


# The same page with the 47A and 64A rows scheduled a year later.
LIBRARY_FUTURE_ROWS = LIBRARY_PAGE.replace(b"<td>1/27/2026</td>", b"<td>1/27/2027</td>")


def test_library_future_table_rows_count_without_an_announcement():
    from alethical.pipeline.candidate_election_calendar import (
        library_special_elections,
    )

    assert LIBRARY_FUTURE_ROWS.count(b"<td>1/27/2027</td>") == 2
    events = library_special_elections(LIBRARY_FUTURE_ROWS, date(2026, 12, 16))
    assert [
        (item.day, item.kind, item.label, item.scope, item.links) for item in events
    ] == [
        (
            date(2027, 1, 27),
            "special election",
            f"House District {seat}",
            "legislature",
            (_writ(seat),),
        )
        for seat in ("47A", "64A")
    ]

    def fetch(url):
        if url == checks.SPECIAL_CALENDAR_URL:
            return CAPTCHA
        if url == LIBRARY_URL:
            return LIBRARY_FUTURE_ROWS
        return candidate_fetch(url)

    *_, special = checks.check_candidate_elections(ELECTION, date(2026, 12, 16), fetch)
    assert special.status == "review_required"
    assert "lists 2 scheduled legislative special elections" in special.detail
    assert "county, city and school special elections are unchecked" in special.detail


def test_library_announcement_and_matching_rows_are_one_event_each():
    from alethical.pipeline.candidate_election_calendar import (
        library_special_elections,
    )

    page = (
        LIBRARY_ANNOUNCED.replace(b"<td>1/27/2026</td>", b"<td>1/27/2027</td>")
        .replace(b"January 27, 2026", b"January 27, 2027")
        .replace(b"December 16, 2025", b"December 15, 2026")
    )
    events = [
        item
        for item in library_special_elections(page, date(2026, 12, 16))
        if item.kind == "special election"
    ]
    assert [(item.day, item.label, item.links) for item in events] == [
        (date(2027, 1, 27), f"House District {seat}", (_writ(seat),))
        for seat in ("47A", "64A")
    ]


def test_library_rows_before_today_are_history():
    from alethical.pipeline.candidate_election_calendar import (
        library_special_elections,
    )

    assert library_special_elections(LIBRARY_PAGE, date(2026, 12, 16)) == []
    assert library_special_elections(LIBRARY_PAGE, date(2026, 1, 27)) != []
