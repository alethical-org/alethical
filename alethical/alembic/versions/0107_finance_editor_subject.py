"""Pin existing team editors to verified accounts and retire shared investor access."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0107_finance_editor_subject"
down_revision = "0106_donor_type_totals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "finance_access_entry",
        sa.Column("editor_subject", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_unique_constraint(
        "uq_finance_access_entry_editor_subject",
        "finance_access_entry",
        ["editor_subject"],
    )
    # A local installation has no Supabase account catalogue. Seed only the
    # verified, active team accounts already admitted at the production cutover.
    op.execute("""
        DO $$ BEGIN
          IF to_regclass('auth.users') IS NOT NULL THEN
            UPDATE finance_access_entry e SET editor_subject = u.id
            FROM auth.users u
            WHERE e.revoked_at IS NULL AND e.is_alethical_team
              AND e.email = lower(u.email) AND u.email_confirmed_at IS NOT NULL
              AND u.deleted_at IS NULL AND NOT u.is_anonymous
              AND (u.banned_until IS NULL OR u.banned_until <= CURRENT_TIMESTAMP)
              AND NOT EXISTS (
                SELECT 1 FROM auth_identity i JOIN user_account a ON a.id = i.user_id
                WHERE i.provider = 'supabase' AND i.provider_subject = u.id::text
                  AND NOT a.is_active
              );
          END IF;
        END $$
    """)
    # An older app instance still serving during deploy must also reject these sessions.
    op.execute(
        "UPDATE finance_research_account SET revoked_at = now() WHERE revoked_at IS NULL"
    )


def downgrade() -> None:
    # Retired shared credentials stay revoked across rollback.
    op.drop_constraint(
        "uq_finance_access_entry_editor_subject", "finance_access_entry", type_="unique"
    )
    op.drop_column("finance_access_entry", "editor_subject")
