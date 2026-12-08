<!-- describes: api/page.ts, api/sitemap.ts, apps/frontend/src/lib/share.ts, apps/frontend/src/navigation/documentTitle.ts, apps/frontend/public/index.html, apps/frontend/public/robots.txt, apps/frontend/scripts/generate-brand-assets.mjs, vercel.json, apps/frontend/src/lib/committeePaymentsPage.ts, apps/frontend/src/lib/committeeMoneyShared.ts, apps/frontend/src/navigation/webRoutes.ts, apps/frontend/src/components/tvAds/Guide.tsx -->

# What each page tells search engines and link previews — decisions

Public pages return their own titles, descriptions, and readable content in the first
response. People and search engines receive the same page. The serving behavior and
its evidence are recorded in §12 onward; later sections name subsequent extensions
and their limits.

Sections 1–11 preserve the dated initial proposal and measurements from 11 August
2026 for [issue 1325](https://github.com/alethical-org/alethical/issues/1325). Their
failure descriptions, unchecked acceptance list, and requests for approval are
historical, not a list of current defects or pending decisions. Sections 12 and 13
record the delivery of the 2 proposed releases. Use the later applicable section
when it changes a choice in the initial proposal.

---

## 1. What is actually broken, measured

Measured 11 Aug 2026 by asking the server for the raw page (`curl`), not by looking at the browser
after the page finishes loading.

**Confirmed broken.** The home page, the legislator list, and Aisha Gomez's profile all return the
exact same file, byte for byte (same `md5` fingerprint: `393a4e47…`). Every one says
`<title>Alethical</title>`, carries the same one-line description, and points at the same preview
picture. There is no "this is the real address of this page" tag (`<link rel="canonical">`) and no
machine-readable description of the subject. `robots.txt` and `sitemap.xml` both return 404.

**Not broken, and the issue assumed it was.** Sharing a link already works. When Facebook, X,
LinkedIn, Slack, Discord, WhatsApp, or Reddit fetches a page, the server hands them a different,
correct file:

| What was asked for         | What the sharer gets back                                                    |
| -------------------------- | ---------------------------------------------------------------------------- |
| `/legislators/aisha-gomez` | `Rep. Aisha Gomez: Democratic-Farmer-Labor, House District 62A \| Alethical` |
| `/bills/94-2025-HF719`     | `HF 719: Statewide Capital Projects and Bonding Bill \| Alethical`           |

The bill description is the real plain-language summary of what the bill does. So the machinery to
write a correct title for any page **already exists and already runs in production**: a small
program (`api/social-preview.ts`) whose wording rules live in `apps/frontend/src/lib/share.ts` and
are covered by tests (`share.test.ts`, `socialPreviewEndpoint.test.ts`). It is switched on by a list
of names in `vercel.json` that includes the social networks and **does not include Google or Bing**.

**Search engines get nothing.** Asking as Google (`curl -A Googlebot`) returns the nameless page.

### Being precise about which missing piece actually hurts

Two things are easy to overstate here, and getting them right is load-bearing:

- **A missing `robots.txt` is not a problem by itself.** A search engine reads 404 as "no
  restrictions, crawl everything." We need the file to point at the sitemap and to make a
  deliberate choice about AI crawlers, not to fix indexing.
- **"Too late for a crawler" is only half true.** Google and Bing both run a page's programs and
  can eventually see the title the browser sets. What the first response gets you is _reliable and
  immediate_; what rendering gets you is _deferred and not guaranteed_. So the honest case for
  fixing the first response is dependability for every reader, not that Google is blind.

The headline damage is the identical titles. Pages that look the same get folded together and only
one is kept, so the other 10,670 are effectively invisible however well they are crawled.

---

## 2. The cause

**The site is built as one file.** The app is Expo / React Native Web. Its build step
(`expo export --platform web`) produces a single page skeleton, `index.html`, from the template at
`apps/frontend/public/index.html`, plus the program files that fill it in. One skeleton, one title.
The template even hardcodes the home page's address as every page's address (`og:url`).

**The server sends that one file for every address.** `vercel.json` has a catch-all rule: anything
that is not a picture or a program file gets `/index.html`. The app then reads the address bar and
draws the right page — in the visitor's browser, after delivery.

**And the app overwrites the title afterward.** A formatter in
`apps/frontend/src/navigation/RootNavigator.tsx` sets the tab title to `{screen name} | Alethical`,
which produces `Legislator | Alethical` — generic, no person's name. This matters for the fix: a
correct title injected by the server would be **overwritten a moment later** by this formatter, and
a search engine that runs the page would record the generic one anyway.

One thing is already right: `alethical.com` redirects to `www.alethical.com` (a 308), so the site
does not compete with itself across two spellings of its own name.

---

## 3. What each page should say

Rules that generate every page, not examples. They carry over to campaign finance without a rewrite.

1. **Be as specific as the address is.** If the address names one person, the title names that
   person.
2. **Promise only what the page shows**, checked against the page's real sections, and only when
   those sections have data in them.
3. **Use the word a person would use.** Never a bill's official statutory title, which is a
   paragraph of legal cross-references.
4. **Never state a number, total, or status the page cannot back.**
5. **Prefer accuracy over variety.** Two pages sharing a description is not penalised; a
   description varied into inaccuracy is worse than a repeated one.
6. **The title ends with `| Alethical`. The description never mentions Alethical.**

| Page                         | Title                                                                                                                                                                                                                                             | Description                                                                                                                                                                                                                                                                                |
| ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Legislator                   | `{Name}, Minnesota {chamber} District {code} \| Alethical`                                                                                                                                                                                        | `See {Name}'s committee assignments, chief-authored bills, and contact information in the Minnesota Legislature.`                                                                                                                                                                          |
| Bill                         | `{HF\|SF} {number} ({year}): {plain-language short title} \| Alethical`                                                                                                                                                                           | First sentence of the plain-language summary.                                                                                                                                                                                                                                              |
| Bill, no summary yet         | `{HF\|SF} {number} ({year}) \| Alethical`                                                                                                                                                                                                         | `See what {HF\|SF} {number} would do and where it stands in the Minnesota Legislature.`                                                                                                                                                                                                    |
| Bill list                    | `Search Minnesota bills \| Alethical`                                                                                                                                                                                                             | `Search bills in the Minnesota Legislature by topic, chamber, and status.`                                                                                                                                                                                                                 |
| Legislator list              | `Minnesota House and Senate members \| Alethical`                                                                                                                                                                                                 | `Find a Minnesota legislator by name, chamber, or party.`                                                                                                                                                                                                                                  |
| Home                         | `Alethical: Minnesota political intelligence & campaign strategy`                                                                                                                                                                                 | Direction approved on 24 Sep 2026. Keep political intelligence first, followed by campaign strategy.                                                                                                                                                                                       |
| Campaign finance (Sept 2026) | `{Name}: campaign finance, Minnesota {chamber} District {code} \| Alethical`                                                                                                                                                                      | `See who contributed to {Name}'s campaign, from official Minnesota filings.`                                                                                                                                                                                                               |
| Committee                    | `{Filed name} — Minnesota campaign money \| Alethical`                                                                                                                                                                                            | `Money in and money out for the {kind} registered for {seat}, from Minnesota’s own campaign-finance filings.` — the register's kind and seat; for a filer with no seat, `…for a Minnesota {kind}, from the state’s own campaign-finance filings.`; never the name (§26) and never a figure |
| Money section pages          | `{Page name} — Minnesota campaign money \| Alethical`, or the page's own subject with the state in it (`Money in politics in Minnesota`, `Outside spending in Minnesota campaigns`, `Money by race: Minnesota candidates by office and district`) | Each page's existing sentence                                                                                                                                                                                                                                                              |
| Lobbying record              | `{Name} — Minnesota lobbying principal \| Alethical` / `{Name} — Minnesota lobbyist \| Alethical`                                                                                                                                                 | What the page shows and where the records come from, per kind, without the name (`apps/frontend/src/lib/lobbyingMetadata.ts`)                                                                                                                                                              |

Two changes from what ships today, both from the outside review:

- **The year moves into the bill title.** Bill numbers repeat across sessions, so `HF 719` alone is
  ambiguous forever. The year is already in the record ID (`94-2025-HF719`).
- **Party comes out of the legislator title, and does not go into the description either.**
  District and chamber identify a person just as well, never go stale mid-term, and keep the title
  free of a partisan label that a search result shows out of context. **Party never "moves into the description" either; the table directly above, where no
  description carries a party, is the normative artifact.** A description says what a reader will _find on the page_, and party is an attribute of the person,
  not a section of the profile. Mixing the two makes the sentence longer and less true to its job.
  Party stays plainly visible on the page itself.

### One live wording bug this found

The legislator description promises **"committee assignments, chief-authored bills, and recent
votes."** The profile page shows Biography, Committees, Chief-Authored Bills, Contact, Legislative
Service, and Leadership. Votes appear **only** inside the deliberately-unfinished "On the roadmap"
preview area.

That breaks `.claude/rules/grounded-answers.md` rule 6, which requires copy to claim only what the
page delivers. The outside review agreed this is a real shipped defect, not a nitpick: preview and
search text are product promises. The table above drops "recent votes." **This one-line fix should
ship regardless of what else is approved.**

---

## 4. Personalized, not generic — settled

Every legislator page carries that person's name, chamber, and district.

- **A generic phrase on 200 pages is worse than no phrase.** Search engines fold near-identical
  pages together and show one, or none.
- **A person searching searches for a name.** Someone types "Aisha Gomez district," not "Minnesota
  legislator profile." A title without the name cannot answer that.

This does not conflict with "we are not competing for attention" (`docs/philosophy.md` principle
10). Naming the page's actual subject is accuracy. What that principle forbids is keyword stuffing,
invented urgency, and titles written to be clicked rather than to be true, and rules 3–6 above
forbid all three.

---

## 5. The preview picture — one neutral card, and portraits are blocked

**Recommendation: replace the current logo with one purpose-made 1200×630 card, and do not generate
per-page images.** About half a day of work.

**Shipped 11 Aug 2026.** The one card uses the ink background and green twin-peak mark, then says
“Minnesota’s legislative record in plain language” and “With links to official sources.” It carries
no portrait, party colour, call to action, gradient, or attention-seeking decoration. The same
wording is now the image’s Open Graph and X alternative text.

The recipe lives in `apps/frontend/scripts/generate-brand-assets.mjs`. It uses a pinned SVG-to-PNG
renderer plus committed Libre Franklin and Space Grotesk font files whose open-font licences sit
beside them. `apps/frontend/scripts/check-brand-assets.mjs` rebuilds the picture and compares every
pixel, then also checks that the useful light text is present. A hand-edited image cannot drift in.

Per-page cards are not blocked by cost. Rendering all 10,671 once, cached, would cost well under $1
in server time. They are blocked by rights, and this is verified from the primary source rather
than assumed. The Minnesota House's photo policy (`house.mn.gov/hinfo/photo_use.htm`, updated
23 Oct 2024) states that the House **retains copyright in perpetuity**, that permission **must be
obtained in advance**, that a required credit line must accompany use, and that an image **"may not
be digitally altered in any way, including cropping."** Composing a portrait into a share card is
exactly that alteration. Storing a photo's address (`photo_url`) is not permission to place the
photo inside something new.

If per-page cards are ever built, build them **without portraits** — name, chamber, district, and
an "as of" date as text — and never with party colours, which a search result or feed would read as
the product taking a side.

### The same policy already touches what we ship today, which makes this worth asking about now

**The display case is not "a much weaker claim than compositing one", and it matters more than
the share-card question it sits beside.**

We do not display these portraits unaltered, and this was measured rather than assumed. Source
portraits are **160 × 206**. Our boxes are a different shape, and `cover` fills the box and clips
the overflow:

| Surface                                               | Box       | Cut off the bottom |
| ----------------------------------------------------- | --------- | ------------------ |
| Search result card (`LegislatorResultCard.tsx`)       | 64 × 74   | ~10%               |
| Legislator profile (`LegislatorProfileWebScreen.tsx`) | 128 × 146 | ~11%               |

The same treatment is on `LegislatorProfileMobileScreen.tsx` and `RepresentativeCard.tsx`, so all
four portrait surfaces clip. Rounded corners mask the corners on top of that.

**Both chambers forbid exactly this, in the same words.** The Senate policy
(`assets.senate.mn/info/Senate Photo Use Policy.pdf`) matches the House's: copyright retained in
perpetuity, a required credit line we do not show, and an image "may not be digitally altered in any
way, including cropping." The Senate omits the House's advance-permission sentence.

**The limit on that, which matters.** The Library states its photos come from the Legislative
Manuals _and_ from legislative staff photographers, so a given file may not be one either chamber
controls. Since both chambers say the same thing about cropping, the practical answer is unchanged;
ownership still decides the credit wording and whether permission is needed.

**The fix is smaller than "stop showing portraits."** Match each box to the source's 160:206 shape
(64 × 82 and 128 × 165), and `cover` clips nothing because there is no overflow. Switching to
`contain` instead would letterbox every portrait and look worse for no additional compliance. Add
the credit line both chambers require. Neither change waits on an answer from anyone.

Then send **three separate requests on the same day** — Library, House, Senate — rather than one
combined email that invites a partial answer. Tracked in
[#1334](https://github.com/alethical-org/alethical/issues/1334), which carries the full arithmetic.

---

## 6. Machine-readable description (structured data) — less than the first draft proposed

The first draft proposed describing each legislator as a `Person`. **The outside review argued that
out, and the argument holds**: Google lists no search feature that consumes a standalone `Person`
block, so it is tidy labelling with no demonstrated return. The related `ProfilePage` type is worse
than useless here — it requires the person to be affiliated with the site, and Minnesota legislators
are the subjects of our reporting, not our authors.

**Add only what a search engine actually does something with:**

- `WebSite` on home and the same `Organization` identity on home and About,
  `https://www.alethical.com/#organization`. The organization uses only the existing
  visible founders, contact route, logo and approved social accounts. The website,
  event organizer and article publisher refer to that identity.
- Indexed published pieces carry `Article`, their visible title, canonical address,
  original publication date and Alethical publisher identity. An explicit
  Alethical `authorLine` uses that same identity: grounded-answers rule 13.8
  intentionally omits a byline for our own pieces because the site is the author.
  An empty author field stays absent. No `dateModified` is
  inferred from `checkedOn`, data coverage or a schema change. Held/private pages
  emit no structured data. These fields promise neither indexing nor rich results.
- `BreadcrumbList` on detail pages, but **only where the page really shows that path**. It is
  eligible for a visible feature in results. **Measured against the shipped page, ours does not
  qualify, so this comes back out — see the ruling in §12.**

**Skip for now:** `Person`, `ProfilePage`, and `Legislation` for bills. The `Legislation` type
exists and genuinely fits, but Google does not list it as supported, so it buys nothing today.

---

## 7. robots.txt and sitemap.xml

**`robots.txt`** should exist to point at the sitemap and to make a deliberate choice about AI
crawlers.

**These are two different kinds of robot, and only one of them affects whether we get found.**
Confirmed from each vendor's own documentation:

| Robot                                            | What it does                                                                            | Does allowing it help us appear in AI answers?                                                        |
| ------------------------------------------------ | --------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| `OAI-SearchBot`                                  | Surfaces sites in ChatGPT's search                                                      | **Yes.** OpenAI states that blocking it stops the site appearing in ChatGPT search answers.           |
| `Claude-SearchBot`                               | Improves Claude's search results                                                        | **Yes.**                                                                                              |
| `PerplexityBot`                                  | Powers Perplexity's answers                                                             | **Yes.**                                                                                              |
| `ChatGPT-User`, `Claude-User`, `Perplexity-User` | Fetches a page when a person asks a question about it                                   | **Yes**, for that live lookup.                                                                        |
| `Google-Extended`                                | Two things at once: training future Gemini models **and** grounding live Gemini answers | **Yes, for the grounding half.** Google states it has no effect on ordinary Google Search either way. |
| `GPTBot`                                         | Collects text to train future OpenAI models                                             | **No.** OpenAI states it has "no direct impact on search appearance."                                 |
| `ClaudeBot`                                      | Collects text to train future Anthropic models                                          | **No.** Anthropic describes it as the training crawler only.                                          |

**Allow the search and user-question robots, and allow `Google-Extended`.** The first group is the
decision that affects being found. `Google-Extended` joins them because Google bundles training and
live grounding under one switch, so blocking it to avoid training would also stop our pages
supporting live Gemini answers, which is a real loss of reach for no gain.

**Recommendation on the training-only robots (`GPTBot`, `ClaudeBot`): block them for now.** This
reverses an earlier lean in this doc, which argued that allowing them fits a legibility mission.
The reversal rests on three things:

- **There is no search benefit to trade away.** Confirmed above. The only upside is that a future
  model might remember our wording without looking us up — weak, delayed, unmeasurable, and carrying
  no promise of a citation or a link back.
- **What they take is our writing, not the public record.** The underlying facts are public and free
  for anyone to use. Our plain-language summaries are original expression, and that is the part a
  training crawler collects.
- **Blocking is the reversible direction.** Allowing later costs nothing; text already absorbed into
  a trained model cannot be recalled.

The honest counter, stated plainly: allowing would fit the mission of making this record legible
wherever people ask, and a model that has read us may serve Minnesotans better. No provider promises
that outcome, which is why it loses to the reversibility argument rather than to the principle.

The discoverability build extends the exclusions to `CCBot`, `Bytespider`,
`Applebot-Extended` and `meta-externalagent`. This is a reversible collection
preference, not a claim that all 4 are used only for training or that exclusion
has no effect on every provider's answers. Search/user-request agents and
`Google-Extended` stay allowed. No optional Content-Signal declaration is added.

The pages sitemap uses the recorded significant update date for events. The
October 22 event update corrects the stale future invitation in its description;
the event and replay publication dates remain separate. Articles have known later
edits but no reliable latest-change field, so they keep no `lastmod`. Original
publication alone cannot stand for the latest change. `checkedOn`, filing dates
and build time never become page-change dates. Money records keep no `lastmod`,
as §22 requires. A later article change needs its own recorded significant-change
date before `lastmod` can be asserted.

**Do not block the answer pages in `robots.txt`.**
A crawler that is blocked from fetching a page cannot read the "do not index" instruction inside
it, so blocking actively prevents the exclusion from working. Answer pages are instead left
crawlable, served `X-Robots-Tag: noindex` in the first response, and simply left out of the sitemap.

**[#823](https://github.com/alethical-org/alethical/issues/823)'s acceptance criteria are right on
this point and are what shipped.** They ask for the answer route to be "excluded from sitemaps and
internal crawl discovery where practical"; never read them as asking to block answer pages in
`robots.txt`. Their one error is a file path: they name `apps/frontend/vercel.json`, which Vercel
never reads. The live config is the **root**
`vercel.json`; removing the dead duplicate is
[#1343](https://github.com/alethical-org/alethical/issues/1343).

**`sitemap.xml`** should list every bill, every legislator, the home page, and the list pages. Not a
popular subset: an obscure bill is exactly the kind of question this product exists to answer.
Generated on request and cached, so a newly ingested bill appears without waiting for a deploy.
Split into one file per page type under an index, each entry carrying the **record's real last-changed
date** — not the time the sitemap was generated, which tells a search engine nothing. Leave out
`priority` and `changefreq`; they are ignored.

**At release 1, filtered list addresses pointed back at the plain list.** The bill list accepts ten
filter values (`q`, `topic`, `scope`, `chamber`, `status`, `session`, `issue`, `omnibus`, `sort`,
`page`), which combine into effectively unlimited near-identical addresses. §18 replaces that rule:
filtered pages now carry `noindex` and no canonical address, so they do not send two competing
indexing signals.

---

## 8. The options, and the recommendation

A single-file site cannot vary its title per address without changing how pages are served.

### A. Add Google and Bing to the existing list of names — rejected

One line of config. **The first draft rejected this as cloaking; that was overstated.** Google
permits serving robots a separately-rendered page when both get materially the same content. It
still loses, for two plainer reasons: the page our robots receive has almost no content in it, which
fails that equality test outright, and a hand-maintained list of robot names silently fails for
every crawler nobody remembered to add.

### B. Put the right tags into the same page everyone gets — recommended, release 1

A small program runs at the edge for public addresses, takes the same `index.html` the site already
serves, and writes the correct title, description, real page address, and machine-readable block
into its head before sending it. The body is untouched, so the app loads and behaves as it does now,
and robots and people receive identical HTML.

- Reuses the wording rules already written and tested in `apps/frontend/src/lib/share.ts`.
- Replaces the name-matching rules in `vercel.json` and the near-empty page in
  `api/social-preview.ts`. One path serves everyone.
- Near-zero running cost: pages are already cached at the edge (`x-vercel-cache: HIT`), so the
  program runs on a cache miss, not every visit.
- **Effort: small-to-medium.** Days.

Four things must land inside this release or it is worse than nothing:

- **Fix the title formatter** in `RootNavigator.tsx` so the app does not overwrite the correct
  title a second after the page arrives.
- **Return a real 404** for a bill or legislator that does not exist. The catch-all currently
  answers 200 to any address under `/bills/`, which at this scale means unlimited blank pages that
  look successful.
- **Return 503, not 404,** when the data service is briefly unavailable, so a hiccup does not tell
  search engines our pages are gone.
- **Escape every stored title and summary** before putting it in a tag. 10,471 AI-written strings
  are 10,471 chances to break the page.

### C. Put a short factual summary into that page too — recommended, release 2

**This is the correction that most changes the plan.** The first draft treated release 1 as "nearly
all of the SEO win." It is not. Google frequently ignores a supplied description and builds the
result text from what is visible on the page, and it weighs headings and body text when choosing a
title. A page whose body is empty on arrival has none of that to offer, gives non-rendering readers
nothing at all, and makes a JavaScript failure indistinguishable from a blank page.

So release 2 puts a small, honest snapshot into the body of the same response: the page heading, the
plain-language summary, a few key facts, the official source link, and ordinary links onward. The
app still takes over and becomes interactive exactly as now.

This is deliberately _not_ the full architectural fork in
[#502](https://github.com/alethical-org/alethical/issues/502) (rebuilding navigation, or splitting
the public site into its own codebase). It is a much smaller step that #502 does not block, and its
side benefit is that a visitor sees real content before the app finishes loading.

### D. Pre-build a file per page — rejected

Generate 10,671 files at build time. The build would fetch the whole corpus every deploy, and titles
would freeze until the next one — a bill's status changes and the page keeps saying the old thing,
which breaks the freshness requirement in `.claude/rules/grounded-answers.md` rule 7.

---

## 9. What this deliberately does not do

- **No keyword-tuned titles.** A title that would rank better by naming things the page does not
  contain is out (`docs/philosophy.md` principle 10).
- **No invented facts in a description.** No count, total, or status the page cannot back.
- **No indexing only the popular records.** Obscure bills stay in the sitemap.
- **No content written for robots that a person would not see.**

---

## 10. Acceptance criteria, if approved

**Release 1 — correct tags for everyone**

- [ ] Every public address returns its own title, description, canonical address, and preview tags
      in the **first** server response, verified with `curl` and no user-agent trickery —
      _Net: the right words arrive before any of our code runs._
- [ ] Robots and people receive identical HTML for the same address — _Net: nothing different to
      detect, so the equality question never arises._
- [ ] The browser tab title after the app loads matches the one the server sent — _Net: the correct
      title is not overwritten a second later._
- [ ] A non-existent bill or legislator returns 404; a data outage returns 503 — _Net: we stop
      producing unlimited blank pages that look fine._
- [ ] Every stored title and summary is escaped before being placed in a tag — _Net: one odd
      character in an AI summary cannot break the page._
- [ ] The legislator description no longer claims "recent votes" — _Net: we stop promising a
      section the page does not have._
- [ ] `robots.txt` and `sitemap.xml` return real content; every bill and legislator is listed with
      its real last-changed date; answer pages are left out but **not** blocked — _Net: a full map,
      minus the pages we want unlisted, without breaking the instruction that unlists them._
- [ ] Filtered list addresses declare the unfiltered list as their real address — _Net: thousands
      of near-identical addresses collapse into one._
- [ ] One shared set of wording rules feeds the tab title, the first-response tags, and the share
      preview — _Net: one place to fix wording, so the three cannot drift apart._
- [ ] Confirmed with Google Search Console's URL inspection, not by reading config — _Net: checked
      the way a search engine actually sees it._

**Release 2 — real text in the first response**

- [ ] Bill and legislator pages carry a heading, the plain-language summary, key facts, and the
      official source link in the first response — _Net: there is something to read before the app
      loads, and something for a search result to quote._
- [ ] That text matches what the app then displays — _Net: no separate robot-only version to keep
      honest._
- [ ] Navigation between public pages uses ordinary links — _Net: a search engine can walk the site
      instead of relying on the sitemap alone._

---

## 11. Decisions requiring approval

1. **Approve the two-release shape** (correct tags now, real text next), or approve release 1 only.
   Release 1 alone is a real improvement but leaves search engines writing our result text from a
   blank page.
2. **AI training crawlers** — `GPTBot` and `ClaudeBot`. Recommended: **block for now**, because
   there is no search benefit to give up and blocking is the reversible direction. Search robots,
   user-question robots, and `Google-Extended` get allowed regardless.
3. **The portrait work in §5**, now split in two. The box-shape fix and the credit line are cheap,
   depend on nobody, and should just be done. The 3 permission requests require an authorized sender
   before delivery. Both tracked in
   [#1334](https://github.com/alethical-org/alethical/issues/1334).

---

## 12. What release 1 actually shipped, and what it had to decide

Approved on 11 Aug 2026 and built the same day. This section is the record of what is live;
§1–§11 stay as written, as the record of why.

### The serving path

`api/page.ts` reads the built `index.html` bundled inside its function, replaces the block between
`<!--alethical:page-head-->` and `<!--/alethical:page-head-->` with that address's own tags, and
returns the page with the app body untouched. `vercel.json` sends every public path to it
**that matches one of its rewrites** — a path that misses them all falls through to the catch-all and
gets the home page instead, which is §15's subject. The user-agent-matched rewrites and
`api/social-preview.ts` are deleted; one path serves everyone.

All page wording is generated by `apps/frontend/src/lib/share.ts`, which the tab title, the
first-response tags and the share sheet all read.

### Three things this proposal did not settle, and how the build settled them

**1. `/` cannot be rewritten, so the home page's tags ship inside the template.** Vercel applies
`rewrites` _after_ the filesystem check, and `/` matches the built `index.html`, so a rewrite for it
would never fire. Nothing in §8 anticipated this. The fix turned out to be better than the plan:
the home page's tags are entirely static, so they live in `apps/frontend/public/index.html` inside
the same markers, and a frontend test asserts that block equals `renderPageHead(homePageMetadata())`.
Two benefits fall out — the home page stays a pure static hit with no function on its path, and a
bug in the function can never take the home page down.

**2. §3's party rule contradicts §3's own table, and the table won.** The bullet says party "moves
out of the legislator title and into the description." The table's description has no party in it.
The table is the normative artifact ("Rules that generate every page, not examples"), the
description is already ~140 characters before adding a party name, and party is plainly visible on
the profile itself. So the shipped description is the table's sentence verbatim and carries no party.
If the bullet was meant literally, it is a one-line change to `buildLegislatorShareContent`.

**Ruled: the build was right, no change.** The table is normative and the bullet was sloppy; §3's
bullet is now corrected to match. A description says what a reader will find _on the page_, and
party is an attribute of the person rather than a section of it.

**Current return-link requirement.** The historical review below describes the earlier
“Go back” implementation. [Contextual page-return links](../design/design-principles.md#contextual-page-return-links)
now require **Back to <destination name>** with matching words, address and activation.
The no-breadcrumb ruling remains: naming a contextual return does not establish a fixed
hierarchy or authorize adding breadcrumb markup.

**3. The breadcrumb is two levels, and the visible path it claims is a link, not a labelled trail.**
§6 says `BreadcrumbList` belongs on detail pages "only where the page really shows that path". What a
detail page shows is a link back to its list, labelled "Go back" rather than "Bills". The shipped
markup claims two levels — the list, then this page — which is the path the link really goes down,
but a reader does not see the parent _named_. If that ever reads as a stretch, the honest fix is to
label the link with its destination, not to delete the markup.

**Ruled: remove the markup, and do not relabel the link to justify keeping it.** The build was right
to flag this, and a detail it surfaced settles it. `GoBackLink` is not a parent link at all: on the
legislator profile it calls `navigation.goBack()` when there is history and only falls through to
the list otherwise. So where it leads depends on how the reader arrived — often the search results
they came from, not the list. A `BreadcrumbList` asserts a _fixed_ place in a hierarchy, and this
control does not have one.

Relabelling it to "Bills" was the other option and it loses twice over: it would change shipped
copy on every bill and legislator page to justify a minor search feature, and it would make the
label wrong in the common case where the button genuinely goes back. Letting a small ranking
nicety drive visible copy is the same trade §10 already rejects. If a real breadcrumb trail is ever
designed, the markup comes back with it.

**Removed in code on 11 Aug 2026**, from `pageJsonLd` and the `PageMetadata.breadcrumb` field it
read (`apps/frontend/src/lib/share.ts`). `WebSite` and `Organization` stay on the home page, and a
bill or legislator page now carries no machine-readable block at all.

**The web behaviour makes the ruling stronger than the native one it was argued from.** The
paragraph above cites `navigation.goBack()`, which is the _native_ path. On the web — the only
target that ships, and the only one a search engine sees — the control is a real anchor whose
address is the list, and it intercepts the click only when this tab already has an in-app history
entry (`backLinkProps` and `hasInAppBackEntry`, `apps/frontend/src/navigation/links.ts`). So a
reader arriving from a search result, who is exactly the reader a breadcrumb feature would be shown
to, follows it to the list; a reader who came from the list goes back where they were. One control,
labelled "Go back", with two destinations decided by history. There is no fixed hierarchy to assert.

### Two defects the build found and fixed on the way

- **A bill with no plain-language short title was titled by its statutory title.** Every caller
  passed `shortTitle ?? bill.title`, and `bill.title` is the 400-character run-on of legal
  cross-references that `.claude/rules/grounded-answers.md` rule 10 exists to keep off the page. It
  would have gone straight into `<title>` for every un-enriched bill. Such a bill is now named by its
  number and year alone, and the fallback is gone from every caller.
- **Postgres returned the sitemap's dates in the session timezone, not UTC.** Reading `.date()` off a
  midnight-UTC timestamp reported the previous day. Normalised before the date is read.

### What shipped after release 1

- **Unknown-address 404s shipped in release 3.** `/foo`, `/BILLS/…`, and `/Home` now answer 404
  with a useful missing-page screen. The route table also keeps the retired addresses working. §16
  records the choice and proof ([#1341](https://github.com/alethical-org/alethical/issues/1341)).
- **The preview picture became the one neutral card in §5.** It carries text and brand only, with
  no portrait or party colour ([#1340](https://github.com/alethical-org/alethical/issues/1340)).
- **Release 2 — real text in the first response** — shipped; see §13.

---

## 13. What release 2 actually shipped, and what it had to decide

Built 11 Aug 2026 against §8C. §1–§11 stay as written, as the record of why.

### What arrives

`apps/frontend/src/lib/pageSnapshot.ts` builds a short factual snapshot for a **bill** (plain-language
title, bill code and session, key points or summary, where it stands, chief author, cited-section
labels with exact current-version links when the passage is known, and links to the bill on
revisor.mn.gov, to that author's profile, and to the bill list) and for a **legislator** (name, chamber
and district, party, committees, stored biography and legislative service when present, capitol
office and phone, and links to their official chamber profile and to the member list). `api/page.ts`
drops it between the markers inside `<div id="root">`.

At release 2, lists, `/ask` and static pages got no snapshot. A list is a list of _other_ records, so
that release did not invent a summary of a result set that changes per reader. §18 later replaces the
list boundary for unfiltered public directory pages only: it serves the exact records and page links,
not a generated summary. Find My Legislator also receives its fixed instructions. Filtered lists,
`/ask`, and private account views still get none. Later sections extend public
static pages; §29 covers candidate instructions, saved public profiles and legal text.

### Two things §8C did not settle, and how the build settled them

**1. Where the snapshot goes, and how the app takes over.** It goes **inside** `<div id="root">`, the
app's own mount point. React empties that element on its first render, so the snapshot leaving and the
app appearing are the same commit — no second script, no timer, no class to toggle, and no window
where a reader could see both. Measured in a real browser against the live program bundle, with a
`MutationObserver` on `#root`: **one** change, at 60 ms, from the snapshot to the app's single root
view, and no recorded state holding both. The alternative considered was a sibling element hidden by a
script once the app renders; it needs code to run at exactly the right moment, and it fails open — if
that code does not run, the page shows the snapshot _and_ the app.

Putting it inside the mount point has a second consequence worth stating plainly: **if the program
fails to load, the snapshot stays**. That is the §8C requirement that a JavaScript failure stop being
indistinguishable from a blank page.

**2. How "the served text matches what the app draws" is proved.** By rendering the app. The Summary
tab and the bill header are ordinary components that render without a browser, so
`apps/frontend/src/lib/__tests__/pageSnapshot.test.tsx` feeds one real production payload through the
app's own mapper into `<BillHeader>` and `<SummaryTab>`, feeds the same payload through the snapshot
builder, and asserts every served line is a **whole text the components drew** — equality, not
containment, so a shortened or re-punctuated line fails. Seven deliberate mutations were run against
it; every one failed the test, including three that a containment check had let through (a truncated
summary, a trimmed bullet, and a count of the layout's own).

The legislator profile screen cannot be rendered that way (it needs navigation, auth and query
providers), so its guarantee is structural: the name, district, and legislative-service wording come
from shared helpers (`legislatorDisplayName`, `legislatorDistrictLine`, and
`legislativeServiceFromHistory` in `apps/frontend/src/lib/legislatorProfile.ts`), both profile screens
and the snapshot use those helpers, and tests fail if either screen grows its own name formatter
again. The stored biography passes through unchanged. Before this, name and district formatting
existed **three** times — in each screen and again in `api/page.ts` — and legislative-service wording
existed separately in the API mapper.

### One thing the build found

`statusLabel` and its `status_key` → label map lived in `apps/frontend/src/data/api.ts`, which the
serving function cannot load. Rather than copy the map (the drift this whole release is written
against), both moved to `apps/frontend/src/lib/billDetail.ts` beside `stageLabel`, and `data/api.ts`
imports them from there.

### One risk this created, and how it is held down

`api/page.ts` returns 503 when the bundled shell it reads has lost its head markers, because a nameless
page is worse than a brief outage. The body text does **not** get that treatment: it improves a page
that already works, so if its slot in the shell ever goes missing the page is served exactly as
release 1 served it — correct tags, empty body — rather than failing every bill and legislator
address at once.
The alarm for that case is a test on the shipped `apps/frontend/public/index.html`, which runs on
every pull request.

### What release 2 deliberately does not do

- **No snapshot on a list page in release 2.** §18 later replaces this boundary for unfiltered public
  directories after the internal-link measurement showed that the sitemap was their only useful path.
- **No second look at the styling.** The snapshot uses the site's font and a plain column; it is on
  screen for well under a second for anyone whose program loads.
- **Not [#502](https://github.com/alethical-org/alethical/issues/502).** Navigation is untouched and
  the public site is not split out. #502 is neither started nor blocked by this.

---

## 14. The search-result icon — settled

**Net:** The small logo beside an Alethical search result was being redrawn by Google in a way that
sliced the corners off our mark. The favicon now ships an opaque brand-ink background with the mark
inset, which is the only framing Google preserves. This reverses the transparent background chosen in
[#371](https://github.com/alethical-org/alethical/pull/371); that PR's reasoning was sound for browser
tabs and had not been measured against search results.

### What Google actually does to a favicon, measured

Google's own guidance
([Favicon in Search](https://developers.google.com/search/docs/appearance/favicon-in-search)) states
only that the icon must be square and at least 8×8, and recommends larger than 48×48. It says nothing
about resizing, cropping, transparency, or the shape the icon is displayed in. Those were measured
directly on Aug 11 2026 by comparing what a site serves against what Google stores for it
(`https://t1.gstatic.com/faviconV2?...&url=<site>&size=<n>`, the endpoint the results page reads):

- **Google trims the transparent margin away and rescales the artwork to fill the square, preserving
  aspect ratio.** Our own icon was the proof. We served a mark occupying 78% of its canvas, with ~10%
  transparent padding on every side; Google stored it at 48×48 with the mark filling the full height.
  `docker.com` confirms the rule rather than contradicting it: its source is a wide mark with zero
  horizontal padding and ~9%/11% top/bottom padding, and Google's copy reproduces that padding almost
  exactly — because an aspect-preserving fit of a wide mark _recreates_ vertical padding. `nodejs.org`
  looks untouched for the same reason: its artwork already fills the full height.
  **So padding inside a transparent favicon cannot be relied on. It is discarded.**
- **An opaque favicon's framing is preserved exactly.** The trim operates on the transparent bounding
  box, which for an opaque image is the entire canvas, so there is nothing to remove. Measured on
  three sites that inset their mark inside an opaque square and get that inset back unchanged:
  `openai.com` (15.6% per side), `anthropic.com` (16%), `mozilla.org` (17%).
- **The results page then draws the icon inside a circle.** With a transparent icon the container's
  own fill shows through, which is the white disc visible in a dark-mode result.

Put together, those three explain the reported bug: our padding was discarded, the mark was scaled to
the full square, and the circular crop then cut through the mark's two widest points — its bottom
corners — leaving it looking low and off-center.

### The decision

`apps/frontend/scripts/generate-brand-assets.mjs` now generates `assets/favicon.png` with
`background: BRAND_INK` and `scale: 0.65`, replacing `background: null` and `scale: 0.78`.

- **Opaque, because nothing else survives the pipeline.** There is no transparent framing that works:
  any padding is removed, so the mark always ends up edge-to-edge and always meets the circle.
- **Brand ink, because every other icon we ship already uses it.** `assets/icon.png`,
  `public/icon-192.png`, `public/icon-512.png`, and `public/apple-touch-icon.png` are all a `#11150f`
  square carrying the green mark. The shared-link card keeps that same ground and mark while adding
  its factual wording. The favicon was the only transparent one. Green on ink is also far more
  legible than green on white, and a light-mode result went nearly invisible with a transparent icon.
- **0.65, because that is the largest mark whose corners clear the circle.** The mark's widest points
  are its bottom corners, at `sqrt(1 + (84/82)²) / 2 = 0.716` of the mark's height from center, so a
  circular crop starts cutting them once the mark passes 0.699 of the canvas. 0.65 keeps a ~6.8%
  margin and lands at a 16.6% inset per side — the same band as the three opaque sites above.
- **What #371 gave up.** A transparent icon blends into a light or dark browser tab strip; an opaque
  one is always an ink tile there. That was #371's stated reason and it is a real cost. It loses to a
  broken search result, and it is the majority choice among comparable sites: of six measured,
  `openai.com`, `anthropic.com`, `mozilla.org`, `github.com` and `figma.com` all ship opaque favicons.

### Reconsider only if

Google stops trimming transparent margins, or stops drawing the icon in a circle. Both are observable
with the `faviconV2` endpoint above; neither is documented, so neither should be assumed stable.
The mark's own geometry (`MARK_PATH` in `generate-brand-assets.mjs`) is unchanged by this.

### Not changed, deliberately

Our `favicon.ico` tops out at a 48×48 layer, and Google recommends larger. It is not a defect here:
Google stores 48×48 and the results page displays ~18px, so 48 is already more than a 2× display
needs. Raising it would mean a second declared icon file competing with the one Expo injects, for no
visible gain.

---

## 15. What Google Search Console actually reports, and the one bug it exposed

**Net:** Search health is sound and there is nothing structurally wrong. The sitemap had never been
submitted, and now is. The one real defect found is that a valid address with a trailing slash served
the **home page** instead of the record — fixed here by a one-line redirect.

Measured in Search Console and against production on 11 Aug 2026, after release 2 shipped.

### The account setup

| Question             | Answer                                                                                                                                                 |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Property type        | **Domain** property (`sc-domain:alethical.com`), so it covers `www` and the bare domain together. A URL-prefix property would have missed one of them. |
| Verification         | Verified owner. Property added **1 Aug 2026**, so every number below covers at most 10 days.                                                           |
| Sitemap              | **Was never submitted.** Submitted 11 Aug 2026.                                                                                                        |
| Security issues      | None detected.                                                                                                                                         |
| Manual actions       | None detected.                                                                                                                                         |
| `robots.txt` status  | "All files are valid".                                                                                                                                 |
| Search generative AI | Set to **Include**.                                                                                                                                    |
| Crawl volume         | 6,420 crawl requests in 90 days.                                                                                                                       |

### What Google has indexed, and what it has not

**557 pages indexed, 15 not.** All 557 were crawled between 1 and 7 Aug 2026 — _before_ release 1 —
so they are indexed against the old identical-metadata pages and will improve as Google re-crawls.
`/bills/94-2025-HF719` itself is still **unknown to Google**: never crawled, no referring page. The
live test on it returns "URL is available to Google", so the only thing missing was discovery, which
is what submitting the sitemap addresses.

The 15 exclusions are all classes **release 1 already fixed**, which is why no further work follows
from them:

| Reason                                    | Count | What they actually are                                                                                         | Status                                                                                                             |
| ----------------------------------------- | ----- | -------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| Duplicate without user-selected canonical | 10    | 8 legislator profiles reached by database id (`/legislators/288c5211-…`), one `?tab=text` address, and `/Home` | The id address now declares the slug address as canonical, and `?tab=text` declares the plain bill. Verified live. |
| Page with redirect                        | 4     | The bare domain redirecting to `www`                                                                           | Intended.                                                                                                          |
| Not found (404)                           | 1     | —                                                                                                              | Intended.                                                                                                          |

**Answer pages were indexed before `noindex` shipped.** Two `/ask?q=…` addresses are in the index,
crawled 5 Aug. They now serve `X-Robots-Tag: noindex`, so Google drops them on re-crawl. No removal
request is needed; the mechanism is already correct.

### There is real search demand, and it is exactly our corpus

Over 31 Jul – 9 Aug: **239 impressions, 2 clicks, average position 14.7.** Small, and expected for a
10-day-old property. The queries are the informative part — they are legislator names and bill
contents, not brand searches: _"lucille rehm recall minnesota house 2025"_, _"senator heather
gustafson"_, _"leah hanson mankato"_, _"pete johnson mn"_, _"minimum wage senate bill 1052 newest
text phased minimum wage dates"_. People are already asking Google the questions this product exists
to answer, and landing on pages that until 11 Aug had no title of their own.

### Core Web Vitals cannot be judged yet

Both mobile and desktop report "not enough usage data in the last 90 days". This needs real visitors,
not a fix. The known risk is unchanged and already tracked: a single 1.79 MB JavaScript file plus a
render-blocking Google Fonts stylesheet is what a first visit waits on
([#502](https://github.com/alethical-org/alethical/issues/502)).

### Crawling 10,725 addresses does not need staging

The three sitemap files are 8, 10,517 and 200 addresses, all far under the 50,000-URL and 50 MB
per-file limits (`bills.xml` is 1.0 MB). Splitting by record type is already the staging that
matters. Deliberately withholding addresses would slow discovery rather than protect anything: a
sitemap is a hint about what exists, and Google sets its own crawl rate.

### The bug: a trailing slash served the home page

Every rewrite in `vercel.json` matches **one** path segment (`/bills/:id`). A trailing slash adds an
empty segment, so the address misses its rewrite, falls through to the catch-all, and is served
`/index.html` — the static export, which carries the **home page's** title, description and
`<link rel="canonical" href="https://www.alethical.com/">`. Measured byte-for-byte identical to the
home page:

| Address                                   | Served before       | Did a person reach the record?               |
| ----------------------------------------- | ------------------- | -------------------------------------------- |
| `/bills/94-2025-HF719/`                   | Home page           | Yes — the app strips the slash after loading |
| `/legislators/aisha-gomez/`               | Home page           | Yes — same                                   |
| `/bills/` and `/legislators/`             | Home page           | Yes — same                                   |
| `/BILLS/94-2025-HF719`, `/Bills`, `/Home` | Home page           | **No** — stranded on the home page           |
| `/foo`                                    | Home page, HTTP 200 | No such record                               |

**The fix is `"trailingSlash": false` in the root `vercel.json`.** Vercel then answers any
slash-terminated address with a 308 redirect to the same address without the slash, which reaches the
right rewrite and serves the right page. The site root is unaffected. Verified on this change's
preview deployment before merging, because the behaviour belongs to Vercel's router and no local test
can produce it; `trailingSlashRedirect.test.ts` then holds the setting in place so it cannot be
dropped silently.

Chosen over adding a second rewrite for each slash-terminated form, because a redirect leaves **one**
address per record rather than two that both work.

### What release 3 later fixed

- **Wrong-case and unknown addresses now answer 404.** `/BILLS/94-2025-HF719`, `/Home`, and `/foo`
  use the useful missing-page response described in §16. They do not redirect because changing the
  letters could silently guess at a page the reader did not ask for.
- **Detail pages carry no structured data.** `BreadcrumbList` was deliberately removed in
  [#1357](https://github.com/alethical-org/alethical/pull/1357); §6 already explains why `Person` and
  `Legislation` were dropped. Nothing here changes that.

### A latent title risk that #1355 removed the same day, measured before and after

Worth recording because it was invisible to everything above: the **first response** has always
carried exactly one `<h1>` and one `<h2>` on a record page, correctly. The page **after the app
loads** did not, and that is also what Google sees, because it runs our JavaScript.

Measured on `https://www.alethical.com/bills/94-2025-HF719`, before and after
[#1363](https://github.com/alethical-org/alethical/pull/1363):

|                                | Before                                                                | After                         |
| ------------------------------ | --------------------------------------------------------------------- | ----------------------------- |
| `<h1>` count                   | **52**                                                                | **1** — the bill's own title  |
| First `<h1>` in document order | `Grounded answers on Minnesota law`, **hidden**, the home page's hero | the bill's own title, visible |
| `<h2>` / `<h3>`                | 1 / 0                                                                 | 7 / 44                        |

**Why it was a search risk and not only an accessibility one.** Google's title-link guidance treats
a heading that is boilerplate and repeated across a site as a reason to _replace_ what a page
declares about itself. That heading was identical on every page and sat first. The practical risk
was low — Google discounts hidden text, and since release 1 every page declares a strong unique
`<title>` — but it pointed one way only.

**Resolved rather than reduced:** the hero text is still in every page's markup, but it is a heading
only while Home is the **focused screen** (`useIsFocused()`), not merely while the address is `/` —
these are tabs in one app, so focus is the honest condition. Everywhere else it is a plain
container, which the heading fallback cannot reach. On Home it is the `<h1>`, which is correct.

**A CI test now guards this, but read what it actually guards.**
`apps/frontend/src/lib/__tests__/headingLevels.test.ts` matches **patterns in the source** — every
`header` role carries an explicit level across 20+ files, a bill screen and a profile screen each
declare exactly one `aria-level={1}`, and the hero's level is gated on focus. That catches the
regression that caused this, which was a missing level rather than a wrong one. It does **not** read
a rendered page, so it cannot count the 52 `<h1>`s that made this visible: **a rendered-DOM check in
a real browser is still the only way to see what Google sees**, and the numbers above came from one.
Do that, rather than trusting the suite, before claiming a heading count to anyone outside the repo.

**The list pages were the case to watch**, because they serve no heading at all, so the app's
heading is Google's only one. Verified they do not contradict the served title: `/bills` declares
`Search Minnesota bills` and heads `Search bills`; `/legislators` declares `Minnesota House and
Senate members` and heads `Search legislators`.

### The two pages whose heading disagrees with their title — ruled

[#1363](https://github.com/alethical-org/alethical/pull/1363) checked all six pages that serve no
heading of their own, since on those the app's heading is Google's only one. Four agree with the
served title (`/bills`, `/legislators`, `/find-my-legislator`, `/tracked`). Two do not, and both were
referred here because changing either means changing **visible copy**, not markup.

**`/about` — left as it is, deliberately.** Its only top-level heading is the slogan
`TRUTH, UNCONCEALED`, while it serves `<title>About us | Alethical</title>`. It was put to this
section as the boilerplate-repeated-across-the-site case that Google's title-link guidance describes.
**Measured, it is not that case:**

- The slogan sits in **2 to 4 places in every page's markup** (the footer, the home eyebrow) but is a
  **heading on exactly one page — `/about`.** Not a heading on Home, `/bills` or a legislator profile,
  and never in any served HTML. Repeated _text_ is not a repeated _heading_, and Google's fallback
  keys off the latter.
- `/about` serves a specific, unique, accurate `<title>` plus a real description, so the fallback has
  no reason to fire at all.

So the search argument does not carry, and the remaining argument is a weaker one: the page's heading
does not name the page, which every other page now does, and a reader navigating by headings hears a
slogan where they expect a location. That is real but minor — a screen reader announces the page
title on load, so the reader is not lost — and the fix needs a headline that does not exist on the
page today, which is designed copy and a product call rather than a correction. **Not worth spending
new visible copy on. Left alone as a decision, not an oversight.**

**`/ask` — not a search matter at all, and the referral misread it.** It was flagged as having no
heading and as a thin page worth attention. The second half does not hold: **`/ask` serves
`X-Robots-Tag: noindex` and appears 0 times across all three sitemap files** (§7, and verified again
here). A page we ask Google not to index cannot lose a title to a heading, and cannot be judged as
thin content. There is nothing here for search to win or lose.

What is left is a genuine accessibility gap — zero headings on a real page — which belongs to
[#1355](https://github.com/alethical-org/alethical/issues/1355)'s one-heading-per-page convention
rather than to this section. **The conservative fix is to head it with the words it already serves as
its title, `Ask about Minnesota legislation`**: it invents no copy, claims no capability the title
does not already claim, and cannot contradict the served title. Worth naming the tension rather than
hiding it: `.claude/rules/grounded-answers.md` rule 2 says a surface may only name intents the router
can answer, and this page cannot take a question — its body says to pick a bill and ask from there.
The heading is acceptable because the **title already says exactly this** and the body corrects it
immediately; a heading that invited a question here would not be.

### Reconsider only if

Google reports trailing-slash addresses as duplicates _after_ the redirect ships, which would mean
the redirect is not being followed. Observable in the Page indexing report under "Page with
redirect".

---

## 16. Release 3: one route reader decides whether an address exists

Built 11 Aug 2026 for [#1341](https://github.com/alethical-org/alethical/issues/1341).

### Decision

At release 3, `apps/frontend/src/navigation/webRoutes.ts` was the only list that decided whether an
app address was real, retired but supported, or unknown. The browser used that result to choose a
screen, and `api/page.ts` used the same result to choose an HTTP response. The final rewrite in the
root `vercel.json` sent every non-file app address through that page function. §18 later moved
retired Search, Chat, and Account addresses into host redirects that run before the page function.

This replaces the earlier split in which `vercel.json` knew only current public pages,
`webRoutes.ts` knew retired forwards, and the final catch-all sent everything else to Home. The split
made a typo look like a successful page even though the server already knew how to return 404.

### Result

- `/foo`, `/Home`, and wrong-case record shapes answer **404**, carry `noindex`, have no canonical
  address, and show the normal site frame with links to Home, Bills, and Legislators.
- A missing bill or legislator keeps its record-specific missing state and the same 404 status.
- `/search` still opens Bills with its filters. Old vote addresses still open that bill's Votes tab.
  `/chat`, `/chat/new`, `/chat/sessions/{id}`, and `/account` still open Home.
- Real files, the site root, the sitemap functions, and the app's own program files are checked before
  the final app-address rewrite and keep their existing responses.
- Paths are case-sensitive. A wrong-case address is not corrected because guessing at capital letters
  could turn an honest typo into a different page later.

### Proof held in the repository

`webRoutes.test.ts` pins unknown, wrong-case, real, and retired route results.
`pageEndpoint.test.ts` sends those public addresses through the same entry the host calls and checks
their status, tags, body, and data-service failure behavior. `trailingSlashRedirect.test.ts` pins the
single final page rewrite and proves no route can fall through to `index.html` as Home.

---

## 17. Protected previews read the page shell locally

Built 11 Aug 2026 for [#1359](https://github.com/alethical-org/alethical/issues/1359).

### The failure

The page function used to fetch `index.html` from its own public preview address. Vercel protects
preview addresses with its login gate, and the second request did not carry the reader's login. The
function therefore returned its 503 outage message for every bill, legislator, list, and unknown
address on a preview even though production worked.

### The fix

The root `vercel.json` now includes `apps/frontend/dist/index.html` in the `api/page.ts` function.
The function reads that deployed, read-only file once per warm instance. Vercel's build output maps
the generated file to the same path inside the function, so it contains the final program filename
and other changes made by the web build.

This removes the request through Vercel's login gate and removes a network request from every cold
function instance. Preview protection remains on. The existing automation-bypass secret remains
available for outside test tools, but page serving does not depend on it.

### Alternatives rejected

- **Send the automation-bypass secret on the self-request.** It is smaller code, but it keeps the
  self-request, adds a secret to the serving path, and lets a missing project setting make every
  preview page look down.
- **Forward the reader's preview login cookie.** It still keeps the self-request and works only for
  readers whose first request used that cookie. It does not make the function independent of the
  login gate.
- **Turn preview protection off.** It would make unfinished releases public to fix an internal
  request the site no longer needs.

### Proof

`pageEndpoint.test.ts` supplies the bundled file separately from data-service requests, proves the
function never asks its own deployment for `index.html`, and keeps the real data-outage 503 checks.
`releaseCaching.test.ts` pins the build-file inclusion in the root `vercel.json`. A protected Vercel
preview must serve a real bill title and snapshot before this change merges.

---

## 18. Crawlable public directories

Decided 11 Aug 2026 for [#1396](https://github.com/alethical-org/alethical/issues/1396).

### What the next measurement found

The sitemap was accepted with 10,725 addresses, but Google Search Console's Links report counted only
769 internal links: 474 to Home, 289 to Terms, 2 to Privacy, and 1 each to four record pages. The
first response for `/bills` and `/legislators` had the right title but an empty body, so the sitemap
was doing almost all of the discovery work for the record corpus. A sitemap is a discovery hint; it
does not replace the ordinary links Google asks every important page to have.

The answer is not the full navigation rebuild in
[#502](https://github.com/alethical-org/alethical/issues/502). Detail pages already serve useful
text. The smaller missing piece is a walkable path from Home through both directories to every
record.

### Decision

- The static Home shell carries the exact signed-out heading, introduction, and links to Bills,
  Legislators, and Find My Legislator. `/` never reaches the page function, so Home's body has to live
  in `apps/frontend/public/index.html`; a test compares it byte-for-byte with the shared builder.
- Find My Legislator serves its fixed heading and instructions before the app loads, so the 3rd Home
  link does not lead a non-program reader back to an empty body.
- An unfiltered Bills page serves the same 10-record slice the app requests: whole-legislature scope,
  progress order, and normal links to each bill. An unfiltered Legislators page reads the complete
  current roster, applies the app's name order, and serves the same 12-record slice.
- The page function asks the Bills endpoint for its small directory view: bill id, plain short title,
  status, and special-session identity. It does not fetch card actions, sponsors, statistics, or
  effective dates merely to print 10 links on a first response.
- Page 1 keeps `/bills` or `/legislators` as its canonical address. Page 2 and later use their own
  `?page=N` canonical address and add `Page N` to their titles and descriptions. Previous and Next
  are the only page links a directory prints, and no numbered page link ever returns: `/sitemap.xml`
  names every numbered page of every directory, so a search engine reaches a deep page directly
  rather than walking a chain to it. A requested page beyond the real last page answers 404 with
  `noindex`; after the app starts it stays on the same useful missing-page screen instead of being
  clamped to a real last page or changed into an ordinary empty list.
- Typed searches and filter combinations receive no canonical address, no record snapshot, and a
  `noindex` instruction. They remain useful to a person after the app runs without becoming
  thousands of near-copy search pages. [Google's current pagination guidance](https://developers.google.com/search/docs/specialty/ecommerce/pagination-and-incremental-page-loading)
  recommends `noindex` for unwanted filtered or sorted results. Omitting the canonical tag also
  avoids calling a filtered result set a duplicate of the different plain directory.
- The app and the serving function import the same 10- and 12-record page-size constants. Bill link
  text uses the bill code, its plain short title when one exists, and its session so repeated bill
  codes from special sessions stay distinct; it never puts the statutory cross-reference title into
  the first response. Legislator links use the same name, chamber, and district the cards show.
- Explicit resting Bills settings (`scope=legislature`, `sort=progress`) are normalized before the
  filtered-page decision. They receive the same requested directory page and canonical address as
  the plain URL instead of a blank first response that disagrees with the loaded app.
- The pages sitemap lists every real numbered directory address from totals produced by the same
  bill and legislator list rules. The record sitemap still lists every detail page directly, which is
  the completeness guarantee when progress ordering moves a bill between directory pages mid-crawl.
- A directory data failure answers 503 with `Retry-After`, as detail failures already do. It never
  turns a temporary outage into an empty successful page or a false 404. That includes a 404 from a
  list endpoint, which means its current-session data selection failed, not that Bills or Legislators
  ceased to be public pages.
- Retired `/search` addresses permanently redirect to Bills. Chat and Account addresses temporarily
  redirect Home because those features may return. They still lead somewhere useful without making
  a browser remember a permanent move that later blocks the restored feature.
- Our own writing has moved 4 times, and every old address forwards **permanently**: from
  `/money/reports` to `/reports` on 20 Aug 2026
  ([#1698](https://github.com/alethical-org/alethical/issues/1698)), from `/reports` to `/reading`
  on the morning of 27 Aug 2026, and from `/reading` to `/read` that evening, when the top bar's
  item became the single word Read (§20.6 and
  [`published-writing-decisions.md`](published-writing-decisions.md) §2.1 and §2.13), and from `/read` to `/blog` on 30 Sep 2026
  (the same decision record, §2.15). Permanent,
  because the page genuinely moved and is not coming back to the old address — the opposite of the
  Chat and Account case above. `/money/reports` had been in the pages sitemap since the listing
  shipped, `/reports/the-money-only-goes-one-way` had been visible to search engines since
  25 Aug 2026, and both `/reading` piece addresses were public and indexable the day they existed,
  so a permanent forward is what tells a search engine to carry that standing over rather than treat
  the new address as a new page competing with a live one. **Every forward is direct**: each permanent forward names
  `/blog`, never the address in between, so no reader is ever sent through 2 hops. The sitemap and
  the served canonical address name the `/blog` addresses only, so nothing we publish points at
  a forward. The route table resolves every old address too, which is what keeps them working on a
  host with no forwarding rules — the dev server and a local static export. One narrowing survives
  the repointing: `/reports/:slug` and `/money/reports/:slug` resolve only for a piece carrying the
  research trait, because only research ever answered there, so a guide never answers on an address
  it never had. The cost of choosing permanent, accepted here: a browser may cache a 308 and keep
  forwarding even after the rule is removed, so this is not a cheap decision to reverse. That is the
  right trade for a page that moved for good, and the wrong one for Chat and Account above, which
  may come back.

### What this deliberately does not do

- It does not make filtered result combinations indexable.
- It does not add issue landing pages. Those need a small set chosen from real search demand and
  enough original context to be useful, not a page for every filter value.
- It does not add special AI files or AI-only wording. The same text and links go to people and every
  crawler, and React replaces that text when the full app starts.

---

## 19. Exact bill evidence and fuller legislator facts in the first response

Decided 11 Aug 2026 for [#1405](https://github.com/alethical-org/alethical/issues/1405).

### Decision

- A bill snapshot names the cited sections that its loaded Summary tab shows. When a citation has
  both a section id and a positive whole-number position, the label is a normal link to that exact
  passage in the current bill version (`?tab=text#ft-<section-id>-<position>`). A label with no exact
  position remains plain text, because an id alone can name several sections.
- The same exact link is present on the loaded desktop and phone-width citation control. It can be
  copied, opened in a new tab, and followed without depending on an in-app click handler.
- A legislator snapshot includes the stored biography and the same election-history and term wording
  the loaded profile shows. Missing biography or service data produces no empty heading and no
  substitute prose.
- The bill request already included citation data, and the legislator detail response already
  included biography. The only added field request is the existing legislator service-history
  include. No database, migration, ingestion, or new public endpoint is needed.

### Boundaries

- The fragment identifies evidence inside the current bill page. It is not a new indexable page, and
  it is not promised as a permanent pinpoint after the Legislature publishes a changed bill version.
- Citation excerpts stay out of the first response. The phone-width page shows citation labels, not
  excerpts, and the served text must not claim richer visible content than the loaded page.
- No bill count, contact fact, generated biography, new structured data, canonical-address change,
  or ranking promise is added.

---

## 20. Being found at all: crawling, indexing, and the decisions taken 25 Aug 2026

**Net:** Everything above is about what a page _says_ to a search engine. This section is about
whether a search engine reads it, and whether it decides to list it. They are different problems
with different levers, and the second one is where our real exposure is: a healthy fast server buys
no crawling, and 2 of our own surfaces are working against us today.

**The first of those 2 is not a new defect. It is §18's defect on a new surface.** §18 recorded that
`/bills` and `/legislators` served "the right title but an empty body, so the sitemap was doing almost
all of the discovery work", and fixed it for the directories. The research page did the same thing, with
the guide library about to be built on it. Read §20.4's first bullet as a recurrence with a known
cure rather than a discovery — **the cure shipped the same day, in §21.**

Recorded from the working session that raised it. Every claim marked **measured** was checked
against the live site or Google's own documentation on 25 Aug 2026, not inferred.

### 20.1 The 2 ways a page fails to appear, in Google's own words

- **"Discovered, currently not indexed"** — "The page was found by Google, but not crawled yet.
  Typically, Google wanted to crawl the URL but this was expected to overload the site; therefore
  Google rescheduled the crawl." That reschedule can sit indefinitely.
- **"Crawled, currently not indexed"** — Google fetched the page and chose not to list it. Its own
  wording: "It may or may not be indexed in the future; no need to resubmit this URL for crawling."

So at scale the failure is not only slowness. Some pages never appear, and the second state is a
judgement about the page rather than a queue.

### 20.2 A fast server does not buy crawling

**Measured, from Google's crawl-budget guidance:** "Even if the crawl capacity limit isn't reached,
if crawl demand is low, Google will crawl your site less." Demand is driven by "a site's size,
update frequency, page quality, and relevance, compared to other sites".

Two consequences worth keeping:

- Server capacity is a remedy only when the crawl-stats report actually shows slow responses or
  errors. Otherwise more capacity changes nothing.
- Page quality is a crawl lever, not only a ranking one. A thin page costs us twice.

Google also warns that time spent on duplicate or unwanted addresses means "Google's crawlers might
not explore the rest of your site". We already keep filter combinations out of the sitemap, and
`robots.txt` still allows every address, so this is a thing to measure before blocking anything.

### 20.3 Our own size, measured

| sitemap                     |  addresses |
| --------------------------- | ---------: |
| `/sitemaps/pages.xml`       |      1,076 |
| `/sitemaps/bills.xml`       |     10,517 |
| `/sitemaps/legislators.xml` |        200 |
| total                       | **11,793** |

Measured again on 28 Aug 2026, after §22 added the money section: `pages.xml` 1,115,
`bills.xml` 10,517, `legislators.xml` 200, and a new `committees.xml` of 1,556, so
**13,388** in total. Google's 50,000-per-file limit is still a long way off.

Google's guidance names 2 rough bands: sites over 1,000,000 pages changing weekly, and sites over
10,000 pages changing daily. We are past the second figure on page count alone, and how many bill
pages change daily during a session is not yet measured. So this is a measurement duty, not a
diagnosed problem. **Google's only hard sitemap limit is 50,000 addresses or 50 MB per file**, so
the existing 3-way split has plenty of room; it is a reporting convenience, not a crawl technique.

### 20.4 Two defects this found, both filed

- **Our own writing sent search engines no prose. Fixed the same day — see §21.** Measured:
  the one posted piece, then addressed `/reports/the-money-only-goes-one-way`, returned 8,125 bytes
  carrying the title 3 times and not one
  sentence of the body, while `/bills/94-2025-HF1` returned 11,231 bytes including its real
  database-driven title. Google does run JavaScript, but queues those pages for a later pass and
  recommends serving content from the server. The links out of the page were missing from the first
  response too, so discovery and evaluation were both affected.
  [Issue 1760](https://github.com/alethical-org/alethical/issues/1760).
- **The bill change date ignores anything after the last official action.** `_lastmod` in
  `alethical/api/routers/public.py` returns the first non-null candidate, and bills pass
  `latest_action_at` before `updated_at`, so a corrected title, regenerated summary or repaired link
  never moves the date. Google uses the field only "if it's consistently and verifiably accurate" and
  counts a change to the main content or the links as significant. Trust in the field is site-wide,
  so stale dates on 10,517 pages risk the signal for all 11,793.
  [Issue 1761](https://github.com/alethical-org/alethical/issues/1761).

### 20.5 The discoverability rules for published writing

Settled, and binding on the `/blog` page and every piece that lives on it:

1. **Every piece stays reachable by an ordinary link from a page search engines visit, permanently**,
   not only while it is recent.
2. **No published piece is reachable only behind a "load more" button or endless scrolling.** Google states it generally does not press
   buttons or run actions requiring a person's click, so anything behind one is invisible. Overflow
   means numbered pages with their own addresses and ordinary previous and next links.
   Discussion paging beneath an already reachable piece follows
   [editorial-comments-guide.md](../product-onboarding/editorial-comments-guide.md).
3. **The list must exist before any JavaScript runs**, which is the same requirement §20.4's first
   defect is fixing.
4. **Each piece has to be worth indexing on its own.** Google publishes no word count; what it does
   publish is that a page should carry original information, cover its question completely, and add
   value beyond rewriting another source. A short piece that answers one narrow question fully passes;
   one that mostly points elsewhere is what "crawled, currently not indexed" is for.

### 20.6 Addresses for published writing — flat was decided here, then withdrawn for nested

**Read this before building any address for published writing.** This section decided a flat
address with no folder word on 25 Aug 2026. **That decision is withdrawn**, because both grounds it
rested on were checked the next day and neither survived. **Nested addresses were approved** on
27 Aug 2026, and is recorded below with what each ground lost on.

**The current base word is `/blog`.** The folder-shape decision applies to the
current addresses, independently of the section name. The retired bases are `/reports`,
`/reading` and `/read`; [published-writing-decisions.md §2.15](published-writing-decisions.md#215-the-section-is-blog-and-its-permanent-addresses-start-with-blog)
owns the current name and permanent-forward requirements.

#### What was decided here, and is no longer our position

Every piece at `/read/<name>` regardless of kind, with the kind out of the path and no page
published at a per-kind address.

#### Why it was withdrawn — the 2 grounds, and how each failed

- **The assumption that a folder word creates uneditable reader-visible text was wrong.** Google does learn a breadcrumb
  from the words in an address, and its breadcrumb documentation also says a page's own structured
  markup determines the breadcrumb shown in a result. So a folder word is **controllable**, not
  permanent, and the whole force of this ground was its permanence.
- **The assumption that moved addresses cannot be forwarded was wrong.** `vercel.json`
  already keeps 2 permanent forwards for this very section of the site (`/money/reports` and
  `/money/reports/:slug`, both `"permanent": true`). The decision covered those 2
  specific dead addresses and was never a standing policy against forwarding. With forwards
  available, a moved address is survivable, which removes the cost this ground was pricing.

#### What replaced it — ratified 27 Aug 2026

Nested, with one combined listing:

| address                 | what it is                              |
| ----------------------- | --------------------------------------- |
| `/blog`                 | everything, one combined listing        |
| `/blog/research/<name>` | one piece carrying the research trait   |
| `/blog/guides/<name>`   | one piece carrying only the guide trait |
| `/blog/sets/<name>`     | one set                                 |

The folder words were `reports` and `explainers` when this section was first written; §2.6 of
[`published-writing-decisions.md`](published-writing-decisions.md) settled them as `research` and
`guides` on 27 Aug 2026, and the paragraph below records that.

Reviewed on [issue 1752](https://github.com/alethical-org/alethical/issues/1752) (26 Aug 2026
comments) and ratified 27 Aug 2026. What nested buys: a listing address and the pieces under it agree by construction, and no
word has to be permanently reserved as a name a piece may never take.

#### The folder words, settled 27 Aug 2026

`/blog/research/<name>` and `/blog/guides/<name>`, with sets at `/blog/sets/<name>` and one
combined listing at `/blog`. A piece carrying both traits is addressed under `research`, because
`.claude/rules/grounded-answers.md` rule 13 binds it in full and the address then states which
promises apply to the page.

Flat was proposed a second time on 27 Aug, by an outside review, on the ground that a both-traits
piece should not have to pick a folder. Answered rather than denied, and the reasoning plus the
measured both-traits case is in
[`published-writing-decisions.md`](published-writing-decisions.md) §2.1 and §2.7.

**One measured fact from that review strengthens nested and had been cited for flat.** Google
stopped showing the folder path in mobile search results entirely, in every language and region, in
January 2025, and still shows one on desktop where a page's own breadcrumb markup determines what it
says ([Simplifying the visible URL element on mobile search results](https://developers.google.com/search/blog/2025/01/simplifying-breadcrumbs),
read 27 Aug 2026). Flat's original ground, restated below, was that a folder word becomes
reader-visible text we cannot edit. It is dead twice over.

#### What survives from the original reasoning, unchanged

- **Folder structure is not a ranking signal.** Google's own words: keywords in a URL path "have
  hardly any effect beyond appearing in breadcrumbs".
- **Folder grouping helps how often Google returns to pages it already knows**, at sites orders of
  magnitude larger than ours. It is not a lever on whether a new page is found, and Google's crawl
  guidance nowhere claims a ranking effect.
- **Per-kind click numbers are answerable either way.** Google's reporting can filter by a folder in
  the address, and where there is no folder the same question is answered by a sitemap per kind plus
  a kind field in our own records.

**Every old address is forwarded, direct and permanent, with no intermediate hop.**
`/read`, `/reports`, `/money/reports` and `/reading` forward to `/blog`.
Retired `/read` and `/reading` article, collection, topic and set addresses forward
straight to their `/blog` counterparts. `/reports/:slug` and `/money/reports/:slug`
forward only to the research article at `/blog/research/:slug`. No generated link,
sitemap entry or canonical address targets a retired base. The route table resolves
the same retired addresses on local hosts without the deployment's forwarding rules.
How many people have arrived through any retired address is not measured and is not claimed here.

### 20.7 What is deliberately not settled here

- The `/blog` page's layout, how it grows, and where the home page tells a first-time visitor we
  publish original research. Both are open questions with Design, tracked on
  [issue 1752](https://github.com/alethical-org/alethical/issues/1752).
- Whether published writing carries a change date at all. The general pages sitemap carries none
  today, which is honest and gives Google nothing to schedule on.
- Whether any of §20.1's states are actually happening to us. §15 read Search Console on
  11 Aug 2026 and found 557 pages indexed against 15 excluded, all 15 in classes release 1 had already
  fixed, with the sitemap submitted that same day. What nobody has read since is the **per-sitemap**
  split of indexed against the 2 not-indexed states, which is the only number that shows whether the
  10,517 bill addresses are landing. Until that is read, every remedy above §20.4 is precautionary.

---

## 21. Our own research in the first response

Built 25 Aug 2026 for [#1760](https://github.com/alethical-org/alethical/issues/1760), which is
§20.4's first defect. §20 diagnosed it and holds the before measurement; this section records what
shipped. It also satisfies §20.5 rule 3 — "the list must exist before any JavaScript runs" — for the
`/blog` page, which is the list every posted piece is reachable from today.

**The addresses below are the ones that were live on 25 Aug 2026.** The moves to `/reading` and
then `/read/research/<name>` both shipped 27 Aug 2026 (§20.6, and
[`published-writing-decisions.md`](published-writing-decisions.md) §2.1); the serving path was
already keyed to the resolved route rather than to a path string, so it needed no change, which is
what the last bullet under Decision predicted.

### What arrives now

`curl` against the built handler, 25 Aug 2026, beside §20.4's live before figures:

| address, as it was on 25 Aug 2026                                                        |      before |            after | prose present                                                                                        |
| ---------------------------------------------------------------------------------------- | ----------: | ---------------: | ---------------------------------------------------------------------------------------------------- |
| `/reports/the-money-only-goes-one-way`, now `/blog/research/the-money-only-goes-one-way` | 8,125 bytes | **17,223 bytes** | yes. "Six organizations", "one-way valve", "Optometry", "886 million", "Enbridge Energy" all present |
| `/reports`, now `/blog`                                                                  | 8,402 bytes |  **9,391 bytes** | yes, with an ordinary link to every posted piece                                                     |

### Decision

- A piece's address serves the piece's **whole text**: title, standfirst, the two masthead dates, the
  short version, every section under its own heading, every paragraph, bullet and table in the
  piece's own order, the methodology inset where a section carries one, the dated newer-filings and
  correction banners where the piece carries them, and the "where these numbers come from" block.
  Plus one link, back to the `/blog` page.
- The `/blog` page serves its heading, its introduction, and an ordinary `<a href>` per posted
  piece, carrying that piece's title, publication date and standfirst.
- A table is served as a real `<table>`, matching how the loaded page marks one up, so a figure is
  announced with its column rather than as a loose run of text.
- The research registry (`apps/frontend/src/lib/research.ts`, named `moneyReports.ts` until
  27 Aug 2026) is already on the server, so neither
  address asks the data service for anything. This is the cheapest case in this whole series: no
  query, no new field, no migration.
- **The serving path is keyed to the resolved route, not to a path string**, so §20.6's August `/read`
  move needed no work here: whatever address resolves to the
  listing or to a piece gets the same body. That is also what "the guide surface ships with this from its first piece" means in
  practice — a new piece is a registry entry, not new serving work.

### Why this does not weaken rule 13

[`.claude/rules/grounded-answers.md`](../../.claude/rules/grounded-answers.md) rule 13 holds a
piece's claims out of its **share preview and metadata**, and keeps _listing_ a piece on its own
`indexed` flag. Both are untouched:

- `researchPageMetadata` follows rule 13's search-versus-share boundary and §28.4c.
  Tests keep the piece's findings and amounts out of the served `<head>` while
  preserving the required date wording.
- The `indexed` flag still decides listing on its own, and serving the body never sets it. What
  changed there is rule 13 itself, not this work: since 25 Aug 2026 a posted piece is
  `indexed: true` from the day it posts, and the hold-back stays available for an explicitly named piece
  ([#1767](https://github.com/alethical-org/alethical/pull/1767)). A held piece still carries
  `X-Robots-Tag: noindex`, the noindex tag and no canonical, and stays out of the sitemap. Serving
  the body and permitting the listing are different acts, and only the first one changed here.
- Rule 13 forbids editing a piece's words at all, so the served text is the **stored** text. Nothing
  is summarised, trimmed or re-punctuated for the server.

### How "the served text is the drawn text" is proved here

The research screen needs navigation and cannot be rendered in a test, the same limit the legislator
profile hit in §13. So the guarantee is the stronger one available in this case: every served line
**is** one of the piece's own stored strings, produced by the same helper (`researchRunsText`, named
`reportRunsText` until 27 Aug 2026) the
screen's paragraph renderer uses, and the test asserts set membership rather than containment — a
re-worded or shortened sentence fails. A second test asserts that no figure in the served HTML is
absent from the piece's own data
([`.claude/rules/grounded-answers.md`](../../.claude/rules/grounded-answers.md) rule 11: a number the
layout worked out for itself reads as a filed fact). A drift alarm reads both screen files and fails
if either stops drawing those same fields. Seven deliberate mutations were run against the set;
every one failed, including a table silently dropped and a sentence trimmed to 80 characters.

Checked both ways on the real piece: all **81** text runs in the first response appear in the live
rendered page, and all 5 runs on the listing do.

The listing's fixed wording had existed in **two** places — the screen and `lib/share.ts`'s search
description — so it now lives once, in `lib/research.ts`, and the served, drawn and described
versions cannot drift apart.

### What this deliberately does not do

- **The contents rail is not served.** It is in-page navigation, like the top nav and the Share
  control, and the snapshot has never carried site chrome. A shared `#section` address still works,
  because the loaded page jumps to it.
- **An outward link inside a piece's prose contributes its words, not its address.** The links that
  matter for finding the rest of the research are the ones between pages, and those are real anchors.
  No posted piece carries an inline link today.
- **No address, route or redirect changed in this work.** §20.6's move shipped separately, on
  27 Aug 2026.
- **Nothing about the piece's text, source links or method boxes changed.** Those are separate,
  tracked work; this changed only the rendering path.

---

## 22. The money section in the first response, and a sitemap for 1,603 committees

Built 27 Aug 2026 for [#1812](https://github.com/alethical-org/alethical/issues/1812). **This is
§20.4's first defect on a third surface, with §21's cure applied again** — the same shape, a
different section, and by some distance the largest set of records it has hit.

### What was measured, 27 Aug 2026

`curl` against the live site, before any JavaScript. Both columns are live measurements: the
**before** on 27 Aug 2026 and the **after** on 28 Aug 2026, once this had deployed.

| address                                                   | before                           | after                        |
| --------------------------------------------------------- | -------------------------------- | ---------------------------- |
| `/money`                                                  | 9,005 bytes, **0 anchors**       | 10,356 bytes, 3 anchors      |
| `/money/committees`                                       | 9,117 bytes, **0 anchors**       | 20,232 bytes, **54 anchors** |
| `/money/committees?page=12`                               | did not exist as its own address | 22,008 bytes, 57 anchors     |
| `/money/committees/jane-fonda-climate-pac-41326`          | title only, no body              | 11,704 bytes, 3 anchors      |
| `/money/committees/jane-fonda-climate-pac-41326/payments` | title only, no body              | 10,570 bytes, 2 anchors      |
| `/read` (then addressed `/reading`), for contrast         | 9,816 bytes, 3 anchors           | unchanged                    |
| `/bills/94-2025-HF1`, for contrast                        | 11,799 bytes, 12 anchors         | unchanged                    |

The sitemaps, measured the same day:

| sitemap                    |        before |                                                                     after |
| -------------------------- | ------------: | ------------------------------------------------------------------------: |
| `/sitemaps/pages.xml`      |         1,079 | 1,115 — the 32 numbered register pages and 4 published pieces added since |
| `/sitemaps/committees.xml` | did not exist |                                                                 **1,556** |

**1,556 of 1,603, so 47 registered filers are deliberately absent**: those are the ones whose
page holds neither a filed report nor a year of reported figures, which is the thin-page test
below. Every one of them still has a working page and is still reachable from the register's
own numbered pages. Spot-checked across the new file, addresses 1, 321, 641, 961 and 1,281 all
answer 200 with a served body; `?page=33` answers 200 and `?page=34` answers 404 with
`noindex`; and `?q=dfl` still answers with `X-Robots-Tag: noindex`.

`/sitemaps/pages.xml` carried 1,079 addresses and exactly 2 of them were in the money section:
`/money` and `/money/committees`. **None of the 1,603 individual committee pages was in any
sitemap**, while 10,517 bill pages and 200 legislator pages were in their own and carried a
factual served snapshot each. The register's own list served 0 anchors, so a crawler that reached
the list page found no route to a single committee.

### Which addresses are records, and which are filtered views

A filter combination is not a record, so it gets no canonical address and no place in a
sitemap. Whether it serves a body is a separate question with a separate answer: a body is
what a reader sees before the program arrives, and telling a search engine not to list an
address is not a reason to show its reader nothing. Sorted for this section:

| address                                                                                               | verdict           | what it serves                                                                                                                                                                                                                                                                                                                                             |
| ----------------------------------------------------------------------------------------------------- | ----------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/money`                                                                                              | front door        | a short body: heading, its one sentence, the live register count, the copy date, the gaps, and links into the 2 lanes that lead to an indexable page. The 3rd lane opens the name search, which is `noindex`, so it is left out of the served body and reaches a reader when the app renders                                                               |
| `/money/committees` and `?page=N`                                                                     | record list       | the page's 50 filers as ordinary anchors, plus previous and next links                                                                                                                                                                                                                                                                                     |
| `/money/committees?q=…` or `?kind=…`                                                                  | filtered view     | head only, `noindex`, no canonical — unchanged                                                                                                                                                                                                                                                                                                             |
| `/money/committees/{slug}` and `?year=N`                                                              | **record**        | the committee's own register facts and its money for the year the address asks for, defaulting to the current filing year; canonical on the bare address either way                                                                                                                                                                                        |
| `/money/committees/{slug}/payments`, `?year=N` and `?tab=gave\|spent`                                 | **record**        | the same identity and period for that same year, plus the first 50 named payments in the direction the address asks for; canonical on the bare address in every case                                                                                                                                                                                       |
| `/money/races`                                                                                        | record list       | a compact directory of office, district and court-seat groups, with committee counts and ordinary links to each complete seat                                                                                                                                                                                                                              |
| `/money/races/{seat}` and `?year=N`                                                                   | **record**        | one seat's candidate committees and their own figures for the year the address asks for; canonical on the bare seat address either way (§28.6)                                                                                                                                                                                                             |
| `/money/races?office=…`, `?year=…` and `?q=…`                                                         | filtered view     | the matching directory, plus the all-office data for the selected year used by search; `noindex`, no canonical                                                                                                                                                                                                                                             |
| `/money/races?group=…`                                                                                | retired           | **301** to `/money/races/{seat}`, keeping the year and leaving the office chip and name box behind (§28.6)                                                                                                                                                                                                                                                 |
| `/money/search` and `?q=…`                                                                            | filtered view     | `noindex` with no canonical, and a body carrying the page's own explanation and what these records do not cover — never a result for anything typed ([#1966](https://github.com/alethical-org/alethical/issues/1966))                                                                                                                                      |
| `/money/payments?name=…&role=…`                                                                       | **filtered view** | head only, `noindex`, no canonical — added by [#1780](https://github.com/alethical-org/alethical/issues/1780)                                                                                                                                                                                                                                              |
| `/money/outside-spending`                                                                             | **record**        | indexable, canonical on the bare address, with the whole file's own figures and the words introducing its group-and-committee directory as a body — the whole independent-expenditure file as one subject ([#1945](https://github.com/alethical-org/alethical/issues/1945), body added by [#1966](https://github.com/alethical-org/alethical/issues/1966)) |
| `/money/outside-spending?browse=…`, `?q=…`, `?spender=…`, `?about=…`, `?year=…`, `?sort=…`, `?page=…` | filtered view     | head only, `noindex`, no canonical — a narrowed directory or one group's or one committee's view of the same rows; each usable subject name opens its filed identifier                                                                                                                                                                                     |

### Decisions

- **The register pages by numbered address, and the "Show more" button is gone.** §20.5 rule 2 is
  explicit that Google does not press buttons, so everything behind one is invisible; 1,553 of
  1,603 committee pages were behind that button. `/money/committees?page=N` is now a real address
  in the app as well as in the served text, using the same `Pagination` control and the same
  `directoryPagination` helpers the Bills and Legislators directories already use. A page past the
  last real one answers 404 with `noindex`, as §18 settled for those 2 directories. The retired
  `show` parameter is dropped: a link carrying it lands on page 1, which is where its reader
  started.
- **The served body answers the year the address asks for, and the direction it asks for.** Both are
  resolved by the readers the screens themselves use, `campaignMoneyYear` for the year and
  `paymentsTabFromParam` for the payments direction, so the first thing a reader sees is what they
  asked for and the app's own read replaces it with the same figures rather than different ones.
  Where the year holds no filing the body says "Not reported", and where our records cannot be read
  for it the body says so; neither is ever a 0 (`.claude/rules/grounded-answers.md` rule 12). A
  wrong-parameter body is the worst kind of wrong, because every sentence on it is true of some
  other question ([#2021](https://github.com/alethical-org/alethical/issues/2021) for the year,
  [#2038](https://github.com/alethical-org/alethical/issues/2038) for the direction).
- **A tab that only chooses which part of one record to look at still does not change the body.** On
  a committee's own page the body carries the whole record whichever tab the address names, exactly
  as a bill's body is its Summary. The payments view's tab is the exception because it is not a
  view of one list: money in and money out are 2 different reads answering 2 different questions.
- **The canonical address is the bare one whatever a year or a tab says.** A preferred address for a
  search engine is a reason to set the canonical link, and never a reason to show a reader a year or
  a direction they did not ask for. The 2 committee addresses each keep 1 canonical address, so
  nothing about serving the requested view reaches a search engine.
- **Records read for one year are never handed to the app as another year's.** The payload served
  under §23 answers the exact year it was read for or is not served at all, so a seeded figure and
  a fetched figure cannot come from different years.
- **The canonical address is built from the register's own spelling of the name.** A committee's
  address resolves by its trailing registration number alone, so an old or misspelled name part
  still lands on the page and the app then rewrites the address in place. Before this the served
  canonical pointed at whichever spelling the reader arrived on, which is a duplicate of the real
  page; it is now the same address the app rewrites to, computed by the same `committeeSlug`.
  The title tag gains the committee's real name for the same reason — it read "Committee 41326".
- **A committee is in the sitemap only when its page holds a filed record.** §20.5 rule 4 requires
  each page to be worth indexing on its own, and §20.2 records that a thin page costs us twice: it
  is crawled and then not indexed. "Filed" is the Board's own positive signal — a catalogue row
  carrying an amendment record, since the catalogue lists a report from the moment its period opens
  (design doc §9.6) — or a year of reported figures. A filer with neither keeps its page, says
  plainly what our records hold for it, and stays reachable through the register's numbered pages.
  It is simply not advertised.
- **No committee entry carries `lastmod`.** We hold no date on which one committee's record
  changed; the register has a single fetch date for all 1,603 rows. §20.4's second defect is
  exactly this trap, and Google's trust in the field is site-wide, so a copied date would risk the
  signal for all 11,793 addresses. Absent is honest.
- **The committee list rides on the existing `/api/v1/sitemap` endpoint rather than 17 paged
  public calls.** The register endpoint caps a request at 100 rows, so building the file from it
  would mean 17 round trips per request and would still not know which pages are thin. One extra
  column-only query on the endpoint that already exists for exactly this reason is cheaper and
  carries the filed-record test with it.
- **Rule 12 binds every served figure, and the enforcement is shared code rather than care.**
  Nothing in `pageSnapshot.ts` formats a number of its own: amounts go through `formatMoney`,
  absent ones through `moneyFigure`, and the reported total and the payments we can list are served
  together with the sentence that says they are different figures and are not subtracted. A test
  asserts that every amount in the served HTML is one the payload carries — the same arithmetic
  guard the published pieces get, because a figure the layout worked out for itself reads to a
  reader as a filed fact (rule 11).

### How "the served text is the drawn text" is proved here

The 4 money screens need navigation and cannot be rendered in a test, the same limit §21 and §13
hit. So the guarantee is the same 2-part one, and it was strengthened rather than asserted: 5
pieces of wording and 3 pieces of logic that lived inside the screens moved into the framework-free
libraries the server reads — the landing's heading, its sentence, its 2 lane cards and its
freshness note into `lib/moneyLanding.ts`; the year's display state and the 2 payment-row shapers
into `lib/committeeMoney.ts`. Since the 13 September helper split, the year state
stays there, while the 2 payment-row shapers live in `lib/committeePaymentsPage.ts`;
shared formatting and query keys live in `lib/committeeMoneyShared.ts`. The screens
and first-response builders still import the same definitions, so a served line
and a drawn line are the same characters. A drift alarm reads all 4 screen files and fails if any
of them stops calling those helpers, or grows a literal copy of one.

### Checked against the Board's own file

Filer 41326 (Jane Fonda Climate PAC), against the Campaign Finance Board's published
contributions and expenditures downloads, 27 Aug 2026: 5 named 2026 donations totalling
$2,150.00, with the same 5 names, amounts and dates the served payments page carries; and 3
payments out totalling $2,700.00, all of them transfers to other campaigns, matching the served
"Payments we can list: $2,700.00 · 3 payments". A served figure is a published claim about a named
organisation, so this is checked at the source rather than against our own API.

### The payments filed under one name are a filtered view, ruled 28 Aug 2026

[#1780](https://github.com/alethical-org/alethical/issues/1780) added
`/money/payments?name=…&role=…`, and it sorts into the table above as a **filtered view**:
head only, `noindex`, no canonical, no served body. Two independent reasons, either of
which would settle it:

- **The key is a free-text spelling, so the address space is unbounded and every page in it
  is thin.** A committee page is a record because a committee carries a registration number;
  a payee carries no identifier at all, so there is one address per distinct spelling across
  3 downloads. §20.5 rule 4 requires a page to be worth indexing on its own, and §20.2
  records that a thin page costs us twice — crawled, then not indexed.
- **A page indexed under a name reads as a profile of whoever carries it**, which is the one
  thing that page may never be. The endpoint's own contract is that the printed string is
  the whole of the key and never an identity, and `.claude/rules/grounded-answers.md` rule 3
  forbids the page from being read as a business's record. A search result carrying the bare
  name would assert exactly that, outside any context the page itself provides.

It stays crawlable rather than `nofollow`, so the committee pages its rows link to remain
reachable — the same treatment `/money/search?q=…` already gets.

**The address shape is a query string rather than a path segment, and that is a measured
choice, not a preference.** The live release holds filed names carrying every character that
breaks an address: "AT&T", "Heat & Frost Insulators Local #34" and "EveryAction Inc d/b/a NGP
VAN". An ampersand splits the address, a hash truncates it, and a slash inside a path segment
must travel as `%2F`, which hosts, CDNs and proxies are free to normalise before the app sees
it. `encodeURIComponent` in a query parameter survives all 3 intact, and it matches what the
section's other filtered views already do.

### What this deliberately does not do

- **It does not make a filtered or searched list indexable.** Those carry `noindex` and no
  canonical address, exactly as §18 settled for Bills and Legislators. A filtered view that
  serves its page's own explanation, as `/money/search` does, is unaffected: what a body
  changes is what a reader sees, never what a search engine is told.
- **It does not put the payments page in a sitemap.** It is a second view of one record, reachable
  by an ordinary link from the record itself, and listing both would ask Google to crawl the same
  committee twice.
- **It does not serve the committee page's donor chart or grouped payment tabs.** Those wait
  for complete lists after the app starts. The separate payments address serves its first
  50 rows in the response and adds later pages when the reader asks.
- **It does not change what a person sees**, apart from the register's numbered pages replacing its
  "Show more" button — which is the change §20.5 rule 2 requires and the whole reason the other
  1,553 pages were unreachable.

## 23. The records the page function reads reach the app in the same response

The function fetches each money page's JSON to build the body in §22. The app then asks the
data service for the identical URL, because nothing passed the first read on. Measured against
the live release on 4 Sep 2026, Chrome, every cache warm, empty browser cache
([#1966](https://github.com/alethical-org/alethical/issues/1966)):

| when         | what happens on `/money/committees`                                                                           | cost       |
| ------------ | ------------------------------------------------------------------------------------------------------------- | ---------- |
| 0-128 ms     | the HTML arrives and the served body is on screen                                                             | 128 ms     |
| 131-1163 ms  | the one program bundle downloads                                                                              | 1,031 ms   |
| 1219 ms      | the app starts and replaces the body with its own loading state                                               | 56 ms      |
| 1253-1771 ms | the app fetches `/campaign-finance/committees?limit=50&offset=0`, the read this function made at about 100 ms | **518 ms** |

On the same day that read cost 541 ms when Cloudflare missed, against 1,265 ms on
`/campaign-finance/races?year=2026` and 2,975 ms on `/campaign-finance/outside-spending`. Those 3
are 0.43 s, 0.71 s and 0.46 s at the direct origin now that the reads behind them ask only for what
the answer needs ([#1966](https://github.com/alethical-org/alethical/issues/1966), measured 7 Sep
2026), so the second fetch this section removes is worth what a fast read costs rather than what a
slow one did. `/money/races` was the worst of it: 225 KB of served body describing 778 committees,
then 271 KB of JSON describing the same 778.

### Decision

**Each read the function makes is served with it, labelled with the React Query key the app will
ask for, and the app draws it with no request of its own.** The transport is a
`<script type="application/json">` block between markers in
`apps/frontend/public/index.html`, built by `apps/frontend/src/lib/pageData.ts`.

- **A data block, not a script the page runs.** `vercel.json` allows an inline script only by
  hash, and a per-address payload has a per-address hash, so an executable block could never be
  allowed. A block whose type is not JavaScript is never executed, so the policy does not apply to
  it and nothing is added to `script-src` — the same reason the shell's `application/ld+json`
  blocks work today.
- **It sits after `<div id="root">` and before the program bundle.** After, so the parser reaches
  the served text first and a 271 KB payload cannot delay the first paint. Before, so the element
  exists by the time the deferred bundle runs.
- **The block is the data service's own JSON, unchanged.** Nothing reshapes a figure on the way
  through: the app runs the same reader over a served payload that it runs over a fetched one, so a
  served figure and a fetched figure cannot differ.
- **A whole payload is served, never a figure lifted out of one**, so a figure and the freshness
  date beside it always come from the same read
  (`.claude/rules/grounded-answers.md` rule 12, which requires every page printing a money figure
  to carry one clearly labelled freshness date).
- **One builder per key, shared by the hook and this function.** A key written out in 2 places is
  2 chances to drift, and a drifted key serves nothing and improves nothing while the page still
  works, so the drift is invisible. `pageData.test.ts` pins each key's value and checks no money
  key is written out inside the hooks.
- **A key the app does not ask for is never read.** Page 2's rows cannot answer page 1's question,
  and a filtered address the function does not read is served nothing at all.
- **A missing, mismatched or unreadable block falls back to fetching.** Never to a blank screen and
  never to a held figure: an unreadable payload is dropped, and the app's own read is the path
  every address took before this existed.

### The 2 committee addresses carry theirs too, added 8 Sep 2026

The 5 top-level money addresses were served their records first; a committee's own page and
its payments view were not, so those 2 kept the second fetch this section removes
([issue 2024](https://github.com/alethical-org/alethical/issues/2024)). They now carry the
committee's dated figures for the year the address asks for and, on `/payments`, its first payment
page in the direction it asks for. The redesigned committee screen no longer consumes a
6-payment seed. It loads complete selected-year received and made lists for its donor chart
and grouped tabs after the app starts, so the old short read is removed from the first
response.

For [issue 2126](https://github.com/alethical-org/alethical/issues/2126), the committee
HTML reads `finance?year=2025&include_confirmation=false` and `/confirmation`
concurrently. It serves whole payloads separately: finance under its registration
and year key, confirmation under its registration-only key. The latter carries
`current_claim_validated_at` and the complete `confirmed_for` object, including
`checked`, or an explicit successful `null`. No confirmation lookup depends on a
financial release or selected year.

A failed or incomplete confirmation retains the committee’s filed figures and the
line “We could not check whose committee this is. The money shown here is the
committee’s own filed record.” That partial HTML response uses `no-store` and
omits the failed confirmation seed, so the browser can retry. A successful explicit
`null` keeps the existing kind-specific explanation. Alethical.AI failure retains its
existing response behavior.

The full `/payments` HTML reads only dated finance and the first 50 rows,
concurrently, with no confirmation request or seed. Its existing failed-payment
words and `no-store` behavior remain. None of this changes an address's `noindex`
or canonical address: §22's table is unchanged.

Two things specific to these 2 addresses, with their measured figures, are in
[`docs/operations/page-load-performance-decisions.md`](../operations/page-load-performance-decisions.md)
("What a committee's own pages carry in their first response"): why only the
confirmation recheck renews the ownership claim, and why a seeded confirmation
answer's own `servedAgeMs` must be 0.

### This response's cache window is now a data freshness window

**Serving the records changed what the page cache holds, and that is the one
consequence of §23 worth writing down before somebody tunes a header.** Before this,
a held copy of a page froze markup: the figures came from a fetch the app made after
loading, so a week-old held page still showed today's records. Now the records travel
inside the response, so a held copy freezes them too, and **every** window in
`OK_CACHE` is a limit on how old a record a reader can be shown.

All 3 are set to **5 minutes** for that reason, against the week the caching reasoning
in `docs/operations/page-load-performance-decisions.md` would otherwise allow. The case
that decides the number is not a figure going out of date, which carries its own date
and is fine: it is a committee-to-legislator link being **withdrawn**. A person
withdraws one exactly when money was attached to the wrong named member, and it is a
designed path with its own state, stored reason and review script
(`docs/architecture/campaign-finance-system-design.md` §5.1). A held copy would keep a
page asserting a relationship between a named person and money that nobody stands
behind any more, which is `.claude/rules/grounded-answers.md` rule 3, and no warm cache
is worth a week of it. It is live rather than theoretical: all 200 sitting members had
a confirmed committee on 4 Sep 2026, and the mixed `/committees/{number}/finance`
answer then supplied that person in `confirmed_for`. The committee snapshot now
gets that claim from `/confirmation`, separately from dated finance. The HTML still
carries both kinds of record and keeps the same short window.

**Each of the 3 had to come down, and shortening only one of them shortens nothing.**
`s-maxage` is the floor: inside it Vercel answers from what it holds and does not call
the function at all. `stale-while-revalidate` is served while a refresh runs behind the
reader. `stale-if-error` is served when the function cannot answer, and the harm does
not care why an old copy is handed out — a week-old page attaches money to the wrong
person exactly as wrongly during an outage as outside one. §7's own permission to keep
"older and labelled" figures through a failure is real and covers a response of dated
figures; a money page carries an identity too, and a mixed response takes the shorter
rule.

So the worst a reader can be shown is a copy generated **10 minutes** ago, on every
path including an outage. The named cost: outside those windows a reader waits for the
function, and past them an outage returns the handler's own 503 rather than a dated
page.

**The rule, rather than the 2 numbers.** A response that can name a person gets a short
window, always. A longer one is available only to a response that is _purely dated
figures_, which §7 of `docs/architecture/campaign-finance-system-design.md` explicitly
permits: keep the last accepted figures and their existing date, because "older and
labelled beats blank". The page function serves both kinds from one header and cannot
tell them apart, so it takes the shorter rule for all of them. Sorting every route by
what it actually contains is
[issue 1985](https://github.com/alethical-org/alethical/issues/1985) and is deliberately
not built: a short window is safe with no classification at all, and the work to make an
uncached money answer fast may remove the reason for any long window
([pull request 1987](https://github.com/alethical-org/alethical/pull/1987), targeting
under 0.3 s).

Where each side sits today: this function is 5 minutes on all 3 windows. The data
service grants the dated money window to 6 named record paths and successful
anonymous `GET` requests for `finance?year=2025&include_confirmation=false`
(`MONEY_RECORDS_CACHE_CONTROL` in `alethical/api/routers/public.py`). The default
mixed finance answer remains compatible and short. `/confirmation`, legislator
campaign finance, campaign-finance search and campaign-finance summary also keep
the short window because they carry current claims.

The ownership deadline remains 20 minutes: at most 6 minutes in the API cache,
10 in the HTML cache and 4 in the browser. Only the independent confirmation
refresh renews that committee claim. Changing year or refreshing dated finance
cannot. If a known confirmation expires, the browser retains
`CONFIRMED_MEMBER_WITHHELD_LINE`, removes the member’s name, link and checked
evidence, and keeps the committee’s dated figures. The browser’s first pending
claim says “Checking whose committee this is…”, rather than implying a completed
check found no confirmed member.

**Read this before lengthening anything on the strength of automatic clearing.** Proving
that held copies clear themselves lifts the cap on a pure-figures route. It does not lift
it on a route that names a person: clearing is what stops a _stale_ copy, and the reason
an identity-bearing route is short is what happens when a correction has not propagated
yet. Nothing clears these copies today in any case — Vercel clears them on a deployment
and a campaign-money import makes no deployment — so right now the window length is the
whole protection rather than a backstop behind one.

**A caution for anyone verifying this header from outside: you cannot.** Vercel consumes
`s-maxage`, `stale-while-revalidate` and `stale-if-error` and forwards none of them, so a
deployed address answers `cache-control: public, max-age=0` whatever this function sets.
A check that watches a live response for one of those directives never matches and never
errors either — it just waits, which reads as a slow release rather than a broken check.
What can be read from outside is the `age` header, which `s-maxage` caps: sampled across
2 addresses after this shipped, `age` climbed to at most 335 s and reset, against a single
pre-release reading of 652 s that only the old hour allowed.

### Why `initialData` rather than a warm cache

The app's default freshness window is 5 minutes (`apps/frontend/src/lib/appQueryClient.ts`), so
data present at a query's first render is not stale and no request is made. Handing the same
payload to a background refetch instead would have drawn the list at once and still spent the
duplicate request, which is most of what §23 exists to remove. A served payload is read once: a
later refetch of the same key goes to the data service, so a reader who sits on a page is not held
on the first response's copy.

### The 2 addresses that served no body

`/money/outside-spending` and `/money/search` returned a title and an empty body, so a reader saw
nothing at all until the program loaded and the service answered — on outside spending that was the
2,975 ms cold read measured above, which made it the section's slowest first load. Both now serve a body built
from the same wording helpers their screens call.

Neither address's robots treatment changes. The bare outside-spending record was already
indexable with its own canonical address; `/money/search` keeps `noindex` and no canonical,
because its address is whatever somebody typed. What the search page serves is its own
explanation and the sentence saying what these records do not cover — the sentence its screen
prints above its results, for the same reason: a reader who searches a name, finds nothing and is
told nothing concludes that the person gave nothing rather than that we do not hold the record.

### What this deliberately does not do

- **It does not serve a result for anything typed.** `/money/search` serves its explanation; the
  matches belong to the app.
- **It does not widen what the function reads.** The one addition is the landing's newest filed
  reports, read alongside the register count it already read rather than after it, so serving it
  costs the response no extra wait.
- **It does not change any address's `noindex`, canonical address or sitemap entry.**
- **It does not remove the served body from `/money/races`.** The rows are in the response twice,
  as text a search engine and a program-less reader can read and as the payload the app draws
  from, which is what every framework that renders on the server ships. What ends is downloading
  them twice: one response instead of 2, and no cold read in the middle of the load.

---

## 24. The served text is set in the app's own typeface, served from our address

The served body is laid out in Libre Franklin, the app's typeface, and the 3 typefaces the site
uses (Libre Franklin, JetBrains Mono, Space Grotesk) are served from `apps/frontend/public/fonts`
as 1 variable file per character set rather than from Google Fonts. The page head declares them
inline and asks for the 2 the first paint needs (Libre Franklin for every word, Space Grotesk for
the wordmark in the top bar) with a `preload` before anything else, so the file arrives on the
connection the page already has while the HTML is still being read, and the text is normally in
its final typeface at its first paint. The app's own text uses the same declarations, so nothing
changes typeface when the app replaces the served text.

**Why the font has to be in place before the first paint, and why it now can be.** A font that
arrives after the first paint swaps in and moves everything it lays out: the 2 typefaces set
different widths, so a long bill title that fits on 2 lines in one wraps to 3 in the other. From
Google, with `display=swap`, the first font file was requested at 476 ms on a payments address and
the swap cost 0.0531 of unexpected movement on `/bills/94-2025-HF1` at 390x844, against Google's
passing mark of 0.1 for the whole page ([#1997](https://github.com/alethical-org/alethical/issues/1997)).
Served from this address and preloaded, the same file is requested with the HTML, on a connection
that already exists, and without the stylesheet request Google's route put between the page and
the font. Until 17 Sep 2026 the served text avoided the swap by naming only fonts already on the
reader's device, which made what painted first look like a different design from the app that
replaced it (§27).

**What stays the same.** `font-display: swap` is kept on every face, so a font that does arrive
late never holds the app's own text back. The words in the served body, every page's title,
description, canonical address and sitemap entry are unchanged. The font files are held for a year
by the edge under their fixed names (`vercel.json`), and the outside-hosts policy no longer allows
Google's font hosts because nothing asks them for anything.

**A width-matched stand-in backs up the real font; it never replaces it.** Serving Libre Franklin
early removes the swap on most visits, so the stand-in is not a substitute: as the only font for the
first paint it kept our typeface out of it and still left 0.0322 of movement on the bill page. On a
cold visit the font can still lose the race with the HTML (2 of 6 cold loads of `/` at 1280px on
22 Oct 2026). For those visits `'Libre Franklin Fallback'` sits second in every Libre Franklin
stack: Arial, Helvetica or Liberation Sans, scaled per weight range (1 adjustment cannot serve every
weight: 103.8% regular, 104.66% medium, 98.16% semibold, 99.21% bold, 99.5% heavy) with Libre
Franklin's own height, limited to the characters Libre Franklin's files actually draw
(`apps/frontend/e2e/font-stand-in.spec.ts` holds it there; the faces declare wider ranges than
the files contain). Matching widths does not
match every line break, and a reader without any of those 3 fonts gets the browser's default as
before; measured on the homepage with the font held back, something moved at 37 of 401 widths from
320 to 1920px against 120 with Helvetica, and the hero at 6 of 206 computer widths against 32.
Details: `docs/operations/page-load-performance-decisions.md`, "The homepage hero holds still from
its first paint".

## 25. Public sections and authored bills are linked in the first response

[Issue 2013](https://github.com/alethical-org/alethical/issues/2013) covers the
search-discovery and page-delivery repairs. The dated measurements are in
[seo-indexing-audit-2026-09-07.md](../research/seo-indexing-audit-2026-09-07.md).

The homepage's first response carries the signed-out introduction and the money,
Legislature, The Forward Debate, and Campaign services cards. Their links open `/money`, `/bills`, `/legislators`, `/blog/events/forward-debate-2026`, and `/services`; the
shared static navigation also links to `/blog`. The Legislature card provides both bill and legislator searches. Find My Legislator
remains available through the loaded Search menu.
The static shell and `homePageSnapshot` carry the same text and links, protected
by their existing exact-match test. The working `/candidates` destination now appears
in the Search menu and homepage address form. §29 adds its first-response content
and sitemap entry without changing this navigation. The homepage remains a static response.

The `/money` response links to every indexable destination its current cards
offer: `/legislators`, `/money/committees`, `/money/races` and
`/money/outside-spending`. The card labels and descriptions come from the same
shared wording the loaded screen uses. The name-search destination retains its
existing exclusion. The bare `/money/outside-spending` address is included in
the pages sitemap; its filtered addresses are not.

A legislator response includes up to 2 chief-authored bills under the existing
**Chief-Authored Bills** heading. It reads the same current-session list as the
loaded profile, in parallel with the member's identity and contact details.
Bill links use their stored plain-language title and existing directory
formatting, never the statutory title. An unavailable or empty bill list omits
this extra section. It does not claim that the member authored no bills, and
does not turn a valid profile into a missing page.

These links expose existing records. They do not create topic pages, generated
writing, additional query combinations or a ranking promise. Private pages,
question addresses, canonical handling and the short data-freshness window
retain their existing treatment.

The `/about` and `/about/contact` responses also carry their own readable text.
Pure shared modules supply the same words to the served snapshot and the loaded
screen. `/about` includes the name origin, purpose, beliefs, public starting
links and contact details. Private Track links and roadmap promises stay out of
the snapshot. `/about/contact` carries its heading, explanation, email and social
links; the interactive form and its send states belong to the loaded screen.
Neither response needs a data-service request.

Bill-card teasers preserve dotted initialisms such as
`U.S. citizens` and `U.S. Department` within a sentence. The sentence cutter also
preserves decimal numbers and closing quotation marks. It does not rewrite or
invent summary text. The regression includes SF746's complete citizenship
sentence, rather than ending the description at `U.S.`.

When a bill has neither AI key points nor an AI summary, its unchanged official
description appears under **Official description**, with an **Official bill
page** link. The same precedence applies to the first response and both screen
sizes. This uses the separate description field in the official record, never
the long statutory title. Missing short titles still use the bill number in the
heading and the number plus year in metadata.

## 26. Share previews identify once, then add context

On September 17, 2026, the user required non-repeating copy inside Share and in
outgoing messages. The bill description is now **Bill text, legislative progress,
and official sources**, regardless of whether a generated summary exists. The
short title identifies the bill, and the description names what readers can find.
The complete summary remains in the served body and loaded bill page. This
supersedes the earlier first-summary-sentence preview decision, not summary display.

Committee and lobbying social titles omit the website suffix. Descriptions do not
repeat the record name. The contextual window label, such as **Share this committee**,
is not transmitted.

**The search-result text and the share text are 2 strings for a bill (18 Sep 2026).**
A search result always says the first sentence of the bill's plain-language summary, or the
fixed line above when a bill has none. A share card says that sentence too **when it adds to
the title**, and the fixed line when it mostly restates the title, which is the case the 17 Sep
ruling was argued over ("Peace Officers Must Be US Citizens" against "Sets a rule that new peace
officer license applicants in Minnesota must be U.S. citizens."). `restatesTitle`
(`apps/frontend/src/lib/share.ts`) decides it: the title's words of 4 letters or more, minus 4
too common to mean anything here, counted as present when they match whole or share their first
5 letters, and three quarters or more present is a restatement. `socialDescription` on
`PageMetadata` carries the card's line when the 2 differ.

One string for both had 10,517 bill pages handing Google one identical sentence, and identical
descriptions across thousands of pages are one of the signals it reads as copies; Google's 7 Sep
report listed 6,612 bill pages as found but not crawled and 295 as crawled but not listed (§15).
The no-repeat ruling holds by construction rather than by a fixed label.

**The caller decides the 2 lines, and that is a size rule, not a style one.** `share.ts` loads
with every page in the browser, so importing the summary cleaner into it dragged `billDetail.ts`
and its 4 imports into every reader's first download: 12,332 bytes over the limit
(`apps/frontend/scripts/check-first-load-budget.mjs`, caught by the frontend check on
[pull request 2271](https://github.com/alethical-org/alethical/pull/2271)). The cleaners and the
repetition test now live in `apps/frontend/src/lib/billSummaryText.ts`, which `billDetail.ts`
re-exports so no existing caller changed, and `billPageMetadata` and `buildBillShareContent` take
the 2 finished lines from `billDescriptionLines`, run by the server function and by the 2 bill
screens that hold that file already.
[How sharing works](../product-onboarding/sharing-guide.md) owns the complete current
subject, destination, and results-view behavior.

## 27. The served text is the app's own design

The text `api/page.ts` puts in the first response is drawn in the app's design, not as a plain
document: the same top bar (logo, Money, Search, Blog, About and the Sign in button's place), the same
page header (back link, eyebrow, heading, chip row), and every block of facts in the same white
card, at the same sizes and colours the app draws (`apps/frontend/public/index.html`'s
`alethical-page-snapshot` style block; `renderPageSnapshot` in `apps/frontend/src/lib/pageSnapshot.ts`).
The top bar's labels and its direct Money and Blog links come from the registry the app's own bar reads
(`apps/frontend/src/navigation/ia.ts`); the 2 dropdown menus cannot open before the app runs, so
each links to the first page under it, and Sign in is a label holding the button's place rather
than a link, because only the app can operate it.

**Why.** The served text was on screen for about 150 to 250 ms on every address on an unthrottled
connection, and for seconds on a slow one, and it looked like a different, older page: plain
document typography in a system font, then the app's design. A reader saw 2 designs on every visit
(measured live 17 Sep 2026 on every money address; `docs/operations/page-load-performance-decisions.md`
holds the per-address timings). Drawn in the app's design and typeface, the same moment reads as
one page loading: the header stays where it is and the cards fill in.

**What it does and does not claim.** The words are unchanged and every anchor the served text
carried before, it still carries; what a search engine or a program-less reader gets is the same
text with a site bar above it. A committee page's eyebrow and chips are the same facts its
subheading line carried, split the way the app splits them (`chips` on `PageSnapshot`); the
subheading line stays on the snapshot object for the title tag and for the tests that read a
committee's identity as one line. Nothing here changes any address's `noindex`, canonical address
or sitemap entry.

## 28. The money section's addresses are found, forwarded and described (18 Sep 2026)

A technical pass over the money section, then the same checks across the site, against the
list a search agency runs: can every page be reached from a sitemap or a link, does one record
answer on one address, does every page say what it is in its own words, and is anything a
search engine fetches worth its time. Five findings, each fixed here.

**1. Thousands of lobbying pages were in no sitemap.** `/sitemaps/committees.xml` listed 1,556
committees, and no sitemap listed a single lobbying principal or lobbyist, of which the
directories hold about 3,400 and 1,700. Two sections now exist, `/sitemaps/lobbying-principals.xml`
and `/sitemaps/lobbying-lobbyists.xml`, read from one backend endpoint
(`GET /api/v1/lobbying/sitemap`, `alethical/api/services/lobbying.py`) rather than by paging
the directories 50 rows at a time. The same worth-listing rule as §22's committee sitemap: a
principal is listed only when the Board's spending file holds a row for it, because a principal
that appears only on a lobbyist's association list has no page to open; a lobbyist is listed
only when it is on the Board's current registration list, because an absent one answers
`noindex`. No `lastmod`, for §22's reason: the pair has 1 copy date for every row.

**2. A record reached under an old or mistyped name served a second copy.** A committee slug
whose name part was stale, a lobbying slug with a typo, and a legislator's UUID address all
answered 200 with a canonical link to the real address. Search Console reported 7 legislator
UUID addresses as _duplicate without user-selected canonical_ while every one carried the link
(§15's report, 7 Sep 2026). A canonical link is a hint; a redirect is an instruction. Those
addresses now answer **301** to the record's own address, keeping every query parameter, so a
`?year=2024` view of a committee or a `?tab=money` view of a member arrives where it was headed
(`canonicalRecordPath` on `PageContent`, `api/page.ts`). A payments address whose report could
not be read, and a lobbying record absent from the copied list, forward nowhere: this response
cannot vouch for a name it could not read.

**3. Every committee and every lobbying record shared one description.** 1,556 committee pages
said "One committee's money in and money out…"; every lobbying page, landing and directory
included, said only "Records from the Minnesota Campaign Finance and Public Disclosure Board".
A committee's description now carries the Board's kind for it and the seat it registered for,
built from the same `committeeIdentity` the served body reads (`committeeMetadataRecord`,
`apps/frontend/src/lib/pageSnapshot.ts`), never the name (§26) and never a figure (§3 rule 4).
Each lobbying page kind has its own sentence saying what it shows and where the records come
from. Titles across the section now name the state, because a committee called "Smith for
Senate" exists in many states and "Money by race" reads 2 ways in a result list; §3's table
holds the shapes. Every money screen's browser-tab title now comes from the same builder the
first response uses, which it did not before: the committee page's tab said "Campaign money"
where the response said "campaign money", the payments page put the direction first, and the
register's numbered pages used a different separator. A search engine that runs the page
recorded a different title from the one it was served.

**4. A legislator's profile never linked the committee a person had confirmed as theirs.** The
committee page linked the member; the member's page, which is where readers and search engines
arrive, did not link back. The served profile now carries a _Campaign money_ section linking
each confirmed committee's own page. The link rides on the legislator record
(`include=campaign_committees`, off the one table a person's confirmation is written to), not on
the per-year money read: that read costs about 3 times the record's own on a cache miss
(0.73 s against 0.47 s, measured 18 Sep 2026), and a profile address that does not name the
money tab still makes no money read at all. Only a confirmed review puts a committee here; the
2 ordinary states name nobody's money (`docs/architecture/campaign-finance-system-design.md` §5.1).

**4a. Bill pages, the largest family.** Each bill's search-result text is now its own first
summary sentence rather than one line shared by 10,517 pages, and its share card carries that
sentence too unless the sentence restates the title (§26 holds both rulings and the size rule
behind where the cleaning happens), and the
served text links the bill's twin in the other chamber (`companion` on the record: "Companion
bill SF 390"), so a crawler reaching either of a pair can follow to the other and the chief
author's profile from one response.

**4b. The head-building code left every reader's download.** `renderPageHead`, `injectPageHead`
and the machine-readable block only ever run inside the server function, and sat in `share.ts`,
which every page loads. Moved to `apps/frontend/src/lib/pageHead.ts`, every reader's first
download falls from 295,412 to 294,478 Brotli bytes: 934 bytes each visitor used to fetch to run
nothing. Page speed is its own ranking factor, so this is a discovery fix rather than only a
tidy-up, and it is what gave the bill change above room to ship.

**4c. Approved descriptions name the writing's subject to a search engine.** The
optional `searchDescription` belongs to the full piece, not the lightweight index.
It states the subject without an amount or finding. For Research, the description
is followed by the unchanged publication and records-through dates; without an
approved subject line, those dates remain the complete description. Guide subject
lines keep their existing treatment. External share previews stay dates-only.
Grounded-answers rule 13 owns this boundary. Each piece retains its review checks;
a metadata change neither claims a new source review nor replaces human approval
fingerprints. The Money Only Goes One Way uses its approved subject line; the 5
Short post descriptions remain unchanged until their required review is recorded.

**4d. Every legislator page names its own member to a search engine (22 Sep 2026).** All 200
profiles sent one identical line, "Committee assignments, chief-authored bills, and contact
information", which is the state Google reads as pages repeating each other. The search line is
now §3's table sentence, naming the member; the share card keeps the generic line, because its
own title sits directly above it and §26 keeps a record's name out of the line under it. A member
with no current seat gets a shorter sentence: their page draws no committee list and no contact
block, so it promises neither. Party stays out of both lines, for §3's reason.

The sentence lives in `apps/frontend/src/lib/pageHead.ts`, and §28's own size rule is why: both
other homes for it, `share.ts` and `legislatorProfile.ts`, load with every page in the browser,
while only the server function ever renders a description. Measured on the way in, it cost every
reader 83 bytes of their first download from `share.ts`, against 464 bytes of hosted headroom at
the time. `legislatorPageMetadata` takes the finished sentence and falls back to the shared line
when a caller has none, which is what the browser's tab-title path passes.

**5. Site-wide, 3 smaller things.** Every `/api/v1` response now carries `X-Robots-Tag: noindex`
(`alethical/api/main.py`): Google's crawl statistics put JSON at 53% of its requests to us, and a
JSON address in a result list hands a searcher a wall of braces; the header unlists the address
without blocking the fetch a rendering crawler needs. The home page's `Organization` block names
the site's social accounts (`sameAs`, from `apps/frontend/src/lib/socialLinks.ts`, in the order
[design-principles.md, Order of Alethical's accounts](../design/design-principles.md#order-of-alethicals-accounts)
sets), which is what Google's Organization guidance reads to tie a site and its profiles together. A published piece's
preview type is `article` with `article:published_time`, a date being the one thing rule 13 lets a
piece's metadata carry beside its title.

**6. Every Minnesota seat gets its own address (22 Sep 2026).** The register groups its candidate
committees by the seat each one registered for, and the page for one seat lists that seat's
candidates with each one's own reported figures. 222 seats for the 2026 filing year, covering 778
committees: 134 House districts, 67 Senate districts, 18 court seats and the 4 statewide offices.

Every one of them lived at `/money/races?group=house-34a`, which §22 classed with the office chip
and the name box as a filtered view, so all 222 answered `noindex` and none of them was in a
sitemap. All 222 also sent the directory's own title, "Money by race: Minnesota candidates by
office and district", so not one of them named its seat. A reader searching for a district was
searching for exactly the page we were telling Google to skip.

The rule that produced it reads a query string as the tell, and that is one step short: a seat has
its own name, its own candidates and its own filed figures, so it is a record and the office chip
is not. Each seat now answers at `/money/races/{seat}`, listed, canonical on its own bare address,
with the seat in its title and a sentence of its own naming the seat
(`raceGroupSearchDescription`, `apps/frontend/src/lib/pageHead.ts`, for §28.4d's size reason).
`/sitemaps/races.xml` lists all 222, dateless for §22's reason. The `?group=` form answers **301**
to the seat, keeping the year and dropping the office chip and the name box, which the new path
already says; a seat the register does not hold forwards nowhere, for §28.2's reason, and the seat
address itself answers 404.

The year follows §22's committee rule exactly: `?year=N` is the same record and the canonical
address stays bare, and a link carries the year only when it is not the year the page opens on
anyway, so a seat has 1 ordinary address wherever the link was built.

**7. Every committee's payments page names that committee in its own heading (22 Sep 2026).**
All 1,556 payments pages carried "Who gave to this committee" or "Where this committee's money
went" as their one top-level heading, while the committee's name sat in a badge beneath it, in a
back link above it and in the browser-tab title. A page's own heading is the strongest single
statement it makes about its subject, to a reader skimming and to a search engine reading it, and
1,556 pages spent it on the word "this".

The heading now reads "Who gave to Jane Fonda Climate PAC" or "Where Jane Fonda Climate PAC spent
its money" (`paymentsTitle`, `apps/frontend/src/lib/committeePaymentsPage.ts`, the 1 builder both
the drawn screen and the served response read, so the 2 cannot drift). The badge underneath drops
the name it would otherwise repeat 1 line below the heading and carries the filed registration
number alone. A name the register has not answered with yet falls back to the old sentence, which
is true without one, rather than to a heading that trails off; the served response always holds
the name, because it seeds the same figures read the screen uses.

**8. The file every visitor downloads gets its room back (22 Sep 2026).** Adding §28.6's 222 seat
pages left 181 bytes under the first-download limit, and a change that goes over does not fail
quietly: the release stops and readers keep the previous version. Two moves, the same one §28.4b
made and for the same measured reason, put 971 bytes back (295,695 to 294,724 locally).

`lib/share.ts` is in that download because `navigation/documentTitle.ts` reads 7 of its title
builders, and a module is in or out whole. The 6 builders only a lazy screen and `api/page.ts`
call moved to `apps/frontend/src/lib/screenPageMetadata.ts`: a committee's page, a member's page,
the payments filed under 1 printed name, the outside-spending record, the name search, and a
member's share card. The rule deciding membership is 1 question: does the tab-title path need it
before a screen has loaded? Every screen still reads its title from the builder the server reads,
so §28.3's guarantee is unchanged.

The 5 guide sentences §28.4c added sat on `PieceIndexEntry` in `lib/researchIndex.ts`, which the
address table and the tab-title path both load, and which no browser ever renders a description
from. Each now lives on its own piece's full record in `lib/research.ts`, beside the writing it
describes, and `researchPageMetadata` takes it as an argument the way `legislatorPageMetadata`
already takes its sentence (§28.4d).

**What was checked and left alone, with the ruling it rests on.** No structured data on money
pages: §6 admits only what a shipped search feature consumes, and no listed feature reads a
`Dataset` or `ItemList` for pages like these; `BreadcrumbList` stays out for §12's reason. A
narrowed money view stays `noindex` (§22), which a seat never was. The bill description stays the one fixed sentence §26 rules, and
writing's search and share descriptions follow rule 13 and §28.4c. Subject wording does
not establish a measured search-visibility gain. Host, scheme and trailing-slash
forwards, the 404 and 503 answers, `robots.txt`, `lang`, one `<h1>` per page, and the per-page
canonical links all measured correct on 18 Sep 2026 and are unchanged.

## Lobbyist annual donation addresses

`/money/lobbying/lobbyists` addresses with `year` and `sort`, plus optional `page`,
serve matching first-response rows and saved data. They remain `noindex` and carry
no canonical address. Name searches with `q` retain the head-only response.
Plain numbered directory pages remain indexable.

A lobbyist record's `year` filters its served donation rows and survives a stale-name
forward and sharing. Its canonical address remains the unfiltered record address.

### Private email-choice pages (25 September 2026)

`/email-preferences` and `/unsubscribe` have their own titles and descriptions,
`noindex` metadata, private uncached responses and a no-referrer policy. Neither
page contributes to a sitemap. Unsubscribe credentials live in a fragment named
`unsubscribe`, which the client removes after capture; they never enter rendered
metadata or public snapshots. Research articles remain publicly indexable.
[Unconcealed email signup](../product-onboarding/unconcealed-email-spec.md) owns
the account and email behavior.

`/comment-emails` follows the same private response and no-referrer rules, with
`noindex, nofollow`, no sitemap entry, no public snapshot and no site metrics.
Its credential lives in a fragment named `token`; the client captures and removes
it before inspecting choices. The initial response omits the Cloudflare beacon.
Opening a link changes no preference: the reader explicitly chooses what to stop.
Comment text stays out of article metadata, structured data and initial snapshots.
[editorial-comments-guide.md](../product-onboarding/editorial-comments-guide.md)
owns those choices and the exact messages.

## 29. Candidate and legal content, and ongoing public search checks

The website's `/candidates`, `/candidates/<id>`, `/privacy` and `/terms` addresses
carry useful text before the browser program loads. This extends the existing
first-response pattern; the initial text matches the visible design and legal wording.
Phone acceptance means the website in mobile browsers, not native iOS or Android.

Candidate instructions share their source with the address form. A saved candidate
profile includes only the official identity, office, voting area, election, supplied
party/website, source link, check date and stale warning that the screen displays.
Confirmed legislator links retain their reviewed identity and service rules.
Direct visits do not refresh MyBallot, expose addresses or seed browser lookup
results. Missing records remain 404; failed or malformed source records remain
503; these responses retain `no-store`. Claim, manage and private account views
remain excluded from public discovery. Privacy and terms use their
complete legal text from the same source as the visible screens.

The `/candidates` instructions belong in the public pages sitemap. This does not
create a statewide candidate catalogue or add arbitrary saved candidate profiles
from visitor lookups to a sitemap. The sitemap test covers actual public navigation
destinations and explicitly excludes private, answer, tracked and unshipped routes.

`check_public_search_health.py` reads the fixed HTTPS origin and the 7 required
sitemap children, plus the video child when the index includes it. Video entries
may repeat addresses from primary children; duplicates across primary children
remain invalid. The check covers safe canonical addresses, private exclusions and key
public destinations, then samples meaningful initial content, source/discovery
links, search-bot access, missing-page responses and private-view exclusions.
The daily sample rotates weekly; Monday samples more records. Fixed destinations
remain included while rotating families share at most 60 initial-page reads. Bounds
are 160 requests including retries, 300 seconds, 4 MiB per response and 2 attempts per read.
Redirects are refused before following them. Failure evidence uses fixed reasons,
never remote response bodies, exception messages, credentials or private queries.
The trusted-main workflow runs daily and after successful live reader checks,
retaining evidence for 35 days. It makes no AI calls or repository writes.
Response health is not evidence that a provider indexed every sampled address.

Public record year/tab variants are checked separately from sitemap discovery.
They name the base record as their preferred address and preserve the requested
year in known saved-data keys and year-bearing payloads. Omitted optional sources
are reported as unproved, preserving the server's partial-response behavior.
The extra checks share the same global limits and do not admit filtered addresses
to discovery. Race samples use the same current year as the sitemap's inventory.
Provider review includes all-known pages as well as submitted pages; neither
filter's totals substitute for the other. [Google alert repair plan](../implementation/google-indexing-alerts-plan.md)
records the October evidence and remaining uncertainty.

Temporary page failures emit exactly 1 structured event at the response boundary.
The event contains only fixed page/source families, content-or-shell phase,
failure class, elapsed time, attempt count and an available numeric upstream status.
It never includes a request path, query, address, header, body, error message or stack.
Optional source failures that preserve a useful 200 response do not emit this event.
Committee financial payloads must identify the requested committee and year before
they can be rendered or seeded. Missing filings remain valid data, while malformed
or mismatched payloads produce the existing uncached 503, never false figures or 404.
The required committee-finance read has at most 2 attempts within the existing
5-second total deadline. Keep the first request alive and start 1 backup after
2.5 seconds, or immediately after a network failure or HTTP 502, 503 or 504.
Either fully read, validated answer may win before the deadline. A terminal first
answer before a backup starts keeps its existing outcome. Once both are running,
hold a failed answer while its sibling can still succeed. If neither is valid,
the original request determines the error, including genuine 404s; a pending
original request times out as 503. Cancel losing requests and timers. Optional
reads, cache windows and identity-claim freshness remain unchanged.

A successful required read that used 2 attempts emits a separate recovery event
with fixed source family, attempt count, winning attempt, trigger and elapsed time.
It contains no request address, query, body or provider message. An original-request
winner does not prove that the backup helped. The bounded hourly recorder and its
separate failure/recovery coverage are owned by
[public-search-upkeep.md](../operations/public-search-upkeep.md).

Bill search descriptions retain the approved first summary sentence in §26.
A low click count alone does not authorize keyword padding, unsupported claims,
changed article subjects or duplicate pages. Ranking work follows actual query
and position evidence, useful source-backed explanations and relevant citations.
[Search upkeep](../operations/public-search-upkeep.md) owns provider coverage
interpretation, change notices, review cadence and honest evidence limits.

The privacy statement's existing “Google API Services User Data Policy” wording
is a real link to Google's official policy in both the initial response and
the running website. The words and existing link styling remain unchanged.

## 30. Event announcements are discoverable from their first response

The Forward Debate's post-event article uses the 19 October 2026 extension in
[published-writing-decisions.md §2.16](published-writing-decisions.md#216-events-reuse-the-blog-design-and-retain-a-permanent-address).
The Forward Debate replay edition uses the visible line
“Published October 19, 2026” and matching article publication metadata. Do not use
a held/updated line for this replay. Its introduction and Event data retain
October 15; the original announcement retains its October 7 publication record.
The actual YouTube upload timestamp remains a separate video fact. Same-day update
labels are omitted; a useful later distinct update date may appear. Its heading is “The Forward Debate”,
while the browser/search title is
“Trent Dilks & Aaron Brutger: The Forward Debate | Alethical”. The introduction
names the actual district, venue, city and event date. Historical announcement
content and flyer appear in an expandable section; that flyer is not preloaded.
The replay uses the accepted final video thumbnail as its social image.

Actual recording, topic and transcript sections appear independently as available.
The accepted reading edition appears under “Edited transcript” in initial HTML
and the loaded article, with “Uncertain words and speakers are marked.” and its
retained uncertainty markers. The source transcript remains unchanged; the explicit
reading-edition omissions and directed sentence exception are recorded in
[published-writing-decisions.md §2.16](published-writing-decisions.md#216-events-reuse-the-blog-design-and-retain-a-permanent-address). A real video embed is present without a click to
create it. Both entry paths read bounded timestamp links; canonical metadata keeps
the base event address. Existing Event data stays, without an active offer. Add
VideoObject only with actual publication time, thumbnail and duration; add Clip
entries only from the same chapter source used by visible links. A conditional
video sitemap appears only when such real video metadata exists. Never invent a
content URL, upload date, transcript, attendance or ranking promise.

The first-load and client-navigation paths share rendering and metadata. The global
browser security policy admits the privacy-enhanced YouTube frame host and the
specific official player API/script paths; other directives remain restricted.
The published replay contains the actual recording and final thumbnail. Early
playback continuity across application startup, actual captions and timestamp
controls on phone and desktop have separate browser acceptance recorded in
[forward-debate-replay-preview.md](../operations/forward-debate-replay-preview.md).
Deterministic player fixtures do not establish real audiovisual playback or speech
accuracy.

The approved event publishing scope lives in
[published-writing-decisions.md §2.16](published-writing-decisions.md#216-events-reuse-the-blog-design-and-retain-a-permanent-address).
The `/blog/events` collection and every published `/blog/events/<name>` announcement
are public, have their own canonical address, enter the pages sitemap immediately,
and are linked from `/blog` using ordinary crawlable links. Unknown event addresses
return HTTP 404 and are not canonicalized to a real event.

For the announcement presentation, the event registry supplies titles, descriptions,
the original-content optimized flyer, its dimensions and alternative text, and all
visible event details. The first HTML response and mounted announcement use the
same escaped event renderer. Its flyer comes before the article text; the header
supplies normal site navigation. The announcement presentation uses its own flyer
as its social image, with its actual dimensions, and preloads it for the first
visible page. The post-event replay presentation follows the separate treatment
above. Other pages retain their approved preview.

Each event detail carries `Event` structured data matching visible facts: event name,
local start/end times with explicit UTC offsets, venue and full address, organizer,
image and free admission. While the event has not ended, the offer points to the
actual Luma registration address and has price `0` and currency `USD`. The schema
asserts no nominee, endorsement, seat availability, recording or additional host.
After the event ends, the original date remains and the registration offer is omitted.
The collection does not masquerade as a single event.

This makes events eligible for discovery, not guaranteed immediate indexing or special
search placement. Google's [Event structured-data guidance](https://developers.google.com/search/docs/appearance/structured-data/event)
requires an individual address for each event and visible facts matching the markup.
Focused endpoint checks cover initial content, canonical address, image dimensions,
Central Time offsets, free registration, the ended state, missing pages and sitemap links.

Candidate approval of the revised flyer and republication authorization are confirmed
as of 15 October 2026; the earlier publication hold no longer applies. The article and collection
return public content, and their URLs appear in Blog links and the sitemap. The revised
flyer is the original announcement presentation's preview image; the replay uses
the final video thumbnail. The supplied Candidate Guide and Money Report
PDFs are ordinary same-origin download links in the shared initial/browser article;
their financial claims do not enter the announcement's search or share metadata.

## 31. Retained candidate records and verified person overviews

`/candidates/<id>` describes 1 candidacy, office and election. `/people/<id>`
describes 1 explicitly verified person across supported elections, service and
research. `/legislators/<slug>` retains the detailed legislative record. Their
public first responses and loaded screens preserve the same verified links and
source limits. A matching name, winning result or elapsed term date never creates
a person connection or proves service.

A person overview's canonical address contains its person ID, not a return-link
query. Return context is navigation, not a second public record. Server rendering
validates the requested identity and source/result fields and prints only the
approved public fields. It includes supported service, candidacies and official
research links with their distinct sources and dates. Missing identities return
404; failed source reads return an uncached 503. An unavailable optional person
connection does not hide an otherwise valid legislator profile.

Candidate outcomes require final certified evidence for the exact race and stage;
ballot and result source dates remain separate. The retained November 5, 2024
coverage consists of 6 Minneapolis school-board candidacies in 4 races, with
4 verified people and separate roster evidence. Election source ID `170` is not
a record count. Unsupported historical address geography cannot borrow current
boundaries. The November 3, 2026 test result feed is excluded.

`/people/<id>` and verified person links are public. This change does not create an
automatic statewide sitemap catalogue from saved candidate records, visitor
searches or person rows. `/candidates` remains a public sitemap destination.
So is the plain `/candidates/features` page, which labels every feature it describes
"On the roadmap"; its claim-step form, `/candidates/features?candidate=<id>`, is
`noindex` with no canonical like a filtered address, and no first response of either
names a candidate.
Claim, manage and admin review addresses stay private, `noindex` and `no-store`,
and excluded from analytics and public discovery. Their first response does not
contain private supporting evidence, campaign revisions, review notes, claim
history, account addresses or pending counts. Public share previews cannot use
those private fields.

Privacy wording comes from the same shared legal content in the first response
and the loaded `/privacy` screen. It describes profile claim evidence and history,
Resend's separate request/decision notifications, current confirmed recipients,
and account deletion without implying that official public records are deleted
with a campaign account. Other legal terms and traffic/account policies remain
unchanged. [How Find My Candidates works](../product-onboarding/find-my-candidates-guide.md)
owns the detailed public record, review, source recheck and notification behavior.

## Private TV ad records

The `/money/ads` routes, including `/money/ads/guide`, and
`/admin/political-ads` have no public record snapshot, indexed article, sitemap
entry or shared preview of their contents. Their first response is the existing
not-found result with `noindex` and `Cache-Control: private, no-store`; the loaded
app checks current administrator access before fetching private records. A public
candidate or money page keeps its public first response; its administrator-only
TV group loads separately after permission succeeds. The private guide reuses the
article presentation without adding Share or reader comments. See
[tv-ad-records-guide.md](../product-onboarding/tv-ad-records-guide.md).


## Private political mail demo

`/mail-upload` has the title **Upload political mail | Alethical** and the description
**Private political mail demo**, with `noindex, nofollow`, `Cache-Control: private,
no-store` and `Referrer-Policy: no-referrer`. The initial response contains page
metadata and the application shell, with no mail photos, messages, private records
or public page snapshot. The address is absent from sitemaps and has no Share action.

The plain URL starts a private session. For older links, a same-origin script runs before
the app, captures `#invite=...` in memory and removes the query and fragment from browser
history. The app consumes that value for the legacy session exchange. No invitation value
enters server-rendered metadata. The response omits the Cloudflare beacon, and the
loaded route is excluded from site metrics. These choices do not change public
record or article indexing. [Private political mail upload](../operations/political-mail-upload.md)
owns the demo scope, session access and storage requirements.
