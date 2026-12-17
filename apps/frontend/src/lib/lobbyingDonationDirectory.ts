import { formatMoney } from './moneyFormat';
import type {
  LobbyingLobbyistListRow,
  LobbyingGiving,
  LobbyingContributionCommittee,
  LobbyingPrincipalListRow,
  LobbyingPrincipal,
} from './lobbyingTypes';

export const LOBBYING_DONATION_SORTS = [
  { value: 'name', label: 'Name A–Z' },
  { value: 'donations_desc', label: 'Most contributed' },
  { value: 'donations_asc', label: 'Least contributed' },
  { value: 'documented', label: 'Most documented' },
] as const;

export type LobbyingDonationAmountParts =
  | { figure: string; tail: string; message?: undefined }
  | { figure?: undefined; tail?: undefined; message: string };

/**
 * The row amount as its own dollar figure and quieter tail, so a directory row can
 * set the two in different weights without losing the space between them, and a
 * plain-text surface can join them back into one string.
 */
export function lobbyingDonationAmountParts(
  row: LobbyingLobbyistListRow,
  year?: number | null,
): LobbyingDonationAmountParts {
  const figure = row.donation_state === 'reported' ? formatMoney(row.donation_amount) : null;
  if (figure) return { figure, tail: year == null ? '· All years' : `recorded in ${year}` };
  const partial = formatMoney(row.partial_contributions);
  if (partial) return { figure: partial, tail: '· Partial' };
  return {
    message:
      row.donation_state === 'no_records' ? 'No matching donation records' : 'Amount unavailable',
  };
}

export function lobbyingDonationAmountLabel(row: LobbyingLobbyistListRow, year?: number | null) {
  const parts = lobbyingDonationAmountParts(row, year);
  return parts.figure ? `${parts.figure} ${parts.tail}` : parts.message;
}

export function lobbyingCampaignFileDate(date: string): string {
  return `Campaign contribution file copied ${date}`;
}

/**
 * Counts the whole name search, not the visible numbered page, so it follows both
 * controls. A search that matches one lobbyist still prints it, because the reader
 * cannot otherwise tell a missing amount from one we chose not to show.
 */
export function lobbyingEligibleAmountLine(
  count: number,
  total: number,
  year: number | null,
  partial?: number | null,
): string {
  if (partial != null) {
    const numbers = (value: number) => value.toLocaleString('en-US');
    return `${year ?? 'All years'} · ${numbers(count + partial)} of ${numbers(total)} with amounts · ${numbers(count)} verified · ${numbers(partial)} partial`;
  }
  const noun = total === 1 ? 'lobbyist' : 'lobbyists';
  return `${year ?? 'All years · Verified'} campaign contribution amounts are available for ${count.toLocaleString('en-US')} of the ${total.toLocaleString('en-US')} ${noun} in these results`;
}

export const LOBBYING_DONATION_AMOUNTS_UNAVAILABLE =
  'Donation amounts are unavailable. You can still browse lobbyists by name.';
export const LOBBYING_DONATION_AMOUNT_NOTE =
  'Most contributed and Least contributed rank verified totals. Most documented also includes partial amounts from available records.';
export const LOBBYING_DONATION_SCOPE_NOTE =
  'Client counts reflect the lobbyist list on the copy date. Personal campaign contributions include gifts to candidates, parties and political funds, including donated goods or services. Client lobbying spending is separate. No matching records does not mean no giving.';
export const LOBBYING_DONATION_METHOD_NOTE =
  'We check matching records against the receiving committees’ official reports. If some records cannot be confirmed we show a partial amount when possible. A filing year can cover only part of the year.';

export function recipientCount(value: number | null | undefined) {
  return value == null
    ? null
    : `${value.toLocaleString('en-US')} ${value === 1 ? 'recipient' : 'recipients'}`;
}
export function givingLabel(giving: LobbyingGiving) {
  const figure = formatMoney(giving.contributions);
  if (figure) return figure;
  const partial = formatMoney(giving.partial_contributions);
  return partial ? `${partial} · Partial` : 'Amount unavailable';
}

export function allSpendingLabel(data: LobbyingPrincipal, year?: number) {
  const summary = data.spending.all_years;
  if (year || !summary || data.spending.state !== 'reported') return null;
  const value = formatMoney(summary.spending);
  return value
    ? `All years · ${value} · ${summary.reported_years} of ${summary.available_years} years with totals`
    : 'All years · Total unavailable';
}

export function spendingLabel(
  row: LobbyingPrincipalListRow,
  year: number | null | undefined,
  count: number,
) {
  if (!row.spending_state) return null;
  const value = row.spending_state === 'reported' ? formatMoney(row.total_spent) : null;
  if (!value)
    return row.spending_state !== 'not_reported'
      ? 'Total unavailable'
      : `Not reported${year ? ' in ' + year : ''}`;
  const period =
    year ??
    (count && row.reported_years != null ? `${row.reported_years} of ${count} years` : 'All years');
  return `${value} · ${period}`;
}

export const LOBBYING_DONATION_SOURCE_LABEL = 'View the Board’s campaign contribution file';
export const LOBBYING_DONATION_EXPLANATION_LABEL = 'How these amounts are counted';
export const LOBBYING_DONATION_EXPLANATION_HIDE_LABEL = 'Hide how these amounts are counted';

export function committeeOffice(committee: LobbyingContributionCommittee) {
  return committee.registered_office
    ? [
        'Register',
        committee.registered_office,
        committee.registered_district ? `District ${committee.registered_district}` : null,
      ]
        .filter(Boolean)
        .join(' · ')
    : null;
}
