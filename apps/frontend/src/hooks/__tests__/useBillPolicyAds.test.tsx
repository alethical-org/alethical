// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

import type { BillPolicyAds } from '../../lib/policyAds';

const mocks = vi.hoisted(() => ({ getBillPolicyAds: vi.fn() }));
vi.mock('../../data/policyAds', () => ({
  getBillPolicyAds: mocks.getBillPolicyAds,
  getPlacementRecord: vi.fn(),
}));

import { useBillPolicyAds } from '../usePolicyAds';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const list = (...numbers: number[]): BillPolicyAds =>
  ({
    bill_key: '94-2026-HF1',
    support: numbers.map((placement_number) => ({ placement_number })),
    oppose: [],
    written_positions: [],
  }) as unknown as BillPolicyAds;

/** Every list each drawing held, render by render. */
const seen: Record<string, Array<number[] | null>> = {};
function Drawing({ name }: { name: string }) {
  const query = useBillPolicyAds('94-2026-HF1');
  (seen[name] ??= []).push(query.data ? query.data.support.map((ad) => ad.placement_number) : null);
  return null;
}

let mount: HTMLDivElement;
let root: Root;
let client: QueryClient;
beforeEach(() => {
  for (const name of Object.keys(seen)) delete seen[name];
  mocks.getBillPolicyAds.mockReset();
  client = new QueryClient();
  mount = document.createElement('div');
  document.body.append(mount);
  root = createRoot(mount);
});
afterEach(() => {
  act(() => root.unmount());
  mount.remove();
  client.clear();
});

/** Let replies and the query cache's batched updates reach the drawings. */
const settle = () => act(() => new Promise((resolve) => setTimeout(resolve, 10)));

const draw = (names: string[]) =>
  act(() =>
    root.render(
      <QueryClientProvider client={client}>
        {names.map((name) => (
          <Drawing key={name} name={name} />
        ))}
      </QueryClientProvider>,
    ),
  );

it('a bill drawn again, while the earlier drawing is still in place, never shows its list', async () => {
  let answer!: (ads: BillPolicyAds) => void;
  mocks.getBillPolicyAds
    .mockResolvedValueOnce(list(1, 2, 3))
    .mockImplementationOnce(() => new Promise<BillPolicyAds>((resolve) => (answer = resolve)));

  // First visit: the list arrives in 1 order.
  await draw(['first']);
  await settle();
  expect(seen.first.at(-1)).toEqual([1, 2, 3]);

  // Home keeps the bill drawn underneath; Back draws it again and reads anew.
  await draw(['first', 'return']);
  expect(mocks.getBillPolicyAds).toHaveBeenCalledTimes(2);
  expect(seen.return.length).toBeGreaterThan(0);
  expect(seen.return).toEqual(seen.return.map(() => null));

  // Only this visit's own reply, in its own order, is ever shown.
  await draw(['return']);
  answer(list(3, 1, 2));
  await settle();
  expect(seen.return.filter(Boolean)).toEqual([[3, 1, 2]]);
});

it('a drawing keeps its own list without reading again', async () => {
  mocks.getBillPolicyAds.mockResolvedValue(list(2, 1));
  await draw(['only']);
  await settle();
  await draw(['only']);
  expect(mocks.getBillPolicyAds).toHaveBeenCalledTimes(1);
  expect(seen.only.at(-1)).toEqual([2, 1]);
});
