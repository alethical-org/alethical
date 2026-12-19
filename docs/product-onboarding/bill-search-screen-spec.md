# Bill search screen spec

<!-- describes: apps/frontend/src/screens/redesign/SearchBillsScreen.tsx, apps/frontend/src/components/search/BillResultCard.tsx, apps/frontend/src/components/VoteCountLinkChip.tsx, apps/frontend/src/lib/hotIssues.ts, apps/frontend/src/components/search/searchPieces.tsx, apps/frontend/src/components/billDetail/BillTrackButton.tsx, apps/frontend/src/hooks/useBillTracking.ts, apps/frontend/src/hooks/useDebouncedSearchCommit.ts, apps/frontend/src/hooks/useResponsive.ts, apps/frontend/src/lib/billDetail.ts, apps/frontend/src/lib/sessionLabel.ts, apps/frontend/src/navigation/ia.ts, apps/frontend/src/navigation/links.ts, alethical/api/routers/public.py, alethical/api/services/issue_bills.py, alethical/api/issue_taxonomy.py, alethical/api/serializers.py, alethical/pipeline/policy_area_counts.py -->

Status: v1 build spec. Companion to `docs/product-onboarding/search-bills-guide.md` (the plain-English guide)
and `docs/product-onboarding/grounded-ask-spec.md` (the Ask answer pages link into this screen). Durable
answer/citation invariants live in `.claude/rules/grounded-answers.md`.

## Goal

Split the combined Bills + Legislators search into two dedicated screens. This spec
covers the **bill search screen** (`/bills`); the legislator screen follows separately.
Search is "the library" — query/filter-forward, public, no auth. The screen surfaces
more of the legislative record we already ingest, and keeps official data visually
distinct from AI-generated analysis (`docs/product-onboarding/product-scope.md` § Frontend Expectations).

## Route and URL-addressable state

- Route `/bills`; detail `/bills/:billId`. Redirect `/search` → `/bills`
  (`apps/frontend/src/navigation/ia.ts` and `webRoutes.ts`).
- **URL-addressable filters** — tracked in [#135](https://github.com/alethical-org/alethical/issues/135), split by milestone to keep v1 lean:
  - **Shipped (inbound read):** the screen reads an inbound filter param on load (e.g.
    `?policy=education`) and applies it. Required because the Ask `bills-list` answer's
    "See all {topic} bills in Search →" overflow ([#79](https://github.com/alethical-org/alethical/issues/79),
    `docs/product-onboarding/grounded-ask-spec.md` §9.6 (issue-scope answer page)) is
    cross-page navigation and can only target URL state
    (`.claude/rules/grounded-answers.md` #5). This slice lands with #79.
  - **Shipped (full serialization):** every filter serialises *out* to the URL
    (`/bills?q=&scope=&chamber=&status=&issue=&omnibus=&session=&sort=&page=`; old shared
    `topic` links are read as Issue links) so reload, share,
    and back/forward reproduce the exact search. #135 closed; the route params are the
    single source of truth in `SearchBillsScreen.tsx` (only the search-box draft and the
    issue-list expander stay local). Note the issue param is `issue=` (comma-joined
    canonical issues), not the `policy=` this spec first sketched.

## Page anatomy (top → bottom)

1. **Header** — H1 "Search bills"; a quiet secondary link "Looking for a legislator?
   Search legislators →" to the other split screen. Search includes every bill we hold in
   the selected session or Legislature. Any coverage claim must stay within that scope
   (`.claude/rules/grounded-answers.md` #6).
2. **Search bar** — placeholder "Search by keyword or bill number". The example bill
   numbers the first draft carried were dropped once number search shipped
   ([#134](https://github.com/alethical-org/alethical/issues/134)): the plain placeholder
   already names both inputs.
   Below the field, one helper line, no terminal period, "every" bold:
   "Results update as you type — bills match **every** word". It does not repeat "try a
   keyword or a bill number" — the placeholder directly above already says that.
3. **Filter row** — every filter is real and applies server-side (see below). The issue
   pills sit under their own mono "ISSUES" section heading, on its own line above the
   pills so every pill row starts at the container's left edge.
4. **Active-filter chip row** — one removable, facet-colour-coded chip per active filter,
   ending in a filled black "Clear all" pill. No mono "FILTERS" label: the chips
   self-label ("Chamber: House"), so the row carries `role="group"` +
   `aria-label="Active filters"` for screen readers instead.
5. **Results header** — one prose count line, "{N} bills as of {date}" (singular "1 bill"
   at one result; the date trails the unit noun in the same span, one word space apart, no
   separator glyph) · the sort control. Until the list answers, the line holds its height
   and carries no number and no unit noun: a count the screen has not been given is not a
   fact, and `0` is reserved for a real zero
   ([#1996](https://github.com/alethical-org/alethical/issues/1996)). Deliberately **no** prose description of the active
   facets: the chip row above already names every one of them, and the session clause that
   closed that sentence duplicated the always-visible session dropdown. The provenance date
   is ordinary prose, not a standalone uppercase mono "AS OF …" stamp.
   Sort sits on the **right** of the header strip on web; on mobile it moves to its own
   left-aligned row 18px below the count line, where a right-hung control read as scattered
   in a narrow column.
6. **Single full-width results column** of bill cards (the "library" list). No side rail, and
   that is now the settled layout rather than a deferral: browse-by-policy-area
   ([#130](https://github.com/alethical-org/alethical/issues/130), closed Jul 24 2026)
   shipped as the **ISSUES pill section in the filter row** above — item 3 — not as a rail
   beside the results.
7. **Pagination** — Previous · "Page N of M" · Next (server-backed `limit`/`offset`,
   advances on `has_more`; must not slice a bounded list locally). A page change
   scrolls the **results header** (item 5, the count and sort row) to the top of the
   viewport (smooth, ~20px of air on web / ~12px on mobile),
   with the first result card directly beneath it, and moves keyboard focus there.
   The header — not the first card — is the anchor: it re-confirms the sort on
   every page and gives a clean "top of results" line for one line of cost. The
   filter stack (chip row, chamber/status/session, issue pills) stays scrolled off
   — that is what the reader already set. The new "Page N of M" is announced via
   `aria-live`. This is the shared `usePaginatedListScroll` hook wired through the
   `Pagination` control, so it fires on Previous and Next only — never on a
   filter, sort, or search keystroke. Unfiltered directory controls are ordinary
   web links; filtered search stays app-only. Any new paged list inherits it the
   same way.

## Copy punctuation on this screen

One-line captions, helper lines, chip / badge / button labels and value+unit readouts take
**no terminal period**, and a unit noun after a number stays lowercase ("10,000 bills",
never "10,000 Bills"). Multi-sentence body paragraphs keep normal punctuation — the
no-results explainer below is the reference case.

## Menus must open in front of the results

Every menu on this screen — status filter, session filter, sort — uses one recipe, because
this class of bug has shipped twice (the Legislator Profile session filter, and this
screen's sort menu opening *behind* the first result card):

- the trigger's positioned wrapper: `position: relative; z-index: 40`
- the menu itself: `position: absolute; z-index: 1` inside that wrapper
- rows and cards below must not create a competing stacking context — no gratuitous
  `position: relative` + `z-index`, `transform`, or `opacity` on the results list (a plain
  `box-shadow` is fine; it creates no stacking context)
- if a menu ever has to escape an `overflow: hidden` ancestor, portal it to the body rather
  than only raising `z-index`

react-native-web stamps `position: relative` + `z-index: 0` on *every* View, so the results
header itself carries `z-index: 40` — otherwise the sort control's wrapper is trapped in the
header's stacking context and, as an earlier sibling, paints under the card list.

**"Menu" here means the visual thing, not an ARIA menu.** To a screen reader each of these is a
trigger that names its facet *and its current value* ("Filter by status: All statuses", "Sort
results, sorted by legislative progress") and says whether it is open, holding a labelled group of
ordinary buttons in which the chosen row carries `aria-current="true"` — deliberately
not `role="menu"` / `role="menuitem"`, because an ARIA menu promises arrow-key navigation between
items that this screen does not implement
([#1025](https://github.com/alethical-org/alethical/issues/1025); the reasoning, and the
react-native-web trap behind it, are in `docs/design/design-principles.md` §3, Interaction &
accessibility baseline).

The trigger has to repeat the value because an `accessibilityLabel` **replaces** the visible text
rather than adding to it: the button read "All statuses" on screen while its accessible name was
just "Filter by status", so the current filter reached a screen reader nowhere at all until
[#1036](https://github.com/alethical-org/alethical/issues/1036).

## Filters (all backed by today's API)

| Filter | Control | API param |
|---|---|---|
| Keyword / bill number | search input | `q` — matches the displayed plain-language headline (`short_title`), the official `title`, and `description` by word: exact, common word-forms (plurals/-ing/-ed), and typo-tolerant (fuzzy matching applies to words of 5+ letters). Grammatical filler ("of", "the", "and") never gates a match, so one absent joining word cannot zero out a query ([#1456](https://github.com/alethical-org/alethical/issues/1456)). Ranked best-match-first, with either title weighted over description — whichever of the two titles the query is closer to ([#573](https://github.com/alethical-org/alethical/issues/573), [#1456](https://github.com/alethical-org/alethical/issues/1456)) — but that ranking is `sort=relevance` only, which is where a query defaults; see the Sort order row. A bill number ("SF 334", "334") is an exclusive ID lookup, not free text ([#134](https://github.com/alethical-org/alethical/issues/134)/[#569](https://github.com/alethical-org/alethical/pull/569)) |
| Ask issue handoff | removable `Issue: {issue}` chip; the search input stays empty | `policy_area` through the `issue` URL filter. Uses the exact same hidden-label rule as clicking that Issue chip, so the total and first cards match Ask. This is deliberately distinct from a reader typing the same words into `q`. |
| Chamber | segmented All / House / Senate | `chamber` |
| Status | dropdown: All statuses / Signed into Law / Passed both chambers / Passed Senate / Passed House / In Committee / Introduced / Vetoed (most-progressed first, matching `sort=progress`; "Passed both chambers" landed with [#607](https://github.com/alethical-org/alethical/issues/607)) | `status` |
| Session / year | dropdown defaults to the current Legislature across regular + special sessions, with every individual ingested session available newest first, plus two inert greyed-out prior bienniums. Individual sessions keep the existing labels; the combined choice reads "2025–26 Legislature". A special-session result card carries its own session label because its bill numbers start over ([#746](https://github.com/alethical-org/alethical/issues/746)). | default `scope=legislature`, or `session` after the reader narrows it |
| Omnibus | toggle "Omnibus only" | `omnibus` |
| Issue | selectable pills **with live bill counts** ("Education 214"); Ask uses this same filter and label | `policy_area` (counts from `GET /policy-areas`) |

The 3 entry paths stay distinct only where their meaning is distinct:

| Entry path | Visible tag | Match rule | Default scope |
|---|---|---|---|
| Typed words | `Search: “{words}”` | every meaningful word in the displayed headline, the official title, or the description, including safe word forms and typo tolerance | current Legislature |
| Click an Issue | `Issue: {issue}` | stored policy-area labels folded through the canonical Issue aliases | current Legislature |
| Ask about an Issue | `Issue: {issue}` | the same Issue filter as the clicked chip | current Legislature |
| Sort order | "Sorted by" dropdown: Best match (offered, and the default, only while a keyword query is present) / Legislative progress / Latest action / Introduction date, plus an inert "Most tracked" roadmap row | `sort` — `relevance` / `progress` / `latest_action` / `introduced` |

Each sort option must genuinely reorder the results, so keyword relevance is applied
**only** to `sort=relevance` ("Best match"). The API originally prepended relevance to
*every* ordering whenever a query was present ([#726](https://github.com/alethical-org/alethical/pull/726)), with two consequences: "Best match" and
"Legislative progress" were **byte-identical on every query** (the frontend also mapped its
`best` key to `sort=progress`, so they sent the same request), and "Latest action" only
reordered *within* bands of equal relevance — measured on the production corpus that ranged
from no visible change at all ("social media minors", a bill-number lookup) to one swapped
pair ("guns"). Omitting `sort` on a free-text search still ranks best-match-first, so
relevance stays the search default for every API caller ([#573](https://github.com/alethical-org/alethical/issues/573)).
"Introduction date" orders bills by their real introduction date, newest first. Its URL
value is `sort=introduced`, and the frontend passes the API's existing `introduced`
ordering through unchanged. The homepage's "See more recently introduced" link uses
this order so its destination keeps the promise made by the link.

No author filter in v1 — possible on the ingested data, but out of scope for this screen.

## Bill result card

Two tiers: a **primary** tier for scanning, a **secondary** meta block one glance below.

**Primary**
- **Bill pill + status/progress** — the bill identifier ("HF 2904") with the status word
  ("In Committee") beside a compact 5-step progress motif matching the bill's legislative
  stages: Introduced → In Committee → Passed House → Passed Senate → Signed into Law, with
  Vetoed as a distinct terminal state. Chamber is not repeated as a word — HF/SF encodes
  it. (Status key derived at serialization from action text; `serializers.py`.)
- **Omnibus pill** — a single prominent amber pill (capitol/gavel glyph + "OMNIBUS", fill
  `#fbf1e2` / border `#f0d6a8` / text `#8f5a12`) in the top row immediately after the bill
  pill, before the status word. Shown only when `is_omnibus` (surfaced per-bill on the
  `/bills` list item). One indicator only — it is not repeated in the meta block. (Text is
  darkened from the mockup's `#a76a1a`, which was 3.98:1 on the fill, to `#8f5a12` = 5.16:1
  to clear WCAG AA for 11px text.)
- **Hot-issue flag** — a **neutral** pill ("🔥 Hot issue", fill `#f1f1f4` / border
  `rgba(17,21,15,0.08)` / text `#4f5651`, radius 999, 13px/700) shown only on bills the
  editor has flagged. Never amber — amber is reserved for bill-code identity, and a hot
  issue is an editorial flag, not a code. On web it sits in the card's top-right group to
  the left of the Track button (~16px gap), same row; on mobile it sits in the left-hand
  label group with the code badge and the OMNIBUS tag, which wraps internally so the Track
  button keeps the right edge ([#1009](https://github.com/alethical-org/alethical/issues/1009)).
  The flagged set is the **same editorial list that drives the home Bill
  Activity / In the News cards** (`apps/frontend/src/lib/hotIssues.ts`,
  `HOT_ISSUE_BILL_KEYS`) — data-driven, not hardcoded per card — so a bill flagged for the
  home shows the flag in search results too. Off by default (`hotIssue` prop).
- **Bill title (short, plain-language)** — the card headline, largest text, clamped to 2
  lines. It leads with an AI-generated neutral `short_title` (`AIEnrichment`
  `bill_summary.short_title`) and falls back to the Legislature's short description. The
  statutory title is used only when both shorter titles are missing. The full official title stays reachable via
  the headline's `aria-label` + web hover tooltip and on the bill detail page. (Rationale:
  `Bill.title` is an 827-char statutory run-on — no short title exists in any source — so a
  neutral generated headline is scannable while official data still leads on the detail
  page; Phase 1 clamp [#303](https://github.com/alethical-org/alethical/pull/303),
  short_title [#304](https://github.com/alethical-org/alethical/pull/304).)
- **AI summary** — 2–3 lines, no eyebrow label. (`AIEnrichment` `bill_summary`.) If the
  current summary is unavailable, the card says "Summary unavailable" and offers the
  "Official bill page" link when the record has an official address
  ([#2761](https://github.com/alethical-org/alethical/issues/2761)). The summary position
  never reuses stale text or repeats the statutory title. This
  originally specified a small purple "AI SUMMARY" eyebrow so official record and AI
  analysis were "distinguishable at a glance". That label was removed for a cleaner card in
  [#345](https://github.com/alethical-org/alethical/pull/345), and **the removal is the
  settled decision** ([#731](https://github.com/alethical-org/alethical/issues/731), closed
  Jul 29 2026 as not-planned). Two arguments carried it, and both are worth keeping here
  because this is the kind of line someone will otherwise "restore" as a bug fix:
  - Nothing is actually confusable. The bill page names its source in plain sight
    ("Source: Minnesota Legislature · revisor.mn.gov"), official text sits in its own
    **Bill Text** section quoted at length, and generated answers must carry a citation or
    not appear at all (`.claude/rules/grounded-answers.md` #1). A badge adds no separation
    that the page's structure does not already provide.
  - A label on every card in a long list is visual weight spent on a distinction the
    reader is not at risk of getting wrong. The plain-language summary *is* the product's
    value; annotating it with provenance chrome works against reading it.

  So `docs/product-onboarding/product-scope.md` (§ Frontend Expectations, "Clear
  distinction between official data and AI-generated analysis") is satisfied **structurally
  — by named sources, a separate official-text section, and the citation contract — not by
  per-element badges.** Read it that way before adding provenance chrome to any surface.

**Secondary meta block**, in render order:
- **Chief author (linked)** — "Chief author: Rep. Patti Anderson" (`Sponsorship` chief
  author, scoped to *this file's own chamber* via `chiefAuthor`, so a Senate file shows its
  Senate chief and not the House companion's author — the companion-contamination case).
  **No co-author count.** This line first specified "Author: Patti Anderson · +42
  co-authors" with the count from `BillStats.sponsor_count`; the shipped card carries
  neither the shortened label nor the count, and co-authors live on the bill page instead.
  Renders "Chief author: Unavailable" when the file has no chief on record.
- **Latest action + date** — "Latest action: Referred to Ways and Means · Mar 12, 2026"
  (`BillAction` / `Bill.latest_action_at`). More informative than a bare status word and
  explains the list ordering. The label is the curated plain-language action matching the
  bill's Actions tab, paired with the date of *that same* action rather than the bill's
  generic timestamp.
- **Effective date** — "Effective: August 1, 2026", or "various dates" for an omnibus whose
  sections start on different days. Shown **only** when the backend set `effective_date`,
  which it does solely for enacted bills with a date it can ground in the bill's own text or
  actions (`docs/product-onboarding/grounded-ask-spec.md` decision 8a covers the same line
  on the Ask answer page's bill card; resolution in `resolve_effective_date`,
  `alethical/api/routers/public.py`). Never inferred from the Minn. Stat. 645.02 default, so
  a law with no stated date simply omits the line.
- **Policy-area pills** — up to 3.
- **Roll-call chip** — an outlined white, tally-glyph, monospace link showing the uppercase
  recorded count ("1 VOTE" / "3 VOTES"). It is absent at zero, never disabled and never says
  "0 VOTES". On phone widths its 44px target comes from `minHeight`, not extra vertical padding.
  It links to the bill's Votes tab (`/bills/:billId?tab=votes`; the tab ships in v1 per
  grounded-ask §9.3). `VoteCountLinkChip` is the one shared implementation used by Search, Home,
  Ask answers and legislator-profile bill cards.

**Actions**
- **Track button — now live, Aug 2026 ([#976](https://github.com/alethical-org/alethical/issues/976)).**
  The shared `BillTrackButton` is functional across bill pages, cards, home, Ask answers,
  and the tracked-bills list. Untracked keeps its ink fill (`#11150f`, white text and plus,
  hover `#2c322c`). Tracked uses mint (`#cdeedd`, border `#8ed3ae`, text `#06231a`, check
  `#0f7a45`; hover `#b9e6cd` with border `#6cc596`). Both states use `aria-pressed`, and
  pressing the tracked state untracks the bill. A signed-out tap opens the shared
  sign-in dialog in place (`components/auth/SignInDialog.tsx`, [#1006](https://github.com/alethical-org/alethical/issues/1006)),
  then returns to the exact page and scroll position and completes the track; signed in it
  toggles the bill on the watchlist and reads "Tracked". The site-wide return, failure, and
  full-card layering rules live in `docs/product-onboarding/bill-tracking-spec.md`. This
  reverses the Jul 2026 roadmap-preview
  decision, where the button was an inert `aria-disabled` preview. Ink is the color role
  reserved for Track (green stays for other forward actions). The Track **nav** dropdown
  already offered Bills as a live entry; the on-card button now agrees. The Tracked page
  rebuild that #976's remaining part called for has since shipped
  ([#986](https://github.com/alethical-org/alethical/pull/986)), closing #976. On the card,
  the tap is swallowed (`pressInsideLink`) so it toggles instead of following the card's link
  to the bill.
- **Four forms; the two wordless forms keep their fixed box** ([#1013](https://github.com/alethical-org/alethical/issues/1013), [#1021](https://github.com/alethical-org/alethical/issues/1021)).
  Beyond `+ Track` and `✓ Tracked` there is a third form for **"we don't know yet"**: the same
  ink box with **no words**, a small white spinner, 62% opacity, and unpressable
  (`aria-busy`, `aria-disabled`, `tabindex="-1"`, all set on the DOM node because RN-Web drops
  them from `accessibilityState`). It shows only while a **signed-in** reader's watchlist has
  not arrived, because the button must never claim `+ Track` on a bill it has not checked —
  a wrong assertion is worse than a blank one. **A signed-out visitor never sees it**: they
  track nothing, so `+ Track` is correct and immediate. The spinner inside the box waits
  ~300ms so a fast answer never flickers; the box itself is not delayed. In ordinary use the
  form normally resolves before the bill paints. A failed request moves to the fourth form
  below rather than claiming either known state. The known labels size themselves and differ
  by **16 to 18px**, with a 44px minimum height. The wordless checking form stays fixed at
  **`web` 128×46, `mobile` 112×44, `card` 124×44** so its spinner cannot shrink the control.
- **The fourth form: when the check FAILS** ([#1021](https://github.com/alethical-org/alethical/issues/1021)).
  `useTrackedBills` is `retry: false`, so one blip is permanent until something refetches. The
  button then becomes the **outline** of the same box — white fill, 1px border
  `rgba(17,21,15,0.32)`, an ink refresh glyph, **no label**, the same three footprints,
  hovering to border `#11150f` / background `#f7f8fa`. That completes a three-way visual
  system: **filled = we know · filled and dimmed = we're asking · outlined = we don't know**.
  It is **focusable** (unlike the checking form) and carries
  `aria-label="Couldn't check whether you track this bill. Press to check again."`
  **One press refetches the whole list**, so every unresolved button on the page recovers at
  once — that falls out of every button reading one query key (`['tracked-bills', userId]`)
  and needs no coordination. It deliberately does **not** fall back to `+ Track`: with
  refetch-on-press the *action* is safe, but the *label* would still state a fact about the
  reader's own list we never got.
- **This screen carries the page-level notice for that failure**, and that is a deliberate
  move away from where the design first scoped it. Grey `#f7f8fa`, `role="status"` and never
  `role="alert"` (nothing is broken; one thing is missing), shown once above the results:
  "We couldn't check which bills you're tracking. Everything about the bills themselves loaded
  normally — only your saved list is missing." plus **Check again**. It lives here rather than
  on the tracked-bills page because **that sentence is only true where the bills came from a
  different request.** On this screen it is exactly true. On the tracked page it is false —
  the saved list *is* the page, so a failure leaves nothing to render, and
  `TrackedBillsScreen` already shows its own full-page message instead.
- **This screen is the ONLY one that carries it, decided Aug 2026 — do not add it elsewhere.**
  Two conditions have to hold together for that sentence to earn its place, and only this
  screen meets both: the bills arrived from a *different* request than the saved list (so
  "everything about the bills themselves loaded normally" is true), **and** the reader is
  scanning *many* bills, where a column of outlined buttons could be misread as "these bills
  failed" rather than "my list didn't load". The notice exists to disambiguate a wall of quiet
  buttons, and its plural wording only fits a list. Why each of the others is excluded:
  - **A bill's own page** — one bill, one button. Nothing to misread, and the list-framed copy
    reads wrong beside a single bill. The outlined refresh glyph is self-explanatory there.
  - **Ask answer pages** — the answer and its cited bills are the point; tracking is an
    incidental overlay on one or a few bills. Same copy mismatch.
  - **The home feed** — the closest call, and the only other multi-button case. Still excluded:
    bill activity is a browse-and-discover strip, not a list-management surface, so a
    page-level failure strip over-weights an incidental miss and competes with the hero. The
    homepage's real saved-list surface is the Session watch card, so a failed lookup belongs
    *in that card* in its own context. Never state "your list is missing" twice on one screen.
  - **The tracked-bills page** — the list *is* the page, so it owns the whole-page failure
    message (above).
  Reconsider **only** the home feed, and only on evidence that readers are confused by several
  outlined buttons there. If it is ever added, attach it to the bill-activity *section header*
  rather than the page top, and suppress it whenever the Session watch card is already telling
  the failure story.
- **Track appears on every Search Bills card at every viewport**
  ([#1138](https://github.com/alethical-org/alethical/issues/1138)). The desktop and phone
  layouts expose the same live `BillTrackButton`; this screen must not hide it based on
  `isDesktop` or any other width check. This replaces the roadmap-era exception in
  [#596](https://github.com/alethical-org/alethical/pull/596), which hid a control that did
  nothing and predated the phone header built to hold the working action. Track sits in the
  phone header's first row, on the right of the code badge and any labels
  ([#1009](https://github.com/alethical-org/alethical/issues/1009) moved it there from a
  third row of its own); status and progress stay together on the second row. The first
  row's shape is load-bearing: the label group is `flex:1` with `minWidth:0` and wraps
  internally, while the button is `flex:none` with `marginLeft:auto`, so zero, one, or both
  optional labels cannot push Track off the card or onto a row of its own. Bill cards use
  `size="card"` on both layouts, with the 44px minimum height established in
  [#1013](https://github.com/alethical-org/alethical/issues/1013). Signed-out, tracked,
  untracked, checking, and retry states keep the shared behavior above; pressing the nested
  control uses the shared card-control layer, so it never opens the surrounding bill link.
- **Card link → bill Overview** (`/bills/:billId`), the detail screen (not yet redesigned;
  a Claude Design mock currently uses the Bill Votes frame as the stand-in target). This is
  distinct from the **roll-call chip → Votes tab** (`?tab=votes`) above — the chip is a
  deep link to the tab, the card link is to the bill's top-level detail.
- **The card body is a real `<a href>`, not a pressable div.** Right-click → "Open link in new
  tab", ⌘/Ctrl-click, middle-click and "Copy link address" all work on it, and the URL
  shows in the browser's status bar on hover; a plain left click is still a client-side
  transition with no page reload. Via the shared `linkProps` / `routePath` helpers
  (`apps/frontend/src/navigation/links.ts`), which generate the `href` from the same
  route → path switch the address bar uses, so a card's link and the URL it lands on
  cannot drift apart.
- **The vote count is a separate real link beside the card body**, so right-click, modified click,
  middle-click and copy-link all lead to the Votes tab without nesting one `<a>` inside another.
  The chief-author and Track controls sit in the shared card-control layer above the
  surrounding bill link; the author's remaining new-tab gap stays tracked in
  [#760](https://github.com/alethical-org/alethical/issues/760).

**Deliberately excluded:** key points (too heavy to scan), version count (low value),
per-card official-source links (provenance lives one click away on detail). Keep it a
card, not a dashboard.

## Empty / no-results state

Calm no-results state, in four parts and nothing else: the icon, a heading, one line of copy,
and one button. No recap of the active filters — the real, removable chips sit ~90px above in
facet colour with working ✕ buttons, so a non-interactive echo below invites a click that does
nothing, sits *below* the line telling you to remove filters *above*, and disagreed with the
real row (it listed the legislative session, which is always active and can only be changed,
never cleared).

The copy **branches on how many filters are active**, because one generic message is wrong in
the most common zero-result state — a typo'd search with nothing else applied — where it names
a filter stack the user never built. The count is already computed for the chip row. None of
the four states takes a terminal period.

| Active filters | Heading | Subtitle |
| --- | --- | --- |
| None, on the current Legislature, which holds no bills yet | No {2027–28} bills yet | New bills show here as soon as we collect them |
| 2 or more | No bills match all of these filters | Remove filters above, or clear them all, to widen your search |
| 1, the search term | No bills match “{query}” | Try fewer or different words, or check the spelling |
| 1, a single facet (issue / chamber / status / omnibus) | No bills match that filter | Try a different one, or clear it to see every bill |

"All of these filters" names the actual cause — the **intersection**. Not "your search" (points
at the query when the filter stack is usually the culprit), not "your filtered search"
(product-speak, names no cause), not "all of these search filters" ("search filters" is two
words doing one word's job, and the query *is* one of the chips). The 2+ subtitle says "filters"
plural on purpose: with several stacked, removing one often still returns zero, so a singular
instruction sets the user up to fail on the first try. The query heading takes
`overflow-wrap: anywhere` so a long search term cannot overflow the card.

With no filters, a zero count means the new Legislature has taken office (the first Monday
in January) before its first bill is filed, so there is nothing to clear: that state's pill
reads **"See {2025–26} bills"** and switches the Session menu to the previous Legislature's
regular session. It appears only when the previous Legislature's regular session is loaded;
otherwise the multi-filter wording stands. A failed first read shows “Couldn’t load bills” and **Try again**.
A failed update keeps the existing cards with “Couldn’t update bills”. Mark earlier
results as previous and keep paging unavailable until the new search succeeds. Only the
requested directory page’s own response can establish that it is out of range.

The button is the same **black pill labelled "Clear all"** as the chip row's, because it is the
same action and both are on screen at once (shape and label conventions:
`docs/design/design-principles.md` §2, The green visual system — Shape). No "Ask AI instead"
cross-sell — a failed keyword search routed into Ask could end in a refusal, which
`.claude/rules/grounded-answers.md` #2 forbids inviting.

## What this screen needs from the API ([#134](https://github.com/alethical-org/alethical/issues/134))

Three things `GET /api/v1/bills` provides exist for this screen, and each is still the thing
the screen depends on:
1. **Bill-number search** — `q` matches `file_type`+`file_number` / `bill_key`, not only
   the bill's text, as an *exclusive* ID lookup
   ([#569](https://github.com/alethical-org/alethical/pull/569)) — see the Filters table.
2. **Total result count** — the response carries `total`, for "312 bills" and "Page N of M".
3. **"Data as of" timestamp** — `data_as_of`, the latest succeeded
   `IngestionRun.finished_at`; it is what the results header's "as of {date}" prints (also
   used by the issue-scope answer's count header,
   `docs/product-onboarding/grounded-ask-spec.md` §9.6).

Everything else on this screen runs on the current API.

## Out of scope for this screen

- **Meaning-based search and natural-language questions — Grounded Ask's job, not this box.** The search box matches the *words* you type (now word-form- and typo-tolerant, [#573](https://github.com/alethical-org/alethical/issues/573)); finding bills by *concept* when the words differ (e.g. "school money" → a bill that says "fund") or answering a full question ("what bills help teachers?", "how did my rep vote on housing?") is `docs/product-onboarding/grounded-ask-spec.md` (§3.1 natural-language Ask box, §4.1 router intents). This is why there is deliberately no "Ask AI instead" cross-sell from a failed search (see Empty / no-results state above; `.claude/rules/grounded-answers.md` rule 2).
- Browse-by-policy-area **as a side rail** — permanently out of scope: [#130](https://github.com/alethical-org/alethical/issues/130) delivered the capability as the ISSUES pill section in the filter row instead, so the results column stays full-width (Page anatomy items 3 and 6).
- Author filter (data supports it; not built). The user-facing sort control **shipped** in [#610](https://github.com/alethical-org/alethical/issues/610) — see the Filters table above.
- Bill export.

## Aesthetic

Design against the **green / rounded / soft-shadow / bold-sans** direction
(final visual mockups in Claude Design).
Design intent and the visual/interaction/accessibility rules are in `docs/design/design-principles.md`;
`apps/frontend/src/theme/tokens.ts` + `theme/primitives.tsx` are the implemented styling source of
truth. The green token flip has **landed** (PR [#67](https://github.com/alethical-org/alethical/pull/67)),
so this screen is both designed and built against the green tokens/primitives.
