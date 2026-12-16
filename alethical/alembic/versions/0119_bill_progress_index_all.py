"""Cover every bill, not only summarized ones, with the progress-sort index.

The bill lists now show every bill the database holds, with "Summary unavailable"
where no current plain-language summary exists (#2761). The progress-order index
was partial (``WHERE has_current_summary``), matching the old list gate, so with
the gate gone the planner could no longer walk it: sorting the 2025 regular
session's 10,472 bills by progress measured 53 ms on production as a full sort,
against an index walk of about 2 ms.

This replaces the index atomically with the same key order, minus the predicate.
Downgrade restores the partial index. Bound lock acquisition so an active write
cannot hold up deployment while the migration waits indefinitely.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
# Keep the revision id <= 32 chars — alembic_version.version_num is varchar(32).
revision = "0119_bill_progress_index_all"
down_revision = "0118_policy_ad_manual_mvp"
branch_labels = None
depends_on = None

PROGRESS_INDEX = "ix_bill_session_progress"
COLUMNS = [
    "session_id",
    "status_rank",
    sa.text("latest_action_at DESC NULLS LAST"),
    "file_number",
    "id",
]


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute(f"DROP INDEX IF EXISTS {PROGRESS_INDEX}")
    op.create_index(PROGRESS_INDEX, "bill", COLUMNS)


def downgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute(f"DROP INDEX IF EXISTS {PROGRESS_INDEX}")
    op.create_index(
        PROGRESS_INDEX,
        "bill",
        COLUMNS,
        postgresql_where=sa.text("has_current_summary"),
    )
