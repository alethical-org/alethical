# Policy ad studio guide

<!-- describes: apps/alethical-ai/src/pages/PolicyAds.tsx, apps/alethical-ai/src/pages/PolicyAdForm.tsx, apps/alethical-ai/src/pages/PolicyAdReviews.tsx, apps/alethical-ai/src/pages/policyAds/**, apps/alethical-ai/src/pages/policyAds.css -->

Policy ad studio is where an Alethical.AI customer asks to place a policy ad or a written
position on alethical.com and follows each request through review. Policy ad reviews is
where Alethical admins read each request, set the ad text and video, approve,
request changes or decline, schedule an approved ad and suspend a live one. The rules the
system follows are in
[policy-ads-system-design.md](../architecture/policy-ads-system-design.md).

## Ways in

- **Policy ad studio** (`/policy-ads`): the item after My reports in the desktop
  sidebar, the Account menu and the phone menu, for every signed-in Alethical.AI customer.
- **Request an ad** (`/policy-ads/new`): the button on Policy ad studio; with no requests
  yet it reads "Request your first ad". "Revise and resubmit" on a request that needs
  changes opens the same form filled in (`/policy-ads/new?revise={id}`).
- **A request's page** (`/policy-ads/{id}`): each row in My requests.
- **Policy ad reviews** (`/admin/policy-ads`): the Admin group in the sidebar, Account
  menu and phone menu, shown only to Alethical admins, with the number of requests waiting
  for review. Anyone else who opens the address sees "Couldn’t find that page".

## Requesting an ad

Choose 1 of 4 request types to open the form:

| Choice | What it places |
| --- | --- |
| Video ad on a bill page | A video ad on a bill, in its support or oppose list |
| Video ad on a candidate or legislator profile | A video ad on a profile |
| Written position on a bill (no video) | A free written statement in the bill page's Written positions |
| Print ad | A print ad |

Use **Search by bill number or title** to choose a bill. The form shows the cited
version, lets you choose a section and asks whether you support or oppose the bill.
A profile ad can include a bill. A print ad has no bill. If the selected bill has no
section to cite, choose another bill or try again later. For a profile ad, you can
also clear the optional bill and continue.

For a profile ad, start with **Search by name** and choose a **Candidate or legislator
profile**. **Where it will appear** opens the selected profile on Alethical.com in a
new tab. Look for **Policy ads** while ads are running. On a candidate profile, they
appear above **Request a paid ad**. On a legislator profile, they appear after
**Chief-Authored Bills**. **Clear profile** brings back the search and keeps other
entries, including any optional bill.

Every request carries a message. For paid ads, enter **Paid for by** and choose a
**Sponsor type**. Alethical will contact you about pricing and payment and review the
complete ad before publication. A written position asks for a **Name** and an optional
**Organization**. **Ad requirements** and **Position requirements** show what the
message must cover and add bill-specific requirements once you pick a bill.

Buyers upload nothing. A video request says "Have a finished video or supporting files?
We’ll email you to collect them."; the others say "Have supporting files? We’ll email you
to collect them."

**How we reach you** ("Only Alethical sees these") holds an Email and "Another way to
reach you (optional)". Neither is ever shown on alethical.com.

Submitting checks required fields first and moves to the first one missing. If saving
fails, the form says "Not saved. Your entries are kept." and nothing typed is lost.

## Following a request

My requests lists each request with its subject, position and status:

| Status | Meaning |
| --- | --- |
| In review | Waiting for an Alethical admin |
| Changes requested | The admin's note is shown, with Revise and resubmit |
| Declined | The reason and the day it was declined |
| Approved | A paid ad approved and waiting for its first day |
| Live | Running now; a written position is Live as soon as it is approved |
| Ended | A paid ad whose last day has passed |
| Suspended | Taken down by Alethical |

A Live ad links "View on Alethical.com": a paid ad to its placement record, and a written
position to its bill page's Written positions section. A written position never links a
placement record. A suspended request shows only "Suspended"; the reason staff gave stays
private to Alethical.

A request's page shows the facts of the request, its review history, How we reach you
(leaving out the optional field when it is empty) and, for a Live or Ended paid ad, its
results: Times shown and Times opened, with "Not counted yet" before any count exists.
Written positions have no results.

## Reviewing requests (Alethical admins)

Policy ad reviews lists requests in 3 groups:

- **Waiting for review**: new and resubmitted requests, and approved ads whose wording or
  video staff are changing.
- **Approved**: paid ads approved but not yet running.
- **Live**: running ads, approved written positions and suspended requests, which stay
  reachable here.

On a computer the request opens beside the lists. On a tablet or phone it opens below
them: the page moves to the request's name once it loads, and Back returns to the list
where the reader left it.

Opening a request shows the buyer's private message, facts, contact details and
surrounding bill text. The Bill version uses the name on Alethical.com and links to
the source on revisor.mn.gov. The section labels match the bill page. Struck-through
words are text that the bill removes from current law.

For a video ad, enter the words readers will see in **Ad text shown on Alethical.com**.
**Approve** becomes available once you enter the ad text. **Attach video** adds a video
and lets you play it in the review. WebVTT captions are available in the player.
**Open captions** opens other saved caption files in a new tab. If the preview fails,
**Try again** gets fresh preview links. Use **Replace video** or **Remove video** before
the ad goes live. Removing the video clears its captions from the ad too. Without a
video the review says
“No video attached. This ad will appear as text only.”

“Before approving, get the buyer’s approval by email for the exact ad text and video,
if included” appears above **Approve**. Changing approved ad text or video starts a
new review. A written position publishes the author's own words.

Approve, Request changes (with a "Note the customer sees") and Decline (with a "Reason the
customer sees") decide the request. A live ad is read only: staff can view it on
alethical.com or Suspend it with a "Reason for suspending", which the buyer never sees.

### Schedule

A paid ad, once approved, has a Schedule: "First day", "Last day (optional)" and "Amount
paid (optional)" in dollars, and "Save schedule". The ad does not run until it has a first
day. Save schedule is unavailable until a value changes and again after saving; it sends
only the values that changed. A last day before the first day shows "The last day can’t
be before the first day" under the last day and moves there. After saving, "Schedule
saved" shows beside the button (under it on a phone) and is announced to screen readers.
If saving fails, every entered value stays, "Couldn’t save the schedule. Try again" shows,
and the button reads "Try again". If the server refuses the values, every entered value
stays, its reason shows (or "Not saved. Your entries are kept." when it gives none), and
the button keeps its label. No message moves anything below it.

Once an ad is running its first day reads only and only the amount can change. A
suspended ad's schedule reads only, with a missing amount shown as "Not recorded". A
written position is free and has no Schedule.

## Loading and errors

Each page shows a loading outline while it reads. If a list cannot load, it says
"Couldn’t load your ad requests" or "Couldn’t load requests" with Try again; a request
that cannot load says "Couldn’t load this request", also with Try again, and in Policy ad
reviews the lists stay beside it. Another account's request, or an
address that does not exist, shows "Couldn’t find that page".

## Limits

- A bill must have its text held by Alethical to be cited, because a request names the
  cited section.
- Payment is arranged by email; nothing is charged in the app.
- Results are counts of times shown and opened, never who saw an ad.

## Data and privacy

Requests, review history, placements and counts come from the policy ads API
(`/api/v1/finance/policy-ads/` for customers, `/api/v1/admin/policy-ads/` for admins).
Bill titles, versions and sections come from Alethical's legislative records. A customer
sees only their own requests. The email and other contact details are seen only by the
customer and Alethical admins. A suspension reason is kept for Alethical only.
