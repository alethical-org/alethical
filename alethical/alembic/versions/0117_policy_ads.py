"""Add policy ad requests, review history, placements, counts and profile owner content.

Additive only: new tables, nothing existing changes. Design:
docs/architecture/policy-ads-system-design.md.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0117_policy_ads"
down_revision = "0116_service_period_end_source"
branch_labels = None
depends_on = None


def _now():
    return sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )


def upgrade() -> None:
    op.create_table(
        "policy_ad_file",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("owner_subject", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("filename", sa.String(200), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("object_key", sa.Text(), nullable=False, unique=True),
        _now(),
        sa.CheckConstraint("kind IN ('supporting', 'video', 'captions')", name="kind"),
    )
    op.create_index(
        "ix_policy_ad_file_owner_subject", "policy_ad_file", ["owner_subject"]
    )
    op.create_table(
        "policy_ad_request",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("owner_subject", sa.Text(), nullable=False),
        sa.Column("request_type", sa.String(16), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("approved_revision_number", sa.Integer()),
        sa.Column(
            "submitted_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "request_type IN ('bill_video', 'profile_video', 'bill_written', 'print')",
            name="request_type",
        ),
        sa.CheckConstraint(
            "status IN ('in_review', 'changes_requested', 'approved', 'declined', "
            "'suspended')",
            name="status",
        ),
    )
    op.create_index(
        "ix_policy_ad_request_owner",
        "policy_ad_request",
        ["owner_subject", "submitted_at"],
    )
    op.create_index(
        "ix_policy_ad_request_queue", "policy_ad_request", ["status", "submitted_at"]
    )
    op.create_table(
        "policy_ad_revision",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "request_id",
            sa.UUID(),
            sa.ForeignKey("policy_ad_request.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("bill_id", sa.UUID(), sa.ForeignKey("bill.id")),
        sa.Column(
            "bill_version_id",
            sa.UUID(),
            sa.ForeignKey("bill_version.id", ondelete="SET NULL"),
        ),
        sa.Column(
            "bill_version_section_id",
            sa.UUID(),
            sa.ForeignKey("bill_version_section.id", ondelete="SET NULL"),
        ),
        sa.Column("jurisdiction", sa.String(200)),
        sa.Column("session_name", sa.String(200)),
        sa.Column("bill_key", sa.String(100)),
        sa.Column("version_code", sa.String(50)),
        sa.Column("section_label", sa.String(100)),
        sa.Column("source_url", sa.Text()),
        sa.Column("position", sa.String(8)),
        sa.Column("profile_kind", sa.String(16)),
        sa.Column("profile_id", sa.String(64)),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("print_format", sa.Text()),
        sa.Column("payer_name", sa.String(300), nullable=False),
        sa.Column("sponsor_type", sa.String(24), nullable=False),
        sa.Column("review_contact_name", sa.String(200), nullable=False),
        sa.Column("review_contact_email", sa.String(320), nullable=False),
        sa.Column("review_contact_phone", sa.String(40)),
        sa.Column(
            "supporting_file_ids",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("video_file_id", sa.UUID(), sa.ForeignKey("policy_ad_file.id")),
        _now(),
        sa.UniqueConstraint("request_id", "revision_number"),
        sa.CheckConstraint(
            "position IS NULL OR position IN ('support', 'oppose')", name="position"
        ),
        sa.CheckConstraint(
            "sponsor_type IN ('individual', 'company', 'committee', 'party', 'pac', "
            "'legislator_committee')",
            name="sponsor_type",
        ),
        sa.CheckConstraint(
            "profile_kind IS NULL OR profile_kind IN ('legislator', 'candidate')",
            name="profile_kind",
        ),
    )
    op.create_table(
        "policy_ad_event",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "request_id",
            sa.UUID(),
            sa.ForeignKey("policy_ad_request.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("customer_note", sa.Text()),
        sa.Column("private_note", sa.Text()),
        sa.Column(
            "actor_account_id",
            sa.UUID(),
            sa.ForeignKey("user_account.id", ondelete="SET NULL"),
        ),
        _now(),
        sa.CheckConstraint(
            "kind IN ('submitted', 'resubmitted', 'approved', 'changes_requested', "
            "'declined', 'suspended', 'placement_updated')",
            name="kind",
        ),
    )
    op.create_index("ix_policy_ad_event_request_id", "policy_ad_event", ["request_id"])
    op.create_table(
        "policy_ad_placement",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "placement_number",
            sa.Integer(),
            sa.Identity(start=1001),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "request_id",
            sa.UUID(),
            sa.ForeignKey("policy_ad_request.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "revision_id",
            sa.UUID(),
            sa.ForeignKey("policy_ad_revision.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("runs_from", sa.Date()),
        sa.Column("runs_until", sa.Date()),
        sa.Column("amount_paid_cents", sa.BigInteger()),
        sa.Column("suspended_at", sa.DateTime(timezone=True)),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True)),
        _now(),
        sa.CheckConstraint(
            "runs_until IS NULL OR runs_from IS NULL OR runs_until >= runs_from",
            name="run_dates",
        ),
        sa.CheckConstraint(
            "amount_paid_cents IS NULL OR amount_paid_cents >= 0", name="amount"
        ),
    )
    op.create_table(
        "policy_ad_daily_count",
        sa.Column(
            "placement_id",
            sa.UUID(),
            sa.ForeignKey("policy_ad_placement.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("shown", sa.BigInteger(), nullable=False),
        sa.Column("opened", sa.BigInteger(), nullable=False),
    )
    op.create_table(
        "profile_position",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("profile_kind", sa.String(16), nullable=False),
        sa.Column("profile_id", sa.String(64), nullable=False),
        sa.Column(
            "author_account_id",
            sa.UUID(),
            sa.ForeignKey("user_account.id", ondelete="SET NULL"),
        ),
        sa.Column("issue", sa.String(80), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("bill_id", sa.UUID(), sa.ForeignKey("bill.id")),
        sa.Column(
            "published_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("edited_at", sa.DateTime(timezone=True)),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "profile_kind IN ('legislator', 'candidate')", name="profile_kind"
        ),
        sa.CheckConstraint("length(body) <= 2000", name="body_length"),
    )
    op.create_index(
        "ix_profile_position_profile",
        "profile_position",
        ["profile_kind", "profile_id"],
    )
    op.create_table(
        "profile_own_video",
        sa.Column("profile_kind", sa.String(16), primary_key=True),
        sa.Column("profile_id", sa.String(64), primary_key=True),
        sa.Column(
            "author_account_id",
            sa.UUID(),
            sa.ForeignKey("user_account.id", ondelete="SET NULL"),
        ),
        sa.Column("filename", sa.String(200), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("object_key", sa.Text(), nullable=False),
        sa.Column("caption_object_key", sa.Text()),
        sa.Column("transcript", sa.Text()),
        sa.Column("review_status", sa.String(16), nullable=False),
        sa.Column("review_note", sa.Text()),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column(
            "posted_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "profile_kind IN ('legislator', 'candidate')", name="profile_kind"
        ),
        sa.CheckConstraint(
            "review_status IN ('held', 'approved', 'declined')", name="review_status"
        ),
        sa.CheckConstraint(
            "transcript IS NULL OR length(transcript) <= 20000", name="transcript"
        ),
    )


def downgrade() -> None:
    for table in (
        "profile_own_video",
        "profile_position",
        "policy_ad_daily_count",
        "policy_ad_placement",
        "policy_ad_event",
        "policy_ad_revision",
        "policy_ad_request",
        "policy_ad_file",
    ):
        op.drop_table(table)
