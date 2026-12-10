import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import { getBillPolicyAds, getPlacementRecord } from '../data/policyAds';

// Never cached: the server returns a fresh random order on each read so every
// qualifying ad gets equal terms, and a held copy would freeze 1 order.
const UNCACHED = {
  gcTime: 0,
  staleTime: 0,
  retry: false,
  refetchOnWindowFocus: false,
  refetchOnReconnect: false,
} as const;

// Each drawing of a bill's ads reads its own list and never shows another's. Going
// Home leaves the bill page drawn underneath, and Back draws it again: a shared
// list would show the earlier visit's ads, in its order, until the new read
// answers, so a card scrolled into view could be counted in another card's place.
let drawings = 0;

export function useBillPolicyAds(billId: string | null | undefined) {
  const [drawing] = useState(() => (drawings += 1));
  return useQuery({
    queryKey: ['policy-ads', 'bill', billId, drawing],
    queryFn: ({ signal }) => getBillPolicyAds(billId!, signal),
    enabled: Boolean(billId),
    ...UNCACHED,
  });
}

export function usePlacementRecord(number: number | null) {
  return useQuery({
    queryKey: ['policy-ads', 'placement', number],
    queryFn: ({ signal }) => getPlacementRecord(number!, signal),
    enabled: number !== null,
    ...UNCACHED,
  });
}
