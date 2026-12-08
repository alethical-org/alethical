<!-- describes: alethical/api/routers/admin.py, alethical/api/routers/me.py, alethical/api/services/admin_access.py, alethical/api/services/admin_accounts.py, alethical/api/services/account_classification.py, apps/frontend/src/screens/redesign/AdminUsersScreen.tsx, apps/frontend/src/hooks/useAdminAccess.ts, apps/frontend/src/lib/adminUsers.ts, apps/frontend/src/lib/adminAccess.ts, apps/frontend/src/data/adminUsers.ts -->

# How private account visibility works

The **Users** page lists each current account from alethical.com and alethical.ai once. Later sign-ins do not create another entry.

## Opening `/admin/users`

Sign in, open the account menu, and choose **Users** under **Admin**. This works in the
desktop menu and the phone account sheet. The Admin group follows the password row and
comes before Sign out. Opening `/admin` also leads to `/admin/users`.
An administrator may open `/admin/users` directly or reload it.

These 9 email addresses are approved for administrator access:

- `angelzierden@gmail.com`
- `angel@alethical.com`
- `eug@alethical.com`
- `alethicaldev@gmail.com`
- `alexia@alethical.com`
- `joe@alethical.com`
- `afnetter@gmail.com`
- `joseph.fleishman@gmail.com`
- `ask@alethical.com`

Approval does not create an account or activate access. Each owner must sign up
and confirm their email, and their stable Supabase account identifier must be
added to the private server setting before administrator access works.

The server checks the signed account identifier, the current confirmed email,
and whether the account is still active. An email alias, editable profile field,
or a hidden menu entry cannot grant access.

The signed-in profile response (`GET /api/v1/me`) includes an optional `is_admin`
menu hint. The server derives it from the verified Supabase subject, the configured
administrator identifiers, and current database records for the exact confirmed
email and account eligibility. A boolean value lets the menu show or hide the
administrator entries immediately. If the field is absent or null, the browser
falls back to `GET /api/v1/admin/access`. A failed optional hint read returns null
without preventing ordinary sign-in.

The hint is held with the current signed-in profile, not in browser storage. It
does not authorize a private read: every account or metrics request separately
checks the sign-in token, fresh provider confirmation, and current account state.
Changing access can leave a menu entry visible until the profile is read again,
but the next private request uses the changed permission.

## Finding an account

**Signups** lists verified and unverified accounts, newest first, 25 per page. Each row
shows the email address, **Verified?** (Yes or No for that email), the original signup
method (Email or Google), signup date and time (CT), and the original platform.
**Not recorded** means the original method or platform is unknown.

Type or delete part of an email to search. Search ignores capitalization. **Search**
and Enter apply the typed text immediately. Clearing the field restores the full list.
Use **Previous** and **Next** when the results span several pages. **Refresh** reads
the current records and keeps the search. The time to its right shows the last
successful update in Central Time.

The summary gives the total number of included accounts and how many have an
unverified email. Each rolling period (7, 30, or 90 days) counts currently verified
accounts created within that period. A later verification can change a period’s
count. Search and pagination change only the signup list.

## Team accounts

Team accounts are excluded before counting, searching and pagination. Below the main
list, they appear once each under **Admins**, **Other team members**, or **Testing
accounts**, in that order. The Admins group includes people whose active, verified
identity grants them access to private admin pages. The exclusion list covers
the 9 approved administrator emails and these 5 other team emails:

- `elopinyoga@gmail.com`
- `elopinmisc@gmail.com`
- `eugenelopin@gmail.com`
- `adaonstoa@gmail.com`
- `rohan.mishra1997@gmail.com`

Configured team/test account identifiers are excluded too.

Same-mailbox aliases are excluded too: plus suffixes for known team addresses and
Gmail's dot and `googlemail.com` variants. Reserved fixture domains `example.com`,
`example.org`, `example.net`, and `test.invalid` are excluded. Other test accounts
can be identified by a known signup-test alias or their stable identifier in the
server's test exclusion setting. Other team aliases appear under **Other team members**.
A reader’s email can contain “test” and still belong to an ordinary reader.

If any identity belongs to the team, its entire linked Alethical account is
excluded from the main results and totals. These exclusion rules never grant
administrator access.

## What the dates and totals mean

The signup date is the earliest creation time from the current account’s Supabase
records. For identities linked to one account, the original method and site come
from that earliest identity. An account is verified once a linked record has a
confirmed email. Different accounts with similar addresses stay separate.

Deleted, anonymous, banned and deactivated accounts are omitted. Closing an account
can reduce a total. Neither a later sign-in nor adding a sign-in method replaces
the original signup site or method.

## Loading, access, and errors

A signed-out visitor sees an invitation to sign in. A signed-in person without
permission sees restricted access. Loading shows progress text. A failed read
offers **Retry**, rather than inventing a zero. An empty list distinguishes no
included accounts from no matches. If a previously available results page becomes
empty after account changes, **First page** returns to current results.

Signing out or switching accounts immediately removes visible private results,
including the excluded-account list, and cancels pending reads. Searches and account
results stay in the open page's memory; they are not saved in addresses, browser
storage, or shared caches.
Public HTML contains only the page title and description. Search engines are told
not to list `/admin/users`. Admin page visits are excluded from Vercel analytics,
and the direct page shell omits the Cloudflare measurement script.

## Server setup and removal

`ALETHICAL_ADMIN_ACCOUNT_IDS` is a server-only comma-separated list of approved,
confirmed Supabase account identifiers. Only existing accounts can be listed;
approving an email does not add an identifier automatically. An absent or malformed
list grants no access.
`ALETHICAL_TEST_ACCOUNT_IDS` adds test exclusions; the existing
`TRAFFIC_EXCLUDED_ACCOUNT_IDS` remains part of the exclusion list. None of these
settings belongs in a public `EXPO_PUBLIC_` variable.

Removing an identifier revokes administrator access on the next private request.
Removing the entire admin setting disables this feature without deleting data.
Restoring its saved value reverses that configuration change. Every private API
response, including access refusals and errors, carries `private, no-store`.

The same confirmed administrator access permits removing comments and replies
beside individual editorial pieces. It does not permit rewriting another reader's
words. Only `ask@alethical.com` receives comment alerts; approving that mailbox
does not create its account. The complete behavior and current activation state
are in [editorial-comments-guide.md](editorial-comments-guide.md).
