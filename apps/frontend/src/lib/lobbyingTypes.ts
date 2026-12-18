/** The public lobbying responses keep the Board's fields and separate source dates. */
export type LobbyingState = 'reported' | 'not_reported' | 'unavailable';
export type LobbyingIdentifier = string | number;
export interface LobbyingListOptions {
  q?: string;
  page?: number;
  year?: number;
  sort?: LobbyingDonationSort | LobbyingSpendingSort;
}

export type LobbyingSpendingSort = 'name' | 'spending_desc' | 'spending_asc';
export function lobbyingSpendingSort(value: unknown): LobbyingSpendingSort {
  return value === 'spending_desc' || value === 'spending_asc' ? value : 'name';
}

export type LobbyingDonationSort = 'name' | 'donations_desc' | 'donations_asc' | 'documented';

// Omit only this sort from public links. The API always receives the exact
// choice so existing bookmarks for verified totals retain their meaning.
export const LOBBYING_DEFAULT_DONATION_SORT: LobbyingDonationSort = 'documented';

export function lobbyingDonationSort(value: unknown): LobbyingDonationSort {
  return value === 'name' ||
    value === 'donations_desc' ||
    value === 'donations_asc' ||
    value === 'documented'
    ? value
    : LOBBYING_DEFAULT_DONATION_SORT;
}

const calendar = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/Chicago',
  year: 'numeric',
});

function reportingYear(value: unknown, first: number): number | undefined {
  if (typeof value !== 'number' && (typeof value !== 'string' || !/^\d{4}$/.test(value)))
    return undefined;
  const year = Number(value);
  return Number.isInteger(year) && year >= first && year <= Number(calendar.format(new Date()))
    ? year
    : undefined;
}

export function lobbyingRecordDonationYear(value: unknown): number | undefined {
  return reportingYear(value, 2015);
}

export const lobbyingDonationYear = lobbyingRecordDonationYear;

export function lobbyingSpendingYear(value: unknown): number | undefined {
  return reportingYear(value, 2009);
}

/** A shared address can outlive a control option. Never echo arbitrary URL text. */
export function lobbyingFilterNotice(
  kind: 'principals' | 'lobbyists',
  params: { year?: string; sort?: string },
): string | null {
  const people = kind === 'lobbyists';
  const year = people ? lobbyingDonationYear(params.year) : lobbyingSpendingYear(params.year);
  const sort = people ? lobbyingDonationSort(params.sort) : lobbyingSpendingSort(params.sort);
  const notes: string[] = [];
  if (params.year && params.year !== 'all' && !year) {
    const requested = /^\d{4}$/.test(params.year) ? params.year : 'The requested year';
    notes.push(`${requested} is unavailable. Showing All years.`);
  }
  if (params.sort && params.sort !== sort) {
    notes.push(`That order is unavailable. Using ${people ? 'Largest recorded' : 'Name A–Z'}.`);
  }
  return notes.join(' ') || null;
}

// A recognized year can still be outside the published reports. Retain it
// rather than silently putting other years' amounts under the requested label.
export function lobbyingCoverageNotice(
  kind: 'principals' | 'lobbyists',
  year?: number | null,
  years?: readonly number[],
): string | null {
  if (!year || !years?.length || years.includes(year)) return null;
  const records = kind === 'principals' ? 'spending reports' : 'contribution records';
  return `The published file has no ${records} for ${year}.`;
}

export const LOBBYING_PAGE_SIZE = 50;

export function lobbyingListOptions({ q = '', page = 1 }: LobbyingListOptions = {}) {
  return { q: q.trim(), page: Number.isSafeInteger(page) && page > 0 ? page : 1 };
}

export const lobbyingSummaryQueryKey = () => ['lobbying-summary'] as const;
export const lobbyingPrincipalQueryKey = (id: LobbyingIdentifier | null | undefined) =>
  ['lobbying-principal', String(id ?? '')] as const;
export const lobbyingLobbyistQueryKey = (id: LobbyingIdentifier | null | undefined) =>
  ['lobbying-lobbyist', String(id ?? '')] as const;
export function lobbyingPrincipalsQueryKey(options: LobbyingListOptions = {}) {
  const { q, page } = lobbyingListOptions(options);
  return [
    'lobbying-principals',
    q,
    page,
    lobbyingSpendingYear(options.year) ?? null,
    lobbyingSpendingSort(options.sort),
  ] as const;
}
export function lobbyingLobbyistsQueryKey(options: LobbyingListOptions = {}) {
  const { q, page } = lobbyingListOptions(options);
  return [
    'lobbying-lobbyists',
    q,
    page,
    lobbyingDonationYear(options.year) ?? null,
    lobbyingDonationSort(options.sort),
  ] as const;
}

export interface LobbyingSourceStamp {
  release_id: string | null;
  copied_at: string | null;
  sources: { expenditures: string | null; lobbyists: string | null };
}

export interface LobbyingSummary extends LobbyingSourceStamp {
  state: 'reported' | 'unavailable';
  registered_lobbyists: number | null;
  principals_reporting: number | null;
  latest_reported_year: number | null;
  first_year: number | null;
  last_year: number | null;
}

export interface LobbyingSpendingRow {
  year: number | null;
  record_number: number;
  puc_lobbying_amount: string | null;
  legislative_lobbying_amount: string | null;
  administrative_lobbying_amount: string | null;
  mgu_lobbying_amount: string | null;
  general_lobbying_amount: string | null;
  total_spent: string | null;
}

export interface LobbyingPrincipalLobbyist {
  registration_number: string;
  name: string;
  formatted_name: string;
  principal_name_as_listed: string;
  principal_name_differs: boolean;
}

export interface LobbyingPrincipal extends LobbyingSourceStamp {
  entity_id: number;
  state: 'reported' | 'no_spending_rows' | 'unavailable';
  name: string | null;
  /** This principal's latest year with any reported amount, including a real zero. */
  latest_reported_year: number | null;
  /** The entire spending file's latest year with any reported amount. */
  source_latest_year: number | null;
  spending: {
    state: 'reported' | 'no_spending_rows' | 'unavailable';
    all_years?: { spending: string | null; reported_years: number; available_years: number };
    rows: LobbyingSpendingRow[];
  };
  lobbyists: { state: LobbyingState; total: number | null; rows: LobbyingPrincipalLobbyist[] };
}

export interface LobbyingAssociation {
  entity_id: number;
  name: string;
  spending_name: string | null;
  position: number;
  linkable: boolean;
  state: 'reported' | 'no_spending_rows';
}

export interface LobbyingContributionPayment {
  excluded_date?: boolean | null;
  identity_basis?: 'official_report' | 'source_registration_number';
  record_number: number;
  contributor_name: string | null;
  employer: string | null;
  amount: string | null;
  received_on: string | null;
  in_kind: string | null;
  in_kind_description: string | null;
}

export interface LobbyingGiving {
  contribution_status?: string;
  contributions?: string | null;
  partial_contributions?: string | null;
  recipient_count?: number | null;
}
export interface LobbyingContributionCommittee extends LobbyingGiving {
  registered_office?: string | null;
  registered_district?: string | null;
  registration_number: string | null;
  name: string | null;
  kind: string | null;
  recipient_type: string | null;
  linkable: boolean;
  payment_count: number;
  payments: LobbyingContributionPayment[];
}

export interface LobbyingContributionYear extends LobbyingGiving {
  year: number | null;
  payment_count: number | null;
  committee_count: number | null;
  committees: LobbyingContributionCommittee[];
}

export interface LobbyingContributions {
  all_years?: LobbyingGiving;
  current_year?: number;
  missing_matches?: boolean;
  state: LobbyingState;
  payment_count: number | null;
  committee_count: number | null;
  /** Campaign contributions have their own source and date, not the lobbying pair's. */
  release_id: string | null;
  copied_at: string | null;
  source_url: string | null;
  years: LobbyingContributionYear[];
}

export interface LobbyingLobbyist extends LobbyingSourceStamp {
  registration_number: string;
  state: 'reported' | 'not_registered_today' | 'unavailable';
  name: string | null;
  formatted_name: string | null;
  /** Absent when no pair is held; otherwise the entire spending file's latest year. */
  latest_reported_year?: number | null;
  principals: {
    state: 'reported' | 'not_registered_today' | 'unavailable';
    total: number | null;
    rows: LobbyingAssociation[];
  };
  contributions: LobbyingContributions;
}

export interface LobbyingListPage extends LobbyingSourceStamp {
  scope?: 'all' | 'filing';
  state: LobbyingState;
  limit: number;
  offset: number;
  q: string;
  matched_on:
    'substring_of_the_filed_name' | 'words_in_the_filed_name' | 'name_or_registration_number';
  total: number | null;
  has_more: boolean;
}

export interface LobbyingPrincipalListRow {
  total_spent?: string | null;
  spending_state?: 'reported' | 'not_reported' | 'ambiguous';
  reported_years?: number;
  /** Distinct current registered spellings sharing this official entity ID. */
  registered_names?: string[];
  entity_id: number;
  name: string;
  state: 'reported' | 'no_spending_rows';
  linkable: boolean;
  latest_reported_year: number | null;
}

export interface LobbyingPrincipalsPage extends LobbyingListPage {
  years?: number[];
  year?: number | null;
  sort?: LobbyingSpendingSort;
  /** The entire spending file's latest year; each row also carries its own year. */
  latest_reported_year: number | null;
  principals: LobbyingPrincipalListRow[];
}

export interface LobbyingLobbyistListRow {
  registration_number: string;
  name: string;
  formatted_name: string;
  principal_count: number;
  recipient_count?: number | null;
  partial_contributions?: string | null;
  donation_amount?: string | null;
  donation_state?: 'reported' | 'no_records' | 'unavailable';
}

export interface LobbyingLobbyistsPage extends LobbyingListPage {
  lobbyists: LobbyingLobbyistListRow[];
  sort?: LobbyingDonationSort;
  requested_year?: number | null;
  donations?: LobbyingDirectoryDonations;
}

export interface LobbyingDirectoryDonations {
  current_year?: number;
  state: 'reported' | 'unavailable';
  year: number | null;
  available_years: number[];
  release_id: string | null;
  copied_at: string | null;
  source_url: string | null;
  eligible_count: number | null;
  partial_count?: number | null;
}
