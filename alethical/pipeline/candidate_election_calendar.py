"""Read the official public election calendars without using an address.

These are dates and announcements. The calendars do not supply the reviewed
MyBallot election identifier or prove that a race can be served for an address.
MyBallot itself publishes no list of elections without a street address, so
these two pages are the only address-free official source of upcoming dates.
When the Secretary of State's special-election page answers a bot check, the
Legislative Reference Library's special elections page is the fallback. It
lists legislative (House and Senate) special elections only.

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
LIBRARY_SPECIAL_URL = "https://www.lrl.mn.gov/history/spelect"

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
    links: tuple[str, ...] = ()

    def document(self) -> dict:
        document: dict = {
            "date": self.day.isoformat(),
            "kind": self.kind,
            "label": self.label,
            "scope": self.scope,
        }
        if self.links:
            document["links"] = list(self.links)
        return document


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


# "House District 47A", "House Districts 47A and 64A", "Senate District 12".
_LIBRARY_SEATS = re.compile(
    r"\b(House|Senate) Districts? (\d{1,2}[AB]?(?:(?:,\s*|,?\s+and\s+)\d{1,2}[AB]?)*)"
)
_LIBRARY_TABLE_ID = "ctl00_Main_GridView1"
_LIBRARY_COLUMNS = ("election date", "district", "body")


class _LibraryPage(HTMLParser):
    """Keep the announcement paragraphs and the special election table.

    The Library hides a finished announcement inside an HTML comment, which
    this parser never reads.
    """

    def __init__(self):
        super().__init__()
        self.announcements: list[tuple[str, list[tuple[str, str]]]] = []
        self.rows: list[list[tuple[str, list[str]]]] = []
        self.has_table = False
        self.hidden = 0
        self.paragraph: list[str] | None = None
        self.paragraph_links: list[tuple[str, str]] = []
        self.link: tuple[str, list[str]] | None = None
        self.table_depth = 0
        self.cell: list[str] | None = None
        self.cell_links: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        if self.hidden:
            return
        values = dict(attrs)
        if tag == "p" and "text-danger" in (values.get("class") or "").split():
            self.paragraph = []
            self.paragraph_links = []
        elif tag == "table" and values.get("id") == _LIBRARY_TABLE_ID:
            self.has_table = True
            self.table_depth = 1
        elif tag == "table" and self.table_depth:
            self.table_depth += 1
        elif tag == "tr" and self.table_depth == 1:
            self.rows.append([])
        elif tag in {"th", "td"} and self.table_depth == 1 and self.rows:
            self.cell = []
            self.cell_links = []
        if tag == "a" and values.get("href"):
            if self.paragraph is not None:
                self.link = (values["href"], [])
            if self.cell is not None:
                self.cell_links.append(values["href"])

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)
        if self.hidden:
            return
        if tag == "a" and self.link is not None:
            href, parts = self.link
            self.paragraph_links.append((href, " ".join("".join(parts).split())))
            self.link = None
        elif tag == "p" and self.paragraph is not None:
            text = " ".join("".join(self.paragraph).split())
            self.announcements.append((text, self.paragraph_links))
            self.paragraph = None
        elif tag in {"th", "td"} and self.cell is not None:
            self.rows[-1].append(
                (" ".join("".join(self.cell).split()), self.cell_links)
            )
            self.cell = None
        elif tag == "table" and self.table_depth:
            self.table_depth -= 1

    def handle_data(self, data):
        if self.hidden:
            return
        if self.paragraph is not None:
            self.paragraph.append(data)
        if self.link is not None:
            self.link[1].append(data)
        if self.cell is not None:
            self.cell.append(data)


def _library_seats(text: str) -> list[str]:
    seats = []
    for chamber, numbers in _LIBRARY_SEATS.findall(text):
        for number in re.findall(r"\d{1,2}[AB]?", numbers):
            seats.append(f"{chamber} District {number}")
    return seats


def _library_announced(
    text: str, links: list[tuple[str, str]]
) -> list[CalendarElection]:
    """Read "Special elections will be held on <date> ... in <seats>" sentences.

    A sentence that names no seat (the primary sentence) applies to every seat
    the paragraph names. Writ links are matched to a seat by their link text.
    """
    paragraph_seats = _library_seats(text)
    if not paragraph_seats:
        raise ValueError("Library special election announcement names no district")
    writs: dict[str, list[str]] = {}
    for href, label in links:
        for seat in _library_seats(label):
            writs.setdefault(seat, []).append(href)
    events = []
    for sentence in re.split(r"(?<=\.)\s+", text):
        words = sentence.casefold()
        if "held" not in words or "writ" in words or "issued" in words:
            continue
        if "special primar" in words:
            kind = "special primary"
        elif "special election" in words:
            kind = "special election"
        else:
            continue
        dates = _HEADING_DATE.findall(sentence)
        if len(dates) != 1:
            raise ValueError("Library special election announcement date is unreadable")
        month, day_text, year = dates[0]
        day = date(int(year), list(month_name).index(month.title()), int(day_text))
        for seat in _library_seats(sentence) or paragraph_seats:
            events.append(
                CalendarElection(
                    day, kind, seat, special_scope(seat), tuple(writs.get(seat, ()))
                )
            )
    if not events:
        raise ValueError("Library special election announcement is unreadable")
    return events


def _library_table(
    rows: list[list[tuple[str, list[str]]]], today: date
) -> list[CalendarElection]:
    """Every row must carry a readable date; rows dated today or later are
    scheduled elections and must also name a House or Senate seat. Earlier rows
    (territorial bodies among them) are history and are never returned."""
    if not rows:
        raise ValueError("Library special election table has no header")
    header = [text.casefold() for text, _ in rows[0]]
    if not all(header.count(column) == 1 for column in _LIBRARY_COLUMNS):
        raise ValueError("Library special election table has unexpected columns")
    date_column, district_column, body_column = (
        header.index(column) for column in _LIBRARY_COLUMNS
    )
    events = []
    for row in rows[1:]:
        if len(row) != len(header):
            raise ValueError("Library special election table has an incomplete row")
        match = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", row[date_column][0])
        if not match:
            raise ValueError("Library special election table has an unreadable date")
        month, day_text, year = (int(part) for part in match.groups())
        day = date(year, month, day_text)
        if day < today:
            continue
        chamber = row[body_column][0].title()
        district = row[district_column][0]
        if chamber not in {"House", "Senate"} or not re.fullmatch(
            r"\d{1,2}[AB]?", district
        ):
            raise ValueError("Library special election table has an unreadable row")
        seat = f"{chamber} District {district}"
        links = tuple(href for _, hrefs in row for href in hrefs if "/writs/" in href)
        events.append(
            CalendarElection(day, "special election", seat, special_scope(seat), links)
        )
    return events


def library_special_elections(body: bytes, today: date) -> list[CalendarElection]:
    """Read the Legislative Reference Library's legislative special elections.

    Two lists count: the announcement paragraph (special elections and special
    primaries, with writ links) and every table row dated today or later. The
    same date, seat and kind in both is 1 event carrying both writ links. A
    page with neither an announcement nor the table is not read.
    """
    page = _LibraryPage()
    page.feed(body.decode("utf-8"))
    if not page.announcements and not page.has_table:
        raise ValueError("Library special elections page is unreadable")
    found = []
    for text, links in page.announcements:
        found.extend(_library_announced(text, links))
    if page.has_table:
        found.extend(_library_table(page.rows, today))
    merged: dict[tuple[date, str, str, str], set[str]] = {}
    for item in found:
        merged.setdefault((item.day, item.kind, item.label, item.scope), set()).update(
            item.links
        )
    return sorted(
        CalendarElection(day, kind, label, scope, tuple(sorted(links)))
        for (day, kind, label, scope), links in merged.items()
    )
