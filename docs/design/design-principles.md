# Alethical design principles — the green system

<!-- describes: apps/frontend/src/components/ArticleTitleText.tsx, apps/frontend/src/components/ResearchBlockTable.tsx, apps/frontend/src/components/shortPosts/ShortPostArticle.tsx, apps/frontend/src/components/shortPosts/ShortPostChart.tsx, apps/frontend/src/screens/redesign/ResearchScreen.tsx, apps/frontend/src/components/VoteCountLinkChip.tsx, apps/frontend/src/components/GoBackLink.tsx, apps/frontend/src/components/LinkArrow.tsx, apps/frontend/src/components/ChangeBlock.tsx, apps/frontend/src/components/auth/LoadingButton.tsx, apps/frontend/src/components/auth/SignInDialog.tsx, apps/frontend/src/components/billDetail/BillTrackButton.tsx, apps/frontend/src/components/billDetail/SourceLine.tsx, apps/frontend/src/components/billDetail/billTrackButtonAppearance.ts, apps/frontend/src/components/lobbying/LobbyingPageFrame.tsx, apps/frontend/src/components/search/BillResultCard.tsx, apps/frontend/src/hooks/useHistoryScrollRestoration.ts, apps/frontend/src/hooks/useResponsive.ts, apps/frontend/src/navigation/links.ts, apps/frontend/src/navigation/webHistory.ts, apps/frontend/src/screens/redesign/HomeSignedOutScreen.tsx, apps/frontend/src/theme/browserFill.ts, apps/frontend/src/theme/tokens.ts, apps/frontend/src/theme/primitives.tsx, apps/frontend/src/theme/pageBackground.ts, apps/frontend/src/lib/socialLinks.ts -->

> **What this is.** The written design intent behind Alethical's green visual system: what
> the product should feel like, and the visual/interaction rules that get it there. It is the
> single source of truth for the green system, which replaced the earlier Newsprint identity.
>
> **2 jobs.** (1) A **brief to hand to the design tool** at the start of any preview so its output
> starts on-brand instead of drifting to a generic default. (2) A **reference for building and
> reviewing** screens in the RN/Expo codebase.
>
> **Scope — visual & interaction only.** Voice and copy are owned by `docs/design/ui-copy-guide.md`;
> what a screen may _claim_ is owned by `.claude/rules/grounded-answers.md` (a line must be true
> before it can be on-brand). Exact token values are owned by `apps/frontend/src/theme/tokens.ts`
> — this doc describes _character and intent_, never a parallel value sheet (it would drift;
> generate a value sheet from the file if one is ever needed).
>
> **Sources of truth:** `apps/frontend/src/theme/tokens.ts` + `theme/primitives.tsx` (implemented
> system) · this guide (shared visual and interaction rules) · the feature guides under
> `docs/product-onboarding/` (screen behavior and copy). MVP is **responsive web** (desktop + mobile
> web); native is deferred ([#91](https://github.com/alethical-org/alethical/issues/91)).
>
> **Build-truth pin for the rules added 14 Aug 2026:** code and the rendered production site were
> checked at commit [`67db903a`](https://github.com/alethical-org/alethical/commit/67db903a9300340c8b8a35cc53a8db55b4435a05).

## Research navigation and copy

Give each research area one clear path to each core task. Use a separate tab when readers approach the records with a different question. Put narrower choices with the records they affect. State the geographic scope once where it applies. Keep official names, source wording and distinctions that change what a reader can conclude.

When peer groups can grow, make each group discoverable before the first long list. Use tabs when readers switch between peers and links when seeing both groups serves the task. Keep every tab visible and selectable, in its usual order, even when it has no records or every tab is empty. Explain the empty result inside the selected tab. Design and review with long, uneven and empty lists on phone, tablet and desktop. Compare each changed label with its neighbors and cut words that add no meaning.

## 1. What Alethical should feel like

Alethical shows people the public record of their own government. The design has one job: make
that record feel **trustworthy, legible, and unmistakably neutral**. Every visual choice serves
credibility first.

- **Records-first, not app-flashy.** This reads like a trustworthy public institution presenting
  facts, not a consumer app selling excitement. When a choice trades credibility for flash,
  credibility wins.
- **Calm chrome, confident content.** The interface is quiet so the information is loud. The
  product's voice can be bold in _words_ (`ui-copy-guide.md`), but the _surfaces_ those words sit
  on stay calm — bold headline, restrained page. The chrome never competes with the content.
- **Clarity over density, but honest about volume.** Legislative data is dense; we make it
  scannable through hierarchy and whitespace, never by hiding how much there is.
- **Nearby text earns its place.** Remove repeated labels, values, dates and explanations
  when the remaining content still makes sense on its own. A chart with readable labels
  and values does not need a paragraph below it repeating those same facts. Supporting
  text adds an interpretation, source, limitation or other necessary context. Preserve
  distinct periods, units and qualifications where needed to avoid ambiguity. Keep the
  information available as text and usable with a screen reader without announcing the
  same chart data twice. This rule was approved on 26 September 2026; wording guidance
  is in [ui-copy-guide.md](ui-copy-guide.md#avoid-redundant-nearby-text).
- **Describe the reader's result.** Use familiar labels for what people receive, keeping
  technical machinery out unless it helps them decide or act. Political-mail text is a
  case: use a reader-facing heading such as “Text from your mail”, not “Machine-read
  text”. Reading copy may omit clear extraction artifacts, but keeps meaningful words,
  numbers and qualifications. Never guess missing words or silently repair uncertain
  readings. Keep raw extraction and exact source quotations privately, and source photos
  within their access boundary. Separately recorded display normalization may correct
  clear sentence-boundary punctuation without changing substantive words. Omit garbled
  fragments as whole uncertain spans so removing a qualifier cannot reverse meaning.
  Show one concise incompleteness notice for the reading section, not a marker for every
  gap; omit empty completed text disclosures while retaining original-photo access. Name
  glare, cropping or another cause only when evidence supports it. A software failure
  must not become an unsupported claim that the person took a poor photo. Design
  handoffs and reviews check the result, gaps and useful recovery together.
- **Neutral by construction.** Layout, color, and emphasis describe records; they never editorialize.
  We don't use visual weight to imply a position (see `grounded-answers.md` rule 3, grounded
  neutrality). Green is the brand, not a partisan signal.
- **Accessible because it's public.** This serves everyone, so accessibility is a baseline
  requirement, not a finishing polish (see §3).

## 2. The green visual system

Character summary. **Exact values live in `tokens.ts`** — read it for hex, scale, and spacing.

- **Branding inside website posts and standalone reports.** Inside posts viewed on
  Alethical, including their recreated graphics, use the approved Alethical symbol
  without the “ALETHICAL” wordmark. The website already identifies the publisher.
  Place the symbol where it fits the approved composition and gives the post a clear
  Alethical identity, with comfortable clear space; it need not repeat on every graphic.
  Use the approved symbol asset rather than cropping or rebuilding the full wordmark.
  Standalone PDF reports retain both the symbol and wordmark because readers may view
  them outside Alethical. This distinction concerns branding within post content, not
  the shared website header. The approved implementation and release are recorded in
  [short-posts-screen-plan.md](../operations/short-posts-screen-plan.md).
- **Color intent.** A light, warm-neutral page with a soft green radial wash on wider screens and a
  plain warm-neutral background on phone widths; green is the single brand accent, used with intent
  (brand fills, CTAs, links, focus), not sprinkled. Text is a
  near-black **green-tinted ink**, not pure black, so the page reads warm and calm. A purple accent
  is reserved specifically for the "Grounded Ask" / AI affordance and focus — it is a _meaning_, not
  decoration. A red ramp is reserved for genuine danger/veto status. Green fills carry **dark ink
  text, never white** (a deliberate contrast choice — see §3).
- **Campaign services presentation.** `/services` uses the approved black background,
  light text and green accents inside its customer presentation. It has 1 dedicated
  dark header with a home-linked wordmark, section links and Contact Us, followed
  by the existing dark footer. Browser printing uses the approved white branding and
  5 portrait sheets with both audiences visible; the screen remains dark. Other routes retain their shared navigation. This is a scoped exception, described in
  [services-guide.md](../product-onboarding/services-guide.md), not a restyle of record pages.
- **Green roles on light surfaces.** UI-sized green text, including links such as
  `revisor.mn.gov →`, uses `text.greenOnLight` (`#0f7a45`). SVG strokes/fills use
  `brand.graphics` (`#149d5b`), and large bold display text may use
  `brand.display` (`#149d5b`). The values intentionally differ: small letterforms lose apparent
  color at their anti-aliased edges, so the darker token makes them read like the brighter display
  and graphic green. Green text on dark surfaces and green button fills are separate roles.
- **Track is one black-to-mint toggle, not a separate Untrack treatment.** Its known off state is
  the `#11150f` active-control fill with white type and a plus; pressing the same button changes it
  to the mint “Tracked” state with a check. Pressing that state again removes the bill. There is no
  separate “Untrack” button or danger treatment. Black is **not** reserved to Track: the built
  filter system uses the same active-control fill, while Track's black treatment still keeps this
  action distinct from green primary buttons. The size ladder is deliberate: bill page desktop is
  16px type / 12px radius, bill page phone is 15px / 10px, and compact cards are 14px / 10px.
  The 3 variants differ in type, spacing, and weight without dropping below a 44px target. Source:
  [`billTrackButtonAppearance.ts`, `trackButtonAppearance` and `trackButtonSize`, pinned at `67db903a`](https://github.com/alethical-org/alethical/blob/67db903a9300340c8b8a35cc53a8db55b4435a05/apps/frontend/src/components/billDetail/billTrackButtonAppearance.ts#L3-L81)
  and [`BillTrackButton.tsx`, `BillTrackButton`, pinned at `67db903a`](https://github.com/alethical-org/alethical/blob/67db903a9300340c8b8a35cc53a8db55b4435a05/apps/frontend/src/components/billDetail/BillTrackButton.tsx#L57-L185).
  The shared black filter role is visible in
  [`searchPieces.tsx`, `ClearAllButton`, pinned at `67db903a`](https://github.com/alethical-org/alethical/blob/67db903a9300340c8b8a35cc53a8db55b4435a05/apps/frontend/src/components/search/searchPieces.tsx#L1001-L1025)
  ([applied styles](https://github.com/alethical-org/alethical/blob/67db903a9300340c8b8a35cc53a8db55b4435a05/apps/frontend/src/components/search/searchPieces.tsx#L1835-L1849)).
  Measured on the rendered site at that commit: 16px / 12px on desktop, 15px / 10px on a 375px
  phone viewport, 14px / 10px on the same viewport's result cards, and one control announced as the
  same pressed toggle in both label states ([#1013](https://github.com/alethical-org/alethical/issues/1013)).
- **OMNIBUS is a ghost qualifier, not a second bill-code badge.** It has transparent fill, the
  `omnibus.ghostBorder` amber outline, and `omnibus.text` label, with the small balance glyph and
  uppercase word set in the interface face (Libre Franklin). Its 8px radius deliberately steps
  outside both the monospace record-label texture and the chip-radius family: it must read as a
  plain-language qualifier attached to the bill, while the solid amber monospace badge remains the
  bill's recorded identity. The ghost treatment keeps the qualifier visibly quieter than that code
  badge. Source: [`BillResultCard.tsx`, `OmnibusPill` and its styles, pinned at `67db903a`](https://github.com/alethical-org/alethical/blob/67db903a9300340c8b8a35cc53a8db55b4435a05/apps/frontend/src/components/search/BillResultCard.tsx#L129-L145)
  ([applied styles](https://github.com/alethical-org/alethical/blob/67db903a9300340c8b8a35cc53a8db55b4435a05/apps/frontend/src/components/search/BillResultCard.tsx#L603-L620)).
  Measured on the rendered bill-search cards at that commit; the accessible name is “Omnibus bill”
  and the visible label is “OMNIBUS” ([#592](https://github.com/alethical-org/alethical/pull/592)).
- **Party is neutral identity, never a color role.** Every party badge spells out the party name
  ("Republican" / "Democratic-Farmer-Labor") and uses a neutral `#f1f1f4` fill with no border and
  `#4f5651` text. The badge is fully rounded, uses Libre Franklin at weight 700 with `0.06em`
  letter spacing, and never wraps. Large-screen padding is 6px × 14px at 14px type; phone padding
  is 5px × 12px at 12px type. Never use party-specific red/blue or Alethical's green action color
  for party identity. Committee leadership badges are a separate role and keep their mint fill,
  green border, and green text.
- **Type.** One humanist sans (**Libre Franklin**) does titles, body, UI, and numbers.
  Amounts, dates, counts, percentages, and registration numbers use Libre Franklin with
  equal-width digits (`fontVariant: ['tabular-nums']`), not a font with dotted or slashed
  zeros. Monospace (**JetBrains Mono**) remains available for text-only small labels and
  explicit code. Hierarchy comes from weight and size, not from decorative fonts.
  **Every future Design handoff follows this number rule.** When a drawing uses dotted or
  slashed zeros, the current coding agent replaces that numeric font with Libre Franklin
  and equal-width digits during the build, without another approval. Preserve the intended
  size and weight unless a separate approved change requires otherwise. Existing screens
  outside the task's scope do not need a separate migration to complete that handoff.
  **Alethical.AI exception.** Alethical.AI uses Inter for titles, body, controls and
  numbers, including return links, with equal-width digits for numeric values. Keep its
  approved text-only label and wordmark faces. This Alethical.AI-specific choice takes
  precedence over this guide's Libre Franklin requirements; the public civic site
  keeps Libre Franklin. It does not authorize a frontend build or a font migration.
- **Selected content tabs use one green underline everywhere.** Every horizontal content-tab
  row uses a 3px `brand.base` green underline on the selected tab. Inactive tabs reserve the
  same 3px space with a transparent line so the row never moves when the selection changes.
  Selection never adds a purple outline: a pointer click leaves only the green underline.
  Keyboard navigation still receives the sitewide purple `:focus-visible` ring, which marks
  keyboard focus rather than selection and matches the legislator-profile tabs.
  This applies to bill, legislator, committee, donation, payment, and future content tabs at
  every screen width. Navigation bars remain navigation bars and keep their own selected-state
  treatment. **Every future Design handoff follows this tab rule.** When a drawing omits the
  selected underline, shows it in another color, or adds an outline to the selected state, the
  current coding agent restores the shared green underline without a selected-state outline
  during the build and without another approval. Preserve the drawing's spacing, type, and
  other state changes unless a separate approved change requires otherwise.
- **Shape.** Softly rounded, never sharp and never pill-everything: cards and inputs ~12px radius,
  small chips/badges smaller, full pills only for genuinely pill-shaped controls. Rounded = approachable
  and modern; restrained radius = still serious.
  **On a filtering surface, radius carries meaning and is not a taste call.** A **full pill (999px)**
  belongs to the _applied-filter_ layer — the active-filter chips and any "Clear all" that acts on
  them. A **rounded rect (11–12px)** belongs to the controls you use to _build_ a query — segmented
  chamber control, status and session dropdowns, the Omnibus toggle, the ISSUES chips, sort. One
  action also gets one label, one fill, and one shape wherever it appears: the Search Bills empty
  state repeats the chip row's "Clear all" verbatim, as a black pill, because both are on screen at
  once and two names for one action make the user wonder whether one of them spares their search text
  ([#720](https://github.com/alethical-org/alethical/pull/720)).
- **[Year filters](#year-filters) share 1 state treatment everywhere.** Apply it to
  **All years** too. An unselected year keeps its surface's
  accepted white background, neutral boundary, shape, spacing, and type. Pointer hover changes
  that boundary to `brand.base` green. The selected year keeps the black active-control block
  with white text, including while hovered, and a pointer click adds no purple outline. Keyboard
  navigation still receives the sitewide purple `:focus-visible` ring on top of the current
  unselected or selected state. This applies to every year filter at every screen width,
  including campaign-money, outside-spending, committee-history, and future year choices.
  A compact Year menu keeps its accepted closed-menu shape: its boundary turns green on
  pointer hover, pointer focus adds no outline, and keyboard focus adds the same purple ring.
  The black selected block applies wherever the years are shown as separate choices; the
  browser or operating system owns the selected row inside an opened compact menu.
  **Every future Design handoff follows this year-filter rule.** When a drawing adds a purple
  selected-state outline, changes the selected block, or omits the green hover boundary, the
  current coding agent restores these shared states during the build without another approval.
  Preserve the drawing's accepted shape, spacing, type, and other states unless a separate
  approved change requires otherwise.
- **Campaign-money year choices share 1 layout and coverage treatment.** On
  `/money/committees/<slug>` and `/legislators/<name>?tab=money`, show every year from 2015
  through the current calendar year, newest first, in 1 wrapping group. Use 1 normal-weight
  **Year** label, normal weight 400 Libre Franklin numerals with equal-width digits, 10px rounded
  rectangles and targets at least 44px tall. A dashed border still identifies itemized-only
  coverage from the held response; year availability never promises a report exists.
- **Campaign-money summaries use 1 quiet surface.** Money in, Money out and any
  additional financial summary card use the same grey `c.tile` surface as the profile.
  The `/money/committees/<slug>` header is white; its grey financial summaries retain
  their distinct role. Filing explanations use the available width inside their card
  and wrap naturally on phones, without a separate narrow maximum width.
- **Text below rounded cards.** A footnote, gloss, caveat, or trailing action row placed underneath a
  rounded card or card group starts 17px inside the group's left edge (`spacing.underCardText`). The
  inset keeps the line visually attached to the rounded shape. It applies on web and mobile. It does
  not apply to headings above cards, text inside cards, or full-width page furniture such as source
  lines.
- **Roll-call reference chips.** A vote shortcut in card metadata is one outlined white link with a
  tally glyph, monospace type, and the uppercase recorded count ("1 VOTE" / "3 VOTES"). It is absent
  when the count is zero. Never use the old green fill or the instruction "VIEW VOTES": the count
  tells the reader what is there, while the outline, type, and glyph distinguish the link from an
  issue label without relying on color alone. On phones, its 44px target comes from a minimum height,
  not inflated vertical padding. The shared implementation is `VoteCountLinkChip`; the action
  timeline's per-action "View votes →" text link is a different element and stays unchanged.
- **Every green trailing destination-link arrow uses the Board-refund treatment (17 Sep 2026).** The
  approved example is “The Board’s refund summaries” on the legislator money page. Draw the arrow
  with [`LinkArrow.tsx`](https://github.com/alethical-org/alethical/blob/main/apps/frontend/src/components/LinkArrow.tsx):
  a 19×19 box, `#0f7a45` stroke, 1.8px line, rounded ends and joins, and the shared path in that
  component. Use `GreenLinkArrow` with the shared centered row (`linkArrowRow`) for a simple label,
  or `LinkArrowLabel` when the label can wrap. `linkArrowRow` centers a separate arrow beside the
  complete label. `LinkArrowLabel` keeps the final word and arrow in one unbreakable group, then
  centers the arrow against that word's own line. The shared component therefore handles different
  text sizes and wrapping without a page moving the arrow up or down. Both keep the arrow 6px after
  the label. Do not type `→` or `↗`, draw a local copy, change its size, invent a different gap, or
  add `top`, `bottom`, a vertical margin, `translateY`, or `verticalAlign` to a page's arrow. If a
  Design drawing shows another arrow treatment or local vertical adjustment, this approved treatment
  wins and the build corrects the drawing. The `mobileLinkArrows.test.ts` check rejects typed link
  arrows, old local link drawings, and page-specific link-arrow vertical adjustments, while allowing
  the restored on-screen action treatments below.
- **Candidate search and profile links keep their approved higher inline position.**
  The candidate surfaces use the shared 19px geometry and 6px gap with
  `LinkArrow`'s `candidate-inline` placement (`vertical-align: -0.26em`). This is
  the scope of the approved newer arrow position. Other surfaces keep the
  standard centered treatment. Return links retain the 18px chevron and 9px gap.
- **A link's underline covers every word and the spaces between them, including the final word
  beside its arrow.** Keep each link's accepted always-visible or hover/focus-only underline
  behavior. A simple flex link with a separate arrow holds the whole label, including visually
  hidden words, in one text span;
  underline that span, not the flex parent or separate word items. `LinkArrowLabel` carries the
  decoration across its final-word group when a label wraps. A return link keeps its separate
  18px left chevron and 9px gap, with its whole label in one span. The chevron, trailing arrow, and
  their gaps remain undecorated. During design review and build, inspect every affected text link and its sibling
  links in the working browser at rest, on pointer hover, and with keyboard focus. Check that the
  underline is continuous through spaces and that the arrow stays bare; never copy a partial
  underline from a Design drawing.
- **Add pointer hover only where the live control lacks it (25 Sep 2026).** Preserve an
  existing hover even when it differs from this table. Use these treatments only for a mouse or
  trackpad on computer and tablet widths, never for a touch tap, and keep busy or disabled
  controls from suggesting an available action. Keyboard focus keeps its independent purple
  2px ring. Hover does not resize a control or move surrounding content.

  | Live control | Hover when missing |
  | --- | --- |
  | Green filled button | Fill and border `#28bf71`. |
  | White outlined button, including pagination | Background `#f7f8fa`; border `rgba(17,21,15,0.3)`. |
  | Dark filled button | Fill and border `#000000`. |
  | White clickable card | Border `rgba(45,212,126,0.85)`, shadow `0 22px 46px rgba(17,21,15,0.14)`, and a 3px lift over 0.16s; reduced motion removes the lift. |
  | Green-wash clickable card | Border `#8fd3ae` and shadow `0 16px 36px rgba(15,122,69,0.16)`; no lift. |
  | Unselected chip or segment | Background `#f1f3f2`; border `rgba(17,21,15,0.3)`. |
  | Icon button | Background `#f1f3f2`; strengthen an existing border to `rgba(17,21,15,0.3)` without adding one. |
  | Text link in the dark footer | White words with underline; social-icon background `rgba(255,255,255,0.08)`. |
  | Existing red removal or report control | Background `#fdecec`; border `#c0392b`; text unchanged. |

  Inactive content tabs gain a near-black 3px line inside their existing box and near-black
  words; the selected tab stays unchanged. An unselected year gains the green `#2ed47e`
  border; the selected year stays unchanged. A plain-text action with no resting underline
  underlines only its words. One already underlined at rest thickens its underline to 3px;
  arrows and gaps stay undecorated. A plain destination link on a light surface turns
  `#0f7a45` to `#11832b` and underlines every word, without underlining its arrow. If the
  live control fits none of these kinds or another approved treatment, leave its appearance
  unchanged and ask Design for the visual choice.
- **The rule standardizes arrows that already exist; it does not add them.** A green link whose
  accepted surface has no trailing arrow keeps no arrow. Back arrows, disclosure chevrons, and
  arrows used as data or diagrams are outside this rule.
- **On-screen actions keep their own appearance (17 Sep 2026).** This treatment applies
  to links that open another internal or external page, not controls that act on the current
  screen. Preserve an action's accepted arrow presence or absence, drawing, size, spacing,
  and alignment. On light surfaces, ordinary action labels use near-black `#11150f`
  (`text.primary`), and any existing trailing arrow uses the same color. Keep this neutral color
  on hover, focus, and press; retain the control's existing focus ring and other state feedback.
  This includes Show earlier years, Show the next 30, Show more
  payments, retry, expand/collapse, filters, year selection, and jumps to another section of the
  same page. An action may already have an arrow; that does not make it a destination link.
  A URL that saves a filter, year, tab, or scroll target does not change that
  distinction. Inspect what the control does, not just whether it has an `href`. Use the shared
  destination-link arrow helpers only for destination links. During Design review and build,
  apply the approved Board-refund treatment to destination arrows and preserve action controls
  separately; never sweep both into 1 styling rule.
  Preserve existing colors on filled/dark buttons, selected controls, and disabled states rather
  than assigning those states 1 universal color. Contents lists keep their established gray
  inactive items and black active/hover treatment. Supporting-text gray is not the default for
  ordinary action labels. Green remains available for brand fills, selected-state indicators,
  and destination links; it is not an exclusive signal for navigation across the whole interface.
- **Row selection.** When a row offers a checkbox, align the box with the first line of
  its label and leave room between them. In drawings and build review, check short and
  wrapped names on phone, tablet and desktop. Selecting the box and opening a linked
  name are separate actions.
- **Optical centering for icon + label buttons.** Judge both the visible label and the
  whole icon-label group within the control. A mathematically centred group can still
  make its label look pushed aside, especially when a check appears only after selection.
  Exact label centering is not a universal answer either. Design chooses the smallest
  placement adjustment that makes the label and icon feel balanced together.

  Correct the container, spacing or icon placement, never the glyph's viewBox or scale
  just to compensate for alignment. Preserve approved type, glyph weight, button size,
  hit area and focus treatment. Review the actual rendered marks, not only their boxes.
  Our 24-unit icons often have inset marks (the ✕ runs 6,6 → 18,18; chevrons 6 → 18;
  the plus 5 → 19). At 13–17px, that can leave about 3px of empty outer box. For those
  matching glyphs and padded controls, these are starting examples, not universal offsets:
  - **Leading icon + label:** trim 3px off the left (`padding: 8px 14px 8px 11px`).
  - **Label + trailing icon:** trim 3px off the right (`padding: 11px 15px 11px 18px`).
  - **Leading and trailing icons:** symmetric spacing can balance their insets; inspect
    the actual pair rather than assuming different glyphs cancel.
  - **Icon-only controls and icons in their own tiles:** keep the glyph centred in its
    own box; label-padding corrections do not apply.

  Full-width centred controls and rows without horizontal padding still need visual
  review. Do not exempt them because a formula centres the group, or pull a glyph outside
  the content area to compensate. When an icon appears in only one state, compare that
  state with the text-only state and neighbouring choices. Avoid a distracting label jump;
  reserve room or adjust placement as the approved treatment requires.

  Every affected Design review and build review checks leading, trailing and state-only
  icons explicitly. Compare selected and unselected states, Yes and No or other sibling
  labels, and applicable busy, retry and success states at the product's layout bands,
  narrow widths and enlarged text. Inspect visible balance, edge clearance, wrapping and
  transitions in the render. A passing centre-coordinate measurement alone is not a pass.
  Record uninspected cases and resolve visible imbalance with Design before accepting it.
  Apply this to new or changed controls, including account navigation, Sign out,
  Track/Tracking and Continue with Google; this does not authorize an unrelated sitewide
  retrofit. Keep Design's saved rule, drawings and build notes aligned with the decision.

- **A corner close control is inset by its own button box, never by the ✕ inside it.** Give the
  button at least 16px of clear space from every nearby surface edge, and use the same inset from
  the top and side so its corner placement reads as deliberate. A phone sheet uses its own side
  padding for both insets; a desktop dialog uses 20px from the top and right. Keep the button at its
  existing size, fill, radius, and label. When a sheet has a grab handle, the handle stays above the
  button's top edge. Make that room with a fixed-height header, not a smaller button or a button
  outside the content padding, so validation, busy, success, and banner states cannot move it.
  Current owners are the shared sign-in and password container
  ([`SignInContainer.tsx`](https://github.com/alethical-org/alethical/blob/main/apps/frontend/src/components/auth/SignInContainer.tsx)),
  the phone account sheet
  ([`AccountControl.tsx`](https://github.com/alethical-org/alethical/blob/main/apps/frontend/src/components/auth/AccountControl.tsx)),
  the phone menu drawer
  ([`primitives.tsx`](https://github.com/alethical-org/alethical/blob/main/apps/frontend/src/theme/primitives.tsx)),
  the shared phone, tablet and desktop sharing panel
  ([`SharePanelContent.tsx`](https://github.com/alethical-org/alethical/blob/main/apps/frontend/src/components/share/SharePanelContent.tsx)),
  and the chat citation panel
  ([`ChatSessionScreen.tsx`](https://github.com/alethical-org/alethical/blob/main/apps/frontend/src/screens/ChatSessionScreen.tsx)).
- **Elevation.** Soft, low-spread shadows for gentle lift — the page feels like paper with light
  depth, not a stack of floating glass. Reserve the heavy multi-layer shadow for true overlays
  (nav dropdown, modals).
- **Motion.** Subtle and functional: quiet hover/focus transitions and gentle entrance, never
  attention-grabbing. Motion clarifies state; it is not a feature. Respect reduced-motion (§3).
- **Layout has 3 cases, not 2.** Phone is below 768px, tablet is 768px through 1099px, and desktop
  begins at 1100px. Tablet is designed as its own case, never a stretched phone: the same content
  may move from stacked phone actions to side-by-side tablet actions before the desktop composition
  takes over. The shared `Container` owns horizontal gutters only, switching from 24px to 56px at
  768px; it does not impose one site-wide maximum width or centering rule. Page-owned inner wrappers
  decide their own reading measure. Source:
  [`useResponsive.ts`, `useResponsive`, pinned at `67db903a`](https://github.com/alethical-org/alethical/blob/67db903a9300340c8b8a35cc53a8db55b4435a05/apps/frontend/src/hooks/useResponsive.ts#L3-L11),
  [`primitives.tsx`, `Container`, pinned at `67db903a`](https://github.com/alethical-org/alethical/blob/67db903a9300340c8b8a35cc53a8db55b4435a05/apps/frontend/src/theme/primitives.tsx#L106-L117)
  ([applied gutter styles](https://github.com/alethical-org/alethical/blob/67db903a9300340c8b8a35cc53a8db55b4435a05/apps/frontend/src/theme/primitives.tsx#L1051-L1054)), and
  [`HomeSignedOutScreen.tsx`, `HomeSignedOutMobile`, pinned at `67db903a`](https://github.com/alethical-org/alethical/blob/67db903a9300340c8b8a35cc53a8db55b4435a05/apps/frontend/src/screens/redesign/HomeSignedOutScreen.tsx#L1190-L1198).
  Measured on the rendered site at 375px, 900px, and 1280px: phone and tablet share content but not
  composition, and the desktop navigation arrives only at the third case
  ([#1034](https://github.com/alethical-org/alethical/issues/1034)).
- **In a wrapping label + control row, the labels yield and the control holds the right edge.** The
  label group takes the remaining width, permits shrinking, and wraps inside itself (`flex: 1`,
  `min-width: 0`); the one interactive control does not shrink and uses an automatic left margin.
  Never let that control wrap onto a line of its own. The result-card identity row proves the rule:
  at 375px it has 265px of content width, too little for the 166px progress unit and 107px Track
  control to share a row, yet 2 labels still wrap without moving Track. Source:
  [`BillResultCard.tsx`, `BillResultCard`, pinned at `67db903a`](https://github.com/alethical-org/alethical/blob/67db903a9300340c8b8a35cc53a8db55b4435a05/apps/frontend/src/components/search/BillResultCard.tsx#L297-L320)
  ([#596](https://github.com/alethical-org/alethical/pull/596)).

## 3. Interaction & accessibility baseline

Non-negotiable for every screen. These are platform-agnostic principles adapted from Vercel's
**Web Interface Guidelines** (MIT — see attribution) and reconciled to our RN/Expo, web-first stack.
On web, `react-native-web` maps _most_ RN accessibility props to real ARIA — so these are checkable
on the rendered site and fixable in RN. **`accessibilityState` is the exception, and it is a silent
one: see the box below before writing one.**

Every search uses search as you type (live search): typing or deleting updates results,
clearing restores the unfiltered view, and Search or Enter still applies immediately.
Apply the shared [Search and result updates](https://github.com/euglopi/tool-settings/blob/main/shared/guides/search-interactions.md)
rule to new search, Design prompts, reviews and authorized builds. Its interaction and
acceptance requirements apply even when a drawing is silent; the authorized Design
record update carries settled corrections into drawings, notes and saved rules.

Instant search result lists use one selection treatment everywhere. Each row is at least 48px tall,
uses 10px horizontal padding and reserves a transparent 2px border with a 10px radius. Hover and
keyboard movement replace that transparent border with bright green (`#2ed47e`) around the 1 current
result. The result keeps its white background, text weight and text color, so the border is its only
visual change and no row moves. Row text is 16px at weight 500; a trailing count is 14px at weight
600 and does not shrink. The line accompanies `aria-selected`; it does not replace that spoken state.
The list scrolls vertically within its own maximum height and hides horizontal overflow. Long row
names wrap inside their available width instead of creating a horizontal scrollbar.

> **Marking a control disabled, busy, expanded or selected — read this first.**
>
> **`accessibilityState={{ disabled, busy, expanded, selected }}` renders nothing on web.** No
> attribute, no error, no warning, no type complaint: react-native-web 0.21 does not carry that prop
> to the DOM at all. So a control marked this way tells a screen reader nothing, while
> `accessibilityRole="button"` separately makes it a keyboard tab stop — a "disabled" control that
> is reachable by Tab and announces as an ordinary working button. It survived in four places
> because nothing anywhere fails
> ([#1013](https://github.com/alethical-org/alethical/issues/1013),
> [#1025](https://github.com/alethical-org/alethical/issues/1025)).
>
> **The plain ARIA prop works, and it is what to write for `expanded` and `selected`.**
> `aria-expanded`, `aria-selected`, `aria-disabled` and `aria-busy` are ordinary props on any
> View/Pressable, typed by React Native itself and honoured on both platforms. Measured:
> `aria-expanded={open}` on the Search Bills sort trigger renders `aria-expanded="true"`, where the
> `accessibilityState` it replaced rendered nothing.
>
> **`selected` almost never becomes `aria-selected`, though — pick per control
> ([#1036](https://github.com/alethical-org/alethical/issues/1036)).** `aria-selected` is only
> meaningful inside a `listbox`, `tablist`, `grid` or `tree`. The `/services` audience chooser
> is a complete `tablist`, so its tabs use `aria-selected` with arrow, Home and End navigation
> and a linked `tabpanel`. The 15 ordinary controls reviewed in
> [issue 1036](https://github.com/alethical-org/alethical/issues/1036) needed:
>
> | The control                                                                                                                      | Write                                                                                             | Why                                                       |
> | -------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------- | --------------------------------------------------------- |
> | Marks where you are — nav rail, mobile tab bar, bill tabs, section rail, jump chips, the chosen row in a filter or sort dropdown | `aria-current` (`"page"` for a URL, `"location"` for a spot in the page, `"true"` in a plain set) | Says which one is current, promises no keyboard behaviour |
> | A toggle that stays on — Track, roll-call and chamber filters, Omnibus only, issue pills, chat citations                         | `aria-pressed`                                                                                    | It is a toggle button, and that is the attribute for one  |
> | Anything else                                                                                                                    | nothing                                                                                           | Silence beats a state claim that is not true              |
>
> **Two of those three are unchecked by TypeScript, so a typo ships.** `aria-current` and
> `aria-pressed` are not in React Native's `ViewAccessibility.d.ts`; they compile with any value at
> all. Measured: `aria-expanded={12345}` is a compile error, `aria-current={12345}` is not. The
> guard is `apps/frontend/src/lib/__tests__/ariaStateProps.test.ts` plus opening the page.
>
> **`accessibilityLabel` REPLACES the visible text for a screen reader; it does not add to it.**
> This is how the Search Bills filters hid their own state: the button read "All statuses" on screen
> and its computed accessible name was "Filter by status", so the current filter was announced
> nowhere. If the visible text carries a value, the label has to carry it too
> ("Filter by status: All statuses"). The reverse also applies — where the visible text is already a
> complete, natural name, adding a label only makes it worse, which is why the sort trigger has none
> and reads "Sorted by legislative progress" rather than "Sort results, sorted by …".
>
> **A decorative glyph inside a control lands in its accessible name.** Measured: a "✓" marking the
> chosen dropdown row produced the computed name "All statuses ✓", which a screen reader reads out
> as "check mark" on top of the `aria-current` that already said it. Put `aria-hidden` on any text
> node that is a picture rather than a word.
>
> **Read the computed accessible NAME, not the attributes** — CDP's
> `Accessibility.getPartialAXTree`, or the Accessibility pane in devtools. Both traps above are
> invisible in an attribute dump, and the second review of this work caught the first one precisely
> because it stopped reading `aria-label` and started reading `name`.
>
> **And read the VISIBLE copy of the nav, because a phone page holds 2.** The route stack keeps the
> previous screen mounted, so a phone page has 2 top bars in the DOM and 2 hamburgers, and the first
> one a `querySelector` returns is the invisible one belonging to the screen underneath. Opening it
> renders a real drawer over the page whose rows describe that other screen, so its current-page
> mark is correctly absent — measured on production `/read`, 27 Aug 2026, where the first hamburger
> gave 0 elements carrying `aria-current` and the visible one gave 1. **A reading of the wrong copy
> looks exactly like a missing attribute.** Filter to `getClientRects().length > 0` and take the
> last match. No reader can reach the hidden copy: its ancestor is `display: none` **and**
> `aria-hidden="true"`, so it is out of the accessibility tree and out of the tab order. This is why
> `apps/frontend/src/theme/__tests__/navCurrentPage.test.ts` pins the mark in the source rather than
> in a browser.
>
> **For "this control is unavailable", use the one helper instead: `useUnavailableControl`**
> (`apps/frontend/src/components/billDetail/interactions.ts`). Spread its ref onto the node. It
> sets `aria-disabled`, optionally `aria-busy`, and `tabindex="-1"`, and — the part a plain prop
> cannot do — **clears them again when the control becomes usable**, which matters for a button
> that recovers in place rather than unmounting. One mechanism for all four sites beats a rule with
> an exception in it. Used by the Track button's "checking" form, the sign-in dialog's "Connecting"
> state, and the two dropdown rows that name something not built yet.
>
> **Why not just `aria-disabled` as a prop there too?** Measured: react-native-web turns it into a
> real native `disabled` attribute, which makes the browser _drop focus_ off the element. That is
> right for a row nobody ever focuses and wrong for a button someone just pressed — the reader gets
> thrown out of the very control whose new state they need to hear. Verified with the helper: focus
> stays on the sign-in button while it connects.
>
> **`accessibilityRole` is fine, including the roles you would not expect.** Measured: `menuitem`
> renders `role="menuitem"`, and `tab` renders `role="tab"`. Whether either _should_ be used is a
> separate question: our dropdowns are deliberately disclosures containing a labelled group
> of buttons, not ARIA menus, and the 3 incomplete `tab` sites were dropped in
> [#1036](https://github.com/alethical-org/alethical/issues/1036) — they rendered a real `role="tab"`
> with no `tablist` parent anywhere, and an ARIA tab promises arrow-key navigation and a roving
> tabindex those controls did not provide. `/services` now provides that complete tab behavior,
> including a linked panel. Both roles are a promise of keyboard behaviour, so use one only
> when its complete structure and keyboard behavior exist.
>
> **Never conclude any of this from the source.** Every claim above was wrong at least once when
> reasoned from the code: the same sweep that found the trap named the wrong component for it, and
> the `menuitem` finding started life as the opposite claim. Open the page and read the rendered
> attributes.

- **A heading without a level is an `<h1>`, so always write the level.** Measured in
  react-native-web 0.21 (`AccessibilityUtil/propsToAccessibilityComponent.js`): role `heading` with
  no `aria-level` returns `'h1'`. Nothing warns, so `accessibilityRole="header"` on a section label
  silently claims to be the most important heading on the page. Every heading therefore carries
  `aria-level={n}` — **the page's subject is the only 1, section labels are 2, anything nested under
  one is 3** — and the level follows the page's _structure_, never the type size, so a small-type
  section label in a sidebar is still a 2. Measured on production 11 Aug 2026 before the fix
  ([#1355](https://github.com/alethical-org/alethical/issues/1355)): a bill page carried **52**
  `<h1>` at phone width and a legislator profile **9**, with the person's own name not a heading at
  all — so heading navigation, which is how a screen-reader user skims, never reached the subject of
  the page. The guard is `apps/frontend/src/lib/__tests__/headingLevels.test.ts`.
  - **A screen kept in the back stack still ships its markup, so its `<h1>` lands in every other
    page.** React Navigation keeps Home mounted beneath a deep-linked bill or profile with
    `display: none`, which hides it from the accessibility tree (verified: it is absent from
    `Accessibility.getFullAXTree`) but not from a crawler that renders the page. So Home's hero
    headline takes its header role from `useIsFocused()` and is a heading only while Home is the
    visible screen.
- **Everything actionable is reachable and labeled.** Every control is keyboard-reachable in a
  sensible order; icon-only controls carry an accessibility label.
- **Focus is always visible.** A clear focus ring appears on every interactive element. Every
  editable text field, including search, find, Ask, address, and chat fields, uses the shared
  light-purple border and glow
  (`theme/fieldFocus.ts`) while the cursor is in them. Text fields never receive focus on page load
  or navigation; the visitor must tap one or reach it with the keyboard. Never remove focus styling
  without an equivalent replacement.
- **Destination cards and rows get 1 whole-item keyboard outline.** A card or row
  that opens 1 destination uses a 2px `#7c5cff` outline, offset 2px outside the whole
  item and following its corners. Square rows stay square. Keep enough space around
  the item, including inside scrolling menus, to show the entire outline. A title
  opening the same destination does not get a second outline or keyboard stop.
  Separate inner destinations and actions keep their own targets and focus feedback.
  Use keyboard-aware focus (`:focus-visible` on web); clicking or tapping and then
  going Back must not leave this keyboard-only outline showing. Preserve hover
  feedback without adding a second purple focus glow. Static cards containing several
  actions stay static. This rule does not replace the contribution-disclosure arrow
  treatment below or the typing feedback on text fields above.
- **Contribution disclosures keep the row clickable and focus the arrow.** In the
  shared **More on this year’s contributions** panel, **How Alethical confirmed this**
  and grouped outside-spender disclosures, the row remains 1 keyboard control with
  its visible name and expanded state announced. Its purple
  keyboard-focus ring surrounds the arrow's rounded 44px area, with the arrow centred
  inside. Do not add a second tab stop for the arrow. Where another disclosure uses
  a ring around its whole row, leave at least 12px of horizontal interior space
  between its text and ring. This rule does not request a sweep of unrelated controls.
- **Browser-filled values keep the field's own appearance.** Browser-filled auth email, password,
  and code fields; the signed-in account proof code; both legislator address fields; and Contact us
  name, email, and phone fields keep a white interior with the normal dark value and caret while
  preserving their existing border, focus ring, corners, and password Show/Hide seam. This is an
  explicit opt-in list. Search, chat, read-only, Contact us subject and message, and future fields do
  not inherit it automatically.
- **Contrast holds — and accessibility overrides the spec.** Body text and essential UI meet WCAG AA
  against their background (4.5:1 for normal text, 3:1 for large/bold ≥18.66px and for essential UI).
  The dark-ink-on-green-fill rule exists for this reason — bright green with white text fails contrast.
  `#149d5b` is legal only for SVG strokes/fills and large bold display text on light surfaces; it is
  about 3.5:1 on white and is not UI text. `#0f7a45` is the light-surface UI-text token and meets
  the 4.5:1 rule. Do not replace both with one value: the split preserves the same perceived green
  at small and display sizes.
  **When a prompt, mockup, or explicit instruction specifies a color that fails AA, nudge it to the
  nearest acceptable value rather than shipping the failing one — regardless of the original
  instruction.** Prefer converging on an existing AA-safe token so the fix stays **consistent
  site-wide** (one treatment per role, not a new near-duplicate). Ship the accessible value and name
  the deviation in the PR; don't hold it for approval. (Origin: the OMNIBUS tag's `#a76a1a` on the
  card was 4.45:1 — a hair under AA — so it converges on the AA-safe `#8f5a12` the other OMNIBUS tags
  already use, [#592](https://github.com/alethical-org/alethical/pull/592) → follow-up.)
  **Tinted surfaces get their own measured pair.** On the pale-green change panel, the eyebrow uses
  `brand.forest` (the current alias of `text.greenOnLight`) and its qualifier uses `text.muted`:
  both measure 5.05:1, so the date qualifier stays quieter by role and wording rather than by weaker
  contrast. `text.faint` measures 4.61:1 on white but 4.31:1 on this tint, so any faint-grey text
  moved onto a tinted surface darkens to the surface-safe token. Source:
  [`ChangeBlock.tsx`, `ChangeBlock` and its styles, pinned at `67db903a`](https://github.com/alethical-org/alethical/blob/67db903a9300340c8b8a35cc53a8db55b4435a05/apps/frontend/src/components/ChangeBlock.tsx#L38-L133)
  ([#193](https://github.com/alethical-org/alethical/issues/193)).
- **Touch targets ~44px** on the mobile web layout; interactive rows and chips get real hit area.
- **No affordance lives only in hover.** There is no hover on touch, so resting states must stand
  on their own; hover/focus glows are enhancements, never the only signal (learned the hard way in
  the nav-dropdown work, [#171](https://github.com/alethical-org/alethical/pull/171)).
- **A field never crops its placeholder or value.** Every input/textarea (search, Ask, finder,
  forms) shows its placeholder and typed text in full — never visually clipped or ellipsized.
  Prefer a placeholder concise enough to fit one line at the field's width; when the text genuinely
  needs more than one line, the field wraps and grows vertically to show all of it rather than
  holding a fixed single-line height that crops line 2. The action button (Ask/Search/Find) stays
  vertically centered as the field grows, or sits full-width below on mobile per the stacked-field
  rule (learned on the home hero Ask field, [#468](https://github.com/alethical-org/alethical/pull/468)).
- **A ZIP field's placeholder, example and help text never name the state.** Follow
  [ui-copy-guide.md, address fields leave the state implied](ui-copy-guide.md#address-fields-leave-the-state-implied).
- **State lives in the URL.** Filters, tabs, pagination, and expanded panels are URL-addressable, not
  buried in component state — this is also `grounded-answers.md` rule 5 (anything linked-to must be
  URL-addressable). Same principle, restated for design.
- **Every page-return link names its actual destination.** Apply the
  [contextual page-return links](#contextual-page-return-links) requirement to new pages,
  existing page edits, initial HTML, drawings and build handoffs. Top-level pages do not
  acquire a return control merely to satisfy this requirement.
- **A link to another article opens at its title.** Guides, research articles, and short posts
  start at the top when a reader follows a link to a different article. A link to a named
  section of an article opens at that section. Browser Back and Forward return to the saved
  reading position of the article being revisited.
- **Loading and empty and error are designed states,** not afterthoughts. A refusal / "no matches" is
  a first-class, dignified state (`grounded-answers.md` rule 1), never a broken-looking blank.
- **Source and freshness are page furniture, not hover help.** Bill and Ask answer surfaces close
  with one always-visible, quiet monospace source line. It names the Minnesota Legislature and the
  official domain; when a real bill-specific pull date exists, the same line adds “Updated …”. When
  that date is absent or cannot be parsed, the freshness segment is dropped rather than replaced by
  a nearby action date or a corpus-wide guess. Source: [`SourceLine.tsx`, `SourceLine` and
  `billSourceText`, pinned at `67db903a`](https://github.com/alethical-org/alethical/blob/67db903a9300340c8b8a35cc53a8db55b4435a05/apps/frontend/src/components/billDetail/SourceLine.tsx#L9-L64)
  and [`billDetail.ts`, `pulledLabel`, pinned at `67db903a`](https://github.com/alethical-org/alethical/blob/67db903a9300340c8b8a35cc53a8db55b4435a05/apps/frontend/src/lib/billDetail.ts#L1707-L1727).
  Its built use on both page types is pinned in
  [`SummaryTab.tsx`, `SummaryTab`, at `67db903a`](https://github.com/alethical-org/alethical/blob/67db903a9300340c8b8a35cc53a8db55b4435a05/apps/frontend/src/components/billDetail/SummaryTab.tsx#L24-L164)
  and [`AskAnswerScreen.tsx`, `AskAnswerScreen`, at `67db903a`](https://github.com/alethical-org/alethical/blob/67db903a9300340c8b8a35cc53a8db55b4435a05/apps/frontend/src/screens/redesign/AskAnswerScreen.tsx#L861-L881).
  Measured on the rendered HF 4138 page at that commit: “Source: Minnesota Legislature ·
  revisor.mn.gov · Updated Jul 22, 2026” is visible in the page flow
  ([#861](https://github.com/alethical-org/alethical/issues/861)).
- **Destructive actions confirm** (confirmation or undo window) — never fire immediately.
- **Respect reduced-motion:** honor the OS "reduce motion" setting; entrances and transitions
  degrade to instant.
- **Every screen carries a control that works for everyone who can reach it.** A control that is
  inert for some of the people who land on a screen is a broken promise, and instructing anyone
  to wait for an event that cannot occur is a dead end. Where the screen cannot tell which case
  the reader is in, breadth substitutes: a route shown to everyone reveals nothing about anyone.
  (From the rev 17 sign-in audit, [#1533](https://github.com/alethical-org/alethical/issues/1533).)
- **Dialogs always close** — a visible Close control (≥44×44 on touch), the Escape key, and a
  scrim/outside click all work, and focus returns to the control that opened them.
- **Loading states keep visible words.** A busy control shows its words ("Saving…",
  "Continuing with Google…") beside any spinner, the accessible name is those same visible
  words, and under reduced motion the spinner disappears while the words carry the state alone.
  Source: [`LoadingButton.tsx`, `LoadingButton`, pinned at `67db903a`](https://github.com/alethical-org/alethical/blob/67db903a9300340c8b8a35cc53a8db55b4435a05/apps/frontend/src/components/auth/LoadingButton.tsx#L19-L145)
  and [`SignInDialog.tsx`, `SignInDialog`, pinned at `67db903a`](https://github.com/alethical-org/alethical/blob/67db903a9300340c8b8a35cc53a8db55b4435a05/apps/frontend/src/components/auth/SignInDialog.tsx#L486-L493)
  ([#1533](https://github.com/alethical-org/alethical/issues/1533)).

### Year filters

**Every year filter on Alethical.com and Alethical.ai must offer a working All years option.**

- Include **All years** beside individual years in every menu, chip row and other year
  filter at every width. Keep the screen’s intended default. A field that enters a date
  or opens one specific document is distinct from a filter on a collection.
- Selecting **All years** removes only the year restriction. Keep the search, other
  filters and applicable sort. Start at the first result. Apply the period to the full
  result set before ranking or paging. Keep labels, counts, totals, links and exports
  consistent with the selection. Preserve the period on reload and return.
- Show separate years where figures cannot be combined. Count distinct entities once
  across years. Keep missing and partial records visible without treating them as zero.
  Never substitute the latest year’s data under **All years**.
- **First design.** Include this section in the initial Claude Design brief and the
  product’s saved Design rules. Claude Design checks every affected filter in both
  states before handoff, showing the open choices and resulting views at phone,
  tablet and desktop widths. Include reused controls and menus hidden on small screens.
- **Review.** Codex and Claude Design each inventory the affected filters independently
  on every revision. Each records where both states were checked and any gaps. Include
  this check in Claude Code peer reviews. Correct omissions even when the drawing or
  brief missed them. Verify the correction before acceptance.
- **Build and release.** Test a single year → All years → single year in the rendered
  product using records from at least 2 years where available. Verify changed results,
  direct links and Back. Add regression coverage and repeat on the live page. A visible
  option alone cannot establish that the query or totals changed.

### Contextual page-return links

This requirement governs every page-return control at every page depth, including
new pages, edits to existing pages, loading/error states and the first HTML response.

- Write **Back to <destination name>**, in sentence case, without an ending period.
  Name the actual page in words readers recognize. Generic **Go back**, bare **Back**,
  **Return** and an unnamed arrow are not page-return labels.
- Resolve a safe destination and its name together before rendering the link. Its visible
  text, accessible name, copied address, ordinary activation and new-tab address must
  describe the same page. An earlier history entry alone does not establish its address
  or name. Restore that entry only when it is the presented destination; otherwise open
  the presented address. Native browser Back and Forward remain independent.
- On **Following**, **Saved searches**, **My reports** and individual reports, show the
  workspace sidebar at 768px and wider. Keep **My reports** clickable inside a report
  and omit the separate page-return link. Below 768px show a named link to the previous
  safe in-app page and restore its filters and scroll position when available. For a
  direct visit or unusable origin, use **Back to My reports** inside a report and
  **Back to Dashboard** on the 3 landing pages. See [Feature discovery and navigation](https://github.com/euglopi/tool-settings/blob/main/shared/guides/design-information-hierarchy.md#feature-discovery-and-navigation).
- Existing contextual returns retain a known safe earlier Alethical page and its permitted
  search, filter, page and scroll context. Existing fixed returns keep their fixed
  destinations. Without usable context, use the screen's explicit named safe list or
  parent. Never guess a parent by removing address segments, trust outside history, or
  turn a person/candidate identifier or slug into a display name.
- Use 1 stable name for each destination, including filtered searches: **Back to Search
  bills**, **Back to Search legislators**, **Back to Find candidates**, and **Back to
  money search**. Filters remain in the permitted address/state, not in a second name for
  that page. The money search includes lobbying, so its return label does not narrow it
  to campaign money.
- Keep a name established for the same record through temporary loading or failure.
  Never retain another record's name after changing records. With no established identity,
  use the named safe list as the fallback when no safe earlier destination exists.
  A confirmed missing record or lost access invalidates its affected name and context.
  When destination information becomes available, update the
  words, accessible name, address and activation together. Do not expose private candidate
  addresses, unsent answers, account data or authentication details in return state.
- **Plain return-link visual pattern.** Use a neutral text link, Libre Franklin 600,
  16px on computer/tablet and 15px below 768px, with 22px line height and no resting
  underline. Color is `#4b524b`. The separate 18px SVG chevron has viewBox
  `0 0 24 24`, path `M15 5 L8 12 L15 19`, current-color 2.2px stroke and rounded
  ends/joins. Keep it hidden from screen readers, non-shrinking, 9px from the label
  and 2px below the row's top. Hold the whole label in 1 wrapping span.
  The link is inline-flex, aligned at the top, with 11px vertical padding, a 44px
  minimum total height and 4px corners. Pointer hover on hover-capable devices at
  widths of at least 768px and press use `#11150f` with a 1px underline 3px below
  the label only. Keyboard focus uses a 2px `#7c5cff` ring offset 2px; clicks and
  taps do not add that ring. Keep the chevron and gap undecorated.
  Collection pages leave 14px before their H1, or 10px below 768px. The flyer-first
  event article leaves 20px before its flyer. This visual pattern does not change
  the contextual destination rules above or replace approved outlined variants
  elsewhere. Apply it to new plain return links and scoped corrections.
- Preserve approved chevrons, spacing, hover, pressed and keyboard-focus treatments.
  Long names wrap without clipping or covering controls. Naming corrections do not add
  breadcrumbs or authorize a visual redesign. **Previous**, **Close**, **Cancel**, recovery
  actions and sign-in step returns describe their own actions; they are not page returns.
- This requirement takes precedence over contradictory drawings, build notes, prompts,
  peer coding advice and older saved instructions. Only a later explicit instruction from
  the human product owner changes it. During an authorized build, the coding agent corrects
  a settled contradiction in the implementation and records the exact words, destination
  and behavior for Design. A replacement drawing is not a dependency for that correction.
- Send settled corrections directly to Design when authorized and safely separate from
  other Design work; apply the existing destination, activity and model-control checks.
  A `bd` build includes direct Design coordination: resolve access or ownership boundaries
  and continue independent work instead of defaulting to a relay. For other work where
  relay delivery is permitted, provide a complete prompt if direct sending is unsafe. Inspect the
  returned drawings, build notes and saved-rule changes. This does not authorize new visual
  choices, a new Design round beyond the approved correction, or sending when the user
  requested a prompt only.
- Build checks must reject generic page-return labels and missing destination names.
  Review drawings for direct entry, known earlier context, unknown names, loading/errors,
  long names and narrow layouts. Exercise actual clicks, copied/new-tab links, browser
  history and restored searches in the built screen. Static wording checks do not establish
  that destinations agree or that context restoration works.

## 4. What to avoid (directionally wrong for Alethical)

The generic "make it striking" instinct pulls the wrong way for a civic-records product:

- **No decoration for its own sake** — no gratuitous gradients, glows, or motion that doesn't clarify.
- **Page backgrounds stay neutral site-wide.** Do not add colored corner washes, green glows, or
  decorative color flows to the shared page background or to an individual screen, even when a
  design handoff includes one. Treat that part of the handoff as accidental and keep the neutral
  page ground.
- **No luxury / editorial-flash styling** — premium-brand aesthetics read as untrustworthy here.
- **No manipulative patterns** — no urgency, no dark patterns, no visual nudging toward a position.
- **No color as opinion** — never use red/green weighting to imply a bill or legislator is bad/good.
- **No maximal density** — resist cramming; if a screen feels busy, cut, don't shrink.

## 5. Using this with a design tool

- **Browser account:** use the visible Design chat in the Dev Team (Alethical) Chrome
  window signed in as `alethicaldev@gmail.com`. Pick the pinned chat for the product being
  built: **Alethical.AI UX** for alethical.ai and **Alethical.com UX** for alethical.com.
  Read and send each product's updates only in its own chat. Verify the window and chat
  before sending.
  Open any needed tab in that window and keep the drawing beside the conversation.
- **Building from a Design chat (alethical.ai and alethical.com):** this applies to
  every coding agent (Claude Code, Codex or another) and to Design.
  1. **Build from the list and the drawings.** Build from Design's newest dated fix list
     in its notes and from the drawings themselves. Check off every listed item, then
     compare every drawn element and state on the built page, because a list cannot name
     a difference nobody has noticed yet.
  2. **Check every width without touching the maintainer's screen.** Design checks its own
     drawings at phone, tablet and desktop widths. The coding agent checks the built page,
     then the live site, at all 3 widths in a separate test browser that runs in the
     background or on another machine. Resizing, typing, reloading and screenshots never
     happen in the maintainer's Chrome windows, which are only for the Design chat and
     pages the maintainer asked to see.
  3. **Send the live result to Design.** After release the coding agent posts in the same
     Design chat what went live, item by item, with any remaining difference and a live
     screenshot for each width.
  4. **Design reviews what shipped.** Design compares each live screenshot with the
     agreed drawing and lists every visual difference. Sending screenshots and receiving
     that completed review are 2 separate steps; a build is not accepted on the first
     alone.
  5. **The coding agent tests what a picture cannot show** (keyboard focus, hover, saving,
     sorting across pages, return links, open menus, loading and errors) and judges each
     of Design's findings: a build mistake gets fixed; where the drawing itself is wrong
     (cannot be built, conflicts with the data or these rules, or is harder to read or
     use) it brings that evidence back to Design to correct the drawing.
  6. **Repeat until both agree.** Each corrected live result is rechecked and reviewed
     again until Design and the coding agent agree the live page matches the agreed
     drawing. A remaining choice that changes what the product should do goes to the
     maintainer.

  Design keeps its own duties (steps 2, 4 and 6) in its saved project rules too.
- **At preview time (generation):** paste §1–§4 into the design tool prompt as the standing brief,
  then describe the specific page. This gives the design tool the editorial direction it otherwise
  averages away. Keep prompts definitive (state the design, don't ask it to decide scope).
- **Year filters:** include [Year filters](#year-filters) in the first Claude Design brief
  even when using a shortened prompt. Include it again for Design’s self-check,
  independent review, build and live comparison.
- **Amounts and missing values:** apply [whole-dollar display](ui-copy-guide.md#display-dollar-amounts-without-cents)
  and [short unavailable labels](ui-copy-guide.md#short-labels-for-unavailable-values)
  in the brief, saved Design rules, all drawings and build notes. These are product-wide
  rules, including Alethical.AI and evidence panels; inspect generated values before review.
- **Structural option:** the same intent can be pushed to a claude.ai/design _design-system project_
  (via the `DesignSync` tool) so Claude Design generates against our real tokens + primitives rather
  than a prose description. Prose brief is the lightweight path; the synced system is the durable one.
- **At build time (implementation):** this guide plus `tokens.ts`/`primitives.tsx` is the shared
  reference; the feature guide under `docs/product-onboarding/` owns the lasting screen behavior.
  Use the accepted preview only as a temporary visual reference. See the `design-build` skill for
  the build, route, and review sequence.
- **Before building every Design handoff:** inspect every numeric text style against the
  **Type** rule in §2. Replace conflicting numeric fonts in the implementation plan before
  writing the screen. Include a rendered check of the changed numbers' font and equal-width
  digits in the screen's tests. Also verify the linked amount-display cases and missing-value
  meanings in rendered content and accessible text. A drawing never waives these checks.
- **At review time:** §3 and the applicable product choices below are the checklist. Reconcile
  new user-approved Design decisions through [current Design direction](https://github.com/euglopi/tool-settings/blob/main/shared/guides/design-takeover.md#keep-approved-choices-current-at-every-review),
  update their owning rules, and audit the rendered work against them before acceptance.

### Alethical.AI visual decisions

These choices govern the Alethical.AI prototype, its reviews and authorized implementation.
They do not restyle the public civic site or authorize a build. Preserve the user's
approved layout, spacing and visual taste while checking data and copy independently.
The Alethical.AI typeface is owned by the **Type** rule in §2. Copy punctuation is owned by
[UI copy](ui-copy-guide.md); do not infer sentences from wrapped screen lines.

| Element | Approved treatment and review check |
| --- | --- |
| Single-choice research filters | Place the down arrow 14px inside the field, centered vertically. Reserve 40px on the arrow side for text clearance and leave 8px between a stacked label and the field. Show one indicator. Keep the native choice list and keyboard behavior where the drawing uses a select. |
| Record header spacing | Leave 14px between the record label and title on Principal, Organization, Person, Candidate, Committee, Legislator, Lobbyist, Bill, Vote, TV Station, TV Station Folder, TV Station File and Printed Agency Name at every width. Leave 8px from the title to its supporting line on Principal, Person, Bill, Vote and Legislator, and to the metadata row on TV Station Folder and TV Station File. Keep the spacing of separate role and key-figure blocks. |
| Chart sections | Open on Chart at every band. Table is one action away and shows the same data, period, filters and missing states. Keep the reader's explicit choice in the address for that section. Includes Committee type/state charts, Money by race outside spending and Principal annual totals. |
| Money connections | Open on Map even on Phone. The phone map reflows without clipped nodes, labels, hit areas or focus rings. An explicit Table choice stays selected and is kept in the address. |
| Whole-row links with a name and detail line | Keep the full row clickable; hover underlines only the name. The detail line retains its color and has no underline. Keep one keyboard-focus ring around the link and the existing pressed feedback. |
| Stacked two-line link lists | Keep 8px between rows and 4px inside each row, with a target at least 44px high. Keep a year or date with its preceding item. Preserve approved roomier file rows rather than shrinking them to this minimum. |
| Notes beneath charts, tables and lists | Put end-of-section notes, scope and source commentary 24px below the content. Field hints retain 8px; an empty-state line replacing a list retains its approved spacing. Check ordered lists as well as tables and charts. |
| Counts and totals beneath search, filter and sort controls | Leave 24px from the bottom of the lowest control to the text. Use non-collapsing spacing. A count or status needed to choose, understand results or recover stays beside its control. |
| Section headings and commentary | Keep scope beside the heading; collect background and caveats in the end note. Keep context beside the affected record when moving it would change how the reader understands that record or total. Supporting totals and commentary follow the main feature without a competing band between controls and content. |
| General background and source furniture | Keep About these records below the main content and above Sources and updates. Preserve the approved placement at least 96px below the first screen, including the taller phone view after browser bars collapse. Keep needed record evidence nearby and source/date meanings distinct. |

Check these choices on each affected page and state, including Chart/Table switches,
phone reflow, wrapped labels, pointer hover and keyboard focus. Use the actual layout
boundaries at 768px and 1100px; a fitted preview does not prove the layout works at its
true width. Record untested states and meaningful exceptions instead of calling a whole
feature checked from one screenshot. Source choices are recorded in Design rules eug-8,
eug-9, eug-26, eug-135 and eug-141; their implementation is verified separately.

## References

`apps/frontend/src/theme/tokens.ts` · `apps/frontend/src/theme/primitives.tsx` ·
`docs/product-onboarding/site-navigation-guide.md` (the top bar and addresses) · `docs/design/ui-copy-guide.md` (voice/copy) ·
`.claude/rules/grounded-answers.md` (what a surface may claim) · `docs/product-onboarding/grounded-ask-spec.md`
(Ask surfaces) · `docs/product-onboarding/home-screen-guide.md` (Home behavior).

---

_§3's interaction/accessibility rules are adapted from Vercel's
[Web Interface Guidelines](https://github.com/vercel-labs/web-interface-guidelines) (MIT License),
reduced to the platform-agnostic subset and reconciled to Alethical's React Native / Expo, web-first
stack._

### Unconcealed email controls

The approved Unconcealed invitation, confirmation, email preferences and public
unsubscribe screens use the existing loaded Libre Franklin web family and weights,
not native-only font names. Pointer hover follows the reviewed v9 treatments;
keyboard focus remains independent. A selected checkbox exposes its checked state
to screen readers. Phone save buttons fill the available content width, and long
account addresses wrap. [Unconcealed email signup](../product-onboarding/unconcealed-email-spec.md)
records the exact approved wording, breakpoints and feedback states.

### `/blog` listing rhythm

The green section headings are `RESEARCH REPORTS`, `SHORT POSTS`, and `GUIDES`.
Individual article kind labels remain `RESEARCH` or `GUIDE`; Short posts may carry either trait.

The Research card, Short post rows, Guide set count, Guide row times, and
`/blog/short-posts` cards put metadata above titles. Metadata uses Libre Franklin
800, equal-width digits, uppercase text, `#656c66`, `0.01em` spacing, and 1.5 line
height at 11.5px on computer and tablet or 10.5px on phone. Short post and Guide
rows on `/blog` use 20px, weight 700 titles with 1.35 line height and `-0.01em`
spacing, or 18px on phone; cards on `/blog/short-posts` retain 24px titles, or
20px on phone. The Research card and `/blog/short-posts` cards use the white card
hover: green border `rgba(45,212,126,0.85)`, shadow
`0 22px 46px rgba(17,21,15,0.14)`, and a 3px lift over 0.16s, without the lift
under reduced motion. Keyboard focus draws 1 purple 2px ring, offset 2px, around
the whole Short post row or card from its title link; pointer clicks draw no ring.
The Guide fold button and topic links keep their separate focus and hover states.

### Event announcement summaries and supporting links

Event cards and announcement introductions lead with a concise summary of what
an event is about and what readers can do now. Upcoming-event summaries help
readers attend; summaries for an available replay help them watch or read. A past
event date alone does not establish that a replay is available. Format details
such as question rules do not replace that purpose. Preserve approved source flyers unchanged.
The `/blog` Events group comes before Research reports, Short posts and Guides.
Each introductory event card on `/blog` and `/blog/events` has its own white
boundary and full-card title link. Reuse the white clickable-card hover above
at widths of at least 768px with a fine pointer; touch remains unchanged and
reduced motion removes the lift. Keyboard focus outlines the entire card with
the existing purple 2px ring and 2px offset, with only 1 keyboard stop per card.
Introductory cards show the date alone, such as “October 15, 2026”, without a
weekday, time or “Past event”. Detailed announcements retain their date/time
and meaningful registration status. Available-replay summaries omit spent attendance
logistics, such as free admission; upcoming-event cards keep useful attendance
information. Keep useful event history in the full article, plus meaningful
cancellation, postponement and availability information. The completed Forward
Debate replay omits the venue/city/free-admission line. Approved on 19 October
2026; the reusable replay-summary rule was approved on 20 October 2026.
Keep invitations concise: omit explanations already implied by the action, such
as why the host needs an RSVP, and do not repeat the RSVP button in nearby prose.

Use timezone abbreviations in event times, matched to the event's date and place.
For Minnesota, use CDT during daylight saving time and CST during standard time.
The displayed abbreviation must agree with the saved start/end UTC offsets; do
not relabel an October daylight-saving event as CST.

Download links name the material and retain the format in parentheses, such as
“Download Forward Debate Candidate Guide (PDF)”. Omit file sizes from event
announcement link labels. Keep the actual downloadable file unchanged unless a
separate correction is approved.

In Alethical event copy, display the branded website name as “Alethical.com”,
with an uppercase A; preserve the actual link address.

A closing partner-logo row on an Alethical event announcement does not repeat an
Alethical home link. Keep the real partner link and the normal site header.
These rules govern similar event announcements, not unrelated research layouts.

### Forward Coalition branding in related posts

Every Alethical blog post related to Minnesota Forward Together / Forward Coalition,
including its candidates and events, displays the existing Minnesota Forward
Together logo near the article title. Keep it visible without opening an expandable
section. The Forward Debate places it directly above the title, aligned with the
article text. Reuse `/services-coalition.webp`, preserve its proportions and wording,
and link it to `https://forwardcoalition.com/candidates`. Show the logo once rather
than repeating it inside the original announcement. Keep the normal Alethical site
header. The logo does not add an endorsement or co-host claim. This 19 October 2026
decision supersedes the former closing-logo placement for related posts.

### Implied information in post graphics

Remove text and visual marks that add no needed meaning beyond nearby labels,
values and structure. Directly labelled comparison bars omit an isolated zero
and its horizontal axis line while retaining a true shared zero and equal scale.
Keep meaningful data, boundaries and qualifications. The full drafting rule is in
[ui-copy-guide.md](ui-copy-guide.md#remove-implied-information-from-text-and-visuals).
Approved on 26 September 2026.

### Post chart readability and conclusions

- In a post table, lines separate rows and end at the last real column, including
  its normal padding. Do not extend lines through empty space to the article's
  right edge. This applies to tables in Research, Guides and Short posts,
  including chart tables, in private previews and published articles. Approved
  on 8 October 2026. The last total row has no closing line
  underneath. Leave a clear gap before explanatory text following a table or
  chart, using the post's existing paragraph spacing. Keep every value and label
  unchanged when adjusting this space.

- Give long chart labels enough horizontal room to avoid tall stacks of short
  lines. Widen the label column and move all bar starting points right together
  before shrinking type, abbreviating away meaning or changing the data. Keep
  readable amounts, a common zero and the same scale. At narrow widths, use the
  approved label-above-bar arrangement instead of squeezing 3 columns together.
- Judge column widths using the actual labels and longest amounts. The first
  private post fits both labels on 2 lines in the desktop layout after widening
  its label column. That result is an example, not a universal 2-line limit or a
  fixed width for every chart. Check wrapped text on phone, tablet and desktop.
- Apply the same conclusion treatment to every post type, whether the conclusion
  appears inside a chart or as article text. Mark standalone conclusion paragraphs
  explicitly in the article's rendering inputs so rebuilding preserves the logo.
  Do not depend on a chart wrapper to supply branding.
- Conclusion rows use the full available article or chart content width, with
  the logo on the left and the text filling the remaining row. Do not apply a
  separate narrow maximum to the row or its text. The 8 October 2026 approval
  replaces the earlier 880px whole-conclusion maximum.
- A post's supported answer should be visually distinct from its evidence limits.
  In the approved conclusion treatment, put the symbol on the left and bold
  the answer, with “Conclusion:” only when the optional label helps readers
  recognize a conclusion. Keep findings distinct from recommendations, following
  [ui-copy-guide.md](ui-copy-guide.md#make-the-answer-easy-to-find).
  Put that leading bold answer on its own line;
  supporting qualifications start on the next line in regular text and fill the
  available text width beside the symbol, with no extra blank-line gap. Let a long
  bold answer wrap naturally on narrow screens; the supporting text starts after
  the entire answer. This line separation was approved on 8 October 2026.
  Do not repeat the answer elsewhere in the chart.
- Center the symbol against the first 2 text lines, not against the top edge or
  the entire paragraph including any later wrapped explanation. Derive the offset
  from the actual line height and symbol height. With 24px lines and a 30px symbol,
  the top gap is 9px. Recheck when typography or symbol size changes; do not copy
  that offset into unrelated layouts.
- Keep the approved symbol's proportions and clear space. The website-post
  symbol-only rule still applies; standalone reports retain the full wordmark.
- Remove an empty disclosure box when its contents are removed. Do not preserve
  decorative space or borders for copy the article no longer carries.

The wording and caveat rules live in
[ui-copy-guide.md](ui-copy-guide.md#make-the-answer-easy-to-find).
Approved for post refinements on 26 September 2026; preserve each
surface's other approved visual choices.

### Article text limits and table columns

The article frame and ordinary body remain full width. From 768px, H1 titles
have a 1040px maximum and balanced wrapping. Exact YYYY–YYYY title ranges stay
on 1 line at every width without changing their characters. At exceptional zoomed/narrow widths, a title whose unbroken
year range exceeds the available space scrolls horizontally inside its own
heading. Only an overflowing heading joins keyboard navigation, with the
existing purple 2px focus outline and 2px offset. Keep its heading semantics,
fonts, balanced wrapping and maximum width; ordinary titles add no keyboard
stop or visible control. Long Research’s
22px opening line under H1 has an 880px maximum; Guide and Short post openings
retain their current widths. Essential method summaries, Full method controls,
closing AI-preparation paragraphs have an 880px maximum. Keep expanded method
text, enclosing boxes and conclusion rows full width. The conclusion logo stays
on the left with its existing size, clear space and first-2-line alignment.

Article prose and chart tables remain 100% wide. Label columns use width 1% and
no wrapping from 768px; phone labels may wrap. Numeric columns use width 1%, a
160px minimum and no wrapping, growing for their widest heading or value. Keep
Libre Franklin equal-width digits and current alignment. An empty aria-hidden
spacer cell ends each header/body row and fills remaining width without a row
line. The visible lines span the real columns and their normal padding only;
they do not continue across the empty spacer. Preserve the last real value’s
padding and real header scope. Confine
necessary horizontal scrolling to the table at every screen width, with keyboard
access and the existing purple 2px keyboard-focus outline. Keep all other article
styling and text unchanged. Approved on 30 September 2026, with row-line
length and conclusion width revised on 8 October 2026. Check the header and every body-row divider on
phone, tablet and desktop, including wrapped labels and wide numbers; shortening
the lines must not clip, wrap or shrink a number. This records the design change.
Implementation and live release were authorized on 8 October 2026.
[published-writing-decisions.md §Article widths](../architecture/published-writing-decisions.md#article-widths-30-september-2026)
owns the scope and [issue 2448](https://github.com/alethical-org/alethical/issues/2448)
records the 30 September release.

### Article metadata and Share

Every public blog post has a visible Share button, including research reports,
guides, short posts, events and recordings. Before designing or reviewing another
public surface, assess whether sharing helps readers and propose it where useful.
Reuse the approved shared control and interaction treatment: a bottom sheet below
1100px and a window-bounded desktop popover. Share a stable public address and
accurate identifying text without private account data or temporary state; preserve
private-draft and restricted-content access boundaries.

Include sharing in the upfront brief and acceptance checks: discoverability,
keyboard/touch use, panel placement, copy success/failure, available destinations
and the actual shared address. Design and coding carry the same requirement.
[published-writing-decisions.md §2.18](../architecture/published-writing-decisions.md#218-public-blog-posts-include-sharing-assess-other-surfaces-proactively)
owns the scope. Unrelated sitewide changes and requested design approvals remain
separate. The approved event treatment below applies to the Forward Debate.

Publication dates and reporting periods remain near the title. Source-copy dates
follow [ui-copy-guide.md §Dates on a page](ui-copy-guide.md#dates-on-a-page).
When redundant metadata is removed, Share remains right-aligned on the same row
as the remaining metadata wherever both fit. Keep the approved narrow-screen
wrapping and spacing; do not leave an empty row for the removed wording.

Event article metadata uses a wrapping row with the date left and Share right,
16px horizontal and 4px row gaps, 8px below the title and 20px before the introduction.
The approved Share control is white with a 1px ink-16 border, 11px radius, 44px
minimum height, 16px icon and 15px bold label. Hover on fine pointers at 768px and
wider uses #f7f8fa with an ink-30 border; pressed uses #f1f1f4 with that border.
Open keeps the hover treatment; keyboard focus uses the shared purple outline.

The shared desktop panel is 366px wide, with a 10px trigger gap and at least 16px
inside the window. Try below, above, then beside the trigger; constrain and scroll
the body in a short window without covering the trigger. Below 1100px, use the
bottom sheet over the approved half-opacity dark scrim. Tablet Copy stays inline
with 6 destinations in 1 row; below 768px Copy fills its row and destinations use
2 rows of 3 at ordinary text sizes. When the actual destination names cannot fit
3 columns, use 2 columns, then 1 if needed, in the same order without splitting names midword. Base
this on content fit, including enlarged text, rather than a single phone width.
Focus the noninteractive heading on open without drawing an outline around it.
Trap keyboard focus, close with Escape,
Close, outside activation or successful destination opening, then return focus to
the trigger. Scrims and panels prevent click-through. Native chooser cancellation
is silent; unavailable native sharing is omitted.

Copy keeps its width through confirmation: 112px desktop, 156px tablet and full
width phone. Omit an empty description. Announce copying or opening failures with
the approved recovery text; a failed copy focuses and selects the address field.
The focused address field uses a 1px #5b30d6 border and a 3px
rgba(91,48,214,.22) ring. Suppress its browser outline, preserve selected-text
highlighting, and retain the existing keyboard-focus treatment on controls.
Only a successful clipboard write may show Copied. Preserve existing trigger
styling and identifying content on other shared-panel uses.


### Build acceptance for controls

Record [Year filters](#year-filters) checks for each affected control in the comparison
record. Include the selected period and evidence from both single-year and All years views.

**Compare changed elements with the rest of the screen before handoff.** Design
and the coding agent proactively compare every new or changed element with
actual same-purpose elements on the surrounding screen and the nearest approved
matching component, even when no mismatch was reported. Compare layout, spacing,
type, colours, borders, motion and applicable resting, hover, pressed, keyboard
focus, touch, disabled and loading states. Account for differences using approved
intent or a distinct reader need; preserve content, action, accessibility and
privacy differences. A live screenshot can expose a mismatch but cannot approve
one. Resolve conflicts between drawings, saved rules and the working screen
before calling the affected work ready; Design owns genuinely open visual choices
under the existing send permissions. The coding agent repeats the comparison in
the working build across supported layout bands, wrapped text and applicable
states and transitions. A resting screenshot does not establish interaction
behavior. This covers changed elements and confirmed shared causes within the
authorized scope, not an unrelated sitewide retrofit.

**Open menus and floating controls stay visible and receive input.** This covers
address suggestions, dropdowns, date pickers and popovers as well as navigation
menus. Design must show changed controls open beside realistic surrounding
controls in every distinct placement and supported layout band. Entry and
results/editing forms are separate placements even when they reuse a component.
State whether the panel overlays content or pushes it down; preserve approved
in-flow treatments on narrow screens.

Every Design handoff and authorized build must check the open panel over actual
page content, even when drawings omit that state. Maps, images, buttons and sticky
sections must not cover a menu or intercept pointer movement or clicks inside it. Preserve the
intended priority of dialogs and other higher-level overlays. Check containing
elements for clipping and isolated display layers; increasing a menu's own layer
number cannot lift it out of a lower parent layer.

Every visible row, including the bottom row and wrapped text, must receive clicks
and taps without activating a control behind it. Review the containing layout and
its neighboring controls, not only the component in isolation. Establish whether
a failure originates in the drawing, handoff or implementation before assigning
its cause. Preserve the intended priority of site navigation and dialogs.

Move the pointer from each trigger into its menu, between items and back,
including slow and diagonal paths across the intended gap. The menu must remain
open and selectable along that path. Reproduce early closing where reported and
check which element receives input before changing dismissal behavior. Do not
assume a sitewide hover defect or hide an overlap with longer close delays.
Check keyboard opening and selection, visible focus, Escape, outside dismissal,
touch, scrolling, wrapped text and screen edges across the supported layout
bands. A screenshot proves neither pointer access nor successful selection.

For overlay placements, select a lower row where it covers another control and
confirm only the selected action fires. Reproduce overlap in a rendered browser
regression with realistic neighboring controls; a component-only test or a layer
number assertion does not establish this. Inventory the actual shared control
and enclosing layout uses, then check each distinct placement. Do not conceal a
layering failure with extra spacing, a delayed close or an arbitrary large layer
number.

State this display order and interaction behavior in menu build handoffs. During
authorized builds, correct confirmed failures using existing approved behavior,
even when Design missed them, and add a focused browser regression check. Trace
shared causes across affected uses within scope. Carry settled corrections into
the design record without waiting for another drawing; genuinely open visual
choices still follow the Design approval process.

**The accepted design defines the review scope, not the code changes.** For a
screen build, include every section in the authorized screen, including reused
components and content the builder did not edit. Reuse is an implementation
choice, never evidence that a section already matches. A narrowly authorized
control change covers that control and its affected uses within the agreed scope;
it does not authorize an unrelated screen redesign.

**Before implementation, make a design comparison record.** Keep it in the task's
issue, pull request, or linked build notes. Name the accepted bundle and checksum,
the drawings and screen widths, and any explicit user overrides. Read the actual
drawings and written behavior together. A missing detail in build notes does not
erase a detail the drawing specifies. Inspect every in-scope drawing and its
state selectors, opened menus, dialogs and written transitions, including
unchanged screens. List every section in display order, then
its checkable requirements: exact copy and explanation lines, date and number
formats, fonts and weights, layout and wrapping, spacing and alignment, colours,
assets, and controls. Include approved resting, hover, keyboard-focus, disabled,
busy, empty, success and error states, including dialogs and inline forms. Give
each requirement its own entry with its source, user role, starting state and
expected result. State which requirements are shared across screen widths and
which differ.

**Check coverage before building.** A reviewer who did not create the comparison
record reads the accepted handoff and compares it with that record before
implementation. The reviewer looks for omitted screens, roles, states, text and
actions, not just incorrect entries. Reconcile every finding before building the
affected part. A handoff's statement that a screen is unchanged or outside one
design round does not remove it from the user's authorized build. Explicit user
scope and holds still govern; this check never authorizes additional work.

**Follow every action through its outcome.** For each control, record who can use
it, what opens or where it goes, the information it needs, the submission result,
and failure recovery. Include cancel, back, retry and keyboard-focus behavior
where applicable. A drawn action with an undefined destination or missing data
remains unresolved. Resolve settled implementation details here; return open
visual choices to Design and reserved product choices to the user. Do not omit
an action or invent its required data to make the screen appear finished.

For each affected input or result flow, include typed, pasted and browser-filled
values; immediate keyboard and button submission; correction after an error;
suggestion selection; navigation away and back; slow or out-of-order responses;
delayed optional-download failure; and the period after success when late work can
still complete. Record these transitions in the existing comparison entries.
Claims about native autofill and keyboards need actual supported-device evidence;
a phone-sized desktop window does not supply it.

Formatting cleanup must preserve meaning and each field's restrictions. Address
cleanup does not apply to passwords, verification codes, names or general search
text. Shared browser-fill appearance does not establish correct submission.
Successful results and unsent input must survive unrelated late work within
approved privacy boundaries. Optional or abandoned downloads must not force a
whole-page reload; essential startup recovery remains available. Diagnose the
actual trigger before declaring a reported reset fixed, and do not change storage
or account privacy as a workaround. Return a new visual recovery treatment to
Design only when approved treatments do not settle it.

**Exercise every in-scope user role in the browser.** Use safe test accounts
and records to reach the actual visitor, applicant, owner and staff screens when
those roles are in scope. Exercise their distinct success, rejection,
more-information, failure and recovery paths required by the accepted design and
governing requirements, even when the current implementation lacks them. Cover the
supported desktop, tablet and phone layouts and their differing behavior. Code
tests support these checks but do not replace using the rendered screens.
Controlled test responses may exercise otherwise rare states, but record that
limit separately from proof that the real data and submission path work. Never
submit a real claim, send to real users or change production access just to test
a screen. Missing safe access leaves the affected check unfinished.

**Reconcile source and process changes with the design.** When the data source,
available fields, permissions or review process changes, revisit every affected
screen, field, message, attribution and outcome before continuing that part of
the build. Record the approved basis and update the affected comparison entries
and governing requirements. A technical substitution does not silently approve
a different user experience. Carry settled corrections into the authorized
build; follow the existing Design-send rules for updating Design's record.

**Every comparison needs a result and evidence.** For each requirement, record
the expected result, the observed result, and a screenshot, browser measurement,
or interaction check that supports it. Inspect screenshots at readable size;
capturing them without comparing them does not finish a check. A section labelled
"existing", "reused", or "unchanged" still needs this evidence. An intentional
difference needs the exact approved exception or launch hold and its source.
Do not invent an exception to excuse missing work. Record any newly approved
exception or scope change with its source, and update the comparison record
before continuing.

**An independent reviewer starts from the design.** Before release, give a
reviewer who did not implement the change the accepted drawings, governing
requirements, approved exceptions, and working address. Ask them to compare the
whole authorized surface and identify missing work, including reused sections.
Include the shared impact-and-prevention record required by
[workflow.md rule 14](../../.claude/rules/workflow.md), and ask the reviewer to find
missed affected uses and missing prevention checks.
The builder's change list or completed checklist must not limit that review.
The owning agent reconciles the review with the comparison record, corrects
differences within the authorized scope, and reviews the corrected result. If
independent review is unavailable, report that check as unfinished.

**Working and matching are separate completion checks.** Passing tests, working
links, and accessible controls do not prove the design was fully implemented.
Every required comparison entry must have an observed result and supporting
evidence, or an explicit approved exception with its source. Do not merge or call
the build complete while any design requirement is missing, untested, or
different without an approved exception. A completed checklist or a passing code
test count alone does not establish coverage of the handoff. Changes after review
require renewed checks of the affected entries. After deployment, compare the
released screen at the delivery address with the accepted design and record the
release checked; a local preview does not prove the live result. Keep temporary
drawings and screenshots with the task or review evidence, not in permanent
product documentation.

**Review every host of a repeated element, including entrances on other pages.**
A marker, chip or label that appears in more than one place is one shared
component that sets its own size, padding and text centring; a host supplies
placement only. Inventory every host from the code, including cards and groups on
pages outside the feature, and review the rendered element in each one at every
layout band, even where the drawing is faithful. For bordered text, a rendered
browser check measures the clear space between border and text from screenshot
pixels in each host; a stylesheet assertion does not establish what a reader sees.
Report any host without rendered evidence as untested.

Use the loaded web font explicitly on shared buttons. Review browser-computed
font family, weight and size, not just declarations in a stylesheet: a form
reset or a more specific selector can override the intended style. Include
portal dialogs, which may sit outside the styled page container. Add a focused
browser regression check for shared failures and exercise it before release.
Check pointer hover, keyboard focus, disabled and busy states separately.

Compare the working screen with the approved drawing at desktop and phone sizes,
and exercise the tablet layout where its structure differs. Inspect both populated
and empty states, including content order, gaps, and absent controls. An empty
list must not reserve space for sorting or feedback that is not shown. A passing
build or a test of stylesheet text does not establish visual fidelity.

## Profile labels

Every public profile identifies its record kind above the whole identity group:
Candidate profile, Legislator profile, Person profile, Lobbyist profile, or Lobbying
principal profile. The name remains the main heading. The label appears only once
a named record has loaded; it does not imply current office, campaign authority or
an election outcome. Joint tickets and historical records keep their route's label.

Use Libre Franklin 700, green #0f7a45, letter spacing 2.4px, 13px on computer/tablet
and 12px on phone. Source text stays sentence case; styling displays capitals.
It is plain text, with no link, button, keyboard stop or hover response. Candidate,
person and lobbying labels have 14px above them after a 44px return target on
computer/tablet and 6px on phone; the identity group follows after 14px. Preserve
the existing legislator header's visible spacing.

Lobbying labels retain their exact source identifier, use equal-width digits and
line height 1.5, and wrap between words. Keep the middle dot with the preceding
text and keep Registration {number} or Entity ID {id} together. Test the real font
at 320px and each layout band; do not shrink, clip or truncate the label.

### Recording links and video topics

Approved on 20 October 2026. When a recording has supporting guides, reports or
slides, show their links once near the video, before long topic or transcript
sections. Keep a visible link to watch on the original video site below the
embedded player, with clear space using the approved spacing treatment. The
Forward Debate's placement below its contact invitation and its 16px player-link
gap remain specific to that design.

Timestamp-and-title video chapter lists omit extra visible ordinal numbers. Keep
chronological order, accessible list structure, keyboard navigation and working
time links. Numbered instructions and other ordered content retain meaningful
numbering. Apply the accepted treatment in initial HTML and the loaded page.

### Debate replay topic links and contact context

Replay Topics show chronological timestamps and titles without visible ordinal
numbers, retaining semantic list structure, keyboard links and the existing touch
targets. Other ordered article lists keep their own meaning and markers. The
debate-hosting invitation opens the Contact us form with a known hosting purpose:
subject “Host a debate” and message “I’d like Alethical to host a debate in my
community.” followed by a blank Community field in the editable message. The
signed-in account supplies an editable email address separately. Never replace
an unfinished draft or a field the reader deliberately cleared within the same account.
Discard the full prior-account draft on confirmed sign-out or account changes, even
while the form is closed; only Send message
submits. Generic contact navigation and correction links retain their own context.

## Order of Alethical's accounts

Wherever Alethical lists its own addresses, the order is: website, YouTube, LinkedIn,
Facebook, X, Bluesky, Instagram, TikTok. The website comes first wherever a list can
hold it (a social bio's link list, the Organization card's `sameAs` entries, a printed
list); the site's own footer row and Contact us omit it and start at YouTube. One list,
`apps/frontend/src/lib/socialLinks.ts`, carries the 7 accounts in this order and every
surface reads it; an account missing from that list is missing everywhere.

Why each sits where it does: the website holds the work, and a visit there is the only
one that counts for search; YouTube holds the work in full, reaches the most people and
is the social surface answer engines read, because its videos are transcribed and
indexed; LinkedIn is where campaigns and organizations check a company before
contacting it; Facebook is where Minnesota's local political audience and candidates'
pages are; X carries the political and press conversation; Bluesky carries the same
conversation on the open web, under Alethical's own domain as its handle; Instagram
and TikTok reach younger audiences, are closed to search engines and AI crawlers, and
offer the fewest link fields. LinkedIn precedes Facebook while campaign inquiries are
the lead outcome; Facebook moves ahead if readership becomes the lead outcome.
Rebuilding a surface to this order is design-led work and follows a Design handoff;
social bios follow the same order under the socials publishing rules.
