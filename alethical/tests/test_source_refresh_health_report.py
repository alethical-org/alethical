"""Grouped public alerts stay quiet until meaning changes and never expose bodies."""

from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import report_source_refresh_health as report


@pytest.fixture(autouse=True)
def clean_workflow_results(monkeypatch):
    monkeypatch.setattr(report.time, "sleep", lambda seconds: None)
    monkeypatch.delenv("GITHUB_WORKFLOW_REF", raising=False)
    for stage in ("PLAN", "COLLECT"):
        monkeypatch.delenv(f"SOURCE_REFRESH_{stage}_RESULT", raising=False)


def row(name="maps", **changes):
    return {
        "name": name,
        "status": "review_required",
        "overdue": False,
        "running": False,
        "source": "https://gis.lcc.mn.gov/html/download.html",
        "last_checked_at": "2026-10-07T12:00:00Z",
        "finding": {
            "checked_at": "2026-10-07T12:00:00Z",
            "results": [
                {
                    "source": "district-map-house",
                    "status": "review_required",
                    "detail": "Official map bytes changed; review before importing",
                    "finding_key": "map-version-a",
                }
            ],
        },
    } | changes


def test_candidate_calendar_alert_links_to_official_listing_and_prints_safe_dates():
    check = {
        "source": "candidate-special-calendar",
        "status": "review_required",
        "evidence": {
            "source_url": "https://untrusted.example",
            "review_elections": [
                {"date": "2027-02-09", "label": "@euglopi <unsafe>"},
                {"date": "2027-02-09"},
                {"date": "@euglopi"},
            ],
        },
    }
    detail = report.public_detail(check)
    assert detail.count("February 9, 2027") == 1
    assert report.SPECIAL_CALENDAR_URL in detail
    assert "@euglopi" not in detail and "untrusted.example" not in detail
    check["status"] = "unavailable"
    assert "could not be checked" in report.public_detail(check)


def test_repeated_checks_and_runtime_timestamps_do_not_change_fingerprint():
    before = row()
    after = deepcopy(before)
    after["last_checked_at"] = "2026-10-08T12:00:00Z"
    after["last_started_at"] = "2026-10-08T11:00:00Z"
    after["next_due_at"] = "2026-10-15T12:00:00Z"
    after["finding"]["checked_at"] = "2026-10-08T12:00:00Z"
    assert report.packet([before])[1] == report.packet([after])[1]


def test_meaningful_source_change_updates_fingerprint():
    before = row()
    after = deepcopy(before)
    after["finding"]["results"][0]["finding_key"] = "map-version-b"
    assert report.packet([before])[1] != report.packet([after])[1]


def test_new_official_session_changes_fingerprint():
    before = row("calendar", finding={"unreviewed_session_codes": ["0952027"]})
    after = row(
        "calendar", finding={"unreviewed_session_codes": ["0952027", "0952028"]}
    )
    assert report.packet([before])[1] != report.packet([after])[1]


def test_roster_service_end_advisory_does_not_open_a_health_issue():
    finding = {
        "needs_review": {
            "service_end_no_single_match": 2,
            "service_end_no_exact_end": 1,
            "untrusted label": "source text",
        }
    }
    _, _, needs_attention = report.packet(
        [row("roster", status="succeeded", finding=finding)]
    )
    assert not needs_attention

    finding["needs_review"]["service_end_fetch_errors"] = 1
    body, _, needs_attention = report.packet(
        [row("roster", status="failed", finding=finding)]
    )
    assert needs_attention
    assert "Library record was unreadable: 1" in body
    assert "can include a continuing Senate term: 2" in body
    assert "no exact end date in the Library record: 1" in body
    assert "source text" not in body


def test_notice_calendar_review_names_only_valid_years():
    body, _, _ = report.packet(
        [
            row(
                "notices",
                finding={
                    "missing_notice_window_years": [2028, "private body", True, 9999],
                    "ballot_source_years_needing_review": [2028],
                },
            )
        ]
    )
    assert "Notice filing windows need review for: 2028" in body
    assert "Notice ballot sources need review for: 2028" in body
    assert "private body" not in body
    assert "9999" not in body


def test_input_order_does_not_create_another_notification():
    rows = [row(), row("candidates")]
    assert report.packet(rows)[1] == report.packet(list(reversed(rows)))[1]


def test_review_required_is_actionable_without_claiming_collection_failed():
    body, _, needs_attention = report.packet([row()])
    assert needs_attention
    maps_line = next(line for line in body.splitlines() if "**maps**" in line)
    assert "review" in maps_line.lower()
    assert "failed" not in maps_line.lower()
    assert "official map could not be matched to the reviewed source" in body


def test_private_evidence_and_raw_response_fields_never_enter_public_issue():
    finding = deepcopy(row()["finding"])
    finding.update(
        object_key="private/review-bundle.tar.gz",
        access_token="private-test-token",
        raw_body="unreviewed donor names and amounts",
        collection={"response": "private source response"},
    )
    finding["results"][0]["evidence"] = {
        "raw_body": "unreviewed nested source body",
        "url": "https://example.invalid/?token=private-url-token",
    }
    finding["results"][0]["detail"] = "private error containing database password"
    body, _, _ = report.packet([row(finding=finding)])
    for secret in (
        "private/review-bundle.tar.gz",
        "private-test-token",
        "unreviewed donor names and amounts",
        "private source response",
        "unreviewed nested source body",
        "private-url-token",
        "private error containing database password",
    ):
        assert secret not in body


def test_recovered_source_clears_previous_review_details():
    body, _, needs_attention = report.packet([row(status="succeeded")])
    assert not needs_attention
    assert "Official map bytes changed" not in body


@pytest.mark.parametrize("status", ["failed", "interrupted", "never_completed"])
def test_failed_or_missed_work_requires_attention(status):
    assert report.packet([row(status=status, overdue=True, finding=None)])[2]


def test_active_first_attempt_does_not_claim_a_completed_check():
    body, _, _ = report.packet(
        [
            row(
                status="never_completed",
                running=True,
                overdue=True,
                last_checked_at=None,
            )
        ]
    )
    assert "has a completed check" not in body


def fake_environment(monkeypatch, rows, issues):
    calls = []
    engine = SimpleNamespace(dispose=lambda: None)

    class Session:
        def __init__(self, _engine):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

    def gh(*arguments):
        body = None
        if "--body-file" in arguments:
            body = Path(arguments[arguments.index("--body-file") + 1]).read_text()
        calls.append((arguments, body))
        return json.dumps(issues) if arguments[:2] == ("issue", "list") else ""

    monkeypatch.setattr(report, "create_engine", lambda *args, **kwargs: engine)
    monkeypatch.setattr(report, "database_url_for_target", lambda _: "unused")
    monkeypatch.setattr(report, "Session", Session)
    monkeypatch.setattr(report, "health", lambda _: rows)
    monkeypatch.setattr(report, "gh", gh)
    return calls


def test_unchanged_open_issue_is_not_edited(monkeypatch):
    rows = [row()]
    body, _, _ = report.packet(rows)
    calls = fake_environment(
        monkeypatch, rows, [{"number": 1, "body": body, "state": "OPEN"}]
    )
    assert report.main() == 0
    assert len(calls) == 1


def test_recovery_closes_our_issue_and_removes_old_findings(monkeypatch):
    old_body, _, _ = report.packet([row()])
    calls = fake_environment(
        monkeypatch,
        [row(status="succeeded")],
        [{"number": 1, "body": old_body, "state": "OPEN"}],
    )
    assert report.main() == 0
    assert any(args[:3] == ("issue", "close", "1") for args, _ in calls)
    edited = next(body for args, body in calls if args[:2] == ("issue", "edit"))
    assert "Official map bytes changed" not in edited


def test_changed_finding_reopens_owned_closed_issue(monkeypatch):
    body, _, _ = report.packet([row()])
    calls = fake_environment(
        monkeypatch, [row()], [{"number": 1, "body": body, "state": "CLOSED"}]
    )
    assert report.main() == 0
    assert any(args[:3] == ("issue", "reopen", "1") for args, _ in calls)


def test_matching_title_without_ownership_marker_is_never_changed(monkeypatch):
    calls = fake_environment(
        monkeypatch,
        [row()],
        [{"number": 99, "body": "Someone else's report", "state": "OPEN"}],
    )
    assert report.main() == 0
    assert any(args[:2] == ("issue", "create") for args, _ in calls)
    assert not any(
        args[:2] in (("issue", "edit"), ("issue", "close")) for args, _ in calls
    )


def test_healthy_jobs_do_not_create_an_issue(monkeypatch):
    calls = fake_environment(monkeypatch, [row(status="succeeded")], [])
    assert report.main() == 0
    assert len(calls) == 1


def test_donor_bundle_alert_tracks_evidence_not_collection_time_or_private_filename():
    finding = {
        "finding_key": "semantic-evidence-a",
        "audit_hash": "timestamp-sensitive-audit-a",
        "approved": False,
        "release_id": "release-a",
        "filings_snapshot_id": "filings-a",
        "object_key": "private/bundle-a.tar.gz",
    }
    before = row("donor-proof-preparation", finding=finding)
    after = deepcopy(before)
    after["finding"].update(
        audit_hash="timestamp-sensitive-audit-b", object_key="private/bundle-b.tar.gz"
    )
    body, fingerprint, attention = report.packet([before])
    assert attention
    assert "private donor-evidence bundle is ready for review" in body
    assert "semantic-evidence" not in body
    assert "private/bundle" not in body
    assert report.packet([after])[1] == fingerprint
    after["finding"]["finding_key"] = "semantic-evidence-b"
    assert report.packet([after])[1] != fingerprint


@pytest.mark.parametrize("field", ["release_id", "filings_snapshot_id"])
def test_donor_bundle_source_generation_change_changes_alert(field):
    before = row("donor-proof-preparation", finding={"finding_key": "same", field: "a"})
    after = deepcopy(before)
    after["finding"][field] = "b"
    assert report.packet([before])[1] != report.packet([after])[1]


@pytest.mark.parametrize("stage", ["PLAN", "COLLECT"])
@pytest.mark.parametrize("status", ["failure", "cancelled"])
def test_failed_workflow_setup_is_visible_even_when_database_looks_healthy(
    monkeypatch, stage, status
):
    calls = fake_environment(monkeypatch, [row(status="succeeded")], [])
    monkeypatch.setenv(f"SOURCE_REFRESH_{stage}_RESULT", status)
    assert report.main() == 0
    body = next(body for args, body in calls if args[:2] == ("issue", "create"))
    assert f"workflow-{stage.lower()}" in body


@pytest.mark.parametrize("failure_at", ["create_engine", "health"])
def test_unreadable_database_creates_safe_grouped_warning(monkeypatch, failure_at):
    calls = fake_environment(monkeypatch, [], [])

    def unavailable(*args, **kwargs):
        # Assemble a deliberately fake credential only at runtime so secret scans
        # do not mistake this redaction fixture for a committed database password.
        fake_credentials = ":".join(("private-user", "private-password"))
        raise RuntimeError(
            f"postgresql://{fake_credentials}@example.invalid/database RAW PRIVATE BODY"
        )

    monkeypatch.setattr(report, failure_at, unavailable)
    assert report.main() == 0
    body = next(body for args, body in calls if args[:2] == ("issue", "create"))
    assert "source-health-unavailable" in body
    assert "private-password" not in body
    assert "PRIVATE BODY" not in body


def test_skipped_collection_with_successful_plan_is_not_a_failure(monkeypatch):
    calls = fake_environment(monkeypatch, [row(status="succeeded")], [])
    monkeypatch.setenv("SOURCE_REFRESH_PLAN_RESULT", "success")
    monkeypatch.setenv("SOURCE_REFRESH_COLLECT_RESULT", "skipped")
    assert report.main() == 0
    assert len(calls) == 1


def test_election_returns_failure_names_what_stays_published():
    finding = {
        "status": "failed",
        "finding_key": "a1b2",
        "elections": [{"reason": "download_incomplete", "files": [{"file": "x"}]}],
        "results": [
            {"source": "election-results", "status": "failed", "finding_key": "a1b2"}
        ],
    }
    body, _, needs_attention = report.packet(
        [
            row(
                "election-results",
                status="failed",
                source="https://electionresults.sos.mn.gov/",
                finding=finding,
            )
        ]
    )
    assert needs_attention
    assert "published returns stay in place" in body
    assert "download_incomplete" not in body


@pytest.mark.parametrize(
    ("source", "statement"),
    [
        ("expected-campaign-release", "No verified copy"),
        ("expected-campaign-totals", "no matching totals"),
        ("campaign-calendar", "next campaign calendar"),
    ],
)
def test_release_warnings_do_not_accuse_a_filer(source, statement):
    item = row(finding={"results": [{"source": source, "status": "review_required"}]})
    body, _, needs_attention = report.packet([item])
    assert needs_attention
    assert statement in body
    assert "delinquent" not in body


def test_unavailable_release_check_keeps_other_findings(monkeypatch):
    from alethical.api.services import expected_reports
    from alethical.pipeline import record_refresh

    monkeypatch.setenv("ALETHICAL_SOURCE_REFRESH_FAMILIES", '["campaign"]')
    monkeypatch.setattr(record_refresh, "health", lambda db: [row()])

    def fail(db, *, now):
        raise RuntimeError("raw connection detail")

    monkeypatch.setattr(expected_reports, "expected_report_problems", fail)
    results = report.health(None)
    assert results[0] == row()
    assert results[1]["name"] == "campaign-release-check"
    assert "raw connection detail" not in str(results)


@pytest.mark.parametrize(
    "status, body, healthy",
    [
        (200, '{"ok":true}', True),
        (503, '{"ok":false}', False),
        (200, '{"ok":1}', False),
        (200, "private details", False),
        (None, "", False),
    ],
)
def test_missing_railway_monitor_gets_independent_github_warning(
    monkeypatch, status, body, healthy
):
    import httpx

    calls = fake_environment(monkeypatch, [row(status="succeeded")], [])
    monkeypatch.setenv(
        "GITHUB_WORKFLOW_REF",
        "alethical-org/alethical/.github/workflows/source-record-refresh.yml@refs/heads/main",
    )

    def check(url, **kwargs):
        assert url == "https://api.alethical.com/record-updates/health"
        if not status:
            raise httpx.ConnectError("private details")
        return httpx.Response(status, text=body)

    monkeypatch.setattr(httpx, "get", check)
    assert report.main() == 0
    assert ("record-monitor-unavailable" in str(calls)) == (not healthy)
    assert "private details" not in str(calls)


def test_temporary_monitor_failure_recovers_before_notifying(monkeypatch):
    import httpx

    monkeypatch.setenv(
        "GITHUB_WORKFLOW_REF",
        "alethical-org/alethical/.github/workflows/source-record-refresh.yml@refs/heads/main",
    )
    outcomes = iter(
        [
            httpx.Response(503),
            httpx.Response(502),
            httpx.Response(200, json={"ok": True}),
        ]
    )
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: next(outcomes))
    waits = []
    monkeypatch.setattr(report.time, "sleep", waits.append)
    assert report.monitor_problems() == []
    assert waits == [20, 20]


def test_board_outage_names_only_known_lists_and_never_repeats_remote_details():
    entry = row(
        "campaign-discovery",
        finding={
            "status": "board_list_broken",
            "unread_lists": {
                "candidate-reports": "board_view_broken",
                "pcf-reports": "private text",
                "private action": "unreadable",
            },
        },
    )
    body = report.packet([entry])[0]
    assert "candidate-reports" in body and "pcf-reports" in body
    assert "private" not in body
    assert "does not mean no reports were filed" in body
    entry["finding"]["unread_lists"] = None
    assert "candidate-reports" not in report.packet([entry])[0]


def test_disputes_count_bills_on_sweeps_and_individual_votes_on_vote_checks():
    finding = {
        "status": "review_required",
        "corrections": {"rejected": 2},
        "stages": [
            {
                "stage": "bill sweep",
                "failed_checks": ["94-2026-SF10 roll call: disputed"],
            }
        ],
    }
    body = "\n".join(report.finding_lines(finding))
    assert "94-2026-SF10" in body
    assert "2 bills" in body and "2 saved roll call" not in body
    assert "did not finish" not in body
    body = "\n".join(report.finding_lines({"corrections": {"rejected": 2}}))
    assert "2 saved roll call" in body


def test_discovery_review_only_describes_finished_work_and_counts_affected_bills():
    finding = {
        "corrections": {"rejected": 2},
        "stages": [
            {
                "stage": "bill discovery",
                "failed_checks": ["94-2026-SF10 roll call: disputed"],
            }
        ],
    }
    body = report.packet([row("bills-discovery-0942026", finding=finding)])[0]
    assert "did not finish" not in body
    assert "2 bills have disputed votes" in body


def test_the_same_roll_call_has_one_alert_key_across_collectors():
    item = {
        "bill_key": "94-2026-SF10",
        "action_number": 3,
        "bill_action_id": "11111111-0000-0000-0000-000000000001",
        "check": "94-2026-SF10 roll call 3: disputed",
    }
    rows = [
        row(
            name,
            finding={
                "status": "review_required",
                "corrections": {"rejected": 1},
                "rejected_roll_calls": [item],
                "finding_key": name,
            },
        )
        for name in ("votes", "bills-0942026", "bills-discovery-0942026")
    ]
    for entry in rows:
        assert report.problem_keys([entry]) == report.problem_keys(rows)
    assert len(report.problem_keys(rows)) == 1
    body = report.packet(rows)[0]
    assert body.count(item["check"]) == 1
    assert "1 roll call needs review" in body
    mixed = report.packet([*rows, row("zz-maps", status="failed")])[0]
    assert "\n\n## Roll calls\n\n- 1 roll call needs review." in mixed
    assert mixed.index("zz-maps") < mixed.index("## Roll calls")
    assert mixed.count(item["check"]) == 1

    failure = deepcopy(rows[2])
    failure["status"] = "failed"
    failure["finding"]["stages"] = [
        {"stage": "bill discovery", "failed_checks": ["source read failed"]}
    ]
    assert len(report.problem_keys([rows[0], failure])) == 2
    assert "did not finish" in report.packet([rows[0], failure])[0]


def test_same_bill_and_action_number_can_hold_two_roll_calls():
    from alethical.pipeline.roll_call_review import review_finding, review_item

    records = [
        review_item(
            {
                "bill_key": "94-2026-SF10",
                "action_number": 3,
                "bill_action_id": f"11111111-0000-0000-0000-00000000000{index}",
                "acting_chamber": chamber,
                "reason": "official member name did not resolve: Jane Q. Senator",
            }
        )
        for index, chamber in enumerate(("house", "senate"), start=1)
    ]
    finding = review_finding(records, "bill discovery")
    item = row("bills-discovery-0942026", finding=finding)
    assert len(report.problem_keys([item])) == 2
    body = report.packet([item])[0]
    assert "2 roll calls need review" in body
    assert "House roll call 3" in body
    assert "Senate roll call 3" in body
    assert "Jane" not in body


def test_large_mixed_review_fits_the_runner_report_and_flags_an_overflow():
    from uuid import UUID

    from alethical.pipeline.roll_call_review import review_finding, review_item

    exact = [
        review_item(
            {
                "bill_key": f"94-2026-SF{number}",
                "action_number": 123456,
                "bill_action_id": str(UUID(int=number)),
                "vote_event_id": str(UUID(int=number + 1000)),
                "acting_chamber": "senate",
                "reason": "a" * 80,
            }
        )
        for number in range(1000, 1350)
    ]
    legacy = [
        {"bill_key": f"94-2026-SF{number}", "check": "a" * 80}
        for number in range(2000, 2350)
    ]
    finding = review_finding([*exact, *legacy], "bill discovery")
    assert len(json.dumps(finding, sort_keys=True).encode()) < 128 * 1024
    assert finding["corrections"]["rejected"] == len(exact)
    body = report.packet([row("bills-discovery-0942026", finding=finding)])[0]
    assert "At least 200 roll calls need review" in body
    assert "roll-call-review:more:" in body


def test_current_board_outage_reports_partial_coverage_without_claiming_no_filings():
    finding = {
        "status": "incomplete",
        "lists_read": 3,
        "stages": [{"stage": "lists", "failed_checks": ["pcf-reports: unreadable"]}],
    }
    entry = row("campaign-discovery", status="failed", finding=finding)
    body, _, alert = report.packet([entry])
    assert alert and "3 of 6 Board lists" in body and "pcf-reports" in body
    assert "does not mean no reports were filed" in body
    for invalid in [True, 6, -1, "private"]:
        finding["lists_read"] = invalid
        assert "of 6 Board lists" not in report.packet([entry])[0]


def test_no_private_donor_review_claim_without_a_current_receipt():
    for status in ("review_required", "failed"):
        entry = row("donor-proof-preparation", status=status, finding=None)
        body, _, alert = report.packet([entry])
        assert alert and "ready for review" not in body
        assert "No new private bundle confirmed" in body
