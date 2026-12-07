import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { ResearchTopic } from '../investigation/ResearchTopic';
import { clearReadCache } from '../api/read';
import { navigate } from '../router';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
vi.mock('../auth/session', () => ({
  useFinanceSession: () => ({
    canUseWorkspace: true,
    accessToken: 'test',
    apiBaseUrl: 'https://api.example',
    retry: () => {},
  }),
}));
const sets: Record<string, [string, string]> = {
  'campaign-finance': ['expenditures', 'Expenditures'],
  donors: ['giving-history', 'Giving history'],
  lobbying: ['registrations', 'Registrations'],
  vendors: ['payments', 'Payments'],
  pcr: ['trends', 'Trends'],
  elections: ['results', 'Results'],
  bills: ['authors', 'Authors'],
  'media-buys': ['all-filings', 'All filings'],
};
let host: HTMLElement, root: Root;
function result(topic: string, tab: string, shift = 0) {
  const title = sets[topic][1];
  return {
    state: 'ready',
    title,
    scope: { kind: 'research', topic, tab, q: '', year: 2026 },
    source_version: 'v1',
    active_tab: tab,
    tabs: [{ id: tab, label: title }],
    total: 26,
    has_more: shift === 0,
    gaps: [],
    findings: [
      {
        id: topic + shift,
        title: 'Filed record ' + shift,
        kind: 'record',
        fields: { amount: '42.22' },
        citations: [
          {
            source: 'Minnesota Legislature',
            locator: 'Page 4',
            source_url: 'https://www.leg.mn.gov/',
            retrieved_at: '2026-04-27',
          },
        ],
        qualifications: [],
        export_rows: {},
      },
    ],
  };
}
async function wait() {
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 8));
  });
}
beforeEach(() => {
  clearReadCache();
  host = document.createElement('div');
  document.body.appendChild(host);
  root = createRoot(host);
});
afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  vi.unstubAllGlobals();
});
it.each(Object.entries(sets))(
  'opens %s through its real URL, exposes evidence, and returns to the pinned selection',
  async (topic, [tab, label]) => {
    const fetcher = vi.fn(async (input: string) => {
      const u = new URL(input);
      expect(u.pathname).toBe('/api/v1/finance/research/' + topic);
      return new Response(
        JSON.stringify({
          data: result(topic, tab, Number(u.searchParams.get('offset') || 0)),
        }),
      );
    });
    vi.stubGlobal('fetch', fetcher);
    const entry = '/research/' + topic + '?tab=' + tab + '&from=' + encodeURIComponent('/research');
    await act(async () => {
      navigate(entry);
      root.render(<ResearchTopic topic={topic} />);
    });
    await wait();
    expect(host.textContent).toContain(label);
    expect(host.textContent).toContain('Filed record 0');
    const evidence = host.querySelector(
      '[aria-expanded][aria-label^="View source"]',
    ) as HTMLButtonElement;
    await act(async () => evidence.click());
    expect(evidence.getAttribute('aria-expanded')).toBe('true');
    const evidenceRegion =
      topic === 'media-buys' ? document.body.querySelector('[role="dialog"]') : host;
    expect(evidenceRegion?.querySelector('a[href="https://www.leg.mn.gov/"]')).toBeTruthy();
    if (topic === 'media-buys') {
      const close = evidenceRegion!.querySelector(
        'button[aria-label^="Close"]',
      ) as HTMLButtonElement;
      await act(async () => close.click());
      expect(document.body.querySelector('[role="dialog"]')).toBeNull();
    }
    const first = host.querySelector('input[type=checkbox]') as HTMLInputElement;
    await act(async () => first.click());
    const next = [...host.querySelectorAll('button')].find((b) => b.textContent === 'Next')!;
    await act(async () => next.click());
    await wait();
    expect(window.location.search).toContain('version=v1');
    expect(host.textContent).toContain('Filed record 25');
    const previous = [...host.querySelectorAll('button')].find(
      (b) => b.textContent === 'Previous',
    )!;
    await act(async () => previous.click());
    await wait();
    expect((host.querySelector('input[type=checkbox]') as HTMLInputElement).checked).toBe(true);
    expect(host.querySelector('a[href="/research"]')).toBeTruthy();
  },
);

it('recovers from a failed read and restores the scoped URL with browser Back', async () => {
  let fail = true;
  const requested: string[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      requested.push(input);
      if (fail) return new Response('{}', { status: 400 });
      const u = new URL(input),
        tab = u.searchParams.get('tab') || 'expenditures';
      const data = result('campaign-finance', tab, Number(u.searchParams.get('offset') || 0));
      return new Response(
        JSON.stringify({
          data: {
            ...data,
            tabs: [
              { id: 'expenditures', label: 'Expenditures' },
              { id: 'filings', label: 'Filings' },
            ],
          },
        }),
      );
    }),
  );
  await act(async () => {
    navigate('/research/campaign-finance?tab=expenditures&q=printing');
    root.render(<ResearchTopic topic="campaign-finance" />);
  });
  await wait();
  expect(host.querySelector('[role=alert]')?.textContent).toContain('Couldn’t load');
  fail = false;
  const buttons = () => [...host.querySelectorAll('button')];
  await act(async () =>
    buttons()
      .find((x) => x.textContent === 'Try again')!
      .click(),
  );
  await wait();
  expect(host.textContent).toContain('Filed record 0');
  await act(async () =>
    buttons()
      .find((x) => x.textContent === 'Filings')!
      .click(),
  );
  await wait();
  expect(window.location.search).toContain('tab=filings');
  await act(async () => {
    window.history.back();
    await new Promise((resolve) => setTimeout(resolve, 20));
  });
  await wait();
  expect(new URL(window.location.href).searchParams.get('q')).toBe('printing');
  expect(requested.some((u) => u.includes('tab=expenditures') && u.includes('q=printing'))).toBe(
    true,
  );
});

it('keeps an exact donor and source copy in the recipient link back to the giving history', async () => {
  const donor = 'Filed, Alex & Co';
  const query = new URLSearchParams({
    tab: 'giving-history',
    subject_kind: 'individuals',
    subject: donor,
    year: '2026',
    version: 'v1',
  });
  const entry = '/research/donors?' + query;
  const requests: URL[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const u = new URL(input);
      requests.push(u);
      const data = result('donors', 'giving-history');
      return new Response(
        JSON.stringify({
          data: {
            ...data,
            findings: [
              {
                ...data.findings[0],
                title: donor,
                path: '/money/committees/19020',
                fields: {
                  recipient: 'Committee as filed',
                  registration: '19020',
                  amount: '42.22',
                },
              },
            ],
          },
        }),
      );
    }),
  );
  await act(async () => {
    navigate(entry);
    root.render(<ResearchTopic topic="donors" />);
  });
  await wait();
  expect(requests[0].searchParams.get('subject')).toBe(donor);
  expect(requests[0].searchParams.get('subject_kind')).toBe('individuals');
  const recipient = [...host.querySelectorAll('a')].find(
    (a) => a.textContent === 'Committee as filed',
  );
  expect(recipient).toBeTruthy();
  const url = new URL(recipient!.href);
  expect(url.pathname).toBe('/money/committees/19020');
  expect(url.searchParams.get('from')).toBe(entry);
  expect([...host.querySelectorAll('a')].some((a) => a.textContent === donor)).toBe(false);
});
