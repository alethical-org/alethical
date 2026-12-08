"""Build Alethical.AI indexes concurrently on one connection with a bounded timeout."""

from contextlib import ExitStack, contextmanager

from alembic import op
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool


@contextmanager
def index_connection():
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


def ensure_index(name: str, definition: str) -> None:
    """Retry interrupted concurrent builds that left an invalid index behind."""
    with index_connection() as conn:
        valid = conn.scalar(
            text(
                "SELECT indisvalid FROM pg_index WHERE indexrelid = to_regclass(:name)"
            ),
            {"name": "public." + name},
        )
        if valid is False:
            conn.execute(text(f"DROP INDEX CONCURRENTLY public.{name}"))
        conn.execute(
            text(f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {name} {definition}")
        )


def drop_index(name: str) -> None:
    with index_connection() as conn:
        conn.execute(text(f"DROP INDEX CONCURRENTLY IF EXISTS public.{name}"))
