"""A failed inventory cannot silently replace the larger, verified member index."""

from types import SimpleNamespace

import pytest
import sqlalchemy
from sqlalchemy import text

from alethical.db.session import get_engine
from scripts import national_fcc_search as builder


@pytest.fixture
def releases(seed_database, monkeypatch):
    with get_engine().connect() as conn:
        with conn.begin() as transaction:
            conn.execute(
                text("""
                CREATE TEMP TABLE national_fcc_search_release (
                    release_id text PRIMARY KEY, active boolean, filings bigint, saved bigint,
                    unavailable bigint, unchecked bigint, index_through date, saved_updated date
                ) ON COMMIT DROP
            """)
            )
            conn.execute(
                text("""
                INSERT INTO national_fcc_search_release VALUES
                ('live', true, 100, 75, 5, 20, '2026-12-13', '2026-12-15'),
                ('next', false, 110, 80, 5, 25, '2026-12-14', '2026-12-16')
            """)
            )
            from contextlib import contextmanager

            @contextmanager
            def begin():
                with conn.begin_nested():
                    yield conn

            monkeypatch.setattr(
                sqlalchemy,
                "create_engine",
                lambda *a, **kw: SimpleNamespace(begin=begin, dispose=lambda: None),
            )
            yield conn
            transaction.rollback()


def activate(**changes):
    args = dict(target="local", release="next", from_release="live", automatic=True)
    builder.cmd_activate(SimpleNamespace(**(args | changes)))


def active(conn):
    return conn.execute(
        text("SELECT release_id FROM national_fcc_search_release WHERE active")
    ).scalar_one()


@pytest.mark.parametrize(
    "change",
    [
        "index_through = '2026-11-16'",
        "saved_updated = '2026-12-11'",
        "filings = 99, unchecked = 14",
        "saved = 74, unchecked = 31",
        "filings = 111",
        "unchecked = -1, saved = 106",
    ],
)
def test_bad_automatic_replacement_preserves_current_search(releases, change):
    releases.execute(
        text(
            f"UPDATE national_fcc_search_release SET {change} WHERE release_id = 'next'"
        )
    )
    with pytest.raises(ValueError):
        activate()
    assert active(releases) == "live"


def test_good_replacement_and_deliberate_rollback(releases):
    with pytest.raises(ValueError):
        activate(from_release="wrong")
    assert active(releases) == "live"
    activate()
    assert active(releases) == "next"
    activate(release="live", from_release="next", automatic=False)
    assert active(releases) == "live"
