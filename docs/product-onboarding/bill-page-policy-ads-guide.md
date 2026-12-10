<!-- describes: apps/frontend/src/components/policyAds/BillPolicyAdsBand.tsx, apps/frontend/src/components/policyAds/BillExplainers.tsx, apps/frontend/src/components/policyAds/RequestPaidAd.tsx, apps/frontend/src/lib/paidAdRequests.ts, apps/frontend/src/components/billDetail/SummaryTab.tsx, apps/frontend/src/components/billDetail/BillHeader.tsx, apps/frontend/src/components/billDetail/FactsRail.tsx, apps/frontend/src/components/policyAds/PolicyAdPlayer.tsx, apps/frontend/src/components/policyAds/usePageView.ts, apps/frontend/src/components/policyAds/useSectionLanding.ts, apps/frontend/src/lib/policyAds.ts, apps/frontend/src/data/policyAds.ts, apps/frontend/src/hooks/usePolicyAds.ts, apps/frontend/src/screens/redesign/BillDetailWebScreen.tsx, apps/frontend/src/screens/redesign/BillDetailScreen.tsx, apps/frontend/public/media/hf-5162/* -->

# How policy ads work on a bill page

**Net.** A bill page can carry paid ads that support or oppose the bill, free written
positions, and, on HF 5162 only, 2 short explainer videos Alethical made. Every bill page
also offers **Request a paid ad**, which opens the Contact us form with the bill named.
Every paid ad says who paid for it and links to its own placement record. Nothing shows
until an Alethical admin approves an ad and its first day arrives.

## Where it appears

- On alethical.com, on a bill's page (`/bills/{bill}`), in the **Summary** view. Other tabs
  do not show it.
- **Two things to consider** (HF 5162 only) sits near the top: on a computer it opens the
  right column, above the facts card; on a tablet or phone it follows **Key points**.
  On a computer the bill's status ("In Committee") then shows under the title, and the
  facts card starts at **Latest action** instead of repeating it.
- The paid ads, **Request a paid ad** and written positions sit below the summary and
  before the bill's actions: across the page on a computer, in the single column after the
  Summary section on a tablet or phone.
- **Request a paid ad** shows on every bill page, also when no ads run, while the ads load
  and if they fail to load. Sections with nothing to show (no ads, no written positions)
  are left out: no heading, no empty message.
- Addresses ending `#two-things-to-consider`, `#ads-support`, `#ads-oppose` or
  `#written-positions`, with or without `?tab=summary`, open the page at that section, its
  heading just below the bars pinned to the top of the window. If the section is the last
  thing on the page, the page scrolls as far as it goes. Scrolling, touching the screen or
  pressing a key while the page loads keeps the reader where they are. **Back** returns to
  the page the link was followed from.

## What it shows

1. **Two things to consider** (HF 5162 only). 2 videos Alethical made. "Sponsored by
   Alethical" and an **Official bill page** link to the Revisor's page show once, under the
   heading. Each video shows its poster with a play button, its title, its length ("0:30")
   and **Transcript**. They are not ads: they carry no placement number, no payer and are
   never counted.
2. **Ads that support this bill** and **Ads that oppose this bill**. Each card shows the
   ad, **Paid for by** and the payer's name, and a **Placement record** link to
   `/placements/{number}`. A video ad plays in place; an ad with no video shows its
   message in a bordered box in the same card, with no player. The order is fresh on
   each visit.
3. **Request a paid ad**. A tinted box after the support and oppose ads, or in their place
   when none run: "For any sponsor. Ads are reviewed and show who paid." and the
   **Request a paid ad** link. It opens the Contact us form with Subject "Paid ad on
   {bill number}" and a message naming the bill page and its address, both editable
   ([contact-us-guide.md](contact-us-guide.md)). Pricing, uploads and payment are not part
   of the page.
4. **Written positions**. Free positions, each with a **Supports** or **Opposes** label,
   the writer's own words and a byline: "By {name}, {organization}" or "By {name}". They
   carry no **Paid for by** line and no **Placement record** link. A web address in the
   words stays plain text, not a link.

## Controls

- **Play** on an explainer's poster ("Play {title}") opens that video full screen, with the
  browser's own controls. Leaving full screen pauses it and returns the reader to the same
  video's **Play**. Hiding the page (another tab, a minimized window) pauses it too. Going
  Back to the bill page finds it paused where the reader left it, and **Play** carries on
  from there. Where a browser cannot fill the screen, the video plays below its row
  instead.
- **Play** and **Pause** on a paid ad. The button names what it plays ("Play ad paid for by
  {payer}"). Starting 1 video pauses any other on the page. Leaving the page, for
  example to open a placement record, or hiding it (another tab, a minimized window)
  pauses the video where it is. Going Back finds it paused at the same place, and it
  plays again only when the reader presses **Play**.
- **CC** turns captions on and off. It shows only when the ad has a caption file.
- **Full screen** opens a paid ad's video full screen, where the browser's own controls appear.
- **Transcript** opens and closes the words of the video below it (below the whole row for
  an explainer).
- **Request a paid ad** opens the Contact us form in the app; opening it in a new tab works
  too, because the link is a real address carrying only the purpose and the bill's id.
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
- Until that read answers, the paid ads and written positions are absent and **Request a
  paid ad** shows. Coming back to a bill within the app, without a reload, never shows an
  earlier visit's ads or order: the section keeps the height it last had at that window
  width, so the bill's actions below and a reading position restored by **Back** stay
  where they were, and the ads fill that space when the new list arrives.
- If that read fails, the ad sections are left out and **Request a paid ad** still shows; the
  rest of the bill page is unaffected.

## Data sources

Ad requests, admin review and placements are described in
[the policy ads system design](../architecture/policy-ads-system-design.md). The HF 5162
explainer videos, posters and caption files are stored with the site under
`apps/frontend/public/media/hf-5162/`.

## What happens to reader data

Playing or scrolling past an ad sends only the placement number and "shown" or "opened".
No account, address or reading history is sent with a count.
