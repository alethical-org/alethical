#!/usr/bin/env python3
"""Adapt the existing bounded FCC collector to durable source deadlines."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from alethical.pipeline.fcc_archive import file_key  # noqa: E402
from alethical.pipeline.fcc_refresh import acknowledged_gaps  # noqa: E402

#: Matches the ``fcc`` job's ``review_exit`` in alethical/pipeline/record_refresh.py.
REVIEW = 2
REASONS = {
    "FCC lists this record without a public download link": "no_public_link",
    "FCCFetchError: HTTP 401": "http_401",
}


def source_gap_review(report, acknowledged):
    """Require exact evidence for every refusal and every tracked record."""
    collection = report["collection"]
    gaps = report.get("gaps", {})
    scan = collection.get("scan_id")
    failures = gaps.get("source_failures")
    tracked = collection.get("tracked", {})
    valid = (
        bool(scan)
        and scan == gaps.get("latest_scan_id")
        and scan == (report.get("coverage", {}).get("latest_scan") or {}).get("id")
        and isinstance(failures, list)
        and len(failures)
        == report["source_gaps"]
        == collection.get("files_unavailable", 0)
        and set(tracked) == set(acknowledged)
        and set(tracked.values()) <= {"stored", "unchanged", "deferred", "unavailable"}
    )
    matched = set()
    reasons = []
    for row in failures or []:
        if not isinstance(row, dict):
            valid = False
            continue
        facility = row.get("facility_id")
        record = (row.get("details") or {}).get("file_id")
        error = row.get("error")
        key = file_key(facility, record)
        reason = REASONS.get(error)
        reasons.append((key, error))
        if (
            row.get("kind") == "file"
            and row.get("status") == "unavailable"
            and reason
            and acknowledged.get(key) == reason
            and tracked.get(key) == "unavailable"
        ):
            matched.add(key)
    # Never count a duplicate, missing row, truncated list or deferred download
    # as evidence that a file was recovered. A later refusal after recovery is new.
    valid &= len(matched) == report["source_gaps"]
    valid &= matched == {k for k, v in tracked.items() if v == "unavailable"}
    for status in ("stored", "unchanged", "deferred"):
        count = sum(v == status for v in tracked.values())
        valid &= count <= collection.get("files_" + status, 0)
    states = ("stored", "unchanged", "deferred", "unavailable", "failed")
    valid &= collection.get("listed_files") == sum(
        collection.get("files_" + s, 0) for s in states
    )
    valid &= collection.get("files_deferred", 0) == report["backlog"]["downloads"]
    # A new failure with unchanged totals needs a new alert. Never put provider
    # text, file IDs or unknown fields in public completion evidence.
    evidence = json.dumps(
        [
            sorted(reasons),
            sorted(set(acknowledged) - set(tracked)),
            report["reading_gaps"],
        ]
    )
    return {
        "verified": bool(valid),
        "acknowledged": len(matched),
        "not_seen": len(set(acknowledged) - set(tracked)),
        "deferred": sum(v == "deferred" for v in tracked.values()),
    }, hashlib.sha256(evidence.encode()).hexdigest()[:16]


def outcome(report, code, acknowledged=None):
    """A bounded pass with backlog never claims complete source coverage."""
    if not isinstance(report, dict):
        raise ValueError("FCC report unavailable")
    counts = {}
    for section in ("collection", "backlog"):
        value = report.get(section)
        if not isinstance(value, dict):
            raise ValueError("FCC completion counts are missing")
        counts[section] = {
            key: number
            for key, number in value.items()
            if isinstance(key, str) and type(number) is int and number >= 0
        }
    if not {"downloads", "second_copies", "readings"} <= counts["backlog"].keys():
        raise ValueError("FCC backlog counts are missing")
    for key in ("source_gaps", "reading_gaps", "reading_operational_failures"):
        number = report.get(key)
        if type(number) is not int or number < 0:
            raise ValueError("FCC gap counts are missing")
        counts[key] = number
    coverage = report.get("coverage")
    if isinstance(coverage, dict):
        retained = coverage.get("retained_file_records")
        if type(retained) is int and retained >= 0:
            counts["retained_file_records"] = retained
    # Our own failures fail the turn. Files the FCC lists but does not serve, or
    # serves without readable text, are source gaps: the turn is checked, the gap
    # report keeps them open for review, and the next pass retries them.
    failed = (
        bool(report.get("errors"))
        or code not in (0, 1)
        or bool(counts["reading_operational_failures"])
    )
    failed |= any(
        counts["collection"].get(k, 0) for k in ("folders_failed", "files_failed")
    )
    failed |= any(
        report.get(section, {}).get("failed", 0) for section in ("mirror", "extraction")
    )
    failed |= report["collection"].get("status") not in {
        "complete",
        "limited",
        "incomplete",
    }
    backlog = any(counts["backlog"].values())
    failed |= any(
        not isinstance(report.get(phase), dict)
        for phase in ("errors", "mirror", "extraction", "coverage")
    )
    if failed:
        counts["status"] = "failed"
        return 1, counts
    review, finding_key = source_gap_review(
        report, acknowledged_gaps() if acknowledged is None else acknowledged
    )
    counts["source_gap_review"] = review
    expected = (
        "incomplete"
        if counts["source_gaps"]
        else ("limited" if counts["backlog"]["downloads"] else "complete")
    )
    gaps = (
        not review["verified"]
        or bool(counts["reading_gaps"])
        or report["collection"].get("status") != expected
        or code != int(backlog)
        or report.get("needs_attention") is not backlog
        or report.get("status")
        != (
            "needs_attention"
            if backlog
            else "current_with_gaps"
            if counts["source_gaps"]
            else "current"
        )
    )
    if gaps:
        counts["status"] = "review_required"
        counts["finding_key"] = finding_key
        return REVIEW, counts
    counts["status"] = (
        "continuing"
        if backlog
        else ("current_with_gaps" if counts["source_gaps"] else "complete")
    )
    return (75 if backlog else 0), counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=("local", "production"), required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "fcc-refresh-report.json"
        command = [
            sys.executable,
            str(ROOT / "scripts/fcc_political_files.py"),
            "refresh",
            "--target",
            "prod" if args.target == "production" else "dev",
            "--shared-source-budget",
            "--workers",
            "3",
            "--max-files",
            "1000",
            "--mirror-limit",
            "2500",
            "--extract-limit",
            "1000",
            "--summary",
            str(path),
        ]
        result = subprocess.run(command, cwd=ROOT, stdout=subprocess.DEVNULL)
        try:
            code, finding = outcome(json.loads(path.read_text()), result.returncode)
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            code, finding = 1, {"status": "failed", "report_available": False}
        finding["needs_attention"] = code != 0
        (ROOT / "fcc-refresh-report.json").write_text(
            json.dumps(finding, sort_keys=True) + "\n"
        )
        print(json.dumps(finding, sort_keys=True))
        return code


if __name__ == "__main__":
    raise SystemExit(main())
