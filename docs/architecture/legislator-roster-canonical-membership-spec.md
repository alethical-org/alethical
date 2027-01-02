# Canonical legislator membership from the official roster PDF

**Status:** implemented (July 2026). Owning session: `legislator-roster-pdf-reconcile`.

**Net:** The Minnesota Legislature's official printable roster PDF is the regular authority for **who is currently in office**. The Legislative Reference Library supplies that list at the start of a new term while the PDF still shows the previous term. A reconciliation step switches off (`is_current = False`) any member the roster no longer lists, so a legislator who leaves mid-biennium (resignation, death, expulsion) doesn't linger in the "Search legislators" directory beside their successor. The web scrape still supplies each member's details (photo, email, committees, and the profile URL our answer citations require); the PDF is canonical only for *membership*.

## Why reconciliation is needed

`MinnesotaIngestionPipeline.ingest_roster()` (`alethical/pipeline/minnesota.py`) scrapes the HTML roster at `leg.mn.gov/leg/legislators` and upserts each member with `is_current = True`, but it only ever *adds or updates* members present in the source — there is no deactivation step. So when a member leaves mid-biennium, nothing flips their service period off, and they remain in the directory even after their successor is ingested into the same seat. The roster PDF closes that gap: it is the definitive list of who currently holds each seat, so reconciling the directory against it deactivates anyone no longer serving.

## Canonical source

The official **All Members Roster** PDF: `https://www.house.mn.gov/hinfo/leginfo/memroster.pdf`. It is linked as the canonical printable roster from both `senate.mn/members` ("2025-2026 All Members Roster") and `house.mn.gov/members/` ("printable roster of current legislators"). It contains **both chambers**:

- **House** (page 1): rows of `District Last, First (Party)` where district carries an A/B suffix (`45B`, `9A`); party is `(DFL)` or `(R)`; vacant seats read `Vacant` (no party).
- **Senate** (page 2): rows of `District Last, First (Party)` where district is a bare number (`35`, `6`).
- A district cross-reference grid (ignored by the parser).

The PDF is dated ("List as of M/D/YY"). Its URL is stable across biennia — it always points at the current two-year roster.

**What the PDF provides:** chamber, district, name (Last, First + middle/suffix), party.
**What it does *not* provide:** profile URLs, emails, photos, committees. Those remain sourced from the official `leg.mn.gov` member pages via the existing HTML scrape. The PDF is therefore canonical for **membership** (who is currently serving); the web scrape remains canonical for **member detail**.

## Design

### Module: `alethical/pipeline/roster_pdf.py`

Pure, testable functions plus one fetch:

- `fetch_roster_pdf_text(http=None, url=DEFAULT) -> str` — download the PDF and run `pdftotext -layout` (same subprocess pattern already used in `alethical/pipeline/votes.py:212`).
- `parse_roster_pdf(text) -> list[RosterMember]` — parse the extracted text into records. `RosterMember` is a dataclass: `chamber` (`"house"`/`"senate"`), `district_code` (normalized to match `District.code`: House `\d\dA|B` e.g. `09A`; Senate `\d\d` e.g. `06`), `last_name`, `first_name`, `party` (`"DFL"`/`"R"`).
  - House section = text between the House and Senate headers; Senate section = between the Senate header and the cross-reference grid header.
  - House regex captures `district(\d+[AB]) name (Party)`; Senate regex captures `district(\d+) name (Party)` requiring a comma in the name (each entry is `Last, First`) to reject room/phone numbers.
  - `Vacant` seats have no `(Party)` and are simply absent from the result (→ any DB member in that seat reconciles off).

### Reconciliation: `MinnesotaIngestionPipeline.reconcile_current_members(...)`

```
reconcile_current_members(session_slug=CURRENT_SESSION_SLUG, *, roster_members=None,
                          dry_run=False) -> ReconcileReport
```

1. If `roster_members` is not supplied, fetch + parse the PDF.
2. Build the canonical map: `(chamber, district_code) -> RosterMember`.
3. Load every `LegislatorServicePeriod` with `is_current = True` in the session whose district is a real district (`District.code NOT LIKE '%-unknown'`), joined to its `Legislator` and `District`.
4. For each such row, decide **keep** or **deactivate**:
   - No PDF entry for `(chamber, district)` → **deactivate** (seat vacant or gone).
   - PDF entry exists and its last-name tokens are a contiguous suffix of the DB member's normalized name tokens → **keep**.
   - Otherwise (seat now held by someone else) → **deactivate**.
5. Deactivations set `is_current = False` (never delete — identity rows, service history, and bill authorship are preserved per `docs/architecture/db-schema-system-design.md` identity/time-varying split).
6. Emit a `ReconcileReport`: `kept`, `deactivated` (with names/seats), `missing` (PDF seats with no kept DB match — signals the HTML scrape needs to run to add a new member), `pdf_total`.
7. `dry_run=True` computes and returns the report **without** writing (used to preview a production run).

**Name matching** (`_normalize_name_tokens`): NFKD-decompose and drop combining marks (diacritics), lowercase, remove apostrophes (straight `'` and curly `’`) and hyphens (join), split on whitespace, drop `.`/`,`. Match when the PDF last-name tokens equal a contiguous trailing subsequence of the DB name tokens. This handles middle initials (`Roger J. Skraba`), suffixes, multi-word surnames (`Johnson Stewart`, `Vang Her`), hyphenated names (`Luger-Nikolai`, `Pérez-Vega`), and apostrophes (`O'Driscoll` vs `O’Driscoll`). Matching is scoped within a single `(chamber, district)`, so short surnames (`Lee`) cannot collide across seats.

The `missing` list is a **warning only** — reconciliation never creates or reactivates rows; adding a brand-new member remains the HTML scrape's job (it has the profile URL/enrichment the PDF lacks). Deactivation is idempotent and safe to re-run.

### Wiring

- `scripts/load_minnesota_data.py`: add `--reconcile-roster` (run reconciliation) and `--reconcile-only`/`--dry-run` flags. The normal roster path (`ingest_roster` without `--skip-legislators`) calls `reconcile_current_members` after `ingest_roster` so every roster refresh self-heals membership.
- `justfile`: `reconcile-roster` recipe (dry-run by default; `apply=true` to write), documented for both local and `ALETHICAL_DATABASE_TARGET=production`.

### Session scope & cadence

Reconciliation targets one session (default `CURRENT_SESSION_SLUG`), mirroring the session parameterization precedent (#219).

- **Every biennium (~every 2 years):** Minnesota sessions are two-year bienniums (`94-2025-regular` = 2025–2026; next is 2027–2028). When a new biennium begins, run the full roster ingest + reconcile against the new session slug. The PDF URL does not change.
- **Routine refreshes:** the sitewide refresh runner invokes the callable roster refresh in `alethical/pipeline/legislative_refresh.py`. It reads a complete roster PDF before making changes, refreshes profile details, reconciles membership, then refreshes committee assignments, service history and biographies. The reviewed current session code is explicit; a historical or unmapped session cannot receive the current roster.
- **Incomplete sources:** the roster parser requires every 134 House and 67 Senate seat exactly once, either occupied or explicitly vacant. A missing or duplicate seat rejects the copy before anyone is removed. Committee assignments are collected before saved memberships are cleared; a missing or unreadable assignment block keeps the saved set for source review. Biography refreshes retain saved city, election and term values when a page supplies no readable replacement.

### Service end dates: `alethical/pipeline/legislator_service_end.py`

Reconciliation proves a member no longer holds the seat; it never says when or why they left, so it supplies no date. The date comes from the Minnesota Legislative Reference Library legislator record (`https://www.lrl.mn.gov/legdb/fulldetail?id={id}`; the id is the one in the stored House, Senate or LRL profile address). Each "Sessions Served" block states `Term of Office: <start> to <end>`, flags an `(unfinished term)` and names a `Reason for unfinished term` (Death, Resigned, Elected to other office).

For every service period with `is_current = False` and no `end_date`, the importer writes `end_date` and `end_date_source_url` (the LRL record address) only when exactly 1 block matches the period's session number, chamber and district; that term does not continue in a later session's block (a Senate term's 2 blocks repeat the same Term of Office); the end is an exact `M/D/YYYY` date; the end is before today in Minnesota; and it falls inside the session's years or the following January. Anything else stays unknown. Dry run is the default (`uv run python -m alethical.pipeline.legislator_service_end`, add `--write` to commit) and prints each proposed date with its reason and address. The roster refresh runs it with writes after the biography stage, so a departure the roster reconciles off gets its stated end on the next refresh, or on a later one once the LRL record carries it.

The scheduled roster finding counts unreadable Library records and service periods
without a unique ending term or exact end date. An unreadable record fails the
check and its count appears in the health report. Unresolved dates stay unknown
and do not fail the run. A continuing Senate term can account for a period
without a unique ending term.

The Alethical.AI Legislators directory (`/finance/people`, `alethical/api/services/finance_people.py`) calls a legislator former only when their latest held period carries an end date before today, so these stored dates are what populate its Former filter.

## Out of scope

- The legacy `%-unknown`-district bill-author service periods that also carry `is_current = True` (House 134, Senate 66 in prod). They are filtered out of the directory already (`District.code NOT LIKE '%-unknown'`) and carry sponsorship history; reconciliation ignores them.
- Auto-creating/reactivating members from the PDF (no enrichment data). Surfaced as a `missing` warning instead.
- Party/name *value* corrections on kept members — those continue to come from the HTML scrape.

## Verification

- Unit: `parse_roster_pdf` against a checked-in text fixture (a representative slice of `pdftotext -layout` output incl. a vacant seat, hyphenated/multi-word/diacritic names) asserts 200 members and exact fields.
- Unit/integration: `reconcile_current_members` against a seeded session with a contested seat (successor + predecessor both current), a vacated seat, and a matched seat → asserts the predecessor and vacated member deactivate, the successor and matched member stay, and `dry_run` writes nothing.
- Production: read-only dry-run prints the exact six deactivations; apply; re-query confirms 133 House + 67 Senate = 200 current, and Eichorn `is_current = False`.

### Reviewed next-biennium rollover

The roster job follows the newest reviewed regular legislature whose members have taken office in Minnesota time (`legislature_term_start`), not the newest session that has convened. A new legislature becomes current on its take-office day, before any of its bills are filed, and only once an official member list for it is accepted; a date alone never switches it, and the job fails rather than promote on an unreadable list.

- **Roster PDF names the new legislature:** the importer stages every House and Senate member page and reconciles every occupied PDF seat in 1 transaction. If the member pages do not yet cover every PDF seat, rollback keeps the saved roster. The Library can supply the membership only if it names the same people in every seat the PDF shows occupied and leaves every PDF vacancy empty.
- **Roster PDF still names the previous legislature:** the [Legislative Reference Library](https://www.lrl.mn.gov/legdb/) member list for the new legislature is the membership source (`alethical/pipeline/roster_lrl.py`). It is accepted only when its stated record count equals the rows read, the session it names is the one asked for, every row is 1 real seat with no seat listed twice, each member's own record has a block for that seat whose Term of Office starts on the take-office day, and all 201 seats are listed. Without a current PDF, a missing Library listing fails the run and names the missing seats. The saved roster stays in place.
- **Roster PDF names a legislature that has not taken office:** the saved roster stays unchanged and the job reports that it is waiting, without failing.

On promotion the old current service and committee flags become false, the new session becomes the sole current session, and all historical rows remain; a re-elected member keeps 1 legislator record with a period in each legislature. An early bill's author is linked to the member's roster record when that member is added. A Library-listed member already on file keeps their name, record key and the member page they already have in the same chamber; a new member's record is created from the Library (preferred first name and surname, party, residence, photo) with the Library record as their profile link, until the House or Senate roster lists them. Contacts are never copied from an earlier legislature. While membership comes from the Library, the committee and service-history steps wait for the member pages; the biography and end-date steps still run. Each follow-on step runs on its own: a failing step is reported by name in the run, fails the job, and does not stop the steps after it.

### Take-office date and the sources that carry a new legislature

Members elected in November take office on the first Monday of the following January, a week before the session convenes. `legislature_term_start` in `alethical/pipeline/sessions.py` computes that day from the session definition; its test pins both bienniums the library records state.

| Fact | 2025-2026 (94th) | 2027-2028 (95th) | Official source |
|---|---|---|---|
| Terms begin | Mon 1/6/2025 | Mon 1/4/2027 | [Minnesota Constitution art. VII sec. 7](https://www.revisor.mn.gov/constitution/#article_7) (official year begins, and every term ends, on the first Monday in January) |
| Session convenes, members sworn | Tue 1/14/2025 | Tue 1/12/2027 | [Minn. Stat. 3.011](https://www.revisor.mn.gov/statutes/cite/3.011) (first Tuesday after the second Monday in January, odd years) and [3.05](https://www.revisor.mn.gov/statutes/cite/3.05) (members sworn at noon that day) |
| Library Term of Office | 1/6/2025 to 1/3/2027 | 1/4/2027 to 12/31/2028 (House), 1/4/2027 to 1/5/2031 (Senate); oath 1/12/2027 | [Legislative Reference Library legislator records](https://www.lrl.mn.gov/legdb/fulldetail?id=15659) |

The 4 membership sources switch to a new legislature at different times. Observed on 15 December 2026, with the 2025 change read from Internet Archive captures:

| Source | Carries | Switch to the new legislature |
|---|---|---|
| [Legislative Reference Library](https://www.lrl.mn.gov/legdb/) records (`fulldetail?id=N`) | Name, chamber, district, party, residence, Term of Office | Before the term: on 15 December 2026 its [session search](https://www.lrl.mn.gov/legdb/results?search=session&q=&gender=&sess=95&body=Both) listed all 201 seats of the 95th (134 House, 67 Senate), each with a record whose Term of Office starts 1/4/2027 |
| [All Members Roster PDF](https://www.house.mn.gov/hinfo/leginfo/memroster.pdf) | Who holds each seat | Around the term start: still "2025-2026" on 15 December 2026 (last modified 10 July 2026); the 2025 change landed between captures of 18 November 2024 and 15 January 2025 |
| [House member list](https://www.house.mn.gov/members/list) and profiles | Profile link, email, photo, office, committees | Days after the term starts: the 2025 list changed between captures of 6 and 9 January 2025 (the term began 6 January) |
| [Senate member list](https://www.mnsenate.gov/members?id=alphabetical) and [leg.mn.gov list](https://www.leg.mn.gov/leg/legislators) | Same detail for the Senate, and the combined list the roster refresh reads | Not observed closely enough to date; still the 94th on 15 December 2026 |

The roster job runs every 4 hours. The first successful check on or after the term starts
in Minnesota can switch the legislature. It verifies the start date in each member’s
Library record. A PDF marked Members-elect can confirm who won an election. It cannot
establish current service alone or overwrite a roster already promoted. The manual
importer rejects an election list or a PDF for a different term. The seated roster
and chamber pages supply profile details when published.

Human-reviewed campaign-account links and their reviewed office/year bounds are not copied, widened, or otherwise changed during rollover. New members still require their own campaign-link review. Missing member profile links block whole-list committee replacement, and unreadable biography responses preserve held biographies.

Profile refreshes accept nonempty official contact, party, address and photo corrections. A field missing from a partial profile does not erase its held value; clearing requires a recognized source absence signal.

### Incoming and past legislators

Both legislator directories keep Current Legislators as the default. Incoming
Legislators lists the 95th separately and identifies January 4, 2027 as the
scheduled term start. On January 1, 2027, the Library and the Members-elect PDF
matched 133 House and 67 Senate members on the preview. Each has an official photo.
The [House notice for 51A](https://www.house.mn.gov/members/Profile/News/15518/41772)
announces a January 3 resignation and a special election. The election list still
names Michael Howard. His Library entry has conflicting end dates. Only his election
entry for House 51A in the 95th is held out. The other 200 seats must pass the
usual checks. Neither a vacancy nor a successor is inferred. After the switch, both
directories say when no member is confirmed for 51A until a seated member is on file.

Alethical.com uses the same photo cards for Current, Incoming and Past. A returning
member with a unique official ID match links to the existing profile. A new member
links to their own page at the address their current profile will use, built from the
same dated preview. A member the records cannot match to exactly 1 person links to
the Library. Past members use the
photo and party from the last dated service period. An unavailable image uses the
same fallback as Current. Both lists carry the same authored and co-authored bill
count as Current, or none when no profile is held. The server filters Past by
chamber and party before paging and returns the count for each chamber with the
same rows. It reads a stored "Independent Republican", the name Minnesota
Republicans used until 1995, as Republican. Alethical.AI keeps its research layout. Both sites read
the same dated preview without contacting the Library on a page visit.

A member may use different names across terms. [Verified search names](../../alethical/api/data/legislator_search_names.json)
pairs the 94th profile name with the 95th Library name or the House departure
notice by public member ID. At each handover, compare every linked profile in
both directions. Keep both names searchable after the preview closes only when
the ID uniquely identifies the profile. An alternate name never changes a
displayed name, district, service period or seat status.

The existing roster refresh still verifies current membership before promoting
the session. The alternate Incoming view closes only when the database marks
the 95th or a later regular legislature current. Publishing the preview creates
no legislators, changes no service periods and needs no production data update.
From the scheduled term start until promotion, both websites say the current
roster is pending verification. Expired roster flags cannot establish either
current service or a departure during this gap. Past Legislators uses held
service end dates and existing profile IDs, leaving unknown term endings out
of the Past list. The public site's Past pages use the version of the first
page read for that search. When the server confirms the records changed, the
site hides the outdated rows until a new read succeeds. Readers can reload from
page 1 with the same search. An ordinary connection failure keeps earlier
results visible with a notice. The research site's legislator directory rechecks on reconnect and
when the reader returns to the tab after 5 minutes, including the check that
tells it whether Incoming or Current should show the latest roster.
