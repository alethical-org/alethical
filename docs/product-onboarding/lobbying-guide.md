<!-- describes: apps/frontend/src/screens/redesign/LobbyingLandingScreen.tsx, apps/frontend/src/screens/redesign/LobbyingPrincipalsScreen.tsx, apps/frontend/src/screens/redesign/LobbyingLobbyistsScreen.tsx, apps/frontend/src/screens/redesign/LobbyingPrincipalScreen.tsx, apps/frontend/src/screens/redesign/LobbyingLobbyistScreen.tsx, apps/frontend/src/lib/lobbyingDirectoryCopy.ts, apps/frontend/src/lib/lobbyingRecordCopy.ts, apps/frontend/src/lib/lobbyingTypes.ts, apps/frontend/src/lib/lobbyingPageMatch.ts, apps/frontend/src/data/lobbying.ts, apps/frontend/src/data/moneyNameSearch.ts, apps/frontend/src/hooks/useLobbying.ts, apps/frontend/src/hooks/useLobbyingNameSearch.ts, apps/frontend/src/components/lobbying/LobbyingPageFrame.tsx, apps/frontend/src/components/lobbying/LobbyingSearchResults.tsx, apps/frontend/src/lib/lobbyingSearch.ts, apps/frontend/src/lib/lobbyingPageSnapshot.ts, apps/frontend/src/lib/lobbyingMetadata.ts, apps/frontend/src/components/lobbying/LobbyingDonationContext.tsx, apps/frontend/src/components/lobbying/LobbyingDonationControls.tsx, apps/frontend/src/components/lobbying/LobbyingChoiceMenu.tsx, apps/frontend/src/components/lobbying/LobbyistDirectoryCard.tsx, apps/frontend/src/theme/directoryRows.ts, apps/frontend/src/lib/lobbyingDonationDirectory.ts, apps/frontend/src/lib/lobbyingPanelCopy.ts, apps/frontend/src/navigation/webRoutes.ts, api/page.ts, api/sitemap.ts -->

# How the lobbying pages work

Net: `/money/lobbying` shows who was registered to lobby Minnesota when the displayed
files were copied, which organizations they represented, and what those organizations
report spending in each year.

The Board calls a person or organization that funds lobbying and must report its spending
under Minnesota law a **principal**. The lobbyist list and the yearly spending file are
different records, copied together with
1 displayed date. Campaign donations come from a separate file with its own copy date.
The source and recovery process is described in
[lobbying-source-import.md](../operations/lobbying-source-import.md).

## Addresses and entry points

| Address                                           | What it shows                                                           |
| ------------------------------------------------- | ----------------------------------------------------------------------- |
| `/money/lobbying`                                 | Search, 2 directory links, source date, source link and coverage limits |
| `/money/lobbying/lobbyists`                       | Registered lobbyists, with name search and annual donation order                     |
| `/money/lobbying/principals`                      | Distinct organization IDs from either lobbying file                     |
| `/money/lobbying/lobbyists/<name>-<registration>` | Listed clients and campaign contribution records matched by source or report registration   |
| `/money/lobbying/principals/<name>-<entity ID>`   | Official yearly spending and lobbyists listed for that organization     |

Only the final number identifies a record. The readable name in an address does not
choose or join identities. Each address opens directly, without first visiting another
screen. `/money` has a sixth lane named Lobbying. `/money/search` adds 2 separately
counted groups, Lobbyists and Principals. The lobbying-under-development strip is removed
from all money screens in the same release.

The “Back to Lobbying” link on a lobbyist or principal record always opens
`/money/lobbying`. Its label names that destination, so it does not follow an earlier
browser-history entry.

## Search within lobbying

Individual lobbyist and principal records have Share controls; the landing and
chooser directories do not. The window names the kind of record, then shows its
title once and complementary context. Lobbyist context reflects registration
status; principal context names reported spending and listed lobbyists.
[How sharing works](sharing-guide.md) owns the shared controls and destinations.

Submitting the name field on `/money/lobbying` keeps the reader on that address and
stores the submitted query in `q`. Search needs at least 3 characters and runs on
Search or Enter. Typing alone does not submit. A shorter submission keeps the last
results under their original query heading and shows “Enter at least 3 characters”.

Lobbyists appear before Principals, with up to 5 rows per group. Each group carries
its own exact count, including zero when the search succeeds without matches. A
failed group carries its own retry and no count. A successful group stays available
when the other fails. Searches use separate lobbying list requests; campaign searches
run only after “Search all money records for “{query}”” is opened.

“View all matching lobbyists” and “View all matching principals” retain the submitted
query in their full directory links. The ordinary browse cards open unfiltered lists;
they condense below results and stack on phones. “Clear search” removes the query,
restores the starting view and focuses the field. Old responses cannot restore cleared
results or replace a newer search. Refresh and browser history preserve the submitted
query; returning from a result restores the saved scroll position.

Principal rows display their stated latest year when available. A principal found only
in the lobbyist list remains unlinked and explains why there is no spending page.
Distinct alternate registered spellings appear beneath the spending-file name, matched
by official entity ID within the same pair of source files, never by similar names.
The landing search and the directory both match current registered spellings.
All the words must appear in one spelling. A match shows the entity once, under
the spending-file name when available. An exact lobbyist registration number also
works in the landing search, including with a leading # or zeros. The previews
use name order and skip contribution rankings and spending totals.

The opening says “Find registered lobbyists, the organizations they represent, and what
those organizations report spending on lobbying in Minnesota.” The field label says
“Search lobbying records,” its placeholder says “Search by name,” and the helper says
“Find lobbyists or organizations using all or part of a name.” A spelling reminder appears
only after a search has no matches. The Lobbyists card defines lobbyists as “People
registered to influence government decisions on behalf of others.” The Principals card
defines principals as “People or organizations that fund lobbying and must report their
spending under Minnesota law.” The Lobbyists card says “LOBBYISTS LISTED”; the Principals
card says “ORGANIZATIONS REPORTED SPENDING FOR {year},” so its count cannot be mistaken for
the larger directory population. The source card says “RECORDS LAST COPIED” and “These
records come from the Minnesota Campaign Finance and Public Disclosure Board.” It links to
the official downloads using the shared horizontal arrow. The page leaves 56 pixels between
the information cards and footer on phones, 72 on tablets and 88 on desktop.
Counts and supporting explanations are at least 15 pixels; controls are at least
44 pixels tall. A short live announcement describes search changes while result links
remain ordinary links within list items.

## The 2 directories

Both directories show 50 rows per numbered page. Each one labels its field for the kind of
name it accepts. Principals says “Search by name” in the field and “Enter all or part of a
name”; Lobbyists says “Name or registration number”. Enter name fragments in either order. An exact lobbyist registration number may include # or leading zeros. Minnesota and MN are interchangeable as words in organization names.
The typed name and page number stay in
the address as `q` and `page`, including Back and Forward. The name box searches the filed or
registered name without guessing spellings. Ordinary Previous and Next links work before
the app starts, and `/sitemap.xml` names every numbered page, so each one is reachable
without walking there. A numbered page beyond the whole count keeps the HTTP 404 status for direct requests and
offers a first-page link with the selected year and order. The response is not cached or indexed.
Unsupported years or sort values show which selection was used. A valid year outside a file’s
coverage stays selected with a coverage notice. The public directory checks page size, offset,
search text, year, scope and sort before displaying or caching results. The search box reserves
space for the source date above it. It uses the shared search-field border and glow for keyboard
focus. Navigation links and menu buttons use the shared outline.
Every principal with spending rows and every currently registered lobbyist has its own
sitemap row too (`/sitemaps/lobbying-principals.xml`, `/sitemaps/lobbying-lobbyists.xml`);
a record reached under a mistyped name forwards to the source spelling's address. Each
lobbying page's browser-tab title names the state (“Kozak, Andrew — Minnesota lobbyist”), and
its description says what that kind of page shows and where the records come from
(`apps/frontend/src/lib/lobbyingMetadata.ts`).

The Lobbyists directory defines lobbyists, invites readers to open a lobbyist to see listed clients, and
dates the copied registration list as “Lobbyist registration list copied {date}”, directly
under the introduction and above the name field. Its rows say “client listed” or “clients listed.” The
Principals directory explains the Board’s word, says that it combines names from different
reporting years and the dated lobbyist list, and distinguishes its total from the Lobbying
page’s named-year spending count. A row with spending says “Latest spending year in these
records: {year}.”

The showing line uses the whole served count, for example
"Showing 51–100 of 1,665 registered lobbyists". Page counts are never added across kinds.
Changing the name keeps any previous result explicitly marked as previous until the new response arrives.
On both directories, Previous and Next bring the top of the results card back
into view and move keyboard focus there, so a reader is never dropped at the foot of a page
they have not seen. Browser Back is not a page change and keeps the place the browser
restored; changing the name, year or order returns to page 1 without scrolling, because the
reader is already looking at the control that did it.

Principals include IDs found only in the copied lobbyist list. Such a row is plain text, in both
the directory and search, with "No spending rows in the Board's file through {latest year},
so no page to open". A link requires spending rows under the same entity ID. The displayed
record name comes from the spending file where that file holds the principal.

## Principal spending

Choose All years to compare the sum of documented annual totals. The coverage count shows how many published years have usable amounts. Missing reports contribute no amount. A reported zero remains visible. Duplicate filings for a year or a filing without a year or annual total can prevent a combined total. Inspect the underlying filings in the profile. Annual spending remains available for comparison within one year.

## Lobbyist contributions

Search by name or registration number. The public directory opens on All years and Largest recorded. This compares documented amounts including clearly marked partial subtotals. Choose a filing year to limit the period. Most contributed and Least contributed order only verified totals. Name A–Z remains available. Missing amounts come last. The count covers all matches. Each registration counts distinct client IDs on the copied list. Repeated spellings for one ID count once. A partial subtotal shows what the available records establish. The current filing year can still be in progress.

On a profile recipients appear in descending order of documented amount. Verified totals precede partial subtotals on ties. Unknown amounts come last. A payment outside its filing year or dated in the future remains visible with a note explaining its exclusion.

Links between people and organizations carry the selected year or All years.
A spending year before 2015 opens All years for personal giving because the
contribution directory starts in 2015. A link from a committee payment carries
its filing year. In Research, the association directory explains when no verified
campaign totals are available and lists those associations by name.

The selected period controls personal giving. The registration list has its own copy date. Search or period changes reset pagination. During an update the previous records keep their original labels and links. Retry a failed update in place. Back restores the search and place in the list.

An amount uses unchanged Contribution rows for the selected source year. The original
path requires exact registration number, Lobbyist contributor kind, and every recipient's
full-year itemized comparison agreeing within $0.01 for the same published contribution
snapshot and current filings snapshot, with a passed self-test and December 31 cutoff.

A donor-specific path compares the complete known donor records with effective official
reports by date, signed cash or in-kind amount and repeated-row count. It can support a
donor despite another donor causing the committee-wide disagreement. An explicit
registration in the official report may establish a held row's missing identity only
when name, date, amount and contribution kind agree uniquely. Name alone is insufficient.
The contribution download and its original rows never change.

Regular and special-election report periods must fit without gaps or overlap. A late
start requires the period headers of every effective report in the catalogue, not an
assumption that earlier giving was zero. Earlier cumulative reports establish coverage
only and their payments are not added again. Cross-year reports are checked in full,
then their transactions are compared for the selected calendar year. A held source-year
row dated outside that year cannot pass this donor-specific check; the date is not moved.

Missing payments or amounts, conflicting identity evidence and unsupported recipients prevent a verified total. An unsuccessful new check
cannot forget a previously established donor/recipient relationship and publish a smaller
amount. New effective reports invalidate superseded comparisons even when their PDFs
cannot be read. A partially pruned contribution snapshot withholds all amounts. State
political contribution refunds are not returned gifts and are not subtracted.

The source-bound proof and its official reports are retained separately. The directory
and profile consume the same successful row associations. Collection, audit review,
publication and rollback are described in
[lobbyist-donor-evidence.md](../operations/lobbyist-donor-evidence.md).

Older API clients can still request completed years without the filing scope. “No matching donation records” and
“Amount unavailable” never become $0. This approved directory order does not
rank influence, combine donors or join client spending to donations.

## Profile labels

Loaded lobbyist records show **Lobbyist profile · Registration {number}** above the
name. Principal records show **Lobbying principal profile · Entity ID {id}**;
this does not guess whether the principal is a person or an organization. Source
text uses sentence case, with capitals applied visually. Both labels follow the
shared profile treatment in [design-principles.md](../design/design-principles.md).
The label wraps between words, keeping the middle dot with the preceding text and
the identifier phrase together. Loading and unavailable states omit the label.

## The principal address

The page defines a principal as a person or organization that funds lobbying and must
report its spending under Minnesota law. The heading names the Board entity ID and the
date the lobbying records were copied.

The first card prints each official yearly row, newest first. Its explanation says each
row is 1 calendar year, reports are due the following March and every figure comes from
the Minnesota Campaign Finance and Public Disclosure Board. The official
organizations-search source link sits in this card with the standard horizontal arrow.
The notes first explain the 5 categories, then explain rounding and filed `$0` values,
then explain why older spending was commonly reported under General. The “Not reported”
definition appears only when at least 1 amount is blank.

At 1100 pixels and wider, the figures use 7 labelled columns: Year, Total spent, PUC,
General, Legislative, Administrative and Metropolitan. Year and Total spent carry the
strongest weight, and 1 vertical line separates them from the 5-category breakdown. At
smaller widths, each year becomes a block with the year and Total spent on 1 line, followed
by 5 rows pairing each category label with its amount. Every width shows all 5 categories.
Total spent is the Board’s own figure; the screen adds no total across years. Whole dollars
cut off cents rather than rounding. A filed zero prints `$0`. Every blank amount says “Not
reported” and never becomes zero.

The annual report is due the following March. The downloaded file does not prove the day
each report was filed, so the screen says "with reports due the following March". It does
not claim every filing arrived by 15 March. The Board's 2026 calendar moved that year's
deadline to Monday 16 March.

The second card names lobbyists listed for this principal in records copied on the displayed
date, not the lobbyists from each spending year. The official lobbyist-search source link
sits before the full count. The first 5 rows appear immediately, and the reveal control
names the number it will add. When the association's printed principal name differs
from the spending file's name, the heading area says "Registered as {name} in the lobbyist
list". A successfully read empty list has its own no-lobbyist sentence; a failed read does
not claim an empty list.

At phone widths, Share sits below the copied-date line so the title, definition and date
each use the full content width. At tablet and computer widths, Share stays beside the
heading block.

## The lobbyist address

“Organizations represented” lists distinct principal IDs from the copied list, retaining the
source order. Its explanation uses the full card width. It starts with the whole count,
reveals 5 rows, then offers “Show 5 more clients” until all rows are visible. The list holds
no past clients. A registration missing from the copied list says “not listed on the copy
date”; it can still have older donations.

The personal contributions section shows an all-years amount plus a breakdown by filing year. Choose a year to see each recipient with its amount and payment count inline. Open a recipient row to inspect dates and individual records. A committee link requires supporting evidence. A documented partial amount remains labelled. No matching records does not establish zero giving.

A lobbyist's own payments are separate from spending by represented organizations. A contribution or appearance on a hearing agenda does not establish who requested a bill.

## Expanded donation rows elsewhere

On legislator and committee Campaign money views, the Lobbyists tab keeps each printed
name, employer and payment count. Expansion adds the held registration and
"See who {name} represents" when the copied list resolves it. A changed name reads
"Registration {n} · registered as {list name}". An absent registration reads
"Registration {n} · not listed on the copy date" without a link.

A missing number or failed lookup never means not registered. Several registration
numbers under the same printed name receive separate contexts, with no guessed identity.
Committees & Funds use the same expanded panel shape and their known committee links.

## Source states and reading aids

Loading and failed requests have their own messages and retry controls. A failed read
does not print a no-record statement. The 1 lobbying copy date describes both files;
the separate campaign-donation copy date never borrows that date. No address, postcode,
telephone or email field is stored by the active-list parser or exposed by these screens.

Layouts change at 768 and 1100 pixels. Controls are at least 44 pixels tall, explanatory
text is at least 15 pixels on a phone, and digits use equally wide figures. Tables have
captions and row/column headers. Collections are lists, and plain records have no dead link.

## Real checks

The 13 September 2026 pair has 1,665 lobbyists and 5,395 listed associations. The union
directory has 3,443 principal IDs. The latest reported spending year is 2025, with 1,748
principals having at least one stated amount. These are dated checks, not fixed page copy.

Kozak, Andrew (141) has 3 separate payments to committee 17868 in 2025. Registration
9865 has 86 clients, revealed 5 at a time. Tests also cover both directory page-2
responses, an active-list-only principal, a blank spending row, a real zero, earlier rows
carrying later kinds, and failure versus absence. A repeated committee-link lookup was
removed only after its observed recipient numbers were shown to prove the same links in
the same pinned contribution copy.

The annual donation controls and source guard are tracked in
[issue 2292](https://github.com/alethical-org/alethical/issues/2292). The scoped
directory exception also appears in the campaign-finance architecture and grounded
answer rules; other lobbying surfaces retain their separate-record limits.


## Record counts, matching and uncertainty

Contribution counts label matching **records**, not independently proven separate donations.
The limit stays visible beside the count. The registration number and contribution-file copy
date identify the method and source. An expandable “How these records are counted” explains
missing registration numbers, unnamed contributions, different filing periods, and repeated
or corrected source records. A copied date is not a claim that every filing runs through that date.
Name-based counts can differ from registration-based counts because spellings vary and some
rows lack registration numbers. Neither method establishes a complete giving history.

The directory keeps campaign contributions versus client lobbying spending, incomplete giving,
and no matching records versus no giving visible without expansion. Its expanded explanation
also distinguishes listed clients on the copy date from the selected contribution year.
The $200 yearly donor-to-recipient naming threshold, and $500 ballot-question exception,
apply to campaign contributions, not a principal’s lobbying spending. Smaller gifts can be named.

A specific known discrepancy is not replaced by a generic disclaimer. Registration 8692 on
contribution release `af236cca-a4f8-4efe-9a3a-025259ea380e` carries “All-years count under review”
beside its records. It identifies 1,194 records carrying registration 8692 in the September 1 source and 1,203 in
the September 19 download, corrected registration numbers, added records, and an unresolved
separate-donation count. Official-report matches can add profile records without changing
those original source-file counts. It remains expressly all-years when a year is selected. It does not
appear for another registration, another release, or a failed source read.
[The September 19 investigation](../research/carlson-contribution-record-review.md) records
the evidence and remaining limits. A source refresh requires reviewing that notice.

The lobbyist profile groups and filters by **filing year**, the source file’s year field. A payment date can be in another calendar year, especially across special-election reporting periods. The annual directory’s guarded completed-calendar-year amounts keep their existing full-year checks.
