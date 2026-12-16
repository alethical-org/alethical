# Backend stack

<!-- describes: pyproject.toml, Dockerfile.backend, docker-compose.yml, railway.json, oban.toml, alethical/api/main.py, alethical/api/finance_access.py, alethical/api/routers/finance.py, alethical/api/services/finance_access.py, alethical/db/session.py, alethical/api/rate_limit.py, railpack.json, alethical/pipeline/tv_ad_redaction.py, alethical/assets/fonts/* -->

**Net:** The backend is one Python web service that answers requests, one Postgres database
that stores structured records, private object stores for files, and a set of jobs that pull the Minnesota legislative record in.
The web service is FastAPI on Uvicorn, hosted on Railway. The database is Postgres with the
`pgvector` add-on, hosted by Supabase in production and in a container locally. Supabase also
handles sign-in. Routine source jobs run on GitHub with saved deadlines and ownership in Postgres.
The existing API can wake due jobs; it does not download records. The Postgres-backed
queue (`oban`) remains available for deliberately queued work.
Outside services are Anthropic and OpenAI for AI text and search, Resend for outbound
email, and Sentry for alerts when the server fails. Sentry starts on its free plan.

This is the map. Every part has a deeper doc, listed in
[Where each part is documented](#where-each-part-is-documented) at the bottom; read this page
first and follow the link for the part you need.

## The parts at a glance

| Job | What we use | Where it is set |
| --- | --- | --- |
| Language | Python 3.12 | `pyproject.toml` (`requires-python`) |
| Installing packages | `uv`, with exact versions frozen in a lock file | `pyproject.toml`, `uv.lock` |
| Answering web requests | FastAPI, run by the Uvicorn server | `alethical/api/main.py` |
| Checking request and response shapes | Pydantic | `alethical/api/schemas.py` |
| Talking to the database | SQLAlchemy | `alethical/db/models.py`, `alethical/db/session.py` |
| Changing database structure safely | Alembic | `alethical/alembic/versions/` |
| Storing data | Postgres 17 with the `pgvector` add-on | `docker-compose.yml` (local), Supabase (production) |
| Keeping the exact files we downloaded | Supabase Storage, reached over the S3 protocol (`boto3`) | `alethical/pipeline/raw_file_store.py` |
| Accepting private political mail | Pillow and `pillow-heif` validate originals; dedicated private Supabase/R2 buckets hold matching bytes | `alethical/api/services/mail_upload.py`; [political mail guide](../operations/political-mail-upload.md) |
| Reading a committee's filed money report | `pypdf`, pure Python with no system libraries behind it | `alethical/pipeline/campaign_finance_report_documents.py` |
| Preparing permanently redacted TV pages | Poppler (`pdftoppm`), Pillow and bundled Libre Franklin; PNG pages and an image-only PDF go to private source-file storage | `alethical/pipeline/tv_ad_redaction.py`, `railpack.json`, `Dockerfile.backend` |
| Preparing the manual ZIP-to-state reference | `openpyxl` reads the official HUD workbook; web requests use the prepared JSON | `scripts/build_zip_state_reference.py`, `alethical/api/services/zip_state_reference.py` |
| Sign-in | Supabase Auth | `alethical/api/auth.py`, `alethical/api/services/auth.py` |
| Background jobs | `oban`, a queue that lives in Postgres | `oban.toml`, `alethical/pipeline/oban.py` |
| Writing bill summaries | Anthropic (Claude) | `alethical/pipeline/anthropic_enrichment.py` |
| Making bill text searchable by meaning | OpenAI embeddings | `alethical/pipeline/rag_ingest.py` |
| Sending email | Resend | `alethical/api/services/contact.py`, `alethical/api/services/comment_email.py` |
| Alerting on server failures | Sentry, with no request or reader data | `alethical/monitoring.py` |
| Hosting | Railway, one service | `railway.json` |
| Releasing | Railway and Vercel Git connections, with hand-run GitHub backups | `railway.json`, `vercel.json`, `.github/workflows/` |
| Tests | pytest | `alethical/tests/` |

## 1. Language and packages

Python, version 3.12 or newer. Packages are installed by `uv`, a fast replacement for `pip`.
Two files control this: `pyproject.toml` lists what we need and the oldest version of each we
accept, and `uv.lock` pins the exact version every machine installs, so a laptop, the test
runner, and production all get the same code.

Some entries in `pyproject.toml` carry a comment explaining why they are listed by name. The
pattern behind those: a package we import directly must be declared directly, even when it
already arrives as a side effect of something else needing it. Otherwise a release of that
other package can drop it and break us with no visible change on our side.

## 2. The web service

FastAPI builds the API. Uvicorn is the program that actually listens for requests and hands
them to FastAPI. One Uvicorn process runs per container.

- The app is assembled in one function (`create_app` in `alethical/api/main.py`), which the
  start command calls. This is what lets tests build a fresh app instead of importing a
  half-configured one.
- The public address suggestion copy is off by default. When switched on, the app's
  startup starts 1 background refresher per process; every process on a machine reads 1
  shared copy, and only the holder of the folder lock downloads and builds a
  replacement. Startup never waits for the copy, and shutdown leaves it for the other
  processes. See
  [deployment.md § Address suggestion copy activation](../operations/deployment.md#address-suggestion-copy-activation).
- Public and signed-in routes sit under `/api/v1`. Operations routes we use ourselves sit
  under `/internal/v1`. The version number is in the address so a future change can ship
  beside the old one instead of breaking every client at once.
- Route files group related work: open data (`public.py`), question answering (`ask.py`),
  signed-in features (`me.py`), the contact form (`contact.py`), and our own operations
  checks (`internal.py`). Alethical.AI routes group private research and checking work;
  [Alethical.AI architecture](alethical-ai-architecture.md) maps their access and data rules.
- Which websites may call the API is set by an environment variable
  (`ALETHICAL_CORS_ORIGINS`), not hard-coded, so a new frontend address is a setting change.
- Errors come back in one consistent shape (`alethical/api/problems.py`) rather than
  whatever each route happened to raise.
- Requests are capped per minute on the routes that cost money or hit outside services:
  question answering, address lookup, address suggestions, and the contact form. **The count
  is kept in the memory of a single process**, so with several processes or replicas the real
  ceiling is that number multiplied by how many are running. That is on purpose as a first
  step against runaway clients, and it is not a security boundary. A shared counter is the
  follow-up (`alethical/api/rate_limit.py`). The private mail demo adds this same
  per-process throttle plus hard byte, attempt and session limits locked in
  Postgres across replicas; it admits one image decode/storage operation per process.

The mail demo starts a private session from the plain URL without account sign-in. Its private tables keep credentials as digests, submission metadata,
reaction, optional message and original-file references. Copies are accepted only
after Supabase and R2 read-back hashes agree. A separate, disabled-by-default local
Tesseract worker reads saved originals into a private analysis table; row locks and
fenced leases coordinate replicas. [Analysis operations](../operations/political-mail-analysis.md)
owns its release status and bounds; [the mail guide](../operations/political-mail-upload.md) owns activation and limits.

## 3. The database

Postgres, with the `pgvector` add-on so bill text can be searched by meaning and not just by
matching words. Search vectors are 1,536 numbers long, which is what the OpenAI embedding
model we use produces (`VECTOR_DIMENSIONS` in `alethical/pipeline/rag_ingest.py`).

- **Locally** it runs in a container on port 54329, from the `pgvector/pgvector:pg17` image
  (`docker-compose.yml`).
- **In production** it is Supabase's hosted Postgres. The backend reaches it through
  Supabase's connection pooler, which shares a small number of real database connections
  between many callers.
- That pooler has a trap worth knowing: it reuses connections underneath us, so Postgres's
  normal habit of remembering a prepared query by name breaks under load. Every connection we
  open therefore turns that habit off (`NO_PREPARED_STATEMENTS` in `alethical/db/session.py`).
  Skipping it produces a confusing duplicate-name error that only appears in production.
- Which database a command talks to is chosen by one setting
  (`ALETHICAL_DATABASE_TARGET`, `local` or `production`), and there is a guard that stops
  tests writing to production (`alethical/tests/local_database_guard.py`).
- Structure changes go through Alembic. Railway applies them before it starts the new API,
  and refuses the release if the migration fails (`railway.json`).

## 4. Sign-in

Supabase Auth holds accounts and passwords. We never store a password.

The frontend signs the reader in with Supabase directly and gets a token. Every request to a
signed-in route carries that token, and the backend asks Supabase whether it is real before
trusting it (`alethical/api/auth.py`, `alethical/api/services/auth.py`). An address only
counts as the reader's identity once Supabase says it was confirmed, which is what stops one
person claiming another person's account by typing their address.

Alethical.AI checks each signed-in account's current status. All eligible accounts can use their own workspace. Shared record edits and private originals require a separate grant. [Alethical.AI architecture and access decisions](alethical-ai-architecture.md#3-access) owns these permissions and [How sign-in works](../product-onboarding/sign-in-guide.md#alethicalai-sign-in) describes the account flows.

## 5. Background jobs

The record-fetching work runs as queued jobs, not inside a web request, because a single bill
fetch can take minutes.

- The queue lives in Postgres itself (the `oban` package), so there is no separate queue
  server to run or pay for.
- Lanes are named per kind of work, each with its own limit on how many run at once: bills 8
  at a time, everything else 1 at a time (`oban.toml`). Bill fetching is the slow part, so it
  gets the width; the rest is kept single-file to stay polite to the state's websites.
- The job types are one per source: bills, roll-call votes, committee memberships, the
  legislator roster, the search index, and the AI summary batches
  (`alethical/pipeline/oban_workers.py`).
- Routine source collection uses `source-record-refresh.yml`, an hourly due-work
  check plus a restricted optional wakeup from the existing Railway API. GitHub
  performs collection; the API only requests a fixed workflow on `main`.
- Saved deadlines, source lanes, expiring claims and bounded commands prevent
  overlapping work. Bill passes retain their inventory and progress across runs.
  Shared per-source request slots pace legislative reads across processes.
- The source-specific clocks cover bills, votes, roster, lobbying, campaign money,
  filing dates, notices, statements and refunds. Reference-source checks flag maps,
  ZIP data, candidates and unknown calendars for review rather than guessing values.
- Changed bill text and its search rows update together. Automatic AI summaries stay
  off, so a bill whose text changed, and every newly filed bill, is listed with its official
  description and "Summary unavailable" until a summary is written; it is never hidden
  ([#2761](https://github.com/alethical-org/alethical/issues/2761)). Review findings and failed reads never advance successful publication dates.
- [Independent public-record wakeups](../operations/source-refresh-dispatch.md)
  owns App scope, settings and activation. [What runs, when, and what it costs](../operations/jobs-and-scripts.md)
  owns the complete source inventory and intervals.

## 6. AI providers

Two, used for different jobs.

- **Anthropic (Claude)** writes the plain-language bill summaries and key points. The current
  default is Claude Sonnet 5, and the runner can go through either the paid API or the Claude
  Code command-line tool (`alethical/pipeline/anthropic_enrichment.py`).
- **OpenAI** turns bill text into the number lists that power meaning-based search
  (`text-embedding-3-small`). With no key set on a laptop, the code falls back to a fake
  vector made from the text's fingerprint so local work runs without spending anything, and
  labels those rows honestly as `deterministic-sha256` so they are never mistaken for real
  ones. Pointed at production, a missing key stops the run instead of quietly filling the
  search index with fakes (`alethical/pipeline/rag_ingest.py`).
- Older summary code still names OpenAI models as its default
  (`alethical/pipeline/ai_enrichment.py`, `alethical/pipeline/codex_enrichment.py`). The
  summaries actually in the database were produced with Claude. Which rail costs what is laid
  out in `docs/product-onboarding/ai-models-and-billing.md`.

## 7. Outbound email

Resend sends the contact-form messages (`alethical/api/services/contact.py`). Real sending
takes three settings agreeing: sending is switched on (`ALETHICAL_EMAIL_ENABLED`), the
transport is set to Resend rather than the printing-to-the-log default
(`ALETHICAL_EMAIL_TRANSPORT`), and a key is present (`RESEND_API_KEY`). The service logs at
startup which of those is missing, so a misconfigured key shows up in the log instead of as
silently lost mail. The free plan's daily and monthly caps are read back from Resend's own
response headers rather than assumed.

Alethical.AI's sign-in codes use the same transport and provider key, behind the
separate `ALETHICAL_FINANCE_SIGN_IN_CODE_ENABLED` switch. Resend's free plan allows 100
emails a day and 3,000 a month, shared by Contact us, comment alerts, alethical.com's
sign-in emails (Supabase sends them through Resend) and Alethical.AI's codes. Contact us sends
1 email per message, only to `ask@alethical.com`, and at most 40 a day across all writers
(`ALETHICAL_CONTACT_EMAILS_PER_DAY`, counted in process memory per UTC day). Alethical.AI takes at
most 40 a day, and so at most about 1,200 a month: codes at least 50 seconds apart, 5 an
hour and 10 a day per address, and 40 a day in total
([sign-in-guide.md § Alethical.AI sign-in](../product-onboarding/sign-in-guide.md#alethicalai-sign-in)).
Codes are sent by 2 threads of their own in the API process, never inside a request.

Comment alerts use the same transport and provider key, plus the separate
`ALETHICAL_COMMENT_EMAIL_ENABLED` switch. Each comment or edit saves its pending
deliveries in the same database transaction. The API process checks for saved work
every 10 seconds, outside request handling, with bounded sending and durable retry
records. Disabling delivery retains pending work and does not stop comments.
The worker starts with the API and stops with it; no separate service is required.
See [editorial-comments-guide.md](../product-onboarding/editorial-comments-guide.md#recovery-privacy-and-delivery).

## 8. Error alerts

Sentry groups and emails the failures a maintainer needs to act on: failed Minnesota
imports, Supabase sign-in service outages, Anthropic or OpenAI answer failures, and
unexpected API errors. Expected client mistakes such as a bad sign-in token stay quiet.

Alethical sends each failure itself. Sentry's automatic framework, log, request,
performance, and local-variable collection are all off. An event contains the error
class, code stack, release, environment, a route pattern such as
`/api/v1/bills/{bill_id}`, and a few public operating labels. It never contains a real
route value, request body, question, message, name, email address, account id, or log
line. Setup, verification, incident use, cost, and the buy-versus-build decision are in
[`docs/operations/error-monitoring.md`](../operations/error-monitoring.md).

## 9. Hosting and release

- One Railway service runs the API. It restarts on failure, up to 10 times, and Railway
  calls `/readyz` before switching traffic. That check requires the database schema the
  new code expects (`railway.json`).
- Readers reach the API through Cloudflare at `api.alethical.com`. With
  `ALETHICAL_EDGE_SECRET` set, the API refuses every request that skipped Cloudflare
  except health checks
  ([API CDN setup](../operations/api-cdn-setup.md#accepting-only-traffic-that-came-through-cloudflare)).
- The build runs `uv sync --frozen`, which installs exactly the locked versions and fails
  rather than quietly resolving something newer.
- Railway's Git connection watches `main`. Railway runs the migration inside that release
  before the new API starts. `railway-deploy.yml` remains a hand-run release fallback;
  `migrate.yml` remains a hand-run migration fallback and production drift check.
- The frontend deploys separately to Vercel, so a backend release and a frontend release are
  two independent events.

## 10. Tests

pytest tests under `alethical/tests/`. Two groups matter more than the rest:

- `test_api_contract.py` and `test_ask_scenarios.py` hold the product promises: an answer
  must cite a real source or refuse, and a signed-in chat must keep working
  (`.claude/rules/grounded-answers.md` rules 1 and 8).
- Each server test run starts its own temporary Postgres, after proving that the connection
  belongs to that run. Docker and its cached test image must be ready. The shared development
  database is not used. [CONTRIBUTING.md, manual server tests](../../CONTRIBUTING.md#manual-server-tests-use-a-temporary-postgres)
  owns setup and the safety checks.

## What the backend deliberately does not have

Named so nobody adds one by reflex, and so a real need is easy to spot:

- **No separate queue or cache server.** The job queue is Postgres tables. Rate limiting is
  in process memory. Both are deliberate for one small service; the moment we run more than
  one replica, the rate limit is the first thing that needs a shared store.
- **No separate always-on ingestion worker process.** See section 5 for why, and
  section 7 for the comment-mail work inside the API process.
- **No second database.** Search vectors, records, accounts, and the job queue all live in
  the same Postgres.

## Where each part is documented

| To understand | Read |
| --- | --- |
| The routes, what each returns, and which ones are designed but not built | [Backend API system design](backend-api-system-design.md) |
| The tables and how they relate | [Database schema system design](db-schema-system-design.md) |
| How official records become our records | [Ingestion layer 1](layer-1-source-ingestion-system-design.md) |
| How records become searchable text | [Ingestion layer 2](layer-2-rag-ingestion-system-design.md) |
| Running an ingest yourself, with the source URLs | [Data ingestion onboarding](../product-onboarding/data-ingestion-onboarding.md) |
| Which AI model does what, and what it costs | [AI models & billing](../product-onboarding/ai-models-and-billing.md) |
| What we buy versus build, and what would reverse each call | [AI platform position](ai-platform-position.md) |
| Deploying, and every environment variable each service needs | [Deployment](../operations/deployment.md) |
| Settings that control the project but are not in the repo | [Repo and service settings](../operations/repo-and-service-settings.md) |
| Cloudflare in front of the API, and email authentication records | [API CDN setup](../operations/api-cdn-setup.md) |
| Ways production and the code have disagreed before | [Production database schema drift](../operations/production-database-schema-drift.md) |
| Everything we store about a reader and for how long | [What we keep about readers](../product-onboarding/user-data-retention-policy.md) |
| Reconciling who currently holds office | [Canonical legislator membership](legislator-roster-canonical-membership-spec.md) |
