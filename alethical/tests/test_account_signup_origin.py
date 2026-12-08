"""Only original signup evidence crosses the managed-auth boundary."""

from importlib import import_module
from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import text

from scripts.check_schema_drift import ScratchDatabase, _local_base_url


def test_signup_origin_survives_confirmation_linking_and_later_logins() -> None:
    migration = import_module("alethical.alembic.versions.0112_account_signup_origin")
    with ScratchDatabase(_local_base_url(), "signup_origin") as scratch:
        engine = scratch.engine()
        email, google, historical, delayed, conflict = (uuid4() for _ in range(5))
        with engine.begin() as conn:
            conn.exec_driver_sql("""
                CREATE SCHEMA auth;
                CREATE TABLE auth.users (id uuid PRIMARY KEY, raw_user_meta_data jsonb,
                    raw_app_meta_data jsonb, created_at timestamptz DEFAULT now());
                CREATE TABLE auth.flow_state (id int, referrer text, user_id uuid,
                    linking_target_id uuid, provider_type text);
                CREATE TABLE auth.identities (user_id uuid, provider text, created_at timestamptz);
            """)
            conn.execute(
                text(
                    'INSERT INTO auth.users(id,raw_app_meta_data) VALUES (:id,\'{"provider":"email"}\')'
                ),
                {"id": historical},
            )
            conn.execute(
                text(
                    "INSERT INTO auth.identities VALUES (:id, 'email', now() + interval '20 milliseconds')"
                ),
                {"id": historical},
            )
            conn.execute(
                text("""
                INSERT INTO auth.users(id, raw_app_meta_data) VALUES
                (:delayed, '{"provider":"google"}'), (:conflict, '{"provider":"google"}');
            """),
                {"delayed": delayed, "conflict": conflict},
            )
            conn.execute(
                text("""
                INSERT INTO auth.identities VALUES
                (:delayed, 'google', now() + interval '3 days'), (:conflict, 'email', now());
            """),
                {"delayed": delayed, "conflict": conflict},
            )
            with Operations.context(MigrationContext.configure(conn)):
                migration.upgrade()
            conn.exec_driver_sql("""
                INSERT INTO auth.flow_state (id, referrer, provider_type) VALUES
                (1, 'https://alethical.ai/auth/return?source=google', 'google'),
                (2, 'https://www.alethical.com/auth/callback', 'google');
            """)
        with engine.begin() as conn:
            conn.execute(
                text("""
                INSERT INTO auth.users(id,raw_app_meta_data,raw_user_meta_data) VALUES
                (:email,'{"provider":"email"}','{"alethical_signup_platform":"alethical.com"}'),
                (:google,'{"provider":"google"}','{"alethical_signup_platform":"alethical.com"}');
            """),
                {"email": email, "google": google},
            )
            conn.execute(
                text("UPDATE auth.flow_state SET user_id = :id WHERE id = 1"),
                {"id": google},
            )
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE auth.flow_state SET user_id = :id WHERE id = 2"),
                {"id": google},
            )
            conn.execute(
                text("""
                UPDATE auth.users SET raw_app_meta_data='{"provider":"google"}',
                    raw_user_meta_data='{"alethical_signup_platform":"alethical.ai"}'
                WHERE id=:email
            """),
                {"email": email},
            )
            origins = {
                subject: (platform, method)
                for subject, platform, method in conn.exec_driver_sql(
                    "SELECT subject, platform, method FROM public.account_signup_origin"
                )
            }
            assert origins == {
                email: ("alethical.com", "email"),
                google: ("alethical.ai", "google"),
                historical: (None, "email"),
            }
            conn.execute(text("DELETE FROM auth.users WHERE id = :id"), {"id": google})
            assert (
                conn.exec_driver_sql(
                    "SELECT count(*) FROM public.account_signup_origin"
                ).scalar()
                == 2
            )
            with Operations.context(MigrationContext.configure(conn)):
                migration.downgrade()
        engine.dispose()
