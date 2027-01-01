"""Keep Alethical's tools supported, consistent, and checked without paid services."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "check_technology_health.py"
_spec = importlib.util.spec_from_file_location("check_technology_health", SCRIPT)
check_technology_health = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_technology_health)


@pytest.fixture(autouse=True)
def verified_runtime_for_scanner_unit_tests(monkeypatch):
    monkeypatch.setattr(
        check_technology_health, "verify_pillow_exception", lambda root: True
    )
    monkeypatch.setattr(
        check_technology_health, "upstream_fix_installed", lambda root: False
    )


def test_current_repository_has_consistent_versions_and_update_coverage() -> None:
    # Saved versions and update coverage are checked as of the recorded
    # major-tool review date. Approaching support deadlines and an overdue
    # review are calendar facts that the monthly `--online` workflow reports;
    # they must not fail the required pull-request gate on a fixed date.
    reviewed_on = check_technology_health.capability_review_date(ROOT)
    assert reviewed_on is not None
    assert check_technology_health.find_local_problems(ROOT, today=reviewed_on) == []


def test_unpinned_deployment_command_is_reported(tmp_path: Path) -> None:
    workflow = tmp_path / ".github" / "workflows"
    workflow.mkdir(parents=True)
    (workflow / "railway-deploy.yml").write_text(
        "run: npx --yes @railway/cli up --ci\n", encoding="utf-8"
    )

    problems = check_technology_health.find_unpinned_commands(tmp_path)

    assert problems == [
        ".github/workflows/railway-deploy.yml:1: @railway/cli has no saved version"
    ]


def test_unversioned_uv_install_is_reported(tmp_path: Path) -> None:
    workflow = tmp_path / ".github" / "workflows"
    workflow.mkdir(parents=True)
    (workflow / "check.yaml").write_text(
        """steps:
  - uses: astral-sh/setup-uv@v9.0.0
    with:
      enable-cache: true
""",
        encoding="utf-8",
    )

    assert check_technology_health.check_uv_versions(tmp_path) == [
        ".github/workflows/check.yaml:2: uv has no saved version"
    ]


def test_mismatched_uv_versions_are_reported(tmp_path: Path) -> None:
    workflow = tmp_path / ".github" / "workflows"
    workflow.mkdir(parents=True)
    (workflow / "check.yml").write_text(
        """steps:
  - uses: astral-sh/setup-uv@v9.0.0
    with:
      version: 0.12.5
  - uses: astral-sh/setup-uv@v9.0.0
    with:
      version: 0.12.6
""",
        encoding="utf-8",
    )

    problems = check_technology_health.check_uv_versions(tmp_path)

    assert len(problems) == 1
    assert "uv has 2 different saved versions" in problems[0]
    assert "0.12.5" in problems[0]
    assert "0.12.6" in problems[0]


def test_uv_public_release_follows_monthly_update_policy(
    monkeypatch, tmp_path: Path
) -> None:
    workflow = tmp_path / ".github" / "workflows"
    workflow.mkdir(parents=True)
    (workflow / "technology-health.yml").write_text(
        """steps:
  - uses: astral-sh/setup-uv@c771a70e6277c0a99b617c7a806ffedaca235ff9 # v9.0.0
    with:
      version: 0.12.5
""",
        encoding="utf-8",
    )
    uv_pin = next(
        pin for pin in check_technology_health.REGISTRY_PINS if pin.name == "uv"
    )
    monkeypatch.setattr(
        check_technology_health, "_latest_registry_version", lambda pin: "0.12.6"
    )

    routine, major = check_technology_health.check_registry_versions(tmp_path)

    assert "uv: 0.12.5 saved, 0.12.6 available" in routine
    assert not any(item.startswith("uv:") for item in major)
    assert uv_pin.registry == "github-release"

    monkeypatch.setattr(
        check_technology_health, "_latest_registry_version", lambda pin: "0.13.0"
    )
    routine, major = check_technology_health.check_registry_versions(tmp_path)

    assert not any(item.startswith("uv:") for item in routine)
    assert "uv: 0.12.5 saved, 0.13.0 available" in major


def test_inconsistent_pnpm_versions_are_reported(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text(
        json.dumps({"packageManager": "pnpm@10.33.0"}), encoding="utf-8"
    )
    app = tmp_path / "apps" / "frontend"
    app.mkdir(parents=True)
    (app / "package.json").write_text(
        json.dumps({"packageManager": "pnpm@10.34.0"}), encoding="utf-8"
    )

    problems = check_technology_health.check_version_group(
        tmp_path, check_technology_health.PNPM_VERSION
    )

    assert len(problems) == 1
    assert "pnpm has 2 different saved versions" in problems[0]
    assert "10.33.0" in problems[0]
    assert "10.34.0" in problems[0]


def test_support_window_warns_six_months_before_end() -> None:
    support = check_technology_health.SupportWindow(
        name="Example runtime",
        version="4",
        support_ends=date(2027, 1, 1),
        official_url="https://example.com/releases",
    )

    assert check_technology_health.check_support_window(support, today=date(2026, 7, 5))
    assert not check_technology_health.check_support_window(
        support, today=date(2026, 7, 4)
    )


def test_capability_review_becomes_due_after_100_days() -> None:
    assert check_technology_health.capability_review_due(
        reviewed_on=date(2026, 1, 1), today=date(2026, 4, 11)
    )
    assert not check_technology_health.capability_review_due(
        reviewed_on=date(2026, 1, 1), today=date(2026, 4, 10)
    )


def javascript_report(advisories: dict | None = None) -> dict:
    return {
        "advisories": advisories or {},
        "metadata": {"totalDependencies": 1},
    }


def image_size_advisory() -> dict:
    return {
        "severity": "high",
        "module_name": "image-size",
        "patched_versions": "<0.0.0",
        "findings": [
            {
                "version": "1.2.1",
                "paths": ["apps__frontend>expo>@expo/metro>metro>image-size"],
            }
        ],
    }


def test_only_recorded_unfixable_javascript_findings_are_ignored() -> None:
    known = javascript_report(
        {
            "GHSA-w3rx-r6r6-pgpr": image_size_advisory(),
            "GHSA-5p2g-fcmc-qvqq": image_size_advisory(),
        }
    )
    assert (
        check_technology_health.javascript_audit_problems(
            known, today=date(2026, 9, 18)
        )
        == []
    )

    known["advisories"]["GHSA-new-risk"] = {"severity": "high"}
    assert check_technology_health.javascript_audit_problems(
        known, today=date(2026, 9, 18)
    ) == ["GHSA-new-risk (high)"]


@pytest.mark.parametrize("severity", ["info", "low", "moderate", "high", "critical"])
def test_every_javascript_severity_blocks_release(severity: str) -> None:
    report = javascript_report({"GHSA-new-risk": {"severity": severity}})
    assert check_technology_health.javascript_audit_problems(report) == [
        f"GHSA-new-risk ({severity})"
    ]


def forge_advisory() -> dict:
    return {
        "github_advisory_id": "GHSA-86w9-cpqp-85rv",
        "module_name": "node-forge",
        "severity": "high",
        "vulnerable_versions": "<=1.4.0",
        "patched_versions": "<0.0.0",
        "findings": [
            {"version": "1.4.0", "paths": ["apps__frontend>expo>@expo/cli>node-forge"]}
        ],
    }


def braces_advisory() -> dict:
    return {
        "github_advisory_id": check_technology_health.BRACES_ADVISORY,
        "module_name": "braces",
        "severity": "high",
        "vulnerable_versions": "<=3.0.3",
        "patched_versions": "<0.0.0",
        "findings": [
            {
                "version": "3.0.3",
                "paths": [check_technology_health.BRACES_BUILD_PATH],
            }
        ],
    }


def test_braces_finding_requires_the_exact_installed_repair() -> None:
    report = javascript_report({"braces": braces_advisory()})
    assert check_technology_health.javascript_audit_problems(report) == [
        "GHSA-vfj7-8cjw-p6xm (high)"
    ]
    assert (
        check_technology_health.javascript_audit_problems(report, braces_repaired=True)
        == []
    )
    report["advisories"]["other"] = {"severity": "low"}
    assert check_technology_health.javascript_audit_problems(
        report, braces_repaired=True
    ) == ["other (low)"]


def test_source_map_old_version_has_no_local_repair_exception() -> None:
    report = javascript_report(
        {
            "source-map": {
                "github_advisory_id": "GHSA-68fv-2mgg-jv7q",
                "module_name": "source-map-js",
                "severity": "high",
                "vulnerable_versions": ">=1.0.0 <1.2.2",
                "patched_versions": ">=1.2.2",
                "findings": [
                    {
                        "version": "1.2.1",
                        "paths": ["apps__frontend>jsdom>css-tree>source-map-js"],
                    }
                ],
            }
        }
    )
    assert check_technology_health.javascript_audit_problems(
        report, braces_repaired=True
    ) == ["GHSA-68fv-2mgg-jv7q (high)"]


@pytest.mark.parametrize("failure", ["install", "repair", "timeout"])
def test_source_map_install_or_behavior_failure_blocks_release(
    monkeypatch, failure
) -> None:
    def run(command, root):
        if command == ["pnpm", "audit", "--json"]:
            return subprocess.CompletedProcess(
                command,
                0,
                json.dumps(javascript_report({})),
                "",
            )
        if command[0] == "uvx":
            requirements = Path(command[command.index("--requirement") + 1]).read_text()
            report = {
                "dependencies": [
                    {"name": name, "version": version, "vulns": []}
                    for name, version in (
                        line.split("==") for line in requirements.splitlines()
                    )
                ]
            }
            return subprocess.CompletedProcess(command, 0, json.dumps(report), "")
        status = 0
        if failure == "install" and command[:2] == ["pnpm", "install"]:
            status = 1
        if command == ["node", "apps/frontend/scripts/check-source-map-security.mjs"]:
            status = 2 if failure == "timeout" else int(failure == "repair")
        return subprocess.CompletedProcess(command, status, "", "")

    monkeypatch.setattr(check_technology_health, "_run", run)
    problems = check_technology_health.run_security_audits(ROOT)
    expected = (
        "The JavaScript security repair installation failed"
        if failure == "install"
        else "The installed source-map-js security checks did not pass"
    )
    assert expected in problems


@pytest.mark.parametrize(
    "change", ["id", "module", "version", "path", "fixed", "range", "severity"]
)
def test_braces_repair_cannot_accept_changed_findings(change: str) -> None:
    advisory = braces_advisory()
    if change == "id":
        advisory["github_advisory_id"] = "GHSA-other"
    elif change == "module":
        advisory["module_name"] = "other"
    elif change == "version":
        advisory["findings"][0]["version"] = "3.0.2"
    elif change == "path":
        advisory["findings"][0]["paths"].append("apps__frontend>braces")
    elif change == "fixed":
        advisory["patched_versions"] = ">=3.0.4"
    elif change == "range":
        advisory["vulnerable_versions"] = "<=3.0.4"
    else:
        advisory["severity"] = "critical"
    assert check_technology_health.javascript_audit_problems(
        javascript_report({"braces": advisory}), braces_repaired=True
    )


def deepmerge_advisory() -> dict:
    return {
        "github_advisory_id": check_technology_health.DEEPMERGE_ADVISORY,
        "module_name": "deepmerge",
        "severity": "low",
        "vulnerable_versions": ">=4.2.0 <=4.3.1",
        "patched_versions": "<0.0.0",
        "findings": [
            {
                "version": "4.3.1",
                "paths": [check_technology_health.DEEPMERGE_BUILD_PATH],
            }
        ],
    }


def test_deepmerge_finding_requires_the_exact_installed_repair() -> None:
    report = javascript_report({"deepmerge": deepmerge_advisory()})
    assert check_technology_health.javascript_audit_problems(report) == [
        "GHSA-gcqx-w48m-w2h4 (low)"
    ]
    assert check_technology_health.javascript_audit_problems(
        report, braces_repaired=True
    ) == ["GHSA-gcqx-w48m-w2h4 (low)"]
    assert (
        check_technology_health.javascript_audit_problems(
            report, deepmerge_repaired=True
        )
        == []
    )
    report["advisories"]["other"] = {"severity": "low"}
    assert check_technology_health.javascript_audit_problems(
        report, deepmerge_repaired=True
    ) == ["other (low)"]


@pytest.mark.parametrize(
    "change", ["id", "module", "version", "path", "fixed", "range", "severity"]
)
def test_deepmerge_repair_cannot_accept_changed_findings(change: str) -> None:
    advisory = deepmerge_advisory()
    if change == "id":
        advisory["github_advisory_id"] = "GHSA-other"
    elif change == "module":
        advisory["module_name"] = "other"
    elif change == "version":
        advisory["findings"][0]["version"] = "4.3.0"
    elif change == "path":
        advisory["findings"][0]["paths"].append("apps__frontend>deepmerge")
    elif change == "fixed":
        advisory["patched_versions"] = ">=4.3.2"
    elif change == "range":
        advisory["vulnerable_versions"] = ">=4.2.0 <=4.3.2"
    else:
        advisory["severity"] = "moderate"
    assert check_technology_health.javascript_audit_problems(
        javascript_report({"deepmerge": advisory}), deepmerge_repaired=True
    )


@pytest.mark.parametrize("repair_passes", [True, False])
def test_deepmerge_repair_check_decides_whether_its_finding_blocks_release(
    monkeypatch, repair_passes: bool
) -> None:
    def run(command, root):
        if command == ["pnpm", "audit", "--json"]:
            report = javascript_report({"deepmerge": deepmerge_advisory()})
            return subprocess.CompletedProcess(command, 1, json.dumps(report), "")
        if command[0] == "uvx":
            requirements = Path(command[command.index("--requirement") + 1]).read_text()
            report = {
                "dependencies": [
                    {"name": name, "version": version, "vulns": []}
                    for name, version in (
                        line.split("==") for line in requirements.splitlines()
                    )
                ]
            }
            return subprocess.CompletedProcess(command, 0, json.dumps(report), "")
        failed = not repair_passes and command == [
            "node",
            "apps/frontend/scripts/check-deepmerge-security.mjs",
        ]
        return subprocess.CompletedProcess(command, int(failed), "", "")

    monkeypatch.setattr(check_technology_health, "_run", run)
    problems = check_technology_health.run_security_audits(ROOT)
    blocked = {
        "The installed GHSA-gcqx-w48m-w2h4 repair did not pass",
        "GHSA-gcqx-w48m-w2h4 (low)",
    }
    if repair_passes:
        assert not blocked & set(problems)
    else:
        assert blocked <= set(problems)


@pytest.mark.parametrize(
    "advisory_id, severity",
    [
        ("GHSA-86w9-cpqp-85rv", "high"),
        ("GHSA-6qrw-m8cv-hcxf", "high"),
        ("GHSA-jc66-7q78-782g", "high"),
        ("GHSA-2vgq-wchc-25w7", "low"),
        ("GHSA-6889-vf6x-f3g5", "low"),
        ("GHSA-6cv4-p8m7-4r25", "moderate"),
        ("GHSA-j8rw-jp99-435v", "moderate"),
        ("GHSA-w4xr-hqv8-ch44", "moderate"),
    ],
)
def test_node_forge_findings_block_release(advisory_id: str, severity: str) -> None:
    advisory = forge_advisory()
    advisory["github_advisory_id"] = advisory_id
    advisory["severity"] = severity
    report = javascript_report({"forge": advisory})
    assert check_technology_health.javascript_audit_problems(report) == [
        f"{advisory_id} ({severity})"
    ]


@pytest.mark.parametrize("failure", ["install", "repair"])
def test_failed_install_or_repair_keeps_forge_release_blocked(
    monkeypatch, failure: str
) -> None:
    def run(command, root):
        if command == ["pnpm", "audit", "--json"]:
            return subprocess.CompletedProcess(
                command,
                1,
                json.dumps(javascript_report({"forge": forge_advisory()})),
                "",
            )
        if command[0] == "uvx":
            report = {
                "dependencies": [
                    {"name": name, "version": version, "vulns": []}
                    for name, version in check_technology_health.locked_python_packages(
                        ROOT
                    )
                ]
            }
            return subprocess.CompletedProcess(command, 0, json.dumps(report), "")
        status = int(
            (failure == "install" and command[0] == "pnpm")
            or (failure == "repair" and command[0] == "node")
        )
        return subprocess.CompletedProcess(command, status, "", "")

    monkeypatch.setattr(check_technology_health, "_run", run)
    problems = check_technology_health.run_security_audits(ROOT)
    assert "GHSA-86w9-cpqp-85rv (high)" in problems
    assert any("repair" in problem for problem in problems)


@pytest.mark.parametrize("change", ["fixed", "package", "version", "path", "expired"])
def test_image_size_exception_cannot_hide_changed_risk(change: str) -> None:
    advisory = image_size_advisory()
    today = date(2026, 9, 18)
    if change == "fixed":
        advisory["patched_versions"] = ">=2.0.3"
    elif change == "package":
        advisory["module_name"] = "reader-upload-parser"
    elif change == "version":
        advisory["findings"][0]["version"] = "2.0.2"
    elif change == "path":
        advisory["findings"][0]["paths"].append("apps__frontend>image-size")
    else:
        today = date(2026, 10, 18)
    assert check_technology_health.javascript_audit_problems(
        javascript_report({"GHSA-w3rx-r6r6-pgpr": advisory}), today=today
    )


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        {},
        {"error": "registry unavailable"},
        {"advisories": {}},
        {"advisories": [], "metadata": {"totalDependencies": 1}},
        {"advisories": {}, "metadata": {"totalDependencies": 0}},
        javascript_report({"GHSA-broken": {"severity": "unknown"}}),
    ],
)
def test_javascript_missing_or_invalid_coverage_fails_closed(payload) -> None:
    with pytest.raises(ValueError):
        check_technology_health.javascript_audit_problems(payload)


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        {},
        {"dependencies": []},
        {"dependencies": [{}]},
        {"dependencies": [{"name": "private", "skip_reason": "not found"}]},
        {"dependencies": [{"name": "example", "version": "1", "vulns": [{}]}]},
    ],
)
def test_python_missing_or_invalid_coverage_fails_closed(payload) -> None:
    with pytest.raises(ValueError):
        check_technology_health.python_audit_problems(payload)


def test_security_scan_uses_every_locked_python_group_without_installing_packages(
    monkeypatch,
) -> None:
    commands = []
    scanned = []

    def run(command, root):
        commands.append(command)
        if command[0] == "uvx":
            requirements = Path(command[command.index("--requirement") + 1]).read_text()
            result = {
                "dependencies": [
                    {"name": name, "version": version, "vulns": []}
                    for name, version in (
                        line.split("==") for line in requirements.splitlines()
                    )
                ]
            }
            scanned.extend(
                tuple(line.split("==")) for line in requirements.splitlines()
            )
            assert ";" not in requirements
        else:
            result = javascript_report()
        return subprocess.CompletedProcess(command, 0, json.dumps(result), "")

    monkeypatch.setattr(check_technology_health, "_run", run)
    assert check_technology_health.run_security_audits(ROOT) == []
    _, research, _ = check_technology_health.extra_security_inventory(ROOT)
    assert (
        set(scanned)
        == set(check_technology_health.locked_python_packages(ROOT)) | research
    )
    assert any(name == "pip" for name, _ in scanned)
    # A clean runner may have a newer patch than .python-version. Offline lock
    # validation must use the interpreter already running this security check.
    assert commands[0] == [
        "uv",
        "lock",
        "--check",
        "--offline",
        "--python",
        sys.executable,
    ]
    assert "--no-deps" in commands[1]
    assert "--disable-pip" in commands[1]


def test_alternate_python_versions_are_scanned_in_separate_complete_batches(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        check_technology_health,
        "extra_security_inventory",
        lambda root: ([], set(), []),
    )
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "example"\n')
    (tmp_path / "uv.lock").write_text("""
version = 1
[[package]]
name = "example"
version = "1"
source = { virtual = "." }
[[package]]
name = "colorama"
version = "0.4.5"
resolution-markers = ["sys_platform == 'win32'"]
source = { registry = "https://pypi.org/simple" }
[[package]]
name = "colorama"
version = "0.4.6"
source = { registry = "https://pypi.org/simple" }
[[package]]
name = "ruff"
version = "0.15.0"
source = { registry = "https://pypi.org/simple" }
""")
    workflow = tmp_path / ".github/workflows"
    workflow.mkdir(parents=True)
    (workflow / "technology-health.yml").write_text('PIP_AUDIT_VERSION: "2.10.1"\n')
    scanned = []

    def run(command, root):
        if command[0] == "uvx":
            text = Path(command[command.index("--requirement") + 1]).read_text()
            pairs = [tuple(line.split("==")) for line in text.splitlines()]
            assert len({name for name, _ in pairs}) == len(pairs)
            scanned.extend(pairs)
            report = {
                "dependencies": [
                    {"name": name, "version": version, "vulns": []}
                    for name, version in pairs
                ]
            }
        else:
            report = javascript_report()
        return subprocess.CompletedProcess(command, 0, json.dumps(report), "")

    monkeypatch.setattr(check_technology_health, "_run", run)
    assert check_technology_health.run_security_audits(tmp_path) == []
    assert sorted(scanned) == [
        ("colorama", "0.4.5"),
        ("colorama", "0.4.6"),
        ("ruff", "0.15.0"),
    ]


@pytest.mark.parametrize(
    "source",
    [
        '{ git = "https://example.com/code" }',
        "{}",
        '{ virtual = "." }',
        '{ registry = "https://private.example/simple" }',
    ],
)
def test_python_lock_rejects_unsupported_or_unidentified_sources(
    tmp_path: Path, source: str
) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "example"\n')
    (tmp_path / "uv.lock").write_text(f"""[[package]]
name = "unknown"
version = "1"
source = {source}
""")
    with pytest.raises(ValueError):
        check_technology_health.locked_python_packages(tmp_path)


def test_python_audit_fails_if_a_locked_package_is_missing_from_report() -> None:
    result = subprocess.CompletedProcess(
        [],
        0,
        json.dumps({"dependencies": [{"name": "ruff", "version": "1", "vulns": []}]}),
        "",
    )
    assert check_technology_health.security_audit_problems(
        result, "Python", expected_python={("ruff", "1"), ("colorama", "0.4.6")}
    )


@pytest.mark.parametrize("status", [1, 2])
def test_scanner_failure_cannot_pass_with_an_empty_valid_report(
    monkeypatch, status: int
) -> None:
    def run(command, root):
        if command[0] == "uv":
            return subprocess.CompletedProcess(command, 0, "", "")
        report = (
            {"dependencies": [{"name": "ruff", "version": "1", "vulns": []}]}
            if command[0] == "uvx"
            else javascript_report()
        )
        return subprocess.CompletedProcess(
            command, status, json.dumps(report), "failed"
        )

    monkeypatch.setattr(check_technology_health, "_run", run)
    problems = check_technology_health.run_security_audits(ROOT)
    assert any("Python" in problem for problem in problems)
    assert any("JavaScript" in problem for problem in problems)


def test_security_only_does_not_run_unrelated_maintenance(monkeypatch, capsys) -> None:
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--security-only"])
    monkeypatch.setattr(check_technology_health, "run_security_audits", lambda root: [])

    def unexpected(*args, **kwargs):
        pytest.fail("Security-only mode must not block on routine tool updates")

    monkeypatch.setattr(check_technology_health, "find_local_problems", unexpected)
    monkeypatch.setattr(check_technology_health, "check_registry_versions", unexpected)
    assert check_technology_health.main() == 0
    report = capsys.readouterr().out
    assert "GHSA-w3rx-r6r6-pgpr" in report
    assert "GHSA-5p2g-fcmc-qvqq" in report
    assert "2026-10-18" in report


@pytest.mark.parametrize("language", ["Python", "JavaScript"])
def test_scanner_broken_json_is_a_failed_check(language: str) -> None:
    result = subprocess.CompletedProcess([], 1, "registry unavailable", "")
    assert check_technology_health.security_audit_problems(result, language)


def test_python_vulnerabilities_are_reported_with_nonzero_scanner_status() -> None:
    report = {
        "dependencies": [
            {"name": "example", "version": "1", "vulns": [{"id": "GHSA-risk"}]}
        ]
    }
    result = subprocess.CompletedProcess([], 1, json.dumps(report), "")
    assert check_technology_health.security_audit_problems(result, "Python") == [
        "example 1: GHSA-risk"
    ]


def test_scanner_timeout_and_missing_binary_fail_closed(monkeypatch) -> None:
    for error in (FileNotFoundError(), subprocess.TimeoutExpired("pnpm", 180)):

        def fail(*args, **kwargs):
            raise error

        monkeypatch.setattr(subprocess, "run", fail)
        result = check_technology_health._run(["pnpm", "audit", "--json"], ROOT)
        assert check_technology_health.security_audit_problems(result, "JavaScript")


def test_required_changes_job_runs_security_without_path_filter() -> None:
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    trigger = workflow.split("on:\n", 1)[1].split("permissions:", 1)[0]
    assert "pull_request:" in trigger
    assert "merge_group:" in trigger
    assert "paths:" not in trigger
    changes = workflow.split("  changes:\n", 1)[1].split("  backend:\n", 1)[0]
    assert "--security-only" in changes
    security_step = changes.split(
        "- name: Check all locked Python and JavaScript packages for security problems",
        1,
    )[1].split("\n      - name:", 1)[0]
    assert "if:" not in security_step
    assert "continue-on-error:" not in changes


def test_monthly_workflow_uses_only_free_standard_checks() -> None:
    workflow = (ROOT / ".github/workflows/technology-health.yml").read_text(
        encoding="utf-8"
    )

    assert "cron:" in workflow
    assert "runs-on: ubuntu-latest" in workflow
    assert "python scripts/check_technology_health.py --online" in workflow
    assert 'cron: "41 13 * * 1"' in workflow
    assert "if: github.event.schedule != '41 13 * * 1'" in workflow
    assert "if: github.event.schedule == '41 13 * * 1'" in workflow
    assert "python scripts/check_technology_health.py --security-only" in workflow
    assert "openai" not in workflow.lower()
    assert "anthropic" not in workflow.lower()
    assert "larger-runner" not in workflow


def tracked_inventory_fixture(tmp_path: Path, files: dict[str, str]) -> None:
    subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True)
    for path, content in files.items():
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
    subprocess.run(["git", "-C", str(tmp_path), "add", "--", *files], check=True)


@pytest.mark.parametrize(
    "field",
    ["dependencies", "devDependencies", "optionalDependencies", "peerDependencies"],
)
def test_phone_publisher_dependency_cannot_return(tmp_path, field) -> None:
    tracked_inventory_fixture(
        tmp_path, {"package.json": json.dumps({field: {"eas-cli": "21.6.0"}})}
    )
    problems, _, _ = check_technology_health.extra_security_inventory(tmp_path)
    assert problems == [
        "package.json: eas-cli phone publishing is paused; remove its active dependency"
    ]


def test_phone_publisher_alias_cannot_hide_dependency(tmp_path) -> None:
    tracked_inventory_fixture(
        tmp_path,
        {
            "tools/package.json": '{"devDependencies":{"publisher":"npm:eas-cli@21.6.0"}}'
        },
    )
    assert check_technology_health.extra_security_inventory(tmp_path)[0]


def test_inventory_ignores_untracked_worktrees_and_deleted_manifest(tmp_path) -> None:
    tracked_inventory_fixture(
        tmp_path,
        {
            "package.json": '{"dependencies":{"expo":"57.0.0","react-native":"0.85.0"}}',
            "tools/package.json": '{"dependencies":{"eas-cli":"21.6.0"}}',
        },
    )
    (tmp_path / "tools/package.json").unlink()
    for path in (
        "node_modules/old/package.json",
        ".claude/worktrees/other/package.json",
    ):
        target = tmp_path / path
        target.parent.mkdir(parents=True)
        target.write_text('{"dependencies":{"eas-cli":"21.6.0"}}')
    assert check_technology_health.extra_security_inventory(tmp_path) == ([], set(), [])


def test_research_registry_pins_are_inventoried_without_installing_git_sources(
    tmp_path,
) -> None:
    tracked_inventory_fixture(
        tmp_path,
        {
            "package.json": "{}",
            "docs/"
            + "research/evidence/example/requirements.txt": "# replay tools\npip==25.3\nExample_Name==1.2.3\ntool @ git+https://github.com/example/tool.git@"
            + "a" * 40
            + "\n",
            "docs/" + "research/evidence/example/old-results.json": '{"pip":"25.3"}',
        },
    )
    problems, packages, manual = check_technology_health.extra_security_inventory(
        tmp_path
    )
    assert problems == []
    assert packages == {("pip", "25.3"), ("example-name", "1.2.3")}
    assert len(manual) == 1
    assert "outside the registry audit and requires manual source review" in manual[0]


@pytest.mark.parametrize(
    "requirement",
    [
        "pip>=25.3",
        "-r other.txt",
        "tool @ git+https://github.com/example/tool.git@main",
        "tool @ https://example.com/tool.whl",
        "pip==25.3; os_name == 'nt'",
    ],
)
def test_unsupported_research_inventory_fails_closed(tmp_path, requirement) -> None:
    tracked_inventory_fixture(
        tmp_path,
        {
            "package.json": "{}",
            "docs/" + "research/evidence/example/requirements.txt": requirement,
        },
    )
    with pytest.raises(ValueError, match="unsupported research requirement"):
        check_technology_health.extra_security_inventory(tmp_path)


@pytest.mark.parametrize("manifest", ["{invalid", "[]", '{"dependencies": []}'])
def test_unreadable_javascript_inventory_fails_closed(tmp_path, manifest) -> None:
    tracked_inventory_fixture(tmp_path, {"package.json": manifest})
    with pytest.raises(ValueError):
        check_technology_health.extra_security_inventory(tmp_path)


def test_inventory_cannot_read_a_symlink_outside_checkout(tmp_path) -> None:
    tracked_inventory_fixture(tmp_path, {"package.json": "{}"})
    (tmp_path / "package.json").unlink()
    (tmp_path / "package.json").symlink_to("/etc/hosts")
    with pytest.raises(ValueError, match="unsafe path"):
        check_technology_health.extra_security_inventory(tmp_path)


def test_git_inventory_failure_blocks_security_scan(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(
        check_technology_health,
        "_run",
        lambda command, root: subprocess.CompletedProcess(command, 1, "", ""),
    )
    assert (
        "The tracked JavaScript/research security inventory is unreadable or unsupported"
        in check_technology_health.run_security_audits(tmp_path)
    )


def decode_uri_advisory() -> dict:
    return {
        "github_advisory_id": check_technology_health.DECODE_URI_ADVISORY,
        "module_name": "decode-uri-component",
        "severity": "high",
        "vulnerable_versions": "<=0.5.0",
        "patched_versions": ">=0.5.1",
        "findings": [
            {"version": "0.5.0", "paths": [check_technology_health.DECODE_URI_PATH]}
        ],
    }


def test_decode_uri_finding_requires_an_installed_verified_backport() -> None:
    report = javascript_report({"decode": decode_uri_advisory()})
    assert check_technology_health.javascript_audit_problems(report) == [
        "GHSA-qr28-fpjm-wq7f (high)"
    ]
    assert (
        check_technology_health.javascript_audit_problems(
            report, decode_uri_repaired=True
        )
        == []
    )
    report["advisories"]["other"] = {"severity": "high"}
    assert check_technology_health.javascript_audit_problems(
        report, decode_uri_repaired=True
    ) == ["other (high)"]


@pytest.mark.parametrize(
    "change", ["id", "module", "version", "path", "fixed", "range", "severity"]
)
def test_decode_uri_repair_cannot_accept_changed_findings(change: str) -> None:
    advisory = decode_uri_advisory()
    if change == "id":
        advisory["github_advisory_id"] = "GHSA-other"
    elif change == "module":
        advisory["module_name"] = "other"
    elif change == "version":
        advisory["findings"][0]["version"] = "0.4.0"
    elif change == "path":
        advisory["findings"][0]["paths"].append("apps__frontend>decode-uri-component")
    elif change == "fixed":
        advisory["patched_versions"] = ">=0.5.2"
    elif change == "range":
        advisory["vulnerable_versions"] = "<=0.5.1"
    else:
        advisory["severity"] = "critical"
    assert check_technology_health.javascript_audit_problems(
        javascript_report({"decode": advisory}), decode_uri_repaired=True
    )


@pytest.mark.parametrize("repair_passes", [True, False])
def test_decode_uri_installed_check_decides_whether_its_finding_blocks_release(
    monkeypatch, repair_passes: bool
) -> None:
    def run(command, root):
        if command == ["pnpm", "audit", "--json"]:
            return subprocess.CompletedProcess(
                command,
                1,
                json.dumps(javascript_report({"decode": decode_uri_advisory()})),
                "",
            )
        if command[0] == "uvx":
            requirements = Path(command[command.index("--requirement") + 1]).read_text()
            report = {
                "dependencies": [
                    {"name": name, "version": version, "vulns": []}
                    for name, version in (
                        line.split("==") for line in requirements.splitlines()
                    )
                ]
            }
            return subprocess.CompletedProcess(command, 0, json.dumps(report), "")
        failed = not repair_passes and command == [
            "node",
            "apps/frontend/scripts/check-decode-uri-security.mjs",
        ]
        return subprocess.CompletedProcess(command, int(failed), "", "")

    monkeypatch.setattr(check_technology_health, "_run", run)
    problems = check_technology_health.run_security_audits(ROOT)
    blocked = {
        "The installed GHSA-qr28-fpjm-wq7f repair did not pass",
        "GHSA-qr28-fpjm-wq7f (high)",
    }
    if repair_passes:
        assert not blocked & set(problems)
    else:
        assert blocked <= set(problems)


def minimatch_advisory() -> dict:
    return {
        "github_advisory_id": check_technology_health.MINIMATCH_ADVISORY,
        "module_name": "minimatch",
        "severity": "low",
        "vulnerable_versions": ">=11.0.6 <=11.0.9",
        "patched_versions": ">=11.0.10",
        "findings": [
            {
                "version": "11.0.9",
                "paths": ["apps__frontend>expo>@expo/cli>glob>minimatch"],
            }
        ],
    }


def test_minimatch_repair_rejects_superseded_advisory_range() -> None:
    advisory = minimatch_advisory()
    advisory["vulnerable_versions"] = "<11.0.10"
    assert check_technology_health.javascript_audit_problems(
        javascript_report({"mm": advisory})
    ) == ["GHSA-3924-r96c-gp9w (low)"]


def test_minimatch_finding_blocks_release_even_on_patched_builds() -> None:
    report = javascript_report({"mm": minimatch_advisory()})
    assert check_technology_health.javascript_audit_problems(report) == [
        "GHSA-3924-r96c-gp9w (low)"
    ]


def test_retired_glob_and_minimatch_backports_classify_nothing() -> None:
    retired = {
        "glob": {
            "github_advisory_id": "GHSA-3g3m-2fjr-6pw4",
            "module_name": "glob",
            "severity": "moderate",
            "vulnerable_versions": ">=9.0.0 <13.0.7",
            "patched_versions": ">=13.0.7",
            "findings": [
                {"version": "13.0.6", "paths": ["apps__frontend>expo>@expo/cli>glob"]}
            ],
        },
        "mm": {
            "github_advisory_id": "GHSA-g3hv-75wg-m249",
            "module_name": "minimatch",
            "severity": "moderate",
            "vulnerable_versions": ">=7.0.0 <11.0.1",
            "patched_versions": ">=11.0.1",
            "findings": [
                {
                    "version": "10.2.5",
                    "paths": ["apps__frontend>expo>@expo/cli>glob>minimatch"],
                }
            ],
        },
    }
    assert check_technology_health.javascript_audit_problems(
        javascript_report(retired)
    ) == ["GHSA-3g3m-2fjr-6pw4 (moderate)", "GHSA-g3hv-75wg-m249 (moderate)"]


@pytest.mark.parametrize(
    "change", ["id", "module", "version", "path", "fixed", "range", "severity"]
)
def test_minimatch_repair_cannot_accept_changed_findings(change: str) -> None:
    advisory = minimatch_advisory()
    if change == "id":
        advisory["github_advisory_id"] = "GHSA-other"
    elif change == "module":
        advisory["module_name"] = "other"
    elif change == "version":
        advisory["findings"][0]["version"] = "11.0.8"
    elif change == "path":
        advisory["findings"][0]["paths"].append("apps__frontend>minimatch")
    elif change == "fixed":
        advisory["patched_versions"] = ">=99.0.0"
    elif change == "range":
        advisory["vulnerable_versions"] = "<99.0.0"
    else:
        advisory["severity"] = "critical"
    assert check_technology_health.javascript_audit_problems(
        javascript_report({"mm": advisory}),
    )


def _audit_run(advisories: dict, failing_script: str | None):
    def run(command, root):
        if command == ["pnpm", "audit", "--json"]:
            status = 1 if advisories else 0
            return subprocess.CompletedProcess(
                command, status, json.dumps(javascript_report(advisories)), ""
            )
        if command[0] == "uvx":
            report = {
                "dependencies": [
                    {"name": name, "version": version, "vulns": []}
                    for name, version in check_technology_health.locked_python_packages(
                        ROOT
                    )
                ]
            }
            return subprocess.CompletedProcess(command, 0, json.dumps(report), "")
        status = int(command == ["node", failing_script])
        return subprocess.CompletedProcess(command, status, "", "")

    return run


@pytest.mark.parametrize("repair_passes", [True, False])
def test_minimatch_installed_check_cannot_clear_any_finding(
    monkeypatch, repair_passes: bool
) -> None:
    advisory = minimatch_advisory()
    script = "apps/frontend/scripts/check-minimatch-security.mjs"
    monkeypatch.setattr(
        check_technology_health,
        "_run",
        _audit_run({"mm": advisory}, None if repair_passes else script),
    )
    problems = check_technology_health.run_security_audits(ROOT)
    finding = f"{advisory['github_advisory_id']} (low)"
    assert finding in problems
    failure = f"The installed {advisory['github_advisory_id']} repair did not pass"
    assert (failure in problems) is not repair_passes


@pytest.mark.parametrize("check_passes", [True, False])
def test_glob_behavior_check_failure_blocks_release(
    monkeypatch, check_passes: bool
) -> None:
    script = "apps/frontend/scripts/check-glob-security.mjs"
    monkeypatch.setattr(
        check_technology_health,
        "_run",
        _audit_run({}, None if check_passes else script),
    )
    problems = check_technology_health.run_security_audits(ROOT)
    blocked = "The installed glob security checks did not pass"
    assert (blocked in problems) is not check_passes


@pytest.mark.parametrize("check_passes", [True, False])
def test_css_what_behavior_check_failure_blocks_release(
    monkeypatch, check_passes: bool
) -> None:
    script = "apps/frontend/scripts/check-css-what-security.mjs"
    monkeypatch.setattr(
        check_technology_health,
        "_run",
        _audit_run({}, None if check_passes else script),
    )
    problems = check_technology_health.run_security_audits(ROOT)
    blocked = "The installed css-what security checks did not pass"
    assert (blocked in problems) is not check_passes


def test_picomatch_requires_its_installed_repair_and_exact_registry_finding(
    monkeypatch,
) -> None:
    health = check_technology_health
    finding = {
        "github_advisory_id": health.PICOMATCH_ADVISORY,
        "severity": "high",
        "module_name": "picomatch",
        "vulnerable_versions": "<=4.0.7",
        "patched_versions": "<0.0.0",
        "findings": [{"version": "4.0.7", "paths": [".>lint-staged>picomatch"]}],
        "overview": "Test advisory",
    }
    fingerprint = hashlib.sha256(
        json.dumps(finding, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    monkeypatch.setattr(health, "PICOMATCH_REPORT_SHA256", fingerprint)
    report = javascript_report({"pico": finding})
    blocked = [f"{health.PICOMATCH_ADVISORY} (high)"]
    assert health.javascript_audit_problems(report) == blocked
    assert health.javascript_audit_problems(report, picomatch_repaired=True) == []
    finding["overview"] = "Changed explanation"
    assert health.javascript_audit_problems(report, picomatch_repaired=True) == blocked
    finding["overview"] = "Test advisory"
    finding["patched_versions"] = ">=4.1.0"
    assert health.javascript_audit_problems(report, picomatch_repaired=True) == blocked
    finding["patched_versions"] = "<0.0.0"
    finding["findings"] = [
        *finding["findings"],
        {"version": "1.0.0", "paths": ["new"]},
    ]
    assert health.javascript_audit_problems(report, picomatch_repaired=True) == blocked


ORJSON_REPORT = {
    "dependencies": [
        {
            "name": "orjson",
            "version": "3.11.9",
            "vulns": [
                {
                    "id": "PYSEC-2026-4403",
                    "fix_versions": [],
                    "aliases": ["CVE-2026-111182", "GHSA-8w9h-qcf8-jg86"],
                },
                {
                    "id": "PYSEC-2026-4405",
                    "fix_versions": [],
                    "aliases": ["GHSA-xx49-6mph-j9xm", "CVE-2026-111189"],
                },
                {
                    "id": "PYSEC-2026-4406",
                    "fix_versions": [],
                    "aliases": ["GHSA-x24x-6cph-g679", "CVE-2026-120506"],
                },
            ],
        }
    ]
}


def test_recorded_orjson_findings_pass_only_when_the_exception_is_verified() -> None:
    assert check_technology_health.python_audit_problems(ORJSON_REPORT) == [
        "orjson 3.11.9: PYSEC-2026-4403",
        "orjson 3.11.9: PYSEC-2026-4405",
        "orjson 3.11.9: PYSEC-2026-4406",
    ]
    assert (
        check_technology_health.python_audit_problems(
            ORJSON_REPORT, orjson_exception_verified=True
        )
        == []
    )


@pytest.mark.parametrize(
    "change",
    [
        lambda d, v: v.update(id="PYSEC-2026-9999"),
        lambda d, v: v.update(fix_versions=["3.13.1"]),
        lambda d, v: v.update(aliases=["CVE-2026-111182"]),
        lambda d, v: d.update(version="3.13.0"),
    ],
)
def test_any_other_orjson_finding_still_fails(change) -> None:
    report = json.loads(json.dumps(ORJSON_REPORT))
    dependency = report["dependencies"][0]
    change(dependency, dependency["vulns"][0])
    assert check_technology_health.python_audit_problems(
        report, orjson_exception_verified=True
    )


def _orjson_tree(tmp_path: Path, lock: str, source: str = "") -> Path:
    (tmp_path / "uv.lock").write_text(lock, encoding="utf-8")
    (tmp_path / "alethical").mkdir()
    (tmp_path / "alethical" / "app.py").write_text(source, encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    return tmp_path


REVIEWED_LOCK = """
[[package]]
name = "oban"
version = "0.6.5"
dependencies = [{ name = "click" }, { name = "orjson" }]

[[package]]
name = "orjson"
version = "3.11.9"
"""


def test_orjson_exception_holds_on_the_reviewed_tree(tmp_path: Path) -> None:
    root = _orjson_tree(tmp_path, REVIEWED_LOCK, "import json\n")
    assert check_technology_health.verify_orjson_exception(
        root, today=date(2027, 1, 10)
    )


@pytest.mark.parametrize(
    ("lock", "source", "today"),
    [
        (REVIEWED_LOCK, "", date(2027, 1, 11)),
        (REVIEWED_LOCK, "from orjson import loads\n", date(2026, 12, 11)),
        (REVIEWED_LOCK.replace("0.6.5", "0.7.0"), "", date(2026, 12, 11)),
        (REVIEWED_LOCK.replace('"3.11.9"', '"3.12.0"'), "", date(2026, 12, 11)),
        (
            REVIEWED_LOCK
            + '\n[[package]]\nname = "fastapi-extra"\nversion = "1"\n'
            + 'dependencies = [{ name = "orjson" }]\n',
            "",
            date(2026, 12, 11),
        ),
        ("not toml [", "", date(2026, 12, 11)),
    ],
)
def test_orjson_exception_closes_when_a_reviewed_condition_changes(
    tmp_path: Path, lock: str, source: str, today: date
) -> None:
    root = _orjson_tree(tmp_path, lock, source)
    assert not check_technology_health.verify_orjson_exception(root, today=today)


def test_current_repository_meets_the_orjson_exception_conditions() -> None:
    assert check_technology_health.verify_orjson_exception(
        ROOT, today=date(2026, 12, 11)
    )


def test_forge_repair_is_limited_to_exact_report_and_review_window(monkeypatch):
    check = check_technology_health
    assert len(check.FORGE_REPORTS) == 14
    finding = forge_advisory()
    finding.update(
        github_advisory_id=next(iter(check.FORGE_REPORTS)), patched_versions=">=1.5.0"
    )
    finding["findings"][0]["version"] = "1.4.5"
    report = javascript_report({"one": finding})
    day = date(2027, 1, 1)
    scan = check.javascript_audit_problems
    assert scan(report, today=day, forge_repaired=True)
    digest = hashlib.sha256(
        json.dumps(finding, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    monkeypatch.setitem(check.FORGE_REPORTS, finding["github_advisory_id"], digest)
    assert scan(report, today=day)
    assert not scan(report, today=day, forge_repaired=True)
    assert scan(report, today=date(2027, 1, 4), forge_repaired=True)
    finding["findings"][0]["paths"].append("unknown")
    assert scan(report, today=day, forge_repaired=True)


def test_imagemath_repair_requires_all_runtime_guards(tmp_path):
    check = check_technology_health
    assert check.verify_imagemath_repair(ROOT)
    for filename in check.IMAGEMATH_GUARDS:
        target = tmp_path / filename
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes((ROOT / filename).read_bytes())
    assert check.verify_imagemath_repair(tmp_path)
    for filename in check.IMAGEMATH_GUARDS:
        target = tmp_path / filename
        target.write_text("pass")
        assert not check.verify_imagemath_repair(tmp_path)
        target.unlink()
        assert not check.verify_imagemath_repair(tmp_path)
        target.write_bytes((ROOT / filename).read_bytes())


def test_imagemath_guard_only_covers_the_single_unfixed_advisory(monkeypatch):
    check = check_technology_health
    finding = {
        "id": "CVE-2026-137940",
        "aliases": ["GHSA-rr9w-vmjp-9cg9"],
        "fix_versions": [],
    }
    dep = {"name": "pillow", "version": "13.0.0", "vulns": [finding]}
    report = {"dependencies": [dep]}
    scan = check.python_audit_problems
    assert scan(report, pillow_exception_verified=True)
    assert scan(report, imagemath_repaired=True)
    digest = hashlib.sha256(
        json.dumps(finding, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    monkeypatch.setattr(check, "IMAGEMATH_REPORT", digest)
    assert scan(report)
    assert not scan(report, imagemath_repaired=True)
    dep["version"] = "13.0.1"
    assert scan(report, imagemath_repaired=True)
    dep["version"] = "13.0.0"
    for key, value in [
        ("aliases", ["another"]),
        ("id", "other"),
        ("fix_versions", ["13.0.1"]),
        ("description", "changed"),
    ]:
        dep["vulns"] = [dict(finding, **{key: value})]
        assert scan(report, imagemath_repaired=True)
