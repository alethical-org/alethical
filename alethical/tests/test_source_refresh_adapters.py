"""Source adapters retain incomplete coverage and never expose arbitrary logs."""

from copy import deepcopy

import pytest

from scripts.refresh_fcc_records import outcome


BASE = {
    "collection": {
        "status": "complete",
        "listed_files": 20,
        "scan_id": "current-scan",
        "files_unchanged": 20,
        "files_failed": 0,
        "folders_failed": 0,
    },
    "backlog": {"downloads": 0, "second_copies": 0, "readings": 0},
    "source_gaps": 0,
    "reading_gaps": 0,
    "reading_operational_failures": 0,
    "needs_attention": False,
    "errors": {},
    "status": "current",
    "coverage": {"latest_scan": {"id": "current-scan"}},
    "gaps": {"latest_scan_id": "current-scan", "source_failures": []},
    "mirror": {},
    "extraction": {},
}


def test_fcc_complete_is_complete_only_with_full_counts():
    code, finding = outcome(BASE, 0, acknowledged={})
    assert code == 0 and finding["status"] == "complete"
    with pytest.raises(ValueError):
        outcome({"needs_attention": False}, 0)


def test_bounded_fcc_backlog_is_continuation_not_source_success():
    report = deepcopy(BASE)
    report["backlog"]["downloads"] = 10
    report["needs_attention"] = True
    report["collection"].update(status="limited", files_deferred=10, files_unchanged=10)
    report["status"] = "needs_attention"
    report["collection"]["provider_error"] = "private provider response"
    code, finding = outcome(report, 1, acknowledged={})
    assert code == 75 and finding["status"] == "continuing"
    assert "provider_error" not in finding["collection"]


@pytest.mark.parametrize(
    "change, expected",
    [
        ("source_gaps", 2),
        ("reading_gaps", 2),
        ("reading_operational_failures", 1),
        ("phase", 1),
    ],
)
def test_fcc_gaps_or_failed_phases_cannot_be_hidden_by_backlog(change, expected):
    """FCC-side gaps ask for review; our own failures fail. Neither claims progress."""
    report = deepcopy(BASE)
    report["backlog"]["downloads"] = 10
    report["needs_attention"] = True
    if change == "phase":
        report["errors"] = {"mirror": "ExceptionName"}
    else:
        report[change] = 1
    assert outcome(report, 1)[0] == expected


def test_fcc_files_the_source_does_not_serve_are_reviewed_not_failed():
    report = deepcopy(BASE)
    report["collection"].update(status="incomplete", files_unavailable=9)
    report["source_gaps"] = 9
    report["needs_attention"] = True
    code, finding = outcome(report, 1)
    assert code == 2 and finding["status"] == "review_required"


def test_workflow_rollout_preserves_fallback_clocks_and_one_fcc_queue():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    for file, family in (
        ("campaign-money-refresh.yml", "campaign"),
        ("campaign-money-notices.yml", "notices"),
        ("vote-backfill.yml", "legislative"),
        ("fcc-political-files.yml", "fcc"),
    ):
        body = (root / ".github/workflows" / file).read_text()
        assert "  schedule:" in body
        assert (
            f"!contains(fromJSON(vars.SOURCE_REFRESH_FAMILIES || '[]'), '{family}')"
            in body
        )
    shared = (root / ".github/workflows/source-record-refresh.yml").read_text()
    assert (
        "ALETHICAL_SOURCE_REFRESH_FAMILIES: ${{ vars.SOURCE_REFRESH_FAMILIES || '[]' }}"
        in shared
    )
    assert "'production-fcc-political-files'" in shared
    assert "SOURCE_REFRESH_BILL_EMBEDDINGS_APPROVED == 'true'" in shared
    installer = "scripts/install_source_document_tools.sh"
    assert f'bash {installer} "$SOURCE_JOB"' in shared
    assert (
        f"bash {installer} fcc"
        in (root / ".github/workflows/fcc-political-files.yml").read_text()
    )
    assert "poppler-utils tesseract-ocr" in (root / installer).read_text()
