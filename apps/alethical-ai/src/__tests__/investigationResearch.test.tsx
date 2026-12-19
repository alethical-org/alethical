import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { ResearchTopic } from '../investigation/ResearchTopic';
import { clearReadCache } from '../api/read';
import { navigate } from '../router';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
vi.mock('../auth/session', () => ({
  useResearchSession: () => ({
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
it.each(Object.entries(sets).filter(([topic]) => !['campaign-finance', 'pcr'].includes(topic)))(
  'opens %s through its real URL, exposes evidence, and returns to the pinned selection',
  async (topic, [tab, label]) => {
    const fetcher = vi.fn(async (input: string) => {
      const u = new URL(input);
      if (u.pathname.endsWith('/documented-authors'))
        return Response.json({ data: { authors: [] } });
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
    expect(host.textContent).toContain(tab === 'authors' ? 'Every author' : label);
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
    act(() => {
      const start = [...host.querySelectorAll('button')].find(
        (button) => button.textContent === 'Select for Report',
      );
      expect(start).toBeTruthy();
      start!.click();
    });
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
    expect(host.querySelector('a.f-back[href="/home"]')).toBeTruthy();
  },
);

function accountResult(offset = 0) {
  return {
    year: 2026,
    more: offset === 0,
    source_version: 'release-1',
    total: 26,
    rows: [
      {
        key: offset + 1,
        payer: 'Filed committee',
        payer_id: '20008',
        payee: 'Filed record ' + offset,
        amount: '42.22',
        date: '2026-09-29',
        purpose: 'Printing flyers',
        kind: 'Campaign Expenditure',
        source: 'https://cfb.mn.gov/',
      },
    ],
  };
}

it('opens a filed expense, selects it across pages of the same source and returns to Dashboard', async () => {
  const seen: URL[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const u = new URL(input);
      seen.push(u);
      return new Response(
        JSON.stringify({
          data: accountResult(Number(u.searchParams.get('offset')) || 0),
        }),
      );
    }),
  );
  await act(async () => {
    navigate('/research/campaign-finance?tab=expenditures&from=%2Fresearch');
    root.render(<ResearchTopic topic="campaign-finance" />);
  });
  await wait();
  expect(seen[0].pathname).toBe('/api/v1/finance/investigations/account-research');
  const details = host.querySelector('details')!;
  await act(async () => details.querySelector('summary')!.click());
  expect(details.open).toBe(true);
  expect(details.textContent).toContain('$42.22');
  expect(details.querySelector('a[href="https://cfb.mn.gov/"]')).toBeTruthy();
  act(() => {
    const start = [...host.querySelectorAll('button')].find(
      (button) => button.textContent === 'Select for Report',
    );
    expect(start).toBeTruthy();
    start!.click();
  });
  await act(async () => host.querySelector<HTMLInputElement>('input[type=checkbox]')!.click());
  await act(async () =>
    [...host.querySelectorAll('button')].find((x) => x.textContent === 'Next')!.click(),
  );
  await wait();
  expect(
    seen.some(
      (u) => u.searchParams.get('offset') === '25' && u.searchParams.get('version') === 'release-1',
    ),
  ).toBe(true);
  expect(host.textContent).toContain('Filed record 25');
  await act(async () =>
    [...host.querySelectorAll('button')].find((x) => x.textContent === 'Previous')!.click(),
  );
  await wait();
  expect(host.querySelector<HTMLInputElement>('input[type=checkbox]')!.checked).toBe(true);
  expect(host.querySelector('a.f-back[href="/home"]')).toBeTruthy();
});

it('opens the PCR trend source, selects a published annual summary and keeps the program overview free of filters', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const u = new URL(input);
      expect(u.pathname).toBe('/api/v1/finance/investigations/pcr-accounts');
      return new Response(
        JSON.stringify({
          data: {
            year: 2025,
            years: [2025],
            rows: [
              {
                year: 2025,
                report_key: 'board-summary',
                kind: 'candidate',
                count: 9,
                amount: '975.00',
                source: 'https://cfb.mn.gov/',
              },
            ],
            source_version: 'summary-v1',
            agreements_year: 2026,
            participating: 1,
          },
        }),
      );
    }),
  );
  await act(async () => {
    navigate('/research/pcr?tab=trends&from=%2Fresearch');
    root.render(<ResearchTopic topic="pcr" />);
  });
  await wait();
  expect(host.textContent).toContain('$975');
  expect(host.querySelector('a[href="https://cfb.mn.gov/"]')).toBeTruthy();
  act(() => {
    const start = [...host.querySelectorAll('button')].find(
      (button) => button.textContent === 'Select for Report',
    );
    expect(start).toBeTruthy();
    start!.click();
  });
  await act(async () => host.querySelector<HTMLInputElement>('input[type=checkbox]')!.click());
  expect(host.textContent).toContain('1 selected');
  await act(async () =>
    [...host.querySelectorAll('button')].find((x) => x.textContent === 'Overview')!.click(),
  );
  await wait();
  expect(host.querySelector('select, input[type=search]')).toBeNull();
  expect(host.querySelector('a.f-back[href="/home"]')).toBeTruthy();
});

it('recovers from a failed read and restores the scoped URL with browser Back', async () => {
  let fail = true;
  const seen: URL[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const u = new URL(input);
      seen.push(u);
      return fail
        ? new Response('{}', { status: 400 })
        : new Response(JSON.stringify({ data: accountResult() }));
    }),
  );
  await act(async () => {
    navigate('/research/campaign-finance?tab=expenditures&q=printing');
    root.render(<ResearchTopic topic="campaign-finance" />);
  });
  await wait();
  expect(host.querySelector('[role=alert]')).toBeTruthy();
  fail = false;
  await act(async () =>
    [...host.querySelectorAll('button')].find((x) => x.textContent === 'Try again')!.click(),
  );
  await wait();
  expect(host.textContent).toContain('Filed record 0');
  await act(async () =>
    [...host.querySelectorAll('button')].find((x) => x.textContent === 'PACs')!.click(),
  );
  await wait();
  expect(window.location.search).toContain('tab=pacs');
  await act(async () => {
    window.history.back();
    await new Promise((resolve) => setTimeout(resolve, 20));
  });
  await wait();
  expect(new URL(window.location.href).searchParams.get('q')).toBe('printing');
  expect(
    seen.some(
      (u) => u.searchParams.get('tab') === 'expenditures' && u.searchParams.get('q') === 'printing',
    ),
  ).toBe(true);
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

it('keeps a just-typed bill search across sections and clears the prior year, author and page', async () => {
  vi.stubGlobal('fetch', async (input: string) => {
    const url = new URL(input);
    if (url.pathname.endsWith('/documented-authors'))
      return Response.json({
        data: { authors: [{ id: 'jane', name: 'Jane Author' }] },
      });
    return Response.json({
      data: result('bills', url.searchParams.get('tab') || 'overview'),
    });
  });
  await act(async () => {
    navigate(
      '/research/bills?tab=authors&year=2025&subject=jane&subject_kind=legislator&offset=25',
    );
    root.render(<ResearchTopic topic="bills" />);
  });
  await wait();
  const option = [...host.querySelectorAll('select')].find((el) =>
    el.textContent?.includes('Every author'),
  )!;
  expect(option.value).toBe('jane');
  const input = host.querySelector('input[type=search]') as HTMLInputElement;
  await act(async () => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, 'HF 5');
    input.dispatchEvent(new Event('input', { bubbles: true }));
    (
      [...host.querySelectorAll('[role=tab]')].find(
        (el) => el.textContent === 'Legislators',
      ) as HTMLElement
    ).click();
  });
  expect(window.location.pathname).toBe('/legislators');
  const address = new URLSearchParams(window.location.search);
  expect(address.get('q')).toBe('HF 5');
  expect(address.get('service')).toBe('current');
  expect(address.has('subject')).toBe(false);
  expect(address.has('year')).toBe(false);
  expect(address.has('offset')).toBe(false);
  // Legislation tabs carry only the page the reader entered from, never the previous tab.
  expect(address.has('from')).toBe(false);
});

it('switches Bills from All bills to every author and a specific documented author', async () => {
  vi.stubGlobal('fetch', async (input: string) => {
    const url = new URL(input);
    if (url.pathname.endsWith('/documented-authors'))
      return Response.json({
        data: { authors: [{ id: 'jane', name: 'Jane Author' }] },
      });
    return Response.json({
      data: result('bills', url.searchParams.get('tab') || 'bills'),
    });
  });
  await act(async () => {
    navigate('/research/bills?tab=bills&q=HF+5');
    root.render(<ResearchTopic topic="bills" />);
  });
  await wait();
  const picker = () =>
    [...host.querySelectorAll('select')].find((el) => el.textContent?.includes('Every author'))!;
  expect(picker().value).toBe('all');
  for (const value of ['any', 'jane', 'all']) {
    await act(async () => {
      picker().value = value;
      picker().dispatchEvent(new Event('change', { bubbles: true }));
    });
    await wait();
    const qs = new URLSearchParams(location.search);
    expect(qs.get('tab')).toBe(value === 'all' ? 'bills' : 'authors');
    expect(qs.get('subject')).toBe(value === 'jane' ? 'jane' : null);
    expect(qs.get('q')).toBe('HF 5');
  }
});

it('uses the client filters within Research and retains the exact source on the matching row', async () => {
  vi.stubGlobal('fetch', async (input: string) => {
    const url = new URL(input);
    if (!url.pathname.endsWith('/directory')) return Response.json({ data: { findings: [] } });
    expect(url.searchParams.get('view')).toBe('associations');
    return Response.json({
      data: {
        year: 2024,
        total: 1,
        next_offset: null,
        sources: { lobbyists: null, expenditures: null },
        filters: { types: ['Association'], industries: ['Trucking'] },
        rows: [
          {
            id: '7',
            kind: 'association',
            path: '/lobbying/principals/7',
            name: 'MN Trucking Assn',
            classification: {
              type: 'Association',
              industry: 'Trucking',
              source: 'https://www.mntrucking.org/about-the-mta',
              basis: 'Membership association',
            },
          },
        ],
      },
    });
  });
  await act(async () => {
    navigate('/research/lobbying?tab=clients-and-organizations');
    root.render(<ResearchTopic topic="lobbying" />);
  });
  await wait();
  for (const choice of ['Association', 'Trucking']) {
    const select = [...host.querySelectorAll('select')].find((el) =>
      [...el.options].some((o) => o.value === choice),
    )!;
    await act(async () => {
      select.value = choice;
      select.dispatchEvent(new Event('change', { bubbles: true }));
    });
    await wait();
  }
  expect(location.pathname).toBe('/research/lobbying');
  expect(new URLSearchParams(location.search).get('industry')).toBe('Trucking');
  expect(host.querySelector('a[href="https://www.mntrucking.org/about-the-mta"]')).toBeTruthy();
});

it('opens a ranked donor’s full recipient chart and filters gift pages by registration', async () => {
  const recipients = [
    {
      key: 'reg:100',
      name: 'Example Fund',
      registration: '100',
      count: 100,
      amount: '10500',
      missing: 0,
    },
    {
      key: 'reg:101',
      name: 'Example Fund',
      registration: '101',
      count: 25,
      amount: '355',
      missing: 0,
    },
  ];
  const seen: URL[] = [];
  vi.stubGlobal('fetch', async (input: string) => {
    const url = new URL(input);
    if (url.searchParams.get('topic') === 'donors' || url.pathname.includes('/research/donors'))
      seen.push(url);
    return Response.json({
      data: {
        ...result('donors', 'giving-history'),
        recipients,
        giving_years: [2026, 2025],
        total: url.searchParams.has('recipient') ? 25 : 125,
      },
    });
  });
  await act(async () => {
    navigate(
      '/research/donors?tab=giving-history&subject_kind=individuals&subject=Example&gifts_only=true',
    );
    root.render(<ResearchTopic topic="donors" />);
  });
  await wait();
  expect(host.textContent).toContain('125 gifts · Total giving $10,855');
  expect(host.querySelectorAll('.giving-recipients li')).toHaveLength(2);
  const second = host.querySelectorAll<HTMLButtonElement>('.giving-recipients button')[1];
  await act(async () => second.click());
  await wait();
  expect(seen.at(-1)?.searchParams.get('recipient')).toBe('reg:101');
  expect(document.activeElement?.id).toBe('donor-contributions');
  expect(host.querySelector('.inv-topic-results-bar')?.textContent).toContain('25 contributions');
  const next = [...host.querySelectorAll('button')].find((b) => b.textContent === 'Next')!;
  await act(async () => next.click());
  await wait();
  for (const key of ['offset', 'limit']) expect(seen.at(-1)?.searchParams.get(key)).toBe('10');
  expect(seen.at(-1)?.searchParams.get('recipient')).toBe('reg:101');
  const clear = [...host.querySelectorAll('button')].find((b) =>
    b.textContent?.startsWith('Clear recipient filter'),
  )!;
  await act(async () => clear.click());
  await wait();
  expect(seen.at(-1)?.searchParams.has('recipient')).toBe(false);
  expect(seen.at(-1)?.searchParams.get('subject')).toBe('Example');
});

it('shows the known giving subtotal and missing amounts across recipients', async () => {
  vi.stubGlobal('fetch', async () =>
    Response.json({
      data: {
        ...result('donors', 'giving-history'),
        recipients: [
          {
            key: 'reg:1',
            name: 'First fund',
            registration: '1',
            count: 3,
            amount: '2100',
            missing: 1,
          },
          {
            key: 'reg:2',
            name: 'Second fund',
            registration: '2',
            count: 1,
            amount: null,
            missing: 1,
          },
        ],
        giving_years: [2025],
      },
    }),
  );
  await act(async () => {
    navigate(
      '/research/donors?tab=giving-history&subject_kind=individuals&subject=Example&gifts_only=true',
    );
    root.render(<ResearchTopic topic="donors" />);
  });
  await wait();
  expect(host.textContent).toContain('4 gifts · Known subtotal $2,100 · 2 amounts missing');
  expect(host.querySelector('.giving-recipients')?.textContent).toContain(
    'Known subtotal · 1 amount missing',
  );
});

it('shows years held even when a restricted reader cannot open the source', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () =>
      Response.json({
        data: {
          rows: [],
          years: [2024, 2025],
          year: 2025,
          more: false,
          total: 0,
          coverage: {
            revenue: [
              { year: 2024, source: null },
              { year: 2025, source: 'https://www.lrl.mn.gov/' },
            ],
          },
        },
      }),
    ),
  );
  await act(async () => {
    navigate('/research/pcr?tab=sources-and-coverage');
    root.render(<ResearchTopic topic="pcr" />);
  });
  await wait();
  const row = Array.from(host.querySelectorAll('tr')).find((r) =>
    r.textContent?.includes('Department of Revenue'),
  );
  expect(row?.textContent).toContain('2024, 2025');
  expect(row?.querySelectorAll('a')).toHaveLength(1);
  expect(row?.querySelector('a')?.textContent).toContain('2025');
});

it('ranks giving separately from refunds and shows incomplete filed amounts', async () => {
  const scope = { ...result('donors', 'individuals'), total: 1, has_more: false };
  const row = {
    ...scope.findings[0],
    title: 'Terry Example',
    fields: {
      total_giving: '40',
      total_giving_missing: 1,
      records: 4,
      cash: '25',
      cash_count: 1,
      cash_missing: 0,
      in_kind_value: '12',
      in_kind_value_count: 2,
      in_kind_value_missing: 1,
      refunds: '8',
      refunds_count: 2,
      refunds_missing: 1,
      refunds_covered: true,
      unclassified_gifts: 1,
      employer_as_filed: 'Example',
      person_id: null,
    },
    employers_as_filed: ['Example'],
    path: '/research/donors?tab=giving-history&subject=Terry',
  };
  vi.stubGlobal('fetch', async () =>
    Response.json({
      data: { ...scope, tabs: [{ id: 'individuals', label: 'Individuals' }], findings: [row] },
    }),
  );
  await act(async () => {
    navigate('/research/donors?tab=individuals&year=2026');
    root.render(<ResearchTopic topic="donors" />);
  });
  await wait();
  const table = host.querySelector('table');
  expect(Array.from(table?.querySelectorAll('thead th') ?? []).map((th) => th.textContent)).toEqual(
    expect.arrayContaining(['Donor', 'Total giving', 'Cash', 'Reported in-kind value', 'Refunds']),
  );
  const cells = Array.from(table?.querySelectorAll('tbody tr:first-child td') ?? []).map(
    (cell) => cell.textContent,
  );
  expect(cells).toContain('$40Known subtotal · 1 amount missing · 1 gift without a reported form');
  expect(cells).toContain('$12Known subtotal · 1 amount missing');
  expect(cells).toContain('$8Known subtotal · 1 amount missing · 2 refunds');
  expect(table?.textContent).toContain('Filed-name records');
});

it("shows a donor's employer spellings 5 at a time and keeps the Donor column wide", async () => {
  const scope = { ...result('donors', 'individuals'), total: 1, has_more: false };
  const employers = Array.from(
    { length: 12 },
    (_, i) => `Employer ${String(i + 1).padStart(2, '0')}`,
  );
  const row = {
    ...scope.findings[0],
    title: 'Terry Example',
    fields: {
      total_giving: '40',
      records: 4,
      cash: '40',
      cash_count: 4,
      refunds_covered: true,
      employer_as_filed: employers.join(' · '),
      person_id: null,
    },
    employers_as_filed: employers,
    path: '/research/donors?tab=giving-history&subject=Terry',
  };
  vi.stubGlobal('fetch', async () =>
    Response.json({
      data: { ...scope, tabs: [{ id: 'individuals', label: 'Individuals' }], findings: [row] },
    }),
  );
  await act(async () => {
    navigate('/research/donors?tab=individuals&year=2026');
    root.render(<ResearchTopic topic="donors" />);
  });
  await wait();
  const table = host.querySelector('table');
  expect(table?.classList.contains('inv-research-individuals')).toBe(true);
  const cell = () =>
    Array.from(table?.querySelectorAll('tbody td') ?? []).find((td) =>
      td.textContent?.includes('Employer 01'),
    )!;
  const links = () => Array.from(cell().querySelectorAll('a')).map((a) => a.textContent);
  expect(links()).toEqual(employers.slice(0, 5));
  const more = () => cell().querySelector<HTMLButtonElement>('button.inv-employer-more');
  expect(more()?.textContent).toBe('Show 5 more spellings');
  await act(async () => more()!.click());
  expect(links()).toEqual(employers.slice(0, 10));
  expect(more()?.textContent).toBe('Show 2 more spellings');
  await act(async () => more()!.click());
  expect(links()).toEqual(employers);
  expect(more()).toBeNull();
});

it('omits report actions on independent spending even when an old URL carries selection mode', async () => {
  vi.stubGlobal('fetch', async () => Response.json({ data: accountResult(0) }));
  await act(async () => {
    navigate('/research/campaign-finance?tab=expenditures&kind=independent&select=1');
    root.render(<ResearchTopic topic="campaign-finance" />);
  });
  await wait();
  expect(host.textContent).toContain('Filed record 0');
  expect(host.querySelector('input[data-report-choice]')).toBeNull();
  expect(host.querySelector('[aria-label="Report actions"]')).toBeNull();
});

it('searches individual receipts with the year and restores the giver groups after deleting the query', async () => {
  const seen: URL[] = [];
  vi.stubGlobal('fetch', async (input: string) => {
    const url = new URL(input);
    if (url.pathname.endsWith('/account-research')) seen.push(url);
    return Response.json({
      data: {
        ...accountResult(0),
        groups: [{ key: 'individuals', records: 2, missing: 1, amount: '40' }],
      },
    });
  });
  await act(async () => {
    navigate('/research/campaign-finance?tab=contributions&year=2025&q=Example+recipient');
    root.render(<ResearchTopic topic="campaign-finance" />);
  });
  await wait();
  expect(seen.at(-1)?.searchParams.get('category')).toBe('all');
  expect(host.textContent).toContain('Filed record 0');
  const field = host.querySelector<HTMLInputElement>('input[type=search]')!;
  field.focus();
  act(() => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(field, '');
    field.dispatchEvent(new Event('input', { bubbles: true }));
  });
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 300));
  });
  await wait();
  expect(document.activeElement).toBe(field);
  expect(seen.at(-1)?.searchParams.get('year')).toBe('2025');
  expect(seen.at(-1)?.searchParams.get('category')).toBeFalsy();
  expect(host.querySelector('.acct-sort-reserved')).toBeTruthy();
  const shortcut = [...host.querySelectorAll<HTMLAnchorElement>('tbody tr a')].find(
    (a) => a.textContent === 'Individuals',
  )!;
  expect(shortcut.closest('tr')?.textContent).toContain('1 amount missing');
  expect(new URL(shortcut.href).pathname).toBe('/research/donors');
});

it('keeps the donor overview loading and retry actions visible when sources are closed', async () => {
  const pending: ((response: Response) => void)[] = [];
  const fetcher = vi.fn(() => new Promise<Response>((resolve) => pending.push(resolve)));
  vi.stubGlobal('fetch', (input: string) =>
    new URL(input).pathname.endsWith('/research/donors')
      ? fetcher()
      : Promise.resolve(Response.json({ data: {} })),
  );
  await act(async () => {
    navigate('/research/donors');
    root.render(<ResearchTopic topic="donors" />);
  });
  const loading = () =>
    [...host.querySelectorAll('[role=status]')].filter(
      (node) => node.textContent === 'Loading records…',
    );
  const assertLoading = () => {
    expect(loading()).toHaveLength(1);
    expect(loading()[0].closest('details')).toBeNull();
    expect(host.querySelector('[role=alert]')).toBeNull();
  };
  expect(host.querySelector('details.inv-overview-evidence')?.hasAttribute('open')).toBe(false);
  assertLoading();
  for (let attempt = 0; attempt < 2; attempt++) {
    await act(async () => pending.shift()!(new Response(null, { status: 504 })));
    await wait();
    const alerts = host.querySelectorAll('[role=alert]');
    expect(alerts).toHaveLength(1);
    expect(alerts[0].closest('details')).toBeNull();
    expect(alerts[0].textContent).toContain('Couldn’t load the records');
    const retry = alerts[0].querySelector('button')!;
    expect(retry.textContent).toBe('Try again');
    await act(async () => retry.click());
    assertLoading();
  }
  await act(async () =>
    pending.shift()!(
      Response.json({
        data: {
          ...result('donors', 'overview'),
          donor_categories: [
            {
              label: 'Individual contribution',
              key: 'individual',
              amount: '45',
              records: 2,
              missing: 0,
            },
          ],
        },
      }),
    ),
  );
  expect(loading()).toHaveLength(0);
  expect(host.querySelector('[role=alert]')).toBeNull();
  expect(host.querySelector('a[href*="subject=individual"]')?.textContent).toContain(
    'Individual contribution',
  );
  expect(fetcher).toHaveBeenCalledTimes(3);
});

it('replaces a prior donor tab with the requested overview and its source coverage', async () => {
  let finish!: (response: Response) => void;
  vi.stubGlobal('fetch', (input: string) => {
    const url = new URL(input);
    if (!url.pathname.endsWith('/research/donors'))
      return Promise.resolve(Response.json({ data: {} }));
    if (url.searchParams.get('tab') === 'individuals')
      return Promise.resolve(Response.json({ data: result('donors', 'individuals') }));
    return new Promise<Response>((resolve) => {
      finish = resolve;
    });
  });
  await act(async () => {
    navigate('/research/donors?tab=individuals');
    root.render(<ResearchTopic topic="donors" />);
  });
  await wait();
  expect(host.textContent).toContain('Filed record 0');
  await act(async () => navigate('/research/donors'));
  expect(host.querySelector('[aria-label="Find a donor"]')).toBeTruthy();
  expect(host.textContent).not.toContain('Filed record 0');
  expect(host.textContent).toContain('Loading records…');
  await act(async () =>
    finish(
      Response.json({
        data: {
          ...result('donors', 'overview'),
          state: 'unavailable',
          findings: [],
          total: null,
          gaps: ['No published source is available for this list'],
        },
      }),
    ),
  );
  const notes = [...host.querySelectorAll('p')].filter(
    (p) => p.textContent === 'No published source is available for this list',
  );
  expect(notes).toHaveLength(1);
  expect(notes[0].closest('details')).toBeNull();
  expect(host.textContent).not.toContain('Loading records…');
});

it('opens exactly the contribution group shown for the donor search and filing year', async () => {
  const requests: URL[] = [];
  vi.stubGlobal('fetch', async (input: string) => {
    const url = new URL(input);
    requests.push(url);
    const tab = url.searchParams.get('tab');
    return Response.json({
      data:
        tab === 'individuals'
          ? { ...result('donors', tab), findings: [], total: 0 }
          : {
              ...result('donors', 'overview'),
              giving_years: [2026, 2025],
              donor_categories: [
                {
                  label: 'Individual contribution',
                  key: 'individual',
                  amount: '45',
                  records: 2,
                  missing: 0,
                },
              ],
            },
    });
  });
  await act(async () => {
    navigate('/research/donors?name=Example&year=2025');
    root.render(<ResearchTopic topic="donors" />);
  });
  await wait();
  const card = Array.from(host.querySelectorAll('a')).find((a) =>
    a.textContent?.includes('Individual contribution'),
  );
  expect(card).toBeTruthy();
  const params = new URL(card!.href).searchParams;
  expect([params.get('subject'), params.get('q'), params.get('year')]).toEqual([
    'individual',
    'Example',
    '2025',
  ]);
  expect(
    requests.some(
      (u) =>
        (!u.searchParams.get('tab') || u.searchParams.get('tab') === 'overview') &&
        u.searchParams.get('q') === 'Example' &&
        u.searchParams.get('year') === '2025',
    ),
  ).toBe(true);
  expect(host.textContent).not.toContain('Browse records and sources');
});

it('distinguishes a missing original page from an original that can be retried', async () => {
  const { SourceDocument } = await import('../investigation/SourceDocument');
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(new Response(null, { status: 404 }))
    .mockResolvedValueOnce(new Response(null, { status: 503 }));
  vi.stubGlobal('fetch', fetcher);
  await act(async () => {
    root.render(<SourceDocument id="missing-original" />);
  });
  await wait();
  expect(host.querySelector('h1')?.textContent).toBe('No original page with this address');
  expect(host.textContent).not.toContain('Try again');
  await act(async () => {
    root.render(<SourceDocument id="temporarily-unavailable" />);
  });
  await wait();
  expect(host.textContent).toContain('Try again');
});

it.each([
  ['pcr', 'candidate-committees', 'Party units', 'party-units'],
  ['campaign-finance', 'candidate-committees', 'Party units', 'party-units'],
])(
  'keeps a failed %s tab switch from labelling old candidate rows as party records',
  async (topic, start, label, next) => {
    vi.stubGlobal('fetch', async (input: string) => {
      const u = new URL(input);
      if (u.searchParams.get('tab') === next)
        return Response.json({ detail: 'Unavailable' }, { status: 503 });
      return Response.json({
        data: {
          ...accountResult(0),
          year: 2026,
          years: [2026],
          total: 1,
          rows: [
            {
              name: 'Candidate account only',
              registration: '18334',
              participation: 'Signed',
              kind: 'candidate',
              amount: '100',
              year: 2026,
            },
          ],
        },
      });
    });
    await act(async () => {
      navigate('/research/' + topic + '?tab=' + start);
      root.render(<ResearchTopic topic={topic} />);
    });
    await wait();
    expect(host.textContent).toContain('Candidate account only');
    const tab = Array.from(host.querySelectorAll<HTMLElement>('[role="tab"]')).find(
      (t) => t.textContent === label,
    )!;
    await act(async () => tab.click());
    await wait();
    expect(host.querySelector('[role="alert"]')?.textContent).toContain('couldn’t be loaded');
    expect(host.textContent).not.toContain('Candidate account only');
  },
);

it('keeps earlier name matches labelled and inactive when a new search fails', async () => {
  vi.stubGlobal('fetch', async (input: string) => {
    const u = new URL(input);
    if (u.searchParams.get('q') === 'Second')
      return Response.json({ detail: 'Unavailable' }, { status: 503 });
    return Response.json({
      data: {
        ...accountResult(0),
        year: 2026,
        years: [2026],
        total: 1,
        rows: [
          {
            name: 'First candidate',
            registration: '18334',
            participation: 'Signed',
            kind: 'candidate',
            year: 2026,
          },
        ],
      },
    });
  });
  await act(async () => {
    navigate('/research/pcr?tab=candidate-committees&q=First');
    root.render(<ResearchTopic topic="pcr" />);
  });
  await wait();
  expect(host.textContent).toContain('First candidate');
  await act(async () => navigate('/research/pcr?tab=candidate-committees&q=Second'));
  await wait();
  expect(host.textContent).toContain('Showing previous results for “First”');
  expect(host.querySelector('[inert]')?.textContent).toContain('First candidate');
  expect(host.querySelector('[role="alert"]')?.textContent).toContain('Try again');
});

it("lists a committee's referred bills as one wrapping list, behind a count when there are more than 3", async () => {
  const scope = { ...result('bills', 'committees'), total: 2, has_more: false };
  const committee = (title: string, bills: string[]) => ({
    ...scope.findings[0],
    id: title,
    title,
    fields: { chamber: 'House', members: 14, bills_referred: bills.length },
    referred_bills: bills,
  });
  const many = ['2025-HF1063', '2025-HF1101', '2025-HF1132', '2025-SF0042', '2025-SF0907'];
  vi.stubGlobal('fetch', async () =>
    Response.json({
      data: {
        ...scope,
        tabs: [{ id: 'committees', label: 'Committees' }],
        findings: [committee('Agriculture', many), committee('Rules', ['2025-HF0005'])],
      },
    }),
  );
  await act(async () => {
    navigate('/research/bills?tab=committees');
    root.render(<ResearchTopic topic="bills" />);
  });
  await wait();
  const rows = Array.from(host.querySelectorAll('tbody tr'));
  const disclosure = rows[0].querySelector('details.inv-referred-bills');
  expect(disclosure?.querySelector('summary')?.textContent).toBe('5 bills');
  const list = disclosure?.querySelector(':scope > ul.inv-referred-bill-list');
  expect(Array.from(list?.querySelectorAll('li > a') ?? []).map((a) => a.textContent)).toEqual([
    'HF 1063',
    'HF 1101',
    'HF 1132',
    'SF 42',
    'SF 907',
  ]);
  expect(rows[1].querySelector('details')).toBeNull();
  expect(rows[1].querySelector('ul.inv-referred-bill-list > li > a')?.textContent).toBe('HF 5');
});

it('keeps keyboard focus on Sort by after the new order loads', async () => {
  let release: () => void = () => {};
  const fetcher = vi.fn(async (input: string) => {
    const u = new URL(input);
    if (u.pathname.endsWith('/documented-authors')) return Response.json({ data: { authors: [] } });
    const sort = u.searchParams.get('sort') ?? '';
    // Hold the second order so the list is swapped out while it loads.
    if (sort) await new Promise<void>((resolve) => (release = resolve));
    return Response.json({
      data: {
        ...result('bills', 'votes'),
        scope: { kind: 'research', topic: 'bills', tab: 'votes', q: '', sort },
        sort_options: [
          { id: '', label: 'Newest first' },
          { id: 'close', label: 'Closest vote first' },
        ],
      },
    });
  });
  vi.stubGlobal('fetch', fetcher);
  await act(async () => {
    navigate('/research/bills?tab=votes');
    root.render(<ResearchTopic topic="bills" />);
  });
  await wait();
  const menu = () =>
    [...host.querySelectorAll('select')].find((el) =>
      [...el.options].some((o) => o.value === 'close'),
    );
  menu()!.focus();
  await act(async () => {
    menu()!.value = 'close';
    menu()!.dispatchEvent(new Event('change', { bubbles: true }));
  });
  await wait();
  expect(new URLSearchParams(location.search).get('sort')).toBe('close');
  await act(async () => release());
  await wait();
  expect(menu()?.value).toBe('close');
  expect(document.activeElement).toBe(menu());
});

it('does not pull focus to Sort by when the reader leaves before the picked order loads', async () => {
  const fetcher = vi.fn(async (input: string) => {
    const u = new URL(input);
    if (u.pathname.endsWith('/documented-authors')) return Response.json({ data: { authors: [] } });
    const sort = u.searchParams.get('sort') ?? '';
    // The picked order never arrives, as when its load stalls or fails.
    if (sort) await new Promise<void>(() => {});
    return Response.json({
      data: {
        ...result('bills', 'votes'),
        scope: { kind: 'research', topic: 'bills', tab: 'votes', q: '', sort },
        sort_options: [
          { id: '', label: 'Newest first' },
          { id: 'close', label: 'Closest vote first' },
        ],
      },
    });
  });
  vi.stubGlobal('fetch', fetcher);
  await act(async () => {
    navigate('/research/bills?tab=votes');
    root.render(<ResearchTopic topic="bills" />);
  });
  await wait();
  const menu = () =>
    [...host.querySelectorAll('select')].find((el) =>
      [...el.options].some((o) => o.value === 'close'),
    );
  menu()!.focus();
  await act(async () => {
    menu()!.value = 'close';
    menu()!.dispatchEvent(new Event('change', { bubbles: true }));
  });
  await wait();
  expect(menu()).toBeUndefined();
  // The reader goes Back to the first order, whose rows are already held.
  await act(async () => navigate('/research/bills?tab=votes'));
  await wait();
  expect(menu()?.value).toBe('');
  expect(document.activeElement).not.toBe(menu());
});

it('offers Save search for a filter or Every author, never a sort alone, and gives each Legislation tab its own notes and sources', async () => {
  vi.stubGlobal('fetch', async (input: string) => {
    const url = new URL(input);
    if (url.pathname.endsWith('/documented-authors'))
      return Response.json({ data: { authors: [{ id: 'jane', name: 'Jane Author' }] } });
    if (!url.pathname.endsWith('/research/bills')) return Response.json({ data: { saved: false } });
    const tab = url.searchParams.get('tab') || 'overview';
    return Response.json({
      data: {
        ...result('bills', tab),
        sort_options:
          tab === 'bills'
            ? [
                { id: '', label: 'Latest action first' },
                { id: 'num', label: 'Bill number' },
              ]
            : [],
        updates:
          tab === 'votes'
            ? [{ label: 'Roll calls · session 2025–26', verb: 'updated', date: '2026-12-08' }]
            : [{ label: 'Bills', verb: 'updated', date: '2026-12-08' }],
      },
    });
  });
  const saveButton = () =>
    [...host.querySelectorAll('button')].some((b) => b.textContent?.includes('Save search'));
  await act(async () => {
    navigate('/research/bills?tab=bills&sort=num');
    root.render(<ResearchTopic topic="bills" />);
  });
  await wait();
  const sort = [...host.querySelectorAll('label')].find((l) =>
    l.textContent?.startsWith('Sort by'),
  );
  expect(sort?.querySelector('select')?.value).toBe('num');
  expect(saveButton()).toBe(false);
  expect(host.textContent).not.toContain('Legislative service is a separate record');
  expect(document.body.textContent).toContain('Bills · updated');
  await act(async () => navigate('/research/bills?tab=authors'));
  await wait();
  expect(saveButton()).toBe(true);
  expect(host.textContent).toContain('a matching name is not enough');
  await act(async () => navigate('/research/bills?tab=votes'));
  await wait();
  expect(host.textContent).toContain('Recorded roll calls · session 2025–26');
  expect(host.textContent).toContain('Bills without a recorded roll call have none listed here');
  expect(host.textContent).toContain('Roll calls · session 2025–26 · updated');
});

it('drops the Bills sort when By author moves to Every author, which offers none', async () => {
  const requests: URL[] = [];
  vi.stubGlobal('fetch', async (input: string) => {
    const url = new URL(input);
    if (url.pathname.endsWith('/documented-authors'))
      return Response.json({ data: { authors: [{ id: 'jane', name: 'Jane Author' }] } });
    requests.push(url);
    return Response.json({ data: result('bills', url.searchParams.get('tab') || 'bills') });
  });
  await act(async () => {
    navigate('/research/bills?tab=bills&sort=num');
    root.render(<ResearchTopic topic="bills" />);
  });
  await wait();
  const by = [...host.querySelectorAll('select')].find((el) =>
    el.textContent?.includes('Every author'),
  )!;
  await act(async () => {
    by.value = 'any';
    by.dispatchEvent(new Event('change', { bubbles: true }));
  });
  await wait();
  const address = new URLSearchParams(window.location.search);
  expect(address.get('tab')).toBe('authors');
  expect(address.has('sort')).toBe(false);
  expect(requests.at(-1)?.searchParams.get('sort') ?? '').toBe('');
});

it('shows the active Bills search result before an Alethical summary exists', async () => {
  const response = result('bills', 'bills');
  const official = 'https://www.revisor.mn.gov/bills/95/2027/0/SF/2483/';
  vi.stubGlobal('fetch', async (input: string) => {
    const url = new URL(input);
    if (url.pathname.endsWith('/documented-authors'))
      return Response.json({ data: { authors: [] } });
    expect(url.searchParams.get('q')).toBe('SF2483');
    return Response.json({
      data: {
        ...response,
        findings: [
          {
            ...response.findings[0],
            title: 'Local road funding modified.',
            path: '/bills/95-2027-SF2483',
            fields: { bill: '95-2027-SF2483', chamber: 'senate', status: 'Introduced' },
            summary_available: false,
            official_bill_url: official,
          },
        ],
      },
    });
  });
  await act(async () => {
    navigate('/research/bills?tab=bills&q=SF2483');
    root.render(<ResearchTopic topic="bills" />);
  });
  await wait();
  const row = host.querySelector('tbody tr')!;
  expect(row.querySelector('a')?.textContent).toBe('Local road funding modified.');
  expect(row.querySelector('a')?.getAttribute('href')).toContain('/bills/95-2027-SF2483?from=');
  const unavailable = row.querySelector('.f-bill-summary-unavailable')!;
  expect(unavailable.textContent).toContain('Summary unavailable');
  expect(unavailable.querySelector('a')?.getAttribute('href')).toBe(official);
});

it('keeps the spending cards separate from matching names and preserves the selected year', async () => {
  const rootPath = '/research/lobbying';
  vi.stubGlobal('fetch', async (input: string) => {
    const u = new URL(input);
    if (u.pathname.endsWith('/directory')) {
      expect(u.searchParams.get('q')).toBe('Chamber');
      return Response.json({
        data: {
          total: 1,
          next_offset: null,
          rows: [
            {
              name: 'Minnesota Chamber of Commerce',
              kind: 'association',
              path: '/lobbying/principals/444',
              id: '444',
            },
          ],
        },
      });
    }
    expect(u.searchParams.has('q')).toBe(false);
    return Response.json({
      data: {
        findings: ['2025', '2024'].map((title) => ({
          title,
          fields: {
            registered_lobbyists: 5,
            represented_organizations: 7,
            represented_with_spending: 5,
          },
          citations: [],
        })),
      },
    });
  });
  await act(async () => {
    navigate(rootPath + '?year=2024&q=Chamber');
    root.render(<ResearchTopic topic="lobbying" />);
  });
  await wait();
  const links = [...host.querySelectorAll<HTMLAnchorElement>('a')];
  const url = (text: string) => new URL(links.find((a) => a.textContent === text)!.href);
  expect(url('Minnesota Chamber of Commerce').pathname).toBe('/lobbying/principals/444');
  expect(url('Minnesota Chamber of Commerce').searchParams.get('from')).toBe(
    rootPath + '?year=2024&q=Chamber',
  );
  expect(url('Registered lobbyists').searchParams.get('tab')).toBe('lobbyists');
  expect(url('Organizations represented').searchParams.get('represented')).toBe('true');
  const spent = url('Organizations with reported spending');
  expect(spent.searchParams.get('reporting_status')).toBe('reported');
  expect(spent.searchParams.get('year')).toBe('2024');
  expect(host.querySelector('details.lb-browse')?.hasAttribute('open')).toBe(false);
  expect(host.querySelectorAll('.lb-match-list li')).toHaveLength(1);
});

it('switches the lobbying overview to distinct reporters across years and back', async () => {
  const fetcher = vi.fn(async () =>
    Response.json({
      data: {
        state: 'ready',
        lobbying_all_years: {
          registered_lobbyists: 2,
          represented_organizations: 5,
          represented_with_spending: 4,
        },
        findings: ['2024', '2023'].map((title, i) => ({
          title,
          fields: {
            registered_lobbyists: 2,
            represented_organizations: 5,
            represented_with_spending: 3 - i,
          },
          citations: [],
        })),
      },
    }),
  );
  vi.stubGlobal('fetch', fetcher);
  await act(async () => {
    navigate('/research/lobbying');
    root.render(<ResearchTopic topic="lobbying" />);
  });
  await wait();
  const filter = host.querySelector<HTMLSelectElement>('.lb-filter select')!;
  expect([...filter.options].map((o) => o.text)).toEqual(['All years', '2024', '2023']);
  expect(filter.value).toBe('2024');
  const counts = () =>
    [...host.querySelectorAll('.inv-topic-overview dd')].map((el) => el.textContent);
  expect(counts()).toEqual(['2', '5', '3 of 5']);
  await chooseLobbyingFilter(0, 'all');
  expect(new URL(location.href).searchParams.get('year')).toBe('all');
  expect(counts()).toEqual(['2', '5', '4 of 5']);
  expect(host.querySelector('.inv-topic-overview h2')?.textContent).toContain('All years');
  const cards = [...host.querySelectorAll<HTMLAnchorElement>('.inv-topic-overview a')].map(
    (a) => new URL(a.href).searchParams,
  );
  expect(cards[0].get('tab')).toBe('lobbyists');
  expect(cards[0].has('year')).toBe(false);
  for (const card of cards.slice(1)) {
    expect(card.get('represented')).toBe('true');
    expect(card.get('year')).toBe('all');
    expect(card.get('from')).toContain('year=all');
  }
  expect(cards[1].has('reporting_status')).toBe(false);
  expect(cards[2].get('reporting_status')).toBe('reported');
  expect([...host.querySelectorAll('.lb-browse a')].map((a) => a.textContent)).toEqual([
    '2024',
    '2023',
  ]);
  await chooseLobbyingFilter(0, '2023');
  expect(counts()).toEqual(['2', '5', '2 of 5']);
  expect(fetcher).toHaveBeenCalledTimes(1);
});

it('opens the current register for spending years before the personal gift files', async () => {
  vi.stubGlobal('fetch', async (input: string) => {
    if (new URL(input).pathname.endsWith('/directory'))
      return Response.json({
        data: {
          total: 1,
          rows: [
            {
              name: 'Example Lobbyist',
              kind: 'lobbyist',
              path: '/lobbying/lobbyists/101',
              id: '101',
            },
          ],
        },
      });
    return Response.json({
      data: {
        state: 'ready',
        findings: [
          {
            title: '2014',
            fields: {
              registered_lobbyists: 1,
              represented_organizations: 1,
              represented_with_spending: 0,
            },
            citations: [],
          },
        ],
      },
    });
  });
  await act(async () => {
    navigate('/research/lobbying?q=Example&year=2014');
    root.render(<ResearchTopic topic="lobbying" />);
  });
  await wait();
  for (const label of ['Registered lobbyists', 'Example Lobbyist']) {
    const a = [...host.querySelectorAll('a')].find((a) => a.textContent === label)!;
    expect(new URL(a.href).searchParams.has('year')).toBe(false);
  }
});
it('distinguishes a source outage from no report for the selected year', async () => {
  vi.stubGlobal('fetch', async () =>
    Response.json({ data: { state: 'unavailable', findings: [] } }),
  );
  await act(async () => {
    navigate('/research/lobbying?year=2024');
    root.render(<ResearchTopic topic="lobbying" />);
  });
  await wait();
  expect(host.textContent).toContain('Couldn’t load reporting years');
  expect(host.textContent).not.toContain('No spending report held');
});

async function chooseLobbyingFilter(index: number, value: string) {
  const el = host.querySelectorAll<HTMLSelectElement>('.lb-filter select')[index];
  await act(async () => {
    el.value = value;
    el.dispatchEvent(new Event('change', { bubbles: true }));
  });
  await wait();
}
it('recovers an empty later page without losing the lobbying query or period', async () => {
  const seen: URLSearchParams[] = [];
  vi.stubGlobal('fetch', async (input: string) => {
    const u = new URL(input);
    if (u.pathname.endsWith('/directory')) seen.push(u.searchParams);
    return Response.json({ data: { rows: [], total: 2, year: 2025, sources: {} } });
  });
  await act(async () => {
    navigate('/research/lobbying?tab=lobbyists&q=Ward&sort=documented&year=2025&offset=25');
    root.render(<ResearchTopic topic="lobbying" />);
  });
  await wait();
  expect(host.textContent).not.toContain('26–2');
  expect(host.textContent).toContain('No results on this page');
  const first = [...host.querySelectorAll('button')].find((b) => b.textContent === 'First page');
  await act(async () => first!.click());
  await wait();
  const params = seen.at(-1)!;
  expect(params.get('offset')).toBe('0');
  expect(params.get('q')).toBe('Ward');
  expect(params.get('sort')).toBe('documented');
  expect(params.get('year')).toBe('2025');
});

it('keeps a documented subtotal unranked on whole-card links and passes the sort and year to the directory', async () => {
  const seen: URLSearchParams[] = [];
  vi.stubGlobal('fetch', async (input: string) => {
    const u = new URL(input);
    if (!u.pathname.endsWith('/directory')) return Response.json({ data: { rows: [] } });
    seen.push(u.searchParams);
    const a = {
      kind: 'lobbyist',
      id: '101',
      path: '/lobbying/lobbyists/101',
      name: 'A Lobbyist',
      recipient_count: 3,
      contributions: null,
      partial_contributions: '100000',
      contribution_status: 'incomplete',
    };
    const b = {
      ...a,
      id: '102',
      name: 'B Lobbyist',
      path: '/lobbying/lobbyists/102',
      recipient_count: 1,
      contributions: '500',
      partial_contributions: null,
      contribution_status: 'reported',
    };
    return Response.json({
      data: {
        sources: {},
        year: Number(u.searchParams.get('year')) || null,
        finance: {
          available_years: [2026, 2025],
          eligible_count: 1,
          partial_count: 1,
        },
        total: 2,
        rows: u.searchParams.get('sort') === 'contributions' ? [b, a] : [a, b],
      },
    });
  });
  await act(async () => {
    navigate('/research/lobbying?tab=lobbyists&sort=contributions&offset=25');
    root.render(<ResearchTopic topic="lobbying" />);
  });
  await wait();
  const cards = () => [...host.querySelectorAll<HTMLAnchorElement>('.lb-person-card')];
  expect(host.querySelector('.lb-filter option[value=contributions]')?.textContent).toBe(
    'Most contributed (verified)',
  );
  expect(cards()[0].textContent).toContain('1 recipient');
  expect(cards()[1].textContent).toContain('$100,000 · Partial');
  expect(host.textContent).toContain(
    '1 of 2 ranked by verified total. Partial amounts are unranked',
  );
  await chooseLobbyingFilter(0, '2025');
  expect(seen.at(-1)?.get('year')).toBe('2025');
  expect(seen.at(-1)?.get('offset')).toBe('0');
  expect(new URL(cards()[0].href).searchParams.get('year')).toBe('2025');
  await chooseLobbyingFilter(1, 'documented');
  expect(seen.at(-1)?.get('sort')).toBe('documented');
  expect(seen.at(-1)?.get('year')).toBe('2025');
  expect(cards()[0].textContent).toContain('$100,000 · Partial');
  expect(host.textContent).toContain('2 of 2 with amounts · 1 verified · 1 partial');
  expect(host.textContent).toContain(
    'Ranks verified totals and partial amounts together from highest to lowest',
  );
  expect(host.textContent).not.toContain('Partial amounts are unranked');
  await chooseLobbyingFilter(1, 'name');
  expect(cards()[0].textContent).toContain('A Lobbyist');
  await chooseLobbyingFilter(0, '');
  expect(seen.at(-1)?.has('year')).toBe(false);
  expect(seen.at(-1)?.get('sort')).toBe('name');
  expect(new URL(cards()[0].href).searchParams.get('from')).toBe(
    location.pathname + location.search,
  );
});

it('keeps year options usable without retaining stale lobbyist cards during a directory reload', async () => {
  const data = {
    year: null,
    finance: { available_years: [2026, 2025] },
    sources: {},
    rows: [
      {
        id: '123',
        name: 'Example Lobbyist',
        kind: 'lobbyist',
        path: '/lobbying/lobbyists/123',
        contributions: '1250',
      },
    ],
    total: 1,
  };
  let finish!: (response: Response) => void;
  vi.stubGlobal('fetch', async (input: string) => {
    const url = new URL(input);
    if (!url.pathname.endsWith('/directory')) return Response.json({ data: { rows: [] } });
    return url.searchParams.get('year') === '2025'
      ? new Promise<Response>((resolve) => {
          finish = resolve;
        })
      : Response.json({ data });
  });
  await act(async () => {
    navigate('/research/lobbying?tab=lobbyists');
    root.render(<ResearchTopic topic="lobbying" />);
  });
  await wait();
  expect(host.querySelectorAll('select')[1].value).toBe('name');
  expect(host.textContent).toContain('$1,250');
  await chooseLobbyingFilter(0, '2025');
  expect([...host.querySelectorAll('select')[0].options].map((option) => option.value)).toEqual([
    '',
    '2026',
    '2025',
  ]);
  expect(host.textContent).not.toContain('$1,250');
  expect(host.textContent).toContain('Loading lobbyists');
  await act(async () =>
    finish(
      Response.json({
        data: { ...data, year: 2025, rows: [{ ...data.rows[0], contributions: '200' }] },
      }),
    ),
  );
  expect(host.textContent).toContain('$200');
});

it('requests all association years without a second overview request or dropping filters', async () => {
  const seen: URL[] = [];
  vi.stubGlobal('fetch', async (input: string) => {
    const u = new URL(input);
    seen.push(u);
    const all = u.searchParams.get('year') === 'all';
    return Response.json({
      data: {
        sources: {},
        source_years: [2025, 2024],
        year: all ? null : 2025,
        rankable_count: 0,
        total: 1,
        rows: [
          {
            kind: 'association',
            id: '20',
            name: 'Example',
            path: '/lobbying/principals/20',
            spending: all ? '300' : '200',
            reported_years: 2,
            available_years: 2,
          },
        ],
      },
    });
  });
  await act(async () => {
    navigate(
      '/research/lobbying?tab=lobbying-associations&sort=spending&industry=Education&reporting_status=reported',
    );
    root.render(<ResearchTopic topic="lobbying" />);
  });
  await wait();
  expect(host.querySelector<HTMLSelectElement>('.lb-filter select')?.value).toBe('2025');
  expect(host.textContent).toContain('Annual lobbying spending');
  await chooseLobbyingFilter(0, 'all');
  expect(seen.every((u) => u.pathname.endsWith('/directory'))).toBe(true);
  const q = seen.at(-1)!.searchParams;
  expect([q.get('year'), q.get('sort'), q.get('industry'), q.get('reporting_status')]).toEqual([
    'all',
    'spending',
    'Education',
    'reported',
  ]);
  expect(host.textContent).toContain('$300');
  expect(host.textContent).toContain('Total lobbying spending');
  expect(host.querySelector('.lb-match-name')?.getAttribute('href')).toContain('?year=all');
  expect(host.textContent).not.toContain('Results are listed by name');
  await chooseLobbyingFilter(1, 'contributions');
  expect(host.textContent).toContain('Results are listed by name');
});

it('keeps the same campaign tabs and opens a specific filed report with the search return link', async () => {
  const path = '/research/campaign-finance?tab=filings&q=Demuth&sort=committee';
  const data = result('campaign-finance', 'filings');
  vi.stubGlobal(
    'fetch',
    vi.fn(async () =>
      Response.json({
        data: {
          ...data,
          title: 'Campaign finance',
          sort_options: [
            { id: '', label: 'Newest filing first' },
            { id: 'committee', label: 'Committee name A–Z' },
          ],
          findings: [
            {
              ...data.findings[0],
              title: 'Pre-General Report',
              path: '/money/committees/19287?year=2026&report=1747&report_snapshot=v1',
              fields: {
                registration: '19287',
                committee: 'Demuth',
                filing_year: 2026,
                filed_date: '2026-12-16',
                period_end: '2026-10-19',
                amendment_index: 1,
              },
            },
          ],
        },
      }),
    ),
  );
  await act(async () => {
    navigate(path);
    root.render(<ResearchTopic topic="campaign-finance" />);
  });
  await wait();
  expect([...host.querySelectorAll('[role=tab]')].map((t) => t.textContent)).toEqual([
    'Overview',
    'Candidate committees',
    'PACs',
    'Party units',
    'Contributions',
    'Expenditures',
    'Filings',
  ]);
  const link = host.querySelector<HTMLAnchorElement>('a[href*="report=1747"]')!;
  expect(new URL(link.href).searchParams.get('from')).toBe(path);
  expect(host.textContent).toContain('Amendment 1');
  expect(host.textContent).toContain('Dec 16, 2026');
});

it.each([
  ['lobbyists&year=2025', null],
  ['lobbyists', 2025],
  ['lobbying-associations&year=all', 2025],
  ['lobbying-associations', 2023],
])('rejects a different reporting period for %s and offers retry', async (tab, year) => {
  vi.stubGlobal('fetch', async () =>
    Response.json({
      data: {
        year,
        source_latest_year: 2025,
        source_years: [2025, 2024],
        total: 1,
        sources: {},
        rows: [
          {
            kind: 'association',
            id: '1',
            name: 'Wrong reporting period',
            path: '/lobbying/principals/1',
          },
        ],
      },
    }),
  );
  await act(async () => {
    navigate('/research/lobbying?tab=' + tab);
    root.render(<ResearchTopic topic="lobbying" />);
  });
  await wait();
  expect(host.textContent).not.toContain('Wrong reporting period');
  expect(host.querySelector('[role=alert] button')).not.toBeNull();
});

it('explains obsolete people filters while rendering only the recognized defaults', async () => {
  vi.stubGlobal('fetch', async () =>
    Response.json({ data: { year: null, total: 0, sources: {}, rows: [] } }),
  );
  await act(async () => {
    navigate('/research/lobbying?tab=lobbyists&year=1999&sort=foo');
    root.render(<ResearchTopic topic="lobbying" />);
  });
  await wait();
  expect(host.textContent).toContain('1999 is unavailable. Showing All years.');
  expect(host.textContent).toContain('That order is unavailable. Using Name.');
});

it.each([2024, null])(
  'accepts the published spending default %s despite newer blank filings',
  async (year) => {
    vi.stubGlobal('fetch', async () =>
      Response.json({
        data: {
          year,
          source_years: [2025, 2024],
          source_latest_year: year,
          total: 0,
          sources: {},
          rows: [],
        },
      }),
    );
    await act(async () => {
      navigate('/research/lobbying?tab=lobbying-associations');
      root.render(<ResearchTopic topic="lobbying" />);
    });
    await wait();
    expect(host.textContent).toContain('No matches');
    expect(host.querySelector('[role=alert]')).toBeNull();
  },
);

it('recovers invalid reporting status without silently changing the selected year', async () => {
  const seen: URL[] = [];
  vi.stubGlobal('fetch', async (input: string) => {
    const url = new URL(input);
    if (url.pathname.endsWith('/directory')) seen.push(url);
    return Response.json({
      data: { year: 2100, source_years: [2024], total: 0, sources: {}, rows: [] },
    });
  });
  await act(async () => {
    navigate('/research/lobbying?tab=lobbying-associations&year=2100&reporting_status=unknown');
    root.render(<ResearchTopic topic="lobbying" />);
  });
  await wait();
  expect(seen.at(-1)?.searchParams.has('reporting_status')).toBe(false);
  expect(host.textContent).toContain('That reporting status is unavailable');
  expect(host.textContent).toContain('no spending reports for 2100');
});

it.each(['campaign-finance', 'pcr'])(
  'pages All years in %s without dropping query or leaking annual cursors',
  async (topic) => {
    const seen: URL[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: string) => {
        const u = new URL(input);
        if (u.pathname.endsWith('/account-research') || u.pathname.endsWith('/pcr-accounts'))
          seen.push(u);
        const year = Number(u.searchParams.get('year'));
        return Response.json({
          data: {
            ...accountResult(Number(u.searchParams.get('offset')) || 0),
            year,
            years: [year],
            rows: topic === 'pcr' ? [] : accountResult().rows,
          },
        });
      }),
    );
    const tab = topic === 'pcr' ? 'party-units' : 'expenditures';
    await act(async () => {
      navigate('/research/' + topic + '?tab=' + tab + '&q=Alex&year=2018&version=old&offset=25');
      root.render(<ResearchTopic topic={topic} />);
    });
    await wait();
    const select = host.querySelector<HTMLSelectElement>('.rf-fields select')!;
    const choose = async (value: string) => {
      await act(async () => {
        select.value = value;
        select.dispatchEvent(new Event('change', { bubbles: true }));
      });
      await wait();
    };
    await choose('all');
    const now = new Date().getFullYear();
    expect(location.search).toContain('year=all');
    expect(location.search).not.toMatch(/offset|version/);
    expect(seen.slice(-3).map((u) => u.searchParams.get('year'))).toEqual(
      [now, now - 1, now - 2].map(String),
    );
    expect(seen.slice(-3).every((u) => u.searchParams.get('q') === 'Alex')).toBe(true);
    await act(async () =>
      [...host.querySelectorAll('button')].find((b) => b.textContent === 'Earlier years')!.click(),
    );
    await wait();
    expect(seen.at(-1)?.searchParams.get('year')).toBe(String(now - 5));
    await choose('2020');
    expect(seen.at(-1)?.searchParams.get('year')).toBe('2020');
    expect(location.search).not.toMatch(/through|year=all/);
  },
);
