import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, expect, it, vi } from 'vitest';
import { RaceWatch } from '../investigation/RaceWatch';
import {
  exampleRecords,
  exampleRace,
  exampleCsv,
  defaultCutoffs,
  raceSnapshot,
  parseRaceFile,
  localBriefing,
  raceHeader,
} from '../investigation/raceChanges';
import { makeCsv } from '../workspace/outputs';
import { navigate } from '../router';

vi.mock('../auth/session', () => ({
  useResearchSession: () => ({
    canUseWorkspace: true,
    accessToken: 'local-reader',
    apiBaseUrl: 'https://local.example',
    retry() {},
  }),
}));
(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
afterEach(() => vi.unstubAllGlobals());
it('reconstructs the latest filed version and separates amendments from new items', () => {
  const snapshot = raceSnapshot(exampleRecords, defaultCutoffs.before, defaultCutoffs.after);
  expect([
    snapshot.baseline,
    snapshot.comparison,
    snapshot.amendments,
    snapshot.additions,
    snapshot.net,
  ]).toEqual([550000n, 945000n, 120000n, 275000n, 395000n]);
  expect(snapshot.changes[0].before?.line).toBe(2);
  expect(snapshot.changes[0].after.line).toBe(3);
  const earlier = raceSnapshot(exampleRecords, '2026-09-30', defaultCutoffs.after);
  expect([earlier.baseline, earlier.net, earlier.amendments]).toEqual([150000n, 795000n, 0n]);
});
it('retains quoted names, exact amounts and source record numbers including blank CSV records', () => {
  const rows = parseRaceFile(
    raceHeader +
      '\r\n\r\nA,2026-10-01,2026-09-14,"Example, Inc",9900000000000011.23\r\nA,2026-10-14,2026-09-14,"Example, Inc",9900000000000011.24',
  );
  expect(raceSnapshot(rows, '2026-10-07', '2026-10-14').net).toBe(1n);
  expect(rows.map((r) => r.line)).toEqual([3, 4]);
  expect(() => parseRaceFile(exampleCsv + '\r\nIE-1,2026-10-01,2026-09-25,Other,4')).toThrow(
    /Two versions/,
  );
  expect(() => parseRaceFile(raceHeader + '\r\nX,2026-09-31,2026-02-01,Example,2')).toThrow(
    /dates/,
  );
});
it('includes exact source rows and cutoffs in the local dated brief and filing changes CSV', () => {
  const { before, after } = defaultCutoffs;
  const context = {
    question: 'Race watch',
    position: '/elections/race-watch',
    scope: { baseline: before, comparison: after },
    trail: [],
  };
  const report = localBriefing(
    raceSnapshot(exampleRecords, before, after),
    context,
    exampleRace,
    'Fictional filing CSV',
    true,
    before,
    after,
    '2026-12-06',
  );
  expect(report.findings[1].citations.map((c) => c.locator)).toEqual([
    expect.stringContaining('record 2 · item IE-1 · filed 2026-10-01 · paid 2026-09-28'),
    expect.stringContaining('record 3 · item IE-1 · filed 2026-10-12 · paid 2026-09-28'),
  ]);
  const csv = makeCsv(report, 'filing_changes');
  expect(csv).toContain('2026-10-07,2026-10-14,4000.00,5200.00,1200.00');
  expect(csv).toContain('Not filed by 2026-10-07 in this source');
  expect(csv).toContain('Fictional filing CSV');
});
it('explicitly loads demo data, saves only scope, and reopens with the chosen earlier cutoff', async () => {
  const host = document.createElement('div');
  document.body.appendChild(host);
  const root = createRoot(host);
  const fetcher = vi.fn(async () => new Response(JSON.stringify({ data: { id: 's-1' } })));
  vi.stubGlobal('fetch', fetcher);
  const button = (label: string) =>
    [...host.querySelectorAll('button')].find((x) => x.textContent === label)!;
  try {
    await act(async () => {
      navigate('/elections/race-watch');
      root.render(<RaceWatch />);
    });
    expect(host.textContent).not.toContain('Example Voters Fund');
    await act(async () => button('Load the fictional example').click());
    expect(host.textContent).toContain('New filings $2,750 · amendments $1,200');
    const first = host.querySelector('select')!;
    await act(async () => {
      first.value = '2026-09-30';
      first.dispatchEvent(new Event('change', { bubbles: true }));
    });
    await act(async () => button('Follow race').click());
    const requests = fetcher.mock.calls as unknown as [string, RequestInit][];
    const req = requests.find(([, options]) => options?.method === 'POST')!;
    expect(host.querySelector('a[href^="/reports?"]')?.getAttribute('href')).toContain('/reports?');
    expect(host.textContent).toContain('Saved investigations in My Reports');
    expect(req[0]).toMatch(/workspace\/saved-searches$/);
    const body = JSON.parse(String(req[1].body));
    expect(body.context.position).toContain('before=2026-09-30');
    expect(body.context.position).toContain('example=1');
    expect(req[1].body).not.toContain('Example Voters Fund');
    await act(async () =>
      navigate('/elections/race-watch?file=deadbeef&before=2026-10-01&after=2026-11-01'),
    );
    expect(host.textContent).toContain('Choose the original CSV');
    expect(host.textContent).not.toContain('Example Voters Fund');
    await act(async () => navigate(body.context.position));
    expect(host.textContent).toContain('New filings $7,950 · amendments $0');
  } finally {
    await act(async () => root.unmount());
    host.remove();
  }
});
it('keeps the Senate race and year when importing the first file and returning to the race', async () => {
  const origin = '/money/races/senate?district=12&year=2024';
  const race = 'State Senate · 12 · 2024';
  const host = document.createElement('div');
  document.body.appendChild(host);
  const root = createRoot(host);
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(JSON.stringify({ data: {} }))),
  );
  vi.stubGlobal('crypto', { subtle: { digest: async () => new Uint8Array([1]).buffer } });
  try {
    await act(async () => {
      navigate('/elections/race-watch?' + new URLSearchParams({ race, from: origin }));
      root.render(<RaceWatch />);
    });
    const input = host.querySelector<HTMLInputElement>('input[type=file]')!;
    Object.defineProperty(input, 'files', {
      value: [
        {
          name: 'party.csv',
          size: exampleCsv.length,
          arrayBuffer: async () => new TextEncoder().encode(exampleCsv).buffer,
        },
      ],
    });
    await act(async () => input.dispatchEvent(new Event('change', { bubbles: true })));
    expect(host.querySelector('h1 + p')?.textContent).toBe(race);
    expect(host.querySelector('h2')?.textContent).toBe('Compare filings at two cutoffs');
    expect(
      [...host.querySelectorAll('a')]
        .find((a) => a.textContent === 'Research money by race')
        ?.getAttribute('href'),
    ).toBe(origin);
  } finally {
    await act(async () => root.unmount());
    host.remove();
  }
});
