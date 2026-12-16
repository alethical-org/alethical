# Contributing to Alethical

This guide covers how to set up the project and how we make changes. If anything
here is out of date, fixing it is a great first PR.

Before your first change, read [`docs/philosophy.md`](docs/philosophy.md) — what the
product is, the problem it solves, who we assume is reading, and the principles the
specs and rules answer to. It takes five minutes and it explains why a lot of what
follows is the way it is.

## Prerequisites

Install these once:

- **Docker** + Docker Compose — runs Postgres, the backend, and the web frontend
- **[uv](https://docs.astral.sh/uv/)** — Python dependency manager
- **[just](https://github.com/casey/just)** — command runner (the recipes below)
- **Node 22** + **corepack** — for the frontend (`corepack enable` activates pnpm 10.33.0). The project records its exact Node version for [Volta](https://volta.sh/), a free tool that switches Node versions by project without removing the versions other projects use.
- **Python 3.12** — pinned in `.python-version`

## First-time setup

```bash
git clone https://github.com/alethical-org/alethical.git
cd alethical
just setup                  # installs saved dependencies and all 3 local Git hooks
cp .env.example .env        # then fill in the secrets marked "SET THIS"
just doctor                 # reports tool, hook, and temporary-database readiness
just up                     # starts Postgres + backend + web frontend
```

`just doctor` is a fast, read-only check of required tool versions, this working
copy's commit and upload protection, and the temporary test-database service.
It reads required versions from `.python-version`, `docker-compose.yml`, and
`package.json`. It also checks that Git's active helpers match the current
`pre-commit` and `pre-push` files and can run, Docker uses a local connection that
responds, and `pgvector/pgvector:pg17` is already cached. It reports problems
without installing helpers, starting Docker, downloading an image, or blocking
work. Desktop and phone browsers are the supported clients. Native iOS and Android
builds are paused; website work does not require Xcode, Java or phone publishing
tools. [Native restart notes](docs/operations/ios-release.md) preserve the future
release requirements.

### Keeping Node 22 beside other Node versions

Alethical records Node 22.23.2 in `package.json`. If your computer also uses a
different Node version for other projects, install Volta once and it will choose
Alethical's Node 22 only while you work here:

```bash
brew install volta
volta setup
volta install node@22.23.2
# Optional: keep Node 25 as the default outside Alethical.
volta install node@25
```

Close and reopen your terminal after `volta setup`. Then `node --version` and
`just doctor` run from this folder use Node 22, while other folders keep Volta's
default Node version. You can use another version manager instead; activate Node
22 before running Alethical commands.

**Run `just setup` in every working copy before committing.** It installs
the saved Python and frontend dependencies, then runs `just install-hooks`.
The installer keeps 3 helpers: lock new worktrees (`post-checkout`), format the
files selected for a commit (`pre-commit`), and test saved code before uploading
it (`pre-push`). Cursor, Codex, Claude Code, and a terminal use the same helpers.
Git does not copy this local setting when cloning, so fetching the code alone
does not activate them.

Installation writes a complete, versioned copy into Git's shared storage, then
activates it only for the current worktree through Git's per-worktree settings.
Other tasks keep their own settings and unfinished work. A normal
`pnpm install --frozen-lockfile` also activates the checks in the current worktree;
GitHub and isolated upload tests skip this installation. Fresh clones also receive
the existing shared lock-only hook, so future worktrees keep that protection.
Git can copy the full profile into a new worktree created from an activated one;
install that new worktree's saved dependencies before committing.
An activated worktree switched to an older branch missing the helper stops
instead of silently skipping checks; update that branch before using the checks.
Custom hooks stop installation for an explicit migration; they are not overwritten.
[Local code checks](docs/operations/local-code-checks.md) owns setup, safety limits,
and the separate GitHub activation checklist.

What the lock does and does not do: it makes a single `--force` fail and print why.
`--force --force` still removes the worktree, and `git worktree unlock <path>` clears
the lock, both on purpose. It is a guard against an accident, not a security
boundary, and it only covers worktrees created after the hook is installed.

**On a Mac, run `just maintenance-install` once per machine.** It installs
private backups every 5 minutes and automatic removal of working folders that
all their owners explicitly release for user-requested cleanup after delivery
and acceptance. Completed tasks keep their working folders for follow-up by
default. The existing `just install-wip-backup` command installs the same complete setup. The helpers
run from saved copies outside every working folder, so removing a folder does
not remove the program that maintains the others. No AI or paid service runs.

Backups use a unique ID for each working folder and preserve both staged and
on-disk source files without changing the real staging area. Ordinary ignored
files, such as private settings, are excluded from these periodic backups;
cleanup saves needed ignored files separately before removing a folder.
`just back-up-wip` takes a backup immediately. `just stop-wip-backup` stops the
periodic backup job only; it does not stop cleanup or remove saved copies.

[Working-folder cleanup and recovery](docs/operations/worktree-lifecycle.md)
owns installation, release and hold commands, recovery, and the separate
boundary for working folders managed by the Codex app.

Verify it's healthy:

```bash
curl http://localhost:8000/healthz     # -> {"status":"ok"}
```

- Backend API: http://localhost:8000
- Web frontend: http://localhost:19006

Only Supabase auth, OpenAI (AI summaries + chat), and district lookup read
secrets. The government data ingestion (Revisor bills, legislator roster, votes)
needs no configuration. See `.env.example` for what each variable does.

## Everyday commands

| Command | What it does |
|---|---|
| `just up` / `just down` | Start / stop the local stack |
| `just setup` | Install saved dependencies and activate the 3 local Git hooks |
| `just format-staged` | Format the files selected for the next commit, preserving unfinished edits |
| `just format` | Auto-format Python (`ruff format`) **and the frontend (Prettier)** |
| `just lint` | Check Python and frontend formatting, code rules, and types: Ruff, Prettier, ty, and TypeScript |
| `just migrate` | Apply database migrations (`alembic upgrade head`) |
| `uv run pytest` | Run the backend test suite |
| `just test-frontend` | Run the frontend test suite (Vitest) |
| `just push-full` | Upload after running the full backend and frontend suites locally |

The commit hook formats the selected files and includes those results in the
commit. JavaScript and interface files in `apps/frontend`, `apps/alethical-ai` and
`packages/shared` use the same explicit Prettier settings as CI. Before the long tests, the push hook runs GitHub's current security scan
for every upload, including uploads without dependency changes. A failed scan
stops the upload. It uses an isolated copy of the exact commit Git intends to
upload and installs the frozen JavaScript dependencies once without package
scripts; app tests reuse that installation. The hook prints the scan's elapsed
time. It then runs the changed area's quick checks: formatting, types, dependency
and compatibility checks. The full app and server test suites run on GitHub, whose
required checks pass before anything merges; `just push-full` uploads after
running them here too. Full local server tests start a disposable Postgres
server of their own, not the shared development server on port 54329. Docker must
be running and its `pgvector/pgvector:pg17` image must already be cached. The normal
Docker Compose setup downloads that image; the push hook never downloads it and
does not need the shared database running. A read-only identity comparison proves
the connection reaches that disposable server before tests write anything.
`just lint` includes Prettier's frontend formatting check; `just format` deliberately
formats whole code areas, not just selected files.
GitHub remains the required check before merging. See
[Local code checks](docs/operations/local-code-checks.md) for the shared file rules
and why local checks do not replace GitHub's production build.

Changes made directly through GitHub do not run local Git hooks. That is a supported
editing route, not a local hook-skip setting. They still need the 4 required GitHub
checks (`changes`, `backend`, `frontend`, `description-checks`) and
then merge through GitHub's merge queue, which tests each change on top of current
`main` and every change ahead of it. Strict up-to-date protection stays on for
everyone, including admins; there is no need to merge `main` in by hand to keep up.

**`just lint` and `just format` pin the same tool versions CI runs** (`ruff@0.15.0`,
`ty@0.0.72` — see the justfile and `.github/workflows/ci.yml`). If you ever call
`uvx ruff` or `uvx ty` by hand, pin those same versions: an unpinned run pulls whatever
is newest and can format a file differently from CI or report errors CI never sees —
2 PRs failed that way in one night before the pins landed.

### Manual server tests use a temporary Postgres

Run `uv run pytest`, with any normal file selection or `-k` filter. It tests the
current working files, including unfinished edits. Each invocation starts its own
temporary PostgreSQL server, migrates it, and seeds sample data. Simultaneous runs
from the same working copy or different clones do not share a database.

Docker must be running with `pgvector/pgvector:pg17` already cached. Tests do not
download an image or fall back to the shared development server. The shared app
database need not be running. [Local code checks](docs/operations/local-code-checks.md#server-test-database-safety)
owns the server-identity check, cleanup, and safety limits.

The test runner selects its verified address before importing test modules, so
application connections, migrations, and seeding use the same temporary server.

GitHub runs the backend suite in 2 file groups, each on a separate runner with
6 parallel workers (`pytest-xdist`) that take queued tests from each other
(`--dist worksteal`). Each worker has its own copy of that runner's
database (`alethical_gw0` to `alethical_gw5`), made and migrated by
`scripts/repeat_failure_runs.py run --workers 6 --group 1` (or `--group 2`) before
pytest starts. Measured file times in `.github/backend-test-durations.json` balance
the groups; the full collection supplies the file inventory, including new files.
The required `backend` gate rejects failed, cancelled or unexpectedly skipped
groups. Both receipts must match the current commit, run and attempt. Their results
must cover every collected test exactly once, with only the named allowed skips,
and the 3 named money-prevention tests must pass in the combined result.
Retry with **Re-run all jobs**: results from an earlier attempt cannot satisfy
the combined gate.
Parallel workers are refused outside GitHub; run locally without `-n`. A test whose
name holds a random value breaks parallel workers, which must all collect identical
names, so parametrized tests give fixed `ids`.
It does not delete databases based on another clone's working-copy list. Existing
development and old test databases are left alone. Every run pays for fresh
migrations and sample data instead of reusing an earlier test database.

An explicit `ALETHICAL_TEST_DATABASE_URL` override is refused. A remote
`DATABASE_URL` or non-local `ALETHICAL_DATABASE_TARGET` is also refused before
startup. Unset those values for local testing; they cannot direct fixture writes
into an existing server. GitHub Actions starts its fresh, job-owned PostgreSQL
container on port 5432 before tests. The job pulls the same `pgvector/pgvector:pg17`
image directly from Google's public Docker Hub cache (`mirror.gcr.io`), then falls back to
Docker Hub if the image is missing from that cache. This avoids a shared Docker Hub
download limit when the image is cached. Setting `CI=true` on a laptop does not
enable the GitHub database exception.

### Frontend tests

The runner is **Vitest** (`apps/frontend`, pinned exact). It runs the frontend
test suite through `just test-frontend`. Its running time depends on the suite
and computer. Use
`pnpm --dir apps/frontend run test:watch` to rerun tests on save.

**Pure logic gets a test.** Functions that clean, parse, classify, label, or calculate
data are expected to ship with tests in `src/lib/__tests__/`. A change adding one
without tests should explain why. The suite also covers rendered components and
page snapshots, including
[`AdminUsersScreen.test.tsx`](apps/frontend/src/screens/__tests__/AdminUsersScreen.test.tsx)
and [`pageSnapshot.test.tsx`](apps/frontend/src/lib/__tests__/pageSnapshot.test.tsx).
These are not a substitute for checking the site in a real browser. Browser automation
remains separate: agent-driven user stories and Playwright checks in
`apps/frontend/e2e/` (`just e2e`, Chrome, Firefox, and Safari), owned by the
[`browser-user-test` skill](.claude/skills/browser-user-test/SKILL.md).
Those broader browser stories run on demand. The focused public reader subset
runs in the `frontend-browser-reader` CI job (part of the required `frontend` check) against
the built website with fixed public
records, and against the live website after main releases.
The same CI job exercises `/services` printing, including generated first-response
HTML with JavaScript disabled, and retains the resulting Letter and A4 PDFs.
[Reader completion checks](docs/operations/reader-completion-checks.md) owns its
scope, read-only safety guards and saved commit evidence.

For address entry and result replacement, run
`pnpm --dir apps/frontend run check:address-recovery:local`. It builds a disposable
release copy, serves it locally and runs Chromium and WebKit with fixture-only data.
The [repeat-failure procedure](docs/operations/repeat-failure-review.md) covers browser
installation, remaining device limits and the reviewed cause record. The free CI
reference check preserves recorded test names; actual test runs establish behavior.

Prefer a fixture of **real** data over invented strings: `src/lib/__tests__/fixtures/` holds real bill sections pulled from the production API, and its `README.md` explains what each one is there to catch and how to add more. Two of the bugs these tests pin were found by measuring against real text and would not have been caught by an example someone made up.

Use `just format-staged` for the next commit, or `just format` for an intentional
whole-code formatting pass. Both use the installed Prettier version required by
[`apps/frontend/package.json`](apps/frontend/package.json), currently `3.9.6`,
with the explicit frontend settings and ignore list. Missing or mismatched
dependencies stop the helper; run `pnpm install --frozen-lockfile` to restore them.
Do not use a global formatter or let an editor's personal defaults choose the rules.

GitHub checks all supported files inside `apps/frontend`, including unchanged
files, through [`scripts/format_frontend.mjs`](scripts/format_frontend.mjs).
It does not check the repository root as if it were the frontend. A large formatting
diff is not proof that every edit belongs: check the installed version, settings,
and actual changes before accepting it. Preserve other tasks' edits and separate
unrelated formatting repairs from the feature change.

## What makes a test count

These apply to app and server tests alike. `.claude/rules/workflow.md` rule 14 says which
tests to write; this section says when a test is evidence.

- **New or changed checks are seen failing for the intended reason.** Watch the check
  fail on the behaviour it protects before the fix or new code exists. When it was
  written after the code, introduce 1 plausible, realistic fault for that behaviour
  (remove the guard, flip the comparison, drop the filter) and watch it fail. A failure
  from setup, a missing import, an unrelated error or a wrong expected value does not
  count. A new check that passes before the change means the behaviour already existed
  or the check misses it; find out which before counting it. 1 fault per protected
  behaviour, not per assertion. A check edited only to rename or reformat it needs
  nothing new.
- **Unchanged checks** used as evidence for changed behaviour count when their
  assertion, and the path from the changed code to it, show the change's likely mistake
  would be caught. Record that reasoning. When it cannot show that (the expected value
  comes from a shared helper, or a second safeguard could mask the mistake), demonstrate
  the failure. Unrelated tests need nothing.
- **Make faults without risking real work.** Fault a file in place only when this task
  alone writes to the folder, nothing running reads the faulted file, and you know every
  file the test run writes apart from logs and caches it always writes. Before the
  fault, save exact copies (`mktemp`) of every existing file the fault or the run can
  change, and list files with `git status --porcelain -uall --ignored` so new ones show.
  Inject the fault, run the check, restore each saved file and confirm it matches its
  copy (`cmp`), and remove only files the run newly created. Status and staged-change
  records are extra signals, not proof: they miss new content in files already modified
  or untracked, and in ignored outputs. Restore only changes you know you made; report
  any unexplained change and leave it in place. Stop your own preview for the run only
  when you own it and nothing else relies on it. In every other case, including when you
  cannot cheaply tell what the run writes, make the fault in a disposable copy of the
  current state, uncommitted files included. Undo faults from the saved copies only,
  never with `git checkout`, `git restore`, `git reset` or `git stash`. Rerun the focused
  checks after restoring.
- **Expected answers come from outside the code:** a worked example, an approved
  requirement or a trusted record such as a real fixture or official filing. Do not
  derive the expected answer by repeating the implementation; the same mistake can
  appear on both sides.
- **Test through the caller's contract.** Call what the screen or endpoint calls and
  assert what the reader or caller gets. When stored data is the contract (an importer,
  a migration, a backfill), checking the stored rows is the caller's view.
- **Use real local dependencies.** Backend tests keep the temporary Postgres. Stand in
  only for paid services, network failures, the clock and anything that cannot run in
  the test environment, and say what the stand-in leaves untested.
- **Record it.** In the pull request's verification notes, list each protected behaviour
  with its test references and the method used: failed before the change, failed
  against a fault, or assertion reading. Leave unrelated tests out.

## Branch & PR workflow

**Never commit directly to `main`.** Pushing to `main` triggers a production
deploy (see below), so all changes go through pull requests.

The workflow's single home is [`.claude/rules/workflow.md`](.claude/rules/workflow.md) —
ten bullets of shape at the top, then the numbered rules. The short version:

1. **Branch off `origin/main` in your own worktree** (`just worktree <branch>`), one
   topic per branch, named literally with a topic prefix (`feat/`, `fix/`, `docs/`,
   `chore/`, `refactor/` — `docs/env-onboarding`, not `docs/ripple-sweep-habit`).
   Before you branch, skim the open PRs and issues for overlapping work — with
   parallel agent sessions, the same idea can be in flight twice.
2. **Commit** small, focused changes with a clear imperative subject line.
3. **Push and open a PR into `main`** (`gh pr create --base main`). CI runs
   automatically; fill in the template's **`Closes #<issue>`** line so the issue
   closes on merge (no issue? delete the line and say why in "What").
4. **Merge** once the checks pass on the current head (squash-merge keeps `main` to
   one commit per topic), then finish deployment checks and acceptance. Keep the
   working folder and local branch for follow-up, with no automatic expiry. Release
   only when Eugene requests cleanup, every owner is finished and no preview needs it:
   `just worktree-rm <branch> <owner-id> '<delivery evidence>'`. Cleanup keeps the
   branch and a private recovery copy. Use the Codex app's archive control for
   its managed working folders instead.

Hand work between people and tools as branches or PRs, never as file copies —
a copy outside git has no history, so nobody can cheaply tell whether it still
matches the branch (workflow.md rule 3).

New to branching? [The visual branching guide](docs/operations/git-branching-guide.html)
draws this workflow as commit graphs, with the habits and commands behind each step.

## What CI checks

On every PR (`.github/workflows/ci.yml`):

- **Failure-prevention evidence** (always): history-tool tests, retained source/test references, named-result checker tests, and native process-cleanup tests run without browser or paid-service calls. When the backend suite runs, its captured test results must include every registered money-prevention case and match the exact tested code. Full address-recovery browser journeys remain on demand.
- **Working-folder safety** (always): `python3 -m unittest discover -s scripts/tests -p 'test_worktree_*.py'` exercises backup, cleanup, recovery, and installation in disposable folders, without production data or network services.
- **Docs-tree tests** (always): the tests that read the whole docs tree (`scripts/tests/docs_tree`, such as the describes-declaration and quoted-claim checks) run in the `changes` job without a database, so a docs-only change does not run the backend suite. Their results must be exactly the collected tests, each passed.
- **Backend** (when backend paths change): `ruff check`, `ty check`, and `pytest` against a real Postgres
- **Frontend** (when frontend paths change): `tsc --noEmit`, `prettier --check`, the Vitest suite, and a production build
- **Research search and expense CSV**: the required frontend check includes `research-search-browser` when the Alethical.AI app, backend, shared packages, test setup or their CI configuration and dependencies change. On pull requests and merge-queue revisions, Chrome searches both name orders at phone and desktop widths against a temporary PostgreSQL database. The check compares the visible payee amount and the downloaded payment, filing and amount. To run it locally, install Chromium with `pnpm --dir apps/alethical-ai exec playwright install chromium`, then run `uv run pytest -q -s alethical/tests/browser_checks/research_name_order.py`.
- **Doc references** (always, no path filter): `scripts/check_doc_references.py` confirms every `docs/...` path and every relative link inside `docs/` points at a real file. This one runs on every PR on purpose — a broken doc pointer is usually introduced by a docs-only or rules-only change, which the two jobs above skip. You can run it locally any time with `python scripts/check_doc_references.py`.
- **Document organization** (always): `scripts/check_doc_structure.py` rejects committed design-export packages and requires every retained Markdown document under `docs/` to be linked from `docs/README.md` or a reachable folder index. Its focused tests run in the same job. See [the folder guide](docs/folder-structure.md) for placement and retention rules.
- **Docs drift** (on pull requests and merge groups): [`scripts/check_pr_descriptions.py`](scripts/check_pr_descriptions.py) requires a visible, nonempty `Docs check:` explanation when declared code changes. The independent `description-checks` job reads the latest description on edits without rerunning app or server tests. Description validation does not live inside `changes`. [Local code checks](docs/operations/local-code-checks.md#github-description-check-activation) owns the release proof and required-check activation checklist.

### Keeping the workflow actions current

Our workflows are assembled from reusable steps borrowed from other repos — the
`uses:` lines in `.github/workflows/`. Each borrowed step declares which Node.js
version it runs on, and GitHub retires those on a rolling basis: Node 12, then
16, then 20, and Node 24 will follow. When a retirement lands, every workflow
asking for the dead version fails at the same time. Two of ours (`migrate.yml`,
`railway-deploy.yml`) only run on pushes to `main`, so that failure surfaces
during a real deploy rather than on a PR check.

This already happened once. Every workflow was still asking for Node 20 months
after GitHub switched it off ([#674](https://github.com/alethical-org/alethical/issues/674));
nothing broke only because GitHub was temporarily forcing the steps onto Node 24,
and it was caught by someone reading a warning in a run log.

`.github/dependabot.yml` now checks monthly and opens one grouped PR per
ecosystem — the workflow steps (labeled `ci`), Python dependencies (`backend`),
JavaScript dependencies (`frontend`), and container images (`dependencies`). Small updates
are grouped; major updates arrive separately so one large compatibility change
cannot block safer updates. It only opens PRs — normal CI still gates them. When
one arrives:

- **Read the release notes for every major bump before merging.** A major version
  can change a default without failing. Two of ours did: `astral-sh/setup-uv` v9
  stopped trimming its saved cache, and `actions/setup-node` v5 started caching
  automatically. [#677](https://github.com/alethical-org/alethical/pull/677) is
  the worked example of what that review looks like.
- **Every outside workflow tool is locked to one exact commit**, with its release
  written beside it: `uses: actions/checkout@<40-character commit> # v7.0.1`. A
  release label such as `@v7` can be moved to other code by the tool's owner; a
  commit cannot. Dependabot updates the commit and the note together. Locked tools
  get no Dependabot alerts, so `scripts/check_workflow_tool_advisories.py` looks
  each release up in GitHub's public advisory list every Monday, and its tests fail
  any tool asked for by a label. `astral-sh/setup-uv` keeps `prune-cache: true`,
  holding the pre-v9 cache size; don't "simplify" it.
- **The tell that a retirement is underway** is a run-log line reading
  `Node.js NN is deprecated. The following actions target Node.js NN but are being
  forced to run on Node.js NN+4`. If you see it, the grace period has already started.

Monthly is deliberate. Dependabot has two independent mechanisms: *version
updates*, which follow the schedule in `.github/dependabot.yml`, and *security
updates*, which are triggered by a Dependabot alert as soon as an advisory lands
and ignore that schedule entirely.

- **Alerts and automatic security fixes are on.** Each ecosystem keeps a separate
  `applies-to: security-updates` group so alert-driven fixes arrive together.
  Ordinary updates are proposed only once a release is 7 days old (`cooldown`);
  security fixes are not delayed. `.github/workflows/dependabot-accept.yml` queues
  every Dependabot proposal except a major version change into the merge queue, so
  it merges only after every required check passes on top of current `main`. A
  major version change waits for a person, and a check that fails twice does too.
  Dependabot writes no `Docs check:` line,
  so `scripts/dependabot_docs_check.py` adds one only when every changed line in a
  file a guide describes differs by a version number or commit id alone; any other
  change waits for a person to read the guides. Current alerts are on
  [GitHub's security page](https://github.com/alethical-org/alethical/security/dependabot).
- **Known package vulnerabilities block release.** The required `changes` job checks
  every locked Python and JavaScript package, including development tools and Python
  packages for other operating systems, on every pull request, merge-queue commit,
  and push to `main`. Every severity is covered.
  Scanner failures and incomplete reports fail the check. The narrow, time-limited
  exceptions are recorded in
  [`docs/operations/technology-health.md`](docs/operations/technology-health.md#recorded-security-exceptions).
- The recorded Pillow exception requires fresh production evidence. Local checks need
  `gh` signed in to `github.com`, with permission to start this repository's workflows
  and read their results. Production access remains in the trusted main-only workflow;
  no Railway credential is needed locally. Missing access or evidence blocks release.
- Run `python scripts/check_technology_health.py --security-only` for the same check
  locally, with the project's saved uv and pnpm versions available.

The free technology check (`.github/workflows/technology-health.yml`) repeats the
security scan every Monday. Its monthly full review also checks duplicated tool
versions, unversioned commands, support deadlines, and whether the 3-month major-tool
review is overdue. Current support dates, exceptions, and the review checklist live in
[`docs/operations/technology-health.md`](docs/operations/technology-health.md).

## Deployment — why PRs matter

Pushes to `main` auto-deploy: the backend (Railway) and web frontend (Vercel),
and database migrations can run against production. Treat `main` as production
and land everything through reviewed PRs.

Since 2026-07-28 this is enforced, not just a convention: `main` requires a PR,
the 3 `ci.yml` checks plus `description-checks`, and a branch tested with the
current `main`; it also
rejects unresolved review comments, force pushes, deletion, and owner bypasses.
Approvals are set to **zero**, so you can still merge your own work. Pull requests
never request human reviewers: the repository has no `.github/CODEOWNERS` file, and
nobody is added as a reviewer by hand. The required checks, security scans and an
independent AI review for production, security and schema changes are the gate.
Details and the reason behind each value:
`docs/operations/repo-and-service-settings.md` § "Branch protection on `main`".

## Issue tracker hygiene

An open issue should mean "still needs doing." Three habits keep that true:

- **Link every PR to its issue** with `Closes #<n>` (see the PR workflow above).
  Merging then closes the issue for you, and the closed issue keeps a link back
  to the PR that did the work.
- **File issues at the moment of discovery.** When work surfaces something worth
  doing later — a deferred upgrade, a scope cut, a follow-up — file the issue in
  the same session, with enough context to act on without the original
  conversation: what it is, what exists today instead, why it's deferred, and
  what unblocks it. A title alone isn't an issue; it's a mystery for whoever
  opens it next. Categorize every issue at filing — a **milestone** (its
  release/phase), an **issue type** (`Bug`/`Feature`/`Task`), a **topic label**
  (its area), and an **effort label** (its size); see the categorization guide
  below — not as a later triage step; an uncategorized issue is invisible to
  planning. The same discipline runs in reverse:
  when a change re-scopes or re-phases work, *search* the open issues for ones
  still describing the old scope and update them in the same change — don't let
  the tracker promise a plan that no longer exists.
- **Triage periodically.** Every so often, skim the open issues and ask of each: is
  this still true? Close anything already shipped (add a one-line note pointing at
  the PR), and re-scope anything half-done to just the remaining work. This is a
  manual pass — there is deliberately no scheduled agent doing it (all recurring
  process tasks were removed in July 2026 until we understand how often they're
  genuinely needed), so it happens when someone runs it.

### Categorizing an issue

Each question about a piece of work has exactly one home — nothing is tracked in
two places:

- **Which release/phase?** → the **milestone**. Current milestones are
  `v0 hardening`, `v1`, `v2`, `v8 candidates`, and `v9 tbd` — check the
  Milestones tab rather than trusting this list, which goes stale. We group work
  with milestones rather than title prefixes, so the tab shows real progress
  bars, and there is no separate scope label.

  **A milestone groups and reports work — it does not decide whether the work
  gets done now.** A higher number is not a "later" instruction: if an issue
  supports what we're building today, it gets picked up today regardless of its
  bucket, and re-milestoned if the bucket no longer reflects reality. (The
  machine-facing form of this is `.claude/rules/workflow.md` rule 13.) Docs and
  issues should say what a piece of work is *blocked on*, never that it's
  off-limits because of its milestone — a blocker can be checked, a bucket
  can't.
- **What kind of work?** → the native **Type** (`Bug` / `Feature` / `Task`). A
  documentation task is a `Task` in the `documentation` area, not its own type.
- **Which area?** → a **topic label** (`frontend`, `backend`, `data`, `ops`,
  `auth`, `chat`, `documentation`) — also applied to PRs.
- **How big?** → an **effort label** (below) — also applied to PRs.
- **Where in flight?** → the **Status** field on the Kanban project board
  (Backlog → In progress → In review → Done), maintained on the board.

We size issues with **effort labels**, never in the title:

- `effort: small` — half a day or less; one file or area, no unknowns — you can
  picture the diff before starting.
- `effort: medium` — half a day to ~2 days; touches a few areas, or has one
  real unknown to figure out.
- `effort: large` — multiple days, or an unresolved design question.

Two rules make the sizes useful. **Effort is not priority** — the milestone
says *when*, the label says *how big*; a small issue can be launch-critical and
a medium one can wait. And **large is a smell, not a size**: before starting an
`effort: large` issue, split it into smaller issues or file a spike to resolve
the unknown. Re-sizing as you learn more is normal — edit the label, not the
title.

## Keeping docs current

The problem: **a code change quietly makes a sentence in a doc false.** The full rules —
the trigger, the every-notable-feature-gets-a-guide requirement, screenshots and
diagrams — live in [`.claude/rules/workflow.md`](.claude/rules/workflow.md) rule 6, the
single home. What CI enforces on your PR:

- A doc that describes behaviour names the code it describes in a hidden comment near
  its top: `<!-- describes: <paths> -->`. **If your PR changes a file some doc
  declares, the PR body needs one `Docs check:` line saying what you concluded**
  ([`scripts/check_pr_descriptions.py`](scripts/check_pr_descriptions.py)). "Docs check: none needed, internal refactor" passes:
  the check forces a *look*, never an edit. Editing the doc does not exempt you — read
  the whole doc, then say what you concluded, and search for the claim your change made
  false, not for the name of the thing you changed.
- A blank line, hidden comment, or fenced example does not count as the explanation.
  [Local code checks](docs/operations/local-code-checks.md#github-description-check-activation)
  explains how description edits refresh their own result without uploading the
  code again or restarting app and server tests.
- **Design-export packages do not land in the repository.** Keep temporary HTML previews,
  copied assets, and handoff notes with the active task or pull request attachments.
  Actual verification screenshots remain useful evidence. Before merging, move
  lasting behavior and copy into the feature guide under `docs/product-onboarding/`,
  shared visual rules into `docs/design/design-principles.md`, and exact values into code.
- Selected live guides carry `<!-- check-quoted-code: true -->`: exact labels, colours,
  and settings they quote must still appear in their declared code
  (`scripts/check_doc_quotes.py`), or carry a narrow explained exception
  (`<!-- quote-check-ignore: exact wording | reason -->`) beside them. Add guides one
  at a time, classifying every warning first.

If you write or inherit a doc that describes how something behaves, give it a
`describes:` comment — joining the check is one line. Dated research and audits that
do not claim current behavior deliberately declare nothing.

## Writing cross-references

Cite a spec section with its full file name plus what the section covers —
"`docs/product-onboarding/grounded-ask-spec.md` §9 (Answer page UI — v1 states)", never
"the spec §9" — and link issues and PRs with their titles or a short gloss, never a
bare number. Full rule: [`.claude/rules/workflow.md`](.claude/rules/workflow.md) rule 8.
