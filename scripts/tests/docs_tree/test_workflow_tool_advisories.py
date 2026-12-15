from pathlib import Path

from scripts import check_workflow_tool_advisories as check

COMMIT = "3d3c42e5aac5ba805825da76410c181273ba90b1"


def write_workflow(root: Path, text: str) -> None:
    workflows = root / ".github" / "workflows"
    workflows.mkdir(parents=True)
    (workflows / "ci.yml").write_text(text, encoding="utf-8")


def test_locked_tool_with_release_note_passes(tmp_path: Path) -> None:
    write_workflow(
        tmp_path,
        f"steps:\n  - uses: actions/checkout@{COMMIT} # v7.0.1\n  - uses: ./.github/actions/local\n",
    )

    uses = check.tool_uses(tmp_path)

    assert uses == [
        check.ToolUse(
            ".github/workflows/ci.yml", 2, "actions/checkout", COMMIT, "v7.0.1"
        )
    ]
    assert check.lock_problems(uses) == []


def test_movable_label_and_missing_note_are_reported(tmp_path: Path) -> None:
    write_workflow(
        tmp_path,
        f"steps:\n  - uses: actions/checkout@v7\n      - uses: actions/cache@{COMMIT}\n",
    )

    problems = check.lock_problems(check.tool_uses(tmp_path))

    assert len(problems) == 2
    assert "movable label" in problems[0]
    assert "no release note" in problems[1]


def test_advisory_for_a_locked_release_is_reported_once(tmp_path: Path) -> None:
    write_workflow(
        tmp_path,
        f"a:\n  - uses: actions/checkout@{COMMIT} # v7.0.1\n"
        f"b:\n  - uses: actions/checkout@{COMMIT} # v7.0.1\n",
    )
    asked = []

    def fetch(tool: str, release: str) -> list[dict]:
        asked.append((tool, release))
        return [
            {
                "ghsa_id": "GHSA-aaaa",
                "severity": "high",
                "summary": "bad",
                "html_url": "u",
            },
            {"ghsa_id": "GHSA-gone", "withdrawn_at": "2026-01-01T00:00:00Z"},
        ]

    problems = check.advisory_problems(check.tool_uses(tmp_path), fetch)

    assert asked == [("actions/checkout", "v7.0.1")]
    assert problems == [
        "actions/checkout v7.0.1 is affected by GHSA-aaaa (high): bad u"
    ]


def test_current_repository_locks_every_tool() -> None:
    uses = check.tool_uses(check.ROOT)

    assert uses
    assert check.lock_problems(uses) == []
