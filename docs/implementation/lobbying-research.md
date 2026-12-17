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
| Registrations | /directory?view=registrations |
| Lobbyist profile | /lobbyists/5013 |
| Association profile | /principals/444?year=2024 |

Use the selected reporting year in place of 2024. The register describes the published roster at its observation date. A year narrows financial records only. Previous observations do not establish start or termination dates.

Directory reads accept q, limit and offset. Name is the default sort. Use sort=contributions for people or associations and sort=spending for associations. Association filters include client_type, industry and reporting_status (reported or missing). Keep the query, filters, sort and page in the browser history entry. Restore scroll position after the directory rows render.

Personal contribution rankings cover filing years from 2015. Current-year records are marked partial. Totals require a matching filing comparison or donor-specific proof. Omit year for the entire range. The existing proof checks apply before ranking and pagination. A receipt links to a committee by registration, filing year, release and record number. Use transaction_api to locate the payment group. The annual filing link identifies the effective year-end report when unambiguous. A blank total, an absent record and an explicit zero have different meanings.

The association profile keeps program links separate from owned accounts. Only documented ownership for the specific filing year qualifies an account for the outgoing total. No ownership links were established in the current catalogue. The two Chamber programs use their own committee reads. Invoice visibility follows the existing expense endpoint. The documented 2022 Pro Jobs Majority flow remains scoped to that filing.
