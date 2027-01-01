#!/usr/bin/env python3
"""Check the whole development toolchain without changing it or spending money."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import tomllib
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple


ROOT = Path(__file__).resolve().parents[1]
CAPABILITY_GUIDE = Path("docs/operations/technology-health.md")
CAPABILITY_REVIEW_PATTERN = re.compile(
    r"<!-- last-major-tool-review: (\d{4}-\d{2}-\d{2}) -->"
)
KNOWN_JAVASCRIPT_EXCEPTIONS = {
    "GHSA-5p2g-fcmc-qvqq",
    "GHSA-w3rx-r6r6-pgpr",
}
# The reviewed build-only path has no patched upstream release. Any new path,
# version, available fix, or overdue review closes this narrow exception.
IMAGE_SIZE_REVIEW_EXPIRES = date(2026, 10, 18)
IMAGE_SIZE_BUILD_PATH = "apps__frontend>expo>@expo/metro>metro>image-size"
FORGE_ADVISORY = "GHSA-86w9-cpqp-85rv"
PICOMATCH_ADVISORY = "GHSA-fc5q-39xc-vjpf"
# orjson has no fixed release for these 3 warnings (every version through 3.13.0
# is affected). Only oban, the internal job runner, uses orjson, on job details our
# code builds and on database notifications only our own database users can send,
# so no outside input reaches it. A new orjson or oban version, another package
# depending on orjson, our own code importing it, a named fix, a changed warning
# or the review date closes this exception.
ORJSON_REVIEWED_VERSION = "3.11.9"
ORJSON_REVIEWED_USER = ("oban", "0.6.5")
ORJSON_REVIEW_EXPIRES = date(2027, 1, 10)
ORJSON_ADVISORIES = {
    "PYSEC-2026-4403": {"CVE-2026-111182", "GHSA-8w9h-qcf8-jg86"},
    "PYSEC-2026-4405": {"CVE-2026-111189", "GHSA-xx49-6mph-j9xm"},
    "PYSEC-2026-4406": {"CVE-2026-120506", "GHSA-x24x-6cph-g679"},
}
# Hash the complete advisory including the paths and the upstream revision.
PICOMATCH_REPORT_SHA256 = (
    "dec51f05c31600aff4398f0618cf8a2d8801a240f3b90079bcd4c8518dfb0828"
)
MINIMATCH_ADVISORY = "GHSA-3924-r96c-gp9w"
# Issue 3285. Bind the full registry records, including each version, path and
# publisher reference, to the installed source proof. An updated report blocks.
FORGE_REVIEW_END = date(2027, 1, 3)
FORGE_REPORTS = {
    "GHSA-2c5r-wgj8-9fr5": "6e10f56671c41d439631059d2df1ab2d127df8710068297b1dd72d9b67e3fe81",
    "GHSA-4f24-j528-49r3": "5d4ac4a5e193b12f79e1e92eae35e8090da52f59384776d327481b2799667ed2",
    "GHSA-54mv-5qqw-jjmg": "d8355ea3a12bb60765333790c4c76328d63e8a345676db22b05fe460e671fefc",
    "GHSA-6jp5-wpxx-g65c": "d17c1ff2d88e3094489b20cb45503f8504cf2fd770083a44470537a011944bc4",
    "GHSA-7v6x-962f-pq9p": "3dd8bb8f19bb6fba057d95821248a15977e699e371a5dc5781aec4a43947ffeb",
    "GHSA-8vcw-c7rf-mfwq": "76524f9ef2e3a385723df7933d876e15e2b31e138a280eddcad3562e08ea2604",
    "GHSA-9qhm-wq3j-j774": "3789559fe290ec36a4207ff77961a80e94518d3ec6ded6ed4349b34b893972ec",
    "GHSA-cr65-7wx4-q5vw": "7d8f1b860529111cb6e94c82667c53351008bbe3634d2d7cad3f678a2ff90da1",
    "GHSA-gf9w-p28v-g2cc": "1eaebbf180d8629d097416699800fbd440a94b135a622e384c963e242d1a56eb",
    "GHSA-j9p8-jr9h-jf4f": "b974728d384224c4a630ab95e2b1faba6a5ada6c48df12b0460603eb3d16073d",
    "GHSA-q5xr-2c22-5qfr": "7ed907c93e60bd309beeae50e41df684492668758387fd6b5fabd432f970b296",
    "GHSA-v27q-xm59-5w47": "9bcaf9dd88e944988e76b47579477872247cd3d7805c571869947c1cc8e720c0",
    "GHSA-w9q8-q27m-pgqx": "dc35b787d1f26132cfee5dd013b162e8ce34215a8c0aeb0d5def9c780cdaa6fe",
    "GHSA-wh4r-fjr5-fj52": "9af7a393457350b402d984607f8755226bae6e8cc6a18740a62086061bcc2a27",
}
IMAGEMATH_REPORT = "58467c2670fcc7e9f5401ebaa469999dca68d914ea861f7d1f3ae4a8b6f028fd"
IMAGEMATH_GUARDS = {
    "alethical/__init__.py": "799968e42d86d7648f04704a812d787b7e5352cc7457a7880b6e643ca40c01fa",
    "alethical/pipeline/election_source_image_reader.py": "814218155cd3a8418a54b741c7ea6c408aa9d43f3d73a0e280e9c1c1f2dfaf24",
    "scripts/national_fcc_collect.py": "1c523336abeb58e7e6ebe1fffa12354b98699079fda0cd039d01b306d6744745",
    "scripts/national_fcc_objects.py": "a80ffe0b8d4655ecad2ae2d99358f6b43a8b0ae48f4ecc0b1a96ce6b21e30a45",
}
BRACES_ADVISORY = "GHSA-vfj7-8cjw-p6xm"
BRACES_BUILD_PATH = (
    "apps__frontend>expo>@expo/cli>@expo/metro-file-map>micromatch>braces"
)
DECODE_URI_ADVISORY = "GHSA-qr28-fpjm-wq7f"
DECODE_URI_PATH = "apps__frontend>@react-navigation/native>@react-navigation/core>query-string>decode-uri-component"
DEEPMERGE_ADVISORY = "GHSA-gcqx-w48m-w2h4"
DEEPMERGE_BUILD_PATH = "apps__frontend>expo>@expo/config>deepmerge"


class VersionSource(NamedTuple):
    path: str
    pattern: str


class VersionGroup(NamedTuple):
    name: str
    sources: tuple[VersionSource, ...]
    kept_parts: int | None = None


class SupportWindow(NamedTuple):
    name: str
    version: str
    support_ends: date
    official_url: str


class RegistryPin(NamedTuple):
    name: str
    source: VersionSource
    registry: str
    package: str
    policy: str = "semver"


PNPM_VERSION = VersionGroup(
    "pnpm",
    (
        VersionSource("package.json", r'"packageManager"\s*:\s*"pnpm@([^"\s]+)"'),
        VersionSource(
            "apps/frontend/package.json",
            r'"packageManager"\s*:\s*"pnpm@([^"\s]+)"',
        ),
        VersionSource("docker-compose.yml", r"corepack prepare pnpm@([0-9.]+)"),
        VersionSource(
            ".github/workflows/ci.yml",
            r"name: Set up pnpm.*?\n\s+with:\n\s+version:\s*[\"']?([0-9.]+)",
        ),
    ),
)
NODE_VERSION = VersionGroup(
    "Node.js",
    (
        VersionSource("docker-compose.yml", r"image:\s*node:([0-9]+)"),
        VersionSource(".github/workflows/ci.yml", r"node-version:\s*[\"']?([0-9]+)"),
        VersionSource(
            ".github/workflows/railway-deploy.yml",
            r"node-version:\s*[\"']?([0-9]+)",
        ),
        VersionSource(
            ".github/workflows/vercel-deploy.yml",
            r"node-version:\s*[\"']?([0-9]+)",
        ),
        VersionSource(
            ".github/workflows/traffic-token-expiry.yml",
            r"node-version:\s*[\"']?([0-9]+)",
        ),
    ),
    1,
)
PYTHON_VERSION = VersionGroup(
    "Python",
    (
        VersionSource(".python-version", r"([0-9]+\.[0-9]+)"),
        VersionSource("Dockerfile.backend", r"uv:python([0-9]+\.[0-9]+)"),
        VersionSource(
            ".github/workflows/ci.yml", r"python-version:\s*[\"']([0-9]+\.[0-9]+)"
        ),
        VersionSource(
            ".github/workflows/home-hero-card-facts.yml",
            r"python-version:\s*[\"']([0-9]+\.[0-9]+)",
        ),
    ),
    2,
)
POSTGRES_VERSION = VersionGroup(
    "PostgreSQL",
    (
        VersionSource("docker-compose.yml", r"pgvector/pgvector:pg([0-9]+)"),
        VersionSource(".github/workflows/ci.yml", r"pgvector/pgvector:pg([0-9]+)"),
        VersionSource(".github/workflows/migrate.yml", r"pgvector/pgvector:pg([0-9]+)"),
    ),
    1,
)
RUFF_VERSION = VersionGroup(
    "Ruff",
    (
        VersionSource("justfile", r"uvx ruff@([0-9.]+)"),
        VersionSource(".github/workflows/ci.yml", r"uvx ruff@([0-9.]+)"),
        VersionSource("lint-staged.config.mjs", r"ruff@([0-9.]+)"),
        VersionSource("scripts/local_checks.py", r"ruff@([0-9.]+)"),
        VersionSource("pyproject.toml", r"ruff==([0-9.]+)"),
    ),
)
TY_VERSION = VersionGroup(
    "Ty",
    (
        VersionSource("justfile", r"uvx ty@([0-9.]+)"),
        VersionSource(".github/workflows/ci.yml", r"uvx ty@([0-9.]+)"),
        VersionSource("scripts/local_checks.py", r"ty@([0-9.]+)"),
    ),
)
VERSION_GROUPS = (
    PNPM_VERSION,
    NODE_VERSION,
    PYTHON_VERSION,
    POSTGRES_VERSION,
    RUFF_VERSION,
    TY_VERSION,
)

SUPPORT_WINDOWS = (
    SupportWindow(
        "Node.js",
        "22",
        date(2027, 4, 30),
        "https://nodejs.org/en/about/previous-releases",
    ),
    SupportWindow(
        "Python",
        "3.12",
        date(2028, 10, 31),
        "https://devguide.python.org/versions/",
    ),
    SupportWindow(
        "PostgreSQL",
        "17",
        date(2029, 11, 8),
        "https://www.postgresql.org/support/versioning/",
    ),
)

REGISTRY_PINS = (
    RegistryPin(
        "uv",
        VersionSource(
            ".github/workflows/technology-health.yml",
            r"uses:\s*astral-sh/setup-uv@[^\n]*\n\s*with:\s*\n\s*version:\s*[\"']?([0-9.]+)",
        ),
        "github-release",
        "astral-sh/uv",
    ),
    RegistryPin(
        "pnpm",
        VersionSource("package.json", r'"packageManager"\s*:\s*"pnpm@([^"\s]+)"'),
        "npm",
        "pnpm",
    ),
    RegistryPin(
        "Ruff",
        VersionSource("justfile", r"uvx ruff@([0-9.]+)"),
        "pypi",
        "ruff",
    ),
    RegistryPin(
        "Ty",
        VersionSource("justfile", r"uvx ty@([0-9.]+)"),
        "pypi",
        "ty",
        "quarterly",
    ),
    RegistryPin(
        "pip-audit",
        VersionSource(
            ".github/workflows/technology-health.yml",
            r"PIP_AUDIT_VERSION:\s*[\"']?([0-9.]+)",
        ),
        "pypi",
        "pip-audit",
    ),
    RegistryPin(
        "Railway command-line tool",
        VersionSource(
            ".github/workflows/railway-deploy.yml",
            r"@railway/cli@([0-9.]+)",
        ),
        "npm",
        "@railway/cli",
    ),
    RegistryPin(
        "Vercel command-line tool",
        VersionSource(".github/workflows/vercel-deploy.yml", r"vercel@([0-9.]+)"),
        "npm",
        "vercel",
    ),
)


def _normalise(version: str, kept_parts: int | None) -> str:
    if kept_parts is None:
        return version
    return ".".join(version.split(".")[:kept_parts])


def _source_versions(root: Path, source: VersionSource) -> list[str]:
    path = root / source.path
    if not path.exists():
        return []
    return re.findall(source.pattern, path.read_text(encoding="utf-8"), re.DOTALL)


def check_version_group(
    root: Path, group: VersionGroup, *, require_all: bool = False
) -> list[str]:
    found: dict[str, set[str]] = {}
    problems: list[str] = []
    for source in group.sources:
        versions = {
            _normalise(version, group.kept_parts)
            for version in _source_versions(root, source)
        }
        if not versions:
            if require_all:
                problems.append(f"{group.name} has no saved version in {source.path}")
            continue
        found[source.path] = versions

    all_versions = sorted(
        {version for versions in found.values() for version in versions}
    )
    if len(all_versions) > 1:
        details = ", ".join(
            f"{path}={','.join(sorted(versions))}" for path, versions in found.items()
        )
        problems.append(
            f"{group.name} has {len(all_versions)} different saved versions "
            f"({'; '.join(all_versions)}): {details}"
        )
    return problems


def find_unpinned_commands(root: Path) -> list[str]:
    problems = []
    workflows = root / ".github" / "workflows"
    if not workflows.exists():
        return problems
    for path in sorted(workflows.glob("*.yml")):
        for line_number, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), 1
        ):
            if line.lstrip().startswith("#"):
                continue
            for command, token in re.findall(
                r"\b(npx|uvx)(?:\s+--yes)?\s+([^\s]+)", line
            ):
                if token.startswith("@"):
                    pinned = token.count("@") >= 2 and bool(re.search(r"@[0-9]", token))
                else:
                    pinned = bool(re.search(r"@[0-9]", token))
                if not pinned:
                    shown = token.rstrip("\\")
                    problems.append(
                        f"{path.relative_to(root)}:{line_number}: {shown} has no saved version"
                    )
            match = re.search(r"\buses:\s+(\S+)", line)
            if (
                match
                and not match.group(1).startswith("./")
                and "@" not in match.group(1)
            ):
                problems.append(
                    f"{path.relative_to(root)}:{line_number}: {match.group(1)} has no saved version"
                )
    return problems


def saved_uv_versions(root: Path) -> list[tuple[str, int, str | None]]:
    """Return every setup-uv use with its line number and explicit uv version."""
    versions = []
    workflows = root / ".github" / "workflows"
    if not workflows.exists():
        return versions
    for path in sorted((*workflows.glob("*.yml"), *workflows.glob("*.yaml"))):
        lines = path.read_text(encoding="utf-8").splitlines()
        for index, line in enumerate(lines):
            if "uses: astral-sh/setup-uv@" not in line:
                continue
            indent = len(line) - len(line.lstrip())
            version = None
            for candidate in lines[index + 1 :]:
                candidate_indent = len(candidate) - len(candidate.lstrip())
                if candidate.lstrip().startswith("- ") and candidate_indent <= indent:
                    break
                match = re.match(r"\s*version:\s*[\"']?([0-9.]+)", candidate)
                if match:
                    version = match.group(1)
                    break
            versions.append((str(path.relative_to(root)), index + 1, version))
    return versions


def check_uv_versions(root: Path) -> list[str]:
    found = saved_uv_versions(root)
    problems = [
        f"{path}:{line}: uv has no saved version"
        for path, line, version in found
        if version is None
    ]
    versions = sorted({version for _, _, version in found if version is not None})
    if len(versions) > 1:
        details = ", ".join(
            f"{path}:{line}={version}"
            for path, line, version in found
            if version is not None
        )
        problems.append(
            f"uv has {len(versions)} different saved versions "
            f"({'; '.join(versions)}): {details}"
        )
    return problems


def check_dependabot_coverage(root: Path) -> list[str]:
    path = root / ".github" / "dependabot.yml"
    if not path.exists():
        return ["GitHub's automatic update setup is missing"]
    text = path.read_text(encoding="utf-8")
    found = set(re.findall(r"package-ecosystem:\s*([a-z-]+)", text))
    required = {"docker", "docker-compose", "github-actions", "npm", "uv"}
    return [
        f"GitHub's automatic update setup does not cover {ecosystem}"
        for ecosystem in sorted(required - found)
    ]


def capability_review_date(root: Path) -> date | None:
    path = root / CAPABILITY_GUIDE
    if not path.exists():
        return None
    match = CAPABILITY_REVIEW_PATTERN.search(path.read_text(encoding="utf-8"))
    return date.fromisoformat(match.group(1)) if match else None


def capability_review_due(reviewed_on: date, today: date) -> bool:
    return (today - reviewed_on).days >= 100


def check_support_window(support: SupportWindow, today: date) -> str | None:
    days = (support.support_ends - today).days
    if days > 180:
        return None
    if days < 0:
        return (
            f"{support.name} {support.version} lost support {-days} days ago "
            f"({support.official_url})"
        )
    return (
        f"{support.name} {support.version} loses support in {days} days "
        f"({support.official_url})"
    )


def find_local_problems(root: Path, *, today: date | None = None) -> list[str]:
    today = today or date.today()
    problems = []
    for group in VERSION_GROUPS:
        problems.extend(check_version_group(root, group, require_all=True))
    problems.extend(find_unpinned_commands(root))
    problems.extend(check_uv_versions(root))
    problems.extend(check_dependabot_coverage(root))
    for pin in REGISTRY_PINS:
        if not _source_versions(root, pin.source):
            problems.append(
                f"{pin.name} has no readable saved version in {pin.source.path}"
            )
    reviewed_on = capability_review_date(root)
    if reviewed_on is None:
        problems.append(
            f"{CAPABILITY_GUIDE} has no saved date for the last major-tool review"
        )
    elif capability_review_due(reviewed_on, today):
        problems.append(
            f"The major-tool review is {((today - reviewed_on).days)} days old; "
            "review new capabilities and removals now"
        )
    for support in SUPPORT_WINDOWS:
        problem = check_support_window(support, today)
        if problem:
            problems.append(problem)
    return problems


def _report_digest(record: dict) -> str:
    return hashlib.sha256(
        json.dumps(record, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def javascript_audit_problems(
    payload: dict,
    *,
    today: date | None = None,
    braces_repaired: bool = False,
    deepmerge_repaired: bool = False,
    decode_uri_repaired: bool = False,
    forge_repaired: bool = False,
    picomatch_repaired: bool = False,
) -> list[str]:
    today = today or datetime.now(timezone.utc).date()
    if not isinstance(payload, dict) or "error" in payload:
        raise ValueError("JavaScript audit did not return a report")
    advisories = payload.get("advisories")
    metadata = payload.get("metadata")
    if (
        not isinstance(advisories, dict)
        or not isinstance(metadata, dict)
        or type(metadata.get("totalDependencies")) is not int
        or metadata["totalDependencies"] <= 0
    ):
        raise ValueError("JavaScript audit did not report package coverage")
    problems = []
    for key, advisory in advisories.items():
        if not isinstance(advisory, dict) or advisory.get("severity") not in {
            "info",
            "low",
            "moderate",
            "high",
            "critical",
        }:
            raise ValueError("JavaScript audit returned an invalid advisory")
        advisory_id = advisory.get("github_advisory_id") or key
        findings = advisory.get("findings")
        if (
            picomatch_repaired
            and advisory_id == PICOMATCH_ADVISORY
            and advisory.get("module_name") == "picomatch"
            and advisory.get("severity") == "high"
            and advisory.get("vulnerable_versions") == "<=4.0.7"
            and advisory.get("patched_versions") == "<0.0.0"
            and _report_digest(advisory) == PICOMATCH_REPORT_SHA256
        ):
            continue
        if (
            forge_repaired
            and today <= FORGE_REVIEW_END
            and advisory.get("module_name") == "node-forge"
            and findings
            == [
                {
                    "version": "1.4.5",
                    "paths": ["apps__frontend>expo>@expo/cli>node-forge"],
                }
            ]
            and _report_digest(advisory) == FORGE_REPORTS.get(advisory_id)
        ):
            continue
        if (
            braces_repaired
            and advisory_id == BRACES_ADVISORY
            and advisory.get("module_name") == "braces"
            and advisory.get("severity") == "high"
            and advisory.get("vulnerable_versions") == "<=3.0.3"
            and advisory.get("patched_versions") == "<0.0.0"
            and findings == [{"version": "3.0.3", "paths": [BRACES_BUILD_PATH]}]
        ):
            continue
        if (
            deepmerge_repaired
            and advisory_id == DEEPMERGE_ADVISORY
            and advisory.get("module_name") == "deepmerge"
            and advisory.get("severity") == "low"
            and advisory.get("vulnerable_versions") == ">=4.2.0 <=4.3.1"
            and advisory.get("patched_versions") == "<0.0.0"
            and findings == [{"version": "4.3.1", "paths": [DEEPMERGE_BUILD_PATH]}]
        ):
            continue
        if (
            decode_uri_repaired
            and advisory_id == DECODE_URI_ADVISORY
            and advisory.get("module_name") == "decode-uri-component"
            and advisory.get("severity") == "high"
            and advisory.get("vulnerable_versions") == "<=0.5.0"
            and advisory.get("patched_versions") == ">=0.5.1"
            and findings == [{"version": "0.5.0", "paths": [DECODE_URI_PATH]}]
        ):
            continue
        if (
            advisory_id in KNOWN_JAVASCRIPT_EXCEPTIONS
            and today < IMAGE_SIZE_REVIEW_EXPIRES
            and advisory.get("module_name") == "image-size"
            and advisory.get("patched_versions") == "<0.0.0"
            and isinstance(findings, list)
            and findings
            and all(
                isinstance(finding, dict)
                and finding.get("version") == "1.2.1"
                and finding.get("paths") == [IMAGE_SIZE_BUILD_PATH]
                for finding in findings
            )
        ):
            continue
        problems.append(f"{advisory_id} ({advisory['severity']})")
    return sorted(problems)


def recorded_pillow_finding(dependency: dict, vulnerability: dict) -> bool:
    aliases = vulnerability.get("aliases", [])
    known_ids = {"GHSA-654x-cwwv-5j9c", "CVE-2026-114501"}
    return (
        re.sub(r"[-_.]+", "-", dependency["name"]).lower() == "pillow"
        and dependency["version"] == "13.0.0"
        and vulnerability.get("id") in known_ids
        and isinstance(aliases, list)
        and all(isinstance(alias, str) and alias in known_ids for alias in aliases)
        and type(vulnerability.get("fix_versions")) is list
        and vulnerability["fix_versions"] == []
    )


def recorded_orjson_finding(dependency: dict, vulnerability: dict) -> bool:
    aliases = vulnerability.get("aliases", [])
    expected = ORJSON_ADVISORIES.get(vulnerability.get("id"))
    return (
        expected is not None
        and re.sub(r"[-_.]+", "-", dependency["name"]).lower() == "orjson"
        and dependency["version"] == ORJSON_REVIEWED_VERSION
        and isinstance(aliases, list)
        and set(aliases) == expected
        and type(vulnerability.get("fix_versions")) is list
        and vulnerability["fix_versions"] == []
    )


def verify_orjson_exception(root: Path, today: date | None = None) -> bool:
    """Whether the reviewed conditions behind the orjson exception still hold.

    Any failure to read the lock or the source reads as no, which keeps every
    orjson finding a failure.
    """
    if (today or date.today()) > ORJSON_REVIEW_EXPIRES:
        return False
    try:
        lock = tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))
        entries = lock["package"]
        orjson_versions = {
            entry["version"] for entry in entries if entry.get("name") == "orjson"
        }
        users = {
            (entry["name"], entry["version"])
            for entry in entries
            if any(
                isinstance(dependency, dict) and dependency.get("name") == "orjson"
                for dependency in entry.get("dependencies", [])
                + [
                    item
                    for group in entry.get("optional-dependencies", {}).values()
                    for item in group
                ]
                + [
                    item
                    for group in entry.get("dev-dependencies", {}).values()
                    for item in group
                ]
            )
        }
        if orjson_versions != {ORJSON_REVIEWED_VERSION} or users != {
            ORJSON_REVIEWED_USER
        }:
            return False
        for folder in ("alethical", "scripts"):
            for source in (root / folder).rglob("*.py"):
                if (
                    source.name == "check_technology_health.py"
                    or "tests" in source.parts
                ):
                    continue
                if re.search(
                    r"^\s*(import|from)\s+orjson\b",
                    source.read_text(encoding="utf-8"),
                    re.MULTILINE,
                ):
                    return False
    except (OSError, UnicodeError, ValueError, KeyError, TypeError):
        return False
    return True


def python_audit_problems(
    payload: dict,
    *,
    pillow_exception_verified: bool = False,
    imagemath_repaired: bool = False,
    orjson_exception_verified: bool = False,
) -> list[str]:
    if (
        not isinstance(payload, dict)
        or "error" in payload
        or not isinstance(payload.get("dependencies"), list)
        or not payload["dependencies"]
    ):
        raise ValueError("Python audit did not report package coverage")
    problems = []
    for dependency in payload["dependencies"]:
        if (
            not isinstance(dependency, dict)
            or not isinstance(dependency.get("name"), str)
            or not dependency["name"]
            or not isinstance(dependency.get("version"), str)
            or not dependency["version"]
            or not isinstance(dependency.get("vulns"), list)
            or "skip_reason" in dependency
        ):
            raise ValueError("Python audit skipped or could not read a package")
        for vulnerability in dependency["vulns"]:
            if (
                not isinstance(vulnerability, dict)
                or not isinstance(vulnerability.get("id"), str)
                or not vulnerability["id"]
            ):
                raise ValueError("Python audit returned an invalid advisory")
            if (
                imagemath_repaired
                and dependency["name"].lower() == "pillow"
                and dependency["version"] == "13.0.0"
                and vulnerability["id"] == "CVE-2026-137940"
                and vulnerability.get("aliases") == ["GHSA-rr9w-vmjp-9cg9"]
                and vulnerability.get("fix_versions") == []
                and _report_digest(vulnerability) == IMAGEMATH_REPORT
            ):
                continue
            if pillow_exception_verified and recorded_pillow_finding(
                dependency, vulnerability
            ):
                continue
            if orjson_exception_verified and recorded_orjson_finding(
                dependency, vulnerability
            ):
                continue
            problems.append(
                f"{dependency['name']} {dependency['version']}: {vulnerability['id']}"
            )
    return sorted(problems)


def _run(command: list[str], root: Path) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            command, cwd=root, capture_output=True, text=True, check=False, timeout=180
        )
    except (OSError, subprocess.TimeoutExpired):
        # A missing scanner or timeout is a failed check, never a clean report.
        return subprocess.CompletedProcess(command, 2, "", "Scanner did not complete")


def security_audit_problems(
    audited: subprocess.CompletedProcess[str],
    language: str,
    *,
    expected_python: set[tuple[str, str]] | None = None,
    pillow_exception_verified: bool = False,
    imagemath_repaired: bool = False,
    orjson_exception_verified: bool = False,
    braces_repaired: bool = False,
    deepmerge_repaired: bool = False,
    decode_uri_repaired: bool = False,
    forge_repaired: bool = False,
    picomatch_repaired: bool = False,
) -> list[str]:
    try:
        payload = json.loads(audited.stdout)
        if language == "Python":
            problems = python_audit_problems(
                payload,
                pillow_exception_verified=pillow_exception_verified,
                imagemath_repaired=imagemath_repaired,
                orjson_exception_verified=orjson_exception_verified,
            )
            has_findings = any(item["vulns"] for item in payload["dependencies"])
            reported = {
                (re.sub(r"[-_.]+", "-", item["name"]).lower(), item["version"])
                for item in payload["dependencies"]
            }
            if expected_python is not None and reported != expected_python:
                problems.append(
                    "The Python security review did not cover every locked package version"
                )
        else:
            problems = javascript_audit_problems(
                payload,
                braces_repaired=braces_repaired,
                deepmerge_repaired=deepmerge_repaired,
                decode_uri_repaired=decode_uri_repaired,
                forge_repaired=forge_repaired,
                picomatch_repaired=picomatch_repaired,
            )
            has_findings = bool(payload["advisories"])
    except (ValueError, TypeError):
        return [f"The {language} security review returned no complete readable result"]
    # Both scanners use 1 for findings. A nonzero result with no findings, or
    # any other exit code, means the scan failed even if stdout contains JSON.
    if audited.returncode not in (0, 1) or (
        audited.returncode == 1 and not has_findings
    ):
        problems.append(f"The {language} security review did not complete successfully")
    return problems


def locked_python_packages(root: Path) -> list[tuple[str, str]]:
    """Read every registry pair, including packages for other operating systems."""
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    project_name = project["project"]["name"]
    lock = tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))
    entries = lock.get("package")
    if not isinstance(entries, list) or not entries:
        raise ValueError("Python's lock has no package inventory")
    packages = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Python's lock contains an unreadable package")
        name, version, source = (
            entry.get(key) for key in ("name", "version", "source")
        )
        if name == project_name and source == {"virtual": "."}:
            continue
        if (
            not isinstance(name, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name)
            or not isinstance(version, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.!+_-]*", version)
            or source != {"registry": "https://pypi.org/simple"}
        ):
            raise ValueError(
                "Python's lock contains an unsupported package source or identity"
            )
        packages.add((re.sub(r"[-_.]+", "-", name).lower(), version))
    if not packages:
        raise ValueError("Python's lock contains no registry packages")
    return sorted(packages)


def tracked_security_paths(root: Path) -> list[str]:
    """Read only tracked manifests; never walk ignored packages or worktrees."""
    command = [
        "git",
        "ls-files",
        "-z",
        "--cached",
        "--",
        "package.json",
        "**/package.json",
        "docs/research/evidence/*/requirements.txt",
    ]
    try:
        listed = subprocess.run(
            command, cwd=root, capture_output=True, text=True, check=True, timeout=30
        )
        deleted = subprocess.run(
            [
                "git",
                "ls-files",
                "-z",
                "--deleted",
                "--",
                "package.json",
                "**/package.json",
                "docs/research/evidence/*/requirements.txt",
            ],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError("Tracked security inventory could not be read") from error
    paths = sorted(set(listed.stdout.split("\0")) - set(deleted.stdout.split("\0")))
    if not paths:
        raise ValueError("Tracked security inventory contains no manifests")
    for path in paths:
        candidate = root / path
        if (
            Path(path).is_absolute()
            or ".." in Path(path).parts
            or candidate.is_symlink()
            or not candidate.resolve().is_relative_to(root.resolve())
        ):
            raise ValueError("Tracked security inventory contains an unsafe path")
    return paths


def extra_security_inventory(
    root: Path,
) -> tuple[list[str], set[tuple[str, str]], list[str]]:
    problems = []
    packages = set()
    manual = []
    for path in tracked_security_paths(root):
        content = (root / path).read_text(encoding="utf-8")
        if path.endswith("package.json"):
            manifest = json.loads(content)
            if not isinstance(manifest, dict):
                raise ValueError("Tracked JavaScript manifest is not an object")
            for field in (
                "dependencies",
                "devDependencies",
                "optionalDependencies",
                "peerDependencies",
            ):
                dependencies = manifest.get(field, {})
                if not isinstance(dependencies, dict):
                    raise ValueError("Tracked JavaScript dependency list is unreadable")
                if "eas-cli" in dependencies or any(
                    isinstance(value, str) and value.startswith("npm:eas-cli@")
                    for value in dependencies.values()
                ):
                    problems.append(
                        f"{path}: eas-cli phone publishing is paused; remove its active dependency"
                    )
                    break
            continue
        for line_number, raw in enumerate(content.splitlines(), 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            pinned = re.fullmatch(
                r"([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9][A-Za-z0-9.!+_-]*)", line
            )
            if pinned:
                name, version = pinned.groups()
                packages.add((re.sub(r"[-_.]+", "-", name).lower(), version))
                continue
            source = re.fullmatch(
                r"([A-Za-z0-9][A-Za-z0-9._-]*) @ git\+https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)\.git@([0-9a-f]{40})",
                line,
            )
            if source:
                name, repository, commit = source.groups()
                manual.append(
                    f"{path}:{line_number}: {name} at {repository}@{commit} is outside the registry audit and requires manual source review"
                )
                continue
            raise ValueError(
                f"{path}:{line_number}: unsupported research requirement; require an exact registry pin or a full GitHub commit"
            )
    return problems, packages, manual


def verify_imagemath_repair(root: Path) -> bool:
    """Bind the disabled operators to the reviewed startup paths and replay startup."""
    try:
        for name, digest in IMAGEMATH_GUARDS.items():
            if hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
                return False
        # No site packages or ambient Python paths. Loading the package itself
        # must make both operators unavailable, even before installing Pillow.
        probe = """import sys
sys.path.insert(0, sys.argv[1])
import alethical
for name in ("PIL.ImageMath", "PIL._imagingmath"):
    if sys.modules.get(name, False) is not None:
        sys.exit(1)
"""
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-c", probe, str(root.resolve())],
            cwd=root,
            capture_output=True,
            timeout=10,
            check=False,
        )
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def verify_pillow_exception(root: Path) -> bool:
    """The local hook and CI consume trusted evidence; neither gets production access."""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "scripts.check_pillow_exception"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
            timeout=1100,
        )
    except (OSError, subprocess.TimeoutExpired):
        print("The Pillow exception check did not complete.")
        return False
    print(result.stdout.strip())
    return result.returncode == 0


def upstream_fix_installed(root: Path) -> bool:
    """Whether upstream names a fixed Pillow release that ``uv.lock`` already reaches.

    Any failure to read or load reads as no, which keeps the recorded exception and
    its proof required: only a clear upstream fix ends them.
    """
    try:
        spec = importlib.util.spec_from_file_location(
            "check_pillow_advisory", root / "scripts" / "check_pillow_advisory.py"
        )
        if spec is None or spec.loader is None:
            return False
        advisory = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(advisory)
        return advisory.fix_installed(
            advisory.fetch(), advisory.locked_pillow_version(root / "uv.lock")
        )
    except Exception:  # noqa: BLE001 - an unreadable answer is never a fix
        return False


def run_security_audits(root: Path) -> list[str]:
    problems = []
    # While the warning named no fix, the proof was required on every run. Once
    # upstream names a fixed release the locked Pillow reaches, no exception applies,
    # so the proof is not asked for and any Pillow finding counts like any other.
    pillow_exception_verified = False
    if upstream_fix_installed(root):
        print(
            "Upstream names a fixed Pillow release that uv.lock already holds; the "
            "recorded Pillow exception no longer applies."
        )
    else:
        pillow_exception_verified = verify_pillow_exception(root)
        if not pillow_exception_verified:
            problems.append(
                "The recorded Pillow exception could not verify its source, upstream warning and current production conditions"
            )
    imagemath_repaired = verify_imagemath_repair(root)
    orjson_exception_verified = verify_orjson_exception(root)
    if not orjson_exception_verified:
        print(
            "The recorded orjson exception does not apply: its review date passed or "
            "the reviewed versions, users or source changed."
        )
    research_packages: set[tuple[str, str]] = set()
    try:
        inventory_problems, research_packages, manual_sources = (
            extra_security_inventory(root)
        )
        problems.extend(inventory_problems)
        for source in manual_sources:
            print(f"Manual review required: {source}")
        print(
            f"Research requirement inventory: {len(research_packages)} registry package versions; {len(manual_sources)} Git sources excluded from registry coverage."
        )
    except (OSError, UnicodeError, ValueError):
        problems.append(
            "The tracked JavaScript/research security inventory is unreadable or unsupported"
        )
    with tempfile.TemporaryDirectory(
        prefix="alethical-technology-health-"
    ) as directory:
        # CI can install a newer Python patch than .python-version requests.
        # Use the running interpreter so offline validation needs no download.
        current = _run(
            ["uv", "lock", "--check", "--offline", "--python", sys.executable], root
        )
        if current.returncode:
            problems.append(
                "Python's locked package list is stale or could not be checked"
            )
        else:
            try:
                packages = sorted(set(locked_python_packages(root)) | research_packages)
                pin = _source_versions(
                    root,
                    next(
                        pin.source for pin in REGISTRY_PINS if pin.name == "pip-audit"
                    ),
                )[0]
            except (OSError, ValueError, KeyError, IndexError):
                problems.append(
                    "Python's locked package inventory or scanner version is unreadable or unsupported"
                )
            else:
                # pip-audit rejects duplicate names even with --no-deps. Split
                # alternate locked versions so every pair is checked exactly once.
                batches: list[list[tuple[str, str]]] = []
                versions_per_name: dict[str, int] = {}
                for name, version in packages:
                    index = versions_per_name.get(name, 0)
                    if index == len(batches):
                        batches.append([])
                    batches[index].append((name, version))
                    versions_per_name[name] = index + 1
                for index, batch in enumerate(batches):
                    requirements = Path(directory) / f"requirements-{index}.txt"
                    requirements.write_text(
                        "".join(f"{name}=={version}\n" for name, version in batch),
                        encoding="utf-8",
                    )
                    audited = _run(
                        [
                            "uvx",
                            f"pip-audit@{pin}",
                            "--requirement",
                            str(requirements),
                            "--progress-spinner",
                            "off",
                            "--strict",
                            "--no-deps",
                            "--disable-pip",
                            "--format",
                            "json",
                        ],
                        root,
                    )
                    if audited.returncode == 1:
                        print("Raw Python audit report:")
                        print(audited.stdout)
                    problems.extend(
                        security_audit_problems(
                            audited,
                            "Python",
                            expected_python=set(batch),
                            pillow_exception_verified=pillow_exception_verified,
                            imagemath_repaired=imagemath_repaired,
                            orjson_exception_verified=orjson_exception_verified,
                        )
                    )
                print(
                    f"Python registry inventory: {len(packages)} package versions from uv.lock and tracked research requirements across all platforms."
                )

    audited = _run(["pnpm", "audit", "--json"], root)
    # The raw registry warning remains visible. Only an installed, tested exact
    # backport can resolve this specific finding, including in docs-only CI.
    installed = _run(["pnpm", "install", "--frozen-lockfile", "--ignore-scripts"], root)
    repaired = {
        FORGE_ADVISORY: False,
        BRACES_ADVISORY: False,
        DEEPMERGE_ADVISORY: False,
        DECODE_URI_ADVISORY: False,
        MINIMATCH_ADVISORY: False,
        PICOMATCH_ADVISORY: False,
    }
    if installed.returncode:
        problems.append("The JavaScript security repair installation failed")
    else:
        for advisory, script in (
            (FORGE_ADVISORY, "check-node-forge-security.mjs"),
            (BRACES_ADVISORY, "check-braces-security.mjs"),
            (DEEPMERGE_ADVISORY, "check-deepmerge-security.mjs"),
            (DECODE_URI_ADVISORY, "check-decode-uri-security.mjs"),
            (MINIMATCH_ADVISORY, "check-minimatch-security.mjs"),
            (PICOMATCH_ADVISORY, "check-picomatch-security.mjs"),
        ):
            repair = _run(["node", f"apps/frontend/scripts/{script}"], root)
            repaired[advisory] = repair.returncode == 0
            if not repaired[advisory]:
                problems.append(f"The installed {advisory} repair did not pass")
            else:
                print(repair.stdout.strip())
        source_map = _run(
            ["node", "apps/frontend/scripts/check-source-map-security.mjs"], root
        )
        if source_map.returncode:
            problems.append("The installed source-map-js security checks did not pass")
        else:
            print(source_map.stdout.strip())
        glob = _run(["node", "apps/frontend/scripts/check-glob-security.mjs"], root)
        if glob.returncode:
            problems.append("The installed glob security checks did not pass")
        else:
            print(glob.stdout.strip())
        css_what = _run(
            ["node", "apps/frontend/scripts/check-css-what-security.mjs"], root
        )
        if css_what.returncode:
            problems.append("The installed css-what security checks did not pass")
        else:
            print(css_what.stdout.strip())
    print("Raw JavaScript audit report:")
    print(audited.stdout)
    problems.extend(
        security_audit_problems(
            audited,
            "JavaScript",
            braces_repaired=repaired[BRACES_ADVISORY],
            deepmerge_repaired=repaired[DEEPMERGE_ADVISORY],
            decode_uri_repaired=repaired[DECODE_URI_ADVISORY],
            forge_repaired=repaired[FORGE_ADVISORY],
            picomatch_repaired=repaired[PICOMATCH_ADVISORY],
        )
    )
    return problems


def _numeric_version(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", version)[:3])


def classify_update(current: str, latest: str, policy: str) -> str | None:
    if current == latest:
        return None
    if policy == "quarterly":
        return "major"
    current_parts = _numeric_version(current)
    latest_parts = _numeric_version(latest)
    if not current_parts or not latest_parts:
        return "major"
    if current_parts[0] != latest_parts[0]:
        return "major"
    if current_parts[0] == 0 and len(current_parts) > 1 and len(latest_parts) > 1:
        if current_parts[1] != latest_parts[1]:
            return "major"
    return "routine"


def _latest_registry_version(pin: RegistryPin) -> str:
    if pin.registry == "npm":
        package = urllib.parse.quote(pin.package, safe="@")
        url = f"https://registry.npmjs.org/{package}/latest"
    elif pin.registry == "github-release":
        url = f"https://api.github.com/repos/{pin.package}/releases/latest"
    else:
        url = f"https://pypi.org/pypi/{pin.package}/json"
    with urllib.request.urlopen(url, timeout=20) as response:
        payload = json.load(response)
    if pin.registry == "npm":
        return payload["version"]
    if pin.registry == "github-release":
        return payload["tag_name"].removeprefix("v")
    return payload["info"]["version"]


def check_registry_versions(root: Path) -> tuple[list[str], list[str]]:
    routine = []
    major = []
    for pin in REGISTRY_PINS:
        versions = _source_versions(root, pin.source)
        if not versions:
            routine.append(
                f"{pin.name} has no readable saved version in {pin.source.path}"
            )
            continue
        current = versions[0]
        try:
            latest = _latest_registry_version(pin)
        except (OSError, TimeoutError, ValueError, KeyError) as error:
            routine.append(
                f"{pin.name}'s public release list could not be read: {error}"
            )
            continue
        kind = classify_update(current, latest, pin.policy)
        message = f"{pin.name}: {current} saved, {latest} available"
        if kind == "routine":
            routine.append(message)
        elif kind == "major":
            major.append(message)
    return routine, major


def render_report(
    *,
    local: list[str],
    security: list[str],
    routine: list[str],
    major: list[str],
    today: date,
) -> str:
    reviewed_on = capability_review_date(ROOT)
    lines = [
        "# Alethical technology health",
        "",
        f"Checked {today.isoformat()}. This check is read-only and uses no paid service or AI.",
        "",
    ]
    actionable = local + security + routine
    if actionable:
        lines.extend(["## Needs work", ""])
        lines.extend(f"- {problem}" for problem in actionable)
    else:
        lines.extend(["## Needs work", "", "- Nothing found."])
    lines.extend(["", "## Major changes for the next 3-month review", ""])
    lines.extend(f"- {item}" for item in major)
    if not major:
        lines.append("- No newer major tool family was found.")
    lines.extend(
        [
            "",
            "## Support dates",
            "",
            *(
                f"- {support.name} {support.version}: supported through "
                f"{support.support_ends.isoformat()} ([official source]({support.official_url}))"
                for support in SUPPORT_WINDOWS
            ),
            "",
            "## Review record",
            "",
            f"- Last major-tool review: {reviewed_on.isoformat() if reviewed_on else 'missing'}",
            f"- Next review due after: "
            f"{(reviewed_on + timedelta(days=100)).isoformat() if reviewed_on else 'now'}",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--online", action="store_true")
    mode.add_argument("--security-only", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()

    today = date.today()
    local = [] if args.security_only else find_local_problems(ROOT, today=today)
    security: list[str] = []
    routine: list[str] = []
    major: list[str] = []
    if args.online or args.security_only:
        security = run_security_audits(ROOT)
    if args.online:
        routine, major = check_registry_versions(ROOT)

    if args.security_only:
        report = "\n".join(
            ["# Dependency security", ""]
            + (
                [f"- {problem}" for problem in security]
                if security
                else ["- No unreviewed vulnerabilities found."]
            )
            + [""]
        )
    else:
        report = render_report(
            local=local,
            security=security,
            routine=routine,
            major=major,
            today=today,
        )
    if args.online or args.security_only:
        report += (
            "\nNode-forge 1.4.5 retains 14 raw findings. Until January 3, 2027 "
            "inclusive, only the exact reports can pass with all 8 upstream files, "
            "the existing signature repair and the checks through both Expo consumers.\n"
            "\nPillow 13.0.0 requires the exact unfixed ImageMath report, "
            "verified startup code and both operators disabled in a fresh process.\n"
            "\nLocal security repair: braces 3.0.3 retains the raw "
            "GHSA-vfj7-8cjw-p6xm warning. It passes only after frozen installation, "
            "exact patch/lock/installed-code fingerprints, braces API checks in both "
            "Expo dependency trees, and real file-scanner matching checks. Any changed "
            "finding or failed repair check blocks release.\n"
            "\nLocal security repair: deepmerge 4.3.1 retains the raw "
            "GHSA-gcqx-w48m-w2h4 warning. It passes only after frozen installation, "
            "exact patch/lock/installed-code fingerprints, and prototype, deep-merge, "
            "array and clone checks through the copy Expo's app config loads. Any "
            "changed finding or failed repair check blocks release.\n"
            "\nLocal security repair: decode-uri-component 0.5.0 retains the raw "
            "GHSA-qr28-fpjm-wq7f warning. It passes only after frozen installation, "
            "exact upstream-backport patch/lock/installed-code fingerprints, bounded "
            "single-pass scan checks and valid/malformed React Navigation query-string "
            "checks. Any changed finding or failed repair check blocks release.\n"
            "\nExpo requires the published glob and minimatch repairs. All "
            "registry findings for both packages block release.\n"
            "\nRecorded exception policy: only image-size 1.2.1 in Expo's Metro "
            "build tool may retain "
            + ", ".join(sorted(KNOWN_JAVASCRIPT_EXCEPTIONS))
            + f" until {IMAGE_SIZE_REVIEW_EXPIRES.isoformat()}, while no patched "
            "release is reported. A changed version or dependency path also "
            "ends the exception.\n"
            "\nRecorded Python exception: only orjson "
            f"{ORJSON_REVIEWED_VERSION}, used only by oban {ORJSON_REVIEWED_USER[1]}, "
            "may retain "
            + ", ".join(sorted(ORJSON_ADVISORIES))
            + f" until {ORJSON_REVIEW_EXPIRES.isoformat()}, while no fixed release "
            "is reported. A changed version, another orjson user or our own code "
            "importing orjson also ends the exception.\n"
        )
    print(report)
    if args.report:
        args.report.write_text(report, encoding="utf-8")
    return 1 if local or security or routine else 0


if __name__ == "__main__":
    sys.exit(main())
