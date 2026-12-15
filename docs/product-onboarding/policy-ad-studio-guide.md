# Policy ad studio guide

<!-- describes: apps/alethical-ai/src/pages/PolicyAds.tsx, apps/alethical-ai/src/pages/PolicyAdForm.tsx, apps/alethical-ai/src/pages/PolicyAdReviews.tsx, apps/alethical-ai/src/pages/policyAds/**, apps/alethical-ai/src/pages/policyAds.css -->

Policy ad studio is where an Alethical.AI customer asks to place a policy ad or a written
position on alethical.com and follows each request through review. Policy ad reviews is
where Alethical admins read each request, set an ad's public wording and video, approve,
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

The form offers 4 kinds of request:

| Choice | What it places |
| --- | --- |
| Video ad on a bill page | A video ad on a bill, in its support or oppose list |
| Video ad on a candidate or legislator profile | A video ad on a profile |
| Written position on a bill (no video) | A free written statement in the bill page's Written positions |
| Print ad | A print ad |

A bill request picks the bill, the version and section it cites, and whether it supports
or opposes the bill; the form shows where on the bill page it will appear. Every request
carries a message. Paid ads also ask for "Paid for by" and "Sponsor type"; the form says
"Alethical will contact you about price and payment". A written position asks for a Name
and an optional Organization instead, and never shows Paid for by or a sponsor type.

For a profile ad, **Where it will appear** opens the selected profile on Alethical.com
in a new tab. Look for **Policy ads** while ads are running. On a candidate profile, they
appear above "Request a paid ad". On a legislator profile, they appear after
"Chief-Authored Bills". The same profile link and placement appear when the request
includes an optional bill.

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

Opening a request shows its message, facts, How we reach you, the surrounding bill text
and, for a video ad, its Public wording and Video. The Bill version reads as alethical.com
names it ("As introduced · May 17, 2026") and links to that version on revisor.mn.gov. The
surrounding bill text labels each section the way alethical.com's bill page numbers it
("SEC. 1"), shows each paragraph on its own, and strikes through wording the bill removes
from current law. A video ad's Public wording starts empty, never as the buyer's message:
staff type the words that will run, and Approve stays unavailable while it is empty. The
saved wording shows again whenever the request is reopened. Staff also attach the video;
with no video the page says "No video attached. This ad will appear as text only." On every
video ad awaiting a decision, "Before approving, get the buyer’s OK on this exact wording
and video by private email" shows directly above Approve. A written position has no Public
wording and no such line: it publishes the author's own words. Changing the wording or
video of an approved ad that is not live shows "Changing approved wording or video starts
a new review".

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
