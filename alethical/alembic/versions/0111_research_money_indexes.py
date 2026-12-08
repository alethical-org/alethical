"""Index contribution summaries and the small set of outgoing donor refunds."""

from alethical.alembic.index_build import drop_index, ensure_index

revision = "0111_research_money_indexes"
down_revision = "0110_party_approved_spending"
branch_labels = None
depends_on = None

CONTRIBUTIONS = "ix_cf_contribution_year_types"
REFUNDS = "ix_cf_expenditure_donor_refunds"


def upgrade() -> None:
    ensure_index(
        CONTRIBUTIONS,
        "ON public.cf_contribution_row (snapshot_id, year, contrib_type, receipt_type) "
        "INCLUDE (amount)",
    )
    reason = r"^(refund of contributions?|contribution refund|return of (prior|current) year contributions?)\M"
    ensure_index(
        REFUNDS,
        "ON public.cf_expenditure_row (snapshot_id, year) "
        "WHERE affected_committee_reg_num IS NULL AND "
        f"(lower(trim(purpose)) ~ '{reason}' OR lower(trim(type)) ~ '{reason}')",
    )


def downgrade() -> None:
    drop_index(REFUNDS)
    drop_index(CONTRIBUTIONS)
