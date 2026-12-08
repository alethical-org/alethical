"""Large Alethical.AI migrations keep their longer timeout on the single operation."""

# ruff: noqa: F811

from importlib import import_module

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import event, text

from alethical.tests.test_election_source_review_concurrency import isolated_engine  # noqa: F401


@pytest.mark.parametrize("interrupt", [False, True])
@pytest.mark.parametrize(
    "name, statement_start, expected",
    [
        ("0105_finance_purpose_search", "CREATE INDEX CONCURRENTLY", "8min"),
        ("0108_dashboard_lobbyist_index", "CREATE INDEX CONCURRENTLY", "8min"),
        ("0106_donor_type_totals", "WITH target AS MATERIALIZED", "1min"),
    ],
)
def test_finance_migration_restores_custom_timeout(
    isolated_engine, interrupt, name, statement_start, expected
):
    migration = import_module(f"alethical.alembic.versions.{name}")
    seen = []
    with isolated_engine.connect() as conn:
        conn.execute(text("SET statement_timeout='37s'"))
        conn.commit()

        def capture(_conn, cursor, statement, *_):
            if statement.lstrip().startswith(statement_start):
                cursor.execute("SHOW statement_timeout")
                seen.append(cursor.fetchone()[0])
                if interrupt:
                    raise RuntimeError("simulated interruption")

        event.listen(conn, "before_cursor_execute", capture)
        try:
            ctx = MigrationContext.configure(conn)

            def upgrade():
                with Operations.context(ctx), ctx.begin_transaction():
                    migration.upgrade()

            if interrupt:
                with pytest.raises(RuntimeError, match="simulated interruption"):
                    upgrade()
            else:
                upgrade()
            assert conn.scalar(text("SHOW statement_timeout")) == "37s"
            assert seen == [expected]
        finally:
            event.remove(conn, "before_cursor_execute", capture)
            conn.execute(text("RESET statement_timeout"))
            conn.commit()


def test_concurrent_migration_pins_the_same_supabase_project(
    isolated_engine, monkeypatch
):
    from alethical.alembic import index_build

    local = isolated_engine.url
    pooler = local.set(host="test.pooler.supabase.com", port=6543)
    factory = index_build.create_engine
    opened = []

    def open_local(url, **options):
        opened.append(url)
        return factory(local, **options)

    monkeypatch.setattr(index_build, "create_engine", open_local)
    with isolated_engine.connect() as conn:
        monkeypatch.setattr(conn.engine, "url", pooler)
        ctx = MigrationContext.configure(conn)
        with (
            Operations.context(ctx),
            ctx.begin_transaction(),
            index_build.index_connection() as pinned,
        ):
            assert pinned is not conn
            assert pinned.scalar(text("SHOW statement_timeout")) == "8min"
    assert opened == [pooler.set(port=5432)]
