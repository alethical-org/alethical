from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from sqlalchemy import text

from alethical.db.session import get_engine
from alethical.pipeline import committee_memberships
from alethical.pipeline.legislative_refresh import bill_refresh_interval
from alethical.pipeline.request_limits import (
    DatabaseRequestLimiter,
    RateLimitedSession,
    retry_after_seconds,
)
from alethical.pipeline.roster_pdf import parse_roster_pdf

FIXTURE = Path(__file__).parent / "fixtures" / "roster-pdf-text.txt"


def test_partial_roster_with_both_headings_cannot_remove_members():
    source = FIXTURE.read_text()
    source = source.replace("Acomb, Patty (DFL)", "unreadable")
    with pytest.raises(ValueError, match="Incomplete or duplicate house"):
        parse_roster_pdf(source)


def test_missing_vacancy_is_not_evidence_of_vacancy():
    source = FIXTURE.read_text().replace("Vacant", "unreadable")
    with pytest.raises(ValueError, match="Incomplete or duplicate house"):
        parse_roster_pdf(source)


def test_thin_committee_source_retains_memberships(monkeypatch):
    db = Mock()
    db.scalar.return_value = SimpleNamespace(id="session")
    member = SimpleNamespace(id="member")
    chamber = SimpleNamespace(slug="house")
    monkeypatch.setattr(
        committee_memberships,
        "current_legislator_rows",
        lambda *_: [(member, chamber, "https://example.test/member")],
    )
    monkeypatch.setattr(
        committee_memberships,
        "fetch_text",
        lambda *_: "<html>Temporary maintenance</html>",
    )
    clear = Mock()
    monkeypatch.setattr(committee_memberships, "clear_current_memberships", clear)
    with pytest.raises(RuntimeError, match="retaining all saved"):
        committee_memberships.backfill(db, dry_run=False, cleanup_orphans=False)
    clear.assert_not_called()
    db.commit.assert_not_called()


def test_cadence_uses_sitting_intervals_and_post_adjournment():
    assert bill_refresh_interval(
        date(2026, 3, 1), sitting_start=date(2026, 2, 1), sitting_end=date(2026, 5, 18)
    ) == timedelta(hours=4)
    assert bill_refresh_interval(
        date(2026, 3, 1), sitting_start=date(2026, 3, 1), special=True
    ) == timedelta(hours=2)
    assert bill_refresh_interval(
        date(2026, 5, 30), sitting_end=date(2026, 5, 18)
    ) == timedelta(hours=4)
    assert bill_refresh_interval(
        date(2026, 6, 2), sitting_end=date(2026, 5, 18)
    ) == timedelta(days=7)
    assert bill_refresh_interval(date(2026, 1, 1)) == timedelta(days=7)


def test_retry_after_integer_date_and_invalid():
    assert retry_after_seconds("120") == 120
    assert (
        retry_after_seconds(
            "Wed, 07 Oct 2026 12:01:00 GMT", now=datetime(2026, 10, 7, 12, tzinfo=UTC)
        )
        == 60
    )
    assert retry_after_seconds("bad") == 1
    assert retry_after_seconds("999999") == 3600


def test_busy_response_sets_shared_cooldown():
    session = Mock()
    session.get.return_value = SimpleNamespace(
        status_code=429, headers={"Retry-After": "120"}
    )
    limiter = Mock()
    RateLimitedSession(session, limiter).get("https://www.house.mn.gov/test")
    limiter.wait.assert_called_once_with("https://www.house.mn.gov/test")
    limiter.defer.assert_called_once_with("https://www.house.mn.gov/test", 120)


def test_database_limiter_reserves_after_shared_cooldown(monkeypatch, seed_database):
    engine = get_engine()
    limiter = DatabaseRequestLimiter(engine, interval_seconds=0.01)
    limiter.defer("https://www.house.mn.gov/test", 1)
    # Inspect the shared state rather than sleeping a second in the test.
    with engine.connect() as db:
        wait = db.execute(
            text(
                "SELECT EXTRACT(EPOCH FROM blocked_until - clock_timestamp()) FROM source_request_limits WHERE host='house.mn.gov'"
            )
        ).scalar_one()
    assert 0 < wait <= 1
    assert limiter.key("https://house.mn.gov/another") == limiter.key(
        "https://www.house.mn.gov/test"
    )


def test_conditional_bill_text_reuses_only_matching_body_after_304():
    from alethical.pipeline.minnesota import MinnesotaIngestionPipeline, content_hash

    body = "<html>official bill</html>"
    prior = SimpleNamespace(
        content_hash=content_hash(body),
        metadata_json={"conditional_body": body, "etag": '"v1"'},
    )
    db = Mock()
    db.scalar.return_value = prior
    http = Mock()
    http.get.return_value = SimpleNamespace(status_code=304)
    pipeline = MinnesotaIngestionPipeline(db, sess=http, conditional_bill_text=True)
    assert pipeline._fetch_bill_html(
        SimpleNamespace(id="run"), "https://revisor.mn.gov/bill", "key"
    ) == (body, prior)
    assert http.get.call_args.kwargs["headers"] == {"If-None-Match": '"v1"'}


def test_conditional_bill_text_rejects_304_for_corrupt_copy():
    from alethical.pipeline.minnesota import (
        MinnesotaIngestionError,
        MinnesotaIngestionPipeline,
    )

    db = Mock()
    db.scalar.return_value = SimpleNamespace(
        content_hash="different",
        metadata_json={"conditional_body": "corrupt", "etag": '"v1"'},
    )
    http = Mock()
    http.get.return_value = SimpleNamespace(status_code=304)
    pipeline = MinnesotaIngestionPipeline(db, sess=http, conditional_bill_text=True)
    with pytest.raises(MinnesotaIngestionError, match="without a saved matching"):
        pipeline._fetch_bill_html(
            SimpleNamespace(id="run"), "https://revisor.mn.gov/bill", "key"
        )


def test_unknown_session_refused_before_source_or_database_access():
    from alethical.pipeline.legislative_refresh import refresh_bills, refresh_roster

    engine = Mock()
    for refresh in (refresh_bills, refresh_roster):
        with pytest.raises(ValueError, match="No legislative session mapped"):
            refresh(engine, session_code="0952028", target="production")
    engine.assert_not_called()


def test_redirect_destination_gets_its_own_source_slot():
    session = Mock()
    redirect = Mock(status_code=302, headers={"Location": "https://senate.mn/member"})
    result = Mock(status_code=200)
    session.get.side_effect = [redirect, result]
    limiter = Mock()
    assert (
        RateLimitedSession(session, limiter).get("https://leg.mn.gov/member") is result
    )
    assert [call.args[0] for call in limiter.wait.call_args_list] == [
        "https://leg.mn.gov/member",
        "https://senate.mn/member",
    ]
    assert all(
        call.kwargs["allow_redirects"] is False for call in session.get.call_args_list
    )
    redirect.close.assert_called_once()


def test_senate_old_and_new_hosts_share_one_pacing_budget():
    """senate.mn redirects to mnsenate.gov; a redirect must not double the
    Senate's request budget, and the new host's API shares it too."""
    keys = {
        DatabaseRequestLimiter.key(url)
        for url in (
            "https://www.senate.mn/journals/2025-2026/20260517078.pdf",
            "https://www.mnsenate.gov/journals/2025-2026/20260517078.pdf",
            "https://www.mnsenate.gov/api/journal/gotopage?page=7&ls=94",
            "https://api.mnsenate.gov/journal",
        )
    }
    assert keys == {"senate.mn"}


def test_revisor_api_and_website_share_pacing_budget():
    assert DatabaseRequestLimiter.key(
        "https://api.revisor.mn.gov/bills"
    ) == DatabaseRequestLimiter.key("https://www.revisor.mn.gov/bills")


def test_new_biennium_cannot_replace_previous_session_roster():
    from alethical.pipeline.roster_pdf import validate_roster_biennium

    source = FIXTURE.read_text()
    validate_roster_biennium(source, year_start=2025, year_end=2026)
    with pytest.raises(ValueError, match="mapping review"):
        validate_roster_biennium(
            source.replace("2025-2026", "2027-2028"), year_start=2025, year_end=2026
        )


def test_unknown_current_or_future_session_is_reviewed_not_invented():
    from scripts.check_legislative_sessions import unreviewed_session_codes

    html = '<select name="session"><option value="0942025">Current</option><option value="0952027">New</option><option value="2942026">Special</option><option value="0912019">Historical</option></select>'
    assert unreviewed_session_codes(html) == ["2942026"]
    with pytest.raises(ValueError, match="could not be read"):
        unreviewed_session_codes("<html>maintenance</html>")


def test_reviewed_calendar_refreshes_both_regular_years_during_continuing_sitting():
    from alethical.pipeline.legislative_calendar import session_refresh_interval

    assert session_refresh_interval("0942025", date(2026, 3, 1)) == timedelta(hours=4)
    assert session_refresh_interval("0942026", date(2026, 3, 1)) == timedelta(hours=4)
    assert session_refresh_interval("0942025", date(2025, 8, 1)) == timedelta(days=7)
    assert session_refresh_interval("1942025", date(2025, 6, 9)) == timedelta(hours=2)
    assert session_refresh_interval("1942025", date(2025, 6, 24)) == timedelta(hours=4)
    assert session_refresh_interval("1942025", date(2025, 6, 25)) == timedelta(days=7)
    with pytest.raises(ValueError, match="No legislative session mapped"):
        session_refresh_interval("0952028", date(2027, 1, 12))


def test_embedding_failure_rolls_back_canonical_bill_too(monkeypatch):
    from alethical.pipeline import legislative_refresh as refresh
    from alethical.pipeline.minnesota import BillSearchResult
    from alethical.pipeline import rag_ingest

    db = Mock()
    context = Mock()
    context.__enter__ = Mock(return_value=db)
    context.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(refresh, "Session", lambda *_: context)
    source = Mock()
    monkeypatch.setattr(
        refresh, "rate_limited_source_session", lambda *_a, **_kw: source
    )
    pipeline = Mock()
    pipeline.ingest_bills.return_value = {
        "bill_refresh_rejections": [],
        "text_changed_bill_keys": ["94-2025-HF1"],
        "summary_changed_bill_keys": [],
        "bill_keys": ["94-2025-HF1"],
    }
    monkeypatch.setattr(
        refresh, "MinnesotaIngestionPipeline", lambda *_a, **_kw: pipeline
    )
    embedding = Mock(side_effect=RuntimeError("embedding service unavailable"))
    monkeypatch.setattr(rag_ingest, "build_rag_rows_for_bill_keys", embedding)
    result = refresh.refresh_bills(
        Mock(),
        session_code="0942025",
        target="production",
        inventory=[
            BillSearchResult(
                chamber="House",
                file_type="HF",
                file_number=1,
                description="Bill",
                status_xml_uri="",
                latest_text_html_uri="",
                session_code="0942025",
            )
        ],
    )
    assert result["accepted"] == 0
    assert result["failed"] == [{"bill_key": "94-2025-HF1", "error": "RuntimeError"}]
    embedding.assert_called_once_with(db, ["94-2025-HF1"], database_target="production")
    db.rollback.assert_called_once()
    db.commit.assert_not_called()
    source.close.assert_called_once()


@pytest.mark.parametrize(
    ("code", "session", "year"), [("0942026", 94, 2025), ("0952027", 95, 2027)]
)
@pytest.mark.parametrize("changed_mid_scan", [False, True])
def test_discovery_splits_source_cap_and_finds_sparse_high_number(
    monkeypatch, code, session, year, changed_mid_scan
):
    from alethical.pipeline import minnesota

    numbers = [*range(1, 501), 8001]
    calls = []

    def discover(_source, *, chamber, bill_range, session_code):
        start, end = map(int, bill_range.split("-"))
        calls.append((chamber, start, end))
        selected = (
            [n for n in numbers if start <= n <= end][-500:]
            if chamber == "House"
            else []
        )
        if changed_mid_scan and (start, end) != (1, 99_999):
            selected = [number for number in selected if number != 8001]
        return [
            minnesota.BillSearchResult(
                chamber=chamber,
                file_type="HF",
                file_number=n,
                description="Bill",
                status_xml_uri=f"https://api.revisor.mn.gov/bills/v1/{session}/{year}/0/HF/{n}/",
                latest_text_html_uri=f"https://www.revisor.mn.gov/bills/{session}/{year}/0/HF/{n}/versions/latest/",
                session_code=session_code,
            )
            for n in selected
        ]

    monkeypatch.setattr(minnesota, "discover_bill_range", discover)
    if changed_mid_scan:
        with pytest.raises(minnesota.MinnesotaIngestionError, match="omitted.*8001"):
            minnesota.discover_complete_session_bills(Mock(), session_code=code)
    else:
        rows = minnesota.discover_complete_session_bills(Mock(), session_code=code)
        assert [row.file_number for row in rows] == numbers
        assert len(calls) < 30


def test_discovery_rejects_malformed_empty_source(monkeypatch):
    from alethical.pipeline import minnesota

    monkeypatch.setattr(minnesota, "fetch_text", lambda *_a: "<html>Maintenance</html>")
    with pytest.raises(minnesota.MinnesotaIngestionError, match="source envelope"):
        minnesota.discover_bill_range(Mock(), chamber="House", bill_range="1-500")


def test_future_sitting_uses_planned_start_without_invented_end():
    from alethical.pipeline.legislative_calendar import session_refresh_interval

    assert session_refresh_interval("0952027", date(2027, 1, 11)) == timedelta(
        minutes=15
    )
    assert session_refresh_interval("0952027", date(2027, 1, 12)) == timedelta(hours=4)


def test_committee_collection_refuses_a_current_member_without_profile():
    db = Mock()
    db.execute.return_value.all.return_value = [(Mock(), Mock(slug="house"), None)]
    with pytest.raises(RuntimeError, match="no profile URL"):
        committee_memberships.current_legislator_rows(db, "session")


@pytest.mark.parametrize(
    "failure",
    ["write_errors", "source_errors", "no_profile_url", "stage_errors", "service_end"],
)
def test_roster_command_reports_incomplete_stages_as_failure(monkeypatch, failure):
    from scripts import refresh_legislative_records as command

    monkeypatch.setattr(command, "database_url_for_target", lambda *_: "local")
    monkeypatch.setattr(command, "_validated_database_target", lambda *_: None)
    monkeypatch.setattr(command, "create_engine", lambda *_a, **_kw: Mock())
    bio = {
        "fetch_errors": 0,
        "write_errors": 0,
        "source_errors": 0,
        "no_profile_url": 0,
    }
    if failure in bio:
        bio[failure] = 1
    monkeypatch.setattr(
        command,
        "refresh_roster",
        lambda *_a, **_kw: {
            "service": {"fetch_errors": 0, "write_errors": 0, "no_data": 0},
            "bio": bio,
            "service_end": {"fetch_errors": int(failure == "service_end")},
            "stage_errors": {"committees": "RuntimeError: x"}
            if failure == "stage_errors"
            else {},
        },
    )
    assert (
        command.main(
            ["--kind", "roster", "--target", "local", "--session-code", "0942026"]
        )
        == 1
    )


@pytest.mark.parametrize(
    "field, expected",
    [
        ("source_errors", 1),
        ("write_errors", 1),
        ("no_source_match", 2),
        ("ambiguous_or_missing_names", 2),
        ("cross_chamber_mirror", 0),
    ],
)
def test_votes_command_distinguishes_failure_review_and_success(
    monkeypatch, capsys, field, expected
):
    import json
    from scripts import refresh_legislative_records as command
    from alethical.pipeline.votes import BackfillStats

    monkeypatch.setattr(command, "database_url_for_target", lambda *_: "local")
    monkeypatch.setattr(command, "_validated_database_target", lambda *_: None)
    monkeypatch.setattr(command, "create_engine", lambda *_a, **_kw: Mock())
    missing = vars(BackfillStats()) | {field: 1}

    def refresh(*_a, **_kw):
        print("source diagnostic")
        return {
            "missing": missing,
            "corrections": {
                "failed": [],
                "rejected": [],
                "updated": [],
                "unchanged": [],
            },
        }

    monkeypatch.setattr(command, "refresh_votes", refresh)
    assert (
        command.main(
            ["--kind", "votes", "--target", "local", "--session-code", "0942026"]
        )
        == expected
    )
    captured = capsys.readouterr()
    assert "source diagnostic" in captured.err
    assert json.loads(captured.out)["missing"][field] == 1


def test_votes_finding_names_each_disputed_roll_call(monkeypatch, capsys):
    """The health issue must name which roll calls need a person, not only how
    many, and never print the member name a reason ends with."""
    import json
    from scripts import refresh_legislative_records as command
    from alethical.pipeline.votes import BackfillStats

    monkeypatch.setattr(command, "database_url_for_target", lambda *_: "local")
    monkeypatch.setattr(command, "_validated_database_target", lambda *_: None)
    monkeypatch.setattr(command, "create_engine", lambda *_a, **_kw: Mock())
    rejected = [
        {
            "bill_key": "94-2026-SF4171",
            "action_number": 7,
            "reason": "official member name did not resolve: Jane Q. Senator",
        },
        {
            "bill_key": "94-2025s1-HF2",
            "action_number": 3,
            "reason": "official roll call did not match uniquely",
        },
    ]
    monkeypatch.setattr(
        command,
        "refresh_votes",
        lambda *_a, **_kw: {
            "missing": vars(BackfillStats()),
            "corrections": {
                "failed": [],
                "rejected": rejected,
                "updated": [],
                "unchanged": [],
            },
        },
    )
    assert (
        command.main(
            ["--kind", "votes", "--target", "local", "--session-code", "0942026"]
        )
        == 2
    )
    out = capsys.readouterr().out
    finding = json.loads(out)
    assert finding["corrections"]["rejected"] == 2  # the health count stays a count
    assert finding["stages"][0]["failed_checks"] == [
        "94-2026-SF4171 roll call 7: official member name did not resolve",
        "94-2025s1-HF2 roll call 3: official roll call did not match uniquely",
    ]
    assert [item["bill_key"] for item in finding["rejected_roll_calls"]] == [
        "94-2026-SF4171",
        "94-2025s1-HF2",
    ]
    assert "Senator" not in out
    assert finding["finding_key"]


def test_cfb_posts_and_notice_gets_share_the_same_host_budget():
    session = Mock()
    session.post.return_value = SimpleNamespace(
        status_code=429, headers={"Retry-After": "30"}
    )
    session.get.return_value = SimpleNamespace(status_code=200, headers={})
    limiter = Mock()
    source = RateLimitedSession(session, limiter)
    source.post(
        "https://cfb.mn.gov/rptViewer/data.php", data={"action": "grid"}, timeout=10
    )
    source.get("https://cfb.mn.gov/notices")
    assert [call.args[0] for call in limiter.wait.call_args_list] == [
        "https://cfb.mn.gov/rptViewer/data.php",
        "https://cfb.mn.gov/notices",
    ]
    limiter.defer.assert_called_once_with("https://cfb.mn.gov/rptViewer/data.php", 30)
    assert session.post.call_args.kwargs["allow_redirects"] is False


@pytest.mark.parametrize(
    "readings, text_changed, owed",
    [
        (["a", "t1", "a", "t1"], [], False),
        (["a", "t1", "b", "t1"], [], True),
        ([None, None, "a", "t1"], [], True),
        (["a", "t1", "a", "t1"], ["94-2025-HF1"], True),
    ],
    ids=["unchanged", "new-status", "new-bill", "new-text"],
)
def test_only_an_accepted_bill_change_owes_saved_page_clearing(
    monkeypatch, readings, text_changed, owed
):
    from unittest.mock import Mock

    from alethical.pipeline import legislative_refresh as refresh
    from alethical.pipeline import rag_ingest
    from alethical.pipeline.minnesota import BillSearchResult

    db = Mock()
    # Status-source hash and bill row time, read before and after the ingest.
    db.scalar.side_effect = readings
    order = []
    db.commit.side_effect = lambda: order.append("commit")
    context = Mock()
    context.__enter__ = Mock(return_value=db)
    context.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(refresh, "Session", lambda *_: context)
    monkeypatch.setattr(refresh, "rate_limited_source_session", lambda *a, **k: Mock())
    pipeline = Mock()
    pipeline.ingest_bills.return_value = {
        "bill_refresh_rejections": [],
        "text_changed_bill_keys": text_changed,
        "summary_changed_bill_keys": [],
        "bill_keys": ["94-2025-HF1"],
    }
    monkeypatch.setattr(refresh, "MinnesotaIngestionPipeline", lambda *a, **k: pipeline)
    monkeypatch.setattr(rag_ingest, "build_rag_rows_for_bill_keys", Mock())
    monkeypatch.setattr(
        refresh,
        "stage_source_clearing",
        lambda session, family: order.append(("stage", session is db, family)),
    )
    result = refresh.refresh_bills(
        Mock(),
        session_code="0942025",
        target="production",
        inventory=[
            BillSearchResult(
                chamber="House",
                file_type="HF",
                file_number=1,
                description="Bill",
                status_xml_uri="https://api.revisor.mn.gov/bills/v1/94/2025/0/HF/1/",
                latest_text_html_uri="",
                session_code="0942025",
            )
        ],
    )
    assert result["accepted"] == 1
    # The obligation commits in the same transaction as the bill facts.
    assert order == ([("stage", True, "legislative"), "commit"] if owed else ["commit"])


@pytest.mark.parametrize("bio_fails", [False, True], ids=["complete", "bio-fails"])
def test_roster_owes_clearing_before_its_first_and_after_its_last_commit(
    monkeypatch, bio_fails
):
    """Another job can drain a clear mid-run; later roster commits must still owe one."""
    from types import SimpleNamespace
    from unittest.mock import Mock

    from alethical.pipeline import (
        committee_memberships,
        legislator_bio_backfill,
        legislator_service,
        legislator_service_end,
        roster_pdf,
        roster_rollover,
    )
    from alethical.pipeline import legislative_refresh as refresh

    order = []
    context = Mock()
    context.__enter__ = Mock(return_value=Mock())
    context.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(refresh, "Session", lambda *_: context)
    monkeypatch.setattr(refresh, "rate_limited_source_session", lambda *a, **k: Mock())
    monkeypatch.setattr(roster_pdf, "fetch_roster_pdf_text", lambda **k: "pdf")
    monkeypatch.setattr(roster_pdf, "roster_biennium", lambda text: (2025, 2026))
    monkeypatch.setattr(roster_pdf, "parse_roster_pdf", lambda text: ["member"])
    monkeypatch.setattr(
        roster_rollover, "roster_session_transition", lambda *a, **k: (None, None)
    )
    monkeypatch.setattr(
        roster_rollover,
        "promote_roster_session",
        lambda *a: order.append("roster commit") or False,
    )
    pipeline = Mock()

    def remember(**kwargs):
        kwargs["profile_pages"]["url"] = "current profile"
        return {"members_ingested": 1}

    pipeline.ingest_roster.side_effect = remember
    pipeline.reconcile_current_members.return_value = SimpleNamespace(
        missing=[], pdf_total=1, deactivated=[]
    )
    monkeypatch.setattr(refresh, "MinnesotaIngestionPipeline", lambda *a, **k: pipeline)
    monkeypatch.setattr(
        committee_memberships, "backfill", lambda *a, **k: SimpleNamespace()
    )
    monkeypatch.setattr(legislator_service, "backfill", lambda *a, **k: {})

    def bio(*args, **kwargs):
        assert kwargs["profile_pages"] == {"url": "current profile"}
        order.append("bio commit")
        if bio_fails:
            raise RuntimeError("bio source unavailable")
        return SimpleNamespace()

    monkeypatch.setattr(legislator_bio_backfill, "backfill", bio)
    monkeypatch.setattr(
        legislator_service_end,
        "backfill",
        lambda *a, **k: (
            order.append("end date commit") or legislator_service_end.EndDateStats()
        ),
    )
    monkeypatch.setattr(
        refresh, "stage_source_clearing", lambda db, family: order.append(family)
    )
    result = refresh.refresh_roster(Mock(), session_code="0942025", target="production")
    # A failing step is reported by name, and the steps after it still run.
    assert bool(result["stage_errors"]) is bio_fails
    assert order == [
        "legislative",
        "roster commit",
        "bio commit",
        "end date commit",
        "legislative",
    ]


SPEAKER_PAGE = (
    '<h5 class="mt-0">Rep. Lisa Demuth <span>(R) District: 13A</span></h5>'
    "<p>Speaker of the House</p><h4>Biographical Information:</h4>"
)


@pytest.mark.parametrize(
    "pages, refused",
    [
        ([SPEAKER_PAGE] * 4, False),
        (
            [SPEAKER_PAGE]
            * (committee_memberships.MAX_PROFILES_WITHOUT_COMMITTEES + 1),
            True,
        ),
        (
            [
                SPEAKER_PAGE.replace(
                    "<p>", "<h4>Committee Assignments:</h4><ul></ul><p>"
                )
            ],
            True,
        ),
    ],
    ids=["speaker-lists-none", "too-many-without", "empty-committee-section"],
)
def test_only_a_complete_page_without_a_committee_section_lists_none(
    monkeypatch, pages, refused
):
    db = Mock()
    db.scalar.return_value = SimpleNamespace(id="session")
    chamber = SimpleNamespace(slug="house")
    rows = [
        (
            SimpleNamespace(id=f"member-{n}"),
            chamber,
            f"https://www.house.mn.gov/members/profile/{n}",
        )
        for n in range(len(pages))
    ]
    monkeypatch.setattr(
        committee_memberships, "current_legislator_rows", lambda *_: rows
    )
    served = iter(pages)
    monkeypatch.setattr(committee_memberships, "fetch_text", lambda *_: next(served))
    clear = Mock()
    monkeypatch.setattr(committee_memberships, "clear_current_memberships", clear)
    monkeypatch.setattr(committee_memberships, "refresh_committee_stats", Mock())
    if refused:
        with pytest.raises(RuntimeError, match="retaining all saved"):
            committee_memberships.backfill(db, dry_run=False, cleanup_orphans=False)
        clear.assert_not_called()
    else:
        stats = committee_memberships.backfill(db, dry_run=False, cleanup_orphans=False)
        assert stats.profiles_without_assignments == len(pages)
        clear.assert_called_once()


@pytest.mark.parametrize("bucket, expected", [("rejected", 2), ("failed", 1)])
def test_rejected_vote_correction_asks_for_review_and_failed_one_fails(
    monkeypatch, capsys, bucket, expected
):
    """A roll call whose names miss its own tally keeps the saved vote for review."""
    import json
    from scripts import refresh_legislative_records as command
    from alethical.pipeline.votes import BackfillStats

    monkeypatch.setattr(command, "database_url_for_target", lambda *_: "local")
    monkeypatch.setattr(command, "_validated_database_target", lambda *_: None)
    monkeypatch.setattr(command, "create_engine", lambda *_a, **_kw: Mock())
    corrections = {"failed": [], "rejected": [], "updated": [], "unchanged": []}
    corrections[bucket] = [
        {
            "bill_key": "94-2026-HF1",
            "action_number": 4,
            "reason": "affirmative member list does not equal the official tally",
        }
    ]
    monkeypatch.setattr(
        command,
        "refresh_votes",
        lambda *_a, **_kw: {
            "missing": vars(BackfillStats()),
            "corrections": corrections,
        },
    )
    assert (
        command.main(
            ["--kind", "votes", "--target", "local", "--session-code", "0942026"]
        )
        == expected
    )
    assert json.loads(capsys.readouterr().out)["corrections"][bucket] == 1


def test_roster_command_waits_without_failing_before_take_office(monkeypatch):
    from scripts import refresh_legislative_records as command

    monkeypatch.setattr(command, "database_url_for_target", lambda *_: "local")
    monkeypatch.setattr(command, "_validated_database_target", lambda *_: None)
    monkeypatch.setattr(command, "create_engine", lambda *_a, **_kw: Mock())
    monkeypatch.setattr(
        command,
        "refresh_roster",
        lambda *_a, **_kw: {"session_slug": "94-2025-regular", "waiting": "next PDF"},
    )
    assert (
        command.main(
            ["--kind", "roster", "--target", "local", "--session-code", "0942026"]
        )
        == 0
    )


@pytest.mark.parametrize("fetch_errors, expected_exit", [(0, 0), (1, 1)])
def test_roster_keeps_service_end_finding_without_failing_unresolved_dates(
    monkeypatch, capsys, fetch_errors, expected_exit
):
    import json
    from alethical.pipeline import record_refresh
    from scripts import refresh_legislative_records as command

    monkeypatch.setattr(command, "database_url_for_target", lambda *_: "local")
    monkeypatch.setattr(command, "_validated_database_target", lambda *_: None)
    monkeypatch.setattr(command, "create_engine", lambda *_a, **_kw: Mock())

    def collect(*_args, **_kwargs):
        print("collector diagnostics")
        return {
            "service_end": {
                "no_single_match": 2,
                "no_exact_end": 1,
                "not_yet_ended": 3,
                "fetch_errors": fetch_errors,
            },
            "committees": {"profiles_without_assignments": 6, "profiles_reused": 7},
        }

    monkeypatch.setattr(command, "refresh_roster", collect)
    job = record_refresh.jobs(datetime(2027, 1, 4, 6, tzinfo=UTC))["roster"]
    args = [value.format(target="local") for value in job.arguments[1:]]
    assert job.capture_json
    assert command.main(args) == expected_exit
    captured = capsys.readouterr()
    expected = {"service_end_no_single_match": 2, "service_end_no_exact_end": 1}
    if fetch_errors:
        expected["service_end_fetch_errors"] = fetch_errors
    assert json.loads(captured.out) == {
        "needs_review": expected,
        "profiles_reused": {"committees": 7},
    }
    assert "collector diagnostics" in captured.err


@pytest.mark.parametrize(
    "wrong", ["94-2025-HF1", "95-2027-SF1", "95-2027-HF2", "95-2027s1-HF1"]
)
@pytest.mark.parametrize("suffix", ["/", "", "?other=1"])
def test_listing_and_fetched_bill_must_agree_before_upsert(monkeypatch, wrong, suffix):
    from alethical.pipeline import minnesota as mn

    db = Mock()
    pipeline = mn.MinnesotaIngestionPipeline(db, sess=Mock())
    monkeypatch.setattr(pipeline, "start_run", Mock())
    monkeypatch.setattr(
        pipeline,
        "_fetch_bill_source",
        Mock(return_value=SimpleNamespace(canonical={"bill_key": wrong})),
    )
    upsert = Mock()
    monkeypatch.setattr(pipeline, "upsert_bill", upsert)
    target = mn.BillTarget(
        "House",
        "1",
        "0952027",
        "https://api.revisor.mn.gov/bills/v1/95/2027/0/HF/1" + suffix,
    )
    with pytest.raises(mn.MinnesotaIngestionError, match="identity"):
        pipeline._ingest_bill_target_result({}, target)
    db.scalar.assert_not_called()
    upsert.assert_not_called()


def test_only_validated_profiles_from_this_read_are_retained(monkeypatch):
    from alethical.pipeline import minnesota as mn

    pipeline = Mock()
    url = "https://www.house.mn.gov/members/profile/1"
    monkeypatch.setattr(
        mn, "parse_roster", lambda _: {"members": [{"profile_url": url}]}
    )
    fetch = Mock(
        side_effect=[
            "list",
            SPEAKER_PAGE,
            "list",
            "incomplete",
            "list",
            SPEAKER_PAGE + " " * 524288,
        ]
    )
    monkeypatch.setattr(mn, "fetch_text", fetch)

    def read(pages):
        mn.MinnesotaIngestionPipeline.ingest_roster(
            pipeline, session_code="0942026", profile_pages=pages
        )

    first = {}
    read(first)
    assert first == {url: SPEAKER_PAGE}
    second = {}
    with pytest.raises(mn.MinnesotaIngestionError, match="Incomplete member profile"):
        read(second)
    assert not second
    read(second)
    assert not second  # oversized page still parsed, but never retained
    assert fetch.call_count == 6
    assert pipeline.ingest_member_profile.call_count == 2


@pytest.mark.parametrize("case", ["match", "different_url", "incomplete"])
def test_roster_stages_reuse_exact_page_only_and_still_read_library(monkeypatch, case):
    from unittest.mock import MagicMock
    from alethical.pipeline import (
        legislative_refresh,
        legislator_bio_backfill as bio,
        legislator_service as service,
    )

    url = "https://www.house.mn.gov/members/profile/1"
    member = SimpleNamespace(
        id=1, full_name="Member", profile_url=url, current_chamber_type="house"
    )
    monkeypatch.setattr(legislative_refresh, "Session", MagicMock())
    monkeypatch.setattr(
        committee_memberships,
        "current_legislator_rows",
        lambda *_: [(member, SimpleNamespace(slug="house"), url)],
    )
    monkeypatch.setattr(committee_memberships, "clear_current_memberships", Mock())
    monkeypatch.setattr(committee_memberships, "refresh_committee_stats", Mock())
    monkeypatch.setattr(service, "_load_targets", Mock(return_value=[member]))
    monkeypatch.setattr(
        bio, "current_service_rows", Mock(return_value=[(member, member, "house")])
    )
    page = SPEAKER_PAGE + (
        "<ul><li><strong>Elected:</strong> 2020</li><li><strong>Term:</strong> 3rd</li>"
        "<li><strong>Occupation:</strong> Teacher</li></ul>"
        '<h4>Committee Assignments:</h4><ul><li><a href="?comm=10">Finance</a></li></ul>'
    )
    fetch = Mock(return_value=page)
    upsert = Mock(return_value=True)
    monkeypatch.setattr(committee_memberships, "upsert_assignment", upsert)
    monkeypatch.setattr(service, "_chamber_ids", Mock(return_value={"house": 1}))
    member.legislator_id = 1
    for mod in (committee_memberships, service, bio):
        monkeypatch.setattr(mod, "fetch_text", fetch)
    pages = {
        url + "0" if case == "different_url" else url: SPEAKER_PAGE
        if case == "incomplete"
        else page
    }
    stages = ["committees", "service", "bio"]
    result = legislative_refresh._run_roster_stages(Mock(), Mock(), stages, pages)
    assert result["stage_errors"] == {}
    upsert.assert_called_once()
    assert upsert.call_args.args[-1].name == "Finance"
    assert result["service"]["written"] == 1
    assert result["bio"]["elected_parsed"] == 1
    match = case == "match"
    assert [result[stage]["profiles_reused"] for stage in stages] == [int(match)] * 3
    assert (
        result["committees"]["profiles_fetched"]
        == result["bio"]["profiles_fetched"]
        == int(not match)
    )
    urls = [call.args[1] for call in fetch.call_args_list]
    assert urls[:-1] == ([] if match else [url] * 3)
    assert urls[-1] == bio.LRL_BIO_URL.format(leg_id="1")
