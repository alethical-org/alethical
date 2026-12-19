"""SQLAlchemy models and query helpers for Alethical."""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal
from collections.abc import Sequence
from typing import Any, Optional

from sqlalchemy import (
    and_,
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    Enum as SQLEnum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    case,
    exists,
    func,
    literal_column,
    or_,
    select,
    text,
)
from sqlalchemy import Sequence as SQLSequence
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    joinedload,
    mapped_column,
    relationship,
    selectinload,
)
from sqlalchemy.types import TypeDecorator

try:
    from pgvector.sqlalchemy import Vector
except Exception:  # noqa: BLE001

    class Vector(TypeDecorator):  # type: ignore[no-redef]
        impl = JSONB
        cache_ok = True


naming_convention = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=naming_convention)


class AccountSignupOrigin(Base):
    """Signup evidence written only when a shared auth account is created."""

    __tablename__ = "account_signup_origin"
    __table_args__ = (
        CheckConstraint(
            "platform IN ('alethical.com', 'alethical.ai')", name="platform"
        ),
        CheckConstraint("method IN ('email', 'google')", name="method"),
    )

    subject: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    platform: Mapped[str | None] = mapped_column(Text)
    method: Mapped[str | None] = mapped_column(Text)
    creation_transaction: Mapped[int | None] = mapped_column(BigInteger)


class SourceRequestLimit(Base):
    """Shared request reservations and source-requested cooldowns."""

    __tablename__ = "source_request_limits"
    host: Mapped[str] = mapped_column(Text, primary_key=True)
    next_request_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    blocked_until: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class SourceRefreshState(Base):
    """One durable deadline per named source job, not a public source-copy date."""

    __tablename__ = "source_refresh_state"
    name: Mapped[str] = mapped_column(Text, primary_key=True)
    next_due_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    last_started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    last_finished_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    last_succeeded_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    last_dispatched_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    progress: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default="{}")
    finding: Mapped[Optional[dict]] = mapped_column(JSONB)
    last_status: Mapped[Optional[str]] = mapped_column(Text)
    failures: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    token: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    lease_expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )


class SourceRefreshAttempt(Base):
    """Bounded operational evidence; never source bodies or visitor details."""

    __tablename__ = "source_refresh_attempt"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(Text, nullable=False)
    exit_code: Mapped[Optional[int]] = mapped_column(Integer)
    finding: Mapped[Optional[dict]] = mapped_column(JSONB)


class FinanceResearchAccount(Base):
    """Retired shared research accounts retained for revocation history."""

    __tablename__ = "finance_research_account"
    __table_args__ = (
        CheckConstraint(
            "email = lower(btrim(email)) AND email LIKE '_%@_%'",
            name="email_normalized",
        ),
    )
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    password_changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class FinanceResearchSession(Base):
    """Historical session digests for the retired shared research accounts."""

    __tablename__ = "finance_research_session"
    token_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("finance_research_account.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class FinanceAccessEntry(Base):
    """Historical beta listing and explicit editor permission by Supabase account ID."""

    __tablename__ = "finance_access_entry"
    __table_args__ = (
        CheckConstraint(
            "email = lower(btrim(email)) AND email LIKE '_%@_%'",
            name="email_normalized",
        ),
        CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= granted_at",
            name="revoked_after_granted",
        ),
    )
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    editor_subject: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), unique=True
    )
    is_alethical_team: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


# A printed name is confirmed record by record; a registration number, a principal
# id or a held record's id is an identifier, confirmed whole and for all time.
IDENTITY_PRINTED_NAME_KINDS = (
    "donor_name",
    "employer_name",
    "payee_name",
    "independent_payee_name",
)
IDENTITY_IDENTIFIER_KINDS = (
    "committee",
    "lobbyist",
    "principal",
    "legislator",
    "public_person",
)
IDENTITY_RECORD_KINDS = IDENTITY_PRINTED_NAME_KINDS + IDENTITY_IDENTIFIER_KINDS
IDENTITY_EVIDENCE_SOURCES = (
    "cf_contribution_row",
    "cf_expenditure_row",
    "cf_independent_expenditure_row",
    "cf_filer",
    "lobbyist_row",
    "lobbying_expenditure_row",
    "official_page",
)


def _sql_list(values: tuple[str, ...]) -> str:
    return ",".join(f"'{value}'" for value in values)


class FinanceSignInCode(Base):
    """1 emailed Alethical.AI sign-in code, kept only as a salted hash.

    Sent only to an active access-list address; it expires and works once
    (docs/architecture/alethical-ai-architecture.md §3). It is proved only
    with a challenge bound to it (FinanceSignInChallenge).
    """

    __tablename__ = "finance_sign_in_code"
    __table_args__ = (
        CheckConstraint(
            "email = lower(btrim(email)) AND email LIKE '_%@_%'",
            name="email_normalized",
        ),
        CheckConstraint("expires_at > created_at", name="expires_after_created"),
        Index("ix_finance_sign_in_code_email_created", "email", "created_at"),
    )
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(Text, nullable=False)
    code_hash: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class FinanceSignInChallenge(Base):
    """1 code request's challenge, kept only as a SHA-256, bound to the code it proves.

    Each challenge has its own count of wrong tries, so tries made with one
    request's challenge never use up another's.
    """

    __tablename__ = "finance_sign_in_challenge"
    __table_args__ = (CheckConstraint("wrong_tries >= 0", name="wrong_tries_counted"),)
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    code_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("finance_sign_in_code.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    challenge_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    wrong_tries: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


# Each identity kind numbers its references from its own sequence (ORG-, PER-).
IDENTITY_REFERENCE_SEQUENCES = {
    "organization": (
        "ORG",
        SQLSequence("identity_organization_reference_seq", metadata=Base.metadata),
    ),
    "person": (
        "PER",
        SQLSequence("identity_person_reference_seq", metadata=Base.metadata),
    ),
}


class IdentityEntity(Base):
    """A person or organization Alethical.AI has confirmed across records.

    It ties records together only through ``IdentityConfirmation`` rows that name
    their evidence. ``merged`` keeps the id and its confirmations, redirecting to
    ``merged_into_id``; ``split`` keeps it as a list of what replaced it (Alethical.AI
    decisions D23, D24). ``made_by_alethical_team`` decides only what alethical.com
    may print.
    """

    __tablename__ = "identity_entity"
    __table_args__ = (
        CheckConstraint("kind IN ('person','organization')", name="entity_kind"),
        CheckConstraint("status IN ('active','merged','split')", name="entity_status"),
        CheckConstraint(
            "(status = 'merged') = (merged_into_id IS NOT NULL)", name="entity_merge"
        ),
        CheckConstraint("merged_into_id <> id", name="entity_not_self"),
        CheckConstraint("length(btrim(name)) > 0", name="entity_name"),
        CheckConstraint(
            "(kind = 'organization' AND reference ~ '^ORG-[0-9]{4,}$')"
            " OR (kind = 'person' AND reference ~ '^PER-[0-9]{4,}$')",
            name="entity_reference",
        ),
    )
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    # The short label people use for an identity: ORG-0042 for an organization,
    # PER-0042 for a person, numbered in creation order by kind from its own
    # sequence (IDENTITY_REFERENCE_SEQUENCES). Assigned when the identity is made
    # and never reused; a split's parts each get a new one.
    reference: Mapped[Optional[str]] = mapped_column(Text, unique=True)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default="active", default="active"
    )
    # Indexed: every read and split looks up what was merged into an identity.
    merged_into_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("identity_entity.id"), index=True
    )
    made_by_alethical_team: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class IdentityConfirmation(Base):
    """1 decision that a record belongs to an identity, with its evidence.

    Append-only: the 1 change ever made is its withdrawal, which sets ``active``
    false with a date and reason. ``record_key`` is the name exactly as printed,
    or the registration number, principal id or held id. A printed name's
    confirmation covers only the records it lists in ``IdentityConfirmedRecord``;
    an identifier's covers the identifier, and at most 1 is active per identifier.
    ``basis`` and ``withdrawal_reason`` are readable by every Alethical.AI account.
    """

    __tablename__ = "identity_confirmation"
    __table_args__ = (
        CheckConstraint(
            f"record_kind IN ({_sql_list(IDENTITY_RECORD_KINDS)})",
            name="confirmation_record_kind",
        ),
        CheckConstraint(
            f"evidence_source IN ({_sql_list(IDENTITY_EVIDENCE_SOURCES)})",
            name="confirmation_evidence_source",
        ),
        CheckConstraint("active = (withdrawn_at IS NULL)", name="confirmation_active"),
        CheckConstraint(
            "(withdrawn_at IS NULL) = (withdrawal_reason IS NULL)",
            name="confirmation_withdrawal",
        ),
        CheckConstraint(
            "(evidence_source = 'official_page') = (evidence_url IS NOT NULL)",
            name="confirmation_evidence_url",
        ),
        CheckConstraint("replaces_id <> id", name="confirmation_not_self"),
        # The target of each confirmed record's foreign key, so a record is active
        # exactly when its confirmation is.
        UniqueConstraint("id", "record_kind", "active"),
        Index(
            "uq_identity_confirmation_identifier",
            "record_kind",
            "record_key",
            unique=True,
            postgresql_where=text(
                f"active AND record_kind IN ({_sql_list(IDENTITY_IDENTIFIER_KINDS)})"
            ),
        ),
        Index(
            "uq_identity_confirmation_replaces",
            "replaces_id",
            unique=True,
            postgresql_where=text("replaces_id IS NOT NULL"),
        ),
        Index("ix_identity_confirmation_record", "record_kind", "record_key"),
    )
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("identity_entity.id"), nullable=False, index=True
    )
    record_kind: Mapped[str] = mapped_column(Text, nullable=False)
    record_key: Mapped[str] = mapped_column(Text, nullable=False)
    relation: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_source: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_snapshot_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True)
    )
    evidence_locator: Mapped[Optional[str]] = mapped_column(Text)
    evidence_url: Mapped[Optional[str]] = mapped_column(Text)
    evidence_quote: Mapped[str] = mapped_column(Text, nullable=False)
    basis: Mapped[str] = mapped_column(Text, nullable=False)
    # Where the reviewer found the evidence, in their own words, kept apart from the
    # basis. Optional, and read by every Alethical.AI account like the basis.
    source: Mapped[Optional[str]] = mapped_column(Text)
    replaces_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("identity_confirmation.id")
    )
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true"), default=True
    )
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    withdrawn_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    withdrawal_reason: Mapped[Optional[str]] = mapped_column(Text)
    withdrawal_source: Mapped[Optional[str]] = mapped_column(Text)
    made_by_alethical_team: Mapped[bool] = mapped_column(Boolean, nullable=False)


class IdentityConfirmedRecord(Base):
    """1 record a printed name's confirmation covers, by its content fingerprint.

    The fingerprint hashes the record's printed fields (``fields`` keeps them), so
    it matches the same record in every later copy of the Board's file and every
    identical repeat of it, and never a different record. At most 1 active
    confirmation holds a fingerprint; ``active`` follows the confirmation's through
    the foreign key.
    """

    __tablename__ = "identity_confirmed_record"
    __table_args__ = (
        ForeignKeyConstraint(
            ["confirmation_id", "record_kind", "active"],
            [
                "identity_confirmation.id",
                "identity_confirmation.record_kind",
                "identity_confirmation.active",
            ],
            onupdate="CASCADE",
            name="fk_identity_confirmed_record_confirmation",
        ),
        CheckConstraint(
            f"record_kind IN ({_sql_list(IDENTITY_PRINTED_NAME_KINDS)})",
            name="record_printed_name",
        ),
        CheckConstraint("fingerprint ~ '^[0-9a-f]{64}$'", name="record_fingerprint"),
        Index(
            "uq_identity_confirmed_record_active",
            "fingerprint",
            unique=True,
            postgresql_where=text("active"),
        ),
    )
    confirmation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True
    )
    fingerprint: Mapped[str] = mapped_column(Text, primary_key=True)
    record_kind: Mapped[str] = mapped_column(Text, nullable=False)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true"), default=True
    )
    fields: Mapped[dict] = mapped_column(JSONB, nullable=False)


class IdentityEvent(Base):
    """Append-only history of an identity: created, confirmed, withdrawn, merged, split."""

    __tablename__ = "identity_event"
    __table_args__ = (
        CheckConstraint(
            "action IN ('created','confirmed','withdrawn','merged','split')",
            name="event_action",
        ),
    )
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("identity_entity.id"), nullable=False, index=True
    )
    action: Mapped[str] = mapped_column(Text, nullable=False)
    detail: Mapped[dict] = mapped_column(JSONB, nullable=False)
    made_by_alethical_team: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class UUIDPrimaryKeyMixin:
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )


class ChamberType(enum.Enum):
    house = "house"
    senate = "senate"
    joint = "joint"


class SessionType(enum.Enum):
    regular = "regular"
    special = "special"


class SponsorshipRole(enum.Enum):
    chief_author = "chief_author"
    co_author = "co_author"
    sponsor = "sponsor"


class VoteValue(enum.Enum):
    yes = "yes"
    no = "no"
    absent = "absent"
    excused = "excused"
    present = "present"
    abstain = "abstain"


class IngestionStatus(enum.Enum):
    queued = "queued"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"
    cancelled = "cancelled"


class ArtifactType(enum.Enum):
    xml = "xml"
    html = "html"
    pdf = "pdf"
    json = "json"
    image = "image"
    other = "other"


class EnrichmentType(enum.Enum):
    bill_summary = "bill_summary"
    talking_points = "talking_points"
    benefits_concerns = "benefits_concerns"
    topic_classification = "topic_classification"
    stakeholder_extraction = "stakeholder_extraction"


class BillSummaryRequestStatus(enum.Enum):
    waiting_for_search = "waiting_for_search"
    ready = "ready"
    processing = "processing"
    completed = "completed"
    failed = "failed"
    ambiguous = "ambiguous"
    superseded = "superseded"


class ChatRole(enum.Enum):
    system = "system"
    user = "user"
    assistant = "assistant"
    tool = "tool"


class NotificationChannel(enum.Enum):
    email = "email"
    push = "push"


class NotificationFrequency(enum.Enum):
    realtime = "realtime"
    daily_digest = "daily_digest"
    weekly_digest = "weekly_digest"
    disabled = "disabled"


class Jurisdiction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "jurisdiction"

    slug: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    country_code: Mapped[str] = mapped_column(String(2), nullable=False, default="US")
    subdivision_code: Mapped[Optional[str]] = mapped_column(String(10))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    chambers: Mapped[list["Chamber"]] = relationship(back_populates="jurisdiction")
    sessions: Mapped[list["LegislativeSession"]] = relationship(
        back_populates="jurisdiction"
    )
    districts: Mapped[list["District"]] = relationship(back_populates="jurisdiction")
    legislators: Mapped[list["Legislator"]] = relationship(
        back_populates="jurisdiction"
    )


class Chamber(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "chamber"

    jurisdiction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("jurisdiction.id"), nullable=False
    )
    chamber_type: Mapped[ChamberType] = mapped_column(
        SQLEnum(ChamberType, name="chamber_type"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    short_name: Mapped[str] = mapped_column(String(20), nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    jurisdiction: Mapped["Jurisdiction"] = relationship(back_populates="chambers")
    districts: Mapped[list["District"]] = relationship(back_populates="chamber")
    service_periods: Mapped[list["LegislatorServicePeriod"]] = relationship(
        back_populates="chamber"
    )
    committees: Mapped[list["Committee"]] = relationship(back_populates="chamber")
    bills: Mapped[list["Bill"]] = relationship(back_populates="chamber")

    __table_args__ = (
        UniqueConstraint("jurisdiction_id", "slug"),
        UniqueConstraint("jurisdiction_id", "chamber_type"),
    )


class LegislativeSession(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "legislative_session"

    jurisdiction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("jurisdiction.id"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(50), nullable=False)
    session_number: Mapped[int] = mapped_column(Integer, nullable=False)
    session_type: Mapped[SessionType] = mapped_column(
        SQLEnum(SessionType, name="session_type"), nullable=False
    )
    year_start: Mapped[int] = mapped_column(Integer, nullable=False)
    year_end: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    start_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    end_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    is_current: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    jurisdiction: Mapped["Jurisdiction"] = relationship(back_populates="sessions")
    service_periods: Mapped[list["LegislatorServicePeriod"]] = relationship(
        back_populates="session"
    )
    committees: Mapped[list["Committee"]] = relationship(back_populates="session")
    bills: Mapped[list["Bill"]] = relationship(back_populates="session")

    __table_args__ = (
        UniqueConstraint("jurisdiction_id", "slug"),
        UniqueConstraint(
            "jurisdiction_id", "session_number", "year_start", "session_type"
        ),
    )


class District(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "district"

    jurisdiction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("jurisdiction.id"), nullable=False
    )
    chamber_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chamber.id"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    gis_identifier: Mapped[Optional[str]] = mapped_column(String(100))
    # valid_from/valid_to are intentionally unpopulated (#343): no official
    # source supplies redistricting validity dates and nothing reads them. Kept
    # nullable for a future redistricting-history model; do not backfill session
    # or ingest dates here, which are not district validity dates.
    valid_from: Mapped[Optional[date]] = mapped_column(Date)
    valid_to: Mapped[Optional[date]] = mapped_column(Date)

    jurisdiction: Mapped["Jurisdiction"] = relationship(back_populates="districts")
    chamber: Mapped["Chamber"] = relationship(back_populates="districts")
    service_periods: Mapped[list["LegislatorServicePeriod"]] = relationship(
        back_populates="district"
    )

    __table_args__ = (UniqueConstraint("jurisdiction_id", "chamber_id", "code"),)


class Legislator(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "legislator"

    jurisdiction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("jurisdiction.id"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(120), nullable=False)
    external_key: Mapped[Optional[str]] = mapped_column(String(100))
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    sort_name: Mapped[str] = mapped_column(String(200), nullable=False)
    first_name: Mapped[Optional[str]] = mapped_column(String(100))
    last_name: Mapped[Optional[str]] = mapped_column(String(100))
    preferred_name: Mapped[Optional[str]] = mapped_column(String(100))
    biography: Mapped[Optional[str]] = mapped_column(Text)

    jurisdiction: Mapped["Jurisdiction"] = relationship(back_populates="legislators")
    service_periods: Mapped[list["LegislatorServicePeriod"]] = relationship(
        back_populates="legislator"
    )
    election_history: Mapped[list["LegislatorElectionHistory"]] = relationship(
        back_populates="legislator",
        order_by="LegislatorElectionHistory.period_sequence",
    )
    committee_memberships: Mapped[list["CommitteeMembership"]] = relationship(
        back_populates="legislator"
    )
    sponsorships: Mapped[list["Sponsorship"]] = relationship(
        back_populates="legislator"
    )
    vote_records: Mapped[list["VoteRecord"]] = relationship(back_populates="legislator")
    stats: Mapped[list["LegislatorStats"]] = relationship(back_populates="legislator")

    __table_args__ = (
        UniqueConstraint("jurisdiction_id", "slug"),
        UniqueConstraint("jurisdiction_id", "external_key"),
    )


class LegislatorServicePeriod(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "legislator_service_period"

    legislator_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legislator.id"), nullable=False
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legislative_session.id"), nullable=False
    )
    chamber_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chamber.id"), nullable=False
    )
    district_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("district.id"), nullable=False
    )
    period_sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    party: Mapped[Optional[str]] = mapped_column(String(50))
    caucus_name: Mapped[Optional[str]] = mapped_column(String(100))
    title: Mapped[Optional[str]] = mapped_column(String(100))
    email: Mapped[Optional[str]] = mapped_column(String(255))
    phone: Mapped[Optional[str]] = mapped_column(String(50))
    photo_url: Mapped[Optional[str]] = mapped_column(Text)
    profile_url: Mapped[Optional[str]] = mapped_column(Text)
    office_address: Mapped[Optional[str]] = mapped_column(Text)
    elected: Mapped[Optional[str]] = mapped_column(Text)
    # Text, not a short varchar: some members carry an annotation, e.g.
    # "3rd (non-consecutive)", which overflows a tight width.
    term: Mapped[Optional[str]] = mapped_column(Text)
    # The member's current city of residence ("Bloomington"), ingested from the
    # official LRL legislator record (#551). Powers the Bill Profile author card's
    # "{City} (SD 51)" line; stays null when the source states no residence.
    represented_city: Mapped[Optional[str]] = mapped_column(String(120))
    # The roster/profile source carries no per-member service dates (#343), and a
    # period's session start/end must never be copied here as person-level dates
    # (members join and leave mid-session). start_date stays unpopulated; tenure
    # is served from the election-history table (#486). end_date holds only the
    # "Term of Office" end the Legislative Reference Library record states for a
    # period that is no longer current and has already ended
    # (alethical/pipeline/legislator_service_end.py), with that record's address
    # in end_date_source_url. Never derive it from an election or roster absence.
    start_date: Mapped[Optional[date]] = mapped_column(Date)
    end_date: Mapped[Optional[date]] = mapped_column(Date)
    end_date_source_url: Mapped[Optional[str]] = mapped_column(Text)
    is_current: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    legislator: Mapped["Legislator"] = relationship(back_populates="service_periods")
    session: Mapped["LegislativeSession"] = relationship(
        back_populates="service_periods"
    )
    chamber: Mapped["Chamber"] = relationship(back_populates="service_periods")
    district: Mapped["District"] = relationship(back_populates="service_periods")

    __table_args__ = (
        UniqueConstraint("legislator_id", "session_id", "period_sequence"),
        # At most one CURRENT period per member per session (#928). The code has
        # always assumed this -- upsert_service_period looks a row up by
        # (legislator_id, session_id, is_current) and inserts when it finds none
        # -- but nothing enforced it, so two concurrent runs could both find none
        # and both insert. The index that names all three columns below is not
        # unique and only looked like protection. Same shape as
        # uq_bill_version_one_current_per_bill. 0 violations in production.
        Index(
            "uq_legislator_service_period_one_current",
            "legislator_id",
            "session_id",
            unique=True,
            postgresql_where=text("is_current"),
        ),
        Index(
            "ix_legislator_service_period_current",
            "session_id",
            "is_current",
            "chamber_id",
            "district_id",
        ),
    )


class LegislatorElectionHistory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A member's Legislative Service history, scraped from the official bio
    pages (issue #486). One row per chamber tenure, ordered chronologically by
    ``period_sequence`` (earliest first): a member who served in the House then
    moved to the Senate gets two rows. This is distinct from
    ``legislator_service_period`` (one per ingested session, keyed on
    session/chamber/district) — historical prior-chamber tenures have no
    ingested session or district, so they live here instead.

    ``initial_year`` is the first election to that chamber; ``reelection_years``
    is the ordered list of subsequent election years for the same tenure (the
    Senate bio lists them; the House bio does not, so House rows carry only the
    initial year). ``term_number`` counts the CURRENT chamber only and is set
    solely on the ``is_current_chamber`` row — never summed across chambers."""

    __tablename__ = "legislator_election_history"

    legislator_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legislator.id"), nullable=False, index=True
    )
    chamber_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chamber.id"), nullable=False
    )
    period_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    initial_year: Mapped[int] = mapped_column(Integer, nullable=False)
    reelection_years: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    is_current_chamber: Mapped[bool] = mapped_column(
        # server_default matches production, which has had it since 0008 created
        # the table there; a database built by create_all never got one, because
        # the model only carried the Python-side `default`. Audit finding D8.
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    term_number: Mapped[Optional[int]] = mapped_column(Integer)

    legislator: Mapped["Legislator"] = relationship(back_populates="election_history")
    chamber: Mapped["Chamber"] = relationship()

    # Named explicitly to match production. 0008 named this constraint by hand;
    # the naming convention generates the much longer
    # uq_legislator_election_history_legislator_id_period_sequence, which is what
    # create_all built on every fresh database. Same two columns either way, so
    # nothing behaved differently -- until a future op.drop_constraint() names one
    # of the two and fails against the other. Audit finding D7.
    __table_args__ = (
        UniqueConstraint(
            "legislator_id",
            "period_sequence",
            name="uq_legislator_election_history_leg_seq",
        ),
    )


class Committee(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "committee"

    chamber_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chamber.id"), nullable=False
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legislative_session.id"), nullable=False
    )
    external_key: Mapped[Optional[str]] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[Optional[str]] = mapped_column(String(50))
    profile_url: Mapped[Optional[str]] = mapped_column(Text)

    chamber: Mapped["Chamber"] = relationship(back_populates="committees")
    session: Mapped["LegislativeSession"] = relationship(back_populates="committees")
    memberships: Mapped[list["CommitteeMembership"]] = relationship(
        back_populates="committee"
    )

    __table_args__ = (UniqueConstraint("session_id", "chamber_id", "name"),)


class CommitteeMembership(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "committee_membership"

    committee_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("committee.id"), nullable=False
    )
    legislator_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legislator.id"), nullable=False
    )
    role: Mapped[Optional[str]] = mapped_column(String(50))
    # start_date/end_date are intentionally unpopulated (#343): the committee
    # source carries only name/role/code (no join or leave dates), and the
    # dedicated committee refresh rebuilds the current snapshot wholesale, so
    # membership dates cannot be established either way. No reader today; kept
    # nullable for a future membership-history model.
    start_date: Mapped[Optional[date]] = mapped_column(Date)
    end_date: Mapped[Optional[date]] = mapped_column(Date)
    is_current: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    committee: Mapped["Committee"] = relationship(back_populates="memberships")
    legislator: Mapped["Legislator"] = relationship(
        back_populates="committee_memberships"
    )

    # NULLS NOT DISTINCT (#928): role is empty on an ordinary membership, and
    # Postgres does not consider two empty values equal, so this key blocked
    # nothing for exactly the rows it was written to protect. The only thing
    # preventing a duplicate was that both writers happen to look before they
    # insert. 0 violations in production.
    __table_args__ = (
        UniqueConstraint(
            "committee_id",
            "legislator_id",
            "role",
            postgresql_nulls_not_distinct=True,
        ),
    )


class Bill(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "bill"

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legislative_session.id"), nullable=False
    )
    chamber_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chamber.id"), nullable=False
    )
    bill_key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    file_type: Mapped[str] = mapped_column(String(20), nullable=False)
    file_number: Mapped[int] = mapped_column(Integer, nullable=False)
    revisor_number: Mapped[Optional[str]] = mapped_column(String(50))
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    current_status: Mapped[Optional[str]] = mapped_column(String(200))
    current_status_code: Mapped[Optional[str]] = mapped_column(String(50))
    # Denormalized per-request signals (#505), maintained by DB triggers so they
    # can never drift from their source data:
    #   * has_current_summary — true iff a current non-empty bill_summary
    #     enrichment exists; equals ``current_bill_summary_enrichment_bill_ids``.
    #     Lets the list gate read a cheap bill column instead of seq-scanning and
    #     detoasting the whole ai_enrichment table every request (alembic 0007).
    #   * status_key / status_rank — the list-card status classification and its
    #     progress rank, precomputed via the exact cascade in
    #     ``bill_status_key_expr`` / ``bill_progress_rank`` (the Python source of
    #     truth). Passage (House/Senate/both chambers) and enactment are read from
    #     the chamber-stamped ``bill_action`` history, so triggers on both ``bill``
    #     and ``bill_action`` maintain the columns (alembic 0014, #607). Lets
    #     sort=progress and the status filter read a plain indexed column instead
    #     of a live join + CASE cascade.
    #   * short_title — the plain-language headline every card, bill page and Ask
    #     answer displays instead of the official legal ``title``. Copied from the
    #     current bill_summary enrichment's ``short_title`` by a trigger on
    #     ``ai_enrichment`` (alembic 0033), because the source lives inside a
    #     TOASTed JSONB column that keyword search cannot afford to read per
    #     request. Search matches it alongside title/description, so the words a
    #     reader can actually see resolve to the bill they are looking at.
    has_current_summary: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    status_key: Mapped[Optional[str]] = mapped_column(String(50))
    status_rank: Mapped[Optional[int]] = mapped_column(SmallInteger)
    short_title: Mapped[Optional[str]] = mapped_column(Text)
    latest_action_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    introduced_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    official_url: Mapped[Optional[str]] = mapped_column(Text)
    is_omnibus: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    companion_bill_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("bill.id")
    )
    # Re-stamped with a fresh run id on every ingestion pass, so its value always
    # differs and an UPDATE is always emitted. That made the inherited
    # ``updated_at`` a last-ingested marker instead of a record-changed date: all
    # 10,517 production bill rows sat later than their newest legislative action,
    # across 7 calendar days. A trigger now holds ``updated_at`` still when a write
    # changed nothing but this column, so ``bill.updated_at`` means "a field a
    # reader can see changed" -- which is what the sitemap publishes as the page's
    # last-modified date (alembic 0043, #1761). This is the only table where that
    # column carries the narrower meaning.
    ingestion_run_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("ingestion_run.id")
    )

    session: Mapped["LegislativeSession"] = relationship(back_populates="bills")
    chamber: Mapped["Chamber"] = relationship(back_populates="bills")
    companion_bill: Mapped[Optional["Bill"]] = relationship(remote_side="Bill.id")
    versions: Mapped[list["BillVersion"]] = relationship(back_populates="bill")
    actions: Mapped[list["BillAction"]] = relationship(
        back_populates="bill",
        # Deterministic source order: grouped by chamber, ascending action_number
        # within each chamber (action_number is per-chamber). Consumers rely on
        # this to place dateless actions next to their sequence neighbors on the
        # timeline; without it Postgres returns an undefined physical order.
        order_by=lambda: (BillAction.chamber_id, BillAction.action_number),
    )
    sponsorships: Mapped[list["Sponsorship"]] = relationship(back_populates="bill")
    chief_sponsorships: Mapped[list["Sponsorship"]] = relationship(
        primaryjoin=lambda: and_(
            Sponsorship.bill_id == Bill.id,
            Sponsorship.role == SponsorshipRole.chief_author,
        ),
        order_by=lambda: Sponsorship.source_order.asc(),
        viewonly=True,
    )
    vote_events: Mapped[list["VoteEvent"]] = relationship(back_populates="bill")
    stats: Mapped[Optional["BillStats"]] = relationship(
        back_populates="bill", uselist=False
    )
    tracked_by: Mapped[list["TrackedBill"]] = relationship(back_populates="bill")
    enrichments: Mapped[list["AIEnrichment"]] = relationship(back_populates="bill")

    __table_args__ = (
        UniqueConstraint("session_id", "file_type", "file_number"),
        Index("ix_bill_session_status", "session_id", "current_status_code"),
        Index("ix_bill_latest_action", "latest_action_at"),
        # Serves the introduced-date sort (sort=introduced) used by the Search
        # Bills list and the mobile home Bill Activity feed. Without it the list
        # query sorts every bill in the session on disk to take the top rows
        # (~70ms on the production corpus); the index turns that into a 2ms index
        # scan. Column directions match the query's ORDER BY exactly
        # (introduced_at DESC NULLS LAST, file_number DESC) so the planner can
        # walk the index instead of sorting.
        Index(
            "ix_bill_session_introduced",
            "session_id",
            text("introduced_at DESC NULLS LAST"),
            text("file_number DESC"),
        ),
        # Serves sort=progress on the Search Bills list (#505): it orders every
        # bill of a session by legislative-stage rank, tie-broken by most-recent
        # activity. Column directions match that ORDER BY exactly, so the planner
        # walks this index instead of sorting ~10k rows. It covers every bill, not
        # only summarized ones, because the list shows every bill (#2761, alembic
        # 0119).
        Index(
            "ix_bill_session_progress",
            "session_id",
            "status_rank",
            text("latest_action_at DESC NULLS LAST"),
            "file_number",
            "id",
        ),
    )


class BillVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "bill_version"

    bill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bill.id"), nullable=False)
    version_code: Mapped[str] = mapped_column(String(50), nullable=False)
    version_name: Mapped[Optional[str]] = mapped_column(String(200))
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    document_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    html_url: Mapped[Optional[str]] = mapped_column(Text)
    pdf_url: Mapped[Optional[str]] = mapped_column(Text)
    source_artifact_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("source_artifact.id")
    )
    is_current: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    appendix_parser_version: Mapped[Optional[str]] = mapped_column(String(50))
    appendix_source_hash: Mapped[Optional[str]] = mapped_column(String(64))
    appendix_parse_complete: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    appendix_present: Mapped[Optional[bool]] = mapped_column(Boolean)
    change_role_parser_version: Mapped[Optional[str]] = mapped_column(String(50))
    change_role_parse_complete: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    bill_summary_context_baselined: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )

    bill: Mapped["Bill"] = relationship(back_populates="versions")
    sections: Mapped[list["BillVersionSection"]] = relationship(
        back_populates="bill_version"
    )
    appendix_references: Mapped[list["BillVersionAppendixReference"]] = relationship(
        back_populates="bill_version"
    )
    rag_sections: Mapped[list["RagSectionDocument"]] = relationship(
        back_populates="bill_version"
    )

    __table_args__ = (
        UniqueConstraint("bill_id", "version_code"),
        Index("ix_bill_version_bill_sequence", "bill_id", "sequence_number"),
        # At most one current version per bill. A canonical refresh that adds a
        # new version must clear is_current on the others (see
        # MinnesotaIngestionPipeline.upsert_versions_and_sections); this partial
        # unique index makes the invariant impossible to violate (#285).
        Index(
            "uq_bill_version_one_current_per_bill",
            "bill_id",
            unique=True,
            postgresql_where=text("is_current"),
        ),
    )


class BillVersionSection(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "bill_version_section"

    bill_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bill_version.id"), nullable=False
    )
    section_id_text: Mapped[str] = mapped_column(String(100), nullable=False)
    source_order: Mapped[int] = mapped_column(Integer, nullable=False)
    article_id_text: Mapped[Optional[str]] = mapped_column(String(100))
    article_number: Mapped[Optional[str]] = mapped_column(String(50))
    article_heading: Mapped[Optional[str]] = mapped_column(Text)
    section_heading: Mapped[Optional[str]] = mapped_column(Text)
    statute_heading: Mapped[Optional[str]] = mapped_column(Text)
    cite_heading: Mapped[Optional[str]] = mapped_column(Text)
    effective_date_heading: Mapped[Optional[str]] = mapped_column(Text)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    # The same body as `raw_text`, plus the three things flattening it to one
    # string destroys: the subdivision numbers ("Subd. 2."), the marks saying
    # which words the bill ADDS, and the row/column shape of appropriation
    # tables (#741, #752). An ordered list of {"kind": heading|para|table} blocks
    # — see `parse_section_blocks` in alethical/pipeline/minnesota.py for the
    # shape. Null on any section written before that parser existed, so a reader
    # must fall back to `raw_text`.
    #
    # Deliberately a SEPARATE column rather than a rewrite of `raw_text`: two
    # paid caches hash `raw_text` — every section's embedding (rag_ingest) and
    # every bill's AI summary (ai_enrichment's source_version_hash) — so
    # rewriting it would re-run both corpus-wide jobs. Nothing hashes this
    # column, so filling it costs nothing.
    body_blocks: Mapped[Optional[list]] = mapped_column(JSONB)
    source_hash: Mapped[Optional[str]] = mapped_column(String(64))
    change_role_segments: Mapped[Optional[list]] = mapped_column(JSONB)
    change_role_source_hash: Mapped[Optional[str]] = mapped_column(String(64))
    change_role_parse_complete: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )

    bill_version: Mapped["BillVersion"] = relationship(back_populates="sections")
    rag_sections: Mapped[list["RagSectionDocument"]] = relationship(
        back_populates="bill_version_section"
    )

    __table_args__ = (
        # Keyed on the section's POSITION, not its id, because a bill page may give
        # two sections the same id: `laws.0.1.0` is what the Revisor hands every
        # section that sits outside an article, so a bill with several of those
        # repeats it. Keying on the id made the second such section overwrite the
        # first, and 24 current versions lost 57 sections that way (#763).
        # `section_id_text` stays the DISPLAY value but is no longer unique, so it is
        # not an anchor either: the Bill Text tab keys each section's HTML id and
        # share link on `ft-<section_id_text>-<source_order>`, and a citation chip
        # carries the same pair (#854). An id-only `#ft-` link still resolves, to the
        # first section carrying that id.
        # The trade-off: a row now follows its position rather than its content, so
        # if a version's page ever gained a section in the middle, every later row
        # would be rewritten with its neighbour's text and re-embedded. That costs
        # nothing in practice — a version's page is a fixed document at a fixed
        # `bill_version.html_url`, and a new engrossment gets its own version row.
        UniqueConstraint("bill_version_id", "source_order"),
        Index("ix_bill_version_section_order", "bill_version_id", "source_order"),
        Index("ix_bill_version_section_text", "bill_version_id", "section_id_text"),
    )


class BillVersionAppendixReference(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "bill_version_appendix_reference"

    bill_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bill_version.id", ondelete="CASCADE"), nullable=False
    )
    source_order: Mapped[int] = mapped_column(Integer, nullable=False)
    reference_kind: Mapped[str] = mapped_column(String(30), nullable=False)
    official_reference: Mapped[str] = mapped_column(Text, nullable=False)
    raw_text: Mapped[Optional[str]] = mapped_column(Text)
    body_blocks: Mapped[Optional[list]] = mapped_column(JSONB(none_as_null=True))
    source_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    bill_version_section_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("bill_version_section.id", ondelete="CASCADE")
    )

    bill_version: Mapped["BillVersion"] = relationship(
        back_populates="appendix_references"
    )
    bill_version_section: Mapped[Optional["BillVersionSection"]] = relationship()

    __table_args__ = (
        UniqueConstraint(
            "bill_version_id",
            "source_order",
            name="uq_bill_version_appendix_reference_order",
        ),
        CheckConstraint(
            "reference_kind IN ('repealed_statute', "
            "'repealed_session_law', 'repealed_rule')",
            name="reference_kind",
        ),
        CheckConstraint(
            "(bill_version_section_id IS NOT NULL AND raw_text IS NULL "
            "AND body_blocks IS NULL) OR "
            "(bill_version_section_id IS NULL AND raw_text IS NOT NULL)",
            name="one_content_source",
        ),
        Index(
            "ix_bill_version_appendix_reference_section",
            "bill_version_section_id",
        ),
    )


class Sponsorship(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "sponsorship"

    bill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bill.id"), nullable=False)
    legislator_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("legislator.id")
    )
    committee_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("committee.id")
    )
    role: Mapped[SponsorshipRole] = mapped_column(
        SQLEnum(SponsorshipRole, name="sponsorship_role"), nullable=False
    )
    source_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_chamber: Mapped[Optional[str]] = mapped_column(String(20))

    bill: Mapped["Bill"] = relationship(back_populates="sponsorships")
    legislator: Mapped[Optional["Legislator"]] = relationship(
        back_populates="sponsorships"
    )
    committee: Mapped[Optional["Committee"]] = relationship()

    __table_args__ = (
        # NULLS NOT DISTINCT, and source_chamber is part of the key (#928).
        #
        # Without NULLS NOT DISTINCT this key blocked nothing for an ordinary
        # legislator authorship, because committee_id is empty on those rows and
        # Postgres does not consider two empty values equal. Without
        # source_chamber it would now be too strict in the other direction: one
        # person can author the same bill on both chambers' lists, and the
        # official record shows it (SF 1943 — Hemmingsen-Jaeger is House author 14
        # and Senate author 5). Measured across production before adding it: 0
        # rows violate this key.
        # Named by hand: the convention generates a 69-character name, past
        # Postgres's 63-character limit, so it would arrive truncated with a hash
        # on the end and the migration would have to hard-code that hash. A short
        # explicit name is the same fix the audit applied for finding D7 -- both
        # sides say the same thing, and a human can read it.
        UniqueConstraint(
            "bill_id",
            "legislator_id",
            "committee_id",
            "role",
            "source_chamber",
            name="uq_sponsorship_bill_author_role_chamber",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint(
            "(legislator_id IS NOT NULL) OR (committee_id IS NOT NULL)",
            name="sponsorship_has_target",
        ),
    )


class BillAction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "bill_action"

    bill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bill.id"), nullable=False)
    chamber_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("chamber.id"))
    committee_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("committee.id")
    )
    source_artifact_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("source_artifact.id")
    )
    action_number: Mapped[int] = mapped_column(Integer, nullable=False)
    action_group: Mapped[Optional[str]] = mapped_column(String(100))
    action_text: Mapped[str] = mapped_column(Text, nullable=False)
    action_description: Mapped[Optional[str]] = mapped_column(Text)
    # Committee named by the source on a referral/re-refer action (the raw
    # <COMMITTEE_NAME>, e.g. "Ways and Means"). Distinct from committee_id, which
    # is our FK to the committee table. Future ingestion links COMMITTEE_ID only
    # to one exact held code in this bill's session and action chamber. Missing
    # or ambiguous source IDs retain the display name without a guessed link.
    committee_name: Mapped[Optional[str]] = mapped_column(Text)
    action_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    journal_page: Mapped[Optional[str]] = mapped_column(String(50))
    roll_call_text: Mapped[Optional[str]] = mapped_column(String(50))

    bill: Mapped["Bill"] = relationship(back_populates="actions")

    __table_args__ = (
        UniqueConstraint("bill_id", "action_number", "chamber_id"),
        Index("ix_bill_action_bill_order", "bill_id", "action_number"),
    )


class VoteEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "vote_event"

    bill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bill.id"), nullable=False)
    bill_action_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("bill_action.id")
    )
    chamber_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chamber.id"), nullable=False
    )
    motion_text: Mapped[Optional[str]] = mapped_column(Text)
    result_text: Mapped[Optional[str]] = mapped_column(String(100))
    occurred_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    official_url: Mapped[Optional[str]] = mapped_column(Text)
    source_artifact_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("source_artifact.id")
    )
    yes_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    no_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    absent_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    excused_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    present_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    bill: Mapped["Bill"] = relationship(back_populates="vote_events")
    records: Mapped[list["VoteRecord"]] = relationship(back_populates="vote_event")

    __table_args__ = (Index("ix_vote_event_bill_occurred", "bill_id", "occurred_at"),)


class VoteRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "vote_record"

    vote_event_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vote_event.id"), nullable=False
    )
    legislator_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legislator.id"), nullable=False
    )
    vote_value: Mapped[VoteValue] = mapped_column(
        SQLEnum(VoteValue, name="vote_value"), nullable=False
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    vote_event: Mapped["VoteEvent"] = relationship(back_populates="records")
    legislator: Mapped["Legislator"] = relationship(back_populates="vote_records")

    __table_args__ = (UniqueConstraint("vote_event_id", "legislator_id"),)


class IngestionRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ingestion_run"

    adapter: Mapped[str] = mapped_column(String(100), nullable=False)
    target_type: Mapped[str] = mapped_column(String(100), nullable=False)
    target_key: Mapped[Optional[str]] = mapped_column(String(200))
    status: Mapped[IngestionStatus] = mapped_column(
        SQLEnum(IngestionStatus, name="ingestion_run_status"), nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    stats: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    error_text: Mapped[Optional[str]] = mapped_column(Text)

    artifacts: Mapped[list["SourceArtifact"]] = relationship(back_populates="run")


class SourceArtifact(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "source_artifact"

    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ingestion_run.id"), nullable=False
    )
    adapter: Mapped[str] = mapped_column(String(100), nullable=False)
    artifact_type: Mapped[ArtifactType] = mapped_column(
        SQLEnum(ArtifactType, name="artifact_type"), nullable=False
    )
    source_key: Mapped[Optional[str]] = mapped_column(String(200))
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    http_status: Mapped[Optional[int]] = mapped_column(Integer)
    content_type: Mapped[Optional[str]] = mapped_column(String(255))
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    is_current: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    run: Mapped["IngestionRun"] = relationship(back_populates="artifacts")

    __table_args__ = (
        UniqueConstraint("adapter", "source_url", "content_hash"),
        Index("ix_source_artifact_source_key", "adapter", "source_key"),
    )


class UserAccount(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "user_account"

    display_name: Mapped[Optional[str]] = mapped_column(String(200))
    primary_email: Mapped[Optional[str]] = mapped_column(String(255), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # The latest time a new AuthIdentity row was attached to this account. This
    # is not login-event tracking and ordinary sign-ins do not change it (#1045).
    last_identity_linked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    # When this user last opened the tracked-bills page — the comparison point the
    # page's "what moved since you last looked" block is measured against (#1009).
    # NULL means no recorded visit yet, which the page renders as its first-visit
    # state rather than as "everything moved".
    #
    # Deliberately NOT ``last_identity_linked_at``: adding a sign-in method and
    # looking at the tracked list are separate events. Only
    # ``POST /me/tracked-bills/viewed`` writes this column.
    tracked_bills_last_viewed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )

    auth_identities: Mapped[list["AuthIdentity"]] = relationship(back_populates="user")
    tracked_bills: Mapped[list["TrackedBill"]] = relationship(back_populates="user")
    tracked_committees: Mapped[list["TrackedCommittee"]] = relationship(
        back_populates="user"
    )
    saved_places: Mapped[list["SavedPlace"]] = relationship(back_populates="user")
    notification_preferences: Mapped[list["NotificationPreference"]] = relationship(
        back_populates="user"
    )
    notification_events: Mapped[list["NotificationEvent"]] = relationship(
        back_populates="user"
    )
    chat_sessions: Mapped[list["ChatSession"]] = relationship(back_populates="user")


class CandidateSnapshot(Base):
    """Public ballot facts keyed by content, never a visitor's address or precinct."""

    __tablename__ = "candidate_snapshot"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    election_id: Mapped[str] = mapped_column(String(20), nullable=False)
    source_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    public_payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class CandidateRecord(Base):
    """An election-specific official record, separate from an account's claim."""

    __tablename__ = "candidate_record"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    election_id: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    election_date: Mapped[date] = mapped_column(Date, nullable=False)
    public_payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    source_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    claim_source_block: Mapped[Optional[str]] = mapped_column(String(32))
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class CandidateClaim(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A private request. Public filing evidence never grants account ownership."""

    __tablename__ = "candidate_claim"
    candidate_id: Mapped[str] = mapped_column(
        ForeignKey("candidate_record.id"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    evidence_url: Mapped[str] = mapped_column(Text, nullable=False)
    request_note: Mapped[str] = mapped_column(Text, nullable=False)
    review_note: Mapped[Optional[str]] = mapped_column(Text)
    reviewed_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("user_account.id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __table_args__ = (
        UniqueConstraint("candidate_id", "user_id"),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'withdrawn', 'revoked')",
            name="status",
        ),
        Index(
            "uq_candidate_claim_approved",
            "candidate_id",
            unique=True,
            postgresql_where=text("status = 'approved'"),
        ),
    )


class CandidateClaimEvent(UUIDPrimaryKeyMixin, Base):
    """Private immutable evidence for one saved profile claim transition."""

    __tablename__ = "candidate_claim_event"
    claim_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("candidate_claim.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    claim_version: Mapped[int] = mapped_column(Integer, nullable=False)
    actor_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("user_account.id", ondelete="SET NULL")
    )
    evidence_url: Mapped[str] = mapped_column(Text, nullable=False)
    request_note: Mapped[str] = mapped_column(Text, nullable=False)
    review_note: Mapped[Optional[str]] = mapped_column(Text)
    identity_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    statement_removed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    candidate_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    __table_args__ = (
        UniqueConstraint("claim_id", "claim_version"),
        CheckConstraint(
            "kind IN ('submitted', 'resubmitted', 'withdrawn', 'given_up', 'approved', 'rejected', 'revoked')",
            name="kind",
        ),
    )


class CandidateClaimEmailDelivery(UUIDPrimaryKeyMixin, Base):
    """One intended recipient per event; email addresses are resolved at delivery."""

    __tablename__ = "candidate_claim_email_delivery"
    event_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("candidate_claim_event.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), nullable=False
    )
    recipient_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    provider_id: Mapped[Optional[str]] = mapped_column(String(200))
    message_payload: Mapped[Optional[dict]] = mapped_column(JSONB)
    attempted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    __table_args__ = (
        UniqueConstraint("event_id", "user_id"),
        CheckConstraint(
            "recipient_kind IN ('admin', 'applicant')", name="recipient_kind"
        ),
        Index("ix_candidate_claim_email_delivery_pending", "state", "next_attempt_at"),
    )


class CandidateStatement(Base):
    """Candidate-supplied words, visibly separate from official ballot facts."""

    __tablename__ = "candidate_statement"
    candidate_id: Mapped[str] = mapped_column(
        ForeignKey("candidate_record.id"), primary_key=True
    )
    claim_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("candidate_claim.id", ondelete="CASCADE"), nullable=False
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __table_args__ = (CheckConstraint("length(body) <= 2000", name="body_length"),)


class CandidateStatementRevision(UUIDPrimaryKeyMixin, Base):
    """Private history retained while its verified ownership request exists."""

    __tablename__ = "candidate_statement_revision"
    candidate_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("candidate_record.id"), nullable=False
    )
    claim_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("candidate_claim.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    __table_args__ = (
        CheckConstraint("action IN ('published', 'removed')", name="action"),
    )


class CandidateStatementReport(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "candidate_statement_report"
    candidate_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("candidate_record.id"), nullable=False
    )
    claim_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("candidate_claim.id", ondelete="CASCADE"),
        nullable=False,
    )
    statement_body: Mapped[str] = mapped_column(Text, nullable=False)
    statement_version: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CommentProfile(Base):
    """A reader-chosen identity, separate from sign-in's email-derived display name."""

    __tablename__ = "comment_profile"
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), primary_key=True
    )
    public_name: Mapped[Optional[str]] = mapped_column(Text)
    reply_emails: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class EditorialComment(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "editorial_comment"
    article_id: Mapped[str] = mapped_column(String(200), nullable=False)
    author_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("user_account.id", ondelete="SET NULL")
    )
    root_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("editorial_comment.id")
    )
    reply_to_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("editorial_comment.id")
    )
    body: Mapped[Optional[str]] = mapped_column(Text)
    posted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    edited_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="live")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __table_args__ = (
        CheckConstraint("status IN ('live', 'deleted', 'removed')", name="status"),
        CheckConstraint(
            "(root_id IS NULL AND reply_to_id IS NULL) OR "
            "(root_id IS NOT NULL AND reply_to_id IS NOT NULL)",
            name="reply_shape",
        ),
        CheckConstraint(
            "status != 'live' OR (body IS NOT NULL AND length(body) BETWEEN 1 AND 2000)",
            name="body_length",
        ),
        Index("ix_editorial_comment_article_order", "article_id", "posted_at", "id"),
        Index("ix_editorial_comment_root_id", "root_id"),
        Index("ix_editorial_comment_reply_to_id", "reply_to_id"),
    )


class CommentArticleFollow(Base):
    __tablename__ = "comment_article_follow"
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), primary_key=True
    )
    article_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    __table_args__ = (Index("ix_comment_article_follow_article_id", "article_id"),)


class CommentMutation(Base):
    __tablename__ = "comment_mutation"
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), primary_key=True
    )
    request_key: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    article_id: Mapped[str] = mapped_column(String(200), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    comment_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("editorial_comment.id")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class CommentStopToken(Base):
    __tablename__ = "comment_stop_token"
    token_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), nullable=False, index=True
    )
    article_id: Mapped[str] = mapped_column(String(200), nullable=False)
    link_choice: Mapped[str] = mapped_column(String(12), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class CommentEmailDelivery(UUIDPrimaryKeyMixin, Base):
    """Durable, per-event recipient delivery, committed with its contribution."""

    __tablename__ = "comment_email_delivery"
    event_key: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    recipient_key: Mapped[str] = mapped_column(String(80), nullable=False)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE")
    )
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    actor_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("user_account.id", ondelete="SET NULL")
    )
    article_id: Mapped[str] = mapped_column(String(200), nullable=False)
    comment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("editorial_comment.id"), nullable=False
    )
    event_kind: Mapped[str] = mapped_column(String(24), nullable=False)
    direct_reply: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    article_update: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    provider_id: Mapped[Optional[str]] = mapped_column(String(200))
    message_payload: Mapped[Optional[dict]] = mapped_column(JSONB)
    attempted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    __table_args__ = (
        UniqueConstraint("event_key", "recipient_key"),
        Index("ix_comment_email_delivery_pending", "state", "next_attempt_at"),
    )


class EmailSubscription(Base):
    """Optional emails, independent of sign-in and tracked-bill notifications."""

    __tablename__ = "email_subscription"
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), primary_key=True
    )
    research: Mapped[Optional[bool]] = mapped_column(Boolean)
    features: Mapped[Optional[bool]] = mapped_column(Boolean)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    research_changed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    features_changed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    research_source: Mapped[Optional[str]] = mapped_column(String(24))
    features_source: Mapped[Optional[str]] = mapped_column(String(24))


class EmailPreferenceMutation(Base):
    __tablename__ = "email_preference_mutation"
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), primary_key=True
    )
    request_key: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class EmailSubscriptionIntent(Base):
    __tablename__ = "email_subscription_intent"
    reference_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    browser_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    completed_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE")
    )


class EmailUnsubscribeToken(Base):
    __tablename__ = "email_unsubscribe_token"
    token_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), nullable=False, index=True
    )
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class UnconcealedDelivery(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "unconcealed_delivery"
    campaign_key: Mapped[str] = mapped_column(String(200), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), nullable=False
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    provider_id: Mapped[Optional[str]] = mapped_column(String(200))
    attempted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("campaign_key", "user_id"),)


class AuthIdentity(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "auth_identity"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(100), nullable=False)
    provider_subject: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(255))
    email_verified_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    # When this identity was attached to the account. It is not updated on use.
    linked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    user: Mapped["UserAccount"] = relationship(back_populates="auth_identities")

    __table_args__ = (
        UniqueConstraint("provider", "provider_subject"),
        UniqueConstraint("user_id", "provider", "provider_subject"),
    )


class SavedPlace(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "saved_place"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id"), nullable=False
    )
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    address_text: Mapped[Optional[str]] = mapped_column(Text)
    city: Mapped[Optional[str]] = mapped_column(String(100))
    state_code: Mapped[Optional[str]] = mapped_column(String(10))
    postal_code: Mapped[Optional[str]] = mapped_column(String(20))
    latitude: Mapped[Optional[float]] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Optional[float]] = mapped_column(Numeric(9, 6))
    house_district_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("district.id")
    )
    senate_district_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("district.id")
    )
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    user: Mapped["UserAccount"] = relationship(back_populates="saved_places")


class NotificationPreference(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "notification_preference"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id"), nullable=False
    )
    channel: Mapped[NotificationChannel] = mapped_column(
        SQLEnum(NotificationChannel, name="notification_channel"), nullable=False
    )
    frequency: Mapped[NotificationFrequency] = mapped_column(
        SQLEnum(NotificationFrequency, name="notification_frequency"), nullable=False
    )
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    user: Mapped["UserAccount"] = relationship(
        back_populates="notification_preferences"
    )

    __table_args__ = (UniqueConstraint("user_id", "channel"),)


class TrackedBill(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tracked_bill"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id"), nullable=False
    )
    bill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bill.id"), nullable=False)
    note: Mapped[Optional[str]] = mapped_column(Text)
    alerts_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    user: Mapped["UserAccount"] = relationship(back_populates="tracked_bills")
    bill: Mapped["Bill"] = relationship(back_populates="tracked_by")

    __table_args__ = (UniqueConstraint("user_id", "bill_id"),)


class TrackedCommittee(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A campaign committee a signed-in reader chose to follow (#1943).

    A bookmark and nothing more: no alerts flag, no note, and nothing reads this
    table to notify anybody. The Tracked page lists these under their own heading
    rather than inside the bills' moved / no-change grouping, because nothing
    computes whether a committee changed and filing it under "no change" would
    claim a watch we do not keep.

    Keyed on the Board's registration number rather than a foreign key into
    ``cf_filer``, for the same reason ``legislator_campaign_committee`` is: the
    register is replaced whole on every snapshot, so a row pointing at one snapshot's
    filer would be orphaned by the next load, while the registration number is
    durable across every snapshot and every download.
    """

    __tablename__ = "tracked_committee"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id"), nullable=False
    )
    registration_number: Mapped[str] = mapped_column(String(20), nullable=False)

    user: Mapped["UserAccount"] = relationship(back_populates="tracked_committees")

    __table_args__ = (UniqueConstraint("user_id", "registration_number"),)


class SiteMetricEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One fixed action name, with no words, page, person, or account attached."""

    __tablename__ = "site_metric_event"

    event_kind: Mapped[str] = mapped_column(String(60), nullable=False)

    __table_args__ = (
        CheckConstraint(
            "event_kind IN ("
            "'bill_search_with_results', "
            "'legislator_search_with_results', "
            "'find_my_legislator_with_results', "
            "'official_source_opened', "
            "'money_search_with_results'"
            ")",
            name="event_kind_allowed",
        ),
        Index("ix_site_metric_event_kind_created", "event_kind", "created_at"),
    )


class SiteMetricHourlyCount(Base):
    """Creation totals without a person, followed item, or client ID attached.

    These count committed local account/follow creations, never sign-in methods,
    surviving inventory, or unique people. Removing a follow/account cannot
    remove a total. A later follow of the same item is a new creation.
    """

    __tablename__ = "site_metric_hourly_count"

    metric_kind: Mapped[str] = mapped_column(String(60), primary_key=True)
    bucket_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True
    )
    count: Mapped[int] = mapped_column(BigInteger, nullable=False)

    __table_args__ = (
        CheckConstraint(
            "metric_kind IN ('account_created', 'bill_watch_created', 'committee_watch_created')",
            name="metric_kind_allowed",
        ),
        CheckConstraint("count >= 0", name="count_nonnegative"),
    )


class SiteMetricCoverage(Base):
    """The earliest claimed collection coverage, never inferred from inventory."""

    __tablename__ = "site_metric_coverage"

    metric_kind: Mapped[str] = mapped_column(String(60), primary_key=True)
    recording_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class SiteMetricReceipt(Base):
    """A short-lived retry key for one action, not a browser or person identity."""

    __tablename__ = "site_metric_receipt"

    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )


class PendingAction(Base):
    """One signed-out product action waiting for a completed sign-in.

    The browser receives the random reference. Only its digest reaches this
    table, and there is deliberately no user foreign key: the action cannot
    belong to an account until authentication has established that account.
    """

    __tablename__ = "pending_action"

    reference_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    action_kind: Mapped[str] = mapped_column(String(50), nullable=False)
    bill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bill.id"), nullable=False)
    return_path: Mapped[str] = mapped_column(String(500), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    bill: Mapped["Bill"] = relationship()

    __table_args__ = (
        CheckConstraint(
            "action_kind = 'track_bill'", name="pending_action_kind_track_bill"
        ),
        Index("ix_pending_action_expires_at", "expires_at"),
    )


class NotificationEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A pending (or delivered) notification for a user about a tracked bill.

    Recorded when a tracked bill's status changes; a later digest job reads the
    unsent rows (``sent_at IS NULL``), emails them, and stamps ``sent_at``. That
    delivery slice and the email transport are deferred and gated
    (`.claude/rules/workflow.md`; tracked in #36) — recording an event here
    sends nothing on its own. ``event_type`` is a plain string rather than a PG
    enum so new event kinds don't need an enum migration; known values live in
    ``alethical.api.services.notifications``.
    """

    __tablename__ = "notification_event"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id"), nullable=False
    )
    bill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bill.id"), nullable=False)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    old_status_code: Mapped[Optional[str]] = mapped_column(String(50))
    new_status_code: Mapped[Optional[str]] = mapped_column(String(50))
    old_status: Mapped[Optional[str]] = mapped_column(String(200))
    new_status: Mapped[Optional[str]] = mapped_column(String(200))
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    user: Mapped["UserAccount"] = relationship(back_populates="notification_events")
    bill: Mapped["Bill"] = relationship()

    __table_args__ = (Index("ix_notification_event_user_unsent", "user_id", "sent_at"),)


class EmailQuotaWarningState(TimestampMixin, Base):
    """Whether a free-plan usage threshold is currently crossed.

    This stores operational counts only. It never stores an email address,
    subject, or message body.
    """

    __tablename__ = "email_quota_warning_state"

    scope: Mapped[str] = mapped_column(String(10), primary_key=True)
    threshold: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    is_above: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    last_used: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False
    )


class ChatSession(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "chat_session"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id"), nullable=False
    )
    title: Mapped[Optional[str]] = mapped_column(String(255))
    subject_bill_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("bill.id"))
    retrieval_profile: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    last_message_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    user: Mapped["UserAccount"] = relationship(back_populates="chat_sessions")
    messages: Mapped[list["ChatMessage"]] = relationship(back_populates="session")


class ChatMessage(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "chat_message"

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chat_session.id"), nullable=False
    )
    role: Mapped[ChatRole] = mapped_column(
        SQLEnum(ChatRole, name="chat_role"), nullable=False
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    model_name: Mapped[Optional[str]] = mapped_column(String(100))
    input_tokens: Mapped[Optional[int]] = mapped_column(Integer)
    output_tokens: Mapped[Optional[int]] = mapped_column(Integer)
    citation_payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    session: Mapped["ChatSession"] = relationship(back_populates="messages")

    __table_args__ = (
        Index("ix_chat_message_session_created", "session_id", "created_at"),
    )


class AIEnrichment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ai_enrichment"

    bill_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("bill.id"))
    legislator_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("legislator.id")
    )
    bill_version_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("bill_version.id")
    )
    enrichment_type: Mapped[EnrichmentType] = mapped_column(
        SQLEnum(EnrichmentType, name="enrichment_type"), nullable=False
    )
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    content_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    source_version_hash: Mapped[Optional[str]] = mapped_column(String(64))
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    bill: Mapped[Optional["Bill"]] = relationship(back_populates="enrichments")

    # The only thing enforcing "one current summary per bill". It exists in
    # production and was declared nowhere, so rebuilding the database from this
    # file used to drop the protection silently. Declared here so it survives.
    # Audit finding D6; the predicate is transcribed from production's own
    # pg_get_indexdef, including the bill_id IS NOT NULL leg (rows for a
    # legislator carry a null bill_id and must not collide with each other).
    #
    # It covers two of the five columns the write path in
    # alethical/pipeline/ai_enrichment.py looks a row up on, and only rows that
    # are current. The key below covers the other gap (#927).
    __table_args__ = (
        Index(
            "ix_ai_enrichment_bill_summary_current_unique",
            "bill_id",
            "enrichment_type",
            unique=True,
            postgresql_where=text(
                "bill_id IS NOT NULL "
                "AND enrichment_type = 'bill_summary' "
                "AND is_current = true"
            ),
        ),
        # What identifies one enrichment row, per the write path's own lookup
        # (#927). `apply_output` SELECTs on exactly these five columns and inserts
        # when it finds none -- a check-then-insert, so two workers in one parallel
        # batch both find nothing and both insert. Production carried 2,219 such
        # pairs, and because that SELECT has no ordering it would then pick one of
        # the two arbitrarily and mark it current: 2,217 bills each one coin flip
        # away from a different summary.
        #
        # NULLS NOT DISTINCT is load-bearing, not decoration. 9,161 of 23,703
        # production rows have no bill_version_id, and a plain UNIQUE lets every
        # one of them duplicate freely, because Postgres does not consider one
        # NULL equal to another -- the same hole audit finding #928 found in
        # three other keys. Measured before adding it: the null rows create no
        # collisions among themselves, so this spelling costs nothing.
        #
        # Named by hand: the convention generates 87 characters for these five
        # columns, past Postgres's 63-character limit, so it would arrive
        # truncated with a hash on the end and the migration would have to
        # hard-code that hash.
        UniqueConstraint(
            "bill_id",
            "bill_version_id",
            "enrichment_type",
            "model_name",
            "source_version_hash",
            name="uq_ai_enrichment_bill_version_type_model_hash",
            postgresql_nulls_not_distinct=True,
        ),
    )


class BillSummaryRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Immutable request and spending history for an exact official text.

    The bill UUIDs are historical identity values, not foreign keys. A source-data
    cleanup may remove a bill version or bill, but it must not erase paid-use,
    budget, or exact-once evidence from this ledger.
    """

    __tablename__ = "bill_summary_request"

    bill_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    bill_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False
    )
    source_text_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    prompt_context_version: Mapped[str] = mapped_column(String(50), nullable=False)
    prepared_prompt_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[BillSummaryRequestStatus] = mapped_column(
        SQLEnum(BillSummaryRequestStatus, name="bill_summary_request_status"),
        nullable=False,
    )
    provider_attempt_limit: Mapped[int] = mapped_column(
        SmallInteger, default=0, server_default=text("0"), nullable=False
    )
    provider_attempts: Mapped[int] = mapped_column(
        SmallInteger, default=0, server_default=text("0"), nullable=False
    )
    provider_call_started_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    provider_claim_job_id: Mapped[Optional[int]] = mapped_column(BigInteger)
    provider_call_finished_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    failure_kind: Mapped[Optional[str]] = mapped_column(String(80))
    input_tokens: Mapped[Optional[int]] = mapped_column(Integer)
    output_tokens: Mapped[Optional[int]] = mapped_column(Integer)
    cache_creation_input_tokens: Mapped[Optional[int]] = mapped_column(Integer)
    cache_read_input_tokens: Mapped[Optional[int]] = mapped_column(Integer)
    provider_response_json: Mapped[Optional[dict]] = mapped_column(JSONB)
    reserved_cost_microusd: Mapped[int] = mapped_column(
        BigInteger, default=0, server_default=text("0"), nullable=False
    )
    actual_cost_microusd: Mapped[Optional[int]] = mapped_column(BigInteger)

    __table_args__ = (
        UniqueConstraint(
            "bill_id",
            "bill_version_id",
            "source_text_fingerprint",
            "prompt_context_version",
            "prepared_prompt_fingerprint",
            name="uq_bill_summary_request_exact_prompt",
        ),
        Index("ix_bill_summary_request_status", "status"),
    )


class AskSuggestedAnswerCache(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Reusable answers for public questions Alethical itself suggested.

    This table deliberately has no question-text column. A request reaches it only
    after matching a current ``question_prompts`` entry exactly, and only that
    public prompt's fingerprint is retained. Reader-written questions never reach
    this table (docs/product-onboarding/user-data-retention-policy.md).

    ``answer_pipeline_fingerprint`` maps to the table's original
    ``prompt_fingerprint`` column. That compatibility name avoids a database change
    and its release-order risk (#1124). Rows written before #1140 contain the old
    prompt-only hash, so the stronger fingerprint misses them safely.
    """

    __tablename__ = "ask_suggested_answer_cache"

    bill_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bill.id", ondelete="CASCADE"), nullable=False
    )
    bill_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bill_version.id", ondelete="CASCADE"), nullable=False
    )
    bill_summary_enrichment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ai_enrichment.id", ondelete="CASCADE"), nullable=False
    )
    suggestion_index: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    suggestion_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    bill_text_fingerprint: Mapped[str] = mapped_column(String(128), nullable=False)
    answer_pipeline_fingerprint: Mapped[str] = mapped_column(
        "prompt_fingerprint", String(64), nullable=False
    )
    answer_model: Mapped[str] = mapped_column(String(100), nullable=False)
    embedding_model: Mapped[str] = mapped_column(String(100), nullable=False)
    answer_payload: Mapped[dict] = mapped_column(JSONB, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "bill_id",
            "bill_version_id",
            "bill_summary_enrichment_id",
            "suggestion_index",
            "suggestion_fingerprint",
            "bill_text_fingerprint",
            "prompt_fingerprint",
            "answer_model",
            "embedding_model",
            name="uq_ask_suggested_answer_cache_identity",
        ),
    )


class PolicyAreaCount(Base):
    """Precomputed distinct-bill count per canonical issue, per session (#501).

    A derived cache for GET /policy-areas: the endpoint's ~278ms live rollup of
    ~7,600 free-text ``ai_enrichment`` policy areas up to curated canonical issues
    (``alethical/api/issue_taxonomy.py``) is precomputed here and refreshed at the
    end of the enrichment pipeline (``alethical/pipeline/policy_area_counts.py``).
    The stored counts are byte-identical to that live rollup; the endpoint falls
    back to recomputing live for any session with no rows, so a missing precompute
    degrades safely. No timestamps -- it is a pure count cache, wholly rederivable.
    """

    __tablename__ = "policy_area_count"

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legislative_session.id"), primary_key=True
    )
    canonical_name: Mapped[str] = mapped_column(String(100), primary_key=True)
    bill_count: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (
        # The endpoint reads ORDER BY bill_count DESC, canonical_name ASC per
        # session, so index the session's rows in exactly that order.
        Index(
            "ix_policy_area_count_session_count",
            "session_id",
            text("bill_count DESC"),
            "canonical_name",
        ),
    )


class RagSectionDocument(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "rag_section_document"

    bill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bill.id"), nullable=False)
    bill_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bill_version.id"), nullable=False
    )
    bill_version_section_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("bill_version_section.id")
    )
    citation_label: Mapped[str] = mapped_column(Text, nullable=False)
    # No search_text here, deliberately (#715, migration 0024): sections carry only
    # their cleaned text. The lexical arm of hybrid retrieval (#380) ranks *chunks*
    # so it can fuse with the chunk-level vector arm, so it indexes
    # RagChunk.search_text below -- a section-level copy had no reader. Reasoning:
    # docs/product-onboarding/grounded-ask-spec.md section 7 (Out of scope).
    clean_text: Mapped[str] = mapped_column(Text, nullable=False)
    cleaning_version: Mapped[str] = mapped_column(String(50), nullable=False)
    source_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False)

    bill_version: Mapped["BillVersion"] = relationship(back_populates="rag_sections")
    bill_version_section: Mapped[Optional["BillVersionSection"]] = relationship(
        back_populates="rag_sections"
    )
    chunks: Mapped[list["RagChunk"]] = relationship(
        back_populates="rag_section_document"
    )

    __table_args__ = (
        UniqueConstraint(
            "bill_version_id", "bill_version_section_id", "cleaning_version"
        ),
        Index("ix_rag_section_bill_version", "bill_id", "bill_version_id"),
    )


class RagChunk(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "rag_chunk"

    rag_section_document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("rag_section_document.id"), nullable=False
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    citation_label: Mapped[str] = mapped_column(Text, nullable=False)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    search_text: Mapped[str] = mapped_column(Text, nullable=False)
    chunking_version: Mapped[str] = mapped_column(String(50), nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False)
    token_estimate: Mapped[Optional[int]] = mapped_column(Integer)

    rag_section_document: Mapped["RagSectionDocument"] = relationship(
        back_populates="chunks"
    )
    embedding: Mapped[Optional["RagChunkEmbedding"]] = relationship(
        back_populates="rag_chunk", uselist=False
    )

    __table_args__ = (
        UniqueConstraint("rag_section_document_id", "chunk_index", "chunking_version"),
        Index("ix_rag_chunk_section_order", "rag_section_document_id", "chunk_index"),
    )


class RagChunkEmbedding(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "rag_chunk_embedding"

    rag_chunk_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("rag_chunk.id"), nullable=False, unique=True
    )
    embedding_model: Mapped[str] = mapped_column(String(100), nullable=False)
    embedding: Mapped[object] = mapped_column(Vector(1536), nullable=False)

    rag_chunk: Mapped["RagChunk"] = relationship(back_populates="embedding")


class BillStats(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "bill_stats"

    bill_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bill.id"), nullable=False, unique=True
    )
    sponsor_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    action_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    version_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    vote_event_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tracked_user_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    bill: Mapped["Bill"] = relationship(back_populates="stats")


class LegislatorStats(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "legislator_stats"

    legislator_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legislator.id"), nullable=False
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legislative_session.id"), nullable=False
    )
    chief_bill_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_bill_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    vote_record_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    committee_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    legislator: Mapped["Legislator"] = relationship(back_populates="stats")

    __table_args__ = (UniqueConstraint("legislator_id", "session_id"),)


class CommitteeLinkReviewDecision(enum.Enum):
    """What a reviewer decided about one proposed committee.

    ``rejected`` is stored rather than discarded so the proposer stops re-suggesting a
    committee a person has already ruled out, and so "we looked and it is not theirs" is
    distinguishable from "nobody has looked yet".

    ``withdrawn`` is a confirmation a person has taken back (#1902). It is a third state of
    the same row, not a fourth row and not a deletion: the row keeps everything it recorded
    about the decision -- who signed it, when, what they read and on what basis -- and adds
    when it was withdrawn, by whom and why. Only a *confirmation* is ever withdrawn, so this
    value always means "confirmed once, no longer"; undoing a rejection is a different
    question with no unique index against it and is not this value.

    **Moving the row's own ``decision`` is what makes every reader safe, and that is why it
    is an enum value rather than a flag beside one.** 6 queries across
    ``alethical/api/services/legislator_finance.py``,
    ``alethical/api/services/independent_spending.py``,
    ``alethical/api/services/campaign_finance_register.py``,
    ``alethical/pipeline/campaign_finance.py`` and
    ``scripts/review_legislator_campaign_committees.py`` select on ``decision ==
    confirmed``, and so does the partial unique index below. A withdrawal recorded beside an
    unchanged ``confirmed`` would leave every one of them still publishing the account under
    that person's name until each was found and edited; a withdrawal recorded *in* the
    column cannot be missed by any of them, including one written next year.
    """

    confirmed = "confirmed"
    rejected = "rejected"
    withdrawn = "withdrawn"


class LegislatorCampaignCommittee(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A person-checked link from an Alethical legislator to a Minnesota committee (#1354).

    **Why this table exists at all, and why it is here rather than on an imported row.**
    Minnesota gives every registered filer a registration number but never links it to a
    person, and `docs/architecture/campaign-finance-system-design.md` §5 (Identity) is
    explicit that a candidate joins a legislator only through a link a person has checked.
    §4.4 (What survives replacement) then decides *where* that link may live: the imported
    payment set is thrown away and rebuilt on every load, so a link stored against an
    imported row would be destroyed silently on the next download. Both sides of this
    table are durable identifiers that outlive any snapshot — our own legislator id, and
    the state's registration number — which is exactly the first of the three kinds §4.4
    sorts human decisions into.

    Nothing writes here without a person confirming. There is no upsert-from-proposal path
    and deliberately no default for ``reviewed_by``: a row with no reviewer is a row that
    cannot be written. What that column holds is the *accountable entity* rather than the
    individual who typed the keystroke -- ``Alethical, LLC``, the same words a reader is
    shown on the profile (31 Aug 2026). A person still answers every question; what
    the row no longer records is which person, which is a real cost if 2 people ever hold
    sittings and is why the reviewing tool keeps an override.
    """

    __tablename__ = "legislator_campaign_committee"

    # No ON DELETE rule, matching every other legislator_id foreign key here. A cascade
    # would let `cleanup_orphan_legislators` silently destroy a decision a person made;
    # with no rule the delete raises instead, which is the outcome we want if a machine
    # cleanup is ever about to throw away checked human work.
    legislator_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legislator.id"), nullable=False
    )
    # Text, not an integer. Every number in the 11 Aug 2026 download is 5 digits with no
    # leading zero, so an integer would work today -- but this is an external identifier
    # nothing ever does arithmetic on, and storing it as text means a future 6-digit or
    # zero-padded number cannot silently change value.
    registration_number: Mapped[str] = mapped_column(String(20), nullable=False)
    decision: Mapped[CommitteeLinkReviewDecision] = mapped_column(
        SQLEnum(CommitteeLinkReviewDecision, name="committee_link_review_decision"),
        nullable=False,
    )
    # What the reviewer actually read, kept as a note about this decision rather than as
    # data about the committee. The Board publishes a committee's *current* name against
    # all of its history, so the name here can legitimately differ from the name the next
    # download shows for the same number, and that difference is a thing to notice rather
    # than a contradiction to resolve.
    committee_name_as_reviewed: Mapped[str] = mapped_column(Text, nullable=False)
    # The office and period §7 (Display rules) requires each link to carry: "a confirmed
    # link is one-to-many and carries each committee's office and period, a figure says
    # which committee it belongs to rather than only which year". The office is what lets a
    # surface keep a race for a different office off a legislator's profile, and the years
    # are what let a figure name its committee's period instead of a bare year.
    office_as_reviewed: Mapped[Optional[str]] = mapped_column(String(40))
    first_year_as_reviewed: Mapped[Optional[str]] = mapped_column(String(4))
    last_year_as_reviewed: Mapped[Optional[str]] = mapped_column(String(4))
    reviewed_by: Mapped[str] = mapped_column(String(120), nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # What the reviewer checked, in their own words. Free text on purpose: the cases that
    # need a person are the ones no field anticipated.
    evidence: Mapped[Optional[str]] = mapped_column(Text)
    # Why this decision was made, as the 3 signals the review screen printed plus the
    # snapshot they were computed from. The other ``_as_reviewed`` columns record which
    # committee was chosen; these record on what basis, which is the question an audit
    # actually asks and the only part of the record that expires. The screen is gone once a
    # sitting ends, the Board's download changes daily, and re-running reads a different
    # file -- so a decision's basis is either captured as it is made or lost. Nullable
    # because a decision written before this landed genuinely has no stored basis, and a
    # backfilled guess would be worse than an honest blank.
    name_evidence_as_reviewed: Mapped[Optional[str]] = mapped_column(String(30))
    filer_directory_as_reviewed: Mapped[Optional[str]] = mapped_column(String(30))
    party_agreement_as_reviewed: Mapped[Optional[str]] = mapped_column(String(30))
    # The newest payment date in the download the decision was read from, so an auditor
    # knows which snapshot would reproduce it. A date rather than a file name or a hash:
    # any download carrying data through this date holds the rows this decision rested on.
    records_through_as_reviewed: Mapped[Optional[str]] = mapped_column(String(10))
    # A confirmation a person has taken back, as the 3 facts anything honest about it would
    # need: when, why, and who (#1902). Kept beside the confirmation rather than replacing
    # it, because "checked and then taken back" and "never checked" are different facts and
    # a deleted row can only say the second one.
    #
    # All 3 nullable, because they say nothing about a row nobody has withdrawn -- there is
    # no honest value for "the day this was not withdrawn". What stops a ``withdrawn`` row
    # from carrying none of them is the check constraint below, not the column definitions:
    # a withdrawal with no stated reason is the exact state #1902 exists to prevent, so the
    # database refuses it rather than the tool asking nicely.
    withdrawn_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    withdrawal_reason: Mapped[Optional[str]] = mapped_column(Text)
    withdrawn_by: Mapped[Optional[str]] = mapped_column(String(120))

    legislator: Mapped["Legislator"] = relationship()

    __table_args__ = (
        # Named explicitly: the metadata convention would generate a 66-character
        # identifier, and Postgres truncates at 63.
        UniqueConstraint(
            "legislator_id",
            "registration_number",
            name="uq_legislator_campaign_committee_legislator_registration",
        ),
        # One committee belongs to one candidate, so a confirmed number may appear once
        # across the whole table. This is the index that makes publishing one person's
        # money under two legislators' names impossible rather than merely unlikely.
        # Partial, because the same number may be *rejected* for several legislators --
        # that is what ruling out a shared surname looks like.
        Index(
            "uq_legislator_campaign_committee_confirmed_registration",
            "registration_number",
            unique=True,
            postgresql_where=text("decision = 'confirmed'"),
        ),
        # A withdrawal says when, why and who, or it is not stored at all. Free-text reason
        # for the same reason ``evidence`` is free text -- the cases that need a person are
        # the ones no field anticipated -- but never absent and never blank, because "this
        # was taken back and nobody said why" is the state #1902 exists to prevent.
        #
        # ``decision::text`` rather than a comparison against the enum literal, so the
        # constraint can be created in the same migration that adds the ``withdrawn`` value:
        # Postgres forbids *using* a new enum value in the transaction that added it, and a
        # text comparison never touches the type's values. And ``~ '[^[:space:]]'`` rather
        # than ``btrim(x) <> ''``, because ``btrim`` strips spaces only, so a reason of one
        # tab passed the first version of this constraint.
        CheckConstraint(
            "decision::text <> 'withdrawn' OR ("
            "withdrawn_at IS NOT NULL "
            "AND withdrawal_reason IS NOT NULL "
            "AND withdrawal_reason ~ '[^[:space:]]' "
            "AND withdrawn_by IS NOT NULL "
            "AND withdrawn_by ~ '[^[:space:]]'"
            ")",
            # Bare suffix, matching every other check constraint here: the naming convention
            # above prepends ``ck_<table>_`` to it.
            name="withdrawal_is_explained",
        ),
    )


# --- Campaign finance -------------------------------------------------------
#
# The one place ingestion departs from every other source here: bills,
# legislators and votes are fetched per record and upserted, while campaign
# finance downloads whole files and replaces whole sets. Minnesota publishes no
# per-transaction identifier and two payments can be legitimately identical, so
# no key built from a row's contents can separate a genuine repeat payment from a
# re-import. Full reasoning:
# docs/architecture/campaign-finance-system-design.md §4 (Ingestion: snapshot and
# replace). File retention and its stores: §4.5.


class CampaignFinanceDataset(enum.Enum):
    contributions = "contributions"
    expenditures = "expenditures"
    independent_expenditures = "independent_expenditures"


class CampaignFinanceFilerKind(enum.Enum):
    """Which of Minnesota's 3 registered-filer kinds a registration number is.

    Not cosmetic, and not derivable from the number: it decides which viewer the
    Board's own services answer for, and **asking the wrong one returns HTTP 200
    with no figures at all** rather than an error (#1408). It also decides which set
    of labels a filer's figures carry — a candidate committee reports 17 lines and
    breaks its money in down by contributor type, while a party unit and a committee
    or fund report 16 and carry one combined contributions line.
    """

    candidate_committee = "candidate_committee"
    party_unit = "party_unit"
    political_committee_or_fund = "political_committee_or_fund"


class CampaignFinanceReconcileOutcome(enum.Enum):
    """Whether one filer-year's official total can be shown beside our payments.

    This is the value a display surface reads before printing a split, because
    `docs/architecture/campaign-finance-system-design.md` §7 is explicit that until a
    filer-year passes its check, its split is not published. Every value that is not
    ``reconciled`` means "print the named payments alone, with no whole to divide".
    """

    # Our itemized rows fit inside the filer's own reported contributions total, so
    # the remainder is money the state never named and the two-number card is honest.
    reconciled = "reconciled"
    # Our rows exceed the official total. A negative remainder is a failed
    # reconciliation, never a figure to clamp (§9.5).
    rows_exceed_reported_total = "rows_exceed_reported_total"
    # A special-election filer files a second report series that the totals route does
    # not return, so its regular figures are a part of the year rather than the year.
    # Known, measured, and not a fault: 10 of 407 committee-years.
    special_election_series_missing = "special_election_series_missing"
    # The Board returned no figures for this filer-year at all. Consistent with a
    # filer that filed nothing, and indistinguishable from it in the response alone,
    # which is why it is corroborated against the filer's report catalogue.
    no_reported_figures = "no_reported_figures"
    # We hold a reported total and no itemized payment rows to compare it against.
    # Left as its own value rather than folded into ``reconciled``, because "the state
    # named nobody" and "we hold nobody" look identical on a card and are not the
    # same claim.
    no_itemized_rows = "no_itemized_rows"


class CampaignFinanceSnapshotStatus(enum.Enum):
    # Bytes fetched and stored; not yet checked.
    fetched = "fetched"
    # Failed §4.3's checks. Body kept for diagnosis, never published, rows never
    # written. Also the state a first import lands in until an operator names the
    # exact hashes they reviewed.
    quarantined = "quarantined"
    # Passed, rows written.
    loaded = "loaded"
    # Rows deleted because no published release referenced them. MUST NOT be
    # reused as an "unchanged" snapshot: the Board can republish identical bytes,
    # and reusing this would publish a dataset with no rows. Reload from the
    # retained body instead.
    pruned = "pruned"


class CampaignFinanceReleaseStatus(enum.Enum):
    building = "building"
    published = "published"
    superseded = "superseded"


class CampaignFinanceSnapshot(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One distinct set of records for one dataset, and the bytes it came in.

    Two hashes, because they answer different questions and only one of them can
    answer "did the data change":

    * ``content_hash`` is the sha256 of the **response bytes** we kept, never of
      decoded text — the ``content_hash`` helper in
      alethical/pipeline/minnesota.py takes a ``str`` and must never be reused for
      file identity. It identifies the retained object.
    * ``record_set_hash`` is a hash over the file's records, sorted, so row order
      cannot change it. **This is the change detector**, because the Board's export
      is byte-unstable: 3 downloads of the independent-expenditures file seconds
      apart on 11 Aug 2026 returned 3 different byte hashes at an identical size,
      with an identical multiset of 41,130 records and 35,905 of the 41,130
      positions differing. Keyed on the bytes alone, every single run would look
      like a new file, publish a new release, renumber every row, and prune the set
      it just replaced.

    Null ``record_set_hash`` means the download could not be parsed. Those are
    retained too, so the column is nullable and its unique index is partial.
    """

    __tablename__ = "cf_snapshot"

    dataset: Mapped[CampaignFinanceDataset] = mapped_column(
        SQLEnum(CampaignFinanceDataset, name="cf_dataset"), nullable=False
    )
    # Signed integer, as text. All 3 "All" files are NEGATIVE, so a `\d+` pattern
    # silently resolves a different address (§2.1).
    download_id: Mapped[str] = mapped_column(String(32), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    # The Board names the file in Content-Disposition ("All - Itemized
    # Contributions Received Of Over $200 - Campaign Finance.csv"). Checked on
    # fetch, because a stale download number returns HTTP 200 with an HTML error
    # page rather than failing.
    content_disposition_filename: Mapped[Optional[str]] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    record_set_hash: Mapped[Optional[str]] = mapped_column(String(64))
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    row_count: Mapped[Optional[int]] = mapped_column(Integer)
    column_names: Mapped[Optional[list]] = mapped_column(JSONB)
    status: Mapped[CampaignFinanceSnapshotStatus] = mapped_column(
        SQLEnum(CampaignFinanceSnapshotStatus, name="cf_snapshot_status"),
        nullable=False,
    )

    # The measurements §4.3's checks compare a candidate against. Kept on the
    # snapshot rather than recomputed from rows, so a superseded set's rows can be
    # pruned without losing the ability to validate the next download.
    amount_sum: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 4))
    negative_amount_sum: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 4))
    blank_date_count: Mapped[Optional[int]] = mapped_column(Integer)
    distinct_row_count: Mapped[Optional[int]] = mapped_column(Integer)
    distinct_filer_count: Mapped[Optional[int]] = mapped_column(Integer)
    rows_by_year: Mapped[Optional[dict]] = mapped_column(JSONB)
    # Null for unmeasured or pruned files. A measured empty file holds [].
    contribution_type_totals: Mapped[Optional[list[dict]]] = mapped_column(
        JSONB(none_as_null=True)
    )
    blank_counts_by_column: Mapped[Optional[dict]] = mapped_column(JSONB)
    # Records carrying the source's non-RFC-4180 backslash-escaped quote
    # (`"Amazon.com, 1.5\" Micro Rod"`). Tracked as a number so a change in the
    # Board's export surfaces instead of becoming silent corruption. Never
    # repaired at ingestion: no mechanical rule fixes these without damaging
    # other rows (§2.1).
    malformed_quote_record_count: Mapped[Optional[int]] = mapped_column(Integer)

    validation_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    error_text: Mapped[Optional[str]] = mapped_column(Text)

    __table_args__ = (
        UniqueConstraint("dataset", "content_hash"),
        # The real identity of a dataset's data. Partial, because an unparseable
        # download has no record set and more than one of those can be retained.
        Index(
            "uq_cf_snapshot_dataset_record_set_hash",
            "dataset",
            "record_set_hash",
            unique=True,
            postgresql_where=text("record_set_hash IS NOT NULL"),
        ),
        # Lets cf_release's per-dataset columns carry a composite foreign key, so
        # the contributions slot physically cannot hold an expenditures snapshot.
        UniqueConstraint("id", "dataset", name="uq_cf_snapshot_id_dataset"),
        Index("ix_cf_snapshot_dataset_status", "dataset", "status"),
    )


class CampaignFinanceSnapshotBody(TimestampMixin, Base):
    """Where a snapshot's bytes live, and proof they arrived intact.

    A separate table from ``cf_snapshot`` so an 18 MB object reference never rides
    along on a metadata query, and because the bytes themselves are not in
    Postgres at all: they sit in a private Supabase Storage bucket, mirrored to
    Cloudflare R2 (§4.5). Written only after the upload is read back and verified,
    because a row pointing at a missing object destroys the evidence it claims.
    """

    __tablename__ = "cf_snapshot_body"

    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cf_snapshot.id", ondelete="CASCADE"), primary_key=True
    )
    object_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    # Hash of the compressed object as stored, so the store can be audited
    # without decompressing. The raw hash is cf_snapshot.content_hash.
    compressed_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    compressed_byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # gzip is written with mtime=0 so identical input always yields identical
    # bytes; without that the same file compresses differently each day and an
    # unchanged download looks new.
    compression: Mapped[str] = mapped_column(String(20), nullable=False, default="gzip")
    mirrored_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class CampaignFinanceFetchObservation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One row per dataset per run, append-only, whether or not anything changed.

    This is what makes "all 3 files were confirmed current in the same run" a
    recorded fact rather than an assumption, and it is why re-running the import
    on unchanged files changes no *published* data while still leaving a trace. A
    mutable "last seen" column could only ever say the latest sighting, never
    every sighting.
    """

    __tablename__ = "cf_fetch_observation"

    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cf_snapshot.id"), nullable=False
    )
    dataset: Mapped[CampaignFinanceDataset] = mapped_column(
        SQLEnum(CampaignFinanceDataset, name="cf_dataset"), nullable=False
    )
    ingestion_run_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("ingestion_run.id")
    )
    download_id: Mapped[str] = mapped_column(String(32), nullable=False)
    requested_url: Mapped[str] = mapped_column(Text, nullable=False)
    final_url: Mapped[Optional[str]] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_headers: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    # True when this run found the bytes unchanged and reused the loaded rows.
    reused_existing_snapshot: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )

    __table_args__ = (
        Index("ix_cf_fetch_observation_dataset_started", "dataset", "started_at"),
    )


class CampaignFinanceRelease(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One accepted file per dataset, named by a single request-consistent release.

    Three named non-null columns rather than a membership table, because
    ``UNIQUE (release_id, dataset)`` on a membership table happily permits a
    release with 2 members: an importer bug that skipped independent expenditures
    could replace a complete set with an incomplete one. Three columns make that
    unstorable, and each carries a composite foreign key so a slot cannot hold
    another dataset's snapshot.
    """

    __tablename__ = "cf_release"

    contributions_snapshot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False
    )
    expenditures_snapshot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False
    )
    independent_expenditures_snapshot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False
    )
    status: Mapped[CampaignFinanceReleaseStatus] = mapped_column(
        SQLEnum(CampaignFinanceReleaseStatus, name="cf_release_status"), nullable=False
    )
    # The run's fetch window. Per-file freshness belongs to the accepted manifest
    # receipt; this end time remains the fallback only for a legacy empty manifest.
    # A complete unchanged file may be re-confirmed without changing its snapshot.
    fetch_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    fetch_completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    superseded_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    ingestion_run_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("ingestion_run.id")
    )
    notes: Mapped[Optional[str]] = mapped_column(Text)
    # Which set of Minnesota's own reported figures these rows were reconciled against
    # (#1408). Recorded so the pair is auditable rather than only guarded: the 2
    # pipelines take different locks by design, so "these rows were checked against
    # those figures" is a fact about a moment, and a page showing a total beside its
    # itemized payments is showing that pair. Nullable, because every release published
    # before the figures existed has no answer, and inventing one would be worse than
    # saying so.
    filing_snapshot_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("cf_filing_snapshot.id")
    )

    # Immutable per-file receipts, dates, totals pairing and publication checks.
    # Empty only for releases written before independent file publication.
    file_manifest: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )

    __table_args__ = (
        # Composite keys: the snapshot in each slot must be of that dataset.
        ForeignKeyConstraint(
            ["contributions_snapshot_id", "contributions_dataset"],
            ["cf_snapshot.id", "cf_snapshot.dataset"],
            name="fk_cf_release_contributions_snapshot",
        ),
        ForeignKeyConstraint(
            ["expenditures_snapshot_id", "expenditures_dataset"],
            ["cf_snapshot.id", "cf_snapshot.dataset"],
            name="fk_cf_release_expenditures_snapshot",
        ),
        ForeignKeyConstraint(
            ["independent_expenditures_snapshot_id", "independent_dataset"],
            ["cf_snapshot.id", "cf_snapshot.dataset"],
            name="fk_cf_release_independent_snapshot",
        ),
        Index("ix_cf_release_status", "status"),
    )

    # Generated columns exist only to give the composite foreign keys above their
    # second column. Never read them; read `dataset` on the snapshot.
    contributions_dataset: Mapped[str] = mapped_column(
        SQLEnum(CampaignFinanceDataset, name="cf_dataset"),
        Computed("'contributions'", persisted=True),
        nullable=False,
    )
    expenditures_dataset: Mapped[str] = mapped_column(
        SQLEnum(CampaignFinanceDataset, name="cf_dataset"),
        Computed("'expenditures'", persisted=True),
        nullable=False,
    )
    independent_dataset: Mapped[str] = mapped_column(
        SQLEnum(CampaignFinanceDataset, name="cf_dataset"),
        Computed("'independent_expenditures'", persisted=True),
        nullable=False,
    )


class CampaignFinanceCurrentRelease(TimestampMixin, Base):
    """A single row naming the live release. One row, forever.

    A pointer row rather than a status string, so publishing can take
    ``SELECT ... FOR UPDATE`` on it, re-read the candidate's hashes and fetch
    window, and refuse a candidate older than what is already published. Without
    that, two overlapping imports let the one that *started* first finish last
    and replace newer data with older data — a "one published release" rule
    limits quantity, not age.
    """

    __tablename__ = "cf_current_release"

    id: Mapped[bool] = mapped_column(
        Boolean, primary_key=True, default=True, server_default=text("true")
    )
    release_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("cf_release.id"))

    __table_args__ = (CheckConstraint("id", name="single_row"),)


# The 3 row tables below mirror their download's columns one for one, and carry
# nothing else. Rules that apply to all 3, each for a measured reason:
#
# * ``(snapshot_id, row_number)`` is the primary key. ``row_number`` is the
#   1-based CSV *record* number, not a physical line: 720 newlines sit inside
#   quoted fields, so a line count is not a row count. The pair traces a
#   displayed figure back to a line in one specific dated download and is
#   explicitly NOT an identity across downloads (§4.2). Making it the primary key
#   also means a second loader copying the same snapshot's rows fails loudly on a
#   duplicate key rather than doubling every figure.
# * Money is ``numeric(18,4)``. Amounts print 4 decimal places and 4 expenditure
#   rows are finer than a cent, so 2 decimals would round real money.
# * Zips, registration numbers, codes and flags are text exactly as printed.
#   9,007 zips are shorter than 5 characters, so a numeric zip loses a leading
#   zero. ``in_kind`` reads "Yes"/"No" and stays those words rather than becoming
#   a boolean, because a boolean invents a mapping the file does not state.
# * The date column is ``transaction_date`` on the 2 files whose header calls it
#   plainly "Date", and ``receipt_date`` on the contributions file, whose header
#   says "Receipt date". Not ``date``: a column of that name shadows the ``date``
#   type inside its own annotation, which SQLAlchemy resolves at runtime and a
#   static type checker does not. Not ``payment_date`` either — the expenditures
#   file's ``Amount`` is the filing's *total* column and a row may be unpaid, so
#   calling it a payment date would assert something the file does not.
# * ``year`` is the file's own ``Year`` column, which is a separate claim from the
#   row's date and disagrees with it on 702 rows across the 3 files. Both are
#   stored and neither is derived from the other.
# * Blank becomes NULL, never an invented value.
# * No timestamps. The snapshot owns the time, and a per-row timestamp invites
#   someone to read it as data. Nothing human may live here either: the published
#   set is rebuilt on every load, so anything stored here is silently destroyed
#   (§4.4). ``test_campaign_finance_load.py`` asserts these tables carry only the
#   source's columns plus those two.


class CampaignFinanceContributionRow(Base):
    """One record of the "Itemized contributions received of over $200" download.

    15 source columns. ``receipt_type`` carries 4 values and only
    ``Contribution`` belongs in a contribution total — 1.2% of rows are
    ``Miscellaneous``, ``Miscellaneous Income`` or ``Loan Payable``, which the
    filing reports on separate schedules (§2.1). Filter on it before comparing
    anything against a reported contribution figure.
    """

    __tablename__ = "cf_contribution_row"

    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cf_snapshot.id", ondelete="CASCADE"), primary_key=True
    )
    row_number: Mapped[int] = mapped_column(Integer, primary_key=True)

    recipient_reg_num: Mapped[Optional[str]] = mapped_column(Text)  # Recipient reg num
    recipient: Mapped[Optional[str]] = mapped_column(Text)  # Recipient
    recipient_type: Mapped[Optional[str]] = mapped_column(Text)  # Recipient type
    recipient_subtype: Mapped[Optional[str]] = mapped_column(Text)  # Recipient subtype
    amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 4))  # Amount
    receipt_date: Mapped[Optional[date]] = mapped_column(Date)  # Receipt date
    year: Mapped[Optional[int]] = mapped_column(Integer)  # Year
    contributor: Mapped[Optional[str]] = mapped_column(Text)  # Contributor
    contrib_reg_num: Mapped[Optional[str]] = mapped_column(Text)  # Contrib Reg Num
    contrib_type: Mapped[Optional[str]] = mapped_column(Text)  # Contrib type
    receipt_type: Mapped[Optional[str]] = mapped_column(Text)  # Receipt type
    in_kind: Mapped[Optional[str]] = mapped_column(Text)  # In kind?
    in_kind_descr: Mapped[Optional[str]] = mapped_column(Text)  # In-kind descr
    contrib_zip: Mapped[Optional[str]] = mapped_column(Text)  # Contrib zip
    contrib_employer_name: Mapped[Optional[str]] = mapped_column(
        Text
    )  # Contrib Employer name

    __table_args__ = (
        Index("ix_cf_contribution_row_recipient", "recipient_reg_num", "year"),
        # The money pages' own shape: one committee, or a race's worth of committees,
        # for one year. The 4 carried columns are every value those reads add up, so
        # the answer comes from the index and the scattered table pages are never
        # opened (migration 0056; the measurements are in its docstring).
        Index(
            "ix_cf_contribution_row_snapshot_recipient_year",
            "snapshot_id",
            "recipient_reg_num",
            "year",
            postgresql_include=["receipt_type", "amount", "receipt_date", "in_kind"],
        ),
        # The 3 name indexes of #1486, snapshot first because every query filters both
        # and the snapshot narrows first -- which also lets the index prune the way the
        # rows do. These 2 answer an exact name; the trigram one below answers a
        # substring, which a B-tree cannot do at all.
        Index(
            "ix_cf_contribution_row_snapshot_contributor", "snapshot_id", "contributor"
        ),
        Index(
            "ix_cf_contribution_row_snapshot_employer",
            "snapshot_id",
            "contrib_employer_name",
        ),
        Index(
            "ix_cf_contribution_row_contributor_trgm",
            "contributor",
            postgresql_using="gin",
            postgresql_ops={"contributor": "gin_trgm_ops"},
        ),
        Index(
            "ix_cf_contribution_row_employer_trgm",
            "contrib_employer_name",
            postgresql_using="gin",
            postgresql_ops={"contrib_employer_name": "gin_trgm_ops"},
        ),
        Index(
            "ix_cf_contribution_year_types",
            "snapshot_id",
            "year",
            "contrib_type",
            "receipt_type",
            postgresql_include=["amount"],
        ),
        Index(
            "ix_cf_contribution_row_lobbyist_year",
            "snapshot_id",
            "year",
            "contrib_reg_num",
            postgresql_where=text(
                "contrib_type = 'Lobbyist' AND receipt_type = 'Contribution'"
            ),
        ),
        # The donor's own registration number, for a lobbyist's campaign donations
        # (migration 0055). Partial, because 497,451 of the live file's 583,222 rows
        # are individuals with no number and no lookup by number can match them.
        Index(
            "ix_cf_contribution_row_snapshot_contrib_number",
            "snapshot_id",
            "contrib_reg_num",
            postgresql_where=text("contrib_reg_num IS NOT NULL"),
        ),
    )


def donor_refund_condition(registration, purpose, payment_type):
    """Outgoing refunds as filed, used both to read the rows and to index them."""
    reason = r"^(refund of contributions?|contribution refund|return of (prior|current) year contributions?)\M"
    return registration.is_(None) & (
        func.lower(func.trim(purpose)).op("~")(reason)
        | func.lower(func.trim(payment_type)).op("~")(reason)
    )


class CampaignFinanceExpenditureRow(Base):
    """One record of the "Itemized general expenditures and contributions made of
    over $200" download.

    18 source columns. Two things about this file change what a comparison means
    (§2.1): ``amount`` is the filing's *total* column, not its paid column, and
    ``type`` has 6 values where a candidate committee and a party unit use
    different labels for the same thing — so filtering on one label alone
    silently drops a whole kind of filer.
    """

    __tablename__ = "cf_expenditure_row"

    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cf_snapshot.id", ondelete="CASCADE"), primary_key=True
    )
    row_number: Mapped[int] = mapped_column(Integer, primary_key=True)

    committee_reg_num: Mapped[Optional[str]] = mapped_column(Text)  # Committee reg num
    committee_name: Mapped[Optional[str]] = mapped_column(Text)  # Committee name
    entity_type: Mapped[Optional[str]] = mapped_column(Text)  # Entity type
    entity_sub_type: Mapped[Optional[str]] = mapped_column(Text)  # Entity sub-type
    vendor_name: Mapped[Optional[str]] = mapped_column(Text)  # Vendor name
    vendor_city: Mapped[Optional[str]] = mapped_column(Text)  # Vendor city
    vendor_state: Mapped[Optional[str]] = mapped_column(Text)  # Vendor state
    vendor_zip: Mapped[Optional[str]] = mapped_column(Text)  # Vendor zip
    amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 4))  # Amount
    unpaid_amount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(18, 4)
    )  # Unpaid amount
    transaction_date: Mapped[Optional[date]] = mapped_column(Date)  # Date
    purpose: Mapped[Optional[str]] = mapped_column(Text)  # Purpose
    year: Mapped[Optional[int]] = mapped_column(Integer)  # Year
    type: Mapped[Optional[str]] = mapped_column(Text)  # Type
    in_kind_descr: Mapped[Optional[str]] = mapped_column(Text)  # In-kind descr
    in_kind: Mapped[Optional[str]] = mapped_column(Text)  # In-kind?
    affected_committee_name: Mapped[Optional[str]] = mapped_column(
        Text
    )  # Affected committee name
    affected_committee_reg_num: Mapped[Optional[str]] = mapped_column(
        Text
    )  # Affected committee reg num

    __table_args__ = (
        Index("ix_cf_expenditure_row_committee", "committee_reg_num", "year"),
        Index(
            "ix_cf_expenditure_row_snapshot_year_metadata",
            "snapshot_id",
            "year",
            postgresql_include=["type", "affected_committee_reg_num"],
        ),
        Index(
            "ix_cf_expenditure_donor_refunds",
            "snapshot_id",
            "year",
            postgresql_where=donor_refund_condition(
                affected_committee_reg_num, purpose, type
            ),
        ),
        # See the contribution table above: exact by B-tree, substring by trigram.
        Index("ix_cf_expenditure_row_snapshot_vendor", "snapshot_id", "vendor_name"),
        Index(
            "ix_cf_expenditure_row_vendor_trgm",
            "vendor_name",
            postgresql_using="gin",
            postgresql_ops={"vendor_name": "gin_trgm_ops"},
        ),
        Index(
            "ix_cf_expenditure_row_purpose_trgm",
            "purpose",
            postgresql_using="gin",
            postgresql_ops={"purpose": "gin_trgm_ops"},
        ),
    )


class CampaignFinanceIndependentExpenditureRow(Base):
    """One record of the "Itemized independent expenditures of over $200" download.

    19 source columns. Every row names an affected *committee* and none names a
    person, so no surface may promise "money spent about this legislator" before
    that committee's link to a legislator is confirmed (§7). Two column names are
    spelled out here where the file abbreviates them ("Affected Comte Name",
    "Affected Cmte Reg Num"), so the same fact reads the same way as on the
    expenditures table; the exact source header each one maps from is pinned in
    ``alethical/pipeline/campaign_finance.py``.
    """

    __tablename__ = "cf_independent_expenditure_row"

    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cf_snapshot.id", ondelete="CASCADE"), primary_key=True
    )
    row_number: Mapped[int] = mapped_column(Integer, primary_key=True)

    spender: Mapped[Optional[str]] = mapped_column(Text)  # Spender
    spender_reg_num: Mapped[Optional[str]] = mapped_column(Text)  # Spender Reg Num
    spender_type: Mapped[Optional[str]] = mapped_column(Text)  # Spender type
    spender_sub_type: Mapped[Optional[str]] = mapped_column(Text)  # Spender sub-type
    affected_committee_name: Mapped[Optional[str]] = mapped_column(
        Text
    )  # Affected Comte Name
    affected_committee_reg_num: Mapped[Optional[str]] = mapped_column(
        Text
    )  # Affected Cmte Reg Num
    for_against: Mapped[Optional[str]] = mapped_column(Text)  # For /Against
    year: Mapped[Optional[int]] = mapped_column(Integer)  # Year
    transaction_date: Mapped[Optional[date]] = mapped_column(Date)  # Date
    type: Mapped[Optional[str]] = mapped_column(Text)  # Type
    amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 4))  # Amount
    unpaid_amount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(18, 4)
    )  # Unpaid amount
    in_kind: Mapped[Optional[str]] = mapped_column(Text)  # In kind?
    in_kind_descr: Mapped[Optional[str]] = mapped_column(Text)  # In kind descr
    purpose: Mapped[Optional[str]] = mapped_column(Text)  # Purpose
    vendor_name: Mapped[Optional[str]] = mapped_column(Text)  # Vendor name
    vendor_city: Mapped[Optional[str]] = mapped_column(Text)  # Vendor city
    vendor_state: Mapped[Optional[str]] = mapped_column(Text)  # Vendor State
    vendor_zip: Mapped[Optional[str]] = mapped_column(Text)  # Vendor zip

    __table_args__ = (
        Index("ix_cf_independent_expenditure_row_spender", "spender_reg_num", "year"),
        Index(
            "ix_cf_independent_expenditure_row_vendor_trgm",
            "vendor_name",
            postgresql_using="gin",
            postgresql_ops={"vendor_name": "gin_trgm_ops"},
        ),
        Index(
            "ix_cf_independent_expenditure_row_affected",
            "affected_committee_reg_num",
            "year",
        ),
    )


class CampaignFinanceGraphMoneySummary(Base):
    """The money graph's groups for 1 saved payment file, added up once at publish.

    Alethical.AI's connections graph (``alethical/api/services/finance_connections.py``)
    groups every payment row by the printed names and numbers that form its 2
    nodes. Grouping the 1.07 million rows of the 3 live files on every request
    read 469 MB against a 256 MB buffer pool and spilled to temp files, so the
    first signed-in broad page took 14 s against the client's 10 s limit
    (measured 2 Nov 2026). This table holds the same groups, 1 row per distinct
    set of node inputs and filing year, built inside the publish transaction from
    the rows just loaded, so a read scans about 58 MB that stays cached.

    Keyed on the snapshot, like ``cf_stated_split``: the rows are a fact about
    *those* payment rows and go with them when they are pruned. Nothing here
    resolves an identity, and no name is merged: identity confirmations and
    registered-filer checks are applied when the graph is read, over these
    inputs, exactly as they are applied over the raw rows. A printed name with
    an active record-level confirmation is read from its raw rows instead,
    because a confirmation can cover some of a name's records and not others.

    Every figure keeps rule 12 of ``.claude/rules/grounded-answers.md``:
    ``amount_sum`` is the signed sum of the amounts that are held, and
    ``missing_amount_count`` says how many are not, so a reader withholds the
    sum rather than printing a short one; repeated identical rows count as
    separate records; a missing date or year is counted, never filled in.
    """

    __tablename__ = "cf_graph_money_summary"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cf_snapshot.id", ondelete="CASCADE"), nullable=False
    )
    dataset: Mapped[CampaignFinanceDataset] = mapped_column(
        SQLEnum(CampaignFinanceDataset, name="cf_dataset", create_type=False),
        nullable=False,
    )
    # The account that filed the row: recipient on a contribution, paying
    # committee on an expenditure, spender on an independent expenditure.
    account_number: Mapped[Optional[str]] = mapped_column(Text)
    account_name: Mapped[Optional[str]] = mapped_column(Text)
    # The other printed name: contributor, or vendor. Null only on an outgoing
    # contribution that names its recipient but prints no vendor.
    printed_name: Mapped[Optional[str]] = mapped_column(Text)
    # Contributions: the donor's own registration number, when it has one.
    donor_number: Mapped[Optional[str]] = mapped_column(Text)
    # Expenditures: the filed type, and the committee an outgoing contribution
    # names, as printed (a "0" number is kept as printed and read as none).
    payment_type: Mapped[Optional[str]] = mapped_column(Text)
    transfer_number: Mapped[Optional[str]] = mapped_column(Text)
    transfer_name: Mapped[Optional[str]] = mapped_column(Text)
    # Independent spending's exact For /Against text. Null also covers summaries
    # built before this field existed; it never proves no position was filed.
    position: Mapped[Optional[str]] = mapped_column(Text)
    year: Mapped[Optional[int]] = mapped_column(Integer)

    record_count: Mapped[int] = mapped_column(Integer, nullable=False)
    amount_sum: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 4))
    missing_amount_count: Mapped[int] = mapped_column(Integer, nullable=False)
    first_date: Mapped[Optional[date]] = mapped_column(Date)
    last_date: Mapped[Optional[date]] = mapped_column(Date)
    undated_count: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (
        # Rows are written in year order, so a snapshot's rows are read through this
        # index page by page, and only that snapshot's pages: a table holding the
        # previous generation too is never scanned whole.
        Index("ix_cf_graph_money_summary_snapshot_year", "snapshot_id", "year"),
        # The amounts for 1 page of edges, found by the filers on that page.
        Index(
            "ix_cf_graph_money_summary_snapshot_account",
            "snapshot_id",
            "account_number",
        ),
    )


class CampaignFinanceIdentityNameSummary(Base):
    """The Confirm identities queue's totals for 1 exact printed name in 1 saved file.

    The queue (``alethical/api/services/finance_identity_directory.py``) lists each
    exact spelling of a donor, employer or payee name with its records, signed
    amount, missing amounts, undated records and period. Grouping the live files'
    rows on every request took 2.0 to 8.3 seconds on production (measured 3 Nov
    2026). These rows hold the same totals, built inside the publish transaction
    (``alethical/pipeline/campaign_finance_name_summary.py``). They are read only
    for a (file, kind) whose ``cf_identity_name_summary_build`` marker exists.

    Keyed on the snapshot: the rows are a fact about those payment rows and go with
    them when they are pruned. Nothing here records a confirmation or an identity;
    those are read at request time. ``amount`` is the signed sum of the amounts
    held and ``missing_amounts`` counts the rest (rule 12 of
    ``.claude/rules/grounded-answers.md``).
    """

    __tablename__ = "cf_identity_name_summary"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cf_snapshot.id", ondelete="CASCADE"), nullable=False
    )
    # donor_name, employer_name, payee_name or independent_payee_name.
    record_kind: Mapped[str] = mapped_column(String(40), nullable=False)
    # The spelling exactly as printed, never trimmed or folded.
    name: Mapped[str] = mapped_column(Text, nullable=False)
    records: Mapped[int] = mapped_column(Integer, nullable=False)
    amount: Mapped[Optional[Decimal]] = mapped_column(Numeric)
    missing_amounts: Mapped[int] = mapped_column(Integer, nullable=False)
    # Records with neither a date nor a filing year.
    undated_records: Mapped[int] = mapped_column(Integer, nullable=False)
    # How many records carry a date, and a filing year: the period basis is dates
    # when every record has one, else years when every record has one, else none.
    dated_records: Mapped[int] = mapped_column(Integer, nullable=False)
    yeared_records: Mapped[int] = mapped_column(Integer, nullable=False)
    first_year: Mapped[Optional[int]] = mapped_column(Integer)
    last_year: Mapped[Optional[int]] = mapped_column(Integer)
    first_date: Mapped[Optional[date]] = mapped_column(Date)
    last_date: Mapped[Optional[date]] = mapped_column(Date)
    # The amount the queue sorts by: held only when no amount is missing and the
    # period is known, the same rule that decides whether the amount is shown.
    sort_amount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric,
        Computed(
            "CASE WHEN missing_amounts = 0 AND "
            "(dated_records = records OR yeared_records = records) THEN amount END",
            persisted=True,
        ),
    )

    __table_args__ = (
        # The queue's default order, walked from the top for a page.
        Index(
            "ix_cf_identity_name_summary_order",
            text("sort_amount DESC NULLS LAST"),
            "name",
            "record_kind",
        ),
        # Counting and filtering 1 file's kind.
        Index(
            "ix_cf_identity_name_summary_snapshot_kind", "snapshot_id", "record_kind"
        ),
        # The queue's name search (a contains match).
        Index(
            "ix_cf_identity_name_summary_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
    )


class CampaignFinanceIdentityNameSummaryBuild(Base):
    """1 complete build of ``cf_identity_name_summary`` for 1 file and 1 name kind.

    Written in the same transaction as the rows, so its presence means the rows are
    complete, including a build that found no names. Without it the queue reads the
    raw rows. Each build gets a new ``revision``, which the queue's list version
    covers, so pages read before and after a rebuild are never joined.
    """

    __tablename__ = "cf_identity_name_summary_build"

    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cf_snapshot.id", ondelete="CASCADE"), primary_key=True
    )
    record_kind: Mapped[str] = mapped_column(String(40), primary_key=True)
    revision: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, default=uuid.uuid4
    )
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    built_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


# --- Campaign finance: what each filer itself reported -----------------------
#
# The 3 tables above hold the payments Minnesota itemized. These hold what each
# committee said it raised and spent in total, which is a different and larger
# number: roughly 4 dollars in 10 that a sitting member raised has no name attached,
# because the state only names a donor once their giving passes $200 for the year.
# `.claude/rules/grounded-answers.md` rule 12 requires both numbers on the page, so
# without these tables no surface may print a total at all.
#
# Same promise as the tables above and for the same reasons -- a dated set, checked
# before anything is published, published by replacing the previous set entirely, and
# traceable to the exact bytes the Board served. What differs is the source's shape:
# these come from 3 undocumented per-filer services rather than from whole-file
# downloads, and all 3 answer HTTP 200 to several kinds of failure, which is why the
# checks in `alethical/pipeline/campaign_finance_filings.py` are the design rather
# than a safety net. Full reasoning:
# docs/architecture/campaign-finance-system-design.md §9 (Filed reports: where the
# official totals come from).


class CampaignFinanceFilingSnapshot(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One run of the Board's per-filer services, and the responses it kept.

    Unlike the 3 downloads, whose bytes are one file each, a run here makes about
    4,800 requests. Their bodies are kept as **one gzipped JSON Lines object per
    run**, each line carrying one response's own sha256 and its base64-encoded bytes,
    so a published figure traces to a line and that line's bytes can be proved to be
    the ones it was read from. One object rather than 4,800 because 4,800 tiny objects
    would cost more to store and to audit than the evidence is worth, and the
    per-response hash keeps the tracing exact either way.

    ``record_set_hash`` is the change detector, hashed over the parsed figures sorted,
    so a run that finds every filer unchanged publishes nothing. The archive's own
    hash cannot do that job: response bodies carry no ordering guarantee and the
    request timings differ every run.
    """

    __tablename__ = "cf_filing_snapshot"

    # The run's fetch window, not an instant. A run takes about 48 minutes, and an
    # amendment can land inside it, so the window is recorded rather than collapsed --
    # the same hazard §4.1 rules on for the downloads, with the same answer.
    fetch_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    fetch_completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    status: Mapped[CampaignFinanceSnapshotStatus] = mapped_column(
        SQLEnum(CampaignFinanceSnapshotStatus, name="cf_snapshot_status"),
        nullable=False,
    )
    record_set_hash: Mapped[Optional[str]] = mapped_column(String(64))
    # The calendar years asked for, and the 2-year election segments they resolve to.
    # Both are stored because they are not the same thing and the difference is a
    # trap: the route ignores its own `year` field, so the segment alone decides which
    # 2 years come back.
    years: Mapped[Optional[list]] = mapped_column(JSONB)
    segments: Mapped[Optional[list]] = mapped_column(JSONB)

    filer_count: Mapped[Optional[int]] = mapped_column(Integer)
    report_count: Mapped[Optional[int]] = mapped_column(Integer)
    filing_count: Mapped[Optional[int]] = mapped_column(Integer)
    figure_count: Mapped[Optional[int]] = mapped_column(Integer)
    # Filer-years we asked for and the Board returned no figures for. Consistent with
    # a filer that filed nothing, and **indistinguishable from asking the wrong
    # viewer**, which answers 200 with no table at all -- so this is a measured share
    # rather than a per-filer judgement, and a jump in it stops a release.
    filer_years_without_figures: Mapped[Optional[int]] = mapped_column(Integer)
    reported_contributions_sum: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(20, 4)
    )
    measurements: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    validation_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    error_text: Mapped[Optional[str]] = mapped_column(Text)
    ingestion_run_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("ingestion_run.id")
    )

    # The archive. Folded onto this row rather than given its own table, because there
    # is exactly one archive per run -- unlike the downloads, where one body serves
    # many reshuffled fetches of the same records and the split earns itself.
    object_key: Mapped[Optional[str]] = mapped_column(Text)
    compressed_hash: Mapped[Optional[str]] = mapped_column(String(64))
    compressed_byte_size: Mapped[Optional[int]] = mapped_column(BigInteger)
    compression: Mapped[str] = mapped_column(String(20), nullable=False, default="gzip")
    response_count: Mapped[Optional[int]] = mapped_column(Integer)
    mirrored_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index(
            "uq_cf_filing_snapshot_record_set_hash",
            "record_set_hash",
            unique=True,
            postgresql_where=text("record_set_hash IS NOT NULL"),
        ),
        Index("ix_cf_filing_snapshot_status", "status"),
    )


class CampaignFinanceFilingCurrentSnapshot(TimestampMixin, Base):
    """A single row naming the live filings snapshot. One row, forever.

    Exists for the same reason ``cf_current_release`` does: publishing takes
    ``SELECT ... FOR UPDATE`` on it and refuses a candidate whose fetch window opened
    before the live one's, because a rule limiting how many snapshots are published
    limits quantity and says nothing about age.
    """

    __tablename__ = "cf_filing_current"

    id: Mapped[bool] = mapped_column(
        Boolean, primary_key=True, default=True, server_default=text("true")
    )
    snapshot_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("cf_filing_snapshot.id")
    )

    __table_args__ = (CheckConstraint("id", name="single_row"),)


class CampaignFinanceFiler(Base):
    """One registered filer, as the Board's nightly directory lists them.

    **The 3 lists are not the same width.** A candidate row carries 11 columns
    including party, office sought and district; a party-unit row and a
    committee-or-fund row carry 4 -- name, registration number, registration date and
    termination date. So ``party``, ``office`` and ``district`` are legitimately empty
    for two of the three kinds rather than missing, and nothing may read their absence
    as a gap to fill.

    Nothing human may live here, for the same reason as the row tables above: the set
    is rebuilt on every run, so anything stored here is destroyed silently. A person's
    checked link to a legislator lives in ``legislator_campaign_committee``, keyed on
    the registration number, which is durable across every snapshot.

    The 2 timestamps that do live here are the source's, not a person's. A filer the
    Board's current register no longer lists is **retained** from the previous snapshot
    rather than dropped (D1 on
    [#2344](https://github.com/alethical-org/alethical/issues/2344)), and its rows
    carry the day the Board answered about it (``captured_at``) and the snapshot whose
    run captured it (``retained_from_snapshot_id``), so a page never dates a retained
    figure to today and every figure still traces to the archive holding its response.
    """

    __tablename__ = "cf_filer"

    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cf_filing_snapshot.id", ondelete="CASCADE"), primary_key=True
    )
    registration_number: Mapped[str] = mapped_column(String(20), primary_key=True)
    kind: Mapped[CampaignFinanceFilerKind] = mapped_column(
        SQLEnum(CampaignFinanceFilerKind, name="cf_filer_kind"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    candidate_name: Mapped[Optional[str]] = mapped_column(Text)
    party: Mapped[Optional[str]] = mapped_column(String(20))
    office: Mapped[Optional[str]] = mapped_column(String(60))
    district: Mapped[Optional[str]] = mapped_column(String(20))
    registration_date: Mapped[Optional[date]] = mapped_column(Date)
    # Registration-level, and the reason a year can be empty for a reason none of the
    # other display states describes (§7's fifth state, a closed committee).
    termination_date: Mapped[Optional[date]] = mapped_column(Date)
    # The Board's own flag. **Not a synonym for "sitting legislator"** -- only 198 of
    # 209 flagged rows are legislative seats and 5 sitting members have no flagged
    # live filer in their own seat -- so it is stored as the Board's claim and never
    # read as ours (§9.7).
    is_incumbent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # When the Board answered about this filer: the run's fetch-completion time for a
    # filer read in this snapshot's own run, copied forward unchanged for a retained
    # one. NULL only on rows written before the column existed, which read as their
    # snapshot's fetch-completion time.
    captured_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # NULL for a filer the Board's register listed in this snapshot's own run. Set to
    # the snapshot whose run captured the filer when it is retained from a previous
    # snapshot, which is the one fact that says "no longer on the register".
    retained_from_snapshot_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("cf_filing_snapshot.id", ondelete="SET NULL")
    )
    # Where the termination date came from: ``register`` for a date the Board's
    # current list carried, ``recent-terminations-list:<snapshot id>`` for one read
    # from the Board's recent-terminations list in the run whose archive holds that
    # list. A retained row keeps the source it had. NULL when there is no date.
    termination_source: Mapped[Optional[str]] = mapped_column(String(80))


class CampaignFinanceFilingReport(Base):
    """One report as the Board's own catalogue lists it.

    Keyed ``(snapshot_id, row_number)`` rather than on the report's apparent natural
    key, because nothing establishes that a filer cannot list two reports of the same
    type in the same year, and a unique constraint asserting otherwise would stop a
    release over a claim we never measured. Nothing here needs uniqueness: every read
    asks whether a filer-year has *any* report, or whether *any* of them is a
    special-election one.

    ``TerminationDate`` is deliberately absent. The catalogue copies it onto every
    report row, including reports filed years earlier -- read as "this report
    terminated the committee" it is wrong on 15 of one filer's 16 rows -- so it is
    stored once per filer on ``cf_filer`` and never per report.
    """

    __tablename__ = "cf_filing_report"

    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cf_filing_snapshot.id", ondelete="CASCADE"), primary_key=True
    )
    row_number: Mapped[int] = mapped_column(Integer, primary_key=True)
    registration_number: Mapped[str] = mapped_column(String(20), nullable=False)
    filing_year: Mapped[int] = mapped_column(Integer, nullable=False)
    report_type: Mapped[str] = mapped_column(String(8), nullable=False)
    report_name: Mapped[Optional[str]] = mapped_column(Text)
    # The period's end, served as a clean value. Nothing needs a date parsed out of a
    # label to know when a period ended. No period *start* is served anywhere, which
    # is why §7 forbids hardcoding 1 January.
    cut_off_date: Mapped[Optional[date]] = mapped_column(Date)
    # A candidate in a special election files a whole second report series, and the
    # totals service returns only the regular one. This flag is what tells a
    # reconciliation that came out negative apart from a new fault.
    special_election: Mapped[bool] = mapped_column(Boolean, nullable=False)
    # The highest amendment index after deduplicating, which is the effective version
    # (§9.6). Deduplicating matters: one report's list reads ['1','0','1','0'].
    # Nullable, and NULL means "the catalogue carries no amendment record for this
    # report" rather than "this report was never amended". Ordinary on old reports: 5
    # of filer 20008's 64 reports serve no list, all from 2004, 2006 and 2007. Storing
    # 0 would assert the original version is effective, and §9.4 is explicit that a
    # missing marker in an older year means the document is unavailable.
    effective_amendment_index: Mapped[Optional[int]] = mapped_column(Integer)
    amendment_count: Mapped[Optional[int]] = mapped_column(Integer)
    # When the Board received this report's effective version, read off the line the
    # document prints as "Received by the Board July 24, 2026" (#1670). The catalogue
    # serves no filing date at all, so this arrives from a separate document read and is
    # NULL on a freshly loaded snapshot.
    #
    # NULL is the ordinary answer and has 3 causes, none of which is "not filed": the
    # Board serves no document before 2023 for most reports, it answers HTTP 200 with an
    # HTML page when it will not serve one, and some documents it does serve are scans
    # with no readable text (SS 9.4). **Nothing may fill this from ``cut_off_date``** --
    # a period end relabelled as a filing date is a fabricated fact about a named
    # committee, which is the whole reason #1670 was filed rather than closed inline.
    #
    # An amended report's date is the amendment's own: filer 16807's 2026 pre-primary
    # reads 24 Jul 2026 at index 0 and 10 Aug 2026 at index 1. This column carries the
    # effective version's date, matching ``effective_amendment_index`` beside it.
    filed_date: Mapped[Optional[date]] = mapped_column(Date)

    __table_args__ = (
        Index(
            "ix_cf_filing_report_filer_year",
            "snapshot_id",
            "registration_number",
            "filing_year",
        ),
    )


class CampaignFinanceFiling(UUIDPrimaryKeyMixin, Base):
    """One filer's own reported figures for one calendar year.

    Called a filing because that is what it is: every report in a Minnesota calendar
    year restates everything since 1 January, so the year's most recent report *is*
    the year, and these are that report's figures with its amendments already
    resolved by the Board.

    ``reported_through`` is the figure's coverage end and it is load-bearing rather
    than decorative: members sit on two different filing calendars, so on any day in
    2026 one member's part-year total sits beside another member's blank, and §7
    forbids ranking or totalling members for the current year because of it. This
    column is what makes that enforceable per figure instead of per page.
    """

    __tablename__ = "cf_filing"

    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cf_filing_snapshot.id", ondelete="CASCADE"), nullable=False
    )
    registration_number: Mapped[str] = mapped_column(String(20), nullable=False)
    filer_kind: Mapped[CampaignFinanceFilerKind] = mapped_column(
        SQLEnum(CampaignFinanceFilerKind, name="cf_filer_kind"), nullable=False
    )
    filing_year: Mapped[int] = mapped_column(Integer, nullable=False)
    # The 2-year window that was asked for. Kept because the route ignores its own
    # `year` field and answers from the segment alone, so the segment is the only
    # record of what was actually requested.
    segment_start: Mapped[int] = mapped_column(Integer, nullable=False)
    segment_end: Mapped[int] = mapped_column(Integer, nullable=False)
    # The block's heading exactly as served ("2025 - Election year", and for a
    # committee or fund in an odd year simply "2025"). Kept verbatim rather than
    # normalised, because the suffix differs by viewer and a parser that required it
    # would work on candidates and break on funds.
    block_heading: Mapped[str] = mapped_column(Text, nullable=False)
    reported_through: Mapped[Optional[date]] = mapped_column(Date)
    # Which response this year's figures were read from, and where that response sits
    # in the run's archive. Together they are the trace from a published number back
    # to the bytes behind it.
    response_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    archive_line: Mapped[int] = mapped_column(Integer, nullable=False)
    # Per filer-year provenance (#2344): when the Board answered these figures, and
    # the snapshot whose run read them when they were retained from an earlier copy
    # (the Board's route answered "Data not available" for a filer-year it had served
    # before, or the filer left the register). ``archive_line`` points into THAT
    # snapshot's archive. NULL on rows written before the columns existed, which read
    # as their own snapshot's fetch-completion time and as fresh.
    captured_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    retained_from_snapshot_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("cf_filing_snapshot.id", ondelete="SET NULL")
    )

    figures: Mapped[list["CampaignFinanceFilingFigure"]] = relationship(
        cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint(
            "snapshot_id",
            "registration_number",
            "filing_year",
            name="uq_cf_filing_snapshot_filer_year",
        ),
    )


class CampaignFinanceFilingFigure(Base):
    """One labelled money line of one filing.

    A row per line rather than a column per line, because the two filer kinds report
    different lines under different names -- a candidate committee 17 and a party unit
    or fund 16 -- and columns would be a mostly-empty union of both. ``line_key`` is
    ours and stable; ``label_as_served`` is the Board's own wording, kept because 3 of
    the labels carry a date inside them and that date is a fact about the figure.
    """

    __tablename__ = "cf_filing_figure"

    filing_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cf_filing.id", ondelete="CASCADE"), primary_key=True
    )
    line_key: Mapped[str] = mapped_column(String(48), primary_key=True)
    label_as_served: Mapped[str] = mapped_column(Text, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)


class CampaignFinanceRefreshState(Base):
    """What the daily campaign-money refresh has already handled (D3, #2344).

    A few keyed values rather than columns: the content hash of each of the Board's 6
    lists as of the last refresh that succeeded (``list:<action>``), when the last full
    totals refresh ran (``totals_last_full_refresh_at``), whether a money re-check is
    still owed after a publish and for which live release and snapshot
    (``recheck_pending``), which saved-page clearings are still owed
    (``clearing_pending``), and the run-wide lease every publication route takes
    (``full_run_lease``: owner token, purpose, ``acquired_at``, ``expires_at``; a row
    rather than an advisory lock because production's pooler runs in transaction mode).
    A value is written only after the work it describes succeeded, so a quarantined day
    is retried rather than forgotten. Nothing here is a fact about Minnesota; it is our
    own bookkeeping.
    """

    __tablename__ = "cf_refresh_state"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[dict | list | str] = mapped_column(JSONB, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CampaignFinanceStatedSplitStatus(enum.Enum):
    """Whether one committee-year's own filing agrees with the payments we hold.

    Four values, and the last two are both "no verdict" for reasons that must never be
    collapsed: one is Minnesota's gap and one is ours. A page that renders them the same
    would let a broken reader of ours silently withhold a working committee's figures,
    or accuse a named politician's filing of contradicting itself when the fault is
    entirely on our side (#1433).
    """

    # The filing's own stated itemized figure equals the payment rows we hold, so the
    # derived "money with no donor named" figure is honest and a split may be drawn.
    agrees = "agrees"
    # They differ. Money we are missing would otherwise land inside the derived figure
    # and become a positive claim that money had no donor, which is the one thing
    # `.claude/rules/grounded-answers.md` rule 12 exists to prevent. Under the
    # 12 Aug 2026 decision, where 2 official sources disagree we show both and say so.
    disagrees = "disagrees"
    # The comparison could not be made. The Board serves no report document before
    # 2023, serves none for several report kinds even inside the years it covers, and
    # answers HTTP 200 to every one of those refusals. Recorded as not checked rather
    # than as passed, which is what §9.9 exists to enforce.
    not_checked = "not_checked"
    # A document was served and read, and our own reader disagreed with figures we
    # already trust. The reader is wrong, so no claim is made about the data at all.
    reader_unproven = "reader_unproven"


class CampaignFinanceStatedSplit(Base):
    """One committee-year's filing compared against the payment rows we hold.

    **This is the only half of the reconciliation that can see our rows being short.**
    The other half compares our rows against the committee's reported *total* and so
    catches them being too big; a shortfall still fits inside a total and publishes
    silently. Only the filing's own statement of how much it itemized can see it, and
    that statement exists nowhere but inside the report document (§9.4).

    Keyed on the contributions snapshot because the verdict is about *those* rows. A new
    download replaces the rows, so every verdict about the old ones is void and goes
    with them -- which is what the cascade does. Nothing here is a fact about the
    committee that outlives our copy of its payments.

    Nothing is rebuilt from the document (§2.3). Two subtotals are read per schedule and
    the payments themselves still come from the bulk download.
    """

    __tablename__ = "cf_stated_split"

    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cf_snapshot.id", ondelete="CASCADE"), primary_key=True
    )
    registration_number: Mapped[str] = mapped_column(String(20), primary_key=True)
    filing_year: Mapped[int] = mapped_column(Integer, primary_key=True)

    # Which run of the Board's totals service proved the reader for this document.
    # Nullable, and NULL means the reader could not be proved here rather than that it
    # failed -- see ``self_test``.
    filings_snapshot_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("cf_filing_snapshot.id", ondelete="SET NULL")
    )
    status: Mapped[CampaignFinanceStatedSplitStatus] = mapped_column(
        SQLEnum(CampaignFinanceStatedSplitStatus, name="cf_stated_split_status"),
        nullable=False,
    )
    # Always populated, including on success, and written for a person to act on. The
    # reader-facing wording belongs to the page (`.claude/rules/grounded-answers.md`
    # rule 3); this is the developer-facing one.
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    # ``passed``, ``failed`` or ``not_available``. The third is real and is not a weak
    # pass: the Board's totals route serves no 2025 block at all for filer 18488, whose
    # 2025 report itemizes $2,300.00, so that document has nothing already-trusted to
    # be proved against.
    self_test: Mapped[Optional[str]] = mapped_column(String(20))

    # Which document was read, so a figure traces to one filing rather than to a year.
    report_type: Mapped[Optional[str]] = mapped_column(String(8))
    amendment_index: Mapped[Optional[int]] = mapped_column(Integer)
    # The period the stated figure runs to, which is what our rows are bounded by. A
    # year-end report and the calendar year coincide; a mid-year report does not, and
    # comparing a whole year of rows against a part-year filing would invent a gap.
    cut_off_date: Mapped[Optional[date]] = mapped_column(Date)
    document_hash: Mapped[Optional[str]] = mapped_column(String(64))
    document_byte_size: Mapped[Optional[int]] = mapped_column(Integer)

    # The filing's own figures. ``stated_itemized`` is the total column, cash plus
    # in-kind, because that is what our payment rows sum to; the cash column is kept
    # beside it because the self-test can only prove cash and because the two can be
    # short by different amounts -- filer 17709's 2025 filing is short $3,640.15 of cash
    # and $492.21 of in-kind.
    stated_itemized: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 4))
    stated_itemized_cash: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 4))
    stated_non_itemized: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 4))
    # Ours, bounded by ``cut_off_date``. A committee we hold no rows for is stored as
    # ``0`` rather than left NULL, because "the filing named $2,300.00 and we hold
    # nothing" is the sharpest case this check exists for and an absent number would
    # read as a year nobody looked at.
    ours_itemized: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 4))
    ours_itemized_cash: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 4))

    reader_identity: Mapped[Optional[str]] = mapped_column(String(64))

    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    __table_args__ = (Index("ix_cf_stated_split_status", "snapshot_id", "status"),)


class CampaignFinanceStatedSpendingStatus(enum.Enum):
    """Whether one committee-year's own filing agrees with the payments out we hold.

    The same 4 answers as ``cf_stated_split_status`` one table up, and a separate type
    rather than a shared one: "split" names the money-in question of named against
    unnamed donors, there is no split on the money-out side, and a shared Postgres type
    would tie either table's downgrade to the other's (#1645).
    """

    # The filing's own stated itemized money out equals the payment rows we hold.
    agrees = "agrees"
    # They differ. A shortfall makes a committee look like it spent less than it did,
    # under a real politician's name, with the state's own filing saying otherwise.
    # The 12 Aug 2026 decision establishes that where 2 official sources disagree we show both.
    disagrees = "disagrees"
    # The comparison could not be made: no document of this filing is stored, or the
    # catalogue serves no report, amendment index or cut-off date to bound it by.
    # Recorded as not checked rather than as passed, which is what §9.9 enforces.
    not_checked = "not_checked"
    # A document was read and our own reader disagreed with figures we already trust.
    # The reader is wrong, so no claim is made about the data at all.
    reader_unproven = "reader_unproven"


class CampaignFinanceStatedSpending(Base):
    """One committee-year's filed report compared against the payments out we hold.

    The money-out twin of ``cf_stated_split``, and until this table existed there was
    no money-out equivalent at all: the check had been run once, on 31 August 2026, and
    its 3,643 answers lived only in that run's terminal output (#1645).

    **Read from our own stored documents, never from the Board.** The money-in check
    fetches a document per committee-year, which is roughly 1,300 requests. #1501's
    keeper already stored every document those sweeps read, so this check reads
    ``cf_report_document`` instead and asks the Board for nothing. A committee-year with
    no stored document is ``not_checked``, which is the same honest gap as before.

    **Independent expenditures are a different file and are excluded on both sides.**
    Minnesota publishes what a committee spent for or against someone as its own
    download, and the Board's own report summary gives it its own line, so a comparison
    that looks for those payments in ``cf_expenditure_row`` invents a shortfall wherever
    a filer spends independently (§2.1).
    """

    __tablename__ = "cf_stated_spending"

    # Keyed on the EXPENDITURES snapshot, where the money-in table keys on the
    # contributions one, because the verdict is about those rows. A new download
    # replaces them and the cascade takes every verdict about the old ones with it.
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cf_snapshot.id", ondelete="CASCADE"), primary_key=True
    )
    registration_number: Mapped[str] = mapped_column(String(20), primary_key=True)
    filing_year: Mapped[int] = mapped_column(Integer, primary_key=True)

    # Which run of the Board's totals service proved the reader for this document.
    # NULL means the reader could not be proved here rather than that it failed.
    filings_snapshot_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("cf_filing_snapshot.id", ondelete="SET NULL")
    )
    status: Mapped[CampaignFinanceStatedSpendingStatus] = mapped_column(
        SQLEnum(CampaignFinanceStatedSpendingStatus, name="cf_stated_spending_status"),
        nullable=False,
    )
    # Always populated, including on success, and written for a person to act on. The
    # reader-facing wording belongs to the page (`.claude/rules/grounded-answers.md`
    # rule 3); this is the developer-facing one.
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    # ``passed``, ``failed`` or ``not_available``, exactly as on the money-in table.
    self_test: Mapped[Optional[str]] = mapped_column(String(20))

    # Which document was read, so a figure traces to one filing rather than to a year.
    report_type: Mapped[Optional[str]] = mapped_column(String(8))
    amendment_index: Mapped[Optional[int]] = mapped_column(Integer)
    # The period the stated figure runs to, which is what our rows are bounded by.
    cut_off_date: Mapped[Optional[date]] = mapped_column(Date)
    document_hash: Mapped[Optional[str]] = mapped_column(String(64))
    document_byte_size: Mapped[Optional[int]] = mapped_column(Integer)

    # The filing's own figures. ``stated_itemized`` is the schedules' **total** column
    # -- paid plus in-kind plus unpaid -- because that is what our expenditure rows'
    # ``amount`` sums to. ``stated_itemized_paid`` is the first column, kept beside it
    # because the Board's totals route reports paid and so the self-test can only prove
    # paid, and because the 2 differ on 533 of the filings measured (§2.1).
    stated_itemized: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 4))
    stated_itemized_paid: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 4))
    stated_non_itemized: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 4))
    # Ours, bounded by ``cut_off_date``. A committee we hold no rows for is stored as
    # ``0`` rather than left NULL, because "the filing itemized money out and we hold
    # nothing" is the sharpest case this check exists for and an absent number would
    # read as a year nobody looked at.
    ours_itemized: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 4))

    reader_identity: Mapped[Optional[str]] = mapped_column(String(64))

    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    __table_args__ = (Index("ix_cf_stated_spending_status", "snapshot_id", "status"),)


class CampaignFinanceReportDocument(TimestampMixin, Base):
    """One report document the Board served us, and where its bytes are kept.

    ``cf_stated_split`` records a document's sha256 and byte size and nothing else, so
    until this table existed the evidence behind a $1.5M disagreement was a hash of
    bytes nobody had. The Board answers HTTP 200 with an HTML page for the documents it
    will not serve and serves almost nothing before 2023 (§9.4), so a document read
    today may be unavailable tomorrow: keeping it is the only way a figure stays
    traceable (#1501).

    **Keyed on the document's own sha256, not on the filing it belongs to.** The key in
    the store is a content address, so a re-run that fetches the same document writes
    nothing, and an amendment that changes the bytes is a different row rather than an
    overwrite. Both are properties this table gets for free from that choice.

    The 4 provenance columns are what the object could not otherwise say about itself.
    They are deliberately duplicated from ``cf_stated_split`` rather than joined,
    because a verdict is keyed on the contributions snapshot and dies with it when a new
    download replaces those rows (§4.5 retains every body indefinitely, so the body must
    outlive the verdict). Should two filings ever serve byte-identical documents, this
    keeps the first one's provenance and the second's verdict still resolves by hash.
    """

    __tablename__ = "cf_report_document"

    # sha256 of the raw document bytes, which is exactly what cf_stated_split.
    # document_hash records, so a verdict resolves to its stored body by equality.
    document_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    object_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # Hash and size of the compressed object as stored, so the store can be audited
    # without decompressing. Same pair, same reason, as cf_snapshot_body.
    compressed_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    compressed_byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    compression: Mapped[str] = mapped_column(String(20), nullable=False, default="gzip")
    mirrored_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    registration_number: Mapped[str] = mapped_column(String(20), nullable=False)
    filing_year: Mapped[int] = mapped_column(Integer, nullable=False)
    report_type: Mapped[Optional[str]] = mapped_column(String(8))
    amendment_index: Mapped[Optional[int]] = mapped_column(Integer)
    # Which of the 2 report series this document belongs to. A candidate in a special
    # election files a whole second series (SS 9.5), so one committee can file 2 year-end
    # reports for the same year at the same amendment index, and the 4 columns above are
    # identical for both. On Minnesota's live catalogue, measured 1 Sep 2026, 7
    # filer-year-amendments carry both -- without this column one of each pair is
    # unstorable, and ``DocumentLibrary.body_for`` would answer a request for one series
    # with the other's document (#1886). That reader answers with the newest matching row
    # rather than asserting there is one, because the content-addressed key also makes a
    # reposted document a second row (#1937), so the column is what keeps the 2 series
    # apart and never what keeps the count at 1.
    #
    # NOT NULL with a false default. The 3,643 rows that predate the column ARE the
    # regular series: both paths that wrote them request it outright, selecting the report
    # with ``r.special_election IS FALSE`` and posting ``special_election=False``.
    special_election: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )

    __table_args__ = (
        Index(
            "ix_cf_report_document_filer_year",
            "registration_number",
            "filing_year",
        ),
    )


class CampaignFinanceRefundKind(enum.Enum):
    """Which of the 2 refund summaries the Board publishes each year."""

    candidate = "candidate"
    party_unit = "party_unit"


class CampaignFinanceRefundStatus(enum.Enum):
    """Where one refund summary sits in the snapshot-and-replace cycle (§4)."""

    fetched = "fetched"
    published = "published"
    superseded = "superseded"
    quarantined = "quarantined"


class CampaignFinanceRefundSummary(TimestampMixin, UUIDPrimaryKeyMixin, Base):
    """One year's Political Contribution Refund summary, as the Board printed it (#2147).

    Minnesota refunds a resident's gift to a state candidate or a party unit, and
    publishes what it refunded once a year as 2 PDFs and nothing else -- no CSV, no API,
    no data download. So this is the one campaign-finance source whose figures are read
    off a printed page, and the columns below record what that page said about itself so a
    figure can be traced back to it: which address served it, the sha256 of the bytes, the
    day we copied them, how many pages, and the totals the file printed for checking our
    own rows against.

    **The 3 columns ``object_key``, ``compressed_hash`` and ``mirrored_at`` are the whole
    contract for a new kind of stored body** (``docs/architecture/
    campaign-finance-system-design.md`` §4.5). The second-copy job reads which tables hold
    a body out of the schema rather than from a list (#1501), so naming them this way is
    what makes the Cloudflare R2 mirror cover these files from the day they ship, with no
    edit to that job.

    ``prints_cents`` is not decoration. The 2013 files print whole dollars -- ``$462``,
    not ``$462.00`` -- so the sum of their printed rows cannot equal their printed total,
    and a check that demanded equality would quarantine a file that is perfectly read.
    Recorded here so the check knows which arithmetic is available rather than inferring
    it each run.
    """

    __tablename__ = "cf_refund_summary"

    year: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[CampaignFinanceRefundKind] = mapped_column(
        SQLEnum(CampaignFinanceRefundKind, name="cf_refund_kind"), nullable=False
    )
    # The address exactly as the Board's own page linked it on the day of the run. Stored
    # rather than rebuilt from the year, because the set of published years has a hole in
    # it and the guessable 2016 address answers HTTP 200 with an error page.
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    # sha256 of the response bytes, never of extracted text: 2 readers extract one PDF 2
    # ways, and the bytes are what a reader would download.
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    object_key: Mapped[str] = mapped_column(Text, nullable=False)
    compressed_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    compressed_byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    compression: Mapped[str] = mapped_column(String(20), nullable=False, default="gzip")
    mirrored_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    # The day we copied these bytes, which is what a reader is shown beside a figure. A
    # date rather than an instant: it is a provenance label, not a measurement.
    fetched_on: Mapped[date] = mapped_column(Date, nullable=False)
    fetch_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    fetch_completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    page_count: Mapped[int] = mapped_column(Integer, nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    # Lines carrying money that could not be read, kept as a count here and in full in
    # ``validation_json``. Never 0 by assumption: the 2024 and 2025 party summaries each
    # print their largest unit's amount as ``###########`` because the number was wider
    # than its column, so the figure is genuinely absent from the file.
    unreadable_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    prints_cents: Mapped[bool] = mapped_column(Boolean, nullable=False)
    # The file's own grand total, for checking our rows against. Nullable because a count
    # is not always printed: the whole 2024 candidate summary publishes amounts and no
    # counts, and its totals do the same.
    printed_total_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2))
    printed_total_count: Mapped[Optional[int]] = mapped_column(Integer)

    status: Mapped[CampaignFinanceRefundStatus] = mapped_column(
        SQLEnum(CampaignFinanceRefundStatus, name="cf_refund_status"), nullable=False
    )
    # Every check this file was put through and what each one answered, including the
    # checks that were skipped and why. Stored rather than logged: a published figure's
    # defence is the record that somebody checked it.
    validation_json: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    ingestion_run_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("ingestion_run.id")
    )
    notes: Mapped[Optional[str]] = mapped_column(Text)

    __table_args__ = (
        # Re-fetching bytes we already hold reuses the snapshot instead of writing a
        # second one. Content-addressed the same way every other stored body here is.
        UniqueConstraint(
            "year", "kind", "content_hash", name="uq_cf_refund_summary_year_kind_hash"
        ),
        # One published file per year and kind, enforced by the database rather than by
        # the loader remembering: 2 published snapshots for one year would double every
        # figure on a person's page.
        Index(
            "uq_cf_refund_summary_published",
            "year",
            "kind",
            unique=True,
            postgresql_where=text("status = 'published'"),
        ),
    )


class CampaignFinanceRefundRow(Base):
    """One printed line of a refund summary, stored as printed (#2147).

    No timestamps and nothing a person decided, for the same reason as every other
    imported row table here: the set is replaced whenever the file is re-read, so
    anything stored here is destroyed silently (§4.4).

    **``contribution_count`` is nullable and that is a fact about Minnesota, not a gap in
    our reading.** The whole 2024 candidate summary publishes a refunded amount and no
    count, for every row and for its own totals. A reader is told the count was not
    published; nothing turns it into 0 (``.claude/rules/grounded-answers.md`` rule 12).

    ``office_sought`` keeps the office exactly as the line printed it, including 2023's
    lower-case ``House - 50a`` and 2015's doubled space in ``House -  5B``. ``office`` and
    ``district`` beside it are that same string split into the 2 fields the registered-filer
    directory uses, which is what the identity check in ``matched_registration_number``
    compares against. Storing both means the settled form never replaces the printed one.
    """

    __tablename__ = "cf_refund_row"

    summary_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cf_refund_summary.id", ondelete="CASCADE"), primary_key=True
    )
    # 1-based within the file, in printed order. The pair traces a displayed figure to a
    # line of one dated copy of one PDF, and is explicitly not an identity across copies.
    row_number: Mapped[int] = mapped_column(Integer, primary_key=True)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    # The candidate or party unit exactly as the line named them. The identity check
    # compares this character for character against the register's candidate name, so
    # nothing may tidy it.
    printed_name: Mapped[str] = mapped_column(Text, nullable=False)
    printed_line: Mapped[str] = mapped_column(Text, nullable=False)
    office_sought: Mapped[Optional[str]] = mapped_column(Text)
    office: Mapped[Optional[str]] = mapped_column(String(60))
    district: Mapped[Optional[str]] = mapped_column(String(20))
    # The row's own party code where the file prints one (2024 and 2025), otherwise the
    # heading its section sits under. Both are the file's claim about this row.
    party: Mapped[Optional[str]] = mapped_column(String(40))
    section_heading: Mapped[Optional[str]] = mapped_column(Text)
    contribution_count: Mapped[Optional[int]] = mapped_column(Integer)
    # 2 decimals, because that is what these files print. Every other money column here is
    # numeric(18,4) because those downloads print 4; matching the source rather than the
    # sibling is what keeps a stored figure equal to the printed one.
    refunded_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)

    # --- The identity check, and its basis -----------------------------------------
    #
    # A refund row names a candidate and an office and never a registration number, so it
    # reaches a person only through a committee that person has already confirmed as
    # theirs (§5). All 3 of the columns below must agree with the register for
    # ``matched_registration_number`` to be set, and a row failing any of them stays
    # unattached and is served on nobody's page. There is no fuzzy matching here and no
    # attaching by name alone: a wrong link publishes real money under the wrong person's
    # photograph and nothing downstream would notice (§5.1).
    matched_registration_number: Mapped[Optional[str]] = mapped_column(String(20))
    name_evidence: Mapped[Optional[str]] = mapped_column(String(30))
    register_verdict: Mapped[Optional[str]] = mapped_column(String(30))
    party_agreement: Mapped[Optional[str]] = mapped_column(String(30))
    # Which registered-filer directory the check read. Recorded because that set is
    # replaced on every filings run, so "these agreed" is a fact about a moment.
    matched_against_filing_snapshot_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        # Named explicitly: the metadata convention would generate a 68-character
        # identifier, and Postgres truncates at 63.
        ForeignKey(
            "cf_filing_snapshot.id",
            ondelete="SET NULL",
            name="fk_cf_refund_row_filing_snapshot",
        )
    )
    matched_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index(
            "ix_cf_refund_row_match",
            "matched_registration_number",
            "summary_id",
        ),
    )


class CampaignFinanceRefundNotPublished(TimestampMixin, Base):
    """A year and kind the Board publishes no refund summary for (#2147).

    **Recorded rather than left as an absence, because 2 different facts otherwise look
    identical**: Minnesota published nothing for that year, and we have not loaded it yet.
    A page may say the first and must never say the first when only the second is known
    (``.claude/rules/grounded-answers.md`` rule 12, missing versus zero).

    2016 is the row this exists for. It is linked nowhere on the Board's page, and its
    guessable address answers **HTTP 200** with 30 KB of the Board's HTML shell whose only
    heading reads "This page is not available" -- the same failure §4.6 records against the
    lobbying page behind our largest published figure. So the status code is stored beside
    what the bytes actually were, and neither alone is read as an answer.
    """

    __tablename__ = "cf_refund_not_published"

    year: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[CampaignFinanceRefundKind] = mapped_column(
        SQLEnum(CampaignFinanceRefundKind, name="cf_refund_kind"), primary_key=True
    )
    # The address we asked, so the answer below is checkable.
    url: Mapped[str] = mapped_column(Text, nullable=False)
    observed_on: Mapped[date] = mapped_column(Date, nullable=False)
    # What the address answered. A status code decides nothing here, which is the point:
    # 200 with an error page is the shape this catches.
    http_status: Mapped[Optional[int]] = mapped_column(Integer)
    served_media_type: Mapped[Optional[str]] = mapped_column(String(120))
    byte_size: Mapped[Optional[int]] = mapped_column(BigInteger)
    # Why we concluded nothing was published, in words a person can check.
    reason: Mapped[str] = mapped_column(Text, nullable=False)


class FCCSourceBody(TimestampMixin, Base):
    """Immutable FCC response bytes, covered by the existing source-file mirror."""

    __tablename__ = "fcc_source_body"
    content_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    object_key: Mapped[str] = mapped_column(Text, nullable=False)
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    compressed_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    compressed_byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    compression: Mapped[str] = mapped_column(String(20), default="gzip", nullable=False)
    mirrored_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class FCCScan(UUIDPrimaryKeyMixin, Base):
    """A bounded collection attempt; incomplete listings never imply absence."""

    __tablename__ = "fcc_scan"
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    stations: Mapped[list] = mapped_column(JSONB, nullable=False)
    counts: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)


class FCCObservation(Base):
    """What one scan saw, including failed folders and downloads."""

    __tablename__ = "fcc_observation"
    scan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("fcc_scan.id"), primary_key=True
    )
    url: Mapped[str] = mapped_column(Text, primary_key=True)
    facility_id: Mapped[str] = mapped_column(String(20), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    content_hash: Mapped[Optional[str]] = mapped_column(
        ForeignKey("fcc_source_body.content_hash")
    )
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    error: Mapped[Optional[str]] = mapped_column(Text)
    __table_args__ = (
        Index("ix_fcc_observation_status", "scan_id", "status"),
        # The newest folder or file outcome for 1 station, without reading every
        # scan's rows (migration 0083).
        Index(
            "ix_fcc_observation_station_folder",
            "facility_id",
            "url",
            text("observed_at DESC"),
            text("scan_id DESC"),
            postgresql_include=["status"],
            postgresql_where=text("kind = 'folder'"),
        ),
        Index(
            "ix_fcc_observation_station_file_outcome",
            "facility_id",
            text("(details ->> 'file_id')"),
            text("observed_at DESC"),
            text("scan_id DESC"),
            postgresql_include=["status"],
            postgresql_where=text(
                "kind = 'file' AND status IN ('stored', 'failed', 'unavailable') "
                "AND (details ->> 'file_id') IS NOT NULL"
            ),
        ),
        # The collector's per-file reads of the files a scan listed: the newest
        # download attempt, and the newest baseline and first listing (0086).
        Index(
            "ix_fcc_observation_file_attempt",
            "facility_id",
            text("(details ->> 'file_id')"),
            text("observed_at DESC"),
            postgresql_where=text(
                "kind = 'file' AND status NOT IN ('unchanged', 'deferred')"
            ),
        ),
        Index(
            "ix_fcc_observation_file_history",
            "facility_id",
            text("(details ->> 'file_id')"),
            text("observed_at DESC"),
            text("scan_id DESC"),
            postgresql_where=text("kind = 'file'"),
        ),
    )


class FCCDocument(Base):
    """A source document version, distinct from an invoice or purchase."""

    __tablename__ = "fcc_document"
    facility_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    file_id: Mapped[str] = mapped_column(Text, primary_key=True)
    content_hash: Mapped[str] = mapped_column(
        ForeignKey("fcc_source_body.content_hash"), primary_key=True
    )
    call_sign: Mapped[str] = mapped_column(String(30), nullable=False)
    folder_id: Mapped[str] = mapped_column(Text, nullable=False)
    folder_path: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    year: Mapped[Optional[int]] = mapped_column(Integer)
    uploaded_at: Mapped[Optional[str]] = mapped_column(Text)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_downloaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    __table_args__ = (Index("ix_fcc_document_station_year", "facility_id", "year"),)


class FCCExtraction(Base):
    """Draft page-grounded readings, never automatically published amounts."""

    __tablename__ = "fcc_extraction"
    content_hash: Mapped[str] = mapped_column(
        ForeignKey("fcc_source_body.content_hash"), primary_key=True
    )
    version: Mapped[str] = mapped_column(String(80), primary_key=True)
    document_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    facts: Mapped[list] = mapped_column(JSONB, nullable=False)
    errors: Mapped[list] = mapped_column(JSONB, nullable=False)
    attempts: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    __table_args__ = (
        Index("ix_fcc_extraction_facts", "facts", postgresql_using="gin"),
    )


# Every non-ASCII character whose casefold holds an ASCII character (ß -> ss,
# ﬁ -> fi, the Kelvin sign -> k), as a regular-expression class. Station-file
# name search reads the few pages holding one from ix_fcc_page_casefold_expansion,
# whose predicate is this exact pattern (migration 0115 copies it).
FCC_CASEFOLD_EXPANSION_PATTERN = (
    "[\u00df\u0130\u0149\u017f\u01f0\u1e96\u1e97\u1e98\u1e99\u1e9a\u1e9e"
    "\u212a\ufb00\ufb01\ufb02\ufb03\ufb04\ufb05\ufb06]"
)


class FCCPage(Base):
    __tablename__ = "fcc_page"
    content_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    version: Mapped[str] = mapped_column(String(80), primary_key=True)
    page: Mapped[int] = mapped_column(Integer, primary_key=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    method: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    error: Mapped[Optional[str]] = mapped_column(Text)
    __table_args__ = (
        ForeignKeyConstraint(
            ["content_hash", "version"],
            ["fcc_extraction.content_hash", "fcc_extraction.version"],
        ),
        Index(
            "ix_fcc_page_text",
            text,
            postgresql_using="gin",
            postgresql_ops={"text": "gin_trgm_ops"},
        ),
        Index(
            "ix_fcc_page_casefold_expansion",
            "content_hash",
            postgresql_where=text.op("~")(
                literal_column(f"'{FCC_CASEFOLD_EXPANSION_PATTERN}'")
            ),
        ),
    )


class FCCExpenseLink(UUIDPrimaryKeyMixin, Base):
    """Reviewed links retain the finance evidence even after source refresh."""

    __tablename__ = "fcc_expense_link"
    content_hash: Mapped[str] = mapped_column(
        ForeignKey("fcc_source_body.content_hash"), nullable=False
    )
    extraction_version: Mapped[str] = mapped_column(String(80), nullable=False)
    source_dataset: Mapped[str] = mapped_column(String(40), nullable=False)
    source_snapshot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False
    )
    source_content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    source_row: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    evidence: Mapped[str] = mapped_column(Text, nullable=False)
    reviewed_by: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    __table_args__ = (
        UniqueConstraint(
            "content_hash",
            "extraction_version",
            "source_dataset",
            "source_snapshot_id",
            "source_row_number",
        ),
        CheckConstraint(
            "status IN ('suggested', 'accepted', 'rejected')", name="fcc_link_status"
        ),
        CheckConstraint(
            "status = 'suggested' OR length(trim(reviewed_by)) > 0 AND reviewed_by IS NOT NULL",
            name="fcc_link_review",
        ),
        CheckConstraint("length(trim(evidence)) > 0", name="fcc_link_evidence"),
        ForeignKeyConstraint(
            ["content_hash", "extraction_version"],
            ["fcc_extraction.content_hash", "fcc_extraction.version"],
        ),
    )


class PublishedSourceCopy(TimestampMixin, Base):
    """Our own copy of one document that Alethical's published writing cites.

    Every research piece and guide ends in a sources block whose whole promise is
    that a reader can go and check the record themselves. Minnesota can take that
    away without anything looking wrong: on 27 August 2026 the Board replaced its
    *Political Party Unit Handbook* in place 4 hours after a guide quoting it
    posted, and 2 quoted sentences vanished from the served copy
    ([#1798](https://github.com/alethical-org/alethical/issues/1798)); the same day
    the lobbying page behind our largest published figure started answering HTTP
    200 with a page reading "This page is not available"
    ([#1802](https://github.com/alethical-org/alethical/issues/1802)).

    **One row per version, not per address.** The primary key is the address plus
    the sha256 of the bytes it served, so a document the Board replaces becomes a
    second row beside the first rather than an overwrite, and the copy a figure was
    published from survives the replacement. That is the same choice
    ``cf_report_document`` makes and for the same reason
    (``docs/architecture/campaign-finance-system-design.md`` §4.5, where the
    downloaded files live and for how long).

    ``object_key`` is deliberately **not** unique here, unlike on
    ``cf_report_document``: 2 addresses may serve byte-identical documents, and the
    key is a hash of the bytes, so they share one object honestly.

    The 3 columns named ``object_key``, ``compressed_hash`` and ``mirrored_at`` are
    what makes the second copy cover this table from the day it ships. That job
    reads which tables hold a stored body out of the schema rather than from a list
    (#1501), so nothing in it needs editing for this to be protected.
    """

    __tablename__ = "published_source_copy"

    # The address as our published writing cites it, character for character. A
    # different address serving the same document is a different citation, because
    # what we promise a reader is that *this* link shows them the record.
    url: Mapped[str] = mapped_column(Text, primary_key=True)
    # sha256 of the response bytes, never of decoded text: the bytes are what the
    # reader would download, and decoding one document 2 ways would hash 2 ways.
    content_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    object_key: Mapped[str] = mapped_column(Text, nullable=False)
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # Hash and size of the compressed object as stored, so the store can be audited
    # without decompressing. Same pair, same reason, as cf_snapshot_body.
    compressed_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    compressed_byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    compression: Mapped[str] = mapped_column(String(20), nullable=False, default="gzip")
    mirrored_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    # What the server called it. Recorded because it is informative and never
    # trusted: the address that answered 200 with an error page in place of a PDF
    # called itself text/html, and an address that lied about the type would be
    # caught by reading the bytes, not this column.
    media_type: Mapped[Optional[str]] = mapped_column(String(120))
    # Which pieces cite this address, by file name, as of the last time a run saw
    # it. A record of who depends on the document, so a person told the document
    # changed knows which published page is affected.
    cited_by: Mapped[str] = mapped_column(Text, nullable=False)
    # The last time Minnesota's own copy still hashed to this row. NULL means the
    # copy was stored and has not been re-read since. ``created_at`` is when we
    # first held these bytes, which for the first row of an address is the closest
    # thing we have to when we started citing it.
    last_confirmed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )

    # No index on ``url`` alone: it is the first column of the primary key, so the
    # primary key's own index already answers "every version we hold of this
    # address" without a second one to keep.


# --- Lobbying: principal expenditures ----------------------------------------
#
# Minnesota's lobbying disclosure, from the Board's lobbying downloads page —
# a different landing page and a different filing cycle (annual, due 15 March)
# from the campaign-finance downloads above, so it is its own snapshot-and-replace
# pipeline (`alethical/pipeline/lobbying_expenditures.py`) rather than a 4th slot
# in `cf_release`, whose 3-named-columns shape deliberately cannot grow one.
# Same rules as the campaign-finance tables, for the same reasons: a dated set,
# checked before anything is published, published by replacing the previous set
# entirely, and traceable to the exact bytes the Board served. Source measurements:
# docs/architecture/campaign-finance-system-design.md §2.2 (Lobbying).
#
# The published figure this data exists to check: *The Money Only Goes One Way*
# states $886 million across 3,056 organisations, spending years 2015–2025, summed
# from this file's `Total spent` column (issue #1862).


class LobbyingExpenditureSnapshot(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One distinct set of principal-expenditure records, and the bytes they came in.

    The same two hashes as ``cf_snapshot``, with the same jobs: ``content_hash``
    is the sha256 of the response bytes we kept and identifies the retained
    object; ``record_set_hash`` is order-independent over the records and is the
    change detector. This export returned byte-identical files on 2 downloads a
    minute apart on 31 Aug 2026 — unlike the shuffling campaign-finance exports —
    but 2 fetches of 1 file are not a property of the source, so the record-set
    hash still decides.

    The body columns are folded onto this row rather than split into a body
    table, the way ``cf_filing_snapshot`` does it and for the same reason: there
    is exactly one 1.5 MB body per snapshot. Naming ``object_key``,
    ``compressed_hash`` and ``mirrored_at`` is what gets the object mirrored to
    the second store from the day this ships (#1501).

    The fetch window lives here because there is no release table for it to live
    on: one dataset means the snapshot is the release, and ``publish()`` compares
    windows to refuse replacing newer data with older data.
    """

    __tablename__ = "lobbying_expenditure_snapshot"

    # Signed integer, as text. The file we want is NEGATIVE (-728390027), so a
    # `\d+` pattern silently resolves a different address (§2.1, §2.2).
    download_id: Mapped[str] = mapped_column(String(32), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    content_disposition_filename: Mapped[Optional[str]] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    record_set_hash: Mapped[Optional[str]] = mapped_column(String(64))
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    fetch_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    fetch_completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    row_count: Mapped[Optional[int]] = mapped_column(Integer)
    column_names: Mapped[Optional[list]] = mapped_column(JSONB)
    status: Mapped[CampaignFinanceSnapshotStatus] = mapped_column(
        SQLEnum(CampaignFinanceSnapshotStatus, name="cf_snapshot_status"),
        nullable=False,
    )

    # The measurements validation compares a candidate against, kept on the
    # snapshot rather than recomputed from rows so a superseded set's rows can be
    # pruned without losing the ability to check the next download.
    total_spent_sum: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 4))
    negative_amount_sum: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 4))
    distinct_row_count: Mapped[Optional[int]] = mapped_column(Integer)
    distinct_entity_count: Mapped[Optional[int]] = mapped_column(Integer)
    # How many (Entity ID, Report Year) pairs appear more than once: 0 on every
    # measured file, and a duplicate would double a principal's year wherever
    # rows are summed per principal, so growth here quarantines.
    duplicate_entity_year_count: Mapped[Optional[int]] = mapped_column(Integer)
    # Rows where `Total spent` is not the sum of the 5 type columns (blank read
    # as 0; rows with every money cell blank skipped). 0 on every measured file,
    # and the published figure sums `Total spent`, so drift here quarantines.
    total_mismatch_count: Mapped[Optional[int]] = mapped_column(Integer)
    # Whether the file still maps each Entity ID to exactly 1 principal name and
    # back. Both 0 on every measured file. The research piece's method inset
    # leans on this being true of the records it described.
    entity_ids_with_multiple_names_count: Mapped[Optional[int]] = mapped_column(Integer)
    names_with_multiple_entity_ids_count: Mapped[Optional[int]] = mapped_column(Integer)
    rows_by_report_year: Mapped[Optional[dict]] = mapped_column(JSONB)
    blank_counts_by_column: Mapped[Optional[dict]] = mapped_column(JSONB)
    malformed_quote_record_count: Mapped[Optional[int]] = mapped_column(Integer)

    validation_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    error_text: Mapped[Optional[str]] = mapped_column(Text)

    # The retained body. Written only after the upload is read back and verified,
    # because a row pointing at a missing object destroys the evidence it claims.
    object_key: Mapped[Optional[str]] = mapped_column(Text, unique=True)
    compressed_hash: Mapped[Optional[str]] = mapped_column(String(64))
    compressed_byte_size: Mapped[Optional[int]] = mapped_column(BigInteger)
    compression: Mapped[str] = mapped_column(String(20), nullable=False, default="gzip")
    mirrored_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        # The real identity of the data. Partial, because an unparseable download
        # has no record set and more than one of those can be retained.
        Index(
            "uq_lobbying_expenditure_snapshot_record_set_hash",
            "record_set_hash",
            unique=True,
            postgresql_where=text("record_set_hash IS NOT NULL"),
        ),
        Index("ix_lobbying_expenditure_snapshot_status", "status"),
    )


class LobbyingExpenditureRow(Base):
    """One record of the "Principal expenditures - 2009 - Present" download.

    9 source columns, mirrored one for one, and nothing else — the same rules as
    the campaign-finance row tables above, for the same measured reasons: the
    primary key is ``(snapshot_id, row_number)`` with ``row_number`` the 1-based
    CSV record number, money is ``numeric(18,4)``, ``entity_id`` stays text
    exactly as printed, blank becomes NULL and never an invented 0 — 48 rows on
    the 31 Aug 2026 file carry no amounts at all, which is "not reported", not
    "spent nothing" (`.claude/rules/grounded-answers.md` rule 12). No timestamps,
    and nothing human may live here: the published set is rebuilt on every load.

    ``report_year`` is the calendar year the money was SPENT, not the year the
    report was filed — the Board's Lobbying Handbook says so 4 times, and §2.2
    records the measurement. The 4-way type split only begins in 2024; earlier
    years carry only the PUC and General columns.
    """

    __tablename__ = "lobbying_expenditure_row"

    # The foreign keys in this block carry explicit names because the naming
    # convention's fk_<table>_<column>_<referred table> exceeds Postgres's
    # 63-character identifier cap with these table names, and a truncated name
    # would make the migration and the models disagree.
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "lobbying_expenditure_snapshot.id",
            ondelete="CASCADE",
            name="fk_lobbying_expenditure_row_snapshot",
        ),
        primary_key=True,
    )
    row_number: Mapped[int] = mapped_column(Integer, primary_key=True)

    principal: Mapped[Optional[str]] = mapped_column(Text)  # Principal
    entity_id: Mapped[Optional[str]] = mapped_column(Text)  # Entity ID
    report_year: Mapped[Optional[int]] = mapped_column(Integer)  # Report Year
    puc_lobbying_amount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(18, 4)
    )  # PUC lobbying amount
    legislative_lobbying_amount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(18, 4)
    )  # Legislative lobbying amount
    administrative_lobbying_amount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(18, 4)
    )  # Administrative lobbying amount
    mgu_lobbying_amount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(18, 4)
    )  # MGU lobbying amount
    general_lobbying_amount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(18, 4)
    )  # General lobbying amount
    total_spent: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(18, 4)
    )  # Total spent

    __table_args__ = (
        Index("ix_lobbying_expenditure_row_entity", "entity_id", "report_year"),
    )


class LobbyingExpenditureCurrentSnapshot(TimestampMixin, Base):
    """A single row naming the live lobbying snapshot. One row, forever.

    Exists for the same reason ``cf_current_release`` does: publishing takes
    ``SELECT ... FOR UPDATE`` on it, re-reads the candidate inside the lock, and
    refuses a candidate whose fetch window opened before the live one's, because
    a rule limiting how many snapshots are published limits quantity, not age.
    """

    __tablename__ = "lobbying_expenditure_current"

    id: Mapped[bool] = mapped_column(
        Boolean, primary_key=True, default=True, server_default=text("true")
    )
    snapshot_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey(
            "lobbying_expenditure_snapshot.id",
            name="fk_lobbying_expenditure_current_snapshot",
        )
    )

    __table_args__ = (CheckConstraint("id", name="single_row"),)


class LobbyingExpenditureFetchObservation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One row per download, append-only, whether or not anything changed.

    The same job as ``cf_fetch_observation``: it makes "the file was confirmed
    current on this date" a recorded fact rather than an assumption, which is
    what a freshness date has to stand on, and it keeps each download's own byte
    hash and size even when the bytes were already on file.
    """

    __tablename__ = "lobbying_fetch_observation"

    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "lobbying_expenditure_snapshot.id",
            name="fk_lobbying_fetch_observation_snapshot",
        ),
        nullable=False,
    )
    ingestion_run_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("ingestion_run.id")
    )
    download_id: Mapped[str] = mapped_column(String(32), nullable=False)
    requested_url: Mapped[str] = mapped_column(Text, nullable=False)
    final_url: Mapped[Optional[str]] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_headers: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    reused_existing_snapshot: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )

    __table_args__ = (Index("ix_lobbying_fetch_observation_started", "started_at"),)


# --- Lobbying: current registrations and coherent paired releases ------------


class LobbyistSnapshot(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One copy of the active list, retaining only its public names and links.

    Source contacts never reach this table or object storage. Hash and byte count
    identify the response; record_set_hash identifies the retained safe fields.
    Each fetch gets its own row so a repeated file still has a real copy date.
    """

    __tablename__ = "lobbyist_snapshot"
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    download_id: Mapped[str] = mapped_column(String(32), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    record_set_hash: Mapped[Optional[str]] = mapped_column(String(64))
    fetch_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    fetch_completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    association_count: Mapped[int] = mapped_column(Integer, nullable=False)
    unparsed_association_count: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[CampaignFinanceSnapshotStatus] = mapped_column(
        SQLEnum(CampaignFinanceSnapshotStatus, name="cf_snapshot_status"),
        nullable=False,
    )
    validation_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    __table_args__ = (Index("ix_lobbyist_snapshot_copied", "fetch_completed_at"),)


class LobbyistRow(Base):
    """Only the active list's names and registration number, never contacts."""

    __tablename__ = "lobbyist_row"
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("lobbyist_snapshot.id", ondelete="CASCADE"), primary_key=True
    )
    registration_number: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    formatted_name: Mapped[str] = mapped_column(Text, nullable=False)
    first_name: Mapped[Optional[str]] = mapped_column(Text)
    middle_initial: Mapped[Optional[str]] = mapped_column(Text)
    last_name: Mapped[Optional[str]] = mapped_column(Text)
    __table_args__ = (Index("ix_lobbyist_row_name", "name"),)


class LobbyistAssociation(Base):
    """An ordered organisation entry exactly as the active list names it."""

    __tablename__ = "lobbyist_association"
    snapshot_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    registration_number: Mapped[str] = mapped_column(String(20), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    principal_name: Mapped[str] = mapped_column(Text, nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(
            ["snapshot_id", "registration_number"],
            ["lobbyist_row.snapshot_id", "lobbyist_row.registration_number"],
            ondelete="CASCADE",
            name="fk_lobbyist_association_row",
        ),
        Index("ix_lobbyist_association_entity", "entity_id", "snapshot_id"),
    )


class LobbyingRelease(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """The two copies published together, with one observed copy date."""

    __tablename__ = "lobbying_release"
    previous_release_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("lobbying_release.id", name="fk_lobbying_release_previous")
    )
    expenditure_snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "lobbying_expenditure_snapshot.id", name="fk_lobbying_release_expenditure"
        ),
        nullable=False,
    )
    lobbyist_snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("lobbyist_snapshot.id"), nullable=False
    )
    fetch_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    copied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    __table_args__ = (Index("ix_lobbying_release_copied", "copied_at"),)


class LobbyingCurrentRelease(TimestampMixin, Base):
    """A single pointer changes only when both complete copies can publish."""

    __tablename__ = "lobbying_current_release"
    id: Mapped[bool] = mapped_column(
        Boolean, primary_key=True, default=True, server_default=text("true")
    )
    release_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("lobbying_release.id")
    )
    __table_args__ = (CheckConstraint("id", name="single_row"),)


def bill_detail_stmt(
    bill_id: uuid.UUID,
    user_id: Optional[uuid.UUID] = None,
    load_votes: bool = True,
):
    """Load one bill detail page without per-row lazy loads.

    ``load_votes`` controls whether the roll-call tree
    (``vote_events -> records -> legislator``) is eager-loaded. The default
    includes it for callers requesting the full tree. The detail payload never reads
    ``vote_events``, so it passes ``load_votes=False`` to drop three
    cross-region round trips it doesn't need.
    """
    options = [
        selectinload(Bill.versions),
        selectinload(Bill.sponsorships)
        .joinedload(Sponsorship.legislator)
        .selectinload(Legislator.service_periods)
        .joinedload(LegislatorServicePeriod.chamber),
        selectinload(Bill.sponsorships)
        .joinedload(Sponsorship.legislator)
        .selectinload(Legislator.service_periods)
        .joinedload(LegislatorServicePeriod.district),
        selectinload(Bill.chief_sponsorships)
        .joinedload(Sponsorship.legislator)
        .selectinload(Legislator.service_periods)
        .joinedload(LegislatorServicePeriod.chamber),
        selectinload(Bill.chief_sponsorships)
        .joinedload(Sponsorship.legislator)
        .selectinload(Legislator.service_periods)
        .joinedload(LegislatorServicePeriod.district),
        selectinload(Bill.actions),
        # Companion bill (+ its actions) so the detail payload can serve the
        # companion's code/status without a lazy load; status_key derives from
        # the companion's actions (#293).
        selectinload(Bill.companion_bill).selectinload(Bill.actions),
        selectinload(Bill.enrichments),
        # The bill's own session, so the page can name the session it belongs to
        # instead of assuming the current one — a special-session bill belongs to a
        # different session than the biennium (#746). A joined FK read, so no extra
        # round trip.
        joinedload(Bill.session),
    ]
    if load_votes:
        options.append(
            selectinload(Bill.vote_events)
            .selectinload(VoteEvent.records)
            .selectinload(VoteRecord.legislator)
        )
    if user_id is not None:
        options.append(
            selectinload(Bill.tracked_by.and_(TrackedBill.user_id == user_id))
        )
    return select(Bill).where(Bill.id == bill_id).options(*options)


def current_bill_summary_enrichment_bill_ids():
    return select(AIEnrichment.bill_id).where(
        AIEnrichment.enrichment_type == EnrichmentType.bill_summary,
        AIEnrichment.is_current.is_(True),
        func.nullif(func.btrim(AIEnrichment.content_json["summary"].astext), "").is_not(
            None
        ),
    )


# Progress rank per status key: lower rank = further along the legislative
# process. Used to order sort=progress; derived from ``bill_status_key_expr``
# so the sort and the displayed badge classify from one shared cascade.
_STATUS_KEY_RANK = {
    "signed_into_law": 0,
    "vetoed": 1,
    "passed_both_chambers": 2,
    "passed_senate": 3,
    "passed_house": 4,
    "in_committee": 5,
    "proposed": 6,
}

# Floor-passage action_text signals (a genuine chamber vote, not a committee
# "to pass" report and not a defeated "not passed" motion). Chamber comes from
# ``bill_action.chamber_id`` — the reliable House/Senate signal (#607).
_PASSAGE_PATTERNS = ("%bill was passed%", "%third reading passed%", "%repassed%")
# Enacted-into-law signals, cumulative once they appear in the action history
# (``current_status`` text alone is unreliable — a signed bill can carry a stale
# or truncated status string, so the milestone is read from the actions).
ENACTED_ACTION_TEXT_FRAGMENTS = (
    "governor approval",
    "governor's action approval",
    "chapter number",
    "secretary of state",
    "effective date",
)
_ENACTED_PATTERNS = tuple(f"%{fragment}%" for fragment in ENACTED_ACTION_TEXT_FRAGMENTS)


def bill_action_terminal_priority(action_text: str | None) -> int:
    """Return the final milestone class shared by ingestion and status badges."""
    normalized = (action_text or "").lower()
    if "veto" in normalized:
        return 2
    if any(fragment in normalized for fragment in ENACTED_ACTION_TEXT_FRAGMENTS):
        return 1
    return 0


def _bill_action_text_exists(patterns):
    """EXISTS(a bill_action of this bill whose action_text matches any pattern)."""
    action_text = func.lower(BillAction.action_text)
    return exists(
        select(1)
        .select_from(BillAction)
        .where(
            BillAction.bill_id == Bill.id,
            or_(*[action_text.like(pattern) for pattern in patterns]),
        )
    )


def _passed_chamber_exists(chamber_slug: str):
    """EXISTS(a floor-passage action of this bill stamped to ``chamber_slug``)."""
    action_text = func.lower(BillAction.action_text)
    return exists(
        select(1)
        .select_from(BillAction)
        .join(Chamber, Chamber.id == BillAction.chamber_id)
        .where(
            BillAction.bill_id == Bill.id,
            Chamber.slug == chamber_slug,
            or_(*[action_text.like(pattern) for pattern in _PASSAGE_PATTERNS]),
            ~action_text.like("%not passed%"),
        )
    )


def bill_status_key_expr():
    """SQL expression yielding a bill's list-card status key.

    The single SQL-side source of truth for status classification, mirroring
    ``bill_compute_status_key`` (alembic 0014) exactly — the equivalence is
    pinned by test_bill_denormalized_signals.py. Cumulative *milestone* signals
    (vetoed / signed into law / passed a chamber) are read from the bill's
    chamber-stamped action history, so House vs Senate passage is reliable and a
    ``passed_both_chambers`` cohort exists; the *current-position* signals
    (in committee vs proposed) still read the latest ``current_status`` text.

    The priority cascade (veto > signed > passed-both > passed-senate >
    passed-house > in-committee > proposed) makes each bill map to exactly one
    status, so the status *filter* (``status_filter_clause``), the displayed
    *badge*, and sort=progress agree, the filters are mutually exclusive, and
    their counts sum to the session total. The value is precomputed into
    ``Bill.status_key`` by DB triggers (on ``bill`` and ``bill_action``), so no
    query-time join is needed; this expression is used only for the backfill's
    equivalence check.
    """
    status = func.lower(func.coalesce(Bill.current_status, ""))
    has_veto = _bill_action_text_exists(("%veto%",)) | status.contains("veto")
    has_enacted = _bill_action_text_exists(_ENACTED_PATTERNS) | or_(
        *[status.like(pattern) for pattern in _ENACTED_PATTERNS]
    )
    passed_house = _passed_chamber_exists("house")
    passed_senate = _passed_chamber_exists("senate")
    return case(
        (has_veto, "vetoed"),
        (has_enacted, "signed_into_law"),
        (passed_house & passed_senate, "passed_both_chambers"),
        (passed_senate, "passed_senate"),
        (passed_house, "passed_house"),
        (
            status.contains("referred")
            | status.contains("committee")
            | status.contains("second reading"),
            "in_committee",
        ),
        else_="proposed",
    )


def bill_progress_rank():
    """Stage rank for legislative-progress sort: lower rank = further along.

    Derived from ``bill_status_key_expr`` so the sort order and the displayed
    badge never disagree — both read one shared classification cascade.
    """
    key = bill_status_key_expr()
    return case(
        *[(key == status, rank) for status, rank in _STATUS_KEY_RANK.items()],
        else_=_STATUS_KEY_RANK["proposed"],
    )


def _session_scope_clause(session_id: uuid.UUID | Sequence[uuid.UUID]):
    """Match one session, or any of several.

    A question about "2025 law" spans every session of the Legislature that sat in
    2025 — the regular one and its special session — so the Ask paths pass the whole
    scope while every other caller keeps passing one id (#810). Kept as ``==`` for a
    single id so the existing index plans and query logs do not change shape.
    """
    if isinstance(session_id, (list, tuple, set, frozenset)):
        ids = tuple(session_id)
        if len(ids) == 1:
            return Bill.session_id == ids[0]
        return Bill.session_id.in_(ids)
    return Bill.session_id == session_id


def _bill_similarity(query: str, *fields):
    """An exact whole word already has the maximum pg_trgm word score.

    Skip scoring long legal titles on that common path. Keep the original
    calculation for partial words, typos, punctuation and phrases. Only ASCII
    letters enter the fixed boundary pattern, never arbitrary search syntax.
    """
    scores = [func.word_similarity(query, field) for field in fields]
    score = scores[0] if len(scores) == 1 else func.greatest(*scores)
    if not (query.isascii() and query.isalpha() and len(query) <= 64):
        return score
    word = rf"\m{query}\M"
    return case(
        (or_(*(field.regexp_match(word, flags="i") for field in fields)), 1),
        else_=score,
    )


def bill_list_stmt(
    session_id: uuid.UUID | Sequence[uuid.UUID],
    user_id: Optional[uuid.UUID] = None,
    sort: str = "latest_action",
    text_query: Optional[str] = None,
    directory: bool = False,
):
    """Load a bill list page with stats, chief-sponsor preview, and optional tracked state.

    ``sort`` selects the ordering: ``"latest_action"`` (default) keeps the
    most-recent-activity order; ``"progress"`` orders by legislative stage
    (signed → vetoed → passed senate → passed house → in committee → proposed),
    tie-broken by most-recent activity; ``"introduced"`` orders by introduction
    date descending (most recently introduced first), tie-broken by file number;
    ``"relevance"`` is the Search Bills "Best match" option — closest keyword
    match first (needs ``text_query``), tie-broken by legislative progress, and
    identical to ``"progress"`` when there is nothing to rank against.

    ``text_query`` (search only) ranks the closest keyword match first: when set,
    trigram word-similarity of the query against the bill's two titles (official
    ``title`` / displayed ``short_title``) and its description becomes the primary
    sort, with ``sort`` as the tie-break. Browsing (no query) is
    unaffected — the endpoints pass it only for a free-text search (#573).
    Because relevance is prepended to *whatever* ``sort`` is asked for, a caller
    that lets the user choose the sort must pass ``text_query`` only for the
    relevance option, or every option collapses into one identical ordering
    (``/bills``); a caller with one fixed ranking may pass it freely
    (``/search`` typeahead, always closest-match-first).
    """
    options = (
        []
        if directory
        else [
            # A bill has exactly 1 stats row (``uselist=False``, and ``bill_id`` is
            # unique on the table), so these 4 counters ride back as 4 more columns
            # on the bill read itself and cannot repeat a bill row -- the page's
            # window count and its limit are unaffected. One cross-region trip
            # fewer, on every card list (#2040).
            joinedload(Bill.stats),
            # The chief author's own row rides back on the sponsorship read rather
            # than costing a second one. A bill has 1 chief-author sponsorship (the
            # relationship filters to that role), so the join repeats no sponsorship
            # row and the payload is the same legislator either way -- it is one
            # cross-region trip fewer, which is what a 1-row page pays for (#2040).
            selectinload(Bill.chief_sponsorships).joinedload(Sponsorship.legislator),
            # Only the stored analysis a card actually draws. ``Bill.enrichments`` is
            # unfiltered, so it returned every enrichment a bill has -- 2 rows for
            # 10,159 of the 10,517 enriched bills, averaging 3.6 kB of
            # ``content_json`` each -- and ``current_bill_summary_enrichment``
            # (alethical/api/serializers.py) then kept 1 and dropped the rest. Every
            # reader of this relationship goes through that one picker, and it filters
            # on exactly these 2 columns, so narrowing the load here serves the
            # identical row while halving what crosses the region hop: 104 kB became
            # 67 kB on a 10-bill page, measured on production 8 Sep 2026 (#2040).
            selectinload(
                Bill.enrichments.and_(
                    AIEnrichment.enrichment_type == EnrichmentType.bill_summary,
                    AIEnrichment.is_current.is_(True),
                )
            ),
            # Action feed for the result card's curated latest-action line (one extra
            # round trip; ~2.9 actions/bill average, so a small payload).
            selectinload(Bill.actions),
        ]
    )
    if user_id is not None and not directory:
        options.append(
            selectinload(Bill.tracked_by.and_(TrackedBill.user_id == user_id))
        )
    recency_order = (
        Bill.latest_action_at.desc().nullslast(),
        Bill.file_number.asc(),
        Bill.id.asc(),
    )
    if sort in ("progress", "relevance"):
        # Read the precomputed rank column (#505) rather than recomputing the
        # lower()/ILIKE CASE cascade per row. ``Bill.status_rank`` is maintained
        # by the DB trigger from the exact ``bill_progress_rank`` cascade, so the
        # order is identical; ix_bill_session_progress serves it without a sort.
        order_by = (Bill.status_rank.asc(), *recency_order)
    elif sort == "introduced":
        order_by = (
            Bill.introduced_at.desc().nullslast(),
            Bill.file_number.desc(),
            Bill.id.asc(),
        )
    else:
        order_by = recency_order
    if text_query:
        # Relevance-first for a keyword search. A match in the *title* (the bill's
        # subject) outranks a match only in the description: e.g. a health-policy
        # bill titled "relating to health…" beats a capital-investment bill that
        # merely mentions "health care facility" in its description. Title
        # similarity leads, description similarity breaks title ties, then the
        # chosen ``sort`` breaks the rest (#573).
        #
        # "Title" means whichever of the two titles the query is closer to: the
        # official legal ``title`` or the plain-language ``short_title`` the card
        # actually displays. Someone who types the words on screen has typed the
        # bill's subject just as squarely as someone quoting its legal title, so
        # the closer of the two ranks the bill — GREATEST, not a second tie-break,
        # because either title matching is one signal, not two.
        title_relevance = _bill_similarity(
            text_query, Bill.title, func.coalesce(Bill.short_title, "")
        )
        description_relevance = _bill_similarity(
            text_query, func.coalesce(Bill.description, "")
        )
        order_by = (title_relevance.desc(), description_relevance.desc(), *order_by)
    return (
        select(Bill)
        # Every bill the session holds, summarized or not (#2761). A bill with no
        # current plain-language summary is listed with the Legislature's own
        # short description and "Summary unavailable", never hidden: hiding it
        # made 6,463 of 10,518 bills unfindable on /bills, search and profiles.
        # A caller that reads summary TEXT (the Ask router's disambiguation step)
        # adds ``Bill.has_current_summary`` itself.
        .where(_session_scope_clause(session_id))
        .options(*options)
        .order_by(*order_by)
    )


def legislator_directory_stmt(session_id: uuid.UUID):
    """Load a legislator directory page from current terms and derived stats."""
    return (
        select(Legislator)
        # The same member can already be loaded for a different session.
        .execution_options(populate_existing=True)
        .join(
            LegislatorServicePeriod,
            LegislatorServicePeriod.legislator_id == Legislator.id,
        )
        .join(District, District.id == LegislatorServicePeriod.district_id)
        .where(
            LegislatorServicePeriod.session_id == session_id,
            LegislatorServicePeriod.is_current.is_(True),
            District.code.not_like("%-unknown"),
        )
        .options(
            selectinload(
                Legislator.service_periods.and_(
                    LegislatorServicePeriod.session_id == session_id,
                    LegislatorServicePeriod.is_current.is_(True),
                )
            ).selectinload(LegislatorServicePeriod.chamber),
            selectinload(
                Legislator.service_periods.and_(
                    LegislatorServicePeriod.session_id == session_id,
                    LegislatorServicePeriod.is_current.is_(True),
                )
            ).selectinload(LegislatorServicePeriod.district),
            selectinload(
                Legislator.stats.and_(LegislatorStats.session_id == session_id)
            ),
        )
        .order_by(Legislator.sort_name.asc())
    )


def legislator_profile_stmt(
    *,
    legislator_id: uuid.UUID | None = None,
    legislator_slug: str | None = None,
    session_slug: str | None = None,
    include_session_year: bool = False,
):
    """Resolve one legislator profile, and the session it is asked about, together.

    The default row is ``(legislator, session_id)``. The caller may also request
    the session start year. The session is the
    ``FROM``, so the two ways a profile can be missing stay apart and keep the
    order the route answered them in before they were folded together:

    * no row at all -- the asked-for session does not exist,
    * a row whose legislator is ``NULL`` -- the session exists, the member does not.

    The member's term, district, chamber and stored counts ride on that one row
    (each is at most one row per member per session, held there by
    ``uq_legislator_service_period_one_current`` and by ``legislator_stats``'s
    unique constraint, so no join here can multiply the answer). Committee seats
    and election history load in one request each, with the committee and chamber
    they name joined in rather than fetched afterwards.

    ``legislator_id`` and ``legislator_slug`` are the two forms a profile URL
    takes; pass exactly one. ``session_slug`` left empty means the current
    session.

    Read the result with ``.unique()`` -- joined eager loading against a
    collection requires it.
    """
    session_row = (
        select(LegislativeSession.id.label("session_id"), LegislativeSession.year_start)
        .where(
            LegislativeSession.slug == session_slug
            if session_slug
            else LegislativeSession.is_current.is_(True)
        )
        .limit(1)
        .subquery()
    )
    statement = select(Legislator, session_row.c.session_id)
    if include_session_year:
        statement = statement.add_columns(session_row.c.year_start)
    return (
        statement.execution_options(populate_existing=True)
        .select_from(session_row)
        .outerjoin(
            Legislator,
            Legislator.id == legislator_id
            if legislator_id is not None
            else Legislator.slug == legislator_slug,
        )
        .options(
            joinedload(
                Legislator.service_periods.and_(
                    LegislatorServicePeriod.session_id == session_row.c.session_id,
                    LegislatorServicePeriod.is_current.is_(True),
                )
            ).options(
                joinedload(LegislatorServicePeriod.district),
                joinedload(LegislatorServicePeriod.chamber),
            ),
            joinedload(
                Legislator.stats.and_(
                    LegislatorStats.session_id == session_row.c.session_id
                )
            ),
            selectinload(
                Legislator.committee_memberships.and_(
                    CommitteeMembership.is_current.is_(True)
                )
            ).joinedload(CommitteeMembership.committee),
            selectinload(Legislator.election_history).joinedload(
                LegislatorElectionHistory.chamber
            ),
        )
    )


def legislator_sponsored_bills_stmt(
    legislator_id: uuid.UUID,
    session_id: uuid.UUID,
    role: "SponsorshipRole | None" = None,
):
    """Load one legislator's sponsored bills for a session with list-card fields.

    When ``role`` is given, restrict to sponsorships of that role (e.g.
    ``SponsorshipRole.chief_author`` for the chief-authored profile section).
    """
    sponsorship_conditions = [
        Sponsorship.legislator_id == legislator_id,
        Sponsorship.bill_id == Bill.id,
    ]
    if role is not None:
        sponsorship_conditions.append(Sponsorship.role == role)
    return (
        select(Bill)
        .where(
            Bill.session_id == session_id,
            # Every bill this member authored, summarized or not (#2761).
            # One bill can name this member in both chambers' source lists or
            # in multiple roles. It still occupies one result and one page slot.
            select(Sponsorship.id).where(*sponsorship_conditions).exists(),
        )
        .options(
            selectinload(Bill.stats),
            selectinload(Bill.chief_sponsorships).selectinload(Sponsorship.legislator),
            selectinload(Bill.enrichments),
            selectinload(Bill.companion_bill).selectinload(Bill.actions),
        )
        .order_by(Bill.file_number.asc(), Bill.id.asc())
    )


def legislator_vote_history_stmt(legislator_id: uuid.UUID, session_id: uuid.UUID):
    """Load one legislator's vote history within a session."""
    return (
        select(VoteRecord)
        .join(VoteEvent, VoteEvent.id == VoteRecord.vote_event_id)
        .join(Bill, Bill.id == VoteEvent.bill_id)
        .where(
            VoteRecord.legislator_id == legislator_id,
            Bill.session_id == session_id,
        )
        .options(
            selectinload(VoteRecord.vote_event).selectinload(VoteEvent.bill),
        )
        .order_by(
            VoteEvent.occurred_at.desc().nullslast(), VoteRecord.created_at.desc()
        )
    )


def find_my_legislator_stmt(session_id: uuid.UUID, district_ids: list[uuid.UUID]):
    """Load current legislators for resolved district identifiers."""
    return (
        select(LegislatorServicePeriod)
        .execution_options(populate_existing=True)
        .where(
            LegislatorServicePeriod.session_id == session_id,
            LegislatorServicePeriod.is_current.is_(True),
            LegislatorServicePeriod.district_id.in_(district_ids),
        )
        .options(
            # Single related rows join into the main query; lists load once each.
            joinedload(LegislatorServicePeriod.legislator).options(
                selectinload(Legislator.election_history).joinedload(
                    LegislatorElectionHistory.chamber
                ),
                selectinload(
                    Legislator.stats.and_(LegislatorStats.session_id == session_id)
                ),
            ),
            joinedload(LegislatorServicePeriod.district),
            joinedload(LegislatorServicePeriod.chamber),
        )
    )


def tracked_bills_stmt(user_id: uuid.UUID):
    """Load a user's tracked bills, newest-tracked first, in bounded queries.

    Not filtered on ``has_current_summary`` (#1007), like every other bill list
    (#2761): the reader picked each row personally, and serving a bill
    unsummarized is honest (the record's number, description and status are all
    real) where hiding it is not. The card shows "Summary unavailable" rather
    than inventing one (``BillResultCard``).

    ``created_at`` descending is the order, so the list reads newest-saved-first
    and — because a tracked row's ``created_at`` never changes — looks identical
    on every visit. Ordering by the bill's latest action instead would be more
    useful but reshuffles as the Legislature acts. ``id`` breaks a same-timestamp
    tie so the order is total, not merely mostly stable.

    "What changed since you last looked" shipped as #1009 WITHOUT changing this
    order (the sentence here used to say it needed a design first, which is no
    longer true). The page groups the bills that moved above the ones that did
    not, client-side, and within each group this order is what it falls back to.
    So the base order still has to be stable per visit — a server order that
    reshuffled would move a bill between visits even inside its group.
    """
    return (
        select(TrackedBill)
        .where(TrackedBill.user_id == user_id)
        .options(
            selectinload(TrackedBill.bill).selectinload(Bill.stats),
            selectinload(TrackedBill.bill).selectinload(Bill.enrichments),
            selectinload(TrackedBill.bill).selectinload(Bill.actions),
            selectinload(TrackedBill.bill)
            .selectinload(Bill.chief_sponsorships)
            .selectinload(Sponsorship.legislator),
        )
        .order_by(TrackedBill.created_at.desc(), TrackedBill.id.desc())
    )


def rag_chunk_lookup_stmt(bill_id: Optional[uuid.UUID] = None):
    """Load retrieval-ready chunks with section provenance."""
    stmt = select(RagChunk).options(selectinload(RagChunk.rag_section_document))
    if bill_id is not None:
        stmt = stmt.join(
            RagSectionDocument,
            RagSectionDocument.id == RagChunk.rag_section_document_id,
        ).where(RagSectionDocument.bill_id == bill_id)
    return stmt.order_by(RagChunk.created_at.desc())


def semantic_rag_chunk_stmt(
    query_embedding: list[float],
    *,
    bill_id: Optional[uuid.UUID] = None,
    session_id: uuid.UUID | Sequence[uuid.UUID] | None = None,
    embedding_model: Optional[str] = None,
    limit: int = 10,
    max_distance: Optional[float] = None,
    current_version_only: bool = True,
):
    """Load retrieval-ready chunks ordered by vector similarity with canonical provenance.

    ``max_distance`` gates the retrieval-relevance threshold: when set, only
    chunks within that cosine distance of the query are returned, so a weak
    match yields nothing (the caller refuses rather than stretches — the Ask
    cite-or-refuse guardrail, docs/product-onboarding/grounded-ask-spec.md §4.5). Left ``None`` for
    callers like bill-scoped chat that always want the nearest neighbours.

    ``current_version_only`` (default True) scopes retrieval to each bill's
    current ``BillVersion``, so RAG left on a superseded version can never surface
    in a grounded answer — the answer always reflects the bill as it stands now
    (#285). Retrieval keys on ``bill_id`` alone, not the version, so without this a
    stale/duplicate version's chunks would mix in."""
    distance = RagChunkEmbedding.embedding.cosine_distance(query_embedding)
    stmt = (
        select(RagChunk)
        .join(RagChunkEmbedding, RagChunkEmbedding.rag_chunk_id == RagChunk.id)
        .join(
            RagSectionDocument,
            RagSectionDocument.id == RagChunk.rag_section_document_id,
        )
        .options(selectinload(RagChunk.rag_section_document))
        .order_by(distance)
        .limit(limit)
    )
    if current_version_only:
        stmt = stmt.join(
            BillVersion, BillVersion.id == RagSectionDocument.bill_version_id
        ).where(BillVersion.is_current.is_(True))
    if bill_id is not None:
        stmt = stmt.where(RagSectionDocument.bill_id == bill_id)
    if session_id is not None:
        # Applied HERE rather than by the caller, because the LIMIT above is what
        # makes the difference: filtering afterwards means the database picks the
        # nearest N chunks corpus-wide and the caller throws away the out-of-scope
        # ones, so a bill outside the scope silently costs an in-scope bill its slot
        # (#810).
        stmt = stmt.join(Bill, Bill.id == RagSectionDocument.bill_id).where(
            _session_scope_clause(session_id)
        )
    if embedding_model is not None:
        stmt = stmt.where(RagChunkEmbedding.embedding_model == embedding_model)
    if max_distance is not None:
        stmt = stmt.where(distance <= max_distance)
    return stmt


def retrievable_chunk_count_stmt(
    bill_id: uuid.UUID,
    *,
    embedding_model: Optional[str] = None,
    current_version_only: bool = True,
):
    """How many passages of one bill retrieval could return — the denominator an
    answer's coverage disclosure is measured against (#868).

    Deliberately joined and filtered exactly like ``semantic_rag_chunk_stmt`` above
    (same embedding join, same ``current_version_only`` scoping, same model
    filter), because the two numbers are a fraction: if this counted rows that
    statement can never return, an answer would report itself incomplete forever,
    and if it counted fewer, an answer would claim to have read the whole bill when
    it had not. The second failure is the dangerous one, so the joins stay in
    lockstep rather than being simplified to a bare count on ``rag_chunk``.
    """
    stmt = (
        select(func.count())
        .select_from(RagChunk)
        .join(RagChunkEmbedding, RagChunkEmbedding.rag_chunk_id == RagChunk.id)
        .join(
            RagSectionDocument,
            RagSectionDocument.id == RagChunk.rag_section_document_id,
        )
        .where(RagSectionDocument.bill_id == bill_id)
    )
    if current_version_only:
        stmt = stmt.join(
            BillVersion, BillVersion.id == RagSectionDocument.bill_version_id
        ).where(BillVersion.is_current.is_(True))
    if embedding_model is not None:
        stmt = stmt.where(RagChunkEmbedding.embedding_model == embedding_model)
    return stmt


class LobbyistDonationEvidence(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """An immutable reviewed donor-proof run, separate from original payments."""

    __tablename__ = "lobbyist_donation_evidence"

    contributions_snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cf_snapshot.id", ondelete="CASCADE"), nullable=False
    )
    filings_snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cf_filing_snapshot.id", ondelete="CASCADE"), nullable=False
    )
    source_row_count: Mapped[int] = mapped_column(BigInteger, nullable=False)
    proof_version: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    evidence: Mapped[dict] = mapped_column(JSONB, nullable=False)
    object_key: Mapped[str] = mapped_column(Text, nullable=False)
    compressed_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    mirrored_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class LobbyistDonationEvidenceCurrent(TimestampMixin, Base):
    """Atomic activation; a source change makes the referenced proof inapplicable."""

    __tablename__ = "lobbyist_donation_evidence_current"

    id: Mapped[bool] = mapped_column(Boolean, primary_key=True, default=True)
    evidence_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("lobbyist_donation_evidence.id", ondelete="CASCADE"), nullable=False
    )
    __table_args__ = (CheckConstraint("id = true", name="singleton"),)


# --- Large-contribution notices and disclosure statements (#2347) -----------------
#
# Two record kinds the Board publishes beside a committee's reports, neither of which is
# a report and neither of which may be added into any total, share, count or chart
# (`.claude/rules/grounded-answers.md` rules 3 and 12). Keyed on the Board's own
# identifiers rather than on a filings snapshot, because the notice list and a committee's
# catalogue are read on their own schedules and a notice's PDF is fetched once and kept.


class CampaignFinanceOfficerRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One read of 1 officer source across every committee it covers (#3081).

    ``source_kind`` is ``registration_page`` (the Board's own committee page, which
    lists the chair, treasurer and any deputy treasurer the registration currently
    names) or ``report_cover`` (page 1 of a kept report, which prints the treasurer
    the committee filed under). Each kind is served from its newest published run, so
    a run either replaces the previous one whole or is not served at all.

    ``failures`` names every committee or document that could not be read and why,
    so a page can say what a search did not cover instead of implying it found
    nothing.
    """

    __tablename__ = "cf_officer_run"

    source_kind: Mapped[str] = mapped_column(String(30), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # running, published, or rejected (too many failures to replace the last run).
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    requested: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    read: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    without_officers: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    failures: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    covered_years: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )

    __table_args__ = (Index("ix_cf_officer_run_kind_status", "source_kind", "status"),)


class CampaignFinanceOfficerListing(UUIDPrimaryKeyMixin, Base):
    """One officer name, exactly as 1 official source printed it for 1 committee.

    A listing is evidence that a source named this person in this role on the date
    it was read or filed. It is never a service term: a registration page shows the
    officers on file the day we copied it, and a report cover shows the treasurer the
    report was filed under. Two listings with the same name are never treated as the
    same person.
    """

    __tablename__ = "cf_officer_listing"

    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cf_officer_run.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_kind: Mapped[str] = mapped_column(String(30), nullable=False)
    registration_number: Mapped[str] = mapped_column(String(20), nullable=False)
    filer_kind: Mapped[Optional[CampaignFinanceFilerKind]] = mapped_column(
        SQLEnum(CampaignFinanceFilerKind, name="cf_filer_kind", create_type=False)
    )
    committee_name_as_filed: Mapped[Optional[str]] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(30), nullable=False)
    name_as_filed: Mapped[str] = mapped_column(Text, nullable=False)
    filing_year: Mapped[Optional[int]] = mapped_column(Integer)
    period_start: Mapped[Optional[date]] = mapped_column(Date)
    period_end: Mapped[Optional[date]] = mapped_column(Date)
    observed_on: Mapped[date] = mapped_column(Date, nullable=False)
    report_type: Mapped[Optional[str]] = mapped_column(String(8))
    amendment_index: Mapped[Optional[int]] = mapped_column(Integer)
    special_election: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    locator: Mapped[str] = mapped_column(Text, nullable=False)
    # sha256 of the exact bytes the name was read from: the Board's response for a
    # registration page, the kept PDF for a report cover.
    source_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    __table_args__ = (
        Index("ix_cf_officer_listing_run", "run_id"),
        Index("ix_cf_officer_listing_registration", "registration_number"),
    )


class CampaignFinanceNoticeListCopy(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One successful read of the Board's large-contribution notices page.

    The page lists the current election year only, so ``covered_years`` is what the
    notices card is allowed to speak for: a year outside every successful copy draws no
    card at all, never an empty one. A failed read writes no row, so the newest row is
    always a copy that completed.
    """

    __tablename__ = "cf_notice_list_copy"

    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    page_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    notice_count: Mapped[int] = mapped_column(Integer, nullable=False)
    covered_years: Mapped[list] = mapped_column(JSONB, nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)


class CampaignFinanceContributionNotice(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One large-contribution notice, as its own 1-page PDF states it.

    A notice is a committee telling the Board, by the end of the next business day,
    about money from one source received in the days before an election (Minnesota
    Statutes 10A.20 subd. 5). The same money appears again as an ordinary payment row
    once the committee files its next report, so a notice is never a second gift and its
    amount is never added to anything.

    ``board_notice_id`` is the Board's own identifier from the page's link, such as
    ``260806_140546_N1``; with the registration number, year, period and special-election
    flag it names one PDF. The PDF is fetched once and its bytes kept, content-addressed,
    in the raw-source-files bucket under ``campaign-finance/notice/``.

    ``treasurer_name`` is stored because the notice states it, and is never served:
    an officer's name is not what the record is about.
    """

    __tablename__ = "cf_contribution_notice"

    # Last completely collected or independently accepted source version, for new follows.
    tracking_copy: Mapped[Optional[dict]] = mapped_column(JSONB)

    registration_number: Mapped[str] = mapped_column(String(20), nullable=False)
    filer_kind: Mapped[CampaignFinanceFilerKind] = mapped_column(
        SQLEnum(CampaignFinanceFilerKind, name="cf_filer_kind"),
        nullable=False,
    )
    filing_year: Mapped[int] = mapped_column(Integer, nullable=False)
    notice_period: Mapped[str] = mapped_column(String(20), nullable=False)
    special_election: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    board_notice_id: Mapped[str] = mapped_column(String(40), nullable=False)
    committee_name_as_listed: Mapped[Optional[str]] = mapped_column(Text)
    listed_on: Mapped[Optional[date]] = mapped_column(Date)
    first_listed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    last_listed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    # What the PDF states. All nullable: a PDF that fails to parse is still recorded,
    # with ``parse_error`` set, and is never served.
    committee_name_as_filed: Mapped[Optional[str]] = mapped_column(Text)
    treasurer_name: Mapped[Optional[str]] = mapped_column(Text)
    period_start: Mapped[Optional[date]] = mapped_column(Date)
    period_end: Mapped[Optional[date]] = mapped_column(Date)
    submitted_on: Mapped[Optional[date]] = mapped_column(Date)
    received_on: Mapped[Optional[date]] = mapped_column(Date)
    contributor_name: Mapped[Optional[str]] = mapped_column(Text)
    contributor_registration_number: Mapped[Optional[str]] = mapped_column(String(20))
    employer: Mapped[Optional[str]] = mapped_column(Text)
    city: Mapped[Optional[str]] = mapped_column(Text)
    state: Mapped[Optional[str]] = mapped_column(Text)
    zip_code: Mapped[Optional[str]] = mapped_column(Text)
    contribution_date: Mapped[Optional[date]] = mapped_column(Date)
    amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2))
    in_kind: Mapped[Optional[bool]] = mapped_column(Boolean)
    in_kind_description: Mapped[Optional[str]] = mapped_column(Text)
    loan: Mapped[Optional[bool]] = mapped_column(Boolean)
    parse_error: Mapped[Optional[str]] = mapped_column(Text)

    # Amendment. ``amendment_index`` is the catalogue's own marker for this notice file
    # (``amendments: ['0']`` on every notice read so far); above 0 means the committee
    # filed a revised version. The ``earlier_*`` columns keep the values we held before a
    # revised version replaced them, so the page can state the amendment on the record.
    amendment_index: Mapped[Optional[int]] = mapped_column(Integer)
    earlier_contributor_name: Mapped[Optional[str]] = mapped_column(Text)
    earlier_contribution_date: Mapped[Optional[date]] = mapped_column(Date)
    earlier_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2))

    # The kept PDF.
    document_hash: Mapped[Optional[str]] = mapped_column(String(64))
    object_key: Mapped[Optional[str]] = mapped_column(Text)
    compressed_hash: Mapped[Optional[str]] = mapped_column(String(64))
    byte_size: Mapped[Optional[int]] = mapped_column(BigInteger)
    fetched_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # Set by `alethical/pipeline/raw_file_mirror.py` once the second copy is proven.
    mirrored_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint(
            "registration_number",
            "filing_year",
            "notice_period",
            "special_election",
            "board_notice_id",
            name="uq_cf_contribution_notice_board_id",
        ),
        Index(
            "ix_cf_contribution_notice_filer_year",
            "registration_number",
            "filing_year",
        ),
    )


class CampaignFinanceNoticeWindowExclusion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A notice window that does not apply to one filer, and the record that says so.

    Minnesota Statutes 10A.20 subd. 5(d): no primary notice for a candidate unopposed in
    the primary or for a ballot-question committee or fund, and no general-election
    notice for a candidate whose name is not on the general-election ballot. The last is
    read from the Secretary of State's own ballot files. A window with no row here is
    drawn; a row here removes it, and ``source_url`` names what decided it.
    """

    __tablename__ = "cf_notice_window_exclusion"

    registration_number: Mapped[str] = mapped_column(String(20), nullable=False)
    election_year: Mapped[int] = mapped_column(Integer, nullable=False)
    window: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str] = mapped_column(String(40), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    determined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "registration_number",
            "election_year",
            "window",
            name="uq_cf_notice_window_exclusion_filer_window",
        ),
    )


class CampaignFinanceStatementScan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One completed read of committees' catalogues for their disclosure statements.

    Its ``completed_at`` is the date the Campaign money tab prints as "Minnesota’s report
    catalogue copied {date}" whenever it shows a statement, because it is the copy the
    statements came from. A scan that did not complete writes no row.
    """

    __tablename__ = "cf_statement_scan"

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    catalogues_read: Mapped[int] = mapped_column(Integer, nullable=False)
    statements_listed: Mapped[int] = mapped_column(Integer, nullable=False)
    scope: Mapped[str] = mapped_column(Text, nullable=False)


class CampaignFinanceDisclosureStatement(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One disclosure statement listed in a recipient committee's catalogue.

    An unregistered association giving to an independent-expenditure committee or fund
    files a statement naming where the money for that gift came from. The catalogue lists
    each one only as a numbered file (``41412_D1.pdf``) and repeats the same numbers under
    several reports, so a statement is (recipient, year, number). **The catalogue does
    not say which gift a statement names**; that, and everything else the scanned form
    says, is entered by a person who read the PDF (``cf_disclosure_statement_reading``).
    A statement with no reading attaches to no payment and prints nothing.
    """

    __tablename__ = "cf_disclosure_statement"

    recipient_registration_number: Mapped[str] = mapped_column(
        String(20), nullable=False
    )
    filing_year: Mapped[int] = mapped_column(Integer, nullable=False)
    statement_number: Mapped[int] = mapped_column(Integer, nullable=False)
    # The report this statement is listed under, by the period code its `pdfs` row
    # carries (`A` 1st Quarter .. `E` Pre-General for a committee in 2026). The Board
    # numbers statements afresh for every report, so the number alone names up to 4
    # different documents, and the PDF address takes this code.
    report_period: Mapped[str] = mapped_column(String(8), nullable=False)
    report_name: Mapped[Optional[str]] = mapped_column(Text)
    report_cut_off: Mapped[Optional[date]] = mapped_column(Date)
    listed_under_reports: Mapped[list] = mapped_column(JSONB, nullable=False)
    first_listed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    last_listed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    document_hash: Mapped[Optional[str]] = mapped_column(String(64))
    object_key: Mapped[Optional[str]] = mapped_column(Text)
    compressed_hash: Mapped[Optional[str]] = mapped_column(String(64))
    byte_size: Mapped[Optional[int]] = mapped_column(BigInteger)
    fetched_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # Set by `alethical/pipeline/raw_file_mirror.py` once the second copy is proven.
    mirrored_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint(
            "recipient_registration_number",
            "filing_year",
            "report_period",
            "statement_number",
            name="uq_cf_disclosure_statement_period_number",
        ),
    )


class DisclosureStatementReadingState(enum.Enum):
    """How much of a statement a person has read.

    ``gift_identified``: the gift it names (donor, date, amount) is recorded, so it
    attaches to that payment and shows as held but not read. ``read``: the box, the
    Schedule A1 sources, Lines A to C and the 2 dates are recorded too.
    """

    gift_identified = "gift_identified"
    read = "read"


class CampaignFinanceDisclosureStatementReading(
    UUIDPrimaryKeyMixin, TimestampMixin, Base
):
    """What a person read off one statement's scanned PDF, signed by who recorded it.

    The PDFs are scanned images with no text layer, so nothing here is machine-read.
    ``reviewed_by`` has no database default for the same reason
    ``legislator_campaign_committee.reviewed_by`` has none: a reading nobody put a name
    to must fail to store. ``document_hash_read`` is the sha256 of the bytes the reading
    was taken from.

    A blank line on the form is ``NULL`` and prints "Not reported", never $0.
    """

    __tablename__ = "cf_disclosure_statement_reading"

    statement_id: Mapped[uuid.UUID] = mapped_column(
        # Named explicitly: the convention would generate a 70-character identifier.
        ForeignKey(
            "cf_disclosure_statement.id",
            ondelete="CASCADE",
            name="fk_cf_statement_reading_statement",
        ),
        nullable=False,
        unique=True,
    )
    state: Mapped[DisclosureStatementReadingState] = mapped_column(
        SQLEnum(DisclosureStatementReadingState, name="cf_statement_reading_state"),
        nullable=False,
    )
    donor_name: Mapped[str] = mapped_column(Text, nullable=False)
    # The recipient as the statement names it.
    recipient_name: Mapped[Optional[str]] = mapped_column(Text)
    gift_date: Mapped[date] = mapped_column(Date, nullable=False)
    gift_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    box: Mapped[Optional[int]] = mapped_column(SmallInteger)
    line_a: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2))
    line_b: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2))
    line_c: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2))
    signed_on: Mapped[Optional[date]] = mapped_column(Date)
    received_on: Mapped[Optional[date]] = mapped_column(Date)
    reviewed_by: Mapped[str] = mapped_column(String(120), nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    evidence: Mapped[str] = mapped_column(Text, nullable=False)
    document_hash_read: Mapped[str] = mapped_column(String(64), nullable=False)
    # Set when this document states exactly what an earlier one of the same recipient
    # and year states (donor, date, amount, box, sources and lines): the page shows the
    # statement once, from the earlier document, and this one is kept but not printed.
    repeat_of_period: Mapped[Optional[str]] = mapped_column(String(8))
    repeat_of_number: Mapped[Optional[int]] = mapped_column(Integer)

    sources: Mapped[list["CampaignFinanceDisclosureStatementSource"]] = relationship(
        order_by="CampaignFinanceDisclosureStatementSource.position",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        CheckConstraint("box IS NULL OR box IN (1, 2, 3)", name="box_is_a_form_box"),
        CheckConstraint(
            "state <> 'read' OR box IS NOT NULL",
            name="a_read_statement_has_its_box",
        ),
    )


class CampaignFinanceDisclosureStatementSource(
    UUIDPrimaryKeyMixin, TimestampMixin, Base
):
    """One Schedule A1 source on a read statement: name, city, state and amount.

    No ZIP and no street: the page prints a source's name, city and state only, so
    nothing more is stored.
    """

    __tablename__ = "cf_disclosure_statement_source"

    reading_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "cf_disclosure_statement_reading.id",
            ondelete="CASCADE",
            name="fk_cf_statement_source_reading",
        ),
        nullable=False,
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    city: Mapped[Optional[str]] = mapped_column(Text)
    state: Mapped[Optional[str]] = mapped_column(String(2))
    amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2))

    __table_args__ = (
        UniqueConstraint(
            "reading_id", "position", name="uq_cf_disclosure_statement_source_position"
        ),
    )


class ElectionResultSource(TimestampMixin, Base):
    """Immutable original returns; the source mirror discovers these standard fields."""

    __tablename__ = "election_result_source"
    content_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    object_key: Mapped[str] = mapped_column(Text, nullable=False)
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    compressed_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    compressed_byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    compression: Mapped[str] = mapped_column(String(20), nullable=False, default="gzip")
    mirrored_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class ElectionComparisonSnapshot(Base):
    """Validated, immutable returns generation; publication is a separate pointer."""

    __tablename__ = "election_comparison_snapshot"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    election_key: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    election_date: Mapped[date] = mapped_column(Date, nullable=False)
    stage: Mapped[str] = mapped_column(String(20), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    first_published_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    sources: Mapped[list] = mapped_column(JSONB, nullable=False)
    coverage: Mapped[dict] = mapped_column(JSONB, nullable=False)
    __table_args__ = (
        UniqueConstraint("id", "election_key"),
        CheckConstraint("stage IN ('general','primary','special')", name="valid_stage"),
    )


class ElectionComparisonCurrent(Base):
    __tablename__ = "election_comparison_current"
    election_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    snapshot_id: Mapped[str] = mapped_column(String(64), nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(
            ["snapshot_id", "election_key"],
            [
                "election_comparison_snapshot.id",
                "election_comparison_snapshot.election_key",
            ],
        ),
    )


class ElectionComparisonRace(Base):
    __tablename__ = "election_comparison_race"
    snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("election_comparison_snapshot.id"), primary_key=True
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    office_id: Mapped[str] = mapped_column(String(40), nullable=False)
    jurisdiction: Mapped[str] = mapped_column(Text, nullable=False)
    result_status: Mapped[str] = mapped_column(String(20), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    __table_args__ = (
        CheckConstraint(
            "result_status IN ('pending','unofficial','certified','recount','tie','unavailable')",
            name="valid_status",
        ),
        CheckConstraint(
            "result_status != 'certified' OR coalesce(jsonb_array_length(payload->'certificationEvidence'),0)>0",
            name="certification_evidence",
        ),
    )


class ElectionComparisonPrecinct(Base):
    __tablename__ = "election_comparison_precinct"
    snapshot_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    race_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    county: Mapped[str] = mapped_column(String(20), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    __table_args__ = (
        Index("ix_election_precinct_lookup", "snapshot_id", "key"),
        ForeignKeyConstraint(
            ["snapshot_id", "race_id"],
            ["election_comparison_race.snapshot_id", "election_comparison_race.id"],
        ),
    )


class ElectionFinanceCollection(Base):
    """Scoped report evidence, separate from the global all-filers publication."""

    __tablename__ = "election_finance_collection"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    election_key: Mapped[str] = mapped_column(String(80), nullable=False)
    copied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    first_published_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    sealed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    report_index: Mapped[Optional[dict]] = mapped_column(JSONB)
    sources: Mapped[list] = mapped_column(JSONB, nullable=False)
    coverage: Mapped[dict] = mapped_column(JSONB, nullable=False)
    __table_args__ = (UniqueConstraint("id", "election_key"),)


class ElectionFinanceReport(Base):
    __tablename__ = "election_finance_report"
    collection_id: Mapped[str] = mapped_column(
        ForeignKey("election_finance_collection.id"), primary_key=True
    )
    registration_number: Mapped[str] = mapped_column(String(20), primary_key=True)
    report_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    document_hash: Mapped[Optional[str]] = mapped_column(
        ForeignKey("cf_report_document.document_hash")
    )
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)


class ElectionFinanceCurrent(Base):
    __tablename__ = "election_finance_current"
    election_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    collection_id: Mapped[str] = mapped_column(String(64), nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(
            ["collection_id", "election_key"],
            [
                "election_finance_collection.id",
                "election_finance_collection.election_key",
            ],
        ),
    )


class ElectionCampaignAccountDecision(Base):
    """Explicit, scoped review decisions; proposals never enter this record."""

    __tablename__ = "election_campaign_account_decision"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    request_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    previous_decision_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("election_campaign_account_decision.id"), unique=True
    )
    compatible_decision_ids: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list
    )
    authority: Mapped[str] = mapped_column(String(160), nullable=False)
    election_key: Mapped[str] = mapped_column(String(80), nullable=False)
    race_id: Mapped[str] = mapped_column(String(64), nullable=False)
    candidate_id: Mapped[str] = mapped_column(String(64), nullable=False)
    registration_number: Mapped[str] = mapped_column(String(160), nullable=False)
    decision: Mapped[str] = mapped_column(String(20), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    identity: Mapped[dict] = mapped_column(JSONB, nullable=False)
    evidence: Mapped[list] = mapped_column(JSONB, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    reviewed_by: Mapped[str] = mapped_column(Text, nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    __table_args__ = (
        CheckConstraint(
            "decision IN ('confirmed','rejected','withdrawn')", name="valid_decision"
        ),
        CheckConstraint("period_start <= period_end", name="ordered_period"),
        CheckConstraint("jsonb_array_length(evidence) > 0", name="has_evidence"),
        Index(
            "ix_election_campaign_account_candidate",
            "election_key",
            "race_id",
            "candidate_id",
            "id",
        ),
    )


class ElectionSourceReadingDecision(Base):
    """Listed source observations, never candidate identity or publication."""

    __tablename__ = "election_source_reading_decision"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    subject_key: Mapped[str] = mapped_column(String(64), nullable=False)
    receipt_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    original_sha256: Mapped[str] = mapped_column(
        ForeignKey("election_result_source.content_hash"), nullable=False
    )
    schema_id: Mapped[str] = mapped_column(String(80), nullable=False)
    request_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    previous_decision_id: Mapped[Optional[int]] = mapped_column(BigInteger, unique=True)
    decision: Mapped[str] = mapped_column(String(20), nullable=False)
    receipt: Mapped[dict] = mapped_column(JSONB, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    reviewed_by: Mapped[str] = mapped_column(Text, nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    __table_args__ = (
        UniqueConstraint("id", "subject_key"),
        ForeignKeyConstraint(
            ["previous_decision_id", "subject_key"],
            [
                "election_source_reading_decision.id",
                "election_source_reading_decision.subject_key",
            ],
        ),
        CheckConstraint("decision IN ('checked','withdrawn')", name="valid_decision"),
        CheckConstraint(
            "previous_decision_id IS NULL OR previous_decision_id < id",
            name="ordered_history",
        ),
        CheckConstraint(
            "decision = 'checked' OR previous_decision_id IS NOT NULL",
            name="withdrawal_has_previous",
        ),
        CheckConstraint("jsonb_typeof(receipt) = 'object'", name="receipt_object"),
        Index(
            "ix_source_reading_initial",
            "subject_key",
            unique=True,
            postgresql_where=text("previous_decision_id IS NULL"),
        ),
        Index("ix_source_reading_receipt", "receipt_sha256", "id"),
        Index("ix_source_reading_subject", "subject_key", "id"),
    )


class ElectionSourceProvenanceDecision(Base):
    """Private acquisition and recipient-root checks, never public originals."""

    __tablename__ = "election_source_provenance_decision"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    subject_key: Mapped[str] = mapped_column(String(64), nullable=False)
    schema_id: Mapped[str] = mapped_column(String(80), nullable=False)
    receipt_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    request_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    previous_decision_id: Mapped[Optional[int]] = mapped_column(BigInteger, unique=True)
    primary_source_sha256: Mapped[str] = mapped_column(
        ForeignKey("election_result_source.content_hash"), nullable=False
    )
    decision: Mapped[str] = mapped_column(String(20), nullable=False)
    receipt: Mapped[dict] = mapped_column(JSONB, nullable=False)
    evidence_sha256: Mapped[Optional[str]] = mapped_column(String(64))
    evidence_body: Mapped[Optional[bytes]] = mapped_column(LargeBinary)
    reviewed_by: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    __table_args__ = (
        UniqueConstraint("id", "subject_key"),
        ForeignKeyConstraint(
            ["previous_decision_id", "subject_key"],
            [
                "election_source_provenance_decision.id",
                "election_source_provenance_decision.subject_key",
            ],
        ),
        CheckConstraint("decision IN ('checked','withdrawn')", name="valid_decision"),
        CheckConstraint(
            "schema_id IN ('retained-acquisition:v1','local-recipient-root:v1')",
            name="valid_schema",
        ),
        CheckConstraint(
            "previous_decision_id IS NULL OR previous_decision_id < id",
            name="ordered_history",
        ),
        CheckConstraint(
            "decision = 'checked' OR previous_decision_id IS NOT NULL",
            name="withdrawal_has_previous",
        ),
        CheckConstraint(
            "jsonb_typeof(receipt) = 'object' AND receipt->>'schema' IS NOT NULL AND receipt->>'schema' = schema_id",
            name="receipt_schema",
        ),
        CheckConstraint(
            "(schema_id = 'retained-acquisition:v1' AND evidence_sha256 IS NOT NULL "
            "AND evidence_body IS NOT NULL AND octet_length(evidence_body) BETWEEN 1 AND 1048576) "
            "OR (schema_id = 'local-recipient-root:v1' AND evidence_sha256 IS NULL AND evidence_body IS NULL)",
            name="private_evidence_scope",
        ),
        Index(
            "ix_source_provenance_initial",
            "subject_key",
            unique=True,
            postgresql_where=text("previous_decision_id IS NULL"),
        ),
        Index("ix_source_provenance_receipt", "receipt_sha256", "id"),
        Index("ix_source_provenance_subject", "subject_key", "id"),
    )


class ElectionExternalFinanceGeneration(Base):
    """Immutable federal/local evidence; account confirmation stays separate."""

    __tablename__ = "election_external_finance_generation"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    election_key: Mapped[str] = mapped_column(String(80), nullable=False)
    snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("election_comparison_snapshot.id"), nullable=False
    )
    copied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    first_published_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    sealed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    __table_args__ = (UniqueConstraint("id", "election_key"),)


class ElectionExternalFinanceReport(Base):
    __tablename__ = "election_external_finance_report"
    generation_id: Mapped[str] = mapped_column(
        ForeignKey("election_external_finance_generation.id"), primary_key=True
    )
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    authority: Mapped[str] = mapped_column(String(160), nullable=False)
    account_id: Mapped[str] = mapped_column(String(160), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    __table_args__ = (
        Index(
            "ix_external_finance_report_account",
            "generation_id",
            "authority",
            "account_id",
        ),
    )


class ElectionExternalFinancePayment(Base):
    __tablename__ = "election_external_finance_payment"
    generation_id: Mapped[str] = mapped_column(
        ForeignKey("election_external_finance_generation.id"), primary_key=True
    )
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    authority: Mapped[str] = mapped_column(String(160), nullable=False)
    account_id: Mapped[str] = mapped_column(String(160), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    __table_args__ = (
        Index(
            "ix_external_finance_payment_target",
            "generation_id",
            "authority",
            text("(payload ->> 'target_source_candidate_id')"),
        ),
    )


class ElectionExternalFinanceCurrent(Base):
    __tablename__ = "election_external_finance_current"
    election_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    generation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(
            ["generation_id", "election_key"],
            [
                "election_external_finance_generation.id",
                "election_external_finance_generation.election_key",
            ],
        ),
    )


class ElectionOutcomeSource(Base):
    """Original public source capture and its explicitly checked publisher scope."""

    __tablename__ = "election_outcome_source"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    content_hash: Mapped[str] = mapped_column(
        ForeignKey("election_result_source.content_hash"), nullable=False
    )
    publisher_hash: Mapped[str] = mapped_column(
        ForeignKey("election_result_source.content_hash"), nullable=False
    )
    url: Mapped[str] = mapped_column(Text, nullable=False)
    final_url: Mapped[str] = mapped_column(Text, nullable=False)
    publisher_url: Mapped[str] = mapped_column(Text, nullable=False)
    publisher_hosts: Mapped[list] = mapped_column(JSONB, nullable=False)
    authority: Mapped[str] = mapped_column(Text, nullable=False)
    media_type: Mapped[str] = mapped_column(String(80), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class ElectionOutcomeDecision(Base):
    """Complete, append-only outcome judgments for one immutable result race."""

    __tablename__ = "election_outcome_decision"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    request_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    previous_decision_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("election_outcome_decision.id"), unique=True
    )
    snapshot_id: Mapped[str] = mapped_column(String(64), nullable=False)
    race_id: Mapped[str] = mapped_column(String(64), nullable=False)
    decision: Mapped[str] = mapped_column(String(20), nullable=False)
    result_status: Mapped[str] = mapped_column(String(20), nullable=False)
    identity: Mapped[dict] = mapped_column(JSONB, nullable=False)
    candidate_outcomes: Mapped[list] = mapped_column(JSONB, nullable=False)
    evidence: Mapped[list] = mapped_column(JSONB, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    reviewed_by: Mapped[str] = mapped_column(Text, nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    __table_args__ = (
        ForeignKeyConstraint(
            ["snapshot_id", "race_id"],
            ["election_comparison_race.snapshot_id", "election_comparison_race.id"],
        ),
        CheckConstraint("decision IN ('recorded','withdrawn')", name="valid_decision"),
        CheckConstraint(
            "result_status IN ('pending','unofficial','certified','recount','tie','unavailable')",
            name="valid_status",
        ),
        CheckConstraint("jsonb_array_length(evidence) > 0", name="has_evidence"),
        Index("ix_election_outcome_race", "snapshot_id", "race_id", "id"),
    )


class CandidateElection(Base):
    """Supported elections and their separately proved source capabilities."""

    __tablename__ = "candidate_election"
    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    canonical_key: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    election_date: Mapped[date] = mapped_column(Date, nullable=False)
    stage: Mapped[str] = mapped_column(String(20), nullable=False)
    public_payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    __table_args__ = (
        CheckConstraint(
            "stage IN ('general', 'primary', 'special')", name="valid_stage"
        ),
        UniqueConstraint("id", "stage"),
    )


class CandidateRaceRecord(Base):
    """One exact race; certification is scoped here, never to a whole election."""

    __tablename__ = "candidate_race_record"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    election_id: Mapped[str] = mapped_column(String(20), nullable=False)
    stage: Mapped[str] = mapped_column(String(20), nullable=False)
    jurisdiction_scope: Mapped[str] = mapped_column(String(160), nullable=False)
    office: Mapped[str] = mapped_column(Text, nullable=False)
    result_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="unavailable"
    )
    final: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    test_data: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    authority_scope: Mapped[Optional[str]] = mapped_column(String(160))
    result_payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    __table_args__ = (
        ForeignKeyConstraint(
            ["election_id", "stage"],
            ["candidate_election.id", "candidate_election.stage"],
        ),
        CheckConstraint(
            "result_status IN ('pending','unofficial','certified','recount','tie','unavailable')",
            name="valid_result_status",
        ),
        CheckConstraint(
            "NOT final OR (result_status = 'certified' AND NOT test_data)",
            name="final_certified_real",
        ),
        CheckConstraint(
            "result_status != 'certified' OR (authority_scope IS NOT NULL AND authority_scope = jurisdiction_scope AND NOT test_data AND coalesce(jsonb_array_length(result_payload->'certificationEvidence'), 0) > 0)",
            name="certified_scope_evidence",
        ),
    )


class CandidateRaceMember(Base):
    __tablename__ = "candidate_race_member"
    candidate_id: Mapped[str] = mapped_column(
        ForeignKey("candidate_record.id"), primary_key=True
    )
    race_id: Mapped[str] = mapped_column(
        ForeignKey("candidate_race_record.id"), nullable=False, index=True
    )
    # Frozen facts the cross-source join was reviewed against, not a name-only key.
    identity: Mapped[dict] = mapped_column(JSONB, nullable=False)


class PublicPerson(UUIDPrimaryKeyMixin, Base):
    """A public identity, unrelated to a private account or profile claim."""

    __tablename__ = "public_person"
    name: Mapped[str] = mapped_column(Text, nullable=False)
    legislator_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("legislator.id", ondelete="SET NULL"), unique=True
    )
    identity_evidence: Mapped[dict] = mapped_column(JSONB, nullable=False)


class PersonCandidacy(Base):
    __tablename__ = "person_candidacy"
    person_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("public_person.id"), primary_key=True
    )
    candidate_id: Mapped[str] = mapped_column(
        ForeignKey("candidate_record.id"), primary_key=True
    )
    identity: Mapped[dict] = mapped_column(JSONB, nullable=False)
    evidence: Mapped[dict] = mapped_column(JSONB, nullable=False)


class PersonServiceRecord(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "person_service_record"
    person_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("public_person.id"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    public_payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    __table_args__ = (
        CheckConstraint(
            "status IN ('current','elected','former','unknown')",
            name="valid_service_status",
        ),
    )


class PersonResearchRecord(Base):
    __tablename__ = "person_research_record"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    person_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("public_person.id"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    public_payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    sort_date: Mapped[date] = mapped_column(Date, nullable=False)
    __table_args__ = (
        CheckConstraint("kind = 'official-record'", name="official_research_only"),
    )


class PublicRecordVersion(Base):
    """Immutable accepted public source reads; no visitor or claim evidence."""

    __tablename__ = "public_record_version"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    record_kind: Mapped[str] = mapped_column(String(30), nullable=False)
    record_id: Mapped[str] = mapped_column(String(80), nullable=False)
    source_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    public_payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    __table_args__ = (
        CheckConstraint(
            "record_kind IN ('candidate','ballot','race','person','service','research')",
            name="public_record_kind",
        ),
        Index("ix_public_record_version_record", "record_kind", "record_id"),
    )


class TVAdPublication(UUIDPrimaryKeyMixin, Base):
    """One immutable, separately reviewed privacy copy of an exact FCC identity."""

    __tablename__ = "tv_ad_publication"
    facility_id: Mapped[str] = mapped_column(String(20), nullable=False)
    file_id: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    metadata_approved: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    metadata_reviewed_by: Mapped[Optional[str]] = mapped_column(Text)
    metadata_reviewed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    safe_title: Mapped[str] = mapped_column(Text, nullable=False)
    safe_folder: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    safe_pages: Mapped[list] = mapped_column(JSONB, nullable=False)
    artifacts: Mapped[dict] = mapped_column(JSONB, nullable=False)
    redactions: Mapped[list] = mapped_column(JSONB, nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    reviewed_by: Mapped[Optional[str]] = mapped_column(Text)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    withdrawn_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        ForeignKeyConstraint(
            ["facility_id", "file_id", "content_hash"],
            [
                "fcc_document.facility_id",
                "fcc_document.file_id",
                "fcc_document.content_hash",
            ],
        ),
        CheckConstraint(
            "status IN ('draft','approved','withdrawn')", name="publication_status"
        ),
        CheckConstraint(
            "status != 'approved' OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)",
            name="publication_review",
        ),
        Index("ix_tv_ad_publication_file", "facility_id", "file_id", "status"),
        Index(
            "uq_tv_ad_publication_approved_version",
            "facility_id",
            "file_id",
            "content_hash",
            unique=True,
            postgresql_where=text("status = 'approved'"),
        ),
    )


class TVAdFact(UUIDPrimaryKeyMixin, Base):
    """A checked value with immutable evidence from one privacy-approved copy."""

    __tablename__ = "tv_ad_fact"
    publication_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tv_ad_publication.id"), nullable=False, index=True
    )
    field: Mapped[str] = mapped_column(String(40), nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    organization_name: Mapped[Optional[str]] = mapped_column(Text)
    agency_address_reviewed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    history_publication_approved: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    qualifier: Mapped[Optional[str]] = mapped_column(Text)
    role: Mapped[Optional[str]] = mapped_column(Text)
    supersedes_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("tv_ad_fact.id")
    )
    page: Mapped[int] = mapped_column(Integer, nullable=False)
    quote: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="checked")
    evidence: Mapped[str] = mapped_column(Text, nullable=False)
    reviewed_by: Mapped[str] = mapped_column(Text, nullable=False)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    publication_approved: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    withdrawn_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("status IN ('checked','withdrawn')", name="fact_status"),
        CheckConstraint("page > 0", name="fact_page"),
    )


class TVAdConnection(UUIDPrimaryKeyMixin, Base):
    """A file or folder connection; file matches never inherit folder review."""

    __tablename__ = "tv_ad_connection"
    scope: Mapped[str] = mapped_column(String(12), nullable=False)
    publication_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("tv_ad_publication.id"), index=True
    )
    facility_id: Mapped[str] = mapped_column(String(20), nullable=False)
    folder_id: Mapped[str] = mapped_column(Text, nullable=False)
    folder_content_hash: Mapped[Optional[str]] = mapped_column(
        ForeignKey("fcc_source_body.content_hash")
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    target_id: Mapped[str] = mapped_column(Text, nullable=False)
    target_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    page: Mapped[Optional[int]] = mapped_column(Integer)
    quote: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="checked")
    evidence: Mapped[str] = mapped_column(Text, nullable=False)
    reviewed_by: Mapped[str] = mapped_column(Text, nullable=False)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    publication_approved: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    withdrawn_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("status IN ('checked','withdrawn')", name="connection_status"),
        CheckConstraint(
            "kind IN ('committee','candidate','election','expense','principal','related_document','issue')",
            name="connection_kind",
        ),
        CheckConstraint(
            "(scope = 'file' AND publication_id IS NOT NULL AND folder_content_hash IS NULL AND page > 0) OR (scope = 'folder' AND publication_id IS NULL AND folder_content_hash IS NOT NULL AND kind = 'committee' AND page IS NULL)",
            name="connection_scope",
        ),
        Index("ix_tv_ad_connection_target", "kind", "target_id", "status"),
    )


class _FinanceTVCheck(UUIDPrimaryKeyMixin):
    """What every check an Alethical.AI account makes on an original station
    file carries: the exact version it quotes, its evidence, whether a team account
    made it, and its 1 withdrawal (docs/architecture/alethical-ai-architecture.md
    §5). No account identity is kept, and no Alethical.AI answer serves
    ``made_by_alethical_team``: it decides only what alethical.com may print.

    Append-only: the database refuses every change but the 1 withdrawal, and every
    delete (migration ``0078_finance_station_checks``)."""

    facility_id: Mapped[str] = mapped_column(String(20), nullable=False)
    file_id: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    page: Mapped[int] = mapped_column(Integer, nullable=False)
    quote: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[str] = mapped_column(Text, nullable=False)
    made_by_alethical_team: Mapped[bool] = mapped_column(Boolean, nullable=False)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    withdrawn_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    withdrawal_reason: Mapped[Optional[str]] = mapped_column(Text)


def _finance_check_args(table: str, kind: str) -> tuple:
    return (
        ForeignKeyConstraint(
            ["facility_id", "file_id", "content_hash"],
            [
                "fcc_document.facility_id",
                "fcc_document.file_id",
                "fcc_document.content_hash",
            ],
        ),
        CheckConstraint("page > 0", name=f"finance_{kind}_page"),
        CheckConstraint(
            "(withdrawn_at IS NULL) = (withdrawal_reason IS NULL)",
            name=f"finance_{kind}_withdrawal",
        ),
        Index(f"ix_{table}_version", "facility_id", "file_id", "content_hash"),
    )


class FinanceTVFact(_FinanceTVCheck, Base):
    """A fact or date an Alethical.AI account checked on an exact original version,
    quoted from that version's machine-read text. A correction is a new row naming
    the 1 it replaces in ``supersedes_id``."""

    __tablename__ = "finance_tv_fact"
    field: Mapped[str] = mapped_column(String(40), nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    organization_name: Mapped[Optional[str]] = mapped_column(Text)
    agency_address_reviewed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    qualifier: Mapped[Optional[str]] = mapped_column(Text)
    role: Mapped[Optional[str]] = mapped_column(Text)
    supersedes_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("finance_tv_fact.id"), unique=True
    )
    __table_args__ = _finance_check_args("finance_tv_fact", "fact")


class FinanceTVConnection(_FinanceTVCheck, Base):
    """A connection an Alethical.AI account checked on an exact original version."""

    __tablename__ = "finance_tv_connection"
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    target_id: Mapped[str] = mapped_column(Text, nullable=False)
    target_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    __table_args__ = (
        *_finance_check_args("finance_tv_connection", "connection"),
        CheckConstraint(
            "kind IN ('committee','candidate','election','expense','principal',"
            "'related_document','issue')",
            name="finance_connection_kind",
        ),
        Index("ix_finance_tv_connection_target", "kind", "target_id"),
    )


class FinanceTVCopyWithdrawal(UUIDPrimaryKeyMixin, Base):
    """An immutable Alethical.AI-only withdrawal of a public-copy check.

    The source check remains untouched, including on the public site. Exactly 1
    check is named, and each check can be withdrawn in Alethical.AI only once.
    """

    __tablename__ = "finance_tv_copy_withdrawal"
    fact_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("tv_ad_fact.id"), unique=True
    )
    connection_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("tv_ad_connection.id"), unique=True
    )
    withdrawn_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    withdrawal_reason: Mapped[str] = mapped_column(Text, nullable=False)
    __table_args__ = (
        CheckConstraint(
            "(fact_id IS NULL) != (connection_id IS NULL)",
            name="finance_copy_withdrawal_check",
        ),
    )


class TVAdReviewEvent(UUIDPrimaryKeyMixin, Base):
    """Append-only actor, decision, exact revision and evidence history."""

    __tablename__ = "tv_ad_review_event"
    entity_type: Mapped[str] = mapped_column(String(20), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    actor: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[str] = mapped_column(Text, nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class TVAdFolderApproval(UUIDPrimaryKeyMixin, Base):
    """Reviewed safe metadata for an exact saved folder, including empty folders."""

    __tablename__ = "tv_ad_folder_approval"
    facility_id: Mapped[str] = mapped_column(String(20), nullable=False)
    folder_id: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(
        ForeignKey("fcc_source_body.content_hash"), nullable=False
    )
    safe_label: Mapped[str] = mapped_column(Text, nullable=False)
    safe_path: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    year: Mapped[Optional[int]] = mapped_column(Integer)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    created_by: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    reviewed_by: Mapped[Optional[str]] = mapped_column(Text)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    withdrawn_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft','approved','withdrawn')", name="folder_approval_status"
        ),
        CheckConstraint(
            "status != 'approved' OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)",
            name="folder_approval_review",
        ),
        Index("ix_tv_ad_folder_approval_folder", "facility_id", "folder_id", "status"),
        Index(
            "uq_tv_ad_folder_approval_version",
            "facility_id",
            "folder_id",
            "content_hash",
            unique=True,
            postgresql_where=text("status = 'approved'"),
        ),
    )


class MailUploadQuota(Base):
    """One locked counter bounds the entire restricted demo across API replicas."""

    __tablename__ = "mail_upload_quota"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reserved_bytes: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    storage_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class MailUploadInvitation(Base):
    __tablename__ = "mail_upload_invitation"
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    token_digest: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    max_sessions: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    max_bytes: Mapped[int] = mapped_column(
        BigInteger, default=536870912, nullable=False
    )
    reserved_bytes: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    storage_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class MailUploadSession(Base):
    __tablename__ = "mail_upload_session"
    __table_args__ = (UniqueConstraint("invitation_id", "client_id"),)
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    invitation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mail_upload_invitation.id"), nullable=False
    )
    client_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    client_secret_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    token_digest: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class MailUploadSubmission(Base):
    __tablename__ = "mail_upload_submission"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mail_upload_session.id"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    saved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    likes_ad: Mapped[Optional[bool]] = mapped_column(Boolean)
    comment: Mapped[Optional[str]] = mapped_column(Text)
    __table_args__ = (
        CheckConstraint(
            "comment IS NULL OR length(comment) <= 4000", name="comment_length"
        ),
        CheckConstraint(
            "saved_at IS NULL OR likes_ad IS NOT NULL", name="saved_reaction"
        ),
    )


class MailUploadImage(Base):
    """Owned references to private originals, shared only for identical bytes."""

    __tablename__ = "mail_upload_image"
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mail_upload_submission.id"), nullable=False
    )
    side: Mapped[str] = mapped_column(String(5), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    byte_count: Mapped[int] = mapped_column(Integer, nullable=False)
    content_type: Mapped[str] = mapped_column(String(32), nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    object_key: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    verification_generation: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    selected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    __table_args__ = (
        UniqueConstraint("submission_id", "side", "sha256"),
        Index("ix_mail_upload_image_sha256", "sha256"),
        CheckConstraint("side IN ('front', 'back')", name="side"),
        CheckConstraint("byte_count > 0 AND byte_count <= 15728640", name="byte_limit"),
        CheckConstraint(
            "NOT selected OR verified_at IS NOT NULL", name="selected_verified"
        ),
        Index(
            "uq_mail_upload_selected_side",
            "submission_id",
            "side",
            unique=True,
            postgresql_where=text("selected"),
        ),
        # These originals use dedicated private buckets and synchronous verification
        # in api/services/mail_upload.py, never the source archive mirror job.
        {"info": {"object_store": "private_mail"}},
    )


class MailUploadAnalysis(Base):
    """Private, retryable reading of a frozen submitted photo pair."""

    __tablename__ = "mail_upload_analysis"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','processing','ready','partial','failed')",
            name="mail_analysis_status",
        ),
        CheckConstraint(
            "attempts >= 0 AND attempts <= 3", name="mail_analysis_attempts"
        ),
    )
    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mail_upload_submission.id"), primary_key=True
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    # Creative assignment retains its comparison evidence; names alone never group.
    creative_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), index=True
    )
    confirmed_entity_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("identity_entity.id")
    )
    confirmation_evidence: Mapped[Optional[str]] = mapped_column(Text)
    creative_evidence: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    excluded_from_counts: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )


class NationalFCCSnapshot(Base):
    """Private research database and release pointer for an immutable FCC transfer."""

    __tablename__ = "national_fcc_snapshot"
    snapshot_id: Mapped[str] = mapped_column(Text, primary_key=True)
    index_object_key: Mapped[str] = mapped_column(Text)
    index_sha256: Mapped[str] = mapped_column(String(64))
    index_bytes: Mapped[int] = mapped_column(BigInteger)
    index_rows: Mapped[int] = mapped_column(BigInteger)
    index_stored_bytes: Mapped[int] = mapped_column(BigInteger)
    index_stored_sha256: Mapped[str] = mapped_column(String(64))
    source_manifest_object_key: Mapped[str] = mapped_column(Text)
    import_sha256: Mapped[str] = mapped_column(String(64))
    original_count: Mapped[int] = mapped_column(Integer)
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    __table_args__ = (
        Index(
            "uq_national_fcc_active",
            "active",
            unique=True,
            postgresql_where=text("active"),
        ),
    )


class NationalFCCOriginal(Base):
    """One file identity in a snapshot; identical document bytes share storage."""

    __tablename__ = "national_fcc_original"
    __table_args__ = {"info": {"object_store": "national_fcc_archive"}}
    snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("national_fcc_snapshot.snapshot_id"), primary_key=True
    )
    record_key: Mapped[str] = mapped_column(Text, primary_key=True)
    service: Mapped[str] = mapped_column(Text)
    entity_id: Mapped[str] = mapped_column(Text)
    file_id: Mapped[str] = mapped_column(Text)
    call_sign: Mapped[Optional[str]] = mapped_column(Text)
    station_name: Mapped[str] = mapped_column(Text)
    state: Mapped[Optional[str]] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    folder_path: Mapped[str] = mapped_column(Text)
    file_year: Mapped[Optional[int]] = mapped_column(Integer)
    source_url: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    byte_size: Mapped[int] = mapped_column(BigInteger)
    object_key: Mapped[str] = mapped_column(Text)
    text_object_key: Mapped[Optional[str]] = mapped_column(Text)
    page_count: Mapped[Optional[int]] = mapped_column(Integer)


class NationalFCCSearchRelease(Base):
    """One verified Alethical.AI search file for every indexed FCC filing; 1 is active."""

    __tablename__ = "national_fcc_search_release"
    release_id: Mapped[str] = mapped_column(Text, primary_key=True)
    object_key: Mapped[str] = mapped_column(Text)
    sqlite_sha256: Mapped[str] = mapped_column(String(64))
    sqlite_bytes: Mapped[int] = mapped_column(BigInteger)
    stored_sha256: Mapped[str] = mapped_column(String(64))
    stored_bytes: Mapped[int] = mapped_column(BigInteger)
    filings: Mapped[int] = mapped_column(BigInteger)
    saved: Mapped[int] = mapped_column(BigInteger)
    unavailable: Mapped[int] = mapped_column(BigInteger)
    unchecked: Mapped[int] = mapped_column(BigInteger)
    index_through: Mapped[date] = mapped_column(Date)
    saved_updated: Mapped[date] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    __table_args__ = (
        Index(
            "uq_national_fcc_search_active",
            "active",
            unique=True,
            postgresql_where=text("active"),
        ),
        # Lives only in private R2 and is rebuilt from retained inputs; never a
        # Supabase body for the second-copy job.
        {"info": {"object_store": "national_fcc_search"}},
    )


class NationalFCCReadGrant(Base):
    """Server-only, short-lived read grant; the parent signing key never enters Postgres."""

    __tablename__ = "national_fcc_read_grant"
    purpose: Mapped[str] = mapped_column(Text, primary_key=True)
    token: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("purpose = 'finance-media'", name="finance_media_only"),
    )


class WorkspaceItem:
    owner: Mapped[str] = mapped_column(Text, primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class WorkspaceMatter(WorkspaceItem, Base):
    __tablename__ = "finance_workspace_matter"
    name: Mapped[str] = mapped_column(Text)
    type: Mapped[str] = mapped_column(Text)
    parent_client_id: Mapped[uuid.UUID | None]
    __table_args__ = (
        ForeignKeyConstraint(
            ["owner", "parent_client_id"],
            ["finance_workspace_matter.owner", "finance_workspace_matter.id"],
        ),
        Index("ix_workspace_matter_owner_date", "owner", "created_at", "id"),
    )


class WorkspaceSavedSearch(WorkspaceItem, Base):
    __tablename__ = "finance_saved_search"
    scope_key: Mapped[str | None] = mapped_column(Text)
    context: Mapped[dict] = mapped_column(JSONB)
    matter_id: Mapped[uuid.UUID | None]
    __table_args__ = (
        ForeignKeyConstraint(
            ["owner", "matter_id"],
            ["finance_workspace_matter.owner", "finance_workspace_matter.id"],
        ),
        Index("ix_workspace_search_scope", "owner", "scope_key", unique=True),
        Index("ix_workspace_search_owner_date", "owner", "created_at", "id"),
        Index("ix_workspace_search_matter", "owner", "matter_id"),
    )


class WorkspaceInvestigation(WorkspaceItem, Base):
    __tablename__ = "finance_workspace_investigation"
    saved_search_id: Mapped[uuid.UUID | None]
    report_id: Mapped[uuid.UUID | None]
    context: Mapped[dict] = mapped_column(JSONB)
    source_version: Mapped[str] = mapped_column(Text)
    picks: Mapped[list] = mapped_column(JSONB)
    scroll_y: Mapped[int]
    __table_args__ = (
        Index("ix_workspace_investigation_owner_date", "owner", "created_at", "id"),
    )


class WorkspaceReport(WorkspaceItem, Base):
    __tablename__ = "finance_workspace_report"
    title: Mapped[str] = mapped_column(Text)
    matter_id: Mapped[uuid.UUID | None]
    revision: Mapped[int]
    latest_version: Mapped[int]
    status: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finding_count: Mapped[int]
    draft: Mapped[dict] = mapped_column(JSONB, deferred=True)
    __table_args__ = (
        ForeignKeyConstraint(
            ["owner", "matter_id"],
            ["finance_workspace_matter.owner", "finance_workspace_matter.id"],
        ),
        Index("ix_workspace_report_owner_date", "owner", "updated_at", "id"),
        Index("ix_workspace_report_matter", "owner", "matter_id"),
    )


class WorkspaceReportVersion(Base):
    __tablename__ = "finance_report_version"
    owner: Mapped[str] = mapped_column(Text, primary_key=True)
    report_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    finding_count: Mapped[int]
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    snapshot: Mapped[dict] = mapped_column(JSONB, deferred=True)
    __table_args__ = (
        ForeignKeyConstraint(
            ["owner", "report_id"],
            ["finance_workspace_report.owner", "finance_workspace_report.id"],
        ),
    )


class WorkspaceWatchlist(WorkspaceItem, Base):
    __tablename__ = "finance_watchlist"
    name: Mapped[str] = mapped_column(Text)
    revision: Mapped[int]
    __table_args__ = (
        Index("ix_workspace_watch_owner_date", "owner", "created_at", "id"),
    )


class WorkspaceWatchSubject(Base):
    __tablename__ = "finance_watch_subject"
    owner: Mapped[str] = mapped_column(Text, primary_key=True)
    watchlist_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(Text, primary_key=True)
    subject_id: Mapped[str] = mapped_column(Text, primary_key=True)
    label: Mapped[str] = mapped_column(Text)
    path: Mapped[str] = mapped_column(Text)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    baseline: Mapped[dict] = mapped_column(JSONB)
    __table_args__ = (
        ForeignKeyConstraint(
            ["owner", "watchlist_id"],
            ["finance_watchlist.owner", "finance_watchlist.id"],
        ),
    )


class FinanceTrackingWatch(WorkspaceItem, Base):
    """A private subscription to a confirmed identity, registration or exact spelling."""

    __tablename__ = "finance_tracking_watch"
    role: Mapped[str] = mapped_column(Text)
    subject_kind: Mapped[str] = mapped_column(Text)
    subject_key: Mapped[str] = mapped_column(Text)
    label: Mapped[str] = mapped_column(Text)
    path: Mapped[str] = mapped_column(Text)
    mentions: Mapped[bool]
    paused: Mapped[bool]
    baseline_release_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cf_release.id"))
    last_release_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cf_release.id"))
    __table_args__ = (UniqueConstraint("owner", "role", "subject_kind", "subject_key"),)


class FinanceTrackingActivity(Base):
    """Retained private evidence. Occurrence distinguishes identical source rows."""

    __tablename__ = "finance_tracking_activity"
    owner: Mapped[str] = mapped_column(Text, primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    watch_id: Mapped[uuid.UUID]
    release_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("cf_release.id"))
    version_key: Mapped[str] = mapped_column(Text)
    dataset: Mapped[str] = mapped_column(Text)
    fingerprint: Mapped[str] = mapped_column(String(64))
    occurrence: Mapped[int]
    kind: Mapped[str] = mapped_column(Text)
    match: Mapped[str] = mapped_column(Text)
    active: Mapped[bool]
    alert: Mapped[bool]
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    first_seen: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    previous_id: Mapped[Optional[uuid.UUID]]
    record: Mapped[dict] = mapped_column(JSONB)
    # Track row positions on unchanged copies without rewriting the original citation.
    last_snapshot_id: Mapped[uuid.UUID]
    last_row_number: Mapped[int]
    __table_args__ = (
        ForeignKeyConstraint(
            ["owner", "watch_id"],
            ["finance_tracking_watch.owner", "finance_tracking_watch.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint(
            "owner",
            "watch_id",
            "version_key",
            "dataset",
            "fingerprint",
            "occurrence",
            "kind",
            "match",
            name="uq_finance_tracking_activity_version",
        ),
        Index("ix_tracking_activity_watch_current", "owner", "watch_id", "active"),
        Index("ix_tracking_activity_owner_date", "owner", "observed_at", "id"),
    )


class WorkspaceRequest(Base):
    __tablename__ = "finance_workspace_request"
    owner: Mapped[str] = mapped_column(Text, primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    digest: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict] = mapped_column(JSONB)


class WorkspaceEvidenceSet(WorkspaceItem, Base):
    """One owner's immutable evidence for a complete filtered read."""

    __tablename__ = "finance_workspace_evidence_set"
    fingerprint: Mapped[str] = mapped_column(String(64))
    scope: Mapped[dict] = mapped_column(JSONB)
    source_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    finding_count: Mapped[int]
    error: Mapped[str | None] = mapped_column(Text)
    gaps: Mapped[list] = mapped_column(JSONB)
    summary: Mapped[dict] = mapped_column(JSONB)
    __table_args__ = (UniqueConstraint("owner", "fingerprint"),)


class WorkspaceEvidenceMember(Base):
    __tablename__ = "finance_workspace_evidence_member"
    owner: Mapped[str] = mapped_column(Text, primary_key=True)
    set_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    key_hash: Mapped[str] = mapped_column(String(64))
    packed_finding: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    amount: Mapped[Decimal | None] = mapped_column(Numeric)
    known_count: Mapped[int]
    missing_count: Mapped[int]
    kinds: Mapped[int]
    __table_args__ = (
        ForeignKeyConstraint(
            ["owner", "set_id"],
            [
                "finance_workspace_evidence_set.owner",
                "finance_workspace_evidence_set.id",
            ],
        ),
        UniqueConstraint("owner", "set_id", "key_hash"),
    )


# Keep the complete table registry available to metadata consumers and create_all.
from alethical.db import approved_spending as _approved_spending  # noqa: E402,F401
from alethical.db import policy_ads as _policy_ads  # noqa: E402,F401
