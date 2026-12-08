import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { VendorJourney } from '../investigation/VendorJourney';
import { VendorNames } from '../investigation/VendorNames';
import { VerifyMediaBuy } from '../investigation/Advertising';
import { ResearchTopic } from '../investigation/ResearchTopic';
import { clearReadCache } from '../api/read';
import { navigate } from '../router';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
vi.mock('../auth/session', () => ({
  useResearchSession: () => ({
    canUseWorkspace: true,
    accessToken: 'test',
    apiBaseUrl: 'https://api.example',
    userId: 'reader',
    retry: () => {},
  }),
}));
let root: Root, host: HTMLElement;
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
const flush = () =>
  act(async () => {
    await new Promise((r) => setTimeout(r, 20));
  });
function watch(reader: (url: URL) => unknown) {
  const urls: string[] = [];
  vi.stubGlobal('fetch', async (input: string) => {
    const url = new URL(input);
    urls.push(url.pathname + url.search);
    return new Response(JSON.stringify({ data: reader(url) }));
  });
  return urls;
}
const controls = {
  year: 2026,
  years: [2026],
  services: [
    { key: 'advertising', label: 'Advertising' },
    { key: 'printing', label: 'Printing' },
  ],
};
it('shows the filing period, payments and sources behind each confirmed vendor total', async () => {
  const urls = watch((url) =>
    url.pathname.endsWith('/vendor-services')
      ? { years: [2026, 2025] }
      : {
          state: 'reported',
          name: 'ABC',
          records: 1,
          amount: '123.4500',
          version: 'af49ca064203bb26',
          snapshot: 'file-A',
          source: 'https://cfb.mn.gov/download',
          alternatives: [],
          by_year: [{ year: 2026, records: 1, amount: '123.4500' }],
          verified: [
            {
              id: 'd18c1915-32bf-4876-a224-6317ea1f464b',
              finding_id: 'vendor-combined:1:all',
              name: 'ABC Company',
              records: 1,
              amount: '123.4500',
              evidence: [{ name: 'ABC', basis: 'Filed address', row_numbers: [42] }],
              payment_offset: 0,
              has_more: false,
              payments: [
                {
                  row_number: 42,
                  name: 'ABC',
                  payer: 'Committee A',
                  registration: '40201',
                  date: '2026-03-09',
                  amount: '123.4500',
                },
              ],
            },
          ],
        },
  );
  await act(async () => {
    navigate('/money/vendor-names?q=ABC');
    root.render(<VendorNames />);
  });
  await flush();
  const table = host.querySelector('table')!;
  expect(table?.textContent).toContain('Committee A');
  expect(table.querySelector('a')?.getAttribute('href')).toContain('40201');
  expect(table.textContent).toContain('42');
  expect(table.textContent).toContain('2026');
  expect(host.querySelector('a[href*="all_years=true"]')?.textContent).toBe('View payment rows');
  act(() => {
    const start = [...host.querySelectorAll('button')].find(
      (button) => button.textContent === 'Select for Report',
    );
    expect(start).toBeTruthy();
    start!.click();
  });
  const combined = host.querySelector('input[type=checkbox]') as HTMLInputElement;
  await act(async () => combined.click());
  expect(host.textContent).toContain('Add to My reports (2)');
  const period = host.querySelector('select')!;
  await act(async () => {
    period.value = '2025';
    period.dispatchEvent(new Event('change', { bubbles: true }));
  });
  await flush();
  expect(urls.some((url) => url.includes('/vendor-names?') && url.includes('year=2025'))).toBe(
    true,
  );
});
it('keeps the ranking closed until the reader chooses a question or searches', async () => {
  const urls = watch(() => controls);
  await act(async () => {
    navigate('/research/vendors');
    root.render(<VendorJourney tab="overview" />);
  });
  await flush();
  expect(host.textContent).toContain('Which advertising vendors');
  const printer = [...host.querySelectorAll('button')].find((b) => b.textContent === 'Printing')!;
  await act(async () => printer.click());
  expect(host.textContent).toContain('Which printers');
  expect(host.textContent).not.toContain('Which advertising vendors');
  expect(urls.every((path) => path.includes('/vendor-services'))).toBe(true);
  const paid = host.querySelector('a[href*="house=true"]') as HTMLAnchorElement;
  expect(paid.href).toContain('service=printing');
  expect(paid.href).toContain('year=2026');
});
it('opens payments at the real route, preserves source, payer drilldown and cross-page report selection', async () => {
  const urls = watch((url) => {
    if (url.pathname.endsWith('/research/vendors'))
      return {
        state: 'ready',
        title: 'Vendors',
        scope: { kind: 'research', topic: 'vendors', tab: 'who-received-the-money' },
        active_tab: 'who-received-the-money',
        findings: [],
        total: 0,
        has_more: false,
        gaps: [],
        tabs: [],
        sources: [],
        source_version: 'v1',
      };
    if (url.pathname.endsWith('/vendor-services')) return controls;
    if (!url.pathname.endsWith('/vendor-payments')) return {};
    const num = 100 + Number(url.searchParams.get('offset'));
    return {
      state: 'reported',
      year: 2026,
      version: 'v1',
      research_version: 'release-A',
      records: 26,
      amount: '2600',
      source: 'https://cfb.mn.gov/download',
      has_more: num === 100,
      rows: [
        {
          number: num,
          amount: '100',
          payer: 'Paying committee',
          registration: '321',
          purpose: 'TV advertising',
          payee: 'Vendor ' + num,
          date: '2026-06-01',
          locator: 'Board download, record ' + num,
          source: 'https://cfb.mn.gov/download',
        },
      ],
    };
  });
  await act(async () => {
    navigate('/research/vendors?tab=payments&from=%2Fresearch');
    root.render(<ResearchTopic topic="vendors" />);
  });
  await flush();
  expect(host.textContent).toContain('Vendor 100');
  expect(host.querySelector('a[href*="vendor=Vendor+100"]')).toBeTruthy();
  const details = host.querySelector('summary[aria-label^="View source"]')! as HTMLElement;
  await act(async () => details.click());
  expect(details.parentElement?.hasAttribute('open')).toBe(true);
  expect(details.parentElement?.textContent).toContain('Board download, record 100');
  expect(details.parentElement?.querySelector('a')?.href).toBe('https://cfb.mn.gov/download');
  act(() => {
    const start = [...host.querySelectorAll('button')].find(
      (button) => button.textContent === 'Select for Report',
    );
    expect(start).toBeTruthy();
    start!.click();
  });
  await act(async () => (host.querySelector('input[type=checkbox]') as HTMLInputElement).click());
  expect(host.textContent).toContain('1 selected');
  await act(async () =>
    [...host.querySelectorAll('button')].find((b) => b.textContent === 'Next')!.click(),
  );
  await flush();
  expect(window.location.search).toContain('vversion=v1');
  expect(host.textContent).toContain('Vendor 125');
  await act(async () =>
    [...host.querySelectorAll('button')].find((b) => b.textContent === 'Previous')!.click(),
  );
  await flush();
  expect((host.querySelector('input[type=checkbox]') as HTMLInputElement).checked).toBe(true);
  expect(host.querySelector('a[href="/home"]')).toBeTruthy();
  expect(urls.some((p) => p.includes('version=v1'))).toBe(true);
});
it('keeps reported spend, invoice, station log and receipt distinct', async () => {
  const finds = [
    [
      'kstp-agreement-511377',
      {
        order_number: '511377',
        advertiser: 'Lisa Demuth for Governor Committee',
        agency: 'Strategic Media Services',
        flight_start: '2026-08-19',
        flight_end: '2026-08-20',
      },
    ],
    [
      'kstp-invoice-511377-1',
      {
        invoice_number: '511377-1',
        spots_in_station_log: 12,
        gross_billed: '4975.00',
        listed_commission: '746.25',
        net_amount_due: '4228.75',
      },
    ],
    [
      'demuth-governor-strategic-pre-general',
      {
        row_count: 15,
        payee_as_filed: 'Strategic Media Services Inc',
        paid: '2190700.00',
        period_end: '2026-10-19',
      },
    ],
  ];
  watch(() => ({
    findings: finds.map(([id, fields]) => ({
      id,
      fields,
      title: id,
      citations: [
        {
          source: 'Official document',
          locator: 'Page 2',
          source_url: 'https://cfb.mn.gov/reports-and-data/',
          link_purpose: 'View source directory',
        },
      ],
      qualifications: [],
    })),
  }));
  await act(async () => {
    navigate('/research/vendors?verify=kstp-511377&year=2026');
    root.render(<VerifyMediaBuy caseKey="kstp-511377" year={2026} />);
  });
  await flush();
  expect([...host.querySelectorAll('ol h3')].map((x) => x.textContent)).toEqual([
    'Spending reported',
    'Ad ordered',
    'Invoiced',
    'Payment',
    'Airing',
  ]);
  expect(host.textContent).toContain('Payment to the station not established');
  expect(host.textContent).toContain('12 spot times');
  expect(host.textContent).toContain('4228.75');
});

it('labels earlier vendor matches with their own name and disables them after a failed search', async () => {
  vi.stubGlobal('fetch', async (input: string) => {
    const u = new URL(input);
    const query = u.searchParams.get('q');
    if (query === 'Next') return Response.json({ detail: 'Unavailable' }, { status: 503 });
    const rows =
      query === 'Earlier' && u.pathname.endsWith('/vendor-ranking')
        ? [{ name: 'Earlier printing', amount: '10', records: 1 }]
        : [];
    return Response.json({
      data: { state: 'ready', rows, years: [2026], services: [], items: [] },
    });
  });
  await act(async () => {
    navigate('/research/vendors?q=Earlier');
    root.render(<VendorJourney tab="overview" />);
  });
  await flush();
  expect(host.textContent).toContain('Earlier printing');
  await act(async () => navigate('/research/vendors?q=Next'));
  await flush();
  expect(host.textContent).not.toContain('Vendors matching “Next”');
  expect(host.textContent).toContain('Showing previous results for “Earlier”');
  expect(host.querySelector('[inert]')?.textContent).toContain('Earlier printing');
});
