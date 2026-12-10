"""The manual-MVP policy ad columns go on and come off cleanly, and back on again."""

import os
from pathlib import Path
import subprocess
import sys

from sqlalchemy import inspect, text

from scripts.check_schema_drift import ScratchDatabase, _local_base_url

ROOT = Path(__file__).resolve().parents[2]
ADDED = {
    "review_contact_other",
    "author_name",
    "author_organization",
    "public_message",
    "captions_file_id",
    "prepared_at",
}


def test_manual_mvp_migration_round_trips():
    with ScratchDatabase(_local_base_url(), "policy_ad_manual_mvp") as scratch:
        engine = scratch.engine()
        try:

            def migrate(direction, revision):
                result = subprocess.run(
                    [sys.executable, "-m", "alembic", "-c", "alembic.ini"]
                    + [direction, revision],
                    cwd=ROOT,
                    env={
                        **os.environ,
                        "DATABASE_URL": scratch.url.render_as_string(
                            hide_password=False
                        ),
                        "ALETHICAL_DATABASE_TARGET": "local",
                    },
                    capture_output=True,
                    text=True,
                    check=False,
                )
                assert result.returncode == 0, result.stdout + result.stderr

            def columns():
                return {
                    c["name"] for c in inspect(engine).get_columns("policy_ad_revision")
                }

            def payer_nullable():
                return {
                    c["name"]: c["nullable"]
                    for c in inspect(engine).get_columns("policy_ad_revision")
                    if c["name"] in {"payer_name", "sponsor_type"}
                }

            def event_kinds():
                with engine.connect() as conn:
                    return conn.execute(
                        text(
                            "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                            "WHERE conname = 'ck_policy_ad_event_kind'"
                        )
                    ).scalar_one()

            migrate("upgrade", "0118_policy_ad_manual_mvp")
            assert ADDED <= columns()
            assert "prepared" in event_kinds()
            assert payer_nullable() == {"payer_name": True, "sponsor_type": True}
            migrate("downgrade", "0117_policy_ads")
            assert not (ADDED & columns())
            assert "prepared" not in event_kinds()
            assert payer_nullable() == {"payer_name": False, "sponsor_type": False}
            migrate("upgrade", "0118_policy_ad_manual_mvp")
            assert ADDED <= columns()
            assert "prepared" in event_kinds()
        finally:
            engine.dispose()
