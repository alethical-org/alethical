import { useReportSelection } from '../workspace/useReportSelection';
import { Fragment, useEffect, useMemo, useRef, useState } from 'react';
import { Tabs } from '../ui/controls';
import { useRevealFocus } from '../ui/revealFocus';
import {
  lobbyingRevealLabel,
  LOBBYING_RECORD_REVEAL_STEP,
} from '@alethical/shared/lobbyingRecordCopy';
import { readDraft, saveDraft } from '../ui/drafts';
import { useBand } from '../ui/band';
import { apiPath, useRead } from '../api/read';
import { useResearchSession } from '../auth/session';
import { publicCopyHref, citationAction } from '../sourceLinks';
import { Link, navigate, useLocation } from '../router';
import { returnTarget, withFrom } from '../returnContext';
import { useLiveSearch } from '../search/useLiveSearch';
import { useAddressState } from '../ui/addressState';
import { formatMoney, formatDay } from '../ui/money';
import { BackLink, WithArrow, SourcesAndUpdates } from '../ui/parts';
import { hrefFor } from '../routes';
import { KeepFindings, SaveSearch, type FindingChoice } from '../workspace/actions';
import { People } from '../pages/People';
import { BillSummaryUnavailable } from '../pages/BillSummaryUnavailable';
import { LobbyingMatches } from './LobbyingMatches';
import { LobbyingDirectory } from './LobbyingDirectory';
import { DatedActivity } from '../pages/lobbying/DatedActivity';
import { RecipientBreakdown } from '../pages/RecipientBreakdown';
import { sumAmounts } from '../pages/committee/data';
import { SectionFollowing } from '../following/SectionFollowing';
import { DonorLookup } from './DonorLookup';
import { RaceCandidateRows, type RaceCandidate } from './RaceCandidateRows';
import { FollowControl, FollowListAccess } from '../following/FollowControl';
import { VendorJourney } from './VendorJourney';
import { CampaignFinanceResearch, PcrResearch } from './AccountResearch';
import { RecentActivity } from './RecentActivity';
import { ResearchAreaHeader, useAreaSearch } from './ResearchAreaHeader';
import { sections } from './researchSections';
import { topicBySlug } from './researchTopics';
import './investigation.css';
import './researchTopic.css';
import './selection-bar.css';
import { electionResultsLabel, researchOverview, ResearchOverview } from './ResearchOverview';
import { ResearchFilingSource } from './ResearchFilingSource';
import { FilingMatchNote, FilingGuide } from '../pages/media/FilingGuide';
import type { FilingAbout } from '../pages/media/types';

type Citation = {
  source: string;
  approved_copy_url?: string | null;
  link_purpose?: string | null;
  source_url: string | null;
  locator: string | null;
  retrieved_at: string | null;
  original_url?: string;
  source_version?: string;
  document_id?: string;
  pdf_page?: number;
};
type RecordRow = {
  kind?: string;
  employers_as_filed?: string[];
  approved_copy_url?: string | null;
  id: string;
  title: string;
  path?: string;
  summary_available?: boolean;
  official_bill_url?: string | null;
  fields: Record<string, string | number | boolean | null>;
  citations: Citation[];
  qualifications: string[];
  author_path?: string;
  candidate_names?: string[];
  referred_bills?: string[];
  candidates?: RaceCandidate[];
  activity?: {
    description: string;
    date: string;
    sources: { url: string; page?: number; label: string; locator: string }[];
  }[];
  campaign_accounts?: { name: string; path: string }[];
  client_classification?: {
    type: string;
    industry: string | null;
    source: string;
    basis: string;
  };
  profiles?: { id: string; name: string; path: string }[];
};
type Result = {
  donor_categories?: {
    label: string;
    key: string;
    records: number;
    missing: number;
    amount: string | null;
  }[];
  recipients?: {
    key: string;
    name: string;
    registration: string | null;
    count: number;
    amount: string | null;
    missing: number;
  }[];
  giving_years?: number[];
  client_filters?: { types: string[]; industries: string[] };
  sort_options?: { id: string; label: string }[];
  state: string;
  title: string;
  tabs: { id: string; label: string }[];
  active_tab: string;
  scope: Record<string, unknown>;
  total: number | null;
  session_name?: string | null;
  /** What each source date covers, for the tabs that report one. */
  updates?: { label: string; verb: string; date: string | null }[];
  filing_about?: FilingAbout;
  source_version: string | null;
  findings: RecordRow[];
  gaps: string[];
  has_more: boolean;
};
const defaults = {
  q: '',
  tab: '',
  year: '',
  all_years: '',
  session: '',
  chamber: '',
  payer: '',
  subject: '',
  subject_kind: '',
  recipient: '',
  gifts_only: '',
  account_type: '',
  client_type: '',
  industry: '',
  doctype: 'all',
  pdf_only: '',
  sort: '',
  offset: '',
  version: '',
};
const fields: Record<string, string> = {
  puc: 'PUC',
  service_activity: 'Activity',
  amount: 'Reported amount',
  author_role: 'Role',
  bill_title: 'Bill',
  campaign_account: 'Campaign account',
  filed_date: 'Filed',
  period_end: 'Period end',
  itemized_amount: 'Itemized amount',
  total_giving: 'Total giving',
  cash: 'Cash',
  in_kind_value: 'Reported in-kind value',
  refunds: 'Refunds',
  employer_as_filed: 'Employer as filed',
  payee_as_filed: 'Payee as filed',
  payer_registration: 'Payer registration',
  purpose_as_filed: 'Filed purpose',
  in_kind: 'In kind',
  pdf: 'Filing PDF',
  file_id: 'FCC file ID',
  with_pdf: 'With a filing PDF',
  committees_with_roster: 'Committees with rosters',
};
type RowLabel = {
  singular: string;
  plural?: string;
  heading?: string;
  search?: string;
};
const overviewLabels: Record<string, RowLabel> = {
  'campaign-finance': { singular: 'account type', search: 'Account type' },
  donors: { singular: 'contributor type', search: 'Contributor type' },
  lobbying: { singular: 'reporting year', search: 'Organization name' },
  pcr: {
    singular: 'annual summary',
    plural: 'annual summaries',
    search: 'Year or summary type',
  },
  elections: { singular: 'election', search: 'Election ID or date' },
  bills: { singular: 'session', search: 'Session name' },
};
const tabLabels: Record<string, RowLabel> = {
  'committees-and-pacs': {
    singular: 'registration',
    heading: 'Registered account',
    search: 'Name or registration number',
  },
  contributions: {
    singular: 'contribution',
    heading: 'Contributor',
    search: 'Contributor or recipient',
  },
  expenditures: {
    singular: 'payment',
    heading: 'Payer and payee',
    search: 'Payer, payee or purpose',
  },
  filings: {
    singular: 'filing',
    search: 'Report, committee or registration number',
  },
  individuals: { singular: 'donor', heading: 'Donor' },
  organizations: { singular: 'organization name', heading: 'Name as filed' },
  recipients: { singular: 'recipient', search: 'Recipient name' },
  'giving-history': {
    singular: 'contribution',
    heading: 'Contributor',
    search: 'Contributor or recipient',
  },
  lobbyists: { singular: 'lobbyist' },
  'clients-and-organizations': {
    singular: 'client organization',
    heading: 'Client organization',
  },
  'reported-spending': {
    singular: 'spending report',
    heading: 'Reporting organization',
    search: 'Organization name',
  },
  registrations: { singular: 'registration', heading: 'Lobbyist' },
  payments: {
    singular: 'payment',
    heading: 'Payer and payee',
    search: 'Payer, payee or purpose',
  },
  'paying-committees': { singular: 'paying committee' },
  'participating-committees': { singular: 'participating committee' },
  'reported-contributions': {
    singular: 'committee entry',
    plural: 'committee entries',
    heading: 'Committee',
  },
  trends: {
    singular: 'annual summary',
    plural: 'annual summaries',
    search: 'Year or summary type',
  },
  'sources-and-coverage': {
    singular: 'annual summary',
    plural: 'annual summaries',
    search: 'Year or summary type',
  },
  'races-and-candidates': {
    singular: 'race',
    search: 'Race, candidate or district',
  },
  results: { singular: 'race', search: 'Race, candidate or district' },
  districts: { singular: 'district' },
  'historical-elections': {
    singular: 'election',
    search: 'Election ID or date',
  },
  bills: { singular: 'bill', search: 'Bill number or title' },
  authors: {
    singular: 'authorship',
    heading: 'Author',
    search: 'Author, bill number or title',
  },
  committees: { singular: 'committee', search: 'Committee name or code' },
  votes: {
    singular: 'vote',
    heading: 'Bill',
    search: 'Bill number, title or motion',
  },
  'all-filings': {
    singular: 'filing',
    search: 'Filename, folder, station, provider or FCC file ID',
  },
  advertisers: { singular: 'advertiser folder', heading: 'Advertiser folder' },
  'stations-and-providers': {
    singular: 'station or provider',
    plural: 'stations and providers',
  },
};
const counts = new Set([
  'registrations',
  'records',
  'contribution_count',
  'recipient_registrations',
  'rows_without_registration',
  'paying_registrations',
  'reporting_organizations',
  'registered_lobbyists',
  'reported_count',
  'pages',
  'printed_rows',
  'unreadable',
  'held_races',
  'house_bills',
  'senate_bills',
  'committees_with_roster',
  'recorded_roll_calls',
  'reported_votes',
  'bills',
  'filings',
  'with_pdf',
]);
const money = new Set([
  'amount',
  'itemized_amount',
  'reported_refunds',
  'refunded_amount',
  'general',
  'legislative',
  'administrative',
  'metropolitan',
  'puc',
  'reported_spending',
  'unpaid_amount',
]);
const notes: Record<string, string[]> = {
  'campaign-finance': [
    'Itemized records are the rows held from the Board’s files. They are not official report totals.',
    'Independent expenditures are reported by the spender and stay separate from a campaign’s own spending.',
  ],
  donors: [
    'A confirmed donor’s total includes contributions linked to that person. Other names are grouped by their exact spelling on filings.',
  ],
  lobbying: [
    'Lobbyists and the organizations they represent come from the registration list. Spending comes from separate lobbying expenditure records, with their own year.',
    'No report for a year is not zero spending.',
  ],
  elections: [
    'Candidate records come from the Secretary of State. A candidate’s campaign account is linked only when its registration names that candidate.',
  ],
  pcr: ['Individual refund claims are not a public dataset and are not held'],
};
/** Each Legislation tab explains only its own records; the service note lives on Legislators. */
function aboutNotes(topic: string, tab: string): string[] | undefined {
  if (topic === 'campaign-finance' && tab === 'filings')
    return [
      'Each report shows the latest edition on file. Reports without a filing date appear last when sorted by date.',
    ];
  if (topic !== 'bills') return notes[topic];
  if (tab === 'authors')
    return [
      'A campaign account appears only when it is confirmed for that legislator; a matching name is not enough',
    ];
  if (tab === 'votes') return ['Bills without a recorded roll call have none listed here'];
  return undefined;
}
function researchSourceGroups(items: RecordRow[]) {
  const bySource = new Map<string, Set<string>>();
  for (const { citations } of items) {
    for (const citation of citations) {
      if (!citation.source) continue;
      let dates = bySource.get(citation.source);
      if (!dates) {
        dates = new Set();
        bySource.set(citation.source, dates);
      }
      dates.add(
        citation.retrieved_at
          ? `Retrieved ${formatDay(citation.retrieved_at.slice(0, 10))}`
          : 'Retrieval date not reported',
      );
    }
  }
  return Array.from(bySource, ([source, dates]) => ({
    source,
    items: [...dates],
  }));
}
const label = (name: string) =>
  fields[name] ?? name.replaceAll('_', ' ').replace(/^./, (c) => c.toUpperCase());
function value(key: string, v: RecordRow['fields'][string]) {
  if (v === null || v === '') return 'Not given';
  if (key === 'author_role')
    return v === 'co_author'
      ? 'Co-author'
      : v === 'co_chief_author'
        ? 'Co-chief author'
        : label(String(v));
  if (key === 'account_type' || key === 'stage' || key === 'session_type') return label(String(v));
  if (key === 'summary_type')
    return v === 'candidate'
      ? 'Candidate committees'
      : v === 'party_unit'
        ? 'Party units'
        : label(String(v));
  if (key === 'pdf')
    return (
      (
        {
          saved: 'Open',
          unavailable: 'Not available',
          unchecked: 'Check pending',
        } as Record<string, string>
      )[String(v)] ?? 'Check pending'
    );
  if (money.has(key) && Number.isFinite(Number(v))) return formatMoney(String(v));
  if (counts.has(key) && /^-?\d+$/.test(String(v)))
    return BigInt(String(v)).toLocaleString('en-US');
  if (typeof v === 'boolean') return v ? 'Yes' : 'No';
  if (typeof v === 'string' && /^\d{4}-\d{2}-\d{2}($|T)/.test(v)) return formatDay(v.slice(0, 10));
  return String(v).replaceAll('_', ' ');
}

function rowName(topic: string, tab: string, row: RecordRow) {
  if (topic === 'campaign-finance' && tab === 'filings') {
    const edition = row.fields.amendment_index;
    return [
      row.fields.filing_year,
      row.title,
      edition == null ? '' : Number(edition) === 0 ? 'as filed' : `Amendment ${edition}`,
    ]
      .filter(Boolean)
      .join(' · ');
  }
  if (topic === 'campaign-finance' && tab === 'overview') return label(row.title);
  if (
    topic === 'pcr' &&
    row.fields.summary_type &&
    ['overview', 'trends', 'sources-and-coverage'].includes(tab)
  ) {
    const type =
      row.fields.summary_type === 'candidate'
        ? 'Candidate committees'
        : row.fields.summary_type === 'party_unit'
          ? 'Party units'
          : label(String(row.fields.summary_type));
    return [row.fields.filing_year, type].filter(Boolean).join(' · ');
  }
  if (
    topic === 'elections' &&
    ['overview', 'historical-elections'].includes(tab) &&
    typeof row.fields.election_date === 'string' &&
    row.fields.stage
  ) {
    const stage = String(row.fields.stage).replaceAll('_', ' ');
    return `${row.fields.election_date.slice(0, 4)} ${stage} election`;
  }
  return row.title;
}

export function ResearchTopic({ topic }: { topic: string }) {
  const location = useLocation();
  const tab = location.searchParams.get('tab');
  const external = sections[topic]?.find((section) => section.value === tab)?.path;
  useEffect(() => {
    if (!external) return;
    const params = new URLSearchParams(location.search);
    params.delete('tab');
    const dest = new URL(external, window.location.origin);
    for (const [key, value] of params) dest.searchParams.set(key, value);
    navigate(dest.pathname + dest.search, { replace: true });
  }, [external, location.search]);
  if (external) return null;
  if (topic === 'bills' && tab === 'activity') return <RecentActivity />;
  if (topic === 'campaign-finance' && tab !== 'filings') return <CampaignFinanceResearch />;
  if (topic === 'pcr') return <PcrResearch />;
  if (
    topic === 'lobbying' &&
    tab !== 'registrations' &&
    !['version', 'subject', 'records', 'mode', 'select'].some((k) => location.searchParams.has(k))
  )
    return <LobbyingDirectory />;
  return <RecordTopic topic={topic} />;
}

// Keep restart revisions when a reader opens a record and returns. Read results
// are still scoped and stored by useRead.
const researchReadRevisions = new Map<string, number>();

function RecordTopic({ topic }: { topic: string }) {
  const [lastRestart, setLastRestart] = useState<{ topic: string; revision: number }>();
  const readRevision =
    lastRestart?.topic === topic ? lastRestart.revision : (researchReadRevisions.get(topic) ?? 0);
  const [state, set] = useAddressState(defaults);
  const location = useLocation(),
    position = location.pathname + location.search;
  const { canUseWorkspace, email } = useResearchSession();
  const [draft, update, apply] = useLiveSearch(state.q, position, (q) =>
    set({ q, offset: '', version: '' }),
  );
  const areaSearch = useAreaSearch(state.q || location.searchParams.get('name') || '', state.tab);
  const [local, setLocal] = useAddressState({ mode: '', firm: '' });
  const candidates =
    topic === 'elections' && state.tab === 'races-and-candidates' && local.mode === 'candidates';
  const dated =
    topic === 'lobbying' && state.tab === 'lobbyists' && ['activity', 'firms'].includes(local.mode);
  const delegated = topic === 'vendors';
  const authorMode = topic === 'bills' && ['bills', 'authors'].includes(state.tab);
  const authors = useRead<{ authors: { id: string; name: string }[] }>(
    authorMode ? apiPath(['finance', 'research', 'bills', 'documented-authors']) : null,
    { sharePending: true },
  );
  const donorHistory =
    topic === 'donors' &&
    state.tab === 'giving-history' &&
    ['individuals', 'filed_individuals'].includes(state.subject_kind) &&
    Boolean(state.subject) &&
    state.gifts_only === 'true';
  const pageSize = donorHistory ? 10 : 25;
  const donorOverview = topic === 'donors' && (!state.tab || state.tab === 'overview');
  const donorYear =
    state.year ||
    (donorOverview && !location.searchParams.has('all_years')
      ? String(new Date().getFullYear())
      : '');
  const donorOverviewQuery = location.searchParams.get('name') ?? state.q;
  const allMediaYears = topic === 'media-buys' && !state.year && state.all_years === 'true';
  const path = apiPath(['finance', 'research', topic], {
    ...state,
    all_years: allMediaYears || undefined,
    ...(donorOverview ? { q: donorOverviewQuery, year: donorYear } : {}),
    limit: donorHistory ? pageSize : undefined,
    ...(delegated ? { tab: 'who-received-the-money', q: '', payer: '', year: '', sort: '' } : {}),
    navigation_only: delegated || undefined,
  });
  const read = useRead<Result>(candidates || dated ? null : path, {
    sharePending: true,
    keepPrevious: true,
    revision: readRevision,
  });
  const isCampaignFilings = topic === 'campaign-finance' && state.tab === 'filings';
  const wrongPeriod = Boolean(
    allMediaYears && read.dataPath === path && read.data && !read.data.scope.all_years,
  );
  const readFailed =
    wrongPeriod || read.failed || (isCampaignFilings && read.notFound && !read.pending);
  // A failed restart can retain results with the same first-page address.
  const actual = read.dataPath === path && !read.updating && !(isCampaignFilings && readFailed);
  const held = !wrongPeriod && read.data?.scope.topic === topic ? read.data : null;
  const data = actual ? held : null,
    title = held?.title ?? topicBySlug[topic]?.name ?? 'Research',
    back = returnTarget(location.search) ?? {
      name: 'Dashboard',
      to: '/home',
    };
  const active = delegated
      ? state.tab || 'overview'
      : (data?.active_tab ?? (state.tab || (!donorOverview && held?.active_tab) || 'overview')),
    tab = held?.tabs.find((t) => t.id === active)?.label;
  const rowLabel = (active === 'overview' ? overviewLabels[topic] : tabLabels[active]) ?? {
    singular: 'record',
  };
  const plural = rowLabel.plural ?? rowLabel.singular + 's';
  const vendorRanking = delegated;
  const [selection, change] = useState({
    scope: '',
    rows: new Map<string, FindingChoice>(),
  });
  const scopeKey =
    'research-selection:' + JSON.stringify([email, data?.scope, data?.source_version]);
  const selected = useMemo(
    () =>
      selection.scope === scopeKey
        ? selection.rows
        : new Map(readDraft<[string, FindingChoice][]>(scopeKey) ?? []),
    [scopeKey, selection],
  );
  const context = {
    question: [title, tab, state.q].filter(Boolean).join(' · '),
    scope: data?.scope ?? {},
    trail: [{ label: 'Dashboard', path: '/home' }],
    position,
  };
  // A sort or page change alone is not a search; Bills → Every author is a filter.
  const hasSearch =
    Object.entries(state).some(
      ([key, value]) =>
        !['tab', 'offset', 'version', 'sort'].includes(key) &&
        value !== defaults[key as keyof typeof defaults],
    ) ||
    !!local.firm ||
    (topic === 'bills' && active === 'authors');
  const next = (v: Partial<typeof defaults>) =>
    set({ ...v, offset: '', version: '' }, { replace: false });
  const recipients = (data?.recipients ?? []).map((r) => ({
    ...r,
    total: r.amount,
    href: r.registration
      ? withFrom(
          hrefFor('committee', { id: r.registration }, { year: state.year || 'all' }),
          position,
        )
      : undefined,
  }));
  const selectedRecipient = recipients.find((r) => r.key === state.recipient);
  const giftCount = recipients.reduce((sum, r) => sum + r.count, 0);
  const missingAmounts = recipients.reduce((sum, r) => sum + r.missing, 0);
  const knownAmounts = recipients.flatMap((r) => (r.total === null ? [] : [r.total]));
  const givingTotal = knownAmounts.length ? formatMoney(sumAmounts(knownAmounts)) : null;
  const contributionHeading = useRef<HTMLHeadingElement>(null);
  const goToContributions = useRef(false);
  useEffect(() => {
    if (data && goToContributions.current) {
      contributionHeading.current?.focus();
      goToContributions.current = false;
    }
  }, [data]);
  // A new sort swaps out the list, menu included, while rows load; put keyboard focus back.
  // Only the list the reader picked may take focus back: moving on or a failed load cancels it.
  const sortMenu = useRef<HTMLSelectElement>(null);
  const refocusSort = useRef<'picked' | string | null>(null);
  // Which control takes focus back: the sort menu, or the paging button pressed.
  const refocusControl = useRef<'sort' | 'Previous' | 'Next'>('sort');
  useEffect(() => {
    if (refocusSort.current === 'picked') refocusSort.current = path;
    else if (refocusSort.current !== path) refocusSort.current = null;
  }, [path]);
  useEffect(() => {
    if (readFailed) refocusSort.current = null;
  }, [readFailed]);
  useEffect(() => {
    if (!data || refocusSort.current !== path) return;
    refocusSort.current = null;
    const focused = document.activeElement;
    if (focused && focused !== document.body) return;
    const control = refocusControl.current;
    refocusControl.current = 'sort';
    if (control === 'sort') sortMenu.current?.focus();
    else
      [...document.querySelectorAll<HTMLButtonElement>('.inv-topic-pages button')]
        .find((button) => button.textContent?.trim() === control)
        ?.focus();
  }, [data, path]);
  const visibleYear = topic !== 'lobbying' || ['overview', 'reported-spending'].includes(active);
  const [showFilters, toggleFilters] = useState(false);
  const offset = Number(state.offset) || 0;
  const overview =
    data?.state === 'ready' && active === 'overview' && offset === 0
      ? researchOverview(
          topic,
          data.findings,
          !data.has_more && data.total === data.findings.length,
        )
      : null;
  const defaultLegislationOverview =
    topic === 'bills' &&
    (active === 'overview' || !active) &&
    !state.q &&
    !state.year &&
    !state.session &&
    !state.subject &&
    !offset &&
    !selected.size;
  const overviewRecords = active === 'overview' && !vendorRanking && topic !== 'bills';
  const RecordContainer = overviewRecords ? 'details' : 'div';
  const barRef = useRef<HTMLElement>(null);
  const mode = useReportSelection(scopeKey, () => {
    saveDraft(scopeKey, []);
    change({ scope: scopeKey, rows: new Map() });
  });
  const persistentBar = selected.size > 0 && actual && mode.active;
  useEffect(() => {
    const bar = barRef.current;
    if (!persistentBar || !bar || typeof ResizeObserver === 'undefined') return;
    const root = document.documentElement;
    const updateSize = () =>
      root.style.setProperty('--research-selection-height', bar.offsetHeight + 'px');
    const observer = new ResizeObserver(updateSize);
    updateSize();
    observer.observe(bar);
    return () => {
      observer.disconnect();
      root.style.removeProperty('--research-selection-height');
    };
  }, [persistentBar]);
  function pick(records: RecordRow[], checked: boolean) {
    const rows = new Map(selected);
    for (const r of records) {
      if (checked) rows.set(r.id, { id: r.id, title: rowName(topic, active, r) });
      else rows.delete(r.id);
    }
    saveDraft(scopeKey, [...rows]);
    change({ scope: scopeKey, rows });
  }
  const eligibleList =
    active !== 'overview' && Boolean(data?.source_version && data.findings.some(reportableRow));
  const rowProps = {
    items: data?.findings ?? [],
    year: state.year,
    tab: active,
    topic,
    heading: rowLabel.heading ?? label(rowLabel.singular),
    position,
    canUseWorkspace: mode.active && eligibleList,
    choiceId: mode.choiceId,
    selected,
    pick,
  };
  const previous = !actual && (!donorOverview || held?.active_tab === 'overview') ? held : null;
  const coverageNotes = data?.gaps.map((g) => (
    <p className="inv-muted" key={g}>
      {g}
    </p>
  ));
  const recordFeedback = (
    <>
      {(read.loading || (donorOverview && read.updating && !previous)) && !dated && (
        <p role="status">Loading records…</p>
      )}
      {previous && (
        <section aria-live="polite">
          <p>
            {readFailed ? 'Previous results' : 'Updating results…'}
            {typeof previous.scope.q === 'string' && previous.scope.q
              ? ' · ' + previous.scope.q
              : ''}{' '}
            · {previous.tabs.find((t) => t.id === previous.active_tab)?.label}
            {previous.scope.subject ? ' · ' + String(previous.scope.subject) : ''}
            {previous.scope.year ? ' · ' + String(previous.scope.year) : ''}
            {previous.scope.payer ? ' · ' + String(previous.scope.payer) : ''}
            {previous.scope.account_type ? ' · ' + String(previous.scope.account_type) : ''}
            {previous.scope.doctype === 'orders' ? ' · Orders and contracts' : ''}
            {previous.scope.pdf_only ? ' · Has filing PDF' : ''}
          </p>
          {previous.findings.length > 0 && (
            <ul>
              {previous.findings.map((r) => (
                <li key={r.id}>{rowName(topic, previous.active_tab, r)}</li>
              ))}
            </ul>
          )}
        </section>
      )}
      {readFailed && (
        <div role="alert">
          <p>{read.changed ? 'The source changed' : 'Couldn’t load the records'}</p>
          <button
            className="f-btn"
            onClick={() => {
              if (read.changed) {
                // The previous first page can still be cached under this address.
                const revision = (researchReadRevisions.get(topic) ?? 0) + 1;
                researchReadRevisions.set(topic, revision);
                setLastRestart({ topic, revision });
                next({});
              } else read.retry();
            }}
          >
            Try again
          </button>
        </div>
      )}
    </>
  );
  return (
    <main
      id="main"
      className={'f-page inv-main inv-research-topic inv-topic-' + topic}
      onInputCapture={areaSearch.capture}
    >
      <div className="inv-content f-content">
        {sections[topic] ? (
          <ResearchAreaHeader
            topic={topic}
            active={
              topic === 'lobbying' &&
              ['clients-and-organizations', 'reported-spending'].includes(active)
                ? 'lobbying-associations'
                : active
            }
            query={areaSearch.query}
            onChange={() => toggleFilters(false)}
          />
        ) : (
          <>
            <BackLink {...back} />
            <header className="inv-topic-heading">
              <h1 tabIndex={-1}>{title}</h1>
              {topicBySlug[topic] && <p>{topicBySlug[topic].description}</p>}
            </header>
            {held && (
              <Tabs
                manualActivation
                label={title + ' sections'}
                value={active}
                tabs={held.tabs.map((t) => ({ value: t.id, label: t.label }))}
                onChange={(tab) => {
                  toggleFilters(false);
                  navigate(
                    withFrom(
                      hrefFor('research-topic', { topic }, { tab, q: areaSearch.query() }),
                      location.searchParams.get('from'),
                    ),
                  );
                }}
              />
            )}
          </>
        )}
        {topic === 'donors' && !sections.donors.some((s) => s.value === active) && tab && (
          <>
            <h2>
              {donorHistory
                ? state.subject
                : state.subject_kind === 'donor_category'
                  ? ({
                      individual: 'Individual contribution',
                      lobbyist: 'Contribution from lobbyist',
                      refund: 'Refund of contribution',
                    }[state.subject] ?? tab)
                  : tab}
            </h2>
            {donorHistory && <p>Contributions under this exact filed name</p>}
          </>
        )}
        {defaultLegislationOverview && data?.state === 'ready' && !overview && (
          <p role="status">
            {data.total === 0 ? 'No sessions found' : 'Session figures are unavailable'}
          </p>
        )}
        {topic === 'donors' && active === 'overview' && (
          <DonorLookup
            from={position}
            year={donorYear}
            years={held?.giving_years}
            query={donorOverviewQuery}
            change={(name) => {
              const p = new URLSearchParams(location.search);
              p.delete('q');
              if (name) p.set('name', name);
              else p.delete('name');
              navigate(location.pathname + (p.size ? '?' + p : ''), {
                replace: true,
                preserveFocus: true,
              });
            }}
          />
        )}
        {donorOverview && recordFeedback}
        {donorOverview && data?.state === 'unavailable' && coverageNotes}
        {topic === 'donors' && active === 'overview' && data?.donor_categories ? (
          <section className="inv-topic-overview" aria-labelledby="contribution-types">
            <h2 id="contribution-types">Contributions</h2>
            <p>
              {donorYear ? 'Filing year ' + donorYear : 'All filing years'}
              {donorOverviewQuery && ' · ' + donorOverviewQuery}
            </p>
            {!data.donor_categories.length && <p role="status">No matching records</p>}
            <div className="acct-overview-grid">
              {data.donor_categories.map((c) => (
                <Link
                  key={c.key}
                  to={withFrom(
                    '/research/donors?' +
                      new URLSearchParams({
                        tab: 'giving-history',
                        subject_kind: 'donor_category',
                        subject: c.key,
                        ...(donorOverviewQuery ? { q: donorOverviewQuery } : {}),
                        ...(donorYear ? { year: donorYear } : {}),
                        ...(data.source_version ? { version: data.source_version } : {}),
                      }),
                    position,
                  )}
                >
                  <span>{c.label}</span>
                  <strong className="f-dest">
                    <WithArrow>{formatMoney(c.amount) ?? 'Amount not reported'}</WithArrow>
                  </strong>
                  <small>
                    {c.records.toLocaleString('en-US')}{' '}
                    {c.key === 'refund'
                      ? c.records === 1
                        ? 'refund'
                        : 'refunds'
                      : c.records === 1
                        ? 'gift'
                        : 'gifts'}
                    {c.missing > 0 &&
                      ' · ' +
                        c.missing +
                        (c.missing === 1 ? ' amount missing' : ' amounts missing')}
                  </small>
                </Link>
              ))}
            </div>
            <Link
              to={withFrom(
                '/research/campaign-finance?tab=contributions&year=' + (donorYear || 'all'),
                position,
              )}
            >
              Organization contributions
            </Link>
          </section>
        ) : (
          overview && <ResearchOverview summary={overview} from={position} />
        )}
        {delegated && <VendorJourney tab={active} />}
        {topic === 'elections' && active === 'races-and-candidates' && (
          <label className="inv-controls">
            Show
            <select
              aria-label="Races or candidates"
              value={candidates ? 'candidates' : ''}
              onChange={(e) => setLocal({ mode: e.target.value }, { replace: false })}
            >
              <option value="">Races</option>
              <option value="candidates">Candidates</option>
            </select>
          </label>
        )}
        {candidates && <People embeddedCandidates />}
        {topic === 'lobbying' && active === 'lobbyists' && (
          <label className="inv-controls">
            Browse lobbyists
            <select
              aria-label="Browse lobbyists"
              value={local.mode}
              onChange={(e) => setLocal({ mode: e.target.value, firm: '' }, { replace: false })}
            >
              <option value="">Registered lobbyists</option>
              <option value="activity">Lobbyist activity</option>
              <option value="firms">Lobbying firms</option>
            </select>
          </label>
        )}
        {!candidates &&
          !(
            topic === 'donors' &&
            active === 'overview' &&
            data?.donor_categories &&
            !selected.size &&
            !state.q
          ) && (
            <>
              <RecordContainer
                className={overviewRecords ? 'inv-overview-evidence' : undefined}
                open={
                  (overviewRecords && Boolean(state.q || state.year || selected.size)) || undefined
                }
              >
                {overviewRecords && <summary>Browse {plural} and sources</summary>}
                {!vendorRanking && !defaultLegislationOverview && (
                  <>
                    <form
                      className="inv-controls inv-topic-search"
                      role="search"
                      onSubmit={(e) => {
                        e.preventDefault();
                        apply();
                      }}
                    >
                      <label className="inv-topic-search-field">
                        {topic === 'lobbying' && active === 'overview'
                          ? 'Find a lobbyist or association'
                          : authorMode
                            ? 'Search by bill number, title or author'
                            : topic === 'lobbying' && active === 'lobbyists'
                              ? 'Search lobbyists, firms and associations'
                              : topic === 'lobbying' && active === 'clients-and-organizations'
                                ? 'Search lobbying associations'
                                : 'Search ' + plural}
                        <input
                          type="search"
                          enterKeyHint="search"
                          placeholder={
                            authorMode ? 'Bill number, title or author' : rowLabel.search
                          }
                          maxLength={200}
                          value={draft}
                          onChange={(e) => update(e.target.value)}
                        />
                      </label>
                      <button type="submit" className="f-btn f-btn-secondary">
                        Search
                      </button>
                      {authorMode && (
                        <label>
                          By author
                          <select
                            aria-label="By author"
                            value={active === 'authors' ? state.subject || 'any' : 'all'}
                            onChange={(e) => {
                              const author = e.target.value;
                              next({
                                tab: author === 'all' ? 'bills' : 'authors',
                                q: areaSearch.query(),
                                subject: ['all', 'any'].includes(author) ? '' : author,
                                subject_kind: ['all', 'any'].includes(author) ? '' : 'legislator',
                                sort: '',
                              });
                            }}
                          >
                            <option value="all">All bills</option>
                            <option value="any">Every author</option>
                            {authors.data?.authors?.map((a) => (
                              <option key={a.id} value={a.id}>
                                {a.name}
                              </option>
                            ))}
                          </select>
                        </label>
                      )}
                      {authors.failed && authorMode && (
                        <button
                          type="button"
                          className="f-btn f-btn-secondary"
                          onClick={authors.retry}
                        >
                          Retry author names
                        </button>
                      )}
                      {topic === 'lobbying' && active === 'clients-and-organizations' && (
                        <>
                          <label>
                            Client type
                            <select
                              aria-label="Client type"
                              value={state.client_type}
                              onChange={(e) => next({ client_type: e.target.value })}
                            >
                              <option value="">Any client type</option>
                              {(held?.client_filters?.types || []).map((t) => (
                                <option key={t}>{t}</option>
                              ))}
                            </select>
                          </label>
                          <label>
                            Industry
                            <select
                              aria-label="Industry"
                              value={state.industry}
                              onChange={(e) => next({ industry: e.target.value })}
                            >
                              <option value="">Any industry</option>
                              {(held?.client_filters?.industries || []).map((t) => (
                                <option key={t}>{t}</option>
                              ))}
                            </select>
                          </label>
                          {(state.client_type || state.industry) && (
                            <button
                              type="button"
                              className="f-btn f-btn-secondary"
                              onClick={() => next({ client_type: '', industry: '' })}
                            >
                              Clear client filters
                            </button>
                          )}
                        </>
                      )}
                      {donorHistory && (
                        <label>
                          Filing year{' '}
                          <select
                            value={state.year}
                            onChange={(e) => next({ year: e.target.value, recipient: '' })}
                          >
                            <option value="">All years</option>
                            {(held?.giving_years ?? (state.year ? [Number(state.year)] : [])).map(
                              (y) => (
                                <option key={y}>{y}</option>
                              ),
                            )}
                          </select>
                        </label>
                      )}
                      {visibleYear && !donorHistory && (
                        <button
                          type="button"
                          aria-expanded={showFilters}
                          className="f-btn f-btn-secondary"
                          onClick={() => toggleFilters(!showFilters)}
                        >
                          Filters
                        </button>
                      )}
                    </form>
                    {showFilters && (
                      <ResearchFilters
                        key={[
                          topic,
                          active,
                          state.year,
                          state.all_years,
                          state.account_type,
                          state.payer,
                          state.doctype,
                          state.pdf_only,
                          state.chamber,
                        ].join(':')}
                        state={state}
                        topic={topic}
                        tab={active}
                        update={next}
                        defaultYear={data?.scope.year}
                      />
                    )}
                    {((state.subject && !donorHistory) ||
                      state.session ||
                      state.chamber ||
                      state.year ||
                      allMediaYears ||
                      state.payer ||
                      state.recipient ||
                      state.account_type ||
                      state.doctype === 'orders' ||
                      state.pdf_only) && (
                      <div className="inv-controls">
                        <span>
                          {[
                            state.year || (allMediaYears && 'All years'),
                            state.session && (data?.session_name || 'Selected session'),
                            state.chamber && label(state.chamber),
                            state.subject &&
                              !donorHistory &&
                              (state.subject_kind === 'client'
                                ? 'Client #' + state.subject
                                : state.subject_kind === 'legislator'
                                  ? authors.data?.authors.find((a) => a.id === state.subject)
                                      ?.name || 'Selected legislator'
                                  : 'As filed · ' + state.subject),
                            state.payer && 'Payer ' + state.payer,
                            state.account_type.replaceAll('_', ' '),
                            state.doctype === 'orders' && 'Orders and contracts',
                            state.pdf_only && 'Has filing PDF',
                          ]
                            .filter(Boolean)
                            .join(' · ')}
                        </span>
                        <button
                          className="f-btn f-btn-secondary"
                          onClick={() =>
                            next({
                              year: '',
                              all_years: '',
                              session: '',
                              chamber: '',
                              payer: '',
                              subject: donorHistory ? state.subject : '',
                              subject_kind: donorHistory ? state.subject_kind : '',
                              recipient: '',
                              account_type: '',
                              doctype: 'all',
                              pdf_only: '',
                            })
                          }
                        >
                          Clear all
                        </button>
                      </div>
                    )}
                  </>
                )}
                {topic === 'lobbying' && active === 'lobbyists' && (
                  <DatedActivity
                    key={local.mode + local.firm}
                    firms={local.mode === 'firms'}
                    firm={local.firm}
                    query={state.q}
                    compact={!dated}
                  />
                )}
                {topic === 'lobbying' && active === 'clients-and-organizations' && (
                  <p>
                    Client type and industry are shown where an organization or public filing
                    identifies them
                  </p>
                )}
                {!donorOverview && recordFeedback}
                {!(donorOverview && data?.state === 'unavailable') && coverageNotes}
                {data?.state === 'ready' && !vendorRanking && !defaultLegislationOverview && (
                  <>
                    {donorHistory && data.recipients && (
                      <section className="giving-history" aria-label="Giving history">
                        <p>
                          {giftCount.toLocaleString('en-US')} {giftCount === 1 ? 'gift' : 'gifts'}
                          {givingTotal &&
                            ' · ' +
                              (missingAmounts ? 'Known subtotal ' : 'Total giving ') +
                              givingTotal}
                          {missingAmounts > 0 &&
                            ' · ' +
                              missingAmounts +
                              (missingAmounts === 1 ? ' amount missing' : ' amounts missing')}
                        </p>
                        <Link
                          to={withFrom(
                            '/money/names?' +
                              new URLSearchParams({
                                q: state.subject,
                                role: 'donor',
                                ...(state.year ? { year: state.year } : {}),
                              }),
                            position,
                          )}
                        >
                          Payments under this name
                        </Link>
                        {recipients.length > 0 && (
                          <>
                            <a href="#donor-contributions">Go to contributions</a>
                            <RecipientBreakdown
                              recipients={recipients}
                              selected={state.recipient}
                              onChange={(recipient) => {
                                goToContributions.current = true;
                                set(
                                  {
                                    recipient,
                                    offset: '',
                                    version: data.source_version ?? state.version,
                                  },
                                  { replace: false },
                                );
                              }}
                            />
                          </>
                        )}
                        <h3 id="donor-contributions" ref={contributionHeading} tabIndex={-1}>
                          Contributions
                        </h3>
                        {state.recipient && (
                          <button
                            className="f-btn f-btn-secondary"
                            onClick={() => set({ recipient: '', offset: '' }, { replace: false })}
                          >
                            Clear recipient filter
                            {selectedRecipient && ' · ' + selectedRecipient.name}
                          </button>
                        )}
                      </section>
                    )}
                    {topic === 'bills' &&
                      active === 'votes' &&
                      data.updates?.[0]?.label.startsWith('Roll calls') && (
                        <p className="inv-topic-scope">
                          {data.updates[0].label.replace(/^Roll calls/, 'Recorded roll calls')}
                        </p>
                      )}
                    <div className="inv-topic-results-bar">
                      <span role="status">
                        {data.total === 0
                          ? active === 'clients-and-organizations' &&
                            (state.client_type || state.industry)
                            ? 'No clients have a sourced match for these filters'
                            : 'No matching ' + plural
                          : data.total?.toLocaleString('en-US') +
                            ' ' +
                            (data.total === 1 ? rowLabel.singular : plural)}
                      </span>
                      {topic !== 'bills' && eligibleList && mode.control}
                      {canUseWorkspace && hasSearch && <SaveSearch context={context} />}
                      {topic === 'bills' && eligibleList && (
                        <span className="inv-topic-report">{mode.control}</span>
                      )}
                    </div>
                    {data.sort_options && data.sort_options.length > 1 && (
                      // With fewer than 2 matches the place stays, unseen and unreachable.
                      <div
                        className="inv-controls inv-topic-sort"
                        inert={(topic === 'bills' && (data.total ?? 0) < 2) || undefined}
                        style={
                          topic === 'bills' && (data.total ?? 0) < 2
                            ? { visibility: 'hidden' }
                            : undefined
                        }
                      >
                        <label>
                          Sort by
                          <select
                            ref={sortMenu}
                            value={state.sort}
                            onChange={(e) => {
                              refocusSort.current =
                                document.activeElement === e.currentTarget ? 'picked' : null;
                              refocusControl.current = 'sort';
                              next({ sort: e.target.value });
                            }}
                          >
                            {data.sort_options.map((o) => (
                              <option key={o.id} value={o.id}>
                                {o.label}
                              </option>
                            ))}
                          </select>
                        </label>
                      </div>
                    )}
                    {topic === 'media-buys' && <FilingMatchNote tab={active} />}
                    {topic === 'donors' && active === 'individuals' && <FollowListAccess />}
                    <ResearchRows key={scopeKey} {...rowProps} />
                    {(topic === 'bills' || isCampaignFilings) &&
                    data.total != null &&
                    data.total > pageSize ? (
                      <nav className="inv-controls inv-topic-pages" aria-label="Result pages">
                        <button
                          className="f-btn f-btn-secondary"
                          // Unavailable, never disabled: a disabled button drops the
                          // keyboard focus the reader just pressed it with.
                          aria-disabled={offset <= 0 || undefined}
                          onClick={(e) => {
                            if (offset <= 0) return;
                            refocusSort.current =
                              document.activeElement === e.currentTarget ? 'picked' : null;
                            refocusControl.current = 'Previous';
                            set(
                              {
                                offset: String(Math.max(0, offset - pageSize)),
                                version: data.source_version ?? '',
                              },
                              { replace: false },
                            );
                          }}
                        >
                          Previous
                        </button>
                        <span className="f-num" aria-live="polite">
                          Page {Math.floor(offset / pageSize) + 1} of{' '}
                          {Math.ceil(data.total / pageSize)}
                        </span>
                        <button
                          className="f-btn f-btn-secondary"
                          aria-disabled={!data.has_more || undefined}
                          onClick={(e) => {
                            if (!data.has_more) return;
                            refocusSort.current =
                              document.activeElement === e.currentTarget ? 'picked' : null;
                            refocusControl.current = 'Next';
                            set(
                              {
                                offset: String(offset + pageSize),
                                version: data.source_version ?? '',
                              },
                              { replace: false },
                            );
                          }}
                        >
                          Next
                        </button>
                      </nav>
                    ) : (
                      (data.has_more || offset > 0) && (
                        <nav className="inv-controls" aria-label="Result pages">
                          {offset > 0 && (
                            <button
                              className="f-btn f-btn-secondary"
                              onClick={() =>
                                set(
                                  {
                                    offset: String(Math.max(0, offset - pageSize)),
                                    version: data.source_version ?? '',
                                  },
                                  { replace: false },
                                )
                              }
                            >
                              Previous
                            </button>
                          )}
                          {data.has_more && (
                            <button
                              className="f-btn f-btn-secondary"
                              onClick={() =>
                                set(
                                  {
                                    offset: String(offset + pageSize),
                                    version: data.source_version ?? '',
                                  },
                                  { replace: false },
                                )
                              }
                            >
                              Next
                            </button>
                          )}
                        </nav>
                      )
                    )}
                    {mode.active && eligibleList && data.source_version && !!data.total && (
                      <aside
                        ref={barRef}
                        className="discovery-selection inv-topic-selection"
                        data-selected={persistentBar || undefined}
                        aria-label="Report actions"
                      >
                        {selected.size > 0 && (
                          <p>{selected.size.toLocaleString('en-US')} selected</p>
                        )}
                        <KeepFindings
                          onSaved={mode.onSaved}
                          context={context}
                          sourceVersion={data.source_version}
                          findings={[...selected.values()]}
                          allFilteredCount={
                            data.findings.every(reportableRow) ? data.total : undefined
                          }
                        />
                      </aside>
                    )}
                  </>
                )}
                {topic === 'lobbying' &&
                  !dated &&
                  ['lobbyists', 'clients-and-organizations'].includes(active) &&
                  state.q &&
                  !state.client_type &&
                  !state.industry && (
                    <>
                      <LobbyingMatches tab={active} query={state.q} />
                      {active === 'clients-and-organizations' && (
                        <DatedActivity query={state.q} compact />
                      )}
                    </>
                  )}
              </RecordContainer>
            </>
          )}
        {active === 'all-filings' && data?.filing_about && (
          <FilingGuide about={data.filing_about} />
        )}
        {active === 'overview' && (topic === 'vendors' || topic === 'donors') && (
          <SectionFollowing role={topic === 'vendors' ? 'vendor' : 'donor'} />
        )}
        {aboutNotes(topic, active) && (
          <section className="inv-topic-about" aria-labelledby="topic-about-heading">
            <h2 id="topic-about-heading">About these records</h2>
            <ul>
              {aboutNotes(topic, active)!.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
          </section>
        )}
      </div>
      {data?.state === 'ready' && !(active === 'all-filings' && data.filing_about) && (
        <SourcesAndUpdates
          groups={
            data.updates?.length
              ? [
                  {
                    source: 'Minnesota Legislature',
                    items: data.updates.map((u) =>
                      u.date ? `${u.label} · ${u.verb} ${formatDay(u.date)}` : u.label,
                    ),
                  },
                ]
              : researchSourceGroups(data.findings)
          }
        />
      )}
    </main>
  );
}

function reportableRow(row: RecordRow) {
  return !row.kind?.endsWith('_group') && row.citations.some((citation) => citation.locator);
}

/**
 * A donor's employer spellings, 5 at a time with "Show more" (the approved reveal
 * used for a lobbyist's clients), so a donor with dozens of filed spellings does
 * not take the table's width from the Donor column.
 */
function EmployerSpellings({ employers, position }: { employers: string[]; position: string }) {
  const [shown, setShown] = useState(LOBBYING_RECORD_REVEAL_STEP);
  const reveal = useRevealFocus<HTMLSpanElement>();
  const visible = employers.slice(0, shown);
  return (
    <>
      <span ref={reveal.list}>
        {visible.map((employer, i) => (
          <Fragment key={employer}>
            {i > 0 && ' · '}
            <Link to={withFrom(hrefFor('employer', { name: employer }), position)}>{employer}</Link>
          </Fragment>
        ))}
      </span>
      {employers.length > visible.length && (
        <button
          type="button"
          className="f-btn f-btn-secondary f-btn-small inv-employer-more"
          onClick={() => {
            reveal.mark();
            setShown((value) => value + LOBBYING_RECORD_REVEAL_STEP);
          }}
        >
          {lobbyingRevealLabel(employers.length - visible.length, 'spelling', 'spellings')}
        </button>
      )}
    </>
  );
}

function ResearchRows({
  items,
  year,
  tab,
  heading,
  topic,
  position,
  canUseWorkspace,
  choiceId,
  selected,
  pick,
}: {
  items: RecordRow[];
  year: string;
  tab: string;
  heading: string;
  topic: string;
  position: string;
  canUseWorkspace: boolean;
  choiceId: string;
  selected: Map<string, FindingChoice>;
  pick: (rows: RecordRow[], selected: boolean) => void;
}) {
  const { canEdit } = useResearchSession();
  const band = useBand();
  const mobile = band === 'phone';
  const [opened, setOpen] = useState<string | null>(null);
  if (!items.length) return null;
  const preferred: Record<string, string[]> = {
    ...(topic === 'bills' ? { overview: ['first_year', 'last_year'] } : {}),
    bills: ['chamber', 'status', 'latest_action'],
    committees: ['chamber', 'members', 'bills_referred'],
    registrations: ['registration', 'client', 'name_as_listed'],
    districts: ['offices', 'election_date', 'races', 'held_candidates'],
    'historical-elections': ['election_date', 'held_races', 'held_candidates', 'races_with_votes'],
    individuals: ['total_giving', 'cash', 'in_kind_value', 'refunds', 'employer_as_filed'],
    organizations: [
      'itemized_amount',
      'records',
      'recipient_registrations',
      'rows_without_registration',
    ],
    votes: ['legislator', 'recorded_vote', 'motion', 'occurred_at', 'reported_result', 'yes', 'no'],
    filings: ['committee', 'registration', 'period_end', 'filed_date'],
    expenditures: ['payer_registration', 'payment_date', 'amount', 'purpose_as_filed'],
    payments: ['payer_registration', 'payment_date', 'amount', 'purpose_as_filed'],
    'all-filings': ['station', 'uploaded', 'file_id', 'pdf'],
    'races-and-candidates': ['district', 'candidate_names', 'election_date'],
    'reported-spending': [
      'report_year',
      'amount',
      'general',
      'legislative',
      'administrative',
      'metropolitan',
      'puc',
    ],
    'reported-contributions': ['year', 'contribution_count', 'refunded_amount'],
  };
  const keys = Object.keys(items[0].fields).filter((k) => !['payer', 'payee_as_filed'].includes(k));
  const common =
    preferred[tab]?.filter(
      (k) =>
        keys.includes(k) &&
        !(tab === 'individuals' && band === 'tablet' && k === 'employer_as_filed'),
    ) ?? [];
  const columns =
    tab === 'authors' && keys.includes('author_role')
      ? ['author_role', 'bill_title', 'campaign_account']
      : tab === 'clients-and-organizations'
        ? ['client_type', 'industry', 'service_activity']
        : tab === 'lobbyists'
          ? ['role', 'service_activity']
          : common.length
            ? common
            : keys.slice(0, 4);
  /** Vote counts read right-aligned, bold and in equal-width digits. */
  const figure = (key: string) => tab === 'votes' && (key === 'yes' || key === 'no');
  function columnLabel(key: string) {
    if (topic === 'elections') {
      if (key === 'election_date') return 'Date';
      if (key === 'held_races') return 'Races';
      if (key === 'held_candidates') return 'Candidates';
      if (key === 'races_with_votes') return 'Results';
    }
    if (topic === 'lobbying' && key === 'registration') return 'Registration number';
    if (tab === 'registrations' && key === 'client') return 'Represents';
    if (tab === 'reported-spending' && key === 'amount') return 'Total';
    if (tab === 'votes' && key === 'occurred_at') return 'Date';
    if (tab === 'votes' && key === 'reported_result') return 'Result';
    return label(key);
  }
  function identity(r: RecordRow) {
    const title = rowName(topic, tab, r);
    const name =
      r.path && !['all-filings', 'giving-history', 'contributions'].includes(tab) ? (
        <Link to={withFrom(r.author_path ?? r.path, position)}>{title}</Link>
      ) : (
        title
      );
    return (
      <>
        <span className="inv-research-row-title">
          <span>
            {tab === 'bills' &&
              typeof r.fields.bill === 'string' &&
              /(?:^|-)(HF|SF)([0-9]+)$/.test(r.fields.bill) && (
                <span className="inv-record-bill-number">
                  {r.fields.bill.replace(/^.*?(HF|SF)([0-9]+)$/, '$1 $2')}
                </span>
              )}
            {name}
            {tab === 'individuals' && (
              <small className="inv-filing-context">
                {r.fields.person_id ? 'Confirmed person' : 'Filed-name records'}
                {band === 'tablet' && !!r.employers_as_filed?.length && (
                  <span className="inv-filing-context">
                    Employer as filed · {fact(r, 'employer_as_filed')}
                  </span>
                )}
              </small>
            )}
            {r.client_classification && tab !== 'clients-and-organizations' && (
              <small className="inv-filing-context">
                {[r.client_classification.type, r.client_classification.industry]
                  .filter(Boolean)
                  .join(' · ')}{' '}
                ·{' '}
                <a
                  href={r.client_classification.source}
                  title={r.client_classification.basis}
                  target="_blank"
                  rel="noreferrer"
                >
                  Classification source
                </a>
              </small>
            )}
            {r.profiles?.map((profile) => (
              <Link
                key={profile.id}
                to={withFrom(
                  profile.path + (year ? '?' + new URLSearchParams({ year }) : ''),
                  position,
                )}
              >
                Confirmed records for {profile.name}
              </Link>
            ))}
            {topic === 'donors' && tab === 'individuals' && r.path && (
              <FollowControl
                compact
                role="donor"
                subjectKind={r.fields.person_id ? 'identity' : 'spelling'}
                subjectKey={String(r.fields.person_id ?? r.title)}
                label={r.title}
              />
            )}
            {tab === 'all-filings' && r.fields.folder && (
              <span className="inv-filing-context">{r.fields.folder}</span>
            )}
          </span>
        </span>
      </>
    );
  }
  function billAvailability(r: RecordRow) {
    return topic === 'bills' && tab === 'bills' && r.summary_available === false ? (
      <BillSummaryUnavailable officialUrl={r.official_bill_url} />
    ) : null;
  }
  function selectionBox(r: RecordRow) {
    if (!reportableRow(r)) return null;
    return (
      <label className="inv-research-pick">
        <input
          data-report-choice={choiceId}
          type="checkbox"
          aria-label={'Select ' + rowName(topic, tab, r)}
          checked={selected.has(r.id)}
          onChange={(e) => pick([r], e.target.checked)}
        />
      </label>
    );
  }
  function filingSource(r: RecordRow) {
    return (
      <ResearchFilingSource
        title={r.title}
        fields={r.fields}
        citation={r.citations[0]}
        qualifications={r.qualifications}
      />
    );
  }
  function fact(r: RecordRow, k: string) {
    if (tab === 'individuals') {
      if (k === 'employer_as_filed')
        return r.employers_as_filed?.length ? (
          <EmployerSpellings employers={r.employers_as_filed} position={position} />
        ) : (
          r.fields.employer_as_filed || 'Not given'
        );
      if (['total_giving', 'cash', 'in_kind_value', 'refunds'].includes(k)) {
        const count = Number(r.fields[k === 'total_giving' ? 'records' : k + '_count']);
        const missing = Number(r.fields[k + '_missing']);
        const unknownForm = Number(r.fields.unclassified_gifts);
        if (k === 'refunds' && !r.fields.refunds_covered) return 'No spending file for this period';
        if (!count && k !== 'refunds' && r.fields.gifts_covered === false)
          return 'No contribution file for this period';
        if (!count && unknownForm && (k === 'cash' || k === 'in_kind_value'))
          return unknownForm === 1
            ? 'Form not given for 1 gift'
            : 'Form not given for ' + unknownForm + ' gifts';
        if (!count) return k === 'total_giving' ? 'No gifts' : 'None';
        const amount = r.fields[k];
        const detail = [
          missing
            ? [
                amount == null ? '' : 'Known subtotal',
                missing + (missing === 1 ? ' amount missing' : ' amounts missing'),
              ]
                .filter(Boolean)
                .join(' · ')
            : '',
          k === 'refunds' ? count + (count === 1 ? ' refund' : ' refunds') : '',
          k === 'total_giving' && unknownForm
            ? unknownForm +
              (unknownForm === 1
                ? ' gift without a reported form'
                : ' gifts without a reported form')
            : '',
        ]
          .filter(Boolean)
          .join(' · ');
        return (
          <>
            <span className="inv-donor-figure">
              {amount == null ? 'Amount not given' : formatMoney(String(amount))}
            </span>
            {detail && <small className="inv-filing-context">{detail}</small>}
          </>
        );
      }
    }
    if (tab === 'committees' && k === 'bills_referred') {
      if (!r.referred_bills?.length) return 'None held';
      const links = r.referred_bills.map((key) => (
        <li key={key}>
          <Link to={withFrom(hrefFor('bill', { id: key }), position)}>
            {key
              .match(/(?:^|-)(HF|SF)0*(\d+)$/)
              ?.slice(1)
              .join(' ') ?? key}
          </Link>
        </li>
      ));
      const list = <ul className="inv-referred-bill-list">{links}</ul>;
      return links.length > 3 ? (
        <details className="inv-referred-bills">
          <summary>{links.length} bills</summary>
          {list}
        </details>
      ) : (
        list
      );
    }
    if (k === 'races_with_votes') return electionResultsLabel(r.fields);
    if (k === 'client' && tab === 'registrations' && r.fields.client_id) {
      return (
        <Link to={withFrom(hrefFor('principal', { id: String(r.fields.client_id) }), position)}>
          {String(r.fields.client)}
        </Link>
      );
    }
    if (k === 'client_type' || k === 'industry') {
      const c = r.client_classification;
      const term = k === 'client_type' ? c?.type : c?.industry;
      if (k === 'industry') return term || 'Not held';
      return c && term ? (
        <a href={c.source} title={c.basis} target="_blank" rel="noreferrer">
          {term}
        </a>
      ) : (
        'Not held'
      );
    }
    if (k === 'service_activity')
      return r.activity?.length
        ? r.activity.map((a) => (
            <div key={a.date + a.description}>
              {a.sources[0] ? (
                <a
                  href={a.sources[0].url + (a.sources[0].page ? '#page=' + a.sources[0].page : '')}
                  target="_blank"
                  rel="noreferrer"
                >
                  {a.description}
                </a>
              ) : (
                a.description
              )}
              {' · '}
              {formatDay(a.date)}
            </div>
          ))
        : 'None held';
    if (k === 'chamber' && typeof r.fields[k] === 'string') return label(String(r.fields[k]));
    if (tab === 'races-and-candidates' && k === 'candidate_names' && r.candidate_names?.length) {
      return r.candidate_names.map((name, index) => (
        <Fragment key={index}>
          {index > 0 && ', '}
          <Link
            to={withFrom(
              hrefFor(
                'research-topic',
                { topic: 'elections' },
                {
                  tab,
                  mode: 'candidates',
                  q: name,
                  year: String(r.fields.election_date || '').slice(0, 4),
                },
              ),
              position,
            )}
          >
            {name}
          </Link>
        </Fragment>
      ));
    }
    if (tab === 'authors' && k === 'campaign_account')
      return r.campaign_accounts?.length ? (
        <span className="inv-author-accounts">
          {r.campaign_accounts.map((account) => (
            <Link key={account.path} to={withFrom(account.path, position)}>
              {account.name}
            </Link>
          ))}
        </span>
      ) : (
        'No campaign account linked'
      );
    if (tab === 'authors' && k === 'bill_title' && r.path) {
      const number = String(r.fields.bill || '').match(/(HF|SF)([0-9]+)$/);
      return (
        <Link to={withFrom(r.path, position)}>
          {number && (
            <span className="inv-record-bill-number">
              {number[1]} {number[2]}
            </span>
          )}
          {String(r.fields[k])}
        </Link>
      );
    }

    if (tab === 'all-filings' && k === 'station' && r.fields.service)
      return (
        <>
          {value(k, r.fields[k] ?? null)}
          <span className="inv-filing-context">{r.fields.service}</span>
        </>
      );
    if (k === 'recipient' && r.path && ['giving-history', 'contributions'].includes(tab))
      return <Link to={withFrom(r.path, position)}>{value(k, r.fields[k] ?? null)}</Link>;
    if (k === 'pdf' && !canEdit) {
      const approved = publicCopyHref(r.approved_copy_url ?? r.citations[0]?.approved_copy_url);
      return approved ? (
        <Link to={withFrom(approved, position)}>Open public copy</Link>
      ) : (
        value(k, r.fields[k] ?? null)
      );
    }
    return k === 'pdf' && r.fields.pdf === 'saved' && r.path ? (
      <Link to={withFrom(r.path, position)} aria-label={'Open filing PDF for ' + r.title}>
        Open
      </Link>
    ) : (
      value(k, r.fields[k] ?? null)
    );
  }
  function source(r: RecordRow) {
    return (
      <>
        <dl>
          {topic === 'elections' && rowName(topic, tab, r) !== r.title && (
            <div style={{ display: 'contents' }}>
              <dt>Election ID</dt>
              <dd>{r.title}</dd>
            </div>
          )}
          {Object.entries(r.fields)
            .filter(
              ([k]) =>
                !columns.includes(k) &&
                !['payer', 'payee_as_filed'].includes(k) &&
                (tab !== 'individuals' ||
                  ['records', 'recipient_registrations', 'rows_without_registration'].includes(k)),
            )
            .map(([k, v]) => (
              <div key={k} style={{ display: 'contents' }}>
                <dt>{label(k)}</dt>
                <dd>{value(k, v)}</dd>
              </div>
            ))}
        </dl>
        {r.citations.map((c, i) => (
          <p key={i}>
            <strong>{c.source}</strong>
            {c.locator && <> · {c.locator}</>}
            {c.retrieved_at && <> · Retrieved {formatDay(c.retrieved_at.slice(0, 10))}</>}
            {publicCopyHref(c.approved_copy_url, c.pdf_page) && (
              <Link to={withFrom(publicCopyHref(c.approved_copy_url, c.pdf_page)!, position)}>
                Open public copy
              </Link>
            )}
            {c.document_id && (
              <>
                {' '}
                ·{' '}
                <Link
                  to={withFrom(
                    hrefFor(
                      'source-document',
                      { id: c.document_id },
                      {
                        page: String(c.pdf_page ?? 1),
                        version: c.source_version ?? '',
                      },
                    ),
                    position,
                  )}
                >
                  Open original{c.pdf_page ? ' · page ' + c.pdf_page : ''}
                </Link>
              </>
            )}
            {c.source_url?.startsWith('https://') && (
              <>
                {' '}
                ·{' '}
                <a href={c.source_url} target="_blank" rel="noreferrer">
                  {citationAction(c, 'Publisher’s source')}
                </a>
              </>
            )}
          </p>
        ))}
        {r.qualifications.map((g) => (
          <p key={g}>{g}</p>
        ))}
      </>
    );
  }

  function selectPage(visibleLabel: boolean, page = items) {
    const records = page.filter(reportableRow);
    if (!records.length) return null;
    return (
      <label className="inv-research-pick">
        <input
          type="checkbox"
          aria-label="Select all on this page"
          checked={records.every((r) => selected.has(r.id))}
          ref={(el) => {
            if (el)
              el.indeterminate =
                records.some((r) => selected.has(r.id)) &&
                !records.every((r) => selected.has(r.id));
          }}
          onChange={(e) => pick(records, e.target.checked)}
        />
        {visibleLabel && 'Select all on this page'}
      </label>
    );
  }
  if (
    topic === 'elections' &&
    ['races-and-candidates', 'results'].includes(tab) &&
    items.every((row) => row.candidates !== undefined)
  ) {
    function candidateRow(row: RecordRow, candidate: RaceCandidate) {
      return {
        ...row,
        id: candidate.selection_id!,
        title: candidate.name + ' · ' + row.title,
      };
    }
    const pageChoices = items.flatMap((row) => {
      const candidates = row.candidates?.filter((c) => c.selection_id) ?? [];
      return candidates.length ? candidates.map((c) => candidateRow(row, c)) : [row];
    });
    return (
      <div className="inv-race-groups">
        {canUseWorkspace && selectPage(true, pageChoices)}
        {items.map((row) => (
          <section className="inv-race-group" key={row.id}>
            <div className="inv-race-heading">
              {canUseWorkspace &&
                (selected.has(row.id) || !row.candidates?.some((c) => c.selection_id)) &&
                selectionBox(row)}
              <h3>
                {row.title}
                {typeof row.fields.election_date === 'string' && (
                  <> · {formatDay(row.fields.election_date)}</>
                )}
              </h3>
              {row.path && <Link to={withFrom(row.path, position)}>Money by race</Link>}
            </div>
            <RaceCandidateRows
              candidates={row.candidates ?? []}
              results={tab === 'results'}
              selectCandidate={
                canUseWorkspace && row.candidates?.some((c) => c.selection_id)
                  ? (candidate) =>
                      candidate.selection_id && selectionBox(candidateRow(row, candidate))
                  : undefined
              }
              mobile={mobile}
              year={String(row.fields.election_date ?? '').slice(0, 4)}
              position={position}
            />
            <details>
              <summary>
                View source
                <span className="f-visually-hidden"> for {row.title}</span>
              </summary>
              {source(row)}
            </details>
          </section>
        ))}
      </div>
    );
  }
  if (mobile)
    return (
      <ul className="inv-records">
        {items.map((r) => (
          <li className="inv-record" key={r.id}>
            <div className="inv-mobile-record-title">
              <h3>{identity(r)}</h3>
              {canUseWorkspace && selectionBox(r)}
            </div>
            {billAvailability(r)}
            <dl>
              {columns.map((k) => (
                <div key={k} style={{ display: 'contents' }}>
                  <dt>{columnLabel(k)}</dt>
                  <dd>{fact(r, k)}</dd>
                </div>
              ))}
            </dl>
            {tab === 'all-filings' ? (
              filingSource(r)
            ) : (
              <details>
                <summary>
                  View source
                  <span className="f-visually-hidden"> for {r.title}</span>
                </summary>
                {source(r)}
              </details>
            )}
          </li>
        ))}
      </ul>
    );
  return (
    <div className="inv-table-wrap" role="region" aria-label="Research results" tabIndex={0}>
      <table className={tab === 'individuals' ? 'inv-research-individuals' : undefined}>
        <thead>
          <tr>
            {canUseWorkspace && (
              <th scope="col" className="inv-research-select-cell">
                {selectPage(false)}
              </th>
            )}
            <th scope="col">{heading}</th>
            {columns.map((k) => (
              <th key={k} scope="col" className={figure(k) ? 'inv-figure' : undefined}>
                {columnLabel(k)}
              </th>
            ))}
            <th scope="col">Source</th>
          </tr>
        </thead>
        <tbody>
          {items.map((r) => (
            <Fragment key={r.id}>
              <tr>
                {canUseWorkspace && <td className="inv-research-select-cell">{selectionBox(r)}</td>}
                <th scope="row">
                  {identity(r)}
                  {billAvailability(r)}
                </th>
                {columns.map((k) => (
                  <td key={k} className={figure(k) ? 'inv-figure' : undefined}>
                    {fact(r, k)}
                  </td>
                ))}
                <td>
                  {tab === 'all-filings' ? (
                    filingSource(r)
                  ) : (
                    <button
                      className="f-btn f-btn-secondary f-btn-small"
                      aria-label={'View source for ' + r.title}
                      aria-expanded={opened === r.id}
                      onClick={() => setOpen(opened === r.id ? null : r.id)}
                    >
                      View source
                    </button>
                  )}
                </td>
              </tr>
              {opened === r.id && (
                <tr>
                  <td colSpan={columns.length + (canUseWorkspace ? 3 : 2)}>{source(r)}</td>
                </tr>
              )}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ResearchFilters({
  state,
  topic,
  tab,
  update,
  defaultYear,
}: {
  state: typeof defaults;
  topic: string;
  tab: string;
  update: (v: Partial<typeof defaults>) => void;
  defaultYear: unknown;
}) {
  const media = topic === 'media-buys';
  // A missing FCC year means latest. Only the explicit All years choice removes that limit.
  const [year, setYear] = useState<string | null>(
    state.year || (media && state.all_years !== 'true' ? null : ''),
  );
  const [payer, setPayer] = useState(state.payer);
  const [kind, setKind] = useState(state.account_type);
  const [doc, setDoc] = useState(state.doctype);
  const [pdf, setPdf] = useState(!!state.pdf_only);
  const [chamber, setChamber] = useState(state.chamber);
  const chamberFilter = topic === 'bills' && ['bills', 'authors'].includes(tab);
  return (
    <form
      className="inv-controls"
      onSubmit={(e) => {
        e.preventDefault();
        update({
          year: year ?? '',
          all_years: media && year === '' ? 'true' : '',
          payer,
          account_type: kind,
          doctype: doc,
          pdf_only: pdf ? 'true' : '',
          ...(chamberFilter ? { chamber } : {}),
        });
      }}
    >
      <label>
        {topic === 'media-buys' ? 'File year' : 'Year'}
        <input
          type="number"
          min={1900}
          max={2100}
          placeholder={year === null ? String(defaultYear ?? 'Latest year') : 'All years'}
          className="inv-year-field"
          value={year ?? ''}
          onChange={(e) => setYear(e.target.value)}
        />
      </label>
      <button
        type="button"
        className="f-btn f-btn-secondary"
        aria-pressed={year === ''}
        onClick={() => setYear('')}
      >
        All years
      </button>
      {chamberFilter && (
        <label>
          Chamber
          <select value={chamber} onChange={(e) => setChamber(e.target.value)}>
            <option value="">All</option>
            <option value="house">House</option>
            <option value="senate">Senate</option>
          </select>
        </label>
      )}
      {['expenditures', 'payments'].includes(tab) && (
        <label>
          Payer registration
          <input maxLength={30} value={payer} onChange={(e) => setPayer(e.target.value)} />
        </label>
      )}
      {tab === 'committees-and-pacs' && (
        <label>
          Account type
          <select value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="">All account types</option>
            <option value="candidate_committee">Candidate committees</option>
            <option value="political_committee_or_fund">Political committees and funds</option>
            <option value="party_unit">Party units</option>
          </select>
        </label>
      )}
      {tab === 'all-filings' && (
        <>
          <label>
            Document type
            <select value={doc} onChange={(e) => setDoc(e.target.value)}>
              <option value="all">All types</option>
              <option value="orders">Orders and contracts</option>
            </select>
          </label>
          <label>
            <input type="checkbox" checked={pdf} onChange={(e) => setPdf(e.target.checked)} />
            Has filing PDF
          </label>
        </>
      )}
      <button className="f-btn f-btn-secondary">Apply filters</button>
    </form>
  );
}
