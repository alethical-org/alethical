"""Build the held hearing index from Minnesota House and Senate records."""

import argparse
import gzip
import io
import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, date, datetime
from hashlib import sha256
from html import unescape
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from alethical.db.models import (
    ArtifactType,
    IngestionRun,
    IngestionStatus,
    SourceArtifact,
)
from alethical.db.session import NO_PREPARED_STATEMENTS, database_url_for_target
from alethical.pipeline.sessions import SESSION_DEFINITIONS

HOUSE = "https://www.house.mn.gov"
SENATE = "https://www.senate.mn"
LIBRARY = "https://www.lrl.mn.gov"
SENATE_SCHEDULE = "https://www.mnsenate.gov/api/schedule/committee/biennium"
# Every page must finish on an official host. senate.mn now redirects to mnsenate.gov.
HOUSE_HOSTS = {"www.house.mn.gov", "www.house.leg.state.mn.us"}
SENATE_HOSTS = {"www.senate.mn", "senate.mn", "www.mnsenate.gov"}
LIBRARY_HOSTS = {"www.lrl.mn.gov"}
NO_HOUSE_RECORDINGS = "<h1>No Files Found</h1>"
DATA = Path(__file__).parents[1] / "api/data"
REGULAR_YEARS = {
    session.session_number: (session.year_start, session.year_end)
    for session in SESSION_DEFINITIONS.values()
    if session.session_type == "regular"
}
MINNESOTA_TIME = ZoneInfo("America/Chicago")
COMMITTEE = re.compile(r'<h2[^>]*><a href="/Committees/Home/(\d+)">([^<]+)</a>', re.I)
RECORDING = re.compile(
    r"<b>([^<]+)</b><br\s*/?>\s*<font[^>]*>([^<]+)</font>\s*-\s*"
    r"<a href=['\"](https://www\.house\.(?:leg\.state\.mn\.us|mn\.gov)"
    r"/hjvid/\d+/\d+)['\"]>Archive Video</a>",
    re.I,
)
CHAPTER = re.compile(
    r"<br\s*/?>\s*(\d{1,2}:\d{2}(?::\d{2})?)\s*[-–]\s*"
    r"<a\b[^>]*\bhref=['\"]([^'\"]+)['\"][^>]*>\s*(HF|SF)\s*(\d+)\s*</a>",
    re.I,
)


def parse_recordings(
    html: str, *, legislature: int, code: str, name: str, through: date
) -> list:
    start_year, end_year = REGULAR_YEARS[legislature]
    recordings = list(RECORDING.finditer(html))
    if len(recordings) != html.count("Archive Video") or (
        not recordings and "/hjvid/" in html
    ):
        raise ValueError("Unrecognized House recording format")
    matched = False
    events = {}
    for index, recording in enumerate(recordings):
        heading, date_text, video = recording.groups()
        # Committee pages can embed a different conference committee's videos.
        # Never give those videos the standing committee's source identity.
        official_name = (
            re.sub(
                r" - (?:part [0-9]+|(?:Morning|Afternoon|Evening) Meeting)$",
                "",
                " ".join(unescape(heading).split()),
                flags=re.I,
            )
            .removeprefix("House ")
            .removesuffix(" Committee")
        )
        if official_name.casefold() != name.casefold():
            continue
        hearing_date = datetime.strptime(date_text.strip(), "%A, %B %d %Y").date()
        if (
            video.split("/")[-2] != str(legislature)
            or not start_year <= hearing_date.year <= end_year
            or hearing_date > through
        ):
            continue
        matched = True
        end = (
            recordings[index + 1].start() if index + 1 < len(recordings) else len(html)
        )
        for timestamp, bill_url, prefix, number in CHAPTER.findall(
            html[recording.end() : end]
        ):
            bill_link = urlsplit(unescape(bill_url))
            params = {
                key.lower(): values for key, values in parse_qs(bill_link.query).items()
            }
            if (
                bill_link.hostname
                not in {"www.house.leg.state.mn.us", "www.house.mn.gov"}
                or bill_link.path.lower() != "/bills/billnum.asp"
                or params.get("ls_year") != [str(legislature)]
                or params.get("session_year")
                not in ([str(start_year)], [str(end_year)])
                or params.get("session_number") != ["0"]
                or params.get("billnumber") != [f"{prefix.upper()}{number}"]
            ):
                continue
            # 1 hearing per bill and recording. A bill can have several chapters.
            events.setdefault(
                (video, prefix, number),
                [
                    hearing_date.isoformat(),
                    code,
                    name,
                    prefix.upper(),
                    int(number),
                    video,
                    timestamp,
                ],
            )
    # A page that never names this committee, including an empty one, cannot
    # replace its verified hearings.
    if not matched:
        raise ValueError("House archive missing the expected committee heading")
    return list(events.values())


SENATE_COMMITTEE = re.compile(
    r"/committees/committee_bio\.php\?cmte_id=(\d+)&(?:amp;)?ls=(\d+)[^>]*>"
    r"\s*<u[^>]*>([^<]+)</u>",
    re.I,
)
SENATE_ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.I | re.S)
SENATE_CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.I | re.S)
SENATE_ARTICLE = re.compile(
    r"<!--startindex-->.*?<h2>(.*?)</h2>\s*"
    r"<p>\s*(\d{4})\s*[-–]\s*(\d{4})\s+Regular Session\s*</p>"
    r".*?<tbody>(.*?)</tbody>",
    re.I | re.S,
)


def parse_senate_index(
    html: str, *, legislature: int, code: str, name: str, source_url: str, through: date
) -> list:
    start_year, end_year = REGULAR_YEARS[legislature]
    report = SENATE_ARTICLE.search(html)
    if report is None or unescape(report[1]).strip().casefold() != name.casefold():
        raise ValueError("Senate index missing its expected committee heading")
    if (int(report[2]), int(report[3])) != (start_year, end_year):
        raise ValueError("Senate index returned a different legislative session")
    events = set()
    for row in SENATE_ROW.findall(report[4]):
        fields = [
            " ".join(unescape(re.sub(r"<[^>]+>", " ", value)).split())
            for value in SENATE_CELL.findall(row)
        ]
        if len(fields) != 7:
            raise ValueError("Unrecognized Senate committee row")
        number, _, _, _, date, action, _ = fields
        bill = re.fullmatch(r"(HF|SF)\s*(\d+)", number)
        if (
            not bill
            or not re.fullmatch(r"\d{2}/\d{2}/\d{4}", date)
            or not action
            or re.search(r"cancel|postpon|schedul|not heard|removed", action, re.I)
            or (
                re.search(r"no action", action, re.I)
                and not re.match(r"(?:bill )?heard\b", action, re.I)
            )
        ):
            continue
        hearing_date = datetime.strptime(date, "%m/%d/%Y").date()
        if not start_year <= hearing_date.year <= end_year or hearing_date > through:
            continue
        events.add(
            (
                hearing_date.isoformat(),
                code,
                name,
                bill[1],
                int(bill[2]),
                source_url,
                action,
            )
        )
    return sorted(events)


def fetch(client: httpx.Client, url: str, hosts: set[str], **params) -> httpx.Response:
    request = client.build_request("GET", url, params=params or None)
    for _ in range(6):
        if (
            request.url.scheme != "https"
            or request.url.host not in hosts
            or request.url.port is not None
            or request.url.userinfo
        ):
            raise ValueError(
                f"Response came from an unexpected host: {request.url.host}"
            )
        response = client.send(request, follow_redirects=False)
        if response.next_request is None:
            response.raise_for_status()
            return response
        request = response.next_request
    raise ValueError("Too many official archive redirects")


# The Senate publishes no bill index for some subcommittees, only this body. Their
# official minutes, filed with the Legislative Reference Library, are the evidence.
NO_SENATE_INDEX = "no senate_action_view"
# Reviewed meetings whose minutes are missing or unreadable at the library. They are
# still reported on every run and never filled in; any other gap fails the committee.
REVIEWED_MINUTES_GAPS = {
    (94, "3137"): {"2026-01-15", "2026-01-29", "2026-02-20"},
}
_LAID_OVER = (
    "be laid over for possible inclusion in the omnibus bill. - MOTION PREVAILED."
)
_TO_COMMITTEE = (
    "be recommended to pass and re-referred to the Agriculture, Veterans, Broadband, "
    "and Rural Development Committee. - MOTION PREVAILED."
)
# Minutes whose text layer cannot be read, checked against the printed page. A
# reading applies only while the library serves the identical file; any change
# turns the meeting back into an unreviewed gap.
REVIEWED_MINUTES = {
    f"{LIBRARY}/archive/minutes/senate/2025/vets/20250319/vets_20250319_Minutes.pdf": (
        "0e0a47bc5e6b30715193c545caf60fec8d7097c6d79b7133ec6c6d6bafae2ecc",
        (
            ("SF", 568, f"Senator Kupec moved that S.F. 568, {_TO_COMMITTEE}"),
            ("SF", 1959, f"Senator Kupec moved that S.F. 1959, {_LAID_OVER}"),
            (
                "SF",
                1893,
                "Senator Kupec moved that S.F. 1893, as amended, laid over for "
                "possible inclusion in the omnibus bill. - MOTION PREVAILED.",
            ),
            ("SF", 2550, f"Senator Putnam moved that S.F. 2550, {_LAID_OVER}"),
            ("SF", 1706, f"Senator Kupec moved that S.F. 1706, {_TO_COMMITTEE}"),
            ("SF", 488, f"Senator Putnam moved that S.F. 488, {_LAID_OVER}"),
        ),
    ),
}
LIBRARY_COMMITTEE = re.compile(
    r'<h2 class="mb-0">\s*<a[^>]*href="comm\.aspx\?commid=([\d-]+)&amp;year=(\d{4})'
    r'&amp;body=senate">([^<]+)</a>',
    re.I,
)
LIBRARY_DOCUMENT = re.compile(r"data-url='([^']+)'")
MINUTES_FOOTER = re.compile(
    r"\d{1,2}/\d{1,2}/\d{2}, \d{1,2}:\d{2} [AP]M Minnesota Senate|https?://\S+ \d+/\d+"
)
MINUTES_BILL = re.compile(r"^([SH])\.?\s?F\.?\s?(\d+):", re.M)
MINUTES_MOTION = re.compile(
    # Never runs past another motion's result, so 2 motions stay 2 quotations.
    r"^(\S[^\n]*?\bmoved that ([SH])\.?\s?F\.?\s?(\d+)\b(?:(?!\bMOTION\b|\bmoved (?:that|to)\b).)*?"
    r"-\s*MOTION (?:PREVAILED|ADOPTED|FAILED|DID NOT PREVAIL)\b\.?)",
    re.M | re.S,
)


def letters(name: str) -> str:
    return re.sub(r"[^a-z]", "", re.sub(r"\(senate\)\s*$", "", name.casefold()))


def is_senate_minutes(url: str, meeting: date) -> bool:
    return (
        re.fullmatch(
            rf"https://www\.lrl\.mn\.gov/archive/minutes/senate/{meeting:%Y}/"
            rf"([a-zA-Z0-9_-]+)/{meeting:%Y%m%d}/\1_{meeting:%Y%m%d}_(?i:minutes\.pdf)",
            url,
        )
        is not None
    )


def minutes_due(meeting: date) -> date:
    """Senate Rule 50.4: minutes reach the library by October 1 each year."""
    return date(meeting.year + (meeting.month >= 10), 10, 1)


def minutes_text(body: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(body))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def parse_minutes(
    text: str, *, name: str, meeting: date
) -> tuple[list[tuple[str, int, str]], list[str]]:
    """Return bills with a recorded motion, and bills or motions that lack one."""
    lines = [" ".join(line.split()) for line in text.splitlines()]
    lines = [line for line in lines if line and not MINUTES_FOOTER.fullmatch(line)]
    if len(lines) < 3 or lines[0] != "Minnesota State Senate":
        raise ValueError("minutes are unreadable")
    heading = f"{meeting:%A, %B} {meeting.day}, {meeting.year}"
    if letters(lines[1]) != letters(name) or lines[2] != heading:
        raise ValueError("minutes name a different committee or date")
    body = "\n".join(lines)
    if not (
        "Minutes" in lines
        and any(line.startswith("Present:") for line in lines)
        and any(line.startswith("The meeting was adjourned") for line in lines)
    ):
        raise ValueError("minutes are incomplete")
    starts = list(MINUTES_BILL.finditer(body))
    unmatched = [
        f"{prefix}F {number} motion outside a bill heading"
        for _, prefix, number in MINUTES_MOTION.findall(
            body[: starts[0].start() if starts else len(body)]
        )
    ]
    hearings = {}
    for index, start in enumerate(starts):
        bill = (f"{start[1]}F", int(start[2]))
        end = starts[index + 1].start() if index + 1 < len(starts) else len(body)
        motions = []
        for motion in MINUTES_MOTION.findall(body[start.start() : end]):
            if (f"{motion[1]}F", int(motion[2])) == bill:
                motions.append(motion)
            else:
                unmatched.append(
                    f"{motion[1]}F {motion[2]} motion outside a bill heading"
                )
        if motions:
            # The last motion on a bill is its recorded outcome at this meeting.
            hearings[bill] = (*bill, " ".join(motions[-1][0].split()))
        else:
            unmatched.append(f"{bill[0]} {bill[1]} has no recorded motion")
    return sorted(hearings.values()), unmatched


def collect_minutes(
    client: httpx.Client, *, legislature: int, code: str, name: str, through: date
) -> "Archive":
    start_year, end_year = REGULAR_YEARS[legislature]
    meetings: dict[date, str] = {}
    first_page = None
    for year in range(start_year, min(end_year, through.year) + 1):
        page = fetch(
            client,
            f"{LIBRARY}/minutes/default",
            LIBRARY_HOSTS,
            body="senate",
            year=year,
        ).text
        matches = {
            commid
            for commid, listed_year, title in LIBRARY_COMMITTEE.findall(page)
            if listed_year == str(year) and letters(unescape(title)) == letters(name)
        }
        if len(matches) > 1:
            raise ValueError(f"Library lists {name} more than once for {year}")
        for commid in matches:
            first_page = first_page or (
                f"{LIBRARY}/minutes/comm.aspx?commid={commid}&year={year}&body=senate"
            )
            for listed in re.findall(
                rf'href="comm\?commid={re.escape(commid)}&amp;year={year}'
                r'&amp;date=(\d{2}/\d{2}/\d{4})"',
                page,
            ):
                meeting = datetime.strptime(listed, "%m/%d/%Y").date()
                if meeting.year == year and meeting <= through:
                    meetings[meeting] = commid
    if first_page is None or not meetings:
        raise ValueError("Library lists no minutes for this committee")
    gaps = []
    if through.year <= end_year:
        # The Senate schedule serves only the current biennium. Any held meeting it
        # lists that the library does not is a gap, never a silent omission.
        schedule = fetch(client, SENATE_SCHEDULE, SENATE_HOSTS, cmte_id=code).json()
        if not isinstance(schedule, dict) or not isinstance(
            schedule.get("events"), list
        ):
            raise ValueError("Missing Senate schedule")
        for event in schedule["events"]:
            if not isinstance(event, dict):
                raise ValueError("Unrecognized Senate schedule entry")
            meeting = date.fromisoformat(str(event.get("hearing_start", ""))[:10])
            if (
                start_year <= meeting.year <= end_year
                and meeting <= through
                and meeting not in meetings
                and not re.search(
                    r"cancel", event.get("hearing_revision_reason") or "", re.I
                )
            ):
                gaps.append(
                    (meeting, "meeting on the Senate schedule has no library entry")
                )
    events, documents = [], {}
    for meeting, commid in sorted(meetings.items()):
        page = fetch(
            client,
            f"{LIBRARY}/minutes/comm",
            LIBRARY_HOSTS,
            commid=commid,
            year=meeting.year,
            date=f"{meeting:%m/%d/%Y}",
        ).text
        files = sorted(
            {
                url
                for url in map(unescape, LIBRARY_DOCUMENT.findall(page))
                if urlsplit(url).hostname in LIBRARY_HOSTS
                and f"/{meeting:%Y%m%d}/" in url
                and "minutes" in url.rsplit("/", 1)[-1].casefold()
            }
        )
        if len(files) != 1:
            gaps.append(
                (
                    meeting,
                    "minutes not yet due at the library"
                    if not files and through < minutes_due(meeting)
                    else "no minutes filed at the library"
                    if not files
                    else "several minutes documents filed",
                )
            )
            continue
        if not is_senate_minutes(files[0], meeting):
            raise ValueError("Unexpected minutes address")
        pdf = fetch(client, files[0], LIBRARY_HOSTS).content
        digest = sha256(pdf).hexdigest()
        checked, reading = REVIEWED_MINUTES.get(files[0], (None, ()))
        if digest == checked and (legislature, code) == (94, "3136"):
            text, hearings, unmatched = "checked against the printed page", reading, []
        else:
            try:
                text = minutes_text(pdf)
            except Exception:  # pypdf raises its own errors on a damaged file
                gaps.append((meeting, "minutes are unreadable"))
                continue
            try:
                hearings, unmatched = parse_minutes(text, name=name, meeting=meeting)
            except ValueError as exc:
                gaps.append((meeting, str(exc)))
                continue
        documents[meeting.isoformat()] = {
            "minutes": files[0],
            "sha256": digest,
            "text": text,
        }
        gaps.extend((meeting, item) for item in unmatched)
        events.extend(
            [meeting.isoformat(), code, name, prefix, number, files[0], detail]
            for prefix, number, detail in hearings
        )
    reviewed = REVIEWED_MINUTES_GAPS.get((legislature, code), set())
    return Archive(
        code,
        first_page,
        json.dumps(
            {"meetings": sorted(map(date.isoformat, meetings)), "minutes": documents},
            sort_keys=True,
        ),
        events,
        tuple(
            {
                "date": meeting.isoformat(),
                "reason": reason,
                "status": "pending"
                if reason == "minutes not yet due at the library"
                else "reviewed"
                if meeting.isoformat() in reviewed
                and reason == "no minutes filed at the library"
                else "unreviewed",
            }
            for meeting, reason in sorted(gaps)
        ),
        minutes_dates=frozenset(documents),
        committee_name=name,
    )


ADAPTER = "minnesota_hearing_archive"


@dataclass(frozen=True)
class Archive:
    code: str
    url: str
    body: str
    events: list
    gaps: tuple = ()
    minutes_dates: frozenset[str] | None = None
    committee_name: str | None = None


def canonical_events(events: list) -> list:
    return sorted({(row[0], row[1], *row[3:6]): list(row) for row in events}.values())


def record(
    db: Session,
    chamber: str,
    legislature: int,
    archives: list[Archive],
    *,
    skipped: list[str] | None = None,
) -> list[str]:
    if not archives:
        raise ValueError("No verified committee responses, preserving the held index")
    skipped = sorted(skipped or [])
    target = f"{chamber}:{legislature}"
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:source))"),
        {"source": f"{ADAPTER}:{target}"},
    )
    current = {f"{target}:{archive.code}": [] for archive in archives}
    for source in db.scalars(
        select(SourceArtifact)
        .where(
            SourceArtifact.adapter == ADAPTER,
            SourceArtifact.source_key.in_(current.keys()),
            SourceArtifact.is_current.is_(True),
        )
        .order_by(SourceArtifact.fetched_at, SourceArtifact.id)
    ):
        current[source.source_key].append(source)
    # Missing minutes cannot prove withdrawal. An explicit replacement for the
    # same meeting can, even if the revised minutes no longer name any bills.
    accepted = []
    for archive in archives:
        if archive.minutes_dates is not None or archive.gaps:
            prior = current[f"{target}:{archive.code}"]
            days = {
                row[0]
                for source in prior
                for row in source.metadata_json.get("events", [])
            }
            missing = (
                days - archive.minutes_dates
                if archive.minutes_dates is not None
                else days & {g["date"] for g in archive.gaps}
            )
            if missing:
                print(
                    f"Skipped {archive.code}: missing previously verified minutes {sorted(missing)}"
                )
                skipped.append(archive.code)
                continue
        accepted.append(archive)
    archives = accepted
    skipped.sort()
    verified = sorted(archive.code for archive in archives)
    run = IngestionRun(
        adapter=ADAPTER,
        target_type="committee_hearings",
        target_key=target,
        status=IngestionStatus.failed if skipped else IngestionStatus.succeeded,
        error_text=f"Unverified committees: {', '.join(skipped)}" if skipped else None,
        finished_at=datetime.now(UTC),
        stats={
            "committees": len(archives),
            "verified": verified,
            "skipped": skipped,
            "expected": sorted(verified + skipped),
            "events": sum(len(archive.events) for archive in archives),
            "gaps": {
                archive.code: list(archive.gaps) for archive in archives if archive.gaps
            },
        },
    )
    db.add(run)
    db.flush()
    for archive in archives:
        key = f"{target}:{archive.code}"
        digest = sha256(archive.body.encode()).hexdigest()
        previous = current[key]
        # Replace only this verified committee. A correction or withdrawal must
        # leave the reader's list while the original page stays in source history.
        latest = canonical_events(archive.events)
        gaps = list(archive.gaps)
        if (
            len(previous) == 1
            and previous[0].metadata_json["events"] == latest
            and previous[0].metadata_json.get("gaps", []) == gaps
        ):
            continue
        artifact = db.scalar(
            select(SourceArtifact).where(
                SourceArtifact.adapter == ADAPTER,
                SourceArtifact.source_url == archive.url,
                SourceArtifact.content_hash == digest,
            )
        )
        if artifact is None:
            artifact = SourceArtifact(
                run_id=run.id,
                adapter=ADAPTER,
                artifact_type=ArtifactType.json
                if archive.url.startswith(LIBRARY)
                else ArtifactType.html,
                source_key=key,
                source_url=archive.url,
                content_hash=digest,
                http_status=200,
                storage_path="inline:metadata_json.conditional_body",
            )
            db.add(artifact)
        artifact.is_current = True
        artifact.metadata_json = {
            "conditional_body": archive.body,
            "chamber": chamber,
            "legislature": legislature,
            "events": latest,
            "gaps": gaps,
            "committee_name": archive.committee_name,
        }
        for version in previous:
            if version.id != artifact.id:
                version.is_current = False
    return skipped


def house_committees(html: str, legislature: int) -> dict[str, str]:
    # The House ignores ls_year on the roster. Once a newer roster is
    # positively identified, keep checking the original 94th archive URLs.
    roster = {code: unescape(name).strip() for code, name in COMMITTEE.findall(html)}
    selected = {k: v for k, v in roster.items() if k.startswith(str(legislature))}
    if (
        not selected
        and legislature == 94
        and any(re.fullmatch(r"(?:9[5-9]|1[0-9]{2})[0-9]{3}", code) for code in roster)
    ):
        return json.loads((DATA / "house_committees_94.json").read_text())
    return selected


def collect(chamber: str, legislature: int) -> tuple[list[Archive], list[str]]:
    through = datetime.now(MINNESOTA_TIME).date()
    with httpx.Client(
        timeout=httpx.Timeout(10, read=45), follow_redirects=True
    ) as client:
        if chamber == "house":
            # The House roster lists only the current legislature's committees.
            roster = fetch(
                client, f"{HOUSE}/comm/commemlist.asp", HOUSE_HOSTS, ls_year=legislature
            )
            committees = house_committees(roster.text, legislature)
        else:
            roster = fetch(
                client, f"{SENATE}/committees/", SENATE_HOSTS, ls=legislature
            )
            committees = {
                code: unescape(name).strip()
                for code, session, name in SENATE_COMMITTEE.findall(roster.text)
                if session == str(legislature)
            }
        if not committees:
            raise ValueError("No committees found for this legislature")

        def collect_committee(item):
            code, name = item
            if chamber == "house":
                path = f"{HOUSE}/htv/archivesCOMM.asp"
                query = {"comm": code, "ls_year": legislature}
            else:
                path = f"{SENATE}/committees/cmte_bill_index.php"
                query = {"ls": legislature, "cmte_id": code}
            url = f"{path}?{urlencode(query)}"
            for _ in range(2):
                try:
                    response = fetch(
                        client, url, HOUSE_HOSTS if chamber == "house" else SENATE_HOSTS
                    )
                    if chamber == "senate" and response.text.strip() == NO_SENATE_INDEX:
                        archive = collect_minutes(
                            client,
                            legislature=legislature,
                            code=code,
                            name=name,
                            through=through,
                        )
                        for gap in archive.gaps:
                            print(
                                f"Minutes gap for {name} ({code}) {gap['date']}: "
                                f"{gap['reason']} ({gap['status']})"
                            )
                        if any(gap["status"] == "unreviewed" for gap in archive.gaps):
                            print(f"Skipped {name} ({code}): unreviewed minutes gaps")
                            return code
                        return archive
                    if "</html>" not in response.text.lower():
                        raise ValueError("Incomplete archive response")
                    if chamber == "house":
                        if "House Committee Archives" not in response.text:
                            raise ValueError("House archive heading unavailable")
                        if NO_HOUSE_RECORDINGS in response.text:
                            # The same page answers an unknown committee code, so it
                            # neither verifies nor erases this committee's hearings.
                            print(f"No published recordings for {name} ({code})")
                            return None
                        events = parse_recordings(
                            response.text,
                            legislature=legislature,
                            code=code,
                            name=name,
                            through=through,
                        )
                    else:
                        events = parse_senate_index(
                            response.text,
                            legislature=legislature,
                            code=code,
                            name=name,
                            source_url=url,
                            through=through,
                        )
                    return Archive(code, url, response.text, events)
                except (httpx.HTTPError, ValueError) as exc:
                    failure = exc
            print(f"Skipped {name} ({code}): {failure}")
            return code

        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(collect_committee, committees.items()))
        return (
            [result for result in results if isinstance(result, Archive)],
            [result for result in results if isinstance(result, str)],
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chamber", choices=("house", "senate"))
    parser.add_argument("legislature", type=int)
    parser.add_argument(
        "--record", action="store_true", help="save in the selected database"
    )
    parser.add_argument("--target", choices=("local", "production"))
    parser.add_argument(
        "--dry-run", action="store_true", help="check sources without saving"
    )
    args = parser.parse_args()
    if args.dry_run and args.record:
        parser.error("--dry-run cannot be used with --record")
    if args.record != bool(args.target):
        parser.error("--record and --target must be used together")
    if args.legislature not in REGULAR_YEARS:
        parser.error("no reviewed regular session for that legislature")
    try:
        archives, skipped = collect(args.chamber, args.legislature)
    except (ValueError, httpx.HTTPError) as exc:
        parser.exit(1, f"{args.chamber}: {exc}\n")
    if not archives:
        parser.exit(1, f"{args.chamber}: no verified committee responses\n")
    events = [event for archive in archives for event in archive.events]
    print(
        f"{len(events)} bill hearings from {len(archives)} verified committee responses"
    )
    if args.record:
        engine = create_engine(
            database_url_for_target(args.target), connect_args=NO_PREPARED_STATEMENTS
        )
        try:
            with Session(engine) as db, db.begin():
                skipped = record(
                    db, args.chamber, args.legislature, archives, skipped=skipped
                )
        except ValueError as exc:
            parser.exit(1, f"{args.chamber}: {exc}\n")
        finally:
            engine.dispose()
    if skipped:
        parser.exit(1, f"Unverified committees: {', '.join(skipped)}\n")
    if args.record or args.dry_run:
        return
    if not events:
        raise ValueError("No bill hearings found, preserving the held index")
    output = DATA / f"{args.chamber}_hearing_archive.json.gz"
    data = json.loads(gzip.decompress(output.read_bytes())) if output.exists() else {}
    session = str(args.legislature)
    data[session] = canonical_events(events)
    if args.chamber == "senate":
        data.setdefault("minutes_gaps", {})[session] = {
            a.code: {"name": a.committee_name, "gaps": a.gaps}
            for a in archives
            if a.gaps
        }
    output.write_bytes(
        gzip.compress(json.dumps(data, separators=(",", ":")).encode(), mtime=0)
    )


if __name__ == "__main__":
    main()
