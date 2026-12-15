# Data ingestion guide

<!-- describes: alethical/pipeline/record_refresh.py, alethical/pipeline/legislative_refresh.py, alethical/pipeline/legislative_calendar.py, alethical/pipeline/sessions.py, alethical/pipeline/campaign_finance_notices.py, alethical/pipeline/election_results_refresh.py, scripts/report_source_refresh_health.py, scripts/refresh_fcc_records.py, scripts/discover_legislative_records.py, .github/workflows/source-record-refresh.yml -->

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

- **One shared updater.** An hourly GitHub clock (minute 17 of every hour) and a
  60-second wake from the website's own server both ask the updater which checks are due.
  The wake is the fast path; the hourly clock is the backup. A wake or a queued request
  is never a completed check.
- **7 record families are on:** campaign money, large-contribution notices, legislative,
  lobbying, supporting sources, FCC, and election returns. The family list is held in
  GitHub (`SOURCE_REFRESH_FAMILIES`) and Railway (`ALETHICAL_SOURCE_REFRESH_FAMILIES`),
  kept paired by [the activation procedure](source-refresh-dispatch.md#staged-family-activation).
- **Urgent lane and slow lane.** Each record has a fast "discovery" check that only asks
  the official source what is new, and a slow "full sweep" that rereads everything to
  catch corrections. A check in the same lane never overlaps another, and a job that has
  waited longest gets priority, so an old full sweep eventually outranks new discovery.
- **Every check ends in 1 of 4 ways:** succeeded; continuing (a long job did part of its
  work and is due again); deferred; or stopped for review. A check stopped for review
  never replaces approved data. A person decides.
- **A check is overdue** when the current time passes its last check plus its interval
  plus its time limit.
- **Accepted changes reach readers** by clearing Cloudflare's saved API answers and the
  website's saved pages. A failed clear stays owed and is retried.

## Current state

Read from the production job table on December 15, 2026 at 22:52 UTC.

**Automatic checks have stopped.** The last check of any record started at 21:33 UTC. The
wake signal keeps arriving (latest 22:51 UTC), but the step that plans which checks run
cannot read the production database keys, so no record is being checked on its own. The
health issue ([issue 2718, "Public-record updates need attention"](https://github.com/alethical-org/alethical/issues/2718))
lists the failed steps, and
[pull request 3171](https://github.com/alethical-org/alethical/pull/3171) is the repair. Every
"last check" below is the last one that ran before this stop.

Gaps readers can see today:

1. **6,460 regular-session bills are stored but not shown.** They have no current
   summary, and the bill lists, search and topic lists on alethical.com show only bills
   with one. 4,012 of the 10,472 bills in the 2025–2026 regular session are shown. The
   special session shows 43 of its 46. [Issue 2761](https://github.com/alethical-org/alethical/issues/2761)
   is open and on hold. A reader's own Tracked page still shows a tracked bill without a
   summary.
2. **Official campaign totals are 7 days old.** The totals readers see were copied
   December 8, 2026. 15 newer copies, the newest started December 15 at 18:35 UTC, are
   held back because a quality check fails: a filer that had published figures would lose
   them. Payment rows are not affected.
3. **District maps await review.** Both official downloads differ from the reviewed
   copy, so nothing replaced it.

## Targets: from official posting to readers

A target is the time from the official source posting an item to that item being visible
on alethical.com and alethical.ai. Both sites read the same published records through the
same API, so 1 target covers both. The "release window" for each record is the period
when the source posts new items and a person is likely waiting.

| Record | Release window | Target |
| --- | --- | --- |
| Bills, bill actions and roll-call votes | While the Legislature sits, in a special session, and for 14 days after adjournment | 15 minutes |
| Large-contribution notices | July 21–August 10 and October 20–November 2 of an election year | 15 minutes in a window; 1 hour otherwise |
| Newly posted campaign reports (the filing lists) | From 8 a.m. Central the day after a report is due | 15 minutes |
| Legislator roster | None | 4 hours |
| Lobbying | None | 1 hour |
| Campaign payment rows | None | 1 day |
| Official campaign totals | None | The morning after posting, shown only once validated |

Outside a release window a bill still reaches readers, at the interval in its section.
Election returns, FCC files, candidates, maps and ZIP references have no target; their
sections say how often they are checked.

## What each source posts, and when

A campaign report has 2 dates. The **filing date** is when a committee files it. The
**public posting date** is later: Minnesota Statutes
[section 10A.20, subdivision 1b](https://www.revisor.mn.gov/statutes/cite/10A.20#stat.10A.20.1b)
holds a report nonpublic until 8 a.m. the day after it was due. We cannot see a report
before then, so the target above starts at posting.

Bill actions and votes carry a date but no time of day. The Board's lobbying download and
its notices and statements downloads carry no posting time. For these records the target
is measured from the first time our check saw the item, and a measured delay is a ceiling,
never an exact figure.

## Switch to a new Legislature

On January 4, 2027, the first Monday in January, all terms of office end
([Minnesota Constitution article VII, section 7](https://www.revisor.mn.gov/constitution/#article_7))
and new terms begin. Once an official source lists the new members, the whole site
switches to the 95th Legislature: legislator, committee and roster pages, and bill lists.
Until an official source lists them, the site stays on the 94th.

- **The 2027 bill list reads as empty** until the first bills are filed, with a link to
  the 2025–2026 bills. The session convenes January 12, 2027. A bill filed early appears
  as soon as it is collected.
- **A failed load reads differently from "no bills yet".** An empty list means the source
  has no bills; a failed load says the list could not be read.
- **Links to 2025–2026 bills and legislators keep working.**

The switch is not built. The current-session marker names the 94th Legislature's
2025–2026 regular session, and the 95th is not current. The
[bill cadence decision](../architecture/bill-refresh-cadence-decisions.md) owns when its
checks start.

## Records

Each record has 1 table. "Job" names the check in the job table. "Last check" is the last
automatic check before the stop above, in UTC, read December 15, 2026.

### Bills

| | |
| --- | --- |
| What we hold | Every bill in the 94th Legislature: 10,472 in the 2025–2026 regular session and 46 in the 2025 special session |
| Official source | [Minnesota Revisor of Statutes](https://www.revisor.mn.gov/) |
| How often we check | New and changed bills every 5 minutes while sitting, in a special session, or within 14 days after adjournment, otherwise every 15 minutes; a full inventory every 4 hours while sitting, every 2 hours in a special session, every 4 hours for 14 days after adjournment, then weekly; a backdated-bill check daily over the last 14 days. The [bill cadence decision](../architecture/bill-refresh-cadence-decisions.md) owns the intervals |
| Target | 15 minutes in a release window |
| Visible today | alethical.com shows 4,012 regular-session and 43 special-session bills. alethical.ai reads the same records |
| Gap | 6,460 regular-session bills hidden for lack of a current summary (gap 1 above). The full-inventory check has no completed pass in the record kept since October 24 and failed on 22 of 251 tries in the last 7 days; the cause is open |
| Year change | The 95th Legislature convenes January 12, 2027 and its checks register once that date arrives. The site switches to it as [described above](#switch-to-a-new-legislature) |
| Stops for a person | None |
| Job | `bills-discovery-<session>`, `bills-<session>`, `bills-backdated-discovery-<session>` |
| Last check | Discovery 21:21, full inventory 21:33 |

### Bill actions

| | |
| --- | --- |
| What we hold | 31,132 actions, the newest dated May 17, 2026 |
| Official source | The Revisor's bill status pages |
| How often we check | Inside each bill discovery pass above |
| Target | 15 minutes in a release window |
| Visible today | Each bill page's history, on both sites |
| Year change | Follows the bill's session |
| Job | Same as Bills |

### Roll-call votes

| | |
| --- | --- |
| What we hold | 613 roll calls and 59,723 member votes, the newest dated May 17, 2026 |
| Official source | [Minnesota House votes](https://www.house.mn.gov/votes/) and the [Senate journals](https://www.senate.mn/journals/) |
| How often we check | A changed bill's pending votes are checked inside each bill discovery pass. A separate check every hour finds missing rolls and rereads saved ones for corrections |
| Target | 15 minutes in a release window |
| Visible today | Votes tab on each bill and each legislator's votes, on both sites |
| Gap | 19 actions have a vote but no source match. 20 saved rolls disagree with their own journal tallies ([issue 2723](https://github.com/alethical-org/alethical/issues/2723)) |
| Stops for a person | The vote check always stops for review while a mismatch is open, so a person decides each correction |
| Year change | The House session key list in the vote reader needs the 2027 session added before its votes load |
| Job | `votes` |
| Last check | 21:18 |

### Legislators, committees and the roster

| | |
| --- | --- |
| What we hold | 200 current legislators (206 on record), 46 committees, 610 current committee seats |
| Official source | The [House roster PDF](https://www.house.mn.gov/hinfo/leginfo/memroster.pdf) and each chamber's member pages on [leg.mn.gov](https://www.leg.mn.gov/) |
| How often we check | The roster file every 15 minutes; a full refresh every 4 hours |
| Target | 4 hours |
| Visible today | Legislator profiles, committee pages and legislator lookup, on both sites |
| Year change | Terms end January 4, 2027. The roster PDF is the canonical list of who holds office, and the site switches to the 95th Legislature once an official source lists its members ([described above](#switch-to-a-new-legislature)) |
| Job | `roster-discovery`, `roster` |
| Last check | 21:23 and 19:45 |

### Legislative sessions

| | |
| --- | --- |
| What we hold | Session codes mapped to the sessions we know |
| Official source | The [Revisor's bill search](https://www.revisor.mn.gov/bills/status_search.php) |
| How often we check | Daily |
| Stops for a person | A session code nobody has mapped. None is open today |
| Year change | The 95th Legislature (code `0952027`) needs its sitting dates reviewed before bills for it load |
| Job | `sessions` |
| Last check | 04:30 |

### Campaign payments

Contributions, general expenditures and independent expenditures, each its own file.

| | |
| --- | --- |
| What we hold | Contributions: 654,612 rows, receipt dates through October 19, 2026. Expenditures: 403,032 rows through October 19, 2026. Independent expenditures: 45,971 rows through November 2, 2026. All span 2015–2026. A row is a record, not a distinct donation |
| Official source | [Campaign Finance Board](https://cfb.mn.gov/) data downloads |
| Filed and posted | See [filing dates](#filing-dates) |
| How often we check | The Board's lists every 15 minutes; collection when a list changes, otherwise daily. Each file replaces its own slot. The current release was published December 15 at 19:45 UTC |
| Target | 1 day |
| Visible today | Committee and legislator money pages on alethical.com; money research on alethical.ai |
| Gap | The daily collection failed on every try in the last 7 days; the list check completed 3 of 6 lists on its last try and has failed on every try since November 16. The payment release above is the last one that published |
| Stops for a person | Money files stop when a quality check fails; the maintainer decides whether to accept a file |
| Year change | Collection reads every year from 2022 through the current year, so January 1, 2027 adds 2027 automatically |
| Job | `campaign-discovery`, `campaign-money`, `campaign-rechecks` |
| Last check | 21:28, 18:32, 21:32 |

### Official campaign totals

| | |
| --- | --- |
| What we hold | The Board's reported totals for 1,594 filers across 5,569 filings, years 2022–2026, copied December 8, 2026 |
| Official source | The Board's committee reports ([cfb.mn.gov](https://cfb.mn.gov/)) |
| How often we check | An hourly check asks the Board about filers whose newest report is past their published totals, and requests totals when the Board is ahead, at most every 6 hours |
| Target | The morning after posting, shown only once validated |
| Visible today | Totals beside each committee's payments, on both sites |
| Gap | Held since December 8 (gap 2 above). Held totals are not replaced by newer ones until a person accepts them |
| Stops for a person | Yes: a quarantined copy never publishes on its own |
| Year change | Covers 2022 through the current year automatically |
| Job | `campaign-money` (totals stage), `campaign-completion` |
| Last check | 18:32, 21:30 |

### Newly posted campaign reports

| | |
| --- | --- |
| What we hold | The Board's list of filed reports |
| Official source | The Board's report lists |
| How often we check | Hourly, and every 5 minutes only while a checkable file is owed |
| Target | 15 minutes in a release window, which opens at 8 a.m. Central the day after a report is due |
| Visible today | A report's official link on the committee's money page |
| Gap | 838 filer-years lag their newest filing, across 163 committees, the oldest ending December 31, 2025 |
| Year change | See [filing dates](#filing-dates) |
| Job | `campaign-completion`, `campaign-rechecks` |
| Last check | 21:30, 21:32 |

### Filing dates

Each report's due date and posting date, read from the report itself.

| | |
| --- | --- |
| What we hold | No dates stored yet. The check asked for 956 documents, 948 came back and none had a readable date |
| Official source | The Board's report documents |
| How often we check | Recent reports hourly; all reports daily |
| Stops for a person | Yes. A report with no readable date needs a person |
| Year change | The daily check starts at 2022. The hourly check covers last year and this year, so on January 1 it moves to the new year by itself |
| Job | `filing-dates`, `filing-dates-recent` |
| Last check | 08:33, 20:45 |

**Report deadlines.** The Board's
[2027 general disclosure calendar](https://cfb.mn.gov/pdf/calendars/2027_general_disclosure_calendar.pdf)
sets the next year-end deadlines. The 2026 year-end report is due February 1, 2027, so it
becomes public at 8 a.m. Central on February 2, 2027. The 2027 year-end report, covering
January 1 through December 31, 2027, is due January 31, 2028, so it becomes public at
8 a.m. Central on February 1, 2028. A report becomes public at 8 a.m. Central the day after
its due date. The [filing calendar guide](../product-onboarding/campaign-finance-filing-calendar-guide.md)
owns the full calendar for each office.

### Large-contribution notices

Notices of large contributions to candidates, filed by the end of the next business day
under [section 10A.20, subdivision 5](https://www.revisor.mn.gov/statutes/cite/10A.20#stat.10A.20.5);
the product calls them 24-hour notices.

| | |
| --- | --- |
| What we hold | 804 notices, filing year 2026 only, the newest received December 9, 2026 |
| Official source | The Board's notice download |
| How often we check | Every 15 minutes in July, August, October and November; hourly otherwise; a weekly reread for corrections |
| Target | 15 minutes in a release window; 1 hour otherwise |
| Visible today | The notice card on committee pages, drawn only inside a defined window |
| Year change | Only 2026 has windows (July 21–August 10 and October 20–November 2). A year without windows draws no card, so 2027 needs its windows added |
| Job | `notices`, `notice-amendments` |
| Last check | 21:04, December 13 03:19 |

### Disclosure statements

| | |
| --- | --- |
| What we hold | 1,483 statements, years 2012–2026, the newest listed December 11, 2026 |
| Official source | The Board's statement catalogues |
| How often we check | Weekly |
| Stops for a person | A statement PDF the Board lists but does not serve goes to a person. The last read found 1 new statement and 7 such PDFs |
| Year change | No yearly setting |
| Job | `statement-amendments` |
| Last check | December 11 12:53 |

### Refunds

| | |
| --- | --- |
| What we hold | 24 yearly summaries across 12 years in 2013–2025 (2016 has none), 6,619 rows |
| Official source | The Board's refund summaries |
| How often we check | Monthly |
| Year change | Annual; the check adds the year the Board publishes |
| Job | `refunds` |
| Last check | November 24 |

### Lobbying

| | |
| --- | --- |
| What we hold | 1,694 lobbyists, 5,442 lobbyist–client links, 17,842 spending rows for report years 2014–2025, 3,184 distinct organizations. The release was copied December 15 at 21:31 UTC |
| Official source | [Campaign Finance Board lobbying downloads](https://cfb.mn.gov/reports-and-data/self-help/data-downloads/lobbying/) |
| How often we check | The download links every 15 minutes; the full paired publication every hour |
| Target | 1 hour |
| Visible today | Lobbying pages on alethical.com; lobbying research on alethical.ai |
| Year change | Report years follow the Board's files |
| Job | `lobbying-discovery`, `lobbying` |
| Last check | 21:19, 21:31 |

**Donor evidence** (which donors gave to which recipients, from official reports) is
prepared daily and is private. It always stops for review before anything is shown. It
covers 2022–2025: 828 collected, 46 unavailable.

| | |
| --- | --- |
| Job | `donor-proof-preparation` |
| Last check | 06:14 |

### Candidates

| | |
| --- | --- |
| What we hold | 459 candidate records for the November 3, 2026 general election; 6 for 2024 |
| Official source | [Secretary of State's My Ballot](https://myballotmn.sos.mn.gov/) |
| How often we check | Hourly |
| Stops for a person | Daily. The check supports only the November 3, 2026 ballot and that election has passed, so it reports for review every time |
| Year change | A new election needs its ballot added to the check before candidates load |
| Job | `candidates` |
| Last check | 20:34 |

### Election returns

| | |
| --- | --- |
| What we hold | 5,023 races from the November 3, 2026 general election |
| Official source | [Secretary of State election results](https://electionresults.sos.mn.gov/) |
| How often we check | Daily, only during a count. The 2026 general's window closes after December 31, 2026, and the check removes itself |
| Visible today | Results on alethical.ai and the November candidate lookup on alethical.com |
| Stops for a person | Anything that changes races or candidacies fails without publishing. No winner is certified automatically |
| Year change | Each election has its own window |
| Job | `election-results` |
| Last check | 15:51; unchanged |

### District maps

| | |
| --- | --- |
| What we hold | The reviewed House (134 districts) and Senate (67 districts) boundary copies |
| Official source | The [Legislative Coordinating Commission GIS downloads](https://gis.lcc.mn.gov/html/download.html) |
| How often we check | Hourly for new releases; a full comparison daily |
| Stops for a person | Always. A replacement map never publishes on its own; a person reviews it |
| Gap | Both current downloads differ from the reviewed copy (gap 3 above) |
| Job | `maps-discovery`, `maps` |
| Last check | 20:51, 04:22 |

### ZIP references

| | |
| --- | --- |
| What we hold | The ZIP-to-district reference, held as of June 30, 2026 |
| Official source | [HUD's ZIP crosswalk](https://www.huduser.gov/portal/datasets/usps_crosswalk.html) |
| How often we check | Daily |
| Stops for a person | Always: HUD requires a sign-in, so a person fetches each quarter's file |
| Job | `zip` |
| Last check | 04:27 |

### FCC advertising files

The FCC collection has 2 parts, and only the first runs on its own.

| | |
| --- | --- |
| **Minnesota 3 stations (automatic)** | KSTP-TV, KARE and KMSP-TV political files from the [FCC public files](https://publicfiles.fcc.gov/): KARE 1,587 files (2022–2026), KMSP-TV 1,540 (2024–2026), KSTP-TV 2,544 (2022–2026). Checked hourly. The last check listed 5,169 files; 9 are listed by the FCC but not served. 4 files came due for reading. Alethical.AI only |
| **Nationwide (loaded by hand)** | A snapshot taken November 16, 2026: 10,797 original files, 2,704,694 index rows, 24 states. It is loaded by hand and not on the updater; [the national archive guide](national-fcc-archive.md) owns it. Alethical.AI only |
| Stops for a person | The 3-station check stops for review while files are missing or unreadable. Extracted amounts never publish on their own |
| Job | `fcc` |
| Last check | 21:01 |

## Not loaded

- **Lobbyist activity reports.** Registered lobbyists file reports due January 15 and June
  15 under [section 10A.04, subdivision 2](https://www.revisor.mn.gov/statutes/cite/10A.04).
  Alethical does not load them. Loading them is a proposal, not built.
- **Federal Election Commission filings.** The updater does not import them. The
  [approved money scope](../product-onboarding/product-scope.md) limits record pages to
  Minnesota Campaign Finance Board filings. Adding federal campaigns is a separate scope
  decision.
- **More FCC stations, automatic publication of extracted amounts, 2015–2021 campaign
  totals, automatic identity or donor-proof approvals, recurring paid summaries and real
  user notifications** are separate approvals.

## Year-change checks

| Record | What to check on January 1 |
| --- | --- |
| Bills | The 95th Legislature's sitting dates are in the legislative calendar and its jobs register on January 12, 2027; the bill list reads empty with a link to 2025–2026 until the first filing |
| Roster and legislator pages | An official source lists the new members, and the site switches from January 4, 2027 |
| Votes | The House session key for 2027 is added to the vote reader |
| Sessions | The new session code is reviewed |
| Campaign payments and totals | The year list extends to 2027 on its own; confirm 2027 rows appear |
| Filing dates | The hourly check moves to the new year on its own |
| Notices | 2027 has no windows until they are defined |
| Candidates | The check supports only the 2026 ballot |
| Election returns | The 2026 window has closed |
| Donor evidence | Reads the last completed year on its own |

## Who responds

When a check fails or goes overdue, a single health issue,
[issue 2718](https://github.com/alethical-org/alethical/issues/2718), names the record, the
reason and the years or committees affected. The maintainer (GitHub account `euglopi`) is
mentioned for each new problem, and that same problem is mentioned again no sooner than
24 hours later. A failure of the updater's own steps is listed but never mentioned on
its own. [Error monitoring](error-monitoring.md) owns alerting for the rest of the
system.

## Timing test

To prove a target was met, read `source_refresh_attempt` for the record's job: `started_at`
and `finished_at` bound each check and `status` says how it ended. A target is met when an
item first appeared at the source, a check that began after it finished with `succeeded`
within the target, and the item is visible on the public page. A check that is `continuing`
did part of its work. A check that is `review_required` published nothing. For a record
with no posting time, the delay is measured from the first successful check that saw it.
`source_refresh_state` holds each job's `last_checked_at`, `last_succeeded_at`,
`next_due_at` and `finding`. Cite the day you read the table, because every figure on this
page is a reading, not a promise.

## Where to go next

- [Production ingestion refresh](production-ingestion-refresh.md): recover a stalled or
  damaged refresh.
- [Source refresh dispatch](source-refresh-dispatch.md): turn families on and off.
- [Sitewide record refresh](../implementation/sitewide-record-refresh.md): each job's
  cadence and the clearing rules.
- [Filing calendar guide](../product-onboarding/campaign-finance-filing-calendar-guide.md):
  report deadlines by office.
- [Lobbying guide](../product-onboarding/lobbying-guide.md): lobbying pages and data.
- [Full-stack ingestion onboarding guide](../product-onboarding/data-ingestion-onboarding.md):
  run ingestion by hand.
