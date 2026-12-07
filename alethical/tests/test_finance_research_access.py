"""Retired investor endpoints and tokens cannot open a research session."""

# ruff: noqa: F811 -- pytest injects the imported fixture by name
import hashlib
from datetime import datetime, timedelta, timezone

from alethical.api.auth import get_auth_service
from alethical.db.models import FinanceResearchAccount, FinanceResearchSession
from sqlalchemy import text
from alethical.tests.finance_fixtures import finance_db as db  # noqa: F401


def test_active_legacy_investor_session_is_rejected(client, db):
    account = FinanceResearchAccount(
        email="retired@example.test", password_hash="retired"
    )
    db.add(account)
    db.flush()
    token = "finance_research_" + "a" * 43
    db.add(
        FinanceResearchSession(
            token_digest=hashlib.sha256(token.encode()).hexdigest(),
            account_id=account.id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        )
    )
    db.flush()
    client.app.dependency_overrides[get_auth_service] = lambda: None
    for data in (
        {"email": account.email, "password": "retired"},
        {"password": "retired"},
    ):
        assert (
            client.post("/api/v1/finance/sign-in/research", json=data).status_code
            == 404
        )
    for path in ("/api/v1/finance/access", "/api/v1/finance/workspace/summary"):
        assert (
            client.get(path, headers={"Authorization": f"Bearer {token}"}).status_code
            == 401
        )


def test_research_credentials_and_sessions_have_no_browser_database_access(db):
    for table in ("finance_research_account", "finance_research_session"):
        assert (
            db.scalar(
                text(
                    "SELECT relrowsecurity FROM pg_class WHERE oid = CAST(:name AS regclass)"
                ),
                {"name": table},
            )
            is True
        )
        policies = db.scalar(
            text(
                "SELECT count(*) FROM pg_policies WHERE schemaname = 'public' AND tablename = :name"
            ),
            {"name": table},
        )
        assert policies == 0
        grants = db.scalar(
            text(
                "SELECT count(*) FROM information_schema.table_privileges WHERE table_schema = 'public' AND table_name = :name AND grantee IN ('PUBLIC', 'anon', 'authenticated')"
            ),
            {"name": table},
        )
        assert grants == 0
