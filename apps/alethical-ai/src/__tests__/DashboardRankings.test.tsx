import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { clearReadCache } from '../api/read';
import {
  DashboardRankings,
  rankingBack,
  type RankingKind,
} from '../investigation/DashboardRankings';
import { navigate } from '../router';
import { InvestigationEntry } from '../investigation/answerRequest';
import { examples, rankingForQuestion } from '../investigation/dashboardMatches';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
vi.mock('../auth/session', () => ({
  useResearchSession: () => ({
    canEdit: false,
    canUseWorkspace: true,
    userId: 'account',
    accessToken: 'test',
    apiBaseUrl: 'https://api.example',
    retry: () => {},
  }),
}));
let host: HTMLElement, root: Root;
const entry = (kind: RankingKind) =>
  '/investigate?' +
  new URLSearchParams({ q: examples.find((q) => rankingForQuestion(q) === kind)!, from: '/home' });
const base = { source_version: 'filings-3', records: [], groups: [], total: 1 };
const makeRow = (key: string, label: string, amount = '77.55') => ({
  key,
  label,
  amounts: { total: amount },
  count: 1,
});
const makeGroup = (key: string, label: string, rows: unknown[], end = '2026-10-10') => ({
  key,
  label,
  rows,
  from_date: '2026-01-01',
  to_date: end,
  total: rows.length,
});
beforeEach(() => {
  clearReadCache();
  host = document.createElement('main');
  document.body.appendChild(host);
  root = createRoot(host);
});
afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  vi.unstubAllGlobals();
});
async function open(kind: RankingKind, read: (q: URLSearchParams) => unknown, path = entry(kind)) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const url = new URL(input);
      if (!url.pathname.includes('dashboard-rankings/'))
        return new Response(JSON.stringify({ data: [] }));
      expect(url.pathname.endsWith('/' + kind)).toBe(true);
      const out = read(url.searchParams);
      return out instanceof Response ? out : new Response(JSON.stringify({ data: out }));
    }),
  );
  await act(async () => {
    navigate(path);
    root.render(
      <InvestigationEntry>
        {(req) => (
          <DashboardRankings
            kind={kind}
            question={req.state.q}
            request={req.rankingRequest}
            restored={req.restored}
          />
        )}
      </InvestigationEntry>,
    );
  });
}
function byText<T extends HTMLElement>(selector: string, text: string) {
  const node = [...host.querySelectorAll<T>(selector)].find((e) => e.textContent === text);
  if (!node) throw Error('Missing ' + text);
  return node;
}
async function click(el: HTMLElement) {
  await act(async () => el.click());
}
it('keeps the two parties, periods and contributing rows distinct, down to the original source', async () => {
  const seen: URLSearchParams[] = [];
  await open('party-donors', (q) => {
    seen.push(q);
    if (!q.has('measure'))
      return {
        ...base,
        groups: [
          makeGroup('dfl', 'DFL', [makeRow('ada', 'Ada')]),
          makeGroup('republican', 'Republican', [makeRow('ada', 'Ada', '12.31')], '2026-08-01'),
        ],
      };
    return {
      ...base,
      title: 'Ada → Republican',
      to_date: '2026-08-01',
      records: [
        {
          id: 'rep-9',
          title: 'Ada → Republican',
          kind: 'contribution',
          fields: { date: '2026-06-11', amount: '12.31' },
          citations: [
            {
              source: 'Board',
              locator: 'Contribution download, record 9',
              source_url: 'https://example.org/filings',
              retrieved_at: '2026-10-11',
            },
          ],
          qualifications: [],
        },
      ],
    };
  });
  expect(host.querySelectorAll('table')).toHaveLength(2);
  expect(host.querySelectorAll('.rank-period')[0].textContent).toContain('Oct 10');
  expect(host.querySelectorAll('.rank-period')[1].textContent).toContain('Aug 1');
  const amount = byText('a', '$12');
  await click(amount);
  expect(Object.fromEntries(seen.at(-1)!)).toMatchObject({
    group: 'republican',
    key: 'ada',
    measure: 'total',
    version: 'filings-3',
  });
  expect(rankingBack(new URL(window.location.href))).toEqual({
    to: entry('party-donors'),
    name: 'Republican donors',
  });
  const evidence = byText('button', 'View download row');
  await click(evidence);
  const dialog = document.body.querySelector('[role=dialog]')!;
  expect(dialog.textContent).toContain('$12');
  expect(dialog.textContent).not.toContain('$12.31');
  const writeText = vi.fn().mockResolvedValue(undefined);
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } });
  await click(
    [...dialog.querySelectorAll('button')].find((b) => b.textContent === 'Copy citation')!,
  );
  expect(writeText).toHaveBeenCalledWith(expect.stringContaining('$12.31'));
  expect(dialog.textContent).toContain('Contribution download, record 9');
  expect(dialog.querySelector('a[href="https://example.org/filings"]')).toBeTruthy();
  await act(async () => document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })));
  expect(document.body.querySelector('[role=dialog]')).toBeNull();
  expect(document.activeElement).toBe(evidence);
  expect(host.querySelector('input[type=checkbox]')).toBeNull();
  await click(byText('button', 'Select for Report'));
  await click(host.querySelector('input[type=checkbox]')!);
  expect(host.textContent).toContain('1 selected');
  await click(byText('button', 'Clear'));
  expect((document.activeElement as HTMLInputElement).type).toBe('checkbox');
});
it('opens vendors from a House category name, and scopes each payment link to its category or vendor', async () => {
  const seen: URLSearchParams[] = [];
  await open('house-spending', (q) => {
    seen.push(q);
    return q.has('measure')
      ? { ...base, title: 'Print Co payments' }
      : {
          ...base,
          groups: q.has('key')
            ? [
                makeGroup('vendors:Printing', 'Printing vendors', [
                  makeRow('p1', 'Print Co', '40.12'),
                ]),
              ]
            : [
                makeGroup('categories', 'Expense categories', [
                  makeRow('Printing', 'Printing', '72.55'),
                ]),
              ],
        };
  });
  expect(new URL(byText<HTMLAnchorElement>('a', '$72').href).searchParams.get('rankMeasure')).toBe(
    'total',
  );
  await click(byText('a', 'Printing'));
  expect(seen.at(-1)!.has('measure')).toBe(false);
  expect(seen.at(-1)!.get('key')).toBe('Printing');
  await click(byText('a', '$40'));
  expect(Object.fromEntries(seen.at(-1)!)).toMatchObject({
    group: 'vendors:Printing',
    key: 'p1',
    measure: 'total',
    version: 'filings-3',
  });
  expect(rankingBack(new URL(window.location.href)).name).toBe('Printing vendors');
});
it('separates support, opposition and unknown direction, and recovers from a changed release', async () => {
  await open('outside-spending', (q) =>
    q.has('version')
      ? new Response(
          JSON.stringify({ type: 'https://api.alethical.com/problems/records-changed' }),
          { status: 409 },
        )
      : {
          ...base,
          groups: [
            makeGroup('outside', 'Outside groups', [
              {
                key: 'g',
                label: 'Group A',
                amounts: { support: '95', oppose: '10', unreported: '2' },
              },
            ]),
          ],
        },
  );
  expect(
    new URL(byText<HTMLAnchorElement>('a', 'Group A').href).searchParams.get('rankMeasure'),
  ).toBe('total');
  expect(new URL(byText<HTMLAnchorElement>('a', '$95').href).searchParams.get('rankMeasure')).toBe(
    'support',
  );
  expect(new URL(byText<HTMLAnchorElement>('a', '$2').href).searchParams.get('rankMeasure')).toBe(
    'unreported',
  );
  await click(byText('a', '$10'));
  expect(host.textContent).toContain('Newer filings are available');
  await click(byText('a', 'Open current results'));
  expect(window.location.search).not.toContain('rankVersion');
  expect(host.textContent).toContain('Group A');
});
it('lets the reader retry a failed lobbyist read and keeps unverified names separate', async () => {
  let fail = true;
  await open('lobbyist-donors', () =>
    fail
      ? new Response('{}', { status: 500 })
      : {
          ...base,
          groups: [
            makeGroup('lobbyists', 'Registered lobbyists', [makeRow('a', 'Verified lobbyist')]),
            {
              key: 'unverified',
              label: 'Unverified',
              rows: [
                {
                  key: 'b',
                  label: 'Similar name',
                  amounts: { total: null },
                  note: 'Identity not verified',
                },
              ],
            },
          ],
        },
  );
  expect(host.querySelector('[role=alert]')).toBeTruthy();
  fail = false;
  await click(byText('button', 'Try again'));
  expect(host.textContent).toContain('Identity not verified');
  expect(host.querySelectorAll('table')).toHaveLength(2);
  expect(host.querySelectorAll('td.rank-number a')).toHaveLength(1);
});

it('keeps zero spend with evidence distinct from a direction with no rows and pins paged summaries', async () => {
  let last = new URLSearchParams();
  await open('outside-spending', (q) => {
    last = q;
    return {
      ...base,
      groups: [
        {
          ...makeGroup('outside', 'Outside groups', [
            {
              key: 'g',
              label: 'Group A',
              amounts: { support: '0.00', oppose: '0.00', unreported: null },
              counts: { support: 0, oppose: 2, unreported: 1 },
            },
          ]),
          total: 55,
        },
      ],
      total: 55,
    };
  });
  const cells = host.querySelectorAll('.rank-number[data-label]');
  expect(cells[0].textContent).toContain('$0 · no qualifying rows held');
  expect(cells[0].querySelector('a')).toBeNull();
  expect(cells[1].querySelector('a')?.textContent).toBe('$0');
  expect(cells[2].textContent).toBe('Unavailable');
  await click(byText('a', 'Next'));
  expect(last.get('offset')).toBe('50');
  expect(last.get('version')).toBe('filings-3');
  expect(host.querySelector('.rank-paging')?.textContent).toBe('Previous');
});

it('keeps a shorter donor list distinct from a party with no filed records', async () => {
  await open('party-donors', (q) => ({
    ...base,
    groups: [
      {
        ...makeGroup('dfl', 'DFL', q.has('offset') ? [] : [makeRow('a', 'First donor')]),
        total: 1,
      },
      { ...makeGroup('republican', 'Republican', [makeRow('b', 'Another donor')]), total: 51 },
    ],
    total: 51,
  }));
  await click(byText('a', 'Next'));
  expect(host.textContent).toContain('No more results in this list');
  expect(host.textContent).not.toContain('No matching records for this period');
});

it('lets an ordinary account save a dashboard question in its own workspace', async () => {
  await open('party-donors', () => ({ ...base, groups: [makeGroup('dfl', 'DFL', [])] }));
  expect(byText('button', 'Save search')).toBeTruthy();
});

it.each(examples)(
  'starts only the selected ranking while its screen is still loading: %s',
  async (question) => {
    const fetcher = vi.fn(async (_input: string) => new Response(JSON.stringify({ data: base })));
    vi.stubGlobal('fetch', fetcher);
    await act(async () => {
      navigate(
        '/investigate?' +
          new URLSearchParams({
            q: question,
            rankGroup: 'a',
            rankKey: 'b',
            rankMeasure: 'total',
            rankVersion: 'filings-3',
            rankOffset: '50',
          }),
      );
      root.render(<InvestigationEntry>{() => <p>Loading screen</p>}</InvestigationEntry>);
    });
    expect(fetcher).toHaveBeenCalledTimes(1);
    const url = new URL(String(fetcher.mock.calls[0][0]));
    expect(url.pathname).toBe(
      '/api/v1/finance/investigations/dashboard-rankings/' + rankingForQuestion(question),
    );
    expect(Object.fromEntries(url.searchParams)).toEqual({
      group: 'a',
      key: 'b',
      measure: 'total',
      version: 'filings-3',
      offset: '50',
      limit: '50',
    });
  },
);

it('waits for the saved investigation before reading its ranking', async () => {
  const fetcher = vi.fn(async (_input: string) => new Response('{}', { status: 404 }));
  vi.stubGlobal('fetch', fetcher);
  await act(async () => {
    navigate(
      '/investigate?' + new URLSearchParams({ q: examples[0], savedInvestigation: 'unknown' }),
    );
    root.render(<InvestigationEntry>{() => <p>Loading screen</p>}</InvestigationEntry>);
  });
  expect(fetcher.mock.calls.some((call) => String(call[0]).includes('/dashboard-rankings/'))).toBe(
    false,
  );
});

it('shows both party choices above a long phone list and keeps an empty party reachable', async () => {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: query.includes('max-width: 767'),
    addEventListener() {},
    removeEventListener() {},
  }));
  const donors = Array.from({ length: 50 }, (_, i) => makeRow(String(i), 'Donor ' + i));
  try {
    await open('party-donors', () => ({
      ...base,
      groups: [makeGroup('dfl', 'DFL', donors), makeGroup('republican', 'Republican', [])],
    }));
    const tab = byText<HTMLButtonElement>('[role="tab"]', 'Republican');
    expect(
      tab.compareDocumentPosition(byText('a', 'Donor 49')) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    await click(tab);
    expect(new URLSearchParams(location.search).get('party')).toBe('republican');
    expect(tab.getAttribute('aria-selected')).toBe('true');
    expect(host.textContent).not.toContain('Donor 49');
  } finally {
    vi.unstubAllGlobals();
  }
});
