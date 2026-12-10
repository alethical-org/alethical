<!-- describes: apps/frontend/src/screens/redesign/PlacementRecordScreen.tsx, apps/frontend/src/lib/policyAds.ts, apps/frontend/src/lib/share.ts, apps/frontend/src/navigation/webRoutes.ts, apps/frontend/src/navigation/links.ts, apps/frontend/src/navigation/documentTitle.ts, apps/frontend/api/page.ts -->

# How a placement record works

**Net.** Every paid policy ad on alethical.com has its own public page at
`/placements/{number}` that says who paid, where the ad ran, when, and for how much when
that is recorded. It is Alethical's own record, not a filing with the FCC, and the page says
so under its heading.

## Ways in

- **Placement record** under any paid ad on a bill page or a profile's **Policy ads**.
- A shared or typed address, `/placements/1001` for example.
- An address that is not a positive whole number, or a number with no paid placement, shows the
  site's page-not-found screen.

## What it shows

- **Back to {name}**: the profile the ad ran on, otherwise the bill, otherwise Home.
- The heading **Alethical placement record**, the line "This is Alethical’s own record, not
  a filing with the FCC", and a **Share** button.
- Facts, in this order, each shown only when it applies:
  - **Placement ID**: the placement number, such as 1001.
  - **Profile**: the legislator or candidate the ad ran on, as a link.
  - **Bill**: "HF 5162 · {title}", as a link, and **Position**: "Supports this bill" or
    "Opposes this bill". A profile ad that names no bill has neither row.
  - **Paid for by**, and **Format**: "Video", "Text" for an ad that holds only its
    written message, or "Print".
  - **Run dates**: "Dec 1 to Dec 31, 2026", or "From Dec 1, 2026" with no last day.
  - **Status**: "Running", "Ended {date}" or "Suspended {date}". An ad that has not started
    or was withdrawn has no Status row.
  - **Amount paid**: whole dollars, such as "$2,400", or "Not recorded" when staff have not
    entered it. It never reads $0 for a missing amount.
- **Ad**: the video with the same controls as on a bill page and a **Transcript** in the
  payer's name, or, for a text-only ad, its message in a bordered box with no player.

## States

- Loading: grey placeholder bars where the facts will be.
- Error: "Couldn’t load this placement record right now. Please try again in a moment."
  with **Try again**.
- Ended or suspended: the facts stay; the video plays only when the API setting
  `POLICY_ADS_ENDED_PLACEMENT_PLAYABLE` allows it, otherwise the record shows the message
  without a player.

## Counting

A running ad on this page is counted as shown and as opened the same way as on a bill page.
Ended, suspended and not-started ads are not counted.

## Limits

- The page is kept out of search results (`noindex`); its address stays the same, so a
  shared link keeps working.
- Share previews carry the page name only, "Alethical placement record {number}", with no
  payer, amount or position.

## Data sources

`GET /api/v1/placements/{number}`, read fresh on every visit, as described in
[the policy ads system design](../architecture/policy-ads-system-design.md) §4.3.

## What happens to reader data

Nothing is stored about the visitor. A count sends only the placement number and "shown"
or "opened".
