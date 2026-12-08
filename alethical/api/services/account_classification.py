"""Shared reader exclusions. These rules never grant administrator access."""

from __future__ import annotations

import os
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from alethical.db.schema import load_schema

TEAM_EMAILS = frozenset(
    {
        "angelzierden@gmail.com",
        "angel@alethical.com",
        "eug@alethical.com",
        "alethicaldev@gmail.com",
        "alexia@alethical.com",
        "joe@alethical.com",
        "afnetter@gmail.com",
        "joseph.fleishman@gmail.com",
        "ask@alethical.com",
        "elopinyoga@gmail.com",
        "elopinmisc@gmail.com",
        "eugenelopin@gmail.com",
        "adaonstoa@gmail.com",
        "rohan.mishra1997@gmail.com",
    }
)


def canonical_account_email(email: str | None) -> str:
    """Normalize same-mailbox aliases for exclusion only, never authorization."""
    address = (email or "").strip().lower()
    local, separator, domain = address.rpartition("@")
    if not separator:
        return address
    local = local.split("+", 1)[0]
    if domain in {"gmail.com", "googlemail.com"}:
        domain = "gmail.com"
        local = local.replace(".", "")
    return f"{local}@{domain}"


TEST_DOMAINS = frozenset({"example.com", "example.org", "example.net", "test.invalid"})
TEAM_MAILBOXES = frozenset(canonical_account_email(value) for value in TEAM_EMAILS)
# Tags from the signup verification runs. A personal team alias can also use '+'.
SIGNUP_TEST_TAGS = frozenset(
    {
        "1734-20260821-0140a",
        "1734-live-b-20260822",
        "1734-live-c-20260822",
        "alethical-ai-signup-20261207152257",
    }
)


def configured_subjects(setting: str) -> set[str]:
    return {
        value.strip()
        for value in os.environ.get(setting, "").split(",")
        if value.strip()
    }


def is_testing_email(email: str | None) -> bool:
    address = canonical_account_email(email)
    return address.rpartition("@")[2] in TEST_DOMAINS or (
        address in TEAM_MAILBOXES
        and (email or "").lower().partition("@")[0].partition("+")[2]
        in SIGNUP_TEST_TAGS
    )


def excluded_provider_subjects() -> set[str]:
    return (
        configured_subjects("TRAFFIC_EXCLUDED_ACCOUNT_IDS")
        | configured_subjects("ALETHICAL_TEST_ACCOUNT_IDS")
        | configured_subjects("ALETHICAL_ADMIN_ACCOUNT_IDS")
    )


def is_team_or_test(
    *,
    email: str | None,
    provider_subject: str | None = None,
    excluded: set[str] | None = None,
) -> bool:
    subjects = excluded if excluded is not None else excluded_provider_subjects()
    address = canonical_account_email(email)
    return bool(
        provider_subject in subjects
        or address in TEAM_MAILBOXES
        or address.rpartition("@")[2] in TEST_DOMAINS
    )


def excluded_local_user_ids(db: Session, excluded: set[str] | None = None) -> set[UUID]:
    """An excluded identity excludes the entire linked Alethical account."""
    schema = load_schema()
    subjects = excluded if excluded is not None else excluded_provider_subjects()
    users = db.execute(
        select(schema.UserAccount.id, schema.UserAccount.primary_email)
    ).all()
    result = {
        user_id
        for user_id, email in users
        if is_team_or_test(email=email, excluded=subjects)
    }
    identities = db.execute(
        select(
            schema.AuthIdentity.user_id,
            schema.AuthIdentity.email,
            schema.AuthIdentity.provider_subject,
        ).where(schema.AuthIdentity.provider == "supabase")
    ).all()
    result.update(
        user_id
        for user_id, email, subject in identities
        if is_team_or_test(email=email, provider_subject=subject, excluded=subjects)
    )
    return result
