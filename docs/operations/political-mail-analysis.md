# Political mail analysis

Implementation owner: [Political mail text and evidence results](https://github.com/alethical-org/alethical/issues/2924), building on [private upload](political-mail-upload.md).

## Approved scope

Read both private photos, preserve the printed payer separately from any matched official identity, count saved submissions for each matching creative version without claiming unique people or physical pieces, and show source-supported records and connections. The 15 supplied mailer pairs allow extraction work to proceed. Recipient details and originals stay private. Existing upload wording and behavior remain unchanged.

## Approved results build

Section 09 of `Mail upload.dc.html` in [Alethical UX](https://claude.ai/design/p/e592f874-1b47-4dda-a8d9-2e9f086f2bac?file=Mail+upload.dc.html)
is the approved results drawing. Section 08 remains its live baseline. Implementation
includes the live results presentation and exact-file reuse. The current authorized build
updates section 09 with records first, readable captured text and progressive results.
Deployment follows drawing review, focused tests, independent review and live checks.

The results identify the source photo with “From the front” or “From the back”,
place Printed payer after all public, possible and related records, directly before
Text from your mail, and omit the visible matching-mailer count. Payer display may
correct clear sentence-boundary punctuation while preserving substantive words and
meaning. A terminal comma and a comma after a website before an unambiguous new
sentence may become periods. Internal commas, names, amounts and uncertain wording
stay unchanged. Record this as presentation normalization, not a character-perfect
transcription; raw extraction stays private and unchanged. Missing words are never invented.
Internal creative grouping and counts remain available. A related record is never
promoted to a confirmed payer merely because its website matches.

For Our America Minnesota Political Fund, the approved summary appears only when
its attached records support every stated contributor, vendor, purpose and candidate:
“Records show contributions from Our America and payments to Bilander Media for
digital ads and texts supporting Lisa Demuth. They don’t identify who produced this
mailer.” Another registration never receives this example's claim. A printed and
source-checked website is a visible new-tab link, not the phrase “Same website”.

“Contributions received” explains money or donated goods and services given to the
fund (or committee). Its expandable “What counts as a contribution?” explains an
organization's allocation to its own political fund, supported by
[Minnesota Statutes 10A.01, subdivision 11](https://www.revisor.mn.gov/statutes/cite/10A.01#stat.10A.01.11).
This general definition does not establish an internal transfer in any particular row.
Common contributor, vendor and candidate context appears once above the rows only
when it applies to every displayed row. Full row dates carry the year; empty or
otherwise ambiguous groups retain their period. Distinct money directions stay
separate and their totals are never added together.

Known state CSV links state the download format, all-filer scope and potential wait.
Unknown source formats remain source links without an invented download promise.
Shared retrieval dates appear once; differing dates remain beside their groups.
“Text from your mail” retains meaningful words, numbers and qualifications. The
reading view omits extraction noise and unreadable fragments, while keeping meaningful
slogans, names, numbers, negations and qualifications. A grammatical sentence is not
required for a heading or slogan. Confidence and image evidence guide cleanup; a
dictionary alone cannot establish that a name is noise. Raw extraction stays private
and unchanged. One section notice, “Some text couldn’t be read”, covers omitted text;
no repeated unreadable markers appear within the reading. A completed side with no
readable text has no empty text disclosure. Original photos remain accessible and
actual reading failures retain a local retry. Causes are stated only when established.
Existing saved results receive safe presentation cleanup; improved reading uses the
new reader version rather than treating older extraction as equivalent.

Useful sides and supported records appear as they finish. Unfinished work stays distinct
from failed, unavailable and not-found states; no final payer absence is shown before
both sides finish. Later updates preserve expanded content, focus and reading position.
An authoritative new snapshot removes superseded evidence rather than combining a new
payer with old records. Side and record failures retain valid evidence with recovery
beside the affected content.

The public wording follows
[reader-focused design principles](../design/design-principles.md#1-what-alethical-should-feel-like).

## Progressive reader contract

Reader version `tesseract-english-v5` publishes cumulative `snapshot_version: 1`
responses. Their arrays are authoritative even when empty; clients must not combine
superseded payers with old records. `progress.active_sides` names actual running
reads, `completed_sides` names finished sides, and `reading_complete` and
`records_complete` describe worker completion, not completeness of source records.
Candidate/related `records.state: loading` remains a working state until its bounded
lookup finishes. Payer absence is not final before both sides finish.

Committed saves and retries wake the worker, and queued jobs drain without the idle
5-second gap. The fallback wake remains for other replicas. Image reading defaults
to 1 worker; `ALETHICAL_MAIL_READ_CONCURRENCY=2` may be enabled only after runtime
capacity is measured. One separate bounded record worker prevents public-record
lookups blocking completed image publication. Each database operation owns its session;
intermediate and final writes compare attempt and start time to reject stale workers.

Exact extraction reuse requires selected verified bytes, hash, MIME, dimensions and
current per-side reader version. It copies source extraction through allowlists, never
feedback, access tokens, assigned identities or assembled public records. Old-version
own-submission evidence can survive a failed reread but cannot become current-version
cache evidence. The client keeps its 2-second polling budget and preserves open text,
keyboard focus and visible reading position as earlier sections arrive.

Local reading retains word confidence and position. An almost-empty result without a
payer may get 1 grayscale/straightening pass, bounded to 8 seconds within the existing
90-second image budget. Its separate canvas is scaled directly from decoded source
pixels to at most 2400 pixels on either edge using bicubic resampling, before
straightening. Resizing the already reduced 4000-pixel canvas can split oversized
lettering into confident fragments. The ordinary fine-print path stays at 4000 pixels;
the recovery scale and source dimensions remain private extraction provenance.
It cannot discard an already-found payer. This improves the
reported dark, angled front but does not certify complete transcription. Remaining
uncertain text is omitted with the shared notice; missing words are never guessed.

## Follow-up roadmap

[Political mail account history](https://github.com/alethical-org/alethical/issues/2931)
is agreed for the roadmap: optional sign-in and private upload history, while guests
receive the same results without account history. Signing in cannot establish
ownership of an earlier anonymous upload by itself. Claiming a current guest upload
requires its existing private access. File or mailer matching never exposes another
person's comments, recipient details or photos.

Reading-speed work is now authorized with the results corrections: measure image
preparation, queue wait, each side’s reading, record lookup and delivery separately;
remove avoidable queue waits, publish progressive results and reuse only versioned,
verified exact-image extraction. Bounded side concurrency depends on measured runtime
capacity. Keep the existing 2-second poll within its shared request budget. Record
lookup caching is added only if measurement warrants it. No new vendor, paid run or
transfer of private photos is authorized.

Supplementary Front/Back detail photos and recognition of different photos of the
same mailer need separate design and implementation. Recaptures require substantive
two-side/version comparison, not matching payer text alone. Complementary images
can provide missing evidence; redundant images add no new evidence. Deleting a
stored image requires proving no retained submission or evidence reference needs
it and coordinating both stores. No live image deletion is authorized.

Exact-file reuse is part of the approved build, owned by
[private upload storage](political-mail-upload.md). Fresh submissions retain new
feedback and private access; retries retain their submission identifier.

## Initial backend activation

The initial corrected backend went live at `9d0f06115b8d34ebb125adaba21a015ba4195407` with migration `0091_mail_analysis`, and analysis is enabled. It includes a private analysis table, local Tesseract extraction, bounded rotated/cropped reads, a durable background queue and owned results/retry routes. Initial activation exposed a missing production OCR dependency: Railway uses Railpack, not the local Dockerfile. The dependency is now present in the live runtime, verified through the enabled worker’s bounded startup check; initial empty reads were recovered after that proof. The active Railpack configuration includes Tesseract English, and the enabled worker checks the executable and language data before claiming work. A missing reader leaves the queue unclaimed and uploads available. No request waits for OCR. No external OCR provider receives photos.

Machine-read words are not checked transcriptions. A detected disclosure retains its quote, photo side, bounding box and cutoff warning; absent words are never reconstructed from the registry. Exact official-name hits are candidates, not confirmed identity. A missing number is not zero. Automatic corroboration requires independent registration, domain or address evidence from an official source; unresolved cases remain uncertain.

## Acceptance progress

- Live OCR produced text for all 30 initial real sides. Targeted recovery increased payer excerpts from 9 to 12 of 15 mailers; several remain malformed or uncertain. Cropped, soft and missed words remain unknown
- 37 analysis tests pass, including useful text and records retained after failed retries; 22 upload tests passed with the prior analysis head
- Official-source corroboration and existing public receipt/payment records are implemented, with uncertain registration matches kept separate
- Reviewed creative groups and exact-original inheritance are implemented; near-image hints cannot establish a group
- Independent backend review passed the queue, access and matching checks; the final public-record retention correction passed its separate targeted review
- Responsive results Design and frontend are live. Independent live review verified upload, results, reset and the corrected official-source link; parent retains integration acceptance
- Backend, runtime repair and bounded disclosure corrections passed CI and independent review, then deployed. Hash-checked initial groups, targeted live recovery and guarded rollback dry run passed; live coverage is recorded below

The records-first layout and progressive results shipped in [PR 2940](https://github.com/alethical-org/alethical/pull/2940); original-camera-image reading recovery shipped in [PR 2941](https://github.com/alethical-org/alethical/pull/2941). The API release is `96e1f8cc24bf0344b3c053a7c029fa0cd6e1324c`, with reader `tesseract-english-v5`; the unchanged frontend remains at `77da14dac7e64dc087a668d4284acc276ebbcf71`. Section 09 is the current Design direction, with section 08 retained as an earlier comparison.

A controlled live original-JPEG pair completed fresh reading in 25.385 seconds after submission, with the first side available at 16.026 seconds. A repeat completed in 1.883 seconds, with eligible current-version extraction and identical output. The API does not expose a cache-hit flag. These measurements concern one 4032×3024 front/back pair, not a 50 MP phone benchmark or a guaranteed time. Separate feedback, private-access boundaries, unchanged original hashes and two unique image objects across four references passed; both controlled submissions were excluded from counts. Final browser acceptance and release evidence are tracked in [issue 2933](https://github.com/alethical-org/alethical/issues/2933).

## Creative counts

A creative/version group counts saved submissions, excluding explicitly tagged
synthetic records. Network retries reuse the submission identifier; separate
submissions remain separate counts. This is not a count of people, households,
physical pieces or delivered mail. Both sides and substantive content must agree;
a changed payer or substantive version stays separate. A missing group has an
unknown count, not zero. The private administrator assignment route retains its
comparison evidence and change history. The initial 15 pairs were visually reviewed
as distinct and assigned separate groups after all saved original hashes matched. Five known synthetic submissions are explicitly excluded. The application preserved the original upload rows; private before/after evidence and a guarded grouping rollback remain available.

The assignment route is `PUT /api/v1/admin/mail-upload/submissions/{id}/analysis/creative`.
Its optional `matching_submission_id` points to an existing compared group; otherwise
it assigns the submission's own stable group. `excluded_from_counts` explicitly marks
synthetic data. `evidence` records the two-side/payer/version comparison. This does
not establish an official payer match. Identical front/back originals can inherit an existing reviewed creative decision.
Near-image comparison is a private administrator hint only; new or ambiguous
recaptures remain unassigned. Reviewed-reference changes recheck derived matches,
including exclusions and contradictory groups. Reliable recapture classification
remains unfinished.

## Public record response

Each payer keeps its exact machine-read quote separate from `official_organization`,
`candidates` and `related_records`. A checked organization is not a checked funding
account. Each candidate/related registration may carry `records`: published snapshot,
year, fetched date and independent `received`, `paid`, `independent_spending` blocks.
Each block retains its existing public-reader state, official source URL, source row
identifiers, payment dates, exact decimal amounts, total rows and `has_more`; only the
latest 5 rows are embedded. An unavailable block never becomes zero. These rows
show that registration's activity, not who funded an individual mailer. Only existing
public campaign-money services are used; protected Alethical.AI research is not exposed.
At most 3 registrations are read per analysis, each database statement bounded to
10 seconds. Further alternatives say `not_loaded`.

Read-only production inspection found useful 2026 records for Restore Sanity (21
receipt rows, 71 outgoing rows, 71 independent-spending rows), Our America Minnesota
Political Fund (26 receipt rows, no reported outgoing block, 26 independent-spending
rows), and Heintzeman (Keri) for Senate (59 receipt rows, 8 outgoing rows, no reported
independent-spending block). Overlapping blocks must never be added together.
These findings do not confirm which candidate registration paid for a mailer.

## Processing bounds and recovery

The 30-original local evaluation took 173.6 seconds summed across photo reads
(3.2–8.9 seconds per photo). The production worker processes one saved submission
at a time per API process, outside upload requests; initial 15-pair processing is
host-dependent. The initial production batch took 607.5 seconds (10.1 minutes), with early
pairs taking 29–46 seconds including storage and record reads.
The worker waits 5 seconds after each job; the browser polls every 2 seconds.
Front and Back are read in sequence and results are written after both sides and
public-record queries finish. These waits and delivery stages are targets of the
next design review, not a measured speed improvement. Oldest saved submissions are claimed first. A
later OCR failure retains earlier usable text and crop evidence with a partial
reason. Transient record failures make the result retryable without rereading
successful photo sides. A failed record refresh retains available evidence only for the same printed payer, registration, scope, source and year, with `refresh_failed: true`; its original snapshot and fetched date remain unchanged. Historical scratch reads are not seeded into production:
they lack the final reader-version and provenance checks. Exact originals remain
unchanged. `tesseract-english-v3` adds one bounded sparse-column fallback for unresolved or
low-confidence disclosure crops. Vertical context preserves angled lines; aligned
continuations keep joint payer names together and omit neighboring postage columns.
It adds at most one subprocess per anchor, bounded to 10 seconds within the same
90-second image deadline and 3-anchor limit. Crop source bounds, deskew angle,
segmentation mode and newly measured confidence remain attached to the quote.
A partial hint alone never becomes a payer without a newly read paid-for-by line.
A separately read street-address, PO-box or website line ends the extracted name;
the full quote still retains that evidence. Number-bearing and joint payer names
remain intact.

## Release and initial review

The additive backend may merge and deploy after backend acceptance, independently
of the results interface. Deploy its migration and image with analysis disabled. Prepare a private JSON review manifest outside
Git containing each saved submission ID, exact `front_sha256` and `back_sha256`,
`excluded_from_counts`, and the two-side/version comparison `evidence`. The 5 retained
synthetic receipts identify excluded records; no reaction-based heuristic is used.
The 15 visually distinct real pairs each receive their own reviewed creative group.

Run `uv run python scripts/mail_analysis.py --target production --manifest /private/path/review.json`
for hash-checked dry run, then the same command with `--apply`. It validates every
saved/verified pair before writing only analysis grouping metadata in one transaction.
It never writes image rows, bytes, reaction or comments. Repeating a decision is
idempotent; correction history remains private. Keep the private manifest as evidence.
After backend checks, live migration verification and the hash-checked manifest pass,
analysis may activate while the results interface finishes. Enable
`ALETHICAL_MAIL_ANALYSIS_ENABLED=true`; saved rows are queued automatically,
so no separate OCR backfill command is needed. Use existing administrator result
routes for the old sessions, whose private uploader tokens are not recoverable.
Verify the initial 20 saved analysis rows, their 5 exclusions and 15 real results and source/partial
states against the private originals. Disable the flag to stop new claims; retain
results and originals. No deletion or destructive migration is part of release.

## Initial live evidence

Migration 0091, private hash-checked grouping and enabled local OCR were verified
on the live service. All 15 initial real pairs produced text on both sides; none
is certified character-complete. Initial payer excerpts appeared for 9 of 15,
including several malformed readings that remain uncertain. Each of the 15
visually distinct creative groups counted 1 saved submission; 5 known synthetic
submissions were explicitly excluded. Original image and submission rows were
unchanged by grouping and recovery.

The corrected reader recovered exactly 3 front-side disclosures in production:
a joint payer retains both names without becoming a confirmed single organization;
the other 2 retain candidate identity and available public records. The successful
back sides, original upload-row digest and creative groups are unchanged. A private
backup was created exclusively with mode 0600 before the transaction; the guarded
rollback dry run validated all 3 completed rows without applying a rollback. Recovery
kept existing attempts and did not rerun the other photos.

Payer excerpts now appear for 12 of 15 initial mailers. One original disclosure is
clipped, one is soft/glared, and one visually readable payer is still not detected.
Three further payer readings remain malformed and uncertain. No missing words were
filled from registry records. A processing-ready state never certifies complete text.

At 2026-11-10 02:51:54 UTC, 22 submissions were saved: 15 real and 7 explicitly
excluded synthetic submissions. There were 14 unsaved drafts. Initial-pair coverage
is distinct from this timestamped aggregate; new submissions need a fresh count.
The 2 final controlled UI fixtures are excluded by exact original hashes, save
windows and test comments. Their private session results remain accessible only
through the existing ownership boundary. The corrected second fixture displayed the
matched organization and address; its official Minnesota Secretary of State source
opened in a new tab without private data in the address.

Delivery folders and private evidence are retained for follow-up. Remaining limits
include the unresolved readings above and reliable recapture classification; neither
is presented as solved by the shipped reader or reviewed initial creative groups.
