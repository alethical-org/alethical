"""Add the Docs check line to a Dependabot pull request that changes only versions.

Every pull request that changes a file a guide describes needs a `Docs check:` line
in its description (`scripts/check_pr_descriptions.py`). Dependabot never writes
one, so its update to a workflow tool waits for a person even when the only change
is a version number. This reads the pull request's changes and adds the line only
when every changed line in a described file differs from the line it replaces by
version numbers or commit ids alone, which no guide's description depends on.
Anything else, including a file GitHub sends without its changed lines, leaves the
description untouched so a person reads the guides.

Usage: python3 -m scripts.dependabot_docs_check <pull request number>  (needs GH_TOKEN, GITHUB_REPOSITORY)
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import subprocess
import sys

from scripts.check_doc_sync import acknowledged, declared_couplings

VERSION = re.compile(r"\b[0-9a-f]{40}\b|\bv?\d+(?:\.\d+)+(?:[-+.][0-9A-Za-z.]+)?\b")

LINE = (
    "Docs check: version-only Dependabot update. Every changed line in a file a "
    "guide describes differs only in a version number or commit id, checked by "
    "`scripts/dependabot_docs_check.py`, so no guide's description changes."
)


def version_only(patch: str | None) -> bool:
    """True when each removed line is replaced by one that differs only in versions."""
    if not patch:
        return False
    removed: list[str] = []
    added: list[str] = []
    for line in [*patch.splitlines(), "@@"]:
        if line.startswith("-"):
            removed.append(line[1:])
        elif line.startswith("+"):
            added.append(line[1:])
        else:
            if len(removed) != len(added):
                return False
            for old, new in zip(removed, added):
                if old == new or VERSION.sub("#", old) != VERSION.sub("#", new):
                    return False
            removed, added = [], []
    return True


def described(paths: set[str]) -> set[str]:
    globs = [glob for doc_globs in declared_couplings().values() for glob in doc_globs]
    return {path for path in paths if any(fnmatch.fnmatch(path, g) for g in globs)}


def needs_line(files: list[dict], body: str) -> bool:
    if acknowledged(body):
        return False
    watched = described({file["filename"] for file in files})
    return bool(watched) and all(
        file.get("status") == "modified" and version_only(file.get("patch"))
        for file in files
        if file["filename"] in watched
    )


def gh(*args: str, payload: dict | None = None) -> object:
    result = subprocess.run(
        ["gh", "api", *args, *(["--input", "-"] if payload else [])],
        input=json.dumps(payload) if payload else None,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


def main() -> int:
    number = sys.argv[1]
    route = f"repos/{os.environ['GITHUB_REPOSITORY']}/pulls/{number}"
    pr = gh(route)
    files = gh("--paginate", "--slurp", f"{route}/files?per_page=100")
    files = [file for page in files for file in page]
    if len(files) != pr["changed_files"]:
        print("GitHub returned an incomplete file list; description left alone.")
        return 0
    body = pr.get("body") or ""
    if not needs_line(files, body):
        print(
            "No Docs check line added: none needed, already present, or not version-only."
        )
        return 0
    gh(route, "-X", "PATCH", payload={"body": f"{body.rstrip()}\n\n{LINE}\n"})
    print("Added the Docs check line.")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            output.write("added=true\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
