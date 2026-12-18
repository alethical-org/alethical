# Lobbying search and profiles

These signed-in reads use the existing finance access checks. All paths below start at `/api/v1/finance/research/lobbying`. No source import or migration is required.

| Screen | Request suffix |
| --- | --- |
| Browse reporting years | ?tab=overview |
| Search people and associations | ?tab=overview&q=Chamber |
| Registered lobbyists | /directory?view=lobbyists |
| Organizations represented | /directory?view=associations&represented=true&year=2024 |
| Organizations with reported spending | /directory?view=associations&represented=true&reporting_status=reported&year=2024 |
| All associations including spending-only records | /directory?view=associations&year=2024 |
| Spending across reported years | /directory?view=associations&year=all&sort=spending |
| Association across years | /principals/444?year=all |
| Registrations | /directory?view=registrations |
| Lobbyist profile | /lobbyists/5013 |
| Association profile | /principals/444?year=2024 |

Use the selected reporting year in place of 2024. The register describes the published roster at its observation date. A year narrows financial records only. Previous observations do not establish start or termination dates.

The signed-in Overview defaults to the latest spending year. The unfiltered
`?tab=overview` response includes `lobbying_all_years` beside annual findings.
Choosing **All years** uses the same roster and counts each represented organization
once if it reports any spending field, including zero. The association cards open
`year=all` with the same filters. Registered lobbyists opens all filing years.
Annual source links retain their specific year.

Directory reads accept q, limit and offset. Name is the default sort. Match name fragments in either order. Overview counts matching names in the same query as the visible rows, with a separate count for an empty later page. Use sort=contributions for people or associations and sort=spending for associations. Association filters include client_type, industry and reporting_status (reported or missing). Keep the query, filters, sort and page in the browser history entry. Restore scroll position after the directory rows render.

Personal contribution rankings cover filing years from 2015. Current-year records are marked partial. Totals require a matching filing comparison or donor-specific proof. Omit year for the entire range. The existing proof checks apply before ranking and pagination. A receipt links to a committee by registration, filing year, release and record number. Use transaction_api to locate the payment group. The annual filing link identifies the effective year-end report when unambiguous. A blank total, an absent record and an explicit zero have different meanings.

The association profile keeps program links separate from owned accounts. Only documented ownership for the specific filing year qualifies an account for the outgoing total. No ownership links were established in the current catalogue. The two Chamber programs use their own committee reads. Invoice visibility follows the existing expense endpoint. The documented 2022 Pro Jobs Majority flow remains scoped to that filing.

## December 17 revision

Both sites order recipients by documented amount within the period, highest first. Show the available personal contribution amount inline. Partial subtotals keep their label. Unknown amounts come last.

Signed-in search opens in name order. The public lobbyist directory opens on Largest recorded. A signed-in filing year change retains the same registration, organizations and controls during the request. Hide the previous period’s transactions and display a local retry if the request fails. Never reuse another account or person’s profile.

Keep the transaction dates and filing links in the expandable detail. Retain the all-years summary while filtering the profile by year. A documented subtotal can be displayed with a partial label. Only supported totals participate in the verified ranking. The Largest recorded sort (sort=documented for lobbyists, requiring scope=filing on the public endpoint) compares exact signed amounts including partial subtotals before paging. Equal amounts put verified totals first, then names and registration numbers. Unknown amounts follow refunds. A sort never changes verification or recipient attribution. Missing amounts remain unknown. Deduct signed returns once. Show current reporting coverage separately from reconciliation.

For signed-in associations omit year to use the latest spending year. An explicit `year=all` returns a null selected year plus `source_years`. Count each unique usable year once. An undated row or duplicate year or absent annual total prevents publishing the combined amount. Return the filings for review. Fetch detail for the visible page after ordering. Reuse donor evidence only within the same pinned read.

The public directory and profile opt in with `/api/v1/lobbying/lobbyists?scope=filing` and `/api/v1/lobbying/lobbyists/{registration}?scope=filing`. The directory accepts an optional filing year. Omit it for all years. The profile includes annual breakdowns for local selection. Existing directory consumers without scope retain the completed-year contract. For public principals use `/api/v1/lobbying/principals?scope=all` or select one year with `year`. Server-rendered links and app navigation carry the same selection.

These views do not change the rules for generated answers. A payment does not identify a bill requester.

Signed-in year links retain the requested period when it falls outside published coverage. If a link cannot be parsed the page states which period it opened. Lobbyists default to all filing years. Associations default to the latest year with a reported amount (`source_latest_year`). This can be earlier than a blank filing in `source_years`. A mismatched profile ID or reporting period triggers a retry option. Activity records require a matching identity and citations. An invalid activity response leaves the directory usable.
