# Supporting-source release checks

<!-- describes: alethical/pipeline/supporting_source_checks.py, alethical/pipeline/candidate_election_calendar.py, scripts/check_supporting_sources.py, alethical/pipeline/published_source_archive.py, scripts/archive_published_sources.py -->

The sitewide refresh build approved on 7 October 2026 adds bounded public-source
checks for records that still need review before replacement. The checks do not
publish maps, elections, candidate identities, ZIP references, or article edits.
Existing public records and their actual copy dates remain unchanged.

## Commands and scheduling contract

Run from the repository root:

```sh
PYTHONPATH=. uv run python scripts/check_supporting_sources.py --source maps
PYTHONPATH=. uv run python scripts/check_supporting_sources.py --source candidates
PYTHONPATH=. uv run python scripts/check_supporting_sources.py --source zip
```

Each prints JSON with `checked_at`, `published: false`, and `results` containing
`source`, `status`, `detail`, source-specific `evidence`, and a stable
`finding_key`. The key excludes daily election countdowns and public JavaScript
filenames from the key. Calendar entries change the key when they need review.
Exit 0 means the check passed or review is not due. Exit 1 means a source was
unavailable. Exit 2 means review is required. The shared scheduler must preserve those meanings,
retain the JSON, and group unchanged findings rather than opening daily duplicate
issues. A successful source check is not a new publication date.

- Maps: daily. Read the official LCC download index, then the latest named House
  and Senate GeoJSON archives. Require all 134 unique House and 67 unique Senate
  district codes, valid shapes and a recognized coordinate system. Keep the
  importer's reviewed plan and exact ZIP hashes as the approval check. For an
  unreviewed download, also fingerprint the contents so ZIP packaging and JSON
  formatting alone do not create another alert. The fingerprint covers file names,
  companion files, exact coordinates and every GeoJSON field. For the two checked
  L2023-0 export variants, the check also confirms that the index still lists the
  official shapefile and its archive has the reviewed hash. The shapefile supports
  the held geometry. The report names known differences in the GeoJSON variant.
  A new plan or changed, missing or unreadable input still surfaces. The check never
  replaces the held map.
- Candidates: hourly. Read the public MyBallot app and the Secretary of State's
  [Elections Calendar](https://www.sos.mn.gov/election-administration-campaigns/elections-calendar/)
  and [Special Elections](https://www.sos.mn.gov/election-administration-campaigns/elections-calendar/special-elections/)
  pages, even after the reviewed election has passed. Check that the public script
  still describes the street and polling-place requests. Review that mapping
  from 60 days before election day until a newer election is reviewed; a past
  reviewed election stays flagged. MyBallot publishes no list of
  elections without a street address, so the 2 calendar pages are the only
  address-free official source of upcoming dates. Every upcoming entry is
  recorded with a scope: `legislature` for a Minnesota House or Senate contest
  and for even-year primary and general dates (state offices are elected in
  even years, Minnesota Statutes 204D.03); `federal` for a U.S. Senate or
  House contest; `local` for everything else, including odd-year primary and
  general dates, which serve cities, school districts and other local units.
  Only `legislature` entries prompt candidate review: an announced special
  contest as soon as it is listed, a regular date within the 60-day window. A
  changed official date for the reviewed election prompts review as soon as it
  is seen. Local and federal entries, ballot questions, caucuses, March township
  dates and the calendar's permissible special-election dates are recorded in
  the finding and never trigger candidate review, and a new local entry does not
  reopen an open Legislature review. A calendar that cannot be read gives exit
  1, including a bot-check page served in place of the calendar or a redirect to
  the site's bot manager (`validate.perfdrive.com`); the finding names which, and
  an exhausted read carries its last reason.
  When the Special Elections page answers a bot check, the check reads the
  Legislative Reference Library's
  [Special Elections](https://www.lrl.mn.gov/history/spelect) page instead and
  reports a review naming the scheduled legislative special elections it lists
  in its announcement or in table rows dated today or later, or that it lists
  none; only when that page also cannot be read does the
  special calendar give exit 1, with both reasons. The Library page covers
  legislative special elections only, so county, city and school special
  elections stay unchecked until the Secretary of State's page answers again.
  Calendar reports give the observed dates and do not establish ballot coverage
  or an election ID. Choosing another election still requires official ballot
  evidence and a reviewed change to `SUPPORTED_ELECTION`
  (`alethical/api/services/candidate_lookup.py`). No resident address is used.
- ZIP reference: check the quarterly review deadline daily. HUD aims to publish
  by the end of the month following each quarter. The check compares that deadline
  with the held reference's actual quarter-end. HUD requires sign-in to see the
  files. Its [ZIP crosswalk API](https://www.huduser.gov/portal/dataset/uspszip-api.html)
  documents a full national ZIP-to-county query (`type=2`, `query=All`) with an
  account token. A signed-out sample returned HTTP 401 on December 16, 2026.
  [Census ZIP Code Tabulation Areas](https://www.census.gov/programs-surveys/geography/guidance/geo-areas/zctas.html)
  generalize ZIP geography and omit some valid ZIPs. An authenticated full HUD
  workbook still goes through the reviewed import and national coverage checks.

Public GETs reject redirects and unapproved hosts, use 3 attempts at most, cap
response size and time, and space consecutive source reads. No new paid service,
AI call, visitor-address storage, or recurring task is created by these commands.

## Published article sources

The existing archive command retries an unreachable source at most 3 times,
with increasing waits. A recovered read stays quiet. An exhausted read makes the
run fail and names the failure as unavailable, never gone. Kept source copies
are preserved. Every article file must expose readable links; an unreadable new
format cannot quietly disappear from archive coverage. The existing grouped
issue remains the review route; dated article content is not rewritten.

## Initial official-source evidence, 7 October 2026

The current LCC index advertises:

- House: `https://gis.lcc.mn.gov/data/geojson/L2023_0hse.zip`, SHA-256
  `cccc70e2fd1f26c49ecc0fc24f9dbf5fad5ee0134abc59b68b94a38bb61db50e`.
- Senate: `https://gis.lcc.mn.gov/data/geojson/L2023_0sen.zip`, SHA-256
  `669e525e09d7566472981b7180e295c5d4e6e54e749866aa1d63878798e508b9`.

Both differ from the reviewed importer's ZIP hashes and contain `.geojson` in
longitude/latitude rather than the older EPSG:26915 `.json` files. House geometry
matches the shipped map exactly by per-district geometric difference. Senate
geometry differs: summed polygon area is 25.556508219195027 square degrees,
versus 26.327870508507026 in the held map. This measure identifies a discrepancy;
it does not establish which boundary is authoritative or warrant replacing the map.
The largest individual district difference is 0.7404639601919994 square degrees.
Keep the held map until the source difference is resolved.

A December 15, 2026 recheck returned the same two archive hashes. All 134 House
polygons equal the shipped WGS84 polygons. Senate districts 3 and 8 differ by
about 0.74046 and 0.03090 square degrees, respectively, when comparing the area
covered by only one of the two versions. Both new downloads use implicit
longitude and latitude. The reviewed archives used EPSG:26915 and the importer
transformed their coordinates for the app. The shipped map omits the source
metadata and some identifiers. Its polygons cannot verify that a replacement
has the same source content.

The December 16 comparison checked the separately listed L2023-0 shapefiles.
After converting from EPSG:26915 and rounding to seven decimal places, all 134
House polygons and all 67 Senate polygons exactly matched the packaged map.
The shapefile and held Senate polygons for districts 3 and 8 also exactly
equaled the unions of House districts 3A/3B and 8A/8B, respectively. The Senate
GeoJSON removed about 6,209 km² from district 3 and 262 km² from district 8,
with no added area. The GeoJSON also adds member names where the shapefiles
leave the name field blank. The [LCC metadata](https://gis.lcc.mn.gov/metadata/S2022.htm)
identifies the corrected L2023-0 shapefile as the current dataset. This confirms
the held boundaries through a separately listed format. The export difference
remains in the check evidence, and the packaged map stays in place.

The verified [House shapefile](https://gis.lcc.mn.gov/data/Redist2020/Plans/legislative/L2023/L2023_0hse.zip)
has SHA-256 `45bbb9725546b045d6e3043a95d49993af60ac3387dfdf06c7f002372fc571a4`.
The verified [Senate shapefile](https://gis.lcc.mn.gov/data/Redist2020/Plans/legislative/L2023/L2023_0sen.zip)
has SHA-256 `0e5e1cc9fafa3a75fbc160960bab86c9e276ee935cd354e2e65eb4ad4419e51e`.

MyBallot's current public script exposes the supported request contract. The
approved election is 8334, 3 November 2026, which has passed. The public application
contract exposes address-based requests, not a proven address-free election or
candidate catalogue. Future mappings and background candidate replacement remain
review work, not fabricated from a calendar date or a candidate-results file.

The held ZIP reference covers 30 June 2026. The 31 October review deadline for
the quarter ending 30 September has passed. Publication of the new workbook
requires confirmation through the signed-in catalogue.

## Election calendar evidence, 15 December 2026

The Secretary of State listed 3 special candidate contests and 2 local ballot
questions for February 9, 2027, all local in scope. The November 3, 2026 MyBallot
mapping remains the reviewed mapping. The regular calendar lists primary and
general dates through November 7, 2028. The special-election page covers notices
received by the Secretary of State, and its list may omit local elections. A read
of the special-election page from a home network on December 15, 2026 received a
bot-check page (HTTP 200, title "Radware Captcha Page") instead of the calendar;
the check reports that read as unavailable, and whether the production runner's
network receives the same page is not yet measured.

## Remaining limits and prevention

These jobs discover drift; they do not bypass the proof needed to publish a
replacement. The shared scheduler owns durable job history, overdue detection,
quiet deduplication and retry after a worker crash. Tests cover missing and repeated
districts, unsupported source responses, election expiry, quarter/year rollover,
source recovery and exhausted reads. A full source check still cannot prove that
an HTML viewer archive contains the separately loaded underlying data.
