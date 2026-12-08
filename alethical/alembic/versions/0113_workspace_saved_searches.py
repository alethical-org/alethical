"""Move private investigations into saved searches and report drafts."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.orm import Session

revision = "0113_workspace_saved_searches"
down_revision = "0112_account_signup_origin"
branch_labels = None
depends_on = None


def upgrade():
    from alethical.api.services import workspace_saved_searches as saved
    from alethical.db.models import WorkspaceInvestigation, WorkspaceSavedSearch

    op.add_column(
        "finance_saved_search", sa.Column("scope_key", sa.Text(), nullable=True)
    )
    op.create_index(
        "ix_workspace_search_scope",
        "finance_saved_search",
        ["owner", "scope_key"],
        unique=True,
    )
    for column in ("saved_search_id", "report_id"):
        op.add_column(
            "finance_workspace_investigation",
            sa.Column(column, sa.Uuid(), nullable=True),
        )
    with Session(bind=op.get_bind()) as db:
        seen = set()
        for row in db.scalars(
            sa.select(WorkspaceSavedSearch).order_by(
                WorkspaceSavedSearch.created_at, WorkspaceSavedSearch.id
            )
        ):
            key = saved.search_key(row.context, row.matter_id)
            if (row.owner, key) not in seen:
                row.scope_key = key
                seen.add((row.owner, key))
        db.flush()
        for row in db.scalars(
            sa.select(WorkspaceInvestigation).order_by(
                WorkspaceInvestigation.created_at, WorkspaceInvestigation.id
            )
        ):
            saved.convert(db, row)
        db.commit()


def downgrade():
    # Reports may already have reader edits. Keep them and the original saves.
    op.drop_index("ix_workspace_search_scope", table_name="finance_saved_search")
    op.drop_column("finance_saved_search", "scope_key")
    for column in ("saved_search_id", "report_id"):
        op.drop_column("finance_workspace_investigation", column)
