# Data ingestion guide

<!-- describes: alethical/pipeline/record_refresh.py, alethical/pipeline/legislative_refresh.py, alethical/pipeline/legislative_calendar.py, alethical/pipeline/sessions.py, alethical/pipeline/campaign_finance_notices.py, alethical/pipeline/election_results_refresh.py, scripts/report_source_refresh_health.py, scripts/refresh_fcc_records.py, scripts/discover_legislative_records.py, scripts/discover_campaign_records.py, .github/workflows/source-record-refresh.yml -->

**Net:** This is the one page that lists every public record Alethical tracks, how often
we check its official source, how soon a new item should reach readers on alethical.com
and alethical.ai, where the gaps are today, and who answers when a check fails. A reader
can open the job table and prove, record by record, whether a target was met.

How to run ingestion by hand is a different subject, owned by the
[full-stack ingestion onboarding guide](../product-onboarding/data-ingestion-onboarding.md).
Recovery steps for a stalled or damaged refresh are in
[production ingestion refresh](production-ingestion-refresh.md). [What runs, when, and
what it costs](jobs-and-scripts.md) owns the job inventory, and [the build
plan](../implementation/sitewide-record-refresh.md#source-cadence-lanes-and-clearing) owns
each job's cadence.

## How updates run

- **One shared updater.** A 60-second wake from the website's own server asks the updater
  which checks are due; it is the primary trigger. GitHub's hourly clock (set for minute
  17 of every hour) also asks, but its starts are irregular: of the 24 hourly starts
  expected on December 14, 2026, GitHub ran 2 (at 01:59 and 17:37 UTC). For December 8
  to 15 it ran 2, 2, 2, 1, 2, 1, 2 and 1 a day, and the last on December 15 started at
  14:05 UTC (counts read December 15, 2026). A check never depends on the hourly clock.
  A wake or a queued request is never a completed check.
- **7 record families are on:** campaign money, large contribution notices, legislative,
  lobbying, supporting sources, FCC, and election returns. The family list is held in
  GitHub (`SOURCE_REFRESH_FAMILIES`) and Railway (`ALETHICAL_SOURCE_REFRESH_FAMILIES`),
  kept paired by [the activation procedure](source-refresh-dispatch.md#staged-family-activation).
- **Urgent lane and slow lane.** Each record has a fast "discovery" check that only asks
  the official source what is new, and a slow "full sweep" that rereads everything to
  catch corrections. A check in the same lane never overlaps another, and a job that has
  waited longest gets priority, so an old full sweep eventually outranks new discovery.
- **Every check ends in 1 of 5 ways:** succeeded; continuing (a long job did part of its
  work and is due again); deferred; failed; or interrupted. A check can also stop for
  review, which needs a person. What a review stop published before it stopped differs by
  record, and each record's table says so where it is known. Where a table is silent,
  that is not established. A run asked for a check that another run already holds, that
  is not due yet, or that has too little time left ends clean with a "not started" line,
  because nothing is wrong; only a forced check, or a check that is switched off, reports
  that as deferred.
- **A check is overdue** when the current time passes its last check plus its interval
  plus its time limit.
- **Accepted changes reach readers** by clearing Cloudflare's saved API answers and the
  website's saved pages. A failed clear stays owed and is retried.

## Current state

### Live status

Read from the production job table between 22:52 and 23:06 UTC on December 15, 2026.
Attempts are counted over the 7 days to 22:52 UTC. A check that is continuing did part of
its work and is due again; it is not a completed pass.

| Check | Record | Tries | Succeeded | Continuing | Review stop | Failed | Interrupted | Last start (UTC) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `bills-discovery-<session>` | Bills | 527 | 527 | 0 | 0 | 0 | 0 | 21:21 |
| `bills-backdated-discovery-<session>` | Bills | 7 | 7 | 0 | 0 | 0 | 0 | 21:23 |
| `bills-<session>` (2025–2026 regular) | Bills | 251 | 0 | 228 | 0 | 22 | 1 | 21:33 |
| `bills-<session>` (2025 special) | Bills | 29 | 0 | 2 | 0 | 27 | 0 | 20:21 |
| `votes` | Roll-call votes | 160 | 0 | 0 | 160 | 0 | 0 | 21:18 |
| `roster-discovery` | Roster | 600 | 588 | 0 | 0 | 12 | 0 | 21:23 |
| `roster` | Roster | 46 | 40 | 0 | 0 | 6 | 0 | 19:45 |
| `sessions` | Sessions | 7 | 7 | 0 | 0 | 0 | 0 | 04:30 |
| `campaign-discovery` | Report lists | 510 | 0 | 0 | 0 | 510 | 0 | 21:28 |
| `campaign-money` | Payments, totals | 22 | 0 | 0 | 0 | 22 | 0 | 18:32 |
| `campaign-rechecks` | Payments, totals | 3,270 | 1 | 3,269 | 0 | 0 | 0 | 21:32 |
| `campaign-completion` | Totals | 162 | 161 | 0 | 0 | 1 | 0 | 21:30 |
| `filing-dates` | Filing dates | 250 | 0 | 244 | 6 | 0 | 0 | 08:33 |
| `filing-dates-recent` | Filing dates | 578 | 0 | 436 | 142 | 0 | 0 | 20:45 |
| `notices` | Large contribution notices | 165 | 161 | 2 | 0 | 2 | 0 | 21:04 |
| `notice-amendments` | Large contribution notices | 1 | 1 | 0 | 0 | 0 | 0 | 03:19 on Dec 13 |
| `statement-amendments` | Disclosure statements | 6 | 0 | 4 | 1 | 1 | 0 | 12:53 on Dec 11 |
| `refunds` | Refunds | 0 | 0 | 0 | 0 | 0 | 0 | 03:21 on Nov 24 |
| `lobbying-discovery` | Lobbying | 592 | 590 | 0 | 0 | 2 | 0 | 21:19 |
| `lobbying` | Lobbying | 162 | 162 | 0 | 0 | 0 | 0 | 21:31 |
| `donor-proof-preparation` | Donor evidence | 7 | 0 | 0 | 7 | 0 | 0 | 06:14 |
| `candidates` | Candidates | 163 | 0 | 0 | 160 | 3 | 0 | 20:34 |
| `election-results` | Election returns | 7 | 7 | 0 | 0 | 0 | 0 | 15:51 |
| `maps-discovery` | District maps | 162 | 162 | 0 | 0 | 0 | 0 | 20:51 |
| `maps` | District maps | 7 | 0 | 0 | 7 | 0 | 0 | 04:22 |
| `zip` | ZIP references | 7 | 0 | 0 | 7 | 0 | 0 | 04:27 |
| `fcc` | FCC 3 stations | 164 | 0 | 0 | 142 | 22 | 0 | 21:01 |
| `source-clearing` | Saved-page clearing | 124 | 111 | 0 | 0 | 13 | 0 | 21:01 |

Across all checks in the table: 7,986 tries, of which 2,525 succeeded, 4,185 are continuing, 632 stopped for review, 643 failed and 1 was interrupted. A review stop is its own
outcome: it is neither a success nor a failure, and it needs a person.

The earliest bill full-inventory attempt in the retained record is October 25, 2026. Neither
full-inventory check has a completed pass in that record, and the cause is open.
`source-clearing` is failing: its state shows 2 consecutive failures, last finished 21:01
UTC, with page clearing pending and its source not collected. Its last success was 20:42
UTC.

Gaps readers can see today:

1. **6,463 bills have no current summary and alethical.com does not show them:** 6,460 of
   the 10,472 regular-session bills (4,012 shown) and 3 of the 46 special-session bills
   (43 shown), 4,055 of 10,518 in all. The hold on
   [issue 2761](https://github.com/alethical-org/alethical/issues/2761) is lifted. A
   "Summary unavailable" listing that shows these bills on alethical.com is planned, not
   merged. Signed-in alethical.ai shows the 10,518 count. A reader's own Tracked page
   shows a tracked bill without a summary.
2. **Official campaign totals are 7 days old.** The totals readers see were copied
   December 8, 2026. 15 newer copies, the newest started December 15 at 18:35 UTC, are
   held back because a quality check fails: a filer that had published figures would lose
   them. Payment rows are not affected.
3. **District maps await review.** Both official downloads differ from the reviewed
   copy, so nothing replaced it. The map check publishes nothing until a person approves.

### Incident snapshot: December 15, 2026

This snapshot is dated. After each repair, the Alethical admin role reconciles it with
the live status table, replacing the snapshot with the recovery times. A check or job is
marked live again, or live for the first time, only on observed production operation: a
completed run that wrote to the source records. A merged repair or change is never enough.

**Automatic checks stopped.** The last attempt of any check started at 21:33 UTC. The
wake signal kept dispatching: the updater's state table holds one `dispatch:*` row per
check, and the latest dispatch read at 23:05 UTC. The step that plans which checks run
cannot read the production database keys, so no check is starting on its own. The health
issue ([issue 2718, "Public-record updates need attention"](https://github.com/alethical-org/alethical/issues/2718))
lists the failed steps, mentioned at 21:35 UTC, and
[pull request 3171](https://github.com/alethical-org/alethical/pull/3171) is the repair.
The "Last start" times in the table above are the last checks that ran before this stop.

**Checks resumed.** [Pull request 3171](https://github.com/alethical-org/alethical/pull/3171)
merged at 23:18 UTC. The first check after the stop started at 23:24 UTC. Read at 00:02 UTC
on December 16: 31 tries since the stop, of which 11 succeeded, 13 are continuing, 2
failed, 3 stopped for review and 2 were still running. The bills check is live again: its
first pass after the stop ran from 23:34 to 23:49 UTC in 3 continuing turns and updated 176
bills in the source records (the bill cursor moved from 94-2026-SF5038 to 94-2026-SF5238,
read at 00:02 UTC on December 16 from the bill table). The notices check completed at 23:31
UTC, but its writes are not yet read, so it and every other check stay unmarked here.

## Targets: from official posting to readers

A target is the time from the official source posting an item to that item being visible
on alethical.com and alethical.ai. Both sites read the same published records through the
same API, so 1 target covers both. Which site carries which record is read from code and
documents, not from a browser check. The "release window" for each record is the period
when the source posts new items and a person is likely waiting.

| Record | Release window | Target |
| --- | --- | --- |
| Bills, bill actions and roll-call votes | While the Legislature sits, in a special session, and for 14 days after adjournment | 15 minutes |
| Large contribution notices | The days between the cut-off of the last report before an election and the election (2026: July 21–August 10 and October 20–November 2) | 15 minutes in a window; 1 hour otherwise |
| Newly posted campaign reports (the filing lists) | From 8 a.m. Central the day after a report is due | 15 minutes |
| Legislator roster | None | 4 hours |
| Lobbying | None | 1 hour |
| Campaign payment rows | None | 1 day |
| Official campaign totals | None | The morning after posting, shown only once validated |

The totals target has 2 parts on a release day: by 8:15 a.m. Central a probe (planned, not live) records
whether at least 1 year-end report is released on the Board, and by 10:00 a.m. Central
the full totals are verified. On the day after each due date, an automatic 8 a.m. trigger
requests the totals run, independent of the Board's lists. That trigger is planned, not
merged. The probe and the trigger stay marked planned in this guide until the pull request that adds
them merges; each word changes to live only after its first completed production run is observed, never on the merge alone.

**A first-sighting delay is a lower bound.** Where the source carries no posting time (the
Board's lobbying, notice and statement downloads, and bill actions and votes, which carry
a date but no time of day), the delay is measured from the first check that saw the item.
The true posting time lies between the last check that did not see the item and that first
check, so the measured delay is a lower bound on the posting-to-visible time. Each figure
measured this way says so.

Outside a release window a bill still reaches readers at the interval in its section.
Election returns, FCC files, candidates, maps and ZIP references have no target; their
sections say how often they are checked.

### Delivery is separate from collection

A completed check proves collection. It does not prove delivery, because accepted changes
still clear saved pages and search before a reader sees them. No record has been timed
end to end on each surface. A cell holds a timestamp only when the same item was timed
on that surface; a page load or a check's success never stands in for delivery. Every cell
below is "Not timed", which is unknown, not inferred.

| Record | alethical.com | alethical.ai | Site search |
| --- | --- | --- | --- |
| Bills, actions, roll-call votes | Not timed | Not timed | Not timed |
| Roster, committees | Not timed | Not timed | Not timed |
| Campaign payments, totals, report lists | Not timed | Not timed | Not timed |
| Large contribution notices, statements, refunds | Not timed | Not timed | Not timed |
| Lobbying | Not timed | Not timed | Not timed |
| Candidates, election returns | Not timed | Not timed | Not timed |
| FCC 3 stations | Page not found | Not timed | Not timed |

## What each source posts, and when

A campaign report has 2 dates. The **filing date** is when a committee files it. The
**public posting date** is later: Minnesota Statutes
[section 10A.20, subdivision 1b](https://www.revisor.mn.gov/statutes/cite/10A.20#stat.10A.20.1b)
holds a report nonpublic until 8 a.m. the day after it was due. That is the earliest a
report may be public, not proof that the Board has posted it. We cannot see a report
before it is public, so the target above starts at posting.

### Report schedule at a glance

The [filing calendar guide](../product-onboarding/campaign-finance-filing-calendar-guide.md#the-rules-behind-the-calendars)
owns the money calendar, with the rules behind it. This table summarizes it. 8 a.m.
Central the day after a report's due date is the earliest time the report may be public
([section 10A.20, subdivision 1b](https://www.revisor.mn.gov/statutes/cite/10A.20#stat.10A.20.1b)).
It does not show that the Board has posted the report; the 8:15 a.m. probe, which is planned and not live, is to check that.
A due date that falls on a weekend moves to the next business day.

| Filer | Reports | Due rule | Citation |
| --- | --- | --- | --- |
| Principal campaign committees of legislative and district court candidates whose names are on the ballot that year | Pre-primary, pre-general, year-end | 15 days before the primary, 10 days before the general election, January 31 | [10A.20 subd. 2(a), (b)](https://www.revisor.mn.gov/statutes/cite/10A.20) |
| Principal campaign committees of constitutional office and appellate court candidates whose seat is on the ballot | April, June, pre-primary, 42 days and 10 days before the general election, year-end | April 14, June 14, 15 days before the primary, 42 and 10 days before the general election, January 31 | 10A.20 subd. 2(a), (e) |
| Parties, caucuses and party units under subd. 2(c); political committees and funds, general election year | April, June, pre-primary, 42 days and 10 days before the general election, year-end | April 14, June 14, 15 days before the primary, 42 and 10 days before the general election, January 31 | 10A.20 subd. 2(a), (c) |
| Other party units, general election year | Pre-primary, pre-general, year-end | 15 days before the primary, 10 days before the general election, January 31 | 10A.20 subd. 2(a), (d) |
| Principal campaign committee of a candidate who did not file for office | Exempt from the June 14 report, the report 15 days before the primary and the report 7 days before a special primary | The other reports in its row above still apply | 10A.20 subd. 2(f)(1) |
| Principal campaign committee of a candidate whose name will not be on the general election ballot | Exempt from the report 42 days before the general election, the report 10 days before it and the report 7 days before a special general election | The other reports in its row above still apply | 10A.20 subd. 2(f)(2) |
| Special elections: principal campaign committees of legislative and district court candidates whose names are on the ballot that year | Reports 7 days before a special primary, 7 days before a special general election, 10 days after the special election cycle | The day counts shown | 10A.20 subd. 2(b) |
| Special elections: constitutional office candidates whose names are on the ballot | The same 3 reports | The day counts shown | 10A.20 subd. 2(e)(6) |
| Political committees, political funds and political party units in a non-general election year, once they spend more than $200 in aggregate on local candidates, independent expenditures for local candidates, or ballot questions | In addition to year-end: April, June, July (15 days before the local primary, whether or not a primary is held), 42 days and 10 days before the local general election | April 14, June 14, then the day counts shown; they begin with the first report due after spending passes $200 | 10A.20 subd. 2a |
| Independent expenditure and ballot question committees and funds | Even year: April, June, July pre-primary, September, pre-general, year-end. Odd year: year-end, plus the local-election reports above | 2026: April 14, June 15, July 27, September 22, October 26, February 1, 2027. 2027 local reports: April 14, June 14, July 26, September 21, October 25, January 31, 2028 | [Board handbook](https://cfb.mn.gov/pdf/publications/handbooks/IE_BQ_handbook.pdf) |
| All filers, year-end after 2026 | 2026 year-end: due February 1, 2027. 2027 year-end: due January 31, 2028 | Earliest public: 8 a.m. Central on February 2, 2027 and February 1, 2028 | [2027 general disclosure calendar](https://cfb.mn.gov/pdf/calendars/2027_general_disclosure_calendar.pdf) |
| Large contribution notices: any loan, contribution or contributions received between the last day covered by the last report before an election and the election | Above $1,000 from any one source to a political committee or fund; above $2,000 to an appellate court candidate's principal campaign committee; above $400 to a district court judge candidate's; above 50 percent of the election segment contribution limit to a constitutional office or legislative candidate's | Filer: in person or electronically by the end of the next business day after receipt, and again in the next required report. Board: posts by the end of the next business day after it receives the notice | 10A.20 subd. 5(a), (b), (c), (d) |
| Large contribution notices: who is excluded | A candidate unopposed in a primary (in that primary), a ballot question political committee or fund (in a primary), a candidate not on the general election ballot (in the general election), and an independent expenditure or ballot question committee or fund below the registration threshold of section 10A.14 subd. 1a, unless the contribution triggers registration, when registration and the notice both apply | Not required | 10A.20 subd. 5(d), (e) |
| Lobbyists | Lobbyist report | January 15 and June 15 | [10A.04 subd. 2](https://www.revisor.mn.gov/statutes/cite/10A.04) |
| Principals (lobbying spending) | Annual report of the preceding calendar year's spending, to the nearest $5,000 | March 15 | 10A.04 subd. 6 |

The Board's calendar for candidates not on the 2026 ballot prints year-end reports only;
the exemptions above are the statute's. A lobbyist or principal report has no release rule
printed in section 10A.04; this guide states none. The filing calendar guide holds the
detail rows.

## Switch to a new Legislature

All terms of office end on the first Monday in January, which in 2027 is January 4
([Minnesota Constitution article VII, section 7](https://www.revisor.mn.gov/constitution/#article_7)).
The Legislative Reference Library records each new term as beginning that same day
([term "1/4/2027 to 12/31/2028"](https://www.lrl.mn.gov/legdb/fulldetail?id=15659)).
Once an official source lists the new members, the whole site
switches to the 95th Legislature: legislator and roster pages, and bill lists.
Committee seats for the 95th load once the House and Senate member pages list its members;
until then legislator pages read "No current committee assignments on record" and the
committee list is empty. Until an official source lists the new members, the site stays on
the 94th. Which source carries the
new members first, and the order the other roster sources switch in, are owned by
[the roster spec's take-office date section](../architecture/legislator-roster-canonical-membership-spec.md#take-office-date-and-the-sources-that-carry-a-new-legislature).

- **The 2027 bill list reads as empty** until the first bills are filed, with a link to
  the 2025–2026 bills. The session convenes January 12, 2027, a different date from the
  start of terms. Early-filed 2027 bills show immediately: the empty message gives way to the list as soon as a bill is collected.
- **A failed load reads differently from "no bills yet".** An empty list means the source
  has no bills; a failed load says the list could not be read.
- **Links to 2025–2026 bills and legislators keep working.**

The switch is not built. The current-session marker names the 94th Legislature's
2025–2026 regular session, and the 95th is not current. The
[bill cadence decision](../architecture/bill-refresh-cadence-decisions.md) owns when its
checks start.

## Records

Each record has 1 table. "Check" names the job in the live status table above, which
holds the last start and outcomes of each. Figures are from the production tables on
December 15, 2026 unless a row says otherwise.

### Bills

| | |
| --- | --- |
| What we hold | Every bill in the 94th Legislature: 10,472 in the 2025–2026 regular session and 46 in the 2025 special session |
| Official source | [Minnesota Revisor of Statutes](https://www.revisor.mn.gov/) |
| How often we check | New and changed bills every 5 minutes while sitting, in a special session, or within 14 days after adjournment, otherwise every 15 minutes; a full inventory every 4 hours while sitting, every 2 hours in a special session, every 4 hours for 14 days after adjournment, then weekly; a backdated-bill check daily over the last 14 days. The [bill cadence decision](../architecture/bill-refresh-cadence-decisions.md) owns the intervals |
| Target | 15 minutes in a release window |
| Visible today | alethical.com shows 4,012 regular-session and 43 special-session bills. Signed-in alethical.ai shows the 10,518 count |
| Gap | 6,463 bills hidden on alethical.com for lack of a current summary (gap 1 above). The full inventory has no completed pass in the record kept since October 25; in the 7 days to 22:52 UTC on December 15 it had 251 tries on the regular session: 228 continuing, 22 failed, 1 interrupted |
| Stops for a person | None |
| Year change | See [the switch to a new Legislature](#switch-to-a-new-legislature) |
| Check | `bills-discovery-<session>`, `bills-<session>`, `bills-backdated-discovery-<session>` |

### Bill actions

| | |
| --- | --- |
| What we hold | 31,132 actions, the newest dated May 17, 2026 |
| Official source | The Revisor's bill status pages |
| How often we check | Inside each bill discovery pass above |
| Target | 15 minutes in a release window, measured from first sighting; an action carries a date and no time, so the measured delay is a lower bound |
| Visible today | Each bill page's history, on both sites |
| Year change | Follows the bill's session |
| Check | Same as Bills |

### Roll-call votes

| | |
| --- | --- |
| What we hold | 613 roll calls and 59,723 member votes, the newest dated May 17, 2026 |
| Official source | [Minnesota House votes](https://www.house.mn.gov/votes/) and the [Senate journals](https://www.senate.mn/journals/) |
| How often we check | Bill-action discovery follows pending votes on changed bills; the dedicated vote check runs every hour, finding missing rolls and rereading saved ones for corrections |
| Target | 15 minutes in a release window. Coverage of this target for votes is not yet proven |
| Visible today | Votes tab on each bill and each legislator's votes, on both sites |
| Gap | The last missing-vote pass saw 19 actions, all mirrored from the other chamber, created no roll calls and found none without a source match. It rejected 20 proposed corrections and left 80 unchanged ([issue 2723](https://github.com/alethical-org/alethical/issues/2723)) |
| Stops for a person | The vote check stops for review while a mismatch is open: a person decides each correction. Its last pass created 0 roll calls and updated 0 |
| Year change | The vote reader uses the House’s listed session key and the Senate’s journals for the 95th Legislature. A new roll call needs a matching action, date, tally and complete set of member names. An unresolved roll call stays open for retry. The count of ambiguous or missing names counts affected actions, once each |
| Check | `votes` |

### Legislators, committees and the roster

| | |
| --- | --- |
| What we hold | 200 legislators with a current service period (206 legislators on record), 46 committees, 610 current committee seats |
| Official source | The [House roster PDF](https://www.house.mn.gov/hinfo/leginfo/memroster.pdf) and each chamber's member pages on [leg.mn.gov](https://www.leg.mn.gov/) |
| How often we check | The roster file every 15 minutes; a full refresh every 4 hours |
| Target | 4 hours |
| Visible today | Legislator profiles, committee pages and legislator lookup, on both sites |
| Year change | Terms end January 4, 2027, and the site switches to the 95th Legislature once an official source lists its members ([described above](#switch-to-a-new-legislature)). The roster spec's [take-office date section](../architecture/legislator-roster-canonical-membership-spec.md#take-office-date-and-the-sources-that-carry-a-new-legislature) owns which source lists them first |
| Check | `roster-discovery`, `roster` |

### Legislative sessions

| | |
| --- | --- |
| What we hold | Session codes mapped to the sessions we know |
| Official source | The [Revisor's bill search](https://www.revisor.mn.gov/bills/status_search.php) |
| How often we check | Daily |
| Stops for a person | A session code nobody has mapped. None is open today |
| Year change | The 95th Legislature (code `0952027`) needs its sitting dates reviewed before bills for it load |
| Check | `sessions` |

### Campaign payments

Contributions, general expenditures and independent expenditures, each its own file.

| | |
| --- | --- |
| What we hold | Contributions: 654,612 rows, receipt dates through October 19, 2026. Expenditures: 403,032 rows through October 19, 2026. Independent expenditures: 45,971 rows through November 2, 2026. All span 2015–2026. A row is a record, not a distinct donation |
| Official source | [Campaign Finance Board](https://cfb.mn.gov/) data downloads |
| Filed and posted | See [the report schedule](#report-schedule-at-a-glance) |
| How often we check | The Board's 6 lists every 15 minutes; collection when a list changes, otherwise daily. Each file replaces its own slot. The current release was published December 15 at 19:45 UTC |
| Target | 1 day |
| Visible today | Committee and legislator money pages on alethical.com; money research on alethical.ai |
| Gap | The daily collection failed on all 22 tries in the 7 days to 22:52 UTC on December 15. The list check read 3 of its 6 lists on its last try and failed on all 510 tries; its last success was November 16, 2026 at 16:22 UTC. The release above is the last one that published |
| Stops for a person | Money files stop when a quality check fails; the maintainer decides whether to accept a file |
| Year change | Collection reads every year from 2022 through the current year, so January 1, 2027 adds 2027 automatically |
| Check | `campaign-discovery`, `campaign-money`, `campaign-rechecks` |

### Official campaign totals

| | |
| --- | --- |
| What we hold | The Board's reported totals for 1,594 filers across 5,569 filings, years 2022–2026, copied December 8, 2026 |
| Official source | The Board's committee reports ([cfb.mn.gov](https://cfb.mn.gov/)) |
| How often we check | An hourly check asks the Board about filers whose newest report is past their published totals, and requests totals when the Board is ahead, at most every 6 hours |
| Target | The morning after posting, shown only once validated; on a release day, by 8:15 a.m. Central a probe (planned, not live) records whether at least 1 year-end report is released, and by 10:00 a.m. Central the full totals are verified. An automatic 8 a.m. trigger the day after each due date is planned, not merged |
| Visible today | Totals beside each committee's payments, on both sites |
| Gap | Held since December 8 (gap 2 above). Held totals are not replaced by newer ones until a person accepts them |
| Stops for a person | Yes: a quarantined copy never publishes on its own |
| Year change | Covers 2022 through the current year automatically |
| Check | `campaign-money` (totals stage), `campaign-completion` |

### Newly posted campaign reports

| | |
| --- | --- |
| What we hold | The Board's list of filed reports |
| Official source | The Board's report lists |
| How often we check | Hourly, and every 5 minutes only while a checkable file is owed |
| Target | 15 minutes in a release window, which opens at 8 a.m. Central the day after a report is due |
| Visible today | A report's official link on the committee's money page |
| Gap | 838 filer-years lag their newest filing, across 163 committees, the oldest ending December 31, 2025 |
| Year change | See [the report schedule](#report-schedule-at-a-glance) |
| Check | `campaign-completion`, `campaign-rechecks` |

### Filing dates

Each report's due date and posting date, read from the report itself.

| | |
| --- | --- |
| What we hold | No dates stored yet. The check asked for 956 documents, 948 came back and none had a readable date |
| Official source | The Board's report documents |
| How often we check | Recent reports hourly; all reports daily |
| Stops for a person | Yes. A report with no readable date needs a person |
| Year change | The daily check starts at 2022. The hourly check covers last year and this year, so on January 1 it moves to the new year by itself |
| Check | `filing-dates`, `filing-dates-recent` |

**Report deadlines.** The Board's
[2027 general disclosure calendar](https://cfb.mn.gov/pdf/calendars/2027_general_disclosure_calendar.pdf)
sets the next year-end deadlines. The 2026 year-end report is due February 1, 2027, so it
becomes public at 8 a.m. Central on February 2, 2027. The 2027 year-end report, covering
January 1 through December 31, 2027, is due January 31, 2028, so it becomes public at
8 a.m. Central on February 1, 2028.

### Large contribution notices

The Board's label is "large contribution notice"; the notice is commonly called a 24-hour
notice. The deadline is the statute's: the filer reports it by the end of the next
business day after receiving the contribution, and the Board posts it by the end of the
next business day after receiving the notice
([section 10A.20, subdivision 5](https://www.revisor.mn.gov/statutes/cite/10A.20#stat.10A.20.5)).
The notice requirement runs from the day after the last day covered by the last
pre-election report through the day before the election; for 2026 that is July 21–August
10 for the primary and October 20–November 2 for the general election.

| | |
| --- | --- |
| What we hold | 804 notices, filing year 2026 only, the newest received December 9, 2026 |
| Official source | The Board's notice download |
| How often we check | Every 15 minutes in July, August, October and November; hourly otherwise; a weekly reread for corrections |
| Target | 15 minutes in a release window; 1 hour otherwise. The download carries no posting time, so a measured delay is a lower bound |
| Visible today | The notice card on committee pages, drawn only inside a defined window |
| Year change | Only 2026 has windows defined in the product. A year with no defined window draws no card, so 2027 needs its windows added |
| Check | `notices`, `notice-amendments` |

### Disclosure statements

| | |
| --- | --- |
| What we hold | 1,483 statements, years 2012–2026, the newest listed December 11, 2026 |
| Official source | The Board's statement catalogues |
| How often we check | Weekly |
| Stops for a person | A statement PDF the Board lists but does not serve goes to a person. The last read found 1 new statement and 7 such PDFs |
| Year change | No yearly setting |
| Check | `statement-amendments` |

### Refunds

| | |
| --- | --- |
| What we hold | 24 yearly summaries across 12 years in 2013–2025 (2016 has none), 6,619 rows |
| Official source | The Board's refund summaries |
| How often we check | Monthly |
| Year change | Annual; the check adds the year the Board publishes |
| Check | `refunds` |

### Lobbying

| | |
| --- | --- |
| What we hold | The current published release, copied December 15 at 21:31 UTC: 1,694 distinct lobbyist registration numbers, 5,442 lobbyist–client links, 17,842 spending rows for report years 2014–2025 across 3,184 distinct organizations |
| Official source | [Campaign Finance Board lobbying downloads](https://cfb.mn.gov/reports-and-data/self-help/data-downloads/lobbying/) |
| How often we check | The download links every 15 minutes; the full paired publication every hour |
| Target | 1 hour. The downloads carry no posting time, so a measured delay is a lower bound |
| Visible today | Lobbying pages on alethical.com; lobbying research on alethical.ai |
| Year change | Report years follow the Board's files |
| Check | `lobbying-discovery`, `lobbying` |

**Lobbying report deadlines.** A lobbyist files a report by January 15 and by June 15
([section 10A.04, subdivision 2](https://www.revisor.mn.gov/statutes/cite/10A.04)). A
principal files an annual report of the preceding calendar year's lobbying spending by
March 15, rounded to the nearest $5,000 (subdivision 6). An entity or lobbyist whose
activities another lobbyist reports owes that lobbyist its information 5 days before the
filing date (subdivision 3). The Board may charge $25 per day,
to $1,000, for a late report (subdivision 5). The spending rows above come from the
principal reports. Lobbyist reports are not loaded (see [Not loaded](#not-loaded)).

**Donor evidence** (which donors gave to which recipients, from official reports) is
prepared daily and is private. It always stops for review, and its approved flag is false,
so nothing is shown. It covers 2022–2025: 828 collected, 46 unavailable. Check:
`donor-proof-preparation`.

### Candidates

| | |
| --- | --- |
| What we hold | 459 candidate records for the November 3, 2026 general election; 6 for 2024 |
| Official sources | [My Ballot](https://myballotmn.sos.mn.gov/), [Elections Calendar](https://www.sos.mn.gov/election-administration-campaigns/elections-calendar/) and [Special Elections](https://www.sos.mn.gov/election-administration-campaigns/elections-calendar/special-elections/) |
| How often we check | Hourly |
| Stops for a person | The hourly check flags a Minnesota House or Senate contest: an announced special election as soon as it is listed, an even-year primary or general date within 60 days. Local and federal dates are recorded, never flagged. Changed dates for the approved election also need review. It checks the ballot lookup without using a voter address |
| Year change | New dates are read automatically. A new ballot needs a verified election ID before candidates load |
| Check | `candidates` |

### Election returns

| | |
| --- | --- |
| What we hold | 5,023 races from the November 3, 2026 general election |
| Official source | [Secretary of State election results](https://electionresults.sos.mn.gov/) |
| How often we check | Daily, only during a count. The 2026 general's window closes after December 31, 2026, and the check removes itself |
| Visible today | Results on alethical.ai and the November candidate lookup on alethical.com |
| Stops for a person | Anything that changes races or candidacies fails without publishing. No winner is certified automatically |
| Year change | Each election has its own window |
| Check | `election-results`; the last check on December 15 found the results unchanged |

### District maps

| | |
| --- | --- |
| What we hold | The reviewed House (134 districts) and Senate (67 districts) boundary copies |
| Official source | The [Legislative Coordinating Commission GIS downloads](https://gis.lcc.mn.gov/html/download.html) |
| How often we check | Hourly for new releases; a full comparison daily |
| Stops for a person | Always. A replacement map is not published until a person reviews it; the last finding reads published: false |
| Gap | Both current downloads differ from the reviewed copy (gap 3 above) |
| Check | `maps-discovery`, `maps` |

### ZIP references

| | |
| --- | --- |
| What we hold | The ZIP-to-district reference, dated June 30, 2026 |
| Official source | [HUD's ZIP crosswalk](https://www.huduser.gov/portal/datasets/usps_crosswalk.html) |
| How often we check | Daily |
| Stops for a person | Always: HUD requires a sign-in, so a person fetches each quarter's file |
| Check | `zip` |

### FCC advertising files

The FCC collection has 2 parts, and only the first runs on its own.

| | |
| --- | --- |
| **Minnesota 3 stations (automatic)** | KSTP-TV, KARE and KMSP-TV political files from the [FCC public files](https://publicfiles.fcc.gov/): KARE 1,587 files (2022–2026), KMSP-TV 1,540 (2024–2026), KSTP-TV 2,544 (2022–2026). Checked hourly. The last check listed 5,169 files; 9 are listed by the FCC but not served. 4 files came due for reading. Alethical.AI only |
| **Nationwide (loaded by hand)** | A snapshot taken November 16, 2026: 10,797 original files, 2,704,694 index rows, 24 states. It is loaded by hand and not on the updater; [the national archive guide](national-fcc-archive.md) owns it. Alethical.AI only |
| Stops for a person | The 3-station check stops for review while files are missing or unreadable. Extracted amounts never publish on their own |
| Check | `fcc` |

## Not loaded

- **Lobbyist reports** (the January 15 and June 15 reports above). Alethical does not load
  them. Loading them is a proposal, not built.
- **Federal Election Commission filings.** The updater does not import them. The
  [approved money scope](../product-onboarding/product-scope.md) limits record pages to
  Minnesota Campaign Finance Board filings. Adding federal campaigns is a separate scope
  decision.
- **More FCC stations, automatic publication of extracted amounts, 2015–2021 campaign
  totals, automatic identity or donor-proof approvals, recurring paid summaries and real
  user notifications** are separate approvals.

## Year-change checks

| Record | What to check |
| --- | --- |
| Terms and roster | January 4, 2027: an official source lists the new members, and the site switches to the 95th Legislature |
| Bills | January 12, 2027: the session convenes, the 95th Legislature's sitting dates are in the legislative calendar and its checks register; the bill list reads empty with a link to 2025–2026 until the first filing |
| Votes | The House session key for 2027 is added to the vote reader |
| Sessions | The new session code is reviewed |
| Campaign payments and totals | The year list extends to 2027 on its own; confirm 2027 rows appear |
| Filing dates | The hourly check moves to the new year on its own |
| Large contribution notices | 2027 has no windows defined in the product until they are added |
| Candidates | The calendars follow new elections automatically. Verify the next ballot before switching the lookup |
| Election returns | The 2026 window has closed |
| Donor evidence | Reads the last completed year on its own |

## Who responds

When a check fails or goes overdue, a single health issue,
[issue 2718](https://github.com/alethical-org/alethical/issues/2718), names the record, the
reason and the years or committees affected. The maintainer (GitHub account `euglopi`) is
mentioned for each new problem, and that same problem is mentioned again no sooner than
24 hours later. A failure of the updater's own steps is listed but never mentioned on
its own. Saved-page clearing is a check like any other, so its failures, including the one
in the live status above, are listed in the same issue and answered the same way.
[Error monitoring](error-monitoring.md) owns alerting for the rest of the system.

## Timing test

To prove a target was met, read `source_refresh_attempt` for the record's check: `started_at`
and `finished_at` bound each check and `status` says how it ended. A target is met when an
item first appeared at the source, a check that began after it finished with `succeeded`
within the target, and the same record is timed on each site where it applies
(alethical.com and alethical.ai) and in site search, with a timestamp for each surface.
One public page alone is insufficient: a record visible on 1 surface says nothing about
the others. A check that is `continuing`
did part of its work. A check that stopped for review may or may not have published; read
its `finding`. For a record with no posting time, the delay is measured from the first
successful check that saw the item and is a lower bound: the posting time lies between the
last check that did not see it and that first check. `source_refresh_state` holds each
check's `last_checked_at`, `last_succeeded_at`, `next_due_at` and `finding`, and a
`dispatch:*` row per check with `last_dispatched_at`. Cite the day you read the table,
because every figure on this page is a reading, not a promise.

## Where to go next

- [Production ingestion refresh](production-ingestion-refresh.md): recover a stalled or
  damaged refresh.
- [Source refresh dispatch](source-refresh-dispatch.md): turn families on and off.
- [Sitewide record refresh](../implementation/sitewide-record-refresh.md): each job's
  cadence and the clearing rules.
- [Filing calendar guide](../product-onboarding/campaign-finance-filing-calendar-guide.md):
  report deadlines by office, thresholds and exceptions.
- [Lobbying guide](../product-onboarding/lobbying-guide.md): lobbying pages and data.
- [Full-stack ingestion onboarding guide](../product-onboarding/data-ingestion-onboarding.md):
  run ingestion by hand.
