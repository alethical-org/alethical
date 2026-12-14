# Policy ads local testing

<!-- describes: scripts/policy_ads_local_server.py, scripts/policy_ads_local_test_data.py, scripts/policy_ads_local_api_checks.py -->

This guide sets up a private copy of the policy ads system on 1 computer, so anyone can
sign in as a buyer, an Alethical admin, a candidate's profile owner or a stranger and
try every step: send a request, review it, run it on a bill or profile page, suspend
and replace it. Nothing here reaches production. The rules the system follows are in
[policy-ads-system-design.md](../architecture/policy-ads-system-design.md).

Three scripts do the work:

| Script | What it does |
| --- | --- |
| `scripts/policy_ads_local_test_data.py` | Builds the test database and fills it with test people and ads in every state |
| `scripts/policy_ads_local_server.py` | Runs the real backend on that database, with fixed test sign-ins instead of real accounts |
| `scripts/policy_ads_local_api_checks.py` | Runs the end-to-end checks against the running backend and prints PASS or FAIL for each |

## What you need

- The local Postgres from `just up` (port 54329). The scripts create and use only their
  own database, `alethical_policy_ads_e2e`; they refuse any other database name, any
  computer other than this one, and `ALETHICAL_DATABASE_TARGET=production`.
- `ffmpeg`, so the test videos are real files a browser can play.
- An internet connection the first time you fill the database: the bill
  HF 5162 (`94-2026-HF5162`, the 10% credit card rate cap) is copied from Alethical's
  public API, read only.

## 1. Build and fill the test database

Stop the test backend first if it is running, then:

```bash
uv run python scripts/policy_ads_local_test_data.py
```

It deletes and recreates `alethical_policy_ads_e2e`, brings it to the latest database
layout, loads the usual sample data, copies HF 5162, and adds test records whose names
start with "E2E test": 1 legislator (`/legislators/e2e-test-legislator`), 1 candidate,
and 1 account per test sign-in, each with a confirmed sign-in email so the candidate
owner can manage the candidate's profile. It then files requests through the real API so
each state exists: running bill videos (with and without captions, paid and unpaid), a
text-only video ad, written positions (published on approval with no run dates or
payment, with and without an organization, 1 citing the Revisor's bill page, 1 sent back
for a file-transfer link), a legislator profile video and 2 text-only legislator
profile ads (1 tied to the bill, 1 not), a candidate profile video, a print request, a
declined request, a suspended ad with its running replacement, a scheduled ad, an ended
ad, requests waiting for review, the legislator's own 3 positions and video added by an
admin, and the candidate owner's own 3 positions. On both profiles 2 of the 3 positions
share the issue "E2E test Consumer credit". Buyer A owns almost all of them and buyer B
owns 1. Run it again any time to
start over; uploaded test files live in `.tmp/policy-ads-e2e-files/` and are replaced
too.

## 2. Start the test backend

```bash
uv run python scripts/policy_ads_local_server.py              # http://127.0.0.1:8765
uv run python scripts/policy_ads_local_server.py --port 8770  # another port
```

It is the normal backend with these differences: sign-in accepts only the test tokens
below, uploaded files are kept on this computer and served from `/e2e-files/` (only
files the folder holds, looked up by their stored names, never through a link), and
email, background refresh jobs, AI calls and error reporting are switched off. The web
apps on ports 19006, 8081, 8082 and 5174 may call it from a browser. Stop it with
Ctrl+C.

`scripts/tests/test_policy_ads_local_server.py` checks those file limits without a
database or server, and CI runs it on every change.

### A second, separate copy

When one tester is using the test data, a second tester runs a separate copy so neither
changes what the other sees. Give both the build script and the backend the same
database name, ending in `_` plus letters or digits, its own file folder and its own
port:

```bash
export POLICY_ADS_E2E_DATABASE=alethical_policy_ads_e2e_second
export POLICY_ADS_E2E_FILES_DIR="$PWD/.tmp/policy-ads-e2e-files-second"
uv run python scripts/policy_ads_local_test_data.py
uv run python scripts/policy_ads_local_server.py --port 8770
```

Any other database name is refused. Keep the build script, the backend and the checks on
the same database and file folder; a backend reading a different folder from the one the
build script wrote to answers 503 for every video.

## 3. Sign in as a role

Send a token as `Authorization: Bearer <token>`. No token means signed out.

| Token | Who it is |
| --- | --- |
| `e2e-buyer-a` | Alethical.AI customer who owns most test requests |
| `e2e-buyer-b` | Alethical.AI customer who owns 1 test request |
| `e2e-admin` | Alethical admin: Alethical.AI access and the staff review routes |
| `e2e-candidate-owner` | Signed-in owner of the test candidate's profile |
| `e2e-stranger` | Signed in, with no Alethical.AI access and nothing to own |

Any other token gets 401. These names are listed in `.env.example` for reference only:
no deployment reads them, and they work only inside this test backend.

```bash
curl -H "Authorization: Bearer e2e-buyer-a" http://127.0.0.1:8765/api/v1/finance/policy-ads/requests
curl http://127.0.0.1:8765/api/v1/bills/94-2026-HF5162/policy-ads
```

## 4. Run the end-to-end checks

With the test backend running:

```bash
uv run python scripts/policy_ads_local_api_checks.py
uv run python scripts/policy_ads_local_api_checks.py --base http://127.0.0.1:8770
```

Each line is PASS or FAIL with a short reason; the script exits with an error when any
check fails. It covers every request type, the privacy of the buyer's email and
"Another way to reach you" across every public response, buyer B being unable to see
buyer A's requests or files, buyers being unable to upload files, approve, request changes, decline and suspend, preparing a
video ad with and without a video, edits before and after an ad starts, suspend and
replace, written positions with a Revisor link and with a file-transfer link (and with
no placement record and no run dates), a payer
named "Example.com Inc", view counts, posting to legislator and candidate profiles, the
test file address refusing `..`, absolute paths and unknown files, and 401 for signed-out
calls to private routes. The output names checks, status codes, counts and record ids
only, never a test sign-in, email, contact line or file link. The checks add their own requests (marked
"E2E check") and suspend the ones still running when they finish, so public pages show
only the seeded ads. Fill the database again for a clean start.

### The browser checks

8 Playwright checks in `apps/frontend/e2e/` run against the test backend and freshly
filled test data, with no further setup: `policy-ads-contact`, `policy-ads-counts`,
`policy-ads-legislator-office-card`, `policy-ads-playback`, `policy-ads-player`,
`policy-ads-profile-late-sections`, `policy-ads-profile-return` and
`policy-ads-section-links`. They are skipped unless `POLICY_ADS_E2E=1`, and the GitHub
checks do not set it. Fill the database, start the test backend and the Alethical.com
web app (section 5), then from `apps/frontend`:

```bash
POLICY_ADS_E2E=1 E2E_BASE_URL=http://localhost:19006 \
  pnpm exec playwright test e2e/policy-ads-contact.spec.ts --project=chromium --workers=1
```

Name another check file, or several, in place of the contact one. Start each round of
browser and API checks from freshly filled data.

## 5. Point a web app at the test backend

Both apps keep their sign-in in the browser's storage. Saving a test session there
signs the app in as that role; nothing is sent to the real sign-in service, because the
saved session does not expire.

### Alethical.com (`apps/frontend`)

Start it with the test backend's address and no sign-in service address:

```bash
cd apps/frontend
EXPO_PUBLIC_API_URL=http://127.0.0.1:8765 EXPO_PUBLIC_SUPABASE_URL= pnpm run web
```

Open http://localhost:19006, open the browser's developer console and run, choosing the
token:

```js
const token = 'e2e-candidate-owner';
const later = Math.floor(Date.now() / 1000) + 315360000;
localStorage.setItem('sb-localhost-auth-token', JSON.stringify({
  access_token: token, refresh_token: 'e2e-local', token_type: 'bearer',
  expires_in: 315360000, expires_at: later,
  user: { id: token, aud: 'authenticated', role: 'authenticated', email: `${token}@example.com`,
          app_metadata: {}, user_metadata: {}, created_at: new Date().toISOString() },
}));
location.reload();
```

The storage name is `sb-<first part of the sign-in service's address>-auth-token`; with
no address set it is `sb-localhost-auth-token`. To sign out, remove that entry and
reload. The test bill is at http://localhost:19006/bills/94-2026-HF5162.

### Alethical.AI (`apps/alethical-ai`)

The app needs a sign-in service address and key to start, but with a saved session it
never calls them, so placeholders work:

```bash
cd apps/alethical-ai
VITE_SUPABASE_URL=http://localhost:54321 VITE_SUPABASE_PUBLISHABLE_KEY=local-test-placeholder \
VITE_API_BASE_URL=http://127.0.0.1:8765 VITE_FINANCE_SCREENS=on pnpm run dev
```

Open http://localhost:5174 and run the same console code with the storage name
`alethical-finance-auth` in place of `sb-localhost-auth-token`, using `e2e-buyer-a`,
`e2e-buyer-b` or `e2e-admin` (the backend refuses the other roles Alethical.AI access). After the reload, http://localhost:5174/home shows the signed-in
dashboard.

## 6. Delete the test data

Stop the test backend, then:

```bash
psql -h localhost -p 54329 -U alethical -d postgres -c 'DROP DATABASE IF EXISTS alethical_policy_ads_e2e WITH (FORCE)'
rm -rf .tmp/policy-ads-e2e-files
```

Remove the saved test session from each browser the same way as signing out.
