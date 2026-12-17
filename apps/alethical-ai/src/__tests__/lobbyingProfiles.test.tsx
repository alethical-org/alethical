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
