from contextlib import nullcontext
from copy import deepcopy
import json
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest

from alethical.pipeline.minnesota import BillSearchResult
from scripts import run_scheduled_bill_refresh as scheduled


def item(number: int) -> BillSearchResult:
    return BillSearchResult(
        chamber="House",
        file_type="HF",
        file_number=number,
        description="Official bill",
        status_xml_uri="",
        latest_text_html_uri="",
        session_code="0942025",
    )


def setup(monkeypatch, count=3):
    state = {}
    monkeypatch.setattr(scheduled, "stored_bill_keys", lambda *_: set())
    monkeypatch.setattr(
        scheduled,
        "Session",
        lambda *_: nullcontext(Mock(scalar=Mock(return_value=None))),
    )
    writes = []
    monkeypatch.setattr(scheduled, "load_progress", lambda *_: deepcopy(state))

    def save(_engine, _name, _token, value):
        state.clear()
        state.update(deepcopy(value))
        writes.append(deepcopy(value))

    monkeypatch.setattr(scheduled, "save_progress", save)
    monkeypatch.setattr(
        scheduled, "rate_limited_source_session", lambda *_args, **_kw: Mock()
    )
    monkeypatch.setattr(
        scheduled,
        "discover_complete_session_bills",
        lambda *_args, **_kw: [item(n) for n in range(1, count + 1)],
    )
    monkeypatch.setattr(
        scheduled, "check_pending_votes", lambda *_args, **_kw: ([], {})
    )
    monkeypatch.setattr(scheduled, "CHUNK_SIZE", 2)
    return state, writes


def run():
    return scheduled.run_chunk(
        Mock(), name="bills", token="owned", target="local", session_code="0942025"
    )


def test_chunks_pin_inventory_and_queue_votes_before_source_writes(monkeypatch):
    state, writes = setup(monkeypatch)
    seen = []

    def refresh(*_args, **kwargs):
        keys = [row.bill_key for row in kwargs["inventory"]]
        assert state["pending_votes"] == keys
        seen.extend(keys)
        return {"failed": []}

    monkeypatch.setattr(scheduled, "refresh_bills", refresh)
    assert run() == 75
    assert run() == 75  # vote work
    # The pinned manifest survives an unavailable or changed discovery source.
    monkeypatch.setattr(
        scheduled,
        "discover_complete_session_bills",
        Mock(side_effect=AssertionError("must reuse pinned inventory")),
    )
    assert run() == 75
    assert run() == 75  # vote work
    assert run() == 0
    assert len(seen) == 3
    assert "inventory" not in state
    assert len(state["previous_inventory_keys"]) == 3


def test_failed_bills_retry_without_restarting_good_inventory(monkeypatch):
    state, _ = setup(monkeypatch, count=2)
    calls = []

    def refresh(*_args, **kwargs):
        keys = [row.bill_key for row in kwargs["inventory"]]
        calls.append(keys)
        return {"failed": [{"bill_key": item(2).bill_key}]}

    monkeypatch.setattr(scheduled, "refresh_bills", refresh)
    assert run() == 75
    assert run() == 75
    assert run() == 1
    assert calls == [[item(1).bill_key, item(2).bill_key], [item(2).bill_key]]
    assert state["failures"] == [item(2).bill_key]


def test_crash_after_commit_keeps_vote_work_and_retries_same_chunk(monkeypatch):
    state, _ = setup(monkeypatch, count=2)
    monkeypatch.setattr(
        scheduled,
        "refresh_bills",
        Mock(side_effect=RuntimeError("interrupted after commit")),
    )
    with pytest.raises(RuntimeError):
        run()
    assert state["pending_votes"] == [item(1).bill_key, item(2).bill_key]
    assert state["cursor"] is None
    assert run() == 75
    assert state["pending_votes"] == []


def test_lost_lease_stops_before_source_writes(monkeypatch):
    state, _ = setup(monkeypatch)
    monkeypatch.setattr(
        scheduled, "save_progress", Mock(side_effect=RuntimeError("lost lease"))
    )
    refresh = Mock()
    monkeypatch.setattr(scheduled, "refresh_bills", refresh)
    with pytest.raises(RuntimeError, match="lost lease"):
        run()
    refresh.assert_not_called()


def test_shrinking_inventory_never_claims_complete_refresh(monkeypatch):
    state, _ = setup(monkeypatch, count=2)
    state["previous_inventory_keys"] = [
        item(1).bill_key,
        item(2).bill_key,
        item(3).bill_key,
    ]
    with pytest.raises(RuntimeError, match="omitted 1"):
        run()


def test_vote_failure_does_not_hold_up_remaining_bill_inventory(monkeypatch):
    state, _ = setup(monkeypatch, count=3)
    seen = []

    def refresh(*_args, **kwargs):
        seen.extend(item.bill_key for item in kwargs["inventory"])
        return {"failed": []}

    monkeypatch.setattr(scheduled, "refresh_bills", refresh)
    monkeypatch.setattr(
        scheduled,
        "check_pending_votes",
        lambda *_args, **kwargs: (
            [item(1).bill_key] if item(1).bill_key in kwargs["bill_keys"] else [],
            {},
        ),
    )
    assert run() == 75
    assert run() == 75
    assert run() == 75
    assert run() == 75
    assert len(seen) == 3
    assert run() == 1
    assert state["failed_votes"] == [item(1).bill_key]

    monkeypatch.setattr(
        scheduled, "check_pending_votes", lambda *_args, **_kw: ([], {})
    )
    assert run() == 75
    assert run() == 0
    assert "failed_votes" not in state


def test_repeat_bill_failure_does_not_starve_owed_roll_calls(monkeypatch):
    """1 bill fails every retry; the roll calls owed on another bill still get read."""
    state, _ = setup(monkeypatch, count=2)
    refreshed, checked = [], []

    def refresh(*_args, **kwargs):
        keys = [row.bill_key for row in kwargs["inventory"]]
        refreshed.append(keys)
        return {"failed": [{"bill_key": item(2).bill_key, "error": "source: 500"}]}

    def check(*_args, **kwargs):
        checked.append(list(kwargs["bill_keys"]))
        # The first roll-call read of bill 1 fails; every later read succeeds.
        return ([item(1).bill_key] if len(checked) == 1 else [], {})

    monkeypatch.setattr(scheduled, "refresh_bills", refresh)
    monkeypatch.setattr(scheduled, "check_pending_votes", check)
    assert run() == 75  # bills 1 and 2; bill 2 fails
    assert run() == 75  # roll calls for both; bill 1 could not be read
    assert state["failed_votes"] == [item(1).bill_key]
    assert run() == 1  # retry bill 2: still failing, and reported
    assert state["failures"] == [item(2).bill_key]
    assert run() == 75  # roll calls for retried bill 2
    assert run() == 75  # the owed roll call on bill 1 is read now, not after bill 2
    assert checked[-1] == [item(1).bill_key]
    assert "failed_votes" not in state or state["failed_votes"] == []
    assert run() == 1  # bill 2 keeps failing and keeps being named
    assert state["failures"] == [item(2).bill_key]
    assert state["failure_checks"] == {
        item(2).bill_key: f"{item(2).bill_key} bill refresh: source"
    }
    assert refreshed == [
        [item(1).bill_key, item(2).bill_key],
        [item(2).bill_key],
        [item(2).bill_key],
    ]


def test_persistent_bill_and_roll_call_failures_take_turns(monkeypatch):
    """When both keep failing, each is retried on alternate turns and both stay named."""
    state, _ = setup(monkeypatch, count=2)
    steps = []

    def refresh(*_args, **kwargs):
        steps.append(("bills", [row.bill_key for row in kwargs["inventory"]]))
        return {"failed": [{"bill_key": item(2).bill_key}]}

    def check(*_args, **kwargs):
        steps.append(("roll calls", list(kwargs["bill_keys"])))
        return (
            [item(1).bill_key] if item(1).bill_key in kwargs["bill_keys"] else [],
            {},
        )

    monkeypatch.setattr(scheduled, "refresh_bills", refresh)
    monkeypatch.setattr(scheduled, "check_pending_votes", check)
    assert [run() for _ in range(2)] == [75, 75]
    assert [run() for _ in range(6)] == [1, 75, 1, 1, 75, 1]
    assert steps[2:] == [
        ("bills", [item(2).bill_key]),
        ("roll calls", [item(2).bill_key]),
        ("roll calls", [item(1).bill_key]),
        ("bills", [item(2).bill_key]),
        ("roll calls", [item(2).bill_key]),
        ("roll calls", [item(1).bill_key]),
    ]
    assert state["failures"] == [item(2).bill_key]
    assert state["failed_votes"] == [item(1).bill_key]


def test_bounded_retries_reach_every_failed_bill_and_roll_call(monkeypatch):
    """5 bills and 5 roll calls fail forever with a 2-record chunk: every one of
    the 10 is retried before any record is retried a third time."""
    state, _ = setup(monkeypatch, count=5)
    bills, votes = [], []

    def refresh(*_args, **kwargs):
        keys = [row.bill_key for row in kwargs["inventory"]]
        bills.append(keys)
        return {"failed": [{"bill_key": key} for key in keys]}

    def check(*_args, **kwargs):
        votes.append(list(kwargs["bill_keys"]))
        return list(kwargs["bill_keys"]), {}

    monkeypatch.setattr(scheduled, "refresh_bills", refresh)
    monkeypatch.setattr(scheduled, "check_pending_votes", check)
    for _ in range(6):
        run()
    assert len(state["failures"]) == len(state["failed_votes"]) == 5
    bills.clear()
    votes.clear()
    for _ in range(15):
        run()
    # A retried record moves to the back of its list, so with 5 records and a
    # 2-record chunk no record is retried a third time before every record
    # has been retried twice, and both lists stay full and visible.
    retried_bills = [key for keys in bills for key in keys]
    read_votes = [key for keys in votes for key in keys]
    for retried in (retried_bills, read_votes):
        counts = [retried.count(item(n).bill_key) for n in range(1, 6)]
        assert min(counts) >= 1, counts
        assert max(counts) - min(counts) <= 1, counts
    assert len(state["failures"]) == len(state["failed_votes"]) == 5


def test_first_scheduled_inventory_must_cover_existing_saved_bills(monkeypatch):
    setup(monkeypatch, count=2)
    monkeypatch.setattr(scheduled, "stored_bill_keys", lambda *_: {item(3).bill_key})
    with pytest.raises(RuntimeError, match="omitted 1"):
        run()


@pytest.mark.parametrize("failure_kind", ["bill", "vote"])
@pytest.mark.parametrize(
    "started,interval",
    [
        (datetime(2026, 3, 1, tzinfo=UTC), timedelta(hours=4)),
        (datetime(2026, 10, 7, tzinfo=UTC), timedelta(days=7)),
    ],
)
def test_persistent_failure_cannot_freeze_new_bills_or_later_corrections(
    monkeypatch, failure_kind, started, interval
):
    state, _ = setup(monkeypatch, count=3)
    state.update(
        inventory=[asdict(item(1)), asdict(item(2))],
        inventory_sha256="previous-pass",
        pass_complete=True,
        pass_started_at=started.isoformat(),
        failures=[item(2).bill_key] if failure_kind == "bill" else [],
        failed_votes=[item(2).bill_key] if failure_kind == "vote" else [],
    )
    discovery = Mock(return_value=[item(1), item(2), item(3)])
    monkeypatch.setattr(scheduled, "discover_complete_session_bills", discovery)
    refreshed = []

    def refresh(*_args, **kwargs):
        keys = [row.bill_key for row in kwargs["inventory"]]
        refreshed.append(keys)
        return {
            "failed": [{"bill_key": item(2).bill_key}]
            if failure_kind == "bill" and item(2).bill_key in keys
            else []
        }

    monkeypatch.setattr(scheduled, "refresh_bills", refresh)
    monkeypatch.setattr(
        scheduled,
        "check_pending_votes",
        lambda *_args, **kw: (
            [item(2).bill_key]
            if failure_kind == "vote" and item(2).bill_key in kw["bill_keys"]
            else [],
            {},
        ),
    )

    def at(now):
        return scheduled.run_chunk(
            Mock(),
            name="bills",
            token="owned",
            target="local",
            session_code="0942025",
            now=now,
        )

    before = started + interval - timedelta(seconds=1)
    assert at(before) == 1
    if state.get("pending_votes"):
        assert at(before) == 75
    discovery.assert_not_called()
    refreshed.clear()
    due = started + interval
    assert [at(due) for _ in range(4)] == [75, 75, 75, 75]
    discovery.assert_called_once()
    assert refreshed == [[item(1).bill_key, item(2).bill_key], [item(3).bill_key]]
    # The existing healthy bill was rechecked for corrections, the newly filed
    # bill was collected, and the unresolved record still prevents full success.
    assert state["failures" if failure_kind == "bill" else "failed_votes"] == [
        item(2).bill_key
    ]
    assert at(due) == 1
    discovery.assert_called_once()


def test_due_discovery_rejection_preserves_failed_pass_and_vote_evidence(monkeypatch):
    state, _ = setup(monkeypatch, count=1)
    state.update(
        inventory=[asdict(item(1)), asdict(item(2))],
        inventory_sha256="previous-pass",
        pass_complete=True,
        pass_started_at="2026-03-01T00:00:00+00:00",
        failures=[],
        failed_votes=[item(2).bill_key],
    )
    held = deepcopy(state)
    with pytest.raises(RuntimeError, match="omitted 1"):
        scheduled.run_chunk(
            Mock(),
            name="bills",
            token="owned",
            target="local",
            session_code="0942025",
            now=datetime(2026, 3, 1, 4, tzinfo=UTC),
        )
    assert state == held


def test_failure_check_names_bill_and_step_and_keeps_names_out():
    # The line is printed on a public issue: a member's name after the colon
    # is dropped, and the line stays within the issue's 80-character check.
    check = scheduled.failure_check(
        "94-2026-SF2498", "roll call", "official member name did not resolve: Smith"
    )
    assert check == "94-2026-SF2498 roll call: official member name did not resolve"
    assert "Smith" not in check
    long = scheduled.refresh_failure_check(
        {
            "bill_key": "94-2026-SF2498",
            "error": "fk_ai_enrichment_bill_version_id_bill_version",
        }
    )
    assert long == (
        "94-2026-SF2498 bill refresh: fk_ai_enrichment_bill_version_id_bill_version"
    )
    thin = scheduled.refresh_failure_check(
        {"bill_key": "94-2026-SF1", "drops": {"actions": {}, "sections": {}}}
    )
    assert thin == "94-2026-SF1 bill refresh: fewer actions sections than stored"


def test_a_failed_retry_records_which_bill_and_step_failed(monkeypatch, tmp_path):
    state, _ = setup(monkeypatch, count=2)
    summary = tmp_path / "summary.jsonl"
    monkeypatch.setenv("COLLECTION_RUN_SUMMARY", str(summary))
    monkeypatch.setattr(
        scheduled,
        "refresh_bills",
        lambda *_a, **kw: {
            "failed": [{"bill_key": item(2).bill_key, "error": "IntegrityError"}]
        },
    )
    assert run() == 75
    assert run() == 75
    assert not summary.exists()  # finishing the pass is not a failure to explain
    assert run() == 1
    (record,) = [json.loads(line) for line in summary.read_text().splitlines()]
    assert record["stage"] == "bill sweep" and record["status"] == "failed"
    assert record["failed_checks"] == [
        f"{item(2).bill_key} bill refresh: IntegrityError"
    ]
    assert record["counts"]["bills failing refresh"] == 1


def test_roll_calls_the_record_disagrees_with_finish_the_pass_for_review(
    monkeypatch,
):
    state, _ = setup(monkeypatch, count=2)
    monkeypatch.setattr(scheduled, "refresh_bills", lambda *_a, **_kw: {"failed": []})
    disputed = (
        f"{item(1).bill_key} roll call: official roll call did not match uniquely"
    )
    calls = []

    def check(*_a, **kw):
        calls.append(kw["bill_keys"])
        return [], (
            {item(1).bill_key: disputed} if item(1).bill_key in kw["bill_keys"] else {}
        )

    monkeypatch.setattr(scheduled, "check_pending_votes", check)
    report = {}
    assert run() == 75
    assert run() == 75
    # The pass ends at once for review: the disputed roll call is not retried.
    assert (
        scheduled.run_chunk(
            Mock(),
            name="bills",
            token="owned",
            target="local",
            session_code="0942025",
            report=report,
        )
        == scheduled.REVIEW
    )
    assert calls == [[item(1).bill_key, item(2).bill_key]]
    assert report["status"] == "review_required"
    assert report["corrections"] == {"rejected": 1}
    assert report["stages"] == [
        {
            "stage": "bill sweep",
            "status": "review_required",
            "failed_checks": [disputed],
        }
    ]
    assert "inventory" not in state


@pytest.mark.parametrize("code", [0, 75, 2, 1])
def test_standard_output_is_only_the_finding(monkeypatch, capsys, code):
    # The runner reads standard output as this job's finding and counts a turn
    # that printed anything else as failed, so collector output must go elsewhere.
    monkeypatch.setenv("ALETHICAL_REFRESH_JOB_NAME", "bills-0942025")
    monkeypatch.setenv("ALETHICAL_REFRESH_JOB_TOKEN", "owned")
    monkeypatch.setattr(
        scheduled, "database_url_for_target", lambda _t: "postgresql://x"
    )
    monkeypatch.setattr(scheduled, "_validated_database_target", lambda *_a: None)
    monkeypatch.setattr(scheduled, "create_engine", lambda *_a, **_kw: Mock())

    def chunk(*_a, report, **_kw):
        print("collector progress line")
        report.update(status="continuing")
        return code

    monkeypatch.setattr(scheduled, "run_chunk", chunk)
    assert scheduled.main(["--target", "local", "--session-code", "0942025"]) == code
    out, err = capsys.readouterr()
    assert "collector progress line" in err
    assert (json.loads(out) if out else None) == (
        None if code == 1 else {"status": "continuing"}
    )


def test_full_pass_reports_dispute_even_while_another_bill_cannot_be_read(monkeypatch):
    setup(monkeypatch, count=2)
    monkeypatch.setattr(scheduled, "refresh_bills", lambda *_a, **_kw: {"failed": []})
    bill = item(1).bill_key
    failed = item(2).bill_key
    dispute = {
        "bill_key": bill,
        "action_number": 3,
        "bill_action_id": "11111111-0000-0000-0000-000000000001",
        "check": f"{bill} House roll call 3: official member name did not resolve",
    }

    def check(*_a, **kw):
        return [failed], {bill: [dispute]} if bill in kw["bill_keys"] else {}

    monkeypatch.setattr(scheduled, "check_pending_votes", check)
    assert run() == 75
    assert run() == 75
    report = {}
    assert (
        scheduled.run_chunk(
            Mock(),
            name="bills",
            token="owned",
            target="local",
            session_code="0942025",
            report=report,
        )
        == 1
    )
    assert report["status"] == "failed"
    assert report["rejected_roll_calls"] == [dispute]
    assert [stage["status"] for stage in report["stages"]] == [
        "review_required",
        "failed",
    ]
    assert report["stages"][-1]["failed_checks"] == [
        f"{failed} roll call: source read failed"
    ]


def test_read_failure_does_not_remove_a_previously_disputed_action_on_the_same_bill():
    bill = item(1).bill_key
    previous = {
        "bill_key": bill,
        "action_number": 1,
        "check": f"{bill} roll call 1: disputed",
    }
    later = {
        "bill_key": bill,
        "action_number": 2,
        "check": f"{bill} roll call 2: disputed",
    }
    saved = {bill: [previous]}
    scheduled.update_saved_reviews(saved, [bill], [bill], {bill: [later]})
    assert saved == {bill: [previous, later]}
    scheduled.update_saved_reviews(saved, [bill], [], {bill: [later]})
    assert saved == {bill: [later]}


def test_preopening_inventory_cannot_lose_bills_or_accept_a_different_session(
    monkeypatch,
):
    from dataclasses import replace

    state, writes = setup(monkeypatch, 0)
    controls_called = []

    def control(_source, *, chamber, bill_range, session_code):
        controls_called.append(chamber)
        file_type = {"House": "HF", "Senate": "SF"}[chamber]
        assert bill_range == "1-1" and session_code == "0942025"
        return [
            replace(
                item(1),
                chamber=chamber,
                file_type=file_type,
                status_xml_uri=(
                    f"https://api.revisor.mn.gov/bills/v1/94/2025/0/{file_type}/1/"
                ),
                latest_text_html_uri=(
                    f"https://www.revisor.mn.gov/bills/94/2025/0/{file_type}/1/versions/latest/"
                ),
            )
        ]

    monkeypatch.setattr(scheduled, "discover_bill_range", control, raising=False)
    opening = datetime(2027, 1, 12, 6, tzinfo=UTC)
    early = opening - timedelta(minutes=1)
    report = {}

    def check(now):
        return scheduled.run_chunk(
            Mock(),
            name="bills-0952027",
            token="owned",
            target="local",
            session_code="0952027",
            now=now,
            report=report,
        )

    assert check(early) == 0
    assert report["bills"] == 0 and not writes
    assert report["session_code"] == "0952027"
    assert report["known_bill_checks"] == ["94-2025-HF1", "94-2025-SF1"]
    assert check(opening) == 0
    with pytest.raises(RuntimeError, match="empty"):
        check(opening + timedelta(days=1))
    state["previous_inventory_keys"] = ["95-2027-HF1"]
    with pytest.raises(
        RuntimeError, match=r"0952027.*1 previously listed bills \(0 stored"
    ):
        check(early)
    state.clear()
    monkeypatch.setattr(scheduled, "stored_bill_keys", lambda *_: {"95-2027-HF1"})
    with pytest.raises(
        RuntimeError, match=r"0952027.*1 previously listed bills \(1 stored"
    ):
        check(early)
    monkeypatch.setattr(scheduled, "stored_bill_keys", lambda *_: set())
    record = replace(
        item(1),
        session_code="0952027",
        status_xml_uri="https://api.revisor.mn.gov/bills/v1/94/2025/0/HF/1/",
    )
    monkeypatch.setattr(
        scheduled, "discover_complete_session_bills", lambda *a, **k: [record]
    )
    with pytest.raises(RuntimeError, match="identity"):
        check(early)
    assert not writes
    record = replace(
        record, status_xml_uri="https://api.revisor.mn.gov/bills/v1/95/2027/0/HF/1/"
    )
    received = []

    def save(_engine, *, inventory, **kwargs):
        received.extend(inventory)
        return {"failed": []}

    monkeypatch.setattr(scheduled, "refresh_bills", save)
    assert check(early) == scheduled.CONTINUE
    assert received == [record]
    assert state["pending_votes"] == [record.bill_key]
    assert controls_called == ["House", "Senate", "House", "Senate", "Senate"]


@pytest.mark.parametrize(
    "failure", ["empty", "wrong session", "wrong text", "duplicate", "unreadable"]
)
def test_empty_preopening_inventory_needs_both_known_bill_checks(monkeypatch, failure):
    from dataclasses import replace
    from xml.etree.ElementTree import ParseError

    _, writes = setup(monkeypatch, 0)
    checks = []

    def control(_source, *, chamber, bill_range, session_code):
        checks.append((chamber, bill_range, session_code))
        file_type = "HF" if chamber == "House" else "SF"
        record = replace(
            item(1),
            chamber=chamber,
            file_type=file_type,
            status_xml_uri=f"https://api.revisor.mn.gov/bills/v1/94/2025/0/{file_type}/1/",
            latest_text_html_uri=f"https://www.revisor.mn.gov/bills/94/2025/0/{file_type}/1/versions/latest/",
        )
        if chamber == "House":
            return [record]
        if failure == "unreadable":
            raise ParseError("broken XML")
        if failure == "wrong session":
            return [
                replace(
                    record,
                    status_xml_uri="https://api.revisor.mn.gov/bills/v1/94/2025/1/SF/1/",
                )
            ]
        if failure == "wrong text":
            return [
                replace(
                    record,
                    latest_text_html_uri=record.latest_text_html_uri.replace(
                        "/SF/1/", "/SF/2/"
                    ),
                )
            ]
        return [] if failure == "empty" else [record, record]

    monkeypatch.setattr(scheduled, "discover_bill_range", control, raising=False)
    report = {}
    assert (
        scheduled.run_chunk(
            Mock(),
            name="bills-0952027",
            token="owned",
            target="local",
            session_code="0952027",
            now=datetime(2027, 1, 11, tzinfo=UTC),
            report=report,
        )
        == 1
    )
    assert report["status"] == "failed"
    assert report["session_code"] == "0952027"
    assert "94-2025-SF1" in report["stages"][0]["failed_checks"][0]
    assert checks == [("House", "1-1", "0942025"), ("Senate", "1-1", "0942025")]
    assert not writes


@pytest.mark.parametrize("empty_chamber", ["House", "Senate"])
def test_preopening_inventory_checks_an_empty_chamber_before_saving(
    monkeypatch, empty_chamber
):
    from dataclasses import replace

    _, writes = setup(monkeypatch, 0)
    present = "Senate" if empty_chamber == "House" else "House"
    file_type = "SF" if present == "Senate" else "HF"
    record = replace(
        item(1),
        chamber=present,
        file_type=file_type,
        session_code="0952027",
        status_xml_uri=f"https://api.revisor.mn.gov/bills/v1/95/2027/0/{file_type}/1/",
        latest_text_html_uri=f"https://www.revisor.mn.gov/bills/95/2027/0/{file_type}/1/versions/latest/",
    )
    monkeypatch.setattr(
        scheduled, "discover_complete_session_bills", lambda *_a, **_kw: [record]
    )
    refresh = Mock(return_value={"failed": []})
    monkeypatch.setattr(scheduled, "refresh_bills", refresh)
    control = Mock(return_value=[])
    monkeypatch.setattr(scheduled, "discover_bill_range", control)
    report = {}

    def check():
        return scheduled.run_chunk(
            Mock(),
            name="bills-0952027",
            token="owned",
            target="local",
            session_code="0952027",
            now=datetime(2027, 1, 11, tzinfo=UTC),
            report=report,
        )

    assert check() == 1
    assert control.call_args.kwargs == {
        "chamber": empty_chamber,
        "bill_range": "1-1",
        "session_code": "0942025",
    }
    assert report["status"] == "failed"
    assert not writes
    refresh.assert_not_called()
