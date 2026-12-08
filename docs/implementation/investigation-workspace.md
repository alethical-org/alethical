# Signed-in research workspace

Delivery is tracked in [the investigation workspace release](https://github.com/alethical-org/alethical/issues/3029). The public landing page introduces the analyst to political and investigative researchers. Signed-in access and independently versioned records keep their existing boundaries.

## What the reader can do

A journalist can ask which committees reported expenditures to a vendor, inspect the exact-name payments, follow a payer or filing and return to the same result. A researcher can keep a finding, continue exploring, add another finding to the same private report and reopen or export exactly that evidence. Saved searches rerun preset questions, typed searches and filter-only searches on current records. My reports holds report drafts and dated reports. Each report counts once across its versions. A former saved investigation keeps its search and filters in Saved searches. When it also held selected rows, a private draft preserves those findings and their original evidence. A saved report version retains its evidence and figures.

The four Dashboard questions about 2026 open prepared answers. Compare DFL and Republican state-party donors side by side on wide screens and through party tabs on phones. For House spending, open an expense category to see its vendors. Rank personal contributions from lobbyists only when their identity, registration on the gift date and contributions can be checked. Show outside spending by support, opposition and unspecified direction. Each answer gives the filing dates its records support, and each amount opens its contributing records. Back returns to the same result. Research areas lead to their own tabs, with related accounts and evidence linked from the record that supports them.

Results distinguish source-reported facts, calculations, inferences and unavailable evidence. An expenditure record, receipt, transfer, campaign payment, booked order and station invoice have independent meanings and sources. A shared address, person name or campaign folder does not identify a business or prove a payment. Explicit zero and missing amounts remain distinct. Preserve exact filed values and identifiers, date basis, source release, document or bulk-row locator and qualification. Sum before formatting. Display whole dollars, truncated toward zero; keep exact values in financial CSV records.

Keep reports optional. Each eligible list offers Select for Report. Show checkboxes only after selection starts. Align the checkbox with the first line of the row label and keep the label link independently usable. Choosing records in a Research family preserves the actual rows. Choosing all filtered results means every matching record across pages, using one release and the same scope. Adding a finding preserves the reader’s place. An authorized owner can reopen a draft, rename it, adjust its contents, export it or save a dated version. An owner may delete a draft after confirming its name if it has no dated versions and its revision still matches. A saved version protects the report from deletion. A newer filing creates a separate comparison and a new version on request. Existing private access boundaries apply on every read and write.

On committee and candidate advertising profiles, give each populated list its own selection control. Save an advertising expense with its filed date, amount, purpose, source file and row. Keep the order and invoice together as one station finding with both originals and the limits of the match. Keep an in-kind gift with its receipt, expenditure schedule and supporting party filing.

The full design also covers role- and office-specific directories, dated officer/vendor relationships, contribution geography and row drill-down, lobbying clients and named bill provisions, ranked payees, distinct vendor identities, suite and signer discovery, dated station evidence, caucus transfers, the race-cutoff experiment, client workspaces and watchlists. Use established record readers and real sources. When an original, amendment chain or dated relationship is unavailable, expose that gap beside the finding. Local prototype examples are design fixtures.

## Research and Following release

The [research and tracking release](https://github.com/alethical-org/alethical/issues/3056) covers the approved research drawings still missing from the live app. The Dashboard starts with research areas, followed by record lookup and the four preset questions. Following activity appears on the Following page. Following, Saved searches and My reports are reachable from each account menu. Record lookup uses confirmed identities, registered accounts and separately sourced filed names. Only the donor profile needs a recipient chart. The chart and gift list use the same confirmed records and filing year.

A followed profile or list row has 2 controls. The checkmark and underlined **Following** form 1 link to Following. **Unfollow** ends the follow. Back restores the originating page, filters, scroll and link focus. Within Your follows, each row offers Unfollow or Untrack. After Follow, focus moves to Unfollow. After Unfollow on a profile, focus returns to Follow. When a row disappears from Your follows, focus moves to a remaining name or the empty list heading.

Committee profiles say “Follow new filings for this committee” and match by registration number. Party units say “Follow new filings for this party unit” and funds say “Follow new filings for this fund” when the registered account type identifies them. An account with no known type says “Follow new filings”. Confirmed person and organization profiles say “Follow new filings that name this person” or “Follow new filings that name this organization”. Exact-payee and filed-spelling watches retain their own scope and labels. Vendor mentions remain a separate choice.

An active committee header shows its registration number and any filed registration date. Show “Terminated” with the filed termination date when supplied, and preserve exceptional or unknown status. Under Campaign finance, “Totals from the filing” shows the empty message for zero filings, a static filing name for 1 filing, and a picker for several. Each filing retains its period, version and reported amounts.

Verify these paths against the deployed app:

- Dashboard to all nine research areas. Return from filings, candidate records and account profiles with the original filters intact.
- Open both party donor lists on a phone with uneven data. Select a recipient from a donor with more than a page of gifts and check the amount against those gifts.
- Trace a person with several appointments. Keep unresolved names apart, and check the dates and sources for each confirmed role.
- Open both Demuth campaign accounts and a party unit from the annual PCR lists. Check the refund count, exact amount, source page and return year.
- Follow an ID, track an exact filed spelling, and check a second account cannot see either. Replaying an import must produce no repeat activity.
- Open Four Lions' ordinary and approved spending separately. Trace the party's $501,760 purchase, the candidate's in-kind receipt and the KSTP invoice without double counting or implying proof of payment or airing.

## Verification and release order

1. Independently walk the approved drawings in the hosted canvas. Compare all pages of the handoff and existing nonconflicting requirements. Record open source gaps separately from design corrections.
2. Establish a baseline for core reader journeys before changing their performance. Reuse the [Alethical.AI search speed findings](finance-search-speed.md) and [page-load decisions](../operations/page-load-performance-decisions.md).
3. Build in the signed-in app on real records. Protect workspace ownership on writes and reads. Test account isolation, access revocation and session changes, saved snapshot integrity and exports. Verify keyboard, focus, Back, long values, loading, errors, retry, and the supported layout bands.
4. Read back flagship source rows and original locators where available. The statewide Board expenditure row and an original filing page must be identifiable as distinct sources. Confirm the saved total independently from the exported rows.
5. Verify the reviewed head, merge, deploy the backend and the Alethical.ai frontend through their project-specific release paths, and exercise the deployed app. Compare cold and repeat visits, live typing, filtering, source return, save and reopen. Measure from typing, submitting or clicking until the right result is readable, with cold and repeat runs on the same device. Give Dashboard, first answer, filtering, source and Back, and draft save and reopen first priority. Once those paths are fast and correct, measure deeper profile, chart, large filtered-set and export steps. Record fixture timings separately from live account timings. Recheck the served release after each performance fix.
6. The uncoached journalist and PAC-researcher pilot is a separate evaluation and cannot be inferred from engineering acceptance.

## Core journey and speed evidence

The browser acceptance case starts from Dashboard, asks which committees paid Dying to Film, follows an original, returns to the same question, saves three rows, and downloads the report’s CSV. The six source rows comprise five registrations and $23,217.88. The checked three-row export comprises registrations 20010, 19205 and 17782 and totals $18,867.88. Preserve the original filing locator and exact amount independently on every row.

Start the authorized investigation read alongside its screen code. Keep a visible result keyed to its actual query while another loads. The single current finance release lookup has one possible row, enforced by its current-source pointers. Bounding that lookup prevents PostgreSQL from compiling a plan for thousands of hypothetical results. Preserve its source checks.

In three cold and three repeat runs on the local authenticated browser fixture, median time from the action to the correct visible result fell from 1,030 to 81 ms for the first answer, 446 to 39 ms for filtering by payer, 330 to 48 ms for opening the original and 347 to 49 ms for reopening a report. A separate controlled 80 ms response delay confirmed that starting screen and data together cut the first answer from 281 to 198 ms. Compare later releases in equivalent conditions. These figures measure the local build.
