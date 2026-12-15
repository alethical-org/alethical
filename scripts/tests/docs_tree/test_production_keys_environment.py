import re
from pathlib import Path

from scripts import move_keys_to_main_only_environment as move

WORKFLOWS = Path(__file__).resolve().parents[3] / ".github" / "workflows"


def jobs(text: str) -> list[str]:
    body = text[text.index("\njobs:") :]
    return re.split(r"\n(?=  [A-Za-z0-9_-]+:\s*\n)", body)[1:]


def test_every_job_using_a_production_key_names_the_main_only_environment() -> None:
    missing = []
    for path in sorted(WORKFLOWS.glob("*.yml")):
        for job in jobs(path.read_text(encoding="utf-8")):
            used = set(re.findall(r"secrets\.([A-Z0-9_]+)", job)) & set(move.KEYS)
            if used and "\n    environment: production-keys" not in job:
                missing.append(f"{path.name}: {job.split(':')[0].strip()}")

    assert missing == []


def test_the_move_workflow_passes_exactly_the_listed_keys() -> None:
    text = (WORKFLOWS / "move-keys-to-main-only-environment.yml").read_text(
        encoding="utf-8"
    )
    passed = set(re.findall(r"secrets\.([A-Z0-9_]+)", text)) - {"MOVE_KEYS_TOKEN"}

    assert passed == set(move.KEYS)


def test_delete_keeps_a_repository_copy_the_environment_lacks(monkeypatch) -> None:
    calls = []

    def api(method, path, token, body=None):
        calls.append((method, path))
        if method == "GET":
            return (404, {}) if path.endswith("/VERCEL_TOKEN") else (200, {})
        return 204, {}

    monkeypatch.setattr(move, "api", api)

    problems = move.delete("token")

    assert problems == ["VERCEL_TOKEN: not in production-keys; repository copy kept"]
    assert ("DELETE", "actions/secrets/VERCEL_TOKEN") not in calls
    assert ("DELETE", "actions/secrets/RAILWAY_TOKEN") in calls


def test_copy_skips_absent_values_and_reports_failures(monkeypatch) -> None:
    for name in move.KEYS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("RAILWAY_TOKEN", "value")
    monkeypatch.setenv("VERCEL_TOKEN", "value")
    saved = []

    def save(name, value, token):
        saved.append(name)
        return name != "VERCEL_TOKEN"

    monkeypatch.setattr(move, "save", save)

    assert move.copy("token") == ["VERCEL_TOKEN: copy failed"]
    assert saved == ["RAILWAY_TOKEN", "VERCEL_TOKEN"]
