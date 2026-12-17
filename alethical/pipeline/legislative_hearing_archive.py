"""Build the held hearing index from Minnesota House and Senate records."""

import argparse
import gzip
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
    if recordings and not matched:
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


ADAPTER = "minnesota_hearing_archive"


@dataclass(frozen=True)
class Archive:
    code: str
    url: str
    body: str
    events: list


def canonical_events(events: list) -> list:
    return sorted({(row[0], row[1], *row[3:6]): list(row) for row in events}.values())


def record(
    db: Session,
    chamber: str,
    legislature: int,
    archives: list[Archive],
    *,
    skipped: list[str] | None = None,
) -> None:
    if not archives:
        raise ValueError("No verified committee responses, preserving the held index")
    skipped = sorted(skipped or [])
    verified = sorted(archive.code for archive in archives)
    target = f"{chamber}:{legislature}"
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:source))"),
        {"source": f"{ADAPTER}:{target}"},
    )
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
        },
    )
    db.add(run)
    db.flush()
    for archive in archives:
        key = f"{target}:{archive.code}"
        digest = sha256(archive.body.encode()).hexdigest()
        previous = db.scalars(
            select(SourceArtifact)
            .where(
                SourceArtifact.adapter == ADAPTER,
                SourceArtifact.source_key == key,
                SourceArtifact.is_current.is_(True),
            )
            .order_by(SourceArtifact.fetched_at, SourceArtifact.id)
        ).all()
        # Replace only this verified committee. A correction or withdrawal must
        # leave the reader's list while the original page stays in source history.
        latest = canonical_events(archive.events)
        if len(previous) == 1 and previous[0].metadata_json["events"] == latest:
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
                artifact_type=ArtifactType.html,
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
        }
        for version in previous:
            if version.id != artifact.id:
                version.is_current = False


def collect(chamber: str, legislature: int) -> tuple[list[Archive], list[str]]:
    through = datetime.now(MINNESOTA_TIME).date()
    with httpx.Client(timeout=10, follow_redirects=True) as client:
        if chamber == "house":
            roster = client.get(
                f"{HOUSE}/comm/commemlist.asp", params={"ls_year": legislature}
            )
            roster.raise_for_status()
            committees = {
                code: unescape(name).strip()
                for code, name in COMMITTEE.findall(roster.text)
                if code.startswith(str(legislature))
            }
        else:
            roster = client.get(f"{SENATE}/committees/", params={"ls": legislature})
            roster.raise_for_status()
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
                    response = client.get(url)
                    response.raise_for_status()
                    if (
                        chamber == "senate"
                        and legislature == 94
                        and code in {"3136", "3137"}
                        and response.text.strip() == "no senate_action_view"
                    ):
                        # Two legacy subcommittees publish no index. Only the
                        # historical verification run has this known exception.
                        print(f"No published index for {name} ({code})")
                        return None
                    if "</html>" not in response.text.lower():
                        raise ValueError("Incomplete archive response")
                    if chamber == "house":
                        if "House Committee Archives" not in response.text:
                            raise ValueError("House archive heading unavailable")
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
                record(db, args.chamber, args.legislature, archives, skipped=skipped)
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
    output.write_bytes(
        gzip.compress(json.dumps(data, separators=(",", ":")).encode(), mtime=0)
    )


if __name__ == "__main__":
    main()
