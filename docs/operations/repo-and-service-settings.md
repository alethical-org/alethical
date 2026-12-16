# Repo and service settings

<!-- describes: .github/workflows/railway-timings.yml, scripts/railway_deployment_timings.py, scripts/check_hosted_service_settings.py, scripts/supabase_oauth_state.mjs, scripts/lib/supabase_oauth_artifacts.mjs, .github/workflows/hosted-service-settings.yml -->

This file is the source of truth for Alethical's GitHub, Vercel, Railway, and
Supabase settings outside the repository. The free read-only check in
`.github/workflows/hosted-service-settings.yml` reads these tables directly and
compares them with GitHub, Vercel, Railway, and Supabase wherever stable read access
exists. Secrets are named here, never their contents.

**Why it exists.** In July 2026, Dependabot alerts were found switched off for the
project's entire life. The first scan returned 70 open alerts
([#691](https://github.com/alethical-org/alethical/issues/691)). The same review found
`main` with no branch protection and secret scanning disabled. A stated intended value
makes later drift visible.

**How to read Automated check.** `Live` means the workflow reads the provider and
compares the value. `Live with NAME` means a missing narrow credential is reported as
unchecked, never matched. `Tracked file` means the value lives in the named repository
file. `Unchecked` names the exact missing safe access and its follow-up issue.

## GitHub repository

Set under **Settings** on `github.com/alethical-org/alethical`. Verified 2026-08-11.

| Setting | Intended | Why | Automated check |
| --- | --- | --- | --- |
| Visibility | **Public** | Everything committed is world-readable. | Live |
| Dependabot alerts | **On** | Off until July 2026, when 70 unseen alerts were found. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| Dependabot malware alerts | **On** | Adds free warnings for dependencies known to contain malware. | Unchecked: GitHub has no official per-repository read field for this switch; [#1559](https://github.com/alethical-org/alethical/issues/1559) |
| Dependabot automatic security fixes | **On** | Grouping in `.github/dependabot.yml` keeps the updates reviewable. `.github/workflows/dependabot-accept.yml` queues all but major version changes to merge after every required check passes. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| Private vulnerability reporting | **On** | Lets a visitor report a security flaw without publishing it. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| CodeQL code scanning | **On**; languages `actions`, `javascript-typescript`, `python`; schedule `weekly` | Default setup checks these languages on changes and weekly; the Monday security repair review handles findings. Enabled 7 October 2026. | Live with `REPO_SETTINGS_TOKEN`; read-only default-setup API requires Administration read access. Without that token this job reports unchecked; the Monday Codex review reads setup through existing local GitHub access. |
| Secret scanning | **On** | GitHub looks for leaked credentials in the full public history. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| Secret scanning push protection | **On** | Blocks a found credential before it becomes public. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| Free secret scan in `ci.yml` | **On** | TruffleHog remains the free fallback if GitHub's public-repository protection changes. | Tracked file: `.github/workflows/ci.yml` |
| Secret scanning validity checks | **Off** | GitHub accepted an enable request in July 2026 but kept this low-value switch disabled. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| Allow squash merge | **On** | This is the repository's merge style. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| Allow merge commits | **Off** | Keeps the history to the 1 approved merge style. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| Allow rebase merge | **Off** | Keeps the history to the 1 approved merge style. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| Automatically delete head branches | **On** | Removes merged branches from parallel work. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| Branch protection on `main` | **On** | A direct push could otherwise release both services and run production migrations without checks. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| Organization two-step login requirement | **Off** until 2 outside collaborators enroll | Turning it on now would remove `joelethical` and `Myahmyahmeow-cat`, who have not enabled it. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |

### Branch protection on `main`

Enabled 2026-07-28.

| Setting | Value | Why this value | Automated check |
| --- | --- | --- | --- |
| Require a pull request | **Yes** | Closes the direct-push release path. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| Required approving reviews | `0` | Sessions can merge low-risk work under the repository release rules. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| Required Code Owner review | **No** | Pull requests carry no human reviewers and the repository has no `.github/CODEOWNERS` file; required checks, security scans and independent AI review gate merges. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| Dismiss old approvals after a new push | **No** | A required current branch can change after review without causing a repeat-review loop. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| Required status checks | `changes`, `backend`, `frontend`, `description-checks` | Code checks run in `.github/workflows/ci.yml`; `.github/workflows/pr-description.yml` checks the latest change explanation without rerunning code tests. All 4 results must come from GitHub Actions. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| Strict (branch must be up to date) | **On** | Every merge is tested with current `main`. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| Resolve review conversations | **On** | Open review findings must be answered before merge. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| Enforce for admins | **On** | Owners cannot skip a failed check or the pull-request path. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| Force pushes / branch deletion | **Blocked** | Prevents rewriting or deleting the protected branch. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| Merge queue | **On** (rule set 18447273: squash, `ALLGREEN`, up to 5 entries tested at once, 1 merged at a time, 0-minute wait, 60-minute check timeout) | Every PR enters the queue through `gh pr merge --auto --squash --match-head-commit`; the queue tests each entry on top of current `main` and every entry ahead of it, so a waiting PR no longer merges `main` in by hand and reruns its checks each time `main` moves. Strict up-to-date protection and all 4 required checks stay on for admins too. Merging 1 entry at a time keeps 1 push per change, so each change gets its own website build. Without it, parallel changes restart each other's checks: on 2026-12-08, with 5 or more changes merging at once, 1 change's checks restarted 4 times. The timing evidence for the cost of the queue's second run is in [issue 2654](https://github.com/alethical-org/alethical/issues/2654). See `.claude/rules/workflow.md` rule 10. | Unchecked: the hosted-settings checker reads only classic branch protection. Verify the repository rule set separately: it holds a `merge_queue` rule with these parameters. |

The required `backend` check reports `skipped` on unrelated changes, which GitHub
accepts as satisfied; the required `frontend` check is a small job that passes once its
3 jobs (`frontend-checks`, `frontend-browser-reader`, `frontend-browser-specs`) all passed, or all were skipped
because the path selection said the frontend was not needed. Keep path filters inside jobs, not on the workflow trigger,
so all 4 required checks report for pull requests and merge groups. Editing a pull
request description refreshes `description-checks`, not the saved code-test results.

## GitHub Actions secrets

Every key below is an environment secret of `production-keys` (Settings, Environments), not a repository secret, so only a job running from `main` can read it. The live check reads names only and reports drift for a key missing from the environment or still kept as a repository secret.

| Secret | Intended | Used by | For | Automated check |
| --- | --- | --- | --- | --- |
| `OPENAI_API_KEY` | Present in `production-keys` | `source-record-refresh.yml` bill jobs only | Refreshes search for changed official text under [issue 1323](https://github.com/alethical-org/alethical/issues/1323); automatic summaries remain off. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| `CLOUDFLARE_R2_ACCESS_KEY_ID` | Present in `production-keys` | `mirror-raw-files.yml` | Writes the backup copy of source files. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| `CLOUDFLARE_R2_BUCKET` | Present in `production-keys` | `mirror-raw-files.yml` | Names the backup bucket. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| `CLOUDFLARE_R2_ENDPOINT` | Present in `production-keys` | `mirror-raw-files.yml` | Reaches the backup bucket. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| `CLOUDFLARE_R2_SECRET_ACCESS_KEY` | Present in `production-keys` | `mirror-raw-files.yml` | Authenticates writes to the backup bucket. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| `RAILWAY_TOKEN` | Present in `production-keys` | `railway-deploy.yml`, `hosted-service-settings.yml`, `railway-timings.yml` | Targets the production Railway project for manual releases and read-only checks. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| `SUPABASE_OAUTH_CLIENT_ID` | Present in `production-keys` | `hosted-service-settings.yml` | Names the Supabase OAuth app that can read sign-in settings only. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| `SUPABASE_OAUTH_CLIENT_SECRET` | Present in `production-keys` | `hosted-service-settings.yml` | Authenticates the narrow Supabase OAuth app when it refreshes access. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| `SUPABASE_OAUTH_REFRESH_TOKEN` | Present in `production-keys` | `hosted-service-settings.yml` | Starts the first read-only Supabase check; each later rotating token comes from the encrypted workflow artifact. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| `SUPABASE_DB_PASSWORD` | Present in `production-keys` | database maintenance workflows | Builds the production database address. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| `SUPABASE_PROJECT_URL` | Present in `production-keys` | database maintenance workflows | Targets the production Supabase project. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| `SUPABASE_STORAGE_S3_ACCESS_KEY_ID` | Present in `production-keys` | `mirror-raw-files.yml` | Reads the main source-file store. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| `SUPABASE_STORAGE_S3_ENDPOINT` | Present in `production-keys` | `mirror-raw-files.yml` | Reaches the main source-file store. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| `SUPABASE_STORAGE_S3_REGION` | Present in `production-keys` | `mirror-raw-files.yml` | Names the main source-file store region. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| `SUPABASE_STORAGE_S3_SECRET_ACCESS_KEY` | Present in `production-keys` | `mirror-raw-files.yml` | Authenticates reads from the main source-file store. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| `VERCEL_ORG_ID` | Present in `production-keys` | `vercel-deploy.yml`, `hosted-service-settings.yml` | Targets Alethical's Vercel account. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| `VERCEL_PROJECT_ID` | Present in `production-keys` | `vercel-deploy.yml`, `hosted-service-settings.yml` | Targets the production web project. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| `VERCEL_TOKEN` | Present in `production-keys` | `vercel-deploy.yml`, `hosted-service-settings.yml` | Reads production web settings and supports manual releases. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| `ALETHICAL_EDGE_SECRET` | Present in `production-keys` | `address-copy-control.yml` | Sends the header the production API requires on its direct Railway address; the same value as Railway's `ALETHICAL_EDGE_SECRET` and the Cloudflare rule. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| `CLOUDFLARE_API_TOKEN` | Present in `production-keys` | `campaign-money-refresh.yml`, `source-record-refresh.yml` | Clears saved answers from the Cloudflare cache after a refresh, only when that clearing is switched on. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |
| `CLOUDFLARE_ZONE_ID` | Present in `production-keys` | `campaign-money-refresh.yml`, `source-record-refresh.yml` | Names the Cloudflare zone whose cache that clearing targets. | Live with `REPO_SETTINGS_TOKEN`; [#1557](https://github.com/alethical-org/alethical/issues/1557) |

### Production keys are readable only from main

A repository secret is readable by a workflow started from any branch, so an
unreviewed branch could add a workflow that reads every key. The keys therefore live
only in the GitHub environment `production-keys`, which admits only runs from `main`
(Settings, Environments, deployment branches: `main`). Every job that uses one names it
(`environment: production-keys`); `scripts/tests/docs_tree/test_production_keys_environment.py`
checks direct key references in both workflow file extensions, rejects production
keys inherited from the whole workflow and checks that planning, collection and
health reporting each still bind both required database keys. The test cannot
confirm key values or actual access. The [live monitor](error-monitoring.md#when-public-records-stop-updating)
checks collection starts independently. The `collection-ai-review` and
`pillow-security-runtime` environments admit only `main` too.

To add or replace a key, save it under Settings, Environments, `production-keys`,
Environment secrets, never as a repository secret, and add its row to the table above.
A repository copy of any of these names is reported as drift by the monthly
hosted-settings check.

## Vercel project

Set under **Settings** for the `alethical-web` project. Verified 2026-08-15.

| Setting | Intended | Why | Automated check |
| --- | --- | --- | --- |
| Project | `alethical-web` | Prevents a valid credential from checking the wrong project. | Live |
| Root Directory | `.` | The build, server functions, and `vercel.json` start at the repository root. | Live |
| Git repository | `alethical-org/alethical`, production branch `main`, automatic releases **on** | Vercel's Git connection is the normal web release path. | Live |
| Ignored Build Step | The `ignoreCommand` in `vercel.json` | Documentation-only and backend-only changes stop before a paid build. | Tracked file: `vercel.json` |
| Branches that never deploy | `git.deploymentEnabled` in `vercel.json`: `gh-readonly-queue/**` off | The merge queue's temporary branches hold the same commit main receives seconds later, so their preview build is paid for and never used. | Tracked file: `vercel.json` |
| Deployment Protection | `all_except_custom_domains` | Preview addresses require Vercel login while custom production domains stay public. | Live |
| Protection Bypass for Automation | **On** | Signed-in checks can reach protected previews through `VERCEL_AUTOMATION_BYPASS_SECRET`. | Live |
| Production domain | `www.alethical.com` | Names the public web address. | Live |
| Apex redirect | `alethical.com` to `www.alethical.com`, HTTP `308` | Keeps 1 permanent public address. | Live |

### Vercel environment variables

The live check reads names and release targets only. It never asks Vercel for values.

| Setting | Intended | Why | Automated check |
| --- | --- | --- | --- |
| `CRON_SECRET` | Production | Lets only Vercel's own scheduled call open the private search-measurement route (`api/search-measurements.ts`); shorter than 32 characters refuses every request. | Live |
| `SEARCH_MEASUREMENT_WRITE_TOKEN` | Production | Lets that route save its measurements through the API's private write endpoint; it must equal the API's own copy. | Live |
| `EXPO_PUBLIC_API_URL` | Preview, Production | Points each released web app at the production API. | Live |
| `EXPO_PUBLIC_AUTH_RESEND_WAIT_SECONDS` | Production | Matches Supabase's real email resend wait. | Live |
| `EXPO_PUBLIC_CHECKLY_STATUS_URL` | Production | Gives every reader the public Checkly availability detail page. | Live |
| `EXPO_PUBLIC_EMAIL_PASSWORD_SIGN_IN_ENABLED` | Production | Keeps the proven email and password option visible. | Live |
| `EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Production | Lets the web app use the public Supabase client. | Live |
| `EXPO_PUBLIC_SUPABASE_URL` | Production | Points sign-in at the production Supabase project. | Live |
| `TRAFFIC_COUNTING_STARTED_AT` | Production | Anchors the public traffic total. | Live |
| `TRAFFIC_EXCLUDED_ACCOUNT_IDS` | Production | Stops signed-in page-view collection for the confirmed team accounts. | Live |
| `VERCEL_ANALYTICS_ACCESS_TOKEN` | Production | Reads the production traffic total. | Live |
| `VERCEL_ANALYTICS_PROJECT_ID` | Production | Targets the production traffic project. | Live |
| `VERCEL_ANALYTICS_TEAM_ID` | Production | Targets Alethical's Vercel account for traffic reads. | Live |
| `GOOGLE_SEARCH_CONSOLE_GCP_PROJECT_NUMBER` | Production | Names the Google Cloud project that exchanges Vercel's short-lived identity. | Live |
| `GOOGLE_SEARCH_CONSOLE_SERVICE_ACCOUNT_EMAIL` | Production | Names the read-only machine account for Google Search Console. | Live |
| `GOOGLE_SEARCH_CONSOLE_WORKLOAD_IDENTITY_POOL_ID` | Production | Names the Google identity pool that trusts Vercel Production. | Live |
| `GOOGLE_SEARCH_CONSOLE_WORKLOAD_IDENTITY_PROVIDER_ID` | Production | Names the Google identity provider for Vercel Production. | Live |
| `GOOGLE_SEARCH_CONSOLE_SITE_URL` | Production | Targets the whole `alethical.com` Search Console property. | Live |
| `BING_WEBMASTER_API_KEY` | Production | Reads Alethical's combined Bing discovery totals. | Live |
| `BING_WEBMASTER_SITE_URL` | Production | Targets Alethical's verified Bing site. | Live |
| `CHECKLY_API_KEY` | Production | Reads the 3 public availability checks. | Live |
| `CHECKLY_ACCOUNT_ID` | Production | Targets Alethical's Checkly account. | Live |
| `CHECKLY_WEB_CHECK_ID` | Production | Targets the main website availability check. | Live |
| `CHECKLY_TRAFFIC_CHECK_ID` | Production | Targets the former public Site Metrics address, which now opens the private sign-in shell. It does not prove private report data is available. | Live |
| `CHECKLY_API_READY_CHECK_ID` | Production | Targets the data service and database readiness check. | Live |
| `CLOUDFLARE_ANALYTICS_API_TOKEN` | Production | Reads sitewide browser-speed totals. | Live |
| `CLOUDFLARE_ACCOUNT_ID` | Production | Targets Alethical's Cloudflare account. | Live |

Team exclusion is active for 3 of the 4 team accounts. Append the 4th stable Supabase
account identifier to `TRAFFIC_EXCLUDED_ACCOUNT_IDS` in Vercel and Railway after it is
confirmed. Both live routes report `teamExclusionConfigured: true` while the list is
nonempty; that answer does not mean all 4 accounts are present.

## Railway project

Set under **Settings** for the `alethical-api` service in production. Verified
2026-08-15.

| Setting | Intended | Why | Automated check |
| --- | --- | --- | --- |
| Project | `alethical` | Prevents a valid project token from checking a different Railway project. | Live |
| Environment | `production` | Prevents a valid project token from checking a preview environment. | Live |
| Service | `alethical-api` | Names the production API service. | Live |
| Production domain | `alethical-api-production.up.railway.app` | Names the direct production API address. With `ALETHICAL_EDGE_SECRET` set, it answers only health checks and requests carrying Cloudflare's header ([api-cdn-setup.md](api-cdn-setup.md#accepting-only-traffic-that-came-through-cloudflare)). | Live |
| Git repository | `alethical-org/alethical`, production branch `main`, automatic releases **on** | Railway's Git connection is the normal API release path. | Live |
| Wait for CI | **Off** | A GitHub runner outage must not stop Railway from applying a required database change. | Live |
| Configuration file | Root `railway.json` | Keeps Railway pointed at the reviewed build and release settings in this repository. | Live |
| Build command | The `buildCommand` in `railway.json` | Installs the exact saved package versions used to build the API. | Unchecked: needs typed effective-deployment fields in Railway's public API, readable with the existing `RAILWAY_TOKEN`; Railway's `Deployment.meta` is undocumented JSON and `ServiceInstance` returns dashboard values; [#1572](https://github.com/alethical-org/alethical/issues/1572) |
| Before-deploy command | The `preDeployCommand` in `railway.json` | Applies database changes before the new API starts. | Unchecked: needs typed effective-deployment fields in Railway's public API, readable with the existing `RAILWAY_TOKEN`; Railway's `Deployment.meta` is undocumented JSON and `ServiceInstance` returns dashboard values; [#1572](https://github.com/alethical-org/alethical/issues/1572) |
| Start command | The `startCommand` in `railway.json` | Starts the public API with the reviewed server settings. | Unchecked: needs typed effective-deployment fields in Railway's public API, readable with the existing `RAILWAY_TOKEN`; Railway's `Deployment.meta` is undocumented JSON and `ServiceInstance` returns dashboard values; [#1572](https://github.com/alethical-org/alethical/issues/1572) |
| Healthcheck path | The `healthcheckPath` in `railway.json` | Sends traffic only after the API can reach the database at the expected version. | Unchecked: needs typed effective-deployment fields in Railway's public API, readable with the existing `RAILWAY_TOKEN`; Railway's `Deployment.meta` is undocumented JSON and `ServiceInstance` returns dashboard values; [#1572](https://github.com/alethical-org/alethical/issues/1572) |
| Healthcheck timeout | The `healthcheckTimeout` in `railway.json` | Gives the API a limited time to become ready before a release fails. | Unchecked: needs typed effective-deployment fields in Railway's public API, readable with the existing `RAILWAY_TOKEN`; Railway's `Deployment.meta` is undocumented JSON and `ServiceInstance` returns dashboard values; [#1572](https://github.com/alethical-org/alethical/issues/1572) |
| Restart policy | The `restartPolicyType` and `restartPolicyMaxRetries` in `railway.json` | Restarts the API after a failure without hiding a service that keeps crashing. | Unchecked: needs typed effective-deployment fields in Railway's public API, readable with the existing `RAILWAY_TOKEN`; Railway's `Deployment.meta` is undocumented JSON and `ServiceInstance` returns dashboard values; [#1572](https://github.com/alethical-org/alethical/issues/1572) |

Railway's [config-as-code guide](https://docs.railway.com/config-as-code) says the
values in `railway.json` override the dashboard without changing what the dashboard
shows. Railway's public API and command-line tool return successful deployments with
`Deployment.meta`, but Railway defines that value only as undocumented JSON. The typed
`ServiceInstance` fields are the dashboard values, so treating either source as a stable
read of the final deployment settings would create a false alarm. The live check confirms
only the supported `railwayConfigFile` value until Railway adds typed fields for the final
deployment settings.

### Read deployment stage times

Run **Railway deployment timings** manually. Leave
`deployment_id` blank for the latest production API deployment, or supply a Railway
deployment ID. The job confirms project `alethical`, environment `production`, and
service `alethical-api` before reading events. It uses only `RAILWAY_TOKEN`; the
settings workflow, including its Supabase grant history and concurrency group,
is separate and unchanged. Pull requests only run credential-free fixtures.

[`railway_deployment_timings.py`](../../scripts/railway_deployment_timings.py) reads
fixed queries from Railway's [typed API schema](https://github.com/railwayapp/cli/blob/master/src/gql/schema.json).
It retains event IDs, phase names, start/end times, reported durations, attempt
numbers and skipped markers in the `railway-timings-<run>-<attempt>` artifact.
It never queries logs, variable values, configuration or untyped deployment metadata.
The read has request, response-size and pagination limits; detected truncation or
failed pagination stops the report. Events can change while pages are read, and a
provider-omitted history cannot be detected; this is not an atomic snapshot.

Each event stays separate, including retries and overlaps. Missing phases and
unfinished, skipped or invalid event times stay unknown, never zero. Durations
are not added into a deployment total. Dependency waiting excludes unreported queue
waits; before-deploy time does not isolate database migrations; container creation
does not measure the exact app start; healthcheck events do not establish the first
successful public readiness response. Deployment dates do not prove a Git commit.
These limits also appear inside the retained report. Measure before proposing a
build or deployment change.

### Railway environment variables

The live check reads names only with Railway's `decryptVariables: false` option.

The mail demo is staged off while its dedicated R2 bucket and credentials are
pending. Its rows below are activation targets, not evidence of completed setup.
[Political mail activation](political-mail-upload.md#before-enabling) owns the
private-store checks, synthetic save and real-recipient collection hold.

| Setting | Intended | Why | Automated check |
| --- | --- | --- | --- |
| `ALETHICAL_ADDRESS_SUGGESTION_INDEX_ENABLED` | Present; intended accepted-production value `true` | Answers suggestions from the shared public address copy after [deployment.md § Address suggestion copy activation](deployment.md#address-suggestion-copy-activation) passes; missing, expired or unusable copies use Minnesota's live service. | Live: presence only; value and activation gates are checked during release |
| `ALETHICAL_ADDRESS_SUGGESTION_INDEX_DIRECTORY` | Absent | The copy uses the container's temporary folder; set only if activation chooses a different shared folder. | Live |
| `ALETHICAL_ADMIN_ACCOUNT_IDS` | Present | Binds private account visibility to explicitly approved Supabase identities; current confirmed email and active status are also required. An approved email needs an existing confirmed account and a listed identifier before access activates. | Live |
| `ALETHICAL_COMMENT_EMAIL_ENABLED` | Present | Enables durable reader and administrator comment alerts after the release privacy checks; local and test environments keep it false. | Live |
| `ALETHICAL_PROFILE_CLAIM_EMAIL_ENABLED` | Present; intended accepted-production value `true` | Staged absent/off until the profile-claim release checks pass, then enables saved request and decision notifications through the existing Resend service; local and test environments keep it false. | Live: presence only; value and activation gates are checked during release |
| `ALETHICAL_MAIL_ANALYSIS_ENABLED` | Present; `true` only after [analysis acceptance](political-mail-analysis.md) passes | Turns on private analysis of uploaded mail; absence or `false` leaves the analysis queue unclaimed, and turning it off keeps existing results. Upload acceptance never waits for it. | Live: presence only; value and activation gates are checked during release |
| `ALETHICAL_MAIL_UPLOAD_ENABLED` | Present; `true` only after private storage checks, with synthetic uploads first | Opens the invitation demo; absence or `false` rejects access. Real recipient mail remains held for retention and disclosure decisions. | Live: presence only; value and activation gates are checked during release |
| `MAIL_UPLOAD_SUPABASE_BUCKET` | Present | Names the dedicated private original-photo bucket, separate from the source archive. | Live: presence only; bucket privacy is checked during release |
| `POLICY_AD_SUPABASE_BUCKET` | Present; `policy-ad-files` | Names the private bucket for policy ad videos, caption files and legislators' own videos ([policy-ads-system-design.md](../architecture/policy-ads-system-design.md), status line). Files reach readers only through the API's short-lived links. | Live: presence only |
| `MAIL_UPLOAD_R2_BUCKET` | Present | Names the dedicated private backup bucket, separate from the source-archive mirror. | Live: presence only; public routes must be off at release |
| `MAIL_UPLOAD_R2_ENDPOINT` | Present | Reaches that private backup store. | Live: presence only |
| `MAIL_UPLOAD_R2_ACCESS_KEY_ID` | Present | Identifies server-side access scoped to the mail backup bucket. | Live: presence only; key scope is checked during release |
| `MAIL_UPLOAD_R2_SECRET_ACCESS_KEY` | Present | Authenticates private backup writes and read-back checks; never exposed to the browser. | Live: presence only |
| `ALETHICAL_MAIL_UPLOAD_RATE_PER_MIN` | Absent | Uses the built-in 60-request/minute throttle; shared database quotas remain separate hard limits. | Live |
| `ALETHICAL_CONTACT_RATE_PER_MIN` | Present | Limits repeated Contact us requests. | Live |
| `ALETHICAL_CONTACT_EMAILS_PER_DAY` | Absent | Uses the built-in cap of 40 Contact us emails a day across all writers, inside Resend's shared free-plan allowance. | Live |
| `ALETHICAL_SOURCE_REFRESH_APP_ID` | Present | Identifies the dedicated `alethical-record-updater` GitHub App, limited to Actions write and metadata read on this repository, that queues due public-record work ([source-refresh-dispatch.md](source-refresh-dispatch.md)). | Live: presence only |
| `ALETHICAL_SOURCE_REFRESH_INSTALLATION_ID` | Present | Names that App's single-repository installation. | Live: presence only |
| `ALETHICAL_SOURCE_REFRESH_PRIVATE_KEY` | Present | Signs the App's short-lived installation token requests; never printed or logged. | Live: presence only |
| `ALETHICAL_SOURCE_REFRESH_DISPATCH_ENABLED` | Present; `true` only after the activation checks in [source-refresh-dispatch.md](source-refresh-dispatch.md) pass | Turns on the API's 60-second wake that queues due source jobs; off, the hourly GitHub schedule is the only clock. | Live: presence only; value is checked during activation |
| `ALETHICAL_SOURCE_REFRESH_FAMILIES` | Present when dispatch is on, holding the same JSON list as the `SOURCE_REFRESH_FAMILIES` repository variable | Limits the wake to the source families already activated. | Live: presence only |
| `ALETHICAL_FINANCE_SIGN_IN_CODE_ENABLED` | Present; `1` | Enables emailed codes for previously approved accounts on older clients. Current signup and recovery use the shared account flows. | Live: presence only |
| `SUPABASE_SECRET_KEY` | Present | Server-side Supabase administration key. This secret stays out of browser builds. | Live: presence only |
| `ALETHICAL_FINANCE_RESEARCH_EMAIL` | Present | Legacy investor account selection. The retired investor sign-in cannot issue a session. | Live: presence only |
| `ALETHICAL_FINANCE_SIGN_IN_RATE_PER_MIN` | Absent | Limits email-code requests from older clients. The shared account flows use the Supabase sign-in limits. | Live: presence only |
| `ALETHICAL_CORS_ORIGINS` | Present | Limits which websites can call the API from a browser. | Live |
| `ALETHICAL_EMAIL_ENABLED` | Present | Turns production Contact us delivery on. | Live |
| `ALETHICAL_EMAIL_FROM` | Present | Sets the verified sender address. | Live |
| `ALETHICAL_EMAIL_TRANSPORT` | Present | Sends production mail through Resend. | Live |
| `DATABASE_URL` | Present | Connects the API to the production database. | Live |
| `ALETHICAL_EDGE_SECRET` | Present; turned on through the steps in [api-cdn-setup.md](api-cdn-setup.md#accepting-only-traffic-that-came-through-cloudflare) | Makes the API refuse requests that did not come through Cloudflare; unset, nothing is refused. | Live: presence only |
| `ALETHICAL_EDGE_SECRET_PREVIOUS` | Absent; Present only while rotating that secret | Keeps the old secret accepted until Cloudflare sends the new one. | Live: presence only |
| `ALETHICAL_EDGE_SECRET_REPORT_ONLY` | Absent; Present only while turning the check on | Counts matching and missing headers without refusing any request. | Live: presence only |
| `INTERNAL_API_TOKEN` | Absent | No trusted job uses the internal routes; leaving the token unset makes every request fail closed. | Live |
| `OPENAI_API_KEY` | Present | Powers live question sorting, answers, and search embeddings. | Live |
| `PYTHON_VERSION` | Present | Pins the Python version Railway uses to build the API. | Live |
| `RESEND_API_KEY` | Present | Authenticates production Contact us email. | Live |
| `SEARCH_MEASUREMENT_WRITE_TOKEN` | Present | Accepts saved search measurements from the website's private scheduled route (`alethical/api/routers/search_measurements.py`); shorter than 32 characters refuses every write. | Live: presence only |
| `SENTRY_DSN` | Present | Sends deliberately limited server failures to Alethical's Sentry project. | Live |
| `SUPABASE_DB_PASSWORD` | Present | Lets production maintenance commands build a database connection without copying a full address. | Live |
| `SUPABASE_POOLER_HOST` | Present | Routes production maintenance commands through Supabase's reachable connection pool. | Live |
| `SUPABASE_PUBLISHABLE_KEY` | Present | Lets the API make public Supabase requests. | Live |
| `SUPABASE_PROJECT_REF` | Present | Names the Supabase database user for production maintenance commands. | Live |
| `SUPABASE_PROJECT_URL` | Present | Targets the production Supabase project for maintenance commands. | Live |
| `SUPABASE_STORAGE_S3_ACCESS_KEY_ID` | Present | Identifies production source-file and private mail-photo storage requests. | Live: presence only |
| `SUPABASE_STORAGE_S3_ENDPOINT` | Present | Reaches the primary object store used by source collection and private mail uploads. | Live: presence only |
| `SUPABASE_STORAGE_S3_REGION` | Present | Names the primary object-store region for source collection and private mail uploads. | Live: presence only |
| `SUPABASE_STORAGE_S3_SECRET_ACCESS_KEY` | Present | Authenticates source-file and private mail-photo storage requests. | Live: presence only |
| `SUPABASE_URL` | Present | Points the API at the production Supabase project. | Live |
| `TRAFFIC_EXCLUDED_ACCOUNT_IDS` | Present | Discards confirmed team actions and removes confirmed team readers and watches from public totals. | Live |
| `UV_VERSION` | Present | Pins the package installer Railway uses to build the API. | Live |

Profile-claim email activation is part of the accepted release, not evidence that
sending is already on. Keep `ALETHICAL_PROFILE_CLAIM_EMAIL_ENABLED` absent or `false`
until the checks in
[deployment.md § Profile claim email activation](deployment.md#profile-claim-email-activation)
pass, then set it to `true` in Railway. The other email readiness settings must also
remain valid. The settings checker reads variable names and cannot prove the value
or that a message was delivered.

Team exclusion is active for 3 of the 4 team accounts. Append the 4th stable Supabase
account identifier to `TRAFFIC_EXCLUDED_ACCOUNT_IDS` in Vercel and Railway after it is
confirmed. Both live routes report `teamExclusionConfigured: true` while the list is
nonempty; that answer does not mean all 4 accounts are present.

## Sentry project

Set under **Settings** in Sentry organization `Alethical`. Verified 2026-08-15.

| Setting | Intended | Why | Automated check |
| --- | --- | --- | --- |
| Account | Google sign-in with `alethicaldev@gmail.com` | Keeps Alethical's vendor access out of a maintainer's personal accounts. | Manual |
| Data location | United States | Matches Alethical's Minnesota service and Railway's US server. | Manual |
| Plan | Developer | Supplies the needed grouping, 30-day view, and email for $0. | Manual |
| Project | `alethical-api`, FastAPI | Keeps server failures separate and clearly named. | Manual |
| Products | Error monitoring on; logs, tracing, profiling, and metrics off | Sends only the deliberately captured failures. | Manual |
| Data scrubbing | Server-side scrubber and default scrubbers on | Adds a second barrier if a future caller sends a sensitive field. | Manual |
| IP address storage | Prevented | Stops Sentry from turning a server or reader network address into a stored location. | Manual |
| Source access | No connected repository; JavaScript source fetching and source-code context off | Prevents Sentry from copying source beyond the stack locations sent with an event. | Manual |
| Spike protection | On | Keeps one failure storm from consuming the free allowance. | Manual |
| New-issue alert | Email `alethicaldev@gmail.com` | Makes a grouped failure visible without someone checking a dashboard. | Verified by production event `ALETHICAL-API-1` on 2026-08-15 |

## Supabase sign-in

Set under **Authentication** in the Alethical Supabase project. Verified 2026-08-21.
The monthly check uses a Supabase OAuth grant limited to `auth:read`. It cannot change a
Supabase setting. No Supabase personal access token is stored. Supabase replaces the
refresh token after every use, so the workflow encrypts each replacement with the OAuth
client secret and keeps 2 ciphertext-only GitHub Actions artifacts for 90 days. Runs wait
for the prior run. Both restore jobs use the same metadata-only selector, which reads all
pages for the 2 saved names and selects by artifact creation time, not run creation time:
retrying an older run can save the newest replacement. Each candidate must belong to this
repository and workflow, with a `push`, `schedule`, `workflow_dispatch`, or
`pull_request_target` event. The run must be complete, except the current run's exact
retry may restore the copy its prior attempt saved. A failed later settings check does
not make a successfully saved replacement unusable.

The selector makes at most 50 metadata requests. Missing pages, changed pagination,
unreadable metadata, exhausted budget, or equal newest creation times across different
trusted runs stop restoration. Equal times within 1 run use the larger artifact ID. An
expired newest copy also stops restoration, even if an older copy remains: its grant
may already be consumed. Only a complete search finding no trusted saved history permits
the existing bootstrap secret. The listing API is not an atomic snapshot; serialization
prevents this workflow from publishing a replacement during its own lookup. The selector
reads no artifact contents. The workflow downloads only the selected encrypted copy;
missing, corrupt, or unsaved replacements fail the check.

Failures identify whether access renewal or the settings read failed, without printing
response bodies or credentials. An HTTP error during renewal means the settings were
not read; it does not establish changed settings or broken reader sign-in. A settings
read failure still saves any successfully renewed grant through the existing encrypted
copies. Never retry renewal inside the checker: a lost response may already have consumed
the rotating grant. Investigate the failed stage and retained copies before using the
serialized workflow to rerun it.

On 6 October 2026, [the audit](https://github.com/alethical-org/alethical/actions/runs/37484276915)
received HTTP 404 during renewal and saved no replacement. On 7 October,
[an unchanged rerun](https://github.com/alethical-org/alethical/actions/runs/37645269479)
matched all 18 sign-in settings and saved both encrypted replacements. The provider's
internal reason for the earlier response is unknown; no account or setting change was
needed. [Issue 2495](https://github.com/alethical-org/alethical/issues/2495) retains the
investigation and correction to the original failure description.

| Setting | Intended | Why | Automated check |
| --- | --- | --- | --- |
| Site URL | `https://www.alethical.com` | Sends production sign-in links to the public site. | Live with `SUPABASE_OAUTH_REFRESH_TOKEN` |
| Additional redirect URLs | `https://www.alethical.com/**`, `https://alethical.ai/**`, `https://alethicalfinance.com/**`, `https://finance.alethical.com/**`, `http://localhost:8081/**`, `http://127.0.0.1:8081/**`, `http://localhost:19006/**`, `http://127.0.0.1:19006/**`, `alethical://auth/callback` | Allows the production site, Alethical.AI's Google sign-in, local web work, and the future phone app to finish sign-in. The former sign-in addresses are kept for rollback. Preview addresses are added one at a time only while testing. | Live with `SUPABASE_OAUTH_REFRESH_TOKEN` |
| Email provider | **On** | Supports the live email and password option. | Live with `SUPABASE_OAUTH_REFRESH_TOKEN` |
| Google provider | **On** | Keeps Google sign-in available. | Live with `SUPABASE_OAUTH_REFRESH_TOKEN` |
| Confirm email | **On** | A password account cannot claim an address before proving it. | Live with `SUPABASE_OAUTH_REFRESH_TOKEN` |
| Manual identity linking | **Off** | Matching confirmed emails use Supabase's automatic account match. | Live with `SUPABASE_OAUTH_REFRESH_TOKEN` |
| Minimum password length | `8` | Any password with 8 or more characters is accepted. | Live with `SUPABASE_OAUTH_REFRESH_TOKEN` |
| Required character groups | **None** | Capitals, numbers, symbols, and other character types are optional. | Live with `SUPABASE_OAUTH_REFRESH_TOKEN` |
| Prevent leaked passwords | **Off** | A password is never blocked or described because it appeared in an outside list. | Live with `SUPABASE_OAUTH_REFRESH_TOKEN` |
| Secure password change | **Off** | The password form still has a dormant email-code step, so enabling this later cannot strand a reader on a separate screen. | Live with `SUPABASE_OAUTH_REFRESH_TOKEN` |
| Require current password | **Off** | The signed-in password form asks only for the new password. | Tracked file: `apps/frontend/src/components/auth/AccountControl.tsx` |
| CAPTCHA | **Off** | No human-check box ships. | Live with `SUPABASE_OAUTH_REFRESH_TOKEN` |
| Email confirmation template | Confirmation and magic-link subject `Your Alethical account`; exact bodies in [`email-confirmation.html`](../../supabase/templates/email-confirmation.html) and [`account-code.html`](../../supabase/templates/account-code.html) | Create account sends a confirmation link. Recovery sends a code. Older clients can finish their original flow. Supabase drops the final line break when it saves an email, so the comparison ignores it. | Live with `SUPABASE_OAUTH_REFRESH_TOKEN` |
| Password reset template | Supabase `RedirectTo` followed by `TokenHash`; the app supplies Alethical `/reset` with its private values after `#` | Already-issued reset links keep their safe, 1-use route; new Recover requests use the shared code. | Live with `SUPABASE_OAUTH_REFRESH_TOKEN` |
| Password-changed security email | **On** | A changed password sends a warning with a route to Forgot password. | Live with `SUPABASE_OAUTH_REFRESH_TOKEN` |
| Custom SMTP through Resend | **On** at `smtp.resend.com`, sender `ask@alethical.com` | Sends account codes, old reset links, and security notices from `ask@alethical.com`. | Live with `SUPABASE_OAUTH_REFRESH_TOKEN` |
| Email code lifetime | `3600` seconds | A late code stops working after 1 hour. | Live with `SUPABASE_OAUTH_REFRESH_TOKEN` |
| Email code length | `8` digits | The service owns the code length; the app accepts what the reader pastes. | Live with `SUPABASE_OAUTH_REFRESH_TOKEN` |
| Authentication email limit | `30` emails per hour | Limits total account-code and security-email volume. | Live with `SUPABASE_OAUTH_REFRESH_TOKEN` |
| Sign-up and sign-in limit | `30` requests per 5 minutes per internet address | Limits rapid password guesses from 1 address. | Unchecked: Supabase's read-only hosted API exposes the project-wide email-code limit, not this per-address limit; [Supabase rate limits](https://supabase.com/docs/guides/auth/rate-limits) |

[0041_confirmation_password_guard.py](../../alethical/alembic/versions/0041_confirmation_password_guard.py)
removes any password stored before email proof in the same database write that confirms the
address. It changes no confirmed account and reads no other row.

Supabase stores passwords with salted bcrypt. The intended product explanation remains in
[`sign-in-guide.md`](../product-onboarding/sign-in-guide.md); it is not a second settings
list.

## Database backups

As observed on 2026-09-08, the current Supabase Pro plan advertises 7 days of daily
physical database backups. The dashboard can still list older backups, so this is
not a proved maximum time before a deleted row disappears from every backup.
Recovery to an exact point between daily backups (point-in-time recovery) is not
currently enabled. A deleted database row can remain in a retained backup until
that backup expires. This limit is described in
[user-data-retention-policy.md §6](../product-onboarding/user-data-retention-policy.md#6-what-deletion-should-mean).

Supabase database backups do not contain files stored through its Storage API.
Those source files need their separate Cloudflare R2 copies. A visible completed
backup is not a successful restore: follow
[recovery.md](recovery.md) and record the isolated drill separately.
Exact backup timestamps and private restoration measurements stay in the private
recovery evidence. These settings came from the authenticated Supabase dashboard;
the existing hosted-setting checker does not monitor backup retention.

## Settings outside this check

Cloudflare's API routing and email records remain in
[`api-cdn-setup.md`](api-cdn-setup.md). They are outside pull request 703's GitHub,
Vercel, Railway, and Supabase scope.

## Keeping this current

Change the intended row in the same pull request as any hosted-setting change. The free
read-only workflow runs when this file, the checker, its workflow, `railway.json`, or
`vercel.json` changes. It also runs on the 1st day of each month as a backstop for
settings changed on a provider website. It uses GitHub's smallest free runner, makes no
paid API or AI call, and never writes a provider setting.

Proposed checker code runs without provider credentials. A separate trusted copy from
`main` receives the read credentials and parses only the proposed Markdown and JSON data
files. This prevents changed pull-request code from reading Vercel's release token or
Railway's project token.

Drift and unreadable required services fail the workflow. Known access gaps stay yellow
and are listed by name; they are never included in the matched total. The 2 open access
gaps are [#1557](https://github.com/alethical-org/alethical/issues/1557) and
[#1559](https://github.com/alethical-org/alethical/issues/1559).
