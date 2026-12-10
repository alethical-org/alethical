"""Policy ad requests on Alethical.AI, admin review, and alethical.com placements.

Rules carried here (docs/architecture/policy-ads-system-design.md):
- Only bills, versions and sections we hold can be cited; the source link is ours.
- An approval names 1 exact revision. Any change is a new revision and a new review.
- Nothing is public without an approval and a start date that has arrived.
- Paid content is read only by these functions, never by summaries, search or Ask.
"""

from __future__ import annotations

import random
import re
import uuid
from datetime import date, datetime, timezone
from typing import Any, Iterable
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from alethical.api.services.policy_ad_files import fail, settings, short_url
from alethical.db.models import (
    Bill,
    BillVersion,
    BillVersionSection,
    CandidateRecord,
    Jurisdiction,
    LegislativeSession,
    Legislator,
)
from alethical.db.policy_ads import (
    PolicyAdDailyCount as Count,
    PolicyAdEvent as Event,
    PolicyAdFile as File,
    PolicyAdPlacement as Placement,
    PolicyAdRequest as Request,
    PolicyAdRevision as Revision,
)

MINNESOTA = ZoneInfo("America/Chicago")
# A suspended ad can be revised: the replacement is reviewed and gets its own
# placement, while the suspended one keeps its record.
REVISABLE = {"in_review", "changes_requested", "approved", "suspended"}
VIDEO_TYPES = {"bill_video", "profile_video"}
_rotation = random.SystemRandom()


def today() -> date:
    return datetime.now(MINNESOTA).date()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: date | datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


# --- What a request may cite -----------------------------------------------------


def _bill(db: Session, bill_key: str, missing: int = 422) -> Bill:
    bill = db.scalar(select(Bill).where(Bill.bill_key == bill_key))
    if bill is None:
        raise fail(missing, "Choose a bill from Alethical's records", "policy-ads-bill")
    return bill


def cited_bill(db: Session, bill: dict) -> dict:
    """Resolve the bill, exact version and section; refuse anything we do not hold."""
    row = _bill(db, bill["bill_key"])
    version = db.scalar(
        select(BillVersion).where(
            BillVersion.bill_id == row.id,
            BillVersion.version_code == bill["version_code"],
        )
    )
    if version is None:
        raise fail(
            422, "Choose a version of this bill that Alethical holds", "policy-ads-bill"
        )
    section = db.scalar(
        select(BillVersionSection).where(
            BillVersionSection.bill_version_id == version.id,
            BillVersionSection.source_order == bill["section_source_order"],
        )
    )
    if section is None:
        raise fail(
            422, "Choose a section of this bill version", "policy-ads-bill-section"
        )
    source_url = version.html_url or version.pdf_url or row.official_url
    if not source_url:
        raise fail(
            422,
            "Alethical has no official source link for this bill version",
            "policy-ads-bill",
        )
    session, jurisdiction = db.execute(
        select(LegislativeSession.name, Jurisdiction.name)
        .join(Jurisdiction, Jurisdiction.id == LegislativeSession.jurisdiction_id)
        .where(LegislativeSession.id == row.session_id)
    ).one()
    return {
        "bill_id": row.id,
        "bill_version_id": version.id,
        "bill_version_section_id": section.id,
        "jurisdiction": jurisdiction,
        "session_name": session,
        "bill_key": row.bill_key,
        "version_code": version.version_code,
        "section_label": section.section_id_text,
        "source_url": source_url,
        "position": bill["position"],
    }


def resolve_profile(db: Session, kind: str, profile_id: str) -> tuple[str, str]:
    """(stored id, display name) for a profile we hold; legislators accept a slug."""
    if kind == "legislator":
        try:
            ident = uuid.UUID(profile_id)
            row = db.get(Legislator, ident)
        except ValueError:
            row = db.scalar(select(Legislator).where(Legislator.slug == profile_id))
        if row is not None:
            return str(row.id), row.full_name
    elif kind == "candidate":
        row = db.get(CandidateRecord, profile_id)
        if row is not None:
            name = (row.public_payload or {}).get("candidate", {}).get("name")
            return row.id, name or ""
    raise fail(404, "Profile not found", "policy-ads-profile")


def _files(db: Session, owner: str, ids: Iterable[uuid.UUID]) -> list[File]:
    ids = list(dict.fromkeys(ids))
    if not ids:
        return []
    rows = db.scalars(
        select(File).where(File.id.in_(ids), File.owner_subject == owner)
    ).all()
    if len(rows) != len(ids):
        raise fail(422, "Attach only files you uploaded", "policy-ads-files")
    return rows


def _content(db: Session, owner: str, request_type: str, body: dict) -> dict:
    bill, profile = body.get("bill"), body.get("profile")
    if request_type in {"bill_video", "bill_written"}:
        if bill is None or profile is not None:
            raise fail(422, "Choose a bill for this request", "policy-ads-shape")
    if request_type == "profile_video" and profile is None:
        raise fail(422, "Choose a profile for this request", "policy-ads-shape")
    if request_type == "bill_written" and body.get("video_file_id"):
        raise fail(422, "A written position has no video", "policy-ads-shape")
    if request_type != "print" and body.get("print_format"):
        raise fail(422, "Only a print ad has a print format", "policy-ads-shape")
    author = body.get("author")
    if request_type == "bill_written" and not (author or {}).get("name"):
        raise fail(422, "Name who the written position is by", "policy-ads-shape")
    if request_type != "bill_written" and author:
        raise fail(422, "Only a written position has a byline", "policy-ads-shape")
    # A written position is free: it names its author and has no payer.
    if request_type == "bill_written" and body.get("payer_name"):
        raise fail(422, "A written position has no payer", "policy-ads-shape")
    if request_type != "bill_written" and not (
        body.get("payer_name") and body.get("sponsor_type")
    ):
        raise fail(422, "Name who paid for this ad", "policy-ads-shape")
    content: dict[str, Any] = {
        "message": body["message"],
        "print_format": body.get("print_format"),
        "payer_name": body.get("payer_name") or None,
        "sponsor_type": body.get("sponsor_type") if body.get("payer_name") else None,
        "review_contact_name": body["review_contact"].get("name") or None,
        "review_contact_email": body["review_contact"]["email"],
        "review_contact_phone": body["review_contact"].get("phone"),
        "review_contact_other": body["review_contact"].get("other") or None,
        "author_name": (author or {}).get("name"),
        "author_organization": (author or {}).get("organization") or None,
    }
    if bill is not None:
        content.update(cited_bill(db, bill))
    if profile is not None:
        content["profile_kind"] = profile["kind"]
        content["profile_id"] = resolve_profile(db, profile["kind"], profile["id"])[0]
    supporting = _files(db, owner, body.get("supporting_file_ids") or [])
    if any(f.kind != "supporting" for f in supporting):
        raise fail(422, "Attach supporting files here", "policy-ads-files")
    content["supporting_file_ids"] = [str(f.id) for f in supporting]
    if body.get("video_file_id"):
        (video,) = _files(db, owner, [body["video_file_id"]])
        if video.kind != "video":
            raise fail(
                422, "Attach a video file as the finished video", "policy-ads-files"
            )
        content["video_file_id"] = video.id
    return content


# --- Customer --------------------------------------------------------------------


def _event(db: Session, request: Request, kind: str, **fields) -> None:
    db.add(
        Event(
            request_id=request.id,
            revision_number=request.revision_number,
            kind=kind,
            **fields,
        )
    )


def create(db: Session, owner: str, body: dict) -> dict:
    request = Request(
        id=uuid.uuid4(),
        owner_subject=owner,
        request_type=body["request_type"],
        status="in_review",
        revision_number=1,
    )
    content = _content(db, owner, request.request_type, body)
    db.add(request)
    db.flush()
    db.add(Revision(request_id=request.id, revision_number=1, **content))
    _event(db, request, "submitted")
    db.commit()
    return customer_view(db, request)


def _locked(db: Session, request_id: uuid.UUID, owner: str | None = None) -> Request:
    query = select(Request).where(Request.id == request_id).with_for_update()
    if owner is not None:
        query = query.where(Request.owner_subject == owner)
    request = db.scalar(query)
    if request is None:
        raise fail(404, "Request not found", "policy-ads-not-found")
    return request


def _expect(request: Request, expected: int) -> None:
    if request.revision_number != expected:
        raise fail(
            409,
            "This request changed since you opened it. Reload and try again.",
            "policy-ads-conflict",
        )


def _current_placement(db: Session, request: Request) -> Placement | None:
    if request.approved_revision_number is None:
        return None
    return db.scalar(
        select(Placement)
        .join(Revision, Revision.id == Placement.revision_id)
        .where(
            Revision.request_id == request.id,
            Revision.revision_number == request.approved_revision_number,
        )
    )


def _not_live(db: Session, request: Request) -> None:
    """A live ad is read only. It can be suspended; a replacement is then reviewed
    and runs under its own placement, and the suspended record keeps its own."""
    placement = _current_placement(db, request)
    if request.status == "approved" and placement is not None and has_begun(placement):
        raise fail(
            409,
            "This ad has started running. Suspend it before sending a replacement.",
            "policy-ads-live",
        )


def _withdraw_scheduled(db: Session, request: Request) -> None:
    """An approved ad that has not started yet stops waiting until a new review."""
    placement = _current_placement(db, request)
    if placement is not None and placement_state(placement) == "scheduled":
        placement.withdrawn_at = _now()


def revise(
    db: Session, owner: str, request_id: uuid.UUID, expected: int, body: dict
) -> dict:
    request = _locked(db, request_id, owner)
    _expect(request, expected)
    if body["request_type"] != request.request_type:
        raise fail(
            422, "Start a new request for a different kind of ad", "policy-ads-shape"
        )
    if request.status not in REVISABLE:
        raise fail(409, "This request can no longer be changed", "policy-ads-closed")
    _not_live(db, request)
    content = _content(db, owner, request.request_type, body)
    _withdraw_scheduled(db, request)
    request.revision_number += 1
    request.status = "in_review"
    request.approved_revision_number = None
    request.updated_at = _now()
    db.add(
        Revision(
            request_id=request.id, revision_number=request.revision_number, **content
        )
    )
    _event(db, request, "resubmitted")
    db.commit()
    return customer_view(db, request)


def mine(db: Session, owner: str) -> list[dict]:
    rows = db.scalars(
        select(Request)
        .where(Request.owner_subject == owner)
        .order_by(Request.submitted_at.desc(), Request.id)
    ).all()
    return [_summary(db, row) for row in rows]


def owned(db: Session, owner: str, request_id: uuid.UUID) -> dict:
    request = db.scalar(
        select(Request).where(Request.id == request_id, Request.owner_subject == owner)
    )
    if request is None:
        raise fail(404, "Request not found", "policy-ads-not-found")
    return customer_view(db, request)


# --- Serializers -----------------------------------------------------------------


def _revision(db: Session, request: Request, number: int | None = None) -> Revision:
    return db.scalar(
        select(Revision).where(
            Revision.request_id == request.id,
            Revision.revision_number == (number or request.revision_number),
        )
    )


def _bill_version_changed(db: Session, revision: Revision) -> bool | None:
    if revision.bill_id is None:
        return None
    current = db.scalar(
        select(BillVersion.id).where(
            BillVersion.bill_id == revision.bill_id, BillVersion.is_current.is_(True)
        )
    )
    return current is not None and current != revision.bill_version_id


def _profile_ref(db: Session, revision: Revision) -> dict | None:
    if revision.profile_kind is None:
        return None
    try:
        _, name = resolve_profile(db, revision.profile_kind, revision.profile_id)
    except Exception:
        name = None
    return {"kind": revision.profile_kind, "id": revision.profile_id, "name": name}


def _bill_ref(revision: Revision) -> dict | None:
    if revision.bill_id is None:
        return None
    return {
        "jurisdiction": revision.jurisdiction,
        "session": revision.session_name,
        "bill_key": revision.bill_key,
        "version_code": revision.version_code,
        "section": revision.section_label,
        "source_url": revision.source_url,
    }


def _file_view(row: File) -> dict:
    return {
        "id": str(row.id),
        "kind": row.kind,
        "filename": row.filename,
        "content_type": row.content_type,
        "size_bytes": row.size_bytes,
    }


def _content_view(
    db: Session, revision: Revision, *, private: bool, admin: bool = False
) -> dict:
    ids = [uuid.UUID(i) for i in revision.supporting_file_ids]
    if revision.video_file_id:
        ids.append(revision.video_file_id)
    if revision.captions_file_id:
        ids.append(revision.captions_file_id)
    files = {f.id: f for f in db.scalars(select(File).where(File.id.in_(ids)))}
    view = {
        "revision_number": revision.revision_number,
        "submitted_at": _iso(revision.created_at),
        "bill": _bill_ref(revision),
        "position": revision.position,
        "profile": _profile_ref(db, revision),
        "message": revision.message,
        "print_format": revision.print_format,
        "payer_name": revision.payer_name,
        "sponsor_type": revision.sponsor_type,
        "supporting_files": [
            _file_view(files[uuid.UUID(i)]) for i in revision.supporting_file_ids
        ],
        "video_file": (
            _file_view(files[revision.video_file_id])
            if revision.video_file_id
            else None
        ),
        "author": _author(revision),
        "bill_version_changed": _bill_version_changed(db, revision),
    }
    if private:
        view["review_contact"] = {
            "name": revision.review_contact_name,
            "email": revision.review_contact_email,
            "phone": revision.review_contact_phone,
            "other": revision.review_contact_other,
        }
    if admin:
        view["prepared"] = {
            "public_message": revision.public_message,
            "captions_file": (
                _file_view(files[revision.captions_file_id])
                if revision.captions_file_id
                else None
            ),
            "prepared_at": _iso(revision.prepared_at),
        }
    return view


def placement_state(row: Placement, on: date | None = None) -> str:
    on = on or today()
    if row.suspended_at is not None:
        return "suspended"
    if row.withdrawn_at is not None:
        return "ended"
    if row.runs_from is None or on < row.runs_from:
        return "scheduled"
    if row.runs_until is not None and on > row.runs_until:
        return "ended"
    return "running"


def _stopped_on(row: Placement) -> date | None:
    stamp = row.suspended_at or row.withdrawn_at
    return stamp.astimezone(MINNESOTA).date() if stamp else None


def has_begun(row: Placement, on: date | None = None) -> bool:
    """Public once it has started; a record that never ran is never public."""
    on = on or today()
    if row.runs_from is None or row.runs_from > on:
        return False
    stopped = _stopped_on(row)
    return stopped is None or row.runs_from <= stopped


def results(db: Session, placement: Placement | None) -> dict:
    """Counts as recorded. No row is "not counted yet" (null), never 0."""
    if placement is None:
        return {"times_shown": None, "times_opened": None, "counts_through": None}
    shown, opened, through = db.execute(
        select(
            func.sum(Count.shown), func.sum(Count.opened), func.max(Count.day)
        ).where(Count.placement_id == placement.id)
    ).one()
    if through is None:
        return {"times_shown": None, "times_opened": None, "counts_through": None}
    return {
        "times_shown": int(shown),
        "times_opened": int(opened),
        "counts_through": through.isoformat(),
    }


def record_path(placement: Placement, request_type: str) -> str | None:
    """The public placement record's address; a written position is free, not
    an ad, and an ad that has not begun has no public record."""
    if request_type == "bill_written" or not has_begun(placement):
        return None
    return f"/placements/{placement.placement_number}"


def _placement_view(row: Placement | None, request_type: str) -> dict | None:
    if row is None:
        return None
    return {
        "placement_number": row.placement_number,
        "record_path": record_path(row, request_type),
        "state": placement_state(row),
        "runs_from": _iso(row.runs_from),
        "runs_until": _iso(row.runs_until),
        "amount_paid_cents": row.amount_paid_cents,
        "suspended_on": _iso(_stopped_on(row)) if row.suspended_at else None,
    }


def _history(db: Session, request: Request, *, admin: bool) -> list[dict]:
    query = select(Event).where(Event.request_id == request.id)
    if not admin:
        # Staff work on the ad (dates, wording, video) is not a review decision.
        query = query.where(Event.kind.not_in(("placement_updated", "prepared")))
    rows = db.scalars(query.order_by(Event.created_at, Event.id)).all()
    return [
        {
            "kind": e.kind,
            "revision_number": e.revision_number,
            "at": _iso(e.created_at),
            "note": e.customer_note,
            **({"reason": e.private_note} if admin and e.private_note else {}),
        }
        for e in rows
    ]


def _author(revision: Revision) -> dict | None:
    if revision.author_name is None:
        return None
    return {"name": revision.author_name, "organization": revision.author_organization}


def _latest_placement(db: Session, request: Request) -> Placement | None:
    return _current_placement(db, request) or db.scalar(
        select(Placement)
        .where(Placement.request_id == request.id)
        .order_by(Placement.created_at.desc())
        .limit(1)
    )


def _summary(db: Session, request: Request) -> dict:
    revision = _revision(db, request)
    placement = _latest_placement(db, request)
    return {
        "id": str(request.id),
        "request_type": request.request_type,
        "status": request.status,
        "revision_number": request.revision_number,
        "submitted_at": _iso(request.submitted_at),
        "bill": _bill_ref(revision),
        "position": revision.position,
        "profile": _profile_ref(db, revision),
        "payer_name": revision.payer_name,
        "author": _author(revision),
        "placement": (
            {
                "placement_number": placement.placement_number,
                "record_path": record_path(placement, request.request_type),
                "state": placement_state(placement),
            }
            if placement is not None
            else None
        ),
    }


def customer_view(db: Session, request: Request) -> dict:
    placement = _latest_placement(db, request)
    return {
        **_summary(db, request),
        "updated_at": _iso(request.updated_at),
        "current": _content_view(db, _revision(db, request), private=True),
        "history": _history(db, request, admin=False),
        "placement": _placement_view(placement, request.request_type),
        "results": results(db, placement),
    }


# --- Admin -----------------------------------------------------------------------


def queue(db: Session, status: str, offset: int, limit: int) -> dict:
    query = select(Request)
    if status != "all":
        query = query.where(Request.status == status)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        query.order_by(Request.updated_at, Request.id).offset(offset).limit(limit)
    ).all()
    items = []
    for row in rows:
        revision = _revision(db, row)
        items.append(
            {
                **_summary(db, row),
                "updated_at": _iso(row.updated_at),
                "bill_version_changed": _bill_version_changed(db, revision),
            }
        )
    return {"data": items, "total": total}


_REDLINE = re.compile(r"deleted text begin\s*(.*?)\s*deleted text end", re.I | re.S)
_INSERTED = re.compile(r"\s*new text (?:begin|end)\s*", re.I)


def reading_paragraphs(raw_text: str) -> list[list[dict]]:
    """A section's text for the reviewer: paragraphs of runs, with the Revisor's
    "deleted text begin … end" words turned into a `deleted` run the screen
    strikes through (as the bill page does) and blank runs dropped."""
    paragraphs = []
    for block in re.split(r"\n\s*\n", raw_text.replace("\r", "")):
        runs, at = [], 0
        for match in _REDLINE.finditer(block):
            runs.append({"text": block[at : match.start()], "deleted": False})
            runs.append({"text": match.group(1), "deleted": True})
            at = match.end()
        runs.append({"text": block[at:], "deleted": False})
        cleaned = []
        for run in runs:
            text = re.sub(r"\s+", " ", _INSERTED.sub(" ", run["text"]))
            if text.strip():
                cleaned.append({"text": text, "deleted": run["deleted"]})
        if cleaned:
            cleaned[0]["text"] = cleaned[0]["text"].lstrip()
            cleaned[-1]["text"] = cleaned[-1]["text"].rstrip()
            paragraphs.append(cleaned)
    return paragraphs


def _surrounding(db: Session, revision: Revision) -> dict | None:
    if revision.bill_id is None:
        return None
    # A re-import can drop the cited section; the reviewer then sees no text and
    # reads the cited version at its source link.
    cited = (
        db.get(BillVersionSection, revision.bill_version_section_id)
        if revision.bill_version_section_id
        else None
    )
    rows = (
        db.scalars(
            select(BillVersionSection)
            .where(
                BillVersionSection.bill_version_id == cited.bill_version_id,
                BillVersionSection.source_order.between(
                    cited.source_order - 1, cited.source_order + 1
                ),
            )
            .order_by(BillVersionSection.source_order)
        ).all()
        if cited
        else []
    )
    current = db.scalar(
        select(BillVersion.version_code).where(
            BillVersion.bill_id == revision.bill_id, BillVersion.is_current.is_(True)
        )
    )

    def view(row: BillVersionSection) -> dict:
        return {
            "section": row.section_id_text,
            "source_order": row.source_order,
            "heading": row.section_heading,
            "paragraphs": reading_paragraphs(row.raw_text),
            "cited": row.id == cited.id,
        }

    return {
        "cited_version": revision.version_code,
        "current_version": current,
        "source_url": revision.source_url,
        "cited_section_held": cited is not None,
        "sections": [view(r) for r in rows],
    }


def admin_view(db: Session, request_id: uuid.UUID) -> dict:
    request = db.get(Request, request_id)
    if request is None:
        raise fail(404, "Request not found", "policy-ads-not-found")
    revision = _revision(db, request)
    placements = db.scalars(
        select(Placement)
        .where(Placement.request_id == request.id)
        .order_by(Placement.created_at)
    ).all()
    current = _current_placement(db, request)
    content = _content_view(db, revision, private=True, admin=True)
    content["published_message"] = published_message(revision, request.request_type)
    content["approval_problem"] = _approval_problem(revision, request.request_type)
    return {
        **_summary(db, request),
        "updated_at": _iso(request.updated_at),
        "approved_revision_number": request.approved_revision_number,
        "current": content,
        "bill_text": _surrounding(db, revision),
        "history": _history(db, request, admin=True),
        "placements": [_placement_view(p, request.request_type) for p in placements],
        "results": results(db, current),
    }


def review(
    db: Session,
    actor: uuid.UUID,
    request_id: uuid.UUID,
    *,
    expected: int,
    action: str,
    note: str | None,
    runs_from: date | None,
    runs_until: date | None,
    amount_paid_cents: int | None,
) -> dict:
    request = _locked(db, request_id)
    _expect(request, expected)
    if request.status != "in_review":
        raise fail(409, "Only a request in review can be decided", "policy-ads-closed")
    if action in {"request_changes", "decline"} and not (note or "").strip():
        raise fail(422, "Write the note the customer will read", "policy-ads-note")
    if action == "approve":
        if request.request_type == "bill_written":
            # A written position is free: it publishes on approval, with no
            # schedule and no payment.
            if runs_from or runs_until or amount_paid_cents is not None:
                raise fail(
                    422,
                    "A written position has no schedule or payment",
                    "policy-ads-shape",
                )
            runs_from = today()
        _check_dates(runs_from, runs_until)
        revision = _revision(db, request)
        problem = _approval_problem(revision, request.request_type)
        if problem is not None:
            raise fail(409, problem, "policy-ads-not-ready")
        db.add(
            Placement(
                request_id=request.id,
                revision_id=revision.id,
                runs_from=runs_from,
                runs_until=runs_until,
                amount_paid_cents=amount_paid_cents,
            )
        )
        request.status = "approved"
        request.approved_revision_number = request.revision_number
        _event(db, request, "approved", actor_account_id=actor, customer_note=note)
    else:
        request.status = (
            "changes_requested" if action == "request_changes" else "declined"
        )
        _event(
            db,
            request,
            "changes_requested" if action == "request_changes" else "declined",
            actor_account_id=actor,
            customer_note=note.strip(),
        )
    request.updated_at = _now()
    db.commit()
    return admin_view(db, request.id)


def published_message(revision: Revision, request_type: str) -> str | None:
    """The words a public page prints. A video ad prints only the wording an
    Alethical admin set; a written position or print ad prints the customer's own."""
    if request_type in VIDEO_TYPES:
        return revision.public_message
    return revision.message


def _approval_problem(revision: Revision, request_type: str) -> str | None:
    # A video ad publishes only wording an admin set; its video is optional, and
    # with none it shows as text only. The customer's own brief never publishes.
    if request_type in VIDEO_TYPES and (
        revision.prepared_at is None or not revision.public_message
    ):
        return "Set the public wording before approving"
    return None


def prepare(
    db: Session,
    actor: uuid.UUID,
    request_id: uuid.UUID,
    *,
    expected: int,
    public_message: str,
    video_file_id: uuid.UUID | None,
    captions_file_id: uuid.UUID | None,
) -> dict:
    """An admin sets a video ad's public wording and attaches the prepared video.

    It is a new revision, so an approval names exactly this wording and video, and
    changing an approved ad's wording or video takes it off the page until a new
    review, the same as a customer's revision."""
    request = _locked(db, request_id)
    _expect(request, expected)
    if request.request_type not in VIDEO_TYPES:
        raise fail(
            422, "Only a video ad has wording set by Alethical", "policy-ads-shape"
        )
    if request.status not in {"in_review", "approved", "suspended"}:
        raise fail(409, "This request can no longer be changed", "policy-ads-closed")
    _not_live(db, request)
    if captions_file_id is not None and video_file_id is None:
        raise fail(422, "Attach the video before its captions", "policy-ads-files")
    wanted: dict[uuid.UUID, str] = {}
    if video_file_id is not None:
        wanted[video_file_id] = "video"
    if captions_file_id is not None:
        wanted[captions_file_id] = "captions"
    rows = {
        f.id: f
        for f in db.scalars(
            select(File).where(
                File.id.in_(list(wanted)), File.owner_subject == request.owner_subject
            )
        )
    }
    if any(rows.get(i) is None or rows[i].kind != k for i, k in wanted.items()):
        raise fail(
            422, "Attach a video and caption file for this request", "policy-ads-files"
        )
    current = _revision(db, request)
    copied = {
        column.key: getattr(current, column.key)
        for column in Revision.__table__.columns
        if column.key not in {"id", "request_id", "revision_number", "created_at"}
    }
    _withdraw_scheduled(db, request)
    request.revision_number += 1
    request.status = "in_review"
    request.approved_revision_number = None
    request.updated_at = _now()
    copied.update(
        public_message=public_message,
        video_file_id=video_file_id,
        captions_file_id=captions_file_id,
        prepared_at=_now(),
    )
    db.add(
        Revision(
            request_id=request.id, revision_number=request.revision_number, **copied
        )
    )
    _event(db, request, "prepared", actor_account_id=actor)
    db.commit()
    return admin_view(db, request.id)


def _check_dates(runs_from: date | None, runs_until: date | None) -> None:
    if runs_until is not None and runs_from is None:
        raise fail(422, "Set the first day before the last day", "policy-ads-dates")
    if runs_from and runs_until and runs_until < runs_from:
        raise fail(422, "The last day comes before the first day", "policy-ads-dates")


def suspend(
    db: Session, actor: uuid.UUID, request_id: uuid.UUID, expected: int, reason: str
) -> dict:
    request = _locked(db, request_id)
    _expect(request, expected)
    placement = _current_placement(db, request)
    if request.status != "approved" or placement is None:
        raise fail(409, "Only an approved ad can be suspended", "policy-ads-closed")
    if placement_state(placement) not in {"scheduled", "running"}:
        # An ended ad's record keeps its own status and stopped date.
        raise fail(409, "This ad has already ended", "policy-ads-closed")
    placement.suspended_at = _now()
    request.status = "suspended"
    request.updated_at = _now()
    _event(db, request, "suspended", actor_account_id=actor, private_note=reason)
    db.commit()
    return admin_view(db, request.id)


def update_placement(
    db: Session, actor: uuid.UUID, placement_number: int, changes: dict
) -> dict:
    placement = db.scalar(
        select(Placement)
        .where(Placement.placement_number == placement_number)
        .with_for_update()
    )
    if placement is None:
        raise fail(404, "Placement not found", "policy-ads-not-found")
    if db.get(Request, placement.request_id).request_type == "bill_written":
        raise fail(
            409, "A written position has no schedule or payment", "policy-ads-closed"
        )
    runs_from = changes.get("runs_from", placement.runs_from)
    runs_until = changes.get("runs_until", placement.runs_until)
    if {"runs_from", "runs_until"} & changes.keys() and placement_state(placement) in {
        "suspended",
        "ended",
    }:
        raise fail(
            409, "A stopped placement's dates stay as they ran", "policy-ads-closed"
        )
    if (
        "runs_from" in changes
        and runs_from != placement.runs_from
        and has_begun(placement)
    ):
        # Moving the start of an ad that has already run would hide its record.
        raise fail(
            409,
            "A placement that has started keeps its start date",
            "policy-ads-closed",
        )
    _check_dates(runs_from, runs_until)
    for key, value in changes.items():
        setattr(placement, key, value)
    request = db.get(Request, placement.request_id)
    _event(db, request, "placement_updated", actor_account_id=actor)
    db.commit()
    return admin_view(db, request.id)


# --- Public on alethical.com -----------------------------------------------------


def _public_rows(db: Session, *conditions) -> list[tuple[Placement, Revision, Request]]:
    return db.execute(
        select(Placement, Revision, Request)
        .join(Revision, Revision.id == Placement.revision_id)
        .join(Request, Request.id == Placement.request_id)
        .where(
            Placement.suspended_at.is_(None),
            Placement.withdrawn_at.is_(None),
            Request.status == "approved",
            *conditions,
        )
    ).all()


def _media_path(placement: Placement, part: str = "video") -> str:
    return f"/api/v1/placements/{placement.placement_number}/{part}"


def _public_ad(placement: Placement, revision: Revision, request: Request) -> dict:
    return {
        "placement_number": placement.placement_number,
        "record_path": record_path(placement, request.request_type),
        "request_type": request.request_type,
        "position": revision.position,
        "message": published_message(revision, request.request_type),
        "payer_name": revision.payer_name,
        "sponsor_type": revision.sponsor_type,
        "author": _author(revision) if request.request_type == "bill_written" else None,
        "bill": _bill_ref(revision),
        "video_path": _media_path(placement) if revision.video_file_id else None,
        "captions_path": (
            _media_path(placement, "captions") if revision.captions_file_id else None
        ),
        "runs_from": _iso(placement.runs_from),
        "runs_until": _iso(placement.runs_until),
    }


def _running(rows) -> list[dict]:
    on = today()
    found = [
        _public_ad(p, r, q) for p, r, q in rows if placement_state(p, on) == "running"
    ]
    # Equal terms: every qualifying ad, in a fresh random order on each read.
    _rotation.shuffle(found)
    return found


def bill_placements(db: Session, bill_key: str) -> dict:
    bill = _bill(db, bill_key, 404)
    rows = _public_rows(
        db,
        Revision.bill_id == bill.id,
        Request.request_type.in_(("bill_video", "bill_written")),
    )
    videos = _running([x for x in rows if x[2].request_type == "bill_video"])
    return {
        "bill_key": bill.bill_key,
        "support": [ad for ad in videos if ad["position"] == "support"],
        "oppose": [ad for ad in videos if ad["position"] == "oppose"],
        "written_positions": _running(
            [x for x in rows if x[2].request_type == "bill_written"]
        ),
    }


def profile_placements(db: Session, kind: str, profile_id: str) -> dict:
    stored, _ = resolve_profile(db, kind, profile_id)
    rows = _public_rows(
        db,
        Revision.profile_kind == kind,
        Revision.profile_id == stored,
        Request.request_type == "profile_video",
    )
    return {"profile": {"kind": kind, "id": stored}, "policy_ads": _running(rows)}


def _public_placement(db: Session, number: int) -> tuple[Placement, Revision, Request]:
    row = db.execute(
        select(Placement, Revision, Request)
        .join(Revision, Revision.id == Placement.revision_id)
        .join(Request, Request.id == Placement.request_id)
        .where(Placement.placement_number == number)
    ).first()
    # A written position is free, not an ad, so it has no placement record.
    if row is None or not has_begun(row[0]) or row[2].request_type == "bill_written":
        raise fail(404, "Placement not found", "policy-ads-not-found")
    return row


def _playable(placement: Placement) -> bool:
    state = placement_state(placement)
    return state == "running" or (
        state in {"ended", "suspended"} and settings().ended_placement_playable
    )


def placement_record(db: Session, number: int) -> dict:
    placement, revision, request = _public_placement(db, number)
    location = {
        "bill_video": "bill",
        "bill_written": "bill",
        "profile_video": "profile",
        "print": "print",
    }[request.request_type]
    state = placement_state(placement)
    profile = _profile_ref(db, revision)
    bill = _bill_ref(revision)
    if bill is not None:
        held = db.scalar(select(Bill).where(Bill.id == revision.bill_id))
        bill["title"] = (held.short_title or held.title) if held else None
    return {
        "placement_number": placement.placement_number,
        "record_kind": "alethical_placement",
        "is_fcc_filing": False,
        "location": location,
        "request_type": request.request_type,
        "bill": bill,
        "profile": profile,
        "position": revision.position,
        "payer_name": revision.payer_name,
        "sponsor_type": revision.sponsor_type,
        "author": _author(revision) if request.request_type == "bill_written" else None,
        "ad": {
            "message": published_message(revision, request.request_type),
            "print_format": revision.print_format,
            "has_video": revision.video_file_id is not None,
            "video_path": (
                _media_path(placement)
                if revision.video_file_id and _playable(placement)
                else None
            ),
            "captions_path": (
                _media_path(placement, "captions")
                if revision.captions_file_id and _playable(placement)
                else None
            ),
        },
        "runs_from": _iso(placement.runs_from),
        "runs_until": _iso(placement.runs_until),
        "state": state,
        "stopped_on": _iso(_stopped_on(placement)),
        "amount_paid_cents": placement.amount_paid_cents,
    }


def placement_video_url(db: Session, number: int, part: str = "video") -> str:
    placement, revision, _ = _public_placement(db, number)
    file_id = revision.video_file_id if part == "video" else revision.captions_file_id
    if file_id is None or not _playable(placement):
        raise fail(404, "Video not found", "policy-ads-not-found")
    return short_url(db.get(File, file_id).object_key)


def count(db: Session, number: int, kind: str) -> None:
    placement = db.scalar(
        select(Placement)
        .join(Request, Request.id == Placement.request_id)
        .where(
            Placement.placement_number == number,
            # Written positions are free and never counted as ads.
            Request.request_type != "bill_written",
        )
    )
    if placement is None or placement_state(placement) != "running":
        raise fail(404, "Placement not found", "policy-ads-not-found")
    shown, opened = (1, 0) if kind == "shown" else (0, 1)
    db.execute(
        insert(Count)
        .values(placement_id=placement.id, day=today(), shown=shown, opened=opened)
        .on_conflict_do_update(
            index_elements=[Count.placement_id, Count.day],
            set_={
                "shown": Count.shown + shown,
                "opened": Count.opened + opened,
            },
        )
    )
    db.commit()


# --- Files -----------------------------------------------------------------------


def save_file(db: Session, owner: str, kind: str, received) -> dict:
    from alethical.api.services.policy_ad_files import keep

    ident = uuid.uuid4()
    key = f"policy-ads/{ident}"
    keep(key, received)
    row = File(
        id=ident,
        owner_subject=owner,
        kind=kind,
        filename=received.filename,
        content_type=received.content_type,
        size_bytes=received.size,
        sha256=received.sha256,
        object_key=key,
    )
    db.add(row)
    db.commit()
    return _file_view(row)


def save_admin_file(db: Session, request_id: uuid.UUID, kind: str, received) -> dict:
    """A file an Alethical admin prepared for a customer's video ad. It belongs to
    that customer's account like their own uploads."""
    request = db.get(Request, request_id)
    if request is None:
        raise fail(404, "Request not found", "policy-ads-not-found")
    return save_file(db, request.owner_subject, kind, received)


def file_url(db: Session, file_id: uuid.UUID, owner: str | None) -> dict:
    query = select(File).where(File.id == file_id)
    if owner is not None:
        query = query.where(File.owner_subject == owner)
    row = db.scalar(query)
    if row is None:
        raise fail(404, "File not found", "policy-ads-not-found")
    return {**_file_view(row), "url": short_url(row.object_key), "expires_in": 300}


def citable(db: Session, bill_key: str) -> dict:
    """Every version and section of a bill we hold, for the request form."""
    bill = _bill(db, bill_key, 404)
    versions = db.scalars(
        select(BillVersion)
        .where(BillVersion.bill_id == bill.id)
        .order_by(BillVersion.sequence_number, BillVersion.version_code)
    ).all()
    sections = db.execute(
        select(
            BillVersionSection.bill_version_id,
            BillVersionSection.source_order,
            BillVersionSection.section_id_text,
            BillVersionSection.section_heading,
        )
        .where(BillVersionSection.bill_version_id.in_([v.id for v in versions]))
        .order_by(BillVersionSection.source_order)
    ).all()
    by_version: dict[uuid.UUID, list[dict]] = {}
    for version_id, order, label, heading in sections:
        by_version.setdefault(version_id, []).append(
            {"source_order": order, "section": label, "heading": heading}
        )
    session, jurisdiction = db.execute(
        select(LegislativeSession.name, Jurisdiction.name)
        .join(Jurisdiction, Jurisdiction.id == LegislativeSession.jurisdiction_id)
        .where(LegislativeSession.id == bill.session_id)
    ).one()
    return {
        "bill_key": bill.bill_key,
        "title": bill.short_title or bill.title,
        "jurisdiction": jurisdiction,
        "session": session,
        "versions": [
            {
                "version_code": v.version_code,
                "version_name": v.version_name,
                "is_current": v.is_current,
                "document_date": _iso(v.document_date),
                "source_url": v.html_url or v.pdf_url or bill.official_url,
                "sections": by_version.get(v.id, []),
            }
            for v in versions
        ],
    }
