"""Release checks never turn source drift into unreviewed public records."""

from __future__ import annotations

from datetime import date
import hashlib
import io
import json
import zipfile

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
    # The toy EPSG:26915 shapes are nowhere near the approved boundaries.
    results = checks.check_maps(approved, fetch, held=lonlat_held())
    assert results[0].status == "review_required"
    assert results[0].evidence["districts"] == 134
    assert results[1].evidence["districts"] == 67


HOUSE_CODES = [f"{n}{letter}" for n in range(1, 68) for letter in "AB"]
SENATE_CODES = [str(n) for n in range(1, 68)]


def square(index, *, shift=0.0):
    west = -95 + index * 0.02 + shift
    return {
        "type": "Polygon",
        "coordinates": [
            [
                [west, 45],
                [west + 0.01, 45],
                [west + 0.01, 45.01],
                [west, 45.01],
                [west, 45],
            ]
        ],
    }


def lonlat_held(shift=None):
    shift = shift or {}
    return {
        chamber: {
            code: square(i, shift=shift.get(code, 0.0)) for i, code in enumerate(codes)
        }
        for chamber, codes in (("house", HOUSE_CODES), ("senate", SENATE_CODES))
    }


def lonlat_zip(chamber, *, shift=None):
    """A re-encoded download: GeoJSON longitude/latitude with no declared CRS."""
    shift = shift or {}
    codes = HOUSE_CODES if chamber == "house" else SENATE_CODES
    payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "properties": {"DISTRICT": code.zfill(2)},
                "geometry": square(i, shift=shift.get(code, 0.0)),
            }
            for i, code in enumerate(codes)
        ],
    }
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("L2023_0hse.geojson", json.dumps(payload))
    return output.getvalue()


def map_fetch(bodies):
    return lambda url: (
        index()
        if url == checks.MAP_INDEX
        else bodies["house" if "hse" in url else "senate"]
    )


def test_reencoded_map_with_identical_districts_is_unchanged():
    bodies = {"house": lonlat_zip("house"), "senate": lonlat_zip("senate")}
    # Smaller than the rounding the approved copy already carries.
    bodies["senate"] = lonlat_zip("senate", shift={"5": 4e-7})
    results = checks.check_maps(
        {"house": "approved-old", "senate": "approved-old"},
        map_fetch(bodies),
        held=lonlat_held(),
    )
    assert [r.status for r in results] == ["unchanged", "unchanged"]
    assert "all 134 districts match" in results[0].detail
    assert results[1].evidence["geometry"]["differing_districts"] == []


def test_one_moved_district_keeps_the_review_hold_and_names_it():
    bodies = {
        "house": lonlat_zip("house", shift={"12B": 0.001}),
        "senate": lonlat_zip("senate", shift={"3": 0.5, "8": 2e-6}),
    }
    results = checks.check_maps(
        {"house": "approved-old", "senate": "approved-old"},
        map_fetch(bodies),
        held=lonlat_held(),
    )
    assert [r.status for r in results] == ["review_required", "review_required"]
    assert results[0].evidence["geometry"]["differing_districts"] == ["12B"]
    assert results[1].evidence["geometry"]["differing_districts"] == ["3", "8"]
    assert "districts 3, 8" in results[1].detail


def test_a_partial_match_is_never_accepted():
    held = lonlat_held()
    # The approved map lacks a district the download has: not a match.
    del held["senate"]["67"]
    comparison = checks.compare_geometry(
        json.loads(
            zipfile.ZipFile(io.BytesIO(lonlat_zip("senate"))).read("L2023_0hse.geojson")
        ),
        held["senate"],
    )
    assert comparison["differing_districts"] == ["67"]


def test_epsg26915_download_is_projected_before_comparing():
    from pyproj import Transformer

    to_lonlat = Transformer.from_crs("EPSG:26915", "EPSG:4326", always_xy=True)
    ring = [[400000, 5000000], [401000, 5000000], [401000, 5001000], [400000, 5000000]]
    held = {
        "1": {
            "type": "Polygon",
            "coordinates": [
                [[round(v, 7) for v in to_lonlat.transform(x, y)] for x, y in ring]
            ],
        }
    }
    payload = {
        "crs": {"properties": {"name": "EPSG:26915"}},
        "features": [
            {
                "properties": {"DISTRICT": "01"},
                "geometry": {"type": "Polygon", "coordinates": [ring]},
            }
        ],
    }
    assert checks.compare_geometry(payload, held)["differing_districts"] == []
    payload["features"][0]["geometry"]["coordinates"][0][1] = [401020, 5000000]
    assert checks.compare_geometry(payload, held)["differing_districts"] == ["1"]


def test_a_proven_reencoding_skips_the_comparison():
    bodies = {"house": lonlat_zip("house"), "senate": lonlat_zip("senate")}
    digest = hashlib.sha256(bodies["house"]).hexdigest()

    class Untouchable(dict):
        def __getitem__(self, key):
            raise AssertionError("compared a proven re-encoding")

    results = checks.check_maps(
        {
            "house": "approved-old",
            "senate": hashlib.sha256(bodies["senate"]).hexdigest(),
        },
        map_fetch(bodies),
        verified_hashes={"house": (digest,)},
        held=Untouchable(),
    )
    assert [r.status for r in results] == ["unchanged", "unchanged"]


def test_held_map_has_every_approved_district():
    held = checks.held_map_features()
    assert sorted(held["house"]) == sorted(HOUSE_CODES)
    assert sorted(held["senate"]) == sorted(SENATE_CODES)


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
        checks.check_ballot_contract(election, date(2026, 11, 4), fetch).status
        == "review_required"
    )
    assert (
        checks.check_ballot_contract(election, date(2026, 8, 1), fetch).status
        == "unchanged"
    )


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
    ):
        with pytest.raises(checks.SourceUnavailable):
            checks.fetch_public(url)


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
