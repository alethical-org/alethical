# Alethical.AI — architecture and access decisions

<!-- describes: alethical/api/routers/finance_identities.py, alethical/api/services/identity_confirmations.py, alethical/api/services/finance_identity_directory.py, alethical/api/services/finance_station_checks.py, apps/alethical-ai/src/App.tsx, apps/alethical-ai/src/routeLoading.tsx, apps/alethical-ai/src/api/read.ts, apps/alethical-ai/src/parts/CampaignFinance.tsx -->

**Net:** Alethical.AI is a sign-in-only research product for law firms and their
political committees. It runs on the same records, database, server and product rules as
alethical.com; only its screens are separate. Every verified account can research and save its own work. Explicit editor grants protect shared records and private originals.

Alethical.AI's primary address is [alethical.ai](https://alethical.ai).
Links to [alethicalfinance.com](https://alethicalfinance.com) and
[finance.alethical.com](https://finance.alethical.com) redirect to the same page on
the primary address.

The Alethical.AI app lives in `apps/alethical-ai`. Existing API routes, database names
and browser storage keys keep working for signed-in readers and their saved work.

## 1. Built once, used by both sites

| Layer | Where it lives |
|---|---|
| Collection of every source (Campaign Finance Board, lobbying, Legislature, Secretary of State, FCC station files) | `alethical/pipeline/`, the scheduled jobs in [jobs-and-scripts.md](../operations/jobs-and-scripts.md) |
| 1 database | `alethical/db/models.py`; [db-schema-system-design.md](db-schema-system-design.md) |
| Checks and confirmations: committee matches, station-file facts and connections, identity confirmations | `legislator_campaign_committee`, `identity_confirmation`; station files: `tv_ad_fact` and `tv_ad_connection` on alethical.com's public copies, `finance_tv_fact` and `finance_tv_connection` on originals, checked in Alethical.AI |
| Calculations: totals, reconciliations, record counts | `alethical/api/services/` |
| Product rules: cite or refuse, no money chains, missing never zero | [`.claude/rules/grounded-answers.md`](../../.claude/rules/grounded-answers.md) |
| Sign-in | Supabase Auth ([backend-stack.md](backend-stack.md) §4) |
| Server endpoints | 1 set. Alethical.AI checks the signed-in account and its permission for the requested data; there is no Alethical.AI copy of a public endpoint. |

Alethical.AI is for finding connections between money, people and policy. Ask (cited answers
about bills), tracking with update emails, and Alethical's research and guides are not part
of Alethical.AI.

Alethical.AI's own routes sit under `/api/v1/finance/`. Every route except the public landing
counts (§9) needs the access check, and its answers are
private with `Cache-Control: no-store`. Behind the access check
(`alethical/api/routers/finance.py`): `GET /access`, and
`GET /suggestions?q=&request_id=`, which returns only the names, context and links the
dropdown needs, from 3 characters, in one pinned database view
(`alethical/api/services/finance_suggestions.py`). It shares Alethical.AI name eligibility,
source completeness and direct-first ordering, without computing directory totals or
lobbyist donation amounts. Bill suggestions use literal typed-word containment in the
held title, short title and description; bill numbers remain exact. Spelling correction
and stemming on the full bill search remain separate. `request_id` returns unchanged;
new typing invalidates and cancels older work immediately. The mounted field may reuse
20 recent successful queries for at most 60 seconds within one account/token scope,
clearing on scope change, unmount or access refusal; no disk or shared HTTP cache is used. Media buys (§6) answers under `/media-buys/`
(`alethical/api/routers/finance_media_buys.py`): `counts`, `sources`, `recent`, `browse`,
`connections`, `files/{key}` with its original page images at `files/{key}/pages/{page}`,
`folders/{key}`, `agencies/{key}` and `stations/{key}`, and records checks on an original
version at `files/{key}/versions/{content hash}/` (`target-preview`, `facts`,
`connections`) and withdraws them at `facts/{id}/withdraw` and `connections/{id}/withdraw`
([tv-ad-records-guide.md](../product-onboarding/tv-ad-records-guide.md), In Alethical
Alethical.AI). Identity confirmations (§4) answer under `/identities/`
(`alethical/api/routers/finance_identities.py`). The access check reads the account and editor grant through its own short
database session, so the money search still reads its whole answer from 1 instant of the
database.

### Opening election research without loading every page

The public landing page sends its approved copy and real links in the first HTML response.
The build renders the same component the browser activates. Counts and source dates load
from the API. Private addresses still start with an empty shell and the usual access check.
The sign-in screen, access states, navigation shell and Dashboard load at startup. Alethical.AI loads only the Supabase sign-in client. Its data reads go through the
Alethical.AI API. Browser font addresses include a content hash so repeat visits reuse the
same files until the font changes. Other private pages load when opened, after the existing access and editing
checks. A cold election visit therefore downloads its own shared dependencies rather
than every Alethical.AI page. The shell stays available while page code loads. Heading
focus and saved Back/Forward scroll wait until the destination mounts; initial visits
and in-place search retain their existing focus behavior.

A failed code or stylesheet preload offers an explicit reload of the current address.
The failure remains across private navigation until that reload: Vite can remember a
failed stylesheet as already requested, so merely opening another page could render
it without styles. A record rendering error instead resets when the address changes,
without remounting healthy in-place searches.

Candidate/profile headline figures and campaign account cards share only identical
pending year requests. This is opt-in in `useAccountYear`; other reads remain
independent. Sharing is scoped to API, account, exact path, revision and response shape.
Held and pending reads belong to the signed-in account, not to its sign-in token: the token
renews about every hour, and a renewal never cancels a read or loads the page again. Each
request sends the newest token, and a refusal for a token renewed while the request was
out is asked again once with the new token.
Each subscriber keeps its own validation, state and retry; the last subscriber leaving
cancels the transport. A retry starts fresh. Completed-answer lifetime stays 60 seconds;
older pending work cannot replace a newer cached answer or refill a cleared cache.
Each card still selects its own registration from the returned year, and existing
headline/year selection remains unchanged. This does not cache a source verdict across
server requests or change server authorization.

### Paged lists name the source state they read

Every paged Alethical.AI list answers `version`, a 16-character token for the exact source
state it read (`alethical/api/services/finance_versions.py`): `/connections`, `/payees`,
`/people`, `/identities`, `/identities/queue`, `/media-buys/browse` and
`/media-buys/queue`. A request that sends a `version` back is refused with 409, type
`records-changed`, "These records changed. Reload the list.", once anything that list
reads has changed, so pages read before and after a change are never joined. The token
covers only that list's sources: the published payment release (its files never
change), identity changes (every one writes an identity event), reviewed campaign
accounts and legislator names, the lobbying release, station files and their checks,
copy review state, accepted/rejected expense links, machine-read facts and searchable
page text. People covers
legislators, service periods, their session/chamber/district references, candidacies,
public persons, their reviewed candidacy and service links, identity entities and
confirmations, and the Minnesota date used for current/past membership. The page and
token share one clock reading. Mutable tables use ordered row keys and
PostgreSQL row revisions (`xmin`) rather than observation timestamps alone, avoiding
a read of every saved text body. These opaque tokens may invalidate conservatively
after maintenance; they are not record IDs. Each token is read in the request's
pinned view before the list, so token and page describe 1 instant. An already-open
transaction without a stable snapshot is refused with 503, never treated as pinned.
A changed token says only that something the list reads changed, never what. Reads that already take a pin
keep it: `release_id` on the money reads and payments under a name, `snapshot_id` on
identity records.

The `invoice_links` mark covers checked Alethical.AI/public-copy facts and connections,
copy withdrawals, public publication state, exact FCC documents and expense-link decisions.
It deliberately excludes extraction suggestions and page text, which the checked-invoice
reverse reader does not use. Combine it with money and filing-register marks for payment
pages carrying invoice links; those lists still reject any change to their read evidence.

### People records

#### Member vote history

The profile vote list reads existing legislative records through
`GET /api/v1/legislators/{legislator_id}/votes?history=true`. It accepts a held legislator's
slug or UUID, never a spelling group or an unconfirmed person match. A person profile
can use it only through its confirmed legislative link. This is a read service for
the approved profile expansion; its screen still needs design review and approval.

The [shared API contract](backend-api-system-design.md#get-apiv1legislatorslegislator_idvotes)
owns session scope, source fields, paging and version checks. Alethical.AI keeps the recorded
motion and source with each vote and never treats it as a stance on the whole bill.
Alethical.AI access still governs its profile and confirmed identity links; the shared route
serves only public legislative records. This adds no imports or identity confirmations.

#### Directory and confirmed links

Candidate and legislator rows include `person_links: [{id, name}]` for validated
public-person links, or an empty array. Matching spelling and a bare legislator foreign
key are never link evidence. A candidate may have several individually reviewed person
links; a consumer must not silently choose one. The directory keeps the candidate or
legislator as its row target and uses link presence for the profile-link cue.

Person rows include `confirmed_record_count`, an integer including zero. It counts the
same distinct validated candidacy records, held service records and active lobbyist
identifier confirmations shown by the person profile, never payment coverage or research
articles. A service record retains its own current/former/unknown status; counting its
link does not assert current service. Identity merges retain their active confirmations;
withdrawn public-person or lobbyist confirmations do not add to the count. A changed
candidate identity or reviewed legislative source invalidates the corresponding link.
The count describes the person's full linked record set, independent of filters that
selected that person for the directory page. These metadata reads share the page's
snapshot and version token, including confirmation, candidacy-link and service changes.
`record_notes` breaks the same validated entries down: `candidacy_years` (each
distinct candidacy election year, newest first), `services` (each service's `office`
and `voting_area` as the record holds them, with the status the person profile shows
today and in the profile's order: a held "current" record whose term has ended reads
"unknown" with `current_service_confirmed` false, and an "elected" record carries
`current_service_confirmed` and `expected_start_passed`) and `lobbyist` (whether an
active lobbyist confirmation counts). Its items need not add up to the count: years
are distinct and several lobbyist records are 1 flag. A link that stops validating
leaves the note as it leaves the count; nothing is parsed from free text.

`GET /api/v1/finance/people` pages held candidacies, public person records and
legislative records as separate kinds, even when their names match. Alethical.AI name discovery
includes likely spellings, the typed words without accents, common nicknames and the
formal names behind them as whole words, and names missing a typed middle initial
("Mark W. Koran"; never with a comma or a number typed), without combining identities; stable paging and whole-filter
counts apply to every kind. Search also
matches a candidacy's held voting-area text and a legislative service period's district;
no district is inferred for a bare public-person name. A complete query such as
`District 32A`, `House District 32A` or `Senate District 12` matches the exact held
code after case/space normalization, not a substring of another district. An explicit
chamber must match that same service period. A candidacy must hold that chamber in its
own voting-area label to match an explicit-chamber query; an unqualified label cannot
borrow it from another record. Other text includes likely name spellings while voting-area
matching stays literal. Candidate filters use the election
year and date; legislative filters use current or former service evidence.
Current Legislators requests `verify_roster=true` alongside the incoming roster.
The signed-in list reads the term status and members together. A pending transition
returns no current names. Hold the list until the roster check succeeds. If promotion
overtakes a list request, read the list again after confirmation. Servers without
a status still require the ordered check. Past and all-service searches stay independent.

Exact `party` filters read the candidacy's party or a legislative period's party;
`office` selects candidacies by their held office text, and `chamber` selects legislative
records by `house` or `senate`. Neither filter borrows facts from another record kind.
A legislative party/chamber/district combination must match one held period, not fields
from different terms. These filters describe held records, not current office or party.
`matching_periods` carries their matching evidence so a screen can label a historical
match honestly; `periods` keeps the full held history. `parties`, `offices` and `chambers`
list distinct held values for the selected record kind, independent of the current search,
so an empty result does not erase the available choices. Candidate rows carry the held
`party`; missing values stay null. Each legislative record carries its held seat, party, source and
personal service dates. Missing personal dates stay null, never session dates.
An ended older term does not establish former service when a later term is undated.
When sibling sessions leave the latest service ambiguous, status remains unknown.
This directory reads no private account, address or claim information.

## 2. Built separately

- **Alethical.AI's screens.** Alethical.AI has its own look and shows more than alethical.com
  (original station files, unconfirmed printed names, evidence panels), so a page that
  exists on both sites is drawn, built and tested twice. Nothing else is.
- **Alethical.AI's front end is its own React web app** (`apps/alethical-ai`), not a themed mode of
  the alethical.com app. A shared mode would tie every release of 1 site to the other and
  hold Alethical.AI to the public app's phone-first framework (React Native for web).
- **The code that decides wording and figures is shared.** The workspace package
  `@alethical/shared` (`packages/shared`) is the single import point for alethical.com's
  display and wording modules, so a wording or display rule changes in 1 place. Alethical.AI
  imports them only from it, 1 subpath per module (`@alethical/shared/moneyFormat`). The
  files stay where they are, under `apps/frontend/src/lib`, `apps/frontend/src/hooks` and
  `apps/frontend/src/data`, and the package re-exports them; alethical.com keeps importing
  them directly and switches to the package file by file as each file moves into it.
- **The package offers a module only when Alethical.AI's own build can use it.** Nothing it
  imports, directly or through its own imports, may reach React Native, Expo, React
  Navigation or alethical.com's navigation, providers, screens or components; read Expo's
  build-time `process.env` or `__DEV__`; or have a platform-specific twin such as
  `supabase.web.ts`. `packages/shared/test/importGraph.test.mjs` fails otherwise, and the
  package type-checks under Alethical.AI's compiler settings. The API client
  (`apps/frontend/src/data/api.ts`) imports React Native, so the package offers only its
  response types (`@alethical/shared/data/types`).
- **1 guide per data feature**, with a short section for each site's differences, rather
  than a second guide per site ([workflow.md](../../.claude/rules/workflow.md) rule 6).

Alethical.AI's legislative reads (`alethical/api/services/finance_records.py`) list the sitting
Legislature's committees and each committee's members and roles, each member once:
`roles` lists every role held and `role` is set when exactly 1 is. Member districts come
from service in that committee's session and chamber; ambiguous districts stay unknown.
`roster_copied_at` dates the latest complete successful roster copy for that session,
not a later page request or a partial collection. Bill authors use the bill page's own
formatter and keep the chamber whose file named each author. Bills use their plain-language
title, or their number when none is held, and carry their status. Each legislator carries
`link_state` and reviewed accounts, including the office each account registered for.
Money remains per account and year; it is never added across members.

### Money reads and exact printed names

`alethical/api/services/finance_money_reads.py` supplies read-only routes under Alethical.AI's
existing access boundary. All reads preserve missing amounts and source dates under
[grounded-answers.md rule 12](../../.claude/rules/grounded-answers.md). Source files no longer
held produce an unavailable state, never a zero. A requested release that changed returns
409 so a caller reloads rather than joining pages from different copies.

- `/candidates/{id}/campaign-finance` and `/campaign-finance/years` reuse the account/year
  readers after checking a reviewed candidacy-to-person link, a confirmed account covering
  the election year, and the Board's held office and district against that candidacy.
  Only that account set can appear in its historical years, each still subject to the
  existing reviewed or filed year coverage. Missing seat or identity evidence means
  unconfirmed; names alone never create a link. Both responses add `register_contest`
  only when those accepted Board rows hold one exact office/district pair: `office`,
  `district`, candidacy election `year`, and the register's existing contest `anchor`.
  Missing or ambiguous evidence yields null. Changing the requested payment year never
  changes this contest year; consumers link only the matching selected year. Two accounts
  for the same exact seat share the one contest, without combining their money.
- `/committees/{number}/report-figures?year=Y` lists the held catalogue's filed report names
  and effective amendments. A catalogue entry without an amendment marker is not proof
  of filing. The latest held cumulative figures attach only to a unique regular report
  whose period end matches. Older or ambiguous reports keep null figures.
  The Board viewer identifies a period, not an amendment. For amended reports, label
  these as Board totals, give their copy date when known and explain that inclusion
  of the amendment is unconfirmed. Keep the selected edition and the itemized year
  distinct on committee profiles, account cards and All years. Total receipts,
  complete contribution lines and total expenditures require the official calendar's
  period start. Beginning and ending balance dates come from their own printed labels;
  an undated balance is withheld. Expenditures are never relabelled as all
  disbursements. Filing dates never come from period ends. Retained figures keep their
  own copy date. `figures_reason` is null for a uniquely matched report, otherwise
  `missing_filing` (no held financial-figures row), `missing_reported_through`,
  `special_election`, `missing_cutoff`, `cutoff_mismatch`, or `ambiguous_cutoff`.
  These describe missing or mismatched held evidence, never a failure to file.
- `/committees/{number}/payments` inside Alethical.AI reuses the public raw payment reader,
  with identical rows, amounts, paging, source/release dates and disclosure attachments.
  On outgoing rows, `recipient_type` is a held register kind only for an exact receiving
  registration on a `Contribution` row; no name or processor identity creates it.
  `recipient_type_source` carries its register snapshot, own copied date, source URL
  and retained flag. This is current or retained register metadata, not a claim about
  the recipient's kind in the payment year. Missing evidence gives null fields.
  Both the raw Alethical.AI read and grouped payment list return a `version` covering
  the money release and held filing-register snapshot, read in one pinned view.
  Later pages send it back; a register change alone returns `409 records-changed`
  even when the payment release is unchanged. The public payment response remains unchanged.
- `/committees/{number}/payment-groups` pages exact named groups for one filing year and
  direction, with whole-filter group/payment counts and itemized amount before paging.
  The same missing-amount and complete-period rules apply to that whole-filter total.
  An optional exact source `record_number` locates its complete group and exact row
  offset for a notice link, even beyond its first preview page.
  With `direction=made`, `tab=made` contains only filed `Contribution` rows and
  `tab=expenditures` excludes them, matching the approved disjoint Committee tabs.
  Omitting the tab still returns all outgoing rows. Made groups carry the same
  exact-register recipient type/source fields as the raw Alethical.AI read; tab counts
  cover the full year before page filtering.
  Contribution categories stay separate; candidate committees belong with committees
  and funds; outgoing transfers retain the receiving committee's filed number. Unnamed
  records stay individual. A sum is withheld if any amount is missing; every shown sum
  has a complete date span or the held filing-year span, never a substituted transaction
  year. Each group includes its first 50 rows; `/group-payments` reads the remaining rows
  by its opaque key and release pin. Matching filer links use the existing own-money
  availability check. Statement evidence stays attached to the contribution rows.
  With `year=all`, the result instead pages compact group summaries separated by
  filing year. Sorting and name filtering apply before paging. Open the year for
  source rows and attachments. A payment locator requires a numeric year.
- `/committees/{number}/report-figures?year=all` returns the held reports by year,
  newest first. Each year uses the same unique cutoff match as its numeric read.
  The committee profile and member account cards keep these figures separate.
  Missing records and unmatched reports never supply a zero or a cumulative total.
- `/employers?q=...` searches exact printed employer spellings with at least 3 characters,
  with donor-name and record counts, plus current organization-confirmed record coverage.
  `/employers/donors?name=...&include_spellings=true` pages donor groups across the chosen
  employer spelling and strong variants. Each donor name appears once; unnamed records stay
  individual. The exact-only API default remains available. `spellings` lists the included
  names; `donor_name_count` excludes unnamed rows. `/employers/donor-payments` pages each group's source rows.
  Loans remain loans, missing amounts remain null, and nothing is summed as employer money.
- `/payments-under-name?name=&role=` (`alethical/api/services/finance_payments_under_name.py`)
  serves alethical.com's own payments under 1 exact printed name, unchanged: rows, order,
  paging, counts and states are `/campaign-finance/payments-under-name`'s. Each payment
  adds its `fingerprint` (the server's, never recomputed by a client), the `identity`
  standing today for the active confirmation holding that fingerprint under this exact
  spelling and role, or null, its `evidence` (file, saved copy, record number, address,
  copy date) and its `excerpt`: every column of the row in the file's own order, as
  [the file's column label, the held value]; text is as printed except that a blank cell
  is null, and amounts, dates (YYYY-MM-DD) and years are the values the loader parsed,
  not the file's own bytes. Each source row appears and counts once. With nothing
  published, or a published release whose files are gone, the answer is
  `state: unavailable` with no count, as on Alethical.AI's other money reads; a `release_id`
  pin is then refused with 409. `identities` lists
  each identity holding records of the spelling in scope with its count. `filer` narrows
  rows and every count to 1 filer's own filings; `year` filters on the file's Year; a
  `release_id` pin answers 409 once the Board's file changes. Employer rows carry the
  employer fingerprint, so a donor-name claim never confirms an employer spelling. Nothing
  is summed.
- The existing payments-under-name readers return a whole-filter `total_payments` for
  contributor, vendor, independent vendor and employer roles, including past-last pages.
  Their source files and meanings stay separate; the count does not turn a printed name
  into an identity or its rows into a money total.

Alethical.AI browsing adds `/name-spellings` to find strong complete-name variants, with a
release pin and the same role/filer/dataset boundaries. Donor candidates may omit a
single middle initial, or print the initial of the other spelling's full middle name,
when the rest of the name agrees. Nicknames never form a spelling group. It never writes identities or
changes `/payments-under-name`'s exact source-row reader. Main pages load each spelling
separately, retain exact rows during variant loading/failure, and show no combined money
total or confirmation status. Secondary `/similar-names` accepts repeated `exclude_name`
values for groups already displayed from the same source copy, before closest-first
paging; loading or failed groups remain comparison links. Agency comparisons use
`exclude_key` with the station-state version. Agency `/spellings` uses the station-state
version pin; its file/version deduplication retains every other source spelling. Existing
identity confirmation, merge, split, withdrawal and TV-file checking tools remain shared
and available to eligible signed-in accounts.

Alethical.AI-only discovery routes opt into the bounded word-spelling matcher, installed by
migration `0088_finance_word_spelling` before the new reader deploys. Public routes
retain their previous semantics. Search suggestions have direct matches first; explicit
sorts govern all matches on directory and payment lists. Numeric identifiers and district
queries stay literal. The full approved behavior and checks are recorded in
[Alethical.AI spelling results](../design/finance-name-spellings-build.md).

Identity record pages also carry source address/copy date and display-only filer name,
number, link availability and printed transaction types. These fields never change a
fingerprint. Conflicting names or types on repeated fingerprints remain distinguishable;
no unresolved filer number becomes a link.

### Party-approved spending for candidates

The signed-in `/api/v1/finance/investigations/approved-spending` reader uses
the party's Schedule B2B–CAN. Each itemized row carries the paying party, the
benefiting committee's registration, the printed vendor and purpose, the
date, amounts paid and unpaid, the report edition and the original page.
Equal amounts and dates can occur on separate filed rows. Direct expenses,
independent spending, contributions on B2A–CAN and the candidate's receipt
each keep their own figures.

Filter by year, paying party, benefiting candidate and exact vendor. A vendor
substring search is also available. The default uses the regular election
series. Select `series=special` for special elections. The current view
first selects the Board's latest listed amendment for each report. It counts
a cumulative period once and exposes missing or partly overlapping coverage.
A specific filing ID opens the retained edition and lists other held editions.
Totals cover the selected itemized rows before pagination. Related candidate
receipts identify their own report edition.

For example, the Republican Party of Minnesota reported paying Strategic
Media Services, Inc. $501,760 for Demuth on September 29, 2026. Her campaign
recorded $501,760 in kind and $0 paid. Keep the two records linked and retain
the original payment in the party's scope. An invoice or airing needs its
own evidence. [Party schedule, page 32](https://cfb.mn.gov/rptViewer/Main.php?do=viewPDF&year=26&type=ptu&period=E&se=0&regnum=20008&amend=0#page=32)
and [candidate expense, page 225](https://cfb.mn.gov/rptViewer/Main.php?do=viewPDF&year=26&type=pcc&period=E&se=0&regnum=19287&amend=0#page=225).

The [index command](../../scripts/index_party_approved_spending.py) plans its
scope by default. A release can limit imports by year, period and repeated
`--payer`. `--apply --batch UUID` reads the current official register and
adds reconciled source rows. Replays preserve separate printed rows and
versions. `--history` also reads earlier amendments listed by the Board.
`--rollback-batch UUID` previews that batch's additions and `--apply`
restores the previous index. An unreadable original or an unknown amendment
stays unavailable.

### Exact matching station invoices

Alethical.AI’s committee `payments` wrapper adds `matching_invoice: {key, version, page}`
only to an expenditure row with one unique checked invoice destination. The evidence
must name the exact expenditures dataset, source snapshot, content hash and row, still
match the published source, and point to a held station-file version. The file’s standing
checked document kind must be Invoice, with no conflicting kind. Alethical.AI and non-draft
copy checks use the same correction and withdrawal rules as the station-file reader;
an accepted expense link that is later rejected no longer qualifies. No payee name,
date or amount can substitute for that evidence. No private check notes or reviewer
identity are returned; public payment responses stay unchanged.

The link opens the exact file version and evidence page. A collapsed payee group shows
a link only when its rows yield one distinct destination; differing destinations remain
on their own expanded payment rows. Missing or ambiguous row evidence produces no link.
The made-payment paging token includes `invoice_links`, so a withdrawal between pages
requires reloading instead of mixing old and new checks. That mark excludes extraction
suggestions and machine-read page text, which this projection does not use.

### Campaign register filters

The shared `/api/v1/campaign-finance/committees` reader accepts exact filed `party`
only with `kind=candidate_committee`; other kinds ignore it and echo `party: null`.
`candidate_parties` lists distinct nonempty held candidate party strings, including
retained registrations, independently of search, status, selected party and paging.
Case and spaces stay source-exact; a name never supplies a party. `held_by_kind` and
`held_register_total` count all held rows for full-directory tabs, while existing
`by_kind` and `register_total` continue counting the current register only. A missing
or replaced register returns null options and counts, never a false empty set.

A retained registration's `captured_at` is its last-listed copy time: ingestion writes
the source snapshot's fetch-completion time when received and preserves that timestamp
when carrying the row forward. It is not the later register copy's timestamp or the
registration date. A missing captured time stays unknown; the client never borrows the
current snapshot date for the last-listed caption.

### Recorded connections

`alethical/api/services/finance_connections.py` serves `/connections` inside Alethical.AI's
access boundary. It combines direct recorded contributions, payments, reviewed campaign
accounts, lobbying registrations and checked original station-file relationships. It
never infers that one payment funded another. Station-file relationships carry no amount.
Outgoing committee contributions use the separately filed recipient, never a processor's
confirmed identity. A recipient without held filer evidence remains a printed name.

Graph nodes retain the exact printed spellings behind their loaded confirmed-name
relationships, the held filer registration kind, and a station file's first-saved date.
Filed positions remain on independent-spending relationships, with missing-position
record counts; they never become a person's stance. Map labels grow and preserve exact
source spaces, and the table carries the same metadata. Pagination resets when filters
change. Its version includes the live filing-register pointer and latest summary row ID,
so a same-release metadata rebuild cannot mix pages. Summary writers must continue to
hold `PUBLISH_LOCK_KEY` and delete/insert rows, never update metadata in place; the indexed
latest-ID read conservatively invalidates even an unrelated summary rebuild.

Money groups are read from `cf_graph_money_summary`, 1 row per distinct set of node
inputs (filer number and name, printed name, donor number, payment type, named
transfer), exact independent-spending position and filing year of each saved payment file, with its record count, signed
amount sum, missing-amount count, first and last dates and undated count
(`alethical/pipeline/campaign_finance_graph_summary.py`). A publish writes a file's
summary inside the same transaction as its rows, a rollback writes any it lacks, and
pruning a file's rows removes it; a file with no summary rows is grouped from its raw
rows, so a deploy before the one-time catch-up (`scripts/build_finance_graph_summary.py`)
is slow and never wrong. Nothing in the summary resolves an identity: registered-filer
checks and identifier confirmations are applied over its inputs when the graph is read,
and a printed name with an active record-level confirmation is read from its raw rows
instead, so a confirmation covering some of a name's records stays exact. On the
contributions and expenditures files those raw reads are found by each confirmed name's
index, so their cost grows with the number of confirmed names; the independent-expenditures
file has no vendor-name index, so a confirmed name there reads that whole file (about
41,000 rows). The 2 sources answer alike, payload for payload
(`alethical/tests/test_finance_graph_summary.py`). To undo the summary, empty
`cf_graph_money_summary` first (reads then group the raw rows), then revert the code,
then downgrade migration 0081.
The nullable `position` summary column added in migration 0085 keeps the independent
file's exact `for_against` text as another grouping dimension, including whitespace;
it does not turn that text into an inferred stance or candidate link. Other files
have no position. Old summaries keep null until an authorized rebuild from their
saved source rows; null means the position is not held here, never proof that none
was filed. Migration 0085 only adds the column and never rebuilds summaries or moves
a live pointer. Reads must combine position groups without multiplying money or
record counts. Deploy the column before its reader/writer code. Undo behavior with a
forward release retaining migration files 0084/0085 and the additive schema; an older
API image is not a safe rollback because readiness requires matching migration heads.
Drop the derived column only after deploying compatible readers/writers and planning
the migration rollback. Source payment rows retain the text.

Before rebuilding only `independent_expenditures`, verify migration 0085 and both
0084 indexes, the current source snapshot and its complete raw rows; retain a backup
of that snapshot's derived summary. The summary script's dry run selects files but does
not prove schema readiness or rebuilt totals. The actual rebuild holds the publication
lock, rechecks the current source and replaces rows in one transaction. Confirm an
actual rebuilt result, unchanged live pointers, matching signed amounts and record,
missing-amount and date counts, exact position groups, and invalidation of old page
tokens. A changed-release skip can exit successfully without rebuilding. A failed
transaction retains the old summary. If a later restore is needed, hold the same
publication lock and recheck the snapshot, then insert restored groups with fresh
row IDs so page versions change; never replay old IDs or update groups in place.
Before the summary, every broad request re-read all 1.07 million payment rows (469 MB
against a 256 MB buffer pool) and spilled to temp files: 14 s for the first signed-in
page, 6 to 7 s repeated, against the client's 10 s limit (2 Nov 2026).

Broad money reads first count and page exact relationship keys in SQL, with the same
complete ordering as the other relationships. Repeated node inputs are grouped before
resolving their names and identities; per-record confirmation joins still happen
before that grouping. A final distinct step combines raw inputs that resolve to the
same nodes. The key page is merged with non-money relationships before amounts and
periods are calculated, so only the returned money edges receive those calculations.
The metrics join has at most the requested page size, capped at 200; its parameter
count cannot grow with the page offset or the number of non-money relationships.
The key window can include as many extra rows as there are non-money relationships;
that merge is not a fixed memory ceiling. Filtered reads retain their single grouped
count-and-page statement. Different roles for one identity remain separate relationships.
A request pins both key and amount reads to one database view and returns the source
copies. Source pruning between those reads cannot remove an already selected amount.
Missing sources are
reported separately while available relationships remain usable; held station files
without matching checks are an empty result, not an unavailable source.

Year choices cover every row of each saved file, including rows that cannot form a
graph edge: a summarized file's years are the years its publish measured
(`cf_snapshot.rows_by_year`), and a file without them, or without a summary, scans its
rows (for expenditures, 1 scan backed by a covering index that also yields the transfer
registration numbers). Only contribution rows supply transfer numbers. Held registration
sets use array parameters, keeping statement size bounded as the source files grow. None
of this caches relationships or weakens the per-record identity checks.

An unfiltered, all-year money graph can spill large grouped results to disk. One
database-wide transaction lock admits such a query to a larger hash budget at a
time, across API workers and the transaction pooler. The lock spans key selection and
amount calculation. Its `work_mem` is capped at
3500kB (or the existing lower value), `hash_mem_multiplier` is 8, and parallel
workers per query are capped at 1 (or the existing lower value). These are per-node
limits, not a ceiling on total database memory. Filtered reads keep their normal
settings. Another broad money read receives private, non-cacheable `503 service-busy`
with `Retry-After: 10`; no partial graph is returned. The admitted read restores
settings before returning, and transaction completion or rollback releases the lock
and all local settings. No pool-wide or database-wide defaults change. Request
timeouts require signed-in HTTP validation before graph acceptance; service timings
alone do not establish it. Slow responses remain backend acceptance work, independent
of approval to build the graph frontend.

## 3. Access

Alethical.AI accepts the same verified Alethical account as alethical.com. Anyone can register on .ai or sign in with Google or email and password, with no manual approval. New accounts can research public records, save searches, and write and export their own reports. Saved work belongs to the verified account ID. Each site keeps its own browser session. Sign-in, signup, and recovery use the .ai sign-in page and return readers to their requested .ai page.

The API verifies the current account on each protected request. An unconfirmed, banned, locked, or deleted account cannot enter. A missing or expired session gets a sign-in prompt. A temporary service failure offers a retry. Signed-in responses are private and cannot be shared by a cache.

### Editors and private originals

An editor grant permits changing shared facts and identity connections and opening restricted originals, including station files and text that contain personal details. The server checks this permission. Ordinary accounts can save their own work independently of that grant. The existing eligible team editors keep their grants. Opening an account, changing an email address, or joining the team does not grant editing. Editor identities stay in the private database. The team attribution flag controls what alethical.com can show about a check.

Use `scripts/finance_access.py grant-editor <verified-account-uuid>` to grant shared editing and `revoke-editor <verified-account-uuid>` to remove it. Revoking editing leaves ordinary research and personal work available. The legacy email grant command does not grant editing.

### Shared research access

The investor access code is retired. Existing shared sessions cannot access the service. Old investor sign-in bookmarks lead to ordinary sign-in. The investor information page remains available by its address.

## 4. Every tool has 1 home: Alethical.AI

- Checking station files (facts and connections) and confirming identities happen in
  Alethical.AI. Only editors can make changes or inspect restricted source material.
- alethical.com's administrator station-file pages and review screen
  ([tv-ad-records-guide.md](../product-onboarding/tv-ad-records-guide.md)) retire once
  Alethical.AI's media buys ship. alethical.com's administrator area keeps running that site:
  users, metrics, operations.
- Anyone who uses those alethical.com pages receives an editor grant for the shared checks before they
  retire.
- The public-copy preparation and approval steps belong to alethical.com. Alethical.AI can link readers to an approved copy. When a restricted original has no approved copy, readers can follow the official source directory.

### Identity confirmations

A confirmed person or organization (`identity_entity`) ties records together only through
confirmations (`identity_confirmation`) that name their evidence: a saved source row or an
official page, words quoted from it and the reviewer's basis. The evidence must print the
exact name or number confirmed, and the quotation (at least 3 characters) must stand inside
1 printed value; equal names or numbers are never enough on their own. The routes sit under
`/api/v1/finance/identities` (`alethical/api/services/identity_confirmations.py`).

- **A printed name is confirmed record by record.** A donor, employer, payee or
  independent-expenditure payee name covers only the records a person selects. Each record
  is kept (`identity_confirmed_record`) as a fingerprint: the sha256 of its record kind, its
  file and the printed fields below, which are stored beside it. The expenditure files print
  no employer, so their records have 5 fields.

  | Record kind | File | Printed fields fingerprinted |
  |---|---|---|
  | Donor name, employer name | Contributions | contributor, employer, recipient registration number, receipt date, amount, ZIP code |
  | Payee name | Expenditures | payee, paying committee's registration number, date, amount, ZIP code |
  | Independent-expenditure payee name | Independent expenditures | payee, spender's registration number, date, amount, ZIP code |

  Every read matches the fingerprints against the Board's current file, never by copy or row
  number, so each refresh re-matches them. Identical repeated rows print the same facts and
  share 1 claim. A fingerprint that matches no current row stays and shows as no longer in
  the Board's file. A record added later is never covered until someone confirms it. The
  database lets each fingerprint belong to only 1 active confirmation. `GET /records` lists
  the current records printing a name in stable pages of whole fingerprints, each with
  the confirmation and identity standing for it. Pages include the full matching row
  and fingerprint counts; identical repeated rows stay together. The listing accepts
  `page`, `page_size` (100 by default, at most 500), `year` and a `snapshot_id` pin;
  a changed source copy refuses a pinned page and asks the reader to reload. Selections
  across pages send their fingerprints. The "All records" and "{year} records" choices
  send `record_selection` with the displayed `snapshot_id` and optional `year`; the
  server selects every matching unconfirmed fingerprint, including names over 5,000
  records, and refuses a changed source copy. Only the resulting fingerprints are
  stored; a record added later is never covered. Explicit selections have a 16 MiB
  request limit, with a refusal naming Alethical's limit and the quick-selection route.
  An identity's `printed_names` gives "Confirmed for {k} of {n} records" for each name.
  Printed keys retain surrounding spaces exactly: `" Target "` and `"Target"` are
  separate source spellings for listing, evidence matching and confirmation. Their
  reads use `GET /records`, which can return several identities, not the identifier-only
  `GET /lookup`. Blank or unsavable keys remain invalid; no name normalization or
  similar-name identity matching occurs.
  The records reply keeps active coverage in `identities` and adds `history_identities`
  (id, reference, kind and name) for owners of withdrawn confirmations of that exact
  spelling and record kind. History owners keep their original ids after a merge or
  split. Clients load those identity reads for History without treating them as active
  coverage or merge choices; history stays discoverable on a fresh visit after every
  confirmation was withdrawn, regardless of the current record page or year filter.
- **The confirmation queue groups exact spellings, never inferred identities.**
  `GET /queue` accepts `record_type` (`all`, `donor`, `employer`, `payee`), `status`
  (`unconfirmed`, `confirmed`, `all`), `q`, `page` and `page_size` (50 by default,
  at most 100). Contributions, expenditures and independent expenditures stay
  separate, even when they print the same name. Each row gives current record and
  confirmation counts, actual years and dates, missing-amount count, source copy,
  source URL and copy date. Any missing amount withholds the figure, following
  `campaign_finance_reader.Bucket.rows_missing_an_amount` and
  [grounded-answers.md](../../.claude/rules/grounded-answers.md) rule 12; complete
  figures sort highest first and withheld figures follow them. `period_basis` is
  `dates` when every record has a date, otherwise `years` when every record has its
  held filing year, otherwise null and the amount is withheld. Filing year and
  payment-date year can disagree, so a missing filing year is never derived from
  a date. `amount_state` distinguishes `reported`, `incomplete_amount` and
  `incomplete_period`; `undated_records` counts records lacking both year and date.
  The queue includes employer spellings separately from donor and payee spellings.
  `identity_count` counts distinct identities standing today for its current
  confirmed records, following merges and splits without counting withdrawn claims.
  A partly confirmed name remains in the unconfirmed queue; an empty filtered list
  says no names match, never that every name was reviewed.
  Per-name totals come from `cf_identity_name_summary`: 1 row per exact printed name,
  kind and saved file, with records, signed amount, missing amounts, undated records,
  the counts of records with a date and with a filing year, and first and last years
  and dates (`alethical/pipeline/campaign_finance_name_summary.py`). A publish writes
  a file's rows and a completion marker per file and kind
  (`cf_identity_name_summary_build`) in 1 transaction, a rollback writes any it lacks,
  and pruning removes both. The queue reads a kind from the summary only where its
  marker exists, so a complete build with no names lists nothing, while an absent or
  partial build is grouped from the raw rows; every read still refuses a file whose
  rows are gone. Confirmations, coverage, identity counts, merges and splits are read
  at request time over the raw rows and never stored. The list version covers each
  build's revision, so pages from 2 builds are never joined. The 2 sources answer
  alike, page for page (`alethical/tests/test_finance_name_summary.py`). Files loaded
  before migration 0087 are caught up by `scripts/build_finance_name_summary.py`,
  whose dry run counts the names it would write and whose `--remove` undoes it by
  deleting the markers before the rows in 1 transaction. `--remove` is not an off
  switch: the next publish writes totals for every file it loads or reuses without
  them. To undo the summary, run `--remove`, revert the code, then downgrade
  migration 0087; never empty the totals before their markers, which would list
  nothing in between.
  `GET /identities` finds saved active
  identities by `q` and optional `kind`, with the same paging bounds; it returns
  only id, reference, kind and name, without a suggested match or any account details.
- Held legislator and public-person confirmations return `record_name` from the
  held source record, separately from `record_key` and the saved identity name.
  The UI prints the source name when held, otherwise the role alone, never a UUID.
- **An identifier is confirmed whole, for all time.** A committee's or lobbyist's
  registration number, a principal's id, or the id of a held legislator or public person
  is itself an identifier; at most 1 active confirmation holds each, and `GET /lookup`
  answers for identifiers only. A held legislator or public person, named by its id exactly
  as held, needs an https page on Minnesota's own sites (`mn.gov` and its offices,
  `senate.mn`, `state.mn.us`) whose address is printable ASCII with no backslash.
- **Decisions are append-only.** A confirmation is never edited; its 1-time withdrawal
  records a date and reason and takes its claim off every record at once. A merge moves
  nothing: the merged identity keeps its id and its confirmations, and every lookup follows
  the redirect to the identity standing today. A split gives every active confirmation
  standing for the identity, including those of identities merged into it, to exactly 1
  part, each part at least 1; each is withdrawn and replaced on its part with the same
  evidence, check date and records and a pointer to the one it replaces. Withdrawn
  confirmations stay behind as history. A replacement counts as team-made only when the
  original and the split both were (§5).
- **Every identity has a short reference**, ORG-0042 for an organization and PER-0042 for
  a person, numbered by kind in creation order and never reused; existing identities were
  numbered oldest first. A split's parts each get a new reference. Every identity read,
  search row and lookup carries it; a merged identity's read adds `redirect_to_reference`;
  each `split_into` part adds its `status` and, while active, its `confirmed_records`
  (the Board's current rows its active confirmations cover, the same count as "Confirmed
  for k of n records", plus 1 per identifier; null when a file is not held); a part later
  merged adds `redirect_to` and `redirect_to_reference` instead of a count, so no record
  is counted twice; every history event adds `references`, mapping each identity it
  names to its reference; identity nodes in the money graph carry it too.
- **A decision may name where its evidence was found.** `source` is optional free text kept
  apart from the basis or reason: on a confirmation (copied to a split's replacement), on
  its withdrawal (`withdrawal_source`), and in a merge's or split's history event. Blank is
  stored as nothing. Like the basis, every Alethical.AI account reads it.
- **Identity confirmations are shared research records.** Every change is kept in `identity_event`, and every
  identity, confirmation and event records whether a team account made it, which Alethical.AI
  never shows; no answer names who made a change. Every Alethical.AI account reads every
  confirmation, so the names, relations, bases and reasons typed into them must never hold
  anything confidential; the API's field descriptions say so.

### Similar printed names

`GET /api/v1/finance/similar-names` supplies the Payments under this name suggestions.
It takes the exact `name` (1 to 500 characters, not blank), `role` (`donor`, `payee`,
`employer`), optional `year` (1900 to 2100), exact `filer` registration string
(1 to 20 characters, no NUL), `dataset` (`contributions`, `expenditures`, `independent`),
`limit` (1 to 50, default 25), `offset`
and optional `version`. Private original-file access requires an editor grant.
The reply echoes these choices and returns `rows`, `has_more`, payment `release_id`,
per-file `sources` (dataset, snapshot id, source URL and copy date), and `version`.
A version covers both the payment release and identity events through the shared
paged-list marks. A stale version returns 409 `records-changed`; the whole list reloads.

Each row has its exact source `name`, selected-year `records`, and `identities`
with id, reference, name, kind and `records` covered by existing active confirmations.
The same confirmed-record fingerprint rules as Payments under this name apply:
repeated source rows count separately, withdrawals do not count, and merges follow the
standing identity. No amount, matching score, inferred identity or combined total is
sent. The client labels each established identity's kind beside its name.

Candidates come from all years of the role's published files within the requested
filer and dataset. These filters narrow candidate discovery, record counts and identity
counts. Omitting dataset keeps all role-compatible files; an inapplicable recognized
dataset returns no rows or sources, never a broader list. `independent` names the
independent-expenditures file. Filer uses each source file's filing registration column,
never the printed donor or payee's registration. The response echoes filer and dataset.
The selected year limits
only row and confirmation counts, so a similar spelling with no records that year stays
in the list with 0 records. Payees include both campaign and independent expenditure
rows; their confirmation kinds remain separate before grouping established identities.
The exact starting string alone is excluded. Case, punctuation and surrounding spaces
stay distinct source keys. All matching spellings are sorted by exact name (C collation)
before paging; no top-score or pre-page candidate cap discards alphabetically later names.
The client initially shows 3 and uses Show more without replacing earlier rows.

Matching is a search aid, never identity evidence. The indexed PostgreSQL trigram `%`
operator uses threshold 0.35 against at most 3 probes: the original name, tokens with
organization words expanded, and tokens with those words shortened. The equivalences
are association/assn/assoc, company/co, corporation/corp, incorporated/inc and limited/ltd;
dotted L.L.C. becomes LLC in probes only. No acronym expansion, initials-to-person link,
nickname rule or source rewrite occurs. Punctuation-only input has no matching probe.
Short/common strings use the same bounded probe and page counts. Names outside this
matching rule are not asserted to be different identities.

After the shared version read, source and candidate statements have a 3-second
timeout scoped to the read transaction. This is not a full-request time guarantee. Timeout, read
failure, absent source or a partially pruned payment file returns 503, never an empty
success. Full source row counts are checked before suggestions or year counts are served.
Donor and campaign-payee matching reuse their existing trigram indexes. Migration 0084
adds employer and independent-payee trigram indexes concurrently, repairs invalid
interrupted builds on retry, and changes no source records. The earlier small-file scan
exception from migration 0040 does not fit the 3-probe similarity query: the held
45,741-row outside-spending file took 548 ms warm by itself, and a combined candidate
read reached 2,687 ms near its 3,000 ms timeout. Rollback drops only the added indexes and reverts the reader/client changes;
no confirmations or source records are changed by these reads or their rollback.

### Similar printed agency names

`GET /api/v1/finance/media-buys/agencies/{key}/similar-names` uses the existing
source-derived agency key, `limit` (1 to 50, default 25), `offset`, and optional
16-character `version`. The reader must be signed in. The response's `data`
contains key, exact name, version, limit, offset, has_more and rows with the same
shape as the agency browse list: key, label, file_count, stations and unchecked, plus
`checked_on`.

Candidates are exact labels held in the same originals and checks as the agency
browse list, including machine-read labels and checked older versions. Each label's
count covers its own distinct station/file pairs. `unchecked` is true if any file
represented under that name lacks a standing name check; a checked name on one file
never checks another file or similar spelling. `checked_on` is a Minnesota calendar
date only when no file under the name is unchecked and every shown name check on every
file was made that same day, including 2 checks of the name on 1 file; otherwise it is
null, so 1 file's check date never stands for another file.
Similarity never links an address or identity, and suggestions contain neither
addresses nor identity claims.

The spelling policy is the same 3-probe, 0.35 trigram rule as Payments under this
name. It searches all held labels before exact-name A–Z paging; the input's exact
label alone is excluded. Labels and source-derived keys are never normalized.
The existing station version marks cover file, extraction and check changes, returning
409 `records-changed` when paging is stale. Unknown keys return 404. After the shared version read, subsequent database statements
have a transaction-local 3-second timeout; more than 20,000 held labels,
a starting label outside the spelling reader's 500-character bound, or a failed read
returns 503 `service-unavailable`, never a truncated candidate set or empty success.
The bounded held-label catalogue is compared in PostgreSQL without a new source-table
similarity scan. This read changes no source, check, identity, publication or address.

## 5. What alethical.com prints from work done in Alethical.AI

- A check or confirmation made in Alethical.AI appears on alethical.com only when an account of
  Alethical's own team made it. alethical.com stands behind every confirmation it prints.
- Any ordinary Alethical.AI account can withdraw any confirmation, and merge or split any identity, and
  every Alethical.AI account sees the result. alethical.com changes only on decisions a team
  account made: when it reads identities, it follows only merges and splits a team account
  made, so another account's merge never redirects a team-made confirmation there, and it
  keeps printing a team-made confirmation until a team account withdraws it. Every
  withdrawal, merge and split records in `identity_event` whether a team account made it.
- An Alethical.AI check on a station file also passes alethical.com's own rules for everything
  it serves before alethical.com prints it: the exact version has an approved,
  privacy-checked public copy, and the check's quotation appears exactly in that copy's
  safe text. The same 2 conditions hold wherever the check would reach a reader: facts,
  correction history, search, connections and page images. An Alethical.AI check rests on the
  original's own text, which carries personal details the public copy blanks, so passing
  in Alethical.AI never qualifies it alone.
- alethical.com prints no Alethical.AI station-file check: its station-file readers read only
  checks on its own public copies (`tv_ad_fact`, `tv_ad_connection`), and an Alethical.AI check
  never changes them.
- Every ordinary Alethical.AI account can withdraw any station-file fact, date or connection,
  including a public-copy check or folder connection. The withdrawal needs a reason
  and is recorded once. A public-copy check is withdrawn **only inside Alethical.AI**:
  an immutable `finance_tv_copy_withdrawal` row records the decision, while the
  public check and every public-site answer remain unchanged. Alethical.AI's file views,
  correction history, lists, connections and counts honor the withdrawal.
- Inside Alethical.AI every account sees every check. No check names the account that made it
  or says whether a team account did; an Alethical.AI check keeps no account identity, only
  that flag (`made_by_alethical_team`), which no Alethical.AI answer serves.

## 6. Media buys

- Alethical.AI names the station-file collection **Media buys**, the umbrella for TV, radio,
  cable, streaming, print and online ad purchases. The Minnesota folder, agency, station and year views cover KSTP-TV, KARE and KMSP-TV
  ([FCC station collection](../implementation/fcc-political-files.md)). A separate national
  search in Media buys covers every filing in the national FCC index for every signed-in
  account, read from a verified search file on the API server rather than Supabase
  ([national FCC archive](../operations/national-fcc-archive.md#alethicalai-search-file)).
  Each filing's PDF state is Open (a verified saved copy), Check pending (the FCC check is
  unresolved) or Not available (a conclusive unsuccessful check). Saved-PDF counts exclude
  pending and unavailable filings. Distinct FCC identities survive when their original
  bytes match, and Minnesota station copies count once. The national archive has its own daily inventory, ongoing PDF
  checks and [search releases](../operations/national-fcc-archive.md), separate from the
  hourly Minnesota station checks.
- Only editors see original station files and their machine-read text, marked Not
  checked. Original files carry campaign staff and agency contact details as the stations
  filed them.
- Station-file amounts (ordered, billed, credited, paid) stay on the file. They never enter
  money totals, recipient sums or profile money figures, and a Money connections line to a
  station file carries no amount, because an order or invoice does not prove payment.

The Media buys browse answer carries `tab_counts` for the whole held inventory, before
the open tab's filters or result cap. Station rows carry their held folder years.
The Alethical.AI Media buys `connections` answer also accepts `kind=person` (a held
public-person id or a confirmed person identity id), `kind=legislator` (held id or
slug), and `kind=organization` (a confirmed organization identity id). Person and
legislator profiles keep confirmed committee files in `kind=committee` groups and
files naming their source-verified candidacies in a separate `kind=named` group.
Organization profiles use only their active confirmed committee and principal
identifiers; a payee identity never becomes a TV agency by matching its spelling.
Merged identities follow the standing successor. Split parents have no combined
file list; each replacement uses its own active confirmations. Withdrawn links
stop supplying files. A file shared by groups counts once in `total` and `files`,
while each group keeps its newest matching checked version and cited page. These
Alethical.AI-only reads do not change the public site's approved-copy projection.

`search_scope=tab` searches the selected tab's labels; the default `files` scope keeps
file-name, checked-fact and text search available. Neither search establishes an identity.
File rows carry the displayed version's `first_saved_at`. Connected rows carry a page
actually cited by their checks, and groups identify `committee` or `named` without the
client interpreting a display label. Checked address evidence includes its exact quote
and check date; no account or public-copy metadata is exposed. On `GET /agencies/{key}`,
each file row's `agency_checked_at` is the time of the shown `agency_name` check for that
name on that exact listed version, never another version's, an address check or the
latest of several. It is null when the name is machine-read, or when that version holds
several shown checks of the name at different times; the row then reads checked with no
date.

Each station year carries current file count, distinct saved contents across versions,
current-version text-reading failures, and the latest file/folder download outcomes.
Years come from held document metadata or the FCC folder path, as in ingestion; a failure
without a held year remains in a `null` year group. Distinct contents across different
years can overlap and must not be summed as a station-wide distinct count. The latest
check date is the latest held check on a saved version, never proof that every file was
checked. A missing date stays null. These fields supplement the separately labelled
all-years counts and preserve the distinction between files, contents and purchases.

## 7. Links to alethical.com use its full address

Alethical.AI may link to alethical.com pages, such as the company contact form and the
platform line in the landing footer. Every research tool still opens inside Alethical.AI.
A link to an alethical.com page carries alethical.com's full address: a path-only link such
as `/bills/${id}` opens on alethical.ai and lands on its not-found page. The production
build check (`pnpm run check:built-links`) fails on a path-only link to one of
alethical.com's page routes.

## 8. Minnesota's commercial-use rule

[Minnesota Statutes 10A.35](https://www.revisor.mn.gov/statutes/cite/10A.35): information
copied from reports and statements filed with the Campaign Finance Board, other than those
filed by lobbyists and lobbyist principals, "may not be sold or used by an individual or
association for a commercial purpose", and "purposes related to elections, political
activities, or law enforcement are not commercial purposes."

The Board's advisory opinions read "use" as using names and addresses to contact the people
in the data: [AO418](https://cfb.mn.gov/pdf/advisory_opinions/AO418.pdf) permits a
for-profit to filter, improve or implement Board data for a fee and recommends telling end
users about the prohibition, and [AO244](https://cfb.mn.gov/pdf/advisory_opinions/AO244.pdf)
permitted a free, advertising-supported information site that carried a notice of it. An advisory opinion binds the Board only for
the person who requested it ([10A.02](https://www.revisor.mn.gov/statutes/cite/10A.02)
subdivisions 12 and 12a), so these opinions show the Board's reading and do not protect
Alethical directly. Alethical does not request an opinion of its own.

No Alethical.AI feature uses Board names or addresses to contact the people in them.

## 9. Landing-page counts

Every count on Alethical.AI's public landing page is read live from the current release and is
hidden, never shown as 0, when it cannot be read. Counts are of records, never money; each
names its period and source ([grounded-answers.md](../../.claude/rules/grounded-answers.md)
rule 12).

`GET /api/v1/finance/landing/counts` (`alethical/api/services/finance_landing.py`) serves
the 6 counts without sign-in, the same answer for everyone, cached for the short public
window like any anonymous `/api/v1` read; it is the only `/api/v1/finance/` address that is
not private (`PUBLIC_EXCEPTIONS` in `alethical/api/problems.py`). Any site's browser may read
it (`Access-Control-Allow-Origin: *`, no credentials), so the landing page shows its counts
at every address it is served from, and no cached copy depends on whether that address was
in the API's `ALETHICAL_CORS_ORIGINS` when the copy was made. The counts: campaign
money records (the 3 Campaign Finance Board payment files of the published release, copy
date the oldest of the 3), lobbying spending reports with the number of organizations that
filed them, every bill held for the current Legislature (whether or not its plain-language
summary exists yet, with the copy date every held bill supports, as on alethical.com), and
TV station files held, with the oldest of each station's newest copy (no date while a
station has no file held). The bills count also carries `roll_calls`: every recorded vote
held on a bill of the same sessions, each with its official tally, whether or not its
member-by-member votes are held yet; it is `null`, never 0, when it cannot be read or none
is held, and the bill count still stands. 2 more counts follow:

- `national_fcc_filings`: every political filing in the active national FCC search release
  (`national_fcc_search_release`, the `active` row), from 2012, the first day of FCC history
  the inventory requests ([national-fcc-archive.md](../operations/national-fcc-archive.md)),
  through its `index_through` day. That day is served as `as_of`, a calendar date
  (`YYYY-MM-DD`) with no time, so a page in another time zone never moves it; `copied_at`
  stays `null`. No active release answers `nothing_published`.
- `election_races_with_results`: the races in the newest published Minnesota general
  election, read from the current copy the election pages use
  (`election_comparison_current`), that report results: at least 1 precinct reporting and a
  stored status other than pending or unavailable. It names the election
  (`election_label`, such as "November 2026 general election"), the election year as both
  years, the copy time as `copied_at`, and `results_status` `unofficial` only when the copy
  says so, every race in it is still unofficial and no outcome review is recorded for it;
  otherwise `null`. The import accepts unofficial sources only and certification is a
  per-race review, so this count never claims `official`.

Each answers `reported` with its count, years, source and date, or `unavailable` with a
reason and no count: `nothing_published`, `empty` or `unreadable` for any count, and
`rows_replaced` for campaign money only (lobbying answers `nothing_published` when its
published rows no longer match, because `published_pair` does not say which). 1 unreadable
source never hides another.

## Private investigations

The signed-in app resolves questions, research rows and original documents through the Alethical.AI API. Report drafts and dated versions belong to a single verified account. Read the [workspace contract and release checks](../implementation/investigation-workspace.md).
