# Recent legislative activity

The signed-in Alethical.AI service returns Minnesota bill introductions, committee movement and documented hearings. Today and Yesterday follow Central time. Custom ranges include both dates. Dates are shown newest first, with a stable order for events sharing a date. The chamber filter uses the chamber that took the action. The topic filter uses the same current summary labels as bill search. A new bill without a topic still appears under All topics. Keep this limitation visible whenever a topic is selected. The committee filter uses committee links backed by source IDs.

Bill histories supply formal introductions, referrals and committee reports. View source opens the readable Revisor history for the same Legislature, year, session, file type and number. The original XML address stays with the source record. An introduction with a referral appears as one event with the source wording. An action without a source date or a source link cannot appear. Filing before session, a first reading in the other chamber and a committee report do not establish a bill introduction. A committee report keeps the date the bill history gives it.

## Hearing sources

- [Minnesota House Television Archives](https://www.house.mn.gov/htv/archivesCOMM.asp?comm=94020&ls_year=94) lists completed House recordings. A named, timestamped bill chapter identifies a recorded hearing. The recording timestamp tells readers where to start listening.
- [Minnesota Senate Committee Bill Index](https://www.senate.mn/committees/cmte_bill_index.php?ls=94&cmte_id=1019) reports a hearing date and committee action. A hearing date must be paired with a recorded action or an explicit statement that the bill was heard. The date received column is the date a committee received the bill.
- Hearing coverage is partial. An empty search means no matching records were found in the sources Alethical holds. An agenda entry or scheduled meeting alone never supports a hearing event. The source and reported hearing date must match the requested Legislature, and future dates are excluded. A report appearing later in the bill history remains its own event.

HF 3826 is a comparison case. Public Safety Finance and Policy heard it March 11, State Government Finance and Policy heard it March 17 and 2 committees heard it on March 25, 2026. See [Judiciary Finance and Civil Law at 12:39](https://www.house.mn.gov/hjvid/94/899955) and [Public Safety Finance and Policy at 32:47](https://www.house.mn.gov/hjvid/94/899962). These dates come from the House’s record of each hearing. The bill history includes separate entries for reports and subsequent referral. [House bill status and hearing links](https://www.house.mn.gov/bills/unofficialstatus/HF3826/94/2026/0)

## Refresh

The API combines the shipped 94th Legislature extracts with the latest saved committee records. The refresh reads official sites and saves source pages and parsed results in the source artifact store with a hash of the page contents. Successful responses for other committees still count when a source is unavailable. A failed committee read keeps its last verified copy and fails the job. A verified replacement supersedes corrected or withdrawn entries while preserving the earlier source. The 94th Senate subcommittees 3136 and 3137 return no published index. The historical check names that gap and excludes those responses from verified totals. No exception applies to the 95th. A report generation timestamp alone does not justify a new copy.

Check each source before an initial run against a new Legislature:

```sh
uv run python -m alethical.pipeline.legislative_hearing_archive house 95 --dry-run
uv run python -m alethical.pipeline.legislative_hearing_archive senate 95 --dry-run
```

The [hearing job](../../.github/workflows/legislative-hearings.yml) runs every 2 hours from January 12, 2027 through December 31, 2028, Minnesota time. Review the next sitting and both source formats before changing that window. Manual verification reads the 94th archives without writing. Scheduled collection uses the same collectors with `--record --target production` in place of `--dry-run`. The read uses the next database snapshot after the collector commits. No separate release or file change is needed for newly collected hearing records. If coverage drops, check the named committees in the collector output against their official records. Quantities count only hearing records matched to a bill already held by Alethical.
