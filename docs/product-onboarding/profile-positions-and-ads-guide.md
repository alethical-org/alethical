<!-- describes: apps/frontend/src/components/policyAds/ProfileSections.tsx, apps/frontend/src/components/policyAds/PositionsEditor.tsx, apps/frontend/src/lib/profileContent.ts, apps/frontend/src/data/profileContent.ts, apps/frontend/src/screens/redesign/LegislatorProfileWebScreen.tsx, apps/frontend/src/screens/redesign/LegislatorProfileMobileScreen.tsx, apps/frontend/src/screens/CandidateProfileScreen.tsx, apps/frontend/src/screens/CandidateAccountScreens.tsx, apps/frontend/src/hooks/useContactProfile.ts, apps/frontend/src/components/policyAds/RequestPaidAd.tsx, apps/frontend/src/lib/paidAdRequests.ts, apps/frontend/src/components/candidates/CandidateClaimPanel.tsx -->

# How positions, own videos and policy ads work on profiles

**Net.** Legislator and candidate profiles on alethical.com can show the person's own
positions by issue, a legislator's own video, and paid **Policy ads** booked on that
profile. Every profile also offers **Request a paid ad**. Alethical staff post a
legislator's words by hand after confirming them through the legislator's official
legislative email. An approved candidate campaign writes its own positions on its manage
page.

## Where they appear

- **Current legislator profile** (`/legislators/{name}`), Overview: after the official facts
  (biography and committees) come **Positions** and **Video from {Title Name}**, then the
  office card (below), then the chief-authored bills, then **Policy ads**, then the
  roadmap cards. On a tablet or phone the office card follows the Contact section when the
  profile has no positions or video.
- **Candidate profile** (`/candidates/{id}`): after the official facts and the campaign
  statement come **Positions**, then **Policy ads**, then **Request a paid ad**, then the
  claim area last (the claim button, the claims-closed message or the manage link, as
  before). Candidates have no own video.
- Each section is left out when it has nothing to show, except **Request a paid ad** and
  the current legislator's office card, which always show.

## Positions

Positions are grouped under their issue. Each shows a bill label such as **HF 5162** (a
link to the bill) or **Proposal, no bill**, the date ("Published October 20, 2026", or
"Edited {date}" once changed), the words, and **Report this**. One line closes the section, once, under all the
positions:

- Legislator: "Confirmed as sent from {Title Name}’s official legislative email. Its
  accuracy was not checked." There is no "Managed by" line. The wording lives in 1
  place, `LEGISLATOR_SOURCE_LINE` in `apps/frontend/src/lib/profileContent.ts`.
- Candidate: "Alethical verified this account’s authority to represent {name}, not the
  accuracy of what it writes".

While positions and the video load, nothing shows in their place. If they cannot load,
the page says "Positions are unavailable" with **Try again**. They and the Policy ads
section arrive after the rest of the profile. A reader who has already scrolled past the
place a section goes in keeps what they are looking at in view when it arrives, in every
browser; a reader at the top of the page, or above that place, sees the page grow below
them. A reader who opens a bill from a legislator profile and goes Back returns to the
same place: the page waits for the legislator's positions and video, which sit above the
bills list, before scrolling back, for at most 2 seconds. Only a Back or Forward visit
waits, and a reader who scrolls, touches, clicks or presses a key during that wait stays
where they are.

**Report this** opens the Contact us form with editable words about that one position. The
address carries only the purpose, the profile's id and the position's id; the form reads the
words from the profile's own records. The subject is "Report a position on {Name}’s
profile" and the message is "I’m reporting this position on {Name}’s profile ({profile
address}): “{opening words}…” under {Issue}, published {date}. What’s wrong: ". The opening
words stop at a word near 80 characters; a shorter position is quoted whole, with no "…".
If the profile or the position cannot be read (a removed position, an unknown id or a failed
load), the form opens blank, as the footer's Contact us does. See
[the Contact us guide](contact-us-guide.md).

## Video from {Title Name}

A legislator's own video, posted by staff, with "Posted {date}", the line "Their own video,
not a paid ad", a player with the same controls as policy ads, a **Transcript** and the
same closing line as Positions, once, under the video. It appears only after staff approve
it.

## Policy ads

Paid ads booked on the profile, 1 column on a phone and 2 from tablet up. Each card shows
the ad (a video, or the ad's message in a bordered box with no player), "Ad supports HF 5162"
or "Ad opposes HF 5162" when the ad names a bill (the word "Ad" keeps it from reading as the
profile's own stance), **Paid for by** and the payer, and
**Placement record**. They are counted as shown and opened exactly like bill-page ads,
and every video on a profile pauses when the reader leaves or hides the page; see
[the bill page guide](bill-page-policy-ads-guide.md).

## How a legislator adds their own words

There is no legislator editor or upload. Each current legislator profile has 1 light green card
headed "Are you {Name} or on the office staff?", using the name the profile's heading
prints ("Rep. Patty Acomb"). It says: "Send positions or a video for this profile, or an
update to what’s posted. Write from the office’s official legislative email address. We
confirm it with you, then post your own words." with a **Request to claim or update**
button. Under a divider the same card says "For any sponsor, including this legislator’s
campaign. Ads are reviewed and show who paid." with a **Request a paid ad** link. Only the
button and the link can be clicked.

**Request to claim or update** opens the contact form with editable words naming the
profile: subject "Claim or update {Name}’s profile" and message "I’m writing from {Name}’s
official legislative email address about this profile: {profile address}. I’d like to:".
The address carries only the purpose and the legislator's id.

The roadmap keeps **Why the votes?** and adds **Claimed profiles** after it, with no
button: "Claiming links you to this existing record, so you can manage your biography,
write up the bills you’ve worked on, and add your own context. Verified against official
legislative records."

## Request a paid ad

Current legislators have this link inside the office card. Without current service,
the same spot shows only the general ad request. The office invitation and planned
claim features would imply someone still holds office, so both are omitted. On a candidate profile it
is a tinted box after **Policy ads**, or in their place when none run, above the claim area:
"For any sponsor, including this candidate’s campaign. Ads are reviewed and show who
paid." Both show when no ads run and when candidate claims are closed. **Request a paid
ad** opens the contact form with subject "Paid ad on {Name}’s profile" and message "I’d like
to place a paid ad on {Name}’s profile: {profile address}.", both editable; the address
carries only the purpose and the profile's id. Pricing, uploads and payment are not part of
the profile. See [the Contact us guide](contact-us-guide.md).

## How a candidate campaign manages positions

On **Manage this profile** (`/candidates/{id}/manage`), signed in as the account that holds
the approved profile claim, the **Positions** section sits after the campaign statement:

- The list of current positions, each with **Edit** and **Remove**, or "No positions yet".
- **Add a position** (or **Edit position** while editing): **Issue**, chosen from the
  site's issue list on `/bills` (if that list cannot load, the field shows "We couldn’t
  complete this request" with **Try again**, and **Save position** does nothing until an
  issue can be chosen); **Bill (optional)**, a House or Senate file number such as
  HF 5162; **Position**, up to 2,000 characters; **Save position** and **Cancel**.
- Editing a position with its Bill left unchanged keeps the exact bill it names, even
  one from an earlier Legislature or a special session; a changed Bill is looked up again
  in the current Legislature's regular session.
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
