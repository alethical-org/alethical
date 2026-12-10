import { publicApiPost, publicApiRequest } from './api';
import type { BillPolicyAds, PlacementRecord } from '../lib/policyAds';

/** Running ads for 1 bill, in the fresh order the server chose for this read. */
export async function getBillPolicyAds(
  billId: string,
  signal?: AbortSignal,
): Promise<BillPolicyAds> {
  const body = await publicApiRequest<{ data: BillPolicyAds }>(
    `/bills/${encodeURIComponent(billId)}/policy-ads`,
    signal,
    { cache: 'no-store' },
  );
  return body.data;
}

export async function getPlacementRecord(
  number: number,
  signal?: AbortSignal,
): Promise<PlacementRecord> {
  const body = await publicApiRequest<{ data: PlacementRecord }>(`/placements/${number}`, signal, {
    cache: 'no-store',
  });
  return body.data;
}

/** Fire and forget: a lost count never interrupts the reader. */
export function reportPlacementCount(number: number, kind: 'shown' | 'opened'): void {
  try {
    void publicApiPost(`/placements/${number}/counts`, { kind }).catch(() => {});
  } catch {
    // No API configured for this deployment.
  }
}

let countedPage = '';
const counted = new Set<string>();

/**
 * Report each paid ad as shown, and as opened, at most once per page view. A
 * switch between the bill page's own views keeps the same address and is not a
 * new page view; arriving at a page again is.
 */
export function countPlacementOnce(
  number: number,
  kind: 'shown' | 'opened',
  page: string = typeof window === 'undefined' ? '' : window.location.pathname,
  report: (number: number, kind: 'shown' | 'opened') => void = reportPlacementCount,
): void {
  if (page !== countedPage) {
    countedPage = page;
    counted.clear();
  }
  const key = `${number}:${kind}`;
  if (counted.has(key)) return;
  counted.add(key);
  report(number, kind);
}
