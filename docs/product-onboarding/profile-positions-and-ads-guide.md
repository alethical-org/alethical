<!-- describes: apps/frontend/src/components/policyAds/ProfileSections.tsx, apps/frontend/src/components/policyAds/PositionsEditor.tsx, apps/frontend/src/lib/profileContent.ts, apps/frontend/src/data/profileContent.ts, apps/frontend/src/screens/redesign/LegislatorProfileWebScreen.tsx, apps/frontend/src/screens/redesign/LegislatorProfileMobileScreen.tsx, apps/frontend/src/screens/CandidateProfileScreen.tsx, apps/frontend/src/screens/CandidateAccountScreens.tsx -->

# How positions, own videos and policy ads work on profiles

**Net.** Legislator and candidate profiles on alethical.com can show the person's own
positions by issue, a legislator's own video, and paid **Policy ads** booked on that
profile. Alethical staff post a legislator's words by hand after confirming them through
the legislator's official legislative email. An approved candidate campaign writes its own
positions on its manage page.

## Where they appear

- **Legislator profile** (`/legislators/{name}`), Overview: after the official facts
  (biography and committees) come **Positions** and **Video from {Title Name}**, then the
  chief-authored bills, then **Policy ads**, then the roadmap cards.
- **Candidate profile** (`/candidates/{id}`): after the official facts and the campaign
  statement come **Positions**, then **Policy ads** last. Candidates have no own video.
- Each section is left out when it has nothing to show.
- Addresses: `#positions`, `#own-video` and `#policy-ads` jump to each section.

## Positions

Positions are grouped under their issue. Each shows a bill label such as **HF 5162** (a
link to the bill) or **Proposal, no bill**, the date ("Published October 20, 2026", or
"Edited {date}" once changed), the words, and **Report this**, which opens the Contact us
page. One line closes the section, once, under all the positions:

- Legislator: "Confirmed as sent from {Title Name}’s official legislative email. Its
  accuracy was not checked." There is no "Managed by" line. The wording lives in 1
  place, `LEGISLATOR_SOURCE_LINE` in `apps/frontend/src/lib/profileContent.ts`.
- Candidate: "Alethical verified this account’s authority to represent {name}, not the
  accuracy of what it writes".

While positions load, grey bars show. If they cannot load, the page says "Positions are
unavailable" with **Try again**.

## Video from {Title Name}

A legislator's own video, posted by staff, with "Posted {date}", the line "Their own video,
not a paid ad", a player with the same controls as policy ads, a **Transcript** and the
same closing line as Positions, once, under the video. It appears only after staff approve
it.

## Policy ads

Paid ads booked on the profile, 1 column on a phone and 2 from tablet up. Each card shows
the ad (a video, or the ad's message in a bordered box with no player), "Supports HF 5162"
or "Opposes HF 5162" when the ad names a bill, **Paid for by** and the payer, and
**Placement record**. They are counted as shown and opened exactly like bill-page ads; see
[the bill page guide](bill-page-policy-ads-guide.md).

## How a legislator adds their own words

There is no legislator editor or upload. The **Claim this profile** card says: "To add your
positions or a video to this profile, contact us from your official legislative email
address. We confirm it with you and post your own words." with a **Contact us** link to the
general contact form.

## How a candidate campaign manages positions

On **Manage this profile** (`/candidates/{id}/manage`), signed in as the account that holds
the approved profile claim, the **Positions** section sits after the campaign statement:

- The list of current positions, each with **Edit** and **Remove**, or "No positions yet".
- **Add a position** (or **Edit position** while editing): **Issue**, chosen from the
  site's issue list on `/bills`; **Bill (optional)**, a House or Senate file number such as
  HF 5162; **Position**, up to 2,000 characters; **Save position** and **Cancel**.
- A bill Alethical does not hold shows "We don’t hold that bill. Check the number or leave
  Bill empty" under the Bill field, and nothing is saved.
- While saving, the button reads "Saving position…". A failed save keeps the text and shows
  "We couldn’t complete this request" with **Try again**. A change made elsewhere first is
  refused, and the list reloads.

Anyone else signed in, and anyone signed out, gets the manage page's existing access
messages and no editor; the API refuses their writes too.

## Data sources

`GET /api/v1/profiles/{kind}/{id}/own-content`, `GET /api/v1/profiles/{kind}/{id}/policy-ads`
and the owner routes under `/api/v1/me/profile-content/candidate/{id}`, described in
[the policy ads system design](../architecture/policy-ads-system-design.md) §4.3 and §4.4.

## What happens to reader data

Reading a profile sends nothing about the reader. A campaign's positions are public once
saved, with their published and edited dates.
