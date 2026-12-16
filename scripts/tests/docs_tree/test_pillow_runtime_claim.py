"""Only the first trusted run for a request may probe production."""

import importlib.util
import io
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location(
    "pillow_runtime_claim", ROOT / "scripts/pillow_runtime_claim.py"
)
CLAIM = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CLAIM)

LABEL = "39992218510-1"


def run(run_id, label=LABEL, branch="main"):
    return {
        "id": run_id,
        "display_title": "Pillow runtime " + label,
        "head_branch": branch,
    }


def test_earliest_copy_owns_the_request():
    runs = [run(30), run(10), run(20), run(5, label="other-1"), run(1, branch="x")]
    assert CLAIM.is_first(runs, LABEL, 10) is True
    assert CLAIM.is_first(runs, LABEL, 20) is False
    assert CLAIM.is_first(runs, LABEL, 30) is False


def test_a_run_missing_from_its_own_listing_fails():
    with pytest.raises(ValueError):
        CLAIM.is_first([run(10)], LABEL, 11)


@pytest.mark.parametrize(
    "value", ["", "0-1", "12-0", "abc", "a" * 31, "A" * 32, "12-1; rm -rf /", None]
)
def test_only_known_request_labels_are_accepted(value):
    with pytest.raises(ValueError):
        CLAIM.label(value)


@pytest.mark.parametrize("value", ["a" * 32, "0123456789abcdef" * 2, "1-1", LABEL])
def test_request_labels_from_both_triggers_are_accepted(value):
    assert CLAIM.label(value) == value


def environment(tmp_path, **overrides):
    env = {
        "GITHUB_REPOSITORY": CLAIM.REPOSITORY,
        "GITHUB_EVENT_NAME": "workflow_run",
        "GITHUB_RUN_ID": "20",
        "GITHUB_OUTPUT": str(tmp_path / "output"),
        "GH_TOKEN": "fake-token",
        "REQUEST": LABEL,
    }
    env.update(overrides)
    return env


@pytest.mark.parametrize("run_id,first", [("10", "true"), ("20", "false")])
def test_main_writes_only_the_decision(monkeypatch, tmp_path, run_id, first):
    monkeypatch.setattr(
        CLAIM, "runs", lambda token, event, run_id, request: [run(10), run(20)]
    )
    assert CLAIM.main(environment(tmp_path, GITHUB_RUN_ID=run_id)) == 0
    assert (tmp_path / "output").read_text() == f"first={first}\n"


@pytest.mark.parametrize(
    "overrides",
    [
        {"GITHUB_REPOSITORY": "someone/else"},
        {"GITHUB_EVENT_NAME": "pull_request"},
        {"GITHUB_RUN_ID": "not-a-number"},
        {"REQUEST": "bad label"},
    ],
)
def test_unexpected_context_fails_closed(monkeypatch, tmp_path, overrides, capsys):
    monkeypatch.setattr(CLAIM, "runs", lambda token, event, run_id, request: [run(20)])
    assert CLAIM.main(environment(tmp_path, **overrides)) == 1
    assert not (tmp_path / "output").exists()
    assert "fake-token" not in "".join(capsys.readouterr())


def test_unreadable_listing_fails_closed(monkeypatch, tmp_path):
    def unavailable(token, event, run_id, request):
        raise OSError("private network detail")

    monkeypatch.setattr(CLAIM, "runs", unavailable)
    assert CLAIM.main(environment(tmp_path)) == 1
    assert not (tmp_path / "output").exists()


def test_workflow_probes_only_in_the_claimed_run():
    workflow = (ROOT / ".github/workflows/pillow-runtime.yml").read_text()
    claim, verify = workflow.split("  claim:\n", 1)[1].split("  verify:\n", 1)
    assert "environment:" not in claim
    assert "secrets." not in claim
    assert "python3 scripts/pillow_runtime_claim.py" in claim
    assert "needs: claim" in verify
    assert "needs.claim.outputs.first == 'true'" in verify
    assert "environment: pillow-security-runtime" in verify


def test_every_deadline_nests_inside_the_one_that_waits_for_it():
    runtime_spec = importlib.util.spec_from_file_location(
        "pillow_runtime_deadlines", ROOT / "scripts/check_pillow_runtime.py"
    )
    runtime = importlib.util.module_from_spec(runtime_spec)
    runtime_spec.loader.exec_module(runtime)
    exception_spec = importlib.util.spec_from_file_location(
        "pillow_exception_deadlines", ROOT / "scripts/check_pillow_exception.py"
    )
    exception = importlib.util.module_from_spec(exception_spec)
    exception_spec.loader.exec_module(exception)
    workflow = (ROOT / ".github/workflows/pillow-runtime.yml").read_text()
    verify = workflow.split("  verify:\n", 1)[1]
    job_seconds = int(verify.split("timeout-minutes: ", 1)[1].split()[0]) * 60
    scanner = (ROOT / "scripts/check_technology_health.py").read_text()
    call = scanner.split('"scripts.check_pillow_exception"]', 1)[1]
    scanner_seconds = int(call.split("timeout=", 1)[1].split(",", 1)[0])
    proof_seconds = runtime.SETTLE_SECONDS + runtime.PROOF_SECONDS
    # Runner startup, the claim job and artifact upload sit between each level.
    assert proof_seconds + 60 <= job_seconds
    assert job_seconds <= exception.MAX_WAIT
    assert exception.MAX_WAIT + 60 <= scanner_seconds


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def stamp(minute):
    moment = datetime(2026, 12, 16, tzinfo=UTC) + timedelta(minutes=minute)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def listing(monkeypatch, rows, grow=None, origin=110, event="workflow_run"):
    """Serve newest-first pages of 30 and the requesting attempt's record.

    `origin` is the minute the requesting CI attempt started; grow(page, rows)
    may insert newer rows before a page is served.
    """
    seen = []
    state = {"rows": list(rows)}

    def urlopen(request, timeout):
        seen.append(request.full_url)
        if "/attempts/" in request.full_url:
            run_id, attempt = request.full_url.rsplit("/runs/", 1)[1].split(
                "/attempts/"
            )
            body = {
                "id": int(run_id),
                "run_attempt": int(attempt),
                "run_started_at": stamp(origin) if origin is not None else None,
            }
            return Response(json.dumps(body).encode())
        number = int(request.full_url.rsplit("page=", 1)[1])
        if grow:
            state["rows"] = grow(number, state["rows"])
        page = state["rows"][(number - 1) * 30 : number * 30]
        return Response(json.dumps({"workflow_runs": page}).encode())

    monkeypatch.setattr(CLAIM.urllib.request, "urlopen", urlopen)
    return seen


def listed(run_id, minute, label=LABEL):
    return {
        **run(run_id, label=label),
        "created_at": stamp(minute),
        "padding": "x" * 14_000,
    }


def pages(seen):
    return [url for url in seen if "page=" in url]


def test_listing_stays_small_enough_to_read(monkeypatch):
    # 30 records of about 14 KB each, as GitHub returns them.
    seen = listing(monkeypatch, [listed(60 - i, 60 - i) for i in range(30)], origin=20)
    found = CLAIM.runs("fake-token", "workflow_run", 60, LABEL)
    assert len(found) == 30
    assert "per_page=30" in seen[0] and "page=1" in seen[0]


def backlog(newer, own_minute=120, owner_minute=120):
    """`newer` runs created after this run, 1 a minute, then both copies."""
    rows = [
        listed(10_000 + i, own_minute + newer - i, label="9-1") for i in range(newer)
    ]
    rows += [listed(20, own_minute)]
    rows += [
        listed(10_000 + newer + i, own_minute - 1 - i, label="9-1")
        for i in range(own_minute - owner_minute - 1)
    ]
    rows += [listed(10, owner_minute)]
    rows += [listed(5 - i, owner_minute - 30 - i, label="8-1") for i in range(5)]
    return rows


def test_a_backlog_pushing_the_run_off_the_first_page_still_finds_it(monkeypatch):
    seen = listing(monkeypatch, backlog(76))
    found = CLAIM.runs("fake-token", "workflow_run", 20, LABEL)
    assert {r["id"] for r in found} >= {20, 10}
    assert CLAIM.is_first(found, LABEL, 20) is False
    assert CLAIM.is_first(found, LABEL, 10) is True
    assert len(pages(seen)) == 3


def test_a_copy_started_27_minutes_after_the_owner_still_sees_it(monkeypatch):
    # Measured on December 16, 2026: copies of 1 request created 1588 s apart.
    seen = listing(
        monkeypatch, backlog(10, own_minute=147, owner_minute=120), origin=112
    )
    found = CLAIM.runs("fake-token", "workflow_run", 20, LABEL)
    assert CLAIM.is_first(found, LABEL, 20) is False
    assert len(pages(seen)) == 2


def test_reading_stops_once_the_request_start_is_in_view(monkeypatch):
    seen = listing(monkeypatch, backlog(0), origin=100)
    CLAIM.runs("fake-token", "workflow_run", 20, LABEL)
    assert len(pages(seen)) == 1


def test_a_late_duplicate_arriving_between_pages_never_hides_the_owner(monkeypatch):
    def grow(number, rows):
        if number == 2:
            return [listed(30_000, 199)] + rows
        return rows

    seen = listing(monkeypatch, backlog(45), grow=grow)
    found = CLAIM.runs("fake-token", "workflow_run", 20, LABEL)
    ids = [r["id"] for r in found]
    # The late run lands above page 1 after it was read, so it is never served;
    # the row it pushed across the page boundary is served twice and kept once;
    # 45 newer, 2 own copies and 5 older runs are all in view.
    assert len(ids) == len(set(ids)) == 52
    assert CLAIM.is_first(found, LABEL, 10) is True
    assert CLAIM.is_first(found, LABEL, 20) is False
    assert len(pages(seen)) == 2


def test_a_late_copy_of_the_same_request_does_not_take_the_claim(monkeypatch):
    listing(monkeypatch, [listed(40, 130)] + backlog(0))
    found = CLAIM.runs("fake-token", "workflow_run", 40, LABEL)
    assert CLAIM.is_first(found, LABEL, 40) is False


def test_a_run_absent_from_every_page_fails_closed(monkeypatch, tmp_path):
    seen = listing(monkeypatch, backlog(76))
    assert CLAIM.main(environment(tmp_path, GITHUB_RUN_ID="77777")) == 1
    assert not (tmp_path / "output").exists()
    assert 3 <= len(pages(seen)) <= CLAIM.MAX_PAGES


def test_a_listing_that_runs_out_before_the_request_start_fails_closed(
    monkeypatch, tmp_path
):
    rows = [listed(90_000 - i, 2000 - i) for i in range(CLAIM.MAX_PAGES * 30 + 5)]
    rows[5]["id"] = 20
    seen = listing(monkeypatch, rows, origin=10)
    assert CLAIM.main(environment(tmp_path, GITHUB_RUN_ID="20")) == 1
    assert not (tmp_path / "output").exists()
    assert len(pages(seen)) == CLAIM.MAX_PAGES


@pytest.mark.parametrize("origin", [None, "later"])
def test_an_unreadable_requesting_attempt_fails_closed(monkeypatch, tmp_path, origin):
    def urlopen(request, timeout):
        if "/attempts/" in request.full_url:
            if origin == "later":
                raise OSError("private network detail")
            return Response(json.dumps({"id": 1, "run_attempt": 1}).encode())
        return Response(json.dumps({"workflow_runs": [listed(20, 120)]}).encode())

    monkeypatch.setattr(CLAIM.urllib.request, "urlopen", urlopen)
    assert CLAIM.main(environment(tmp_path, GITHUB_RUN_ID="20")) == 1
    assert not (tmp_path / "output").exists()


def test_a_requesting_attempt_that_does_not_match_its_label_fails_closed(
    monkeypatch, tmp_path
):
    def urlopen(request, timeout):
        if "/attempts/" in request.full_url:
            body = {"id": 1, "run_attempt": 2, "run_started_at": stamp(100)}
            return Response(json.dumps(body).encode())
        return Response(json.dumps({"workflow_runs": [listed(20, 120)]}).encode())

    monkeypatch.setattr(CLAIM.urllib.request, "urlopen", urlopen)
    assert CLAIM.main(environment(tmp_path, GITHUB_RUN_ID="20")) == 1
    assert not (tmp_path / "output").exists()


def test_a_dispatched_request_reads_back_an_hour_without_a_requesting_attempt(
    monkeypatch,
):
    nonce = "a" * 32
    rows = [listed(20, 120, label=nonce)]
    rows += [listed(9_000 - i, 119 - i, label="other") for i in range(70)]
    seen = listing(monkeypatch, rows, origin=None, event="workflow_dispatch")
    found = CLAIM.runs("fake-token", "workflow_dispatch", 20, nonce)
    assert CLAIM.is_first(found, nonce, 20) is True
    assert not [url for url in seen if "/attempts/" in url]
    assert len(pages(seen)) == 3


def test_an_unreadable_run_time_fails_closed(monkeypatch, tmp_path):
    rows = backlog(10, own_minute=150, owner_minute=120)
    rows[29]["created_at"] = "yesterday"
    listing(monkeypatch, rows)
    assert CLAIM.main(environment(tmp_path, GITHUB_RUN_ID="20")) == 1
    assert not (tmp_path / "output").exists()
