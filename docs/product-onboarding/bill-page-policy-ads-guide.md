<!-- describes: apps/frontend/src/components/policyAds/BillPolicyAdsBand.tsx, apps/frontend/src/components/policyAds/PolicyAdPlayer.tsx, apps/frontend/src/components/policyAds/usePageView.ts, apps/frontend/src/components/policyAds/useSectionLanding.ts, apps/frontend/src/lib/policyAds.ts, apps/frontend/src/data/policyAds.ts, apps/frontend/src/hooks/usePolicyAds.ts, apps/frontend/src/screens/redesign/BillDetailWebScreen.tsx, apps/frontend/src/screens/redesign/BillDetailScreen.tsx, apps/frontend/public/media/hf-5162/* -->

# How policy ads work on a bill page

**Net.** A bill page can carry paid ads that support or oppose the bill, free written
positions, and, on HF 5162 only, 2 short explainer videos Alethical made. Every paid ad says
who paid for it and links to its own placement record. Nothing shows until an Alethical
admin approves an ad and its first day arrives.

## Where it appears

- On alethical.com, on a bill's page (`/bills/{bill}`), in the **Summary** view, below the
  summary and before the bill's actions. Other tabs do not show it.
- On a computer the section spans the page under the summary; on a tablet or phone it sits
  in the single column after the Summary section.
- A bill with no running ads, no written positions and no explainer shows nothing at all:
  no heading, no empty message.
- Addresses ending `#ads-support`, `#ads-oppose` or `#written-positions`, with or without
  `?tab=summary`, open the page at that section, its heading just below the bars pinned
  to the top of the window. If the section is the last thing on the page, the page
  scrolls as far as it goes. Scrolling, touching the screen or pressing a key while the
  page loads keeps the reader where they are. **Back** returns to the page the link was
  followed from.

## What it shows

1. **Two things to consider** (HF 5162 only). 2 videos Alethical made, marked
   **Sponsored by Alethical**, each with a play button, captions, a **Transcript** that
   opens below the video, and an **Official bill page** link to the Revisor's page. They are
   not ads: they carry no placement number, no payer and are never counted.
2. **Ads that support this bill** and **Ads that oppose this bill**. Each card shows the
   ad, **Paid for by** and the payer's name, and a **Placement record** link to
   `/placements/{number}`. A video ad plays in place; an ad with no video shows its
   message in a bordered box in the same card, with no player. The order is fresh on
   each visit.
3. **Written positions**. Free positions, each with a **Supports** or **Opposes** label,
   the writer's own words and a byline: "By {name}, {organization}" or "By {name}". They
   carry no **Paid for by** line and no **Placement record** link. A web address in the
   words stays plain text, not a link.

## Controls

- **Play** and **Pause**. The button names what it plays ("Play ad paid for by {payer}",
  "Play {title}"). Starting 1 video pauses any other on the page. Leaving the page, for
  example to open a placement record, or hiding it (another tab, a minimized window)
  pauses the video where it is. Going Back finds it paused at the same place, and it
  plays again only when the reader presses **Play**.
- **CC** turns captions on and off. It shows only when the ad has a caption file.
- **Full screen** opens the video full screen, where the browser's own controls appear.
- **Transcript** opens and closes the words of the video below it.
- While a video loads, the play area shows a spinner. If it cannot play, the play area says
  "This video can’t play right now" with **Try again**.

## Counting

Alethical counts each paid ad once as shown when at least half of it is on screen during a
page visit, and once as opened the first time someone plays it. Each arrival at the page
is a new visit, including coming back to the same bill from another page; switching the
bill page's own views is not. A text-only ad is counted
as shown only. Explainers and written positions are never counted. The counts go to
`POST /api/v1/placements/{number}/counts` and carry no reader identity; a lost count never
interrupts the reader.

## Limits

- Ads show only while running: approved, its first day reached and its last day not passed.
- The section reads `GET /api/v1/bills/{bill}/policy-ads` on each visit, with no cache, so a
  stopped ad disappears on the next visit.
- Until that read answers, the paid ads and written positions are absent; on HF 5162 the
  explainers show at once. Coming back to a bill within the app, without a reload, never
  shows an earlier visit's ads or order: the section stays blank at the height it last had
  at that window width, so the explainers, the bill's actions below and a reading position
  restored by **Back** stay where they were, and the ads fill that space when the new list
  arrives.
- If that read fails, the section is left out; the rest of the bill page is unaffected.

## Data sources

Ad requests, admin review and placements are described in
[the policy ads system design](../architecture/policy-ads-system-design.md). The HF 5162
explainer videos, posters and caption files are stored with the site under
`apps/frontend/public/media/hf-5162/`.

## What happens to reader data

Playing or scrolling past an ad sends only the placement number and "shown" or "opened".
No account, address or reading history is sent with a count.
