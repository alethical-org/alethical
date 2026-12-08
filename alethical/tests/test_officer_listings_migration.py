"""The officer listing tables survive an upgrade, downgrade, upgrade round trip."""

import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from alethical.db.session import get_database_url
from alethical.tests.local_database_guard import assert_local_database


def test_officer_listings_upgrade_downgrade_upgrade():
    source_url = get_database_url()
    assert_local_database(source_url, os.environ.get("ALETHICAL_DATABASE_TARGET"))
    name = f"alethical_officer_migration_{uuid4().hex[:12]}"
    url = make_url(source_url).set(database=name)
    admin = create_engine(
        make_url(source_url).set(database="postgres"), isolation_level="AUTOCOMMIT"
    )
    isolated = create_engine(url)
    root = Path(__file__).resolve().parents[2]

    def migrate(*args):
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "-c", "alembic.ini", *args],
            cwd=root,
            env={
                **os.environ,
                "DATABASE_URL": url.render_as_string(hide_password=False),
                "ALETHICAL_DATABASE_TARGET": "local",
            },
            text=True,
            capture_output=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr

    def tables():
        with isolated.connect() as db:
            return set(inspect(db).get_table_names())

    with admin.connect() as db:
        db.execute(text(f'CREATE DATABASE "{name}"'))
    try:
        migrate("upgrade", "head")
        assert {"cf_officer_run", "cf_officer_listing"} <= tables()
        run = uuid4()
        with isolated.begin() as db:
            db.execute(
                text(
                    "INSERT INTO cf_officer_run(id, source_kind, started_at, status)"
                    " VALUES (:id, 'registration_page', now(), 'published')"
                ),
                {"id": run},
            )
            db.execute(
                text(
                    "INSERT INTO cf_officer_listing(id, run_id, source_kind,"
                    " registration_number, filer_kind, role, name_as_filed, observed_on,"
                    " source_url, locator, source_hash, fetched_at) VALUES (:id, :run,"
                    " 'registration_page', '1', 'party_unit', 'Chair', 'A', current_date,"
                    " 'u', 'l', 'h', now())"
                ),
                {"id": uuid4(), "run": run},
            )
        migrate("downgrade", "0113_workspace_saved_searches")
        assert not {"cf_officer_run", "cf_officer_listing"} & tables()
        migrate("upgrade", "head")
        assert {"cf_officer_run", "cf_officer_listing"} <= tables()
    finally:
        isolated.dispose()
        with admin.connect() as db:
            db.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()
