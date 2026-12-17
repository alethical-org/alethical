# Alethical Docs

Project documentation lives here so the repository root stays focused on runnable
code and configuration.

**How to read these.** Specs describe the system we intend and the decisions behind
it; **GitHub issues and the Roadmap board carry sequencing.** So a doc may tell you
something is _shipped_, _not built yet and waiting on X_, or _a permanent non-goal_ —
but never that work is off-limits because of which milestone it sits in. If you find
a doc gating work by version, that is a bug in the doc (`.claude/rules/workflow.md`
rule 13). Milestone claims in particular go stale: check the tracker, not the prose.

## Start Here

- [Philosophy](philosophy.md) — the _why_ beneath Alethical: what the product is, the problem it solves (legibility, not secrecy), who we assume is reading, and the principles the product, design, and copy all answer to. Read this before the specs.

## Product & Onboarding

What we're building and what we deliberately aren't, plus the guides for learning how it
works. The specs come first; the guides and operating references near the end explain how
things work in practice and are the place to start if you're new.

- [How campaign services works](product-onboarding/services-guide.md) — public customer offering, audience choices, partner services, early work and the email contact panel
- [Scope](product-onboarding/product-scope.md) — what the product is, its core principles, and what it deliberately does not do
- [What we keep about readers](product-onboarding/user-data-retention-policy.md) — every piece of reader data we store, why it exists, how long we keep it, what deletion should mean, and the gaps that are not closed yet
- [Grounded Ask build spec](product-onboarding/grounded-ask-spec.md) — the Ask surface: answer paths, the cite-or-refuse contract, answer-page states
- [Bill search screen spec](product-onboarding/bill-search-screen-spec.md) — the bill search screen (`/bills`)
- [Bill tracking interaction spec](product-onboarding/bill-tracking-spec.md) — how Track behaves on every page, through sign-in, and inside full-card links
- [Alethical.AI app guide](product-onboarding/alethical-ai-app-guide.md) — the sign-in-only research site's sign-in, access states, navigation and page addresses
- [Policy ad studio guide](product-onboarding/policy-ad-studio-guide.md) — requesting a policy ad or written position on Alethical.AI, following its review, and how Alethical admins review, approve and suspend ads
- [How sign-in works](product-onboarding/sign-in-guide.md) — Google and password sign-in, email codes, account matching, password rules, and release settings
- [How private account visibility works](product-onboarding/admin-users-guide.md) — the approved administrator accounts, private account search, confirmation dates, exclusions, and access protection
- [How Site Metrics works](product-onboarding/traffic-guide.md) — public traffic, sign-ups, Money use, source health, and the private aggregate leadership report
- [How Home works](product-onboarding/home-screen-guide.md) — the signed-out and signed-in opening sections, bill activity, editorial news picks, and phone layout
- [How Bill Detail works](product-onboarding/bill-detail-guide.md) — the summary, actions, votes, versions, Bill Text, source line, and phone order
- [How legislator profiles work](product-onboarding/legislator-profile-guide.md) — identity, committees, bills, service history, public money records, and planned features
- [How policy ads work on a bill page](product-onboarding/bill-page-policy-ads-guide.md) — paid support and oppose ads, free written positions, the HF 5162 explainers, section addresses and counting
- [How a placement record works](product-onboarding/placement-record-guide.md) — each paid ad's public record page at `/placements/{number}`: who paid, where, when and for how much
- [How positions, own videos and policy ads work on profiles](product-onboarding/profile-positions-and-ads-guide.md) — a legislator's staff-posted positions and video, a candidate campaign's own positions editor, and paid ads on profiles
- [Legislator profile claims and the candidate survey](product-onboarding/legislator-profile-claims-spec.md) — proposed: how a sitting legislator or their office claims a profile with their official email and admin approval, what claiming unlocks, and the legislator survey. Nothing built yet
- [Bill Text tab spec](product-onboarding/bill-text-tab-spec.md) — how a bill's official text is parsed, marked up, and rendered, plus the section-index rail and citation anchors
- [Answer quality bar](product-onboarding/answer-quality-bar.md) — what a good generated answer is, how the eval measures it, and the judge calibration behind the scores
- [Campaign finance roadmap](product-onboarding/campaign-finance-roadmap.md) — plain-language plan for putting Minnesota campaign money on the site: what we are building, in what order, and the one rule that shapes it
- [How the lobbying pages work](product-onboarding/lobbying-guide.md) — current registrations, yearly principal spending, exact-number donations and the 5 public addresses
- [How Minnesota campaign-finance entities fit together](product-onboarding/campaign-finance-entities-guide.md) — plain-language guide to candidates, committees, party units, political funds, independent spending, lobbying, and the separate Minnesota, federal, and local systems
- [When a committee's next money report is due](product-onboarding/campaign-finance-filing-calendar-guide.md) — why a legislator's money page can honestly show nothing for a whole year, which of the state's 4 filing calendars applies to whom, and what we refuse to claim
- [Tracked-bill notifications](product-onboarding/tracked-bill-notifications-spec.md) — the plan for telling people their bill moved: what an email would say, how often, what it costs, and how a live send stays gated until it is proven. Nothing built yet
- [Data ingestion onboarding guide](product-onboarding/data-ingestion-onboarding.md) — sources, URLs, and pipeline-flow diagram for new engineers
- [Interface vocabulary](product-onboarding/interface-vocabulary.md) — one name per thing, for chat, briefs, Design prompts, code identifiers and reader copy: nav rather than top bar, a page named by its address, and the 2 places our own code already carries 2 words for 1 object
- [AI models & billing](product-onboarding/ai-models-and-billing.md) — how Alethical uses AI (generation vs embeddings), the two billing rails (subscription vs API), and which jobs need which
- [How the top bar works (plain English)](product-onboarding/site-navigation-guide.md) — what every page's bar holds, the greyed roadmap pills, the account control, the phone drawer, and every old address that forwards
- [How Search works (plain English)](product-onboarding/search-bills-guide.md) — what each filter and result field means, written for non-engineers
- [How Find My Legislator works (plain English)](product-onboarding/find-my-legislator-guide.md) — how to search by address, browser location, or map; what a match shows; and what location data leaves Alethical
- [How the Find candidates page works](product-onboarding/find-my-candidates-guide.md) — the public `/candidates` destination, its current source-connection limit, the official ballot link, and illustrative development review
- [How the Campaign money tab works (plain English)](product-onboarding/legislator-campaign-money-guide.md) — what a legislator's campaign raised and spent, why roughly 4 dollars in 10 have no donor's name, and when the page shows two figures rather than working out the difference
- [How the Campaign money section works (plain English)](product-onboarding/campaign-money-section-guide.md) — the public /money landing and its lanes, the working name search and its results page, the register's own committees list, the `/blog` page that lists Alethical's own research, and what a research piece's page carries
- [How sharing works](product-onboarding/sharing-guide.md) — what each page and destination receives, why Instagram has no direct button, and how link previews are built
- [How Contact us works](product-onboarding/contact-us-guide.md) — the page, its 5 states, message delivery, and what reader data leaves Alethical
- [About Us page](product-onboarding/about-us-page-spec.md) — the public statement of Alethical’s name, beliefs, team, current features, roadmap, and correction policy

- [Reader comments](product-onboarding/editorial-comments-guide.md) — editorial discussions, public names, author and admin controls, and comment email choices

## Design

- [Documents for outside readers](design/document-presentation.md) — Alethical presentation treatment
- [Standalone reports](design/report-layout.md) — report branding, page size and table checks
- [Brand identity and assets](design/brand-identity.md) — approved supplied images and identity constraints
- [Rendered web interface review](design/web-interface-audit.md) — project adaptation of the shared audit

- [Design principles](design/design-principles.md) — green system's design intent + visual/interaction/accessibility rules; brief for Claude Design
- [UI copy guide](design/ui-copy-guide.md) — voice and tone
- [Committee money wording](design/committee-money-refinements-copy.md) — approved labels and source-copy refinements
- [Alethical.AI name spelling results](design/finance-name-spellings-build.md) — automatic spelling groups, comparison links and delivery checks
- [Alethical.AI search and record clarity](design/finance-discovery-implementation.md) — searching across browsing categories, precise identifiers and delivery checks
- [Alethical.AI name-matching eval](implementation/finance-name-matching-eval.md) — whether spelling groups and Alethical.AI search land on the right record, scored against registration numbers
- [Signed-in investigation workspace](implementation/investigation-workspace.md) covers finding, saving and checking source-backed records and reports
- [Faster Alethical.AI Home suggestions](implementation/finance-search-speed.md) — smaller reads, literal bill matches, cancellation and speed checks
- [Election finance comparison](implementation/election-finance-comparison.md) — precinct results, reviewed campaign-account links, source coverage and release checks
- [Election comparison sources and release](operations/election-finance-comparison.md) — retained files, account decisions, publication and restoration
- [Money page context labels](design/money-page-context-labels-copy.md) — when the green label below a back link adds useful context and the approved words on every money page kind

## Published writing

The words of every published reader-facing piece, one file each. Alethical calls a piece that teaches one part of how a system works and draws no conclusions a **Guide**, and calls its own digging **Research** (`docs/architecture/published-writing-decisions.md` §2.6, settled 27 Aug 2026). A signed research piece may add records up and reach a conclusion (`.claude/rules/grounded-answers.md` rule 13); a guide may not, and sits under rules 1 to 12 like every other surface. `apps/frontend/src/lib/__tests__/research.test.ts` compares every file here against the piece the site draws, word for word, so a sentence cannot be dropped or reworded in one place alone ([#1832](https://github.com/alethical-org/alethical/issues/1832)). The manuscripts remain in the repository after publication to protect the published words.

**How the Money Works** — 5 pieces in a fixed reading order, because each defines the words the next one uses.

- [Who has to report their money](published-writing/who-has-to-report-their-money.md) — piece 1: Minnesota's 3 kinds of registered political account, what a party unit and a legislative caucus are, what a PAC is, why the 3 kinds file different forms, and why counting campaign accounts is not counting candidates
- [What the records name, and what they leave out](published-writing/what-the-records-name.md) — piece 2: the $200 naming rule read correctly, as a test on one giver's total for the calendar year and never on the size of a single gift, why more than half of every named payment Minnesota publishes is a gift of $200 or less, and the lump sum with no donor named that the rule leaves behind
- [Why 2 official numbers can both be right](published-writing/why-2-official-numbers-can-both-be-right.md) — piece 3: the named payments on a filing against the total the same filing reports, why every report in a year restates that year from 1 January so a year's reports must never be added together, and why a giver can sit in the unnamed figure on one report and be named on the next
- [Money spent without a campaign's say](published-writing/money-spent-without-a-campaigns-say.md) — piece 4: independent spending and the 6 kinds of involvement the law rules out, the For and Against marker no contribution record carries, and lobbying as a separate set of records filed by whoever is doing the asking
- [Why nobody can follow a dollar](published-writing/why-nobody-can-follow-a-dollar.md) — piece 5: why 2 filed transfers in a row are not a route, why an account's opening balance makes the question unanswerable rather than merely unanswered, and what a picture of the flows may and may not be allowed to say

**Research** — our own digging, in no set.

- [Who keeps the books, and who gets paid?](published-writing/committee-officers-and-the-firms-they-pay.md) — committee officers, reported vendors and the separate records that connect them
- [2 records do not always mean 2 donations](published-writing/2-records-not-always-2-donations.md) — the accepted Short post comparing 2 identical download entries with 1 matching $500 entry in each cited filing
- [3 Realtor PACs. 12 shared campaigns.](published-writing/realtor-pacs-shared-candidates.md): Florida committee payments, separate contribution limits, and dated Realtor dues and brokerage policies
- [Political donors appearing in both parties’ Minnesota caucus records](published-writing/organizations-both-parties.md): the reviewed Short post about overlapping donor registrations and listed contribution values
- [What Minnesota’s records show about lobbyist contributions, 2015–2026](published-writing/lobbyist-giving.md): the reviewed Short post separating candidate-committee counts, 2025 caucus contributions and unresolved full-period totals
- [The Money Only Goes One Way](published-writing/the-money-only-goes-one-way.md) — where a $50 donation actually goes: $13.9 million leaving candidate accounts for the 6 party and caucus committees against $730,338 coming back down, the 191 PACs funding both parties' caucuses, and the $886 million of reported lobbying that dwarfs every election dollar. Unlike the 5 files above, this one was written from the shipped piece rather than settled before it, so it pins what shipped and says so in its own opening comment

**The record of what we changed after publishing.**

- [Corrections to Alethical's published writing](published-writing-corrections.md) — every correction to a posted piece, newest first, with the date, the original and corrected wording, the reason, and whether the piece carries its own dated note. It exists for the reader we cannot reach: correcting a piece takes the wrong figure off the page, which serves whoever visits next and does nothing for whoever already quoted us ([#1770](https://github.com/alethical-org/alethical/issues/1770)). It sits at the root of `docs/` rather than in `published-writing/`, which holds published prose only, and its address is meant to be cited

## Architecture

- [Backend stack](architecture/backend-stack.md) — **start here for the backend:** every piece of the running system in one page (language, web service, database, sign-in, job queue, AI providers, email, hosting, tests), what we deliberately don't run, and which doc covers each part in depth
- [Bill refresh cadence decisions](architecture/bill-refresh-cadence-decisions.md) — how often to re-fetch bills and why: the measured activity data behind each interval, the four safety fixes that must land before anything is scheduled, and the alternatives that lost
- [AI platform position](architecture/ai-platform-position.md) — what we buy direct, what we build ourselves, what we skip, and the trigger that would reverse each call
- [How Alethical calls OpenAI and Anthropic, and when it retries](architecture/ai-provider-calls-and-retries.md): the accepted official-library plan, current failure risks, retry and deadline rules, honest reader states, work order, effort, and open questions
- [Page metadata for search and sharing — decisions](architecture/page-metadata-for-search-and-sharing-decisions.md) — how public pages receive their own titles, descriptions and readable first responses; search access, page addresses, and the measured reasons for those choices
- [Published writing — decisions](architecture/published-writing-decisions.md) — Alethical's Research, Guides, and Short posts: their stable addresses, source checks, topics, dates, and publication boundaries
- [Policy ads system design](architecture/policy-ads-system-design.md) — ad requests and admin review on Alethical.AI, bill and profile placements and placement records on alethical.com, profile owners' own positions and video: the data model, every route, and the open choices built as settings
- [Backend API system design](architecture/backend-api-system-design.md) — REST conventions, namespace layout, and the endpoint inventory
- [Database schema system design](architecture/db-schema-system-design.md) — table groups, modeling decisions, and the query rubric
- [Frontend screen system design](architecture/frontend-screen-system-design.md) — the original 16-screen plan; content rules and empty/error states still apply
- [Ingestion layer 1 — source ingestion](architecture/layer-1-source-ingestion-system-design.md) — official sources → canonical records: the seven pipeline stages and enrichment status
- [Ingestion layer 2 — RAG ingestion](architecture/layer-2-rag-ingestion-system-design.md) — canonical records → retrieval chunks: cleaning, chunking, and the retrieval index
- [Canonical legislator membership spec](architecture/legislator-roster-canonical-membership-spec.md) — reconciling the roster PDF into current-member state
- [Campaign finance system design](architecture/campaign-finance-system-design.md) — Minnesota campaign-finance sources, whole-set snapshot ingestion, amendments, identity, and the display rules
- [Alethical.AI — architecture and access decisions](architecture/alethical-ai-architecture.md) — the sign-in-only research product for law firms and their political committees: what it shares with alethical.com and what it builds separately, its single access level and email list, where each research tool lives, and what alethical.com may print from work done in Alethical.AI
- [Reviewing a failed campaign-money collection — decisions](architecture/collection-failure-review-decisions.md) — what happens when the daily refresh or the notices collection fails: 1 issue per problem, what the evidence packet removes, what each job may touch, the switched-off AI reviewer and its limits, and when an issue closes
- [Research](research/) — retrieval-strategy and persona findings, what the retired Base44 campaign-finance build got wrong and why the replacement is designed differently, [what the 2 measurement services on every page already report](research/real-visitor-page-speed-sources.md) about how fast real visits are (dated 4 Sep 2026), and the [Google indexing findings and search repairs](research/seo-indexing-audit-2026-09-07.md) (dated 7 Sep 2026)

## Operations

- [Private political mail upload](operations/political-mail-upload.md) — session access, API, storage, recovery and deployment checks
- [Political mail analysis](operations/political-mail-analysis.md) — private text extraction, payer evidence and results build
- [Production ingestion refresh](operations/production-ingestion-refresh.md) — current entry routes and historical full-biennium recovery record
- [Policy ads local testing](operations/policy-ads-local-testing.md) — a private test database and backend with fixed test sign-ins for every role, the end-to-end checks, and signing each web app in locally

- [Security policy](../SECURITY.md) — supported clients and private vulnerability reporting


- [Public search upkeep](operations/public-search-upkeep.md) — bounded free checks, search-provider evidence, truthful change notices and weekly/monthly review
- [Discoverability build](operations/discoverability-build.md) — current delivery scope, acceptance work and held items
- [Article, event, recording and transcript publishing](operations/blog-publishing.md) — reusable upfront brief, final-edition media checks, correction patterns and acceptance matrix
- [Social writing and posting](operations/social-publishing.md) — Alethical copy, people links, account checks and saved-post review
- [Social profile review](operations/social-profile-review.md) — account evidence, approved profile rollout and execution checks
- [Forward Debate LinkedIn publication record](operations/forward-debate-linkedin-record.md) — approved text, profile links and saved-post checks
- [Forward Debate Bluesky publication record](operations/forward-debate-bluesky-record.md) — approved campaign-website fallback, exact text and saved links
- [Forward Debate X publication](operations/forward-debate-x-preparation.md) — approved text, campaign destinations, edited revision and replay-preview verification
- [Forward Debate Instagram publication record](operations/forward-debate-instagram-record.md) — exact caption, profile mentions, saved photo, Story and replay-link checks
- [Forward Debate TikTok publication and removal](operations/forward-debate-tiktok-preparation.md) — exact photo-post source, viewing issue and confirmed public removal
- [Forward Debate first-short publication](operations/forward-debate-short01-record.md) — 7 live posts, saved text, upload routes and remaining optimizations
- [Video editing and recovery](operations/video/README.md) — recording recipes, shorts, production records and recovery evidence

- [Preventing repeated failures](operations/repeat-failure-review.md): history collection, examined causes, retained checks and the manual isolated browser command
- [Repeat-failure review and Paradigm comparison, 6 October 2026](research/repeat-failure-review-2026-10-06.md): the limited history sample, demonstrated prevention gaps and public-tool comparison
- [Portable Paradigm comparison evidence](research/evidence/paradigm-2026-10-06/README.md): pinned inputs, recorded local outputs and instructions for repeating the experiment
- [Reader completion checks](operations/reader-completion-checks.md) — built public reader paths before release and live browser evidence after release
- [Bounded website release recovery](operations/website-release-recovery.md) — 1 guarded repair per commit, production holds, saved evidence and recovery limits
- [Agent job outcomes](operations/agent-job-outcomes.md) — private records of completed and unfinished jobs, time, human help, repeats and unknown spending

- [Editorial comments delivery plan](operations/editorial-comments-build-plan.md) — implementation, test system, permissions, email activation and release checks
- [Comments layout and article source dates](operations/comments-layout-dates-build.md) — approved discussion order, button typography, source-date placement and release checks
- [Branching, drawn](operations/git-branching-guide.html) — visual companion to `CONTRIBUTING.md` "Branch & PR workflow", for onboarding: 2 commit graphs, one measuring this repo's real branch shape and one showing the dev/staging/production reference flow, plus the habits and commands behind each
- [Database and source-file recovery](operations/recovery.md) — current backup checks, private isolated restore procedure, and measured recovery limits
- [Production setup and recovery](operations/deployment.md) — rebuild order, setting owners, Railway and Vercel releases, and Supabase callbacks
- [First Short post preparation](operations/first-short-post-preparation.md) — accepted article checks, editable correction contact and authorized publication steps
- [Short posts screen delivery plan](operations/short-posts-screen-plan.md) — archive, topic and article screen release checks and the separate article-publication boundary
- [Reading layout delivery checkpoint](implementation/read-consistency-build-checkpoint.md) — approved listing and article layouts, navigation checks, and remaining related-reading review
- [Proposed article links for review](implementation/reading-links-review-2026-09-27.md) — exact article links awaiting editorial approval
- [Short posts foundation delivery plan](operations/short-posts-foundation-plan.md) — nonvisual build sequence, checks, and the drawing and publication boundaries for issue 2377
- [How a legislator is matched to their campaign account](operations/how-a-legislator-is-matched-to-their-campaign-account.md) — the public audit record of the one decision no machine may make: what we claim, the 3 pieces of evidence a person reads, who signs, how a wrong match surfaces, how to challenge one, and where all 200 sitting members stand today
- [Session checks](implementation/session-records.md) and [recent bill activity](operations/legislative-activity.md)
- [Data ingestion guide](operations/public-record-refresh-status.md) — every tracked public record: what we hold, how often it is checked, how soon readers see it on each site, where the gaps are and who responds
- [National FCC archive](operations/national-fcc-archive.md): import, verify and withdraw an Alethical.AI snapshot or restore its private research index
- [Alethical.AI access to national FCC files](operations/national-fcc-member-access.md): check and renew the limited file-reading permission
- [Supabase outgoing data](operations/supabase-usage.md) — smaller database reads, daily efficiency samples and forecasts from actual usage readings
- [What runs, when, and what it costs](operations/jobs-and-scripts.md) — every GitHub workflow, command-line tool, and job-driven AI cost
- [Independent public-record wakeups](operations/source-refresh-dispatch.md) — saved deadlines, the restricted GitHub App and activation checks
- [Supporting source checks](operations/supporting-source-checks.md) — candidate, district-map, ZIP and cited-source checks and review limits
- [Automatic public-record updates](implementation/sitewide-record-refresh.md) — source coverage, authorization, review holds and release evidence
- [Copying the Board's lobbying files](operations/lobbying-source-import.md) — the paired import, contact-field exclusion, link checks and rollback
- [Offline name-search comparison](operations/name-search-offline-benchmark.md) — how to compare name-search behavior without changing public results
- [Private Forward Debate replay](operations/forward-debate-replay-preview.md): preview, media handoff, checks and publication boundary
- [Working-folder cleanup and recovery](operations/worktree-lifecycle.md) — automatic removal after owner release, private backups, recovery, and Codex-managed folder limits
- [Local code checks](operations/local-code-checks.md) — shared setup, selected-file formatting, exact-commit upload checks, and staged GitHub description-check activation
- [Error monitoring](operations/error-monitoring.md) — which server failures alert through Sentry, the privacy limits, setup, incident checks, and why Alethical buys this instead of building it
- [Repo and service settings](operations/repo-and-service-settings.md) — every setting that controls the project but doesn't live in the repo, and its intended value
- [Keeping every tool supported and useful](operations/technology-health.md) — required release security checks, weekly security scans, monthly tool checks, support dates, and recorded exceptions
- [Private repository cost outlook](operations/private-repository-cost-outlook.md) — the 2026-08-11 cost, security, access, job-limit, and Vercel-seat decision for making Alethical private
- [API CDN setup](operations/api-cdn-setup.md) — Cloudflare in front of the API, plus email authentication records
- [Page-load performance decisions](operations/page-load-performance-decisions.md): measured safe speed work, remaining tradeoffs, and the proof required before release
- [Native app publishing pause and restart](operations/ios-release.md) — what is retired and how approved native work can resume
- [Android prototype: paused](operations/android-prototype-handoff.md) — historical recovery reference
- [Windows local development notes](operations/local-dev-windows.md)
- [Keeping docs current — decisions](operations/keeping-docs-current-decisions.md) — why the stale-docs check relies on declarations a human writes, and the four automated alternatives we measured and rejected
- [Production database schema drift](operations/production-database-schema-drift.md) — the eleven ways production and the code disagreed, which side was right in each, and the CI check that now catches the next one

## Delivery records and held work

These files belong to unfinished delivery or an active programme's closeout. The linked
issues and pull requests establish what remains. Preserve explicit data-replacement holds;
a completed code release does not approve a held data run. Remove a finished plan once its
lasting decisions and release evidence have their permanent homes.

- [Faster address search results](implementation/address-result-speed-plan.md) — why both address searches waited, the fewer-database-trips fix, its tests and release evidence
- [Candidate autofill and result recovery](implementation/candidate-autofill-recovery-plan.md) — shared address handling, stable results, related-use review and release evidence
- [Public profile labels](implementation/profile-labels-plan.md) — record-kind labels, claim action, phone wrapping and release checks
- [Candidate design acceptance](implementation/candidate-design-release-acceptance.md) — approved public search and profile controls, source limits, and release checks
- [Candidate profile claim button](implementation/claim-profile-button-plan.md) — green claim action, distinct account states, alignment and release checks
- [Candidate record status](implementation/candidate-record-status-plan.md) — office status, source dates, claim actions, comparison checks and release ownership
- [Candidate result notices](implementation/candidate-notices-last.md) — bottom notice placement, empty-race wording, affected uses and release evidence
- [Candidate location shortcut and Find buttons](implementation/candidate-location-shortcut-build-plan.md) — Use my location with home address confirmation, unit joining, and Find button sizing and centring
- [Candidate lookup delivery](implementation/candidate-lookup-build-plan.md) — staged candidate imports, private address handling, and the design and source requirements before launch
- [Address controls delivery](implementation/address-controls-build-plan.md) — clear buttons, candidate address replacement and cancellation, and browser acceptance
- [Address help lines and foot notes](implementation/address-help-notes-build-plan.md) — 1 help line per page, and the `/find-my-legislator` foot notes as 1 group
- [Navigation design 47 delivery](implementation/navigation-design-47-plan.md) — approved navigation and account-menu changes, comparison evidence, and release dependencies
- [Contextual page-return delivery](implementation/contextual-return-links-plan.md) — destination names, safe saved context, required checks and live release ownership
- [Lobbyist donation proof release report](implementation/lobbyist-donation-proof.md) — live before/after coverage, source evidence, validation and remaining gaps
- [Lobbyist donor evidence](operations/lobbyist-donor-evidence.md) — source matching, review, safe publication and rollback.
- [Candidate profile records and profile claim review](implementation/candidate-profile-records-plan.md) — approved public history, campaign access, administrator review and release checks
- [Private account activation](implementation/admin-users-plan.md) — approved account access and the remaining administrator activation
- [Campaign-finance history refresh](implementation/campaign-finance-history-refresh.md) — source-replacement boundaries, failed-source handling and saved recovery evidence
- [Independent payment-file updates](implementation/independent-payment-files.md) — each file's accepted source proof and date, bounded checks, rollback order and retained source records
- [TV ad records guide](product-onboarding/tv-ad-records-guide.md) — Media buys, checked evidence and station files on Alethical.AI
- [FCC political-file archive](implementation/fcc-political-files.md) — station source addresses, collection and refresh steps, private storage, recovery, searchable readings and the private TV records review boundary
- [Legislator campaign-money delivery](implementation/legislator-campaign-money-tab-plan.md) — coordinated releases, outstanding decisions and held data work
- [Campaign-money review scope](implementation/campaign-money-final-review-prompt.md) — the releases to inspect and the work still excluded from that review
- [Committee search and payment design](implementation/committee-search-payment-design.md) — the accepted committee and payment-list behavior
- [Lobbyist donation sorting](implementation/lobbyist-donation-sort.md) — annual amount safeguards, directory controls and release checks
- [Lobbying search and profiles](implementation/lobbying-research.md) — signed-in directories, contribution evidence and reporting periods
- [Lobbying search delivery](implementation/lobbying-search-plan.md) — agreed search behavior and release checks
- [Money page refinements](implementation/money-page-refinements.md) — wording, search and navigation acceptance checks
- [Outside-spending browse delivery](implementation/outside-spending-browse-plan.md) — all-years browsing, paging and source checks
- [Public search delivery](implementation/sitewide-search-improvements-plan.md) — source-backed first responses, discoverability, free upkeep checks and live release acceptance
- [Google indexing alerts](implementation/google-indexing-alerts-plan.md) — October report evidence, public variant checks, failure diagnosis and routine-review limits
- [Sharing delivery](implementation/sitewide-sharing-plan.md) — shared controls, address preservation and release checks
- [Committee money refinements](plans/committee-money-refinements.md) — coordinated source-label and money-card refinements
- [Committee empty-year refinements](plans/committee-empty-year-refinements.md) — missing figures, contribution terms and filed-report navigation
- [Committee record delivery](plans/committee-record-redesign.md) — committee layout, filing lists and release checks
- [Campaign services presentation](plans/campaign-services-presentation.md) — approved public offering, delivery checkpoint and deferred client arrangements
- [Debate hosting service](plans/services-debate-design-review.md) — accepted service addition, screen and print comparison, and release checks
- [Money races delivery](design/money-races-build-plan.md) — accepted race-page scope and completion checks
- [Payments by year release evidence](operations/2141-payments-by-year-checkpoint.md) — real-row checks and remaining wording boundaries
- [Refund-card release evidence](operations/2147-refund-card-checkpoint.md) — source corrections, metadata recovery evidence and the separate historical-data hold

## Sources and verification evidence

These are dated findings or source-backed references, not claims that old measurements
still describe today's service. Keep the evidence and its limits together.

- [Campaign-finance calendars](evidence/campaign-finance-calendars.md) — official filing schedules supporting date rules
- [Money speed measurements](validation/money-speed-execution-2026-09-07.md) — measured request costs and the scope of the speed work
- [Lobbyist result update checks](validation/lobbyist-stable-results-2026-09-19.md) — browser checks for retained results, retry and prepared pagination
- [Tracked bills on phones](verification/1007-tracked-bills-phone/README.md) — narrow-screen removal checks
- [Track button checking state](verification/1013-track-button-forms/README.md) — button behavior while saved status loads
- [Track button failure state](verification/1021-track-button-couldnt-check/README.md) — recovery when saved status cannot be read
- [Build-tool security evidence](verification/1493-build-tool-security/README.md) — the release-tool security check and its limits
- [September dependency security repair](verification/2026-09-18-dependency-security.md) — patched packages, required scans, limited exceptions, and release checks
- [Board source comparison](verification/1662-board-source-comparison/report.md) — saved official-file comparisons and missing-row evidence
- [Navigation checks](verification/1698-nav-revision/README.md) — menu and account-control screenshots
- [Exact-name connection checks](verification/2145-exact-name-connections.md) — limits on connecting records by a filed name
- [Donor-state checks](verification/2146-donor-state-reference.md) — reference results for filed donor-state values

## About this folder

- [How `docs/` is organized](folder-structure.md) — the folder layout and where a new doc goes
- **How these are kept current** — see "Keeping docs current" in [`CONTRIBUTING.md`](../CONTRIBUTING.md). Short version: a doc that describes behaviour names the code it describes in a `<!-- describes: -->` comment, and CI then fails any PR that changes that code without one `Docs check:` line saying what the author concluded. Selected guides also opt into a free check that exact quoted labels, colours, and settings still appear in that code. If you write a doc that describes how something behaves, give it that comment. The folder check requires every retained Markdown document to be reachable from this index and rejects committed design exports anywhere in the repository.

- [Carlson contribution-record review](research/carlson-contribution-record-review.md) records the dated evidence for the open source-count comparison.

- [Unconcealed email signup](product-onboarding/unconcealed-email-spec.md) — explicit research consent, preferences, unsubscribe and manual delivery.
- [Unconcealed delivery plan](implementation/unconcealed-plan.md) — implementation ownership, API contract and release checks.
- [Unconcealed keyboard design prompt](design/unconcealed-keyboard-design-prompt.md) — approved interaction corrections and the bounded Design update.

- [Events section and Forward Debate delivery](implementation/forward-debate-events-plan.md) — event announcement, signup, image and release checks.
