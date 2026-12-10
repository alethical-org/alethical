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

const counted = new Set<string>();
let pageView = 0;
const pageViewListeners = new Set<() => void>();

/**
 * A reader arrived at a page that counts ads, so a new page view begins: each
 * paid ad there may count as shown, and as opened, once more. Pages call this
 * when they gain focus (usePageView), never by comparing addresses, so the same
 * bill reached again after another page counts again, while a switch between
 * the bill page's own views does not.
 */
export function beginPageView(): void {
  counted.clear();
  pageView += 1;
  pageViewListeners.forEach((listener) => listener());
}

/** The current page view's number, for cards that must look again on a new one. */
export const pageViews = {
  current: () => pageView,
  subscribe(listener: () => void) {
    pageViewListeners.add(listener);
    return () => {
      pageViewListeners.delete(listener);
    };
  },
};

/** Report each paid ad as shown, and as opened, at most once per page view. */
export function countPlacementOnce(
  number: number,
  kind: 'shown' | 'opened',
  report: (number: number, kind: 'shown' | 'opened') => void = reportPlacementCount,
): void {
  const key = `${number}:${kind}`;
  if (counted.has(key)) return;
  counted.add(key);
  report(number, kind);
}
