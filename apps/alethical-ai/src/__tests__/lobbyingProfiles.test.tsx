import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { clearReadCache } from '../api/read';
import { clearYearPayments } from '../pages/committee/useYearPayments';
import { Lobbyist } from '../pages/Lobbyist';
import { Principal } from '../pages/Principal';
import { matchRoute } from '../routes';
import { navigate } from '../router';
import { BOARD_DIRECTORY } from '../sourceLinks';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
vi.mock('../auth/session', () => ({
  useResearchSession: () => ({
    canEdit: true,
    apiBaseUrl: 'https://api.example.test',
    accessToken: 'token',
  }),
}));

const payment = {
  year: 2025,
  record_number: 7,
  received_on: '2025-10-27',
  amount: '200',
  in_kind: 'No',
  filing_url: 'https://cfb.mn.gov/report.pdf',
  path: '/money/committees/444?year=2025&tab=lobbyists&release_id=abcdef&record_number=7',
};
const base = {
  state: 'reported',
  copied_at: '2026-08-29T11:00:00Z',
  sources: { expenditures: BOARD_DIRECTORY },
  activity: [],
};
const person = {
  ...base,
  registration_number: '123',
  name: 'Example, Jordan',
  year: null,
  from_year: 2025,
  through_year: 2026,
  partial_year: 2026,
  principals: {
    rows: [
      {
        entity_id: 43,
        name: 'Example Association',
        position: 1,
        linkable: true,
        observed_at: '2026-08-20T12:00:00Z',
      },
    ],
  },
  past_organizations: {
    rows: [
      {
        entity_id: 333,
        snapshot_id: 'prior',
        principal_name: 'Earlier Group',
        copied_at: '2025-01-31T18:00:00Z',
        path: null,
        source_url: null,
      },
    ],
  },
  contributions: {
    contributions: '150',
    contribution_status: 'reported',
    recipient_count: 1,
    available_years: [2026, 2025],
    recipients: [
      {
        registration_number: '444',
        name: 'Example Committee',
        amount: '150',
        payments: [
          payment,
          {
            ...payment,
            year: 2026,
            record_number: 10,
            received_on: '2026-03-17',
            amount: '-50',
            filing_url: null,
            path: null,
          },
        ],
      },
    ],
  },
};
const association = {
  ...base,
  entity_id: 43,
  name: 'Example Association',
  year: 2024,
  source_latest_year: 2025,
  spending: {
    state: 'reported',
    rows: [{ year: 2024, total_spent: '0', record_number: 31 }],
  },
  annual: { spending: '0', explanation: null },
  classification: { type: 'Association', industry: 'Education' },
  lobbyists: {
    state: 'reported',
    rows: [
      {
        registration_number: '123',
        name: person.name,
        principal_name_as_listed: 'Example Association',
        principal_name_differs: false,
      },
    ],
  },
  past_lobbyists: { rows: [] },
  campaign: {
    accounts: [
      {
        registration_number: '4848',
        name: 'Annual Fund',
        relationship: 'owned',
        proof: { source_url: 'https://board.example.test/ownership' },
      },
    ],
    related: [
      {
        registration_number: '7070',
        name: 'Related PAC',
        relationship: 'affiliated_pac',
      },
    ],
    contributions: '20',
  },
};
let target: HTMLDivElement;
let root: Root;
let requests: string[];
let selected: unknown;
const json = (data: unknown) => new Response(JSON.stringify({ data }), { status: 200 });
beforeEach(() => {
  clearReadCache();
  clearYearPayments();
  target = document.createElement('div');
  document.body.append(target);
  root = createRoot(target);
  requests = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const url = new URL(input);
      requests.push(url.pathname + url.search);
      if (url.pathname.includes('/finance/research/lobbying/')) return json(selected);
      if (url.pathname.endsWith('/payments')) {
        const incoming = url.searchParams.get('direction') === 'received';
        return json({
          state: 'reported',
          page: { has_more: false },
          release_id: 'abcdef',
          payments: incoming
            ? [
                {
                  record_number: 4,
                  receipt_type: 'Contribution',
                  contributor_type: 'Individual',
                  contributor: 'Reported Contributor',
                  amount: '30',
                  received_on: '2024-10-01',
                },
              ]
            : [
                {
                  record_number: 5,
                  expenditure_type: 'Contribution',
                  affected_committee_name: 'Reported Recipient',
                  amount: '20',
                  paid_on: '2024-10-04',
                },
                {
                  record_number: 6,
                  expenditure_type: 'Expenditure',
                  vendor_name: 'Station Name',
                  amount: '10',
                  paid_on: '2024-10-03',
                  matching_invoice: { key: 'file-1', version: 'v', page: 2 },
                },
              ],
        });
      }
      return new Response('', { status: 404 });
    }),
  );
});
afterEach(() => {
  act(() => root.unmount());
  target.remove();
  vi.unstubAllGlobals();
});
async function render(path: string, record: unknown) {
  selected = record;
  const url = new URL(path, window.location.origin);
  const match = matchRoute(url.pathname)!;
  await act(async () => {
    navigate(path);
    root.render(
      match.route.name === 'lobbyist' ? <Lobbyist match={match} /> : <Principal match={match} />,
    );
  });
}
it('keeps the expanded recipient on return and uses the pinned payment address', async () => {
  await render('/lobbying/lobbyists/123?year=all&from=%2Fresearch%2Flobbying', person);
  expect(requests).toContain('/api/v1/finance/research/lobbying/lobbyists/123');
  expect(target.querySelector('a[href*="/principals/43?year=all"]')).not.toBeNull();
  expect([...target.querySelectorAll('h2')].slice(0, 3).map((h) => h.textContent)).toEqual([
    'Campaign contributions',
    'Organizations represented',
    'Activity',
  ]);
  expect(target.textContent).toContain('All years (2025–2026)');
  expect(target.textContent).toContain('2026 partial');
  expect(target.textContent).toContain('$150 in itemized personal contributions · 1 recipient');
  expect(target.textContent).toMatch(/Listed on the Board roster copied Aug.*20.*2026/);
  expect(target.textContent).toContain('Earlier Group');
  expect(target.querySelector('a[href*="/principals/333"]')).toBeNull();
  const button = target.querySelector<HTMLButtonElement>('.lb-donation-toggle')!;
  expect(button.getAttribute('aria-expanded')).toBe('false');
  await act(async () => button.click());
  expect(target.textContent).toContain('−$50');
  expect(target.textContent).toContain('Refund');
  expect(target.querySelector<HTMLAnchorElement>('.lb-gift-source')?.href).toBe(payment.filing_url);
  const link = new URL(target.querySelector<HTMLAnchorElement>('a.lbl-view')!.href);
  expect(link.searchParams.get('record_number')).toBe('7');
  expect(link.searchParams.get('release_id')).toBe('abcdef');
  expect(link.searchParams.get('year')).toBe('2025');
  const back = link.searchParams.get('from')!;
  expect(back).toContain('recipient=444');
  await render('/lobbying/principals/43?year=2024', association);
  await render(back, person);
  expect(target.querySelector('.lb-donation-toggle')?.getAttribute('aria-expanded')).toBe('true');
  expect(target.querySelector('a.f-back')?.getAttribute('href')).toBe('/research/lobbying');
});
it('keeps a register-only association visible without inventing a total or account', async () => {
  await render('/lobbying/principals/43?year=2024', {
    ...association,
    state: 'no_spending_rows',
    spending: { state: 'no_spending_rows', rows: [] },
    annual: { spending: null, explanation: 'No report held for 2024' },
    campaign: { accounts: [], related: [], explanation: 'No verified account' },
  });
  expect(target.querySelector('h1')?.textContent).toBe('Example Association');
  expect(target.textContent).toContain('No report held for 2024');
  expect(target.textContent).toContain('No verified account');
  expect(target.textContent).not.toContain('$0');
  expect(target.querySelector('a[href*="/lobbyists/123?year=2024"]')).not.toBeNull();
});
it('shows only owned contributions with matching expenses and separate PACs', async () => {
  await render('/lobbying/principals/43?year=2024', association);
  expect(target.textContent).toContain('$0');
  expect(
    target.querySelector('a[href="https://board.example.test/ownership"]')?.textContent,
  ).toContain('Account source');
  expect(target.textContent).toContain('Reported Contributor');
  expect(target.textContent).toContain('Related PAC');
  expect(target.textContent).toContain('$20 in itemized contributions made');
  expect(target.textContent).toContain('Board source directory');
  const tab = (name: string) =>
    [...target.querySelectorAll<HTMLButtonElement>('[role="tab"]')].find(
      (el) => el.textContent === name,
    )!;
  await act(async () => tab('Contributions made').click());
  expect(target.textContent).toContain('Reported Recipient');
  expect(target.textContent).not.toContain('Station Name');
  await act(async () => tab('Expenses').click());
  expect(target.textContent).toContain('Station Name');
  expect(target.querySelector('a.cmt-invoice-link')).not.toBeNull();
  expect(requests.some((s) => s.includes('/committees/7070/payments'))).toBe(false);
});

it('keeps the all-years subtotal above annual recipients and resets the open payment on year change', async () => {
  const partial = {
    contributions: null,
    contribution_status: 'incomplete',
    partial_contributions: '1250',
    recipient_count: 2,
  };
  const gifts = {
    ...person.contributions,
    ...partial,
    all_years: partial,
    annual_summaries: [
      { year: 2026, ...partial, partial_contributions: '1050' },
      {
        year: 2025,
        contributions: '200',
        recipient_count: 1,
        contribution_status: 'reported',
      },
    ],
    recipients: [
      {
        ...person.contributions.recipients[0],
        payments: [payment],
        amount: '200',
        kind: 'candidate_committee',
        registered_office: 'House',
        registered_district: '12B',
      },
      {
        registration_number: '15',
        name: 'Example Political Fund',
        amount: null,
        partial_amount: '1050',
        recipient_type: 'PCF',
        payments: [{ ...payment, year: 2026, amount: '1050' }],
      },
    ],
  };
  await render('/lobbying/lobbyists/123?year=all', {
    ...person,
    contributions: gifts,
  });
  const totals = () =>
    [...target.querySelectorAll('.lb-donation-toggle .lbl-committee-total')].map(
      (el) => el.textContent,
    );
  expect(totals()).toEqual(['$200', '$1,050 · Partial']);
  expect(target.textContent).toContain('Register · House · District 12B');
  expect(target.textContent).toContain('Political committee or fund');
  expect(target.querySelector('.lbl-pay')).toBeNull();
  await act(async () => target.querySelector<HTMLButtonElement>('.lb-donation-toggle')!.click());
  expect(location.search).toContain('recipient=444');
  selected = {
    ...person,
    year: 2025,
    partial_year: null,
    contributions: {
      ...gifts,
      ...gifts.annual_summaries[1],
      partial_contributions: null,
      recipients: [gifts.recipients[0]],
    },
  };
  const choose = (year: string) =>
    [...target.querySelectorAll<HTMLButtonElement>('.lbl-filing-years button')].find((el) =>
      el.textContent?.startsWith(year),
    )!;
  await act(async () => choose('2025').click());
  expect(requests).toContain('/api/v1/finance/research/lobbying/lobbyists/123?year=2025');
  expect(location.search).not.toContain('recipient');
  expect(totals()).toEqual(['$200']);
  expect(target.querySelector('.lbl-pay')).toBeNull();
  expect(target.querySelector('.lbl-summary')?.textContent).toContain('$1,250 · Partial');
  await act(async () => choose('All years').click());
  expect(totals()).toEqual(['$200', '$1,050 · Partial']);
  expect(target.textContent).toContain('Register · House · District 12B');
});
it('keeps the same documented subtotals when itemized payments cannot verify a full amount', async () => {
  const gifts = {
    ...person.contributions,
    contributions: null,
    contribution_status: 'incomplete',
    recipient_count: null,
    all_years: {
      contributions: null,
      partial_contributions: '1250',
      contribution_status: 'incomplete',
      recipient_count: 2,
    },
    annual_summaries: [
      {
        year: 2026,
        contributions: null,
        partial_contributions: '1050',
        contribution_status: 'incomplete',
        recipient_count: null,
      },
    ],
  };
  const headers = () =>
    [...target.querySelectorAll('.lbl-summary strong')].map((el) => el.textContent);
  const profile = { ...person, contributions: gifts };
  await render('/lobbying/lobbyists/123?year=all', profile);
  expect(headers()).toEqual(['$1,250 · Partial']);
  expect(target.querySelector('.lbl-summary')?.textContent).toContain('2 recipients');
  selected = { ...profile, year: 2026 };
  await act(async () =>
    target.querySelector<HTMLButtonElement>('.lbl-filing-years button:nth-child(2)')!.click(),
  );
  expect(headers()).toEqual(['$1,250 · Partial', '$1,050 · Partial']);
  expect(target.querySelector('.lbl-filing-years [aria-pressed=true] span')?.textContent).toBe(
    '$1,050 · Partial',
  );
  expect(target.querySelectorAll('.lbl-summary')[1].textContent).not.toContain('recipient');
});

it('keeps the same lobbyist visible during year changes without old payments or totals under the new year', async () => {
  await render('/lobbying/lobbyists/123?year=all', person);
  const header = target.querySelector('h1');
  const button = [...target.querySelectorAll<HTMLButtonElement>('.lbl-filing-years button')].find(
    (el) => el.textContent === '2025',
  )!;
  let finish!: (response: Response) => void;
  vi.mocked(fetch).mockImplementationOnce(
    () =>
      new Promise<Response>((resolve) => {
        finish = resolve;
      }),
  );
  button.focus();
  await act(async () => button.click());
  expect(target.querySelector('h1')).toBe(header);
  expect(document.activeElement).toBe(button);
  expect(button.getAttribute('aria-pressed')).toBe('true');
  expect(target.textContent).toContain('Example Association');
  expect(target.textContent).toContain('Loading contributions for 2025');
  expect(target.textContent).not.toContain('2026 partial');
  expect(target.querySelector('.lb-donation-toggle')).toBeNull();
  expect(target.querySelectorAll('.lbl-summary')).toHaveLength(1);
  expect(target.querySelector('.lbl-summary')?.textContent).toContain('All years');
  await act(async () => finish(new Response('', { status: 500 })));
  expect(target.querySelector('h1')).toBe(header);
  expect(target.querySelector('.lb-donation-toggle')).toBeNull();
  expect(target.querySelector('#contributions [role=alert]')).not.toBeNull();
  selected = {
    ...person,
    year: 2025,
    partial_year: null,
    contributions: {
      ...person.contributions,
      contributions: '200',
      all_years: person.contributions,
      recipients: [
        {
          ...person.contributions.recipients[0],
          amount: '200',
          payments: [payment],
        },
      ],
    },
  };
  await act(async () =>
    target.querySelector<HTMLButtonElement>('#contributions [role=alert] button')!.click(),
  );
  expect(target.querySelector('h1')).toBe(header);
  expect(target.querySelector('.lb-donation-toggle')?.textContent).toContain('$200');
  expect(target.querySelectorAll('.lbl-summary')[1].textContent).toContain('2025$200');
});

it('does not reuse the previous lobbyist while another registration loads', async () => {
  await render('/lobbying/lobbyists/123', person);
  let finish!: (response: Response) => void;
  vi.mocked(fetch).mockImplementationOnce(
    () =>
      new Promise<Response>((resolve) => {
        finish = resolve;
      }),
  );
  await render('/lobbying/lobbyists/234', null);
  expect(target.textContent).not.toContain('Example, Jordan');
  expect(target.querySelector('.lb-donation-toggle')).toBeNull();
  expect(target.querySelector('[role=status]')).not.toBeNull();
  await act(async () =>
    finish(json({ ...person, registration_number: '234', name: 'New Lobbyist' })),
  );
  expect(target.querySelector('h1')?.textContent).toBe('New Lobbyist');
});

it('shows the requested empty year separately from all-years giving', async () => {
  await render('/lobbying/lobbyists/123?year=2021', {
    ...person,
    year: 2021,
    partial_year: null,
    contributions: {
      ...person.contributions,
      contributions: null,
      recipient_count: null,
      recipients: [],
      contribution_status: 'no_matching_records',
      all_years: person.contributions,
    },
  });
  expect(target.querySelector('.lbl-filing-years [aria-pressed=true]')?.textContent).toBe('2021');
  expect(target.textContent).toContain('$150');
  expect(target.textContent).toContain('No matching payments for filing year 2021');
  expect(target.textContent).not.toContain('$0');
});

it('uses the all-years spending summary, source years and individual filings', async () => {
  const rows = [...association.spending.rows, { year: 2025, total_spent: '90', record_number: 36 }];
  const data = {
    ...association,
    year: null,
    source_years: [2025, 2024, 2023],
    spending: { ...association.spending, rows },
    annual: {
      spending: '90',
      reported_years: 2,
      available_years: 3,
      explanation: 'Totals reported for 2 of 3 years. Missing years are excluded.',
    },
    campaign: {
      ...association.campaign,
      accounts: [{ ...association.campaign.accounts[0], year: 2024 }],
    },
  };
  await render('/lobbying/principals/43?year=all', data);
  expect(requests).toContain('/api/v1/finance/research/lobbying/principals/43?year=all');
  expect(target.querySelector('.lbp-spending-summary')?.textContent).toContain('$90');
  expect(target.textContent).toContain('2 of 3 years');
  expect(target.querySelectorAll('.lbp-filings a')).toHaveLength(2);
  const annualAmounts = () =>
    [...target.querySelectorAll('.lbp-chart .f-bar-row')].map((row) => [
      row.querySelector('.f-bar-label')?.textContent,
      row.querySelector('.f-bar-value')?.textContent,
    ]);
  expect(annualAmounts()).toEqual([
    ['2025', '$90'],
    ['2024', '$0'],
  ]);
  expect(target.textContent).toContain('Includes only years with verified account ownership.');
  expect(requests.some((url) => url.includes('/4848/payments?direction=received&year=2024'))).toBe(
    true,
  );
  expect(requests.some((url) => url.includes('/7070/payments'))).toBe(false);
  await act(async () =>
    target.querySelector<HTMLButtonElement>('.lbp-spending-summary button')!.click(),
  );
  const options = [...target.querySelectorAll<HTMLButtonElement>('.f-dropdown-option')];
  expect(options.map((el) => el.textContent)).toEqual(['All years', '2025', '2024', '2023']);
  selected = { ...association, spending: data.spending };
  await act(async () => options[2].click());
  expect(requests).toContain('/api/v1/finance/research/lobbying/principals/43?year=2024');
  expect(target.querySelector('.lbp-spending-summary')?.textContent).toContain('$0');
  expect(annualAmounts()).toEqual([['2024', '$0']]);
  expect(target.textContent).not.toContain('$90');
});

it.each([
  ['/lobbying/lobbyists/123?year=2025', person],
  ['/lobbying/lobbyists/321', person],
  ['/lobbying/principals/43?year=all', association],
  ['/lobbying/principals/44?year=2024', association],
] as const)('rejects a mismatched research response for %s', async (url, record) => {
  await render(url, record);
  expect(target.querySelector('[role=alert] button')).not.toBeNull();
  expect(target.textContent).not.toContain(record.name);
});

it('shows which period replaced an unsupported year without repeating arbitrary text', async () => {
  await render('/lobbying/lobbyists/123?year=1999', person);
  expect(target.textContent).toContain('1999 is unavailable. Showing All years.');
  await render('/lobbying/principals/43?year=untrusted', {
    ...association,
    year: 2025,
    source_years: [2024, 2025],
  });
  expect(target.textContent).not.toContain('untrusted');
  expect(target.textContent).toContain(
    'The requested year is unavailable. Showing the latest available year.',
  );
});

const linkedActivity = {
  registration: '123',
  entity_id: '43',
  date: '2025-01-01',
  firm: null,
  activity: 'Listed on an agenda',
  note: 'Agenda only',
  client: 'Example',
  lobbyist: 'Example',
  sources: [{ url: 'https://www.house.mn.gov/', label: 'Agenda', page: 1, locator: 'Page 1' }],
};

it.each([
  { activity: null },
  { activity: [{ registration: '123' }] },
  { activity: [{ ...linkedActivity, registration: '321' }] },
  { activity: [{ ...linkedActivity, sources: [{ ...linkedActivity.sources[0], url: 'no URL' }] }] },
  { activity: [{ ...linkedActivity, sources: [{ ...linkedActivity.sources[0], page: {} }] }] },
])('isolates malformed or unrelated profile activity %j', async ({ activity }) => {
  await render('/lobbying/lobbyists/123', { ...person, activity });
  expect(target.textContent).toContain('Couldn’t verify the activity records');
  expect(target.textContent).not.toContain(linkedActivity.activity);
  expect(target.textContent).toContain('$150');
});

it('keeps the cited activity on both linked profiles with a later blank report', async () => {
  await render('/lobbying/lobbyists/123', { ...person, activity: [linkedActivity] });
  expect(target.textContent).toContain(linkedActivity.activity);
  await render('/lobbying/principals/43', {
    ...association,
    source_latest_year: 2024,
    source_years: [2025, 2024],
    activity: [linkedActivity],
  });
  expect(target.textContent).toContain(linkedActivity.activity);
  expect(target.querySelector('a[href="https://www.house.mn.gov/#page=1"]')).not.toBeNull();
});
