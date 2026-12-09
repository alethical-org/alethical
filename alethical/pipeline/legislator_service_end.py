"""Record when a legislator's service period ended, from the official record.

A member the official roster PDF no longer lists is switched off
(``is_current = False``) by ``reconcile_current_members``. That absence says the
seat is no longer theirs; it does not say when or why they left, so it can never
supply a date. The date comes from the Minnesota Legislative Reference Library
legislator record (``lrl.mn.gov/legdb/fulldetail?id={id}``), whose "Sessions
Served" block states each term's ``Term of Office: <start> to <end>``, marks an
``(unfinished term)`` and gives a ``Reason for unfinished term`` (Death,
Resigned, Elected to other office).

For each service period that is no longer current and has no end date, this
reads that record and writes ``end_date`` (plus the record's address in
``end_date_source_url``) only when all of these hold:

* exactly one block matches the period's session number, chamber and district,
  and the same term does not continue in a later session's block;
* that block's Term of Office end is an exact ``M/D/YYYY`` date;
* the end date is before today in Minnesota and falls inside the session's
  years (or the January after), so a Senate term spanning 2 sessions never
  stamps the first session's period with the later end.

Anything else leaves the period's end unknown. Nothing is inferred from an
election result, a roster absence or a session's dates.

Dry run is the default and prints each proposed date with its source:

    ALETHICAL_DATABASE_TARGET=production \\
        uv run python -m alethical.pipeline.legislator_service_end
    ALETHICAL_DATABASE_TARGET=production \\
        uv run python -m alethical.pipeline.legislator_service_end --write
"""

from __future__ import annotations

import argparse
import html
import os
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo

import requests
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from alethical.db.models import (
    Chamber,
    District,
    LegislativeSession,
    Legislator,
    LegislatorServicePeriod,
)
from alethical.db.session import (
    NO_PREPARED_STATEMENTS,
    database_url_for_target,
    normalize_database_url,
)
from alethical.pipeline.minnesota import fetch_text, http_session

LRL_RECORD_URL = "https://www.lrl.mn.gov/legdb/fulldetail?id={leg_id}"
MINNESOTA = ZoneInfo("America/Chicago")

_FIELD_RE = re.compile(r'ListView_termdata_ctrl(\d+)_(\w+)"[^>]*>([^<]*)')
_SESSION_RE = re.compile(
    r'ListView_termdata_ctrl(\d+)_HyperLink_sessiondetails"[^>]*href="[^"]*[?&]sess=(\d+)"',
    re.I,
)
_TERM_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4}) to (\d{1,2})/(\d{1,2})/(\d{4})$")


@dataclass(frozen=True)
class LrlTerm:
    """One "Sessions Served" block of an LRL legislator record, verbatim."""

    session_number: int
    body: str  # "house" | "senate"
    district: str
    term_of_office: str
    end: date | None
    unfinished: bool
    reason: str | None


@dataclass
class EndDateStats:
    periods_seen: int = 0
    no_record_id: int = 0
    fetch_errors: int = 0
    no_single_match: int = 0
    no_exact_end: int = 0
    not_yet_ended: int = 0
    outside_session: int = 0
    proposed: int = 0
    written: int = 0
    proposals: list[dict] = field(default_factory=list)


def _text(value: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(value).replace("\xa0", " ")).strip()


def lrl_record_id(profile_url: str | None) -> str | None:
    """The LRL legislator id carried by a stored member profile address.

    Senate ``member_bio.php?leg_id=N``, House ``/members/profile/N`` (House id
    equals LRL id) and LRL ``fulldetail?ID=N`` all carry the same number."""
    url = profile_url or ""
    match = re.search(r"[?&](?:leg_id|id)=(\d+)", url, re.I) or re.search(
        r"/profile/(\d+)", url
    )
    return match.group(1) if match else None


def _normal_district(code: str) -> str:
    return code.strip().upper().lstrip("0")


def parse_lrl_terms(html_text: str) -> list[LrlTerm]:
    """Every Sessions Served block whose session, body, district and term read."""
    cleaned = re.sub(r"<!--.*?-->", "", html_text, flags=re.S)
    fields: dict[int, dict[str, str]] = defaultdict(dict)
    for index, name, value in _FIELD_RE.findall(cleaned):
        fields[int(index)].setdefault(name, _text(value))
    sessions = {
        int(index): int(number) for index, number in _SESSION_RE.findall(cleaned)
    }
    terms = []
    for index, number in sorted(sessions.items()):
        block = fields.get(index, {})
        body = block.get("Label_body", "").lower()
        district = block.get("Labeldist", "")
        term_of_office = block.get("Labelterm", "")
        if body not in {"house", "senate"} or not district or not term_of_office:
            continue
        end = None
        if match := _TERM_RE.fullmatch(term_of_office):
            month, day, year = (int(part) for part in match.groups()[3:])
            try:
                end = date(year, month, day)
            except ValueError:
                end = None
        terms.append(
            LrlTerm(
                session_number=number,
                body=body,
                district=district,
                term_of_office=term_of_office,
                end=end,
                unfinished="unfinished term" in block.get("Label_unfin", "").lower(),
                reason=block.get("label_unfinished") or None,
            )
        )
    return terms


def matching_term(
    terms: list[LrlTerm], *, session_number: int, chamber: str, district: str
) -> LrlTerm | None:
    found = [
        term
        for term in terms
        if term.session_number == session_number
        and term.body == chamber
        and _normal_district(term.district) == _normal_district(district)
    ]
    if len(found) != 1:
        return None
    term = found[0]
    # A Senate term spans 2 sessions and both blocks repeat its Term of Office;
    # only the later session's period ends with it.
    continues = any(
        other.session_number > session_number
        and other.body == term.body
        and _normal_district(other.district) == _normal_district(term.district)
        and other.term_of_office == term.term_of_office
        for other in terms
    )
    return None if continues else term


def ended_periods(db: Session, *, legislator: str | None = None):
    stmt = (
        select(
            LegislatorServicePeriod,
            Legislator.full_name,
            Chamber.chamber_type,
            District.code,
            LegislativeSession,
        )
        .join(Legislator, Legislator.id == LegislatorServicePeriod.legislator_id)
        .join(Chamber, Chamber.id == LegislatorServicePeriod.chamber_id)
        .join(District, District.id == LegislatorServicePeriod.district_id)
        .join(
            LegislativeSession,
            LegislativeSession.id == LegislatorServicePeriod.session_id,
        )
        .where(
            LegislatorServicePeriod.is_current.is_(False),
            LegislatorServicePeriod.end_date.is_(None),
            District.code.not_like("%-unknown"),
        )
        .order_by(Legislator.sort_name, LegislativeSession.session_number)
    )
    if legislator:
        stmt = stmt.where(Legislator.full_name.ilike(f"%{legislator}%"))
    return db.execute(stmt).all()


def backfill(
    db: Session,
    *,
    dry_run: bool = True,
    today: date | None = None,
    sess: requests.Session | None = None,
    legislator: str | None = None,
) -> EndDateStats:
    today = today or datetime.now(MINNESOTA).date()
    sess = sess or http_session()
    stats = EndDateStats()
    records: dict[str, list[LrlTerm] | None] = {}
    for period, name, chamber_type, district, session in ended_periods(
        db, legislator=legislator
    ):
        stats.periods_seen += 1
        chamber = getattr(chamber_type, "value", chamber_type)
        label = f"{name} [{chamber} {district}, session {session.session_number}]"
        record_id = lrl_record_id(period.profile_url)
        if record_id is None:
            stats.no_record_id += 1
            print(f"skip {label}: no LRL id in {period.profile_url!r}")
            continue
        url = LRL_RECORD_URL.format(leg_id=record_id)
        if record_id not in records:
            try:
                records[record_id] = parse_lrl_terms(fetch_text(sess, url))
            except Exception as exc:  # noqa: BLE001
                records[record_id] = None
                print(f"skip {label}: could not read {url}: {exc}")
        terms = records[record_id]
        if terms is None:
            stats.fetch_errors += 1
            continue
        term = matching_term(
            terms,
            session_number=session.session_number,
            chamber=chamber,
            district=district,
        )
        if term is None:
            stats.no_single_match += 1
            print(f"skip {label}: no single matching term block at {url}")
            continue
        if term.end is None:
            stats.no_exact_end += 1
            print(
                f"skip {label}: Term of Office {term.term_of_office!r} has no exact end"
            )
            continue
        if term.end >= today:
            stats.not_yet_ended += 1
            print(f"skip {label}: stated end {term.end} is not before {today}")
            continue
        if not session.year_start <= term.end.year <= session.year_end + 1:
            stats.outside_session += 1
            print(f"skip {label}: stated end {term.end} is outside the session's years")
            continue
        stats.proposed += 1
        reason = term.reason or (
            "unfinished term" if term.unfinished else "no reason stated"
        )
        stats.proposals.append(
            {
                "period_id": str(period.id),
                "name": name,
                "end_date": term.end.isoformat(),
                "reason": reason,
                "source_url": url,
            }
        )
        print(
            f"{'propose' if dry_run else 'write'} {label}: end {term.end} ({reason}) {url}"
        )
        if dry_run:
            continue
        period.end_date = term.end
        period.end_date_source_url = url
        db.commit()
        stats.written += 1
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Record ended legislator service periods from LRL records."
    )
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--write", action="store_true", help="Commit proposed dates.")
    parser.add_argument("--legislator", default=None, help="Name substring.")
    args = parser.parse_args()
    url = database_url_for_target(
        os.environ.get("ALETHICAL_DATABASE_TARGET"), args.database_url
    )
    engine = create_engine(
        normalize_database_url(url),
        pool_pre_ping=True,
        connect_args=NO_PREPARED_STATEMENTS,
    )
    with Session(engine) as db:
        stats = backfill(db, dry_run=not args.write, legislator=args.legislator)
    stats.proposals = []
    print(stats)


if __name__ == "__main__":
    main()
