# Policy ads — system design

<!-- describes: alethical/db/policy_ads.py, alethical/alembic/versions/0117_policy_ads.py, alethical/alembic/versions/0118_policy_ad_manual_mvp.py, alethical/api/routers/policy_ads.py, alethical/api/services/policy_ads.py, alethical/api/services/policy_ad_files.py, alethical/api/services/profile_owner_content.py -->

Net: individuals and organizations request ads about a policy on Alethical.AI; any
Alethical admin reviews each one by hand; approved ads appear on alethical.com bill pages
and candidate or legislator profiles, and as print ads. Claimed profile owners add their own
positions, and legislators 1 free video of their own. The backend is built and live with no
screen using it yet: nothing is public until an admin approves a request and its start date
arrives. Price and payment are arranged by hand outside the product.

**The MVP runs by hand.** Customers upload no files, whatever the request type, print
included: Alethical staff collect any video or material by private email. For a video ad,
an Alethical admin writes the final public wording, attaches the prepared video (and a
caption file when there is one) or leaves it as text only, and approves that exact version.
Before approving wording or a video that staff wrote or attached, staff get the buyer's OK on
that exact wording and video by private email; no screen collects it. A written position
keeps the customer's own words; an admin never edits them. The customer upload routes in
§4.1 stay in place, unused by any screen.

**Legislators' own content runs by hand too.** Legislator profile claims are not built
([issue 2618](https://github.com/alethical-org/alethical/issues/2618)) and this experiment
does not build them. Staff confirm each request with the legislator through the official
email address the Legislature lists for them, keep the legislator's words exactly as
written, check the video and captions, and post or update the content through the
admin-only legislator routes in §4.2. Each action reaches that 1 legislator profile and that
material only. The correspondence stays in staff email: nothing stores it and no public
page or response carries it. Where a drawing shows legislator self-service, the screen
shows a private contact path instead. Candidate owner access is unchanged.

**Status:** backend built; the private bucket `policy-ad-files` exists and the API names
it in `POLICY_AD_SUPABASE_BUCKET`. The root `vercel.json` allows video from the site itself,
the API and that storage (`media-src`). Alethical.AI's screens are drawn and signed off.
Alethical.AI's Policy ad studio, request form and Policy ad reviews call these routes; the
reader-facing guide is [policy-ad-studio-guide.md](../product-onboarding/policy-ad-studio-guide.md).
On alethical.com the bill page's ads, the placement record page, the profile Positions,
own video and Policy ads sections, and a candidate campaign's positions editor are built
from the signed-off drawings; each has a plain-English guide:
[bill pages](../product-onboarding/bill-page-policy-ads-guide.md),
[placement records](../product-onboarding/placement-record-guide.md) and
[profiles](../product-onboarding/profile-positions-and-ads-guide.md).

## 1. Rules every ad follows

- An ad supports or opposes a policy, never a person. Review enforces it; an ad that attacks
  a person or misstates its link to a bill is returned or declined.
- Only bills, bill versions and bill sections Alethical holds can be cited. The request names
  the bill key, the version code and the section's position in that version; the API checks
  all 3 against `bill`, `bill_version` and `bill_version_section` and refuses anything else.
  The source link is the version's own official address from our records, never one the
  customer types.
- Every paid ad names its payer ("Paid for by") and sponsor type: individual, company,
  committee, party, PAC or legislator's committee. A written position is free: it has no
  payer and names who it is by instead ("By {name}, {organization}", or "By {name}"). It is
  never an ad: it publishes on its bill's "Written positions" as soon as staff approve it,
  with its side and byline and no schedule, payment, placement record or counts, and never
  in the support or oppose ad lists. Staff take it down with Suspend; it stays in admin. Every
  reply carries `record_path` (the public placement record's address, `null` for a written
  position and for an ad that has not begun), so no screen builds a record link itself.
- Private contact details stay out of public output by structure. "Email" and "Another way
  to reach you (optional)" are stored only on the revision's review contact, which admins
  and the customer read; no public page or public route returns them.
- Public pages print only approved wording: for a video ad, the wording an admin set, never
  the customer's own brief, in any state; for a written position or print ad, the
  customer's message. Approval is refused while a video ad has no admin-set wording. Its
  video is optional: with none, the ad shows as text only, with no player and no video
  path, on the bill page, the profile and its placement record.
- Approval makes no automatic link check. A written position publishes the buyer's own
  words, links included; staff read the exact wording, send it back with Request changes
  when it carries a private file or transfer link, and approve a legitimate public citation
  such as the Revisor's bill page. Ordinary names containing ".com" are ordinary names.
- A live ad is read only. Once its placement has started, the API refuses changes from the
  customer and from staff (409 `policy-ads-live`); the only route is Suspend, then a
  replacement revision that is reviewed and runs under its own placement. An approved ad
  that has not started can change; the change withdraws its waiting placement and starts a
  new review. A suspended or ended placement's record keeps its own run dates, stopped date,
  status and approved version.
- An approval belongs to 1 exact revision. Any change to the ad, payer, position, cited
  provision or files is a new revision and a new review. A newer current version of the cited
  bill is flagged on the request (`bill_version_changed`), for the reviewer to act on.
- A bill refresh is never blocked by an ad. If a refresh drops the cited section or version,
  the revision's link to that row clears and its stored text (bill key, version code,
  section label, source link) still says what was cited; the admin view then reports
  `cited_section_held: false` and shows no section text. A refresh that rewrites a section's
  text in place under the same version is not flagged: the reviewer reads the version at its
  source link.
- Paid content lives only in the `policy_ad_*` tables and is read only by the routes in §4.
  Bill summaries, search, share previews and Ask never read those tables.
- When several approved ads qualify for a list, every one is returned, in a fresh random
  order on each read (equal terms). Public lists are served `Cache-Control: no-store` so a
  cache cannot freeze one order.
- No charges, prices, quotes, checkout, billing, roles or invitations. Each Alethical.AI
  account is 1 customer, individual or organization, and sees only its own requests.

## 2. Data model

All tables are new (migration `0117_policy_ads`, additive only). Migration
`0118_policy_ad_manual_mvp` adds 6 nullable revision columns and the `prepared` event kind,
makes `payer_name` and `sponsor_type` nullable for free written positions, and makes
`review_contact_name` nullable because the form asks only for "Email" and "Another way to
reach you (optional)" (its downgrade
fills a written position's payer from its author, as an individual).

| Table | Holds |
| --- | --- |
| `policy_ad_request` | 1 customer request: owner (the Alethical.AI account's verified subject), type, status, current revision number, approved revision number |
| `policy_ad_revision` | 1 immutable submitted version: cited bill, version, section, jurisdiction, session, source link, position; or profile; message; print format; payer and sponsor type; written-position byline (name, organization); private review contact and its optional other way to reach them; attached file ids; for a video ad prepared by an admin, the public wording, video, caption file and time it was prepared |
| `policy_ad_event` | The review history, append-only: submitted, resubmitted, approved, changes requested (note the customer reads), declined (reason the customer reads), suspended (reason recorded for admins only: the customer sees the status "Suspended", and staff follow up by email), placement updated, prepared (an admin set a video ad's wording and video). The customer's history leaves out placement updated and prepared |
| `policy_ad_placement` | The dated public record of 1 approved revision: placement number (starts at 1001), first and last day, amount paid (cents, empty until recorded), suspended or withdrawn time |
| `policy_ad_daily_count` | Times shown and times opened, per placement per Minnesota day |
| `policy_ad_file` | A customer's uploaded file: kind (supporting, video), name, type, size, SHA-256, private storage key |
| `profile_position` | A claimed profile owner's position on an issue: issue, text up to 2,000 characters, optional cited bill (none means "Proposal, no bill"), published and edited dates |
| `profile_own_video` | A legislator's 1 free own video: file, optional caption file, transcript text, review status, posted date |

**Request types:** `bill_video` (video ad on a bill page; bill required), `profile_video`
(video ad on a candidate or legislator profile; bill optional), `bill_written` (written
position on a bill; bill required, no video), `print` (bill and profile optional; print
format is free text).

**Statuses:** `in_review`, `changes_requested`, `approved`, `declined`, `suspended`. The
customer may revise a request that is in review, has changes requested, is approved and
not yet started, or is suspended. An admin preparing a video ad's wording and video makes a
new revision too. Revising an approved ad that has not started withdraws its waiting
placement, which never had a public record, until the new revision is approved. A running
ad cannot be revised (§1); staff suspend it, and the revision of a suspended request is a
replacement that runs under its own placement once approved. Only a scheduled or running ad
can be suspended; an ended ad's record keeps its own status and stopped date. A declined
request cannot be revised; the customer starts a new one.

**Placement states** (computed in Minnesota time): `scheduled` (no first day yet, or it has
not arrived), `running`, `ended` (past its last day, or withdrawn by a revision), `suspended`.
Only `running` placements appear in bill and profile lists. A placement record is public once
its first day has arrived; a placement that never ran has no public record.

**Counts:** the frontend reports each time an ad is shown and each time a reader opens it.
A placement with no recorded count returns `times_shown`, `times_opened` and `counts_through`
as `null`, which the screen shows as "Not counted yet", never 0. Once any count exists, both
figures are numbers and `counts_through` is the newest Minnesota day counted.

**Files** live in their own private Supabase Storage bucket (`POLICY_AD_SUPABASE_BUCKET`),
never in Postgres and never in the public source archive or the mail-upload bucket. Every
upload is read back and checked against its SHA-256 before its row is written. Nobody reads a
stored object directly: the API checks the reader (owner, admin, or a public placement that
may play) and returns a link that expires after 5 minutes. Limits: supporting files 25 MB
(PDF, JPEG, PNG, WebP, plain text, Word), videos 500 MB (MP4, QuickTime, WebM), caption files
1 MB (WebVTT, SubRip, plain text). Without the bucket setting, uploads and file links answer
503 and nothing else is affected.

## 3. Who may do what

- **Customer** (Alethical.AI): any account with Alethical.AI access
  (`require_finance_access`). Owns its requests and files by its verified account subject.
- **Alethical admin role**: every route under `/admin/policy-ads` requires the existing
  administrator check (`require_admin`), the same one every Alethical admin passes. No route
  names a person.
- **Profile owner** (alethical.com): a signed-in account holding an approved candidate claim
  for that candidate profile (the existing claim authority). **Legislator profiles have no
  owner yet**, because legislator profile claims are proposed, not built
  ([issue 2618](https://github.com/alethical-org/alethical/issues/2618)); their owner routes
  answer 403 `profile-claims-not-open`, and an Alethical admin posts their content through
  §4.2's legislator routes instead. `profile_owner` in
  `alethical/api/services/profile_owner_content.py` is the single place that changes when
  they ship.
- **Anyone**: the public reads in §4.3.

## 4. Routes

All under `/api/v1`. Errors are problem documents with a `type` ending in a
`policy-ads-*` slug.

### 4.1 Alethical.AI customer

| Method and path | Does |
| --- | --- |
| `GET /finance/policy-ads/requests` | The customer's own requests, newest first: type, status, bill or profile, position, payer, submitted date |
| `POST /finance/policy-ads/requests` | Submit a request (201) |
| `GET /finance/policy-ads/requests/{id}` | 1 own request: current revision (with files and review contact), review history, placement, results |
| `PUT /finance/policy-ads/requests/{id}` | Revise and resubmit; body carries `expected_revision` (409 if it changed) |
| `POST /finance/policy-ads/files?kind=supporting\|video&filename=` | Upload 1 file as the raw request body with its content type (201); returns its id to attach |
| `GET /finance/policy-ads/files/{id}` | A 5-minute link to 1 own file |
| `GET /finance/policy-ads/bills/{bill_key}` | Every version and section of a bill we hold, for the request form |

Request body: `request_type`; `bill` {`bill_key`, `version_code`, `section_source_order`,
`position`: `support`\|`oppose`}; `profile` {`kind`: `legislator`\|`candidate`, `id`};
`message`; `print_format`; `payer_name` and `sponsor_type` (required on paid ads, absent on
a written position); `review_contact` {`email`,
`other`, and optional `name` and `phone`, which the form does not ask for}; `author` {`name`, `organization`} (written positions only, name
required); `supporting_file_ids` (up to 10); `video_file_id`. Finding the bill itself uses
the existing bill search. Each list row and the request itself carry `placement`
{`placement_number`, `state`} once approved, so the screen can say Live or Ended.

### 4.2 Alethical admin role

| Method and path | Does |
| --- | --- |
| `GET /admin/policy-ads/requests?status=in_review` | The queue, oldest first, with `bill_version_changed`; `status=all` lists everything |
| `GET /admin/policy-ads/requests/{id}` | Everything: current revision, review contact, prepared wording and files, the wording a public page would print (`published_message`) and why it cannot be approved yet (`approval_problem`), cited section with the sections before and after it (as `paragraphs` of runs for reading: blank runs dropped, and the Revisor's "deleted text begin … end" words turned into runs marked `deleted`, which the screen strikes through as the bill page does), cited and current version, source link, full history, placements, results |
| `POST /admin/policy-ads/requests/{id}/review` | `approve` (optional first day, last day, amount paid), `request_changes` (note required), `decline` (reason required); needs `expected_revision` |
| `POST /admin/policy-ads/requests/{id}/files?kind=video\|captions&filename=` | Upload the prepared video or caption file for a customer's video ad, as the raw request body (201) |
| `POST /admin/policy-ads/requests/{id}/prepare` | Set a video ad's public wording, with an optional video and caption file (no video: text only); a new revision that goes back to review; refused with 409 `policy-ads-live` once the placement has started; needs `expected_revision` |
| `POST /admin/policy-ads/requests/{id}/suspend` | Suspend a scheduled or running ad with a reason only admins read; refused with 409 once it has ended, so its record keeps its own status and stopped date |
| `PATCH /admin/policy-ads/placements/{number}` | Set first day, last day or amount paid (refused for a written position, which has none); approval never starts a paid ad, because price and payment are arranged after approval, so an approved ad stays scheduled until staff set its first day here; a placement that has started keeps its first day, and a stopped placement's dates stay as they ran, so a record the public has seen cannot be hidden |
| `GET /admin/policy-ads/files/{id}` | A 5-minute link to any request's file |
| `GET /admin/policy-ads/settings` | The current value of every open setting (§5) |
| `GET /admin/policy-ads/own-videos` | Legislators' own videos held for review, with a 5-minute review link |
| `POST /admin/policy-ads/own-videos/{kind}/{profile_id}/review` | `approve` or `decline` (note required) |
| `GET /admin/policy-ads/legislators/{legislator_id}/content` | A legislator's positions and own video, with review status |
| `POST`, `PUT`, `DELETE /admin/policy-ads/legislators/{legislator_id}/positions[/{id}]` | Post, edit or remove a legislator's position, in their words as confirmed by email |
| `PUT /admin/policy-ads/legislators/{legislator_id}/video`, `/video/captions`, `/video/transcript`; `DELETE …/video` | Post or replace a legislator's own video, captions and transcript; the video stays held until the own-video review approves it |

### 4.3 alethical.com public

| Method and path | Does |
| --- | --- |
| `GET /bills/{bill_key}/policy-ads` | Running ads in `support` and `oppose` lists, and running `written_positions` |
| `GET /profiles/{kind}/{profile_id}/policy-ads` | The profile's running policy ads (legislators accept the slug or the id) |
| `GET /placements/{number}` | 404 for a written position, which is not an ad. The placement record: number, `record_kind: alethical_placement`, `is_fcc_filing: false`, location, bill with its title (only when cited), profile (only for profile ads), position, payer, sponsor type, the ad, first and last day, state, stopped date, amount paid (`null` when not recorded) |
| `GET /placements/{number}/video` and `/captions` | 302 to a short-lived link while the ad may play |
| `POST /placements/{number}/counts` | `{"kind": "shown"\|"opened"}` for a running paid placement; a written position is never counted (204, rate-limited by address) |
| `GET /profiles/{kind}/{profile_id}/own-content` | The owner's positions by issue and, once public, the legislator's own video |
| `GET /profiles/{kind}/{profile_id}/own-video/media` and `/captions` | 302 to a short-lived link to a public own video or its captions |

### 4.4 alethical.com profile owner

| Method and path | Does |
| --- | --- |
| `GET /me/profile-content/{kind}/{profile_id}` | The owner's positions and own video, with review status |
| `POST /me/profile-content/{kind}/{profile_id}/positions` | Add a position: `issue`, `body`, optional `bill_key` |
| `PUT /me/profile-content/{kind}/{profile_id}/positions/{id}` | Edit; needs `expected_version`; sets the edited date |
| `DELETE /me/profile-content/{kind}/{profile_id}/positions/{id}` | Remove; needs `expected_version` |
| `PUT /me/profile-content/legislator/{profile_id}/video?filename=` | Upload or replace the own video (raw body); a replacement starts its review over |
| `PUT /me/profile-content/legislator/{profile_id}/video/captions` | Add a caption file |
| `PUT /me/profile-content/legislator/{profile_id}/video/transcript` | Set the transcript text |
| `DELETE /me/profile-content/legislator/{profile_id}/video` | Remove the own video |

## 5. Open choices, built as settings

Each open product choice is an environment setting on the API service. The default is the
safer side, and an unrecognised value falls back to the default.

| Choice | Setting | Default | Other value |
| --- | --- | --- | --- |
| Whether Alethical checks a legislator's own video before it shows | `POLICY_ADS_OWN_VIDEO_REVIEW` | `required`: held until an admin approves, and held again whenever its file, caption file or transcript changes | `none`: public on upload |
| How captions reach that video | `POLICY_ADS_OWN_VIDEO_CAPTIONS` | `optional_file`: the owner may add a caption file | `required_file`: not public until a caption file is added |
| Whether an ended or suspended placement's record keeps the ad playable | `POLICY_ADS_ENDED_PLACEMENT_PLAYABLE` | `false`: the record identifies the ad (message, payer, dates) without a player | `true` |
| Print ad format | none | Free text on the request (`print_format`) | A structured format once chosen |
| Who may submit free written positions | `POLICY_ADS_WRITTEN_POSITIONS_FROM` | `reviewed_requests`: Alethical.AI requests through admin review | Any other source needs its own submission route first |

## 6. Not built yet

- A **Policy** row on the placement record for a profile ad about a proposal with no bill.
  A request carries no proposal name, so such a record shows neither a Bill nor a Policy
  row.
- Legislator profile claims ([issue 2618](https://github.com/alethical-org/alethical/issues/2618)):
  staff post legislators' content by hand (above), so legislators do not post it themselves.
- Refunds or retries for a paid ad that never publishes: handled by hand, like payment.
- Deleting replaced or removed own-video files from storage: only their public link goes
  away; the private objects stay.
- A second copy of uploaded files. Each upload is checked against its SHA-256 when stored,
  and both file tables are marked `object_store: private_policy_ads` so the public source
  archive's copy job never reads them; a lost object means the customer uploads it again.
- Protection against inflated counts: the counting route needs no sign-in and allows 120
  reports a minute from 1 address, so a determined visitor can raise "Times shown" and
  "Times opened".
