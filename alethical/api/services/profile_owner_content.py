"""A claimed profile owner's own positions by issue, and a legislator's 1 free own video.

Kept apart from the public record and from paid policy ads. Ownership is the existing
claim authority: an approved candidate claim for candidate profiles. Legislator profile
claims are not built yet (issue 2618), so a legislator profile has no owner until they are;
``profile_owner`` is the 1 place that changes when they ship.

Until then an Alethical admin posts a legislator's positions and own video by hand, after
confirming each request with the legislator through the official email address the
Legislature lists, keeping the legislator's words exactly as written. That admin path
(``admin=True``) reaches legislator profiles only, never grants a non-admin anything, and
stores no correspondence: the confirmation stays in staff email.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from alethical.api.services.policy_ad_files import fail, keep, settings, short_url
from alethical.api.services.policy_ads import resolve_profile
from alethical.db.models import Bill, CandidateClaim, UserAccount
from alethical.db.policy_ads import ProfileOwnVideo as Video
from alethical.db.policy_ads import ProfilePosition as Position


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def profile_owner(db: Session, user: UserAccount, kind: str, stored_id: str) -> bool:
    if not user.is_active:
        return False
    if kind == "candidate":
        return (
            db.scalar(
                select(CandidateClaim.id).where(
                    CandidateClaim.candidate_id == stored_id,
                    CandidateClaim.user_id == user.id,
                    CandidateClaim.status == "approved",
                )
            )
            is not None
        )
    # Legislator profile claims are proposed, not built (issue 2618).
    return False


def owned_profile(
    db: Session, user: UserAccount, kind: str, profile_id: str, admin: bool = False
) -> str:
    stored, _ = resolve_profile(db, kind, profile_id)
    if admin:
        # Callers reach this only through the admin-only router.
        if kind != "legislator":
            raise fail(
                403,
                "Staff post only to legislator profiles",
                "profile-owner",
            )
        return stored
    if not profile_owner(db, user, kind, stored):
        if kind == "legislator":
            raise fail(
                403,
                "Legislator profiles cannot be claimed yet",
                "profile-claims-not-open",
            )
        raise fail(
            403, "Only the profile's approved owner can do this", "profile-owner"
        )
    return stored


def _bill_id(db: Session, bill_key: str | None) -> uuid.UUID | None:
    if not bill_key:
        return None
    bill = db.scalar(select(Bill.id).where(Bill.bill_key == bill_key))
    if bill is None:
        raise fail(422, "Choose a bill from Alethical's records", "policy-ads-bill")
    return bill


def _position_view(db: Session, row: Position) -> dict:
    bill = db.get(Bill, row.bill_id) if row.bill_id else None
    return {
        "id": str(row.id),
        "issue": row.issue,
        "body": row.body,
        # None means "Proposal, no bill".
        "bill": (
            {"bill_key": bill.bill_key, "title": bill.short_title or bill.title}
            if bill
            else None
        ),
        "published_at": _iso(row.published_at),
        "edited_at": _iso(row.edited_at),
        "version": row.version,
    }


def _positions(db: Session, kind: str, stored: str) -> list[dict]:
    rows = db.scalars(
        select(Position)
        .where(Position.profile_kind == kind, Position.profile_id == stored)
        .order_by(Position.issue, Position.published_at, Position.id)
    ).all()
    return [_position_view(db, r) for r in rows]


def _video_public(row: Video | None) -> bool:
    if row is None or row.review_status != "approved":
        return False
    return not (
        settings().own_video_captions == "required_file"
        and row.caption_object_key is None
    )


def _video_view(row: Video, kind: str, stored: str, *, owner: bool) -> dict:
    view = {
        "filename": row.filename,
        "posted_at": _iso(row.posted_at),
        "transcript": row.transcript,
        "has_captions": row.caption_object_key is not None,
        "video_path": f"/api/v1/profiles/{kind}/{stored}/own-video/media",
        "captions_path": (
            f"/api/v1/profiles/{kind}/{stored}/own-video/captions"
            if row.caption_object_key
            else None
        ),
        "version": row.version,
    }
    if owner:
        view.update(
            review_status=row.review_status,
            review_note=row.review_note,
            is_public=_video_public(row),
        )
    return view


def public_content(db: Session, kind: str, profile_id: str) -> dict:
    stored, _ = resolve_profile(db, kind, profile_id)
    video = db.get(Video, (kind, stored))
    return {
        "profile": {"kind": kind, "id": stored},
        "positions": _positions(db, kind, stored),
        "own_video": (
            _video_view(video, kind, stored, owner=False)
            if _video_public(video)
            else None
        ),
    }


def owner_content(
    db: Session, user: UserAccount, kind: str, profile_id: str, *, admin: bool = False
) -> dict:
    stored = owned_profile(db, user, kind, profile_id, admin)
    video = db.get(Video, (kind, stored))
    return {
        "profile": {"kind": kind, "id": stored},
        "positions": _positions(db, kind, stored),
        "own_video": (_video_view(video, kind, stored, owner=True) if video else None),
        "own_video_allowed": kind == "legislator",
    }


def add_position(
    db, user, kind, profile_id, body: dict, *, admin: bool = False
) -> dict:
    stored = owned_profile(db, user, kind, profile_id, admin)
    db.add(
        Position(
            profile_kind=kind,
            profile_id=stored,
            author_account_id=user.id,
            issue=body["issue"].strip(),
            body=body["body"].strip(),
            bill_id=_bill_id(db, body.get("bill_key")),
        )
    )
    db.commit()
    return owner_content(db, user, kind, stored, admin=admin)


def _position(db, kind, stored, position_id) -> Position:
    row = db.scalar(
        select(Position)
        .where(
            Position.id == position_id,
            Position.profile_kind == kind,
            Position.profile_id == stored,
        )
        .with_for_update()
    )
    if row is None:
        raise fail(404, "Position not found", "policy-ads-not-found")
    return row


def _version(actual: int, expected: int) -> None:
    if actual != expected:
        raise fail(
            409, "This changed since you opened it. Reload and try again.", "conflict"
        )


def edit_position(
    db, user, kind, profile_id, position_id, body: dict, *, admin: bool = False
) -> dict:
    stored = owned_profile(db, user, kind, profile_id, admin)
    row = _position(db, kind, stored, position_id)
    _version(row.version, body["expected_version"])
    row.issue = body["issue"].strip()
    row.body = body["body"].strip()
    row.bill_id = _bill_id(db, body.get("bill_key"))
    row.edited_at = _now()
    row.version += 1
    db.commit()
    return owner_content(db, user, kind, stored, admin=admin)


def remove_position(
    db, user, kind, profile_id, position_id, expected: int, *, admin: bool = False
) -> dict:
    stored = owned_profile(db, user, kind, profile_id, admin)
    row = _position(db, kind, stored, position_id)
    _version(row.version, expected)
    db.delete(row)
    db.commit()
    return owner_content(db, user, kind, stored, admin=admin)


def legislator_only(kind: str) -> None:
    if kind != "legislator":
        raise fail(
            403,
            "Only legislators can add their own video to a profile",
            "profile-own-video",
        )


def put_video(db, user, kind, profile_id, received, *, admin: bool = False) -> dict:
    legislator_only(kind)
    stored = owned_profile(db, user, kind, profile_id, admin)
    key = f"profile-videos/{kind}/{stored}/{uuid.uuid4()}"
    keep(key, received)
    held = settings().own_video_review == "required"
    row = db.scalar(
        select(Video)
        .where(Video.profile_kind == kind, Video.profile_id == stored)
        .with_for_update()
    )
    if row is None:
        row = Video(profile_kind=kind, profile_id=stored, version=0)
        db.add(row)
    # A replacement is a new video: its captions, transcript and review start over.
    row.author_account_id = user.id
    row.filename = received.filename
    row.content_type = received.content_type
    row.size_bytes = received.size
    row.sha256 = received.sha256
    row.object_key = key
    row.caption_object_key = None
    row.transcript = None
    row.review_status = "held" if held else "approved"
    row.review_note = None
    row.reviewed_at = None
    row.posted_at = _now()
    row.version += 1
    db.commit()
    return owner_content(db, user, kind, stored, admin=admin)


def _video(db, kind, stored) -> Video:
    row = db.scalar(
        select(Video)
        .where(Video.profile_kind == kind, Video.profile_id == stored)
        .with_for_update()
    )
    if row is None:
        raise fail(404, "No video on this profile", "policy-ads-not-found")
    return row


def _back_to_review(row: Video) -> None:
    """Changed words on a reviewed video go back to review before anyone sees them."""
    if settings().own_video_review == "required":
        row.review_status = "held"
        row.review_note = None
        row.reviewed_at = None


def put_captions(db, user, kind, profile_id, received, *, admin: bool = False) -> dict:
    legislator_only(kind)
    stored = owned_profile(db, user, kind, profile_id, admin)
    row = _video(db, kind, stored)
    key = f"profile-videos/{kind}/{stored}/{uuid.uuid4()}-captions"
    keep(key, received)
    row.caption_object_key = key
    _back_to_review(row)
    row.version += 1
    db.commit()
    return owner_content(db, user, kind, stored, admin=admin)


def put_transcript(
    db, user, kind, profile_id, text: str, expected: int, *, admin: bool = False
) -> dict:
    legislator_only(kind)
    stored = owned_profile(db, user, kind, profile_id, admin)
    row = _video(db, kind, stored)
    _version(row.version, expected)
    row.transcript = text.strip() or None
    _back_to_review(row)
    row.version += 1
    db.commit()
    return owner_content(db, user, kind, stored, admin=admin)


def remove_video(
    db, user, kind, profile_id, expected: int, *, admin: bool = False
) -> dict:
    legislator_only(kind)
    stored = owned_profile(db, user, kind, profile_id, admin)
    row = _video(db, kind, stored)
    _version(row.version, expected)
    db.delete(row)
    db.commit()
    return owner_content(db, user, kind, stored, admin=admin)


def media_url(db: Session, kind: str, profile_id: str, captions: bool) -> str:
    stored, _ = resolve_profile(db, kind, profile_id)
    row = db.get(Video, (kind, stored))
    if not _video_public(row) or (captions and row.caption_object_key is None):
        raise fail(404, "Video not found", "policy-ads-not-found")
    return short_url(row.caption_object_key if captions else row.object_key)


# --- Admin review of held videos -----------------------------------------------


def held_videos(db: Session) -> list[dict]:
    rows = db.scalars(
        select(Video).where(Video.review_status == "held").order_by(Video.posted_at)
    ).all()
    return [
        {
            "profile": {"kind": r.profile_kind, "id": r.profile_id},
            **_video_view(r, r.profile_kind, r.profile_id, owner=True),
            "review_url": short_url(r.object_key),
        }
        for r in rows
    ]


def review_video(db, kind, profile_id, action: str, note: str | None, expected: int):
    stored, _ = resolve_profile(db, kind, profile_id)
    row = _video(db, kind, stored)
    _version(row.version, expected)
    if action == "decline" and not (note or "").strip():
        raise fail(422, "Write the note the owner will read", "policy-ads-note")
    row.review_status = "approved" if action == "approve" else "declined"
    row.review_note = (note or "").strip() or None
    row.reviewed_at = _now()
    row.version += 1
    db.commit()
    return _video_view(row, kind, stored, owner=True)
