# Independent public-record wakeups

The API can wake due public-record jobs without downloading or parsing records
itself. `alethical/api/services/source_refresh_dispatch.py` reads the saved source
deadlines and dispatches `source-record-refresh.yml` on `main`, with a single
code-owned `job` input. GitHub's scheduled run remains a backup. This removes the
dependency on GitHub's cron starting on time, but does not promise an immediate
GitHub runner or make a queued run count as a completed collection.

The existing API calls `dispatch_due` outside its event loop about once per
minute. Each call attempts at most 3 dispatches. Requests time out after 10
seconds. Separate `dispatch:<job>` rows hold a 5-minute claim and a 30-minute
cooldown after acceptance. Failed requests retry after 5 minutes. A worker crash
can leave an ambiguous dispatch, so collection leases must also reject overlap.
An active source or shared collection lane is not dispatched again. A completed
collector turn acknowledges its dispatch: when it is due again, its next bounded
turn can start on the next wake without the queued-request cooldown.
A worker that confirms it skipped its own named request at the deadline or
claim check shortens that request’s wait to 1 minute. It can then compete for
the next free turn. This does not move the source deadline or take a busy lane.
A missing or different run ID, a rerun, an active dispatch claim or a worker
that never reports back leaves the original wait in place.

**Campaign payments.** When both jobs are due, the download goes first.
If its worker has yet to start after 5 minutes, comparisons can use the
remaining dispatch wait. A late download worker can still claim a free
lane. Active writers and retry deadlines stay protected. See
[campaign payments](public-record-refresh-status.md#campaign-payments).

**Notices and disclosure statements.** Each scan has its own writer.
An empty statement catalogue still gets checked for notice amendments.
The worker can wait up to 60 seconds for a shared write without repeating
the scan. A longer conflict defers the turn. The main notice list and
statement checks release the shared lock during PDF downloads and check
the stored version again before saving. A conflicting change keeps the
newer copy and leaves another check due. A missing PDF still prevents a
full statement check from being recorded.

If a new register arrives mid-scan, the statement worker checks the complete
set of filer kinds and registration numbers under the publication lock.
Names and totals can change without changing which catalogues we request.
A different set or an incomplete register requires another pass. A missing
Board PDF alone goes to review and the next weekly scan. It never advances
the full-copy date. Ballot and notice checks still require their original
register. The ballot step can also wait up to 60 seconds for a shared
write. The worker clears saved pages for notices and PDFs already stored
even if another file is missing or the ballot step needs another turn.
That does not mark an incomplete check as complete.

**Worker setup.** Each collection setup step has 5 minutes. A setup failure
leaves the source due, so the next dispatch can try again after the usual wait.
Separate runs can prepare in parallel. Only the worker that takes the source
and shared lane locks can collect. FCC keeps its shared GitHub queue too.

Checks such as notices and campaign reports use the
project libraries directly. Bill, vote, roster and election results checks
use Ubuntu’s PDF tools. FCC collection also uses text recognition. Both
workflows use [the same installer](../../scripts/install_source_document_tools.sh)
and skip package setup when the tools work. Otherwise they use only the
runner’s signed Ubuntu package list. Unrelated software servers
cannot block that step. A failed Ubuntu update or install stops the affected
check before it writes records. Check the worker log when a request has no
collection start.

Dispatch rows retain only outcome, times and the optional GitHub run ID. They
never advance source-copy dates, successful collection dates or publication.
Credentials, HTTP response bodies and exception messages are not retained.

## Queue a named App request once

The first automatic dispatch of a listed job on `main` skips the separate plan
runner. The collect runner validates the exact job name, family switch,
deadline, pending work and job and source leases. The dispatcher still picks
one job per shared source by priority. A legislative job that already won a
turn keeps it if another job comes due while it waits in GitHub. Actual
collection still requires the exclusive source lease. Other lanes retain
their priority checks at collection, including filing-day releases. A request
that is no longer due skips collection and still checks health.

The workflow identifies the App by its GitHub actor ID `347571867`. Its list of
direct jobs includes the filing-day check and the reviewed 2027 bill jobs. Other
names, FCC, the hourly schedule, manual requests, verification turns and reruns
keep the plan job. FCC keeps its existing artifact and issue report. The
production environment and job permissions stay scoped to `main`.

Before this change, the notices dispatch on December 15, 2026, waited 4m 28s for the
plan runner, ran the plan for 23s, and then waited another 9m 16s for the collect
runner. A direct dispatch removes the plan runner and its queue wait. GitHub
still queues the collect runner, so the time saved varies.
[Notices dispatch timing](https://github.com/alethical-org/alethical/actions/runs/49683059991)

## Dedicated GitHub App

Use a private organization-owned GitHub App, installed on only
`alethical-org/alethical` (repository ID `1188303032`). Proposed registration:

| Field | Value |
| --- | --- |
| Name | Alethical Record Refresh |
| Homepage | https://github.com/alethical-org/alethical |
| Description | Wake due public-record collection jobs on Alethical's main branch |
| Webhooks | Inactive |
| User authorization, device flow, callback and setup addresses | Off or empty |
| Repository permissions | Actions: read and write; required Metadata: read |
| Organization and account permissions | None |
| Events | None |
| Installation availability | Only on this account |
| Selected repository | alethical |

GitHub's Actions permission covers repository workflow management, not only 1
workflow. The dispatcher itself fixes the workflow and branch. The App cannot
write repository content or read repository secret values. Do not substitute a
personal token, a third-party App token, or the account's broad CLI credential.

The App private key signs a short-lived JWT. Each sweep requests an installation
token further restricted to the exact repository ID and Actions write, and
rejects unexpected returned permissions. No user access token is needed.
GitHub documents the [registration fields](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/registering-a-github-app),
[installation token scope](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app),
and [workflow dispatch permission](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event).

## Runtime configuration

Store the private key in the existing Railway service's secret configuration,
without printing it, placing it in source control or handing it through chat.
Keep any temporary local key readable only by its owner, then remove that local
copy after safe delivery. Set:

- `ALETHICAL_SOURCE_REFRESH_FAMILIES` (JSON list matching the repository variable below)
- `ALETHICAL_SOURCE_REFRESH_DISPATCH_ENABLED=true`
- `ALETHICAL_SOURCE_REFRESH_APP_ID`
- `ALETHICAL_SOURCE_REFRESH_INSTALLATION_ID`
- `ALETHICAL_SOURCE_REFRESH_PRIVATE_KEY` (actual multiline PEM)

The switch is off when absent. A true switch with missing credentials is an
operational failure, not a working scheduler. Activation follows creation of the
fixed workflow, deployment of the scheduler tables and successful narrow access
read-back. The existing source privacy, review and publication guards
remain in effect.

## Staged family activation

The repository variable `SOURCE_REFRESH_FAMILIES` and the API secret
`ALETHICAL_SOURCE_REFRESH_FAMILIES` hold the same JSON list. Supported names are
`campaign`, `notices`, `legislative`, `lobbying`, `supporting`, `fcc` and `elections`.
The API must run code that knows a name before its list includes it; an unknown name
stops the API's wake. Both default
to `[]`. A disabled family is reported as disabled, not overdue or completed.
The legacy campaign-money, notice, vote and FCC schedules remain until their
matching family is enabled. The source worker and old FCC workflow use the same
Actions queue, and the adapter invokes the existing collector, not a second one.

The release owner completes this sequence for each family:

1. Deploy the schema and code with family lists empty; preserve the legacy clocks.
2. Verify the exact worker tools and private settings. FCC requires Supabase/R2,
   poppler and tesseract. Bill work requires the existing embedding path's spending
   authorization and `SOURCE_REFRESH_BILL_EMBEDDINGS_APPROVED=true`; the presence
   of a key alone never enables a paid call. Summaries and mail stay off.
3. Run a named bounded verification turn through the manual workflow with its
   `verify` input true. This bypasses timing and the family switch, never a lease. Record its
   actual claim, finish and scope; a workflow receipt is not source completion.
4. Set the repository family list, which switches the matching legacy scheduled
   job off and the shared hourly clock on. Set the same API family list and enable
   the restricted App clock. A lost API wake still has the hourly backup.
5. Observe an automatic claim and finish, the exact source/publication generation,
   clearing and public read-back. Measure observation, queue, copy, validation,
   publication and public-read delays separately. Keep unknown publication times
   unknown and hold incomplete families out of any completion claim.

Rollback removes the family from the API list, then the repository list. Existing
legacy clocks resume without changing records. Preserve unfinished source signals,
leases, exact-input check progress and previous good releases. Other families keep
running. No migration, credential, switch or source job is activated by these docs.

## Heavy bill filing days

Both the recent and backdated checks keep disputed roll calls across turns.
At the end of the window they identify the affected bills for review. An
unreadable source still fails the turn and stays due for retry.

When the Legislature returns 500 results for a date range, split it into shorter
ranges. If 1 chamber still reaches the cap on 1 day, keep the dated check open
and make a full inventory due. A pass that started before that request cannot
clear it. Finish the saved inventory, then read a fresh one even if individual
bills or votes still need another try. Session jobs change at Minnesota midnight.

The [1,000-bill rehearsal](../../alethical/tests/test_local_bill_burst_rehearsal.py)
uses simulated responses and a temporary database. The dated path needed 41
turns. A separate full pass finished in 21 turns, including recovery after a
worker stopped. At the shared half-second spacing, 2 reads per bill alone take
at least 16 minutes 40 seconds for 1,000 bills. Queues, other reads and retries
add time. Check actual publication and reader times before reporting a delay.

## Checks

Focused tests cover fixed target and token scope, simultaneous claims, accepted
cooldowns across process restarts, failed and interrupted dispatch recovery,
stale completion rejection, active collection lanes, disabled defaults, no broad
token fallback and no false source-success dates. No live workflow is dispatched
by these tests.

## Party-approved candidate purchases

The daily `campaign-money` collector runs `--party-approved` after its regular
source work under the same campaign writer lease. The legacy scheduled campaign
workflow uses the same stage when the shared campaign family is off. Manual
collection can include it explicitly. Dry runs write nothing, and saved-page
clearing and payment rechecks do not collect purchase schedules.

Each turn checks up to 3 payer-years. Up to 2 slots go to current or prior-year
filers whose reports were already indexed. Last year's indexed filers also enter
the new year's rotation. The remaining slot takes an older indexed payer-year or
a party unit with a positive approved-expenditure figure in the current shared
filing snapshot. Spare slots move between groups. The oldest attempted payer-year
in each group goes first, including after failures. The filing snapshot supplies
leads. Only the Board's effective original and a checked Schedule B2B establish a
purchase. Other party units and years can remain uncovered.

For each selected payer-year, the collector reads the Board's full report register,
including regular and special reports. It fetches at most 2 current editions
per payer-year, rotating missing posted editions and open rechecks. A period
without an effective edition stays visible while posted editions get the download
turn. An independent release clears obsolete pending periods once the current
editions are verified in the index. The collector skips other indexed editions.
A new amendment takes precedence as soon as the register identifies it.
An unavailable or unreadable replacement stays missing. Its predecessor remains
available by its original citation. A change under the same amendment number can
be checked with an explicit, separately scoped `index_party_approved_spending.py
--recheck` run.

A failed recheck keeps the published filing and its citation. The private
`cf_refresh_state` entry keyed by `party-approved-recheck:<filing ID>` records
the check time, batch, received file hash when available and reason. No PDF
means the source was unavailable. A different file failing validation says
nothing about the published bytes. The same file failing validation requires
review of the held report and the reader. It does not establish a filing error.
A later outage keeps both the rejected original and replacement findings,
including the file hashes and reasons. A response matching an older
retained version of the same amendment also stays open for review. It cannot
confirm the newer version or automatically switch the published version back.

Open checks keep the party stage in failure even when another payer is checked.
The daily turn retries flagged current editions within its normal limits. For
a superseded amendment, compare the retained filing with the original and run
the indexer with the exact payer, year and period plus `--history --recheck`
and `--apply` under the normal operating rules. A successful check records the
accepted filing ID and closes the finding for that edition. A different
amendment or a catalogue check alone cannot close it.

The existing Board host throttle covers every request and retry. The turn stops
at 12 requests, 90 seconds or 8 MiB of decoded response bodies (the final
16 KiB read can cross that limit). The source-work limits include all selected
payer-years. The stage logs actual body bytes, request and publication counts,
payer-years, missing periods and the batch ID for each attempted payer-year.
A party-only source failure returns exit 77 and retains the failed-stage finding
for the next daily turn. It does not trigger an early repeat of the full campaign
payment downloads. An independent failure collecting those payments or totals
retains the existing campaign backoff.
An itemized purchase must have a named vendor and a beneficiary in the same
open group. A printed subtotal must match that group’s rows and closes the
group. A city, state and ZIP directly beneath a committee or vendor can be
part of its address but cannot identify a vendor. A blank vendor, unexplained
amount, conflicting summary or mismatched amendment leaves that edition out.
A missing amount is never zero. Itemized and any non-itemized figures must
agree with each printed schedule total and the summary when present. A failed
support schedule leaves verified purchases intact. A damaged PDF stays due
while other reports in the turn can still be checked.
A known missing edition stays recorded until a later check resolves it. Ordinary
work beyond the per-turn allowance waits for the next daily turn.

A read of the 2026 pre-general reports for party units 20003, 20006 and 20008
returned 3 registers and 3 PDFs in 6 requests, 1,104,825 decoded bytes and
3.26 seconds on December 7, 2026. A disposable-database rehearsal indexed their
246 rows in 8.0 seconds. Its unchanged replay took 1.4 seconds and fetched no
PDFs. These timings are measurements of those reports, not a guarantee for other
filings. Rollback uses the recorded batch ID and the indexer's rollback preview.
