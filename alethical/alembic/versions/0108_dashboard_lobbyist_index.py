"""Index filed lobbyist contributions by release and year."""

from alethical.alembic.index_build import drop_index, ensure_index

revision = "0108_dashboard_lobbyist_index"
down_revision = "0107_finance_editor_subject"
branch_labels = None
depends_on = None

INDEX = "ix_cf_contribution_row_lobbyist_year"


def upgrade() -> None:
    ensure_index(
        INDEX,
        "ON public.cf_contribution_row (snapshot_id, year, contrib_reg_num) "
        "WHERE contrib_type = 'Lobbyist' AND receipt_type = 'Contribution'",
    )


def downgrade() -> None:
    drop_index(INDEX)
