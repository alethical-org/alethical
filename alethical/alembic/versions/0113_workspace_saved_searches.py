"""Move private investigations into saved searches and report drafts."""

from alembic import op
import sqlalchemy as sa

revision = "0113_workspace_saved_searches"
down_revision = "0112_account_signup_origin"
branch_labels = None
depends_on = None


def upgrade():
    # Additive columns let the old and new programs serve side by side. An
    # owner’s rows move together on access, outside the schema lock.
    op.add_column(
        "finance_saved_search",
        sa.Column("scope_key", sa.Text(), nullable=True),
        if_not_exists=True,
    )
    op.create_index(
        "ix_workspace_search_scope",
        "finance_saved_search",
        ["owner", "scope_key"],
        unique=True,
        if_not_exists=True,
    )
    for column in ("saved_search_id", "report_id"):
        op.add_column(
            "finance_workspace_investigation",
            sa.Column(column, sa.Uuid(), nullable=True),
            if_not_exists=True,
        )


def downgrade():
    # Older releases ignore these nullable columns. Preserve the pointers even
    # if the reader removed the converted search or draft before rollback, so
    # re-upgrading can never recreate it or overwrite edits to a report.
    pass
