<!-- describes: apps/frontend/src/screens/redesign/SearchLegislatorsScreen.tsx, apps/frontend/src/components/search/LegislatorResultCard.tsx, apps/frontend/src/lib/legislatorSearch.ts -->

# How a legislator profile works

<!-- describes: apps/frontend/src/screens/redesign/LegislatorProfileWebScreen.tsx, apps/frontend/src/screens/redesign/LegislatorProfileMobileScreen.tsx, apps/frontend/src/components/legislator/*.tsx, apps/frontend/src/lib/legislatorProfile.ts -->

A legislator profile joins public identity, committee work, bills, service history,
contact information, and other source-backed records in 1 readable page. The page adds
context, but the Minnesota Legislature remains the source of record.

## Identity

A green **Legislator profile** label identifies the loaded record above the
portrait-and-name group, including former legislators. The heading uses the official title and name. The line under it spells out the chamber
and the district, such as **Senate District 62**. Party names are spelled out and use a
neutral grey badge. Alethical does not use red, blue, or its green action color to
suggest a view of a party.

The portrait, office, phone, and official profile link come from the member's House or
Senate record. A former legislator’s portrait comes from the last dated term
on file when available. A missing photo never stands in the way of a profile.

Someone who has left office keeps the same page. Under the name are the seat they held,
their party and a gray dot with **State Representative until June 14, 2025**, or
**Former State Senator** when no last day is on file. Their name carries no **Sen.** or
**Rep.**, and the page shows no committees, contact details, office claim invitation or
planned features, because those describe a person who serves now. **Legislative Service**
gives the number of bills on file and **Official service record**, which opens the
Legislative Reference Library. An earlier end date cannot stand in for a missing later
one. The paid ad request is the last box on the page, in gray.

Someone elected who has not taken office has a page too. It shows their photo, name, next
seat and party, a hollow ring with **Incoming State Representative**, and 1 card,
**Taking office**, with the scheduled date, what Alethical does not hold yet and the
**Official record**. There are no tabs, and a missing count is never shown as 0. A
returning member keeps their current profile. Once the new roster is accepted, the same
address shows the full current profile.

A profile that cannot be loaded says **Couldn’t load this legislator** with **Try again**.

The browser tab title and the share text for a past or new member carry the bare name.
What a past member did still shows, because a service history and an authored bill are records of the past
rather than claims about the present. The first server response and the loaded page read
this from the same 2 shared functions (`currentChamber` and `servesNow` in
`apps/frontend/src/lib/legislatorProfile.ts`), so they cannot disagree — they did, and
the loaded page overwrote an honest served page with 3 guesses about 6 real named people
([#2061](https://github.com/alethical-org/alethical/issues/2061),
[#1461](https://github.com/alethical-org/alethical/issues/1461)).

A verified person connection adds **Elections and service over time** and
**View person profile**, linking to `/people/<id>`. The overview retains this
legislator destination for its return link. The connection is omitted when the
reviewed candidate/person/legislator identities do not agree; a matching name is
insufficient. An incomplete or invalid person record also leaves the link out.
This link does not replace the legislator's bills, votes or service
record, and a candidate's election outcome never proves current legislative service.
The first response and all supported layout bands use the same confirmed connection.

## Committees and bills

A profile's search-result line names the member: "See Rep. Aaron Repinski's committee
assignments, chief-authored bills, and contact information in the Minnesota Legislature."
A former member gets a shorter sentence naming their record of service, because their
page shows neither a committee list nor contact details. A new member's says when they
are scheduled to take office. The preview shown
when the link is pasted keeps the shorter general line, since the member's name sits
directly above it.

Current committee assignments show the committee name. A verified leadership role, such
as Chair, Vice Chair, Co-Chair, or Ranking Minority Member, gets a separate leadership
badge. A normal assignment gets no empty badge. A sitting member with no assignments on
record says so; a member with no current service period shows no committee section at
all, because "no current assignments" is itself a claim that the person holds a seat.

The bill section shows up to 2 bills for which the member is a chief author, from the
newest regular session in which they have one. A new Legislature starts with no bills, so
a member's last bills stay listed until they author a new one. The session menu names the
session shown and opens any other session Alethical has collected; older ones are marked
as planned. On a computer, **See more** opens that member's official chief-author list
for the same session on the Minnesota Revisor website, in the chamber where they wrote
those bills. On phones and tablets it shows more on the page.

For someone who has left, the session is plain text and **See more** always shows the
rest on the page. If they chief-authored none, the section becomes **Co-Authored Bills**, and each
bill names its chief author.

**Ask about these issues** suggests questions about this session, so it appears only
while bills are listed and they come from the current session.

The first response also carries up to 2 of the same bill links. An unavailable or empty
list omits this extra section without claiming that the legislator authored no bills or
hiding the profile.

When a person has confirmed which campaign committee is this member's, the first
response also carries a **Campaign money** section linking that committee's own page
(`/money/committees/<name>-<number>`). The 2 ordinary states, nobody has checked and
checked with none confirmed, show no section, because an empty section would itself be
a statement about the person. The link comes with the member's record
(`include=campaign_committees`); no money figures are read for a profile address that
does not open the money tab. A profile reached by its long-code address forwards to
its readable address.

Preset questions come from issues on bills the member authored. They describe those bills,
not the member's beliefs or priorities. A question that the current records cannot answer
must not appear.

## Legislative service

Service history is a list, not 1 election year. Each chamber tenure gets its own line in
the official order, followed by the current chamber's term count. A member who served in
the House and later the Senate keeps both election lines, while **Term** counts only the
current chamber.

For example, a member can show:

- **Elected to the House:** 2012, re-elected 2014, 2016, 2018, 2020
- **Elected to the Senate:** 2022
- **Term:** 1st

House and Senate records have different addresses, photos, biography fields, and
chief-author links. The page uses the source for that chamber instead of forcing both
through 1 guessed format.

## Public money records

When available, a profile can show source-backed campaign and outside-spending records.
Both live on the profile's **Campaign money** tab, and their meaning and safe empty states
are in [`legislator-campaign-money-guide.md`](legislator-campaign-money-guide.md) (outside
spending is its "Spending by outside groups" section). Money figures never come from a
design sample.

## Share and planned features

Share uses the legislator's public Alethical address and the common rules in
[`sharing-guide.md`](sharing-guide.md). Sharing Campaign money keeps `tab=money`, the
selected year and the contribution rows open for each committee. The shared address
reopens that view on phones and computers.

On current profiles, planned vote explanations (**Why the votes?**) and **Claimed profiles** are clearly
labelled **ON THE ROADMAP**, under "Features we plan to build". Their examples are not
interactive and **Claimed profiles** has no button. Alethical must not offer a button that
looks usable before the feature exists. Today's way for an office to send its own words is
the **Request to claim or update** card, described in
[profile-positions-and-ads-guide.md](profile-positions-and-ads-guide.md).

## The directory that leads here

The **Legislators** row in the top bar opens the directory at `/legislators`: every member of
the selected session, as cards, with a name or district search box and filters for chamber, party, and
session. **Current**, **Incoming** and **Past** sit under the page title and choose which
list the search, filters and count act on. All 3 lists use the same card, sort by the name
as shown, and share the chamber and party filters, which carry over with the search text
when a reader changes lists. The session filter and **Find your legislator by address**
belong to Current only. On every list, 1A and 01A match the same seat and exclude 11A.
Each card carries the member's name, a neutral party chip spelling the party out in
full ("Democratic-Farmer-Labor", "Republican", "Independent"; never a partisan colour,
`.claude/rules/grounded-answers.md` rule 3), the chamber and district ("Senate · District 12"),
a title derived from the chamber alone ("State Senator" or "State Representative"), up to 2
committee chips with a "+N" for the rest, and one activity line: "N bills authored or
co-authored across available sessions". The whole card is the link to the profile.
An Incoming card says "Incoming State Senator" beside a hollow ring, and a Past card says
"State Senator until July 21, 2025" beside a gray dot, because green means serving now.
When a district search matches an earlier term of someone who served again, the card says
"State Representative, term ended June 1, 2025" instead.
Neither shows committees: the next term's are not assigned yet, and none are held for past
members. A new member with no legislative record here reads "No bills in our records yet", never 0.

What a card deliberately does not carry: a **Follow** button, because following a legislator
depends on notifications that are not built ([#151](https://github.com/alethical-org/alethical/issues/151),
[#36](https://github.com/alethical-org/alethical/issues/36)); a focus-area or topic filter,
because no such data exists for a member and a count would be invented; a committee role
such as "Chair", because roles are not ingested; and "signed into law this session", because
it is not computed. Only what the record holds is drawn (`.claude/rules/grounded-answers.md`
rule 2).

If the member list itself cannot be read, the directory keeps its heading, its name or district search
box and its filters, and one line replaces the cards: "Couldn’t load legislators", with
**Try again**. The message sits where the first card would have been
and the page keeps the height it had a moment earlier, so nothing below it jumps up the
screen ([#2011](https://github.com/alethical-org/alethical/issues/2011)).

## Lasting source of truth

This guide owns the profile's product behavior. The shared visual and accessibility rules
live in [`design-principles.md`](../design/design-principles.md). Exact rendering lives in
`LegislatorProfileWebScreen.tsx`, `LegislatorProfileMobileScreen.tsx`, and the shared
legislator components. Design previews are temporary working files and are not permanent
product records.

## Before a new term

On both sites, **Incoming Legislators** shows the next roster separately from
current service. Search by name or district. On Alethical.com, Current, Incoming
and Past use the same photo cards. Every Incoming card opens a page on Alethical: the
current profile of a returning member, or a new member's own page. When the state record
cannot be matched to exactly 1 person, the card opens the Legislative Reference Library
record instead. Alethical.AI links incoming names to the Library.
Switching lists keeps the name or district you typed and, on Alethical.com, the chamber
and party you chose.
Incoming search saves the address as you type so Back works even if you open the
state record immediately. Returning to the tab or reconnecting rechecks the profile
and roster after 5 minutes. A failed profile read withholds office details until a
successful read. There is no separate on-screen countdown. The verification hold
also applies on direct profile visits during the change of Legislature.
The list gives its source and the date it was checked. A scheduled start
does not confirm someone took office. Once the new membership is verified,
look under **Current** (**Current Legislators** on Alethical.AI) for the full profiles. A seat with no
confirmed member on file does not establish a vacancy. **Past Legislators** keeps earlier profiles
and service already on file. It does not cover all of Minnesota history.
