# Alethical Backend API System Design

<!-- describes: alethical/api/routers/*.py, alethical/api/problems.py, alethical/api/serializers.py, alethical/api/services/representative_lookup.py, alethical/api/services/contact.py, alethical/api/services/independent_spending.py, alethical/api/services/committee_finance.py, alethical/api/services/committee_stated_by_kind.py, alethical/api/services/committee_donor_states.py, alethical/api/services/committee_name_connections.py, alethical/api/services/zip_state_reference.py, scripts/build_zip_state_reference.py, alethical/api/services/legislator_finance.py, alethical/api/services/campaign_finance_payments.py, alethical/api/services/campaign_finance_register.py, alethical/api/services/campaign_finance_search.py, alethical/api/services/lobbying.py, alethical/api/auth.py, alethical/api/services/auth.py, alethical/api/services/tv_ads.py, alethical/api/services/tv_ad_review.py, alethical/api/tv_ad_schemas.py -->

Status: **design reference, not an inventory of what exists.** Much of this document is the
target shape rather than the shipped API, so every unbuilt endpoint is marked **NOT BUILT**
inline, and no route or parameter is called verified without a check against
`alethical/api/routers/` (the Aug 3 2026 audit against it corrected thirteen claims, among
them nine routes documented but never built and filter parameters the handlers silently
ignore).

**So read it this way:** a route or parameter with no NOT BUILT marker was verified present on
Aug 3 2026. Anything marked NOT BUILT is design intent with no code behind it — do not build a
client against it, and do not treat a "Status: pass" user story below as evidence it works.
When you add or change a route, update the entry here in the same PR (`.claude/rules/workflow.md`
rule 6); when you find drift, fix it rather than adding another hedge.

## Private Alethical.AI spelling suggestions

Signed-in Alethical.AI accounts can read `GET /api/v1/finance/similar-names` for exact
donor, payee and employer spellings, and
`GET /api/v1/finance/media-buys/agencies/{key}/similar-names` for held agency labels.
Both return separately named records, never an inferred identity or combined money.
The [Alethical.AI architecture](alethical-ai-architecture.md#similar-printed-names)
owns their matching, counts, paging versions, source evidence and failure contracts.

## Private Alethical.AI election comparisons

Verified accounts can read election research at `GET /api/v1/finance/elections`. Readers can open official vote tables. Restricted original filings and their raw data require an editor grant. `/elections/{election_key}/races` lists the published generation;
`/races/{race_id}` and `/races/{race_id}/precincts` return the exact contest and paged
precinct records. Result reads accept a pinned `snapshot_id` and refuse a changed
current generation. Election source bytes and bounded line windows live under
`/elections/{election_key}/sources/{source_hash}` and its `/lines` suffix.

`/elections/{election_key}/races/{race_id}/finance` combines independently available
report collections and outside-spending records through explicit account decisions.
Its `/candidates/{candidate_id}/outside-spending` suffix pages one candidate's
payments, with `spender_type`, `direction` and version checks. Election-wide outside
spending and paged records use `/elections/{election_key}/outside-spending` and its
`/records` suffix; original CSV access uses `/source` with the result snapshot,
money version and release ID pinned together.

Report PDFs and supporting raw bytes/line windows use
`/elections/{election_key}/finance/sources/{hash}` with `collection_id`; supporting
sources add `/raw` or `/lines`. Unknown scopes return 404, changed views 409, and
unavailable retained bytes 503. A failed or absent source never becomes zero money.
The [source operating contract](../operations/election-finance-comparison.md) owns
staging, explicit relationship decisions and separate publication pointers.

The same private boundary protects `/elections/{election_key}/analytics/funders`,
`/analytics/candidates` and `/analytics/records`. Their `/analytics/export` route
provides CSV or structured API output with the selected filters and exact source
versions. `/analytics/expenses` reports candidate expenses and public subsidy.
Its optional `view=payees` returns the initial payee list and that scope's snapshot
and version together (`view=candidates` is the default). Later pages still require
both pins. This does not relax the pins required by the `/payees` suffix.
Its `/payees`, `/payments` and `/export` suffixes retain the unadjusted baseline,
explicit payee exclusions, source amounts and filing periods. Subsequent pages,
drilldowns and exports require the first response's snapshot and version. A
changed source or account decision invalidates that version; missing evidence
does not become a zero or a confirmed relationship.

Federal and local records use `/elections/{election_key}/external-finance`, with
`/races/{race_id}/candidates/{candidate_id}` and its `/payments` suffix. These
responses preserve each authority's native measures, currency and filing periods.
Originals use `/external-finance/sources/{source_hash}` with the exact generation.
An editor grant is required to open these retained originals. Reader exports link to the publisher’s directory. Reporting and review status describe available evidence, not the
effect of spending on an election outcome. The implementation plan records which
code, data and live acceptance steps are complete.

## Goal

Design a REST API for Alethical v1 that:

- serves the web client from one backend, and stays client-agnostic so native iOS and Android ([#91](https://github.com/alethical-org/alethical/issues/91)) can consume the same API when built
- follows resource-oriented REST conventions
- maps cleanly to the current domain and database model
- gives the frontend economical access to every core user story
- keeps public, signed-in, and internal operational surfaces clearly separated

## Design Basis

This API design follows these practical REST rules:

- resources are identified by nouns and stable URIs
- standard HTTP methods carry the action semantics
- requests are stateless
- APIs are versioned in the URI
- errors are explicit and use appropriate status codes
- large collections support filtering, sorting, and pagination
- responses include resource links where they materially help navigation

This is aligned with the Google Cloud REST overview and best-practice guidance around resources, URIs, statelessness, versioning, HTTP methods, security, pagination, filtering, and graceful errors.

## Runtime Recommendation

### Framework

- FastAPI
- Pydantic response models
- SQLAlchemy query layer
- OpenAPI generated from the FastAPI app

### Server Process Model

Recommended default:

- FastAPI app
- Uvicorn as the ASGI server
- one Uvicorn process per container in containerized deployments

Why:

- FastAPI documents that Uvicorn can run multiple workers directly
- FastAPI also indicates that in container-orchestrated environments it is often cleaner to run one Uvicorn process per container and scale with replicas

Gunicorn is still reasonable when we deploy on a single VM and want a mature process manager, but if we do that we should use the `uvicorn-worker` package rather than the deprecated `uvicorn.workers` module.

### Deployment Modes

Local development:

```bash
uv run uvicorn alethical.api.main:create_app --factory --reload
```

Single-VM production:

```bash
uv run gunicorn alethical.api.main:create_app \
  -k uvicorn_worker.UvicornWorker \
  --workers 4 \
  --bind 0.0.0.0:8000 \
  --factory
```

Containerized production:

```bash
uv run uvicorn alethical.api.main:create_app \
  --factory \
  --host 0.0.0.0 \
  --port 8000
```

Inference:

- if we are already using Docker Compose now and likely Kubernetes or a managed platform later, one Uvicorn process per container is the better default
- Gunicorn should be an optional deployment mode, not a core architecture assumption

## API Quality Rubric

The API is acceptable only if it satisfies all of these:

### 1. User Story Coverage

Every user story below must have a direct API path.

### 2. Economic Frontend Access

No core screen should require excessive client orchestration.

Target:

- list pages: one request
- detail pages: one initial request, plus optional secondary requests for heavy tabs or modals
- signed-in state should be available without per-row follow-up requests

### 3. REST Correctness

- plural nouns for collections
- stable resource identifiers
- GET/POST/PATCH/PUT/DELETE used consistently
- no RPC-style `/doThing` endpoints in the public API

### 4. Clear Auth Boundaries

- public read endpoints stay public
- signed-in features live under authenticated user scope
- internal ingestion and moderation tooling use a separate internal namespace
- reader-comment removal is an authenticated administrator action on the public
  article resource, not an ingestion operation

### 5. Evolvability

- `/api/v1` versioning
- representations are decoupled from raw DB rows
- future multi-jurisdiction expansion should not require URI redesign

## Namespace Layout

Public API:

- `/api/v1/...`

Authenticated user API:

- `/api/v1/me/...`
- authenticated mutations on `/api/v1/comments/articles/...`, with ownership or
  administrator permission checked separately on every write

Internal operations API:

- `/internal/v1/...`

Health and readiness:

- `/healthz`
- `/readyz`
- `/version` — which commit this API was built from, or `null` when it cannot
  know. A merge that never rebuilt the API left no red check, no alert and no
  failed deployment record, so nothing could tell whether a merge had reached
  readers ([issue 2046](https://github.com/alethical-org/alethical/issues/2046)).
  Never cached, and it needs neither the database nor a worker thread.

## Political mail sample demo

The demo opens at `/mail-upload` without an invitation or account sign-in and uses
`/api/v1/mail-upload` to create an isolated tab session. Its bearer token is required
on every submission request. These are private routes with `private, no-store`,
including failures. Administrator inspection uses the existing administrator check.

| Method and path | Access and behavior |
| --- | --- |
| `POST /mail-upload/sessions` | Tab ID and secret create or recover an isolated session; older invitation links can also supply their token |
| `PUT /mail-upload/submissions/{id}` | Session; create or recover its draft |
| `GET /mail-upload/submissions/{id}` | Session; read only its own saved or unfinished submission |
| `PUT /mail-upload/submissions/{id}/images/{front\|back}` | Session; bounded raw image body, accepted after both private copies pass read-back checks |
| `POST /mail-upload/submissions/{id}/submit` | Session; save both photos, required reaction and optional message; identical retries reuse the result |
| `GET /mail-upload/submissions/{id}/analysis` | Session; private analysis of its own saved submission |
| `POST /mail-upload/submissions/{id}/analysis/retry` | Session; retry failed sides within the attempt bound |
| `GET /admin/mail-upload/submissions/{id}/analysis` | Administrator; inspect private analysis |
| `GET /admin/mail-upload/submissions` | Administrator; latest 100 records |
| `GET /admin/mail-upload/submissions/{id}/images/{front\|back}` | Administrator; private original attachment with a hash check |

All paths above follow `/api/v1`. The [political mail operations guide](../operations/political-mail-upload.md)
owns request fields, byte and attempt limits, retry behavior, private storage and
activation. [Private analysis](../operations/political-mail-analysis.md) owns the
separate local OCR worker, evidence rules and release status. Real mail collection is authorized; no retention duration is set.

## Policy ads

Ad requests from Alethical.AI customers (`/finance/policy-ads`), their review by the
Alethical admin role (`/admin/policy-ads`), public bill and profile placements and
placement records on alethical.com (`/bills/{bill_key}/policy-ads`,
`/profiles/{kind}/{id}/policy-ads`, `/placements/{number}`), and claimed profile owners'
own positions and video (`/me/profile-content`, `/profiles/{kind}/{id}/own-content`).
[Policy ads system design](policy-ads-system-design.md) owns every route, field, status
and open setting.

## Editorial comments

The routes below live under `/api/v1`. Only article identifiers in the generated
published-editorial registry are eligible. Factual records and lists cannot gain
comments by supplying an arbitrary identifier. Responses use the `data` envelope
and `private, no-store`, including public discussion reads and failures.

| Method and path | Access and behavior |
| --- | --- |
| `GET /comments/articles/{article_id}` | Public, 10 oldest-first root conversations and their replies; cursor paging |
| `GET /comments/articles/{article_id}/conversation/{comment_id}` | Public, complete conversation for a contribution link |
| `POST /comments/articles/{article_id}` | Confirmed account; create a comment or a reply |
| `POST /comments/articles/{article_id}/{comment_id}/edit` | Owner; replace text with a matching version |
| `POST /comments/articles/{article_id}/{comment_id}/delete` | Owner; erase text and public identity while retaining the private owner link and needed reply structure |
| `POST /comments/articles/{article_id}/{comment_id}/remove` | Fresh confirmed administrator permission; erase another contribution |
| `GET /me/comments/settings?article_id=...` | Confirmed account; chosen public name, versions and independent email choices |
| `POST /me/comments/name` | Confirmed account; update the global public name |
| `POST /me/comments/preferences` | Confirmed account; update supplied choices with matching versions |
| `GET /me/comments/requests/{request_key}?article_id=...` | Confirmed account; recover a submission outcome |
| `POST /comments/email-stop/inspect` | Private bearer token in the body; read choices without changing them |
| `POST /comments/email-stop` | The same token plus an explicit choice; stop that choice only |

Writes bind a request key to the account, article and expected version. Duplicate
requests reuse the result. The request-status lookup serializes with the account's
writes and reserves an absent key before answering `not_found`, preventing a late
original request from publishing after the client starts a replacement. This GET
has that narrow recovery side effect and is never cached or prefetched.

Comments and pending email recipients commit together; the independent drain
never delays the write on an email-provider request. Replies have 1 visual inset
while retaining their exact target. Full identity, deletion, consent and delivery
behavior lives in
[editorial-comments-guide.md](../product-onboarding/editorial-comments-guide.md).

## Resource Identity

Public identifiers should be stable and client-safe.

Recommended identifiers:

- `session_slug`: `94-2025-regular`
- `bill_id`: use canonical bill key such as `94-2025-SF1832`
- `legislator_id`: the readable `slug` (`melissa-hortman`) is the canonical public identifier and what frontend routes use (`/legislators/{slug}`, SEO-friendly like the bill key); the `{legislator_id}` path segment on every legislator endpoint resolves **either** the slug **or** the stable opaque UUID, so links shared before the slug switch keep working
- `district_id`: stable opaque UUID, plus `code` like `64B`
- `chat_session_id`: stable opaque UUID

Why this split:

- bills already have a clean canonical public key
- legislators do not yet have a similarly strong human-readable immutable key, so opaque ID is safer

## Representation Rules

### Media Type

- JSON for structured requests and responses; the restricted mail image routes accept raw image bytes and return private original attachments to authorized administrators

### Casing

- public JSON uses `snake_case` for consistency with backend models and ingestion artifacts

### Timestamps

- ISO 8601 UTC timestamps

### Envelope Shape

Collection responses:

```json
{
  "data": [],
  "page": {
    "limit": 20,
    "next_cursor": "opaque-cursor-or-null",
    "has_more": true
  },
  "links": {
    "self": "/api/v1/bills?limit=20",
    "next": "/api/v1/bills?limit=20&cursor=opaque-cursor"
  }
}
```

Detail responses:

```json
{
  "data": {},
  "links": {
    "self": "/api/v1/bills/94-2025-SF1832"
  }
}
```

### Links

Use lightweight hypermedia where it adds value:

- `self`
- `official_source`
- child-resource links like `actions`, `versions`, `votes`

This is a practical HATEOAS-lite approach, not a full hypermedia system.

### Error Format

Use RFC 7807 style problem details. As shipped (verified against production, Jul 29 2026 — `GET /api/v1/bills?sort=bad`):

```json
{
  "type": "https://api.alethical.com/problems/validation-error",
  "title": "Validation Error",
  "status": 422,
  "detail": "Request validation failed",
  "instance": "/api/v1/bills",
  "errors": [
    {
      "field": "query.sort",
      "message": "Input should be 'relevance', 'latest_action', 'progress' or 'introduced'"
    }
  ]
}
```

Note the shipped shape differs from this section's original sketch: a bad query parameter is **422** (FastAPI validation), not 400; `title` is the generic `"Validation Error"` with the specifics in `errors[]`; `field` is namespaced (`query.sort`); and there is no `request_id` member.

### Pagination

Use cursor pagination for growing collections:

- bills
- legislators
- tracked bills
- notifications
- chat sessions
- chat messages

#### Bill-list pagination — offset, deliberately

The first production implementation for bill-card lists uses offset pagination instead of opaque cursors. This is intentional for the current surfaces because the affected lists are read-only, have stable sort orders, and need a minimal fix for users who could only see the first 20 bills.

Applies to:

- `GET /api/v1/bills`
- `GET /api/v1/legislators/{legislator_id}/bills`

Contract:

- clients send `limit` and `offset`
- the backend fetches `limit + 1` rows
- responses return only `limit` rows
- `page.has_more` is true when the extra row exists
- `page.offset` echoes the requested offset
- sorting must include a deterministic tie-breaker so moving between offsets does not repeat or skip rows under stable data

Cursor pagination remains the preferred long-term shape for high-churn collections, but clients must not implement local pagination over a single bounded response.

### Filtering and Sorting

Use query parameters only.

Examples:

- `?session=94-2025-regular`
- `?q=education`
- `?chamber=senate`
- `?sort=relevance` — also `latest_action` (the no-query default), `progress`, `introduced`. Each ordering is self-contained (direction included), so there is **no** separate `order` param; `relevance` is best-keyword-match-first and is what a free-text `q` resolves to when `sort` is omitted. See `docs/product-onboarding/bill-search-screen-spec.md` (Filters — Sort order) for why relevance is scoped to its own value.

### Caching

Public GET endpoints should support:

- `ETag` — **NOT BUILT.** Nothing in `alethical/api/` sets this header, and a live response
  carries none. A `last-modified` does come back in production, but Cloudflare's edge cache
  adds it, not the app.
- `Last-Modified` — see above: edge-supplied, not application-supplied.
- `Cache-Control` — real, set by the app.

Signed-in endpoints should default to non-shared caching.

## Auth Model

The backend does not own passwords.

Recommended approach:

- Supabase Auth as the primary auth provider
- backend receives a Supabase bearer token
- backend verifies the token against Supabase Auth
- backend resolves token subject to `auth_identity`
- backend creates or loads `user_account`

### How a token becomes an account

Verified present Aug 5 2026 (`alethical/api/auth.py`, `alethical/api/services/auth.py`),
and pinned by `alethical/tests/test_auth_multi_user_isolation.py`,
`alethical/tests/test_auth_token_verification.py` and
`alethical/tests/test_auth_read_path.py`.

`SupabaseAuthService.authenticate` maps the token's signed claims onto an
`AuthenticatedPrincipal` (`provider`, `provider_subject`, `email`, `email_verified`).
The token proves the subject and reported address, but it does not carry Supabase's trusted
`email_confirmed_at` value. When Alethical needs to establish confirmation, it asks Supabase
for the user record with the same bearer token and verifies that record's subject still matches
the token. A person-editable profile field never counts as confirmation.
`get_optional_current_user` then takes one of two paths, and the split matters:

- **Resolution** — an `auth_identity` row already exists for
  `(provider, provider_subject)`. Load its `user_account` and return it. This is
  every authenticated read, and it must stay side-effect-free: it commits only
  when `_reconcile_identity_fields` finds a field genuinely different, because
  assigning an equal value still marks the row dirty and issues an UPDATE. The 2
  identity-link dates now say exactly what the code records:
  `auth_identity.linked_at` is set when that identity row is created, and
  `user_account.last_identity_linked_at` is set when the account gains its latest
  identity. Neither is a sign-in activity record. Building real login-event tracking
  belongs to [issue #991](https://github.com/alethical-org/alethical/issues/991) only
  if a product feature later needs it. The one repair exception is an identity whose
  `email_verified_at` is still empty: Alethical asks Supabase again and fills the confirmed
  email once. Later reads stay local. This lets the 2 accounts affected before
  [#1466](https://github.com/alethical-org/alethical/issues/1466) repair themselves on their
  next authenticated request, without a bulk production rewrite.
- **Provisioning** — first sign-in for that identity. Look for an existing
  `user_account` whose `primary_email` equals the principal's **confirmed** email;
  create one if there is none; then create the `auth_identity` and commit once.

Creating a non-team, non-test `user_account` also increments an anonymous hourly
`account_created` total in that same transaction. Linking another sign-in method does not
increment it. This is local first use, not signup: signup measurements use the original
Supabase `auth.users.created_at` through `account_signup_metrics.py`.

**The email lookup is deliberate.** One person who signs in with Google today and a
second method tomorrow gets two `auth_identity` rows on the _same_ `user_account`,
rather than silently starting over with an empty one — which is the whole reason
`user_account` and `auth_identity` are separate tables. `user_account.primary_email`
is `unique=True`, so at most one account can hold a given address and the lookup
cannot pick the wrong one of two.

**Only a confirmed address may take part in it**
([#1039](https://github.com/alethical-org/alethical/issues/1039), Aug 5 2026). The
address is the _only_ thing the join trusts, so `_confirmed_email` gates both halves of
it, and the second half is the one easy to miss:

- **Matching.** The lookup runs only when `principal.email_verified` is true. An
  identity whose address the provider never confirmed cannot present it to reach an
  existing account and its tracked bills, chat sessions and saved places.
- **Claiming.** `primary_email` is never _written_ from an unconfirmed address either
  — not at provisioning, not by `_reconcile_identity_fields`. Guarding only the match
  leaves the same hole facing backwards: an unconfirmed identity arriving first would
  reserve the address, and the person who genuinely owns it would join _their_ account
  on arrival. So an account provisioned from an unconfirmed sign-in has
  `primary_email = NULL`; the claimed address is still recorded on `auth_identity.email`,
  which is not unique and grants nothing.

**An unconfirmed sign-in gets its own new account, not a refusal.** A refusal punishes a
real person for provider state they can neither see nor fix and leaves them nowhere to
go; a separate account is recoverable, because two accounts can be merged later and a
dead end cannot be undone. There is no merge tooling today — an account-merge flow is the
follow-on this decision implies, not something it delivers.

**Confirming later does not merge, and must not 500.** Once an account exists with
`primary_email = NULL`, `_reconcile_identity_fields` will try to claim the address the
moment the provider starts reporting it confirmed. The column is unique, so an unguarded
claim would raise on commit and turn every authenticated read for that person into a 500.
It therefore skips the claim when another account already holds the address; the person
stays in their own account and the address stays unclaimed.

**A deactivated account is refused on both paths**
([#1043](https://github.com/alethical-org/alethical/issues/1043), Aug 6 2026).
`user_account.is_active` shipped in the first migration and nothing read it, so it was a
switch that looked like a lock and was not one. `_refuse_if_deactivated` now runs on
every request that resolves a user, returning `403` with the problem type
`account-deactivated`. Three details are load-bearing and each has its own test:

- **On the resolution path it runs _before_ `_reconcile_identity_fields`.** Move it after
  and a locked account still writes a row on its way to being refused — refused in the
  response, active in the database. Every other deactivation test stays green through
  that move, which is why the ordering is pinned separately.
- **On the provisioning path it runs on the _joined_ account, before the `auth_identity`
  row is written.** A locked account still owns its confirmed address, and joining on
  that address is exactly how a second sign-in method reaches an existing account, so
  without this "sign in with something else" walks straight back in.
- **On the optional-auth endpoints it resolves to anonymous rather than erroring, and
  the difference is carried on the request instead.** Those three call sites
  (`public.py` bill list and bill detail, `ask.py`) take a token only to personalise an
  otherwise public page. Erroring there would lock someone out of the _public
  legislative record_ because their account is locked, which is the opposite of what
  this product is for (`docs/philosophy.md`), and "they can sign out and read it" is a
  workaround for a break we chose to create.

  Falling back to anonymous alone would recreate the exact silent failure #1043 exists
  to remove: a locked account and a reader with no token both arrive as `None`, so the
  app shows "please sign in", the reader signs in, and it works. So
  `_mark_deactivated` sets `request.state.account_deactivated`, and `get_current_user`
  reads it — **signed out is a 401 that signing in fixes, locked is a 403 that signing
  in never will.** `GET /me` is required-auth, so that is where the frontend learns to
  clear the session and say what happened.

There is deliberately **no interface for flipping it**: the decision was to make the
switch behave as labelled, not to build a lockout console. Who may flip it, and where
that is recorded, belong to
[#1040](https://github.com/alethical-org/alethical/issues/1040) (account deletion).

**`email_verified` means a confirmed email and nothing else.** It reads `email_confirmed_at`
only, from Supabase's trusted user record, and never `phone_confirmed_at`: a phone-verified
account with an unconfirmed address must not arrive claiming the address is proven, because
that flag is precisely what decides whether an identity may join an existing account. Supabase does not put that
field in the access token, and any lookalike in `user_metadata` is ignored because the signed-in
person can edit it ([#1466](https://github.com/alethical-org/alethical/issues/1466)).

**Still outstanding, and it bounds the guard rather than merely sizing it.** Whether an
unconfirmed account can obtain a token at all is a Supabase project setting this
repository neither controls nor records. Two of the three possible answers make the guard
insurance that never fires. The third defeats it: with Supabase's **Confirm email** turned
_off_, every new sign-up is marked confirmed without anything being checked, so
`email_confirmed_at` arrives set on an address nobody proved and `email_verified` cannot
tell the difference. **A guard on a claim is only as good as whoever issues the claim.**
The setting has not been read — steps and how to read the result are in
`docs/operations/deployment.md` § "Can an unconfirmed account sign in?".

Public endpoints:

- no auth required

Signed-in endpoints:

- auth required

Internal endpoints:

- stronger internal auth or allowlist required

## Public REST API

### Meta and Discovery

#### `GET /api/v1/meta`

Purpose:

- return API version, current session, supported jurisdiction, and useful links

#### `GET /api/v1/sessions`

Purpose:

- list supported legislative sessions

#### `GET /api/v1/sessions/current`

Purpose:

- resolve the current session in one call

Session summaries include `session_number`, `year_start`, and `year_end` alongside the
stored session name. Clients build display labels from those fields so regular bienniums
use one site-wide range format without rewriting the stored record.

#### `GET /api/v1/sitemap`

Purpose:

- return every bill id and legislator slug that has a public page, each with the date its
  record really last changed, plus the exact Bills and Legislators directory totals, in a single
  response

This exists for `api/sitemap.ts`, the Vercel function that builds `sitemap.xml`
([#1325](https://github.com/alethical-org/alethical/issues/1325)). Without it that function
would page `/bills` 100 rows at a time — about 105 round trips for the ~10,517 bills alone,
every time the sitemap cache expires.

Deliberately unlike every other collection endpoint here:

- **Not paginated.** A sitemap that lists a page of bills is not a sitemap. The response is
  the whole corpus, about 1 MB before compression, well inside the sitemap format's 50,000-URL
  and 50 MB limits.
- **Not serialized through the bill serializer.** Two column-only address selects plus one bill
  directory count (`select(Bill.bill_key, Bill.latest_action_at, Bill.updated_at, …)`
  outer-joined to each bill's current summary row for its `updated_at` alone, and the
  legislator directory statement narrowed to `slug` + `updated_at`), never whole ORM rows,
  which is what keeps it cheap at that size. The partial unique index
  `ix_ai_enrichment_bill_summary_current_unique` is what makes the join at most one row per
  bill, and selecting only the timestamp leaves the TOASTed `content_json` unread. Postgres
  runs it as a hash join over both tables rather than an index lookup, because a sitemap wants
  every bill: measured against production on 2026-08-25, the bill select went from ~53–61 ms
  to ~89–112 ms, all from cache.

`lastmod` is a plain `YYYY-MM-DD` calendar date in UTC. It is omitted rather than sent as
null. The driver can return a `timestamptz` in the session's own timezone, so the instant is
normalized to UTC before its date is read — taking `.date()` directly off a midnight-UTC
timestamp reported the previous day.

**For a bill it is the newest of three dates, each one a date on which something a reader can
see changed** ([#1761](https://github.com/alethical-org/alethical/issues/1761)):
`latest_action_at` (the legislative timeline), `bill.updated_at` (the row's own visible
fields — title, status, `official_url`, the headline the `short_title` trigger copies in), and
the current `bill_summary` enrichment's `updated_at` (the plain-language summary and key
points, which are rewritten without the bill row being touched). For a legislator it is
`updated_at`, unchanged: one candidate, so the newest of it is itself.

It is never the **first non-null** candidate: that reading gives a bill `latest_action_at` and
nothing after it, consulting `updated_at` only for a bill with no recorded action at all, so
correcting a title, regenerating a summary or repairing a source link would leave the
published date months in the past on all 10,517 bill pages at once. Google uses the field
only "if it's consistently and verifiably accurate" and judges that site-wide, so a stale
value on the bill pages risks the signal being discounted for every address we publish.

**Why `bill.updated_at` needed a trigger before it could be published.** `Bill.ingestion_run_id`
is re-stamped with a fresh run id on every ingestion pass, so its value always differs, an
UPDATE is always emitted, and `TimestampMixin`'s `onupdate=func.now()` always fired. Measured
read-only against production on 2026-08-25: **all 10,517 bill rows** had `updated_at` later
than `latest_action_at`, spread across only **7 calendar days and 451 distinct seconds**, and
**8,625 of them shared one day** (2026-07-21) — a bulk-write marker, not a record-changed
date. Publishing that column as-is would have moved every date at once and then moved them
again on each pass, which is the noisy-date failure Google names explicitly (it gives a
changed copyright year as the example of what is not a significant update). Alembic
`0043_bill_updated_at_visible` therefore adds a `BEFORE UPDATE` trigger on `bill` that
compares the whole new row against the old one with `updated_at` and `ingestion_run_id`
removed: any difference stamps `now()`, no difference restores the old value. Whole-row
comparison rather than a column list is deliberate — a column added later counts as visible
until someone decides otherwise, so the failure direction is a date that moves when it need
not, never one that freezes while the page changes. Two consequences worth knowing: the column
can no longer be set by hand (a write that changes only `updated_at` is ignored), and an
update issued by another trigger now registers, which is how a regenerated headline reaching
`bill.short_title` moves the date.

**What still does not move the date, and why.** An author correction on its own. `sponsorship`
rows are deleted and re-inserted on every ingestion pass, so their timestamps are pass markers
with no relation to whether the authors changed; the same is true of `bill_action` rows. Using
them would put back the noise this design removes. An author change that arrives alongside a
new action or any bill-row edit does move the date.

The legislator list comes from the same `legislator_directory_stmt` the `/legislators` list
endpoint uses, so the two counts always agree.

### Bills

#### `GET /api/v1/bills`

Purpose:

- bill list, search, browse, and filtering

Filters (the handler's real signature; `bills()` in `alethical/api/routers/public.py`):

- `session`
- `scope` — `session` or the whole current Legislature
- `q`
- `topic` — older shared links keep working; it uses the same hidden Issue-label filter as
  `policy_area`
- `chamber`
- `status`
- `policy_area` — repeatable, several are OR'd. This section long called it `topic`, which the
  handler silently ignores, so a client sending `?topic=Education` gets the unfiltered list back
  and no error.
- `omnibus` — likewise not `is_omnibus`, which is silently ignored.
- `sort`
- `view` — `cards` for the full app cards, or `directory` for the small first-response link list
- `limit`
- `offset`
- `updated_after` — **NOT BUILT**
- `order` — **NOT BUILT**, and this entry contradicted the Filtering and Sorting section above,
  which correctly says each `sort` value carries its own direction so no `order` param exists.
- `cursor` — **NOT BUILT**; reserved for a later cursor-backed implementation.

Optional includes:

- `include=tracking`
- `include=chief_sponsors` — accepted, but **not optional in effect**: `bill_list_item()`
  (`alethical/api/serializers.py`) always populates `chief_sponsors`, and the route never checks
  the include set for it. Every list response carries it whether you ask or not.

Response fields for `view=cards` (`BillListItem`, `alethical/api/schemas.py`):

- bill id
- bill number
- title
- official short description when held
- current status
- latest action date
- chief sponsor preview
- effective date, for enacted bills with a groundable value
- tracked state when authenticated and requested
- stats
- also present: `status_key`, `official_url`, `is_omnibus`,
  `co_author_count`, `companion`, `ai_analysis`, `actions`
- ~~chamber~~ — **NOT RETURNED** on a list item, despite being listed here for months. Chamber is
  recoverable from the bill number's HF/SF prefix. A whole-Legislature response includes `session`
  only for a special-session bill, so a repeated bill number stays distinguishable.

Response fields for `view=directory`:

- bill id
- current status and status key
- special-session identity when applicable
- plain-language short title, official short description and official URL when held
- `summary_available` for the current plain-language summary

The directory also accepts `file_type`, `file_number` and `latest_action_at` in the comma-separated `include` parameter. It returns only the requested extra fields.

Both views include held bills without a current summary. They return the exact whole-filter `page.total`, including a request with
`limit=0` or an offset beyond the last result.

#### `GET /api/v1/bills/{bill_id}`

Purpose:

- main bill detail screen

`bill_id` is the stored key (`94-2026-HF4138`) or a chamber-prefixed bill number
(`HF4138`, `sf 1832`), which every public `/bills/{bill_id}` read resolves within the
single current session, or, when that session holds no bill with the number, within the
most recent regular session that does. A bare number is not a bill number, because the House and Senate
each number their own bills. Signed-in tracking writes take the stored key only.

Optional includes:

- `include=all_sponsors,actions,versions,progress,tracking`
- `include=ai_summary` or `include=ai_analysis` supplies the held summary and analysis.
  `summary_source_version` identifies the enrichment's explicitly linked bill version
  with `id`, `version_code`, `version_name`, `document_date`, `html_url` and `pdf_url`.
  It is absent when that link is not held; the current version is never substituted.
  Each citation's `section_order` and `section_topic` come from that same linked
  version, and without it a citation carries neither. The effective date stays on the
  current version's text.
- `include=topics` — **NOT BUILT**; no branch reads it, so it changes nothing.

Default shape:

- enough for initial bill detail render

Heavy secondary data:

- roll-call detail should stay on vote endpoints
- full text should stay on version-text endpoints

#### `GET /api/v1/bills/{bill_id}/actions`

Purpose:

- full bill timeline

Both this collection and bill detail's `include=actions` carry the action's held
`chamber` slug, `chamber_id` and `committee_id`. Missing links remain null; a printed
committee name alone never creates a link.

#### `GET /api/v1/bills/{bill_id}/versions`

Purpose:

- list available bill versions

#### `GET /api/v1/bills/{bill_id}/versions/{version_code}`

Purpose:

- metadata for one version

#### `GET /api/v1/bills/{bill_id}/versions/{version_code}/text`

Purpose:

- cleaned section/article text for display

Query params:

- `format=structured|plain`

#### `GET /api/v1/bills/{bill_id}/votes`

Purpose:

- list vote events for a bill

#### `GET /api/v1/votes/{vote_event_id}`

A public detail response for that exact vote-event UUID, with the same event and
per-member fields as the bill's vote collection, plus `bill_id` (the canonical bill
key). An unknown event returns 404; an invalid UUID returns 422. It does not need a
bill query parameter and never substitutes another event from that bill.

Both vote reads resolve each member's `party` and `district` (the district code)
from held service periods in the vote's chamber and Legislature, including
same-Legislature special sessions. A held personal start/end date bounds the
period; no current flag or later seat or Legislature is substituted. Missing vote
dates leave both fields null. Party and district certainty are independent:
conflicting parties leave party null without hiding an unambiguous district, and
conflicting districts leave district null without hiding an unambiguous party.
Missing districts and placeholder district codes ending in `-unknown` remain null.
Neither route invents unrecorded votes. Responses remain publicly cacheable and
names, slugs, chambers and periods with their districts are read in batches.

### Legislators

#### `GET /api/v1/legislators`

Purpose:

- legislator directory and search

Filters (`legislators()` takes exactly these five):

- `session`
- `q`
- `chamber`
- `limit`
- `offset`
- `district` — **NOT BUILT**. Silently ignored, so `?district=64B` returns the whole directory.
- `party` — **NOT BUILT**, same silent pass-through.
- `sort` — **NOT BUILT**
- `order` — **NOT BUILT**
- `cursor` — **NOT BUILT**; reserved for a later cursor-backed implementation.

Response fields:

- legislator id
- slug
- display name
- current chamber
- current district
- current party
- current contact preview
- stats

#### `GET /api/v1/legislators/{legislator_id}`

Purpose:

- main legislator profile shell

Optional includes:

- `include=current_service,committees,stats`

Someone who has left office carries `last_service` (chamber, district and party of their
last term), and `last_service_end` only when that term has an end date. An elected member with no legislator record yet answers at the same
address from the dated roster preview, with `incoming_service` and no counts, until their
own record exists.

#### `GET /api/v1/legislators/{legislator_id}/bills`

Purpose:

- distinct sponsored bills for legislator profile, including those without a current summary

Filters:

- `session` — defaults to the newest regular session in which this member has a bill for the
  role asked, and `links.session` names the session returned
- `role=chief_author|co_author|sponsor` — omit for all sponsorship roles
- `limit`
- `offset` — real, and undocumented here until the Aug 3 2026 audit.
- `sort` — **NOT BUILT**
- `order` — **NOT BUILT**
- `cursor` — **NOT BUILT** (the route paginates by `offset`)

`page.total` counts the exact filtered bill list before pagination, including on
an empty page or a `limit=0` request. A bill appears once even when the member is
named in both chambers' source lists. Profile bill lists use this total for their
count and pagination. The profile's `stats.chief_bill_count` and
`stats.total_bill_count` remain separate counts of all held chief/co-authorship,
across sessions. A zero list total can sit beside authorship held for another session.

#### `GET /api/v1/legislators/{legislator_id}/votes`

Purpose:

- vote history for legislator profile

Each row includes the member's `vote_value` and `vote_event_id`, plus the joined
record facts a profile can render without guessing: `bill_id`, `bill_code`,
`occurred_at`, and the vote event's `chamber`.

The default is the existing current-session preview. Filters:

- `session`
- `limit` (1–100, default 20)
- `history=true` opts into the complete held history, across all sessions unless
  `session` names one exact session. It adds `offset` and `version` paging.
- `bill_id` — **NOT BUILT**. Silently ignored, so the filtered call returns the same rows as
  the unfiltered one.
- `vote_value` — **NOT BUILT**, same silent pass-through.
- `cursor` — **NOT BUILT**

History mode uses the same public route for Alethical and Alethical.AI. Each `data` row
contains `id`, `vote_value`, `vote_event_id`, `motion_text`, `result_text`,
`occurred_at`, `official_url`, `bill_id`, `file_type`, `file_number`, `chamber`,
`session` and `session_name`. Missing text, dates and source URLs stay null.
The chamber belongs to the roll call, not necessarily the bill's originating chamber.
A recorded motion vote does not establish support for the whole bill.

Rows sort newest first, undated last, with record IDs breaking ties. `page` holds
`limit`, `offset`, `has_more`, `total`, `next_cursor: null` and a 16-character `version`.
The total counts held records, not lifetime completeness. A lightweight projection
of the member's selected history supplies the page, count and source hash in one
stable database view. Each page currently reads that member's full selected history;
it does not load bill text or ORM relationship trees. The shared
`finance_versions.pin` accepts an already-open stable view and refuses a transaction
whose reads could see different source states.

Send the returned `version` on subsequent pages. Any addition, removal or change to
the selected source fields returns 409 `records-changed`, requiring a reload. History
mode sets `Cache-Control: no-store` so a cached page cannot bypass that check. Default
preview responses keep their existing shape and cache behavior; nonzero `offset` or
`version` without `history=true` returns 422. No private Alethical.AI data is served.

#### `GET /api/v1/legislators/{legislator_id}/independent-spending`

Shipped Aug 12 2026 ([#1332](https://github.com/alethical-org/alethical/issues/1332)), after
the Aug 3 audit — so the preamble's "verified present on Aug 3 2026" does not cover it.

Purpose:

- money spent to support or oppose this legislator, for one calendar year, by groups that are
  not their own campaign. It passes through no filing the campaign makes.

`year` is **required** (`ge=2015, le=2100`, no default), which makes this the only public GET
here with a required query param: a call without it is a 422, not a default year. Deliberate —
a defaulted year would silently answer about a different period than the caller meant.

**Read `state` before any figure. It carries the whole contract, and a client that reads
`supporting` without branching on it will print "$0 spent against Senator X" out of an absent
release:**

- `unavailable` — a gap of ours, never a figure about a person. Two ways to reach it: no usable
  published release, including the stale case in
  `docs/product-onboarding/data-ingestion-onboarding.md` section H where a release id held across
  2 publishes finds no rows; or we hold a row about one of this member's committees whose amount
  is blank, so every total is short by an unknown amount and all of them are withheld rather than
  one being published short
  ([#1454](https://github.com/alethical-org/alethical/issues/1454)). One committee is enough,
  because the figures are sums across all of them.
- `link_unconfirmed` — no human-confirmed link between this legislator and a campaign
  committee, so no payment can be attributed to them. **0 of the 200 sitting members reach it**
  (measured on production 2 Sep 2026), because the 31 Aug 2026 review sitting confirmed 242
  accounts covering all of them; withdrawing a member's only confirmation puts them back into
  it ([#1902](https://github.com/alethical-org/alethical/issues/1902)).
  **It means only what it says, which it did not until 2 Sep 2026.** The committee set was
  filtered by the reviewed years stored against a match, and those years are what the reviewer
  saw in the *donations* download — the last year the committee reported raising money. A
  committee that raised nothing in a year can still have money spent about it that year, so 36
  members whose committees somebody had confirmed were answered `link_unconfirmed`, and 2 of
  them had real 2026 money suppressed. Corrected in
  [#1932](https://github.com/alethical-org/alethical/issues/1932), which carries the figures;
  the office test that keeps another race's money out is unchanged, and the download's own
  coverage of the year is still checked separately.
- `reported` — real figures, and here a **0 is a measured 0**.

Every money field and every count is `null` in every state except `reported`.

**Three money figures, and between them they hold every row this endpoint reads.**
`supporting`, `opposing`, and `direction_not_recorded` for money whose "For" or "Against" cannot
be read — defined as the complement of the other two, so nothing can fall between them. All
41,130 rows of the live release record one or the other and none is blank, so the third figure is
0 for every committee today and **a surface renders it only when it is not**; reserving permanent
space for it would imply the source leaves the question open. It exists because the alternatives
are both worse: attributing an unreadable row to a side invents a claim about a person, and
dropping it (what the code did until
[#1454](https://github.com/alethical-org/alethical/issues/1454)) leaves the total short while the
answer still reads as complete.

`payment_count` counts the payments behind `supporting` and `opposing` **only**; a payment with
no readable direction is in `direction_not_recorded_payments`. A client prints both counts or
neither, because printing the first alone beside a non-zero third figure describes more money in
fewer payments than it names.

Returns `legislator_id`, `year`, `state`, `supporting`, `opposing`, `direction_not_recorded`,
`payment_count`, `direction_not_recorded_payments`, `source_url`, `fetched_at`, and
`committees[]`. Each committee carries `registration_number`, `committee_name`, `office`, its own
`supporting` / `opposing` / `direction_not_recorded`, `supporting_payments`,
`opposing_payments`, `direction_not_recorded_payments`, `first_payment_on`, `last_payment_on` —
because a member can hold several committees at once and §7 of
`docs/architecture/campaign-finance-system-design.md` (Display rules) requires a figure to say
which committee it belongs to rather than only which year.

**Wired to the campaign money tab**, which calls it twice per visit, once for each of the
2 years it shows, and draws both in `OutsideSpendingCard`
(`apps/frontend/src/components/campaignMoney/CampaignMoneyTab.tsx`). Between 18 Aug and
2 Sep 2026 it was called from there and its answers were discarded, because
[#1329](https://github.com/alethical-org/alethical/issues/1329) moved the money onto that tab
and never rendered the card; a test now mounts the tab and fails if the render goes again
([#1932](https://github.com/alethical-org/alethical/issues/1932)).

#### `GET /api/v1/legislators/{legislator_id}/campaign-finance`

Shipped Aug 13 2026 ([#1329](https://github.com/alethical-org/alethical/issues/1329)), after
the Aug 3 audit. Added to this inventory on Aug 19 2026, when the `split` states changed
([#1682](https://github.com/alethical-org/alethical/issues/1682),
[#1648](https://github.com/alethical-org/alethical/issues/1648)) — it was serving before that
and simply was not listed here.

Purpose:

- one legislator's **own** campaign money for one calendar year, one block per confirmed
  committee. Money others spent about them is the separate `independent-spending` endpoint
  above, and the two are never added.

`year` is **required** (`ge=2015, le=2100`, no default), as on every endpoint in this section.

**Read `link_state` before `committees`.** An empty list is not a statement about the person:
`unconfirmed` (nobody has confirmed which committee is theirs),
`reviewed_none_confirmed` (someone checked and confirmed none, worded the same way to a reader
because all 200 sitting members do appear in the Board's register), `confirmed`.

Returns `legislator_id`, `year`, `link_state`, `other_office_committees`, and `committees[]`.
Each committee carries `registration_number`, `committee_name`, `office`, the same `money_in`
/ `money_out` / `independent_spending` blocks the committee endpoint serves, a `split`, a
`stated_by_kind` block when its evidence is complete, a `donor_states` block when eligible,
and a `refunds` block this endpoint serves
and the committee endpoint does not.

**`refunds` is the state's own record, in its own block**
([#2147](https://github.com/alethical-org/alethical/issues/2147)). Minnesota pays a resident
back for a gift to a state candidate's principal campaign committee or to a party unit, and
the Board publishes what it refunded once a year as 2 PDFs and nothing else. That is money the
state paid to this committee's donors rather than money the committee reported about itself,
so it is never folded into `money_in` where a reader could add it to something. It carries
`state`, `years[]`, nullable `source_url` (the stored Board program-page address),
and nullable `copied_on` (the newest actual published-file copy date). Each year
carries `year`, its own `state`, `contributions_refunded`, `amount_refunded`,
`source_file_name`, `copied_on`, and nullable `joint_filing_counts_as_one`. That
last flag is extracted from the held PDF's printed note; it is not inferred from
its year. The source file name and copy date identify the PDF, which has no row id. `years[]` is deliberately
not filtered to the `year` the request asked for: the card it feeds shows a history, and one
year of it cannot say whether a gap is a quiet year or a year Minnesota published nothing.
The same refund block is supplied on `committees_outside_this_year[]` for confirmed
legislative committees, so an empty selected campaign year does not erase a refund
history. Unconfirmed and non-legislative committees remain excluded. The display
omits `not_matched` years and shows `not_published` only between 2 matching years.

Refund matching and the registration year both read the published filer directory named
by `cf_filing_current`. A newer fetched or quarantined copy cannot change an existing
match or the earliest year shown. If no directory is published, the importer supplies
no candidate match and the API applies no registration-year cutoff; neither guesses
from an unpublished copy.

**Read `state` before any number, and each year's `state` before its number.** Three silences
are kept apart, and rendering any of them as 0 tells a reader something false about a named
person (`.claude/rules/grounded-answers.md` rule 12, missing versus zero). A year reads
`not_published` when Minnesota published no summary for it, which is true of 2016; `not_matched`
when the summary exists and no line in it attaches to this committee; and `reported` when a
line does. A known year whose linked summary has no published copy reads
`unavailable`. The block prefers `reported` when any year matches, then
`unavailable` when a known year cannot be read, then `not_matched` when the held
summaries name no matching row. With no summaries at all it also reads
`unavailable`. A failed download never establishes `not_published`. These are
facts about our copies and never about the committee. `not_matched` is usually the seat moving rather
than an error: a refund summary names a candidate and the office they sought and never a
registration number, so a line reaches a person only through the 3-part check in
`alethical/pipeline/campaign_finance_refunds.match_row` against the register's **current**
office and district, and the 2022 redistricting renumbered every legislative seat. And a
`reported` year can still carry a null `contributions_refunded`: the whole 2024 candidate
summary publishes a refunded amount and no number of contributions, so a page says the count
was not published rather than showing a 0. Its fixed words are `Count not published`.

Source-note enrichment checks both hashes of the held published PDFs and adds
metadata only. It does not recopy a file, change a refund or candidate match,
move a copy date, or alter missing-year evidence. The source URL and newest
copy date remain available even for the no-match card.

Docs check: The refund response description includes stored source metadata,
known unavailable years, and all-year histories outside the selected campaign year.

**`split.state` and the 8 values it takes.** This is the field that decides whether a page may
divide a committee's money into named and unnamed, and the same object is served by
`/committees/{registration_number}/finance` from the same code, so the two surfaces cannot
drift. Counts measured against the live release on 19 Aug 2026 across all 11,065
committee-years it covers:

| `split.state` | What it means | Count |
| --- | --- | --- |
| `shown` | `unnamed_total` is real: the reported total minus the named **cash** payments we hold | 3,062 |
| `no_reported_total` | No official total this page may print for the year, so there is no whole to divide | 7,442 |
| `no_named_payments` | The filing reports money, we hold no named payment of it, and nobody has read the filing to find out whether it named any | 468 |
| `sources_disagree` | The check against the committee's own filed report found the 2 official figures differ | 62, and **42** once the part-year reading below is applied |
| `periods_differ` | The 2 figures cover different periods, so their difference is not a fact about donors | 16 |
| `named_payments_not_in_our_copy` | The filing names donors and our copy of the download holds no row at all for the committee-year | 14 |
| `reported_total_predates_a_correction` | The subtraction refuses to run and the Board's catalogue records the committee refiling the year's report | 1 |
| `figures_do_not_line_up` | The subtraction refuses to run and nothing we hold says why | 0 |
| `generations_differ` | The live filings snapshot is not the one the payments release was checked against when it published (`cf_release.filing_snapshot_id`), so the 2 figures are copies taken on different days; asked before every other state, and both figures still travel with their own dates ([issue 2344](https://github.com/alethical-org/alethical/issues/2344)) | Every committee-year with a reported total, between a totals refresh and the next payments release |

**Only `sources_disagree` may say Minnesota's 2 publications contradict each other, and until
Aug 19 2026 three states shared it.** An empty download and a negative subtraction both landed
there, which reported a gap of ours as a contradiction of the state's, on 7 live committee
pages. Each route now carries only what its own evidence supports. Two further rules ride on
this field and neither is optional: no wording downstream of `sources_disagree` may say which
of the 2 figures is the larger one, because 33 of the 76 disagreeing committee-years run one
way and 43 the other; and `named_payments_not_in_our_copy` may never be explained by the
filing calendar, because the report was filed on time and a deadline sentence would be true
about the calendar and false about the money.

**And 20 of those 62 were not a disagreement at all, which is the correction of 28 Aug 2026.**
On a report covering part of a year Minnesota names only the donors who had passed $200 by
that report's own cut-off, while the bulk download carries the whole year's naming decision,
so the 2 figures count different donors for a reason that is neither publication's fault. A
part-year committee-year now reconciles on either reading of the same named money, which
takes 20 committee-years out of `sources_disagree` and leaves 42
([#1647](https://github.com/alethical-org/alethical/issues/1647);
`campaign-finance-system-design.md` §2.3 carries the rule, the 2 rejected options and the 27
differences that remain). The larger-figure rule above survives it unchanged and still binds:
of the 56 verdicts that still disagree, 33 run one way and 23 the other. **The counts above
are the stored answers, so they move when the check is re-run and not when this rule ships** —
the page reads what the check wrote.

**None of the 20 can reach a disagreement sentence by another route.** The `disagrees` branch
is the only path to `sources_disagree`, and the 2 states reached when a subtraction simply
refuses -- `figures_do_not_line_up` and `reported_total_predates_a_correction` -- were
deliberately stripped of that claim in Aug 2026 above. So a committee-year leaving `disagrees`
lands only in a state that describes our own gap or shows the split.

Every state except `shown` leaves `unnamed_total` null and shows both official figures
un-subtracted. `stated_split_state` travels alongside and says whether the committee's own
filed report was checked against our rows at all (`agrees` / `disagrees` / `not_checked`);
`first_payment_on` and `last_payment_on` describe the payments we hold and are **never** a
coverage period.

`committees[]` carries only committees for a **legislative** office; `other_office_committees`
counts confirmed committees for other offices that cover the requested year. This lets the
page acknowledge those campaigns without including their money in legislative totals.

503 means we hold no usable release, which is a fact about us and never a figure about a named
person.

### Campaign committees

#### `GET /api/v1/committees/{registration_number}/finance`

Shipped Aug 12 2026 ([#1442](https://github.com/alethical-org/alethical/issues/1442)), after
the Aug 3 audit — so the preamble's "verified present on Aug 3 2026" does not cover it.

Purpose:

- one campaign committee's money in and money out for one calendar year, keyed on Minnesota's
  registration number

**Why a committee and not a legislator.** A registration number identifies a committee on its
own, so nothing on this path waits on the human review in
[#1354](https://github.com/alethical-org/alethical/issues/1354) that decides which committee
belongs to which person. `legislator_campaign_committee` holds 0 rows in production (measured
12 Aug 2026); this endpoint is unaffected by that, which is what takes 4 roadmap stages off
that gate. A legislator's tab is this view with a confirmed name over it.

`registration_number` is text, never an integer. 283 of the numbers in the live release are
**negative** 11-digit values the Board assigns to local candidates it does not register, and
they are reachable only as the target of an independent expenditure.

`year` is **required** (`ge=2015, le=2100`, no default), for the same reason as the endpoint
above: a defaulted year silently answers about a different period than the caller meant.

[Issue 2126](https://github.com/alethical-org/alethical/issues/2126) separates the dated
record from the current ownership claim. `include_confirmation` defaults to `true`,
so older clients keep the complete mixed answer and its short cache window. The
frontend requests `?year=2025&include_confirmation=false`: that answer omits
`confirmed_for` and `current_claim_validated_at` and performs no confirmation lookup.
Only a successful anonymous `GET` of this explicit variant receives
the money window: `Cloudflare-CDN-Cache-Control: public, max-age=300,
stale-while-revalidate=86400, stale-if-error=604800` for Cloudflare, and
`Cache-Control: public, max-age=0, must-revalidate` (`MONEY_RECORDS_CACHE_CONTROL`) for
the browser, which keeps no copy of its own. An authorization header or a failed read cannot receive
that longer window. The path alone stays off `MONEY_RECORD_PATHS` because it also
serves the compatible mixed answer.

**No figure here is summed by the API layer.** Every total comes from
`alethical/pipeline/campaign_finance_reader.py` ([#1330](https://github.com/alethical-org/alethical/issues/1330)),
which is the single home for the source behaviours that make a plausible query silently wrong.
This endpoint adds what a page needs and a command-line reader does not: the current
ownership claim on the compatible mixed answer only, a per-block state instead of an
exception, what an empty answer
*means*, and independent spending aimed **at** the committee (a different question from the
reader's `independent_spending_by`, which is money the filer *spent*).

**Every itemized figure in `money_in` and `money_out` is a sum of rows, never a committee's
filed total.** Minnesota names a donor
only once their giving passes $200 in aggregate within a calendar year, so the listed payments
always add up to less than the committee reported raising — around 4 dollars in 10 go unnamed
on a typical filing (`docs/architecture/campaign-finance-system-design.md` §9.5). Every field
carries `itemized` in its own name and there is deliberately no field a client could mistake
for a grand total.

**Rule 12's second number is served, and it is live.** `money_in.reported_total` is what the
filer itself reported taking in, from its own filed report rather than from the download, with
`reported_through` naming the date it runs to. Show both; never add them together and never
reconcile them into one figure. Measured against production on Aug 12 2026: HRCC's 2025 is
$1,488,168.08 itemized against $1,747,196.69 reported, and Senator Lindsey Port's is $5,100.00
against $10,155.00 — the gap in each is legitimate small-donor money, not an error.
`reported_total` is `null` when no filings snapshot is published, and also for a
special-election filer whose second report series the Board's route does not return, because
§9.5 is explicit that those read "Not reported" rather than being compared.

**`confirmed_for` is the reverse of the legislator endpoint's `link_state`, added
[#1680](https://github.com/alethical-org/alethical/issues/1680).** It carries `legislator_id`,
`slug` and `full_name` where a **person** has confirmed this committee belongs to that member,
and `null` otherwise. In the dated-only variant both claim fields are absent. Never
derived: no score,
threshold or name match ever creates one, and a stored *rejection* answers `null`, exactly as
nobody having looked does, because a rejection is a decision about our own proposal and never a
reader-facing claim about the committee (§7). Since
[#1902](https://github.com/alethical-org/alethical/issues/1902) a **withdrawn** confirmation
answers `null` too, and for a third reason: a person confirmed it and later took it back, which
is stored with its day, its reason and its signature. Whether any page says so is a separate
question whose answer is currently no, so `null` still asserts none of the 3. At most one legislator can come back, and the
guarantee is the partial unique index on a confirmed registration number
(`uq_legislator_campaign_committee_confirmed_registration`) rather than anything in this layer.
That same index is what the lookup reads, so this costs one index scan and no schema change was
needed — the reverse direction was already stored and only unserved. `slug` travels with the id
because a profile's address is its slug, and the point of the field is carrying a reader from a
committee record to that member's money.

**`split` is served here too, identically**, from `legislator_finance.split_for_committee`.
Its 8 states, their counts, and the 2 rules that ride on them are tabled under
`GET /api/v1/legislators/{legislator_id}/campaign-finance` above rather than repeated, because
one drifting copy of that table is how the two surfaces would come to disagree about the same
committee. Read `split.state` before drawing any composition.

**`stated_by_kind` is the filed contribution schedule beside matching named cash, and is shared
by both committee-finance responses** ([issue 2144](https://github.com/alethical-org/alethical/issues/2144)).
It is present only for a candidate committee when the current contributions copy and current
filings copy have an agreeing stated-split verdict for the same committee and year, the filing
holds all 5 contribution lines, its coverage ends in that year at the verdict's matching cutoff,
and the filer has no special-election report series. Missing, unproved or unmapped input omits
the whole block; a blank source kind is never guessed to be `Other`.

The block carries `state`, `reported_through`, and `lines[]`. A `reported` block has 5 lines in
the filing's order. Each line carries `line_key`, `label_as_filed`, `stated_total`,
`itemized_cash_total`, and `difference`. Named cash includes only rows typed `Contribution` for
the same year, excludes rows marked `In-kind? Yes`, includes undated rows as the existing split
comparison does, and excludes dated rows after `reported_through`. A contribution row typed
`Candidate Committee` belongs to the party-unit line because Minnesota files those together.
`Self` belongs to Individuals, as the held 19492/2026 report records it on A1 - IND; only an
explicit `Other` belongs to the Other line. The block remains independent of whether the bulk
files name any payments for the committee, including an official zero with an agreeing check.
If any line's difference is negative, the block instead carries `state: sources_disagree` and
an empty `lines` list, so no unsupported line figure reaches a client.

**`name_connections` counts other candidate registrations under the same printed name**
([issue 2145](https://github.com/alethical-org/alethical/issues/2145)). Both committee-finance
response variants and each confirmed legislator committee carry the same block, scoped to
that committee and source calendar year. It does not depend on the filing-total checks:
this calculation uses only named rows from the held contributions copy, including older
years. It does not prove that matching names belong to the same person.

- `state` is `reported` when Individual-kind Contribution rows name at least 1 contributor.
  `year` is the requested year and `matching` is always `exact_printed_name`.
- `denominator` counts distinct printed names on those rows. `numerator` counts names also
  appearing on an Individual-kind Contribution row to at least 1 other registration whose
  `recipient_type` is `PCC`, in that same year and source copy. No case folding, trimming,
  initials matching or other normalization is applied. Cash and donated goods or services
  both count; other receipt types, donor kinds and recipient kinds do not.
- `distribution` always has 5 rows, with `other_committees` equal to `0`, `1`, `2`, `3`,
  and `4+`, plus `names`. Repeated payments to the same registration count once; the
  selected registration never counts as another committee. The buckets add to the
  denominator and all except `0` add to the numerator.
- `top_names` contains up to 5 objects with `name` and `other_committees`, ordered by
  descending count and then exact-name C ordering for reproducible ties. Names with zero
  other registrations remain eligible when fewer than 5 names have a positive count.
- With no matching names, `state` is `not_reported` for a year the contribution file covers,
  or `unavailable` for a year it does not. Both counts are null and both lists empty; neither
  state claims zero giving. A removed source copy raises the existing unavailable response.

No money figure, donor identity, recipient list, or cross-year total is returned. Existing
outer release identifiers and copy dates identify the source. The block does not combine
results for multiple confirmed committees. Future display must state the exact-spelling
method beside any counts; this server change adds no visible chart or ranking.

**`donor_states` reports Individual-kind contributions by state for 1 calendar year**
([issue 2146](https://github.com/alethical-org/alethical/issues/2146)). It is the same optional
block on both committee-finance responses and each confirmed legislator committee. It requires
a candidate filing, an agreeing stated-split check tied to both current source copies, matching
coverage year and cutoff, and no special-election report series. Missing or unusable reference data, or
unreadable cash inputs, omit the block; a missing reference never makes every donor “unknown”.

The block has `state: reported`, `year`, `rows[]`, `summary`, and `reference`:

- Each row has `state` (a 2-letter state/DC code, or `unknown`), `names` (distinct printed
  names), and `cash_total`. Rows are alphabetical with `unknown` last, including a zero
  unknown row when every location resolves.
- `summary` has `minnesota`, `other_states`, and `unknown`, each with `names` and
  `cash_total`. Cash partitions exactly. Names are distinct within each bucket, including
  across states in `other_states`; 1 spelling can occur in multiple buckets, so those name
  counts must not be added as a count of people.
- Only source rows typed `Individual` and `Contribution` in the requested source `Year`
  contribute. Names include donated goods or services; cash excludes their amounts. `Self`,
  lobbyists and other kinds do not enter this breakdown. Like the donor list, the scope is
  the bulk file's calendar year, including dated rows after a part-year report's cutoff.
  This is not a subtraction from the report's official total or a claim to reproduce it.
- `reference` carries `source_url`, `as_of` (the ZIP reference's quarter-end), `copied_at`,
  and `content_hash` (SHA-256 of the input file). No ZIP, contributor name, address or
  county code is served. Each committee's row and summary amounts retain the existing
  guard against adding 2 committees together.

The reference is a checked-in lookup table at `alethical/api/data/zip_states.json`, loaded once
per server process and refreshed by hand through a pull request. Run
`scripts/build_zip_state_reference.py` over the full national HUD ZIP-to-county workbook with
its actual quarter-end and copy time. The script validates ZIP and the county column
(`COUNTY` in the published description, `GEOID` in the downloaded 2026 Q2 workbook), every code,
and national state coverage, and records the input hash. The state-coverage check catches a
state-only extract; it does not prove every county row is present. The complete authenticated
workbook and real allocation check are required before a new reference is released. The spreadsheet reader is a declared
command dependency; API requests read only the resulting table. The command performs no network call,
database write or recurring refresh. A new file version takes effect with the server release.

A ZIP with counties in multiple states remains unknown, as does an unsupported jurisdiction.
The 2026 Q2 workbook also has 9 rows carrying only a 2-digit state code in `GEOID`;
their ZIPs remain unknown because those rows do not establish a county. Those codes are
not padded into county identifiers, and the accompanying mailing-state column does not
fill the gap. The [2026 Q2 reference check](../verification/2146-donor-state-reference.md)
records the complete source, its hash, every unassigned category and the real sample.
The lookup covers the 50 states and DC; it never assigns overseas military ZIPs the state of a
US sorting facility. HUD excludes PO-box-only ZIPs and cannot locate some other ZIPs, so unmatched
ZIPs remain unknown. The preferred mailing state and address ratios never decide a donor's state.
Donor input is trimmed first, and must match exactly 5 ASCII digits or a complete ZIP+4 form
(9 digits or 5 digits, a hyphen, then 4 digits). Missing, malformed, shorter and unmatched values
remain unknown; missing leading zeros are never supplied. Applying this dated reference to an
older contribution describes the filed ZIP through that reference, not historical residence.
[HUD's source description](https://www.huduser.gov/portal/datasets/usps_crosswalk.html)

**Read each block's `state` before its numbers:**

- `reported` — we hold itemized rows and the figures are real.
- `not_reported` — we hold none for this committee-year, in a year the download does cover.
  **Never render as 0.** Senator Omar Fateh's Senate committee (18488) is the live case: its
  2025 filing itemizes $2,300.00 that the bulk download does not carry, so a zero here would
  print "$0 raised" over a real filing.
- `unavailable` — a gap of ours, never a figure about the committee. Three ways to reach it,
  and the second and third were found by an adversarial review rather than by the first build:
  our copy of that download is stale; the download holds nothing at all for the year asked for;
  or a row in the committee's own set has a blank amount, so the total cannot be computed and is
  withheld rather than understated. Judged per dataset, because the 3 downloads are pruned
  independently — one stale download must not blank the other two, which is why this endpoint
  carries a state per block where the reader raises.

  Staleness itself is the reader's judgement, and it is sharper than a row check: each snapshot
  records the row count it published, so "published 583,152 rows and holds none now" is a
  replaced set, while "published 0" is a file that was legitimately empty. A release naming a
  snapshot that is no longer `loaded` is refused outright.

The year check matters most on `independent_spending`, because an empty answer there is a
published finding rather than a gap. The downloads reach 2015 to the present and this route
accepts years to 2100, so without it a request for 2027 reports "no independent spending was
reported about this committee" about a year nobody has filed for — and a page defaulting to
"this year" reaches 2027 on 1 January. Asked only when a committee's own rows come back empty,
so a populated request costs nothing extra.

**The whole request reads one instant of the database** (`SET TRANSACTION ISOLATION LEVEL
REPEATABLE READ`, issued as the first statement of the request's transaction). Resolving the
release once fixes *which* release is read; this fixes *whether its rows are still there* from
the first statement to the last. Without it, 2 publishes landing mid-request take the named
release's rows away halfway through, and money out reads "not reported" after money in has
already reported a figure — section H's exact forbidden case, arrived at by a race rather than
a bad query. Verified through production's Supabase transaction pooler on Aug 12 2026: the
default is `read committed`, the pin makes it `repeatable read`, and the next transaction on
that pooled connection is back to `read committed`, so it cannot leak into another reader's
request. It is a `SET TRANSACTION` statement rather than an engine or session setting for
exactly that reason — the same hazard that makes a session-level advisory lock unsafe in
`alethical/pipeline/campaign_finance.py`.

`money_in.itemized_contribution_total` counts only rows the source types `Contribution`,
compared case-insensitively and trimmed. The other 3 receipt types are real money the filing
carries on separate schedules — most often a candidate's loan to their own campaign — and are
returned under `other_receipts` with the source's own label rather than dropped or folded in.
A receipt label we do not recognise lands there too, so a changed spelling mislabels money
instead of inflating the headline figure. `state` here describes the **contribution figure
alone**: 218 committee-years in the live release hold receipts of which not one is a
contribution, and deciding this from "does the committee appear" would print $0 across all of
them.

`money_out.itemized_payment_total` sums **every** row whatever its `Type`, with the source's
own labels in `by_type`. In 2025 candidate committees filed 6,781 rows typed
`Campaign Expenditure` and none typed `General Expenditure` while party units filed 7,524 the
other way round, so any single-label filter reports a whole kind of filer as having spent
nothing. `unpaid_total` is a separate column of the filing and not a subset of the total: the
download's `Amount` is the filing's *total* column and a row can be unpaid.

`money_out.stated_spending_state` says whether this committee-year's own filed report was read
against the payment rows we hold, and it is answered separately from `stated_split_state`
because the 2 comparisons read different downloads and different schedules. Five values:
`agrees` is the only one that lets a page treat the itemized payment figure as checked;
`disagrees` means Minnesota's 2 publications state different amounts, and **unlike the split it
reaches a page as itself**, because money out prints both figures and no derived third one, so
there is nothing a disagreement could make false by subtraction; `not_checked` is Minnesota's
gap, `reader_unproven` is ours, and `not_run` means nobody has looked. None of the last 3 is a
pass. Read from `cf_stated_spending` and never computed while a page is drawn. Served on both
money-out routes, and both draw it in the same place
([#1650](https://github.com/alethical-org/alethical/issues/1650)).

`money_out.in_kind_total` is how much of that total was goods and services rather than money,
read off the payments file's own `In-kind?` column, and it is the money-out twin of
`split.named_in_kind_total` ([#1894](https://github.com/alethical-org/alethical/issues/1894)).
It is `null` in every state but `reported`, and a **measured `0`** under `reported`: that state
already means we hold the filer-year's payment rows, and every row in the live release carries
a `Yes` or a `No` with none blank, so "we hold the rows and none is in kind" is a measurement
rather than silence. Read anywhere else it would manufacture a zero out of an absent
filer-year, which is why `_in_kind_out` says so in its own docstring rather than trusting the
caller. Both money-out routes serve it, the committee endpoint and the legislator profile, and
on the profile it is tagged with its reporting committee like every other figure there, so 2 of
a person's committees cannot be added together.

`independent_spending` is money others spent supporting or opposing this committee, served by
[#1332](https://github.com/alethical-org/alethical/issues/1332)'s query
(`alethical/api/services/independent_spending.py`) with the registration number handed in
directly. It is the one block where a committee with no rows reads as a measured **0**: nobody
filed an independent expenditure about them at all, which is a finding rather than a gap.
**Not "none over $200".** That qualifier was here and was false: the $200 in
`.claude/rules/grounded-answers.md` rule 12 is a *donor's* yearly aggregate on the
**contributions** file and is not a floor on this one — 17,194 of this file's 41,130 rows are
under $200, 13,393 under $100, minimum $0.00 (measured 13 Aug 2026). So a surface may not
describe these figures as only the large payments.
It carries the same 3 figures as the legislator endpoint above, including
`direction_not_recorded` and `direction_not_recorded_payments`, because both pages read one query
rather than two — a figure surfacing on only one of them would leave the other with the silent
omission [#1454](https://github.com/alethical-org/alethical/issues/1454) closed. That the empty
answer here is a published finding is exactly why the blank-amount refusal matters most on this
block: a figure short by an unknown amount would read as a measured result about a named
organisation.

**No date on a figure is one this layer invented.** The period a total covers is
`reported_through`, the filing's own answer. Never derive a range from the span of the rows we
happen to hold: that approximates a fact the source states exactly, and a surface would show the
approximation as the period. Almost every Minnesota report runs from
1 January and a special-election filer's does not — filer 19223 reports from 11 July 2025 — so
no surface may hardcode 1 January either. `fetched_at` is when the published payment
files were copied. Both the committee and legislator finance responses also carry
`filings_copied_at`, a nullable ISO timestamp for the displayed committee-year.
The resolver uses that filing row’s `captured_at`, then the filer’s retained copy
time or the published snapshot’s fetch time when no row-specific time is held.
Legislator responses carry the exact date on each `committees[]` entry and supply
a shared top-level date only when all displayed timestamps agree. The UI may share
a visible Minnesota calendar date when those days agree; otherwise dates stay
beside their own committees. These date source copying, not receipt, coverage or
publication. A newer snapshot never refreshes an older retained record’s date.

`filing_schedule` describes the selected committee-year. Published candidate calendars
cover 2015–2027, with each year's actual office scope preserved. Historical
`on_the_ballot` and `not_on_the_ballot` states remain known after every printed deadline
has passed; their next-report fields are then null. A null upcoming date does not make
a copied calendar missing. A missing calendar, special election, and historical year
with no catalogued report remain separate unknown cases. Source copies, date checks
and the scope table are in [campaign-finance-calendars.md](../evidence/campaign-finance-calendars.md).

The dated figures resolve from **one** release id, returned as `release_id`. The
current confirmation is read independently of that release. Section H is
explicit that re-resolving per query can pair one day's income with another day's spending.

- **404** — this registration number appears in neither the register we hold nor any
  dataset of the current release. A registered committee with no money rows receives
  200 with each block's own absence state. This is a statement about our copies,
  so no client may phrase a 404 as "no such committee".
- **503** — no usable release at all. Also a fact about us.

The committee screen and its first HTML response use the dated-only variant, keyed by
registration number and year. They read the current confirmation separately, keyed only
by registration number. The full committee payments address needs only dated finance
and its first 50 payment rows, with no confirmation request.

#### `GET /api/v1/committees/{registration_number}/confirmation`

The current ownership answer for 1 registration number, added for
[issue 2126](https://github.com/alethical-org/alethical/issues/2126). It has no year
parameter or financial-release dependency and does not read financial records.
Its detail response contains `registration_number`, `current_claim_validated_at` and
`confirmed_for`. The latter is either explicit `null` or the complete existing object:
`legislator_id`, `slug`, `full_name` and `checked`. `checked` is `null` when no stored
basis exists; otherwise it contains `checked_on`, `name_evidence`, `register_verdict`
and `party_agreement`.

A successful `null` means no current confirmation is held for that number. It
does not distinguish an unreviewed proposal, a rejection or a withdrawal, and is not
a finding that the committee does not exist. A failed lookup remains a failed read,
never a successful `null`. Anonymous successful reads retain `PUBLIC_CACHE_CONTROL`
(`public, max-age=60, stale-while-revalidate=300`).

The 4 conceptual current reads are this confirmation, legislator campaign finance,
campaign-finance name search and campaign-finance summary. The default mixed finance
answer is a compatibility alias carrying the same current confirmation, so it also
keeps the short window. Dated finance has no current-claim clock to renew.
The 20-minute end-to-end deadline is unchanged; its arithmetic and partial-read
behavior are in [page-load-performance-decisions.md](../operations/page-load-performance-decisions.md).

#### `GET /api/v1/committees/{registration_number}/payments`

Shipped Aug 12 2026 ([#1331](https://github.com/alethical-org/alethical/issues/1331)), served by
`alethical/api/services/campaign_finance_payments.py`.

Purpose:

- the individual payments behind the figures above, one direction per request:
  `direction=received` (who paid this committee), `direction=made` (who it paid),
  `direction=independent` (what others spent about it), or `direction=independent_by`
  (what it spent about others)

  **The last 2 read the same rows of the same file, keyed 2 ways, and their absence
  readings differ on purpose.** One independent-expenditure row is simultaneously the
  spender's outgoing spending and the affected committee's incoming, so
  `independent_payments_about` and `independent_payments_by`
  (`alethical/api/services/campaign_finance_payments.py`) differ only in which
  registration number they key on, and neither writes its own query. But no rows for the
  `independent` direction is close to a finding — nobody filed an independent expenditure
  about this committee — while no rows for `independent_by` is silence, because a filer
  that spent nothing independently and one we hold no rows for are indistinguishable
  (`.claude/rules/grounded-answers.md` rule 12). Only the `finance` endpoint's
  `independent_spending` block reports a measured zero, and only in the about-direction.

  `independent` is not named `independent_about`, which would be the guessable name.
  It shipped first and this API serves a public site, so it is left alone rather than
  renamed for symmetry ([#1901](https://github.com/alethical-org/alethical/issues/1901)).

  Measured on the live release: 250 registration numbers appear as a spender, and **72 of
  them are in no filer register we hold**, so a spender found in this file does not imply
  a committee page exists for it.

**This endpoint returns no total of any kind, and that is the design.** Every figure a surface
may print comes from the `finance` endpoint above, where
`alethical/pipeline/campaign_finance_reader.py` enforces the source's traps once. What this adds
is rows, each with its own amount, its own date, its own label in the source's own words, and a
`record_number` that traces it to one line of one dated download. So the traps cannot bite here:
no receipt type is filtered out and no expenditure label is either, because there is no figure
for a dropped row to fall out of.

`year` is **optional** here, unlike on `finance`, and its absence means every year the download
holds (2015 to 2026 today). The reason the two differ: a figure without a period is a wrong
number, while a payment carries its own date and reads honestly in a list spanning years — and a
donor's payments are not confined to one year, which is the whole point of the reverse direction
below.

**A `received` row carries its own location: `contributor_zip` and `contributor_state`.**
`contributor_zip` is the contributions download's own ZIP column printed exactly as filed —
never padded to 5 digits, never trimmed, never repaired — so a reader can tell the record's
`553` from our own error. `contributor_state` is the 2-letter state that ZIP resolves to through
`alethical/api/services/zip_state_reference.py`, and is `null` for a missing, malformed,
unmatched or ambiguous ZIP, which states what we cannot say rather than guessing a location.
The normalization the lookup performs belongs to the lookup and never rewrites the printed ZIP.
Neither field carries a city, a street address or any contact detail, and the reference's own
ZIP table stays inside the service. **A client tells an absent key from a null one**, because
Cloudflare holds these rows with `max-age=300, stale-while-revalidate=86400`, and until a
publish clears its copies, one taken before the columns shipped stays reusable for a day: `contributor_zip: null` is a filing with no ZIP, and
no key at all is a copy that can say nothing. The aggregate `donor_states` block on the `finance`
endpoint reads the same reference and still carries no ZIP at all, because it speaks for a
state rather than for a payment.

`linkable_registration_numbers` lists the counterparty numbers on this page that this release
also holds as a filer, and **only those may be rendered as links.** Contribution rows carry a
number for a lobbyist as readily as for a party unit: all 912 distinct numbers arriving on rows
typed `Lobbyist` in the live release appear nowhere as a committee's registration number, so a
client linking every number it is handed would produce a wrong link rather than a dead one. The
check is against the rows we hold rather than against the contributor-type column, because that
column is not a reliable sorter either — 11 of 521 `Political Committee/Fund` numbers resolve
nowhere.

#### `GET /api/v1/campaign-finance/payments-under-name`

Shipped Aug 12 2026 ([#1331](https://github.com/alethical-org/alethical/issues/1331)). The
reverse direction: every payment recorded under exactly one printed name.

`name` is matched **character for character**. No trimming, no case folding, no initial matching,
no fuzzy anything, and the reason is measured rather than cautious. The live release holds
"Messinger, Alida" (121 payments to 39 committees), "Messinger, Alida R" (10 to 6) and
"Messinger, Alida Rockefelle" (4 to 1) as 3 separate strings, and it also holds
"Messinger, William Frye" beside "Messinger, Wiiiam Frey" — so any rule loose enough to join the
first three joins those two as well.
`docs/architecture/campaign-finance-system-design.md` §5 (Identity) is the governing rule: a
person, an employer and a vendor carry no identifier in Minnesota's data, so the printed string
is the whole of the key. **A client labels the result with the string it asked for and never with
a person**, and never says it is everything that person gave.

`role` picks the column:

- `contributor` — who money came from. Each row names the committee that received it, and those
  numbers are all linkable, because these are those committees' own filings.
- `vendor` — a supplier a committee paid, from the expenditures download.
- `independent_vendor` — a supplier paid out of independent spending. **A separate role on
  purpose.** 491 independent-expenditure rows share a spender, vendor, amount and date with an
  expenditures row (and 166 the reverse), and whether those are one payment filed twice or two
  payments that coincide is not established — so the 2 downloads are 2 answers and a client
  cannot add them by accident.
- `employer` — payments whose donor typed this string in the employer box. That column is free
  text holding statuses and occupations as much as employers: its 4 commonest values are
  "Not Employed" (67,342 rows), "Retired" (36,517), "Self employed Retired" (16,788) and "Lawyer"
  (9,276), and 87,419 rows carry nothing at all. **Never present it as a company's giving or as a
  count of its employees.**

**Both endpoints use a detail envelope rather than a collection envelope, deliberately.** `state`
decides whether `payments` may be read at all, and the 3 values are the 3 different facts an
empty list can be: `reported`, `not_reported` (we hold none — **never a zero**, and under a name
it means only that this spelling matched nothing), and `unavailable` (our copy of that download
is stale, or it does not reach the year asked for). A top-level `data: []` invites a client to
render the list without reading the state, which is
`.claude/rules/grounded-answers.md` rule 12's missing-versus-zero failure arriving through the
envelope. So `state` is a sibling of `payments`, and the paging keys keep the names and the place
this document's offset contract already gives them: `page.limit`, `page.offset`, `page.has_more`,
with `limit + 1` fetched and a deterministic tie-breaker.

That tie-breaker is the row's date and then its `record_number`, and it may **never** be the
row's contents: 15,786 contribution rows in the live release are content-identical to at least
one other, in 6,464 groups, and one group holds 119 identical rows. Nothing deduplicates, and
`record_number` is a citation into one dated file rather than a stable id a client may store
(§4.2). `release_id` comes back on every page so a client can see when a later page came from a
different day's data.

- **200 with `state: "not_reported"`** on the name route — no row carries this exact spelling.
  Deliberately not a 404: the Board's directory decides whether a *committee* exists and nothing
  decides whether a *person* does, so all we know is that the string matched nothing.
- **404 on the committee route** — this registration number appears in no dataset of the current
  release, resolved with the same `find_committee` the `finance` route uses so the 2 cannot
  disagree about whether a committee exists. Without it an unknown number reads as
  `not_reported`, which invents a committee and then reports its silence: the reader sees no rows
  either way and cannot tell the 2 apart. Live case, found by an automated review: `30161`
  circulates as "Alliance for a Better MN" and is in no dataset of the release (the Alliance's
  committees are 41360 and 80024). The 404 is a statement about **our records**, never about the
  Board's. A **stale** release does not 404, because denying a committee's existence on the
  strength of our own pruning is the same failure one level up; it reads `unavailable`.
- **422** — a `direction` or `role` we do not serve, never a silent fallback to a different
  question.
- **503** — no usable release at all. A fact about us.

**Both are wired now.** The committee route draws
`/money/committees/{slug}/payments` (#1331), and the name route draws
`/money/payments?name=…&role=…` ([#1780](https://github.com/alethical-org/alethical/issues/1780)),
reached by opening a name from the search results page. That page passes `role` back exactly as
the search served it, uses no `year`, and never prints a total across the rows — which is why
`total_payments` staying `null` here costs it nothing: it says how many rows it is showing and
that more are filed, never "of N".

#### `GET /api/v1/committees/{registration_number}/notices?year=…`

The detail response pins `release_id` and `contributions_snapshot_id` to the exact
contributions copy used to match notices. A matched payment’s `record_number` belongs
only to that copy. Clients must verify both pins before locating it in a later payment
response; a reused row number from another release is not evidence of a match.

#### `GET /api/v1/campaign-finance/outside-spending`

Shipped Sep 2026 ([#1945](https://github.com/alethical-org/alethical/issues/1945)). The
outside-spending record, one subject at a time: what the `/money/outside-spending` page and the
committee page's "Spent about them" / "Spent by them" tabs read. Outside spending is money a group
that is not the candidate's campaign spends to support or oppose a committee, from the
independent-expenditures download; the law requires it to be made without the candidate's
cooperation, so a row is what a group spent, never what a campaign received.

Three views over the same rows, chosen by the filter, and every view is **one subject**:

- no filter — the file as a whole;
- `spender=<registration number>` — one group's own rows;
- `about=<registration number>` — the rows filed about one committee. Both together is one
  subject narrowed by the other side. `year` narrows any of them to the file's own `Year` column.

`figures` are that subject's sums and counts, and nothing sets 2 subjects side by side: the state
publishes no date saying when a report arrived, so we cannot tell whether one group's year is
finished and another's has barely started (`docs/architecture/campaign-finance-system-design.md`
§7). The 3 direction figures — `supporting_*`, `opposing_*`, `direction_not_recorded_*` — partition
`row_count`, so no row can fall between them; `in_kind_count` counts inside them, not beside them.
**Every money field is `null` when `rows_missing_an_amount` is not 0**, because `sum` skips a
blank while `count(*)` counts it and a short total would read as complete (#1454); the counts
stay. `committee_count` and `spender_count` are counts of distinct names, keyed on the number
where a row carries one. **Nothing here is ever added to the ordinary expenditures total**: 491
rows of this file share a spender, vendor, amount and date with an expenditure row, and whether
that is one payment filed twice is not established.

Each row carries what the file states and nothing inferred: spender and number, the committee
spent about and its number, `direction` normalised to the profile's 3 values beside
`direction_as_filed`, purpose, vendor, type, `in_kind`, its own date, year, amount and unpaid
part. A blank purpose or vendor arrives as `null`, because the page prints its own words for a
blank rather than a dash. For each number 2 booleans: `*_linkable` (this release holds a page for
it — the Board's register we hold, or its own contributions or expenditures) and `*_in_register`
(the Board's register we hold lists it). Measured on the live release, 3 Sep 2026: 250 distinct
spenders, 178 in the register and 249 linkable; 1,131 distinct committees spent about, 340 of them
linkable nowhere, 283 of those under a negative number the Board assigns local candidates.
**A name whose number resolves nowhere is still served, as the filing prints it** — dropping it
would shrink the record and linking it would invent a page.

`about` and `spender` come back as subject blocks: the register's name where it lists the number
(else the file's), kind, office and district where the register carries them, both booleans, and
`confirmed_member` only where a person confirmed whose committee it is
(`legislator_finance.confirmed_member_for_committee`). A confirmation adds a name; it changes no
figure.

`sort=newest` (default) pages by the row's own date; `sort=largest` pages largest first, which is
honest inside one subject and only there. `page` is 1-based over `page.size` = 50 rows;
`page.total_rows` counts every matching row with the same filter, and is `null` on any page that
is not `reported`.

`group_by=spender`, with both `about` and `year`, returns every `groups` entry for that
committee-year instead of `rows` and `page`: 1 per spender and filed direction, keyed on the
spender's registration number, or on the exact filed name where the row carries none
(`grouping_basis`). Each group carries `amount`, the net of its signed payments (a refund counts
against it), and `amount_state` under the shared total rule: `incomplete` when any payment amount
is missing (it takes precedence), `incomplete_period` when neither every payment date nor every
filed year is held, otherwise `reported`; `amount` is `null` unless `reported`. Each group also
carries its own rows' `first_paid_on`, `last_paid_on`, `undated_count`, `first_year` and
`last_year`, so a page labels it with its own period. Withheld amounts sort after every shown
one. The direction figures gain `*_spender_count`.

- **200 with `state: "reported"`** — rows and figures are real.
- **200 with `state: "not_reported"`** — the file holds no row for this subject and year.
  **Never a zero**: a group that spent nothing and a report that has not arrived look the same.
- **200 with `state: "unavailable"`** — our own gap: the release's rows were replaced under this
  read, or the download does not reach the year asked for.
- **404** — the number is in neither our copy of the Board's register nor this file, under
  either column. A statement about our records.
- **422** — a `sort` we do not serve, or a `page` below 1.
- **503** — no usable release at all.

#### `GET /api/v1/campaign-finance/summary`

Shipped Aug 19 2026. What the `/money` landing page opens with: 3 counted blocks and 2 dates,
for the lane cards, the confirmation sentence and the "files last copied" line drawn in
[campaign-money-section-guide.md](../product-onboarding/campaign-money-section-guide.md).

Purpose:

- how many filers Minnesota's register holds, in total and per register kind
- how many sitting members have a committee a person has confirmed is theirs, out of how many
  are sitting
- when each copy of Minnesota's data was last taken

No parameters. **No amount of any kind is served**, so no total summed across members or filers
can reach a lane card (`.claude/rules/grounded-answers.md` rule 12, and
`docs/architecture/campaign-finance-system-design.md` §7, which forbids ranking members whose
filing calendars differ).

**Every figure is counted at read time.** A pasted count is how that page once said 1,336
registered filers on a day the register held 1,603
([#1661](https://github.com/alethical-org/alethical/issues/1661)), so `filer_count` and
`by_kind` are one grouped count over `cf_filer` in the published snapshot.

**Three blocks, 3 states, deliberately not one state for the response.** They read 3
independent things — the Board's register, our own confirmation log, and the 3 bulk downloads —
and one missing piece must not blank the other 2 lanes, the same per-block rule
`/committees/{registration_number}/finance` follows.

- `register` — `state`, `filer_count`, `by_kind` (all 3 of `candidate_committee`, `party_unit`,
  `political_committee_or_fund`, including a kind counting 0, which is a measured zero because
  the register is loaded whole per snapshot), `as_of`, `snapshot_id`, `reason`.
- `legislator_committee_confirmations` — `state`, `confirmed_member_count`,
  `sitting_member_count`, `newest_confirmation_at`, `reason`. **The only figure on the product
  that speaks about the whole set**; every per-member surface speaks about that member alone.
  `sitting_member_count` is filtered exactly as `legislator_directory_stmt` filters the
  `/legislators` directory this lane opens, so the 2 cannot describe different populations; it
  counts people once each, which differs from the directory's row count only if a member holds 2
  current service periods in one session. Rejected links are stored in the same table and are
  deliberately not counted: "we looked and it is not theirs" is not a confirmed committee.
  Withdrawn ones are stored there too and are not counted either, for a different reason -- the
  confirmation existed and was taken back (§5.1 of
  `docs/architecture/campaign-finance-system-design.md`, What counts as a confirmed match) --
  and no query needed changing for that, because the withdrawal moves the row's own `decision`.
- `freshness` — `downloads_fetched_at` (the landing's "files last copied" date,
  [#861](https://github.com/alethical-org/alethical/issues/861)), `register_fetched_at`,
  `release_id`. Two runs, copied on the same day today and still 2 sources, so one date does not
  stand in for both. Neither is the period any money covers: every period ends earlier. Both are
  normalized to UTC, because Postgres returns a `timestamptz` in the session's own timezone and
  an unnormalized read names the wrong **day** for any run that finished in the small hours.

**A count we could not compute is `null`, never 0**, with the block's `reason` naming which of
our gaps it was: `no_filings_snapshot` (no register loaded at all), `rows_replaced` (the
snapshot we resolved has been replaced under this read, which its rows survive exactly one
further publish), `no_current_legislative_session`. A **0 confirmed** is served as `0`, because
the confirmation log is ours and its emptiness is a fact we know.

**No 503**, unlike the committee routes: a missing download release only empties the freshness
dates, and an explicit `null` beside a `reason` cannot be read as a zero.

#### `GET /api/v1/campaign-finance/filings`

Shipped Aug 19 2026. The landing's "filings as they arrive" list.

Purpose:

- the filed reports we hold with the latest periods, newest period end first, each carrying its
  filer's name, the report, and the period it covers

`limit` (default 10, max 100) and `offset`. **There is no sort parameter and no row carries an
amount**: 5 rows with 5 dollar figures is a ranking whether anyone sorted it or not, and these
rows are why it would mislead — 2 periods can end 20 Jul 2026 while 2 more end 31 Dec 2025,
nearly 7 months earlier.

**`ordered_by` is served because the order is a mix, and it names which mix.** A row carries the
day the Board received the report where the report's own document states one and `null` where it
does not, and rows sort by that date where there is one and by `period_end` where there is not
([#1670](https://github.com/alethical-org/alethical/issues/1670)). `ordered_by` is
`filed_date_then_period_end` whenever any row in the filtered set carries a date and `period_end`
when none does, computed over the identical filter the rows use rather than hardcoded, so the
served name always describes the set the caller is paging through.

**Where the date comes from, and why most rows have none.** The Board's report catalogue serves
17 fields per report and no filing date among them
(`docs/architecture/campaign-finance-system-design.md` §9.6), so it cannot be loaded with the
catalogue. It is printed inside the report document, on its own line, as
`Received by the Board July 24, 2026`, and is read by
`scripts/backfill_campaign_finance_filed_dates.py` after a catalogue load. Measured 31 Aug 2026
on a 54-report sample spanning 2021 to 2026: all 9 sampled 2021 reports and 5 of 9 sampled 2022
ones came back as the HTML page §9.4 measures at 30,424 bytes, and 2 of the 38 served documents
were scans `pypdf` reads as 0 lines. So `null` is the ordinary answer, it never means the report
was unfiled, and **a client must print no filed date at all on a null row** — a period end
relabelled as a filing date would be a fabricated fact about a named committee, which is why the
substitution is pinned by
`test_the_feed_never_dates_a_report_from_the_period_it_covers`
(`alethical/tests/test_campaign_finance_landing_reads.py`) rather than left to review.

**Ranking uses the period end as a fallback; display never does.** The order is
`COALESCE(filed_date, cut_off_date) DESC`, not `filed_date DESC NULLS LAST`: sinking every
undated row below every dated one would drop a 2026 report whose document is an unreadable scan
below dated reports from 2023, at the top of a feed of the newest filings. A report is always
received after its period closes **except when it is not** — a terminating committee files its final
report at termination, and 7 of the 3,735 dated reports are received before their period ends, every
one of them a terminated filer (measured 31 Aug 2026). So the period end is *usually* the earliest
its filing can have been, which is enough to place an undated row and not enough to assert as an
invariant. Using it to place a row invents nothing either way. The served `filed_date` stays `null`, which is the whole
difference between ranking and claiming.

**Only reports somebody actually filed.** The catalogue is a schedule: it lists a report from the
moment its filing period opens, filed or not, and 7 of the 1,261 catalogued 2026 pre-primary
reports were unfiled when the filing-calendars module measured them. An unfiled report carries no
amendment record while every filed one carries at least `['0']` (§9.6), so rows with no amendment
record are excluded — which also drops genuinely filed 2002–2007 reports whose amendment record
the catalogue does not serve, the safe direction on a list of the newest filings. Rows with no
period end are excluded too, since nothing orders them and no row can be drawn from them.

**And only periods that have ended**, with the cutoff served as `periods_ended_on_or_before`.
Measured on production on 19 Aug 2026: the 5 newest rows were 2026 year-end reports covering
"1 Jan – 31 Dec 2026", 7 such rows in all. Those are real filings — a terminating committee files
its final report at termination rather than waiting for the period to close, and Paul Novotny's is
the measured case (`docs/architecture/campaign-finance-system-design.md` §9.8) — but a list of the
newest filings whose top row covers 4 months of the future reads as an error or as a claim about
money nobody has raised. The cutoff was originally the missing filing date's fault — with no
filing date, "newest" could only mean the latest period, and an unfinished period outranks every
finished one. It still holds for the rows that carry no filing date, which is most of them, so
the cutoff is unchanged; a filed report whose period has not ended is still listed on the
committee's own page, where it is that committee's newest filing rather than noise at the top of
a feed.

Each row: `registration_number`, `filer_name`, `filer_kind`, `report_name`, `report_type`,
`filing_year`, `period_end`, `period_start`, `period_start_source`, `filed_date`,
`special_election`, `amendment_count`, `effective_amendment_index`.

**`period_start` is `null` on many rows and that is a designed state**, not a gap: the row then
reads "covers through {period_end}". §7 forbids hardcoding 1 January, so a start is served only
where one of the Board's own transcribed disclosure calendars prints it against that period end
(`period_start_source: "board_calendar"`, from `CALENDARS` in
`alethical/pipeline/campaign_finance_filing_calendars.py`), and never for a filer with a
special-election report that year — filer 19223's 2025 period opens 11 July (§9.5).
The 2015–2027 calendars supply their printed starts, including the previous year's
annual report shown on each calendar. An end absent from those sources, or with
conflicting starts, still carries no start.

`state` decides whether `filings` may be read: `reported` means the rows are real, `unavailable`
with a `reason` means `no_filings_snapshot` or `rows_replaced`. An empty list is never a claim
that nobody has filed. `page` keeps this document's offset contract (`limit`, `offset`,
`has_more`, with `limit + 1` fetched), **plus `total`**
([#1677](https://github.com/alethical-org/alethical/issues/1677)) — counted over the identical
filter the rows use, the same 4 exclusions and the same ended-periods cutoff, from one predicate
built once and handed to both, so the number and the list can never describe different sets. It
is `null` whenever the state is not `reported`, never 0. Without it, 5 rows beginning "100 Percent
Future Fund" read as a shortlist of the newest or the biggest, which these rows do not claim: over
1,200 filers share the period end of 20 July 2026, so the list is one enormous tie broken
alphabetically.

**And `newest_period`, which is where the only counts that may be printed beside a period live.**
It carries `period_end`, `filing_count` and `committee_count` together, never a bare number,
because a count is meaningless without the period it counts for
(`.claude/rules/grounded-answers.md` rule 12: every total states the period it covers). Measured
on production 20 Aug 2026: **1,203** filings, from **1,203** committees, carry the newest period
end of 20 Jul 2026, against `page.total`'s **33,612**. `page.total` is honest about a different
question — the whole set the rows page through, across every period — so **nothing from `page`
may appear in a sentence about "this period"**; `page.total` there would overstate one period
28-fold on a public page.

**`committee_count` is what a "N committees filed for this period" sentence needs; `filing_count`
counts documents.** A committee reaches 2 rows for one period end by filing 2 different reports
that close the same day, and a count of documents is then larger than a count of committees while
looking identical to it. **Amendments are not that case** — a report's whole amendment list is
folded onto its single catalogue row as `amendment_count` and `effective_amendment_index`
(`alethical/pipeline/campaign_finance_filings.py`), so an amended report is one row however many
times it was amended, and the 367 of 1,005 catalogued reports carrying an amendment inflate
neither count. The 2 are identical on every period measured — 1,203 each on the newest, and no
divergence across 3,000 filings in the 25 next-newest periods — and they are served apart anyway,
because "identical on every period measured" is not "cannot differ" and only one of them is what
the sentence claims.

**20 Jul 2026 is a deadline all 3 filer kinds share**, so a sentence naming that period does not
silently speak for filers on another calendar: all 1,203 rows are the same report, the *2026
Pre-Primary Report*, filed by 473 committees and funds, 435 candidate committees and 295 party
units. Measured for this period, not a rule about every period — filer kinds do file to different
calendars (§7), so a surface naming a period must not assume the next one is shared. #1677's acceptance criterion ("the count must describe exactly the set
the rows come from") and its example sentence ("N committees filed for this period") pull apart
on this data, and serving both counts is what satisfies each without either wearing the other's
label. The rows themselves are not narrowed to one period: paging past row 1,203 leaves 20 July
2026 and enters 2025, so the feed can still page into the history.

Counted over the filter rather than read off the returned rows, and therefore identical at every
offset: the newest period's filings run far past the end of any page, so a count taken from the
rows on screen would be a count of the page wearing the period's name, and would shrink as a
reader paged.

#### `GET /api/v1/campaign-finance/committees`

Shipped Aug 19 2026. Screen A of the money section's lists: the whole register.

Purpose:

- every filer registered to raise or spend money in Minnesota state politics — 1,603 on the
  live register — ordered by the name as filed, A to Z, unless `sort` asks for the other order

`kind` (one of `candidate_committee`, `party_unit`, `political_committee_or_fund`), `q`,
`sort` (one of `name`, the default, or `registration`), `limit` (default 25, max 100) and
`offset`. **No row carries an amount and no parameter sorts by one, ever**: these filers file to
different calendars, so 2 dollar figures side by side would set one period against another rather
than compare money (`.claude/rules/grounded-answers.md` rule 12, and
`docs/architecture/campaign-finance-system-design.md` §7). Money lives on each committee's own
page, where the period it belongs to is stated.

**`sort` offers only name and registration number.** `name` is the filed name, A to Z, and is what
an address with no `sort` gets, so nothing that does not ask is changed. `registration` is the
Board's registration number, ascending **in numeric order**: the column is text, so 9999 comes
before 10000 here although the text would put it after. A value that is not all digits reads as no
number and goes after every numeric one, and 2 spellings of one number (`007`, `7`) fall back to
their text. Each order is a total order: names are unique within a snapshot (0 duplicates in the
live register's 1,603 rows) and a registration number is the table's key, so `limit` and `offset`
page through either without repeating or skipping a filer. `q`, `kind` and all 3 totals behave
the same under both. Any other value, including a value that would sort by money, answers 422
rather than falling back to the name order. The answer adds no key: `ordered_by` is `name` or
`registration_number`, whichever order the page came back in, on every state including
`unavailable`. `sort` is part of the address, so the shared cache keeps one copy per order
(`docs/operations/api-cdn-setup.md`, the default key carries the query string verbatim); an
address that writes `sort=name` out is a second copy of the same bytes as one that omits it.

**`kind` offers 3 values because the register holds 3.** That is the Board's own shape, not
something our loader dropped: the directory is 3 separate lists, and independent-expenditure
committees, ballot-question committees and political funds all arrive on one of them carrying no
type marker at all (§9.7). A client must not offer a finer filter
([#1661](https://github.com/alethical-org/alethical/issues/1661)).

Each row: `registration_number`, `name`, `kind`, `sub_type`, `office`, `district`, `is_closed`,
`termination_date`.

**`sub_type` is the finer kind, as the Board's own code and never as a label.** It is the only
signal that a ballot-question committee exists at all, and it is read from the download release
rather than the register — 493 of the 526 registered committees and funds carry one. It is served
because the committee page already reads the same field (as `entity_sub_type` on
`/committees/{registration_number}/finance`): without it the same filer would read "Political
committee or fund" on this list and "Ballot question committee" on its own page, and a reader who
noticed would trust neither. **The label is derived in exactly one place** —
`committeeEyebrow` in `apps/frontend/src/lib/committeeMoneyShared.ts`, which the committee page ships —
so the 2 surfaces cannot diverge, and a second expansion written in the API would be that
divergence rather than a guard against it. Only the 8 documented codes are served: 6 naming a
finer kind of committee or fund (`PC`, `PF`, `IEC`, `IEF`, `BC`, `BF`) and 2 naming which layer of
a party a party unit is (`CAU`, `SPU`, below). `PCN`, `PFN` and `BCN` are documented nowhere by
the Board or by us, so they arrive as `null` rather than as a code somebody might expand, as do
the 33 registered filers with no money row anywhere. A client shows the register's own kind for
every `null`.

**`office` and `district` are `null` on most rows, and that is the register, not a gap.** A
candidate row carries office, district and party; a party-unit row and a committee-or-fund row
carry a name, a number and 2 dates. Measured on the live register: 778 of 1,603 rows carry an
office and **0 party units carry one**. The design draws "Party unit · Ramsey County", and that
geography is legible only inside the printed name — #1661 rules that reading it out of the name
is a mapping a person confirms rather than a column we hold, so nothing derives one and a party
unit's meta line is the kind alone.

**A party unit's layer: Minnesota recognises 7 and publishes 2.** `sub_type` is where both of
them live — `CAU` a legislative caucus, `SPU` a state party committee — on 10 of the 299
registered party units. Each reading rests on the whole population rather than a sample: all 4
`CAU` filers are Minnesota's 4 legislative caucuses (20006 DFL House Caucus, 20011 DFL Senate
Caucus, 20010 HRCC, 20013 Senate Victory Fund) and all 6 `SPU` filers are a party's own state
committee (20003 MN DFL, 20008 Republican Party of Minn, 40858 Libertarian, 20905 Legal Marijuana
Now, 20839 Grassroots-Legalize Cannabis, 20711 Forward Independence). Neither code can land on
anything else: 0 of the 1,304 registered candidate committees and committees-or-funds carry
either one, and 0 registration numbers absent from the register do.

**The other 289 read `null`, and that means Minnesota publishes no layer — not that our loader
missed one.** 285 of the 289 have money rows in the live release and the Board leaves the
sub-type column blank on **all 66,486** of those rows; the remaining 4 have no money row at all.
So congressional-district, county, legislative-district, municipal and precinct party units have
no published layer, and the honest line for them is the register's own word, "Party unit".

**A client must not fill that gap from the filer's name.** 21 registered filers are named exactly
`Nth Congressional District <party>`, and **3 of the 21 are political committees or funds rather
than party units** — 20733 and 20726, the Green Party's 4th and 5th district organisations, and
41427. A layer read off a name would publish our reading of an organisation in the Board's voice
and would already be wrong about 3 named political organisations
(`.claude/rules/grounded-answers.md` rule 3). Measured read-only against release
`3f2bdf90-a4e3-4cf2-b8f1-6024167da680` and register snapshot
`9cd121a0-4fd2-467e-b4a4-5c3c600febfb` on 26 Aug 2026, and pinned by
`test_a_party_units_layer_is_served_where_the_board_publishes_one` and
`test_the_other_five_party_layers_are_null_and_never_read_from_the_name`
(`alethical/tests/test_campaign_finance_lists_and_search.py`).

**Two totals, deliberately.** `page.total` counts the filter the rows came from, so "showing 8 of
778 candidate committees" is true of the list on screen; `register_total` counts the whole
register, so the lane card can say 1,603 whatever filter is applied. A single total would make one
of those 2 sentences false. `by_kind` is unfiltered for the same reason: the 3 filter chips label
themselves from it, and counts that moved when a filter was applied would read as the filter
having found fewer of a kind than exist.

`q` is the screen's "find a committee by name" box: case-insensitive containment of exactly what
was typed, and **no closest-spelling suggestion of any kind** (see the search endpoint below for
why). `%` and `_` are escaped, so typing one searches for that character.

**Two copies of Minnesota's data sit behind one response, and both are named.** The rows come from
the register snapshot (`snapshot_id`, `as_of`); only `sub_type` comes from the download release
(`release_id`). No release held means every `sub_type` is `null` and nothing else changes — a gap
in one source must never read as an absence in the other, so there is no 503 here.

`state` is `unavailable` with a `reason` of `no_filings_snapshot` or `rows_replaced` when the
register cannot be read. An empty list is never a claim that Minnesota registers nobody.

#### `GET /api/v1/campaign-finance/races`

The read behind the `/money/races` page
([#1954](https://github.com/alethical-org/alethical/issues/1954)): every candidate committee,
grouped by the office and district it registered for.

Purpose:

- one list of contests — "House District 12A · 3 candidate committees", "Governor · statewide ·
  28 candidate committees" — with each contest's committees beneath it, each carrying its own 2
  money-in figures and their own dates

`year` (required, 2015 or later) and `office` (optional, one of the register's own office values;
an office the register does not hold yields no contests rather than an error). **There is no sort
parameter, in either direction, and the response names its order** as `ordered_by:
district_then_name`: office (the 2 chambers, then the statewide offices, then the courts), then
the district read the way a person reads it (2 before 10, 12A before 12B; a statewide office has
no district and comes first in its office), then the filed name A to Z. Print no total and still
sort biggest-first, and the page becomes the ranking `.claude/rules/grounded-answers.md` rule 12
forbids; the page prints the order so a reader is never left inferring one from the amounts.

**A contest carries `committee_count` and no key anywhere in it is a sum.** A person can hold a
House committee and a Senate committee at once, and money moved between them is a `Contribution`
reported by both ([#1663](https://github.com/alethical-org/alethical/issues/1663)), so a figure
added across committees counts it twice. Every amount the service builds is a `CommitteeAmount`
tagged with the committee that reported it (`alethical/api/services/committee_amount.py`), so
adding 2 of them raises instead of answering, and
`alethical/tests/test_campaign_finance_races.py` walks every key of the response for a
cross-committee total and asserts that no `sort` or `order` parameter changes a byte of it.

**The contest is a grouping Minnesota already made.** The register gives every candidate committee
an office and most of them a district, with no person-checked link involved, so challengers are in
the list from the register alone; nothing here reads `legislator_campaign_committee`. A candidate
row with no office is not served (0 on the live register); a party unit or a committee-or-fund is
never a contest.

Each committee: `registration_number`, `name`, `is_closed`, `termination_date`, and the same 2
figures the committee page's money-in card shows, each with its own dates:

- `reported_total`, the filer's own reported contribution total for the year, with
  `reported_through` (the period end read off the filing) and `reported_period_start` (the start
  the Board's own transcribed calendars print against that end, `null` where none does — never an
  assumed 1 January, §7). Kept only when the period end falls inside `year` and never for a
  special-election filer-year, the same 2 guards as the committee page. `null` where no filing
  speaks for the year, and a page prints the words "Not reported", never a zero.
- `named`, the download's `Contribution` rows for that filer-year: `state` (`reported`,
  `not_reported` when the download covers the year and holds no row for this committee,
  `unavailable` when we hold nothing for the year or hold a row we cannot add up), `total`,
  `payments`, `first_payment_on`, `last_payment_on`.

`periods_differ` on a contest is `true` when 2 or more of its committees' reported totals cover
different periods, so the page says so above the rows rather than setting one period silently
against another. A contest with 1 dated figure and 1 missing figure has 1 period and reads
`false`.

`election` on a contest is `{stage, date}` from `candidate_election` only when exactly 1
election we hold records for, in the year asked for, has a ballot record (`candidate_record`)
whose exact official title names this House or Senate seat ("State Representative District
12A", "State Senator District 41"; `candidate_catalogue.legislative_seat`). Otherwise it is
`null`: no ballot record for the seat in that year, more than 1 election, a title in any other
form, or any office other than a House or Senate seat. The register holds no election type or
date, and a date is never inferred from the year. `election` describes the seat's ballot, not
each committee: a contest lists every register committee for the seat, including any whose
candidate is not on that ballot. `stage` is the election's own, so a special race printed on a
general-election ballot reads `general`. Coverage is partial: on 3 Nov 2026 the 2026 general
ballot we hold listed 22 of the register's 134 House seats and 20 Senate seats, and the only
elections we held records for were the 2026 and 2024 general elections.

`fetched_at` is when the download release behind `named` was copied from the Board: the one labelled freshness date the page prints (rule 12). `offices` lists every office on the register with its committee count, unfiltered whatever
`office` is asked for, so the chips label themselves from it and a count never looks like the
filter found fewer than exist. `committee_count` is the register's whole candidate count;
`contest_count` is the number of contests served.

**Two copies of Minnesota's data sit behind one response, and both are named.** The contests, the
reported totals and their dates come from the filings snapshot (`snapshot_id`, `as_of`); only
`named` comes from the download release (`release_id`). No release held means every `named` reads
`unavailable` and nothing else changes. `state` is `unavailable` with a `reason` of
`no_filings_snapshot` or `rows_replaced` when the register cannot be read, and the list is empty:
never a claim that Minnesota registers no candidates.

#### `GET /api/v1/campaign-finance/search`

Shipped Aug 19 2026. Screen B, and the money section's front door.

Purpose:

- one typed name matched against sitting legislators, the register, and the names payments were
  filed under, grouped by what each result **is**

`q` (required) and `limit` (default 10, max 50).

**The match is exactly what was typed, and there is no did-you-mean here or anywhere downstream.**
Case-insensitive containment, nothing else: no closest spelling, no similarity score, no nearest
match on an empty result. This is a measurement rather than caution — 178 registered filer names
sit a single character apart from another registered name, and **every one of those pairs is a
different organisation**, the Green Party and the Republican Party of the same district among them
(#1661). A correction on this data does not fix a typo; it silently hands a reader one
organisation's money under another's name, with nothing on screen that could tell them.

**7 groups, always all 7, always in the same order**, even when a group is empty — so a client
can never read a missing group as "no matches" when it meant "we did not look":

| group | what it holds |
|---|---|
| `people` | the 200 sitting legislators, **and only them** |
| `committees` | the register, the one group whose rows carry an identifier that survives a name change |
| `gave` | distinct contributor names, with how many payments carry each |
| `got_paid` | distinct vendor names from the expenditures download |
| `got_paid_independent` | distinct vendor names from the independent-expenditures download |
| `lobbyists` | current registered lobbyists, matched on their filed name, with registration number and distinct principal count |
| `principals` | distinct entity IDs from both lobbying files, using the spending file's name where held; otherwise the active list's printed name |

**A person is a result only where we hold a record of them beyond these filings.** Everyone else
who appears on a filing resolves to what they filed, because a page about a donor would be a page
about a *spelling* that still looks like a page about a human being
(`docs/architecture/campaign-finance-system-design.md` §5).

**The 2 expenditure files are 2 groups and their counts are never added.** 491 rows of the
independent file share a spender, vendor, amount and date with an expenditures row; whether that
is one payment filed twice or two payments that coincide is not established, so a combined count
would resolve it by inventing payments.

**The employer column is deliberately not searched and has no group.** Its 4 commonest values in
the live release are "Not Employed" (67,342 rows), "Retired" (36,517), "Self employed Retired"
(16,788) and "Lawyer" (9,276) — a search for "retired" returning a result row would present a
status as an entity somebody could open.

**Counts are exact to `counted_up_to` and `null` beyond it**, with `at_least` saying how far the
count got. A broad query genuinely matches thousands of names, and a capped number printed as a
total is a fabricated fact in the largest type on the page
(`.claude/rules/grounded-answers.md` rule 11). `null` beside an `at_least` is the honest shape, and
it is not the same as 0. Each name row's `payment_count` is a count of records, never an amount,
and is never added across groups.

**A query shorter than `min_query_length` (3) is a served state, not an error**: `unavailable`
with `query_too_short`, so the page says "type at least 3 characters" rather than claiming nothing
was found. The floor is the index's: a trigram index cannot answer a 2-character query, so below it
the read would fall back to scanning all 583,152 contribution rows.

`as_of` and `snapshot_id` name the register copy; `release_id` names the download release the
3 name groups were read from. A missing release empties those 3 groups with `no_release` while the
register and the legislators still answer.

The 2 lobbying groups use the same literal, case-insensitive name containment. They
have separate counts and `lobbying_release_id` / `lobbying_copied_at` provenance.
A missing lobbying release leaves those groups `unavailable` without changing the
other 5. A principal result carries `linkable`, `state`, its own
`latest_reported_year`, and `source_latest_year` for the complete spending file's
coverage. An ID found only in the active list has `state: no_spending_rows`, no
reported year and no link. The number, not a similar name, establishes a link.

### Lobbying

All 5 routes below use the ordinary `DetailResponse` envelope. One repeatable-read
database view pins one published pair of files. The shared fields are `release_id`,
`copied_at`, and `sources` containing `expenditures` and `lobbyists` source URLs.
`copied_at` is the completion of the run that copied both files, including an
unchanged spending file. If either complete row set is unavailable, the pair is
`unavailable`; a failed read is never an empty-result claim.

No response includes a street, city, state, ZIP, telephone or email field. Source
amounts remain decimal strings, or `null` for blank. A source `.0000` is zero.
The lobbyist directory also computes a guarded annual sum of matching campaign
donations across recipients. No route combines years, donors or principal spending.
The current active list establishes registration today, never a past employment
relationship.

#### `GET /api/v1/lobbying/summary`

`registered_lobbyists` counts distinct registration numbers today.
`principals_reporting` counts distinct spending-file entity IDs in
`latest_reported_year`, the newest year with any of the 6 amount fields present.
A row with all 6 blank does not count. `first_year` and `last_year` describe the
held spending rows, separately from the newest reported year. Counts and years
are `null` when the pair is unavailable.

#### `GET /api/v1/lobbying/principals` and `GET /api/v1/lobbying/lobbyists`

Both accept `q` (optional, at most 200 characters), `limit` (1 to 50, default 50)
and `offset` (0 or more). They return the whole matching `total` before paging,
`limit`, `offset`, `has_more`, `q` and `matched_on`. A typed name uses
`words_in_the_filed_name` with literal parts in either order. Filing-scope lobbyist
lookups use `name_or_registration_number`. The principals directory defaults to
alphabetical order by filed name, with the source number breaking ties.

The principals list counts distinct entity IDs across both files. It prefers the
newest spending row's name; an ID found only in the active list stays plain text
with `state: no_spending_rows` and `linkable: false`. Each row's
`latest_reported_year` is its own newest nonblank spending year. The response's
year names the spending file's coverage. Lobbyist rows carry their registration
number, filed and formatted names, and a count of distinct current principal IDs.

For a selected spending year, a principal's report status depends on the number
of held report rows, not whether the amount is numeric. One row is `reported`,
including a blank amount (`null`); no row is `not_reported`; multiple rows remain
`ambiguous`. A numeric zero stays zero. The Alethical.AI directory displays these as
Amount not given, No spending report available, and an ambiguous-report notice,
respectively, keeping the selected year visible.

Without a scope the lobbyists route also accepts `year` (2015 through the last completed calendar
year in America/Chicago) and `sort` (`name`, `donations_desc`, `donations_asc`,
defaulting to `donations_desc` for existing API consumers). The lobbying group of the campaign-finance name search asks for `name`.
It echoes `requested_year` and `sort`. `donations` carries `state`, selected `year`,
`available_years`, campaign `release_id`, `copied_at`, `source_url` and
`eligible_count` for the whole current name search. Years offered have at least
1 supported amount for the current roster; the latest is the default. Each row
adds `donation_amount` (decimal string or null) and `donation_state` (`reported`,
`no_records`, `unavailable`). Missing values sort last in either dollar order;
name and registration break ties. Ordering precedes pagination. A requested
unsupported completed year is retained. Source absence never means no gifts.

With `scope=filing` the current filing year is selectable. Omit the year to cover
all years. `sort=documented` compares verified totals and separately marked
partial amounts from available records before paging. Missing amounts sort last.
The count of partial amounts is separate from the count of verified totals.
The public directory explicitly requests this sort by default. It validates the
response against the requested filters and page before caching. Both sites show
the largest recorded recipient amounts first on profiles with partial amounts marked.
See [lobbyist contributions](../product-onboarding/lobbying-guide.md#lobbyist-contributions)
for source checks and aggregation rules.
The lobbyist detail response remains all years; its page filters those rows to
the selected year without computing a new amount.

#### `GET /api/v1/lobbying/principals/{entity_id}`

`name` comes from the spending file's newest row. `latest_reported_year` belongs
to this entity; `source_latest_year` belongs to the whole spending file.

- `spending`: `state` and `rows`, newest year first. Each row has `year`,
  `record_number`, `total_spent`, `puc_lobbying_amount`,
  `general_lobbying_amount`, `legislative_lobbying_amount`,
  `administrative_lobbying_amount` and `mgu_lobbying_amount`.
- `lobbyists`: `state`, whole distinct-registration `total` and current rows with
  registration number, filed/formatted name, `principal_name_as_listed` and
  `principal_name_differs`. The latter compares the printed principal names
  character for character; it does not overwrite either spelling.

No spending rows gives `state: no_spending_rows` and no invented principal name.
No active lobbyist gives that section `not_reported`. These are separate sections.

#### `GET /api/v1/lobbying/lobbyists/{registration_number}`

The path requires a positive numeric registration number. An absent positive
number gives `not_registered_today`, even when past donations exist. Zero and
non-numeric values are rejected; blank registrations cannot become one person.

- `principals`: current rows in source order, with whole distinct-ID `total`,
  entity ID, printed name, `spending_name`, position, `state` and `linkable`.
  An unresolved ID stays `no_spending_rows` and unlinked.
- `contributions`: every row in the published campaign-finance release with
  `contrib_type: Lobbyist`, `receipt_type: Contribution`, and that exact
  `contrib_reg_num`. It groups years newest first, then the receiving committee's
  registration number. Each committee carries the newest row's name, its register
  `kind`, `recipient_type`, linkability and payment count. Payment rows preserve
  filed contributor name, employer, amount, date, in-kind fields and record number.
  Repeated rows remain payments. No subtotal is added.

The contribution section has its own `release_id`, `copied_at` and `source_url`.
The lobbying copy date must never imply that the older contribution file was
recopied. A missing contribution release gives `unavailable`; a held file with no
matching donations gives `not_reported`. Whole payment and committee counts appear
before any client-side cap. Where the donation's typed name differs from the
active list under the same registration number, both names remain available.

### Districts and Lookup

#### `GET /api/v1/districts`

Purpose:

- district lookup by code if needed by clients

#### `GET /api/v1/districts/{district_id}`

Purpose:

- district detail

#### `GET /api/v1/districts/{district_id}/legislators`

Purpose:

- current legislators for a known district

Filters:

- `session`

#### `POST /api/v1/representative-lookups`

Purpose:

- find my legislator by full street address or pinned map location

Request body:

```json
{
  "address_text": "75 Rev Dr Martin Luther King Jr Blvd, Saint Paul, MN"
}
```

Pinned location request body:

```json
{
  "latitude": 44.9537,
  "longitude": -93.09
}
```

Chosen suggestion request body, for a choice marked `requires_location_check`:

```json
{
  "selected_address": "350 5th Street South, Minneapolis, MN 55415",
  "latitude": 44.9774,
  "longitude": -93.2657
}
```

Response:

- normalized place
- input mode used for lookup
- resolved districts
- current house and senate legislators

Rationale:

- this is a noun resource, not an RPC verb endpoint
- POST is appropriate because the lookup payload can be structured and may exceed simple query-string ergonomics
- map-pin lookup should bypass address geocoding and resolve districts directly from latitude and longitude
- address lookup first asks the US Census for the address as typed; if it finds nothing, punctuation-free Minnesota input is split into house, street, city, state, and ZIP before Census retries the house and street with Minnesota
- each address source gets 2 short retries after 0.2s and 0.6s for timeouts, connection failures, and `408`/`425`/`5xx` responses; a Census outage then uses the Minnesota address-point source instead of ending the lookup immediately
- the parser ignores commas, periods, repeated spaces, common street abbreviations, and full street endings found in Minnesota's official address list; `St`, `Mt`, and `Ft` city forms are normalized for ranking
- if Census finds nothing or stays unavailable, the backend asks Minnesota's public statewide address-point list using only the exact house number and street name; it tries an exact street first, then allows 1 added, missing, changed, or swapped character only in a word with at least 5 characters
- exact ZIP and close city matches rank official results, while the supplied street type and direction break remaining ties; equally close addresses become choices, and an incomplete state result list is refused rather than guessed
- an exact state answer that reports omitted rows is asked again at the service's 2,000-row maximum; if it is still cut short the lookup fails as a source error (`AddressPointsIncomplete`) instead of claiming a unique address
- rows printing the same address keep every distinct official point (`conflicting_points`); the lookup continues only when every point has the same single House, Senate and congressional answer from the stored maps (a point on a shared border has none), and otherwise returns `404` `representative-lookup-ambiguous-location`; an unreadable district map is a `502` source failure, never a disagreement
- a `selected_address` request re-reads that printed address from Minnesota's current address points before districts: 1 current point is used even if it moved; several points sharing districts use the one nearest the submitted point; points in different districts return the ambiguous-location answer; a missing, capped or failed check runs the normal address lookup on the printed address, so the submitted point never decides districts
- House, Senate, and Congress are read from the Minnesota Legislative Coordinating Commission's official 2022 boundary files stored with the backend, including the May 26, 2023 legislative corrections; a person's precise point is not sent to the commission during a lookup
- single-digit House and Senate numbers from that map are padded before the saved district lookup (`4A`/`4` becomes `04A`/`04`), matching the official records instead of falsely reporting no address match
- each database round trip adds to every search, so the House and Senate districts are read in 1 query, each member's district, chamber and person are joined into the member query, and both freshness dates are read in 1 query; `test_representative_lookup_reads_the_database_in_few_statements` holds a found lookup to 9 statements
- the bundled map is refused unless it has all 134 House and 67 Senate district codes and valid shapes; each returned shape must cover the selected point, and the smaller browser copy is made only after that check
- the browser shares identical requests already in progress and reuses a successful result for 60s; the API still allows 10 lookup requests per public IP in 60s and returns the remaining wait in `Retry-After` when the limit is reached

#### `POST /api/v1/address-suggestions`

Purpose:

- complete a partial Minnesota street address before a legislator lookup

Request body:

```json
{
  "address_text": "3040 Ex"
}
```

Response:

- up to 5 unique active addresses from Minnesota's official statewide address points
- the full official address and its latitude and longitude for each choice
- `requires_location_check`, true when the choice came from the public copy below or its printed address carries more than 1 official point; the same field appears on `address_choices` from a lookup

Rationale:

- suggestions start only after an exact house number plus 2 street-name characters, or
  1 digit for a numbered street
- the state request contains the house number and street-name prefix, not the city or ZIP;
  supplied city and ZIP text rank the returned choices inside Alethical
- state and active status are filtered locally to reduce source-query work; if the source
  reports omitted rows, retry the original state-and-active-filtered query before returning
  suggestions
- Census, Minnesota address-point and MyBallot requests share 1 thread-local connection
  pool (`public_source_session`) without cookies, credentials, environment proxies or
  saved passwords, including across redirects; each caller keeps its own timeout,
  redirect and streaming settings, MyBallot redirects stay refused, and no
  address/query result cache is added
- choosing an unmarked suggestion gives the existing representative lookup its official
  point, so the reader does not need a second click or another geocoding request; a
  marked choice sends `selected_address`, the exact shown text including any typed
  apartment or ZIP+4, with its point so the server checks current records first; the
  browser starts that same request early when the reader points at, presses or arrows
  to the row (at most 2 rows per typed address, shared with the pick, skipped when the
  browser asks to save data or reports a slow connection)
- an optional public copy (`alethical/api/services/address_suggestion_index.py`) can
  answer suggestions without a source request; it is off unless
  `ALETHICAL_ADDRESS_SUGGESTION_INDEX_ENABLED` is set, refreshes every 12 hours, expires
  24 hours after its download, and returns nothing (so the live source answers) when
  missing, expired, damaged, over 5,000 rows or without a usable match; activation is in
  [deployment.md § Address suggestion copy activation](../operations/deployment.md#address-suggestion-copy-activation)
- the endpoint has its own 60-requests-per-public-IP-per-60-seconds limit, separate from
  the 10 full representative lookups

### Cross-Entity Search

#### `GET /api/v1/search`

Purpose:

- one search bar across bills and legislators

Filters:

- `q`
- `types=bills,legislators`
- `session`
- `limit`

Response:

- grouped results by resource type
- `bill_total`: the exact number of bills matching the same query and session before
  the result limit, including 0 for a genuine empty match; null when bills were not
  requested. This is separate from `/bills`, which already returns `page.total`.

### Grounded Ask

Both routes are public and real, and both were missing from this document until the Aug 3 2026
audit — even though `alethical/api/routers/ask.py` is named in the `describes:` comment at the
top. That made the product's flagship surface the largest gap here.

#### `POST /api/v1/ask`

Purpose:

- the one-shot grounded answer: classify the question, retrieve, synthesize, and return an answer
  that carries citations or refuses

Contract, invariants, and answer-page states live in
`docs/product-onboarding/grounded-ask-spec.md`; the cite-or-refuse rule it must satisfy is
`.claude/rules/grounded-answers.md` rule 1.

#### `GET /api/v1/ask/suggestions/{bill_id}/{suggestion_index}`

Purpose:

- return an existing saved answer for one of a bill's public suggested questions without
  classifying, generating, or saving anything on a miss

Contract:

- the path carries only the public bill key and suggestion position; question text is rejected
- a hit rebuilds the current question, bill card, vote count, source date, session, and cited-section
  availability around the saved prose, citations, and coverage in one self-contained response
- a hit is publicly cacheable for 60 seconds; a miss returns `404` with `Cache-Control: no-store`
- a reader-written question never enters this GET path

#### `POST /api/v1/ask/classify`

Purpose:

- routing only — which intent a question resolves to, without producing an answer

### Contact

#### `POST /api/v1/contact`

Purpose:

- accept a public Contact us message and deliver it to `ask@alethical.com`, with the writer's address as reply-to; no email goes to the address the writer typed

Contract:

- name and phone are optional; email, subject, and message are required and checked by the server
- 1 request identity covers the email, so retrying a lost response does not create duplicates
- success means the email provider accepted the message; disabled delivery, a refused or incomplete provider reply, or a used-up daily cap returns `503`
- requests are limited separately from Ask and address lookups, per connection address reported by Railway's network rather than by request headers
- at most 40 contact emails a day across all callers by default (`ALETHICAL_CONTACT_EMAILS_PER_DAY`), counted in process memory per UTC day; a retry with the same request identity counts once
- message text is never written to the Alethical database or logs
- on the free plan, accepted messages trigger 1 warning to `ask@alethical.com` at 80%, 90%, and 95% of daily or monthly capacity
- warning failures never turn an already accepted contact message into a failed form submission
- delivery logs keep only the request id, status, short provider error name, safe key-shape checks, and acceptance result

### Policy Areas

#### `GET /api/v1/policy-areas`

Purpose:

- the issue list with a live bill count each, backing the bill-search issue pills
  (`docs/product-onboarding/bill-search-screen-spec.md`, Filters — Policy area)

Real, and undocumented here until the Aug 3 2026 audit.

### Site measurements

#### `GET /api/v1/site-metrics?version=2`

Returns combined action and creation counts for 7-day and 30-day periods ending at the
last completed UTC hour, plus equal-length previous periods. `history` states when each
measurement began and whether each window is complete; incomplete previous totals are
`null`. `totalsSinceStart` contains anonymous creation counts through the same completed
hour. `readers` contains current local-account and follow counts at `fetchedAt`, not
lifetime signup or creation totals. Team and test accounts are excluded at collection
time for actions and creation totals, and at read time for current account and follow counts.
The default `version=1` keeps the narrower response contract for existing clients.
This GET requires current administrator access and returns `Cache-Control: private, no-store`.

#### `GET /api/v1/site-metrics/accounts`

Returns counts of surviving reader accounts using their original Supabase signup dates,
including accounts that have not confirmed their email or made a local account record.
Deleted, banned, anonymous, deactivated, team, and test accounts are excluded. Linked
sign-in records count as 1 account, dated by their earliest included Supabase record.
The 7-day and 30-day comparisons end at the last completed UTC hour; current totals
include the unfinished hour through `asOf`. Deletion can reduce a past period's count.
The response contains counts and definitions, never account records. Source failure is
`503`, not zero. Both measurement GET routes require current administrator access and
return `Cache-Control: private, no-store`.

#### `POST /api/v1/site-metrics/events`

Accepts only a fixed action name and an optional per-action UUID4 `eventId`; the body is
limited to 512 bytes and extra fields are rejected. A sign-in token lets the server
exclude team, test, and deactivated accounts. No token is required for anonymous use.
`site_metric_event` holds an action kind and time, without account or search text.
`site_metric_receipt` holds only the retry key and expiry, and counts that key once for
24 hours. A later receipt-bearing request removes expired keys. The key is per action,
not per reader or visit, and a rejected duplicate returns the same `204` as a new action.

Anonymous hourly creation totals hold only the creation kind, hour, and count. New local
accounts, bill follows, and committee follows increment them in the same transaction as
the saved row. Updating an existing follow or retrying a completed save does not increment
them. Removing a follow or account leaves these totals intact. Recording-start markers
hold only a measurement name and time; missing history is not reconstructed from the
records that remain. See [How Site Metrics works](../product-onboarding/traffic-guide.md).

## Authenticated User API

### Measurement collection permission

#### `GET /api/v1/site-metrics/collection`

Requires a valid bearer token and returns the server's team-and-test exclusion decision.
The response is `private, no-store`. It grants no administrator access. A caller-supplied
account ID cannot determine eligibility; the web host's `/api/traffic-collection` route
returns `410` so a client using that route must reload.

### Pending signed-out actions

#### `POST /api/v1/pending-actions`

Creates a random, short-lived reference for a signed-out Track press. The request contains
`action: "track_bill"`, `bill_id`, and a checked internal `return_path`. The response returns
the opaque reference and expiration time. The raw reference is never stored, the row is not
attached to an account, and creation is limited per internet address.

#### `POST /api/v1/me/pending-actions/complete`

After sign-in, atomically saves the tracked bill and consumes the reference. A used or expired
reference returns `410 pending-action-unavailable`. A failed save rolls back both changes so a
safe retry remains possible.

### Current User

#### `GET /api/v1/me`

Purpose:

- signed-in user profile, feature flags, and defaults

`data.is_admin` is an optional boolean menu hint derived from the verified Supabase
subject, the server's administrator identifier list, and current database eligibility
for an exact confirmed administrator email. `null` means the optional database read
failed; older servers may omit the field. Both cases use the existing
`GET /api/v1/admin/access` fallback. The hint stays with the current in-memory profile
and does not grant data access. Every private endpoint still performs its fresh
administrator authorization check.

### Tracked Bills

#### `GET /api/v1/me/tracked-bills`

Purpose:

- tracked bills screen

The shipped endpoint returns **every** bill the user tracks, in one page, newest-tracked first (`tracked_bills_stmt` in `alethical/db/models.py` orders by `tracked_bill.created_at DESC, id DESC`). The order stays stable as the Legislature acts. A bill the reader saved appears whether or not we have written its AI summary yet ([#1007](https://github.com/alethical-org/alethical/issues/1007)). Search and browse also include held bills without summaries.

"What changed since you last looked" is no longer a gap here — it shipped as [#1009](https://github.com/alethical-org/alethical/issues/1009), but as a client-side grouping rather than a server-side order. The response is unchanged; the frontend compares each bill's own actions against the reader's previous visit (`changesSince` in `apps/frontend/src/lib/billDetail.ts`) and groups the page itself. The one piece the server owns is the comparison point, below.

Filters (**planned, none built yet** — the shipped endpoint takes no query parameters):

- `sort` — would follow the `/bills` values (`relevance` / `latest_action` / `progress` / `introduced`), not the `updated_at|latest_action_at` sketched here
- `limit`
- `cursor`

#### `POST /api/v1/me/tracked-bills/viewed`

Purpose:

- give the tracked-bills screen its comparison point for "what moved since you last looked"

Takes no body. Returns the user's **previous** visit and advances the mark to now in one call:

```json
{
  "previous_viewed_at": "2026-03-12T14:00:00+00:00",
  "viewed_at": "2026-08-05T17:33:31+00:00"
}
```

`previous_viewed_at` is `null` for a user with no recorded visit — their first look, which the page states as such rather than reporting every bill as having just moved.

Read and advance are deliberately one call. Split into a GET and a PUT they could interleave — two tabs opening at once, or a retry — and hand the second caller a mark the first had just written, which reads on screen as "nothing has moved". The client asks once per browser session and holds the answer in `sessionStorage`, so reloading the page does not erase what changed.

Backed by `user_account.tracked_bills_last_viewed_at` (alembic `0025`), a column of its own. `user_account.last_identity_linked_at` cannot serve because it records when the account most recently gained a sign-in identity, never when someone looked at their tracked list.

##### Before you add a SECOND surface that shows "what moved"

Written down in advance because the signed-in homepage is designed to carry a "Session watch" card using the same change blocks, and because the first mistake here is invisible in review. Decided Aug 2026 between the sessions that built #1009 and the homepage design; nothing below is built yet.

**Only the tracked list may advance the mark.** A surface showing a _subset_ must read without advancing. The homepage card shows up to two bills; if a glance at it moved the mark for the whole set, a reader with six moved bills would see two and the other four would never be reported — information loss dressed as a feature.

**The trap: a missing comparison point currently reads as "first visit", which renders as "nothing moved".** `readHeldLastVisit` (`apps/frontend/src/lib/trackedBillsLastVisit.ts`) is pure and never triggers the POST, so it is safe to call — but on a cold load with nothing held it returns `null`, `lastVisitDate(null)` returns `null`, and `groupTrackedBillsByChange` reads a null comparison point as a first visit and puts **every bill in the unchanged group**. So a card doing the obvious `lastVisitDate(readHeldLastVisit(userId))` would state that nothing had moved on a session where six bills had. Every individual line of that is correct, which is why it would pass review. **A second surface needs a third condition — "we have not asked yet" — that renders neither a change nor an absence.**

**The read-only path is two things** (#1034 part 1, [#1035](https://github.com/alethical-org/alethical/pull/1035)). `GET /api/v1/me/tracked-bills/last-viewed` returns the mark without touching it; **and** the client holds two facts apart: the comparison point (shared, written by whichever surface asks first) and an advanced-this-session flag (written only by the tracked list), both in `apps/frontend/src/lib/trackedBillsLastVisit.ts`. One held value meaning both "here is the comparison point" and "this session has already advanced the mark" would let a homepage that loaded first make the tracked list skip its POST, so the mark would never advance again for that browser session.

**The two hooks keep SEPARATE React Query keys, and that is load-bearing.** `useTrackedBillsLastVisit` advances; `useLastVisitWithoutAdvancing` does not. Given one shared key the same bug returns a layer up: both cache with `staleTime: Infinity`, so the homepage's cached read satisfies the tracked page and its write never runs. The state the two surfaces share is the module-level hold, never the query cache.

**The window is deliberately allowed to grow without bound.** Someone who only ever glances at the homepage never advances the mark, so their "since your last visit" window keeps widening and eventually reports months of activity. That is honest — they genuinely have not looked at the list — and it is the choice that can never lose a change. The alternative, a homepage glance advancing the mark for the bills it showed, needs a mark per tracked bill rather than one per user: much larger, and it can drop a change. Recorded as a decision, not a default.

#### `PUT /api/v1/me/tracked-bills/{bill_id}`

Purpose:

- idempotently start tracking a bill

Request body:

```json
{
  "alerts_enabled": true,
  "note": "optional note"
}
```

#### `PATCH /api/v1/me/tracked-bills/{bill_id}`

Purpose:

- update note or alerts setting

#### `DELETE /api/v1/me/tracked-bills/{bill_id}`

Purpose:

- stop tracking a bill

### Followed committees

A signed-in reader can follow a campaign committee from its money page ([#1943](https://github.com/alethical-org/alethical/issues/1943)). A follow is a bookmark: one row in `tracked_committee` (alembic `0051`) holding the reader and the Board's registration number, with no alerts flag, no note and no "what moved" mark. Nothing reads these rows to notify anybody, and the Tracked page lists them under their own heading, outside the bills' moved / no-change grouping, because nothing computes whether a committee changed.

#### `GET /api/v1/me/tracked-committees`

Every committee the reader follows, in one page, newest-followed first (`created_at DESC, id DESC`, the same stable order as tracked bills). Each row carries `registration_number`, `tracked_at`, the register's entry for the number (`state`, `kind`, `name`, `office`, `district`, `termination_date`, via `register_entry`) and the download's own `committee_name` / `entity_type` / `entity_sub_type` where the current release names the committee. A number in neither place still lists, with every descriptive field null: the reader saved it, and dropping it silently is the [#1007](https://github.com/alethical-org/alethical/issues/1007) failure.

#### `PUT /api/v1/me/tracked-committees/{registration_number}`

Idempotently follow a committee. Takes no body. `404` for a registration number that is in neither the register we hold nor any dataset of the current release, the same 2 places `/committees/{n}/finance` reads, so a number with no committee page cannot be followed either.

#### `DELETE /api/v1/me/tracked-committees/{registration_number}`

Stop following. `204` whether or not the committee was followed.

### Saved Places

#### `GET /api/v1/me/saved-places`

#### `POST /api/v1/me/saved-places`

#### `PATCH /api/v1/me/saved-places/{place_id}`

#### `DELETE /api/v1/me/saved-places/{place_id}`

Purpose:

- persist home, work, or district contexts

### Notification Preferences

#### `GET /api/v1/me/notification-preferences`

#### `PUT /api/v1/me/notification-preferences/{channel}`

Purpose:

- store a user's per-channel notification preference. Storing one is all that happens: no
  channel delivers anything yet ([#36](https://github.com/alethical-org/alethical/issues/36)),
  so a preference set here changes nothing a user receives.

#### `GET /api/v1/me/notification-events` — **NOT BUILT**

Purpose:

- user notification history

The `NotificationEvent` model and a writer service (`alethical/api/services/notifications.py`)
both exist, but **no event has ever been recorded and none can be** — the writer has no
caller outside its own tests, and it compares a column (`Bill.current_status_code`) that is
NULL on all 10,517 production bills, so it returns empty on every call. Production holds 0
rows. Nothing can read them back over HTTP either. Story 7 below depends on this route and
was marked "Status: pass" regardless. Both faults and the fix are in
`docs/product-onboarding/tracked-bill-notifications-spec.md` §1.1-§1.2 and are being closed
by [#1048](https://github.com/alethical-org/alethical/issues/1048).

### Chat

#### `GET /api/v1/me/chat-sessions`

Purpose:

- chat session list

#### `POST /api/v1/me/chat-sessions`

Purpose:

- create a new chat session

Request body:

```json
{
  "title": "Jobs omnibus",
  "subject_bill_id": "94-2025-SF1832"
}
```

#### `GET /api/v1/me/chat-sessions/{chat_session_id}`

Purpose:

- session metadata and recent messages

#### `GET /api/v1/me/chat-sessions/{chat_session_id}/messages`

Purpose:

- paginated chat transcript

#### `POST /api/v1/me/chat-sessions/{chat_session_id}/messages`

Purpose:

- send a user message and receive a grounded assistant answer

Request body:

```json
{
  "content": "What does this bill do for workforce development?",
  "stream": false
}
```

Response:

- assistant message
- citations
- retrieval metadata summary

Streaming option:

- support SSE when `Accept: text/event-stream` is sent — **NOT BUILT.** There is no
  `StreamingResponse` or `text/event-stream` handling anywhere in `alethical/api/`.
  `ChatMessageCreateRequest.stream` exists in the schema but `create_chat_message()` never reads
  it, so the field is dead and a client setting it gets an ordinary buffered reply.

## Administrator API

#### `GET /api/v1/admin/site-metrics?version=2`

Serves the private `/admin/metrics` report with `Cache-Control: private, no-store`.
`require_admin` requires a configured Supabase subject, a fresh confirmed exact permitted
email, and a currently eligible provider account with no deactivated linked local account.
The collection-exclusion list does not grant access. A signed-in non-administrator receives
`403`; a missing sign-in receives `401`.

The report combines account, activity, and operations measurements without reader-level
activity records. `operations.corpus.legislators` counts all stored people, including
former members. `operations.corpus.current_legislators` counts distinct people using
the public roster's current-session, current-service, and known-district predicates.
Both counts are scalar subqueries in the existing aggregate read. The current frontend
explicitly requests `version=2`. An omitted version or `version=1` leaves out
`operations.corpus.current_legislators`, preserving the exact field set expected by
older open browser bundles. Unsupported versions receive `422`. Each source is read in a separate database session; a failed source
returns `null` and a fixed error message while other measurements remain available.

#### `GET /api/v1/admin/access`

Returns `data.is_admin` after the same fresh check that protects private data. The
frontend uses this endpoint when `/me` has no boolean administrator hint. A signed-in
person without administrator access receives `false`; a missing or invalid sign-in
receives `401`. Access responses use `Cache-Control: private, no-store`.

#### `POST /api/v1/admin/users/search`

Accepts `query` (up to 254 characters), `status` (`all`, `confirmed`, or `pending`),
`created_within_days` (`null`, `7`, or `30`), `offset`, and `limit`. The response
contains the included account page, filtered result count, and summary of all included
current accounts. `excluded_accounts` is an independent array of `{id, email}` records;
`email` may be null. It contains eligible current team/test accounts excluded from
normal results and totals. Search, filters, and pagination never change this array.
The same fresh administrator check and `private, no-store` policy apply.

### Private TV ad records and review

`/api/v1/ads/*` serves the administrator reader: access, counts, source dates,
recent files, browse/search, connections, exact file/folder/agency/station views,
retained expense evidence, approved copy images and private original page images. `/api/v1/admin/political-ads/*`
serves the private review queue, original page previews, preparation, target
inspection, approvals, corrections and withdrawals. Every route requires a fresh
administrator check; other callers receive 404. Responses, including failures and
images, use `Cache-Control: private, no-store`.

Reader JSON uses the explicit nested response fields in
`alethical/api/tv_ad_schemas.py`. Object-store keys, administrator identities and
review notes never enter browsing responses. Administrator browsing includes held
original names and machine-read text without requiring publication approval.
`/ads/files/{key}/source-pages/{page}?version=<hash>` renders the exact held source
version after the same fresh administrator check, with private, no-store responses.
Original records carry `copy_status=archive`; extracted agency names carry an
unchecked flag. Checked facts and connections remain separate approved projections.
Exact approved-copy image routes still require a version and copy ID; withdrawal
returns 410 and never silently substitutes a different copy or original. Private
source access does not change any publication state.

Preparation and approval are separate writes. Approval checks the exact prepared
fingerprint and required attestations; a connection checks the inspected target’s
fingerprint. The authenticated server subject supplies the audit actor, never a
submitted identity. [tv-ad-records-guide.md](../product-onboarding/tv-ad-records-guide.md)
owns evidence, correction and connection rules.

## Internal Operations API

These endpoints should not be exposed to public clients.

`alethical/api/routers/internal.py` registers exactly **three** routes. Six of the eight this
section originally listed were never built, and two that exist were never listed.

### Ingestion and Data Review

#### `GET /internal/v1/ingestion-runs`

#### `GET /internal/v1/oban/jobs`

Background-job rows. Real, and absent from this doc until the Aug 3 2026 audit.
If a saved job result cannot be decoded, its `return` field contains
`{"decode_error": "Stored job result could not be decoded"}`. The decoder's
exception text is not returned to either the JSON route or HTML dashboard.

#### `GET /internal/v1/oban`

The HTML job dashboard (`response_class=HTMLResponse`). Real, and likewise undocumented until
that audit.

#### `GET /internal/v1/ingestion-runs/{run_id}` — **NOT BUILT**

#### `GET /internal/v1/parser-failures` — **NOT BUILT**

#### `GET /internal/v1/manual-overrides` — **NOT BUILT**

#### `POST /internal/v1/manual-overrides` — **NOT BUILT**

### Reprocessing

Nothing in this subsection exists. Reprocessing is done by running the pipeline directly
(`docs/product-onboarding/data-ingestion-onboarding.md`), not over HTTP.

#### `POST /internal/v1/bills/{bill_id}/reingest` — **NOT BUILT**

#### `POST /internal/v1/legislators/{legislator_id}/reingest` — **NOT BUILT**

#### `POST /internal/v1/rag/bills/{bill_id}/rebuild` — **NOT BUILT**

Purpose:

- support the early v1 admin and data-ops workflow

## Screen-to-Endpoint Validation

## Public User Stories

### 1. Search and Browse Bills

Status: pass

Frontend access path:

- `GET /api/v1/bills`
- optional `GET /api/v1/search`

Economic access:

- one request for the main bill list screen

### 2. Open a Bill and Understand It

Status: pass

Frontend access path:

- `GET /api/v1/bills/{bill_id}`
- optional `GET /api/v1/bills/{bill_id}/votes` — the whole roll call, per-voter records included
- optional `GET /api/v1/bills/{bill_id}/versions/{version_code}/text`

Economic access:

- one request for initial detail render
- one additional request only when the user opens heavy secondary surfaces

### 3. Search Legislators and Inspect Profiles

Status: pass

Frontend access path:

- `GET /api/v1/legislators`
- `GET /api/v1/legislators/{legislator_id}`
- `GET /api/v1/legislators/{legislator_id}/bills`
- `GET /api/v1/legislators/{legislator_id}/votes`
- `GET /api/v1/legislators/{legislator_id}/campaign-finance` — only on the Campaign money tab
- `GET /api/v1/legislators/{legislator_id}/independent-spending` — same tab, once per year shown

Economic access:

- one request for directory
- one request for profile shell
- one bounded request for the newest profile vote when the profile opens
- the 2 money requests only when a reader opens the Campaign money tab, which is its own
  address, so a reader who never opens it never pays for them

### 4. Find My Legislator

Status: pass

Frontend access path:

- `POST /api/v1/address-suggestions` while a reader types a partial address
- `POST /api/v1/representative-lookups`
- request may include `address_text` or `latitude` plus `longitude`

Economic access:

- the first eligible input and edits after idle request suggestions immediately; continuing
  typing shares 1 trailing request after a 180ms pause
- at most 8 successful exact inputs are reused for 60 seconds within the mounted field;
  clearing, submitting, replacing the source or unmounting erases them, with no shared cache
- one representative lookup after the reader chooses a suggestion or submits a full address

### 5. Cross-Entity Search

Status: pass

Frontend access path:

- `GET /api/v1/search`

Economic access:

- one request

## Signed-In User Stories

### 6. Track Bills

Status: pass

Frontend access path:

- `PUT /api/v1/me/tracked-bills/{bill_id}`
- `GET /api/v1/me/tracked-bills`
- `POST /api/v1/me/tracked-bills/viewed`
- `PATCH /api/v1/me/tracked-bills/{bill_id}`
- `DELETE /api/v1/me/tracked-bills/{bill_id}`

Economic access:

- one request to mutate
- one request to load the tracked bills screen, plus one `viewed` call on the FIRST load of a browser session (the client holds its answer in `sessionStorage` and does not ask again)

### 7. Receive Basic Updates

Status: **partial** — a user can set preferences but cannot read a single delivered update.

Frontend access path:

- `GET /api/v1/me/notification-preferences`
- `PUT /api/v1/me/notification-preferences/{channel}`
- `GET /api/v1/me/notification-events` — **NOT BUILT**, so the history half of this story has no
  endpoint behind it. It was marked "pass" anyway.

### 8. Ask Grounded Questions With Citations

Status: pass

Frontend access path:

- `POST /api/v1/me/chat-sessions`
- `POST /api/v1/me/chat-sessions/{chat_session_id}/messages`
- `GET /api/v1/me/chat-sessions/{chat_session_id}`
- `GET /api/v1/me/chat-sessions/{chat_session_id}/messages`

Economic access:

- one request to create or resume session
- one request per user turn

## Internal User Stories

### 9. Review Parser Failures and Overrides

Status: **not built** — every endpoint below is missing, so nothing validates this story. It read
"pass" until the Aug 3 2026 audit. Parser failures are reviewed by reading ingestion logs and the
`GET /internal/v1/oban` job dashboard.

Frontend access path:

- `GET /internal/v1/parser-failures` — **NOT BUILT**
- `GET /internal/v1/manual-overrides` — **NOT BUILT**
- `POST /internal/v1/manual-overrides` — **NOT BUILT**

### 10. Reprocess Bad Records

Status: **not built over HTTP** — it read "pass" until the Aug 3 2026 audit. Reprocessing is real
but happens by running the pipeline directly
(`docs/product-onboarding/data-ingestion-onboarding.md`), not through these routes.

Frontend access path:

- `POST /internal/v1/bills/{bill_id}/reingest` — **NOT BUILT**
- `POST /internal/v1/legislators/{legislator_id}/reingest` — **NOT BUILT**
- `POST /internal/v1/rag/bills/{bill_id}/rebuild` — **NOT BUILT**

## API Layering Recommendation

Use a modular monolith, not microservices.

Suggested package shape:

```text
alethical/api/
  main.py
  deps/
  routers/
    meta.py
    bills.py
    legislators.py
    districts.py
    search.py
    me.py
    tracking.py
    notifications.py
    chat.py
    internal_ingestion.py
  schemas/
  services/
  repositories/
  auth/
```

Rules:

- routers should not contain business logic
- services should assemble resource representations
- repositories should own query construction
- Pydantic schemas should be API contracts, not raw ORM models

## Recommended Next Build Step

Implement the FastAPI skeleton with:

1. app factory
2. auth dependency stub
3. health and meta routes
4. bills and legislators read routes
5. tracked bills and chat routes
6. OpenAPI generation and contract tests

That is enough to turn this design into an executable API surface without prematurely building every internal endpoint.

## Unconcealed email choices (25 September 2026)

The account-only `/api/v1/me/email-preferences` endpoints keep separate research
and feature choices. Saves bind the displayed account, email and version, serialize
with email-link stops, and return current truth for an applied retry. Browser-bound
signup intent opens confirmation without subscribing. Public token inspection is
read-only; explicit stop and RFC8058 one-click POSTs stop emails without closing an
account. All subscription responses, including errors, are private and uncached.
[Unconcealed email signup](../product-onboarding/unconcealed-email-spec.md) owns
copy, consent rules, data retention fields, delivery gates and completion checks.

The candidate outside-payment page accepts `scope=outside_reviewed_period` for
source-dated records naming a linked account outside its reviewed intervals. These
rows stay outside candidate totals and carry `resolution=outside_checked_period`.
Their source links use the same pinned original and version checks. Missing-date
and missing-year counts remain separate from this dated exclusion.

## Alethical.AI investigation records

The Alethical.AI investigation routes resolve evidence against a held source release. The private workspace checks access on every request and binds records to the verified provider subject. See the [workspace contract](../implementation/investigation-workspace.md) for selection, versioning and export behavior.
