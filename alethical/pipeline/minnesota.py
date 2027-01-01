from __future__ import annotations

import hashlib
import html
import re
import sys
import time
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from html.parser import HTMLParser
from typing import Any, Iterable
from urllib.parse import urljoin, urlsplit

import requests
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.orm import Session

from alethical.pipeline.http_text import response_text
from alethical.db.schema import load_schema
from alethical.monitoring import capture_operational_error
from alethical.pipeline.roster_pdf import (
    ReconcileReport,
    RosterMember,
    fetch_roster_pdf_text,
    name_matches,
    parse_roster_pdf,
    roster_is_election_list,
    validate_roster_biennium,
)
from alethical.pipeline.bill_action_committees import (
    resolve as resolve_action_committee,
)
from alethical.pipeline.sessions import (
    CURRENT_SESSION_SLUG,
    DEFAULT_SESSION_CODE,
    build_bill_key,
    parse_session_code,
    session_definition,
    special_session_number,
)

USER_AGENT = "Alethical Minnesota Ingest/0.1"
TIMEOUT = 30
MAX_RETRIES = 3
DIV_TAG_RE = re.compile(r"</?div\b[^>]*>", re.I)
REFERENCE_DATA_LOCK_KEY = 610312263001
DISTRICT_LOCK_KEY = 610312263002
LEGISLATOR_LOCK_KEY = 610312263003

schema = load_schema()
ArtifactType = schema.ArtifactType
Bill = schema.Bill
BillAction = schema.BillAction
BillStats = schema.BillStats
BillVersion = schema.BillVersion
BillVersionAppendixReference = schema.BillVersionAppendixReference
BillVersionSection = schema.BillVersionSection
AIEnrichment = schema.AIEnrichment
Chamber = schema.Chamber
ChamberType = schema.ChamberType
Committee = schema.Committee
CommitteeMembership = schema.CommitteeMembership
District = schema.District
IngestionRun = schema.IngestionRun
IngestionStatus = schema.IngestionStatus
Jurisdiction = schema.Jurisdiction
LegislativeSession = schema.LegislativeSession
Legislator = schema.Legislator
LegislatorServicePeriod = schema.LegislatorServicePeriod
LegislatorStats = schema.LegislatorStats
RagChunk = schema.RagChunk
RagChunkEmbedding = schema.RagChunkEmbedding
RagSectionDocument = schema.RagSectionDocument
SessionType = schema.SessionType
SourceArtifact = schema.SourceArtifact
Sponsorship = schema.Sponsorship
SponsorshipRole = schema.SponsorshipRole
VoteEvent = schema.VoteEvent
VoteRecord = schema.VoteRecord


class MinnesotaIngestionError(RuntimeError):
    pass


class DatedActionWindowCapped(MinnesotaIngestionError):
    """A dated search could not verify all rows for one day."""

    def __init__(self, day: date):
        super().__init__(
            "Official dated-action search reached its single-day cap; full reconciliation remains due"
        )
        self.day = day


class BillRefreshRejected(MinnesotaIngestionError):
    """A source response that would shrink already-stored bill facts.

    ``needs_issue`` stays false for the first thin response because callers may
    retry it. It turns true only when that second fetch also fails the guard.
    The scheduled refresh in #1323 can therefore open one issue from the batch
    result without reporting a one-off source glitch.
    """

    def __init__(
        self,
        bill_key: str,
        drops: dict[str, dict[str, int]],
        *,
        needs_issue: bool = False,
        reason: str = "one fetch was thinner than the stored bill",
    ) -> None:
        self.bill_key = bill_key
        self.drops = drops
        self.needs_issue = needs_issue
        self.reason = reason
        fields = ", ".join(sorted(drops))
        super().__init__(
            f"Refused refresh for {bill_key}: fetched fewer {fields}; {self.reason}"
        )

    def report(self) -> dict[str, Any]:
        return {
            "bill_key": self.bill_key,
            "drops": self.drops,
            "needs_issue": self.needs_issue,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class BillTarget:
    chamber: str
    bill_number: str
    session_code: str = DEFAULT_SESSION_CODE
    status_xml_uri: str | None = None
    latest_text_html_uri: str | None = None


@dataclass(frozen=True)
class BillSourcePayload:
    canonical: dict[str, Any]
    bill_text: dict[str, Any]
    xml_artifact: Any
    html_artifact: Any


@dataclass(frozen=True)
class BillIngestionResult:
    bill: Any
    public_text_changed: bool
    summary_source_changed: bool = False
    summary_request_id: uuid.UUID | None = None


@dataclass
class MergeReport:
    """Outcome of merging duplicate bill-author rows into their roster row.

    Every member historically had two Legislator rows: the roster row shown in
    the directory (external_key = profile URL, real district) and a bill-author
    row (external_key = the bare numeric member key, a "*-unknown" placeholder
    district) carrying every Sponsorship. This merges each author row into its
    roster row (#302); ``orphans`` are author rows with no roster match (former
    or non-current members), left untouched.
    """

    merged_pairs: int
    sponsorships_moved: int
    # (external_key, full_name) author rows with no roster match — left as-is
    orphans: list[tuple[str, str]]
    dry_run: bool

    def summary(self) -> str:
        verb = "would merge" if self.dry_run else "merged"
        lines = [
            f"Legislator merge: {verb} {self.merged_pairs} author row(s) into "
            f"their roster row, moving {self.sponsorships_moved} sponsorship(s); "
            f"{len(self.orphans)} author row(s) had no roster match (left as-is)."
        ]
        for external_key, name in self.orphans:
            lines.append(f"  ! orphan (no roster match): {name} [{external_key}]")
        return "\n".join(lines)


# Session number, year and special-session number embedded in a bill's status XML
# URI, e.g. https://api.revisor.mn.gov/bills/v1/94/2025/0/HF/2136/ — the third
# segment is 0 for a regular session and N for the Nth special session, matching
# the SESSION_TYPE the canonical XML reports (#746).
STATUS_URI_SESSION_RE = re.compile(r"/bills/v1/(\d+)/(\d{4})/(\d+)/")


@dataclass(frozen=True)
class BillSearchResult:
    chamber: str
    file_type: str
    file_number: int
    description: str
    status_xml_uri: str
    latest_text_html_uri: str
    session_code: str = DEFAULT_SESSION_CODE

    @property
    def bill_key(self) -> str:
        # The Revisor search returns the whole biennium regardless of the year in
        # the search session code (verified Jul 2026: a 0942026 search still lists
        # carried-over 2025 bills, and 0942025 lists 2026 introductions), so the
        # search code cannot identify a bill's session year. The bill's own status
        # URI can — and it matches the SESSION_NUMBER/SESSION_YEAR the canonical
        # XML parse keys the bill with, keeping only-missing dedup accurate.
        match = STATUS_URI_SESSION_RE.search(self.status_xml_uri)
        if match:
            session_number, year = int(match.group(1)), int(match.group(2))
            special = int(match.group(3))
        else:
            session_number, year = parse_session_code(self.session_code)
            special = special_session_number(self.session_code)
        return build_bill_key(
            session_number, year, self.file_type, self.file_number, special
        )

    @property
    def target(self) -> BillTarget:
        return BillTarget(
            chamber=self.chamber,
            bill_number=str(self.file_number),
            session_code=self.session_code,
            status_xml_uri=self.status_xml_uri,
            latest_text_html_uri=self.latest_text_html_uri,
        )


def http_session() -> requests.Session:
    sess = requests.Session()
    sess.headers.update({"User-Agent": USER_AGENT})
    return sess


def normalize_space(value: str, *, keep_change_markers: bool = False) -> str:
    value = html.unescape(value)
    value = value.replace("\xa0", " ")
    value = re.sub(r"<br\s*/?>", "\n", value, flags=re.I)
    value = re.sub(r"</(p|div|h\d|li|tr|blockquote)>", "\n", value, flags=re.I)
    value = re.sub(r"<[^>]+>", "", value)
    if not keep_change_markers:
        # The Revisor marks an amendment's added run with screen-reader-only
        # "new text begin/end" words and its removed run with "deleted text
        # begin/end". Dropping the added pair while keeping the removed one is
        # what `BillVersionSection.raw_text` has always stored, and two paid
        # caches key off that exact text: every section's embedding
        # (`rag_ingest.py` hashes raw_text) and every bill's AI summary
        # (`ai_enrichment.source_version_hash` does too). Changing it here would
        # invalidate both and re-run two corpus-wide paid jobs. So the added
        # marks are recovered on the structured path instead — see
        # `parse_section_blocks` and #741 — and this default is left alone.
        value = value.replace("new text begin", "").replace("new text end", "")
    value = re.sub(r"[ \t]+", " ", value)
    value = re.sub(r"\n{2,}", "\n\n", value)
    return value.strip()


def slugify(value: str) -> str:
    return "-".join(
        "".join(ch.lower() if ch.isalnum() else " " for ch in value).split()
    )


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def extract(pattern: str, text: str, *, flags: int = 0, default: str = "") -> str:
    match = re.search(pattern, text, flags)
    return normalize_space(match.group(1)) if match else default


def extract_all(pattern: str, text: str, *, flags: int = 0) -> list[str]:
    return [normalize_space(match) for match in re.findall(pattern, text, flags)]


def extract_attr(tag_html: str, attr: str) -> str:
    match = re.search(rf"""{attr}\s*=\s*["']([^"']+)["']""", tag_html, flags=re.I)
    return match.group(1).strip() if match else ""


def parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    value = value.strip()
    # The MN source emits action/version dates as "YYYY-MM-DD HH:MM:SS"
    # (e.g. "2025-04-30 00:00:00"); the date-only forms cover roster/profile
    # dates. Without the datetime forms every action_date parsed to None, which
    # is why the production corpus previously had no temporal signal (#328,
    # fixed here + one-time backfilled Jul 2026).
    for fmt in (
        "%m/%d/%Y",
        "%Y-%m-%d",
        "%m/%d/%y",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
        "%m/%d/%Y %H:%M:%S",
    ):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


@dataclass(frozen=True)
class _CurrentStatusCandidate:
    action: dict[str, Any]
    reached_at: datetime | None
    chamber_index: int
    terminal_priority: int


def _action_datetime(action: dict[str, Any]) -> datetime | None:
    value = action.get("action_at") or action.get("action_date")
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    return parse_datetime(str(value)) if value else None


def _candidate_order(candidate: _CurrentStatusCandidate) -> tuple[datetime, int]:
    return (
        candidate.reached_at or datetime.min.replace(tzinfo=UTC),
        candidate.chamber_index,
    )


def bill_status_text(action: dict[str, Any] | None) -> str | None:
    """The status line for a bill's current action, with what the action points at.

    The status file ends ``ACTION_TEXT`` at "referred to" or "See"; the committee
    or bill it names arrives in ``COMMITTEE_NAME`` or ``ACTION_DESCRIPTION``. Join
    them so a status never stops at a dangling word. Nothing is added when the
    record does not hold the object.
    """
    if not action:
        return None
    text = str(action.get("action_text") or "").strip()
    if not text:
        return None
    tail = re.search(r"(?:\bto|^See)$", text, re.IGNORECASE)
    if not tail:
        return text
    target = (
        action.get("action_description")
        if text.lower() == "see"
        else action.get("committee_name")
    )
    target = str(target or "").strip()
    return f"{text} {target}" if target else text


def select_current_bill_action(
    actions_by_chamber: dict[str, list[dict[str, Any]]],
) -> dict[str, Any] | None:
    """Select the bill's latest display action without mixing chamber counters.

    Minnesota numbers House and Senate actions independently. Within a chamber,
    that number is the source order. Across chambers, the newest date reached by
    each chamber is the only shared clock. An undated tail therefore carries the
    newest real date that precedes it in its own chamber, while the stored action
    date remains empty. Same-day ties use the XML chamber-block order, never the
    unrelated local action numbers.

    Veto and enactment actions are cumulative final milestones. Once one exists,
    a routine action cannot replace it as the display status. Veto keeps the same
    priority over enactment used by the bill status badge.
    """
    chamber_tails: list[_CurrentStatusCandidate] = []
    terminal_by_chamber: dict[tuple[int, int], _CurrentStatusCandidate] = {}

    for chamber_index, actions in enumerate(actions_by_chamber.values()):
        reached_at: datetime | None = None
        tail: _CurrentStatusCandidate | None = None
        ordered_actions = sorted(
            enumerate(actions),
            key=lambda item: (int(item[1].get("action_number") or 0), item[0]),
        )
        for _, action in ordered_actions:
            action_at = _action_datetime(action)
            if action_at is not None and (reached_at is None or action_at > reached_at):
                reached_at = action_at
            terminal_priority = schema.bill_action_terminal_priority(
                str(action.get("action_text") or "")
            )
            candidate = _CurrentStatusCandidate(
                action=action,
                reached_at=reached_at,
                chamber_index=chamber_index,
                terminal_priority=terminal_priority,
            )
            tail = candidate
            if terminal_priority:
                terminal_by_chamber[(chamber_index, terminal_priority)] = candidate

        if tail is not None:
            chamber_tails.append(tail)

    if terminal_by_chamber:
        highest_priority = max(
            candidate.terminal_priority for candidate in terminal_by_chamber.values()
        )
        candidates = [
            candidate
            for candidate in terminal_by_chamber.values()
            if candidate.terminal_priority == highest_priority
        ]
    else:
        candidates = chamber_tails

    selected = max(candidates, key=_candidate_order, default=None)
    return selected.action if selected is not None else None


def extract_balanced_div(html_text: str, start_index: int) -> str:
    first_tag = DIV_TAG_RE.match(html_text, start_index)
    if first_tag is None or first_tag.group(0).startswith("</"):
        raise MinnesotaIngestionError(f"Expected opening div at index {start_index}")
    if first_tag.group(0).rstrip().endswith("/>"):
        return first_tag.group(0)

    depth = 1
    for tag_match in DIV_TAG_RE.finditer(html_text, first_tag.end()):
        tag = tag_match.group(0)
        if tag.startswith("</"):
            depth -= 1
            if depth == 0:
                return html_text[start_index : tag_match.end()]
        elif not tag.rstrip().endswith("/>"):
            depth += 1

    raise MinnesotaIngestionError(
        f"Unbalanced div structure starting at index {start_index}"
    )


def locate_div_blocks(html_text: str, class_name: str) -> list[dict[str, object]]:
    pattern = re.compile(
        rf"""<div\b[^>]*class=["'][^"']*\b{re.escape(class_name)}\b[^"']*["'][^>]*>""",
        flags=re.I,
    )
    blocks: list[dict[str, object]] = []
    for match in pattern.finditer(html_text):
        block_html = extract_balanced_div(html_text, match.start())
        blocks.append(
            {
                "start": match.start(),
                "end": match.start() + len(block_html),
                "open_tag": match.group(0),
                "html": block_html,
                "id": extract_attr(match.group(0), "id"),
            }
        )
    return blocks


def _outer_div_blocks(html_text: str, class_name: str) -> list[dict[str, object]]:
    """Return matching divs that are not nested inside another matching div."""
    blocks = locate_div_blocks(html_text, class_name)
    return [
        block
        for block in blocks
        if not any(
            int(parent["start"]) < int(block["start"])
            and int(block["end"]) <= int(parent["end"])
            for parent in blocks
        )
    ]


def fetch_text(sess: requests.Session, url: str) -> str:
    last_error: Exception | None = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = sess.get(url, timeout=TIMEOUT)
            if (
                response.status_code in {429, 500, 502, 503, 504}
                and attempt < MAX_RETRIES
            ):
                time.sleep(0.5 * attempt)
                continue
            response.raise_for_status()
            return response_text(response)
        except requests.RequestException as exc:
            last_error = exc
            if attempt == MAX_RETRIES:
                break
            time.sleep(0.5 * attempt)
    raise MinnesotaIngestionError(f"Failed to fetch {url}: {last_error}")


def discover_bill(sess: requests.Session, target: BillTarget) -> dict[str, str]:
    params = {
        "body": target.chamber,
        "search": "basic",
        "session": target.session_code,
        "location": target.chamber,
        "bill": target.bill_number,
        "bill_type": "bill",
        "rev_number": "",
        "submit_bill": "GO",
        "keyword_type": "all",
        "keyword": "",
        "keyword_field_text": "1",
        "titleword": "",
        "format": "xml",
    }
    request = requests.Request(
        "GET", "https://www.revisor.mn.gov/bills/status_result.php", params=params
    ).prepare()
    xml_text = fetch_text(sess, request.url or "")
    root = ET.fromstring(xml_text)
    result = root.find(".//BILL_RESULT")
    if result is None:
        raise MinnesotaIngestionError(
            f"Bill search returned no results for {target.chamber} {target.bill_number}"
        )
    status_xml_uri = result.findtext("STATUS_XML_URI", "").strip()
    latest_text_html_uri = result.findtext("LATEST_TEXT_HTML_URI", "").strip()
    return {
        "file_type": result.findtext("FILE_TYPE", "").strip(),
        "file_number": result.findtext("FILE_NUMBER", "").strip(),
        "description": result.findtext("DESCRIPTION", "").strip(),
        "status_xml_uri": status_xml_uri
        if status_xml_uri.startswith("http")
        else f"https://{status_xml_uri}",
        "latest_text_html_uri": latest_text_html_uri
        if latest_text_html_uri.startswith("http")
        else f"https://{latest_text_html_uri}",
    }


def discover_bill_range(
    sess: requests.Session,
    *,
    chamber: str,
    bill_range: str,
    session_code: str = DEFAULT_SESSION_CODE,
) -> list[BillSearchResult]:
    params = {
        "body": chamber,
        "search": "basic",
        "session": session_code,
        "location": chamber,
        "bill": bill_range,
        "bill_type": "bill",
        "rev_number": "",
        "submit_bill": "GO",
        "keyword_type": "all",
        "keyword": "",
        "keyword_field_text": "1",
        "titleword": "",
        "format": "xml",
    }
    request = requests.Request(
        "GET", "https://www.revisor.mn.gov/bills/status_result.php", params=params
    ).prepare()
    xml_text = fetch_text(sess, request.url or "")
    return parse_bill_search_results(
        xml_text, chamber=chamber, session_code=session_code
    )


def parse_bill_search_results(
    xml_text: str, *, chamber: str, session_code: str
) -> list[BillSearchResult]:
    root = ET.fromstring(xml_text)
    if root.tag != "SEARCH_RESULTS" or root.find("API_INFO") is None:
        raise MinnesotaIngestionError(
            "Bill discovery returned an unreadable source envelope"
        )
    # Both official chamber searches return a single API_INFO element
    # when empty. An error or a new response format is not an empty list.
    if root.find(".//BILL_RESULT") is None and (
        len(root) != 1
        or not re.fullmatch(
            r"Web service API information:\s*(?:https?://)?www\.revisor\.mn\.gov/bills/service/?",
            (root[0].text or "").strip(),
        )
        or len(root[0])
        or (root.text or "").strip()
        or (root[0].tail or "").strip()
        or root.attrib
        or root[0].attrib
    ):
        raise MinnesotaIngestionError(
            "Bill discovery returned an unreadable empty response"
        )
    results = []
    for result in root.findall(".//BILL_RESULT"):
        status_xml_uri = result.findtext("STATUS_XML_URI", "").strip()
        latest_text_html_uri = result.findtext("LATEST_TEXT_HTML_URI", "").strip()
        file_number = (result.findtext("FILE_NUMBER") or "").strip()
        if not file_number.isdigit():
            raise MinnesotaIngestionError(
                "Bill discovery returned a nonnumeric file number"
            )
        results.append(
            BillSearchResult(
                chamber=chamber,
                file_type=(result.findtext("FILE_TYPE") or "").strip(),
                file_number=int(file_number),
                description=(result.findtext("DESCRIPTION") or "").strip(),
                status_xml_uri=status_xml_uri
                if status_xml_uri.startswith("http")
                else f"https://{status_xml_uri}",
                latest_text_html_uri=latest_text_html_uri
                if latest_text_html_uri.startswith("http")
                else f"https://{latest_text_html_uri}",
                session_code=session_code,
            )
        )
    return results


def discover_session_bills(
    sess: requests.Session,
    *,
    session_code: str = DEFAULT_SESSION_CODE,
    max_bill_number: int = 6000,
    chunk_size: int = 500,
) -> list[BillSearchResult]:
    seen: dict[tuple[str, int], BillSearchResult] = {}
    for chamber in ("House", "Senate"):
        for start in range(1, max_bill_number + 1, chunk_size):
            end = min(start + chunk_size - 1, max_bill_number)
            for result in discover_bill_range(
                sess,
                chamber=chamber,
                bill_range=f"{start}-{end}",
                session_code=session_code,
            ):
                seen[(result.file_type, result.file_number)] = result
    return sorted(seen.values(), key=lambda item: (item.file_type, item.file_number))


def _bill_links_match(item: BillSearchResult, session_code: str) -> bool:
    """Both official links must identify this file in the same mapped session.

    Regular searches return both years. A special session can reuse a file
    number from the same year, but never the same path.
    """
    definition = session_definition(session_code)
    special = special_session_number(session_code)
    for year in range(definition.year_start, definition.year_end + 1):
        path = f"{definition.session_number}/{year}/{special}/{item.file_type}/{item.file_number}/"
        if item.status_xml_uri == f"https://api.revisor.mn.gov/bills/v1/{path}":
            return (
                item.latest_text_html_uri
                == f"https://www.revisor.mn.gov/bills/{path}versions/latest/"
            )
    return False


def discover_complete_session_bills(
    sess: requests.Session, *, session_code: str = DEFAULT_SESSION_CODE
) -> list[BillSearchResult]:
    """Split capped source ranges until each response is demonstrably below its cap.

    The official XML search returns at most 500 rows, observed 2026-10-07.
    Splitting capped ranges avoids relying on response order or bill numbering
    continuity. 99,999 is a safety ceiling, not a claim of unlimited coverage.
    """
    cap, ceiling = 500, 99_999
    found: dict[str, BillSearchResult] = {}
    seen_in_capped_ranges: set[str] = set()
    for chamber, file_type in (("House", "HF"), ("Senate", "SF")):
        pending = [(1, ceiling)]
        while pending:
            start, end = pending.pop()
            rows = discover_bill_range(
                sess,
                chamber=chamber,
                bill_range=f"{start}-{end}",
                session_code=session_code,
            )
            numbers = [item.file_number for item in rows]
            if len(numbers) != len(set(numbers)) or any(
                item.file_type != file_type
                or not start <= item.file_number <= end
                or not _bill_links_match(item, session_code)
                for item in rows
            ):
                raise MinnesotaIngestionError(
                    "Bill discovery returned invalid or duplicate identities"
                )
            if ceiling in numbers:
                raise MinnesotaIngestionError(
                    "Bill discovery reached its safety ceiling"
                )
            if len(rows) >= cap:
                if end - start + 1 < cap:
                    raise MinnesotaIngestionError(
                        "Bill discovery exceeded its range size"
                    )
                seen_in_capped_ranges.update(item.bill_key for item in rows)
                middle = (start + end) // 2
                pending.extend(((middle + 1, end), (start, middle)))
            else:
                found.update((item.bill_key, item) for item in rows)
    # A capped result still proves these bills were listed. If a narrower
    # read loses one, the source changed or returned a partial inventory.
    if omitted := seen_in_capped_ranges - found.keys():
        raise MinnesotaIngestionError(
            f"Bill discovery omitted {len(omitted)} bills seen in wider ranges"
            f" (first: {min(omitted)})"
        )
    return sorted(found.values(), key=lambda item: (item.file_type, item.file_number))


def discover_recent_action_bills(
    sess: requests.Session, *, session_code: str, start: date, end: date
) -> list[BillSearchResult]:
    """Read both official dated-action searches, splitting capped date windows.

    The source warns that undated actions are omitted. This is a scoped fast path,
    never a replacement for complete inventory and status/text reconciliation.
    """
    definition = session_definition(session_code)
    if start > end or (end - start).days > 31:
        raise ValueError("Action discovery requires a bounded date window")
    found: dict[str, BillSearchResult] = {}
    for chamber in ("House", "Senate"):
        view: dict[str, BillSearchResult] = {}
        pending = [(start, end)]
        while pending:
            left, right = pending.pop()
            params = {
                "body": chamber,
                "search": "advanced",
                "session": session_code,
                "search_type": "andor",
                "biennium[]": f"LS{definition.session_number}",
                "action[]": "",
                "fromDate": left.strftime("%m/%d/%y"),
                "toDate": right.strftime("%m/%d/%y"),
                "submit_advanced": "GO",
                "format": "xml",
            }
            request = requests.Request(
                "GET",
                "https://www.revisor.mn.gov/bills/status_result.php",
                params=params,
            ).prepare()
            rows = parse_bill_search_results(
                fetch_text(sess, request.url or ""),
                chamber=chamber,
                session_code=session_code,
            )
            if len(rows) >= 500:
                if left == right:
                    raise DatedActionWindowCapped(left)
                middle = left + timedelta(days=(right - left).days // 2)
                pending.extend(((left, middle), (middle + timedelta(days=1), right)))
                continue
            for item in rows:
                match = re.fullmatch(
                    r"https://api\.revisor\.mn\.gov/bills/v1/(\d+)/(\d{4})/(\d+)/(HF|SF|HR|SR|HC|SC)/(\d+)/",
                    item.status_xml_uri,
                )
                if (
                    match is None
                    or int(match[1]) != definition.session_number
                    or match[4] != item.file_type
                    or int(match[5]) != item.file_number
                    or not item.latest_text_html_uri.startswith(
                        "https://www.revisor.mn.gov/bills/"
                    )
                ):
                    raise MinnesotaIngestionError(
                        "Action discovery returned an invalid official bill identity"
                    )
                mapped_code = f"{int(match[3])}{int(match[1]):02d}{match[2]}"
                if not _bill_links_match(item, mapped_code):
                    raise MinnesotaIngestionError(
                        "Status and text links disagree: invalid official bill identity"
                    )
                # Both dated searches mix resolutions with bills (e.g. HR 1
                # on June 9, 2025). Count them toward the response cap, but
                # keep the same HF/SF scope as full bill reconciliation.
                if item.file_type in {"HR", "SR", "HC", "SC"}:
                    continue
                item = replace(
                    item,
                    chamber="House" if item.file_type == "HF" else "Senate",
                    session_code=mapped_code,
                )
                if view.setdefault(item.bill_key, item) != item:
                    raise MinnesotaIngestionError(
                        "Rows in one chamber disagree on a bill identity"
                    )
                previous = found.get(item.bill_key)
                if previous is not None and previous != item:
                    # The House and Senate write their own descriptions.
                    # Prefer the originating chamber, exactly as in a full
                    # inventory. No other identity difference is acceptable.
                    if replace(previous, description=item.description) != item:
                        raise MinnesotaIngestionError(
                            "Chamber action searches disagree on a bill identity"
                        )
                    if chamber != item.chamber:
                        continue
                found[item.bill_key] = item
    return sorted(found.values(), key=lambda item: item.bill_key)


def parse_bill_xml(xml_text: str) -> dict[str, object]:
    root = ET.fromstring(xml_text)

    def text(path: str) -> str:
        return (root.findtext(path) or "").strip()

    authors: dict[str, list[dict[str, str]]] = {}
    for chamber_node in root.findall("./AUTHORS/*"):
        chamber = chamber_node.tag.lower()
        authors[chamber] = []
        for author in chamber_node.findall("./AUTHOR"):
            authors[chamber].append(
                {
                    "legislator_key": (author.findtext("LEGISLATOR_KEY") or "").strip(),
                    "member_name": (author.findtext("MEMBER_NAME") or "").strip(),
                    "committee_id": (author.findtext("COMMITTEE_ID") or "").strip(),
                    "committee_name": (author.findtext("COMMITTEE_NAME") or "").strip(),
                }
            )

    actions: dict[str, list[dict[str, str]]] = {}
    for chamber_node in root.findall("./ACTIONS/*"):
        chamber = chamber_node.tag.lower()
        actions[chamber] = []
        for action in chamber_node.findall("./ACTION"):
            actions[chamber].append(
                {
                    "action_number": (action.findtext("ACTION_NUMBER") or "").strip(),
                    "action_group": (action.findtext("ACTION_GROUP") or "").strip(),
                    "action_text": (action.findtext("ACTION_TEXT") or "").strip(),
                    "action_date": (action.findtext("ACTION_DATE") or "").strip(),
                    "action_description": (
                        action.findtext("ACTION_DESCRIPTION") or ""
                    ).strip(),
                    "committee_id": (action.findtext("COMMITTEE_ID") or "").strip(),
                    "committee_name": (action.findtext("COMMITTEE_NAME") or "").strip(),
                    "journal_page": (action.findtext("JOURNAL_PAGE") or "").strip(),
                    "roll_call": (action.findtext("ROLL_CALL") or "").strip(),
                }
            )

    versions = []
    for doc in root.findall("./TEXT_VERSION_LIST/DOCUMENT"):
        versions.append(
            {
                "html_uri": (doc.findtext("HTML_URI") or "").strip(),
                "pdf_uri": (doc.findtext("PDF_URI") or "").strip(),
                "date_insert": (doc.findtext("DATE_INSERT") or "").strip(),
                "document_name": (doc.findtext("DOCUMENT_NAME") or "").strip(),
                "document_type": (doc.findtext("DOCUMENT_TYPE") or "").strip(),
                "document_engrossment": (
                    doc.findtext("DOCUMENT_ENGROSSMENT") or ""
                ).strip(),
            }
        )

    return {
        # SESSION_TYPE is the special-session number (0 = regular), so it must be
        # part of the key: the regular and special sessions of one Legislature both
        # number their files from 1, and HF 5 in each is a different bill (#746).
        "bill_key": build_bill_key(
            text("SESSION_NUMBER"),
            text("SESSION_YEAR"),
            text("FILE_TYPE"),
            text("FILE_NUMBER"),
            text("SESSION_TYPE") or 0,
        ),
        "file_type": text("FILE_TYPE"),
        "file_number": text("FILE_NUMBER"),
        "revisor_number": text("REVISOR_NUMBER"),
        "description": text("DESCRIPTION"),
        "session_year": text("SESSION_YEAR"),
        "session_number": text("SESSION_NUMBER"),
        # Carried through so link_companion can build the companion's key with
        # build_bill_key, the same way this bill's own key above is built. Without
        # it a special-session bill resolved its companion to the *regular*
        # session's file of that number (#928).
        "special_session": text("SESSION_TYPE") or 0,
        # MN bills come in House/Senate companion pairs; the detailed status XML
        # names the companion's file type + number (e.g. SF2483 -> HF2431). Used
        # to populate Bill.companion_bill_id in upsert_bill (#293).
        "companion_type": text("COMPANION_TYPE"),
        "companion_number": text("COMPANION_NUMBER"),
        "authors": authors,
        "actions": actions,
        "text_versions": versions,
    }


# --- Structured section body (#741, #752) -----------------------------------
#
# `parse_bill_section` flattens a section to one string, which loses three things
# the Revisor publishes: the subdivision numbers ("Subd. 2."), the marks saying
# which words a bill ADDS, and the row/column shape of appropriation tables.
#
# The flat string stays exactly as it was — see the comment in `normalize_space`
# for why — and the lost structure is recovered alongside it as an ordered list
# of blocks, stored in `BillVersionSection.body_blocks`:
#
#   {"kind": "heading", "number": "Subd. 4.", "text": "License fee."}
#   {"kind": "para",    "text": "(a) new text begin A program … new text end"}
#   {"kind": "table",   "rows": [[{"text": "General Fund"}, {"text": "$"}, …]]}
#
# Headings the section already stores in their own columns (`section_number`,
# `statute_section_number`, `shn`, `effective_date`, `title`) are left out, so a
# consumer can render every block without checking for duplicates.
STRUCTURAL_TAG_RE = re.compile(r"<\s*(h[123]|table|p)\b", flags=re.I)
TABLE_ROW_RE = re.compile(r"<\s*tr\b", flags=re.I)
TABLE_CELL_RE = re.compile(r"<\s*(td|th)\b", flags=re.I)
CELL_ALIGN_RE = re.compile(r"text-align\s*:\s*(left|right|center)", flags=re.I)
# Heading classes whose text is already captured as a column on the section row.
COLUMN_HEADING_CLASSES = {
    "section_number",
    "statute_section_number",
    "shn",
    "effective_date",
    "title",
}
# The same headings, for removal from a table cell's text. An appropriation
# section is one big layout table, so the section heading can sit in the same row
# as that row's figures; left in the cell it would print a second time under the
# card's own heading.
COLUMN_HEADING_RE = re.compile(
    r"<h[123]\b[^>]*\bclass=[\"'][^\"']*\b(?:"
    + "|".join(sorted(COLUMN_HEADING_CLASSES))
    + r")\b[^\"']*[\"'][^>]*>.*?</h[123]>",
    flags=re.S | re.I,
)


def balanced_element(html_text: str, start: int, tag: str) -> tuple[str, int]:
    """Return the ``tag`` element opening at ``start``, plus the index after it.

    The tag-name-agnostic sibling of `extract_balanced_div`. Handles the
    self-closing spacer cells the Revisor emits (``<td/>``) and tolerates an
    unclosed element by running to the end of the fragment rather than raising —
    one malformed section must never fail a whole bill's ingest.
    """
    pattern = re.compile(rf"<\s*(/?){re.escape(tag)}\b[^>]*?(/?)\s*>", flags=re.I)
    first = pattern.match(html_text, start)
    if first is None:
        return "", start
    if first.group(2) == "/":
        return html_text[start : first.end()], first.end()
    depth = 1
    for match in pattern.finditer(html_text, first.end()):
        if match.group(1) == "/":
            depth -= 1
            if depth == 0:
                return html_text[start : match.end()], match.end()
        elif match.group(2) != "/":
            depth += 1
    return html_text[start:], len(html_text)


def element_inner(element_html: str) -> str:
    """The content between an element's open and close tags."""
    open_end = element_html.find(">")
    if open_end == -1:
        return ""
    close_start = element_html.rfind("<")
    if close_start <= open_end:
        return ""
    return element_html[open_end + 1 : close_start]


def _one_line(text: str) -> str:
    """Fold a block's internal line breaks back into spaces.

    Every newline inside one paragraph, heading or cell came from the source
    HTML's own indentation between tags, not from the bill: the Revisor's
    in-paragraph breaks are `<br class="d-none d-md-inline-block">`, which carry
    no newline through `normalize_space`, and a bare `<br>` never appears inside
    a `<p>` or `<td>` (checked over both a plain amending bill and a 2 MB omnibus
    bill). Left in, they would render as line breaks mid-sentence.
    """
    return re.sub(r"\s*\n\s*", " ", text).strip()


def _append_paragraphs(fragment: str, blocks: list[dict[str, object]]) -> None:
    """Emit one paragraph block per blank-line-separated run of text."""
    text = normalize_space(fragment, keep_change_markers=True)
    for paragraph in re.split(r"\n\s*\n", text):
        paragraph = _one_line(paragraph)
        if paragraph:
            blocks.append({"kind": "para", "text": paragraph})


def _append_heading(element_html: str, blocks: list[dict[str, object]]) -> None:
    open_tag = element_html[: element_html.find(">") + 1]
    classes = set(extract_attr(open_tag, "class").split())
    if classes & COLUMN_HEADING_CLASSES:
        return
    text = _one_line(normalize_space(element_html, keep_change_markers=True))
    if not text:
        return
    role = "subdivision" if "subd_no" in classes else "headnote"
    blocks.append({"kind": "heading", "role": role, "text": text})


def _parse_table_cells(
    table_html: str,
) -> list[list[tuple[str, dict[str, object]]]]:
    """Each row's cells as (inner HTML, block payload) pairs, in source order."""
    rows: list[list[tuple[str, dict[str, object]]]] = []
    position = 0
    while True:
        row_match = TABLE_ROW_RE.search(table_html, position)
        if row_match is None:
            return rows
        row_html, position = balanced_element(table_html, row_match.start(), "tr")
        if not row_html:
            return rows
        cells: list[tuple[str, dict[str, object]]] = []
        cell_position = 0
        while True:
            cell_match = TABLE_CELL_RE.search(row_html, cell_position)
            if cell_match is None:
                break
            tag = cell_match.group(1).lower()
            cell_html, cell_position = balanced_element(
                row_html, cell_match.start(), tag
            )
            if not cell_html:
                break
            open_tag = cell_html[: cell_html.find(">") + 1]
            payload: dict[str, object] = {
                "text": _one_line(
                    normalize_space(
                        COLUMN_HEADING_RE.sub("", cell_html),
                        keep_change_markers=True,
                    )
                )
            }
            colspan = extract_attr(open_tag, "colspan")
            if colspan.isdigit() and int(colspan) > 1:
                payload["colspan"] = int(colspan)
            align = CELL_ALIGN_RE.search(extract_attr(open_tag, "style"))
            if align:
                payload["align"] = align.group(1).lower()
            if tag == "th":
                payload["header"] = True
            cells.append((element_inner(cell_html), payload))
        rows.append(cells)


def _append_table(table_html: str, blocks: list[dict[str, object]]) -> None:
    rows = _parse_table_cells(table_html)
    filled = [cell for row in rows for _inner, cell in row if cell["text"]]
    if len(filled) <= 1:
        # A one-cell table is layout, not data: appropriation sections wrap the
        # section heading in a full-width table row, and rendering that as a
        # table would print a heading in a one-cell grid. Read its cells for
        # blocks instead.
        for row in rows:
            for inner, _cell in row:
                _append_blocks(inner, blocks)
        return
    kept = [
        [cell for _inner, cell in row]
        for row in rows
        if any(cell["text"] for _inner, cell in row)
    ]
    if kept:
        blocks.append({"kind": "table", "rows": kept})


def _append_blocks(fragment: str, blocks: list[dict[str, object]]) -> None:
    position = 0
    while True:
        match = STRUCTURAL_TAG_RE.search(fragment, position)
        if match is None:
            _append_paragraphs(fragment[position:], blocks)
            return
        _append_paragraphs(fragment[position : match.start()], blocks)
        tag = match.group(1).lower()
        element_html, position = balanced_element(fragment, match.start(), tag)
        if not element_html:
            _append_paragraphs(fragment[match.start() :], blocks)
            return
        if tag == "table":
            _append_table(element_html, blocks)
        elif tag == "p":
            _append_paragraphs(element_html, blocks)
        else:
            _append_heading(element_html, blocks)


def _merge_subdivision_headings(
    blocks: list[dict[str, object]],
) -> list[dict[str, object]]:
    """Pair each "Subd. 4." with the headnote that titles it.

    The Revisor publishes the two as siblings — `<h2 class="subd_no">` then
    `<h3 class="headnote">` — and they occur 1:1 on 84% of sections, so one
    block carrying both is what a reader sees: "Subd. 4. License fee."
    """
    merged: list[dict[str, object]] = []
    index = 0
    while index < len(blocks):
        block = blocks[index]
        if block.get("kind") != "heading":
            merged.append(block)
            index += 1
            continue
        role = block.pop("role", "")
        if role == "subdivision":
            heading: dict[str, object] = {
                "kind": "heading",
                "number": block["text"],
                "text": "",
            }
            following = blocks[index + 1] if index + 1 < len(blocks) else None
            if following is not None and following.get("role") == "headnote":
                following.pop("role", None)
                heading["text"] = following["text"]
                index += 1
            merged.append(heading)
        else:
            merged.append({"kind": "heading", "number": "", "text": block["text"]})
        index += 1
    return merged


def parse_section_blocks(section_html: str) -> list[dict[str, object]]:
    """A section's body as ordered blocks, keeping what flattening destroys."""
    blocks: list[dict[str, object]] = []
    _append_blocks(section_html, blocks)
    return _merge_subdivision_headings(blocks)


CHANGE_ROLE_PARSER_VERSION = "mn-revisor-change-roles-v2"
_VOID_HTML_TAGS = {"br", "col", "hr", "img", "input", "link", "meta"}
_ROLE_BOUNDARY_TAGS = {
    "blockquote",
    "br",
    "div",
    "h1",
    "h2",
    "h3",
    "li",
    "p",
    "table",
    "td",
    "th",
    "tr",
}


class _ChangeRoleParser(HTMLParser):
    """Turn Revisor markup into explicit legal-change roles for model input."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, str, bool, list[str] | None, str | None]] = []
        self.role = "carried_forward"
        self.ignore_depth = 0
        self.complete = True
        self.parts: list[tuple[str, str]] = []
        self.change_events: list[tuple[str, str]] = []

    def _append(self, value: str) -> None:
        if self.ignore_depth or not value:
            return
        if self.parts and self.parts[-1][0] == self.role:
            prior_role, prior_text = self.parts[-1]
            self.parts[-1] = (prior_role, prior_text + value)
        else:
            self.parts.append((self.role, value))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.casefold()
        attributes = {key.casefold(): value or "" for key, value in attrs}
        classes = set(attributes.get("class", "").split())
        marker_parts = [] if "sr-only" in classes and not self.ignore_depth else None
        ignored = bool(
            self.ignore_depth
            or "sr-only" in classes
            or (tag in {"h1", "h2"} and classes & COLUMN_HEADING_CLASSES)
        )
        prior_role = self.role
        next_role = prior_role
        semantic_role: str | None = None
        if not ignored:
            deleted = (
                tag == "del"
                or "del" in classes
                or "line-through" in attributes.get("style", "")
            )
            if tag == "ins":
                semantic_role = "added"
            elif deleted:
                semantic_role = "deleted"
            if semantic_role is not None:
                next_role = semantic_role
        if prior_role in {"added", "deleted"} and next_role != prior_role:
            self.complete = False
        if semantic_role is not None:
            self.change_events.append(("markup_begin", semantic_role))
        if tag in _ROLE_BOUNDARY_TAGS:
            self._append(" ")
        if tag in _VOID_HTML_TAGS:
            return
        self.stack.append((tag, prior_role, ignored, marker_parts, semantic_role))
        self.role = next_role
        if ignored:
            self.ignore_depth += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.casefold() in _ROLE_BOUNDARY_TAGS:
            self._append(" ")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.casefold()
        if tag in _ROLE_BOUNDARY_TAGS:
            self._append(" ")
        if not self.stack:
            self.complete = False
            return
        open_tag, prior_role, ignored, marker_parts, semantic_role = self.stack.pop()
        if open_tag != tag:
            self.complete = False
        if semantic_role is not None:
            self.change_events.append(("markup_end", semantic_role))
        if marker_parts is not None:
            marker = " ".join("".join(marker_parts).casefold().split())
            marker_event = {
                "new text begin": ("marker_begin", "added"),
                "new text end": ("marker_end", "added"),
                "deleted text begin": ("marker_begin", "deleted"),
                "deleted text end": ("marker_end", "deleted"),
            }.get(marker)
            if marker_event is not None:
                self.change_events.append(marker_event)
        if ignored:
            self.ignore_depth = max(0, self.ignore_depth - 1)
        self.role = prior_role

    def handle_data(self, data: str) -> None:
        for (
            _tag,
            _prior_role,
            _ignored,
            marker_parts,
            _semantic_role,
        ) in reversed(self.stack):
            if marker_parts is not None:
                marker_parts.append(data)
                break
        self._append(data)


def _change_events_are_complete(events: list[tuple[str, str]]) -> bool:
    """Require each official accessibility marker to match its visible markup."""
    stack: list[tuple[str, str]] = []
    for event, role in events:
        if event == "marker_begin":
            stack.append((role, "needs_markup_begin"))
        elif event == "markup_begin":
            if not stack or stack[-1] != (role, "needs_markup_begin"):
                return False
            stack[-1] = (role, "needs_markup_end")
        elif event == "markup_end":
            if not stack or stack[-1] != (role, "needs_markup_end"):
                return False
            stack[-1] = (role, "needs_marker_end")
        elif event == "marker_end":
            if not stack or stack.pop() != (role, "needs_marker_end"):
                return False
        else:
            return False
    return not stack


def parse_change_role_segments(
    section_html: str,
) -> tuple[list[dict[str, str]], str, bool]:
    parser = _ChangeRoleParser()
    parser.feed(section_html)
    parser.close()
    if parser.stack or parser.ignore_depth or parser.role != "carried_forward":
        parser.complete = False
    if not _change_events_are_complete(parser.change_events):
        parser.complete = False

    segments: list[dict[str, str]] = []
    pending_space_role: str | None = None
    has_text = False

    def append(role: str, value: str) -> None:
        if segments and segments[-1]["role"] == role:
            segments[-1]["text"] += value
        else:
            segments.append({"role": role, "text": value})

    # Normalize whitespace once across the whole stream. Normalizing each role
    # separately and joining it with spaces changes legal words at an inline role
    # boundary: ``tax<ins>payer</ins>`` became ``tax payer``. Keep 1 real separator
    # when the official HTML has one, and keep touching words touching.
    for role, value in parser.parts:
        decoded = html.unescape(value).replace("\xa0", " ")
        for token in re.findall(r"\s+|\S+", decoded):
            if token.isspace():
                if has_text and pending_space_role is None:
                    pending_space_role = role
                continue
            if pending_space_role is not None:
                append(pending_space_role, " ")
                pending_space_role = None
            append(role, token)
            has_text = True

    digest = hashlib.sha256()
    for segment in segments:
        digest.update(segment["role"].encode("utf-8"))
        digest.update(b"\0")
        digest.update(segment["text"].encode("utf-8"))
        digest.update(b"\0")
    return segments, digest.hexdigest(), parser.complete


def parse_bill_section(section_html: str, section_id: str) -> dict[str, object]:
    heading = extract(
        r"""<h2 class=["']section_number["']>(.*?)</h2>""", section_html, flags=re.S
    )
    statute_heading = extract(
        r"""<h2 class=["']statute_section_number["']>(.*?)</h2>""",
        section_html,
        flags=re.S,
    )
    cite_heading = extract(
        r"""<h1 class=["']shn["']>(.*?)</h1>""", section_html, flags=re.S
    )
    effective_date = extract(
        r"""<h2 class=["']effective_date["']>(.*?)</h2>""", section_html, flags=re.S
    )
    body_html = re.sub(
        r"""<h[12]\s+class=["'](?:section_number|statute_section_number|subd_no|effective_date|shn|title)["'][^>]*>.*?</h[12]>""",
        "",
        section_html,
        flags=re.S,
    )
    text = normalize_space(body_html)
    change_segments, change_hash, change_complete = parse_change_role_segments(
        body_html
    )
    return {
        "section_id": section_id,
        "heading": heading,
        "statute_heading": statute_heading,
        "cite_heading": cite_heading,
        "effective_date_heading": effective_date,
        "text": text,
        "blocks": parse_section_blocks(section_html),
        "change_role_segments": change_segments,
        "change_role_source_hash": change_hash,
        "change_role_parse_complete": change_complete,
    }


APPENDIX_PARSER_VERSION = "mn-revisor-appendix-v2"
APPENDIX_HEADING_RE = re.compile(
    r"<h2\b[^>]*\bclass=[\"'][^\"']*\btitle\b[^\"']*[\"'][^>]*>(.*?)</h2>",
    flags=re.I | re.S,
)
APPENDIX_STATUTE_HEADING_RE = re.compile(
    r"<h1\b[^>]*\bclass=[\"'][^\"']*\bshn\b[^\"']*[\"'][^>]*>",
    flags=re.I,
)
APPENDIX_PARAGRAPH_RE = re.compile(r"<p\b", flags=re.I)
APPENDIX_RULE_HEADING_RE = re.compile(
    r"<h1\b[^>]*\bclass=[\"'][^\"']*\bheadnote\b[^\"']*[\"'][^>]*>",
    flags=re.I,
)


def _remove_no_active_paragraphs(fragment: str) -> str:
    """Remove source notices that contain no old law text."""
    pieces: list[str] = []
    position = 0
    while True:
        match = APPENDIX_PARAGRAPH_RE.search(fragment, position)
        if match is None:
            pieces.append(fragment[position:])
            return "".join(pieces)
        paragraph_html, end = balanced_element(fragment, match.start(), "p")
        if not paragraph_html:
            pieces.append(fragment[position:])
            return "".join(pieces)
        pieces.append(fragment[position : match.start()])
        paragraph_text = _one_line(normalize_space(paragraph_html))
        if not paragraph_text.casefold().startswith("no active language found for:"):
            pieces.append(paragraph_html)
        position = end


def _appendix_reference_payload(
    *,
    reference_kind: str,
    official_reference: str,
    raw_text: str,
    body_blocks: list[dict[str, object]],
    linked_section_id_text: str | None = None,
    linked_section_source_order: int | None = None,
) -> dict[str, object]:
    payload: dict[str, object] = {
        "source_order": 0,
        "reference_kind": reference_kind,
        "official_reference": official_reference,
        "raw_text": raw_text,
        "body_blocks": body_blocks,
        "source_hash": content_hash(raw_text),
    }
    if linked_section_id_text is not None:
        payload["linked_section_id_text"] = linked_section_id_text
        payload["linked_section_source_order"] = linked_section_source_order
    return payload


def compute_appendix_source_hash(
    appendix_present: bool,
    ordered_references: Iterable[tuple[str, str, str]],
) -> str:
    """Hash the complete ordered manifest of saved APPENDIX references."""
    digest = hashlib.sha256()
    parts = [f"appendix_present:{int(appendix_present)}"]
    for reference_kind, official_reference, source_hash in ordered_references:
        parts.extend([reference_kind, official_reference, source_hash])
    for part in parts:
        digest.update(part.encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()


def _paragraphs_before(fragment: str, before: int) -> list[str]:
    """Normalized paragraph values that begin before one appendix section."""
    return [
        value for _start, _end, value in _located_paragraphs(fragment) if _end <= before
    ]


def _located_paragraphs(fragment: str) -> list[tuple[int, int, str]]:
    """Paragraph positions and text, for proving APPENDIX source coverage."""
    values: list[tuple[int, int, str]] = []
    position = 0
    while True:
        match = APPENDIX_PARAGRAPH_RE.search(fragment, position)
        if match is None:
            return values
        paragraph_html, end = balanced_element(fragment, match.start(), "p")
        if not paragraph_html:
            return values
        value = _one_line(normalize_space(paragraph_html))
        if value:
            values.append((match.start(), end, value))
        position = end


# SF 2498 has a citation followed by just an effective date, without
# a numbered section. Claim only this complete, plain-text shape. No change
# to the proof format or to previously accepted, section-linked references.
_DATE_ONLY_LAW = re.compile(
    r"""<div\s+class=["']repealed_laws["']>\s*"""
    r"""<p\b[^>]*>(Laws \d{4}, chapter \d+[^<]*)</p>\s*"""
    r"""(<div\s+class=["']sec_eff_date["']>\s*"""
    r"""<h2\s+class=["']effective_date["']>EFFECTIVE DATE\.</h2>\s*"""
    r"""<p>[^<]*\S</p>\s*</div>)\s*</div>""",
    flags=re.I,
)


def _date_only_session_laws(appendix_html: str):
    """Use the same spans for saved references and coverage verification."""
    sections = locate_div_blocks(appendix_html, "bill_section")
    for wrapper in _outer_div_blocks(appendix_html, "repealed_laws"):
        start = int(wrapper["start"])
        if any(
            int(section["start"]) <= start < int(section["end"]) for section in sections
        ):
            continue
        match = _DATE_ONLY_LAW.fullmatch(str(wrapper["html"]))
        if not match:
            continue
        body = match.group(2)
        blocks = parse_section_blocks(body)
        if len(blocks) != 1 or not str(blocks[0].get("text") or "").strip():
            continue
        payload = _appendix_reference_payload(
            reference_kind="repealed_session_law",
            official_reference=_one_line(normalize_space(match.group(1))),
            raw_text=normalize_space(body),
            body_blocks=blocks,
        )
        payload["standalone_effective_date"] = True
        yield start, int(wrapper["end"]), payload


def _parse_appendix_references(
    html_text: str,
    *,
    section_source_order_by_start: dict[int, int],
) -> list[dict[str, object]]:
    located: list[tuple[int, dict[str, object]]] = []
    for appendix_block in _outer_div_blocks(html_text, "rlang"):
        appendix_html = str(appendix_block["html"])
        heading = APPENDIX_HEADING_RE.search(appendix_html)
        if (
            heading is None
            or normalize_space(heading.group(1)).casefold() != "appendix"
        ):
            continue
        appendix_start = int(appendix_block["start"])
        appendix_sections = locate_div_blocks(appendix_html, "bill_section")
        section_ranges = [
            (int(section["start"]), int(section["end"]))
            for section in appendix_sections
        ]
        standalone = list(_date_only_session_laws(appendix_html))
        section_ranges.extend((start, end) for start, end, _ in standalone)
        reference_paragraphs = [
            paragraph
            for paragraph in _located_paragraphs(appendix_html)
            if not any(
                paragraph[0] >= section_start and paragraph[1] <= section_end
                for section_start, section_end in section_ranges
            )
        ]

        for wrapper in locate_div_blocks(appendix_html, "repealed_statutes"):
            wrapper_html = str(wrapper["html"])
            headings = list(APPENDIX_STATUTE_HEADING_RE.finditer(wrapper_html))
            for index, heading_match in enumerate(headings):
                heading_html, heading_end = balanced_element(
                    wrapper_html, heading_match.start(), "h1"
                )
                if not heading_html:
                    continue
                body_end = (
                    headings[index + 1].start()
                    if index + 1 < len(headings)
                    else len(wrapper_html)
                )
                body_html = _remove_no_active_paragraphs(
                    wrapper_html[heading_end:body_end]
                )
                official_reference = _one_line(normalize_space(heading_html))
                raw_text = normalize_space(body_html)
                if raw_text:
                    reference = _appendix_reference_payload(
                        reference_kind="repealed_statute",
                        official_reference=official_reference,
                        raw_text=raw_text,
                        body_blocks=parse_section_blocks(body_html),
                    )
                    located.append(
                        (
                            appendix_start
                            + int(wrapper["start"])
                            + heading_match.start(),
                            reference,
                        )
                    )

        for start, _end, payload in standalone:
            located.append((appendix_start + start, payload))

        for section_block in appendix_sections:
            section_html = str(section_block["html"])
            section_start = int(section_block["start"])
            parsed = parse_bill_section(section_html, str(section_block["id"]))
            official_reference = next(
                (
                    value
                    for _start, end, value in reversed(reference_paragraphs)
                    if end <= section_start
                    and value.casefold().startswith("laws ")
                    and not any(
                        end <= stop <= section_start for _, stop, _ in standalone
                    )
                ),
                "",
            )
            global_section_start = appendix_start + section_start
            reference = _appendix_reference_payload(
                reference_kind="repealed_session_law",
                official_reference=official_reference,
                raw_text=str(parsed["text"]),
                body_blocks=list(parsed["blocks"]),
                linked_section_id_text=str(parsed["section_id"]),
                linked_section_source_order=section_source_order_by_start.get(
                    global_section_start
                ),
            )
            located.append((global_section_start, reference))

        for wrapper in locate_div_blocks(appendix_html, "repealed_rules"):
            wrapper_html = str(wrapper["html"])
            for part in locate_div_blocks(wrapper_html, "part"):
                part_html = str(part["html"])
                heading = APPENDIX_RULE_HEADING_RE.search(part_html)
                if heading is None:
                    continue
                heading_html, heading_end = balanced_element(
                    part_html, heading.start(), "h1"
                )
                if not heading_html:
                    continue
                body_html = part_html[: heading.start()] + part_html[heading_end:]
                raw_text = normalize_space(body_html)
                if not raw_text:
                    continue
                reference = _appendix_reference_payload(
                    reference_kind="repealed_rule",
                    official_reference=_one_line(normalize_space(heading_html)),
                    raw_text=raw_text,
                    body_blocks=parse_section_blocks(body_html),
                )
                located.append(
                    (
                        appendix_start + int(wrapper["start"]) + int(part["start"]),
                        reference,
                    )
                )

    references: list[dict[str, object]] = []
    for source_order, (_position, reference) in enumerate(
        sorted(located, key=lambda item: item[0]), start=1
    ):
        reference["source_order"] = source_order
        references.append(reference)
    return references


def _appendix_coverage(
    html_text: str, references: list[dict[str, object]]
) -> tuple[bool, bool, str, int]:
    """Saved proof that the APPENDIX lane was parsed, including empty lanes."""
    appendix_blocks = []
    no_active_notices: list[str] = []
    for block in _outer_div_blocks(html_text, "rlang"):
        block_html = str(block["html"])
        heading = APPENDIX_HEADING_RE.search(block_html)
        if (
            heading is None
            or normalize_space(heading.group(1)).casefold() != "appendix"
        ):
            continue
        appendix_blocks.append(block)
        for wrapper in locate_div_blocks(block_html, "repealed_statutes"):
            wrapper_html = str(wrapper["html"])
            for notice in _paragraphs_before(wrapper_html, len(wrapper_html)):
                if notice.casefold().startswith("no active language found for:"):
                    no_active_notices.append(notice)

    parse_complete = all(
        _appendix_block_coverage_complete(str(block["html"]))
        for block in appendix_blocks
    )

    source_hash = compute_appendix_source_hash(
        bool(appendix_blocks),
        (
            (
                str(reference["reference_kind"]),
                str(reference["official_reference"]),
                str(reference["source_hash"]),
            )
            for reference in references
        ),
    )
    return (
        bool(appendix_blocks),
        parse_complete,
        source_hash,
        len(no_active_notices),
    )


_APPENDIX_CATEGORY_PREFIXES = (
    "repealed minnesota statutes:",
    "repealed minnesota session laws:",
    "repealed minnesota rule:",
    "repealed minnesota rules:",
)


def _text_outside_ranges(fragment: str, ranges: list[tuple[int, int]]) -> str:
    """Visible text not claimed by a parsed APPENDIX reference or source label."""
    pieces: list[str] = []
    position = 0
    for start, end in sorted(ranges):
        start = max(position, start)
        end = max(start, end)
        if start > position:
            pieces.append(fragment[position:start])
        position = max(position, end)
    pieces.append(fragment[position:])
    return normalize_space("".join(pieces))


def _appendix_block_coverage_complete(
    appendix_html: str, *, unclaimed_text: list[str] | None = None
) -> bool:
    """Prove that every meaningful APPENDIX word has a known legal role."""
    covered: list[tuple[int, int]] = []
    complete = True

    heading = APPENDIX_HEADING_RE.search(appendix_html)
    if heading is None or normalize_space(heading.group(1)).casefold() != "appendix":
        return False
    covered.append(heading.span())

    paragraphs = _located_paragraphs(appendix_html)
    for start, end, value in paragraphs:
        lowered = value.casefold()
        if lowered.startswith(_APPENDIX_CATEGORY_PREFIXES) or lowered.startswith(
            "no active language found for:"
        ):
            covered.append((start, end))

    for wrapper in locate_div_blocks(appendix_html, "repealed_statutes"):
        wrapper_start = int(wrapper["start"])
        wrapper_html = str(wrapper["html"])
        headings = list(APPENDIX_STATUTE_HEADING_RE.finditer(wrapper_html))
        for index, heading_match in enumerate(headings):
            heading_html, heading_end = balanced_element(
                wrapper_html, heading_match.start(), "h1"
            )
            if not heading_html:
                complete = False
                continue
            body_end = (
                headings[index + 1].start()
                if index + 1 < len(headings)
                else len(wrapper_html)
            )
            body_html = wrapper_html[heading_end:body_end]
            subdivisions = locate_div_blocks(body_html, "subd")
            if subdivisions:
                valid_subdivision = False
                for subdivision in subdivisions:
                    subdivision_html = str(subdivision["html"])
                    if not normalize_space(subdivision_html):
                        continue
                    valid_subdivision = True
                    covered.append(
                        (
                            wrapper_start + heading_end + int(subdivision["start"]),
                            wrapper_start + heading_end + int(subdivision["end"]),
                        )
                    )
                if valid_subdivision:
                    covered.append(
                        (
                            wrapper_start + heading_match.start(),
                            wrapper_start + heading_end,
                        )
                    )
                else:
                    complete = False
                continue

            if normalize_space(body_html):
                covered.extend(
                    [
                        (
                            wrapper_start + heading_match.start(),
                            wrapper_start + heading_end,
                        ),
                        (
                            wrapper_start + heading_end,
                            wrapper_start + body_end,
                        ),
                    ]
                )
            else:
                complete = False

    appendix_sections = locate_div_blocks(appendix_html, "bill_section")
    section_ranges = [
        (int(candidate["start"]), int(candidate["end"]))
        for candidate in appendix_sections
    ]
    standalone = list(_date_only_session_laws(appendix_html))
    for start, end, _payload in standalone:
        covered.append((start, end))
        section_ranges.append((start, end))
    for section in appendix_sections:
        section_start = int(section["start"])
        section_end = int(section["end"])
        section_html = str(section["html"])
        parsed = parse_bill_section(section_html, str(section["id"]))
        explicitly_empty = bool(
            re.fullmatch(r"\s*<div\b[^>]*/\s*>\s*", section_html, flags=re.I | re.S)
        )
        if not str(parsed["text"]).strip() and not explicitly_empty:
            complete = False
        covered.append((section_start, section_end))
        preceding = [
            paragraph
            for paragraph in paragraphs
            if paragraph[1] <= section_start
            and not any(
                paragraph[1] <= stop <= section_start for _, stop, _ in standalone
            )
            and paragraph[2].casefold().startswith("laws ")
            and not any(
                paragraph[0] >= candidate_start and paragraph[1] <= candidate_end
                for candidate_start, candidate_end in section_ranges
            )
        ]
        if not preceding:
            complete = False
            continue
        reference_start, reference_end, _value = preceding[-1]
        covered.append((reference_start, reference_end))

    for wrapper in locate_div_blocks(appendix_html, "repealed_rules"):
        wrapper_start = int(wrapper["start"])
        wrapper_html = str(wrapper["html"])
        for part in locate_div_blocks(wrapper_html, "part"):
            part_html = str(part["html"])
            rule_heading = APPENDIX_RULE_HEADING_RE.search(part_html)
            if rule_heading is None:
                complete = False
                continue
            heading_html, heading_end = balanced_element(
                part_html, rule_heading.start(), "h1"
            )
            body_html = part_html[: rule_heading.start()] + part_html[heading_end:]
            if not heading_html or not normalize_space(body_html):
                complete = False
                continue
            covered.append(
                (
                    wrapper_start + int(part["start"]),
                    wrapper_start + int(part["end"]),
                )
            )

    unclaimed = _text_outside_ranges(appendix_html, covered)
    if unclaimed and unclaimed_text is not None:
        unclaimed_text.append(unclaimed)
    return complete and not unclaimed


def parse_bill_text_html(html_text: str, source_url: str) -> dict[str, object]:
    title = extract(r"<title>\s*(.*?)\s*</title>", html_text, flags=re.S)
    bill_title = extract(
        r"<div class=\"bill_title\">(.*?)</div>", html_text, flags=re.S
    )
    article_blocks = locate_div_blocks(html_text, "article")
    article_ranges = [
        (int(block["start"]), int(block["end"])) for block in article_blocks
    ]
    articles = []
    located_sections: list[tuple[int, dict[str, object]]] = []

    for article_block in article_blocks:
        article_html = str(article_block["html"])
        article_number = extract(
            r"""<h1 class=["']article_no["']>(.*?)</h1>""", article_html, flags=re.S
        )
        article_heading = extract(
            r"""<h1 class=["']article_header["']>(.*?)</h1>""", article_html, flags=re.S
        )
        article_sections = []
        for section_block in locate_div_blocks(article_html, "bill_section"):
            parsed = parse_bill_section(
                str(section_block["html"]), str(section_block["id"])
            )
            article_sections.append(parsed)
            located_sections.append(
                (
                    int(article_block["start"]) + int(section_block["start"]),
                    parsed,
                )
            )
        articles.append(
            {
                "article_id": article_block["id"],
                "article_number": article_number,
                "article_heading": article_heading,
                "sections": article_sections,
            }
        )

    if article_ranges:
        for section_block in locate_div_blocks(html_text, "bill_section"):
            start = int(section_block["start"])
            end = int(section_block["end"])
            if any(
                start >= article_start and end <= article_end
                for article_start, article_end in article_ranges
            ):
                continue
            located_sections.append(
                (
                    start,
                    parse_bill_section(
                        str(section_block["html"]), str(section_block["id"])
                    ),
                )
            )
    else:
        for section_block in locate_div_blocks(html_text, "bill_section"):
            located_sections.append(
                (
                    int(section_block["start"]),
                    parse_bill_section(
                        str(section_block["html"]), str(section_block["id"])
                    ),
                )
            )

    located_sections.sort(key=lambda item: item[0])
    section_starts = [start for start, _section in located_sections]
    sections = [section for _start, section in located_sections]

    section_source_order_by_start = {
        start: source_order
        for source_order, start in enumerate(section_starts, start=1)
    }
    appendix_references = _parse_appendix_references(
        html_text,
        section_source_order_by_start=section_source_order_by_start,
    )
    (
        appendix_present,
        appendix_parse_complete,
        appendix_source_hash,
        appendix_no_active_count,
    ) = _appendix_coverage(html_text, appendix_references)

    return {
        "source_url": source_url,
        "page_title": title,
        "bill_title_text": bill_title,
        "articles": articles,
        "sections": sections,
        "appendix_references": appendix_references,
        "appendix_parser_version": APPENDIX_PARSER_VERSION,
        "appendix_parse_complete": appendix_parse_complete,
        "appendix_present": appendix_present,
        "appendix_source_hash": appendix_source_hash,
        "appendix_no_active_count": appendix_no_active_count,
    }


def replace_bill_version_appendix_references(
    db: Session, version: Any, bill_text: dict[str, Any]
) -> None:
    """Save the fully parsed APPENDIX lane without changing bill or search text."""
    if bill_text.get("appendix_parse_complete") is not True:
        raise MinnesotaIngestionError("Bill APPENDIX parsing was not complete")
    parser_version = str(bill_text.get("appendix_parser_version") or "")
    appendix_source_hash = str(bill_text.get("appendix_source_hash") or "")
    if not parser_version or len(appendix_source_hash) != 64:
        raise MinnesotaIngestionError("Bill APPENDIX coverage proof is missing")

    section_rows = {
        section.source_order: section
        for section in db.scalars(
            select(BillVersionSection)
            .where(BillVersionSection.bill_version_id == version.id)
            .order_by(BillVersionSection.source_order.asc())
        ).all()
    }
    prepared: list[BillVersionAppendixReference] = []
    references = list(bill_text.get("appendix_references") or [])
    for expected_order, reference in enumerate(references, start=1):
        if int(reference.get("source_order") or 0) != expected_order:
            raise MinnesotaIngestionError("Bill APPENDIX references are not contiguous")
        reference_kind = str(reference.get("reference_kind") or "")
        official_reference = str(reference.get("official_reference") or "").strip()
        source_hash = str(reference.get("source_hash") or "")
        if not official_reference or len(source_hash) != 64:
            raise MinnesotaIngestionError("Bill APPENDIX reference is incomplete")

        linked_section_id = None
        raw_text: str | None = str(reference.get("raw_text") or "")
        body_blocks = reference.get("body_blocks") or None
        if (
            reference_kind == "repealed_session_law"
            and reference.get("standalone_effective_date") is True
        ):
            if (
                "linked_section_id_text" in reference
                or "linked_section_source_order" in reference
                or not body_blocks
                or not raw_text.strip()
                or content_hash(raw_text) != source_hash
            ):
                raise MinnesotaIngestionError(
                    "Bill APPENDIX effective date is incomplete"
                )
        elif reference_kind == "repealed_session_law":
            linked_order = int(reference.get("linked_section_source_order") or 0)
            linked_section = section_rows.get(linked_order)
            if (
                linked_section is None
                or linked_section.section_id_text
                != str(reference.get("linked_section_id_text") or "")
                or content_hash(linked_section.raw_text) != source_hash
            ):
                raise MinnesotaIngestionError(
                    "Bill APPENDIX session law did not match its saved section"
                )
            linked_section_id = linked_section.id
            raw_text = None
            body_blocks = None
        elif reference_kind not in {"repealed_statute", "repealed_rule"}:
            raise MinnesotaIngestionError("Bill APPENDIX reference kind is unknown")
        elif not raw_text:
            raise MinnesotaIngestionError("Bill APPENDIX reference text is empty")

        prepared.append(
            BillVersionAppendixReference(
                bill_version_id=version.id,
                source_order=expected_order,
                reference_kind=reference_kind,
                official_reference=official_reference,
                raw_text=raw_text,
                body_blocks=body_blocks,
                source_hash=source_hash,
                bill_version_section_id=linked_section_id,
            )
        )

    db.execute(
        delete(BillVersionAppendixReference).where(
            BillVersionAppendixReference.bill_version_id == version.id
        )
    )
    db.add_all(prepared)
    version.appendix_parser_version = parser_version
    version.appendix_source_hash = appendix_source_hash
    version.appendix_parse_complete = True
    version.appendix_present = bool(bill_text.get("appendix_present"))


def replace_bill_version_prompt_context(
    db: Session, version: Any, bill_text: dict[str, Any]
) -> None:
    """Save proven model-only legal roles without changing reader/search text."""
    if bill_text.get("appendix_parse_complete") is not True:
        raise MinnesotaIngestionError("Bill APPENDIX parsing was not complete")

    parsed_sections = list(bill_text.get("sections") or [])
    if any(
        section.get("change_role_parse_complete") is not True
        or len(str(section.get("change_role_source_hash") or "")) != 64
        for section in parsed_sections
    ):
        raise MinnesotaIngestionError("Bill change-role parsing was not complete")

    saved_sections = list(
        db.scalars(
            select(BillVersionSection)
            .where(BillVersionSection.bill_version_id == version.id)
            .order_by(BillVersionSection.source_order.asc())
        ).all()
    )
    if len(saved_sections) != len(parsed_sections):
        raise MinnesotaIngestionError(
            "Saved bill sections did not match the parsed prompt context"
        )
    for source_order, (saved, parsed) in enumerate(
        zip(saved_sections, parsed_sections, strict=True), start=1
    ):
        parsed_text = str(parsed.get("text") or "")
        if (
            saved.source_order != source_order
            or saved.section_id_text != str(parsed.get("section_id") or "")
            or content_hash(saved.raw_text) != content_hash(parsed_text)
        ):
            raise MinnesotaIngestionError(
                "Saved bill text did not match its parsed prompt context"
            )
        saved.change_role_segments = parsed.get("change_role_segments") or None
        saved.change_role_source_hash = str(parsed["change_role_source_hash"])
        saved.change_role_parse_complete = True

    version.change_role_parser_version = CHANGE_ROLE_PARSER_VERSION
    version.change_role_parse_complete = True
    replace_bill_version_appendix_references(db, version, bill_text)


def parse_roster_entries(section_html: str, chamber: str) -> list[dict[str, str]]:
    entries = []
    pattern = re.compile(
        r"<div class='media my-3'>.*?<img[^>]+src='([^']+)'[^>]+alt='([^']+)'.*?"
        r"<h5 class='mt-0 mb-0'><a href='([^']+)'><b>([^<]+)</b></a></h5>\s*District:\s*([0-9A-Z]+)",
        re.S,
    )
    for image_url, alt_text, profile_url, display_name, district in pattern.findall(
        section_html
    ):
        entries.append(
            {
                "chamber": chamber,
                "display_name": normalize_space(display_name),
                "district": district.strip(),
                "profile_url": urljoin(
                    "https://www.leg.mn.gov/leg/legislators", profile_url
                ),
                "image_url": image_url.strip(),
                "alt_text": alt_text.strip(),
            }
        )
    return entries


def parse_roster(html_text: str) -> dict[str, object]:
    house_match = re.search(
        r"<h2 class=\"h1\">House of Representatives</h2>.*?<div\s+class=\"lrl_sort_name\"\s+data-body=\"house\">(.*?)<div\s+class=\"lrl_sort_district\"\s+data-body=\"house\"\s*>",
        html_text,
        flags=re.S,
    )
    senate_match = re.search(
        r"<h2 class=\"h1\">Senate</h2>.*?<div\s+class=\"lrl_sort_name\"\s+data-body=\"senate\">(.*?)<div\s+class=\"lrl_sort_district\"\s+data-body=\"senate\"\s*>",
        html_text,
        flags=re.S,
    )
    house = parse_roster_entries(house_match.group(1) if house_match else "", "house")
    senate = parse_roster_entries(
        senate_match.group(1) if senate_match else "", "senate"
    )
    return {
        "source_url": "https://www.leg.mn.gov/leg/legislators",
        "members": [*house, *senate],
    }


def parse_house_profile(html_text: str, source_url: str) -> dict[str, object]:
    heading = extract(r"<h5 class=\"mt-0\">(.*?)</h5>", html_text, flags=re.S)
    name = extract(
        r"<h5 class=\"mt-0\">\s*([^<]+?)\s*<span", html_text, flags=re.S
    ) or normalize_space(heading)
    party = extract(r"\(([^)]+)\)\s*District:", heading, flags=re.S)
    district = extract(r"District:\s*([0-9A-Z]+)", heading, flags=re.S)
    return {
        "source_url": source_url,
        "chamber": "house",
        "name": name,
        "party": party,
        "district": district,
        "office_block": extract(
            r"<h5 class=\"mt-0\">.*?</h5>\s*(.*?)<span><a href=\"photo/",
            html_text,
            flags=re.S,
        ),
        "email": extract(r"mailto:([^\"'>\s]+@house\.mn\.gov)", html_text, flags=re.I),
        "office_phone": extract(
            r"<span>(651-[0-9-]+)</span>\s*<br", html_text, flags=re.I
        ),
        "committees": extract_all(
            r"<a href=\"https://www.house\.mn\.gov/cmte/Home/\?comm=\d+\">([^<]+)</a>",
            html_text,
        ),
    }


def strip_legislative_title(name: str) -> str:
    """Remove a role accidentally included in an official display name."""
    return re.sub(
        r"^(?:Rep\.?|Representative|Sen\.?|Senator)\s+", "", name, flags=re.I
    ).strip()


def parse_senate_profile(html_text: str, source_url: str) -> dict[str, object]:
    heading = extract(r"<h1 class='mb-0'>(.*?)</h1>", html_text, flags=re.S)
    email_form = extract(
        r"<span><b>E-mail:</b>\s*<a href='([^']+)'", html_text, flags=re.S
    )
    return {
        "source_url": source_url,
        "chamber": "senate",
        "name": strip_legislative_title(extract(r"^(.*?)\s*\(", heading, flags=re.S)),
        "party": extract(r"\(\d+,\s*([A-Z]+)\)", heading, flags=re.S),
        "district": extract(r"\((\d+),", heading, flags=re.S),
        "office_block": extract(
            r"<div class='media-body align-self-center'>(.*?)</div>\s*</div>\s*<div class=\"mt-3\">",
            html_text,
            flags=re.S,
        ),
        "email": urljoin(source_url, email_form) if email_form else "",
        "office_phone": extract(r"<span>(651-[0-9-]+)</span>", html_text, flags=re.I),
        "committees": extract_all(
            r"<a href='/committees/committee_bio\.php\?cmte_id=\d+'>([^<]+)</a>",
            html_text,
        ),
    }


#: The House roster links members through its older host, which redirects to
#: house.mn.gov and serves the same profile page.
HOUSE_PROFILE_HOSTS = frozenset(
    {
        "house.mn.gov",
        "www.house.mn.gov",
        "house.leg.state.mn.us",
        "www.house.leg.state.mn.us",
    }
)


def parse_member_profile(html_text: str, source_url: str) -> dict[str, object]:
    if urlsplit(source_url).hostname in HOUSE_PROFILE_HOSTS:
        return parse_house_profile(html_text, source_url)
    return parse_senate_profile(html_text, source_url)


def legislator_vote_counts(
    db: Session, session_id: Any, legislator_ids: set[Any] | None = None
) -> dict[Any, int]:
    """Count held member vote records by the bill's session, including special sessions."""
    stmt = (
        select(VoteRecord.legislator_id, func.count(VoteRecord.id))
        .join(VoteEvent, VoteEvent.id == VoteRecord.vote_event_id)
        .join(Bill, Bill.id == VoteEvent.bill_id)
        .where(Bill.session_id == session_id)
        .group_by(VoteRecord.legislator_id)
    )
    if legislator_ids is not None:
        stmt = stmt.where(VoteRecord.legislator_id.in_(legislator_ids))
    return dict(db.execute(stmt).all())


class MinnesotaIngestionPipeline:
    def __init__(
        self,
        db: Session,
        sess: requests.Session | None = None,
        *,
        conditional_bill_text: bool = False,
    ) -> None:
        self.db = db
        self.http = sess or http_session()
        self.conditional_bill_text = conditional_bill_text

    def advisory_xact_lock(self, key: int) -> None:
        self.db.execute(text("select pg_advisory_xact_lock(:key)"), {"key": key})

    def _existing_reference_data(self, session_slug: str) -> dict[str, Any] | None:
        """Return the reference dict if jurisdiction, all chambers, and the
        session named by ``session_slug`` already exist; else None. Lets
        seed_reference_data skip the advisory lock on the common (refresh) path so
        concurrent chunks do not serialize on it."""
        minnesota = self.db.scalar(
            select(Jurisdiction).where(Jurisdiction.slug == "minnesota")
        )
        if minnesota is None:
            return None
        chambers: dict[str, Any] = {}
        for slug in ("house", "senate", "joint"):
            chamber = self.db.scalar(
                select(Chamber).where(
                    Chamber.jurisdiction_id == minnesota.id, Chamber.slug == slug
                )
            )
            if chamber is None:
                return None
            chambers[slug] = chamber
        session = self.db.scalar(
            select(LegislativeSession).where(
                LegislativeSession.jurisdiction_id == minnesota.id,
                LegislativeSession.slug == session_slug,
            )
        )
        if session is None:
            return None
        return {"jurisdiction": minnesota, "chambers": chambers, "session": session}

    def seed_reference_data(
        self, session_code: str = DEFAULT_SESSION_CODE
    ) -> dict[str, Any]:
        """Jurisdiction, chambers, and the ``LegislativeSession`` row that
        ``session_code``'s bills belong to, creating whatever is missing.

        The session row is created here rather than up front, so a session only
        appears in the picker once its bills are actually ingested (#746).
        """
        definition = session_definition(session_code)
        existing = self._existing_reference_data(definition.slug)
        if existing is not None:
            # The lock-free refresh path must heal old or damaged date rows too.
            existing["session"].start_date = definition.start_date
            existing["session"].end_date = definition.end_date
            return existing
        # A reference row is missing — seed under the lock. The body below
        # re-checks every row, so it stays race-safe while the lock is held.
        self.advisory_xact_lock(REFERENCE_DATA_LOCK_KEY)
        minnesota = self.db.scalar(
            select(Jurisdiction).where(Jurisdiction.slug == "minnesota")
        )
        if minnesota is None:
            minnesota = Jurisdiction(
                slug="minnesota",
                name="Minnesota",
                country_code="US",
                subdivision_code="MN",
            )
            self.db.add(minnesota)
            self.db.flush()

        chambers: dict[str, Any] = {}
        for chamber_type, slug, name, short_name, order in [
            (
                ChamberType.house,
                "house",
                "Minnesota House of Representatives",
                "House",
                1,
            ),
            (ChamberType.senate, "senate", "Minnesota Senate", "Senate", 2),
            (ChamberType.joint, "joint", "Joint", "Joint", 3),
        ]:
            chamber = self.db.scalar(
                select(Chamber).where(
                    Chamber.jurisdiction_id == minnesota.id, Chamber.slug == slug
                )
            )
            if chamber is None:
                chamber = Chamber(
                    jurisdiction_id=minnesota.id,
                    chamber_type=chamber_type,
                    slug=slug,
                    name=name,
                    short_name=short_name,
                    display_order=order,
                )
                self.db.add(chamber)
                self.db.flush()
            chambers[slug] = chamber

        session = self.db.scalar(
            select(LegislativeSession).where(
                LegislativeSession.jurisdiction_id == minnesota.id,
                LegislativeSession.slug == definition.slug,
            )
        )
        if session is None:
            session = LegislativeSession(
                jurisdiction_id=minnesota.id,
                slug=definition.slug,
                session_number=definition.session_number,
                session_type=SessionType(definition.session_type),
                year_start=definition.year_start,
                year_end=definition.year_end,
                name=definition.name,
                is_current=definition.is_current,
            )
            self.db.add(session)
            self.db.flush()

        # Idempotently ensure the session's date range (#343): heals a session row
        # ingested before these columns were populated, so a re-ingest never
        # leaves them silently null.
        session.start_date = definition.start_date
        session.end_date = definition.end_date
        return {
            "jurisdiction": minnesota,
            "chambers": chambers,
            "session": session,
        }

    def start_run(self, target_type: str, target_key: str | None = None) -> Any:
        run = IngestionRun(
            adapter="minnesota_live",
            target_type=target_type,
            target_key=target_key,
            status=IngestionStatus.running,
            stats={},
        )
        self.db.add(run)
        self.db.flush()
        return run

    def finish_run(self, run: Any, stats: dict[str, Any]) -> None:
        run.status = IngestionStatus.succeeded
        run.finished_at = datetime.now(UTC)
        run.stats = stats

    def fail_run(
        self, run: Any, error: Exception, stats: dict[str, Any] | None = None
    ) -> None:
        run.status = IngestionStatus.failed
        run.finished_at = datetime.now(UTC)
        run.stats = stats or {}
        run.error_text = str(error)
        capture_operational_error(
            error,
            area="ingestion",
            operation="run-failed",
            tags={
                "ingestion.adapter": str(run.adapter),
                "ingestion.target_key": str(run.target_key or "none"),
                "ingestion.target_type": str(run.target_type),
            },
        )

    def record_artifact(
        self,
        run: Any,
        artifact_type: Any,
        source_url: str,
        body: str,
        *,
        source_key: str | None = None,
    ) -> Any:
        digest = content_hash(body)
        artifact = self.db.scalar(
            select(SourceArtifact).where(
                SourceArtifact.adapter == "minnesota_live",
                SourceArtifact.source_url == source_url,
                SourceArtifact.content_hash == digest,
            )
        )
        if artifact is None:
            artifact = SourceArtifact(
                run_id=run.id,
                adapter="minnesota_live",
                artifact_type=artifact_type,
                source_key=source_key,
                source_url=source_url,
                storage_path=f"minnesota-live/{digest}",
                content_hash=digest,
                http_status=200,
                metadata_json={},
                is_current=True,
            )
            self.db.add(artifact)
            self.db.flush()
        else:
            artifact.run_id = run.id
            artifact.source_key = source_key
            artifact.is_current = True
        return artifact

    def upsert_district(self, refs: dict[str, Any], chamber: Any, code: str) -> Any:
        def _lookup() -> Any:
            return self.db.scalar(
                select(District).where(
                    District.jurisdiction_id == refs["jurisdiction"].id,
                    District.chamber_id == chamber.id,
                    District.code == code,
                )
            )

        district = _lookup()
        if district is not None:
            return district
        # Missing — lock, then re-check before inserting (race-safe under lock).
        self.advisory_xact_lock(DISTRICT_LOCK_KEY)
        district = _lookup()
        if district is None:
            district = District(
                jurisdiction_id=refs["jurisdiction"].id,
                chamber_id=chamber.id,
                code=code,
                label=f"District {code}",
            )
            self.db.add(district)
            self.db.flush()
        return district

    def upsert_legislator(
        self, refs: dict[str, Any], name: str, *, external_key: str | None = None
    ) -> Any:
        name = strip_legislative_title(name)
        key = external_key or name

        def _lookup() -> Any:
            return self.db.scalar(
                select(Legislator).where(
                    Legislator.jurisdiction_id == refs["jurisdiction"].id,
                    Legislator.external_key == key,
                )
            )

        legislator = _lookup()
        if legislator is None:
            # Take the lock and re-check before inserting (race-safe under lock).
            self.advisory_xact_lock(LEGISLATOR_LOCK_KEY)
            legislator = _lookup()
        if legislator is None:
            slug = slugify(name)
            existing_slug = self.db.scalar(
                select(Legislator).where(
                    Legislator.jurisdiction_id == refs["jurisdiction"].id,
                    Legislator.slug == slug,
                )
            )
            if existing_slug is not None:
                slug = f"{slug}-{hashlib.sha1(key.encode('utf-8')).hexdigest()[:8]}"
            legislator = Legislator(
                jurisdiction_id=refs["jurisdiction"].id,
                slug=slug,
                external_key=key,
                full_name=name,
                sort_name=name,
            )
            self.db.add(legislator)
            self.db.flush()
        else:
            old_full_name = legislator.full_name
            legislator.full_name = name
            # A bill's official author record can supply the exact sorted form
            # used by House roll calls (for example "Anderson, P. H."). Keep
            # that stronger identity when a later roster refresh supplies only
            # the friendly display name ("Paul Anderson").
            if not legislator.sort_name or legislator.sort_name == old_full_name:
                legislator.sort_name = name
        return legislator

    @staticmethod
    def _member_key(external_key: str | None) -> str | None:
        """The trailing numeric member id of a Legislator external_key.

        Roster rows key on the member profile URL (House
        ``.../members/profile/15640``, Senate ``...member_bio.php?leg_id=15541``);
        bill-author rows key on the bare numeric id (``15640``). Both end with the
        member id, so its trailing digits are the shared identity used to fold the
        author row into the roster row (#302)."""
        if not external_key:
            return None
        match = re.search(r"(\d+)\s*$", external_key)
        return match.group(1) if match else None

    def _find_canonical_roster(
        self, refs: dict[str, Any], member_key: str | None
    ) -> Any:
        """The roster Legislator whose external_key ends with ``member_key`` (its
        profile-URL id), if exactly one exists. Excludes the bare-numeric author
        row (external_key == member_key) so this returns the roster/profile row.
        Returns None when the match is absent or ambiguous — the caller then falls
        back to the numeric-keyed row (bills ingested before the roster, or a
        genuine non-roster author)."""
        if not member_key:
            return None
        candidates = self.db.scalars(
            select(Legislator).where(
                Legislator.jurisdiction_id == refs["jurisdiction"].id,
                Legislator.external_key.isnot(None),
                Legislator.external_key != member_key,
                Legislator.external_key.ilike(f"%{member_key}"),
            )
        ).all()
        # Anchor to trailing-digit equality so a short key can't suffix-match a
        # longer id (e.g. "5541" inside "15541").
        matches = [
            c for c in candidates if self._member_key(c.external_key) == member_key
        ]
        return matches[0] if len(matches) == 1 else None

    def _find_placeholder_author(
        self, refs: dict[str, Any], member_key: str | None, *, exclude_id: Any
    ) -> Any:
        """The bare-numeric bill-author placeholder row for ``member_key`` (its
        external_key is exactly the numeric id), if any — used at roster ingest to
        fold a placeholder created by an earlier bill ingest into the roster row."""
        if not member_key:
            return None
        return self.db.scalar(
            select(Legislator).where(
                Legislator.jurisdiction_id == refs["jurisdiction"].id,
                Legislator.external_key == member_key,
                Legislator.id != exclude_id,
            )
        )

    # Every table.column that references legislator.id, as (table, fk_column,
    # dedup_columns). Repointing a source row's data to the target must not
    # violate the referencing table's own unique key, so dedup_columns names the
    # rest of that key: a source row whose (target_id, *dedup) already exists on
    # the target is dropped instead of repointed. Kept in sync with the live
    # production FK set, which as of #855 is the same set the repo declares:
    # the two entries that existed only in production — evidence_document and
    # chat_session.subject_legislator_id, both from the representative-evidence
    # feature applied out-of-band (#288) — are gone, dropped by migrations 0022
    # and 0023. service_period + stats are dropped (the target keeps its own
    # real-district ones), so they are not listed here.
    _LEGISLATOR_FK_REPOINTS = (
        # (table, fk_column, dedup_columns)  -- dedup = the rest of the unique key
        # sponsorship names committee_id and source_chamber because both are in
        # the real key. Leaving source_chamber out made the merge treat one
        # person's House-list and Senate-list authorship of the same bill as one
        # row and delete one of them -- and the official record does show both
        # (SF 1943: Hemmingsen-Jaeger is House author 14 and Senate author 5).
        # See migration 0018 for the matching database constraint (#928).
        (
            "sponsorship",
            "legislator_id",
            ("bill_id", "committee_id", "role", "source_chamber"),
        ),
        ("vote_record", "legislator_id", ("vote_event_id",)),
        ("committee_membership", "legislator_id", ("committee_id", "role")),
        ("ai_enrichment", "legislator_id", ()),
    )

    def _merge_legislator(self, source: Any, target: Any) -> int:
        """Move ``source``'s data onto ``target`` and delete ``source``.

        Repoints every legislator-referencing row (sponsorships, votes, committee
        memberships, AI enrichments), dropping any that would duplicate an
        existing target row on the referencing table's unique key; drops
        ``source``'s own service periods and stats; then deletes ``source``.
        Returns the number of sponsorships moved. Idempotent."""
        moved = 0
        if "," in source.sort_name and "," not in target.sort_name:
            target.sort_name = source.sort_name
        for table, column, dedup in self._LEGISLATOR_FK_REPOINTS:
            if not self._column_exists(table, column):
                continue
            count = self._repoint(table, column, dedup, source.id, target.id)
            if table == "sponsorship":
                moved = count
        self.db.execute(
            delete(LegislatorServicePeriod).where(
                LegislatorServicePeriod.legislator_id == source.id
            )
        )
        self.db.execute(
            delete(LegislatorStats).where(LegislatorStats.legislator_id == source.id)
        )
        self.db.execute(delete(Legislator).where(Legislator.id == source.id))
        self.db.flush()
        return moved

    def merge_bill_author_placeholder(
        self, refs: dict[str, Any], member_key: str | None, legislator: Any
    ) -> None:
        """Attach early bill authorship to the confirmed roster identity."""
        placeholder = self._find_placeholder_author(
            refs, member_key, exclude_id=legislator.id
        )
        if placeholder is not None:
            self._merge_legislator(placeholder, legislator)

    def _column_exists(self, table: str, column: str) -> bool:
        """Whether public.<table>.<column> exists.

        Every entry in ``_LEGISLATOR_FK_REPOINTS`` is now in the repo's own schema,
        so this always answers True today — it is kept as the guard for the *next*
        column that exists in only one of the two databases. That situation is not
        hypothetical: it is what the two out-of-band columns from #288 were, and
        this check is why the merge stayed correct against both schemas until #855
        dropped them."""
        return (
            self.db.scalar(
                text(
                    "SELECT 1 FROM information_schema.columns "
                    "WHERE table_schema='public' AND table_name=:t "
                    "AND column_name=:c"
                ),
                {"t": table, "c": column},
            )
            is not None
        )

    def _repoint(
        self,
        table: str,
        column: str,
        dedup: tuple[str, ...],
        source_id: Any,
        target_id: Any,
    ) -> int:
        """Repoint ``table.column`` rows from source to target. First drops any
        source row that would collide with an existing target row on the rest of
        that table's unique key (``dedup`` columns), then repoints the remainder.
        Table/column names are fixed literals (see _LEGISLATOR_FK_REPOINTS), never
        user input. Returns the number of rows repointed."""
        if dedup:
            # IS NOT DISTINCT FROM, not `=`: several dedup columns are nullable
            # (sponsorship.committee_id, committee_membership.role), and `=`
            # yields NULL rather than true when both sides are empty, so a
            # colliding row was never matched and never dropped. The repoint then
            # created the duplicate the drop existed to prevent. This is the same
            # null rule the matching constraints in 0018 spell NULLS NOT
            # DISTINCT, so the two now agree about what a collision is (#928).
            match = " AND ".join(
                f"t.{col} IS NOT DISTINCT FROM s.{col}" for col in dedup
            )
            self.db.execute(
                text(
                    f"DELETE FROM {table} AS s WHERE s.{column} = :src "
                    f"AND EXISTS (SELECT 1 FROM {table} AS t "
                    f"WHERE t.{column} = :tgt AND {match})"
                ),
                {"src": source_id, "tgt": target_id},
            )
        result = self.db.execute(
            text(f"UPDATE {table} SET {column} = :tgt WHERE {column} = :src"),
            {"src": source_id, "tgt": target_id},
        )
        return result.rowcount or 0

    def merge_duplicate_legislators(self, *, dry_run: bool = True) -> MergeReport:
        """One-time backfill: merge every bill-author placeholder row into its
        roster row and repoint sponsorships (#302). Author rows with no roster
        match (former/non-current members) are reported as orphans and left
        untouched. Recomputes stats for the merged roster rows. Idempotent."""
        refs = self.seed_reference_data()
        jurisdiction_id = refs["jurisdiction"].id
        real_current_sp = (
            select(LegislatorServicePeriod.id)
            .join(District, District.id == LegislatorServicePeriod.district_id)
            .where(
                LegislatorServicePeriod.legislator_id == Legislator.id,
                LegislatorServicePeriod.is_current.is_(True),
                District.code.not_like("%-unknown"),
            )
        )
        authors = self.db.scalars(
            select(Legislator).where(
                Legislator.jurisdiction_id == jurisdiction_id,
                Legislator.external_key.isnot(None),
                select(Sponsorship.id)
                .where(Sponsorship.legislator_id == Legislator.id)
                .exists(),
                ~real_current_sp.exists(),
            )
        ).all()
        merged_pairs = 0
        sponsorships_moved = 0
        orphans: list[tuple[str, str]] = []
        merged_roster_ids: set[Any] = set()
        for author in authors:
            roster = self._find_canonical_roster(
                refs, self._member_key(author.external_key)
            )
            if roster is None or roster.id == author.id:
                orphans.append((author.external_key, author.full_name))
                continue
            if dry_run:
                sponsorships_moved += self.db.scalar(
                    select(func.count(Sponsorship.id)).where(
                        Sponsorship.legislator_id == author.id
                    )
                )
            else:
                sponsorships_moved += self._merge_legislator(author, roster)
            merged_pairs += 1
            merged_roster_ids.add(roster.id)
        if not dry_run and merged_roster_ids:
            self.refresh_legislator_stats(refs, legislator_ids=merged_roster_ids)
        return MergeReport(merged_pairs, sponsorships_moved, orphans, dry_run)

    def upsert_service_period(
        self,
        refs: dict[str, Any],
        legislator: Any,
        chamber: Any,
        district: Any,
        profile: dict[str, Any],
    ) -> Any:
        service_period = self.db.scalar(
            select(LegislatorServicePeriod).where(
                LegislatorServicePeriod.legislator_id == legislator.id,
                LegislatorServicePeriod.session_id == refs["session"].id,
                LegislatorServicePeriod.is_current.is_(True),
            )
        )
        same_seat = (
            service_period is not None
            and service_period.chamber_id == chamber.id
            and service_period.district_id == district.id
        )
        if not same_seat:
            if service_period is not None:
                service_period.is_current = False
                self.db.flush()
            prior_period = self.db.scalar(
                select(LegislatorServicePeriod).where(
                    LegislatorServicePeriod.legislator_id == legislator.id,
                    LegislatorServicePeriod.session_id == refs["session"].id,
                    LegislatorServicePeriod.chamber_id == chamber.id,
                    LegislatorServicePeriod.district_id == district.id,
                )
            )
            if prior_period is not None:
                service_period = prior_period
                service_period.is_current = True
            else:
                next_sequence = (
                    self.db.scalar(
                        select(func.max(LegislatorServicePeriod.period_sequence)).where(
                            LegislatorServicePeriod.legislator_id == legislator.id,
                            LegislatorServicePeriod.session_id == refs["session"].id,
                        )
                    )
                    or 0
                ) + 1
                service_period = LegislatorServicePeriod(
                    legislator_id=legislator.id,
                    session_id=refs["session"].id,
                    chamber_id=chamber.id,
                    district_id=district.id,
                    period_sequence=next_sequence,
                    is_current=True,
                )
                self.db.add(service_period)
            self.db.flush()
        service_period.chamber_id = chamber.id
        service_period.district_id = district.id
        # Partial profile pages must not erase previously sourced contacts or
        # photos. Nonempty official corrections replace held values; clearing
        # needs an explicit source absence signal, which these parsers lack.
        values = {
            "party": profile.get("party"),
            "email": profile.get("email"),
            "phone": profile.get("office_phone"),
            "profile_url": profile.get("source_url") or profile.get("profile_url"),
            "photo_url": profile.get("image_url"),
            "office_address": profile.get("office_block"),
        }
        for field, value in values.items():
            if value is not None and str(value).strip():
                setattr(service_period, field, str(value).strip())
        return service_period

    def upsert_committees(
        self,
        refs: dict[str, Any],
        legislator: Any,
        chamber: Any,
        profile: dict[str, Any],
    ) -> None:
        seen: set[str] = set()
        for name in profile.get("committees", []) or []:
            committee_name = str(name).strip()
            if not committee_name or committee_name in seen:
                continue
            seen.add(committee_name)
            committee = self.db.scalar(
                select(Committee).where(
                    Committee.session_id == refs["session"].id,
                    Committee.chamber_id == chamber.id,
                    Committee.name == committee_name,
                )
            )
            if committee is None:
                committee = Committee(
                    session_id=refs["session"].id,
                    chamber_id=chamber.id,
                    name=committee_name,
                )
                self.db.add(committee)
                self.db.flush()
            # Any row for this seat, with or without a role: the committee
            # refresh (committee_memberships.py) owns roles and stores an
            # officer's seat once, under the role. Checking only for a plain row
            # added a second, role-less row beside every officer's (159 members
            # in 45 committees until the next committee rebuild).
            membership = self.db.scalar(
                select(CommitteeMembership.id)
                .where(
                    CommitteeMembership.committee_id == committee.id,
                    CommitteeMembership.legislator_id == legislator.id,
                )
                .limit(1)
            )
            if membership is None:
                self.db.add(
                    CommitteeMembership(
                        committee_id=committee.id,
                        legislator_id=legislator.id,
                        is_current=True,
                    )
                )

    def ingest_member_profile(
        self, refs: dict[str, Any], profile: dict[str, Any]
    ) -> Any:
        chamber = refs["chambers"][str(profile["chamber"])]
        district = self.upsert_district(refs, chamber, str(profile["district"]))
        name = str(profile.get("name") or profile.get("display_name") or "").strip()
        if not name:
            raise ValueError("Legislator profile is missing a name")
        external_key = str(
            profile.get("source_url") or profile.get("profile_url") or name
        )
        member_key = self._member_key(external_key)
        legislator = self._find_canonical_roster(refs, member_key)
        if legislator is None:
            legislator = self.upsert_legislator(refs, name, external_key=external_key)
        else:
            clean_name = strip_legislative_title(name)
            old_full_name = legislator.full_name
            legislator.full_name = clean_name
            if not legislator.sort_name or legislator.sort_name == old_full_name:
                legislator.sort_name = clean_name
            # House and Senate use different profile URL shapes for the same
            # numeric member id. Follow the member to the current source without
            # creating a second person when they change chambers.
            legislator.external_key = external_key
        self.merge_bill_author_placeholder(refs, member_key, legislator)
        self.upsert_service_period(refs, legislator, chamber, district, profile)
        self.upsert_committees(refs, legislator, chamber, profile)
        return legislator

    def ingest_roster(
        self,
        *,
        limit: int | None = None,
        fetch_profiles: bool = True,
        session_code: str = DEFAULT_SESSION_CODE,
        validated_session_transition: bool = False,
        profile_pages: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        definition = session_definition(session_code)
        # The scheduled caller validates the full PDF's biennium and seats
        # and locks the current DB session before a roster transition.
        if not definition.is_current and not validated_session_transition:
            raise ValueError(
                "The live roster can only populate the reviewed current session"
            )
        refs = self.seed_reference_data(session_code)
        run = self.start_run("legislator_roster", definition.slug)
        roster_url = "https://www.leg.mn.gov/leg/legislators"
        roster_html = fetch_text(self.http, roster_url)
        self.record_artifact(
            run,
            ArtifactType.html,
            roster_url,
            roster_html,
            source_key="legislator-roster",
        )
        roster = parse_roster(roster_html)
        members = list(roster["members"])[:limit]
        ingested = 0
        for member in members:
            profile = dict(member)
            if fetch_profiles:
                profile_url = str(member["profile_url"])
                profile_html = fetch_text(self.http, profile_url)
                self.record_artifact(
                    run,
                    ArtifactType.html,
                    profile_url,
                    profile_html,
                    source_key=profile_url,
                )
                parsed_profile = parse_member_profile(profile_html, profile_url)
                if not parsed_profile.get("name") or not parsed_profile.get("district"):
                    raise MinnesotaIngestionError(
                        f"Incomplete member profile at {profile_url}; keeping the saved roster"
                    )
                # Share only this run's validated member pages. Bound retained
                # text to 201 seats x 512 KiB. A miss takes the normal read path.
                if (
                    profile_pages is not None
                    and len(profile_pages) < 201
                    and sys.getsizeof(profile_html) <= 512 * 1024
                ):
                    profile_pages[profile_url] = profile_html
                profile.update(parsed_profile)
                profile["image_url"] = member.get("image_url")
            self.ingest_member_profile(refs, profile)
            ingested += 1
        self.refresh_legislator_stats(refs)
        self.finish_run(
            run, {"members_seen": len(roster["members"]), "members_ingested": ingested}
        )
        return run.stats

    def reconcile_current_members(
        self,
        session_slug: str = CURRENT_SESSION_SLUG,
        *,
        roster_members: list[RosterMember] | None = None,
        dry_run: bool = False,
    ) -> ReconcileReport:
        """Make DB current-membership match the official roster PDF.

        The HTML roster scrape only ever adds/updates members present in the
        source, so a member who leaves mid-biennium lingers as ``is_current``.
        This reconciles against the canonical PDF: any current member whose seat
        the PDF no longer lists -- vacated, or now held by someone else -- is set
        ``is_current = False``. Rows are never deleted (identity, service
        history, and bill authorship are preserved); creating a brand-new member
        stays the HTML scrape's job and is surfaced here only as a ``missing``
        warning. Idempotent and safe to re-run.
        """
        session = self.db.scalar(
            select(LegislativeSession).where(LegislativeSession.slug == session_slug)
        )
        if session is None:
            raise ValueError(f"No legislative session found for slug {session_slug!r}")

        if roster_members is None:
            text = fetch_roster_pdf_text(session=self.http)
            validate_roster_biennium(
                text, year_start=session.year_start, year_end=session.year_end
            )
            if roster_is_election_list(text):
                raise ValueError(
                    "A members-elect list cannot establish current service"
                )
            roster_members = parse_roster_pdf(text)

        by_seat: dict[tuple[str, str], RosterMember] = {
            (m.chamber, m.district_code): m for m in roster_members
        }

        rows = self.db.execute(
            select(LegislatorServicePeriod, Legislator, District, Chamber)
            .join(Legislator, Legislator.id == LegislatorServicePeriod.legislator_id)
            .join(District, District.id == LegislatorServicePeriod.district_id)
            .join(Chamber, Chamber.id == LegislatorServicePeriod.chamber_id)
            .where(
                LegislatorServicePeriod.session_id == session.id,
                LegislatorServicePeriod.is_current.is_(True),
                District.code.not_like("%-unknown"),
            )
        ).all()

        kept = 0
        deactivated: list[tuple[str, str, str]] = []
        matched_seats: set[tuple[str, str]] = set()
        for service_period, legislator, district, chamber in rows:
            seat = (chamber.chamber_type.value, district.code)
            member = by_seat.get(seat)
            if member is not None and name_matches(
                member.last_name, legislator.full_name
            ):
                kept += 1
                matched_seats.add(seat)
                continue
            deactivated.append((seat[0], seat[1], legislator.full_name))
            if not dry_run:
                service_period.is_current = False

        missing = [
            (m.chamber, m.district_code, f"{m.last_name}, {m.first_name}")
            for seat, m in sorted(by_seat.items())
            if seat not in matched_seats
        ]

        if not dry_run:
            self.db.flush()

        return ReconcileReport(
            pdf_total=len(roster_members),
            kept=kept,
            deactivated=deactivated,
            missing=missing,
            dry_run=dry_run,
        )

    def _fetch_bill_html(self, run: Any, url: str, bill_key: str) -> tuple[str, Any]:
        """Use the state's validators, never a status XML guess, to reuse text.

        A new version or a server without validators gets a full response. The
        exact saved body is reused only after the source returns HTTP 304.
        """
        if not self.conditional_bill_text:
            body = fetch_text(self.http, url)
            return body, self.record_artifact(
                run, ArtifactType.html, url, body, source_key=bill_key
            )
        prior = self.db.scalar(
            select(SourceArtifact)
            .where(
                SourceArtifact.adapter == "minnesota_live",
                SourceArtifact.source_url == url,
                SourceArtifact.artifact_type == ArtifactType.html,
            )
            .order_by(SourceArtifact.updated_at.desc())
            .limit(1)
        )
        metadata = prior.metadata_json if prior is not None else {}
        headers: dict[str, str] = {}
        body = metadata.get("conditional_body")
        if isinstance(body, str) and content_hash(body) == prior.content_hash:
            if metadata.get("etag"):
                headers["If-None-Match"] = metadata["etag"]
            elif metadata.get("last_modified"):
                headers["If-Modified-Since"] = metadata["last_modified"]
        response = self.http.get(url, headers=headers, timeout=TIMEOUT)
        if response.status_code == 304:
            if not headers or not isinstance(body, str):
                raise MinnesotaIngestionError(
                    "The source returned 304 without a saved matching bill text"
                )
            return body, prior
        if response.status_code in {429, 500, 502, 503, 504}:
            # Existing bounded retry path, still subject to shared source pacing.
            body = fetch_text(self.http, url)
            response_headers: dict[str, str] = {}
        else:
            response.raise_for_status()
            body = response_text(response)
            response_headers = dict(response.headers)
        artifact = self.record_artifact(
            run, ArtifactType.html, url, body, source_key=bill_key
        )
        artifact.metadata_json = {
            **(artifact.metadata_json or {}),
            "conditional_body": body,
            "etag": response_headers.get("ETag") or response_headers.get("etag"),
            "last_modified": response_headers.get("Last-Modified")
            or response_headers.get("last-modified"),
        }
        return body, artifact

    def _fetch_bill_source(self, target: BillTarget, run: Any) -> BillSourcePayload:
        """Fetch and parse all 3 official responses for one bill."""
        try:
            discovery = (
                {
                    "status_xml_uri": target.status_xml_uri,
                    "latest_text_html_uri": target.latest_text_html_uri,
                }
                if target.status_xml_uri and target.latest_text_html_uri
                else discover_bill(self.http, target)
            )
            xml_text = fetch_text(self.http, discovery["status_xml_uri"])
            xml_artifact = self.record_artifact(
                run, ArtifactType.xml, discovery["status_xml_uri"], xml_text
            )
            canonical = parse_bill_xml(xml_text)

            text_versions = list(canonical.get("text_versions", []))
            latest_version_payload = text_versions[-1] if text_versions else {}
            latest_html_url = str(
                latest_version_payload.get("html_uri")
                or discovery["latest_text_html_uri"]
            )
            latest_html_text, html_artifact = self._fetch_bill_html(
                run, latest_html_url, str(canonical["bill_key"])
            )
            bill_text = parse_bill_text_html(latest_html_text, latest_html_url)
        except (ET.ParseError, ValueError) as exc:
            raise MinnesotaIngestionError(
                f"Failed to parse {target.chamber} {target.bill_number}: {exc}"
            ) from exc
        return BillSourcePayload(canonical, bill_text, xml_artifact, html_artifact)

    @staticmethod
    def _fetched_bill_counts(
        canonical: dict[str, Any], bill_text: dict[str, Any]
    ) -> dict[str, int]:
        return {
            "actions": sum(
                len(items) for items in canonical.get("actions", {}).values()
            ),
            "authors": sum(
                len(items) for items in canonical.get("authors", {}).values()
            ),
            "versions": max(1, len(canonical.get("text_versions", []))),
            "sections": len(bill_text.get("sections", [])),
            "appendix_blocks": int(bool(bill_text.get("appendix_present"))),
            "appendix_references": len(bill_text.get("appendix_references", [])),
        }

    def _stored_bill_counts(self, bill: Any) -> dict[str, int]:
        """Counts from the last accepted response, with old-row fallbacks.

        Actions and versions are retained as history even if a later official
        response removes them. The last successful run therefore owns the
        comparison once it has all 4 counts; older rows fall back to canonical
        tables and ``bill_stats``.
        """
        count_keys = {
            "actions": "action_count",
            "authors": "sponsor_count",
            "versions": "version_count",
            "sections": "section_count",
            "appendix_blocks": "appendix_block_count",
            "appendix_references": "appendix_reference_count",
        }
        counts: dict[str, int] = {}
        if bill.ingestion_run_id is not None:
            previous_run = self.db.get(IngestionRun, bill.ingestion_run_id)
            if (
                previous_run is not None
                and previous_run.status == IngestionStatus.succeeded
            ):
                for field, key in count_keys.items():
                    value = previous_run.stats.get(key)
                    if isinstance(value, int) and value >= 0:
                        counts[field] = value

        stats = bill.stats
        counts.setdefault(
            "actions", stats.action_count if stats is not None else len(bill.actions)
        )
        counts.setdefault(
            "authors",
            stats.sponsor_count if stats is not None else len(bill.sponsorships),
        )
        counts.setdefault(
            "versions", stats.version_count if stats is not None else len(bill.versions)
        )
        counts.setdefault(
            "sections",
            int(
                self.db.scalar(
                    select(func.count())
                    .select_from(BillVersionSection)
                    .join(
                        BillVersion,
                        BillVersion.id == BillVersionSection.bill_version_id,
                    )
                    .where(
                        BillVersion.bill_id == bill.id,
                        BillVersion.is_current.is_(True),
                    )
                )
                or 0
            ),
        )
        current_version = self.db.scalar(
            select(BillVersion).where(
                BillVersion.bill_id == bill.id,
                BillVersion.is_current.is_(True),
            )
        )
        counts.setdefault(
            "appendix_blocks",
            int(
                current_version is not None
                and current_version.appendix_parse_complete
                and current_version.appendix_present is True
            ),
        )
        counts.setdefault(
            "appendix_references",
            int(
                self.db.scalar(
                    select(func.count())
                    .select_from(BillVersionAppendixReference)
                    .where(
                        BillVersionAppendixReference.bill_version_id
                        == (current_version.id if current_version is not None else None)
                    )
                )
                or 0
            ),
        )
        return counts

    def bill_refresh_drops(
        self,
        canonical: dict[str, Any],
        bill_text: dict[str, Any],
        *,
        bill: Any | None = None,
    ) -> dict[str, dict[str, int]]:
        bill = bill or self.db.scalar(
            select(Bill).where(Bill.bill_key == canonical["bill_key"])
        )
        if bill is None:
            return {}
        stored = self._stored_bill_counts(bill)
        fetched = self._fetched_bill_counts(canonical, bill_text)
        return {
            field: {"stored": stored[field], "fetched": fetched[field]}
            for field in (
                "actions",
                "authors",
                "versions",
                "sections",
                "appendix_blocks",
                "appendix_references",
            )
            if fetched[field] < stored[field]
        }

    @staticmethod
    def _drop_facts(
        canonical: dict[str, Any],
        bill_text: dict[str, Any],
        fields: set[str],
    ) -> dict[str, Any]:
        source_fields: dict[str, Any] = {
            "actions": canonical.get("actions", {}),
            "authors": canonical.get("authors", {}),
            "versions": canonical.get("text_versions", []),
            "sections": bill_text.get("sections", []),
            "appendix_blocks": bool(bill_text.get("appendix_present")),
            "appendix_references": bill_text.get("appendix_references", []),
        }
        return {field: source_fields[field] for field in fields}

    @staticmethod
    def _run_stats(
        canonical: dict[str, Any],
        bill_text: dict[str, Any],
        *,
        retried: bool,
        corroborated_drop: bool,
    ) -> dict[str, Any]:
        counts = MinnesotaIngestionPipeline._fetched_bill_counts(canonical, bill_text)
        return {
            "bill_key": str(canonical["bill_key"]),
            "action_count": counts["actions"],
            "sponsor_count": counts["authors"],
            "version_count": counts["versions"],
            "section_count": counts["sections"],
            "appendix_block_count": counts["appendix_blocks"],
            "appendix_reference_count": counts["appendix_references"],
            "appendix_no_active_count": int(
                bill_text.get("appendix_no_active_count") or 0
            ),
            "completeness_retry_count": int(retried),
            "corroborated_source_contraction": corroborated_drop,
        }

    def _reject_bill_refresh(
        self,
        run: Any,
        bill_key: str,
        drops: dict[str, dict[str, int]],
        reason: str,
    ) -> BillRefreshRejected:
        rejection = BillRefreshRejected(
            bill_key, drops, needs_issue=True, reason=reason
        )
        self.fail_run(
            run,
            rejection,
            {
                "bill_key": bill_key,
                "refresh_rejected": True,
                "drops": drops,
                "needs_issue": True,
            },
        )
        return rejection

    def _public_text_signature(
        self, bill: Any | None
    ) -> tuple[Any, tuple[str, ...]] | None:
        """Identify the exact current text that search and summaries describe."""
        if bill is None:
            return None
        version = self.db.scalar(
            select(BillVersion)
            .where(BillVersion.bill_id == bill.id)
            .order_by(
                BillVersion.is_current.desc(),
                BillVersion.sequence_number.desc(),
            )
            .limit(1)
        )
        if version is None:
            return None
        section_hashes = tuple(
            content_hash(str(section.raw_text or ""))
            for section in self.db.scalars(
                select(BillVersionSection)
                .where(BillVersionSection.bill_version_id == version.id)
                .order_by(BillVersionSection.source_order.asc())
            ).all()
        )
        return version.id, section_hashes

    def _appendix_context_signature(self, bill: Any | None) -> tuple[Any, str] | None:
        """Current saved APPENDIX identity, absent until the new parser ran."""
        if bill is None:
            return None
        version = self.db.scalar(
            select(BillVersion).where(
                BillVersion.bill_id == bill.id,
                BillVersion.is_current.is_(True),
            )
        )
        if (
            version is None
            or not version.appendix_parse_complete
            or version.appendix_parser_version != APPENDIX_PARSER_VERSION
            or not version.appendix_source_hash
        ):
            return None
        rows = self.db.execute(
            select(BillVersionAppendixReference, BillVersionSection)
            .outerjoin(
                BillVersionSection,
                BillVersionSection.id
                == BillVersionAppendixReference.bill_version_section_id,
            )
            .where(BillVersionAppendixReference.bill_version_id == version.id)
            .order_by(BillVersionAppendixReference.source_order.asc())
        ).all()
        parts = [
            str(version.appendix_source_hash),
            f"appendix_present:{int(bool(version.appendix_present))}",
        ]
        for reference, linked_section in rows:
            parts.extend(
                [
                    str(reference.source_order),
                    str(reference.reference_kind),
                    str(reference.official_reference),
                    str(reference.source_hash),
                    str(linked_section.source_order if linked_section else ""),
                    str(linked_section.section_heading if linked_section else ""),
                ]
            )
        return version.id, content_hash("\0".join(parts))

    def _change_role_context_signature(
        self, bill: Any | None
    ) -> tuple[Any, tuple[str, ...]] | None:
        """Saved added/deleted/carry-forward identity after its first safe parse."""
        if bill is None:
            return None
        version = self.db.scalar(
            select(BillVersion).where(
                BillVersion.bill_id == bill.id,
                BillVersion.is_current.is_(True),
            )
        )
        if (
            version is None
            or not version.change_role_parse_complete
            or version.change_role_parser_version != CHANGE_ROLE_PARSER_VERSION
        ):
            return None
        linked_appendix_section_ids = set(
            self.db.scalars(
                select(BillVersionAppendixReference.bill_version_section_id).where(
                    BillVersionAppendixReference.bill_version_id == version.id,
                    BillVersionAppendixReference.bill_version_section_id.is_not(None),
                )
            )
        )
        sections_query = select(BillVersionSection).where(
            BillVersionSection.bill_version_id == version.id
        )
        if linked_appendix_section_ids:
            sections_query = sections_query.where(
                BillVersionSection.id.not_in(linked_appendix_section_ids)
            )
        sections = self.db.scalars(
            sections_query.order_by(BillVersionSection.source_order.asc())
        ).all()
        if not sections or any(
            len(str(section.change_role_source_hash or "")) != 64
            for section in sections
        ):
            return None
        hashes = tuple(
            content_hash(
                "\0".join(
                    [
                        str(section.source_order),
                        str(section.section_id_text or ""),
                        str(section.article_number or ""),
                        str(section.article_heading or ""),
                        str(section.section_heading or ""),
                        str(section.change_role_source_hash or ""),
                    ]
                )
            )
            for section in sections
        )
        return version.id, hashes

    def ingest_bill_target(self, refs: dict[str, Any], target: BillTarget) -> Any:
        """Keep the established single-bill return while tracking batch changes."""
        return self._ingest_bill_target_result(refs, target).bill

    def _ingest_bill_target_result(
        self, refs: dict[str, Any], target: BillTarget
    ) -> BillIngestionResult:
        run = self.start_run(
            "bill", f"{target.session_code}:{target.chamber}:{target.bill_number}"
        )
        payload = self._fetch_bill_source(target, run)
        # The same file number can exist in another legislature or sitting.
        # Use the listing's year, since either regular search spans both years.
        match = re.fullmatch(
            r"https://api\.revisor\.mn\.gov/bills/v1/(\d+)/(\d{4})/(\d+)/(HF|SF)/(\d+)/",
            target.status_xml_uri or "",
        )
        if not match and (target.status_xml_uri or "").startswith(
            "https://api.revisor.mn.gov/"
        ):
            raise MinnesotaIngestionError("Unreadable official bill identity")
        if match:
            legislature, year, special, kind, number = match.groups()
            definition = session_definition(target.session_code)
            if (
                int(legislature) != definition.session_number
                or not definition.year_start <= int(year) <= definition.year_end
                or int(special) != special_session_number(target.session_code)
                or build_bill_key(legislature, year, kind, number, special)
                != payload.canonical["bill_key"]
            ):
                raise MinnesotaIngestionError(
                    "Bill identity differs from the official listing"
                )
        # Summary apply takes this same row lock before checking official text.
        # It prevents a prepared result from passing on old text and becoming
        # current just after this refresh commits its replacement text.
        existing_bill = self.db.scalar(
            select(Bill)
            .where(Bill.bill_key == payload.canonical["bill_key"])
            .with_for_update()
        )
        previous_text = self._public_text_signature(existing_bill)
        previous_appendix = self._appendix_context_signature(existing_bill)
        previous_change_roles = self._change_role_context_signature(existing_bill)
        previous_context_baselined = False
        if existing_bill is not None:
            previous_version = self.db.scalar(
                select(BillVersion).where(
                    BillVersion.bill_id == existing_bill.id,
                    BillVersion.is_current.is_(True),
                )
            )
            previous_context_baselined = bool(
                previous_version is not None
                and previous_version.bill_summary_context_baselined
            )
        drops = self.bill_refresh_drops(payload.canonical, payload.bill_text)
        retried = bool(drops)
        corroborated_drop = False
        if drops:
            drop_fields = set(drops)
            first_drop_facts = self._drop_facts(
                payload.canonical, payload.bill_text, drop_fields
            )
            try:
                retry_payload = self._fetch_bill_source(target, run)
            except MinnesotaIngestionError as exc:
                rejection = self._reject_bill_refresh(
                    run,
                    str(payload.canonical["bill_key"]),
                    drops,
                    f"the second fetch failed: {exc}",
                )
                raise rejection from exc

            first_bill_key = str(payload.canonical["bill_key"])
            retry_bill_key = str(retry_payload.canonical["bill_key"])
            if retry_bill_key != first_bill_key:
                rejection = self._reject_bill_refresh(
                    run,
                    first_bill_key,
                    drops,
                    f"the second fetch returned a different bill ({retry_bill_key})",
                )
                raise rejection

            retry_drops = self.bill_refresh_drops(
                retry_payload.canonical, retry_payload.bill_text
            )
            if not retry_drops:
                payload = retry_payload
            else:
                second_drop_facts = self._drop_facts(
                    retry_payload.canonical,
                    retry_payload.bill_text,
                    set(retry_drops),
                )
                if (
                    set(retry_drops) == drop_fields
                    and second_drop_facts == first_drop_facts
                ):
                    payload = retry_payload
                    corroborated_drop = True
                else:
                    rejection = self._reject_bill_refresh(
                        run,
                        str(retry_payload.canonical["bill_key"]),
                        retry_drops,
                        "the second fetch was still thinner and did not match the first",
                    )
                    raise rejection

        bill = self.upsert_bill(
            refs,
            payload.canonical,
            payload.bill_text,
            run,
            payload.xml_artifact,
            payload.html_artifact,
            corroborated_drop=corroborated_drop,
        )
        self.db.flush()
        current_text = self._public_text_signature(bill)
        current_appendix = self._appendix_context_signature(bill)
        current_change_roles = self._change_role_context_signature(bill)
        public_text_changed = previous_text != current_text
        if public_text_changed or (
            current_appendix is not None and current_change_roles is not None
        ):
            current_version = self.db.scalar(
                select(BillVersion).where(
                    BillVersion.bill_id == bill.id,
                    BillVersion.is_current.is_(True),
                )
            )
            if current_version is not None:
                current_version.bill_summary_context_baselined = True
        stats = self._run_stats(
            payload.canonical,
            payload.bill_text,
            retried=retried,
            corroborated_drop=corroborated_drop,
        )
        # Keep withdrawn actions as history. Identify the accepted XML even
        # after a retry, including when the new file contains no actions.
        stats["action_source_id"] = str(payload.xml_artifact.id)
        self.finish_run(run, stats)
        appendix_context_changed = current_appendix is not None and (
            (previous_appendix is not None and previous_appendix != current_appendix)
            or (previous_appendix is None and previous_context_baselined)
        )
        change_roles_changed = current_change_roles is not None and (
            (
                previous_change_roles is not None
                and previous_change_roles != current_change_roles
            )
            or (previous_change_roles is None and previous_context_baselined)
        )
        summary_source_changed = (
            public_text_changed or appendix_context_changed or change_roles_changed
        )
        summary_request_id = None
        if summary_source_changed:
            from alethical.pipeline.bill_summary_requests import (
                register_official_text_change,
            )

            request = register_official_text_change(self.db, bill)
            summary_request_id = request.id if request is not None else None
        return BillIngestionResult(
            bill=bill,
            public_text_changed=public_text_changed,
            summary_source_changed=summary_source_changed,
            summary_request_id=summary_request_id,
        )

    def upsert_bill(
        self,
        refs: dict[str, Any],
        canonical: dict[str, Any],
        bill_text: dict[str, Any],
        run: Any,
        xml_artifact: Any,
        html_artifact: Any,
        *,
        corroborated_drop: bool = False,
    ) -> Any:
        file_type = str(canonical["file_type"])
        chamber = refs["chambers"]["house" if file_type.upper() == "HF" else "senate"]
        all_actions = [
            action
            for actions in canonical.get("actions", {}).values()
            for action in actions
        ]
        latest_action = select_current_bill_action(canonical.get("actions", {}))
        # latest_action_at is the newest *dated* action. The selected display
        # action is often undated (e.g. "Laid on table"), so using its date would
        # leave the timestamp null; take the max over actions that actually carry
        # a parseable date (#328).
        action_dates = [
            parsed
            for action in all_actions
            if (parsed := parse_datetime(action.get("action_date"))) is not None
        ]
        latest_action_at = max(action_dates) if action_dates else None
        # introduced_at comes from the "Introduction and first reading" action
        # in the bill's origin chamber (the only action carrying that text).
        introduced_action = next(
            (
                action
                for action in all_actions
                if "introduction and first reading"
                in (action.get("action_text") or "").lower()
            ),
            None,
        )
        introduced_at = (
            parse_datetime(introduced_action.get("action_date"))
            if introduced_action
            else None
        )

        # The title parsed from whichever version this run fetched — i.e. the
        # bill's current text.
        parsed_title = str(bill_text.get("bill_title_text") or "").strip()

        bill = self.db.scalar(
            select(Bill).where(Bill.bill_key == canonical["bill_key"])
        )
        if bill is not None and not corroborated_drop:
            drops = self.bill_refresh_drops(canonical, bill_text, bill=bill)
            if drops:
                raise BillRefreshRejected(
                    str(canonical["bill_key"]),
                    drops,
                )
        if bill is None:
            bill = Bill(
                session_id=refs["session"].id,
                chamber_id=chamber.id,
                bill_key=str(canonical["bill_key"]),
                file_type=file_type,
                file_number=int(str(canonical["file_number"])),
                title=str(
                    parsed_title
                    or canonical.get("description")
                    or canonical["bill_key"]
                ),
            )
            self.db.add(bill)
            self.db.flush()
        # title is refreshed on every run, not written once at creation: a bill
        # that is gutted and replaced mid-session takes on an entirely new
        # subject, and a create-only title kept showing the one it carried at
        # introduction forever — SF 334's page said "education" while the enacted
        # law was about human services (#708). On a parse miss keep whatever is
        # stored; falling back to the bill key or the short description here
        # would blank out a title that was already right.
        bill.title = parsed_title or bill.title
        bill.session_id = refs["session"].id
        bill.chamber_id = chamber.id
        bill.revisor_number = str(canonical.get("revisor_number") or "") or None
        description = str(canonical.get("description") or "").strip()
        bill.description = description or bill.description
        bill.current_status = bill_status_text(latest_action)
        bill.latest_action_at = latest_action_at
        bill.introduced_at = introduced_at
        bill.official_url = str(bill_text.get("source_url") or "") or None
        bill.is_omnibus = len(bill_text.get("articles", [])) > 1
        bill.ingestion_run_id = run.id
        self.link_companion(bill, canonical)

        self.upsert_versions_and_sections(
            bill,
            canonical,
            bill_text,
            html_artifact,
            corroborated_drop=corroborated_drop,
        )
        self.replace_actions(refs, bill, canonical, xml_artifact)
        self.replace_sponsorships(refs, bill, canonical)
        self.upsert_bill_stats(bill, canonical)
        return bill

    def link_companion(self, bill: Any, canonical: dict[str, Any]) -> None:
        """Link a bill to its House/Senate companion, symmetrically.

        The status XML names the companion's file type + number; resolve it to a
        Bill row (same session) and set companion_bill_id on *both* sides. Setting
        both directions makes the link order-independent: whichever member of the
        pair is ingested second connects the pair, so a full ingest links every
        pair regardless of processing order or which side was ingested first
        (#293). Absence of a companion in the source is left as-is rather than
        cleared, so a partial re-ingest never drops a valid link.
        """
        companion_type = str(canonical.get("companion_type") or "").strip().upper()
        companion_number = str(canonical.get("companion_number") or "").strip()
        if not companion_type or not companion_number:
            return
        # build_bill_key, not a hand-built string: it is the one place a bill_key
        # is composed, and it appends the `s<n>` special-session suffix. Building
        # the key here by hand omitted that suffix, so a special-session bill
        # looked up the *regular* session's file of the same number and found a
        # real, unrelated bill -- then linked both directions, giving that bill a
        # companion it does not have. 64 rows in production carried a wrong
        # pointer, on both sides labelled identically, so neither page could be
        # read as wrong (#928).
        companion_key = build_bill_key(
            canonical["session_number"],
            canonical["session_year"],
            companion_type,
            companion_number,
            canonical.get("special_session") or 0,
        )
        companion = self.db.scalar(select(Bill).where(Bill.bill_key == companion_key))
        if companion is None or companion.id == bill.id:
            return
        bill.companion_bill_id = companion.id
        companion.companion_bill_id = bill.id

    def upsert_versions_and_sections(
        self,
        bill: Any,
        canonical: dict[str, Any],
        bill_text: dict[str, Any],
        html_artifact: Any,
        *,
        corroborated_drop: bool = False,
    ) -> None:
        text_versions = list(canonical.get("text_versions", [])) or [
            {"document_name": "Current", "document_type": "current"}
        ]
        latest_index = len(text_versions)
        latest_version = None
        # Exactly one current version per bill (#285). Clear any existing current
        # flag up front, so the loop below re-marks only the latest. A prior ingest
        # may have made a version current under a version_code no longer in this
        # fetch (e.g. the "current" fallback used when text_versions was empty, vs.
        # a real engrossment code like "0"); without this it would stay current
        # forever, doubling the flag. Clearing *before* the loop also keeps the
        # partial unique index (one current per bill) satisfied at every flush.
        self.db.execute(
            update(BillVersion)
            .where(
                BillVersion.bill_id == bill.id,
                BillVersion.is_current.is_(True),
            )
            .values(is_current=False)
            .execution_options(synchronize_session="fetch")
        )
        for index, version_payload in enumerate(text_versions, start=1):
            document_type = (
                str(version_payload.get("document_type") or "").strip().lower()
            )
            engrossment = (
                str(version_payload.get("document_engrossment") or "").strip().lower()
            )
            # MN reuses DOCUMENT_ENGROSSMENT across document tracks: an official and
            # an unofficial engrossment both arrive as "1" (they differ only by
            # DOCUMENT_TYPE, e.g. "official" vs "ue"), and a conference committee
            # report commonly carries DOCUMENT_ENGROSSMENT="0" (no engrossment
            # letter) — the same "0" the introduced official version uses. Keying on
            # the engrossment alone collides on (bill_id, version_code) and the
            # second row silently overwrites the first (#467): the unofficial
            # clobbers the official 1st engrossment, and the CCR clobbers the
            # introduced text. Namespace every non-official track by its document
            # type so each stays distinct ("ue-1", "ccr-0", or a bare "ccr" when the
            # CCR has no engrossment) and a CCR never lands on a bare engrossment
            # number. Official stays bare (the common case — keeps existing version
            # URLs stable). Kept URL-safe (lowercase, no spaces/slashes) for the
            # frontend version id and the /bills/{bill_id}/versions/{version_code}
            # route.
            if document_type in ("", "official"):
                version_code = engrossment or document_type or str(index)
            else:
                version_code = (
                    f"{document_type}-{engrossment}" if engrossment else document_type
                )
            if not version_code or version_code == "none":
                version_code = f"version-{index}"
            version = self.db.scalar(
                select(BillVersion).where(
                    BillVersion.bill_id == bill.id,
                    BillVersion.version_code == version_code,
                )
            )
            if version is None:
                version = BillVersion(
                    bill_id=bill.id, version_code=version_code, sequence_number=index
                )
                self.db.add(version)
                self.db.flush()
            version.version_name = str(
                version_payload.get("document_name") or version_code
            )
            version.sequence_number = index
            version.document_date = parse_datetime(
                str(version_payload.get("date_insert") or "")
            )
            version.html_url = (
                str(
                    version_payload.get("html_uri") or bill_text.get("source_url") or ""
                )
                or None
            )
            version.pdf_url = str(version_payload.get("pdf_uri") or "") or None
            version.is_current = index == latest_index
            if version.is_current:
                version.source_artifact_id = html_artifact.id
                latest_version = version

        # Drop the stale "current" placeholder once real text versions exist (#531).
        # The empty-fetch fallback below synthesizes a version_code="current" row
        # when the Revisor hasn't posted text yet; a later ingest adds the real rows
        # but previously never removed the placeholder, leaving a phantom version
        # alongside the real ones on the Versions tab. Scoped strictly to the
        # "current" code and only when *this* fetch carries real versions — never a
        # blanket "delete versions absent from the fetch", which would wipe real rows
        # on a transiently-incomplete fetch. The placeholder is text-empty by
        # construction (created precisely because text was absent), so it usually
        # carries no dependents. An older placeholder can still hold a section, a
        # search row or a bill summary, whose foreign keys deliberately do not
        # cascade: deleting it then fails the whole bill on every refresh. Leave
        # such a row in place, already demoted by the current-flag reset above; a
        # summary's own is_current flag, not the version's, decides what a bill
        # shows.
        if canonical.get("text_versions"):
            stale_current = self.db.scalar(
                select(BillVersion).where(
                    BillVersion.bill_id == bill.id,
                    BillVersion.version_code == "current",
                )
            )
            if stale_current is not None and not any(
                self.db.scalar(
                    select(model.id)
                    .where(model.bill_version_id == stale_current.id)
                    .limit(1)
                )
                for model in (BillVersionSection, RagSectionDocument, AIEnrichment)
            ):
                self.db.execute(
                    delete(BillVersion).where(BillVersion.id == stale_current.id)
                )

        if latest_version is None:
            latest_version = self.db.scalar(
                select(BillVersion)
                .where(BillVersion.bill_id == bill.id)
                .order_by(BillVersion.sequence_number.desc())
            )
        if latest_version is None:
            return

        parsed_sections = list(bill_text.get("sections", []))
        if any(
            section.get("change_role_parse_complete") is not True
            or len(str(section.get("change_role_source_hash") or "")) != 64
            for section in parsed_sections
        ):
            raise MinnesotaIngestionError("Bill change-role parsing was not complete")

        # A shorter section list is allowed only after the completeness guard has
        # fetched the same official response twice. Reconcile only the accepted
        # current version, and delete search dependents child-first because these
        # foreign keys deliberately do not cascade (#1423).
        if corroborated_drop:
            fetched_section_count = len(bill_text.get("sections", []))
            stale_section_ids = list(
                self.db.scalars(
                    select(BillVersionSection.id).where(
                        BillVersionSection.bill_version_id == latest_version.id,
                        BillVersionSection.source_order > fetched_section_count,
                    )
                ).all()
            )
            if stale_section_ids:
                rag_section_ids = list(
                    self.db.scalars(
                        select(RagSectionDocument.id).where(
                            RagSectionDocument.bill_version_section_id.in_(
                                stale_section_ids
                            )
                        )
                    ).all()
                )
                if rag_section_ids:
                    rag_chunk_ids = list(
                        self.db.scalars(
                            select(RagChunk.id).where(
                                RagChunk.rag_section_document_id.in_(rag_section_ids)
                            )
                        ).all()
                    )
                    if rag_chunk_ids:
                        self.db.execute(
                            delete(RagChunkEmbedding).where(
                                RagChunkEmbedding.rag_chunk_id.in_(rag_chunk_ids)
                            )
                        )
                        self.db.execute(
                            delete(RagChunk).where(RagChunk.id.in_(rag_chunk_ids))
                        )
                    self.db.execute(
                        delete(RagSectionDocument).where(
                            RagSectionDocument.id.in_(rag_section_ids)
                        )
                    )
                self.db.execute(
                    delete(BillVersionSection).where(
                        BillVersionSection.id.in_(stale_section_ids)
                    )
                )

        article_lookup = {}
        for article in bill_text.get("articles", []):
            for section in article.get("sections", []):
                article_lookup[section["section_id"]] = article
        for source_order, section in enumerate(bill_text.get("sections", []), start=1):
            article = article_lookup.get(section["section_id"], {})
            # Look the row up by its POSITION on the page, not by its id. A page may
            # give two sections the same id — `laws.0.1.0` is the id the Revisor
            # hands every section that sits outside an article, and 6 of the 12
            # biggest bills repeat it — so looking up by id made the second such
            # section overwrite the first and only the last one survived (#763).
            # Position is what actually identifies a section within a version, it is
            # unique by construction here (one row per index of this loop), and
            # keying on it keeps the re-ingest idempotent: a second run finds the
            # same row at the same position and rewrites it with the same values.
            section_row = self.db.scalar(
                select(BillVersionSection).where(
                    BillVersionSection.bill_version_id == latest_version.id,
                    BillVersionSection.source_order == source_order,
                )
            )
            if section_row is None:
                section_row = BillVersionSection(
                    bill_version_id=latest_version.id,
                    source_order=source_order,
                )
                self.db.add(section_row)
            section_row.section_id_text = str(section["section_id"])
            section_row.article_id_text = str(article.get("article_id") or "") or None
            section_row.article_number = (
                str(article.get("article_number") or "") or None
            )
            section_row.article_heading = (
                str(article.get("article_heading") or "") or None
            )
            section_row.section_heading = str(section.get("heading") or "") or None
            section_row.statute_heading = (
                str(section.get("statute_heading") or "") or None
            )
            section_row.cite_heading = str(section.get("cite_heading") or "") or None
            section_row.effective_date_heading = (
                str(section.get("effective_date_heading") or "") or None
            )
            section_row.raw_text = str(section["text"])
            section_row.source_hash = content_hash(str(section["text"]))
            # The structure the flat text loses (#741, #752). Written alongside,
            # never instead of, `raw_text` — see the column's comment in
            # alethical/db/models.py for why that separation is load-bearing.
            section_row.body_blocks = section.get("blocks") or None

        self.db.flush()
        replace_bill_version_prompt_context(self.db, latest_version, bill_text)

    def replace_actions(
        self,
        refs: dict[str, Any],
        bill: Any,
        canonical: dict[str, Any],
        xml_artifact: Any,
    ) -> None:
        committee_matches = {}
        for chamber_name, actions in canonical.get("actions", {}).items():
            chamber = refs["chambers"].get(chamber_name)
            for action in actions:
                action_row = self.db.scalar(
                    select(BillAction).where(
                        BillAction.bill_id == bill.id,
                        BillAction.action_number == int(action["action_number"]),
                        BillAction.chamber_id == (chamber.id if chamber else None),
                    )
                )
                if action_row is None:
                    action_row = BillAction(
                        bill_id=bill.id,
                        chamber_id=chamber.id if chamber else None,
                        action_number=int(action["action_number"]),
                    )
                    self.db.add(action_row)
                action_row.source_artifact_id = xml_artifact.id
                action_row.action_group = action.get("action_group") or None
                action_row.action_text = action["action_text"]
                action_row.action_description = action.get("action_description") or None
                action_row.committee_name = action.get("committee_name") or None
                committee_key = (
                    chamber.id if chamber else None,
                    action.get("committee_id") or None,
                )
                if committee_key not in committee_matches:
                    committee_matches[committee_key] = resolve_action_committee(
                        self.db,
                        session_id=bill.session_id,
                        chamber_id=committee_key[0],
                        source_id=committee_key[1],
                    ).committee_id
                # A later source row lacking or changing its ID must not keep a
                # stale link. The printed name remains exactly source-backed.
                action_row.committee_id = committee_matches[committee_key]
                action_row.action_at = parse_datetime(action.get("action_date"))
                action_row.journal_page = action.get("journal_page") or None
                action_row.roll_call_text = action.get("roll_call") or None

    def replace_sponsorships(
        self, refs: dict[str, Any], bill: Any, canonical: dict[str, Any]
    ) -> None:
        self.db.execute(delete(Sponsorship).where(Sponsorship.bill_id == bill.id))
        for chamber_name, authors in canonical.get("authors", {}).items():
            chamber = refs["chambers"].get(chamber_name)
            if chamber is None:
                continue
            for index, author in enumerate(authors, start=1):
                member_name = author.get("member_name")
                if not member_name:
                    continue
                legislator_key = author.get("legislator_key") or member_name
                # Attach to the canonical roster row (real district + profile URL)
                # when it already exists, so we don't spawn a parallel numeric-keyed
                # author row (#302). Falls back to the numeric-keyed row when the
                # roster hasn't been ingested yet (a bill ingested before the
                # roster) — ingest_member_profile folds that placeholder in later.
                legislator = self._find_canonical_roster(
                    refs, self._member_key(legislator_key)
                ) or self.upsert_legislator(
                    refs, member_name, external_key=legislator_key
                )
                if "," in member_name:
                    # MEMBER_NAME is the same official short form the House
                    # voting system uses. It carries the disambiguating middle
                    # initial that the friendly roster name can omit.
                    legislator.sort_name = normalize_space(member_name)
                self.db.add(
                    Sponsorship(
                        bill_id=bill.id,
                        legislator_id=legislator.id,
                        role=SponsorshipRole.chief_author
                        if index == 1
                        else SponsorshipRole.co_author,
                        source_order=index,
                        source_chamber=chamber_name,
                    )
                )

    def upsert_bill_stats(self, bill: Any, canonical: dict[str, Any]) -> None:
        stats = self.db.scalar(select(BillStats).where(BillStats.bill_id == bill.id))
        if stats is None:
            stats = BillStats(bill_id=bill.id)
            self.db.add(stats)
        stats.sponsor_count = sum(
            len(authors) for authors in canonical.get("authors", {}).values()
        )
        stats.action_count = sum(
            len(actions) for actions in canonical.get("actions", {}).values()
        )
        stats.version_count = max(1, len(canonical.get("text_versions", [])))
        # The relationship may have been loaded before separate vote writes.
        stats.vote_event_count = (
            self.db.scalar(
                select(func.count(VoteEvent.id)).where(VoteEvent.bill_id == bill.id)
            )
            or 0
        )

    def ingest_bills(self, targets: list[BillTarget]) -> dict[str, Any]:
        # Reference data is resolved per session code, not once per batch: a special
        # session's bills belong to their own session row (#746). Cached so a batch
        # sharing one code still costs one lookup, as it always did.
        refs_by_code: dict[str, dict[str, Any]] = {}
        results: list[BillIngestionResult] = []
        refresh_rejections: list[dict[str, Any]] = []
        for target in targets:
            refs = refs_by_code.get(target.session_code)
            if refs is None:
                refs = refs_by_code[target.session_code] = self.seed_reference_data(
                    target.session_code
                )
            try:
                results.append(self._ingest_bill_target_result(refs, target))
            except BillRefreshRejected as exc:
                # The guard runs before any canonical bill row changes. Keep its
                # failed run and source artifacts as evidence, then move on so 1
                # thin response cannot roll back the other 24 bills in a chunk.
                refresh_rejections.append(exc.report())
        bills = [result.bill for result in results]
        text_changed_bills = [
            result.bill for result in results if result.public_text_changed
        ]
        summary_changed_bills = [
            result.bill for result in results if result.summary_source_changed
        ]
        # Refresh stats only for the legislators this batch actually touched (the
        # sponsors of its bills), not the whole jurisdiction — otherwise concurrent
        # chunk workers all contend on the same ~400 legislator_stats rows and hit
        # Postgres's statement timeout, crashing the drain (#257). A removed sponsor
        # (rare for MN bills) reconciles on the next full/roster refresh.
        bill_ids = [bill.id for bill in bills]
        affected_legislator_ids = (
            set(
                self.db.scalars(
                    select(Sponsorship.legislator_id)
                    .where(Sponsorship.bill_id.in_(bill_ids))
                    .distinct()
                ).all()
            )
            if bill_ids
            else set()
        )
        for refs in refs_by_code.values():
            self.refresh_legislator_stats(refs, legislator_ids=affected_legislator_ids)
        return {
            "bills_ingested": len(bills),
            "bill_keys": [bill.bill_key for bill in bills],
            "text_changed_bill_keys": [bill.bill_key for bill in text_changed_bills],
            "summary_changed_bill_keys": [
                bill.bill_key for bill in summary_changed_bills
            ],
            "summary_request_ids": [
                str(result.summary_request_id)
                for result in results
                if result.summary_request_id is not None
            ],
            "bill_refresh_rejections": refresh_rejections,
        }

    def discover_bill_targets(
        self,
        *,
        session_code: str = DEFAULT_SESSION_CODE,
        max_bill_number: int = 6000,
        only_missing: bool = True,
    ) -> list[BillTarget]:
        results = discover_session_bills(
            self.http, session_code=session_code, max_bill_number=max_bill_number
        )
        if not only_missing:
            return [result.target for result in results]
        existing_keys = set(self.db.scalars(select(Bill.bill_key)).all())
        return [
            result.target for result in results if result.bill_key not in existing_keys
        ]

    def refresh_legislator_stats(
        self, refs: dict[str, Any], legislator_ids: set[Any] | None = None
    ) -> None:
        # Scope to specific legislators when given (the ones a bill batch touched),
        # so concurrent chunk workers don't all rewrite every legislator_stats row
        # and deadlock to a statement timeout (#257). None = every legislator
        # (the roster sync path, where all members are touched anyway).
        query = select(Legislator)
        if legislator_ids is not None:
            query = query.where(Legislator.id.in_(legislator_ids))
        legislators = self.db.scalars(query).all()
        if not legislators:
            return
        session_id = refs["session"].id
        vote_counts = legislator_vote_counts(self.db, session_id, legislator_ids)
        for legislator in legislators:
            stats = self.db.scalar(
                select(LegislatorStats).where(
                    LegislatorStats.legislator_id == legislator.id,
                    LegislatorStats.session_id == session_id,
                )
            )
            if stats is None:
                stats = LegislatorStats(
                    legislator_id=legislator.id, session_id=session_id
                )
                self.db.add(stats)
            sponsorships = self.db.scalars(
                select(Sponsorship).where(Sponsorship.legislator_id == legislator.id)
            ).all()
            stats.total_bill_count = len(sponsorships)
            stats.chief_bill_count = len(
                [
                    item
                    for item in sponsorships
                    if item.role == SponsorshipRole.chief_author
                ]
            )
            stats.vote_record_count = vote_counts.get(legislator.id, 0)
            # Committees, not rows: an officer's seat can be held as 2 rows.
            stats.committee_count = len(
                {
                    item.committee_id
                    for item in legislator.committee_memberships
                    if item.is_current
                }
            )
