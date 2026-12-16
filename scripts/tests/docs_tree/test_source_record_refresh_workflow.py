"""The direct App route keeps the collector's existing request and access checks."""

import json
import os
import re
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
WORKFLOW = ROOT / ".github/workflows/source-record-refresh.yml"


@pytest.fixture
def jobs():
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]


def test_only_first_named_app_dispatches_skip_main_planning(jobs):
    plan = jobs["plan"]["if"]
    assert "github.ref == 'refs/heads/main'" in plan
    assert "!(github.event_name == 'workflow_dispatch'" in plan
    assert "github.actor_id == '347571867' && github.run_attempt == '1'" in plan
    assert "!inputs.verify" in plan
    expression = re.search(
        r"contains\(fromJSON\('(\[.*?\])'\), inputs.job\)", plan, re.S
    )
    assert expression
    admitted = json.loads(expression[1])
    assert len(admitted) == len(set(admitted))
    assert {
        "notices",
        "votes",
        "campaign-rechecks",
        "campaign-release",
        "source-clearing",
        "bills-0952027",
    } <= set(admitted)
    assert "fcc" not in admitted
    assert all(re.fullmatch(r"[a-z0-9-]+", name) for name in admitted)


def test_direct_dispatch_reuses_the_same_collector_and_keeps_reporting(jobs):
    collect = jobs["collect"]
    assert collect["needs"] == "plan"
    assert "needs.plan.result == 'skipped'" in collect["if"]
    assert "needs.plan.result == 'success'" in collect["if"]
    assert "format('[{0}]', toJSON(inputs.job))" in collect["strategy"]["matrix"]["job"]
    assert collect["concurrency"] == {
        "group": "${{ matrix.job == 'fcc' && 'production-fcc-political-files' || format('source-record-{0}', matrix.job) }}",
        "cancel-in-progress": False,
    }
    recheck = next(step for step in collect["steps"] if step.get("id") == "direct-due")
    assert recheck["if"] == "needs.plan.result == 'skipped'"
    source = next(
        step for step in collect["steps"] if "VERIFY_FLAG" in step.get("env", {})
    )
    install = next(
        step for step in collect["steps"] if "apt-get update" in step.get("run", "")
    )
    for step in (source, install):
        assert (
            step["if"]
            == "needs.plan.result != 'skipped' || steps.direct-due.outputs.due == 'true'"
        )
    assert source["env"] == {
        "SOURCE_JOB": "${{ matrix.job }}",
        "VERIFY_FLAG": "${{ inputs.verify && '--force' || '' }}",
    }
    assert (
        source["run"]
        == 'uv run python scripts/refresh_public_records.py --target production --job "$SOURCE_JOB" $VERIFY_FLAG'
    )
    assert jobs["health"]["needs"] == jobs["fcc-report"]["needs"] == ["plan", "collect"]
    assert "needs.plan.result == 'success'" in jobs["fcc-report"]["if"]
    assert "always()" in jobs["health"]["if"]
    for name in ("plan", "collect", "health", "fcc-report"):
        assert "github.ref == 'refs/heads/main'" in jobs[name]["if"]


@pytest.mark.parametrize(
    ("listed", "exit_code", "expected"),
    (
        ('["campaign-money","notices"]', 0, "due=true\n"),
        ('["campaign-money"]', 0, "due=false\n"),
        ("[]", 0, "due=false\n"),
        ('["NOTICES"]', 0, "due=false\n"),
        ('["notices-extra"]', 0, "due=false\n"),
        ('{"notices":true}', 1, ""),
        ('["notices",7]', 1, ""),
        ("", 1, ""),
        ('["notices"]\n[]', 1, ""),
        ("bad source planner output", 1, ""),
        ("[]", 2, ""),
    ),
)
def test_direct_collector_rechecks_due_without_forcing(
    jobs, tmp_path, listed, exit_code, expected
):
    step = next(
        step for step in jobs["collect"]["steps"] if step.get("id") == "direct-due"
    )
    mock_uv = tmp_path / "uv"
    mock_uv.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$@" > "$ARGUMENTS"\n'
        'if [ "$MOCK_EXIT" = 2 ]; then exit "$MOCK_EXIT"; fi\n'
        'printf "%s\\n" "$LISTED_JOBS"\n',
        encoding="utf-8",
    )
    mock_uv.chmod(0o700)
    arguments, output = tmp_path / "arguments", tmp_path / "output"
    result = subprocess.run(
        ["bash", "-eo", "pipefail", "-c", step["run"]],
        env={
            "PATH": f"{tmp_path}{os.pathsep}{os.defpath}",
            "ARGUMENTS": str(arguments),
            "GITHUB_OUTPUT": str(output),
            "LISTED_JOBS": listed,
            "MOCK_EXIT": str(exit_code),
            "SOURCE_JOB": "notices",
        },
        capture_output=True,
        check=False,
        text=True,
    )
    assert (result.returncode == 0) == bool(expected)
    assert (output.read_text() if output.exists() else "") == expected
    assert arguments.read_text().splitlines() == [
        "run",
        "python",
        "scripts/refresh_public_records.py",
        "--target",
        "production",
        "--due",
        "--job",
        "notices",
    ]
