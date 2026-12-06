"""Index the filed expenditure purpose used by investigation search.

Revision ID: 0105_finance_purpose_search
Revises: 0104_finance_investigations
"""

from contextlib import ExitStack, contextmanager

from alembic import op
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

revision = "0105_finance_purpose_search"
down_revision = "0104_finance_investigations"
branch_labels = None
depends_on = None

INDEX = "ix_cf_expenditure_row_purpose_trgm"


@contextmanager
def _index_connection():
    with op.get_context().autocommit_block(), ExitStack() as stack:
        conn = op.get_bind()
        url = conn.engine.url
        if url.port == 6543 and (url.host or "").endswith(".pooler.supabase.com"):
            # A transaction pool can give each autocommit statement a different
            # backend. The session port on this same pooler retains the SET.
            engine = create_engine(
                url.set(port=5432), isolation_level="AUTOCOMMIT", poolclass=NullPool
            )
            stack.callback(engine.dispose)
            conn = stack.enter_context(engine.connect())

        previous = conn.scalar(text("SHOW statement_timeout"))
        set_timeout = text("SELECT set_config('statement_timeout', :duration, false)")
        conn.execute(set_timeout, {"duration": "8min"})
        try:
            yield conn
        finally:
            conn.execute(set_timeout, {"duration": previous})


def upgrade() -> None:
    with _index_connection() as conn:
        # PostgreSQL can leave an invalid index after an interrupted concurrent
        # build. IF NOT EXISTS alone would silently keep the unusable index.
        valid = conn.scalar(
            text(
                "SELECT indisvalid FROM pg_index WHERE indexrelid = to_regclass(:name)"
            ),
            {"name": "public." + INDEX},
        )
        if valid is False:
            conn.execute(text(f"DROP INDEX CONCURRENTLY public.{INDEX}"))
        conn.execute(
            text(
                f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {INDEX} ON public.cf_expenditure_row "
                "USING gin (purpose gin_trgm_ops)"
            )
        )


def downgrade() -> None:
    with _index_connection() as conn:
        conn.execute(text(f"DROP INDEX CONCURRENTLY IF EXISTS public.{INDEX}"))
