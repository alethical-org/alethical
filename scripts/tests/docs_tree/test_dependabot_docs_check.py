from scripts import dependabot_docs_check as check

PIN = (
    "@@ -140,3 +140,3 @@\n"
    "       - name: Check new commits for live secrets\n"
    "-        uses: trufflesecurity/trufflehog@6f3c981e7b77f235fd2702dd74af25fc4b72bf11"
    " # v3.96.0\n"
    "+        uses: trufflesecurity/trufflehog@4ef51f69ca6347aaa76a5e64a87eac9c0c909f71"
    " # v3.100.1\n"
    "         with:\n"
)


def test_a_pinned_tool_update_is_version_only() -> None:
    assert check.version_only(PIN)
    assert check.version_only("@@ -1 +1 @@\n-ruff==0.15.0\n+ruff==0.17.7\n")


def test_any_other_change_is_not_version_only() -> None:
    assert not check.version_only(
        PIN.replace("# v3.100.1", "# v3.100.1\n+        extra: on")
    )
    assert not check.version_only("@@ -1 +1 @@\n-uses: a/b@v1\n+uses: a/c@v1\n")
    assert not check.version_only("@@ -1 +1 @@\n-  run: one\n+  run: two\n")
    assert not check.version_only(None)
    assert not check.version_only("")


def test_line_is_added_only_for_described_version_only_files(monkeypatch) -> None:
    monkeypatch.setattr(check, "described", lambda paths: set(paths))
    pin = {"filename": ".github/workflows/ci.yml", "status": "modified", "patch": PIN}

    assert check.needs_line([pin], "Bumps trufflehog.")
    assert not check.needs_line([pin], "Docs check: already read the guide")
    assert not check.needs_line([{**pin, "patch": None}], "Bumps trufflehog.")
    assert not check.needs_line([{**pin, "status": "added"}], "Bumps trufflehog.")
    monkeypatch.setattr(check, "described", lambda paths: set())
    assert not check.needs_line([pin], "Bumps trufflehog.")
