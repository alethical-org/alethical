# Data ingestion guide

<!-- describes: alethical/pipeline/record_refresh.py, alethical/pipeline/legislative_refresh.py, alethical/pipeline/legislative_calendar.py, alethical/pipeline/sessions.py, alethical/pipeline/campaign_finance_notices.py, alethical/pipeline/election_results_refresh.py, scripts/report_source_refresh_health.py, scripts/refresh_fcc_records.py, scripts/discover_legislative_records.py, scripts/discover_campaign_records.py, .github/workflows/source-record-refresh.yml -->

**Both sites use the same cloud collector.** Turning off a personal computer does
not stop it. Public records arrive on different schedules. Start with the
[release schedule](#when-public-records-appear), then find the [record](#records)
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

## When public records appear

**We pull records automatically, including overnight.** We check each source on a
schedule. If a bill goes online at 10:01 and the next successful check is at 10:05,
it can be found then. Readers see it after import, checks and updates to search
and saved pages. A delayed check, blocked download or disputed match can take
longer. The last accepted copy stays available where possible.

**3 times matter.** The deadline tells a filer when to submit. The release time
tells us when a record may first be public. The next check is our chance to
find it. Only a [timed check on each site](#timing-test) proves when readers
could see it. All dates and hours below use Minnesota time unless marked otherwise.

### Recurring dates and release windows

| Record | What we know in advance | What Alethical does |
| --- | --- | --- |
| [Year-end campaign reports](#official-campaign-totals) | Normally due January 31, adjusted for nonbusiness days. [Board calendar](https://cfb.mn.gov/pdf/calendars/2027_general_disclosure_calendar.pdf) lists February 1, 2027 for 2026 and January 31, 2028 for 2027 | Request totals from 8 a.m. February 2, 2027 and February 1, 2028 respectively. See [release checks and alerts](#targets-from-official-posting-to-readers) |
| [General election reports](#report-schedule-at-a-glance) | Dates depend on the election and filer. The [2026 state party calendar](https://cfb.mn.gov/pdf/calendars/current_year_state_parties.pdf?t=1776729600) includes April 14, June 15, July 27, September 22 and October 26, plus year-end | Start checking for each release at 8 a.m. the next day. Verify the calendar each cycle. Some candidates owe fewer reports |
| [Conditional local election reports](https://cfrlite.cfb.mn.gov/pdf/publications/handbooks/IE_BQ_handbook.pdf#page=39) | In 2027, April 14, June 14, July 26, September 21 and October 25. For [qualifying filers](https://www.revisor.mn.gov/statutes/cite/10A.20#stat.10A.20.2a), start with the first report due after the period in which spending in any 1 qualifying category exceeded $200 | [Request totals](https://github.com/alethical-org/alethical/pull/3238) at 8 a.m. on April 15, June 15, July 27, September 22 and October 26. This does not assign a duty to any specific filer |
| [Lobbying](#lobbying) | [State law](https://www.revisor.mn.gov/statutes/cite/10A.04) sets January 15 and June 15 for lobbyist reports and March 15 for organizations’ annual spending. No verified posting hour | We check registration and spending files every 15 minutes and refresh the pair hourly. We do **not** import the 2 individual lobbyist reports |
| [ZIP references](#zip-references) | [HUD](https://www.huduser.gov/portal/datasets/usps_crosswalk.html) aims to release quarterly files by the end of January, April, July and October | Check the review deadline daily. A person must obtain and check the workbook |
| [Refunds](#refunds) | Yearly summaries. No verified posting date | Recheck every 30 days |

**The calendar also tells us when to watch for changes.** These dates do not
guarantee an online posting. Verify each cycle against the official calendar.

| Event | Recurring rule and next example | What changes |
| --- | --- | --- |
| [New Legislature](#switch-to-a-new-legislature) | Terms start on the first Monday in January of odd years. The [session opens](https://www.revisor.mn.gov/statutes/cite/3.011) on the Tuesday after the second Monday. In 2027, January 4 and January 12 | Check all 201 seats before switching. Scheduled bill collection for the new session starts January 12. Check earlier filings separately |
| [Candidate filing](https://www.revisor.mn.gov/statutes/cite/204B.09) | Most state general-election filings run 84 to 70 days before the primary. May 16–30, 2028 under current law | Check official filings separately from the ballot. An election date alone cannot identify the correct ballot |
| [State elections](https://www.revisor.mn.gov/statutes/cite/204D.03) | In even years the primary is the second Tuesday in August and the general is the Tuesday after the first Monday in November. August 8 and November 7, 2028 | Verify each ballot and count window. [Special elections](https://www.revisor.mn.gov/statutes/cite/204D.19) follow individual orders |
| [Official vote review](https://www.revisor.mn.gov/statutes/cite/204C.33) | Counties meet 3 to 8 days after the general election. The state meets on day 16 or the next business day if it is a state holiday. In 2028 day 16 falls on [Thanksgiving](https://www.revisor.mn.gov/statutes/cite/645.44). Check the official calendar for the actual meeting | Keep preliminary results separate from certification. Check corrections after the count |

For regular Board campaign reports, [8 a.m. the day after the due date](https://www.revisor.mn.gov/statutes/cite/10A.20#stat.10A.20.1b)
is the **earliest** public release. A late filing or delayed upload may appear
later. Special elections follow the [actual election dates and filer rules](#report-schedule-at-a-glance).
Never copy last year’s dates forward.

### Records posted as events happen

| Record | When we look | What readers can expect |
| --- | --- | --- |
| [Bills](#bills), [actions](#bill-actions) and [votes](#roll-call-votes) | Every 5 minutes during known sittings and for 14 days afterward. Regular sessions otherwise every 15 minutes. Changed bills trigger vote checks. The current regular session also has an hourly vote check | 15-minute goal during active periods. Votes may wait for the official roll or the hourly check. Bills can appear before summaries |
| [Members and committees](#legislators-committees-and-the-roster), [sessions](#legislative-sessions) | Roster every 15 minutes, full roster every 4 hours, sessions daily | Roster goal of 4 hours. [New terms](#switch-to-a-new-legislature) need a complete roster and checked session identifiers |
| [Large contribution notices](#large-contribution-notices) | Every 15 minutes all year. Recheck corrections weekly | [Filer and Board](https://www.revisor.mn.gov/statutes/cite/10A.20#stat.10A.20.5) each have a next-business-day deadline. The clock for our checks starts at public posting. A contribution can precede that by days |
| [Filings](#newly-posted-campaign-reports), [payments](#campaign-payments) and corrections | Check lists every 15 minutes, collect changes and run daily. Check [party purchases](#party-purchases) in daily groups. Check recent [receipt dates](#filing-dates) hourly and older ones daily | Aim for lists within 15 minutes in release windows and payments within a day. Purchases, totals and dates need separate proof. Blocked lists can slow discovery |
| [Disclosure statements](#disclosure-statements) and donor evidence | Statements weekly, donor evidence daily | Missing originals need review. Private donor evidence stays private |
| [Candidates](#candidates) and [election returns](#election-returns) | Election calendars hourly. Returns during an active count every 15 minutes from election day through 2 days after, hourly through the state canvass on day 16, then daily | Verify the ballot first. Results on Alethical.AI and candidate lookup on alethical.com. Results can change until certified. No election-night live count |
| [District maps](#district-maps) | Look for releases hourly, compare daily | A changed map needs review before replacement |
| [TV political files](#fcc-advertising-files) | Check 3 Minnesota stations hourly. National inventory covers completed Eastern days, then search updates separately | National search can take hours after the day closes. Alethical.AI members can search filings. Local originals are for editors. No TV file list on alethical.com. A listing does not establish ad spending |

These are planned intervals. For actual gaps see [measured checks](#measured-checks).
See [scope limits](#not-loaded) for records outside the current collection.

**When a person must check.** The collector can keep working while a disputed
item waits. Examples include a new session code, a new ballot, a replacement
map or ZIP workbook, and a purchase that fails to match its original. Unreadable
documents stay flagged. Extracted TV amounts and private donor evidence never
publish automatically.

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

This 7-day snapshot ends December 16, 2026 15:27 UTC. Start and last success are UTC month-day and time, even for checks before the week.
“None” means no run marked successful in the retained history. The
[feed issue](https://github.com/alethical-org/alethical/issues/2718) also counts
a finished check that needs review as a complete check. It can still save data.
A continuing job made partial progress. A review result keeps an unresolved item open.
The counts cover all attempts for the 28 checks below, including those still running.
[National TV search](#fcc-advertising-files) runs separately.

| Check | Record | Last result | Start | Last success | Tries | Done | Continuing | Review | Failed | Interrupted | Deferred | Running |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `bills-discovery-0942026` | Bills | succeeded | 12-16 15:15 | 12-16 15:15 | 523 | 523 | 0 | 0 | 0 | 0 | 0 | 0 |
| `bills-backdated-discovery-0942026` | Bills | succeeded | 12-15 21:23 | 12-15 21:23 | 7 | 7 | 0 | 0 | 0 | 0 | 0 | 0 |
| `bills-0942026` | Bills | succeeded | 12-16 03:05 | 12-16 03:06 | 257 | 1 | 235 | 0 | 20 | 1 | 0 | 0 |
| `bills-1942025` | Bills | succeeded | 12-16 02:27 | 12-16 02:27 | 29 | 1 | 3 | 0 | 25 | 0 | 0 | 0 |
| `votes` | Roll-call votes | succeeded | 12-16 15:21 | 12-16 15:23 | 160 | 15 | 0 | 145 | 0 | 0 | 0 | 0 |
| `roster-discovery` | Roster | succeeded | 12-16 15:15 | 12-16 15:15 | 595 | 586 | 0 | 0 | 9 | 0 | 0 | 0 |
| `roster` | Roster | succeeded | 12-16 12:52 | 12-16 13:10 | 47 | 40 | 0 | 0 | 7 | 0 | 0 | 0 |
| `sessions` | Sessions | succeeded | 12-16 04:30 | 12-16 04:31 | 7 | 7 | 0 | 0 | 0 | 0 | 0 | 0 |
| `campaign-discovery` | Report lists | failed | 12-16 15:20 | 11-16 16:22 | 510 | 0 | 0 | 0 | 510 | 0 | 0 | 0 |
| `campaign-money` | Payments, totals | failed | 12-16 13:49 | None | 24 | 0 | 0 | 0 | 24 | 0 | 0 | 0 |
| `campaign-rechecks` | Payments, totals | continuing | 12-16 15:26 | 12-12 19:19 | 3294 | 1 | 3292 | 0 | 1 | 0 | 0 | 0 |
| `campaign-completion` | Totals | succeeded | 12-16 15:08 | 12-16 15:09 | 162 | 161 | 0 | 0 | 1 | 0 | 0 | 0 |
| `filing-dates` | Filing dates | review required | 12-16 09:16 | None | 322 | 0 | 314 | 8 | 0 | 0 | 0 | 0 |
| `filing-dates-recent` | Filing dates | review required | 12-16 14:43 | None | 576 | 0 | 435 | 141 | 0 | 0 | 0 | 0 |
| `notices` | Large contribution notices | succeeded | 12-16 15:13 | 12-16 15:16 | 166 | 160 | 0 | 0 | 4 | 0 | 2 | 0 |
| `notice-amendments` | Large contribution notices | succeeded | 12-13 03:19 | 12-13 03:38 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `statement-amendments` | Disclosure statements | review required | 12-11 12:53 | None | 6 | 0 | 0 | 1 | 1 | 0 | 4 | 0 |
| `refunds` | Refunds | succeeded | 11-24 03:21 | 11-24 03:21 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `lobbying-discovery` | Lobbying | succeeded | 12-16 15:26 | 12-16 15:26 | 589 | 587 | 0 | 0 | 2 | 0 | 0 | 0 |
| `lobbying` | Lobbying | succeeded | 12-16 15:13 | 12-16 15:14 | 163 | 163 | 0 | 0 | 0 | 0 | 0 | 0 |
| `donor-proof-preparation` | Donor evidence | review required | 12-16 06:15 | None | 7 | 0 | 0 | 7 | 0 | 0 | 0 | 0 |
| `candidates` | Candidates | review required | 12-16 14:59 | None | 164 | 0 | 0 | 148 | 16 | 0 | 0 | 0 |
| `election-results` | Election returns | succeeded | 12-15 15:51 | 12-15 15:51 | 7 | 7 | 0 | 0 | 0 | 0 | 0 | 0 |
| `maps-discovery` | District maps | succeeded | 12-16 15:04 | 12-16 15:04 | 162 | 162 | 0 | 0 | 0 | 0 | 0 | 0 |
| `maps` | District maps | review required | 12-16 04:23 | None | 7 | 0 | 0 | 7 | 0 | 0 | 0 | 0 |
| `zip` | ZIP references | review required | 12-16 04:28 | 10-30 03:11 | 7 | 0 | 0 | 7 | 0 | 0 | 0 | 0 |
| `fcc` | FCC 3 stations | running | 12-16 14:56 | None | 163 | 0 | 0 | 140 | 22 | 0 | 0 | 1 |
| `source-clearing` | Saved-page clearing | succeeded | 12-16 12:55 | 12-16 12:55 | 126 | 113 | 0 | 0 | 13 | 0 | 0 | 0 |
| **All** | | | | | 8081 | 2535 | 4279 | 604 | 655 | 1 | 6 | 1 |

Both bill inventories finished on December 16 UTC. The 46-bill special session
finished at 02:27 and the 10,472-bill regular session at 03:06 after the
[SF 2498](https://www.alethical.com/bills/94-2025-SF2498?tab=text) retry.
All [86 reviewed vote lists](https://github.com/alethical-org/alethical/issues/2723)
still matched the official records after the updates.

The [campaign run](https://github.com/alethical-org/alethical/actions/runs/49700576529)
published report totals at 04:20 UTC and all 3 payment files at 04:25 UTC.
The overall run failed. The Board’s 3 report lists were unreadable.
We later verified and published [5 of 16 flagged reports, each for a distinct payer and year](#party-purchases).
[Payment comparisons](#campaign-payments) continue separately. A separate
[notice check](https://github.com/alethical-org/alethical/actions/runs/49719453937)
finished at 04:42 UTC and confirmed 97 ballot exclusions. The
[Board’s list](https://cfb.mn.gov/reports-and-data/viewers/campaign-finance/large-contribution-notices/)
had 485 links. One appeared twice. Those 484 distinct notices plus 320
from earlier lists account for all 804 notices on file.

### Measured checks

In the 24 hours ending December 16, 2026 at 14:54 UTC, production recorded these
gaps **between successful checks**. The longest gaps for bills, notices and
lobbying all crossed the [December 15 interruption](#what-interrupted-updates-on-december-15-2026).
These are not delays measured from a new posting to a reader.

| Check | Successful checks | Typical gap (median) | Longest gap |
| --- | ---: | ---: | ---: |
| Regular-session bill discovery outside session | 62 | 17 min | 129 min |
| Vote checks | 14 | 61 min | 77 min |
| Large contribution notices outside election windows | 22 | 62 min | 140 min |
| Lobbying publication checks | 22 | 62 min | 123 min |
| Full roster | 6 | 246 min | 289 min |

For each check, sort successful finishes inside the period, subtract each
previous finish, then round the median and maximum gaps to whole minutes.
This leaves out time before the first or after the last finish. If a source
never succeeds, use its outstanding finding in [live status](#live-status).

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
restored the planner. The first 3 regular-session checks updated 176 bills.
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
on alethical.com and alethical.ai. For records shared by both sites, the same target applies to each.
The sites can show different parts of a record. Coverage below comes from the code and operating guides unless a row
identifies a browser check. The "release window" for each record is the period
when the source posts new items and a person is likely waiting.

| Record | Release window | Target |
| --- | --- | --- |
| Bills, bill actions and roll-call votes | While the Legislature sits, in a special session, and for 14 days after adjournment | 15 minutes |
| Large contribution notices | The days between the cut-off of the last report before an election and the election (2026: July 21–August 10 and October 20–November 2), and the matching period before a special election | 15 minutes |
| Newly posted campaign reports (the filing lists) | From 8 a.m. Central the day after a report is due | 15 minutes |
| Legislator roster | None | 4 hours |
| Lobbying | None | 1 hour |
| Campaign payment rows | None | 1 day |
| Official campaign totals | Scheduled report releases | Monitor the 10 a.m. release-day target when legislative candidates are due. For later filings, aim for the morning after posting. Show only verified figures |

**Next year-end release.** The [Board calendar](https://cfb.mn.gov/pdf/calendars/2027_general_disclosure_calendar.pdf)
sets February 1, 2027 as the deadline for 2026 year-end reports. Checks begin
February 2 at 8 a.m. Central, the earliest public release time. These checks
are deployed. Their first production release day is still ahead.

- At 8 a.m. the updater requests a full collection even if the Board’s discovery lists
  are down or unchanged. A collection already running cannot erase this new request.
- When legislative candidates are due, the updater checks up to 4 committees per turn
  every 5 minutes until 10 a.m. for a filed report and a matching summary period.
  Unfinished checks then run hourly. The updater flags missing
  source evidence at 8:15 a.m. and missing accepted totals at 10 a.m.
- One match proves availability for that report only. Reconcile every expected filer
  separately. Checks continue for up to 3 days. Daily collection continues afterward.
  The last accepted copy stays visible if a new one fails validation.

A filing marked received can precede the release of its contents. A list entry alone never proves that the figures are public.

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
| Political committees, political funds and political party units in a non-general election year, once spending exceeds $200 in any 1 category. Count spending to influence local nominations or elections, independent expenditures for local candidates and spending on covered ballot questions separately | In addition to year-end: April, June, July (15 days before the local primary, whether or not a primary is held), 42 days and 10 days before the local general election | April 14, June 14, then the day counts shown; they begin with the first report due after the reporting period in which that threshold was crossed | [10A.20 subd. 2a](https://www.revisor.mn.gov/statutes/cite/10A.20#stat.10A.20.2a) |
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
| How often we check | For the newest regular session and each active mapped special session, check dated actions every 5 minutes through 14 days after adjournment and look back 14 days daily. Outside that window the newest regular session keeps 15-minute discovery and daily lookback. Full inventories run every 4 hours while sitting, every 2 hours in a special session, every 4 hours for 14 days afterward, then weekly. The [bill cadence decision](../architecture/bill-refresh-cadence-decisions.md) owns the intervals |
| Target | 15 minutes in a release window |
| Visible today | [Search bills](https://www.alethical.com/bills) and [signed-in research](https://alethical.ai/research/bills) both returned 10,518 bills. Search for [SF 5231](https://www.alethical.com/bills?q=SF5231) to see the official description, “Summary unavailable” and the Revisor link. A summary is optional for listing |
| Gap | A dated search can miss undated changes or old corrections until the next full check. Bills include House and Senate files, excluding standalone resolutions. The shared date on the public list is the oldest supported copy among all bills and the roster. The research workspace shows a more recent update. A new discovery does not prove every older copy has been refreshed |
| Stops for a person | A disputed official record needs review. Missing summaries do not hold up listing |
| Year change | See [the switch to a new Legislature](#switch-to-a-new-legislature) |
| Check | `bills-discovery-<session>`, `bills-<session>`, `bills-backdated-discovery-<session>` |

**Why special sessions have their own search.** A replay of June 9–10, 2025
found none of the special session’s bills in the regular search. The
[separate search](https://github.com/alethical-org/alethical/pull/3240) matched
all 19 House and 27 Senate bills to the full inventory. It keeps resolutions
out of bill counts. If the chambers describe the same bill differently, the
originating chamber supplies the description. Conflicting identities still
require review.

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
| How often we check | Bill-action discovery follows pending votes on changed bills; the dedicated vote check for the newest regular session runs every hour, finding missing rolls and rereading saved ones for corrections |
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
| How often we check | The Board's 6 lists every 15 minutes; collection when a list changes, otherwise daily. Each file replaces its own slot. The [December 16, 14:00 UTC release](https://github.com/alethical-org/alethical/actions/runs/49811805560) published all 3 files and cleared saved pages. It used the accepted totals collected through 07:43 UTC. The run still flagged 3 unreadable report lists and 11 unresolved party payer-years |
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
| How often we check | The registration and report lists every 15 minutes. An hourly check compares individual filings to published totals. Pending file checks and page updates retry every 5 minutes. A separate [release check](#targets-from-official-posting-to-readers) samples legislative candidates when due, every 5 minutes until 10 a.m. and hourly afterward if incomplete |
| Target | 15 minutes in a release window, which opens at 8 a.m. Central the day after a report is due |
| Visible today | [Carpenters Local 930 PAC on .com](https://www.alethical.com/money/committees/carpenters-local-930-pac-30600?tab=filings&year=2026) and [on .ai](https://alethical.ai/money/committees/30600?year=2026) both list its year-end filing. In research, the $375 of pre-general expenses stays with that period when year-end totals are unavailable |
| Gap | The December 16 UTC period comparison flagged 843 committee-years across 821 registrations for 2025 and 2026. It includes scheduled reports. Counting only entries marked filed leaves 751 committee-years to check. Neither count proves a missing report. Compare the exact period to the Board’s summary, taking account of receipt dates, closed accounts and special elections |
| Year change | See [the report schedule](#report-schedule-at-a-glance) |
| Check | `campaign-discovery`, `campaign-completion`, `campaign-rechecks`, `campaign-release` |

### Filing dates

The calendar gives the due date. The document can give a receipt date. Neither proves the posting time.
The reader retries missing dates only. At the December 16, 13:36 UTC check of
the 87 unresolved reports for 2025–2026, 77 PDFs had no readable text,
5 had no matching stamp and 5 were unavailable. Do not use a signature date
or download time to fill a gap.

| | |
| --- | --- |
| What we hold | At 13:05 UTC on December 16, 2026, the Board’s documents supplied receipt dates for 13,934 of 14,829 filed reports. The 895 unresolved dates include 669 from 2022, 46 from 2023, 93 from 2024, 43 from 2025 and 44 from 2026. Scheduled reports without a filing are excluded |
| Official source | The Board's report documents |
| How often we check | Recent reports hourly; all reports daily |
| Stops for a person | If the text has no date, a visually checked receipt stamp applies only to the same registration, year, period, election type, amendment, filer kind and exact file. The December 16 replay recovered 62 dates from 349 archived copies. A changed file, conflicting stamps or an unclear date stays unresolved |
| Year change | The daily check starts at 2022. The hourly check covers last year and this year, so on January 1 UTC it moves to the new year by itself |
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
| How often we check | Every 15 minutes all year, because a special election can open a notice period in any month. Reread weekly for corrections |
| Target | 15 minutes. The download carries no posting time, so a measured delay is a lower bound |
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
| How often we check | Every 30 days |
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
so nothing is shown. The December 16 check for 2022–2025 collected 829 records and found 45 unavailable. Check:
`donor-proof-preparation`.

### Candidates

If the Secretary of State blocks the special election calendar, the hourly
check reads the [Legislative Reference Library](https://www.lrl.mn.gov/history/spelect).
It looks for legislative announcements and rows dated today or later.
County, city and school elections remain unchecked on this path.
The [December 16 check](https://github.com/alethical-org/alethical/actions/runs/49813607811)
found no scheduled legislative special election in the Library.
The November ballot has ended. Keep its history and verify the next election
before changing the ballot lookup.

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
| How often we check | Only during a count: every 15 minutes from election day through 2 days after, hourly through the state canvass on day 16, then daily. The 2026 general's window closes after December 31, 2026, and the check removes itself |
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

Both collections run automatically. The Minnesota archive restricts original files and review tools to editors.
National search runs separately for Alethical.AI members.
If a replacement would lose coverage, the last verified search stays in use.
Neither collection publishes a TV file list on alethical.com.

| | |
| --- | --- |
| **Minnesota 3 stations (automatic)** | KSTP-TV, KARE and KMSP-TV political files from the [FCC public files](https://publicfiles.fcc.gov/). The archive holds 5,671 files: KARE 1,587 (2022–2026), KMSP-TV 1,540 (2024–2026), KSTP-TV 2,544 (2022–2026). Of 5,169 files the FCC listed at the [December 16, 2026 14:00 UTC check](https://github.com/alethical-org/alethical/actions/runs/49803511150), 5,160 had retained copies and 9 could not be downloaded. Another 511 held files came from earlier listings. New checks run hourly. 5 files still have no link and 4 still return an FCC access refusal. Retrying timed-out readings reduced the number of files with unreadable pages from 6 to 3. A missing file is not evidence of zero spending. Alethical.AI only |
| **Nationwide (automatic)** | Each day after midnight Eastern we request completed days. PDF checks run separately. [National search](national-fcc-archive.md) updates after a successful scheduled inventory and has a separate 17:41 UTC run. GitHub can start late. A listing does not guarantee a readable PDF |
| Search coverage at December 16, 2026, 14:49 UTC | [National search](https://github.com/alethical-org/alethical/actions/runs/49813201437) caught up with the [inventory through December 15](https://github.com/alethical-org/alethical/actions/runs/49800797930). The active copy holds 19,714,530 filings, including 16,931,434 saved originals, 2,783,096 awaiting a conclusive check and 0 confirmed unavailable. The previous search ended December 13 |
| Local interruptions | An [incomplete check at 14:39 UTC](https://github.com/alethical-org/alethical/actions/runs/49817263351) missed a KMSP-TV folder after an incomplete FCC redirect. All 12 file IDs matched retained records when the folder reopened. The [next cloud scan](https://github.com/alethical-org/alethical/actions/runs/49825690674) read all 625 folders and 5,169 listings by 15:15 UTC, including those 12. It started before the retry change. At 15:27 UTC, 5,160 files were unchanged and 9 remained unavailable. The scan still counts as incomplete. [Bounded retries](https://github.com/alethical-org/alethical/pull/3237) cover missing redirect destinations. An incomplete check cannot establish that files were removed |
| Stops for a person | The 3-station check stops for review while files are missing or unreadable. Extracted amounts never publish on their own |
| Check | `fcc` covers the 3 stations. The API separately warns of expiring national access, failed loads or checks, stale dates and missing or inconsistent search totals |

## Not loaded

- **Lobbyist reports** (the January 15 and June 15 reports above). Alethical does not load
  them. Loading them is a proposal, not built.
- **Federal Election Commission filings.** The updater does not import them. The
  [approved money scope](../product-onboarding/product-scope.md) limits record pages to
  Minnesota Campaign Finance Board filings. Adding federal campaigns is a separate scope
  decision.
- **Expanding the 3-station Minnesota review, automatic publication of extracted amounts, 2015–2021 campaign
  totals, automatic identity or donor-proof approvals, recurring paid summaries and real
  user notifications** are separate approvals.

## Year-change checks

| Record | What to check |
| --- | --- |
| Terms and roster | From January 4, 2027, verify all 201 seats before the 95th becomes current |
| Bills | Check early filings separately before scheduled collection starts January 12, then confirm the active schedule and older bill links |
| Votes | Check the official House session key and Senate journal before accepting a new term’s votes |
| Sessions | The new session code is reviewed |
| Campaign payments and totals | The year list extends to 2027 on its own; confirm 2027 rows appear |
| Report calendars | Each year and when a special election is called, compare the Board calendars and handbook with the [filing calendar guide](../product-onboarding/campaign-finance-filing-calendar-guide.md). Check conditional dates separately. Test the next 8 a.m. opening in Central time, including weekends and daylight saving changes. Leave unverified dates unknown |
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
