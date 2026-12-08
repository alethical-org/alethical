import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { FilingMoneyFlow } from '../pages/committee/FilingMoneyFlow';
import { OriginalFilingCitation, OriginalFilingRows } from '../pages/committee/OriginalFilingRows';
import type { KeepProps } from '../workspace/actions';

const { read, session, keep } = vi.hoisted(() => ({
  read: vi.fn(),
  session: vi.fn(),
  keep: vi.fn(),
}));
vi.mock('../api/read', async (original) => ({
  ...(await original<typeof import('../api/read')>()),
  useRead: read,
}));
vi.mock('../auth/session', async (original) => ({
  ...(await original<typeof import('../auth/session')>()),
  useResearchSession: session,
}));
vi.mock('../workspace/actions', () => ({
  KeepFindings: (props: KeepProps) => {
    keep(props);
    return <button>Add to My reports ({props.findings.length})</button>;
  },
}));

const here = '/money/committees/41047?tab=independent';
const doc = 'board-41047-2022-D-0';
const version = 'a'.repeat(64);
const edge = (id: string, fields: object, page: number) => ({
  id,
  title: id,
  fields,
  citations: [{ document_id: doc, pdf_page: page, source_version: version }],
});
const receipt = edge(
  'contribution',
  {
    from_name: 'Minnesota Chamber of Commerce',
    from_path: '/lobbying/principals/444',
    to_name: 'Pro Jobs Majority',
    to_path: here,
    relationship: 'Contributed to',
    schedule: 'Schedule A1-CR',
    cash: '825000.00',
    in_kind: '17302.00',
    amount: '842302.00',
    denominator: '852302.00',
    share: '98.8%',
  },
  4,
);
const payment = edge(
  'payment',
  {
    from_name: 'Pro Jobs Majority',
    from_path: here,
    to_name: 'Arena Communications',
    to_path: '/money/names/Arena%20Communications',
    relationship: 'Paid',
    schedule: 'Schedule B3',
    amount: '3683.00',
    payment_date: '2022-09-20',
    direction: 'For',
    purpose: 'Advertising - Print: Mail Ads',
  },
  8,
);
const purpose = edge(
  'purpose',
  {
    from_name: 'Arena Communications',
    from_path: '/money/names/Arena%20Communications',
    to_name: 'Jim Abeler',
    to_path: '/legislators/jim-abeler',
    relationship: 'Mail ads supporting (electoral purpose recorded)',
    schedule: 'Schedule B3',
    amount: null,
    payment_date: '2022-09-20',
  },
  8,
);
const data = {
  scope: { kind: 'filing_flow', registration: '41047', document: doc },
  source_version: version,
  findings: [receipt, payment, purpose],
  gaps: ['The filing does not identify which contributor funded this particular payment'],
};

let host: HTMLDivElement, root: Root;
beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  const store = new Map<string, string>();
  vi.stubGlobal('localStorage', {
    getItem: (key: string) => store.get(key) ?? null,
    setItem: (key: string, value: string) => store.set(key, value),
  });
  session.mockReturnValue({ canUseWorkspace: true, email: 'reader@example.test' });
  read.mockReturnValue({ data });
  keep.mockClear();
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
  vi.unstubAllGlobals();
});
describe('source-backed spending chart', () => {
  it('opens the exact filed page and each named profile and separates purpose from a payment', () => {
    act(() => root.render(<FilingMoneyFlow here={here} showExpenditure />));
    const links = [...host.querySelectorAll<HTMLAnchorElement>('.filing-flow-edge a')];
    const originals = links.filter((a) => a.textContent?.startsWith('View Schedule'));
    expect(originals.map((a) => new URL(a.href).searchParams.get('page'))).toEqual(['4', '8', '8']);
    expect(originals.every((a) => new URL(a.href).searchParams.get('version') === version)).toBe(
      true,
    );
    expect(links.every((a) => new URL(a.href).searchParams.get('from') === here)).toBe(true);
    expect(links.find((a) => a.textContent === 'Jim Abeler')!.pathname).toBe(
      '/legislators/jim-abeler',
    );
    expect(links.find((a) => a.textContent === 'Arena Communications')!.pathname).toBe(
      '/money/names/Arena%20Communications',
    );
    expect(host.querySelector('.filing-flow-line.purpose')!.parentElement?.textContent).not.toMatch(
      /\$/,
    );
    const expense = host.querySelector('.filing-flow-expense')!;
    expect(
      host.querySelector('ol')!.compareDocumentPosition(expense) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(expense.textContent).toContain('Support$3,683');
    expect(expense.textContent).toContain('OpposeNot established');
  });
  it('keeps a receipt tied to its page, checked row and own return target', async () => {
    const id = 'hospital-pac-pro-jobs-2022-contribution';
    const locator = 'Schedule A1-CR, Minn Hospital PAC, registration 40714';
    const fields = {
      contributor: 'Minn Hospital PAC',
      combined_contribution: '10000',
      share_of_contributions: '1.2%',
    };
    const hospital = edge(id, fields, 4);
    const citation = {
      ...hospital.citations[0],
      source: 'Pro Jobs Majority, 2022 September Report',
      locator,
    };
    read.mockReturnValue({ data: { ...data, receipts: [{ ...hospital, citations: [citation] }] } });
    const from = '/money/committees/41047?tab=receipts';
    act(() => root.render(<OriginalFilingRows view="receipts" here={from} />));
    const link = host.querySelector<HTMLAnchorElement>('td a')!;
    expect(host.textContent).toContain('Minn Hospital PAC$10,0001.2%');
    const url = new URL(link.href);
    expect(Object.fromEntries(url.searchParams)).toMatchObject({
      row: id,
      version,
      page: '4',
      from,
    });
    expect(link.dataset.returnKey).toBe('ledger-receipts-' + id);
    const writeText = vi.fn();
    vi.stubGlobal('navigator', { clipboard: { writeText } });
    act(() => root.render(<OriginalFilingCitation row={id} version={version} page={4} />));
    await act(async () => host.querySelector('button')!.click());
    expect(writeText.mock.calls[0][0]).toContain('PDF page 4. ' + locator);
    expect(writeText.mock.calls[0][0]).toContain('Alethical.AI (sign-in required)');
    expect(writeText.mock.calls[0][0]).not.toContain('from=');
    expect(host.textContent).toContain('Citation copied');
    act(() => root.render(<OriginalFilingCitation row={id} version={version} page={8} />));
    expect(host.textContent).not.toContain('40714');
    act(() => root.render(<OriginalFilingCitation row={id} version={'b'.repeat(64)} page={4} />));
    expect(host.textContent).toBe('Original source');
  });

  it('keeps the chosen source version and row across Back and rejects stale choices after a source change', () => {
    act(() => root.render(<FilingMoneyFlow here={here} showExpenditure />));
    expect(host.querySelector('input[type=checkbox]')).toBeNull();
    act(() => {
      const start = [...host.querySelectorAll('button')].find(
        (button) => button.textContent === 'Select for Report',
      );
      expect(start).toBeTruthy();
      start!.click();
    });
    act(() =>
      host.querySelector<HTMLInputElement>('[aria-label="Select expenditure row"]')!.click(),
    );
    expect(host.querySelectorAll('input:checked')).toHaveLength(2);
    expect(keep.mock.lastCall?.[0]).toMatchObject({
      context: { position: here, scope: data.scope },
      sourceVersion: version,
      findings: [{ id: 'payment' }],
    });
    act(() => root.render(null));
    act(() => root.render(<FilingMoneyFlow here={here} showExpenditure />));
    expect(host.querySelectorAll('input:checked')).toHaveLength(2);
    read.mockReturnValue({ data: { ...data, source_version: 'changed' } });
    act(() => root.render(<FilingMoneyFlow here={here} showExpenditure />));
    expect(host.querySelectorAll('input:checked')).toHaveLength(0);
  });
  it('keeps the chart readable in a read-only session and offers retry on a failed read', () => {
    session.mockReturnValue({ canUseWorkspace: false });
    act(() => root.render(<FilingMoneyFlow here={here} />));
    expect(host.querySelector('ol')).not.toBeNull();
    expect(host.querySelector('input')).toBeNull();
    expect(host.querySelector('.filing-flow-expense')).toBeNull();
    const retry = vi.fn();
    read.mockReturnValue({ data: null, failed: true, retry });
    act(() => root.render(<FilingMoneyFlow here={here} />));
    act(() => host.querySelector<HTMLButtonElement>('[role="alert"] button')!.click());
    expect(retry).toHaveBeenCalledOnce();
  });
});
