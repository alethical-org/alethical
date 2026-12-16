# When a committee's next money report is due (plain English)

<!-- describes: alethical/pipeline/campaign_report_release.py, scripts/check_campaign_report_release.py, alethical/pipeline/campaign_finance_filing_calendars.py, alethical/api/services/committee_filing_schedule.py -->

*Why a legislator's money page can honestly show nothing for a whole year, and what we
say instead of leaving it blank. Written for everyone on the team. The engineering
detail lives in
[`docs/architecture/campaign-finance-system-design.md`](../architecture/campaign-finance-system-design.md).*

---

## The problem this solves

In Minnesota a politician cannot take political donations personally. They register a
**committee** with the state, and that committee files reports saying who gave it money
and what it spent.

**How often it files depends on whether that politician is on this year's ballot.**

- A legislator **running in 2026** filed a report on 27 July covering 1 January to
  20 July, and files another on 26 October.
- A legislator **not running in 2026** files nothing covering 2026 money at all. Their
  next report is due **1 February 2027**.

So for part of the legislature, a money page shows nothing for 2026 — right next to a
page full of that member's current work on bills. To a reader that looks like the
politician is hiding something, or like our site is broken. Neither is true.

**The fix is one sentence on the page: nothing is due until 1 February 2027.** That
turns an alarming blank into a calm fact.

**That sentence is now on the page**, per committee rather than once for everybody, on
the Campaign money tab of every legislator profile
([#1642](https://github.com/alethical-org/alethical/issues/1642), 27 August 2026). What
this file works out becomes 1 of 6 reader-facing states, and the exact words a reader
sees are listed in
[legislator-campaign-money-guide.md](legislator-campaign-money-guide.md), under "Why a
year has nothing to show, in the 6 different ways it can happen". The 4 tests below map
onto 3 of those 6; the other 3 are the ways our own copy of the state's records falls
short, and the page says so in each case rather than borrowing a date.

## The mistake we are most careful to avoid

Getting this wrong in the other direction is far worse. If we guessed that a member was
on the election schedule when they were not, the page would say a report was late when
no report was due. That is a false statement about a named politician, and it is the
thing this whole design is built to prevent.

So when we cannot work out which schedule a committee is on, **we say we do not know and
show no date.** A blank is honest. A wrong deadline is not. This is the same rule the
site follows everywhere: a missing answer and a real answer are different things, and we
never quietly turn the first into the second
([`.claude/rules/grounded-answers.md`](../../.claude/rules/grounded-answers.md) rule 12).

## Where the dates come from

The state's campaign finance regulator, the Minnesota Campaign Finance and Public
Disclosure Board, publishes a **calendar** each year saying exactly when each report is
due and what stretch of time it covers. There are 4 of them, one per kind of filer:

| Who it covers | What it lists for 2026 |
| --- | --- |
| Legislative and district-court candidates **on** the 2026 ballot | 4 money reports: closing 2025 (due 2 Feb 2026), pre-primary (due 27 Jul), pre-general (due 26 Oct), closing 2026 (due 1 Feb 2027) |
| Candidates **not on** the 2026 ballot | 2 money reports, both year-end: closing 2025 (due 2 Feb 2026) and closing 2026 (due 1 Feb 2027). Nothing else at all |
| State parties and legislative caucuses | 7 money reports |
| Political committees and funds | The same 7 |

**2027 is already typed in.** The Board's 2027 general calendar, read from its PDF on
15 December 2026, gives regular candidate committees 2 money reports, both year-end:
closing 2026 (due 1 February 2027) and closing 2027 (due 31 January 2028). So from
1 January 2027 a committee with no 2027 election report reads as "not on the ballot",
next report due 31 January 2028, instead of "we do not know". 2028 stays unknown until
its calendar is read.

Each year, check the Board’s latest calendars for changes. Copy each filer’s
dates, source link and date checked into
[the filing calendars](../../alethical/pipeline/campaign_finance_filing_calendars.py).
Also check the [Board handbook, page 39](https://cfrlite.cfb.mn.gov/pdf/publications/handbooks/IE_BQ_handbook.pdf#page=39)
for conditional local reports. Record those dates separately in
[the release schedule](../../alethical/pipeline/campaign_report_release.py).
They start a check for new reports without saying any specific filer owes one.

Copy every date from the source. None is worked out from the others, even
where the pattern is obvious — a period that begins on 1 January is written down as
1 January **because the document prints it**, not because we assumed it. One kind of
filer's period genuinely does not start there, so assuming would eventually print a
wrong date range that looks perfectly plausible.

## Filing day

A deadline tells us when to start checking. Under [Minnesota law, section 10A.20,
subdivision 1b](https://www.revisor.mn.gov/statutes/cite/10A.20#stat.10A.20.1b), a
report can first become public at 8 a.m. Minnesota time the next day. For the
[2026 year-end report](https://cfb.mn.gov/pdf/calendars/2027_general_disclosure_calendar.pdf),
that means February 2, 2027. Publication can take longer.

The hosted updater marks a full totals check due at the start of each public window,
even if the Board’s report lists are down or unchanged. A running job keeps its
place. The new request survives a run that started before the window opened.

The [Board handbook](https://cfrlite.cfb.mn.gov/pdf/publications/handbooks/IE_BQ_handbook.pdf#page=39)
also lists 5 conditional local reporting dates in 2027. The updater checks
for new totals at 8 a.m. Central on April 15, June 15, July 27, September 22
and October 26. These checks do not mark a particular committee as owing
a report. Confirm the dates against each new calendar before adding a year.

On dates that include legislative candidates, the updater also checks up to 4
confirmed committees of sitting members per turn. A matching filed report and the
Board’s summary through the same period show that 1 report is available. A separate
check looks for a matching period in newly collected, accepted totals. These samples
cannot establish that every committee has filed or that both sites show every figure.

The source check is due every 5 minutes, then hourly after 10 a.m. It stops on
verification or after 3 days. The 8:15 a.m. source check and 10 a.m. totals check
flag missing evidence for review. A failed source read retries. A newly verified
summary after an early unchanged pass can trigger another totals run. A failed
publication check keeps the last accepted totals in place. Ordinary collection
continues when the special checks end.

In the saved job history, look for `campaign-release` and the due date
(`release_due`). Compare `release_verified_at` and `totals_verified_at` with
the window start (`released_at`). All 3 times are stored in UTC.

## How we work out which calendar a committee is on

Nothing the state publishes says "this committee is on the ballot this year". So we read
it off something the state does publish: **the list of reports it has scheduled for that
committee.**

The Board adds a report to a committee's list the moment that report's filing period
opens, whether or not anybody has filed it yet. That makes the list a **schedule**, not
a record of what has been handed in. So:

1. **The committee has a pre-primary or pre-general report scheduled for this year** →
   it is on the ballot, and its next report comes from the election-year calendar.
2. **It has none, and this year's first pre-election report has already come due** →
   the state never scheduled one for it, so it is not on the ballot, and its next report
   is the year-end one due next February.
3. **It has none, and this year's first pre-election report is not due yet** → we say we
   do not know. Early in the year nobody has one, so having none proves nothing.
4. **The committee has closed** (the politician shut it down and filed a final report) →
   nothing further is due, which the page says outright rather than leaving blank.

Test 3 is the guard that matters. Without it, every committee would read
"not on the ballot" every January.

## The rules behind the calendars

The calendars print dates; these are the statute and Board rules that produce them. The
[data ingestion guide](../operations/public-record-refresh-status.md#report-schedule-at-a-glance)
summarizes them by filer type.

| Subject | Rule | Citation |
| --- | --- | --- |
| When a report may be public | The earliest a report may be public is 8 a.m. on the day after the day it was due. This is a limit on release, not proof that the Board has posted it | [Minnesota Statutes 10A.20 subd. 1b](https://www.revisor.mn.gov/statutes/cite/10A.20#stat.10A.20.1b) |
| Year-end report | Due January 31 each year; the Board moves it to the next business day when January 31 falls on a weekend. The 2026 year-end report is due February 1, 2027 and the 2027 year-end report January 31, 2028 | 10A.20 subd. 2(a); the Board's [2027 general disclosure calendar](https://cfb.mn.gov/pdf/calendars/2027_general_disclosure_calendar.pdf) |
| Election year, legislative and district court candidates | Reports 15 days before a primary and 10 days before a general election, only when the candidate's name is on that ballot | 10A.20 subd. 2(b), (f) |
| Election year, constitutional office and appellate court candidates | April 14, June 14, 15 days before the primary, 42 days and 10 days before the general election | 10A.20 subd. 2(e) |
| Election year, parties, caucuses, political committees and funds | The same 5 periodic reports, plus year-end | 10A.20 subd. 2(c) |
| Election year, other party units | 15 days before the primary and 10 days before the general election | 10A.20 subd. 2(d) |
| Special elections, legislative and district court | The principal campaign committee of a candidate for legislative or district court judicial office whose name is on the ballot that year files 7 days before a special primary, 7 days before a special general election and 10 days after the special election cycle | 10A.20 subd. 2(b) |
| Special elections, constitutional office | A constitutional office candidate whose name is on a special election ballot files the same 3 reports. The party, committee and fund schedules in subd. 2(c) and (d) name no special-election reports | 10A.20 subd. 2(e)(6) |
| Exemptions | The principal campaign committee of a candidate who did not file for office need not file the June 14 report, the report 15 days before the primary or the report 7 days before a special primary. The principal campaign committee of a candidate whose name will not be on the general election ballot need not file the report 42 days before the general election, the report 10 days before it or the report 7 days before a special general election | 10A.20 subd. 2(f) |
| Local elections in non-general years | Applies to a political committee, political fund or political party unit, including independent expenditure and ballot question committees and funds, that in a non-general year spends in aggregate more than $200 to influence the nomination or election of local candidates, to make independent expenditures for local candidates, or to promote or defeat a ballot question defined in section 10A.01 subd. 7 clauses (2), (3) or (4). In addition to its other reports it files April 14, June 14, a July report 15 days before the local primary (required whether or not the candidate or question is on a primary ballot or a primary is held), 42 days and 10 days before the local general election. The duty begins with the first report due after the period in which spending passes $200 | 10A.20 subd. 2a |
| Independent expenditure and ballot question committees and funds | Even year: April, June, July pre-primary, September, pre-general, year-end. 2026 dates: April 14, June 15, July 27, September 22, October 26, February 1, 2027. 2027 local-election dates once spending passes $200: April 14, June 14, July 26, September 21, October 25, January 31, 2028 | The Board's [independent expenditure and ballot question handbook](https://cfb.mn.gov/pdf/publications/handbooks/IE_BQ_handbook.pdf) |
| Large contribution notice, what and how much | Any loan, contribution or contributions received in the window below: from any one source to a political committee or political fund above $1,000; to an appellate court judicial candidate's principal campaign committee above $2,000; to a district court judge candidate's above $400; to a constitutional office or legislative candidate's above 50 percent of the election segment contribution limit for the office | 10A.20 subd. 5(a) |
| Large contribution notice, when | Contributions received between the last day covered by the last report before an election and the election. For 2026 that is July 21 to August 10 and October 20 to November 2 | 10A.20 subd. 5(a); the Board's handbook above |
| Large contribution notice, reporting deadline | The filer reports a loan or contribution in person or by electronic means sent by the end of the next business day after its receipt. It is also reported in the next required report | 10A.20 subd. 5(b), (c) |
| Large contribution notice, posting deadline | The Board posts the notice on its website by the end of the next business day after it receives it | 10A.20 subd. 5(d) |
| Large contribution notice, exclusions | The notice requirement does not apply in a primary to a candidate unopposed in the primary or to a ballot question political committee or fund, or in a general election to a candidate whose name is not on the general election ballot. It does not apply to a ballot question or independent expenditure committee or fund that has not met the registration threshold of section 10A.14 subd. 1a; if a contribution that would be subject to it triggers that registration, registration and the notice both apply | 10A.20 subd. 5(d), (e) |
| Which donors are named | [Grounded-answer rule 12](../../.claude/rules/grounded-answers.md) owns the threshold wording | 10A.20 subd. 3(c) |

A notice has 2 deadlines for 2 different parties: the filer's reporting deadline and the
Board's posting deadline. Both fall at the end of the next business day after receipt.

## What we still cannot say, on purpose

- **Whether a report is late.** We can often tell, but not reliably in older years, and
  telling a reader a politician missed a deadline is the most damaging thing this
  surface could get wrong. So we do not claim it at all.
- **Whether a candidate who lost the primary still owes the October report.** They do
  not — the calendar says so in print — but no record we hold says who lost. So the
  page shows the October date **together with the printed sentence** that candidates who
  lost the primary do not need to file it. Hiding the date would misinform the many who
  advanced; stating it flatly would invent a deadline for the few who did not.
- **A date for a candidate in a special election.** They file a whole separate series of
  reports on their own timetable, which we have not established, so they read as
  unknown.
- **A date for a candidate for governor, attorney general, or an appeals court.** Those
  seats are on a fifth calendar we have not typed in. Their committees read as unknown
  rather than borrowing the legislative dates.
- **What a committee with no activity owes.** None of the 4 calendars says. If we ever
  need that, it has to come from the law itself, cited there.

## What was measured, on 12 August 2026

Against the live copy of the state's records:

- **200** sitting legislators.
- **198** of their committees carry the Board's own "currently in office" marker for a
  House or Senate seat. Of those: **159 on the 2026 ballot**, **38 not on it**, **1
  closed**, and **0 we could not place**.
- **194 of the 200** members match to one of those committees by district and surname.
  The other **6** do not, and that is the name-matching failing rather than anything
  missing from the schedule work.
- **0** of those matches has yet been checked by a person, which is the one thing left
  before a real name can appear beside a real committee's dates
  ([#1354](https://github.com/alethical-org/alethical/issues/1354)). Until then this
  answers per committee registration number, which needs nobody's confirmation.

Counts are what we measured on that day, not promises about what the source will hold
next time.
