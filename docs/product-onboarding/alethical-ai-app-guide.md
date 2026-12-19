# Alethical.AI app guide

<!-- describes: apps/alethical-ai/** -->

**Net:** Alethical.AI is the sign-in-only research site for professional political and
policy researchers (the app lives in `apps/alethical-ai`). With its signed-in screens on, a verified account researches bills,
legislators, committees and their money from Home; a page not built yet answers
exactly like an unknown address. With them off, https://alethical.ai serves only
the landing page and sign-in.

The settled decisions are in
[alethical-ai-architecture.md](../architecture/alethical-ai-architecture.md). The
app is its own React web app in `apps/alethical-ai`, not a mode of alethical.com's app.

## The public site

For a landing-only deployment, the build setting `VITE_FINANCE_SCREENS`
can be left off (anything other than `on`) to serve the public pages:

- **`/`, the landing page**, follows Design's Product Landing drawing (Alethical.AI landing
  and investor pages handoff, 23 Nov 2026). Both headers, the opening one and the slim bar
  that appears once the opening scrolls away, carry the ALETHICAL.AI logo (named
  "Alethical.AI" for screen readers) and **Sign in**. The browser tab uses the teal Alethical.AI mark on a dark background.
  The slim bar's links are skipped by the keyboard until it appears. The opening reads “A
  clearer view of money and media in elections and legislation”, says the team prepares
  reports today and an AI analyst is being built, and has one button, **Contact our team**,
  which opens alethical.com's contact form with the Alethical.AI inquiry purpose
  (`https://www.alethical.com/about/contact?purpose=alethical-ai`). The chart below shows 56
  supported research paths in 9 runs across money, people and organizations, and policy and
  elections; TV ad buys lead only to Stations. On phones and for screen readers, the same
  paths are named in text. A line does not claim influence, shared identity or a payment.
  Five feature rows follow the chart. **What we’re building** then lists 3 planned
  capabilities (bringing your own research, seeing what changed, finishing a brief with your
  team), drawn with hollow dots and dashed lines so they never read as working features.
  The opening background moves slowly and follows the pointer; it is still for a reader who
  asks for reduced motion. The footer names Alethical.AI as the professional research
  product on the Alethical platform, linked to alethical.com.
- **Share Alethical.AI** copies the canonical landing address with no account or page
  state in it. It confirms the copy or lets the reader try again. The address is not printed
  on the landing page.
- **The figures** are read live from `GET /api/v1/finance/landing/counts`
  ([alethical-ai-architecture.md §9, Landing-page counts](../architecture/alethical-ai-architecture.md#9-landing-page-counts))
  in 2 groups. **Nationwide**: FCC political ad filings indexed since 2012, shown in millions
  rounded down. **Minnesota**: campaign finance records with their years; lobbying spending
  reports with how many organizations filed them and their years; bills held for the current
  Legislature with its roll calls; and races with reported results in the latest general
  election, saying when results were unofficial at the time of the count. Each group shows 1
  "As of" date, the oldest date among its figures, so it never claims a newer copy than a
  figure has. The heading counts the figures shown: "More than N million public records". A
  count the server cannot read has no tile, never a 0; a group with none is left out, and
  with no groups the figures block is left out. "Sources and updates" links each of the 4
  sources to its own site, says what it supplies, and gives its own date only where it differs
  from its group's date; a missing date reads "Copy date not recorded".
- **`/investors`**, “Alethical.AI for investors”, remains available directly. Its **Explore Alethical.AI** button opens the same research home that other readers use.
- **Sign in** opens `/sign-in`. People can use an existing Alethical account or create one there.

- **`/sign-in`, `/investors` and `/auth/return`** work as described below.
- **Every other address** shows "Couldn’t find that page" with a link to the landing page,
  so no unfinished screen is public.

With `VITE_FINANCE_SCREENS` set to `on`, the app is the signed-in site described in the rest
of this guide. `/` stays the landing page for everyone, signed in or not, and Home is
`/home` (Design decision D20: 1 address never shows 2 pages).

## Ways in (screens on)

- **Any Alethical.AI address.** A signed-out visitor is sent to `/sign-in`, which remembers the
  address so sign-in returns there. A return address is kept only when it is a built
  signed-in Alethical.AI page; anything else, another site included, returns to Home at
  `/home` (to `/` while the screens are off).
- **`/sign-in`.** Continue with Google, sign in with email and password, create an account, or recover a password. Account creation and recovery use a code sent to the reader’s email. These steps stay in the Alethical.AI layout. Google returns to the app at `/auth/return`.
- **`/investor-access`.** Bookmarks open ordinary sign-in. The shared investor code and its saved sessions have been retired.

See [How sign-in works](sign-in-guide.md#alethicalai-sign-in) for account behavior and [Alethical.AI architecture and access decisions](../architecture/alethical-ai-architecture.md#3-access) for editor permissions.

## After sign-in

- **Checking access…** shows while the server checks the account. Every protected request checks
  current permissions, so a disabled account is refused on its next request. Returning to the tab, or the
  hourly sign-in refresh, re-checks quietly and keeps the page; a failed re-check keeps the
  last answer, and a refusal replaces the page at once. Every request gives up after 10
  seconds and offers Try again.
- **Dashboard** groups research areas by jurisdiction, followed by Search all records and 4 preset questions. Open Following to see activity for the people and accounts you follow.
- **Navigation** opens Dashboard. The tablet and desktop sidebar keeps Following, Saved searches, My reports and Policy ad studio one click away, including inside a report; the Account menu and the phone menu list the same 4. An Alethical admin also sees an **Admin** group with **Policy ad reviews** in each of these menus ([Policy ad studio guide](policy-ad-studio-guide.md)). On phones, the return link names the previous in-app page. A direct visit returns to My reports from a report or Dashboard from a workspace landing page. Previous Research directory bookmarks open Dashboard. Existing client and watchlist bookmarks still open saved work.
- **Save search** keeps the current search and filters in Saved searches. Run again opens them on current records.
- **Select for Report** shows checkboxes beside findings that have a source. Open a name to read its record. Choose **Add to My reports** to save selected findings and their citations to an existing draft, or **Cancel** to leave selection.
- **Following** beside a followed profile opens Following. **Unfollow** ends that follow. A filed spelling tracks records under that exact name.
- **Search all records** finds people, organizations and registered accounts. An exact registration number opens its account, and the suggestions under the box list that committee too; a partial number matches no committee. Confirmed results list supported roles and sources. Names printed on filings stay separate when their identity is unconfirmed. Arrow keys move through suggestions, Enter opens the selection and Escape closes the list. When a search fails, choose **Try again**. Earlier results keep their search label and return link.
- **Searching a person's name** on committee payments, donor and vendor rankings, bill authors, lobbying activity, election races and expense reports accepts either “First Last” or “Last, First”. Matching words must occur in one name. Results keep each recorded spelling, payment and source. Choosing a filing or exporting expenses keeps the same selection.
- **Not listed:** "This account doesn’t have access to Alethical.AI", the signed-in
  address, Switch account and Contact us (an email to ask@alethical.com). The page never
  says why, because the server never says. An account refused after having access in this
  session reads "This account doesn’t have access to Alethical.AI" with "Results kept
  from this account are no longer shown": every held answer and unfinished entry is cleared.
- **Access cannot be checked:** "Couldn’t check your access" with Try again. A failed
  check never shows the no-access state.
- **Unknown address, or a page not built yet:** "Couldn’t find that page" inside the
  navigation, with Go to Home.
- Opening a research page shows "Loading page…" while its extra page code loads. If that code
  or its styles cannot load, "Couldn’t load this page" offers **Reload page**, which reloads
  the current address. A failed download of that page code or its styles keeps research
  pages at this recovery step until reload.
- When the screen changes, keyboard focus moves to its heading and the page starts at the
  top once the destination is ready; Back and Forward return to where the reader was on
  that page. Each sign-in step moves focus to its field.
- A link to a record carries the earlier page's own address (`?from=`), so the record's
  "Back to {page}" link reopens exactly that page, its tab, year and search included; up to
  3 earlier pages are kept. A link back to Home names it by its heading, "Back to
  Research public records". The 5 destinations the top bar reaches (Campaign money,
  Media buys, Lobbying, People, Legislation) carry no return link. In-page choices (tab, year,
  sort, page, search) are kept in the address, so a copied link or a new tab opens the same
  view.

The shared tabs on Campaign money, Committee, Bill and Media buys scroll sideways when
needed. Selecting a tab or reaching it by keyboard brings it fully into view. Pointer
focus alone does not move a tab during a press, so one click or tap selects it. Existing
focus, hover and pressed treatments stay visible; this scroll never moves the page vertically.

## Addresses

The addresses follow Design's system map (decision D20), with the station-file pages under
Media buys: `/` (landing), `/investors`, `/home`, `/search`, `/organizations/:id`, `/money`,
`/money/recipients`, `/money/connections`, `/money/employers`,
`/money/employers/:name`, `/money/committees/:id`, `/money/names/:query`, `/money/races/:id`,
`/legislature/committees/:id/members`, `/lobbying`, `/lobbying/lobbyists/:id`,
`/lobbying/principals/:id`, `/media-buys`, `/media-buys/folders/:id`, `/media-buys/files/:key`,
`/media-buys/agencies/:name`, `/media-buys/stations/:id`, `/media-buys/check`, `/people`,
`/people/:id`, `/candidates/:id`, `/legislators/:id`, `/bills`, `/bills/:id`, `/votes/:id`.
Built: `/`, `/home`, `/sign-in`, `/investors`, `/investor-access`, `/auth/return`, `/search`, `/people`, `/people/:id`,
`/candidates/:id`,
`/legislators/:id`, `/money`, `/money/committees/:id`, `/money/names/:query`,
`/money/races/:id`, `/money/recipients`, `/money/connections`, `/money/employers`, `/money/employers/:name`,
`/legislature/committees/:id/members`, `/lobbying`, `/lobbying/lobbyists/:id`,
`/lobbying/principals/:id`, `/organizations/:id`, `/bills`, `/bills/:id`, `/votes/:id`,
`/media-buys`, `/media-buys/folders/:id`, `/media-buys/files/:key`, `/media-buys/agencies/:name`,
`/media-buys/stations/:id`, `/media-buys/check`, `/policy-ads`, `/policy-ads/new`, `/policy-ads/:id` and, for Alethical admins only, `/admin/policy-ads` (§ Research pages, § Media buys and the [Policy ad studio guide](policy-ad-studio-guide.md)). Every other address answers "We
couldn’t find that page" until its screen is built (`BUILT` in `apps/alethical-ai/src/routes.ts`).
Every link is built from these patterns (`hrefFor`), is a real link that opens in a new tab and
copies, and works with Back and Forward. While the screens are off, only `/`, `/sign-in` and
`/auth/return` answer (§ The public site).

## Research pages

Money connections (`/money/connections`), opened from Home's and Campaign money's
"Explore money connections", reads direct recorded
relationships from `GET /api/v1/finance/connections`. Search, year, relationship and the
selected name (`focus`) are server filters; a selected line stays in the address (`edge`),
with how many pages were loaded (`pages`, up to 10), so a return from a record reloads those
pages and restores it. Opened with no earlier page, it reads "Back to Research public
records", Home. The page loads 100 relationships at a time: "Show
{n} more connections" adds the next min(100, remaining), and "{loaded} of {total}
connections loaded" appears once the selection is larger than 1 page. Map and Table read
the same loaded set. Map opens at every band, phone included, where the 3 columns stack
into 1 list so no name or line is cut; an explicit Table choice stays in the address
(`view=table`). Names and lines show hover, keyboard focus and a pressed state on touch,
and Enter or Space selects them; the selection panel lists the chosen name's own
connections with "Show connections" and "View source".

Each relationship keeps its own source, record count and date or filing-year period
("Filing year 2025"). A total is shown only when every amount is held and every date or
every filing year is; otherwise it reads "Incomplete" in the Amount column, "Missing
payment amount" elsewhere, or "Reporting period incomplete". Station-file lines carry no
amount. Sources are never added together and a line never claims that one payment funded
another. Printed names stay separate from confirmed people and organizations; only an
explicit target from the server opens a profile. Totals and counts cover only the
available sources; unavailable ones are named in "Some sources are unavailable · …". A
failed first load reads "Couldn’t load these connections", a failed next page "Some
connections could not be loaded", each with Try again and the loaded rows kept. When the
server stays busy through every retry while rows are on screen, "The service is busy. The
connections shown are the last loaded." keeps them with Try again. A selection the server
does not hold reads "This record is not held in the connections". Sources and updates
names each loaded payment file with its own copy date ("contribution file, copied Nov 3,
2026; expenditure file, copied Oct 9, 2026"), a copy date, not a reporting period. Under
each name and row, the held record kind and registration identify committees; confirmed
people and organizations show the exact spellings in the loaded relationships. Printed
names keep their donor, payee or agency role. A station file shows its saved date when
held. Outside-spending relationships show "Position as filed" and the count of records
whose position is not held, in Table, the selection panel and source evidence. These reads
do not write checks or confirmations.

Each page is built from its approved Design drawing and reads alethical.com's own records
through the shared API (`api.alethical.com`). Every page has a loading state, a record-read
failure with Try again that never reads as an empty result, and a "no longer available" state for a record
the server does not hold. A page reached from another carries "Back to {page}" to exactly the
earlier view, except the 5 top-bar destinations. Routine sources and copy dates sit in
"Sources and updates" at the foot of the page, below the first screen. Money figures follow
[grounded-answers.md rule 12](../../.claude/rules/grounded-answers.md): a missing figure is
never $0 (a missing itemized figure reads "Not reported", a missing official report total
"Report total unavailable", a missing official spending total "We do not hold an official
spending total for this committee for this year", and a year an account holds no records for
"Not held"); an official report total and a sum of listed payments are separate figures; no
figure is ever added across committees or members.

All Alethical.AI search results update as the reader types or deletes. Remote result searches
share a 250 ms pause; Search and Enter apply immediately. Clearing removes the text filter
while keeping other choices and return context, and changed queries start at the first page.
The field keeps its raw spaces and focus. Back, Forward and leaving the search cancel
unfinished edits; retained results keep their own query and filters during loading or failure.
The [shared search rule](https://github.com/euglopi/tool-settings/blob/main/shared/guides/search-interactions.md)
owns the cross-product requirements and Design-review checks.

Alethical.AI labels identifiers by their source and purpose. **Registration number** is the
Board's committee or lobbyist registration; **State entity ID** is the Board's entity
identifier. **Alethical ID** identifies a person or organization record in Alethical.
It stays in the background, including profiles, source details and the choices shown
after a record splits. Identity-review controls and entry links are not exposed to
readers or administrators; `/money/identities` answers the existing not-found page.
Saved identities, evidence, history and internal maintenance remain available in the
backend. Revisit a review interface only for a specific user need.
Alethical.AI prioritizes understanding reported facts and connections. Show a technical detail
only when it serves a specific reader need. File entry numbers stay in the background,
including in source details; they can be retrieved for an investigation when needed.
Revisit their visibility only when a specific user need or pain demonstrates its value.
Source details show the source name, copy date, relevant held excerpt and available source
link. Preserve file entry numbers internally with their source copy for traceability.
An evidence locator that is a lobbyist registration keeps the registration label, even
when its technical source name ends in `_row`. Existing FCC file/facility and legislative
identifiers retain their source-specific names. No identifier is added where none is held,
and matching numbers or names never establish identity by themselves.

Home remains a live suggestion entry, with its existing 140 ms pause and 2-character floor;
it opens the full results page on Search or Enter. Full name search states its existing
3-character minimum instead of showing old matches as current. Exact-name payment and
employer lookups return to an empty entry view when cleared, since an empty name is not a
request to retrieve every payment. The station-file review's record lookup also searches
while typing; selecting, previewing and saving a connection remain explicit actions.
Its committee and principal lookups state the 3-character minimum. If the selected source
is unavailable, prior results keep their original query label with a failure notice and retry;
an unavailable source is not a no-match result.

- **Search results (`/search?q=`)**: People (sitting legislators and lobbyists), Organizations
  (lobbying principals), Committees, Bills and Payments under a name, each family loaded,
  counted and failed on its own ("At least {n}" when the server's count is capped). A name
  search runs from 3 characters. View all opens the rest of a family in place.
- **People (`/people`)**: people, candidacies and legislative service stay separate,
  searched by name or district and paged on the server, 10 a page. Record type is a row of
  choices. Candidates adds Election year (including Past candidates), Party as filed and
  Office; Legislators adds Service, party from the Legislature record and Chamber. All
  records has none, and switching type clears the other type's filters. Menu options come
  from the selected record type's held records. Every choice stays in the address, so
  Home's `?type=legislators&service=current` and `?type=candidates` open those views.
  A candidacy's row names its election and seat ("2026 general · State Representative,
  District 56A"), each fact once even where the official record names the district twice;
  party prints only from the candidacy's filed record. A legislator's party comes only
  from the Legislature record. A district search shows the matching held service period,
  with its own seat, party and dates or session, not an unrelated latest seat. Former
  service requires a held service end, the Term of Office end that the Legislative
  Reference Library legislator record states; missing current membership, an election or
  a session's dates never establish it.
  A Person row shows its count of validated candidacy, service and lobbying records,
  including 0, never a count of payment records. Its note uses only the served newest
  candidacy year, first service and lobbyist link. Former, elected and unconfirmed service
  keep their profile status; no note is inferred from the count. Candidate and Legislator
  rows say "Linked to person profile" only when a validated link is served; otherwise they
  name their source.
  Each row still opens its own record, without choosing between multiple linked people.
  Record-type definitions sit under "About these records" below the results.
- **Legislators (`/legislators`)**, reached from Legislation's Legislators tab: "Status as of
  {date}, from dated service records. An election result alone never ends a term." names the
  Minnesota day Current and Former were judged on. Sort by sits under the count with 2 or more
  matches: Last name A–Z (the default; the part before the comma in "Last, First", else the
  last word) or District (House before Senate, the number as a number, then its letter; no
  held district goes last), ordered inside each service group. Save search appears for typed
  text, Former, All or another filter, never on the untouched Current list or for a sort or
  page change alone.
- **Legislator profile (`/legislators/:id`)**: current or former service (a former legislator
  carries no current title, party, district or committees), each confirmed campaign account
  with its own year and figures (its link opens that report on the committee page),
  spending by outside groups by contest, committees (each opening its members' accounts;
  a current member with none held reads "No current committee assignments on record", as
  on a new Legislature's first days before its committee seats are posted),
  all held chief-authored bills for the session, 20 a page using that list's own count,
  and related records as two-line links. A session with none says "No chief-authored bills
  are available for this session". Media buys follows Campaign finance.
- **Candidate profile (`/candidates/:id`)**: the held candidacy facts, the election and its
  result, and confirmed related records. The office and district print once each, as on
  People. Campaign finance and the header figures read only accounts confirmed for
  this candidacy’s held seat and election, excluding the person’s other races; a candidacy
  with none shows
  "No campaign committee is confirmed for this candidacy". An outside-spending contest
  heading opens Money by race only when the candidacy's register contest matches that
  contest's year, office and district. Media buys sits between Campaign finance and
  Election.
- **Matching station invoice**: a Committee expenditure links only to a checked invoice
  for that exact saved payment row. It opens the held file version and cited page, never
  a file guessed from its payee or amount. Missing, withdrawn or ambiguous evidence leaves
  no link; separate invoices remain on their own expanded payment rows.
- **Campaign money (`/money`)**: the committee register by kind (Candidate committees,
  Committees and funds, Party units), searched by name or registration number and paged on
  the server. Candidates has a Party menu drawn from exact filed parties; every tab has
  All registrations, Open registrations and Terminated registrations. All includes retained
  earlier rows, labelled "No longer listed in the current register", with their last-listed
  copy date when held; retention never means termination. Current rows show "Registered
  {date}" when held, "Open registration" without that date, "Terminated {date}", or
  "Registration status not held". Party prints beside candidate committee type only from
  the filed record. Each filter resets its group's page. Sort by chooses
  names A to Z or numeric registration-number order. Earlier rows kept during a pending or
  failed change keep their own tab, registration, party and search labels. Other ways in opens Vendors and payees,
  Donors by employer and Money by race; About these records states the records' limits. Results stay on
  screen while an update loads or fails, with Try again. A name or registration-number
  search returns all 3 kinds as independent groups, with up to 5 rows per group and
  View all for the full 50-row list. Each group keeps its own registration filter,
  sort and page; Party applies only to candidate committees. Clearing search restores
  the earlier browsing choices. Empty groups keep filters that can recover matches,
  but omit empty tables, sorting and pagination. A failed group never reports zero
  or hides another group's results. Payments under a name remains a separate destination.
- **Committee officers (`/money/officers`, `/money/officers/:id`)**: every chair,
  treasurer and deputy treasurer that Minnesota's records name, searched by person or
  committee, filtered by role, year and jurisdiction and paged 25 at a time, newest
  record year first and then by name, with the line above the list saying which rows
  the page shows out of the full filtered count. Within a page, rows sit under
  Current, Former and Service dates not confirmed headings, which carry no counts. A search
  or committee view also lists "Officer information unavailable" for the few hand-checked
  committees whose record names no one in a role; the whole directory does not. Rows come
  from 4 records: hand-checked appointments (which keep their own dates and citations),
  the Board's committee page for each registered committee (the officers on file the
  day it was copied, never earlier ones), page 1 of each report we hold from 2022 on
  (the treasurer the report was filed under) and parsed 24-hour notices. Unconfirmed records show one listing per jurisdiction, registration,
  role, observation year and written name, including “First Last” and “Last, First”.
  Readers can open the sources to see each filed spelling, date and citation.
  Distinct roles, years, documented service terms and confirmed identities stay separate.
  A listing does not establish someone's identity or service dates. Existing report
  selections and old officer links still open the evidence originally selected. A year filter keeps listings from
  records of that year and keeps hand-checked appointments whose dates are unknown.
  Under the list, "Records searched" says which sources were read, how many committees
  or reports could not be read (mostly scanned report pages without text) and that
  reports before 2022 and committees no longer registered are not covered. On a
  committee page the Officers section reads the same rows: Chair and Treasurer always
  show for the chosen Officer year (the page's year unless another is picked), each
  with its names, record and "View officer record" link, or "Unavailable for this
  period" when no record for that year names one. Deputy treasurer shows only when a
  record names one. The records are refreshed by
  `alethical/pipeline/campaign_finance_officers.py` (`registration-pages` and
  `report-covers`); each read replaces the previous one only when at most 5% of what it
  asked for could not be reached.
- **Committee (`/money/committees/:id`)**: the registration's status, the official report
  figures for the chosen report (beginning balance, total receipts, contributions, total
  expenditures and ending balance as filed; the report stays in the address), itemized
  contributions in 5 tabs by donor kind, itemized expenditures and Contributions made, each
  name grouped with its own records and a sum only when every amount is present ("Incomplete" otherwise), sorted by
  total, payment date, name or record count, disclosure statements inside payment rows,
  large-contribution notices, statements not linked to a payment, independent expenditures,
  Media buys and related records in the side column, and source evidence for each payment.
  Name links keep the selected year. Inside the report figures, contributions by type as
  filed sets each filed line beside the itemized cash and the difference, as a chart or a
  table, only for the report the server's comparison matches ("A type breakdown isn’t
  available for this report" or "The sources disagree" otherwise). Under the payments, for
  the calendar year: individual contributions by state for a candidate committee (Minnesota,
  Other states and Unknown, each other state on request, assigned from filed ZIP codes), and
  donor names also at other candidate committees (exact printed names counted, the names
  with the most other committees each opening its payments under that name). Each says in
  its own words when it is not available, never $0; a year with no contribution records held
  shows neither. With no earlier page in the address, the return link reads "Back to
  Campaign money".
  Contributions made contains the outgoing rows filed as Contribution; Expenditures
  excludes those rows. Each tab shows its count of held payment rows for the selected
  year, including 0 when a completed read finds none. Unknown counts stay blank.
  Wrapped year buttons align under the first year button on Committee, legislator campaign
  accounts and committee members’ campaign accounts.
  Left and right buttons reveal hidden payment tabs without changing the selected tab or its
  results. Each button appears only when its side has hidden tabs.
  Counts and sums use the complete year, never a partially loaded list. A recipient's type comes only from its exact registration in the
  held register, with that register's copy date and source in the row's evidence; it is
  not a claim about the recipient's type in the payment year. An unknown type says "Type
  not given".
  Every held report name remains selectable. When figures cannot be matched, the page
  explains whether no financial figures are held, the figures lack a coverage end, the
  report lacks a cutoff, the dates differ, several reports share the cutoff, or the report
  is for a special election. It never borrows another report's figures or treats missing
  figures as proof the committee did not file.
  A source notice returned for the selected committee and year appears in Expenditures
  and Contributions made, using the server's exact words, because both read the spending
  file. It is absent from other tabs and is removed on a year or committee change; the
  frontend never infers a notice from the registration number or year.
  Money received that is not a contribution is not shown yet; it waits for its own drawing.
  A payment row has no Open race link: the server serves no checked race for a single
  payment. Matching station invoice appears only as described above.
- **Committee members' campaign accounts (`/legislature/committees/:id/members`)**: each
  member of a sitting legislative committee appears once, with every served role and the
  district for that committee’s session where available. Each has their own confirmed accounts and, for
  each account, the Total receipts, Total expenditures and Ending balance of its report for
  the chosen year as filed, with the report's name and period, read the way Committee reads
  them and never combined. A figure the report does not give reads "Report total
  unavailable", an account with no such report reads "No {year} report held", and a failed
  read, including one the server cannot find, fails that account alone with Try again. The return link appears only when the
  address names the earlier page.
- **Payments under this name (`/money/names/:query?role=`, `/money/names`)**: every payment record filed under
  1 exact printed spelling, as a payee (campaign spending and outside spending listed
  separately, never added together), a donor or an employer, read from Alethical.AI's own
  `/finance/payments-under-name`, 200 at a time with the server's count of every record in
  scope. Strong full-name spelling variants load automatically after the exact spelling,
  each under its own original-spelling heading and count. For donors, a missing middle
  initial, or an initial against a full middle name starting with it ("Linda M" and
  "Linda Marie"), can match when the first name, surname and suffix agree. Different
  middle initials stay in Similar donor names. Each record shows its date, amount,
  committee and source evidence (the saved source, its copy, the row, the
  employer and ZIP as filed where held, and the whole source row as SOURCE TEXT, 1 "label:
  value" line per column in the file's order, a date as the page prints dates, an amount with
  2 decimals ("1250.50") and a blank cell as "Not given"; the Board's file is linked only when no excerpt is held). A file our copy
  cannot read shows "We could not read this part of our records just now" in its section,
  never the failure line. Each committee link opens the tab
  holding that record's kind, the record's own filing year and the printed name. Browsing shows no identity-confirmation card or status. An address naming a filer and a file (Organization's
  "View payments") shows only that file and that filer's records, counted on the server, under
  "Showing records filed by {committee}, {file}" with Clear all. Later pages are read from the
  same copy of the Board's file; if the file has changed, the page says "The Board’s file
  changed. Reload the records." and "Reload the records" starts over. A new view that fails
  keeps the earlier records, labelled "{n} records under “{name}” in {year}", with the
  failure line and Try again. The address keeps the spelling exactly as printed; a spelling
  with spaces around it prints in quotes (“ Target ”), on this page and on Donors by employer
  and Vendors and payees. "Employer as filed" in the source evidence opens that spelling on
  Donors by employer. Similar donor, payee or employer names lists remaining spellings in the same role and
  filer/file scope, closest first with alphabetical ties, 1 initially then Show more.
  Strong spellings already displayed in main results are excluded before paging. Candidates
  span held years; each count uses the selected year, including 0. No confirmation status,
  amount or shared identity is inferred. Links preserve the filters and the starting name's return path. A different source copy
  is named beside the card; a matching copy uses the page's source information. A recognized
  file filter incompatible with the role gives an empty scope with Clear all, never an
  unfiltered list. Editing the name retains the record type, year and filer/file filters;
  clearing returns to `/money/names` with “Enter a name as reported”. Opened with no earlier
  page, it returns to Campaign money.
- **Donors by employer (`/money/employers`, `/money/employers/:name`)**: a search of the employer
  spellings donors printed (3 characters or more; shorter text opens that exact spelling), each
  with its donor-name count. The chosen spelling and strong employer variants load together,
  each donor shown once with payment records listed apart ("{n} payment records") with "Employer
  name as printed" on every row. Spellings kept after a failed new search name their own
  search ("{n} spellings matching “{words}”"); a failed read offers Try again.
  On a computer the list stays beside the chosen spelling; on a tablet or phone the spelling
  opens on its own with "Back to Employer spellings". Later donors and payments come from the
  same copy of the Board's file; if it has changed, "The Board’s file changed. Reload the
  records." offers a reload. No total is ever added across donors, and a donor's payments are
  never the employer's money. Opened with no earlier page, it returns to Search results.
- **Money by race (`/money/races/:id?year=`)**: 1 contest's candidate committees, each with its
  own reported total and itemized contributions and their periods, and outside spending by
  spender as a chart (For to the right, Against to the left) or a table, never added across
  committees. Each spender uses its own served amount status and payment dates; a missing
  amount or incomplete reporting period stays explicit, never borrowed from the contest.
  Its link opens that spender's own payment year. The same source rule applies to outside
  spending on Legislator profiles. The address names the contest (`house-34b`,
  `senate-41`, `governor`). The contest line names the office by its title ("State
  Representative · District 34B · 2026", "State Senator", "Governor" and the other statewide
  offices); a court seat keeps its seat label ("District Court · District 2 · Seat 14").
  Beside it, "General election · Nov 3, 2026" (or "Primary election", "Special election")
  appears only when the race read serves that contest's election, from the 1 held ballot
  that lists its seat; otherwise no election line is shown, and a date is never worked out
  from the calendar.
  Media buys follows outside spending. A year or office change keeps the last contest's
  figures on screen under their own year, dimmed with "Updating results…" while the next
  answer loads, and with "Couldn’t update results" and Try again when it fails.
  With no earlier page in the address, the return link reads "Back to Campaign money".
- **Election comparison (`/money/races/:id?election=&race=`)**: choose a held election
  and search its races, including statewide, legislative and local contests. Search
  results appear below the finder while the selected comparison stays available.
  Reported votes include write-ins, result status and source discrepancies. Precinct
  results are searchable and paged; candidate columns use source identifiers.
  Candidate reports show exact cash, in-kind and unpaid figures, actual periods,
  received dates, amendments and held filings. Contributions received and campaign
  spending remain separate. Outside spending preserves For and Against, separates
  political committees/funds from party units, and opens the underlying payments.
  Unconfirmed account relationships, uncollected federal/local reports and missing
  amounts stay explicit. Every source panel opens retained original bytes within
  Alethical.AI access; shared links restore the selected race and evidence, with no
  account token or private return context. Changed records require a reload; failed
  sections offer retry without replacing available figures with zeros. The existing
  calendar-year view remains available. During an election's counting window the
  returns are rechecked against the Secretary of State's files, every 15 minutes
  in the first 3 days, hourly through the state canvass and daily afterward; a canvass or
  recount change replaces the shown generation, with each file's own copy date, and
  the result status stays unofficial. The comparison does not infer winners or
  measure whether spending caused an outcome. The [source operating contract](../operations/election-finance-comparison.md)
  owns collection, account review, publication and restoration.
- **Campaign expense report (`report=expenses` in Money by race)**: the selected
  election, race or candidate scope shows campaign expenses, public subsidy received,
  ballot party and payee detail with filed addresses and purposes. Party and location
  comparisons retain the complete baseline beside the adjusted view. Readers can
  select or restore payees to exclude; exclusions do not change subsidy receipts.
  A reporting-period choice includes only its selected reports. Candidates without
  one remain visible with the gap; later reports are not substituted. Choose Latest
  available reports to return to the current report for each account.
  Missing addresses, non-itemized spending and unreconciled details remain separate.
  Federal and local accounts keep their own source labels, periods and currencies;
  incompatible measures are not combined into a Board total. Candidate and payee
  search presents both kinds of matches without silently narrowing the whole report.
  When federal or local filings refer to a different ballot version, the comparison and download identify their Minnesota Board scope. A saved selection never silently changes to other reports.
  CSV downloads keep exact amounts, selected scope, inclusion flags and source links;
  screen amounts omit cents without rounding. Source links reopen the authenticated
  Alethical.AI evidence view for the pinned record, with no access token in the address.
  A temporary source-read failure keeps previous figures visible with a retry action
  and disables current exports until recovery; it does not lower totals.
- **Funder reports (`report=funders` in Money by race)**: compare direct contributions
  and independent spending for or against exact candidacies. Distinct candidates and
  source-backed outcomes are counted separately from payments, with unresolved
  outcomes visible. Each payment and result opens its retained evidence. The report
  describes supported relationships and outcomes; it does not measure whether money
  changed the outcome. Different periods and currencies remain separate. The current
  full-build collection and release status belongs to the
  [election comparison implementation record](../implementation/election-finance-comparison.md#status).
- **Lobbying (`/lobbying`)**: browse Lobbyists or Who lobbyists represent. Name search
  searches both groups, regardless of the earlier browsing tab, with 5-row previews and
  View all for each full 50-row list. Each group keeps its own year, sort, page, count
  and failure state in the address; clearing search restores the earlier browsing choices.
  Lobbyists show the campaign
  contributions matched to each registration in a completed calendar year ("No matching
  contribution records", or "Amount unavailable" when any matching amount is missing), sorted by
  name or by amount with rows without an amount last. Principals show each year's own filed
  spending ("No spending report available" under its selected year, never the latest total), sorted by spending or
  name. Missing figures stay explicit, never zero. A lobbyist row opens that year's
  contribution records; links keep the selected year, and old rows keep their own year while
  a new selection loads. A present report with no numeric amount says "Amount not given";
  duplicate reports remain ambiguous. Listed names include past years and do not establish
  current representation. Pagination follows the table; general source and contribution
  qualifications are in About these records, followed by Sources and updates.
- **Lobbyist (`/lobbying/lobbyists/:id`)** and **Principal (`/lobbying/principals/:id`)**: a
  lobbyist's registration, the organizations it represented on the copy date (5 at a time with
  "Show more") and its matched campaign contribution records by filing year and committee,
  each committee with its total under the shared rule and a link to that committee's
  Lobbyists tab for the year and printed name (its "Back to Lobbyist" returns to the same
  year's records); a principal's total reported spending by year as a chart (a dashed gap for
  a year with no report held), its categories one click away in Table, the lobbyists
  listed for it, and Media buys below them. Opened with no earlier page, each returns to Lobbying.
- **Organization profile (`/organizations/:id`)**: 1 confirmed organization's lobbying,
  political giving and payments received, read only for the exact spellings and records its
  confirmations cover; group totals follow the shared rule, labelled by filing year when
  dates are incomplete. A merged record's address opens the surviving record; a split
  record's address asks which part was meant, with each part's reference and
  confirmed-record count. An unknown reference reads "No organization with this reference is
  in the current copy", with "Open Vendors and payees to search the held records". Media buys
  follows the profile sections, before Sources and updates.
- **Person profile (`/people/:id`)**: confirmed links to 1
  person's candidacies, legislative service and lobbying, their campaign finance, political
  giving and payments received, each event with its own source line. A merged record's
  address opens the surviving record; a split record's address asks which person was meant.
  Each election names its office, district and result status once. A status used as the
  event heading is not repeated beneath it; a distinct running or final-outcome heading
  keeps the result status in its detail. Media buys follows Campaign finance,
  before political giving. Opened with no earlier page, it returns to People.
- **Vendors and payees (`/money/recipients`)**: the server-paged directory of payees, searched
  by name, with All recipients, Confirmed vendors and Printed names, year, payment type and
  sort; each total under the shared rule ("Incomplete" under the amount heading, "Missing
  payment amount" on a phone row, "Reporting period incomplete", "Filing year" labels) and the
  source file under each kind. A printed name opens its payments in the payee role for the
  selected year. Where the server bounds totals, "Minimum amount ($)" and "Maximum amount ($)"
  narrow the whole set (each sent as the typed amount, "$" and commas stripped), with "Smallest
  total first"; text that is not an amount reads "Enter a valid amount", a reversed range
  "Minimum is more than maximum", and both keep the last valid results. Recipients whose
  totals are withheld are left out of a range and counted under the count line. Opened with no
  earlier page, it returns to Campaign money.
- **Saved bill lists (`/bills` with filters)**: bills searched by words or number, with
  Session, Chamber and Status menus, 20 a page. The Session menu lists the sessions the server holds, the
  current one first; with 1 session held it shows 1 option. A new Legislature holds no
  bills until its first are filed; with nothing searched or filtered, its list reads "No
  2027–28 bills yet" with "New bills show here as soon as we collect them" and a "See
  2025–26 bills" button that opens the 2025–26 regular session. A search with no match
  still reads "No matching records", and a failed load still reads "Couldn’t load
  results". Until the new Legislature holds a matching bill, bill suggestions under the
  search box come from the 2025–26 regular session, each opening its own bill.
  The **Bills** tab in **Legislation**, saved bill searches and legislator bill lists
  include held bills as soon as we collect them. Without a current summary, a row uses
  the Legislature's short description when available, says "Summary unavailable" and
  links to the "Official bill page" when the
  source address is held. Bill suggestions show the same description and summary status.
- **Legislation research (`/research/bills`)**: Open it from Dashboard or by visiting
  `/bills` without filters. Overview names the session once ("Session
  2025–26") above Bills (with House and Senate links), Recorded roll calls and Committees with
  rosters, each summed over every held session, so a figure matches the unfiltered count on its
  tab; report eligibility never changes a count. Tabs carry only the page the reader entered
  from, so Back names that page on every tab, including Legislators; arriving through a tab
  keeps keyboard focus on that tab. Each list shows Sort by under its count once 2 or more
  records match (with fewer its place stays, unseen), applied to every matching record, and
  pages with Previous, "Page X of Y" and Next. Save search appears for typed text, a filter away
  from its default (By author: Every author counts), never for a sort or page change alone.
  Each tab names its own sources with their dates ("Bills · updated Dec 9, 2026"; "Committee
  rosters · copied …"; "Roll calls · session 2025–26 · updated …"); a source with no held
  date prints its name alone. About notes belong to their tab: By author says a campaign
  account appears only when confirmed for that legislator; Votes says bills without a
  recorded roll call have none listed.
- **Legislation research, Bills tab (`/research/bills?tab=bills`)**: Sort by is Latest action
  first (the default) or Bill number (House before Senate, numbers in numeric order). Filters
  holds Chamber. A status the Legislature's file ends at "Referred to" or "See" prints the
  committee or bill its own action names ("Referred to Education Finance"); with no name held
  it stays as written.
- **Legislation research, Votes tab (`/research/bills?tab=votes`)**: "Recorded roll calls ·
  session 2025–26" names the session; Yes and No read right-aligned in bold. Recorded roll calls,
  newest first, same-day roll calls in bill order. Sort by also offers Bill number and
  Closest vote first. Bill number puts House before Senate, each number in numeric order
  (HF 999 before HF 1014), the same bill's roll calls newest first. Closest vote first puts
  the smallest gap between recorded yes and no first (ties, then 1 apart), newest first
  within a gap; a roll call recorded as 0 yes and 0 no has no counts and comes last. A non-default choice stays in the address
  (`sort=num`, `sort=close`) and returns to the first page.
- **Legislation research, Committees tab (`/research/bills?tab=committees`)**: each
  committee with its Chamber, Members, Bills referred and View source. Up to 3 referred
  bills show as bill-number links; more show as an "N bills" toggle on the row's first
  line that opens the numbers several to a line. A committee with none reads "None held". Sort by
  is Committee name A–Z (the default) or Most bills referred, where "None held" goes last,
  never counted as zero.
- **Bill (`/bills/:id`)**: the plain-language title, Summary (with passages from the bill
  text), Actions (each with its date and chamber), Votes, Bill Text and Versions, chief
  author and co-authors, companion bill, the committee, official page, and each author's
  confirmed campaign accounts, with "No confirmed campaign account" where none is
  confirmed. Each printed action committee opens its members' campaign accounts only when
  that exact action carries a committee ID; names alone stay plain text. The side card uses
  the newest action that names a committee. Both links preserve the bill's current tab and earlier
  page in their return address. Opened with no earlier page, the bill returns to Legislation.
  The summary names the
  saved version it was written from ("Alethical summary of the 3rd engrossment version"),
  each passage carries that version's name, and "Read the bill text" opens that version at
  the quoted section, even when a newer version is current or another version shares its
  name (2 conference committee reports). When the summary is linked to
  no version the record still lists, or only to the moving "current" pointer or the
  session law, it reads
  "Alethical summary", the passages name no version, and "Read the bill text" opens the
  current text at the top: a quoted section is never looked up in another version. Bill
  Text opens the version the record marks current, by its own code, even when another
  version shares its name (2 conference committee reports); Versions lists 1 row per name,
  and that row is the current one. A version's name carries
  "version" once, as drawn ("Introduced version", "Bill text · introduced version"), never
  twice for a name that already says it ("Text of the current version not held").
- **Roll call (`/votes/:id`)**: the exact motion, date, recorded result and each member's
  recorded vote, filtered and searched in place. The roll call is read by its own id, which
  names its bill; an older link that also carries `?bill=` still opens. Opened with no
  earlier page, it returns to the bill's Votes tab.

Reads queue so that at most 4 run at once (a finished read hands its place to the next), because the shared API serves only 12 requests at
a time across both sites; a "busy" answer is retried after the server's suggested wait. Only
Alethical.AI's own routes (`/api/v1/finance/…`) carry the account's token; public reads carry
none.

## Limits and privacy

- The retained identity services keep their existing access rules; hiding the review
  interface does not make saved names, evidence or notes confidential.
- Links to alethical.com pages carry its full address. A check of the production build
  (`pnpm run check:built-links`) reads every text file Alethical.AI ships except source maps,
  code from `@alethical/shared` included. It fails on a path that starts like an
  alethical.com page or redirect (`/money/`, `/bills/`, `/read/` ...) unless it is exactly
  1 of Alethical.AI's own addresses, because such a path opens on alethical.ai's not-found
  page. The only other path it allows is 1 of the 4 that Supabase's sign-in library writes
  after its own server's address (`/admin/users`, `/admin/generate_link`,
  `/admin/oauth/clients`, `/admin/custom-providers`). Data comes from `api.alethical.com`.
- Every page is marked not to be indexed (`noindex`) in a response header and a meta tag.
  `robots.txt` allows crawling on purpose: a crawler that may not fetch a page never reads
  its `noindex`, and can list a linked address without its content. The server marks every
  Alethical.AI answer private and uncached, except the landing counts, which are the same for
  everyone.
- Alethical.AI prints US spelling ("organization"), including in the wording it imports from
  alethical.com's shared modules, which stay as alethical.com writes them: Alethical.AI's build
  rewrites only its own copy (`apps/alethical-ai/scripts/usSpelling.mjs`).
- The fonts (Inter, IBM Plex Mono, Space Grotesk) are served from Alethical.AI's own address,
  because the site's security policy loads nothing from font services.
- The sign-in session is kept in this browser under its own name, separate from
  alethical.com's. Sign out ends it in this browser only, and removes the saved session even
  when Supabase cannot be reached.
- Ordinary Alethical.AI accounts are Supabase accounts in alethical.com's sign-in project,
  so those sign-ins and Google users appear among alethical.com's accounts and sign-up
  figures. Shared investor codes cannot sign in.
- The site runs at https://alethical.ai, the `alethical-ai` Vercel project.
  Old links at https://alethicalfinance.com and https://finance.alethical.com redirect
  to the same page on the primary address
  ([deployment.md § Alethical.AI](../operations/deployment.md#alethicalai)).

## Media buys

The screens at `/media-buys`, `/media-buys/folders/:id`, `/media-buys/files/:key`,
`/media-buys/agencies/:name`, `/media-buys/stations/:id` and `/media-buys/check` read
the relevant research routes, with editing and private originals restricted to editors (`/api/v1/finance/media-buys/…`). A TV station file
is keyed by its station and FCC source file id, never by its filename, and every link to
one names its exact saved version and page.

- **Media buys (`/media-buys`)**: one search of every indexed national FCC political
  filing (2,704,694 on the November 16, 2026 index), the same for every signed-in
  account, whether or not a PDF is held. 3 tabs:
  - **All filings** (default): search as you type over filename, folder, station or
    provider and FCC file ID (Enter applies at once; clearing restores the year's list),
    File year, Document type (All types, or Orders and contracts, which matches filename
    words only), Has filing PDF and Sort (Newest upload first, Name A–Z). Columns:
    Filing (with FCC folder), Station or provider (with service), Uploaded (the original
    upload date, also for a filing the station later deleted), FCC file ID,
    Order number (Orders and contracts only; "Not checked"), Filing PDF and Source.
    Readers see **Open public copy** for an approved copy of that filing, or **Saved** when an original is held. Editors can open the original with **Open**. Minnesota originals open in their TV station file and others open in the national file reader. A conclusive unsuccessful check shows **Not available**. An unresolved check shows **Check pending**. Every row keeps View source, which shows the FCC details without any
    claim of a separate check. The note beside results says filename or folder matches
    do not prove a purchase, buyer, order number, document type or price.
  - **Advertisers**: folder names as printed, each "Folder name as printed · Not checked",
    with a link to that folder's filings. Only checked facts establish an advertiser;
    none are held yet.
  - **Stations and providers**: each station or provider with service, call sign or ID,
    years, filings in the chosen year and how many have a filing PDF. KSTP-TV, KARE and
    KMSP-TV link to their TV station pages.

  About these records shows the searchable-filings count with the FCC index date and
  the saved-PDF count with its own Updated date; both change only with a verified
  search release. Tab, search, filters, sort and page stay in the address, and Open and
  Back restore the same results. Older addresses (`?tab=national`, `folders`, `agencies`,
  `stations`, `years`, `orders-and-contracts`) open the nearest current tab. The
  KSTP-TV, KARE and KMSP-TV collection keeps its folder, file, agency-name and station
  pages and its own copy date there.
- **TV station folder (`/media-buys/folders/:id`)**: the files held, each with its saved
  versions, station upload date and the date those exact contents were first saved,
  and the folder's one checked connection, which never
  stands for each file inside it.
- **TV station (`/media-buys/stations/:id`)**: the station's counts once for all years (files
  held, unique file contents, files whose text could not be fully read, files we couldn't
  download, folders we couldn't list, with the 3 drawn notes on what they mean), then the
  same served counts per year, each year linking to its folders, and the other stations
  held. Unplaced collection failures remain under Year unavailable. Unique contents are
  never summed across years. Sources and updates shows the latest check date. Counts are
  files, never ads or money.
- **Printed agency name (`/media-buys/agencies/:name`)**: files under the exact spelling and
  strong spelling variants, exact first then A–Z, with each group's own count. A file/version
  appears once under its first matching spelling and lists others as “Also printed as”.
  Each file is marked Checked on its own agency-name check date in Minnesota time, Checked when
  no unique date is held, or Machine-read · Not checked. Addresses checked for it have their
  quoted text, date and View evidence at the exact version and page. Separate campaign
  and outside-spending payment searches under the name do not prove a file was paid. Similar agency names
  lists other exact held spellings, 1 initially with Show more, with file and station counts.
  Spellings leave this list only when their file groups are displayed; loading or failed
  groups keep their comparison links.
  A row says Checked on a date only when every represented file has a standing check
  on that same Minnesota day. Mixed or missing dates keep Checked; an unchecked file makes
  the row Not checked. Similar spelling establishes no shared identity or address. During a
  changed selection or failed read, kept names stay labelled with their original agency.
- **TV station file for editors (`/media-buys/files/:key`)**: 1 saved version's original page images
  (version, page and zoom in the document bar; version and page in the address), checked
  facts and related records for that version only, each with View evidence, and its
  machine-read text marked Not checked. The evidence panel shows the saved quote and that
  page's machine-read text with the quote marked only where it appears exactly, or says
  that it isn't found or that the page has no text; Correct fact and Withdraw check sit
  inside it and open Check TV station files. Opening and closing evidence keeps the cited
  page. A link naming a version that is not held says "This version is not held" with
  Open the current version, and shows no checks. Images carry the account's access header,
  never a token in an address.
  An image that cannot load or decode uses the existing error and retry control,
  just like a failed request. Retry reads the same file, saved version and page.
  Changing page, version, API source or account discards the prior image. Alethical.AI's
  image policy allows these local Blob images; tokens never appear in image URLs.
- **Check TV station files (`/media-buys/check`)**: a queue of current versions with each
  file's reason and an "Unsaved draft" tag; the chosen file's page and machine-read text;
  suggestions read from that version (Use suggestion fills the form; Dismiss and Restore
  are local); Check a fact and Check a connection (committee, found by name or exact
  registration number, lobbying principal, printed issue or related TV station file, each
  previewed before saving); and the checks on this
  version, each with View evidence and withdrawal inside its row. A save is refused field
  by field before and after the server checks it, an exact duplicate reads "Already
  saved", "Saved" appears only after the write succeeds, and a failed write reads "Not
  saved. Your entries are kept." with Try again. A failed withdrawal keeps the check and
  the reason. Each file and version keeps 1 draft, with each mode's own entries, in this
  browser for this account. A link naming another version shows the version-mismatch
  notice and Check the current copy before any form opens.
- **Media buys card**: Committee (by registration number), Candidate (by candidacy),
  Principal (by entity number), Person and Organization (by the held profile's id),
  Legislator (by id or slug), and Money by race (by the contest's office, district and
  year, matched against checked elections) list TV station files with a checked connection
  to that record. Each opens its exact saved version and cited page, with "Back to" the
  record, under "KSTP-TV, KARE and KMSP-TV station files, not in money totals". Candidate,
  Person and Legislator profiles keep confirmed committees' files first, each under
  "Files with a checked connection to {committee}", separate from files naming the person.
  The latter heading says candidate only for a candidacy or a Person with held candidacy;
  Legislator says "TV station files that name this legislator". A file may appear in both
  source groups; the server's unique-file total counts it once. Organization files need
  no extra group heading. A matching name alone never establishes a connection. With none:
  "No TV station files have a checked connection to {name}"; a failed read says "We
  couldn’t load these TV station files" with Try again. The card is absent while the TV
  station file page is off.
- **Not-checked name matches in the Media buys card**: Legislator, Candidate and Person
  profiles search the held originals of the 3 stations for the record's own name, and a
  Campaign Finance Board candidate committee for the person it is named for ("Putnam,
  Aric Senate Committee" searches "Aric Putnam"). A candidate record for a ticket ("Lisa
  Demuth and Ryan Wilson") searches each person on its own, with a section for each. The
  matches follow every checked group under "Not checked: station files that print “{name}”" and "A printed name does not
  show who bought an ad, or that it aired or was paid for". Each row says why it matched
  (the station folder it was filed in, the file name, or the page and the printed
  words) and opens that exact version at that page. The card shows 12 at a time with
  "Showing {n} of {total} matching files" and Show more. These rows are search results,
  never checked connections: they count toward no checked total and name no buyer. With
  no match: "No held station file prints “{name}”"; a failed search says "Couldn’t search
  TV station files for “{name}”" with Try again; an account that cannot read originals
  sees "Your account can’t search the original station files" and no search is sent.
  The search is the same one Media buys uses for held originals, so a name printed only
  in an unreadable page, or spelled differently, is not found.

Campaign money's Sort by control reads the whole register in name order or numeric
registration-number order; a choice resets the page and remains in the address.

### List copies and changed records

People, Vendors, Money connections, identity lists, Similar names and station-file lists
keep one server version for later pages of the same filtered list. A source change refuses
the next page: the previous results stay visible with “These records changed.
Reload the list. Previous results are shown.” Try again reloads page 1 without
combining old and new records. A filter change starts its own version. A normal
read failure keeps previous results with a notice and retry; an access refusal
clears held results and checks the account's access again.

Identity record replies separately name `history_identities` for withdrawn
confirmations under the exact printed spelling. Those owners are read for History
only; they do not become current confirmations or merge choices.

Committee's outgoing complete-year payment reads separately pin the first page's payment
and register version for all later pages. A changed version or failed page never produces a
partial year total; a previous complete year stays labelled with its own scope and retry.
An access refusal clears it. Source-version checks do not replace the separate file-copy
checks used by Payments under this name and identity record lists.
