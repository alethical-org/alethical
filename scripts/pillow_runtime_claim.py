#!/usr/bin/env python3
"""Let only the first trusted run for a request probe production.

GitHub can start this workflow 2 to 4 times for 1 requesting check. The first
run for a request label probes; later copies finish without probing, so 1
request gets 1 production result. The listing is read page by page until this
run and every earlier copy are in view, so a runner backlog cannot push a run
out of its own listing and fail a healthy request.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from datetime import UTC, datetime, timedelta

REPOSITORY = "alethical-org/alethical"
WORKFLOW = "pillow-runtime.yml"
TITLE = "Pillow runtime "
MAX_RESPONSE_BYTES = 1_000_000
PAGE_SIZE = 30
# 10 pages reach 300 runs, over 2 hours at the busiest rate measured (76 runs
# in 33 minutes on December 15, 2026).
MAX_PAGES = 10
# Copies of 1 request start seconds apart; the listing must reach this far
# before this run's creation to see every earlier copy.
SIBLING_WINDOW = timedelta(minutes=10)


def label(value: object) -> str:
    text = str(value)
    if not re.fullmatch(r"[a-f0-9]{32}|[1-9][0-9]{0,19}-[1-9][0-9]{0,4}", text):
        raise ValueError("Invalid request label")
    return text


def is_first(runs: list[dict], request: str, run_id: int) -> bool:
    """True when no earlier main run carries the same request label."""
    same = [
        run["id"]
        for run in runs
        if run.get("display_title") == TITLE + request
        and run.get("head_branch") == "main"
    ]
    if run_id not in same:
        raise ValueError("This run is missing from its own listing")
    return min(same) == run_id


def created(run: dict) -> datetime:
    value = run.get("created_at")
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("Unreadable run time")
    return datetime.fromisoformat(value[:-1]).replace(tzinfo=UTC)


def page(token: str, event: str, number: int) -> list[dict]:
    # 100 full run records exceed 1 MB, so each page holds 30.
    request = urllib.request.Request(
        f"https://api.github.com/repos/{REPOSITORY}/actions/workflows/{WORKFLOW}"
        f"/runs?event={event}&branch=main&per_page={PAGE_SIZE}&page={number}",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "User-Agent": "alethical-pillow-runtime-claim/1",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError("Oversized run listing")
    listing = json.loads(raw)["workflow_runs"]
    if not isinstance(listing, list):
        raise ValueError("Unreadable run listing")
    return listing


def runs(token: str, event: str, run_id: int) -> list[dict]:
    """Newest-first runs reaching from now to before this run's own copies.

    Under a runner backlog hundreds of newer runs can start between this run's
    creation and its claim, so 1 page no longer holds it. Pages are read until
    this run appears and the listing then reaches SIBLING_WINDOW before its
    creation, where every earlier copy of the same request must sit. New runs
    only push older ones down the listing, so a page boundary can repeat a run
    but never skip one; repeats are dropped by id. A run still absent after
    MAX_PAGES fails closed in is_first.
    """
    seen: dict[int, dict] = {}
    own = None
    for number in range(1, MAX_PAGES + 1):
        listing = page(token, event, number)
        for run in listing:
            if type(run.get("id")) is int and run["id"] not in seen:
                seen[run["id"]] = run
        if own is None:
            own = seen.get(run_id)
        if not listing:
            break
        if own is not None and created(listing[-1]) < created(own) - SIBLING_WINDOW:
            break
    return list(seen.values())


def main(env: dict | None = None) -> int:
    env = dict(os.environ) if env is None else env
    try:
        if env.get("GITHUB_REPOSITORY") != REPOSITORY:
            raise ValueError("Unexpected repository")
        event = env.get("GITHUB_EVENT_NAME")
        if event not in {"workflow_run", "workflow_dispatch"}:
            raise ValueError("Unexpected event")
        run_id = int(env.get("GITHUB_RUN_ID", ""))
        first = is_first(
            runs(env.get("GH_TOKEN", ""), event, run_id),
            label(env.get("REQUEST")),
            run_id,
        )
    except (OSError, ValueError, KeyError, TypeError):
        # Fail closed: a failed copy makes the requester fail, never pass.
        print("Could not establish which run owns this request.", file=sys.stderr)
        return 1
    with open(env["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"first={'true' if first else 'false'}\n")
    print(
        "This run probes production."
        if first
        else "An earlier run owns this request; this copy does not probe."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
