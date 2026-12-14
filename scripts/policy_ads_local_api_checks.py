#!/usr/bin/env python3
"""End-to-end API checks for policy ads, run against the local test harness.

Guide: docs/operations/policy-ads-local-testing.md. Start the harness first
(scripts/policy_ads_local_server.py) on a database filled by
scripts/policy_ads_local_test_data.py. Prints PASS or FAIL per check and exits 1 on
any failure. The checks file their own requests (marked "E2E check") and suspend the
ones still running at the end, so the seeded ads stay the only ones on public pages.

    uv run python scripts/policy_ads_local_api_checks.py
    uv run python scripts/policy_ads_local_api_checks.py --base http://127.0.0.1:8770
"""

from __future__ import annotations

import argparse
import sys
import time
import traceback
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote, urlparse
from zoneinfo import ZoneInfo

import httpx

BILL_KEY = "94-2026-HF5162"
LEGISLATOR_SLUG = "e2e-test-legislator"
API = "/api/v1"
AI = f"{API}/finance/policy-ads"
ADMIN = f"{API}/admin/policy-ads"
ME = f"{API}/me/profile-content"
REVISOR = "https://www.revisor.mn.gov/bills/94/2026/0/HF/5162/versions/0/"
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 32
VTT = b"WEBVTT\n\n00:00.000 --> 00:01.000\nE2E check caption\n"

RESULTS: list[tuple[bool, str, str]] = []


def today() -> date:
    """Minnesota's date, the one the API runs placements by."""
    return datetime.now(ZoneInfo("America/Chicago")).date()


def record(name: str, ok: bool, detail: str = "") -> bool:
    """Print PASS or FAIL for 1 check.

    `detail` holds only status codes, counts, states, dates and record ids: never a
    test sign-in, an email, a contact line, a file link or a response body.
    """
    RESULTS.append((ok, name, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))
    return ok


class Failed(Exception):
    pass


class Api:
    def __init__(self, base: str, run: str) -> None:
        self.http = httpx.Client(base_url=base, timeout=30)
        self.run = run
        self.contact = {
            "email": f"e2e-check-{run}@example.com",
            "other": f"E2E check private other way {run}: call 612-555-0177",
        }
        self.legislator_id: str | None = None
        self.candidate_id: str | None = None
        self.created: list[str] = []

    def raw(self, method: str, path: str, token: str | None = None, **kwargs):
        headers = dict(kwargs.pop("headers", {}))
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return self.http.request(method, path, headers=headers, **kwargs)

    def ok(self, method: str, path: str, token: str | None = None, **kwargs):
        response = self.raw(method, path, token, **kwargs)
        if response.status_code >= 400:
            raise Failed(f"{method} {path}: {response.status_code}")
        return response.json()["data"] if response.content else None

    # --- building blocks ---------------------------------------------------------

    def body(self, request_type: str = "bill_video", **changes) -> dict:
        body = {
            "request_type": request_type,
            "bill": {
                "bill_key": BILL_KEY,
                "version_code": "0",
                "section_source_order": 1,
                "position": "support",
            },
            "message": f"E2E check {self.run}: {request_type} brief.",
            "payer_name": f"E2E check payer {self.run}",
            "sponsor_type": "committee",
            "review_contact": self.contact,
        }
        if request_type == "bill_written":
            body.pop("payer_name")
            body.pop("sponsor_type")
            body["author"] = {"name": f"E2E check author {self.run}"}
        body.update(changes)
        return body

    def submit(self, token: str = "e2e-buyer-a", **kwargs) -> dict:
        item = self.ok("POST", f"{AI}/requests", token, json=self.body(**kwargs))
        self.created.append(item["id"])
        return item

    def upload(self, item: dict, kind: str) -> str:
        content, kind_type = (
            (MP4, "video/mp4") if kind == "video" else (VTT, "text/vtt")
        )
        return self.ok(
            "POST",
            f"{ADMIN}/requests/{item['id']}/files?kind={kind}&filename=check",
            "e2e-admin",
            content=content,
            headers={"Content-Type": kind_type},
        )["id"]

    def prepare(self, item: dict, wording: str, video=True, captions=False) -> dict:
        body = {"expected_revision": item["revision_number"], "public_message": wording}
        if video:
            body["video_file_id"] = self.upload(item, "video")
        if captions:
            body["captions_file_id"] = self.upload(item, "captions")
        return self.ok(
            "POST", f"{ADMIN}/requests/{item['id']}/prepare", "e2e-admin", json=body
        )

    def review(self, item: dict, action: str = "approve", **fields) -> dict:
        return self.ok(
            "POST",
            f"{ADMIN}/requests/{item['id']}/review",
            "e2e-admin",
            json={
                "expected_revision": item["revision_number"],
                "action": action,
                **fields,
            },
        )

    def approve_running(self, item: dict, **fields) -> dict:
        if item["request_type"] in {"bill_video", "profile_video"}:
            if not (item.get("current", {}).get("prepared") or {}).get("prepared_at"):
                item = self.prepare(item, f"E2E check {self.run}: staff wording.")
        # A written position is free and publishes on approval, with no run dates.
        if item["request_type"] != "bill_written":
            fields.setdefault("runs_from", today().isoformat())
        return self.review(item, **fields)

    def suspend(self, item: dict, reason: str = "E2E check suspension") -> dict:
        return self.ok(
            "POST",
            f"{ADMIN}/requests/{item['id']}/suspend",
            "e2e-admin",
            json={"expected_revision": item["revision_number"], "reason": reason},
        )

    def number(self, item: dict) -> int:
        return item["placements"][-1]["placement_number"]

    def bill_ads(self) -> dict:
        return self.ok("GET", f"{API}/bills/{BILL_KEY}/policy-ads")


def scenario(name: str):
    def wrap(function):
        def run(api: Api):
            try:
                function(api)
            except Failed as error:
                record(name, False, str(error))
            except Exception as error:  # a check that crashed is a failed check
                # The type and line only: an error's own words can quote a request.
                where = traceback.extract_tb(error.__traceback__)[-1]
                record(name, False, f"{type(error).__name__} at line {where.lineno}")

        run.__name__ = function.__name__
        return run

    return wrap


# --- Checks -----------------------------------------------------------------------


@scenario("setup")
def setup(api: Api) -> None:
    ads = api.ok("GET", f"{API}/profiles/legislator/{LEGISLATOR_SLUG}/policy-ads")
    api.legislator_id = ads["profile"]["id"]
    mine = api.ok("GET", f"{AI}/requests", "e2e-buyer-a")
    candidates = [
        row["profile"]["id"]
        for row in mine
        if (row.get("profile") or {}).get("kind") == "candidate"
    ]
    api.candidate_id = candidates[0] if candidates else None
    record(
        "setup: harness answers and seeded profiles exist",
        bool(api.legislator_id and api.candidate_id),
        f"legislator {api.legislator_id}, candidate {api.candidate_id}",
    )


@scenario("signed out")
def signed_out(api: Api) -> None:
    lid = api.legislator_id
    cid = api.candidate_id
    routes = [
        ("GET", f"{AI}/requests", None),
        ("POST", f"{AI}/requests", api.body()),
        ("GET", f"{AI}/bills/{BILL_KEY}", None),
        ("GET", f"{ADMIN}/requests", None),
        ("GET", f"{ADMIN}/settings", None),
        ("GET", f"{ADMIN}/own-videos", None),
        ("POST", f"{ADMIN}/legislators/{lid}/positions", {"issue": "a", "body": "b"}),
        ("PATCH", f"{ADMIN}/placements/1001", {"amount_paid_cents": 1}),
        ("GET", f"{ME}/candidate/{cid}", None),
        ("POST", f"{ME}/candidate/{cid}/positions", {"issue": "a", "body": "b"}),
        ("GET", f"{ME}/legislator/{lid}", None),
    ]
    wrong = []
    for method, path, body in routes:
        response = api.raw(method, path, json=body) if body else api.raw(method, path)
        if response.status_code != 401:
            wrong.append(f"{method} {path} -> {response.status_code}")
    record("signed-out calls to private routes get 401", not wrong, "; ".join(wrong))


@scenario("submission")
def submission(api: Api) -> None:
    kinds = {
        "bill_video": {},
        "bill_written": {},
        "print": {"print_format": "E2E check: quarter page"},
        "profile_video legislator": {
            "request_type": "profile_video",
            "bill": None,
            "profile": {"kind": "legislator", "id": LEGISLATOR_SLUG},
        },
        "profile_video candidate": {
            "request_type": "profile_video",
            "bill": None,
            "profile": {"kind": "candidate", "id": api.candidate_id},
        },
    }
    for label, changes in kinds.items():
        request_type = changes.pop("request_type", label.split()[0])
        response = api.raw(
            "POST",
            f"{AI}/requests",
            "e2e-buyer-a",
            json=api.body(request_type, **changes),
        )
        data = response.json().get("data", {}) if response.status_code == 201 else {}
        record(
            f"buyer submits a {label} request",
            response.status_code == 201 and data.get("status") == "in_review",
            f"{response.status_code}",
        )


@scenario("isolation")
def isolation(api: Api) -> None:
    item = api.submit()
    # Buyers send files by email; staff attach the prepared video to the request.
    upload = {"id": api.upload(item, "video")}
    b_list = api.ok("GET", f"{AI}/requests", "e2e-buyer-b")
    a_list = api.ok("GET", f"{AI}/requests", "e2e-buyer-a")
    record(
        "buyer B's list holds only buyer B's requests",
        bool(b_list) and item["id"] not in {row["id"] for row in b_list},
        f"{len(b_list)} rows for B, {len(a_list)} for A",
    )
    record(
        "buyer A's list holds none of buyer B's requests",
        not ({row["id"] for row in b_list} & {row["id"] for row in a_list}),
    )
    statuses = {
        "read A's request": api.raw(
            "GET", f"{AI}/requests/{item['id']}", "e2e-buyer-b"
        ).status_code,
        "read A's file": api.raw(
            "GET", f"{AI}/files/{upload['id']}", "e2e-buyer-b"
        ).status_code,
        "revise A's request": api.raw(
            "PUT",
            f"{AI}/requests/{item['id']}",
            "e2e-buyer-b",
            json={**api.body(), "expected_revision": 1},
        ).status_code,
    }
    record(
        "buyer B cannot read or revise buyer A's request or file",
        all(code == 404 for code in statuses.values()),
        ", ".join(f"{k} {v}" for k, v in statuses.items()),
    )
    closed = {
        kind: api.raw(
            "POST",
            f"{AI}/files?kind={kind}&filename=check",
            "e2e-buyer-a",
            content=b"%PDF-1.4 E2E check",
            headers={"Content-Type": "application/pdf"},
        ).status_code
        for kind in ("supporting", "video")
    }
    record(
        "buyers cannot upload files",
        all(code in {404, 405} for code in closed.values()),
        ", ".join(f"{k} {v}" for k, v in closed.items()),
    )
    own = api.raw("GET", f"{AI}/files/{upload['id']}", "e2e-buyer-a")
    record(
        "buyer A gets a short link to its own file",
        own.status_code == 200 and "url" in own.json()["data"],
    )
    others = {
        who: api.raw("GET", f"{AI}/requests", f"e2e-{who}").status_code
        for who in ("stranger", "candidate-owner")
    }
    record(
        "accounts without Alethical.AI access are refused (403)",
        all(code == 403 for code in others.values()),
        str(others),
    )


@scenario("admin actions")
def admin_actions(api: Api) -> None:
    approved = api.approve_running(
        api.submit("e2e-buyer-a", request_type="bill_written")
    )
    record("admin approves a request", approved["status"] == "approved")
    changes = api.review(
        api.submit(), "request_changes", note="E2E check: please change it."
    )
    mine = api.ok("GET", f"{AI}/requests/{changes['id']}", "e2e-buyer-a")
    record(
        "admin requests changes and the buyer reads the note",
        changes["status"] == "changes_requested"
        and mine["history"][-1].get("note") == "E2E check: please change it.",
    )
    declined = api.review(api.submit(), "decline", note="E2E check: declined.")
    closed = api.raw(
        "PUT",
        f"{AI}/requests/{declined['id']}",
        "e2e-buyer-a",
        json={**api.body(), "expected_revision": declined["revision_number"]},
    )
    record(
        "admin declines and a declined request cannot be revised",
        declined["status"] == "declined" and closed.status_code == 409,
        f"revise {closed.status_code}",
    )
    live = api.approve_running(api.submit())
    number = api.number(live)
    suspended = api.suspend(live)
    gone = number not in {row["placement_number"] for row in api.bill_ads()["support"]}
    record(
        "admin suspends a running ad and it leaves the bill page",
        suspended["status"] == "suspended" and gone,
    )
    early = api.raw(
        "POST",
        f"{ADMIN}/requests/{api.submit()['id']}/review",
        "e2e-admin",
        json={"expected_revision": 1, "action": "approve"},
    )
    record(
        "a video ad cannot be approved before staff set its wording",
        early.status_code == 409
        and early.json()["type"].endswith("policy-ads-not-ready"),
        str(early.status_code),
    )
    stranger = api.raw("GET", f"{ADMIN}/requests", "e2e-stranger")
    buyer = api.raw("GET", f"{ADMIN}/requests", "e2e-buyer-a")
    record(
        "non-admins are refused the review queue (403)",
        stranger.status_code == 403 and buyer.status_code == 403,
        f"stranger {stranger.status_code}, buyer {buyer.status_code}",
    )


@scenario("prepare")
def prepare_with_and_without_video(api: Api) -> None:
    wording = f"E2E check {api.run}: prepared with video."
    item = api.prepare(api.submit(), wording, video=True, captions=True)
    item = api.approve_running(item)
    number = api.number(item)
    row = next(r for r in api.bill_ads()["support"] if r["placement_number"] == number)
    redirect = api.raw("GET", f"{API}/placements/{number}/video")
    target = redirect.headers.get("location", "")
    played = httpx.get(target, timeout=30) if target else None
    record(
        "prepare with video: public row has a player and the video link plays",
        row["message"] == wording
        and row["video_path"] == f"{API}/placements/{number}/video"
        and row["captions_path"] == f"{API}/placements/{number}/captions"
        and redirect.status_code == 302
        and played is not None
        and played.status_code == 200
        and played.headers.get("content-type") == "video/mp4",
        f"redirect {redirect.status_code}, "
        f"played {played.status_code if played is not None else 'nothing'}",
    )
    text_only = f"E2E check {api.run}: text only."
    item = api.prepare(api.submit(), text_only, video=False)
    item = api.approve_running(item)
    number = api.number(item)
    row = next(r for r in api.bill_ads()["support"] if r["placement_number"] == number)
    record_ = api.ok("GET", f"{API}/placements/{number}")
    video = api.raw("GET", f"{API}/placements/{number}/video")
    record(
        "prepare without video: text only, no player, no video link",
        row["message"] == text_only
        and row["video_path"] is None
        and record_["ad"]["has_video"] is False
        and video.status_code == 404,
        f"video {video.status_code}",
    )
    brief = api.raw("GET", f"{API}/bills/{BILL_KEY}/policy-ads").text
    record(
        "the buyer's own brief never prints for a video ad",
        f"E2E check {api.run}: bill_video brief." not in brief,
    )


@scenario("scheduled edits")
def scheduled_edits(api: Api) -> None:
    item = api.prepare(api.submit(), f"E2E check {api.run}: scheduled.")
    item = api.review(item)  # approved, no first day
    old_number = api.number(item)
    revised = api.raw(
        "PUT",
        f"{AI}/requests/{item['id']}",
        "e2e-buyer-a",
        json={
            **api.body(payer_name=f"E2E check new payer {api.run}"),
            "expected_revision": item["revision_number"],
        },
    )
    data = revised.json().get("data", {})
    record(
        "buyer edit of a scheduled approved ad returns it to review",
        revised.status_code == 200 and data.get("status") == "in_review",
        str(revised.status_code),
    )
    hidden = api.raw("GET", f"{API}/placements/{old_number}").status_code
    record(
        "the withdrawn waiting placement has no public record",
        hidden == 404,
        str(hidden),
    )
    item = api.prepare(api.submit(), f"E2E check {api.run}: scheduled again.")
    item = api.review(item)
    staff = api.prepare(item, f"E2E check {api.run}: staff edit before start.")
    record(
        "admin edit of a scheduled approved ad returns it to review",
        staff["status"] == "in_review",
    )


@scenario("running edits")
def running_edits(api: Api) -> None:
    live = api.approve_running(api.submit())
    buyer = api.raw(
        "PUT",
        f"{AI}/requests/{live['id']}",
        "e2e-buyer-a",
        json={
            **api.body(message="E2E check: new words."),
            "expected_revision": live["revision_number"],
        },
    )
    staff = api.raw(
        "POST",
        f"{ADMIN}/requests/{live['id']}/prepare",
        "e2e-admin",
        json={
            "expected_revision": live["revision_number"],
            "public_message": "E2E check: staff change.",
        },
    )
    for who, response in (("buyer", buyer), ("admin", staff)):
        record(
            f"{who} edit of a running ad is refused with 409 policy-ads-live",
            response.status_code == 409
            and response.json()["type"].endswith("policy-ads-live"),
            str(response.status_code),
        )


@scenario("suspend and replace")
def suspend_and_replace(api: Api) -> None:
    first = f"E2E check {api.run}: first wording."
    item = api.prepare(api.submit(), first)
    item = api.review(
        item,
        runs_from=(today() - timedelta(days=1)).isoformat(),
        runs_until=(today() + timedelta(days=20)).isoformat(),
        amount_paid_cents=12345,
    )
    old_number = api.number(item)
    item = api.suspend(item, "E2E check: replacing the wording.")
    replacement = f"E2E check {api.run}: replacement wording."
    item = api.approve_running(api.prepare(item, replacement))
    new_number = api.number(item)
    support = {r["placement_number"]: r for r in api.bill_ads()["support"]}
    old = api.ok("GET", f"{API}/placements/{old_number}")
    record(
        "the replacement runs under its own placement number",
        new_number != old_number
        and new_number in support
        and old_number not in support
        and support[new_number]["message"] == replacement,
        f"old {old_number}, new {new_number}",
    )
    expected_start = (today() - timedelta(days=1)).isoformat()
    record(
        "the suspended record keeps its dates, stopped date, status and version",
        old["state"] == "suspended"
        and old["runs_from"] == expected_start
        and old["runs_until"] == (today() + timedelta(days=20)).isoformat()
        and old["stopped_on"] == today().isoformat()
        and old["ad"]["message"] == first
        and old["amount_paid_cents"] == 12345
        and old["ad"]["video_path"] is None,
        f"state {old['state']}, from {old['runs_from']}, stopped {old['stopped_on']}",
    )


@scenario("written positions")
def written_positions(api: Api) -> None:
    message = f"E2E check {api.run}: read the bill at {REVISOR}"
    item = api.approve_running(api.submit(request_type="bill_written", message=message))
    rows = api.bill_ads()["written_positions"]
    record(
        "a written position citing the Revisor publishes with the link",
        any(r["message"] == message and REVISOR in r["message"] for r in rows),
    )
    row = next((r for r in rows if r["message"] == message), {})
    record(
        "a written position names its author and no payer or record link",
        row.get("payer_name") is None
        and (row.get("author") or {}).get("name") == f"E2E check author {api.run}"
        and row.get("record_path") is None,
    )
    placement = api.raw("GET", f"{API}/placements/{api.number(item)}").status_code
    record(
        "a written position has no public placement record",
        placement == 404,
        str(placement),
    )
    unscheduled = api.submit(
        request_type="bill_written", message=f"E2E check {api.run}: dated"
    )
    dated = api.raw(
        "POST",
        f"{ADMIN}/requests/{unscheduled['id']}/review",
        "e2e-admin",
        json={
            "expected_revision": unscheduled["revision_number"],
            "action": "approve",
            "runs_from": today().isoformat(),
        },
    )
    record(
        "a written position refuses run dates",
        dated.status_code == 422,
        str(dated.status_code),
    )
    transfer = api.submit(
        request_type="bill_written",
        message=f"E2E check {api.run}: files at https://we.tl/t-check{api.run}",
    )
    sent_back = api.review(
        transfer, "request_changes", note="E2E check: remove the transfer link."
    )
    public = api.raw("GET", f"{API}/bills/{BILL_KEY}/policy-ads").text
    record(
        "a written position with a WeTransfer link is sent back and never publishes",
        sent_back["status"] == "changes_requested"
        and f"t-check{api.run}" not in public,
    )
    staff_words = api.raw(
        "POST",
        f"{ADMIN}/requests/{transfer['id']}/prepare",
        "e2e-admin",
        json={"expected_revision": 1, "public_message": "Staff words"},
    )
    record(
        "staff cannot rewrite a written position's words",
        staff_words.status_code in {409, 422},
        str(staff_words.status_code),
    )


@scenario("payer names")
def payer_names(api: Api) -> None:
    api.approve_running(api.submit(payer_name="Example.com Inc"))
    payers = [r["payer_name"] for r in api.bill_ads()["support"]]
    record("payer 'Example.com Inc' is approved and shown", "Example.com Inc" in payers)


@scenario("file paths")
def file_paths(api: Api) -> None:
    # Real files outside the test file folder; the slashes are sent encoded, so the
    # server receives `..` and absolute paths exactly as written here.
    here = Path(__file__).resolve()
    tries = {
        "up out of the folder": "..%2F..%2Fscripts%2Fpolicy_ads_local_api_checks.py",
        "up from a file key": "policy-ads%2F..%2F..%2F..%2Fscripts%2F" + here.name,
        "absolute path": quote(str(here), safe=""),
        "unknown file id": "policy-ads/00000000-0000-4000-8000-000000000000",
    }
    codes = {
        name: api.raw("GET", f"/e2e-files/{path}").status_code
        for name, path in tries.items()
    }
    record(
        "the test file route refuses ../, absolute paths and unknown ids (404)",
        all(code == 404 for code in codes.values()),
        ", ".join(f"{name} {code}" for name, code in codes.items()),
    )


@scenario("counts")
def counts(api: Api) -> None:
    live = api.approve_running(api.submit())
    number = api.number(live)
    before = api.ok("GET", f"{AI}/requests/{live['id']}", "e2e-buyer-a")["results"]
    codes = [
        api.raw(
            "POST", f"{API}/placements/{number}/counts", json={"kind": kind}
        ).status_code
        for kind in ("shown", "shown", "opened")
    ]
    after = api.ok("GET", f"{AI}/requests/{live['id']}", "e2e-buyer-a")["results"]
    record(
        "a running placement accepts counts; results read 'not counted' until then",
        codes == [204, 204, 204]
        and before
        == {"times_shown": None, "times_opened": None, "counts_through": None}
        and after["times_shown"] == 2
        and after["times_opened"] == 1,
        f"{codes}, before {before}, after {after}",
    )
    scheduled = api.review(api.prepare(api.submit(), "E2E check: scheduled count."))
    ended = api.review(
        api.prepare(api.submit(), "E2E check: ended count."),
        runs_from=(today() - timedelta(days=9)).isoformat(),
        runs_until=(today() - timedelta(days=2)).isoformat(),
    )
    suspended = api.suspend(api.approve_running(api.submit()))
    refused = {
        "scheduled": api.number(scheduled),
        "ended": api.number(ended),
        "suspended": api.number(suspended),
        "never issued": 9_999_999,
    }
    codes = {
        label: api.raw(
            "POST", f"{API}/placements/{n}/counts", json={"kind": "shown"}
        ).status_code
        for label, n in refused.items()
    }
    record(
        "counts are refused for scheduled, ended, suspended and unknown numbers",
        all(code == 404 for code in codes.values()),
        str(codes),
    )
    bad = api.raw(
        "POST", f"{API}/placements/{number}/counts", json={"kind": "clicked"}
    ).status_code
    record("an unknown count kind is refused (422)", bad == 422, str(bad))


@scenario("legislator content")
def legislator_content(api: Api) -> None:
    lid = api.legislator_id
    body = {"issue": "E2E check", "body": f"E2E check {api.run}: legislator's words."}
    refused = {
        "owner via /me": api.raw(
            "POST", f"{ME}/legislator/{lid}/positions", "e2e-candidate-owner", json=body
        ),
        "stranger via /me": api.raw(
            "POST", f"{ME}/legislator/{lid}/positions", "e2e-stranger", json=body
        ),
        "owner via admin": api.raw(
            "POST",
            f"{ADMIN}/legislators/{lid}/positions",
            "e2e-candidate-owner",
            json=body,
        ),
        "buyer via admin": api.raw(
            "POST", f"{ADMIN}/legislators/{lid}/positions", "e2e-buyer-a", json=body
        ),
    }
    record(
        "a non-admin and the candidate owner cannot post to a legislator profile",
        all(r.status_code == 403 for r in refused.values())
        and refused["owner via /me"].json()["type"].endswith("profile-claims-not-open"),
        ", ".join(f"{k} {v.status_code}" for k, v in refused.items()),
    )
    created = api.raw(
        "POST", f"{ADMIN}/legislators/{lid}/positions", "e2e-admin", json=body
    )
    public = api.ok("GET", f"{API}/profiles/legislator/{LEGISLATOR_SLUG}/own-content")
    shown = [p for p in public["positions"] if p["body"] == body["body"]]
    keys = set(shown[0]) if shown else set()
    allowed = {"id", "issue", "body", "bill", "published_at", "edited_at", "version"}
    record(
        "an admin post shows on the legislator's public own-content",
        created.status_code == 201 and len(shown) == 1,
        str(created.status_code),
    )
    own_video = public.get("own_video") or {}
    private_video = {"review_status", "review_note", "note", "is_public"} & set(
        own_video
    )
    record(
        "public own-content carries no private fields",
        keys <= allowed and not private_video,
        f"position keys {sorted(keys)}, video keys {sorted(own_video)}",
    )
    position = shown[0]
    api.ok(
        "DELETE",
        f"{ADMIN}/legislators/{lid}/positions/{position['id']}",
        "e2e-admin",
        json={"expected_version": position["version"]},
    )


@scenario("candidate owner")
def candidate_owner(api: Api) -> None:
    base = f"{ME}/candidate/{api.candidate_id}"
    body = {"issue": "E2E check", "body": f"E2E check {api.run}: owner's words."}
    stranger = api.raw("POST", f"{base}/positions", "e2e-stranger", json=body)
    record(
        "a stranger cannot post to the candidate's profile",
        stranger.status_code == 403,
        str(stranger.status_code),
    )
    created = api.ok("POST", f"{base}/positions", "e2e-candidate-owner", json=body)
    position = next(p for p in created["positions"] if p["body"] == body["body"])
    edited_text = f"E2E check {api.run}: owner's edited words."
    edited = api.ok(
        "PUT",
        f"{base}/positions/{position['id']}",
        "e2e-candidate-owner",
        json={
            **body,
            "body": edited_text,
            "bill_key": BILL_KEY,
            "expected_version": position["version"],
        },
    )
    after = next(p for p in edited["positions"] if p["id"] == position["id"])
    public = api.ok("GET", f"{API}/profiles/candidate/{api.candidate_id}/own-content")
    record(
        "the candidate owner adds and edits a position, shown publicly",
        after["body"] == edited_text
        and after["edited_at"] is not None
        and (after["bill"] or {}).get("bill_key") == BILL_KEY
        and any(p["body"] == edited_text for p in public["positions"]),
    )
    removed = api.ok(
        "DELETE",
        f"{base}/positions/{position['id']}",
        "e2e-candidate-owner",
        json={"expected_version": after["version"]},
    )
    record(
        "the candidate owner removes a position",
        all(p["id"] != position["id"] for p in removed["positions"]),
    )


@scenario("privacy")
def privacy(api: Api) -> None:
    secrets = {
        api.contact["email"],
        api.contact["other"],
        "e2e-buyer-a-review@example.com",
        "e2e-buyer-b-review@example.com",
        "612-555-0142",
        "ask for the B office",
    }
    mine = api.ok("GET", f"{AI}/requests", "e2e-buyer-a")
    detail = api.ok("GET", f"{AI}/requests/{mine[0]['id']}", "e2e-buyer-a")
    record(
        "the buyer's own view does carry the private contact (so the check means something)",
        detail["current"]["review_contact"]["email"] in secrets,
    )
    paths = [
        f"{API}/bills/{BILL_KEY}/policy-ads",
        f"{API}/bills/{BILL_KEY}",
        f"{API}/bills?q=E2E",
        f"{API}/profiles/legislator/{LEGISLATOR_SLUG}/policy-ads",
        f"{API}/profiles/legislator/{api.legislator_id}/policy-ads",
        f"{API}/profiles/candidate/{api.candidate_id}/policy-ads",
        f"{API}/profiles/legislator/{LEGISLATOR_SLUG}/own-content",
        f"{API}/profiles/candidate/{api.candidate_id}/own-content",
        f"{API}/profiles/legislator/{api.legislator_id}/own-video/media",
        f"{API}/profiles/legislator/{api.legislator_id}/own-video/captions",
    ]
    numbers = set()
    for request in mine:
        if request.get("placement"):
            numbers.add(request["placement"]["placement_number"])
    admin_rows = api.ok("GET", f"{ADMIN}/requests?status=all&limit=100", "e2e-admin")
    for row in admin_rows:
        for placement in [row.get("placement"), *(row.get("placements") or [])]:
            if placement:
                numbers.add(placement["placement_number"])
    for number in sorted(numbers):
        paths += [
            f"{API}/placements/{number}",
            f"{API}/placements/{number}/video",
            f"{API}/placements/{number}/captions",
        ]
    leaks = []
    for path in paths:
        response = api.raw("GET", path)
        text = response.text + " " + response.headers.get("location", "")
        if any(secret in text for secret in secrets):
            leaks.append(f"{path} carries a private contact detail")
    record(
        "no private email or 'Another way to reach you' in any public response",
        not leaks,
        "; ".join(leaks) or f"{len(paths)} public responses read",
    )


def tidy(api: Api) -> None:
    """Suspend this run's ads that are still running, so the seeded ones stay alone."""
    tidied = 0
    for request_id in api.created:
        detail = api.ok("GET", f"{ADMIN}/requests/{request_id}", "e2e-admin")
        running = any(p["state"] == "running" for p in detail.get("placements") or [])
        if detail["status"] == "approved" and running:
            api.suspend(detail, "E2E check: tidy up after the run.")
            tidied += 1
    print(f"Tidied: suspended {tidied} running ad(s) this run created")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--base", default="http://127.0.0.1:8765")
    args = parser.parse_args()
    if urlparse(args.base).hostname not in {"127.0.0.1", "localhost"}:
        raise SystemExit("These checks write records: run them only against localhost.")
    api = Api(args.base, str(int(time.time())))
    try:
        api.http.get("/healthz").raise_for_status()
    except httpx.HTTPError as error:
        raise SystemExit(
            f"The harness is not answering at {args.base}: {type(error).__name__}"
        )
    for step in (
        setup,
        signed_out,
        submission,
        isolation,
        admin_actions,
        prepare_with_and_without_video,
        scheduled_edits,
        running_edits,
        suspend_and_replace,
        written_positions,
        payer_names,
        counts,
        file_paths,
        legislator_content,
        candidate_owner,
        privacy,
    ):
        step(api)
    try:
        tidy(api)
    except Failed as error:
        print(f"Tidy up failed: {error}")
    failed = [name for ok, name, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)} passed, {len(failed)} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
