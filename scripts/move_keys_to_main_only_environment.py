"""Move the production keys from repository secrets into the main-only environment.

A repository secret is readable by a workflow on any branch, so an unreviewed
branch could add a workflow that reads every key. A secret in the
`production-keys` environment is readable only by a job that names that
environment, and the environment admits only runs from `main`. GitHub never
returns a secret's value, so only a workflow that already holds the values can
move them; this script runs inside that workflow
(`.github/workflows/move-keys-to-main-only-environment.yml`) and never prints a value.

  copy    saves each value as an environment secret through GitHub's command-line
          tool, which encrypts it. Repository copies are left in place.
  delete  for each key, confirms the environment holds it, then deletes the
          repository copy. A key missing from the environment is never deleted.

Values arrive as environment variables named exactly like the keys. GitHub's
API needs MOVE_KEYS_TOKEN: a fine-grained token for this repository with
Secrets and Environments read and write.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

REPOSITORY = "alethical-org/alethical"
ENVIRONMENT = "production-keys"
KEYS = (
    "ALETHICAL_EDGE_SECRET",
    "CLOUDFLARE_API_TOKEN",
    "CLOUDFLARE_R2_ACCESS_KEY_ID",
    "CLOUDFLARE_R2_BUCKET",
    "CLOUDFLARE_R2_ENDPOINT",
    "CLOUDFLARE_R2_SECRET_ACCESS_KEY",
    "CLOUDFLARE_ZONE_ID",
    "OPENAI_API_KEY",
    "RAILWAY_TOKEN",
    "REPO_SETTINGS_TOKEN",
    "SUPABASE_DB_PASSWORD",
    "SUPABASE_OAUTH_CLIENT_ID",
    "SUPABASE_OAUTH_CLIENT_SECRET",
    "SUPABASE_OAUTH_REFRESH_TOKEN",
    "SUPABASE_PROJECT_URL",
    "SUPABASE_STORAGE_S3_ACCESS_KEY_ID",
    "SUPABASE_STORAGE_S3_ENDPOINT",
    "SUPABASE_STORAGE_S3_REGION",
    "SUPABASE_STORAGE_S3_SECRET_ACCESS_KEY",
    "VERCEL_ORG_ID",
    "VERCEL_PROJECT_ID",
    "VERCEL_TOKEN",
)


def api(
    method: str, path: str, token: str, body: dict | None = None
) -> tuple[int, dict]:
    request = urllib.request.Request(
        f"https://api.github.com/repos/{REPOSITORY}/{path}",
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "User-Agent": "alethical-ci",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as error:
        return error.code, {}


def save(name: str, value: str, token: str) -> bool:
    """Save one environment secret; GitHub's command-line tool encrypts it."""
    saved = subprocess.run(
        ["gh", "secret", "set", name, "--env", ENVIRONMENT, "--repo", REPOSITORY],
        input=value,
        text=True,
        capture_output=True,
        env={**os.environ, "GH_TOKEN": token},
        check=False,
    )
    return saved.returncode == 0


def copy(token: str) -> list[str]:
    problems = []
    for name in KEYS:
        value = os.environ.get(name, "")
        if not value:
            print(f"- {name}: no repository value to copy")
        elif save(name, value, token):
            print(f"- {name}: copied")
        else:
            problems.append(f"{name}: copy failed")
    return problems


def delete(token: str) -> list[str]:
    problems = []
    for name in KEYS:
        status, _ = api("GET", f"environments/{ENVIRONMENT}/secrets/{name}", token)
        if status != 200:
            problems.append(f"{name}: not in {ENVIRONMENT}; repository copy kept")
            continue
        status, _ = api("DELETE", f"actions/secrets/{name}", token)
        if status in (204, 404):
            print(
                f"- {name}: repository copy {'deleted' if status == 204 else 'absent'}"
            )
        else:
            problems.append(f"{name}: delete failed (HTTP {status})")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=("copy", "delete"))
    args = parser.parse_args()
    token = os.environ.get("MOVE_KEYS_TOKEN", "")
    if not token:
        print("MOVE_KEYS_TOKEN is not set in the production-keys environment.")
        return 1
    problems = copy(token) if args.step == "copy" else delete(token)
    for problem in problems:
        print(f"! {problem}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
