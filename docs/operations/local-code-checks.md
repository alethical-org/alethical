# Local code checks

<!-- describes: .githooks/**, .github/check-paths.json, .github/workflows/ci.yml, .github/workflows/pr-description.yml, .vscode/**, justfile, lint-staged.config.mjs, scripts/local_checks.py, scripts/install_git_hooks.py, scripts/format_frontend.mjs, scripts/check_pr_descriptions.py, scripts/check_doc_sync.py, scripts/tests/test_local_checks.py, scripts/tests/test_staged_checks.py, scripts/tests/test_pr_description_checks.py, alethical/tests/conftest.py, alethical/tests/database_session.py, scripts/tests/test_manual_test_database.py, scripts/check_local_env.py, alethical/tests/test_check_local_env.py -->

Alethical uses the same local checks in Cursor, Codex, Claude Code, and a terminal.
Git runs the helpers when saving a commit or uploading commits, regardless of which
editor starts the command. Repository settings choose the formatting, not a person's
Cursor defaults. GitHub still decides whether a change may merge.

## Setup and activation

Run `just setup` in each worktree from a branch that contains these helpers. It
installs the exact saved Python and frontend dependencies, then installs 3 Git hooks:

| When | Helper | Result |
| --- | --- | --- |
| A worktree is created | `post-checkout` | Keeps the existing protection that locks the new worktree against accidental removal |
| A commit is saved | `pre-commit` | Checks and formats supported files selected for that commit |
| Commits are uploaded | `pre-push` | Scans locked packages before testing each distinct upload commit in an isolated temporary worktree |

[`scripts/install_git_hooks.py`](../../scripts/install_git_hooks.py) copies all 3
helpers into a versioned folder inside Git's shared storage. It changes
the current worktree's `core.hooksPath` only after the complete copy is ready.
Previous versions remain available for recovery and commands already running. Custom hooks stop installation
until their owner arranges a migration; installation never silently replaces them.
GitHub skips local hook installation and uses its own checks.

The full check profile is scoped to the worktree running setup, using Git's
`extensions.worktreeConfig` and `git config --worktree`. Existing worktrees keep
their own settings, branches, and unfinished edits. A fresh clone also receives a
shared lock-only profile so new worktrees retain the accidental-removal protection.
Existing shared hooks are preserved. Unsupported custom layouts stop installation.

Git copies per-worktree settings when creating a new worktree from an activated
one, so that new worktree inherits the full check profile. Install its dependencies
before committing. Creating a worktree from an unactivated parent keeps that
parent's existing shared protection. Existing sibling worktrees are not changed.

The root package's `prepare` command activates the current worktree's checks after
a normal `pnpm install --frozen-lockfile`; `just setup` also calls the installer
explicitly. GitHub and isolated upload tests set `CI` and skip installation.
Fetching code alone does not activate an older worktree. Its owner adopts the
checks by updating its branch and installing the saved dependencies. An activated
worktree switched to a branch missing the helper cannot commit or push until that
branch is updated. The common lock still protects other worktrees meanwhile.

[`CONTRIBUTING.md`](../../CONTRIBUTING.md#first-time-setup) owns the normal setup.
For full local server tests (`just push-full`), Docker's background service must be running and
`pgvector/pgvector:pg17` must already be cached. The normal
[Docker Compose setup](../../docker-compose.yml) downloads that image. The upload
hook uses `--pull=never`: it stops if the image is missing instead of fetching one
during an upload. The shared development database need not be running.

Run `just doctor` to check readiness without changing it. It reports whether this
working copy's active `pre-commit` and `pre-push` files match the current helpers
and can run, the saved Docker connection is local and reachable, and the test
image is cached. It does not install hooks, start Docker, or download the image.

## Formatting the selected files

The files selected for the next commit are Git's staged files. The commit hook and
`just format-staged` use the same saved selection. Python files under `alethical/`
and `scripts/` receive Ruff's code check and formatting at version `0.15.0`.
Supported frontend files receive the exact Prettier version in
[`apps/frontend/package.json`](../../apps/frontend/package.json), currently `3.9.6`.
The helper explicitly supplies the frontend settings and ignore list.

[`lint-staged.config.mjs`](../../lint-staged.config.mjs) chooses these file groups.
The selected-file helper temporarily hides unfinished edits, formats the selected
content, puts the formatted result into the commit, and restores unfinished edits.
This includes a file where only some edits were selected. Backup and rollback remain
enabled. A failure stops the commit; it does not silently include the unfinished
work. Merge conflicts and unfinished changes to formatting settings stop the run
until resolved. Missing or mismatched dependencies also stop it.

Use `git diff --cached` to review what the next commit includes and `git diff` to
review what remains unfinished. Resolve a reported restoration conflict before
retrying. Do not discard another task's changes to make a formatting check pass.

[`scripts/format_frontend.mjs`](../../scripts/format_frontend.mjs) also serves
`just format`, `just lint`, and GitHub. `just format` intentionally covers whole
code areas; `just lint` checks formatting without changing files. A large formatting
diff is a reason to examine the version, settings, and edits, not automatic permission
to accept unrelated changes.

Cursor and VS Code read the shared
[editor settings](../../.vscode/settings.json) and
[extension recommendations](../../.vscode/extensions.json). Saving a file uses the
project formatter and settings when those extensions and dependencies are installed.
The Git hooks remain the common check for Codex, Claude Code, and other editors.

## Testing the exact upload

[`scripts/local_checks.py`](../../scripts/local_checks.py) reads the commit IDs Git
intends to upload, rather than assuming the open folder contains that code. For each
distinct commit, it compares against the remote's existing commit. A new branch uses
its common starting point with `origin/main`, or the whole saved tree if that point
is unavailable. A missing existing remote commit stops the upload and asks for a
fetch. Deleted remote branches upload no code and need no suite.

The changed paths select areas through
[`.github/check-paths.json`](../../.github/check-paths.json), also used by GitHub.
Shared check machinery selects both areas. Files outside both groups select neither.

A plain upload runs each affected area's quick checks and leaves its full test
suite to GitHub. GitHub's required `backend` and `frontend` checks run both full
suites on every change, against a branch that includes current `main`, before it
can merge, so no untested code reaches `main`; a test failure is found minutes
after upload, on GitHub. `just push-full` (which sets `ALETHICAL_PUSH_FULL=1`)
runs the entire suites locally first, not just tests near changed files.

Every code upload also runs the same quick document checks as GitHub: broken
links to documents, missing entries in document indexes, and outdated quoted
claims. These checks run even when neither app suite is selected. So do the tests
that read the whole docs tree (`scripts/tests/docs_tree`); they need no database,
and GitHub runs them in its `changes` job on every change, so a docs-only change
does not start the backend suite.

Before document checks or app suites, every upload runs GitHub's current security
scan ([`scripts/check_technology_health.py --security-only`](../../scripts/check_technology_health.py))
against the exact saved commit. It reads the public advisory feeds again even when
no dependency changed. It covers all locked Python and JavaScript packages,
including development tools and Python versions for other platforms. An unreadable
feed, failed scanner, incomplete inventory, or unreviewed finding stops the upload
before the long tests start. The same exact installed-repair checks and narrow
exceptions as GitHub apply; [technology health](technology-health.md#recorded-security-exceptions)
owns that policy.

The Pillow exception also needs a fresh production result from the trusted
main-only GitHub workflow. Local pushes require the GitHub CLI (`gh`) signed in
to `github.com` with access to start repository workflows and read their results.
The checker uses that saved sign-in, requests a unique check on `main`, and waits
for its matching result; during an API deploy that wait can reach about 15 minutes. Missing access or failed production evidence stops the
push. No Railway credential belongs in the local checkout or upload environment.
GitHub checks receive only read access to the result; the production token stays
in the separate trusted workflow's main-only environment.

The scan installs the frozen JavaScript dependencies once, without package scripts.
The frontend suite reuses that installation, while retaining its separate build-tool
compatibility checks. Python auditing reads the lock inventory without installing
application packages; the backend suite still installs its saved dependencies.
The helper prints the elapsed security-scan time, including installation and repair
checks, on success or failure. Each distinct upload commit gets a fresh scan rather
than borrowing a result from another commit or an earlier upload.

| Affected area | Checks before upload | Added by `just push-full` |
| --- | --- | --- |
| Frontend app | Scanned saved dependencies, brand assets, package and build-tool compatibility, selected-file helper fixtures, frontend formatting, and TypeScript | The full `just test-frontend` suite |
| Python server | Saved and declared dependencies, local-check helper fixtures, worktree helper tests, Ruff code and formatting checks, and ty | The disposable-database fixtures and the full `uv run --frozen pytest` suite |

When both areas change, they run together. The helper waits for both to finish
before removing its temporary worktree, including when a check fails. A failure
stops the upload. Running time varies with dependency setup, the checks, and the
computer; the check promises the affected area's quick checks, not a fixed duration.

The temporary worktree contains the exact saved upload commit. It does not borrow
unfinished files, the developer's `.env`, or inherited service credentials. An empty
local `.env` prevents parent-folder settings from leaking in. Logs stay in the
temporary worktree. The helper removes only the temporary worktree it created.

## Server-test database safety

Both manual `uv run pytest` and full server upload tests use
[`database_session.py`](../../alethical/tests/database_session.py) to own the server
until pytest finishes. Manual runs use current working files; upload runs use
their exact saved snapshot. Each local invocation uses a new Postgres server
inside a disposable Docker container, not
another database name on the shared server. The container uses the cached
`pgvector/pgvector:pg17` image, fixed test-only credentials, memory-backed data
(`tmpfs`), and a random port bound only to `127.0.0.1`. It waits for readiness for
a bounded time and stops the upload if startup fails. Docker must use a local Unix
socket; inherited remote Docker settings are not used. A read-only identity query
compares the host connection with the server inside the container before tests may
write anything. A mismatched or unreachable server stops the upload. Cleanup targets only the
new container's exact ID, with automatic removal (`--rm`); it never removes other
containers, uses shared database storage, or connects to an existing server on port 54329.

The suite never scans a shared server for abandoned test databases or drops a
database because a working copy disappeared. Different clones and simultaneous
invocations in one folder each own a complete server. Startup or identity failure
stops the run before migrations or seeding; no existing address is used as a fallback.

Pytest cleanup removes its server after success, a failing test, collection or
fixture errors, and keyboard interruption. Normal process termination (`SIGTERM`)
uses the same cleanup path. A forced kill (`SIGKILL`) or machine crash cannot run
Python cleanup and may leave that run's container behind. Recovery must identify
that exact container and owner; never delete containers or databases by a broad
name match. An old branch without this protection still has its old test behavior.

GitHub Actions has a fresh service per job, so it keeps that service instead of
starting Docker inside pytest. This exception requires the GitHub Actions marker,
a numeric run ID, this checkout as the job workspace, and the expected local
port-5432 database without connection-query overrides. Generic `CI=true` is not
an opt-out. Manual database overrides are refused. [Manual server tests](../../CONTRIBUTING.md#manual-server-tests-use-a-temporary-postgres)
owns the everyday command and setup requirements.

Run pytest in a fresh Python process. If an embedded `pytest.main()` call already
has cached application database connections, configuration refuses before startup.
Changing the environment or clearing a cache cannot repair database objects held
by modules that were imported earlier.

## GitHub code checks

Changes made through GitHub's own editing tools do not invoke local Git hooks.
That supported route still requires all 4 GitHub checks (`changes`, `backend`,
`frontend`, `description-checks`), and it merges through GitHub's merge queue,
which tests it on top of current `main` and every change ahead of it before it
lands. Strict up-to-date protection and admin enforcement stay on. A fresh clone
without local hooks has the same GitHub merge gate.
GitHub also runs checks absent locally, such as the production web build. Local
tests do not prove browser behavior or replace a real user-flow check.

### Backend runner count

GitHub runs the backend tests in 2 groups on 2 runners, each with 6 workers that
share queued tests (`--dist worksteal`); the required `backend` gate combines them
([CONTRIBUTING.md, manual server tests](../../CONTRIBUTING.md#manual-server-tests-use-a-temporary-postgres)
owns how). Runner processors differ in speed: the same test group took 423 seconds
of pytest on an AMD EPYC 7763 runner and 289 seconds on an EPYC 9V74 runner. The `Test backend` step
prints the processor; compare timings within a processor or across several runs.

Measured on December 8, 2026; "pytest" is pytest's own reported duration, per runner.
The before rows ran 10,763 tests from an earlier commit; the other rows ran 10,772,
from identical test source except 1 file in run 48194839826:

| Layout | Run | pytest |
| --- | --- | --- |
| 1 runner, before reusing route descriptions | [48189449956](https://github.com/alethical-org/alethical/actions/runs/48189449956), [48189445829](https://github.com/alethical-org/alethical/actions/runs/48189445829) | 803 s, 955 s |
| 1 runner, route descriptions reused | [48194839826](https://github.com/alethical-org/alethical/actions/runs/48194839826), [48198741337](https://github.com/alethical-org/alethical/actions/runs/48198741337) | 512 s, 707 s |
| 1 runner, reused and worksteal | [48200693506](https://github.com/alethical-org/alethical/actions/runs/48200693506) | 642 s |
| 2 runners, reused, without worksteal | [48199704303](https://github.com/alethical-org/alethical/actions/runs/48199704303) | 275 s and 411 s |
| 2 runners, reused and worksteal | [48200920522](https://github.com/alethical-org/alethical/actions/runs/48200920522), [48203152818](https://github.com/alethical-org/alethical/actions/runs/48203152818), [48204968849](https://github.com/alethical-org/alethical/actions/runs/48204968849) | 245 s and 239 s; 337 s and 381 s; 289 s and 289 s |

The 4 complete 2-runner runs (48199704303, 48200920522, 48203152818, 48204968849) each covered
the same 10,772 test names with the same outcomes as the 1-runner run 48200693506 on
identical test source. A trial that ran only group 1 failed the `backend` gate with
"Backend group 2 results are missing from this run attempt"
([48205197591](https://github.com/alethical-org/alethical/actions/runs/48205197591)).
With 2 runners and worksteal the backend gate finished 6 minutes 24 seconds,
7 minutes 14 seconds and 8 minutes 43 seconds after the run started, against 11 minutes 43 seconds and
13 minutes 47 seconds with 1 runner. The website checks finished after 5.5 to
7 minutes, so the backend gate was still the last required check in each run.
Each runner spends about 1 minute on setup and 1 to 2 minutes collecting tests,
which do not shrink with the group size.

The split adds 1 runner and 1 short gate job per run and repeats setup, lint,
format and type checks on both runners: its total runner time was 704 to 954 seconds
per run, against 607 to 812 for 1 runner. GitHub's Free plan runs
at most 20 jobs at once across the organization. Over the 180 jobs of the 40 most
recent 1-runner runs, the median job waited 2 seconds for a runner, 90% waited at most
69 seconds, and the longest wait was 185 seconds, during a burst of merges.

### Backend runner provider

Backend tests run on GitHub's free runners. A matched trial on 2026-10-23 ran the
same commit on GitHub and on Blacksmith's 4-CPU runners, 5 warm pairs: the backend
job's median fell from 266 to 167 seconds and the whole run from 281 to 231
seconds, with every test identity kept. Blacksmith is not used because no
provider-enforced limit keeps it inside its free 3,000 monthly minutes: extra
minutes are billed, not stopped, and a guard inside this workflow cannot be a
spending or security boundary, because a pull request can edit the workflow that
holds it. A queued vendor job can also hold the required `backend` check for up to
24 hours. Reconsider when Blacksmith offers a free-only ceiling that also covers
running jobs, with outside contributions kept on GitHub by a setting outside this
repository. CircleCI is not used: its results cannot satisfy the GitHub Actions
checks that gate merges without a separate protection design.

## GitHub description-check activation

The independent `description-checks` result runs through
[`.github/workflows/pr-description.yml`](../../.github/workflows/pr-description.yml).
It runs on pull request opens, code updates, reopens, ready-for-review events,
description edits, and merge-queue checks. Editing prose does not launch the frontend
or backend jobs and cannot replace a failed code result with a skipped or passing one.

The check reads the latest description and code IDs from GitHub. It requires a
visible, nonempty `Docs check:` explanation when changed code matches a document's
declaration. Hidden comments and fenced examples do not count. Both the base and
proposed declarations count, including renamed paths. A removed declaration cannot
silently remove its own review requirement.

For a merge queue, the check finds the queued change and every earlier change in
that combined group, then validates their latest descriptions and code IDs. It
reads those identities again before passing. Missing queue data, too many entries
for the bounded lookup, changed identities, or an API failure stop the check.

The workflow uses a read-only GitHub token and no repository secrets. It runs as
`pull_request`, not the privileged `pull_request_target` event. This allows the
helper to run in its introducing change before it exists on the base branch, without
giving the proposed code write access. It never posts replacement code-check results.

Description validation belongs only to this workflow, not the `changes` job in
[`.github/workflows/ci.yml`](../../.github/workflows/ci.yml). A corrected explanation
refreshes `description-checks`; code, security, and other document checks keep their
own results. An old event's stored description is not used to judge the current one.

Activation preserves the merge gate throughout: the release owner lands the
independent workflow with the original description step retained, proves the new
check on a pull request and a nonempty merge group, then adds `description-checks`
from GitHub Actions to the required checks on `main`. The required code checks
(`changes`, `backend`, `frontend`) and every other protection remain. Only then
does the phase-2 removal of the original description step merge. The checklist
below records which release steps are complete; editing these files does not
change GitHub's settings. Rollback restores the original step before removing
the independent required check.

[Keeping docs current decisions](keeping-docs-current-decisions.md) owns the
description-check design. [Repo and service settings](repo-and-service-settings.md)
owns the intended hosted settings; neither a local hook installation nor this
checklist changes GitHub's live settings.

## Implementation and verification checklist

This checklist distinguishes code present in this change from release and activation
proof. The release owner updates unchecked items with outcomes before closing the work.

- [x] Shared setup, versioned hook installer, selected-file formatter, and exact-upload
  test helper are present with focused fixtures.
- [x] The independent description workflow and fresh-description fixtures are present;
  the phase-2 code removes the duplicate description step from `changes`.
- [x] Focused checks cover 29 upload-selection and disposable-server cases, 19 description cases, and
  19 real Git/formatter/installer cases. Python formatting and lint pass.
- [x] A draft description edit fails for a missing explanation and passes after
  restoring it, without another code upload or another CI run:
  [missing explanation](https://github.com/alethical-org/alethical/actions/runs/34241482500),
  [restored explanation](https://github.com/alethical-org/alethical/actions/runs/34241556141),
  [unchanged code-check run](https://github.com/alethical-org/alethical/actions/runs/34241355367).
- [x] Phase-1 local suites pass: 2,406 frontend tests and 2,289 backend tests.
  `just format` completes without changing files, including when run first in a
  fresh checkout with neither root nor frontend dependencies installed.
- [x] The [real merge-group description run](https://github.com/alethical-org/alethical/actions/runs/34244224539)
  passes on `40f1efd338d68348afa3987f234317d6db9ef252`. Its production step checks
  [pull request 2080](https://github.com/alethical-org/alethical/pull/2080) against
  1 guide and [pull request 2079](https://github.com/alethical-org/alethical/pull/2079)
  against 5 guides. The job reports only Contents, PullRequests, and Metadata read access.
- [x] `just setup` activates the owning worktree while the common hook setting stays
  unchanged. Cursor has Prettier extension `12.4.0` and Ruff extension `2026.78.0`.
  These extension versions are separate from the project's pinned formatter versions.
- [x] Current-head and merge-queue code checks pass; merged
  [phase 1](https://github.com/alethical-org/alethical/pull/2079). The website and API
  deployments succeed, the website answers HTTP 200, and the API reports healthy.
- [x] An actual phase-2 commit passes through the installed commit hook.
- [x] An actual upload of phase 2 passes through the installed hook after the full
  affected frontend and backend suites pass against its exact saved commit.
  Other active owners adopt the checks through their normal dependency installation
  without changing their in-progress branches on our behalf.
- [x] Disposable-server fixtures pass. Real containers pass the server-identity
  comparison and are removed after both success and an intentional failure.
  The existing development container is unchanged.
- [x] The installed hook uploads
  [commit 40d83310](https://github.com/alethical-org/alethical/commit/40d833105b5315b7ca9f0868fb2883281874d1db)
  after 2,410 frontend and 2,289 backend tests pass against that exact commit.
  Backend tests use the verified disposable server, which is removed afterward.
- [x] `description-checks` is required from GitHub Actions alongside `changes`,
  `backend`, and `frontend`. Strict mode and all other branch protections are unchanged.
- [x] Phase 2 removes only the old description step and aligns
  [`CONTRIBUTING.md`](../../CONTRIBUTING.md),
  [Repo and service settings](repo-and-service-settings.md), and
  [workflow rules](../../.claude/rules/workflow.md).
- [x] With the old step removed, a missing explanation fails only the
  [description check](https://github.com/alethical-org/alethical/actions/runs/34245717242).
  Restoring the explanation [passes](https://github.com/alethical-org/alethical/actions/runs/34245817999)
  on the same saved revision `57ef604d8aa4c53cce9e33528768db1021daa6b9`.
  The [existing code-check run](https://github.com/alethical-org/alethical/actions/runs/34245619283)
  remains unchanged; no code upload or second CI run is needed.

The final release record is
[pull request 2088](https://github.com/alethical-org/alethical/pull/2088). Its current
checks and merged state record completion; the prepared code and local proof above
do not substitute for that protected merge.
