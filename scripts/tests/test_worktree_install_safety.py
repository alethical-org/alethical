"""Independent installer regressions using disposable repositories and Mac homes."""

import fcntl
import io
import json
import subprocess
import sys
import unittest
from contextlib import contextmanager, redirect_stdout
from unittest.mock import patch

from scripts.tests import test_worktree_cleanup as fixtures


class InstallSafetyTest(unittest.TestCase):
    setUp = fixtures.CleanupTest.setUp
    git = fixtures.CleanupTest.git

    def installer(self):
        with patch.dict(sys.modules, {"worktree_cleanup": self.cleanup}):
            return fixtures.load("install_worktree_maintenance")

    def test_protection_is_persisted_and_locked_before_mac_jobs_start(self):
        installer = self.installer()
        home = self.base / "home"
        installer.install(self.repo, self.state, home, activate=False)
        original_run = self.cleanup.run
        original_subprocess_run = subprocess.run
        starts = []

        def run(args, *rest, **kwargs):
            if args[0] != "launchctl":
                return original_run(args, *rest, **kwargs)
            if args[1] == "bootstrap":
                saved = json.loads((self.state / "installation.json").read_text())
                self.assertEqual(saved["protected_paths"], [str(self.tree)])
                self.assertFalse(saved["activated"])
                # A second independently opened descriptor models another cleanup
                # process: it must not enter while installation changes protection.
                with (self.state / "cleanup.lock").open("a+") as stream:
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                starts.append(args)
            return ""

        def subprocess_run(args, *rest, **kwargs):
            if args[0] == "launchctl":
                return subprocess.CompletedProcess(args, 0)
            return original_subprocess_run(args, *rest, **kwargs)

        with (
            patch.object(installer.sys, "platform", "darwin"),
            patch.object(self.cleanup, "run", side_effect=run),
            patch.object(subprocess, "run", side_effect=subprocess_run),
        ):
            result = installer.install(
                self.repo, self.state, home, protected_paths=(self.tree,)
            )
        self.assertEqual(len(starts), 2)
        self.assertTrue(result["activated"])

    def test_cleanup_reads_protection_only_after_entering_shared_lock(self):
        installer = self.installer()
        installer.install(self.repo, self.state, self.base / "home", activate=False)
        original_locked = self.cleanup.locked
        seen = []

        @contextmanager
        def lock_after_install(state, wait=False, timeout=0):
            # The caller has parsed its command, but an installer finishes before
            # this cleanup process gets the lock. It must use that newer decision.
            saved = json.loads((state / "installation.json").read_text())
            saved["protected_paths"] = [str(self.tree)]
            self.cleanup.write_json(state / "installation.json", saved)
            with original_locked(state, wait=wait, timeout=timeout):
                yield

        def sweep(repo, state, apply):
            seen.append(self.cleanup.PROTECTED_PATHS.copy())
            return []

        with (
            patch.object(
                sys,
                "argv",
                [
                    "cleanup",
                    "--repo",
                    str(self.repo),
                    "--state",
                    str(self.state),
                    "sweep",
                    "--apply",
                ],
            ),
            patch.object(self.cleanup, "locked", side_effect=lock_after_install),
            patch.object(self.cleanup, "sweep", side_effect=sweep),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(self.cleanup.main(), 0)
        self.assertEqual(seen, [{self.tree}])

    def test_removed_historical_admission_does_not_block_runtime_update(self):
        installer = self.installer()
        home = self.base / "home"
        installer.install(
            self.repo,
            self.state,
            home,
            activate=False,
            project="commercialdeals",
            admitted_paths=(self.tree,),
            protected_paths=(self.tree,),
        )
        self.git("worktree", "remove", str(self.tree))
        result = installer.install(
            self.repo, self.state, home, activate=False, project="commercialdeals"
        )
        self.assertEqual(result["admitted_paths"], [str(self.tree)])
        self.assertEqual(result["protected_paths"], [str(self.tree)])
        self.assertFalse(self.tree.exists())

    def test_new_missing_admission_still_fails_without_recording_it(self):
        installer = self.installer()
        home = self.base / "home"
        installer.install(
            self.repo, self.state, home, activate=False, project="commercialdeals"
        )
        missing = self.base / "missing-folder"
        with self.assertRaises(self.cleanup.CleanupError):
            installer.install(
                self.repo,
                self.state,
                home,
                activate=False,
                project="commercialdeals",
                admitted_paths=(missing,),
            )
        saved = json.loads((self.state / "installation.json").read_text())
        self.assertEqual(saved["admitted_paths"], [])


class RuntimeRefreshTest(unittest.TestCase):
    """The scheduled sweep keeps installed hooks on main's maintenance programs."""

    setUp = fixtures.CleanupTest.setUp
    git = fixtures.CleanupTest.git
    installer = InstallSafetyTest.installer

    def publish(self, programs):
        """Put maintenance programs on the fixture's origin/main and fetch it."""
        (self.repo / "scripts").mkdir(exist_ok=True)
        for name, text in programs.items():
            (self.repo / "scripts" / name).write_text(text)
        self.git("add", "scripts")
        self.git("commit", "-qm", "Maintenance programs")
        self.git("push", "-q", "origin", "main")
        self.git("fetch", "-q", "origin", "main")

    def install_from_fixture(self):
        home = self.base / "home"
        result = self.installer().install(self.repo, self.state, home, activate=False)
        saved = json.loads((self.state / "installation.json").read_text())
        saved["source_repository"] = str(self.repo)
        self.cleanup.write_json(self.state / "installation.json", saved)
        return home, result

    def current_text(self, name="worktree_cleanup.py"):
        return (self.state / "runtime/current/scripts" / name).read_text()

    def programs(self, marker):
        return {name: f"VERSION = {marker!r}\n" for name in self.cleanup.RUNTIME_FILES}

    def test_hooks_and_jobs_name_the_current_copy(self):
        home, result = self.install_from_fixture()
        current = str(self.state / "runtime/current/scripts")
        self.assertEqual(result["runtime"], current)
        self.assertTrue((self.state / "runtime/current").is_symlink())
        hooks = (home / ".claude/skills/alethical-worktree-maintenance").joinpath(
            "hooks/hooks.json"
        )
        self.assertIn(current + "/worktree_cleanup.py", hooks.read_text())
        import plistlib

        for label in ("worktree-cleanup", "wip-backup"):
            job = plistlib.loads(
                (
                    home / f"Library/LaunchAgents/com.alethical.{label}.plist"
                ).read_bytes()
            )
            self.assertTrue(job["ProgramArguments"][1].startswith(current + "/"))

    def test_newer_main_programs_become_current_once(self):
        self.install_from_fixture()
        self.publish(self.programs("newer"))
        self.assertTrue(self.cleanup.refresh_runtime(self.state))
        self.assertEqual(self.current_text(), "VERSION = 'newer'\n")
        self.assertEqual(self.current_text("__init__.py"), "")
        self.assertFalse(self.cleanup.refresh_runtime(self.state))

    def test_main_programs_that_do_not_compile_are_refused(self):
        self.install_from_fixture()
        before = self.current_text()
        broken = self.programs("broken")
        broken["worktree_backup.py"] = "def broken(:\n"
        self.publish(broken)
        with self.assertRaises(SyntaxError):
            self.cleanup.refresh_runtime(self.state)
        self.assertEqual(self.current_text(), before)

    def test_missing_program_on_main_keeps_the_current_copy(self):
        self.install_from_fixture()
        before = self.current_text()
        partial = self.programs("partial")
        del partial["worktree_inventory.py"]
        self.publish(partial)
        with self.assertRaises(self.cleanup.CleanupError):
            self.cleanup.refresh_runtime(self.state)
        self.assertEqual(self.current_text(), before)

    def test_installation_without_current_copy_is_left_for_setup(self):
        self.install_from_fixture()
        (self.state / "runtime/current").unlink()
        self.publish(self.programs("newer"))
        self.assertFalse(self.cleanup.refresh_runtime(self.state))
        self.assertFalse((self.state / "runtime/current").exists())

    def test_failed_update_never_stops_the_scheduled_sweep(self):
        swept = []
        argv = ["cleanup", "--repo", str(self.repo), "--state", str(self.state)]
        with (
            patch.object(sys, "argv", [*argv, "sweep", "--apply"]),
            patch.object(
                self.cleanup,
                "refresh_runtime",
                side_effect=self.cleanup.CleanupError("no main"),
            ),
            patch.object(
                self.cleanup, "sweep", side_effect=lambda *a: swept.append(a) or []
            ),
            redirect_stdout(io.StringIO()),
            patch("sys.stderr", new_callable=io.StringIO) as errors,
        ):
            self.assertEqual(self.cleanup.main(), 0)
        self.assertEqual(len(swept), 1)
        self.assertIn("Maintenance program update held: no main", errors.getvalue())

    def test_preview_sweep_changes_no_programs(self):
        argv = ["cleanup", "--repo", str(self.repo), "--state", str(self.state)]
        with (
            patch.object(sys, "argv", [*argv, "sweep"]),
            patch.object(self.cleanup, "refresh_runtime") as refresh,
            patch.object(self.cleanup, "sweep", return_value=[]),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(self.cleanup.main(), 0)
        refresh.assert_not_called()


if __name__ == "__main__":
    unittest.main()
