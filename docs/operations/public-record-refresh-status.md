# Data ingestion guide

<!-- describes: alethical/pipeline/record_refresh.py, alethical/pipeline/legislative_refresh.py, alethical/pipeline/legislative_calendar.py, alethical/pipeline/sessions.py, alethical/pipeline/campaign_finance_notices.py, alethical/pipeline/election_results_refresh.py, scripts/report_source_refresh_health.py, scripts/refresh_fcc_records.py, scripts/discover_legislative_records.py, scripts/discover_campaign_records.py, .github/workflows/source-record-refresh.yml -->

## When public records appear

**Start with the record.** Some have the same deadline each year. Others
follow an election or a changing calendar. Some appear only when someone
acts. Even a single contribution can appear twice, first in a notice and
later in a report. Count the money once.

| How to remember it | What to look up | Example |
| --- | --- | --- |
| [1. Fixed recurring dates](#fixed-recurring-dates) | Month and day, then any weekend or holiday adjustment | Year-end campaign report |
| [2. Recurring dates that vary](#recurring-dates-that-vary) | Which year, election, office or reporting period applies | Pre-primary report |
| [3. Ad hoc records](#records-posted-as-events-happen) | What happened, then any deadline it starts | Large contribution notice |

**Due, public and visible are different.** A deadline tells the filer when
to submit. A receipt confirms delivery to the agency. A release rule can
keep the contents private even after receipt. The agency can post them
later still. Only finding the same version on a site proves a reader could
see it there.

For example, the [2026 year-end report](https://cfb.mn.gov/pdf/calendars/2027_general_disclosure_calendar.pdf)
covers activity through December 31. January 31, 2027 falls on Sunday, so the
deadline moves to Monday, February 1. The earliest public release is
**Tuesday, February 2 at 8 a.m. Central**. That is when watching for the
contents makes sense. A filing marked received in December proves nothing
about the availability of its totals.

[January to December](#january-to-december) · [How Alethical checks](#how-updates-run) ·
[Coverage and gaps](#current-state) · [Annual review](#year-change-checks)

## Recurring dates and release windows

Dates below use Minnesota time unless marked otherwise. “Board” means the
[Minnesota Campaign Finance and Public Disclosure Board](https://cfb.mn.gov/).
For scheduled [campaign reports](https://www.revisor.mn.gov/statutes/cite/10A.20#stat.10A.20.1b),
**next morning** means 8 a.m. Central on the calendar day after the actual
due date. It is the earliest release, even if someone files early. Check
[Board filing rules](https://www.revisor.mn.gov/statutes/cite/10A.025)
and the official calendar before applying that rule. Never assume the
same release hour for lobbying, elections or other agencies.

Board deadlines on a weekend or [legal holiday](https://www.revisor.mn.gov/statutes/cite/645.44)
move to the next regular business day. For example, January 15, 2028 is a
Saturday and Monday is a holiday, so the calculated deadline is Tuesday,
January 18. Confirm future dates against that year's Board calendar.

### Fixed recurring dates

| Record | Publisher | Normal deadline | When the public can see it |
| --- | --- | --- | --- |
| [Year-end campaign receipts and spending](https://cfb.mn.gov/pdf/calendars/2027_general_disclosure_calendar.pdf) | Board | January 31 for the preceding year, adjusted when needed | Next morning. February 2, 2027 for 2026 and February 1, 2028 for 2027 |
| [Individual lobbyist reports](https://www.revisor.mn.gov/statutes/cite/10A.04) | Board | Twice a year, January 15 and June 15, adjusted when needed | No confirmed web posting hour. These reports differ from the registration list |
| [Annual spending by organizations represented by lobbyists](https://www.revisor.mn.gov/statutes/cite/10A.04#stat.10A.04.6) | Board | March 15 for the preceding calendar year | When the Board releases the figures. No confirmed web posting hour |

### Recurring dates that vary

Some dates in this table have a fixed month and day, but only apply in
certain years or to certain filers. The [filer table](#report-schedule-at-a-glance)
lists who owes each report. An election, meeting or filing date is a reason
to watch for records, never proof of publication.

| Record or event | Publisher and rule | Dates to remember | When it becomes public |
| --- | --- | --- | --- |
| Spring campaign reports | [Board](https://www.revisor.mn.gov/statutes/cite/10A.20#stat.10A.20.2), qualifying filers in state general election years | April 14 and June 14 before adjustments. In [2026](https://cfb.mn.gov/pdf/calendars/current_year_state_parties.pdf?t=1776729600) these were April 14 and June 15 | Next morning, April 15 and June 16 in 2026 |
| Pre-primary and pre-general reports | [Board](https://www.revisor.mn.gov/statutes/cite/10A.20), 15 days before the primary, 42 and 10 days before the general, depending on filer | In 2026, July 27, September 22 and October 26 | Next morning, July 28, September 23 and October 27 in 2026 |
| Conditional local campaign reports | [Board handbook, p. 39](https://cfrlite.cfb.mn.gov/pdf/publications/handbooks/IE_BQ_handbook.pdf#page=39). In a non-general election year, start with the first report due after the period in which spending in any 1 [qualifying category](https://www.revisor.mn.gov/statutes/cite/10A.20#stat.10A.20.2a) exceeds $200 | Calculated for 2027, April 14, June 14, July 26, September 21 and October 25. The July rule applies even without a primary | Next morning, April 15, June 15, July 27, September 22 and October 26 in 2027 |
| New legislators and districts represented | [Legislature](https://www.revisor.mn.gov/constitution/#article_7), terms start the first Monday of January in odd years | January 4, 2027 | Rosters and committee assignments appear as the chambers publish them, sometimes separately |
| Regular legislative session | [Legislature](https://www.revisor.mn.gov/statutes/cite/3.011), Tuesday after the second Monday of January in odd years. Check the adopted schedule in even years | January 12, 2027 | Opening day does not set an hour for posting bills or votes |
| Candidate filings | [Secretary of State](https://www.revisor.mn.gov/statutes/cite/204B.09), generally 84 to 70 days before the state primary for state general-election offices | May 16–30, 2028 under current law. Closes at 5 p.m. on May 30 | A filing may be public before the official ballot is ready |
| State primary and general election results | [Secretary of State](https://www.revisor.mn.gov/statutes/cite/204D.03), even years. Second Tuesday in August and Tuesday after the first Monday in November | August 8 and November 7, 2028 | [Preliminary returns](https://electionresults.sos.mn.gov/) appear as reported. They can change |
| Official review of general election returns | [County and state canvassing boards](https://www.revisor.mn.gov/statutes/cite/204C.33). Counties meet 3 to 8 days afterward. State meets on day 16 or the next business day if a state holiday | In 2028 day 16 is [Thanksgiving, November 23](https://www.revisor.mn.gov/statutes/cite/645.44). Check November 24 or November 27 depending on the Friday holiday. Confirm with the State Canvassing Board | Check the signed result separately. Meeting time does not establish web posting time |
| Political contribution refund summaries | [Board](https://cfb.mn.gov/), yearly summaries | No confirmed release month | When the Board posts the summary |
| ZIP code reference files | [HUD](https://www.huduser.gov/portal/datasets/usps_crosswalk.html), quarterly | End of January, April, July and October are targets for the preceding quarter | When the new workbook is available. A target can slip |

**How to calculate 2027 local dates.** The [Board calendar](https://cfb.mn.gov/pdf/calendars/2027_general_disclosure_calendar.pdf)
lists the year-end filings. The conditional dates above assume an
[August 10 primary](https://www.revisor.mn.gov/statutes/cite/205.065)
and [November 2 general election](https://www.revisor.mn.gov/statutes/cite/205.07)
in a city voting that year. Recheck the specific election and filer before use.

### Records posted as events happen

**Ad hoc means the event starts the clock.** Some events still carry a
filing deadline. Others have no confirmed public posting time. “No confirmed
time” means this guide has no reliable publication deadline to give.

| Record | Publisher and trigger | Filing or posting rule | What becomes public |
| --- | --- | --- | --- |
| Bills and amendments | [Revisor](https://www.revisor.mn.gov/bills/), introduction or new text | No confirmed posting hour | Official descriptions, text and versions can arrive separately |
| Actions and votes | [Revisor](https://www.revisor.mn.gov/bills/status_search.php), [House](https://www.house.mn.gov/votes/) and [Senate](https://www.mnsenate.gov/journals/), action or roll call | No confirmed posting hour | An action can appear before the individual votes |
| Special sessions and midterm member or committee changes | [Legislature](https://www.leg.mn.gov/), call, vacancy, replacement or assignment | Follow the official announcement | Session, roster and committee records update separately |
| Special elections and related reports | [Secretary of State](https://www.revisor.mn.gov/statutes/cite/204D.19) and [Board](https://www.revisor.mn.gov/statutes/cite/10A.20). An election order sets the dates | For applicable candidates, 7 days before each special primary and general election, then 10 days after the special election cycle | Check the order, ballot and returns separately. Scheduled campaign reports follow the next-morning rule |
| Large contribution notices | [Board](https://www.revisor.mn.gov/statutes/cite/10A.20#stat.10A.20.5), a qualifying loan or contribution in a pre-election window | Filer by the end of the next business day after receiving the money. Board by the end of the next business day after receiving the notice | The notice can precede the full report. For a Friday gift reported Monday, posting can be Tuesday if neither day is a holiday |
| Campaign registrations | [Board](https://www.revisor.mn.gov/statutes/cite/10A.14), qualifying campaign activity | Deadlines depend on the type of filer and event, including accelerated notice rules | Registration can precede any payment or totals file |
| Campaign payments, party purchases and report totals | [Board](https://cfb.mn.gov/), a report is released or revised | Follow the underlying report deadline. A payment date alone starts no public posting clock | The filing list, report, receipt stamp and downloadable figures can arrive separately |
| Disclosure statements | [Board](https://www.revisor.mn.gov/statutes/cite/10A.27), qualifying gifts from unregistered associations | For qualifying gifts over $200, include the certified statement or website with the report disclosing the gift (subdivision 13). Separate rules for general treasury gifts to independent expenditure or ballot question groups (subdivisions 15–16) appear [below](#disclosure-statements) | Check the recipient’s catalogue for the document. No confirmed posting hour |
| Changed or corrected filings | [Board](https://www.revisor.mn.gov/statutes/cite/10A.025), material change or discovery of an inaccuracy | Report the change within 10 days of the event or learning of the error, as applicable | Check for a revised edition. The correction deadline does not tell us when it appeared online |
| Lobbyist registrations and client links | [Board](https://www.revisor.mn.gov/statutes/cite/10A.03), qualifying as a lobbyist or taking on a new client | Register within 5 days | Look for the updated registration list, separate from spending reports |
| TV political files | [FCC public files](https://publicfiles.fcc.gov/), covered broadcast requests and related updates | [Broadcast rule](https://www.law.cornell.edu/cfr/text/47/73.1943) generally requires immediate placement unless circumstances are unusual | A listed file can still lack a downloadable copy. A request is not proof of money spent |
| District maps | [Legislative Coordinating Commission](https://gis.lcc.mn.gov/html/download.html), redistricting or corrections | No confirmed annual release day | Check the new official boundaries and version |

### January to December

Use this as a memory aid. **Annual** items recur. **2027** and **2028**
are examples for the named year only. All campaign dates in this table
are due dates unless marked public. Use the tables above for sources and
exceptions. Watch [event-driven records](#records-posted-as-events-happen)
every month, including months with no scheduled release.

| Month | What to watch |
| --- | --- |
| January | Semiannual lobbyist report on the 15th, usual campaign year-end deadline on the 31st, quarterly ZIP target. In 2027 terms start on the 4th and the session opens on the 12th |
| February | 2026 year-end due February 1, 2027, public from February 2 at 8 a.m. at the earliest. 2027 year-end due January 31, 2028, public from February 1 at 8 a.m. at the earliest |
| March | Annual organization lobbying spending due on the 15th |
| April | Spring campaign deadline on the 14th where applicable, including conditional 2027 filings. Quarterly ZIP target |
| May | State candidate filing period in 2028, May 16–30 |
| June | Semiannual lobbyist report on the 15th. Campaign deadline normally the 14th for applicable filers, including conditional 2027 filings |
| July | Pre-primary reports. Conditional local deadline July 26, 2027. Quarterly ZIP target |
| August | State primary in even years, August 8 in 2028. Watch large notices before the election |
| September | The 42-day pre-general report where applicable. Conditional local deadline September 21, 2027 |
| October | The 10-day pre-general report where applicable. Conditional local deadline October 25, 2027. Watch large notices. Quarterly ZIP target |
| November | State general election in even years, November 7 in 2028. Watch notices before the election, then returns and official review |
| December | Year-end reporting period closes on the 31st. The deadline comes the following year |

## How updates run

**Alethical pulls records on a schedule, even when your computer is off.**
For example, if an agency posts at 10:01 and the next successful check is
at 10:05, that check can find the record. Import, verification, search and
saved pages add time. A busy queue, blocked file or missing source can add
more. We cannot promise an upper limit.

### What reaches each site

The site columns describe where to look. A check interval tells you how
often we try. A goal concerns the time until readers can see the change.
“Unverified” means there is no confirmed reader path in this guide.
See [actual check gaps](#measured-checks) and [how to measure delivery](#timing-test).

| Record | Planned checks | Reader goal or limit | .com | .ai | What needs a person |
| --- | --- | --- | --- | --- | --- |
| [Bills](#bills) and [actions](#bill-actions) | 5 min during a mapped sitting and 14 days afterward. 15 min outside that window for the newest regular session and for [early bills](#bills) in the next legislature | 15 min while active. Older or undated corrections may need the full inventory | Bill list, history | Research, history | Disputed record or unmapped session. No summary required |
| [Roll calls](#roll-call-votes) | Changed bills plus hourly regular-session checks | 15 min while active is a goal. A missing official roll can take longer | Votes tab, some motions excluded | Vote detail | Conflicting lists or unverified session |
| [Legislators and committees](#legislators-committees-and-the-roster) | Roster every 15 min, full check every 4 hours | 4 hours | Profiles and lookup | Profiles and lookup | Resolve incomplete or conflicting rosters |
| [Sessions](#legislative-sessions) | Daily | New session needs matching official codes | Bill lists | Bill lists | Confirm new code and dates |
| [Registrations and reports](#newly-posted-campaign-reports) | Lists every 15 min, individual comparisons hourly | 15 min for lists in release windows. A broken source can delay discovery | Money pages | Committee research | Disputed matches and blocked sources |
| [Official totals](#official-campaign-totals) | On change and at scheduled releases. Direct checks if lists fail | [Release checks](#targets-from-official-posting-to-readers) start at 8 a.m. Central | Committee totals | Committee totals | Unexplained loss or wrong period |
| [Payments](#campaign-payments) | On change and daily | 1 day for accepted rows | Money pages | Money research | Failed quality checks |
| [Party purchases](#party-purchases) | Daily in groups | No fixed wait for a particular report | Separate purchase view unverified | Purchase detail | Unmatched evidence |
| [Filing receipt dates](#filing-dates) | Recent hourly, older daily | Until a readable receipt is found | Filing lists | Filing lists | Unreadable or ambiguous stamp |
| [Large notices](#large-contribution-notices) | Every 15 min year-round. Weekly corrections | Goal of 15 min in election windows, 1 hour otherwise | Committee notices | Committee notices | Unverified ballot or matching issue |
| [Disclosure statements](#disclosure-statements) | Weekly | Can wait for scans and matching | Payment details | Statement panel | Unavailable documents or scanned details |
| [Refunds](#refunds) | Every 30 days | Latest accepted summary | Committee records | Refund research | Unmatched accounts |
| [Lobbying](#lobbying) | Download links every 15 min, publish the pair hourly | 1 hour for registrations, client links and principal spending | Lobbying pages | Lobbying research | Failed verification. Individual lobbyist reports are outside both feeds |
| [Donor evidence](#lobbying) | Daily | Private preparation only | Private | Private | Always reviewed before any release |
| [Candidates](#candidates) | Calendars hourly | Calendars do not prove ballot availability | Candidate lookup | Election research | Verify each new ballot |
| [Election returns](#election-returns) | Every 15 min on election day and the next 2 days, then hourly through official review, then daily | Requires a verified first release for that election | Candidate lookup only | Results | Changed races, candidates or certification |
| [District maps](#district-maps) | Check hourly, compare daily | Review before replacement | District lookup | District reference | Check boundaries |
| [ZIP references](#zip-references) | Check review deadline daily | Depends on workbook availability | Lookup support | Reference data | Obtain and review new file |
| [Minnesota TV files](#fcc-advertising-files) | Hourly for 3 stations | A listing can precede or lack a PDF | No list | Editors only | Unreadable files and ad amounts |
| [National TV files](#fcc-advertising-files) | Daily for completed Eastern days, then separate search release | Can take hours after the day ends | No list | Member search | Access failures or smaller replacement |

### Reliability and safeguards

Check [active problems](https://github.com/alethical-org/alethical/issues/2718)
and [updater health](https://api.alethical.com/record-updates/health).
A healthy system can still have a late individual feed. When a source
fails we keep the last accepted version where possible. Missing data
does not mean zero spending, no votes or no filings.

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
- **Bill coverage.** A narrower search must account for every bill already seen
  in a capped result. Before opening and on opening day, check each empty
  chamber against its known bill, even when the other chamber has records.
  A working search alone cannot prove the first new bill has yet to appear.
- **Committee numbers.** Compare the number on each registration and closure
  row with its group when reading new or saved lists. Reject conflicting
  evidence. An empty statewide register signals a failed read. A list of
  reports or closures can be empty.
- **Filing editions.** An unreadable amendment can hide the latest edition.
  Hold that update. Require an explicit regular or special election flag.
  Match disclosure statements only when both rows identify the same election
  and the report period is unambiguous.
  Reuse a receipt date only for the same report and
  amendment, including the election kind. Conflicting dates require a new
  document check. See the [session checks](../implementation/session-records.md).
- **Read the outcome.** A request can be queued or skipped without a check.
  A continuing run saved progress and has more work due. A failed, deferred,
  interrupted or review result needs the finding for that step. Earlier
  steps may have published records even if a later step failed.
  The [feed issue](https://github.com/alethical-org/alethical/issues/2718) separates
  the last success or review date from the latest outcome. A retry without
  details cannot borrow the previous result. A review can still mean partial
  coverage. For example, 3 readable Board lists tell us nothing about filings
  on the other 3. Daily full downloads run separately.

- **Missed starts and stalled checks are separate.** The server looks every
  minute. After 4 minutes of grace it flags work that never started or
  ran past its time limit. It also tracks how old the last check is.
- **Accepted changes reach readers** by clearing Cloudflare's saved API answers and the
  website's saved pages. A failed clear stays owed and is retried.

### Delivery is separate from collection

A successful check can find no new records. A stored change still needs
to reach the reader. No feed has a verified time from official posting to
both sites and search. Check the exact record and revision on each.

The [delivery monitor](error-monitoring.md#when-public-records-stop-updating)
samples the public data behind these pages about every 5 minutes.
It identifies which site is asking (the browser’s Origin) and checks
that the site can read the answer. A separate browser check is needed
to see how a page displays it.

| Sample | .com | .ai |
| --- | --- | --- |
| Bills | List and number search | Directory and current regular-session lookup |
| Roll calls | Bill votes API. The Votes tab omits some procedural votes | Vote detail. Compare totals and each member’s vote |
| Filings | Committee list and first recent filing on the money page | Signed-in figures require a separate check |
| Large notices | Committee notices | Committee notices. Compare contributor, amount, date and amendment status |

New samples can run during the 15 minutes allowed for saved copies to
catch up. Repeated differences after that can trigger an alert. Private
logs record how long after the local read or save a sample was checked.
A reread can reset that clock. The monitor cannot confirm when the agency
posted the record or when a person first saw it. Use the [timing test](#timing-test).

**Live spot check, December 16, 2026.** [HF 1190 on .com](https://www.alethical.com/bills?q=HF1190)
and [in .ai research](https://alethical.ai/research/bills?tab=bills&q=HF1190)
showed the same bill, missing summary label and official link.
[Committee 19511 on .com](https://www.alethical.com/money/committees/lacy-benjamin-dist-court-committee-19511)
and [on .ai](https://alethical.ai/money/committees/19511?year=2026) showed
the same $690 notice, October 20 contribution date, December 9 Board receipt
and original document. Neither date establishes public posting time.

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

## Current state

### Live status

This snapshot predates early bill checks and the faster notice and election checks. The 7-day period ends December 16, 2026 15:27 UTC. Start and last success are UTC month-day and time, even for checks before the week.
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

**After the schedule changed on December 16**, the first
[automatic notice check](https://github.com/alethical-org/alethical/actions/runs/49846899028)
finished at 16:34:28 UTC, 17 minutes after the
[prior check](https://github.com/alethical-org/alethical/actions/runs/49843240097).
The next check was due at 16:46:05, 15 minutes after the 16:31:05
start. The [following run](https://github.com/alethical-org/alethical/actions/runs/49850380629)
finished at 16:49:38, a gap of 15 minutes 10 seconds. The 62-minute
median above describes the earlier schedule.
Neither gap measures how long a notice took to appear on a site.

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
| Bills | Confirm the early check sees both [House and Senate bill lists](#bills). On January 12, verify the 5-minute action search, the full inventory and older bill links |
| Votes | Check the official House session key and Senate journal before accepting a new term’s votes |
| Sessions | The new session code is reviewed |
| Campaign payments and totals | The year list extends to 2027 on its own; confirm 2027 rows appear |
| Report calendars | Each year and when a special election is called, compare the Board calendars and handbook with the [filing calendar guide](../product-onboarding/campaign-finance-filing-calendar-guide.md). Check conditional dates separately. Test the next 8 a.m. opening in Central time, including weekends and daylight saving changes. Leave unverified dates unknown |
| Filing dates | The hourly check moves to the new year on its own |
| Large contribution notices | Use the [notice rules](#large-contribution-notices). Never copy the 2026 dates into a new election |
| Candidates | The calendars follow new elections automatically. Verify the next ballot before switching the lookup |
| Election returns | Confirm the 2026 check retires after December 31. Add each new election’s ID, first verified set, count window and official review date when known |
| Donor evidence | Reads the last completed year on its own |

## Targets: from official posting to readers

A target is the time from the official source posting an item to that item being visible
on alethical.com and alethical.ai. For records shared by both sites, the same target applies to each.
The sites can show different parts of a record. Coverage below comes from the code and operating guides unless a row
identifies a browser check. The "release window" for each record is the period
when the source posts new items and a person is likely waiting.

| Record | Release window | Target |
| --- | --- | --- |
| Bills, bill actions and roll-call votes | While the Legislature sits, in a special session, and for 14 days after adjournment | 15 minutes |
| Large contribution notices | The days between the cut-off of the last report before an election and the election (2026: July 21–August 10 and October 20–November 2) | 15 minutes in a window, 1 hour otherwise. Check the [current schedule](#large-contribution-notices) separately for special elections |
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

Outside a release window, see the [check intervals](#what-reaches-each-site).
Election returns, FCC files, candidates, maps and ZIP references have no
verified maximum wait.

## Timing test

**Measure from the public posting to the same version on each site.**
Use an official posting timestamp only if it identifies the release of
that version. A vote date, payment date, filing receipt or expected release
hour cannot stand in for it.

1. Record when a complete source check last showed the old version and
   when it first showed the new one. A failed or incomplete read proves
   neither. Keep the evidence and the time zone.
2. Match the saved record and revision. Use `source_refresh_attempt` for
   start, finish and outcome. A partial run can save records and a successful
   run can find nothing. Check `source_refresh_state` for the last check,
   next due time and outstanding problem.
3. Record the last old and first matching results separately for each
   applicable list, search and detail page on .com and .ai. Check the
   visible fields and source link with the right access. A matching API
   response alone cannot prove that a page displayed the record.
4. Report a range where both ends were sampled. If the source changed
   between 10:00 and 10:05 and the page changed between 10:08 and 10:12,
   the delay was **3 to 12 minutes**. Subtract the latest possible posting
   from the earliest possible appearance, never below zero. For the upper
   bound subtract the earliest possible posting from the latest possible
   appearance. Leave missing bounds unknown. Only claim a target was met
   when the upper bound fits it.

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
Board deadlines move to the next regular business day after a weekend or legal holiday.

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
| Independent expenditure and ballot question committees and funds | Even year: April, June, July pre-primary, September, pre-general, year-end. Odd year: year-end, plus the local-election reports above | 2026: April 14, June 15, July 27, September 22, October 26, February 1, 2027. Calculated 2027 local reports: April 14, June 14, July 26, September 21, October 25, January 31, 2028 | [Board handbook](https://cfb.mn.gov/pdf/publications/handbooks/IE_BQ_handbook.pdf) |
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
Every 4 hours a cloud job checks the official roster. On or after January 4 the
first verified run moves both sites to the new legislature. On January 1 the
incoming list had 200 matched members (133 House, 67 Senate) and 1 unresolved
House seat. [Mike Howard announced his January 3 resignation and a special election for 51A](https://www.house.mn.gov/members/Profile/News/15518/41772).
The election list alone cannot put him in office for the new term. His entry is
held separately so it does not delay the other 200 profiles.
Committee seats for the 95th load once the House and Senate member pages list its members;
until then legislator pages read "No current committee assignments on record" and the
committee list is empty. Any other unexplained gap keeps the switch pending. Which source carries the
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

“Check” names the job. The [dated snapshot](#current-state) includes only jobs active then. Figures are from the production tables on
December 15, 2026 unless a row says otherwise.

### Bills

We search the [Revisor’s bill records](https://www.revisor.mn.gov/bills/status_search.php)
separately for **House Files (HF)** and **Senate Files (SF)** in each
session. Each chamber numbers its own bills. The same proposal can have
a different number in each chamber. HF 1 and SF 1 are separate records.

Before accepting a first empty inventory, check known HF 1 and SF 1 entries
through the same Revisor search. A missing or mismatched control fails the
run. This checks for a shared outage. An error confined to the new session
can still look like an empty list.

The [daily browser check](../../apps/frontend/scripts/check-bill-rollover.mjs)
compares high-numbered bills in each chamber with public search, the detail
page and the official record. This sample complements full inventory checks.
See the [session checks](../implementation/session-records.md) for both sites.

**Before a new legislature opens**, we check both chambers’ full bill lists
every 15 minutes for 30 days. A bill can appear before it has a dated action.
The [first successful automatic 2027 check](https://github.com/alethical-org/alethical/actions/runs/49850912141)
finished December 16, 2026 at 16:49 UTC. Both chambers returned 0 bills.
An empty list is acceptable through opening day only when both searches
are readable and there are no earlier bills or pending work. If a bill goes missing or its official record belongs
to another session, we hold the affected update and report the problem.

**On opening day**, the 5-minute checks cover dated actions. An undated
bill can wait for the next full pass, normally every 4 hours. Checks use
Minnesota time. [Term changes](#switch-to-a-new-legislature) decide
which legislature readers see first.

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

[Committee hearing evidence](legislative-activity.md) has a separate clock.
A hearing and a later report can have different dates.

| | |
| --- | --- |
| What we hold | 31,132 actions, the newest dated May 17, 2026 |
| Official source | The Revisor's bill status pages |
| How often we check | Inside each bill discovery pass above |
| Target | 15 minutes in a release window. An action date lacks a posting time. Use the [timing test](#timing-test) |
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

The [incoming list](../product-onboarding/legislator-profile-guide.md) is a
dated preview. The scheduled roster job still controls the change of office.

| | |
| --- | --- |
| What we hold | 200 legislators with a current service period (206 legislators on record), 46 committees, 610 current committee seats |
| Official source | The [House roster PDF](https://www.house.mn.gov/hinfo/leginfo/memroster.pdf) and each chamber's member pages on [leg.mn.gov](https://www.leg.mn.gov/) |
| How often we check | The roster file every 15 minutes. A full refresh every 4 hours. |
| Why bills can wait | Bills, votes and the full roster take turns to avoid conflicting changes. On December 16 a [14½-minute roster run](https://github.com/alethical-org/alethical/actions/runs/49852045838) helped stretch the gap between bill checks to 31 minutes. |
| How we cut the wait | Committees, service history and biographies can use the same verified page for each member within 1 full update. A missing section, a different address or the next update calls for a fresh read. A separate library check covers both House address formats and the Senate. |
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
| Year change | The 95th Legislature is registered as `0952027`. Its numbered list check is `bills-0952027`. The [early check](#bills) starts 30 days before the January 12 opening. Review new special sessions against the official calendar |
| Check | `sessions` |

### Campaign payments

Contributions, general expenditures and independent expenditures each have
their own file. A payment can be visible before it has been compared with a
report. A due download gets the next free turn ahead of older comparisons.
If the download has yet to start after 5 minutes, comparisons can resume
while the download waits for a worker. Only 1 can write at a time.

Each turn compares up to 60 committee-years within 120 seconds and 10 Board
requests. Stored reports need no new Board request. Each result is saved
before moving on. A full check can still take days. A changed file, new totals or a change to how we read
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

**When a new year starts**, the Board can list reports before anyone
files them. A future party report with no edition stays pending. An
early filing can be downloaded right away. A missing edition that was
already on file still raises a warning.

When January adds 1 year to a complete set, compare the share of missing
figures over the same years on both sides. Still check totals, counts,
each type of committee and every previously published year. A missing
summary never turns into a zero.

On [January 1, 2027](https://github.com/alethical-org/alethical/actions/runs/53125680010/job/164510691241)
the Board returned no 2026 figures in the full collection. The proposed
update lost figures for 1,247 previously published committee-years.
The checks kept the December 23 totals. Payments updated separately.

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
| What we hold | 804 notices from 2026, newest received December 9. On December 17 the [Board page](https://cfb.mn.gov/reports-and-data/viewers/campaign-finance/large-contribution-notices/) had 485 links for 484 distinct notices. We held all 484 and kept earlier records no longer listed |
| What counts | Count an identical link once. Conflicting details for the same notice, an empty list after earlier notices or a missing PDF prevent a new complete check. A saved PDF with unread fields stays out of view and needs review |
| Official source | The Board’s notice download |
| How often we check | Every 15 minutes year-round, including months with special elections. Reread weekly for corrections |
| Target | 15 minutes in a release window; 1 hour otherwise. No posting time in the download. Use the [timing test](#timing-test) |
| Visible today | The committee page groups notices by the defined election periods. Notices are separate from reported totals |
| If ballot files fail | The Board’s list is saved first. A failed ballot check keeps the prior rules for which periods apply. Both completed 2026 election files must match the [reviewed pair](../implementation/sitewide-record-refresh.md#ballot-files-for-notice-windows) before those rules can change. A changed file needs review |
| Year change | The [2027 general calendar](https://cfb.mn.gov/pdf/calendars/2027_general_disclosure_calendar.pdf) lists no regular statewide notice periods. Check special or local calendars separately. If the feed supplies an unconfigured year, review the dates and ballot before showing a card |
| Check | `notices`, `notice-amendments` |

### Disclosure statements

Under [10A.27, subdivisions 15 and 16](https://www.revisor.mn.gov/statutes/cite/10A.27#stat.10A.27.15),
an association giving more than $5,000 in a year in either covered category
must provide the required statement before the day the recipient’s next
applicable report is due. The recipient files a copy before its next
applicable reporting deadline after receipt. Check exemptions in the law.
These are different duties from the general rule in subdivision 13.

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
| Target | 1 hour. No posting time in the downloads. Use the [timing test](#timing-test) |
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
prepared daily. It stays private pending review. The December 16 check for
2022–2025 collected 829 records and found 45 unavailable. On December 17,
[storage refused a large archive](https://github.com/alethical-org/alethical/actions/runs/50016934169).
Large copies now use smaller files. Only a verified set with its index can
go to review. A failed save leaves the earlier copy intact.
See [private recovery](../implementation/sitewide-record-refresh.md#private-donor-archive-recovery)
for `donor-proof-preparation`.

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
| How often we check | Within a [configured window](election-finance-comparison.md#official-returns-check-during-a-count), every 15 minutes on election day and the next 2 days in Minnesota, then hourly through the verified canvass date. Daily afterward through the window end. Without that date, stay hourly until the window closes |
| Visible today | Results on alethical.ai and the November candidate lookup on alethical.com |
| Stops for a person | A person verifies the first result set before automatic updates begin. The updater holds changes to races or candidacies. It never certifies a winner |
| Year change | Each election needs its own official ID, dates and first published results. The November 2026 window ends December 31. A new election on the calendar alone does not start imports |
| Check | `election-results`. The November 2026 count is past its November 19 canvass and now checks daily |
| Changed files | The state can confirm unchanged files between full checks for up to 6 hours. If any content changes, read the full set again. Conflicting copies block publication until a retry |

**December 16, 2026 check.** All 17 official vote files matched the published
results. On a second read, the state confirmed 15 without resending them.
The other 2 had different file tags but identical contents. This tested
the comparison without changing published results.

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

- [What runs, when, and what it costs](jobs-and-scripts.md) lists background work.
