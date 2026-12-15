"""Check the outside tools our GitHub workflows run against GitHub's public warnings.

Every outside tool a workflow uses (`uses: owner/repo@...`) is locked to one exact
commit, with its release written beside it: `@<40-character commit> # v7.0.1`. A
lock by commit cannot be moved to other code by the tool's owner, but GitHub's
Dependabot alerts only cover tools asked for by a release label, so locking
switches those alerts off. This check replaces them: it looks up each locked
tool's release in GitHub's public advisory database and fails when any is affected.

It also fails when a tool is asked for by a movable label instead of a commit, or
when the release note beside a commit is missing, because the lookup needs it.

Usage: python scripts/check_workflow_tool_advisories.py [--offline] [--report PATH]
GH_TOKEN, when set, raises GitHub's request limit; the advisory list is public.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
USES = re.compile(
    r"^\s*(?:-\s*)?uses:\s*([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)(?:/[^@\s]*)?@(\S+)"
    r"(?:\s+#\s*(v?\d+(?:\.\d+)*)\b)?"
)
COMMIT = re.compile(r"^[0-9a-f]{40}$")


class ToolUse(NamedTuple):
    path: str
    line: int
    tool: str
    ref: str
    release: str | None


def workflow_files(root: Path) -> list[Path]:
    github = root / ".github"
    files = [*github.glob("workflows/*.yml"), *github.glob("workflows/*.yaml")]
    files += [
        *github.glob("actions/**/action.yml"),
        *github.glob("actions/**/action.yaml"),
    ]
    return sorted(files)


def tool_uses(root: Path) -> list[ToolUse]:
    uses = []
    for path in workflow_files(root):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            match = USES.match(line)
            if match:
                tool, ref, release = match.groups()
                uses.append(
                    ToolUse(str(path.relative_to(root)), number, tool, ref, release)
                )
    return uses


def lock_problems(uses: list[ToolUse]) -> list[str]:
    problems = []
    for use in uses:
        where = f"{use.path}:{use.line} {use.tool}@{use.ref}"
        if not COMMIT.match(use.ref):
            problems.append(f"{where} is asked for by a movable label, not a commit")
        elif not use.release:
            problems.append(
                f"{where} has no release note (`# v1.2.3`) beside its commit"
            )
    return problems


def fetch_advisories(tool: str, release: str) -> list[dict]:
    query = urllib.parse.urlencode(
        {
            "ecosystem": "actions",
            "affects": f"{tool}@{release.lstrip('v')}",
            "per_page": 100,
        }
    )
    request = urllib.request.Request(
        f"https://api.github.com/advisories?{query}",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "alethical-ci"},
    )
    token = os.environ.get("GH_TOKEN")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = json.load(response)
    if not isinstance(payload, list):
        raise ValueError(f"GitHub returned an unreadable advisory list for {tool}")
    return payload


def advisory_problems(
    uses: list[ToolUse], fetch: Callable[[str, str], list[dict]] = fetch_advisories
) -> list[str]:
    problems = []
    checked = sorted({(use.tool, use.release) for use in uses if use.release})
    for tool, release in checked:
        for advisory in fetch(tool, release):
            if advisory.get("withdrawn_at"):
                continue
            problems.append(
                f"{tool} {release} is affected by {advisory.get('ghsa_id')} "
                f"({advisory.get('severity')}): {advisory.get('summary')} "
                f"{advisory.get('html_url')}"
            )
    return problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="check locks only")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()

    uses = tool_uses(ROOT)
    problems = lock_problems(uses)
    if not args.offline:
        problems += advisory_problems(uses)
    tools = len({use.tool for use in uses})
    lines = ["# Workflow tool warnings", ""]
    lines += [f"- {problem}" for problem in problems] or [
        f"- No warnings: {tools} outside tools, every one locked to a commit."
    ]
    report = "\n".join(lines) + "\n"
    print(report)
    if args.report:
        with args.report.open("a", encoding="utf-8") as handle:
            handle.write("\n" + report)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
