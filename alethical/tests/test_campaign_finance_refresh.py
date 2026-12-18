"""The daily campaign-money refresh's plan, lease and bookkeeping (D3, #2344).

The loaders themselves are tested in their own files; here they are stand-ins that
answer the way a real run does, so what is proven is the order and the memory: what
runs when, what is recorded only after success, what is retried, what is never handed
to a loader, and what the summary says is live.
"""

from __future__ import annotations

import importlib.util
import inspect
import json
import subprocess
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Optional

import pytest
from sqlalchemy import text

from alethical.db.session import get_engine, get_session_factory
from alethical.pipeline import campaign_finance, campaign_finance_filings
from alethical.pipeline import campaign_finance_refresh as refresh
from alethical.pipeline.campaign_finance_recheck import CheckOutcome, RecheckReport
from alethical.pipeline.cache_purge import (
    A_FILINGS_RELEASE,
    A_MONEY_CHECK_VERDICT_SET,
    A_MONEY_DOWNLOAD_RELEASE,
    ClearingResult,
)

NOW = datetime(2026, 9, 24, 15, 30, tzinfo=UTC)

GRID = {
    "cols": ["RegisteredEntityID", "RegisteredEntityFullName", "TerminationDate"],
    "data": {
        "11880": [["11880", "Marty, John Senate Committee", None]],
        "20008": [["20008", "Republican Party of Minnesota", None]],
    },
}


def test_the_content_hash_ignores_row_order_and_notices_a_changed_row() -> None:
    reordered = {
        "cols": GRID["cols"],
        "data": {key: GRID["data"][key] for key in reversed(list(GRID["data"]))},
    }
    assert refresh.stable_hash(GRID) == refresh.stable_hash(reordered)
    changed = {
        "cols": GRID["cols"],
        "data": {
            **GRID["data"],
            "20008": [
                ["20008", "Republican Party of Minnesota", "2026-09-01 00:00:00.000"]
            ],
        },
    }
    assert refresh.stable_hash(changed) != refresh.stable_hash(GRID)


@dataclass
class FakeResponse:
    status_code: int = 200
    body: Any = None
    raw: Optional[str] = None

    def json(self) -> Any:
        if self.raw is not None:
            return json.loads(self.raw)
        return self.body


def test_a_failed_or_wrong_shaped_list_is_a_reading_error_never_a_change(
    monkeypatch,
) -> None:
    """(a) HTTP failure, non-JSON and the wrong shape all read as 'could not read'."""
    assert refresh.grid_shape_error(GRID) is None
    assert refresh.grid_shape_error([]) == (
        "not a grid: got list where an object was expected"
    )
    assert refresh.grid_shape_error(False) == (
        "not a grid: got bool where an object was expected"
    )
    assert refresh.grid_shape_error({"data": {}}) == "not a grid: no 'cols' list"
    assert refresh.grid_shape_error({"cols": []}) == "not a grid: no 'data' rows"

    answers = {
        "all-registered-candidates": FakeResponse(200, GRID),
        "all-registered-ptus": FakeResponse(500),
        "all-registered-pcfs": FakeResponse(200, raw="<html>maintenance</html>"),
        "candidate-reports": FakeResponse(200, []),
        "ptu-reports": FakeResponse(200, False),
        "pcf-reports": FakeResponse(200, {"cols": GRID["cols"], "data": []}),
    }
    monkeypatch.setattr(
        refresh.filings,
        "post_form",
        lambda http, url, form: answers[form["data[action]"]],
    )
    readings = {reading.action: reading for reading in refresh.read_lists(object())}
    good = readings["all-registered-candidates"]
    assert good.error is None and good.content_hash == refresh.stable_hash(GRID)
    assert good.rows == 2
    assert readings["all-registered-ptus"].error == "answered HTTP 500"
    assert readings["all-registered-pcfs"].error.startswith("not JSON")
    assert readings["candidate-reports"].error.startswith("not a grid: got list")
    assert readings["ptu-reports"].error.startswith("not a grid: got bool")
    # An empty grid in the right shape is content (0 rows), not a failure to read.
    assert readings["pcf-reports"].error is None and readings["pcf-reports"].rows == 0
    for action in ("all-registered-ptus", "all-registered-pcfs", "candidate-reports"):
        assert readings[action].content_hash is None, action


# The Board's own answer to ``action=grid_info`` on 15 December 2026, byte for byte,
# while its 3 current-report views were broken (``docs/operations``: money Feb 2 notes).
BOARD_VIEW_BROKEN = (
    b"Problem with View_DW_DYN_CandidateReportFilers in campaign_finance_data"
)


@dataclass
class BodyResponse:
    """A response carrying raw bytes, as ``filings.post_form`` returns them."""

    status_code: int = 200
    body: bytes = b""

    def json(self) -> Any:
        try:
            return json.loads(self.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None


class ColumnQuestion:
    """The column question's session: 1 ``post`` per list, recorded with its limit."""

    def __init__(self, answers):
        self.answers = answers
        self.asked: list[tuple[str, Any]] = []

    def post(self, url, data, timeout):
        self.asked.append((data["data[action]"], timeout))
        answer = self.answers[data["data[action]"]]
        if isinstance(answer, Exception):
            raise answer
        return answer


@dataclass
class ContentResponse:
    status_code: int = 200
    content: bytes = b""


def test_a_list_the_board_says_is_broken_is_named_and_its_rows_are_not_asked(
    monkeypatch, capsys
) -> None:
    """The real 15 December 2026 failure: a broken view answers grid_info in plain text."""
    rows_asked: list[str] = []
    info_ok = ContentResponse(200, json.dumps({"cols": {"A": "a"}}).encode())
    question = ColumnQuestion(
        {
            "all-registered-candidates": info_ok,
            "all-registered-ptus": requests_timeout(),
            "all-registered-pcfs": ContentResponse(500),
            "candidate-reports": ContentResponse(200, BOARD_VIEW_BROKEN),
            "ptu-reports": ContentResponse(
                200,
                b"Problem with view_DW_DYN_PTUReportFilers in campaign_finance_data",
            ),
            # An empty answer to both questions: unreadable, not the Board's breakage.
            "pcf-reports": ContentResponse(200, b""),
        }
    )
    rows = {
        "all-registered-candidates": BodyResponse(200, json.dumps(GRID).encode()),
        "all-registered-ptus": BodyResponse(200, json.dumps(GRID).encode()),
        "all-registered-pcfs": BodyResponse(200, json.dumps(GRID).encode()),
        "pcf-reports": BodyResponse(200, b""),
    }

    def post_form(http, url, form):
        rows_asked.append(form["data[action]"])
        return rows[form["data[action]"]]

    monkeypatch.setattr(refresh.filings, "post_form", post_form)
    readings = {r.action: r for r in refresh.read_lists(question)}

    broken = readings["candidate-reports"]
    assert broken.board_broken and broken.content_hash is None
    # Our words in the reading (it reaches the alert issue); the Board's in the log.
    assert broken.error == "the Board says the database view behind this list is broken"
    assert "View_DW_DYN_CandidateReportFilers" in capsys.readouterr().err
    assert readings["ptu-reports"].board_broken
    # A broken view's rows are never asked for: they cost up to 3 minutes of retries.
    assert "candidate-reports" not in rows_asked and "ptu-reports" not in rows_asked
    # 1 column question per list, each with the short limit, never retried.
    assert sorted(a for a, _ in question.asked) == sorted(refresh.LIST_ACTIONS)
    assert {t for _, t in question.asked} == {
        refresh.BOARD_VIEW_QUESTION_TIMEOUT_SECONDS
    }
    # A timed-out or failed column question adds no failure: rows asked as before.
    assert readings["all-registered-ptus"].error is None
    assert readings["all-registered-pcfs"].error is None
    empty = readings["pcf-reports"]
    assert empty.error and not empty.board_broken and empty.content_hash is None


def requests_timeout():
    import requests

    return requests.Timeout("read timed out after 10 seconds")


@pytest.mark.parametrize(
    ("columns", "data"),
    [
        (["Name"], {"11880": [["Name"]]}),
        (GRID["cols"], {"11880": [["11880", {}, None]]}),
        (GRID["cols"], {"11880": [["11880", True, None]]}),
        (GRID["cols"], {"11880": None}),
        (GRID["cols"], {"11880": [None]}),
        (GRID["cols"], {"11880": []}),
        (GRID["cols"], {"11880": [["11880", "Name"]]}),
        (GRID["cols"], [["11880", "Name", None, "extra"]]),
        (GRID["cols"], {"11880": [["20008", "Name", None]]}),
        (["id", "id"], [["1", "2"]]),
        (["id", {}], [["1", "2"]]),
        (["id"], ["1"]),
        (GRID["cols"], []),
    ],
)
def test_broken_register_cannot_trigger_refresh_or_block_remaining_lists(
    monkeypatch, columns, data
):
    def post(http, url, form):
        if form["data[action]"] == "all-registered-candidates":
            return FakeResponse(200, {"cols": columns, "data": data})
        return FakeResponse(200, GRID)

    monkeypatch.setattr(refresh.filings, "post_form", post)
    bad, *others = refresh.read_lists(object())
    assert bad.error and bad.content_hash is None and bad.rows is None
    assert len(others) == 5 and all(
        r.content_hash == refresh.stable_hash(GRID) for r in others
    )


def test_a_renamed_column_reads_as_a_changed_list_not_as_an_unreadable_one() -> None:
    """A changed column starts a full checked refresh rather than hiding as a failure."""
    renamed = {**GRID, "cols": ["RegisteredEntityID", "FullName", "TerminationDate"]}
    assert refresh.grid_shape_error(renamed) is None
    assert refresh.stable_hash(renamed) != refresh.stable_hash(GRID)


def _readings(**hashes: str) -> list[refresh.ListReading]:
    return [
        refresh.ListReading(action, hashes.get(action, "same"), 2)
        for action in refresh.LIST_ACTIONS
    ]


def test_the_totals_refresh_is_due_on_a_changed_list_weekly_and_before_any_first_run() -> (
    None
):
    handled = {action: "same" for action in refresh.LIST_ACTIONS}
    recent = NOW - timedelta(days=1)

    quiet = refresh.plan_totals_refresh(_readings(), handled, recent, now=NOW)
    assert not quiet.totals_due and quiet.reasons == []

    changed = refresh.plan_totals_refresh(
        _readings(**{"pcf-reports": "new"}), handled, recent, now=NOW
    )
    assert changed.totals_due and changed.changed_lists == ["pcf-reports"]

    weekly = refresh.plan_totals_refresh(
        _readings(), handled, NOW - timedelta(days=7), now=NOW
    )
    assert weekly.totals_due and "weekly regardless" in weekly.reasons[0]

    first = refresh.plan_totals_refresh(_readings(), {}, None, now=NOW)
    assert first.totals_due
    assert len(first.changed_lists) == len(refresh.LIST_ACTIONS)

    forced = refresh.plan_totals_refresh(
        _readings(), handled, recent, now=NOW, force=True
    )
    assert forced.totals_due and "asked for" in forced.reasons[0]


def test_an_unreadable_list_is_named_and_is_neither_a_change_nor_a_no_change() -> None:
    handled = {action: "same" for action in refresh.LIST_ACTIONS}
    readings = _readings()
    readings[3] = refresh.ListReading(
        "candidate-reports", None, None, "answered HTTP 500"
    )
    plan = refresh.plan_totals_refresh(
        readings, handled, NOW - timedelta(hours=6), now=NOW
    )
    assert not plan.totals_due
    assert plan.unreadable_lists == ["candidate-reports: answered HTTP 500"]
    # Due for another reason, the totals still refresh; the unread list stays named.
    weekly = refresh.plan_totals_refresh(
        readings, handled, NOW - timedelta(days=8), now=NOW
    )
    assert weekly.totals_due and weekly.unreadable_lists == plan.unreadable_lists


def _live(payments: str, filings: str, *, at: datetime) -> refresh.LiveVersions:
    return refresh.LiveVersions(
        payments_release_id=payments,
        payments_fetched_at=at,
        payments_published_at=at,
        filings_snapshot_id=filings,
        filings_fetched_at=at,
    )


def test_a_pending_recheck_is_owed_while_its_generation_or_a_newer_one_is_live() -> (
    None
):
    """(d) The marker names the generation it is owed for."""
    marker = _live("release-1", "snapshot-1", at=NOW).as_marker()
    assert refresh.recheck_still_owed(marker, _live("release-1", "snapshot-1", at=NOW))
    newer = _live("release-2", "snapshot-1", at=NOW + timedelta(days=1))
    assert refresh.recheck_still_owed(marker, newer)
    older = _live("release-0", "snapshot-1", at=NOW - timedelta(days=1))
    assert not refresh.recheck_still_owed(marker, older)
    assert not refresh.recheck_still_owed(marker, refresh.LiveVersions())


# --- Telling a person -------------------------------------------------------------


class FakeGh:
    """Records every gh command and answers the way the CLI would."""

    def __init__(self, existing_issue: str = "") -> None:
        self.existing_issue = existing_issue
        self.commands: list[list[str]] = []

    def __call__(self, command, **kwargs) -> subprocess.CompletedProcess:
        self.commands.append(list(command))
        assert kwargs.get("capture_output") and kwargs.get("text")
        if command[:3] == ["gh", "issue", "list"]:
            return subprocess.CompletedProcess(command, 0, self.existing_issue, "")
        if command[:3] == ["gh", "issue", "create"]:
            return subprocess.CompletedProcess(
                command,
                0,
                "https://github.com/alethical-org/alethical/issues/9999\n",
                "",
            )
        return subprocess.CompletedProcess(command, 0, "", "")


def test_the_alert_issue_is_created_once_then_commented_and_never_on_a_dry_run() -> (
    None
):
    summary = "campaign-money refresh, 3.0 minutes\n  FAILED, so this run is incomplete"
    run_url = "https://github.com/alethical-org/alethical/actions/runs/1"
    quiet: list[str] = []

    gh = FakeGh()
    done = refresh.file_refresh_alert(summary, run_url, runner=gh, log=quiet.append)
    assert done and "9999" in done
    assert [command[:3] for command in gh.commands] == [
        ["gh", "issue", "list"],
        ["gh", "issue", "create"],
    ]
    listing = gh.commands[0]
    assert listing[listing.index("--search") + 1] == (
        f"{refresh.REFRESH_ALERT_TITLE} in:title"
    )
    create = gh.commands[1]
    assert create[create.index("--title") + 1] == f"🚨 {refresh.REFRESH_ALERT_TITLE}"
    assert create[create.index("--label") + 1] == "backend"
    body = create[create.index("--body") + 1]
    assert body.startswith("Net: ")
    assert summary in body and run_url in body
    # The body quotes the summary and asserts nothing about what is live itself.
    assert "previous set is still live" not in body

    gh = FakeGh(existing_issue="2350\n")
    done = refresh.file_refresh_alert(summary, run_url, runner=gh, log=quiet.append)
    assert done == "commented on existing alert issue #2350"
    assert [command[:4] for command in gh.commands] == [
        ["gh", "issue", "list", "--state"],
        ["gh", "issue", "comment", "2350"],
    ]
    comment = gh.commands[1]
    assert summary in comment[comment.index("--body") + 1]

    gh = FakeGh()
    assert (
        refresh.file_refresh_alert(
            summary, run_url, dry_run=True, runner=gh, log=quiet.append
        )
        is None
    )
    assert gh.commands == []
    assert any("dry run" in line for line in quiet)

    # gh missing or failing is reported, never raised.
    def missing(command, **kwargs):
        raise FileNotFoundError("gh")

    assert (
        refresh.file_refresh_alert(summary, None, runner=missing, log=quiet.append)
        is None
    )


def test_the_run_url_comes_from_the_variables_actions_sets() -> None:
    assert refresh.github_run_url({}) is None
    assert (
        refresh.github_run_url(
            {
                "GITHUB_SERVER_URL": "https://github.com",
                "GITHUB_REPOSITORY": "alethical-org/alethical",
                "GITHUB_RUN_ID": "77",
            }
        )
        == "https://github.com/alethical-org/alethical/actions/runs/77"
    )


# --- Against a real database ----------------------------------------------------


def _clear(session) -> None:
    session.rollback()
    session.execute(text("DELETE FROM cf_refresh_state"))
    session.commit()


@pytest.fixture()
def db(seed_database: None):
    session = get_session_factory()()
    _clear(session)
    try:
        yield session
    finally:
        _clear(session)
        session.close()


def test_two_acquirers_get_one_lease_and_it_is_released_for_the_next(db) -> None:
    """(g) The lease is a row taken in 1 statement, not an advisory lock."""
    engine = get_engine()
    with refresh.hold_full_run_lease(engine, purpose="run A") as first:
        assert first.held and bool(first)
        holder = refresh.full_run_lease_holder(db)
        assert holder["owner"] == first.owner and holder["purpose"] == "run A"
        with refresh.hold_full_run_lease(engine, purpose="run B") as second:
            assert not second.held and not bool(second)
            assert "run A" in second.refusal()
        # A non-holder leaving releases nothing.
        assert refresh.full_run_lease_holder(db)["owner"] == first.owner
    assert refresh.full_run_lease_holder(db) is None
    # A session works as the bind too, and the lease is free again.
    with refresh.hold_full_run_lease(db, purpose="run C") as third:
        assert third.held


def test_a_crashed_holder_is_reusable_after_expiry_and_only_its_owner_releases(
    db,
) -> None:
    """(g) Expiry, renewal, release by a non-owner, and the publish gate."""
    t0 = datetime.now(UTC)
    crashed = refresh.FullRunLease(db=db, purpose="a run that died", owner="crashed")
    assert crashed.acquire(now=t0)
    # Never released. An hour later it still holds; 4 hours later it does not.
    later = refresh.FullRunLease(db=db, purpose="the next run", owner="next")
    assert not later.acquire(now=t0 + timedelta(hours=1))
    assert later.acquire(now=t0 + refresh.FULL_RUN_LEASE_TTL)
    row = refresh.full_run_lease_holder(db)
    assert row["owner"] == "next" and row["purpose"] == "the next run"

    # The dead run's release is a no-op: the row still belongs to `next`.
    assert crashed.release() is False
    assert refresh.full_run_lease_holder(db)["owner"] == "next"

    # The publish gate: the run that lost its lease refuses; the holder renews.
    refused = crashed.refusal(
        now=t0 + refresh.FULL_RUN_LEASE_TTL + timedelta(minutes=5)
    )
    assert refused is not None and "held by next" in refused
    assert "does not publish" in refused
    acquired_at = refresh.full_run_lease_holder(db)["acquired_at"]
    assert later.refusal(now=t0 + timedelta(hours=5)) is None
    renewed = refresh.full_run_lease_holder(db)
    assert renewed["acquired_at"] == acquired_at
    assert datetime.fromisoformat(renewed["expires_at"]) == (
        t0 + timedelta(hours=5) + refresh.FULL_RUN_LEASE_TTL
    )

    assert later.release() is True
    assert refresh.full_run_lease_holder(db) is None


def test_the_process_wide_hold_refuses_in_plain_words_when_another_run_holds_it(
    db,
) -> None:
    """(c) What the 2 hand-run loader scripts call at the top of their work."""
    engine = get_engine()
    said: list[str] = []
    with refresh.hold_full_run_lease(
        engine, purpose="the daily campaign-money refresh"
    ):
        assert not refresh.hold_full_run_lease_until_exit(
            engine, purpose="a hand-run campaign-money payments load", log=said.append
        )
    assert "the daily campaign-money refresh" in said[0]
    assert "does nothing" in said[0]
    assert refresh.hold_full_run_lease_until_exit(
        engine, purpose="a hand-run campaign-money payments load", log=said.append
    )
    assert refresh.full_run_lease_holder(db)["purpose"] == (
        "a hand-run campaign-money payments load"
    )
    # What the interpreter's exit would do, done here so the next test starts clean.
    refresh._PROCESS_LEASES.close()
    assert refresh.full_run_lease_holder(db) is None


@dataclass
class FakeTotals:
    blocked: list = field(default_factory=list)
    published: bool = False
    unchanged: bool = False


@dataclass
class FakePayments:
    requires_recheck: bool = True
    refusal: str | None = None
    published: bool = False
    no_change: bool = False


@dataclass
class Check:
    name: str
    detail: str


class Board:
    def __init__(self, payloads: dict[str, object]) -> None:
        self.payloads = payloads

    def readings(self) -> list[refresh.ListReading]:
        return [
            refresh.ListReading(
                action, refresh.stable_hash(self.payloads.get(action, GRID)), 2
            )
            for action in refresh.LIST_ACTIONS
        ]


class FakeLive:
    """What the database says is live: a generation the fake loaders move forward."""

    def __init__(self, current: Optional[refresh.LiveVersions] = None) -> None:
        self.current = current or refresh.LiveVersions()
        self.generation = 0

    def __call__(self, db) -> refresh.LiveVersions:
        return self.current

    def publish_payments(self) -> None:
        self.generation += 1
        at = NOW + timedelta(minutes=self.generation)
        self.current = refresh.LiveVersions(
            payments_release_id=f"release-{self.generation}",
            payments_fetched_at=at,
            payments_published_at=at,
            filings_snapshot_id=self.current.filings_snapshot_id,
            filings_fetched_at=self.current.filings_fetched_at,
        )

    def publish_totals(self) -> None:
        self.generation += 1
        at = NOW + timedelta(minutes=self.generation)
        self.current = refresh.LiveVersions(
            payments_release_id=self.current.payments_release_id,
            payments_fetched_at=self.current.payments_fetched_at,
            payments_published_at=self.current.payments_published_at,
            filings_snapshot_id=f"snapshot-{self.generation}",
            filings_fetched_at=at,
        )


def _run(
    db,
    *,
    totals,
    payments,
    recheck=None,
    clear=None,
    live: Optional[FakeLive] = None,
    **kwargs,
):
    calls: dict[str, list] = {"totals": [], "payments": [], "recheck": [], "clear": []}
    live = live or FakeLive()

    def load_totals(session, **options):
        calls["totals"].append(options)
        refused = options["before_publish"]()
        if refused:
            return FakeTotals(blocked=[Check("caller_allows_publish", refused)])
        if totals.published:
            live.publish_totals()
        return totals

    def load_payments(session, **options):
        calls["payments"].append(options)
        refused = options["before_publish"]()
        if refused:
            return FakePayments(refusal=f"not published: {refused}")
        if payments.published and not options["dry_run"]:
            live.publish_payments()
        return payments

    def do_recheck(session, **options):
        calls["recheck"].append(options)
        return recheck or RecheckReport(
            years=refresh.recheck_years(),
            outcomes=[
                CheckOutcome(name="money in", verdicts=1),
                CheckOutcome(name="money out", verdicts=1),
            ],
        )

    def do_clear(clearing, *, published, log=print):
        calls["clear"].append(clearing.event)
        return False if clear is None else clear(clearing)

    report = refresh.refresh_campaign_money(
        db,
        http=object(),
        load_totals=load_totals,
        load_payments=load_payments,
        recheck=do_recheck,
        clear=do_clear,
        read_live=live,
        now=NOW,
        log=lambda message: None,
        **kwargs,
    )
    return report, calls


def _handled(db, board: Board, *, last_full_days_ago: int = 1) -> None:
    """Yesterday's successful run, remembered: every list handled, totals fresh."""
    for reading in board.readings():
        refresh.state_set(db, f"list:{reading.action}", reading.content_hash)
    refresh.state_set(
        db,
        refresh.LAST_FULL_REFRESH_KEY,
        (NOW - timedelta(days=last_full_days_ago)).isoformat(),
    )


def test_a_first_run_refreshes_every_supported_year_and_records_the_lists_only_on_success(
    db, monkeypatch
) -> None:
    """(f) No marker means fetch the totals once; the hashes land only after that."""
    board = Board({})
    monkeypatch.setattr(refresh, "read_lists", lambda http, base_url: board.readings())
    # The first scheduled run finds nothing from the one-off hand runs, and is handed
    # nothing: no list hash and no full-refresh time.
    assert all(
        refresh.state_get(db, f"list:{action}") is None
        for action in refresh.LIST_ACTIONS
    )
    assert refresh.state_get(db, refresh.LAST_FULL_REFRESH_KEY) is None

    quarantined = FakeTotals(
        blocked=[Check("filer_count_within_band", "1 against 1,611")]
    )
    report, calls = _run(db, totals=quarantined, payments=FakePayments(no_change=True))
    assert not report.ok
    assert "totals refresh quarantined" in report.failures[0]
    assert "no full totals refresh has been recorded" in report.plan.reasons
    assert calls["totals"][0]["years"] == refresh.supported_years(NOW.date())
    # Nothing handled: the totals were fetched but did not succeed, so the same lists
    # are compared again tomorrow and the weekly rule fires again.
    assert all(
        refresh.state_get(db, f"list:{action}") is None
        for action in refresh.LIST_ACTIONS
    )
    assert refresh.state_get(db, refresh.LAST_FULL_REFRESH_KEY) is None
    # The payments half still ran.
    assert len(calls["payments"]) == 1

    report, calls = _run(
        db, totals=FakeTotals(published=True), payments=FakePayments(no_change=True)
    )
    assert report.ok, report.summary()
    # Recorded only now, after the totals refresh succeeded, and all 6 at once.
    assert all(
        refresh.state_get(db, f"list:{action}") == refresh.stable_hash(GRID)
        for action in refresh.LIST_ACTIONS
    )
    assert refresh.state_get(db, refresh.LAST_FULL_REFRESH_KEY) == NOW.isoformat()
    # Publish, clear, re-check, clear again; and nothing left pending.
    assert calls["clear"] == [A_FILINGS_RELEASE, A_MONEY_CHECK_VERDICT_SET]
    assert len(calls["recheck"]) == 1
    assert refresh.state_get(db, refresh.RECHECK_PENDING_KEY) is None
    assert refresh.state_get(db, refresh.CLEARING_PENDING_KEY) is None

    # And the day after, with everything handled, nothing is fetched.
    report, calls = _run(db, totals=FakeTotals(), payments=FakePayments(no_change=True))
    assert report.ok and calls["totals"] == []


def test_an_unchanged_day_is_a_no_op(db, monkeypatch) -> None:
    board = Board({})
    monkeypatch.setattr(refresh, "read_lists", lambda http, base_url: board.readings())
    _handled(db, board)

    report, calls = _run(db, totals=FakeTotals(), payments=FakePayments(no_change=True))
    assert report.ok
    assert calls["totals"] == []
    assert len(calls["payments"]) == 1
    assert calls["recheck"] == [] and calls["clear"] == []
    assert not report.plan.totals_due


def test_a_board_catch_up_fetches_totals_and_only_an_earlier_one_is_settled(
    db, monkeypatch
) -> None:
    """The lists stopped changing, but the Board's summary caught up: fetch the totals."""
    board = Board({})
    monkeypatch.setattr(refresh, "read_lists", lambda http, base_url: board.readings())
    _handled(db, board)
    seen_before = {
        "detected_at": (NOW - timedelta(hours=1)).isoformat(),
        "filer_years": ["18272:2026"],
    }
    refresh.state_set(db, refresh.TOTALS_CATCH_UP_KEY, seen_before)

    report, calls = _run(
        db, totals=FakeTotals(published=True), payments=FakePayments(no_change=True)
    )
    assert report.ok, report.summary()
    assert len(calls["totals"]) == 1
    assert "Board's summary now covers a later period" in report.plan.reasons[0]
    assert refresh.state_get(db, refresh.TOTALS_CATCH_UP_KEY) is None

    # A catch-up first seen after the run started may concern figures the run missed.
    seen_after = {
        "detected_at": (NOW + timedelta(minutes=5)).isoformat(),
        "filer_years": ["18272:2026"],
    }
    refresh.state_set(db, refresh.TOTALS_CATCH_UP_KEY, seen_after)
    report, calls = _run(
        db, totals=FakeTotals(published=True), payments=FakePayments(no_change=True)
    )
    assert report.ok and len(calls["totals"]) == 1
    assert refresh.state_get(db, refresh.TOTALS_CATCH_UP_KEY) == seen_after

    # A quarantined totals run settles nothing.
    report, calls = _run(
        db,
        totals=FakeTotals(blocked=[Check("filer_count_within_band", "1 against 2")]),
        payments=FakePayments(no_change=True),
    )
    assert not report.ok
    assert refresh.state_get(db, refresh.TOTALS_CATCH_UP_KEY) == seen_after
    refresh.state_delete(db, refresh.TOTALS_CATCH_UP_KEY)


def test_a_changed_report_list_triggers_the_totals_and_a_payments_publish_rechecks(
    db, monkeypatch
) -> None:
    board = Board({})
    monkeypatch.setattr(refresh, "read_lists", lambda http, base_url: board.readings())
    _handled(db, board)
    board.payloads["pcf-reports"] = {
        **GRID,
        "data": {**GRID["data"], "41412": [["41412", "Restore Sanity", None]]},
    }

    report, calls = _run(
        db, totals=FakeTotals(unchanged=True), payments=FakePayments(published=True)
    )
    assert report.ok, report.summary()
    assert report.plan.changed_lists == ["pcf-reports"]
    assert len(calls["totals"]) == 1
    assert refresh.state_get(db, "list:pcf-reports") == refresh.stable_hash(
        board.payloads["pcf-reports"]
    )
    assert calls["clear"] == [A_MONEY_DOWNLOAD_RELEASE, A_MONEY_CHECK_VERDICT_SET]
    assert len(calls["recheck"]) == 1


def test_report_outage_refreshes_totals_daily_without_accepting_missing_lists(
    db, monkeypatch
):
    board = Board({})
    _handled(db, board)
    readings = board.readings()
    for index in (3, 4, 5):
        readings[index] = refresh.ListReading(
            readings[index].action, None, None, "down"
        )
    monkeypatch.setattr(refresh, "read_lists", lambda http, base_url: readings)
    before = refresh.state_get(db, "list:ptu-reports")
    report, calls = _run(
        db, totals=FakeTotals(unchanged=True), payments=FakePayments(no_change=True)
    )
    assert not report.ok
    assert len(calls["totals"]) == 1
    assert report.plan.changed_lists == []
    assert "daily" in report.plan.reasons[0]
    assert refresh.state_get(db, "list:ptu-reports") == before
    assert refresh.state_get(db, refresh.LAST_FULL_REFRESH_KEY) == NOW.isoformat()
    assert report.daily_retry_only
    repeat, calls = _run(db, totals=FakeTotals(), payments=FakePayments(no_change=True))
    assert not calls["totals"]
    assert not repeat.ok and not repeat.daily_retry_only

    _handled(db, board)
    failed, _ = _run(
        db,
        totals=FakeTotals(blocked=[Check("rows", "missing")]),
        payments=FakePayments(no_change=True),
    )
    assert not failed.daily_retry_only
    assert refresh.state_get(db, refresh.LAST_FULL_REFRESH_KEY) != NOW.isoformat()
    failed, _ = _run(
        db,
        totals=FakeTotals(unchanged=True),
        payments=FakePayments(refusal="quarantined"),
    )
    assert not failed.daily_retry_only


def test_failed_directory_alone_does_not_trigger_extra_totals():
    readings = _readings()
    readings[0] = refresh.ListReading(readings[0].action, None, None, "down")
    handled = {action: "same" for action in refresh.LIST_ACTIONS}
    assert not refresh.plan_totals_refresh(
        readings, handled, NOW - timedelta(days=1), now=NOW
    ).totals_due


def test_an_unreadable_list_makes_the_run_incomplete_and_is_never_recorded(
    db, monkeypatch
) -> None:
    """(a) The run fails as incomplete; the payments half still runs."""
    board = Board({})
    _handled(db, board, last_full_days_ago=0)
    readings = board.readings()
    readings[3] = refresh.ListReading(
        "candidate-reports", None, None, "not a grid: got list"
    )
    monkeypatch.setattr(refresh, "read_lists", lambda http, base_url: readings)
    before = refresh.state_get(db, "list:candidate-reports")

    report, calls = _run(db, totals=FakeTotals(), payments=FakePayments(published=True))
    assert not report.ok
    assert report.failures[0].startswith("incomplete: 1 of 6 lists could not be read")
    assert "candidate-reports: not a grid: got list" in report.failures[0]
    # Not a change, so no 54-minute totals fetch on a broken route.
    assert calls["totals"] == []
    # Independent safe work still ran and published.
    assert len(calls["payments"]) == 1 and report.published_payments
    assert calls["clear"][0] == A_MONEY_DOWNLOAD_RELEASE
    # The unread list is not recorded as processed.
    assert refresh.state_get(db, "list:candidate-reports") == before
    assert "not read (not a grid: got list)" in report.summary()
    assert "whether the totals moved is unknown" in report.summary()

    # Due for another reason (the weekly rule), the totals refresh, the 5 readable
    # lists are recorded, and the unread one still is not.
    _clear(db)
    _handled(db, board, last_full_days_ago=8)
    refresh.state_set(db, "list:candidate-reports", "an-older-hash")
    report, calls = _run(
        db, totals=FakeTotals(published=True), payments=FakePayments(no_change=True)
    )
    assert not report.ok and report.failures[0].startswith("incomplete")
    assert len(calls["totals"]) == 1
    assert refresh.state_get(db, "list:pcf-reports") == refresh.stable_hash(GRID)
    assert refresh.state_get(db, "list:candidate-reports") == "an-older-hash"
    assert refresh.state_get(db, refresh.LAST_FULL_REFRESH_KEY) == NOW.isoformat()


def test_an_unfinished_recheck_is_retried_first_on_the_next_run(
    db, monkeypatch
) -> None:
    board = Board({})
    monkeypatch.setattr(refresh, "read_lists", lambda http, base_url: board.readings())
    _handled(db, board)
    live = FakeLive()

    broken = RecheckReport(
        years=refresh.recheck_years(),
        outcomes=[
            CheckOutcome(
                name="money in", error="the report-document store is unreachable"
            ),
            CheckOutcome(
                name="money out", error="the report-document store is unreachable"
            ),
        ],
    )
    report, calls = _run(
        db,
        totals=FakeTotals(),
        payments=FakePayments(published=True),
        recheck=broken,
        live=live,
    )
    assert not report.ok
    assert "retried on the next run" in report.failures[0]
    marker = refresh.state_get(db, refresh.RECHECK_PENDING_KEY)
    assert marker["after"] == A_MONEY_DOWNLOAD_RELEASE
    # (d) The marker names the generation it is owed for.
    assert marker["payments_release_id"] == "release-1"
    # Cleared once after the publish; not again, because the verdicts never landed.
    assert calls["clear"] == [A_MONEY_DOWNLOAD_RELEASE]

    report, calls = _run(
        db, totals=FakeTotals(), payments=FakePayments(no_change=True), live=live
    )
    assert report.ok, report.summary()
    # The retry ran before the lists were read, and cleared once its verdicts were live.
    assert len(calls["recheck"]) == 1
    assert calls["clear"] == [A_MONEY_CHECK_VERDICT_SET]
    assert refresh.state_get(db, refresh.RECHECK_PENDING_KEY) is None
    assert refresh.state_get(db, refresh.CLEARING_PENDING_KEY) is None


def test_a_failed_recheck_is_attempted_once_per_run_and_only_for_live_data(
    db, monkeypatch
) -> None:
    """(d) One attempt per invocation, tied to the generation it is owed for."""
    board = Board({})
    monkeypatch.setattr(refresh, "read_lists", lambda http, base_url: board.readings())
    _handled(db, board)
    live = FakeLive()
    live.publish_payments()  # release-1 is live, and its re-check never finished
    refresh.state_set(
        db,
        refresh.RECHECK_PENDING_KEY,
        {
            "recorded_at": NOW.isoformat(),
            "after": A_MONEY_DOWNLOAD_RELEASE,
            **live.current.as_marker(),
        },
    )
    broken = RecheckReport(
        years=(2026,),
        outcomes=[CheckOutcome(name="money in", error="store unreachable")],
    )
    # The retry fails, then this run publishes release-2. No second attempt.
    report, calls = _run(
        db,
        totals=FakeTotals(),
        payments=FakePayments(published=True),
        recheck=broken,
        live=live,
    )
    assert not report.ok
    assert len(calls["recheck"]) == 1
    marker = refresh.state_get(db, refresh.RECHECK_PENDING_KEY)
    assert marker["payments_release_id"] == "release-2"
    assert sum("re-check did not finish" in failure for failure in report.failures) == 1

    # Tomorrow, release-2 is still live: the re-check runs.
    report, calls = _run(
        db, totals=FakeTotals(), payments=FakePayments(no_change=True), live=live
    )
    assert report.ok and len(calls["recheck"]) == 1
    assert refresh.state_get(db, refresh.RECHECK_PENDING_KEY) is None

    # A marker owed for a generation that is no longer live, with nothing newer
    # published (a rollback), is dropped and said so, not re-checked.
    stale = FakeLive(
        _live("release-9", "snapshot-9", at=NOW + timedelta(days=3))
    ).current.as_marker()
    refresh.state_set(
        db,
        refresh.RECHECK_PENDING_KEY,
        {"recorded_at": NOW.isoformat(), "after": A_MONEY_DOWNLOAD_RELEASE, **stale},
    )
    report, calls = _run(
        db, totals=FakeTotals(), payments=FakePayments(no_change=True), live=live
    )
    assert report.ok and calls["recheck"] == []
    assert refresh.state_get(db, refresh.RECHECK_PENDING_KEY) is None
    assert any("re-check marker dropped" in line for line in report.lines)


def test_a_failed_final_clearing_is_retried_first_next_run_without_the_rechecks(
    db, monkeypatch
) -> None:
    """(b) clearing_pending outlives recheck_pending until the clearing succeeds."""
    board = Board({})
    monkeypatch.setattr(refresh, "read_lists", lambda http, base_url: board.readings())
    _handled(db, board)
    live = FakeLive()

    report, calls = _run(
        db,
        totals=FakeTotals(),
        payments=FakePayments(published=True),
        clear=lambda clearing: clearing.event == A_MONEY_CHECK_VERDICT_SET,
        live=live,
    )
    assert not report.ok
    assert calls["clear"] == [A_MONEY_DOWNLOAD_RELEASE, A_MONEY_CHECK_VERDICT_SET]
    assert len(calls["recheck"]) == 1
    # The re-checks finished, so their marker is gone; the clearing they owe is not.
    assert refresh.state_get(db, refresh.RECHECK_PENDING_KEY) is None
    assert refresh.state_get(db, refresh.CLEARING_PENDING_KEY)["events"] == [
        A_MONEY_CHECK_VERDICT_SET
    ]
    assert any("retried first on the next run" in one for one in report.failures)

    report, calls = _run(
        db, totals=FakeTotals(), payments=FakePayments(no_change=True), live=live
    )
    assert report.ok, report.summary()
    # Cleared first, and the 72-minute re-checks were not repeated.
    assert calls["clear"] == [A_MONEY_CHECK_VERDICT_SET]
    assert calls["recheck"] == []
    assert refresh.state_get(db, refresh.CLEARING_PENDING_KEY) is None
    assert any("cleared the saved pages owed after" in line for line in report.lines)


def test_a_failed_clearing_is_a_failure_that_never_undoes_the_publish(
    db, monkeypatch
) -> None:
    board = Board({})
    monkeypatch.setattr(refresh, "read_lists", lambda http, base_url: board.readings())
    report, calls = _run(
        db,
        totals=FakeTotals(published=True),
        payments=FakePayments(no_change=True),
        clear=lambda clearing: True,
    )
    assert not report.ok
    assert any("clearing saved pages failed" in failure for failure in report.failures)
    # The lists were still recorded: the publish succeeded and is live.
    assert refresh.state_get(db, refresh.LAST_FULL_REFRESH_KEY) == NOW.isoformat()
    # Both clearings are still owed, in order, and only a success removes them.
    assert refresh.state_get(db, refresh.CLEARING_PENDING_KEY)["events"] == [
        A_FILINGS_RELEASE,
        A_MONEY_CHECK_VERDICT_SET,
    ]


def test_a_dry_run_reads_the_lists_and_writes_no_state(db, monkeypatch) -> None:
    board = Board({})
    monkeypatch.setattr(refresh, "read_lists", lambda http, base_url: board.readings())
    refresh.state_set(
        db,
        refresh.RECHECK_PENDING_KEY,
        {"recorded_at": NOW.isoformat(), "after": A_MONEY_DOWNLOAD_RELEASE},
    )
    report, calls = _run(db, totals=FakeTotals(), payments=FakePayments(), dry_run=True)
    assert report.ok
    assert report.plan.totals_due  # a first run
    assert calls["totals"] == []
    assert calls["payments"][0]["dry_run"] is True
    # No retry either: a re-check writes verdicts.
    assert calls["recheck"] == [] and calls["clear"] == []
    assert refresh.state_get(db, "list:pcf-reports") is None
    assert refresh.state_get(db, refresh.RECHECK_PENDING_KEY) is not None
    assert refresh.full_run_lease_holder(db) is None
    assert "would run for 2022, 2023, 2024, 2025, 2026" in report.summary()


def test_the_refresh_never_hands_a_loader_a_publish_hash_or_any_waiver(
    db, monkeypatch
) -> None:
    board = Board({})
    monkeypatch.setattr(refresh, "read_lists", lambda http, base_url: board.readings())
    report, calls = _run(
        db, totals=FakeTotals(published=True), payments=FakePayments(published=True)
    )
    assert report.ok, report.summary()
    assert len(calls["totals"]) == 1 and len(calls["payments"]) == 1
    assert set(calls["totals"][0]) == {"years", "store", "log", "before_publish"}
    assert set(calls["payments"][0]) == {"dry_run", "store", "log", "before_publish"}
    for options in (*calls["totals"], *calls["payments"]):
        for waiver in ("publish_hash", "publish_hashes", "operator_approved"):
            assert waiver not in options
    # And in the loaders' real signatures those names exist, so the assertion is
    # about a real waiver and not a misspelling.
    assert (
        "publish_hashes"
        in inspect.signature(campaign_finance.load_campaign_finance).parameters
    )
    assert (
        "publish_hash"
        in inspect.signature(
            campaign_finance_filings.load_campaign_finance_filings
        ).parameters
    )
    for loader in (
        campaign_finance.load_campaign_finance,
        campaign_finance_filings.load_campaign_finance_filings,
    ):
        assert "before_publish" in inspect.signature(loader).parameters


def test_a_lease_taken_by_another_run_stops_every_publish(db, monkeypatch) -> None:
    """(g) Fail closed: the gate is asked right before each publish."""
    board = Board({})
    monkeypatch.setattr(refresh, "read_lists", lambda http, base_url: board.readings())
    t0 = datetime.now(UTC)
    ours = refresh.FullRunLease(db=db, purpose="the daily campaign-money refresh")
    assert ours.acquire(now=t0)
    # Hours pass, the lease expires, and a hand-run load takes it.
    thief = refresh.FullRunLease(db=db, purpose="a hand-run campaign-money totals load")
    assert thief.acquire(now=t0 + refresh.FULL_RUN_LEASE_TTL + timedelta(minutes=1))

    report, calls = _run(
        db,
        totals=FakeTotals(published=True),
        payments=FakePayments(published=True),
        lease=ours,
    )
    assert not report.ok
    assert len(calls["totals"]) == 1 and len(calls["payments"]) == 1
    assert not report.published_totals and not report.published_payments
    assert calls["clear"] == [] and calls["recheck"] == []
    assert any(
        "totals refresh quarantined: caller_allows_publish" in one
        for one in report.failures
    )
    assert any(
        "payments refresh quarantined: not published" in one for one in report.failures
    )
    assert all(
        "a hand-run campaign-money totals load" in one for one in report.failures
    )
    # Nothing recorded as handled, so tomorrow compares the same lists again.
    assert refresh.state_get(db, refresh.LAST_FULL_REFRESH_KEY) is None
    assert thief.release()


def test_the_summary_states_what_is_live_and_whether_this_run_published_it(
    db, monkeypatch
) -> None:
    """(e) No line ever says 'the previous set is still live' on its own authority."""
    board = Board({})
    monkeypatch.setattr(refresh, "read_lists", lambda http, base_url: board.readings())
    live = FakeLive(_live("release-old", "snapshot-old", at=NOW - timedelta(days=9)))

    # The totals publish, then the final clearing fails: the summary still says the
    # new snapshot is live and that this run published it.
    report, calls = _run(
        db,
        totals=FakeTotals(published=True),
        payments=FakePayments(no_change=True),
        clear=lambda clearing: clearing.event == A_MONEY_CHECK_VERDICT_SET,
        live=live,
    )
    assert not report.ok
    summary = report.summary()
    assert "live at the end of this run:" in summary
    assert (
        "payments release: release-old, fetched 2026-09-15, live before this run started"
        in summary
    )
    assert (
        "totals and register snapshot: snapshot-1, fetched 2026-09-24, published by this run"
        in summary
    )
    assert (
        "FAILED, so this run is incomplete (what is live is stated above):" in summary
    )
    assert "previous set is still live" not in summary

    # And on the empty test database, read for real: nothing is live, and it says so.
    assert refresh.live_versions(db) == refresh.LiveVersions()
    report, calls = _run(db, totals=FakeTotals(), payments=FakePayments(no_change=True))
    assert "payments release: nothing is live" in report.summary()
    assert "totals and register snapshot: nothing is live" in report.summary()


# --- The hand-run totals command -------------------------------------------------
# Its sibling, scripts/load_campaign_finance.py, is driven the same way in
# test_campaign_finance_recheck.py, which already owned a harness for it.


@dataclass
class FakeFilingsRun:
    published: bool = False
    blocked: list = field(default_factory=list)

    def summary(self) -> str:
        return "  (a totals run)"


class FakeSession:
    def __enter__(self):
        return "session"

    def __exit__(self, *args):
        return False


def test_the_hand_run_totals_load_takes_the_lease_first_and_refuses_when_it_is_held(
    monkeypatch,
) -> None:
    """(c) scripts/load_campaign_finance_filings.py, before any network or database work."""
    path = (
        Path(__file__).resolve().parents[2]
        / "scripts"
        / "load_campaign_finance_filings.py"
    )
    spec = importlib.util.spec_from_file_location(
        "load_campaign_finance_filings_script", path
    )
    assert spec is not None and spec.loader is not None
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)

    events: list[str] = []
    held = {"value": False}

    def fake_hold(engine, *, purpose, **kwargs):
        events.append(f"lease: {purpose}")
        return held["value"]

    def fake_load(*args, **kwargs):
        events.append("load")
        return FakeFilingsRun()

    monkeypatch.setattr(script, "create_engine", lambda *a, **k: "engine")
    monkeypatch.setattr(script, "Session", lambda engine: FakeSession())
    monkeypatch.setattr(
        script, "normalize_database_url", lambda url: "postgresql://fake"
    )
    monkeypatch.setattr(
        script, "database_url_for_target", lambda target: "postgresql://fake"
    )
    monkeypatch.setattr(script, "load_campaign_finance_filings", fake_load)
    monkeypatch.setattr(
        script,
        "finish_manual_publication",
        lambda *a, **k: refresh.RefreshReport(
            started_at=NOW, dry_run=k.get("dry_run", False)
        ),
    )
    monkeypatch.setattr(script, "hold_full_run_lease_until_exit", fake_hold)

    monkeypatch.setattr("sys.argv", ["load_campaign_finance_filings.py"])
    assert script.main() == 1
    # Refused before the load ran, so nothing was fetched or written.
    assert events == ["lease: a hand-run campaign-money totals load"]

    held["value"] = True
    events.clear()
    assert script.main() == 0
    assert events == ["lease: a hand-run campaign-money totals load", "load"]

    # A dry run writes nothing, the lease included.
    events.clear()
    held["value"] = False
    monkeypatch.setattr("sys.argv", ["load_campaign_finance_filings.py", "--dry-run"])
    assert script.main() == 0
    assert events == ["load"]


def test_lease_outlasts_workflow_timeout():
    from pathlib import Path
    import re

    workflow = Path(".github/workflows/campaign-money-refresh.yml").read_text()
    timeout = int(re.search(r"timeout-minutes: (\d+)", workflow).group(1))
    assert refresh.FULL_RUN_LEASE_TTL > timedelta(minutes=timeout)


def test_manual_totals_then_unchanged_payments_finish_owed_work_once(db):
    live = FakeLive()
    live.publish_payments()
    live.publish_totals()
    clears, checks = [], []

    def clear(clearing, **kwargs):
        clears.append(clearing.event)
        return False

    def recheck(db, **kwargs):
        checks.append(live.current)
        return RecheckReport(
            years=(2022, 2023, 2024, 2025, 2026),
            outcomes=[
                CheckOutcome(name="money in", verdicts=1),
                CheckOutcome(name="money out", verdicts=1),
            ],
        )

    totals = refresh.finish_manual_publication(
        db,
        refresh.when_a_filings_release_lands(),
        published=True,
        run_rechecks=False,
        read_live=live,
        clear=clear,
        recheck=recheck,
    )
    assert totals.ok and not checks
    assert (
        refresh.state_get(db, refresh.RECHECK_PENDING_KEY)["filings_snapshot_id"]
        == live.current.filings_snapshot_id
    )
    unchanged = refresh.finish_manual_publication(
        db,
        refresh.when_a_money_download_release_lands(),
        published=False,
        read_live=live,
        clear=clear,
        recheck=recheck,
    )
    assert unchanged.ok and len(checks) == 1
    assert refresh.state_get(db, refresh.RECHECK_PENDING_KEY) is None
    assert refresh.state_get(db, refresh.CLEARING_PENDING_KEY) is None
    refresh.finish_manual_publication(
        db,
        refresh.when_a_money_download_release_lands(),
        published=False,
        read_live=live,
        clear=clear,
        recheck=recheck,
    )
    assert len(checks) == 1


def test_interrupted_manual_clear_retains_both_obligations_before_network(db):
    live = FakeLive()
    live.publish_payments()
    live.publish_totals()

    def interrupted(clearing, **kwargs):
        assert refresh.state_get(db, refresh.RECHECK_PENDING_KEY)
        assert refresh.state_get(db, refresh.CLEARING_PENDING_KEY)
        raise RuntimeError("network interrupted")

    with pytest.raises(RuntimeError, match="network interrupted"):
        refresh.finish_manual_publication(
            db,
            refresh.when_a_filings_release_lands(),
            published=True,
            run_rechecks=False,
            read_live=live,
            clear=interrupted,
        )
    db.rollback()
    assert refresh.state_get(db, refresh.RECHECK_PENDING_KEY)
    assert refresh.state_get(db, refresh.CLEARING_PENDING_KEY)


def test_dry_manual_followup_never_reads_or_writes_production():
    result = refresh.finish_manual_publication(
        None,
        refresh.when_a_filings_release_lands(),
        published=True,
        dry_run=True,
    )
    assert result.ok and not result.recheck_attempted


def test_manual_restore_cannot_claim_to_be_a_dry_run(monkeypatch):
    from scripts import load_campaign_finance_filings as script

    monkeypatch.setattr(
        "sys.argv",
        [
            "load",
            "--restore-filer-years",
            "12345/2026",
            "--decision",
            "test",
            "--dry-run",
        ],
    )
    monkeypatch.setattr(
        script,
        "create_engine",
        lambda *a, **k: pytest.fail("must refuse before a database connection"),
    )
    with pytest.raises(SystemExit) as error:
        script.main()
    assert error.value.code == 2


def test_subset_year_success_keeps_full_generation_pending(db):
    live = FakeLive()
    live.publish_payments()
    refresh.stage_publication_followups(
        db, refresh.when_a_money_download_release_lands(), read_live=live
    )
    db.commit()
    pending = refresh.state_get(db, refresh.RECHECK_PENDING_KEY)
    partial = refresh.finish_manual_publication(
        db,
        refresh.when_a_money_download_release_lands(),
        published=False,
        read_live=live,
        clear=lambda *a, **k: False,
        recheck=lambda *a, **k: RecheckReport(
            years=(2025,),
            outcomes=[
                CheckOutcome(name="money in", verdicts=1),
                CheckOutcome(name="money out", verdicts=1),
            ],
        ),
    )
    assert not partial.ok
    assert "2022" in partial.failures[0]
    assert refresh.state_get(db, refresh.RECHECK_PENDING_KEY) == pending
    complete = refresh.finish_manual_publication(
        db,
        refresh.when_a_money_download_release_lands(),
        published=False,
        read_live=live,
        clear=lambda *a, **k: False,
        recheck=lambda *a, **k: RecheckReport(
            years=refresh.recheck_years(),
            outcomes=[
                CheckOutcome(name="money in", verdicts=1),
                CheckOutcome(name="money out", verdicts=1),
            ],
        ),
    )
    assert complete.ok
    assert refresh.state_get(db, refresh.RECHECK_PENDING_KEY) is None


# --- Clearing-only recovery ------------------------------------------------------


def test_clearing_only_keeps_failed_unknown_and_unrelated_obligations(db) -> None:
    events = [A_FILINGS_RELEASE, A_MONEY_DOWNLOAD_RELEASE, "unknown-event"]
    refresh.state_set(db, refresh.CLEARING_PENDING_KEY, {"events": events})
    recheck = {"filings_snapshot_id": "current", "required_years": [2023, 2026]}
    refresh.state_set(db, refresh.RECHECK_PENDING_KEY, recheck)
    lease = refresh.FullRunLease(db=db, purpose="test clearing recovery")
    assert lease.acquire()
    calls = []

    def clear(clearing):
        calls.append(clearing.event)
        return ClearingResult(
            clearing, armed=True, ok=clearing.event == A_FILINGS_RELEASE, detail="test"
        )

    report = refresh.retry_pending_campaign_clearing(db, lease=lease, clear=clear)
    assert not report.ok
    assert calls == [A_FILINGS_RELEASE, A_MONEY_DOWNLOAD_RELEASE]
    assert set(refresh.state_get(db, refresh.CLEARING_PENDING_KEY)["events"]) == {
        A_MONEY_DOWNLOAD_RELEASE,
        "unknown-event",
    }
    assert refresh.state_get(db, refresh.RECHECK_PENDING_KEY) == recheck
    assert report.totals is None and report.payments is None and report.recheck is None
    assert (
        not report.readings
        and not report.published_totals
        and not report.published_payments
    )
    assert any("unknown-event" in failure for failure in report.failures)


@pytest.mark.parametrize("armed,ok", [(True, True), (True, False), (False, True)])
def test_clearing_only_removes_marker_only_after_an_armed_success(
    db, armed, ok
) -> None:
    refresh.state_set(db, refresh.CLEARING_PENDING_KEY, {"events": [A_FILINGS_RELEASE]})
    lease = refresh.FullRunLease(db=db, purpose="test clearing recovery")
    assert lease.acquire()
    report = refresh.retry_pending_campaign_clearing(
        db,
        lease=lease,
        clear=lambda clearing: ClearingResult(
            clearing, armed=armed, ok=ok, detail="test"
        ),
    )
    succeeded = armed and ok
    assert report.ok == succeeded
    assert (refresh.state_get(db, refresh.CLEARING_PENDING_KEY) is None) == succeeded


def test_clearing_only_dry_run_never_clears_or_writes_and_no_op_never_calls_cloudflare(
    db,
):
    marker = {"recorded_at": NOW.isoformat(), "events": [A_FILINGS_RELEASE]}
    refresh.state_set(db, refresh.CLEARING_PENDING_KEY, marker)

    def unexpected(*args, **kwargs):
        raise AssertionError("no clearing should be attempted")

    report = refresh.retry_pending_campaign_clearing(db, dry_run=True, clear=unexpected)
    assert report.ok and report.dry_run
    assert refresh.state_get(db, refresh.CLEARING_PENDING_KEY) == marker
    assert refresh.state_get(db, refresh.FULL_RUN_LEASE_KEY) is None
    assert "would retry" in report.summary()
    refresh.state_delete(db, refresh.CLEARING_PENDING_KEY)
    lease = refresh.FullRunLease(db=db, purpose="test clearing recovery")
    assert lease.acquire()
    report = refresh.retry_pending_campaign_clearing(db, lease=lease, clear=unexpected)
    assert report.ok
    assert "no saved-page clearing is pending" in report.summary()


def test_clearing_only_requires_a_current_lease_before_changing_pending_work(db):
    marker = {"events": [A_FILINGS_RELEASE]}
    refresh.state_set(db, refresh.CLEARING_PENDING_KEY, marker)
    lease = refresh.FullRunLease(db=db, purpose="test clearing recovery")
    started = datetime.now(UTC)
    assert lease.acquire(now=started)
    other = refresh.FullRunLease(db=db, purpose="another run")
    assert other.acquire(
        now=started + refresh.FULL_RUN_LEASE_TTL + timedelta(minutes=1)
    )

    def unexpected(*args, **kwargs):
        raise AssertionError("a lost lease must not clear pages")

    for owner in (None, lease):
        report = refresh.retry_pending_campaign_clearing(
            db, lease=owner, clear=unexpected
        )
        assert not report.ok
        assert refresh.state_get(db, refresh.CLEARING_PENDING_KEY) == marker


def _refresh_script():
    path = (
        Path(__file__).resolve().parents[2] / "scripts" / "refresh_campaign_finance.py"
    )
    spec = importlib.util.spec_from_file_location(
        "refresh_campaign_finance_script", path
    )
    assert spec is not None and spec.loader is not None
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script


@pytest.mark.parametrize("conflict", ["--force-totals", "--prove-alerting"])
def test_clearing_only_cli_rejects_other_actions_before_connecting(
    monkeypatch, conflict
):
    script = _refresh_script()

    def unexpected(*args, **kwargs):
        raise AssertionError("invalid options must not open a database")

    monkeypatch.setattr(script, "create_engine", unexpected)
    monkeypatch.setattr("sys.argv", ["refresh", "--clear-pending-only", conflict])
    with pytest.raises(SystemExit) as error:
        script.main()
    assert error.value.code == 2


@pytest.mark.parametrize(
    "arguments, scheduled_env, expected, status",
    [
        (["--collect-only"], False, 76, "pending"),
        (["--recheck-limit", "10"], False, 76, "pending"),
        ([], True, 76, "pending"),
        ([], False, 0, "skipped"),
    ],
    ids=["collect-only", "bounded-checks", "scheduled-job", "legacy-daily"],
)
def test_busy_lease_keeps_scheduled_money_turns_due(
    monkeypatch, arguments, scheduled_env, expected, status
):
    """A blocked scheduled turn must not record success and push collection a day."""
    script = _refresh_script()
    stages = []

    @contextmanager
    def busy(*args, **kwargs):
        yield type("Lease", (), {"held": False})()

    def unexpected(*args, **kwargs):
        raise AssertionError("a turn without the lease must not collect")

    if scheduled_env:
        monkeypatch.setenv("ALETHICAL_REFRESH_JOB_NAME", "campaign-money")
    else:
        monkeypatch.delenv("ALETHICAL_REFRESH_JOB_NAME", raising=False)
    monkeypatch.setattr(script, "create_engine", lambda *a, **k: "engine")
    monkeypatch.setattr(script, "Session", lambda engine: FakeSession())
    monkeypatch.setattr(
        script, "database_url_for_target", lambda target: "postgresql://fake"
    )
    monkeypatch.setattr(script, "normalize_database_url", lambda url: url)
    monkeypatch.setattr(script, "hold_full_run_lease", busy)
    monkeypatch.setattr(script, "refresh_campaign_money", unexpected)
    monkeypatch.setattr(
        script,
        "record_stage",
        lambda stage, outcome, **kw: stages.append((stage, outcome)),
    )
    monkeypatch.setattr("sys.argv", ["refresh", *arguments])
    assert script.main() == expected
    assert ("refresh", status) in stages


@pytest.mark.parametrize("busy,dry_run", [(False, False), (True, False), (True, True)])
def test_clearing_only_cli_isolated_action_and_busy_lease_failure(
    monkeypatch, busy, dry_run
):
    script = _refresh_script()
    calls = []
    stages = []

    @contextmanager
    def hold(*args, **kwargs):
        calls.append("lease")
        yield type("Lease", (), {"held": not busy})()

    def unexpected(*args, **kwargs):
        raise AssertionError(
            "clearing-only must never run collection or its stage summary"
        )

    def retry(db, **kwargs):
        calls.append("clearing")
        assert kwargs["dry_run"] == dry_run
        assert (kwargs["lease"] is None) == dry_run
        return refresh.RefreshReport(started_at=NOW, dry_run=dry_run)

    monkeypatch.setattr(script, "create_engine", lambda *a, **k: "engine")
    monkeypatch.setattr(script, "Session", lambda engine: FakeSession())
    monkeypatch.setattr(
        script, "database_url_for_target", lambda target: "postgresql://fake"
    )
    monkeypatch.setattr(script, "normalize_database_url", lambda url: url)
    monkeypatch.setattr(script, "hold_full_run_lease", hold)
    monkeypatch.setattr(script, "refresh_campaign_money", unexpected)
    monkeypatch.setattr(script, "record_refresh_report", unexpected)
    monkeypatch.setattr(script, "retry_pending_campaign_clearing", retry)
    monkeypatch.setattr(
        script,
        "record_stage",
        lambda stage, status, **kw: stages.append((stage, status)),
    )
    monkeypatch.setattr(
        "sys.argv",
        ["refresh", "--clear-pending-only"] + (["--dry-run"] if dry_run else []),
    )
    assert script.main() == (1 if busy and not dry_run else 0)
    if busy and not dry_run:
        assert calls == ["lease"]
        assert stages == [("clearing saved pages", "failed")]
    else:
        assert calls == (["clearing"] if dry_run else ["lease", "clearing"])
        assert all(
            (stage, "skipped") in stages
            for stage in ("lists", "totals", "payments", "rechecks")
        )


def test_the_quick_read_asks_each_list_once_with_a_limit_and_never_retries(
    monkeypatch,
) -> None:
    """15 Dec 2026: the committee-report column question stalled past 30 seconds."""
    import requests

    calls: list[tuple[str, str, Any]] = []

    class Http:
        def post(self, url, data, timeout):
            calls.append((data["data[action]"], data["action"], timeout))
            if data["data[action]"] == "pcf-reports":
                raise requests.Timeout("stalled")
            if data["action"] == "grid_info":
                return ContentResponse(200, b'{"cols": {}}')
            return requests_response(json.dumps(GRID).encode())

    monkeypatch.setattr(
        refresh.filings,
        "post_form",
        lambda *a: pytest.fail("the quick read never uses the retrying post_form"),
    )
    readings = {r.action: r for r in refresh.read_lists(Http(), "https://x.test", 20)}
    assert readings["pcf-reports"].error.startswith("not reachable")
    assert not readings["pcf-reports"].board_broken
    assert readings["candidate-reports"].content_hash
    assert len(calls) == 12  # 1 column question and 1 row read per list
    assert {t for _, kind, t in calls if kind == "grid_data"} == {20}


def requests_response(body: bytes):
    import requests

    response = requests.Response()
    response.status_code = 200
    response._content = body
    return response


def test_report_outage_does_not_repeat_quarantined_full_reads_on_list_retries(
    db, monkeypatch
):
    board = Board({})
    _handled(db, board)
    readings = board.readings()
    readings[-1] = refresh.ListReading("ptu-reports", None, None, "down")
    monkeypatch.setattr(refresh, "read_lists", lambda http, base_url: readings)
    previous = refresh.state_get(db, refresh.LAST_FULL_REFRESH_KEY)
    args = dict(
        totals=FakeTotals(blocked=[Check("rows", "missing")]),
        payments=FakePayments(no_change=True),
    )
    dry, calls = _run(db, dry_run=True, **args)
    assert dry.plan.totals_due and not calls["totals"]
    failed, calls = _run(db, **args)
    assert not failed.ok and len(calls["totals"]) == 1
    for _ in range(2):
        retry, calls = _run(db, **args)
        assert not retry.ok and not calls["totals"]
        assert not retry.daily_retry_only
        assert calls["payments"]
    assert refresh.state_get(db, refresh.LAST_FULL_REFRESH_KEY) == previous
    forced, calls = _run(db, force_totals=True, **args)
    assert forced.plan.totals_due and len(calls["totals"]) == 1


def test_report_retry_spacing_does_not_suppress_other_triggers():
    readings = _readings()
    readings[-1] = refresh.ListReading("ptu-reports", None, None, "down")
    handled = {action: "same" for action in refresh.LIST_ACTIONS}

    def due(hours=1, **kwargs):
        return refresh.plan_totals_refresh(
            readings,
            handled,
            NOW - timedelta(days=2),
            now=NOW,
            last_outage_attempt=NOW - timedelta(hours=hours),
            **kwargs,
        ).totals_due

    assert not due(22) and due(23)
    assert due(release="annual report")
    assert due(catch_up={"detected_at": NOW.isoformat()})
    handled[readings[0].action] = "changed"
    assert due()
