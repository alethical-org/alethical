"""Policy ads: Alethical.AI requests, admin review, alethical.com placements and owners' words.

Design and every route: docs/architecture/policy-ads-system-design.md.
"""

from __future__ import annotations

import logging
from functools import partial
import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import RedirectResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from starlette.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from alethical.api.auth import get_current_user
from alethical.api.finance_access import require_finance_access
from alethical.api.rate_limit import rate_limit, trusted_client_ip
from alethical.api.routers.admin import require_admin
from alethical.api.services import policy_ads as ads
from alethical.api.services import profile_owner_content as owners
from alethical.api.services.finance_access import FinanceAccount
from alethical.api.services.policy_ad_files import fail, receive, settings_payload
from alethical.db.session import get_db


logger = logging.getLogger(__name__)


class PrivateRoute(APIRoute):
    """Never let a database exception carry a private review contact into the logs."""

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def private_handler(request):
            try:
                return await handler(request)
            except (HTTPException, RequestValidationError):
                raise
            except Exception as error:
                # The type and route only: the message may hold a private contact.
                logger.error(
                    "Policy ads route failed: %s %s %s",
                    request.method,
                    self.path,
                    type(error).__name__,
                )
                raise fail(503, "Policy ads are unavailable right now") from None

        return private_handler


customer = APIRouter(prefix="/finance/policy-ads", route_class=PrivateRoute)
admin = APIRouter(
    prefix="/admin/policy-ads",
    route_class=PrivateRoute,
    dependencies=[Depends(require_admin)],
)
public = APIRouter(route_class=PrivateRoute)
owner = APIRouter(prefix="/me/profile-content", route_class=PrivateRoute)

DB = Annotated[Session, Depends(get_db)]
Kind = Literal["legislator", "candidate"]


def _owner(account: FinanceAccount = Depends(require_finance_access)) -> str:
    return account.provider_subject


Owner = Annotated[str, Depends(_owner)]


# --- Request bodies --------------------------------------------------------------


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CitedBill(Strict):
    bill_key: str = Field(min_length=1, max_length=100)
    version_code: str = Field(min_length=1, max_length=50)
    section_source_order: int = Field(ge=0)
    position: Literal["support", "oppose"]


class Profile(Strict):
    kind: Kind
    id: str = Field(min_length=1, max_length=120)


class Contact(Strict):
    # The signed-off form asks only for Email and "Another way to reach you".
    name: str | None = Field(default=None, min_length=1, max_length=200)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=40)
    # "Another way to reach you (optional)": private, multiline, never public.
    other: str | None = Field(default=None, max_length=1000)


class Author(Strict):
    name: str = Field(min_length=1, max_length=200)
    organization: str | None = Field(default=None, max_length=300)


class AdRequest(Strict):
    request_type: Literal["bill_video", "profile_video", "bill_written", "print"]
    bill: CitedBill | None = None
    profile: Profile | None = None
    message: str = Field(min_length=1, max_length=5000)
    print_format: str | None = Field(default=None, max_length=2000)
    # Required for paid ads; a written position is free and has none.
    payer_name: str | None = Field(default=None, min_length=1, max_length=300)
    sponsor_type: (
        Literal[
            "individual", "company", "committee", "party", "pac", "legislator_committee"
        ]
        | None
    ) = None
    review_contact: Contact
    author: Author | None = None
    supporting_file_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    video_file_id: uuid.UUID | None = None


class Revision(AdRequest):
    expected_revision: int = Field(ge=1)


class Review(Strict):
    expected_revision: int = Field(ge=1)
    action: Literal["approve", "request_changes", "decline"]
    note: str | None = Field(default=None, max_length=2000)
    runs_from: date | None = None
    runs_until: date | None = None
    amount_paid_cents: int | None = Field(default=None, ge=0, le=10**12)


class Prepare(Strict):
    expected_revision: int = Field(ge=1)
    public_message: str = Field(min_length=1, max_length=5000)
    # No video: the ad shows as text only.
    video_file_id: uuid.UUID | None = None
    captions_file_id: uuid.UUID | None = None


class Suspend(Strict):
    expected_revision: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=2000)


class PlacementChange(Strict):
    runs_from: date | None = None
    runs_until: date | None = None
    amount_paid_cents: int | None = Field(default=None, ge=0, le=10**12)


class CountBody(Strict):
    kind: Literal["shown", "opened"]


class PositionBody(Strict):
    issue: str = Field(min_length=1, max_length=80)
    body: str = Field(min_length=1, max_length=2000)
    bill_key: str | None = Field(default=None, max_length=100)


class PositionEdit(PositionBody):
    expected_version: int = Field(ge=1)


class Expected(Strict):
    expected_version: int = Field(ge=1)


class Transcript(Expected):
    text: str = Field(max_length=20000)


class VideoReview(Expected):
    action: Literal["approve", "decline"]
    note: str | None = Field(default=None, max_length=2000)


def _private(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"


# --- Alethical.AI: the customer's own requests -----------------------------------


@customer.get("/requests")
def my_requests(owner_id: Owner, db: DB, response: Response):
    _private(response)
    return {"data": ads.mine(db, owner_id)}


@customer.post("/requests", status_code=201)
def create_request(body: AdRequest, owner_id: Owner, db: DB):
    return {"data": ads.create(db, owner_id, body.model_dump(mode="python"))}


@customer.get("/requests/{request_id}")
def my_request(request_id: uuid.UUID, owner_id: Owner, db: DB, response: Response):
    _private(response)
    return {"data": ads.owned(db, owner_id, request_id)}


@customer.put("/requests/{request_id}")
def revise_request(request_id: uuid.UUID, body: Revision, owner_id: Owner, db: DB):
    payload = body.model_dump(mode="python")
    expected = payload.pop("expected_revision")
    return {"data": ads.revise(db, owner_id, request_id, expected, payload)}


@customer.post("/files", status_code=201)
async def upload_file(
    request: Request,
    owner_id: Owner,
    db: DB,
    kind: Literal["supporting", "video"] = Query(),
    filename: str | None = Query(default=None, max_length=300),
):
    # Release the connection while the body arrives.
    db.rollback()
    received = await receive(request, kind, filename)
    return {
        "data": await run_in_threadpool(ads.save_file, db, owner_id, kind, received)
    }


@customer.get("/files/{file_id}")
def my_file(file_id: uuid.UUID, owner_id: Owner, db: DB, response: Response):
    _private(response)
    return {"data": ads.file_url(db, file_id, owner_id)}


@customer.get("/bills/{bill_key}")
def citable_bill(bill_key: str, _: Owner, db: DB):
    return {"data": ads.citable(db, bill_key)}


# --- Alethical admin role: review --------------------------------------------------


@admin.get("/requests")
def review_queue(
    db: DB,
    response: Response,
    status: Literal[
        "in_review", "changes_requested", "approved", "declined", "suspended", "all"
    ] = "in_review",
    offset: int = Query(default=0, ge=0, le=1_000_000),
    limit: int = Query(default=25, ge=1, le=100),
):
    _private(response)
    return ads.queue(db, status, offset, limit)


@admin.get("/requests/{request_id}")
def review_detail(request_id: uuid.UUID, db: DB, response: Response):
    _private(response)
    return {"data": ads.admin_view(db, request_id)}


@admin.post("/requests/{request_id}/review")
def decide(request_id: uuid.UUID, body: Review, db: DB, user=Depends(get_current_user)):
    return {
        "data": ads.review(
            db,
            user.id,
            request_id,
            expected=body.expected_revision,
            action=body.action,
            note=body.note,
            runs_from=body.runs_from,
            runs_until=body.runs_until,
            amount_paid_cents=body.amount_paid_cents,
        )
    }


@admin.post("/requests/{request_id}/files", status_code=201)
async def prepare_file(
    request_id: uuid.UUID,
    request: Request,
    db: DB,
    kind: Literal["video", "captions"] = Query(),
    filename: str | None = Query(default=None, max_length=300),
):
    db.rollback()
    received = await receive(request, kind, filename)
    return {
        "data": await run_in_threadpool(
            ads.save_admin_file, db, request_id, kind, received
        )
    }


@admin.post("/requests/{request_id}/prepare")
def prepare(
    request_id: uuid.UUID, body: Prepare, db: DB, user=Depends(get_current_user)
):
    return {
        "data": ads.prepare(
            db,
            user.id,
            request_id,
            expected=body.expected_revision,
            public_message=body.public_message,
            video_file_id=body.video_file_id,
            captions_file_id=body.captions_file_id,
        )
    }


@admin.post("/requests/{request_id}/suspend")
def suspend(
    request_id: uuid.UUID, body: Suspend, db: DB, user=Depends(get_current_user)
):
    return {
        "data": ads.suspend(
            db, user.id, request_id, body.expected_revision, body.reason
        )
    }


@admin.patch("/placements/{placement_number}")
def change_placement(
    placement_number: int,
    body: PlacementChange,
    db: DB,
    user=Depends(get_current_user),
):
    changes = body.model_dump(exclude_unset=True)
    return {"data": ads.update_placement(db, user.id, placement_number, changes)}


@admin.get("/files/{file_id}")
def any_file(file_id: uuid.UUID, db: DB, response: Response):
    _private(response)
    return {"data": ads.file_url(db, file_id, None)}


@admin.get("/settings")
def open_settings(response: Response):
    _private(response)
    return {"data": settings_payload()}


@admin.get("/own-videos")
def held_videos(db: DB, response: Response):
    _private(response)
    return {"data": owners.held_videos(db)}


@admin.post("/own-videos/{kind}/{profile_id}/review")
def review_own_video(kind: Kind, profile_id: str, body: VideoReview, db: DB):
    return {
        "data": owners.review_video(
            db, kind, profile_id, body.action, body.note, body.expected_version
        )
    }


# --- alethical.com: public placements ----------------------------------------------

_count_limit = Depends(
    rate_limit("policy_ad_count_limiter", "policy-ad-count", trusted_client_ip)
)


# --- Staff post a legislator's own words, by hand ---------------------------------
# Legislator profile claims are not built (issue 2618). Staff confirm each request
# with the legislator through the official email the Legislature lists, then post
# the legislator's words exactly as written. Legislator profiles only; the private
# correspondence is never stored here. A video still waits for the held-video review.

LEGISLATOR = "/legislators/{legislator_id}"


@admin.get(f"{LEGISLATOR}/content")
def legislator_content(
    legislator_id: str, db: DB, response: Response, user=Depends(get_current_user)
):
    _private(response)
    return {
        "data": owners.owner_content(db, user, "legislator", legislator_id, admin=True)
    }


@admin.post(f"{LEGISLATOR}/positions", status_code=201)
def legislator_add_position(
    legislator_id: str, body: PositionBody, db: DB, user=Depends(get_current_user)
):
    return {
        "data": owners.add_position(
            db, user, "legislator", legislator_id, body.model_dump(), admin=True
        )
    }


@admin.put(f"{LEGISLATOR}/positions/{{position_id}}")
def legislator_edit_position(
    legislator_id: str,
    position_id: uuid.UUID,
    body: PositionEdit,
    db: DB,
    user=Depends(get_current_user),
):
    return {
        "data": owners.edit_position(
            db,
            user,
            "legislator",
            legislator_id,
            position_id,
            body.model_dump(),
            admin=True,
        )
    }


@admin.delete(f"{LEGISLATOR}/positions/{{position_id}}")
def legislator_remove_position(
    legislator_id: str,
    position_id: uuid.UUID,
    body: Expected,
    db: DB,
    user=Depends(get_current_user),
):
    return {
        "data": owners.remove_position(
            db,
            user,
            "legislator",
            legislator_id,
            position_id,
            body.expected_version,
            admin=True,
        )
    }


async def _staff_upload(request: Request, db: Session, legislator_id: str, part):
    await run_in_threadpool(ads.resolve_profile, db, "legislator", legislator_id)
    db.rollback()
    return await receive(request, part, request.query_params.get("filename"))


@admin.put(f"{LEGISLATOR}/video")
async def legislator_put_video(
    legislator_id: str, request: Request, db: DB, user=Depends(get_current_user)
):
    received = await _staff_upload(request, db, legislator_id, "video")
    return {
        "data": await run_in_threadpool(
            partial(owners.put_video, admin=True),
            db,
            user,
            "legislator",
            legislator_id,
            received,
        )
    }


@admin.put(f"{LEGISLATOR}/video/captions")
async def legislator_put_captions(
    legislator_id: str, request: Request, db: DB, user=Depends(get_current_user)
):
    received = await _staff_upload(request, db, legislator_id, "captions")
    return {
        "data": await run_in_threadpool(
            partial(owners.put_captions, admin=True),
            db,
            user,
            "legislator",
            legislator_id,
            received,
        )
    }


@admin.put(f"{LEGISLATOR}/video/transcript")
def legislator_put_transcript(
    legislator_id: str, body: Transcript, db: DB, user=Depends(get_current_user)
):
    return {
        "data": owners.put_transcript(
            db,
            user,
            "legislator",
            legislator_id,
            body.text,
            body.expected_version,
            admin=True,
        )
    }


@admin.delete(f"{LEGISLATOR}/video")
def legislator_remove_video(
    legislator_id: str, body: Expected, db: DB, user=Depends(get_current_user)
):
    return {
        "data": owners.remove_video(
            db, user, "legislator", legislator_id, body.expected_version, admin=True
        )
    }


@public.get("/bills/{bill_key}/policy-ads")
def bill_ads(bill_key: str, db: DB, response: Response):
    # A fresh order on every read keeps the rotation equal; never cache it.
    response.headers["Cache-Control"] = "no-store"
    return {"data": ads.bill_placements(db, bill_key)}


@public.get("/profiles/{kind}/{profile_id}/policy-ads")
def profile_ads(kind: Kind, profile_id: str, db: DB, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return {"data": ads.profile_placements(db, kind, profile_id)}


@public.get("/placements/{placement_number}")
def placement(placement_number: int, db: DB, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return {"data": ads.placement_record(db, placement_number)}


@public.get("/placements/{placement_number}/{part}")
def placement_video(placement_number: int, part: Literal["video", "captions"], db: DB):
    return RedirectResponse(
        ads.placement_video_url(db, placement_number, part),
        status_code=302,
        headers={"Cache-Control": "no-store"},
    )


@public.post(
    "/placements/{placement_number}/counts",
    status_code=204,
    dependencies=[_count_limit],
)
def count(placement_number: int, body: CountBody, db: DB):
    ads.count(db, placement_number, body.kind)


@public.get("/profiles/{kind}/{profile_id}/own-content")
def own_content(kind: Kind, profile_id: str, db: DB, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return {"data": owners.public_content(db, kind, profile_id)}


@public.get("/profiles/{kind}/{profile_id}/own-video/{part}")
def own_video(kind: Kind, profile_id: str, part: Literal["media", "captions"], db: DB):
    return RedirectResponse(
        owners.media_url(db, kind, profile_id, captions=part == "captions"),
        status_code=302,
        headers={"Cache-Control": "no-store"},
    )


# --- alethical.com: the claimed profile owner's own words --------------------------


@owner.get("/{kind}/{profile_id}")
def my_profile_content(
    kind: Kind,
    profile_id: str,
    db: DB,
    response: Response,
    user=Depends(get_current_user),
):
    _private(response)
    return {"data": owners.owner_content(db, user, kind, profile_id)}


@owner.post("/{kind}/{profile_id}/positions", status_code=201)
def add_position(
    kind: Kind,
    profile_id: str,
    body: PositionBody,
    db: DB,
    user=Depends(get_current_user),
):
    return {"data": owners.add_position(db, user, kind, profile_id, body.model_dump())}


@owner.put("/{kind}/{profile_id}/positions/{position_id}")
def edit_position(
    kind: Kind,
    profile_id: str,
    position_id: uuid.UUID,
    body: PositionEdit,
    db: DB,
    user=Depends(get_current_user),
):
    return {
        "data": owners.edit_position(
            db, user, kind, profile_id, position_id, body.model_dump()
        )
    }


@owner.delete("/{kind}/{profile_id}/positions/{position_id}")
def remove_position(
    kind: Kind,
    profile_id: str,
    position_id: uuid.UUID,
    body: Expected,
    db: DB,
    user=Depends(get_current_user),
):
    return {
        "data": owners.remove_position(
            db, user, kind, profile_id, position_id, body.expected_version
        )
    }


async def _upload(
    request: Request, db: Session, user, kind: str, profile_id: str, part
):
    # Check ownership before accepting a large body, then free the connection.
    await run_in_threadpool(owners.owned_profile, db, user, kind, profile_id)
    db.rollback()
    return await receive(request, part, request.query_params.get("filename"))


@owner.put("/{kind}/{profile_id}/video")
async def put_video(
    kind: Kind,
    profile_id: str,
    request: Request,
    db: DB,
    user=Depends(get_current_user),
):
    owners.legislator_only(kind)
    received = await _upload(request, db, user, kind, profile_id, "video")
    return {
        "data": await run_in_threadpool(
            owners.put_video, db, user, kind, profile_id, received
        )
    }


@owner.put("/{kind}/{profile_id}/video/captions")
async def put_captions(
    kind: Kind,
    profile_id: str,
    request: Request,
    db: DB,
    user=Depends(get_current_user),
):
    owners.legislator_only(kind)
    received = await _upload(request, db, user, kind, profile_id, "captions")
    return {
        "data": await run_in_threadpool(
            owners.put_captions, db, user, kind, profile_id, received
        )
    }


@owner.put("/{kind}/{profile_id}/video/transcript")
def put_transcript(
    kind: Kind,
    profile_id: str,
    body: Transcript,
    db: DB,
    user=Depends(get_current_user),
):
    return {
        "data": owners.put_transcript(
            db, user, kind, profile_id, body.text, body.expected_version
        )
    }


@owner.delete("/{kind}/{profile_id}/video")
def remove_video(
    kind: Kind, profile_id: str, body: Expected, db: DB, user=Depends(get_current_user)
):
    return {
        "data": owners.remove_video(db, user, kind, profile_id, body.expected_version)
    }
