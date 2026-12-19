# Campaign Finance System Design

Status: approved design, not yet built

*How Minnesota campaign-finance records enter Alethical and how they may be displayed. The
policy decision that allows this work is [#1269](https://github.com/alethical-org/alethical/issues/1269);
the boundaries it set are in `docs/product-onboarding/product-scope.md` § "Not built yet —
ingestion" and § "Not built yet — source-backed public influence records". The plain-language
version of the plan, for people who do not read design docs, is
[`docs/product-onboarding/campaign-finance-roadmap.md`](../product-onboarding/campaign-finance-roadmap.md).*

**Net:** Fetch Minnesota's official campaign-finance downloads whole, store each fetch as a
dated snapshot, and publish the newest snapshot that passes its checks by replacing the
previous one entirely. Never merge new rows into old ones. Show what the filings record;
never assert that one payment caused another action.

**Scope: money filed with the Minnesota Campaign Finance and Public Disclosure Board, and nothing
else.** Minnesota state races, Minnesota candidates, Minnesota committees and party units. Money
filed with any other agency is out of scope, is not read, is not stored, and is not named anywhere —
not in a page, a filter, a chip, an empty state, a search placeholder, a roadmap line, or a
"coming soon". A surface says what this record **is**; it never lists what it is not, because naming
an absence advertises a thing we do not have (`.claude/rules/grounded-answers.md` rule 2, never
advertise what you can't answer, and rule 6, copy claims match shipped capability). Decision of
12 Aug 2026, tightening an earlier "deferred" framing that had begun to read as a promise.

---

## Who edits this document

**1 task owns this file. Other tasks send findings instead of editing.**
Adopted on 11 Aug 2026 after concurrent edits produced decisions based on
superseded text. The incidents included a database-storage recommendation
after Supabase Storage had been selected, and a display rule contradicted by
already available measurements.

- **The owner** is the task **2611 Close TV ad records design gaps**, in the worktree
  `.claude/worktrees/tv-ad-records-design-gaps-0ce312` on branch
  `claude/tv-ad-records-design-gaps-0ce312`, for §10 (where the TV ad records decisions live)
  in [issue 2611](https://github.com/alethical-org/alethical/issues/2611).
  The task **money** (`01a0ab28-d848-7890-9741-70e5ff7027fd`) explicitly disclaims ownership
  of this file and owns the separate selected-tab treatment.
  - The previous claim named the task **Committees** (`01a0ab8e-ab12-7fa2-80ff-c2b6f042fcd9`)
    on branch `codex/committee-empty-year`, for
    [issue 2274](https://github.com/alethical-org/alethical/issues/2274). That issue is closed,
    the branch is gone and the task is in no live list on 14 Oct 2026, which is what permits
    this handover.
  - The previous claim named `.claude/worktrees/zealous-curie-c0f954` on branch
    `claude/legislator-money-tab-review-6bf9e7`, appointed 12 Sep 2026. That worktree now
    holds `claude/tab-order-consult-only`. Its decisions came from
    [#2140](https://github.com/alethical-org/alethical/issues/2140) and are written up in §2.4
    (what each element of the money tab reads) and in §7 as "The legislator money tab, redrawn".
  - The previous claim named the session working in the worktree
    `alethical-wt-feat/recheck-money-figures-when-a-release-publishes`, appointed 2 Sep 2026.
    That worktree is absent from `git worktree list` and the session is in no live list on
    12 Sep 2026, which is what permits this handover. Its work came from
    [#1922](https://github.com/alethical-org/alethical/issues/1922) and is written up in §4.1
    as the cycle's fifth step and in §9.9 as "A verdict speaks only for the release it was made
    about".
  - The previous claim named the session working in the worktree
    `alethical-wt-claude/board-summary-party-unit-line-1836`, appointed 1 Sep 2026. Neither
    that worktree nor that session exists as of 2 Sep 2026, which is what permits this
    handover. Its measurements came from
    [#1836](https://github.com/alethical-org/alethical/issues/1836) and are written up in §9.1
    as "One of those 5 contributor-type labels is shorter than the line it names".
  - The claim before that named the session `nervous-booth-d2e68e-13`, working in the worktree
    `.claude/worktrees/nervous-booth-d2e68e`, appointed 31 Aug 2026. It is in no live session
    list as of 1 Sep 2026, which is what permits this handover. Its measurements came from
    [#1670](https://github.com/alethical-org/alethical/issues/1670) and are written up in §9.6
    as "The received date is now stored" and in §9.4 as the sixth response shape.
  - **The pen had been stuck rather than held, and clearing that is why this claim exists.**
    The rule below treats an open pull request against this file as the pen being held, and
    draft [PR #1335](https://github.com/alethical-org/alethical/pull/1335) held it from
    11 Aug to 31 Aug. In those 3 weeks it sent 3 separate pieces of work somewhere other than
    here: [#1661](https://github.com/alethical-org/alethical/issues/1661)'s §9.7/§7/§2.1/§2.3
    wording, which is still unlanded; [PR #1768](https://github.com/alethical-org/alethical/pull/1768)'s
    party-unit findings, written into `backend-api-system-design.md` instead; and this
    issue's, posted as a comment on that draft. It was marked ready and merged on
    31 Aug 2026, which is what freed the pen. **The flaw the episode exposes is real and is
    not fixed here:** the rule has no tie-break between "an open pull request holds the pen"
    and "the named owner session is gone", and a parked draft is nobody mid-sentence.
  - The previous claim named the session `distracted-lewin-868f0b-ae` in the worktree
    `.claude/worktrees/distracted-lewin-868f0b`, appointed 28 Aug 2026. It is in no live
    session list as of 31 Aug 2026, which is what permits this handover. Its measurement came
    from [#1663](https://github.com/alethical-org/alethical/issues/1663) and is written up in
    §7 as "A person's committees are never added together".
  - The previous claim named the worktree `.claude/worktrees/clever-mclaren-6c4785` (the campaign
    finance assessment and design-review session), appointed 19 Aug 2026. It is in no live session
    list as of 28 Aug 2026, which is what triggered this handover. Its content came from the
    signed-reports decision of 18 Aug 2026, landed as
    [PR #1659](https://github.com/alethical-org/alethical/pull/1659) and amended by
    [PR #1665](https://github.com/alethical-org/alethical/pull/1665), written up here as §7.1.
  - The claim before that named the worktree `.claude/worktrees/elastic-jemison-ced6bb`, appointed
    18 Aug 2026 by way of [PR #1417](https://github.com/alethical-org/alethical/pull/1417). That
    session confirmed in writing that it published nothing, discarded its in-progress edit, and
    stopped, so the claim lapsed. The session briefed to pick it up
    (`.claude/worktrees/nifty-mendel-9aaf82`) is explicitly paused and declined ownership.
    Both are recorded because a lapsed claim that nobody narrates is how this file ends up with two
    editors who each believe the other is gone.
  - **Why a worktree and not a title.** The rule asks for a title copied verbatim from the live
    task list, and a session cannot read its own title from inside itself — the list it can see
    excludes it. A guessed title is one nobody can find in that list. A worktree path and a
    branch are things the session can actually verify and another session can actually find, so
    that is what is recorded. **If you hold the pen and can read your own title, use it**; fall
    back to your worktree only if you cannot.
  - The previous claim named the session `1328 Finish the campaign finance loader`
    (`e8c5a620-e1d7-417c-ac06-8273a0b416f3`), appointed on 13 Aug 2026. It is in no live
    task list as of 18 Aug 2026, which is what triggered the handover.
- **The pen passes; it never lapses (13 Aug 2026).** The original handover rule required escalation
  when the named session was gone, and that is exactly what went wrong: `design IA` finished
  and 4 measured corrections then sat in issue comments where no builder reads them, including a
  wrong number in this file that others were budgeting against. So **if the named session is not in
  your live list, you may take the pen**: name yourself here in the same commit as your edit, and
  say which issue the measurement came from. One editor at a time is the point; a specific person
  is not.
- **Two sessions can both find the owner gone, and git is what catches it.** Naming yourself in
  the same commit as your edit is not bookkeeping; it is the reason the race is safe. Both claims
  rewrite the owner bullet above, so the second one to reach `main` gets a conflict on that line
  rather than a silent merge, and has to re-read this section before it can land. **So if you hit
  that conflict, treat it as the other session holding the pen**: take their claim, re-check that
  your measurement still contradicts what the file now says, and send it to them as a comment on
  your issue. Do not resolve the conflict in your own favour — that is the collision this section
  exists to prevent, arriving through the handover instead of around it.
  - **That guard fired the same day it was written, and worked.** 18 Aug 2026: 2 sessions claimed
    the pen within 18 minutes, [PR #1643](https://github.com/alethical-org/alethical/pull/1643) and
    [PR #1644](https://github.com/alethical-org/alethical/pull/1644). #1643 merged first, #1644 hit
    the conflict, took #1643's claim, and landed its own 3 findings with the ownership bullet
    **byte-for-byte identical** to `main`'s. Nobody arbitrated. Recorded because a rule nobody has
    watched work is the kind that gets quietly dropped.
  - **The re-check half is not bookkeeping either, and it is the half that saves the document.**
    The same day, [PR #1649](https://github.com/alethical-org/alethical/pull/1649) hit the conflict
    and followed this clause literally. Re-checking its measurements against what the file now said,
    it found **3 of its 4 findings already in `main`**, and — the part worth the paragraph — **2 of
    its own numbers were the worse ones**: it had a filer's donors in "45 states" where `main`
    correctly had **34 states and territories**, and "the same 11 payroll donors" where `main`
    correctly had **9 of the 11**. Resolving that conflict in its own favour would have **overwritten
    2 corrections with 2 errors**, silently, in a document later sessions treat as settled. It landed
    at a third of its original size instead. So the instruction to take the other session's claim is
    not politeness about who gets credit; it is what stops a merge from moving the document
    backwards.
- **Ask about the file, not about the sessions. Before you write anything, check whether a pull
  request is already changing it.** The guard above catches a simultaneous claim, but only at merge
  time, by which point the loser has already written an edit it must throw away. Two commands, 10
  seconds:

  ```bash
  gh pr list --search "campaign-finance-system-design.md" --state open
  gh pr list --state open --json number,headRefName,files \
    --jq '.[]|select(.files[].path=="docs/architecture/campaign-finance-system-design.md")|.number'
  ```

  The first is a **text search and over-reports** — it matches any pull request that merely mentions
  the filename. The second is exact, on files actually changed. Run the cheap one, and confirm a hit
  with the second. Over-reporting is the safe direction here: a false hit costs you one `gh pr view`.

  **If a pull request is changing this file, treat that as the pen being held** — the same answer
  this section already gives for a live owner: send your wording as a comment on that pull request
  rather than opening a second one. **A merged claim is the owner; an open one is an owner
  mid-sentence**, and no task list can see the difference.

  **Why it is the file and not the sessions**, measured 18 Aug 2026, when **5 pull requests changed
  this file inside 1 hour** and a 6th had been sitting open for a week:

  - **2 were a genuine simultaneous claim**, [#1643](https://github.com/alethical-org/alethical/pull/1643)
    and [#1644](https://github.com/alethical-org/alethical/pull/1644), and git caught them. See the
    sub-bullet above.
  - **1 arrived 1 minute 53 seconds too late to know.**
    [PR #1649](https://github.com/alethical-org/alethical/pull/1649) opened right after #1643 merged
    and claimed the pen from an owner that merge had just replaced. Its branch predated the merge by
    minutes and nothing it could read said so. Not a session ignoring the rule: a session following
    it exactly.
  - **1 could not have been caught by this check at all, which is why it is a backstop and not
    the first line of defence.** [PR #1649](https://github.com/alethical-org/alethical/pull/1649)
    began from a measurement published in an issue comment, before #1644 existed, so no scan for
    open pull requests against this file would have found it at the time it started. **The check
    that would have prevented it is noticing 2 sessions working the same issue**: run
    `gh issue view <n> --comments` and look at who is already measuring what, before you write up
    a finding you read there. This bullet's scan catches the collision; the issue check prevents
    the duplicated work.

    **And contact is not the missing piece, which is the part worth knowing.** That session did
    message the session named in the issue's own title before writing anything, and the duplicated
    work happened anyway, because the wording it had read was landed by a **third** session while
    both were still holding it. So "message the other session" is necessary and not sufficient: a
    finding published in a comment can be picked up by anyone, and only the file itself records who
    is actually changing it. A previous version of this bullet asserted that a session had written
    up a comment's measurement without speaking to anyone; that was relayed second-hand, its
    evidence collapsed on re-checking, and it is replaced rather than quietly dropped.
  - **1 was a week-old draft** ([#1335](https://github.com/alethical-org/alethical/pull/1335)) that
    nobody in that hour's traffic mentioned, because nobody was looking at the file.

  The check earned itself 3 times in the 15 minutes after it was written: it found 2 open pull
  requests nobody had mentioned, it caught a misattribution of #1652 to the wrong session, and it
  caught an instruction to rescope #1649 onto wording #1652 had already taken — which would have
  produced the exact duplicate that instruction was meant to prevent. None of the 3 was found by
  sessions talking to each other ([#1651](https://github.com/alethical-org/alethical/issues/1651)).
- **Why one editor still, with this much concurrency.** 41 worktrees in this repo carried a commit
  within the last few hours when this was checked (13 Aug 2026), against the 3 sessions whose
  collision produced the rule. The case for it is stronger than when it was written, which is why
  the fix above is a handover and not a relaxation.
- **If you are another session:** post your measurement or recommendation as a comment on the
  issue you are working, then message the owner. Do not open a pull request against this file.
- **Send the wording you would have written**, not just the finding. The owner lands it and
  attributes the measurement to your issue, so nothing waits on a rewrite and the document
  keeps one voice.
- **This is about the document, not about your work.** Nobody needs permission to measure
  something, change code, or decide inside their own issue. What routes through one editor is
  the text here, because this file is what later sessions treat as settled.

---

## 1. Why this design, in one paragraph

A prior implementation was built on Base44 and previously served alethicalfinance.com.
It is worth knowing what went wrong there,
because two of its failures shaped every decision below. Its importer checked only the first
1,000 stored records when looking for an existing match and never compared incoming rows
against each other, so **241,258 of its 954,188 money rows repeat another row's fingerprint**.
Separately it discarded fields the source actually provides: **half its rows carry no date**
even though the state's own download dates every row. Both failures come from the same root,
which is merging rows one at a time into a growing table using a key reconstructed from the
row's own contents. This design removes that root rather than defending against it.

Full findings, measured from that system's exported data and code:
`docs/research/base44-campaign-finance-findings.md`.

---

## 2. Sources

All Minnesota sources are free, need no key, and publish as CSV.

### 2.1 Campaign finance

Landing page: `https://cfb.mn.gov/reports-and-data/self-help/data-downloads/campaign-finance/`

**Resolve the download link from that page on every run.** Each file sits behind a
`?download=<number>` link. Those numbers were stable across the days we tested and on both
of the Board's hostnames, but a saved number that silently starts pointing at a different
file is a worse failure than one that breaks loudly, and the page costs one request to read.

**The number is signed, and all 3 of the numbers we want are negative** — the contributions
"All" file is `?download=-2113865252`. A `download=(\d+)` pattern drops the minus sign and
resolves a different address, so match `-?\d+`. Every link on the page is an
`<a class="csvFile">` inside a table whose first cell is the filer category and whose
`<h1>` names the dataset, so resolve on those two labels rather than on position.

The page offers 23 files: 3 datasets across 8 filer categories (7 for independent
expenditures, which has no candidates file). **The 3 "All" files contain every row of the
other 20**, so fetch 3 files, not 23. Re-verified 11 Aug 2026 by downloading all 23 and
comparing parsed rows as duplicate-preserving multisets, in both directions: every row of
every category file appears in its "All" file at the same multiplicity, every header matches,
and no "All" row is absent from the union of its categories.

| dataset | rows on 11 Aug 2026 | columns | bytes | covers |
|---|---|---|---|---|
| Itemized contributions received over $200 | 583,152 | 15 | 82.6 MB | 2015 to present |
| Itemized general expenditures and contributions made over $200 | 377,860 | 18 | 67.1 MB | 2015 to present |
| Itemized independent expenditures over $200 | 41,130 | 19 | 9.1 MB | 2015 to present |

Columns on the contributions file: recipient registration number, recipient, recipient type,
recipient subtype, amount, receipt date, year, contributor, contributor registration number,
contributor type, receipt type, in-kind flag, in-kind description, contributor zip,
contributor employer.

Three things that file **does not** have, each of which changes the design:

- **No record identifier.** The state publishes no per-transaction id, which is why §4 keys
  on the snapshot rather than on the row.
- **No city or state**, only a zip, and 9,007 zips are shorter than five characters. Store
  zips as text. (Most of those have lost a leading zero; that a given short value did is an
  inference, not something the file states.)
- **No small-donor detail.** See §2.3.

**And one thing it has that the name does not suggest: rows that are not contributions.** The
`Receipt type` column carries 4 values, and 6,809 of the 583,152 rows on 11 Aug 2026 (1.2%) are
`Miscellaneous`, `Miscellaneous Income` or `Loan Payable` rather than `Contribution`. The filing
reports those on separate schedules and §9.1's route reports them as separate lines, outside the
contribution totals. **Filter to `Receipt type = 'Contribution'` before comparing anything against
a reported contribution figure.** Measured across every sitting legislator's 2025 year-end report:
including them makes our itemized sum disagree with the filing on 19 of 202 legislator-years, and
filtering brings that to 3. Senator Lindsey Port's committee (18466) is the plain case: a $5,000
row typed `Miscellaneous` with contributor type `Self` is a loan from the candidate to her own
committee, carried on the filing as `Schedule A2 - LP`.

**Two things about the expenditures file, both of which change what a comparison means.** First,
**the `Amount` column is the filing's *total*, not its *paid* column.** A filing prints paid, unpaid,
in-kind and total for every row. Measured on filer 17709, where they differ: the filing's paid column
sums to $10,062.18 and its total column to $9,956.91, and only the total matches our 108 rows
exactly. Comparing against the paid column produces false mismatches in both directions, 28 of each
on that filer alone. Second, **`Type` has 6 values and a candidate and a party unit use different
ones for the same thing.** Across all years: `General Expenditure` 148,735, `Campaign Expenditure`
129,237, `Contribution` 61,840, `Non-Campaign Disbursement` 35,844, `Ballot Question Expenditure`
1,274, `Other Disbursement` 930. In 2025 candidate committees filed 6,781 rows typed
`Campaign Expenditure` and **none** typed `General Expenditure`; party units filed 7,524 the other
way round. **So filtering on either label alone silently drops a whole filer kind** — the same shape
of trap as the `Receipt type` rule below.

**A filing's money out is split across 2 downloads, and reading only 1 of them reports a
shortfall that is not there.** What a committee spent for or against a named candidate is
itemized on its own schedules — `B3A - IE`, and the local and Hennepin County variants, all
ending in `IE` — and Minnesota publishes those in the **independent-expenditures** download
rather than the expenditures one. The 2 files are all but disjoint: across 2024 to 2026 the
independent file holds 9,473 rows and only **20 of them**, worth $85,997.96, also appear in
the expenditures file at the same filer, year, date, amount and vendor. So a comparison
against every money-out schedule a filing prints, reading only `cf_expenditure_row`, reports
every dollar of independent spending as missing. **Read against the right table each
schedule reconciles**: HRCC (20010) prints "Total of itemized 725,879.43" on its 2025
`B1 - EXP` against 414 expenditure rows summing to $725,879.43, and "Total of itemized
25,140.32" on its `B3A - IE` against 4 independent rows summing to $25,140.32. Read the
first schedule against the first table alone and HRCC looks $21,940.32 short, which is
exactly the hole [#1386](https://github.com/alethical-org/alethical/issues/1386) reported
and §9.9 withdraws. **The trap is rare per filer and common per population**: only 114
filers have an independent-expenditure row at all for 2024 to 2026, so a check covering a
handful of committees can miss it entirely, while one covering the population meets it
often — and every hit reads as a committee whose own filing names money we do not hold,
which is the direction that misstates a named committee.

**And the $200 rule works on money out exactly as it does on money in: on the yearly total
paid to one recipient, never on the size of a payment.** 42,010 of the 96,886 expenditure
rows for 2024 to 2026 are individually $200.00 or less, and 157,153 of the 377,974 rows
across every year the file covers. So no surface may say the payments file holds only
payments over $200. This is the money-out twin of the naming-threshold rule in
`.claude/rules/grounded-answers.md` rule 12, and it breaks the same way: the plausible
misreading is a test on the payment when the statute tests the recipient's year.

**The download does not reliably carry amendments, on both sides of the ledger.** Where an amendment
changed a filing's rows, the bulk file still holds the set from before it. Confirmed on money out as
well as money in: filer 17709's outgoing rows match amendment 0 exactly at 108 rows and $9,956.91,
and fall 14 rows short of amendments 1 and 2, which is the same behaviour its incoming rows showed.
For contributions specifically: Measured on 3 filers on 11 Aug
2026, against amendments received between 27 March and 25 July 2026: our rows match the **original**
filing exactly for HRCC (20010; 743 rows, $1,488,168.08) and for filer 19043 (35 rows, $14,250.00),
and match it but for one extra row for filer 17709. It surfaces rarely because most amendments leave
contributions alone: 85 of 202 sitting-legislator 2025 year-ends are amended and 82 still reconcile
against the latest version.

**And the export handles the two versions inconsistently rather than lagging in one direction:
sometimes it keeps only the superseded set, sometimes it keeps both and adds them together.** Filer
19202's 2025 year-end itemizes $15,970.00 as originally filed and $16,428.84 as amended; we hold
$32,398.84, which is the sum. The rows are what prove it: the report names 21 donors giving once
each, and the download holds 45 rows in which 20 of them appear twice at the same date and amount,
while the 21st — the $458.84 the amendment added — appears once. In the same snapshot filer 30654's
2024 year-end shows the opposite, our $369,540.80 matching the original exactly against an effective
$269,421.32. **Because the file carries no record identifier, a doubled contribution is
indistinguishable from two real ones**, so this can only be caught by comparing against the filing,
never by inspecting the rows. Exact duplicate rows alone prove nothing: the file holds 6,751
duplicate groups worth $3,254,977.07, and filer 41297 has 1,848 of them in 2025 while reconciling to
the cent.

**For some funds the download carries only the donors with a Minnesota address, and the filed report
names every donor.** Measured on 5 committee-years, where our rows equal the report's
Minnesota-address subset to the cent and the shortfall equals its out-of-state subset to the cent:
filer 41170's 2025 report itemizes $1,608,868.72 across 1,256 donors in 34 states and territories
(2 of them, DC and PR, are not states), of whom 32 carry
a Minnesota address totalling $41,700.00, which is exactly the 152 rows we hold; the same filer's
2024 ($48,725.00 against $1,685,424.56), filer 41349's 2025 and 2024 ($24,705.00 against
$807,330.51; $19,765.00 against $720,836.37) and filer 41122's 2025 ($19,005.00 against
$1,154,418.63) behave identically. **This is not how the file behaves generally**, so it can never be
assumed or corrected for: 117,959 of its 583,152 rows carry a non-Minnesota zip, and filers 41297,
41262 and 40877 each reconcile to the cent with their out-of-state donors present ($160,666.92,
$120,320.00 and $11,341.54 of them). **It is decided per filer-year and it changes**: filer 41122's
2023 report itemizes $421,015.00, all of it from donors outside Minnesota, and the download holds
every dollar; from 2024 its out-of-state rows stop. It is not the filing software either, since
41122 and 41297 both file on NGP 8. What decides it is not observable from anything the Board
publishes.

**The download skips a filer's entire year, including years inside the span it otherwise covers for
that filer.** Filer 40825 has rows every year from 2015 to 2024 and in 2026 — 9 of the 11 donors
its 2025 report names appear under that committee in other years, one of them in 11 separate
years — and none for 2025, against a report naming $9,963.50; filer 20471 has the same
shape, and its one 2025 donor's name appears nowhere in the 583,152 rows; filer 19244 has 2026 only,
against a 2025 report naming $533,295.01, and that candidate's own $20,000 to her committee is in
the file under no recipient; filer 30331 has 2015, 2016 and 2022 only, against reports naming money
in 2024, 2025 and 2026. Filer 18488's absence across 2024 and 2025, which earlier work treated as a
case of its own, is this same shape. **A count of how often this happens cannot be read off the
file**, because a committee may genuinely receive nothing nameable in a year: 1,003 filer-years
across 463 committees sit inside a filer's own covered span with no rows, and only a comparison
against that year's filed report distinguishes the gaps from the quiet years. That comparison is
§9.4's check.

**That 1.2% is not evenly spread, and it is heaviest exactly where it matters most.** Share of
2025 rows that are not `Contribution`: candidate committees **0.36%**, committees and funds
**0.79%**, party units **6.57%**. So the filter is roughly 18 times more load-bearing for party
units and caucuses than for candidates — the filers whose money reaches candidates, and whose
figures the roadmap calls the story. Anyone reading "1.2% of rows" and assuming it is spread
evenly will under-weight this rule for the filers it protects most.

**Nothing in the download tells you it arrived complete.** There is no `Content-Length`; the
response is `Transfer-Encoding: chunked`, and a `Range` request is ignored (HTTP 200, not
206), so a download cannot be resumed either. Worse, a download number that no longer
resolves returns **HTTP 200 with a 39 KB HTML error page** typed `application/octet-stream`.
So a wrong or stale link fails silently, and two content checks are what catch it: the first
line must equal the expected column header exactly, and the `Content-Disposition` filename
names the file (`All - Itemized Contributions Received Of Over $200 - Campaign Finance.csv`).

**The export is byte-unstable: the same data arrives in a different row order every time.** 3
downloads of the independent-expenditures file seconds apart on 11 Aug 2026 returned 3 different
sha256 hashes at an identical byte size (9,080,784) holding an identical duplicate-preserving
multiset of 41,130 records, with 35,905 of the 41,130 positions holding a different record; the
contributions file behaved the same way, 583,152 records with 511,066 positions differing. So a hash
of the response bytes identifies *the bytes we received* and can never answer *did the data change*.
Sameness is decided on an order-independent hash of the records — the per-record digests, sorted —
and §4.1's "an identical hash to the previous snapshot means nothing changed" refers to that hash,
never to the bytes.

**A server error is a retry, not a stale link.** The contributions download returned HTTP 500 on
one attempt on 11 Aug 2026 and succeeded on the next two from the same unchanged link. Re-resolve
and retry before concluding a link has moved; the content checks above are what distinguish a
genuinely wrong file from a bad minute.

**The files are not valid CSV, and the choice of parser changes the data.** The Board escapes
a double quote inside a quoted field with a **backslash**, which RFC 4180 does not allow:
`"Amazon.com, 1.5\" Micro Rod"`, `"\"The Light We Carry\" by Michelle Obama"`. In the
expenditures file the same two characters also appear where the backslash is literal trailing
data and the quote genuinely closes the field (`…Design services for mailers \",2024,…`), so
no mechanical rule can read both correctly. Measured on the 11 Aug 2026 files:

| parser setting | contributions | expenditures | independent |
|---|---|---|---|
| Python `csv` default | 583,152 rows, none ragged | 377,860 rows, none ragged | 41,130 rows |
| `strict=True` | **18 records rejected** | **17 records rejected** | no errors |
| `escapechar="\\"` | **200 rows damaged** | **392 damaged**, 38 still error | 16 damaged |
| substitute `\"` → `""` | 18 rows correctly recovered | **42 records destroyed** | no change |

`escapechar` eats backslashes that are real data: `Self Employed\tMedical Practice` becomes
`Self EmployedtMedical Practice`. So **parse with the default reader and change nothing**: it
is the only setting that keeps every row in every file with every field in its correct column.
The cost is a stray backslash or trailing quote inside one free-text field (in-kind
description, purpose) on 36 contribution and 74 expenditure records; it never reaches a name,
amount, date, registration number or zip. Two consequences: a parse error can never be the
truncation guard (§4.3's count and size bands are all there is), and the count of affected
records is recorded per snapshot so a change in the Board's export shows up as a number rather
than as silent corruption.

**Amounts carry four decimal places** (`250.0000`), and four expenditure rows are finer than a
cent, so a two-decimal column would round real money. The independent-expenditures file prints
two decimals and sometimes omits the integer part (`.51`).

**`Year` is a separate claim from the date, not a copy of it.** It disagrees with its row's own
date year on 234 contribution and 468 expenditure rows, so both are stored. What the field
means beyond that is not established here.

#### Which figures a name spelling can move, and which it cannot

A contributor's name in this file is typed by the filer, so one donor can appear under two
spellings and any figure that groups rows by name inherits that. **The useful question is not
whether a figure groups across entities. Almost all of them do. It is what the grouping is
for:**

> **A cross-entity figure is exposed to how an entity is identified when the grouping
> attributes or ranks. It is nearly immune when the grouping counts, or tests a threshold.**

That is a prediction, not a caution: it says where to look, and the mechanism for each class
says why.

- **Attribute or rank** — merging two spellings changes *which* entity is largest and *what
  total is printed beside its name*. The change is outright, and it lands on a named party.
- **Test a threshold** — merging only flips a group that was sitting on the boundary, and
  almost none are. The great majority clear it or miss it by a wide margin.
- **Count distinct values** — merging can only ever shrink the count, never reorder anything,
  and only by the number of genuine duplicate spellings.

**Measured on four published figures, 28 Aug 2026** ([#1802](https://github.com/alethical-org/alethical/issues/1802)).
Every one was re-run under name-as-filed, case-and-whitespace-normalised name, and registration
number where the file carries one:

| published figure | class | moves by |
|---|---|---|
| "both-sides PACs": 191 organisations, $36.4M (*The Money Only Goes One Way*) | attribute + rank | **187 and $39.8M** by registration number |
| top 5 lobbying principals and the 3,056 count (same piece) | attribute + rank | **0**, to the cent — see §2.2 |
| 334,234 of 337,888 small payments in a group summing over $200 (*What the records name*) | threshold | **6 rows in 334,255**, 0.002% |
| 699 and 551 distinct names giving to the 2 house caucuses in 2024 (*Why nobody can follow a dollar*) | distinct count | **0 and 1** |

**The lobbying result is the one that looks like a counter-example and is not.** It attributes
and ranks, so the rule predicts exposure, and it moves 0 — because that file carries no
duplicate name to merge. Across all 3,184 principals and all 12 years, no registration number
holds more than one filed name and no name holds more than one number (§2.2). The Board
attaches one name to one entity it registered; a contributor name is typed. So the rule
predicts the exposure and the file removes it, which are two different facts.

**The consequence, and it is the opposite of the obvious one: the contributions download is not
uniformly dangerous. It is dangerous where we name somebody or put them in order.** "The
contributions file is the risky one" is the wrong lesson and would send the next reader
checking figures that cannot move while missing the ones that can.

**Guide 2 and guide 5 are measured and neither moves, so nobody need re-run them.** Both were
computed against a copy of the contributions download holding 583,218 rows, 66 more than the
583,152 in the release those guides were written from. They agree rather than matching
byte-for-byte, which is the stronger evidence: guide 2's `$200 or less` population is +21 on
the newer copy and its in-group figure is +21 with it, and the remainder is **3,654 on both**.
Guide 2's largest mover is not identity at all — using the receipt date's year instead of the
`Year` column moves 33 rows, five times what any identity rule does.

### 2.2 Lobbying

Landing page: `https://cfb.mn.gov/reports-and-data/self-help/data-downloads/lobbying/`

Principal expenditures, plus lobbyist and lobbying-entity registration. Minnesota publishes
the lobbyist-to-client relationships here that the retired system was almost entirely missing
(it held 63 relationships for 1,709 lobbyists).

**The principal-expenditures file is loaded and held, since 31 Aug 2026
([#1862](https://github.com/alethical-org/alethical/issues/1862)).**
`alethical/pipeline/lobbying_expenditures.py` snapshots it under §4's
snapshot-and-replace pattern — its own pipeline rather than a 4th slot in
`cf_release`, because lobbying lives on a different landing page with an annual
rhythm (reports due 15 March) and `cf_release`'s 3-named-columns shape deliberately
cannot grow a slot. One snapshot is the release; `lobbying_expenditure_current` names
the live one, and `scripts/recompute_lobbying_published_figures.py` recomputes the
published figures from it. On the 31 Aug 2026 load the piece's figures reproduce to
the dollar: $886,298,059.00 across 3,056 entity IDs, report years 2015–2025, and the
same 5 largest spenders. Holding no loaded records never meant the figures could not be
verified: [#1687](https://github.com/alethical-org/alethical/issues/1687) had recorded them as
unreproducible 3 times, and they were checked directly against the bulk file on
27 Aug 2026 ([#1802](https://github.com/alethical-org/alethical/issues/1802)). The
lobbyist and lobbying-entity registration lists on the same landing page are still
**not** loaded; they belong to the later lobbying design work, which needs them
before any lobbying page ships.

Three more source facts, measured 31 Aug 2026 while building the loader:

- **48 of the 17,842 rows carry no amounts at all** — every one of the 6 money cells
  blank, never a partial blank. Blank is "not reported" and lands as NULL;
  `.0000` is the file's explicit zero (`.claude/rules/grounded-answers.md` rule 12,
  missing versus zero). The blank rows change no totals.
- **2 downloads a minute apart returned byte-identical files**, unlike §2.1's
  shuffling exports. The loader still decides "did the data change" on the record-set
  hash, because 2 fetches of 1 file are not a property of the source.
- **LF line endings, no byte-order mark, 0 backslash bytes, 0 negative amounts, and
  nothing finer than 4 decimals** — where the §2.1 files are CRLF and carry both
  backslash-escaped quotes and negative amounts. The 1:1 name-to-id mapping also
  holds across all years including 2014, not only the 2015–2025 window measured
  above.

**The principal expenditures file, measured 27 Aug 2026** (17,842 rows, 1.5 MB, resolved from the
landing page under its **Principal expenditures** heading, row "Principal expenditures - 2009 -
Present"). Nine columns: Principal, Entity ID, Report Year, then PUC / Legislative /
Administrative / MGU / General lobbying amounts, then Total spent.

- **`Report Year` is the calendar year the money was spent, not the year the report was filed**,
  and reading it that way makes 3 things agree that otherwise look like the Board contradicting
  itself. The Board's [Lobbying Handbook](https://cfb.mn.gov/pdf/publications/handbooks/lobbyist_handbook.pdf)
  says it 4 separate times: a principal files by 15 March each year for "the amount spent by the
  principal in the preceding calendar year", and "prior calendar year" again for legislative,
  administrative and Public Utilities Commission lobbying. So the file's newest `Report Year` is
  2025 while the Board's own coverage runs through the report **due 16 March 2026**, which is that
  2025 report; if the column held filing years the newest row would read 2026.
- **So the title is counting a different thing, not lying.** The download is titled
  "2009 - Present" and described on its page as "2015 - Present", and it holds report years
  **2014 through 2025**. Under year-spent those are consistent: spending from calendar 2014
  onward is exactly the filings made from March 2015 onward, so the description names filing
  years while the column names spending years. **This bullet said "its title misstates its own
  coverage" until 28 Aug 2026**, which was the reading before the handbook was checked; the
  correction came out of establishing whether *The Money Only Goes One Way*'s "from 2015 through
  2025" describes a spending window ([#1802](https://github.com/alethical-org/alethical/issues/1802)).
  It does. Nothing about the 11-year total changes; what changes is that a reader of this section
  is no longer told the Board mislabelled a file it labelled correctly.
- **`Total spent` is exactly the sum of the 5 type columns on every row**, largest disagreement
  $0.00. So a total carries no ambiguity about which lobbying types are in scope: all 5 always are.
- **One row per principal per year, with 0 duplicate (Entity ID, Report Year) pairs**, so nothing
  double counts. Across 2015–2025 every Entity ID carries exactly one principal name and every name
  exactly one Entity ID, so no filer is split across identities in that window.
- **The 4-way type split begins in 2024. One filer used the new columns in 2023, and 1 filer is
  not a transition year.** 2014–2022 carry only PUC and General, with 0 rows in the Legislative
  or MGU columns. 2023 has exactly **1 row** in each: M A Mortenson Co, $4,000.00 legislative and
  $30,000.00 MGU, **$34,000.00 of that year's $98,464,489.00, or 0.03%**, against 1,282 of its
  1,610 rows still reporting through General. From 2024 the General column is empty and 1,295 rows
  carry a Legislative figure. So no figure before 2024 can be broken out by lobbying type in
  practice, and a reader told 2023 is "partially split" would look for a split that 1 filer made.
  Corrected 28 Aug 2026 from a version of this bullet that read "begins in 2023, not 2024" and
  called 2023 a partial transition year: both halves are true of the 2 rows they were measured on
  and false of the year, which is `.claude/rules/workflow.md` rule 5's one-instance-is-not-a-count
  in its own habitat.
- **The Board publishes no multi-year and no all-principals total.** Any cross-year figure is the
  reader's own arithmetic on its rows, and a published one says so, per
  `.claude/rules/grounded-answers.md` rule 13.

**The bulk file is not the same extract as the Board's on-screen list**, so do not treat one's
coverage as the other's. Its interactive *Historical spending by principals on lobbying activities*
list, at
`https://cfb.mn.gov/reports-and-data/searches-and-lists/other-reports-and-lists/current-lists/#/principal-historical-spending/all/`,
is recorded in [#1808](https://github.com/alethical-org/alethical/pull/1808) as covering **2007**
onward, where the bulk file measured above starts at 2014. That list is where a reader looks up one
principal; the bulk file is the only address from which a multi-year or all-principals figure can be
reproduced. Its own coverage has not been measured here: it is client-rendered and paginated, so
reading it costs many requests.

**Two reader-facing viewer addresses are dead and answer HTTP 200** with a page reading "This page
is not available": `/reports-and-data/viewers/lobbying/principal/` and
`/reports-and-data/viewers/lobbying/lobbyist/`, both singular. The working tools are the
**Lobbying Organizations Search Tool** at `/reports-and-data/viewers/lobbying/lobbying-organizations/`
and the **Lobbyist Search Tool** at `/reports-and-data/viewers/lobbying/lobbyists/`, plural. This is
§2.1's soft-failure shape again, so confirm a lobbying address by reading its rendered page and
never by its status code.

### 2.3 Filed reports, and the $200 rule

**The threshold is on a donor's cumulative giving within the calendar year, not on each
payment.** The statute is Minnesota Statutes [10A.20 subd. 3(c)](https://www.revisor.mn.gov/statutes/cite/10A.20),
which itemizes each contributor whose gifts "in aggregate within the year exceed $200 for
legislative or statewide candidates or more than $500 for ballot questions". 327,759 of the
583,152 contribution rows are individually under $200, the smallest being one cent: those are
later payments from donors who had already crossed the threshold. What the bulk files
genuinely cannot contain is money from donors who **never** crossed it. That appears only as
a single summary line on the filed report.

**So no surface may say that gifts of $200 or less are never named.** More than half the
itemized rows are gifts of $200 or less, and saying otherwise tells a reader that a named
$50 payment cannot exist when 327,759 of them do.

**And the yearly-total version of the same absolute is false too, which this section itself
got wrong until 27 Aug 2026.** It prescribed "donors who gave $200 or less in total for the
year are never named", and 6 shipped strings copied that sentence
([#1755](https://github.com/alethical-org/alethical/issues/1755)). The threshold is a floor on
who a committee **must** name, and the paragraph 3 below this one measured the disproof at the
time this sentence was written: filer 18135's 2026 pre-general itemizes 215 donors at or under
$200 and reconciles to the cent without excluding them. So the claim a page may make is
"donors who gave $200 or less in total for the year **need not** be named", and where there is
room for the reason, "a committee may name a smaller donor but does not have to".
**Mind the boundary in shorter labels too.** The statute says *exceed*, so a donor whose yearly
total is exactly $200.00 is never named and belongs in the unnamed bucket. A row label reads
"donors who gave $200 or less for the year", never "donors under $200" — that phrasing shipped
into a design prompt from this session on 11 Aug 2026 and had to be corrected on the screen.
A caption covering the whole record says *candidates*, because ballot-question committees
sit at $500. This is written down because the wrong version was drafted for a real screen
(Aug 2026) by someone reading the paragraph above, which stated the aggregate rule correctly
but never gave the period or the wording to use.

**On a report that covers part of a year, the threshold is reached as of that report's cut-off date,
so the report and the bulk file name different sets of donors.** A donor whose giving passes $200
only in October is not itemized on a report closing on 31 March, and that same donor's March payments
*are* in the bulk file, because the file carries the whole year's itemization decision. So bounding
our rows to the filing's period — which §9.4's check does — is necessary and **not sufficient**: the
two figures still count different populations, and the difference is a definitional artefact rather
than either publication being wrong. Measured on the live release 18 Aug 2026
([#1496](https://github.com/alethical-org/alethical/issues/1496)): of the 76 committee-years whose
figures disagree, **37 are mid-year reports where we hold more than the filing itemizes, $172,186.96
in total**, and excluding donors whose in-period giving is $200 or less closes **$158,606.52 of that,
92.1%**, reproducing the filing exactly to the cent on **20 of the 37**. Filer 19218's 2026
pre-primary is the clean case: $8,787.00 apart, of which $6,587.00 sits with 59 donors under the
threshold at 31 March, among them one at $194.00 whose year total is $304.00.

**It cannot be turned into a rule we apply, because whether a committee names a sub-threshold donor
anyway is the committee's own choice.** The statute sets a floor on who *must* be named and permits
naming more. Filer 18135's 2026 pre-general itemizes 215 donors at or under $200 in the period,
$10,136.05 of them, and reconciles to the cent **without** the exclusion; filer 18336's 2026
pre-primary over-corrects by $9,713.50 **with** it. Against the 1,186 mid-year committee-years that
currently reconcile, the exclusion is a no-op on 1,185 — every donor is already over the threshold —
so the ambiguity is narrow and real rather than widespread. The consequence for §7 is that a mid-year
"we hold more" difference must not be published as Minnesota's two publications disagreeing, which is
[#1647](https://github.com/alethical-org/alethical/issues/1647).

**Settled 28 Aug 2026: a part-year committee-year reconciles on _either_ reading, and the
loser of each rejected option is recorded here rather than in the issue.** §9.4's check asks
for the plain in-period sum first and, only where that fails and only on a report whose
cut-off falls before the end of its filing year, also asks for that sum less the donors the
report need not name. Either figure matching the filing clears the check. On the live release
(contributions snapshot `8dc821e4`, published 12 Aug 2026) that **fixes 20 committee-years,
breaks 0, and leaves 27 mid-year differences standing** — 17 where we hold more and 10 where
the filing names more.

Three properties make this safe rather than merely convenient, and each is a reason one of the
alternatives lost:

- **It cannot break a committee-year that already reconciles**, because the plain comparison is
  tried first and wins. That is why *excluding sub-threshold donors outright* was rejected: it
  fixes the same 20 and **breaks filer 18135's 2026 pre-general**, the committee-year measured 3
  paragraphs above as reconciling to the cent *with* its 215 sub-threshold donors present. It
  also re-derives a population rule Minnesota never published.
- **It cannot rescue a shortfall**, because dropping donors only makes our figure smaller, so a
  filing already naming more than we hold moves further away. Filers 41170, 41122, 41349 and
  41412 are $3.7M short between them and stay short; this is a structural property of the
  arithmetic, not a threshold that happens to miss them.
- **It applies only where the two populations can legitimately differ.** Read off the cut-off
  date rather than the Board's report-type code, because the date is the fact and the code is a
  label for it. Applying it at year end, where the download's itemization decision and the
  report's are the same decision, would tidy away real findings; that is why *leaving it alone*
  also lost, but only after this boundary was drawn — with the boundary, the option that fixes
  nothing has no remaining argument.

**A donor is their contributor registration number where the file carries one and their name
otherwise.** 1,103 registration numbers carry more than one spelling of their own name, so
grouping on the name alone would split one organisation's giving into several smaller totals and
could drop a donor the filing did name. Both groupings return the same verdict for all 3,561
committee-years on that snapshot that hold both figures and a cut-off, so this is the defensible
reading rather than a change in the answer.

**The stored `ours_itemized` stays the unfiltered in-period sum**, because what our copy holds is
a fact and rule 12 nets no figure away. The second reading appears only in the verdict's `reason`,
which states which of the two readings agreed — an agreement reached the second way is a different
fact from the two figures simply matching, and a row that did not say so would be unauditable.

**What the 27 survivors are, measured the same day, because a residual difference is a finding and
not a leftover.** 9 of the 17 "we hold more" cases have every in-period donor already above the
threshold, so the reading is a no-op on them and their differences ($50.00 to $239.00) are
unexplained. 8 move and do not close: filer 19369's 2026 pre-primary falls from $126,657.82 to
$273.00, and filer 18336's would **over-correct** from $3,590.50 short to $9,713.50 long, so
neither reading matches and it correctly keeps standing. The 10 "filing names more" cases are a
different question and are untouched by design.

**The unnamed money is a single line on the filing, and the Board says so in its own words.**
Its candidate handbook: "Contributions from donors who have given $200 or less, in total,
should be added together and listed as a lump sum on the committee report to the Board." That
lump sum is the figure §9.5 recovers.

**But a handbook quote is only as good as the revision date printed beside it, because the
Board overwrites each handbook in place at one permanent address.** There is no archive and no
versioned filename: `https://cfb.mn.gov/pdf/publications/handbooks/PTU_handbook.pdf` served a
copy whose own line read "Last Revised 3/7/2022" on the morning of 27 Aug 2026 and a copy
reading "Last Revised 8/22/2026" that evening, with the server's `Last-Modified` header giving
27 Aug 2026 21:08:40 GMT. The revision moved text as well as dates: the contributions-schedule
walkthrough that carried the form line "Contributions from donors who each gave $200 or less"
and the instruction "Do not list the donors separately" is not in the served copy any more, and
2 sentences in a piece published that same day quote it
([#1798](https://github.com/alethical-org/alethical/issues/1798)). So quote a handbook with the
revision date it printed when it was read, keep the statute as the home for anything
load-bearing, and re-read a handbook quote before relying on it rather than trusting a date
recorded earlier. The other 3 handbooks were unchanged on the same check: candidate 30 Apr
2026, political committee and fund 15 Jun 2026, independent expenditure and ballot question
11 Jul 2023.

So a candidate's true total is: the itemized payments, **plus** a non-itemized figure that
exists only in the report. A page showing only the sum of visible rows understates the truth —
by 36.5% of what sitting legislators raised in 2024 and 41.3% in 2025, measured in §9.5.

**§9 establishes where those official totals come from and how to fetch them.** Filed reports
also live on the Board's report viewer and as PDFs, though most PDFs older than 2023 are not
served (§9.4). **Never rebuild payment rows out of a PDF for any period the bulk files already
cover** — that is what the retired system did, and it is where its errors came from.

### 2.4 What each element of the money tab reads

The redesigned Campaign money tab on a legislator's profile
([#2140](https://github.com/alethical-org/alethical/issues/2140)) and the payments-under-one-name
page at `/money/payments` ([#2141](https://github.com/alethical-org/alethical/issues/2141)) draw
only from the sources in §2.1 and §9. This table says which, so a reviewer can test any element
against the file it comes from rather than against the screen.

| Element | Source | Table | Years held | What gates it | What it never does |
|---|---|---|---|---|---|
| Official total, money in | totals route, 1 request per committee per 2-year segment (§9.1) | `cf_filing_figure` | 2024 to 2026; 2022 and 2023 added by [#2142](https://github.com/alethical-org/alethical/issues/2142) | structural check: a coverage end inside the labelled year | print for a year with no coverage end inside it |
| Named total, money in | bulk contributions file (§2.1) | `cf_contribution_row` | 2015 to 2026 | `receipt_type = 'Contribution'` | count loans or miscellaneous income as donations |
| Unnamed figure | official cash total minus named cash (§9.5) | `cf_stated_split` verdict | 2024 to 2026 | the stated-split check agrees | clamp a negative result or print before the check passes |
| Donor-kind chart | bulk contributions file, `contrib_type` per row, cash only | `cf_contribution_row` | 2015 to 2026 | full chart only where the split is shown; named-only chart where no official total exists; no chart where the sources disagree | divide anything but the official cash total, or count names on the unnamed slice |
| Donor tabs and rows | bulk contributions file, grouped by exact printed name | `cf_contribution_row` | 2015 to 2026 | every page fetched before any count or total prints | merge 2 spellings, drop a repeated row, or call a name a donor |
| Expenditures tab | bulk expenditures file; `Amount` is the filing's total column (§2.1) | `cf_expenditure_row` | 2015 to 2026 | complete fetch | add into money in |
| Official spending total | totals route | `cf_filing_figure` | 2024 to 2026; 2022 and 2023 by #2142 | structural check only; the spending check gates the comparison note beside it | hide because the spending check is unproved |
| Outside spending | bulk independent-expenditures file | `cf_independent_expenditure_row` | 2015 to 2026 | the selected year and the confirmed committees; grouped by spender registration number ([#2143](https://github.com/alethical-org/alethical/issues/2143)) | add into the committee's money, or net For against Against |
| Mix by year | bulk contributions file, named cash per year | `cf_contribution_row` | 2015 to 2026 | all 12 years fetched before it draws | include unnamed money |
| Period stamp | totals route coverage end; filing calendar start (§9.6) | `cf_filing`, calendars | 2024 to 2026 | a served coverage end | assume 1 January, or print for a names-only year |
| Filing-schedule sentence | report catalogue (§9.6) and the 2026 calendars | `cf_filing_report` | catalogue 2009 to 2026 | a next-report date where the Board serves one | guess a date |
| Confirmation block | the person-checked committee link (§5.1) | `legislator_campaign_committee` | no year | a stored decision | render a proposal as a link |
| `/money/search` payment names | [Exact names per payment file](../operations/name-search-offline-benchmark.md#public-search-decision) | `cf_identity_name_summary` with original rows as fallback | Each file’s coverage | Published file and name counts checked separately | Merge spellings or add payments across files |
| `/money/payments` rows | the 3 bulk files, matched on the exact printed name | the 3 row tables | 2015 to 2026 | complete fetch, 250 per page | total across committees or merge spellings |
| Refund program card | not loaded; the Board publishes yearly PDF summaries for 2015 and 2017 to 2025 ([#2147](https://github.com/alethical-org/alethical/issues/2147)) | none | none | | |

---

## 3. Three record types, never confused

| type | what it is | example |
|---|---|---|
| **Report** | A filing, with its period, its version, and a link to the source document | RPM 2025 year-end, Amendment #2 |
| **Payment** | One itemized transaction inside a period | $500 from a named donor on 4 Mar 2025 |
| **Reported figure** | An official total or subtotal stated on a filing | "Total contributions received: $862,214.83" |

**A reported figure is never stored as a payment.** The retired system stored non-itemized
summary lines as if they were transactions, which is how a $1.06 "donation" with no donor
appeared in its data. A summary belongs to its report.

---

## 4. Ingestion: snapshot and replace

This is the one place campaign finance departs from every other source in the pipeline. Bills,
legislators and votes are fetched per record and updated in place. Campaign finance fetches
whole files and replaces whole sets.

### 4.1 The cycle

1. **Fetch** the current link for each file from the landing page, then download it.
2. **Store the file whole** as a dated snapshot with a content hash. An identical **record-set**
   hash to the previous snapshot means nothing changed; stop. Not the byte hash, which differs on
   every download because the export shuffles its rows (§2.1). One body is kept per distinct record
   set rather than per download, and every download is still recorded in `cf_fetch_observation` with
   its own byte hash, so 7 to 10 GB a year of reshuffled duplicates is not stored to preserve
   information that is already held.

   **This step has no facility to use yet, and `SourceArtifact` is not one.** Never write
   "through the existing `SourceArtifact` retention path": `SourceArtifact` does not retain
   bodies. `storage_path` is a synthetic string
   (`minnesota-live/{digest}`, `alethical/pipeline/minnesota.py`), nothing ever writes bytes
   there, and the repo has no object storage of any kind. The repo says so itself —
   `scripts/repair_companion_links.py` explains that a companion link could not be repaired
   because "`source_artifact` keeps a path and a hash, not the XML body". So §4.3's promise to
   retain a failed download for diagnosis needs a real store, and building one is part of this
   work rather than a thing to reuse. Note also that the existing `content_hash` helper hashes
   *decoded text*; raw-file identity must hash the response bytes.

   `docs/architecture/layer-1-source-ingestion-system-design.md` Stage 2 already requires an
   "immutable object storage path" for raw artifacts, and
   `docs/product-onboarding/product-scope.md` lists object storage for raw artifacts, so this
   is an unbuilt requirement rather than a new one. **§4.5 settles where these files live**;
   the general facility for every other source is
   [#1346](https://github.com/alethical-org/alethical/issues/1346).
3. **Validate** (§4.3). A snapshot that fails is kept for diagnosis and never published.
4. **Publish** by replacing the previous published set entirely. The same transaction
   writes each loaded file's money-graph summary (`cf_graph_money_summary`, §11) and the
   Confirm identities queue's per-name totals (`cf_identity_name_summary`, with a
   completion marker per file and kind), so the pointer never names a file whose
   summary is half-built; pruning a file's rows removes its summaries with them.

   **The reader's half of that contract, in one place.** A request resolves one release id and uses
   it for all 3 datasets, because re-resolving per query can hand back a mixed set: each statement
   sees the newest committed state. And an id held longer than one further publish resolves to no
   rows (§4.5 keeps one spare generation, not more), so re-resolve rather than caching one.
5. **Re-check** the money in and the money out against the release just published, and wait for
   both ([#1922](https://github.com/alethical-org/alethical/issues/1922)). Every verdict either
   check writes is keyed to the snapshot it judged, so publishing retires all of them at once and
   every committee page reverts to saying nobody compared its figures — §9.9 measures that. Both
   checks read the *published* release, so this is the earliest either of them can run and there
   is no version of it that holds a release back until it has been checked. What the step
   guarantees instead is that the window closes and that a check which cannot run says so: a
   banner and a non-zero exit from `scripts/load_campaign_finance.py`, never a quiet completion,
   and never an earlier release's verdict carried forward. Money in runs first, because it fetches
   a filing the Board has not served us before and keeps it (§4.5) while money out reads filings
   back out of that same store, so this order is what lets money out see a filing that appeared
   since the last sweep. **Both checks read that store first and ask the Board only for a filing
   version we do not already hold** ([#1937](https://github.com/alethical-org/alethical/issues/1937)):
   measured on production 3 September 2026, 3,643 of the 3,647 committee-years money in asked the
   Board about for 2024 to 2026 were documents already in the store. Budget about 42 minutes for 3
   filing years, roughly 21 each. The 21 for money out is measured; the money-in figure is an
   estimate from it, on the reasoning that the 2 now do the same work over the same documents, and
   the next publish is what turns it into a measurement (§9.9).

**The cycle runs daily, unattended (23 Sep 2026,
[#2344](https://github.com/alethical-org/alethical/issues/2344), D3).**
`.github/workflows/campaign-money-refresh.yml` runs `scripts/refresh_campaign_finance.py`
at 15:30 UTC, after 8 a.m. Central, which is when Minnesota Statutes 10A.20 subd. 1b
makes a report public the day after it is due. One run-wide lease in the database is taken
by every publication route, scheduled, hand-started or laptop, including both hand-run
loader scripts, above the 2 short publish locks, so 2 starts at once produce 1 run. The
lease is a row in `cf_refresh_state` (key `full_run_lease`: owner token, purpose,
`acquired_at`, `expires_at`), taken or renewed in 1 `INSERT ... ON CONFLICT DO UPDATE`
statement that succeeds only when the existing lease has expired or is already this
owner's, released only by its owner, and expiring after 6 hours (beyond the workflow's 5-hour stop) so a run that dies frees it
without a person. A row rather than `pg_try_advisory_lock` because production connects
through Supabase's pooler in transaction mode, where a session-level lock can be released
by, or left held on, a backend the run never sees again
([Supabase, transaction-mode limitations](https://supabase.com/docs/guides/database/connecting-to-postgres#transaction-mode-limitations)).
Right before each publish the run renews its lease; a lease taken by another owner
quarantines the set instead of publishing it. The order: retry any saved-page clearing,
then any money re-check, left unfinished last time, at most 1 re-check attempt per run and
only for a generation of data that is still live or has been replaced by a newer one; read
the 3 registered-filer lists and the 3 current-report lists and hash their content with row
order removed. On any change, on scheduled releases, or weekly regardless, refresh the totals for every supported
year, because a totals publication replaces the whole set and a 2-year run would erase 2022
to 2023. During an outage of any current-report list, check all filer reports on the daily run
if at least 23 hours have passed since the last successful full check. This allows for startup
variation. Keep the list failure visible and leave its previous comparison value intact.
Download the 3 payment files, which serve no size, date or change marker, and
publish each complete file after its own checks pass; after any publish clear the saved pages, run both
re-checks and clear again once their verdicts are live, each unfinished step leaving its
own marker (`clearing_pending`, `recheck_pending`) that only its success removes.
Both obligations are written in the same transaction as the live source pointer,
including stored-set publication, exact filer-year restoration and rollback. No
external clearing happens in that transaction. A stop immediately after commit,
during pruning, or during clearing therefore leaves durable retry work. A rollback
of the transaction removes both the pointer change and its obligations. Manual totals publication uses the same markers; the next
payments command or shared refresh finishes the checks even when payment bytes are
unchanged. Manual payment publication uses that same path and attempts the owed checks
once, for the live source generation. A successful subset-year check clears affected
saved pages but leaves the full re-check obligation until all supported years from
2022 through the current year have been checked. A list is
recorded as handled (`cf_refresh_state`) only after the work succeeded, and a list that
could not be read, or came back in the wrong shape, is never recorded: the run reports it
as incomplete while the payments half still runs. The first scheduled run finds no marker
from the one-off hand runs and is handed none: it fetches the totals once under the weekly
rule (about 54 minutes, 6,444 requests), records the 6 hashes only after that succeeds, and
every later run compares. A quarantine keeps the previous set live, keeps the bytes and
the printed reasons, and exits non-zero; the printed summary says which payments release
and which totals snapshot are live at the end and whether this run published each, and the
GitHub issue the run files quotes that summary rather than asserting anything itself.
Freshness, wherever stated: payments checked daily; totals refreshed on list change and
weekly, or daily during report-list outages. Unread lists stay flagged.

The publication checks cover every supported year from 2022 through the current year;
replacing a source hash makes older supported verdicts stale too. Failed totals and
payment stages record explicit published counts, so a refusal cannot imply that an
unrelated stage published nothing. Header-only or empty contribution downloads are an
incomplete source read, never evidence that every confirmed committee identity is wrong.

Periodic notice and disclosure-statement refreshes may use `--refresh-existing` to
re-read PDFs at unchanged addresses. Identical bytes keep the original copy date;
changed bytes are retained under their new hash while earlier raw files remain kept.
A statement's reviewed reading is usable only while its reviewed hash matches the
current PDF. Changed scans wait for review and do not supply old donor names or amounts.
Routine catalogue scans include all filer kinds so candidate and party-unit amendment
markers are included. Notices and statement details remain separate from campaign totals.


**Each checked payment file updates independently.**
Contributions, general expenditures and independent expenditures each replace their
complete accepted file after that file passes its own checks. A held replacement keeps
the previous file and its date; it does not block another file that passes. No row merging,
automatic deduplication or unexplained-loss exception follows from this approval. The
collector keeps an immutable 3-slot manifest, so a request still resolves 1 consistent
release. [Issue 2504](https://github.com/alethical-org/alethical/issues/2504) owns rollout
and live acceptance; [the implementation and consumer inventory](../implementation/independent-payment-files.md)
records its source, comparison and recovery checks.

Each release retains the exact accepted file identity, source-copy receipt and paired
totals snapshot for each of its 3 slots. A request resolves that release once, preserving
the consistent-view rule above. Each displayed section uses its own input's copy date;
a shared date is allowed only when its scope and dates agree. A slot's date means the
most recent complete, successful, validated read of the expected Board file whose parsed
`record_set_hash` matches its accepted records. Zero parsing errors and the retained read
receipt are required. Reordered source bytes do not imply changed records; first creation,
approval time and a rejected replacement do not renew the carried file's date.

Any comparison or derived figure must identify its exact input versions and prove
compatible reporting coverage. Otherwise it stays withheld. Pairing with totals,
verification results, pending rechecks and saved-page clearing follow the relevant file,
not the newest unrelated slot. Collection can finish with `--collect-only`, clearing
published pages promptly and retaining each owed comparison. `--recheck-limit 20
--recheck-seconds 120 --recheck-requests 10` then checks at most 20 exact committee-years
for 1 file per writer-lease turn, with request and elapsed-time caps. Paired files
take turns, even after a failed population read or another publication. Only the
turn order carries across changed inputs. Each file's durable cursor
binds the exact file, paired/current totals, supported years, ordered population and
reader code/dependency fingerprint. Each idempotent verdict commits before its cursor;
only the whole exact population completes the file. A new reader retires old proof on
both files; APIs and coverage withhold older-reader verdicts during a partial rerun.
A `pending` run-summary stage keeps recovery open without calling publication complete
proof. Exit 75 requests another bounded turn; an unpaired held file requests no PDFs
and remains pending with its reason. An incident remains open while any required file or
follow-up is unresolved. Replaying a rejected file changes neither its accepted rows nor
their date. Rollback restores all slot identities, dates and pairings exactly; pruning
keeps every file still named by the live or rollback release.

Acceptance includes mixed-date and held-file cases across committee and legislator
pages, races, the money landing page, search groups, outside spending, lobbying evidence,
large-contribution comparisons, TV-ad links, leadership metrics, register counts,
homepage facts, exports and source-dependent research notices. Inventory every consumer
that reads multiple files; test its compatibility check and source dates. A successful
file publication does not finish recovery until its required checks and public pages
are current. These conditions must pass before independent publication is enabled.

**The derived comparison is drawn only from a checked pair of generations.** The filed
totals (`cf_filing_snapshot`, pointed to by `cf_filing_current`) and the payment files
(`cf_release`, pointed to by `cf_current_release`) are 2 pipelines with 2 refresh days, and a
committee page's non-itemized figure is the one minus the other. A release records which
filings snapshot its rows were reconciled against when it published
(the contributions entry of `cf_release.file_manifest`; `cf_release.filing_snapshot_id`
on a legacy empty manifest), and the API withholds the subtraction, in its own split
state `generations_differ`, whenever the live filings snapshot is a different one
(`generations_differ` in `alethical/api/services/committee_finance.py`, asked before every
other comparison in `split_from_money_in`). Each source figure still travels with its own
date; only the remainder waits, and a release published before the figures existed carries
no pairing and keeps the split's other rules. Why: on 23 September 2026 the totals snapshot
refreshed while the payments release was still the 1 September one, and Restore Sanity's
2026 page derived $12,885,000 of "money with no donor named" from a $14,111,000 total through
15 September minus $1,226,000 of payments from a file that predates that report. The missing
donations are named in the newer payments file, which had not published yet, and rule 12
never presents unprocessed named donations as non-itemized ones
([issue 2344](https://github.com/alethical-org/alethical/issues/2344)). The payments
pipeline's own publish step refuses to publish rows whose filings snapshot stopped being the
live one while they were downloading (`alethical/pipeline/campaign_finance.py`); that catches a
filings run landing *during* a download, and this catches the ordinary case of one landing
*between* downloads, which a refusal cannot, because nothing is running.

### 4.2 Why replace rather than merge

The state publishes no transaction identifier, and two payments can legitimately be identical
— same donor, same day, same amount. So no key built from a row's contents can tell a genuine
repeat payment apart from a re-import of the same row. Merging therefore cannot be made
correct; it can only be made careful, which is what failed before.

**How common this is, measured on the 11 Aug 2026 downloads.** Counting rows whose every
parsed field matches another row's, a single official download contains **20,524 repeated
copies**: 9,322 across 6,464 groups in contributions, 10,041 across 6,975 in expenditures,
1,161 across 884 in independent expenditures. The largest group is the **same row 119 times**
— Republican Party of Minn, "Zachary, Wivoda", $30.00, 2019‑08‑31. Any key derived from row
contents would delete 20,524 rows the Board published.

Note what that does and does not establish. It proves the official file publishes repeated
rows; it does not prove each copy is a separate real-world payment, and nothing available to us
could tell the difference. That is the point: there is no trustworthy identity here, so the
rows are reproduced as published and a citation points at the row, rather than us deciding
which copies are real.

Replacement dissolves the problem. Re-running an unchanged file is a no-op because the hash
matches. A changed file produces a new snapshot that supersedes the old one whole. There is no
row-level merge, so there is no row-level duplicate.

Within a snapshot a row is identified by `(snapshot_id, row_number)`. That pair traces a
displayed figure back to a line in a specific downloaded file. It is **not** a durable identity
across snapshots, and nothing may depend on it as one.

### 4.3 Validation, before anything is published

A snapshot must pass all of these:

- Parses completely, with the expected columns present.
- Row count is within a sane band of the previous snapshot. A sudden collapse means a
  truncated download, which is the failure most likely to look like real data.
- No blank dates in a dataset that had none before.
- Reported totals reconcile: for a sample of committees, itemized payments plus the
  non-itemized figure equals the total on the filing. **A reconciliation that comes out
  negative is a failure, not a figure to clamp** — §9.5 measures how often that happens and why.
- Every registration number resolves to a known filer, or is reported as new.
- The totals service passes its own checks, which are stricter than these because it answers
  HTTP 200 to several kinds of failure. §9.3 lists them, and they stop a release rather than
  degrading it.

**A published year that loses more than the larger of 1% or 25 rows blocks publication, and
nothing about why the rows went changes that (23 Sep 2026,
[#2344](https://github.com/alethical-org/alethical/issues/2344)).** What the loader adds for a
person is a 3-bin table, printed with the failed check and stored with the quarantined snapshot:
every vanished row, compared on all of its stored fields with exact decimals and untrimmed
text, is either one of **fewer identical copies** (an identical row remains), a **possible
replacement** (an added row for the same committee, date and amount pairs with it, one to
one), or **unmatched**, with the unmatched dollars summed and the committees named. Measured on
2024 general spending on 23 Sep 2026: 44,505 published rows to 43,524, of which 777 fewer
identical copies, 3,763 possible replacements and 281 unmatched worth $671,898.10. The table is
an investigation aid and never a reason to publish. A blocked replacement publishes only through
a named exception recorded on the issue first: the exact record hashes, the exact failed check,
the affected committee-years, the evidence and the reader-facing treatment. **The exception is
narrower than the failure, and the code enforces the narrowing (Codex, 23 Sep 2026).** Naming the
3 record hashes (`--publish-hashes`) says which files were reviewed; each `--waive` names what was
reviewed about them as `dataset/check`, with the affected year for the row-loss check
(`expenditures/no_published_year_lost_rows:2024`) and the affected committee-year for the
reconciliation (`contributions/reported_totals_reconcile:30277/2022`), and `--decision` carries the
operator's words or the issue comment's address. A failed comparison the list does not cover, or a
second year or committee-year the list does not name, fails at the first validation and again
inside the publish lock, where the live release is also checked to be the one the waivers were
made against; a changed candidate hash never matches; structural checks stay unwaivable; a
scheduled run passes no waiver at all. The release notes record the candidate hashes, the release
and totals snapshot compared against, every waiver key, the decision text, every waived check
with its detail and affected committee-years, and the table. A release published with no hash
named, which is what the daily comparison does when every blocking check passes, carries a note
too: that it was published with no hash named, the candidate hashes, the release and totals
snapshot compared against, and every committee-year whose reconcile disagreement was carried
unchanged from that release. A passed check records a sentence that is true of a pass, never
the sentence written for its failure. The same shape governs the totals
loader (`--publish-hash`, `--publish-stored-hash`, `--waive check[:registration/year]`,
`--decision`), where a lost filer-year is waived by its exact pair and, once waived, is retained
rather than dropped (§4.4). **Granting the exception is the operator's own call once the evidence explains every failed guard (23 Sep 2026)**: the swap is reversible, the previous set is kept and 1 command restores it, so an explained guard is a judgement to record and act on, never a question to hand up. A guard nobody can explain from evidence is the one that waits for a person who can. **A committee-year a person
has waived on the published release, its split already withheld, is carried forward by the next
comparison rather than failed again**: the daily job's first run (24 Sep 2026) quarantined every
payments file on exactly the 6 committee-years waived the night before, and would have every day
until the Board's own figures moved. The check reads the published snapshot's recorded
committee-years, reports the carried ones without blocking, keeps them recorded so their split
stays withheld, and fails only a committee-year that list does not carry. **The waiver is a
ruling on 2 figures, not on a committee-year (Codex, 24 Sep 2026)**: the check records, per
committee-year, our itemized total and the filer's reported figure to the cent, and carries the
committee-year only while both are unchanged; if either moved, the disagreement is a new one and
blocks for its own named waiver exactly as a new committee-year does, with the old and new figures
printed side by side. A committee-year recorded without its figures is not carried either. A
scheduled run still invents no exception; it inherits the one a person recorded, by exact
committee-year and exact figures.

### 4.4 What survives replacement

Because the published set is rebuilt, nothing human may live on an imported row. Sort human
decisions into three kinds and never mix them:

- **Links between things with durable identifiers** survive normally. A candidate joins a
  legislator through the state registration number and Alethical's own legislator id. Both
  persist across snapshots.
- **A note about one specific payment** belongs to the snapshot it was written against and
  stays there. It must never silently reattach to a similar-looking row in the next download.
- **A correction meant to apply every time** becomes a written, tested rule in the importer,
  never a hidden edit to an official row.

**One imported thing does survive replacement, and it is the source's, not ours: a committee
the Board's current register no longer lists (23 Sep 2026,
[#2344](https://github.com/alethical-org/alethical/issues/2344)).** The register rebuilds from
the Board's 3 current lists on every run, and a terminated committee drops off those lists
rather than staying on them with a date: 15 published committees were absent from the lists on
23 Sep 2026 against our 12 Aug copy. Such a committee is **retained**: `publish_filings` copies
its register row, its catalogued reports, its figures and its report versions from the snapshot
that was live into the new one, unchanged. Two columns on `cf_filer` carry the rule.
`captured_at` is the day the Board answered about the filer, copied forward, so a retained
figure never reads as copied today. `retained_from_snapshot_id` names the snapshot whose run
captured it, copied forward, so `cf_filing.archive_line` still points into the archive holding
the response; it is also the one fact that marks a row as retained. Its termination date is the
one we held, else the Board's recent-terminations list (§9.7), else none, and a page with none
says the committee is no longer on the register as of the register's copy date and nothing
about why. The current-register count and the default `/money/committees` list exclude
retained filers; the committee's own page, search and every link to it keep working.
The shared `/api/v1/campaign-finance/committees` read offers explicit `status=not_listed`
and `status=all` filters for Alethical.AI's held-record directory; `open` and `terminated`
select listed rows without or with a termination date. An omitted status keeps the
current-register default. The filtered page total includes exactly its selected rows;
`register_total` and `by_kind` always describe the current register. Rows carry
`registration_status`, `registration_date`, `party`, `retained`, `captured_at` and
`retained_from_snapshot_id`. Missing source values stay null, a name never establishes
party, and a retained row is `not_listed` regardless of whether a termination date is
held. Directory `q` matches literal name or registration-number substrings; the general
money name search keeps its name-only contract. Neither read invents dates or amounts. Retention survives
any number of refreshes, because the copy always carries the original date and source. A
published filer-year whose filer left the register is therefore not "lost figures" to the
check in §4.3. A still-listed filer needs a separate check.

**Closing years stay available.** When the register and the same kind of committee’s
recent-termination list agree on a closure date that has arrived in Minnesota, an
explicitly unavailable response for that year keeps the last verified figures, their
original copy date and source. The snapshot records these pairs under
`closed_filer_years`. A missing request, unreadable response, wrong committee type,
disputed closure date or loss of another year does not qualify. All other checks
still apply. A new official figure replaces the retained copy.

Every required older filing must be copied. If one is missing, discard all candidate
rows and keep the previous publication. A new candidate is quarantined with
`all_required_years_retained` and the reason. Previously published archives keep
their original evidence.

The record-set hash includes the type of each termination list that supplied a date.
Otherwise conflicting evidence could reuse an older archive. Where termination
sources exist, the first run under this rule has a new hash even with identical
figures. An approval for an older hash does not carry over. Review the new
evidence before granting any new exception.

**A listed filer's committee-year the Board stops serving is kept too, by its exact pair, with
its own date (Codex, 23 Sep 2026).** Harding, Zac Gov Committee (19448) stayed registered with
its 2026 reports catalogued while the Board's figures route went from $400.00 of receipts through
31 Mar to "Data not available for 2026" between 12 Aug and 23 Sep 2026; the 23 Sep snapshot
published without it, and 54 committee-years in that snapshot carry a catalogued 2026 report and
no figures. §7's rule is that when the totals route fails we keep the last accepted figures and
their existing date. So the lost-figures check names each lost pair, an operator waives exactly
those pairs (`no_published_filer_year_lost_its_figures:19448/2026`), and `publish_filings` copies
the newest figures we hold for each waived pair into the new snapshot with `cf_filing.captured_at`
(the day they were read) and `cf_filing.retained_from_snapshot_id` (the snapshot whose archive
holds the response, which is where `archive_line` points). Provenance is per committee-year,
because one committee can carry a 2026 figure read on 12 Aug beside 2024 and 2025 figures read on
23 Sep, and a committee-wide date would misdate one of them; `filings_copied_at(db, registration,
year)` prints the row's own date. Legislator responses carry that exact date for
each displayed committee-year too. The legislator tab shares one date only when all
displayed committee dates match in Minnesota time; otherwise each committee carries
its own date beside its figures. An unknown date never borrows the snapshot's date,
and a withheld committee association never contributes a visible date. A retained pair the Board still serves nothing for is carried
forward on later refreshes without a new waiver and is never "lost" again; the moment the Board
serves figures, the fresh ones replace the copy. `--restore-filer-years 19448/2026 --decision ...`
is the one-time forward correction for a pair dropped before this existed: it copies the newest
held figures into the published snapshot under the publish lock, additive and reversible.

**A termination date names its source** (`cf_filer.termination_source`): `register` for a date
the Board's current list carried, `recent-terminations-list:<snapshot id>` for one read from the
recent-terminations list in the run whose archive holds that list (§9.7), so a date learned after
a committee left the register never appears supported by the older register row alone.

**A report document's filing date survives replacement.** `cf_filing_report.filed_date` is read
off the document by `scripts/backfill_campaign_finance_filed_dates.py` (#1670) and is a fact
about that document, so `publish_filings` carries it forward whenever the new catalogue lists
the same document (filer, year, type, name, period end and effective version); a changed
effective version is a different document and starts blank. Before this, 3,735 of 36,655 report
rows carried a date on 12 Aug 2026 and 37 of 37,214 after the 23 Sep refresh.

### 4.5 Where the downloaded files live, and for how long

**The Board publishes no archive, so our copy is the only record of what Minnesota published
on a given date.** The 23 download links never change; the file behind each one is replaced as
it grows. There is no dated URL, no "as of" parameter, and no way to ask for last week's
version. The contributions file held 583,120 rows on 10 August 2026 and 583,152 on 11 August.
So a file we fail to keep is not re-fetchable — asking again returns a different file.

That is what makes retention a correctness requirement rather than housekeeping: §4.2 traces a
displayed figure to `(snapshot_id, row_number)`, which resolves to a line in a specific
download, and it resolves to nothing if that download is gone.

**Primary store: a private Supabase Storage bucket** (`raw-source-files`), reached over the S3
protocol. Each body is written once under a content address (`campaign-finance/<dataset>/
<sha256>.csv.gz`), so nothing is ever overwritten and no version history is needed.

- Reached with **Storage-scoped S3 credentials**, not a service-role key. Those bypass row
  security *within* Storage but cannot touch the database, so a leak cannot reach any data.
  Env: `SUPABASE_STORAGE_S3_ENDPOINT`, `_REGION`, `_ACCESS_KEY_ID`, `_SECRET_ACCESS_KEY`.
- **Gzipped with `mtime=0`**, so compressing the same input twice produces identical bytes and
  an unchanged file can never look like a new one. 159 MB of CSV becomes 28 MB.
- Bodies exceed Supabase's 6 MB basic-upload recommendation (18.3 MB and 8.8 MB), so uploads go
  through the S3 multipart path. Measured 11 Aug 2026: 18.3 MB in 9 seconds, read back
  byte-identical, and the decompressed bytes hashed equal to the original file.
- **Upload and verify the object before writing the database row.** An orphaned object is
  recoverable; a row pointing at a missing object destroys the evidence it claims to have.
- Store both hashes (raw and compressed), both sizes, the compression method and the object key
  in Postgres. Hash the **response bytes**, never decoded text — the existing `content_hash`
  helper takes a string and must not be reused for file identity.

**Why not the database.** Our Supabase Pro plan includes 100 GB of file storage against 8 GB of
database disk, and production already uses about 3 GB of that 8. Keeping every dated file is
roughly 7 to 10 GB a year, which exceeds the database allowance within months while sitting
inside the file allowance for over a decade. Beyond the included amounts, files cost $0.0213
per GB against $0.125 for database disk. Large bodies in Postgres also ride along in every
backup and restore.

**Second copy: Cloudflare R2.** Supabase's own documentation is explicit that "database backups
do not include objects you store via the Storage API", so the bucket is not covered by anything
that protects the database. A free scheduled job mirrors each new object to R2 after it lands.
Cloudflare is already ours (`alethical.com`'s DNS, with a scoped token in the gitignored
`.env`), R2 includes 10 GB free then $0.015 per GB, and egress is free so a restore costs
nothing. Both stores speak S3, so the mirror is one copy step rather than a second integration.

**Which tables hold a stored body is read out of the schema, never listed in the job**
([#1501](https://github.com/alethical-org/alethical/issues/1501)). The job was written for
`cf_snapshot_body` and named it directly, and within a week 2 more tables held bodies:
`cf_filing_snapshot`'s totals archives (§9.3) had been passed over by the bucket walk with **0 of 2
rows recording it**, and §9.4's report documents were not being kept at all. Neither is a
mistake anybody made twice — both are what happens when covering a new kind of body depends on
somebody remembering the mirror exists.

So the work list is every mapped table carrying all 3 of `object_key`, `compressed_hash` and
`mirrored_at`. **That is the whole contract for a fourth kind of stored body**: name those 3
columns the same way and the daily job protects it from the day it ships. A table that gains an
`object_key` without the other two fails `alethical/tests/test_raw_file_mirror.py` by name,
because a body the job cannot see is the failure that reads as success.

**What is lost if both copies are lost, stated plainly.** Every parsed row and every file hash
live in Postgres and are covered by database backups, so no displayed figure disappears. What
disappears is the ability to show the source bytes behind a figure and to diagnose a
quarantined download. Today's files remain downloadable from the Board; what could never be
rebuilt is what the Board published on a past date.

**Retention: keep every successful body and every quarantined one, indefinitely.** Only
*parsed rows* are pruned — the checks in §4.3 compare against recorded measurements, not against
old rows. But a **superseded set keeps its rows until the publish after next**, one generation
rather than none, because a reader does need them briefly: a request resolves the live release in
one statement and asks for rows in the next, so deleting the previous set the instant a new one
lands returns zero rows to a request that started moments earlier, which a page renders as "this
committee has no payments" (`.claude/rules/grounded-answers.md` rule 12, missing versus zero). One
spare generation is **241 MB measured** ([#1328, loading the downloads as dated snapshots that
replace rather than merge](https://github.com/alethical-org/alethical/issues/1328), 13 Aug 2026,
summing the 3 row tables' live sets in production). An earlier 51 MB in this sentence counted one
dataset rather than the set. Pruning successful bodies to save space would give up exactly
the record this section exists to hold.

**Five kinds of body, one store, one retention rule.** The 3 bulk downloads
(`campaign-finance/<dataset>/<sha256>.csv.gz`), one archive per totals run
(`campaign-finance/filings/<sha256>.jsonl.gz`, §9.3), one object per report document
(`campaign-finance/report-document/<sha256>.pdf.gz`, §9.4), one object per version of every
source our published writing cites (`published-sources/<sha256>.<extension>.gz`, §4.6), and
the lobbying principal-expenditures download
(`lobbying/principal-expenditures/<sha256>.csv.gz`, §2.2 and #1862 — its prefix sits outside
`campaign-finance/` because lobbying disclosure is a different filing regime, and its body
columns fold onto `lobbying_expenditure_snapshot` the way `cf_filing_snapshot`'s do). All 5 are
content-addressed, gzipped
with `mtime=0` and `filename=""`, read back and hashed before the row that names them exists,
kept indefinitely, and never deleted from either store. Measured 18 August 2026, after the #1501
backfill: 3 download bodies (29 MB stored), 2 totals archives (19 MB stored), and 3,643 report
documents (386 MB stored; 411 MB as originally read — PDFs barely compress).

**An older report document is very much larger than a recent one, and any estimate that assumes one
average is out by an order of magnitude.** Re-measured 1 Sep 2026 **while
[#1886](https://github.com/alethical-org/alethical/issues/1886)'s 2022-2023 capture was still
running**, so every whole-store total here is a floor rather than a settled size: 3,898 documents and
618 MB as read at one reading, 4,009 and 725 MB an hour later. The completed years are stable and are
what matters:

| filing year | documents held | average size | total |
|---|---:|---:|---:|
| 2026 | 1,253 | **57 KB** | 73 MB |
| 2025 | 1,277 | 125 KB | 164 MB |
| 2024 | 1,113 | 153 KB | 175 MB |
| 2022 | *capture in flight* | *see below* | *see below* |

**The 2022 row is deliberately not a figure, because a mid-capture average is unstable and 4 readings
proved it.** Across #1886's run in progress: 830 KB over 171 documents, 794 KB over 255, 765 KB over
345, then **836 KB over 366** an hour later. It is not drifting in one direction; it moves with
whichever filers the run has happened to reach. Any single reading dropped into a cost paragraph would
be wrong by the time anyone budgeted against it, which is what this section is for.

**What is durable is the ratio: an older report document is roughly an order of magnitude larger than
a recent one**, near 14 times between 2022 and 2026 on every reading so far. That is the fact the
December repost pass needs. At the last reading here the store held 4,009 documents and 725 MB, up
from 3,643 and 411 MB on 18 August, with 2022 alone already past 300 MB — so 2022 will outweigh 2024,
2025 and 2026 combined. #1886's own estimate of 248 MB for that capture was built on the store's old
blended average and is out by roughly 7 times; that session projects about **1.84 GB** for the
finished capture, taking the store to roughly **2.25 GB**, and will post the settled average and total
on [#1886](https://github.com/alethical-org/alethical/issues/1886) when the capture and its Cloudflare
R2 mirror finish. **Take the figure from there, not from here.**

**Still free, and still worth writing down.** Supabase Storage includes 100 GB and R2 includes 10 GB,
so 2.25 GB is comfortable on both — but it is about a fifth of R2's free allowance, and §2.1's
December repost pass will add a comparable amount again, which is the point at which R2's included
tier stops being irrelevant. The 7-to-10 GB-a-year figure above covers the bulk downloads and does
not include report documents at all.

The fourth kind is the one that proves the contract above works. It ships with no edit to the
second-copy job at all: `published_source_copy` names `object_key`, `compressed_hash` and
`mirrored_at`, and that is the whole of what the job reads. Its prefix deliberately sits outside
`campaign-finance/` because what our published writing cites is not only campaign finance — 3 of
the 16 cited addresses are Minnesota statutes at revisor.mn.gov.

"Every body" means one per distinct set of records, not one per download. Because the export
shuffles (§2.1), keeping every download would store the same data repeatedly in a different order;
`cf_fetch_observation` keeps each download's own byte hash and size, so what Minnesota served on a
given date is still on the record. And a set whose rows were pruned is rebuilt **from the retained
body**, never from a fresh download: today's file holds the same records in a different order, so
renumbering from it would leave every `(snapshot_id, row_number)` citation pointing at a different
line of the file a reader is shown.

The general facility is [#1346](https://github.com/alethical-org/alethical/issues/1346): no
source in this repo retains bodies today, though `layer-1-source-ingestion-system-design.md`
Stage 2 and `product-scope.md` both require it. Campaign finance is the first source to do it,
and does it this way.

---

### 4.6 Our own copy of every source our published writing cites

**The promise a sources block makes is that a reader can go and look.** Minnesota can take
that away with nothing looking wrong, and did so twice on 27 August 2026:

- The Board replaced its *Political Party Unit Handbook* in place, at a permanent address with
  no archive and no versioned filename, **4 hours after** a guide quoting it posted. The served
  copy's own line moved from 7 March 2022 to 22 August 2026 and 2 quoted sentences were gone
  ([#1798](https://github.com/alethical-org/alethical/issues/1798)).
- The lobbying page behind our largest published figure, $886 million, started answering
  **HTTP 200** with a page whose only heading reads "This page is not available"
  ([#1802](https://github.com/alethical-org/alethical/issues/1802)). Its 2025 filing calendars
  had gone the same way at all 4 addresses, found by accident while checking something else.

So each cited document gets an object in the store above and a row in
`published_source_copy`, and a free weekly job re-reads every cited address and compares the
bytes (`.github/workflows/published-source-archive.yml`).

**One row per version, keyed on the address plus the sha256 of the bytes it served.** A
replaced document becomes a second row beside the first, so the copy a figure was published
from outlives the replacement. `object_key` is deliberately **not** unique on this table,
unlike on `cf_report_document`: 2 addresses may serve byte-identical documents, and the key is
a hash of the bytes, so sharing one object is honest.

**A plain byte comparison is quiet enough to be the test, and that was measured before it was
built.** All 18 addresses in the test set were fetched twice on 28 August 2026 and every one
returned byte-identical responses both times — no session id, no nonce, no rendering timestamp.
The bytes are also the only thing that catches #1798, where the address, the status code and the
page's own appearance were all unchanged and 2 sentences were gone. The honest residual risk: a
weekly cadence is 604,800 times longer than the gap those 2 fetches measured, so a page carrying
a daily-changing footer would report a change every Monday. The response is not to loosen the
test but to keep both versions and name what moved, because a document changing under a
published quotation is the thing we are watching for.

**A status code decides nothing, and a response that is not the document is never stored.**
An address ending `.pdf` that answers 200 with the site's HTML shell is reported as gone, and
so is a page whose title or headings carry the error wording §2.1 and §2.2 record. Storing
those bytes would make them the baseline, and the run after it would call the failure
"unchanged". Proved against 2 real addresses on 28 August 2026, both answering 200:
`https://cfb.mn.gov/pdf/calendars/2025_senate_house_district_court.pdf` served 30,085 bytes of
`text/html` and is reported gone; the 2026 equivalent served 172,586 bytes of `application/pdf`
and is the document.

**A client-rendered viewer is archived as what it served, which is not the data behind it.**
The 5 campaign-finance and lobbying viewers and the current-lists page each return 30 to 35 KB
of HTML shell and fetch their table separately, so the kept copy proves what that address served
and does not preserve the figures a reader would have seen. Keeping the shell still earns its
place: it is what catches the address turning into an error page, which is how 2 of them died.
Preserving the table itself needs each page's own data request, which is separate work and is
not done here. §9.3 is the one route where we do hold the underlying figures.

**What is not archived, and why.** 4 `github.com` addresses appear in the pieces' source files,
in comments addressed to the next builder rather than in anything a reader can click. They are
our own issues and pull requests, not a record we cite for a figure, and nothing a reader sees
depends on them.

**What a reader sees when our copy and Minnesota's disagree is not settled here.** That is a
product judgement, and it sits with the Alethical team on #1798. Nothing in this section adds a
reader-facing link to an archived copy.

---

## 5. Identity

**Registered filers join by registration number, never by name.** Candidates, committees,
funds and party units all carry one.

**Do not read the filer's kind off the number.** Never write that Minnesota routes them by
numeric range — 10000–19999 a candidate committee, 20000–29999 a party unit, 30000 and above a
political committee or fund. The source contradicts that. In the
11 Aug 2026 contributions download **4,672 rows carry a type that disagrees with their own
number's band**: 2,873 say `PTU` with a number of 30000 or above, and 1,799 say `PCF` with a
number in 20000–29999. The Libertarian Party of Minnesota is registration **40858** with type
`PTU`. So the file's type column is what to believe for that row, and the bands are a rough
hint at best. What a filer's settled classification is cannot be answered from the payment
files at all; that needs the Board's registered-filer directory, and §9.7 establishes the route
to it.

**People, employers and vendors have no identifier, and are never joined or split
automatically.** The retired system compared donor names exactly, so "Messinger, Alida" and
"Messinger, Alida R" were two different people. Loosening that into automatic matching trades
one wrong answer for another.

**What that rule costs, measured, because a surface has to be honest about it**
([#1331, making the names inside finance reports clickable in both
directions](https://github.com/alethical-org/alethical/issues/1331), 13 Aug 2026, against
production release `3f2bdf90`). Alida Messinger reaches 3 printed strings in the
same download: "Messinger, Alida" (121 payments to 39 committees), "Messinger, Alida R" (10 to
6) and "Messinger, Alida Rockefelle" (4 to 1). A page following the first shows 121 payments and
is silent about **$2,033,000** reachable under the other 2. So the rule is right and the silence
is not: a surface listing one string may not imply it is the whole of a person's giving. The same
file also holds "Messinger, William Frye" beside "Messinger, Wiiiam Frey", which is why the rule
holds anyway -- those 2 are indistinguishable from one misspelling and from 2 real people, and
nothing available to us settles which. Likely matches are surfaced for a person to confirm, and the
confirmed link is stored against the durable identifiers, not against a snapshot row.

A candidate joins an Alethical legislator only through a link a person has checked.

### 5.1 What counts as a confirmed match

Built in [#1354](https://github.com/alethical-org/alethical/issues/1354):
`alethical/pipeline/legislator_committee_match.py` proposes,
`scripts/review_legislator_campaign_committees.py` asks, and
`legislator_campaign_committee` holds what a person answered. Every measurement below is that
work's, taken against the 11 Aug 2026 itemized-contributions download.

**A confirmed match is a row a named person wrote, and nothing else is one.** No score, no
threshold and no agreement between rules ever produces a link. The proposer's output is a
question; the table holds the answer, with who answered, when, and the committee name they read.
Two things the database enforces rather than trusting code to: `reviewed_by` is `NOT NULL` with no
default, so a link nobody signed cannot exist; and a partial unique index makes a *confirmed*
registration number appear once in the whole table, so one person's money cannot be published
under two legislators' names. The same number may be **rejected** for several legislators, which
is what ruling out a shared surname looks like, and rejections are kept so the proposer stops
re-suggesting them and so "checked, not theirs" never reads as "nobody has looked".

**A confirmation can be taken back, and doing so stores when, why and who
([#1902](https://github.com/alethical-org/alethical/issues/1902)).** Until this landed the
decision was one of exactly 2 values and nothing could undo one; an undo by hand in the
database would have left the 2 pages carrying the confirmation reading as an account nobody
had ever checked, which is false in the one direction that matters. So there is a third
value, `withdrawn`, plus `withdrawn_at`, `withdrawal_reason` and `withdrawn_by`. The row is
kept and everything the confirmation recorded is left exactly as written; only the decision
moves. `scripts/review_legislator_campaign_committees.py withdraw --registration NNNNN`
is the route, it needs no contributions download because it decides about a row we already
hold, and it refuses a blank reason. So does the database
(`ck_legislator_campaign_committee_withdrawal_is_explained`), which is the guard that holds
for a caller that is not that script: a withdrawal nobody explained is the exact state this
work exists to prevent.

**A third enum value rather than a nullable withdrawal date beside an unchanged `confirmed`,
and the reason is reader safety rather than tidiness.** 6 queries select on
`decision = 'confirmed'` -- in `alethical/api/services/legislator_finance.py`,
`alethical/api/services/independent_spending.py`,
`alethical/api/services/campaign_finance_register.py`,
`alethical/pipeline/campaign_finance.py` and the review script itself -- and so does the
partial unique index. Moving the row's own decision takes it out of all 6 at once, and out
of any query written next year by someone who has never read this section; a flag beside an
unchanged `confirmed` would have needed every one of them found and edited, and one missed
is a withdrawn account still published under a person's name. The 2 costs are accepted and
real. `decision` alone does not say the row was once confirmed, though `withdrawn` can only ever
mean that, since only a confirmation is withdrawable. And Postgres cannot drop an enum
value, so the migration's downgrade recreates the type and **fails loudly** if any row holds
`withdrawn` -- which is the honest outcome, because turning such a row back into `confirmed`
would republish an account a person deliberately took back.

**What a withdrawal frees is the confirmed-number index, not the legislator-and-number
pair.** The same account can be confirmed to a **different** legislator afterwards, which is
the correction the January 2027 roster turn actually produces -- an account matched to the
wrong person. It cannot be re-confirmed to the *same* legislator through the tool, because
`uq_legislator_campaign_committee_legislator_registration` allows one row per pair whatever
its decision, so the withdrawn row is that pair's only row and the review flows read the
pair as answered. Undoing a **rejection** is a separate question, deliberately not built: it
has no unique index against it and nothing forces the shape of the answer.

**Nothing a reader sees says anything about a withdrawal yet, and that is a separate ruled
question.** What the profile does change is honest by construction rather than by copy: with
the confirmation withdrawn, `link_state` returns `reviewed_none_confirmed` rather than
`unconfirmed`, so the page says a person looked and confirmed nothing instead of saying
nobody has looked.

**The reason this is a person's job is not that a name match might be wrong. It is that if it is
wrong, nothing downstream will ever notice.** Measured on the totals route: the financial response
carries no registration number, no committee name, and no filer identifier of any kind, so two
different filers return structurally identical documents differing only in their amounts (§9). There
is no field to check the link against, no reconciliation that would fail, and no check anywhere later
in the pipeline that could catch it. The money would render perfectly, dated correctly, reconciled
against a real filing — **under the wrong person's photograph**. That is why the identity is the
registration number, why the link is a row a person wrote, and why it is never re-derived from a name
at query time.

**One named person stays the rule, and a second reviewer was considered and rejected.** Two people
reading one committee name share the whole of their evidence and so share its mistakes: the
ambiguous cases are ambiguous because a name genuinely is, not because a reader might be careless.
What is independent of the reviewer is the sources, so `verify` re-checks every confirmed link
against the registered-filer directory (§9.7), against which party's units pay the committee, and
against the committee's own published name, which can change between downloads. A wrong link
therefore surfaces when the evidence shifts rather than waiting for somebody to re-read the roster.
It reports and never repairs: a contradiction wants a person's eyes, and a rename is reported as
what changed rather than as a mistake.

**`verify` runs on its own account, whether or not anything is confirmed to check
([#1398](https://github.com/alethical-org/alethical/issues/1398)).** It runs in 2 places. Inside
the campaign-finance load (#1328's `load_campaign_finance`), every time that load runs, reading
the contributions file that run already downloaded and the registered-filer directory (§9.7) that
run's sibling filings pipeline (#1408) already holds in `cf_filer`, so it never triggers a second
fetch of either. And on its own weekly schedule, `.github/workflows/committee-link-contradictions.yml`,
which fetches both sources itself and files the alert. Zero confirmed links — true of every
database until the first review sitting lands — is a pass, not a failure. It never blocks the
load: the money data a run publishes is correct whether or not a committee's identity changed.

**That second place exists because the first one left the guard switched off for 19 days, and the
paragraph above claimed otherwise ([#1861](https://github.com/alethical-org/alethical/issues/1861)).**
Until 31 Aug 2026 this section said a contradiction "is filed or updated as a GitHub issue …
using the same alerting `gh` already does for the sibling ingestion jobs". No such code existed:
the contradictions reached `LoadReport.committee_link_contradictions` and were printed, and
nothing else. The load is also on no schedule and is triggered by hand, and its last run was
12 Aug 2026 — 19 days before the first sitting confirmed 242 links, so the only thing watching
those links had never looked at one. Both halves are built, and the sentence describes what
exists rather than what was intended. **The general lesson: a design document describing a
safeguard reads as evidence the safeguard is armed, and this file loads into every session, so
never describe a safeguard as running before it runs.**

**Weekly rather than per-load, and that is a decision.** The contributions file changes daily
(§8: 583,120 rows on 10 Aug 2026, 583,152 on 11 Aug; 599,496 on 23 Sep), so a weekly cadence saves
no bandwidth against a daily one and is not chosen for that. It is chosen because a contradiction
wants a person's eyes, and a weekly result is one a person reads. Weekly also makes the check's own
result readable: a re-check against the *same* download a decision was made from can only catch an
internal inconsistency, and the useful form is a re-check against a download the Board has since
replaced. Measured on 31 Aug 2026, the first time anything looked: all 242 links agreed with both
sources, against the download they were decided from.

**The reviewer of record is `Alethical, LLC`, not the individual who typed the keystroke (31 Aug 2026).** A person still answers every question, and `reviewed_by` is still `NOT NULL` with
no default, so an unsigned decision still cannot exist. What changed is who the signature names:
the company is the entity accountable for the match, and it is the entity a reader is told checked
it, so the stored words and the published words are the same. Two consequences, both accepted. The
row does not say *which* human answered, so if 2 people ever hold sittings the record cannot say
which of them to ask about one decision; the reviewing tool keeps a `--reviewer` override for the
day that matters. And the sentence above this section that a confirmed match is "a row a named
person wrote" now means a row a named *entity* wrote, on a person's answer. The default is set in
code (`REVIEWER_OF_RECORD`) rather than typed, because 144 rows stamped with a typo cannot be
corrected by retyping it.

**A decision records why it was made, not only which committee was picked, and that had to land
before the first sitting rather than after ([#1354](https://github.com/alethical-org/alethical/issues/1354)).**
The `_as_reviewed` name, office and years snapshot the committee, so *which* account a person
chose survives whatever the Board does next. The reasoning did not survive anything: the review
screen is gone when a sitting ends, the contributions download changes daily, and re-running reads
a different file, so on the weaker proposals a re-run may not reach the same answer. 4 nullable
columns therefore record the basis as the screen printed it: `name_evidence_as_reviewed` (which of
the 4 name states held), `filer_directory_as_reviewed` (the registered-filer directory's verdict,
§9.7), `party_agreement_as_reviewed`, and `records_through_as_reviewed`. Nullable because a
decision written before they landed genuinely has no stored basis and a backfilled guess about
what a person saw would be worse than an honest blank; 0 rows existed when they shipped, so
nothing is blank in practice.

**The reviewed years add years to a profile and never take a filed year away.** They record the
years the reviewer saw donations in the download, never the year a committee stopped being the
member's. A legislator's money tab lists a confirmed committee for every year our copy of the
Board's report catalogue holds a report for it, a special-election report included, and for every
year its reviewer saw donations in; a blank first or last reviewed year leaves that end open
(`_period_covers` in `alethical/api/services/independent_spending.py`). On 27 Oct 2026 no confirmed
legislative committee had an official total or a contribution row in a year this leaves out.
Both are needed: read as the whole test, the reviewed years hid filed reports on 16 confirmed
links on 27 Oct 2026, Mary Franson's 2026 among them, and the catalogue holds no report for 28
confirmed links in years their reviewers saw donations in
([#2736](https://github.com/alethical-org/alethical/issues/2736)). No year answers whether a
committee is still the member's; the weekly re-check against the Board's register
(`.github/workflows/committee-link-contradictions.yml`) does.

**Party money has 4 recorded states, and 2 of them are not disagreements.** `party_agrees` is
False only when party money exists and names the other party. It is None both when no party unit
has ever paid the committee and when we hold no party for the legislator, and those are facts
about opposite sides of the comparison, so the stored values are `agrees`, `disagrees`,
`no_party_on_record` and `no_party_money`. Collapsing the last 2 would record "we could not
compare" as though it said something about the committee, which is the same failure the review
screen already fixed once by printing 3 states rather than 2.

**The snapshot is stored as a date, not a file name or a hash.** A hash identifies a file nobody
else holds and a name identifies nothing at all, whereas any download carrying data through
`records_through_as_reviewed` holds the rows the decision rested on. It is the newest payment date
in the file, read in its own pass over it: the shared reader has a second caller in the
campaign-finance pipeline, and widening its return value to carry a fact only the review script
needs would change that caller for nothing. Worth knowing how far behind the file runs: the
download taken 28 Aug 2026 reaches 20 July 2026, so a sitting's stored snapshot is 5 to 6 weeks
older than the day it happened.

**One legislator holds several committees, so the link is one-to-many** (§7, Display rules, has
the counts). A legislator whose second committee were refused would show one year of money and
silently drop the rest.

**The registration number is the identity; the name is only evidence.** Within one download each
number carries exactly one name, and the Board publishes a committee's *current* name against all
of its history — so a committee that renames between years is invisible in a snapshot, and the
name stored on a link is a note about what the reviewer read rather than a fact about the
committee. A later download showing a different name for the same number is a thing to notice, not
a contradiction.

**A proposal may only be called strong when the source states every part of it.** The two name
facts Minnesota publishes are the given name itself and a nickname it prints in parentheses or
quotes ("Baker, David (Dave)", 92 committees; 'Gordon, James "Jimmy"', 5). Anything else — a
shortening we inferred, a legislator known by a middle name, a bare initial — is our guess about
how names work, and a guess is the thing a person is being asked to check. On top of that, a
strong proposal needs the committee's office suffix to be the chamber the member sits in,
contributions inside the current session's years, no generational suffix present on one side only,
exactly one candidate for that legislator, and no other sitting member with a source-stated claim
on the same committee.

**Matching names means matching words, not first letters.** Comparing only the first word of
each given name makes "Dibble, D Scott Senate Committee" and a hypothetical
"Dibble, D Steven" equally confident for Senator D. Scott Dibble, because both first words are
"d". A single letter separates nobody, so at least one word of more than one letter has to be
present on both sides; initials are then compared where they count as the weak evidence they are.

**A word in our own record that the committee name never confirms holds a proposal back.**
`surname_keys` deliberately offers every trailing run of a legislator's name, which is what finds
"Van Binsbergen, Scott House Committee" for a member production stored as first "Scott Van" and
last "Binsbergen". The cost is that a *shorter* key can find a different person: Senator Erin K.
Maye Quade generates the key "quade", so an unrelated "Quade, Erin" would match her on an exact
given name, and the leftover "maye" in our record is the only thing that gives it away. So a
leftover word of more than one letter is a reason. A middle *initial* the Board omits is not —
"Senator Mark T. Johnson" against "Johnson, Mark Timothy" identifies one man, and demoting on a
dropped initial would cost half the Senate for nothing. This is why María Isa Pérez-Vega goes to a
person: the Board files "Perez-Vega, Maria" and drops the "Isa".

**Another committee sharing the surname is a reason even when it was too stale to show.** A
surname pool too large to read is capped to its recent members, and that cap runs before the
more-than-one-candidate check — so it could hide the alternatives from a proposal that then looks
certain. The case that bites: a legislator's own committee goes quiet while a namesake's stays
active, leaving the namesake standing alone. The existence of another person with the surname is
therefore itself a reason, and the count is always printed.

**What no rule can reach, stated plainly.** The contest check above can only see *sitting*
legislators, and a committee row carries no district. So a former or unsuccessful candidate with
the same name, same chamber and current activity is indistinguishable from the sitting member on
the evidence in these files, and if the member's own committee is absent, the stranger's will look
like a strong proposal. Nothing in the payment files fixes that, which is the reason the answer is
a person's and not a rule's. **The directory closes it**: Patti Anderson sits in House 33A, and
"Anderson, Paul H House Committee" is registered to House 12A, so the Board itself separates them.
What survives is narrower — a committee absent from the directory gets no corroboration either
way, and 1,057 of the 1,732 candidate committees are absent, because it lists current
registrations and older ones fall off.

**The directory carries district and party, and it is now wired into the proposer.** §9.7's
`all-registered-candidates` holds `District` on 728 of its 777 rows and `Party` on all 777
(measured 11 Aug 2026). Measured against the shipped code rather than projected: it takes the
cases needing a person to read alternatives from 92 to **56**, and every one of the 56 that remain
has two or more surviving committees — a real choice about which of a member's own committees to
show, not a failure to identify them. The answer is still a person's; the reading is just shorter.
A `--no-filer-directory` switch on the review script reproduces the without-directory column on
demand, so the attribution is checkable rather than asserted.

**A district is a strong key for a sitting member and a weak one for a predecessor.** Someone who
held this seat before, for this party, carries the same office, district and party as its current
holder, so seat agreement separates a stranger in another district but not a predecessor in the
same one — and a same-surname predecessor is the father-and-son confusion this section exists to
prevent. The directory's own `Incumbent` flag closes it: it marks the current holder of the seat a
row *seeks*, so a predecessor's row is not flagged for the seat their successor now holds. Seat
agreement therefore counts as settled only when the Board also says this candidate holds the seat.
Measured 11 Aug 2026, 15 of the 144 confident proposals were exposed to this — the ones confident
*only* because the directory named the seat — and all 15 sit on a row flagged as the current
holder, so the guard costs nothing and the counts are unchanged.

A committee whose registration is closed, or which the Board does not flag as the seat's current
holder, is **not ruled out** — it is only not treated as settled. Paul Novotny's House 30B row is
flagged incumbent *and* terminated and is genuinely his. Ruling those out would discard members'
own earlier committees.

**A directory row answers one question only: whose committee this is.** It clears an inferred
given name, an unexplained word in our record, and a generational suffix on one side only, because
those are all that same question in different clothes. It clears nothing else — a committee for a
different office stays a different race whoever it belongs to (§7), a quiet committee stays quiet,
and two surviving committees stay a choice only a person may make. A mutation test found that
nothing in 60 existing tests stopped the directory from clearing the *different-office* reason,
which it must never do, because the directory's office field and the committee name's own office
suffix are separate and can disagree; there is a test for it now.

**The `Incumbent` flag is used in one direction and forbidden in the other, and the two are easy
to mistake for a contradiction.** As corroboration that a row *already matching a member's seat*
belongs to that seat's current holder, it holds: a false positive would mean the Board flagging
someone as incumbent of a seat they do not hold. As a test for whether a member has any committee
at all, it fails, because it misses 5 sitting members. Different question, different failure mode,
and the paragraph above depends on the first while the paragraph below rules out the second.

**Presence in that directory is the test for whether a committee exists at all, and the
`Incumbent` flag is not.** All 200 sitting members appear in it, so **"no committee is registered
for this person" is a state a sitting member's profile never reaches** (§7 relies on this). The
flag does not survive contact: it marks 209 distinct people holding one committee each, of whom
only 198 are legislative — the rest are 4 district court, 4 supreme court, and one each for
attorney general, secretary of state and governor. And it does not reliably follow a seat: 5 of
our 200 have no incumbent-flagged live filer in their own seat (Dippel, Novotny, Perryman, Reyer,
Wolgamott), Reyer's live `Reyer, Liz Senate Committee` (19263) carries `Incumbent = 0` while she
sits in House 52A, and Novotny's flagged row is the file's single terminated incumbent. Never use
the flag to establish that somebody has no committee.

**Office and given name are evidence, never filters.** Discarding on either loses real money. Liz
Reyer sits in the House and holds two committees: "Reyer, Lizabeth House Committee" (382
contribution rows) and "Reyer, Liz Senate Committee" (45). Filtering to her own chamber drops the
Senate one; filtering to her spelled first name drops the House one, which is the larger. So every
plausible committee is shown with its office and period, and a person decides.

**A generational suffix on one side only always goes to a person.** A Jr and a Sr of one name is
precisely the confusion this section exists to prevent. Minnesota puts the suffix on either side
of the comma — the surname in "Holmstrom Jr, Michael Senate Committee", the given name in "Backer,
Jeff W Jr House Committee" — so both are read. **"V" is not treated as a suffix**: every "V" in
the 11 Aug 2026 file is a middle initial ("Nelson, Michael V"), never "the fifth".

**One check comes from outside the names, and it can only ever make us more cautious.** Which
party's units paid a committee is independent of every name rule, because it is a different column
of the same row. Party units that state their own party in their registered name ("Cass County
RPM", "44th Senate District DFL") are counted; a filer whose name states no party is not
classified, because asserting one would be a claim the source never makes
(`.claude/rules/grounded-answers.md` rule 3). Across the 108 committees these rules proposed
confidently *before the filer directory was wired in*, 100 carry such money and its party agreed
with our own record on **all 100**, with 0
disagreements — and all 19 disagreements anywhere in the run fell on a namesake rather than on a
name that actually matched. So a disagreement holds a proposal down to review; agreement is
recorded as support and promotes nothing. This is identity evidence only. That a county party paid
a committee helps say *whose* committee it is, and says nothing about what the money bought.

**Coverage is two different numbers, and confusing them is the failure to avoid.** How much the
proposer narrowed down is not how much a person has checked. Measured against production's 200
sitting members on 28 Aug 2026, with §9.7's directory wired in: **144 matched, 56 ambiguous,
0 unmatched** — every sitting member has at least one proposal. What a person has confirmed is the
other number, and the first review sitting on 31 Aug 2026 made it **242 accounts across all 200
sitting members**, with 33 checked and ruled out and 2 read and left undecided. Without the
directory the same code reads 108 and 92, reproducible with `--no-filer-directory`. A surname pool too large to show is capped and the number hidden is printed, because silently cutting the 31
committees named Johnson would read as having considered them all.

**The hard cases are enumerated rather than discovered late**, all of them real on 11 Aug 2026: a
nickname no rule reaches (production's "Liish Kozlowski" is the Board's "Kozlowski, Alicia"); a
legislator known by a middle name ("Bjorn Olson" is "Olson, Christian Bjorn"); two sitting members
sharing a surname in the same chamber (Patti and Paul Anderson, whose pool also holds a former
senator's two "Anderson, Paul Senate Committee" rows); a committee named for another office the
member sought (Lisa Demuth's "Demuth, Lisa Gov Committee", 936 rows); two committees with the same
name in the same office under different numbers ("Gottfried, David House Committee", twice); and a
surname our own record splits wrongly (production stores "Scott Van Binsbergen" as first "Scott
Van", last "Binsbergen", while the Board files "Van Binsbergen, Scott"), which is why a
legislator's name is keyed under every split of it rather than under the stored one.

---

## 6. Amendments

A filing can be superseded. The Republican Party of Minnesota's 2025 report exists as an
original plus three amendments, each restating the same money.

- Every report row records its period and its version.
- Exactly one version per filer per period is the effective one. **A database index cannot
  enforce this on its own**: a partial unique index gives "at most one effective version", and
  nothing stops every version being marked ineffective, so the "exactly one" half has to be a
  check the importer runs and a test asserts.
- **The effective version is the highest amendment index for the key (filer, filing year,
  report type, special-election flag)**, deduplicating the index list first. §9.6 carries the
  evidence, the one malformed index list found, and the reason the "Amendment" checkbox printed
  on the document must not be used instead.
- **Totals read only the effective version.** A query that filters by year alone will count a
  preliminary filing and its final replacement together, which is the specific mistake to
  design against. §9.6 names a second, larger double-count underneath it: a year's reports all
  restate everything since 1 January, so they overlap even before amendments are considered.
- Superseded versions stay visible and readable. They are part of the record.

---

## 7. Display rules

**Directory, search and payment-list redraw (17 Sep 2026).** The accepted `Alethical UX (7).zip`
changes `/money/committees`, `/money/search`, `/money/committees/{slug}/payments` and
`/money/payments?name={name}&role={role}`. It does not change `/money`, committee overviews,
legislator profiles or the other money destinations. Shared site headers, footers, gutters and
Libre Franklin number styling remain authoritative. The layout bands stay below 768, 768–1099
and at least 1100 pixels.

- `/money/committees` stays alphabetical with no dollar figures. The count identifies the state
  register's date, without shifting a date-only value into another time zone. Search and kind
  filters preserve their values in the address. Pending changes never show an older search's rows
  or counts under the new selection. The source sentence follows the list explanation.
- `/money/search` keeps separate counts for all 7 search groups and no combined count. A failed
  group is not empty. Held results remain only for the same query. Exact-name links preserve the
  originating query for the return to search, including after a reload or opening a new tab.
- `/money/committees/{slug}/payments` separates the selected **filing year** from report coverage
  dates. Report information sits beside payments on desktop and above them at narrower widths.
  The report end comes from the report; the start comes from the Board's disclosure calendar.
  Show an end-only period when no start is available. Payment and report copy dates appear only
  when supplied by their separate sources. Payment rows and report information can each load,
  fail or be absent independently; a failure never becomes a claim that no record exists.
- Committee payments load 50 initially, then up to 250 per request. A failed continuation keeps
  held rows and the next offset for retry. Unknown totals remain unknown, with continuation driven
  by the served `has_more` value. Copies of source rows are not removed as duplicates.
- `/money/payments` groups by filing year and registration number, with the newest year first and
  unknown year last. Unknown registration rows remain separate. A subtotal needs at least 2 rows
  in one known committee/year and a readable amount on every row. No total joins different
  committees or years. Capped results omit an apparent complete committee count; missing amounts
  are labelled, never zero. Names link to held committee records or exact-spelling payment
  searches using existing `contributor`, `vendor` and `independent_vendor` roles.
- Coverage notes describe campaign records, rather than unions' wider finances. They name
  non-itemized contributions and the donor's calendar-year aggregate: $200 generally, $500 for
  a ballot-question committee or fund. These are disclosure thresholds, not prohibitions on
  naming smaller donors ([Minnesota Statutes 10A.20, subdivision 3](https://www.revisor.mn.gov/statutes/cite/10A.20#stat.10A.20.3)).
- Persistent search labels, visible keyboard focus, 44-pixel targets, live result announcements,
  and logical reading order apply at every width. The shared header wraps its existing controls
  when a narrow viewport cannot fit them beside the logo. The initial served text uses the same wording
  helpers as the interactive screens.

**Outside-spending browsing redraw (17 Sep 2026).** The accepted `Alethical UX (13).zip`
changes the bare `/money/outside-spending` address into the complete directory of groups and
committees named in the held independent-expenditures source. It keeps the existing
`spender=<filed identifier>` and `about=<filed identifier>` payment views, their rows and their
figures. It removes the old 3-choice strip and the shortcuts from this route to `/money/search`
or `/money/committees`; those 2 destinations and their other entrances stay available.

- The browsing address uses `browse=groups|committees`, `year`, `q` and `page`. Missing values mean
  groups, all years, no query and page 1. “All years” omits `year`. Changing browsing choice keeps
  year but clears query and page; changing year or query resets page. Invalid pages are clamped.
- The service builds both name lists, their matching counts and their distinct newest-first year
  list from the complete held source for 1 resolved snapshot. Search matches names only across the
  complete chosen list. Results sort alphabetically with a stable tie-breaker and contain no
  per-name amount. Similar spellings remain separate identities. A filed name with no usable
  identifier stays searchable and counted but renders as plain text.
- Every page returns 12 names at every width. Pagination is centred as Previous chevron, “Page X of
  Y”, Next chevron. The end control remains in place and disabled on the first or last page.
- The overview and name directory resolve the same source copy. Query, browsing choice and page do
  not change overview figures; year changes both figures and period. Missing amounts withhold a
  total without erasing valid counts. A missing direction remains a separately labelled count.
  A names failure may leave a successful overview visible, and a failed refresh keeps the last
  successful records with their own period and source-copy date.
- A usable name opens its existing payment view with the chosen year. Browser Back and the payment
  view's **Outside spending** link restore browsing choice, year, query, page and list position when
  that state is available. A directly opened payment view falls back to the matching browsing choice
  and year, no query and page 1. An older chosen year remains selectable in the payment view.
- The source link is the Board's [campaign-finance download
  page](https://cfb.mn.gov/reports-and-data/self-help/data-downloads/campaign-finance/), followed by
  the instruction to choose “All” under “Itemized independent expenditures of over $200”. The page
  prints the actual copy date for the records displayed and prints no manufactured date when unknown.
- Persistent labels, visible focus, selected-state announcements, non-activating disabled pagination,
  44-pixel controls and one reading order apply at every width. At least 1100 pixels uses 2 columns;
  768 through 1099 and below 768 use 1 column, with the overview between controls and names. Below
  768, the year choices use a labelled menu.


These bind any surface showing this data. The rules about what may be *asserted* live in
`.claude/rules/grounded-answers.md` rule 3 (grounded neutrality) and rule 12 (campaign
finance display); this section covers what must be *shown*.

**Two numbers, both correct.** The reported total and the sum of listed payments are different
figures and both appear. The difference between them is usually legitimate small-donor money,
not an error and not missing data. A page must say what the difference is rather than leaving
a reader to assume one number is wrong.

Measured across sitting legislators' committees, the unnamed share is 36.5% of the 2024 total
and 41.3% of 2025, with the median committee at 40.3% and 36.1% (§9.5). **Roughly 4 dollars in
10 have no name attached on a typical profile**, so a treatment tuned for a thin remainder is
wrong for almost every member. The extreme is also real: Senator John Marty's committee reported
$13,900.48 for 2025 against a single named payment of $1,000.

**Take both ends of a period from the filing.** Almost every report runs from 1 January (§9.6),
but a special-election filer's regular series begins where the special series stopped, and the
pair itself does not always start the year: filer 19223 reports from 11 July 2025, which is 5
days before it registered, while a filer that registered in March still reports from 1 January
(§9.5). **No surface may hardcode 1 January as the period start**, or label a figure "2025" when
it means 11 July to 31 December. This is the rule a design is most likely to get wrong from
reading §7 alone, because §9.6's 1 January statute is stated plainly and its exception is one
clause inside a paragraph about something else.

**The total is reported; the split into itemized and not-itemized is computed. Decided this
way deliberately.** §9 establishes that the route returns the filing's own total, so the large
number on a card can never disagree with the filing, because it *is* the filing's number.

**But it is the filing's Cash column, never its Total column.** Every contribution line the
route serves equals its schedule's itemized plus non-itemized *cash* (§9.4's self-test, and the
20008 arithmetic in §9.5, which reconciles only once the $5,751.39 of in-kind is left out).
Read on filer 60084's 2025 year-end, whose summary prints "Total Contributions Received: Cash
0.00, In-kind 3,868.19, Total 3,868.19" while the route serves $0.00: a committee whose
donations were all goods and services reports a cash line of $0 beside itemized in-kind rows.
That $0 is not the filer's total and is not rule 12's verified zero, so `money_in` withholds it
where the cash line is $0 and every held contribution row is in kind, and the card draws the
in-kind figure with no "Total contributions" line. 16 committee-years across 2024 to 2026 on
the live release, 11 Sep 2026; 1 of them (19490, 2026) is a confirmed legislator's committee.
A cash line above $0 beside in-kind rows is a real cash figure and is served, with the card's
goods-and-services sentence saying the in-kind is counted separately; a $0 cash line beside
*cash* rows is the 2 publications disagreeing and stays served so the split can refuse it for
that reason. The
filing also states its own itemized and non-itemized subtotals, but only on the report document,
one request per filing and only for 2023 onward (§9.4). So the split is derived — reported total
minus the rows we hold — and that derivation reproduced the filing's stated split to the penny
everywhere it was checked at full precision (§9.5). **The reason this is safe is a check, and the
check has already earned itself**: a shortfall in our rows lands silently in the "not itemized"
figure, and the only failure that announces itself is the gross one, where the subtraction goes
negative (10 of 407 committee-years, all special-election candidates, §9.5). So each release
compares the derived split against the filing's own stated split for **every** filer-year on
screen, not a sample, and a mismatch blocks publication under §4.3 exactly as a negative result
does (mechanics and why not a sample: §9.4).

Run for the first time across the full 2025 population, that check found the derivation wrong for
19 of 202 legislator-years, from a column nobody had read: 1.2% of the rows in the file called
"itemized contributions" are not contributions at all (§2.1). Filtering them out leaves **3**, and
those 3 are precisely the silent case — the filing itemizes more than our rows hold. Omar Fateh's
committee is the sharpest: the filing itemizes $2,300.00 for 2025 and we hold no rows at all, so a
card would have shown every dollar of it as unnamed small-donor money. **So until a filer-year
passes this check, its split is not published**, and "we hold no itemized rows" is never rendered
as "this money had no names".

**A figure may not be rendered for a requested year unless the returned coverage end falls inside
that year. This is a guard, not a caption.** The totals route **ignores the year you ask for when
that year has no report, and returns the most recent report's figures instead** — HTTP 200, no
marker, nothing in the response different except its coverage-end date. Measured on 8 filers with a
2025 report and no 2026 report: all 8 answered a 2026 request with their 2025 figures, byte for byte
(§9.1). So the coverage-end date is the only thing standing between a page and **printing last
year's money under this year's heading**, which is the worst output this product can produce: a
wrong number that looks exactly like a right one. Check it first, then print it beside the figure.

**Three of §7's empty-year states never fire if a build trusts that route.** A member not on this
year's ballot, a member whose committee has closed, and a member whose report is late are all
populations whose request for this year returns last year's money. Each is drawn as an empty
treatment, and each would instead show a full, confident, stale total. The states are right; the
trigger is what has to change, and the trigger is the coverage-end check above.

**When the totals route fails, keep the last accepted figures and their existing date.** §9.3
makes an undocumented route's failures stop a release rather than degrade it, and answers several
kinds of failure with a success status. So a card needs no "temporarily unavailable" state for
this: it shows the figures we last accepted, dated honestly as of when they were accepted. Older
and labelled beats blank, and both beat a number we cannot stand behind.

**And where the official total is not available, show no total at all.** This paragraph said the
opposite until [#1337](https://github.com/alethical-org/alethical/issues/1337) closed a few hours
after it was written: the route in §9 does supply the official total for the regular report
series, so **the two-number card is the ordinary case a design draws, not a later upgrade.**
What remains is a real gap, and it is per filer-year rather than product-wide. Special-election
candidates file a second report series that the route does not return, so the subtraction goes
negative on 10 of 407 measured committee-years, and §9.5 is explicit that a negative result is a
failed reconciliation rather than a number to clamp. For those filer-years, and for any the
route does not cover, print the named payments alone, labelled as named payments, with no
composition bar, because there is no whole to divide. Never print a partial figure under a
caveat: a caveat under a large number loses to the large number, and the reader keeps the figure.

**That last gap is closing, so do not design around it as permanent.** §9.5 now records both of a
special-election filer's report series as fetchable, with their periods adjacent in all 5 filers
measured, so once the assembly of the two is built those 10 committee-years show a real total like
everyone else. Until it is built they read "Not reported"; what they must never do is show the
regular series alone as though it were the year, which for filer 18453 would have printed $317.20
against a true $283,287.13.

**A missing surface makes a claim too, so the tab always renders.** A legislator's campaign
money is a tab on the profile they already have, and it appears for every member whether or
not their committee link is confirmed yet ([#1354](https://github.com/alethical-org/alethical/issues/1354)).
Hiding it until the link is checked was proposed and **rejected**, and the reason is recorded
here so it is not reintroduced: two profiles side by side, one with a money tab and one
without, tell a reader the second member has no campaign money, when the truth is an
unfinished clerical task of ours. That is `.claude/rules/grounded-answers.md` rule 12's
missing-versus-zero failure moved out of a number and into the navigation, where no per-profile
wording can reach it. The count is also temporary and shrinking, so gating would build a
permanent mechanism to hide a problem that goes away: the shipped proposer narrows 200 sitting
members to **144 matched and 56 ambiguous, with 0 unmatched**, and each of the 56 is a choice
between two or more of that member's own committees rather than a failure to identify them (§5.1).
**The number a page may print is the confirmed count**, because a proposal is a question and only
an answer is a link. The first review sitting, on 31 Aug 2026, put that count at **242 accounts
across all 200 sitting members**, with 33 checked and ruled out and 2 read and left undecided.
Two earlier figures are superseded and recorded so nobody reads a drop as a regression: an
independent estimate of 111 ([#1329](https://github.com/alethical-org/alethical/issues/1329)), and 108 from the same code
before §9.7's filer directory was wired in.

So the unconfirmed state is never an edge case to design around: **every profile starts in it**
and they drain one at a time as answers land, which is where all 200 stood until the 31 Aug 2026
sitting and where a new member or a new biennium starts again. The 144 and 56 describe how hard
each review is, never what a reader sees. Read those two numbers in the wrong order and a design
budgets its care for 56 exceptions against 144 populated pages, when before any sitting the truth
is 200 unconfirmed pages and none populated.
What the unconfirmed state must do instead is explain itself, and never render "no committee is
registered for this person" the same as "we have not confirmed which of their committees is
theirs to show".

**A claim about the population belongs on exactly one surface, and a per-member surface speaks only
about that member.** This is the rule that keeps the coverage count from needing a second design when
it stops being zero. The count is inherently a statement about all 200, so it lives where a reader
meets the whole set — the money landing page — and it requantifies as answers land. A member's own
page says nothing about the other 199: not "no figures are on any profile", not "every profile starts
here", not "this is true of everyone today". Those sentences are true at zero and false the moment the
first confirmation lands, so they are written with an expiry date built in. **The wording to reach for
is the one that is equally true at 0 confirmed, at 144 and at 199**: we have not confirmed which
committee is this member's, so no figures are shown here, and that is our work rather than a fact
about them. Written once, it never needs a partial variant, and no page can contradict another as the
number moves. Decided 12 Aug 2026 while resolving where the zero-confirmed fact belongs; it is also
why the legislator directory carries no money caveat at all (that page shows no money, so a caveat
there would advertise an absence).

**On a sitting member's profile, only the second of those two ever happens.** All 200 sitting
members appear in the Board's registered-filer directory (§5.1), so a member with no registered
committee is not a case the profile tab reaches, and its unconfirmed state can say the true and
narrower thing: their committees are on file and we have not yet confirmed which is theirs. The
"none registered" state still belongs to a standalone money page for someone we hold no
legislator record for. The three states a surface must keep apart are therefore **nobody has
looked yet**, **checked, and none of their candidate committees is theirs**, and **linked** —
which §5.1's table already distinguishes without a fourth value, because a rejection is stored
rather than discarded.

**And rejecting every proposal for a sitting member is not "no committee is registered" — it is an
unexplained contradiction, and no reader-facing card may state it as a fact.** The two claims are
about different things: rejections are about the committees we found and proposed, while "none is
registered" is a claim about the Board's records, which for all 200 sitting members is false (§5.1).
So a member with every proposal rejected means their committee exists and we did not surface it,
which wants a person's attention rather than a card. The "none registered" card is honest only on a
standalone money page for someone we hold no legislator record for.

**The link reads both ways, and the committee page is the side that could not speak until
[#1680](https://github.com/alethical-org/alethical/issues/1680).** A legislator's tab asks
"which committees are this member's"; a committee page asks the reverse, "whose committee
is this", and the answer is the same person-checked row. It is one indexed lookup rather
than a new store: the partial unique index that makes a confirmed registration number
appear once in the whole table (§5.1) is keyed on exactly the column this reads, so the
reverse direction was already free and only unserved. Measured on a table loaded with
10,000 rows, 28 August 2026: an index scan, 0.03 ms, with sequential scans left enabled.
Three constraints on what that page may then say, each of them a rule rather than a
preference:

- **It names a person as the decider, never only the fact.** §5.1's point is that no
  score, threshold or agreement between rules ever produces a link, because a wrong name
  match is exactly the failure nothing downstream would notice. A bare "Confirmed" reads
  to a member of the public as our software having matched a name, which is the one thing
  it is not.
- **It never implies this is the member's only committee.** Minnesota registers a
  committee per office, 17 sitting members hold more than one, and 20 candidates do
  ([#1663](https://github.com/alethical-org/alethical/issues/1663)), 2 of whom would have
  every dollar of a combined figure be the same money twice. So the sentence says the
  money on that page is that committee's own record and that a candidate can register
  more than one. The arithmetic guard against ever adding two together is #1663's; this
  is only the sentence.
- **A rejection changes nothing on the page.** It is a decision about our own proposal
  and is never a reader-facing claim about the committee, exactly as the paragraphs above
  require of a profile, so it reaches the page as no confirmation at all and the page
  keeps its existing words.

Whose committee it is does not move with the filing year on screen, for the same reason
``link_state`` is asked without one and the CLOSED chip is drawn on every year: the
years a committee filed in or was reviewed for decide which *money* belongs on a profile
(§5.1), not whose committee this is. A confirmation that disappeared when a reader switched from 2025 to
2026 would read as the link having been withdrawn.

**What shipped for the period stamp is richer than the rule above, and the rule is the floor.** The
built panel binds four facts that move with the record — the period, which report it comes from, the
day we checked, and the next date something is due — and deliberately shows **no date range at all**
in the two variants where no period is covered, rather than falling back to a year label. Anyone
rewriting this paragraph should read what shipped first.

**The next-due date may be a served fact rather than a transcribed one.** The panel's fourth fact was
specified against a hand-kept table of filing calendars, because which calendar a member is on is not
in any data we hold ([#1375](https://github.com/alethical-org/alethical/issues/1375)). §9.4 now records
the Board answering it per filer instead: asking for a report that is not out yet returns the date it
will be. So the "Not reported" state can name a real date without anyone classifying members onto
calendars. Measured on 6 filers, one report type and one day, so **build the state to take a date it
may not get**: a member whose release date we cannot obtain shows no date rather than a guessed one,
which is the rule that already applied when the calendar was the source.

**And there are two dateless cases, not one.** A report **not yet due** yields a date. A report
**overdue** yields none — measured, and it never yields a stale one (§9.4) — and that filer is the one
a reader is most likely to misread, because a blank where a date belongs reads as concealment. The
honest line there is that the report is late, which §9.6's null `amendments` array lets a page know
without a document request and without guessing. Wording for that case belongs to the money tab.

**One legislator, several committees.** Minnesota registers a committee per office, so a person
accumulates them: 17 sitting members tie to more than one, and 8 have 2 or more active in
2025 or 2026 at once (measured 11 Aug 2026). So a confirmed link is one-to-many and carries
each committee's office and period, a figure says which committee it belongs to rather than
only which year, and **money from a race for another office never appears under a legislator's
profile** — outside spending on a city campaign is a real record, but placing it under a state
senator's name asserts something about their legislative work that no filing supports. A search
result therefore resolves a name to a *committee*, not to a person: the same file holds
`Fateh, Omar Senate Committee` and `Fatehi, Leili House Committee`, one character apart and two
different people, which is the concrete case behind §5.

**A person's committees are never added together, and the code cannot do it.** This is the other
half of the paragraph above, and it is sharper than "a figure says which committee it belongs to".
A candidate who closes one committee and opens another transfers the leftover money, and Minnesota
records that transfer exactly as it records a donation: a `Contribution`, from the old committee to
the new one. So the same dollars are reported by both committees, correctly, and a combined figure
counts them twice. **20 candidates currently hold more than one committee across 40 committees**,
and on the live release **9 candidates moved $121,241.64 across 30 payments** between committees
they both control ([#1663](https://github.com/alethical-org/alethical/issues/1663)). For 2 of those
candidate-years the moved amount is **100.0%** of what a combined figure would show, read from the
Board's own records on 28 Aug 2026: Diane Napper's Senate committee (19520) reports one itemized
contribution for 2026, **$3,000.00 on 15 June 2026 from her own House committee (19121)**, and her
House committee reports nothing for the year; Frank Pafko's House committee (19512) reports
**$2,851.97 on 16 June 2026 from his own Senate committee (18920)**, and 18920 reports nothing for
the year. So a combined 2026 figure for either would be **entirely** one movement of their own
money, printed under their photograph as what they raised.

Three consequences, and the third is what makes this a design rule rather than a warning:

- **Each committee shows its own figures with its own period, and a member holding more than one
  gets a sentence saying the accounts are separate and that we do not add them.** Placed above the
  cards, because the reader most at risk of adding 2 figures is the one who reads least.
- **A transfer is never netted out of a committee's own total.** The money really did arrive and
  the filing says so; subtracting it would put our figure at odds with the Board's own, and rule 12
  already forbids implying that the same dollars travelled onward.
- **The guard is in the code, not in this paragraph.** Every money figure on a legislator's profile
  is a `CommitteeAmount` tagged with the committee that reported it, and adding 2 of them raises
  `CrossCommitteeTotal` (`alethical/api/services/committee_amount.py`), applied by
  `LegislatorFinance.__post_init__` so no future call site can forget it. The frontend receives
  plain strings and so has no runtime guard; `scripts/check_no_cross_committee_total.py` fails CI
  there instead, on the one step a combined figure cannot skip -- turning 2 committees' amounts
  into numbers.

**Independent spending is the exception, and summing it across a person's committees is correct.**
Every row of `cf_independent_expenditure_row` names exactly 1 affected committee, and a transfer
between a person's own committees never appears in that file at all, so no dollar there can sit in
2 of one person's committees. Do not copy the guard above onto it.

**Never rank, total or sort members by amount for the current year.** Sitting members are on two
different filing calendars, so on any day in 2026 a side-by-side list compares one member's
part-year total against another member's — **and the second figure is not blank, which is worse
than the version of this rule that stood here until 12 Aug 2026.** That version reasoned from a
blank. There is none: a member with nothing filed for this year answers with last year's money
(§9.1), so an unguarded list would put two members side by side, both figures confident, both
looking current, covering **different periods**, with nothing on screen to say so. The rule was
right and its stated reason described a failure that does not occur. Verified by reading the
Board's own calendars
on 11 Aug 2026: a member on the 2026 ballot filed a pre-primary report on 27 Jul covering 1 Jan
to 20 Jul and files a pre-general on 26 Oct (`cfb.mn.gov/pdf/calendars/2026_senate_house_district_court.pdf`),
while a member **not** running files nothing covering 2026 money until the year-end report due
**1 Feb 2027** (`cfb.mn.gov/pdf/calendars/2026_candidates_not_running.pdf`, whose only 2026
entry is the *2025* year-end report due 2 Feb). A ranking built from that is a comparison of
filing schedules wearing the costume of a comparison of money, and it reads as authoritative.
Show each member's figures with their own period instead.

**Independent spending needs the same confirmed link a member's own money does.** Measured
across all 2,674 independent-expenditure rows for 2025 and 2026 ([#1329](https://github.com/alethical-org/alethical/issues/1329)):
every row names an affected *committee*, 2,670 carry that committee's registration number, and
**none names a person**. So no surface may promise "money spent about this legislator" before
their committee link is confirmed, and a state without the link is genuinely empty rather than
partly filled.

**One freshness date is not a coverage period, and in 2026 they are far apart.** A page may
carry the release's freshness date; it may never present that date as the period the money
covers, because the period is per member and always earlier. This matters most at launch:
nothing new publishes between **21 Jul and 26 Oct 2026**, so a September launch shows figures
that stop in July, on the far side of an 11 Aug primary that none of them reflect. Copy that
implies currency has to survive that gap (`.claude/rules/grounded-answers.md` rules 6 and 7).

**Dates, three separate rules:**

- Each payment shows its own payment date and its source.
- Each total states the period it covers and its source.
- Each page shows one clearly labelled freshness date, consistent with
  [#861](https://github.com/alethical-org/alethical/issues/861).

**Missing versus zero.** A missing official report total reads “Report total unavailable”.
A verified zero reads “0”. An empty itemized list does not establish a zero report total.
Missing report figures are described as a gap in our copy, not as a failure to file.

**A closed committee is a fifth state, and it is the one a reader is most likely to read as
concealment.** A sitting member's committee can be terminated mid-year, and then the year is empty
for a reason none of the other states describes: not a reported zero, not a report still to come,
not a report due next February, and nothing to do with our own confirming. Paul Novotny sits in
House 30B and his committee terminated **28 July 2026** with zero 2026 contributions, its last
payment dated 17 Nov 2025. So the page says the committee closed, and says when. **The year control
makes it sharper**: his 2025 holds money and his 2026 holds none, so a reader switching years watches
money disappear, and the explanation has to be on the screen they land on rather than inferable from
the one they left.

**Sized, and it is rare rather than theoretical: 1.** §9.7's registered-filer directory carries
`TerminationDate` for every filer in a single request, so this costs 1 call rather than one per
filer. Novotny is the only closed committee among the 162 of 200
sitting members the district-and-surname match could resolve; the other 38 are that match failing,
not members shown to hold no committee. **Closed-one-then-opened-another is 0 today** — he holds
exactly one committee, registered 2019-12-03 and terminated 2026-07-28, with no replacement — so
this state is what it appears to be rather than a money-moved case wearing its clothes. Keep the two
apart in the design regardless: 0 is not structurally impossible, 17 members hold more than one
committee, and with no rule the two would render identically
([#1415](https://github.com/alethical-org/alethical/issues/1415)).

**Any share card for a finance page is text-only.** Name, chamber, district, and an "as of"
date. No legislator portrait, and no party colours. The portrait constraint is a rights
question, not a cost one: the Minnesota House photo policy (`house.mn.gov/hinfo/photo_use.htm`,
updated 23 Oct 2024) requires advance permission and forbids altering an image "in any way,
including cropping," and compositing a portrait into a generated card is exactly that. Whose
terms actually govern the portraits we display is itself unsettled and tracked in
[#1334](https://github.com/alethical-org/alethical/issues/1334). Wording rules for these pages
are already written in `docs/architecture/page-metadata-for-search-and-sharing-decisions.md`,
so finance pages inherit them rather than inventing their own.

**Separate transfers, never a chain.** Money is fungible. That a party gave a caucus $100,000
and the caucus later gave a candidate $5,000 are two documented facts. That the same dollars
travelled is not a fact and no filing establishes it. Show each transfer with its own amount,
date and source. A network view may show the shape; it may not imply continuation.

**The legislator money tab, redrawn (12 Sep 2026;
[#2140](https://github.com/alethical-org/alethical/issues/2140)).** Every rule above still binds
it. These are the rules the redesign adds, each with the reason it exists.

- **The lead chart divides the filing's official cash total, and non-itemized contributions are their own slice.**
  Itemized slices are the state's donor kinds, cash only, each with dollars, a share and a count of
  distinct printed names; the non-itemized slice carries dollars and a share and no count. A chart of
  itemized contributions alone would silently drop about 4 dollars in 10 on a typical member's page (§9.5).
  Three states: where the split is shown, the full chart; where no official total exists, a chart
  of itemized contributions headed “Who gave (itemized contributions only)”; where the sources disagree, no chart and the 1
  applicable withheld-split sentence. A percentage never makes an incomplete picture look complete.
- **Five fixed tabs in a fixed order: Individuals, Lobbyists, Committees & Funds, Party Units,
  Expenditures.** A gift from another candidate's committee sits under Committees & Funds with the
  state's words "Candidate committee" on its row, so the row keeps the filed kind. A sixth tab
  appears only for rows the state marks Self, Other, Unknown or blank. Every row lands in exactly 1
  tab. **The order never follows the figures** (16 Sep 2026): a tab holding nothing keeps
  its place, so Lobbyists sits second on a member no lobbyist gave to, reading `Lobbyists 0`.
  When all itemized lists are successfully loaded and empty, the entire browser is replaced
  by one plain empty-state sentence, without empty search, sort or zero-total controls.
  Ordering by size would move the tabs between 1 member and the next and between 1 year and the
  next, so a reader could never learn where a kind lives, and a count of 0 is a fact worth reading
  in the place a reader already looks for it. **Nor does the money section's own order reach into
  this strip.** `/money` lists its Lobbying lane last because that lane is about who is registered
  to lobby the state and what those organisations spend; this tab is money given to a campaign by
  a registered lobbyist, which is a kind of donor rather than a kind of activity.
- **A list is complete before anything is counted, grouped, searched, sorted or totalled.** The
  server sends at most 250 rows per request and returns loans and miscellaneous income beside
  donations, so the page fetches every page and keeps only rows the state marks `Contribution`.
  A partly loaded list never prints a total. Counts read "names" and "payments", never "donors",
  because a spelling is not a person (§5). Two rows sharing a date and amount are both kept
  (§4.2).
- **A year with no official total shows named payments only.** No total line, no filing stamp, and
  the payments' own first and last dates in place of a coverage end. "Not reported" is the word for
  a filing that does not exist; for a year we never fetched, the committee did file, so the page
  says only that we hold no official total.
- **Outside spending follows the selected year and committee, grouped by the spender's registration
  number.** For and Against are kept apart, a spender on both sides keeps both rows, and the third
  figure prints only when a row's direction is blank. Twelve years of outside spending never sit
  beside 1 year of donations.
- **The year control says "Year", never "Report".** Our lists are calendar years from the state's
  file, not report periods, and a later filing can change which gifts are named (§2.1).
- **The mix-by-year chart is named cash only**, labelled so, because unnamed money cannot be split
  by kind.
- **The tab links to the committee's own page** at `/money/committees/<slug>`, which carries the
  full record.

**Scoped exception adopted 18 September 2026:** `/money/lobbying/lobbyists` supports
an optional order by a guarded annual sum of held campaign donation records matched
by registration number, including missing source numbers established through exact
identity and transaction evidence in official reports. This is separate from the
excluded name-based donor-overlap ranking. A complete donor-specific check can support
an amount despite an unrelated committee-wide disagreement. Any known unresolved donor
record withholds the entire annual amount. It never claims complete giving or influence.
The 19 September 2026 proof addition keeps original rows unchanged and stores reviewed,
source-bound donor evidence separately; collection, period coverage, immutable audit
storage and rollback are owned by
[lobbyist-donor-evidence.md](../operations/lobbyist-donor-evidence.md). The exact guard,
coverage labels and supporting-row links are owned by
[lobbying-guide.md, annual donation order](../product-onboarding/lobbying-guide.md#annual-donation-order-in-the-lobbyist-directory).

**What the redesign leaves out, and why, so nobody re-derives it:** donor overlap and
most-connected donors (a ranking of named people exposed to spelling,
[#2145](https://github.com/alethical-org/alethical/issues/2145)); donors by state (the file carries
zip codes only, and for some funds only Minnesota-address rows, §2.1,
[#2146](https://github.com/alethical-org/alethical/issues/2146)); the refund program (PDF summaries,
not loaded, [#2147](https://github.com/alethical-org/alethical/issues/2147)); a PDF download
([#2148](https://github.com/alethical-org/alethical/issues/2148)); an all-years total or a
comparison ([#2149](https://github.com/alethical-org/alethical/issues/2149), and the ranking ban
above); official totals for 2015 to 2021, which the Board's report documents cannot check
([#2150](https://github.com/alethical-org/alethical/issues/2150)); and splitting unnamed money by
donor kind from the filing's 5 lines, whose party-unit line names half of what it holds (§9.1,
[#2144](https://github.com/alethical-org/alethical/issues/2144)).

**Large-contribution notices and disclosure statements (#2347, 23 Sep 2026).** Two record
kinds the Minnesota Campaign Finance Board publishes beside a committee's reports. Neither is a
report, neither is ever called one, and **no amount of either kind enters any total, share, count
or chart.** Collected by `alethical/pipeline/campaign_finance_notices.py`; served by
`alethical/api/services/committee_notices.py`; drawn on the committee page's Campaign money tab
only.

- **A notice** is a committee telling the Board, by the end of the next business day, about money
  from one source received in the days before an election ([Minnesota Statutes 10A.20,
  subdivision 5](https://www.revisor.mn.gov/statutes/cite/10A.20#stat.10A.20.5)). The threshold
  depends on the filer: more than $1,000 for a committee or fund, more than $2,000 for an
  appellate court candidate, more than $400 for a district court candidate, and more than half the
  election-segment limit for a legislative or constitutional candidate. The same money appears
  again as an ordinary payment row once the committee files its next report, so a matched notice
  and its row are one gift drawn twice.
- **Source and cadence.** One page, the Board's list of large-contribution notices, which lists the
  current election year only. Each notice is a 1-page PDF, fetched once and kept content-addressed
  under `campaign-finance/notice/` in the raw-source-files bucket. Two PDF layouts are in use, and
  the second prints no date received by the Board, so that date is printed only where the notice
  states it. The shared source-refresh schedule reads the notice index daily throughout the year
  and re-reads held notice and statement PDFs weekly to detect corrections.
  `.github/workflows/campaign-money-notices.yml` remains a manual recovery route.
  Both collectors share the campaign writer lease and defer while another copy is running.
- **Notice ordering.** Newer contribution dates come first. Within the same contribution
  date, known Board received dates come first, newest first, followed by missing dates.
  Amount descending and then the opaque notice ID descending break ties consistently;
  the ID does not imply chronology. A missing received date remains missing in the
  response and display, never a substituted date.
- **Covered years.** The card draws only for a year some completed copy of the list covers. A year
  outside every copy, a party unit, and a filer with no window draw no card at all, never an empty
  one.
- **Windows.** Only windows that apply to this filer draw. 10A.20 subd. 5(d) removes the primary
  window for a ballot-question committee or fund and for a candidate unopposed in the primary, and
  the general-election window for a candidate not on the general-election ballot. The ballot facts
  come from the Secretary of State's primary and general candidate files, matched on office,
  district and surname; a candidate found in neither keeps both windows, and so does every
  judicial candidate, because the Board's register carries no seat number. A window whose chip says
  open or not yet open is judged against the reader's today; the notices listed are as of the copy
  date the card's foot prints.
- **Match status, per notice.** `matched` when a payment row names the same contributor, date and
  amount, ignoring only letter case and surrounding spaces. `not_yet_on_a_report` only when the end
  of the latest report this filer has filed in our copy of the catalogue is known and the gift is
  dated after it; the page then prints that date. `no_exact_match` for every other notice, which
  names no cause and never says the gift is missing.
- **Matched-payment action.** The notice control opens and focuses a payment within the
  current screen, so it is a native button supporting Enter and Space. Keep the visible
  sentence and existing arrow layout. The action label and arrow use the neutral color
  in [design-principles.md](../design/design-principles.md); official PDF links remain green
  destination links. The accessible name starts with the exact visible sentence, followed
  by the existing date-and-contributor instruction, with a period after each sentence.
  This preserves the words needed for voice activation under
  [WCAG 2.5.3](https://www.w3.org/WAI/WCAG22/Understanding/label-in-name.html).
- **Amendments.** The catalogue's amendment marker for a notice file above 0 marks it amended; the
  row shows the latest filing with its earlier value kept readable on the record.
- **A disclosure statement** is filed by an unregistered association giving to an
  independent-expenditure committee or fund, naming where the money for that gift came from. The
  recipient's catalogue lists statements under each report as numbered files, and **the number
  restarts for every report**: a statement is (recipient, year, report period code, number), and its
  PDF address takes that period code (`period=A` for a committee's 1st Quarter report through `E` for
  its Pre-General). The code is read from the catalogue's `pdfs` row for the same report, never from
  the `disclosure` row, which says `D` whatever report it sits under. Measured on Restore Sanity,
  23 Sep 2026: 11 different documents across 4 reports. The catalogue never says which gift a
  statement names, and the PDFs are scanned images with no text layer, so everything past a
  statement's existence is entered by a person in
  `alethical/pipeline/data/disclosure_statement_readings.json`, signed with a reviewer of record, and
  stored only when the kept PDF's page images match the reading's fingerprint. PDFs are kept from
  filing year 2022 on; older statements are listed and link to the Board's own PDF. The Board's
  viewer does not hold every file its catalogue lists: for 4 statements it answers HTTP 200 with the
  whole body `Requested file not found.` (measured 24 Sep 2026: 20003 2022 E1, 30636 2022 YE1,
  30638 2022 D1, 41291 2025 E5). Such a statement stays listed with no kept PDF, is asked for again
  on each later run, and never fails the run; any other answer that is not a PDF still does.
- **Clearing saved answers.** Each of the job's 3 steps (notices, statements, readings) clears
  Cloudflare's saved copies of every `committees` and `campaign-finance/disclosure-statements`
  answer once it has stored something or re-dated its copy, through
  `alethical/pipeline/cache_purge.py`, and records in its stage summary whether clearing ran,
  was not armed, or failed. A failed clearing fails the step. The browser keeps no copy of a
  money record (`docs/operations/api-cdn-setup.md`), so once clearing is armed the next reader
  after a publish is served the new answer.
- **Attachment.** A statement attaches to exactly the payment row whose donor, date and amount the
  reading names, matched on the server against every Contribution row the committee has for that
  year, never against a filtered part of the list. Each row takes at most 1 statement, the earliest
  report's first. A reading may mark its document a repeat of an earlier one that states exactly the
  same donor, date, amount, box, sources and lines; the repeat is kept and never shown.
- **Statements not linked to a payment.** Every other statement for the year, including one nobody
  has read, is listed on its own card after the notices card, served independently of the payment
  list so no search, tab or list failure can hide one. An unread statement prints its fields as not
  yet read, never a guessed donor, date or amount. **No gift ever prints a line saying it has no
  statement.**
- **What a statement prints.** Box 3: the sources' names, cities and states exactly as the filing
  spells them, never a ZIP or street, and Lines A to C, where a blank line prints "Not reported",
  never $0. Boxes 1 and 2 list no sources. A statement whose gift is known and whose sources are not
  yet read shows as held, not read, beside the Board's PDF. The officer who signed a statement is
  never printed, and nothing implies a source controls the committee, caused its spending, or gave
  any other gift.
- **Filed reports is unchanged.** It reads only the catalogue's reports, so neither kind is listed
  there or counted as a report.

### 7.1 What a signed report page must do

Everything above governs a **record** surface. A signed research report is the one surface
allowed to add records up across members and to name a pattern, under the conditions in
[`.claude/rules/grounded-answers.md`](../../.claude/rules/grounded-answers.md) rule 13
That rule carries the permissions and their conditions, including the publishing order that
separates posting a report from listing it publicly; this subsection carries the display half,
and it describes **what a report page must do**. The current reading and publication
contract is in
[published-writing-decisions.md](published-writing-decisions.md).

- **The masthead sits above the first claim** and names 2 things: the publication date and the
  date its records run through (20 Aug 2026). Authorship and the filing bodies moved into
  the report itself — the site is the author, and the sources block names every body used. The
  known cost: a reader arriving from a search engine no longer sees which filing bodies the page
  used until they reach the sources block.
- **The never-rank-members rule above has exactly one exception**, and it is this surface: a
  signed report may total and compare across members. No record surface may, for the reason the
  rest of §7 gives — two filing calendars make a side-by-side comparison of amounts a comparison
  of schedules.
- **A report is a snapshot of its records-through date, never silently edited.** When the Board
  holds filings newer than that date, the page carries a dated newer-data notice. When a figure
  itself is corrected, the text is updated to the corrected figure and the wrong one is gone
  (25 Aug 2026); a dated correction note at the top says what changed, and it leaves
  the page's metadata entirely so a stale number cannot travel in a preview or a search result.
- **Share previews carry the title and the two dates only** — never a claim, never a derived
  label. **Ordinary search-engine snippets of the body stay on**, never suppressed: a snippet always
  links to the page holding the method, and suppressing body text on a transparency product reads
  as hiding the thing it publishes.
- **Links run one way.** A report links out to the committee and member records it read. No record
  page ever links back to a report. The record is what was filed; our reading of it belongs where
  the byline is.
- **A report names the committee it read.** A person's name attaches to a committee only through a
  confirmed link (§5.1), on this surface exactly as on every other.
- **There is no second copy of a report, and no download control offering one**
  ([PR #1720](https://github.com/alethical-org/alethical/pull/1720)). The page is the report; a
  reader who wants one prints it. Two copies of one report and no way to tell which is current
  is the failure this product exists to avoid.

**Two arithmetic traps a cross-member figure falls into, both measured on the first report's own
draft ([#1687](https://github.com/alethical-org/alethical/issues/1687), recomputed 19 Aug 2026).**
Neither reached a reader: the recompute was run against the design-handoff draft and the piece
that published carries none of the flagged figures. They are written here rather than left on the
issue because both are traps for whoever writes the *next* one, and an issue is the wrong home
for a rule somebody needs while doing arithmetic 3 months from now.

- **A party label on a candidate committee is not that party's money.** The draft's "$1.5 million
  for all minor parties" reproduced at $507,493, differing by 3×, and reaching the draft's figure
  needed 17 judicial candidate committees whose `cf_filer.party` reads `N/A` — Supreme Court,
  Appellate Court and District Court candidates, for non-partisan offices. Any figure added up by
  party has to say which side of that line it drew, because the field will happily be grouped by
  and the grouping means something different for a party unit than for a candidate.
- **An eleven-year total built from named donors is not a total raised, and the shortfall differs
  by who is raising.** Minnesota only requires a donor to be named once their giving passes $200
  for the year (§2.3), so a named-donor total is a *fraction* of money raised: measured across the
  first report's years, about 58% for candidates against about 88% for the party machinery. A
  comparison between 2 such totals is therefore comparing 2 different fractions. That is what
  inflated the draft's machinery-versus-candidates ratio from roughly 1.4× to 2×: the direction of
  the claim survived, its size did not. This is rule 12's missing-versus-zero failure wearing an
  arithmetic hat, and the fix is the same, compare reported totals to reported totals or say in
  the sentence which coverage each side has.

**The under-development strip is a statement about the whole money section, so it stays on
every money surface until lobbying ships and then comes off all of them in one release
(13 Sep 2026).** Its sentence names a gap the section still has, so a page that drops
it while its siblings keep it makes the section say 2 different things about itself.
`apps/frontend/src/components/campaignMoney/UnderDevelopmentNotice.tsx` carries the mechanics:
deleting that file and its call sites is the whole removal, and it has no dismiss control, flag
or expiry, because shipping the work is what takes it down.

**A committee card never loses its route to everything we hold on that committee, least of all
in an empty year (13 Sep 2026).** That link sits inside the filing stamp's panel, whose subject
it shares. A year the committee filed nothing draws no panel at all, so in that year the link
draws under the card's heading instead of vanishing with the panel. The year with the least on
the card is the year a reader most wants the fuller record, which is why it is the one element
an empty year may not take with it.

**A column heading never breaks a word. Where a drawn width and a drawn letter-spacing cannot
both hold, the letter-spacing gives way (13 Sep 2026).** Measured on the live refunds table at
375 pixels: the uppercase word CONTRIBUTIONS needs 103 pixels at 11px with 0.12em of tracking,
and the drawn 104-pixel column leaves 98 inside its padding, so the cell broke the word and
printed CONTRIBUTION above S REFUNDED. Tightening that band's tracking to 0.06em fits the word
with room to spare and changes nothing a reader can name, where widening the column would have
taken 5 pixels from the year beside it. The widths are what Design laid out and the tracking is
the half a build may adjust, so the tracking is what moves.

---

## 8. Row counts are measurements, not requirements

Every count in this document is what a file held on the date given. The contributions file
held 583,120 rows on 10 August 2026 and 583,152 on 11 August. It grows daily. No count here
is a target, a test fixture, or a thing to assert; each is evidence for the design, and the
snapshot model exists precisely because these numbers move.

---

## 9. Filed reports: where the official totals come from

Both questions [#1337](https://github.com/alethical-org/alethical/issues/1337) raised are
answered here, so §7's "two numbers" rule can be satisfied.

**The Board runs a per-filer totals service, and it has already resolved the amendment.** So
the official total is fetchable, and for the reports it covers nothing on our side decides
which version supersedes which. It does not cover everything (§9.5), and it is undocumented
(§9.3), so both of those are constraints on the design rather than footnotes.

Every measurement below was taken against the Board's own service on 11 August 2026. Where a
figure comes from a sample rather than a population, the sample is named.

**The standing rule for everything in this section, because every failure it has shown us answers
200 and looks like data.** A stale year, five refusal shapes, a wrong `period` code, an empty body:
none of them arrives as an error.

> Nothing from this route may be displayed on the strength of the request alone. Where the response
> carries a field that independently confirms what was asked — the coverage end for the period, a
> `%PDF` header for a document — **that field is the gate and the request is not**. Where it carries
> none, the guarantee has to come from the request instead, and must be stated as such. The financial
> response identifies no filer, so which committee a figure belongs to rests entirely on the
> registration number we sent: it is carried through from a human-confirmed link (§5.1) and never
> re-derived from a name at query time.

The second half of that is not a hedge. Measured across four requests, the financial response carries
**no registration number, no committee name, and no filer identifier of any kind** — filers 11880 and
18472 return structurally identical documents differing only in their amounts. So a rule promising
that a field always confirms the request would create false confidence exactly where none is
available, which is why both halves are stated.

### 9.1 The route

`POST https://cfb.mn.gov/reports-and-data/viewers/campaign-finance/<viewer>/api`

| filer kind | `<viewer>` |
|---|---|
| candidate committee | `candidates` |
| party unit | `party-unit` |
| political committee or fund | `political-committee-fund` |

Form-encoded body — one filer, one two-year window per call:

```
id=11880
year=2025
year_data[ElectionSegmentStartDate]=2024
year_data[ElectionSegmentEndDate]=2025
tabname=financial
```

**A `Cookie` header naming `PHPSESSID` is required, and it is not a session.** Omit it and the
server answers **403** with an Apache HTML error page. In the requests tested, `PHPSESSID=`
with an empty value answered 200, and so did `PHPSESSID=zz`, while `Cookie: x=y` still answered
403. No login, token, `Referer`, `User-Agent` or `X-Requested-With` changed any outcome. That
is an observed effect, not a published contract: the Board could start checking the value at
any time, and every request would then 403 (§9.3).

**Sending the same parameters as a GET query string returns HTTP 200 and `[]`.** Omitting both
`year_data` values returns HTTP 200 and `{"tabcontent":"<p>No information found for
Financial</p>"}`. Whether each `year_data` value is independently required was not tested.
Both are silent false passes of the kind §2.1 already documents for the bulk downloads, and
they are why §9.3's content checks are not optional.

The response is `{"tabcontent": "<table>…</table>"}` — **money inside an HTML table inside
JSON.** This investigation found no structured counterpart. Other tabs on the same endpoint do
return structured data alongside their HTML (`tabname=reports_data` returns the report
catalogue §9.6 relies on), and the separate list service in §9.7 returns pure JSON, so the
absence here is specific to the financial tab rather than to the Board's site. Every row is
`<th>label</th><td>$amount</td>`.

All 407 measured sitting-legislator committee-years carried the same 17 lines: beginning cash
balance, most recent report through, individuals / lobbyist / committee-fund / party-unit /
other contributions, public subsidy payments, loans payable income, miscellaneous income, total
receipts, campaign expenditures, noncampaign disbursements, other expenditures, total
expenditures, ending cash balance, unpaid bills and loans. **Three of those labels embed a
date** ("Ending cash balance as of 12/31/2025"), and the date is not always 31 December — one
committee-year read 11/16/2025 — so match on the label's stem, never on the whole string. The
12 sampled party units and 12 sampled committees or funds carried a single "Contributions
received" line in place of the five contributor-type lines, plus their own disbursement
categories; this sample did not rule out a rarer label. **It was later checked against the full
population twice, and both checks found no label outside this set:** the first full production
run read every one of the 1,603 registered filers of every kind and logged zero unknown labels
(issue #1408, 2026-08-12,
[`data-ingestion-onboarding.md` §H2](../product-onboarding/data-ingestion-onboarding.md)); a
second, independent read of the current register — 299 party units and 529 political committees
or funds — confirmed the same thing again on 2026-08-25 (issue #1757, §9.9).

**One of those 5 contributor-type labels is shorter than the line it names, and it is the
party-unit one.** The Board's summary calls it "Party unit contributions". The line is the total
of the filed report's **Schedule A1 - PTY/TERM PCC**, whose own printed heading is
*"Contributions from Political Party Units and Terminating Candidate Committees"* — so a
candidate's own committee winding down and handing its closing balance to their next committee
belongs on that line, correctly, under a label that names half of what the line covers. Filer
19520's 2026 report itemizes exactly one entry there, $3,000.00 from `Napper, Diane House
Committee` (19121), and filer 19512's itemizes $2,851.97 from `Pafko, Frank Senate Committee`
(18920): both are a person's own earlier committee, not a party unit.

**So a surface that ever splits a candidate committee's money in by these 5 lines names that
line for both givers**, never as party money alone. There is no such surface: no API route and
no screen reads a `cf_filing_figure.line_key`, and `reported_contributions` sums all 5
contributor lines, so which of them holds a payment cannot move a published total. What a reader
sees against an individual payment is the bulk download's own `contrib_type` column, which reads
`Candidate Committee` on these transfers — filer 19520's payments list prints that.

**Measured, and the figures are the reason this is a source behaviour rather than 2 odd filings**
([#1836](https://github.com/alethical-org/alethical/issues/1836), 2026-09-01). Every stored
candidate-committee report document that prints the schedule at all — **580 of 1,411** — prints
that same heading, and none prints another. On the filings side, **74** of the 1,395
candidate-committee filer-years in the live snapshot carry itemized candidate-committee cash and
no itemized party-unit cash, and the party-unit line equals that candidate-committee money to
the cent on **65** of them and covers it on **71**; the 3 that read $0.00 are filer-years whose
every reported line trails the download, which is §2.3's part-year effect and not a
counter-example. Across the **110** filer-years where reading the label literally and reading the
schedule's full name give different answers, **101** fit the schedule and **0** fit the label.

**That stem rule is for the cash-balance figures, not for a period end. The period end is a
served field.** The report catalogue (`tabname=reports_data`, §9.6) returns **`CutOffDate`** per
report as a clean value — `2026-07-20 00:00:00` — so nothing needs a date parsed out of a label to
know when a period ended. Read as an instruction to implementers, the paragraph above looked like
the only route to one, and it is not.

**It is never empty: 0 of 1,707 reports**, across 130 legislator committees and filing years 2009 to
2026, including 1,041 reports from before 2023. Checked for null and for whitespace-only, because an
absent value in a fixed field list arrives as an empty string rather than a missing key. So a surface
that cannot resolve a period **end** is a defensive state rather than an observed one; a surface that
cannot resolve a **start** is the ordinary fallback, since no start is served at all.

**The catalogue's full field list, so what it does not carry is settled rather than unchecked.**
Per report: `RegisteredEntityID`, `RegisteredEntityType`, `ReportType`, `FilingYear`,
`as_2DigitYear`, `ReportName`, `PrePrimaryReport`, `PreGeneralReport`, `YearEndReport`,
`SpecialElectionindicator`, `SpecialElectionDistrict`, `TerminationDate`, `TerminationYear`,
`District`, `NoticePeriod`, `CutOffDate`, `amendments`. **No period start is served anywhere**, and
`NoticePeriod` is a flag reading `1` rather than a date.

**`TerminationDate` and `TerminationYear` belong to the registration, not to the report they arrive
on, so they are the same field §5.1 uses and not a second source for it.** One value is repeated onto
every report row: 28 of 28 rows null for filer 11880, 13 of 13 null for 18453, and all 16 rows for
18472 carrying `2026-07-28`. **That repetition is a trap.** Filer 18472 has reports back to 2019 and
every one of them carries the 2026 termination date, so read as "this report terminated the
committee" it is wrong on 15 of 16 rows. It means "this registration is terminated, as of this date",
and says nothing about the report it is attached to. §7 turns the same fact into a display state.

**Read termination from any row, and never infer it from `TerminationYear`.** It is present on every
report row of a terminated filer, not only the final one: across 12 filers carrying one, 16 of 16,
17 of 17, 8 of 8, 6 of 6 and so on. So a profile takes it from whatever year's row it already holds
and needs no extra query. And `TerminationYear` is **never** set while `TerminationDate` is empty — 0
cases in 1,707 rows — so the date is the field to read and the year is a derivative of it.

**A terminating committee files its final report at termination, not at the period's end, and that
confirms §9.6's null-array signal rather than breaking it.** Filer 18472's 2026 year-end is catalogued
with a cutoff of 12/31/2026 and serves a real document today, months early, carrying
`amendments: ['0']`. So `['0']` means *filed* even while the nominal period is still open, which is
exactly what the signal claims; a null array still means never filed. This was checked specifically
because it looked like a counter-example.

**Each contributor-type line is that schedule's itemized plus non-itemized total, from the
effective version.** Checked line by line against the documents for two filers. Senator Scott
Dibble's committee (15667), 2024: the route's individuals $4,869.59 equals the report's
$2,600.00 itemized plus $2,269.59 non-itemized; lobbyist $200.00 equals $0.00 plus $200.00;
committee/fund $750.00 equals $250.00 plus $500.00. Its campaign expenditures and noncampaign
disbursements match their schedules the same way.

**"Most recent report through" is the figure's coverage end, and it is the only guard against
publishing the wrong year entirely.** State the guard before the caption, because the caption is
what it looks like and the guard is what it does.

**The route ignores the year you ask for when that year has no report.** It answers 200 with the
most recent report's figures instead: no status, no empty block, no marker, and nothing in the
response different except this field. Measured on 8 filers holding a 2025 report and no 2026 report
at all, each queried at both years:

| filer | 2025 answer | 2026 answer |
|---|---|---|
| 16697 | through 12/31/2025, $22,502.00 | identical |
| 17075 | through 12/31/2025, $12,050.00 | identical |
| 17532 | through 12/31/2025, $10,940.00 | identical |
| 17686 | through 12/31/2025, $3,550.30 | identical |
| 17860 | through 12/31/2025, $0.00 | identical |
| 18020 | through 12/31/2025, $8,886.63 | identical |
| 18157 | through 12/31/2025, $4,970.00 | identical |
| 18168 | through 12/31/2025, $14,329.00 | identical |

8 of 8, and filer 18472 the same: a 2026 request returns 12/31/2025 and $9,455.00. **Note filer
17860**: a genuine reported $0.00 for 2025, returned again for 2026, so the failure is not detectable
by treating zero as absent either.

**So the rule is: a figure may not be rendered for a requested year unless the returned coverage end
falls inside that year.** Otherwise the year has no data and §7's empty state applies. Then, and only
then, print this date beside the figure — which is also what makes §7's no-ranking rule enforceable
per figure rather than per page.

**And this route does not return a terminating committee's final report**, even where the catalogue
serves that report's document today (§9.6). So the population §7 most needs an empty state for is
exactly the population this route answers with stale money.

**The totals route can lag the report document by more than a week, so it does not always serve the
effective version.** Filer 19086's 2026 pre-primary report was filed empty on 1 August 2026 and
amended on 10 August to itemize $20,750.00. Read live on 18 August, the route still reported $0.00
received, $0.00 spent and $1,472.95 at both ends, with its own "most recent report through" reading
20 July 2026 — 8 days after the amendment was being served as a document. The bulk download already
held the $20,750.00, matching the amended filing to the cent. **So a committee-year whose 2 official
figures appear to contradict each other may only be a stale total**, and the 2 states must not be
shown to a reader as the same thing: one is a fact about Minnesota's publishing, the other is a figure
that will correct itself on the next load. The stated-split check already separates them without being
told to — it read the document's $20,750.00 and recorded `reader_unproven`, because the route offered
nothing to prove the reading against, which is a different verdict from `disagrees`. **§6 turns on
knowing which version is effective, so read that rule with this one: the effective version is
established from the report catalogue, never from this route's figure.**

### 9.2 What it costs, and how far back it reaches

Median response 0.36 seconds over 20 timed calls. At the 0.25-second spacing used throughout
this investigation, **209 sitting legislators take about 2 minutes and roughly 1,600 filers
across all three kinds take about 16 minutes.** It is still 1,602 separate requests.

Roughly 1,200 requests were made to the Board across about two hours on 11 August 2026 with no
refusal, no throttling and no block observed. That is evidence about that day's behaviour, not
a rate limit we have been told.

It reaches back further than anything else we have. For filer 12604, totals were returned for
every two-year window tested from 2026 down to **2009** — against bulk downloads that start in
2015 and report PDFs that start in 2023 (§9.4). Only that one filer was walked back that far.

### 9.3 It is undocumented, so the checks are the design

The Board publishes no promise that this route exists, keeps its address, keeps its request
fields, keeps the cookie behaviour, or keeps the table's shape. **HTTP 200 therefore cannot
count as success.** A release that reads these totals must stop entirely — not degrade — when
any of the following fails:

- The response parses as JSON and carries `tabcontent`.
- The requested calendar year appears as a block heading.
- Every label is one this design knows, no label is missing, and no label repeats.
- Every value parses as money.
- A fixed set of test filer-years still returns the figures recorded here, including the two
  amendment cases in §9.6, which is what detects a silently changed resolution rule.
- Totals have not moved more than a sane band from the last accepted release, per §4.3.
- The returned coverage end falls inside the year that was requested (§9.1). This is the check that
  catches the route's own most dangerous behaviour, so it belongs in the release gate and not only in
  the display layer.

**Four content shapes for this route, and only one of them is data.** The normal answer is 17
labelled rows, about 4,325 characters. `No information found for Financial` comes back when
`year_data` is omitted. A bare `[]` comes back from a GET. And **an unknown filer id fails loudly**,
which is the one piece of good news here: 151 characters reading `Data not available` for each year,
returned identically for id `99999` and for id `0`, and clearly distinguishable from a real answer.

**Keep the raw response bytes for every accepted release**, in the store §4.5 defines, and
covered by the second copy there like everything else in that store. If the Board's HTML changes
later, a published figure cannot otherwise be traced to the response that produced it. The
second copy was **not** happening for the first week these archives existed — the mirror named
one table and this was not it, so `cf_filing_snapshot.mirrored_at` read 0 of 2 while the bytes
sat in a single bucket that no database backup covers (#1501).

**When the checks fail, keep publishing the last accepted totals with their existing freshness
date and withhold the new ones.** There is no second bulk source to fall back to: the report
PDFs cannot serve the population (§9.4), and no other route carries these figures.

**A refresh takes minutes, and an amendment can land inside that window.** A filer read at the
start and a filer read at the end may sit on either side of a new filing. This is the same
hazard §4.1 already rules on for the bulk files, and the same answer applies: the totals fetch
is part of one dated release, and figures from different fetches are never shown together.

### 9.4 Report PDFs are a fallback, not a route

The Board's pages link a PDF for every report back to 2009. Many of those links do not work,
and they fail in the way §2.1 warns about: **HTTP 200 with a 30,424-byte HTML page** and no
error status. Reproduced from the Board's own page in a browser with its own session, so this
is the source's gap and not our misuse of it.

**There is no boundary by year, and this paragraph asserted one for 3 weeks.** It said "2022 and
earlier gave 0 of 69" and put the boundary at 2023. Both are wrong.

**A first attempt to correct it, landed 1 Sep 2026 in
[PR #1898](https://github.com/alethical-org/alethical/pull/1898), put a table here whose columns were
headed "served" and were in fact counts of `cf_filing_report.filed_date`. A filed date and a served
document are different facts, and the table was wrong by 4.7x in one cell.** Caught the same day by
the session `alethical-be`. Written out rather than replaced silently, because it was used to overturn
somebody else's finding, and a wrong correction of a correction is worse than the error it replaced.
Corrected figures, all read from the live database on 1 Sep 2026:

| year | report kind | catalogued | filed | carry a filed date | documents we hold |
|---|---|---:|---:|---:|---:|
| 2026 | year-end | 7 | 7 | 7 | 7 |
| 2026 | every other type | 2,376 | 2,249 | 2,223 | 1,246 |
| 2025 | year-end | 1,362 | 1,309 | 1,269 | 1,277 |
| 2025 | every other type | 320 | 318 | 0 | 0 |
| 2024 | year-end | 1,171 | 1,125 | **236** | **1,113** |
| 2024 | every other type | 3,133 | 3,022 | 0 | 0 |

`catalogued` is every `cf_filing_report` row; `filed` is those carrying an amendment record, which is
the Board's own signal that a report was filed (§9.6); `carry a filed date` is `filed_date`, set only
where a document was read AND its received stamp parsed; `documents we hold` is `cf_report_document`,
which is content-addressed and retained indefinitely (§4.5) and therefore spans every run this
project has ever made rather than one.

**Read the 2024 year-end row, because it is the whole lesson.** 236 carry a date and **1,113
documents are held**, so the Board served at least 1,113 of the 1,171 — about 95%, not the 21% the
old table implied. The 236 is a count of how far one interrupted run got, not a rate of availability.
And it fails the other way too: 2026's other types show 2,223 dated against 1,246 held, because the
backfill reads a date out of a document without keeping the document. **So a filed date measures
whether the Board recorded a receipt date we could read, and never whether it serves the document.**

**The rule still holds, and it rests on direct probes rather than on that table: the current cycle's
reports are served whatever their type, and an older report is served only if it is a year-end.**
What actually establishes each half:

- **Non-year-end older reports are refused.** 30 of 30 sampled 2022 and 2023 non-year-end reports
  answered the 30,424-byte page, across all 5 non-year-end types the catalogue names
  ([#1886](https://github.com/alethical-org/alethical/issues/1886)), plus 3 of 3 measured here (filer
  17868's 2022 pre-primary, filer 11880's 2022 pre-general, filer 12604's 2023 pre-primary). For 2025
  the whole population was asked and refused: 318 filed non-year-end reports, 0 dated and 0 documents
  held. **The 2024 equivalent is not evidence** — that run stopped partway through 2024, so its 0 of
  3,022 counts reports nobody asked about as refusals, which is the same mistake in a different cell.
- **Older year-end reports are served.** 1,113 documents held for 2024 alone, 1,277 for 2025, plus
  filer 17868's 2023 year-end at 22,855 bytes and its 2022 year-end at 719,590, and 9 of 9 2022 and
  9 of 9 2023 year-end reports across all 3 filer kinds (#1886).

**Two claims that came with the bad table are withdrawn.** "Availability varies per filer-year, so
the only way to know is to ask" rested entirely on the 236, and at 95% there is no such variance to
report. And "pre-general reports are served in no year at all: 0 of 1,041" is a count of reports
carrying no date, not of refusals; pre-general has 1,062 catalogue rows across 2024-2026 and 0
documents held, which is consistent with never being served and equally consistent with never being
asked. It stays an open question.

**The population figure in that paragraph was also wrong.** It said the backfill asked for "every
filed 2024-2026 report, 9,236 of them". 9,236 is the count of filed reports from **2023** onward,
which is what the run targeted; 2024-2026 alone is **8,030**, and the run stopped inside 2024 without
reaching them all. The old figures this paragraph replaced ("27 of 110", "pre-primary 7 of 25") remain
a true account of one 110-report sample, too small to have found the shape.

**So nothing before 2024 has been swept**, and the 1,206 filed 2023 reports we hold no document for
are worth asking about rather than assumed gone.

The request, when it works:

```
POST https://cfb.mn.gov/rptViewer/Main.php?do=viewPDF
searchType=Candidate&downloadpdf=true&year=25&type=pcc&period=YE
  &se=0&regnum=20008&amend=2&disc=&date=&show=0
```

`type` is `pcc`, `ptu` or `pcf`; `period` is `C` (pre-primary), `E` (pre-general) or `YE`
(year-end); `se` is the special-election flag. **Check that the body starts with `%PDF`** —
nothing else in the response distinguishes a document from the error page.

**`period` takes the catalogue's own `ReportType` verbatim. Those three values were an incomplete
list, not a restrictive one.** The catalogue returns three more across 1,707 legislator reports — `A`
(31, pre-primary under an older name, "2010 15th Day Pre-Primary"), `B` (31, pre-general under an
older name) and `G` (1) — and **all three return real PDFs**: `A` and `B` on filer 19273's 2026
reports, `G` on filer 19259's, at 17,170, 17,644 and 19,750 bytes. So those 63 reports are reachable
and are not a cause of a missing prior figure. Pass through whatever type the catalogue names.

**The route needs the `PHPSESSID` cookie and answers a hard 403 without it**, which is the one
failure here that is not soft and not 200: 18 of 18 requests answered 403 with no `Cookie` header and
18 of 18 served a document with it (#1886), reproduced here on filer 11880's 2026 pre-primary — 403
naked, 200 and a 20,133-byte document with the cookie. The code has always known this
(`post_form`'s docstring, and `classify_document`'s `http_error` outcome); this section did not say
it, while opening its list with "all HTTP 200".

**There are five soft-failure shapes, all HTTP 200, and only one of them is HTML.** The 30,424-byte
HTML page above is one. The rest:

- `File requested has not been released.  Try back on 02/02/2027 at 8am` — plain text, 68 bytes. The
  report exists and is scheduled. Returned for a 2026 year-end on 5 of 6 filers tested.
- `The file requested has not been released.  Files are available at 8am following the due date.  If
  you believe that this report should be available please contact the board.` — plain text, 172 bytes,
  returned for `period=C` on a filer whose 2026 pre-primary is type `G`, so **this is also what a
  wrong `period` code looks like**: not an error, a polite plain-text no.
- `Requested file not found.` — plain text. What an **overdue** report returns. Measured across every
  2026 pre-primary report in a 1,707-report catalogue, cutoff 20 Jul and due 27 Jul, read 16 days
  after the deadline: 97 served a real PDF, 2 gave this line (filers 18530 and 18767, unchanged when
  retried at `amend=0`), and **0 returned a stale "try back on" a date already past**. That last count
  is the one that matters, because a stale future-tense date would be worse than no date at all.
- An **empty body**, 0 bytes, on one 2014 year-end.

**The catalogued effective amendment index is not always the one the Board will serve, and stepping
down rescues the document.** Filer 20994's 2024 year-end is catalogued at amendment 2: index 2
answers the 25-byte "Requested file not found", index 1 serves 21,607 bytes and index 0 serves
21,262. Sampled across 45 unheld year-end reports catalogued at amendment 1 or higher, 43 served at
that index and 2 refused, and stepping down rescued a real document from each (#1886). This does not
contradict §9.6's rule about which version is *effective* — it adds that anything asking only at the
catalogued index silently keeps less than it could.

**A served document is not proof the filer kind was right, and an all-indexes `not_released` is the
signature of a wrong one.** Filer 20994 asked as `ptu` and as `pcf` returns byte-identical documents
at every amendment index, same sha256, so those 2 do not narrow the answer at all. Asked as `pcc` it
returns the 172-byte `not_released` at every index. That is worth naming beside the note above that
the same 172-byte variant is what a wrong `period` code looks like: **both a wrong filer kind and a
wrong report type are polite plain-text refusals rather than errors.** Verified here by getting it
wrong: filer 17868's year-end reports read as unavailable until asked as `pcc`, which is what that
filer is.

**A sixth shape, and it is not a refusal: a document that is a scan.** Filer 13481's 2025 year-end
answers with 1,511,095 bytes starting `%PDF` over 1 page, and `pypdf` extracts **0 lines** from it;
its 2023 year-end is the same. It passes the `%PDF` rule correctly, because it genuinely is the
document. So any figure or date read out of a document needs a "served but unreadable" outcome
distinct from all 5 refusals above, or a scan reads as a filing that states nothing
([#1670](https://github.com/alethical-org/alethical/issues/1670)).

**The third of those is the genuine third cause of a missing prior figure**, and it is worse than the
one it replaced, because **a check testing "is the body HTML" passes four of the five as success**, and
one testing "did I get bytes back" passes four as well. §9.4's `%PDF` rule catches all five. It has now
earned itself three times in two days, each time against a shape nobody had imagined.

**And the same failure hands us a served release date, per filer, per report.** "Try back on
02/02/2027" against a calendar due date of 1 Feb 2027, with the second variant stating the rule
outright: files are available at 8am following the due date. That looked like a per-filer answer to the
question [#1375, establishing which filing calendar applies to each sitting
legislator](https://github.com/alethical-org/alethical/issues/1375), was opened to hand-transcribe.
**It is not, measured on the full population (#1375, 13 Aug 2026): 1,261 filers carry a catalogued 2026
pre-primary and not one filer of any kind carries a 2026 pre-general, though it is due 26 Oct.** Nothing
served can name the next report, so the hand-transcribed calendars were necessary after all and shipped
in [PR #1481, the filing-schedule module that names each committee's next
report](https://github.com/alethical-org/alethical/pull/1481). The served date remains useful for the
report it does name. Limits worth
keeping in view: 6 filers, one report type, one day, and an undocumented route. **The sixth filer is
the corroboration worth noticing** — 18472 returns a real 2026 year-end PDF because a terminating
committee files its final report early, which is §7's closed-committee state arriving independently
from a different route.

**The per-filing route is a validation path, not a display path.** §9.5 derives the non-itemized
figure by subtraction, and a subtraction that comes out *positive but short* publishes silently: a
gap in our rows lands in the "not itemized" bucket and looks ordinary. So each release compares the
derived split against the filing's own stated split, and §4.3 blocks publication on a mismatch.
**Check every filer-year on screen, not a sample.** The population is one report per sitting
legislator per year, about 209 documents and roughly 420 requests for a single year, which runs in
one pass; a sample sized for a random failure rate is the wrong instrument here, because the failure
this guards against is narrow rather than systemic and only checking a filer catches that filer.
Measured on the full 2025 population, 199 of 202 ordinary legislator-years reconcile exactly and
the 3 that do not are all short in our rows, the direction nothing announces. Special-election
filers are excluded from this comparison and handled by §9.5, since their regular report covers
only part of the year.

**A filer-year whose rows match a superseded version is a failure, not a pass.** §9.1's route
returns the effective version's totals while the bulk file may hold the superseded version's rows
(§2.1), so subtracting one from the other produces a figure belonging to no filing. This is §6's
rule reaching the display through the data rather than through a query, and it is the main thing the
split check catches in practice. The instinct to relax the check here is the wrong one: "our rows
match the original exactly" sounds like a reconciliation that passed and is the clearest evidence
that it did not.

**The checker validates itself before it may block anything.** Read the figures by schedule code,
never by position: a filer with no lobbyist money has no `A1 - LOB` block, and a position-based
read returned $20,754.27 for a filer whose reported figure is $6,002.62. The self-test is exact and
costs nothing extra, because each contributor-type line the route returns equals its
`Schedule A1 - <code>` block's itemized plus non-itemized total. When the parser's figures and the
route's disagree, the parser is wrong and the check reports itself broken rather than failing the
release.

Three parser bugs have been caught this way, and the third is the one that argues hardest for the
rule: an expenditure parser returned **zero rows for all 4 filers**, which looks exactly like the
data being absent rather than like a bug, and the cause was a pattern that assumed contribution
row shape (expenditure rows put the purpose text between the date and the amount). A wrong number
invites suspicion; "no data at all" invites a conclusion about the source. None of the three was
found by reading the code.

**The self-test is sharper for candidates than for party units, and the parser trap is the reverse.**
A candidate committee's route response carries up to 5 contributor-type lines, each of which must
match its own named schedule, so a parser error is caught per schedule. A party unit returns one
combined "contributions received" line against its single `Schedule A1 - CR`, so there is one number
to agree on: the test still catches a broken parser but can no longer say which schedule broke.
Against that, **a party-unit document is where a heading-relative parser fails silently.** In the
Republican Party of Minnesota's 2025 report the schedule heading sits at line 104 and its totals at
line 1,924, because every itemized donor sits between them. Reading totals from near a heading works
on small candidate reports and finds nothing on a large party unit.

**Scaling it to every filer is the same job, three times over.** Most filers have no activity in a
given year: 200 party units and 283 committees and funds have 2025 rows, against 299 and 526
registered, so with the legislators a full 2025 pass is about **692 filers**. Document availability
is *better* on that side, not worse — 56 of 56 sampled year-end reports served, against the
wholesale pre-election failures §9.4 records for candidates.

**The amendment marker cannot be backfilled before 2023.** Superseded report documents are served
for 2023 onward only, so an older figure carries no "previously reported as" marker. Its absence in
an older year means the document is unavailable, never that the report was never amended.

**Every document read is kept, and this is a correctness requirement rather than a courtesy**
(#1501). The check recorded each document's sha256 and byte size and let the bytes go, which
left the evidence behind a $4,098,534 disagreement across 14 committee-years as the hash of a
file nobody held. This route is unreliable in exactly the way that makes keeping urgent: 27 of a
random 110-report sample returned a document and 83 returned an HTML page carrying HTTP 200, and
almost nothing before 2023 is served at all. So the copy taken at the moment of reading is the
only copy there will be.

- Stored in §4.5's store as `campaign-finance/report-document/<sha256>.pdf.gz`, recorded in
  `cf_report_document`, keyed on the **document's own sha256** — which is what
  `cf_stated_split.document_hash` already records, so a verdict resolves to its body by equality
  with no foreign key. A re-run of an unchanged document writes nothing; an amendment that
  changes the bytes is a new object rather than an overwrite of the one an earlier figure was
  published from.
- **Stored before the document is parsed, and whatever the parse finds.** A document our reader
  cannot read is the one most worth keeping, because it is the evidence for fixing the reader and
  the Board will not serve it again on request. A store wired in after the parse would keep
  exactly the documents nobody needs to re-examine.
- **The 4 provenance columns are duplicated from `cf_stated_split` rather than joined.** A
  verdict is keyed on the contributions snapshot and dies with it when a new download replaces
  those rows; a body is kept indefinitely, so it has to be able to say which filing it is on its
  own.
- **A document that cannot be stored is counted, and its verdict is still written.** The verdict
  came from bytes we genuinely received and it records their hash, so refusing it would throw
  away a real finding about real money over a storage fault. The run exits non-zero, which is how
  somebody learns the bytes were lost.

**What the backfill measured, which is the evidence this was needed.** By the time the backfill
ran on 18 August 2026, the unkept population had grown from the 1,277 documents #1501 measured on
13 August to 3,643, because the check kept running and wrote 2,366 more document-naming verdicts
in between — five more days of reading documents and keeping none. Of those 3,643, the Board
still served every one — **3,642 with the same bytes the check had read, and 1 with different
bytes**, an amendment filed in the days between, which means the bytes that verdict was written
against are permanently gone. Zero refusals is far better than this section's 27-of-110 sample
predicted, and the difference is age: every verdict-naming document had been served within the
previous week, while the sample drew on a catalogue going back years. The window for a free
re-fetch is real but short, and the 1 amended document is the measurement in miniature: the only
document not re-fetchable a few days later is the only one whose original bytes were not kept at
read time.

### 9.5 The non-itemized figure, and where the route is not enough

Rule 12 of `.claude/rules/grounded-answers.md` needs both numbers on the page. The route gives
the official total; the non-itemized figure is that total minus the itemized rows we hold.

**The subtraction reconciles exactly where it was checked at full precision.** Republican Party
of Minnesota (registration 20008), 2025: our itemized rows sum to $170,053.52 cash and
$5,751.39 in-kind, and the report states exactly those two figures as its itemized totals. The
report states $578,590.42 non-itemized, and $170,053.52 + $578,590.42 = $748,643.94, which is
what the route reports as contributions received. That is one committee-year at full precision;
the formula was not validated for every filer-year.

**How much money it recovers, across sitting legislators' committees:**

| | our itemized rows | official total | difference | share of official |
|---|---|---|---|---|
| 2024, 200 committee-years | $4,112,295.10 | $6,474,414.12 | $2,362,119.02 | 36.5% |
| 2025, 207 committee-years | $6,320,211.90 | $10,764,744.54 | $4,444,532.64 | 41.3% |

The **median** committee's own share was 40.3% in 2024 and 36.1% in 2025, so this is not a few
large committees pulling an aggregate. Senator John Marty's committee (11880) is a plain case:
one $1,000 itemized row for 2025 against an official $13,900.48.

Those differences are the plain population totals. Summing only the committees where the
official total exceeds our rows gives $2,535,932.08 and $4,636,791.82; the gap between the two
ways of counting is the negative cases below, and both figures are recorded here so a later
recount can tell which was meant.

**The subtraction goes negative on 10 of 407 committee-years, and a negative result is a failed
reconciliation, not a number to clamp.** §4.3 already says a failed reconciliation blocks
publication; that applies here. Do not print the derived figure for those filer-years.

**Every one of the 10 is a special-election candidate, and that is the cause.** A candidate who
runs in a special election files a whole second report series, flagged
`SpecialElectionindicator = 1`, and **this route reports only the regular series.**

**Both reports are fetchable, and together they are the year — but only from the special series'
own start.** Measured across 5 special-election filers (18453 in 2024; 19193, 19205, 19223,
19229 in 2025), each series serves a PDF at its highest amendment index, and **the regular
year-end begins the day after the special series ends in all 5**. Filer 18453, 2024: the special
series covers 1 January to 25 November and states $171,992.26 itemized and $110,977.67
non-itemized; the regular year-end covers 26 November to 31 December and states $250.00 and
$67.20; the route returns $317.20, which is exactly the regular pair, and our bulk rows sum to
$172,242.26, which is exactly $171,992.26 + $250.00. **The bulk file covers both series; the
route does not.**

**The pair does not always start on 1 January, and the start is served nowhere.** 3 of the 5
begin on 1 January; 19229 begins on its registration date and 19223 begins on 11 July, **5 days
before it registered**, while 19205 registered on 20 March and still reports from 1 January. So
a surface prints the period read off the report and never says "2025" where it means "11 July to
31 December 2025". §9.1 records the catalogue's full field list: there is no start date in it.

**But it appears to be derivable, on one confirmed case.** The regular series looks to begin the
day after the latest special-election cutoff. Ann Johnson Stewart's 2024 catalogue entries carry
`CutOffDate` 2024-07-30, 2024-10-22 and 2024-11-25 with `SpecialElectionindicator = 1`, and
2024-12-31 with the flag clear; 25 Nov + 1 day is 26 Nov, which is exactly the start this section
documents for her regular year-end. The flag separates the two populations at read time, so no
stored marker is needed to know which rule applies, and for every other filer the start is 1 January
by statute (§9.6) rather than by assumption. **Confirmed on one filer-year only** (§9.9), so treat it
as an observation to verify across the population before a build depends on it — and note it is the
sort of rule that would fail silently, since a wrong start still renders as a plausible date range.

**Read the figures by schedule code, never by position.** Each contributor-type line equals its
`Schedule A1 - <code>` block's itemized plus non-itemized total, confirmed line by line against
the route for filer 19223. A filer with no lobbyist money has no `A1 - LOB` block, so the blocks
sit at no fixed offset; reading by position returned $20,754.27 for a filer whose reported figure
is $6,002.62.

So for a special-election filer the year's official total is assembled from both series' reports
(§9.4). It may never be printed from this route alone, and until that assembly is built the year
reads "Not reported" rather than showing the regular series as if it were the whole year.

**11 of 418 requested committee-years returned no financial block at all.** That is consistent
with a committee that filed nothing, but the response alone cannot tell that apart from a bad
request or a changed route, because both also answer 200 with no block. Corroborate against the
filer's report list (§9.6) before showing "Not reported".

### 9.6 Which version is effective, and the bigger trap underneath it

**A year's reports nest.** Before amendments matter at all: every report in a calendar year
restates everything since 1 January, so a year's reports are overlapping snapshots, not
consecutive periods.

Minnesota Statutes 10A.20 subd. 4 (Period of report): "A report must cover the period from
January 1 of the reporting year to seven days before the filing date, except that the report
due on January 31 must cover the period from January 1 to December 31 of the reporting year."
The Board says it again in plain words in its candidate handbook: "Each reporting period
includes all contributions received during the year, not just the contributions received since
the last report," and "The report must include all transactions from January 1 through the
cutoff date of the reporting period." Confirmed in the data: Representative Greg Davids'
committee (12604) filed three reports for 2024, cut off on 22 July, 21 October and 31 December,
all three beginning 1 January.

So within a completed regular series the year-end report is the final snapshot and the
pre-election reports are earlier partial ones. Adding a year's reports together counts most of
the money three times. Special-election series (§9.5), years still in progress, and years with
no year-end report each need handling of their own.

**Which amended version is effective.** For the filers and years the route covers, it has
already decided, and that is the answer we use. Two cases where the versions disagree, each
checked against the documents:

- Republican Party of Minnesota, 2025: the route reports general expenditures of $647,671.22.
  Amendment #2 states $647,671.22; the original and Amendment #1 state $646,371.22.
- Dibble's committee (15667), 2024: the route reports $4,869.59 of individual contributions.
  Amendments #1 to #3 state $2,600.00 itemized plus $2,269.59 non-itemized; the original states
  $2,194.59 non-itemized. The route matches the amendments.

In both, the route matches the highest-numbered version. Two checked filings are not proof of
its behaviour across all 367 multi-version reports, which is why §9.3 makes both of these
standing test cases.

**We still need the rule ourselves**, for three things the route cannot do: assembling a
special-election year (§9.5), citing the document a figure came from, and satisfying §6's
requirement to record the effective version and keep superseded ones readable. **The rule is
the highest amendment index for the key (filer, filing year, report type, special-election
flag).** The evidence:

- `tabname=reports_data` on the same endpoint returns, per report, an `amendments` array. It is
  highest-first in **366 of 367** multi-version reports in the 1,005-report catalogue.
- **One call returns a filer's whole history, not the year you asked for.** A 2025-scoped request
  for filer 11880 comes back with 28 reports spanning 2009 to 2026, so 130 calls covered 1,707
  reports. Scope the year on the way out, never in the request.
- **A null `amendments` array marks a report as never filed, and that is the cheap way to know a
  report is late.** Every filed report carries at least `['0']`. 3 rows of 1,707 carry null instead:
  the 2 filers whose 2026 pre-primary was 16 days overdue when it was measured, and one 2014
  year-end. So "this report is late" is answerable from the same call that supplies `CutOffDate` and
  `ReportType`, with no document request and none of §9.4's five soft failures to interpret. **2 for 2
  on the current period and untested historically**: the 2014 row returns an empty body, and since
  §9.4 establishes that documents are not served before 2023, that case cannot separate "never filed"
  from "too old to serve". One known-late 2023 or 2024 report would settle it.
- **Its report keys collide across filers, and the collision is silent.** Keying a collection on a
  report's own hash alone collapsed 130 filers to 29 and 1,707 reports to 57, with no error and no
  duplicate warning — a small number that reads as a small population. Key on `(filer, hash)`. This
  cost one measurement a near-miss: a correct finding on a thirtieth of the sample claimed for it.
- The exception is filer 17868's 2015 pre-special-election report, whose array is
  `['1','0','1','0']` — **duplicated entries**. Deduplicate before taking the maximum, and do
  not treat this catalogue as a clean version ledger.
- "Received by the Board" rises with the index in **21 of 21** version sets that could be
  tested. Five more could not be, and nothing before 2023 could be tested at all, because those
  documents are not served (§9.4). No contrary case was found; that is not the same as none
  existing.

**The received date is now stored, and it is the only filing date anywhere in this system**
([#1670](https://github.com/alethical-org/alethical/issues/1670)). The catalogue serves no date
a report was filed — 17 fields per report and none of them is one — so it cannot be loaded with
the rest of the catalogue. It is printed inside the document, on its own line, as
`Received by the Board July 24, 2026`, and `filed_date` on `cf_filing_report` holds it for the
effective version. `scripts/backfill_campaign_finance_filed_dates.py` reads it after a catalogue
load; a fresh load leaves the column NULL, and the script's first pass copies a date forward from
an identical report version in the retained previous snapshot, so a post-load run costs almost no
requests.

**Do not read the `Printed` line 1 line below it.** Both are dates in the header and only one is
when the Board received the report: filer 11880's 2026 pre-primary was received 24 Jul 2026 and
printed 27 Jul 2026. On filer 12682's 2023 year-end the 2 agree, which is what makes the near-miss
hard to notice.

**The day is sometimes zero-padded and sometimes not**, so a pattern taking only one form drops
half the corpus: filer 12339's 2025 year-end reads `July 01, 2026` and filer 11880's 2022 year-end
reads `June 1, 2023`.

**The stamp does not sit at a fixed line** — line 31 on a candidate committee and line 29 on a
party unit, because the header above it differs by filer kind. Same failure this section's
neighbours record for reading schedule totals by offset (§9.4).

**NULL is the ordinary answer and never means the report was unfiled.** The backfill targeted the
**9,236** filed reports from 2023 onward, stopped inside 2024, and left **3,735** carrying a readable
date. §9.4 carries the shape: the Board serves an older report only if it is a year-end, and the 318
filed non-year-end 2025 reports were asked for as a whole population and refused as a whole
population. **The equivalent 2024 figure is not evidence of refusal**, because the run stopped before
reaching most of them, and a NULL there counts an unasked report. A further **2 of 38 documents in a smaller
54-report probe were scans `pypdf` reads as 0 lines**, which is the one cause that survives a served
document.

**Do not read those per-year totals as availability.** "All 9 sampled 2021 reports and 5 of 9
sampled 2022 ones returned the HTML page" is a true account of that sample and invites exactly the
wrong inference — that older years are closed. They are not; the 4 served 2022 reports in that same sample were all year-ends, which is the shape the
sample was too small to show. **2023 was never asked at all**: the chunked run stopped after 2024, so
the 1,206 filed 2023 reports hold no date because nobody has requested them, not because the Board
refused.

**An amended report's date is the amendment's own**, which is the bullet above with the dates
attached: filer 16807's 2026 pre-primary reads 24 Jul 2026 at index 0 and 10 Aug 2026 at index 1;
filer 20008's 2025 year-end reads 30 Jan 2026 at index 0 and 28 Jul 2026 at index 2.

**A report is NOT always received after its period closes.** A terminating committee files its final report at termination, so its received date
falls months before the period end the catalogue gives it: measured across the 3,735 dated reports on
31 Aug 2026, **7 are received before their period closes and every one of the 7 is a terminated
filer whose termination date equals its received date** — Paul Novotny's committee (18472), §9.4's
sixth filer, among them. A further **59 are received on the closing day itself**, 50 of them
pre-primary reports filed on 20 Jul 2026. Both are ordinary. Anything treating "received after the
period ends" as an invariant, including a check written to prove the column holds real filing dates,
is wrong about 66 real reports.

**Nothing may fall back to `cut_off_date`.** A period end relabelled as a filing date is a
fabricated fact about a named committee, and it is the substitution a reader cannot catch, because
it is a real date on a real report. Ranking may use the period end — the feed orders by
`COALESCE(filed_date, cut_off_date)` — but the served value stays NULL, and
`test_the_feed_never_dates_a_report_from_the_period_it_covers` fails if it does not.

**Do not use the "Amendment" checkbox printed on the document.** Davids' 2024 year-end has it
ticked on index 0 and clear on index 1; one of the 21 sets tested (filer 18760's 2024 year-end)
has it clear on all five versions.

**Versions are alternatives and never add up.** All three of the Republican Party's 2025
versions state the same 1 January balance of $2,130.77 and the same $748,643.94 of
contributions; only an expenditure line differs. Checked on those three versions only.

**367 of 1,005 catalogued reports (36.5%) carry at least one amendment**, and one report has
seven versions. This is ordinary, not an edge case.

### 9.7 The filer directory, which also settles §5

The same service publishes the registered-filer lists in bulk. The Board's own page states
"List data is updated nightly"; that schedule was not independently measured.

`POST https://cfb.mn.gov/reports/api/`, same `PHPSESSID` requirement, form-encoded:

```
action=grid_data
data[action]=all-registered-candidates
data[type]=current-lists
data[params][0]=all
```

`data[action]` is one of `all-registered-candidates` (777 rows on 11 Aug 2026),
`all-registered-ptus` (299), `all-registered-pcfs` (526), or the three current-report lists
`candidate-reports`, `ptu-reports` and `pcf-reports`. `action=grid_info` returns the column
names and the viewer URL templates. **Omitting `data[params][0]=all` returns `false`, not an
error** — another silent failure to check for.

**Three more lists on the same route name recently terminated registrations**:
`recent-candidate-terminations`, `recent-ptu-terminations` and `recent-pcf-terminations`, each
carrying `RegisteredEntityID` and `TerminationDate`. The loader reads them on every run, best
effort, because they are the only source of a date for a committee that has already left the
current lists: Action 4 Liberty PAC (41173) was listed with no date on 12 Aug 2026, absent on
23 Sep, and on the committee-and-fund list with 19 Aug 2026. The party-unit list errored on the
Board's side on 23 Sep 2026; a list that cannot be read is named in the run's summary and costs
a retained committee its date, never the run. What was read is part of the record hash.

**A candidate row carries these 11 columns**, which is worth stating because two of them close
questions elsewhere in this document: `RegisteredEntityFullName`, `RegisteredEntityID`, `Party`,
`OfficeSoughtFullName`, `District`, `RegistrationDate`, `TerminationDate`, `Incumbent`,
`CandidateFullName`, `DistrictKey`, `OfficeKey`. **`RegistrationDate` and `TerminationDate` are here
for every filer in a single call**, which is why sizing the closed-committee state
([#1415](https://github.com/alethical-org/alethical/issues/1415)) turned out to be one request
rather than 200: 1 of the 162 sitting members resolvable by district and surname has a closed
committee, and 0 have closed one and opened another. That leaves 38 unresolved by that match, which
is the match failing rather than members proven to hold no committee.

So termination is **three views of one fact**, not three sources: registration-level here,
repeated onto every report row in §9.1's catalogue, and cited in §5.1. Comparing them corroborates
nothing.

The candidate directory carries an `Incumbent` flag, 209 rows on 11 August 2026, which is how
the sitting legislators measured above were selected. **Do not read that flag as "sitting
legislator" — §5.1 measures both ways it fails**: only 198 of the 209 are legislative seats, and
5 of our 200 sitting members have no flagged live filer in their own seat at all. It also carries
`District` on 728 of 777 rows and `Party` on all 777, which are the fields §5.1 now uses. §5 says a filer's settled classification
"needs the Board's registered-filer directory, which is an open route" — this is that route.

### 9.7.1 Committee officers: the officers tab and report covers

The officer directory and each committee page's Officers section read 2 Board sources,
collected by `alethical/pipeline/campaign_finance_officers.py`, plus parsed 24-hour notices
(`cf_contribution_notice.treasurer_name`). Measured 8 December 2026:

- **The viewer route serves officers on a separate tab**: `tabname=officers` for a
  candidate committee and `tabname=information` for a party unit or a political committee
  or fund. The wrong tab, an unknown registration and a registration with no officers all
  answer HTTP 200 with "No information found for ...".
- **That tab is today's registration, whatever segment is requested.** Registration 18133
  (2022) lists its candidate as treasurer, while the Board's conciliation agreement names a
  different treasurer for December 2021 to July 2022. A listing therefore records the
  officer on file on the copy date and is never a service term or a past officer.
- **The response includes officers' towns, telephone numbers and email addresses.** Only
  role and printed name are stored, with the response's sha256 as its version.
- **Page 1 of every report prints its treasurer.** From 2023 the cover prints
  `Treasurer Name: <name>`; the older CF Reporter layout prints the values as 1 block
  before `Committee Information:` and their labels after it, so the reader requires the 2
  blocks to agree in length. Roughly 1 kept report in 9 has no extractable text on page 1
  (a scanned image) and is recorded as unread; nothing is guessed. A plain GET of
  `/rptViewer/Main.php?do=viewPDF&year=YY&type=pcc|ptu|pcf&period=P&se=0|1&regnum=N&amend=A`
  opens the Board's PDF, which is the citation each row links.
- Each source is served from its newest published read (`cf_officer_run`,
  `cf_officer_listing`); a read is published only when at most 5% of what it asked for
  could not be reached, and its failures are kept for the page's "Records searched" note.

### 9.8 Still open, and not blocking the first release

- Pre-2015 itemized payments, which the bulk downloads do not reach. Note that §9.1's totals do
  reach back to 2009, so a page can state what a committee raised in 2012 without being able to
  name a single donor for that year.
- A union's wider finances are outside these campaign files. Union political funds report
  to the Board through the political-committee-and-fund records in §9.1 and §9.7. A political
  fund is part of the organisation's money, not a separate entity. See the
  [Political Committee and Political Fund Handbook, pages 6 and 7, revised 15 June 2026](https://register.cfb.mn.gov/pdf/publications/handbooks/PCF_handbook.pdf).

### 9.9 Checks this design asks for that were not run

Recorded as not run, never as passed:

- **§4.3's reconciliation across a sample of committees** has now been run on both sides of
  the ledger, contributions and expenditures alike, across every committee-year of 2024, 2025
  and 2026. The money-out result is the money-out bullet below; what remains unchecked there
  is named with it.
- ~~**Party-unit and committee/fund label sets** come from 12 filers of each kind, not from the
  populations of 299 and 526.~~ **Run, twice, and this bullet was simply never updated after the
  first run.** The first full production run ([#1408](https://github.com/alethical-org/alethical/issues/1408),
  2026-08-12) already read every one of the 1,603 registered filers of every kind and logged zero
  unknown labels
  ([`data-ingestion-onboarding.md` §H2](../product-onboarding/data-ingestion-onboarding.md)); this
  design doc kept describing that as an open gap for 2 weeks after it closed. A second,
  independent read for [#1757](https://github.com/alethical-org/alethical/issues/1757) on
  2026-08-25 checked the current register directly — 299 party units, 529 political committees or
  funds, 828 filers, 0 errors — and every distinct label stem found still matches
  `PARTY_UNIT_LINES` exactly. 34 filers (1 party unit, 33 committees or funds) had never filed a
  report and carried no labels either way. The Board's register held 529 committees or funds on
  the day of this second read.
- **How long a publish's 2 re-checks now take** is an estimate rather than a measurement. Reading
  the stored document instead of fetching it removes about 3,643 requests per run
  ([#1937](https://github.com/alethical-org/alethical/issues/1937), measured on production 3
  September 2026), and §4.1 budgets 42 minutes on the reasoning that money in now does the same
  work as the money out sweep already measured at 21. Nobody has timed a publish since the change.
- **How often the Board replaces a filing version's bytes in place** is not established, and it is
  the one thing reading the store gives up. 1 of 3,643 filing keys carries a verdict whose document
  hash differs from the copy we hold (filer 41351's 2026 pre-primary report, 1,739,359 bytes on 13
  August 2026 and 15,726 on 18 August), and 10 documents re-asked for on 3 September 2026 came back
  byte-identical. Neither figure is a rate, and Minnesota is reposting every report filed since 1
  January 2022 through about 19 November 2026
  ([#1662](https://github.com/alethical-org/alethical/issues/1662)), so the rate during that window
  is not the rate outside it.
- **Amendment ordering before 2023** could not be tested, because the documents that would
  prove it are not served.
- **Rate limits, blocking and error behaviour under load** were not tested deliberately; the
  ~1,200 requests in §9.2 are an observation, not a probe.
- **Whether the route resolves amendments correctly in general** rests on two checked filings
  plus the standing test cases §9.3 requires. It is not established across the 367
  multi-version reports.
- **The adjacency of the two report series** (§9.5) was measured on 5 filers, not on all 10
  negative committee-years, and on no year before 2024.
- **Deriving a special-election filer's period start** from the day after the latest
  special-election `CutOffDate` (§9.5) is confirmed on **one** filer-year, 18453 in 2024. A wrong
  start renders as a plausible date range rather than as an error, so this needs confirming across
  the population before a build relies on it.
- ~~**Whether the PDF route accepts `period=A`, `B` or `G`** (§9.4) is untested, one request.~~ **Run,
  and all three serve real PDFs** (§9.4), so `period` passes the catalogue's `ReportType` through
  rather than choosing among three. What is still untested is whether the served release date behaves
  as "due date plus one" beyond the 6 filers, 1 report type and 1 day it was measured on.
- **Whether a null `amendments` array means "never filed" outside the current period** (§9.6) is
  untested. It is 2 for 2 on reports overdue today, and the one historical case cannot be separated
  from §9.4's pre-2023 document boundary. One known-late 2023 or 2024 report settles it.
- ~~**The computed itemized split against the filing's own stated split** (§7) reconciled on 2
  filer-years at full precision.~~ **Run since** (§9.4): for the 2025 sitting-legislator population
  in full — 208 of 209, one having no 2025 year-end report, of which 199 of 202 ordinary
  legislator-years reconcile and the 3 that do not are all short in our rows — and for a **28-filer
  sample** of party units and of committees and funds, reconciling 27 of 28 and 28 of 28, with all
  56 report documents served. The single party-unit failure is **HRCC (20010), the House Republican
  Campaign Committee**: its filing itemizes $1,493,418.08 against our $1,488,168.08, short by
  exactly $5,250.00, the same silent direction as the 3 legislator cases — and **diagnosed since**
  ([#1386](https://github.com/alethical-org/alethical/issues/1386)): 3 of those 4 are the
  pre-amendment export of §2.1, and the fourth is a coverage gap particular to one committee. The
  expenditure side has since been checked for those same 4 filers, which confirmed the pre-amendment
  cause on money out as well. ~~It also found a second unexplained gap: HRCC is missing 3 outgoing
  payments worth $21,940.32, present in no version of its filing.~~ **That finding is withdrawn:
  nothing is missing.** All 3 payments are itemized on HRCC's own **Schedule B3A - IE** — Crombie
  Marketing $1,887.00 and Targeted Creative Communication $8,053.32 on 11 Mar 2025, Acquire Digital
  $12,000.00 on 6 May 2025, each marked *Against* and each naming the same affected committee
  (Gottfried, David, 19193) — and all 3 are in `cf_independent_expenditure_row` at those exact
  amounts, summing to the $21,940.32 said to be absent. **Minnesota publishes independent
  expenditures as a separate download**, and the check read `cf_expenditure_row`, which holds only
  the ordinary file. Read against both schedules HRCC's 2025 money out reconciles to the cent:
  Schedule B1 - EXP prints "Total of itemized 725,879.43" against 414 ordinary rows summing to
  $725,879.43, and Schedule B3A - IE prints "Total of itemized 25,140.32" against 4 independent rows
  summing to $25,140.32. One difference is inside the Board's own document and is worth keeping:
  that schedule's printed itemized total is $3,200.00 larger than the single affected-committee block
  it prints, and the $3,200.00 row (Acquire Digital, 31 Jan 2025, marked *For*, no affected committee
  named) is in the download but not in the served detail. **So this leaves one unexplained gap, filer
  18488's, not two**, and HRCC's contribution shortfall of $5,250.00 still stands as the
  pre-amendment cause. Verified independently 31 Aug 2026 before landing; the withdrawal is written
  out rather than deleted because the figure was published to 4 issues. **No reader saw it** — the
  figure appears nowhere in `apps/frontend/src`. That gap requires clarification from the Board. Those two samples establish that the comparison works and the documents
  are there; they do **not** establish a failure rate for either kind, and HRCC is one hit rather than
  a measured rate. ~~The check has not run for any year before 2025, nor for any filer outside those
  samples~~ — **it has since run across every committee-year of 2024, 2025 and 2026**, which is the
  bullet below; the expenditure side has since run across the same 3 years for every
  committee-year, which is the money-out bullet after it
  ([#1650](https://github.com/alethical-org/alethical/issues/1650)). **And the 4th filer's gap is no
  longer particular to one committee**: filer 18488's missing 2 years are 1 of 5 instances of the
  whole-filer-year skip §2.1 measures. What no session can establish is **why** the Board's export
  behaves any of these ways, and the 12 Aug 2026 decision is to show both figures and state the
  disagreement rather than delay publication for that explanation.
- ~~**The stated-split comparison has run for 2025 only.**~~ **Run for 2024, 2025 and 2026 since**,
  and the count it produces is 5 times the one this document and 2 code comments carried
  ([#1496](https://github.com/alethical-org/alethical/issues/1496), 18 Aug 2026). Against the live
  release: ~~3,485 committee-years agree, 76 disagree~~ **3,505 agree and 56 disagree**, 325 are not
  checked because the Board serves no document, and 82 read `reader_unproven`, where a document was
  served and our own reader could not prove itself against figures we already trust. **The move is our
  own work rather than a change in the data**: [#1647](https://github.com/alethical-org/alethical/issues/1647)'s
  either-reading rule shipped 28 Aug 2026 and the verdicts were recomputed the same day, moving
  exactly 20 committee-years from disagreeing to agreeing, which is the figure #1647 predicted. The
  325 and the 82 did not move and the 3,968 total is unchanged. The 56 run in both directions — 33
  where the filing names more than we hold and 23 where we hold more — and **27 of the 56 are
  mid-year reports**, the part-year artefact §2.3 measures. ~~37 of the 43 are the part-year
  artefact~~ described the state before that re-run. Re-measured 31 Aug 2026. Still not established: any year
  before 2024, and the 82 `reader_unproven` committee-years one by one.
- **The same comparison for money out has run too, across every committee-year of 2024, 2025
  and 2026, and it reads a separate table from the money-in one.** Read off the stored
  verdicts in `cf_stated_spending` for the live release's own expenditures snapshot, 2 Sep
  2026, all 4,124 committee-years the check reaches: **3,304 agree and 217 disagree**, 481 are
  `not_checked` because we hold no copy of the filing's report document, and 122 read
  `reader_unproven`, where a document was read and our own reader could not prove itself. The
  3 absences of a verdict are 3 different facts and none of them is a pass.
  - **The 217 run in both directions, and the smaller direction is the one that misstates a
    committee.** 40 are the filing itemizing money out our rows do not hold — $492,182.50 of
    it — and **16 of those 40 hold not one payment row** while the filing names money out,
    which is the whole-filer-year skip §2.1 measures appearing on the spending side. The
    other 177 are our rows exceeding the filing's own itemized figure, $1,698,395.18 of it.
    So no wording anywhere may say which figure is the larger one.
  - **The disagreements concentrate in 2024**: 147 of the 217, against 25 in 2025 and 45 in
    2026, on populations of 1,349, 1,463 and 1,312 committee-years.
  - **The part-year threshold artefact §2.3 measures does not exist on money out.** Asked
    either way rather than assumed: among the 3,521 committee-years carrying a verdict and a
    cut-off date, **39 of the 1,236 part-year ones disagree (3.2%) against 178 of the 2,285
    full-year ones (7.8%)** — the opposite concentration from money in, where the artefact
    put 27 of 56 disagreements on mid-year reports. The comparison is against the filing's own
    *itemized* subtotal, so money a filer never had to itemize was never on either side of it.
  - **Reach, asked as its own question rather than inferred from the counts.** 242 committee
    links are confirmed and not withdrawn, covering 242 registrations. **33 of the 217
    disagreements sit on one of those**, so they render inside a legislator's profile as well
    as on a committee page, 6 of the 33 being the direction where the filing names more than
    we hold. A further 24 `not_checked` and 18 `reader_unproven` committee-years sit on a
    confirmed committee. Whether a person loaded any of those pages this cannot say.
  - **Still not established**: any year before 2024; the 122 `reader_unproven` committee-years
    one by one; and the pre-amendment export on money out beyond filer 17709, which needs
    Board requests because the document store holds 1 document per filer-year-report-type.
  - **A verdict speaks only for the release it was made about, so publishing a release re-runs
    both checks against what it just published** (§4.1 step 5,
    [#1922](https://github.com/alethical-org/alethical/issues/1922)). `cf_stated_spending` keys
    on the release's expenditures snapshot and `cf_stated_split` on its contributions snapshot,
    which is the right scoping — a verdict about payments that have since been replaced is not a
    verdict about the payments on screen — so publishing retires every stored verdict at once and
    the re-check is what fills them back in. A check that cannot run prints a banner and exits
    the load non-zero; no earlier release's verdict is ever reused.
    - Evidence for why the step exists, measured across 2 releases while it did not: the
      money-out check wrote 4,124 verdicts against release `3f2bdf90` at 02:35 UTC on
      1 Sep 2026, release `af236cca` published at 18:35 UTC, and from that moment **every
      committee page read `not_run` for money out and `not_checked` for money in**, across the
      whole population, with 0 of those 4,124 verdicts and 0 of the 3,968 split verdicts
      applying to the live release. Both surfaces stayed honest — an unchecked figure says it
      is unchecked — so it cost the reader the verdict rather than misleading them, which is why
      it read as nothing being wrong.
  - **And a release genuinely moves the answer, which is why re-running matters rather than
    just re-stamping.** The same check over the same 3 years gave 3,313 agreeing and 208
    disagreeing on release `3f2bdf90` and 3,304 agreeing and 217 disagreeing on `af236cca`,
    with the `not_checked` 481 and `reader_unproven` 122 unmoved. 9 committee-years changed
    verdict on new payment rows alone, and 2026 carries 45 of them against 37 — so a stale
    verdict is not a slightly old answer, it is an answer about payments a reader is no longer
    being shown.
- **The closed-committee count** (§7's fifth state) is 1 sitting member of the **162** resolvable by
  district plus surname, with 0 having closed one committee and opened another, read off one nightly
  directory snapshot. The 38 unresolved are that match failing, never members shown to hold no
  committee, so the count is a floor rather than a population figure
  ([#1415](https://github.com/alethical-org/alethical/issues/1415)).
- **Whether a member ever held a committee that both opened and closed between two of our
  snapshots** cannot be answered at all: §4 replaces whole sets, so nothing records a registration
  that appeared and vanished between them. Not a launch concern, and the place a retention question
  would land if one is ever needed.

Codex reviewed this section adversarially before it was committed and could not reach
cfb.mn.gov from its own environment, so its objections about rate limits, blocking and current
response contents are unverified by it as well as by us.

## 10. TV ad records: where their decisions live

TV ad records are the station political files Alethical copies from the Federal
Communications Commission's public file website for KSTP-TV, KARE and KMSP-TV. They sit
beside the campaign-finance records this document describes and connect to them only
through checked connections (a checked committee, candidate, election, lobbying principal
or reported expense). This document does not repeat their rules. 3 documents own them:

- [tv-ad-records-guide.md](../product-onboarding/tv-ad-records-guide.md) owns what an
  authorized reader sees in Alethical.AI Media buys, including station files,
  evidence and checks. Alethical.com has retired its TV reader and review pages.
- [fcc-political-files.md](../implementation/fcc-political-files.md) owns how the files
  are collected, stored, backed up and read by machine, and what each collection run
  checks.
- [backend-api-system-design.md, "Private TV ad records and review"](backend-api-system-design.md#private-tv-ad-records-and-review)
  owns the private reader and review interfaces, their response allowlists and the
  separation between administrator access to held originals and approved publication
  copies.


### Alethical.AI payee directory

`GET /api/v1/finance/payees` lists exact printed payee names and the people or
organizations confirmed for selected payment records. Confirmed people appear in
All recipients as people, never as vendors. The confirmed-vendor tab contains
organizations only, and the printed-name tab contains only unconfirmed rows.
Year, payment type, name, record kind and sort filters run before paging; counts
cover the full matching set. Tab counts apply the name, year and payment-type
filters before choosing a tab. Each row
carries its source file and copy date. Its sum uses a payment-date range only when
every record has a date; otherwise it uses the filed year span when every record
has a year. If neither covers every record, the sum is withheld as
`incomplete_period`. The API states the period basis and first/last year without
deriving a filed year from a payment date. Missing dates remain missing, and a
missing amount withholds the whole row's itemized sum as `incomplete`. Refunds
keep their filed sign. Expenditure and independent-expenditure files remain
separate rows and amounts because a payment can appear in both. A confirmed
person or organization covers only active matching fingerprints, follows identity merges,
and loses withdrawn claims; new records under the same spelling stay unconfirmed.
`min_amount` and `max_amount` bound each row's itemized total, inclusive and signed (a
negative bound reaches refunds), and apply with the other filters before counting and
paging, tab counts included. A withheld total cannot be placed in a range, so while
either bound is set those rows are left out and counted in exactly 1 of
`range_excluded.incomplete_amount` (any missing amount) or
`range_excluded.incomplete_period`, over the selected tab's filtered set; with no bound
`range_excluded` is null. A bound must be a plain number (no currency sign or thousands
separator) within ±1 trillion with at most 4 decimal places; a minimum above the maximum,
a non-finite value or anything else answers 422. Bounds echo back as plain numbers. `sort=amount` is largest total first and
`sort=amount_smallest` smallest first; withheld totals sort last either way.

## 11. Alethical.AI money connections

`GET /api/v1/finance/connections` returns a paged set of direct relations, with
exact counts, node targets, search, year, relationship and focus filters. A focus
shows only lines touching that exact node. It never follows money through a
committee or attributes a payment to an earlier donor. The map and table use the
same returned edges; a partial page states that more are held.

Contribution edges include only the file's `Contribution` receipt type. Payment
edges keep the expenditure and independent-expenditure files separate. Refunds
keep their sign, missing amounts withhold the sum, and a sum must have a period
covering every record: all payment dates or all filed years. An incomplete
period withholds the sum as `incomplete_period`. Each edge carries its file,
snapshot, copy date, record count and period basis. Confirmed identities cover
only active matching fingerprints or explicitly confirmed identifiers, follow
merges and lose withdrawn claims; other spellings remain separate printed nodes.

Campaign-account links come only from standing confirmed decisions. A year
filter includes a link only when both held reviewed years bound it. Lobbying
representation comes from the current active list; because that list does not
establish a historical interval, those edges appear only under All years.
Both are relations without money. Station-file edges also have no amount: they
come from standing checks, keep the exact file version, page and quotation, and
lose withdrawn checks. A checked name printed on a file remains a printed name
unless a separate check identifies a held record. No station-file amount is
read or combined into this graph. Missing source sets are named in
`unavailable_sources`, never presented as proof of no connections.

Money groups come from `cf_graph_money_summary`, written when a file publishes: 1 row
per distinct set of node inputs and filing year, with record count, signed sum,
missing-amount count, dates and undated count. The graph applies registered-filer
checks and identifier confirmations over those inputs at read time and reads a printed
name with an active record-level confirmation from its raw rows, so the summary and
the raw rows answer alike; a file without summary rows is grouped from its raw rows.
Full description:
[alethical-ai-architecture.md, Recorded connections](alethical-ai-architecture.md#recorded-connections).

