<!-- describes: alethical/db/models.py, alethical/api/auth.py, alethical/api/routers/me.py, alethical/api/routers/contact.py, alethical/api/services/auth.py, alethical/api/services/contact.py, alethical/api/services/candidate_claims.py, alethical/api/services/candidate_claim_events.py, alethical/api/services/candidate_claim_email.py, alethical/alembic/versions/0068_profile_claim_review.py, alethical/alembic/versions/0070_tv_ad_records.py, alethical/api/routers/tv_ads.py, alethical/api/services/tv_ad_review.py, alethical/pipeline/fcc_expense_links.py, alethical/api/services/representative_lookup.py, alethical/logging.py, alethical/monitoring.py, apps/frontend/src/screens/LegalScreens.tsx, apps/frontend/src/lib/legalContent.ts -->

# What we keep about readers, and for how long

**Net.** The bills are public. The people reading them are not. This says exactly what
Alethical stores about a reader, why each piece exists, how long we keep it, and what
happens when someone asks us to delete their account. It also says the thing that is not
true yet: there is no way for a reader to delete an account, so we do it by hand. The
published Privacy Policy was brought in line with this document on 14 August 2026 (§7).

**Why this doc exists.** Google sign-in went live on 5 August 2026. Before that, an
account was a thing we had designed but almost nobody had. Now real people have real
accounts with real data attached, and "we never wrote it down" stops being a small
omission. [`docs/philosophy.md`](../philosophy.md) principle 4 (_say only what we can
do_) applies to what we say about ourselves, not only to what we say about bills.

**What this is.** A decision record. It settles what the policy _is_, so the work it
implies can be scoped honestly. It is not a build spec and it ships no code.

**Where it sits.** In `product-onboarding/` rather than `operations/`, because
[`docs/folder-structure.md`](../folder-structure.md) says to pick the folder by the
question the doc answers. This answers _what does the product keep about the people who
read it, and what do we promise them_ — a product commitment, read by whoever builds
account deletion and whoever next edits the public Privacy Policy. It is not a runbook
for operating the service.

**Everything below was checked against the code and against production**, not written
from memory. The production numbers are a read-only census taken on 5 August 2026: row
counts only, no email address, no message text, no name.

---

## 1. What we actually have

Five accounts exist in production. One of them is a leftover test account
(`@example.com`, created through the local development sign-in path); four are real
people. The oldest account was created on 29 March 2026. The oldest typed question is
129 days old. Nothing we hold is old enough for any retention rule below to have expired
yet, which makes this the cheapest possible moment to adopt one.

**The work this document implies** is filed and on the board, so nothing here sits as a
recommendation with no owner:
[#1040](https://github.com/alethical-org/alethical/issues/1040) (build deletion) ·
[#1041](https://github.com/alethical-org/alethical/issues/1041) (fix the public Privacy
Policy, now done) · [#1042](https://github.com/alethical-org/alethical/issues/1042) (drop the nine
dead columns) · [#1043](https://github.com/alethical-org/alethical/issues/1043) (the
unwired "active" switch) ·
[#1045](https://github.com/alethical-org/alethical/issues/1045) (give the identity-link
timestamps honest names) · [#1046](https://github.com/alethical-org/alethical/issues/1046) (make production
logs readable, now built) · [#1047](https://github.com/alethical-org/alethical/issues/1047) (backup retention
and the leftover test account).

| What it is, in plain words                                                           | Where it lives            | Rows in production                               |
| ------------------------------------------------------------------------------------ | ------------------------- | ------------------------------------------------ |
| An account — a name, and an email address once the sign-in service has confirmed one | `user_account`            | 5                                                |
| The link between that account and Google                                             | `auth_identity`           | 5 (4 Google, 1 test)                             |
| A saved home address                                                                 | `saved_place`             | **0**                                            |
| Bills someone chose to follow                                                        | `tracked_bill`            | 4                                                |
| Whether someone wants email alerts                                                   | `notification_preference` | 1                                                |
| A queued "this bill moved" alert                                                     | `notification_event`      | **0**                                            |
| A conversation about one bill                                                        | `chat_session`            | 37                                               |
| The messages in those conversations                                                  | `chat_message`            | 82, of which **41 are questions a reader typed** |

The two zeroes matter as much as the numbers. No reader has ever saved an address,
because nothing in the app can save one (§2.3). No alert has ever been queued, because
the job that queues them is not wired into anything yet (§2.5).

---

## 2. Every category, one at a time

### 2.1 The account itself

**What it holds.** A display name, a switch marked "active", the moment Alethical first
created its local account record, the most recent time it gained a new sign-in method,
the last time the reader opened their tracked-bills page, and, only once the sign-in
service has confirmed it, an email address.

The local creation time records first authenticated use, not signup. The private Site Metrics
total uses current Supabase records and returns a count only. The private leadership page also
groups surviving accounts by Supabase's original signup time. Both include unconfirmed accounts;
deleted, deactivated, banned, anonymous, team, and test accounts are excluded. Linked sign-in
records count as 1 account. Deleting an account reduces the current total and any private
signup-period total it once contributed to.

**Why "only once confirmed".** `user_account.primary_email` is the address one sign-in
method uses to find and join an account another sign-in method already made, so it is a
key, not a contact detail. Since [#1039](https://github.com/alethical-org/alethical/issues/1039)
nothing writes an unconfirmed address there, in either direction: an unconfirmed sign-in
cannot use it to reach an existing account, and cannot reserve it so that the person who
does own the address later joins _theirs_. Alethical reads confirmation from Supabase's
trusted user record, not from the sign-in token or a profile field the signed-in person can
edit ([#1466](https://github.com/alethical-org/alethical/issues/1466)). An account created
from an unconfirmed sign-in has no main email; the address that sign-in claimed sits on the
Google-link row (`auth_identity.email`) instead, where it is not a key and opens nothing.

**Where the name comes from.** Nobody types it. When someone signs in for the first
time we take the part of their email address before the `@` and use that as their
display name (`alethical/api/auth.py`). So a reader who has never given us a name still
has one on file, and it is a slice of their email address. That is worth knowing before
we ever show a display name to anyone but its owner.

Editorial comments use a separate reader-chosen public name. That field starts
empty and never inherits this internal display name or any part of an email.
Changing it updates the name shown beside past comments and replies (§2.9).

**The "active" switch works** ([#1043](https://github.com/alethical-org/alethical/issues/1043)):
`user_account.is_active` is enforced everywhere an account acts. The risk #1043 closed:
a switch that exists, defaults to on, and is checked nowhere reads as a way to lock
somebody out and is not one — the worst kind of dead code, because it fails exactly
when someone finally reaches for it.

Turning it off shuts the account out of everything that is _theirs_ — their followed
bills, their conversations, their saved places — with a clear "this account has been
deactivated" rather than a vague "please sign in", so nobody signs in again wondering why
it did not work. The shut-out happens _before_ anything is written, so a locked account
cannot leave rows behind on its way out, and signing in a second way with the same email
address cannot be used to walk back in.

**It does not shut them out of the public record.** Bill pages and the rest of the
public archive still load for someone whose account is locked, exactly as they load for
someone who never signed in. Locking an account is about the account; the legislative
record is public, and making it unreadable to a person we locked out would be the
opposite of the point of this product.
Turning it off is still a database edit — there is no screen for it, and #1043
deliberately did not add one. The decision was to make the switch behave as labelled,
not to build a lockout console; who may flip it and where that gets recorded are
questions for [#1040](https://github.com/alethical-org/alethical/issues/1040), which
builds account deletion.

All 6 accounts in production are active, and none has ever been set inactive (checked
6 August 2026). That is 6, not the 5 in §1: the census there is dated 5 August 2026 and
is left as the snapshot it says it is, but one account has been added since, so read §1
as history rather than as today's numbers.

**The 2 identity-link timestamps now say what they record.**
`user_account.last_identity_linked_at` records when the account most recently gained a
sign-in identity, and `auth_identity.linked_at` records when that identity was attached.
Both are set in the same provisioning step and stay unchanged on ordinary sign-ins and
requests. Alethical does not record login events. [Issue
#991](https://github.com/alethical-org/alethical/issues/991) owns that work only if a
real screen, report, or security feature later needs it.

The rename kept every existing value exactly. That creates 1 known limit: values written
before [#990](https://github.com/alethical-org/alethical/pull/990) merged on 5 August 2026
may be the time of the last authenticated request under the old behaviour, not the true
time the identity was linked. The original link time cannot be reconstructed. No product
feature reads either field today, so old rows remain an explicitly limited historical
record rather than being cleared or presented as exact.

**Retention: as long as the account exists.** This row _is_ the account — everything else
a reader has hangs off it — so it lasts exactly as long as the account does. Note that an
account with no email address on it can still be signed into perfectly well: a repeat
sign-in is matched on the Google-link row, which never looks at the email.

### 2.2 The link to Google

**What it holds.** Which sign-in service was used, the permanent id that service gave
us for this person, their email address as that service reported it, when the identity
was linked, and when the address was confirmed. The pre-5 August 2026 limit on old link
dates is recorded in §2.1.

**Why it is a separate table from the account.** So we can change how people sign in
without rewriting the product. Today it is Google through Supabase; if that ever
changes, the swap happens in this one table and `tracked_bill`, `chat_session` and
everything else keep pointing at the same account. That separation is not decoration —
it is what makes the deletion rules in §6 tractable, because "unlink this person from
Google" and "delete what this person did" are two different operations on two different
tables.

**Retention: as long as the account exists.** Delete the row and the person can still
sign in with Google; they just get a brand-new empty account and their old one is
orphaned forever. So this row lives and dies with the account, never separately.

### 2.3 A saved home address — designed, never built

**What the table can hold.** A label ("Home"), the address as typed, a city, a state, a
postal code, a latitude and longitude, and which House and Senate district the address
falls in.

**What is actually reachable.** The API can create and edit a saved place with a label,
address, city and state (`alethical/api/routers/me.py`). It has never once been able to
store the postal code, the coordinates, or the districts — those five columns have no
write path at all. And the app has no button that calls the create endpoint; the Account
screen only reads the list. So the whole feature is a read path over an empty table.
**Zero saved places exist in production, and zero ever have.**

**Retention: not applicable, because we hold none.** If the feature ships, an address is
the most sensitive thing we would ever store, and the rule should be written before the
first row is written, not after. The proposal is in §5.

**The five unreachable columns should be dropped, not given a retention rule** ([#1042](https://github.com/alethical-org/alethical/issues/1042)). The
best retention policy for a home address we cannot save is to not have a column for it.

### 2.4 Bills someone chose to follow

**What it holds.** Which account, which bill, whether they want alerts, and a free-text
note.

**The note is the sharp edge.** Everything else here is a choice from a public list. The
note is a box a person can type anything into, attached to a named bill, and it is the
one thing in this category that is not simply "a public record, selected." Nothing in
the app currently offers a note field, and no note exists in production, but the API
accepts one.

**Retention: as long as the account exists.** Deleting someone's followed bills while
their account lives would break the feature they signed in for. Notes inherit the
treatment of typed text in §5.

### 2.5 Whether someone wants alerts

**What it holds.** A channel (email or push), a frequency (immediately, daily, weekly,
or off), and an on/off switch. One row exists in production.

**Retention: as long as the account exists.** It is a setting. Losing it means silently
changing what someone asked for.

### 2.6 Queued alerts

**What it holds.** A record that a bill someone follows changed status, with the old and
new status and whether it was sent.

**Nothing generates these.** The function that writes them
(`alethical/api/services/notifications.py`) is not called from anywhere outside its own
tests, and the job that would email them does not exist
([#36](https://github.com/alethical-org/alethical/issues/36)). Zero rows in production.

**Retention when they start being written: 90 days after sending.** An alert is a
delivery receipt. Once it is sent, the only thing it is good for is answering "did you
email me about this?" — and three months is longer than anyone asks. Unsent rows stay
until sent or until the account is deleted.

### 2.7 Conversations about a bill

**What it holds.** A conversation is a `chat_session` with a title, the bill it is
about, and a running list of `chat_message` rows. Each message has a role (reader or
assistant) and its full text. The assistant's messages also carry the passages they
cited.

**The title is generated, not typed.** All 37 titles in production read
`"HF 1234 analysis"` — the bill's identifier plus one word. The screen that built them
that way was the pre-redesign bill page, deleted as unreachable in
[#1067](https://github.com/alethical-org/alethical/issues/1067); no shipped surface
starts a bill conversation today, so no new titles are being written. `ChatSessionScreen`
still takes a title from its route params, but nothing reachable navigates to it. A
title is safe to show; a message is not.

**Three columns here are dead.** `chat_session.retrieval_profile` is empty on all 37
rows and read by nothing. `chat_message.model_name`, `input_tokens` and `output_tokens`
are set on none of the 82 rows and read by nothing. See §8 and [#1042](https://github.com/alethical-org/alethical/issues/1042).

**41 messages in production are text a reader typed.** This is the most sensitive thing
we hold, and §5 is about it.

### 2.8 A Contact us message

**What it holds.** The name and phone number a person chooses to provide, their email
address, subject, and full message.

**Where it goes.** Resend receives the fields to deliver 1 copy to Alethical's Google
Workspace inbox and 1 copy to the sender. The Alethical app does not write the form into
its database or logs. Resend and Google Workspace keep their delivery and mailbox copies
under their own service terms; deleting an Alethical account does not delete those emails.

**Retention.** The Alethical inbox copy stays only as long as it is needed to answer and
keep the support record. The sender controls their copy. Resend's
[privacy policy](https://resend.com/legal/privacy-policy) says it keeps personal data only
as long as needed for its service and legal duties; its current plan terms, not this code,
control the provider copy.

### 2.9 Public editorial comments and comment emails

**What it holds.** A chosen public name, comment and reply text, article and reply
identifiers, posted and latest edited dates, and the account that owns each
contribution. Anyone can read the published name and text. Public responses also
carry an opaque author identifier so the interface can identify an owner's
contributions; they never include the email or Supabase sign-in identifier.

The account has an independent direct-reply email choice and an update choice for
each article. Retry receipts hold a request key, article, contribution identifier
and payload fingerprint, not a second copy of the words. Private stop links store
only a token digest, account, article and choice. These account-owned records last
while the account exists and are deleted with it.

**Public text remains until removed.** Readers can edit or delete their own
contributions, and confirmed administrators can remove any contribution. Deletion
erases its text and hides its public identity, while retaining the private owner
link for permission and retry checks. Account deletion also clears that owner
link on every contribution through a database trigger. Structural rows and dates remain so
other readers' replies stay connected. Empty placeholders are hidden. The chosen
name disappears with the profile on account deletion. There is no automatic age
limit for public comments; §5's private-question rules do not apply to them.

**Email delivery.** Saved delivery records contain the event, contribution,
recipient account or administrator destination, attempts and outcome. A prepared
message temporarily holds the destination, public names, article title, direct
link and private stop links, never the comment text. Terminal outcomes clear this
payload. Messages are first prepared from current information and then kept stable
for duplicate protection. No retry is made once the 23-hour retry window has
elapsed; the next eligible drain clears the payload. Disabled delivery or an
unavailable worker can leave a prepared payload pending. Account deletion removes reader deliveries;
administrator delivery records can remain with the actor link cleared. A later
drain cancels a pending delivery for an erased contribution and clears its payload.

Resend receives the email to deliver it. Administrator alerts reach only
`ask@alethical.com` in Google Workspace. Already delivered copies are controlled
by the recipient and provider, and cannot be recalled when a comment is removed.
Public-name changes, deletion and removal do not themselves send mail.
The exact choices and copy are in
[editorial-comments-guide.md](editorial-comments-guide.md).

### 2.10 Candidate profile claims and campaign statements

A profile claim requests campaign access to a candidate profile. The selected role,
supporting public link and explanation are private evidence, available to the
requesting account and eligible administrators. Review notes are also private.
An approved campaign statement is public and remains separate from official records.
There is 1 administrator role; administrator accounts cannot claim candidate profiles.

| Stored record | Contents and lifetime |
| --- | --- |
| `candidate_claim` | Requesting account, candidate, status, private evidence and review note, reviewing account reference, dates and version; retained while the requesting account exists |
| `candidate_claim_event` | Submitted, resubmitted, withdrawn, given up, approved, rejected and revoked events, each with its own evidence, review note, public candidate snapshot, actor reference, saved version and date; retained with the claim |
| `candidate_statement` | Currently published campaign statement; removal, giving up, revocation or requesting-account deletion removes it; public reads also hide it when its owner is inactive or an administrator |
| `candidate_statement_revision` | Private published and removed statement versions; retained with the claim after public removal |
| `candidate_statement_report` | Private report reason and the statement text and version reported; retained with the claim, including after resolution |
| `candidate_claim_email_delivery` | Event and recipient account identifiers, recipient kind, attempt dates/count, provider receipt and delivery state; retained with the claim, or removed earlier if the recipient account is deleted |

Withdrawal, rejection, giving up, revocation and the election ending do not erase
private claim history. No automatic age limit is applied to these records. These
purpose-specific lifetimes govern profile claim evidence and campaign statements;
§5 governs private bill questions and notes. Legacy history is not reconstructed.

**Prepared email content is temporary.** Queued deliveries initially store account
identifiers, not email addresses. Before delivery, current confirmed recipient
addresses are resolved. The prepared message holds that address and the candidate,
office, voting area, election and private destination link. Administrator decision
messages also hold the decision, reviewer name or account identifier, and saved
time. Private supporting links, explanations, review notes and statement reports
never enter the email. The 8 message variants notify administrators about submitted
and resubmitted requests, and notify the applicant and other administrators
separately about approval, rejection and revocation.

Prepared content is cleared on sent, cancelled, failed or uncertain delivery states.
Retry attempts keep the same prepared message and provider key; an uncertain send
cannot retry beyond 23 hours. Expiry cleanup occurs when the sender next processes
the delivery. A disabled or unavailable sender can leave other prepared messages
waiting, but does not delay the account-deletion rules that follow.

**Requesting-account deletion removes the claim and its dependent records.** The
published statement, private revisions, reports, events and all deliveries for those
events are deleted with it. Recipient-account deletion also deletes that recipient's
deliveries. Official candidate, election, person, service and research records remain.

**Reviewing-administrator deletion clears copied identity immediately.** Retained
claims and events lose the reviewing account reference. A database trigger also
clears prepared administrator-decision messages containing that reviewer, even when
sending is turned off. A message never attempted returns to pending and can be
prepared again with “an administrator”. An attempted message is cancelled, keeping
its attempt and duplicate-prevention information; its content is not changed and
retried under the same provider key. A sender returning from an in-flight request
respects that cancellation instead of restoring the cleared content.

These rules run when Alethical's local account row is deleted. They do not make
Supabase account removal automatically delete the local account, or provide an
account-deletion button. The manual deletion limits in §7 still apply. An email
already handed to Resend cannot be recalled; delivered copies remain with recipients
and the provider under their own terms.

The profile actions and notifications are described in
[find-my-candidates-guide.md](find-my-candidates-guide.md).

---

### 2.11 Restricted political mail demo

The no-login demo stores private originals and feedback. Its upload tables are
`mail_upload_invitation`, `mail_upload_session`, `mail_upload_submission`,
`mail_upload_image` and `mail_upload_quota`. They hold credential digests, tab and
submission identifiers, timestamps, the Yes/No reaction, optional message, file
hashes and storage references, and quota counters. No account or party affiliation
is inferred. Anonymous sessions are not verified distinct contributors.

Supabase holds these rows and a private original copy; a separate private
Cloudflare R2 bucket holds the verified backup. Originals preserve all bytes,
including any recipient address, barcode or photo metadata. Neither copy is part
of the permanent public-source archive. Only the existing administrator access
can inspect submitted originals; campaigns and the public receive no submissions.
The approved uploader copy is “Your photos and comments stay private”.

`mail_upload_analysis` additionally holds private machine-read text, disclosure crop
coordinates, quality warnings and sourced identity evidence. It follows the same
access and retention boundary as its submission. Local reading sends no photo or
text to an outside OCR service.

There is no automatic expiry or purge for these records or objects in this build.
Session/invitation expiry and revocation stop access, not retention. Account deletion
does not erase these anonymous records. Supabase's database backups exclude Storage
objects; full recovery needs the database and file copies. A future deletion rule
must cover both buckets, unfinished/replaced images, database rows and retained
backups; no period is approved here. Real mail collection and private analysis are authorized. Synthetic images remain
useful for controlled verification, but are not a restriction on real uploads. [Political mail upload](../operations/political-mail-upload.md) owns
current storage, access and operating checks.

## 3. Given, generated, or just written down

The distinction between deliberate input, generated content and incidental records
helps explain what readers expect Alethical to retain or delete.

**Given deliberately.** Bills someone chose to follow. Their alert settings. A note on a
bill. A chosen public name, published comments and replies, and comment email
choices. Candidate profile claim evidence, published campaign statements and statement
reports (§2.10). A saved address, if the feature ever ships. The reader performed an act meant to
be remembered, and would be annoyed if we forgot.

**Volunteered without being asked for.** Every question typed into a bill conversation.
Nobody set out to tell us something about themselves; they set out to understand a bill.
What they reveal on the way there is a side effect of the question, and they will not
remember having disclosed it. The reader's expectation and the record diverge here more
than anywhere else, which is exactly why §5 treats it separately.

**Handed over by Google, not by the reader.** Their email address and the permanent id
Google uses for them. The reader consented to the sign-in, not to a specific field
list.

**Neither given nor volunteered — we just wrote it down.** The display name we
manufactured from their email address. The timestamps. The queued alerts. Nobody chose
any of it, nobody knows it exists, and nobody would miss it. This is the category where
"do we need this at all?" is the right first question, and where §8's answer is usually
no.

---

## 4. What leaves our systems

The table records recipients, purposes and public Privacy Policy coverage.
Real political mail is processed privately through Supabase, Cloudflare R2 and
local server OCR. No external OCR provider receives its photos or text. Retention
duration remains unset.

| Who gets it                                 | What they get                                                                                                         | When                                                                                                 | Named in our Privacy Policy? |
| ------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------- | ---------------------------- |
| Google (through Supabase)                   | Name, email address, profile picture, a sign-in id                                                                    | Every sign-in                                                                                        | Yes                          |
| Supabase                                    | The same, plus it hosts the whole database                                                                            | Always                                                                                               | Yes                          |
| **OpenAI**                                  | **A reader-written question, word for word; or public suggestion text**                                               | Every reader-written Ask and chat message when configured; the first uncached public suggestion only | **Yes**                      |
| **Anthropic**                               | **A reader-written question, word for word; or public suggestion text**                                               | Every reader-written Ask and chat message when configured; the first uncached public suggestion only | **Yes**                      |
| **US Census Bureau**                        | **The full street address, with surrounding spaces removed**                                                          | Every Find My Legislator address search                                                              | **Yes**                      |
| **Minnesota Geospatial Information Office** | **The house number and street-name prefix, without city or ZIP**                                                      | While suggestions are open; also after Census retries find no match                                  | **Yes**                      |
| **Minnesota Geospatial Information Office** | **The device position and a search distance, sent by Alethical's server**                                             | Once per **Use my location** tap on `/candidates`; never stored or put in a link                     | **Yes**                      |
| **Minnesota Secretary of State**            | **The ZIP code (for a typed city with no ZIP, up to 6 of that city's ZIP codes) and the official ballot-range number, which can identify 1 building or apartment; for a building divided by apartment number, also the official street, city and ZIP. Never the typed address, house number or unit** | Every **Find my candidates** address search; the street only when the source marks the house range as needing a unit | **Yes**                      |
| Vercel                                      | Hosts the web app, so its request logs see every page address (§7)                                                    | Every page load                                                                                      | Yes                          |
| Cloudflare                                  | Sits in front of the API; its Web Analytics script also receives page-speed and broad browser details                 | Every API call; every website visit after the script loads                                           | Yes                          |
| Cloudflare R2, restricted mail demo | Exact private original photo bytes; no public object access | Photo uploads, including real mail and unfinished attempts (§2.11) | Mail-specific backup disclosure coverage remains to be checked |
| Google Search Console                       | Sitewide search appearances and visits; Alethical publishes no search phrase, page, country, device, or person detail | When the private Site Metrics totals refresh                                                          | Yes                          |
| Bing Webmaster Tools                        | The same sitewide search totals and the same private limits                                                           | When the private Site Metrics totals refresh                                                          | Yes                          |
| Checkly                                     | The 3 public Alethical addresses it tests                                                                             | Every 2 minutes from North Virginia                                                                  | Yes                          |
| Railway                                     | Runs the API and captures its log stream (§7)                                                                         | Every API call                                                                                       | Yes                          |
| Sentry                                      | Error class, code stack, safe route pattern, and public operating labels; **no reader data**                          | Only when an import, sign-in service, answer provider, or API request fails                          | Yes                          |
| Resend | Contact form fields; for comment mail, recipient address, public names, article title, contribution link and private stop links, never comment text | Contact and comment email sends | Yes |
| Resend, profile claim mail | Current confirmed recipient address, candidate, office, voting area, election, message and private link; administrator decision messages also contain the decision, reviewer name or account identifier, and saved time; no private claim evidence, review notes or recipient lists | Separate applicant and administrator profile claim notifications (§2.10) | Yes |
| Google Workspace | Alethical's delivered contact copy; comment administrator alerts containing article title and contribution link | Contact sends and comment administrator alerts | Yes, through the Resend lines |

**The good half.** No account identifier ever reaches a model. The prompt we send is
built from the bill's identifier, the reader's question, and passages of bill text
(`synthesize_grounded_answer`, `alethical/api/routers/me.py`). There is no user id, no
email address, no name, and no address in it. The address that goes to the Census
Bureau carries no account identifier either. If Census finds nothing, the Minnesota
address-point request carries only the house number and street-name prefix, not the city
or ZIP. That request can begin after 2 street-name characters while suggestions are open.
After either address source returns a point, the House, Senate, and congressional
districts are found from official map files stored inside Alethical. The point is not
sent to the Minnesota Legislative Coordinating Commission.
The lookup endpoint does not require sign-in and never reads the caller's account.

**The bad half.** A reader's typed question leaves our systems on every single Ask and
every chat message. The Privacy Policy names every recipient in the table above, including
the hosting layers, as of 14 August 2026
([#1041](https://github.com/alethical-org/alethical/issues/1041)). Naming them does not
make the question stop travelling; it makes the reader able to see that it does.

---

## 5. The hard one: typed questions

This section governs private questions and bill notes. Deliberately public
editorial comments follow §2.9 instead.

**The judgment call.** _Treat text a reader typed as a strictly more sensitive class
than choices a reader made, give it a life of its own that does not depend on the
account, and never let a copy of it outlive the original._

**Why they are not the same thing.** A followed bill is a selection from a public list.
Its worst-case disclosure is "this person is interested in HF 1234" — close to ordinary
civic interest, and precisely the thing the product exists to help with. A typed
question is unbounded free text that the reader controls completely, and people
routinely put things in it that no list could contain. _"Does the new cannabis law
affect my probation?"_ is a sentence about the person, not about the bill. We did not
ask for it, we cannot predict it, and the reader will not remember telling us. Averaging
the two categories into one rule protects the harmless one and under-protects the
dangerous one.

**So, three rules for typed text:**

1. **A conversation expires 24 months after its last message**, whether or not the
   account is still active. The thread is the unit, not the message — deleting half a
   conversation leaves an unreadable remainder. 24 months is not an arbitrary round
   number: the Minnesota Legislature runs on a two-year biennium, our corpus is
   organised by biennium, and a question about a bill is only meaningful while that
   biennium's record is the live one. A reader following a bill through a full session
   keeps their thread; a reader coming back after the bills have all died gets a clean
   slate. **What would change it:** if we ever ship a way to search or export your own
   conversation history, the value of an old thread goes up and 24 months should be
   revisited. Nothing in production is close to this yet — the oldest message is 129
   days old.

2. **A reader can delete a conversation without deleting their account.** Someone who
   realises they typed something they would rather we did not have should not have to
   choose between that sentence and their followed bills. Today they cannot do either
   (§7); when we build deletion, this is the smaller, easier, and more urgent half.

3. **A typed message may never be copied into anything that outlives it.** No log line,
   no diagnostic receipt, no analytics event, no evaluation fixture, no error report. If
   we cannot delete every copy when the 24 months run out, the retention rule is
   decorative. The same privacy constraint applies to per-answer receipts:
   **a receipt may record which passages were retrieved, which model answered, and how
   long it took — and may not record the question, the answer, or anything that
   identifies who asked.** A receipt that carries the question is a second, undeletable
   copy of the most sensitive thing we hold, sitting in the system least likely to be
   swept.

**Public suggestions are not typed questions.** Alethical writes each bill's
`question_prompts` and shows them as buttons. An exact, unedited match may therefore reuse
a public saved answer ([#1119](https://github.com/alethical-org/alethical/issues/1119)).
The saved row contains the answer, public citations, and fingerprints of public system
inputs. Its answer-pipeline fingerprint changes with the prompt, cleaning, chunking,
retrieval, coverage, answer assembly, guards, and citation rules that shape the answer
([#1140](https://github.com/alethical-org/alethical/issues/1140)). It has no
question-text field and never hashes request text. Editing even one word sends the request
through the ordinary reader-written path and saves no cache row.

**What we are deliberately not doing.** We are not shortening this to a few weeks. A
reader following a bill needs to come back to their own thread months later, and a
policy that quietly destroys the thing someone signed in for is a bad policy dressed as
a cautious one. The protection comes from rules 2 and 3, not from making the number
small.

---

## 6. What deletion should mean

There is no reader-facing account deletion flow yet (§7). This specifies the
whole operation; the comment, profile claim and TV review tables enforce the erasure described
here when an account row is deleted.

**"Delete my account" should mean:**

| Category                        | What happens | Why                                                                  |
| ------------------------------- | ------------ | -------------------------------------------------------------------- |
| The account row                 | Deleted      | It is the thing being deleted                                        |
| The Google link                 | Deleted      | Leaving it orphans the person's future sign-in                       |
| Saved addresses                 | Deleted      | No reason survives the account                                       |
| Followed bills                  | Deleted      | A private choice tied to a named person                              |
| Notes on bills                  | Deleted      | Typed text (§5)                                                      |
| Alert settings                  | Deleted      | Meaningless without an account                                       |
| Sent alerts                     | Deleted      | A delivery receipt for an address we no longer hold                  |
| Conversations and every message | Deleted      | Typed text (§5) — this is the one that most needs to actually happen |
| Public comments and replies | Erase text and author link; retain anonymous structure needed by other replies | Preserve other readers' contributions without preserving the deleted person's words |
| Comment name, choices, retry receipts, stop tokens and reader deliveries | Deleted | All belong to the account; administrator delivery records instead lose their actor link (§2.9) |
| Candidate profile claims, their events, published statements, revisions, reports and event deliveries | Deleted with the requesting account | Private campaign access records belong to that account (§2.10) |
| Profile claim deliveries to the deleted account | Deleted | No recipient remains (§2.10) |
| Profile claims reviewed by a deleted administrator | Retain the decision with no actor reference; clear copied reviewer identity from prepared administrator messages immediately | Preserve the applicant's history without keeping the deleted reviewer's identity in queued mail (§2.10) |
| TV ad copies, facts, connections, folder decisions and review events | Retain evidence and decisions; replace the deleted administrator’s account identifier with the shared `deleted-account` marker | Preserve source history without retaining the reviewer’s identity |
| Alethical.AI station-file checks (`finance_tv_fact`, `finance_tv_connection`) | Retained unchanged | They keep no account identity, only whether a team account made them, so nothing in them names the deleted person |
| Official candidate, election, person, service and research records | Retained independently | These public records do not belong to the deleted campaign account |

**TV review identity.** Review writes first establish the administrator's local account
and sign-in link. The transaction holds those records while saving the decision, so
account deletion cannot race a new review into retained history. Deleting either the
account or its Supabase identity replaces that identity in copy preparation, metadata
checks, publication decisions, facts, connections, folder approvals and review events.
The shared `deleted-account` value is a text marker, not an account or a shadow user.

The same removal covers the archive's campaign-payment connection reviewer and older
generated review-history lines, even when another administrator later reviewed the
connection. New generated history keeps dates, decisions and evidence without copying
account identifiers into prose. Original public documents, quoted source evidence,
redaction masks, approval state and source links retain their existing meaning.
Administrator accounts and review notes remain private; this does not publish them.

**What we would keep.** Anonymous action counts and hourly totals of local first use,
bill-follow creation, and committee-follow creation have no account, email, bill, or
committee identifier attached. Removing a follow or account does not subtract from these
creation totals. Current account and follow counts are different: they are computed from
the records still present, so deletion reduces them.

**What we would not keep, and this needs saying explicitly.** No "deleted user" shadow
row. No email address retained to stop the same person signing up again. No archived
copy of a conversation "for quality." Every one of those is a normal-sounding
engineering decision that turns a deletion into a move.

**Two honest limits, stated rather than glossed:**

- **Backups.** Supabase advertises 7 days of daily database backups on the current
  Pro plan, but its dashboard can still list older backups. A deleted row can remain
  in a retained backup until that backup expires; we have not established a hard
  deadline for that removal. The promise should say "we delete it from the live
  service; retained Supabase automatic database backups can still contain it until
  they expire" rather than implying instant erasure everywhere.
  [repo-and-service-settings.md](../operations/repo-and-service-settings.md#database-backups)
  owns the current setting. Recovery to an exact point between daily backups is
  not enabled; source-file copies are separate from database backups.
- **Third parties.** OpenAI and Anthropic received the reader's questions and we cannot
  reach into their systems to delete them. What we can do is say so, and rely on their
  own retention terms. This is another reason §5 rule 3 matters: the fewer copies we
  make, the smaller the gap between what we promise and what we control.

---

## 7. What is not true today

Written in the present tense, because pretending otherwise is the exact failure
[`.claude/rules/grounded-answers.md`](../../.claude/rules/grounded-answers.md) rule 6
exists to prevent, and that rule binds our own documents as much as our product copy.

**There is no way to delete an account.** No endpoint, no button, no script, no runbook.
The API can delete a followed bill and a saved place
(`alethical/api/routers/me.py`). Readers can also delete their own editorial
comments and replies (`alethical/api/routers/comments.py`). Deleting a conversation is not possible. Deleting an
account is not possible. If someone emails `ask@alethical.com` today and asks us to
delete their data, honouring it means someone hand-writing SQL against production with
nothing to check the complete operation against. **The complete account deletion
flow in §6 remains a proposal; comment erasure on account removal is implemented.**
Building the complete flow is [#1040](https://github.com/alethical-org/alethical/issues/1040).

**The published Privacy Policy matches these requirements** ([legalContent.ts](../../apps/frontend/src/lib/legalContent.ts) holds the shared words; [LegalScreens.tsx](../../apps/frontend/src/screens/LegalScreens.tsx) shows them,
updated 26 September 2026 for editorial comments; its original alignment was
[#1041](https://github.com/alethical-org/alethical/issues/1041)).
_Information We Collect_ lists every category in §2 that a reader can actually reach: the
manufactured display name, followed bills and their notes, the alert switch, messages typed
into a bill conversation, Ask questions, chosen public names, public comments and
their email choices. Under _How We Share Information_ it names
Supabase, Google, OpenAI, Anthropic, the US Census Bureau, the Minnesota Geospatial
Information Office, Resend, Vercel, Cloudflare, Railway, Sentry, Google Search Console,
Bing Webmaster Tools, and Checkly (§4). It does not name
the Minnesota Legislative Coordinating Commission, because the commission does not receive a
reader's location during a lookup; the map itself credits the commission as its source.
_Data Retention_ carries the per-category periods from §9 rather than one blanket sentence,
and _Your Rights_ says plainly that deletion and export are done by hand because no button
exists.

**One deliberate omission remains because the page may only describe what a reader can
reach.** A saved home address is not mentioned, because nothing in the app can save one
(§2.3). The page would be describing a feature that does not exist. No saved-address
promise ships before the feature that can write one. The 4 installed
analytics services and the outside availability check are named because their collection
and disclosure ship together.

**The page does not claim an automatic sweeper, because there is none.** §9's periods are
stated on the page as limits we keep to. Nothing enforces the 24-month conversation limit or
the 90-day sent-alert limit in code, and nothing has reached either yet — the oldest message
was 129 days old on 5 August 2026, and no alert has ever been sent (§2.6). Enforcing them
falls out of [#1040](https://github.com/alethical-org/alethical/issues/1040), which builds
the deletion path they would run on.

**Server-side logs are readable in Railway.** The API keeps its rotating local file and,
when Railway's own environment marker is present, also writes to the log stream Railway
captures (`alethical/logging.py`). It records request paths and operational failures so a
production problem can be diagnosed before the container is replaced. The exact time
Railway keeps those lines is controlled by the current Railway plan and is not recorded
in this repository.

The formatter removes email addresses and web-address query values from every rendered
line. Contact delivery records only a random request number, setting-presence and
key-shape facts, an error type, a provider status and documented error name, an incomplete
reply's item count, and whether both copies were accepted. Key-shape facts are the key's
length and true-or-false checks for its public prefix, quote marks, whitespace, and normal
printable characters. It never records the form fields, provider error sentence, key, or
any part of the key. This closes [#1046](https://github.com/alethical-org/alethical/issues/1046)
without changing the redaction rule:

> **Log redaction rule.** Server logs may record a request's method, path, status,
> duration, and the account's internal id. They may never record an email address, a
> display name, an address as typed, latitude or longitude, a message's text, or an Ask
> question. Any new logging, error-reporting, or monitoring integration is checked
> against this list before it is switched on.

The account's internal id is deliberately allowed: it is a random identifier that means
nothing outside our own database, it is what makes a bug report actionable, and it
disappears when the account is deleted. The formatter is a final safety net, not
permission for new code to log a request body, address, location, or question.

**Sentry error alerts follow a narrower rule than Railway logs.** Sentry receives an
error class and code stack, the release and environment, a route pattern with real ids
removed, and a small set of public operating labels such as a bill key or provider name.
It receives no request, request body, web-address query, log line, exception message,
local variable, performance trace, account id, name, email address, typed address,
location, question, message, or answer. Sentry's automatic framework and logging hooks
are off; Alethical sends only the failures named in
[`docs/operations/error-monitoring.md`](../operations/error-monitoring.md).

**Reader questions travel in the page address, by design.** `/ask?q=<the question>` puts typed text
into a shareable URL. An old `/chat/new?prompt=<the question>` address now redirects Home, but its
question can remain in browser history and in the host's redirect request log. The cost is that a
question in either address can reach browser history, the referrer sent to a later link, and the web
host's request logs. The API itself is clean: every API path that carries a question is a POST with
the text in the body, so nothing in front of the API ever sees it in an API URL.
**The tension is real and the shareable link wins**, but the consequence should be named
in the Privacy Policy rather than discovered.

**Vercel Web Analytics counts page loads.** It uses no analytics cookie and receives no
name, email address, or account identifier. Before a page address is sent, everything
after `?` or `#` is removed. Vercel receives no custom action events. Vercel produces
combined page-view counts and a daily anonymous visitor estimate; Alethical keeps no
per-reader analytics record of its own. The private `/admin/site-metrics` page reads only combined
24-hour, 7-day, and 30-day totals through a server route whose Vercel access token never
reaches the browser.

Analytics waits for the sign-in check. To decide whether to collect, the browser sends its
sign-in token to Alethical's `/api/v1/site-metrics/collection` route, which determines whether the account
is excluded as team or test use. It does not trust a browser-supplied account identifier.
If that decision cannot be read, Vercel analytics stays off for the signed-in visit.
Neither the token nor account identifier is sent to Vercel. Private `/admin` routes are
omitted from Vercel page-load and Alethical action collection. The private
`/comment-emails` route is omitted too and its first response has no Cloudflare
measurement script. Its stop secret is carried in the browser fragment, never
in a page request, and is removed after the screen reads it.
The behavior and server settings are in [How Site Metrics works](traffic-guide.md).

**Product measurements have no reader attached.** The action table (`site_metric_event`)
holds a fixed action name and time, not search words, a question, an account, or a browsing
history. Each action can carry its own random retry key (`eventId`, a UUID), never reused
to recognise a reader. The receipt table holds only that key and its expiry. It prevents
duplicate counts for 24 hours; a later action request with a retry key removes expired
receipts. It is not a scheduled deletion at exactly 24 hours.

Hourly creation counts (`site_metric_hourly_count`) hold only the kind of creation, the
hour, and a count. They measure local first use and new bill or committee follows, not
Supabase signups. Recording-start markers (`site_metric_coverage`) hold only a measurement
name and its first recording time. Neither table identifies a person or which bill or
committee they follow. These totals survive follow and account deletion; missing history
is not filled from surviving records. The private `/admin/operations` report reads
combined measurements and creates no reader-level activity history. Its server requires
administrator permission separately from the team-and-test collection exclusion.

**Search discovery, availability, and speed stay combined.** Google Search Console and
Bing Webmaster Tools feed only sitewide 30-day appearance and visit totals to the private
`/admin/site-metrics` page. Checkly opens only 3 public Alethical addresses. Cloudflare Web Analytics
uses no cookies, local storage, or fingerprinting, but it receives speed measurements,
cleaned page paths, referrers, broad place and browser facts, and some element or resource
details. Alethical shows administrators a sitewide speed score for the 30 completed UTC days only when
Cloudflare reports at least 50 actual observations for that specific measurement. A total
page-load count or an estimated sample count does not meet that requirement. Cloudflare's
speed sample can include team visits; the Vercel team exclusion does not control its beacon.
No reader-level record from any of these sources is stored in Alethical's database.

---

## 8. Things nothing reads — drop them, do not write rules for them

The best retention policy for data we never use is not collecting it. Each of these was
confirmed by searching the whole repository for a reader and by counting the rows in
production.

**Recommended for removal**, as [#1042](https://github.com/alethical-org/alethical/issues/1042). Filed rather than done here, because dropping a column
here has a real procedure to follow first — four production checks and one trap where a
`NOT NULL` column breaks the running code before the migration lands. Nothing is dropped
in the change that adds this document.

| Column                           | Written by              | Read by               | Production      |
| -------------------------------- | ----------------------- | --------------------- | --------------- |
| `saved_place.postal_code`        | nothing                 | nothing               | 0 rows          |
| `saved_place.latitude`           | nothing                 | nothing               | 0 rows          |
| `saved_place.longitude`          | nothing                 | nothing               | 0 rows          |
| `saved_place.house_district_id`  | sample-data script only | one validation script | 0 rows          |
| `saved_place.senate_district_id` | sample-data script only | one validation script | 0 rows          |
| `chat_session.retrieval_profile` | nothing                 | nothing               | empty on all 37 |
| `chat_message.model_name`        | nothing                 | nothing               | unset on all 82 |
| `chat_message.input_tokens`      | nothing                 | nothing               | unset on all 82 |
| `chat_message.output_tokens`     | nothing                 | nothing               | unset on all 82 |

**`user_account.is_active` was on this list and has been fixed rather than dropped**
([#1043](https://github.com/alethical-org/alethical/issues/1043), 6 August 2026). It is
now read on every authenticated request, so it locks the account it claimed to lock. See
§2.1.

**Deliberately kept even though nothing reads them.**
`user_account.last_identity_linked_at`, `auth_identity.linked_at`, and
`auth_identity.email_verified_at`. Unlike a latitude we could recompute from a live
lookup, a timestamp cannot be reconstructed after the fact — once you did not write it
down, it is gone. Their honest future readers are an account's sign-in-method history,
an abuse investigation, and proof that an address was confirmed. They keep the
account's retention period. They do not answer when someone last signed in; [issue
#991](https://github.com/alethical-org/alethical/issues/991) owns a separate login-event
write path if a real product need appears.

---

## 9. Retention, all in one place

| What                                                 | How long                                                                               | Why that long                                                                                             |
| ---------------------------------------------------- | -------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| Account, name, and a confirmed email if there is one | Life of the account                                                                    | It is the account                                                                                         |
| Google link                                          | Life of the account                                                                    | Removing it orphans the person                                                                            |
| Followed bills, alert settings                       | Life of the account                                                                    | The feature they signed in for                                                                            |
| Public editorial name | Life of the account; changes replace the displayed name across past contributions | Reader-chosen identity, separate from the internal sign-in name |
| Public editorial comments and replies | Until reader deletion, administrator removal or account deletion; anonymous structure may remain | Preserve other people's replies while erasing the removed contribution |
| Comment email choices, retry receipts and stop-token digests | Life of the account | Preserve reader choices, dependable retries and working stop links |
| Comment reader delivery records | Life of the account; prepared payload cleared on a terminal outcome | Prevent duplicate sends without retaining the delivered message payload |
| Comment administrator delivery records | Event record retained; actor link cleared on account deletion and prepared payload cleared on a terminal outcome | Record the operational outcome without retaining comment text |
| Candidate profile claims, evidence, review notes and 7-kind event history | Life of the requesting account | Retain campaign-access decisions, including closed elections and ended access (§2.10) |
| Published campaign statements | Until removal, giving up, revocation or requesting-account deletion; inactive/admin owner statements are hidden | Public campaign speech remains separate from official facts (§2.10) |
| Private statement revisions and statement reports | Life of the requesting account, through their claim | Preserve the reviewed version and report after public removal (§2.10) |
| Profile claim delivery records | Life of the requesting account or recipient account, whichever ends first | Prevent duplicate notifications while the event and recipient exist (§2.10) |
| Prepared profile claim email content | Cleared on terminal delivery outcomes; expiry processed on the next eligible sender run; copied reviewer identity cleared immediately on reviewer-account deletion | Limit private message copies without changing an attempted message under the same provider key (§2.10) |
| Saved address (if ever built)                        | Life of the account, deletable on its own                                              | Most sensitive thing we would hold; the reader should be able to remove it without losing everything else |
| Notes on bills                                       | Typed text — §5 rules apply                                                            | A free-text box is a free-text box                                                                        |
| Sent bill alerts                                     | 90 days after sending                                                                  | A delivery receipt nobody asks about after three months                                                   |
| Unsent bill alerts                                   | Until sent, or account deletion                                                        | They are pending work                                                                                     |
| Conversations and messages                           | **24 months from the last message**, then deleted whether or not the account is active | Matches the two-year biennium the record is organised by                                                  |
| Contact us message                                   | No Alethical database copy; inbox and provider copies follow §2.8                      | The message exists only to answer the person and keep the support record                                  |
| Server logs                                          | Whatever the host keeps; no reader data in them at all (§7 rule)                       | Redaction beats retention — the cheapest data to keep safe is data you never wrote                        |
| Sentry error events                                  | 30 days on Sentry's free plan; no reader data in them (§7)                             | Enough time to fix a failure without creating another copy of anything a reader supplied                  |
| Anonymous counts                                     | Indefinitely                                                                           | Nothing in them points at a person                                                                        |
| Measurement recording-start markers                  | Indefinitely                                                                           | A measurement name and time, with no reader attached                                                       |
| Per-action retry receipts                           | Valid for 24 hours; expired receipts are removed by a later action request with a retry key | Avoids counting a retry twice without identifying a reader                                               |

---

## 10. What this constrains

- **Per-answer receipts.** May carry which passages were retrieved, which model
  answered, and timings. May not carry the question, the answer, or anything
  identifying. §5 rule 3.
- **Any new logging or error reporting.** Checked against the redaction rule in §7
  before it is switched on.
- **Any new column on a user table.** Comes with an answer to "what reads this?" at the
  moment it is added. §8 is what happens when that question goes unasked for a year.
- **The public Privacy Policy.** It is the version of this document that readers actually
  see, and since 14 August 2026 the two agree (§7). Any change to what we collect, who
  receives it, or how long we keep it updates both in the same change, or they drift apart
  again.

---

## Related

- [`docs/philosophy.md`](../philosophy.md) — principle 4, _say only what we can do_
- [`.claude/rules/grounded-answers.md`](../../.claude/rules/grounded-answers.md) — rule 6
  (copy matches shipped capability) and rule 5 (shareable URLs), both of which this doc
  answers to
- [`docs/architecture/db-schema-system-design.md`](../architecture/db-schema-system-design.md)
  — the table groups these columns sit in
- [`docs/operations/repo-and-service-settings.md`](../operations/repo-and-service-settings.md)
  — where the Supabase backup retention setting should be recorded
- [Issue #803](https://github.com/alethical-org/alethical/issues/803) — the issue this
  document answers

## Private Alethical.AI workspace

Saved questions, clients and matters, watches, draft reports, report versions and frozen evidence sets belong to the named Alethical.AI account’s provider subject. Other accounts cannot open these private records. Disabling the account blocks future reads and exports. It preserves the saved reports. Include this workspace and its request receipts in a manual erasure for that provider subject. Read the [workspace contract](../implementation/investigation-workspace.md).
