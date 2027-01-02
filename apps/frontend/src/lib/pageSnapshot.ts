import {
  NOT_HELD_YET,
  OFFICIAL_RECORD,
  OFFICIAL_SERVICE_RECORD,
  pastBillCountLine,
  seatStanding,
  TAKING_OFFICE_HEADING,
  type SeatRecord,
} from './legislatorRosterViews';
import { eventIndexBySlug } from './eventsIndex';
import {
  EVENTS_PATH,
  eventPath,
  eventSummaryDate,
  eventSummaryShowsLogistics,
  orderedEvents,
  type PublishedEvent,
} from './events';
import { SOCIAL_ACCOUNTS } from './socialLinks';
import { SERVICES_CONTACT_HREF } from './services';
import { servicesPrintSnapshot } from './servicesPrint';
import {
  articleHrefWithReturn,
  articleReturnDestination,
  articleReturnHref,
} from './articleReturn';
import {
  collectionPage,
  guideCollectionItems,
  researchReportItems,
} from './readCollectionSelection';
import { articleClosingNote, articleDisclosureRuns } from './articleDisclosure';
import {
  filesLastCopiedLine,
  INDEPENDENT_IS_A_SEPARATE_FILING,
  nothingFiledTitle,
  nothingFiledWhy,
  ORDERED_NEWEST_FIRST,
  paymentsShowingLine,
  paymentsUnderNameCoverage,
  paymentsUnderNameListNote,
  paymentsUnderNameHeading,
  paymentsUnderNameStandfirst,
  RECEIVED_PAYMENT_TYPES_NOTE,
  RECORDS_UNAVAILABLE_TITLE,
  RECORDS_UNAVAILABLE_WHY,
  type PaymentUnderNameRow,
} from './paymentsUnderName';
import {
  CONTRIBUTION_PERIOD_LIMIT,
  CONTRIBUTION_REPORTING_LABEL,
  CONTRIBUTION_REPORTING_URL,
  FILE_COPY_MEANING,
  NAME_REGISTRATION_DIFFERENCE,
  REPEATED_RECORD_LIMIT,
  SMALL_CONTRIBUTION_LIMIT,
} from './moneyRecordTrust';
import type { PaymentNameRole } from './paymentNameRoute';
import { MONEY_LANE_LOBBYING, moneyLandingLobbyistCount } from './lobbyingDirectoryCopy';
import {
  MONEY_SOURCES_HEADING,
  MONEY_SOURCES_ATTRIBUTION,
  MONEY_SOURCES_PERIOD_NOTE,
  REPORT_TOTALS_OWN_DATE_NOTE,
  MONEY_SOURCE_GROUPS,
} from './moneyLandingSources';
import { BACK_TO_MONEY_SECTION, MONEY_SECTION_NAME } from './moneySectionName';
import { itemsByMenu, NAV_BAR } from '../navigation/ia';
import { MONEY_LIST_COVERAGE, MONEY_LIST_COVERAGE_HEADING } from './moneyListCopy';
import {
  authorNameOnly,
  bienniumEyebrow,
  billOverviewUrl,
  chiefAuthor,
  citationChipLabel,
  citationsBySection,
  partyFull,
  plainBillSummary,
  plainKeyPoints,
  stageLabel,
  statusLabel,
} from './billDetail';
import { billDetailHeading, hasCurrentSummary, SUMMARY_UNAVAILABLE_LABEL } from './billHeadline';
import { citationSectionHref, citationsForRenderedText, renderedTextVersion } from './billText';
import type { CommitteeConfirmation, MoneyFilingsFeed } from '../data/types';
import { CONFIRMATION_UNAVAILABLE_LINE } from './committeeConfirmation';
import {
  committeeNoticesFromPayload,
  minnesotaToday,
  noticeDetailParts,
  noticeFirstFiledLine,
  noticePdfAccessibleName,
  noticesCardDraws,
  noticesCopiedLine,
  noticesLead,
  noticeStatusText,
  noticeWindowDates,
  NOTICE_AMENDED_NOTE,
  NOTICE_WINDOW_NONE,
  NOTICE_WINDOW_NOT_OPEN,
  NOTICE_WINDOW_OPEN,
  NOTICES_HEADING,
  windowOpenState,
} from './committeeNotices';
import {
  STATEMENT_NOT_READ,
  STATEMENT_NOT_YET_READ,
  statementPdfAccessibleName,
  UNLINKED_FIELD_LABELS,
  UNLINKED_HEADING,
  UNLINKED_LEAD,
  unlinkedStatementsFromPayload,
} from './disclosureStatementCopy';
import { BOARD_RECORD_LINK_LABEL, boardRecordUrl } from './boardRecordLink';
import {
  committeeMoneyPreferences,
  committeeMoneyPreferenceParams,
} from './committeeMoneyPreferences';
import {
  currentChamber,
  legislativeServiceFromHistory,
  legislatorDisplayName,
  legislatorDistrictLine,
  servesNow as chamberServesNow,
  splitOfficeAddress,
} from './legislatorProfile';
import type { Citation } from '../data/types';
import { billNumberFromId, escapeHtml } from './share';
import { STABLE_EVENT_SCROLL_BOOT } from './stableEventScrollBoot';
import {
  BILL_DIRECTORY_HEADING,
  directoryPagePath,
  directoryTotalPages,
  LEGISLATOR_DIRECTORY_HEADING,
} from './directoryPagination';
import {
  READ_PAGE_EMPTY_BODY,
  READ_PAGE_EMPTY_TITLE,
  READ_PAGE_HEADING,
  READ_PAGE_INTRO,
  READ_PAGE_NAME,
  pieceCardMetaLine,
  pieceKindLabel,
  pieceCardSecondaryLine,
  pieceMastheadLine,
  pieceSourcesLabel,
  piecePath,
  researchRunsText,
  researchSourceText,
  piecesLabelledResearch,
  publishedResearch,
  isoDateCapsLabel,
  type ResearchInline,
  type ResearchPiece,
  type ResearchBlock,
} from './research';
import { shortPostArticleSnapshotBlocks, shortPostRecordsLine } from './shortPosts';
import { readGroups, shortPostsPage, topicPage } from './shortPostSelection';
import { TOPICS, topicPath, type TopicSlug } from './researchIndex';
import {
  COMMITTEE_LIST_DEK,
  COMMITTEE_LIST_NOTE,
  COMMITTEE_LIST_SOURCE,
  COMMITTEE_LIST_TITLE,
  committeeRowMeta,
  committeeShowingLine,
  registerCountLine,
} from './committeeList';
import {
  FILES_COPIED_LABEL,
  RACE_COMPARISON_NOTE,
  RACE_COVERAGE,
  RACE_COVERAGE_HEADING,
  RACE_DONOR_EXPLANATION,
  RACE_FIGURE_DEFINITIONS,
  RACE_REGISTRATION_NOTE,
  registerDateLine,
  shownCommitteeCount,
  MIXED_PERIODS_NOTE,
  MONEY_BY_RACE_DEK,
  MONEY_BY_RACE_NOTE,
  MONEY_BY_RACE_TITLE,
  committeeFigures,
  contestHeadingParts,
  figuresYearLine,
  racesCountLine,
  racesOrderingLine,
  officeFilterFromParam,
  noContestsTitle,
  raceGroupHref,
  racesDirectoryHref,
} from './moneyByRace';
import type { MoneyByRacePage } from '../data/types';
import {
  AMENDED_CHIP,
  CLOSED_EMPTY_VALUE,
  CLOSED_MONEY_IN_WHY,
  closedPeriodDetail,
  closedPeriodLine,
  COMMITTEE_MONEY_SECTION_LABEL,
  COMMITTEE_TAB_LABELS,
  confirmedMemberLinkLabel,
  confirmedMemberMoneyPath,
  EMPTY_YEAR_VALUE,
  FILINGS_HEADLINE,
  OUTSIDE_BY_ALL_YEARS,
  NOT_IN_REGISTER_LINE,
  RECORD_COVERS_HEADING,
  recordCoverageLines,
  registeredForLine,
  whoseCommitteeText,
  yearDisplayState,
  formerRegisterChipLabel,
  formerRegisterNote,
} from './committeeMoney';
import { dekText, moneyDetailsCopy, namedMoneyDefinition } from './campaignMoneyDetailsCopy';
import { contributionTab, MONEY_DETAILS_TABS } from './campaignMoneyDetails';
import { formatDay as formatNoticeDay } from './moneyFormat';
import {
  inKindDonationsNote,
  NOT_A_DONATION_HEADING,
  unnamedFigureDraws,
} from './contributionFigures';
import {
  closedChipLabel,
  committeeEyebrow,
  committeeSlug,
  coveredPeriodDetail,
  coveredPeriodLine,
  IN_KIND_CHIP,
  isBallotQuestionFiler,
  downloadsPageUrl,
  MONEY_IN_NAMED_LABEL,
  MONEY_IN_REPORTED_LABEL,
  MONEY_IN_UNNAMED_LABEL,
  moneyOutSummary,
  NAMED_DONATIONS_LINK_LABEL,
  reportedThroughNote,
  itemizedContributionsNote,
  shownReceiptRows,
  type PaymentsTab,
  registerKindFromEntityType,
  uncoveredPeriodDetail,
  uncoveredPeriodLine,
  unnamedMoneyExplanation,
  ZERO_REPORTED_NOTE,
} from './committeeMoneyShared';
import { COMMITTEE_PAYMENTS_LINK_LABEL } from './committeeMoneyShared';
import { paymentCopyLines, paymentFileCopyLine, paymentSourceCopyLines } from './paymentCopyDates';
import type { PaymentCopyDates } from '../data/types';
import {
  emptyListTitle,
  emptyListWhy,
  listLinkNote,
  LIST_LINK_NOTE,
  paymentRowHref,
  paymentsEyebrow,
  paymentsTitle,
  PAYMENTS_LOAD_ERROR,
  REPORT_LOAD_ERROR,
  REPORT_ROWS_REMAIN,
  reportPeriodLine,
  reportPeriodDetail,
  paymentsUnavailable,
  showingLine,
  type PaymentRow,
} from './committeePaymentsPage';
import {
  campaignMoneyHistoryYears,
  formatMoney,
  moneyFigure,
  paymentCountLabel,
  splitExplanation,
  statedSplitNote,
  type MoneyBlockState,
  type SplitState,
} from './legislatorCampaignMoney';
import {
  centralDateLabel,
  filedDateSentence,
  filingPeriodLine,
  newestPeriodSentence,
  orderingSentence,
  RECENT_FILINGS_HEADING,
  RESEARCH_ROW_LABEL,
  RESEARCH_ROW_LINK,
  RESEARCH_ROW_EMPTY,
  laneCountLine,
  MONEY_LANDING_HEADING,
  MONEY_LANDING_COVERAGE_HEADING,
  MONEY_LANDING_RECORD_DOES_NOT_COVER,
  MONEY_LANDING_SUBTITLE,
  MONEY_LANE_BY_RACE,
  MONEY_LANE_COMMITTEES,
  MONEY_LANE_LEGISLATORS,
  MONEY_LANE_OUTSIDE_SPENDING,
} from './moneyLanding';
import {
  directionCountLine,
  directionNotRecordedLine,
  inKindCountLine,
  paymentRecordCountLabel,
  OUTSIDE_SPENDING_HEADING,
  OUTSIDE_SPENDING_PATH,
  RECORD_UNAVAILABLE_TITLE,
  RECORD_UNAVAILABLE_WHY,
  type OutsideSpendingRecordPage,
} from './outsideSpending';
import {
  HOW_TO_READ_OUTSIDE,
  OUTSIDE_BROWSE_INTRO,
  OUTSIDE_BROWSE_SCOPE,
  OUTSIDE_DOWNLOADS,
  OUTSIDE_LIMITS,
  OUTSIDE_OUTCOMES,
  outsideBrowsePeriod,
} from './outsideSpendingBrowse';
import {
  NAME_SEARCH_EMPTY_QUERY_TITLE,
  NAME_SEARCH_EMPTY_QUERY_WHY,
  NAME_SEARCH_WAITING,
  nameSearchHeading,
  BROWSE_ALL_COMMITTEES,
} from './moneyNameSearch';
import { formatSessionLabel } from './sessionLabel';
import { FIND_MY_LEGISLATOR_INSTRUCTIONS } from './findMyLegislator';
import {
  HOME_FEATURED_READING,
  HOME_MAIL_BODY,
  HOME_MAIL_HREF,
  HOME_MAIL_TITLE,
  HOME_PUBLIC_INTRO,
  HOME_PUBLIC_SERVICES_HEADING,
  HOME_PUBLIC_SERVICES_BODY,
  HOME_PUBLIC_SERVICES_CTA,
  HOME_RESEARCH_HEADING,
  HOME_TASKS,
} from './homepage';
import { LINK_ARROW_PATH, LINK_ARROW_STROKE_WIDTH, LINK_ARROW_VIEW_BOX } from './linkArrowGeometry';

/**
 * The short factual snapshot that ships INSIDE the first server response. Bill
 * and legislator records use the release-2 form from issue #1325. Home and the
 * unfiltered public directories use the crawlable path added in issue #1396.
 *
 * Release 1 gave every address its own title and description. This gives it
 * something to read. A search engine frequently ignores a supplied description
 * and writes its result text from what is visible on the page, so a body that
 * arrives empty has nothing to offer it; a reader whose JavaScript fails gets
 * nothing at all; and a broken app looks exactly like a blank page.
 *
 * The hard rule this file exists to keep: **every string here is a string the
 * app itself then draws.** There is no robot-only wording to keep honest. That
 * is why the values below come from the very helpers the screens call
 * (`plainKeyPoints`, `stageLabel`, `chiefAuthor`, `partyFull`, …) rather than
 * from anything written for this file, and why `pageSnapshot.test.ts` renders
 * the real components and asserts each line appears in what they produce.
 */

export interface SnapshotFact {
  label: string;
  /** One entry per displayed line — an address is several lines, not one. */
  lines: string[];
}

export interface SnapshotLink {
  label: string;
  href: string;
}

export interface SnapshotRecordLink extends SnapshotLink {
  /** A second text run the app also draws, such as a bill title or district. */
  detail?: string;
  sourceLink?: SnapshotLink;
}

export interface PageSnapshot {
  /** The approved dark presentation keeps its background before the app starts. */
  appearance?: 'dark';
  /** Services has its own header; candidate pages draw the shared one with their own spacing. */
  navigation?: 'services' | 'candidate';
  /** Home draws its own hero and cards rather than the record-page header and cards. */
  layout?: 'home';
  /**
   * The small link above the heading that returns to the section this page sits
   * in, drawn exactly where the app draws its own (`/money` for a committee).
   */
  backLink?: SnapshotLink;
  /** The short capitalised label the app draws above the heading, e.g. `STATE PARTY COMMITTEE`. */
  eyebrow?: string;
  /** Use the shared profile-label sizes and keep any source identifier together. */
  profileLabel?: boolean;
  /** Only article builders opt into approved article reading limits in the first response. */
  article?: boolean;
  /** The page's `<h1>`. */
  heading: string;
  /** The identifying line beneath it, e.g. `HF 719 · 2025–26 LEGISLATIVE SESSION`. */
  subheading: string;
  /**
   * The row of short labels the app draws under the heading instead of one
   * line, the first one boxed (`REG 20003`, `Registered as: party unit`). When
   * present the served page draws these and not `subheading`, which stays for
   * the title tag and for tests that read the identity as one line.
   */
  chips?: string[];
  /** Heading above the prose block, worded as the app labels it. */
  bodyHeading: string;
  /** Bullets when `bodyIsList`, otherwise paragraphs. */
  body: string[];
  facts: SnapshotFact[];
  bodyIsList: boolean;
  /** The records shown on this directory page, each as a normal crawlable link. */
  records?: SnapshotRecordLink[];
  /** Navigation on /money precedes its research, sources and report sections. */
  recordsBeforeSections?: boolean;
  /** Extra factual blocks that the loaded page also draws. */
  sections?: SnapshotSection[];
  links: SnapshotLink[];
}

export interface SnapshotSectionItem {
  label: string;
  /** A second text run beside a linked record, shaped from words the screen draws. */
  detail?: string;
  /** Absent when the record cannot identify one safe destination. */
  href?: string;
  sourceLink?: SnapshotLink;
}

/**
 * One piece of a section, in the order the page draws it. Prose, bullets and a
 * table interleave inside a published piece, and the order carries meaning: a
 * table introduced by "The biggest spenders:" has to arrive after that sentence
 * and before the ones that comment on it.
 */
export type SnapshotBlock =
  | { kind: 'prose'; lines: string[] }
  | { kind: 'runs'; runs: ResearchInline[]; role?: 'conclusion' }
  | { kind: 'bullets'; items: string[] }
  | {
      kind: 'table';
      columns: string[];
      rows: (string | { text: string; colSpan: number } | { text: string; href: string })[][];
      caption?: string;
      rowHeaders?: boolean;
    }
  /**
   * Real anchors inside a section's blocks. A published piece's sources name
   * official filing bodies, and rule 13 requires those to be named **and
   * linked** at their source; a link that only reaches the reader after the app
   * runs is not linked for anything reading the first response.
   */
  | { kind: 'links'; items: SnapshotSectionItem[] };

export interface SnapshotSection {
  id?: string;
  heading: string;
  /** Ordered pieces. A section uses this OR `body`/`items`, never both. */
  blocks?: SnapshotBlock[];
  body?: string[];
  bodyIsList?: boolean;
  items?: SnapshotSectionItem[];
  /** Supporting source links stay closed until requested, including without JavaScript. */
  sourceGroups?: typeof MONEY_SOURCE_GROUPS;
  separated?: boolean;
  researchFeature?: boolean;
}

function clean(value: string | null | undefined): string {
  return (value ?? '').replace(/\s+/g, ' ').trim();
}

function fact(label: string, value: string | null | undefined): SnapshotFact[] {
  const lines = (value ?? '')
    .split('\n')
    .map((line) => clean(line))
    .filter(Boolean);
  return lines.length ? [{ label, lines }] : [];
}

function resultCount(total: number, noun: string): string {
  return `${total.toLocaleString('en-US')} ${total === 1 ? noun : `${noun}s`}`;
}

function directoryNavigation(
  basePath: '/bills' | '/legislators',
  page: number,
  totalPages: number,
  other: SnapshotLink,
): SnapshotLink[] {
  return [
    ...(page > 1 ? [{ label: 'Previous', href: directoryPagePath(basePath, page - 1) }] : []),
    ...(page < totalPages ? [{ label: 'Next', href: directoryPagePath(basePath, page + 1) }] : []),
    other,
  ];
}

// --- Home and public directories ---

export function homePageSnapshot(): PageSnapshot {
  return {
    layout: 'home',
    heading: 'Grounded answers on Minnesota politics',
    subheading: 'TRUTH, UNCONCEALED',
    bodyHeading: '',
    body: [HOME_PUBLIC_INTRO],
    facts: [],
    bodyIsList: false,
    sections: [
      ...HOME_TASKS.map((task) => ({
        heading: task.title,
        body: task.body ? [task.body] : [],
        items: [{ label: task.cta, href: task.href }],
      })),
      {
        heading: HOME_MAIL_TITLE,
        body: [HOME_MAIL_BODY],
        items: [{ label: HOME_MAIL_TITLE, href: HOME_MAIL_HREF }],
      },
      {
        heading: HOME_RESEARCH_HEADING,
        body: [],
        items: [
          { label: HOME_RESEARCH_HEADING, href: '/blog' },
          ...HOME_FEATURED_READING.map((item) => ({ label: item.title, href: item.href })),
        ],
      },
      {
        heading: HOME_PUBLIC_SERVICES_HEADING,
        body: [HOME_PUBLIC_SERVICES_BODY],
        items: [{ label: HOME_PUBLIC_SERVICES_CTA, href: '/services' }],
      },
    ],
    links: [],
  };
}

export function findMyLegislatorPageSnapshot(): PageSnapshot {
  return {
    heading: 'Find my legislator',
    subheading: '',
    bodyHeading: '',
    body: [FIND_MY_LEGISLATOR_INSTRUCTIONS],
    facts: [],
    bodyIsList: false,
    links: [],
  };
}

export interface BillDirectorySnapshotSource {
  id: string;
  ai_analysis?: { short_title?: string | null; summary?: string | null } | null;
  description?: string | null;
  official_url?: string | null;
  summary_available?: boolean;
  current_status?: string | null;
  status_key?: string | null;
  session?: {
    name?: string | null;
    session_number?: number | null;
    year_start?: number | null;
    year_end?: number | null;
  } | null;
}

function billDirectoryRecord(bill: BillDirectorySnapshotSource): SnapshotRecordLink {
  const session = bill.session;
  const sessionLabel = session
    ? formatSessionLabel({
        name: session.name ?? undefined,
        sessionNumber: session.session_number ?? undefined,
        yearStart: session.year_start ?? undefined,
        yearEnd: session.year_end ?? undefined,
      })
    : '';
  const shortTitle = clean(bill.ai_analysis?.short_title);
  const summaryAvailable =
    bill.summary_available ?? Boolean(clean(bill.ai_analysis?.summary) || shortTitle);
  const officialUrl = summaryAvailable
    ? undefined
    : billOverviewUrl(bill.official_url ?? undefined);
  return {
    label: billNumberFromId(bill.id),
    detail: [
      shortTitle ||
        clean(bill.description) ||
        stageLabel(statusLabel(bill.status_key, bill.current_status)),
      summaryAvailable ? '' : SUMMARY_UNAVAILABLE_LABEL,
      sessionLabel,
    ]
      .filter(Boolean)
      .join(' · '),
    href: `/bills/${encodeURIComponent(bill.id)}`,
    ...(officialUrl && /^https?:\/\//i.test(officialUrl)
      ? { sourceLink: { href: officialUrl, label: 'Official bill page' } }
      : {}),
  };
}

export function billDirectoryPageSnapshot(
  bills: readonly BillDirectorySnapshotSource[],
  total: number,
  page: number,
  pageSize: number,
): PageSnapshot {
  return {
    heading: BILL_DIRECTORY_HEADING,
    subheading: resultCount(total, 'bill'),
    bodyHeading: '',
    body: [],
    facts: [],
    bodyIsList: false,
    records: bills.map(billDirectoryRecord),
    links: directoryNavigation('/bills', page, directoryTotalPages(total, pageSize), {
      label: 'Legislators',
      href: '/legislators',
    }),
  };
}

export interface LegislatorDirectorySnapshotSource {
  id: string;
  slug?: string | null;
  full_name?: string | null;
  current_service?: {
    chamber?: string | null;
    district?: { code?: string | null } | null;
  } | null;
}

/**
 * `profileTab: 'money'` is the roster as the money section reaches it: every member
 * link opens Campaign money and the page links keep the view, the same addresses the
 * screen writes for `/legislators?tab=money` (#2264).
 */
export function legislatorDirectoryPageSnapshot(
  legislators: readonly LegislatorDirectorySnapshotSource[],
  total: number,
  page: number,
  pageSize: number,
  options: { profileTab?: 'money' } = {},
): PageSnapshot {
  const withTab = (href: string): string =>
    options.profileTab ? `${href}${href.includes('?') ? '&' : '?'}tab=${options.profileTab}` : href;
  return {
    heading: LEGISLATOR_DIRECTORY_HEADING,
    subheading: resultCount(total, 'legislator'),
    bodyHeading: '',
    body: [],
    facts: [],
    bodyIsList: false,
    records: legislators.map((legislator) => {
      const service = legislator.current_service ?? {};
      const chamber = currentChamber(service.chamber);
      const district = clean(service.district?.code);
      return {
        label: clean(legislator.full_name) || 'Minnesota legislator',
        detail: [chamber, district ? `District ${district}` : ''].filter(Boolean).join(' · '),
        href: withTab(`/legislators/${encodeURIComponent(legislator.slug || legislator.id)}`),
      };
    }),
    links: directoryNavigation('/legislators', page, directoryTotalPages(total, pageSize), {
      label: 'Bills',
      href: '/bills',
    }).map((link) =>
      link.href.startsWith('/legislators') ? { ...link, href: withTab(link.href) } : link,
    ),
  };
}

// --- Bill ---

export interface BillSnapshotSource {
  id: string;
  description?: string | null;
  /** The House or Senate twin of this bill, when the Legislature links the pair. */
  companion?: { id?: string | null; code?: string | null } | null;
  session?: { name?: string | null } | null;
  current_status?: string | null;
  status_key?: string | null;
  official_url?: string | null;
  chief_sponsors?:
    | {
        name?: string | null;
        role?: string | null;
        slug?: string | null;
        chamber?: string | null;
        source_chamber?: string | null;
      }[]
    | null;
  versions?: { version_code: string; is_current?: boolean | null }[] | null;
  summary_source_version?: { version_code: string } | null;
  ai_analysis?: {
    short_title?: string | null;
    summary?: string | null;
    key_points?: string[] | null;
    citations?: Array<{
      id?: string | null;
      label?: string | null;
      excerpt?: string | null;
      url?: string | null;
      section_id?: string | null;
      section_order?: number | null;
      section_topic?: string | null;
    }> | null;
  } | null;
}

/** `house` / `HF 719` → `House`. The same normalisation the app's mapper applies. */
function billChamber(value: string): 'House' | 'Senate' {
  const normalized = value.trim().toLowerCase();
  return normalized === 'house' || normalized.startsWith('hf') ? 'House' : 'Senate';
}

/**
 * A sponsor's chamber stays absent when the record does not carry one, because
 * `chiefAuthor` filters to the bill's own chamber only when it can, and guessing
 * here would pick a different author than the profile shows.
 */
function sponsorChamber(value: string | null | undefined): 'House' | 'Senate' | undefined {
  return value?.trim() ? billChamber(value) : undefined;
}

export function billPageSnapshot(bill: BillSnapshotSource): PageSnapshot {
  const identifier = billNumberFromId(bill.id);
  const aiAnalysis = {
    shortTitle: bill.ai_analysis?.short_title,
    summary: bill.ai_analysis?.summary,
  };
  const analysis = hasCurrentSummary({ aiAnalysis }) ? bill.ai_analysis : null;
  const eyebrow = bienniumEyebrow(bill.id, bill.session?.name ?? undefined);
  const keyPoints = plainKeyPoints(analysis?.key_points ?? undefined);
  const summary = plainBillSummary(analysis?.summary ?? null);
  const officialDescription = bill.description?.trim() ? bill.description : '';
  const usesOfficialDescription = !keyPoints.length && !summary && !!officialDescription;

  const sponsors = (bill.chief_sponsors ?? []).map((sponsor) => ({
    name: sponsor.name ?? '',
    role: sponsor.role ?? '',
    slug: sponsor.slug ?? undefined,
    chamber: sponsorChamber(sponsor.chamber ?? sponsor.source_chamber),
  }));
  const author = chiefAuthor({ sponsors, chamber: billChamber(identifier) });
  const authorName = author ? authorNameOnly(author.name) : '';

  const overview = billOverviewUrl(bill.official_url ?? undefined);
  const served: Citation[] = (analysis?.citations ?? [])
    .filter((citation) => clean(citation.label).length > 0)
    .map((citation, index) => ({
      id: clean(citation.id) || `citation-${index}`,
      label: clean(citation.label),
      excerpt: clean(citation.excerpt),
      url: clean(citation.url),
      sectionId: clean(citation.section_id),
      sectionOrder: typeof citation.section_order === 'number' ? citation.section_order : null,
      sectionTopic: clean(citation.section_topic),
    }));
  // The same rule as the app's mapper: positions only for the rendered version (#2857).
  const rendered = renderedTextVersion(
    (bill.versions ?? []).map((version) => ({
      code: version.version_code,
      isCurrent: version.is_current === true,
    })),
  );
  const citations = citationsForRenderedText(
    served,
    bill.summary_source_version?.version_code,
    rendered?.code,
  );
  const citedSections = citationsBySection(citations).map((citation) => {
    const label = citationChipLabel(citation.label, citation.sectionTopic);
    const href = citationSectionHref(bill.id, citation);
    return href ? { label, href } : { label };
  });

  return {
    heading: billDetailHeading({ identifier, officialDescription, aiAnalysis }),
    subheading: [identifier, eyebrow].filter(Boolean).join(' · '),
    bodyHeading: keyPoints.length
      ? 'Key points'
      : summary
        ? 'Summary'
        : usesOfficialDescription
          ? 'Official description'
          : 'Summary',
    body: keyPoints.length
      ? keyPoints
      : summary
        ? [summary]
        : usesOfficialDescription
          ? [officialDescription]
          : [],
    bodyIsList: keyPoints.length > 0,
    sections: citedSections.length
      ? [{ heading: 'Cited sections', items: citedSections }]
      : undefined,
    facts: [
      ...fact('Where it stands', stageLabel(statusLabel(bill.status_key, bill.current_status))),
      ...fact('Chief author', authorName),
    ],
    links: [
      ...(overview
        ? [
            {
              label: usesOfficialDescription ? 'Official bill page' : 'Bill overview',
              href: overview,
            },
          ]
        : []),
      ...(author?.slug && authorName
        ? [{ label: authorName, href: `/legislators/${encodeURIComponent(author.slug)}` }]
        : []),
      // The twin bill in the other chamber, so the pair link to each other from
      // the first response: half of all bills have one, and a search engine
      // reaching either can follow to the other (decisions doc §28).
      ...(bill.companion?.id && bill.companion.code
        ? [
            {
              label: `Companion bill ${clean(bill.companion.code)}`,
              href: `/bills/${encodeURIComponent(bill.companion.id)}`,
            },
          ]
        : []),
      { label: 'Back to Search bills', href: '/bills' },
    ],
  };
}

// --- Legislator ---

export interface LegislatorSnapshotSource extends SeatRecord {
  /** The committees a person has confirmed as this member's (`include=campaign_committees`). */
  campaign_committees?: Array<{
    registration_number?: string | null;
    committee_name?: string | null;
  }> | null;
  full_name?: string | null;
  biography?: string | null;
  current_service?: {
    chamber?: string | null;
    party?: string | null;
    district?: { code?: string | null } | null;
    phone?: string | null;
    office_address?: string | null;
    profile_url?: string | null;
    photo_url?: string | null;
  } | null;
  committees?: { name?: string | null; role?: string | null }[] | null;
  service_history?: {
    term?: number | null;
    periods: Array<{
      chamber: string;
      initial_year: number;
      reelection_years: number[];
    }>;
  } | null;
  stats?: { total_bill_count?: number | null } | null;
}

/** The committees a person has confirmed as this member's, from the money read. */
export interface ConfirmedCommitteeLink {
  name: string;
  registrationNumber: string;
}

/** The sentence over the confirmed committee's link on a served profile (§28). */
export const CONFIRMED_COMMITTEE_SECTION_HEADING = 'Campaign money';
export function confirmedCommitteeSectionLine(displayName: string, count: number): string {
  return count === 1
    ? `The campaign committee a person has confirmed as ${displayName}’s, from Minnesota’s campaign-finance register. Its money in and money out are on its own page.`
    : `The campaign committees a person has confirmed as ${displayName}’s, from Minnesota’s campaign-finance register. Each one’s money in and money out are on its own page.`;
}

export function legislatorPageSnapshot(
  legislator: LegislatorSnapshotSource,
  chiefAuthoredBills?: readonly BillDirectorySnapshotSource[] | null,
  confirmedCommittees: readonly ConfirmedCommitteeLink[] = [],
  coAuthoredBills?: readonly BillDirectorySnapshotSource[] | null,
): PageSnapshot {
  const service = legislator.current_service ?? {};
  const chamber = currentChamber(service.chamber);
  const servesNow = chamberServesNow(chamber);
  const displayName = legislatorDisplayName(legislator.full_name ?? '', chamber);
  const districtLine = servesNow
    ? legislatorDistrictLine(chamber, service.district?.code ?? undefined)
    : '';
  const committees = (servesNow ? (legislator.committees ?? []) : [])
    .map((committee) => {
      const name = clean(committee.name);
      const role = clean(committee.role);
      return name && role ? `${name} (${role})` : name;
    })
    .filter(Boolean);
  const office = splitOfficeAddress(service.office_address ?? '');
  const biography = clean(legislator.biography);
  const serviceHistory = legislativeServiceFromHistory(legislator.service_history);
  const seat = servesNow ? undefined : seatStanding(legislator);
  const billCountLine = pastBillCountLine(seat, legislator.stats?.total_bill_count);
  const serviceLines = [
    ...(serviceHistory
      ? [
          ...serviceHistory.lines.map((line) => `${line.label}: ${line.elected}`),
          ...(serviceHistory.term ? [`Term: ${serviceHistory.term}`] : []),
        ]
      : []),
    ...(billCountLine ? [billCountLine] : []),
  ];
  const chiefBillRecords = chiefAuthoredBills?.slice(0, 2).map(billDirectoryRecord) ?? [];
  const coBillRecords = coAuthoredBills?.slice(0, 2).map(billDirectoryRecord) ?? [];
  // A confirmed committee is linked from the profile that names it, so the
  // committee's page is reachable from a page search engines already visit, and
  // a reader lands on the money without loading the tab first. Only a person's
  // confirmation puts a committee here; the ordinary unconfirmed state adds nothing.
  const committeeLinks: SnapshotSection[] = confirmedCommittees.length
    ? [
        {
          heading: CONFIRMED_COMMITTEE_SECTION_HEADING,
          body: [confirmedCommitteeSectionLine(displayName, confirmedCommittees.length)],
          items: confirmedCommittees.map((committee) => ({
            label: committee.name,
            detail: `Registration ${committee.registrationNumber}`,
            href: `/money/committees/${encodeURIComponent(
              committeeSlug(committee.name, committee.registrationNumber),
            )}`,
          })),
        },
      ]
    : [];
  const sections: SnapshotSection[] = [
    ...(chiefBillRecords.length > 0
      ? [
          {
            heading: 'Chief-Authored Bills',
            items: chiefBillRecords,
          },
        ]
      : coBillRecords.length > 0
        ? [{ heading: 'Co-Authored Bills', items: coBillRecords }]
        : []),
    ...committeeLinks,
    ...(biography ? [{ heading: 'Biography', body: [biography], bodyIsList: false }] : []),
    ...(serviceLines.length
      ? [{ heading: 'Legislative Service', body: serviceLines, bodyIsList: false }]
      : []),
    ...(seat?.standing === 'incoming'
      ? [
          {
            heading: TAKING_OFFICE_HEADING,
            body: [seat.starts, NOT_HELD_YET],
          },
        ]
      : []),
  ];

  // A stored party code is named in full; a missing one says nothing, because
  // `partyFull`'s catch-all answer is a party name of its own.
  const party = servesNow && clean(service.party) ? partyFull(service.party ?? undefined) : '';
  return {
    heading: displayName,
    eyebrow: 'Legislator profile',
    profileLabel: true,
    subheading: seat
      ? [seat.seat, seat.party, seat.role].filter(Boolean).join(' · ')
      : [districtLine, party].filter(Boolean).join(' · '),
    bodyHeading: 'Committees',
    body: committees.length
      ? committees
      : servesNow
        ? ['No current committee assignments on record.']
        : [],
    bodyIsList: committees.length > 0,
    sections: sections.length ? sections : undefined,
    facts: servesNow
      ? [
          ...fact('Leadership', office.leadership),
          ...fact('Capitol office', office.address),
          ...fact('Phone', service.phone),
        ]
      : [],
    links: [
      ...(seat?.url
        ? [
            {
              label: seat.standing === 'incoming' ? OFFICIAL_RECORD : OFFICIAL_SERVICE_RECORD,
              href: seat.url,
            },
          ]
        : []),
      ...(servesNow && service.profile_url
        ? [{ label: `Official ${chamber} profile`, href: service.profile_url }]
        : []),
      { label: 'Back to Search legislators', href: '/legislators' },
    ],
  };
}

// --- Published research ---

/**
 * A published piece's own writing, in the first server response
 * (issue #1760). Every other snapshot in this file reads a record out of the
 * database; these two read the piece registry, so the text is already on the
 * server and no data call is involved. One pair of functions covers both kinds:
 * a research piece and a guide are the same document shape with different
 * mastheads.
 *
 * Rule 13 of `.claude/rules/grounded-answers.md` keeps a piece's claims out of
 * its share preview and metadata, and that is untouched: this is the piece
 * page's own body, the same words a reader sees, and the `indexed` flag still
 * decides on its own whether a search engine may list the page. The same rule
 * forbids editing a piece's words at all, which is why nothing here shortens,
 * re-punctuates or summarises a stored sentence.
 *
 * Links in article paragraphs use their existing words as anchors. Source links
 * retain their addresses too: a link that appears only after the app runs is
 * unavailable to anything reading the first response.
 */

/** One piece block as the screen draws it, in the piece's own order. */
function researchBlocks(blocks: readonly ResearchBlock[]): SnapshotBlock[] {
  return blocks.map((block): SnapshotBlock => {
    if (block.kind === 'paragraph') {
      if (block.runs.some((run) => run.kind === 'internalLink')) {
        return { kind: 'runs', runs: block.runs };
      }
      return { kind: 'prose', lines: [researchRunsText(block.runs)] };
    }
    if (block.kind === 'bullets') {
      return { kind: 'bullets', items: block.items.map((item) => researchRunsText(item)) };
    }
    // A note is prose in the first response. Its box is styling the screen owns,
    // and the sentence inside it qualifies a figure, so it is exactly the text a
    // search engine must read on the first visit rather than after a script runs.
    if (block.kind === 'note') {
      return { kind: 'prose', lines: [block.text] };
    }
    return { kind: 'table', columns: block.columns, rows: block.rows };
  });
}

/** Every link inside a run list, inward or outward, in order. */
function runLinks(runs: readonly ResearchInline[]): SnapshotSectionItem[] {
  return runs
    .filter(
      (run): run is Extract<ResearchInline, { kind: 'externalLink' | 'internalLink' }> =>
        run.kind === 'externalLink' || run.kind === 'internalLink',
    )
    .map((run) => ({ label: run.text, href: run.href }));
}

/**
 * Inward links that cannot be rendered in their prose position by the snapshot,
 * served as real anchors after the sections.
 *
 * Intro paragraphs and bullets are still flattened to text in the first
 * response. Their authored links remain available here, without duplicating
 * the article paragraphs whose links are already inline anchors.
 */
function pieceBodyLinks(piece: ResearchPiece): SnapshotSectionItem[] {
  const runsInBullets = (blocks: readonly ResearchBlock[]): ResearchInline[] =>
    blocks.flatMap((block) => (block.kind === 'bullets' ? block.items.flat() : []));
  const runs = [
    ...runsInBullets(piece.shortVersion),
    ...(piece.intro ?? []).flatMap((block) =>
      block.kind === 'paragraph' ? block.runs : block.kind === 'bullets' ? block.items.flat() : [],
    ),
    ...piece.sections.flatMap((section) => runsInBullets(section.blocks)),
  ];
  return runs
    .filter(
      (run): run is Extract<ResearchInline, { kind: 'internalLink' }> =>
        run.kind === 'internalLink',
    )
    .map((run) => ({ label: run.text, href: run.href }));
}

/**
 * The closing sources block, whichever shape the piece stores it in.
 *
 * Both shapes serve their sentences as prose and then every address they hold as
 * real anchors, because rule 13 requires a filing body to be named AND linked at
 * its source, and a link the reader only gets once the app has run is not a link
 * at all to anything reading the first response. The guide's block holds 11
 * addresses across 7 sentences, so without the anchor list its citations would be
 * words with nothing to follow.
 */
function pieceSourceBlocks(piece: ResearchPiece): SnapshotBlock[] {
  const runLists = piece.sourceRuns ?? [];
  const prose = [
    ...piece.sources.map(researchSourceText),
    ...runLists.map((runs) => researchRunsText(runs)),
  ];
  const links = [
    ...piece.sources.flatMap((source) =>
      source.noteLink ? [{ label: source.noteLink.text, href: source.noteLink.href }] : [],
    ),
    ...runLists.flatMap(runLinks),
  ];
  return [
    { kind: 'prose', lines: prose },
    ...(links.length ? [{ kind: 'links' as const, items: links }] : []),
  ];
}

export function researchPageSnapshot(piece: ResearchPiece, from?: string): PageSnapshot {
  // The piece's own source heading stays in the served body.
  const bodyLinks = pieceBodyLinks(piece);
  const related = (piece.relatedSlugs ?? [])
    .map((slug) => publishedResearch().find((entry) => entry.slug === slug))
    .filter((entry): entry is ResearchPiece => Boolean(entry));
  const sections: SnapshotSection[] = [
    ...(piece.newerFilingsNote
      ? [
          {
            heading: 'Newer filings exist',
            blocks: [{ kind: 'prose' as const, lines: [piece.newerFilingsNote] }],
          },
        ]
      : []),
    ...(piece.correction
      ? [
          {
            heading: piece.correction.datedLabel,
            blocks: [{ kind: 'prose' as const, lines: [piece.correction.note] }],
          },
        ]
      : []),
    ...(piece.shortVersion.length
      ? [{ heading: 'Short version', blocks: researchBlocks(piece.shortVersion) }]
      : []),
    ...piece.sections.map((section) => ({
      heading: section.heading,
      blocks: [
        ...researchBlocks(section.blocks),
        ...(section.methodologyInset
          ? [
              {
                kind: 'prose' as const,
                lines: [section.methodologyInset.title, section.methodologyInset.body],
              },
            ]
          : []),
      ],
    })),
    {
      heading: pieceSourcesLabel(piece)
        .toLowerCase()
        .replace(/^./, (first) => first.toUpperCase()),
      blocks: pieceSourceBlocks(piece),
    },
    {
      heading: 'Closing note',
      blocks: [
        {
          kind: 'runs',
          runs: articleDisclosureRuns(
            articleClosingNote(piece.aiAssisted),
            piece.articleId ?? piece.slug,
          ),
        },
      ],
    },
    // The pieces this one's own prose links to, as real anchors. A piece links to
    // another only where a person authored the link and the destination is
    // already posted, so this is absent on a piece that names no other.
    ...(bodyLinks.length
      ? [
          {
            heading: 'Also on Alethical',
            blocks: [{ kind: 'links' as const, items: bodyLinks }],
          },
        ]
      : []),
    ...(related.length
      ? [
          {
            heading: 'Related reading',
            blocks: [
              {
                kind: 'links' as const,
                items: related.map((entry) => ({ label: entry.title, href: piecePath(entry) })),
              },
            ],
          },
        ]
      : []),
  ];

  return {
    article: true,
    heading: piece.title,
    // A research piece's 2 dates, or a guide's kind, minutes and 1 date — the
    // same line the screen draws under the title.
    subheading: pieceMastheadLine(piece),
    bodyHeading: '',
    // The standfirst, where the piece has one. A guide has none and names its set
    // instead, then opens with plain prose before its first heading — so this is
    // the run of paragraphs the loaded page draws above the first section, in the
    // same order.
    body: [
      ...(piece.dek ? [piece.dek] : []),
      ...researchBlocks(piece.intro ?? []).flatMap((block) =>
        block.kind === 'prose'
          ? block.lines
          : block.kind === 'runs'
            ? [researchRunsText(block.runs)]
            : [],
      ),
    ],
    bodyIsList: false,
    facts: [],
    sections,
    links: [
      articleReturnDestination(from ?? '') ?? {
        label: 'Back to Research & reports',
        href: '/blog',
      },
    ],
  };
}

/** The approved Short post body, including every cited number and caveat, in the first HTML. */
export function shortPostPageSnapshot(piece: ResearchPiece, from?: string): PageSnapshot {
  const sections: SnapshotSection[] = [];
  let current: SnapshotSection = { heading: '', blocks: [] };
  const articleBlocks = shortPostArticleSnapshotBlocks(piece);
  const relatedStart = articleBlocks.findIndex(
    (block) => block.kind === 'heading' && block.text === 'Related reading',
  );
  const closingStart =
    (relatedStart < 0 ? articleBlocks.length : relatedStart) -
    (piece.shortPost?.disclosures.length ?? 0);
  for (const block of articleBlocks.slice(0, closingStart)) {
    if (block.kind === 'heading') {
      if (current.blocks?.length) sections.push(current);
      current = { heading: block.text, blocks: [] };
      continue;
    }
    current.blocks?.push(
      block.runs
        ? { kind: 'runs', runs: [...block.runs], ...(block.role ? { role: block.role } : {}) }
        : { kind: 'prose', lines: [block.text] },
    );
    if (!block.runs && block.links?.length) {
      current.blocks?.push({
        kind: 'links',
        items: block.links.map((link) => ({ label: link.text, href: link.href })),
      });
    }
  }
  if (current.blocks?.length) sections.push(current);
  sections.push({
    heading: 'Closing note',
    blocks: (piece.shortPost?.disclosures?.length
      ? piece.shortPost.disclosures
      : [articleClosingNote(piece.shortPost?.aiAssisted)]
    )
      .filter(
        (line) =>
          line !==
          'A contribution alone does not establish why someone gave, whether it influenced a decision, or whether wrongdoing occurred',
      )
      .map((line) => ({
        kind: 'runs' as const,
        runs: articleDisclosureRuns(line, piece.articleId ?? piece.slug),
      })),
  });
  if (relatedStart >= 0) {
    sections.push({
      heading: 'Related reading',
      blocks: articleBlocks.slice(relatedStart + 1).flatMap((block) =>
        block.links?.length
          ? [
              {
                kind: 'links' as const,
                items: block.links.map((link) => ({ label: link.text, href: link.href })),
              },
            ]
          : [],
      ),
    });
  }
  return {
    article: true,
    heading: piece.title,
    subheading:
      piece.shortPost?.recordsScope === 'cited-filings' ||
      piece.shortPost?.coveragePlacement === 'metadata'
        ? [
            piece.publishedOn ? `PUBLISHED ${isoDateCapsLabel(piece.publishedOn)}` : '',
            shortPostRecordsLine(piece),
          ]
            .filter(Boolean)
            .join(' · ')
        : pieceMastheadLine(piece),
    bodyHeading: '',
    body: piece.dek ? [piece.dek] : [],
    bodyIsList: false,
    facts: [],
    sections,
    links: [
      articleReturnDestination(from ?? '') ?? {
        label: 'Back to Research & reports',
        href: '/blog',
      },
    ],
  };
}

function collectionRecord(piece: ResearchPiece, from?: string): SnapshotRecordLink {
  return {
    label: piece.title,
    detail: [pieceKindLabel(piece), pieceCardMetaLine(piece), piece.dek]
      .filter(Boolean)
      .join(' · '),
    href: from ? articleHrefWithReturn(piecePath(piece), from) : piecePath(piece),
  };
}

export function shortPostsPageSnapshot(page: number): PageSnapshot {
  const selection = shortPostsPage(page, publishedResearch());
  const links: SnapshotLink[] = [{ label: 'Back to Research & reports', href: '/blog' }];
  for (const topic of TOPICS) {
    if (selection.items.some((piece) => piece.topics?.includes(topic.slug))) {
      links.push({ label: topic.label, href: topicPath(topic.slug) });
    }
  }
  if (page > 1)
    links.push({
      label: 'Previous page',
      href: page === 2 ? '/blog/short-posts' : `/blog/short-posts?page=${page - 1}`,
    });
  if (page < selection.pageCount)
    links.push({ label: 'Next page', href: `/blog/short-posts?page=${page + 1}` });
  return {
    heading: 'Articles',
    subheading: '',
    bodyHeading: '',
    body: selection.total === 0 ? ['No articles yet.'] : [],
    bodyIsList: false,
    facts: [],
    records: (selection.items as ResearchPiece[]).map((piece) =>
      collectionRecord(piece, articleReturnHref('archive', piece.slug, String(page))),
    ),
    links,
  };
}

export function readTopicPageSnapshot(topic: TopicSlug, page: number): PageSnapshot {
  const selection = topicPage(topic, page, publishedResearch());
  const label = TOPICS.find((entry) => entry.slug === topic)?.label ?? topic;
  const base = `/blog/topics/${topic}`;
  const links: SnapshotLink[] = [{ label: 'Back to Research & reports', href: '/blog' }];
  if (page > 1)
    links.push({ label: 'Previous page', href: page === 2 ? base : `${base}?page=${page - 1}` });
  if (page < selection.pageCount)
    links.push({ label: 'Next page', href: `${base}?page=${page + 1}` });
  return {
    heading: label,
    subheading: '',
    bodyHeading: '',
    body: selection.total === 0 ? ['No articles about this topic yet.'] : [],
    bodyIsList: false,
    facts: [],
    records: (selection.items as ResearchPiece[]).map((piece) =>
      collectionRecord(piece, articleReturnHref('topic', piece.slug, String(page), topic)),
    ),
    links,
  };
}

export function readCollectionPageSnapshot(
  kind: 'research' | 'guides' | 'set',
  page: number,
  setSlug = 'how-the-money-works',
): PageSnapshot {
  const bySlug = new Map(publishedResearch().map((piece) => [piece.slug, piece]));
  const research = collectionPage(researchReportItems(), page);
  const guides = guideCollectionItems();
  const chosenGuides =
    kind === 'set'
      ? guides.filter((item) => item.kind === 'group' && item.slug === setSlug)
      : collectionPage(guides, page).items;
  const selected =
    kind === 'research'
      ? research.items
      : chosenGuides.flatMap((item) => (item.kind === 'group' ? item.members : [item.piece]));
  const records = selected
    .map((entry) => bySlug.get(entry.slug))
    .filter((piece): piece is ResearchPiece => Boolean(piece));
  const heading =
    kind === 'research'
      ? 'Research reports'
      : kind === 'guides'
        ? 'Guides'
        : chosenGuides[0]?.kind === 'group'
          ? chosenGuides[0].name
          : 'Guides';
  const base = kind === 'set' ? `/blog/sets/${setSlug}` : `/blog/${kind}`;
  const pages = kind === 'research' ? research.pageCount : collectionPage(guides, page).pageCount;
  const links: SnapshotLink[] = [
    {
      label: kind === 'set' ? 'Back to Guides' : 'Back to Research & reports',
      href: kind === 'set' ? '/blog/guides' : '/blog',
    },
  ];
  if (kind === 'guides')
    for (const item of chosenGuides)
      if (item.kind === 'group') links.push({ label: item.name, href: `/blog/sets/${item.slug}` });
  if (page > 1)
    links.push({ label: 'Previous page', href: page === 2 ? base : `${base}?page=${page - 1}` });
  if (page < pages && kind !== 'set')
    links.push({ label: 'Next page', href: `${base}?page=${page + 1}` });
  return {
    heading,
    subheading: '',
    bodyHeading: '',
    body: [],
    bodyIsList: false,
    facts: [],
    records: records.map((piece) =>
      collectionRecord(piece, articleReturnHref(kind, piece.slug, String(page))),
    ),
    links,
  };
}

/**
 * The /blog page, with one crawlable link per posted piece. The link is the
 * point: without it the route to an older piece exists only after the app has
 * run, so an archive is unreachable on a first visit.
 */
export function readPageSnapshot(
  pieces: readonly ResearchPiece[],
  events: readonly PublishedEvent[] = orderedEvents(),
  now = Date.now(),
): PageSnapshot {
  const groups = readGroups(pieces);
  const bySlug = new Map(pieces.map((piece) => [piece.slug, piece]));
  const reports = researchReportItems()
    .slice(0, 3)
    .map((entry) => bySlug.get(entry.slug))
    .filter((piece): piece is ResearchPiece => Boolean(piece));
  const guides = guideCollectionItems()
    .slice(0, 3)
    .flatMap((item) => (item.kind === 'group' ? item.members : [item.piece]))
    .map((entry) => bySlug.get(entry.slug))
    .filter((piece): piece is ResearchPiece => Boolean(piece));
  const articles = groups.shortPosts
    .slice(0, 3)
    .map((entry) => bySlug.get(entry.slug))
    .filter((piece): piece is ResearchPiece => Boolean(piece));
  const writingRecord = (piece: ResearchPiece) => ({
    label: piece.title,
    detail: [pieceCardMetaLine(piece), pieceCardSecondaryLine(piece)].filter(Boolean).join(' · '),
    href: piecePath(piece),
  });
  return {
    // The page's own name, the same word the visually hidden `h1` carries, so the
    // served document and the loaded page name the page identically. What the page
    // is about is the note below it, which is where the loaded page puts it too.
    heading: READ_PAGE_NAME,
    subheading: '',
    bodyHeading: '',
    body:
      pieces.length || events.length
        ? [READ_PAGE_INTRO]
        : [READ_PAGE_INTRO, READ_PAGE_EMPTY_TITLE, READ_PAGE_EMPTY_BODY],
    bodyIsList: false,
    facts: [],
    records: [
      ...articles.map(writingRecord),
      ...reports.map(writingRecord),
      ...events.slice(0, 3).map((event) => ({
        label: event.name,
        detail:
          event.slug === 'forward-debate-2026' && !eventSummaryShowsLogistics(event, now)
            ? `Hosted by Alethical · ${event.district} · ${eventSummaryDate(event)} · Watch the debate`
            : `${eventSummaryDate(event)} · ${event.tagline}${eventSummaryShowsLogistics(event, now) ? ` · ${event.locationName} · ${event.city} · Free admission` : ''}`,
        href: eventPath(event),
      })),
      ...guides.map(writingRecord),
    ],
    // The page's own back link, to the section the nav calls "Campaign finance and lobbying".
    links: [
      ...(groups.shortPosts.length ? [{ label: 'All articles', href: '/blog/short-posts' }] : []),
      ...(reports.length ? [{ label: 'All research reports', href: '/blog/research' }] : []),
      ...(events.length ? [{ label: 'All debates and recordings', href: EVENTS_PATH }] : []),
      ...(guides.length ? [{ label: 'All guides', href: '/blog/guides' }] : []),
      { label: MONEY_SECTION_NAME, href: '/money' },
    ],
  };
}

// --- The campaign money section ---

/**
 * The money section's first server response: the landing, the register of
 * filers, one committee's record, and that committee's full payments list
 * (issue #1812).
 *
 * Until this, all 4 addresses sent a title and an empty body, so the 1,603
 * committee records had no sentence and no link a search engine could read, and
 * the register's own list served 0 anchors. This is exactly the defect §20.4
 * recorded on the research page and §21 cured there, applied to the money
 * section — the addresses in
 * `docs/architecture/page-metadata-for-search-and-sharing-decisions.md` §22.
 *
 * **Rule 12 of `.claude/rules/grounded-answers.md` binds every figure below, and
 * a served figure is a published claim about a named organisation.** So none of
 * these functions formats a number of its own: every amount goes through
 * `formatMoney`, every absent one through `moneyFigure`, and both the total the
 * committee reported and the payments we can list are served with the sentence
 * that says they are different figures. Nothing here subtracts one from the
 * other, nothing implies one payment funded another, and every page carrying a
 * money figure carries the day we copied the Board's files.
 *
 * The year and the tab in an address are deliberately ignored: the body serves
 * the page's canonical state, exactly as a bill's body serves its Summary
 * whichever tab the address names. The app then draws the requested year.
 */

/** The server's own vocabulary for whether a block of figures may be read at
 *  all. Anything it does not name is "we could not tell", never a 0. */
function committeeBlockState(state: string | null | undefined): MoneyBlockState {
  if (state === 'reported') return 'reported';
  if (state === 'not_reported') return 'not_reported';
  return 'unavailable';
}

export interface MoneyLandingSnapshotSource {
  registeredLobbyists?: number | null;
  /** The register's own size, read live. Null when the count is not served. */
  registerFilerCount: number | null;
  /** When we last copied the Board's files, as the served instant. */
  filesLastCopiedAt: string | null;
  paymentCopiedAt?: PaymentCopyDates;
  /** When we last copied the Board's register, report catalogue and official
   *  totals: its own copy, its own date (#2344). */
  registerLastCopiedAt?: string | null;
  lobbyingFilesLastCopiedAt?: string | null;
  filings?: MoneyFilingsFeed | null;
}

export function moneyLandingPageSnapshot(
  source: MoneyLandingSnapshotSource,
  researchPieces: readonly ResearchPiece[] = piecesLabelledResearch(),
): PageSnapshot {
  const committeeCount = laneCountLine(source.registerFilerCount, 'registered filers');
  const newestPiece = researchPieces[0];
  const filings = source.filings;
  return {
    heading: MONEY_LANDING_HEADING,
    subheading: '',
    bodyHeading: '',
    body: [MONEY_LANDING_SUBTITLE],
    bodyIsList: false,
    recordsBeforeSections: true,
    // Indexable destinations only. Who got paid opens the noindex name search.
    records: [
      {
        label: MONEY_LANE_LEGISLATORS.title,
        detail: MONEY_LANE_LEGISLATORS.body,
        href: '/legislators?tab=money',
      },
      {
        label: MONEY_LANE_COMMITTEES.title,
        detail: [MONEY_LANE_COMMITTEES.body, committeeCount].filter(Boolean).join(' · '),
        href: '/money/committees',
      },
      {
        label: MONEY_LANE_BY_RACE.title,
        detail: MONEY_LANE_BY_RACE.body,
        href: '/money/races',
      },
      {
        label: MONEY_LANE_OUTSIDE_SPENDING.title,
        detail: MONEY_LANE_OUTSIDE_SPENDING.body,
        href: OUTSIDE_SPENDING_PATH,
      },
      {
        label: MONEY_LANE_LOBBYING.title,
        detail: [MONEY_LANE_LOBBYING.body, moneyLandingLobbyistCount(source.registeredLobbyists)]
          .filter(Boolean)
          .join(' · '),
        href: '/money/lobbying',
      },
    ],
    facts: [],
    sections: [
      {
        heading: RESEARCH_ROW_LABEL,
        separated: true,
        researchFeature: true,
        body: newestPiece
          ? [
              newestPiece.title,
              newestPiece.dek,
              `PUBLISHED ${isoDateCapsLabel(newestPiece.publishedOn)}`,
            ]
          : [RESEARCH_ROW_EMPTY],
        items: newestPiece ? [{ label: RESEARCH_ROW_LINK, href: piecePath(newestPiece) }] : [],
      },
      {
        heading: MONEY_SOURCES_HEADING,
        separated: true,
        body: [
          MONEY_SOURCES_ATTRIBUTION,
          ...paymentSourceCopyLines(source.paymentCopiedAt),
          ...(source.registerLastCopiedAt
            ? [
                `Committee register and report totals last copied: ${centralDateLabel(source.registerLastCopiedAt)}`,
                REPORT_TOTALS_OWN_DATE_NOTE,
              ]
            : []),
          ...(source.lobbyingFilesLastCopiedAt
            ? [`Lobbying files last copied: ${centralDateLabel(source.lobbyingFilesLastCopiedAt)}`]
            : []),
          MONEY_SOURCES_PERIOD_NOTE,
        ],
        sourceGroups: MONEY_SOURCE_GROUPS,
      },
      {
        heading: MONEY_LANDING_COVERAGE_HEADING,
        body: [...MONEY_LANDING_RECORD_DOES_NOT_COVER],
        bodyIsList: true,
      },
      ...(filings?.state === 'reported' && filings.filings.length > 0
        ? [
            {
              heading: RECENT_FILINGS_HEADING,
              separated: true,
              body: [
                newestPeriodSentence(filings.newestPeriod),
                orderingSentence(filings.orderedBy),
              ].filter((line): line is string => !!line),
              items: filings.filings.map((filing) => ({
                label: filing.filerName,
                detail: [
                  filing.reportName,
                  filingPeriodLine(filing),
                  filedDateSentence(filing.filedDate),
                ]
                  .filter(Boolean)
                  .join(' · '),
                ...(filing.registrationNumber
                  ? {
                      href: `/money/committees/${encodeURIComponent(committeeSlug(filing.filerName, filing.registrationNumber))}`,
                    }
                  : {}),
              })),
            },
          ]
        : []),
    ],
    links: [{ label: READ_PAGE_HEADING, href: '/blog' }],
  };
}

export interface CommitteeDirectorySnapshotSource {
  registration_number?: string | null;
  name?: string | null;
  kind?: string | null;
  sub_type?: string | null;
  office?: string | null;
  district?: string | null;
  termination_date?: string | null;
}

/**
 * One numbered page of the register, with an ordinary link per filer.
 *
 * The links are the whole point: the register was a "Show more" button, and
 * Google states it does not press buttons, so 1,553 of the 1,603 committee pages
 * had no ordinary link anywhere on the site (§20.5 rule 2).
 */
export function committeeDirectoryPageSnapshot(
  committees: readonly CommitteeDirectorySnapshotSource[],
  totals: { listTotal: number; registerTotal: number | null; asOf: string | null },
  page: number,
  pageSize: number,
): PageSnapshot {
  const totalPages = directoryTotalPages(totals.listTotal, pageSize);
  const showing = committeeShowingLine(page, committees.length, totals.listTotal, 'all');
  return {
    heading: COMMITTEE_LIST_TITLE,
    subheading: registerCountLine(totals.registerTotal, totals.asOf) ?? '',
    bodyHeading: '',
    body: [COMMITTEE_LIST_DEK, ...(showing ? [showing] : [])],
    bodyIsList: false,
    facts: [],
    records: committees.map((committee) => {
      const registrationNumber = clean(committee.registration_number);
      const name = clean(committee.name);
      const closed = closedChipLabel(committee.termination_date);
      return {
        label: name,
        detail: [
          committeeRowMeta({
            kind: committee.kind ?? null,
            subType: committee.sub_type ?? null,
            office: committee.office ?? null,
            district: committee.district ?? null,
          }),
          closed,
          `REG ${registrationNumber}`,
        ]
          .filter(Boolean)
          .join(' · '),
        href: `/money/committees/${encodeURIComponent(committeeSlug(name, registrationNumber))}`,
      };
    }),
    sections: [
      { heading: '', body: [COMMITTEE_LIST_NOTE, COMMITTEE_LIST_SOURCE], bodyIsList: false },
      {
        heading: MONEY_LIST_COVERAGE_HEADING,
        body: [...MONEY_LIST_COVERAGE],
        bodyIsList: true,
      },
    ],
    links: [
      ...(page > 1
        ? [{ label: 'Previous', href: directoryPagePath('/money/committees', page - 1) }]
        : []),
      ...(page < totalPages
        ? [{ label: 'Next', href: directoryPagePath('/money/committees', page + 1) }]
        : []),
      { label: MONEY_LANDING_HEADING, href: '/money' },
    ],
  };
}

/**
 * The race directory or 1 complete selected group, matching the address.
 *
 * The initial directory contains group links and counts without every committee's
 * money. A selected group carries both figures and their own dates, using the
 * same wording helpers as the screen (`grounded-answers.md` rule 12).
 */
export function moneyByRacePageSnapshot(
  page: MoneyByRacePage,
  params: { office?: string; group?: string; q?: string } = {},
): PageSnapshot {
  const office = officeFilterFromParam(params.office, page.offices);
  const selected = params.group
    ? page.contests.find((contest) => contest.anchor === params.group)
    : undefined;
  const directory = office
    ? page.contests.filter((contest) => contest.office === office)
    : page.contests;
  const order = directory.length > 1 ? racesOrderingLine(page.orderedBy, office) : null;
  const date = registerDateLine(page.asOf);
  const limits: SnapshotSection = {
    heading: RACE_COVERAGE_HEADING,
    body: [...RACE_COVERAGE, ...(!selected ? [RACE_DONOR_EXPLANATION] : [])],
    bodyIsList: false,
    items: [],
  };
  const directoryHref = racesDirectoryHref(page.year);
  if (params.group && !selected) {
    return {
      heading: MONEY_BY_RACE_TITLE,
      subheading: '',
      bodyHeading: '',
      body: [
        'Candidate committees raise and spend money for a candidate’s campaign.',
        RACE_REGISTRATION_NOTE,
        'Couldn’t find this office, district or court seat in our records',
      ],
      bodyIsList: false,
      facts: [],
      sections: [limits],
      links: [{ label: 'Choose another office, district or court seat', href: directoryHref }],
    };
  }
  if (!selected) {
    return {
      heading: MONEY_BY_RACE_TITLE,
      subheading: racesCountLine(directory.length, shownCommitteeCount(directory)) ?? '',
      bodyHeading: '',
      body: [
        MONEY_BY_RACE_DEK,
        RACE_REGISTRATION_NOTE,
        ...(date ? [date] : []),
        ...(directory.length
          ? ['Choose an office, district or court seat to see its committees']
          : [noContestsTitle(office), 'This does not mean there are no candidates.']),
        ...(order ? [order] : []),
      ],
      bodyIsList: false,
      facts: [],
      records: directory.map((contest) => {
        const [label, count] = contestHeadingParts(contest);
        return {
          label,
          detail: `${count} · View committees`,
          href: raceGroupHref(contest, page.year),
        };
      }),
      recordsBeforeSections: true,
      sections: [limits],
      links: [
        ...(office ? [{ label: 'Show all offices', href: directoryHref }] : []),
        { label: BACK_TO_MONEY_SECTION, href: '/money' },
      ],
    };
  }
  const [seat, count] = contestHeadingParts(selected);
  return {
    heading: seat,
    subheading: count,
    bodyHeading: '',
    body: [
      'Candidate committees raise and spend money for a candidate’s campaign.',
      RACE_REGISTRATION_NOTE,
      ...(date ? [date] : []),
      figuresYearLine(page.year),
      'Committee names A–Z',
      RACE_COMPARISON_NOTE,
      MONEY_BY_RACE_NOTE,
      ...(selected.periodsDiffer ? [MIXED_PERIODS_NOTE] : []),
      ...RACE_FIGURE_DEFINITIONS.map((definition) => `${definition.label}: ${definition.text}`),
      RACE_DONOR_EXPLANATION,
      ...(page.fetchedAt ? [`${FILES_COPIED_LABEL} ${centralDateLabel(page.fetchedAt)}`] : []),
    ],
    bodyIsList: false,
    facts: [],
    records: selected.committees.map((committee) => ({
      label: committee.name,
      detail: [
        `Registration ${committee.registrationNumber}`,
        closedChipLabel(committee.terminationDate) || (committee.isClosed ? 'Closed' : ''),
        ...committeeFigures(committee, page.year).flatMap((figure) => [
          `${figure.label}: ${figure.text}`,
          figure.period ?? '',
        ]),
      ]
        .filter(Boolean)
        .join(' · '),
      href: `/money/committees/${encodeURIComponent(committeeSlug(committee.name, committee.registrationNumber))}?year=${page.year}`,
    })),
    recordsBeforeSections: true,
    sections: [limits],
    links: [
      { label: 'Back to Money by race', href: directoryHref },
      { label: BACK_TO_MONEY_SECTION, href: '/money' },
    ],
  };
}

/**
 * The outside-spending record's own address, `/money/outside-spending` (#1966
 * criterion 3). Until now this address returned a title and an empty body, so a
 * reader saw nothing at all until the program loaded and the data service
 * answered — and on this page that read is 2,975 ms when Cloudflare misses,
 * which made it the slowest first load on the money pages.
 *
 * The bare address now introduces browsing groups or committees inside this same
 * record. The first response has the overview payload but not the directory
 * payload, so it serves the overview and the 2 real browsing destinations without
 * inventing a name. The loaded screen then adds the chosen 12-name page.
 */
export function outsideSpendingPageSnapshot(page: OutsideSpendingRecordPage): PageSnapshot {
  const figures = page.state === 'reported' ? page.figures : null;
  const total = figures ? formatMoney(figures.amountTotal) : null;
  const copiedOn = page.fetchedAt ? centralDateLabel(page.fetchedAt) : null;
  const body = figures
    ? [
        outsideBrowsePeriod(page),
        OUTSIDE_BROWSE_SCOPE,
        total ?? 'Some payments have no amount recorded, so we cannot show a complete total',
        ...(total ? ['Total of the listed payments for this period'] : []),
        paymentRecordCountLabel(figures.rowCount),
        'Payments supporting or opposing',
        directionCountLine(figures.supportingCount, 'supporting'),
        directionCountLine(figures.opposingCount, 'opposing'),
        ...(figures.directionNotRecordedCount
          ? [directionNotRecordedLine(figures.directionNotRecordedCount)]
          : []),
        inKindCountLine(figures.inKindCount),
        'Payments in goods or services are included in the counts above',
      ]
    : page.state === 'unavailable'
      ? [RECORD_UNAVAILABLE_TITLE, RECORD_UNAVAILABLE_WHY]
      : [
          page.year
            ? `No outside-spending records for ${page.year}`
            : 'No outside-spending records available',
          page.year
            ? 'We have no matching records for this year. That does not mean nothing was spent.'
            : 'We have no outside-spending records to show from our current copy',
        ];
  return {
    heading: OUTSIDE_SPENDING_HEADING,
    subheading: OUTSIDE_BROWSE_INTRO,
    bodyHeading: figures ? 'Spending in these records' : '',
    body,
    bodyIsList: false,
    facts: [],
    sections: [
      {
        heading: 'How to read these records',
        blocks: [{ kind: 'prose', lines: [HOW_TO_READ_OUTSIDE] }],
      },
      {
        heading: 'Limits of these records',
        blocks: [{ kind: 'prose', lines: [OUTSIDE_LIMITS, OUTSIDE_OUTCOMES] }],
      },
      {
        heading: 'Source: Minnesota Campaign Finance and Public Disclosure Board',
        blocks: [
          {
            kind: 'links',
            items: [
              {
                label: 'Minnesota’s campaign-finance downloads',
                href: OUTSIDE_DOWNLOADS,
              },
            ],
          },
          {
            kind: 'prose',
            lines: [
              'On the state’s download page, choose ‘All’ under ‘Itemized independent expenditures of over $200’',
              ...(copiedOn ? [`Records copied ${copiedOn}`] : []),
            ],
          },
        ],
      },
    ],
    links: [
      { label: 'Who spent?', href: '/money/outside-spending?browse=groups' },
      {
        label: 'Who was supported or opposed?',
        href: '/money/outside-spending?browse=committees',
      },
      { label: MONEY_LANDING_HEADING, href: '/money' },
    ],
  };
}

/**
 * The name search at `/money/search` (#1966 criterion 3). Head only until now, so
 * the page was blank for about 2 seconds before anything explained what it
 * searches.
 *
 * The results themselves are whatever a reader typed and belong to the app; what
 * a first response can carry is the page's own explanation, and the sentence
 * saying what these records do not cover — which the screen deliberately prints
 * ABOVE the results, because somebody who searches a name, finds nothing and is
 * told nothing concludes that the person gave nothing rather than that we do not
 * hold the record.
 */
export function moneySearchPageSnapshot(query = ''): PageSnapshot {
  // An address carrying a name is a reader who has already searched, so the
  // served page says what the screen says while it looks: that name in the
  // heading, and the screen's own waiting sentence under it. Serving the
  // empty-query card told them to type a name they had just typed
  // (issue #2024).
  const searching = query.trim().length > 0;
  return {
    heading: nameSearchHeading(query),
    subheading: '',
    // The screen prints the waiting sentence as a plain line above its
    // placeholder rows, with no heading over it, so this carries no heading
    // either.
    bodyHeading: searching ? '' : NAME_SEARCH_EMPTY_QUERY_TITLE,
    body: searching ? [NAME_SEARCH_WAITING] : [NAME_SEARCH_EMPTY_QUERY_WHY],
    bodyIsList: false,
    facts: [],
    sections: [
      {
        heading: MONEY_LIST_COVERAGE_HEADING,
        body: [...MONEY_LIST_COVERAGE],
        bodyIsList: true,
      },
    ],
    links: [
      { label: BROWSE_ALL_COMMITTEES, href: '/money/committees' },
      { label: OUTSIDE_SPENDING_HEADING, href: OUTSIDE_SPENDING_PATH },
      { label: MONEY_LANDING_HEADING, href: '/money' },
    ],
  };
}

/**
 * Every payment filed under one printed name, as text, in the first response
 * (`/money/payments?name=…&role=…`). The same rows the app's first page draws,
 * in the same order the server serves them (newest first), each with the
 * committee link the interactive row offers. Every sentence is the screen's own
 * wording (`lib/paymentsUnderName.ts`), so the served page and the drawn page
 * cannot say different things about the same spelling.
 */
export function paymentsUnderNamePageSnapshot(
  name: string,
  role: PaymentNameRole,
  page: {
    state?: string | null;
    rows: readonly PaymentUnderNameRow[];
    hasMore: boolean;
    fetchedAt?: string | null;
  },
): PageSnapshot {
  const served = page.state === 'reported';
  const copiedOn = page.fetchedAt ? centralDateLabel(page.fetchedAt) : null;
  const body = [
    paymentsUnderNameStandfirst(role),
    ...(role === 'contributor' ? [RECEIVED_PAYMENT_TYPES_NOTE] : []),
    ...(role === 'independent_vendor' ? [INDEPENDENT_IS_A_SEPARATE_FILING] : []),
    filesLastCopiedLine(copiedOn),
  ];
  const rows = served ? page.rows : [];
  const listState: string[] = served
    ? rows.length > 0
      ? // No filer count: the served page reads the rows one at a time, and a
        // count over a capped list would read as the number of committees that filed.
        [paymentsShowingLine(rows.length, null, page.hasMore, role), ORDERED_NEWEST_FIRST]
      : [nothingFiledTitle(name), nothingFiledWhy(role)]
    : [RECORDS_UNAVAILABLE_TITLE, RECORDS_UNAVAILABLE_WHY];
  const contributionDetails =
    role === 'contributor'
      ? {
          heading: 'How these records are counted',
          blocks: [
            {
              kind: 'prose' as const,
              lines: [
                NAME_REGISTRATION_DIFFERENCE,
                SMALL_CONTRIBUTION_LIMIT,
                REPEATED_RECORD_LIMIT,
                CONTRIBUTION_PERIOD_LIMIT,
                FILE_COPY_MEANING,
              ],
            },
            {
              kind: 'links' as const,
              items: [
                {
                  label: CONTRIBUTION_REPORTING_LABEL,
                  href: CONTRIBUTION_REPORTING_URL,
                },
              ],
            },
          ],
        }
      : null;
  return {
    heading: paymentsUnderNameHeading(name, role),
    subheading: '',
    bodyHeading: '',
    body,
    bodyIsList: false,
    facts: [],
    sections: [
      ...(contributionDetails ? [contributionDetails] : []),
      {
        heading: listState[0],
        body: [
          ...listState.slice(1),
          ...(rows.length > 0 ? [paymentsUnderNameListNote(role)] : []),
        ],
        bodyIsList: false,
        items: rows.map((row) => ({
          label: [
            row.name,
            row.inKind ? IN_KIND_CHIP : '',
            row.meta,
            row.date ?? 'Date not given in the filing',
            row.amount ?? 'Amount not given',
          ]
            .filter(Boolean)
            .join(' · '),
          // The same destination the interactive row offers, and only where this
          // release holds that number as a filer, so the link opens a page that exists.
          href:
            row.linkNumber && row.linkName
              ? `/money/committees/${encodeURIComponent(committeeSlug(row.linkName, row.linkNumber))}`
              : undefined,
        })),
      },
      {
        heading: MONEY_LIST_COVERAGE_HEADING,
        body: [...paymentsUnderNameCoverage(role)],
        bodyIsList: true,
      },
    ],
    links: [
      { label: 'Search another name', href: '/money/search' },
      { label: MONEY_LANDING_HEADING, href: '/money' },
    ],
  };
}

/** One committee-year's dated records, without the separate current ownership answer. */
export interface CommitteeMoneySnapshotSource {
  registration_number?: string | null;
  committee_name?: string | null;
  entity_type?: string | null;
  entity_sub_type?: string | null;
  year?: number | null;
  fetched_at?: string | null;
  payment_copied_at?: {
    contributions?: string | null;
    expenditures?: string | null;
    independent_expenditures?: string | null;
  } | null;
  filings_copied_at?: string | null;
  register?: {
    state?: string | null;
    kind?: string | null;
    name?: string | null;
    office?: string | null;
    district?: string | null;
    registration_date?: string | null;
    termination_date?: string | null;
    as_of?: string | null;
    retained?: boolean | null;
    copied_on?: string | null;
  } | null;
  money_in?: {
    state?: string | null;
    other_receipts?: { receipt_type: string; total: string; payments: number }[] | null;
    reported_period_start?: string | null;
    source_url?: string | null;
  } | null;
  money_out?: {
    state?: string | null;
    itemized_payment_total?: string | null;
    itemized_payments?: number | null;
    in_kind_total?: string | null;
    by_type?: { type: string; total: string; payments: number }[] | null;
    reported_total?: string | null;
    reported_through?: string | null;
    stated_spending_state?: string | null;
    source_url?: string | null;
  } | null;
  split?: {
    state?: string | null;
    reported_total?: string | null;
    reported_through?: string | null;
    named_total?: string | null;
    named_payments?: number | null;
    named_in_kind_total?: string | null;
    unnamed_total?: string | null;
    stated_split_state?: string | null;
  } | null;
}

/** The one shape both money snapshots read, so they cannot disagree about a
 *  committee's identity, its state, or the day we copied its figures. */
interface CommitteeIdentity {
  registrationNumber: string;
  name: string;
  slug: string;
  registerKind: string | null;
  isBallot: boolean;
  isPartyUnit: boolean;
  eyebrow: string | null;
  subheading: string;
  /** The same facts as `subheading`, minus the eyebrow, as the drawn chip row. */
  chips: string[];
  paymentCopiedAt: PaymentCopyDates;
  filingsCopiedOn: string | null;
  state: 'closed-empty' | 'empty-year' | 'figures';
  periodLine: string | null;
  periodDetail: string;
  /** The note for a committee the register no longer lists (#2344), or null. */
  formerRegisterNote: string | null;
}

/**
 * The header's one line: the register's kind, the registration number, what the
 * committee registered for, and the closed chip.
 *
 * The drawn page puts the kind in an eyebrow above the title and the
 * registered-for line in a chip below it, so a filer whose register entry states
 * only its kind reads correctly there. On one served line the same 2 strings
 * would read "Political committee or fund · Registered as: political
 * committee or fund", so the second is dropped when it only repeats the first.
 */
function subheadingFor(parts: {
  eyebrow: string | null;
  registrationNumber: string;
  registeredFor: string | null;
  notInRegister: boolean;
  closed: string | null;
  former?: string | null;
}): string {
  const eyebrow = clean(parts.eyebrow).toLowerCase();
  const registeredFor = clean(parts.registeredFor);
  const repeatsTheKind = Boolean(eyebrow) && registeredFor.toLowerCase().endsWith(eyebrow);
  return [
    parts.eyebrow ?? '',
    `REG ${parts.registrationNumber}`,
    repeatsTheKind ? '' : registeredFor,
    parts.notInRegister ? NOT_IN_REGISTER_LINE : '',
    parts.closed ?? '',
    parts.former ?? '',
  ]
    .filter(Boolean)
    .join(' · ');
}

function committeeIdentity(
  money: CommitteeMoneySnapshotSource,
  fallbackRegistrationNumber: string,
): CommitteeIdentity {
  const register = money.register ?? {};
  const split = money.split ?? {};
  const moneyIn = money.money_in ?? {};
  const moneyOut = money.money_out ?? {};
  const registrationNumber = clean(money.registration_number) || fallbackRegistrationNumber;
  // The register's own spelling wins, exactly as the screen's canonical forward
  // decides it, so the served address is the one the app rewrites to.
  const name =
    clean(register.name) || clean(money.committee_name) || `Committee ${registrationNumber}`;
  const registerKind =
    register.state === 'reported'
      ? (register.kind ?? null)
      : registerKindFromEntityType(money.entity_type);
  const registerView = {
    terminationDate: register.termination_date ?? null,
    asOf: register.as_of ?? null,
    retained: register.retained === true,
    copiedOn: register.copied_on ?? null,
  };
  const state = yearDisplayState({
    register: { terminationDate: register.termination_date ?? null },
    split: { reportedTotal: split.reported_total ?? null },
    moneyIn: {
      state: moneyIn.state ?? '',
      otherReceipts: moneyIn.other_receipts ?? [],
    },
    moneyOut: {
      state: moneyOut.state ?? '',
      reportedTotal: moneyOut.reported_total ?? null,
      byType: moneyOut.by_type ?? [],
    },
  });
  const paymentCopiedAt = {
    contributions: money.payment_copied_at?.contributions ?? null,
    expenditures: money.payment_copied_at?.expenditures ?? null,
    independentExpenditures: money.payment_copied_at?.independent_expenditures ?? null,
  };
  const year = money.year ?? new Date().getFullYear();
  const isPartyUnit = registerKind === 'party_unit';
  return {
    registrationNumber,
    name,
    slug: committeeSlug(name, registrationNumber),
    registerKind,
    isBallot: isBallotQuestionFiler(money.entity_sub_type),
    isPartyUnit,
    eyebrow: committeeEyebrow(registerKind, money.entity_sub_type),
    subheading: subheadingFor({
      eyebrow: committeeEyebrow(registerKind, money.entity_sub_type),
      registrationNumber,
      registeredFor: registeredForLine({
        kind: registerKind,
        office: register.office ?? null,
        district: register.district ?? null,
      }),
      notInRegister: register.state === 'not_registered',
      closed: closedChipLabel(register.termination_date),
      former: formerRegisterChipLabel(registerView),
    }),
    chips: [
      `REG ${registrationNumber}`,
      clean(
        registeredForLine({
          kind: registerKind,
          office: register.office ?? null,
          district: register.district ?? null,
        }),
      ),
      register.state === 'not_registered' ? NOT_IN_REGISTER_LINE : '',
      (closedChipLabel(register.termination_date) ?? '').toUpperCase(),
      (formerRegisterChipLabel(registerView) ?? '').toUpperCase(),
    ].filter(Boolean),
    state,
    formerRegisterNote: formerRegisterNote(registerView),
    paymentCopiedAt,
    filingsCopiedOn: money.filings_copied_at ? centralDateLabel(money.filings_copied_at) : null,
    periodLine:
      state === 'closed-empty'
        ? closedPeriodLine(register.termination_date)
        : state === 'empty-year'
          ? uncoveredPeriodLine(year)
          : coveredPeriodLine(
              split.reported_through ?? moneyOut.reported_through ?? null,
              moneyIn.reported_period_start,
            ),
    periodDetail:
      state === 'closed-empty'
        ? closedPeriodDetail(register.termination_date, null)
        : state === 'empty-year'
          ? uncoveredPeriodDetail(year, null)
          : coveredPeriodDetail(split.reported_through ?? moneyOut.reported_through ?? null, null, {
              isPartyUnit,
              reportedPeriodStart: moneyIn.reported_period_start ?? null,
            }),
  };
}

/** The address a committee's record actually lives at, from its register name. */
export function committeeSnapshotPath(
  money: CommitteeMoneySnapshotSource,
  fallbackRegistrationNumber: string,
  view: 'page' | 'payments' = 'page',
): string {
  const { slug } = committeeIdentity(money, fallbackRegistrationNumber);
  const base = `/money/committees/${encodeURIComponent(slug)}`;
  return view === 'payments' ? `${base}/payments` : base;
}

/**
 * The register facts a committee's own title and description are built from:
 * its filed name, the address that name makes, the Board's kind for it, and
 * what it registered for. Read through the same `committeeIdentity` the served
 * body reads, so the head can never describe a committee the body does not.
 */
export function committeeMetadataRecord(
  money: CommitteeMoneySnapshotSource,
  fallbackRegistrationNumber: string,
): { name: string; canonicalSlug: string; kind: string | null; registeredFor: string | null } {
  const identity = committeeIdentity(money, fallbackRegistrationNumber);
  const register = money.register ?? {};
  return {
    name: identity.name,
    canonicalSlug: identity.slug,
    kind: identity.eyebrow,
    registeredFor: registeredForLine({
      kind: identity.registerKind,
      office: register.office ?? null,
      district: register.district ?? null,
    }),
  };
}

/** The heading a committee's record carries, for its own title tag. */
export function committeeSnapshotName(
  money: CommitteeMoneySnapshotSource,
  fallbackRegistrationNumber: string,
): string {
  return committeeIdentity(money, fallbackRegistrationNumber).name;
}

/**
 * The large-contribution notices card as plain text (#2347): the same words the card
 * draws, in its order, so a reader of the served page gets every notice, its status,
 * its window's chip and the list's copy date before the app loads. `null` wherever the
 * card itself draws nothing.
 */
function committeeNoticesSection(
  payload: unknown,
  today: string,
): { heading: string; blocks: SnapshotBlock[] } | null {
  const notices = committeeNoticesFromPayload(payload);
  if (!notices || !noticesCardDraws(notices)) return null;
  const blocks: SnapshotBlock[] = [{ kind: 'prose', lines: [noticesLead(notices.threshold)] }];
  for (const window of notices.windows) {
    const state = windowOpenState(window, today);
    const chip =
      state === 'open' ? NOTICE_WINDOW_OPEN : state === 'not_open' ? NOTICE_WINDOW_NOT_OPEN : null;
    blocks.push({
      kind: 'prose',
      lines: [[window.label, noticeWindowDates(window), chip].filter(Boolean).join(' · ')],
    });
    if (state === 'not_open') continue;
    if (!window.notices.length) {
      blocks.push({ kind: 'prose', lines: [NOTICE_WINDOW_NONE] });
      continue;
    }
    blocks.push({
      kind: 'bullets',
      items: window.notices.map((notice) => {
        const tab = notice.matchedPayment
          ? (MONEY_DETAILS_TABS.find(
              (item) => item.id === contributionTab(notice.matchedPayment!.contributorType),
            )?.label ?? null)
          : null;
        return [
          notice.amended ? `${notice.contributor} ${AMENDED_CHIP}` : notice.contributor,
          formatMoney(notice.amount) ?? '',
          ...noticeDetailParts(notice, moneyDetailsCopy.inKindMarker),
          ...(notice.amended ? [noticeFirstFiledLine(notice) ?? ''] : []),
          noticeStatusText(notice, tab, notices.reportCoveredThrough),
        ]
          .filter(Boolean)
          .join(' · ');
      }),
    });
    blocks.push({
      kind: 'links',
      items: window.notices.map((notice) => ({
        label: noticePdfAccessibleName(notice),
        href: notice.pdfUrl,
      })),
    });
  }
  if (notices.anyAmended) blocks.push({ kind: 'prose', lines: [NOTICE_AMENDED_NOTE] });
  blocks.push({
    kind: 'links',
    items: [{ label: noticesCopiedLine(notices.copiedOn), href: notices.sourceUrl }],
  });
  return { heading: NOTICES_HEADING, blocks };
}

/** The unlinked-statements card as plain text (#2347): its heading, its sentence, and
 *  each statement's 4 labelled fields and PDF. The details a read statement loads on
 *  demand are the app's; every field shown here is one the card also draws. */
function unlinkedStatementsSection(
  payload: unknown,
): { heading: string; blocks: SnapshotBlock[] } | null {
  const listed = unlinkedStatementsFromPayload(payload);
  if (!listed || listed.statements.length === 0) return null;
  const value = (text: string | null) => text ?? STATEMENT_NOT_YET_READ;
  return {
    heading: UNLINKED_HEADING,
    blocks: [
      { kind: 'prose', lines: [UNLINKED_LEAD] },
      {
        kind: 'bullets',
        items: listed.statements.map((statement) =>
          [
            `${UNLINKED_FIELD_LABELS.donor}: ${value(statement.donorName)}`,
            `${UNLINKED_FIELD_LABELS.recipient}: ${value(statement.recipientName)}`,
            `${UNLINKED_FIELD_LABELS.date}: ${value(formatNoticeDay(statement.giftDate))}`,
            `${UNLINKED_FIELD_LABELS.amount}: ${value(formatMoney(statement.giftAmount))}`,
            ...(statement.state === 'read' ? [] : [STATEMENT_NOT_READ]),
          ].join(' · '),
        ),
      },
      {
        kind: 'links',
        items: listed.statements.map((statement) => ({
          label: statementPdfAccessibleName(statement.donorName, statement.giftDate),
          href: statement.pdfUrl,
        })),
      },
    ],
  };
}

export function committeePageSnapshot(
  money: CommitteeMoneySnapshotSource,
  fallbackRegistrationNumber: string,
  view: {
    tab?: string;
    groupByYear?: boolean;
    category?: string;
    sort?: string;
    confirmedFor?: CommitteeConfirmation['confirmedFor'];
    /** The notices answer the page function read beside the money, when it succeeded. */
    notices?: unknown;
    /** Minnesota's today, for the window chips. */
    today?: string;
    /** The unlinked-statements answer the page function read, when it succeeded. */
    unlinkedStatements?: unknown;
  } = {},
): PageSnapshot {
  const identity = committeeIdentity(money, fallbackRegistrationNumber);
  const split = money.split ?? {};
  const moneyIn = money.money_in ?? {};
  const moneyOut = money.money_out ?? {};
  const year = money.year ?? new Date().getFullYear();
  const selected = view.groupByYear ? 'all' : year;
  const donorParams = committeeMoneyPreferenceParams(committeeMoneyPreferences(view));
  const committeeViewPath = (nextYear: number | 'all', tab?: string) => {
    const query = new URLSearchParams({ year: String(nextYear) });
    if (tab) query.set('tab', tab);
    if (donorParams.category) query.set('category', donorParams.category);
    if (donorParams.sort) query.set('sort', donorParams.sort);
    return `/money/committees/${encodeURIComponent(identity.slug)}?${query}`;
  };
  const allYears = view.tab === 'filings' || view.tab === 'by';
  const closed = identity.state === 'closed-empty';
  // Undefined means the separate current read failed; null is a complete answer
  // that nobody is confirmed. Financial records never answer this question.
  const confirmedMember = view.confirmedFor ?? null;

  const moneyInBlocks: SnapshotBlock[] = [];
  const moneyOutBlocks: SnapshotBlock[] = [];
  const noticesSection =
    !allYears && !identity.isPartyUnit && view.notices !== undefined
      ? committeeNoticesSection(view.notices, view.today ?? minnesotaToday())
      : null;
  const unlinkedSection =
    !allYears && view.unlinkedStatements !== undefined
      ? unlinkedStatementsSection(view.unlinkedStatements)
      : null;

  if (identity.state !== 'figures') {
    // A missing year says which of the 2 reasons it is, and never prints a 0.
    moneyInBlocks.push({
      kind: 'prose',
      lines: [
        `${MONEY_IN_REPORTED_LABEL}: ${closed ? CLOSED_EMPTY_VALUE : EMPTY_YEAR_VALUE}`,
        ...(closed ? [CLOSED_MONEY_IN_WHY] : []),
      ],
    });
  } else {
    const reported = formatMoney(split.reported_total ?? null);
    const named = moneyFigure(committeeBlockState(moneyIn.state), split.named_total ?? null);
    const unnamed = formatMoney(split.unnamed_total ?? null);
    const inKind =
      Number(split.named_in_kind_total ?? 0) > 0
        ? formatMoney(split.named_in_kind_total ?? null)
        : null;
    // A reported zero is a verified zero: the total draws as $0.00 and its own
    // sentence carries the story, with no named/unnamed division of nothing.
    const reportedZero =
      split.state === 'shown' &&
      Number(split.reported_total) === 0 &&
      (split.named_total ?? null) === null;
    // The same rule the live card reads, so the served text and the card can never draw
    // the non-itemized figure and its explaining sentences apart from each other.
    const hasUnnamed = unnamedFigureDraws({
      state: split.state ?? 'no_reported_total',
      reportedTotal: split.reported_total ?? null,
      namedTotal: split.named_total ?? null,
      unnamedTotal: split.unnamed_total ?? null,
    });
    // The filing's coverage date is stated once, in the period section above the
    // cards; a figure carries its own only where its date differs from that one.
    const stampThrough = split.reported_through ?? moneyOut.reported_through ?? null;
    const inLines = [
      // Rule 12's 2 numbers, drawn exactly as the live card draws them (the card and
      // this text are the same page, #1812). The filing's total draws only when it
      // exists — never a "Not reported" stand-in in its slot, because the withheld
      // sentence below already says so — while the named figure ALWAYS draws: a real
      // amount, or the words "Not reported". A filed 0 reads "$0".
      ...(reported
        ? [
            `${MONEY_IN_REPORTED_LABEL}: ${reported}`,
            reportedThroughNote(split.reported_through, stampThrough) ?? '',
          ]
        : []),
      ...(reportedZero
        ? [ZERO_REPORTED_NOTE]
        : [
            `${MONEY_IN_NAMED_LABEL}: ${named.text}`,
            // The card's own sentence, drawn only where the live page has no chart to
            // carry it: with both contribution figures present, the dek's sentences below
            // define both labels and this would say the naming rule twice.
            ...(hasUnnamed ? [] : [itemizedContributionsNote(identity.isBallot)]),
          ]),
      ...(inKind ? [inKindDonationsNote(inKind)] : []),
      ...(hasUnnamed
        ? [
            `${MONEY_IN_UNNAMED_LABEL}: ${unnamed}`,
            // The chart's dek, which this text does not otherwise carry: the donut is not
            // served, so its opening sentence describes nothing here, while the 2
            // sentences defining the labels are what rule 12 requires beside 2 figures.
            dekText(namedMoneyDefinition(identity.isBallot)),
            statedSplitNote(split.stated_split_state) ?? '',
          ]
        : []),
      splitExplanation((split.state ?? 'no_reported_total') as SplitState) ?? '',
    ].filter(Boolean);
    moneyInBlocks.push({ kind: 'prose', lines: inLines });
    // The same rows the live card draws: every served kind but `Miscellaneous`, and no
    // heading when none is left (approved 11 Sep 2026).
    const receipts = shownReceiptRows(moneyIn.other_receipts, (receipt) => receipt.receipt_type);
    if (receipts.length) {
      moneyInBlocks.push({ kind: 'prose', lines: [NOT_A_DONATION_HEADING] });
      moneyInBlocks.push({
        kind: 'bullets',
        items: receipts.map((receipt) =>
          [
            receipt.receipt_type,
            formatMoney(receipt.total) ?? '',
            paymentCountLabel(receipt.payments) ?? '',
          ]
            .filter(Boolean)
            .join(' · '),
        ),
      });
    }
  }

  const out = moneyOutSummary({
    reportedTotal: moneyOut.reported_total ?? null,
  });
  moneyOutBlocks.push({
    kind: 'prose',
    lines: [
      ...(out.label && out.amount !== null ? [`${out.label}: ${out.amount}`] : []),
      ...(out.isOfficial
        ? [
            reportedThroughNote(
              moneyOut.reported_through,
              split.reported_through ?? moneyOut.reported_through ?? null,
            ) ?? '',
          ]
        : []),
      ...out.notes,
    ].filter(Boolean),
  });

  return {
    backLink: { label: BACK_TO_MONEY_SECTION, href: '/money' },
    eyebrow: (identity.eyebrow ?? 'Committee').toUpperCase(),
    heading: identity.name,
    subheading: identity.subheading,
    chips: identity.chips,
    bodyHeading: '',
    body: [
      ...(view.groupByYear && !allYears ? [`All years · Filing year ${year} shown first`] : []),
      view.confirmedFor === undefined
        ? CONFIRMATION_UNAVAILABLE_LINE
        : whoseCommitteeText(identity.registerKind, money.entity_sub_type, confirmedMember),
    ].filter(Boolean),
    bodyIsList: false,
    facts: [],
    sections: allYears
      ? [
          {
            heading: view.tab === 'filings' ? FILINGS_HEADLINE : COMMITTEE_TAB_LABELS.by,
            body: [view.tab === 'filings' ? 'All years in our copy' : OUTSIDE_BY_ALL_YEARS],
            bodyIsList: false,
            // These rows are loaded by the app. The first response has no report-list
            // or independent-spending payload and must not invent its result state.
            blocks: [
              {
                kind: 'links',
                items: [
                  {
                    label: BOARD_RECORD_LINK_LABEL,
                    href: boardRecordUrl(identity.registerKind, identity.registrationNumber, year),
                  },
                ],
              },
            ],
          },
        ]
      : [
          {
            heading: identity.periodLine ?? 'Filing period',
            blocks: [
              {
                kind: 'prose',
                lines: [
                  identity.periodDetail,
                  ...(identity.formerRegisterNote ? [identity.formerRegisterNote] : []),
                  ...paymentCopyLines(identity.paymentCopiedAt, identity.filingsCopiedOn),
                ],
              },
            ],
          },
          { heading: 'Money in', blocks: moneyInBlocks },
          { heading: 'Money out', blocks: moneyOutBlocks },
          ...(noticesSection ? [noticesSection] : []),
          ...(unlinkedSection ? [unlinkedSection] : []),
          {
            heading: RECORD_COVERS_HEADING,
            body: recordCoverageLines(identity.isBallot, identity.isPartyUnit),
            bodyIsList: true,
          },
        ],
    links: [
      // First, and only when a person confirmed it: this is the crossing from a
      // committee record to the member it belongs to, and it has to be a real anchor
      // in the first response or nothing outside the running app can follow it.
      ...(confirmedMember
        ? [
            {
              label: confirmedMemberLinkLabel(confirmedMember.fullName),
              href: confirmedMemberMoneyPath(confirmedMember.slug, selected),
            },
          ]
        : []),
      {
        label: COMMITTEE_MONEY_SECTION_LABEL,
        href: committeeViewPath(selected),
      },
      ...(allYears ? [] : ['all' as const, ...campaignMoneyHistoryYears()]).map((option) => ({
        label: option === 'all' ? 'All years' : `Year ${option}`,
        href: committeeViewPath(option, view.tab === 'spent' ? 'gave' : view.tab),
      })),
      {
        label: COMMITTEE_TAB_LABELS.filings,
        href: committeeViewPath(selected, 'filings'),
      },
      ...(view.tab === 'by'
        ? [{ label: COMMITTEE_TAB_LABELS.by, href: committeeViewPath(selected, 'by') }]
        : []),
      ...(allYears
        ? []
        : [
            {
              label: COMMITTEE_PAYMENTS_LINK_LABEL,
              href: `/money/committees/${encodeURIComponent(identity.slug)}/payments?tab=gave&year=${selected}`,
            },
          ]),
      // This first response does not render the outside-spending source card, so
      // keep its one source link even when the running page can reuse that card's.
      ...(!allYears && moneyIn.source_url
        ? [{ label: NAMED_DONATIONS_LINK_LABEL, href: downloadsPageUrl(moneyIn.source_url) }]
        : []),
      { label: COMMITTEE_LIST_TITLE, href: '/money/committees' },
    ],
  };
}

/**
 * One committee's full payments list. Amounts appear here, largest first:
 * ranking payments inside one committee is a fact about that committee, not a
 * comparison between filers on different filing calendars (design doc §7).
 *
 * Every row is built by the same 2 shapers the screen calls, so a served line is
 * a drawn line rather than a second wording of it.
 */
export function committeePaymentsPageSnapshot(
  money: CommitteeMoneySnapshotSource,
  fallbackRegistrationNumber: string,
  payments: {
    state?: string | null;
    rows: readonly PaymentRow[];
    totalPayments: number | null;
    hasMore?: boolean;
    fetchedAt?: string | null;
  },
  // Which direction the ADDRESS asks for. Every sentence below is picked by it,
  // so a reader who asked where the money went is never answered with the money
  // that came in (#2038). The rows are shaped by the caller, which reads the
  // matching direction from the data service.
  //
  // Required rather than defaulted: a default would let a caller that forgets it
  // serve donations under a payments-out heading silently, which is the whole
  // defect this parameter exists to stop.
  tab: PaymentsTab,
  reportUnavailable = false,
  groupByYear = false,
): PageSnapshot {
  const identity = committeeIdentity(money, fallbackRegistrationNumber);
  const year = money.year ?? new Date().getFullYear();
  const selected = groupByYear ? 'all' : year;
  const served = payments.state === 'reported';
  const showing =
    served && payments.rows.length > 0
      ? showingLine(payments.rows.length, payments.totalPayments, year, payments.hasMore)
      : null;
  const period = reportPeriodLine(
    money.split?.reported_through ?? money.money_out?.reported_through,
    money.money_in?.reported_period_start,
  );
  const copyLines = [
    paymentFileCopyLine(tab === 'gave' ? 'contributions' : 'expenditures', payments.fetchedAt),
    ...(identity.filingsCopiedOn
      ? [
          `Report totals copied ${identity.filingsCopiedOn}. This is a copy date, not a reporting period.`,
        ]
      : []),
  ];
  return {
    backLink: {
      label: `Back to ${identity.name}`,
      href: `/money/committees/${encodeURIComponent(identity.slug)}?tab=${tab}&year=${selected}`,
    },
    eyebrow: (identity.eyebrow ?? 'Committee').toUpperCase(),
    heading: paymentsTitle(tab, identity.name),
    // The heading now carries the name, so the badge under it holds the filed
    // number alone rather than printing the same name twice in a row.
    subheading: `REG ${identity.registrationNumber}`,
    chips: [`REG ${identity.registrationNumber}`],
    bodyHeading: '',
    body: [
      ...(groupByYear ? [`All years · Filing year ${year} shown first`] : []),
      ...(showing ? [showing] : []),
      ...(served && payments.rows.length > 0
        ? []
        : paymentsUnavailable(payments.state)
          ? [PAYMENTS_LOAD_ERROR]
          : [emptyListTitle(tab, year), emptyListWhy(year)]),
      reportUnavailable ||
      (!money.entity_sub_type &&
        identity.registerKind !== 'candidate_committee' &&
        identity.registerKind !== 'party_unit')
        ? LIST_LINK_NOTE
        : listLinkNote(tab, identity.isBallot),
    ],
    bodyIsList: false,
    facts: [],
    sections: [
      {
        heading: reportUnavailable ? REPORT_LOAD_ERROR : (period ?? uncoveredPeriodLine(year)),
        blocks: [
          {
            kind: 'prose',
            lines: [
              ...(reportUnavailable
                ? served && payments.rows.length
                  ? [REPORT_ROWS_REMAIN]
                  : []
                : period
                  ? [
                      reportPeriodDetail(money.money_in?.reported_period_start),
                      ...(identity.isPartyUnit
                        ? [
                            'Party units file on their own calendar, so these dates are the party-unit series’, not a candidate committee’s.',
                          ]
                        : []),
                    ]
                  : [uncoveredPeriodDetail(year, null)]),
              ...copyLines,
            ],
          },
        ],
      },
      ...(served && payments.rows.length
        ? [
            {
              heading: paymentsEyebrow(tab),
              items: payments.rows.map((row) => ({
                label: [
                  row.name,
                  row.inKind ? IN_KIND_CHIP : '',
                  row.meta,
                  row.date ?? 'Date not given in the filing',
                  row.amount ?? 'Amount not given',
                ]
                  .filter(Boolean)
                  .join(' · '),
                // The same 2 destinations the interactive screen offers, in the
                // same order, so the first response a search engine reads carries
                // the links a reader gets rather than a subset (#1812, #1331).
                href: paymentRowHref(row),
              })),
            },
          ]
        : []),
    ],
    links: [
      {
        label: identity.name,
        href: `/money/committees/${encodeURIComponent(identity.slug)}?tab=${tab}&year=${selected}`,
      },
      ...['all' as const, ...campaignMoneyHistoryYears()].map((option) => ({
        label: option === 'all' ? 'All years' : `Year ${option}`,
        href: `/money/committees/${encodeURIComponent(identity.slug)}/payments?tab=${tab}&year=${option}`,
      })),
      { label: COMMITTEE_LIST_TITLE, href: '/money/committees' },
    ],
  };
}

// --- Rendering ---

/**
 * One ordered piece of a section. A table is marked up as a real table so a
 * screen reader announces each figure with its column, which is how the loaded
 * page draws it too.
 */
function renderSnapshotBlock(block: SnapshotBlock, article = false): string {
  if (block.kind === 'runs') {
    const text = block.runs
      .map((run, index) =>
        run.kind === 'internalLink' || run.kind === 'externalLink'
          ? `<a href="${escapeHtml(run.href)}">${escapeHtml(run.text)}</a>`
          : block.role === 'conclusion' && run.kind === 'bold'
            ? `<strong${index === 0 ? ' class="ps-conclusion-answer"' : ''}>${escapeHtml(run.text)}</strong>`
            : escapeHtml(run.text),
      )
      .join('');
    const paragraph = `<p class="ps-prose">${text}</p>`;
    return block.role === 'conclusion'
      ? `<div class="ps-conclusion"><svg width="31" height="30" viewBox="0 0 84 82" role="img" aria-label="Alethical"><path d="M0 82 L38 0 L38 82 Z M84 82 L46 0 L46 82 Z" fill="#0f7a45" /></svg>${paragraph}</div>`
      : paragraph;
  }
  if (block.kind === 'prose') {
    return block.lines.map((line) => `<p class="ps-prose">${escapeHtml(line)}</p>`).join('');
  }
  if (block.kind === 'bullets') {
    return `<ul class="ps-list">${block.items.map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ul>`;
  }
  if (block.kind === 'links') {
    const links = block.items
      .map(
        (item) =>
          `<li>${item.href ? `<a href="${escapeHtml(item.href)}">${escapeHtml(item.label)}</a>` : escapeHtml(item.label)}${item.detail ? `<span class="ps-record-detail">${escapeHtml(item.detail)}</span>` : ''}</li>`,
      )
      .join('');
    return `<ul class="ps-list">${links}</ul>`;
  }
  const spacer = article ? '<td class="ps-table-spacer" aria-hidden="true"></td>' : '';
  const head = `<tr>${block.columns.map((column) => `<th${article || block.rowHeaders ? ' scope="col"' : ''}>${escapeHtml(column)}</th>`).join('')}${spacer}</tr>`;
  const body = block.rows
    .map(
      (row) =>
        `<tr>${row
          .map((cell, index) => {
            const tag = (block.rowHeaders || article) && index === 0 ? 'th' : 'td';
            const span =
              typeof cell !== 'string' && 'colSpan' in cell ? ` colspan="${cell.colSpan}"` : '';
            const scope = tag === 'th' ? ' scope="row"' : '';
            const text = escapeHtml(typeof cell === 'string' ? cell : cell.text);
            const content =
              typeof cell !== 'string' && 'href' in cell
                ? `<a href="${escapeHtml(cell.href)}">${text}</a>`
                : text;
            return `<${tag}${scope}${span}>${content}</${tag}>`;
          })
          .join('')}${spacer}</tr>`,
    )
    .join('');
  const table = `<table class="ps-table">${block.caption ? `<caption>${escapeHtml(block.caption)}</caption>` : ''}<thead>${head}</thead><tbody>${body}</tbody></table>`;
  return article
    ? `<div class="ps-article-table-scroll" tabindex="0" role="region" aria-label="Article table">${table}</div>`
    : table;
}

/**
 * The site's top bar, as the app draws it, so the first paint carries the same
 * chrome the app replaces it with rather than a bare document.
 *
 * The labels and the Read link come from the same registry the app's `TopNav`
 * reads (`navigation/ia.ts`). The 2 dropdown menus cannot open before the app
 * runs, so each links to the first page under it. "Sign in" is a control that
 * only the app can operate, so here it is a label in the button's place: it holds
 * the layout the app fills in, and never pretends to be a link.
 */
function renderSnapshotNav(candidate = false): string {
  const links = NAV_BAR.map((entry) => {
    if (entry.kind === 'link') {
      return `<a href="${escapeHtml(entry.item.path)}">${escapeHtml(entry.item.label)}</a>`;
    }
    const first = itemsByMenu(entry.key).find((item) => item.availability === 'mvp');
    return first
      ? `<a href="${escapeHtml(first.path)}">${escapeHtml(entry.label)}${NAV_CHEVRON}</a>`
      : `<span>${escapeHtml(entry.label)}${NAV_CHEVRON}</span>`;
  });
  return (
    `<header class="ps-nav${candidate ? ' ps-nav-candidate' : ''}"><div class="ps-inner ps-nav-row">` +
    '<a class="ps-logo" href="/" aria-label="Alethical home">' +
    `<svg class="ps-mark" viewBox="0 0 84 82" fill="none" aria-hidden="true"><path d="${LOGO_MARK_PATH}" fill="currentColor"></path></svg>` +
    '<span class="ps-wordmark">ALETHICAL</span></a>' +
    `<div class="ps-nav-right"><nav class="ps-nav-links" aria-label="Site">${links.join('')}</nav><span class="ps-signin">Sign in</span>` +
    `<span class="ps-menu" aria-hidden="true">${NAV_MENU_ICON}</span></div>` +
    '</div></header>'
  );
}

/** The bar's dropdown caret and the tablet and phone menu button, drawn as the app's icons. */
const NAV_CHEVRON =
  '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"></path></svg>';
const NAV_MENU_ICON =
  '<svg viewBox="0 0 24 24" fill="none" stroke="#11150f" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 5h16"></path><path d="M4 12h16"></path><path d="M4 19h16"></path></svg>';

/** Services has its own public presentation header, including before hydration. */
function renderServicesNav(): string {
  return (
    '<header class="ps-services-nav"><div class="ps-inner ps-services-row">' +
    '<a href="/" aria-label="Alethical home"><img src="/services-wordmark.png" width="183" height="32" alt="" /></a>' +
    '<nav aria-label="Services sections"><a href="#services-offering">Services</a><a href="#partners">Partners</a><a href="#early-work">Early work</a></nav>' +
    `<a class="ps-services-contact" href="${escapeHtml(SERVICES_CONTACT_HREF)}">Contact Us</a></div></header>`
  );
}

function renderServicesFooter(): string {
  return (
    '<footer class="ps-services-footer"><div class="ps-inner">' +
    '<p>We hold these truths to be self-evident.<br /><span>Alethical makes them accessible.</span></p>' +
    `<nav aria-label="Alethical social accounts">${SOCIAL_ACCOUNTS.filter((account) => account.url)
      .map(
        (account) =>
          `<a href="${escapeHtml(account.url!)}" target="_blank" rel="noopener noreferrer">${escapeHtml(account.label)}</a>`,
      )
      .join('')}</nav>` +
    '<nav aria-label="Website information"><a href="/about/contact">Contact Us</a><a href="/privacy">Privacy Policy</a><a href="/terms">Terms of Use</a></nav>' +
    '<hr /><p>© ALETHICAL · BUILT IN MINNESOTA</p><p>TRUTH, UNCONCEALED</p></div></footer>'
  );
}

/** The twin-peak mark, the same path the app's `Logo` draws (`theme/primitives.tsx`). */
export const LOGO_MARK_PATH = 'M0 82 L38 0 L38 82 Z M84 82 L46 0 L46 82 Z';

/** A left-pointing chevron, the same path as the app's `BackChevron`. */
const BACK_CHEVRON =
  '<svg class="ps-back-chevron" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M15 5 L8 12 L15 19" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"></path></svg>';

/** The shared destination arrow after a Home card title, as `HomeTitleArrow` draws it. */
const HOME_TITLE_ARROW = `<svg class="ph-arrow" viewBox="${LINK_ARROW_VIEW_BOX}" fill="none" aria-hidden="true"><path d="${LINK_ARROW_PATH}" stroke="#0f7a45" stroke-width="${LINK_ARROW_STROKE_WIDTH}" stroke-linecap="round" stroke-linejoin="round"></path></svg>`;

/** The upload mark in the mail card's tile, the same paths as `UploadIconPaths`. */
const HOME_UPLOAD_ICON =
  '<svg viewBox="0 0 24 24" fill="none" stroke="#0f7a45" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 15.5V4.5 M7.5 9 12 4.5 16.5 9"></path><path d="M4.5 14v4a1.5 1.5 0 0 0 1.5 1.5h12a1.5 1.5 0 0 0 1.5-1.5v-4"></path></svg>';

/**
 * Signed-out Home in the app's own layout (`components/home/SignedOutHomepage.tsx`,
 * `HomeTasks.tsx` and `HomeFeatureCards.tsx`): the hero, the 3 tasks in 1 panel,
 * the mail card, Research & reports and Campaign services. Every size is the
 * app's, so nothing moves when the app replaces this (styled in
 * `public/index.html`, `.page-snapshot-home`). The debate card is written once;
 * CSS places its photo and details for each band. The top bar comes first so 1
 * `<main>` holds the rest; the hero slides up under it, so its background still
 * starts at the top of the page.
 */
function renderHomeSnapshot(snapshot: PageSnapshot): string {
  const sections = snapshot.sections ?? [];
  const tasks = sections.slice(0, HOME_TASKS.length);
  const [mail, research, services] = sections.slice(HOME_TASKS.length);
  const tasksHtml = tasks
    .map((task) => {
      const action = task.items?.[0];
      return (
        `<a class="ph-task" href="${escapeHtml(action?.href ?? '')}">` +
        `<h2>${escapeHtml(task.heading ?? '')}</h2>` +
        (task.body?.[0] ? `<span class="ph-task-body">${escapeHtml(task.body[0])}</span>` : '') +
        `<span class="ph-task-action"><span class="ph-green-button"><span>${escapeHtml(action?.label ?? '')}</span><span aria-hidden="true">→</span></span></span>` +
        '</a>'
      );
    })
    .join('');
  const mailWords = (mail?.heading ?? '').split(' ');
  const mailLast = mailWords.pop() ?? '';
  const mailHtml = mail?.items?.[0]?.href
    ? `<a class="ph-mail" href="${escapeHtml(mail.items[0].href)}"><span class="ph-mail-icon">${HOME_UPLOAD_ICON}</span>` +
      `<span class="ph-mail-words"><h2 class="ph-mail-title">${escapeHtml(mailWords.join(' '))} <span class="ph-nowrap">${escapeHtml(mailLast)}${HOME_TITLE_ARROW}</span></h2>` +
      `<span class="ph-mail-body">${escapeHtml(mail.body?.[0] ?? '')}</span></span></a>`
    : '';
  const event = eventIndexBySlug('forward-debate-2026');
  const play =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4.5v15l12.5-7.5z" fill="#0f7a45"></path></svg>';
  const date = event ? escapeHtml(event.dateLabel.replace(/^\w+, /, '')) : '';
  const debate = !event
    ? ''
    : `<a class="ph-debate" href="/blog/events/${escapeHtml(event.slug)}"><span class="ph-debate-words">` +
      `<span class="ph-debate-title"><h3>${escapeHtml(event.title)}</h3><span class="ph-host">Hosted by Alethical</span></span>` +
      `<span class="ph-debate-details"><span class="ph-date">${escapeHtml(event.district)}<span class="ph-wide"> ·</span></span><span class="ph-wide"> </span><br class="ph-narrow" /><span class="ph-date ph-narrow">Hosted by Alethical ·</span><span class="ph-narrow"> </span><span class="ph-date">${date}</span></span>` +
      `<span class="ph-debate-action"><span class="ph-outline">${play}Watch the debate</span></span></span>` +
      `<span class="ph-photo"><span class="ph-crop"><picture><source media="(max-width: 1099.98px)" srcset="${escapeHtml(event.homePhotos.narrow)}" /><img src="${escapeHtml(event.homePhotos.desktop)}" alt="" /></picture></span></span></a>`;
  const [researchLink, ...readingLinks] = research?.items ?? [];
  const readings = HOME_FEATURED_READING.filter((item) =>
    readingLinks.some((link) => link.href === item.href),
  )
    .map(
      (item) =>
        `<a class="ph-reading" href="${escapeHtml(item.href)}"><span class="ph-kind">${escapeHtml(item.kind)}</span>` +
        `<h3>${escapeHtml(item.title)}</h3>` +
        `<span class="ph-meta">${escapeHtml(item.meta[0])} <span class="ph-nowrap">${escapeHtml(item.meta[1])}</span></span></a>`,
    )
    .join('');
  const researchHtml = researchLink?.href
    ? `<section class="ph-research"><h2 class="ph-research-heading"><a href="${escapeHtml(researchLink.href)}">${escapeHtml(research?.heading ?? '')}${HOME_TITLE_ARROW}</a></h2>` +
      `<div class="ph-research-grid">${debate}<div class="ph-readings">${readings}</div></div></section>`
    : '';
  const serviceAction = services?.items?.[0];
  const servicesHtml =
    services && serviceAction?.href
      ? `<section class="ph-services"><div class="ph-services-box"><div class="ph-services-words"><h2>${escapeHtml(services.heading ?? '')}</h2><p>${escapeHtml(services.body?.[0] ?? '')}</p></div>` +
        `<a class="ph-outline" href="${escapeHtml(serviceAction.href)}"><span>${escapeHtml(serviceAction.label)}</span><span aria-hidden="true">→</span></a></div></section>`
      : '';
  return [
    '<div class="page-snapshot page-snapshot-home">',
    renderSnapshotNav(),
    '<main><div class="ph-hero"><div class="ph-dots"></div>',
    '<div class="ph-inner ph-hero-inner"><div class="ph-copy">',
    `<p class="ph-eyebrow">${escapeHtml(snapshot.subheading)}</p>`,
    '<h1 class="ph-heading">Grounded answers\n<span class="ph-green">on Minnesota politics</span></h1>',
    `<p class="ph-intro">${escapeHtml(snapshot.body[0] ?? '')}</p>`,
    '<div class="ph-social"></div>',
    '</div></div></div>',
    `<div class="ph-inner ph-body"><div class="ph-tasks">${tasksHtml}</div>${mailHtml}${researchHtml}${servicesHtml}</div>`,
    '</main></div>',
  ].join('');
}

function renderRecordSourceLink(link?: SnapshotLink): string {
  return link
    ? `<a class="ps-record-detail" href="${escapeHtml(link.href)}" target="_blank" rel="noopener noreferrer">${escapeHtml(link.label)}</a>`
    : '';
}

/**
 * The snapshot as HTML. Every value is escaped: 10,471 AI-written summaries are
 * 10,471 chances for one stray character to break the markup.
 *
 * The class names are styled by the static block in
 * `apps/frontend/public/index.html`, so a page carries no per-address CSS. The
 * shape is the app's own: the top bar, then the page header (back link, eyebrow,
 * heading, chips), then each block of facts in its own card, in the same
 * typeface and colours, so what paints first and what the app replaces it with
 * read as one page rather than an old design and a new one.
 */
export function renderPageSnapshot(snapshot: PageSnapshot): string {
  if (snapshot.layout === 'home') return renderHomeSnapshot(snapshot);
  const titleParts = snapshot.article
    ? snapshot.heading.split(/(\b\d{4}–\d{4}\b)/u)
    : [snapshot.heading];
  const isYearRange = (part: string) => /^\d{4}–\d{4}$/u.test(part);
  const title = titleParts
    .map((part) =>
      snapshot.article && isYearRange(part)
        ? `<span class="ps-title-year">${escapeHtml(part)}</span>`
        : escapeHtml(part),
    )
    .join('');
  // The script-free response cannot measure overflow. A year-bearing title remains
  // reachable by keyboard; the loaded article only adds this stop when it overflows.
  const titleAttributes = snapshot.article
    ? ` class="ps-article-title"${titleParts.some(isYearRange) ? ' tabindex="0"' : ''}`
    : '';

  const body = snapshot.body.length
    ? snapshot.bodyIsList
      ? `<ul class="ps-list">${snapshot.body.map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ul>`
      : snapshot.body.map((item) => `<p class="ps-prose">${escapeHtml(item)}</p>`).join('')
    : '';
  const bodyCard = body
    ? `<section class="ps-card">${snapshot.bodyHeading ? `<h2>${escapeHtml(snapshot.bodyHeading)}</h2>` : ''}${body}</section>`
    : '';

  const facts = snapshot.facts.length
    ? `<section class="ps-card"><dl class="ps-facts">${snapshot.facts
        .map(
          (item) =>
            `<dt>${escapeHtml(item.label)}</dt><dd>${item.lines.map((line) => escapeHtml(line)).join('<br />')}</dd>`,
        )
        .join('')}</dl></section>`
    : '';

  const sections = (snapshot.sections ?? [])
    .map((section) => {
      const orderedBlocks = (section.blocks ?? [])
        .map((block) => renderSnapshotBlock(block, snapshot.article))
        .join('');
      const sectionBody = section.body?.length
        ? section.bodyIsList
          ? `<ul class="ps-list">${section.body
              .map((item) => `<li>${escapeHtml(item)}</li>`)
              .join('')}</ul>`
          : section.body.map((item) => `<p class="ps-prose">${escapeHtml(item)}</p>`).join('')
        : '';
      const items = section.items?.length
        ? `<ul class="ps-list">${section.items
            .map((item) =>
              item.href
                ? item.detail
                  ? `<li><a href="${escapeHtml(item.href)}"><span class="ps-record-label">${escapeHtml(item.label)}</span><span class="ps-record-detail">${escapeHtml(item.detail)}</span></a>${renderRecordSourceLink(item.sourceLink)}</li>`
                  : `<li><a href="${escapeHtml(item.href)}">${escapeHtml(item.label)}</a>${renderRecordSourceLink(item.sourceLink)}</li>`
                : `<li>${escapeHtml(item.label)}${item.detail ? `<span class="ps-record-detail">${escapeHtml(item.detail)}</span>` : ''}${renderRecordSourceLink(item.sourceLink)}</li>`,
            )
            .join('')}</ul>`
        : '';
      const sourceGroups = section.sourceGroups
        ? `<details><summary>View source links</summary>${section.sourceGroups
            .map(
              (group) =>
                `<h3>${escapeHtml(group.title)}</h3>${group.paragraphs
                  .map(
                    (parts) =>
                      `<p class="ps-prose">${parts
                        .map((part) =>
                          part.href
                            ? `<a href="${escapeHtml(part.href)}" target="_blank" rel="noopener noreferrer">${escapeHtml(part.text)}</a>`
                            : escapeHtml(part.text),
                        )
                        .join('')}</p>`,
                  )
                  .join('')}`,
            )
            .join('')}</details>`
        : '';
      const content = `${orderedBlocks}${sectionBody}${items}${sourceGroups}`;
      return content
        ? `${section.separated ? '<hr />' : ''}<section${section.id ? ` id="${escapeHtml(section.id)}"` : ''} class="ps-card${section.researchFeature ? ' ps-card-feature' : ''}">${section.heading ? `<h2>${escapeHtml(section.heading)}</h2>` : ''}${content}</section>`
        : '';
    })
    .join('');

  const records = snapshot.records?.length
    ? `<ol class="ps-records">${snapshot.records
        .map(
          (record) =>
            `<li><a href="${escapeHtml(record.href)}"><span class="ps-record-label">${escapeHtml(record.label)}</span>${record.detail ? `<span class="ps-record-detail">${escapeHtml(record.detail)}</span>` : ''}</a>${renderRecordSourceLink(record.sourceLink)}</li>`,
        )
        .join('')}</ol>`
    : '';

  const links = snapshot.links.length
    ? `<nav class="ps-links">${snapshot.links
        .map((link) => `<a href="${escapeHtml(link.href)}">${escapeHtml(link.label)}</a>`)
        .join('')}</nav>`
    : '';

  const chips = snapshot.chips?.length
    ? `<div class="ps-chips">${snapshot.chips
        .map(
          (chip, index) =>
            `<span class="${index === 0 ? 'ps-chip' : 'ps-chip-text'}">${escapeHtml(chip)}</span>`,
        )
        .join('')}</div>`
    : '';

  return [
    `<div class="page-snapshot${snapshot.appearance === 'dark' ? ' page-snapshot-dark' : ''}${snapshot.article ? ' page-snapshot-article' : ''}">`,
    snapshot.navigation === 'services'
      ? renderServicesNav()
      : renderSnapshotNav(snapshot.navigation === 'candidate'),
    '<main class="ps-inner">',
    snapshot.backLink
      ? `<a class="ps-back" href="${escapeHtml(snapshot.backLink.href)}">${BACK_CHEVRON}${escapeHtml(snapshot.backLink.label)}</a>`
      : '',
    snapshot.eyebrow
      ? `<p class="ps-eyebrow${snapshot.profileLabel ? ' ps-profile-label' : ''}">${
          snapshot.profileLabel && snapshot.eyebrow.includes(' · ')
            ? `${escapeHtml(snapshot.eyebrow.split(' · ')[0])}&nbsp;· <span class="ps-profile-identifier">${escapeHtml(snapshot.eyebrow.split(' · ')[1])}</span>`
            : escapeHtml(snapshot.eyebrow)
        }</p>`
      : '',
    `<h1${titleAttributes}>${title}</h1>`,
    chips ||
      (snapshot.subheading ? `<p class="ps-sub">${escapeHtml(snapshot.subheading)}</p>` : ''),
    bodyCard,
    ...(snapshot.recordsBeforeSections ? [records, sections, facts] : [sections, facts, records]),
    links,
    '</main>',
    snapshot.navigation === 'services' ? renderServicesFooter() : '',
    snapshot.navigation === 'services' ? servicesPrintSnapshot() : '',
    '</div>',
  ]
    .filter(Boolean)
    .join('');
}

/** Event renderers escape their content and are shared with the mounted UI. */
export function renderEventPageSnapshot(markup: string, stablePath?: string): string {
  if (stablePath) {
    return `<div id="stable-event-document" data-event-path="${escapeHtml(stablePath)}"><div data-event-nav><div class="page-snapshot">${renderSnapshotNav()}</div></div><main>${markup}</main><div data-event-discussion></div></div><script id="stable-event-scroll-boot">${STABLE_EVENT_SCROLL_BOOT}</script>`;
  }
  return `<div class="page-snapshot">${renderSnapshotNav()}<main class="ps-inner">${markup}</main></div>`;
}

/**
 * The markers inside `<div id="root">` in `apps/frontend/public/index.html`.
 *
 * Ordinary snapshots go INSIDE the app's own mount point on purpose. React clears
 * that element's existing children on its first render, so the app replacing the
 * snapshot is the same single browser paint as the app appearing — there is no
 * moment where both are on screen, and no extra script to run. It also means a
 * failed or blocked program leaves the snapshot standing, which is the whole
 * point of putting real text there. A video event instead keeps its article
 * outside that replaced area, so startup cannot destroy a playing iframe.
 */
export const SNAPSHOT_MARKER_START = '<!--alethical:page-snapshot-->';
export const SNAPSHOT_MARKER_END = '<!--/alethical:page-snapshot-->';

export function injectPageSnapshot(shellHtml: string, snapshotHtml: string): string {
  const start = shellHtml.indexOf(SNAPSHOT_MARKER_START);
  const end = shellHtml.indexOf(SNAPSHOT_MARKER_END);
  if (start < 0 || end < 0 || end < start) {
    throw new Error('page shell is missing its snapshot markers');
  }
  if (snapshotHtml.startsWith('<div id="stable-event-document"')) {
    if (!shellHtml.includes('<body>') || !shellHtml.includes('<div id="root">')) {
      throw new Error('page shell is missing the stable event document slot');
    }
    return (shellHtml.slice(0, start + SNAPSHOT_MARKER_START.length) + shellHtml.slice(end))
      .replace('<body>', '<body data-stable-event-document>')
      .replace('<div id="root">', `${snapshotHtml}<div id="root">`);
  }
  return (
    shellHtml.slice(0, start + SNAPSHOT_MARKER_START.length) + snapshotHtml + shellHtml.slice(end)
  );
}
