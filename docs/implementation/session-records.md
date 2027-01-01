# Minnesota session checks

[Delivery record](https://github.com/alethical-org/alethical/issues/3256) · [Data ingestion guide](../operations/public-record-refresh-status.md)

1. Compare the [95th Legislature](https://www.lrl.mn.gov/legdb/results?search=session&q=&gender=&sess=95&body=Both) to the incoming list by member ID, chamber and seat. On January 1 the preview had 133 House and 67 Senate members plus the [51A notice](../architecture/legislator-roster-canonical-membership-spec.md#incoming-and-past-legislators). Check current, incoming and past searches on each site before the change. At the January 4 Minnesota handover confirm verified promotion and open prior profiles by their original addresses. If a source disagrees, keep verification pending.
2. Run `node apps/frontend/scripts/check-bill-rollover.mjs` from the root. Check the same bill numbers in Alethical.AI under Legislation, Bills. On January 1 the previous regular session had HF 5162 and SF 5310. Neither chamber listed a numbered 2027 bill. Repeat on the first publication and at the January 12 opening. Compare scheduled run times and the actual bill links, including action dates and prior sessions.
3. Compare a newly filed report and amendment against Board records. Keep an edition when a later schedule entry is blank. Hold unmatched totals. Check the 2026 year-end release from February 2, 2027 at 8 a.m. Central under the [Board calendar](https://cfb.mn.gov/pdf/calendars/2027_general_disclosure_calendar.pdf) and [publication rule](https://www.revisor.mn.gov/statutes/cite/10A.20#stat.10A.20.1b).
4. In [Filings](https://alethical.ai/research/campaign-finance?tab=filings), check sorting, a later page, the linked report year and edition, stale links and Back. Recheck the source if a filing lacks figures.
5. Check the signed-in [activity service](../operations/legislative-activity.md) independently of the screen. Compare event dates and original records for HF 3826. Keep manual review separate from posting and alerts. In [Recent activity](https://alethical.ai/research/bills?tab=activity), select Custom and use March 25, 2026 for both dates. Compare the 2 HF 3826 hearings, open a bill, then return to the same entry. Try Today, Yesterday, filters, a second page and a failed update. The page follows the reviewed Legislation drawing, section 4, revision 211.

## Regression checks

For [changes between reads](https://github.com/alethical-org/alethical/issues/3264), test all 5 paths with records added, removed or corrected. Never apply a live source change to run a test.

1. Return to a roster tab after the term changes. Simulate a reconnect while confirmation is pending. Try a correction between Past Legislators pages and reload with the search intact.
2. Split a capped result and drop a previously seen file from a smaller range. Refuse the incomplete list. Check each empty chamber independently against the matching status and text links of a known bill, including when the other chamber has published bills.
3. Supply both a valid and an unreadable amendment. Hold the update. Reuse a receipt date only for the same registration, year, type, report name, cutoff, election kind and amendment when earlier dates agree.
4. Replace a filed report without changing either the count or the dates. The next page must ask for a fresh list. Confirm the newly selected edition opens and the filters survive.
5. Correct an activity entry after the first page. Try Next and Previous separately, then lose the connection during reload. Check that the old entries stay hidden until a fresh read succeeds.

### Common searches and filing versions

- Start Current Legislators with either roster response delayed. Let the new term take
  effect between reads. Only confirmed rows may appear. Try again after a failed check.
- Compare the full ordered bill IDs before and after ranking changes. Check exact words,
  partial words, misspellings and phrases. A first page with no matches needs only
  one search. A later empty page must still give the full count.
- Compare the selected report, All years and account cards with a Board viewer total
  from before an amendment. Keep the amount and its period without claiming that the
  amendment is included. Try an old link after replacement of the report list.
- In [Recent activity](https://alethical.ai/research/bills?tab=activity), filter February 24,
  2025 by Jobs and Economic Development in the Senate. Check [SF 1832](https://www.revisor.mn.gov/bills/94/2025/0/SF/1832/)
  appears once as introduced with the initial referral. Keep later actions separate.

### Additional checks

- At 320, 360, 375 and 390 pixels on the public site, read the entire search hint on Bills and all 3 legislator lists. Check the last digit of each chamber count and select Senate. Enlarge the text and type, then clear. Hints and filters can wrap, and the field keeps its height. A page can hide part of a control even when the page itself fits.
- Read long party and committee names inside the card edges at normal and enlarged text. Open each filter and bill sort near the screen edges, rotate the phone and select the last available choice. Check that the first choice gets the tap even where it covers another control. Delay chamber totals, bill topics, the session name and the records date until the pointer is down on the session or sort button. Release, drag away or cancel. Check that the intended button stays put, only a completed click opens the list and the topics still appear. Also load topics after opening sort and confirm the choices stay in reach.
- Switch rosters while typing 26A. Check both sites keep the query, restart at page 1 and show only the selected roster. Disconnect during the switch. A missing response cannot confirm a handover or an empty roster. Before the PDF changes, compare the Library surname and seat with the member page.
- Check a carried bill, a new bill and a special session reusing a number. The status and text addresses must point to the same file, year and sitting. After a confirmed removal, keep the original action for history and use the accepted XML for Recent activity. Older imports without that pointer keep their existing evidence.
- A malformed Board row, conflicting registration or empty statewide register makes that list unreadable. Continue checking the other lists. Keep direct report checks running independently. A correctly shaped empty report list can be valid.
- A missing report inside the published range must not be masked by carried records at the end. A receipt date correction can reorder pages without replacing the catalogue. Check for a changed list before paging, preserve the selected edition on report links and keep keyboard focus when paging by keyboard.
- Return to Today or Yesterday after a minute or select the same day again to recheck. Cross midnight in Minnesota on page 2. Check the new date starts at page 1 with the chosen filters. Compare House recordings, Senate indexes and Senate minutes and verify that a corrected archive can remove its previous entries, including the last event in a committee.
