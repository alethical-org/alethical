<!-- describes: alethical/api/services/record_delivery.py, alethical/api/services/record_alarm.py, alethical/api/services/record_watch.py, alethical/api/services/expected_reports.py, scripts/report_source_refresh_health.py, pyproject.toml, .env.example, alethical/monitoring.py, alethical/logging.py, alethical/api/main.py, alethical/api/problems.py, alethical/api/auth.py, alethical/api/routers/me.py, alethical/pipeline/minnesota.py, alethical/pipeline/oban.py, apps/frontend/src/screens/LegalScreens.tsx, apps/frontend/src/lib/legalContent.ts -->

# Error monitoring

**Net:** Sentry alerts the maintainer to new issues when public-record checks stop or
a Minnesota import, Supabase sign-in check,
Anthropic or OpenAI answer request, or unexpected API request fails. Normal requests and
expected mistakes stay quiet. No question, message, account detail, request body, or log
line goes to Sentry.

## What is covered

| Failure | What appears in Sentry | What never appears |
| --- | --- | --- |
| Public-record update missed | Feed name or shared failure type | Record contents, database errors, source responses |
| Minnesota import failed | Error class, code stack, adapter, public target type and bill key; or one queue summary with failed-job counts | Downloaded response body and error sentence |
| Supabase sign-in service unavailable | Error class, code stack, safe route pattern, status 503 | Token, email address, account id, or provider reply |
| Anthropic or OpenAI answer request failed | Error class, code stack, provider name and public bill key | Question, answer, bill passages, key, or provider reply |
| Unexpected API error | Error class, code stack, request method, status, and route pattern | Real path values, query values, headers, body, account, or local variables |

A route pattern is the public shape of an address, such as
`/api/v1/me/chat-sessions/{chat_session_id}/messages`. It never contains the real
conversation id. Expected `4xx` responses, including a bad or expired sign-in token, do
not create events. Successful requests do not contact Sentry.

Sentry's automatic request, web-framework, logging, performance, session, metric, and
local-variable collection is off. Alethical sends only the failures above. Before each
event leaves the process, it removes any request, user, log message, extra field,
breadcrumb, exception sentence, and saved local variable a future caller could add.

## When public records stop updating

Both sites use the same collection jobs. The production API on Railway checks the
saved schedule and actual starts every minute in a read-only transaction. It works
with the maintainer’s computer off, even when GitHub cannot start a job. An accepted
request to start work does not count as collection.

- **One feed.** Check for failed or interrupted work, starts missed by 4 minutes,
  timeouts, repeated attempts that never finish, or 3 growing backlog counts for
  campaign completion or broadcast files. Allow 1 sampling interval for detection.
  Waiting for another job using the same slot, a quiet source or a record held
  for review alone does not mean the updater stopped.
- **Shared outage.** If 2 or more source families miss starts and no job has started
  since the latest missed deadline, check database access, the job plan and the
  hosted dispatch settings first. Check these even if an earlier import is still
  running. Missing families, disabled dispatch and a failed monitor read also alert.
- **Campaign reports.** The GitHub issue checks for a matching accepted report
  captured after 8 a.m. Minnesota time the day after the deadline. Allow the first
  totals check that starts after 8 a.m. to finish, up to 10 a.m. Central. An
  independent check looks for a matching public report and summary by 8:15 a.m.
  on legislative report days. At 10 a.m. the accepted copy needs matching totals
  for the same committee, year and period. This check continues after the 3-day
  source check ends, until the next release takes its place. Missing evidence
  prompts review of the Board's publication and the import without a Sentry
  error. A match proves some coverage for that period only. Review the next
  calendar when no future release remains. Check individual filings, amendments,
  totals and notices separately in the [coverage guide](public-record-refresh-status.md).

- **Public records missing from results.** A separate worker starts 1 minute
  after startup and waits 5 minutes between samples. It compares saved records
  with the public API for bill cards, bill search, the older bill directory,
  global bill lookup, roll calls, committee and recent filings, and large notices. It allows 15 minutes for
  newly stored records to reach readers. On startup, it checks the public API's
  `/version` and gives saved copies 6 more minutes to refresh once that version
  matches the new release. If the version still does not match after 15 minutes,
  it alerts and judges the reader paths without waiting for a match.
  We alert if the same problem hits the same address in 2 of the last 3 checks,
  or the same reader check fails the same way 3 times in a row within 15 minutes
  even if each check picks a different record. Missing content must still fail after
  6 minutes for bills and filings or 5 minutes for notices. That gives the cache
  a chance to refresh after the first read. A missed start, a database read
  failure or a check skipped because the 45-second budget ran out alerts on
  the first finding.
  Each pass makes up to 14 regular public reads plus the startup version check.
  It sends the site's browser origin because saved answers can differ by site.
  It checks browser access, both copies of a notice including its amount and
  contributor, and the filing list's snapshot. A browser-access alert means
  the response did not allow the requesting site. Verify the approved origin
  and saved response before changing access. When a new term is empty, the
  check also searches the prior term.

  After those checks, spare time in the same budget can sample up to 12 new
  records or variants during the 15-minute grace period. Early misses do
  not trigger alerts. In the private API logs, search for `record-read`.
  For the first hour after bill insertion, filing snapshot fetch completion
  notice reading or vote update, each selected record logs the site, check, result and
  seconds since that step. A notice reread can restart its clock. A match
  tests selected fields in an API answer. It gives neither a publication
  time nor an exact time on screen. No sample means no timing evidence.

  For a bill alert compare the latest eligible bill and latest without a
  summary. Global bill search on .ai covers its default regular session only.
  For a vote alert compare the most recently updated roll call, tally and
  individual votes on the bill's .com response and the .ai vote detail.
  For recent filings on .com compare the first filing and page length after
  excluding open periods. For a filing or notice
  compare the selected committee with the [sample queries](../../alethical/api/services/record_delivery.py)
  in a private session. If the sample itself fails, check API access and database
  reads. Alerts use fixed check names and failure kinds. A match cannot prove every
  filing arrived, that pages rendered or that signed-in research works.

The [shared updater check](https://api.alethical.com/record-updates/health) returns
only `ok`. A missing sample, one at least 3 minutes old or a shared failure returns
503. A 200 can coexist with individual feed problems. This check does not run
collection, test every reader page or control deployment readiness. GitHub checks
it during the regular update workflow and reports 3 failed reads spaced 20 seconds apart in the
[grouped issue](https://github.com/alethical-org/alethical/issues/2718).
If GitHub and Railway are both down, neither can warn about the other.

For an alert, compare the latest successful source check, outstanding work and
reader results on both sites. Restore access only to the protected jobs, let
overdue work retry, and verify new completions and the grouped issue before
resolving the alert. Sentry submissions repeat at most once per problem per
running API process in 24 hours after acceptance. A restart resets that clock.
Failed submissions retry after 5 minutes. Sentry controls email delivery.
Test failures locally with the record watch,
alarm, expected reports and source health tests, never by removing live access.

## Why Sentry, not the other choices

Checked on 15 August 2026.

| Choice | Cost at Alethical's size | What it would mean | Decision |
| --- | --- | --- | --- |
| [Sentry Developer](https://sentry.io/pricing/) | $0, 5,000 errors a month, 30-day view, 1 user | Purpose-built error grouping, stack views, a dashboard, and email on each new issue | **Use this** |
| [PostHog Error Tracking](https://posthog.com/pricing) | $0 for 100,000 errors a month, 1-year retention | A much larger product and analytics system; its FastAPI setup needs manual capture anyway | Do not add a second broad data platform for this narrow job |
| [Railway logs and monitors](https://docs.railway.com/observability) | Logs are included; monitors require Pro | Railway monitors CPU, memory, disk, and network. It keeps logs but does not group and email application errors | Keep it for readable logs, not alerts |
| Build it inside Alethical | More Railway storage and maintainer time | We would own an error table, duplicate grouping, stack display, email rules, retention, cleanup, and a dashboard | Do not rebuild a standard service |
| Self-host OpenTelemetry | More running services and maintainer time | A collector, storage, dashboard, and alert engine would all need operating | Too much machinery for 1 maintainer |

Sentry is not Alethical's answer-quality record. It never receives model prompts,
questions, answers, bill passages, or full provider replies. Answer evaluation and the
evidence trail remain inside Alethical. Stale-data prevention is separate work in
[#800, which stops current-status answers when the source record is too old](https://github.com/alethical-org/alethical/issues/800).

## First setup

1. Sign into Sentry through Google with `alethicaldev@gmail.com`. Use organization
   `Alethical`, United States storage, the Developer plan, and 1 FastAPI project named
   `alethical-api`. Never connect a maintainer's personal Google or GitHub account.
2. Keep error monitoring, spike protection, server-side scrubbing, default scrubbers,
   and **Prevent Storing of IP Addresses** on. Keep logs, tracing, profiling, metrics,
   JavaScript source fetching, and source-code connections off.
3. Keep the project's default alert rule on. Sentry creates projects with email on every new issue unless that default is turned off.
4. Copy the project's client address from **Project Settings → Client Keys (DSN)**.
5. Add it to the Railway `alethical-api` service as `SENTRY_DSN`.
6. Let Railway release the current `main` commit again.
7. In a Railway shell for `alethical-api`, run `uv run python -m alethical.monitoring`.
8. Confirm 1 `monitoring / verification` event appears in Sentry and its email arrives.
9. Open the event and confirm it has 0 users and no **Request**, **User**,
   **Breadcrumbs**, network location, or local-variable values.

The client address can send events into that one Sentry project. It cannot read events,
change settings, or open the Sentry account. Keep it in Railway rather than the shipped
frontend so random browsers cannot fill the free allowance.

## During an incident

1. Open Sentry **Issues** and filter to `environment:production`.
2. Filter `alethical.area` to `ingestion`, `auth`, `chat`, or `server`.
3. Open the newest event and use its release, code stack, route pattern, and operation to find the failed code path.
4. Open Railway's `alethical-api` logs for the same time. Railway keeps the privacy-safe operational lines Sentry deliberately does not copy.
5. Fix and release the cause, then resolve the Sentry issue.
6. If the same failure returns, Sentry treats it as a regression and alerts again.

Sentry groups by the area and operation Alethical supplies, then by the error stack. The
same broken provider call should become 1 issue rather than 1 email per request.

## Turn it off

Remove `SENTRY_DSN` from Railway and release the service again. Alethical continues to
write the same privacy-safe Railway logs; it stops creating Sentry events. No code change
or database change is needed.
