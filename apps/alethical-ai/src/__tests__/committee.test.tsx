import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import type { Session } from '@supabase/auth-js';
import type { ResearchAuthClient } from '../auth/supabase';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { App } from '../App';
import { clearReadCache } from '../api/read';
import { SessionProvider } from '../auth/session';
import {
  contributionGroups,
  expenditureGroups,
  groupCountLabel,
  orderedRows,
  reportLabel,
  sortGroups,
  sumAmounts,
  tabOfKind,
  tableTotal,
} from '../pages/committee/data';
import { clearYearPayments } from '../pages/committee/useYearPayments';
import { unavailableFiguresReason } from '../pages/committee/Figures';
import { kindView, stateRows } from '../pages/committee/Breakdowns';
import { navigate } from '../router';
import * as routes from '../routes';
import type { MadePayment, ReceivedPayment } from '../pages/committee/types';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const API = 'https://api.example.test';

function fakeSupabase() {
  const session = {
    access_token: 'token-1',
    user: { id: 'u1', email: 'r@example.test' },
  };
  return {
    auth: {
      getSession: async () => ({
        data: { session: session as unknown as Session },
      }),
      onAuthStateChange: () => ({
        data: { subscription: { unsubscribe() {} } },
      }),
      signOut: async () => ({ error: null }),
    },
  } as unknown as ResearchAuthClient;
}

function received(
  contributor: string,
  type: string,
  amount: string | null,
  on: string | null,
  record: number,
  receipt = 'Contribution',
  registration: string | null = null,
): ReceivedPayment {
  return {
    contributor,
    contributor_registration_number: registration,
    contributor_type: type,
    amount,
    received_on: on,
    receipt_type: receipt,
    in_kind: 'No',
    record_number: record,
  };
}

function made(vendor: string, amount: string | null, on: string, record: number): MadePayment {
  return {
    vendor_name: vendor,
    vendor_city: 'Saint Paul',
    vendor_state: 'MN',
    affected_committee_name: null,
    affected_committee_registration_number: null,
    amount,
    paid_on: on,
    expenditure_type: 'General Expenditure',
    purpose: 'Printing',
    in_kind: 'No',
    record_number: record,
  };
}

const RECEIVED: ReceivedPayment[] = [
  received('Example, Jordan A', 'Individual', '2000.0000', '2026-05-14', 11),
  received('Example, Jordan A', 'Individual', '1500.0000', '2026-01-09', 12),
  received('EXAMPLE, PRIYA', 'Individual', null, null, 13),
  received('EXAMPLE, PRIYA', 'Individual', '250.0000', '2026-02-01', 14),
  received(
    'Example State Central Committee',
    'Party Unit',
    '150000.0000',
    '2026-06-23',
    15,
    'Contribution',
    '20003',
  ),
  received('Example Builders Council', 'Political Committee/Fund', '5000.0000', '2026-07-02', 16),
  received('Interest Bank', 'Other', '12.0000', '2026-03-01', 17, 'Miscellaneous'),
];

const FINANCE = {
  registration_number: '90001',
  committee_name: 'Example Candidate Committee',
  entity_type: 'PCC',
  entity_sub_type: null,
  year: 2026,
  payment_copied_at: {
    contributions: '2026-10-27T17:00:00Z',
    expenditures: '2026-10-27T17:00:00Z',
    independent_expenditures: '2026-10-27T17:00:00Z',
  },
  filings_copied_at: '2026-10-27T03:00:00Z',
  register: {
    state: 'reported',
    kind: 'candidate_committee',
    name: 'Example Candidate Committee',
    registration_date: '2025-02-03',
    termination_date: null,
    retained: false,
    copied_on: null,
  },
  money_in: {
    state: 'reported',
    itemized_contribution_payments: 6,
    reported_total: '438900.5000',
    reported_through: '2026-07-20',
    reported_period_start: '2026-01-01',
  },
  money_out: {
    state: 'reported',
    itemized_payments: 2,
    reported_total: '171268.0000',
    reported_through: '2026-07-20',
  },
};

const FILINGS = {
  state: 'reported',
  filings: [
    {
      report_name: '2026 Pre-Primary Report',
      filing_year: 2026,
      period_end: '2026-07-20',
      period_start: '2026-01-01',
      amendment_count: 2,
      effective_amendment_index: 1,
    },
  ],
};

function reportRow(overrides: Record<string, unknown> = {}) {
  return {
    record_number: 7,
    report_name: '2026 Pre-Primary Report',
    report_type: 'Pre-Primary',
    cut_off_date: '2026-07-20',
    filed_date: '2026-07-27',
    effective_amendment_index: 1,
    special_election: false,
    period_start: '2026-01-01',
    beginning_cash_balance: '12000.0000',
    beginning_balance_as_of: '2026-01-01',
    ending_balance_as_of: '2026-07-20',
    contributions: '438900.5000',
    total_expenditures: '171268.0000',
    total_disbursements: null,
    total_receipts: '440100.0000',
    ending_cash_balance: '280832.0000',
    figures_state: 'reported',
    ...overrides,
  };
}

function reports(rows: unknown[] = [reportRow()]) {
  return {
    registration_number: '90001',
    year: 2026,
    state: rows.length ? 'reported' : 'not_reported',
    reports: rows,
  };
}

function page<T>(state: string, payments: T[], extra: Record<string, unknown> = {}) {
  return {
    state,
    payments,
    page: {
      limit: 250,
      offset: 0,
      has_more: false,
      total_payments: payments.length,
    },
    linkable_registration_numbers: ['20003'],
    release_id: 'r1',
    fetched_at: '2026-10-27T17:00:00Z',
    ...extra,
  };
}

const NOTICES = {
  state: 'listed',
  registration_number: '90001',
  year: 2026,
  threshold: 'more_than_1000',
  windows: [
    {
      key: 'pre_primary',
      label: 'Before the primary',
      start: '2026-07-21',
      end: '2026-08-10',
      notices: [
        {
          id: 'n1',
          contributor: 'Example State Central Committee',
          amount: '150000.00',
          contribution_date: '2026-06-23',
          received_on: '2026-06-24',
          status: 'matched',
          matched_payment: {
            record_number: 15,
            contributor: 'Example State Central Committee',
          },
          pdf_url: 'https://cfb.mn.gov/notice.pdf',
        },
      ],
    },
  ],
  copied_on: '2026-10-27',
  any_amended: false,
  report_covered_through: '2026-10-19',
};

type Answers = Record<string, { status: number; body?: unknown }>;

function fetcherFor(answers: Answers) {
  return vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.endsWith('/finance/access'))
      return Response.json({ data: { allowed: true, can_edit: true } });
    const path = url.replace(`${API}/api/v1`, '');
    const key = Object.keys(answers).find((prefix) => path.startsWith(prefix));
    const answer = key ? answers[key] : { status: 404 };
    return new Response(answer.body === undefined ? null : JSON.stringify({ data: answer.body }), {
      status: answer.status,
      headers: { 'Content-Type': 'application/json' },
    });
  });
}

function loadedAnswers(overrides: Answers = {}): Answers {
  return {
    '/committees/90001/finance': { status: 200, body: FINANCE },
    '/committees/90001/filings': { status: 200, body: FILINGS },
    '/finance/committees/90001/report-figures': {
      status: 200,
      body: reports(),
    },
    '/committees/90001/confirmation': {
      status: 200,
      body: {
        registration_number: '90001',
        current_claim_validated_at: new Date().toISOString(),
        confirmed_for: null,
      },
    },
    '/committees/90001/notices': { status: 200, body: NOTICES },
    '/committees/90001/disclosure-statements': {
      status: 200,
      body: {
        state: 'listed',
        registration_number: '90001',
        year: 2026,
        statements: [],
        copied_on: null,
      },
    },
    '/committees/90001/payments?direction=received': {
      status: 200,
      body: page('reported', RECEIVED, {
        disclosure_statements: [
          {
            record_number: 16,
            statement_id: 's1',
            state: 'read',
            pdf_url: 'https://cfb.mn.gov/s1.pdf',
          },
        ],
        statements_copied_on: '2026-10-27',
      }),
    },
    '/finance/committees/90001/payment-groups?direction=made': {
      status: 200,
      body: { state: 'reported', tab_counts: { expenditures: 2 } },
    },
    '/finance/committees/90001/payments?direction=made': {
      status: 200,
      body: page('reported', [
        made('Example Printing Co', '8420.0000', '2026-04-22', 21),
        made('Example Printing Co', null, '2026-03-03', 22),
      ]),
    },
    '/committees/90001/payments?direction=independent_by': {
      status: 200,
      body: page('reported', []),
    },
    '/campaign-finance/disclosure-statements/s1': {
      status: 200,
      body: {
        id: 's1',
        state: 'read',
        donor_name: 'Example Builders Council',
        recipient_name: 'Example Candidate Committee',
        gift_date: '2026-07-02',
        gift_amount: '5000',
        pdf_url: 'https://cfb.mn.gov/s1.pdf',
        box: 3,
        sources: [
          {
            name: 'Example Builders Fund',
            city: 'Saint Paul',
            state: 'MN',
            amount: null,
          },
        ],
        line_a: '3000',
        line_b: null,
        line_c: null,
        signed_on: '2026-07-01',
        received_on: '2026-07-06',
      },
    },
    ...overrides,
  };
}

let container: HTMLDivElement;
let root: Root;

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-10-28T15:00:00Z'));
  clearReadCache();
  clearYearPayments();
  container = document.createElement('div');
  document.body.append(container);
  root = createRoot(container);
  window.scrollTo = vi.fn() as unknown as typeof window.scrollTo;
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

async function render(path: string, answers: Answers) {
  window.history.replaceState(null, '', path);
  vi.stubGlobal('fetch', fetcherFor(answers));
  await act(async () => {
    root.render(
      <SessionProvider supabase={fakeSupabase()} apiBaseUrl={API} screens>
        <App />
      </SessionProvider>,
    );
  });
  await vi.waitFor(async () => {
    await act(async () => {});
    expect(container.querySelector('main[aria-busy="true"]')).toBeNull();
  });
  for (let i = 0; i < 6; i += 1) await act(async () => {});
}

const text = () => container.textContent ?? '';
const button = (words: string) =>
  [...container.querySelectorAll('button')].find((item) => item.textContent?.trim() === words);

const SOURCE_NOTICE = {
  key: 'coleman-2017-expenditures-partial',
  dataset: 'expenditures',
  text: 'Minnesota’s Campaign Finance Board spending file lists only part of this committee’s 2017 payments. Our copies of the same file up to October 3, 2026 listed more of them. The committee’s filed report for 2017 is offline while the Board removes street addresses from its reports, so the full list cannot be checked against it.',
};

function sourceNoticeAnswers(sourceNotices: unknown[] = [SOURCE_NOTICE]): Answers {
  return Object.fromEntries(
    Object.entries(loadedAnswers()).map(([path, answer]) => [
      path.replaceAll('90001', '18127'),
      path === '/committees/90001/finance'
        ? {
            status: 200,
            body: {
              ...FINANCE,
              registration_number: '18127',
              year: 2017,
              source_notices: sourceNotices,
            },
          }
        : answer,
    ]),
  );
}

describe('Committee source notices', () => {
  it('prints the exact served expenditures notice beside the selected payments only', async () => {
    await render('/money/committees/18127?year=2017&tab=expenditures', sourceNoticeAnswers());
    const notice = [...container.querySelectorAll('p')].find(
      (node) => node.textContent === SOURCE_NOTICE.text,
    );
    expect(notice).toBeDefined();
    expect(notice?.closest('section')?.getAttribute('aria-labelledby')).toBe('cmt-money-h');
    expect(text().split(SOURCE_NOTICE.text)).toHaveLength(2);
    await act(async () =>
      [...container.querySelectorAll<HTMLButtonElement>('[role="tab"]')]
        .find((node) => node.textContent?.startsWith('Individuals'))!
        .click(),
    );
    expect(text()).not.toContain(SOURCE_NOTICE.text);
  });

  it('withdraws the previous year’s notice while another year is loading', async () => {
    await render('/money/committees/18127?year=2017&tab=expenditures', sourceNoticeAnswers());
    expect(text()).toContain(SOURCE_NOTICE.text);
    const original = fetch as ReturnType<typeof fetcherFor>;
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL) =>
        String(input).includes('/18127/finance?') && String(input).includes('year=2018')
          ? new Promise<Response>(() => {})
          : original(input),
      ),
    );
    await act(async () => button('2018')!.click());
    expect(text()).not.toContain(SOURCE_NOTICE.text);
  });

  it('withdraws a notice when navigation selects another committee', async () => {
    await render('/money/committees/18127?year=2017&tab=expenditures', sourceNoticeAnswers());
    expect(text()).toContain(SOURCE_NOTICE.text);
    await act(async () => {
      window.history.pushState(null, '', '/money/committees/90002?year=2017&tab=expenditures');
      window.dispatchEvent(new PopStateEvent('popstate'));
    });
    expect(text()).not.toContain(SOURCE_NOTICE.text);
  });

  it.each([{ notices: [] }, { notices: [{ ...SOURCE_NOTICE, dataset: 'contributions' }] }])(
    'never invents an expenditures notice from a registration or year',
    async ({ notices }) => {
      await render(
        '/money/committees/18127?year=2017&tab=expenditures',
        sourceNoticeAnswers(notices),
      );
      expect(text()).not.toContain(SOURCE_NOTICE.text);
    },
  );
});

describe('Committee page', () => {
  it('starts the requested filing before background counts and shares the read with the chart', async () => {
    const answers: Answers = JSON.parse(
      JSON.stringify(loadedAnswers()).replaceAll('90001', '41047'),
    );
    answers['/finance/investigations/filing-flow/pro-jobs-majority'] = {
      status: 200,
      body: {
        findings: [],
        receipts: [],
        gaps: [],
        scope: {},
        source_version: 'example',
      },
    };
    await render('/money/committees/41047?tab=independent', answers);
    const paths = vi.mocked(fetch).mock.calls.map(([url]) => String(url));
    const chart = paths.filter((path) => path.includes('/investigations/filing-flow/'));
    expect(chart).toHaveLength(1);
    expect(paths.indexOf(chart[0])).toBeLessThan(
      paths.findIndex((path) => path.includes('/payment-groups?')),
    );
  });

  it('opens the Pro Jobs Majority source-backed case from the matching committee', async () => {
    const answers: Answers = JSON.parse(
      JSON.stringify(loadedAnswers()).replaceAll('90001', '41047'),
    );
    await render('/money/committees/41047', answers);
    const link = [...container.querySelectorAll('a')].find((a) =>
      a.textContent?.includes('Chamber contributions and Pro Jobs Majority ad spending'),
    );
    const dest = new URL(link!.href);
    expect(dest.pathname).toBe('/investigate');
    expect(dest.searchParams.get('q')).toBe('Pro Jobs Majority');
    expect(dest.searchParams.get('from')).toBe('/money/committees/41047');
  });

  it('says a missing official spending total in words, never as $0', async () => {
    await render(
      '/money/committees/90001',
      loadedAnswers({
        '/finance/committees/90001/report-figures': {
          status: 200,
          body: reports([reportRow({ total_expenditures: null, ending_cash_balance: null })]),
        },
      }),
    );
    expect(text()).toContain('Contributions$438,900');
    expect(text()).toContain('Ending balanceReport total unavailable');
    expect(text()).toContain(
      'We do not hold an official spending total for this committee for this year',
    );
    expect(text()).not.toContain('Total expenditures');
  });

  it('prints a filed $0 with its own-zero note and keeps the chosen report in the address', async () => {
    await render(
      '/money/committees/90001?report=8',
      loadedAnswers({
        '/finance/committees/90001/report-figures': {
          status: 200,
          body: reports([
            reportRow(),
            reportRow({
              record_number: 8,
              report_name: '2026 Pre-General Report',
              effective_amendment_index: 0,
              cut_off_date: '2026-10-19',
              period_start: '2026-07-21',
              total_expenditures: '0.0000',
            }),
          ]),
        },
      }),
    );
    expect(text()).toContain('Report: 2026 Pre-General Report · as filed');
    expect(text()).toContain('Total expenditures$0');
    expect(text()).toContain('The committee’s own report states $0 in expenditures.');
    const menu = button('Report: 2026 Pre-General Report · as filed')!;
    await act(async () => menu.click());
    const first = [...container.querySelectorAll('[role="option"] button')].find(
      (item) => item.textContent === '2026 Pre-Primary Report · Amendment 1',
    ) as HTMLButtonElement;
    await act(async () => first.click());
    expect(window.location.search).toContain('report=7');
    expect(text()).toContain('Total expenditures$171,268');
  });

  it('shows only the registration number for an active committee with no registration date', async () => {
    await render(
      '/money/committees/90001',
      loadedAnswers({
        '/committees/90001/finance': {
          status: 200,
          body: {
            ...FINANCE,
            register: { ...FINANCE.register, registration_date: null },
          },
        },
      }),
    );
    expect(container.querySelector('.cmt-reg')?.textContent).toBe('Registration number 90001');
    expect(container.querySelector('.cmt-reg-status')).toBeNull();
  });

  it('says the registration status the register gives', async () => {
    await render(
      '/money/committees/90001',
      loadedAnswers({
        '/committees/90001/finance': {
          status: 200,
          body: {
            ...FINANCE,
            register: { ...FINANCE.register, termination_date: '2026-07-28' },
          },
        },
      }),
    );
    expect(container.querySelector('.cmt-reg-status')?.textContent).toBe('Terminated Jul 28, 2026');
  });

  it('shows the official figures, the approved tabs with known counts, and grouped names', async () => {
    await render('/money/committees/90001', loadedAnswers());
    expect(container.querySelector('h1')?.textContent).toBe('Example Candidate Committee');
    expect(text()).toContain('Candidate committee');
    expect(text()).toContain('Registration number 90001');
    expect(container.querySelector('.cmt-reg-status')?.textContent).toBe('Registered Feb 3, 2025');
    expect(container.querySelector('#cmt-official-h')?.textContent).toBe(
      'Campaign Finance Board totals',
    );
    expect(text()).toContain('2026 Pre-Primary Report · Amendment 1');
    expect(container.querySelector('.cmt-official button')).toBeNull();
    const figures = [...container.querySelectorAll('.cmt-figure-box dt')].map(
      (item) => item.textContent,
    );
    expect(figures).toEqual([
      'Beginning balance',
      'Total receipts',
      'Contributions',
      'Total expenditures',
      'Ending balance',
    ]);
    expect(text()).toContain('Contributions$438,900');
    expect(text()).toContain('Total expenditures$171,268');
    expect(text()).toContain(
      'The Board’s totals cover this period. We can’t confirm they include Amendment 1.',
    );
    const tabs = [
      ...container.querySelectorAll(
        '[aria-label="Contribution kinds and expenditures"] [role="tab"]',
      ),
    ].map((tab) => tab.textContent);
    // The outgoing counts are known before opening either tab, without a full
    // outgoing payment read. The miscellaneous receipt belongs to no tab.
    const paths = vi.mocked(fetch).mock.calls.map(([url]) => String(url));
    expect(
      paths.some((url) => url.includes('/payment-groups?direction=made&year=2026&limit=1')),
    ).toBe(true);
    expect(paths.some((url) => url.includes('/payments?direction=made'))).toBe(false);
    expect(tabs).toEqual([
      'Individuals4',
      'Lobbyists0',
      'Committees and funds1',
      'Party units1',
      'Other kinds0',
      'Expenditures2',
      'Contributions made0',
    ]);
    expect(text()).toContain('2 names · 4 payment records');
    // One amount is missing, so neither the name's sum nor the table's total is shown.
    expect(text()).toContain('Itemized contributions Incomplete');
    expect(text()).toContain('Example, Jordan A · 2\u00a0payment\u00a0records');
    // About these records sits above Sources and updates; the Sources group
    // ends every line with a period because 1 line has 2 sentences.
    expect(container.querySelector('#cmt-about-h')?.textContent).toBe('About these records');
    expect(text()).toContain(
      'Registered with the Minnesota Campaign Finance and Public Disclosure Board.',
    );
    expect(text()).toContain('Minnesota’s list of large-contribution notices copied Oct 27, 2026.');
    expect(text()).toContain('$3,500');
    expect(container.querySelector('[role="table"]')?.getAttribute('aria-label')).toBe(
      'Contributions, Individuals',
    );
  });

  it("filters the names by the name a link carries, and by an older link's q", async () => {
    await render('/money/committees/90001?name=Jordan', loadedAnswers());
    expect(text()).toContain('Example, Jordan A');
    expect(text()).not.toContain('EXAMPLE, PRIYA');
    expect(container.querySelector<HTMLInputElement>('.cmt-field')?.value).toBe('Jordan');
    expect(container.querySelector('.cmt-summary')?.textContent).toContain(
      'Matching itemized contributions $3,500',
    );
    act(() => root.unmount());
    root = createRoot(container);
    clearReadCache();
    await render('/money/committees/90001?q=Jordan', loadedAnswers());
    expect(text()).toContain('Example, Jordan A');
    expect(text()).not.toContain('EXAMPLE, PRIYA');
  });

  it('clears a legacy name filter while keeping the selected tab and sort', async () => {
    await render('/money/committees/90001?q=Jordan&tab=individuals&sort=name', loadedAnswers());
    const field = container.querySelector<HTMLInputElement>('.cmt-field')!;
    const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!;
    expect(field.value).toBe('Jordan');
    expect(text()).not.toContain('EXAMPLE, PRIYA');
    await act(async () => {
      setValue.call(field, '');
      field.dispatchEvent(new Event('input', { bubbles: true }));
    });
    expect(field.value).toBe('');
    expect(text()).toContain('EXAMPLE, PRIYA');
    expect(text()).toContain('Example, Jordan A');
    const params = new URLSearchParams(window.location.search);
    expect(params.has('q')).toBe(false);
    expect(params.has('name')).toBe(false);
    expect(params.get('tab')).toBe('individuals');
    expect(params.get('sort')).toBe('name');
  });

  it('opens a name to its payments with missing values left missing', async () => {
    await render('/money/committees/90001', loadedAnswers());
    const toggle = [...container.querySelectorAll('button')].find((item) =>
      item
        .getAttribute('aria-label')
        ?.startsWith('Show the 2\u00a0payment\u00a0records from EXAMPLE, PRIYA'),
    )!;
    await act(async () => toggle.click());
    expect(toggle.textContent).toContain('Hide details');
    expect(text()).toContain('Date not given in the public file');
    expect(text()).toContain('Amount not given');
    await act(async () => button('View source')!.click());
    const dialog = document.querySelector('[role="dialog"]')!;
    expect(dialog.textContent).toContain('Contributions file');
    expect(dialog.textContent).toContain('No saved source excerpt is held for this record');
    expect(dialog.textContent).toContain('Not checked');
    expect(dialog.querySelector('a')?.getAttribute('href')).toBe(
      'https://cfb.mn.gov/reports-and-data/viewers/campaign-finance/candidates/90001/2026/',
    );
  });

  it('links a registered committee name and shows a disclosure statement inside its payment', async () => {
    await render('/money/committees/90001?tab=committees', loadedAnswers());
    expect(text()).toContain('1\u00a0payment\u00a0record with a disclosure statement');
    expect(container.querySelector('a[href^="/money/committees/"]')).toBeNull();
    const toggle = button('Show details')!;
    await act(async () => toggle.click());
    for (let i = 0; i < 4; i += 1) await act(async () => {});
    expect(text()).toContain('This statement names the sources below for this contribution');
    expect(text()).toContain('Schedule A1');
    expect(text()).toContain('Example Builders Fund');
    expect(text()).toContain('Line B · Amount from sources not required to be itemized');
    expect(text()).toContain('Not reported');
    expect(text()).toContain('Signed: Jul 1, 2026 · Received by the Board: Jul 6, 2026');
  });

  it('opens the exact lobbyist refund past the first 25 names and retains the expanded return link', async () => {
    const from = '/lobbying/lobbyists/5013?year=2026&recipient=90001';
    const query = new URLSearchParams({
      tab: 'lobbyists',
      year: '2026',
      release_id: 'r1',
      record_number: '98',
      from,
    });
    const rows = [
      ...Array.from({ length: 26 }, (_, i) =>
        received('Donor ' + i, 'Lobbyist', '800', '2026-03-03', i + 1),
      ),
      received('Example, Jordan', 'Lobbyist', '500', '2026-04-01', 97),
      received('Example, Jordan', 'Lobbyist', '-100', '2026-04-02', 98),
    ];
    await render(
      '/money/committees/90001?' + query,
      loadedAnswers({
        '/committees/90001/payments?direction=received': {
          status: 200,
          body: page('reported', rows),
        },
      }),
    );
    const marked = container.querySelector('[data-jumped]');
    expect(marked?.textContent).toContain('Apr 2, 2026');
    expect(container.querySelectorAll('[data-jumped]')).toHaveLength(1);
    expect(marked?.getAttribute('aria-current')).toBe('true');
    await vi.waitFor(() => expect(document.activeElement).toBe(marked));
    expect(container.querySelector('.f-back')?.getAttribute('href')).toBe(from);
    const other = [...container.querySelectorAll('[role="tab"]')].find((t) =>
      t.textContent?.includes('Individuals'),
    ) as HTMLButtonElement;
    await act(async () => other.click());
    expect(window.location.search).not.toContain('record_number=');
    expect(window.location.search).not.toContain('release_id=');
    expect(container.querySelector('[data-jumped]')).toBeNull();
    await act(async () => container.querySelector<HTMLAnchorElement>('.f-back')!.click());
    expect(window.location.pathname + window.location.search).toBe(from);
  });

  it('locates a lobbyist gift recorded as an individual in the original file', async () => {
    await render(
      '/money/committees/90001?tab=lobbyists&year=2026&release_id=r1&record_number=11',
      loadedAnswers(),
    );
    expect(container.querySelector('[data-jumped]')?.textContent).toContain('May 14, 2026');
    expect(container.querySelector('.cmt-tab-row [aria-selected="true"]')?.textContent).toContain(
      'Individuals',
    );
  });

  it.each([
    'year=2026&release_id=stale&record_number=11',
    'year=2026&release_id=r1&record_number=11&record_number=12',
    'year=2026&record_number=11',
    'year=2026&release_id=r1&record_number=999',
    'year=2026&release_id=r1&record_number=17',
    'year=1900&release_id=r1&record_number=11',
    'release_id=r1&record_number=11',
  ])('never marks an unconfirmed payment for %s', async (query) => {
    await render('/money/committees/90001?tab=lobbyists&' + query, loadedAnswers());
    expect(container.querySelector('[data-jumped]')).toBeNull();
    expect(text()).toContain('The linked payment could not be matched');
  });

  it('jumps from a matched notice to its payment under Party units', async () => {
    await render('/money/committees/90001', loadedAnswers());
    expect(text()).toContain('Large-contribution notices');
    const jump = [...container.querySelectorAll('button')].find((item) =>
      item.textContent?.includes('Also a payment in the list above, under Party units'),
    )!;
    await act(async () => jump.click());
    await act(async () => {});
    expect(window.location.search).toContain('tab=party');
    const party = container.querySelector('a[href^="/money/committees/20003"]');
    expect(party?.textContent).toBe('Example State Central Committee');
    expect(container.querySelector('[data-jumped]')).not.toBeNull();
    expect(text()).toContain('Minnesota’s list of large-contribution notices copied Oct 27, 2026');
  });

  it('lists expenditures with a withheld total when an amount is missing', async () => {
    await render('/money/committees/90001?tab=expenditures', loadedAnswers());
    expect(text()).toContain('1 name · 2 payment records');
    expect(text()).toContain('Total itemized expenditures Incomplete');
    expect(container.querySelector('[role="table"]')?.getAttribute('aria-label')).toBe(
      'Expenditures',
    );
  });

  it('says what an empty year holds, never $0', async () => {
    await render(
      '/money/committees/90001',
      loadedAnswers({
        '/finance/committees/90001/report-figures': {
          status: 200,
          body: reports([]),
        },
        '/committees/90001/payments?direction=received': {
          status: 200,
          body: page('not_reported', []),
        },
        '/finance/committees/90001/payment-groups?direction=made': {
          status: 200,
          body: { state: 'not_reported', tab_counts: {} },
        },
      }),
    );
    expect(text()).toContain('No official report figures are held for 2026.');
    expect(container.querySelector('.cmt-official button')).toBeNull();
    expect(text()).toContain('None held for 2026');
    expect(text()).not.toContain('$0');
    expect(
      [
        ...container.querySelectorAll(
          '[aria-label="Contribution kinds and expenditures"] [role="tab"]',
        ),
      ].map((tab) => tab.textContent),
    ).toEqual([
      'Individuals0',
      'Lobbyists0',
      'Committees and funds0',
      'Party units0',
      'Other kinds0',
      'Expenditures0',
      'Contributions made0',
    ]);
  });

  it('keeps unavailable or failed payment counts blank', async () => {
    await render(
      '/money/committees/90001?tab=expenditures',
      loadedAnswers({
        '/committees/90001/payments?direction=received': {
          status: 200,
          body: page('unavailable', []),
        },
        '/finance/committees/90001/payment-groups?direction=made': {
          status: 500,
        },
        '/finance/committees/90001/payments?direction=made': { status: 500 },
      }),
    );
    expect(
      [
        ...container.querySelectorAll(
          '[aria-label="Contribution kinds and expenditures"] [role="tab"]',
        ),
      ].map((tab) => tab.textContent),
    ).toEqual([
      'Individuals',
      'Lobbyists',
      'Committees and funds',
      'Party units',
      'Other kinds',
      'Expenditures',
      'Contributions made',
    ]);
    expect(button('Try again')).toBeTruthy();
  });

  it('does not show a malformed outgoing count as zero', async () => {
    await render(
      '/money/committees/90001',
      loadedAnswers({
        '/finance/committees/90001/payment-groups?direction=made': {
          status: 200,
          body: { state: 'reported', tab_counts: { expenditures: null } },
        },
      }),
    );
    const tabs = [
      ...container.querySelectorAll(
        '[aria-label="Contribution kinds and expenditures"] [role="tab"]',
      ),
    ].map((tab) => tab.textContent);
    expect(tabs).toContain('Expenditures');
    expect(tabs).toContain('Contributions made0');
  });

  it('offers Try again when the report figures cannot be read, keeping the payments', async () => {
    await render(
      '/money/committees/90001',
      loadedAnswers({
        '/finance/committees/90001/report-figures': { status: 500 },
      }),
    );
    expect(text()).toContain('Couldn’t load the report information');
    expect(text()).toContain('Example, Jordan A');
  });

  it('carries the year on name links and sorts by payment date', async () => {
    await render('/money/committees/90001?tab=party&year=2026', loadedAnswers());
    expect(
      container.querySelector('a[href^="/money/committees/20003"]')?.getAttribute('href'),
    ).toBe(
      '/money/committees/20003?year=2026&from=%2Fmoney%2Fcommittees%2F90001%3Ftab%3Dparty%26year%3D2026',
    );
    await act(async () => {
      window.history.replaceState(null, '', '/money/committees/90001?sort=earliest');
      window.dispatchEvent(new PopStateEvent('popstate'));
    });
    for (let i = 0; i < 4; i += 1) await act(async () => {});
    const names = [...container.querySelectorAll('.cmt-group-row .cmt-wrap > :first-child')].map(
      (item) => item.textContent,
    );
    expect(names).toEqual(['Example, Jordan A', 'EXAMPLE, PRIYA']);
    expect(text()).toContain('Sort names: Earliest payment first');
  });

  it('offers Try again when the committee cannot be read', async () => {
    await render(
      '/money/committees/90001',
      loadedAnswers({ '/committees/90001/finance': { status: 500 } }),
    );
    expect(text()).toContain('Couldn’t load committee');
    expect(text()).not.toContain('problem on our side');
    expect(button('Try again')).toBeDefined();
  });

  it('says the record is unavailable for a number we do not hold', async () => {
    await render(
      '/money/committees/90001',
      loadedAnswers({ '/committees/90001/finance': { status: 404 } }),
    );
    expect(container.querySelector('h1')?.textContent).toBe('This record is no longer available');
  });

  it('shows the payments failure without inventing an empty list', async () => {
    await render(
      '/money/committees/90001',
      loadedAnswers({
        '/committees/90001/payments?direction=received': { status: 500 },
      }),
    );
    expect(text()).toContain('Couldn’t load payments right now.');
    expect(text()).not.toContain('contribution records are held');
  });
});

describe('Committee page, Media buys card', () => {
  const CONNECTIONS = '/finance/media-buys/connections';
  const KEY = 'kare-1234';
  const VERSION = 'a'.repeat(64);
  const ROW = {
    key: KEY,
    name: 'invoice.pdf',
    label: 'invoice.pdf',
    station: 'KARE',
    year: 2026,
    category: 'Local',
    kind: 'Invoice',
    uploaded_at: '2026-03-04',
    version_id: VERSION,
    version_count: 1,
    source_changed: false,
  };
  const card = () => container.querySelector('.mb-buys-card');
  const reads = () =>
    (fetch as unknown as { mock: { calls: [RequestInfo | URL][] } }).mock.calls
      .map(([url]) => new URL(String(url)))
      .filter((url) => url.pathname.endsWith(CONNECTIONS));

  it('reads the files connected to this registration and sits above Related records', async () => {
    await render(
      '/money/committees/90001',
      loadedAnswers({
        [CONNECTIONS]: {
          status: 200,
          body: {
            agency_key: null,
            exact_name_count: 0,
            files: [ROW],
            total: 1,
            groups: [
              {
                label: '',
                files: [{ ...ROW, role: 'Advertiser, as printed' }],
              },
            ],
          },
        },
      }),
    );
    expect(reads().map((url) => [...url.searchParams])).toEqual([
      [
        ['kind', 'committee'],
        ['target', '90001'],
      ],
    ]);
    const aside = [...container.querySelectorAll('.cmt-aside h2')].map((h) => h.textContent);
    expect(aside.slice(-2)).toEqual(['Media buys', 'Related records']);
    expect(card()?.textContent).toContain('KARE invoice ·');
    expect(card()?.textContent).toContain('Advertiser, as printed');
    expect(card()?.querySelectorAll('a')).toHaveLength(1);
    expect(card()?.querySelector('a')?.getAttribute('href')).toBe(
      `/media-buys/files/${KEY}?version=${VERSION}&from=%2Fmoney%2Fcommittees%2F90001`,
    );
  });

  it('says no file is connected to the committee by its name', async () => {
    await render(
      '/money/committees/90001',
      loadedAnswers({
        [CONNECTIONS]: {
          status: 200,
          body: {
            agency_key: null,
            exact_name_count: 0,
            files: [],
            total: 0,
            groups: [],
          },
        },
      }),
    );
    const name = container.querySelector('h1')?.textContent;
    expect(name).toBeTruthy();
    expect(card()?.textContent).toContain(
      `No TV station files have a checked connection to ${name}`,
    );
  });

  it('says the files could not be loaded, with Try again', async () => {
    await render('/money/committees/90001', loadedAnswers({ [CONNECTIONS]: { status: 500 } }));
    expect(card()?.textContent).toContain('Couldn’t load TV station files');
    expect(card()?.textContent).toContain('Try again');
    expect(card()?.textContent).not.toContain('problem on our side');
  });

  it('is left off while the TV station file page is off', async () => {
    const real = routes.isBuilt;
    const spy = vi
      .spyOn(routes, 'isBuilt')
      .mockImplementation((name) => name !== 'station-file' && real(name));
    await render('/money/committees/90001', loadedAnswers());
    expect(container.querySelector('h1')).toBeTruthy();
    expect(card()).toBeNull();
    expect(reads()).toHaveLength(0);
    spy.mockRestore();
  });
});

describe('Committee figures and labels', () => {
  it('maps filed contributor kinds to tabs', () => {
    expect(tabOfKind('Individual')).toBe('individuals');
    expect(tabOfKind('Lobbyist')).toBe('lobbyists');
    expect(tabOfKind('Political Committee/Fund')).toBe('committees');
    expect(tabOfKind('Party Unit')).toBe('party');
    expect(tabOfKind('Candidate Committee')).toBe('committees');
    expect(tabOfKind(null)).toBe('other');
  });

  it('sums exactly and withholds a sum with a missing amount', () => {
    expect(sumAmounts(['0.1000', '0.2000'])).toBe('0.3000');
    expect(sumAmounts(['-2500.0000', '100.5000'])).toBe('-2399.5000');
    expect(sumAmounts(['1.0000', null])).toBeNull();
  });

  it('counts statements on a name in the drawn words', () => {
    const [group] = contributionGroups(
      [
        received('A', 'Individual', '1.0000', '2026-01-01', 1),
        received('A', 'Individual', '1.0000', '2026-01-02', 2),
      ],
      new Set(),
      [
        { record_number: 1, statement_id: 'x', state: 'read', pdf_url: 'p' },
        { record_number: 2, statement_id: 'y', state: 'read', pdf_url: 'p' },
      ],
    ).individuals;
    expect(groupCountLabel(group)).toBe(
      '2\u00a0payment\u00a0records, both with a disclosure statement',
    );
  });

  it('sorts a withheld total after every known total', () => {
    const groups = expenditureGroups(
      [
        made('B', null, '2026-01-01', 1),
        made('A', '5.0000', '2026-01-01', 2),
        made('C', '9.0000', '2026-01-01', 3),
      ],
      new Set(),
    );
    expect(sortGroups(groups, 'total').map((group) => group.name)).toEqual(['C', 'A', 'B']);
    expect(sortGroups(groups, 'smallest').map((group) => group.name)).toEqual(['A', 'C', 'B']);
    expect(tableTotal(groups)).toBe('Incomplete');
  });

  it('sorts by known payment dates with undated groups last, and orders payments to match', () => {
    const groups = expenditureGroups(
      [
        made('Undated', '1.0000', '', 1),
        made('Early', '1.0000', '2026-01-03', 2),
        made('Late', '1.0000', '2026-06-01', 3),
        made('Late', '1.0000', '2026-02-01', 4),
      ].map((payment) => (payment.paid_on ? payment : { ...payment, paid_on: null })),
      new Set(),
    );
    expect(sortGroups(groups, 'latest').map((group) => group.name)).toEqual([
      'Late',
      'Early',
      'Undated',
    ]);
    expect(sortGroups(groups, 'earliest').map((group) => group.name)).toEqual([
      'Early',
      'Late',
      'Undated',
    ]);
    const late = groups.find((group) => group.name === 'Late')!;
    expect(orderedRows(late, 'earliest').map((row) => row.date)).toEqual([
      '2026-02-01',
      '2026-06-01',
    ]);
  });

  it('names a report and the version our copy holds', () => {
    expect(
      reportLabel({
        report_name: '2026 Pre-Primary Report',
        filing_year: 2026,
        period_end: '2026-07-20',
        period_start: null,
        amendment_count: 1,
        effective_amendment_index: 0,
      }),
    ).toBe('2026 Pre-Primary Report · as filed');
  });
});

const BY_KIND = {
  state: 'reported',
  reported_through: '2026-07-20',
  lines: [
    {
      line_key: 'individuals_contributions',
      label_as_filed: 'A1 - Individuals',
      stated_total: '312450.0000',
      itemized_cash_total: '298200.0000',
      difference: '14250.0000',
    },
    {
      line_key: 'lobbyist_contributions',
      label_as_filed: 'A2 - Lobbyists',
      stated_total: '2500.0000',
      itemized_cash_total: '2500.0000',
      difference: '0.0000',
    },
  ],
};

const DONOR_STATES = {
  state: 'reported',
  year: 2026,
  rows: [
    { names: 19, cash_total: '9800.00', state: 'WI' },
    { names: 412, cash_total: '241300.00', state: 'MN' },
    { names: 11, cash_total: '15150.00', state: 'IA' },
    { names: 9, cash_total: '2200.00', state: 'unknown' },
  ],
  summary: {
    minnesota: { names: 412, cash_total: '241300.00' },
    other_states: { names: 30, cash_total: '24950.00' },
    unknown: { names: 9, cash_total: '2200.00' },
  },
  reference: {
    source_url: 'https://example.test/zips',
    as_of: '2026-07-01',
    copied_at: '2026-07-02',
  },
};

const NAME_CONNECTIONS = {
  state: 'reported',
  year: 2026,
  matching: 'exact_printed_name',
  numerator: 61,
  denominator: 455,
  distribution: [
    { other_committees: '0', names: 394 },
    { other_committees: '1', names: 41 },
    { other_committees: '2', names: 13 },
    { other_committees: '3', names: 4 },
    { other_committees: '4+', names: 3 },
  ],
  top_names: [
    { name: 'Example, Avery', other_committees: 5 },
    { name: 'Example, Wen', other_committees: 1 },
  ],
};

function withBlocks(
  blocks: Record<string, unknown>,
  base: Record<string, unknown> = FINANCE,
): Answers {
  return loadedAnswers({
    '/committees/90001/finance': { status: 200, body: { ...base, ...blocks } },
  });
}

describe('Committee page, breakdowns', () => {
  it('shows the Board’s contribution totals for an amended period in the chart and table', async () => {
    await render('/money/committees/90001', withBlocks({ stated_by_kind: BY_KIND }));
    const kind = container.querySelector('.cmt-bk-kind')!;
    expect(kind.textContent).toContain('Contributions by type');
    expect(kind.textContent).toContain('A1 - Individuals');
    expect(kind.textContent).toContain('Board total $312,450');
    expect(kind.textContent).not.toContain('Filed total');
    expect(kind.textContent).toContain('Itemized cash $298,200');
    expect(kind.textContent).toContain('Difference $14,250');
    expect(kind.textContent).toContain('Difference $0');
    expect(kind.textContent).toContain(
      'Board totals and itemized cash through Jul\u00a020,\u00a02026',
    );
    // The breakdown sits inside the report card, before its period line.
    expect(container.querySelector('.cmt-official .cmt-bk-kind')).not.toBeNull();
    const table = [...kind.querySelectorAll('button')].find(
      (item) => item.textContent === 'Table',
    )!;
    await act(async () => table.click());
    expect(window.location.search).toContain('typeView=table');
    const heads = [...kind.querySelectorAll('thead th')].map((item) => item.textContent);
    expect(heads).toEqual(['TYPE', 'BOARD TOTAL', 'ITEMIZED CASH', 'DIFFERENCE']);
    expect(kind.querySelector('tbody tr')?.textContent).toBe(
      'A1 - Individuals$312,450$298,200$14,250',
    );
  });

  it('shows no type figures for another report, a disagreement or a missing block', async () => {
    await render(
      '/money/committees/90001?report=8',
      loadedAnswers({
        '/committees/90001/finance': {
          status: 200,
          body: { ...FINANCE, stated_by_kind: BY_KIND },
        },
        '/finance/committees/90001/report-figures': {
          status: 200,
          body: reports([
            reportRow(),
            reportRow({
              record_number: 8,
              report_name: '2026 Pre-General Report',
              cut_off_date: '2026-10-19',
            }),
          ]),
        },
      }),
    );
    expect(container.querySelector('.cmt-bk-kind')?.textContent).toContain(
      'A type breakdown isn’t available for this period',
    );
    expect(container.querySelector('.cmt-bk-kind')?.textContent).not.toContain('$312,450');
    expect(kindView({ ...BY_KIND, state: 'sources_disagree', lines: [] }, '2026-07-20')).toEqual({
      state: 'disagree',
    });
    expect(kindView(undefined, '2026-07-20')).toEqual({ state: 'unavailable' });
    // A missing filed figure withholds the block rather than printing $0.
    expect(
      kindView({ ...BY_KIND, lines: [{ ...BY_KIND.lines[0], stated_total: null }] }, '2026-07-20'),
    ).toEqual({ state: 'unavailable' });
  });

  it('says when the sources disagree', async () => {
    await render(
      '/money/committees/90001',
      withBlocks({
        stated_by_kind: {
          state: 'sources_disagree',
          reported_through: '2026-07-20',
          lines: [],
        },
      }),
    );
    expect(container.querySelector('.cmt-bk-kind')?.textContent).toContain('The sources disagree');
  });

  it('lists individual cash by state, each other state when opened, and dates the ZIP reference', async () => {
    await render('/money/committees/90001', withBlocks({ donor_states: DONOR_STATES }));
    const card = container.querySelector('[aria-labelledby="cmt-states-h"]')!;
    expect(card.querySelector('h2')?.textContent).toBe('Individual contributions by state, 2026');
    const labels = () => [...card.querySelectorAll('.f-bar-label')].map((item) => item.textContent);
    expect(labels()).toEqual(['Minnesota', 'Other states', 'Unknown']);
    expect(card.textContent).toContain('$241,300 · Printed names 412');
    expect(card.textContent).toContain('using the reference dated Jul 1, 2026, not proof');
    const show = [...card.querySelectorAll('button')].find(
      (b) => b.textContent === 'Show each state',
    )!;
    expect(show.getAttribute('aria-expanded')).toBe('false');
    await act(async () => show.click());
    expect(labels()).toEqual(['Minnesota', 'Other states', 'Iowa', 'Wisconsin', 'Unknown']);
    expect(card.querySelector('[data-sub]')).not.toBeNull();
    expect(show.textContent).toBe('Hide each state');
  });

  it('says a state breakdown is not available rather than printing $0, and only for a candidate committee', async () => {
    await render('/money/committees/90001', withBlocks({}));
    const card = container.querySelector('[aria-labelledby="cmt-states-h"]')!;
    expect(card.textContent).toContain('A state breakdown isn’t available for 2026');
    expect(card.textContent).not.toContain('$0');
    expect(
      stateRows(
        {
          ...DONOR_STATES,
          summary: {
            ...DONOR_STATES.summary,
            unknown: { names: 9, cash_total: null },
          },
        },
        false,
      ),
    ).toBeNull();
    act(() => root.unmount());
    root = createRoot(container);
    clearReadCache();
    await render(
      '/money/committees/90001',
      withBlocks(
        { donor_states: DONOR_STATES },
        {
          ...FINANCE,
          entity_type: 'PCF',
          register: {
            ...FINANCE.register,
            kind: 'political_committee_or_fund',
          },
        },
      ),
    );
    expect(container.querySelector('[aria-labelledby="cmt-states-h"]')).toBeNull();
    expect(container.querySelector('[aria-labelledby="cmt-names-h"]')).not.toBeNull();
  });

  it('counts printed donor names at other candidate committees and links each to its payments', async () => {
    await render('/money/committees/90001', withBlocks({ name_connections: NAME_CONNECTIONS }));
    const card = container.querySelector('[aria-labelledby="cmt-names-h"]')!;
    expect(card.querySelector('h2')?.textContent).toBe(
      'Donor names also at other candidate committees, 2026',
    );
    expect(card.textContent).toContain(
      '455 printed individual donor names · 61 also appear at another candidate committee',
    );
    const buckets = [...card.querySelectorAll('tbody th')].map((item) => item.textContent);
    expect(buckets).toEqual(['0', '1', '2', '3', '4 or more']);
    const links = [...card.querySelectorAll('a')];
    expect(links.map((link) => link.textContent)).toEqual([
      'Example, Avery5 other committees',
      'Example, Wen1 other committee',
    ]);
    expect(links[0].getAttribute('href')).toBe(
      '/money/names/Example%2C%20Avery?role=donor&year=2026&from=%2Fmoney%2Fcommittees%2F90001',
    );
    expect(card.textContent).toContain('A shared name does not show the same person.');
  });

  it('shows neither year card in a year with no contribution records held', async () => {
    await render(
      '/money/committees/90001',
      withBlocks({
        money_in: { ...FINANCE.money_in, state: 'not_reported' },
        name_connections: {
          ...NAME_CONNECTIONS,
          state: 'not_reported',
          numerator: null,
          denominator: null,
        },
      }),
    );
    expect(container.querySelector('[aria-labelledby="cmt-names-h"]')).toBeNull();
    expect(container.querySelector('[aria-labelledby="cmt-states-h"]')).toBeNull();
  });

  it('says when no names are held, or the connections are unavailable', async () => {
    await render(
      '/money/committees/90001',
      withBlocks({
        name_connections: {
          ...NAME_CONNECTIONS,
          state: 'not_reported',
          numerator: null,
          denominator: null,
        },
      }),
    );
    expect(container.querySelector('[aria-labelledby="cmt-names-h"]')?.textContent).toContain(
      'No individual contribution names are held for 2026',
    );
    act(() => root.unmount());
    root = createRoot(container);
    clearReadCache();
    await render(
      '/money/committees/90001',
      withBlocks({
        name_connections: {
          ...NAME_CONNECTIONS,
          state: 'unavailable',
          numerator: null,
          denominator: null,
        },
      }),
    );
    const card = container.querySelector('[aria-labelledby="cmt-names-h"]')!;
    expect(card.textContent).toContain('Name connections are unavailable for 2026');
    expect(card.querySelector('table')).toBeNull();
  });
});

describe('Committee page, return link', () => {
  it('falls back to Campaign finance when opened with no usable earlier page', async () => {
    await render('/money/committees/90001?from=https%3A%2F%2Fexample.test', loadedAnswers());
    const back = container.querySelector<HTMLAnchorElement>('.f-back');
    expect(back?.textContent).toBe('Back to Campaign finance');
    expect(back?.getAttribute('href')).toBe('/money');
  });

  it('keeps the named fallback while loading, on failure and when the record is gone', async () => {
    await render(
      '/money/committees/90001',
      loadedAnswers({ '/committees/90001/finance': { status: 500 } }),
    );
    expect(container.querySelector('.f-back')?.textContent).toBe('Back to Campaign finance');
    act(() => root.unmount());
    root = createRoot(container);
    clearReadCache();
    await render(
      '/money/committees/90001',
      loadedAnswers({ '/committees/90001/finance': { status: 404 } }),
    );
    expect(container.querySelector('.f-back')?.textContent).toBe('Back to Campaign finance');
  });

  it('returns to the earlier page when the address names one', async () => {
    await render('/money/committees/90001?from=%2Fmoney%2Fraces%2Fhouse-1a', loadedAnswers());
    const back = container.querySelector<HTMLAnchorElement>('.f-back');
    expect(back?.textContent).toBe('Back to Money by race');
    expect(back?.getAttribute('href')).toBe('/money/races/house-1a');
  });
});

describe('Contributions made and report availability', () => {
  const outgoing = [
    made('Example Printing Co', '200.0000', '2026-04-22', 21),
    {
      ...made('State Party-like name', '100.0000', '2026-03-03', 22),
      expenditure_type: 'Contribution',
      affected_committee_name: 'Example Recipient',
      affected_committee_registration_number: '30004',
      recipient_type: 'political_committee_or_fund',
      recipient_type_source: {
        snapshot_id: 'source',
        copied_at: '2026-10-27T17:00:00Z',
        source_url: 'https://cfb.mn.gov/register',
        retained: true,
      },
    },
    {
      ...made('Candidate-looking name', '50.0000', '2026-02-03', 23),
      expenditure_type: 'Contribution',
    },
  ];
  const answers = () =>
    loadedAnswers({
      '/finance/committees/90001/payments?direction=made': {
        status: 200,
        body: page('reported', outgoing),
      },
    });
  it('lists outgoing contributions once in their own tab with source-backed recipient types', async () => {
    await render('/money/committees/90001?tab=made', answers());
    const table = container.querySelector('[role="table"]')!;
    expect(table.getAttribute('aria-label')).toBe('Contributions made');
    expect(table.textContent).toContain('RECIPIENT TYPE');
    expect(table.textContent).toContain('Example Recipient');
    expect(table.textContent).toContain('Political committee or fund');
    expect(table.textContent).toContain('Type not given');
    expect(table.textContent).not.toContain('Example Printing Co');
    expect(text()).toContain('Itemized contributions made $150');
    expect(text()).not.toContain('Minnesota makes a committee name a recipient only once');
    const expand = table.querySelector<HTMLButtonElement>('button[aria-expanded]')!;
    await act(async () => expand.click());
    await act(async () => button('View source')!.click());
    expect(container.querySelector('[role="dialog"]')?.textContent).toContain('Recipient type');
    expect(container.querySelector('[role="dialog"]')?.textContent).toContain(
      'Retained registration copied Oct 27, 2026',
    );
  });
  it('keeps the Board’s zero totals separate from the selected amendment', async () => {
    await render(
      '/money/committees/90001?year=2026&report=7&report_snapshot=held',
      loadedAnswers({
        '/finance/committees/90001/report-figures': {
          status: 200,
          body: {
            ...reports([
              reportRow({
                filed_date: '2026-08-10',
                total_receipts: '0.0000',
                total_expenditures: '0.0000',
                figures_copied_at: '2026-08-18T18:00:00Z',
              }),
            ]),
            snapshot_id: 'held',
          },
        },
      }),
    );
    const official = container.querySelector('.cmt-official')!;
    expect(official.textContent).toContain('2026 Pre-Primary Report · Amendment 1');
    expect(official.textContent).toContain('Campaign Finance Board totals');
    expect(official.textContent).toContain('Total receipts$0');
    expect(official.textContent).toContain('Totals copied Aug 18, 2026');
    expect(official.textContent).toContain('The Board’s totals list $0 in expenditures');
    expect(official.textContent).not.toContain('The committee’s own report states $0');
    expect(official.textContent).toContain('We can’t confirm they include Amendment 1.');
    expect(official.textContent).not.toContain('as filed in the selected report');
  });

  it('keeps the approved heading on the original filing', async () => {
    await render(
      '/money/committees/90001',
      loadedAnswers({
        '/finance/committees/90001/report-figures': {
          status: 200,
          body: reports([reportRow({ effective_amendment_index: 0 })]),
        },
      }),
    );
    const official = container.querySelector('.cmt-official')!;
    expect(official.querySelector('h3')?.textContent).toBe('Totals from the filing');
    expect(official.textContent).toContain('2026 Pre-Primary Report · as filed');
    expect(official.textContent).not.toContain('We can’t confirm');
  });

  it('never substitutes the default year for an unavailable linked filing', async () => {
    await render('/money/committees/90001?year=2014&report=7', answers());
    expect(text()).toContain('The linked filing year is unavailable');
    expect(container.querySelector('.cmt-figures')).toBeNull();
  });
  it('reports a missing report even in a legacy link without a snapshot', async () => {
    await render('/money/committees/90001?report=999999', answers());
    expect(text()).toContain('This report is missing from the selected year');
    expect(container.querySelector('.cmt-figures')).toBeNull();
  });
  it('never substitutes another report when a catalogue row has been reused', async () => {
    await render('/money/committees/90001?report=7&report_snapshot=old', answers());
    expect(text()).toContain('The filing list has changed');
    expect(container.querySelector('.cmt-figures')).toBeNull();
    await act(async () => button('Show current reports')!.click());
    expect(text()).not.toContain('The filing list has changed');
  });
  it.each([
    ['made', 'Recipient', 'Matching itemized contributions made $100'],
    ['expenditures', 'Printing', 'Matching itemized expenditures $200'],
  ])('labels a filtered %s subtotal as matching records', async (tab, name, expected) => {
    await render(`/money/committees/90001?tab=${tab}&name=${name}`, answers());
    expect(container.querySelector('.cmt-summary')?.textContent).toContain(expected);
  });
  it('excludes outgoing contributions from expenditures and never reuses the aggregate tab count', async () => {
    await render('/money/committees/90001?tab=expenditures', answers());
    const table = container.querySelector('[role="table"]')!;
    expect(table.textContent).toContain('Example Printing Co');
    expect(table.textContent).not.toContain('Example Recipient');
    expect(table.textContent).not.toContain('Candidate-looking name');
    expect(text()).toContain('Total itemized expenditures $200');
    const tabs = [
      ...container.querySelectorAll(
        '[aria-label="Contribution kinds and expenditures"] [role="tab"]',
      ),
    ].map((node) => node.textContent);
    expect(tabs).toContain('Expenditures1');
    expect(tabs).toContain('Contributions made2');
  });
  it('keeps an unavailable selected report distinct from another report’s held figures', async () => {
    await render(
      '/money/committees/90001?report=8',
      loadedAnswers({
        '/finance/committees/90001/report-figures': {
          status: 200,
          body: reports([
            reportRow(),
            reportRow({
              record_number: 8,
              report_name: '2026 Pre-General Report',
              figures_state: 'unavailable',
              figures_reason: 'cutoff_mismatch',
            }),
          ]),
        },
      }),
    );
    const official = container.querySelector('.cmt-official')!;
    expect(official.textContent).toContain('2026 Pre-General Report');
    expect(official.querySelector('.cmt-figures')).toBeNull();
    expect(official.textContent).toContain(
      'The filing’s reported-through date does not match this report’s cutoff date',
    );
    expect(official.textContent).not.toContain('$438,900');
    expect(text()).toContain('Example, Jordan A');
  });
});

it('explains each served report-match reason without claiming the committee failed to file', () => {
  expect(unavailableFiguresReason('missing_filing')).toBe(
    'No financial figures are held for this committee and year',
  );
  expect(unavailableFiguresReason('missing_reported_through')).toBe(
    'The financial figures do not give a coverage end date',
  );
  expect(unavailableFiguresReason('special_election')).toBe(
    'These financial figures cannot be matched to a special-election report',
  );
  expect(unavailableFiguresReason('missing_cutoff')).toBe(
    'This report does not give a cutoff date',
  );
  expect(unavailableFiguresReason('ambiguous_cutoff')).toBe(
    'More than one report has the same cutoff date',
  );
  expect(unavailableFiguresReason(null)).toBe(
    'No matched financial figures are held for this report',
  );
});

describe('Committee matching station invoices', () => {
  const invoice = { key: 'a'.repeat(64), version: 'saved-version-2', page: 7 };
  const invoiceLinks = (scope: ParentNode = container) =>
    [...scope.querySelectorAll<HTMLAnchorElement>('a')].filter(
      (link) => link.textContent === 'Matching station invoice',
    );
  const answers = (payments: unknown[]) =>
    loadedAnswers({
      '/finance/committees/90001/payments?direction=made': {
        status: 200,
        body: page('reported', payments),
      },
    });
  it('links the exact checked row and its group to the saved invoice page with a return path', async () => {
    await render(
      '/money/committees/90001?year=2026&tab=expenditures',
      answers([
        {
          ...made('Example Printing Co', '20.0000', '2026-04-22', 21),
          matching_invoice: invoice,
        },
        made('Example Printing Co', '20.0000', '2026-04-22', 22),
      ]),
    );
    expect(invoiceLinks()).toHaveLength(1);
    const target = new URL(invoiceLinks()[0].href);
    expect(target.pathname).toContain(invoice.key);
    expect(target.searchParams.get('version')).toBe(invoice.version);
    expect(target.searchParams.get('page')).toBe('7');
    expect(target.searchParams.get('from')).toBe(
      '/money/committees/90001?year=2026&tab=expenditures',
    );
    await act(async () => container.querySelector<HTMLButtonElement>('.cmt-toggle')!.click());
    expect(invoiceLinks(container.querySelector('#cmt-pay-m0')!)).toHaveLength(1);
    expect(invoiceLinks(container.querySelector('#cmt-pay-m1')!)).toHaveLength(0);
  });
  it('does not infer an invoice from an identical payment without a checked link', async () => {
    await render(
      '/money/committees/90001?tab=expenditures',
      answers([made('Example Printing Co', '20.0000', '2026-04-22', 21)]),
    );
    expect(invoiceLinks()).toHaveLength(0);
    await act(async () => container.querySelector<HTMLButtonElement>('.cmt-toggle')!.click());
    expect(invoiceLinks()).toHaveLength(0);
  });
  it('keeps different invoices on their own rows rather than choosing a group invoice', async () => {
    await render(
      '/money/committees/90001?tab=expenditures',
      answers([
        {
          ...made('Example Printing Co', '20.0000', '2026-04-22', 21),
          matching_invoice: invoice,
        },
        {
          ...made('Example Printing Co', '30.0000', '2026-04-23', 22),
          matching_invoice: { ...invoice, page: 8 },
        },
      ]),
    );
    expect(invoiceLinks()).toHaveLength(0);
    await act(async () => container.querySelector<HTMLButtonElement>('.cmt-toggle')!.click());
    expect(invoiceLinks()).toHaveLength(2);
    expect(
      invoiceLinks()
        .map((link) => new URL(link.href).searchParams.get('page'))
        .sort(),
    ).toEqual(['7', '8']);
  });
});

it('opens the documented Rescue Minnesota account on exact Dashboard Enter without a register row', async () => {
  const source = 'https://cfb.mn.gov/pdf/bdactions/1628_Conciliation_Agreement.pdf';
  const id = 'thomas-datwyler-rescue-wardlow';
  const cite = {
    source_url: source,
    source: 'Minnesota Campaign Finance Board',
    locator: 'Board agreement, findings 1 and 3',
    pdf_page: 1,
  };
  await render('/home?q=%2341301', {
    '/finance/record-lookup': {
      status: 200,
      body: {
        confirmed: [
          {
            name: 'Rescue Minnesota',
            type: 'Independent expenditure political committee',
            registration: '41301',
            path: '/money/committees/41301',
            roles: [],
          },
        ],
        printed: [],
        partial: false,
        more: false,
      },
    },
    '/committees/41301/finance': { status: 404 },
    '/finance/committees/41301/report-figures': {
      status: 200,
      body: {
        ...reports([reportRow({ report_name: '2022 Year-end report' })]),
        registration_number: '41301',
        year: 2022,
        snapshot_id: 'current',
      },
    },
    '/finance/role-records': {
      status: 200,
      body: {
        documented_account: {
          registration: '41301',
          name: 'Rescue Minnesota',
          type: 'Independent expenditure political committee',
          jurisdiction: 'Minnesota',
          year: 2022,
          citation: cite,
        },
        findings: [
          {
            id: 'appointment:rescue',
            kind: 'appointment',
            title: 'Thomas Datwyler',
            fields: {
              person_id: id,
              role: 'Treasurer',
              identity_confirmed: true,
              supported_start: '2022-06-01',
              supported_end: '2022-06-30',
              period: 'June 2022 · exact service dates unconfirmed',
            },
            citations: [cite],
            qualifications: [],
          },
        ],
        scope: {},
        gaps: [],
        total: 1,
        source_version: 'checked',
      },
    },
  });
  const field = container.querySelector('input[role="combobox"]') as HTMLInputElement;
  expect(field.value).toBe('#41301');
  await act(async () =>
    field.form?.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })),
  );
  await vi.waitFor(() =>
    expect(container.querySelector('h1')?.textContent).toBe('Rescue Minnesota'),
  );
  expect(window.location.pathname).toBe('/money/committees/41301');
  expect(text()).toContain('Independent expenditure political committee');
  expect(text()).toContain('Registration number 41301');
  const paymentTabs = container.querySelectorAll<HTMLButtonElement>(
    '[aria-label="Contribution kinds and expenditures"] [role="tab"]',
  );
  expect(paymentTabs).toHaveLength(7);
  await act(async () => paymentTabs[6].click());
  expect(paymentTabs[6].getAttribute('aria-selected')).toBe('true');
  expect(text()).toContain('None held for 2022');
  const roles = [...container.querySelectorAll('.committee-officers h3')].map((h) => h.textContent);
  expect(roles).toEqual(['Chair', 'Treasurer']);
  expect(
    container.querySelector('.committee-officers [aria-label="Chair"]')?.textContent,
  ).toContain('Unavailable for this period');
  expect(text()).toContain('June 2022 · exact service dates unconfirmed');
  expect(container.querySelector('a[href^="/money/officers/' + id + '"]')).toBeTruthy();
  expect(container.querySelector('a[href="' + source + '"]')).toBeTruthy();
  expect(text()).not.toContain('$0');
  await act(async () => navigate('/money/committees/41301?year=2022&report=7&report_snapshot=old'));
  await vi.waitFor(() => expect(text()).toContain('The filing list has changed'));
  expect(container.querySelector('.cmt-figures')).toBeNull();
  await act(async () => button('Show current reports')!.click());
  expect(window.location.search).not.toContain('report');
  expect(container.querySelector('.cmt-figures')).not.toBeNull();
});

it('keeps the council and fund separate when following the dated signature in both directions', async () => {
  const source = 'https://register.cfb.mn.gov/pdf/bdinfo/agendas/2024_06_05_materials.pdf#page=40';
  const finance = {
    ...FINANCE,
    registration_number: '30686',
    committee_name: 'AFSCME Council 5 PEOPLE Fund',
    register: {
      ...FINANCE.register,
      kind: 'political_committee_or_fund',
      name: 'AFSCME Council 5 PEOPLE Fund',
    },
  };
  const letter = {
    registration: '30686',
    principal_id: '900',
    principal: 'AFSCME Council 5',
    fund: 'AFSCME PEOPLE Fund',
    printed_role: 'Deputy treasurer, AFSCME PEOPLE Fund',
    other_role: 'Political action director, AFSCME Council 5-AFL-CIO',
    date: '2024-05-14',
    heading: 'AFSCME PEOPLE Fund - 30686',
    signer: 'Kent Eken',
    citation: { source_url: source, locator: 'Page 40' },
    council_records: [],
  };
  await render('/money/committees/30686?tab=fund', {
    '/committees/30686/finance': { status: 200, body: finance },
    '/finance/role-records': {
      status: 200,
      body: { fund_connection: letter, findings: [], total: 0 },
    },
    '/lobbying/principals/900': { status: 404 },
  });
  await vi.waitFor(() => expect(text()).toContain('Kent Eken signed in 2 roles'));
  expect(text()).toContain(letter.printed_role);
  expect(text()).toContain(letter.other_role);
  expect(text()).toContain(
    'fund ownership, membership and the start and end of both roles unknown',
  );
  expect(container.querySelector('a[href="' + source + '"]')).toBeTruthy();
  const toCouncil = container.querySelector<HTMLAnchorElement>(
    'a[href^="/lobbying/principals/900"]',
  )!;
  await act(async () => toCouncil.click());
  await vi.waitFor(() =>
    expect(container.querySelector('h1')?.textContent).toBe('AFSCME Council 5'),
  );
  expect(text()).toContain('Parent, locals and funds');
  expect(text()).toContain('Annual lobbying reports are unavailable');
  const toFund = container.querySelector<HTMLAnchorElement>(
    'a[href^="/money/committees/30686?tab=fund"]',
  )!;
  await act(async () => toFund.click());
  await vi.waitFor(() =>
    expect(container.querySelector('h1')?.textContent).toBe('AFSCME Council 5 PEOPLE Fund'),
  );
  expect(text()).not.toContain('Annual lobbying reports are unavailable');
});

it('opens and dismisses public name suggestions on the full results page, with printed names kept apart', async () => {
  const match = {
    name: 'Minnesota Chamber of Commerce',
    type: 'Organization',
    path: '/lobbying/principals/444',
    roles: [],
  };
  await render('/search?q=Chamber', {
    '/finance/record-lookup': {
      status: 200,
      body: {
        confirmed: [match],
        printed: [
          {
            ...match,
            type: 'Printed payee',
            name: 'The Chamber',
            path: '/money/names/The%20Chamber?role=payee',
          },
        ],
        partial: false,
        more: false,
      },
    },
  });
  const field = container.querySelector<HTMLInputElement>('main [role="combobox"]');
  expect(field).toBeTruthy();
  await act(async () => field!.focus());
  expect(container.querySelectorAll('[role="option"]')).toHaveLength(2);
  await act(async () =>
    field!.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown', bubbles: true })),
  );
  expect(container.querySelector('[role="option"][aria-selected="true"]')?.textContent).toContain(
    match.name,
  );
  await act(async () =>
    field!.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })),
  );
  expect(container.querySelector('[role="listbox"]')).toBeNull();
  expect(container.querySelector('#unconfirmed')?.textContent).toBe('Identity unconfirmed · 1');
});

describe('committee officers for the chosen year', () => {
  const board =
    'https://cfb.mn.gov/reports-and-data/viewers/campaign-finance/candidates/90001/2026/';
  const listing = (role: string, name: string, observed = '2026-12-08') => ({
    id: 'appointment:board-page-90001-' + role,
    kind: 'appointment',
    title: name,
    fields: {
      person_id: 'board-page-90001-' + role,
      name_as_filed: name,
      registration: '90001',
      role,
      identity_confirmed: false,
      supported_start: null,
      supported_end: null,
      observation_date: observed,
      period:
        "Listed on the Board's committee page copied December 8, 2026 · service dates unconfirmed",
    },
    citations: [{ source_url: board, locator: 'Officers tab, registration 90001' }],
    qualifications: [],
  });
  const officers = (findings: unknown[]) =>
    loadedAnswers({
      '/finance/role-records': {
        status: 200,
        body: {
          findings,
          scope: {},
          gaps: [],
          total: findings.length,
          source_version: 'v',
        },
      },
    });
  const role = (name: string) =>
    container.querySelector(`.committee-officers [aria-label="${name}"]`)?.textContent ?? '';

  it("shows both officers with the directory's record", async () => {
    await render(
      '/money/committees/90001',
      officers([listing('Chair', 'Avery Quill'), listing('Treasurer', 'Blake Quill')]),
    );
    await vi.waitFor(() => expect(role('Chair')).toContain('Avery Quill'));
    expect(role('Treasurer')).toContain('Blake Quill');
    expect(text()).not.toContain('Unavailable for this period');
    expect(container.querySelectorAll(`.committee-officers a[href="${board}"]`)).toHaveLength(2);
  });

  it('keeps the Chair label when only a treasurer is named', async () => {
    await render('/money/committees/90001', officers([listing('Treasurer', 'Blake Quill')]));
    await vi.waitFor(() => expect(role('Treasurer')).toContain('Blake Quill'));
    expect(role('Chair')).toContain('Unavailable for this period');
  });

  it('keeps both labels when neither officer is named for the year', async () => {
    await render(
      '/money/committees/90001',
      officers([listing('Chair', 'Avery Quill', '2024-12-31')]),
    );
    await vi.waitFor(() => expect(role('Treasurer')).toContain('Unavailable for this period'));
    expect(role('Chair')).toContain('Unavailable for this period');
    expect(role('Chair')).not.toContain('Avery Quill');
  });
});

describe('All years committee filters', () => {
  it('keeps filing totals and named payments separate by year, clears old locators and returns to a year', async () => {
    await render(
      '/money/committees/90001?year=all&report=22&report_snapshot=old&release_id=old&record_number=1',
      {
        '/finance/committees/90001/report-figures?year=all': {
          status: 200,
          body: {
            registration_number: '90001',
            year: 'all',
            state: 'reported',
            years: [
              { year: 2026, reports: [reportRow()] },
              {
                year: 2025,
                reports: [
                  reportRow({
                    report_name: '2025 Annual report',
                    cut_off_date: '2025-12-31',
                    period_start: '2025-01-01',
                    contributions: '524.25',
                  }),
                ],
              },
            ],
          },
        },
        '/finance/committees/90001/payment-groups?direction=received&year=all&tab=individuals': {
          status: 200,
          body: {
            registration_number: '90001',
            year: 'all',
            state: 'reported',
            rows: [
              { year: 2026, name: 'Pat Lee', key: 'pat', payment_count: 2, amount: '450' },
              { year: 2025, name: 'Pat Lee', key: 'pat', payment_count: 1, amount: null },
            ],
            page: { has_more: false, offset: 0, limit: 20 },
          },
        },
        ...loadedAnswers(),
      },
    );
    expect(button('All years')?.getAttribute('aria-pressed')).toBe('true');
    expect(text()).toContain('Contributions$524');
    const history = container.querySelector('.cmt-official')!;
    expect(history.textContent).toContain('Yearly totals');
    expect(history.textContent).toContain('2025 Annual report · Amendment 1');
    expect(history.textContent).toContain('We can’t confirm they include Amendment 1.');
    const payments = container.querySelectorAll<HTMLAnchorElement>('.cmt-history-payment');
    expect(payments).toHaveLength(2);
    expect(payments[0].textContent).toContain('$450');
    expect(payments[1].textContent).toContain('Amount unavailable');
    expect(payments[1].getAttribute('href')).toBe('/money/committees/90001?year=2025&name=Pat+Lee');
    expect(container.querySelectorAll('.cmt-history-year')).toHaveLength(2);
    expect(
      vi.mocked(fetch).mock.calls.filter(([url]) => String(url).includes('/report-figures')),
    ).toHaveLength(1);
    await act(async () => button('2026')!.click());
    expect(window.location.search).toBe('');
    expect(button('2026')?.getAttribute('aria-pressed')).toBe('true');
    expect(container.querySelectorAll('.cmt-history-year')).toHaveLength(0);
  });

  it.each(['r1', 'r2'])(
    'pages independent expenditures across years without crossing releases (%s)',
    async (release) => {
      const endpoint = '/committees/90001/payments?direction=independent_by&sort=date&limit=250';
      const first = Array.from({ length: 250 }, (_, n) => ({
        ...made('Recent Printer', '15', '2026-05-02', n + 1),
        year: 2026,
      }));
      await render('/money/committees/90001?year=all', {
        [endpoint + '&offset=250']: {
          status: 200,
          body: page(
            'reported',
            [{ ...made('Older Printer', '75', '2017-03-02', 251), year: 2017 }],
            {
              release_id: release,
              page: { limit: 250, offset: 250, total_payments: 251, has_more: false },
            },
          ),
        },
        [endpoint]: {
          status: 200,
          body: page('reported', first, {
            page: { limit: 250, offset: 0, total_payments: 251, has_more: true },
          }),
        },
        ...loadedAnswers(),
      });
      const ie = () => container.querySelector('#committee-ie');
      const navigate = async (label: string) => {
        const control = [...ie()!.querySelectorAll('button')].find((b) => b.textContent === label);
        expect(control).toBeDefined();
        await act(async () => control!.click());
      };
      expect(ie()?.querySelectorAll('li')).toHaveLength(250);
      await navigate('Next');
      expect(window.location.search).toContain('ieOffset=250');
      if (release === 'r2') {
        expect(text()).not.toContain('Older Printer');
        await navigate('First page');
        expect(ie()?.querySelectorAll('li')).toHaveLength(250);
      } else {
        expect(ie()?.textContent).toContain('Older Printer');
        expect(ie()?.textContent).toContain('Filing year 2017');
        expect(ie()?.textContent).not.toContain('Recent Printer');
        await navigate('Previous');
        expect(ie()?.querySelectorAll('li')).toHaveLength(250);
        await navigate('Next');
      }
      await act(async () => button('2026')!.click());
      expect(window.location.search).toBe('');
      expect(text()).not.toContain('Older Printer');
    },
  );

  it('offers all years for the committee advertising tab and requests the unfiltered scope', async () => {
    await render('/money/committees/90001?year=2025&tab=advertising', loadedAnswers());
    const select = container.querySelector<HTMLSelectElement>('.acct-controls select')!;
    expect(select.querySelector('option[value="all"]')?.textContent).toBe('All years');
    await act(async () => {
      select.value = 'all';
      select.dispatchEvent(new Event('change', { bubbles: true }));
    });
    expect(window.location.search).toContain('year=all');
    const urls = vi
      .mocked(fetch)
      .mock.calls.map(([url]) => String(url))
      .filter((url) => url.includes('/media-buys/advertising?'));
    expect(urls.some((url) => url.includes('all_years=true') && !url.includes('year=20'))).toBe(
      true,
    );
  });
});

it('keeps a candidate committee payment visible when opening its filing year from All years', async () => {
  await render('/money/committees/90001?year=all&tab=committees', {
    '/finance/committees/90001/payment-groups?direction=received&year=all&tab=committees': {
      status: 200,
      body: {
        registration_number: '90001',
        year: 'all',
        state: 'reported',
        rows: [
          {
            year: 2026,
            name: 'Other candidate committee',
            amount: '234',
            payment_count: 1,
            key: 'committee',
          },
        ],
        page: { has_more: false, limit: 20, offset: 0 },
      },
    },
    ...loadedAnswers({
      '/committees/90001/payments?direction=received': {
        status: 200,
        body: page('reported', [
          received('Other candidate committee', 'Candidate Committee', '234', '2026-03-01', 234),
        ]),
      },
    }),
  });
  await act(async () =>
    container.querySelector<HTMLAnchorElement>('.cmt-history-payment')!.click(),
  );
  expect(window.location.search).toContain('year=2026');
  expect(window.location.search).toContain('tab=committees');
  expect(text()).toContain('Other candidate committee');
  expect(text()).toContain('$234');
});
