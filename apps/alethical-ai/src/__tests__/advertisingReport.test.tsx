import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { clearReadCache } from '../api/read';
import { CommitteeAdvertising, CandidateAdvertising } from '../investigation/Advertising';
import { navigate } from '../router';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
let allowed = true;
vi.mock('../auth/session', () => ({
  useResearchSession: () => ({
    status: 'granted',
    canUseWorkspace: allowed,
    accessToken: 'test',
    apiBaseUrl: 'https://api.example',
    userId: 'reader',
  }),
}));
vi.mock('../pages/media/MediaBuysCard', () => ({ MediaBuysCard: () => null }));
let host: HTMLElement, root: Root;
const wait = () =>
  act(async () => {
    await new Promise((r) => setTimeout(r, 15));
  });
const source = {
  source: 'Filed source',
  source_url: 'https://example.com/filing',
  locator: 'Page 3',
  source_version: 'v1',
};
function finding(id: string, title: string) {
  return {
    id,
    title,
    kind: 'station',
    fields: { order_number: '511377', advertiser: 'Campaign', agency: 'Agency' },
    qualifications: [],
    citations: [source],
  };
}
const list = (id: string, title: string) => ({
  source_version: 'v1',
  findings: [finding(id, title)],
});
beforeEach(() => {
  allowed = true;
  clearReadCache();
  host = document.createElement('div');
  document.body.appendChild(host);
  root = createRoot(host);
  navigate('/money/committees/19287');
  vi.stubGlobal('fetch', async (input: string) => {
    const url = new URL(input);
    const number = Number(url.searchParams.get('offset')) + 1;
    const data = url.pathname.endsWith('/documents')
      ? {
          orders: list('buy-A', 'Station order and invoice'),
          gifts: list('gift-B', 'In-kind gift'),
        }
      : {
          state: 'reported',
          version: 'abcd',
          year: 2026,
          amount: '10.00',
          records: 2,
          file: { dataset: 'expenditures', snapshot: 'source-v1' },
          has_more: number === 1,
          rows: [
            {
              number,
              amount: '5',
              payee: 'Vendor ' + number,
              locator: 'Record ' + number,
              citation: source,
            },
          ],
        };
    return new Response(JSON.stringify({ data }));
  });
});
afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  vi.unstubAllGlobals();
});
function button(section: HTMLElement, label: string) {
  const target = [...section.querySelectorAll('button')].find((item) => item.textContent === label);
  if (!target) throw new Error('Missing button ' + label);
  return target;
}
it('keeps each advertising list independent, with source-bound picks across pages and a working Cancel', async () => {
  await act(async () => root.render(<CommitteeAdvertising registration="19287" year={2026} />));
  await wait();
  let [expenses, orders, gifts] = [...host.querySelectorAll('section')];
  expect(host.querySelectorAll('input[type="checkbox"]')).toHaveLength(0);
  for (const list of [expenses, orders, gifts])
    expect(button(list, 'Select for Report')).toBeTruthy();
  await act(async () => button(expenses, 'Select for Report').click());
  const check = () => expenses.querySelector<HTMLInputElement>('input[type="checkbox"]')!;
  expect(document.activeElement).toBe(check());
  await act(async () => check().click());
  expect(orders.querySelector('input')).toBeNull();
  expect(gifts.querySelector('input')).toBeNull();
  const vendorLink = expenses.querySelector('a')!;
  expect(vendorLink.textContent).toBe('Vendor 1');
  const origin = window.location.pathname + window.location.search;
  await act(async () => {
    vendorLink.click();
    root.render(null);
  });
  expect(window.location.pathname + window.location.search).not.toBe(origin);
  await act(async () => {
    navigate(origin);
    root.render(<CommitteeAdvertising registration="19287" year={2026} />);
  });
  await wait();
  const reopened = [...host.querySelectorAll('section')];
  [expenses, orders, gifts] = reopened;
  expect(check().checked).toBe(true);
  await act(async () => button(expenses, 'Next').click());
  await wait();
  expect(check().getAttribute('aria-label')).toContain('Vendor 26');
  expect(check().checked).toBe(false);
  await act(async () => button(expenses, 'Previous').click());
  await wait();
  expect(check().checked).toBe(true);
  await act(async () => button(expenses, 'Cancel').click());
  expect(expenses.querySelector('input')).toBeNull();
  expect(document.activeElement).toBe(button(expenses, 'Select for Report'));
  await act(async () => button(gifts, 'Select for Report').click());
  expect(gifts.querySelector('input')?.getAttribute('aria-label')).toContain('In-kind gift');
});
it('opens the same advertising findings for a candidate and hides selection for read-only access', async () => {
  allowed = false;
  navigate('/candidates/test?adOpen=yes');
  await act(async () =>
    root.render(
      <CandidateAdvertising
        accounts={[{ registrationNumber: '19287', name: 'Campaign', years: [2026] }]}
        year={2026}
        candidateId="test"
      />,
    ),
  );
  await wait();
  expect(host.textContent).toContain('Station order and invoice');
  expect(host.textContent).not.toContain('Select for Report');
  expect(host.querySelector('input[type="checkbox"]')).toBeNull();
});

it('loads all advertising years and links each vendor to its own filing year', async () => {
  const calls: URL[] = [];
  vi.stubGlobal('fetch', async (url: string) => {
    calls.push(new URL(url));
    const data = {
      state: 'reported',
      version: 'abcd',
      year: null,
      amount: '10.00',
      records: 2,
      file: { dataset: 'expenditures', snapshot: 'source-v1' },
      has_more: false,
      rows: [2024, 2026].map((year) => ({
        number: year,
        year,
        amount: '5',
        payee: 'Vendor ' + year,
        locator: 'Record ' + year,
        citation: source,
      })),
    };
    return new Response(JSON.stringify({ data }));
  });
  await act(async () => root.render(<CommitteeAdvertising registration="12345" allYears />));
  await wait();
  const call = calls.find((url) => url.pathname.endsWith('/advertising'))!;
  expect(call.searchParams.get('all_years')).toBe('true');
  expect(call.searchParams.has('year')).toBe(false);
  expect(host.textContent).toContain('2 advertising expenses across all years');
  expect(
    [...host.querySelectorAll('section.vj-panel a')]
      .filter((a) => a.textContent?.startsWith('Vendor'))
      .map((a) => new URL((a as HTMLAnchorElement).href).searchParams.get('year')),
  ).toEqual(['2024', '2026']);
});

it('rejects a latest-year response for all years of advertising', async () => {
  vi.stubGlobal('fetch', async () =>
    Response.json({ data: { year: 2026, rows: [], state: 'reported', version: 'v1' } }),
  );
  await act(async () => root.render(<CommitteeAdvertising registration="12345" allYears />));
  await wait();
  expect(host.textContent).toContain('Couldn’t load advertising records');
  expect(host.textContent).not.toContain('No advertising expenses');
});
