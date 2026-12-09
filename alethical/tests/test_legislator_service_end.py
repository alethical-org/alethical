"""Service end dates come only from the LRL record's stated Term of Office.

The fixture blocks repeat the live lrl.mn.gov/legdb/fulldetail markup shapes
(ASP.NET ``ListView_termdata_ctrlN_*`` spans, read 2026-12-09 from the records
of Sen. Nicole Mitchell, id 15586, and Rep. Joe Schomacker, id 15367).
"""

from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy.orm import Session

from alethical.db.models import (
    Legislator,
    LegislativeSession,
    LegislatorServicePeriod,
    SessionType,
)
from alethical.db.session import get_engine
from alethical.pipeline import legislator_service_end as service_end
from alethical.pipeline.minnesota import MinnesotaIngestionPipeline


def block(
    index: int,
    session: int,
    body: str,
    district: str,
    term: str,
    *,
    unfinished: bool = False,
    reason: str | None = None,
) -> str:
    prefix = f"ctl00_Main_ListView_termdata_ctrl{index}"
    unfin = (
        f'<span id="{prefix}_Label_unfin"> (unfinished term)</span>'
        if unfinished
        else ""
    )
    why = (
        f'<span id="{prefix}_Label_unfinsihedlabel" class="font-weight-bold">'
        f'Reason for unfinished term:</span> <span id="{prefix}_label_unfinished">{reason}</span>'
        if reason
        else ""
    )
    return f"""
    <h3 style="display: inline;">{session}th Legislative Session</h3>
    <a id="{prefix}_HyperLink_sessiondetails" href="http://www.leg.state.mn.us/lrl/timecapsule/session.aspx?sess={session}">Session Details</a>
    <b>Body: </b> <span id="{prefix}_Label_body">{body}</span>
    <b>District: </b> <span id="{prefix}_Labeldist">{district}</span>
    <b>Term of Office: </b> <span id="{prefix}_Labelterm">{term}</span>
    {unfin}
    <b>Oath Date: </b> <span id="{prefix}_Label">1/2/2023</span>
    {why}
    """


MITCHELL = block(
    0, 94, "Senate", "47", "1/2/2023 to 7/25/2025", unfinished=True, reason="Resigned"
) + block(1, 93, "Senate", "47", "1/2/2023 to 7/25/2025")
SCHOMACKER = block(0, 94, "House", "21A", "1/6/2025 to 6/21/2026") + block(
    1, 93, "House", "21A", "1/2/2023 to 1/5/2025"
)


def test_parses_stated_end_reason_and_unfinished_flag():
    terms = service_end.parse_lrl_terms(MITCHELL)
    latest = service_end.matching_term(
        terms, session_number=94, chamber="senate", district="47"
    )
    assert latest.end == date(2025, 7, 25)
    assert latest.unfinished and latest.reason == "Resigned"
    retired = service_end.matching_term(
        service_end.parse_lrl_terms(SCHOMACKER),
        session_number=94,
        chamber="house",
        district="21A",
    )
    assert retired.end == date(2026, 6, 21)
    assert not retired.unfinished and retired.reason is None


def test_senate_term_spanning_two_sessions_ends_only_the_later_period():
    terms = service_end.parse_lrl_terms(MITCHELL)
    assert (
        service_end.matching_term(
            terms, session_number=93, chamber="senate", district="47"
        )
        is None
    )
    # A district written with a leading zero still matches.
    padded = service_end.parse_lrl_terms(
        block(0, 94, "Senate", "06", "1/2/2023 to 3/20/2025")
    )
    assert service_end.matching_term(
        padded, session_number=94, chamber="senate", district="6"
    )


def test_inexact_or_ambiguous_terms_give_no_date():
    open_ended = service_end.parse_lrl_terms(
        block(0, 94, "House", "10A", "1/6/2025 to ?")
    )
    assert open_ended[0].end is None
    duplicate = service_end.parse_lrl_terms(
        block(0, 94, "House", "10A", "1/6/2025 to 2/1/2025")
        + block(1, 94, "House", "10A", "2/2/2025 to 3/1/2025")
    )
    assert (
        service_end.matching_term(
            duplicate, session_number=94, chamber="house", district="10A"
        )
        is None
    )


def test_record_id_comes_from_every_stored_profile_shape():
    assert (
        service_end.lrl_record_id("https://www.house.mn.gov/members/profile/15367")
        == "15367"
    )
    assert (
        service_end.lrl_record_id(
            "https://www.senate.mn/members/member_bio.php?leg_id=15586"
        )
        == "15586"
    )
    assert (
        service_end.lrl_record_id("https://www.lrl.mn.gov/legdb/fulldetail?ID=10013")
        == "10013"
    )
    assert service_end.lrl_record_id(None) is None


def _member(
    pipeline, refs, session, name, chamber, district, record_id, *, current=False
):
    chamber_row = refs["chambers"][chamber]
    district_row = pipeline.upsert_district(refs, chamber_row, district)
    legislator = Legislator(
        jurisdiction_id=refs["jurisdiction"].id,
        slug=f"endtest-{uuid.uuid4().hex[:10]}",
        external_key=f"key-{uuid.uuid4().hex}",
        full_name=name,
        sort_name=name,
    )
    pipeline.db.add(legislator)
    pipeline.db.flush()
    period = LegislatorServicePeriod(
        legislator_id=legislator.id,
        session_id=session.id,
        chamber_id=chamber_row.id,
        district_id=district_row.id,
        period_sequence=1,
        is_current=current,
        profile_url=f"https://www.house.mn.gov/members/profile/{record_id}",
    )
    pipeline.db.add(period)
    pipeline.db.flush()
    return period


def test_backfill_writes_only_stated_ended_dates(monkeypatch, seed_database: None):
    tag = uuid.uuid4().hex[:8]
    pages = {
        "1": block(
            0,
            99,
            "House",
            "10A",
            "1/6/2099 to 3/20/2099",
            unfinished=True,
            reason="Death",
        ),
        "2": block(0, 99, "House", "10B", "1/6/2099 to 1/3/2101"),
        "3": block(0, 99, "House", "11A", "1/6/2099 to ?"),
        "4": block(0, 99, "House", "99B", "1/6/2099 to 3/20/2099"),
        "5": block(0, 99, "House", "12A", "1/6/2099 to 3/20/2099"),
    }
    monkeypatch.setattr(
        service_end, "fetch_text", lambda _sess, url: pages[url.rsplit("=", 1)[1]]
    )
    with Session(get_engine()) as db:
        monkeypatch.setattr(db, "commit", db.flush)
        pipeline = MinnesotaIngestionPipeline(db)
        refs = pipeline.seed_reference_data()
        session = LegislativeSession(
            jurisdiction_id=refs["jurisdiction"].id,
            slug=f"test-{tag}",
            session_number=99,
            session_type=SessionType.regular,
            year_start=2099,
            year_end=2100,
            name="End date test session",
            is_current=False,
        )
        db.add(session)
        db.flush()
        name = f"Endtest {tag}"
        ended = _member(pipeline, refs, session, f"{name} A", "house", "10A", "1")
        future = _member(pipeline, refs, session, f"{name} B", "house", "10B", "2")
        inexact = _member(pipeline, refs, session, f"{name} C", "house", "11A", "3")
        unmatched = _member(pipeline, refs, session, f"{name} D", "house", "10A", "4")
        current = _member(
            pipeline, refs, session, f"{name} E", "house", "12A", "5", current=True
        )
        periods = [ended, future, inexact, unmatched, current]

        preview = service_end.backfill(
            db, dry_run=True, today=date(2100, 6, 1), sess=object(), legislator=name
        )
        assert preview.proposed == 1 and preview.written == 0
        assert all(period.end_date is None for period in periods)

        stats = service_end.backfill(
            db, dry_run=False, today=date(2100, 6, 1), sess=object(), legislator=name
        )
        assert stats.periods_seen == 4  # the current period is never read
        assert stats.written == 1
        assert ended.end_date == date(2099, 3, 20)
        assert (
            ended.end_date_source_url == "https://www.lrl.mn.gov/legdb/fulldetail?id=1"
        )
        assert stats.proposals[0]["reason"] == "Death"
        assert (stats.not_yet_ended, stats.no_exact_end, stats.no_single_match) == (
            1,
            1,
            1,
        )
        assert all(period.end_date is None for period in periods[1:])
        db.rollback()
