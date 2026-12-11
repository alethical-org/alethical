"""Source-backed office listings, documented affiliations and committee transfers."""

from functools import lru_cache
from datetime import date
from pathlib import Path
from typing import Literal
import hashlib
import json
import re
import threading

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, select, or_

from alethical.api.services import (
    committee_finance,
    finance_officer_groups as groups,
    investigation_documents,
)
from alethical.api.services.finance_workspace_evidence import bounded_findings, digest
from alethical.db import models as m
from alethical.db.models import CampaignFinanceExpenditureRow as Payment


class RoleScope(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Literal["role_records"] = "role_records"
    view: Literal["officers", "connections", "transfers", "caucus"] = "officers"
    q: str = Field("", max_length=200, pattern=r"^[^\x00]*$")
    grouped: bool = False
    person: str = Field("", max_length=200)
    committee: str = Field("", max_length=30)
    role: Literal["", "Chair", "Treasurer", "Deputy treasurer"] = ""
    jurisdiction: Literal["", "Minnesota", "Federal"] = ""
    relation: Literal["owned", "other"] = "owned"
    during: bool = True
    year: int | None = Field(None, ge=1900, le=2100)
    cutoff: date | None = None
    direction: Literal["received", "sent"] = "received"


@lru_cache(maxsize=1)
def catalog():
    return json.loads(
        (Path(__file__).resolve().parents[2] / "data/roles/officers.json").read_text()
    )


def confirmed_person(key):
    return key in catalog()["confirmed_person_ids"]


def citation(key):
    if ref := catalog()["document_sources"].get(key):
        return investigation_documents._citation(ref).model_dump()
    source, url, locator, retrieved, sha = catalog()["sources"][key]
    return {
        "source": source,
        "source_url": url,
        "locator": locator,
        "retrieved_at": retrieved,
        "source_version": "sha256:" + sha,
        "original_url": url,
    }


RECORD_LABELS = {
    "registration_page": "Board committee page",
    "report_cover": "Report cover",
    "notice": "24-hour notice",
}
_ROLE_SLUG = {"Chair": "chair", "Treasurer": "treasurer", "Deputy treasurer": "deputy"}
_listings_lock = threading.Lock()
_listings_cache: dict = {}


def _name_key(name):
    return " ".join((name or "").casefold().replace(".", " ").split())


def _row_id(prefix, *parts):
    """Stable, address-safe id: readable parts plus a short hash of the exact name."""
    *readable, name = parts
    tag = hashlib.sha256(name.encode()).hexdigest()[:8]
    slug = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")[:40]
    return "-".join([prefix, *map(str, readable), slug, tag])


def _day_text(value):
    return f"{value:%B} {value.day}, {value.year}"


def _span(dates):
    first, last = min(dates), max(dates)
    if first == last:
        return _day_text(first)
    if first.year == last.year:
        return f"{first:%B} {first.day} to {_day_text(last)}"
    return f"{_day_text(first)} to {_day_text(last)}"


def _strip_fragment(url):
    return (url or "").split("#", 1)[0]


def _latest_runs(db):
    runs = {}
    for run in db.scalars(
        select(m.CampaignFinanceOfficerRun)
        .where(m.CampaignFinanceOfficerRun.status == "published")
        .order_by(m.CampaignFinanceOfficerRun.finished_at.desc())
    ):
        runs.setdefault(run.source_kind, run)
    return runs


def _notice_rows(db):
    N = m.CampaignFinanceContributionNotice
    return db.execute(
        select(
            N.registration_number,
            N.filing_year,
            N.notice_period,
            N.special_election,
            N.board_notice_id,
            N.committee_name_as_filed,
            N.committee_name_as_listed,
            N.treasurer_name,
            N.submitted_on,
            N.listed_on,
            N.document_hash,
            N.fetched_at,
        ).where(
            N.parse_error.is_(None),
            func.length(func.trim(func.coalesce(N.treasurer_name, ""))) > 0,
        )
    ).all()


def _notice_url(row):
    from alethical.pipeline.campaign_finance_notices import notice_pdf_url

    return (
        notice_pdf_url(
            f"{row.filing_year % 100:02d}",
            row.notice_period,
            row.special_election,
            row.registration_number,
            row.board_notice_id,
        )
        + "#page=1"
    )


def _listing_row(prefix, key_parts, rows, *, role, committee, record, period, observed):
    name = rows[0]["name"]
    row_id = _row_id(prefix, *key_parts, name)
    row = {
        "id": row_id,
        "person_id": row_id,
        "name_as_filed": name,
        "registration": rows[0]["registration"],
        "committee": committee,
        "role": role,
        "period": period,
        "supported_start": None,
        "supported_end": None,
        "jurisdiction": "Minnesota",
        "observation_date": observed.isoformat(),
        "record": record,
        "records": len(rows),
        "listing_year": observed.year,
        "citations": [r["citation"] for r in rows],
    }
    # The raw report/notice finding can already hold several written variants.
    # Keep each literal spelling next to the citation that printed it.
    if any(item["name"] != name for item in rows):
        row["_officer_records"] = [
            {
                **groups.source_record(row),
                "name": item["name"],
                "period": item["citation"].get("locator") or period,
                "citations": [item["citation"]],
            }
            for item in rows
        ]
    return row


def _group(items, key):
    groups = {}
    for item in items:
        groups.setdefault(key(item), []).append(item)
    return groups


def _build_listings(db, runs, notices):
    rows = []
    registration = runs.get("registration_page")
    covers = runs.get("report_cover")
    by_run = {}
    if registration or covers:
        ids = [r.id for r in (registration, covers) if r]
        for listing in db.scalars(
            select(m.CampaignFinanceOfficerListing).where(
                m.CampaignFinanceOfficerListing.run_id.in_(ids)
            )
        ):
            by_run.setdefault(listing.source_kind, []).append(listing)
    for listing in by_run.get("registration_page", []):
        citation_ = {
            "source": "Minnesota Campaign Finance Board",
            "source_url": listing.source_url,
            "locator": listing.locator,
            "retrieved_at": listing.observed_on.isoformat(),
            "source_version": "sha256:" + listing.source_hash,
            "original_url": listing.source_url,
        }
        rows.append(
            _listing_row(
                "board-page",
                (listing.registration_number, _ROLE_SLUG[listing.role]),
                [
                    {
                        "name": listing.name_as_filed,
                        "registration": listing.registration_number,
                        "citation": citation_,
                    }
                ],
                role=listing.role,
                committee=listing.committee_name_as_filed
                or "Registration " + listing.registration_number,
                record=RECORD_LABELS["registration_page"],
                period="Listed on the Board's committee page copied "
                + _day_text(listing.observed_on)
                + " · service dates unconfirmed",
                observed=listing.observed_on,
            )
        )
    cover_items = [
        {
            "name": listing.name_as_filed,
            "registration": listing.registration_number,
            "year": listing.filing_year,
            "role": listing.role,
            "committee": listing.committee_name_as_filed,
            "end": listing.period_end or listing.observed_on,
            "start": listing.period_start,
            "citation": {
                "source": "Minnesota Campaign Finance Board",
                "source_url": listing.source_url,
                "locator": "Report cover, page 1"
                + (
                    f", period {_day_text(listing.period_start)} to {_day_text(listing.period_end)}"
                    if listing.period_start and listing.period_end
                    else ""
                ),
                "retrieved_at": listing.fetched_at.date().isoformat(),
                "source_version": "sha256:" + listing.source_hash,
                "original_url": listing.source_url,
                "pdf_page": 1,
            },
        }
        for listing in by_run.get("report_cover", [])
    ]
    for (reg, year, role, _), items in _group(
        cover_items,
        lambda i: (i["registration"], i["year"], i["role"], _name_key(i["name"])),
    ).items():
        items.sort(key=lambda i: (i["end"], i["citation"]["source_url"]))
        count = len(items)
        rows.append(
            _listing_row(
                "board-cover",
                (reg, year),
                items,
                role=role,
                committee=items[-1]["committee"] or "Registration " + reg,
                record=RECORD_LABELS["report_cover"],
                period=(
                    f"Listed on {count} reports for {year}"
                    if count > 1
                    else "Listed on the report for "
                    + (
                        f"{_day_text(items[0]['start'])} to {_day_text(items[0]['end'])}"
                        if items[0]["start"]
                        else str(year)
                    )
                )
                + " · service dates unconfirmed",
                observed=items[-1]["end"],
            )
        )
    notice_items = [
        {
            "name": " ".join(n.treasurer_name.split()),
            "registration": n.registration_number,
            "year": n.filing_year,
            "committee": n.committee_name_as_filed or n.committee_name_as_listed,
            "day": n.submitted_on or n.listed_on or date(n.filing_year, 12, 31),
            "citation": {
                "source": "Minnesota Campaign Finance Board",
                "source_url": _notice_url(n),
                "locator": "24 Hour Notice, page 1",
                "retrieved_at": n.fetched_at.date().isoformat()
                if n.fetched_at
                else None,
                "source_version": "sha256:" + n.document_hash
                if n.document_hash
                else None,
                "original_url": _notice_url(n),
                "pdf_page": 1,
            },
        }
        for n in notices
    ]
    for (reg, year, _), items in _group(
        notice_items, lambda i: (i["registration"], i["year"], _name_key(i["name"]))
    ).items():
        items.sort(key=lambda i: (i["day"], i["citation"]["source_url"]))
        days = [i["day"] for i in items]
        rows.append(
            _listing_row(
                "board-notice",
                (reg, year),
                items,
                role="Treasurer",
                committee=items[-1]["committee"] or "Registration " + reg,
                record=RECORD_LABELS["notice"],
                period=(
                    f"Listed on {len(items)} notices submitted {_span(days)}"
                    if len(items) > 1
                    else f"Listed on the notice submitted {_span(days)}"
                )
                + " · service dates unconfirmed",
                observed=max(days),
            )
        )
    return rows


def _merge_with_reviewed(listings):
    """Hand-checked appointments keep their ids and citations. A listing that repeats
    one (same committee, role and year, and the same written name) adds
    its citations to that appointment instead of standing as a second appointment."""
    reviewed = [dict(row) for row in catalog()["appointments"]]
    for row in reviewed:
        row["citations"] = [citation(row["source"])]
    kept = []
    for listing in listings:
        match = next(
            (
                row
                for row in reviewed
                if not confirmed_person(row["person_id"])
                and not row.get("supported_start")
                and not row.get("supported_end")
                and row["jurisdiction"] == listing["jurisdiction"]
                and row["registration"] == listing["registration"]
                and row["role"] == listing["role"]
                and (row.get("observation_date") or "")[:4]
                == listing["observation_date"][:4]
                and _name_key(row["name_as_filed"])
                == _name_key(listing["name_as_filed"])
            ),
            None,
        )
        if match is None:
            kept.append(listing)
            continue
        if "_officer_records" not in match:
            match["_officer_records"] = [
                groups.source_record({**match, "citations": list(match["citations"])})
            ]
        match["_officer_records"].extend(groups.source_records(listing))
        # Preserve historical row identity and the original reader's citation
        # contract. Grouped displays keep all source/page/version variants above.
        held = {_strip_fragment(c["source_url"]) for c in match["citations"]}
        match["citations"] += [
            c
            for c in listing["citations"]
            if _strip_fragment(c["source_url"]) not in held
        ]
    rows = reviewed + kept
    rows.sort(key=_newest_first)
    return rows


def _newest_first(row):
    """1 order for every appointment: newest record year first, then name. Hand-checked
    rows take their place by their own date, so the directory opens on current officers."""
    day = (
        row.get("observation_date")
        or row.get("supported_end")
        or row.get("supported_start")
        or ""
    )
    year = int(day[:4]) if day[:4].isdigit() else row.get("listing_year") or 0
    return (
        -year,
        _name_key(row["name_as_filed"]),
        row["registration"] or "",
        row["role"],
        row["id"],
    )


def _coverage(runs, notices):
    lines = []
    page = runs.get("registration_page")
    if page:
        lines.append(
            f"Board committee pages copied {_day_text(page.finished_at.date())}: "
            f"{page.read:,} of {page.requested:,} registered committees read"
            + (f", {len(page.failures):,} could not be read" if page.failures else "")
            + ". They name the officers on file that day, not earlier ones"
        )
    else:
        lines.append("Board committee pages have not been read yet")
    covers = runs.get("report_cover")
    if covers:
        years = covers.covered_years or []
        span = f"{min(years)} to {max(years)}" if years else "no years"
        lines.append(
            f"Report covers {span}: {covers.read:,} of {covers.requested:,} reports we hold name a treasurer"
            + (
                f". {len(covers.failures):,} could not be read, most of them scanned pages without text"
                if covers.failures
                else ""
            )
        )
    else:
        lines.append("Report covers have not been read yet")
    if notices:
        years = sorted({n.filing_year for n in notices})
        lines.append(
            f"24-hour notices {years[0]}"
            + (f" to {years[-1]}" if len(years) > 1 else "")
            + f": {len(notices):,} name a treasurer"
        )
    lines.append(
        "Reports filed before 2022 and committees no longer registered are not covered"
    )
    return lines


def appointments(db=None):
    """Every appointment row, hand-checked and listed, newest record year first.

    Without a database only the hand-checked rows exist. With one, the newest
    published read of each source and every parsed 24-hour notice are added, and the
    result is kept until any of those changes.
    """
    if db is None:
        rows = [dict(row) for row in catalog()["appointments"]]
        for row in rows:
            row["citations"] = [citation(row["source"])]
        return rows, [], "reviewed-only"
    runs = _latest_runs(db)
    N = m.CampaignFinanceContributionNotice
    notice_stamp = db.execute(
        select(func.count(), func.max(N.updated_at)).where(
            N.parse_error.is_(None),
            func.length(func.trim(func.coalesce(N.treasurer_name, ""))) > 0,
        )
    ).one()
    key = (
        tuple(sorted((k, str(r.id)) for k, r in runs.items())),
        notice_stamp[0],
        str(notice_stamp[1]),
    )
    with _listings_lock:
        if _listings_cache.get("key") == key:
            return _listings_cache["value"]
    notices = _notice_rows(db)
    rows = _merge_with_reviewed(_build_listings(db, runs, notices))
    value = (rows, _coverage(runs, notices), digest([key]))
    with _listings_lock:
        _listings_cache.update(key=key, value=value)
    return value


def display_appointments(db, raw=None):
    if raw is None:
        raw = appointments(db)[0]
    with _listings_lock:
        if _listings_cache.get("grouped_input") is raw:
            return _listings_cache["grouped_rows"]
    grouped = groups.make_groups(raw, confirmed_person, _newest_first)
    if db is not None:
        with _listings_lock:
            _listings_cache.update(grouped_input=raw, grouped_rows=grouped)
    return grouped


def _uses_groups(s):
    # Old detail links always open their saved finding. Confirmed people use
    # their real ID. Only listing IDs represent a grouped name on a committee.
    return s.person.startswith(groups.GROUP_PREFIX) or (
        s.grouped and (not s.person or confirmed_person(s.person))
    )


def find_appointment(db, person):
    return next(
        (row for row in appointments(db)[0] if row["person_id"] == person), None
    )


def officer_profile(person, rows=None):
    appointments = rows if rows is not None else catalog()["appointments"]
    first = next((row for row in appointments if row["person_id"] == person), None)
    if first is None:
        return None
    name = first["name_as_filed"]
    profile = {"name": name}
    evidence = catalog().get("person_evidence", {}).get(person)
    if evidence and confirmed_person(person):
        profile.update(
            identity_source=citation(evidence["source"]),
            giving=evidence["giving"],
            same_name=[
                {
                    "committee": row["committee"],
                    "role": row["role"],
                    "period": row["period"],
                    **(
                        {"officer_records": groups.source_records(row)}
                        if row.get("_officer_records")
                        else {}
                    ),
                    "source": row["citations"][0]
                    if row.get("citations")
                    else citation(row["source"]),
                }
                for row in appointments
                if row["person_id"] != person
                and groups.name_key(row["name_as_filed"]) == groups.name_key(name)
            ],
        )
    return profile


def documented_account(registration):
    row = catalog()["documented_accounts"].get(registration)
    if row is None:
        return None
    evidence = {**citation(row["source"]), "locator": row["locator"], "pdf_page": 1}
    return {
        "registration": registration,
        "name": row["name"],
        "type": row["type"],
        "jurisdiction": row["jurisdiction"],
        "year": row["year"],
        "citation": evidence,
    }


def fund_connection(registration):
    row = catalog()["fund_connections"].get(registration)
    if not row:
        return None
    appointment = next(
        a for a in catalog()["appointments"] if a["id"] == row["appointment"]
    )
    return {
        **{
            k: row[k]
            for k in ("registration", "fund", "principal_id", "principal", "heading")
        },
        "signer": appointment["name_as_filed"],
        "printed_role": appointment["role"] + ", " + appointment["committee"],
        "other_role": appointment["other_role_as_signed"],
        "date": appointment["observation_date"],
        "citation": citation(appointment["source"]),
        "council_records": [
            {
                "label": item["label"],
                "detail": item["detail"],
                "citation": citation(item["source"]),
            }
            for item in row["council_records"]
        ],
    }


def finding(key, kind, title, fields, citations, qualifications=()):
    return {
        "id": key,
        "evidence_key": key,
        "kind": kind,
        "title": title,
        "fields": fields,
        "citations": citations,
        "qualifications": list(qualifications),
        "export_rows": {},
    }


def appointed(s, row):
    if (
        s.committee
        and row["registration"] != s.committee
        or s.person
        and row["person_id"] != s.person
    ):
        return False
    if (
        s.jurisdiction
        and row["jurisdiction"] != s.jurisdiction
        or s.role
        and row["role"] != s.role
    ):
        return False
    if s.q:
        terms = s.q.lstrip("#").casefold().split()
        haystack = " ".join(
            str(row[k] or "")
            for k in ("name_as_filed", "registration", "committee", "role", "period")
        ).casefold()
        if s.grouped or s.person.startswith(groups.GROUP_PREFIX):
            terms = groups.search_tokens(s.q.lstrip("#"))
            haystack += " " + " ".join(
                part["name"] + " " + part["period"]
                for part in row.get("_officer_records", [])
            )
            haystack = " ".join(groups.search_tokens(haystack))
        if any(term not in haystack for term in terms):
            return False
    # A listing is a record of 1 year, so a year filter keeps it only for that year.
    # A hand-checked appointment without dates stays under every year, marked
    # "Service dates unconfirmed".
    if s.year and row.get("listing_year") and row["listing_year"] != s.year:
        return False
    if (
        row["supported_start"]
        and s.year
        and not (
            row["supported_start"][:4]
            <= str(s.year)
            <= (row["supported_end"] or "9999")[:4]
        )
    ):
        return False
    return not (
        row["supported_start"]
        and s.cutoff
        and not (
            row["supported_start"]
            <= s.cutoff.isoformat()
            <= (row["supported_end"] or "9999")
        )
    )


def officers(s, rows, stamp, ids, offset, limit):
    source = catalog()
    if s.view == "connections":
        result = []
        if (
            s.relation == "other"
            and not s.during
            and not s.committee
            and s.jurisdiction in ("", "Federal")
            and s.year in (None, 2026)
            and s.role in ("", "Treasurer")
            and s.person in ("", "thomas-datwyler-gryder")
            and all(
                w in "thomas datwyler axcapital scott gryder for congress treasurer"
                for w in groups.search_tokens(s.q)
            )
        ):
            result.append(
                finding(
                    "officer-affiliation:gryder-axcapital",
                    "officer_affiliation",
                    "Scott Gryder for Congress paid AxCapital",
                    {
                        "officer": "Thomas Datwyler",
                        "role": "Treasurer",
                        "company": "AxCapital",
                        "jurisdiction": "Federal",
                        "person_id": "thomas-datwyler-gryder",
                        "amount": "255.00",
                        "payment_date": "2026-08-07",
                        "purpose": "Compliance consulting",
                        "relationship": "Company leadership",
                        "company_role": "CEO",
                    },
                    [
                        citation(k)
                        for k in ("gryder", "gryder-disbursement", "axcapital")
                    ],
                    [
                        "The company identifies Thomas Datwyler as CEO. The evidence does not date that role to the payment or establish ownership."
                    ],
                )
            )
        gaps = (
            [
                "No dated ownership and service overlap has been established in these records"
            ]
            if s.relation == "owned"
            else ([] if result else ["No documented affiliation matches this scope"])
        )
    else:
        result = []
        grouped = _uses_groups(s)
        selected = set(ids) if ids is not None else None
        matched = [
            row
            for row in rows
            if (selected is None or "appointment:" + row["id"] in selected)
            and appointed(s, row)
        ]
        count = len(matched)
        for row in matched[offset : None if limit is None else offset + limit]:
            fields = {
                key: value
                for key, value in row.items()
                if key
                not in (
                    "id",
                    "_officer_records",
                    "source",
                    "citations",
                    "listing_year",
                    "supported_start",
                    "supported_end",
                    "activity_start",
                    "activity_end",
                )
            }
            if grouped:
                fields["listing_year"] = row.get("listing_year")
            fields["supported_start"] = row["supported_start"]
            fields["supported_end"] = row["supported_end"]
            fields["identity_confirmed"] = confirmed_person(row["person_id"])
            fields["service_status"] = (
                "former"
                if row["supported_end"]
                else "current"
                if row["supported_start"]
                else "listed"
            )
            unknown = bool(s.year or s.cutoff) and not row["supported_start"]
            fields["date_basis"] = (
                "Service dates unconfirmed" if unknown else row["period"]
            )
            result.append(
                finding(
                    "appointment:" + row["id"],
                    "appointment",
                    row["name_as_filed"],
                    fields,
                    row["citations"],
                )
            )
            if grouped:
                result[-1]["officer_records"] = groups.source_records(row)
        gaps = [] if count else ["Officer information unavailable for this period"]
    versions = {
        key: citation(key)["source_version"] for key in source["document_sources"]
    }
    if s.view == "connections":
        if ids is not None:
            selected = set(ids)
            result = [f for f in result if f["id"] in selected]
        count = len(result)
        return (
            result[offset : None if limit is None else offset + limit],
            count,
            gaps,
            digest([source, versions]),
        )
    version = (
        [source, versions] if stamp == "reviewed-only" else [source, versions, stamp]
    )
    if _uses_groups(s):
        version.append("officer-listings-v1")
    return result, count, gaps, digest(version)


def unavailable_officers(scope, rows=()):
    # The notes cover a few hand-checked committees, so the whole directory never lists
    # them: there they would read as the only committees without an officer on record.
    if (
        scope.view != "officers"
        or scope.person
        or scope.jurisdiction == "Federal"
        or not (scope.committee or scope.q.strip())
    ):
        return []
    found = {
        (r["registration"], r["role"], (r.get("observation_date") or "")[:4])
        for r in rows
    }
    missing = []
    for row in catalog()["unavailable_roles"]:
        roles = [
            r
            for r in row["roles"]
            if (not scope.role or scope.role == r)
            and (row["registration"], r, str(row["year"])) not in found
        ]
        words = scope.q.lstrip("#").casefold().split()
        label = " ".join([row["committee"], row["registration"], *roles]).casefold()
        if (
            not roles
            or (scope.committee and row["registration"] != scope.committee)
            or (scope.year and row["year"] != scope.year)
            or (scope.cutoff and scope.cutoff.year != row["year"])
            or any(w not in label for w in words)
        ):
            continue
        missing.append(
            {
                "committee": row["committee"],
                "registration": row["registration"],
                "roles": roles,
                "year": row["year"],
                "citation": citation(row["source"]),
            }
        )
    return missing


def transfers(db, s, ids, offset, limit):
    if not s.committee:
        raise HTTPException(422, "Choose a committee")
    release = committee_finance.current_release(db)
    if not release:
        return (
            [],
            0,
            ["No Board expenditure download is available for this scope"],
            "no-release",
        )
    file = release.expenditures
    stmt = select(Payment).where(
        Payment.snapshot_id == file.snapshot_id,
        Payment.type == "Contribution",
        Payment.affected_committee_reg_num.is_not(None),
        Payment.committee_reg_num.is_not(None),
        (
            Payment.committee_reg_num
            if s.direction == "sent"
            else Payment.affected_committee_reg_num
        )
        == s.committee,
    )
    if s.year:
        stmt = stmt.where(Payment.year == s.year)
    if s.cutoff:
        stmt = stmt.where(Payment.transaction_date <= s.cutoff)
    if s.q:
        name = (
            Payment.affected_committee_name
            if s.direction == "sent"
            else Payment.committee_name
        )
        reg = (
            Payment.affected_committee_reg_num
            if s.direction == "sent"
            else Payment.committee_reg_num
        )
        stmt = stmt.where(
            or_(name.icontains(s.q, autoescape=True), reg == s.q.lstrip("#"))
        )
    if ids is not None:
        prefix = f"transfer:{file.snapshot_id}:"
        if not all(
            i.startswith(prefix)
            and i[len(prefix) :].isascii()
            and i[len(prefix) :].isdecimal()
            and len(i[len(prefix) :]) <= 9
            for i in ids
        ):
            raise HTTPException(422, "Selected transfers do not belong to this source")
        stmt = stmt.where(Payment.row_number.in_([int(i[len(prefix) :]) for i in ids]))
    count = db.scalar(select(func.count()).select_from(stmt.subquery()))
    if limit is None:
        bounded_findings(range(count))
    rows = db.scalars(
        stmt.order_by(Payment.transaction_date.desc().nulls_last(), Payment.row_number)
        .offset(offset)
        .limit(limit)
    )
    findings = []
    for r in rows:
        key = f"transfer:{file.snapshot_id}:{r.row_number}"
        citations = [
            {
                "source": "Minnesota Campaign Finance Board",
                "source_url": file.source_url,
                "locator": f"Expenditure download, record {r.row_number}",
                "retrieved_at": file.copied_at.isoformat() if file.copied_at else None,
                "source_version": str(file.snapshot_id),
            }
        ]
        fields = {
            "payer": r.committee_name,
            "payer_registration": r.committee_reg_num,
            "recipient": r.affected_committee_name,
            "recipient_registration": r.affected_committee_reg_num,
            "reported_amount": str(r.amount) if r.amount is not None else None,
            "unpaid_amount": str(r.unpaid_amount)
            if r.unpaid_amount is not None
            else None,
            "payment_date": r.transaction_date.isoformat()
            if r.transaction_date
            else None,
            "filing_year": r.year,
            "transaction_type": r.type,
            "purpose": r.purpose,
            "in_kind": r.in_kind,
        }
        findings.append(
            finding(
                key,
                "transfer",
                r.committee_name
                if s.direction == "received"
                else r.affected_committee_name,
                fields,
                citations,
            )
        )
    return (
        findings,
        count,
        [
            "These are payer-reported transfers. A matching recipient filing has not been established for each row."
        ],
        str(file.snapshot_id),
    )


def read(db, s, version=None, ids=None, offset=0, limit=25):
    if s.view == "caucus":
        from alethical.api.services.finance_caucus_comparison import compare

        return compare(db, s, version, ids, offset, limit)
    rows, raw, coverage = [], [], []
    if s.view == "transfers":
        findings, count, gaps, stamp = transfers(db, s, ids, offset, limit)
    else:
        stamp = None
        if s.view == "officers":
            raw, coverage, stamp = appointments(db)
            rows = display_appointments(db, raw) if _uses_groups(s) else raw
        findings, count, gaps, stamp = officers(s, rows, stamp, ids, offset, limit)
    if version is not None and stamp != version:
        raise HTTPException(409, "The source changed. Open these records again")
    if ids is not None and set(ids) != {f["id"] for f in findings}:
        raise HTTPException(422, "A selected finding is outside this scope")
    return {
        **(
            {
                "documented_account": documented_account(s.committee),
                "fund_connection": fund_connection(s.committee),
            }
            if s.view == "officers" and s.committee
            else {}
        ),
        **(
            {
                "unavailable_officers": unavailable_officers(s, raw),
                "coverage": coverage,
            }
            if s.view == "officers"
            else {}
        ),
        **(
            {"person_profile": officer_profile(s.person, rows)}
            if s.view == "officers" and s.person
            else {}
        ),
        "scope": s.model_dump(mode="json", exclude=set() if s.grouped else {"grouped"}),
        "source_version": stamp,
        "findings": findings,
        "gaps": gaps,
        "total": count,
    }


def resolve_findings(db, scope, source_version, ids=None):
    try:
        spec = RoleScope.model_validate(scope)
    except ValidationError as err:
        raise HTTPException(422, "Invalid role or transfer scope") from err
    return read(db, spec, source_version, ids, limit=None)
