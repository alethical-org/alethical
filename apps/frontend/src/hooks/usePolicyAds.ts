import { useQuery } from '@tanstack/react-query';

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

export function useBillPolicyAds(billId: string | null | undefined) {
  return useQuery({
    queryKey: ['policy-ads', 'bill', billId],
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
