"""Policy ad requests, their review, public placements and profile owners' own words.

Design: ``docs/architecture/policy-ads-system-design.md``. Paid content lives only in
these tables, so no bill summary, search index, share preview or Ask path can read it.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Optional

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from alethical.db.models import Base

REQUEST_TYPES = ("bill_video", "profile_video", "bill_written", "print")
REQUEST_STATUSES = (
    "in_review",
    "changes_requested",
    "approved",
    "declined",
    "suspended",
)
SPONSOR_TYPES = (
    "individual",
    "company",
    "committee",
    "party",
    "pac",
    "legislator_committee",
)
PROFILE_KINDS = ("legislator", "candidate")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class PolicyAdFile(Base):
    """A file a customer uploaded. Bytes live in a private bucket, never in Postgres."""

    __tablename__ = "policy_ad_file"
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    owner_subject: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    filename: Mapped[str] = mapped_column(String(200), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    object_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    __table_args__ = (
        CheckConstraint("kind IN ('supporting', 'video', 'captions')", name="kind"),
        # Private customer files in their own bucket, never the public source
        # archive; each upload is read back against its SHA-256 before this row is
        # written. No second copy is kept yet (policy-ads-system-design.md §6).
        {"info": {"object_store": "private_policy_ads"}},
    )


class PolicyAdRequest(Base):
    """1 customer's request. Its content lives in immutable revisions."""

    __tablename__ = "policy_ad_request"
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    owner_subject: Mapped[str] = mapped_column(Text, nullable=False)
    request_type: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    approved_revision_number: Mapped[Optional[int]] = mapped_column(Integer)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    __table_args__ = (
        CheckConstraint(_in("request_type", REQUEST_TYPES), name="request_type"),
        CheckConstraint(_in("status", REQUEST_STATUSES), name="status"),
        Index("ix_policy_ad_request_owner", "owner_subject", "submitted_at"),
        Index("ix_policy_ad_request_queue", "status", "submitted_at"),
    )


class PolicyAdRevision(Base):
    """1 submitted version of a request. An approval names exactly 1 of these."""

    __tablename__ = "policy_ad_revision"
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("policy_ad_request.id", ondelete="CASCADE"), nullable=False
    )
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    # The cited bill, version and section, all checked against our records. A
    # re-import may drop a section or version row; the link then clears and the
    # text fields below still say what was cited.
    bill_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("bill.id"))
    bill_version_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("bill_version.id", ondelete="SET NULL")
    )
    bill_version_section_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("bill_version_section.id", ondelete="SET NULL")
    )
    jurisdiction: Mapped[Optional[str]] = mapped_column(String(200))
    session_name: Mapped[Optional[str]] = mapped_column(String(200))
    bill_key: Mapped[Optional[str]] = mapped_column(String(100))
    version_code: Mapped[Optional[str]] = mapped_column(String(50))
    section_label: Mapped[Optional[str]] = mapped_column(String(100))
    source_url: Mapped[Optional[str]] = mapped_column(Text)
    position: Mapped[Optional[str]] = mapped_column(String(8))
    profile_kind: Mapped[Optional[str]] = mapped_column(String(16))
    profile_id: Mapped[Optional[str]] = mapped_column(String(64))
    message: Mapped[str] = mapped_column(Text, nullable=False)
    print_format: Mapped[Optional[str]] = mapped_column(Text)
    # Null on a written position, which is free and names its author instead.
    payer_name: Mapped[str | None] = mapped_column(String(300))
    sponsor_type: Mapped[str | None] = mapped_column(String(24))
    # Private: reviewers only, never public, never on a placement.
    review_contact_name: Mapped[str] = mapped_column(String(200), nullable=False)
    review_contact_email: Mapped[str] = mapped_column(String(320), nullable=False)
    review_contact_phone: Mapped[Optional[str]] = mapped_column(String(40))
    supporting_file_ids: Mapped[list] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    video_file_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("policy_ad_file.id")
    )
    # Private like the review contact: another way to reach the customer.
    review_contact_other: Mapped[Optional[str]] = mapped_column(Text)
    # A written position's byline: "By {name}, {organization}".
    author_name: Mapped[Optional[str]] = mapped_column(String(200))
    author_organization: Mapped[Optional[str]] = mapped_column(String(300))
    # Set only by an Alethical admin for a video ad: the final public wording, the
    # prepared video (video_file_id) and its caption file. The customer's own
    # message stays as they wrote it and is never published for a video ad.
    public_message: Mapped[Optional[str]] = mapped_column(Text)
    captions_file_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("policy_ad_file.id")
    )
    prepared_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    __table_args__ = (
        UniqueConstraint("request_id", "revision_number"),
        CheckConstraint(
            "position IS NULL OR position IN ('support', 'oppose')", name="position"
        ),
        CheckConstraint(_in("sponsor_type", SPONSOR_TYPES), name="sponsor_type"),
        CheckConstraint(
            "profile_kind IS NULL OR profile_kind IN ('legislator', 'candidate')",
            name="profile_kind",
        ),
    )


class PolicyAdEvent(Base):
    """The review history a customer and every admin read; append-only."""

    __tablename__ = "policy_ad_event"
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("policy_ad_request.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    # Shown to the customer: a changes-requested note or a decline reason.
    customer_note: Mapped[Optional[str]] = mapped_column(Text)
    # Recorded for admins: a suspension reason. Customers see it only by setting.
    private_note: Mapped[Optional[str]] = mapped_column(Text)
    actor_account_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("user_account.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    __table_args__ = (
        CheckConstraint(
            "kind IN ('submitted', 'resubmitted', 'approved', 'changes_requested', "
            "'declined', 'suspended', 'placement_updated', 'prepared')",
            name="kind",
        ),
    )


class PolicyAdPlacement(Base):
    """The dated public record of 1 approved revision; it outlives the player."""

    __tablename__ = "policy_ad_placement"
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    placement_number: Mapped[int] = mapped_column(
        Integer, Identity(start=1001), nullable=False, unique=True
    )
    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("policy_ad_request.id", ondelete="CASCADE"), nullable=False
    )
    revision_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("policy_ad_revision.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    runs_from: Mapped[Optional[date]] = mapped_column(Date)
    runs_until: Mapped[Optional[date]] = mapped_column(Date)
    amount_paid_cents: Mapped[Optional[int]] = mapped_column(BigInteger)
    suspended_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    withdrawn_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    __table_args__ = (
        CheckConstraint(
            "runs_until IS NULL OR runs_from IS NULL OR runs_until >= runs_from",
            name="run_dates",
        ),
        CheckConstraint(
            "amount_paid_cents IS NULL OR amount_paid_cents >= 0", name="amount"
        ),
    )


class PolicyAdDailyCount(Base):
    """Times shown and opened per placement per Minnesota day."""

    __tablename__ = "policy_ad_daily_count"
    placement_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("policy_ad_placement.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    shown: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    opened: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)


class ProfilePosition(Base):
    """A claimed profile owner's own position on an issue, kept apart from the record."""

    __tablename__ = "profile_position"
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    profile_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    profile_id: Mapped[str] = mapped_column(String(64), nullable=False)
    author_account_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("user_account.id", ondelete="SET NULL")
    )
    issue: Mapped[str] = mapped_column(String(80), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    bill_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("bill.id"))
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    edited_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __table_args__ = (
        CheckConstraint(_in("profile_kind", PROFILE_KINDS), name="profile_kind"),
        CheckConstraint("length(body) <= 2000", name="body_length"),
        Index("ix_profile_position_profile", "profile_kind", "profile_id"),
    )


class ProfileOwnVideo(Base):
    """A legislator's 1 free own video. Never an ad request and never paid."""

    __tablename__ = "profile_own_video"
    profile_kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    profile_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    author_account_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("user_account.id", ondelete="SET NULL")
    )
    filename: Mapped[str] = mapped_column(String(200), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    object_key: Mapped[str] = mapped_column(Text, nullable=False)
    caption_object_key: Mapped[Optional[str]] = mapped_column(Text)
    transcript: Mapped[Optional[str]] = mapped_column(Text)
    # held until an admin approves (the default), approved, or declined.
    review_status: Mapped[str] = mapped_column(String(16), nullable=False)
    review_note: Mapped[Optional[str]] = mapped_column(Text)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    posted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __table_args__ = (
        CheckConstraint(_in("profile_kind", PROFILE_KINDS), name="profile_kind"),
        CheckConstraint(
            "review_status IN ('held', 'approved', 'declined')", name="review_status"
        ),
        CheckConstraint(
            "transcript IS NULL OR length(transcript) <= 20000", name="transcript"
        ),
        # Same private bucket and read-back check as PolicyAdFile.
        {"info": {"object_store": "private_policy_ads"}},
    )
