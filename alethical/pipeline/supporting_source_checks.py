"""Read-only checks for official sources that require a reviewed replacement.

Outputs are evidence for the shared scheduler, never permission to publish a new
map, election, candidate identity, or ZIP reference. No visitor address is used.
"""

from __future__ import annotations

import calendar
import hashlib
import io
import json
import re
import time
import zipfile
from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from typing import Callable
from urllib.parse import urljoin, urlsplit

import requests

from alethical.pipeline.candidate_election_calendar import (
    LEGISLATURE,
    CALENDAR_URL,
    LIBRARY_SPECIAL_URL,
    SPECIAL_CALENDAR_URL,
    CalendarElection,
    library_special_elections,
    regular_elections,
    special_elections,
)

MAP_INDEX = "https://gis.lcc.mn.gov/html/download.html"
BALLOT_HOME = "https://myballotmn.sos.mn.gov/"
HUD_INDEX = "https://www.huduser.gov/portal/datasets/usps_crosswalk.html"
MAX_BYTES = 20_000_000
# Radware Bot Manager, which fronts www.sos.mn.gov.
BOT_CHECK_HOSTS = {"validate.perfdrive.com"}
CANDIDATE_REVIEW_DAYS = 60
REVIEWED_MAP_PLAN_YEAR = 2023
MAP_SUFFIXES = {"house": "hse", "senate": "sen"}


@dataclass(frozen=True)
class ReviewedMapExport:
    geojson_content_sha256: str
    shapefile_sha256: str
    differing_districts: tuple[str, ...] = ()


# The LCC's separately advertised shapefiles reproduce the packaged map
# exactly after the importer's transformation. Accept this pair only as proof
# the held map is still supported. See docs/operations/supporting-source-checks.md.
REVIEWED_MAP_EXPORTS = {
    "house": ReviewedMapExport(
        "0421d6f2349aaf69f1d4c87318dde54cd60ad582dba49affc19763a6809342fc",
        "45bbb9725546b045d6e3043a95d49993af60ac3387dfdf06c7f002372fc571a4",
    ),
    "senate": ReviewedMapExport(
        "62164d58e7c00bf601e5ddd60aedba815588277d7d7a2019555b15e4c90cf1d5",
        "0e5e1cc9fafa3a75fbc160960bab86c9e276ee935cd354e2e65eb4ad4419e51e",
        ("3", "8"),
    ),
}


@dataclass
class CheckResult:
    source: str
    status: str
    detail: str
    evidence: dict = field(default_factory=dict)

    def document(self) -> dict:
        document = asdict(self)
        # Daily countdowns and rebuilt public JavaScript names do not create a
        # new review decision. A changed official release or mapping does.
        stable_evidence = {
            key: value
            for key, value in self.evidence.items()
            if key
            not in {
                "days_until_election",
                "script_url",
                "calendar_elections",
                "recorded_scopes",
                # The bot check's wording differs between its redirect and its
                # page; either way the same review is outstanding.
                "blocked_reason",
            }
        }
        # Retain the raw ZIP hash for evidence. Repackaging the same underlying
        # files does not create a distinct outstanding map review.
        if self.source in {"district-map-house", "district-map-senate"} and (
            "content_sha256" in stable_evidence
        ):
            stable_evidence.pop("sha256", None)
        fingerprint = json.dumps(
            {
                "source": self.source,
                "status": self.status,
                "detail": self.detail,
                "evidence": stable_evidence,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        document["finding_key"] = hashlib.sha256(fingerprint.encode()).hexdigest()
        return document


class SourceUnavailable(ValueError):
    """A public source did not provide the bounded, expected response."""


def fetch_public(url: str) -> bytes:
    """Bounded GETs only; reject redirects, credentials and unapproved hosts."""
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname
        not in {
            "gis.lcc.mn.gov",
            "myballotmn.sos.mn.gov",
            "www.huduser.gov",
            "www.lrl.mn.gov",
            "www.sos.mn.gov",
        }
        or (
            parsed.hostname == "www.sos.mn.gov"
            and url not in {CALENDAR_URL, SPECIAL_CALENDAR_URL}
        )
        or (parsed.hostname == "www.lrl.mn.gov" and url != LIBRARY_SPECIAL_URL)
        or parsed.username
        or parsed.password
        or parsed.port not in (None, 443)
    ):
        raise SourceUnavailable("Unapproved source address")
    reason = "no response"
    for attempt in range(3):
        if attempt:
            time.sleep(3 * attempt)
        try:
            with requests.get(
                url,
                timeout=(5, 30),
                stream=True,
                allow_redirects=False,
                headers={
                    "User-Agent": "Mozilla/5.0 (compatible; AlethicalSourceCheck/1.0; +https://www.alethical.com)"
                },
            ) as response:
                if response.status_code != 200:
                    # The Secretary of State's bot manager answers a read it
                    # distrusts with a redirect to its check page. Name it, so
                    # the finding says the source blocked the read, not that
                    # the page was gone.
                    sent_to = None
                    if response.status_code in {301, 302, 303, 307, 308}:
                        try:
                            sent_to = urlsplit(
                                response.headers.get("Location", "")
                            ).hostname
                        except ValueError:
                            # Keep the status and never echo the malformed target.
                            pass
                    if sent_to in BOT_CHECK_HOSTS:
                        raise SourceUnavailable(
                            f"Source answered with a bot check redirect ({sent_to})"
                            " instead of the page"
                        )
                    raise SourceUnavailable(
                        f"Source returned HTTP {response.status_code}"
                    )
                body = bytearray()
                started = time.monotonic()
                for chunk in response.iter_content(65536):
                    body.extend(chunk)
                    if len(body) > MAX_BYTES or time.monotonic() - started > 60:
                        raise SourceUnavailable("Source response exceeded its limit")
                if not body:
                    raise SourceUnavailable("Source returned an empty body")
                return bytes(body)
        except (requests.RequestException, ValueError) as error:
            # Requests may parse a redirect target even with redirects disabled.
            reason = (
                str(error)
                if isinstance(error, SourceUnavailable)
                else type(error).__name__
            )
            if attempt == 2:
                raise SourceUnavailable(
                    f"Source unavailable after 3 bounded reads: {reason}"
                ) from None
    raise AssertionError("unreachable")


class PageLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.options: list[str] = []
        self.scripts: list[str] = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "option" and values.get("value"):
            self.options.append(values["value"])
        if tag == "script" and values.get("src"):
            self.scripts.append(values["src"])


def current_map_links(body: bytes) -> dict[str, str]:
    parser = PageLinks()
    parser.feed(body.decode("utf-8"))
    return _map_links(parser.options)


def _map_links(options: list[str]) -> dict[str, str]:
    selected = {}
    for chamber, suffix in MAP_SUFFIXES.items():
        # The official download page lists all old releases. Pick the latest
        # named legislative plan, not unrelated census or election-result files.
        matches = []
        for url in options:
            match = re.fullmatch(
                rf"https://gis\.lcc\.mn\.gov/data/geojson/L(\d{{4}})_(0|[1-9]\d{{0,2}}){suffix}\.zip",
                url,
            )
            if match:
                matches.append((int(match[1]), int(match[2]), url))
        if not matches:
            raise SourceUnavailable(f"No official {chamber} GeoJSON download found")
        selected[chamber] = max(matches)[2]
    return selected


def _unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise SourceUnavailable("Map JSON contains duplicate keys")
    return result


def _reject_nonfinite(_value):
    raise SourceUnavailable("Map JSON contains a non-finite number")


def _canonical_json(value):
    """Preserve exact values and array order, ignoring JSON indentation and key order."""
    if isinstance(value, Decimal):
        sign, digits, exponent = value.as_tuple()
        assert isinstance(exponent, int)
        coefficient = "".join(map(str, digits)).rstrip("0")
        if not coefficient:
            return "0"
        return f"{'-' if sign else ''}{coefficient}e{exponent + len(digits) - len(coefficient)}"
    if isinstance(value, dict):
        return (
            "{"
            + ",".join(
                json.dumps(key) + ":" + _canonical_json(value[key])
                for key in sorted(value)
            )
            + "}"
        )
    if isinstance(value, list):
        return "[" + ",".join(_canonical_json(item) for item in value) + "]"
    return json.dumps(value, separators=(",", ":"))


def _map_archive(body: bytes) -> tuple[dict, str]:
    """Read the map and hash the complete file set rather than ZIP encoding."""
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        files = [item for item in archive.infolist() if not item.is_dir()]
        geo = [
            item
            for item in files
            if item.filename.lower().endswith((".json", ".geojson"))
        ]
        if len(geo) != 1 or sum(item.file_size for item in files) > MAX_BYTES:
            raise SourceUnavailable("Map archive must contain 1 bounded GeoJSON file")
        if len({item.filename for item in files}) != len(files):
            raise SourceUnavailable("Map archive repeats a file name")
        raw = archive.read(geo[0])
        exact = json.loads(
            raw,
            object_pairs_hook=_unique_keys,
            parse_float=Decimal,
            parse_int=Decimal,
            parse_constant=_reject_nonfinite,
        )
        file_digests = {
            item.filename: hashlib.sha256(
                _canonical_json(exact).encode()
                if item == geo[0]
                else archive.read(item)
            ).hexdigest()
            for item in files
        }
        content_digest = hashlib.sha256(
            _canonical_json(file_digests).encode()
        ).hexdigest()
    return json.loads(raw), content_digest


def _validate_map_payload(payload: dict, chamber: str) -> None:
    if not isinstance(payload, dict) or payload.get("type") != "FeatureCollection":
        raise SourceUnavailable("Map JSON must be a GeoJSON feature collection")
    expected = (
        {str(n) for n in range(1, 68)}
        if chamber == "senate"
        else {f"{n}{letter}" for n in range(1, 68) for letter in "AB"}
    )
    codes = []
    features = payload.get("features", [])
    for feature in features:
        raw = str(feature.get("properties", {}).get("DISTRICT", "")).upper()
        match = re.fullmatch(r"0*(\d{1,2})([AB]?)", raw)
        geometry = feature.get("geometry", {})
        if (
            not match
            or geometry.get("type") not in {"Polygon", "MultiPolygon"}
            or not geometry.get("coordinates")
        ):
            raise SourceUnavailable("Map has an invalid district or shape")
        codes.append(f"{int(match[1])}{match[2]}")
    if set(codes) != expected or len(codes) != len(expected):
        raise SourceUnavailable("Map is missing districts or repeats a district")
    crs = payload.get("crs", {}).get("properties", {}).get("name")
    if crs not in (None, "EPSG:26915", "EPSG:4326", "urn:ogc:def:crs:OGC:1.3:CRS84"):
        raise SourceUnavailable("Map uses an unsupported coordinate system")
    # GeoJSON without an explicit CRS uses longitude/latitude. Never feed it
    # through the older reviewed importer's EPSG:26915 transformation.
    from shapely.geometry import shape

    for feature in features:
        geometry = shape(feature["geometry"])
        if geometry.is_empty or not geometry.is_valid:
            raise SourceUnavailable("Map contains an invalid shape")
        if crs != "EPSG:26915":
            west, south, east, north = geometry.bounds
            if not (-98 <= west <= east <= -89 and 43 <= south <= north <= 50):
                raise SourceUnavailable("Map coordinates are outside Minnesota")


def map_payload(body: bytes, chamber: str) -> dict:
    payload, _ = _map_archive(body)
    _validate_map_payload(payload, chamber)
    return payload


def check_maps(
    approved_hashes: dict[str, str], fetch: Callable = fetch_public
) -> list[CheckResult]:
    from shapely.errors import ShapelyError

    try:
        page = PageLinks()
        page.feed(fetch(MAP_INDEX).decode("utf-8"))
        links = _map_links(page.options)
    except (SourceUnavailable, ValueError, UnicodeError) as error:
        return [CheckResult("district-map-index", "unavailable", str(error))]
    results = []
    for chamber, url in links.items():
        try:
            time.sleep(3)
            body = fetch(url)
            payload, content_digest = _map_archive(body)
            _validate_map_payload(payload, chamber)
            digest = hashlib.sha256(body).hexdigest()
            filename = url.rsplit("/", 1)[-1]
            reviewed_plan = (
                filename == f"L{REVIEWED_MAP_PLAN_YEAR}_0{MAP_SUFFIXES[chamber]}.zip"
            )
            changed = digest != approved_hashes[chamber] or not reviewed_plan
            status = "review_required" if changed else "unchanged"
            detail = (
                "Official download could not be matched to the reviewed source; check district data before replacing the map"
                if changed
                else "Official download matches the reviewed copy"
            )
            evidence = {
                "url": url,
                "sha256": digest,
                "content_sha256": content_digest,
                "approved_sha256": approved_hashes[chamber],
                "districts": len(payload["features"]),
                "coordinate_system": payload.get("crs", {})
                .get("properties", {})
                .get("name", "GeoJSON longitude/latitude"),
            }
            review = REVIEWED_MAP_EXPORTS.get(chamber)
            if (
                changed
                and reviewed_plan
                and review is not None
                and content_digest == review.geojson_content_sha256
            ):
                companion_url = (
                    "https://gis.lcc.mn.gov/data/Redist2020/Plans/legislative/"
                    f"L{REVIEWED_MAP_PLAN_YEAR}/{filename}"
                )
                evidence.update(
                    shapefile_url=companion_url,
                    reviewed_shapefile_sha256=review.shapefile_sha256,
                    geojson_differing_districts=list(review.differing_districts),
                )
                if companion_url not in page.options:
                    detail = "Official index no longer lists the reviewed shapefile"
                else:
                    time.sleep(3)
                    try:
                        shapefile_sha256 = hashlib.sha256(
                            fetch(companion_url)
                        ).hexdigest()
                    except SourceUnavailable as error:
                        status = "unavailable"
                        detail = f"Could not check the reviewed shapefile: {error}"
                    else:
                        evidence["shapefile_sha256"] = shapefile_sha256
                        if shapefile_sha256 == review.shapefile_sha256:
                            status = "unchanged"
                            detail = "Official shapefile matches the reviewed geometry; GeoJSON export matches the checked variant"
                        else:
                            detail = "Official shapefile differs from the reviewed copy"
            results.append(
                CheckResult(f"district-map-{chamber}", status, detail, evidence)
            )
        except (
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            RuntimeError,
            InvalidOperation,
            ShapelyError,
            zipfile.BadZipFile,
        ) as error:
            results.append(
                CheckResult(f"district-map-{chamber}", "unavailable", str(error))
            )
    return results


def check_ballot_contract(
    election: dict, today: date, fetch: Callable = fetch_public
) -> CheckResult:
    """Observe the public app contract, never query a resident's address."""
    try:
        parser = PageLinks()
        parser.feed(fetch(BALLOT_HOME).decode("utf-8"))
        main = [
            urljoin(BALLOT_HOME, value)
            for value in parser.scripts
            if re.fullmatch(r"main-[A-Za-z0-9]+\.js", value)
        ]
        if len(main) != 1:
            raise SourceUnavailable(
                "Official ballot app script could not be identified"
            )
        time.sleep(3)
        script = fetch(main[0]).decode("utf-8")
        if not all(
            value in script
            for value in (
                "/api/Streets/GetStreets",
                "/api/PollingPlaceData/GetPollingPlaceData",
                "prodAddressRangeId",
                "ElectionId",
            )
        ):
            raise SourceUnavailable(
                "Official ballot app no longer exposes the supported request contract"
            )
    except (SourceUnavailable, ValueError, UnicodeError) as error:
        return CheckResult("candidate-ballot", "unavailable", str(error))
    election_date = date.fromisoformat(election["date"])
    days_left = (election_date - today).days
    evidence = {
        "supported_election": election,
        "days_until_election": days_left,
        "script_url": main[0],
        "scope": "Public app contract only; no address-based API response or statewide candidate completeness claim",
    }
    # A reviewed election stays flagged after it ends: the app keeps answering
    # for it until a newer election is reviewed and approved.
    review = days_left <= CANDIDATE_REVIEW_DAYS
    if days_left < 0:
        detail = "The reviewed election has ended; review and approve the next official election mapping"
    elif review:
        detail = "Review the official ballot mapping for the scheduled election"
    else:
        detail = "Public ballot app exposes the supported request contract"
    return CheckResult(
        "candidate-ballot",
        "review_required" if review else "unchanged",
        detail,
        evidence,
    )


def check_candidate_elections(
    election: dict, today: date, fetch: Callable = fetch_public
) -> list[CheckResult]:
    """Check the app contract and both address-free candidate election sources."""
    results = [check_ballot_contract(election, today, fetch)]
    approved_date = date.fromisoformat(election["date"])
    for source, url, parse in (
        ("candidate-regular-calendar", CALENDAR_URL, regular_elections),
        ("candidate-special-calendar", SPECIAL_CALENDAR_URL, special_elections),
    ):
        time.sleep(3)
        try:
            listed = parse(fetch(url))
            upcoming = [item for item in listed if item.day >= today]
            if source == "candidate-regular-calendar" and not upcoming:
                raise SourceUnavailable(
                    "Official calendar has no current or future dates"
                )
        except ValueError as error:
            if source == "candidate-special-calendar" and "bot check" in str(error):
                results.append(_library_special_result(str(error), today, fetch))
            else:
                results.append(
                    CheckResult(source, "unavailable", str(error), {"source_url": url})
                )
            continue
        # Only a Minnesota House or Senate contest needs candidate review: an
        # announced special one as soon as it is listed, a regular even-year
        # primary or general within the window. Local and federal entries are
        # recorded in the evidence and never prompt review.
        review = [
            item
            for item in upcoming
            if item.scope == LEGISLATURE
            and (item.day, item.kind) != (approved_date, election.get("type"))
            and (
                source == "candidate-special-calendar"
                or (item.day - today).days <= CANDIDATE_REVIEW_DAYS
            )
        ]
        # An official date moving away from the approved date warrants review
        # immediately, even before the ordinary window. Never infer an ID.
        changed_dates = [
            item
            for item in listed
            if source == "candidate-regular-calendar"
            and approved_date >= today
            and item.kind == election.get("type")
            and item.day.year == approved_date.year
            and item.day != approved_date
        ]
        needs_review = sorted(set(review + changed_dates))
        if changed_dates:
            detail = (
                "The official calendar date differs from the reviewed ballot mapping"
            )
        elif needs_review:
            detail = "The official calendar lists upcoming state Legislature election dates to review for candidate lookup"
        else:
            detail = "Read the official calendar; no state Legislature election date is due for review"
        results.append(
            CheckResult(
                source,
                "review_required" if needs_review else "unchanged",
                detail,
                {
                    "source_url": url,
                    "calendar_elections": [item.document() for item in upcoming],
                    "review_elections": [item.document() for item in needs_review],
                    "recorded_scopes": {
                        scope: sum(1 for item in upcoming if item.scope == scope)
                        for scope in sorted({item.scope for item in upcoming})
                    },
                    "scope": "Published calendar entries only; no ballot mapping or address was checked",
                },
            )
        )
    return results


def _describe(item: CalendarElection) -> str:
    return f"{item.label} {item.kind} on {item.day.isoformat()}"


def _library_special_result(blocked: str, today: date, fetch: Callable) -> CheckResult:
    """The Secretary of State's special calendar answered a bot check; read the
    Legislative Reference Library's list of legislative special elections.

    It never covers county, city or school specials, so a readable Library page
    is still a review, never a quiet "unchanged"."""
    time.sleep(3)
    try:
        listed = library_special_elections(fetch(LIBRARY_SPECIAL_URL), today)
    except ValueError as error:
        return CheckResult(
            "candidate-special-calendar",
            "unavailable",
            f"{blocked}; Legislative Reference Library fallback also failed: {error}",
            {
                "source_url": SPECIAL_CALENDAR_URL,
                "fallback_url": LIBRARY_SPECIAL_URL,
            },
        )
    upcoming = [item for item in listed if item.day >= today]
    if upcoming:
        count = len(upcoming)
        listing = (
            f"lists {count} scheduled legislative special"
            f" election{'s' if count != 1 else ''}"
            f" ({'; '.join(_describe(item) for item in upcoming)})"
        )
    else:
        listing = "lists no scheduled legislative special elections"
    return CheckResult(
        "candidate-special-calendar",
        "review_required",
        "Secretary of State special-election calendar answered a bot check;"
        f" the Legislative Reference Library {listing};"
        " county, city and school special elections are unchecked",
        {
            "source_url": LIBRARY_SPECIAL_URL,
            "blocked_source_url": SPECIAL_CALENDAR_URL,
            "blocked_reason": blocked,
            "calendar_elections": [item.document() for item in upcoming],
            "review_elections": [
                item.document() for item in upcoming if item.scope == LEGISLATURE
            ],
            "recorded_scopes": {
                scope: sum(1 for item in upcoming if item.scope == scope)
                for scope in sorted({item.scope for item in upcoming})
            },
            "scope": "Legislative special elections listed by the Legislative Reference Library only; county, city and school special elections and the ballot mapping were not checked",
        },
    )


def check_zip_reference(as_of: date, today: date) -> CheckResult:
    """A review deadline is not evidence that HUD published a new workbook."""
    if (
        as_of.month not in (3, 6, 9, 12)
        or as_of.day != calendar.monthrange(as_of.year, as_of.month)[1]
    ):
        raise ValueError("The held ZIP reference must carry its actual quarter-end")
    quarter = (as_of.month - 1) // 3 + 1
    next_month = quarter * 3 + 3
    year = as_of.year + (next_month - 1) // 12
    month = (next_month - 1) % 12 + 1
    quarter_end = date(year, month, calendar.monthrange(year, month)[1])
    deadline_month = month + 1
    deadline_year = year + (deadline_month - 1) // 12
    deadline_month = (deadline_month - 1) % 12 + 1
    review_on = date(
        deadline_year,
        deadline_month,
        calendar.monthrange(deadline_year, deadline_month)[1],
    )
    due = today >= review_on
    return CheckResult(
        "zip-state-reference",
        "review_required" if due else "not_due",
        "Obtain and review the authenticated HUD ZIP-to-county workbook; availability has not been established"
        if due
        else "Next quarterly workbook review is not due",
        {
            "source_url": HUD_INDEX,
            "held_as_of": as_of.isoformat(),
            "next_quarter_end": quarter_end.isoformat(),
            "review_on": review_on.isoformat(),
            "access": "HUD sign-in required; existing lookup remains unchanged",
        },
    )
