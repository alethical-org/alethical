"""Index the filed expenditure purpose used by investigation search.

Revision ID: 0105_finance_purpose_search
Revises: 0104_finance_investigations
"""

from alembic import op
from sqlalchemy import text

revision = "0105_finance_purpose_search"
down_revision = "0104_finance_investigations"
branch_labels = None
depends_on = None

INDEX = "ix_cf_expenditure_row_purpose_trgm"


def upgrade() -> None:
    with op.get_context().autocommit_block():
        # PostgreSQL can leave an invalid index after an interrupted concurrent
        # build. IF NOT EXISTS alone would silently keep the unusable index.
        valid = op.get_bind().scalar(
            text(
                "SELECT indisvalid FROM pg_index WHERE indexrelid = to_regclass(:name)"
            ),
            {"name": "public." + INDEX},
        )
        if valid is False:
            op.execute(f"DROP INDEX CONCURRENTLY public.{INDEX}")
        op.execute(
            f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {INDEX} ON public.cf_expenditure_row "
            "USING gin (purpose gin_trgm_ops)"
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute(f"DROP INDEX CONCURRENTLY IF EXISTS public.{INDEX}")
