<!-- describes: apps/frontend/public/index.html, apps/frontend/src/lib/releaseReload.ts, apps/frontend/src/components/AppErrorBoundary.tsx, .github/workflows/production-release-failed.yml, apps/frontend/App.tsx, apps/frontend/package.json, vercel.json, apps/frontend/src/data/api.ts, apps/frontend/src/lib/appQueryClient.ts, apps/frontend/src/lib/billFreshness.ts, apps/frontend/src/navigation/RootNavigator.tsx, apps/frontend/src/providers/AppProviders.tsx, apps/frontend/src/providers/AuthProvider.tsx, apps/frontend/src/screens/redesign/AskAnswerScreen.tsx, apps/frontend/src/screens/redesign/LegislatorProfileMobileScreen.tsx, alethical/api/routers/ask.py, alethical/api/routers/public.py, alethical/api/services/outside_spending.py, alethical/api/services/campaign_finance_races.py, alethical/api/services/committee_finance.py, alethical/api/services/campaign_finance_search.py, alethical/pipeline/campaign_finance_filings.py, api/page.ts, .github/workflows/warm-money-pages.yml, apps/frontend/src/providers/AuthProvider.web.tsx, apps/frontend/src/providers/SignInModalProvider.tsx, apps/frontend/src/providers/SignInMachinery.tsx, apps/frontend/src/lib/auth/loadSignInBundle.ts, apps/frontend/src/lib/auth/signInBundle.ts, apps/frontend/src/lib/auth/signInWorkPending.ts, apps/frontend/src/lib/supabaseConfig.ts, apps/frontend/src/components/auth/accountControls.tsx, apps/frontend/scripts/check-first-load-budget.mjs, apps/frontend/scripts/report-page-load-stages.mjs, apps/frontend/src/lib/loadOnDemand.tsx, apps/frontend/src/navigation/screenPreload.ts, apps/frontend/src/lib/currentClaimFreshness.ts, apps/frontend/src/lib/pageData.ts, apps/frontend/src/hooks/useCurrentClaimExpiry.ts, alethical/api/main.py, scripts/report_origin_share_by_address.py, apps/frontend/src/lib/committeeConfirmation.ts, apps/frontend/src/lib/initialWindowMetrics.ts, apps/frontend/src/navigation/screenChunks.ts, apps/frontend/src/lib/moneyFormat.ts, apps/frontend/src/lib/researchIndex.ts, apps/frontend/src/lib/billStatus.ts, apps/frontend/src/data/campaignMoneyDetails.ts, apps/frontend/src/hooks/useCampaignMoneyYearStates.ts, apps/frontend/src/lib/snapshotReadingPosition.ts -->

<!-- describes: apps/frontend/metro.config.js, patches/@expo__metro-config@57.0.7.patch, pnpm-workspace.yaml, pnpm-lock.yaml, apps/frontend/scripts/__tests__/sharedScreenChunks.test.ts, apps/frontend/src/lib/committeeMoney.ts, apps/frontend/src/lib/committeePaymentsPage.ts, apps/frontend/src/lib/committeeMoneyShared.ts, apps/frontend/src/components/campaignMoney/MoneyDetailsBundle.ts, apps/frontend/src/components/campaignMoney/MoneyDetailsOnDemand.tsx, apps/frontend/src/lib/committeeOutsideSpending.ts -->

# Page-load performance decisions

**Net:** Improve the shared first download and the saved Ask path without changing what readers see or how current the record is. Keep every option that delays another click, risks stale data, or depends on experimental routing out of the automatic safe-work lane.

## Address finder startup boundary, 9 October 2026

The address suggestion release's hosted preview measured 297,679 Brotli bytes for
the first program, 173 above the unchanged 297,506-byte limit. The shared API
imported contact-link helpers from `lib/findMyLegislator.ts`, which also contains
address-entry, keyboard-choice and district-error helpers needed only by finder
screens. Contact helpers now live in `lib/legislatorContact.ts`; the shared API
imports that small module and the finder module re-exports its existing names.
All contact link behavior and public imports stay unchanged.

A settings-less local export after this boundary change measured 296,154 bytes
and passed the existing budget. That is a local check, not production headroom.
Hosted preview and production must each pass their own unchanged measurement.
The existing contact and lookup tests passed; final-head checks and live contact
links remain acceptance conditions. No visual or loading-state change is intended.

## Priority order

Reliability comes first: every public page and deep link must load on its first attempt without a refresh. After that, reduce the work before useful content appears.

The Aug 7, 2026 production audit found:

- The shared website program was about 1.97 MB before compression and about 510 KB over its live Brotli path.
- A high-quality local Brotli build of the same program was about 401 KB.
- The saved SF 334 answer became readable in about 610 ms with the website program already saved by the browser.
- The saved-answer server request took 363 to 438 ms, then the page requested bill detail, votes, and structured text.
- A cold phone legislator profile requested 100 chief-authored bills, about 47 KB, and the request took about 1.56 seconds.
- Cached public reads commonly took 60 to 90 ms; uncached reads commonly took 500 to 1,600 ms.

Each release issue records a fresh before-and-after measurement because the startup program changes whenever `main` changes.

## Current record freshness

The website treats a saved bill-record read as fresh for 5 minutes. After that window, returning to the browser tab or reconnecting to the network rechecks every active read that can show a saved bill record: bill detail, votes, bill text, bill lists, legislator bill lists, featured cards, tracked bills, and saved Ask suggestions. The update replaces data in place, so the selected URL tab and the reader's scroll position stay put. React Query shares an in-flight request for one key, so a burst of return signals cannot start duplicate reads.

Editorial comments are separate uncached reads. They load 10 oldest-first complete
conversations at a time and retain visible discussion during further loading or
failure. Article-local drafts survive navigation; account changes clear private
state. Email delivery runs outside requests. The comments implementation loads with
editorial screens rather than increasing the shared startup program.
See [editorial-comments-guide.md](../product-onboarding/editorial-comments-guide.md).

A free-form Ask is the exception. Its request can generate paid prose, so focus and reconnect never repeat it. The prose remains the answer originally served, while one read-only featured-bills request refreshes the bill cards it displays. The query-root list, the 5-minute gate, burst sharing, and the free-form Ask exception are enforced by `apps/frontend/src/lib/__tests__/billFreshness.test.ts` and `apps/frontend/src/lib/__tests__/appQueryClient.test.ts`.

## Safe work with no intended reader tradeoff

| Order | Work | Why it is safe | Tracker |
|---:|---|---|---|
| 1 | Read an existing public suggested answer through a cacheable, self-contained address | A miss never generates, reader-written questions never enter the path, and citations stay unchanged | [#1230](https://github.com/alethical-org/alethical/issues/1230) |
| 2 | Send a smaller shared program and discover the existing fonts earlier | The design and behavior stay fixed; browser and route checks must prove file delivery before release | [#1231](https://github.com/alethical-org/alethical/issues/1231) |
| 3 | Keep phone-only sign-in code out of the website build | Sign-in timing and behavior stay fixed; the web build only stops carrying unused phone tools | [#1232](https://github.com/alethical-org/alethical/issues/1232) |

## How long a nearby cache holds a public read

A reader is never the one who waits on a cold read. There are 2 windows, because
the records behind them change at genuinely different rates.

| Layer | Header | Where it is set |
|---|---|---|
| Cloudflare, bill / vote / legislator reads | `public, max-age=60, stale-while-revalidate=300` | `PUBLIC_CACHE_CONTROL` in `alethical/api/routers/public.py` |
| Cloudflare, the 6 named campaign-money record reads, explicit dated-only committee finance, and a committee's own payment, notice and statement pages | `Cloudflare-CDN-Cache-Control: public, max-age=300, stale-while-revalidate=86400, stale-if-error=604800`, with `Cache-Control: public, max-age=0, must-revalidate` for the browser, which therefore keeps no copy of its own | `MONEY_RECORDS_EDGE_CACHE_CONTROL` and `MONEY_RECORDS_CACHE_CONTROL`, same file, the first added by the middleware in `alethical/api/main.py` to every response carrying the second; the second granted to `MONEY_RECORD_PATHS` by `public_cache_control_for_path`, by the finance handler only after a successful anonymous `GET` with `include_confirmation=false`, and by the payments handler after an anonymous `GET` whose answer is `reported` or `not_reported` |
| Vercel, in front of the page HTML | `public, max-age=0, s-maxage=300, stale-while-revalidate=300, stale-if-error=300` | `OK_CACHE` in `api/page.ts` |

**Bill, vote and legislator reads keep the short window. The 6 named
campaign-money record reads and explicit dated-only committee finance get the longer
one.** The 2 differ because the records behind them change at genuinely different rates.
`.github/workflows/vote-backfill.yml` re-reads and writes votes every day at 09:00
UTC, so bill and vote records change daily; a long stale window there would hand a
reader a week-old bill status, the harm
[`.claude/rules/grounded-answers.md`](../../.claude/rules/grounded-answers.md)
rule 7 names. The money window was first chosen when a campaign-money load was
human-triggered and on no schedule (production's snapshot was 23 days old on
4 Sep 2026); the daily refresh and the notices job now publish on a schedule and
clear Cloudflare's copies once clearing is armed, and the browser holds no copy of a
money record at all (`docs/operations/api-cdn-setup.md`). One window set from the
money cadence and applied to both was wrong for bill reads.

**The 6 paths are named one at a time, and the shape of an address grants nothing.**
The finance path remains short by default for compatible mixed responses. Only its
explicit `include_confirmation=false` variant can receive the dated window, after a
successful anonymous `GET`. An unclassified route, an authorized request or a failed
read never gains that window from a query parameter alone.

| Long window | Short window |
|---|---|
| `/api/v1/campaign-finance/committees` | `/api/v1/campaign-finance/search` |
| `/api/v1/campaign-finance/filings` | `/api/v1/campaign-finance/summary` |
| `/api/v1/campaign-finance/outside-spending` | `/api/v1/legislators/{id}/campaign-finance` |
| `/api/v1/campaign-finance/outside-spending/names` | |
| `/api/v1/campaign-finance/payments-under-name` | `/api/v1/committees/{registration_number}/finance` |
| `/api/v1/campaign-finance/races` | `/api/v1/committees/{registration_number}/confirmation` |
| `/api/v1/committees/{registration_number}/finance?year=2025&include_confirmation=false` | other cacheable public record reads |
| `/api/v1/committees/{registration_number}/payments` when the answer is `reported` or `not_reported` | `/api/v1/committees/{registration_number}/payments` when our own copy could not be read (`unavailable`) |

**The test is what an answer CLAIMS, never whether it names a person.** A person's
name printed inside an accepted filing is a dated record: the filing happened, its
date is on it, and no later event makes yesterday's copy of it false. Two kinds of
claim may not be held that long, and both change with no money load involved:

| Claim | Where it is served | What moves it |
|---|---|---|
| somebody currently holds an office (`chamber`, `district_code`, `party`) | `/campaign-finance/search`, and `sitting_member_count` on `/campaign-finance/summary` | an election, a resignation |
| a committee currently belongs to a named member (`confirmed_for`, `link_state`) | `/legislators/{id}/campaign-finance`, `/committees/{registration_number}/confirmation`, the compatible mixed `/finance` answer, and `confirmed_member_count` on `/campaign-finance/summary` | a confirmation, or one taken back |

A confirmation can be taken back. `withdrawn` is a real third decision state with
its own `withdrawn_at`, `withdrawal_reason` and `withdrawn_by`
(`alethical/db/models.py`;
[`docs/architecture/campaign-finance-system-design.md`](../architecture/campaign-finance-system-design.md)
§5.1), and someone withdraws one precisely when money was attached to the **wrong**
legislator. A held copy would keep naming that person for as long as the window
allowed, which is an identity error rather than an out-of-date figure, and
[`.claude/rules/grounded-answers.md`](../../.claude/rules/grounded-answers.md)
rule 3 is what it would break.

Evidence, 7 Sep 2026: while an address prefix granted the long window, the money
search and the money summary held it, and neither is a dated record. Read live,
the search answered with Jim Abeler as senate, district 35, party R, on a window
allowing a saved copy to repeat that for a day, and for a week while our own
service is unavailable. Nothing establishes that a reader was handed a stale
office; what is established is that nothing bounded how old one could get
([#1985](https://github.com/alethical-org/alethical/issues/1985)).

**Only `stale-while-revalidate` is long, and that is the whole design** — on the
API side. Inside `max-age` or `s-maxage` the cache answers without asking the
origin, so lengthening those genuinely delays an update. Inside
`stale-while-revalidate` the cache answers *instantly from the copy it already
holds* and refreshes behind the reader, so lengthening it removes waiting and delays
nothing beyond a single reader seeing one generation of data while that refresh
runs. `stale-if-error` means an origin blip serves the last good copy instead of an
error page.

**The page HTML's stale window is 5 minutes, not a week, and the reason is that it
is now a data freshness window.** Since [#1966](https://github.com/alethical-org/alethical/issues/1966)
criterion 2 the page response carries the records it read, not only the markup
(§23 of
[`docs/architecture/page-metadata-for-search-and-sharing-decisions.md`](../architecture/page-metadata-for-search-and-sharing-decisions.md)),
so a held copy freezes those records with it. "One generation of data while the
refresh runs" is an acceptable price for a figure that carries its own date. It is
not acceptable for a **withdrawn** committee-to-legislator link: a person withdraws
one exactly when money was attached to the wrong named member, and it is a designed
path with its own state and stored reason
([`docs/architecture/campaign-finance-system-design.md`](../architecture/campaign-finance-system-design.md)
§5.1). That is an identity error, and
[`.claude/rules/grounded-answers.md`](../../.claude/rules/grounded-answers.md) rule 3
is what a held copy would break, by keeping a page asserting a relationship between
a named person and money that nobody stands behind any more. It is live rather than
theoretical: all 200 sitting members had a confirmed committee on 4 Sep 2026, and
the mixed `GET /api/v1/committees/{registration_number}/finance` answer carried that
person in `confirmed_for`. The committee HTML now reads that claim independently
from `/confirmation`; separating the API reads does not lengthen the HTML window.

**All 3 of the page's windows are 5 minutes, and each one has to be**, which is why
the header carries no long value at all:

- `s-maxage` is the floor and the only one that matters on its own. Inside it Vercel
  answers from what it holds and does not call the function, so shortening a stale
  window while leaving an hour here shortens nothing a reader experiences.
- `stale-while-revalidate` is served while a refresh runs behind the reader.
- `stale-if-error` is served when the function cannot answer. The harm does not care
  why an old copy is handed out: a week-old page attaches money to the wrong person
  exactly as wrongly during an outage as outside one. §7's own permission to keep
  "older and labelled" figures through a failure is real and covers a response of
  dated figures; a money page carries an identity too, and a mixed response takes
  the shorter rule.

So the worst **page copy** a reader can be handed was generated **10 minutes** ago,
on every path including an outage. That bounds this hop and not what a reader sees:
the answer inside that page had already aged in the API's own cache before the page
was built, and until the deadline below existed the app then held it indefinitely.
The end-to-end figure is 20 minutes and it is set out under "How old a current claim
can be, end to end". The cost of this hop is real and named: outside those windows a
reader waits for the page function, and past them an outage returns the handler's own
503 instead of a dated page.

**Nothing clears a held page copy when a record changes**, which is why the window
length is the whole protection rather than a backstop. Vercel clears these on a
deployment and a campaign-money import makes no deployment; the warming job is a set
of GETs, which a held address answers from what it holds. Splitting the page rule by
what each address actually contains is
[issue 1985](https://github.com/alethical-org/alethical/issues/1985), and a short
window is safe with no such classification at all.

**Every window here is capped because nothing clears a held copy when a load
lands.** 4 events can move a money answer: a new campaign-money download release,
a new filed-totals or registered-filer release, a committee-to-legislator link
being confirmed, and one being withdrawn. None purges a cache today, so each cap
is what we accept being wrong by with no clearing at all. They go back to a week
only once clearing is proven for all 4
([#1979](https://github.com/alethical-org/alethical/issues/1979)), which is a
measurement rather than a judgement call.

**The clearing step exists in code and is switched off**
(`alethical/pipeline/cache_purge.py`). It decides which saved copies each of those
events makes false, and asks Cloudflare to discard exactly those, by prefix rather
than by address -- a money answer's address carries a query string and
purge-by-prefix discards every copy under a path whatever its query string. All 5
Cloudflare purge methods are on every plan including Free
([Cloudflare, 1 April 2025](https://developers.cloudflare.com/changelog/post/2025-04-01-purge-for-all/)),
and the limits that bind are 100 prefixes per request and 5 requests a minute.

A purge leaves the process only when **both** of these hold, and neither holds
today: a Cloudflare token carrying the **Cache Purge** permission on the
`alethical.com` zone (`CLOUDFLARE_API_TOKEN` plus `CLOUDFLARE_ZONE_ID`), **and**
`ALETHICAL_CLEAR_SAVED_ANSWERS=on`. Two conditions rather than one, so a token
turning up in an environment for another reason cannot start purging by itself.
Unarmed, each load and each review sitting prints the exact prefixes it would have
cleared and carries on. **A window lengthens on a measured purge and never on the
existence of purge code**, which is the whole reason the caps above are still caps.

**A clearing that is armed and fails is loud and never silent.** It prints a banner
naming the prefixes still being served and makes the command exit non-zero, and it
never undoes the publish or the decision -- the new state is correct and live, and
what failed is the step that tells Cloudflare to stop handing out the old one. A
clearing that failed quietly would be worse than none, because it would justify a
longer window it is not earning.

**A load clears twice, because the verdicts land about 72 minutes after the
figures.** A publish re-runs both money checks against what it just published, and
those write the `stated_split_state` and `money_out.stated_spending_state` a
committee page serves. Clearing only at publish time would replace a stale copy with
a fresh copy saying nobody compared this committee's figures. So the events are 5
rather than the 4 listed above.

**And proving it lifts the cap only where a response names nobody.** Clearing is
what stops a *stale* copy; the reason a response that can name a person is capped
is what happens in the window before a correction has propagated. So a
pure-figures route can lengthen once clearing is proven, and
`committees/{registration_number}/confirmation`, its compatible mixed `/finance`
answer (which also returns `confirmed_for`),
`legislators/{id}/campaign-finance` and every page the page function serves cannot.
The rule and where each side currently sits are in §23 of
[`docs/architecture/page-metadata-for-search-and-sharing-decisions.md`](../architecture/page-metadata-for-search-and-sharing-decisions.md).

**What a cache window does and does not touch.** Each money source carries its
own copy date inside the payload. Register `as_of` comes from its loaded snapshot;
payment dates come from the payment release. Report totals use the displayed
committee-year's own capture time, including retained older rows. The legislator
tab shares a report date only when all displayed committee dates agree in
Minnesota time; otherwise each stays beside its committee. A cached answer
therefore prints its own records' dates rather than a newer unrelated snapshot. A stale answer therefore stays honestly dated. That is not a reason a
stale answer is acceptable: an old figure with a truthful old date is still an
old figure, which is why the window is capped above rather than excused by the
date.

### How old a current claim can be, end to end

**A cache window bounds one hop. Nothing bounded the total until
[issue 2023](https://github.com/alethical-org/alethical/issues/2023), and the total
was the number that mattered.** Every hop above was short and every hop's own test
passed, and a reader could still be shown a member's name indefinitely: the answer
embedded in a page reached the app's store with no age attached, so the app stamped
it as fetched at first render whatever its real age, and no money read was ever
rechecked afterwards. A reader who left a committee page open was never asked to be
told again.

**The deadline is 20 minutes on a displayed claim about who currently holds office,
or whose committee this currently is.** It lives in
[`apps/frontend/src/lib/currentClaimFreshness.ts`](../../apps/frontend/src/lib/currentClaimFreshness.ts)
as `CURRENT_CLAIM_MAX_AGE_MS`, and it is the sum of the hops rather than a number
chosen beside them:

| Hop | Worst it adds | Set by |
| --- | --- | --- |
| API shared cache, before the page function reads the answer | 6 min | `PUBLIC_CACHE_CONTROL` (`max-age=60` + `stale-while-revalidate=300`) |
| Page cache, before that page reaches a reader | 10 min | `OK_CACHE` in `api/page.ts` (`s-maxage=300` + `stale-while-revalidate=300`) |
| The reader's own browser | 4 min | the remainder, and it is a grace period rather than a working window |

`currentClaimDeadlineFitsTheChain` asserts that sum in a test, so raising a cache
window without raising the deadline fails rather than quietly outliving the figure
published here.

The 4 conceptual current reads are committee confirmation, legislator campaign
finance, campaign-finance name search and campaign-finance summary. Their query
roots are `committee-confirmation`, `legislator-campaign-money`,
`campaign-finance-name-search` and `campaign-finance-summary`. The default mixed
finance endpoint is a compatibility alias for the same current claim, not a fifth
conceptual read. The dated-only finance query is keyed by registration and year;
confirmation is keyed by registration alone. Only a confirmation refresh renews
that committee ownership claim. Changing year or refreshing figures cannot.

**Past the deadline the relationship is withheld and every dated figure stays.**
That split is the whole point: a filing carries the period it covers and the day we
copied it, so §7's "older and labelled beats blank" still governs the money
(`docs/architecture/campaign-finance-system-design.md` §7). A claim that a committee
belongs to a named person carries no such date and goes wrong silently the moment
somebody takes the confirmation back, which is the identity error
[`.claude/rules/grounded-answers.md`](../../.claude/rules/grounded-answers.md) rule 3
exists to prevent. Reaching the deadline asks the service again first, so only a
reader whose recheck cannot complete sees anything withheld.

**A withheld claim gets its own words and never the "nobody has confirmed one"
state.** Those are different facts, and swapping in the second would replace a claim
we cannot vouch for with one that is plainly false. The 2 sentences are
`CONFIRMED_MEMBER_WITHHELD_LINE` and `confirmedCommitteesWithheldLine` in the same
file.

**A validation time is a fourth kind of time on these payloads and is served as a
body field, `current_claim_validated_at`.** Not a header: the page function reads
the body to write a page's first words, and the app's own store never sees a header
at all, so a header alone reaches neither. It is deliberately distinct from
`reported_through` (the period a figure covers), `fetched_at` and `as_of` (the day we
copied a publication from the Board). Only the validation time expires.

**Ages are durations added, never 2 clocks subtracted.** A reader's clock can be
wrong by hours, and `now - validated_at` across 2 machines would then read a stale
claim as fresh, which is the failure the whole mechanism exists to stop. So the
caches report what they added through `Age`: the page function reads it off its own
API response and writes it onto the seeded entry, and the API lists it in
`Access-Control-Expose-Headers` so a browser is allowed to read it on a read the app
makes itself. The app then adds only elapsed time from its own clock. Where `Age` is missing or hidden the app
assumes the worst its window allows, so a header we cannot see costs freshness
rather than honesty.

**What still waits on the clearing key.** Clearing a held copy after a publication, a
confirmation, a withdrawal or an officeholder change needs a Cloudflare token only
the maintainer can create
([issue 1979](https://github.com/alethical-org/alethical/issues/1979)): My Profile →
API Tokens → Create Token → Create Custom Token, permission **Zone → Cache Purge →
Purge**, zone resources **Include → Specific zone → alethical.com**, saved as the
`production-keys` GitHub environment secret `CLOUDFLARE_API_TOKEN` and as the same name in
the production environment. The zone's own id is on the Cloudflare dashboard's overview page and is
saved as `CLOUDFLARE_ZONE_ID`. Until both exist the deadline is the whole protection
rather than a backstop, which is why it is 20 minutes rather than merely shorter than
a day.

**How a purge is proved, once the token exists.** Read the address twice so a copy is
saved and `Age` is climbing, run the clearing with
`ALETHICAL_CLEAR_SAVED_ANSWERS=on`, then read the same address again and check that
`Age` came back small or absent instead of continuing from where it was. On a cache
hit Cloudflare does send `Age` and it increments correctly -- measured 8 Sep 2026, 8
reads of one live money page at 12, 15, 18, 21, 25, 28, 31 and 34 seconds -- and on a
revalidation it sends no `Age` at all, so a purged address returning no `Age` or a
small one is the signal. Run it once per event, because the prefixes differ per
event, and read back from more than one machine: Cloudflare holds a copy per edge
server, so a read-back from one machine proves less than it looks.

**A deployment resets Vercel's page cache whatever the header says**, so
`.github/workflows/warm-money-pages.yml` re-reads the money addresses after each
successful production release and once a day as a floor. Production releases come
from Vercel's own Git connection rather than from
`.github/workflows/vercel-deploy.yml`, which is hand-run only; that connection
posts a GitHub deployment, which is the `deployment_status` hook the warmer
listens on. A GitHub runner warms whichever edge location it reaches rather than
every location worldwide, so the long window is what keeps a location warm once
any reader has touched it and the job covers the release reset and a quiet day.

**Warming is not clearing.** The job sends ordinary GETs, and a GET against a
held-but-stale address is answered *from* the held copy rather than replacing it.
So warming makes a first reader fast and does nothing whatever about a corrected
record. Nothing in the daily schedule counts toward the clearing story above.

**Warming only counts if it saves the copy a browser reads, and until 8 Sep 2026 it
did not.** Cloudflare's default cache identity includes the `Origin` header a
browser attaches when the site asks the API, and the API answers it with
`Vary: Origin`. The warming job and `api/page.ts` sent no such header, so every read
they made saved a copy under a different identity: measured on one address that day,
MISS then HIT with no `Origin`, then MISS again with the browser's. Both now send
`Origin: https://www.alethical.com`, and any origin-share reading taken before that
change describes a cache the warmers were not warming
([issue 2120](https://github.com/alethical-org/alethical/issues/2120);
[`api-cdn-setup.md`](api-cdn-setup.md) holds the measurement table).

**Cloudflare holds a separate copy per edge server, so an occasional slow read
survives all of this and is not a fault.** Measured 4 Sep 2026: 4 reads of
`/campaign-finance/outside-spending` seconds apart from one machine all returned
`HIT` with ages of 16, 72, 23 and 26 seconds, which is 4 stored copies on 4
servers rather than 1 copy ageing. A read that lands on a server holding no copy
still pays the origin, measured at 2816 ms in the same session while other money
addresses were answering in 100-180 ms. A cache window governs how long each
server keeps a copy it already has; it cannot put one on a server that has never
served that address.

The practical reading: where a copy exists a money read costs 0.10-0.23 s against
2.8-2.9 s at the origin, and that is what this buys. It is not a guarantee that
no reader ever waits, and a measurement that treats a single synthetic address as
proof of retention is measuring which server it landed on as much as the window.

**Caching hides an origin cost; it does not remove one, so the origin gets fixed
too.** A forced cache miss is what a reader waits for whenever an edge has served
nobody inside the window, and on 4 Sep 2026 that was 2.91 / 2.75 / 2.73 s across 3
runs of `/campaign-finance/outside-spending` while `/readyz` answered in 0.17-0.19 s
from the same container: the server was awake and the database work was the whole of
it. Narrowing those reads for
[#1966](https://github.com/alethical-org/alethical/issues/1966) brought the same
forced miss to 0.46 s on 7 Sep 2026, against a health check of 0.16 s on the same
run, so what a reader now waits for on a miss is 0.30 s of money work rather than
2.6 s. What that leaves is on **What an uncached money answer spends its time on**
below.

Measured before and after for
[#1966](https://github.com/alethical-org/alethical/issues/1966) acceptance
criterion 4: cold reads of 2975 / 1265 / 541 ms became 126 / 151 / 100 ms after
sitting idle past the old window, confirmed on 3 probe addresses no other reader
could request so the idle gap was guaranteed rather than assumed.

## Each screen downloads with its own route

Screen code is downloaded on demand when the router first needs its screen group
([#1966](https://github.com/alethical-org/alethical/issues/1966),
[#491](https://github.com/alethical-org/alethical/issues/491)). The 13 September local
web export for [issue 2012](https://github.com/alethical-org/alethical/issues/2012)
names 1 `index-*.js` file in its HTML, with the Expo runtime inside it. The app then
fetches the screen files it needs. The earlier production build named 3 files: the
runtime, shared code and entry program. The dated measurements below describe that
earlier shape; the new local result and its tradeoff have their own section below.
`docs/operations/deployment.md` § What a web release ships owns the mechanics.

The `/admin/site-metrics` and `/admin/operations` screens share 1 on-demand download through
`apps/frontend/src/screens/metricsScreens.ts`. The single import target in
`apps/frontend/src/navigation/screenChunks.ts` keeps their shared report code out of the
initial common download. Opening either route fetches both screens' code, but private
report data still requires the server's administrator permission check.

Measured on the production build, uncompressed: 1 file of 2,399,276 bytes became a
first-loaded set of 1,715,154 bytes across 3 files, plus a screen file of 11,567 bytes on
`/money/committees`, 13,322 on `/money/races` and 31,432 on `/money/outside-spending`. A
campaign-money reader no longer downloads the bill page (133,346 bytes), the address
lookup (55,866), the traffic dashboard (41,340), the answer page (28,842) or either chat
screen.

**The home page is not drawn under the address a reader asked for.** Every address puts the
home tab beneath itself so the in-app back button has somewhere to go
(`stateFromPathname` in `navigation/webRoutes.ts`), and a stack draws the screens beneath
the top one, so the heaviest screen we have was being downloaded and run under every other
page: 17,736 bytes and the whole marketing page, for a reader who was never going to see it.
`HomeRoute` now draws nothing while it is covered, and draws when a reader goes back to it.

**Everything sign-in arrives when somebody needs it, the client that talks to the sign-in
service included** ([#1976](https://github.com/alethical-org/alethical/issues/1976)). The
section below owns that change and its measurements.

### Recover failed downloads without losing a working visit

Fixed install metadata, keyboard-focus CSS and browser-fill CSS are emitted in
`public/index.html` rather than injected by the startup program. Their values and
selectors are unchanged and the browser-fill test pins the HTML to the CSS source.
This keeps recovery available in the initial download without raising the size limit.

Automatic release recovery is limited to startup before the first screen draws.
The required initial screen preload and the same-origin program-file error
listener share a 1-reload-per-tab budget (`alethical.release-program-reload`).
If browser storage is unavailable, neither path reloads automatically. The
in-memory `__alethicalScreenDrawn` flag closes automatic recovery once a screen
draws; it does not depend on an arbitrary delay or successful address lookup.
No address, account, draft or request data is saved by this recovery mechanism.

Every use of `loadOnDemand` declares whether it loads a screen, a section or
optional content. A rejection after that component has been removed is ignored.
Optional and section downloads never request an automatic whole-page reload.
An active screen can request startup recovery only while the shared startup gate
is open. Later screen and section failures remain local, keep the navigator
mounted, and reuse **This page hit a problem**, **Reload the page to try again**
and **Reload page**. Optional content uses its declared fallback or disappears
cleanly. These decisions keep Back usable and protect unrelated results and
unsent text rather than replacing the whole application with an error screen.

A failed sign-in download opens the same recovery view in a browser modal dialog
with **Close**, so it stays visible without moving the public screen. Closing it
retains the public form or results. Keyboard focus stays inside the dialog and
Escape closes it; the browser returns focus to the opening control. Reload and
Close use the approved green-button pointer hover and keyboard-focus treatments.

The shared money-details preload also leaves recovery to its existing local
failure view and explicit refresh action. A failed optional download must not
reload accepted filing figures or unrelated forms, even when it was requested
ahead of a click. The HTML error listener uses the same screen-drawn gate so it
cannot bypass the application-level policy.

An explicit reader-requested reload still follows each feature's privacy rules.
Candidate addresses remain only in temporary memory, so a reload clears them;
the legislator finder keeps only the matched districts in the browser link and restores
a found address and result from the tab's own memory.
Preventing unwanted reloads does not authorize saving private input to restore it.
The feature owners are [find-my-candidates-guide.md](../product-onboarding/find-my-candidates-guide.md)
and [find-my-legislator-guide.md](../product-onboarding/find-my-legislator-guide.md).

Acceptance covers a required startup failure, exhausted or unavailable recovery
storage, a failure after a working screen, a component removed before rejection,
optional prefetch failure, local failure and explicit reload, and Back to retained
results. Browser checks retain safe unsent form text and successful search results
while late failures settle. A simulated late failure proves this recovery path;
it does not identify the cause of an uncaptured visitor reset. Native autofill and
keyboard completion require actual supported-device evidence, as required by
[design-principles.md, Build acceptance for controls](../design/design-principles.md#build-acceptance-for-controls).

### The 8 September build: 2 screens put a shared part in the first download

In that build, a part 1 screen read was downloaded with that screen and cost a reader
who never opened it nothing. A part 2 or more screens read went into the shared file
every reader downloaded (`__common-*.js`). Measured 8 Sep 2026 with 2 probe modules built
for the purpose: the one imported by 1 screen landed in that screen's own file, and the one
imported by 2 screens landed in `__common-*.js`.

Under that build rule, taking a part out of the program every page needs
(`index-*.js`) bought a reader nothing unless exactly 1 screen was left reading it,
and it could cost. Brotli compresses a file against
the text already in that file, and `__common-*.js` is a sixth the size of `index-*.js`, so the
same part is dearer in the smaller one. Measured 8 Sep 2026 on
[`lib/committeeMoney.ts`](https://github.com/alethical-org/alethical/blob/main/apps/frontend/src/lib/committeeMoney.ts):
5,064 bytes inside `index-*.js`, 6,077 inside `__common-*.js`, for the identical file.

Read a module's cost in the bytes a reader receives, never in the bytes the file holds.
On 8 September, `lib/committeeMoney.ts` was 16,528 bytes of the built program once
minified and 4,997 bytes of what a reader downloaded, because English prose beside more English prose compresses about
3 to 1. A saving quoted from the first number is roughly 3 times the saving there is.

### What every committee page's words cost a reader who opens the homepage

On 8 September 2026, `lib/committeeMoney.ts` held every sentence a committee's money
page could print, and the address table reached it through
[`lib/paymentsUnderName.ts`](https://github.com/alethical-org/alethical/blob/main/apps/frontend/src/lib/paymentsUnderName.ts),
so every reader downloaded all of them. It cost 4,997 bytes of the 391,752-byte first load,
about 1 byte in 78.

In that 8 September build, removing it from the browser entirely measured 387,768
bytes, a floor the then-current shared-code rule could not reach. 48% of the file,
counted in source characters, was read by 2 or more screens: the
money cards a legislator's profile draws are the same cards a committee page draws
([`components/campaignMoney/MoneyCards.tsx`](https://github.com/alethical-org/alethical/blob/main/apps/frontend/src/components/campaignMoney/MoneyCards.tsx)),
and 3 more screens read the closed-committee chip. That half landed in `__common-*.js`
wherever it was put, so a reader still paid it. Cutting the other half loose measured about
2,000 bytes, against splitting 1,530 lines of reader-facing sentences 3 ways under a rule
that no word may change.

That measurement originally closed
[issue 2070](https://github.com/alethical-org/alethical/issues/2070), which was filed
against the 39,747-byte reading with a goal of reducing the download limit.
Removing every first-load import of that module was built and measured on 8 Sep 2026
and made the first load 1,013 bytes **bigger**, because the module left `index-*.js` for the
dearer `__common-*.js` and 7 screens still read it.

The ordered campaign-money speed work reopened
[issue 2070](https://github.com/alethical-org/alethical/issues/2070) on 13 September.
It moves the genuinely single-screen parts instead of moving the entire module into
the common download. The 49 committee-screen exports stay in `lib/committeeMoney.ts`,
21 standalone-payment exports move to `lib/committeePaymentsPage.ts`, and the 48
shared exports live in `lib/committeeMoneyShared.ts`. Both browser screens and the
first-HTML readers use these same definitions. Every original declaration and every
reader-facing string is preserved.

Measured with the actual public production settings and a cleared export cache,
the intermediate first download fell from 392,674 to **389,287 bytes**, a saving of
**3,387 bytes** after the separate ownership-read change. The entry program fell
from 340,333 to 336,944 bytes; the common file changed from 50,725 to 50,727; the
runtime stayed at 1,616. This is a configured local comparison, not a hosted result
or permission to lower the production limit. The subsequent local shared-code
change is recorded below; hosted production measurements remain pending.

`committeePageImports.test.ts` follows value imports from the entry and every lazy
screen. Each route-only text file must have no entry path and exactly its own
screen as a consumer. In-memory bad imports prove it catches both a first-load
edge and an unintended second screen consuming the route-only words.
The 2,695-test frontend suite passes. Docs check: the API contract and reader
wording are unchanged by this move; this decision record owns the download change.

**The earlier production build moved shared code between first-load files.** Its
HTML named 3 files, including one holding parts used by more than 1 screen. Expo
filled that file with `extractCommonChunk` in `@expo/metro-config`, so moving code
out of the entry program did not necessarily remove a byte from the first download.
These 3 production measurements predate the 13 September serializer change:

- Taking the committee-money library out of the router's reach, which counting source bytes
  said was worth 5,697, saved **21 bytes**: the program lost 32 and the shared file gained 11.
- Pointing `data/api.ts` at the 6 bill-status helpers it uses, instead of at the whole
  bill-page file, made the first load **1,164 bytes larger**: every byte of that file moved
  from the program to the shared file, and the new module boundaries cost the difference.
- Making everything sign-in arrive on demand was worth 260,702 by the same counting method,
  and saved **50,963**: the program lost 38,927 and the shared file lost 12,036 as well,
  because what came out of both went into a download only a reader who signs in fetches.

Under that earlier rule, leaving the first download required exactly 1 later
consumer. Counting bytes in the entry program alone measured where code sat, not
what a reader downloaded. The budget check counts every program file named by the
HTML, whatever their number (`apps/frontend/scripts/check-first-load-budget.mjs`).

**And that check cannot see a deferred download that something asks for anyway, so compare it
against a real browser rather than assuming they agree.** It counts the files the built page
names, which is right, and a download the running app then fetches immediately is invisible to
it. Measured live on 7 Sep 2026, median of 5 loads with a fresh browser context per load: the
sign-in dialog had been given its own download, and `SignInModalProvider` drew it on every page
with `open` false, so the fetch started the moment the provider mounted and its 8,694 bytes
landed **before** the app first drew. The check reported 439,253 and a reader was receiving
452,893. Nothing about either number looked wrong. A deferral is only real once a browser has
been watched not making the request.

**The earlier evaluation found no deferral path to the 300,000-byte target on
[#1966](https://github.com/alethical-org/alethical/issues/1966).** It measured the
framework beneath the app:
`react-native-web` 249,244 minified bytes, `react-dom` 178,881, React Navigation about
158,000, the query library 79,724 and `react-native-svg` 47,415. Its conclusion depended
on the then-current rule that code used by 2 screens entered the first download.
The 13 September local change removes that rule for production web exports and
reaches 338,333 compressed bytes, still above 300,000. The earlier figures remain
evidence of that build, not a lower bound for a different serializer.

The 2 costs, both accepted:

- **A first visit waits for its screen file after the program lands.** The app does not
  draw until that file arrives, so the server's readable text stays up rather than being
  replaced by an empty box, and the wait replaces part of a longer wait rather than adding
  to it.
- **A later click waits for a screen nobody has downloaded yet.** These files are small,
  and warming the next screen on hover is a separate item on
  [#1966](https://github.com/alethical-org/alethical/issues/1966).

## The 300 ms every page waited before asking for a record, 16 September 2026

**A screen's file was already in the browser and the screen still could not draw for
300 ms, so every page's first record request left a third of a second late**
([#2222](https://github.com/alethical-org/alethical/issues/2222)). The wait is gone:
a piece the browser already holds is now drawn straight, with nothing held back.

React's `lazy` can only read a downloaded piece through a promise, and a promise is
answered after the draw that asked for it, so the first draw always puts an empty marker
in that slot. React then refuses to reveal whatever replaces a marker until 300 ms have
passed, so a slow piece cannot flash an empty box and disappear (`FALLBACK_THROTTLE_MS`
in React). The screen's file is fetched before React starts
(`apps/frontend/src/navigation/screenPreload.ts`) and then went through `lazy` anyway, so
every address paid that 300 ms for a file it already had. The screen mounted 300 ms late,
and the reads it fires on mount left with it.

Measured against production on 16 September 2026, 1280x900, 5 loads of each address with a
brand-new browser and no cache, on an unthrottled connection. The figure is the wait
between the screen's own file finishing and the first request to the data service.

| Address | Wait | Range |
|---|---:|---|
| `/` | 273 ms | 265 to 274 |
| `/bills` | 273 ms | 262 to 279 |
| `/bills/HF2` | 274 ms | 267 to 277 |
| `/legislators` | 269 ms | 258 to 275 |
| `/legislators/aaron-repinski` | 276 ms | 273 to 284 |
| `/legislators/aaron-repinski?tab=money` | 274 ms | 257 to 276 |
| `/money` | 267 ms | 251 to 272 |
| `/money/search?q=smith` | 275 ms | 268 to 275 |

40 loads across 8 addresses, every one between 251 and 284 ms, with no long task anywhere
in the window and nothing downloading. A wait that is the same on every address, spends no
processor time and waits on no answer is a clock rather than work, and the clock is that
300 ms.

**Named from a recording rather than guessed.** A Chrome trace of a first visit to
`/legislators/aaron-repinski?tab=money` shows 955 tasks in the window adding up to 60 ms
of work, a single timer installed for exactly the remaining part of a fixed deadline, and
the deadline being React's own throttle: 2 separate timers set 44 ms apart, for 288 ms and
244 ms, both landing on the same instant. The first record request left 16 ms after that
instant.

**Before and after, on the same local release build served beside a copy of the live data
service**, 3 loads of each address at each speed. The figure is the moment the first record
request left, counted from the start of the load.

| Speed | Address | Before | After | Sooner |
|---|---|---:|---:|---:|
| Unthrottled | `/bills` | 451 ms | 157 ms | 294 ms |
| Unthrottled | `/legislators/…?tab=money` | 447 ms | 165 ms | 282 ms |
| 1,600 kbit, 150 ms, processor 4x slower | `/bills` | 8,014 ms | 7,759 ms | 255 ms |
| 1,600 kbit, 150 ms, processor 4x slower | `/legislators/…?tab=money` | 8,402 ms | 8,131 ms | 271 ms |
| 400 kbit, 400 ms, processor 6x slower | `/bills` | 8,001 ms | 7,780 ms | 221 ms |
| 400 kbit, 400 ms, processor 6x slower | `/legislators/…?tab=money` | 8,392 ms | 8,150 ms | 242 ms |

**The throttled totals belong to a plain local file server under an emulated slow
connection and describe no visitor.** What the 2 columns share is the build, the server and
the profile, so the difference between them is the finding and the totals are not.

**The reader sees the app sooner too, not only the records.** On the same local build the
app's own words reached the screen at 452 to 487 ms before and 145 to 146 ms after on
`/bills`, because the empty marker was the whole page for those 300 ms. On production a
server-written text snapshot covers that moment, so what a reader gains there is the app's
own chrome and its records arriving earlier rather than an empty page ending sooner.

**On the live site after the release**, same probe, same window, 5 loads of each address
with a brand-new browser and no cache. The wait between the screen's own file finishing and
the first request to the data service, against the table above:

| Address | Before | After |
|---|---:|---:|
| `/` | 273 ms | 37 ms |
| `/bills` | 273 ms | 30 ms |
| `/bills/HF2` | 274 ms | 35 ms |
| `/legislators` | 269 ms | 30 ms |
| `/legislators/aaron-repinski` | 276 ms | 28 ms |
| `/legislators/aaron-repinski?tab=money` | 274 ms | 27 ms |
| `/money` | 267 ms | 35 ms |
| `/money/search?q=smith` | 275 ms | 27 ms |

All 8 live addresses draw the same words to the character as before, and so do `/about`,
`/read`, `/find-my-legislator`, `/money/committees` and an unknown address.

**No piece draws an empty marker any more, whether or not anything fetched it ahead of
time.** Fetching ahead of time was the only escape from the 300 ms while the marker
existed, so it reached a first load and missed every click; the marker itself is gone
("A click stopped waiting 300 ms for nothing" below). A piece nobody fetched ahead of
time now costs the frame it takes to arrive.

**Fetching a piece ahead of time still goes through `loadAndRemember` in
`apps/frontend/src/lib/loadOnDemand.tsx`**, which is what lets the piece draw in its very
first frame rather than a frame or 2 later. `apps/frontend/src/navigation/__tests__/screenPreload.test.ts`
fails if a fetch-ahead path stops going through it, and
`apps/frontend/src/lib/__tests__/loadOnDemand.test.tsx` fails if a piece the browser
already holds stops drawing straight away.

## A click stopped waiting 300 ms for nothing, 22 September 2026

**Clicking a link inside the site took 307 to 356 ms to put the next page's records on
screen, and most of that was the browser sitting there fetching nothing.** The wait is
gone: on the same local build, 7 journeys, 5 clicks each, every journey lands 247 to 316
ms sooner ([#1988](https://github.com/alethical-org/alethical/issues/1988)).

The cause is the one named in "The 300 ms every page waited before asking for a record"
above, in the one place that fix did not reach. A screen this tab has not drawn before was
drawn through React's `lazy`, which can only read a downloaded piece through a promise, so
the first draw put a waiting marker in the slot and React then refused to reveal what
replaced it for 300 ms (`FALLBACK_THROTTLE_MS`). A first load escaped that by fetching the
screen before React starts and remembering it; a click had no such escape, so every click
to a screen the reader had not already opened paid the full 300 ms. **The screen's own
record requests were held back with it**, because the screen is what asks for them and it
could not mount until React revealed it.

The fix is to stop putting a screen behind a waiting marker at all. `loadOnDemand` fetches
the piece itself and draws it the moment it arrives, with an empty slot in between, which
is what the slot held before anyway. `components/campaignMoney/MoneyDetailsOnDemand.tsx`
already drew its chart this way for the same reason.

**The evidence that the wait was a clock rather than work.** On `/money` the 3 money
destinations already have both their screen file and their records fetched ahead of the
click, so a click to `/money/committees` downloads nothing at all. It still took 308, 309,
308, 307 and 309 ms. Meanwhile a second click to a screen this tab had already drawn once
took 20 to 33 ms over the identical navigation, which also rules out the navigator's own
work: that is the same for both.

Measured against production on 22 September 2026, unthrottled, 1280x900, brand-new browser
per run, 3 clicks of each. **Click** is from the click to the destination's records being on
screen. **Last fetch done** is when the final thing the browser asked for before the gap
finished arriving. **Then nothing** is the stretch between those 2 in which the browser
asked for nothing and finished nothing.

| Journey | Click | Last fetch done | Then nothing |
|---|---:|---:|---:|
| `/` to `/bills` | 350 ms | 48 ms | 263 ms |
| `/money` to `/money/committees` | 310 ms | 19 ms | 291 ms |
| `/money` to `/money/races` | 329 ms | 20 ms | 309 ms |
| `/money` to `/money/outside-spending` | 344 ms | 22 ms | 284 ms |
| `/money/committees` to a committee | 319 ms | 55 ms | 264 ms |
| `/bills` to a bill | 322 ms | 39 ms | 283 ms |

On the first, fourth and sixth the gap ends with the destination's own record request
leaving, at 311, 306 and 311 ms, which is the screen finally mounting and asking.

**Before and after, on the same local release build served beside a copy of the live data
service**, 5 clicks of each journey at each build. A local build carries no server-written
text, so only the click is comparable there.

| Journey | Before | After | Sooner |
|---|---:|---:|---:|
| `/` to `/bills` | 415 ms | 130 ms | 285 ms |
| `/money` to `/money/committees` | 308 ms | 36 ms | 272 ms |
| `/money` to `/money/races` | 311 ms | 60 ms | 251 ms |
| `/money` to `/money/outside-spending` | 365 ms | 49 ms | 316 ms |
| `/money/committees` to a committee | 315 ms | 68 ms | 247 ms |
| `/bills` to a bill | 332 ms | 77 ms | 255 ms |
| `/` to `/legislators` | 404 ms | 141 ms | 263 ms |

**The warming written for the money pages was defeating itself**, which is why 2 of those
journeys downloaded nothing and still waited. `useWarmMoneyDestinations` and
`usePrefetchCommitteeMoney` in `apps/frontend/src/hooks/useAppQueries.ts` fetched their
screen files by calling the loader directly, so the file arrived and nothing recorded that
it had, and the screen went through the waiting marker anyway. Both now go through
`loadAndRemember`. A test in
`apps/frontend/src/navigation/__tests__/screenPreload.test.ts` fails if either goes back.

**On the live site after the release, a click beats arriving fresh on every journey.**
The honest reader-facing pair is the click against the server-written text a fresh arrival
shows first, because those are the 2 moments a reader waits for. Same probe, same window,
3 clicks of each, production before and after.

| Journey | Click before | Click after | Fresh text, after | Click beats text by |
|---|---:|---:|---:|---:|
| `/` to `/bills` | 350 ms | 112 ms | 195 ms | 83 ms |
| `/money` to `/money/committees` | 310 ms | 50 ms | 143 ms | 93 ms |
| `/money` to `/money/races` | 329 ms | 63 ms | 140 ms | 77 ms |
| `/money` to `/money/outside-spending` | 344 ms | 55 ms | 362 ms | 307 ms |
| `/money/committees` to a committee | 319 ms | 109 ms | 163 ms | 54 ms |
| `/bills` to a bill | 322 ms | 66 ms | 150 ms | 84 ms |
| `/` to `/legislators` | 340 ms | 92 ms | 130 ms | 38 ms |

Before, a click was 121 to 157 ms behind that text on 6 of the 7 journeys and level on the
seventh. The fresh-text column moves run to run with the connection, so read the click
column as the finding and that one as its company.

**The unit suite cannot pin the 300 ms**, and it is worth saying so rather than implying
the tests cover it: React's throttle does not fire under jsdom, where a piece that resolves
after 20 ms still draws within 60. What the suite pins is the behaviour around it, and the
probe is what measures the wait. `apps/frontend/scripts/report-click-cost.mjs` reproduces
every figure above; it reads public pages and answers every beacon request locally, so no
measurement of a robot enters our real-visitor records.

**The before and after here are lab figures on a stated build and connection**, and the
thing they share is everything except the change. Cloudflare could not check them on real
visits on the day they were measured; the section directly below is what changed that, and
a window after 22 September 2026 can be read against these.

## Clicking is measurable on real visits, 22 September 2026

**A click inside the site now reaches Cloudflare's records as a click, and a first load's
figure stops being cut short.** Both came from one program moving: the page gives its history
entry an identifier before Cloudflare's speed beacon is parsed instead of about 300 ms into
the visit ([issue 2336](https://github.com/alethical-org/alethical/issues/2336)).

**What the call was doing.** Every history entry carries an identifier that the Back button,
the named return links that skip intermediate filters, and scroll restoration read
(`apps/frontend/src/navigation/webHistory.ts`). Attaching it needs `history.replaceState`,
and the call passes no address at all, so nothing about the address changes. The beacon still
counted it. Read from the beacon's own program: its handler listens for the browser's navigate
event, which `replaceState` fires whether or not the address moves, and on that branch it
compares no addresses; only its fallback branch, for browsers with no Navigation API, compares
them. So the call was indistinguishable from a reader clicking a link.

**Two things that cost, not one.** The record it opened went into the same population as real
clicks, carrying the app's paint timed from the page load, which is where the 7,616 ms on
[issue 1988](https://github.com/alethical-org/alethical/issues/1988) came from. And opening a
record **closes** the one before it, so the page-load record ended at that call and the app's
own largest paint was booked to the phantom instead. Measured on a slow visit to `/money`, 400
kbit and a processor 4 times slower: the page-load record read **724 ms** for a page whose app
drew at 9,428 ms, and with the entry written early the same record read **9,520 ms**. On a fast
visit to `/` the same pair read 156 to 216 ms against 260 to 304 ms. Which of the 2 a visit
produced was a race between the app's paint and the call.

**So the published sitewide main-content figure is expected to rise, and nothing about the
site got slower.** Every figure before 23 September 2026 was capped at that call.

**A real click does report a figure**, which an earlier reading denied. Cloudflare sends a
record's figures when the reader's **next** move begins, so a probe that clicked once read
nothing and concluded clicks were unmeasurable. Clicking twice against production on
22 September 2026: `/` to `/bills` reported 103 ms and the click back reported 35 ms, from the
beacon's own payloads. `apps/frontend/scripts/report-page-load-beacons.mjs` clicks twice for
this reason and prints whether a record existed before anyone clicked.

**Two limits stay, and both are printed rather than remembered.**
`scripts/report_page_speed_by_address.py` reports clicks in their own table beside first loads,
under the same 50-measurement floor, and asks Cloudflare nothing for a window starting on or
before 22 September 2026, printing the reason instead: those windows hold records that cannot
be told from clicks afterwards. And a reader's **last** move is never reported at all, because
nothing after it closes the record, so a real-visitor click figure describes visits that
carried on. `apps/frontend/scripts/report-click-cost.mjs` remains the way to measure a click on
a build that has not shipped, and the only way to measure a last move.

**What was checked before believing any of it.** The 8 journeys the identifier exists for, on
the built site against production data: a cold arrival, 2 clicks in and the Back button out,
scroll position restored on the way back, a reload mid-journey keeping its place, Back still
working after that reload, a shared link opened cold with nothing behind it, and the named
return link on a spender's page landing back on the filtered browse view. All 8 behave
identically on the built site before and after.

## A reader who scrolls the served text keeps their place, 10 December 2026

**When the app replaces the served text, the passage the reader was looking at stays where it
was on screen.** The served text scrolls inside its own box, and the app draws a new scroller
that starts at the top; without this, a reader who scrolls in the first moments of a visit is
sent back up a page or more. `apps/frontend/src/lib/snapshotReadingPosition.ts` records the
reader's place on every scroll of the served text: the links and headings nearest the middle
of the window, with where each sat. When the app draws, it finds the app's own copy of the
nearest one (exactly 1 match outside the top bar), skips any the app draws where the page
cannot scroll to or in a column pinned on screen (the wide bill page's side column, whose
links stay put while the text scrolls), and scrolls the app so that passage sits where it was. Content that arrives
later moves it again; the browser's own scroll adjustments within 200 ms of a change are lined
up again too. The reader's own wheel, touch, click or key, any other scroll, a change of
address, or 10 seconds ends it. An address with a section (`#…`) goes to that section instead.
The position it settles on is saved for Back, so Back returns to the same place.

The code loads as its own small file, requested only when served text is on the page and
finished before the app draws, so the first download grows by 115 bytes (296,112 against
295,997 on the same local build). If the file fails to load, the app draws without it.

**Measured** against live served pages with the app's code held 400 ms, a 900 px scroll at
0.2, 0.6 and 1 second, and the movement of the passage nearest the window's middle:

| Page | Width | Before | After |
|---|---:|---:|---:|
| Bill (`/bills/94-2025-HF1596`) | 390 | 1,094 px | 0 px |
| Bill | 820 | 1,900 px | 0 px for the held heading; 57 px 1 screen down |
| Bill | 1280 | 1,009 px | 0 px |
| Profile (`/legislators/patty-acomb`) | 390, 820, 1280 | 446 to 540 px | 0 px |
| Money (`/money/committees/wilson-dan-house-committee-19228`) | 390, 820, 1280 | 1,008 to 2,094 px | 0 px |

The 57 px on the tablet bill page is the app laying out the space between 2 headings
differently from the served text, not a lost place. Where the app had already drawn before
the 1 second scroll, neither version moved more than 11 px, except the profile at 1280,
which grows 916 px below the top after it draws on both versions.

`apps/frontend/e2e/snapshot-reading-position.spec.ts` runs in CI's built-site browser specs at
390, 820 and 1280: a scroll before the app draws keeps the same link within 2 px, a reader
still scrolling when the app arrives keeps their latest place, a later wheel wins, and a
reader who has not scrolled starts at the top. On a build without the fix the first check
moves 1,222 to 2,041 px.

## The deepest money pages draw from their first response, 17 September 2026

**A first visit to a money page shows the finished page once: the served text is the app's own
design, the app's first frame carries the records, and nothing white or half-drawn sits between
them.** Measured live before the change, cold browser, 1280x900, unthrottled, 1 load per address:

| Address | Served text on screen | Blank frame | App's first frame | What the reader then watched |
|---|---:|---:|---:|---|
| `/money/committees/…-20003?year=2025` | 482 to 510 ms | 516 ms | 547 ms | "Loading the contribution breakdown…" until the chart's code arrived at 636 ms, then the chart |
| `/money/committees/…-41363/payments?year=2025` | 292 to 455 ms | 461 ms | 504 ms | |
| `/money/payments?name=…&role=contributor` | none served | | 524 ms | placeholder rows until the list arrived at 1,193 ms |
| `/money/lobbying/principals/…-5359` | 878 to 947 ms | 952 ms | 989 ms | |
| `/legislators/jim-abeler?tab=money&year=2025` | 827 to 898 ms | | 930 ms | a skeleton until the record arrived at 1,361 ms; "Loading campaign money…" until 2,020 ms; the outside-groups card then pushed everything below it (a layout shift of 0.2078 at 2,036 ms) |

Five causes, each with the rule that follows from it:

- **The safe-area provider drew nothing until it had measured the window.** Given no starting
  metrics, `SafeAreaProvider` renders its children only once `insets` is set, and on the web that
  measurement lands a frame later, so every address painted an empty full-height box for about
  40 ms between the served text and the app. A browser window's insets are 0 before anything
  draws, so the app hands the provider the document's size up front
  (`apps/frontend/src/lib/initialWindowMetrics.ts`). The rule: a provider that gates the whole
  tree on a measurement is given the measurement it can already know.
- **The screen's file was chosen from the pathname alone.** `/money/payments?name=…&role=…` is
  one screen and bare `/money/payments` is the not-found page, so the fetch-ahead downloaded the
  not-found page's file (48,602 bytes) and the real screen then waited behind React's 300 ms
  marker. The whole address, query string included, chooses the file (`apps/frontend/index.ts`).
- **A read the page function had already made was made again by the app.** The legislator record
  (read here with the profile's own field list), the member's money answer on a money-tab
  address (carried with its age, because whose committee this is expires) and the first page of
  payments under a name are handed on under the hooks' own keys, and the payments-by-name page
  gets its rows as served text. The rule stands from
  [#1966](https://github.com/alethical-org/alethical/issues/1966): what the function read to write
  the page, the app draws from without asking again.
- **The committee screen's chart code arrived after the screen.** Fetched after the screen
  mounted, the card drew its figures under "Loading the contribution breakdown…" and then the
  same figures under the chart about 90 ms later, which read as an old page being replaced by a
  new one. The screen's loader waits for the chart piece and the payment reads' code
  (`committeeMoneyScreenPieces`), as the legislator tab's loader already did.
- **The served text looked like a different, older page.** It was a plain document in a system
  font; the app's design replaced it. It is now drawn in the app's design and typeface, with the
  fonts served from our own address so the typeface is in place at the first paint
  (`docs/architecture/page-metadata-for-search-and-sharing-decisions.md` §24 and §26).

Two costs, both accepted: the committee screen draws when its chart code has also arrived, about
40 ms after the screen file alone on a warm edge, and a first visit downloads the Libre Franklin
and Space Grotesk files (29,336 and 13,372 bytes) from this address before the first paint,
instead of after it from Google.

**Measured live after the release** ([pull request 2259](https://github.com/alethical-org/alethical/pull/2259)),
same conditions, 1 load per address. "Served text" is the first paint; "app" is the frame in
which the app's own page is complete, with its records. The served text and the app's frame
are now the same design, and the app's text is present in the very frame the served text
leaves, so no blank frame appears anywhere.

| Address | Served text | App, complete | Before: app's first frame, then |
|---|---:|---:|---|
| `/money/committees/…-20003?year=2025` | 652 ms | 929 ms, chart drawn | 547 ms, chart at 636 ms, loading line in between |
| `/money/committees/…-41363/payments?year=2025` | 173 ms | 306 ms | 504 ms |
| `/money/payments?name=…&role=contributor` | 487 ms, rows served | 638 ms, no request made | 524 ms, placeholder rows until 1,193 ms |
| `/money/lobbying/principals/…-5359` | 491 ms | 645 ms | 989 ms |
| `/legislators/jim-abeler?tab=money&year=2025` | 1,258 ms | 1,490 ms, card with figures | 930 ms, skeleton until 1,361 ms, "Loading campaign money…" until 2,020 ms |

The committee's 2 complete payment lists now take 350 to 430 ms per 250-row page at the
origin against 3.5 to 4.2 s before (the database change under "What an uncached money answer
spends its time on").

**The one number that moved the wrong way, and why it is kept.** The legislator money-tab
page's first paint moved from 827 to 1,258 ms, because the page function now waits for the
member's money answer (about 0.9 s at the origin) before it can hand it on. What that buys is
the page being complete at 1,490 ms instead of 2,020 ms, with no skeleton and no loading line
in between, and every figure on screen the moment anything is. The lever for that first paint
is the money read's own cost, which is the subject of the section below, not the page.

**One limit, measured rather than promised.** The served text paints in the app's typeface when
the font file has arrived, and on a cold visit that is decided by the race between the HTML and
the font: on `/money/committees/…-20003` the HTML took 507 ms, the font 161 ms more, and the
served text painted at 652 ms in the fallback face, swapping about 45 ms later. On the other
4 addresses the font landed before the first paint. `font-display: swap` is kept, because
holding text invisible for a font is the worse trade on the slow connections where the swap is
visible at all.

**The profile drew its money tab in 2 steps until the tab's code travelled with the screen.**
On a `?tab=money` address the profile's header drew at 1,383 ms with an empty band under the
tab strip, and the band filled at 1,490 ms when the tab's own piece landed: both profile screens
started that download in an effect after they mounted. `screenChunks.LegislatorProfile` now
waits for the tab's pieces when the address names the tab (`legislatorProfileScreenPieces`),
the same way the committee screen waits for its chart.

**What still waits on the data service, and where that is measured.** The committee page's 2
complete payment lists and the legislator tab's 11 yearly reads are origin reads on a
rarely-visited page; their statement counts and plans are the subject of "What an uncached money
answer spends its time on" below, and a committee's payment pages now carry the day-long money
window ("How long a nearby cache holds a public read" above).

## The homepage hero holds still from its first paint, 22 October 2026

**On the signed-out homepage nothing above the cards moves between the first paint and the
finished page, at any width.** The hero text is centred beside the **Follow the money** card on
a computer, so anything that changes that card's height moves the whole hero, and the text the
server sends first was not drawn in the homepage's layout at all. Measured on the live site
(release e14f1fc4), Chromium, 900px tall, by reading the hero eyebrow's position on every frame:

| What moved it | 1280px | 900px | 390px |
|---|---:|---:|---:|
| Served text replaced by the app: hero eyebrow | 33px down | 27px up | 69px up, 4px across |
| Served text replaced by the app: top bar links (every page) | 30 to 48px across | menu button added | menu button added |
| Filer count arriving 2 lines tall under a 1-line loading bar: card height | 33px | 7px | 33px |
| Card eyebrow swapping from Courier New to JetBrains Mono: card height | 2px | 2px | 3px |
| Libre Franklin arriving after the first paint (2 of 6 cold loads): hero eyebrow | 17.8px | 0 | 0 (introduction 31.5px taller) |

The browser's layout-shift score saw only the last 2 (0.0116 at 1280px): **it scores an element
that is replaced, rather than moved, as 0**, so the largest jump never counted. A frame-by-frame
position trace is the measure for a served-text handover.

The rules that follow:

- **The served homepage is drawn in the app's layout and sizes at every band**
  (`renderHomeSnapshot` in `apps/frontend/src/lib/pageSnapshot.ts`, styles under
  `.page-snapshot-home` in `apps/frontend/public/index.html`): the hero heading's size follows the
  same width formula, the money card shows the same loading state the app's first frame shows,
  and the social row is the same empty box the app fills about 50 ms later. A change to the
  signed-out hero, money card or the 2 cards after it changes both.
- **The shared served top bar is the app's `TopNav` at each band**: logo size, link colour and
  menu carets on computer, the outlined **Sign in**, and the menu button on tablet and phone. It
  is 83px tall on computer and tablet and 78px on phone, as the app's is. Candidate screens keep
  their own spacing and the compact green **Sign in** below computer width
  (`navigation: 'candidate'` on their snapshots). The bands switch at the app's own edges,
  below 768px and below 1100px, fractional widths included.
- **A loading placeholder takes the height of what replaces it.** The count's grey bar sits over
  an invisible, screen-reader-hidden copy of the line with 12 no-break spaces where the number
  goes, so no number is printed before it is read.
- **Text in a font that is not preloaded states its line height.** JetBrains Mono is not
  preloaded; with a stated line height its stand-in takes the same height.
- **Libre Franklin has a width-matched stand-in for the visits where it still arrives late**
  (`'Libre Franklin Fallback'` in `apps/frontend/public/index.html` and the type stacks in
  `apps/frontend/src/theme/tokens.ts`; the reasons and limits are in
  `docs/architecture/page-metadata-for-search-and-sharing-decisions.md` §24 (the served text's
  own typeface)). Measured on the homepage with the font held back, at every 4px from 320 to
  1920px: something moved at 37 widths against 120 with Helvetica, and the hero itself at 6 of
  206 computer widths (1104, 1184, 1296, 1300, 1532 and 1536px) against 32. The served count
  line holds its number's width with a fixed space, so it breaks where the app's does in either
  font.
- **On an event page the saved reading position waits for the app's header**
  (`apps/frontend/src/screens/redesign/EventScreen.tsx`). The app empties the served header
  before drawing its own, and a position saved in between is short by the header's height.

The browser check `apps/frontend/e2e/home-hero-still.spec.ts` runs in the static-build list on
every pull request. It holds back the app's code, the count, Libre Franklin and JetBrains Mono so each arrives
after the first paint, and fails if the top bar, the hero or the money card moves more than 1px.
Before release, every text above the candidate section sat within 1px of where the app draws it
at 13 widths from 320 to 1920px.

**One limit:** the candidate section below the 2 cards keeps a plain link to `/candidates`,
because its address form only works once the app runs. On a computer window taller than about
1,180px its heading still moves when the app draws the form.

## Every page's first download loses the code only a few screens use, 18 September 2026

**A module a startup file imports 1 name from travels whole in every reader's first
download, so the few names startup needs live in small import-free modules and the
wording, article text and page logic stay with their screens.** Measured on a local
production-configured build, the first download fell from 337,181 to 294,686 bytes
(12.6%), and the startup program from 80 modules to 73. The limit
(`FIRST_LOAD_LIMIT`) is untouched until the hosted build reports its own figure, per
the rule in `apps/frontend/scripts/check-first-load-budget.mjs`.

What left, and the small module that now carries what startup needed:

| Left the first download | Startup needed | Now in |
|---|---|---|
| `lib/legislatorCampaignMoney.ts`, `lib/committeeMoneyShared.ts` | the committee address parser, 4 money query keys and 2 limits, the year helpers | `lib/committeeRoute.ts`, `lib/committeeMoneyQueryKeys.ts`, `lib/campaignMoneyYears.ts` |
| `lib/moneyLanding.ts`, `lib/moneyByRace.ts`, `lib/committeeList.ts`, `lib/outsideSpending.ts` | the payload shapers and keys `data/api.ts` and the hooks call | `lib/moneyLandingReads.ts`, `lib/moneyByRaceReads.ts`, `lib/committeeListReads.ts`, `lib/outsideSpendingReads.ts` |
| `lib/billDetail.ts` (115 KB) and `lib/billText.ts` | 6 bill-status helpers | `lib/billStatus.ts` |
| `lib/research.ts` and the 6 published pieces' text (about 100 KB) | each piece's address, title, dates and labels, for routing and page titles | `lib/researchIndex.ts`; each piece spreads its own index entry so nothing is written twice |
| the 2 money formatters out of 6 screens' own downloads | `formatMoney`, `formatDay` | `lib/moneyFormat.ts` |
| `lib/share.ts`'s head building: the tags, the machine-readable block and the shell surgery, which only the server function runs (added 18 September 2026, 934 bytes) | nothing; the browser never renders a head | `lib/pageHead.ts` |
| `lib/share.ts`'s 6 builders for a committee, a member, payments under 1 name, outside spending, the name search and a member's share card (added 22 September 2026, part of 971 bytes) | the 7 title builders `navigation/documentTitle.ts` reads before a screen loads | `lib/screenPageMetadata.ts` |
| the 5 guide search sentences on `PieceIndexEntry` (added 22 September 2026, part of 971 bytes) | each piece's address, title, dates and labels | each piece's own record in `lib/research.ts`, handed to `researchPageMetadata` by `api/page.ts` |

30 September 2026 article release repair: article date and prepared-sharing
formatters also leave `lib/researchIndex.ts`. Navigation keeps using only the
light article identities and titles; the unchanged formatters now live in
`lib/articleDateLabels.ts`, imported by article screens, chart labels and article
metadata. The public `lib/research.ts` exports stay intact. All 8 function bodies
and month labels are unchanged. The local first download falls from 296,814 to
296,278 bytes; the 296,881-byte limit stays unchanged, and hosted builds still
must pass their own size reading. This removes article-only startup work rather
than depending on module-numbering or compression differences to pass the limit.

8 October 2026 blog release repair: hosted preview
[dpl_2JwsCoKefBccHRdqoPkefuqTbrh2](https://vercel.com/alethical/alethical-web/2JwsCoKefBccHRdqoPkefuqTbrh2)
measured 297,508 first-download bytes, 2 over the unchanged 297,506-byte limit.
The blog name, description and sharing title were still exported by the startup
article index, although their callers are lazy blog screens and server metadata.
These exact strings move to `lib/blogPageCopy.ts`; `lib/research.ts` preserves
its exports and server metadata imports the smaller home directly. Article
identities, dates, approvals, routes and reader wording remain unchanged. The
index test prevents these blog-only exports from returning to startup. Each
hosted build must still pass its own measurement; local savings do not set the limit.

Each original module re-exports what moved, so every screen keeps importing from
where it always did, and every query key string is byte-identical
(`apps/frontend/src/lib/__tests__/pageData.test.ts`). The cost is the one the
13 September rule already names: code shared by screens travels with each screen, so
the screen files grew (the 2 reading screens by 61,733 uncompressed bytes each for the
article text they alone draw, the money landing by 83,936, the profile by 47,030), and
a reader who visits several screens downloads some code more than once.

**The 8 September reversal did not recur.** Pointing `data/api.ts` at the 6 bill-status
helpers made the first load 1,164 bytes larger under the build rule of that day; under
the 13 September rule the same move takes `billDetail.ts` and `billText.ts` out
together. Re-measure a rejected move when the rule it was rejected under changes.

**What stays in startup, deliberately.** `data/api.ts` (141 KB), `hooks/useAppQueries.ts`
(45 KB), `data/types.ts`, `navigation/webRoutes.ts`, `lib/share.ts` and `navigation/ia.ts`
are startup by nature. `lib/share.ts` earns its place by the page titles and wording the
browser really uses, so only that half stays: its head building left on 18 September 2026 and
its 6 screen-only builders on 22 September 2026, and a startup file with a server-only half is
worth re-reading for the same split. The question that decides a name's side is 1: does the
tab-title path need it before a screen has loaded? Taking `useAppQueries.ts` out through its one startup edge would
copy it, and everything it reaches, into every screen file, a bill reader's included.

## A member's money tab colours its year buttons from 1 request, 18 September 2026

**The 11 year buttons above a member's money read the whole per-year answer 11 times,
3 at a time, to learn each year's `link_state` and each committee's `split`: about 4 s
on the live site while the buttons waited.** `GET /legislators/{id}/campaign-finance/years?from=2015&to=2026`
answers the span in 1 request (490 ms warm at the origin, 11 statements against
11 × 30), and `getCampaignMoneyYearStates` in `apps/frontend/src/data/campaignMoneyDetails.ts`
reads it, falling back to the per-year reads only while a data service that predates
the route answers 404 (the 2 halves deploy separately). The route carries `link_state`,
so it is the 5th read on both sides' current-claim lists and keeps the short cache
window. Per-year and span answers were compared equal for 9 members × 12 years on
production with 0 differences.

**Three more of the same day, each measured before it was written:**

- **A committee list's later pages download 3 at a time** (`LIST_PAGES_AT_ONCE` in
  `apps/frontend/src/data/campaignMoneyDetails.ts`). A committee with 1,000 payments
  in a direction spent 5 round trips in a row on the list its chart waits on (about
  2.4 s live); the first page says how many there are and the rest arrive in 2 rounds.
  Every check the one-after-another read made is still made page by page, and a page
  with the wrong number of rows for its place fails the read.
- **A member's portrait is asked for in the page head** (`preloadImages` on
  `PageMetadata`), only for a sitting member and only over https. Live, its request
  left 1.4 s into the load and it landed 250 ms after the page had otherwise finished.
- **A legislator's money year costs 24 database statements instead of 30**, and every
  money read stops paying a round trip to set its read-only view: the isolation level
  travels inside `BEGIN` (`pin_to_one_view`), verified against the production pooler
  to hold inside the transaction and reset after it. The statement-by-statement
  account is under "What an uncached money answer spends its time on". The next
  section takes the same read to 14.

## The deepest money reads ask the database 14 questions instead of 24, 18 September 2026

**Every statement a money read sends costs a round trip to a database in another
region, and the statements themselves are trivial**, so once the sweeps were gone the
remaining cost of the 2 deepest pages was their trip count: 24 statements behind a
legislator's money year, 18 behind a committee page, none of them slow alone. Traced
read-only against production from a laptop, every one of the 24 took 31 to 38 ms and
the read took 960 ms wall; from the server the trip is shorter and the shape the same.

**The folds, each keeping its statements' filters word for word, and each pinned by a
test that compares the folded answer with the separate reads it replaces
(`alethical/tests/test_money_read_costs.py`):**

| Before | After | Where |
|---|---|---|
| The release pointer, then the filings pointer, then the release's stored checks: 3 statements before any figure | 1 statement inside a pinned request: the release read outer-joins the filings pointer and carries the contributions snapshot's `validation_json` (1.9 KB live); the register and the withheld filer-years are remembered for the request | `committee_finance.current_release`, `withheld_filer_years`; `campaign_finance_filings.pinned_memo` names every key the memo holds |
| Money in, money out, the in-kind figure, and the split's dates and cash: 4 aggregates of the same 2 tables under the same 2 keys | 1 `UNION ALL` of the 4 reads' own groupings, remembered per committee and years asked | `campaign_finance_reader.money_rows`, `committee_finance.money_rows`; `legislator_finance.named_payment_facts` and the year-span read draw from it |
| The money-out verdict and the money-in verdict, 2 tables read by 2 modules | 1 `UNION ALL` with `status::text` (the 2 tables' enums differ), remembered per committee | `committee_stated_verdicts.verdict_rows` |
| Refunds: every candidate summary, then the lines matched to the committee, then the years the Board published nothing for | 1 statement: summaries outer-joined to their matched line, `UNION ALL` the not-published years as rows of their own kind | `committee_refunds.refunds_for_committee` |
| Donors by state: an eligibility test, then the rows | 1 statement: the test as a 1-row derived table, the rows as a `LATERAL` read that runs only where it is true | `committee_donor_states.donor_states` |
| Filed lines by kind: the filing's lines, then the cash rows bounded by the filing's period end | 1 statement: the lines as a named sub-result the cash read takes its cutoff from | `committee_stated_by_kind.stated_by_kind` |

**Measured, read-only against production, before and after, warm:**

| Route | Statements before | Statements after | Wall before | Wall after |
|---|---:|---:|---:|---:|
| `GET /legislators/jim-abeler/campaign-finance?year=2025` | 24 | 14 | 960 ms | 633 ms |
| `GET /committees/18135/finance?year=2026` | 18 | 12 | 765 ms | 562 ms |
| `GET /legislators/jim-abeler/campaign-finance/years?from=2015&to=2026` | 9 | 8 | 483 ms | 430 ms |
| `GET /campaign-finance/races?year=2026` | 6 | 5 | 504 ms | 419 ms |
| `GET /campaign-finance/outside-spending?sort=newest` | 3 | 2 | 420 ms | 470 ms (1 statement of 200 ms of real work; noise) |

The wall times include the laptop's own 65 ms `SET TRANSACTION READ ONLY`, which the
server never sends. 17 live answers (5 legislator years, 2 year spans, 7 committee
years, a payments page, the races page and the outside-spending record) compared equal
to the folded code's answers, field for field, with only the per-request
`current_claim_validated_at` set aside.

**The same day, the reads above and around them, by 2 more pull requests
([2265](https://github.com/alethical-org/alethical/pull/2265),
[2268](https://github.com/alethical-org/alethical/pull/2268)):** a legislator's profile
read (`GET /legislators/{slug}?include=...`) resolves the session, the member, their
current term, district, chamber and stored counts on 1 statement and joins each
collection's to-one child onto the collection's own statement, 11 → 4; the `/money`
landing's summary counts the sitting members, the confirmed members and the newest
confirmation on 1 statement and lets the contest count take the register summary it
already holds, 10 → 4; the committee directory reads the 3 money files' finer kinds in 1
`UNION ALL` ranked by file and carries its total on the page rows, 8 → 4; the newest
filings carry their total and their special-election flag on the rows, 6 → 2. Both pull
requests rebuild the answer the old way in their tests and demand equality
(`alethical/tests/test_legislator_profile_read_costs.py`,
`alethical/tests/test_money_landing_read_costs.py`). The second was dropped from the
merge queue once: pinned before 2266 landed, its counts were 1 too high on combined
main, because the release read had since started answering the filings pointer too.

**Live at the origin after all 3 releases, warm, 3 samples each from a laptop whose
floor to the service is 120 ms:**

| Read | Start of day | After |
|---|---:|---:|
| `GET /legislators/jim-abeler/campaign-finance?year=2025` | 680 to 760 ms | 450 to 490 ms |
| `GET /committees/18135/finance?year=2026` | 570 to 610 ms | 430 to 460 ms |
| `GET /legislators/jim-abeler?include=current_service,...` | 380 to 430 ms | 230 to 300 ms |
| `GET /campaign-finance/summary` | 380 to 410 ms | 290 to 340 ms |
| `GET /campaign-finance/committees?limit=50` | 350 to 410 ms | 300 to 330 ms |
| `GET /legislators/jim-abeler/campaign-finance/years?from=2015&to=2026` | 390 to 430 ms | 350 ms |
| `GET /campaign-finance/filings?limit=6` | 380 to 390 ms | 365 to 390 ms |

The filings read moved least because 2 of its remaining statements are real work (a
sort of 33,612 report rows, 66 ms) rather than trips. A cold recording of
`/legislators/jim-abeler?tab=money&year=2025` after the releases: served text at 525 ms
and the app's finished frame, money card included, at 1,077 ms, against 988 ms and
1,143 ms at the start of the day.

**Then the reading itself, 18 September 2026.** With the trips folded, what was left on
the race page and the money cards was the table, not the question. The rows of one
committee are scattered: on the live release committee 18135's 305 rows for 2026 sit on
302 separate pages, and the race page's 27,889 rows sit on 11,658 of that snapshot's
12,458 pages, so reading them is very nearly reading the whole file. The race page's
question touched 13,308 blocks and took 1,713 ms cold and 69 ms warm.

`ix_cf_contribution_row_snapshot_recipient_year` (migration 0056) is
`(snapshot_id, recipient_reg_num, year)` carrying `receipt_type`, `amount`,
`receipt_date` and `in_kind`, which are every value those reads add up, so the answer
comes out of the index and the scattered pages are never opened.

**A plain index would have been worse than none**, which is the part worth remembering:
measured on a local copy at production's volume (1,166,374 rows, 2 snapshots, the same
per-year spread), the race page's question touches 3,217 blocks today, 15,609 with a
plain `(snapshot_id, recipient_reg_num, year)` index, and 2,500 with the carrying one.
The plain index trades one sweep of the table for 27,889 scattered fetches from it.

**Live after the release, read-only against production:** the race page's question
touches 1,376 blocks against 13,308, and runs in 147 ms cold and 17 ms warm against
1,713 ms and 69 ms. One committee's rows for a year touch 7 blocks against 607, and run
in 0.25 ms against 4.9 ms. Both now read the index alone (`Index Only Scan`).

It works only where Postgres knows the rows are visible to everyone, and it does:
99.8% of this table's 26,464 pages are marked so, because the loader replaces rows in
bulk and autovacuum marks them minutes later. Where that is not yet true the planner
reads `pg_class.relallvisible` and picks the old plan, so a load in flight makes the
index do nothing rather than something wrong. It costs 86 MB beside a 207 MB table,
2.3 s to build, and 1 second on each nightly load of 583,187 rows.

**Measured and not taken: folding the outside-spending record's sweeps, 18 September
2026.** That page's one statement sweeps its 41,130-row file 4 times, and 3 of those
sweeps can be folded into 1 with `GROUPING SETS`. Head to head on production, alternated
so cache state favoured neither, the fold gives 108.5 ms against 104.1 ms median, and
both return identical answers. 4% is not worth it: the extra aggregation costs about
what the extra sweeps saved, and this statement's own comments exist to make its
one-population rule readable, which `GROUPING SETS` makes harder. Removing the 3
whole-file counts entirely, to size a bigger prize, gives 92 ms, so they are 14 ms and
not the cost either.

**The reason none of it matters, which is the part to remember:** this read is cached for
300 seconds and served stale for a day while it refreshes, and
`.github/workflows/warm-money-pages.yml` asks for the address daily, so what waits for
this statement is a background refresh rather than a reader. If it ever did matter, the
remaining 29 ms is the page's own sweep and its top-50 sort, which an index on
`(snapshot_id, transaction_date DESC NULLS LAST, row_number DESC)` would remove, at 1
index per sort order on an 11 MB table.

**What stays separate, and why.** `find_committee` still asks up to 3 datasets in
turn, because on the live release the first answers for nearly every committee and a
`UNION` would read all 3 for everyone. `name_connections`, `independent_spending_about`,
the register row, the report catalogue and the confirmed links are 1 statement each and
answer different questions of different tables. What remains on the legislator read is
14 trips of about 25 ms from the server; the next saving of size would be sending
independent statements without waiting for each answer, which this driver's session
does not do.

## A filtered money view keeps its own reads, 22 September 2026

**A filtered money address carries no records in its first response, and measuring what
that costs a reader says: leave it alone.** `/money/committees` narrowed by kind or by
name, and `/money/outside-spending` narrowed by year, spender or affected committee, are
served as the page's own text with no records attached, while their unfiltered forms are
served whole. The bytes differ a great deal: about 21,000 characters against 42,000 for
the committee register and 55,000 for the outside-spending record.

**The reader does not wait for it.** Timed on the live site with a cold browser, 3 runs
each, from the moment the address was asked for to the moment the page's text stopped
changing:

| Address | Settled, median | Runs |
|---|---:|---|
| `/money/committees` | 355 ms | 305, 355, 609 |
| `/money/committees?kind=candidate_committee` | 456 ms | 361, 456, 457 |
| `/money/committees?q=abeler` | 355 ms | 354, 355, 611 |
| `/money/outside-spending` | 408 ms | 359, 408, 408 |
| `/money/outside-spending?year=2026` | 407 ms | 407, 407, 460 |

Two of the 3 filtered views settle at the same moment as their unfiltered form, and the
third is about 100 ms behind with runs that overlap. So seeding these would buy a reader
nothing measurable, and it would cost a fresh read of the data service for every unique
filter somebody types, where the unfiltered address is 1 answer everybody shares.

**One address in that set was a real defect, and it was not about speed.**
`/money/search?q=abeler` served the empty-query card, so a reader following a shared
search link was told to type a name they had already typed, for about 240 ms before the
app replaced it. The served page now prints that name in its heading and the screen's own
waiting sentence under it, which is owned in one place
(`NAME_SEARCH_WAITING` in `apps/frontend/src/lib/moneyNameSearch.ts`) so the 2 surfaces
cannot drift. No new read: the results still belong to the app, and the address stays
unlistable.

## Shared screen code stays with the screen, 13 September 2026

[Issue 2012’s local result](https://github.com/alethical-org/alethical/issues/2012#issuecomment-5651104226)
follows [issue 2070’s helper split](https://github.com/alethical-org/alethical/issues/2070#issuecomment-5651083520).
The local output uses the actual production settings. Vercel’s separate
production-target build of committed source `a30d7941` measures the same 338,333
bytes. The public-domain release and its timing checks remain pending.

The smaller attempted change was to remove the common script from the generated
HTML without changing its contents. That measured 338,560 compressed HTML-linked
program bytes, but all 4 public money roots showed “This page hit a problem”. Expo’s
runtime did not fetch the absent common file automatically. Removing a script tag
alone is rejected; each requested screen must contain the code it needs.

The accepted local change is a pinned pnpm patch to `@expo/metro-config@57.0.7`,
enabled by `serializer.alethicalKeepSharedWithScreens` in
`apps/frontend/metro.config.js`. The guard applies only to a production web client
export. After Expo removes startup dependencies from later chunks, the patch skips
`extractCommonChunk`. Each lazy chunk keeps its complete synchronous dependency
closure; nested lazy imports remain separate downloads. Modules already in the
startup program are not copied into every screen.

Expo’s own Metro runtime (`@expo/cli/build/metro-require/require`) handles those
chunks. Repeated `__d` definitions use the same Metro module IDs and are ignored
after the first registration, so shared state remains 1 live instance when another
screen loads. Expo’s existing content hashes and asynchronous filename mapping
remain in use. There is no output postprocessor or custom production loader.
Native, development, non-export, Node and React Server builds retain upstream
common extraction, as does a build without the opt-in flag.

The cost is repeated download bytes when a reader visits several screens that share
code. The code runs as 1 instance, but its definition can travel in more than 1
screen file. An Expo version update also requires maintaining or removing this
small pinned patch and rerunning its serializer checks; the pnpm patch and lockfile
record exactly which dependency it changes.

| Build stage | HTML-linked compressed program bytes | Scope |
| --- | ---: | --- |
| Public before baseline | 392,136 | Published release from the 12 September baseline below |
| Separate confirmation read | 392,674 | Local production-configured build |
| Split committee helpers | 389,287 | Local production-configured build |
| Keep shared code with screens | 338,333 | Local production-configured build |

The final local stage saves 50,954 bytes against the helper split and 53,803 against
the public baseline. Its HTML names 1 index file with the runtime inside, and no
common script. Vercel’s
[hosted build](https://vercel.com/alethical/alethical-web/2wadpZBF3EsRdzsM97axhR8FuBsE)
reported `First-load budget passed: 338333 bytes` on 13 September at 04:41:02 UTC.
The uploaded source is a clean archive of commit `a30d7941`; no local logs, caches
or settings files were uploaded. The build used the production target with
`--skip-domain`. Vercel assigned only its project `.vercel.app` alias; the public
`www.alethical.com` address still served `a8e42d9a` afterward.

The size limit from 18 to 26 September was **296,022 bytes**: the 295,283 Brotli bytes the hosted production
build of merge commit a092f832 serves for its 1 program file (read off
www.alethical.com on 18 September 2026, after the release that took the code only a
few screens use out of the first download) plus the same 739-byte headroom. Before
that release the hosted figure was 339,149 bytes (13 September 2026,
[issue 2182](https://github.com/alethical-org/alethical/issues/2182)).

On 26 September, the hosted production build for the accepted first Short post
and editable article correction links measured **296,142 bytes** in its single
startup program. [Vercel deployment 9tUBcjVD7eAMyanG1hP7GQad7Lkd](https://vercel.com/alethical/alethical-web/9tUBcjVD7eAMyanG1hP7GQad7Lkd)
stopped at the old limit, 120 bytes over, at 21:13:20 UTC. The build used
[merge commit 2a437d47](https://github.com/alethical-org/alethical/commit/2a437d474c28ced895c8bfec73c501138d579b1f).
The 26 September limit was **296,881 bytes**, preserving the existing 739-byte margin over
that hosted production measurement. This accepts the small startup increase for
the approved publication and correction flow. Article bodies remain in their
screen's later download; address and title metadata remain available at startup.
The local 295,863-byte result and the successful preview did not establish the
production size. The guard still rejects any build above the new measured limit.

On 30 September, the successful combined production release of the public
candidate route, shared navigation, Services header and footer measured
**296,767 bytes**. [Vercel deployment 4qoonA25GTnSksofTrnouwBVmEcd](https://vercel.com/alethical/alethical-web/4qoonA25GTnSksofTrnouwBVmEcd)
logged that figure at 23:24:05 UTC for
[commit 6c0855b5](https://github.com/alethical-org/alethical/commit/6c0855b5e0884ba84d2d3b94a37e529854a609b8).
The current limit is **297,506 bytes**, restoring the same **739-byte** margin
above that measured production baseline. This accepts the intervening approved
public routes and navigation without treating a local or preview export as the
production size. The repeated-visit Services correction's preview exceeded the
old limit by 24 bytes, which prompted this baseline update; that preview did not
set the new value. Services-specific footer calculations also moved into the
later-loaded Services screen, with the same visual layout. Compression settings,
asset counting and the check that rejects even 1 byte over the limit remain unchanged.
Release evidence belongs to
[issue 2447](https://github.com/alethical-org/alethical/issues/2447).

**That 239-byte rise is compression packing, not source size, and the distinction
decides whether chasing it is worth anything.** Measured against `origin/main` on one
machine: of the 2 files the change touches inside this program,
`lib/legislatorCampaignMoney.ts` ends byte-identical and `lib/committeeMoneyShared.ts`
ends 62 characters shorter. The user-facing heading "Not a donation" became "Not a
contribution", and 4 characters pack differently against the rest of a 1.25 MB file.
Local and hosted builds moved in opposite directions while this was chased: a source
edit that cut 90 bytes locally added 30 hosted. **At this margin the hosted number is
the only one that means anything, and no edit inside the diff can be tuned to buy bytes
back.**

**The real cost sits upstream of any limit.** `lib/committeeMoneyShared.ts` and
`lib/legislatorCampaignMoney.ts` are about 67 KB of campaign-money source, and both are
inside the program every reader downloads before anything draws, because
`navigation/webRoutes.ts` and `hooks/useAppQueries.ts` each import a few names from
them. A reader who only ever opens a bill page pays for all of it. Splitting those few
names into their own small modules would free far more than any copy change spends, and
it is the work to do before this limit is raised again.

**HTML-linked bytes are not all the JavaScript a page requests.** The local browser
also fetched each requested screen and, where needed, its later details chunks.
The following totals count those requested application program files with the same
compressed-byte method. They exclude API data, images and fonts; they are not total
page transfer sizes or promises for a visitor’s network connection.

| Local direct visit | Requested application program bytes, including the first file |
| --- | ---: |
| `/money` | 362,134 |
| `/money/committees` | 369,103 |
| `/money/races` | 359,383 |
| `/money/outside-spending` | 363,478 |
| `/money/committees/gottfried-david-house-committee-19193?year=2025` | 400,323 |
| `/legislators/jim-abeler?tab=money&year=2025` | 418,658 |

The local browser matrix covered 10 screens at phone and desktop widths, 20 direct
visits, without a rendering failure or horizontal overflow. The Abeler desktop run
logged a failed 502 resource request, so that result is not a claim that every
network request succeeded. A separate fresh-context phone/desktop reader pass
completed all requested money routes, including real outside-spending totals, the
committee filters and expansions, linked committee and named-payment navigation,
year, Filings, Share and Back. Bills, Votes, Bill Text and the Abeler money tab
also loaded. That independent pass recorded no script/console errors, HTTP errors,
unintended document reloads or horizontal overflow. It used the same read-only
local public-data proxy, so final public-domain timing and live checks remain
pending. Its exact evidence is `/tmp/2012-independent-reader/report.md`.

The 12 focused tests call the installed patched serializer and run its output with
Expo’s actual runtime. They cover both screen orders, 1 shared live instance,
nested imports, a target already in its own chunk, content-hash changes and all
excluded build modes. Type checking also passes. Docs check: the affected loading
sections and moved-helper references were read and updated; previous 3-file
measurements remain dated history, and reader-facing words and financial contracts
are unchanged by these 2 download changes.

## Payment-name rows wait for their screen, 17 September 2026

[Pull request 2236](https://github.com/alethical-org/alethical/pull/2236) adds shared committee-view state. Its hosted preview at [commit 2fcded11](https://github.com/alethical-org/alethical/commit/2fcded115212e8ad591e77ca8d6725cbf3e03ef9) measured 339,106 startup bytes, 34 above the unchanged 339,072-byte limit. Local compressed sizes did not establish hosted headroom.

Startup address validation, share headings and request sizing had imported the full payment-name formatting and grouping module. Those unchanged definitions now live in the dependency-free `apps/frontend/src/lib/paymentNameRoute.ts`. Startup imports that small module; `apps/frontend/src/lib/paymentsUnderName.ts` keeps the row formatting, source qualifications and grouping with its screens and re-exports the existing public helpers.

The local diagnostic build measures 337,261 bytes. All 3,092 frontend tests and TypeScript pass. Hosted builds still enforce their own measured size; this change does not raise the limit or change labels, sorting, amounts, request sizes, source facts or cache behavior. The release evidence is recorded on [pull request 2236](https://github.com/alethical-org/alethical/pull/2236).

## Sign-in is fetched when someone signs in

Everything sign-in is 1 download that a reader fetches only when sign-in is reachable
([#1976](https://github.com/alethical-org/alethical/issues/1976)): the client that talks to the
sign-in service, the dialog and its fields, the account menu and its password dialog, and the
email-link page. A money reader who is not signed in fetches none of it.

Measured on the production build, at the settings Vercel compresses with: a first load of
**439,253 bytes fell to 388,290** — the program 376,006 to 337,079, the shared file 61,631 to
49,595, the runtime unchanged at 1,616. Before any of
[#1976](https://github.com/alethical-org/alethical/issues/1976) it was 451,044. What moved out
is a 262,766-byte download named `signInBundle`.

Private account visibility ([issue 2014](https://github.com/alethical-org/alethical/issues/2014))
adds the administrator route and a shared permission check. Its account-list parsing and
search request load only with `/admin/users`. The release measures **389,116 bytes**:
337,513 for the program, 49,987 shared, and 1,616 runtime. This is 826 bytes (0.21%) above
the 388,290-byte baseline. The limit for that release was 390,000 bytes to admit this measured feature;
the private list itself is not a cost paid by public readers.

The end-to-end freshness deadline
([issue 2023](https://github.com/alethical-org/alethical/issues/2023)) adds **878 bytes** measured
locally: main built 389,083 and it builds 389,961. What every reader downloads for it is the
deadline, the 4 read names it applies to, and the arithmetic that reads a cache's `Age`. What they
do not download is the 2 sentences a withheld claim prints, which moved into the 2 screens that
draw them and took 475 bytes back off every other page.

**The 8 September limit was 391,500 bytes, set from Vercel's own build because a local
build reads 542 bytes smaller and a limit set from the smaller number stops the deploy.** Measured
on commit `01ffcbb0`: this Mac builds 390,219 bytes where Vercel builds 390,761, the whole
difference in `index-*.js`, whose content hash differs between the 2 because the build inlines
configuration a laptop does not hold. On 8 September 2026 a limit of 390,500 set from a local
reading of 389,961 failed its own hosted build, and production served no merge for 50 minutes with
4 commits merged and unshipped. So the limit sits 739 bytes above Vercel's 390,761, which is more
than the measured gap, and the next change to move it takes its number from a hosted build
([issue 2052](https://github.com/alethical-org/alethical/issues/2052) closes the trap itself).

**One measurement there is worth keeping, because it reverses the tidier choice.** Folding the
age-reading fetch helper into `publicApiRequest` so there is a single implementation makes the
first load **409 bytes bigger**, since that function has dozens of callers and the wrapper's
returned object inlines into each. So `apps/frontend/src/data/api.ts` keeps 2 near-identical
readers on purpose, and says so where a reader of that file will find it.

**Two mechanisms now enforce what a comment could not
([issue 2052](https://github.com/alethical-org/alethical/issues/2052)).** The comment
telling a session to take this figure from the hosted build already existed, was read, and
was quoted in the commit message that then ignored it, so 4 merges sat unshipped for 50
minutes. Words were the wrong instrument.

- **Every build enforces its actual measured bytes; only hosted production establishes
  production headroom.** The earlier fixed `+542` adjustment was retired by
  [pull request 2209](https://github.com/alethical-org/alethical/pull/2209), to use
  hosted measurements without a fixed local-to-host adjustment. Hosted source `112c698538f11fa15ccae1d70026c45a1a5019e6` measured
  338,820 bytes with production settings; the same app code in the pull-request
  preview measured 338,978. Adding 542 falsely described the preview as 339,520
  and refused it against the unchanged 339,072 limit. The difference changes with
  the code and settings and can have either sign. A preview or local pass never
  substitutes for the production build's own enforced measurement. The settings
  marker remains diagnostic and does not add bytes that nobody downloads.

- **A failed production release opens an issue by itself**
  (`.github/workflows/production-release-failed.yml`), on the `deployment_status` event,
  for the `Production` environment only, reusing one issue across a run of failures and
  closing it when a release next succeeds. This is the half that generalises: the next
  cause will not be a byte count, and the thing that went wrong on 8 September was nobody
  looking rather than nobody knowing where to look.

**Rejected on 8 September: committing the public settings to reproduce that build.**
The 6 public values already appeared in the delivered app, but copying them into this
public repository would add credential-shaped strings, including the publishable key,
that scanners and future readers would need to classify. Matching that one measurement
was not worth that burden. Matching settings does not guarantee matching local and hosted
sizes; the source, dependencies and transformations also matter. The settings marker is
now diagnostic only, and the hosted production result is the release evidence.

**The 8 September cache observation, not a general size guarantee.** Setting a public
variable and rebuilding reused cached module translations and initially changed no bytes.
An empty `TMPDIR` with `--clear` made the setting appear in that source's output. For
that source, 261 raw setting bytes became 1,510 after optimization and 542 compressed;
Node 22 and 24 produced matching local output, as did 2 consecutive local builds.
Those observations explain that incident. They do not establish a fixed adjustment for
later source revisions, as the 14 September hosted pair above demonstrates.


**`lib/auth/signInWorkPending.ts` is the whole design, and it answers 1 question: does this page
load have sign-in work to do?** It says yes when a session is saved in this browser, when the
address is a sign-in return, when a request was stashed before a redirect to Google, or when a
link named a sign-in screen. Otherwise no, and nothing is fetched until somebody presses
something. It reads those 4 things and consumes none of them, because the provider's own reader
clears the stash and rewrites the address. **A wrong no is the dangerous answer**: it would show
a reader who is signed in the site as a stranger, which is why every way sign-in work can start
without a press is in that list.

Three things follow from it:

- **`SignInModalProvider.tsx` is what every page carries**, and it is small. It hands each screen
  the 1 function they call (`openSignIn`) from the first byte, holds the press that arrives before
  the code does, and mounts the machinery as a sibling of the page rather than a wrapper around
  it — so the fetch landing does not remount the page and lose what a reader had on screen.
- **`AuthProvider.web.tsx` stops waiting when the answer is no.** It sets its loading state false
  without fetching the client. It observes the first later request through
  `onSignInBundleRequested`, then attaches the session listener before sign-in can finish.
  A fresh visitor can therefore sign in without reloading, while untouched public visits
  keep the saving. The observer also handles a request made before the provider mounts.
- **The top bar's account controls cost a signed-in reader nothing.** The bar draws them only when
  somebody is signed in, and nothing can know that until the client has read the saved session, so
  the download they live in is already in hand by the time one is asked for.

**One download, not two.** `lib/auth/signInBundle.ts` holds all of it and nothing imports it
directly; `lib/auth/loadSignInBundle.ts` is the only name for it. Splitting it in half puts
everything the halves share — the sign-in client included — into the shared file every page
fetches, which happened once during this change and cost most of the saving.

**The cost, accepted: a signed-in reader fetches the dialog along with the client that restores
their session**, because both are in that 1 download. They pay it after the page can draw rather
than before, and they are the reader most likely to open the dialog next.

**Two guards, both seen to fail before being kept.**
`apps/frontend/src/lib/auth/__tests__/signInIsFetchedNotCarried.test.ts` walks the plain imports
from the app's own start **and from every screen** and fails if any of them reaches sign-in. The
screens are in that walk because the first version left them out, and it then passed while the top
bar imported the account menu directly — a real regression, sitting in the shared file, that a walk
from `index.ts` alone cannot see.
`apps/frontend/src/lib/auth/__tests__/signInWorkPending.test.ts` covers the gate, and each of its 4
yes cases was removed on purpose and watched to fail.

## What a search page's first response carries

`/legislators?tab=money`, the roster as the money section reaches it, is served whole
exactly as `/legislators` is: same text, same seeds, and every member link and page link
carrying `tab=money`, the way the screen writes them. It is the one filtered-looking
directory address that is not a filter (the list is identical; only where a member
opens changes), so it is not head only, and it stays out of the index as a second
address for one list (`isLegislatorDirectoryView` in `api/page.ts`, 18 Sep 2026).

`/bills` and `/legislators` are served with the small reads their own controls need
already made, so the app draws those controls at its first paint rather than after a read
of its own: the issue buttons, the session dropdown's list, and the date under the result
count (`searchControlSeeds` in `api/page.ts`, keyed and pathed through
`apps/frontend/src/lib/searchPageReads.ts`). About 2 KB together, read alongside the list
read rather than after it, and each separately optional, so one that fails leaves the app
to make it and takes nothing else down with it.

**The list itself is not carried.** The app's bill cards need the full record for each
bill: 243 KB against the 3.8 KB the page function reads to build the served text, and a
cold read of 1.66 s against 0.63 s (measured 7 Sep 2026). Carrying it would move a wait
from after the page appears to before it. The placeholder rows already hold the list's
space, so the list arriving moves nothing.

**A count nobody has been told yet prints as a blank line of the same height, never as 0**
(`resultCountLine` in `apps/frontend/src/lib/resultCount.ts`). A verified zero still
prints `0`. Both search pages printed "0 bills" and "0 legislators" for the length of
their list read, which is a statement about Minnesota's records that is not true, and on a
failed load it sat directly above "We couldn't load bills right now".

Measured for [#1996](https://github.com/alethical-org/alethical/issues/1996) on 7 Sep 2026,
2 local production-like builds each served behind the real page function against the live
data service, cold browser per address. The baseline reproduces the live figures, which is
what makes the comparison worth reading.

| Address | Width | Before | After | Live before |
|---|---|---:|---:|---:|
| `/bills` | 390x844 | 0.2636 | 0.0000 | 0.2911 |
| `/legislators` | 390x844 | 0.0828 | 0.0016 | 0.0833 |
| `/bills` | 1280x900 | 0.0357 | 0.0000 | 0.0360 |
| `/legislators` | 1280x900 | 0.0008 | 0.0007 | 0.0008 |

Against Google's passing mark of 0.1. `/bills` was the worst address on the site.

**A seeded read is proved by the request that no longer happens.** A key built on one side
and written out on the other seeds nothing while the page still works, so the mistake is
invisible in every screenshot and every test of what the page draws. What settles it is
the browser's own request list: `/bills` made 4 data-service reads and now makes 1.

## Committee money load baseline, 12 September 2026

[Issue 2126’s public baseline](https://github.com/alethical-org/alethical/issues/2126#issuecomment-5650886167)
records the starting release, browser traces, decoded response sizes and 28-day
origin shares for the 3-part speed work. These are before measurements, not results
of the finance/confirmation split. Chromium used a 1280 × 900 viewport with no
synthetic network or CPU slowdown. Each first visit had an empty browser cache;
the repeat used the same browser context. Database coldness was not established.
All 3 visits selected 2025.

| Address | Donor list ready, first / repeat | History ready, first / repeat |
| --- | --- | --- |
| `/legislators/jim-abeler?tab=money&year=2025` | 6.320 s / 0.722 s | 12.967 s / 0.741 s |
| `/money/committees/100-percent-future-fund-41363?year=2025` | 1.422 s / 0.429 s | No history requested |
| `/money/committees/mn-dfl-state-central-committee-20003?year=2025` | 7.133 s / 0.443 s | No history requested |

Committee 41363 led the 28-day finance traffic: it had
287 estimated requests from 275 observations, excluding verified bots. Committee
20003 was also sampled for its large payment list. Decoded API response bytes were
302,683 for Abeler, 14,720 for 41363 and 994,708 for 20003. Abeler’s 31 response
events include browser-cache events and are not 31 network transfers. His selected
2025 received-payments read took 4.233 s with `EXPIRED`; the 2024 history read took
3.625 s with `EXPIRED`.

Across 16 August to 12 September, finance had 8,560 observations and 8,806 estimated
requests: 84.76% rebuilt at the origin and 78.38% made the reader wait. Payments
had 5,111 observations and 5,587 estimated requests: 94.68% and 91.32%, respectively.
Ineligible and bypassed requests were excluded. The finance split changes the
explicit dated-finance cache policy; it does not lengthen the payment-route policy.
All sampled donor lists completed without a failed state or page error. The DFL
repeat’s outside-spending recheck took about 23.5 s after donors were ready, so its
20-second network-idle wait expired; donor readiness is not background completion.

The public first-load program was 392,136 compressed bytes against the unchanged
392,321-byte limit. After measurements remain open until the completed 3-part
change is released: repeat these addresses and browser conditions, report final
program bytes, donor/history readiness, response sizes and origin shares, and name
the deployed commit. Local intermediate measurements belong on
[issue 2126](https://github.com/alethical-org/alethical/issues/2126) with their exact
build identity and must not be labelled as a live improvement.

## What a committee's own pages carry in their first response

`/money/committees/{name}-{number}` and its `/payments` view are served with the reads
the page function already made handed on inside the same response, under the keys the
app's own hooks ask for (`committeeMoneyQueryKey` and
`committeePaymentsListQueryKey` in `apps/frontend/src/lib/committeeMoneyShared.ts`, plus
`committeeConfirmationQueryKey` in `apps/frontend/src/lib/committeeConfirmation.ts`, seeded
through `apps/frontend/src/lib/pageData.ts`). Before this, both addresses read a
committee's figures to write the words a reader sees, handed on nothing, and the app then
asked the data service for the identical answer and replaced those served words with
loading placeholders while it waited
([issue 2024](https://github.com/alethical-org/alethical/issues/2024)).

**The committee figures are carried on both addresses; a payment page is carried on
`/payments`.** Both follow the year in the address, and the payment page also follows its
requested direction. The redesigned committee screen loads its complete selected-year
received and made lists after the app starts, in requests of up to 250 rows. It uses
separate complete-list keys and publishes no donor chart, grouping or sum from a short
page. Its old 6-payment read and seed are removed because no rendered list consumes them.
The profile's history read is disabled on this committee screen.

The shared chart, payment browser and outside-spender code also arrives only when a
money view needs it. Both routes use the same on-demand module; importing the same
components directly from 2 route bundles would otherwise put them in the shared first
download for unrelated pages. This preserves the existing production-derived size limit.
The legislator tab's outside-spending fallback card uses that same module, including
its loading and failed-read states. A failed code download stays inside the details
section and leaves the independently accepted filing figures on screen.

**The legislator tab fetches that shared module with its own code, and a card whose
module has already arrived draws its chart in its first frame.** Fetched one after the
other, a committee card drew 3 times: its figures alone, then the chart's frame, then the
chart, which read as an old page being replaced by a new one. The tab's loader
(`CampaignMoneyTabOnDemand.tsx`) downloads the tab, the shared module and the payment-read
code together, the profile screens start that download as soon as the address names the
tab rather than after the person's record lands, and the tab strip starts it when a pointer
or keyboard focus reaches the **Campaign money** tab. The on-demand module keeps the arrived
code and reads it synchronously instead of through `React.lazy`, whose already-resolved
piece still drew a loading frame first. Measured on the live site before the change, the
tab's code was requested 1.2 seconds after the profile's code, and the chart replaced the
figures about 0.6 seconds after they drew.

**The year buttons' 11 yearly reads run 3 at a time.** They ran one after another so
the selected year's own payment reads would not compete with them, and the 11 reads took
about 7 seconds on the live site. The API answered 4 of them at once in 0.6 seconds, so 3
side by side finish in about 2 seconds while still leaving the selected year's reads room.

**The 2 reads on `/payments` run together rather than one after the other.** Neither needs the other's
answer: the registration number comes out of the address and the year out of
`campaignMoneyYear`. The payments view used to wait for the figures before asking for the
rows, which put a whole round trip into its first response for nothing.

**A seeded committee confirmation carries `servedAgeMs: 0`, and that is not a rounding.** The
whole age of a seeded answer rides in React Query's `initialDataUpdatedAt`
(`seededClaimAgeMs`), so passing the API cache's age into the shaped answer as well counts
the shared caches twice: a 16-minute claim reads as 22 minutes, past a deadline it has not
reached, and the page then withholds a member nobody has withdrawn.
`apps/frontend/src/hooks/__tests__/currentClaimAgeEndToEnd.test.tsx` fails on exactly that
mistake.

**The current claim is rechecked independently of the figures.** The committee HTML
asks for dated finance and confirmation concurrently and carries separate seeds.
Confirmation is stale on arrival by design: the page it travelled in can have sat in
the HTML cache for 10 minutes. Its recheck runs behind the accepted figures. Dated
finance has the ordinary dated-record query behavior and does not renew that claim.
A first confirmation failure keeps the figures and the neutral ownership explanation,
uses `no-store`, and carries no failed confirmation seed. An explicit successful
`null` retains the existing kind-specific prose.

On `/payments`, dated finance and the first 50 rows run concurrently, and no
confirmation is requested or seeded. The carried first page removes the matching
initial payment request. The redesigned committee chart and tabs still
need their complete selected-year payment reads. The old 6-row hooks and their
unused query key are removed with that redesign, so every page no longer downloads
readers that no screen uses.

The first pending confirmation says “Checking whose committee this is…”. Its first
unavailable answer says “We could not check whose committee this is. The money shown
here is the committee’s own filed record.” An expired previously known confirmation
keeps `CONFIRMED_MEMBER_WITHHELD_LINE`, removes the member name, link and checked
evidence, and leaves the dated money visible. A read failure never becomes the prose
for a successful unconfirmed committee.

Measured 8 Sep 2026 against the live release and the live data service, with the page
cache deliberately missed on every read.

The measurements below describe that release. On `/payments`, the first payment read is
now 50 rows, followed by up to 250 per request, to leave more room inside the 5-second first-response
deadline. A failed payment read uses the existing could-not-load words and prevents
success caching of that partial response ([issue 2068](https://github.com/alethical-org/alethical/issues/2068)).

| Address | First response, gzipped | Reads removed | Cost |
|---|---|---|---|
| `.../100-percent-future-fund-41363?year=2025` | 5,642 → 6,614 | short payments list (567 gzip, 29 ms) | +972 bytes |
| `.../100-percent-future-fund-41363/payments?year=2025` | 5,470 → 6,749 | full payments page, 24 rows (788 gzip, 31 ms) | +1,279 bytes |
| `.../mn-dfl-state-central-committee-20003?year=2025` | 5,983 → 7,228 | short payments list (741 gzip, 32 ms) | +1,245 bytes |
| `.../mn-dfl-state-central-committee-20003/payments?year=2025` | 9,562 → 16,258 | full payments page, 250 rows (5,789 gzip, 34 ms) | +6,696 bytes |

**The 250-row case is a wash on bytes and a round trip cheaper**, which is the whole
argument for carrying it: 6,696 bytes added against 6,660 removed, arriving in one response
instead of that response plus a request to a different host. 250 was the cap that release
served, so the last row of that table was the worst case for that release rather than a
middling one. The rows were already in the response as text either way: the payments
snapshot printed every one of them.

**The redesigned committee screen retains 1 outside-spending presence read.** It asks
whether this filer spent about other committees, for the separate Spent by them view;
that first page contains up to 50 rows and is not embedded in the first response.
Spending about this committee instead uses the selected-year finance summary and a
matching grouped request. Opening a spender obtains the complete underlying payment
list from the same source copy. The September 8 table's 6-row seed and 2 presence-read
comparison describe the earlier screen, not this request shape.

## A failed list read holds the space the placeholder rows held

`/bills` and `/legislators` reserve a window's height around every state of their results
panel, not only the loading one (`useOneScreenTall` in
`apps/frontend/src/components/Skeleton.tsx`, applied in `SearchBillsScreen.tsx` and
`SearchLegislatorsScreen.tsx`). A failed read swaps the placeholder rows for 1 sentence,
which shortened the page by about 690px and pulled the footer 449px up into view in the
same paint that said the load failed.

**The failure box carries the same 22px top margin the list above it uses.** React reuses
one element for the list branch and the failure branch, so a failure box with no top margin
reads to the browser as that element sliding 22px up the page. Equal margins are what make
the swap invisible.

**What the failure state says and shows is unchanged**, and it already kept the heading,
the search box and every filter: both screens hand the page frame a header band in every
state, so the frame's remembered-height rule for a page handed none never applies here.

Measured for [#2011](https://github.com/alethical-org/alethical/issues/2011) on 8 Sep 2026,
2 local production-like builds each served behind the real page function against the live
data service, cold browser per address, every record request refused. The baseline
reproduces the live figures.

| Address | Width | Before | After | Live before |
|---|---|---:|---:|---:|
| `/bills` | 1280x900 | 0.1491 | 0.0000 | 0.1491 |
| `/legislators` | 1280x900 | 0.1082 | 0.0000 | 0.1082 |
| `/bills` | 390x844 | 0.0000 | 0.0000 | 0.0000 |
| `/legislators` | 390x844 | 0.0048 | 0.0000 | 0.0048 |

Against Google's passing mark of 0.1. A successful load is unchanged: 0.0000, 0.0000,
0.0007 and 0.0016 on the same 4 rows both before and after, and the settled desktop page
screenshots are byte-identical.

## What the `/bills` wait is actually spent on

`/bills` publishes the site's slowest main-content figure. In 1 controlled profile, 60% of
the load is the shared program every address downloads rather than anything the bill list
does. [`report-page-load-stages.mjs`](../../apps/frontend/scripts/report-page-load-stages.mjs)
loads an address with a cold cache and a brand-new browser per run, attaches every observer
before the page loads, and splits the wait into its stages. Measured 7 Sep 2026 against
production, 9 runs, throttled to 1,600 kbit with 150 ms latency and a processor 4x slower.
The 9 runs spread under 40 ms.

**Every share below belongs to that profile and to no visitor.** The profile was picked so
its total sits near the published figure, and 2 loads can reach the same total with
completely different stages behind it, because device, cache state, window width, server
wait and network all differ. So the shared program leading is a hypothesis about real
visits, testable by shrinking the program and re-reading the published figure, not a
measurement of them.

| Stage | 1280x900 | Share |
|---|---:|---:|
| First response finished | 241 ms | 6% |
| Downloading the program | 2,281 ms | 60% |
| Starting the program | 339 ms | 9% |
| Running on until the list is asked for | 347 ms | 9% |
| Waiting for the list answer | 490 ms | 13% |
| Drawing 10 cards | 84 ms | 2% |
| **Main content** | **3,832 ms** | |

In this dated measurement, the program was 389,512 bytes over the wire across the
same 3 files every address named, so most of this page's wait belonged to the
shared first download, not to the bill list.
The `/bills` screen's own file is 4,793 bytes. Everything the page itself owns, the list
request and the drawing, is 574 ms.

**Which element counts as the main content changes with the window's width, so one address
publishes 2 very different figures.** 3 runs at each width, same profile: 390 px reads
564 ms and the element is a bill title inside the served text (`SPAN.ps-record-detail`);
600, 768, 900 and 1,100 px read about 3,256 ms and the element is the app's own heading;
1,280 px reads 3,860 ms and the element is a card's text. Every width sees the served list
at the same early moment, because the first response and its styles are the same whatever
the window, and what differs is only which element the browser calls largest. On a 1,280 px
window the first readable paint is 560 ms and a screenshot at 900 ms already carries the
heading, the count and all 10 bill numbers with their titles, each a working link.

**Those are controlled readings, and they say nothing about the mix of real windows.**
Nobody knows what share of visits arrives narrow, because the per-address report
deliberately asks Cloudflare for no device or width breakdown
(`docs/product-onboarding/traffic-guide.md`). So a published figure for an address may
average 2 populations that differ by 3 seconds, and a controlled table and a visitor table
are never read into each other.

**Matching the served text's heading to the app's would move that figure without moving
anything a reader waits for**, from about 3,300 ms to about 550 ms on every width. It is a
design question about whether the 2 headings should be the same size, and it is never a
performance change.

**The 490 ms list stage is what a warm nearby cache costs, and a visit that finds no copy
pays more.** Measured at the origin on 7 Sep 2026 with a cache-busting parameter, 3 reads
each: the answer takes 565 ms cold against 90 ms when the nearby cache holds it, so a visit
that finds no copy waits roughly 950 ms for its list rather than 490. The same reads split
that cold time: 234 ms with no rows returned at all, which is the count and the plan; 307 ms
for 10 rows in the slim view; 454 ms for 1 full row; 565 ms for 10. So most of it is loading
each bill's full record, and 1 row costs nearly as much as 10, which points at a fixed cost
in the loading rather than a per-row one.

**Report both numbers with the cache state named, and take which one a reader gets from the
measurement rather than from how often the page is visited.** Visit frequency cannot answer
it: a first-time visitor can be handed an answer somebody else's visit put there minutes
earlier, and copies are held per location rather than once for everybody. What answers it is
Cloudflare's own record of what its cache did, and on `/api/v1/bills` the reader was the one
waiting for 87.3% of reads over the 28 days to 7 September 2026 (**How often a reader gets
each of the 2 speeds** below). So the honest pair is still "565 ms cold, 90 ms warm", and the
cold figure is now known to be what nearly every reader pays.

**The list response carried far more than a card draws, and cutting it is worth about
40 ms.** `/bills` asked for 10 bills and received 127,201 bytes,
22,145 as production gzipped it. Action
history is 79,410 of those bytes, 396 rows so that each card can print 1 line, and the AI
analysis is 27,441, of which the key points, the suggested questions and the citations are
drawn on the bill page and the Ask page and never on a card. Compressed the same way, the
response as served is 22,527 bytes, without everything no card draws 15,053, and carrying
only what a card draws with 1 action line each 9,115. At this profile's bandwidth those are
113, 75 and 46 ms of transfer. What a smaller response saves beyond that transfer is not
established: a smaller body is also less to parse and less for the server to build, and
neither was measured. Sizing the whole avenue needs a controlled before-and-after, so the
bytes above are the finding and the seconds are not.

**The list wait splits into 3 parts, and which one dominates depends entirely on whether
the answer was already held nearby.** The data service now permits a page on our own site to time its
own requests (`Timing-Allow-Origin`, #2039), so the parts are readable rather than guessed.
Measured 8 Sep 2026, same profile, 9 runs, on the trimmed response:

| Inside the list request | Middle run | Range |
|---|---:|---|
| Opening the connection | 58 ms | 49 to 137 |
| Waiting on the server | 35 ms | 31 to 47 |
| Downloading the answer | 330 ms | 273 to 336 |
| **The whole request** | **424 ms** | 415 to 456 |

**The server figure here is the warm one.** The probe loads the same address 9 times, so
every run after the first is answered from a nearby copy. What building the answer costs is
in the table below, measured on its own.

**A stage's name is not its cause, and this is where that bites.** The download stage being
the largest does not make the bytes the largest cost. Measured the same day at the same
profile, fetching the same 2 real answers on their own with nothing else loading:

| Answer | Over the wire | Connecting | Server | Downloading |
|---|---:|---:|---:|---:|
| Slim view, warm | 608 B | 63 ms | 38 ms | 121 ms |
| What a card draws, warm | 14,698 B | 53 ms | 33 ms | 205 ms |
| Slim view, cold | 608 B | 56 ms | 240 ms | 5 ms |
| What a card draws, cold | 14,698 B | 58 ms | 497 ms | 78 ms |

A 608-byte answer cannot spend 121 ms transferring 608 bytes, so most of that stage is the
connection reaching speed rather than the body. **What the size actually costs is the
difference between the 2 rows: about 84 ms warm and 73 ms cold for 14,090 extra bytes, so
roughly 5 to 6 ms per 1,000 bytes over the wire at this profile.**

So the size lever is real and small. Removing everything no card draws took the answer from
22,145 to 14,698 bytes, worth about 40 ms. Going further to a card-shaped 9,115 bytes would
be worth about another 30 ms.

**Neither is the roughly 330 ms the same stage reads during a page load, and that gap is
unexplained rather than explained.** The in-page figure reproduces across runs and the
isolated figure for the same body is 205 ms warm, so the difference is real and not noise.
Two obvious suspects are ruled out: the probe's own page watcher costs nothing measurable
(312 ms without it against 307 ms with it, 5 runs each), and in the 1 load checked for it
nothing else was downloading while the answer arrived. Anything sizing this stage should
establish the cause first rather than treat it as transfer.

**Cold, the server is the largest part by far**: 497 ms of a 640 ms request against 78 ms of
downloading. That is the same cost #2040 is filed against, seen from the browser this time.

## What the bill list's fixed cost turned out to be

**The cost that makes 1 row nearly as expensive as 10 is the number of separate database
statements, not any one of them.** One card list ran 11, and the API and the database sit in
neighbouring regions, so each one pays a hop across that gap whatever it asks for
([`api-cdn-setup.md`](api-cdn-setup.md) records the 2 regions). A page asking for 1 row runs
the same 11 as a page asking for 10, which is the whole shape the readings above show.
Measured 8 Sep 2026 by running the real route against production and timing every statement
it issued.

| What the statement was for | 10 rows | 1 row |
|---|---:|---:|
| The sessions of the current Legislature, twice | 69 ms | 65 ms |
| The bills themselves, with the total | 103 ms | 61 ms |
| Their chief authors, then those authors' own rows | 71 ms | 63 ms |
| Their 4 counters | 33 ms | 32 ms |
| Their stored analysis | 128 ms | 40 ms |
| Their action history | 62 ms | 33 ms |
| Their co-author counts | 36 ms | 33 ms |
| The current version of each signed bill, then its sections | 233 ms | 66 ms |
| **The whole route** | **861 ms** | **409 ms** |

**These timings are from a laptop, where the hop to the database is about 30 ms, and the API
is far closer than that.** So the figures say which statements exist and roughly how their
costs compare, and they never say what a reader waits. The origin reading in the table
further up is what says that.

**The largest single cost was reading whole bills' text to extract one date, and almost all
of it was thrown away.** A signed bill's card can print the day the law takes effect, and
that is resolved from the bill's own sections. All 3 ways of resolving it gate on the
sections' effective-date *headings* before reading a word of section text: 2 of them need
every section to carry a heading, and the third needs none of them to. So a bill mixing
headed and silent sections resolves nothing however its text reads. It was still fetching
that text. On page 1 of `/bills?sort=progress`, where signed bills sort first, that was
482 kB of section text crossing the region hop to serve 2 bills' dates, because 8 of the 10
bills mix the 2 shapes. Corpus-wide, 6,430 kB of the 7,379 kB held by the 146 signed bills
belongs to that unresolvable shape.

**The second was loading every stored analysis a bill has and keeping 1.** A bill keeps its
superseded summaries: 10,159 of the 10,517 enriched bills hold 2 rows, averaging 3.6 kB of
stored document each, and the serializer picks the current one and drops the rest. That was
104 kB fetched on a 10-bill page to use 67 kB of it.

**What the route runs now is 7 statements**, and none of the 4 changes alters a served
value:

- The sessions of the current Legislature come back in 1 statement rather than 2.
- A signed bill's effective date is resolved in 1 statement rather than 2, and that
  statement fetches text only for the bills whose headings leave a tier open.
- A bill's 4 counters ride back on the bill read itself, which cannot repeat a bill row
  because a bill has exactly 1 counters row.
- The chief author's own row rides back on the read of the sponsorship that names them.

**Proved rather than assumed, because "the output is the same" is the whole claim.** Ten
request shapes -- both sorts, a keyword search, a status filter, a later page, the slim
view, the count alone, one session and the whole Legislature -- were run against production
before and after and returned byte-identical bodies. Separately, all 146 signed bills in the
corpus were replayed through the old and new effective-date reads and served the identical
value for every one.

**The round-trip counts are pinned by tests, because no assertion about a served value can
see them.** Every statement above could be split back into 2 and every response body would
stay identical. `alethical/tests/test_bill_list_round_trips.py` counts them instead, and
`alethical/tests/test_bill_effective_dates_sql.py` builds the 3 section shapes in real
Postgres and requires the unresolvable one to fetch no text at all.

**What the origin reads afterwards.** Same method as the reading that raised this: the
production origin directly, a cache-busting parameter so no nearby copy can answer, on the
deployed change (commit `a5a42091`, deployed 13:40 UTC 8 Sep 2026). 7 reads each rather
than 3, reported as the median, because the spread is wide enough that 3 reads can mislead.

| What was asked for | Before | After | After, min of 7 |
|---|---:|---:|---:|
| Nothing at all, no database (`/healthz`) | 90 ms | 149 ms | 91 ms |
| No rows at all, just the count | 234 ms | 192 ms | 169 ms |
| 10 rows, slim view (`view=directory`) | 307 ms | 306 ms | 241 ms |
| 1 full row | 454 ms | 336 ms | 333 ms |
| 10 full rows, what the page asks for | 565 ms | 464 ms | 437 ms |

**The 2 columns were measured from different machines on different days, so read the
comparison as approximate rather than controlled.** The floor row is why: the machine
measuring the "after" column sits 59 ms further from the origin at its median, so every
figure in it carries overhead the "before" column does not. That makes the raw comparison
harsher on the change than a fair one would be, and the page's own read still moved from
565 ms to 464 ms.

**Taking each column's own floor off leaves what the server spends**: 475 ms before against
315 ms after for the 10 full rows a page asks for, and 364 ms against 187 ms for 1 row. That
subtraction assumes the network cost is a constant added on top, which is close to true and
not exactly true, so those 4 figures are the shape of the change rather than measurements in
their own right.

**1 row still costs much of what 10 do, because 7 statements is still 7 hops.** What
changed is how many, not that the cost is fixed. Closing the remaining gap means reading
fewer times again, which is the paragraph below.

**What is left, and not attempted here.** Three statements remain that could in principle
fold into others: the action history, the co-author counts and the effective-date read.
Each fetches many rows per bill, so folding it into the bill read would repeat every bill's
own columns once per action or per co-author, and whether that trades a hop for more bytes
than it saves is unmeasured. The cache window is deliberately untouched: bills keep the
short window so a status cannot go stale, which is a product decision and not a fix for a
slow read.

## What an uncached money answer spends its time on

A cache decides how often a reader waits. This decides how long that reader waits when
they do, and it is measured at the direct origin
(`https://alethical-api-production.up.railway.app`) with a unique query value on every
request, so no cache can answer. Once the origin accepts only traffic that came through
Cloudflare, such a reading sends the header described in
[api-cdn-setup.md](api-cdn-setup.md#accepting-only-traffic-that-came-through-cloudflare).

**Read the query plan before blaming the distance to the database.** The API runs on
Railway in `us-east4-eqdc4a` and the database is Supabase's `us-east-2` pooler, so a
request that asks 11 questions pays that distance 11 times, and that is the shape a
slow route is expected to have. It was not the shape of these routes: measured for
[#1966](https://github.com/alethical-org/alethical/issues/1966) on 4 Sep 2026,
`/campaign-finance/outside-spending` answered in 2,787 ms while `EXPLAIN ANALYZE` put
2,761 ms of it inside 2 statements. Fixing the 2 statements saved 2.6 seconds and
removing 7 of the trips would have saved about 0.3 of one, so the plan came first.

**Then the distance is what is left, and it is about 35 ms a question.** Once a route
stops asking a wasteful question, its remaining time is very nearly its statement count
times that figure. Measured 7 Sep 2026 against the live database, warm, best of 3:
`/committees/{n}/finance` spends 359 ms on 11 statements of which about 50 ms is work,
and an office-filtered `/campaign-finance/races` spends 324 ms on 9 of which about 76 ms
is work. So on a route already asking only what it needs, a saved question is worth
roughly what a saved question costs, and the 2 questions worth removing first are the
ones every money read repeats: which register is live, and how many rows a list holds
beside the rows themselves.

**Four costs, each measured, each with a rule that follows from it.**

| What cost the time | Measured on the live release | The rule |
|---|---|---|
| `initcap(trim(...))` on every row, 4 times over | ~300 ms per pass over 41,130 rows, so ~1.2 s of one answer | Group on the column's own text first and tidy the handful of values the grouping leaves |
| `count(DISTINCT <expression>)` | 1.4 s for 2 of them over the same 41,130 rows; Postgres sorts for each | Count a `GROUP BY` instead, which hashes: the same 2 counts cost 43 ms |
| Asking a per-row question about a per-committee fact | 1.3 s to test 41,130 rows for linkability, 30 ms to test the 1,131 committees they name | Reduce to the distinct subjects before the question that is about subjects |
| Reading every filing in Minnesota to answer about a few committees | 55,845 figure rows returned, built twice per committee page | `campaign_finance_filings.reported_totals_for` for a read; `filings_context` is the loader's own sweep |
| Asking a 1-row question in 2 requests | resolving the live register read the pointer and then the snapshot it names, on every money read and twice on 4 of them | Join the pointer to what it names, so the answer costs 1 request; `campaign_finance_filings.live_filings_snapshot` |
| Asking for a list and its length separately | 2 walks of one matched set, 1 round trip apart | Carry the count on the rows with a window, as `campaign_finance_search` does for members and `campaign_finance_payments._fetch` does for a committee's payments |
| Asking "does this filer have any row" as `SELECT DISTINCT ... UNION` | 2.0 s to walk the 72,951 rows the 59 counterparties on one page of donations had ever filed, when 1 row each answers it | One `EXISTS` per number over `unnest(:numbers)`, which stops at the first hit: 45 ms for the same answer (`campaign_finance_payments.linkable_committees`) |
| Asking which register is live once per caller inside 1 pinned request | 3 round trips on a committee page, 6 on one year of a legislator's money tab, every answer identical because `REPEATABLE READ` makes it so | Remember the first answer for the life of the pinned transaction and no longer (`campaign_finance_filings.mark_pinned_read`); an unpinned session, which is what the loader holds, still asks every time |
| Proving a snapshot's rows are still held with a `count(*)` per table | 3 round trips before any lobbying read could begin | Ride the counts on the statement that names the snapshots, as scalar subqueries (`lobbying.published_pair`) |
| Reading the same few rows about 1 subject from 3 functions | a legislator's review decisions read 3 times a year-request; a committee's refund summaries twice | Read once and pass the list down (`independent_spending.every_link`); split published from known in Python (`committee_refunds`) |
| Asking 4 aggregates of the same 2 tables under the same 2 keys separately | 4 of a legislator's 24 statements and 4 of a committee page's 18 | One `UNION ALL` of the 4 groupings, tagged by a `part` column, remembered for the pinned request (`campaign_finance_reader.money_rows`) |
| Reading a second pointer table and a stored check after the release read | 2 trips before the first figure on every money read | Outer-join the pointer and carry the check on the release read; remember both (`committee_finance.current_release`) |
| A yes-or-no test, then the rows it permits | 2 trips for the donors-by-state block | The test as a 1-row derived table and the rows as a `LATERAL` read gated on it, so 1 row comes back saying no (`committee_donor_states`) |
| A value read first so a second read can be bounded by it | 2 trips for the filed lines by kind | Name the first read as a sub-result (`WITH`) and take the bound from it inside the same statement (`committee_stated_by_kind`) |
| Loading a to-one child of each collection row with its own statement | 3 of a profile read's 11 statements | Chain `joinedload` onto the collection's `selectinload`, so the child rides on the collection's statement (`legislator_profile_stmt`) |
| Counting 3 figures over one set in 3 statements | 4 of the landing summary's 10 | One statement with the set as a `WITH` and the figures as scalar subqueries (`legislator_committee_confirmations`) |

**Measured again on 17 Sep 2026, for the deepest money pages, with the same
per-trip cost.** Traced from a laptop 32 ms from the database, so a saved trip is worth
what it is worth from Railway, and every response was compared byte for byte against
the live origin's before the change (only the `current_claim_validated_at` clock
differs). Statement counts exclude the tracer's own `SET TRANSACTION READ ONLY`.

| Route | Statements before | Statements after | Warm time before | Warm time after |
|---|---:|---:|---:|---:|
| `GET /committees/20003/payments?direction=received&year=2025&limit=250` | 6 | 5 | 809 ms (0.44 s of it 1 statement) | 332 ms |
| `GET /committees/20003/payments?direction=made&year=2025&limit=250` | 6 | 5 | 1,373 ms (1.0 s of it 1 statement) | 326 ms |
| `GET /committees/20003/finance?year=2025` | 24 | 21 | 999 ms | 897 ms |
| `GET /legislators/jim-abeler/campaign-finance?year=2024` | 38 | 30 | 1,448 ms | 1,158 ms |
| `GET /campaign-finance/outside-spending?spender=20003` | 8 | 7 | 448 ms | 394 ms |
| `GET /lobbying/principals/5359` | 9 | 5 | 475 ms | 304 ms |
| `GET /lobbying/lobbyists/1733` | 11 | 8 | 766 ms (0.5 s of it 1 statement) | 659 ms before the index below |

The 2 payment reads were 1 bad plan each: the link check above. The lobbyist page's
remaining 0.5 s is 1 statement, the lobbyist's own campaign donations, which walked all
583,222 live contribution rows because nothing indexed the donor's registration number;
migration `0055_cf_contributor_number_index` adds a partial index on
`(snapshot_id, contrib_reg_num)` over the 85,771 rows that carry one, built with
`CREATE INDEX CONCURRENTLY` from Alembic's `autocommit_block` so the deploy never blocks
the nightly load. The 2 aggregate routes are now almost entirely trips: no statement on
the committee page or the legislator year takes more than about 50 ms of work, and every
one that remains is a different question, so what is left there is asking fewer questions
per block rather than any plan.

**Measured a third time on 17 Sep 2026, for the same pages, after the trips that were
left were read for repeats across module boundaries.** Same method: a laptop 32 ms from
the database, warm, best of 5, every response byte-identical to the live origin's before
the change except the `current_claim_validated_at` clock. Statement counts exclude the
tracer's own `SET TRANSACTION READ ONLY`.

| Route | Statements before | Statements after | Warm time before | Warm time after |
|---|---:|---:|---:|---:|
| `GET /legislators/jim-abeler/campaign-finance?year=2024` | 30 | 24 | 1,104 ms | 942 ms |
| `GET /legislators/dan-wolgamott/campaign-finance?year=2024` (2 committees) | not measured | 25 | not measured | 996 ms |
| `GET /committees/20003/finance?year=2025` | 21 | 18 | 897 ms | 764 ms |
| `GET /lobbying/principals/5359` | 5 | 4 | 304 ms | 281 ms |
| `GET /lobbying/lobbyists/1733` | 8 | 7 | 659 ms | 382 ms (after the index above) |
| `GET /campaign-finance/outside-spending?spender=20003` | 7 | 6 | 394 ms | 363 ms |
| 11 year buttons on a member's money tab, 2015 to 2026 | 11 requests, ~30 statements each, about 4 s in all | 1 request, 11 statements (14 with 2 committees) | about 4 s | 490 ms (618 ms with 2 committees) |

Every statement on these routes now costs about 33 ms and none does more than about
50 ms of work, so each row above is the trips removed and nothing else. Six more rules
follow from what was removed, each measured on the legislator year:

| What cost the time | Measured on the live release | The rule |
|---|---|---|
| Reading one committee's register row from 3 modules | `cf_filer` read 3 times a year-request: its kind, its office and closing date, its registration date | One projection of the row, remembered for the life of the pinned transaction (`campaign_finance_filings.filer_records`); a legislator's year reads it once for every committee the page names |
| Reading one committee-year's report catalogue from 2 modules | `cf_filing_report` read for the filing calendar and again, a round trip later, for the correction count | One read carrying the version history too, remembered per filer-year (`campaign_finance_filings.catalogued_reports_for`) |
| Asking whether the outside-spending file reaches the year before reading the committee's rows | 2 statements per committee-year on every committee page and legislator year | The coverage question rides on the totals statement as a column, through an outer join that still answers on a committee with no rows (`independent_spending.spending_for_committee_if_year_covered`) |
| Reading the payment dates and the cash figure off the same rows separately | 2 aggregates over the same filter, 1 round trip apart | One statement grouped by year (`legislator_finance.named_payment_facts`), which also answers for a span |
| Setting the isolation level with a statement | `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ` as the first trip of every money read | Carry it inside `BEGIN` through the connection's `execution_options`; verified against the production pooler that the level holds inside the transaction, sends no statement, and the next transaction on the same pooled connection is back to `read committed` (`committee_finance.pin_to_one_view`) |
| Colouring 11 year buttons with 11 copies of the whole per-year answer | 11 requests, 3 at a time, about 4 s, reading only `link_state` and each committee's `split.state` and `split.reported_total` | One route for the span, `GET /legislators/{id}/campaign-finance/years?from=&to=`, reading each dataset once for all of its years and folding each committee-year through the per-year route's own functions; equality with the per-year route is pinned by `alethical/tests/test_legislator_finance_years.py` and was checked on production for 9 members across 2015 to 2026 with no difference |

**What is left on a legislator's year is 24 different questions, and 4 of them are the
same 2 verdicts asked twice.** The stated-split verdict table is read once for the split
and joined twice more, once by the donor-kind block and once by the donor-state block,
each with its own eligibility shape; the filing figures are read once for the totals and
once by the donor-kind block with the verdict joined in. Folding those would mean one
module reading another's SQL, and each block owns the honesty of its own join, so they are
left as they are and named here so the next reader does not re-find them.

**A statement count is a test and a time is not.** A seeded test database holds a few
rows on the same machine as the tests, so it cannot reproduce the distance to the
database and a wall-clock assertion there measures the laptop. What
`alethical/tests/test_money_read_costs.py` asserts instead is the *shape* of each
read: that a committee request never calls the statewide sweep, that an office-filtered
race page passes only that office's committees, and that the outside-spending record is
read in one request. Times live in the pull request and on the issue, measured against
production.

**What search still costs, and why no query shape fixes it.** `/campaign-finance/search`
is the one money read still far above 0.3 s: 0.62 s to 1.51 s at the direct origin on
7 Sep 2026, depending on what was typed. Nearly all of it is 1 question asked 3 times,
once per download: how many distinct names carry this string, counted up to 200.
Postgres answers it by walking the name index alphabetically and stopping at 200 names,
which is instant for a common fragment and slow for a rare one, because a rare one is
only confirmed by walking to the end of the alphabet: 838 ms for "education" against
39 ms for "smith". Gathering the match set through the trigram index instead reverses
which strings are slow rather than removing the slowness -- 19 ms for "education" and
374 ms for "mar" -- so it is not taken, and the full measured table sits beside
`COUNTED_UP_TO` in `alethical/api/services/campaign_finance_search.py`. The shape that
is cheap in both directions is a per-release list of the distinct names with their
counts: 131,510 names against the 1,002,326 payment rows they are read from. That is a
second copy of a fact, so it waits on a decision rather than on evidence.

**The one narrowing that must stay statewide is a coverage question.** Whether the
contributions download holds any row at all for a year decides whether a committee with
no rows is silent or beyond our copy (`.claude/rules/grounded-answers.md` rule 12).
Asked of the listed committees alone, a race page with no rows in an open year would
read "we have nothing for this year" instead of "nobody has filed yet", so that
question keeps the whole download as its subject and rides in the same statement.

## How often a reader gets each of the 2 speeds

**Both speeds above were real and neither said how often it happens, so every
decision made from them rested on a guess. It does not any more: over 28 complete
UTC days, 11 August to 7 September 2026, our own server built 91.9% of the reads of
`/api/v1/bills`, and the reader was the one waiting for 87.3% of them.** So the
464 ms origin figure is very nearly what a bill-list reader pays, and the 90 ms
cached figure describes about 1 read in 8. Read from Cloudflare's own record of its
own cache by
[`scripts/report_origin_share_by_address.py`](../../scripts/report_origin_share_by_address.py)
([issue 2045](https://github.com/alethical-org/alethical/issues/2045)).

**Two shares, not one, and the difference is the whole reason the money window is
worth having.** Cloudflare labels every response with what its cache did
([its own definitions](https://developers.cloudflare.com/cache/concepts/cache-responses/)).
`miss` and `expired` mean the reader waited on Railway. `updating` means the reader
was handed a stale copy immediately while Cloudflare refreshed it behind them: our
server still built an answer, but no reader waited for it. `hit` means no origin read
at all. So "built here" is what the origin cost us and "reader waited" is what it
cost a person, and only the second one is a reader-facing problem.

Requests Cloudflare never considered cacheable are counted apart and left out of
every share: a signed-in read, an admin read and the saved-question reads carry
`private, no-store` or an `Authorization` header, and a share that put them in its
denominator would report the cache as failing on requests it was never offered.

| API address | Requests | Built here | Reader waited |
|---|---:|---:|---:|
| `/api/v1/bills` | 9,595 | 91.9% | 87.3% |
| `/api/v1/bills/<bill>` | 117,303 | 96.3% | 95.7% |
| `/api/v1/bills/<bill>/versions` | 4,918 | 98.1% | 97.2% |
| `/api/v1/bills/<bill>/votes` | 442 | 89.1% | 80.5% |
| `/api/v1/bills/featured` | 559 | 87.1% | 71.6% |
| `/api/v1/legislators` | 2,985 | 96.5% | 94.9% |
| `/api/v1/legislators/<who>` | 3,302 | 96.3% | 93.0% |
| `/api/v1/legislators/<who>/campaign-finance` | 1,185 | 96.9% | 93.8% |
| `/api/v1/legislators/<who>/independent-spending` | 1,433 | 94.6% | 80.0% |
| `/api/v1/legislators/<who>/bills` | 325 | 91.4% | 82.8% |
| `/api/v1/legislators/<who>/votes` | 295 | 82.4% | 72.2% |
| `/api/v1/committees/<n>/finance` | 5,567 | 87.7% | 79.9% |
| `/api/v1/committees/<n>/payments` | 2,013 | 95.4% | 93.1% |
| `/api/v1/campaign-finance/summary` | 664 | 74.4% | 50.8% |
| `/api/v1/campaign-finance/committees` | 404 | 79.2% | 59.4% |
| `/api/v1/campaign-finance/outside-spending` | 388 | 70.9% | 49.7% |
| `/api/v1/campaign-finance/filings` | 311 | 80.7% | 62.1% |
| `/api/v1/campaign-finance/races` | 228 | 61.4% | 28.5% |
| `/api/v1/campaign-finance/search` | 110 | 77.3% | 63.6% |
| `/api/v1/sessions` | 1,706 | 76.8% | 58.7% |
| `/api/v1/policy-areas` | 652 | 88.2% | 73.0% |
| `/api/v1/meta` | 780 | 84.2% | 68.2% |
| every `/api/v1` read | 157,273 | 95.0% | 92.9% |

`/api/v1/campaign-finance/payments-under-name` (40 records) and
`/api/v1/committees/<n>/filings` (6) are withheld rather than printed, and so is
`/api/v1/search`, which was asked for once. A percentage of 6 requests is not a
measurement, and the tool refuses one under 50 records rather than printing a
confident figure.

**The gap between the 2 shares is what serving a stale copy is worth, and it is
large.** On `/api/v1/bills` it is 5.3 points and on
`/api/v1/campaign-finance/races` it is 32.9, which is more than half of that address's
origin reads happening behind a reader who had already been answered. That is
`stale-while-revalidate` doing its job, and it is on cacheable public record reads, at 5 minutes
for bill and vote records and at a day for the 6 named money records.

**Nothing here prices the difference between those 2 windows, and the addresses
cannot be compared to work it out.** Both windows carry a stale grace, so both
produce background refreshes; the addresses with the widest gaps include short-window
ones (`/api/v1/legislators/<who>/independent-spending`, 14.1 points) and the money
addresses whose figures are partly our own traffic. Changing a window is out of scope
on [issue 2045](https://github.com/alethical-org/alethical/issues/2045) and is a
reader-visible trade for the Alethical team to make, not a conclusion to draw from
this table.

**Why so little is answered from a copy at all is traffic against window, and the
traffic is not there yet.** Cloudflare keeps a separate copy at each of its own
locations, and a bill read keeps one for 60 seconds plus a 5-minute grace.
`/api/v1/bills` was asked for about 369 times a day across the whole world, so the
previous reader at the same location rarely asked for the same address inside the
same 6 minutes. Nothing is misconfigured. A location that has served nobody inside
the window has nothing to hand over, which is the same per-location fact recorded
above under **How old a current claim can be, end to end**.

**So a saved database statement is worth its full measured cost to nearly every
reader, and a cache is not an argument against removing one.** The 4 statements
removed from the bill list for
[#2040](https://github.com/alethical-org/alethical/issues/2040) are paid by 91.9% of
its reads, not by a cold minority.

### What this measurement can and cannot say

**It counts our own answers, not the people who asked for them.** The only thing the
tool asks Cloudflare per address is the cache status. No country, device, browser,
element, referrer, query string, network or reader identity is requested, and a test
pins that (`alethical/tests/test_report_origin_share_by_address.py`).

**It covers `api.alethical.com` only.** The Vercel records for `www.alethical.com`
are DNS-only, so Cloudflare never sees the page HTML and holds no copy of it. What
Vercel's own page store does is bounded by `api/page.ts` and is not measured here.

**Who is asking turns out not to change the answer, which was worth checking rather
than assuming.** Verified bots are excluded from the table; counting them in moves
the bill list from 91.9% to 92.5% and the whole surface from 95.0% to 95.2%. A
one-off read of Cloudflare's browser-family totals, taken to test this and not part
of the tool, put `/api/v1/bills` at 91.9% built here for requests carrying a
recognised browser against 92.0% for everything else. So the share is a property of
the window and the traffic rather than of the requester.

**A request count is not reader demand, and the biggest row is the one that proves
it.** `/api/v1/bills/<bill>` is the busiest address family in the table and its
volume is a machine walking the whole corpus. Measured over the same 28 days with
verified bots excluded: the requests are spread across at least 10,000 distinct bill
addresses, which is the query's own row limit, against a corpus of 10,471 bills; the
least-requested of those 10,000 was asked 7 times and the busiest single bill only
215 times; and 106,174 of 117,891 kept records carry no recognised web browser,
against 5,759 Chrome, 3,377 Firefox and 2,211 Edge. Readers concentrate on a few
bills and leave most of the corpus untouched, so a near-uniform 7 to 14 requests
against every address we hold is a sweep. It is not a *verified* bot, so
`--include-verified-bots` does not separate it and nothing in this dataset can.

**The shares survive that and a ranking by request count does not.** For requests
carrying a recognised browser `/api/v1/bills/<bill>` is 94.5% built here and 93.6%
reader waiting, against 96.5% and 95.9% for everything else, which is the same
near-identical split the bill list shows. So every share above stands. What this
table cannot answer is which page readers most want faster: page views answer that,
Vercel already records them, and `api/traffic.ts` reads them. Choosing work by the
request counts here would be optimising for a crawler.

**The 4 money addresses a job warms, and the ones our own probes reach, are not
reader behaviour.** `.github/workflows/warm-money-pages.yml` reads
`campaign-finance/summary`, `committees`, `races` and `outside-spending` after each
production release and once a day; it first ran on 4 September 2026 and succeeded 12
times inside this window, so 48 of those rows are the warmer.
`/api/v1/campaign-finance/races` received requests on only 4 of the 28 days: 156 on
4 September, 3 on the 5th, 4 on the 6th and 70 on the 7th. The 2 busy days are the 2
days this file's own money measurements were taken. So the money rows are largely
measuring us, and 3 requests a day is the size of the reader traffic underneath them.
The bill addresses, at 343 a day every day, are not in that position.

**Cloudflare drops records under load and says by how much, and its `count` is
already corrected for it.** Every count above is Cloudflare's own whole-traffic
estimate, read straight off `count`; the records it kept are the separate
`confidence.count.sampleSize`, and the floor of 50 is applied to those, for the same
reason `scripts/report_page_speed_by_address.py` does it: an estimate can look like a
hundred measurements while resting on one. Until 8 Sep 2026 the tool multiplied
`count` by the group's average sampling interval as well, which scaled every total
twice (up to 10% high on these rows) and, because each cache status is its own group
with its own interval, moved the shares: on the bill list a second scaling read 91.6%
built here where the estimates alone read 91.9%
([issue 2121](https://github.com/alethical-org/alethical/issues/2121)). Every figure
in this section is from the corrected tool.

**One cross-check is unavailable and the reason is a permission.** Cloudflare's
unsampled hourly totals would confirm these estimates, and they sit in a zone-scoped
dataset that the Account Analytics Read token cannot reach: asked on 8 September 2026,
that token returns an empty zone list, and the account-scoped hourly dataset refuses
the path outright. So the adaptive dataset is the only source, and its near-1
sampling interval is what stands in for a second opinion.

Run it with `CLOUDFLARE_ANALYTICS_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` set:

```bash
python scripts/report_origin_share_by_address.py
```

Nothing reads it on a schedule. The token lives on Vercel and not in GitHub Actions'
secrets, which only the maintainer can change, and
[issue 516](https://github.com/alethical-org/alethical/issues/516) already owns that
gap for the page-speed report next to it.


## Private activity totals: 8 Sep 2026

The activity totals used by `/admin/metrics` asked the database 19 questions
per read. Combining the time windows, lifetime totals, and current reader/follow
counts reduced that to 6. The 7-day and 30-day UTC boundaries, incomplete-history
markers, and team/test exclusions retain their existing meaning.

These are 3 runs before and 3 after, using local code against the production
database in enforced read-only transactions. The clock covers only
`site_metric_data`; it excludes opening connections, HTTP requests, sign-in
checks, and browser work. Returned records and query parameters were not printed.

| Code | Database questions per read | Each run, milliseconds | Median, milliseconds |
|---|---:|---|---:|
| Before batching | 19 | 646.400, 1,228.734, 622.344 | 646.400 |
| After batching | 6 | 198.842, 179.917, 185.541 | 185.541 |

The median fell 71.3%. This measures the database-read improvement, not a full
page-load or deployed-server time. Local database tests enforce the 6-question
bound and cover exact window edges, incomplete history, excluded/inactive
accounts, and distinct people and followed records.

## Remaining options with a real tradeoff or open proof gap

| Option | Benefit | Tradeoff or proof gap | Decision |
|---|---|---|---|
| Send useful page content in the first HTML response | Removes the empty-page wait on cold primary pages and deep links | The separate public serving path now covers records, Home, Find My Legislator, Bills, and Legislators; the full navigation rebuild remains larger | Shipped narrowly through [#1396](https://github.com/alethical-org/alethical/issues/1396); keep [#502](https://github.com/alethical-org/alethical/issues/502) for the broader rebuild |
| Load 2 chief-authored bills first on phone profiles | Avoids the measured 47 KB, 1.56-second cold request | “Show all” would start a later request and make that click wait | Do not ship as no-tradeoff work |
| Replace Space Grotesk or JetBrains Mono | Could remove about 13 to 44 KB of font downloads on pages using them | Changes the logo or code-like visual style | Do not treat as performance-only work |
| Remove screens that web links currently redirect away from | Removes about 5 KB from the website program | Some screens still support phone or signed-in flows, including the working chat room that currently lacks a public door | Do not call this dead code without a capability decision |
| Skip rendering off-screen bill text | Can help unusually large bills | Can break section jumps, browser search, and accessibility; the measured sample was only 477 elements | Reconsider only after a real large-bill trace shows rendering is the bottleneck |

## Release proof

A safe page-load release is done only when:

- every required public page type loads directly on phone and desktop with 0 browser errors;
- old shared links still work;
- sign-in, session restore, citations, and current record fields are unchanged;
- the current production file or request count is smaller by direct measurement; and
- the live release passes after the merge, not only in a local build.

**A guard that has never been seen to fail is not known to work, and the only way
to find out is to break the code on purpose and watch.** Both failures below
printed a pass, and neither was catchable by reading the guard:

- A test written for the cache-window rule asserted a fact about a string
  constant rather than about the middleware, so restoring the exact bug it
  existed for still passed it. The repair was to extract the decision into a
  named function the test could drive with real paths
  (`public_cache_control_for_path`), never to loosen the test.
- A build check compressed files differently from production, so it certified a
  size limit the real release was failing.

So a new guard is finished only once the change it forbids has been made,
the guard has been seen to fail, and the change has been reverted. Reviewing
2 people over a guard's source does not substitute: both of the above were
reviewed and neither reader could have seen it, because the guard's text looks
correct and only its reach is wrong.


## TV records: 13 October 2026

[Issue 2606](https://github.com/alethical-org/alethical/issues/2606) covers TV
browse tabs, file/folder/agency/station pages, search, source dates, recent files
and the private review list. The accepted visual treatment stays.

The causes were whole-archive reads for individual records, transferring all
extracted text before matching search, repeated recent-file shaping, 2 database
reads per review row, a second initial year request, full reloads on internal TV
links, and repeated original-page rendering.

The corrections scope deep reads to their station or complete relevant file
histories, select only agency-bearing extraction fields, filter conservative
indexed search candidates before exact Python casefold matching, group station
dates into 2 reads, and shape only the 9 selected recent files. Review status and
page counts are batched: 4 reads for 25 rows instead of 52. Copy selection remains
bound to station, file and hash. Files that moved folders keep their full history;
related approved copies outside the local scope use exact identity reads.

The first browse response resolves the default year. All years and recent-file
return context survive navigation. Internal TV links use the running application
with fresh administrator access for the destination. Folder files and other-file
suggestions use stable filename/identity order.

Immutable original-page pixels use a process-local LRU bounded to 128 entries and
32 MiB. Fresh authorization and exact retained-source existence checks precede
every hit. PNG-only requests skip generating an unused PDF. Approved-copy images,
checks, permissions and withdrawal decisions are not cached.

### Paired read-only comparison

3 before and 3 after calls per surface, alternating code order against the same
production database in read-only transactions. These medians cover service work
and database transport, excluding connection opening, HTTP, authorization, image
transfer and browser rendering. They are not full-page loading promises. Small
differences on unchanged reads reflect network variance. The held dataset had
4,636 source rows; no production records were written.

| Surface | Before, ms | After, ms |
|---|---:|---:|
| Station folders | 625.3 | 272.3 |
| Agency names | 687.4 | 440.6 |
| Stations tab | 285.5 | 320.6 |
| Years tab | 287.4 | 311.2 |
| Search for Crowley | 4,269.3 | 945.0 |
| File | 391.6 | 300.7 |
| Folder | 268.7 | 166.0 |
| Agency | 609.0 | 408.6 |
| Station | 604.7 | 509.7 |
| Counts | 203.2 | 198.2 |
| Sources | 129.8 | 138.3 |
| Recent files | 348.1 | 276.6 |
| Review files | 1,759.7 | 173.6 |
| Review folders | 177.7 | 193.6 |

All 14 responses retained equal data after normalizing previously unspecified
row/category ordering. Search transferred 6,376 database rows instead of 26,344.
Search service time fell 77.9%; review-file read time fell 90.1%.

### Prevention and limits

Regression checks cover Unicode expansions and literal wildcard searches, moved
folders and older approved versions, cross-station related copies, the 4-query
review bound and exact source binding, bounded pixel reuse and missing-source
rejection. Browser tests cover the first year response, All years return, no
document reload, browser Back and revoked permission during a record change.
Existing slow/failure/out-of-order, withdrawal, menu, image and three-band checks
remain in the acceptance suite.

No shared private-response cache is added. First original renders and uncached
network requests still incur their actual work. The reading guide and expense
page share the navigation improvement; their evidence and rendering semantics
are unchanged. Future archive growth may justify database-side aggregation of
browse projections, but does not justify an unmeasured rewrite now.

### Dashboard campaign-money questions

Fetch the selected ranking as soon as its investigation opens, in parallel with the
answer screen's code. A saved investigation first resolves its workspace access and
source version. Opening the Dashboard alone starts no ranking reads.

Each answer reads one consistent set of filings. The party comparison pages both
parties in one query with a separate count and completeness check for each party.
House spending checks the underlying expenses before showing a category total.
Outside spending shares the spender lookup across directions. The lobbyist query
uses a partial index on filed lobbyist contributions and still admits original
rows identified by reviewed donor evidence.

The baseline signed-in Chrome medians from Dashboard click to first linked amount
were 858 ms for state parties, 812 ms for House spending, 1,902 ms for lobbyists
and 785 ms for outside groups (3 reloads each, December 7, 2026). Compare using
the same four amounts and a fresh Dashboard load each time. Time repeat visits
separately because a warm browser can hide first-visit work.

### Research records on the Dashboard

Time the click from a freshly loaded signed-in Dashboard until a reader can open
a record, then go Back and repeat the click. On a record page, wait for the
sourced fact or original filing link. On Following, an account with no follows
can measure only the settled empty state. Record the viewport, filter, filing
year, sample size and cache conditions alongside each timing. An API response or
a visible tab label does not establish when the records became usable.

The Campaign finance overview counts all account types in one query and totals
payments in one pass per source. The API keeps those counts and totals in memory
for each published release, register and year, and counts the current year when
the server starts, so a reader opening the Overview does not wait for the
170,000-row count. A new publish starts a fresh count. A saved answer also expires
after 30 minutes, so an operator's change to the live register in place (a restored
committee-year, filled-in filing dates) shows within half an hour. The party-filing check behind "Between committees" changes
apart from a release and still runs on every read. On production records the
count took 0.6 to 3.9 seconds and a saved answer 0.22 seconds from a laptop, with
identical figures. The donor pages use indexes on gift categories
and outgoing refunds. For an all-years ranking, read gifts in filing order before
grouping people and unresolved names. Search all records can stop collecting
matching spellings once it has proved another page exists. The detailed name
search still reports its counts. Both searches check the retained source rows
against the published file. See [research page and record timings](https://github.com/alethical-org/alethical/issues/3064)
for the browser results and comparisons.

The all-record search reads lobbying principal names, their latest reporting year
and whether the link opens a spending record or a registration. Count matches in
the same query that chooses the visible names. The lobbying directory still needs
amounts, alternate registered names and year filters. On December 8 the full
25-per-group “Chamber” lookup used 17 database statements instead of 22. Two
paired read-only runs returned the same 84 results in the same order. The earlier
10-second browser timeouts have no per-request database trace, so this comparison
cannot assign their cause.
Completed lookup service calls at or above 3 seconds log the elapsed milliseconds
for the grouped search, combining the matching records, and both steps together.
The timer starts after access is granted and stops before response rendering.
The log includes no search text or record or account identifiers.

## Bill pages, lobbyist donations and vendor searches

- A bill detail request loads the relationships it needs during the original lookup.
  When all sponsors are requested, the chief authors come from that same list in filed
  order. This saves 3 database trips for the bill, sponsors and service periods. The
  summary read takes only the current bill summary. The validation scripts still read
  full records with votes.
- Group lobbyist contributions by registration, filing year and recipient before
  matching the roster. On the December 18, 2026 copy the old plan discarded 67,993
  unrelated rows. The new plan used the lobbyist index and touched 19,594 database
  buffers instead of 64,291. In 6 paired read-only checks, all 1,701 entries, order,
  amounts, coverage and metadata matched. The median service read went from 429 to
  261 ms across those checks, including network time from the test machine. This
  measures that sample, not the time to display a page. Keep snapshot completeness,
  receipt dates, filing comparisons and donor proofs intact.
- In Alethical.AI, Payments and Paying committees let the payment read choose the
  latest filing year by default. Loading the list of available years must not start
  a second payment read. Explicit year selections still go to the server. A result
  for another year must never appear under the chosen year.
- The limit of 4 simultaneous Alethical.AI reads covers the response body. A busy
  server’s retry delay releases the spot. Failed or incomplete record searches keep
  the last usable results labelled with their original query and offer a retry.
