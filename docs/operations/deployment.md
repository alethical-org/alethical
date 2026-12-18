<!-- describes: apps/alethical-ai/vercel.json, alethical/api/services/candidate_claim_email.py, alethical/alembic/versions/0068_profile_claim_review.py, alethical/release.py, alethical/api/main.py, apps/frontend/public/index.html, apps/frontend/App.tsx, apps/frontend/src/components/AppErrorBoundary.tsx, apps/frontend/src/data/api.ts, apps/frontend/src/hooks/useAppQueries.ts, apps/frontend/src/lib/authRestore.ts, apps/frontend/src/lib/publicRead.ts, apps/frontend/src/providers/AuthProvider.tsx, api/page.ts, alethical/api/routers/me.py, alethical/api/main.py, alethical/api/request_admission.py, alethical/api/services/ask_router.py, alethical/pipeline/rag_ingest.py, alethical/logging.py, alethical/monitoring.py, railway.json, vercel.json, apps/frontend/metro.config.js, patches/@expo__metro-config@57.0.7.patch, pnpm-workspace.yaml, pnpm-lock.yaml, railpack.json, Dockerfile.backend, alethical/pipeline/tv_ad_redaction.py, alethical/assets/fonts/* -->

# Production setup and recovery

Start here to rebuild production or recover a missed release. Keep each fact in its
own source:

- [`CONTRIBUTING.md`](../../CONTRIBUTING.md) sets up a clean development computer.
- [Repo and service settings](repo-and-service-settings.md) records the intended
  dashboard settings in GitHub, Vercel, Railway, and Supabase.
- [What runs, when, and what it costs](jobs-and-scripts.md) owns every GitHub job,
  trigger, and cost.
- [Data ingestion onboarding](../product-onboarding/data-ingestion-onboarding.md)
  explains the data sources, queues, and production write guards.
- [`.env.example`](../../.env.example) lists settings the code supports and their
  safe local defaults. [Repo and service settings](repo-and-service-settings.md)
  alone owns the intended live names and targets.

## Production map

| Part                                   | Lives in                                                        | Public address                                                                                                   | Normal release                                          |
| -------------------------------------- | --------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| Web app                                | Vercel project `alethical-web`                                  | `https://www.alethical.com`                                                                                      | Vercel watches `main`                                   |
| Alethical.AI web app              | Vercel project `alethical-ai`, folder `apps/alethical-ai`            | `https://alethical.ai`; also `https://alethical-finance.vercel.app` | Vercel releases each merge to `main` that changes it ([§ Alethical.AI](#alethicalai)) |
| API                                    | Railway service `alethical-api`, `production` environment       | `https://api.alethical.com` through Cloudflare; Railway origin `https://alethical-api-production.up.railway.app` | Railway watches `main`, and sometimes misses a push      |
| Database, sign-in, stored source files | Supabase project `naakzorbkqqgbsreulqi`                         | Supabase project URL                                                                                             | Settings and migrations, not a code release             |
| Ingestion                              | GitHub's vote refresh plus commands run from a trusted computer | Writes to Supabase                                                                                               | Automatic vote refresh or deliberate production command |

## Rebuild order

1. Follow [`CONTRIBUTING.md`](../../CONTRIBUTING.md) from a clean clone and prove the
   local API and web app start.
2. Create or select the Supabase project. Copy its project URL, publishable key, and
   database connection details. Apply the sign-in settings in
   [Repo and service settings](repo-and-service-settings.md), then add the callback
   addresses below.
3. Connect Railway service `alethical-api` to `alethical-org/alethical`, branch
   `main`, and environment `production`. Keep `railway.json` as the build and release
   source. Add the intended live settings from
   [Repo and service settings](repo-and-service-settings.md#railway-project).
4. Put Cloudflare in front of the Railway origin as `api.alethical.com` by following
   [Putting a CDN in front of the API](api-cdn-setup.md).
5. Connect Vercel project `alethical-web` to the same repository and branch, from the
   repository root. Keep `vercel.json` as the build source. Add the intended live
   settings from [Repo and service settings](repo-and-service-settings.md#vercel-project).
6. Run the needed ingestion only after both services pass the checks below. Public
   Minnesota records need no key. Paid batch summaries and batch search indexing run
   only through the deliberate commands listed in
   [What runs, when, and what it costs](jobs-and-scripts.md).

## Settings and owners

[Repo and service settings](repo-and-service-settings.md) owns every intended live
GitHub secret name, Vercel name and target, Railway name, and Supabase sign-in value.
Supabase supplies database and sign-in values. OpenAI, Anthropic, and Resend supply their
own keys. A trusted computer keeps deliberate production-work values in an ignored
`.env` file. Never put a secret in an `EXPO_PUBLIC_*` setting because those values ship
to every browser.

[`.env.example`](../../.env.example) lists optional settings the code understands.
Adding an optional setting to production also requires adding its intended live row to
[Repo and service settings](repo-and-service-settings.md) in the same change.

## Backend on Railway

Use the repository `railway.json` config from the repo root. It configures a service named `alethical-api` using the RAILPACK builder. Railway runs Alembic before starting the new API, then checks `/readyz`; that endpoint returns success only when the database is reachable and is at the migration version the code expects, and once the national FCC search file is loaded (or 4 minutes after start, whichever comes first). A failed migration or readiness check leaves the previous API serving.

### Restricted political mail activation

Private analysis has a separate gate, `ALETHICAL_MAIL_ANALYSIS_ENABLED=true`, and
additive migration `0091_mail_analysis`. The production Railpack runtime and local Dockerfile include Tesseract English. The enabled mail worker checks the executable and English data before claiming work; missing OCR leaves the queue unclaimed without blocking uploads.
Enable only after [analysis acceptance](political-mail-analysis.md) passes; upload
acceptance never waits for analysis. Disabling the gate retains existing results.

The no-login mail demo is off unless `ALETHICAL_MAIL_UPLOAD_ENABLED=true`.
Migration `0090_mail_upload` is additive and runs through the normal Railway
before-deploy command. Its dedicated Supabase and R2 buckets must be private;
they must not reuse the permanent public-source archive or its mirror.
[Political mail upload](political-mail-upload.md#before-enabling) owns the exact
settings, invitation commands, synthetic save/read-back checks and rollback.
Check bucket privacy, then verify saved bytes in both stores with controlled
fixtures. Real mail uploads are authorized; retention duration remains unset. Reverting code
or revoking an invitation does not erase stored originals or their backups.

### Preventing request pileups

The API admits at most 12 database-bound requests per process, including `/readyz`.
The request admission middleware holds each place until the response and dependency
cleanup finish. Requests beyond that limit receive HTTP 503 with `Retry-After` and
`Cache-Control: no-store`; CORS headers still let the website read the response.
The basic `/healthz` check runs without a worker thread or database connection.

The cap stays below the SQLAlchemy connection pool's 15-connection capacity and
AnyIO's 40 worker threads. A synchronous route needs a worker again to validate
its response before its request-scoped database session closes. Without admission,
new requests waiting for a connection can occupy every worker and prevent completed
requests from releasing their connections. Increasing the pool or restarting alone
does not remove that cycle. The concurrent regression test uses a small real
connection pool to keep this failure reproducible.

When diagnosing a repeat, compare `/healthz`, `/readyz`, and an unknown route, then
inspect Railway's connection-pool errors and read `pg_stat_activity` without changing
the database. Connections idle inside transactions while requests time out point to
unfinished application work; they do not prove that a database query is slow.
[Issue 2309](https://github.com/alethical-org/alethical/issues/2309) records the
19 September 2026 incident, temporary restart, and release evidence.

`.railwayignore` excludes `apps/frontend`, `docs`, and other paths that are not part of
the backend build when the hand-run fallback uploads a release.

The complete intended Railway variable-name list lives in
[`repo-and-service-settings.md` § Railway environment variables](repo-and-service-settings.md#railway-environment-variables).

Comment alerts additionally require `ALETHICAL_COMMENT_EMAIL_ENABLED=true`.
Stage it off for the first deployment, inspect the migrated comment tables' row
security, then activate delivery using the existing verified Resend setup. The
API process drains saved messages independently from reader requests. See
[editorial-comments-guide.md](../product-onboarding/editorial-comments-guide.md#recovery-privacy-and-delivery)
for delivery gates, retries and safe checks; do not send real test messages.
Keep values only in Railway, never in this repository.

### Profile claim email activation

The intended accepted-production setting is
`ALETHICAL_PROFILE_CLAIM_EMAIL_ENABLED=true`. Delivery is staged off until these
release checks pass; an absent value also means off. This uses the existing
`ALETHICAL_EMAIL_ENABLED=true`, `ALETHICAL_EMAIL_TRANSPORT=resend` and
`RESEND_API_KEY` settings, with no new email service or paid AI call.

Before activation:

1. Confirm migrations `0068_profile_claim_review` and `0069_candidate_person_records`
   are applied, the private claim event/delivery tables have row security enabled
   with no public policies, and the reviewer-deletion cleanup trigger is installed.
2. Pass the real PostgreSQL claim, permission, deletion, concurrent-decision and
   delivery tests with the provider replaced by a test substitute; send no real test
   email. Check current confirmed recipient handling and duplicate protection.
3. Confirm the live candidate/admin routes and approved email image asset answer,
   and the reviewed official public records have been imported and read back.
4. Read the production delivery queue without changing it and confirm the launch
   queue is empty. An unexpected queued row needs investigation before enabling
   sending; never activate the sender merely to test it.
5. Set the profile-claim flag to `true` in Railway, allow the settings release to
   complete, and check service readiness and the saved flag without submitting a
   real claim or decision to generate test mail.

The API starts the saved-message worker at startup and waits 10 seconds after each
completed drain. A drain considers up to 20 ready deliveries by default, with an
absolute limit of 100, and shares the comment sender's database lock. Attempted
messages retain their content and provider key; uncertain delivery stops retrying
after 23 hours. Profile claim requests and admin decisions only save the queue entry, so a
mail failure does not reverse a saved decision. Recipient eligibility is checked
again before delivery. Setting the flag back to `false` pauses future drains;
already handed-off email cannot be recalled.

[find-my-candidates-guide.md § Profile claim email notifications](../product-onboarding/find-my-candidates-guide.md#profile-claim-email-notifications)
owns recipient and message behavior.
[user-data-retention-policy.md §2.10](../product-onboarding/user-data-retention-policy.md#210-candidate-profile-claims-and-campaign-statements)
owns private retention and immediate deleted-reviewer cleanup, including while the
sender is off. Keep all setting values in Railway, never in this repository.

### Address suggestion copy activation

`ALETHICAL_ADDRESS_SUGGESTION_INDEX_ENABLED` is `true` in production. The API
answers suggestions from a shared copy of the state's published address file
(`alethical/api/services/address_suggestion_index.py`). The optional
`ALETHICAL_ADDRESS_SUGGESTION_INDEX_DIRECTORY` names the shared folder; without it the
copy lives in the system temporary folder, shared by every API process in 1 container.

What the copy needs, measured on a Mac on 9 October 2026 from the saved official file:
the source file is 1,057,136,640 bytes; the finished copy is 288,256,000 bytes; a build
peaks at about 1.36 GB of folder space and about 48 MB of memory and takes about 12
seconds after a download that took 39 seconds on that network. The refresher refuses
to start a build with less than 3 GB free. A new container starts with no copy, so each
release downloads the file once more and suggestions use the live service until that
build finishes. The refresher keeps the current and previous good copies,
about 576.5 MB together for this file. With both retained, the source download and
new copy give a calculated later-build file layout of about 1.92 GB. About 1.35 GB
of that is new space during the rebuild; the 3 GB guard checks free space before it.
The 1.36 GB first-build peak is measured. The later layout is calculated, not a
measured maximum: database-index sorting can need additional temporary files, and
a changed source can change these sizes.

Every API start prints 1 line, whether the copy is on or off, so these facts come
from the real host. It starts with `ADDRESS_COPY_CAPACITY ` followed by JSON holding
only `enabled` (true or false), `free_bytes` (free space where the copy folder lives,
read from the nearest existing folder without creating it), `cgroup_current_bytes`
and `cgroup_max_bytes` (the container's memory in use and its limit, `"max"` when
unlimited), and `api_process_count` (running processes with the API's program name,
read without arguments or environment). Any fact the host cannot report is `null`.
A start on a Mac printed
`ADDRESS_COPY_CAPACITY {"api_process_count": null, "cgroup_current_bytes": null, "cgroup_max_bytes": null, "enabled": false, "free_bytes": 394287038464}`.

The manual-only [Address copy capacity workflow](../../.github/workflows/address-copy-capacity.yml)
uses the existing project token to read the exact `alethical` production
`alethical-api` service. Its report contains plan, configured replicas, active
deployment and running-instance IDs, sampled resource usage, and the filtered startup
capacity line. Raw provider replies, other log lines, commands and environment
values remain private. Unknown values remain `null`; sampled disk usage does not
prove free disk. A startup line describes only its container at its dated start.
The shared provider reader identifies itself as
`alethical-address-copy-capacity/1` in its `User-Agent` header. On 9 October 2026,
the same unauthenticated endpoint returned HTTP 403 for Python's default client
and reached GraphQL with the named client. This header applies to capacity reads
and control calls; it does not change token access or activation gates.
Replica counts come from the active deployment's
`meta.serviceManifest.deploy.multiRegionConfig` and the saved environment
configuration, read with `decryptVariables: false`. Only explicit numeric counts
are reported; missing counts never mean 1. Raw metadata and configuration stay
private. The nullable legacy dashboard count is reported separately. A separate
exact-service disk request omits instance grouping, because disk usage may lack
an instance tag.
The authenticated service and instance disk requests can return no usage. The
signed-in owning workspace's service Console provides a read-only terminal for
the exact deployment and instance without registering another access key.
A root-folder scan alone is insufficient: deleted files can remain allocated
through open handles or memory mappings, and mounts can hide application storage.

When disk telemetry is unavailable, the operator may supply `console_storage`
to the control workflow after a complete read-only Console assessment. This is a
conservative operational assessment, not Railway's exact quota measurement. The
record contains the exact `projectId`, `environmentId`, `serviceId`,
`deployment_id`, `instance_id`, and timezone-aware `recorded_at`, plus:

- `root_bytes_before` and `root_bytes_after`: complete allocated-block root scans
  (`du -sx -B1 /`), both greater than 0 and at most 5 GB, differing by at most 1 MiB
- `free_bytes`: at least 3 GB on the copy destination's existing parent
- `deleted_open_bytes`, `deleted_mappings`, `read_errors`: all 0 after examining
  every live process's file handles and mapping list, including traversal errors
- `root_is_overlay`, `copy_on_root_mount`, `expected_runtime_mounts`: exactly true
  after inspecting the mount layout and confirming only provider runtime/system
  mounts, with no separate application storage or concealed application directory
- `expected_processes`: exactly true, and `api_process_count`: exactly 1, with only
  the expected application, launch wrapper,
  reviewed Console shell processes and measurement programs present throughout the scan

Read process names only, never arguments or environment values. Treat failed,
denied, timed-out or unstable reads as incomplete; do not forward raw terminal
output, paths, mount lists or memory maps into the workflow. Retain the private
numeric assessment and the operator's mount/process review. These conditions are
restricted to a small off-state service: the 5 GB ceiling leaves 95 GB of the
published paid allowance for the measured 1.36 GB build and unmeasured filesystem
bookkeeping. They do not establish an unconditional upper bound for hidden provider
storage. Different mounts, unexplained processes or larger use require another
capacity assessment; the console fallback must not be generalized to them.

The evidence must be at most 5 minutes old. Immediately before changing the flag,
the control re-reads the exact active deployment and running instance and validates
freshness again. Missing evidence preserves the metric-only gate. Supplied evidence
cannot override any populated provider disk reading, even a partial or stale one;
that reading must be resolved through the provider path. All existing off-state,
replica, process, memory, deployment ownership and rollback checks remain required.

Railway's [published container rates](https://docs.railway.com/pricing/plans), read
on 9 October, are $10 per GB memory per month, $20 per vCPU per month and $0.05 per
GB outbound. The published table lists no separate incoming-download or ephemeral
storage price. Runtime copy building uses billable CPU and memory; measure the
added live use after activation. These rates are not an account invoice or proof
of no added charge. This activation does not request another resource. The owning Pro workspace has 100 GB shared disk
and $20 included monthly usage. The completed live copy contains 2,220,021 rows
in 288,256,000 bytes. The first post-activation provider samples report about
0.80 GB total API memory, with a 1.70 GB peak against a 24 GB limit. At the published
memory rate, holding 0.80 GB constant for a month would cost about $8 for the whole
API, before CPU and outgoing traffic. This is not an added-copy estimate or an
invoice: the samples are short, and the copy and normal requests share the process.
The paid disk allowance already covers the copy; no new storage plan is needed.

The manual-only [Address copy control workflow](../../.github/workflows/address-copy-control.yml)
accepts `enabled` (default `false`), `release_commit` (the reviewed live API's
40-character commit), and optional `console_storage` (the reviewed numeric JSON
assessment; empty by default). Before turning on, it requires a Hobby or Pro plan, 1 configured
replica in both saved settings and the active deployment, exactly 1 active
deployment and running instance, the repository start
command, a fresh off-state capacity line with 1 API-program process and at least
3 GB free, and at least 256 MiB memory headroom above the higher of startup usage
and that instance's observed usage peak. It also requires either a fresh disk-usage sample leaving at least 3 GB within
Railway's published 100 GB paid-deployment allowance or the complete bounded
Console assessment described above. The host filesystem's larger free-space
reading alone cannot replace that check.
Missing, stale or conflicting facts refuse
activation. Establish applicable charges separately; the automated gate cannot
prove the account's invoice or authorize a new resource.

The control changes only `ALETHICAL_ADDRESS_SUGGESTION_INDEX_ENABLED`, without
starting an automatic deployment, then redeploys the exact reviewed deployment.
It uses the public Railway origin (`https://alethical-api-production.up.railway.app`),
sending the `ALETHICAL_EDGE_SECRET` GitHub Actions secret as the header the origin
requires, because it accepts only traffic that came through Cloudflare
([api-cdn-setup.md](api-cdn-setup.md#accepting-only-traffic-that-came-through-cloudflare)),
to require the same release, ready status and a fresh startup line with the requested
switch. Turning on also requires the known `350 5th Street South, Minneapolis, MN
55415` suggestion to carry `requires_location_check: true`. The first 8 minutes
include checks, deployment, download and building; 6 minutes remain for restoring
off within the 15-minute workflow. These are safety budgets, not measured production
activation times. A failed or uncertain on attempt saves `false`. When the job
holds its exact activation deployment ID, it reads all ownership IDs and cancels
only that deployment in `BUILDING` or `QUEUED`. It waits at most 90 seconds for
that deployment to end or reach `SUCCESS`, reserving 200 seconds for off restoration.
A cancellation reply alone does not establish that the activation has ended.
Other pending states receive no cancellation. Only after the owned activation
settles and no other operator has replaced or queued work does the job redeploy
the reviewed version and inspect the off replacement. Lost deployment IDs,
unknown ownership, and unsettled attempts remain explicitly unconfirmed; the job
never guesses which deployment to cancel. Both workflows preserve the existing
production-deployment queue and never create resources.

Activation and later capacity reviews are tracked in
[issue 2585](https://github.com/alethical-org/alethical/issues/2585):

1. Establish the Railway service's actual free disk in its running container,
   memory headroom and process count from the `ADDRESS_COPY_CAPACITY` line in
   Railway's logs, and whether the plan charges for that disk, memory or the incoming
   1.06 GB per release and per 12 hours. Do not assume these from another service or plan. A persistent volume would
   avoid downloading on every release but is a new paid resource needing its own
   approval.
2. Run the Address copy control workflow with `enabled=true` and the reviewed live
   release commit. Change the flag's row in
   [repo-and-service-settings.md § Railway environment variables](repo-and-service-settings.md#railway-environment-variables)
   to Present in the same change.
3. After the release finishes and the copy has had time to build, send a public
   suggestion request such as `{"address_text": "350 S 5"}` to
   `/api/v1/address-suggestions`. `requires_location_check: true` on a single-point
   address shows the copy answered it. Compare server timings before and after.
4. Choose that suggestion on `/find-my-legislator` and confirm the request carries
   `selected_address` and the result shows the expected districts.

Run the Address copy control workflow with `enabled=false` and the reviewed live
release commit to stop copy reads through a confirmed redeployment. The live service
answers again with no data change. The copy never holds reader input.

### Answer generation and error reporting

`OPENAI_API_KEY` powers live Ask question sorting and search embeddings. It also
writes answers unless `OPENAI_RAG_CHAT_MODEL` names an Anthropic model; that choice
also needs `ANTHROPIC_API_KEY`. These calls spend money for each reader question.
[What runs, when, and what it costs](jobs-and-scripts.md) separates those live
costs from scheduled jobs and batch work.

To enable error alerts, add:

```bash
SENTRY_DSN=https://public-key@o0.ingest.sentry.io/project-id
```

`SENTRY_DSN` is the private Railway setting that turns error alerts on. It is safe to
omit locally. The value identifies the Sentry project but does not grant access to read
its events. Sentry receives only deliberately sent failures; request bodies, reader
questions and messages, account details, log lines, performance traces, and local
variables stay off. The complete setup, one-event proof, incident steps, and shutoff are
in [`docs/operations/error-monitoring.md`](error-monitoring.md).

Contact email is optional and safely off without its live switch and Resend key.
[How Contact us works](../product-onboarding/contact-us-guide.md) explains the
supported email settings, delivery checks, limits, and privacy rules. The intended
production name list stays in
[`repo-and-service-settings.md` § Railway environment variables](repo-and-service-settings.md#railway-environment-variables).

The build installs dependencies with:

```bash
uv sync --frozen
```

TV copy preparation also needs the system program `pdftoppm`. The repository-root
`railpack.json` installs `poppler-utils` in the Railway runtime;
`Dockerfile.backend` installs it for container builds. The Python dependencies
include Pillow, and `alethical/assets/fonts/LibreFranklin-Bold.ttf` supplies the
font for burned-in “Name withheld” labels, with its license alongside it.
Preparation uses the configured private raw-file store for originals and generated
artifacts. A missing renderer or failed render rejects preparation; it must never
serve an original as a substitute. Release checks must exercise a prepared PNG
through the authenticated review route, approved PNG delivery, and withdrawal
revocation using synthetic records. Preparation and approval of real source files
remain separate administrator actions. See
[tv-ad-records-guide.md](../product-onboarding/tv-ad-records-guide.md).

The service start command starts Uvicorn:

```bash
uv run uvicorn alethical.api.main:create_app --factory --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*'
```

## Frontend on Vercel

Create the Vercel project from the repository root so the root `pnpm-lock.yaml` is available. The repo-root `vercel.json` configures:

- Ignored build command: stop documentation-only and backend-only builds; build
  when `api/`, `apps/frontend/`, `patches/`, the root package files, or `vercel.json` changes
- Install command: `pnpm install --frozen-lockfile`
- Build command: `pnpm --dir apps/frontend run build`
- Output directory: `apps/frontend/dist`
- browser safety headers on every response: outside programs, frames, plug-ins,
  cameras, microphones, payment access, and unreviewed network connections are
  blocked; current-location access stays available for **Find My Legislator**

Google Search Console uses Vercel's team OIDC issuer. Google Cloud trusts only
`owner:<Vercel team>:project:alethical-web:environment:production`. The dedicated service
account has no Google Cloud project role. It has only Workload Identity User for that exact
Vercel identity and Restricted access to the `sc-domain:alethical.com` Search Console
property. Do not create a JSON key or enable Google Workspace domain-wide delegation.

### Frontend browser boundaries

The `Content-Security-Policy` in `vercel.json` starts with everything blocked and
opens only the connections the shipped website uses:

- Alethical's own files (the 3 typefaces included, served from `/fonts`) and API at
  `api.alethical.com`
- Supabase sign-in at `naakzorbkqqgbsreulqi.supabase.co`
- Cloudflare's page-speed program at `static.cloudflareinsights.com` and its measurement
  receiver at `cloudflareinsights.com`
- HTTPS images, which covers official legislator photos and OpenStreetMap tiles
- inline styles, because React Native Web creates them while rendering
- privacy-enhanced YouTube frames at `www.youtube-nocookie.com`, plus the official
  `www.youtube.com/iframe_api` and `www.youtube.com/s/player/` program paths for
  optional debate timestamp controls. These permissions apply across navigation;
  a video loads only when the article supplies an accepted recording.

Inline programs are not broadly allowed. The release-recovery program and the 2
email-link safety programs are allowed only by a fingerprint of their exact text.
Changing even 1 character changes that fingerprint. The focused frontend test reports
the new fingerprint, and the production build checks the program that actually ships:

```bash
pnpm --dir apps/frontend exec vitest run src/lib/__tests__/webSecurityHeaders.test.ts
pnpm --dir apps/frontend run build
```

Review the changed program before replacing its fingerprint in `vercel.json`. Never
add `unsafe-inline` or `unsafe-eval` to `script-src`; either would let an injected
program read the saved Supabase sign-in session and send it away.

The page function, missing-page responses, search tags, `robots.txt`, and sitemap are
owned by [How sharing works](../product-onboarding/sharing-guide.md) and
[What each page tells search engines and link previews](../architecture/page-metadata-for-search-and-sharing-decisions.md).

The complete intended Vercel variable-name and release-target list lives in
[`repo-and-service-settings.md` § Vercel environment variables](repo-and-service-settings.md#vercel-environment-variables).
Keep values only in Vercel, never in this repository.

`EXPO_PUBLIC_AUTH_RESEND_WAIT_SECONDS` must equal Supabase Auth's real account-code cooldown.
It controls the visible wait before another code request. Read the project setting before
changing it; the number shown in a design file is not a product setting.

Keep `EXPO_PUBLIC_EMAIL_PASSWORD_SIGN_IN_ENABLED=false` in a new environment until Supabase custom
SMTP is connected to Resend and account codes for new and confirmed throwaway addresses have both
arrived. Change it to `true` only in the same release that passes those checks. Google remains
available in either state.

Set `EXPO_PUBLIC_API_URL` for both Production and Preview. Without the Preview value, the server's
first-response text still works but the loaded preview app cannot read any record and replaces that
text with an error. The Supabase values are required in Production; add them to Preview only when a
preview needs sign-in or account testing.

After Vercel assigns the production domain, update Railway's `ALETHICAL_CORS_ORIGINS` with that exact Vercel origin and redeploy the backend.

### What a web release ships

The production web export names 1 `index-*.js` file in its HTML, containing the
startup program and Expo runtime. The app fetches the screen files it needs for the
requested address (`apps/frontend/src/navigation/screenChunks.ts`). Shared code that
is not needed at startup travels with those screens, so a campaign-money reader
does not fetch the bill screen, chat screens, address lookup or traffic dashboard.

This uses a pinned `@expo/metro-config@57.0.7` patch, enabled in
`apps/frontend/metro.config.js` only for production web client exports. Each later
chunk keeps its required synchronous dependencies; Expo's existing runtime keeps
shared modules as 1 live instance. Native, development and server builds retain
the upstream behavior. The patch must be reviewed when Expo changes. The hosted
measurement and repeated-download tradeoff are in
[page-load-performance-decisions.md](page-load-performance-decisions.md).

The 2 sign-in surfaces are fetched the same way, by the app rather than by the page: the
dialog after the app can draw, because it is rendered on every page, and the email-link
page only at `/confirm` and `/reset`. Neither is something a reader waits on before a list
can appear (`apps/frontend/src/lib/loadOnDemand.tsx`).

`apps/frontend/index.ts` fetches that address's screen file **before** React draws for the
first time. React empties the app's mount point on that first draw and the server's
readable text sits inside it (`apps/frontend/src/lib/pageSnapshot.ts`), so drawing earlier
would replace real words with an empty box for as long as the screen file takes. A screen
file that fails or takes more than 4 seconds lets the app start anyway.

The build refuses a release that breaks any of 3 rules: exactly 1 file may be named
`index-*.js` (`scripts/optimize-release-program.mjs`, `scripts/check-release-assets.mjs`),
no file at all may carry the full icon registry (`scripts/check-icon-bundle.mjs`), and the
program files named by the HTML must together stay under the production-derived
byte limit (`scripts/check-first-load-budget.mjs`). The check counts those files
regardless of their number; it does not count later screen downloads. The limit
is 296,022 bytes, from the 295,283 Brotli bytes the hosted production build of
18 September 2026 serves plus 739 bytes of headroom. A smaller local export alone
cannot lower that limit.

### Frontend first-load recovery

The successful path stays direct: a browser public read makes 1 request with no retry delay, and
the release page does no recovery work unless its main program file fails to load.

- Browser public GET requests have a 5-second limit per attempt and get at most 2 attempts total.
  Only a network failure, timeout, or `5xx` server response gets the second attempt. A
  `4xx` response, including an honest missing record, is final and keeps its normal page
  behavior. For HTTP 503, the browser honors `Retry-After` up to 1 second before its
  second attempt. A longer requested wait returns the failure without retrying early.
  Cancellation stops the wait as well as an active request. Successful reads incur no
  delay.
- Server-generated committee first responses use the separate bounded recovery in
  [page-metadata-for-search-and-sharing-decisions.md](../architecture/page-metadata-for-search-and-sharing-decisions.md):
  at most 2 overlapping required-finance reads within 1 total 5-second deadline.
- Restoring a saved sign-in has a 5-second limit. The public home renders while that check
  runs, and every success, service error, rejected request, or timeout ends the loading
  state.
- An unexpected render failure anywhere below the app root shows a recovery page with a
  reload button.
- The static HTML listens only for a failed same-origin release file matching
  `/_expo/static/js/web/*.js`. It reloads at most once per browser session. If
  browser-session storage cannot prove that guard, it does not reload. Missing API
  records, other assets, cross-origin scripts, and ordinary program errors never trigger
  this rule.
- Vercel serves existing scripts before [rewrites](https://vercel.com/docs/project-configuration/vercel-json#rewrites).
  Only a missing release script goes to `api/missing-release.ts` for a 404 with
  `Cache-Control: no-store`. Check a missing filename and a real release file after
  deployment. The real file must still allow a year of browser caching.
- For a missing opening or first screen file, a browser can reuse a previously cached
  404 even after reloading. Before the single reload, wait half a second and
  fetch that file once from the same origin, bypassing the cached response.
  Allow up to 3 seconds for this attempt. Never execute the fetched text.
  Reload even if the file is gone so the new HTML can name its replacement.
  Skip recovery once a working screen has drawn.
- On the public Bills and Legislators lists, a failed entry script after the
  one retry (or with session storage blocked) offers the existing Reload page
  action. Keep any list already in the HTML and preserve the address. A manual
  retry does not reset the automatic limit. Test with
  `pnpm exec playwright test e2e/release-startup.spec.ts` in `apps/frontend`.
- The app also handles a failed first screen download in
  `apps/frontend/src/lib/releaseReload.ts`. A script error can reach both handlers.
  They share the same browser-session key so a tab cannot reload twice. Once
  a screen works, a failed later download never reloads it or discards input.

The missing-file rule belongs in the static HTML because the app cannot recover from a
file that failed before the app started, and in `releaseReload.ts` for the files the app
fetches itself. Together they cover every release file a reader can be left asking for:
a deployment replaces all of them, and a tab left open across one still holds the old
page. That is the failure [#1110](https://github.com/alethical-org/alethical/issues/1110)
recorded, and it is what these 2 reloads exist for. No service worker is involved; the
retired one is removed on start (`apps/frontend/src/lib/serviceWorkerCleanup.ts`).

## Alethical.AI

Alethical.AI's web app is the `alethical-ai` Vercel project in the `alethical`
team, built from `apps/alethical-ai` with that folder's `vercel.json`. Its primary address is
`https://alethical.ai`. Porkbun is its registrar and DNS provider. The root uses the 2 addresses
recommended by Vercel, and `www` uses the project's Vercel `CNAME`. Vercel permanently
redirects `www.alethical.ai`, `alethicalfinance.com`, `www.alethicalfinance.com` and
`finance.alethical.com` directly to the primary address, keeping the page path and query.
Keep the redirect domains’ DNS records at Porkbun and the DNS-only `finance` record in
alethical.com's Cloudflare zone so old links keep working. Vercel also answers at
`https://alethical-finance.vercel.app`.
The 6 build settings are public values: `VITE_SUPABASE_URL`,
`VITE_SUPABASE_PUBLISHABLE_KEY`, `VITE_API_BASE_URL` (`https://api.alethical.com`),
`VITE_GOOGLE_SIGN_IN`, `VITE_EMAIL_SIGN_IN`, and `VITE_FINANCE_SCREENS`.
Email and Google sign-in use the shared Supabase project. Turn on `VITE_EMAIL_SIGN_IN` for email/password, signup, and recovery, and `VITE_GOOGLE_SIGN_IN` for Google. With `VITE_FINANCE_SCREENS=on`, eligible accounts open the requested research page. The landing page and sign-in also work when the research screens are off.

The project's Root Directory setting is `apps/alethical-ai`, so Vercel builds that folder with
its own `vercel.json`, which installs from the repository root. The project is connected to
`alethical-org/alethical` with production branch `main`, so every merge to `main` that changes
`apps/alethical-ai` or the shared code its `ignoreCommand` lists goes live on its own; other
merges skip the build. The merge queue's temporary `gh-readonly-queue/**` branches never build
(`git.deploymentEnabled` in that `vercel.json`): they hold the commit `main` receives moments
later. Linking a project to GitHub needs a GitHub login connection on the Vercel account doing
the linking. To release again by hand (a retry or a redeploy of the same commit), use the
repository root of a clean checkout of `main`, linked with
`vercel link --project alethical-ai --scope alethical`, and let Vercel build it:

```bash
vercel deploy --prod --scope alethical
```

Never deploy a local build (`vercel build` then `vercel deploy --prebuilt`). The production
build settings are stored encrypted, so `vercel pull` brings placeholders instead of their
values; a local build then carries a placeholder Supabase address, and the page stops with
"Invalid supabaseUrl" and renders blank. Only Vercel's own build reads the real values.
`vercel link` also adds `.env*` to `.gitignore`; revert that line before committing.

Any site's browser may read the landing page's counts, so they need no API setting;
signed-in requests need `https://alethical.ai` in `ALETHICAL_CORS_ORIGINS` (step 1
below).
Then confirm
`https://alethical.ai/` shows the landing page with its counts, `/sign-in` shows
"Sign in", built pages such as `/money` and `/media-buys` send a
signed-out visitor to sign-in and load their held records for an allowed signed-in account,
and every answer carries `X-Robots-Tag: noindex, nofollow`. Roll back with `vercel rollback --scope
alethical` or by deploying the previous `main` commit the same way.

Before anyone can sign in at that address:

1. `https://alethical.ai` is in the API's `ALETHICAL_CORS_ORIGINS`.
2. `https://alethical.ai/**` is added to Supabase's return addresses, by a
   person in Supabase's dashboard, and recorded in
   [repo-and-service-settings.md § Supabase sign-in](repo-and-service-settings.md#supabase-sign-in).
3. `VITE_GOOGLE_SIGN_IN` is set to `on` and the app deployed again.

Account creation and password recovery use the existing shared Supabase sender and templates. Test with an authorized mailbox through the branded .ai form. The retired investor code and its sessions cannot open a research page. Verify a named editor and an ordinary reader separately, including their access to private originals and their own saved work. [Alethical.AI access](../architecture/alethical-ai-architecture.md#3-access) owns the permission rules.

The former address remains in the API and Supabase settings so it can serve the app
again if the redirect needs to be rolled back. Remove the redirect in Vercel before
using the former address to sign in.

## Supabase sign-in callbacks

The complete intended site and redirect address list lives in
[`repo-and-service-settings.md` § Supabase sign-in](repo-and-service-settings.md#supabase-sign-in).

Add a preview address only while testing sign-in on that preview. Do not allow every
Vercel preview by wildcard. [Repo and service settings](repo-and-service-settings.md)
owns the current provider, email, password, and confirmation settings.

## Release and recovery

- A failed web release says so by itself. When the website's production release
  fails, `.github/workflows/production-release-failed.yml` opens 1 issue naming the
  commit and linking the build log, comments on that same issue rather than opening
  another while it keeps failing, and closes it when a release next succeeds. So the
  first question when a merge is not live is whether that issue is open, not whether
  anybody noticed. It exists because 4 merges once sat unshipped for 50 minutes with
  every check green and nothing anywhere saying so
  ([issue 2052](https://github.com/alethical-org/alethical/issues/2052)). It watches
  only the `Production` environment, so a failed preview, which ships to nobody,
  opens nothing.
- A merged website change that stays behind is reported too.
  `.github/workflows/production-release-missing.yml` reads which
  commit the live page says built it and compares that with `main`. It opens 1
  issue when a website input file has continuously differed from the served
  release for 10 minutes since reaching `main`, comments on that same issue rather
  than opening another, and
  closes it once readers are up to date. A merge that changes no website path
  correctly needs no release and it says nothing. It exists because a merged website change once sat
  unbuilt for 29 minutes with every check green, no build failure anywhere, and
  the failed-release watch above reporting `skipped`
  ([issue 2075](https://github.com/alethical-org/alethical/issues/2075)).
- Both watches go red as well as opening their issue, and the issue is still the
  alarm. Judge whether a release reached readers by the board, never by the colour
  of a workflow run: on 18 Sep 2026 both watches worked, opening
  [issue 2287](https://github.com/alethical-org/alethical/issues/2287) at 17:26:49
  and [issue 2288](https://github.com/alethical-org/alethical/issues/2288) at
  17:28:40 and commenting until readers caught up, while every one of their runs
  finished green, because writing the issue was their success. A later reading of
  the Actions tab took those green ticks for silence and filed
  [issue 2291](https://github.com/alethical-org/alethical/issues/2291) saying
  neither had fired. The red run only stops the Actions tab from reporting the
  opposite of what happened.
- **The API sometimes does not rebuild at all, and it is the one failure with no
  red mark anywhere.** Railway redeploys `alethical-api` on every push to `main`,
  normally starting within 2 seconds, and between 8 Aug 17:53Z and 22 Sep 22:00Z
  2026 it did so for 697 of 701 pushes. The other 4 produced no deployment
  record, no failed build and no alert: a merged change simply did not exist for
  readers until a later push carried it in, 21 to 156 minutes afterwards. So a
  green merge is not evidence the API shipped, and neither is a quiet Actions
  tab.
- **So ask the API which commit it is running, in 1 command:**
  `curl -s https://api.alethical.com/version`. Every release carries its own
  commit (`alethical/release.py`), which is the fastest honest answer to "is my
  merge live" and the same reading the watch below uses. A `null` commit or a
  missing route means the API cannot say, which is itself a fault on a deployed
  release.
- A merge that never reaches the API says so.
  `.github/workflows/api-release-missing.yml` reads that commit after every push
  to `main` and compares it with what `main` holds. It opens 1 issue when a
  file the API is built from has continuously differed from the served release
  for 15 minutes since reaching `main`, comments on that same issue rather than opening
  another, and closes it once the API is up to date. A merge that changes only
  the website or documents correctly needs no API release and it says nothing:
  3 of the 4 missed pushes above were exactly that, so a watch comparing against
  `main`'s tip would have cried wolf 3 times before the one that mattered
  arrived. The 15 minutes come from 246 measured releases, which reach a running
  API in 56 to 296 seconds.
- Both missing-release checks start their grace from the oldest continuously
  differing input-file interval on main's first-parent history. Compare
  the served and current input states first: an edit fully undone before release
  needs no build. For each differing file, keep only its changes since it last
  matched the served file. Fully restoring that file clears its old clock, so
  edits before that restoration cannot age a fresh edit afterward.
  An input that continuously differs retains its clock through later edits.
  This tracks file states, not inferred line-level or behavioral ownership.
  If a fresh edit keeps a file different while an older edit in that file is
  undone, its clock does not reset. Reports describe current input differences
  and list input-change history, not edits claimed to remain unreleased.
  GitHub's matching merged pull
  request supplies its `merged_at` on `main`; a direct-push head without a matching
  merged pull request uses the earliest matching main push run's `created_at`,
  a conservative upper bound on arrival. Never use a commit's preparation time
  or a runner's start time. Queue batches retain each merged change's arrival
  even when GitHub created a push run only for the batch's head. Later pushes
  cannot reset an older continuously differing file's clock. Each attempt reads current `main`
  without replacing the checked-out checker. Missing, malformed, future or
  incomplete arrival evidence produces no verdict; the workflow retries and
  finishes red if its attempt limit expires, rather than inventing a delay or
  passing an unproven release. Branch self-tests apply no grace and claim no
  arrival time. The served commit establishes the live input state, not whether
  a deployment started or failed.
- **Whether an API release that started actually finished is not readable from
  GitHub.** Across those same 45 days, 23 more deployments went in progress and
  never recorded a success in GitHub's copy of Railway's record, while none ever
  recorded a failure. Railway's own dashboard is where that is answerable. This
  is why the watch asks the running API rather than reading a deployment's
  outcome: 1 request answers it whatever the deployment did.
- The hand-run repair leaves no trace in GitHub's deployments list or commit
  statuses. `.github/workflows/vercel-deploy.yml` uploads a source archive instead
  of being driven by Vercel's Git connection, so after a repair GitHub still shows
  no production deployment for that commit and no `Vercel` status on it, while
  readers have the release. Judge a repair by the live page, never by GitHub's
  deployments list. On 18 Sep 2026 Vercel started no build at all for the push of
  `1f577dfa` to `main`: its own deployment list goes from the queue branch's
  preview at 18:26 straight to the hand-run production deploy at 19:29:27, with no
  "canceled by ignored build step" record in between, which a skip would have
  written.
- Ask the live page which commit it is, in 1 command:
  `curl -sL https://www.alethical.com/ | grep alethical-release-commit`. Every
  deploying build writes that commit into the page
  (`apps/frontend/scripts/stamp-release-commit.mjs`), which is the fastest honest
  answer to "is my merge live" and the same reading the watch above uses.
- The merge queue can advance `main` by several commits in 1 push, and Vercel
  builds the push's head only. The deploy decision therefore compares that head
  against **the last commit that actually released**, which Vercel names
  `VERCEL_GIT_PREVIOUS_SHA`, rather than against the head's own parent
  (`scripts/vercel-ignore-build.sh`, called from `vercel.json`'s `ignoreCommand`).
  It builds whenever that commit is missing or the build's clone does not hold it,
  because a comparison it cannot make must never skip a release. A merge that
  changes no website path still skips. The fault it removes fires whenever a push's
  head touches none of those paths, whatever kind of file it is: measured on 8 Sep
  2026 with a head of notes (`c8ad2698`) and again with a head of scripts, tests
  and documents (`505b9909`). Comparing against the head's own parent is what left a
  website change unbuilt on 8 Sep 2026
  ([issue 2093](https://github.com/alethical-org/alethical/issues/2093)), and the
  [Bounded website release recovery](website-release-recovery.md) supplies 1 guarded
  automatic repair attempt; the hand-run `vercel-deploy.yml` job remains available
  for an operator's diagnosed repair.
- Judge what readers are getting by the `Production` environment's own newest
  deployment state. The `Vercel` commit status does not say which environment ran,
  and the separate `alethical / production` environment is the API rather than the
  website: reading those 2 as one is how the 8 Sep 2026 incident was first mistaken
  for already recovered.
- Normal release: merge to `main`. Vercel and Railway each release through their own
  Git connection. Railway runs database migrations before replacing the API.
- Missed Vercel release: [bounded website release recovery](website-release-recovery.md)
  tries 1 repair when its trusted alarm, current tests and provider evidence permit
  it. It preserves deliberate rollback and promotion holds. If it stops, diagnose
  the saved evidence before an operator promotes or redeploys the reviewed commit.
  The hand-run `vercel-deploy.yml` job remains a separate operator path.
- Missed Railway release: in Railway, choose **Deploy Latest Commit** for service
  `alethical-api` in `production`. If GitHub Actions is healthy, the hand-run
  `railway-deploy.yml` job is the second path.
- Full-stack recovery: wait for `https://api.alethical.com/readyz` to answer
  `{"status":"ready"}` before releasing a web change that needs the new API.
- Never upload an arbitrary laptop folder. Every recovery path above selects code that
  is already on `main` and keeps the provider's release history readable.

## Final checks

[Reader completion checks](reader-completion-checks.md) supplies saved public
browser actions and intended-release evidence after main pushes. These scoped
checks supplement the changed feature's checks and independent reader review.

```bash
curl -fsS https://api.alethical.com/readyz
curl -s https://api.alethical.com/version
curl -fsS -o /dev/null -w '%{http_code}\n' https://www.alethical.com/
```

The second command says which commit the API is running. Compare it with
`git rev-parse origin/main`: a merge is only live when they match, or when
nothing between them changes a path the API is built from.

Then open 1 bill page, sign in when sign-in changed, and run the narrow ingestion dry
run when ingestion changed. A `200` response proves the services answer; it does not
prove a changed user path works.

**A `403` from that second command is not evidence the website is down.** Vercel's bot
protection answers repeated command-line requests to the website with `403` and a
challenge page, whatever user agent they carry, and it lifts again after a pause: it
started doing so on 8 Sep 2026 at about 03:40 UTC after a session polled the address,
and the same command returned `200` on 3 consecutive attempts later that day. A real
browser loads normally throughout. So when that command fails, open the address in a
browser before calling it an outage, and never build a check on it: that is why the
failed-release watch above compares deployment state instead of fetching the site.

## Related releases

Desktop and phone browsers are the supported clients. Native iOS and Android
publishing is paused; [native restart notes](ios-release.md) retain the recovery
point and acceptance requirements for explicitly approved future work.

## Preserve Site metrics history during rollback

Rolling back application code must keep the accumulated Site metrics history. Leave
`site_metric_receipt`, `site_metric_coverage`, and `site_metric_hourly_count` in place.
Do not run the destructive downgrade in
[`0052_site_metric_history.py`](../../alethical/alembic/versions/0052_site_metric_history.py):
it drops those tables and deletes `money_search_with_results` events from
`site_metric_event`. Use a compatible application release or a forward repair; an
application rollback is not permission to discard measurement history.

## Keep map-image requests compatible with OpenStreetMap

When `/find-my-legislator` uses `tile.openstreetmap.org`, follow the
[OpenStreetMap tile usage policy](https://operations.osmfoundation.org/policies/tiles/).
Keep the browser's normal identification and caching. Do not add default
`Cache-Control: no-cache` or `Pragma: no-cache` headers. Do not enable bulk map-image
downloads, unseen-area prefetch, or offline downloads from that service.

After changing deployment headers or the map-image provider, inspect an ordinary
browser request from `/find-my-legislator`: the request must carry a valid `Referer`
header and the browser's normal `User-Agent`. A `Referrer-Policy` header or HTML
setting must not suppress the referrer for these requests. Check this on the public
map route, not a private administrator page, whose privacy headers serve a different
purpose. Preserve visible source attribution and the provider's cache headers.

The map provider is configurable through `EXPO_PUBLIC_OPENSTREETMAP_TILE_URL`, with
`EXPO_PUBLIC_MAP_TILE_URL` as the supported fallback setting. Check a replacement
provider's own usage terms before switching.
