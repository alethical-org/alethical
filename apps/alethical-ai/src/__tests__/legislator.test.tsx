import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { clearReadCache } from '../api/read';
import {
  accountFigures,
  accountsFrom,
  contestLabel,
  DONOR_THRESHOLD_SENTENCE,
  type CommitteeYear,
  type FinanceYears,
} from '../parts/CampaignFinance';
import {
  candidacyNote,
  committeeIdFor,
  LegislatorProfile,
  serviceLine,
  type LegislatorRecord,
} from '../pages/Legislator';
import { matchRoute } from '../routes';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

vi.mock('../auth/session', () => ({
  useResearchSession: () => ({ apiBaseUrl: 'https://api.example.test', accessToken: 'token' }),
}));

const CURRENT: LegislatorRecord = {
  id: 'db54',
  slug: 'patty-acomb',
  full_name: 'Patty Acomb',
  current_service: {
    chamber: 'house',
    party: 'DFL',
    district: { code: '45B', label: 'District 45B' },
    profile_url: 'https://www.house.leg.state.mn.us/members/members.asp?id=15513',
  },
  committees: [
    { name: 'Energy Finance and Policy', role: 'Co-Chair' },
    { name: 'Taxes', role: null },
  ],
  service_history: {
    term: 4,
    periods: [{ chamber: 'house', initial_year: 2018, reelection_years: [2020] }],
  },
  campaign_committees: [
    { registration_number: '18272', committee_name: 'Acomb, Patty House Committee' },
  ],
  stats: { chief_bill_count: 1 },
};

const FORMER: LegislatorRecord = {
  id: 'fbc5',
  slug: 'former-member',
  full_name: 'Former Member',
  committees: [],
  campaign_committees: [],
  stats: { chief_bill_count: 0 },
};

const YEARS: FinanceYears = {
  link_state: 'confirmed',
  payment_copied_at: { contributions: '2026-10-28T17:39:35Z' },
  years: [
    { year: 2024, committees: [{ registration_number: '18272' }] },
    { year: 2025, committees: [{ registration_number: '18272' }] },
    { year: 2026, committees: [] },
  ],
};

const Y2025: CommitteeYear = {
  registration_number: '18272',
  committee_name: 'Acomb, Patty House Committee',
  register_kind: 'candidate_committee',
  checked: { checked_on: '2026-08-31' },
  split: {
    state: 'shown',
    reported_total: '30655.0000',
    reported_through: '2025-12-31',
    first_payment_on: '2025-01-13',
    last_payment_on: '2025-12-31',
  },
  money_in: {
    state: 'reported',
    itemized_contribution_total: '15130.0000',
    itemized_contribution_payments: 61,
    reported_period_start: '2025-01-01',
  },
  money_out: { state: 'reported', itemized_payment_total: '3485.5500', itemized_payments: 54 },
};

const Y2024: CommitteeYear = {
  ...Y2025,
  split: { state: 'no_reported_total', reported_total: null },
  money_in: { state: 'not_reported' },
  money_out: { state: 'reported', itemized_payment_total: '120.0000', itemized_payments: 1 },
};

const OUTSIDE_2025 = {
  state: 'reported',
  about: { office: 'House', district: '45B' },
  year: 2025,
  figures: { first_paid_on: '2025-08-13', last_paid_on: '2025-10-11' },
  groups: [
    {
      spender: 'Example Political Fund',
      spender_registration_number: '80012',
      spender_linkable: true,
      direction: 'For',
      amount: '5297.7400',
      amount_state: 'reported',
      first_paid_on: '2025-08-13',
      last_paid_on: '2025-10-11',
      undated_count: 0,
      row_count: 8,
    },
    {
      spender: 'Example Action PAC',
      spender_registration_number: '30037',
      spender_linkable: true,
      direction: 'Against',
      amount: null,
      row_count: 2,
    },
  ],
};

const BILL = {
  id: '94-2025-HF1596',
  file_type: 'HF',
  file_number: 1596,
  title: 'A bill for an act relating to Metropolitan Council; amending Minnesota Statutes 2024',
  current_status: 'House rule 4.20, interim disposition of bills, returned to',
  status_key: 'proposed',
  latest_action_at: '2025-04-01T00:00:00Z',
  ai_analysis: { short_title: 'Metropolitan Council Personnel Complaint Data as Public' },
};

function json(data: unknown, status = 200) {
  return new Response(JSON.stringify({ data }), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

let container: HTMLDivElement;
let root: Root;
let requests: string[];

beforeEach(() => {
  clearReadCache();
  container = document.createElement('div');
  document.body.append(container);
  root = createRoot(container);
  requests = [];
  window.scrollTo = vi.fn() as unknown as typeof window.scrollTo;
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  vi.unstubAllGlobals();
});

type Answer = (url: string) => Response | Promise<Response>;

async function settle() {
  for (let i = 0; i < 4; i += 1) {
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 0));
    });
  }
}

async function render(path: string, answer: Answer) {
  window.history.replaceState(null, '', path);
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      requests.push(input);
      return answer(input);
    }),
  );
  await act(async () => {
    root.render(<LegislatorProfile match={matchRoute(path.split('?')[0])!} />);
  });
  await settle();
}

function answering(record: LegislatorRecord, overrides: Partial<Record<string, Response>> = {}) {
  return (url: string): Response => {
    for (const [key, response] of Object.entries(overrides)) {
      if (url.includes(key) && response) return response.clone();
    }
    if (url.includes('/campaign-finance/years')) return json(YEARS);
    if (url.includes('/campaign-finance?year=2025'))
      return json({ year: 2025, committees: [Y2025] });
    if (url.includes('/campaign-finance?year=2024'))
      return json({ year: 2024, committees: [Y2024] });
    if (url.includes('/outside-spending') && url.includes('year=2025')) return json(OUTSIDE_2025);
    if (url.includes('/outside-spending'))
      return json({ state: 'not_reported', year: 2024, groups: [] });
    if (url.includes('/bills?role=chief_author')) return json([BILL]);
    if (url.endsWith('/sessions'))
      return json([
        { slug: '94-2025-regular', is_current: true, year_start: 2025, year_end: 2026 },
      ]);
    if (url.includes('/finance/legislative-committees'))
      return json([
        {
          id: 'c-energy',
          name: 'Energy Finance and Policy',
          chamber: 'Minnesota House of Representatives',
          session: '94-2025-regular',
        },
        {
          id: 'c-tax-h',
          name: 'Taxes',
          chamber: 'Minnesota House of Representatives',
          session: '94-2025-regular',
        },
        { id: 'c-tax-s', name: 'Taxes', chamber: 'Minnesota Senate', session: '94-2025-regular' },
      ]);
    if (url.includes('/finance/landing/counts'))
      return json({
        current_legislature_bills: {
          state: 'reported',
          count: 10518,
          first_year: 2025,
          last_year: 2026,
          copied_at: '2026-10-20T15:00:00Z',
        },
      });
    if (url.includes('/people/')) return new Response(null, { status: 404 });
    if (url.includes(`/legislators/${record.slug}?include`)) return json(record);
    return new Response(null, { status: 500 });
  };
}

const text = () => container.textContent ?? '';

describe('Legislator profile', () => {
  it('shows current service, committees with their members’ accounts links, and chief-authored bills', async () => {
    await render('/legislators/patty-acomb', answering(CURRENT));
    const voteLink = [...container.querySelectorAll('a')].find(
      (a) => a.textContent === 'View recorded votes',
    );
    const votes = new URL(voteLink!.href);
    expect(votes.pathname).toBe('/research/bills');
    expect(Object.fromEntries(votes.searchParams)).toMatchObject({
      tab: 'votes',
      subject_kind: 'legislator',
      subject: 'patty-acomb',
      from: '/legislators/patty-acomb',
    });

    expect(container.querySelector('h1')?.textContent).toBe('Patty Acomb');
    expect(text()).toContain('Serving as State Representative · House District 45B · DFL');
    expect(text()).toContain('Party as recorded: DFL');
    expect(text()).toContain('Elected to the House');
    const links = [...container.querySelectorAll('a')].map((a) => a.getAttribute('href'));
    expect(links).toContain(
      '/legislature/committees/c-energy/members?from=%2Flegislators%2Fpatty-acomb',
    );
    // Taxes exists in both chambers; the House member's row opens the House one.
    expect(links).toContain(
      '/legislature/committees/c-tax-h/members?from=%2Flegislators%2Fpatty-acomb',
    );
    expect(text()).toContain('Co-Chair');
    expect(text()).toContain('Member');
    // Plain-language title, never the statutory one.
    expect(text()).toContain('Metropolitan Council Personnel Complaint Data as Public');
    expect(text()).not.toContain('A bill for an act');
    expect(text()).toContain('HF 1596');
    expect(text()).toContain('Introduced · Apr 1, 2025');
    expect(text()).toContain('2025–26 session');
    expect(links).toContain('/bills/94-2025-HF1596?from=%2Flegislators%2Fpatty-acomb');
    expect(links).toContain(CURRENT.current_service!.profile_url);
    // Related records are stacked two-line link rows (eug-8, Round 34).
    const official = container.querySelector(`a[href="${CURRENT.current_service!.profile_url}"]`);
    expect(official?.className).toContain('f-row-link');
    expect(official?.closest('ul')?.className).toBe('f-row-links');
    expect(text()).toContain('Bills updated Oct 20, 2026');
    expect(text()).toContain('Payment files copied Oct 28, 2026');
  });

  it('shows each confirmed account’s newest year with both figures and the donor sentence', async () => {
    await render('/legislators/patty-acomb', answering(CURRENT));
    const card = container.querySelector('.cf-account')!;
    expect(card.textContent).toContain('Acomb, Patty House Committee');
    expect(card.textContent).toContain('Candidate committee · Registration number 18272');
    expect(card.textContent).toContain('Checked on Aug 31, 2026');
    expect(card.textContent).toContain('$30,655');
    expect(card.textContent).toContain('Report period Jan 1, 2025 to Dec 31, 2025');
    expect(card.textContent).toContain('$15,130');
    expect(card.textContent).toContain(
      'Payment period Jan 13, 2025 to Dec 31, 2025 · 61 payment records',
    );
    expect(card.textContent).toContain('$3,485');
    expect(card.textContent).toContain(DONOR_THRESHOLD_SENTENCE);
    expect(card.querySelector('.cf-notes p')?.textContent).toBe(DONOR_THRESHOLD_SENTENCE);
    const pressed = card.querySelector('[aria-pressed="true"]');
    expect(pressed?.textContent).toBe('2025');
    // Key figures under the name read the same account-year.
    expect(container.querySelector('.cf-key')?.textContent).toContain(
      'Acomb, Patty House Committee · Year 2025',
    );
    const open = [...card.querySelectorAll('a')].find((a) =>
      a.textContent?.includes('Open campaign'),
    );
    expect(open?.getAttribute('href')).toBe(
      '/money/committees/18272?year=2025&report=2025-12-31&from=%2Flegislators%2Fpatty-acomb',
    );
  });

  it('can read all held account years without adding reports or retaining one year in the header', async () => {
    await render('/legislators/patty-acomb', answering(CURRENT));
    const chip = (name: string) =>
      [...container.querySelectorAll<HTMLButtonElement>('.cf-year')].find(
        (b) => b.textContent === name,
      );
    expect(chip('All years')).toBeTruthy();
    await act(() => chip('All years')!.click());
    await settle();
    expect(window.location.search).toContain('year=all');
    expect(container.querySelector('.cf-key')).toBeNull();
    const account = container.querySelector('.cf-account')!;
    expect(account.querySelectorAll('.cf-figs')).toHaveLength(2);
    expect(account.textContent).toContain('$30,655');
    expect(account.textContent).toContain('Report total unavailable');
    expect(requests.some((url) => url.includes('campaign-finance?year=all'))).toBe(false);
    expect(
      requests.some(
        (url) =>
          url.includes('/outside-spending') && new URL(url).searchParams.get('year') === '2024',
      ),
    ).toBe(true);
    expect(
      requests.some(
        (url) => url.includes('group_by=spender') && !new URL(url).searchParams.has('year'),
      ),
    ).toBe(false);
    await act(() => chip('2024')!.click());
    await settle();
    expect(account.querySelectorAll('.cf-figs')).toHaveLength(1);
    expect(account.textContent).not.toContain('$30,655');
  });

  it('opens one geography report per account year in All years', async () => {
    await render(
      '/legislators/patty-acomb?year=all',
      answering(CURRENT, {
        '/campaign-finance?year=2024': json({
          year: 2024,
          committees: [{ ...Y2024, donor_states: { year: 2024, state: 'reported' } }],
        }),
        '/campaign-finance?year=2025': json({
          year: 2025,
          committees: [{ ...Y2025, donor_states: { year: 2025, state: 'reported' } }],
        }),
        '/contribution-geography': json({}, 404),
      }),
    );
    const geography = () =>
      [...container.querySelectorAll<HTMLButtonElement>('button')].filter((b) =>
        b.textContent?.startsWith('Contribution geography'),
      );
    expect(geography()).toHaveLength(2);
    await act(() => geography()[1].click());
    await settle();
    expect(requests.filter((u) => u.includes('/contribution-geography'))).toHaveLength(1);
    expect(requests.find((u) => u.includes('/contribution-geography'))).toContain('year=2024');
  });

  it.each([
    ['', 'All years'],
    ['&fy_9999=2026', '2026'],
  ])('shares All years except for explicit local choices %s', async (query, expected) => {
    await render(
      '/legislators/patty-acomb?tab=finance' + query,
      answering(CURRENT, {
        '/campaign-finance/years': json({
          ...YEARS,
          years: YEARS.years.map((item) => ({
            ...item,
            committees: item.year === 2026 ? [{ registration_number: '9999' }] : item.committees,
          })),
        }),
        '/campaign-finance?year=2026': json({
          year: 2026,
          committees: [{ registration_number: '9999', committee_name: 'Second account' }],
        }),
      }),
    );
    const [first, second] = container.querySelectorAll('.cf-account');
    const chip = [...first.querySelectorAll<HTMLButtonElement>('.cf-year')].find(
      (b) => b.textContent === 'All years',
    )!;
    await act(() => chip.click());
    await settle();
    expect(second.querySelector('.cf-year[aria-pressed=true]')?.textContent).toBe(expected);
    expect(new URLSearchParams(window.location.search).get('year')).toBe('all');
    expect(first.querySelectorAll('.cf-figs')).toHaveLength(2);
    expect(window.location.search).toContain('fy_18272=all');
  });
  it('keeps a mismatched annual report out of All years', async () => {
    await render(
      '/legislators/patty-acomb?year=all',
      answering(CURRENT, {
        '/campaign-finance?year=2024': json({ year: 2025, committees: [Y2025] }),
      }),
    );
    expect(container.querySelectorAll('.cf-account .cf-figs')).toHaveLength(1);
    expect(container.querySelector('.cf-account')?.textContent).toContain('Couldn’t load accounts');
  });

  it.each(['finance', 'outside', 'donors', 'pacs'])(
    'keeps All years available on the %s tab',
    async (tab) => {
      await render('/legislators/patty-acomb?tab=' + tab + '&year=2024', answering(CURRENT));
      const chips = () =>
        Array.from(container.querySelectorAll<HTMLButtonElement>('.cf-years button'));
      expect(chips().map((button) => button.textContent)).toEqual(['All years', '2025', '2024']);
      await act(() => chips()[0].click());
      await settle();
      const params = new URLSearchParams(window.location.search);
      expect(params.get('tab')).toBe(tab);
      expect(params.get('year')).toBe('all');
      expect(chips()[0].getAttribute('aria-pressed')).toBe('true');
      if (tab === 'donors' || tab === 'pacs') {
        const link = container.querySelector<HTMLAnchorElement>(
          '.cf a[href*="/money/committees/18272"]',
        )!;
        const target = new URL(link.href);
        expect(target.searchParams.get('year')).toBe('all');
        expect(target.searchParams.get('tab')).toBe(
          tab === 'donors' ? 'individuals' : 'committees',
        );
        expect(target.searchParams.get('from')).toBe(
          window.location.pathname + window.location.search,
        );
      }
      if (tab === 'outside')
        expect(container.querySelector('.cf-contest')?.textContent).toContain('2025');
    },
  );

  it('lists outside spending by contest as filed, and an unknown amount as incomplete', async () => {
    await render('/legislators/patty-acomb', answering(CURRENT));
    const contest = container.querySelector('.cf-contest')!;
    expect(contest.textContent?.replace(/\u00a0/g, ' ')).toContain(
      'State Representative · District 45B · 2025',
    );
    expect(contest.textContent).toContain('Payments dated Aug 13, 2025 to Oct 11, 2025');
    expect(contest.textContent).toContain('Example Political Fund');
    expect(contest.textContent).toContain('For');
    expect(contest.textContent).toContain('$5,297');
    expect(contest.textContent).toContain('8 payment records');
    expect(contest.textContent).toContain('Missing payment amount');
    expect(text()).not.toContain('No confirmed records held');
  });

  it('uses each outside group’s own dates and distinguishes missing amounts from missing periods', async () => {
    const base = answering(CURRENT);
    await render('/legislators/patty-acomb', (url) => {
      if (url.includes('/outside-spending'))
        return json({
          ...OUTSIDE_2025,
          groups: [
            {
              ...OUTSIDE_2025.groups[0],
              first_paid_on: '2025-02-01',
              last_paid_on: '2025-02-02',
              amount: '-50',
              amount_state: 'reported',
            },
            {
              ...OUTSIDE_2025.groups[1],
              amount: null,
              amount_state: 'incomplete_period',
              undated_count: 1,
              first_paid_on: null,
              last_paid_on: null,
            },
            {
              ...OUTSIDE_2025.groups[0],
              spender: 'Zero Fund',
              amount: '0',
              amount_state: 'reported',
              first_paid_on: null,
              last_paid_on: null,
              undated_count: 2,
              first_year: 2024,
              last_year: 2025,
            },
          ],
        });
      return base(url);
    });
    const rows = [...container.querySelectorAll('.cf-outside li')];
    expect(rows[0].textContent).toContain('Payments dated Feb 1, 2025 to Feb 2, 2025');
    expect(rows[0].textContent).toContain('−$50');
    expect(rows[0].textContent).not.toContain('Oct 11');
    expect(rows[1].textContent).toContain('Reporting period incomplete');
    expect(rows[1].textContent).not.toContain('Missing payment amount');
    expect(rows[2].textContent).toContain('$0');
    expect(rows[2].textContent).toContain('Filing years 2024–2025');
    expect(container.querySelector('.cf-contest-head')?.textContent).not.toContain(
      'Payments dated',
    );
  });

  it('a year with no report total and no itemized rows says so, never $0', async () => {
    await render('/legislators/patty-acomb?year=2024', answering(CURRENT));
    const card = container.querySelector('.cf-account')!;
    expect(card.querySelector('[aria-pressed="true"]')?.textContent).toBe('2024');
    expect(card.textContent).toContain('Report total unavailable');
    expect(card.textContent).toContain('Not reported');
    expect(card.textContent).not.toContain('$0');
    expect(card.textContent).toContain('We do not hold an official contribution total');
    // The notes are one group: with a 2-sentence note beside it, the donor line ends with a period.
    expect(card.querySelector('.cf-notes p')?.textContent).toBe(`${DONOR_THRESHOLD_SENTENCE}.`);
    expect(text()).toContain('No confirmed records held');
  });

  it('a requested year the account does not hold gets its own Not held chip', async () => {
    await render('/legislators/patty-acomb?year=2019', answering(CURRENT));
    const card = container.querySelector('.cf-account')!;
    expect(card.querySelector('[aria-pressed="true"]')?.textContent).toBe('2019');
    expect(card.textContent).toContain('Not held');
    expect(requests.some((url) => url.includes('campaign-finance?year=2019'))).toBe(false);
  });

  it('never says no bills are held when the record counts some the list did not return', async () => {
    // The live server: stats count 20 chief-authored bills while the list comes back empty.
    await render(
      '/legislators/patty-acomb',
      answering({ ...CURRENT, stats: { chief_bill_count: 20 } }, { '/bills?role': json([]) }),
    );
    expect(text()).not.toContain('No chief-authored bills held');
  });

  it('uses the served bill total instead of the broader profile total', async () => {
    await render(
      '/legislators/patty-acomb',
      answering(
        { ...CURRENT, stats: { chief_bill_count: 200 } },
        {
          '/bills?role': new Response(JSON.stringify({ data: [BILL], page: { total: 1 } }), {
            status: 200,
          }),
        },
      ),
    );
    expect(text()).not.toContain('Page 1 of');
    expect(text()).toContain('Introduced · Apr 1, 2025');
  });

  it('keeps the served bill page labelled during a slow or failed next page', async () => {
    let finish!: (response: Response) => void;
    const next = new Promise<Response>((resolve) => {
      finish = resolve;
    });
    const other = answering(CURRENT);
    await render('/legislators/patty-acomb', (url) => {
      if (url.includes('/bills?role')) {
        if (url.includes('offset=20')) return next;
        return new Response(
          JSON.stringify({ data: [BILL], page: { total: 21, limit: 20, offset: 0 } }),
        );
      }
      return other(url);
    });
    const bills = container.querySelector('[aria-labelledby="bills-heading"]')!;
    const button = [...bills.querySelectorAll('button')].find((b) => b.textContent === 'Next')!;
    await act(async () => button.click());
    await settle();
    expect(bills.textContent).toContain('Page 1 of 2');
    expect(bills.textContent).toContain('Updating');
    expect(button.getAttribute('aria-disabled')).toBe('true');
    expect(bills.textContent).toContain(BILL.ai_analysis.short_title);
    await act(async () => finish(new Response(null, { status: 500 })));
    await settle();
    expect(bills.textContent).toContain('Page 1 of 2');
    expect(bills.textContent).not.toContain('Page 2 of');
    expect(bills.textContent).toContain('Try again');
  });

  it('explains an empty summarized list without denying held unsummarized bills', async () => {
    await render(
      '/legislators/patty-acomb',
      answering(
        { ...CURRENT, stats: { chief_bill_count: 20 } },
        {
          '/bills?role': new Response(JSON.stringify({ data: [], page: { total: 0 } }), {
            status: 200,
          }),
        },
      ),
    );
    expect(text()).toContain('No chief-authored bills are available for this session');
  });

  it('names an unsummarized authored bill by its official description and links to both records', async () => {
    const bill = {
      ...BILL,
      id: '94-2025-HF642',
      file_type: 'HF',
      file_number: 642,
      description: 'Limited home distillation permitted.',
      official_url: 'https://www.revisor.mn.gov/bills/94/2025/0/HF/642/',
      summary_available: false,
      ai_analysis: null,
    };
    await render(
      '/legislators/patty-acomb',
      answering(CURRENT, {
        '/bills?role': new Response(JSON.stringify({ data: [bill], page: { total: 1 } }), {
          status: 200,
        }),
      }),
    );
    const row = container.querySelector('[aria-labelledby="bills-heading"] li')!;
    expect(row.querySelector('.lg2-bill-title')?.textContent).toBe(bill.description);
    expect(row.querySelector('a')?.getAttribute('href')).toContain('/bills/94-2025-HF642?from=');
    const unavailable = row.querySelector('.f-bill-summary-unavailable')!;
    expect(unavailable.textContent).toContain('Summary unavailable');
    expect(unavailable.querySelector('a')?.getAttribute('href')).toBe(bill.official_url);
  });

  it('a former legislator inherits no current title, party, district or committees', async () => {
    await render(
      '/legislators/former-member',
      answering(FORMER, {
        '/campaign-finance/years': json({ link_state: 'unconfirmed', years: [] }),
        '/bills?role': new Response(JSON.stringify({ data: [], page: { total: 0 } }), {
          status: 200,
        }),
      }),
    );
    expect(container.querySelector('h1')?.textContent).toBe('Former Member');
    expect(text()).not.toContain('Serving as');
    expect(text()).not.toContain('Party as recorded');
    expect(text()).toContain('Committee assignments are held for current service only');
    expect(text()).toContain('No campaign committee is confirmed for this service record');
    expect(text()).toContain('No chief-authored bills are available for this session');
    expect(text()).not.toContain('Official source website');
    expect(requests.some((url) => url.includes('/finance/legislative-committees'))).toBe(false);
  });

  it('shows the bills failure with Try again', async () => {
    await render(
      '/legislators/patty-acomb',
      answering(CURRENT, { '/bills?role': new Response(null, { status: 500 }) }),
    );
    expect(text()).toContain('Couldn’t load bills. This is a problem on our side.');
    expect(
      [...container.querySelectorAll('button')].some((b) => b.textContent === 'Try again'),
    ).toBe(true);
  });

  it('answers an unknown record with the unavailable state', async () => {
    await render('/legislators/nobody', () => new Response(null, { status: 404 }));
    expect(container.querySelector('h1')?.textContent).toBe('This record is no longer available');
    expect(text()).toContain('No legislator record with this reference is in the current copy.');
  });

  it('a failed record read offers Try again and shows no other record', async () => {
    await render('/legislators/patty-acomb', () => new Response(null, { status: 503 }));
    expect(text()).toContain('Couldn’t load record');
    expect(text()).not.toContain('problem on our side');
    expect(container.querySelector('h1')).toBeNull();
  });

  it('shows a return link only when reached with from', async () => {
    await render(
      '/legislators/patty-acomb?from=%2Fpeople%3Ftype%3Dlegislators',
      answering(CURRENT),
    );
    const back = container.querySelector('.f-back');
    expect(back?.textContent).toBe('Back to People');
    expect(back?.getAttribute('href')).toBe('/people?type=legislators');
  });
});

describe('Legislator helpers', () => {
  it('names each candidacy’s own election in its related row', () => {
    expect(
      candidacyNote({
        candidateId: 'c',
        office: 'State Representative',
        votingArea: 'District 45B',
        election: { date: '2024-11-05', type: 'general' },
      }),
    ).toBe('2024 general · State Representative, District 45B');
  });

  it('names each seat fact once when the served office repeats the voting area', () => {
    expect(
      candidacyNote({
        candidateId: 'c',
        office: 'State Representative District 56A',
        votingArea: 'House District 56A',
        election: { date: '2026-11-03', type: 'general' },
      }),
    ).toBe('2026 general · State Representative, District 56A');
  });

  it('names a current seat and never a former one', () => {
    expect(serviceLine(CURRENT)).toBe('Serving as State Representative · House District 45B · DFL');
    expect(serviceLine(FORMER)).toBeNull();
  });

  it('matches a committee by name in the member’s chamber, never across chambers', () => {
    const list = [
      {
        id: 'h',
        name: 'Taxes',
        chamber: 'Minnesota House of Representatives',
        session: '94-2025-regular',
      },
      { id: 's', name: 'Taxes', chamber: 'Minnesota Senate', session: '94-2025-regular' },
      {
        id: 'h2',
        name: 'Taxes',
        chamber: 'Minnesota House of Representatives',
        session: '94-2025-special-1',
      },
    ];
    expect(committeeIdFor('Taxes', 'Senate', list)).toBe('s');
    expect(committeeIdFor('Taxes', 'House', list)).toBe('h');
    expect(committeeIdFor('Taxes', '', list)).toBeNull();
    expect(committeeIdFor('Unknown', 'House', list)).toBeNull();
  });

  it('lists accounts only once confirmed, each with its own years newest first', () => {
    expect(accountsFrom({ ...YEARS, link_state: 'unconfirmed' })).toEqual([]);
    expect(accountsFrom(YEARS, CURRENT.campaign_committees)).toEqual([
      { registrationNumber: '18272', name: 'Acomb, Patty House Committee', years: [2025, 2024] },
    ]);
  });

  it('keeps the report total and the itemized sum as separate figures', () => {
    const [reported, contributions, expenditures] = accountFigures(Y2025);
    expect(reported).toMatchObject({
      label: 'Reported contributions',
      value: '$30,655',
      isFigure: true,
    });
    expect(contributions).toMatchObject({ label: 'Itemized contributions', value: '$15,130' });
    expect(expenditures).toMatchObject({
      label: 'Itemized expenditures',
      basis: '54 payment records',
    });
    expect(accountFigures(null).map((figure) => figure.value)).toEqual([
      'Not held',
      'Not held',
      'Not held',
    ]);
    const unavailable = accountFigures({ ...Y2025, money_in: { state: 'unavailable' } });
    expect(unavailable[1].value).toBe("Couldn't load this");
  });

  it('names a contest by seat, district and year', () => {
    expect(contestLabel('Senate', '12', 2026)).toBe(
      'State Senator · District\u00a012\u00a0·\u00a02026',
    );
    expect(contestLabel('Governor', null, 2026)).toBe('Governor · 2026');
  });
});

it('reads checked station files for the exact legislator slug', async () => {
  await render(
    '/legislators/patty-acomb',
    answering(CURRENT, {
      '/media-buys/connections': json({ files: [], groups: [], total: 0 }),
    }),
  );
  expect(text()).toContain('No TV station files have a checked connection to Patty Acomb');
  const path = requests
    .map((url) => new URL(url))
    .find((url) => url.pathname.endsWith('/media-buys/connections'));
  expect(path?.searchParams.get('kind')).toBe('legislator');
  expect(path?.searchParams.get('target')).toBe('patty-acomb');
});

it('requests the finance years while the legislator service record is still loading', async () => {
  let finish!: (value: Response) => void;
  const pending = new Promise<Response>((resolve) => {
    finish = resolve;
  });
  const fallback = answering(CURRENT);
  await render('/legislators/patty-acomb', (url) =>
    url.includes('/legislators/patty-acomb?include=') ? pending : fallback(url),
  );
  expect(
    requests.some((url) => url.includes('/legislators/patty-acomb/campaign-finance/years?')),
  ).toBe(true);
  await act(async () => finish(json(CURRENT)));
  await settle();
  expect(container.querySelector('h1')?.textContent).toContain(CURRENT.full_name);
});
