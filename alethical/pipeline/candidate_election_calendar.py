"""Read the Secretary of State's public calendars without using an address.

These are dates and announcements. The calendars do not supply the reviewed
MyBallot election identifier or prove that a race can be served for an address.
MyBallot itself publishes no list of elections without a street address, so
these two pages are the only address-free official source of upcoming dates.

Every listed election is recorded with a scope. Only "legislature" (a Minnesota
House or Senate seat) prompts candidate review. "federal" and "local" entries
are kept as evidence so a reader can see what the calendar said.
"""

from __future__ import annotations

from calendar import month_name
from dataclasses import dataclass
from datetime import date
from html.parser import HTMLParser
import re

CALENDAR_URL = (
    "https://www.sos.mn.gov/election-administration-campaigns/elections-calendar/"
)
SPECIAL_CALENDAR_URL = CALENDAR_URL + "special-elections/"

_TEXT_TAGS = {"h2", "h3", "h4", "li", "p", "th", "td"}
_HEADING_DATE = re.compile(
    r"(" + "|".join(month_name[1:]) + r") (\d{1,2}),\s*(20\d{2})", re.I
)
_NO_SPECIALS = re.compile(
    r"(?:has been notified of the following|no (?:upcoming |scheduled )?special elections"
    r"|will not be listed here)",
    re.I,
)
_SPECIAL_HELP = (
    "will list upcoming elections",
    "will be compiled",
)
_CANDIDATE_OFFICE = re.compile(
    r"\b(?:commissioner|mayor|council|school board|supervisor|judge)\b", re.I
)
# Federal first: "U.S. Representative" must never read as a state seat.
_FEDERAL_OFFICE = re.compile(
    r"\b(?:u\.?\s?s\.?|united states)\s+(?:senate|senator|representative|house)\b"
    r"|\bcongressional district\b",
    re.I,
)
# The Secretary of State writes a seat several ways: "House District 6A",
# "State House Districts 47A and 64A", "State Representative District 23B",
# "State Senator District 6", "Senate District 60", "Legislative District".
_LEGISLATURE_OFFICE = re.compile(
    r"\b(?:state\s+)?(?:house(?:\s+of\s+representatives)?|senate|senator|"
    r"representative|legislative)\s+districts?\b",
    re.I,
)
# Any other mention of a legislative office is ambiguous and must stop the
# check rather than pass quietly as a local race.
_LEGISLATIVE_WORDS = re.compile(
    r"\b(?:house|senate|senator|representative|legislat\w*)\b", re.I
)
_BOT_CHECK_TITLE = re.compile(r"<title>[^<]*captcha[^<]*</title>", re.I)
LEGISLATURE = "legislature"
FEDERAL = "federal"
LOCAL = "local"


def special_scope(label: str) -> str:
    """Scope of an announced contest from its official wording alone."""
    if _FEDERAL_OFFICE.search(label):
        return FEDERAL
    if _LEGISLATURE_OFFICE.search(label):
        return LEGISLATURE
    if _LEGISLATIVE_WORDS.search(label):
        raise ValueError(
            "Official special election list names a legislative office without a"
            " readable district"
        )
    return LOCAL


def regular_scope(year: int) -> str:
    """State offices, the Legislature included, are elected in even years
    (Minnesota Statutes 204D.03); odd-year primary and general dates serve
    cities, school districts and other local units."""
    return LEGISLATURE if year % 2 == 0 else LOCAL


@dataclass(frozen=True, order=True)
class CalendarElection:
    day: date
    kind: str
    label: str = ""
    scope: str = LOCAL

    def document(self) -> dict[str, str]:
        return {
            "date": self.day.isoformat(),
            "kind": self.kind,
            "label": self.label,
            "scope": self.scope,
        }


class _CalendarPage(HTMLParser):
    """Keep visible headings, list text and table cells, ignoring comments."""

    def __init__(self):
        super().__init__()
        self.blocks: list[tuple[str, str]] = []
        self.tag: str | None = None
        self.parts: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        if self.hidden:
            return
        if tag in _TEXT_TAGS:
            self.tag = tag
            self.parts = []
        elif tag in {"table", "tr"}:
            self.blocks.append((tag, ""))

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)
        if self.hidden:
            return
        if tag == self.tag:
            self.blocks.append((tag, " ".join("".join(self.parts).split())))
            self.tag = None
        elif tag == "table":
            self.blocks.append(("table-end", ""))

    def handle_data(self, data):
        if self.tag and not self.hidden:
            self.parts.append(data)


def _section(
    body: bytes, heading: str, *, following_heading: str | None = None
) -> list[tuple[str, str]]:
    text = body.decode("utf-8")
    if _BOT_CHECK_TITLE.search(text):
        raise ValueError(
            "Official calendar answered with a bot check page instead of the calendar"
        )
    page = _CalendarPage()
    page.feed(text)
    locations = [
        index
        for index, (tag, text) in enumerate(page.blocks)
        if tag == "h2" and text.casefold() == heading.casefold()
    ]
    if len(locations) != 1:
        raise ValueError(f"Official calendar section missing or repeated: {heading}")
    content = []
    for tag, text in page.blocks[locations[0] + 1 :]:
        if tag == "h2":
            if (
                following_heading is None
                or text.casefold() == following_heading.casefold()
            ):
                return content
            break
        content.append((tag, text))
    if following_heading is not None:
        raise ValueError(f"Official calendar section has no matching end: {heading}")
    return content


def _table_date(raw: str, expected_year: int) -> date:
    match = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{2}|\d{4})\**", raw)
    if not match:
        raise ValueError("Official calendar has an unreadable date")
    month, day, year = match.groups()
    if year not in {str(expected_year), f"{expected_year % 100:02d}"}:
        raise ValueError("Official calendar date does not match its year")
    return date(expected_year, int(month), int(day))


def regular_elections(body: bytes) -> list[CalendarElection]:
    """Read primary and general dates. Township and caucus dates are distinct."""
    tables: list[list[list[str]]] = []
    table: list[list[str]] | None = None
    for tag, value in _section(body, "Future Election Dates"):
        if tag == "table":
            table = []
        elif tag == "table-end" and table is not None:
            tables.append(table)
            table = None
        elif tag == "tr" and table is not None:
            table.append([])
        elif tag in {"th", "td"} and table:
            table[-1].append(value.casefold())
    expected = ["year", "primary", "general election"]
    matching = [
        rows
        for rows in tables
        if rows and all(rows[0].count(key) == 1 for key in expected)
    ]
    if len(matching) != 1 or len(matching[0]) < 2:
        raise ValueError(
            "Official calendar has no complete primary and general date table"
        )
    headers, *values = matching[0]
    columns = [headers.index(key) for key in expected]
    years = set()
    events = []
    for row in values:
        if len(row) != len(headers):
            raise ValueError("Official calendar has an incomplete year row")
        year_text, primary_text, general_text = (row[column] for column in columns)
        if not re.fullmatch(r"20\d{2}\**", year_text):
            raise ValueError("Official calendar has an unreadable year")
        year = int(year_text.rstrip("*"))
        if year in years:
            raise ValueError("Official calendar has a duplicate year")
        years.add(year)
        primary = _table_date(primary_text, year)
        general = _table_date(general_text, year)
        if primary >= general:
            raise ValueError(
                "Official calendar primary does not precede its general election"
            )
        scope = regular_scope(year)
        events.extend(
            [
                CalendarElection(primary, "primary", scope=scope),
                CalendarElection(general, "general", scope=scope),
            ]
        )
    if len(years) != max(years) - min(years) + 1:
        raise ValueError("Official calendar has a missing year")
    return sorted(events)


def special_elections(body: bytes) -> list[CalendarElection]:
    """Read announced events, excluding the separate list of permissible dates."""
    day = None
    have_events = False
    has_listing_notice = False
    events = set()
    for tag, value in _section(
        body, "Upcoming Special Elections", following_heading="Special Election Dates"
    ):
        if tag in {"h3", "h4"}:
            if day is not None and not have_events:
                raise ValueError("Official special election date has no listed events")
            match = _HEADING_DATE.fullmatch(value)
            if not match:
                raise ValueError("Official special election date is unreadable")
            month, day_text, year = match.groups()
            day = date(int(year), list(month_name).index(month.title()), int(day_text))
            have_events = False
        elif tag == "p" and _NO_SPECIALS.search(value):
            has_listing_notice = True
        elif tag == "li" and day is not None:
            words = value.casefold()
            if "(question)" in words or "ballot question" in words:
                kind = "ballot question"
            elif (
                "(vacancy)" in words
                or "special election" in words
                or "special primary" in words
                or _CANDIDATE_OFFICE.search(value)
                or _FEDERAL_OFFICE.search(value)
                or _LEGISLATIVE_WORDS.search(value)
            ):
                kind = (
                    "special primary"
                    if "special primary" in words
                    else "special election"
                )
            else:
                raise ValueError(
                    "Official special election list has an unrecognized event"
                )
            scope = LOCAL if kind == "ballot question" else special_scope(value)
            events.add(CalendarElection(day, kind, value, scope))
            have_events = True
        elif tag == "li" and not any(
            hint in value.casefold() for hint in _SPECIAL_HELP
        ):
            raise ValueError(
                "Official special election list has an event without a date"
            )
    if (day is not None and not have_events) or (not events and not has_listing_notice):
        raise ValueError("Official special election list is incomplete")
    return sorted(events)
