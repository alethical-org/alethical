"""Read Minnesota legislative actions and separately sourced hearing dates."""

import gzip
import hashlib
import json
import re
from datetime import UTC, date, datetime, time, timedelta
from functools import cache
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit
from zoneinfo import ZoneInfo

from sqlalchemy import (
    Date,
    JSON,
    Integer,
    String,
    and_,
    case,
    cast,
    column,
    func,
    literal,
    or_,
    select,
    union_all,
)
from sqlalchemy.dialects.postgresql import JSONB, aggregate_order_by
from sqlalchemy.orm import Session

from alethical.api.issue_taxonomy import CANONICAL_ISSUES
from alethical.api.services.issue_bills import matched_issue_bill_ids
from alethical.db.models import (
    Bill,
    BillAction,
    Chamber,
    Committee,
    IngestionRun,
    Jurisdiction,
    LegislativeSession,
    SessionType,
    SourceArtifact,
)
from alethical.pipeline.legislative_hearing_archive import (
    ADAPTER,
    REGULAR_YEARS,
    is_senate_minutes,
)

MINNESOTA_TIME = ZoneInfo("America/Chicago")
HEARING_DATA = Path(__file__).parents[1] / "data"
HEARING_COLUMNS = (
    column("event_date", Date),
    column("committee_code", String),
    column("committee_name", String),
    column("file_type", String),
    column("file_number", Integer),
    column("source_url", String),
    column("source_detail", String),
    column("chamber", String),
    column("legislature", Integer),
)


def date_range(
    period: str, start: date | None, end: date | None, *, now: datetime | None = None
) -> tuple[date, date]:
    today = (now or datetime.now(UTC)).astimezone(MINNESOTA_TIME).date()
    if period == "custom":
        if start is None or end is None or not start <= end <= today:
            raise ValueError("Choose a start and end date on or before today")
        return start, end
    if start is not None or end is not None:
        raise ValueError("Choose Custom to use start and end dates")
    day = today - timedelta(days=1) if period == "yesterday" else today
    return day, day


def _hearing_event(event: list, chamber: str, legislature: int) -> dict:
    return dict(
        zip(
            (field.name for field in HEARING_COLUMNS),
            (*event, chamber, legislature),
            strict=True,
        )
    )


@cache
def _held_archive() -> tuple[tuple[dict, ...], dict]:
    records = []
    missing = {}
    for chamber in ("house", "senate"):
        path = HEARING_DATA / f"{chamber}_hearing_archive.json.gz"
        with gzip.open(path, "rt") as source:
            data = json.load(source)
            for session, committees in data.pop("minutes_gaps", {}).items():
                for code, info in committees.items():
                    missing[(chamber, int(session), code)] = info
            for legislature, entries in data.items():
                records.extend(
                    _hearing_event(event, chamber, int(legislature))
                    for event in entries
                )
    return tuple(records), missing


def held_hearings() -> tuple[dict, ...]:
    return _held_archive()[0]


def _valid_hearing(row, chamber: str, legislature: int, code: str) -> bool:
    """Validate a whole committee copy before it can replace any earlier date."""
    if not isinstance(row, list) or len(row) != 7:
        return False
    day, committee, name, kind, number, link, detail = row
    if (
        committee != code
        or not all(isinstance(s, str) and s.strip() for s in (day, name, link, detail))
        or kind not in ("HF", "SF")
        or type(number) is not int
        or not 1 <= number <= 99_999
    ):
        return False
    try:
        parsed = date.fromisoformat(day)
        first, last = REGULAR_YEARS[legislature]
    except (ValueError, KeyError):
        return False
    if parsed.isoformat() != day or not first <= parsed.year <= last:
        return False
    if chamber == "house":
        return (
            re.fullmatch(
                rf"https://www\.house\.(?:leg\.state\.mn\.us|mn\.gov)/hjvid/{legislature}/[0-9]+",
                link,
            )
            is not None
        )
    return is_senate_minutes(link, parsed) or link == (
        f"https://www.senate.mn/committees/cmte_bill_index.php?ls={legislature}&cmte_id={code}"
    )


def _hearing_events(
    db: Session,
    start: date,
    end: date,
    *,
    missing_minutes: list | None = None,
    committee: str = "",
) -> list[dict]:
    missing = _held_archive()[1].copy() if missing_minutes is not None else {}
    first, last = start.isoformat(), end.isoformat()
    artifacts = (
        select(
            SourceArtifact.source_key,
            SourceArtifact.metadata_json["chamber"].as_string(),
            SourceArtifact.metadata_json["legislature"].as_string(),
            SourceArtifact.metadata_json["events"],
            SourceArtifact.metadata_json["gaps"],
            SourceArtifact.metadata_json["committee_name"].as_string(),
        )
        .where(SourceArtifact.adapter == ADAPTER, SourceArtifact.is_current.is_(True))
        # A legacy duplicate current pointer must not republish an older correction.
        .distinct(SourceArtifact.source_key)
        .order_by(
            SourceArtifact.source_key,
            SourceArtifact.fetched_at.desc(),
            SourceArtifact.id.desc(),
        )
    )
    replaced = set()
    records = {}
    for key, source_chamber, session, events, gaps, name in db.execute(artifacts):
        # Invalid or misfiled source rows cannot supersede a verified copy.
        match = re.fullmatch(r"(house|senate):([0-9]{1,3}):([0-9]{1,10})", key or "")
        if not match or match.groups()[:2] != (source_chamber, session):
            continue
        code = match[3]
        # A verified replacement (even an empty one) owns the whole committee,
        # not just the dates that survived the reader's filter.
        legislature = int(session)
        if not isinstance(events, list) or any(
            not _valid_hearing(row, source_chamber, legislature, code) for row in events
        ):
            continue
        identity = (source_chamber, legislature, code)
        replaced.add(identity)
        missing.pop(identity, None)
        if (
            source_chamber == "senate"
            and isinstance(gaps, list)
            and isinstance(name, str)
        ):
            missing[identity] = {"name": name, "gaps": gaps}
        for row in events:
            if first <= row[0] <= last:
                event = _hearing_event(row, source_chamber, legislature)
                records[_hearing_key(event)] = event
    for event in held_hearings():
        if (
            first <= event["event_date"] <= last
            and (event["chamber"], event["legislature"], event["committee_code"])
            not in replaced
        ):
            records[_hearing_key(event)] = event
    if missing_minutes is not None:
        if missing and committee:
            selected = committee
            if not committee.startswith("senate:"):
                selected = db.scalar(
                    select(
                        func.concat(
                            "senate:",
                            LegislativeSession.session_number,
                            ":",
                            Committee.code,
                        )
                    )
                    .select_from(Committee)
                    .join(
                        LegislativeSession,
                        Committee.session_id == LegislativeSession.id,
                    )
                    .join(
                        Jurisdiction,
                        LegislativeSession.jurisdiction_id == Jurisdiction.id,
                    )
                    .join(Chamber, Committee.chamber_id == Chamber.id)
                    .where(
                        cast(Committee.id, String) == committee,
                        Jurisdiction.slug == "minnesota",
                        Chamber.slug == "senate",
                        LegislativeSession.session_type == SessionType.regular,
                    )
                )
            missing = {
                k: v for k, v in missing.items() if f"{k[0]}:{k[1]}:{k[2]}" == selected
            }
        for info in missing.values():
            days = set()
            for gap in info["gaps"]:
                value = gap.get("date") if isinstance(gap, dict) else None
                if not isinstance(value, str) or not first <= value <= last:
                    continue
                try:
                    days.add(date.fromisoformat(value).isoformat())
                except ValueError:
                    continue
            if days:
                missing_minutes.append(
                    {"committee": info["name"], "dates": sorted(days)}
                )
    return list(records.values())


def _hearing_key(event: dict) -> tuple:
    return tuple(
        event[field]
        for field in (
            "chamber",
            "legislature",
            "event_date",
            "committee_code",
            "file_type",
            "file_number",
            "source_url",
        )
    )


def _bill_labels():
    # Pair the official short description with a current plain-language label
    # when held. An old headline cannot describe a replacement bill.
    description = func.coalesce(
        func.nullif(func.btrim(Bill.description), ""), Bill.title
    )
    label = case(
        (Bill.has_current_summary, func.nullif(func.btrim(Bill.short_title), ""))
    )
    return description.label("bill_title"), func.nullif(label, description).label(
        "bill_label"
    )


def _recorded_actions(start: date, end: date):
    # The importer stamps source calendar dates as UTC, so casting the UTC
    # value preserves the official date rather than shifting a midnight row back.
    recorded_date = cast(func.timezone("UTC", BillAction.action_at), Date)
    # Prior versions stay in the history. Only the bill's accepted XML can
    # establish current actions. Earlier imports did not save this identifier.
    accepted_source = IngestionRun.stats["action_source_id"].as_string()
    action = func.lower(func.btrim(BillAction.action_text))
    introduction = and_(
        action.like("introduction and first reading%"),
        BillAction.chamber_id == Bill.chamber_id,
    )
    # Cover the source's House and Senate spellings. Referral motions qualify
    # only when the entry records that the motion prevailed.
    movement = or_(
        action.like("committee report%"),
        action.like("comm report%"),
        action.like("adoption of report%"),
        action.like("referred to%"),
        action.like("re-referred to%"),
        action.like("senate file first reading, referred to%"),
        action.like("house file first reading, referred to%"),
        action.like("%: %and re-referred to%"),
        and_(action.like("motion to %re-refer%"), action.like("%motion prevailed%")),
    )
    # The Senate can put an initial referral in the next source row. Only pair
    # consecutive actions dated together in the originating chamber and same XML.
    bare_introduction = and_(introduction, action == "introduction and first reading")
    direct_referral = action == "referred to"
    same_history_and_date = (
        BillAction.bill_id,
        BillAction.chamber_id,
        BillAction.source_artifact_id,
        recorded_date,
    )
    committee_id = cast(BillAction.committee_id, String)
    committee_name = func.coalesce(BillAction.committee_name, Committee.name)
    action_text = case(
        (
            and_(action.like("% to"), BillAction.committee_name.is_not(None)),
            func.concat(BillAction.action_text, " ", BillAction.committee_name),
        ),
        else_=BillAction.action_text,
    )
    recorded = (
        select(
            cast(BillAction.id, String).label("id"),
            recorded_date.label("date"),
            case((introduction, "introduction"), else_="committee_movement").label(
                "kind"
            ),
            Chamber.slug.label("chamber"),
            Bill.id.label("bill_id"),
            Bill.bill_key,
            func.concat(Bill.file_type, " ", Bill.file_number).label("bill_number"),
            *_bill_labels(),
            committee_id.label("committee_id"),
            committee_name.label("committee_name"),
            action_text.label("action_text"),
            SourceArtifact.source_url,
            BillAction.action_number,
            bare_introduction.label("bare_introduction"),
            direct_referral.label("direct_referral"),
            func.lag(case((bare_introduction, BillAction.action_number)))
            .over(partition_by=same_history_and_date, order_by=BillAction.action_number)
            .label("previous_introduction"),
            func.lead(case((direct_referral, BillAction.action_number)))
            .over(partition_by=same_history_and_date, order_by=BillAction.action_number)
            .label("next_referral"),
            func.lead(committee_id)
            .over(partition_by=same_history_and_date, order_by=BillAction.action_number)
            .label("next_committee_id"),
            func.lead(committee_name)
            .over(partition_by=same_history_and_date, order_by=BillAction.action_number)
            .label("next_committee_name"),
            func.lead(action_text)
            .over(partition_by=same_history_and_date, order_by=BillAction.action_number)
            .label("next_action_text"),
        )
        .select_from(BillAction)
        .join(Bill, BillAction.bill_id == Bill.id)
        .outerjoin(IngestionRun, Bill.ingestion_run_id == IngestionRun.id)
        .join(Chamber, BillAction.chamber_id == Chamber.id)
        .join(Jurisdiction, Chamber.jurisdiction_id == Jurisdiction.id)
        .join(SourceArtifact, BillAction.source_artifact_id == SourceArtifact.id)
        .outerjoin(Committee, BillAction.committee_id == Committee.id)
        .where(
            Jurisdiction.slug == "minnesota",
            Chamber.slug.in_(("house", "senate")),
            or_(
                accepted_source.is_(None),
                accepted_source == cast(BillAction.source_artifact_id, String),
            ),
            BillAction.action_at >= datetime.combine(start, time.min, UTC),
            BillAction.action_at
            < datetime.combine(end + timedelta(days=1), time.min, UTC),
            or_(
                introduction,
                and_(
                    movement,
                    action.not_like("%did not prevail%"),
                    action.not_like("%motion failed%"),
                    action.not_like("%motion withdrawn%"),
                ),
            ),
            SourceArtifact.source_url.like("https://%"),
        )
        .subquery()
    )
    row = recorded.c
    has_referral = and_(
        row.bare_introduction, row.next_referral == row.action_number + 1
    )
    joined_referral = and_(
        row.direct_referral, row.previous_introduction == row.action_number - 1
    )
    return select(
        row.id,
        row.date,
        row.kind,
        row.chamber,
        row.bill_id,
        row.bill_key,
        row.bill_number,
        row.bill_title,
        row.bill_label,
        case((has_referral, row.next_committee_id), else_=row.committee_id).label(
            "committee_id"
        ),
        case((has_referral, row.next_committee_name), else_=row.committee_name).label(
            "committee_name"
        ),
        case(
            (has_referral, func.concat(row.action_text, ". ", row.next_action_text)),
            else_=row.action_text,
        ).label("action_text"),
        row.source_url,
    ).where(joined_referral.is_not(True))


def _published_hearings(records: list[dict]):
    hearing = (
        func.jsonb_to_recordset(cast(literal(records, type_=JSONB), JSONB))
        .table_valued(*HEARING_COLUMNS)
        .render_derived(name="hearing", with_types=True)
    )
    committee_codes = (
        select(
            Committee.session_id,
            Committee.chamber_id,
            Committee.code,
            func.min(cast(Committee.id, String)).label("id"),
        )
        .where(Committee.code.is_not(None))
        .group_by(Committee.session_id, Committee.chamber_id, Committee.code)
        .having(func.count() == 1)
        .subquery()
    )
    source_committee = func.concat(
        hearing.c.chamber, ":", hearing.c.legislature, ":", hearing.c.committee_code
    )
    return (
        select(
            func.concat(
                "hearing:",
                source_committee,
                ":",
                hearing.c.event_date,
                ":",
                Bill.bill_key,
                ":",
                func.md5(hearing.c.source_url),
            ).label("id"),
            hearing.c.event_date.label("date"),
            literal("committee_hearing").label("kind"),
            hearing.c.chamber,
            Bill.id.label("bill_id"),
            Bill.bill_key,
            func.concat(Bill.file_type, " ", Bill.file_number).label("bill_number"),
            *_bill_labels(),
            func.coalesce(committee_codes.c.id, source_committee).label("committee_id"),
            hearing.c.committee_name,
            case(
                (
                    hearing.c.chamber == "house",
                    func.concat("Recording at ", hearing.c.source_detail),
                ),
                else_=hearing.c.source_detail,
            ).label("action_text"),
            hearing.c.source_url,
        )
        .select_from(hearing)
        .join(
            LegislativeSession,
            and_(
                LegislativeSession.session_number == hearing.c.legislature,
                LegislativeSession.session_type == SessionType.regular,
            ),
        )
        .join(Jurisdiction, LegislativeSession.jurisdiction_id == Jurisdiction.id)
        .join(
            Chamber,
            and_(
                Chamber.jurisdiction_id == Jurisdiction.id,
                Chamber.slug == hearing.c.chamber,
            ),
        )
        .join(
            Bill,
            and_(
                Bill.session_id == LegislativeSession.id,
                Bill.file_type == hearing.c.file_type,
                Bill.file_number == hearing.c.file_number,
            ),
        )
        .outerjoin(
            committee_codes,
            and_(
                committee_codes.c.session_id == LegislativeSession.id,
                committee_codes.c.chamber_id == Chamber.id,
                committee_codes.c.code == hearing.c.committee_code,
            ),
        )
        .where(Jurisdiction.slug == "minnesota")
    )


def _reader_event(row) -> dict:
    """Link the same status history in its readable form, preserving session and file."""
    event = dict(row)
    if event["kind"] == "committee_hearing":
        return event
    url = event["source_url"]
    match = re.fullmatch(
        r"https://api[.]revisor[.]mn[.]gov/bills/v1/(\d+/\d{4}/\d+/(?:HF|SF)/\d+)/?",
        url,
    )
    if match:
        event["source_url"] = f"https://www.revisor.mn.gov/bills/{match[1]}/"
    elif url.startswith("https://www.revisor.mn.gov/bills/status_result.php?"):
        parts = urlsplit(url)
        query = [
            (key, value)
            for key, value in parse_qsl(parts.query, keep_blank_values=True)
            if not (key in {"format", "type"} and value.lower() == "xml")
        ]
        event["source_url"] = parts._replace(query=urlencode(query)).geturl()
    return event


def read(
    db: Session,
    *,
    start: date,
    end: date,
    chamber: str,
    topic: str,
    committee: str,
    limit: int,
    offset: int,
) -> dict:
    missing_minutes = []
    hearings = _hearing_events(
        db,
        start,
        end,
        missing_minutes=missing_minutes if chamber != "house" else None,
        committee=committee,
    )
    events = union_all(
        _recorded_actions(start, end),
        _published_hearings(hearings),
    ).cte("events")
    filtered = select(events)
    if chamber:
        filtered = filtered.where(events.c.chamber == chamber)
    if topic:
        filtered = filtered.where(events.c.bill_id.in_(matched_issue_bill_ids([topic])))
    if committee:
        filtered = filtered.where(events.c.committee_id == committee)
    # All views share one evaluation of the event set. Sending every archive
    # chapter and joining the bill histories a second time used to dominate wide
    # date searches. Keep the choices independent of filters and pagination.
    matching = filtered.cte("matching")
    order = (
        matching.c.date.desc(),
        matching.c.chamber,
        matching.c.bill_key,
        matching.c.id,
    )
    # Track corrections as well as additions and removals. Hash rows in the
    # database so a large range still sends only one page to the server.
    row_hash = func.md5(cast(matching.table_valued(), String))
    fingerprint = (
        select(
            func.md5(func.string_agg(row_hash, aggregate_order_by(literal(""), *order)))
        )
        .select_from(matching)
        .scalar_subquery()
    )
    page = select(matching).order_by(*order).limit(limit + 1).offset(offset).subquery()
    committees = (
        select(
            events.c.committee_id.label("id"),
            func.min(events.c.committee_name).label("name"),
            events.c.chamber,
        )
        .where(events.c.committee_id.is_not(None), events.c.committee_name.is_not(None))
        .group_by(events.c.committee_id, events.c.chamber)
        .order_by("name", events.c.chamber, "id")
        .subquery()
    )

    def as_list(query):
        return select(func.json_agg(query.table_valued(), type_=JSON)).scalar_subquery()

    rows, choices, digest = db.execute(
        select(as_list(page), as_list(committees), fingerprint)
    ).one()
    scope = (
        start.isoformat(),
        end.isoformat(),
        chamber,
        topic,
        committee,
        missing_minutes,
        digest,
    )
    version = hashlib.sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest()
    rows = rows or []
    return {
        "source_version": version,
        "events": [_reader_event(row) for row in rows[:limit]],
        "filters": {
            "topics": [{"id": name, "name": name} for name in sorted(CANONICAL_ISSUES)],
            "committees": choices or [],
        },
        "coverage": {
            "missing_minutes": missing_minutes,
            "bill_actions": "Shows dated entries in the Minnesota bill records we hold. New entries can take time to appear, and some entries lack a date or committee link.",
            "committee_hearings": "Shows hearings found in House recordings, Senate committee bill indexes and Senate minutes. The hearing record is partial, including for recent dates.",
        },
        "start_date": start,
        "end_date": end,
        "limit": limit,
        "offset": offset,
        "has_more": len(rows) > limit,
    }
