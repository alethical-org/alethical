# Data ingestion guide

<!-- describes: alethical/pipeline/record_refresh.py, alethical/pipeline/legislative_refresh.py, alethical/pipeline/legislative_calendar.py, alethical/pipeline/sessions.py, alethical/pipeline/campaign_finance_notices.py, alethical/pipeline/election_results_refresh.py, scripts/report_source_refresh_health.py, scripts/refresh_fcc_records.py, scripts/discover_legislative_records.py, scripts/discover_campaign_records.py, .github/workflows/source-record-refresh.yml -->

**Both sites use the same cloud collector.** Turning off a personal computer does
not stop it. Public records arrive on different schedules. Start with the
[filing calendar](#report-schedule-at-a-glance), then find the [record](#records)
to see where it comes from, how often we check, where readers see it and what
can hold it back. Times for Minnesota filings are Central.

**Is it working now?** Check [open feed problems](https://github.com/alethical-org/alethical/issues/2718)
and [the collector heartbeat](https://api.alethical.com/record-updates/health).
A healthy heartbeat means there is no detected system-wide interruption.
Individual sources can still be late. The [snapshot](#live-status) below is dated.
The [timing test](#timing-test) checks delivery to both sites.

How to run ingestion by hand is a different subject, owned by the
[full-stack ingestion onboarding guide](../product-onboarding/data-ingestion-onboarding.md).
Recovery steps for a stalled or damaged refresh are in
[production ingestion refresh](production-ingestion-refresh.md). [What runs, when, and
what it costs](jobs-and-scripts.md) owns the job inventory, and [the build
plan](../implementation/sitewide-record-refresh.md#source-cadence-lanes-and-clearing) owns
each job's cadence.

## How updates run

- **One shared updater.** The server checks for due work every minute.
  A GitHub worker checks the deadline, access and exclusive right to collect
  before starting. GitHub's hourly backup only started twice on December 14,
  out of 24 expected starts. Both paths need an available worker.
  See [independent wakeups](source-refresh-dispatch.md).

- **7 record families are on.** Campaign money, large contribution notices, legislative,
  lobbying, supporting sources, FCC, and election returns. The family list is held in
  GitHub (`SOURCE_REFRESH_FAMILIES`) and Railway (`ALETHICAL_SOURCE_REFRESH_FAMILIES`),
  kept paired by [the activation procedure](source-refresh-dispatch.md#staged-family-activation).
- **New records and corrections.** Fast checks look for new items. A slower
  pass rereads older records. Checks sharing a source take turns. Priority
  rises with the time a job has waited.
- **Read the outcome.** A request can be queued or skipped without a check.
  A continuing run saved progress and has more work due. A failed, deferred,
  interrupted or review result needs the finding for that step. Earlier
  steps may have published records even if a later step failed.

- **Missed starts and stalled checks are separate.** The server looks every
  minute. After 4 minutes of grace it flags work that never started or
  ran past its time limit. It also tracks how old the last check is.
- **Accepted changes reach readers** by clearing Cloudflare's saved API answers and the
  website's saved pages. A failed clear stays owed and is retried.

## Current state

### Live status

This 7-day snapshot ends December 16, 2026 04:46 UTC. Start and last success are UTC month-day and time, even for checks before the week.
“None” means no run marked successful in the retained history. The
[feed issue](https://github.com/alethical-org/alethical/issues/2718) also counts
a finished check that needs review as a complete check. It can still save data.
A continuing job made partial progress. A review result keeps an unresolved item open.
The counts include every attempt, including those still running at the cutoff.

| Check | Record | Last result | Start | Last success | Tries | Done | Continuing | Review | Failed | Interrupted | Deferred | Running |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `bills-discovery-0942026` | Bills | succeeded | 12-16 04:33 | 12-16 04:33 | 523 | 523 | 0 | 0 | 0 | 0 | 0 | 0 |
| `bills-backdated-discovery-0942026` | Bills | succeeded | 12-15 21:23 | 12-15 21:23 | 7 | 7 | 0 | 0 | 0 | 0 | 0 | 0 |
| `bills-0942026` | Bills | succeeded | 12-16 03:05 | 12-16 03:06 | 261 | 1 | 237 | 0 | 22 | 1 | 0 | 0 |
| `bills-1942025` | Bills | succeeded | 12-16 02:27 | 12-16 02:27 | 30 | 1 | 3 | 0 | 26 | 0 | 0 | 0 |
| `votes` | Roll-call votes | succeeded | 12-16 03:49 | 12-16 03:51 | 159 | 4 | 0 | 155 | 0 | 0 | 0 | 0 |
| `roster-discovery` | Roster | succeeded | 12-16 04:45 | 12-16 04:45 | 596 | 584 | 0 | 0 | 12 | 0 | 0 | 0 |
| `roster` | Roster | failed | 12-16 04:01 | 12-16 00:15 | 47 | 40 | 0 | 0 | 7 | 0 | 0 | 0 |
| `sessions` | Sessions | succeeded | 12-16 04:30 | 12-16 04:31 | 7 | 7 | 0 | 0 | 0 | 0 | 0 | 0 |
| `campaign-discovery` | Report lists | failed | 12-16 04:38 | 11-16 16:22 | 507 | 0 | 0 | 0 | 507 | 0 | 0 | 0 |
| `campaign-money` | Payments, totals | failed | 12-16 02:22 | None | 24 | 0 | 0 | 0 | 24 | 0 | 0 | 0 |
| `campaign-rechecks` | Payments, totals | continuing | 12-16 04:45 | 12-12 19:19 | 3154 | 1 | 3153 | 0 | 0 | 0 | 0 | 0 |
| `campaign-completion` | Totals | succeeded | 12-16 03:52 | 12-16 03:53 | 161 | 160 | 0 | 0 | 1 | 0 | 0 | 0 |
| `filing-dates` | Filing dates | continuing | 12-16 04:45 | None | 259 | 0 | 253 | 6 | 0 | 0 | 0 | 0 |
| `filing-dates-recent` | Filing dates | review required | 12-16 04:29 | None | 576 | 0 | 435 | 141 | 0 | 0 | 0 | 0 |
| `notices` | Large contribution notices | succeeded | 12-16 04:36 | 12-16 04:42 | 166 | 161 | 0 | 0 | 3 | 0 | 2 | 0 |
| `notice-amendments` | Large contribution notices | succeeded | 12-13 03:19 | 12-13 03:38 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `statement-amendments` | Disclosure statements | review required | 12-11 12:53 | None | 6 | 0 | 0 | 1 | 1 | 0 | 4 | 0 |
| `refunds` | Refunds | succeeded | 11-24 03:21 | 11-24 03:21 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `lobbying-discovery` | Lobbying | succeeded | 12-16 04:39 | 12-16 04:39 | 588 | 586 | 0 | 0 | 2 | 0 | 0 | 0 |
| `lobbying` | Lobbying | succeeded | 12-16 03:56 | 12-16 03:56 | 162 | 162 | 0 | 0 | 0 | 0 | 0 | 0 |
| `donor-proof-preparation` | Donor evidence | review required | 12-15 06:14 | None | 7 | 0 | 0 | 7 | 0 | 0 | 0 | 0 |
| `candidates` | Candidates | failed | 12-16 04:44 | None | 165 | 0 | 0 | 157 | 8 | 0 | 0 | 0 |
| `election-results` | Election returns | succeeded | 12-15 15:51 | 12-15 15:51 | 7 | 7 | 0 | 0 | 0 | 0 | 0 | 0 |
| `maps-discovery` | District maps | succeeded | 12-16 03:50 | 12-16 03:51 | 161 | 161 | 0 | 0 | 0 | 0 | 0 | 0 |
| `maps` | District maps | review required | 12-16 04:23 | None | 7 | 0 | 0 | 7 | 0 | 0 | 0 | 0 |
| `zip` | ZIP references | review required | 12-16 04:28 | 10-30 03:11 | 7 | 0 | 0 | 7 | 0 | 0 | 0 | 0 |
| `fcc` | FCC 3 stations | review required | 12-16 04:01 | None | 163 | 0 | 0 | 142 | 21 | 0 | 0 | 0 |
| `source-clearing` | Saved-page clearing | succeeded | 12-16 04:02 | 12-16 04:02 | 128 | 115 | 0 | 0 | 13 | 0 | 0 | 0 |
| **All** | | | | | **7879** | 2521 | 4081 | 623 | 647 | 1 | 6 | 0 |

Both bill inventories finished on December 16 UTC. The 46-bill special session
finished at 02:27 and the 10,472-bill regular session at 03:06 after the
[SF 2498](https://www.alethical.com/bills/94-2025-SF2498?tab=text) retry.
All [86 reviewed vote lists](https://github.com/alethical-org/alethical/issues/2723)
still matched the official records after the updates.

The [campaign run](https://github.com/alethical-org/alethical/actions/runs/49700576529)
published report totals at 04:20 UTC and all 3 payment files at 04:25 UTC.
The overall run failed. The Board’s 3 report lists, 16 party payer-years
and follow-up comparisons still needed attention. A separate
[notice check](https://github.com/alethical-org/alethical/actions/runs/49719453937)
finished at 04:42 UTC and confirmed 97 ballot exclusions. The
[Board’s list](https://cfb.mn.gov/reports-and-data/viewers/campaign-finance/large-contribution-notices/)
had 485 links. One appeared twice. Those 484 distinct notices plus 320
from earlier lists account for all 804 notices on file.

### What can still be missing

- **Bills.** A bill may be on file while its summary is missing. Check the
  [bill listing](#bills) separately from the completion of a full inventory.
- **Campaign money.** The Board's payment downloads, notices, report lists,
  [official totals](#official-campaign-totals) and [receipt dates](#filing-dates)
  can be current through different dates. Check the period for the exact filer.
  A receipt date is when the Board received a report, not when it appeared online.
- **Other gaps.** [Maps](#district-maps), [ZIP references](#zip-references)
  and [broadcast files](#fcc-advertising-files) have their own review and access
  limits. [What we do not load](#not-loaded) explains the scope.

### What interrupted updates on December 15, 2026

The production access change kept the cloud planner from reading its database
settings. Requests kept arriving, but no new checks started between 21:33 and
23:24 UTC. [The access repair](https://github.com/alethical-org/alethical/pull/3171)
restored the planner. The first 3 regular-session turns updated 176 bills.
The 23:24 and 00:39 UTC notice reads each saved a copy of the same 485-item list.
That proves repeated collection, not 485 new notices.

**How to spot a repeat.** The website server checks due work independently
every minute. It can flag a missed start even if the worker never opens its
database connection. At 00:32 UTC on December 16 the alarm reported delayed
starts during a GitHub backlog. The health endpoint returned 503 until work
resumed. The vote and notice checks started at 00:38 and 00:39 UTC.
At 01:24 UTC a second delay triggered the alarm. The 01:20 UTC bill request
started collecting at 01:30 UTC. The health check recovered by 01:31 UTC.
The team inbox received the first outage alert at 00:39 UTC, about 7 minutes
after the first alarm. Sentry groups alerts. A repeat can appear on the
same issue without a new email.

A separate [worker setup failure](https://github.com/alethical-org/alethical/actions/runs/49704501856/attempts/1)
on December 16 stopped a bill check before it could start. An unrelated
software provider rejected a request. The [worker fix](https://github.com/alethical-org/alethical/pull/3214)
uses the document tools already installed when they work. If a job needs a
missing tool, it only asks Ubuntu for signed packages. Jobs that need no
document tools skip this step.

A delayed start, an incomplete source and an old page require different fixes.
See [error monitoring](error-monitoring.md) and [the response steps](#who-responds).

## Targets: from official posting to readers

A target is the time from the official source posting an item to that item being visible
on alethical.com and alethical.ai. Both sites read the same published records through the
same API, so 1 target covers both. Coverage below comes from the code and operating guides unless a row
identifies a browser check. The "release window" for each record is the period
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

**Next year-end release.** The [Board calendar](https://cfb.mn.gov/pdf/calendars/2027_general_disclosure_calendar.pdf)
sets February 1, 2027 as the deadline for 2026 year-end reports. Checks begin
February 2 at 8 a.m. Central, the earliest public release time. These checks
are deployed. Their first production release day is still ahead.

- At 8 a.m. the updater requests a full collection even if the Board’s discovery lists
  are down or unchanged. A collection already running cannot erase this new request.
- When legislative candidates are due, the updater checks up to 4 committees per turn
  every 5 minutes for a filed report and a matching summary period. It flags missing
  source evidence at 8:15 a.m. and missing accepted totals at 10 a.m.
- One match proves availability for that report only. Reconcile every expected filer
  separately. Checks continue for up to 3 days. Daily collection continues afterward.
  The last accepted copy stays visible if a new one fails validation.

The 15-minute targets are goals. The official posting, collection, release and
reader times are separate.

**A first-sighting delay is a lower bound.** Where the source carries no posting time (the
Board's lobbying, notice and statement downloads, and bill actions and votes, which carry
a date but no time of day), the delay is measured from the first check that saw the item.
The true posting time lies between the last check that did not see the item and that first
check, so the measured delay is a lower bound on the posting-to-visible time. Each figure
measured this way says so.

Outside a release window, see the normal polling intervals below.
Election returns, FCC files, candidates, maps and ZIP references have no target; their
sections say how often they are checked.

### Delivery is separate from collection

A successful check can find no new records. A stored change still needs
to reach the reader. No feed has a verified time from official posting to
both sites and search. Check the exact record and revision on each.

The [delivery monitor](error-monitoring.md#when-public-records-stop-updating)
samples public answers for bill lists, bill search, committee filings and
large notices every 5 minutes after startup. It allows time for saved pages to catch up. Repeated differences trigger an alert.
It cannot see a signed-in research screen, verify every row or tell when the
official source first posted an item. See the [timing test](#timing-test).

## What each source posts, and when

Track the reporting period, due date, actual receipt, public posting and
first appearance on each site separately. A report can arrive early and
remain private until its release date. A notice can disclose money before
the next report. Never add the notice to that report's total.

### Report schedule at a glance

The [filing calendar guide](../product-onboarding/campaign-finance-filing-calendar-guide.md#the-rules-behind-the-calendars)
owns the money calendar, with the rules behind it. This table summarizes it. 8 a.m.
Central the day after a report's due date is the earliest time the report may be public
([section 10A.20, subdivision 1b](https://www.revisor.mn.gov/statutes/cite/10A.20#stat.10A.20.1b)).
See [the release checks](#targets-from-official-posting-to-readers) for how we verify availability.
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

### Fixed dates and ad hoc records, every feed

Every feed is pulled. No official source sends Alethical anything; the updater asks
each source on the timer in its record section below, and a new item is picked up by
the first check that runs after the source posts it. So the delay from official posting
to both sites is the source's own posting lag, plus up to 1 check interval, plus
validation and the page refresh (minutes). The targets table above gives the goal for
each record with a release window; the check intervals are the ceiling outside one.

Two kinds of source. **Fixed-date** records are tied to a day that law or an official
calendar sets every year, so the check can be aimed at it. **Ad hoc** records post
whenever the event happens, so only the check interval bounds the delay. Several
records stop for a person by design; those stops are listed in the last column and in
[what still waits on a person](#what-still-waits-on-a-person).

**Fixed dates, every year.** Dates are from the statute or calendar cited; a date on a
weekend moves to the next business day.

| Record | Fixed rule | Next dates | Our check | Longest wait after posting | Stops for a person |
| --- | --- | --- | --- | --- | --- |
| Campaign reports: lists, official totals, filing dates, payment rows | Due dates in the [report schedule](#report-schedule-at-a-glance); public no earlier than 8 a.m. Central the day after the due date ([10A.20 subd. 1b](https://www.revisor.mn.gov/statutes/cite/10A.20#stat.10A.20.1b)). A non-election year has the year-end report only for most filers | 2026 year-end due February 1, 2027, public February 2; 2027 year-end due January 31, 2028, public February 1 | Lists every 15 minutes; full collection requested at 8 a.m. on release day; totals validated before showing | Lists 15 minutes; totals the same morning once validated; payment rows 1 day | None for a validated copy. A copy that fails validation keeps the last accepted one visible |
| Lobbyist and principal reports | January 15 and June 15 (lobbyists), March 15 (principals), [10A.04](https://www.revisor.mn.gov/statutes/cite/10A.04) | Every year | Not loaded ([not loaded](#not-loaded)); the lobbying download links are checked every 15 minutes for registrations and client links | 1 hour for the download | None |
| Legislature terms and roster | Terms begin the first Monday in January of odd years ([Constitution article VII, section 7](https://www.revisor.mn.gov/constitution/#article_7)) | January 4, 2027; January 1, 2029 | Roster file every 15 minutes; full refresh every 4 hours | 4 hours, then the 95th switch once all 201 seats are on file | None; an incomplete roster keeps the 94th |
| Session opening | First Tuesday after the second Monday in January of odd years ([3.011](https://www.revisor.mn.gov/statutes/cite/3.011)); even-year openings are set by the Legislature | January 12, 2027 | Bill checks move to the in-session cadence on the opening day ([bill cadence](../architecture/bill-refresh-cadence-decisions.md)) | 15 minutes for new bills while sitting | The new session code is reviewed |
| State primary and general election | Primary: second Tuesday in August, even years; general: first Tuesday after the first Monday in November, even years ([204D.03](https://www.revisor.mn.gov/statutes/cite/204D.03)) | August 8 and November 7, 2028 | Candidates hourly; returns daily during a count | Returns 1 day; candidates 1 hour once the election is approved | A new ballot needs a verified election ID approved before its candidates load; no winner is certified automatically |
| Candidate filing period | 84 to 70 days before the state primary ([204B.09 subd. 1](https://www.revisor.mn.gov/statutes/cite/204B.09)) | May 16 to May 30, 2028 | Candidates hourly, through the Secretary of State's ballot lookup once the election is approved | 1 hour | The election approval above |
| Canvass | County boards meet 3 to 8 days after the general election; the State Canvassing Board on the 16th day ([204C.33](https://www.revisor.mn.gov/statutes/cite/204C.33)) | November 23, 2028 (state) | Returns daily during a count | 1 day | No winner is certified automatically |
| Large contribution notices | Only in the window between the last pre-election report's cut-off and the election; the Board posts by the end of the next business day after receipt ([10A.20 subd. 5](https://www.revisor.mn.gov/statutes/cite/10A.20)) | 2028 windows follow the 2028 report dates; none in 2027 unless a special election sets one | Every 15 minutes in July, August, October and November; hourly otherwise | 15 minutes in a window | None |

**Ad hoc.** The source posts when the event happens.

| Record | When the source posts | Our check | Longest wait after posting | Stops for a person |
| --- | --- | --- | --- | --- |
| Bills, bill actions | Any day the Legislature sits, and in special sessions; the Revisor posts actions after each floor or committee day | Every 5 minutes while sitting, in a special session and for 14 days after adjournment; every 15 minutes otherwise; full inventory every 4 hours while sitting, weekly out of session | 15 minutes while sitting; 15 minutes to 1 week for a backdated item out of session | None; a bill without a summary still lists |
| Roll-call votes | After each floor session, in the House vote pages and the Senate journals | Inside bill discovery for changed bills; a dedicated check every hour | 1 hour | The new term's House session key and Senate journal are confirmed before its votes are accepted |
| Roster changes between terms | Resignations, appointments, special-election winners, as the chambers update their pages | Roster file every 15 minutes; full refresh every 4 hours | 4 hours | None |
| Legislative special elections | The governor issues the writ within 5 days of a vacancy while in session and the election is held within 35 days of the writ; out of session the writ sets a date so the winner takes office at the next session ([204D.19](https://www.revisor.mn.gov/statutes/cite/204D.19)) | Hourly, from the Secretary of State's special-election calendar, or the Legislative Reference Library's list when the calendar answers a bot check | 1 hour to be flagged | Each announced House or Senate special election stops for review before its ballot is approved |
| Amended campaign reports and newly filed reports between deadlines | Whenever a filer amends or files; the Board's lists change | Lists every 15 minutes; collection when a list changes | 15 minutes to list; payment rows and totals on the next collection, within 1 day | None for a validated copy |
| Party purchases | With the party's regular reports | Daily rotation | 1 day | A report whose amounts, beneficiaries or vendors do not match its original stays out |
| Disclosure statements | When filed | Weekly | 1 week | None |
| Refund summaries | When the Board updates its yearly summaries | Monthly | 1 month | None |
| Lobbying registrations and client links | When lobbyists register or change clients | Download links every 15 minutes; full paired publication every hour | 1 hour | None |
| Donor evidence for lobbyists | Prepared from the last completed year's filings | Daily | 1 day to prepare | Publication needs approval |
| FCC political files, 3 Minnesota stations | When a station uploads an order, as the FCC rules require after a purchase | Hourly | 1 hour for a file; amounts never publish on their own | Missing or unreadable files stop the check for review |
| FCC political files, nationwide | Each completed day is requested after midnight Eastern | Daily inventory, then the search release; a second search release at 17:41 UTC | About 1 day for the index; the search release the same day | Expiring national access, failed loads and inconsistent totals raise alarms |
| District maps | After redistricting (next after the 2030 census) and on corrections | Hourly for new releases; full comparison daily | 1 hour to be flagged | A replacement map is never published without review |
| ZIP references | On HUD's own schedule | Daily review-deadline check | Flagged within 1 day | HUD's download needs a sign-in; a new workbook needs review |

### What still waits on a person

Each of these is a stop by design, so a wrong record never publishes itself. They are
the remaining dependencies on an Alethical admin:

- **A new election's ballot.** Candidates for an election load only after its official
  election ID is verified and approved. The November 3, 2026 approval has ended; the
  2028 primary and general each need one before their candidates appear.
- **Winners.** Election returns show counts; no winner is certified automatically.
- **Maps and ZIP references.** A changed district map or ZIP workbook is reviewed before
  it replaces the approved one.
- **Party purchases, donor evidence, extracted FCC amounts, identity matches.** Each
  publishes only after its own review.
- **Blocked calendars and unread Board lists.** The updater keeps the last confirmed
  reading and flags the block; a person checks the source when the flag persists.

## Switch to a new Legislature

All terms of office end on the first Monday in January, which in 2027 is January 4
([Minnesota Constitution article VII, section 7](https://www.revisor.mn.gov/constitution/#article_7)).
The Legislative Reference Library records each new term as beginning that same day
([term "1/4/2027 to 12/31/2028"](https://www.lrl.mn.gov/legdb/fulldetail?id=15659)).
Once the roster accounts for all 134 House and 67 Senate seats, the site
switches to the 95th Legislature: legislator and roster pages, and bill lists.
Committee seats for the 95th load once the House and Senate member pages list its members;
until then legislator pages read "No current committee assignments on record" and the
committee list is empty. An incomplete roster keeps the 94th in place. Which source carries the
new members first, and the order the other roster sources switch in, are owned by
[the roster spec's take-office date section](../architecture/legislator-roster-canonical-membership-spec.md#take-office-date-and-the-sources-that-carry-a-new-legislature).

- **The 2027 bill list reads as empty** until the first bills are filed, with a link to
  the 2025–2026 bills. The session convenes January 12, 2027, a different date from the
  start of terms. Bills collected before opening day can appear once their term is current.
- **A failed load reads differently from "no bills yet".** An empty list means we have
  no bills to show for that term; a failed load says the list could not be read.
- **Links to 2025–2026 bills and legislators keep working.**

The switch is installed. The 94th is still current. January 4 is the first
eligible day for the 95th, subject to the roster checks. The
[bill cadence decision](../architecture/bill-refresh-cadence-decisions.md) owns when its
checks start.

## Records

“Check” names the job in the live status table above, which
holds the last start and outcomes of each. Figures are from the production tables on
December 15, 2026 unless a row says otherwise.

### Bills

| | |
| --- | --- |
| What we hold | 94th Legislature records on file: 10,472 in the 2025–2026 regular session and 46 in the 2025 special session |
| Official source | [Minnesota Revisor of Statutes](https://www.revisor.mn.gov/) |
| How often we check | New and changed bills every 5 minutes while sitting, in a special session, or within 14 days after adjournment, otherwise every 15 minutes; a full inventory every 4 hours while sitting, every 2 hours in a special session, every 4 hours for 14 days after adjournment, then weekly; a backdated-bill check daily over the last 14 days. The [bill cadence decision](../architecture/bill-refresh-cadence-decisions.md) owns the intervals |
| Target | 15 minutes in a release window |
| Visible today | [Search bills](https://www.alethical.com/bills) and [signed-in research](https://alethical.ai/research/bills) both returned 10,518 bills. Search for [SF 5231](https://www.alethical.com/bills?q=SF5231) to see the official description, “Summary unavailable” and the Revisor link. A summary is optional for listing |
| Gap | The shared date on the public list is the oldest supported copy among all bills and the roster. The research workspace shows a more recent update. A new discovery does not prove every older copy has been refreshed |
| Stops for a person | A disputed official record needs review. Missing summaries do not hold up listing |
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
| What we hold | The December 16 UTC check counts 613 roll calls and 63,761 member votes. The latest vote is May 17, 2026 |
| Official source | [Minnesota House votes](https://www.house.mn.gov/votes/) and the [Senate journals](https://www.mnsenate.gov/journals/) |
| How often we check | Bill-action discovery follows pending votes on changed bills; the dedicated vote check runs every hour, finding missing rolls and rereading saved ones for corrections |
| Target | 15 minutes in a release window. Coverage of this target for votes is not yet proven |
| Visible today | [SF 4401 on .com](https://www.alethical.com/bills/94-2026-SF4401?tab=votes) and [the .ai roll call](https://alethical.ai/votes/d3dccf64-b4d2-45b1-8b8b-0e0c810311c9) showed 35–32 on concurrence, separate from 34–33 on repassage. The .com Votes tab omits rule-suspension motions |
| Gap | After [63 repairs](https://github.com/alethical-org/alethical/issues/2723#issuecomment-7757177360), all 613 tallies match their member counts. The source review covered the 20 flagged actions and their neighbors, 86 actions in all. A matching count alone cannot verify each name |
| Stops for a person | Keep an existing vote when an official list is incomplete, ambiguous or disagrees with it. Retry unread pages and review disputed records separately |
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
| Year change | The [January 4 switch](#switch-to-a-new-legislature) needs all 201 seats accounted for. Committee assignments can follow. |
| Check | `roster-discovery`, `roster` |

### Legislative sessions

| | |
| --- | --- |
| What we hold | Session codes mapped to the sessions we know |
| Official source | The [Revisor's bill search](https://www.revisor.mn.gov/bills/status_search.php) |
| How often we check | Daily |
| Stops for a person | A session code nobody has mapped. None is open today |
| Year change | The 95th Legislature is registered as `0952027`. Check early filings separately from the January 12 opening day. Review new special sessions against the official calendar |
| Check | `sessions` |

### Campaign payments

Contributions, general expenditures and independent expenditures each have
their own file. A payment can be visible before it has been compared with a
report. Each turn compares up to 20 committee-years within the same 120 seconds
and 10 Board requests. Stored reports need no new Board request. A full check can take
more than 2 days. A changed file, new totals or a change to how we read
reports can restart the affected checks. Only checks for the exact inputs
count. Unchanged downloads do not restart them. After a replacement, start
after the last committee and year checked, then wrap to the beginning.
Only the place in line carries over. Every check must pass again for the
new inputs before the file can be marked complete.

| | |
| --- | --- |
| What we hold | Contributions: 654,613 rows, receipt dates through October 19, 2026. Expenditures: 403,033 rows through October 19, 2026. Independent expenditures: 45,971 rows through November 2, 2026. All span 2015–2026. A row is a record, not a distinct donation |
| Official source | [Campaign Finance Board](https://cfb.mn.gov/) data downloads |
| Filed and posted | See [the report schedule](#report-schedule-at-a-glance) |
| How often we check | The Board's 6 lists every 15 minutes; collection when a list changes, otherwise daily. Each file replaces its own slot. The December 16 release at 04:25 UTC paired all 3 files with the accepted 04:06 UTC totals copy |
| Target | 1 day |
| Visible today | Committee and legislator money pages on alethical.com; money research on alethical.ai |
| Gap | The Board’s 3 report lists failed while the 3 registration lists were readable. The last complete 6-list check was November 16. Scheduled full downloads continue independently. Check each stage before treating a daily failure as an outage of every money feed |
| Stops for a person | Money files stop when a quality check fails; the maintainer decides whether to accept a file |
| Year change | Collection reads every year from 2022 through the current year, so January 1, 2027 adds 2027 automatically |
| Check | `campaign-discovery`, `campaign-money`, `campaign-rechecks` |

### Party purchases

The Board’s original report and Schedule B2B support this list. In the
December 15 review, 30 published editions matched their original documents
across 483 purchases and 190 contributions. This is a check of published
rows only. Reports with unmatched amounts, beneficiaries or vendors stay
out. The [December 16 UTC run](https://github.com/alethical-org/alethical/actions/runs/49700576529)
flagged 16 payer-years. A [subsequent check](https://github.com/alethical-org/alethical/pull/3227)
published 5 verified 2024 year-end reports with 17 purchases and 9 supporting
contributions. The December 16, 12:44 UTC count was 35 reports, 500 purchases
and 199 supporting contributions. Of the 11 remaining payer-years, 1 showed
only empty periods and 10 lacked a complete verified edition. These gaps did
not block the separate totals and payment releases. Never infer that an unmatched purchase was zero. See the
[collection limits](source-refresh-dispatch.md) for the daily rotation and
the steps for rechecking earlier editions.

### Official campaign totals

| | |
| --- | --- |
| What we hold | 5,667 filings with totals across 1,559 registration numbers for 2022–2026. The December 16 UTC download supplied 5,566 filings with 85,481 figures. Another 101 filings keep their original dates. The registration list includes filers with no figures |
| Official source | The Board's committee reports ([cfb.mn.gov](https://cfb.mn.gov/)) |
| How often we check | All supported years on list changes, scheduled releases and weekly. If a report list fails, the daily run checks all filer reports directly after 23 hours without a successful full check. A failed fallback also waits 23 hours before repeating. Changed lists, new deadlines and confirmed newer totals still trigger checks. Unread lists stay flagged. An hourly check asks the Board about filers whose newest report is past their published totals, and requests totals when the Board is ahead, at most every 6 hours |
| Target | Verify the posted period against a newly accepted copy. See [release checks](#targets-from-official-posting-to-readers) |
| Visible today | Totals beside each committee's payments, on both sites |
| Gap | [3 verified closures](https://github.com/alethical-org/alethical/issues/2667#issuecomment-7759119024) account for 3 of the 101 retained filings. The Board returned no current totals for those years. All 47 earlier amounts keep their original periods and copy dates. A missing or contradictory closure record blocks this exception |
| Stops for a person | An unexplained loss stays out of publication. The next verified release can replace the old one automatically |
| Year change | Covers 2022 through the current year automatically |
| Check | `campaign-money` (totals stage), `campaign-completion`, `campaign-release` |

### Newly posted campaign reports

| | |
| --- | --- |
| What we hold | The Board's report catalogues. The December 16 UTC check found 34 entries marked filed for 2026 year-end, up from 26. The rest of the year-end release still needs its own check |
| Official source | The Board's report lists |
| How often we check | The registration and report lists every 15 minutes. An hourly check compares individual filings to published totals. Pending file checks and page updates retry every 5 minutes. A separate [release check](#targets-from-official-posting-to-readers) samples legislative candidates every 5 minutes when due |
| Target | 15 minutes in a release window, which opens at 8 a.m. Central the day after a report is due |
| Visible today | [Carpenters Local 930 PAC on .com](https://www.alethical.com/money/committees/carpenters-local-930-pac-30600?tab=filings&year=2026) and [on .ai](https://alethical.ai/money/committees/30600?year=2026) both list its year-end filing. In research, the $375 of pre-general expenses stays with that period when year-end totals are unavailable |
| Gap | The December 16 UTC period comparison flagged 843 committee-years across 821 registrations for 2025 and 2026. It includes scheduled reports. Counting only entries marked filed leaves 751 committee-years to check. Neither count proves a missing report. Compare the exact period to the Board’s summary, taking account of receipt dates, closed accounts and special elections |
| Year change | See [the report schedule](#report-schedule-at-a-glance) |
| Check | `campaign-discovery`, `campaign-completion`, `campaign-rechecks`, `campaign-release` |

### Filing dates

The calendar gives the due date. The document can give a receipt date. Neither proves the posting time.

| | |
| --- | --- |
| What we hold | At 04:46 UTC on December 16, 2026, the copy had receipt dates for 13,870 of 14,829 filed reports from 2022–2026. Of the 959 missing dates, 704 are from 2022 and 48 from 2026. The check of 2025–2026 reports recovered 19 dates. Of the 92 still missing for those 2 years, 87 documents had no readable date and 5 were unavailable. Scheduled reports without a filing are excluded |
| Official source | The Board's report documents |
| How often we check | Recent reports hourly; all reports daily |
| Stops for a person | If the text has no date, a visually checked receipt stamp applies only to the same registration, year, period, election type, amendment, filer kind and exact file. The December 16 replay recovered 62 dates from 349 archived copies. A changed file, conflicting stamps or an unclear date stays unresolved |
| Year change | The daily check starts at 2022. The hourly check covers last year and this year, so on January 1 it moves to the new year by itself |
| Check | `filing-dates`, `filing-dates-recent` |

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
| Official source | The Board’s notice download |
| How often we check | Every 15 minutes in July, August, October and November; hourly otherwise; a weekly reread for corrections |
| Target | 15 minutes in a release window; 1 hour otherwise. The download carries no posting time, so a measured delay is a lower bound |
| Visible today | The committee page groups notices by the defined election periods. Notices are separate from reported totals |
| If ballot files fail | The Board’s list is saved first. A failed ballot check keeps the prior rules for which periods apply. Both completed 2026 election files must match the [reviewed pair](../implementation/sitewide-record-refresh.md#ballot-files-for-notice-windows) before those rules can change. A changed file needs review |
| Year change | The [2027 general calendar](https://cfb.mn.gov/pdf/calendars/2027_general_disclosure_calendar.pdf) lists no regular statewide notice periods. Check special or local calendars separately. If the feed supplies an unconfigured year, review the dates and ballot before showing a card |
| Check | `notices`, `notice-amendments` |

### Disclosure statements

| | |
| --- | --- |
| What we hold | 1,483 statements, years 2012–2026, the newest listed December 11, 2026 |
| Official source | The Board's statement catalogues |
| How often we check | Weekly |
| Stops for a person | A statement PDF the Board lists but does not serve goes to a person. The December 11 check found 1 new statement and 7 unavailable PDFs. We held earlier copies for 3 and had no copy for 4. An older copy cannot prove the current contents |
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

A calendar can return a challenge instead of election dates. Treat that
as a failed read. Keep the last confirmed election and check the official
special-election calendar when a seat opens. An unread page cannot prove
that no election was announced.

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
| Stops for a person | A replacement map requires review. The source checks never publish a map |
| Source difference | All 201 held districts match the LCC shapefiles. The Senate GeoJSON export cuts areas from districts 3 and 8. [Comparison and hashes](supporting-source-checks.md#initial-official-source-evidence-7-october-2026) |
| Check | `maps-discovery`, `maps` |

### ZIP references

| | |
| --- | --- |
| What we hold | The ZIP-to-state reference, dated June 30, 2026 |
| Official source | [HUD's ZIP crosswalk](https://www.huduser.gov/portal/datasets/usps_crosswalk.html) |
| How often we check | Daily review-deadline check |
| Stops for a person | HUD's downloads require sign-in and its API requires an account token. A complete new workbook needs review |
| Check | `zip` |

### FCC advertising files

Both collections run automatically. Station originals and editorial checks are restricted to editors. National search has its own schedule in Alethical.AI.

| | |
| --- | --- |
| **Minnesota 3 stations (automatic)** | KSTP-TV, KARE and KMSP-TV political files from the [FCC public files](https://publicfiles.fcc.gov/). The archive holds 5,671 files: KARE 1,587 (2022–2026), KMSP-TV 1,540 (2024–2026), KSTP-TV 2,544 (2022–2026). Of 5,169 files the FCC listed at the December 16, 2026 11:23 UTC check, 5,160 had retained copies and 9 could not be downloaded. Another 511 held files came from earlier listings. New checks run hourly. 5 files still have no link and 4 still return an FCC access refusal. A missing file is not evidence of zero spending. Alethical.AI only |
| **Nationwide (automatic)** | Each day after midnight Eastern we request completed days. PDF checks run separately. [National search](national-fcc-archive.md) updates after a successful scheduled inventory and has a separate 17:41 UTC run. GitHub can start late. A listing does not guarantee a readable PDF |
| Search coverage at December 16, 2026, 12:40 UTC | 19,710,789 filings through December 13. That includes 16,697,226 saved originals, 3,013,563 awaiting a conclusive check and 0 confirmed unavailable. The [inventory through December 14](https://github.com/alethical-org/alethical/actions/runs/49683700653) held 19,712,817 filings, 2,028 more than the published search. The November transfer was an earlier sample |
| Stops for a person | The 3-station check stops for review while files are missing or unreadable. Extracted amounts never publish on their own |
| Check | `fcc` covers the 3 stations. The API separately warns of expiring national access, failed loads or checks, stale dates and missing or inconsistent search totals |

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
| Terms and roster | From January 4, 2027, verify all 201 seats before the 95th becomes current |
| Bills | Check early filings before the January 12 opening, then confirm the active schedule and older bill links |
| Votes | Check the official House session key and Senate journal before accepting a new term’s votes |
| Sessions | The new session code is reviewed |
| Campaign payments and totals | The year list extends to 2027 on its own; confirm 2027 rows appear |
| Filing dates | The hourly check moves to the new year on its own |
| Large contribution notices | Use the [notice rules](#large-contribution-notices). Never copy the 2026 dates into a new election |
| Candidates | The calendars follow new elections automatically. Verify the next ballot before switching the lookup |
| Election returns | Confirm the 2026 results check retires after December 31 |
| Donor evidence | Reads the last completed year on its own |

## Who responds

The maintainer owns this guide and follows up on unread Board lists, blocked calendars and missing FCC files in the [feed issue](https://github.com/alethical-org/alethical/issues/2718). The person changing a feed updates its row,
calendar, source, trigger, retry rule and reader checks in the same change.
A second reviewer compares them with the actual job and returned records.
Refresh the dated evidence after repairs. Use the issue for ongoing incidents
so a dated table never becomes the only warning.

1. **Nothing starts.** Compare scheduled times with actual starts. Check the
   planner, credentials, queue and database access. Restore the missing access
   in its intended environment. Keep private settings out of logs and issues.
2. **A check runs but data is missing.** Compare official dates, IDs, totals
   and revisions. Preserve the previous verified copy. Retry the missing range
   and include corrections to earlier records. Never infer a zero from an error.
3. **A saved record is absent on a site.** Check the exact list, search, detail
   and source link as that reader. Clear stale responses. Recheck each site and
   record the first successful read before marking delivery complete.

When a check fails or goes overdue, a single health issue,
[issue 2718](https://github.com/alethical-org/alethical/issues/2718), names the record, the
reason and the years or committees affected. The maintainer (GitHub account `euglopi`) is
mentioned for each new problem, and that same problem is mentioned again no sooner than
24 hours later. A failure of the updater's own steps is listed but never mentioned on
its own. A failed refresh of saved pages stays due even if collection succeeded.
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
