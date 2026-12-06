"""Measure only the active contribution file for its Donors overview."""

from alembic import op
from sqlalchemy import text

revision = "0106_donor_type_totals"
down_revision = "0105_finance_purpose_search"
branch_labels = None
depends_on = None


CURRENT_FILE_TOTALS = """
WITH target AS MATERIALIZED (
    SELECT s.id, s.row_count FROM cf_current_release p
    JOIN cf_release r ON r.id = p.release_id AND r.status = 'published'
    JOIN cf_snapshot s ON s.id = r.contributions_snapshot_id
    WHERE p.id AND s.status = 'loaded' AND s.contribution_type_totals IS NULL
), groups AS (
    SELECT g.contrib_type AS filed_type, count(*) AS records,
           CASE WHEN count(*) = count(g.amount)
                THEN sum(g.amount)::text END AS itemized_amount
    FROM cf_contribution_row g JOIN target t ON t.id = g.snapshot_id
    GROUP BY g.contrib_type
), measured AS (
    SELECT coalesce(jsonb_agg(to_jsonb(groups)), '[]'::jsonb) AS totals,
           coalesce(sum(records), 0) AS row_count FROM groups
)
UPDATE cf_snapshot s SET contribution_type_totals = m.totals
FROM target t, measured m
WHERE s.id = t.id AND s.status = 'loaded' AND t.row_count = m.row_count
  AND s.contribution_type_totals IS NULL
"""


def upgrade() -> None:
    # Commit the additive column before reading the large file, so the aggregate
    # never holds a schema lock that could block unrelated snapshot readers.
    with op.get_context().autocommit_block():
        op.execute(
            "ALTER TABLE cf_snapshot ADD COLUMN IF NOT EXISTS contribution_type_totals JSONB"
        )
    # The column is already committed. SET LOCAL and the measurement run in
    # one transaction even on a transaction pool. A failure rolls both back.
    conn = op.get_bind()
    previous = conn.scalar(text("SHOW statement_timeout"))
    set_timeout = text("SELECT set_config('statement_timeout', :duration, true)")
    conn.execute(set_timeout, {"duration": "60s"})
    op.execute(CURRENT_FILE_TOTALS)
    conn.execute(set_timeout, {"duration": previous})


def downgrade() -> None:
    op.drop_column("cf_snapshot", "contribution_type_totals")
