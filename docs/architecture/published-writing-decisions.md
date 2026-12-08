# Published writing — decisions

**Net:** Alethical publishes its own writing about the records it holds, and the decisions
governing that surface had been accumulating in GitHub issue comments, which
[`.claude/rules/workflow.md`](../../.claude/rules/workflow.md) rule 4 names as the wrong home for a
decision. This file is that home. It records what is settled, what is open, and what each
alternative lost on, so a build session reads decisions rather than a conversation.

This file declares no code, deliberately. It is a decisions record; the behaviour of what is built is
described in
[`docs/product-onboarding/campaign-money-section-guide.md`](../product-onboarding/campaign-money-section-guide.md),
which declares those files already. Declaring them twice would double the doc-sync burden on
every PR that touches them for no gain.

The product invariant that governs what a piece may **say** is
[`.claude/rules/grounded-answers.md`](../../.claude/rules/grounded-answers.md) rule 13. Nothing in
this file loosens it. Sequencing and open tasks live on
[issue 1752](https://github.com/alethical-org/alethical/issues/1752).

## 1. What we publish

Research and Guide are 2 traits, not 2 mutually exclusive kinds. §2.7 explains the distinction. Host-authored event announcements are a separate publishing category, governed by §2.16.

- **Research.** We add up the campaign-finance records we hold and publish what we found, signed
  and dated, with the arithmetic reproducible by a reader from the linked records. Rule 13 is the
  exception that permits this and the only place in the product where it is permitted. The
  long-form Research piece is _The Money Only Goes One Way_. The published Short post
  _2 records do not always mean 2 donations_ also carries Research and Guide traits.
  _Political donors appearing in both parties’ Minnesota caucus records_ and
  _What Minnesota’s records show about lobbyist contributions, 2015–2026_ are
  Short posts carrying the Research trait.
- **A guide.** One term explained in plain language. A guide concludes nothing, adds nothing up
  across members, and defines no classifications, so it sits under rules 1 to 12 like every other
  surface and needs no part of rule 13's exception. 5 long-form Guides are live, all posted 27 Aug
  2026 and all in the set "How the Money Works", in its reading order: _Who has to report their
  money_ at `/blog/guides/who-has-to-report-their-money`, _What the records name, and what they
  leave out_ at `/blog/guides/what-the-records-name`, _Why 2 official numbers can both be right_
  at `/blog/guides/why-2-official-numbers-can-both-be-right`, _Money spent without a campaign's
  say_ at `/blog/guides/money-spent-without-a-campaigns-say`, and _Why nobody can follow a
  dollar_ at `/blog/guides/why-nobody-can-follow-a-dollar`. That
  completes the 5 pieces [issue 1752](https://github.com/alethical-org/alethical/issues/1752)
  fixed for the set "How the Money Works", and closes what
  [issue 1771](https://github.com/alethical-org/alethical/issues/1771) raised: the set no longer
  has unwritten pieces waiting on an owner. Seven more guides are planned across other subjects,
  none of them started.

  **A guide is finished when it is live, not when its words merge.** The 3 pieces above were
  written on 27 Aug 2026 as manuscripts with no page, on the
  understanding that registration was somebody else's step. Nobody held that step, so 3,010 words
  of checked writing sat where no reader could reach them until it was noticed. From now on the
  writing and the registration land together: a piece's words, its entry in `PUBLISHED_RESEARCH`,
  its slug in the word-for-word check, its forward link paid if its own text promised one, and
  the page opened in a browser.

- **Both.** A piece may carry both traits. See §2.7, which is where the reader-facing label for
  that case is decided, and §2.8, which is why this is not hypothetical.

## 2. Settled decisions

Approved on 27 Aug 2026, except where a different date is given.

### Research & reports section name

The public section is named **Research & reports**. Its stable index remains `/blog`;
existing article, topic, guide, report, event and collection addresses stay valid. It is
the first row of the shared **More** menu (`docs/product-onboarding/site-navigation-guide.md`),
and return links to it read **Back to Research & reports**.

The index presents **Articles, Research reports, Debates and recordings, Guides** in
that order, in both visible and accessible reading order. Articles replaces the
reader-facing Short posts name, including collection titles, metadata, empty states
and return links; the internal `short-post` format and `/blog/short-posts` address
stay compatible. Contextual returns still name the actual originating collection.
Each article appears once in the index. Existing preview limits and guide-group
behavior remain: up to 3 items per collection, first guide group open.

The debate preview leads to the existing Forward Debate replay, showing its real
calendar date, district, host and Watch the debate action. Sources, disclosures,
article sharing and the distinction between published work and campaign services
remain intact. Presentation does not confer press credentials.

Supporting destination links use a neutral palette so the green section headings
lead: All articles, All reports, All debates and recordings, All guides, and Open
group page. Labels and their existing arrows are `#4b524b` at rest and after a
visit. Pointer hover at 768px and wider uses `#11150f` and underlines the whole
label, leaving its arrow undecorated; press uses that treatment at every width.
Keyboard focus retains the purple 2px outline and 2px offset. The 17px/600 type,
shared 19px arrow, 6px arrow gap, 44px targets and existing placement stay intact.
Open group page uses this treatment on both the index and Guides collection;
other links, green icons, headings and interaction colors keep their own treatment.

The homepage intro and a new Latest articles preview are **held for review**;
only shared-menu changes belong to this release. The pending proposal is retained
on [homepage review 410](https://github.com/alethical-org/alethical/issues/410).

### 2.1 Addresses carry the trait, and the `/blog` page lists everything

| address                 | what it is                                                                 |
| ----------------------- | -------------------------------------------------------------------------- |
| `/blog`                 | the `/blog` page: everything we publish, one combined listing              |
| `/blog/research/<name>` | one piece carrying the research trait, including a piece that also teaches |
| `/blog/guides/<name>`   | one piece carrying only the guide trait                                    |
| `/blog/sets/<name>`     | one set of pieces meant to be read together                                |

**A piece carrying both traits is addressed under `research`**, because rule 13 binds it in full and
the address then states which promises apply to the page. See §2.7.

**What flat lost on, twice.** A flat address with no folder word — `/blog/<name>` in today's
terms, written `/reports/<name>` at the time — was decided on 25 Aug 2026 and withdrawn on
26 Aug when both its grounds failed checking; the full record is
[`page-metadata-for-search-and-sharing-decisions.md`](page-metadata-for-search-and-sharing-decisions.md)
§20.6. It was proposed a second time on 27 Aug by the peer coding consultant, on the ground that a
piece carrying both traits should not have to pick a folder. That ground is answered rather than
denied: a both-traits piece is not ambiguous, because rule 13 governs it, so `research` in its path
is true. And the stability argument behind flat is answered by the same fact that killed flat the
first time: `vercel.json` keeps permanent forwards, so a piece that ever has to move survives the
move.

**One measured fact strengthens nested and was cited for flat.** Google stopped showing the folder
path in mobile search results entirely, in every language and region, in January 2025, and still
shows one on desktop where a page's own breadcrumb markup determines what it says
([Simplifying the visible URL element on mobile search results](https://developers.google.com/search/blog/2025/01/simplifying-breadcrumbs),
read 27 Aug 2026: "we're rolling out a change to no longer show breadcrumbs on mobile search results
in all languages and regions where Google Search is available (they continue to appear on desktop
search results)" and "we continue to support breadcrumb markup for use in desktop search results").
Flat's original ground was that a folder word becomes reader-visible text we cannot edit. That
ground is dead twice over.

### 2.2 A guide may exist outside every set

A set is a group of pieces written to be read together. A piece does not need one.

**Why.** Sets have no model in the code at all, so allowing this costs nothing today, and
forbidding it forces a fake set the first time a single standalone piece is worth writing. The
design already handles both cases: a card outside a set box carries its label, a row inside a set
box does not. §2.10 narrows what "outside a set box" means, because a heading can supply the word
instead.

### 2.3 A set names only its published pieces, never its unwritten ones

Approved on 27 Aug 2026. A set box on the `/blog` page lists the pieces that are
published and nothing else. It never lists a title a reader cannot open, and it carries no count
of how many pieces the set is eventually meant to hold.

**What the alternative was.** "How the Money Works" is planned as 5 pieces in a fixed reading
order, and 1 is written ([issue 1771](https://github.com/alethical-org/alethical/issues/1771)).
The box could have named all 5, with 4 unopenable.

**Why it lost.** [`.claude/rules/grounded-answers.md`](../../.claude/rules/grounded-answers.md)
rule 2 forbids naming an intent we cannot deliver, and it exists to stop us advertising an unbuilt
feature. A table of contents with 4 gaps is that same promise made about our writing schedule
instead. Naming all 5 would only be honest if each unwritten piece had a person and a date, which
is a commitment rather than a design choice, and none exists.

**What it costs, stated plainly.** A reader cannot discover that the set is meant to grow, so
nobody looks forward to piece 3. Reversible the moment owners and dates exist, by adding the
titles back.

**A set's own page follows the same rule.** `/blog/sets/<name>` lists its published pieces and
no others.

### 2.4 A set with no published pieces hides its box and keeps its page

On the `/blog` page, a set whose pieces are all unpublished shows no box. Its own
`/blog/sets/<name>` page stays reachable and stays served.

**What the drawn alternative lost on.** The design drew the empty box visible. A box with no rows
tells a reader nothing and reads as broken. Keeping the page reachable is what
[`page-metadata-for-search-and-sharing-decisions.md`](page-metadata-for-search-and-sharing-decisions.md)
§20.5 rule 1 requires of every piece anyway: reachable by an ordinary link, permanently, not only
while recent.

**This state is close to hypothetical.** Rule 13's publishing order puts a piece on the site the
day it posts and settles every disagreement by correcting its text, never by pulling it, so a set
only empties if we deliberately unpublish its last piece. Rule 13 does not say a piece can never be
withdrawn; it gives no procedure for doing so, which is why this is rare rather than impossible.

### 2.5 A set box shows from the first published piece, and starting one commits us to the next

Approved on 27 Aug 2026: a set box signals a growing set from its first published piece.

**The rule.** A set holding 1 published piece shows its box, drawn exactly as a box holding many:
the summary, the meta line, the rule above the rows, the fold control, and 1 row. Nothing is
stripped at 1 piece.

**Why, and this is the part that matters.** Starting a box is a statement that more is coming
shortly. So the box is not a container asserting pieces a reader cannot see; it is a declaration of
intent, and we only open one when that intent is real. Read this beside §2.3: the box never _names_
an unwritten piece, so nothing is promised that a reader could try to open. What its existence says
is that the set is live and growing.

**The consequence to apply before any set ships with 1 piece.** Under this rule the box is
conditional on the next piece actually being close. Deciding it is an editorial call about the
writing schedule, not a design question.

**Spent for "How the Money Works", 27 Aug 2026.** That set had 1 published piece and
[issue 1771](https://github.com/alethical-org/alethical/issues/1771) recorded that pieces 2 onward
had no owner and no dates, so its box was correct to build and not yet correct to show. Piece 2
posted the same day, so the set has 2 published pieces and its box now shows with 2 rows. The
1-piece state is still the ratified design and is still what a new set opens with; it is simply
not the state this set is in.

**Why a set box appears at 1 piece.** A 1-piece box repeats its row’s reading time
and offers a collapse control for a single line. Alethical accepts that repetition
to signal a growing set from the first published piece. A plain card at 1 piece
and a box from 2 pieces would save repeated controls but introduce a visual
transition at the second piece.

**What it costs.** A reader meeting a 1-row box sees 4 pieces of furniture that carry no
information beyond the row itself. The box is also a promise about our writing schedule that no
individual title backs, so a set left at 1 piece for months makes the signal false without any
sentence being wrong.

### 2.6 A person authors every term link; software only proposes candidates

Each jargon term is defined in exactly 1 piece. Where that term appears in another piece, the
appearance may link to the piece that owns it. **A person decides each link.** Software's only role
is producing a list of candidate appearances for that person to accept or reject.

**Why automatic matching loses.** The linking rules already settled on
[issue 1752](https://github.com/alethical-org/alethical/issues/1752) require judgements a matcher
cannot make:

- Link on **first use only**, once per paragraph.
- **Never link a phrase whose wording is unsettled**, such as a figure queued for a correction.
- **Only link to what exists** — a forward link goes in when its destination posts, not before.

And a matcher would link terms inside quotations from Minnesota statutes, which puts our own
explanation inside the state's words.

### 2.7 The words are **Research** and **Guide**, for readers and in the code both

One vocabulary, no mapping layer: a reader sees "Research" or "Guide", and the code says `research`
and `guide`.

**Why not bare "Report" as an article kind.** Minnesota's Campaign Finance Board calls a campaign's
filed disclosure document a report, and **21 distinct reader-facing strings** in
`apps/frontend/src/lib/committeeMoney.ts` alone use the word for that document, including a counter
rendering "16 reports filed" and an ordering line reading "by the period each report covers".
Counted 27 Aug 2026, before the 13 September helper split into `committeeMoney.ts`,
`committeePaymentsPage.ts` and `committeeMoneyShared.ts`; the count describes the
original file, and every one of the 21 is about filing to the Board. Renaming a public record to
free the word is not available, so our own writing is the half that moves.

**The long-form section is `RESEARCH REPORTS` (27 Sep 2026).** The green headings distinguish longer research from short posts. The `/blog` section heading uses the qualified phrase, while individual article labels remain `RESEARCH` or `GUIDE`. `SHORT POSTS` stays broad enough for either trait; it does not become `SHORT RESEARCH POSTS`. This changes the section heading, not article kinds, addresses or source rules. The qualification distinguishes Alethical's writing from filed Board reports.

**Why "Guide" rather than "Explainer".** "Explainer" names a publishing format; "Guide" states the
help on offer. Both are honest, and the reader-facing test is which one a person clicks when
looking for help, not which is more precise.

**Why this session's objection to "Guide" was withdrawn.** It argued that 13 internal engineering
documents named `*-guide.md` under `docs/product-onboarding/` give the word a second meaning.
[`.claude/rules/workflow.md`](../../.claude/rules/workflow.md) rule 7 requires names a newcomer can
guess and bans metaphors; it nowhere requires one globally unique meaning per word. Those 13 files
are correctly named in their own setting and no reader ever sees them. Objection dropped.

**Why one vocabulary is used in reader-facing labels and code.** A translation
between separate internal and reader-facing words would add a mapping every future
code reader must retain. Here, the internal word can be the reader’s word.
[`.claude/rules/grounded-answers.md`](../../.claude/rules/grounded-answers.md) rule 3
remains a distinct exception: reader-facing “author” and the model’s
`SponsorshipRole.sponsor` (`alethical/db/models.py:100`) describe genuinely different
roles, rather than 2 names for the same writing trait.

**A piece carrying both traits shows one label: Research.** Rule 13 makes research the stricter
class, and a piece that adds figures up across members must obey rule 13 in full whatever else it
does. Two labels would tell a reader that 2 sets of promises apply when only the stricter one
governs. Internally it carries both traits, so it can be found as either.

### 2.8 The both-traits case is real, and was measured before it was designed for

The peer coding consultant proposed classifying every planned piece with 2 questions: does it draw
conclusions, and does it teach 1 concept. Run against the 13 pieces in
[issue 1752](https://github.com/alethical-org/alethical/issues/1752) on 27 Aug 2026:

- The 1 live piece, _The Money Only Goes One Way_, is research only.
- 11 of the 12 planned guides are guides only.
- **Planned guide 2, "The money with no donor named", carries both.** Its outline states the
  unnamed money "was 36.5% of the money in 2024 and 41.3% in 2025 across sitting legislators'
  accounts". Adding a figure up across members is rule 13's first special permission, so this
  piece needs rule 13 and every condition attached to it.
- **Planned guide 9, "Independent spending", is arguable.** Its outline states "more than half of
  it attacks rather than supports", which is a share across the whole independent-spending dataset
  rather than across members. Classified when it is written, not now.

**That one is now written, classified guide only, and its outline claim turned out to be false as
worded.** It became the independent-spending half of _Money spent without a campaign's say_
([`docs/published-writing/money-spent-without-a-campaigns-say.md`](../published-writing/money-spent-without-a-campaigns-say.md)).
Measured on the Board's own "Itemized independent expenditures of over $200 - All" download,
counted as served on 27 Aug 2026: **31,718 of the 41,130 rows are marked For and 9,412 are marked
Against**, so by payment count 77% support rather than attack. By dollars the outline is right,
$96,547,924.18 of $178,579,449.67 sitting on rows marked Against, 54.1%. The 2 answers point
opposite ways, and the outline named neither measure.

**So the classification splits along the same line.** A **count of rows in a published download**
is a fact about the download, names nobody and sums no member's money, which is the ground §2.6's
sibling pieces already ship on: _What the records name, and what they leave out_ prints 583,152 and
337,888 as a guide. A **sum of dollars across every spender and every affected committee in the
file** is rule 13's first special permission. The guide therefore prints the row counts, prints no
dollar total, and tells the reader in its own words that a count of payments is not a count of
money and that the amounts are in the same file. The dollar split is available to a signed research
piece and belongs to nothing else.

So the both-traits case is present in our own plan today. That is the whole reason §2.7 needed a
label rule for it and §2.1 needed an address rule for it.

### 2.9 The order the rename runs in

**Ran 27 Aug 2026.** The reader-facing words, the internal names, the addresses and the permanent
forwards all shipped in one pull request; the 4 fields in §4 did not, and stay on
[issue 1752](https://github.com/alethical-org/alethical/issues/1752).

1. Let the 2 in-flight branches on the report page and the `/read` page's predecessor land on
   `main`.
2. Pause new edits to those 2 files for the length of the rename.
3. One owner performs the rename from the combined `main`, in one pass.
4. Move the live address once, with every permanent forward in the same release, direct and with no
   intermediate hop:
   `/reports/the-money-only-goes-one-way` to `/reading/research/the-money-only-goes-one-way`.

**It moved a second time the same day**, to `/read/research/the-money-only-goes-one-way`, when the August ruling
in §2.13 settled the bar's word as Read; §2.15 supplies its current Blog name. The 2 moves make 3 generations of address, and the rule the sequence exists
to protect is what stops that compounding: every retired address forwards to its FINAL destination in
1 hop, never through the address in between. The August release carried 7 permanent forwards; §2.15 governs their current destinations.

Sequence recommended by the peer coding consultant on 27 Aug 2026 and adopted. Its purpose is
[`.claude/rules/workflow.md`](../../.claude/rules/workflow.md)'s prohibition on landing work under
another session's feet, not tidiness.

### 2.10 A card carries its kind word only where no heading supplies one

Approved on 27 Aug 2026 as a narrower replacement for §2.2's wording.

**The rule.** A card carries its visible kind word where readers need it to tell mixed kinds
apart. Under `GUIDES` or `RESEARCH REPORTS` on `/blog`, the heading supplies the word. Short post rows
on `/blog` and cards on `/blog/short-posts` also omit the visible word; each keeps a hidden
`Research: ` or `Guide: ` before its metadata for screen readers. Cards on
`/blog/topics/<topic>` keep the visible kind because a topic mixes kinds. A card also prints
the word on the home page, in a search result, and in a related-piece list when needed.

**Why the word depends on context.** Always labelling cards outside set boxes
would repeat “Guide” beneath the `GUIDES` heading on `/blog`. The approved
context-dependent wording avoids that repetition while retaining labels where
a mixed list needs them.

**What it costs.** The word a reader sees now depends on context rather than on the piece, so a
card component needs to know whether a heading sits above it. That is a small amount of wiring and
1 more state to get wrong.

### 2.11 The `/blog` page groups writing, with topic destinations alongside

Approved on 27 Aug 2026, with the long-form heading clarified on 27 Sep 2026.
`RESEARCH REPORTS` sits above `SHORT POSTS`, then `GUIDES`.

**The approved order overrides the drawing on this point only.** The accepted handoff puts `GUIDES`
first; the approved order puts Research first. Research is what Alethical
publishes in its own name and the reason the section exists, so it leads. A guide teaches a term a
research piece raised, which makes it the support rather than the headline. Treat any drawing showing
`GUIDES` first as superseded on this one point and nothing else.

**Tradeoff of grouping by format.** Readers may arrive with a subject in mind
rather than a writing format. Replacing format groups with subject groups
would change the product’s organization and requires separate approval.

**Why it is not acted on yet.** Two reasons, neither of them disagreement. At 2 published pieces
there is nothing for a subject grouping to group. And a subject grouping needs a subject on every
piece, which is a field no piece carries and nobody has designed; it would join the 4 unbuilt fields
in §4 rather than replacing any of them.

**When to revisit.** At 4 sets or a dozen research pieces, which is the state Design's own full
drawing shows. That is the point where a reader scanning for a subject has to read past most of the
page to find it.

**What it costs to wait.** If the answer turns out to be subject grouping, the page is restructured
after readers have learned the current shape, and any inbound link to a heading anchor breaks.

**Updated 26 Sep 2026.** §7 adds controlled subjects to every currently published piece and
settles topic destinations. The approved screen build follows this order: Research, Short posts, then Guides.
The first heading became `RESEARCH REPORTS` on 27 Sep 2026, without changing this order.
The newest 3 Short posts share one box of rows with hidden kind labels and separate topic links. This
group stays hidden until an article is published. Topic destinations show only each entry’s other
topics, since the heading already names the current topic.

### 2.12 A piece's number in its set never reaches a reader

Approved on 27 Aug 2026. No reader-facing surface prints a piece's position in its set. Not
"piece 1", not "piece 1 of 5", not "1st", and not a numbered row inside a set box. The set's name
alone is what a reader is told.

**Why.** A number is how we talk about the work internally, in this file and on
[issue 1752](https://github.com/alethical-org/alethical/issues/1752). To a reader it answers a
question nobody asked and raises one we do not want to answer: if this is piece 1, how many are
there, and where are the rest. §2.3 already forbids naming an unwritten piece; a number implies the
whole run of them without naming any.

**Where it applies.** Every surface, not a list: a piece's own page, its masthead, a card on the
`/blog` page, a row inside a set box, a share preview, a search result.

**This is the second narrowing of the same line in one day.** The guide's position line began as
"How the Money Works, piece 1 of 5", lost "of 5" under §2.3 on the ground that the set's size was a
promise, then lost "piece 1" under this ruling on the ground that any number is internal. Both
narrowings point the same way and the second supersedes the first, so the reader-facing form is the
set's name and nothing else.

**What it costs.** A reader arriving at the middle of a set cannot tell where they are in the
reading order from the piece itself. The order lives on the set's own page, where the pieces are
listed in it.

### 2.13 The bar says **Blog**, one item with no dropdown, and the addresses match it

The single destination was approved on 27 Aug 2026; its current name and addresses follow §2.15.

**The rule.** The top bar's Blog item follows Money and Search. It is a destination, not a
dropdown: one bar item on a computer with no panel behind it, and one row in the phone drawer with no
heading over it. Every address takes the same word — `/blog`, `/blog/research/<name>`,
`/blog/guides/<name>`, `/blog/sets/<name>`. The visually hidden page heading on `/blog` is also **Blog**; the visible opening explains the subjects. The screen remains `ReadScreen.tsx`, the route remains `Read`, and the registry item's id remains `read`; these implementation names do not appear as the section name to readers.

**Why the group went.** It held exactly 1 child, labelled "Campaign money". So the bar drew a
dropdown containing a single item and the phone drawer drew a heading over a single row, which is
furniture with nothing to disclose. Everything we publish sits on the one `/blog` page, and a new set
adds a box to that page rather than a row to the bar, so the group had no growth path either. The
20 Aug 2026 reasoning that kept it — the child named a subject the header did not — is superseded:
the header is now the reader-facing word, and the child is gone.

**What the reader gains, and it is the point.** One tap instead of two on a phone, and the bar's
Blog item names a destination rather than a container. A reader looking for our writing reads
one word and arrives.

**What it costs, stated plainly.** A third generation of address, so every link anyone has shared
since 20 Aug 2026 now relies on a permanent forward. Two of those addresses were public: the
research piece at `/reading/research/the-money-only-goes-one-way` from the morning of 27 Aug 2026
and the guide at `/reading/guides/who-has-to-report-their-money` from that evening. Both keep
working indefinitely, and §2.9 records the rule that keeps the chain from compounding.

**The bar's own item is not marked by chrome, it is marked by ARIA.** The nav had no
`aria-current="page"` anywhere, while 4 other surfaces in the app mark their current thing. The row
whose link is the page being viewed now carries it, at both bands. A dropdown trigger never does: a
trigger opens a panel and is not a page, so on `/money` the direct Money navigation link is
marked and the Search trigger is not.

**In the phone drawer the Blog row is drawn at top level, not as another group row.** Approved on
27 Aug 2026, correcting a first build that drew it plain. The row is 60px tall with a 1px
rule above and below (`alpha.ink10`), its label at 25px in the same weight as a group's rows, its
NEW chip beside the label, and a drawn right arrow at the far end in the muted ink. The whole band
between the 2 rules is the tap target.

**Why the plain row lost.** The nav's job is to show the shape of the site. A row identical to
Search's children tells a phone reader that Blog is one of them, when it is a top-level destination;
the rules and the extra height are what say it sits at the top level. Money uses the same direct-row
treatment, with the full current order owned by [site-navigation-guide.md](../product-onboarding/site-navigation-guide.md). Design drew it this
way and argued for it; the first build drew it plain because the brief it was given put drawer
geometry out of scope, and the brief was what was wrong.

**Still no heading over it.** A `BLOG` eyebrow would repeat its own child 14px below it, which is
the stutter that collapsing the group removed. The arrow is what explains the missing heading:
nothing else in the drawer has one, and a destination has no children to label.

**The arrow is a drawn path and is hidden from a screen reader.** Drawn, because Libre Franklin
carries no right-arrow glyph and a typed arrow renders as a missing character — the same reason
every other arrow on the site is drawn (`ArrowRight` in
`apps/frontend/src/components/icons.tsx`). Hidden, because the row's own words already say where it
goes and `aria-current` already says whether you are there.

### 2.14 We keep our own copy of every source a published piece cites

**Settled 28 Aug 2026.** A sources block promises a reader they can go and check the record. That
promise now rests on our own copy as well as Minnesota's, because Minnesota's copy can change or
disappear with nothing looking wrong. Twice on 27 Aug 2026: a handbook was replaced in place 4
hours after a guide quoting it posted, and 2 quoted sentences vanished
([issue 1798](https://github.com/alethical-org/alethical/issues/1798)); and the lobbying page behind
our largest published figure began answering HTTP 200 with a page reading that it is not available
([issue 1802](https://github.com/alethical-org/alethical/issues/1802)).

Where the copies live, how a soft failure is told from a real document, what a client-rendered
viewer's copy does and does not preserve, and the byte-stability measurement behind the weekly
comparison are all in
[`campaign-finance-system-design.md`](campaign-finance-system-design.md) §4.6 (our own copy of every
source our published writing cites). Two decisions belong here rather than there, because they are
about the writing:

**Only what a reader can click is archived.** The 4 `github.com` addresses in the pieces sit in the
source files' own comments to the next builder. They are our own issues and pull requests, not a
record a figure rests on.

**A published piece gains nothing a reader sees.** No archived-copy link, no "we hold a copy" badge,
no change to any piece's text. The archive is evidence we can produce when asked, and rule 13 puts
any change to a posted piece with the Alethical team.

### 2.15 The section is Blog and its permanent addresses start with `/blog`

The section name in this historical decision is superseded by [Research & reports section name](#research--reports-section-name). Its permanent `/blog` addresses remain in force.

Approved on 30 Sep 2026: Blog is the permanent section name in navigation,
addresses and all related references, replacing Read.

**Blog** is the public section name in the top bar, phone drawer, browser titles,
page headings, return links and accessibility labels. Its combined listing is `/blog`.
Research, Guides, Short posts, topics and reading sets keep their existing kinds,
content, ordering and folder structure beneath `/blog`. “Read” remains an ordinary
verb in article copy, and “Related reading” remains the name of related-article links.

Every retired `/read` address permanently forwards straight to its matching `/blog`
address, including articles, collections, topics and sets, with valid query choices
and article anchors retained. Older `/reading`, `/reports` and `/money/reports`
forwards also target `/blog` directly, keeping every retired address to 1 hop.
Their existing restrictions still apply: the older flat report addresses represent
research, never a guide that did not exist there.

Canonical addresses, sitemap entries, newly generated emails, shared links and
article navigation use `/blog`. Previously sent emails and saved `/read` links
remain usable through the permanent forwards. The section rename does not change
publication dates, accuracy-review dates, claims, evidence or article publication holds.

### 2.16 Events reuse the Blog design and retain a permanent address

**Post-event article, 19 October 2026:** The Forward Debate uses the same permanent
address with the heading “The Forward Debate”. The browser/search title is
“Trent Dilks & Aaron Brutger: The Forward Debate | Alethical”. A factual introduction
names the district, venue, city and event date. This replay edition's date line is
“Published October 19, 2026”; article publication metadata uses the same date. The introduction already supplies
October 15, so the date line does not repeat it. Preserve October 7 as the original
announcement's publication date and October 15 in Event structured data and historical
content. A later distinct update date may appear when useful; omit a same-day update.
This change applies to The Forward Debate replay, not generic event announcements.
Existing PDF materials and
comments remain. Preserve the original announcement and flyer inside an expandable
section; this supersedes the flyer-first presentation for this event.

The approved replay invitation sits after the recording and before Topics. It reads
“Want a debate in your community?” with 1 “Contact Alethical” link to
`https://www.alethical.com/about/contact?purpose=host-debate` in the same tab, with no supporting sentence.
The approved Claude Design treatment is black `#11150f`, with a white heading,
green Alethical symbol and green contact link. Do not use a white card. Keep the
invitation out of the historical announcement and illustrative sample. The known
hosting purpose fills an editable “Host a debate” subject and a community request,
using trusted local copy. Account email fills separately for signed-in readers;
existing drafts and deliberately cleared fields remain intact within the same account.
Confirmed sign-out or account changes discard the prior account’s full contact draft,
including while the form is closed. Only Send message
submits the form. Generic contact links and article-correction links retain their
own behavior.

The replay order is recording, hosting invitation, Debate materials, then Topics.
The PDF materials appear once with their existing link wording and destinations.

Replay Topics retain chronological timestamp/title links and ordered-list semantics,
without visible ordinal numbers. Keep the existing link targets and keyboard behavior;
this treatment does not apply to other ordered article lists.

Show only available content. Add the recording, topics and transcript independently
from accepted final assets, without empty sections, preparation notices, a private
banner or video/transcript download offers. The standard YouTube player appears
prominently in initial HTML when supplied, without requiring a click to create it
or starting playback automatically. The YouTube fallback link and duration row
has 16px above it, matching the event flyer-link spacing. Topic links and copyable
transcript times use one chapter source and a bare canonical article address.
The complete accepted reading edition
is readable in initial HTML; missing video must not create broken timestamp links.

Reading transcripts for event and ordinary posts omit standalone thanks, routine
turn-taking and schedule prompts, and isolated fragments with no recoverable statement
in the supplied text. Exclusions are explicit whole-turn decisions recorded by supplied
final-edition timestamp (the time in the public video) and reason, not filters based on
length or speaker certainty. Retain
substantive claims, questions, answers, qualifications, disagreement, meaningful assent
and clarification regardless of length. Unknown content is not declared meaningless.
Do not delete words inside a substantive turn. Keep retained text, paragraphs, speaker
labels, uncertainty marks and timestamps verbatim. Preserve original source transcripts,
recordings and captions internally. Label an edited reading edition “Edited transcript”;
an unabridged edition remains “Full transcript”.

The Forward Debate reading edition retains 88 of 100 supplied turns. Its 12 omissions
and reasons are recorded in
`apps/frontend/src/lib/eventReplayData/forwardDebate2026ReadingEdition.ts`.
The question at 3954.78 seconds that elicits clarification and the substantive soil
remark at 6769.98 seconds remain, including their uncertain speaker labels.
A specific editorial exception removes the exact opening sentence recorded in
`forwardDebateOpeningSentenceOmission` at public-video time 5.8 seconds; the rest of
that turn remains verbatim. This exception does not authorize general deletion
inside substantive turns.

Machine text preserves uncertain words as “[unclear]” and uncertain speakers as
“[speaker uncertain]”, with timestamps. The transcript notice is:
“Uncertain words and speakers are marked.” Public copy preserves meaningful
uncertainty and omits internal checking commentary. The actual checking history
remains in internal records. No required listening task or listening publication
gate applies.
Uncertain passages must not become factual summaries, chapter premises or quotations.
Video search details and the video sitemap require actual publication time, thumbnail
and duration. Search appearance is not guaranteed. Real media playback, caption,
seeking and responsive checks remain necessary when assets arrive.

**Republication approved, 15 October 2026:** Candidate approval is confirmed for
`Phone promo v2.png`; publication of the revised first-debate article is authorized.
This clears the 7 October hold. Keep the original publication date and show the
15 October update separately. The article, collection, current flyer, Blog links,
sitemap entries and comment eligibility are public again.

Approved on 7 October 2026. The `/blog` page includes an `EVENTS` group
using the existing section heading, box, row, type and responsive spacing patterns.
The group links to `/blog/events`; each announcement has its own address below it.
Existing Research reports, Short posts and Guides keep their relative order.

**Event introductions, 19 October 2026:** `/blog` now places Events first, above
Research reports, Short posts and Guides, including its initial HTML. Both
`/blog` and `/blog/events` use separate clickable event cards with the existing
white-card hover and whole-card keyboard focus treatment. Each card has 1 title
link covering its full area, without another keyboard stop. Introductory cards
show only the calendar date, such as “October 15, 2026”, without “Past event”, a
weekday or a time. The original announcement retains its full date/time and
ended-event RSVP behavior.
The completed Forward Debate replay's introductory cards also omit the venue, city
and free-admission line; attendance logistics remain on upcoming-event cards and
in detailed announcements. The replay's publication date is unchanged.

The first announcement is The Forward Debate at `/blog/events/forward-debate-2026`.
The supplied flyer appears before the article text, with its content unchanged.
The revised flyer and article identify Trent Dilks as “DFL-endorsed candidate” and Aaron Brutger as “Republican-endorsed write-in candidate”. Jared Gapinski is separately “Also invited”, Senate Republican primary winner. These revised labels supersede the 7 October wording. The article includes the confirmed event time,
venue, free admission and the registration link `https://luma.com/3w69g6dw`.
**Forward Coalition branding approved, 19 October 2026:** Every Alethical blog
post related to Minnesota Forward Together / Forward Coalition, including its
candidates and events, displays the supplied Minnesota Forward Together logo near
the article title. The Forward Debate places it directly above the title, outside
the expandable announcement, so it stays visible. Link the logo to
`https://forwardcoalition.com/candidates`. Reuse `/services-coalition.webp`, preserve
its proportions and wording, and show it once rather than repeating it inside the
announcement. This supersedes the closing-logo placement. Keep the normal Alethical
site header; do not add a duplicate Alethical home link beside the coalition logo.
The coalition link does not assert an additional endorsement or co-host relationship.

The event registry supplies the collection, article, initial HTML, metadata and
sitemap. The page remains available after the end time, labelled as ended, without
an active registration invitation or registration offer in structured data.
A recap, recording or photos require actual supplied material; none is implied.
Host announcements do not acquire Research or Guide traits, findings, research
authorship claims or a research source-verification badge. Default reader comments apply to individual event articles too. All event promotions omit the standard AI notice, under the 7 October 2026 decision. Factual event details still require checking.
The supplied `SD13_Candidate_Guide.pdf` and
`Alethical_SD13_Money_Report_2026-10-15.pdf` are easy downloads near the
article introduction. Their distinct descriptive links retain “(PDF)” without file sizes.
Event summaries, time labels and supporting links follow
[design-principles.md: event announcement summaries and supporting links](../design/design-principles.md#event-announcement-summaries-and-supporting-links).
The Forward Debate summary is “Hear Minnesota Senate District 13 candidates discuss
their views and priorities at Alethical’s first public debate.” Its October 15 time
is displayed as “6–8 PM CDT”, matching the saved UTC−05:00 start and end times.
The author-approved correction is limited to changing “5.3 times” to “4.9 times” in the
downloadable Money Report ($72,840 / $14,936 = 4.88). Preserve the source original
and all other report content; the Candidate Guide stays unchanged. Downloads remain available after the event ends.
A supplied report is not a newly checked research claim; corrections follow the
existing author-directed research correction process.

Event article identities join the generated server eligibility registry; collection
pages remain comment-free.

**Event sharing and replay link, 20 October 2026:** The consolidated
`Blog event hosting invitation.dc.html` is approved for implementation. Public
event articles use the shared Share control beside their publication date,
wrapping below it at narrow widths or with enlarged text. The Forward Debate
panel says “Share this post”, identifies “The Forward Debate”, omits an empty
description and shares `https://www.alethical.com/blog/events/forward-debate-2026`
without a query, fragment or playback time. Transcript Copy link actions retain
their own timestamps. Opening and closing Share must preserve the existing player.
Its always-visible original-video link says “On YouTube”, followed by the duration,
with the existing 16px gap below the player. This wording is case-specific.
The event-card title consultation is separate and does not change its treatment.

Search and sharing behavior is owned by
[page-metadata-for-search-and-sharing-decisions.md §30](page-metadata-for-search-and-sharing-decisions.md#30-event-announcements-are-discoverable-from-their-first-response).

### 2.17 Recording links, chapters and event summaries follow the reader's task

Approved on 20 October 2026 for future recording posts and event summaries:

- When a recording has supporting guides, reports or slides, show their links once
  near the video and before long topic or transcript sections. Readers can reach
  the useful supporting material before starting a long read. The Forward Debate's
  exact position below its hosting invitation remains specific to §2.16.
- Keep a visible link to watch on the original video site below the embedded player,
  with clear space using the approved spacing treatment. The Forward Debate's
  16px gap is its approved treatment, not a universal measurement.
- Timestamp-and-title video chapter lists omit extra visible ordinal numbers.
  Preserve chronological order, accessible list structure, keyboard navigation
  and working time links. Numbered instructions and other ordered article content
  retain meaningful numbering.
- Upcoming-event summaries help readers attend. Summaries for an available replay
  help readers watch or read and omit spent attendance logistics, such as free
  admission. Keep useful event history in the full article and retain meaningful
  cancellation, postponement and availability information. A past event date alone
  does not establish that a replay is available.

These rules extend the reusable parts of the Forward Debate decisions. They do
not prescribe its invitation, wording, exact section order or spacing for other
posts, and do not authorize an unrelated sitewide redesign.

### 2.18 Public blog posts include sharing; assess other surfaces proactively

Every public blog post includes a visible
Share button, including Research reports, Guides, Short posts, events and recordings.
Before designing, reviewing or building another public surface, assess whether
sharing its content helps readers and propose a Share action where useful.

Reuse the approved shared Share control, placement and interaction treatment.
The article control stays right-aligned with metadata where both fit, with the
approved narrow-screen wrapping, a bottom sheet below 1100px and a window-bounded
desktop popover. Share a stable public address and accurate identifying text;
exclude private account data and temporary state. Preserve the existing access
boundaries for private drafts and restricted content.

Include sharing in the upfront brief and acceptance checks: discoverability,
keyboard and touch use, panel placement, copy success and failure, available
destinations and the actual shared address. Keep Design and coding rules aligned.
This rule does not authorize unrelated sitewide changes or bypass a requested
design approval. The Forward Debate treatment is approved as recorded in §2.16.

## 3. Open decisions

**What a reader sees when our copy and Minnesota's disagree.** Today the disagreement is reported to
the team and nothing on any published page changes. The options — a dated note on the piece, a link
to our copy beside the source link, a correction, or nothing at all — are laid out on
[issue 1798](https://github.com/alethical-org/alethical/issues/1798) for the team to settle. The
weekly check runs and reports either way, so nothing waits on this.

§2.3, §2.5, §2.7, §2.10, §2.11, §2.12 and §2.13 all closed on 27 Aug 2026, and §2.14 on 28 Aug 2026.

## 4. The 4 fields the design reads off a piece

**All 4 are implemented**, on the guide page at
`/blog/guides/who-has-to-report-their-money` and the groups on the `/blog` page. They live on
`ResearchPiece` in `apps/frontend/src/lib/research.ts`.

1. **Two trait flags on a piece** (`traits: { research, guide }`), not 1 kind. A single-value `kind`
   field would make the both-traits case in §2.8 impossible to express. The label a reader sees is
   derived, never stored, per §2.7: `pieceKindLabel` returns Research when the research trait is
   present and Guide otherwise, and `pieceAddressFolder` is the single place that turns the same
   flags into the piece's folder, so a piece has exactly 1 address and the router rejects the other
   one.
2. **Set membership and position** (`set: { name, position }`), optional per §2.2. The position
   orders a set and is printed nowhere a reader can see, per §2.12; the set's name is all a reader is
   told, and it is not a link while `/blog/sets/<name>` does not exist.
3. **Reading time**, computed by `pieceReadingMinutes` from the piece's own stored words at 200 words
   a minute, rounded to whole minutes and never below 1. Never typed. It appears on a guide's
   masthead and on a guide's card; a research piece's masthead stays at its 2 dates and nothing else,
   which rule 13's publishing order point 8 requires.
4. **A "checked" date** (`checkedOn`), distinct from the publication date. Settled 26 Aug 2026: a
   piece reads "Written August 2026" until someone re-checks it and "Checked March 2027" from then
   on, same slot, one word swapped.

   **The last clause of that settlement, that a listing row carries no date either way, was
   superseded on 27 Aug 2026 by the approved `/read` build handoff.** A card
   now carries its reading time and then its date, on both kinds: `7 MIN · PUBLISHED AUG 20, 2026`
   for a research piece and `5 MIN · WRITTEN AUGUST 2026` for a guide. The reason the 26 Aug
   settlement gave for dropping the date was staleness reading worst on a listing row, and the
   one-word swap it introduced in the same breath is the answer to it: re-checking a guide moves its
   card's date forward, so staying accurate makes a piece read as current rather than old. The
   handoff's own reason is different and also holds: every card in a column has to be one shape,
   because a column that changes shape per kind reads as 2 columns.

   **A row inside a set box still carries no date**, and no kind word and no number either. That is
   where "no date on a listing row" now lives, and it is not a compromise: the set box says the kind
   once for the whole set on its meta line, and a date on a row would be the third repeated thing in
   a list whose job is to be scanned.

**The set box and its fold control shipped 27 Aug 2026**, in the change that posted the set's
second guide. The box is `apps/frontend/src/components/read/SetBox.tsx`; the count and the total
minutes are computed from its published rows by `setMetaLine` and `setReadingMinutes`, so neither
can drift from the list underneath them, and a set's slug is computed from its name by the same rule
a section heading uses rather than stored as a fourth field.

The fold control is hand-built, and deliberately so: React Native's web renderer makes its own
elements, and the app has no disclosure or accordion component, so there is no browser default to
inherit. The 3 halves that are invisible when dropped are pinned by
`apps/frontend/src/components/read/__tests__/SetBox.test.ts`: the button sits inside its `h3`
rather than the other way round, `aria-controls` points at a list element that stays in the document
while the box is shut, and the chevron is hidden from assistive technology.

**What is still unbuilt:** a set's own page at `/blog/sets/<name>`, and the "All of <set name>"
link Design gives a box at 6 published pieces. Tracked on
[issue 1752](https://github.com/alethical-org/alethical/issues/1752).

**One naming debt this change created and deliberately did not clear.** The container concept is a
**piece**, and the code still says `research` for it: the type is `ResearchPiece`, the registry is
`PUBLISHED_RESEARCH`, the file is `lib/research.ts` and the screen is `ResearchScreen.tsx`, all of
which now hold and draw a guide as well. Every symbol added by this change says `piece` instead. The
rename touches 66 references across 13 files and was left out so the change that adds guides stays
reviewable; it is recorded on
[issue 1752](https://github.com/alethical-org/alethical/issues/1752).

## 5. Naming debt to clear with the rename

Two items, both rode with §2.8's rename so the files were swept once. **Both are cleared, 27 Aug
2026**; what each one was, and where it went, is below.

- **"Shelf"** for the `/blog` page broke
  [`.claude/rules/workflow.md`](../../.claude/rules/workflow.md) rule 7, which requires literal
  names a newcomer can guess and bans metaphors. It arrived in a design bundle and had spread into
  `MoneyReportsShelfScreen.tsx`, its exported screen and route, 4 code comments, the navigation
  note at `apps/frontend/src/navigation/ia.ts`, and rule 13's own text. Replacement, now shipped:
  **the `/blog` page**, named by its address, under the standing address-based naming convention. The screen is `ReadScreen.tsx`, its route is `Read`, and the word "shelf" appears
  nowhere in the frontend or the API. (The screen and route were `ReadingScreen.tsx` and `Reading`
  for the few hours between that rename and §2.13.)
- **`explainer`** as the internal word for the guide trait, in this repo's issues, design notes and
  any code that reaches for it. Replacement: `guide`, per §2.7. Nothing is built for that trait, so
  this cost nothing beyond prose, and the prose is done: the folder-word table in
  [`page-metadata-for-search-and-sharing-decisions.md`](page-metadata-for-search-and-sharing-decisions.md)
  §20.6 and its §21 both say `guide` now. Two `explainer` uses are deliberately left: the mentions in
  this section, which are the record of what was renamed, and `styles.explainer` in 2 screens, which
  names a block of explanatory copy and has nothing to do with the guide trait.

## 6. How we would learn the label choice was wrong

The peer coding consultant proposed 5 falsification tests, every one requiring 20 to 30 first-time
readers. **Alethical has no reader-testing setup and no approved budget for one**, so those tests
are not a plan we can run and are not adopted as one. What we can measure without one:

- Which section a person lands on from a search engine, per address folder, which §2.1's nested
  scheme makes readable directly.
- Whether any published piece ever needs its address moved because its traits changed. §2.8 makes
  the both-traits case detectable at authoring time, so a move after publication is the signal
  that §2.1 chose wrong.

## 7. Short posts from checked social material

This format was approved on 25 Sep 2026. [Issue 2377](https://github.com/alethical-org/alethical/issues/2377) owns its nonvisual foundation. Short posts are focused writing, not a word limit. They use the same piece identity and the same Research and Guide traits as longer writing. A piece may carry both traits, and Research still determines its one permanent `/blog/research/<slug>` address; a Guide without Research uses `/blog/guides/<slug>`. Editing its title does not change its slug or address.

Social copy, images and available sources are inputs for adaptation. The coding
agent checks claims against Alethical’s held records, resolves supported
corrections, explains useful context, assigns topics and recreates useful graphics.
Human editorial review covers the complete article and graphics. Each article
requires separate publication approval. The earlier plan to publish supplied
social copy unchanged before these checks is withdrawn for these adaptations.

The new prepublication checks apply to social-derived Short posts, not retroactively to signed Research and Guides already live. Arithmetic only checks arithmetic. A factual claim needs a recorded source, period, method, coverage, checked scope, and human review. A missing Alethical record is a coverage gap, not proof a source claim is false. Official sources may fill a genuine gap when their own period and method are stated. Known errors block publication; generic disclaimers cannot excuse them.

One controlled topic vocabulary describes subject independently of format and traits. It begins with Campaign finance, Lobbying, and Elections. The `/blog` page groups Events, Research reports, Short posts, then Guides; shows the newest 3 Short posts with an All short posts link; hides that group until a Short post is published; and keeps each Short post out of the long-form groups and reading sets. `/blog/short-posts` uses newest-first publication timestamps, 6 pieces per numbered page, and a stable tie-breaker. Checks and corrections never reset publication time or ordering. `/blog/topics/<topic>` gathers published pieces across traits and format. The kind-label rule for each listing is in §2.10. No topic directory, new search box, or combined filters are part of this decision. These screens were approved on 26 Sep 2026; [issue 2396](https://github.com/alethical-org/alethical/issues/2396) owns implementation and release. Individual articles retain their separate publication gate.

Official context without a quantitative reporting period, such as a statute,
organization notice or brokerage policy, retains its copy date and exact scope
as a source snapshot. The copy date never becomes reporting coverage. The
article’s records-through date still comes from its quantitative filings; dated
and undated context stays explicit beside the relevant claims.

Related reading names a few relevant pieces already published, never the current piece or an invented destination. Reader-facing article text and quantitative graphics draw from the same approved numeric inputs, including units, periods, denominators, and any remainder category. An overlap diagram must not imply unsupported area proportions. Its labels and any needed explanation follow [ui-copy-guide.md §Remove implied information from text and visuals](../design/ui-copy-guide.md#remove-implied-information-from-text-and-visuals); omit the generic overlap sentence in the approved organizations draft. A dated newer-record notice points to newer activity without silently recalculating a dated article. An amended source earns a dated explanation and revised finding; Alethical's own error is corrected in text and chart with a dated correction, leaving no wrong figure readable with a line through it. The original publication date follows Minnesota's calendar and stays fixed; a later correction has its own full-content review and release instruction. Records-through is the newest covered reporting-period end among cited records Alethical holds, not extraction day. A piece using only official sources names that outside-source coverage and uses their newest covered end; it never presents that date as coverage of records Alethical loaded. A purely explanatory Guide names source dates when known and never invents a numeric reporting period or date for an undated source. Different sources' coverage stays explicit.

New or revised posts use 1 closing note. Event promotions omit the standard AI notice under the 7 October 2026 decision. The standard reader-facing wording is: “AI helped prepare this article and can make mistakes. We report what the cited public sources support and identify known gaps and uncertainty. Contact us to report a possible error so we can review it and make corrections.” Link “Contact us” to `/about/contact`. Omit the first sentence when AI did not help prepare the article. The note applies beyond social-derived writing and may appear in private drafts because it does not claim completed review. All 5 published guides and _The Money Only Goes One Way_ carry `aiAssisted: true` in the writing index: the 5 guide manuscript commits explicitly credit Claude ([825a2357](https://github.com/alethical-org/alethical/commit/825a2357), [66bc1d77](https://github.com/alethical-org/alethical/commit/66bc1d77), [3de50d25](https://github.com/alethical-org/alethical/commit/3de50d25), [9a3d4838](https://github.com/alethical-org/alethical/commit/9a3d4838), [f505376a](https://github.com/alethical-org/alethical/commit/f505376a)); the research report's reader-facing methodology was prepared with Claude assistance ([8a862399](https://github.com/alethical-org/alethical/commit/8a862399)). This flag selects the closing sentence, not a claim that all source checking was delegated. [ui-copy-guide.md](../design/ui-copy-guide.md#standard-closing-note-for-every-post-type) owns the wording. Publication still requires all source checks, human review and a separate publication instruction. Each known material gap belongs beside the affected claim. No complete-accuracy guarantee is made. Under the 26 September drafting update, the generic contribution/motive/influence/wrongdoing note is not mandatory for new drafts. Use precise, supported wording and specific limitations instead of automatic boilerplate. [ui-copy-guide.md](../design/ui-copy-guide.md#keep-meaningful-uncertainty-remove-obvious-caveats) owns this rule; already published articles are outside this change.

**26 September 2026 drafting update:** The generic contribution note is omitted
from “2 records do not always mean 2 donations” because it states the obvious.
Keep the specific limits on what the cited filings establish. This change does
not remove the AI disclosure or authorize publication.

The original social poster is temporary working material and never appears in the article. After publication, its temporary processing copy may be removed; the extracted claims, evidence and source copies, calculations, finished charts, and correction history remain. The original Downloads files remain untouched. Quantitative charts are built from checked values, never generated artwork. Every individual published editorial piece now falls within the approved comments scope, including Research, Guides and Short posts. Comments attach to its stable article identity by default, without a per-piece switch. Listing and factual data pages remain comment-free. The 26 September 2026 decision and complete behavior are recorded in [Reader comments](../product-onboarding/editorial-comments-guide.md); implementation and release are tracked in [issue 2399](https://github.com/alethical-org/alethical/issues/2399).

Branding clarification approved on 26 Sep 2026: posts and recreated graphics
viewed within Alethical use the approved symbol without the “ALETHICAL” wordmark,
placed to fit the approved composition. Standalone PDF reports retain both. This
does not change the shared website header. The visual rule is owned by
[design-principles.md §2](../design/design-principles.md#2-the-green-visual-system);
private implementation was authorized on 26 Sep 2026, as recorded in
[short-posts-screen-plan.md](../operations/short-posts-screen-plan.md#september-26-follow-up-private-build-approved-publication-held).

### 7.1 Screen and publication checks

The Short post article uses an ordered body. Every quantitative graphic has exactly 1 position in that body and 1 display record naming its title, checked evidence and limitation. Every amended-source history record appears exactly once beside the relevant content. Missing notices and missing graphics block publication. Related reading is up to 3 editor-selected, already published pieces sharing a topic; the selection helper offers candidates and never automatically publishes them.

The 27 September 2026 approval covers the exact link choices in [reading-links-review-2026-09-27.md](../implementation/reading-links-review-2026-09-27.md) and their live release. This is a link-only revision to already published articles. The original reviewed prose, source checks, graphics, publication dates, and human approval fingerprints remain fixed. A separate navigation record checks the exact approved link labels, destinations, and order, and confirms that removing those links recovers each Short post's original reviewed fingerprint. It does not create a public correction, newer-filings notice, or new Checked date.

The Short post article keeps its kind label once above the title, in unboxed blue monospace capitals (11px, weight 700, `0.14em`, `#2b6377`). Its publication line uses uppercase Libre Franklin (11.5px, weight 800, `0.01em`, equal-width digits, `#656c66`), `MON D, YYYY` dates with commas, and scope labels without colons. The “How this was calculated” and “Where these numbers come from” labels share the same monospace treatment (10.5px, weight 700, `0.12em`, `#4f5651`). The article ends with sources and disclosures, then reader comments, then Related reading, then the footer. Related reading uses the page background across the available article width, a `rgba(17,21,15,0.14)` top line and 48px/72px top/bottom space on desktop or 34px/48px on phone. When comments are unavailable, Related reading follows the disclosures. These display rules do not change an article's reviewed facts or approve new related links; each editor selection still passes the article's publication review.

### Blog evidence and reader conclusions, 8 October 2026

The private Realtor article omits the generic illegality disclaimer. The same
drafting decision applies to blog posts for now. New
and revised posts present supported evidence and specific limitations without
adding a legal verdict or an illegality disclaimer. Readers draw their own
conclusions. [ui-copy-guide.md §Keep meaningful uncertainty, remove obvious caveats](../design/ui-copy-guide.md#keep-meaningful-uncertainty-remove-obvious-caveats)
owns the wording rule. This changes the current draft and future drafting,
not the requirement to support factual claims. Publication of the Realtor article received separate approval on 8 October 2026.

### Article widths, 30 September 2026

The approved build implements `Alethical UX (43).zip` for all article formats.
Article gutters are 20px below 768px, 40px from 768px through 1099px, and 56px
from 1100px. Long-form Research retains its 226px contents rail and 56px gap
from 768px; its reading column fills the remaining width without a 760px cap.
Guides and Short posts fill the full available width without a side rail or
700px cap. Guides retain the phone contents list; their tablet title is 44px
with a 48px line height, while the desktop title remains 52px.
Reader comments and Related reading fill their available width; the comments
layout retains its 340px desktop rules card, 48px gap and stacked tablet order.
Comments retain 16px phone gutters. The shared Share control keeps its existing
bottom sheet below 1100px and window-bounded desktop popover.
Numeric text uses Libre Franklin with equal-width digits at every screen size,
following [design-principles.md §2 (Type)](../design/design-principles.md#2-the-green-visual-system).
Numeric table columns leave enough room for their headings and values; 160px is
a minimum, and wider headings or values enlarge the column. The illustrative figures
in the drawing do not replace published article facts.

The 30 Sep 2026 article-width proposal approves the narrow exceptions below
to the full-width text direction, including implementation when ready.
[Issue 2448](https://github.com/alethical-org/alethical/issues/2448) owns the checked
release. The approval covers the written proposal; the named updated drawings
were not downloaded.

From 768px, all article H1 titles have a 1040px maximum and balanced wrapping.
Each exact 4-digit year range joined by an en dash stays together at every width
inside an ordinary nonwrapping span. Title characters and document titles remain
unchanged. At exceptional zoomed/narrow widths, a title whose unbroken
year range exceeds the available space scrolls horizontally inside its own
heading. Only an overflowing heading joins keyboard navigation, with the
existing purple 2px focus outline and 2px offset. Keep its heading semantics,
fonts, balanced wrapping and maximum width; ordinary titles add no keyboard
stop or visible control. The first HTML response carries the same title
cap, balanced wrapping, exact year characters and local overflow. It marks only
article titles, preserving every other first-response heading. With no program
running to measure widths, a year-bearing article title always joins keyboard
navigation; a title without a year range adds no stop. The loaded article still
adds a stop only for actual overflow. Neither response changes title metadata. Existing real article tables in the first HTML
also carry the approved clustered columns, 160px numeric minimum, nonwrapping
labels from 768px, hidden empty spacer cells and contained keyboard scrolling.
Other record tables keep their existing rendering. Short post tables already
flattened to prose are not rebuilt as part of this title/table refinement. Long Research’s existing 22px opening line under its title has an
880px maximum; Guide and Short post openings keep their existing widths.
The essential paragraph and Full method control inside HOW THIS WAS CALCULATED,
and the closing AI-preparation paragraph have an 880px maximum. Conclusion rows
use the full available article or chart content width, including symbol, gap and
text, under the 8 October revision. Expanded Full method text,
enclosing boxes, ordinary prose, headings, lists, contents rail, comments, Related
reading and footer retain their full available widths and existing appearance.
Conclusion symbols retain each surface’s existing size.

Every article prose/chart table fills its available width. Its label column uses
width 1% and stays on 1 line from 768px, while phone labels may wrap. Each numeric
column uses width 1%, a 160px minimum, nonwrapping Libre Franklin equal-width
digits, and its existing alignment. Wider headings and values enlarge the column.
An empty, aria-hidden spacer cell ends every row, including the header, and fills
the remaining width without extending row lines across it. Real column and row headers retain
scope associations. The last real figure keeps its existing padding. Overflow
scrolls inside the table at every width, including tablet, without widening the
page; scrolling is keyboard accessible with the existing approved focus treatment.
No wording, figures, dates, links, font sizes/weights, fills, spacing, padding,
borders or radii change, except for the row-line length and conclusion-width
revisions below.

**Table row-line length, 8 October 2026.** The approved revision replaces the full-width
row-line direction following review of the private Realtor post. In all blog article tables
(Research, Guides and Short posts, including chart tables), horizontal row lines
end at the last real column, including its normal padding. Empty remaining width
must not carry a line. This keeps the visible table bounded by its labels,
headings and values instead of drawing through unused article space. The rule
applies to private previews and published articles, including initial HTML and
loaded article rendering. It changes line length only: retain column sizing,
alignment, padding, number readability, header associations and accessible local
scrolling. The last total row still has no closing line. Check header and body-row
dividers at phone, tablet and desktop sizes with wrapped labels and wide values.
This approved design revision replaces the 30 September instruction to extend
lines across spacer cells. Implementation and live release were approved on
8 October 2026.

**Conclusion row width, 8 October 2026.** Blog conclusions
use full-width rows like ordinary article content, with the logo on the left.
This applies to every blog post type and to conclusions inside charts or article
text, in private previews, initial HTML and loaded articles. Remove the separate
880px maximum from both the whole row and its text; the enclosing article or
chart width still governs. Retain the symbol’s proportions, size and clear space,
its alignment against the first 2 lines, and the bold answer followed by regular
qualifications in the same conclusion. This replaces only the 30 September
conclusion-width restriction, not the method or closing-note text limits.

**Conclusion line separation, 8 October 2026.** The approved revision places
the first bold answer on its own line, with the rest starting below it at full width. The leading bold answer now forms its
own line within the existing full-width text column beside the left symbol.
Supporting text starts immediately below, uses that same available width, and
adds no blank-line gap. Long answers wrap naturally on narrow screens before
the supporting text begins. This applies to article and chart conclusions,
private previews, initial HTML and loaded articles. Keep exact wording, links,
font sizes, weights, logo size and alignment, and approval records unchanged.
Do not place supporting text on the same line as the leading bold answer.

**Optional conclusion label, 8 October 2026.** Highlighted takeaways may open
with their main point and use “Conclusion:” only when it helps readers
recognize a conclusion. Keep factual findings distinct from editorial
recommendations. This clarifies the existing optional-label writing guidance;
it does not require adding or removing the label in published articles.

The article metadata displays publication dates and reporting periods, with Share
on the same row where space permits. Download/copy, retrieval and extraction dates
belong with source links, following
[ui-copy-guide.md §Dates on a page](../design/ui-copy-guide.md#dates-on-a-page).
Presentation of an existing source-copy date does not change the reviewed evidence,
claims, approval history or publication date. The stored source-copy date remains
available for reproducing the analysis.

The initial HTML includes the same ordered text, chart labels and values, necessary descriptions, methods, evidence links, limitations and disclosures as the article. A chart's text labels and values can supply its factual description; no second visible transcript is required. Nearby supporting text adds meaning or necessary context rather than repeating labels, values and shared dates. Screen readers must receive the chart's information without duplicate announcements. This clarification was approved on 26 Sep 2026; [ui-copy-guide.md](../design/ui-copy-guide.md#avoid-redundant-nearby-text) owns the wording rule. Search descriptions follow grounded-answers rule 13: an approved description may name a Research or Guide subject without a finding or amount. Research retains publication and records-through dates after the subject and uses dates alone when no approved description is supplied. Each change keeps the existing piece-specific review requirements. External sharing keeps the dates-only rule for each trait. Guide reading time is computed from its current text.

The approved comparison bars share one zero and one scale, and accept nonnegative measured values. The percentage bar represents 1 named share plus an explicit remainder; multiple named shares use the approved data table. Overlap diagrams are nonproportional; their labels and any needed explanation follow §7 without automatic chart-reading commentary. Unsupported proportional inputs cannot pass publication checks. These display limits do not alter the underlying calculation helpers.

The published registry is local to each website release. Numbered-page selections therefore replace immediately without a network wait or an artificial loading state. Each numbered link has an address; browser Back and refresh retain the selection. `/blog/short-posts?post=<slug>` resolves the numbered page currently containing that published Short post, then returns focus to its title. Invalid page numbers, pages beyond the available results, unknown topics and unknown post targets return not found. Known empty collections stay readable, carry noindex, and stay out of the sitemap. When collection data comes from a service, the existing retained-results, retry and latest-request-wins requirements apply before that change ships.

Quantitative chart inputs must fit the displayed precision: USD uses whole cents and other measured units allow up to 4 decimal places, within safe integer arithmetic after scaling. Unsupported precision fails publication instead of silently rounding source values. Comparison headers name each reporting period when the periods differ.

### 26 September 2026: concise drafting and first-post review

The approved copy-simplification approach applies to every post type, including
Short posts, Research, Guides and blog articles.
[ui-copy-guide.md](../design/ui-copy-guide.md#draft-every-post-for-meaning-without-repeated-explanations)
owns the rule. A subtitle is optional when it would only repeat the title.
The private build approval covers the pending symbol-only branding, chart transcript
removal, minimal private banner and article copy changes in the private preview.
“2 records do not always mean 2 donations” is the intended first Short post,
subject to final human review and article-specific publication approval. The original-graphic
investigations remain separate; neither is replaced by this article.

### First-post preparation checks, 26 September 2026

A Short post may omit a subtitle when it repeats the title. A retained download
whose overall reporting-period end is unknown records its copy date and exact
selection separately; it cannot supply a made-up coverage date. The dated cited
filings control the records-through line. The first article labels that line
“Records in cited filings through December 20, 2023.”

The initial HTML includes the chart conclusion and the same correction-contact
link as the interactive article. Full-content fingerprints include dynamically
resolved reader text and destinations, including linked newer-coverage titles.
Final human approval and publication instructions remain separate, required
fields; a private preview never supplies them.

Correction-contact links carry the stable article identity. The contact form
resolves the published title and permanent Alethical address, retains the
reader's edits during in-app navigation and retries, and sends only after
“Send message.” [contact-us-guide.md](../product-onboarding/contact-us-guide.md)
owns the form's precise behavior. The source archive remains internal under §2.14.

### 26 September 2026: browser previews are the review deliverable

Post-review preparation delivers private browser
previews using the approved article design, including useful recreated graphics
or tables, rather than stopping at manuscript links. This applies to all post
types, including `verify post` / `vp`, unless the request explicitly limits delivery to text. Reusing the
existing design for a private preview is authorized; publication, a new visual
direction and new Design requests retain their separate approval requirements.
[ui-copy-guide.md, Prepare post reviews in the browser](../design/ui-copy-guide.md#prepare-post-reviews-in-the-browser)
owns the delivery and review checks. Each post gets its own browser tab and direct
preview link; existing review addresses and another task's publishing preview
remain intact.

### 26 September 2026: accepted first post authorized for publication

Publication was approved for “2 records do not always mean 2 donations” at
`/read/research/2-records-not-always-2-donations`; its current address follows §2.15. The accepted article, chart inputs,
source scope and closing note stay unchanged. The article joins the Short posts
archive, Campaign finance and Lobbying topics, sitemap, and the approved default
comments list. Other private drafts retain their individual publication holds.
[First Short post preparation](../operations/first-short-post-preparation.md)
records approval times and the release checks.

### 7.2 Reading layout across the 3 published formats (27 September 2026)

The `/blog` page shows at most 3 items in each of Research reports, Short posts, and Guides. A guide group counts as 1 item, sorted by its newest published member, and only the first group starts open on `/blog`. `/blog/research` and `/blog/guides` show 10 items per numbered page; guides never split a group. Groups start open on `/blog/guides`, and `/blog/sets/<name>` shows its complete published group. The existing 6-per-page limit for Short posts and topics remains. Each article kind appears once above its title as Research or Guide; homogeneous lists omit the repeated kind word, while topic lists retain it.

A guide's individual masthead shows reading time and **PUBLISHED AUGUST 2026** until a documented accuracy review earns a **CHECKED** date. A style change never updates that date. The 5 currently published guides take 25 minutes in total at 5 minutes each. The group shows shared topics once outside its fold button, including when collapsed. Standalone guides show their own topics. Article topics sit below dates, with **Topic** or **Topics** matching the count.

Every article back link carries an allowlisted `/blog` source address in the link itself, so a new tab can return to its source; a direct or shared visit uses **Back to Blog**. The return words follow [contextual page-return links](../design/design-principles.md#contextual-page-return-links): **Back to Blog**, **Back to Research reports**, **Back to Short posts**, **Back to Guides**, or the named approved set/topic. The set page itself uses **Back to Guides**; an event article uses **Back to Events**. Preserve the permitted source address, row marker and scroll restoration without changing which page the words name. The served initial HTML offers the same safe return link. Every article places the shared closing note below sources and above reader comments, then up to 3 editor-selected published Related reading links below comments. Related picks remain empty until their specific destinations pass review, and never repeat the current article or the next guide.
