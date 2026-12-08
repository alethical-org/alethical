"""Edition and schedule-row tables for party-approved candidate spending."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from alethical.db.models import Base


class ApprovedReport(Base):
    __tablename__ = "cf_party_approved_report"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    doc_hash: Mapped[str] = mapped_column(String(64))
    batch_id: Mapped[UUID]
    indexed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    payer: Mapped[str] = mapped_column(Text)
    payer_name: Mapped[str] = mapped_column(Text)
    year: Mapped[int]
    report_type: Mapped[str] = mapped_column(Text)
    special: Mapped[bool]
    amendment: Mapped[int]
    period_start: Mapped[date]
    period_end: Mapped[date]
    support_state: Mapped[str] = mapped_column(Text)
    support_rows: Mapped[list[dict]] = mapped_column(JSONB, deferred=True)
    has_schedule: Mapped[bool]
    source_url: Mapped[str] = mapped_column(Text)
    non_itemized_paid: Mapped[Decimal | None]
    non_itemized_unpaid: Mapped[Decimal | None]
    non_itemized_total: Mapped[Decimal | None]
    __table_args__ = (
        Index(
            "ix_party_approved_catalogue",
            "payer",
            "year",
            "report_type",
            "special",
            "amendment",
        ),
        CheckConstraint("period_end >= period_start", name="period"),
        CheckConstraint("amendment >= 0", name="amendment"),
    )


class ApprovedRow(Base):
    __tablename__ = "cf_party_approved_row"
    filing: Mapped[str] = mapped_column(
        ForeignKey("cf_party_approved_report.id", ondelete="CASCADE"), primary_key=True
    )
    ordinal: Mapped[int] = mapped_column(primary_key=True)
    candidate: Mapped[str] = mapped_column(Text)
    candidate_name: Mapped[str] = mapped_column(Text)
    vendor: Mapped[str] = mapped_column(Text)
    reported_date: Mapped[date]
    purpose: Mapped[str] = mapped_column(Text)
    paid: Mapped[Decimal]
    unpaid: Mapped[Decimal]
    total: Mapped[Decimal]
    page: Mapped[int]
    line: Mapped[int]
    __table_args__ = (
        Index("ix_party_approved_candidate", "candidate", "filing"),
        Index("ix_party_approved_vendor", "vendor", "filing"),
        CheckConstraint("paid + unpaid = total", name="amount"),
        CheckConstraint("ordinal > 0 AND page > 0 AND line > 0", name="locator"),
    )


class ApprovedCatalogue(Base):
    __tablename__ = "cf_party_approved_catalogue"
    batch_id: Mapped[UUID] = mapped_column(primary_key=True)
    payer: Mapped[str] = mapped_column(Text, primary_key=True)
    year: Mapped[int] = mapped_column(primary_key=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    editions: Mapped[list[dict]] = mapped_column(JSONB)
    __table_args__ = (
        Index("ix_approved_catalogue_checked", "year", "payer", "checked_at"),
    )
