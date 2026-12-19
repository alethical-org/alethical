"""Manual collectors share the scheduled campaign writer lease."""

from contextlib import contextmanager
import importlib
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize("kind", ["notices", "statements"])
@pytest.mark.parametrize("busy", [None, "NoticeWriterBusy", "NoticeWriterLost"])
def test_busy_or_lost_notice_writer_defers_without_success(monkeypatch, kind, busy):
    """Collectors take their own short writer lock, not the long money lease."""
    from alethical.pipeline import notice_collection_lock

    module = importlib.import_module(f"scripts.collect_campaign_finance_{kind}")
    monkeypatch.setattr(
        "sys.argv", ["collector", "--database-url", "postgresql://unused"]
    )
    monkeypatch.setattr(
        module, "create_engine", lambda *a, **k: SimpleNamespace(dispose=lambda: 0)
    )
    stages = []

    def collect(*args, **kwargs):
        if busy:
            raise getattr(notice_collection_lock, busy)("writer unavailable")
        return 0

    monkeypatch.setattr(module, "_collect", collect)
    monkeypatch.setattr(module, "record_stage", lambda *a, **k: stages.append(a))
    assert module.main() == (76 if busy else 0)
    assert stages == ([(kind, "skipped")] if busy else [])


def test_future_notice_year_is_reviewed_instead_of_silent_success(monkeypatch):
    import io
    import json
    from types import SimpleNamespace
    from scripts import collect_campaign_finance_notices as command
    from alethical.pipeline.campaign_finance_notices import NoticeRunReport

    @contextmanager
    def session(engine):
        yield SimpleNamespace(execute=lambda *a: SimpleNamespace(scalar=lambda: True))

    report = NoticeRunReport(
        observed_years=[2028], source_page_sha256="source-hash", listed=1, new=1
    )
    monkeypatch.setattr(command, "Session", session)
    monkeypatch.setattr(command.filings, "http_session", lambda: None)
    monkeypatch.setattr(command, "DatabaseRequestLimiter", lambda engine: None)
    monkeypatch.setattr(
        command,
        "RateLimitedSession",
        lambda session, limiter: SimpleNamespace(close=lambda: 0),
    )
    monkeypatch.setattr(command, "raw_file_store_from_env", lambda: None)
    monkeypatch.setattr(command.notices, "collect_notices", lambda *a, **k: report)
    monkeypatch.setattr(command, "clear_and_note", lambda *a, **k: (False, "cleared"))
    monkeypatch.setattr(command, "record_stage", lambda *a, **k: None)
    output = io.StringIO()
    args = SimpleNamespace(
        dry_run=False, pdf_cache=None, refresh_existing=False, skip_ballot=True
    )
    assert command._collect(args, None, json_output=output) == 2
    result = json.loads(output.getvalue())
    assert result["status"] == "review"
    assert result["missing_notice_window_years"] == [2028]
    assert result["source_page_sha256"] == "source-hash"
    assert 2028 not in command.notices.NOTICE_WINDOWS


def test_new_calendar_does_not_reuse_old_ballot_file(monkeypatch):
    from scripts import collect_campaign_finance_notices as command
    from alethical.pipeline.campaign_finance_notices import NoticeRunReport

    monkeypatch.setitem(command.notices.NOTICE_WINDOWS, 2028, ())
    result = command.notice_finding(
        NoticeRunReport(observed_years=[2028]),
        now_year=2028,
        skip_ballot=False,
        failed=False,
    )
    assert result["status"] == "review"
    assert result["ballot_source_years_needing_review"] == [2028]
    assert result["missing_notice_window_years"] == []
    assert (
        command.notice_finding(
            NoticeRunReport(observed_years=[2028]),
            now_year=2028,
            skip_ballot=False,
            failed=True,
        )["status"]
        == "failed"
    )


@pytest.mark.parametrize(
    "not_served, failures, expected, status",
    [
        (["https://cfb.mn.gov/statement.pdf"], [], 2, "review"),
        (["https://cfb.mn.gov/statement.pdf"], ["catalogue unreadable"], 1, "failed"),
        ([], [], 0, "complete"),
    ],
    ids=["board-holds-no-file", "real-problem", "clean"],
)
def test_statement_pdfs_the_board_does_not_hold_ask_for_review(
    monkeypatch, capsys, not_served, failures, expected, status
):
    import json
    from scripts import collect_campaign_finance_statements as command

    @contextmanager
    def session(engine):
        yield SimpleNamespace(execute=lambda *a: SimpleNamespace(scalar=lambda: True))

    kind = command.schema.CampaignFinanceFilerKind.political_committee_or_fund
    reference = SimpleNamespace(
        filers=[SimpleNamespace(kind=kind, registration_number="20003")],
        statement_catalogues_current=lambda db: True,
    )
    report = SimpleNamespace(
        catalogues_read=1,
        listed=1,
        new=0,
        pdfs_fetched=1,
        notice_amendments=0,
        failures=failures,
        not_served=not_served,
        not_served_with_copy=int(bool(failures)),
    )
    monkeypatch.setattr(command, "Session", session)
    monkeypatch.setattr(command, "load_reference", lambda engine: reference)
    monkeypatch.setattr(command, "raw_file_store_from_env", lambda: None)
    monkeypatch.setattr(command, "DatabaseRequestLimiter", lambda engine: None)
    monkeypatch.setattr(command, "RateLimitedSession", lambda *a: None)
    monkeypatch.setattr(command.filings, "http_session", lambda: None)

    def scan(*args, **kwargs):
        assert kwargs["completion_check"]()
        return report

    monkeypatch.setattr(command.notices, "scan_catalogues_for_statements", scan)
    cleared = []

    def clear(*args, stored):
        cleared.append(stored)
        return False, "cleared"

    monkeypatch.setattr(command, "clear_and_note", clear)
    monkeypatch.setattr(command, "record_stage", lambda *a, **k: None)
    monkeypatch.setattr(
        command, "create_engine", lambda *a, **k: SimpleNamespace(dispose=lambda: 0)
    )
    monkeypatch.setattr(
        "sys.argv",
        [
            "collector",
            "--database-url",
            "postgresql://unused",
            "--kinds",
            "committees",
            "--json",
        ],
    )
    assert command.main() == expected
    assert cleared == [True]
    summary = json.loads(capsys.readouterr().out)
    assert summary["status"] == status
    assert summary["pdfs_not_served"] == len(not_served)
    assert summary["pdfs_not_served_with_copy"] == int(bool(failures))
    assert summary["pdfs_not_served_without_copy"] == len(not_served) - int(
        bool(failures)
    )


_PRIMARY = b"02270301;Brady Rouhoff;0227;State Representative District 20B;88;03;R"
_GENERAL = b"02270401;Steve Holm;0227;State Representative District 20B;88;04;DFL"


@pytest.fixture
def reviewed_pair(monkeypatch):
    import hashlib
    from scripts import collect_campaign_finance_notices as command

    pair = (_PRIMARY + b"\n" + _GENERAL, _GENERAL)
    monkeypatch.setattr(
        command,
        "REVIEWED_BALLOTS",
        {
            command.notices.BALLOT_SOURCE_YEAR: tuple(
                hashlib.sha256(x).hexdigest() for x in pair
            )
        },
    )
    return pair


@pytest.mark.parametrize(
    "damaged",
    [
        b"",
        b"<html>access check</html>",
        b"one;partial;row",
        _GENERAL[:-1],
        _GENERAL + b"\n" + _GENERAL,
    ],
)
def test_bad_ballot_never_becomes_evidence_of_absence(reviewed_pair, damaged):
    from scripts import collect_campaign_finance_notices as command

    def get(url, **kwargs):
        body = (
            reviewed_pair[0]
            if url == command.notices.PRIMARY_CANDIDATES_URL
            else damaged
        )
        return SimpleNamespace(content=body, status_code=200)

    primary, general, failures = command._ballot(SimpleNamespace(get=get))
    assert failures
    assert command.notices.GENERAL_CANDIDATES_URL in failures[0]
    assert not primary and not general


def test_ballot_pair_preserves_members_and_rejects_swaps(reviewed_pair, monkeypatch):
    from scripts import collect_campaign_finance_notices as command

    bodies = iter(
        [b"\xef\xbb\xbf" + _GENERAL + b"\r\n" + _PRIMARY + b"\r\n", _GENERAL, _GENERAL]
    )

    def get(url, *, timeout, allow_redirects):
        assert timeout == 15 and not allow_redirects
        return SimpleNamespace(content=next(bodies), status_code=200)

    http = SimpleNamespace(get=get)
    primary, general, failures = command._ballot(http)
    assert not failures
    assert sorted(x.name for x in primary) == ["Brady Rouhoff", "Steve Holm"]
    assert [x.name for x in general] == ["Steve Holm"]
    assert command._ballot(http)[2]
    monkeypatch.setattr(command.notices, "BALLOT_SOURCE_YEAR", 2098)
    assert command._ballot(http)[2] == ["ballot pair needs review"]


@pytest.mark.parametrize("status", [None, 200, 302, 503])
def test_failed_ballot_keeps_previous_windows_and_clears_saved_notice_pages(
    monkeypatch, status
):
    from scripts import collect_campaign_finance_notices as command
    from datetime import datetime, UTC
    from unittest.mock import MagicMock

    steps = []

    def collect(*args, **kwargs):
        steps.append("notices")
        return command.notices.NoticeRunReport(listed=1, new=1)

    def get(url, **kwargs):
        steps.append("ballot")
        if status is None:
            raise TimeoutError("private transport detail")
        return SimpleNamespace(content=b"<html>no file</html>", status_code=status)

    def clear(*args, stored):
        assert stored
        steps.append("clear")
        return False, "cleared"

    monkeypatch.setattr(
        command,
        "datetime",
        SimpleNamespace(now=lambda tz: datetime(2026, 12, 16, tzinfo=UTC)),
    )
    monkeypatch.setattr(command, "Session", MagicMock())
    monkeypatch.setattr(command, "DatabaseRequestLimiter", lambda engine: None)
    monkeypatch.setattr(
        command, "RateLimitedSession", lambda *args: SimpleNamespace(get=get)
    )
    monkeypatch.setattr(command, "raw_file_store_from_env", lambda: None)
    monkeypatch.setattr(command.notices, "collect_notices", collect)
    monkeypatch.setattr(
        command,
        "load_reference",
        lambda *a, **k: pytest.fail("must leave exclusions untouched"),
    )
    monkeypatch.setattr(command, "clear_and_note", clear)
    record = MagicMock()
    monkeypatch.setattr(command, "record_stage", record)
    args = SimpleNamespace(
        dry_run=False, pdf_cache=None, refresh_existing=False, skip_ballot=False
    )
    import io
    import json
    from scripts.report_source_refresh_health import packet

    output = io.StringIO()
    assert command._collect(args, None, json_output=output) == 1
    finding = json.loads(output.getvalue())
    body = packet(
        [
            dict(
                name="notices",
                source="https://cfb.mn.gov/",
                status="failed",
                finding=finding,
                overdue=False,
                running=False,
            )
        ]
    )[0]
    assert "1 of 1 listed notices held" in body and "ballot files" in body
    assert "private transport" not in body
    assert steps == ["notices", "ballot", "clear"]
    assert record.call_args.kwargs["failed_checks"] == ["ballot files"]
    assert "private transport detail" not in str(record.call_args)


@pytest.mark.parametrize(
    "failure,partial,clear_error,expected",
    [
        ("busy", False, False, 76),
        ("lost", False, False, 76),
        ("moved", False, False, 76),
        ("unavailable", False, False, 1),
        ("busy", True, False, 1),
        ("busy", False, True, 1),
        (None, True, False, 1),
        ("ballot-only", True, False, 1),
        ("dry", False, False, 0),
    ],
)
def test_saved_notice_clears_even_if_ballot_waits_or_a_pdf_failed(
    monkeypatch, failure, partial, clear_error, expected
):
    from datetime import datetime, UTC
    from unittest.mock import MagicMock
    from scripts import collect_campaign_finance_notices as command

    report = command.notices.NoticeRunReport(listed=2 if partial else 1, changed=1)
    if failure == "ballot-only":
        report.changed = 0
    if partial:
        report.fetch_failures.append("missing")
    ref = MagicMock()
    ref.still_current.return_value = failure != "moved"
    load = MagicMock(return_value=ref)
    if failure == "unavailable":
        load.side_effect = ValueError("no published payment reference")
    write = MagicMock(return_value=[])
    if failure in ("busy", "lost"):
        write.side_effect = (
            command.NoticeWriterBusy if failure == "busy" else command.NoticeWriterLost
        )
    clear = MagicMock(return_value=(clear_error, "result"))
    monkeypatch.setattr(
        command,
        "datetime",
        SimpleNamespace(now=lambda tz: datetime(2026, 12, 16, tzinfo=UTC)),
    )
    monkeypatch.setattr(command, "Session", MagicMock())
    monkeypatch.setattr(command, "DatabaseRequestLimiter", MagicMock())
    monkeypatch.setattr(command, "RateLimitedSession", MagicMock())
    monkeypatch.setattr(command, "raw_file_store_from_env", MagicMock())
    monkeypatch.setattr(command.notices, "collect_notices", lambda *a, **k: report)
    monkeypatch.setattr(command, "_ballot", lambda http: ([], [], []))
    monkeypatch.setattr(command, "load_reference", load)
    monkeypatch.setattr(command.notices, "record_window_exclusions", write)
    monkeypatch.setattr(command, "clear_and_note", clear)
    monkeypatch.setattr(command, "record_stage", MagicMock())
    args = SimpleNamespace(
        dry_run=failure == "dry",
        pdf_cache=None,
        refresh_existing=False,
        skip_ballot=False,
    )
    assert command._collect(args, None) == expected
    clear.assert_called_once_with(
        command.when_notices_or_statements_are_stored(), stored=failure != "dry"
    )
    if failure in ("moved", "unavailable"):
        write.assert_not_called()
