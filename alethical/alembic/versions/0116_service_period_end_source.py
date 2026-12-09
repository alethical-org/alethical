"""Keep the official page that states each legislator service period's end date."""

from alembic import op
import sqlalchemy as sa

revision = "0116_service_period_end_source"
down_revision = "0115_fcc_page_casefold_index"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "legislator_service_period",
        sa.Column("end_date_source_url", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("legislator_service_period", "end_date_source_url")
