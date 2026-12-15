import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WORKFLOWS = ROOT / ".github" / "workflows"
SETTINGS = ROOT / "docs" / "operations" / "repo-and-service-settings.md"


def production_keys() -> set[str]:
    """The keys the settings page documents as living in the main-only environment."""
    text = SETTINGS.read_text(encoding="utf-8")
    return set(
        re.findall(r"^\| `([A-Z0-9_]+)` \| Present in `production-keys` \|", text, re.M)
    )


def jobs(text: str) -> list[str]:
    body = text[text.index("\njobs:") :]
    return re.split(r"\n(?=  [A-Za-z0-9_-]+:\s*\n)", body)[1:]


def test_the_settings_page_lists_the_production_keys() -> None:
    assert {
        "RAILWAY_TOKEN",
        "SUPABASE_DB_PASSWORD",
        "VERCEL_TOKEN",
    } <= production_keys()


def test_every_job_using_a_production_key_names_the_main_only_environment() -> None:
    keys = production_keys()
    missing = []
    for path in sorted(WORKFLOWS.glob("*.yml")):
        for job in jobs(path.read_text(encoding="utf-8")):
            used = set(re.findall(r"secrets\.([A-Z0-9_]+)", job)) & keys
            if used and "\n    environment: production-keys" not in job:
                missing.append(f"{path.name}: {job.split(':')[0].strip()}")

    assert missing == []
