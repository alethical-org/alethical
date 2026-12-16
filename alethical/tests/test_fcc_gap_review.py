"""The scheduler can catch up without hiding a single unresolved FCC file."""

from copy import deepcopy
from hashlib import sha256
import json

import pytest

from scripts import refresh_fcc_records as adapter


def key(file_id, facility="28010"):
    return sha256(f"{facility}/{file_id}".encode()).hexdigest()


KNOWN = {key("first"): "http_401", key("second"): "no_public_link"}


def refused(file_id, error):
    return dict(
        kind="file",
        status="unavailable",
        facility_id="28010",
        details={"file_id": file_id, "name": "private file name"},
        error=error,
    )


def scan():
    return {
        "collection": {
            "scan_id": "this-scan",
            "status": "incomplete",
            "listed_files": 13,
            "files_unavailable": 2,
            "files_unchanged": 11,
            "tracked": dict.fromkeys(KNOWN, "unavailable"),
        },
        "backlog": dict(downloads=0, second_copies=0, readings=0),
        "source_gaps": 2,
        "reading_gaps": 0,
        "reading_operational_failures": 0,
        "gaps": {
            "latest_scan_id": "this-scan",
            "source_failures": [
                refused("first", "FCCFetchError: HTTP 401"),
                refused(
                    "second", "FCC lists this record without a public download link"
                ),
            ],
        },
        "errors": {},
        "mirror": {},
        "extraction": {},
        "coverage": {"latest_scan": {"id": "this-scan"}},
        "status": "current_with_gaps",
        "needs_attention": False,
    }


def test_reviewed_refusals_are_never_reported_as_complete():
    code, result = adapter.outcome(scan(), 0, KNOWN)
    assert (code, result["status"]) == (0, "current_with_gaps")
    assert result["source_gaps"] == result["source_gap_review"]["acknowledged"] == 2
    assert "first" not in json.dumps(result) and "private" not in json.dumps(result)


@pytest.mark.parametrize(
    "case",
    [
        "new",
        "station",
        "changed",
        "private",
        "duplicate",
        "short",
        "missing",
        "wrong_scan",
        "coverage_scan",
        "bad_count",
        "missing_phase",
        "regression",
        "attention",
        "reading",
        "unknown_status",
    ],
)
def test_each_uncertain_or_new_failure_stays_visible(case):
    report = scan()
    failures = report["gaps"]["source_failures"]
    if case == "new":
        failures[0]["details"]["file_id"] = "private replacement"
    if case == "station":
        failures[0]["facility_id"] = "23079"
    if case == "changed":
        failures[0]["error"] = "FCCFetchError: HTTP 403"
    if case == "private":
        failures[0]["error"] = "private reply"
    if case == "duplicate":
        failures[1] = deepcopy(failures[0])
    if case == "short":
        failures.pop()
    if case == "missing":
        del report["gaps"]["source_failures"]
    if case == "wrong_scan":
        report["gaps"]["latest_scan_id"] = "prior-scan"
    if case == "coverage_scan":
        report["coverage"]["latest_scan"]["id"] = "prior-scan"
    if case == "bad_count":
        report["collection"]["files_unavailable"] = 1
    if case == "missing_phase":
        del report["extraction"]
    if case == "regression":
        report["collection"]["tracked"][key("first")] = "regressed"
    if case == "attention":
        report["needs_attention"] = True
    if case == "reading":
        report["reading_gaps"] = 1
    if case == "unknown_status":
        report["collection"]["status"] = "complete"
    code, result = adapter.outcome(report, 0, KNOWN)
    assert code in (1, 2)
    assert "private" not in json.dumps(result)


def test_finding_changes_with_same_count_replacement_but_not_order():
    report = scan()
    failures = report["gaps"]["source_failures"]
    failures[0]["details"]["file_id"] = "new"
    first = adapter.outcome(report, 0, KNOWN)[1]["finding_key"]
    failures.reverse()
    assert first == adapter.outcome(report, 0, KNOWN)[1]["finding_key"]
    failures[1]["details"]["file_id"] = "another"
    assert first != adapter.outcome(report, 0, KNOWN)[1]["finding_key"]


@pytest.mark.parametrize("phase", ["mirror", "extraction"])
def test_operational_failure_trumps_all_acknowledgements(phase):
    report = scan()
    report[phase]["failed"] = 1
    assert adapter.outcome(report, 1, KNOWN)[0] == 1


def test_missing_record_cannot_pass_for_recovery_and_deferred_work_resumes():
    report = scan()
    files = report["collection"]
    report["gaps"]["source_failures"].pop()
    files["files_unavailable"] = report["source_gaps"] = 1
    files["listed_files"] = 12
    del files["tracked"][key("second")]
    code, result = adapter.outcome(report, 0, KNOWN)
    assert code == 2 and result["source_gap_review"]["not_seen"] == 1
    files["listed_files"] = 13
    files["tracked"][key("second")] = "deferred"
    files["files_deferred"] = report["backlog"]["downloads"] = 1
    report.update(needs_attention=True, status="needs_attention")
    assert adapter.outcome(report, 1, KNOWN)[0] == 75
    files["tracked"][key("second")] = "stored"
    files["files_deferred"] = report["backlog"]["downloads"] = 0
    files["files_stored"] = 1
    report.update(needs_attention=False, status="current_with_gaps")
    assert adapter.outcome(report, 0, KNOWN)[0] == 0
    report["gaps"]["source_failures"].clear()
    report.update(status="current", source_gaps=0)
    files.update(files_unavailable=0, status="complete", files_stored=2)
    assert adapter.outcome(report, 0, KNOWN)[0] == 2
    files["tracked"][key("first")] = "stored"
    assert adapter.outcome(report, 0, KNOWN)[0] == 0


def test_manifest_has_narrow_reasons_and_rejects_duplicates(tmp_path):
    manifest = adapter.acknowledged_gaps()
    assert list(manifest.values()).count("http_401") == 4
    assert list(manifest.values()).count("no_public_link") == 5
    path = tmp_path / "review.json"
    row = {"key": key("x"), "reason": "http_401"}
    for entries in ([row, row], [{**row, "reason": "http_500"}]):
        path.write_text(json.dumps({"gaps": entries}))
        with pytest.raises(ValueError):
            adapter.acknowledged_gaps(path)


def test_archive_total_and_current_listing_total_have_separate_meanings():
    report = scan()
    report["coverage"]["retained_file_records"] = 21
    _, finding = adapter.outcome(report, 0, KNOWN)
    assert finding["retained_file_records"] == 21
    assert finding["collection"]["listed_files"] == 13


def test_cli_summary_keeps_counts_and_no_private_observations(
    monkeypatch, tmp_path, capsys
):
    def refresh(command, *, cwd, stdout):
        assert stdout == adapter.subprocess.DEVNULL
        assert "--shared-source-budget" in command
        adapter.Path(command[-1]).write_text(json.dumps(scan()))
        return adapter.subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(adapter, "ROOT", tmp_path)
    monkeypatch.setattr(adapter, "acknowledged_gaps", lambda: KNOWN)
    monkeypatch.setattr(adapter.sys, "argv", ["run", "--target", "local"])
    monkeypatch.setattr(adapter.subprocess, "run", refresh)
    assert adapter.main() == 0
    log = capsys.readouterr().out
    assert log == (tmp_path / "fcc-refresh-report.json").read_text()
    result = json.loads(log)
    assert result["source_gaps"] == 2 and result["status"] == "current_with_gaps"
    assert not any(
        value in log
        for value in ("private", "first", 'second"', "FCCFetchError", *KNOWN)
    )
