import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

import { apiPath, clearReadCache, useRead } from '../api/read';
import type { Category } from '../investigation/dashboardMatches';
import { CategoryResults } from '../investigation/CategoryResults';
import { useInvestigationMatches } from '../investigation/useInvestigationMatches';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
const session = vi.hoisted(() => ({
  apiBaseUrl: 'https://api.test',
  accessToken: 'one',
  userId: 'one',
}));
vi.mock('../auth/session', () => ({ useResearchSession: () => session }));
let container: HTMLDivElement, root: Root;
let complete: boolean | undefined;
let suggestionState: string;
let paths: string[];
let fullGroups: object[] | undefined;
const records = [1, 2].map((id) => ({
  kind: 'committee',
  name: 'Repinski committee',
  registration_number: String(id),
}));
const response = (data: unknown) => new Response(JSON.stringify({ data }));
function Inline() {
  const { rows } = useInvestigationMatches('Repinski', true);
  return <p>{rows.filter((r) => r.category === 'Committee').length} suggestions</p>;
}
async function warm() {
  await act(async () => root.render(<Inline />));
  expect(container.textContent).toContain('2 suggestions');
}
async function submit(q = 'Repinski', category: Category = 'Committee') {
  await act(async () =>
    root.render(
      <CategoryResults q={q} category={category} onClear={() => {}} position="/investigate" />,
    ),
  );
}
const fullReads = () => paths.filter((path) => path.includes('/name-search?'));
beforeEach(() => {
  clearReadCache();
  complete = true;
  suggestionState = 'reported';
  paths = [];
  fullGroups = undefined;
  session.accessToken = 'one';
  session.userId = 'one';
  container = document.createElement('div');
  root = createRoot(container);
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      paths.push(url);
      if (url.includes('/suggestions?'))
        return response({
          q: 'Repinski',
          request_id: 'dashboard',
          bills: [],
          money: {
            state: 'reported',
            groups: [
              {
                kind: 'committees',
                state: suggestionState,
                complete,
                results: records,
              },
            ],
          },
        });
      if (url.includes('/role-records?')) return response({ findings: [] });
      if (url.includes('/name-search?'))
        return response({
          state: 'reported',
          groups: fullGroups ?? [
            {
              kind: 'committees',
              state: 'reported',
              results: [
                ...records,
                {
                  kind: 'committee',
                  name: 'Full search registration',
                  registration_number: '3',
                },
              ],
            },
          ],
        });
      throw Error(url);
    }),
  );
});
afterEach(async () => {
  await act(async () => root.unmount());
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it('opens both verified registrations immediately from the Dashboard without a second name search', async () => {
  await warm();
  await submit();
  expect(fullReads()).toEqual([]);
  expect(container.querySelector('h1')?.textContent).toBe('“Repinski” matches 2 committee records');
  expect([...container.querySelectorAll('li a')].map((a) => a.getAttribute('href'))).toEqual([
    '/money/committees/1?from=%2Finvestigate',
    '/money/committees/2?from=%2Finvestigate',
  ]);
});

it.each(['direct', 'truncated', 'legacy', 'expired', 'account', 'query', 'cleared'])(
  'uses a full read for %s, with no extra suggestion calls during navigation',
  async (condition) => {
    if (condition === 'legacy') complete = undefined;
    if (condition === 'truncated') complete = false;
    if (condition !== 'direct') await warm();
    const previous = paths.length;
    if (condition === 'account') Object.assign(session, { accessToken: 'two', userId: 'two' });
    if (condition === 'cleared') clearReadCache();
    if (condition === 'expired') {
      vi.spyOn(Date, 'now').mockReturnValue(Date.now() + 61_000);
    }
    await submit(condition === 'query' ? 'Other' : 'Repinski');
    expect(paths.slice(previous)).toEqual(fullReads());
    expect(new URL(fullReads()[0]).searchParams.get('group')).toBe('committees');
    expect(fullReads()).toHaveLength(1);
    expect(container.textContent).toContain('Full search registration');
  },
);

it('keeps a newer full answer when a different scoped search of the same name has since read it', async () => {
  await warm();
  function FullSearch() {
    const read = useRead(apiPath(['finance', 'name-search'], { q: 'Repinski', limit: 50 }));
    return <p>{read.data ? 'ready' : 'loading'}</p>;
  }
  await act(async () => root.render(<FullSearch />));
  expect(container.textContent).toBe('ready');
  await submit();
  expect(fullReads()).toHaveLength(1);
  expect(container.textContent).toContain('Full search registration');
});

it('falls back if a different category needs source groups absent from the suggestions', async () => {
  await warm();
  await submit('Repinski', 'Lobbyist');
  expect(fullReads()).toHaveLength(1);
  expect(container.textContent).not.toContain('Repinski committee');
});

it('keeps every scoped payee from each source when the full read returns over 50 distinct names', async () => {
  const paymentGroup = (kind: string, count: number) => ({
    kind,
    state: 'reported',
    has_more: false,
    results: Array.from({ length: count }, (_, n) => ({
      kind: 'payment_name',
      role: 'vendor',
      name: `${kind} ${n}`,
    })),
  });
  fullGroups = [paymentGroup('got_paid', 50), paymentGroup('got_paid_independent', 5)];
  await submit('Test', 'Vendor or service');
  expect(container.querySelectorAll('li')).toHaveLength(55);
  expect(container.textContent).toContain('matches 55 vendor or service records');
});
