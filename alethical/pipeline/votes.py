#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import tempfile
import time
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from itertools import zip_longest
from pathlib import Path
from typing import Any, Sequence
from urllib.parse import urlencode, urlsplit

import requests
from sqlalchemy import create_engine, delete, func, or_, select
from sqlalchemy.orm import Session

from alethical.pipeline.http_text import response_text
from alethical.pipeline.source_record_clearing import stage_source_clearing
from alethical.db import models as schema
from alethical.db.session import (
    NO_PREPARED_STATEMENTS,
    database_url_for_target,
    get_database_url,
    normalize_database_url,
)
from alethical.db.session import supabase_database_url as _supabase_database_url


Bill = schema.Bill
BillAction = schema.BillAction
BillStats = schema.BillStats
Chamber = schema.Chamber
Legislator = schema.Legislator
LegislativeSession = schema.LegislativeSession
LegislatorServicePeriod = schema.LegislatorServicePeriod
SessionType = schema.SessionType
VoteEvent = schema.VoteEvent
VoteRecord = schema.VoteRecord
VoteValue = schema.VoteValue

TIMEOUT_SECONDS = 30
USER_AGENT = "Alethical Vote Backfill/0.1"


@dataclass(frozen=True)
class ParsedVote:
    motion_text: str | None
    occurred_at: datetime | None
    journal_page: str | None
    yes_count: int
    no_count: int
    affirmative_names: list[str]
    negative_names: list[str]
    official_url: str


@dataclass(frozen=True)
class BackfillStats:
    actions_seen: int = 0
    events_created: int = 0
    records_created: int = 0
    no_source_match: int = 0
    ambiguous_or_missing_names: int = 0
    write_errors: int = 0
    source_errors: int = 0
    cross_chamber_mirror: int = 0


@dataclass(frozen=True)
class VoteReconciliationItem:
    bill_key: str
    vote_event_id: str | None
    action_number: int | None
    outcome: str
    reason: str | None = None
    bill_action_id: str | None = None
    acting_chamber: str | None = None


@dataclass(frozen=True)
class VoteReconciliationReport:
    updated: tuple[VoteReconciliationItem, ...] = ()
    unchanged: tuple[VoteReconciliationItem, ...] = ()
    rejected: tuple[VoteReconciliationItem, ...] = ()
    failed: tuple[VoteReconciliationItem, ...] = ()

    @property
    def items(self) -> tuple[VoteReconciliationItem, ...]:
        return self.updated + self.unchanged + self.rejected + self.failed

    def to_dict(self) -> dict[str, Any]:
        def item_dict(item: VoteReconciliationItem) -> dict[str, Any]:
            return {
                "bill_key": item.bill_key,
                "vote_event_id": item.vote_event_id,
                "action_number": item.action_number,
                "bill_action_id": item.bill_action_id,
                "acting_chamber": item.acting_chamber,
                "outcome": item.outcome,
                "reason": item.reason,
            }

        return {
            "counts": {
                "updated": len(self.updated),
                "unchanged": len(self.unchanged),
                "rejected": len(self.rejected),
                "failed": len(self.failed),
            },
            "updated": [item_dict(item) for item in self.updated],
            "unchanged": [item_dict(item) for item in self.unchanged],
            "rejected": [item_dict(item) for item in self.rejected],
            "failed": [item_dict(item) for item in self.failed],
        }


@dataclass(frozen=True)
class IncompleteVoteRepairReport:
    """Result of adding only proven omissions to existing House roll calls."""

    updated: tuple[VoteReconciliationItem, ...] = ()
    rejected: tuple[VoteReconciliationItem, ...] = ()
    failed: tuple[VoteReconciliationItem, ...] = ()
    records_added: int = 0

    def to_dict(self) -> dict[str, Any]:
        def item_dict(item: VoteReconciliationItem) -> dict[str, Any]:
            return {
                "bill_key": item.bill_key,
                "vote_event_id": item.vote_event_id,
                "action_number": item.action_number,
                "outcome": item.outcome,
                "reason": item.reason,
            }

        return {
            "counts": {
                "events_updated": len(self.updated),
                "records_added": self.records_added,
                "rejected": len(self.rejected),
                "failed": len(self.failed),
            },
            "updated": [item_dict(item) for item in self.updated],
            "rejected": [item_dict(item) for item in self.rejected],
            "failed": [item_dict(item) for item in self.failed],
        }


def supabase_database_url() -> str | None:
    return _supabase_database_url()


def rate_limited_source_session(engine: Any, *, target: str) -> Any:
    """Pace all saved-vote checks through the same cross-worker source limit."""
    from alethical.pipeline.request_limits import (
        DatabaseRequestLimiter,
        RateLimitedSession,
    )
    from alethical.pipeline.minnesota import http_session

    return RateLimitedSession(http_session(), DatabaseRequestLimiter(engine))


def parse_roll_call(value: str | None) -> tuple[int, int] | None:
    if not value:
        return None
    match = re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)\s*", value)
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))


def normalize_space(value: str) -> str:
    value = value.replace("\u200b", "").replace("\ufeff", "")
    return re.sub(r"\s+", " ", value.replace("\xa0", " ")).strip()


def strip_tags(value: str) -> str:
    return normalize_space(re.sub(r"<[^>]+>", " ", value))


def parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    for fmt in ("%m/%d/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value.strip(), fmt).replace(tzinfo=UTC)
        except ValueError:
            pass
    return None


def house_bill_number(file_type: str, file_number: int) -> str:
    return f"{file_type.upper()}{file_number:04d}"


def compact_bill_number(value: str) -> str:
    cleaned = value.replace(".", " ")
    match = re.search(r"\b([HS])\s*F(?:\s*NO\s*)?\.?\s*0*(\d+)\b", cleaned, flags=re.I)
    if not match:
        return re.sub(r"\s+", "", value).upper()
    return f"{match.group(1).upper()}F{int(match.group(2))}"


def looks_like_bill_number(value: str) -> bool:
    """True when a heading is itself a bill file number (e.g. 'H.F. NO. 2115'),
    as opposed to a motion label ('TO CONSIDER FIRST FOR CALENDAR')."""
    cleaned = value.replace(".", " ")
    return bool(re.search(r"\b[HS]\s*F(?:\s*NO\s*)?\s*0*\d+\b", cleaned, flags=re.I))


def leading_chamber(action_text: str | None) -> str | None:
    """The chamber named as the acting body at the start of an action, e.g.
    'Senate adopted conference committee report, bill repassed' -> 'senate'.
    Returns None when the text does not open with a chamber name."""
    if not action_text:
        return None
    match = re.match(r"\s*(House|Senate)\b", action_text, flags=re.I)
    return match.group(1).lower() if match else None


def extract_td_names(table_html: str) -> list[str]:
    names = [
        strip_tags(item)
        for item in re.findall(r"<td[^>]*>(.*?)<td", table_html, flags=re.I | re.S)
    ]
    if not names:
        names = [
            strip_tags(item)
            for item in re.findall(
                r"<td[^>]*>(.*?)</td>", table_html, flags=re.I | re.S
            )
        ]
    return [name for name in names if name]


def table_after_label(block: str, label: str) -> list[str]:
    label_index = block.lower().find(label.lower())
    if label_index < 0:
        return []
    table_match = re.search(
        r"<table[^>]*>(.*?)</table>", block[label_index:], flags=re.I | re.S
    )
    if not table_match:
        return []
    return extract_td_names(table_match.group(1))


def parse_house_votes(
    html_text: str, bill_number: str, official_url: str
) -> list[ParsedVote]:
    votes: list[ParsedVote] = []
    compact_expected = compact_bill_number(bill_number)
    blocks = re.findall(
        r"<div class=\"panel-content\">(.*?)(?=<div class=\"panel-content\">|</main>|</body>)",
        html_text,
        flags=re.I | re.S,
    )
    for block in blocks:
        heading = (
            strip_tags(re.search(r"<H3>(.*?)</H3>", block, flags=re.I | re.S).group(1))
            if re.search(r"<H3>.*?</H3>", block, flags=re.I | re.S)
            else ""
        )
        # The page is fetched per bill number, so every block belongs to this
        # bill -- including motion votes (e.g. "TO CONSIDER FIRST FOR CALENDAR")
        # whose H3 heading is the motion label rather than the bill number. Skip
        # a block only when its heading is a *different* bill number.
        if (
            looks_like_bill_number(heading)
            and compact_bill_number(heading) != compact_expected
        ):
            continue
        count_match = re.search(
            r"<H3>\s*(\d+)\s+YEA\s+and\s+(\d+)\s+Nay\s*</H3>", block, flags=re.I
        )
        journal_match = re.search(
            r"Journal Page</b>\s*<a[^>]*>([^<]+)</a>", block, flags=re.I
        )
        date_match = re.search(r"<b>Date:</b>\s*([^<]+)</div>", block, flags=re.I)
        if not count_match:
            continue
        header_divs = [
            strip_tags(item)
            for item in re.findall(r"<div><b>(.*?)</b></div>", block, flags=re.I | re.S)
        ]
        motion_text = " - ".join(item for item in header_divs if item)
        votes.append(
            ParsedVote(
                motion_text=motion_text or None,
                occurred_at=parse_date(date_match.group(1) if date_match else None),
                journal_page=normalize_space(journal_match.group(1))
                if journal_match
                else None,
                yes_count=int(count_match.group(1)),
                no_count=int(count_match.group(2)),
                affirmative_names=table_after_label(
                    block, "Those who voted in the affirmative were:"
                ),
                negative_names=table_after_label(
                    block, "Those who voted in the negative were:"
                ),
                official_url=official_url,
            )
        )
    return votes


def get_text(
    url: str,
    *,
    retries: int = 4,
    backoff: float = 2.0,
    source_session: Any | None = None,
) -> str:
    # The MN House votes endpoint returns intermittent 500s under rapid requests,
    # so retry transient (5xx / connection) failures with exponential backoff;
    # a 4xx still fails fast.
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            source = source_session or requests
            response = source.get(
                url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_SECONDS
            )
            response.raise_for_status()
            return response_text(response)
        except requests.RequestException as exc:
            status = getattr(exc.response, "status_code", None)
            if status is not None and status < 500:
                raise
            last_exc = exc
            if attempt < retries - 1:
                time.sleep(backoff * (2**attempt))
    assert last_exc is not None
    raise last_exc


def senate_pdf_for_page(
    journal_page: str,
    *,
    legislature: int = 94,
    source_session: Any | None = None,
) -> tuple[str, int] | None:
    """The journal PDF and its internal page for a page of 1 Legislature's journal.

    Page numbers run on through a Legislature's 2 years and start again with the
    next one, so the lookup names the Legislature (``ls``) the bill belongs to.
    """
    page = journal_page.lower().replace("a", "").replace("c", "")
    source = source_session or requests
    payload = source.get(
        "https://www.senate.mn/api/journal/gotopage",
        params={"page": page, "ls": str(legislature)},
        headers={"User-Agent": USER_AGENT},
        timeout=TIMEOUT_SECONDS,
    )
    payload.raise_for_status()
    data = payload.json()
    years = _legislature_years(legislature)
    biennium = f"{years[0]}-{years[1]}"
    filename = data.get("filename")
    if data.get("fileBiennium") != biennium or not isinstance(filename, str):
        return None
    if _senate_journal_date(filename, years) is None:
        return None
    internal_page = data.get("internal_page")
    if isinstance(internal_page, str) and re.fullmatch(r"[0-9]{1,9}", internal_page):
        internal_page = int(internal_page)
    if type(internal_page) is not int:
        raise ValueError("Senate journal returned an invalid internal page")
    if internal_page < 1:
        return None
    return f"https://www.senate.mn/journals/{biennium}/{filename}.pdf", internal_page


def pdf_pages_text(
    pdf_url: str,
    first_page: int,
    last_page: int,
    *,
    source_session: Any | None = None,
) -> str:
    with tempfile.TemporaryDirectory() as temp_dir:
        pdf_path = Path(temp_dir) / "journal.pdf"
        source = source_session or requests
        response = source.get(
            pdf_url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_SECONDS
        )
        response.raise_for_status()
        pdf_path.write_bytes(response.content)
        result = subprocess.run(
            [
                "pdftotext",
                "-layout",
                "-f",
                str(first_page),
                "-l",
                str(last_page),
                str(pdf_path),
                "-",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        return result.stdout


def senate_journal_list_url(legislature: int = 94) -> str:
    """The Senate's list of 1 Legislature's journals (93 lists 2023-2024)."""
    return (
        f"https://www.senate.mn/journals/journal_list.php?display_ls_year={legislature}"
    )


# The House vote site's key for each session of the 94th Legislature, read off the
# session list on house.mn.gov/votes. A special session has its own key, and asking
# the regular session's key for a special-session bill returns no vote at all.
# A session missing here is read from that same list (``house_vote_session_key``).
HOUSE_VOTE_SESSION_KEYS = {"2025": "302", "2026": "302", "2025s1": "304"}
HOUSE_VOTE_SESSIONS_URL = "https://www.house.mn.gov/votes/"
_ORDINALS = "first second third fourth fifth sixth seventh eighth ninth tenth".split()


def _legislature_years(legislature: int) -> tuple[int, int]:
    # Minnesota increments the Legislature number once per two-year term.
    first = 2025 + 2 * (legislature - 94)
    return first, first + 1


def legislature_number(bill_key: str) -> int | None:
    """The Legislature of a key whose session year agrees with its number."""
    match = re.fullmatch(
        r"([1-9]\d{1,2})-(\d{4})(?:s[1-9]\d*)?-[A-Za-z]{2}-?\d+", str(bill_key)
    )
    if not match:
        return None
    # Use one set of supported ordinals for both chambers and motion repair.
    if house_session_label(legislature_session_part(bill_key)) is None:
        return None
    number, year = map(int, match.groups())
    return number if year in _legislature_years(number) else None


def house_session_label(session_part: str) -> str | None:
    """The House vote site's name for a bill key's session part.

    '2027' and '2028' -> '2027 - 2028 Regular Session'; '2027s1' -> '2027 Special
    Session'. Even years belong to the Legislature that began the year before.
    """
    match = re.fullmatch(r"(\d{4})(?:s(\d+))?", session_part)
    if not match:
        return None
    year, special = int(match.group(1)), match.group(2)
    if special is None:
        start = year if year % 2 else year - 1
        return f"{start} - {start + 1} Regular Session"
    ordinal = int(special)
    if not 1 <= ordinal <= len(_ORDINALS):
        return None
    if ordinal == 1:
        return f"{year} Special Session"
    return f"{year} {_ORDINALS[ordinal - 1].title()} Special Session"


def house_vote_sessions(html_text: str) -> dict[str, str | None]:
    """Each session name on house.mn.gov/votes mapped to its unambiguous key.

    The page names the current session in its heading and uses its key in its own
    search script; every other session is a link to ``/Votes/Summary/<key>``.
    """
    keys_by_label: dict[str, set[str]] = defaultdict(set)
    for key, label in re.findall(
        r'href="/Votes/Summary/(\d+)"[^>]*>\s*([^<]+?)\s*</a>', html_text, re.I
    ):
        keys_by_label[normalize_space(label).casefold()].add(key)
    current = re.findall(r"SessionKey:\s*(\d+)", html_text)
    if current:
        for heading in re.findall(
            r'id="PageHeader"[^>]*>\s*([^<]+?)\s*<', html_text, re.I
        ):
            keys_by_label[normalize_space(heading).casefold()].update(current)

    labels_by_key: dict[str, set[str]] = defaultdict(set)
    for label, keys in keys_by_label.items():
        canonical = re.sub(
            r"^(\d{4}) first special session$", r"\1 special session", label
        )
        for key in keys:
            labels_by_key[key].add(canonical)
    sessions: dict[str, str | None] = {}
    for label, keys in keys_by_label.items():
        key = next(iter(keys)) if len(keys) == 1 else None
        sessions[label] = key if key and len(labels_by_key[key]) == 1 else None
    return sessions


def house_vote_session_key(
    bill_key: str, *, cache: dict[str, Any], source_session: Any | None = None
) -> str | None:
    """The House vote site's key for this bill's session, or None when the site
    does not list that session yet. A first special session is also accepted
    under the "First Special Session" name the site has used before."""
    if legislature_number(bill_key) is None:
        return None
    part = legislature_session_part(bill_key)
    if part in HOUSE_VOTE_SESSION_KEYS:
        return HOUSE_VOTE_SESSION_KEYS[part]
    label = house_session_label(part)
    if label is None:
        return None
    if "__house_sessions__" not in cache:
        cache["__house_sessions__"] = house_vote_sessions(
            get_text(HOUSE_VOTE_SESSIONS_URL, source_session=source_session)
        )
    sessions = cache["__house_sessions__"]
    names = [label]
    if part.endswith("s1"):
        names.append(f"{part[:4]} First Special Session")
    keys = {sessions[name.casefold()] for name in names if name.casefold() in sessions}
    if len(keys) != 1:
        return None
    key = keys.pop()
    return None if key in HOUSE_VOTE_SESSION_KEYS.values() else key


def legislature_session_part(bill_key: str) -> str:
    """The session part of a bill key: '94-2025s1-HF-1' -> '2025s1'."""
    parts = str(bill_key).split("-")
    return parts[1] if len(parts) > 1 else ""


def special_session_suffix(bill_key: str) -> str | None:
    """'_ss1' for a first-special-session bill, None for a regular-session one.

    The Senate publishes a special session as its own journal, named with this
    suffix, whose page numbers start again at 1; the journal page lookup only
    reaches the regular session's journal.
    """
    match = re.fullmatch(r"\d{4}s(\d+)", legislature_session_part(bill_key))
    return f"_ss{match.group(1)}" if match else None


def _senate_journal_date(
    stem: str, years: tuple[int, int], special_suffix: str | None = None
) -> str | None:
    match = re.fullmatch(r"(\d{8})\d+(_ss[1-9]\d*)?", stem.lower())
    if not match or match.group(2) != special_suffix:
        return None
    day = match.group(1)
    return day if int(day[:4]) in years else None


def senate_journal_index(
    *,
    source_session: Any | None = None,
    special_suffix: str | None = None,
    legislature: int = 94,
) -> dict[str, str]:
    """Map each session day 'YYYYMMDD' to its Senate journal PDF URL.

    Used to recover the journal for a roll-call action whose JOURNAL_PAGE is
    empty at the Revisor source, and for every special-session roll call: the
    day's journal is located by the action date instead. ``special_suffix``
    keeps only that special session's journals; without it they are left out,
    so a regular-session day never resolves to a special-session file.
    """
    html_text = get_text(
        senate_journal_list_url(legislature), source_session=source_session
    )
    years = _legislature_years(legislature)
    biennium = f"{years[0]}-{years[1]}"
    journals: dict[str, set[str]] = defaultdict(set)
    for href in re.findall(r'href="([^"]*\.pdf)"', html_text, flags=re.I):
        try:
            address = urlsplit(href)
        except ValueError:
            continue
        if address.scheme not in ("", "https", "http") or address.netloc not in (
            "",
            "www.senate.mn",
            "www.mnsenate.gov",
        ):
            continue
        path = re.sub(r"/{2,}", "/", address.path)
        match = re.fullmatch(rf"/journals/{biennium}/([^/]+)\.pdf", path, re.I)
        if match is None:
            continue
        day = _senate_journal_date(match.group(1), years, special_suffix)
        if day is not None:
            journals[day].add(f"https://www.senate.mn{path}")
    return {day: urls.pop() for day, urls in journals.items() if len(urls) == 1}


def senate_pdf_for_date(
    action_at: datetime | None,
    *,
    journal_index: dict[str, str],
    special_session_year: int | None = None,
) -> str | None:
    if action_at is None:
        return None
    if special_session_year is not None and action_at.year != special_session_year:
        return None
    return journal_index.get(action_at.strftime("%Y%m%d"))


def pdf_full_text(pdf_url: str, *, source_session: Any | None = None) -> str:
    with tempfile.TemporaryDirectory() as temp_dir:
        pdf_path = Path(temp_dir) / "journal.pdf"
        source = source_session or requests
        response = source.get(
            pdf_url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_SECONDS
        )
        response.raise_for_status()
        pdf_path.write_bytes(response.content)
        result = subprocess.run(
            ["pdftotext", "-layout", str(pdf_path), "-"],
            check=True,
            capture_output=True,
            text=True,
        )
        return result.stdout


def _senate_member_lines(segment: str):
    """Read a physical table down each column, keeping one name per line.

    Without -layout, right-hand columns can move past the vote result or
    across the negative heading. A column boundary is a wide gap or a
    zero-width PDF cell terminator followed by a gap, never a surname space.
    """
    rows = []
    for line in [*segment.splitlines(), ""]:
        cells = re.split(r"\u200b\s+|[ \t]{2,}", line.strip())
        if all(
            re.fullmatch(r"[A-Z][A-Za-z' -]+", normalize_space(cell)) for cell in cells
        ):
            rows.append(cells)
            continue
        for column in zip_longest(*rows):
            yield from (cell for cell in column if cell is not None)
        rows.clear()
        yield line


def names_between(text: str, start: int, end_pattern: str) -> tuple[list[str], int]:
    end_match = re.search(end_pattern, text[start:], flags=re.I)
    end = start + end_match.start() if end_match else len(text)
    segment = text[start:end]
    segment = re.sub(
        r"Pursuant to Rule 40,.*?(?=Those who|The motion|So the|$)",
        " ",
        segment,
        flags=re.I | re.S,
    )
    names: list[str] = []
    for line in _senate_member_lines(segment):
        cleaned = normalize_space(line).strip(".,;")
        if not cleaned or len(cleaned) > 60:
            continue
        if re.search(
            r"\d|^\[|DAY|Journal|Rule|Senator|affirmative|negative|question|motion|bill|passed|title",
            cleaned,
            flags=re.I,
        ):
            continue
        cleaned = re.sub(r"\band\b", ",", cleaned)
        for piece in [part.strip(" .,;") for part in cleaned.split(",")]:
            if re.fullmatch(r"[A-Z][A-Za-z' -]+", piece):
                names.append(piece)
    return names, end


# Lines the Senate journal prints at every page break, which pdftotext puts in
# the middle of the running text: the page number, the "[78TH DAY" or
# "78TH DAY]" header, "JOURNAL OF THE SENATE" and the sitting's date. None of
# them is part of a motion, and reading one as the motion printed "10927" or
# "[65TH DAY" as what a roll call decided.
_SENATE_PAGE_FURNITURE = re.compile(
    r"\d+"
    r"|\[\d+(?:ST|ND|RD|TH) DAY\]?"
    r"|\d+(?:ST|ND|RD|TH) DAY\]"
    r"|JOURNAL OF THE SENATE"
    r"|(?:MON|TUES|WEDNES|THURS|FRI|SATUR|SUN)DAY, [A-Z]+ \d{1,2}, \d{4}"
)
# How far back from a roll call its motion is looked for, in characters.
_SENATE_MOTION_WINDOW = 6000
_SENATE_PREVIOUS_ROLL_CALL = re.compile(
    r"Those who voted in the (?:affirmative|negative) were:", flags=re.I
)
_SENATE_QUESTION = re.compile(
    r"The question (?:was taken|recurred) on (?:the )?", flags=re.I
)
_SENATE_MOVED = re.compile(
    r"Senator (?P<name>[A-Z][A-Za-z'.-]+(?: [A-Z][A-Za-z'.-]+)*?) moved\b"
)
# What the question sentence says when it only points back at a motion made
# earlier: "the adoption of the motion", "the adoption of the Drazkowski motion".
_SENATE_GENERIC_QUESTION = re.compile(
    r"adoption of the (?:(?P<name>[A-Z][A-Za-z'-]+) )?motion", flags=re.I
)
# A sentence that settles a question by voice. When one sits between a
# sentence and the roll call, that sentence was decided before the roll call.
_SENATE_SETTLED = re.compile(
    r"\b(?:prevailed|did not prevail|was adopted|was not adopted|was read the)\b",
    flags=re.I,
)
_SENTENCE_ABBREVIATIONS = frozenset(
    {"no", "nos", "mr", "mrs", "ms", "dr", "st", "sec", "secs", "subd", "subds"}
    | {"art", "ch", "stat", "minn", "vs", "jr", "sr"}
)


def _senate_running_text(prefix: str) -> str:
    """The text since the previous roll call, page furniture removed, in 1 line."""
    window = prefix[-_SENATE_MOTION_WINDOW:]
    previous = None
    for previous in _SENATE_PREVIOUS_ROLL_CALL.finditer(window):
        pass
    if previous is not None:
        window = window[previous.end() :]
    joined = ""
    for raw_line in window.splitlines():
        line = normalize_space(raw_line)
        if not line or all(
            _SENATE_PAGE_FURNITURE.fullmatch(normalize_space(cell))
            for cell in re.split(r"\u200b\s+|[ \t]{2,}", raw_line.strip())
        ):
            continue
        if joined.endswith("-") and line[:1].islower():
            joined += line
        else:
            joined = f"{joined} {line}" if joined else line
    return joined


def _sentence_end(text: str, start: int) -> int | None:
    """Index just past the end of the sentence that starts at ``start``.

    A sentence ends at a period, question mark or exclamation mark, with any
    closing quote, before a capital letter or the end of the text. A period
    after an abbreviation ("S.F. No.") or a single initial does not end one.
    """
    for match in re.finditer(
        r"[.?!][\"\u201d]?(?=\s+[A-Z\[(\"\u201c]|\s*$)", text[start:]
    ):
        position = start + match.start()
        word = re.search(r"([A-Za-z]+)$", text[:position])
        if (
            text[position] == "."
            and word
            and (
                len(word.group(1)) == 1
                or word.group(1).casefold() in _SENTENCE_ABBREVIATIONS
            )
        ):
            continue
        return start + match.end()
    return None


def _last_moved_sentence(text: str, senator: str | None = None) -> str | None:
    """The last whole "Senator X moved ..." sentence not settled before the vote."""
    for moved in reversed(list(_SENATE_MOVED.finditer(text))):
        if senator and moved.group("name").split()[-1].casefold() != senator.casefold():
            continue
        end = _sentence_end(text, moved.start())
        if end is None or _SENATE_SETTLED.search(text[end:]):
            return None
        sentence = text[moved.start() : end]
        # "moved to amend S.F. No. 1832 as follows:" runs into the amendment's
        # own text, so no whole sentence names the motion.
        if re.search(r"as follows|:", sentence, flags=re.I):
            return None
        return sentence
    return None


def senate_motion_text(prefix: str) -> str | None:
    """What a Senate roll call decided, read from the journal text before it.

    Prefers the journal's own "The question was taken on <X>." sentence, read
    across line and page breaks. When that sentence only points back at "the
    motion", or is missing, the last whole "Senator X moved ..." sentence names
    it. Otherwise None, so the caller uses the official action text: a stray
    line of the page is never a motion.
    """
    text = _senate_running_text(prefix)
    question: str | None = None
    questions = list(_SENATE_QUESTION.finditer(text))
    if questions:
        last = questions[-1]
        end = _sentence_end(text, last.start())
        if end is not None and not _SENATE_SETTLED.search(text[end:]):
            question = (
                text[last.end() : end].strip().strip('"\u201c\u201d').rstrip(".")
                or None
            )
    if question is not None:
        generic = _SENATE_GENERIC_QUESTION.fullmatch(question)
        if generic:
            moved = _last_moved_sentence(text, generic.group("name"))
            if moved:
                return moved
        return question[:1].upper() + question[1:]
    return _last_moved_sentence(text)


# What follows a roll call's member lists: its result, the next motion or order of
# business, another bill, or the next roll call.
_SENATE_ROLL_CALL_END = (
    r"So the|The motion|President|SPECIAL ORDER|S\.F\. No\.|H\.F\. No\."
    r"|The roll was called"
)


def _parse_senate_vote_at(
    text: str,
    count_match: re.Match[str],
    yes_count: int,
    no_count: int,
    journal_page: str | None,
    official_url: str,
    preceding_text: str = "",
) -> ParsedVote | None:
    # ``preceding_text`` is the journal before this slice: the motion a roll
    # call decides is often moved before the bill number the slice starts at.
    motion_text = senate_motion_text(
        preceding_text[-_SENATE_MOTION_WINDOW:]
        + text[
            max(0, count_match.start() - _SENATE_MOTION_WINDOW) : count_match.start()
        ]
    )

    affirmative_marker = re.search(
        r"Those who voted in the affirmative were:",
        text[count_match.end() :],
        flags=re.I,
    )
    if not affirmative_marker:
        return None
    affirmative_start = count_match.end() + affirmative_marker.end()
    # A unanimous roll call prints no negative list, so the affirmative list must
    # also stop where the roll call itself ends. Reading on to the next vote's
    # negative list took the journal's following headings and the next roll
    # call's names as yes votes: 61 yeas read as 124 names.
    affirmative_names, affirmative_end = names_between(
        text,
        affirmative_start,
        rf"(Those who voted in the negative were:|{_SENATE_ROLL_CALL_END})",
    )

    negative_marker = re.match(
        r"Those who voted in the negative were:", text[affirmative_end:], flags=re.I
    )
    if not negative_marker:
        negative_names = []
    else:
        negative_start = affirmative_end + negative_marker.end()
        negative_names, _ = names_between(
            text, negative_start, rf"({_SENATE_ROLL_CALL_END})"
        )

    return ParsedVote(
        motion_text=motion_text,
        occurred_at=None,
        journal_page=journal_page,
        yes_count=yes_count,
        no_count=no_count,
        affirmative_names=affirmative_names,
        negative_names=negative_names,
        official_url=official_url,
    )


SENATE_ROLL_CALL_PATTERN = re.compile(
    r"The roll was called, and there were yeas\s+(\d+)\s+and nays\s+(\d+)\b",
    flags=re.I,
)


def parse_senate_vote_from_pdf(
    text: str,
    yes_count: int,
    no_count: int,
    journal_page: str | None,
    official_url: str,
) -> ParsedVote | None:
    count_pattern = re.compile(
        rf"The roll was called, and there were yeas\s+{yes_count}\s+and nays\s+{no_count}\b",
        flags=re.I,
    )
    count_match = count_pattern.search(text)
    if count_match is None:
        return None
    return _parse_senate_vote_at(
        text, count_match, yes_count, no_count, journal_page, official_url
    )


def parse_senate_votes_from_pdf(
    text: str,
    journal_page: str | None,
    official_url: str,
    preceding_text: str = "",
    *,
    first_pdf_page: int | None = None,
) -> list[ParsedVote]:
    """Parse every complete roll call in a Senate journal slice."""
    votes: list[ParsedVote] = []
    for count_match in SENATE_ROLL_CALL_PATTERN.finditer(text):
        # The official action can name the motion page. Cite the page where
        # this roll starts, keeping the printed action page for matching.
        url = official_url
        if first_pdf_page is not None:
            page = first_pdf_page + text.count("\f", 0, count_match.start())
            url = f"{official_url.partition('#')[0]}#page={page}"
        vote = _parse_senate_vote_at(
            text,
            count_match,
            int(count_match.group(1)),
            int(count_match.group(2)),
            journal_page,
            url,
            preceding_text,
        )
        if vote is not None:
            votes.append(vote)
    return votes


def parse_senate_votes_scoped(
    text: str,
    file_type: str,
    file_number: int,
    official_url: str,
    *,
    first_pdf_page: int | None = None,
) -> list[ParsedVote]:
    """Parse this bill's complete roll calls from a full-day Senate journal."""
    letter = file_type[0].upper()
    wanted_bill = re.compile(
        rf"{letter}\.?\s*F\.?\s*No\.?\s*0*{file_number}\b", flags=re.I
    )
    any_bill = re.compile(r"[HS]\.?\s*F\.?\s*No\.?\s*0*\d+\b", flags=re.I)
    all_bill_hits = list(any_bill.finditer(text))
    votes: list[ParsedVote] = []
    for bill_hit in wanted_bill.finditer(text):
        end = next(
            (
                other.start()
                for other in all_bill_hits
                if other.start() > bill_hit.start()
            ),
            len(text),
        )
        votes.extend(
            parse_senate_votes_from_pdf(
                text[bill_hit.start() : end],
                None,
                official_url,
                preceding_text=text[: bill_hit.start()],
                first_pdf_page=(
                    first_pdf_page + text.count("\f", 0, bill_hit.start())
                    if first_pdf_page is not None and "\f" in text
                    else None
                ),
            )
        )
    return votes


def parse_senate_vote_scoped(
    text: str,
    file_type: str,
    file_number: int,
    yes_count: int,
    no_count: int,
    official_url: str,
) -> ParsedVote | None:
    """Find one bill's roll call inside a full-day Senate journal.

    A full day's journal holds many roll calls, so match the count line whose
    preceding text references this bill (e.g. 'H.F. No. 3615'), then hand the
    slice from there to the standard per-page parser.
    """
    matches = [
        vote
        for vote in parse_senate_votes_scoped(
            text, file_type, file_number, official_url
        )
        if vote.yes_count == yes_count and vote.no_count == no_count
    ]
    return matches[0] if len(matches) == 1 else None


def vote_name_key(name: str) -> tuple[str, tuple[str, ...]]:
    name = normalize_space(name).replace(".", "")
    if "," in name:
        last, rest = [part.strip() for part in name.split(",", 1)]
        return last.lower(), tuple(part.lower() for part in rest.split() if part)
    return name.split()[-1].lower(), ()


def legislator_keys(full_name: str, sort_name: str) -> set[tuple[str, tuple[str, ...]]]:
    clean_full = re.sub(
        r"^(Rep\.|Representative|Sen\.|Senator)\s+", "", full_name
    ).strip()
    parts = clean_full.split()
    last = parts[-1].lower()
    first = parts[0].lower() if parts else ""
    keys = {(last, ())}
    if first:
        keys.add((last, (first[0],)))
        keys.add((last, (first,)))
    if "," in sort_name:
        sort_last, sort_rest = [part.strip() for part in sort_name.split(",", 1)]
        rest_parts = [part.lower().strip(".") for part in sort_rest.split() if part]
        if rest_parts:
            keys.add((sort_last.lower(), tuple(part[0] for part in rest_parts)))
            keys.add((sort_last.lower(), tuple(rest_parts)))
    return keys


def build_legislator_index(
    db: Session, chamber_id: Any, session_id: Any
) -> dict[tuple[str, tuple[str, ...]], list[Any]]:
    # Scope by the vote's session, not is_current: roll calls are historical, so
    # a member who served this session and later departed (resigned, died, lost
    # the seat) still cast real votes that must resolve. Filtering on is_current
    # dropped Hortman, Vang Her, and Schomacker, losing ~1 in 8 House records.
    def members(session_ids: list[Any]) -> list[Any]:
        return list(
            db.scalars(
                select(Legislator)
                .join(
                    LegislatorServicePeriod,
                    LegislatorServicePeriod.legislator_id == Legislator.id,
                )
                .where(
                    LegislatorServicePeriod.chamber_id == chamber_id,
                    LegislatorServicePeriod.session_id.in_(session_ids),
                )
                .distinct()
            ).all()
        )

    rows = members([session_id])
    session = db.get(LegislativeSession, session_id) if not rows else None
    if session is not None and session.session_type == SessionType.special:
        # Service is recorded once per Legislature, on its regular session, and a
        # special session sits with those same members. Without this every
        # special-session name was unresolved, so all its roll calls were refused.
        rows = members(
            list(
                db.scalars(
                    select(LegislativeSession.id).where(
                        LegislativeSession.jurisdiction_id == session.jurisdiction_id,
                        LegislativeSession.session_number == session.session_number,
                        LegislativeSession.session_type == SessionType.regular,
                    )
                ).all()
            )
        )
    index: dict[tuple[str, tuple[str, ...]], list[Any]] = {}
    for row in rows:
        for key in legislator_keys(row.full_name, row.sort_name):
            index.setdefault(key, []).append(row)
    return index


def resolve_name(
    name: str, index: dict[tuple[str, tuple[str, ...]], list[Any]]
) -> Any | None:
    last, initials = vote_name_key(name)
    candidates = index.get((last, initials), [])
    if len(candidates) == 1:
        return candidates[0]
    if initials:
        return None
    candidates = index.get((last, ()), [])
    return candidates[0] if len(candidates) == 1 else None


_PASSAGE_ACTION = re.compile(r"\b(?:re)?passed\b", re.I)
_PASSAGE_MOTION = re.compile(r"\b(?:re)?passage of the bill\b", re.I)
_OTHER_MOTION = re.compile(
    r"\b(?:amend|amendments?|appeal)\b|\bdecision of (?:the )?(?:president|chair)\b",
    re.I,
)


def vote_conflicts_with_passage(vote: ParsedVote, action: Any) -> bool:
    """An explicitly different question cannot supply a passage vote's names."""
    motion = vote.motion_text or ""
    action_text = getattr(action, "action_text", None) or ""
    # The Revisor records the concurrence motion and third reading as
    # separate actions. Only the motion belongs to the combined label.
    if re.fullmatch(r"Senate concurred and repassed bill", action_text, re.I):
        return not re.search(
            r"\bmoved that the Senate concur in the amendments by the House to\b",
            motion,
            re.I,
        )
    return bool(
        _PASSAGE_ACTION.search(action_text)
        and not _PASSAGE_MOTION.search(motion)
        and _OTHER_MOTION.search(motion)
    )


def find_matching_vote(
    votes: list[ParsedVote],
    action: Any,
    yes_count: int,
    no_count: int,
    saved_event: Any | None = None,
) -> ParsedVote | None:
    def unique(items: list[ParsedVote]) -> ParsedVote | None:
        return items[0] if len(items) == 1 else None

    # A partial source can hold only an amendment or a ruling of the chair.
    # Even an identical page and tally cannot make it a bill's passage.
    votes = [vote for vote in votes if not vote_conflicts_with_passage(vote, action)]
    # Stable identity fields come before the tally. Callers pass only roll calls
    # with the action's own tally, so these steps choose among those; without
    # that filter they could pick another roll call on the same page.
    if saved_event is not None and action.journal_page:
        page_match = unique(
            [vote for vote in votes if vote.journal_page == action.journal_page]
        )
        if page_match is not None:
            return page_match

    expected_date = (
        action.action_at or getattr(saved_event, "occurred_at", None)
        if saved_event is not None
        else None
    )
    if expected_date is not None:
        date_matches = [
            vote
            for vote in votes
            if vote.occurred_at is not None
            and vote.occurred_at.date() == expected_date.date()
        ]
        date_match = unique(date_matches)
        if date_match is not None:
            return date_match

    saved_motion = normalize_space(getattr(saved_event, "motion_text", "") or "")
    if saved_motion:
        motion_match = unique(
            [
                vote
                for vote in votes
                if normalize_space(vote.motion_text or "").casefold()
                == saved_motion.casefold()
            ]
        )
        if motion_match is not None:
            return motion_match

    tally_matches = [
        vote
        for vote in votes
        if vote.yes_count == yes_count and vote.no_count == no_count
    ]
    # A unique yes/no tally already identifies the roll call, so accept it even
    # when the action's journal-page label differs from the vote's (the House
    # source often records it a page off). Only fall back to the journal page to
    # break a genuine tie when several votes share the same tally.
    if len(tally_matches) == 1:
        return tally_matches[0]
    # A tied tally on 1 day is real: the Senate's journal for 9 June 2025 holds
    # HF 2's 34-33 appeal of the chair's ruling and its 34-33 passage. A passage
    # action takes the 1 tied vote the journal itself labels as passage; any other
    # tie stays unmatched.
    if len(tally_matches) > 1 and _PASSAGE_ACTION.search(action.action_text or ""):
        passage = [
            vote
            for vote in tally_matches
            if _PASSAGE_MOTION.search(vote.motion_text or "")
        ]
        if len(passage) == 1:
            return passage[0]
    if len(votes) == 1:
        return votes[0]
    return None


def _source_vote_for_action(
    action: Any,
    bill: Any,
    chamber: Any,
    *,
    source_session: Any | None,
    house_cache: dict[str, Any],
    senate_cache: dict[str, Any],
    saved_event: Any | None = None,
) -> ParsedVote | None:
    # Every source below is addressed by the bill's own Legislature and session,
    # so a same-number bill of another session never lends this one its vote. A
    # session the source does not list yet matches nothing.
    legislature = legislature_number(bill.bill_key)
    if legislature is None:
        return None
    counts = parse_roll_call(action.roll_call_text)
    if counts is None:
        return None
    yes_count, no_count = counts
    special_suffix = special_session_suffix(bill.bill_key)
    special_session_year = (
        int(legislature_session_part(bill.bill_key)[:4]) if special_suffix else None
    )
    if chamber.slug == "house":
        years = (
            (special_session_year,)
            if special_session_year
            else _legislature_years(legislature)
        )
        session_key = house_vote_session_key(
            bill.bill_key, cache=house_cache, source_session=source_session
        )
        if session_key is None:
            return None
        bill_number = house_bill_number(bill.file_type, bill.file_number)
        url = (
            "https://www.house.mn.gov/votes/Details?"
            f"{urlencode({'BillNumber': bill_number, 'SessionKey': session_key})}"
        )
        if url not in house_cache:
            house_cache[url] = parse_house_votes(
                get_text(url, source_session=source_session), bill_number, url
            )
        # The House page lists every roll call on the bill, amendments included,
        # and the page and single-candidate matches never compare tallies: only a
        # roll call with the action's own tally is a candidate. A count the House
        # corrected after the action was written therefore goes to review.
        return find_matching_vote(
            [
                vote
                for vote in house_cache[url]
                if (vote.yes_count, vote.no_count) == (yes_count, no_count)
                and vote.occurred_at is not None
                and vote.occurred_at.year in years
            ],
            action,
            yes_count,
            no_count,
            saved_event,
        )
    if chamber.slug == "senate" and action.journal_page and special_suffix is None:
        journal = senate_pdf_for_page(
            action.journal_page, legislature=legislature, source_session=source_session
        )
        if journal is None:
            return None
        pdf_url, internal_page = journal
        journal_day = _senate_journal_date(
            Path(urlsplit(pdf_url).path).stem, _legislature_years(legislature)
        )
        if (
            journal_day
            and action.action_at
            and journal_day != action.action_at.strftime("%Y%m%d")
        ):
            return None
        # Only this bill's own passages of the journal are read: the text from a
        # mention of its number to the next bill's number. A roll call reached
        # any other way can be another bill's vote with the same tally, and its
        # names would be saved under this bill. The bill is usually named on the
        # action's page or just before it, so the slice widens backwards by a
        # page at a time; a roll call never found this way stays unmatched and
        # goes to review, never to a guess. Only a roll call with the action's own
        # tally is a candidate: a bill can hold an amendment roll call too, and
        # the page and single-candidate matches below never compare tallies.
        official_url = f"{pdf_url}#page={internal_page}"
        for first_page in sorted(
            {internal_page, max(1, internal_page - 1), max(1, internal_page - 2)},
            reverse=True,
        ):
            text_key = f"{pdf_url}#{first_page}-{internal_page + 1}"
            if text_key not in senate_cache:
                senate_cache[text_key] = pdf_pages_text(
                    pdf_url,
                    first_page,
                    internal_page + 1,
                    source_session=source_session,
                )
            vote = find_matching_vote(
                [
                    replace(vote, journal_page=action.journal_page)
                    for vote in parse_senate_votes_scoped(
                        senate_cache[text_key],
                        bill.file_type,
                        bill.file_number,
                        official_url,
                        first_pdf_page=first_page,
                    )
                    if (vote.yes_count, vote.no_count) == (yes_count, no_count)
                ],
                action,
                yes_count,
                no_count,
                saved_event,
            )
            if vote is not None:
                return vote
        return None
    if chamber.slug == "senate":
        index_key = f"__journal_index__{legislature}{special_suffix or ''}"
        if index_key not in senate_cache:
            senate_cache[index_key] = senate_journal_index(
                source_session=source_session,
                special_suffix=special_suffix,
                legislature=legislature,
            )
        pdf_url = senate_pdf_for_date(
            action.action_at,
            journal_index=senate_cache[index_key],
            special_session_year=special_session_year,
        )
        if not pdf_url:
            return None
        if pdf_url not in senate_cache:
            senate_cache[pdf_url] = pdf_full_text(
                pdf_url, source_session=source_session
            )
        return find_matching_vote(
            [
                vote
                for vote in parse_senate_votes_scoped(
                    senate_cache[pdf_url],
                    bill.file_type,
                    bill.file_number,
                    pdf_url,
                    first_pdf_page=1,
                )
                if (vote.yes_count, vote.no_count) == (yes_count, no_count)
            ],
            action,
            yes_count,
            no_count,
            saved_event,
        )
    return None


@dataclass(frozen=True)
class _ValidatedVote:
    motion_text: str | None
    result_text: str | None
    occurred_at: datetime | None
    official_url: str
    yes_count: int
    no_count: int
    records: tuple[tuple[Any, VoteValue, int], ...]


def _validate_complete_vote(
    db: Session,
    *,
    parsed_vote: ParsedVote,
    action: Any,
    bill: Any,
    chamber: Any,
    legislator_indexes: dict[
        tuple[Any, Any], dict[tuple[str, tuple[str, ...]], list[Any]]
    ],
) -> tuple[_ValidatedVote | None, str | None]:
    if parsed_vote.yes_count != len(parsed_vote.affirmative_names):
        return None, "affirmative member list does not equal the official tally"
    if parsed_vote.no_count != len(parsed_vote.negative_names):
        return None, "negative member list does not equal the official tally"
    all_names = parsed_vote.affirmative_names + parsed_vote.negative_names
    normalized_names = [normalize_space(name).casefold() for name in all_names]
    if any(not name for name in normalized_names):
        return None, "official member list contains a blank name"
    if len(set(normalized_names)) != len(normalized_names):
        return None, "official member list contains a duplicate name"

    index_key = (chamber.id, bill.session_id)
    if index_key not in legislator_indexes:
        legislator_indexes[index_key] = build_legislator_index(
            db, chamber.id, bill.session_id
        )
    index = legislator_indexes[index_key]
    records: list[tuple[Any, VoteValue, int]] = []
    seen_legislators: set[Any] = set()
    sort_order = 0
    for value, names in (
        (VoteValue.yes, parsed_vote.affirmative_names),
        (VoteValue.no, parsed_vote.negative_names),
    ):
        for name in names:
            legislator = resolve_name(name, index)
            if legislator is None:
                return None, f"official member name did not resolve: {name}"
            if legislator.id in seen_legislators:
                return None, f"official member resolved more than once: {name}"
            seen_legislators.add(legislator.id)
            sort_order += 1
            records.append((legislator.id, value, sort_order))

    return (
        _ValidatedVote(
            motion_text=parsed_vote.motion_text or action.action_text,
            result_text=action.action_text,
            occurred_at=parsed_vote.occurred_at or action.action_at,
            official_url=parsed_vote.official_url,
            yes_count=parsed_vote.yes_count,
            no_count=parsed_vote.no_count,
            records=tuple(records),
        ),
        None,
    )


def _saved_vote_signature(event: Any, records: Sequence[Any]) -> tuple[Any, ...]:
    return (
        event.yes_count,
        event.no_count,
        event.result_text,
        event.occurred_at,
        event.motion_text,
        event.official_url,
        tuple(
            (record.legislator_id, record.vote_value)
            for record in sorted(records, key=lambda item: item.sort_order)
            if record.vote_value in (VoteValue.yes, VoteValue.no)
        ),
    )


def _validated_vote_signature(vote: _ValidatedVote) -> tuple[Any, ...]:
    return (
        vote.yes_count,
        vote.no_count,
        vote.result_text,
        vote.occurred_at,
        vote.motion_text,
        vote.official_url,
        tuple((legislator_id, value) for legislator_id, value, _order in vote.records),
    )


def _replace_vote_records(
    db: Session,
    event: Any,
    records: Sequence[tuple[Any, VoteValue, int]],
) -> None:
    prior = delete(VoteRecord).where(VoteRecord.vote_event_id == event.id)
    # The parsed source knows who voted yea or nay. Keep an independently
    # recorded abstention or absence unless the roll call names that voter.
    prior = prior.where(
        or_(
            VoteRecord.vote_value.in_((VoteValue.yes, VoteValue.no)),
            VoteRecord.legislator_id.in_([member for member, _, _ in records]),
        )
    )
    db.execute(prior)
    for legislator_id, value, sort_order in records:
        db.add(
            VoteRecord(
                vote_event_id=event.id,
                legislator_id=legislator_id,
                vote_value=value,
                sort_order=sort_order,
            )
        )


def _refresh_vote_counts(
    db: Session,
    *,
    bill_id: Any,
    session_id: Any,
    affected_legislator_ids: set[Any],
) -> None:
    bill_stats = db.scalar(select(BillStats).where(BillStats.bill_id == bill_id))
    if bill_stats is not None:
        bill_stats.vote_event_count = int(
            db.scalar(
                select(func.count())
                .select_from(VoteEvent)
                .where(VoteEvent.bill_id == bill_id)
            )
            or 0
        )
    if not affected_legislator_ids:
        return
    # A full House vote can touch 134 members. Lock in the same order across
    # actions, then recount once for the session after preceding writers commit.
    stats_rows = db.scalars(
        select(schema.LegislatorStats)
        .where(
            schema.LegislatorStats.legislator_id.in_(affected_legislator_ids),
            schema.LegislatorStats.session_id == session_id,
        )
        .order_by(schema.LegislatorStats.legislator_id)
        .with_for_update()
    ).all()
    counts = dict(
        db.execute(
            select(VoteRecord.legislator_id, func.count())
            .join(VoteEvent, VoteEvent.id == VoteRecord.vote_event_id)
            .join(Bill, Bill.id == VoteEvent.bill_id)
            .where(
                VoteRecord.legislator_id.in_(affected_legislator_ids),
                Bill.session_id == session_id,
            )
            .group_by(VoteRecord.legislator_id)
        )
        .tuples()
        .all()
    )
    for stats in stats_rows:
        stats.vote_record_count = counts.get(stats.legislator_id, 0)


def _sweep_event_ids(db: Session, *, limit: int, now: datetime) -> list[Any]:
    if limit <= 0:
        return []
    event_ids = list(
        db.scalars(
            select(VoteEvent.id)
            .join(Bill, Bill.id == VoteEvent.bill_id)
            .join(LegislativeSession, LegislativeSession.id == Bill.session_id)
            .where(VoteEvent.bill_action_id.is_not(None))
            .where(LegislativeSession.is_current.is_(True))
            .order_by(VoteEvent.id.asc())
        ).all()
    )
    if not event_ids:
        return []
    # A deterministic daily rotation needs no cursor write. Each day moves by the
    # requested window width, and a retry on the same day selects the same events.
    day_number = (now.astimezone(UTC).date() - datetime(1970, 1, 1).date()).days
    offset = (day_number * limit) % len(event_ids)
    return [
        event_ids[(offset + index) % len(event_ids)]
        for index in range(min(limit, len(event_ids)))
    ]


def reconcile_saved_votes(
    db: Session,
    *,
    bill_keys: Sequence[str] = (),
    safety_sweep_limit: int = 0,
    dry_run: bool,
    source_session: Any | None = None,
    now: datetime | None = None,
) -> VoteReconciliationReport:
    """Recheck saved roll calls and replace only complete, changed official records."""
    now = now or datetime.now(UTC)
    groups: dict[str, list[VoteReconciliationItem]] = {
        "updated": [],
        "unchanged": [],
        "rejected": [],
        "failed": [],
    }
    selected_work: list[tuple[Any, Any, Any, Any | None]] = []
    seen_event_ids: set[Any] = set()
    seen_action_ids: set[Any] = set()

    for bill_key in dict.fromkeys(bill_keys):
        bill = db.scalar(select(Bill).where(Bill.bill_key == bill_key))
        if bill is None:
            groups["failed"].append(
                VoteReconciliationItem(
                    bill_key, None, None, "failed", "bill key not found"
                )
            )
            continue
        actions = list(
            db.scalars(
                select(BillAction)
                .where(
                    BillAction.bill_id == bill.id,
                    BillAction.roll_call_text.op("~")(r"^\s*\d+\s*-\s*\d+\s*$"),
                )
                .order_by(BillAction.action_number.asc())
            ).all()
        )
        if not actions:
            groups["unchanged"].append(
                VoteReconciliationItem(
                    bill_key,
                    None,
                    None,
                    "unchanged",
                    "no current roll-call action",
                )
            )
            continue
        for action in actions:
            chamber = db.get(Chamber, action.chamber_id) if action.chamber_id else None
            if chamber is None:
                groups["rejected"].append(
                    VoteReconciliationItem(
                        bill_key,
                        None,
                        action.action_number,
                        "rejected",
                        "roll-call action has no chamber",
                        bill_action_id=str(action.id),
                    )
                )
                continue
            if leading_chamber(action.action_text) not in (None, chamber.slug):
                groups["unchanged"].append(
                    VoteReconciliationItem(
                        bill_key,
                        None,
                        action.action_number,
                        "unchanged",
                        "cross-chamber copy is preserved without a second vote",
                    )
                )
                continue
            events = list(
                db.scalars(
                    select(VoteEvent)
                    .where(VoteEvent.bill_action_id == action.id)
                    .order_by(VoteEvent.id.asc())
                ).all()
            )
            if len(events) > 1:
                groups["rejected"].append(
                    VoteReconciliationItem(
                        bill_key,
                        None,
                        action.action_number,
                        "rejected",
                        f"bill action has {len(events)} saved roll calls",
                        bill_action_id=str(action.id),
                        acting_chamber=chamber.slug,
                    )
                )
                continue
            event = events[0] if events else None
            selected_work.append((bill, action, chamber, event))
            seen_action_ids.add(action.id)
            if event is not None:
                seen_event_ids.add(event.id)

    for event_id in _sweep_event_ids(db, limit=safety_sweep_limit, now=now):
        if event_id not in seen_event_ids:
            event = db.get(VoteEvent, event_id)
            if event is None or event.bill_action_id in seen_action_ids:
                continue
            bill = db.get(Bill, event.bill_id)
            action = db.get(BillAction, event.bill_action_id)
            chamber = db.get(Chamber, event.chamber_id)
            if bill is None or action is None or chamber is None:
                groups["rejected"].append(
                    VoteReconciliationItem(
                        getattr(bill, "bill_key", str(event.bill_id)),
                        str(event.id),
                        getattr(action, "action_number", None),
                        "rejected",
                        "saved roll call is not linked to a complete bill action",
                        bill_action_id=str(action.id) if action is not None else None,
                    )
                )
                continue
            selected_work.append((bill, action, chamber, event))
            seen_event_ids.add(event_id)
            seen_action_ids.add(action.id)

    house_cache: dict[str, Any] = {}
    senate_cache: dict[str, Any] = {}
    legislator_indexes: dict[
        tuple[Any, Any], dict[tuple[str, tuple[str, ...]], list[Any]]
    ] = {}

    for bill, action, chamber, event in selected_work:
        item_args = (
            bill.bill_key,
            str(event.id) if event is not None else None,
            action.action_number,
        )
        try:
            parsed_vote = _source_vote_for_action(
                action,
                bill,
                chamber,
                source_session=source_session,
                house_cache=house_cache,
                senate_cache=senate_cache,
                saved_event=event,
            )
        except Exception as exc:  # noqa: BLE001
            groups["failed"].append(
                VoteReconciliationItem(
                    *item_args,
                    "failed",
                    f"source read failed: {type(exc).__name__}: {exc}",
                )
            )
            continue
        if parsed_vote is None:
            groups["rejected"].append(
                VoteReconciliationItem(
                    *item_args,
                    "rejected",
                    "official roll call did not match uniquely",
                    bill_action_id=str(action.id),
                    acting_chamber=chamber.slug,
                )
            )
            continue
        validated, rejection = _validate_complete_vote(
            db,
            parsed_vote=parsed_vote,
            action=action,
            bill=bill,
            chamber=chamber,
            legislator_indexes=legislator_indexes,
        )
        if validated is None:
            groups["rejected"].append(
                VoteReconciliationItem(
                    *item_args,
                    "rejected",
                    rejection,
                    bill_action_id=str(action.id),
                    acting_chamber=chamber.slug,
                )
            )
            continue
        saved_records = (
            list(
                db.scalars(
                    select(VoteRecord)
                    .where(VoteRecord.vote_event_id == event.id)
                    .order_by(VoteRecord.sort_order.asc())
                ).all()
            )
            if event is not None
            else []
        )
        if event is not None and _saved_vote_signature(
            event, saved_records
        ) == _validated_vote_signature(validated):
            groups["unchanged"].append(VoteReconciliationItem(*item_args, "unchanged"))
            continue
        if dry_run:
            groups["updated"].append(
                VoteReconciliationItem(
                    *item_args, "updated", "dry run; no rows written"
                )
            )
            continue

        old_legislator_ids = {record.legislator_id for record in saved_records}
        new_legislator_ids = {record[0] for record in validated.records}
        try:
            with db.begin_nested():
                if event is None:
                    event = VoteEvent(
                        bill_id=bill.id,
                        bill_action_id=action.id,
                        chamber_id=chamber.id,
                        yes_count=validated.yes_count,
                        no_count=validated.no_count,
                    )
                    db.add(event)
                    db.flush()
                event.motion_text = validated.motion_text
                event.result_text = validated.result_text
                event.occurred_at = validated.occurred_at
                event.official_url = validated.official_url
                event.yes_count = validated.yes_count
                event.no_count = validated.no_count
                _replace_vote_records(db, event, validated.records)
                db.flush()
                _refresh_vote_counts(
                    db,
                    bill_id=bill.id,
                    session_id=bill.session_id,
                    affected_legislator_ids=old_legislator_ids | new_legislator_ids,
                )
            stage_source_clearing(db, "legislative")
            db.commit()
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            groups["failed"].append(
                VoteReconciliationItem(
                    *item_args,
                    "failed",
                    f"atomic replacement failed: {type(exc).__name__}: {exc}",
                )
            )
            continue
        groups["updated"].append(
            VoteReconciliationItem(
                bill.bill_key,
                str(event.id),
                action.action_number,
                "updated",
            )
        )

    return VoteReconciliationReport(
        updated=tuple(groups["updated"]),
        unchanged=tuple(groups["unchanged"]),
        rejected=tuple(groups["rejected"]),
        failed=tuple(groups["failed"]),
    )


def _incomplete_house_vote_work(
    db: Session,
    *,
    max_missing: int = 4,
    event_ids: Sequence[Any] | None = None,
) -> list[tuple[Any, Any, Any, Any]]:
    if max_missing < 1:
        raise ValueError("max_missing must be at least 1")
    saved_count = (
        select(func.count(VoteRecord.id))
        .where(VoteRecord.vote_event_id == VoteEvent.id)
        .correlate(VoteEvent)
        .scalar_subquery()
    )
    missing_count = VoteEvent.yes_count + VoteEvent.no_count - saved_count
    work_query = (
        select(Bill, BillAction, Chamber, VoteEvent)
        .join(VoteEvent, VoteEvent.bill_id == Bill.id)
        .join(BillAction, BillAction.id == VoteEvent.bill_action_id)
        .join(Chamber, Chamber.id == VoteEvent.chamber_id)
        .where(
            Chamber.slug == "house",
            missing_count >= 1,
            missing_count <= max_missing,
        )
        .order_by(Bill.bill_key.asc(), BillAction.action_number.asc())
    )
    if event_ids is not None:
        work_query = work_query.where(VoteEvent.id.in_(event_ids))
    return list(db.execute(work_query).all())


def backup_incomplete_vote_records(
    db: Session,
    *,
    max_missing: int = 4,
    event_ids: Sequence[Any] | None = None,
) -> dict[str, object]:
    """Capture every saved row the additive repair inspects before it writes."""
    events = []
    for bill, action, chamber, event in _incomplete_house_vote_work(
        db,
        max_missing=max_missing,
        event_ids=event_ids,
    ):
        records = list(
            db.scalars(
                select(VoteRecord)
                .where(VoteRecord.vote_event_id == event.id)
                .order_by(VoteRecord.sort_order.asc())
            ).all()
        )
        events.append(
            {
                "bill_key": bill.bill_key,
                "action_number": action.action_number,
                "chamber": chamber.slug,
                "event": {
                    "id": str(event.id),
                    "yes_count": event.yes_count,
                    "no_count": event.no_count,
                    "records": [
                        {
                            "id": str(record.id),
                            "legislator_id": str(record.legislator_id),
                            "vote_value": record.vote_value.value,
                            "sort_order": record.sort_order,
                        }
                        for record in records
                    ],
                },
            }
        )
    return {"events": events, "max_missing": max_missing}


def repair_incomplete_vote_records(
    db: Session,
    *,
    dry_run: bool,
    allowed_legislator_ids: set[Any],
    source_session: Any | None = None,
    max_missing: int = 4,
    event_ids: Sequence[Any] | None = None,
) -> IncompleteVoteRepairReport:
    """Add only official, fully resolved omissions to existing House roll calls.

    This deliberately cannot replace a roll call, change its tally, or touch a
    saved member vote. It is the narrow production repair for #540's 4 missing
    roster identities after the broad full-corpus rewrite was ruled out.
    """
    work = _incomplete_house_vote_work(
        db,
        max_missing=max_missing,
        event_ids=event_ids,
    )
    groups: dict[str, list[VoteReconciliationItem]] = {
        "updated": [],
        "rejected": [],
        "failed": [],
    }
    records_added = 0
    house_cache: dict[str, Any] = {}
    legislator_indexes: dict[
        tuple[Any, Any], dict[tuple[str, tuple[str, ...]], list[Any]]
    ] = {}

    for bill, action, chamber, event in work:
        item_args = (bill.bill_key, str(event.id), action.action_number)
        if leading_chamber(action.action_text) not in (None, chamber.slug):
            groups["rejected"].append(
                VoteReconciliationItem(
                    *item_args,
                    "rejected",
                    "saved roll call belongs to a different acting chamber",
                )
            )
            continue
        try:
            parsed_vote = _source_vote_for_action(
                action,
                bill,
                chamber,
                source_session=source_session,
                house_cache=house_cache,
                senate_cache={},
                saved_event=event,
            )
        except Exception as exc:  # noqa: BLE001
            groups["failed"].append(
                VoteReconciliationItem(
                    *item_args,
                    "failed",
                    f"source read failed: {type(exc).__name__}: {exc}",
                )
            )
            continue
        if parsed_vote is None:
            groups["rejected"].append(
                VoteReconciliationItem(
                    *item_args,
                    "rejected",
                    "unsupported bill session"
                    if legislature_number(bill.bill_key) is None
                    else "official roll call did not match uniquely",
                )
            )
            continue
        validated, rejection = _validate_complete_vote(
            db,
            parsed_vote=parsed_vote,
            action=action,
            bill=bill,
            chamber=chamber,
            legislator_indexes=legislator_indexes,
        )
        if validated is None:
            groups["rejected"].append(
                VoteReconciliationItem(*item_args, "rejected", rejection)
            )
            continue
        if (event.yes_count, event.no_count) != (
            validated.yes_count,
            validated.no_count,
        ):
            groups["rejected"].append(
                VoteReconciliationItem(
                    *item_args,
                    "rejected",
                    "official tally differs; additive repair cannot change it",
                )
            )
            continue

        saved_records = list(
            db.scalars(
                select(VoteRecord)
                .where(VoteRecord.vote_event_id == event.id)
                .order_by(VoteRecord.sort_order.asc())
            ).all()
        )
        official_by_legislator = {
            legislator_id: (value, sort_order)
            for legislator_id, value, sort_order in validated.records
        }
        conflict = next(
            (
                record
                for record in saved_records
                if record.legislator_id not in official_by_legislator
                or official_by_legislator[record.legislator_id][0] != record.vote_value
            ),
            None,
        )
        if conflict is not None:
            groups["rejected"].append(
                VoteReconciliationItem(
                    *item_args,
                    "rejected",
                    "a saved member vote conflicts with the complete official list",
                )
            )
            continue
        saved_legislator_ids = {record.legislator_id for record in saved_records}
        additions = [
            record
            for record in validated.records
            if record[0] not in saved_legislator_ids
            and record[0] in allowed_legislator_ids
        ]
        if not additions:
            continue
        records_added += len(additions)
        if dry_run:
            groups["updated"].append(
                VoteReconciliationItem(
                    *item_args,
                    "updated",
                    f"dry run; would add {len(additions)} missing member votes",
                )
            )
            continue

        try:
            with db.begin_nested():
                next_sort_order = max(
                    (record.sort_order for record in saved_records), default=0
                )
                for offset, (legislator_id, value, _official_order) in enumerate(
                    additions, start=1
                ):
                    db.add(
                        VoteRecord(
                            vote_event_id=event.id,
                            legislator_id=legislator_id,
                            vote_value=value,
                            sort_order=next_sort_order + offset,
                        )
                    )
                db.flush()
                _refresh_vote_counts(
                    db,
                    bill_id=bill.id,
                    session_id=bill.session_id,
                    affected_legislator_ids={row[0] for row in additions},
                )
            stage_source_clearing(db, "legislative")
            db.commit()
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            records_added -= len(additions)
            groups["failed"].append(
                VoteReconciliationItem(
                    *item_args,
                    "failed",
                    f"atomic addition failed: {type(exc).__name__}: {exc}",
                )
            )
            continue
        groups["updated"].append(
            VoteReconciliationItem(
                *item_args,
                "updated",
                f"added {len(additions)} missing member votes",
            )
        )

    return IncompleteVoteRepairReport(
        updated=tuple(groups["updated"]),
        rejected=tuple(groups["rejected"]),
        failed=tuple(groups["failed"]),
        records_added=records_added,
    )


def backfill_votes(
    db: Session,
    *,
    limit: int | None,
    dry_run: bool,
    only_missing: bool = False,
    bill: str | None = None,
    source_session: Any | None = None,
) -> BackfillStats:
    query = (
        select(BillAction)
        .join(Bill, Bill.id == BillAction.bill_id)
        .where(BillAction.roll_call_text.op("~")(r"^\s*\d+\s*-\s*\d+\s*$"))
    )
    # Single-bill filter (e.g. "HF1141") for targeted re-ingest / verification.
    if bill:
        match = re.match(r"^\s*([HS]F)\s*0*(\d+)\s*$", bill, flags=re.I)
        if not match:
            raise SystemExit(f"--bill must look like 'HF1141', got: {bill!r}")
        query = query.where(
            Bill.file_type == match.group(1).upper(),
            Bill.file_number == int(match.group(2)),
        )
    # Incremental mode: skip roll-call actions that already have a vote event, so
    # a re-run only fills the gap (keeps the corpus current without re-fetching
    # and rewriting the events that are already ingested).
    if only_missing:
        query = query.where(
            ~select(VoteEvent.id)
            .where(VoteEvent.bill_action_id == BillAction.id)
            .exists()
        )
    actions = db.scalars(
        query.order_by(
            Bill.file_type.asc(), Bill.file_number.asc(), BillAction.action_number.asc()
        ).limit(limit)
    ).all()
    stats = {
        "actions_seen": 0,
        "events_created": 0,
        "records_created": 0,
        "no_source_match": 0,
        "ambiguous_or_missing_names": 0,
        "write_errors": 0,
        "source_errors": 0,
        "cross_chamber_mirror": 0,
    }
    house_cache: dict[str, Any] = {}
    senate_cache: dict[str, Any] = {}
    legislator_indexes: dict[
        tuple[Any, Any], dict[tuple[str, tuple[str, ...]], list[Any]]
    ] = {}

    for action in actions:
        stats["actions_seen"] += 1
        try:
            bill = db.get(Bill, action.bill_id)
            chamber = db.get(Chamber, action.chamber_id) if action.chamber_id else None
            counts = parse_roll_call(action.roll_call_text)
            if bill is None or chamber is None or counts is None:
                stats["no_source_match"] += 1
                continue
            # Cross-chamber mirror: one chamber's journal records the other
            # chamber's conference-committee repassage as an action on this bill
            # (e.g. "Senate adopted conference committee report, bill repassed"
            # under the House side). The member-level roll call is ingested from
            # the acting chamber's own action, so skip the mirror -- ingesting it
            # would double-count an already-recorded roll call.
            if leading_chamber(action.action_text) not in (None, chamber.slug):
                stats["cross_chamber_mirror"] += 1
                continue

            parsed_vote = _source_vote_for_action(
                action,
                bill,
                chamber,
                source_session=source_session,
                house_cache=house_cache,
                senate_cache=senate_cache,
            )
        except Exception as exc:  # noqa: BLE001
            stats["source_errors"] += 1
            bill_key = getattr(
                db.get(Bill, action.bill_id), "bill_key", str(action.bill_id)
            )
            print(
                f"source error: {bill_key} action {action.action_number}: {type(exc).__name__}: {exc}"
            )
            continue

        if parsed_vote is None:
            stats["no_source_match"] += 1
            print(
                f"no match: {bill.bill_key} action {action.action_number} {chamber.slug} {action.roll_call_text} pg {action.journal_page}"
            )
            continue

        # Validate before previewing or touching an event. A partial event
        # would make the next only-missing scan skip these still-owed votes.
        try:
            validated, rejection = _validate_complete_vote(
                db,
                parsed_vote=parsed_vote,
                action=action,
                bill=bill,
                chamber=chamber,
                legislator_indexes=legislator_indexes,
            )
            if validated is None:
                stats["ambiguous_or_missing_names"] += 1
                reason = (rejection or "incomplete member list").split(":", 1)[0]
                print(
                    f"unverified vote: {bill.bill_key} action {action.action_number}: {reason}"
                )
                continue
            if dry_run:
                stats["events_created"] += 1
                stats["records_created"] += len(validated.records)
                continue

            # Serialize writers of this action and recheck after reading the
            # source. A disappeared or changed action needs a fresh attribution.
            owned_action = db.scalar(
                select(BillAction.id)
                .where(
                    BillAction.id == action.id,
                    BillAction.bill_id == bill.id,
                    BillAction.chamber_id == chamber.id,
                    BillAction.action_text == action.action_text,
                    BillAction.action_at == action.action_at,
                    BillAction.journal_page == action.journal_page,
                    BillAction.roll_call_text == action.roll_call_text,
                )
                .with_for_update()
            )
            if owned_action is None:
                stats["no_source_match"] += 1
                print(f"stale action: {bill.bill_key} action {action.action_number}")
                continue

            events = db.scalars(
                select(VoteEvent)
                .where(VoteEvent.bill_action_id == action.id)
                .with_for_update()
            ).all()
            if len(events) > 1:
                stats["no_source_match"] += 1
                print(
                    f"multiple saved roll calls: {bill.bill_key} action {action.action_number}"
                )
                db.rollback()
                continue
            if events and only_missing:
                db.rollback()
                continue

            event = (
                events[0]
                if events
                else VoteEvent(
                    bill_id=bill.id,
                    bill_action_id=action.id,
                    chamber_id=chamber.id,
                    yes_count=validated.yes_count,
                    no_count=validated.no_count,
                )
            )
            affected_members = {member for member, _, _ in validated.records}
            if not events:
                db.add(event)
            else:
                affected_members.update(
                    db.scalars(
                        select(VoteRecord.legislator_id).where(
                            VoteRecord.vote_event_id == event.id
                        )
                    )
                )
            event.motion_text = validated.motion_text
            event.result_text = validated.result_text
            event.occurred_at = validated.occurred_at
            event.official_url = validated.official_url
            event.yes_count = validated.yes_count
            event.no_count = validated.no_count
            db.flush()
            _replace_vote_records(db, event, validated.records)
            db.flush()
            _refresh_vote_counts(
                db,
                bill_id=bill.id,
                session_id=bill.session_id,
                affected_legislator_ids=affected_members,
            )
            stage_source_clearing(db, "legislative")
            db.commit()
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            stats["write_errors"] += 1
            print(
                f"write error: {bill.bill_key} action {action.action_number}: {type(exc).__name__}: {exc}"
            )
            continue

        stats["events_created"] += 1
        stats["records_created"] += len(validated.records)

    return BackfillStats(**stats)


def write_json_report(path: Path, payload: dict[str, Any]) -> None:
    """Replace a machine-readable report only after its full JSON is ready."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    ) as handle:
        temporary = Path(handle.name)
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
    temporary.replace(path)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Backfill structured vote events and vote records from official roll-call sources."
    )
    database_selection = parser.add_mutually_exclusive_group()
    database_selection.add_argument(
        "--database-url",
        default=None,
    )
    database_selection.add_argument(
        "--target",
        choices=("local", "production"),
        default=None,
        help="Name the database for a saved-vote check: local or production.",
    )
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--write",
        action="store_true",
        help="Write saved-vote corrections. Without this, reconciliation is read-only.",
    )
    parser.add_argument(
        "--only-missing",
        action="store_true",
        help="Only process roll-call actions that have no vote event yet.",
    )
    parser.add_argument(
        "--bill",
        default=None,
        help="Restrict to a single bill, e.g. 'HF1141' (for targeted re-ingest).",
    )
    parser.add_argument(
        "--bill-key",
        action="append",
        default=[],
        help=(
            "Recheck saved roll calls for one exact stored bill key. Repeat for "
            "several keys, e.g. --bill-key 94-2025-HF1141."
        ),
    )
    parser.add_argument(
        "--safety-sweep-limit",
        type=int,
        default=0,
        help="Recheck this many saved roll calls in the deterministic daily sweep.",
    )
    parser.add_argument(
        "--report-path",
        type=Path,
        default=None,
        help="Atomically save the reconciliation report as JSON.",
    )
    args = parser.parse_args(argv)
    reconciliation_requested = bool(args.bill_key or args.safety_sweep_limit)
    if reconciliation_requested and args.target is None:
        parser.error("saved-vote reconciliation requires --target local or production")
    if args.write and args.dry_run:
        parser.error("--write and --dry-run cannot be combined")
    if args.write and not reconciliation_requested:
        parser.error("--write is only used by saved-vote reconciliation")
    database_url = (
        database_url_for_target(args.target)
        if args.target is not None
        else normalize_database_url(
            args.database_url
            or os.environ.get("DATABASE_URL")
            or supabase_database_url()
            or get_database_url()
        )
    )
    engine = create_engine(
        database_url,
        pool_pre_ping=True,
        connect_args=NO_PREPARED_STATEMENTS,
    )
    with Session(engine) as db:
        if reconciliation_requested:
            if args.only_missing or args.bill:
                raise SystemExit(
                    "saved-vote reconciliation cannot be combined with --only-missing or --bill"
                )
            if args.safety_sweep_limit < 0:
                raise SystemExit("--safety-sweep-limit cannot be negative")
            report = reconcile_saved_votes(
                db,
                bill_keys=args.bill_key,
                safety_sweep_limit=args.safety_sweep_limit,
                dry_run=not args.write,
                source_session=rate_limited_source_session(engine, target=args.target),
            )
            payload = {
                "target": args.target,
                "write": args.write,
                **report.to_dict(),
            }
            print(json.dumps(payload, indent=2, sort_keys=True))
            if args.report_path is not None:
                write_json_report(args.report_path, payload)
            if report.rejected or report.failed:
                return 1
        else:
            if args.report_path is not None:
                parser.error("--report-path is only used by saved-vote reconciliation")
            stats = backfill_votes(
                db,
                limit=args.limit,
                dry_run=args.dry_run,
                only_missing=args.only_missing,
                bill=args.bill,
                source_session=rate_limited_source_session(
                    engine, target=args.target or "local"
                ),
            )
            print(stats)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
