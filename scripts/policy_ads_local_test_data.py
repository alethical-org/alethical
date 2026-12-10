#!/usr/bin/env python3
"""Rebuild the local policy ads test database and fill it with marked test records.

Guide: docs/operations/policy-ads-local-testing.md.

Each run starts over: it drops and recreates the local `alethical_policy_ads_e2e`
database (never any other), migrates it to the newest schema, loads the sample
records, copies bill HF 5162 from Alethical's public API (read only), adds a test
legislator, a test candidate and the test accounts, and then files every kind of
policy ad request through the real API, in every review state. Every record it adds
is named "E2E test ...". Files go to the local test folder the harness plays them from.

    uv run python scripts/policy_ads_local_test_data.py
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import policy_ads_local_server as harness  # noqa: E402

ROOT = harness.ROOT
BILL_KEY = "94-2026-HF5162"
PUBLIC_API = "https://api.alethical.com/api/v1"
LEGISLATOR_SLUG = "e2e-test-legislator"
LEGISLATOR_NAME = "E2E test Legislator Robin Example"
CANDIDATE_NAME = "E2E test Candidate Jordan Example"
CANDIDATE_ID = hashlib.sha256(b"E2E test candidate").hexdigest()
BUYER_A_CONTACT = {
    "email": "e2e-buyer-a-review@example.com",
    "other": "E2E private contact: text 612-555-0142 after 5 pm",
}
BUYER_B_CONTACT = {
    "email": "e2e-buyer-b-review@example.com",
    "other": "E2E private contact: ask for the B office",
}
AI = "/api/v1/finance/policy-ads"
ADMIN = "/api/v1/admin/policy-ads"
ME = "/api/v1/me/profile-content"
# The public reads send a browser identity; Cloudflare refuses a bare script.
BROWSER_HEADERS = {
    "accept": "application/json",
    "accept-language": "en-US,en;q=0.9",
    "user-agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
    ),
    "origin": "https://www.alethical.com",
    "referer": "https://www.alethical.com/",
}


def say(message: str) -> None:
    print(message, flush=True)


# --- 1. A fresh database ------------------------------------------------------------


def recreate_database(url: str) -> None:
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url

    target = make_url(url)
    if target.database != harness.DATABASE_NAME:
        raise SystemExit(f"Refusing to drop {target.database!r}")
    maintenance = create_engine(
        target.set(database="postgres"), isolation_level="AUTOCOMMIT"
    )
    with maintenance.connect() as connection:
        connection.execute(
            text(f'DROP DATABASE IF EXISTS "{harness.DATABASE_NAME}" WITH (FORCE)')
        )
        connection.execute(text(f'CREATE DATABASE "{harness.DATABASE_NAME}"'))
    maintenance.dispose()
    say(f"Recreated database {harness.DATABASE_NAME}")


def run(*command: str) -> None:
    env = {**os.environ, "ALETHICAL_DATABASE_TARGET": "local"}
    subprocess.run(command, cwd=ROOT, env=env, check=True)


def migrate_and_load_samples() -> None:
    run(sys.executable, "-m", "alembic", "upgrade", "head")
    run(sys.executable, "scripts/load_sample_data.py")
    say("Migrated to head and loaded the sample records")


# --- 2. Records no API creates --------------------------------------------------------


def public_read(path: str) -> dict:
    request = urllib.request.Request(f"{PUBLIC_API}{path}", headers=BROWSER_HEADERS)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)["data"]


def copy_bill(db) -> None:
    """Bill HF 5162 with its versions and sections, read from the public API."""
    from sqlalchemy import select

    from alethical.db import models as m

    if db.scalar(select(m.Bill).where(m.Bill.bill_key == BILL_KEY)) is not None:
        say(f"{BILL_KEY} already held")
        return
    detail = public_read(f"/bills/{BILL_KEY}?include=ai_analysis")
    versions = public_read(f"/bills/{BILL_KEY}/versions")
    session = db.scalar(
        select(m.LegislativeSession).where(
            m.LegislativeSession.slug == detail["session"]["slug"]
        )
    )
    house = db.scalar(select(m.Chamber).where(m.Chamber.slug == "house"))
    bill = m.Bill(
        session_id=session.id,
        chamber_id=house.id,
        bill_key=BILL_KEY,
        file_type="HF",
        file_number=5162,
        title=detail["title"],
        description=detail.get("description"),
        current_status=detail.get("current_status"),
        official_url=detail["official_url"],
        is_omnibus=bool(detail.get("is_omnibus")),
        latest_action_at=detail.get("latest_action_at"),
    )
    db.add(bill)
    db.flush()
    for order, version in enumerate(versions, start=1):
        row = m.BillVersion(
            bill_id=bill.id,
            version_code=version["version_code"],
            version_name=version.get("version_name"),
            sequence_number=order,
            document_date=version.get("document_date"),
            html_url=version.get("html_url"),
            pdf_url=version.get("pdf_url"),
            is_current=bool(version.get("is_current")),
        )
        db.add(row)
        db.flush()
        text = public_read(f"/bills/{BILL_KEY}/versions/{version['version_code']}/text")
        for section in text["sections"]:
            db.add(
                m.BillVersionSection(
                    bill_version_id=row.id,
                    section_id_text=section["section_id"],
                    source_order=section["source_order"],
                    section_heading=section.get("heading"),
                    article_heading=section.get("article_heading"),
                    raw_text=section["text"],
                    body_blocks=section.get("body_blocks"),
                )
            )
    if detail.get("ai_summary"):
        db.add(
            m.AIEnrichment(
                bill_id=bill.id,
                enrichment_type=m.EnrichmentType.bill_summary,
                model_name="copied-from-public-record",
                content_json=detail["ai_summary"],
                source_version_hash="e2e-copy",
                is_current=True,
            )
        )
    db.flush()
    say(f"Copied {BILL_KEY} ({len(versions)} version(s)) from the public API")


def add_people(db) -> dict:
    """The test legislator, the test candidate, the test accounts and the claim."""
    from sqlalchemy import select, text

    from alethical.db import models as m

    # Supabase provides auth.users in real databases; the local copy gets the same
    # shape the backend tests use, so the routes that join it can run.
    db.execute(text("CREATE SCHEMA IF NOT EXISTS auth"))
    db.execute(
        text(
            "CREATE TABLE IF NOT EXISTS auth.users ("
            "id uuid PRIMARY KEY, email text, email_confirmed_at timestamptz,"
            " deleted_at timestamptz, banned_until timestamptz,"
            " is_anonymous boolean NOT NULL DEFAULT false)"
        )
    )

    minnesota = db.scalar(
        select(m.Jurisdiction).where(m.Jurisdiction.slug == "minnesota")
    )
    legislator = m.Legislator(
        jurisdiction_id=minnesota.id,
        slug=LEGISLATOR_SLUG,
        full_name=LEGISLATOR_NAME,
        sort_name="Example, Robin (E2E test)",
        first_name="Robin",
        last_name="Example",
    )
    db.add(legislator)
    db.flush()
    district = db.scalar(
        select(m.District)
        .join(m.Chamber, m.Chamber.id == m.District.chamber_id)
        .where(m.Chamber.slug == "house")
        .limit(1)
    )
    session = db.scalar(
        select(m.LegislativeSession).where(
            m.LegislativeSession.slug == "94-2025-regular"
        )
    )
    if district is not None and session is not None:
        db.add(
            m.LegislatorServicePeriod(
                legislator_id=legislator.id,
                session_id=session.id,
                chamber_id=district.chamber_id,
                district_id=district.id,
                party="E2E test party",
            )
        )
    db.add(
        m.CandidateRecord(
            id=CANDIDATE_ID,
            election_id="e2e-test",
            election_date=date.today() + timedelta(days=60),
            source_sha256="e" * 64,
            checked_at=datetime.now(timezone.utc),
            public_payload={
                "candidate": {
                    "id": CANDIDATE_ID,
                    "name": CANDIDATE_NAME,
                    "party": "NONPARTISAN",
                },
                "election": {
                    "id": "e2e-test",
                    "date": (date.today() + timedelta(days=60)).isoformat(),
                    "type": "general",
                    "label": "E2E test general election",
                },
                "office": "E2E test office",
                "votingArea": "E2E test district",
                "source": {
                    "authority": "E2E test record (not an official source)",
                    "url": "https://example.test/e2e-candidate",
                    "checkedDate": date.today().isoformat(),
                    "retained": True,
                },
            },
        )
    )
    users = {}
    for token, details in harness.ROLES.items():
        user = m.UserAccount(
            primary_email=details["email"],
            display_name=details["name"],
            is_active=True,
        )
        db.add(user)
        db.flush()
        users[token] = user.id
        # A confirmed sign-in for each test account, as Supabase records it. The
        # candidate claim routes read it; without it the owner cannot manage.
        subject = uuid.uuid5(uuid.NAMESPACE_URL, f"policy-ads-e2e:{details['email']}")
        db.execute(
            text(
                "INSERT INTO auth.users (id, email, email_confirmed_at)"
                " VALUES (:id, :email, CURRENT_TIMESTAMP)"
            ),
            {"id": subject, "email": details["email"]},
        )
        db.add(
            m.AuthIdentity(
                user_id=user.id,
                provider="supabase",
                provider_subject=str(subject),
                email=details["email"],
                email_verified_at=datetime.now(timezone.utc),
            )
        )
    db.add(
        m.CandidateClaim(
            candidate_id=CANDIDATE_ID,
            user_id=users["e2e-candidate-owner"],
            status="approved",
            evidence_url="https://example.test/e2e-campaign",
            request_note="E2E test claim, approved for local testing.",
            reviewed_at=datetime.now(timezone.utc),
        )
    )
    db.flush()
    say(f"Added {LEGISLATOR_NAME}, {CANDIDATE_NAME} and {len(users)} test accounts")
    return {"legislator_id": str(legislator.id)}


# --- 3. Test files ----------------------------------------------------------------------


def make_video(folder: Path, name: str, pattern: str, tone: int) -> Path:
    """A 4-second playable MP4 (ffmpeg's test patterns), or a placeholder without it."""
    path = folder / name
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        subprocess.run(
            [
                ffmpeg,
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"{pattern}=size=640x360:rate=24:duration=4",
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency={tone}:duration=4",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-shortest",
                "-movflags",
                "+faststart",
                str(path),
            ],
            check=True,
        )
    else:
        say("ffmpeg not found: videos are placeholders that will not play")
        path.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64)
    return path


def make_files() -> dict[str, bytes]:
    folder = Path(tempfile.mkdtemp(prefix="policy-ads-e2e-"))
    videos = {
        "support": make_video(folder, "support.mp4", "testsrc", 440),
        "oppose": make_video(folder, "oppose.mp4", "smptebars", 330),
        "profile": make_video(folder, "profile.mp4", "testsrc2", 550),
        "own": make_video(folder, "own.mp4", "rgbtestsrc", 660),
    }
    files = {name: path.read_bytes() for name, path in videos.items()}
    shutil.rmtree(folder)
    files["captions"] = (
        b"WEBVTT\n\n00:00.000 --> 00:02.000\nE2E test captions, first line.\n\n"
        b"00:02.000 --> 00:04.000\nE2E test captions, second line.\n"
    )
    files["pdf"] = b"%PDF-1.4\n% E2E test supporting file\n%%EOF\n"
    return files


# --- 4. Requests through the real API ---------------------------------------------------


class Api:
    def __init__(self, client) -> None:
        self.client = client

    def call(self, method: str, path: str, token: str | None = None, **kwargs):
        headers = dict(kwargs.pop("headers", {}))
        if token:
            headers["Authorization"] = f"Bearer {token}"
        response = self.client.request(method, path, headers=headers, **kwargs)
        if response.status_code >= 400:
            raise SystemExit(
                f"{method} {path} as {token}: {response.status_code} {response.text}"
            )
        return response.json()["data"] if response.content else None

    def upload(self, path: str, token: str, content: bytes, content_type: str):
        return self.call(
            "POST",
            path,
            token,
            content=content,
            headers={"Content-Type": content_type},
        )


def bill(section: int, position: str = "support") -> dict:
    return {
        "bill_key": BILL_KEY,
        "version_code": "0",
        "section_source_order": section,
        "position": position,
    }


def seed_requests(api: Api, files: dict, legislator_id: str) -> list[str]:
    from alethical.api.services.policy_ads import today

    on = today()
    running = {
        "runs_from": on.isoformat(),
        "runs_until": (on + timedelta(30)).isoformat(),
    }
    log = []

    def submit(token: str, **body) -> dict:
        body.setdefault("review_contact", BUYER_A_CONTACT)
        if body["request_type"] != "bill_written":
            body.setdefault("payer_name", "E2E test Families for Fair Rates")
            body.setdefault("sponsor_type", "committee")
        return api.call("POST", f"{AI}/requests", token, json=body)

    def prepare(item: dict, wording: str, video: str | None, captions=False) -> dict:
        body = {"expected_revision": item["revision_number"], "public_message": wording}
        if video:
            body["video_file_id"] = api.upload(
                f"{ADMIN}/requests/{item['id']}/files?kind=video&filename={video}.mp4",
                "e2e-admin",
                files[video],
                "video/mp4",
            )["id"]
        if captions:
            body["captions_file_id"] = api.upload(
                f"{ADMIN}/requests/{item['id']}/files?kind=captions&filename=final.vtt",
                "e2e-admin",
                files["captions"],
                "text/vtt",
            )["id"]
        return api.call(
            "POST", f"{ADMIN}/requests/{item['id']}/prepare", "e2e-admin", json=body
        )

    def review(item: dict, action: str = "approve", **fields) -> dict:
        return api.call(
            "POST",
            f"{ADMIN}/requests/{item['id']}/review",
            "e2e-admin",
            json={
                "expected_revision": item["revision_number"],
                "action": action,
                **fields,
            },
        )

    def note(label: str, item: dict) -> None:
        placements = item.get("placements") or []
        number = placements[-1]["placement_number"] if placements else None
        state = placements[-1]["state"] if placements else None
        log.append(
            f"{label}: status {item['status']}"
            + (f", placement {number} ({state})" if number else "")
        )

    # Bill video ads: support with video and captions, oppose with video, text only.
    supporting = api.upload(
        f"{AI}/files?kind=supporting&filename=e2e-brief.pdf",
        "e2e-buyer-a",
        files["pdf"],
        "application/pdf",
    )
    item = submit(
        "e2e-buyer-a",
        request_type="bill_video",
        bill=bill(1),
        message="E2E test brief: please cut our 30-second spot about the rate cap.",
        supporting_file_ids=[supporting["id"]],
    )
    item = prepare(item, "E2E test: cap credit card rates at 10%.", "support", True)
    note(
        "Bill video, support, video and captions, paid",
        review(item, **running, amount_paid_cents=240000),
    )

    item = submit(
        "e2e-buyer-a",
        request_type="bill_video",
        bill=bill(2, "oppose"),
        message="E2E test brief: oppose the cap.",
        payer_name="E2E test Lenders Council",
        sponsor_type="company",
    )
    item = prepare(item, "E2E test: a 10% cap would cut off credit.", "oppose")
    note("Bill video, oppose, video only, amount not recorded", review(item, **running))

    item = submit(
        "e2e-buyer-a",
        request_type="bill_video",
        bill=bill(3),
        message="E2E test brief: text only is fine.",
        payer_name="E2E test Neighbors for Fair Credit",
        sponsor_type="individual",
    )
    item = prepare(item, "E2E test: ask your legislator about HF 5162.", None)
    note(
        "Bill video, support, text only, paid",
        review(item, **running, amount_paid_cents=50000),
    )

    # Written positions: with an organization, without one, citing the Revisor,
    # and one sent back for its file-transfer link.
    for label, body in (
        (
            "Written position, with organization",
            {
                "bill": bill(1),
                "message": "E2E test: we support a 10% cap for Minnesota families.",
                "author": {
                    "name": "E2E test Dana Sample",
                    "organization": "E2E test Sample Network",
                },
            },
        ),
        (
            "Written position, no organization",
            {
                "bill": bill(4, "oppose"),
                "message": "E2E test: I oppose this cap as written.",
                "author": {"name": "E2E test Lee Writer"},
            },
        ),
        (
            "Written position citing the Revisor",
            {
                "bill": bill(5),
                "message": (
                    "E2E test: read the bill at "
                    "https://www.revisor.mn.gov/bills/94/2026/0/HF/5162/versions/0/"
                ),
                "author": {"name": "E2E test Casey Citer"},
            },
        ),
    ):
        item = submit("e2e-buyer-a", request_type="bill_written", **body)
        # A written position is free and never scheduled: the API refuses run dates
        # or a payment on one, and approving it publishes it.
        note(label, review(item))
    item = submit(
        "e2e-buyer-a",
        request_type="bill_written",
        bill=bill(2),
        message="E2E test: we support it. Files: https://we.tl/t-e2etest123",
        author={"name": "E2E test Taylor Transfer"},
    )
    note(
        "Written position with a WeTransfer link",
        review(
            item,
            "request_changes",
            note="E2E test: remove the file-transfer link; send files by email.",
        ),
    )

    # Profile video ads on the legislator and on the candidate.
    item = submit(
        "e2e-buyer-a",
        request_type="profile_video",
        profile={"kind": "legislator", "id": LEGISLATOR_SLUG},
        bill=bill(1),
        message="E2E test brief: thank the legislator for HF 5162.",
    )
    item = prepare(item, "E2E test: thank Robin Example for HF 5162.", "profile")
    note(
        "Profile video on the legislator",
        review(item, **running, amount_paid_cents=120000),
    )
    item = submit(
        "e2e-buyer-a",
        request_type="profile_video",
        profile={"kind": "candidate", "id": CANDIDATE_ID},
        message="E2E test brief: ask the candidate about credit card rates.",
        payer_name="E2E test Voters for Lower Rates",
    )
    item = prepare(
        item, "E2E test: ask Jordan Example about card rates.", "profile", True
    )
    note("Profile video on the candidate", review(item, **running))

    # Print.
    item = submit(
        "e2e-buyer-a",
        request_type="print",
        bill=bill(1),
        message="E2E test print ad: cap credit card rates at 10%.",
        print_format="E2E test: half page, black and white, community newsletter",
    )
    note("Print ad", review(item, **running, amount_paid_cents=30000))

    # Declined.
    item = submit(
        "e2e-buyer-a",
        request_type="bill_video",
        bill=bill(2, "oppose"),
        message="E2E test brief: an ad about a person, which review declines.",
    )
    note(
        "Declined",
        review(item, "decline", note="E2E test: ads address a policy, not a person."),
    )

    # Suspended with a replacement running: it ran from 2 days ago, was suspended,
    # and a replacement revision was reviewed and runs under its own placement.
    item = submit(
        "e2e-buyer-a",
        request_type="bill_video",
        bill=bill(1),
        message="E2E test brief: first cut.",
        payer_name="E2E test Replacement Committee",
    )
    item = prepare(item, "E2E test: the first wording, later replaced.", "support")
    item = review(
        item,
        runs_from=(on - timedelta(2)).isoformat(),
        runs_until=(on + timedelta(30)).isoformat(),
        amount_paid_cents=80000,
    )
    item = api.call(
        "POST",
        f"{ADMIN}/requests/{item['id']}/suspend",
        "e2e-admin",
        json={
            "expected_revision": item["revision_number"],
            "reason": "E2E test: wording replaced at the buyer's request.",
        },
    )
    item = prepare(item, "E2E test: the replacement wording.", "support", True)
    note("Suspended, replacement running", review(item, **running))

    # Suspended with no replacement.
    item = submit(
        "e2e-buyer-a",
        request_type="bill_video",
        bill=bill(3, "oppose"),
        message="E2E test brief: suspended and left that way.",
        payer_name="E2E test Suspended Sponsor",
    )
    item = prepare(item, "E2E test: an ad staff suspended.", "oppose")
    item = review(item, runs_from=(on - timedelta(1)).isoformat())
    item = api.call(
        "POST",
        f"{ADMIN}/requests/{item['id']}/suspend",
        "e2e-admin",
        json={
            "expected_revision": item["revision_number"],
            "reason": "E2E test: misstated the bill.",
        },
    )
    note("Suspended", item)

    # Scheduled: approved, no first day yet.
    item = submit(
        "e2e-buyer-a",
        request_type="bill_video",
        bill=bill(4),
        message="E2E test brief: waiting on payment.",
        payer_name="E2E test Scheduled Sponsor",
    )
    item = prepare(item, "E2E test: approved and waiting for its first day.", "support")
    note("Scheduled (approved, no first day)", review(item))

    # Ended: ran 20 to 5 days ago.
    item = submit(
        "e2e-buyer-a",
        request_type="bill_video",
        bill=bill(5, "oppose"),
        message="E2E test brief: a past run.",
        payer_name="E2E test Ended Sponsor",
    )
    item = prepare(item, "E2E test: an ad that has ended.", "oppose")
    note(
        "Ended",
        review(
            item,
            runs_from=(on - timedelta(20)).isoformat(),
            runs_until=(on - timedelta(5)).isoformat(),
            amount_paid_cents=60000,
        ),
    )

    # Waiting in the review queue: 1 brief with nothing prepared, 1 ready to approve.
    item = submit(
        "e2e-buyer-a",
        request_type="bill_video",
        bill=bill(2),
        message="E2E test brief: new in the queue, nothing prepared yet.",
    )
    note("In review, not prepared", item)
    item = submit(
        "e2e-buyer-a",
        request_type="bill_video",
        bill=bill(3),
        message="E2E test brief: prepared and ready for approval.",
    )
    note(
        "In review, prepared",
        prepare(item, "E2E test: prepared wording awaiting approval.", "support"),
    )

    # Buyer B owns 1 request, to prove each customer sees only its own.
    item = submit(
        "e2e-buyer-b",
        request_type="bill_video",
        bill=bill(1, "oppose"),
        message="E2E test brief from buyer B.",
        payer_name="E2E test Buyer B Committee",
        review_contact=BUYER_B_CONTACT,
    )
    note("Buyer B, in review", item)

    # 2 more running text-only profile ads on the legislator, 1 tied to a bill and 1
    # not, so the profile shows 3 paid ads. They come last so the earlier placement
    # numbers stay as the end-to-end checks expect.
    for extra, wording in (
        (
            {"bill": bill(2, "oppose")},
            "E2E test: tell Robin Example a 10% cap would cut off credit.",
        ),
        ({}, "E2E test: thank Robin Example for meeting renters."),
    ):
        item = submit(
            "e2e-buyer-a",
            request_type="profile_video",
            profile={"kind": "legislator", "id": LEGISLATOR_SLUG},
            message="E2E test brief: profile text ad.",
            payer_name="E2E test Profile Payer",
            **extra,
        )
        item = prepare(item, wording, None)
        note("Profile text ad on the legislator", review(item, **running))

    # A legislator's own words and video, posted by staff through the admin routes.
    # 2 positions share 1 issue, so each one's Report this can be told apart.
    staff = f"{ADMIN}/legislators/{legislator_id}"
    for issue, text, bill_key in (
        (
            "E2E test Consumer credit",
            "E2E test: I wrote HF 5162 to cap card rates at 10%.",
            BILL_KEY,
        ),
        (
            "E2E test Consumer credit",
            "E2E test second position: payday lenders need the same cap.",
            None,
        ),
        ("E2E test Housing", "E2E test: build more homes near transit.", None),
    ):
        body = {"issue": issue, "body": text}
        if bill_key:
            body["bill_key"] = bill_key
        api.call("POST", f"{staff}/positions", "e2e-admin", json=body)
    video = api.call(
        "PUT",
        f"{staff}/video?filename=own.mp4",
        "e2e-admin",
        content=files["own"],
        headers={"Content-Type": "video/mp4"},
    )["own_video"]
    video = api.call(
        "PUT",
        f"{staff}/video/captions",
        "e2e-admin",
        content=files["captions"],
        headers={"Content-Type": "text/vtt"},
    )["own_video"]
    video = api.call(
        "PUT",
        f"{staff}/video/transcript",
        "e2e-admin",
        json={
            "text": "E2E test transcript: hello, neighbors.",
            "expected_version": video["version"],
        },
    )["own_video"]
    reviewed = api.call(
        "POST",
        f"{ADMIN}/own-videos/legislator/{legislator_id}/review",
        "e2e-admin",
        json={"action": "approve", "expected_version": video["version"]},
    )
    log.append(
        f"Legislator own content: 3 positions, own video {reviewed['review_status']}"
    )

    # The candidate owner's own positions, 2 of them under 1 issue.
    owner = f"{ME}/candidate/{CANDIDATE_ID}"
    for issue, text in (
        ("E2E test Housing", "E2E test: more homes near transit."),
        ("E2E test Consumer credit", "E2E test: lower card rates for families."),
        (
            "E2E test Consumer credit",
            "E2E test second position: no fees for paying a card on time.",
        ),
    ):
        api.call(
            "POST",
            f"{owner}/positions",
            "e2e-candidate-owner",
            json={"issue": issue, "body": text},
        )
    log.append("Candidate owner: 3 positions")
    return log


def main() -> None:
    url = harness.prepare_environment()
    recreate_database(url)
    migrate_and_load_samples()
    folder = harness.FILES_DIR
    if folder.exists() and "policy-ads-e2e" in folder.name:
        shutil.rmtree(folder)
    folder.mkdir(parents=True, exist_ok=True)

    from fastapi.testclient import TestClient

    from alethical.db.session import get_session_factory

    with get_session_factory()() as db:
        copy_bill(db)
        people = add_people(db)
        db.commit()

    files = make_files()
    api = Api(TestClient(harness.build_app()))
    for line in seed_requests(api, files, people["legislator_id"]):
        say(f"  {line}")
    say("Done. Start the harness: uv run python scripts/policy_ads_local_server.py")


if __name__ == "__main__":
    main()
