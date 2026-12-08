"""A signed-in, listed Alethical.AI account for endpoint tests.

Supabase's own account table is created in the test's transaction, the account is
listed, and every request through ``finance_api`` carries its token. Nothing
escapes the transaction.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import MetaData, Table, text
from sqlalchemy.orm import Session

from alethical.api.auth import get_auth_service
from alethical.api.services import finance_access, finance_account_research
from alethical.api.services.auth import AuthenticatedPrincipal
from alethical.db.session import get_db, get_engine

FINANCE_SUBJECT = str(uuid.UUID(int=201))
FINANCE_EMAIL = "finance-reader@example.test"
FINANCE_TOKEN = "finance-reader-token"


class _ListedAccount:
    def authenticate(self, token):
        if token != FINANCE_TOKEN:
            raise ValueError("Invalid test token")
        return AuthenticatedPrincipal(
            provider="supabase",
            provider_subject=FINANCE_SUBJECT,
            email=FINANCE_EMAIL,
            email_verified=True,
        )


@pytest.fixture()
def finance_db(seed_database):
    # Mirror the stable snapshot Alethical.AI list readers require. The outer
    # transaction still keeps every test write private and rolls it all back.
    with (
        get_engine()
        .connect()
        .execution_options(isolation_level="REPEATABLE READ") as connection
    ):
        transaction = connection.begin()
        with Session(
            bind=connection, join_transaction_mode="create_savepoint"
        ) as session:
            session.execute(text("CREATE SCHEMA IF NOT EXISTS auth"))
            session.execute(
                text("""CREATE TABLE IF NOT EXISTS auth.users (
                id uuid PRIMARY KEY, email text, email_confirmed_at timestamptz,
                deleted_at timestamptz, banned_until timestamptz,
                is_anonymous boolean NOT NULL DEFAULT false)""")
            )
            session.execute(
                text("""INSERT INTO auth.users (id, email, email_confirmed_at)
                VALUES (:id, :email, CURRENT_TIMESTAMP)"""),
                {"id": FINANCE_SUBJECT, "email": FINANCE_EMAIL},
            )
            finance_access.grant(session, FINANCE_EMAIL, team=False)
            session.execute(
                text(
                    "UPDATE finance_access_entry SET editor_subject=:id WHERE email=:email"
                ),
                {"id": FINANCE_SUBJECT, "email": FINANCE_EMAIL},
            )
            # Test snapshots change within a test; saved overview totals must not outlive it.
            finance_account_research.clear_saved_overviews()
            yield session
            finance_account_research.clear_saved_overviews()
        transaction.rollback()


@pytest.fixture()
def finance_api(client, finance_db):
    client.app.dependency_overrides[get_db] = lambda: finance_db
    client.app.dependency_overrides[get_auth_service] = lambda: _ListedAccount()
    client.headers["Authorization"] = f"Bearer {FINANCE_TOKEN}"
    return client


def insert_migration_row(db: Session, table_name: str, **fields) -> None:
    """Seed a historical revision using only the table and defaults present then."""
    table = Table(
        table_name, MetaData(), autoload_with=db.connection(), resolve_fks=False
    )
    db.execute(table.insert().values(**fields))


def insert_migration_snapshot(
    db: Session, *, dataset: str, download_id: str, source_url: str, row_count: int
) -> uuid.UUID:
    identifier = uuid.uuid4()
    insert_migration_row(
        db,
        "cf_snapshot",
        id=identifier,
        dataset=dataset,
        status="loaded",
        download_id=download_id,
        source_url=source_url,
        row_count=row_count,
        byte_size=100,
        content_hash="a" * 64,
        record_set_hash="b" * 64,
        validation_json={},
    )
    return identifier


def lock_finance_fixture(db: Session) -> None:
    """Keep a real 403 test by locking the fixture's verified account."""
    db.execute(
        text(
            "UPDATE auth.users SET banned_until=now() + interval '1 day' WHERE id=:id"
        ),
        {"id": FINANCE_SUBJECT},
    )
