# TV ad records guide

<!-- describes: alethical/api/services/finance_media_buys.py, alethical/api/services/finance_station_checks.py, alethical/api/routers/finance_media_buys.py, alethical/api/finance_media_buys_schemas.py, alethical/api/routers/tv_ads.py, alethical/api/services/tv_ads.py, alethical/api/services/tv_ad_review.py, alethical/pipeline/tv_ad_redaction.py -->

The original station listings are available through the FCC for
[KSTP-TV](https://publicfiles.fcc.gov/tv-profile/kstp-tv/political-files),
[KARE](https://publicfiles.fcc.gov/tv-profile/kare/political-files) and
[KMSP-TV](https://publicfiles.fcc.gov/tv-profile/kmsp-tv/political-files). They help readers distinguish what was ordered, billed, credited or reported in campaign records. A title alone does not prove an ad aired or a bill was paid. TV ad records and review are available in Alethical.AI. The former alethical.com reader and review addresses return page not found.

## In Alethical.AI (Media buys)

Sign in to use Media buys (`/api/v1/finance/media-buys/...`). Editors can read
and check the retained station originals. Other accounts can read approved copies
and their approved metadata where available. In original station-file searches,
a space can find a hyphenated folder name. The result keeps the station's spelling.

In the editor's view:

- **Every file is the station's original.** The file page, every list row (recent files,
  folders, agencies, stations, years, connections) and every search result gives the file's
  own title, folder, category, pages and machine-read text. Search reads the original's
  machine-read text. Alethical.AI never uses the public-copy steps: no copy ids or statuses, no
  approved copy's title, folder, category or blanked text, and no approved folder label, so a
  folder is listed once Alethical.AI holds a file in it.
- **Every check on that exact version is shown, published or not**: Alethical.AI's own checks
  and those from every copy of the version except drafts, as facts, dates, agency names,
  connections and a corrected fact's earlier value. They fill the file page and every
  list, count and connection view, so an agency name checked on a file is never marked
  unchecked on that file. A folder shows its newest checked committee relationship. No
  check names who made it or whether a team account did, and no answer carries an account
  identifier or a check's evidence note.
- **A list matches a check on any version of a file.** Connection lookups, agency names
  and pages, search by checked fact and the count of files with a checked connection read
  every saved version of a file. When the check sits on an earlier version, the row is that
  version's own (`version_id`, with `source_changed: true` because the station has filed
  newer contents), so a refiled file keeps its checks without moving them to contents
  nobody checked. Other rows and the file page describe the version they show. Each read
  fetches checks only for the files it shows: a file page, folder or station its own files,
  recent files the 9 it lists, a connection lookup the files holding a matching check.
- **No answer carries a link or an alethical.com address**, including the campaign-payments
  links on agency pages. Each connection carries `target: {kind, id}`, a record an Alethical.AI
  route answers, for the Alethical.AI app to build its own link: a related document is
  `{kind: "file", id: <file key>, version: <content hash>}` (`/files/{key}?version=`), the
  exact version the check named; a committee, candidate, lobbying principal or election
  opens the files connected to it (`/connections?kind=&target=`). A printed issue and a
  reported campaign expense carry no target, because no Alethical.AI route opens either; an
  expense keeps its reported amount, date and source row on the connection.

### Checking an original in Alethical.AI

Only editors can open this queue, check originals or withdraw a check.

`GET /api/v1/finance/media-buys/queue` lists the newest held version of each file,
with exact totals and paging, original name/folder search, a station filter, and
suggested or newest-first order. Suggested order first uses an exact agency name
checked on another file, then a standing folder-to-committee check, then the number
of unchecked machine fact suggestions. An Alethical.AI withdrawal removes a copied
check from those reasons. Public-copy approval never affects the order.

`GET /api/v1/finance/media-buys/files/{key}/suggestions?version={content hash}`
returns only machine fact drafts for that exact held original. Each draft keeps
its field, printed value, quotation and page numbers, whether the quotation is in
the readable original text, and whether that field/value is already checked on
that version. Repeated values retain all their pages in one suggestion; malformed
drafts are omitted. Neither reading nor choosing a suggestion saves a check.

Only editors can record facts, dates and file connections on an exact original
version, under `/files/{key}/versions/{content hash}/`: `target-preview?kind=&target_id=`
(with `election_stage`, `money_office`, `money_district` and `role` where a target needs
them), then `POST facts` or `POST connections`. `POST /facts/{id}/withdraw` and
`POST /connections/{id}/withdraw` take `{"reason": ...}`. A saved or withdrawn check answers
only its `id` and `status`.

- **The review's rules, with the original as evidence.** A check obeys the shared rules for each field or connection kind: the
  supported fields, an amount or value printed in the quotation, a printed role,
  qualifier and organization, an inspected target whose fingerprint has not changed since
  its preview, the exact election stage, a printed issue, and a reviewed file identity
  and exact retained expense row. The quotation must appear exactly in the original's
  machine-read text on the page it names, never in a public copy's safe text. An agency
  address needs the same agency name checked in Alethical.AI on the same version; a public
  copy's check never stands in for it.
- **Alethical.AI's own differences.** A request carries no publication or privacy approval,
  because Alethical.AI has no public pages; one that names either is refused. A related
  document is another held original version, named `<file key>@<content hash>`. An expense
  is the exact Campaign Finance Board row (`dataset:snapshot-id:row-number`), copied whole
  into the check. The connection says when the current release no longer holds that row.
  Folder relationships and expense review suggestions belong to the retained review records.
- **Keyed by exact version, never by a copy** (`finance_tv_fact`,
  `finance_tv_connection`). Withdrawing or changing a retained publication copy never
  changes an Alethical.AI check. An editor may withdraw a copied public check from
  Alethical.AI’s reads through a separate immutable `finance_tv_copy_withdrawal` record.
  The withdrawal applies to Alethical.AI reads alone.
- **Append-only.** A correction is a new fact naming the standing fact it replaces, 1
  correction per fact; the earlier value appears in its history. A withdrawal sets its time
  and reason once; withdrawing a corrected fact removes its value from the history. Nothing
  else changes and nothing is deleted: the database refuses every other update and every
  delete.
- **No account identity is kept.** Each check records whether a team account made it
  (`made_by_alethical_team`) and when, and no Alethical.AI answer serves that flag; it decides
  only what alethical.com may print
  ([alethical-ai-architecture.md §5](../architecture/alethical-ai-architecture.md#5-what-alethicalcom-prints-from-work-done-in-alethicalai)).
- A refused check answers 422 with the rule it broke as 1 fixed sentence in `detail`,
  such as "Quotation must appear in this original's machine-read text on that page", so a
  person can fix it; the sentence names the rule, never a record's contents. A field of the
  wrong type or holding a NUL character is refused by name, and a page beyond 100 is no
  page. When 2 people correct the same fact at once, the second answers 409 "This fact was
  corrected a moment ago. Reload and check."
- **A field reaches Alethical.AI only when its response model names it**
  (`alethical/api/finance_media_buys_schemas.py`), so a field added to the shared readers
  stays out of Alethical.AI until a model adds it.

Original page images come from `/files/{key}/pages/{page}?version=` and are never cached.

## Sources, privacy and limits

The source archive and operational limits are documented in [fcc-political-files.md](../implementation/fcc-political-files.md). FCC political files must be retained for at least 2 years; older available files are not complete history. There is no coverage of other stations, cable, radio, streaming or online advertising.

The retained administrator API uses the following access and cache rules. Reader requests send search and filter choices to Alethical. Private responses are not cached for shared reuse. Original page pixels may be reused inside the server process under a 32 MiB / 128-page bound, keyed by immutable content hash and page number. Every image request still checks current administrator access and the exact retained source before that reuse. Approved publication images and withdrawal decisions do not use this original-page cache. Administrator permission is checked on every API request. Original documents and review notes remain private. Administrator TV search can match held originals; private review notes do not enter search. No feature here submits an ad request, contacts a campaign, changes a filed expense, or subscribes a reader to messages.
