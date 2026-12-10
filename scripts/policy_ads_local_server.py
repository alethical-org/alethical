#!/usr/bin/env python3
"""Run the real Alethical API locally for policy ads testing, with fixed test sign-ins.

Guide: docs/operations/policy-ads-local-testing.md.

The app is the real `create_app()`. Only 3 things change, all inside this process:

- Sign-in: fixed local test tokens replace Supabase through `app.dependency_overrides`
  (no environment variable turns them on, so no deployment can).
- Files: policy ad uploads go to a folder on this machine and play from this server.
- Background work: the app's start-up jobs (emails, source refresh, mail reading) do
  not run, and email, error alerts and paid AI calls are switched off.

It refuses to start unless the database is the local `alethical_policy_ads_e2e`
database and `ALETHICAL_DATABASE_TARGET` is not `production`.

    uv run python scripts/policy_ads_local_server.py            # http://127.0.0.1:8765
    uv run python scripts/policy_ads_local_server.py --port 8770
"""

import argparse
import re
import hashlib
import os
import shutil
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATABASE_PREFIX = "alethical_policy_ads_e2e"
# A second copy (say, for one tester while another uses the first) is named
# POLICY_ADS_E2E_DATABASE=alethical_policy_ads_e2e_<suffix>; nothing else is allowed.
DATABASE_NAME = os.environ.get("POLICY_ADS_E2E_DATABASE", "").strip() or DATABASE_PREFIX
if not re.fullmatch(rf"{DATABASE_PREFIX}(_[a-z0-9]+)?", DATABASE_NAME):
    raise SystemExit(
        f"Refusing: POLICY_ADS_E2E_DATABASE must be {DATABASE_PREFIX} or "
        f"{DATABASE_PREFIX}_<letters or digits>."
    )
DEFAULT_DATABASE_URL = (
    f"postgresql+psycopg://alethical:alethical@localhost:54329/{DATABASE_NAME}"
)
DEFAULT_PORT = 8765
FILES_DIR = Path(
    os.environ.get("POLICY_ADS_E2E_FILES_DIR") or ROOT / ".tmp" / "policy-ads-e2e-files"
)
LOCAL_HOSTS = {"localhost", "127.0.0.1"}

# The local dev servers that may call this API: alethical.com's Expo web server and
# Alethical.AI's Vite server (apps/alethical-ai/vite.config.ts).
CORS_ORIGINS = ",".join(
    f"http://{host}:{port}"
    for port in (19006, 8081, 8082, 5174)
    for host in ("localhost", "127.0.0.1")
)

# Fixed local test tokens. Each is the whole bearer token a test sends; none is a
# credential anywhere else. Emails use the reserved example.com domain.
#   finance: passes Alethical.AI's customer check (require_finance_access)
#   admin:   passes the Alethical admin check (administrator_access / require_admin)
ROLES: dict[str, dict] = {
    "e2e-buyer-a": {
        "email": "e2e-buyer-a@example.com",
        "name": "E2E test Buyer A",
        "finance": True,
        "admin": False,
    },
    "e2e-buyer-b": {
        "email": "e2e-buyer-b@example.com",
        "name": "E2E test Buyer B",
        "finance": True,
        "admin": False,
    },
    "e2e-admin": {
        "email": "e2e-admin@example.com",
        "name": "E2E test Admin",
        "finance": True,
        "admin": True,
    },
    "e2e-candidate-owner": {
        "email": "e2e-candidate-owner@example.com",
        "name": "E2E test Candidate Owner",
        "finance": False,
        "admin": False,
    },
    "e2e-stranger": {
        "email": "e2e-stranger@example.com",
        "name": "E2E test Stranger",
        "finance": False,
        "admin": False,
    },
}

# Set before any `alethical` import: the app reads `.env` from the folders above
# and only fills names that are not set yet, so an empty value here wins.
SWITCHED_OFF = {
    "ALETHICAL_DEV_AUTH_TOKEN": "",
    "SUPABASE_URL": "",
    "SUPABASE_PUBLISHABLE_KEY": "",
    "SUPABASE_ANON_KEY": "",
    "SUPABASE_PROJECT_URL": "",
    "SUPABASE_DB_PASSWORD": "",
    "POLICY_AD_SUPABASE_BUCKET": "",
    "OPENAI_API_KEY": "",
    "RESEND_API_KEY": "",
    "SENTRY_DSN": "",
    "ALETHICAL_EMAIL_ENABLED": "false",
    "ALETHICAL_COMMENT_EMAIL_ENABLED": "false",
    "ALETHICAL_PROFILE_CLAIM_EMAIL_ENABLED": "false",
    "ALETHICAL_SOURCE_REFRESH_DISPATCH_ENABLED": "false",
    "ALETHICAL_MAIL_ANALYSIS_ENABLED": "false",
    "ALETHICAL_MAIL_UPLOAD_ENABLED": "false",
}


def prepare_environment(port: int = DEFAULT_PORT) -> str:
    """Point this process at the local test database, or refuse."""
    os.environ.setdefault("DATABASE_URL", DEFAULT_DATABASE_URL)
    os.environ.setdefault("ALETHICAL_DATABASE_TARGET", "local")
    os.environ.setdefault("ALETHICAL_CORS_ORIGINS", CORS_ORIGINS)
    os.environ.setdefault("POLICY_ADS_E2E_PUBLIC_BASE", f"http://127.0.0.1:{port}")
    for name, value in SWITCHED_OFF.items():
        os.environ[name] = value
    url = os.environ["DATABASE_URL"]
    parsed = urlparse(url.replace("postgresql+psycopg://", "postgresql://", 1))
    target = os.environ["ALETHICAL_DATABASE_TARGET"].strip()
    problems = []
    if parsed.hostname not in LOCAL_HOSTS:
        problems.append(f"database host {parsed.hostname!r} is not localhost")
    if target == "production":
        problems.append("ALETHICAL_DATABASE_TARGET is production")
    if (parsed.path or "").lstrip("/") != DATABASE_NAME:
        problems.append(f"database is not {DATABASE_NAME}")
    if problems:
        raise SystemExit("Refusing to start: " + "; ".join(problems) + ".")
    return url


# The keys the API gives stored files: "policy-ads/<id>" (policy_ads.save_file) and
# "profile-videos/<kind>/<profile>/<id>" with "-captions" for captions
# (profile_owner_content). Lowercase letters, digits and dashes only, so never `..`.
_PART = r"[0-9a-z][0-9a-z-]{0,99}"
FILE_KEY = re.compile(rf"(policy-ads/{_PART}|profile-videos/{_PART}/{_PART}/{_PART})")


class LocalFileStore:
    """Policy ad and profile video files in a folder on this machine.

    Reading never turns a key into a path: it looks the key up among the files the
    folder holds, skipping links. Writing accepts only the API's own key shapes and
    a path that stays inside the folder with no link on the way, so `..`, an absolute
    path or a link out of the folder never reaches a file.
    """

    def __init__(self, folder: Path) -> None:
        self.root = os.path.realpath(folder)

    def put_and_verify(self, key: str, path: str, expected_sha256: str) -> None:
        if not FILE_KEY.fullmatch(key):
            raise ValueError("Not a stored file key")
        target = os.path.normpath(os.path.join(self.root, key))
        if not target.startswith(self.root + os.sep):
            raise ValueError("File key outside the test folder")
        # Checked before any folder is made: a link on the way would lead out.
        if os.path.realpath(target) != target:
            raise ValueError("File key leads through a link")
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(path, target)
        with open(target, "rb") as stored:
            matches = hashlib.sha256(stored.read()).hexdigest() == expected_sha256
        if not matches:
            os.remove(target)
            raise OSError("Stored file does not match its checksum")

    def held(self) -> dict[str, Path]:
        """Every stored file by its key, links left out."""
        found = {}
        for folder, _, names in os.walk(self.root):
            for name in names:
                path = Path(folder, name)
                if not path.is_symlink():
                    found[path.relative_to(self.root).as_posix()] = path
        return found

    def find(self, key: str) -> Path | None:
        """The stored file for a key, or None when the folder holds no such file."""
        if not FILE_KEY.fullmatch(key):
            return None
        return self.held().get(key)

    def url(self, key: str, seconds: int) -> str:
        if self.find(key) is None:
            raise FileNotFoundError("No stored file for that key")
        base = os.environ["POLICY_ADS_E2E_PUBLIC_BASE"].rstrip("/")
        return f"{base}/e2e-files/{key}?expires={seconds}"


def _media_type(path: Path) -> str:
    head = path.read_bytes()[:16]
    if head[4:8] == b"ftyp":
        return "video/mp4"
    if head.startswith(b"WEBVTT"):
        return "text/vtt"
    if head.startswith(b"\x1aE\xdf\xa3"):
        return "video/webm"
    return "application/octet-stream"


def build_app():
    """The real API with test sign-ins, a local file store and no start-up jobs.

    No `from __future__ import annotations` in this file: FastAPI must see the
    dependency annotations below as real types, not strings.
    """
    from fastapi import Depends, Header, Request
    from fastapi.responses import FileResponse
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from alethical.api.auth import get_optional_current_user
    from alethical.api.finance_access import no_access, require_finance_access
    from alethical.api.main import create_app
    from alethical.api.problems import problem_exception
    from alethical.api.routers.admin import administrator_access
    from alethical.api.services import policy_ad_files
    from alethical.api.services.finance_access import FinanceAccount
    from alethical.api.services.finance_reader_sources import ReaderSources
    from alethical.db.models import UserAccount
    from alethical.db.session import get_db

    store = LocalFileStore(FILES_DIR)
    policy_ad_files.store = lambda: store

    app = create_app()

    @asynccontextmanager
    async def no_background_jobs(_app):
        yield

    app.router.lifespan_context = no_background_jobs

    def role(authorization: str | None) -> tuple[str, dict] | None:
        """None when signed out; 401 for a token that is not a test token."""
        if not authorization:
            return None
        if not authorization.startswith("Bearer "):
            raise problem_exception(401, "Unauthorized", "Bearer token required")
        token = authorization.removeprefix("Bearer ").strip()
        if token not in ROLES:
            raise problem_exception(401, "Unauthorized", "Sign in again to continue.")
        return token, ROLES[token]

    def test_user(
        authorization: str | None = Header(default=None),
        db: Session = Depends(get_db),
    ):
        found = role(authorization)
        if found is None:
            return None
        _, details = found
        user = db.scalar(
            select(UserAccount).where(UserAccount.primary_email == details["email"])
        )
        if user is None:
            user = UserAccount(
                primary_email=details["email"],
                display_name=details["name"],
                is_active=True,
            )
            db.add(user)
            db.commit()
        return user

    def test_finance_access(
        request: Request,
        authorization: str | None = Header(default=None),
        db: Session = Depends(get_db),
    ) -> FinanceAccount:
        found = role(authorization)
        if found is None:
            raise problem_exception(401, "Unauthorized", "Sign in to continue.")
        token, details = found
        if not details["finance"]:
            raise no_access()
        request.state.finance_reader_sources = ReaderSources(db)
        return FinanceAccount(token, details["email"], False, False)

    def test_administrator_access(
        authorization: str | None = Header(default=None),
    ) -> bool:
        found = role(authorization)
        if found is None:
            raise problem_exception(401, "Unauthorized", "Sign in to continue.")
        return bool(found[1]["admin"])

    app.dependency_overrides[get_optional_current_user] = test_user
    app.dependency_overrides[require_finance_access] = test_finance_access
    app.dependency_overrides[administrator_access] = test_administrator_access

    @app.get("/e2e-files/{key:path}", include_in_schema=False)
    def local_file(key: str):
        path = store.find(key)
        if path is None:
            raise problem_exception(404, "Not Found", "File not found")
        return FileResponse(path, media_type=_media_type(path))

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--host", default="127.0.0.1", choices=sorted(LOCAL_HOSTS))
    args = parser.parse_args()
    url = prepare_environment(args.port)
    import uvicorn

    app = build_app()
    print(f"Policy ads test API on http://{args.host}:{args.port} using {url}")
    print("Test sign-ins: docs/operations/policy-ads-local-testing.md, section 3")
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
