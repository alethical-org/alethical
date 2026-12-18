# Recent legislative activity

The signed-in Alethical.AI service returns Minnesota bill introductions, committee movement and documented hearings. Today and Yesterday follow Central time. Custom ranges include both dates. Dates are shown newest first, with a stable order for events sharing a date. The chamber filter uses the chamber that took the action. The topic filter uses the same current summary labels as bill search. A new bill without a topic still appears under All topics. Keep this limitation visible whenever a topic is selected. The committee filter uses committee links backed by source IDs.

Bill histories supply formal introductions, referrals and committee reports. View source opens the readable Revisor history for the same Legislature, year, session, file type and number. The original XML address stays with the source record. An introduction with a referral appears as one event with the source wording. An action without a source date or a source link cannot appear. Filing before session, a first reading in the other chamber and a committee report do not establish a bill introduction. A committee report keeps the date the bill history gives it.

## Hearing sources

- [Minnesota House Television Archives](https://www.house.mn.gov/htv/archivesCOMM.asp?comm=94020&ls_year=94) lists completed House recordings. A named, timestamped bill chapter identifies a recorded hearing. The recording timestamp tells readers where to start listening.
- [Minnesota Senate Committee Bill Index](https://www.senate.mn/committees/cmte_bill_index.php?ls=94&cmte_id=1019) reports a hearing date and committee action. A hearing date must be paired with a recorded action or an explicit statement that the bill was heard. The date received column is the date a committee received the bill.
- [Legislative Reference Library committee minutes](https://www.lrl.mn.gov/minutes/default?body=senate&year=2025) are the source for a Senate committee whose bill index returns only `no senate_action_view`. The committee name must match exactly 1 library listing, and each minutes file must name the same committee and meeting date in its heading. A bill counts as heard only when the minutes record a motion on it that prevailed, was adopted, failed or did not prevail. A withdrawn motion or a bill with no recorded motion is reported as a gap and never shown as a hearing. Hearings from minutes link to the minutes PDF and quote the motion. Senate Rule 50.4 gives the library until October 1 to receive each year's minutes, so a missing file before that date is reported as pending.
- The Senate index keeps 1 row per referral, so it gives 1 hearing date per bill and committee referral. A bill heard again on the same referral can show only the date the Senate reports.
- Hearing coverage is partial. An empty search means no matching records were found in the sources Alethical holds. An agenda entry or scheduled meeting alone never supports a hearing event. The source and reported hearing date must match the requested Legislature, and future dates are excluded. A report appearing later in the bill history remains its own event.

HF 3826 is a comparison case. Public Safety Finance and Policy heard it March 11, State Government Finance and Policy heard it March 17 and 2 committees heard it on March 25, 2026. See [Judiciary Finance and Civil Law at 12:39](https://www.house.mn.gov/hjvid/94/899955) and [Public Safety Finance and Policy at 32:47](https://www.house.mn.gov/hjvid/94/899962). These dates come from the House’s record of each hearing. The bill history includes separate entries for reports and subsequent referral. [House bill status and hearing links](https://www.house.mn.gov/bills/unofficialstatus/HF3826/94/2026/0)

## Changes while paging

Each page includes a version of the matching events, date range, filters and known gaps in Senate minutes. Next and Previous send it back. A correction, addition, removal or lost page returns a conflict. Try again reads a fresh first page with the chosen filters. A failed retry must not bring back entries known to have changed. A simple outage can still show labelled previous results. Test both paths in the [session checks](../implementation/session-records.md).

## Refresh

The API combines the shipped 94th Legislature extracts with the latest saved committee records. The refresh reads official sites and saves source pages and parsed results in the source artifact store with a hash of the page contents. Successful responses for other committees still count when a source is unavailable. A failed committee read keeps its last verified copy and fails the job. A verified replacement supersedes corrected or withdrawn entries while preserving the earlier source. Every page must come from an official House, Senate or library host; senate.mn redirects to mnsenate.gov and both are accepted. A report generation timestamp alone does not justify a new copy.

Minutes gaps are printed and saved with the committee copy and in the run's statistics. A gap is pending, reviewed or unreviewed. Any unreviewed gap fails that committee, keeping its last verified copy, until the official record is checked and the gap is either resolved at the source or added to the reviewed list in the collector. Only the specific missing-file case is reviewed. A different problem on that date requires a fresh check. A reviewed gap is still reported on every run and its hearings are never filled in from an agenda or schedule. A gap never removes hearings that a verified copy already holds for that meeting; the run skips that committee, saves the others and reports a failure. Recent activity names the affected Senate committee and missing dates within a reader’s date range when viewing all committees or the affected committee, except in a House-only search. The reviewed 94th gap is:

- Subcommittee on the Federal Impact on Minnesotans and Economic Stability (3137), January 15, January 29 and February 20, 2026: the library lists the meetings with no minutes filed. Its other 6 meetings, all in 2025, heard presentations and no bills.

A minutes file whose text layer cannot be read may carry a reading checked against its printed pages, pinned to the file's SHA-256 fingerprint. The reading applies only while the library serves that identical file; any change makes the meeting an unreviewed gap again. The Subcommittee on Veterans (3136) minutes for March 19, 2025 have such a reading: prevailing motions on SF 488, 568, 1706, 1893, 1959 and 2550.

While a Legislature is current, the Senate committee schedule is also read. A meeting it lists that was not canceled and has no library entry is an unreviewed gap. The schedule serves only the current biennium, so this check stops when the Legislature ends.

The House committee roster lists only the current Legislature's committees, whatever session is requested. When the published roster moves to a newer Legislature, the 94th check uses its [25 original committee IDs and names](../../alethical/api/data/house_committees_94.json), copied from the [House roster](https://www.house.mn.gov/comm/commemlist.asp?ls_year=94) on December 17, 2026. Every recording still needs the matching committee, session and date. A blank roster still fails.

Check each source before an initial run against a new Legislature:

```sh
uv run python -m alethical.pipeline.legislative_hearing_archive house 95 --dry-run
uv run python -m alethical.pipeline.legislative_hearing_archive senate 95 --dry-run
```

The [hearing job](../../.github/workflows/legislative-hearings.yml) runs every 2 hours from January 12, 2027 through December 31, 2028, Minnesota time. Review the next sitting and both source formats before changing that window. Manual verification reads the 94th archives without writing. Scheduled collection uses the same collectors with `--record --target production` in place of `--dry-run`. The read uses the next database snapshot after the collector commits. No separate release or file change is needed for newly collected hearing records. If coverage drops, check the named committees in the collector output against their official records. Quantities count only hearing records matched to a bill already held by Alethical.
