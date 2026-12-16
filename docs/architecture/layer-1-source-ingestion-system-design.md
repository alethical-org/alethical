# Layer 1 — Source Ingestion System Design

<!-- describes: alethical/pipeline/bill_action_committee_backfill.py, alethical/pipeline/committee_recovery_batch.py, scripts/recover_bill_action_committee_links.py, scripts/run_committee_link_recovery.py -->

Status: discussion draft

*Layer 1 of two ingestion layers: official Minnesota sources → canonical records. Layer 2, `docs/architecture/layer-2-rag-ingestion-system-design.md`, turns those canonical records into retrieval chunks for chat. This layer feeds that one.*

## Goal

Define a production-oriented ingestion pipeline for Alethical v1 that can reliably pull Minnesota legislative data from official sources, normalize it into a canonical domain model, retain provenance, and publish data that is usable by:

- the web client (and native iOS and Android clients when built — [#91](https://github.com/alethical-org/alethical/issues/91))
- search
- bill comparison
- RAG chat

This document focuses on ingestion and data publication, not the full application architecture.

## Executive Summary

The right v1 ingestion design is a staged pipeline with a clear split between:

1. source acquisition
2. raw artifact storage
3. normalization into canonical tables
4. validation and reconciliation
5. AI-ready derivations
6. publication to product APIs and retrieval indexes

The key design choice is to treat official Minnesota legislative systems as a set of complementary sources rather than expect a single perfect upstream API.

Recommended authoritative source split:

- Bills and bill actions: Revisor Bill Status API
- Bill text versions: Revisor bill version HTML and PDF
- Current legislator roster: joint Legislature directory
- Rich member detail: House and Senate member profile pages
- District lookup: LCC-GIS
- Roll call and floor verification: House and Senate journals and chamber vote pages

The rough prototype now validates this design across multiple live examples, not just a single bill.

## Design Principles

- Canonical records must be reproducible from raw source artifacts
- Every normalized record should retain source URLs and ingestion run IDs
- Parsing logic should be source-specific and isolated
- AI enrichment should run after canonical ingestion, not during scraping
- Human review and overrides should exist for source conflicts and parser failures
- The pipeline should be idempotent and backfillable
- Network access should include retries and light backoff for transient upstream failures
- Parser behavior should be regression-tested against a fixed fixture set of live-source examples

## Data Sources

## Bills

Primary:

- Revisor Bill Status API search endpoint
- Revisor bill XML endpoint discovered through search results
- Revisor bill version HTML pages
- Revisor bill version PDF pages

Examples:

- `https://www.revisor.mn.gov/bills/status_result.php?...&format=xml`
- `https://api.revisor.mn.gov/bills/v1/94/2025/0/HF/2136/`
- `https://www.revisor.mn.gov/bills/94/2025/0/HF/2136/versions/0/`

Extracted fields:

- bill identity
- session
- chamber
- revisor number
- companion bill
- description
- authors
- actions
- text versions
- official bill text

## Legislators

Reconciling the roster into current-member state has its own design:
`docs/architecture/legislator-roster-canonical-membership-spec.md`.

Primary:

- Joint Legislature current member directory
- House member profile pages
- Senate member profile pages

Examples:

- `https://www.leg.mn.gov/leg/legislators`
- `https://www.house.mn.gov/members/profile/15518`
- `http://www.senate.leg.state.mn.us/members/member_bio.php?leg_id=10002`

Extracted fields:

- current roster
- chamber
- district
- profile URLs
- photo URLs
- office block
- party
- contact information
- committee assignments
- authored bill report links

## Campaign Finance and Lobbying

Full design: `docs/architecture/campaign-finance-system-design.md`. Plain-language plan:
`docs/product-onboarding/campaign-finance-roadmap.md`. This section states only what a reader
of *this* document needs to know, which is where these sources behave differently from every
other source above.

Primary:

- `https://cfb.mn.gov/reports-and-data/self-help/data-downloads/campaign-finance/`
- `https://cfb.mn.gov/reports-and-data/self-help/data-downloads/lobbying/`

Both are free CSV downloads covering 2015 to present, needing no credentials. Resolve the
download link from the landing page on every run rather than storing it.

**The departure: these sources replace whole sets, they do not update rows.** Every other
source in this document is fetched per record and normalized into an upsert. Campaign finance
downloads a complete file, stores it as a dated snapshot, validates it, and publishes it by
replacing the previous set entirely. Related files release together as one set.

The reason is a property of the source, not a preference: **Minnesota publishes no
per-transaction identifier**, and two payments can be legitimately identical (same donor,
same date, same amount). No key derived from a row's contents can separate a genuine repeat
payment from a re-imported one, so a row-level merge cannot be made correct. The design doc
carries the measured evidence of what happens when one is attempted.

Consequences for this pipeline:

- Stage 2 (Raw Acquisition) stores the whole file, not a per-record artifact.
- Stage 4 (Canonical Normalization) has no upsert path for these sources.
- Stage 5 (Validation and Reconciliation) gates publication: a snapshot that fails is retained
  for diagnosis and never published.
- Nothing human may be stored on an imported row, since the set is rebuilt. Durable links
  (registration number, legislator id) live outside the imported set.

## District Lookup

Primary:

- LCC-GIS district tools and district finder services

Use:

- find-my-legislator flow
- district normalization
- district metadata

## Votes

Primary:

- Revisor bill action roll call references where present
- House journal and chamber vote systems
- Senate journal and chamber vote systems

Important note:

The Revisor XML is sufficient for bill status and some roll call summary references, but not consistently sufficient for full legislator-level vote reconstruction. Vote detail needs a dedicated chamber-specific adapter.

## Proposed Pipeline

### Stage 1. Source Discovery

Purpose:

- determine which records need to be fetched
- discover the canonical source URLs for each bill, member, or session artifact

Inputs:

- scheduled jobs
- manual backfill requests
- session configuration

Outputs:

- fetch queue entries with source type and URL

Examples:

- discover bill XML URI from Revisor search results
- discover latest bill version page from bill XML
- discover current roster member profile URLs from the joint roster page

### Stage 2. Raw Acquisition

Purpose:

- fetch upstream documents exactly as delivered

Artifact types:

- XML
- HTML
- PDF
- CSV if available
- images only when required for profile display

Raw storage requirements:

- immutable object storage path
- content hash
- source URL
- fetched_at
- HTTP status
- content type
- ingestion run ID

This stage should not perform business normalization. Its job is durable capture.

Robustness requirements:

- retry transient failures like `429`, `500`, `502`, `503`, and `504`
- record upstream response metadata for debugging
- avoid partial writes when a fetch fails midway
- support re-fetching a single artifact without re-running the full pipeline

### Stage 3. Source Parsing

Purpose:

- translate source-specific formats into structured parser outputs

Examples:

- Revisor bill XML parser
- Revisor bill HTML text parser
- joint directory roster parser
- House member page parser
- Senate member page parser
- House journal vote parser
- Senate journal vote parser

Output shape:

- parser output should still be source-shaped, but typed and structured
- parser output should not yet decide cross-source conflicts

Robustness requirements:

- keep separate adapters for Revisor, joint roster, House members, Senate members, and votes
- maintain fixture-driven regression checks for each adapter
- tolerate missing optional fields without failing the whole record
- fail loudly on broken critical structure like malformed bill XML

### Stage 4. Canonical Normalization

Purpose:

- map parsed outputs into the Alethical canonical model

Canonical entities created or updated here:

- legislative_session
- legislator
- district
- bill
- bill_version
- bill_document
- sponsorship
- bill_action
- vote_event
- vote_record
- committee
- legislator_committee_membership

Normalization rules:

- stable external IDs where possible
- preserve source-specific identifiers separately
- do not overwrite canonical records without recording source freshness and provenance
- maintain temporal history for changes like committee assignments and contact info

### Stage 5. Validation and Reconciliation

Purpose:

- detect source conflicts and parser anomalies before data becomes user-visible

Validation examples:

- legislator chamber and district must match known district formats
- bill authors in member pages should reconcile with legislator records
- bill companion numbers should match expected file type patterns
- 1 response may not lower a stored bill's action, author, text-version or section count;
  the same lower source facts must arrive twice before they are accepted
- an accepted lower section list reconciles only the current version; absent positions and their
  derived search rows are removed in the same transaction, while historical versions remain
  unchanged
- an action number orders actions only inside its own chamber because House and Senate counters
  each restart at 1
- each chamber tail carries its preceding real date when that tail has no date; this value is used
  only to compare chamber tails and is never saved as the missing action's date
- chamber tails are compared by that carried date, then by official XML chamber-block order when
  dates tie; an enactment or veto remains the current status instead of yielding to a routine label

Reconciliation examples:

- joint roster is authoritative for current membership existence
- chamber profile page is authoritative for richer member detail
- House profile parsing uses the parsed hostname `house.mn.gov` or `www.house.mn.gov`,
  not that text appearing in a query, login name or another website's hostname;
  biography backfill also keeps its explicit House chamber selection
- Revisor is authoritative for bill status and text version inventory
- vote detail adapters can augment, but not replace, canonical bill actions

Failure handling:

- hard-fail malformed source payloads
- soft-fail missing optional fields
- route ambiguous records to review tables
- keep a stored bill description when a later response leaves it blank
- reject only the affected bill after 2 differing thin responses, while the rest of its
  chunk continues; expose that post-retry rejection for the scheduled refresh to report

Recommended review signals:

- roster member count drops unexpectedly
- chamber counts diverge from 134 House and 67 Senate current-member expectations
- a bill loses all actions or all authors after a refresh
- bill text parsing returns zero sections for an official version page
- a member profile loses district, party, or contact details unexpectedly

### Stage 6. Derived Outputs

Purpose:

- produce product-optimized and AI-optimized derivatives from canonical data

Derived outputs:

- bill search documents
- denormalized bill detail views
- legislator profile aggregates
- change events for tracked bills
- extracted bill plain text
- chunked bill text for embeddings
- retrieval metadata for chat citations

The retrieval derivations — cleaned section documents, chunks, embeddings, and the retrieval index — are specified in their own doc, `docs/architecture/layer-2-rag-ingestion-system-design.md`. This pipeline produces the canonical bill text and versions that the RAG pipeline consumes; it does not itself define the chunking, cleaning, or index.

### Stage 7. Publication

Purpose:

- expose stable downstream contracts

Consumers:

- product APIs
- web client
- mobile clients (not built yet)
- notification jobs
- retrieval service

## Recommended Data Model Boundaries

## Raw Layer

Tables or collections:

- `source_fetch_job`
- `source_artifact`
- `source_parse_result`

Responsibility:

- exact capture and parser visibility

## Canonical Layer

Tables:

- `legislator`
- `legislator_identifier`
- `district`
- `committee`
- `legislator_committee_membership`
- `bill`
- `bill_version`
- `bill_document`
- `sponsorship`
- `bill_action`
- `vote_event`
- `vote_record`

Responsibility:

- trusted product data

## Derived Layer

Tables (as implemented in `alethical/db/models.py`):

- `bill_stats`, `legislator_stats`, `policy_area_count` — precomputed aggregates for fast product reads
- `ai_enrichment` — model-generated summaries and key points (see "AI Enrichment Status" below)
- `rag_section_document`, `rag_chunk`, `rag_chunk_embedding` — retrieval artifacts, **specified in `docs/architecture/layer-2-rag-ingestion-system-design.md`**, not here

Responsibility:

- fast product reads and retrieval

Search is Postgres FTS over the canonical tables plus these stats aggregates — there is no separate search-document table.

## Prototype Findings

The original source-ingestion prototype has been retired. Its validated parsing behavior was promoted into [`alethical/pipeline/minnesota.py`](../../alethical/pipeline/minnesota.py).

Generated sample outputs:

- [bill-hf2136.json](../../alethical/tests/fixtures/bill-hf2136.json)
- [legislator-roster.json](../../alethical/tests/fixtures/legislator-roster.json)
- [house-member-15518.json](../../alethical/tests/fixtures/house-member-15518.json)
- [senate-member-10002.json](../../alethical/tests/fixtures/senate-member-10002.json)
- [validation-report.json](../../alethical/tests/fixtures/validation-report.json)

### Prototype Result 1. Revisor Bill XML Is Strong Enough To Be The Canonical Bill Spine

Validated on `HF 2136`.

The prototype successfully extracted:

- bill identity and session
- revisor number
- companion bill
- description
- authors with legislator keys
- action history
- text version inventory

This is strong enough to anchor the canonical `bill`, `sponsorship`, `bill_action`, and `bill_version` tables.

### Prototype Result 2. Bill Text HTML Is Legible Enough For Structured Section Extraction

The prototype pulled the Revisor bill version HTML and extracted:

- page title
- bill title text
- section headings
- section text

This is sufficient for:

- bill detail rendering
- plain text indexing
- chunking for RAG

It is not yet a final legal-text parser, but it proves the source is usable.

### Prototype Result 3. The Joint Legislature Directory Works Well As The Current Roster Source

The prototype parsed the current roster page into:

- chamber
- display name
- district
- profile URL
- image URL

This is a good discovery source for current members.

### Prototype Result 4. House and Senate Profile Pages Are Parseable But Need Separate Adapters

The prototype extracted from member profile pages:

- name
- party
- district
- office block
- office phone
- email or mail-form reference
- legislative assistant summary
- committee assignments

The parsing works, but the HTML structure differs enough between House and Senate that they should remain separate adapters.

### Prototype Result 5. The Adapters Hold Across a Small Fixture Set

The validation harness was run against:

- 6 bills
- 6 member profiles
- the full current legislator roster page

Observed results from the generated report:

- 6 of 6 bill ingests succeeded
- 6 of 6 member profile ingests succeeded
- roster parsing succeeded with 134 House members and 67 senators
- examples covered both House and Senate bills
- examples covered a bill with a roll call reference and bills with multiple text versions

## Design Implications

### What the prototype findings de-risked

- official bill ingestion is feasible without brittle browser automation
- legislator discovery can begin from a stable official roster page
- member detail enrichment is feasible with chamber-specific parsers
- bill text is parseable enough for indexing and retrieval

### What remains higher risk

- full legislator-level vote extraction
- district finder integration details
- committee historical change tracking
- text parsing for all version variants and engrossments
- resilient handling of HTML template changes across sessions

## Recommended Build Order

1. Revisor bill discovery and XML ingestion
2. Revisor bill text version ingestion
3. Joint roster ingestion
4. House profile enrichment
5. Senate profile enrichment
6. Canonical normalization and validation layer
7. Search and bill detail publication
8. Bill text chunking and retrieval index
9. Vote-detail adapters
10. District lookup adapter

## Out of Scope for Ingestion

- federal ingestion
- campaign website scraping
- social media data
- unsupported corruption, motive, or causal-influence findings
- non-official web crawling

Official campaign-finance filings and lobbying disclosures are allowed by
`docs/product-onboarding/product-scope.md` § "Not built yet — ingestion." They do not
belong in this bill-and-legislator loader, so they enter through a separate set of
reviewed public-record source adapters that preserve the filing behind every record and
relationship ([#1269](https://github.com/alethical-org/alethical/issues/1269)). Those
adapters are designed in `docs/architecture/campaign-finance-system-design.md`; the section
below states the one way they depart from the pipeline described here.

## Open Questions

- Do we want to ingest only the current biennium initially, or include prior sessions for legislator credibility?
- Should vote detail be a required launch dependency, or can v1 ship with bill status plus roll call totals only?
- Do we want district lookup in the ingestion stack, or as a separate online lookup service?
- Do we need PDF OCR fallback in v1, or can we rely on HTML and machine-readable text for current Minnesota bills?

## Recommendation

Proceed with a source-adapter architecture around:

- Revisor
- joint Legislature roster
- House member pages
- Senate member pages
- chamber vote and journal sources

The prototype findings showed that the design was sound enough to move into a formal schema and implementation plan.
# Live Minnesota Loader

The v0 canonical loader now has a runnable live-data entrypoint:

```bash
uv run python scripts/load_minnesota_data.py
```

That command fetches the current Minnesota legislator roster, member profile pages, and a default smoke set of 94th Legislature bills from authoritative Minnesota Legislature/Revisor sources, then upserts the canonical tables used by the public API. It is safe to rerun: bills, versions, actions, sponsors, legislators, service periods, committees, stats, ingestion runs, and source artifacts are updated without duplicating canonical records.

Useful variants:

```bash
# Fast smoke run: two legislators plus one bill.
uv run python scripts/load_minnesota_data.py --legislator-limit 2 --bill HF2136

# Bills only.
uv run python scripts/load_minnesota_data.py --skip-legislators --bill SF1832 --bill SF2483

# Roster identity/service rows only, without fetching every profile page.
uv run python scripts/load_minnesota_data.py --roster-only --skip-bills
```

Run after migrations/bootstrap in a fresh environment:

```bash
uv run python -m alembic -c alembic.ini upgrade head
uv run python scripts/load_minnesota_data.py --legislator-limit 10 --bill HF2136 --bill SF1832
```

The implementation lives in `alethical/pipeline/minnesota.py`; `scripts/load_sample_data.py` remains a deterministic local fixture loader for tests and offline demos.

The full-session bill discovery path is exposed through Oban as `full-bill-sync`. By default it discovers all Revisor House/Senate bills for the session and enqueues no downstream work directly; it ingests only missing bills unless `--refresh-existing` is passed.

Each accepted chunk reports `bill_keys` for every canonical write,
`text_changed_bill_keys` when reader-facing section text changed, and
`summary_changed_bill_keys` when the saved AI context changed. The last list also
catches a change to added/deleted roles or APPENDIX reference text when the visible
section words stayed the same. A rejected thin refresh appears in none of these
lists. When inline RAG is enabled, the worker flushes the accepted canonical rows,
rebuilds only stale search rows through the same database session, and commits both
layers once. The worker refuses a separate RAG database because 2 connections cannot
make that publication atomic ([#1320](https://github.com/alethical-org/alethical/issues/1320)).

A twice-confirmed lower section list removes only the missing positions from the accepted current
version ([#1423](https://github.com/alethical-org/alethical/issues/1423)). Its derived rows have no
database cascade, so ingestion deletes embeddings, chunks and section documents before the
canonical section rows. Historical versions are outside the delete predicate, and a rejected or
uncertain lower response never reaches this reconciliation.

That same accepted summary-context change retires any current `bill_summary` before
the transaction commits. It also records exactly 1 durable replacement request for
the bill, current version, exact official-text fingerprint, prompt-context version,
and prepared prompt fingerprint. The request waits until complete saved legal roles
and current search rows are ready. After the commit, an event-driven `ai_summary`
job can claim it. No paid timer polls for work.

The database clears `Bill.has_current_summary`, so product reads show the current
official record with no summary until a checked replacement lands. The bill stays listed,
with "Summary unavailable" ([#2761](https://github.com/alethical-org/alethical/issues/2761)). Metadata-only
changes and rejected thin responses do not retire a still-matching summary. The
provider step is disabled by default and all spending and failure settings default
to 0. Refresh and summary apply take the same bill-row lock, so a result that finishes
while a refresh is committing must wait and then check the committed text rather
than restoring an old summary ([#1321](https://github.com/alethical-org/alethical/issues/1321)).

```bash
# Queue a read-only ingestion preview.
just pipeline local --dry-run
# Drain it while the separate paid-summary switch is forced off.
ALETHICAL_AUTO_BILL_SUMMARY_ENABLED=false just pipeline-work local

# Write missing bills after reviewing the dry-run result.
just pipeline local --write --allow-writes
ALETHICAL_AUTO_BILL_SUMMARY_ENABLED=false just pipeline-work local
```

`just pipeline-work` runs every waiting job in its listed queues. Its `ai_summary`
step can call Anthropic and write a summary after that separate switch and every
spending and failure limit are open, so draining is not itself a read-only command.

The coordinator job records its child jobs in Oban metadata, then each stage runs as its own queued job. This keeps source sync, committee refresh, vote refresh, and AI batch preparation independently observable. AI enrichment remains split into prepare/submit/apply steps so token usage, provider batch IDs, output files, and eventual `ai_enrichment` writes can be tracked separately from canonical ingestion.

# One-Time Backfills Promoted From Source Checks

Two data sets were backfilled during schema validation and should be treated as normal ingestion stages going forward.

## Committee Memberships

Committee memberships come from the same member profile pages used by the live Minnesota roster loader:

- House member profile pages expose committee assignment links under "Committee Assignments."
- Senate member profile pages expose committee assignment links under "Committee Assignments."
- A legislator can validly have zero committee assignments; that should remain `committee_count = 0`, not a synthetic membership row.
- Member pages list each officer once, under the role (for example "Co-Chair Ethics").
  The roster import (`MinnesotaIngestionPipeline.upsert_committees`) runs before the
  committee rebuild and writes only a seat that has no row at all, so it never adds a
  plain row beside an officer's role row; the committee rebuild owns roles. Both stored
  `committee_count` writers count distinct committees. Readers list each member once
  per committee, with a role replacing a plain row, so a duplicate left by an
  interrupted rebuild still reads correctly (159 members in 45 committees on
  3 Nov 2026, cleared by that day's rebuild).

Bill-action referrals use the literal `COMMITTEE_ID` in Revisor XML to resolve
one held `committee.code` within the bill's own session and the action's chamber.
The code is kept from the official committee URL's `comm`/`cmte_id` value.
A matching name, another session or chamber, or duplicate held codes never creates
a link. Each future ingestion also clears a prior action link when its current
source ID is missing or unresolved; the printed committee name remains available.
This does not backfill older actions or fetch historical sources.

For a bounded read-only sample of older named actions without links, run:

```bash
uv run python scripts/report_bill_action_committee_links.py --target local --limit 20
```

`--target production` selects the production database explicitly. The command uses
a read-only transaction and a 10-second statement timeout, reads at most 100 actions,
and has no apply mode or network fetch. `--bill-key` narrows the sample. To check
retained source evidence, supply `--xml-dir` with files named `<content_hash>.xml`;
the exact digest, bill key, action number and chamber must agree before proposing
a committee ID. Source-artifact storage markers alone do not prove XML bytes were
retained: unavailable bodies are reported as such, never counted as verified links.
The JSON output is a sample, not a total backlog or a backfill authorization.

The reusable implementation lives in `alethical.pipeline.committee_memberships`; for focused debugging use:

```bash
uv run python -m alethical.pipeline.committee_memberships --cleanup-orphans
```

This should be folded into regular roster ingestion. The intended steady-state flow is:

1. ingest the joint roster
2. fetch each member profile
3. upsert `legislator`, `legislator_service_period`, `committee`, and `committee_membership`
4. refresh `legislator_stats.committee_count`

The current standalone script exists because we needed an idempotent repair/backfill against an already-populated Supabase database.

## Roll-Call Vote Motions

Bill actions from Revisor can include a roll-call total such as `34-33`, but Revisor is not enough by itself to reconstruct individual legislator votes. The current deterministic backfill uses chamber-specific official sources:

- House: House vote detail pages, parsed into affirmative and negative member lists
- Senate: Senate journal pages, resolved through the Senate journal page API and parsed from PDF text

The reusable implementation lives in `alethical.pipeline.votes`; for focused debugging use:

```bash
uv run python -m alethical.pipeline.votes
```

This should be folded into regular bill ingestion as a post-action stage:

1. ingest bills and `bill_action` rows from Revisor
2. find actions with deterministic roll-call totals
3. resolve the chamber-specific official vote source
4. create one `vote_event` for the action
5. create `vote_record` rows for each unambiguously matched legislator
6. refresh `bill_stats.vote_event_count` and `legislator_stats.vote_record_count`

Votes remain optional. A bill can have zero vote events if it never receives a recorded roll call, if the action was not a roll call, or if the official source cannot be matched deterministically.

Saved roll calls are reconciled, not blindly rewritten. An accepted bill-action change targets
the exact stored bill key, and a bounded rotating sweep catches a chamber correction made without
a matching Revisor action change. The reconciler first reads a complete official tally and member
list. A missing, duplicate, ambiguous, or unresolved member rejects that roll call and preserves
the saved event. When every official fact is unchanged, it writes nothing. When a fact changed,
the event and every member row change in one database transaction. The daily missing-vote top-up
remains separate and additive. This split is required by
[#1446](https://github.com/alethical-org/alethical/issues/1446): finding a newly posted roll call
and correcting an already saved roll call have different safety rules.

# AI Enrichment Status

The database and API are ready to serve AI enrichment. Enrichment is intentionally separate from canonical source ingestion: bill text, actions, votes, and committees are synced first; AI summaries are generated later from the canonical bill corpus.

What exists today:

- `ai_enrichment` table and `EnrichmentType` enum in `alethical/db/models.py`
- bill detail API support for `include=ai_summary` in `alethical/api/routers/public.py`
- frontend mapping for `ai_summary` in `apps/frontend/src/data/api.ts`
- RAG section/chunk construction in `alethical/pipeline/rag.py`
- OpenAI Batch API preparation, submission, status, and apply code in `alethical.pipeline.ai_enrichment`
- local Codex headless execution support in `alethical.pipeline.codex_enrichment` and the Oban `ai_codex` queue

The automatic full-summary handoff now records and queues an exact request after
canonical ingestion and search preparation. Its provider worker reuses the existing
Anthropic prompt, cache, answer checks, freshness check, lock, and apply path. Paid
execution remains disabled until its production spending limits are approved and
the default-off switch is deliberately enabled. There is no scheduled paid stage.

The enrichment stage reads saved canonical bill text and search rows, calls the
selected model or runner, writes `ai_enrichment` rows with `model_name`,
`content_json`, `source_version_hash`, and `is_current`, and leaves official
bill/action/vote data as the source of truth.

There are two supported enrichment backends:

1. OpenAI Batch API.
   Use this when the organization has enough batch token capacity and wants provider-managed asynchronous execution.

2. Codex headless local runner.
   Use this when the Batch API limit is constrained or when local control/parallelism is preferred. This uses local Oban for the work queue and local files for prompts/outputs. Production is only touched at the final `ai-apply` step.

Both backends use the same prompt/schema and the same final apply path.

## OpenAI Batch API Backend

The Batch API implementation lives in [`alethical.pipeline.ai_enrichment`](../../alethical/pipeline/ai_enrichment.py). It uses the Responses endpoint with structured JSON output and keeps the 24-hour asynchronous boundary explicit.

Prepare a batch JSONL file and manifest:

```bash
uv run python -m alethical.pipeline.oban --target production enqueue ai-prepare \
  --model gpt-4o-mini \
  --session 94-2025-regular \
  --output-dir .tmp/openai-batches-production \
  --only-missing-current-ai

uv run python -m alethical.pipeline.oban --target production drain ai_batch
```

Useful smaller run:

```bash
uv run python -m alethical.pipeline.oban --target production enqueue ai-prepare \
  --model gpt-4o-mini \
  --bill-key 94-2025-SF1832 \
  --output-dir .tmp/openai-batches-production \
  --force-enrichment
```

Submit the generated JSONL file:

```bash
uv run python -m alethical.pipeline.ai_enrichment submit .tmp/openai-batches/ai-enrichment-YYYYMMDDTHHMMSSZ.jsonl
```

Check status:

```bash
uv run python -m alethical.pipeline.ai_enrichment status batch_...
```

Apply completed output back into `ai_enrichment`:

```bash
uv run python -m alethical.pipeline.oban --target production enqueue ai-apply \
  --manifest-path .tmp/openai-batches/ai-enrichment-YYYYMMDDTHHMMSSZ.manifest.json \
  --batch-id batch_... \
  --write \
  --allow-writes

uv run python -m alethical.pipeline.oban --target production drain ai_apply
```

The script skips current enrichments when `model_name` and `source_version_hash` already match unless `--force` is passed. Before applying output, it verifies that the manifest still names the bill's current version and derives both supported source-hash forms directly from the current official section text. The 64-character form is used before retrieval rows exist; retrieval uses the same hash shortened to 16 characters. Accepting both means adding a search index cannot make unchanged output look old, while changed, missing or reordered official text still fails the check. Outdated output is counted and skipped, leaving the bill without a summary instead of letting a job prepared before a later refresh restore stale words. A matching output marks older current `bill_summary` rows for the bill non-current, then upserts the completed enrichment for the exact bill version and source hash ([#1321](https://github.com/alethical-org/alethical/issues/1321)).

## Codex Headless Backend

The Codex backend starts from the same prepared JSONL/manifest files but executes requests through the local Codex CLI. Use local Oban for this queue; do not use production Oban for local Codex execution.

Prepare the same request file first, usually against production so missing/current detection is based on production data:

```bash
uv run python -m alethical.pipeline.oban --target production enqueue ai-prepare \
  --model gpt-4o-mini \
  --session 94-2025-regular \
  --output-dir .tmp/openai-batches-production \
  --only-missing-current-ai

uv run python -m alethical.pipeline.oban --target production drain ai_batch
```

Then enqueue and run Codex locally:

```bash
uv run python -m alethical.pipeline.oban --target local enqueue codex-ai-enqueue \
  --manifest-path .tmp/openai-batches-production/ai-enrichment-YYYYMMDDTHHMMSSZ.manifest.json \
  --jsonl-path .tmp/openai-batches-production/ai-enrichment-YYYYMMDDTHHMMSSZ.jsonl \
  --run-dir .tmp/codex-ai-runs/production-missing-current-mini \
  --codex-model gpt-5.4-mini \
  --codex-model-name codex:gpt-5.4-mini

uv run python -m alethical.pipeline.oban --target local drain ai_batch
uv run python -m alethical.pipeline.oban --target local drain ai_codex --concurrency 18
```

Combine and validate local outputs:

```bash
uv run python -m alethical.pipeline.oban --target local enqueue codex-ai-combine \
  --run-dir .tmp/codex-ai-runs/production-missing-current-mini

uv run python -m alethical.pipeline.oban --target local drain ai_codex
```

Apply the combined output to production:

```bash
uv run python -m alethical.pipeline.oban --target production enqueue ai-apply \
  --manifest-path .tmp/codex-ai-runs/production-missing-current-mini/ai-enrichment-YYYYMMDDTHHMMSSZ.manifest.codex.manifest.json \
  --output-path .tmp/codex-ai-runs/production-missing-current-mini/combined.output.jsonl \
  --write \
  --allow-writes

uv run python -m alethical.pipeline.oban --target production drain ai_apply
```


### Guarded historical action committee-link recovery

`scripts/recover_bill_action_committee_links.py` prepares or repairs one explicitly
named bill at a time. It does not start ingestion, alter identity records, replace
source publications, or change any field except `bill_action.committee_id`.
Historical source bytes may be unavailable even when artifact metadata survives.
`capture` therefore fetches the single **held** official Revisor XML address,
on `www.revisor.mn.gov/bills/status_result.php` or the held
`api.revisor.mn.gov/bills/v1/<session>/<year>/<special>/<HF|SF>/<number>/` path,
without redirects, retaining the body, address, fetch time and SHA-256 in a new
private JSON file. A bounded fingerprint of the bill, action IDs and row versions,
and referenced artifact row versions is read before HTTP and must still match
after HTTP. It is retained with the body and rechecked at plan and apply. Any
intervening ingestion or action edit requires a fresh capture, even if an older
artifact hash is reused and its fetched_at timestamp stays unchanged. The CLI
uses READ COMMITTED so its post-fetch read sees newly committed changes.
More than one held address, an unheld bill, another host, an
oversized response, or XML naming another bill fails closed. No paid extraction
or model call is used.

The default `plan` mode uses a read-only database transaction. It reads at most
2,000 actions for the named bill (larger bills stop), checks bill, action chamber,
action number, exact action text/date/printed committee name, and resolves the
literal source committee code only within that bill's session and action chamber.
It reports missing/ambiguous codes, missing or changed source rows, existing links,
and conflicting values. Duplicate chamber blocks and repeated bill-identity/action scalar fields fail
before the general XML parser can discard them; nonempty unparseable dates never equal an unknown stored
date. Names never establish a link. Fresh XML may differ from
the old whole-bill artifact hash; each selected action must still agree exactly
on the stored fields above. The saved plan binds its exact new XML digest and
keeps every selected row's before values plus bill, artifact and committee versions.
No old action or source artifact is rewritten during this comparison.

Run each step with unique evidence filenames in a private folder, first on local
test data. Replace the example bill with the actual held bill under review:

```bash
uv run python scripts/recover_bill_action_committee_links.py --target local --mode capture --bill-key 94-2025-HF6666 --source /private/tmp/action-source.json
uv run python scripts/recover_bill_action_committee_links.py --target local --bill-key 94-2025-HF6666 --source /private/tmp/action-source.json --plan /private/tmp/action-plan.json
uv run python scripts/recover_bill_action_committee_links.py --target local --mode apply --bill-key 94-2025-HF6666 --source /private/tmp/action-source.json --plan /private/tmp/action-plan.json --receipt /private/tmp/action-applied.json
uv run python scripts/recover_bill_action_committee_links.py --target local --mode rollback --bill-key 94-2025-HF6666 --receipt /private/tmp/action-applied.json --rollback-receipt /private/tmp/action-undone.json
```

Production execution belongs to the release owner under the current task's data
holds. Preparation does not authorize a run. Before production apply, retain the
source and plan outside the working folder, inspect all conflict counts and proposed
links, and prove a local apply/rollback round trip. Start with one small bill and
read back every changed row before any wider batch. A failed check stops the
selected bill; do not infer names or silently select an ambiguous source.

Apply re-creates the whole plan while holding write-excluding locks on the relevant
tables, including committee inserts, so ingestion cannot change an identity between
checking and writing. These table locks affect concurrent ingestion across bills;
use a quiet window, not parallel apply workers. Lock acquisition times out after
3 seconds; each statement times out after 15 seconds. All action versions,
artifacts and committee matches are read in batches, and apply/rollback each use
one bounded update. A 20-second monotonic deadline covers the locked operation;
it is checked before and after each database statement, during row comparison,
and after syncing evidence immediately before returning to the CLI commit. A
statement already running when the deadline passes can consume its remaining
15-second statement allowance. An idle transaction is terminated by PostgreSQL
after 15 seconds, covering a process or evidence-write stall. These are abort
bounds, not a claim that network or filesystem failure finishes exactly on time.
The release owner must measure one small apply/rollback in a quiet window before
any wider batch. A changed row/version, source,
committee mapping or plan aborts the transaction. Raw SQL updates only committee_id,
including preservation of updated_at. The exclusively created receipt records all
before values and the resulting PostgreSQL row versions; its bytes and parent
folder are synced to disk before database commit. Evidence files are never overwritten.
A receipt is prepared evidence, not proof the commit succeeded: a crash or failed
commit can leave a receipt for no visible changes. Read back the database to resolve
that state before retrying with a new plan and new filenames.

Rollback changes only rows whose entire content and row version still equal what
apply wrote. Even a later writer assigning the same committee prevents undo; changed,
missing, or already restored rows are counted and retained. It never replaces a
later edit. The rollback receipt is also saved before commit. Receipts must stay
private and retained with the exact database and bill until verification finishes;
this is short-lived operational recovery, not a promise that PostgreSQL row-version
identifiers stay unique forever. Re-run the dry plan after any source or database
change, and keep the existing source/name-summary release holds intact.


#### Bounded backlog turns

`scripts/run_committee_link_recovery.py` wraps the same one-bill recovery helpers
for a frozen inventory. It is not registered with recurring dispatch and does not
loop until completion. The release owner first completes the measured one-bill
pilot and rollback above, then reviews a small canary before any wider run.
No new ingestion, paid processing, source publication or identity changes occur.

The inventory captures existing named actions whose committee ID is missing,
with bill IDs, keys and action IDs, database/target, implementation digest and an
inventory digest. It never grows during a pass. A proposed fill outside those
frozen action IDs is withheld for review. The inventory is limited to 20,000
bills; the existing 2,000-action and 2 MB source bounds still apply per bill.
Keep the evidence directory private and outside every working folder.

```bash
# Local examples only. Production execution belongs to the release owner.
uv run python scripts/run_committee_link_recovery.py --target local --evidence /private/tmp/committee-recovery --inventory
uv run python scripts/run_committee_link_recovery.py --target local --evidence /private/tmp/committee-recovery --max-bills 1
uv run python scripts/run_committee_link_recovery.py --target local --evidence /private/tmp/committee-recovery --apply --max-bills 1
```

Every command owns an exclusive local evidence-directory lock. Each turn claims
the existing legislative lane through `record_refresh`, using a dedicated
`committee-links-recovery` job. It never clears another lease, modifies a normal
collector schedule or starts the normal ingestion runner. Due held legislative
schedules take priority, including when the local command lacks the server's
family settings. The owner must separately establish whether legacy/manual
writers are active: a free lane does not establish that all other work is idle.

Requests use the existing shared Revisor budget, including its API/website key
and 429/503 cooldowns. Every explicit attempt reserves a slot. No hidden transport
retries or redirects are enabled. A source cooldown beyond the remaining request
budget defers the turn without sleeping through it. Coordination tables change
during capture/plan turns; product rows do not. Capture still verifies database
generation on both sides of the network request and retains the exact source.

Canary defaults are 10 bills and 120 seconds for one turn; callers may lower the limits
within 1–10 bills and 60–120 seconds, never raise them. A 45-second reserve is
required before apply, and both lease rows are checked and locked through its
commit with enough lease life remaining. The same global product-table locks and
per-statement abort bounds remain. An applied bill is committed and read back
before a 1-second unlocked gap. Apply receives the remaining part of a 5-second
cumulative lock budget. Each statement is capped to that remaining time, and a
remaining idle timeout releases locks if receipt sync stalls. A deadline check
after receipt sync aborts an overrun, and the server statement timeout is refreshed
at the driver commit boundary rather than inherited from an earlier query. The existing
one-bill command keeps its 20-second default when no narrower budget is supplied.
Continuation releases the lane and waits at least 1 minute before another turn.
The fixed one-minute gap is a canary setting, not an approved full-backlog rate.
Before another bill is captured, a turn yields if its remaining apply budget is
smaller than the largest completed apply in that turn. This is conservative
admission, not a claim that different bills have equal cost. If a partial apply
allowance still expires, it keeps a `budget_yield` outcome without spending a
source-failure attempt. A prepared receipt must first be reconciled, even then;
only a fully aborted partial-budget attempt gets that retry classification.
Already reconciled prior commits do not consume the new turn's lock budget.

Each attempt also saves `timings.json`: source-budget wait, network fetch,
lease check, capture, plan, apply through commit, and read-back, including stages
that failed. Capture includes source wait/fetch, so those numbers must not be
added twice. On a busy-source response, fetch includes response handling and the
separately timed shared cooldown write. Total stops before saving the timing file and excludes turn cleanup;
it is not whole-command duration. Missing stages were not reached. The saved apply
allowance and exhaustion flag distinguish partial-lock yield from overall turn
expiry. Timings do not approve a faster rate.

Inside a batch turn, its engine listener alone sets each statement's timeout,
using the smaller of the helper and turn deadlines. Standalone one-bill calls
still set their own timeout. The listener refreshes the commit timeout and the
helper retains the receipt idle bound. Shared request reservations and cooldown
writes narrow the listener to the existing source-request deadline too, so the
turn cannot enlarge those database waits. No duplicate timeout setter is sent for
the helper's statements; all source checks and locked re-planning remain.

When the driver supports it, the exact recovery engine sends each timeout setter
and its one query as a short psycopg pipeline pair, then drains the pair before
SQLAlchemy reads any result. It never queues another application query, receipt
write or commit in that pair. The receipt idle guard and separate commit-timeout
refresh stay in place. Unsupported drivers and multi-parameter execution keep the
serial timeout path; standalone helpers and other engines keep their own guards.
Even engines sharing a pool/dialect do not inherit another engine's recovery
scope. Protocol tests count local PostgreSQL synchronization boundaries, and error,
rollback, short-deadline and receipt/commit tests cover the boundary. This reduces
client/server waits without removing a checking query or changing any budget;
production throughput still requires a measured canary. No transaction-wide
server timeout replaces these guards.

These conservative bounds do not substitute for the owner's measured lock cost
and effect on normal collection. Network/filesystem failure is not promised an
exact wall-clock completion time. The CLI supervises only its own worker, requests
termination after the turn budget plus 10 seconds, then escalates to killing that
worker if needed. Evidence stays for commit reconciliation. Inside the worker,
all SQL, including inventory validation, claim, planning and cooldown persistence,
uses the remaining deadline. Cleanup has a separate 5-second SQL budget; refused
or failed cleanup is reported as a failure, never as a released lease.

Plans with no fills never take the global product-table locks. Each bill/attempt
retains source, plan, prepared receipt and outcome in separate, exclusively
created files. Plan and apply have separate durable cursors; writes to the cursor
index use a synced atomic replacement. Apply takes a fresh generation-bound
capture, rather than silently using an old plan after a long plan-only pass.
Before advancing past an interrupted attempt, the runner compares every receipt
row's full before/after values and row versions. All-after proves a committed
attempt; all-before permits a new attempt. Mixed evidence or a later writer stops
the turn for review, without overwriting or undoing anything. A prepared receipt
alone never counts as success. Per-bill rollback continues to use the original
receipt-based tool and its exact later-writer guard.

Each frozen action retains its own outcome, distinguishing a missing source ID,
an unheld or ambiguous code, changed source, missing artifact, existing matching
link and conflicting value. Every unresolved target requires review, including
bills where other targets were filled successfully. Source ambiguity is retained
as a review outcome while independent bills can continue. Transport failure or cooldown defers the turn at its current cursor.
After 3 deferred, aborted or interrupted attempts, that bill is classified for
review and the finite pass may advance. The runner does not reset those attempts
or add retry passes on its own. `pass_finished` describes the chosen plan/apply
pass, not a declaration that every historical source gap was repairable. Review
outcomes remain explicit. Final acceptance requires the owner's remaining-gap
recount and review of every unresolved outcome, not just cursor exhaustion.
