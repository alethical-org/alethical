from __future__ import annotations

import re

from alethical.api import schemas as api_schemas
from alethical.api.issue_taxonomy import canonicalize_areas


def tracking_payload(tracked_rows) -> api_schemas.TrackingState | None:
    if not tracked_rows:
        return api_schemas.TrackingState(is_tracked=False)
    tracked = tracked_rows[0]
    return api_schemas.TrackingState(
        is_tracked=True,
        note=tracked.note,
        alerts_enabled=tracked.alerts_enabled,
    )


def sponsor_payloads(
    sponsorships, *, session_id=None, biennium_session_ids=()
) -> list[api_schemas.SponsorSummary]:
    """Serialize bill sponsors.

    Party + district come from the sponsor's own service period for the bill's
    session. Since #302 merged each bill-author row into its roster row, the
    sponsor row *is* the canonical row, so its own service period carries the
    real party + district — no suffix resolution to a separate roster row needed.
    Callers without a ``session_id`` (e.g. bill_list_item) get no service period,
    so party/district stay null.

    The match is on session alone, deliberately: a period already scoped to the
    bill's session must not also be required to be ``is_current``. A member who
    has since left office still held that party and that district *during that
    session*, and the bill is a record of that session (#834). Requiring both
    hid the party and district on 124 production bills whose author had left —
    data we hold, in the right session, discarded by the flag. A (legislator,
    session) pair is unique in production, so dropping the flag cannot pick a
    different row where one was already being found.

    ``biennium_session_ids`` are the other sessions of the *same Legislature*,
    tried in order only when the bill's own session has no period (#1104). A
    special session is convened by the same Legislature, with the same members
    holding the same seats — nobody is elected in between — so a member's
    regular-session party and district are what they held during the special
    session too. Reading them is the correct answer, not a guess. Production
    records 0 service periods against the 2025 First Special Session, so all 46
    of its bills showed an author's name and nothing else.

    Scoped to one Legislature deliberately, never "any session": across
    bienniums a member may have been redistricted or replaced, so a wider
    fallback would state a district they did not hold — a confidently wrong fact
    on a core page, which is worse than the name-only row it replaces.
    """
    payloads: list[api_schemas.SponsorSummary] = []
    for sponsorship in sponsorships:
        name = sponsorship.legislator.full_name if sponsorship.legislator else "Unknown"
        legislator_id = (
            str(sponsorship.legislator.id) if sponsorship.legislator else None
        )
        slug = sponsorship.legislator.slug if sponsorship.legislator else None
        service_period = None
        if sponsorship.legislator and session_id is not None:
            periods = sponsorship.legislator.service_periods
            for candidate_session_id in (session_id, *biennium_session_ids):
                service_period = next(
                    (
                        period
                        for period in periods
                        if period.session_id == candidate_session_id
                    ),
                    None,
                )
                if service_period:
                    break
        district = None
        if service_period:
            district = service_period.district.label or service_period.district.code
        payloads.append(
            api_schemas.SponsorSummary(
                name=name,
                role=sponsorship.role.value
                if hasattr(sponsorship.role, "value")
                else str(sponsorship.role),
                legislator_id=legislator_id,
                slug=slug,
                source_order=sponsorship.source_order,
                source_chamber=sponsorship.source_chamber,
                chamber=service_period.chamber.slug
                if service_period
                else sponsorship.source_chamber,
                party=service_period.party if service_period else None,
                district=district,
                represented_city=service_period.represented_city
                if service_period
                else None,
            )
        )
    return payloads


def bill_progress_payload(bill) -> list[api_schemas.BillProgressStep]:
    """Linear progress stepper for the bill detail page, read from the
    precomputed ``status_key`` column (the single source of truth — the DB
    triggers classify it from the chamber-stamped action history, #607).

    The stepper is a five-station line (Introduced -> In Committee -> Passed
    House -> Passed Senate -> Signed Into Law). ``passed_both_chambers`` maps to
    the Passed-Senate station so both passage stations read as reached; ``vetoed``
    (off the enactment path) sits at Introduced, as before.
    """
    status_key = bill.status_key or "proposed"
    if status_key == "vetoed":
        status_key = "proposed"
    if status_key == "passed_both_chambers":
        status_key = "passed_senate"
    status_steps = {
        "proposed": 1,
        "in_committee": 2,
        "passed_house": 3,
        "passed_senate": 4,
        "signed_into_law": 5,
    }
    current_step = status_steps.get(status_key, 1)
    steps = [
        ("proposed", "Introduced"),
        ("in_committee", "In Committee"),
        ("passed_house", "Passed House"),
        ("passed_senate", "Passed Senate"),
        ("signed_into_law", "Signed Into Law"),
    ]
    return [
        api_schemas.BillProgressStep(
            key=key,
            label=label,
            reached=status_steps[key] <= current_step,
            current=key == status_key,
        )
        for key, label in steps
    ]


def bill_stats_payload(stats) -> api_schemas.BillStatsPayload | None:
    if stats is None:
        return None
    return api_schemas.BillStatsPayload(
        sponsor_count=stats.sponsor_count,
        action_count=stats.action_count,
        version_count=stats.version_count,
        vote_event_count=stats.vote_event_count,
    )


def current_bill_summary_enrichment(enrichments):
    current_enrichments = [
        item
        for item in enrichments
        if (
            item.enrichment_type.value == "bill_summary"
            and item.is_current
            and isinstance((item.content_json or {}).get("summary"), str)
            and item.content_json["summary"].strip()
        )
    ]
    enrichment = max(
        current_enrichments, key=lambda item: item.created_at, default=None
    )
    if enrichment is None:
        return None
    return enrichment


# --- Citation chip topic (the "· License classes" half of "Sec. 4 · License classes")
#
# A section's topic lives in one of two columns, depending on what the section does:
#   * A section creating free-standing law puts it in its own heading:
#     section_heading = "Sec. 14. TRANSFER."
#   * A section creating or amending a statute section leaves section_heading as a
#     bare "Sec. 2." and puts the topic on the cite line instead:
#     cite_heading = "[16E.40] HUMAN SERVICES SYSTEMS MODERNIZATION ADVISORY COUNCIL."
# Reading only section_heading is why most chips showed a number and no topic — on
# SF 334, sections 1-4 are the statute-creating kind. Consulting cite_heading as
# well takes topic coverage across the corpus from 22.0% of sections to 40.2%
# (27,045 of 67,237), measured against production.

# "Sec. 14." / "Section 1." / "ARTICLE 1, Sec. 2." — the number is rendered
# separately, so strip it off before looking for a topic.
_SEC_PREFIX = re.compile(
    r"^\s*(?:art(?:icle)?\.?\s+[\w.]+\s*[,:]?\s*)?sec(?:tion)?\.?\s+[\w.\-]+\.?\s*",
    re.IGNORECASE,
)
# A cite heading names its statute section either bracketed ("[16E.40] ADVISORY
# COUNCIL.") or bare ("174.56 REPORT ON TRUNK HIGHWAY PERFORMANCE"). Either way that
# number is a raw statute citation, which display copy never carries
# (.claude/rules/grounded-answers.md rule 9).
_CITE_NUMBER = re.compile(r"^\s*(?:\[[^\]]*\]|\d+[\dA-Za-z.]*)\s*")
# The Revisor marks amendments with these words inline, so an amended heading reads
# "REPORT ON deleted text begin MAJOR HIGHWAY PROJECTS,deleted text end TRUNK
# HIGHWAY …". It cannot be shown, and it cannot be cleaned either: deciding which
# words survive the amendment would restate the law. Drop the topic instead — a chip
# showing the number alone is a designed state, a chip showing markup is a bug.
_REVISOR_MARKUP = re.compile(
    r"\b(?:deleted|new)\s+text\s+(?:begin|end)\b", re.IGNORECASE
)
# A chip is a label on a card, not a heading. Past this, omit the topic rather than
# truncate: a cut-off phrase reads as broken, and the number alone is already a
# designed state. 80 is where a heading stops being a NAME and starts being a
# SENTENCE, which is the line that actually matters — the chip wraps to the card
# (`excerptChip`'s maxWidth), so a two-line name reads fine while a clause does not.
# Measured over all 49,919 current-version sections in production: the 61-80 band is
# 673 sections and every one is a plain noun phrase ("Sustainable construction and
# demolition waste transition grants program", 71; "Drinking water regionalization
# planning and assistance grants", 61 — the one that prompted this), while past 80
# they turn into full clauses ("Scoping environmental assessment worksheet not
# required for projects that require a mandatory environmental impact statement",
# 124) plus the amended monsters `_REVISOR_MARKUP` already drops. Raising 60 -> 80
# is +673 chips; going on to 120 would add only 212 more, all of them sentences.
_MAX_TOPIC_CHARS = 80


def section_chip_topic(section_heading, cite_heading) -> str:
    """Short sentence-case topic for a citation chip, or "" when the section has
    none worth showing. Only re-cases and trims what the source already says — it
    never re-authors, so a chip cannot claim something the bill's own heading did
    not (.claude/rules/grounded-answers.md rule 1)."""
    topic = _SEC_PREFIX.sub("", (section_heading or "").strip())
    if not re.search(r"[A-Za-z]", topic):
        topic = _CITE_NUMBER.sub("", (cite_heading or "").strip())
    topic = topic.strip().strip(".;:, ")
    if not re.search(r"[A-Za-z]", topic) or _REVISOR_MARKUP.search(topic):
        return ""
    # Compound headings ("APPROPRIATION; COUNTY IT SYSTEMS UPDATES") keep their
    # first clause, which is the heading's own primary term.
    topic = topic.split(";")[0].strip().strip(".;:, ")
    if not topic or _REVISOR_MARKUP.search(topic) or len(topic) > _MAX_TOPIC_CHARS:
        return ""
    # An ALL-CAPS statutory heading downcases whole; one that already carries mixed
    # case keeps its own capitalization, which is the drafter's.
    if topic == topic.upper():
        topic = topic.lower()
    return topic[:1].upper() + topic[1:]


def ai_citation_payloads(
    content, official_url, section_topics=None, section_orders=None
) -> list[api_schemas.AICitationPayload]:
    """Build resolvable per-key-point citations (#377) from the enrichment's
    already-grounded `key_point_citations`. Each targets the bill's official
    source URL (grounded-answers rule 5 — the location must resolve); a bill
    without an official URL yields no citations rather than a dead link.

    `section_topics` maps the same (section_id, quote) pair used for a resolved
    position to its topic. Unique section ids also carry an id-only fallback. This
    fills in the "· Topic" half of a chip whose stored label carries only a number
    without assigning one repeated id's heading to a different section (#869).

    `section_orders` maps (section_id, quote) -> the POSITION of the section that
    citation cites, which is what the chip jumps to and badges. The stored
    `section_id` cannot say on its own: 66 current versions repeat one id across
    several sections (#854). The pair is the key because two citations can share an
    id and still cite different sections, and the quote is the thing that tells them
    apart — the router resolves it (`_citation_section_orders`). A citation missing
    from the map leaves the chip jumping to the first section carrying the id, while
    no section claims to be the source of the key point."""
    raw = content.get("key_point_citations")
    if not isinstance(raw, list) or not official_url:
        return []
    citations: list[api_schemas.AICitationPayload] = []
    for index, entry in enumerate(raw):
        if not isinstance(entry, dict):
            continue
        section_id = entry.get("section_id")
        label = entry.get("label")
        quote = entry.get("quote")
        if not (
            isinstance(section_id, str)
            and isinstance(label, str)
            and isinstance(quote, str)
            and section_id.strip()
            and label.strip()
            and quote.strip()
        ):
            continue
        section_id = section_id.strip()
        quote = quote.strip()
        citation_key = (section_id, quote)
        citations.append(
            api_schemas.AICitationPayload(
                id=f"{section_id}-{index}",
                label=label.strip(),
                url=official_url,
                excerpt=quote,
                section_id=section_id,
                section_order=(section_orders or {}).get(citation_key),
                section_topic=(section_topics or {}).get(
                    citation_key, (section_topics or {}).get(section_id, "")
                ),
            )
        )
    return citations


def display_summary(content: dict) -> str | None:
    """The summary a READER should see: ``plain_language_summary`` when populated,
    else the formal ``summary``.

    The enrichment writes both, and grounded-answers rule 9 has always said the
    plain-language one wins — but nothing read it until now, so every surface showed
    the formal one (#766). Measured across all 10,471 production bills, the two
    differ on 10,115, and the plain-language field is the better read on every axis
    the rule names:

    ==========================  =========  ==============
    across 10,471 bills         ``summary``  ``plain_language_summary``
    ==========================  =========  ==============
    statute citations                   81               8
    raw 7-digit dollar figures        1445             691
    empty                                0               0
    average length              482 chars       423 chars
    ==========================  =========  ==============

    A blind read of a reproducible 20-bill sample scored it plainer on 13, worse on
    5, level on 2 — "Gives special education teachers four paid workdays each school
    year" against "provide teachers who serve students with individualized education
    programs or individualized family services plans four contract days".

    NOT used by the Ask router's bill-disambiguation step, which deliberately keeps
    reading the formal ``summary`` — see ``_resolve_bill_by_content`` in
    ``alethical/api/routers/ask.py``.
    """
    for key in ("plain_language_summary", "summary"):
        value = content.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return None


def ai_analysis_payload_for_enrichment(
    enrichment, official_url=None, section_topics=None, section_orders=None
) -> api_schemas.AIAnalysisPayload | None:
    if enrichment is None:
        return None
    content = enrichment.content_json or {}
    short_title = content.get("short_title")
    summary = display_summary(content)
    key_points = content.get("key_points")
    policy_areas = content.get("policy_areas")
    question_prompts = content.get("question_prompts")
    return api_schemas.AIAnalysisPayload(
        short_title=short_title.strip()
        if isinstance(short_title, str) and short_title.strip()
        else None,
        summary=summary.strip()
        if isinstance(summary, str) and summary.strip()
        else None,
        key_points=(
            [
                item.strip()
                for item in key_points
                if isinstance(item, str) and item.strip()
            ]
            if isinstance(key_points, list)
            else []
        ),
        # Badges display canonical issues (issue_taxonomy) so a card's tags match
        # the Search Bills filter chips; unmapped rare values fall through
        # Title-Cased. De-duped, display only — stored data is untouched.
        policy_areas=(
            canonicalize_areas([item for item in policy_areas if isinstance(item, str)])
            if isinstance(policy_areas, list)
            else []
        ),
        citations=ai_citation_payloads(
            content, official_url, section_topics, section_orders
        ),
        # Bill-specific Ask chips (#550), served as-is; empty for un-re-enriched
        # summaries so the frontend keeps its safe generic fallback.
        question_prompts=(
            [
                item.strip()
                for item in question_prompts
                if isinstance(item, str) and item.strip()
            ]
            if isinstance(question_prompts, list)
            else []
        ),
    )


def ai_analysis_payload(
    enrichments, official_url=None
) -> api_schemas.AIAnalysisPayload | None:
    return ai_analysis_payload_for_enrichment(
        current_bill_summary_enrichment(enrichments), official_url
    )


def bill_list_item(
    bill,
    *,
    include_tracking: bool = False,
    co_author_count: int = 0,
    include_companion: bool = False,
    effective_date: str | None = None,
    session=None,
    only_what_a_card_draws: bool = False,
) -> api_schemas.BillListItem:
    """One bill as a list row.

    ``only_what_a_card_draws`` leaves out the parts of a bill that a result card
    never puts on screen, for a caller that draws nothing but cards. It leaves out
    3 pieces of the AI analysis -- the key points, the suggested questions and the
    citations -- which the bill page and the Ask page draw from their own reads,
    and 2 fields on every action, its group and its journal page, which no screen
    in the app reads at all. Everything a card draws is untouched, including the
    full action feed the card's latest-action line is built from.

    Measured on the `/bills` response for 10 bills (#2025): 22,527 bytes over the
    wire become 15,053. It is a third of the bytes and about 38 ms, not a fix for
    that page's wait, which is 60% the shared program download.

    Off by default, because most callers here are not drawing a card. The Ask
    answer page reads a bill's suggested questions straight off the card it is
    handed while its own read is still in flight, so a caller that feeds Ask must
    leave this alone.
    """
    # ``session`` is passed only by the Ask paths, and only for a bill outside the
    # Legislature's regular session (#810). Every other caller lists one session's
    # bills under a heading that already names it, so serving it there would repeat
    # the same string on every row for nothing.
    analysis = ai_analysis_payload(bill.enrichments)
    if analysis is not None and only_what_a_card_draws:
        analysis = analysis.model_copy(
            update={"key_points": [], "question_prompts": [], "citations": []}
        )
    return api_schemas.BillListItem(
        id=bill.bill_key,
        file_type=bill.file_type,
        file_number=bill.file_number,
        title=bill.title,
        description=(bill.description or "").strip() or None,
        session=session,
        current_status=bill.current_status,
        status_key=bill.status_key,
        latest_action_at=bill.latest_action_at,
        official_url=bill.official_url,
        is_omnibus=bill.is_omnibus,
        effective_date=effective_date,
        chief_sponsors=sponsor_payloads(bill.chief_sponsorships),
        co_author_count=co_author_count,
        companion=companion_payload(bill) if include_companion else None,
        stats=bill_stats_payload(bill.stats),
        tracked=tracking_payload(bill.tracked_by) if include_tracking else None,
        ai_analysis=analysis,
        actions=[
            bill_action_payload(action, keep_unread_fields=not only_what_a_card_draws)
            for action in bill.actions
        ],
    )


def bill_action_payload(
    action, *, keep_unread_fields: bool = True
) -> api_schemas.BillActionPayload:
    """One action on a bill.

    ``keep_unread_fields`` off leaves out the action's group and its journal page.
    No screen in the app reads either: they appear nowhere in
    ``apps/frontend/src`` outside a test fixture. They stay on by default so this
    change is the one response it was measured on rather than every response that
    carries an action.
    """
    return api_schemas.BillActionPayload(
        action_number=action.action_number,
        action_text=action.action_text,
        action_group=action.action_group if keep_unread_fields else None,
        action_description=action.action_description,
        committee_name=action.committee_name,
        action_at=action.action_at,
        journal_page=action.journal_page if keep_unread_fields else None,
        roll_call_text=action.roll_call_text,
        first_seen_at=action.created_at,
    )


def companion_payload(bill) -> api_schemas.CompanionBillPayload | None:
    """Serialize a bill's House/Senate companion, or None if unlinked. `id` is
    the companion's bill_key so the frontend can link to /bills/{id} (#293)."""
    companion = getattr(bill, "companion_bill", None)
    if companion is None:
        return None
    return api_schemas.CompanionBillPayload(
        id=companion.bill_key,
        code=f"{companion.file_type} {companion.file_number}",
        status=companion.current_status,
        status_key=companion.status_key,
    )


def district_payload(district) -> api_schemas.DistrictPayload:
    return api_schemas.DistrictPayload(
        id=str(district.id), code=district.code, label=district.label
    )


def current_service_payload(service_period) -> api_schemas.CurrentServicePayload | None:
    if service_period is None:
        return None
    return api_schemas.CurrentServicePayload(
        chamber=service_period.chamber.slug,
        party=service_period.party,
        district=district_payload(service_period.district),
        email=clean_contact_email(service_period.email),
        phone=service_period.phone,
        office_address=clean_office_address(service_period.office_address),
        profile_url=normalize_legislator_profile_url(service_period.profile_url),
        photo_url=service_period.photo_url,
        elected=service_period.elected,
        term=service_period.term,
        represented_city=service_period.represented_city,
    )


def clean_contact_email(value: str | None) -> str | None:
    text = (value or "").strip()
    if text.lower().startswith("mailto:"):
        text = text[7:].strip()
    return text if re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", text) else None


def normalize_legislator_profile_url(value: str | None) -> str | None:
    text = (value or "").strip()
    match = re.search(r"[?&]leg_id=(\d+)", text, re.IGNORECASE)
    if match:
        return f"https://www.senate.mn/members/member_bio.html?leg_id={match.group(1)}"
    # The House's old address (members.asp?id=N) redirects to /members/profile/N,
    # so both name 1 member page; the roster stores the old form.
    match = re.fullmatch(
        r"https?://(?:www\.)?house\.(?:leg\.state\.mn\.us|mn\.gov)"
        r"/members/(?:members\.asp\?id=|profile/)(\d+)/?",
        text,
        re.IGNORECASE,
    )
    if match:
        return f"https://www.house.mn.gov/members/profile/{match.group(1)}"
    return re.sub(r"^http:", "https:", text, flags=re.IGNORECASE) or None


def clean_office_address(value: str | None) -> str | None:
    lines = []
    for raw_line in re.split(r"[\r\n|]+", value or ""):
        line = raw_line.strip(" ,")
        if not line or line == "*":
            continue
        if re.search(
            r"^(?:capitol office|toll free|e-?mail|email updates|subscribe|click to subscribe|meeting request)|(?:newsletter|minority leader|majority leader)$",
            line,
            re.IGNORECASE,
        ):
            continue
        if re.fullmatch(r"[\d\s().+\-]{7,}", line):
            continue
        if line not in lines:
            lines.append(line)
    return "\n".join(lines) or None


def service_history_payload(
    election_history,
) -> api_schemas.ServiceHistoryPayload | None:
    """Serialize a member's ordered Legislative Service history (issue #486).
    ``election_history`` rows arrive ordered by ``period_sequence`` (the
    relationship's order_by). The term counts the current chamber only, so it is
    read from the single ``is_current_chamber`` row."""
    if not election_history:
        return None
    term = next(
        (row.term_number for row in election_history if row.is_current_chamber),
        None,
    )
    return api_schemas.ServiceHistoryPayload(
        term=term,
        periods=[
            api_schemas.ElectionPeriodPayload(
                chamber=row.chamber.chamber_type.value
                if hasattr(row.chamber.chamber_type, "value")
                else str(row.chamber.chamber_type),
                initial_year=row.initial_year,
                reelection_years=list(row.reelection_years or []),
            )
            for row in election_history
        ],
    )


def legislator_stats_payload(
    stats_rows,
    *,
    total_bill_count: int | None = None,
    chief_bill_count: int | None = None,
) -> api_schemas.LegislatorStatsPayload | None:
    """Serialize a legislator's stats. Authorship counts (total/chief bill
    counts) may be supplied live from a Sponsorship join to override the stored
    LegislatorStats, which can be stale or attributed to a shadow author-keyed
    row rather than the directory row (#291); vote/committee counts still come
    from the stored stats row."""
    stats = stats_rows[0] if stats_rows else None
    if stats is None and total_bill_count is None and chief_bill_count is None:
        return None
    return api_schemas.LegislatorStatsPayload(
        chief_bill_count=chief_bill_count
        if chief_bill_count is not None
        else (stats.chief_bill_count if stats else 0),
        total_bill_count=total_bill_count
        if total_bill_count is not None
        else (stats.total_bill_count if stats else 0),
        vote_record_count=stats.vote_record_count if stats else 0,
        committee_count=stats.committee_count if stats else 0,
    )


def legislator_list_item(
    legislator,
    *,
    total_bill_count: int | None = None,
    chief_bill_count: int | None = None,
    committee_names: list[str] | None = None,
    committee_assignments: list[tuple[str, str | None]] | None = None,
    current_service=None,
    election_history=None,
    issue_areas: list[str] | None = None,
) -> api_schemas.LegislatorListItem:
    service = current_service or next(iter(legislator.service_periods), None)
    committees = None
    if committee_assignments is not None:
        committees = [
            api_schemas.CommitteePayload(name=name, role=role)
            for name, role in committee_assignments
        ]
    elif committee_names:
        committees = [
            api_schemas.CommitteePayload(name=name) for name in committee_names
        ]
    return api_schemas.LegislatorListItem(
        id=str(legislator.id),
        slug=legislator.slug,
        full_name=legislator.full_name,
        current_service=current_service_payload(service),
        committees=committees,
        stats=legislator_stats_payload(
            legislator.stats,
            total_bill_count=total_bill_count,
            chief_bill_count=chief_bill_count,
        ),
        service_history=service_history_payload(election_history)
        if election_history
        else None,
        issue_areas=issue_areas or None,
    )


def chat_message_payload(message) -> api_schemas.ChatMessagePayload:
    citations = (
        message.citation_payload.get("citations", [])
        if message.citation_payload
        else []
    )
    return api_schemas.ChatMessagePayload(
        id=str(message.id),
        role=message.role.value
        if hasattr(message.role, "value")
        else str(message.role),
        content=message.content,
        citations=citations,
        created_at=message.created_at,
    )


def chat_session_payload(
    session_row, *, subject_bill_id: str | None = None
) -> api_schemas.ChatSessionPayload:
    return api_schemas.ChatSessionPayload(
        id=str(session_row.id),
        title=session_row.title,
        subject_bill_id=subject_bill_id,
        last_message_at=session_row.last_message_at,
    )
