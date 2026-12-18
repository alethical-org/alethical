<!-- describes: apps/frontend/src/screens/redesign/ContactUsScreen.tsx, apps/frontend/src/components/SocialIconLink.tsx, apps/frontend/src/lib/contactUs.ts, apps/frontend/src/lib/contactPurposes.ts, apps/frontend/src/hooks/useContactProfile.ts, apps/frontend/src/lib/socialLinks.ts, apps/frontend/src/theme/primitives.tsx, apps/frontend/src/data/api.ts, apps/frontend/src/navigation/webRoutes.ts, alethical/api/main.py, alethical/api/routers/contact.py, alethical/api/services/contact.py, alethical/api/rate_limit.py, alethical/db/models.py, alethical/logging.py, alethical/alembic/versions/0027_email_quota_warning_state.py -->

# How Contact us works

**Net.** The Contact us page gives anyone a direct way to reach Alethical without signing
in. A successful send delivers the message to `ask@alethical.com`. No email goes to the
address the writer typed; Alethical replies to it by hand.

## Ways in

- Choose **About**, then **Contact us** in the shared top menu.
- Open `/about/contact` directly.
- Use **Back to <destination name>** for a known safe earlier Alethical page, or **Back to Home** on a direct visit. The words, copied address and click name the same page; an article prefill alone does not establish a return destination.

## The form

Before the app starts, the first response carries the same heading, explanation,
email address and 7 working social links as the loaded screen, in the order YouTube,
LinkedIn, Facebook, X, Bluesky, Instagram, TikTok. On computer and tablet the side column
holds an **Email us** card and, 24px below it, a **Follow Alethical** card with the 7
accounts as 4 circles then 3. The top of the Email us card lines up with the top of the
Your name field box, not its label. The phone screen omits the Follow Alethical block
because the shared footer repeats the same accounts nearby, as 4 circles then 3. The form and its delivery states appear only in the loaded
app. Both presentations read their shared words from `contactUs.ts`, and every loaded
social row reads its order and destinations from `socialLinks.ts`; serving the initial
text sends nothing.

The fields stay in this order:

1. Your name, optional.
2. Email address, required so Alethical can reply.
3. Phone, optional.
4. Subject, required.
5. Message, required.

For a signed-in person, a fresh Contact us form fills the email address from their
Alethical account. The email stays editable. Anything the person types, including
deliberately clearing the email field, stays in place through account loading, navigation,
and a failed send for the same account. Confirmed sign-out or an account change discards
all contact fields, errors and pending-send state, including while Contact us is closed.
A late result from the old account cannot change or clear a new account's draft.
Temporary account loading and a failed sign-out with unchanged identity retain the draft.
An anonymous draft survives its first sign-in; only an untouched email receives the
account default. A signed-out
person starts with a blank email field. The name and phone fields always start blank.

A published article's correction link carries only its stable article identity in
`/about/contact?article=<identity>`. The form resolves that identity against the published
article list, then fills the subject with
`Possible correction: <actual article title>` and the message with:

```text
I’d like to report a possible error in this article:
<canonical public article URL>

What may be wrong:

```

The debate-hosting invitation opens `/about/contact?purpose=host-debate`. The known
purpose selects trusted local copy, with subject **Host a debate** and message:

```text
I’d like Alethical to host a debate in my community.

Community:

```

The link carries no personal details or arbitrary form text. Unknown purposes do
not choose a template. The Alethical.AI landing page's "Contact our team" button opens
`/about/contact?purpose=alethical-ai`, which starts the subject as **Alethical.AI inquiry**
and the message as:

```text
What would you like to research or try with Alethical.AI?

```

4 links name records rather than carrying words:

- the current legislator profile's **Request to claim or update** opens
  `/about/contact?purpose=legislator-profile&legislator=<id>`;
- **Request a paid ad** on a profile opens `/about/contact?purpose=profile-ad&legislator=<id>`
  (or `candidate=<id>`);
- **Request a paid ad** on a bill page opens `/about/contact?purpose=bill-ad&bill=<id>`;
- a position's **Report this** opens
  `/about/contact?purpose=report-position&legislator=<id>&position=<id>` (or `candidate=<id>`
  on a candidate profile).

The form reads the name, bill number, address, issue, date and words from the public
records, never from the address, and fills:

- Claim or update: subject **Claim or update {Name}’s profile**, message "I’m writing from
  {Name}’s official legislative email address about this profile: {profile address}. I’d
  like to:". {Name} is the name the profile's heading prints, such as "Rep. Patty Acomb".
- Paid ad on a profile: subject **Paid ad on {Name}’s profile**, message "I’d like to place
  a paid ad on {Name}’s profile: {profile address}."
- Paid ad on a bill: subject **Paid ad on {bill number}**, message "I’d like to place a paid
  ad on the {bill number} page: {bill page address}."
- Report a position: subject **Report a position on {Name}’s profile**, message "I’m
  reporting this position on {Name}’s profile ({profile address}): “{opening words}…”
  under {Issue}, published {date}. What’s wrong: ", with the opening words cut at a word
  near 80 characters.

**Back** names the page the reader came from ("Back to HF 5162", "Back to Rep. Patty
Acomb"). Words the reader typed or cleared stay when they leave the form and come back,
and when a send fails; another page's request replaces only a Subject and Message the
reader has not touched.

Until the records arrive, and when they cannot be read (an unknown id, a removed position
or a failed load), the form stays blank. An id with anything but letters, digits and hyphens
is ignored.

Generic navigation stays blank apart from account email,
and article-correction links retain their own template. All templates share the
same editable fields, account-email behavior and retained-draft protection.

The reader can edit every field. The article link never fills name, email, or phone; the
signed-in account supplies email separately. Unknown identities, private drafts and
arbitrary title or URL parameters do not fill the form. Only **Send message** submits it.
If a complete title would exceed the
200-character subject limit, the subject becomes **Possible correction** and the full
title appears in the message. If the complete message would exceed 5000 characters,
the form stays blank instead of cutting the title or address.

An unfinished message stays in memory while the app remains open, including navigation
away and back, changed article links, and failed-send retries within the same account.
An app-wide account boundary observes sign-out and account switches while the form is
closed, so returning to the former account cannot revive its discarded draft. A new link never overwrites
that draft. The app does not store the draft in browser storage; closing or reloading
the app discards it. A successful send clears the retained draft. **Send another message**
opens a fresh form with the current signed-in account email, or a blank email field when
signed out. An automatically filled account email by itself does not trigger the browser's
warning about leaving with unfinished work. Missing required fields are explained beside
the field after a send attempt. What the person typed stays in place if delivery fails.
Each field has a light border on a white box. The whole box gets a purple glow only while
the person is typing in it. A field with an error gets an amber border; the other fields
stay unchanged.

## What happens after Send message

The browser sends the 5 fields to the Alethical API. The API checks the fields again,
limits repeated requests from 1 connection, and asks Resend to send 1 email to
`ask@alethical.com` with the writer's address as its reply-to. It sends nothing to the
address the writer typed, because nothing proves that address belongs to the writer. The
per-connection limit counts the address Railway's own network reports, which a caller
cannot change with request headers.

If the connection ends before Resend answers, the API tries once more with the exact same
email and request identity. Resend keeps that identity for 24 hours, so the retry cannot
send a second email. The page says the message is on its way only after Resend accepts it.
The success card says **Message sent** and **On its way to ask@alethical.com**.

Contact us sends at most 40 emails a day across all writers, because Resend's free plan
allows 100 a day shared with sign-in and other product email. The count resets at midnight
UTC and is kept in the API process's memory, so a restart starts the count again. A retry
with the same request identity does not count twice. The server setting
`ALETHICAL_CONTACT_EMAILS_PER_DAY` changes the number; a missing or invalid value keeps 40.
Once the day's count is used, the API sends nothing, logs 1 warning with the request number
and the cap, and answers like any other failed send.

If live email is off, the day's count is used, the provider refuses the request, or the
email is not accepted, the form remains filled. Below the send button, it says **Couldn't
send. Try again, or email ask@alethical.com** and links the address as the direct
fallback. A retry uses the same request identity so a lost response does not create a
second email.

## Data handling

The form sends the name, email address, phone, subject, and message to Resend for delivery
to Alethical's Google Workspace inbox. No copy goes to the writer. The Alethical app does
not write a contact submission into its database or logs.

The sender address, live-delivery switch, provider key, optional recipient allowlist,
per-connection request limit, and daily email cap are server-only settings. The allowlist
needs only `ask@alethical.com`, the 1 recipient. Safe local settings send no email.

## Free-plan capacity warnings

After Resend accepts a contact message, the API reads the free plan's daily and monthly
usage totals. It emails `ask@alethical.com` once when either total reaches 80%, 90%, and
95%. Each warning re-arms after the usage falls below that point, including at the next
daily or monthly reset.

The warning record stores only the time period, warning point, and email count. It never
stores contact names, addresses, subjects, or message text. Resend omits the free daily
total on a paid plan, so these free-plan warnings stop automatically after an upgrade.

## Delivery checks

When the server starts, Railway's private log screen says only whether live delivery is
on, the Resend transport is selected, the key is present, and a recipient list is set. A
failed send adds the attempt number, provider's status number, its short error name, the
key's length, and true-or-false checks for common key-copy mistakes when those clues exist.
An accepted email, an incomplete provider reply, and a send held back by the daily cap are
recorded too. These lines use the
form's random request number and never include its name, email, phone, subject, message,
full provider reply, or key.
