"""Index the filed expenditure purpose used by investigation search.

Revision ID: 0105_finance_purpose_search
Revises: 0104_finance_investigations
"""

from alethical.alembic.index_build import drop_index, ensure_index

revision = "0105_finance_purpose_search"
down_revision = "0104_finance_investigations"
branch_labels = None
depends_on = None

INDEX = "ix_cf_expenditure_row_purpose_trgm"


def upgrade() -> None:
    ensure_index(
        INDEX,
        "ON public.cf_expenditure_row USING gin (purpose gin_trgm_ops)",
    )


def downgrade() -> None:
    drop_index(INDEX)
