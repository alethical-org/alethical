# Putting a CDN in front of the API

**Net:** The production API answers each request in ~1 second because the work
happens in the database on a server in a different region from that database, and
nothing caches the answers. A CDN fixes what users feel: it keeps a copy of each
public answer at edge locations worldwide, so after the first request everyone
else gets it in tens of milliseconds. The app already sends the caching
instructions the CDN needs (PR #363); this doc is how to turn on the CDN.

Tracking issue: [#364](https://github.com/alethical-org/alethical/issues/364).

## Why this is the right fix

Measured on production (`EXPLAIN ANALYZE` + `curl`):

| Probe | Result | Meaning |
| --- | --- | --- |
| `GET /healthz` (no DB) | ~130 ms | network + hosting are fine |
| `GET /bills?limit=2` | ~900 ms–1.2 s | the cost is the DB request path |
| same query, after index #415 | rows step 70 ms → 0.6 ms | helped, but end-to-end still ~1.2 s |

The remaining ~1 s is the **multi-query, cross-region round-trip pattern**
(Railway `us-east4-eqdc4a`, the region `railway.json` actually sets, ↔ Supabase
`us-east-2`; 7 queries per bill-list request, measured 8 Sep 2026 on that route
only — the campaign-money routes are heavier and their count is not established
here) plus app overhead — not any single slow query. Caching the *response* skips
all of it: bill lists and bill detail are public records that change only when
ingestion runs (infrequent, human-triggered), so they are safe to serve from an
edge cache for a short TTL.

**Squeezing the queries is worth doing, and a cache is never the reason not to.**
That count was 11 before #2040, and 4 of the 11 were removed with no served value
changing, along with about 500 kB of a 10-bill page's payload — most of it whole
bills' text read to extract 1 date that their own section headings had already
ruled out. A cache only helps the reader who finds a copy waiting, and on
`/api/v1/bills` a reader waited on the origin for 86.3% of reads over the 28 days
to 7 September 2026, so a saved statement is paid by nearly every reader
([`page-load-performance-decisions.md`](page-load-performance-decisions.md), "How
often a reader gets each of the 2 speeds" for the per-address shares, and "What
the bill list's fixed cost turned out to be" for the statement-by-statement
figures and the 2 payload findings).

**That last sentence is about the bill-list route and does not carry to the
campaign-money routes, which is why their count is left open above.** A cache is
the fix for what a reader waits on and never a reason to leave a slow query in
place, and on the money routes the query was the whole cost. Measured for
[#1966](https://github.com/alethical-org/alethical/issues/1966) on 4 Sep 2026,
`/campaign-finance/outside-spending` answered in 2,787 ms and `EXPLAIN ANALYZE` put
2,761 ms of that inside 2 statements: the 11 trips were worth tens of milliseconds
between them. So a route's plan is read before its trip count is blamed
(`docs/operations/page-load-performance-decisions.md`, "What an uncached money
answer spends its time on").

The response headers that drive the cache are **already live** (PR #363):

```
Cache-Control: public, max-age=60, stale-while-revalidate=300                             # anonymous bill / vote / legislator reads
Cache-Control: public, max-age=0, must-revalidate                                         # money records, for the browser: ask Cloudflare every visit
Cloudflare-CDN-Cache-Control: public, max-age=300, stale-while-revalidate=86400, stale-if-error=604800   # money records, Cloudflare only: the 6 named record paths, explicit dated-only committee finance, and a committee's own payment, notice and statement pages
Cache-Control: private, no-store                                                          # signed-in / tracking reads
```

There are 2 windows because the records behind them change at genuinely
different rates, and one window was wrong for both.

**Bill, vote and legislator reads keep the short window.**
`.github/workflows/vote-backfill.yml` re-reads and writes votes every day at
09:00 UTC, so these records change daily. A long stale window here would let a
reader be handed a week-old bill status, which is the harm
`.claude/rules/grounded-answers.md` rule 7 names: "a status-stale answer
misframes enacted law as a pending proposal."

**The 6 named campaign-money record paths and the explicit dated-only committee
finance variant get the longer window.** The finance variant is
`/api/v1/committees/{registration_number}/finance?year=2025&include_confirmation=false`;
it omits the ownership claim and performs no confirmation lookup. Its handler grants
the longer window only after a successful anonymous `GET`. The default mixed finance
answer remains compatible with older clients and keeps the short window, as does
`/api/v1/committees/{registration_number}/confirmation`. Query variants remain distinct
saved answers; this change adds no custom cache key or clearing mechanism
([issue 2126](https://github.com/alethical-org/alethical/issues/2126)).

**A money record's window lives at Cloudflare, never in the browser (#1979).** The
browser is told `max-age=0, must-revalidate`, so it asks Cloudflare on every visit and
never draws its own saved copy first. A plain `max-age=0` is not enough, because a
browser honours `stale-while-revalidate` and would show a day-old copy while it
refreshed; measured 24 Sep 2026, a browser that had seen Restore Sanity's page before
the statement readings landed drew the old answer from its own cache. The window
itself travels in `Cloudflare-CDN-Cache-Control`, which Cloudflare reads ahead of
`Cache-Control` and does not pass on to the browser
([Cloudflare](https://developers.cloudflare.com/cache/concepts/cdn-cache-control/)).
`s-maxage` was not used instead, because Cloudflare reads it as also implying
`proxy-revalidate`, which can switch stale-while-revalidate off
([Cloudflare](https://developers.cloudflare.com/cache/concepts/cache-control/)). The
money records now change on a schedule: the daily refresh
(`.github/workflows/campaign-money-refresh.yml`) and the notices job
(`.github/workflows/campaign-money-notices.yml`) each clear Cloudflare's copies after
they publish, once clearing is armed.

The original longer-window choice followed the money load cadence of the time, when a
load was human-triggered and on no schedule: production's snapshot was dated 2026-08-12
when this was measured on 4 Sep 2026, 23 days old. Against that, the old 60 s
plus 5 minutes was minutes, so any gap over 5 minutes between readers sent the
next one to the origin, measured at 2975 ms on
`/campaign-finance/outside-spending` — a figure that says what the window was worth
then, not what an origin read costs now. That same read answers in 0.46 s at the
direct origin (7 Sep 2026), so the window is worth about a tenth of what it was. Cloudflare honours both directives,
measured rather than assumed: the same morning `/campaign-finance/races`
returned `cf-cache-status: UPDATING` (serving stale, refreshing behind the
reader) and `/campaign-finance/outside-spending` returned `EXPIRED` (past the
window, so that reader waited on the origin).

Only `stale-while-revalidate` was lengthened, because it is the directive that
costs nothing: inside it the edge never makes a reader wait. `max-age`, which
does delay an update, moved from 60 s to 5 minutes and no further.

**The money window stays capped at a day.** A new payment file, filed totals,
committee link decision, notice or statement reading can change an answer.
Their publication paths call `alethical/pipeline/cache_purge.py`; a failed or
unarmed clear retains the campaign refresh's retry obligation. The timer remains
a fallback, never proof an update reached readers. Tracked on
[#1979](https://github.com/alethical-org/alethical/issues/1979).

`stale-if-error` applies only when the origin is failing, where the last good
copy beats an error page.

## Clearing a saved copy

`alethical/pipeline/cache_purge.py` decides which saved copies each of those events
makes false and asks Cloudflare to discard them. A purge leaves the process only when a token carrying the **Cache Purge** permission is set
(`CLOUDFLARE_API_TOKEN` plus `CLOUDFLARE_ZONE_ID`) **and**
`ALETHICAL_CLEAR_SAVED_ANSWERS=on`. Two conditions rather than one, so a token
turning up for another reason cannot start purging by itself. The required token and the proof recipe once it exists are in
[`docs/operations/page-load-performance-decisions.md`](page-load-performance-decisions.md)
under "How old a current claim can be, end to end".

The token already in the gitignored `.env` is a **different** token and cannot purge:
it carries `Zone.DNS: Edit`, `Zone.Cache Rules: Edit`, `Zone.Zone Settings: Read` and
`Zone.Zone: Read`. Editing cache *rules* is not clearing saved copies.

**Prefixes, not addresses.** A money answer's address carries a query string -- year,
page, office, committee, direction, name, search text -- and that space is far too
large to list. Purge-by-prefix discards every saved copy under a path whatever its
query string, which is the only shape that can clear an answer completely. All 5
purge methods are on every plan including Free
([Cloudflare changelog, 1 April 2025](https://developers.cloudflare.com/changelog/post/2025-04-01-purge-for-all/));
the limits that bind are 100 prefixes per request and 5 purge requests a minute.

**Cloudflare clears the API; Vercel clears website copies separately.** The site
host is DNS-only and Vercel holds the rendered HTML. Public cacheable responses from
`api/page.ts`, including absent records and public redirects, carry
`Vercel-Cache-Tag: alethical-public-records`. Private, address-sensitive and other
no-store responses carry no tag. The existing 300-second fresh and stale windows
remain unchanged.

With `ALETHICAL_CLEAR_WEBSITE_PAGES=on`, the shared clearer first clears Cloudflare,
then asks Vercel to mark this tag stale in the production `alethical-web` project.
The tag is marked stale, not deleted: the next request for a page gets its previous
copy, with that copy's own dates, while Vercel rebuilds it from the cleared API in the
background, and every request after that gets the rebuilt page. Deleting instead
forced a cold rebuild for the first reader; on October 25, 2026 the first uncached read
of the lobbyist list's data took 9.0 seconds, past the page's 5-second limit, and a
reader got "This page is temporarily unavailable." A failed rebuild answers `no-store`,
so it is never saved over the previous copy. Immutable assets, private pages and
database records are unaffected.

The production workflow uses the existing `VERCEL_TOKEN`, `VERCEL_PROJECT_ID` and
`VERCEL_ORG_ID` secrets. Code checks the exact approved project/team before sending;
no credentials enter HTML, logs or source. Missing settings, a refused response,
invalid confirmation or network failure fail the whole clearing result. The durable
obligation remains for retry, even if Cloudflare already succeeded. A source copy or
successful job queue never counts as cleared pages.

[Vercel's invalidation API](https://vercel.com/docs/rest-api/edge-cache/invalidate-by-tag)
and [public response tags](https://vercel.com/changelog/tag-based-cache-invalidation-now-available-for-all-responses)
are available on all plans. The shared tag covers rendered public pages rather than
trying to enumerate query strings or guess every cross-feature dependency. Source
polls that publish nothing do not clear it. Build-generated static files still need
their own regeneration; clearing never changes a static file's content.

**Which updates clear, and how.** Campaign money, notices and lobbying keep their
existing publication-specific markers. Bill, action, text, vote and roster writes,
and newly stored campaign filing dates, commit a `clearing:legislative` or
`clearing:filing-dates` row in `source_refresh_state` in the same transaction as the
records (`alethical/pipeline/source_record_clearing.py`). A rolled-back write owes
nothing. Right after a scheduled turn, the runner sends 1 shared clear for every
owed family and deletes only the rows it captured; a change committed while that
clear was in flight keeps its row as newer work, not a failure. A failed clear leaves
the row and makes the runner's turn fail, while the records stay published. The
`source-clearing` job is due only while a row exists, retries every 5 minutes without
collecting records again (`scripts/clear_source_record_pages.py`), and reports late
after 10 minutes. When its own clear succeeds but a collector committed a newer change
meanwhile, it ends as continuing (exit 75) and runs again for that change.
Discovery polls that find no change, and each bounded money check, owe no clear.
Maps, ZIP references and candidate source checks only queue review; the FCC archive
is private, so neither changes a public page.

Acceptance covers API-before-website ordering, production-only tag and project,
no website request after API refusal, missing/wrong credentials, sanitized failures,
and absence of tags on private/no-store responses. Live acceptance must establish
that an ordinary cached public address becomes a fresh response after a successful
clear; a unique query string alone is insufficient.

## Smart Tiered Cache is on for this zone, since 8 Sep 2026 20:49 UTC

Read from the zone on 8 Sep 2026 at 16:00 UTC: `tiered_cache_smart_topology_enable`
was `"off"` and `editable: true`, on a `Free Website` plan. It was enabled in
the dashboard at 20:49:34 UTC the same day (Caching, Tiered Cache, Smart Tiered
Caching); the zone now reads `"on"` with that `modified_on`. Any before-and-after
reading of origin share is bounded by that minute. The saved API token can read this
setting but not change it (a PATCH returns "Authentication error"), so the switch is
a dashboard action. The call that would change it, for a token that can:

```bash
curl -X PATCH "https://api.cloudflare.com/client/v4/zones/$CLOUDFLARE_ZONE_ID/cache/tiered_cache_smart_topology_enable" \
  -H "Authorization: Bearer $CLOUDFLARE_API_TOKEN" \
  -H "Content-Type: application/json" --data '{"value":"on"}'
```

What it buys: a data centre with no saved copy fetches from an upper-tier data
centre instead of from Railway, so the per-edge cold read measured below stops
reaching the origin. Smart Topology is available on every plan; **Generic Global
Tiered Cache and Regional Tiered Cache are Enterprise-only** -- the zone refuses
`regional_tiered_cache` with "not available for your plan type" -- so neither is an
option here.

## An omitted default and a written-out default are saved twice

The cache rule sets no custom cache key: its whole action is
`{"cache": true, "edge_ttl": {"mode": "respect_origin"}, "browser_ttl": {"mode":
"respect_origin"}}`. So the default key applies, which carries the query string
verbatim, and a custom cache key is Enterprise-only. Measured on the live zone,
8 Sep 2026, with a unique parameter so nothing else could have saved the address
first:

| Request | Result |
| --- | --- |
| `?probe=N` then `?probe=N` again | MISS, then HIT age 0 |
| `?probe=N&sort=newest` | MISS -- a second copy of the same answer |
| `?sort=newest&probe=N` | MISS -- a third copy, so the order counts too |

`sort` defaults to `newest`, so all 3 return identical bytes. **Nothing can merge
them at the edge on this plan**, which leaves one fix: every requester asks for the
same address. The app and the page function both send `?sort=newest`
(`getOutsideSpendingRecordFromApi` in `apps/frontend/src/data/api.ts`), and
`.github/workflows/warm-money-pages.yml` sends the same. All 4 warmed data addresses
match the app's own request character for character, and each one's source is named
in a comment beside the list, because a warm on a near-miss address saves a copy no
reader ever asks for.

Every meaningful difference stays its own copy, which is what the default key gives
for free: year, page, office, committee, direction, name and search text all change
the address and so all change the key.

**The `Origin` header is part of the identity too, so a warmer must send the one a
browser sends.** Cloudflare's default cache key includes the `Origin` header a
browser attaches to a cross-origin request ("Origin header sent by client (for CORS
support)", https://developers.cloudflare.com/cache/how-to/cache-keys/), and the API
answers `https://www.alethical.com` with `Access-Control-Allow-Origin` and
`Vary: Origin`, so the split would happen at any cache that honours `Vary` even
without Cloudflare's default. Measured on the live API, 8 Sep 2026, one address with
a unique parameter:

| Request | 1st | 2nd |
| --- | --- | --- |
| No `Origin` (what `api/page.ts` and `warm-money-pages.yml` sent until 8 Sep) | MISS | HIT |
| `Origin: https://www.alethical.com` (what a browser on the site sends) | **MISS** | HIT |
| No `Origin` again | HIT | |

Two saved copies of identical bytes, and every read the page function and the warming
job made had been saving the one no browser is handed. Both now send
`Origin: https://www.alethical.com` on every API read
([issue 2120](https://github.com/alethical-org/alethical/issues/2120)). `api/sitemap.ts`
also reads the API and deliberately does not: no browser fetches those addresses, so
there is no browser copy to warm.

**What the window does and does not touch.** Every money page prints `as_of`,
read off the loaded snapshot's `fetch_completed_at` and carried inside the
payload, so a cached copy prints the day its own records were copied rather than
the day it was cached. That means a stale answer stays honestly dated. It does
**not** mean a stale answer is current: a truthful old date and a fresh figure
are 2 different things, which is exactly why the window is capped above rather
than justified by the date.

**Which reads those 5 are is a written-down list, and the shape of an address
decides nothing.** A route nobody has classified gets the short window, including
a brand-new one.

Evidence, 7 Sep 2026: while an address prefix decided this, 2 answers sitting
behind `/api/v1/campaign-finance/` inherited the long window without being dated
records. The money search returns a sitting legislator's `chamber`,
`district_code` and `party`; the money summary counts who is sitting and how many
members have a confirmed committee. Those change at an election, a resignation or
a withdrawn confirmation, with no money load involved, so a money-cadence window
was the wrong clock for them
([#1985](https://github.com/alethical-org/alethical/issues/1985)).

The test that decides membership is what an answer *claims*, never whether it names
a person: a person's name inside an accepted filing is a dated record and is fine on
the long window; a claim that somebody currently holds an office, or that a committee
currently belongs to a named member, is not. The list and that reasoning live beside
the code that applies them, in `alethical/api/routers/public.py`. The finance path
alone is deliberately absent from `MONEY_RECORD_PATHS`: its default answer contains
a current claim, and only the explicitly dated-only successful anonymous variant
qualifies. The confirmation answer retains `public, max-age=60,
stale-while-revalidate=300` and has no financial-release or year dependency.

A signed-in reader's response is never held at a shared cache: the middleware
skips any request carrying `Authorization`, pinned by
`test_a_signed_in_read_is_never_given_a_shared_window`. Which window each read gets
is pinned one group at a time, and swept across every route the app serves, by the
`_window` tests beside it in `alethical/tests/test_api_contract.py`.

## Accepting only traffic that came through Cloudflare

Railway also serves the API at its own address,
`alethical-api-production.up.railway.app`, with no Cloudflare in front, so a request
sent there skips the cache and the bot filtering. The API can refuse those requests:
Cloudflare adds a secret request header to every request it forwards, and with
`ALETHICAL_EDGE_SECRET` set the API answers any request without a matching header with
a plain `403 Forbidden`, marked `Cache-Control: no-store` and giving no reason. The
check runs before every other middleware, so a refused request reads no body, takes no
admission place and touches no database (`alethical/api/edge_secret.py`, pinned by
`alethical/tests/test_edge_secret.py`). Removing Railway's generated address alone
does not do this: the origin still answers anyone who sends the right host name.

The check is on in production. Cloudflare's request-header rule for `api.alethical.com` is
named "Edge secret to API", and the same value is held as Railway's and GitHub
Actions' `ALETHICAL_EDGE_SECRET`.

The settings are Railway variables on `alethical-api`. The API reads them when it
starts, and applying a Railway variable change restarts it.

| Setting | Effect |
| --- | --- |
| `ALETHICAL_EDGE_SECRET` | Turns the check on. Unset, nothing is refused, whatever else is set. |
| `ALETHICAL_EDGE_SECRET_PREVIOUS` | Also accepted while `ALETHICAL_EDGE_SECRET` is set. Present only during rotation. |
| `ALETHICAL_EDGE_SECRET_REPORT_ONLY` | `true` counts matching, wrong and missing headers and refuses nothing. Present only while turning on. |

**What answers without the header: `/healthz` and `/readyz`, exact paths only.**
Railway's health check reaches the container directly, never through Cloudflare.
`railway.json` sets `/readyz`; the dashboard setting that the file overrides names
`/healthz`, so both stay open and a release can never fail its health check because of
this guard. Everything else needs the header, including `/version`, `/internal/v1/*`
and browser preflights. Every other caller reaches the API through
`api.alethical.com`, where Cloudflare adds the header: both websites, the website's
server functions, and the scheduled checks. The one tool that deliberately reads
Railway's address, the
[Address copy control workflow](../../.github/workflows/address-copy-control.yml),
sends the header itself from the GitHub Actions secret `ALETHICAL_EDGE_SECRET`.

**The count line.** Once a minute, when there is something to report, the API logs a
line such as:

```text
EDGE_SECRET_CHECK mode=enforce public_host matched=812 wrong=0 missing=0 other_host matched=0 wrong=0 missing=14 refused=14
```

`public_host` counts requests addressed to `api.alethical.com`; `other_host` counts the
rest, chiefly Railway's own address. With no secret set, the line reports only
`present` and `missing`, and stays silent until a header arrives. The line never holds
the secret or any header's value, and health checks are not counted. The API also
removes the header before the request reaches any route, so no handler or error report
can repeat it.

**The Cloudflare rule.** In the `alethical.com` zone: **Rules → Transform Rules →
Modify Request Header → Create rule**. Name it `Edge secret to API`. Under **When
incoming requests match**, choose **Custom filter expression** and enter
`(http.host eq "api.alethical.com")`. Under **Then**, choose **Set static**, header name
`X-Alethical-Edge-Secret`, value the secret. Deploy. **Set static** replaces any value
a client sends, so nobody can supply their own. The rule applies to every method,
including the `OPTIONS` preflight a browser sends before a cross-site request, so
preflights need no exemption. A response Cloudflare serves from its cache never
reaches the API and is unaffected.

**Turning it on, in order.**

1. Merge and deploy the code. Nothing changes while no setting is present.
2. Generate the secret with `openssl rand -hex 32` and keep it in the password
   manager. Never commit it or paste it into an issue, pull request or chat.
3. Add the Cloudflare rule above with that value.
4. Add the same value as the `ALETHICAL_EDGE_SECRET` secret of the GitHub environment
   `production-keys` (never a repository secret), and add its row to
   [repo-and-service-settings.md § GitHub Actions secrets](repo-and-service-settings.md#github-actions-secrets).
5. Confirm the header arrives. Within a few minutes of ordinary traffic, Railway's
   `alethical-api` logs show `EDGE_SECRET_CHECK mode=off` with `public_host present`
   above 0 and `public_host missing=0`.
6. In Railway, set `ALETHICAL_EDGE_SECRET` to the value and
   `ALETHICAL_EDGE_SECRET_REPORT_ONLY` to `true`, in 1 change. After the restart,
   confirm `mode=report_only` lines show `public_host wrong=0 missing=0`. A `wrong`
   above 0 means the Cloudflare and Railway values differ: correct them before going
   on.
7. Delete `ALETHICAL_EDGE_SECRET_REPORT_ONLY`. After the restart, confirm:
   - `curl -s -o /dev/null -w '%{http_code}\n' 'https://alethical-api-production.up.railway.app/api/v1/bills?limit=1'`
     prints `403`;
   - the same request to `https://api.alethical.com` prints `200`;
   - `www.alethical.com` and `alethical.ai` load bills, money pages and sign-in;
   - the count lines show `mode=enforce` with `public_host wrong=0 missing=0`.
8. Change the `ALETHICAL_EDGE_SECRET` row in
   [repo-and-service-settings.md § Railway environment variables](repo-and-service-settings.md#railway-environment-variables)
   to Present.

**Rotating the secret.**

1. In 1 Railway change, set `ALETHICAL_EDGE_SECRET_PREVIOUS` to the current value and
   `ALETHICAL_EDGE_SECRET` to a new one. Both are accepted after the restart.
2. Change the Cloudflare rule's value and the `production-keys` environment secret to the new one.
3. Wait 5 minutes, then delete `ALETHICAL_EDGE_SECRET_PREVIOUS` and confirm the count
   lines show `public_host wrong=0`.

**Turning it off: delete `ALETHICAL_EDGE_SECRET` in Railway.** After the restart nothing
is refused, whatever else is set. The Cloudflare rule and the GitHub secret can stay.

**Measuring the origin directly.** Page-speed readings that skip Cloudflare entirely
read Railway's address with a unique query value on every request. With the check on,
send the header from the measuring shell, holding the value in an environment variable
so it stays out of the command line and shell history:
`curl -H "X-Alethical-Edge-Secret: $ALETHICAL_EDGE_SECRET" 'https://alethical-api-production.up.railway.app/...'`.
The request still never passes through Cloudflare.

## Starting topology before 20 July 2026

- Frontend: `alethical.com` / `www` on **Vercel**.
- API: `alethical-api-production.up.railway.app` on **Railway** (no custom
  domain, no cache in front).
- DNS/registrar: **Porkbun** (nameservers `*.ns.porkbun.com`).

## Recommended approach — Cloudflare, full zone

Cloudflare's free plan honors origin `Cache-Control`, caches JSON via a single
Cache Rule, and also accelerates/protects the whole site. The one-time cost is
moving `alethical.com`'s nameservers from Porkbun to Cloudflare. **Porkbun stays
the registrar** — we only change the nameserver delegation, so ownership,
renewal, and WHOIS remain at Porkbun; only DNS *hosting* (and record editing)
moves to Cloudflare. Cloudflare auto-imports the existing DNS records on zone
add; we verify the import is complete **before** the nameserver cutover so the
live site never breaks.

(Lower-commitment alternative, if you'd rather not move the zone: a pull-CDN that
gives you a CNAME target — Bunny, Fastly, CloudFront — added as a single
`api.alethical.com` CNAME at Porkbun, origin = the Railway host. Same end result
for the API; skips the nameserver move but doesn't accelerate the main site and
is a little more setup per provider. The steps below assume Cloudflare.)

## Steps

Split by who must do each: account/registrar actions are yours (I can't create
accounts or move nameservers); the configuration I can drive once you grant a
scoped token.

### You — account & registrar (one-time)
1. Create a **Cloudflare** account (free plan).
2. **Add site** `alethical.com`. Let Cloudflare scan and import the existing DNS
   records. **Do not change nameservers yet.**
3. Create a **scoped API token** (My Profile → API Tokens → Create) with, for
   zone `alethical.com`: `Zone.DNS: Edit`, `Zone.Cache Rules: Edit`,
   `Zone.Zone Settings: Read`, `Zone.Zone: Read`. Send it to me via a secret
   channel (not chat). This lets me finish the config and verify.
4. After I confirm the imported records match Porkbun (step 5), **change the
   nameservers at Porkbun** to the two Cloudflare gave you. This is the cutover.

### Me — configuration (with the token)
5. **Pre-cutover safety check:** read every imported Cloudflare DNS record and
   diff it against the current Porkbun records, so the apex/`www`/mail/verification
   records are all present. I report the diff; you only flip nameservers once it's
   clean. (Frontend records stay **DNS-only / grey-cloud** so Vercel is untouched.)
6. Add a **proxied** (orange-cloud) record for the API:
   `CNAME api.alethical.com → alethical-api-production.up.railway.app`.
7. Make Railway accept the new host. Railway routes by the `Host` header, and
   `api.alethical.com` is a host it doesn't know yet. Two ways:
   - **Railway custom domain (recommended):** add `api.alethical.com` in Railway
     (needs Railway access, or you click "add domain" in the Railway UI) so
     Railway issues a real TLS cert for it and routes on the true host. Canonical
     setup — Full (strict) TLS with a matching cert, no per-request header
     rewriting. One-time friction: Railway's domain verification with a *proxied*
     record can be fiddly (grey-cloud the record to verify, then re-proxy).
   - **Cloudflare Origin Rule (shortcut):** Cloudflare rewrites the Host header
     sent to origin back to `alethical-api-production.up.railway.app`, so Railway
     needs no change. Fastest and fully reversible, good for a trial — but it
     permanently leaves the public host ≠ origin host, which can surprise on
     redirects/absolute-URL/cookie edge cases. Our API is stateless JSON so the
     risk is low. Use this if Railway access isn't available.
8. Add a **Cache Rule** (Rules → Caching). Match expression:

   ```
   (http.host eq "api.alethical.com"
    and http.request.method eq "GET"
    and starts_with(http.request.uri.path, "/api/v1/")
    and not any(http.request.headers.names[*] eq "authorization"))
   ```

   Action: **Eligible for cache** on; **Edge TTL = Respect origin** ("Use
   cache-control header if present"); Browser TTL = respect origin. This caches
   the JSON, honoring `max-age`/`s-w-r` for anonymous reads and skipping
   `private, no-store` for signed-in ones. Two independent safety nets keep
   per-user data out of the shared cache: the `authorization`-header exclusion in
   the match, and the app tagging user-varying responses `private, no-store`.

   The **entire** public `/api/v1` GET surface is safe to target: every public
   read endpoint sends an explicit `public` Cache-Control — the bill endpoints via
   PR #363, and everything else (legislators, districts, meta, sessions,
   policy-areas, search, bill actions/versions) via the response middleware in PR
   #423. Public read paths: `bills*`, `legislators*`, `districts*`, `meta`,
   `sessions*`, `policy-areas`, `search`.
9. Point the frontend at the new host: set Vercel env
   `EXPO_PUBLIC_API_URL=https://api.alethical.com` and redeploy. I can do this
   with a Vercel token (a `VERCEL_TOKEN` already exists in GitHub Actions), or you
   set it in the Vercel dashboard. CORS is unaffected — the frontend origin is
   still `alethical.com`, which the API already allows.

### Verification (me)
10. `curl -sD- https://api.alethical.com/api/v1/bills?limit=2 -o /dev/null`
    twice: expect `cf-cache-status: MISS` then **`HIT`**, TTFB dropping to tens of
    ms on the hit.
11. Confirm a signed-in tracking request shows `cf-cache-status: BYPASS`/`DYNAMIC`
    (i.e. `private, no-store` is respected — no personal data cached).
12. Load the live app and confirm it fetches from `api.alethical.com` and renders
    (mobile home, bill detail, search).

## Status (2026-07-20)

Done manually via the Cloudflare/Railway/Porkbun dashboards:
- Cloudflare account created, `alethical.com` zone added, DNS import verified
  (A + `www` → Vercel; MX + TXT → Google). Porkbun remains registrar.
- Nameservers flipped at Porkbun (`isla`/`lochlan.ns.cloudflare.com`), live.
- Vercel records left **DNS-only** (grey cloud) — Vercel runs its own TLS/CDN.
- `api.alethical.com` on the **Railway custom-domain** path (port 8080), Railway
  cert issued, Cloudflare CNAME proxied. Verified Full (strict) TLS end to end.

Done via the Cloudflare API (scoped token in the gitignored `.env` as
`CLOUDFLARE_API_TOKEN`):
- **Cache Rule** live (step 8 expression). Verified: `api.alethical.com/api/v1/bills`
  `cf-cache-status: MISS` (2.3 s) → **`HIT` (0.32 s)**; `/api/v1/legislators`
  MISS (0.9 s) → HIT (0.13 s); an `Authorization`-bearing request returns
  `DYNAMIC` (never cached). The whole `/api/v1` public GET surface caches now that
  #423 is deployed.
- **SPF + DMARC** records set (see below).

**CDN work is complete.** Remaining optional follow-up: reduce origin-side latency
(issue #364 backend items).

## Email authentication (SPF / DMARC / DKIM)

Read back from public DNS on 14 December 2026.

**`alethical.com`** (DNS at Cloudflare):

| Type | Name | Value | For |
| --- | --- | --- | --- |
| TXT | `@` | `v=spf1 include:_spf.google.com ~all` | Google Workspace |
| TXT | `_dmarc` | `v=DMARC1; p=quarantine` | Policy for mail that fails both checks |
| TXT | `google._domainkey` | `v=DKIM1; …` | Google Workspace signature |
| TXT | `resend._domainkey` | Resend's public key, verified in Resend | Resend signature |
| TXT | `send` | `v=spf1 include:amazonses.com ~all` | Resend's bounce domain, verified |
| MX | `send` | `feedback-smtp.us-east-1.amazonses.com` | Resend's bounce domain, verified |

Two services send as `alethical.com`: Google Workspace and Resend. Each signs its mail
with a key published on `alethical.com`, so each passes DMARC by a signature that
matches the domain. DMARC is `p=quarantine` with no report address, so receivers send
mail that fails both checks to spam. **Any new sender must sign as `alethical.com`
(its DKIM record added and verified) before its first send, or its mail goes to
spam.**

**`alethical.ai`** (DNS at Porkbun) sends and receives no mail. Its root TXT
`v=spf1 -all` and `_dmarc` TXT `v=DMARC1; p=reject` tell receivers to refuse any mail
claiming to come from it. **Before `alethical.ai` sends mail, add the sender's records
and relax these 2 first.**

## Open follow-ups

- **Frontend host — done.** `EXPO_PUBLIC_API_URL` was repointed to
  `https://api.alethical.com` (Vercel production) and the app redeployed. Verified
  on live `alethical.com`: all `/api/v1` calls now go to `api.alethical.com`, and a
  repeat fetch dropped 1197 ms → 66 ms (edge cache). CORS unaffected — browser
  origin stays `alethical.com`.
- **Origin latency:** the uncached first-hit is still ~1–2 s (cross-region
  multi-query DB path) — backend items tracked in #364.

## Rollback

Every step is reversible: unproxy the `api` record (grey-cloud) or point
`EXPO_PUBLIC_API_URL` back to the Railway host and redeploy — traffic returns to
the direct origin immediately. While `ALETHICAL_EDGE_SECRET` is set, the origin refuses
every request that skips Cloudflare, so delete it in Railway first
([Accepting only traffic that came through Cloudflare](#accepting-only-traffic-that-came-through-cloudflare)). Nameservers can be pointed back to Porkbun if
needed (propagation applies).
