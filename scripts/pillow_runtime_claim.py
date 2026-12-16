#!/usr/bin/env python3
"""Let only the first trusted run for a request probe production.

GitHub can start this workflow 2 to 4 times for 1 requesting check. The first
run for a request label probes; later copies finish without probing, so 1
request gets 1 production result. The listing is read page by page until this
run is in view and the listing reaches before the requesting check started, so
a runner backlog cannot push a run out of its own listing, and a copy started
long after its siblings still sees them.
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
# 20 pages reach 600 runs, over 4 hours at the busiest rate measured (76 runs
# in 33 minutes on December 15, 2026).
MAX_PAGES = 20
# GitHub's clocks for a run and for the attempt that requested it.
CLOCK_SLACK = timedelta(minutes=1)
# A dispatched request has no requesting attempt to bound its copies.
DISPATCH_WINDOW = timedelta(hours=1)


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
    return moment(run.get("created_at"), "Unreadable run time")


def moment(value, problem: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError(problem)
    return datetime.fromisoformat(value[:-1]).replace(tzinfo=UTC)


def read(token: str, path: str) -> dict:
    request = urllib.request.Request(
        f"https://api.github.com/repos/{REPOSITORY}/actions/{path}",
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
        raise ValueError("Oversized listing")
    body = json.loads(raw)
    if not isinstance(body, dict):
        raise ValueError("Unreadable listing")
    return body


def page(token: str, event: str, number: int) -> list[dict]:
    # 100 full run records exceed 1 MB, so each page holds 30.
    listing = read(
        token,
        f"workflows/{WORKFLOW}/runs?event={event}&branch=main"
        f"&per_page={PAGE_SIZE}&page={number}",
    ).get("workflow_runs")
    if not isinstance(listing, list):
        raise ValueError("Unreadable run listing")
    return listing


def request_started(token: str, event: str, request: str, own: dict) -> datetime:
    """The earliest moment any copy of this request can have been created.

    A workflow_run copy starts only after the requesting check's attempt
    started, so that attempt's own start time, read from GitHub's record of
    the request named in the label, bounds every copy. A dispatched request
    has no such record; a repeat of its nonce would be a deliberate second
    dispatch, bounded by DISPATCH_WINDOW before this run.
    """
    if event == "workflow_dispatch":
        return created(own) - DISPATCH_WINDOW
    run_id, attempt = request.split("-")
    record = read(token, f"runs/{run_id}/attempts/{attempt}")
    if record.get("id") != int(run_id) or record.get("run_attempt") != int(attempt):
        raise ValueError("The requesting attempt does not match its label")
    return moment(record.get("run_started_at"), "Unreadable request time") - CLOCK_SLACK


def runs(token: str, event: str, run_id: int, request: str) -> list[dict]:
    """Newest-first runs from now back past every possible copy of a request.

    Under a runner backlog hundreds of newer runs can start between this run's
    creation and its claim, and copies of 1 request have been created 1588 s
    apart, so neither 1 page nor a fixed window around this run holds them.
    Pages are read until this run is in view and the listing reaches before
    the request's start (request_started), where every copy must sit. New runs
    only push older ones down, so a page boundary can repeat a run but never
    skip one; repeats are dropped by id. Running out of pages before the
    request's start, or never finding this run, fails closed.
    """
    seen: dict[int, dict] = {}
    own = None
    floor = None
    for number in range(1, MAX_PAGES + 1):
        listing = page(token, event, number)
        for run in listing:
            if type(run.get("id")) is int and run["id"] not in seen:
                seen[run["id"]] = run
        if own is None and run_id in seen:
            own = seen[run_id]
            floor = request_started(token, event, request, own)
        if len(listing) < PAGE_SIZE:
            if own is None:
                raise ValueError("This run is missing from its own listing")
            return list(seen.values())
        if own is not None and created(listing[-1]) < floor:
            return list(seen.values())
    raise ValueError("The listing ran out before the request's start")


def main(env: dict | None = None) -> int:
    env = dict(os.environ) if env is None else env
    try:
        if env.get("GITHUB_REPOSITORY") != REPOSITORY:
            raise ValueError("Unexpected repository")
        event = env.get("GITHUB_EVENT_NAME")
        if event not in {"workflow_run", "workflow_dispatch"}:
            raise ValueError("Unexpected event")
        run_id = int(env.get("GITHUB_RUN_ID", ""))
        request = label(env.get("REQUEST"))
        first = is_first(
            runs(env.get("GH_TOKEN", ""), event, run_id, request), request, run_id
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
