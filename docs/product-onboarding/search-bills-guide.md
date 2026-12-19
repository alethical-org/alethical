# How Search works on Alethical (plain-English guide)

<!-- describes: apps/frontend/src/screens/redesign/SearchBillsScreen.tsx, apps/frontend/src/components/search/BillResultCard.tsx, apps/frontend/src/components/VoteCountLinkChip.tsx, apps/frontend/src/components/search/searchPieces.tsx, apps/frontend/src/hooks/useDebouncedSearchCommit.ts, apps/frontend/src/lib/billDetail.ts, apps/frontend/src/lib/sessionLabel.ts, apps/frontend/src/navigation/links.ts, alethical/api/routers/public.py, alethical/api/services/issue_bills.py, alethical/api/issue_taxonomy.py, alethical/api/serializers.py, alethical/pipeline/policy_area_counts.py, alethical/pipeline/sessions.py -->
<!-- check-quoted-code: true -->

A quick, non-technical walkthrough of the **Search Bills** page — what you type, what
you can narrow by, and what each result shows. This is the "browse the library" page:
it finds bills by keyword or bill number. If you have a real *question*
("what bills help teachers?"), that's what **Ask** is for.

---

## Searching

- **Results update as you type** — no need to hit a button or press Enter.
- **It searches the words you can see, and the legal wording behind them.** Each
  result's plain-language headline is searchable, so typing a card's headline back
  finds that card. So is the bill's official legal title and its one-line official
  description, which is how a search for `repealing the political contribution
  refund program` also lands on the same bill.
- **Every meaningful word has to appear.** If you type `school funding`, you'll only
  see bills that mention *both* "school" *and* "funding" — in any order. Adding
  meaningful words narrows things down; it never broadens them.
- **Little joining words are ignored.** Words like "of", "the", "and" and "for" are
  skipped, so `repeal of the refund program` searches for "repeal", "refund" and
  "program". They add little search signal, and requiring them would throw away
  the whole search when a bill happened not to use one of them.
- **Near-misses still count.** Common word variations match too, so `tax` also finds
  "taxes" and "taxing". Typos are forgiven in longer words (5 letters or more), so
  `establishng` still finds "establishing" — but a typo in a short word like `tax`
  won't match.
- **A bill number searches for that bill alone.** Entering something like `HF 2904`
  (or even just `2904`) is treated as looking up that bill by its number, not as
  keywords, so you get only that bill (`2904` on its own returns both the House and
  Senate bills with that number). You stay on the results list and tap the card to
  open it. Spaces around the number and leading zeros are accepted. A value above
  the database's number limit (2,147,483,647) is treated as search text.
  Long runs of zeros or spaces must not stall number matching.
- **Best matches float to the top** when you've searched — the closest, most relevant
  bills come first, unless you change the order with the "sorted by" control below.

*It matches the words you type. It doesn't answer questions or find bills by concept
when the wording is different — that's Ask.*

---

## Filters (each one narrows further)

You can layer filters on top of a search — or use them on their own to browse. They
stack: every filter you add trims the list down more.

- **Chamber** — All, House, or Senate.
- **Stage** — where a bill is in the process: Introduced → In Committee → Passed House
  → Passed Senate → Passed both chambers → Signed into Law, plus Vetoed as a separate
  end state.
- **Session** — Search starts with the whole 2025–26 Legislature, including regular
  and special sessions. You can narrow it to one session. Two sessions are loaded:
  the 2025–26 regular session, and
  the 2025 First Special Session, the two-day sitting in June 2025 that finished the
  budget. Its bills are numbered from 1 all over again, so "HF 5" there is a different
  bill from "HF 5" in the regular session. A bill from the special session says so on its card.
- **Omnibus only** — show just the big, bundled "omnibus" bills.
- **Issues** — pick from tagged issues like Health, Education, Taxation. Each shows a
  live count of how many bills fall under it. You can **pick several at once**, and
  you'll see bills in *any* of them — choose Health and Education and you get bills
  about either one.

---

## Your active filters, at a glance

Every filter you turn on shows up as a little removable tag near the top:

Ask and the issue chips now share one Issue filter. Search starts with the whole
Legislature, so all three paths include regular and special sessions unless you pick
one session yourself.

| What you do | Tag shown | What it checks | Starting scope |
|---|---|---|---|
| Type `taxation` | **Search: “taxation”** | Every meaningful typed word, in the plain-language headline, the official title, or the official description | Regular + special sessions |
| Click **Taxation** | **Issue: Taxation** | Hidden tax-related issue labels | Regular + special sessions |
| Ask about taxation, then open Search | **Issue: Taxation** | The exact same Issue filter as clicking **Taxation** | Regular + special sessions |

The hidden issue labels are produced when Alethical analyzes the official bill title,
description, and bill-text excerpts. A fixed public vocabulary then groups related raw
labels: for example, `property tax`, `income tax`, and `sales and use tax` all appear
under **Taxation**. These are Alethical classifications, not official Legislature labels.

An **Issue** filter only includes bills with labels from a current summary. To find
newly collected bills that may still need labels, clear the Issue filter and search by
bill number or official wording.

- Tap the **✕** on any tag to drop just that one filter — the rest stay put.
- **Clear all** wipes them all in one go (your chosen session stays).

So you can experiment freely without losing your place.

---

## The results summary

Above the list you always see:

- **A running count** of how many bills match, with the "data as of" date right after
  it — for example *"420 bills as of Jul 22, 2026"*. What you're narrowing by isn't
  repeated here as a sentence: the removable tags above already name every filter
  you've turned on, and the session is always visible in its own dropdown.
  While the list is still being fetched this line is blank rather than showing a
  number, because a count nobody has been given yet is not a fact about Minnesota's
  records.
- **A "sorted by" control** to change the order, and each choice really does reorder
  the list: **Best match** (offered, and the default, only once you've typed a search)
  puts the closest wording first, **Legislative progress** puts the bills furthest
  along first, so signed-into-law bills lead, and **Latest action** puts the most
  recent activity first. **Introduction date** puts the newest introductions first.
  **Most tracked** is shown as a planned option and can't be picked yet.

---

## What each result (bill card) shows

- **Bill code** (like "HF 2904") and its **current stage**, with a small progress
  motif showing how far along it is.
- **A plain-language summary** of what the bill actually does, written to be readable
  rather than legalese. Both this and the headline above it are **written by AI from the
  bill's own text**, not quoted word for word from the official record. There's no badge
  on the card saying so, and that's on purpose: the bill's own page names where its
  information came from, and shows the official wording in its own "Bill Text" section, so
  you can always get to the real thing. If you want the legal wording of a bill, open the
  bill and use that section, or follow the source link to the Legislature's own site
  (revisor.mn.gov).
- **Summary unavailable** appears when the bill has no current summary. The card uses the
  Legislature's short description as its headline when available and links to the
  **Official bill page**. You can still find and open the bill as soon as we collect it.
- **An "OMNIBUS" tag** when the bill is one of the big bundled bills.
- **Chief author** — the lead legislator, clickable to their profile.
- **The latest action and its date** — e.g. "Referred to Ways and Means · Mar 12, 2026".
  <!-- quote-check-ignore: Referred to Ways and Means · Mar 12, 2026 | illustrative record data assembled at runtime -->
- **Effective date** — for bills that became law, when the law takes effect.
- **Issue tags** for the bill.
- **An outlined votes link** when there were recorded votes. It shows the count, such as
  "1 VOTE" or "3 VOTES", and takes you straight to how everyone voted. Bills with no recorded
  votes show no votes link.
- **A black "+ Track" button** on every card, on phones and larger screens. Tap or
  click it to save the bill to your
  watchlist; if you are not signed in, a box opens on the same page asking you to sign in
  with Google. You return to the same place, and the bill is saved for you automatically.
  Once saved, it turns mint and reads "Tracked", so saved bills stand out without
  reading every button. Press it again to remove the bill.

Tap a card to open the full bill; results are split into pages with Previous / Next on the
plain Bills list.

Cards behave like ordinary web links, so you can right-click one and pick "Open link in
new tab" (or hold ⌘ / Ctrl and click, or middle-click) to line several bills up in tabs
instead of going back and forth. Hovering shows the bill's address in the corner of the
browser. The votes count is a normal web link too. The author's name is the remaining
exception and only responds to a normal click.

---

## When the list cannot be loaded

A failed first read shows **Couldn’t load bills** with **Try again**. Your search and
filters stay in place. If bills are already on screen, **Couldn’t update bills** keeps
them there. When those bills belong to an earlier search, the page labels them as
previous results and pauses paging until the new results arrive. If you’re offline,
the page waits for your connection and tries again when you reconnect.

The first-load message sits exactly where the first result card would have been, and the page keeps
the same height it had a moment earlier, so the footer does not jump up the screen
([#2011](https://github.com/alethical-org/alethical/issues/2011)).

---

## When nothing matches

You get a calm message that fits what you actually did, and a **"Clear all"** button
to wipe your filters and start over:

- If you had **two or more filters on**, it says **"No bills match all of these
  filters"** and suggests removing some above, or clearing them all.
- If the only thing you did was **type a search**, it repeats your words back —
  **"No bills match 'porpoise'"** — and suggests fewer or different words, or a
  spelling check.
- If the only thing you did was **pick one filter** (an issue, a chamber, a status,
  omnibus-only), it says **"No bills match that filter"** and suggests trying a
  different one.

Your filter tags stay visible just above the message, so you can drop one without
starting over.

A new Legislature holds no bills until its first are filed. Members take office on the
first Monday in January, about a week before the session convenes, so for those days
the list has nothing to show. With no search or filter on, it says **"No 2027–28 bills
yet"**, adds that new bills show here as soon as we collect them, and offers a **"See
2025–26 bills"** button that switches the session to the 2025–26 regular session. The
first 2027 bill we collect replaces the message. If the list cannot be read at all, the
page says **"Couldn’t load bills"** instead, so a failed load never reads as
an empty Legislature.

A bill address with no year, such as `/bills/SF2483`, opens that number in the current
Legislature. When the current Legislature has no bill with that number yet, it opens the
same number in the most recent Legislature that has one, so links shared before January
keep opening the bill they named.
