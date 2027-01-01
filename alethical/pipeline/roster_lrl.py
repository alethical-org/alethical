"""Who holds each seat in a new legislature, read from the Legislative Reference Library.

A new legislature takes office on the first Monday in January
(``legislature_term_start``), but the House roster PDF and the House and Senate
member pages keep listing the old members for days after that. The Library
lists every member-elect weeks earlier, by session: its session search states
how many records matched, and each member's own record gives the term of
office, district, party and preferred name for that legislature. This module
reads both and accepts the list only when it is internally whole:

* the stated record count equals the rows read, and the session it names is
  the one asked for;
* every row is 1 member in 1 real seat (House 1A to 67B, Senate 1 to 67), with
  no seat held twice;
* each member's own record has a block for that legislature whose term of
  office starts on the take-office day;
* the list accounts for every seat unless the current roster PDF shows it
  vacant; if that PDF is available, both sources must name the same members.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import html
import re
from datetime import date

from alethical.pipeline.legislator_service_end import LRL_RECORD_URL
from alethical.pipeline.minnesota import fetch_text
from alethical.pipeline.roster_pdf import (
    RosterMember,
    name_matches,
    normalize_name_tokens,
)
from alethical.pipeline.sessions import SessionDef, legislature_term_start

LRL_SESSION_LIST_URL = (
    "https://www.lrl.mn.gov/legdb/results?search=session&q=&gender="
    "&sess={number}&body=Both"
)
HOUSE_SEATS = tuple(f"{number:02d}{half}" for number in range(1, 68) for half in "AB")
SENATE_SEATS = tuple(f"{number:02d}" for number in range(1, 68))
SEATS = {"house": HOUSE_SEATS, "senate": SENATE_SEATS}
PARTIES = {"Republican": "R", "Democratic-Farmer-Labor": "DFL"}

_COUNT_RE = re.compile(
    r"(\d+)\s+records matched session search for:.*?Session\s*=\s*(\d+)\w*\s*"
    r"\((\d{4})-(\d{4})\)",
    re.S,
)
_ROW_RE = re.compile(
    r'HyperLink_Legid"\s+href="fulldetail\.aspx\?ID=(\d+)"[^>]*>([^<]*)</a>'
    r"(.*?)Label_svc\">([^<]*)</span>",
    re.S | re.I,
)
_PHOTO_RE = re.compile(r'<img[^>]*class="photo_hidden"[^>]*src="([^"]+)"', re.I)
_SERVICE_RE = re.compile(
    r"(House|Senate)\s+(\d{4})-(Present|\d{4})\s+\(District\s+(\d{1,2}[AB]?)\)",
    re.I,
)
_TERM_FIELD_RE = re.compile(r'ListView_termdata_ctrl(\d+)_(\w+)"[^>]*>([^<]*)')
_TERM_SESSION_RE = re.compile(
    r'ListView_termdata_ctrl(\d+)_HyperLink_sessiondetails"[^>]*[?&]sess=(\d+)"',
    re.I,
)
_TERM_START_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4}) to ")
_SUFFIX_RE = re.compile(r",?\s+(?:Jr|Sr|II|III|IV)\.?$", re.I)
_DISPLAY_NAME_RE = re.compile(r'Label_displayname"[^>]*>([^<]*)')


class LibraryRosterError(ValueError):
    """The Library's list is not whole enough to say who holds the seats."""


@dataclass(frozen=True)
class LibraryMember:
    member_id: str
    chamber: str  # "house" | "senate"
    district_code: str  # matches District.code: "09A", "06"
    name: str
    last_name: str
    party: str | None
    residence: str | None
    photo_url: str | None
    record_url: str

    def roster_member(self) -> RosterMember:
        return RosterMember(
            chamber=self.chamber,
            district_code=self.district_code,
            last_name=self.last_name,
            first_name=self.name,
            party=self.party or "",
        )


@dataclass
class LibraryRoster:
    session_number: int
    members: list[LibraryMember]
    unlisted_seats: list[tuple[str, str]] = field(default_factory=list)

    def counts(self) -> dict[str, int]:
        held = Counter(member.chamber for member in self.members)
        return {"house": held["house"], "senate": held["senate"]}


@dataclass(frozen=True)
class _ListedMember:
    member_id: str
    list_name: str
    chamber: str
    district_code: str
    photo_url: str | None


def _text(value: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(value).replace("\xa0", " ")).strip()


def _seat(chamber: str, raw: str) -> str:
    raw = raw.strip().upper()
    if chamber == "house":
        match = re.fullmatch(r"(\d{1,2})([AB])", raw)
        if match is None:
            raise LibraryRosterError(f"House district {raw!r} is not a House seat")
        code = f"{int(match.group(1)):02d}{match.group(2)}"
    else:
        if not raw.isdigit():
            raise LibraryRosterError(f"Senate district {raw!r} is not a Senate seat")
        code = f"{int(raw):02d}"
    if code not in SEATS[chamber]:
        raise LibraryRosterError(f"{chamber} district {code} does not exist")
    return code


def parse_session_list(
    html_text: str, definition: SessionDef, *, pending_51a: bool = False
) -> list[_ListedMember]:
    """Every member the Library lists for ``definition``'s legislature."""
    count = _COUNT_RE.search(html_text)
    if count is None:
        raise LibraryRosterError("The Library page does not state its record count")
    stated, number, year_start, year_end = (int(part) for part in count.groups())
    if (number, year_start, year_end) != (
        definition.session_number,
        definition.year_start,
        definition.year_end,
    ):
        raise LibraryRosterError("The Library page is for a different legislature")
    listed: list[_ListedMember] = []
    rows = _ROW_RE.findall(html_text)
    for member_id, list_name, middle, service in rows:
        if pending_51a and definition.session_number == 95 and member_id == "15518":
            # The Library still counts the outgoing member and prints two
            # conflicting end dates. Never infer a new term from that string.
            if _text(list_name) != "Howard, Michael" or "(District 51A)" not in service:
                raise LibraryRosterError("Unexpected identity for the 51A review")
            if sum(row[0] == member_id for row in rows) != 1:
                raise LibraryRosterError("The Library lists a member twice")
            continue
        segments = [
            (chamber.lower(), int(first), last, district)
            for chamber, first, last, district in _SERVICE_RE.findall(_text(service))
        ]
        # The segment covering this legislature: started by its first year and
        # still running ("Present") or running through its last year.
        covering = [
            (chamber, district)
            for chamber, first, last, district in segments
            if first <= definition.year_start
            and (last == "Present" or int(last) >= definition.year_end)
        ]
        if len(covering) != 1:
            raise LibraryRosterError(
                f"Library member {member_id} has no single seat in this legislature"
            )
        chamber, district = covering[0]
        photo = _PHOTO_RE.search(middle)
        listed.append(
            _ListedMember(
                member_id=member_id,
                list_name=_text(list_name),
                chamber=chamber,
                district_code=_seat(chamber, district),
                photo_url=photo.group(1) if photo else None,
            )
        )
    if len(rows) != stated:
        raise LibraryRosterError(
            f"The Library states {stated} records but {len(rows)} were read"
        )
    return listed


def _last_name(list_name: str) -> str:
    """'Duran, Jr., Bidal' -> 'Duran'; 'Johnson Stewart, Ann M.' -> 'Johnson Stewart'."""
    last = list_name.partition(",")[0].strip()
    if not last:
        raise LibraryRosterError(f"Library name {list_name!r} has no last name")
    return last


def display_name(official: str) -> str:
    """The Library's display name, led by the member's preferred first name.

    'Christopher R. "Chris" Knoll' -> 'Chris Knoll'; 'Jared J. Gapinski' is kept.
    A trailing generational suffix is dropped, as the member pages show names
    ('Bidal Duran, Jr.' -> 'Bidal Duran'), so the seat check can match the
    surname the list gives.
    """
    official = _SUFFIX_RE.sub("", _text(official))
    match = re.fullmatch(r'.*?"([^"]+)"\s+(.+)', official)
    return f"{match.group(1)} {match.group(2)}" if match else official


def parse_member_record(
    html_text: str, definition: SessionDef, listed: _ListedMember
) -> tuple[str, str | None, str | None]:
    """Name, party and residence from the member's block for this legislature."""
    cleaned = re.sub(r"<!--.*?-->", "", html_text, flags=re.S)
    name_match = _DISPLAY_NAME_RE.search(cleaned)
    name = display_name(name_match.group(1)) if name_match else ""
    if not name:
        raise LibraryRosterError(f"Library record {listed.member_id} has no name")
    fields: dict[int, dict[str, str]] = {}
    for index, key, value in _TERM_FIELD_RE.findall(cleaned):
        fields.setdefault(int(index), {}).setdefault(key, _text(value))
    blocks = [
        fields.get(int(index), {})
        for index, number in _TERM_SESSION_RE.findall(cleaned)
        if int(number) == definition.session_number
    ]
    matching = [
        block
        for block in blocks
        if block.get("Label_body", "").lower() == listed.chamber
        and block.get("Labeldist")
        and _seat(listed.chamber, block["Labeldist"]) == listed.district_code
    ]
    if len(matching) != 1:
        raise LibraryRosterError(
            f"Library record {listed.member_id} has no single block for this seat"
        )
    block = matching[0]
    start = _TERM_START_RE.match(block.get("Labelterm", ""))
    take_office = legislature_term_start(definition)
    if (
        start is None
        or date(int(start.group(3)), int(start.group(1)), int(start.group(2)))
        != take_office
    ):
        raise LibraryRosterError(
            f"Library record {listed.member_id} does not start on {take_office}"
        )
    party_text = block.get("Labelpartydata") or ""
    party = PARTIES.get(party_text, party_text) or None
    return name, party, block.get("Labelresidence") or None


def read_library_roster(
    sess,
    definition: SessionDef,
    *,
    pdf_members: list[RosterMember] | None = None,
    members_elect: bool = False,
) -> LibraryRoster:
    """Read and check the Library's whole member list for ``definition``.

    Until the PDF names this Legislature, the Library must list all 201 seats.
    Once the PDF is current, its occupied seats and their members must agree
    with the Library, and seats marked vacant must be absent from the list.
    """
    # House 51A's winner announced a Jan 3 resignation and special election
    # https://www.house.mn.gov/members/Profile/News/15518/41772
    # The reviewed hold applies only to his election entry, never a seated
    # roster, a replacement, another district, or another legislature.
    election_51a = next(
        (
            m
            for m in (pdf_members or [])
            if (m.chamber, m.district_code) == ("house", "51A")
        ),
        None,
    )
    pending_51a = (
        definition.session_number == 95
        and members_elect
        and election_51a is not None
        and (election_51a.first_name, election_51a.last_name) == ("Michael", "Howard")
    )
    listed = parse_session_list(
        fetch_text(sess, LRL_SESSION_LIST_URL.format(number=definition.session_number)),
        definition,
        pending_51a=pending_51a,
    )
    seats = Counter((member.chamber, member.district_code) for member in listed)
    twice = sorted(seat for seat, held in seats.items() if held > 1)
    if twice:
        raise LibraryRosterError(f"The Library lists these seats twice: {twice}")
    ids = Counter(member.member_id for member in listed)
    if any(held > 1 for held in ids.values()):
        raise LibraryRosterError("The Library lists a member twice")
    pdf_by_seat = (
        {(member.chamber, member.district_code): member for member in pdf_members}
        if pdf_members is not None
        else None
    )
    required = (
        {(chamber, seat) for chamber, all_seats in SEATS.items() for seat in all_seats}
        if pdf_by_seat is None
        else set(pdf_by_seat)
    )
    if pending_51a:
        required.remove(("house", "51A"))
    missing = sorted(required - set(seats))
    if missing:
        raise LibraryRosterError(
            f"The Library does not list {len(missing)} required seats; keeping the "
            "saved roster: "
            + ", ".join(f"{chamber} {seat}" for chamber, seat in missing)
        )
    if extra := sorted(set(seats) - required):
        raise LibraryRosterError(
            "The Library lists seats the roster PDF shows vacant: "
            + ", ".join(f"{chamber} {seat}" for chamber, seat in extra)
        )

    members = []
    for member in listed:
        record_url = LRL_RECORD_URL.format(leg_id=member.member_id)
        name, party, residence = parse_member_record(
            fetch_text(sess, record_url), definition, member
        )
        last_name = _last_name(member.list_name)
        # Before the new PDF exists, the Library list and detail must
        # still agree. A matching seat alone cannot identify a member.
        if not name_matches(last_name, name):
            raise LibraryRosterError(
                f"The Library list and detail name different members for "
                f"{member.chamber} {member.district_code}; keeping the saved roster"
            )
        if pdf_by_seat is not None:
            pdf_member = pdf_by_seat[member.chamber, member.district_code]
            # The Library's listing and detail can use different given names.
            # The detail's display name preserves the member's preferred name.
            pdf_given = normalize_name_tokens(pdf_member.first_name)[:1]
            listed_name = member.list_name.rsplit(",", 1)[-1]
            listed_given = normalize_name_tokens(listed_name)[:1]
            preferred_given = normalize_name_tokens(name)[:1]
            if (
                normalize_name_tokens(pdf_member.last_name)
                != normalize_name_tokens(last_name)
                or not pdf_given
                or pdf_given not in (listed_given, preferred_given)
            ):
                raise LibraryRosterError(
                    f"The Library and the roster PDF name different members for "
                    f"{member.chamber} {member.district_code}; keeping the saved roster"
                )
        members.append(
            LibraryMember(
                member_id=member.member_id,
                chamber=member.chamber,
                district_code=member.district_code,
                name=name,
                last_name=last_name,
                party=party,
                residence=residence,
                photo_url=member.photo_url,
                record_url=record_url,
            )
        )
    unlisted = [
        (chamber, seat)
        for chamber, all_seats in SEATS.items()
        for seat in all_seats
        if (chamber, seat) not in seats
    ]
    return LibraryRoster(
        session_number=definition.session_number,
        members=members,
        unlisted_seats=unlisted,
    )


def ingest_library_roster(pipeline, refs: dict, roster: LibraryRoster) -> dict:
    """Give each listed member a current period in ``refs``' session.

    A member already on file keeps their name and record key; their profile
    address stays the member page they already have in the same chamber, and
    is the Library record otherwise. A new member is created from the Library
    record, which the House or Senate roster replaces once it lists them.
    Contacts are never carried over from an earlier legislature.
    """
    from sqlalchemy import select

    from alethical.db.models import LegislatorServicePeriod

    created = 0
    for member in roster.members:
        chamber = refs["chambers"][member.chamber]
        district = pipeline.upsert_district(refs, chamber, member.district_code)
        legislator = pipeline._find_canonical_roster(refs, member.member_id)
        profile_url = member.record_url
        if legislator is None:
            legislator = pipeline.upsert_legislator(
                refs, member.name, external_key=member.record_url
            )
            created += 1
        else:
            same_chamber_page = pipeline.db.scalar(
                select(LegislatorServicePeriod.profile_url)
                .where(
                    LegislatorServicePeriod.legislator_id == legislator.id,
                    LegislatorServicePeriod.chamber_id == chamber.id,
                    LegislatorServicePeriod.profile_url.isnot(None),
                )
                .order_by(LegislatorServicePeriod.created_at.desc())
                .limit(1)
            )
            profile_url = same_chamber_page or profile_url
        pipeline.merge_bill_author_placeholder(refs, member.member_id, legislator)
        period = pipeline.upsert_service_period(
            refs,
            legislator,
            chamber,
            district,
            {
                "party": member.party,
                "profile_url": profile_url,
                "image_url": member.photo_url,
            },
        )
        if member.residence:
            period.represented_city = member.residence
    pipeline.refresh_legislator_stats(refs)
    return {"members": len(roster.members), "created": created}
