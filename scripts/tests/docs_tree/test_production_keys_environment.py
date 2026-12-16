import re
from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
WORKFLOWS = ROOT / ".github" / "workflows"
SETTINGS = ROOT / "docs" / "operations" / "repo-and-service-settings.md"
PRODUCTION_ENVIRONMENT = "production-keys"

# Ignore closing braces inside Actions string literals. The reference scan also
# skips literals so documentation embedded in an expression isn't a key lookup.
STRING_LITERAL = r"'(?:[^']|'')*'"
EXPRESSION = re.compile(rf"\$\{{\{{((?:{STRING_LITERAL}|[^'}}]|\}}(?!\}}))*?)\}}\}}")
SECRET_REFERENCE = re.compile(
    rf"{STRING_LITERAL}|\bsecrets\s*(?:\.\s*([A-Z0-9_]+)|\[\s*'([A-Z0-9_]+)'\s*\])",
    re.IGNORECASE,
)


def production_keys() -> set[str]:
    """The keys the settings page documents as living in the main-only environment."""
    text = SETTINGS.read_text(encoding="utf-8")
    return set(
        re.findall(r"^\| `([A-Z0-9_]+)` \| Present in `production-keys` \|", text, re.M)
    )


def secret_names(node: object) -> Iterator[str]:
    if isinstance(node, str):
        for expression in EXPRESSION.finditer(node):
            for property_name, index_name in SECRET_REFERENCE.findall(expression[1]):
                name = property_name or index_name
                if name:
                    yield name.upper()
    elif isinstance(node, dict):
        for value in node.values():
            yield from secret_names(value)
    elif isinstance(node, list):
        for value in node:
            yield from secret_names(value)


def test_the_settings_page_lists_the_production_keys() -> None:
    assert {
        "RAILWAY_TOKEN",
        "SUPABASE_DB_PASSWORD",
        "VERCEL_TOKEN",
    } <= production_keys()


def production_key_violations(workflows: Path, keys: set[str]) -> list[str]:
    violations = []
    for path in sorted([*workflows.glob("*.yml"), *workflows.glob("*.yaml")]):
        workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
        # Workflow env is inherited even by jobs that don't need the keys.
        # Put each binding in the protected job or step that reads it.
        inherited_keys = keys.intersection(secret_names(workflow.get("env")))
        if inherited_keys:
            violations.append(
                f"{path.name}: move workflow env production keys to jobs or steps: "
                f"{', '.join(sorted(inherited_keys))}"
            )
        for job_id, job in workflow["jobs"].items():
            used_keys = keys.intersection(secret_names(job))
            environment = job.get("environment")
            if isinstance(environment, dict):
                environment = environment.get("name")
            if used_keys and environment != PRODUCTION_ENVIRONMENT:
                violations.append(
                    f"{path.name}: {job_id} needs {PRODUCTION_ENVIRONMENT}: "
                    f"{', '.join(sorted(used_keys))}"
                )
    return violations


def test_every_job_using_a_production_key_names_the_main_only_environment() -> None:
    assert production_key_violations(WORKFLOWS, production_keys()) == []


@pytest.mark.parametrize("extension", ["yml", "yaml"])
def test_rejects_production_keys_in_workflow_env(
    tmp_path: Path, extension: str
) -> None:
    path = tmp_path / f"refresh.{extension}"
    path.write_text(
        """\
name: Refresh public records
on: workflow_dispatch
env:
  DATABASE_PASSWORD: ${{ secrets.SUPABASE_DB_PASSWORD }}
jobs:
  plan:
    runs-on: ubuntu-latest
    steps:
      - run: python scripts/plan_refresh.py
  report:
    runs-on: ubuntu-latest
    steps:
      - run: python scripts/report_refresh.py
""",
        encoding="utf-8",
    )

    assert production_key_violations(tmp_path, {"SUPABASE_DB_PASSWORD"}) == [
        f"{path.name}: move workflow env production keys to jobs or steps: SUPABASE_DB_PASSWORD"
    ]


def test_requires_environment_only_for_jobs_referencing_production_keys(
    tmp_path: Path,
) -> None:
    path = tmp_path / "refresh.yaml"
    path.write_text(
        """\
name: Refresh public records
on: workflow_dispatch
env:
  REPORT_MODE: summary
jobs:
  plan:
    runs-on: ubuntu-latest
    env:
      DATABASE_PASSWORD: ${{ secrets.SUPABASE_DB_PASSWORD }}
    steps:
      - run: python scripts/plan_refresh.py
  refresh:
    runs-on: ubuntu-latest
    environment: production-keys-copy
    steps:
      - env:
          DATABASE_PASSWORD: ${{ secrets['supabase_db_password'] }}
        run: python scripts/run_refresh.py
  deploy:
    runs-on: ubuntu-latest
    environment:
      name: production-keys
    steps:
      - uses: example/release@v1
        with:
          token: ${{ secrets.VERCEL_TOKEN }}
  report:
    runs-on: ubuntu-latest
    # The report does not need ${{ secrets.SUPABASE_DB_PASSWORD }}.
    steps:
      - env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
          EXAMPLE: ${{ 'secrets.VERCEL_TOKEN' }}
        run: python scripts/report_refresh.py
""",
        encoding="utf-8",
    )

    assert production_key_violations(
        tmp_path, {"SUPABASE_DB_PASSWORD", "VERCEL_TOKEN"}
    ) == [
        "refresh.yaml: plan needs production-keys: SUPABASE_DB_PASSWORD",
        "refresh.yaml: refresh needs production-keys: SUPABASE_DB_PASSWORD",
    ]


def test_refresh_database_consumers_cannot_silently_lose_access() -> None:
    """Looking only for keys in use misses a binding deleted altogether."""
    workflow = yaml.safe_load(
        (WORKFLOWS / "source-record-refresh.yml").read_text(encoding="utf-8")
    )
    for name in ("plan", "collect", "health"):
        job = workflow["jobs"][name]
        for key in ("SUPABASE_PROJECT_URL", "SUPABASE_DB_PASSWORD"):
            assert set(secret_names(job.get("env", {}).get(key))) == {key}, (name, key)
