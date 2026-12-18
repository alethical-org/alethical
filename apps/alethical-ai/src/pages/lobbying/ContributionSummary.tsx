import { formatMoney } from '../../ui/money';

export type ContributionSummary = {
  contributions?: string | null;
  partial_contributions?: string | null;
  contribution_status?: string;
  recipient_count?: number | null;
};

// Only the server can decide which payments reconcile. A subtotal never
// enters the verified ranking. Largest recorded compares the displayed amounts.
export function contributionLabel(summary: ContributionSummary) {
  const total = formatMoney(summary.contributions);
  if (total != null) return total;
  const partial = formatMoney(summary.partial_contributions);
  if (partial != null) return partial + ' · Partial';
  switch (summary.contribution_status) {
    case 'no_verified_account':
      return 'No verified account';
    case 'no_matching_records':
      return 'No matching records';
    case 'incomplete':
      return 'Total unverified';
    default:
      return 'Amount unavailable';
  }
}

export function recipientCount(count: number | null | undefined) {
  return count == null
    ? null
    : count.toLocaleString('en-US') + (count === 1 ? ' recipient' : ' recipients');
}
