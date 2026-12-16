#!/usr/bin/env python3
"""Backfill legislator elected/term, biography, and city of residence from
official member pages.

For each CURRENT legislator service period, fetch its stored ``profile_url``
(the official House ``.../members/profile/{id}`` or Senate
``member_bio.php?leg_id={id}`` page) and parse:

* ``elected`` -- verbatim value after "Elected:" (e.g. "2020, re-elected 2022").
* ``term`` -- verbatim value after "Term:" (e.g. "2nd").
* biography -- House: a clean prose bio assembled from the VERBATIM
  Occupation / Education / Family biographical fields on the House profile page.
  Senate: the official ``member_bio`` pages carry NO biographical prose, so the
  bio is sourced from the Minnesota Legislative Reference Library legislator
  record (``lrl.mn.gov/legdb/fulldetail?id={leg_id}``, keyed by the same
  ``leg_id`` embedded in the Senate ``profile_url``), assembled from its VERBATIM
  Occupation / Education fields.
* represented_city -- the member's CURRENT city of residence, read from the LRL
  record's newest term (``Residence:`` field). Sourced from the LRL for EVERY
  member (House profile id == LRL id), so the one record serves both chambers.
  Grounded-answers: this is a real residence the source states, never a city
  guessed from the bio's high-school or workplace mention.

Grounded-answers throughout: only what the source states -- no facts are
invented, and missing content stays null.

``elected`` / ``term`` / ``represented_city`` are written onto the current
LegislatorServicePeriod; ``biography`` onto the Legislator. Per-record commit,
idempotent, robust to a member page missing any field. Mirrors the flags/
structure of ``alethical/pipeline/votes.py``.

Run money-free (no LLM / paid APIs) against production with:

    ALETHICAL_DATABASE_TARGET=production \\
        uv run python -m alethical.pipeline.legislator_bio_backfill --write
"""

from __future__ import annotations

import argparse
import html as htmllib
import os
import re
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

import requests
from sqlalchemy import and_, create_engine, or_, select
from sqlalchemy.orm import Session

from alethical.pipeline.http_text import response_text
from alethical.pipeline.minnesota import HOUSE_PROFILE_HOSTS
from alethical.db import models as schema
from alethical.db.session import (
    NO_PREPARED_STATEMENTS,
    database_url_for_target,
    normalize_database_url,
)

Chamber = schema.Chamber
Legislator = schema.Legislator
LegislatorServicePeriod = schema.LegislatorServicePeriod

TIMEOUT_SECONDS = 30
MAX_RETRIES = 3
USER_AGENT = "Alethical Bio Backfill/0.1"

# Ordered set of House "Biographical Information" fields folded into the prose
# bio (Elected/Term are captured separately into their own columns). Kept
# explicit and small so the bio is predictable and stays grounded.
HOUSE_BIO_FIELDS = ("Occupation", "Education", "Family")

# The Senate member_bio pages carry no biographical prose, so Senate bios come
# from the Legislative Reference Library legislator record, keyed by the same
# numeric leg_id embedded in the Senate profile_url (member_bio.php?leg_id=...).
LRL_BIO_URL = "https://www.lrl.mn.gov/legdb/fulldetail?id={leg_id}"


@dataclass(frozen=True)
class ParsedBio:
    elected: str | None
    term: str | None
    biography: str | None


@dataclass
class BackfillStats:
    service_periods_seen: int = 0
    profiles_fetched: int = 0
    profiles_reused: int = 0
    elected_parsed: int = 0
    term_parsed: int = 0
    biography_parsed: int = 0
    city_parsed: int = 0
    no_profile_url: int = 0
    fetch_errors: int = 0
    write_errors: int = 0
    source_errors: int = 0
    written: int = 0
    cleared: int = 0


def normalize_space(value: str) -> str:
    value = htmllib.unescape(value)
    value = re.sub(r"<br\s*/?>", " ", value, flags=re.I)
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", value.replace("\xa0", " ")).strip()


def strip_comments(html_text: str) -> str:
    """Drop HTML comments so we never parse commented-out markup as content.

    The Senate member pages frequently ship their "Biographical Details" block
    commented out (``<!-- <h4>Biographical Details:</h4> -->``); without this a
    naive match captures comment artifacts (``--> <!--``) as a bogus bio."""
    return re.sub(r"<!--.*?-->", "", html_text, flags=re.S)


def fetch_text(sess: requests.Session, url: str) -> str:
    last_error: Exception | None = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = sess.get(url, timeout=TIMEOUT_SECONDS)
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
    raise RuntimeError(f"Failed to fetch {url}: {last_error}")


def extract_labeled(html_text: str, label: str) -> str | None:
    """Verbatim value after ``<strong>Label:</strong>`` up to the next tag.

    Both the House "Biographical Information" list and the Senate "Legislative
    Service" table use this ``<strong>Elected:</strong> value`` /
    ``<strong>Term:</strong> value`` shape, so one extractor serves both."""
    match = re.search(
        r"<strong>\s*" + re.escape(label) + r"\s*:\s*</strong>\s*([^<]*)",
        html_text,
        flags=re.I,
    )
    if not match:
        return None
    value = normalize_space(match.group(1))
    return value or None


def bio_sentence(label: str, value: str) -> str:
    """Turn a verbatim ``<Label>: value`` field into one label-free sentence.

    Handles two source quirks seen on House member pages without inventing any
    content (grounded-neutrality — only case and punctuation are touched):

    * A redundant leading label embedded in the value itself. Ned Carroll's
      Family ``<li>`` renders as ``<strong>Family:</strong> Family: married, 3
      children.`` -- the ``Family:`` prefix would be duplicated once we drop the
      visible labels, so strip it and capitalize the now-leading word so the
      value still reads as a sentence. This fires only for the abnormal
      embedded-label case, leaving cleanly-authored values (which start with a
      capital already) untouched.
    * A value that already ends in a period; collapse so appending our own
      cannot produce ``..``.
    """
    stripped = re.sub(rf"^{re.escape(label)}\s*:\s*", "", value, flags=re.I)
    if stripped and stripped != value:
        stripped = stripped[0].upper() + stripped[1:]
    return re.sub(r"\.+$", ".", f"{stripped.strip()}.")


def parse_house_bio(html_text: str) -> ParsedBio:
    elected = extract_labeled(html_text, "Elected")
    term = extract_labeled(html_text, "Term")

    block_match = re.search(
        r"<h4>\s*Biographical Information:\s*</h4>\s*<ul[^>]*>(.*?)</ul>",
        html_text,
        flags=re.I | re.S,
    )
    fields: dict[str, str] = {}
    if block_match:
        for li_match in re.finditer(
            r"<li[^>]*>(.*?)</li>", block_match.group(1), flags=re.I | re.S
        ):
            label_match = re.search(
                r"<strong>\s*(.*?)\s*:\s*</strong>\s*(.*)",
                li_match.group(1),
                flags=re.I | re.S,
            )
            if label_match:
                key = normalize_space(label_match.group(1))
                value = normalize_space(label_match.group(2))
                if value:
                    fields[key] = value

    # Label-free prose to match the profile design (e.g. "Business owner. B.A.,
    # …. Married, spouse Doug, 6 children."), not "Occupation: … Education: …".
    # Values stay VERBATIM from the source — only the field labels are dropped,
    # so nothing is fabricated (grounded-neutrality).
    sentences = [
        bio_sentence(field, fields[field])
        for field in HOUSE_BIO_FIELDS
        if fields.get(field)
    ]
    biography = " ".join(sentences) or None
    return ParsedBio(elected=elected, term=term, biography=biography)


def parse_senate_bio(html_text: str) -> ParsedBio:
    # The Senate member_bio page supplies Elected/Term; it carries NO
    # biographical prose (verified live -- only Legislative Assistant / Elected /
    # Term), so the Senate biography is sourced separately from the LRL record
    # (see parse_lrl_bio). Biography stays None here (grounded-answers: never
    # fabricate a bio the page does not show).
    elected = extract_labeled(html_text, "Elected")
    term = extract_labeled(html_text, "Term")
    return ParsedBio(elected=elected, term=term, biography=None)


def _as_sentence(value: str) -> str:
    """Trailing-punctuation-normalized clause: strip stray ``; , .`` then one dot.

    Keeps the source value VERBATIM (only trailing separators are normalized) so
    a field like ``"M.D.;"`` reads as ``"M.D."`` rather than ``"M.D.;."``."""
    return value.rstrip(" ;,.") + "."


# The LRL record uses these literal strings to mean "the member reported no
# value" -- they are data-absence sentinels, NOT biographical content, so they
# must never surface as a bio (grounded-neutrality: absence is null, not text).
_LRL_ABSENCE_SENTINELS = {"none listed", "not listed", "none", "n/a", "na", "unknown"}


def _lrl_value(raw_html: str) -> str | None:
    """Normalized VERBATIM value, or None if empty or a data-absence sentinel."""
    value = normalize_space(raw_html)
    if not value or value.strip().lower().rstrip(".") in _LRL_ABSENCE_SENTINELS:
        return None
    return value


def parse_lrl_bio(html_text: str) -> str | None:
    """Assemble a label-free prose bio from the LRL record's Occupation/Education.

    The Legislative Reference Library legislator record renders these as
    ``<strong>Occupation (when first elected): </strong> <span>value</span>`` and
    a single ``LabelEducation`` span whose entries are ``<br />``-separated. Only
    the field labels are dropped and the entry/trailing separators normalized --
    every displayed value is VERBATIM from the source (grounded-neutrality).
    ``None listed`` and similar data-absence sentinels are treated as null so
    they never surface as bio text."""
    cleaned = strip_comments(html_text)

    occupation = None
    occ_match = re.search(
        r"Occupation \(when first elected\):\s*</span>\s*<span[^>]*>(.*?)</span>",
        cleaned,
        flags=re.I | re.S,
    )
    if occ_match:
        occupation = _lrl_value(occ_match.group(1))

    education_entries: list[str] = []
    edu_match = re.search(
        r'<span id="[^"]*LabelEducation"[^>]*>(.*?)</span>',
        cleaned,
        flags=re.I | re.S,
    )
    if edu_match:
        # Split BEFORE normalize_space (which folds <br> into spaces) so each
        # school stays its own clause instead of a run-together semicolon soup.
        for raw_entry in re.split(r"<br\s*/?>", edu_match.group(1), flags=re.I):
            entry = _lrl_value(raw_entry)
            if entry:
                education_entries.append(entry)

    sentences = [_as_sentence(occupation)] if occupation else []
    sentences += [_as_sentence(entry) for entry in education_entries]
    return " ".join(sentences) or None


def parse_lrl_city(html_text: str) -> str | None:
    """The member's CURRENT city of residence from the LRL record.

    The LRL "Terms" block lists one Residence per term, newest first, as
    ``<b>Residence: </b> <span id="...termdata_ctrl0_Labelresidence">Bloomington
    </span>`` -- ``ctrl0`` is the current term. We take the FIRST such value so
    the city tracks the member's present district (grounded-answers: a real
    residence the source states). An empty value or data-absence sentinel stays
    null (reuses the same guard as the bio fields)."""
    cleaned = strip_comments(html_text)
    match = re.search(r"Labelresidence[^>]*>(.*?)</span>", cleaned, flags=re.I | re.S)
    if not match:
        return None
    return _lrl_value(match.group(1))


def lrl_id_from_profile_url(profile_url: str) -> str | None:
    """Extract the numeric LRL legislator id from a member profile_url.

    The same id keys the LRL record for both chambers -- the Senate url carries
    it as ``member_bio.php?leg_id={id}`` and the House url as
    ``/members/profile/{id}`` or ``/members/members.asp?id={id}``. Only the known
    House endpoint makes a generic id a legislator identifier."""
    parts = urlsplit(profile_url or "")
    if (
        parts.hostname in HOUSE_PROFILE_HOSTS
        and parts.path.lower() == "/members/members.asp"
    ):
        legacy = re.fullmatch(r"id=([0-9]+)", parts.query, re.I)
        return legacy.group(1) if legacy else None
    match = re.search(r"leg_id=(\d+)", profile_url or "") or re.search(
        r"/profile/(\d+)", profile_url or ""
    )
    return match.group(1) if match else None


def parse_bio(html_text: str, profile_url: str, chamber_slug: str) -> ParsedBio:
    cleaned = strip_comments(html_text)
    if chamber_slug == "house" or urlsplit(profile_url).hostname in HOUSE_PROFILE_HOSTS:
        return parse_house_bio(cleaned)
    return parse_senate_bio(cleaned)


def current_service_rows(
    db: Session,
    *,
    only_missing: bool,
    legislator: str | None,
    chamber: str | None,
    city_only: bool = False,
) -> list[tuple[LegislatorServicePeriod, Legislator, str]]:
    stmt = (
        select(LegislatorServicePeriod, Legislator, Chamber.slug)
        .join(Legislator, Legislator.id == LegislatorServicePeriod.legislator_id)
        .join(Chamber, Chamber.id == LegislatorServicePeriod.chamber_id)
        .where(
            LegislatorServicePeriod.is_current.is_(True),
        )
        .order_by(Chamber.slug, Legislator.sort_name)
    )
    if only_missing:
        if city_only:
            stmt = stmt.where(LegislatorServicePeriod.represented_city.is_(None))
        else:
            # A row is "missing" if its elected+term were never captured OR its
            # city is still null (the newer represented_city field, #551).
            stmt = stmt.where(
                or_(
                    and_(
                        LegislatorServicePeriod.elected.is_(None),
                        LegislatorServicePeriod.term.is_(None),
                    ),
                    LegislatorServicePeriod.represented_city.is_(None),
                )
            )
    if chamber:
        stmt = stmt.where(Chamber.slug == chamber)
    if legislator:
        stmt = stmt.where(_legislator_filter(legislator))
    return [
        (period, leg, str(chamber_slug))
        for period, leg, chamber_slug in db.execute(stmt).all()
    ]


def _legislator_filter(legislator: str):
    """Match --legislator against the legislator id (UUID) or a name substring."""
    if re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        legislator,
        flags=re.I,
    ):
        return Legislator.id == legislator
    return Legislator.full_name.ilike(f"%{legislator}%")


def backfill(
    db: Session,
    *,
    dry_run: bool,
    only_missing: bool,
    limit: int | None,
    legislator: str | None,
    chamber: str | None,
    city_only: bool = False,
    source_session=None,
    profile_pages: dict[str, str] | None = None,
) -> BackfillStats:
    stats = BackfillStats()
    rows = current_service_rows(
        db,
        only_missing=only_missing,
        legislator=legislator,
        chamber=chamber,
        city_only=city_only,
    )
    if limit is not None:
        rows = rows[:limit]

    sess = source_session or requests.Session()
    sess.headers.update({"User-Agent": USER_AGENT})

    for period, legislator_row, chamber_slug in rows:
        stats.service_periods_seen += 1
        profile_url = period.profile_url
        if not profile_url:
            stats.no_profile_url += 1
            continue
        if city_only:
            parsed = ParsedBio(elected=None, term=None, biography=None)
        else:
            saved = profile_pages.get(profile_url) if profile_pages else None
            parsed = parse_bio(saved, profile_url, chamber_slug) if saved else None
            if (
                parsed
                and parsed.elected
                and parsed.term
                and (chamber_slug == "senate" or parsed.biography)
            ):
                stats.profiles_reused += 1
            else:
                try:
                    html_text = fetch_text(sess, profile_url)
                except Exception as exc:  # noqa: BLE001
                    stats.fetch_errors += 1
                    print(
                        f"fetch error: {legislator_row.full_name} {profile_url}: {exc}"
                    )
                    continue
                stats.profiles_fetched += 1
                parsed = parse_bio(html_text, profile_url, chamber_slug)

        # The LRL record supplies the current city of residence for EVERY member,
        # and doubles as the bio fallback when the member page carries none (the
        # Senate always; the House only where Biographical Information is blank).
        # LRL is keyed by the same id embedded in the profile_url (House profile
        # id == LRL id), so fetch it once and read both the city (always) and the
        # bio (only if still missing) from that single response.
        biography = parsed.biography
        city: str | None = None
        lrl_ok = False
        lrl_id = lrl_id_from_profile_url(profile_url)
        if lrl_id:
            lrl_url = LRL_BIO_URL.format(leg_id=lrl_id)
            try:
                lrl_html = fetch_text(sess, lrl_url)
                cleaned = strip_comments(lrl_html)
                has_city = re.search(r"Labelresidence[^>]*>", cleaned, re.I)
                has_occupation = re.search(
                    r"Occupation \(when first elected\):\s*</span>\s*<span[^>]*>",
                    cleaned,
                    re.I | re.S,
                )
                has_education = re.search(r'LabelEducation"[^>]*>', cleaned, re.I)
                if not has_city and not (has_occupation and has_education):
                    stats.source_errors += 1
                else:
                    city = parse_lrl_city(lrl_html)
                    if biography is None and not city_only:
                        biography = parse_lrl_bio(lrl_html)
                        if not (has_occupation and has_education):
                            stats.source_errors += 1
                    # Clearing a held bio needs both recognized fields, not just
                    # an HTTP 200 or a surviving residence field on a partial page.
                    lrl_ok = bool(has_occupation and has_education)
            except Exception as exc:  # noqa: BLE001
                stats.fetch_errors += 1
                print(f"lrl fetch error: {legislator_row.full_name} {lrl_url}: {exc}")
        parsed = ParsedBio(
            elected=parsed.elected, term=parsed.term, biography=biography
        )

        if parsed.elected:
            stats.elected_parsed += 1
        if parsed.term:
            stats.term_parsed += 1
        if parsed.biography:
            stats.biography_parsed += 1
        if city:
            stats.city_parsed += 1

        print(
            f"[{chamber_slug}] {legislator_row.full_name}: "
            f"elected={parsed.elected!r} term={parsed.term!r} city={city!r}"
        )
        if parsed.biography:
            print(f"    bio: {parsed.biography}")

        if dry_run:
            continue

        # Per-record commit isolates a write failure to its own row (leaving it
        # to be retried on a re-run) rather than crashing the whole backfill.
        try:
            if city_only:
                # Launch backfills are additive: write a supported city only
                # into rows selected as missing, and never touch biography,
                # elected, or term data.
                if city is None:
                    continue
                period.represented_city = city
                db.commit()
                stats.written += 1
                continue

            # A partial page cannot erase fields which were previously present.
            if parsed.elected:
                period.elected = parsed.elected
            if parsed.term:
                period.term = parsed.term
            # Only touch the city when LRL actually answered, so a transient LRL
            # fetch failure never wipes a previously-ingested value (elected/term
            # come from the member page, which already succeeded above).
            if city:
                period.represented_city = city
            if parsed.biography:
                legislator_row.biography = parsed.biography
            elif lrl_ok and legislator_row.biography is not None:
                # LRL is the authoritative bio source and successfully returned
                # nothing (e.g. an occupation of "None listed") -- clear a stale
                # value so a data-absence sentinel never lingers on the profile.
                legislator_row.biography = None
                stats.cleared += 1
            db.commit()
            stats.written += 1
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            stats.write_errors += 1
            print(f"write error: {legislator_row.full_name}: {exc}")

    return stats


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Backfill legislator elected/term and biography from official "
            "member pages (money-free, idempotent)."
        )
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="Explicit DB URL; otherwise ALETHICAL_DATABASE_TARGET selects it.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Parse + print only.")
    parser.add_argument("--write", action="store_true", help="Commit parsed values.")
    parser.add_argument(
        "--only-missing",
        action="store_true",
        help="Only rows still missing data: elected+term never captured, or "
        "represented_city (#551) still null.",
    )
    parser.add_argument(
        "--city-only",
        action="store_true",
        help="Write only supported missing residence cities; leave all other fields unchanged.",
    )
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument(
        "--legislator",
        default=None,
        help="Restrict to one legislator by id (UUID) or name substring.",
    )
    parser.add_argument(
        "--chamber",
        default=None,
        choices=("house", "senate"),
        help="Restrict to one chamber (e.g. senate for the LRL bio backfill).",
    )
    args = parser.parse_args()

    if args.city_only and not args.only_missing:
        raise SystemExit(
            "--city-only requires --only-missing so existing cities are never overwritten."
        )
    if not args.dry_run and not args.write:
        raise SystemExit("Pass --dry-run to preview or --write to commit.")

    url = database_url_for_target(
        os.environ.get("ALETHICAL_DATABASE_TARGET"), args.database_url
    )
    engine = create_engine(
        normalize_database_url(url),
        pool_pre_ping=True,
        connect_args=NO_PREPARED_STATEMENTS,
    )
    with Session(engine) as db:
        stats = backfill(
            db,
            dry_run=args.dry_run,
            only_missing=args.only_missing,
            limit=args.limit,
            legislator=args.legislator,
            chamber=args.chamber,
            city_only=args.city_only,
        )
    print(stats)


if __name__ == "__main__":
    main()
