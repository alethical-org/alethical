"""Policy ads: only held bills, own requests only, exact-revision approval, public only once running."""

from datetime import date, datetime, timedelta, timezone
import hashlib
import uuid

from fastapi import Header, HTTPException
import pytest
from sqlalchemy import delete, select, update

from alethical.api.auth import get_current_user
from alethical.api.finance_access import require_finance_access
from alethical.api.routers.admin import administrator_access, require_admin
from alethical.api.services import policy_ad_files, policy_ads
from alethical.api.services import profile_owner_content as owners
from alethical.api.services.finance_access import FinanceAccount
from alethical.db.models import (
    Bill,
    BillVersion,
    BillVersionSection,
    CandidateClaim,
    CandidateRecord,
    Chamber,
    LegislativeSession,
    Legislator,
    UserAccount,
)
from alethical.db.policy_ads import (
    PolicyAdFile,
    PolicyAdRequest,
    PolicyAdRevision,
    ProfileOwnVideo,
    ProfilePosition,
)
from alethical.db.session import get_session_factory

AI = "/api/v1/finance/policy-ads"
ADMIN = "/api/v1/admin/policy-ads"
BILL = "policy-ads-test-HF9999"
VERSION_URL = "https://www.revisor.mn.gov/bills/text.php?number=HF9999&version=1"
CANDIDATE = hashlib.sha256(b"test-policy-ads-candidate").hexdigest()
CONTACT = "private-reviewer-contact@example.com"


class MemoryStore:
    def __init__(self):
        self.objects: dict[str, bytes] = {}

    def put_and_verify(self, key, path, expected_sha256):
        with open(path, "rb") as handle:
            self.objects[key] = handle.read()

    def url(self, key, seconds):
        assert key in self.objects
        return f"https://files.test/{key}?expires={seconds}"


@pytest.fixture
def world(client, monkeypatch):
    store = MemoryStore()
    monkeypatch.setattr(policy_ad_files, "store", lambda: store)
    for name in (
        "POLICY_ADS_OWN_VIDEO_REVIEW",
        "POLICY_ADS_OWN_VIDEO_CAPTIONS",
        "POLICY_ADS_ENDED_PLACEMENT_PLAYABLE",
    ):
        monkeypatch.delenv(name, raising=False)
    with get_session_factory()() as db:
        db.execute(delete(ProfilePosition))
        db.execute(delete(ProfileOwnVideo))
        db.execute(delete(PolicyAdRequest))
        db.execute(delete(PolicyAdFile))
        old = db.scalar(select(Bill).where(Bill.bill_key == BILL))
        if old is not None:
            versions = db.scalars(
                select(BillVersion.id).where(BillVersion.bill_id == old.id)
            ).all()
            db.execute(
                delete(BillVersionSection).where(
                    BillVersionSection.bill_version_id.in_(versions)
                )
            )
            db.execute(delete(BillVersion).where(BillVersion.bill_id == old.id))
            db.delete(old)
        db.execute(
            delete(CandidateClaim).where(CandidateClaim.candidate_id == CANDIDATE)
        )
        db.execute(delete(CandidateRecord).where(CandidateRecord.id == CANDIDATE))
        db.flush()
        session = db.scalar(select(LegislativeSession).limit(1))
        chamber = db.scalar(select(Chamber).limit(1))
        bill = Bill(
            session_id=session.id,
            chamber_id=chamber.id,
            bill_key=BILL,
            file_type="HF",
            file_number=99999,
            title="A bill for an act relating to examples",
            official_url="https://www.revisor.mn.gov/bills/example",
        )
        db.add(bill)
        db.flush()
        version = BillVersion(
            bill_id=bill.id,
            version_code="1",
            sequence_number=1,
            is_current=True,
            html_url=VERSION_URL,
        )
        db.add(version)
        db.flush()
        for order in (1, 2, 3):
            db.add(
                BillVersionSection(
                    bill_version_id=version.id,
                    section_id_text=f"sec-{order}",
                    source_order=order,
                    section_heading=f"Heading {order}",
                    # The Revisor's raw shape: blank runs and an inline redline.
                    raw_text=(
                        f"Section {order} text at deleted text begin 18deleted "
                        "text end new text begin ten new text end percent.\n\n\n\n\nMore."
                    ),
                )
            )
        db.add(
            CandidateRecord(
                id=CANDIDATE,
                election_id="test",
                election_date=date.today() + timedelta(days=30),
                source_sha256="d" * 64,
                checked_at=datetime.now(timezone.utc),
                public_payload={"candidate": {"name": "Example Candidate"}},
            )
        )
        users = {}
        for name in ("owner", "stranger", "admin"):
            email = f"policy-ads-{name}@example.test"
            row = db.scalar(
                select(UserAccount).where(UserAccount.primary_email == email)
            )
            if row is None:
                row = UserAccount(primary_email=email)
                db.add(row)
            row.is_active = True
            db.flush()
            users[name] = row.id
        legislator = db.scalar(select(Legislator).limit(1))
        db.commit()

    def finance(authorization: str | None = Header(None)):
        if authorization not in {"Bearer A", "Bearer B"}:
            raise HTTPException(401)
        return FinanceAccount(
            f"policy-ads-{authorization[-1]}", "x@example.test", False
        )

    def current(authorization: str | None = Header(None)):
        name = (authorization or "").removeprefix("Bearer ")
        if name not in users:
            raise HTTPException(401)
        with get_session_factory()() as db:
            row = db.get(UserAccount, users[name])
            db.expunge(row)
            return row

    overrides = client.app.dependency_overrides
    overrides[require_finance_access] = finance
    overrides[get_current_user] = current
    overrides[require_admin] = lambda: None
    yield {
        "client": client,
        "store": store,
        "users": users,
        "legislator": str(legislator.id),
    }
    # The API opens its own connections, so the fixture commits this candidate.
    # Remove only the fixture's own records before another test uses the database.
    with get_session_factory()() as db:
        db.execute(
            delete(CandidateClaim).where(CandidateClaim.candidate_id == CANDIDATE)
        )
        db.execute(delete(CandidateRecord).where(CandidateRecord.id == CANDIDATE))
        db.commit()


def ad(**changes):
    body = {
        "request_type": "bill_video",
        "bill": {
            "bill_key": BILL,
            "version_code": "1",
            "section_source_order": 2,
            "position": "support",
        },
        "message": "Lower borrowing costs for families.",
        "payer_name": "Example Families Committee",
        "sponsor_type": "committee",
        "review_contact": {"email": CONTACT},
    }
    body.update(changes)
    if body["request_type"] == "bill_written":
        # A written position is free: no payer unless a test sends one on purpose.
        for key in ("payer_name", "sponsor_type"):
            if key not in changes:
                body.pop(key)
    return body


def submit(client, who="A", **changes):
    result = client.post(
        f"{AI}/requests", json=ad(**changes), headers={"Authorization": f"Bearer {who}"}
    )
    assert result.status_code == 201, result.text
    return result.json()["data"]


def ready(client, item, wording=None, captions=False):
    """An admin attaches the prepared video (and captions) and sets the public
    wording, as staff do for every video ad before approving it."""
    video = client.post(
        f"{ADMIN}/requests/{item['id']}/files?kind=video&filename=final.mp4",
        content=b"\x00\x00\x00\x18ftypmp42",
        headers={**ADMIN_AUTH, "Content-Type": "video/mp4"},
    )
    assert video.status_code == 201, video.text
    body = {
        "expected_revision": item["revision_number"],
        "public_message": wording or "Staff wording for this ad.",
        "video_file_id": video.json()["data"]["id"],
    }
    if captions:
        track = client.post(
            f"{ADMIN}/requests/{item['id']}/files?kind=captions&filename=final.vtt",
            content=b"WEBVTT\n\n00:00.000 --> 00:01.000\nHello\n",
            headers={**ADMIN_AUTH, "Content-Type": "text/vtt"},
        )
        assert track.status_code == 201, track.text
        body["captions_file_id"] = track.json()["data"]["id"]
    result = client.post(
        f"{ADMIN}/requests/{item['id']}/prepare", json=body, headers=ADMIN_AUTH
    )
    assert result.status_code == 200, result.text
    return result.json()["data"]


def decide(client, item, action="approve", **fields):
    if action == "approve" and item["request_type"] in policy_ads.VIDEO_TYPES:
        if not item["current"].get("prepared", {}).get("prepared_at"):
            item = ready(client, item)
    result = client.post(
        f"{ADMIN}/requests/{item['id']}/review",
        json={"expected_revision": item["revision_number"], "action": action, **fields},
        headers=ADMIN_AUTH,
    )
    assert result.status_code == 200, result.text
    return result.json()["data"]


def approve_now(client, item, **fields):
    if item["request_type"] == "bill_written":
        # Free written positions publish on approval, with no schedule.
        return decide(client, item, **fields)
    return decide(client, item, runs_from=policy_ads.today().isoformat(), **fields)


def bill_ads(client):
    result = client.get(f"/api/v1/bills/{BILL}/policy-ads")
    assert result.status_code == 200, result.text
    return result.json()["data"]


ADMIN_AUTH = {"Authorization": "Bearer admin"}
A = {"Authorization": "Bearer A"}
B = {"Authorization": "Bearer B"}


def test_only_bills_versions_and_sections_we_hold_can_be_cited(world):
    client = world["client"]
    bill = ad()["bill"]
    for change, slug in (
        ({**bill, "bill_key": "missing"}, "policy-ads-bill"),
        ({**bill, "version_code": "9"}, "policy-ads-bill"),
        ({**bill, "section_source_order": 40}, "policy-ads-bill-section"),
    ):
        result = client.post(f"{AI}/requests", json=ad(bill=change), headers=A)
        assert result.status_code == 422
        assert result.json()["type"].endswith(slug)
    # A written position never carries a video; a bill video needs a bill.
    assert (
        client.post(f"{AI}/requests", json=ad(bill=None), headers=A).status_code == 422
    )
    stored = submit(client)
    # The citation links the exact version read, not the bill's general page.
    assert stored["current"]["bill"]["source_url"] == VERSION_URL
    assert stored["current"]["bill"]["section"] == "sec-2"
    citable = client.get(f"{AI}/bills/{BILL}", headers=A).json()["data"]
    assert [s["source_order"] for s in citable["versions"][0]["sections"]] == [1, 2, 3]


def test_each_customer_sees_only_its_own_requests_and_files(world):
    client = world["client"]
    assert client.get(f"{AI}/requests").status_code == 401
    item = submit(client)
    # Staff collect files by email and attach the prepared video to the
    # customer's request; it belongs to that customer's account.
    upload = client.post(
        f"{ADMIN}/requests/{item['id']}/files?kind=video&filename=final.mp4",
        content=b"\x00\x00\x00\x18ftypmp42",
        headers={**ADMIN_AUTH, "Content-Type": "video/mp4"},
    )
    assert upload.status_code == 201, upload.text
    file_id = upload.json()["data"]["id"]
    assert client.get(f"{AI}/requests", headers=B).json()["data"] == []
    assert client.get(f"{AI}/requests/{item['id']}", headers=B).status_code == 404
    assert client.get(f"{AI}/files/{file_id}", headers=B).status_code == 404
    assert client.get(f"{AI}/files/{file_id}", headers=A).json()["data"]["url"]
    revise = client.put(
        f"{AI}/requests/{item['id']}", json={**ad(), "expected_revision": 1}, headers=B
    )
    assert revise.status_code == 404


def test_buyers_cannot_upload_or_attach_files(world):
    """Buyers send files by email; the request form and the API take none."""
    client = world["client"]
    for kind, content_type in (
        ("supporting", "application/pdf"),
        ("video", "video/mp4"),
    ):
        result = client.post(
            f"{AI}/files?kind={kind}&filename=brief",
            content=b"%PDF-1.4 example",
            headers={**A, "Content-Type": content_type},
        )
        assert result.status_code in {404, 405}, result.text
    assert world["store"].objects == {}
    for field, value in (
        ("supporting_file_ids", [str(uuid.uuid4())]),
        ("video_file_id", str(uuid.uuid4())),
    ):
        result = client.post(f"{AI}/requests", json=ad(**{field: value}), headers=A)
        assert result.status_code == 422, result.text
    with get_session_factory()() as db:
        assert db.scalar(select(PolicyAdFile.id)) is None


def test_files_a_buyer_sent_earlier_still_show_and_open(world):
    """Requests filed before buyer uploads closed keep their files readable."""
    client = world["client"]
    item = submit(client)
    with get_session_factory()() as db:
        files = {}
        for kind, name, content_type in (
            ("supporting", "brief.pdf", "application/pdf"),
            ("video", "ad.mp4", "video/mp4"),
        ):
            row = PolicyAdFile(
                owner_subject="policy-ads-A",
                kind=kind,
                filename=name,
                content_type=content_type,
                size_bytes=5,
                sha256="e" * 64,
                object_key=f"policy-ads/{uuid.uuid4()}",
            )
            db.add(row)
            db.flush()
            world["store"].objects[row.object_key] = b"bytes"
            files[kind] = str(row.id)
        db.execute(
            update(PolicyAdRevision)
            .where(PolicyAdRevision.request_id == uuid.UUID(item["id"]))
            .values(
                supporting_file_ids=[files["supporting"]],
                video_file_id=uuid.UUID(files["video"]),
            )
        )
        db.commit()
    mine = client.get(f"{AI}/requests/{item['id']}", headers=A).json()["data"]
    review = client.get(f"{ADMIN}/requests/{item['id']}", headers=ADMIN_AUTH).json()
    for view in (mine["current"], review["data"]["current"]):
        assert [f["filename"] for f in view["supporting_files"]] == ["brief.pdf"]
        assert view["video_file"]["filename"] == "ad.mp4"
    for file_id in files.values():
        assert client.get(f"{AI}/files/{file_id}", headers=A).json()["data"]["url"]
        assert client.get(f"{AI}/files/{file_id}", headers=B).status_code == 404
        assert client.get(f"{ADMIN}/files/{file_id}", headers=ADMIN_AUTH).json()[
            "data"
        ]["url"]


def test_review_cycle_approval_names_the_exact_revision(world):
    client = world["client"]
    first = submit(client)
    second = submit(client, who="B", message="A second request")
    queue = client.get(f"{ADMIN}/requests").json()
    assert [row["id"] for row in queue["data"]] == [first["id"], second["id"]]
    detail = client.get(f"{ADMIN}/requests/{first['id']}").json()["data"]
    assert detail["current"]["review_contact"]["email"] == CONTACT
    assert [s["section"] for s in detail["bill_text"]["sections"]] == [
        "sec-1",
        "sec-2",
        "sec-3",
    ]
    assert [s["cited"] for s in detail["bill_text"]["sections"]] == [False, True, False]
    # The reviewer reads clean text: no redline words, no blank runs.
    assert detail["bill_text"]["sections"][1]["paragraphs"] == [
        [
            {"text": "Section 2 text at ", "deleted": False},
            {"text": "18", "deleted": True},
            {"text": " ten percent.", "deleted": False},
        ],
        [{"text": "More.", "deleted": False}],
    ]

    note_missing = client.post(
        f"{ADMIN}/requests/{first['id']}/review",
        json={"expected_revision": 1, "action": "request_changes"},
        headers=ADMIN_AUTH,
    )
    assert note_missing.status_code == 422
    decide(client, first, "request_changes", note="Cite the rate limit section.")
    mine = client.get(f"{AI}/requests/{first['id']}", headers=A).json()["data"]
    assert mine["status"] == "changes_requested"
    assert mine["history"][-1]["note"] == "Cite the rate limit section."

    stale = client.put(
        f"{AI}/requests/{first['id']}", json={**ad(), "expected_revision": 9}, headers=A
    )
    assert stale.status_code == 409
    revised = client.put(
        f"{AI}/requests/{first['id']}",
        json={
            **ad(bill={**ad()["bill"], "section_source_order": 3}),
            "expected_revision": 1,
        },
        headers=A,
    ).json()["data"]
    assert revised["status"] == "in_review"
    assert revised["revision_number"] == 2
    # A decision against the old revision is refused.
    old = client.post(
        f"{ADMIN}/requests/{first['id']}/review",
        json={"expected_revision": 1, "action": "approve"},
        headers=ADMIN_AUTH,
    )
    assert old.status_code == 409
    assert bill_ads(client)["support"] == []

    approved = approve_now(client, revised)
    assert approved["approved_revision_number"] == 3
    support = bill_ads(client)["support"]
    assert [row["payer_name"] for row in support] == ["Example Families Committee"]
    number = support[0]["placement_number"]
    record = client.get(f"/api/v1/placements/{number}").json()["data"]
    assert record["is_fcc_filing"] is False
    assert record["record_kind"] == "alethical_placement"
    assert record["amount_paid_cents"] is None
    assert record["bill"]["section"] == "sec-3"
    assert record["profile"] is None

    # The private contact and the paid message never reach public bill reads.
    for path in (
        f"/api/v1/bills/{BILL}/policy-ads",
        f"/api/v1/placements/{number}",
    ):
        assert CONTACT not in client.get(path).text
    bill_page = client.get(f"/api/v1/bills/{BILL}")
    assert "Lower borrowing costs" not in bill_page.text
    search = client.get("/api/v1/bills", params={"q": "borrowing"})
    assert "Lower borrowing costs" not in search.text

    declined = decide(client, second, "decline", note="Attacks a person.")
    assert declined["status"] == "declined"
    closed = client.put(
        f"{AI}/requests/{second['id']}",
        json={**ad(), "expected_revision": 1},
        headers=B,
    )
    assert closed.status_code == 409


def test_a_scheduled_ad_can_change_but_a_running_one_is_read_only(world):
    client = world["client"]
    later = (policy_ads.today() + timedelta(days=5)).isoformat()
    scheduled = decide(client, submit(client), runs_from=later)
    assert scheduled["status"] == "approved"
    # Not started yet: a change is allowed and starts a new review.
    changed = client.put(
        f"{AI}/requests/{scheduled['id']}",
        json={**ad(payer_name="A different payer"), "expected_revision": 2},
        headers=A,
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["data"]["status"] == "in_review"
    staff = ready(client, changed.json()["data"], wording="Staff edit before start.")
    assert staff["status"] == "in_review"

    live = approve_now(client, submit(client), amount_paid_cents=90000)
    (running,) = bill_ads(client)["support"]
    old_number = running["placement_number"]
    # Running: the server refuses edits from the buyer and from staff.
    refused = client.put(
        f"{AI}/requests/{live['id']}",
        json={**ad(message="New words."), "expected_revision": 2},
        headers=A,
    )
    assert refused.status_code == 409
    assert refused.json()["type"].endswith("policy-ads-live")
    staff_refused = client.post(
        f"{ADMIN}/requests/{live['id']}/prepare",
        json={"expected_revision": 2, "public_message": "Staff change."},
        headers=ADMIN_AUTH,
    )
    assert staff_refused.status_code == 409
    assert staff_refused.json()["type"].endswith("policy-ads-live")
    assert [r["placement_number"] for r in bill_ads(client)["support"]] == [old_number]

    # Suspend, then a replacement is reviewed and runs under its own placement.
    suspended = client.post(
        f"{ADMIN}/requests/{live['id']}/suspend",
        json={"expected_revision": 2, "reason": "Replacing the wording."},
        headers=ADMIN_AUTH,
    ).json()["data"]
    replacement = ready(client, suspended, wording="Replacement wording.")
    assert replacement["status"] == "in_review"
    assert bill_ads(client)["support"] == []
    approve_now(client, replacement)
    (new,) = bill_ads(client)["support"]
    assert new["placement_number"] != old_number
    assert new["message"] == "Replacement wording."
    old = client.get(f"/api/v1/placements/{old_number}").json()["data"]
    assert old["state"] == "suspended"
    assert old["runs_from"] == policy_ads.today().isoformat()
    assert old["stopped_on"] == policy_ads.today().isoformat()
    assert old["ad"]["message"] == "Staff wording for this ad."
    assert old["amount_paid_cents"] == 90000


def test_suspension_removes_the_player_and_keeps_the_dated_record(world, monkeypatch):
    client = world["client"]
    item = submit(client)
    approve_now(client, item, amount_paid_cents=250000)
    number = bill_ads(client)["support"][0]["placement_number"]
    assert (
        client.get(f"/api/v1/placements/{number}/video", follow_redirects=False)
        .headers["location"]
        .startswith("https://files.test/policy-ads/")
    )
    result = client.post(
        f"{ADMIN}/requests/{item['id']}/suspend",
        json={"expected_revision": 2, "reason": "Misstates the bill."},
        headers=ADMIN_AUTH,
    )
    assert result.status_code == 200, result.text
    assert bill_ads(client)["support"] == []
    record = client.get(f"/api/v1/placements/{number}").json()["data"]
    assert record["state"] == "suspended"
    assert record["amount_paid_cents"] == 250000
    assert record["ad"]["has_video"] is True
    assert record["ad"]["video_path"] is None
    assert client.get(f"/api/v1/placements/{number}/video").status_code == 404

    mine = client.get(f"{AI}/requests/{item['id']}", headers=A).json()["data"]
    assert mine["status"] == "suspended"
    assert "reason" not in mine["history"][-1]
    monkeypatch.setenv("POLICY_ADS_ENDED_PLACEMENT_PLAYABLE", "true")
    record = client.get(f"/api/v1/placements/{number}").json()["data"]
    assert record["ad"]["video_path"] == f"/api/v1/placements/{number}/video"


def test_nothing_is_public_before_its_start_date(world):
    client = world["client"]
    item = submit(client)
    approved = decide(client, item)
    number = approved["placements"][0]["placement_number"]
    assert approved["placements"][0]["state"] == "scheduled"
    assert bill_ads(client)["support"] == []
    assert client.get(f"/api/v1/placements/{number}").status_code == 404
    future = (policy_ads.today() + timedelta(days=3)).isoformat()
    client.patch(
        f"{ADMIN}/placements/{number}", json={"runs_from": future}, headers=ADMIN_AUTH
    )
    assert client.get(f"/api/v1/placements/{number}").status_code == 404
    client.patch(
        f"{ADMIN}/placements/{number}",
        json={"runs_from": policy_ads.today().isoformat()},
        headers=ADMIN_AUTH,
    )
    assert client.get(f"/api/v1/placements/{number}").status_code == 200
    assert len(bill_ads(client)["support"]) == 1
    # Once it has run, its start date stays, so its record cannot be hidden.
    moved = client.patch(
        f"{ADMIN}/placements/{number}", json={"runs_from": future}, headers=ADMIN_AUTH
    )
    assert moved.status_code == 409
    assert client.get(f"/api/v1/placements/{number}").status_code == 200


def test_counts_are_not_counted_yet_until_recorded(world):
    client = world["client"]
    item = submit(client)
    approve_now(client, item)
    number = bill_ads(client)["support"][0]["placement_number"]
    results = client.get(f"{AI}/requests/{item['id']}", headers=A).json()["data"]
    assert results["results"] == {
        "times_shown": None,
        "times_opened": None,
        "counts_through": None,
    }
    for kind in ("shown", "shown", "opened"):
        response = client.post(
            f"/api/v1/placements/{number}/counts", json={"kind": kind}
        )
        assert response.status_code == 204, response.text
    results = client.get(f"{AI}/requests/{item['id']}", headers=A).json()["data"]
    assert results["results"] == {
        "times_shown": 2,
        "times_opened": 1,
        "counts_through": policy_ads.today().isoformat(),
    }
    assert (
        client.post("/api/v1/placements/1/counts", json={"kind": "shown"}).status_code
        == 404
    )


def test_ended_record_identifies_the_ad_without_playing_it(world):
    client = world["client"]
    item = submit(client)
    start = policy_ads.today() - timedelta(days=5)
    approved = decide(
        client,
        item,
        runs_from=start.isoformat(),
        runs_until=(start + timedelta(days=2)).isoformat(),
    )
    number = approved["placements"][0]["placement_number"]
    assert bill_ads(client)["support"] == []
    record = client.get(f"/api/v1/placements/{number}").json()["data"]
    assert record["state"] == "ended"
    # A video ad's record carries the wording staff set, never the buyer's brief.
    assert record["ad"]["message"] == "Staff wording for this ad."
    assert record["ad"]["video_path"] is None


def test_written_positions_and_profile_ads_stay_in_their_own_lists(world):
    client = world["client"]
    written = submit(
        client,
        request_type="bill_written",
        message="Our position.",
        author={"name": "Dana Sample", "organization": "Sample Network"},
    )
    profile = submit(
        client,
        request_type="profile_video",
        bill=None,
        profile={"kind": "candidate", "id": CANDIDATE},
        message="Build more homes.",
    )
    oppose = submit(client, bill={**ad()["bill"], "position": "oppose"})
    for item in (written, profile, oppose):
        approve_now(client, item)
    page = bill_ads(client)
    assert [row["message"] for row in page["written_positions"]] == ["Our position."]
    assert page["support"] == []
    assert [row["position"] for row in page["oppose"]] == ["oppose"]
    on_profile = client.get(
        f"/api/v1/profiles/candidate/{CANDIDATE}/policy-ads"
    ).json()["data"]["policy_ads"]
    # A video ad shows the wording staff set, not the buyer's brief.
    assert [row["message"] for row in on_profile] == ["Staff wording for this ad."]
    assert on_profile[0]["bill"] is None
    record = client.get(f"/api/v1/placements/{on_profile[0]['placement_number']}")
    assert record.json()["data"]["profile"]["name"] == "Example Candidate"


def test_a_newer_bill_version_is_flagged(world):
    client = world["client"]
    item = submit(client)
    with get_session_factory()() as db:
        bill = db.scalar(select(Bill).where(Bill.bill_key == BILL))
        db.execute(
            update(BillVersion)
            .where(BillVersion.bill_id == bill.id)
            .values(is_current=False)
        )
        db.add(
            BillVersion(
                bill_id=bill.id, version_code="2", sequence_number=2, is_current=True
            )
        )
        db.commit()
    queue = client.get(f"{ADMIN}/requests").json()["data"]
    assert queue[0]["bill_version_changed"] is True
    detail = client.get(f"{ADMIN}/requests/{item['id']}").json()["data"]
    assert detail["bill_text"]["current_version"] == "2"
    assert detail["bill_text"]["cited_version"] == "1"


def test_a_reimport_that_drops_the_cited_section_still_succeeds(world):
    client = world["client"]
    item = submit(client)
    # Re-importing a bill deletes sections the new text no longer has; an ad that
    # cited one must never block that import.
    with get_session_factory()() as db:
        bill = db.scalar(select(Bill).where(Bill.bill_key == BILL))
        version_ids = select(BillVersion.id).where(BillVersion.bill_id == bill.id)
        db.execute(
            delete(BillVersionSection).where(
                BillVersionSection.bill_version_id.in_(version_ids),
                BillVersionSection.source_order == 2,
            )
        )
        db.commit()
    detail = client.get(f"{ADMIN}/requests/{item['id']}").json()["data"]
    assert detail["bill_text"]["cited_section_held"] is False
    assert detail["bill_text"]["sections"] == []
    assert detail["bill_text"]["source_url"] == VERSION_URL
    assert detail["current"]["bill"]["section"] == "sec-2"


def _owner_claim(world):
    with get_session_factory()() as db:
        db.add(
            CandidateClaim(
                candidate_id=CANDIDATE,
                user_id=world["users"]["owner"],
                status="approved",
                evidence_url="https://example.test/campaign",
                request_note="Approved for this test.",
            )
        )
        db.commit()


OWNER = {"Authorization": "Bearer owner"}
STRANGER = {"Authorization": "Bearer stranger"}


def test_claimed_candidate_owner_writes_positions_by_issue(world):
    client = world["client"]
    base = f"/api/v1/me/profile-content/candidate/{CANDIDATE}"
    body = {"issue": "Housing", "body": "Build more homes near transit."}
    assert client.post(f"{base}/positions", json=body, headers=OWNER).status_code == 403
    _owner_claim(world)
    assert (
        client.post(f"{base}/positions", json=body, headers=STRANGER).status_code == 403
    )
    created = client.post(f"{base}/positions", json=body, headers=OWNER)
    assert created.status_code == 201, created.text
    position = created.json()["data"]["positions"][0]
    assert position["bill"] is None
    assert position["edited_at"] is None
    bad_bill = client.post(
        f"{base}/positions", json={**body, "bill_key": "missing"}, headers=OWNER
    )
    assert bad_bill.status_code == 422
    edited = client.put(
        f"{base}/positions/{position['id']}",
        json={**body, "bill_key": BILL, "expected_version": 1},
        headers=OWNER,
    ).json()["data"]["positions"][0]
    assert edited["bill"]["bill_key"] == BILL
    assert edited["edited_at"] is not None
    public = client.get(f"/api/v1/profiles/candidate/{CANDIDATE}/own-content")
    assert public.json()["data"]["positions"][0]["issue"] == "Housing"
    assert public.json()["data"]["own_video"] is None
    # Only legislators get the free own video.
    video = client.put(
        f"{base}/video", content=b"v", headers={**OWNER, "Content-Type": "video/mp4"}
    )
    assert video.status_code == 403
    removed = client.request(
        "DELETE",
        f"{base}/positions/{position['id']}",
        json={"expected_version": 2},
        headers=OWNER,
    )
    assert removed.json()["data"]["positions"] == []


def test_legislator_profiles_cannot_be_claimed_yet(world):
    client = world["client"]
    result = client.get(
        f"/api/v1/me/profile-content/legislator/{world['legislator']}", headers=OWNER
    )
    assert result.status_code == 403
    assert result.json()["type"].endswith("profile-claims-not-open")


def test_legislator_own_video_is_held_until_an_admin_approves(world, monkeypatch):
    client = world["client"]
    monkeypatch.setattr(owners, "profile_owner", lambda *args: True)
    legislator = world["legislator"]
    base = f"/api/v1/me/profile-content/legislator/{legislator}"
    uploaded = client.put(
        f"{base}/video?filename=hello.mp4",
        content=b"video bytes",
        headers={**OWNER, "Content-Type": "video/mp4"},
    )
    assert uploaded.status_code == 200, uploaded.text
    video = uploaded.json()["data"]["own_video"]
    assert video["review_status"] == "held"
    assert video["is_public"] is False
    public = f"/api/v1/profiles/legislator/{legislator}/own-content"
    assert client.get(public).json()["data"]["own_video"] is None
    assert (
        client.get(
            f"/api/v1/profiles/legislator/{legislator}/own-video/media"
        ).status_code
        == 404
    )
    captions = client.put(
        f"{base}/video/captions",
        content=b"WEBVTT\n",
        headers={**OWNER, "Content-Type": "text/vtt"},
    ).json()["data"]["own_video"]
    transcript = client.put(
        f"{base}/video/transcript",
        json={"text": "Hello, neighbors.", "expected_version": captions["version"]},
        headers=OWNER,
    ).json()["data"]["own_video"]
    held = client.get(f"{ADMIN}/own-videos").json()["data"]
    assert [row["profile"]["id"] for row in held] == [legislator]
    reviewed = client.post(
        f"{ADMIN}/own-videos/legislator/{legislator}/review",
        json={"action": "approve", "expected_version": transcript["version"]},
    )
    assert reviewed.status_code == 200, reviewed.text
    shown = client.get(public).json()["data"]["own_video"]
    assert shown["transcript"] == "Hello, neighbors."
    assert "review_status" not in shown
    media = client.get(shown["video_path"], follow_redirects=False)
    assert media.status_code == 302
    # Changed words on an approved video go back to review before anyone sees them.
    edited = client.put(
        f"{base}/video/transcript",
        json={
            "text": "Different words.",
            "expected_version": reviewed.json()["data"]["version"],
        },
        headers=OWNER,
    ).json()["data"]["own_video"]
    assert edited["review_status"] == "held"
    assert client.get(public).json()["data"]["own_video"] is None
    client.post(
        f"{ADMIN}/own-videos/legislator/{legislator}/review",
        json={"action": "approve", "expected_version": edited["version"]},
    )
    client.put(
        f"{base}/video/captions",
        content=b"WEBVTT\n\nnew",
        headers={**OWNER, "Content-Type": "text/vtt"},
    )
    assert client.get(public).json()["data"]["own_video"] is None
    # A replacement starts its review over.
    client.put(
        f"{base}/video", content=b"new", headers={**OWNER, "Content-Type": "video/mp4"}
    )
    assert client.get(public).json()["data"]["own_video"] is None


def test_admin_routes_refuse_everyone_who_is_not_an_admin(world):
    client = world["client"]
    item = submit(client)
    overrides = client.app.dependency_overrides
    overrides.pop(require_admin)
    routes = [
        ("get", f"{ADMIN}/requests", None),
        ("get", f"{ADMIN}/requests/{item['id']}", None),
        ("post", f"{ADMIN}/requests/{item['id']}/review", {"action": "approve"}),
        ("post", f"{ADMIN}/requests/{item['id']}/suspend", {"reason": "x"}),
        ("patch", f"{ADMIN}/placements/1001", {"amount_paid_cents": 1}),
        ("get", f"{ADMIN}/files/{uuid.uuid4()}", None),
        ("get", f"{ADMIN}/settings", None),
        ("get", f"{ADMIN}/own-videos", None),
        ("post", f"{ADMIN}/own-videos/legislator/x/review", {"action": "approve"}),
        ("get", f"{ADMIN}/legislators/x/content", None),
        ("post", f"{ADMIN}/legislators/x/positions", {"issue": "a", "body": "b"}),
        ("put", f"{ADMIN}/legislators/x/video/transcript", {"text": "t"}),
        ("delete", f"{ADMIN}/legislators/x/video", None),
    ]
    for method, path, body in routes:
        unsigned = getattr(client, method)(path, **({"json": body} if body else {}))
        assert unsigned.status_code == 401, path
    overrides[administrator_access] = lambda: False
    for method, path, body in routes:
        kwargs = {"headers": STRANGER, **({"json": body} if body else {})}
        refused = getattr(client, method)(path, **kwargs)
        assert refused.status_code == 403, path
        assert CONTACT not in refused.text


def test_settings_default_to_the_safer_side(world):
    data = world["client"].get(f"{ADMIN}/settings").json()["data"]
    assert data == {
        "own_video_review": "required",
        "own_video_captions": "optional_file",
        "ended_placement_playable": False,
        "written_positions_from": "reviewed_requests",
        "print_format": "free_text",
    }


PRIVATE_LINK = "https://drive.example.com/private-folder/raw-cut.mp4"


def test_a_video_ad_publishes_only_the_wording_and_video_an_admin_prepared(world):
    client = world["client"]
    item = submit(
        client,
        message=f"Our raw cut is at {PRIVATE_LINK}, please polish it.",
        review_contact={
            "name": "Pat Reviewer",
            "email": CONTACT,
            "other": "Text 612-555-0100\nafter 5 pm",
        },
    )
    assert item["current"]["review_contact"]["other"] == "Text 612-555-0100\nafter 5 pm"
    # Nothing to approve until staff set the public wording.
    early = client.post(
        f"{ADMIN}/requests/{item['id']}/review",
        json={"expected_revision": 1, "action": "approve"},
        headers=ADMIN_AUTH,
    )
    assert early.status_code == 409
    assert early.json()["type"].endswith("policy-ads-not-ready")

    prepared = ready(
        client, item, wording="Lower card rates for families.", captions=True
    )
    assert prepared["revision_number"] == 2
    assert prepared["current"]["prepared"]["public_message"] == (
        "Lower card rates for families."
    )
    assert prepared["current"]["approval_problem"] is None
    approved = approve_now(client, prepared)
    assert approved["approved_revision_number"] == 2

    support = bill_ads(client)["support"]
    assert [row["message"] for row in support] == ["Lower card rates for families."]
    number = support[0]["placement_number"]
    assert support[0]["video_path"] == f"/api/v1/placements/{number}/video"
    assert support[0]["captions_path"] == f"/api/v1/placements/{number}/captions"
    record = client.get(f"/api/v1/placements/{number}").json()["data"]
    assert record["ad"]["message"] == "Lower card rates for families."
    assert record["ad"]["has_video"] is True
    assert record["bill"]["title"] == "A bill for an act relating to examples"
    for part in ("video", "captions"):
        assert (
            client.get(f"/api/v1/placements/{number}/{part}", follow_redirects=False)
            .headers["location"]
            .startswith("https://files.test/policy-ads/")
        )
    for path in (f"/api/v1/bills/{BILL}/policy-ads", f"/api/v1/placements/{number}"):
        text = client.get(path).text
        assert "drive.example.com" not in text
        assert "raw cut" not in text
        assert "612-555-0100" not in text
        assert CONTACT not in text

    mine = client.get(f"{AI}/requests/{item['id']}", headers=A).json()["data"]
    assert mine["current"]["message"].startswith("Our raw cut is at")
    assert "prepared" not in mine["current"]
    assert [e["kind"] for e in mine["history"]] == ["submitted", "approved"]
    assert mine["placement"]["state"] == "running"
    listed = client.get(f"{AI}/requests", headers=A).json()["data"]
    assert listed[0]["placement"] == {
        "placement_number": number,
        "record_path": f"/placements/{number}",
        "state": "running",
    }


def test_a_video_ad_with_no_video_shows_as_text_only(world):
    client = world["client"]
    brief = f"Rough idea, footage at {PRIVATE_LINK}"
    bill_item = submit(client, message=brief)
    prepared = client.post(
        f"{ADMIN}/requests/{bill_item['id']}/prepare",
        json={"expected_revision": 1, "public_message": "Cap card rates at 10%."},
        headers=ADMIN_AUTH,
    )
    assert prepared.status_code == 200, prepared.text
    approve_now(client, prepared.json()["data"])
    profile_item = submit(
        client,
        request_type="profile_video",
        bill=None,
        profile={"kind": "legislator", "id": world["legislator"]},
        message=brief,
    )
    prepared = client.post(
        f"{ADMIN}/requests/{profile_item['id']}/prepare",
        json={"expected_revision": 1, "public_message": "Ask about card rates."},
        headers=ADMIN_AUTH,
    )
    approve_now(client, prepared.json()["data"])

    (row,) = bill_ads(client)["support"]
    assert row["message"] == "Cap card rates at 10%."
    assert row["video_path"] is None and row["captions_path"] is None
    profile = client.get(
        f"/api/v1/profiles/legislator/{world['legislator']}/policy-ads"
    ).json()["data"]["policy_ads"]
    assert [(p["message"], p["video_path"]) for p in profile] == [
        ("Ask about card rates.", None)
    ]
    for ad_row in (row, profile[0]):
        number = ad_row["placement_number"]
        record = client.get(f"/api/v1/placements/{number}")
        assert record.json()["data"]["ad"]["has_video"] is False
        assert record.json()["data"]["ad"]["video_path"] is None
        assert client.get(f"/api/v1/placements/{number}/video").status_code == 404
        assert "footage" not in record.text and "drive.example" not in record.text
    for path in (
        f"/api/v1/bills/{BILL}/policy-ads",
        f"/api/v1/profiles/legislator/{world['legislator']}/policy-ads",
    ):
        assert "footage" not in client.get(path).text


def test_ordinary_names_and_public_citations_are_not_refused(world):
    client = world["client"]
    approve_now(client, submit(client, payer_name="Example.com Inc"))
    assert [r["payer_name"] for r in bill_ads(client)["support"]] == ["Example.com Inc"]
    cited = submit(
        client,
        request_type="bill_written",
        message="Read the bill: https://www.revisor.mn.gov/bills/94/2026/0/HF/5162/",
        author={"name": "Dana Sample"},
    )
    approve_now(client, cited)
    (row,) = bill_ads(client)["written_positions"]
    assert "https://www.revisor.mn.gov/bills/94/2026/0/HF/5162/" in row["message"]


def test_a_written_position_keeps_the_customers_words_and_byline(world):
    client = world["client"]
    missing = client.post(
        f"{AI}/requests", json=ad(request_type="bill_written"), headers=A
    )
    assert missing.status_code == 422
    paid = client.post(
        f"{AI}/requests",
        json=ad(
            request_type="bill_written",
            author={"name": "Dana Sample"},
            payer_name="Someone",
            sponsor_type="individual",
        ),
        headers=A,
    )
    assert paid.status_code == 422
    unpaid_video = client.post(
        f"{AI}/requests", json=ad(payer_name=None, sponsor_type=None), headers=A
    )
    assert unpaid_video.status_code == 422
    byline_on_video = client.post(
        f"{AI}/requests", json=ad(author={"name": "Dana Sample"}), headers=A
    )
    assert byline_on_video.status_code == 422
    item = submit(
        client,
        request_type="bill_written",
        message="We support it. Files: https://we.tl/t-abc123",
        author={"name": "Dana Sample"},
    )
    assert item["current"]["payer_name"] is None
    refused = client.post(
        f"{ADMIN}/requests/{item['id']}/prepare",
        json={"expected_revision": 1, "public_message": "Staff words"},
        headers=ADMIN_AUTH,
    )
    assert refused.status_code == 422
    # Staff read the exact words and send a transfer link back; nothing publishes.
    sent_back = decide(
        client, item, action="request_changes", note="Remove the file link."
    )
    assert sent_back["status"] == "changes_requested"
    assert bill_ads(client)["written_positions"] == []
    assert "we.tl" not in client.get(f"/api/v1/bills/{BILL}/policy-ads").text
    fixed = client.put(
        f"{AI}/requests/{item['id']}",
        json={
            **ad(
                request_type="bill_written",
                message="We support it.",
                author={"name": "Dana Sample", "organization": "Sample Network"},
            ),
            "expected_revision": 1,
        },
        headers=A,
    ).json()["data"]
    approve_now(client, fixed)
    (row,) = bill_ads(client)["written_positions"]
    assert row["message"] == "We support it."
    assert row["payer_name"] is None
    assert row["author"] == {"name": "Dana Sample", "organization": "Sample Network"}


def test_staff_post_a_legislators_own_words_and_no_one_else_can(world):
    client = world["client"]
    legislator = world["legislator"]
    body = {"issue": "Housing", "body": "Exactly the legislator's words."}
    # A candidate owner or any other signed-in person cannot post to a legislator.
    _owner_claim(world)
    for who in (OWNER, STRANGER):
        refused = client.post(
            f"/api/v1/me/profile-content/legislator/{legislator}/positions",
            json=body,
            headers=who,
        )
        assert refused.status_code == 403
    staff = f"{ADMIN}/legislators/{legislator}"
    created = client.post(f"{staff}/positions", json=body, headers=ADMIN_AUTH)
    assert created.status_code == 201, created.text
    public = f"/api/v1/profiles/legislator/{legislator}/own-content"
    shown = client.get(public).json()["data"]
    assert [p["body"] for p in shown["positions"]] == [body["body"]]
    assert set(shown["positions"][0]) == {
        "id",
        "issue",
        "body",
        "bill",
        "published_at",
        "edited_at",
        "version",
    }
    # Staff's own video upload waits for the held-video check like any other.
    uploaded = client.put(
        f"{staff}/video?filename=hello.mp4",
        content=b"video bytes",
        headers={**ADMIN_AUTH, "Content-Type": "video/mp4"},
    )
    assert uploaded.status_code == 200, uploaded.text
    assert uploaded.json()["data"]["own_video"]["review_status"] == "held"
    assert client.get(public).json()["data"]["own_video"] is None
    # The staff path reaches legislator profiles only.
    assert client.get(f"{ADMIN}/legislators/{CANDIDATE}/content").status_code != 200
    # Candidate owner editing still works through its own route.
    own = client.post(
        f"/api/v1/me/profile-content/candidate/{CANDIDATE}/positions",
        json=body,
        headers=OWNER,
    )
    assert own.status_code == 201, own.text


def test_staff_schedule_an_approved_ad_and_live_terms_stay_put(world):
    client = world["client"]
    approved = decide(client, submit(client))
    (placement,) = approved["placements"]
    number = placement["placement_number"]
    # Approval alone never starts an ad: payment is arranged after approval.
    assert placement["state"] == "scheduled"
    assert bill_ads(client)["support"] == []
    path = f"{ADMIN}/placements/{number}"
    today = policy_ads.today()
    backwards = client.patch(
        path,
        json={
            "runs_from": today.isoformat(),
            "runs_until": (today - timedelta(days=1)).isoformat(),
        },
        headers=ADMIN_AUTH,
    )
    assert backwards.status_code == 422
    scheduled = client.patch(
        path,
        json={
            "runs_from": today.isoformat(),
            "runs_until": (today + timedelta(days=30)).isoformat(),
            "amount_paid_cents": 240000,
        },
        headers=ADMIN_AUTH,
    )
    assert scheduled.status_code == 200, scheduled.text
    record = client.get(f"/api/v1/placements/{number}").json()["data"]
    assert record["state"] == "running"
    assert record["runs_until"] == (today + timedelta(days=30)).isoformat()
    assert record["amount_paid_cents"] == 240000
    # Running: the start stays; the last day and amount can still be recorded.
    moved = client.patch(
        path,
        json={"runs_from": (today + timedelta(days=2)).isoformat()},
        headers=ADMIN_AUTH,
    )
    assert moved.status_code == 409
    paid = client.patch(path, json={"amount_paid_cents": 250000}, headers=ADMIN_AUTH)
    assert paid.status_code == 200, paid.text
    client.post(
        f"{ADMIN}/requests/{approved['id']}/suspend",
        json={"expected_revision": approved["revision_number"], "reason": "Stop."},
        headers=ADMIN_AUTH,
    )
    stopped = client.patch(
        path,
        json={"runs_until": (today + timedelta(days=60)).isoformat()},
        headers=ADMIN_AUTH,
    )
    assert stopped.status_code == 409
    record = client.get(f"/api/v1/placements/{number}").json()["data"]
    assert record["state"] == "suspended"
    assert record["runs_until"] == (today + timedelta(days=30)).isoformat()


def test_an_ended_ad_cannot_be_suspended_and_keeps_its_record(world):
    client = world["client"]
    start = policy_ads.today() - timedelta(days=5)
    approved = decide(
        client,
        submit(client),
        runs_from=start.isoformat(),
        runs_until=(start + timedelta(days=2)).isoformat(),
    )
    number = approved["placements"][0]["placement_number"]
    refused = client.post(
        f"{ADMIN}/requests/{approved['id']}/suspend",
        json={"expected_revision": approved["revision_number"], "reason": "Late."},
        headers=ADMIN_AUTH,
    )
    assert refused.status_code == 409
    record = client.get(f"/api/v1/placements/{number}").json()["data"]
    assert record["state"] == "ended"
    assert record["stopped_on"] is None


def test_a_written_position_publishes_on_approval_and_is_never_an_ad(world):
    client = world["client"]
    item = submit(
        client,
        request_type="bill_written",
        bill={**ad()["bill"], "position": "oppose"},
        message="We oppose it.",
        author={"name": "Dana Sample", "organization": "Sample Network"},
    )
    scheduled = client.post(
        f"{ADMIN}/requests/{item['id']}/review",
        json={
            "expected_revision": 1,
            "action": "approve",
            "runs_from": policy_ads.today().isoformat(),
        },
        headers=ADMIN_AUTH,
    )
    assert scheduled.status_code == 422
    approved = decide(client, item)
    (placement,) = approved["placements"]
    assert placement["state"] == "running"
    page = bill_ads(client)
    (row,) = page["written_positions"]
    assert (row["position"], row["author"]["name"]) == ("oppose", "Dana Sample")
    assert row["record_path"] is None
    assert page["support"] == [] and page["oppose"] == []
    # No screen can link it to a placement record: buyer, admin and public
    # replies all carry no record address.
    mine = client.get(f"{AI}/requests/{item['id']}", headers=A).json()["data"]
    assert mine["placement"]["record_path"] is None
    listed = client.get(f"{AI}/requests", headers=A).json()["data"]
    assert [r["placement"]["record_path"] for r in listed if r["id"] == item["id"]] == [
        None
    ]
    staff = client.get(f"{ADMIN}/requests/{item['id']}", headers=ADMIN_AUTH).json()
    assert [p["record_path"] for p in staff["data"]["placements"]] == [None]
    assert "/placements/" not in str(bill_ads(client)["written_positions"]).replace(
        "/api/v1/placements/", ""
    )
    number = placement["placement_number"]
    assert client.get(f"/api/v1/placements/{number}").status_code == 404
    counted = client.post(f"/api/v1/placements/{number}/counts", json={"kind": "shown"})
    assert counted.status_code == 404
    patched = client.patch(
        f"{ADMIN}/placements/{number}",
        json={"amount_paid_cents": 100},
        headers=ADMIN_AUTH,
    )
    assert patched.status_code == 409
    # Staff take it down; it leaves the page and stays in admin.
    taken = client.post(
        f"{ADMIN}/requests/{item['id']}/suspend",
        json={"expected_revision": 1, "reason": "Taken down."},
        headers=ADMIN_AUTH,
    )
    assert taken.status_code == 200, taken.text
    assert bill_ads(client)["written_positions"] == []
    queue = client.get(f"{ADMIN}/requests?status=all", headers=ADMIN_AUTH).json()[
        "data"
    ]
    assert [r["status"] for r in queue if r["id"] == item["id"]] == ["suspended"]


def test_a_paid_ad_with_no_first_day_never_shows(world):
    client = world["client"]
    approved = decide(client, submit(client))
    number = approved["placements"][0]["placement_number"]
    assert bill_ads(client)["support"] == []
    assert client.get(f"/api/v1/placements/{number}").status_code == 404
    counted = client.post(f"/api/v1/placements/{number}/counts", json={"kind": "shown"})
    assert counted.status_code == 404


def test_a_studio_customer_submits_a_written_position_for_review(world):
    client = world["client"]
    item = submit(
        client,
        request_type="bill_written",
        message="We support it.",
        author={"name": "Dana Sample"},
    )
    assert item["status"] == "in_review"
    waiting = client.get(f"{ADMIN}/requests", headers=ADMIN_AUTH).json()["data"]
    assert [r["status"] for r in waiting if r["id"] == item["id"]] == ["in_review"]
    assert bill_ads(client)["written_positions"] == []


def test_no_buyer_reply_carries_the_suspension_reason(world):
    client = world["client"]
    reason = "Staff-only suspension reason text."
    approved = approve_now(client, ready(client, submit(client)))
    suspended = client.post(
        f"{ADMIN}/requests/{approved['id']}/suspend",
        json={"expected_revision": approved["revision_number"], "reason": reason},
        headers=ADMIN_AUTH,
    )
    assert suspended.status_code == 200, suspended.text
    assert reason in suspended.text  # staff read it
    replies = [
        client.get(f"{AI}/requests", headers=A),
        client.get(f"{AI}/requests/{approved['id']}", headers=A),
        # alethical.com's signed-in answers, for any account.
        client.get("/api/v1/me", headers=OWNER),
    ]
    for reply in replies:
        assert reply.status_code == 200, reply.text
        assert reason not in reply.text
    mine = replies[1].json()["data"]
    assert mine["status"] == "suspended"
