"""Keep officer names read from the Board's registration pages and report covers."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0114_committee_officer_listings"
down_revision = "0113_workspace_saved_searches"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "cf_officer_run",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_kind", sa.String(30), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("requested", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("read", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("without_officers", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "failures",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "covered_years",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "created_at",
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
        if_not_exists=True,
    )
    op.create_index(
        "ix_cf_officer_run_kind_status",
        "cf_officer_run",
        ["source_kind", "status"],
        if_not_exists=True,
    )
    op.create_table(
        "cf_officer_listing",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "run_id",
            sa.Uuid(),
            sa.ForeignKey("cf_officer_run.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_kind", sa.String(30), nullable=False),
        sa.Column("registration_number", sa.String(20), nullable=False),
        sa.Column(
            "filer_kind",
            postgresql.ENUM(name="cf_filer_kind", create_type=False),
            nullable=True,
        ),
        sa.Column("committee_name_as_filed", sa.Text(), nullable=True),
        sa.Column("role", sa.String(30), nullable=False),
        sa.Column("name_as_filed", sa.Text(), nullable=False),
        sa.Column("filing_year", sa.Integer(), nullable=True),
        sa.Column("period_start", sa.Date(), nullable=True),
        sa.Column("period_end", sa.Date(), nullable=True),
        sa.Column("observed_on", sa.Date(), nullable=False),
        sa.Column("report_type", sa.String(8), nullable=True),
        sa.Column("amendment_index", sa.Integer(), nullable=True),
        sa.Column(
            "special_election",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("locator", sa.Text(), nullable=False),
        sa.Column("source_hash", sa.String(64), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        if_not_exists=True,
    )
    op.create_index(
        "ix_cf_officer_listing_run",
        "cf_officer_listing",
        ["run_id"],
        if_not_exists=True,
    )
    op.create_index(
        "ix_cf_officer_listing_registration",
        "cf_officer_listing",
        ["registration_number"],
        if_not_exists=True,
    )


def downgrade():
    op.drop_table("cf_officer_listing", if_exists=True)
    op.drop_table("cf_officer_run", if_exists=True)
