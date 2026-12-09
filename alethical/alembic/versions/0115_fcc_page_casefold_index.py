"""Index the few station-file pages holding a casefold-expanding character."""

from alethical.alembic.index_build import drop_index, ensure_index

revision = "0115_fcc_page_casefold_index"
down_revision = "0114_committee_officer_listings"
branch_labels = None
depends_on = None

NAME = "ix_fcc_page_casefold_expansion"
# A copy of alethical.db.models.FCC_CASEFOLD_EXPANSION_PATTERN: the query must
# repeat this predicate exactly for the planner to use the index.
PATTERN = "[ßİŉſǰẖẗẘẙẚẞKﬀﬁﬂﬃﬄﬅﬆ]"


def upgrade() -> None:
    ensure_index(NAME, f"ON public.fcc_page (content_hash) WHERE text ~ '{PATTERN}'")


def downgrade() -> None:
    drop_index(NAME)
