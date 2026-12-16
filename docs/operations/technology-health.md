<!-- describes: .github/dependabot.yml .github/workflows/dependabot-accept.yml scripts/dependabot_docs_check.py scripts/check_workflow_tool_advisories.py .github/workflows/ci.yml .github/workflows/technology-health.yml .github/workflows/*deploy.yml Dockerfile.backend docker-compose.yml package.json apps/frontend/package.json pnpm-workspace.yaml pyproject.toml .python-version justfile scripts/check_technology_health.py apps/frontend/scripts/check-picomatch-security.mjs patches/picomatch@*.patch scripts/check_pillow_advisory.py apps/frontend/scripts/check-build-tool-security.mjs apps/frontend/scripts/check-node-forge-security.mjs apps/frontend/scripts/node-forge-advisory-probes.mjs apps/frontend/scripts/test-node-forge-security.mjs apps/frontend/scripts/check-braces-security.mjs apps/frontend/scripts/check-deepmerge-security.mjs apps/frontend/scripts/check-decode-uri-security.mjs apps/frontend/scripts/test-decode-uri-security.mjs apps/frontend/scripts/check-glob-security.mjs apps/frontend/scripts/check-css-what-security.mjs apps/frontend/scripts/check-minimatch-security.mjs apps/frontend/scripts/check-source-map-security.mjs apps/frontend/scripts/test-source-map-security.mjs apps/frontend/scripts/test-compression-security.mjs patches/metro@0.84.4.patch patches/node-forge@1.4.4.patch patches/braces@3.0.3.patch patches/deepmerge@4.3.1.patch patches/decode-uri-component@0.5.0.patch patches/minimatch@11.0.9.patch pnpm-lock.yaml uv.lock alethical/tests/test_multidict_security.py -->
<!-- last-major-tool-review: 2026-08-15 -->

# Keeping every tool supported and useful

**Purpose.** Alethical checks its whole building and release system, not only app
packages. The goal is supported, secure, compatible, and useful software. Moving to
the newest major release is never automatic.

## What happens automatically

- GitHub's update helper checks GitHub Actions, Python, JavaScript, Dockerfiles, and
  Docker Compose every month (`.github/dependabot.yml`). Small updates are grouped;
  major releases arrive separately so one risky change cannot block safer changes.
- Known security problems trigger GitHub's update helper immediately rather than
  waiting for the monthly date. Ordinary updates wait until a release is 7 days old.
- `.github/workflows/dependabot-accept.yml` queues each of the helper's proposals,
  except a major version change, to merge once every required check passes. A major
  version change waits for a person. A required check that fails is re-run once,
  since a test machine can fail on its own; a second failure waits for a person.
  A change that alters only version numbers or
  commit ids in a file a guide describes gets the `Docs check:` line the description
  check requires (`scripts/dependabot_docs_check.py`); anything else waits for a
  person to read the guides.
- Every outside workflow tool is locked to one exact commit with its release noted
  beside it. Locked tools get no Dependabot alerts, so every Monday
  `scripts/check_workflow_tool_advisories.py` looks each release up in GitHub's
  public advisory list.
- When a scheduled run of `.github/workflows/technology-health.yml` fails, it opens
  (or comments on) the GitHub issue "Technology and security review found a
  problem", so a finding has an owner rather than only a failure email.
- The required `changes` check (`.github/workflows/ci.yml`) checks every locked
  Python and website JavaScript package, including development tools, before a pull request
  or merge-queue commit can pass. Every severity blocks release unless the exact
  finding meets the recorded exception or installed repair below. Missing packages, unreadable reports,
  scanner errors, and timeouts fail the check rather than reporting a clean result.
- Native phone publishing is paused. Its packages, lockfile, workflow and update
  entry are removed. The required security check rejects a restored `eas-cli`
  dependency, including an alias, in any tracked package manifest. Expo and React
  Native remain required by the browser build. [ios-release.md](ios-release.md)
  records the restart conditions and recovery point.
- The security check also audits exact registry package pins in tracked research
  replay requirements under `docs/research/evidence/`. It does not install those
  packages. Public Git dependencies must name a full commit and are explicitly
  reported for source review outside the registry audit. Historical JSON evidence
  is not an installation input.
- GitHub CodeQL default setup scans Python, JavaScript/TypeScript and GitHub Actions
  on changes and weekly. Its alerts are reviewed alongside dependency warnings.
  Secret scanning and push protection remain enabled; TruffleHog checks new commits.
- The same security check runs every Monday at 13:41 UTC through
  `.github/workflows/technology-health.yml`, so new warnings are found between releases.
- The monthly technology check (`.github/workflows/technology-health.yml`) also finds
  inconsistent saved versions, commands with no saved version, approaching support
  deadlines, and overdue major tool reviews. Routine tool updates do not block the
  separate security-only check.
- These checks read public package lists on GitHub's free standard computer. They
  use no AI, paid API, or larger paid computer. Python checks read every locked
  package version, including versions for other operating systems, without installing
  the app's packages or running their build scripts. Each returned package list must
  match the lock inventory. A stale lock or unsupported source fails the check.
- Every GitHub job that installs `uv` saves 0.12.5, the release that passed the first
  live technology check. The monthly check rejects a missing or different saved
  version, and reports newer `uv` releases under the same monthly policy as other tools.

## What checks each development Mac

Run `just doctor` after setup changes or when a newly pulled branch will not start.
It checks Docker, uv, just, Node.js, pnpm, and the project's Python version without
changing the Mac. Only browser development is supported while native releases are paused.

## Monday repair review

The Codex schedule **Alethical Monday security repairs** was approved on
7 October 2026. It returns to the owning chat every Monday at 09:00 America/New_York
and checks Dependabot, malware alerts, code-scanning findings, secret-scanning
metadata, security workflow failures, package audits and runtime support deadlines.
It carries safe fixes through tests, independent review, the merge queue and live
acceptance, while respecting active work and keeping native publishing paused.
It reports completed repairs, failed protection or a real need for user input;
unchanged, non-actionable state stays quiet.

This local Codex schedule requires the Mac to be on and the app running. GitHub's
security updates, release checks and Monday machine scan do not depend on that Mac.
The scheduled agent uses the user's Codex allowance; the GitHub scans use standard
public-repository runners. The schedule does not authorize new paid services,
destructive access or data changes, real messages to readers, or native releases.
Keep the schedule prompt current through Codex's supported automation controls.

## What needs human judgment every 3 months

Review official release notes for Node.js, Python, PostgreSQL, Expo, React Native,
pnpm, uv, Docker, GitHub Actions, Vercel, Railway, Supabase, and the coding-agent
tools used on this repository. For each one:

1. Check its support end date and known security problems.
2. Check new features that could make builds, tests, worktrees, or releases faster.
3. Check related components the company now recommends or has replaced.
4. Remove a tool only when nothing still needs it.
5. Adopt a major change only after its real Alethical checks pass.
6. Record the decision and update the hidden review date at the top of this file.

The monthly job reports newer major versions as candidates. It fails only when this
3-month judgment is overdue, not whenever a vendor publishes something new.

## Current support baseline

| Part       | Alethical line | Supported through | Official source                                                     |
| ---------- | -------------- | ----------------- | ------------------------------------------------------------------- |
| Node.js    | 22             | 2027-04-30        | [Node.js releases](https://nodejs.org/en/about/previous-releases)   |
| Python     | 3.12           | 2028-10-31        | [Python versions](https://devguide.python.org/versions/)            |
| PostgreSQL | 17             | 2029-11-08        | [PostgreSQL policy](https://www.postgresql.org/support/versioning/) |

The monthly check starts failing 180 days before one of these dates. That leaves time
to test and release a replacement before support ends.

## Warnings outside the scanner feed and unfixed warnings

A known advisory that the scanner's feed does not carry, or that has no fixed
version, holds only changes that touch the affected package or its callers;
documentation and unrelated code release normally. The advisory has its own issue
with an owner and a free weekly GitHub Actions recheck for a fixed version.

This scope rule does not waive a scanner finding. Every reported finding still
blocks release unless its exact conditions meet a recorded exception or installed
repair below. Missing evidence and failed checks never count as an exception.
An explicitly scoped release hold remains until its stated conditions are met.

The [Pillow Arrow advisory](https://github.com/python-pillow/Pillow/security/advisories/GHSA-654x-cwwv-5j9c)
is tracked in [issue 2643](https://github.com/alethical-org/alethical/issues/2643).
The existing Monday technology-health workflow runs a separate free job that reads
the upstream repository's advisory API through `scripts/check_pillow_advisory.py`.
The read is signed with the job's GitHub token, or the saved local `gh` sign-in,
and refuses redirects. The credential can use GitHub’s
[current installation token format](https://github.blog/changelog/2026-10-02-stateless-github-app-installation-tokens-rolled-out/).
A transport or access error triggers one public retry at
the same publisher address. An unexpected advisory response fails validation. It runs independently of registry scan failures and timeouts. A published fix, changed advisory identity or affected range, missing fix
field, unreadable response or failed request fails the recheck. This upstream
check grants no runtime exception and does not suppress any scanner finding.
The one resolved state is a warning that names a single fixed release which the
Pillow version in `uv.lock` already reaches. Then the recheck passes, the release
check stops requiring the runtime proof below, and any scanner finding for Pillow
blocks release like any other. An unreadable or unclear answer keeps the proof
required.

The separate `pillow-runtime.yml` workflow reads production through a dedicated
`pillow-security-runtime` GitHub environment restricted to the `main` branch.
It always runs trusted main code, never code, commands, dependencies or artifacts
from a pull request. Its production-scoped Railway token is available only to the
fixed read step. Railway does not offer a read-only project token; the job uses it
only to read configuration and run a bounded package-and-source probe.

The probe reads variable names with values hidden, checks every active production
instance, and requires unchanged deployment identities before and after the check.
The saved evidence contains only security booleans, reviewed fingerprints, package
version, deployment identities and timestamps. A separate binding ties it to the
requesting GitHub run and attempt, or to a unique local request. Missing evidence,
changed commands, missing instances and provider failures fail the job. This
workflow supplies evidence; it does not itself grant an exception.

A merge to `main` starts an API deploy and a trusted check at the same moment.
While Railway reports a named rollout state (queued, waiting, building, deploying,
initializing or removing a deployment; created, initializing, restarting or
removing an instance), the check re-reads every 15 seconds for up to 10 minutes,
then runs the unchanged full proof. Saved settings and identities are checked on
every read, so a wrong setting fails at once even mid-rollout. Failed, crashed,
sleeping or unknown states fail at once, and a rollout that never settles fails
at the bound. Only a lost or refused connection to an instance is retried, once;
a wrong answer, bad exit, malformed message, certificate failure or timeout is not.

GitHub starts 2 to 4 copies of this workflow for 1 requesting check. A claim job
holding no production secret (`scripts/pillow_runtime_claim.py`) lets only the
first copy probe production; later copies finish without probing. Copies of 1
request have started 1,588 s apart, and a runner backlog can start hundreds of
newer runs before a claim job gets a runner, so the claim reads the run listing
page by page, 30 runs a page and at most 20 pages, until its own run is in view
and the listing reaches before the requesting check's attempt started, read from
GitHub's record of the attempt the label names; every copy starts after that. A
dispatched request has no such record and reads back 1 hour. A run still absent,
a listing that runs out first, or an unreadable attempt fails closed. The
requester waits for every
copy, fails if any copy did not succeed, and reads the proof only from the first.

The source guard distinguishes the single production renderer from 3 archived
media tools awaiting release on `codex/social-video-guides`. Their exact paths,
SHA-256 fingerprints and Pillow imports are recorded in
`scripts/pillow_source_guard.py`. They may be absent or match the reviewed files;
changed tools, new Pillow callers and production references to these offline tools
require review. The source review found ordinary PNG/JPEG reading, drawing,
resizing and saving, with no Arrow or alignment use. Their local execution
environments are not verified, and releasing their source does not authorize
running them. All other tracked Python files remain in the source scan.

## Recorded security exceptions

### orjson: no fixed release, reached only by the internal job runner

3 warnings name orjson 3.11.9 with no fixed release; every version through 3.13.0,
the newest, is affected, so upgrading cannot clear them:
[PYSEC-2026-4403](https://osv.dev/vulnerability/PYSEC-2026-4403) (`orjson.loads()`
can put a value under the wrong key when 2 keys share a hash),
[PYSEC-2026-4405](https://osv.dev/vulnerability/PYSEC-2026-4405) (`orjson.loads()`
reads freed memory when given a released `memoryview`) and
[PYSEC-2026-4406](https://osv.dev/vulnerability/PYSEC-2026-4406) (`orjson.dumps()`
can write past its buffer on nested arrays).

Our code never imports orjson. Its only user in `uv.lock` is oban 0.6.5, the job
runner behind `alethical/pipeline/oban.py`. In oban 0.6.5, `loads()` decodes Postgres
notification messages, which only our own database users can send, and always
receives text, never a `memoryview`; `dumps()` encodes job details, schedules and log
records that our own code builds. oban's own `oban start` command, which would make
the database driver decode every JSON column with orjson, is never used; the
`justfile` runs the pipeline through `python -m alethical.pipeline.oban`. No reader's request reaches either call, so the
first 2 warnings have no outside input to act on and the third can only meet data we
wrote.

`scripts/check_technology_health.py` skips exactly these 3 findings, with their
recorded aliases and an empty fix list, while `verify_orjson_exception` confirms
orjson 3.11.9 is the only locked orjson, oban 0.6.5 is its only user, and no file
under `alethical/` or `scripts/` (tests aside) imports it. The raw warnings stay in
the report. The exception ends, and the check fails again, on 10 January 2027, when a
fixed release is named, when either version changes, when another package depends on
orjson, or when our code imports it. Then upgrade to the fix, or re-review the
reachability above and record a new date.

### Pillow: reviewed production path outside the Arrow flaw

[GHSA-654x-cwwv-5j9c](https://github.com/python-pillow/Pillow/security/advisories/GHSA-654x-cwwv-5j9c)
(CVE-2026-114501) covers Pillow from 11.2.1 up to, but not including, 13.0.0:
upstream names 13.0.0 as the fixed release, and `uv.lock` holds 13.0.0. The
exception therefore no longer applies and the release check no longer asks for its
proof; the record below stays as the reviewed history of the production path.
[Issue 2643](https://github.com/alethical-org/alethical/issues/2643)
held the review, owned by Eugene. The exception covered only Pillow **13.0.0** on
the direct `alethical -> pillow` path in `uv.lock`, with the existing
`pillow>=13.0.0` requirement. It changes no Pillow code or package metadata.

The flaw exposes stale memory when an image is exported through Arrow under a
non-default alignment setting. The upstream reproduction does not require
`pyarrow`, so its absence alone does not establish safety. Alethical's production
renderer uses `Image.frombytes`, rectangle and text drawing, and `tobytes`, with
no Arrow export. The source guard pins that renderer, its direct test imports,
and the 2 service functions that call it.

The [trusted production read](https://github.com/alethical-org/alethical/actions/runs/39953428120)
verified no `PILLOW_ALIGNMENT` in saved service or shared
variables or the actual running app's environment, no installed or importable
`pyarrow`, Pillow 13.0.0, and matching deployed source. It identified the running
app's interpreter, working directory and relevant Python environment, covered
every active instance, and required stable deployment identities throughout the
read. Each release obtains fresh evidence from the trusted main-only workflow;
a saved successful check cannot clear a later request.

The checked fingerprints are:

| Boundary                                                                       | SHA-256                                                            |
| ------------------------------------------------------------------------------ | ------------------------------------------------------------------ |
| Canonical complete Pillow lock entry, including distribution hashes            | `2694a2f9055a37e8285bf6e1af4ff7fb575e01a541ca13be29d2b1a7bac45f59` |
| `alethical/pipeline/tv_ad_redaction.py`                                        | `33a2f50db0ddd2bda981a131a8e6d4d2c27e9b0ebfcd04f03d10201b32533e92` |
| `alethical/tests/test_tv_ad_review.py`                                         | `ef3c6e5e90db7e86289d32ddb82551fe097b681a51d5f315aa643d55e2734f44` |
| Canonical syntax of `prepare_copy` in `alethical/api/services/tv_ad_review.py` | `f8c331b1f9f341588fe4425f70e2ef8cbaed1a741931476fb45f1ae0248fc991` |
| Canonical syntax of `render_original_page` in that service                     | `5d96d518905a7c362c369b58086ded8afcee8f3b0ca8e271c4c049c3b89a7790` |

All tracked Python files, including root-level and documentation tools, remain
subject to the source scan. This finite source guard detects ordinary imports,
reflection, Arrow access and alignment changes; it is not a proof against
arbitrary generated, obfuscated, native or dependency code.

`scripts/check_technology_health.py --security-only`, used by the local push hook
and required `changes` job, calls `scripts/check_pillow_exception.py`. It verifies
candidate source, the direct upstream advisory and production proof bound to the
current GitHub run and attempt or unique local request. It reads up to 100 recent
proof runs in pages of 20, keeping each response within the transport size limit.
Runtime failures report only a fixed stage name: probe build, provider read,
state validation, instance probe or state stability. They never print provider
responses, exception details, variable names, commands or credentials.
Missing or stale evidence,
provider failures, changed variables, packages, callers, deployment commands or
advisory identity fail the check. A fixed release ends this exception and requires
the upgrade. The separate free weekly upstream job continues after the review issue
closes.

If the registry feed adds this finding, only the exact advisory or its known CVE
alias for Pillow 13.0.0 with an explicitly empty fixed-version list can meet the
exception, and only after all checks pass. The raw audit report remains visible.
Other findings, new aliases and missing or changed fix data still block release.

The website build tools use published node-forge 1.4.4 in both Expo consumers.
The [npm registry](https://registry.npmjs.org/node-forge) records publication at
2026-11-23 05:37:27 UTC, so the unchanged 7-day package gate admitted it on
2026-11-30 05:37:27 UTC. The release refuses
[multi-prime RSA private keys](https://github.com/advisories/GHSA-w73w-hhm4-q25p),
which earlier releases read as two-prime keys whose signatures leak a factor of
the modulus. It retains the 1.4.3 fixes for
[small-order Ed25519 keys](https://github.com/digitalbazaar/forge/security/advisories/GHSA-6889-vf6x-f3g5),
[HTTP whitespace parsing](https://github.com/digitalbazaar/forge/security/advisories/GHSA-6cv4-p8m7-4r25),
[TLS messages without a session](https://github.com/digitalbazaar/forge/security/advisories/GHSA-j8rw-jp99-435v) and
[unsupported TLS compression](https://github.com/digitalbazaar/forge/security/advisories/GHSA-w4xr-hqv8-ch44),
and the published 1.4.1 and 1.4.2 security fixes.

Keep the single nested signature validation repair from
[upstream pull request 1152](https://github.com/digitalbazaar/forge/pull/1152)
at `ceba34402e329f0365134f23fe19898756527d65`. The frozen install and
`check-node-forge-security.mjs` verify the patch binding and installed `rsa.js`
fingerprint plus the published Ed25519, HTTP and TLS file fingerprints in both
Expo consumers. The behavior checks exercise
ordinary and malformed signatures, PKCS#12 MAC forgery, PEM, modular inverse,
OID encoding, GCM, CBC, certificate stores, small-order Ed25519 keys, long HTTP
header/cookie whitespace, local TLS handshakes and multi-prime key refusal. Focused tests reverse each
new upstream guard and confirm its behavior check fails; the slow HTTP case
runs in a child process with a timeout. No node-forge finding
is removed from the registry audit. A failed installed repair or a new registry
finding still blocks release. The remaining build-tool upgrades are tracked in
[issue #2812](https://github.com/alethical-org/alethical/issues/2812).

The website's Expo file scanners use braces 3.0.3. Its
[deep-pattern advisory](https://github.com/advisories/GHSA-vfj7-8cjw-p6xm)
has no fixed release. A local repair stops patterns nested beyond 100 levels
before their shape can exhaust Node.js. The required security check reads the
exact saved patch, lockfile, and installed code, then tests the repaired braces
package reached from both Expo file scanners. Their current matching path does
not call braces, so the check also tests that real file matching still works.
The raw audit warning stays visible. A changed dependency path, version,
advisory, or repair stops release until reviewed. A fixed upstream version
should replace the local repair after compatibility checks pass.

Expo's app-config merging (`@expo/config`) uses deepmerge 4.3.1. Its
[prototype-poisoning advisory](https://github.com/advisories/GHSA-gcqx-w48m-w2h4)
has no fixed release. The flaw lets a merge copy a `__proto__` key and so
replace the returned object's prototype; it never changes the shared object
prototype. A local repair skips the `__proto__` key in both merge loops of every
shipped copy, the same treatment deepmerge gives a source `__proto__` key when
the target is a plain `{}` object. The required security check reads the exact
saved patch, lockfile, and installed code, then tests the copy `@expo/config`
loads: both poisoning cases leave the result's prototype alone, and ordinary deep
merging, list joining, and copying still work. The raw audit warning stays
visible. A changed dependency path, version, advisory, or repair stops release
until reviewed. A fixed upstream version should replace the local repair after
compatibility checks pass.

React Navigation's `query-string` uses decode-uri-component 0.5.0. Its
[repeated-scan advisory](https://github.com/advisories/GHSA-qr28-fpjm-wq7f)
is repaired by the exact `index.js` change from
[upstream commit fad01d6](https://github.com/SamVerschueren/decode-uri-component/commit/fad01d65b93bd3f2f0dc32dfd8d57a38b57bc608).
The fixed 0.5.1 package was published on 23 October 2026 at 12:48:46.830 UTC;
the unchanged 7-day guard permits it starting 30 October at that time. Until
that reviewed upgrade, the pinned 0.5.0 backport decodes each percent-encoded
run once and never scans decoded output again. The original algorithm made
4,099 full-input scans for a bounded 28,675-byte example; the repair makes 1.

Both the build-tool and always-required security checks verify the exact patch,
lock binding and installed source fingerprint, then exercise Unicode, malformed,
repeated, empty and valueless queries through React Navigation's actual
`query-string` copy. A child process counts full-input scans and bounds runtime
at 5 seconds. The raw audit warning remains visible; only the exact advisory,
package, version, range and reported dependency path can be classified as repaired
after these checks pass. Changed evidence, a new finding or failed installation
blocks release. Replace this temporary backport with 0.5.1 once its package age
and compatibility checks pass; never bypass the waiting period.

Expo's command-line tool, app-config and fingerprint tools use glob 14.0.6 and
minimatch 11.0.9, through 2 overrides in `pnpm-workspace.yaml`, because Expo
still asks for glob 13 and minimatch 10. glob 14.0.6, published on 12 November
2026, is the published fix for
[aborted walks that keep reading](https://github.com/advisories/GHSA-3g3m-2fjr-6pw4),
[ignore patterns without the expansion limit](https://github.com/advisories/GHSA-qxr8-q827-836c)
and [absolute ignores dropped under a braced root](https://github.com/advisories/GHSA-c6wh-w8c3-cv3g).
minimatch 11.0.9, published on 16 November 2026, is the published fix for
[pattern amplification](https://github.com/advisories/GHSA-g3hv-75wg-m249) and
[escape() output that matches more or less than its input](https://github.com/advisories/GHSA-c859-jr93-m5j4).
Expo calls only `glob`, `globSync`, `sync`, `globStream` and `Minimatch`
objects' `match`, `negate` and `pattern`, which both majors keep.
`check-glob-security.mjs` runs in the security check without any audit
classification. Through both minified glob bundles, which are the package's
main entries and what Expo loads, it requires an abort during the first
directory read to reject with no further reads, a 15-segment `**/..` ignore
pattern to stop at glob's 10,000-pattern limit within 3 seconds, an absolute
ignore to hold under a root folder named with braces, and the ordinary,
ignore-list, first-match-stream and paused-stream calls Expo makes to return
the expected files.

glob's minified bundles embed their own minimatch copy, whose `escape()`
predates the 11.0.8 fix; glob 14.0.7 embeds the same copy. glob calls that
`escape()` only on its own root path, with comments and negation turned off,
and nothing in the website's dependencies calls glob's exported `escape()`. The
registry audit reports packages, not bundled copies, so this copy produces no
warning. Replace glob when a release embeds minimatch 11.0.8 or later.

minimatch 11.0.10 fixes a
[shared-cache poisoning advisory](https://github.com/advisories/GHSA-3924-r96c-gp9w):
an own `__proto__` key in one caller's options became the prototype of the
cached matcher's options, so later callers with no options got its settings.
That release was published on 30 November 2026 at 19:39 UTC, and the unchanged
7-day gate admits it from 7 December at 19:39 UTC. Until that upgrade,
`patches/minimatch@11.0.9.patch` carries the exact code change from
[upstream commit 1c11986](https://github.com/isaacs/minimatch/commit/1c1198638b1df8fa0d688b55380bbfbe59fee908)
into both compiled modules: the cached options copy has no prototype, and a call
with no options takes its cache key from an empty object. The changed lines match
11.0.10 byte for byte. The glob bundles' embedded copy keys its cache by the
options' JSON text and copies them with a spread, so it is outside this advisory.
`check-minimatch-security.mjs` verifies the exact patch, lock binding and both
installed module fingerprints, and that Expo's fingerprint tool loads the same
copy. In bounded child processes, through both package modules, a
`{"__proto__":{"nocase":true}}` call must leave later calls case-sensitive,
`escape()` output must match only its literal input, including a leading `!` or
`#` and an escaped backslash followed by a brace group, a 15-segment `**/..`
pattern must stop at the limit, and ordinary patterns must still match. Through
both glob bundles the same hostile pattern must stop at glob's limit. The raw
audit warning stays visible; only the exact advisory, package, version, range
and reported dependency path can be classified as repaired after these checks
pass. Replace the backport with 11.0.10 once its package age and compatibility
checks pass; never bypass the waiting period.

react-native-svg's CSS helper uses css-select 5.2.2, which asks for css-what 6.
An override in `pnpm-workspace.yaml` installs css-what 8.1.0, the published fix for
[deeply nested selectors that overflow the parser](https://github.com/advisories/GHSA-2xp8-p559-r942),
[the same overflow when turning a parsed selector back into text](https://github.com/advisories/GHSA-9j36-46c5-8qff)
and [CSS delimiters re-emitted unescaped](https://github.com/advisories/GHSA-4x64-245j-54h4).
It was published on 2 December 2026 at 01:40 UTC, so the unchanged 7-day gate
admits it. The website does not ship this code: the web export's source maps list
no file from css-what, css-select or react-native-svg's CSS helper. css-what 8 is
an ES module only, so `check-css-what-security.mjs` runs in the security check
without any audit classification. It loads css-select through both its CommonJS
and ES module entries and requires ordinary selectors to match, a 20,000-level
nested selector to parse and print back unchanged, `a;b` to print as `a\;b`, and
`a{}` to be rejected. Remove the override once react-native-svg asks for a fixed
css-select.

Expo's development server and React Native's development tools use ws 8.23.1
and 7.5.14, the published fixes for
[unbounded automatic pong replies](https://github.com/advisories/GHSA-37g9-w4hg-h9qr).
The website's minifier is terser 5.51.4, which no longer copies an input source
map's `sourcesContent` into its output
([GHSA-6jpm-p5cq-9q44](https://github.com/advisories/GHSA-6jpm-p5cq-9q44)). The
Vercel token helper and Expo's process launcher use cross-spawn 7.1.1, the
published fix for 3 Windows command and argument injection advisories
([GHSA-ghv9-86vm-4v8m](https://github.com/advisories/GHSA-ghv9-86vm-4v8m),
[GHSA-m6qr-m48x-3xhh](https://github.com/advisories/GHSA-m6qr-m48x-3xhh),
[GHSA-w3gc-668g-rf8f](https://github.com/advisories/GHSA-w3gc-668g-rf8f)). Each
release clears the 7-day waiting period, and none has an audit exception.

The PDF reader uses pypdf 6.21.4, the published fix for 7 parser advisories
(CVE-2026-119203 through CVE-2026-119209). Python packages have no release-age
gate, so this is an ordinary lock upgrade; the campaign-finance report, notice,
refund, lobbyist and broadcast-file readers that import it keep passing their
tests. No audit exception exists for pypdf.

The jsdom CSS parser and PostCSS use source-map-js 1.2.2, the published fix for
its [section-offset advisory](https://github.com/advisories/GHSA-68fv-2mgg-jv7q).
The package was published on 30 September at 14:08:09 UTC and cleared the saved
7-day waiting period on 7 October at 14:08:09 UTC. The temporary 1.2.1 backport,
patch binding, and exact audit classification have been removed. Security scans
now reject any remaining affected source-map-js version without an exception.

The build-tool checks retain bounded child processes for invalid and excessive
offsets, combined offsets in nested maps, large valid maps, linear nested-source
reading, and ordinary CSS generation through both actual CSS consumers. These
behavior checks remain after replacing the local repair with the official release.

React Native's development tools use shell-quote 1.11.0, the published fix for
[command injection after a comment](https://github.com/ljharb/shell-quote/security/advisories/GHSA-pqg4-j6r4-53mv).
The release was published on 29 September 2026 at 02:34:24 UTC and clears the 7-day
waiting period. The build-tool checks load the actual development-tools dependency,
require rejection of all 4 line-break characters after a comment, and preserve
ordinary quoted arguments, literal punctuation and comments. Tests compare strings
and exceptions without executing generated shell commands. The security scan keeps
its normal failure behavior; no warning is waived.

Expo's compression package uses 1.8.2, the published fix for its
[early-disconnect memory leak](https://github.com/expressjs/compression/security/advisories/GHSA-vc2v-76pw-4v95).
That release clears the 7-day waiting period. Compatibility tests exercise the
actual Expo dependency on a private loopback server: an early client disconnect
must close its native gzip stream, and complete compressed responses must retain
their original text.

Python's HTTP helpers use multidict 6.9.1, the published fix for its
[items-view memory leak](https://github.com/advisories/GHSA-54p9-h82j-f925).
That release was published on 21 September and clears the saved package waiting
period. Focused tests use the installed native extension to require correct
union and subtraction results without retaining extra references to input
objects. This is a package upgrade, not an audit exception.

The image-size exception ended on 25 September 2026 when the security feed
reported a fixed release. Metro now uses image-size 2.0.3, published on
14 September, beyond the required 7-day wait. A small Metro patch reads each
image file into a buffer because version 2 no longer accepts filenames. The
build-tool checks exercise both Metro image-reading paths against a real PNG.

The retired exception covered version 1.2.1 only while no fix existed, through
Expo's build tooling only. It never covered the finished website. The automatic
check still rejects that old version when a patched release is reported.
The original evidence remains in
[`docs/verification/1493-build-tool-security/README.md`](../verification/1493-build-tool-security/README.md).
The fixes address [the JXL/HEIF parser advisory](https://github.com/advisories/GHSA-5p2g-fcmc-qvqq)
and [the ICNS parser advisory](https://github.com/advisories/GHSA-w3rx-r6r6-pgpr).

Run `python scripts/check_technology_health.py --security-only` for the same release
check locally. Run `python scripts/check_technology_health.py --online` for the
full monthly review. Both commands require the project's saved uv and pnpm versions.

## Review completed on 2026-08-15

- Expo 57 is worth adopting because it fixes Expo 56's memory problem and improves
  development speed; [issue #1553](https://github.com/alethical-org/alethical/issues/1553)
  owns the tested upgrade.
- Railway's command-line tool is now fixed at `5.41.2`; the old unversioned command
  could silently change the production deployment tool on any run.
- Ruff 0.16 remains deferred because it changes the active rules and reports hundreds
  of findings against code Ruff 0.15 accepts; that is a lint migration, not an update.
- Ty 0.0.72 passes the current database-code check and replaces 0.0.63 in local and
  automatic checks together.
- pnpm 11 and Vercel 59 are major candidates; test them after the Expo 57 work settles
  the frontend package family and before changing either production path.

### Picomatch repeated patterns in build tools

The [picomatch advisory](https://github.com/advisories/GHSA-fc5q-39xc-vjpf)
covers the copies that lint-staged, Expo and Jest resolve, with no fixed npm
release. Following the
[maintainer's recommendation to restrict patterns](https://github.com/micromatch/picomatch/pull/235#issuecomment-6315749381),
all build tools resolve one patched copy of 4.0.7. This avoids incomplete
patches on duplicate hoisted installations. The parser restricts the grammar of
repeated extended globs. Only distinct, nonempty, equal-width literal alternatives made of
ASCII letters, digits, spaces, underscores, periods and hyphens can repeat.
Other repeated groups throw before regex compilation. Ordinary directory and file
wildcards, braces and nonrepeating extended globs remain available. A future
build configuration needing more syntax must use an equivalent simpler pattern
or a reviewed upstream repair.

The audit still reports the upstream finding. The release check accepts only its
exact versions, affected paths and advisory range after a frozen install proves
the installed parser hash, patch hash and lockfile entry. The check inventories
every installed consumer, verifies the single package location, exercises Jest
and micromatch with normal file patterns, and fingerprints the complete advisory. A new published fix,
changed advisory or failed repair check blocks release.
