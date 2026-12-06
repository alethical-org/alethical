# Signed-in investigation workspace

Delivery is tracked in [the investigation workspace release](https://github.com/alethical-org/alethical/issues/3029). The public landing page introduces the analyst to political and investigative researchers. Signed-in access and independently versioned records keep their existing boundaries.

## What the reader can do

A journalist can ask which committees reported expenditures to a vendor, inspect the exact-name payments, follow a payer or filing and return to the same result. A researcher can keep a finding, continue exploring, add another finding to the same private report and reopen or export exactly that evidence. A saved search reruns a question and scope on current records. A saved investigation reopens its question, filters, selections and position. My Reports holds saved investigations and reports. A saved report version retains its evidence and figures.

Dashboard leads with “What are you investigating?” With an empty input, offer useful examples. For typed text, offer supported matches and distinguish similar names or registrations. A brief Minnesota Browse group provides direct entries for legislators, candidates, committees and funds, party units, and vendor name comparison. Research owns the full topic directory. Compare entrances by actual destination, filter and task. Reveal narrower tools with the relevant topic.

Results distinguish source-reported facts, calculations, inferences and unavailable evidence. An expenditure record, receipt, transfer, campaign payment, booked order and station invoice have independent meanings and sources. A shared address, person name or campaign folder does not identify a business or prove a payment. Explicit zero and missing amounts remain distinct. Preserve exact filed values and identifiers, date basis, source release, document or bulk-row locator and qualification. Sum before formatting. Display whole dollars, truncated toward zero; keep exact values in financial CSV records.

Keep reports optional. Selection states identify which items come from the current investigation. Choosing records in a Research family preserves the actual rows. Choosing all filtered results means every matching record across pages, using one release and the same scope. Adding a finding preserves the reader’s place. An authorized owner can reopen a draft, rename it, adjust its contents, export it or save a dated version. A newer filing creates a separate comparison and a new version on request. Existing private access boundaries apply on every read and write.

The full design also covers role- and office-specific directories, dated officer/vendor relationships, contribution geography and row drill-down, lobbying clients and named bill provisions, ranked payees, distinct vendor identities, suite and signer discovery, dated station evidence, caucus transfers, the race-cutoff experiment, client workspaces and watchlists. Use established record readers and real sources. When an original, amendment chain or dated relationship is unavailable, expose that gap beside the finding. Local prototype examples are design fixtures.

## Verification and release order

1. Independently walk the approved drawings in the hosted canvas. Compare all pages of the handoff and existing nonconflicting requirements. Record open source gaps separately from design corrections.
2. Establish a baseline for core reader journeys before changing their performance. Reuse the [Finance search speed findings](finance-search-speed.md) and [page-load decisions](../operations/page-load-performance-decisions.md).
3. Build in the signed-in app on real records. Protect workspace ownership on writes and reads. Test account isolation, access revocation and session changes, saved snapshot integrity and exports. Verify keyboard, focus, Back, long values, loading, errors, retry, and the supported layout bands.
4. Read back flagship source rows and original locators where available. The statewide Board expenditure row and an original filing page must be identifiable as distinct sources. Confirm the saved total independently from the exported rows.
5. Verify the reviewed head, merge, deploy the backend and the Alethical.ai frontend through their project-specific release paths, and exercise the deployed app. Compare cold and repeat visits, live typing, filtering, source return, save and reopen. Measure from typing, submitting or clicking until the right result is readable, with cold and repeat runs on the same device. Give Dashboard, first answer, filtering, source and Back, and draft save and reopen first priority. Once those paths are fast and correct, measure deeper profile, chart, large filtered-set and export steps. Record fixture timings separately from live account timings. Recheck the served release after each performance fix.
6. The uncoached journalist and PAC-researcher pilot is a separate evaluation and cannot be inferred from engineering acceptance.

## Core journey and speed evidence

The browser acceptance case starts from Dashboard, asks which committees paid Dying to Film, follows an original, returns to the same question, saves three rows, and downloads the report’s CSV. The six source rows comprise five registrations and $23,217.88. The checked three-row export comprises registrations 20010, 19205 and 17782 and totals $18,867.88. Preserve the original filing locator and exact amount independently on every row.

Start the authorized investigation read alongside its screen code. Keep a visible result keyed to its actual query while another loads. The single current finance release lookup has one possible row, enforced by its current-source pointers. Bounding that lookup prevents PostgreSQL from compiling a plan for thousands of hypothetical results. Preserve its source checks.

In three cold and three repeat runs on the local authenticated browser fixture, median time from the action to the correct visible result fell from 1,030 to 81 ms for the first answer, 446 to 39 ms for filtering by payer, 330 to 48 ms for opening the original and 347 to 49 ms for reopening a report. A separate controlled 80 ms response delay confirmed that starting screen and data together cut the first answer from 281 to 198 ms. Compare later releases in equivalent conditions. These figures measure the local build.
