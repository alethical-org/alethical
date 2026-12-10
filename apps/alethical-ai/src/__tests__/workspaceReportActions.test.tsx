import { act, useState } from 'react';
import { useReportSelection } from '../workspace/useReportSelection';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { KeepFindings, SaveSearch } from '../workspace/actions';
import { clearReadCache } from '../api/read';
import type { InvestigationContext, ReportDetail } from '../workspace/api';
import { scopeText, retrievalLine } from '../workspace/pieces';
import { makeCsv, money, findingCitation } from '../workspace/outputs';
import { WorkspacePage } from '../workspace/WorkspacePage';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
const shared = vi.hoisted(() => ({
  canUseWorkspace: true,
  userId: 'local-reader',
  accessToken: 'reader',
  apiBaseUrl: 'https://workspace.example',
  retry: vi.fn(),
}));
vi.mock('../auth/session', () => ({ useResearchSession: () => shared }));
const ctx: InvestigationContext = {
  question: 'Which committees paid Acme?',
  scope: { kind: 'payee', term: 'Acme', year: 2026 },
  trail: [{ label: 'Research', path: '/research' }],
  position: '/search?q=Acme&year=2026',
};
const report: ReportDetail = {
  id: 'first',
  title: 'Printing June',
  status: 'draft',
  revision: 1,
  latest_version: null,
  updated_at: '2026-12-05T21:00:00Z',
  as_of: null,
  version: null,
  matter_id: null,
  finding_count: 1,
  contexts: [ctx],
  findings: [
    {
      id: 'key',
      evidence_key: 'release:row',
      context_ids: [],
      kind: 'payment',
      title: 'Payer → Apģērbs',
      fields: { amount: '4567.98' },
      qualifications: [],
      export_rows: {
        payment: [
          {
            payer: 'Payer',
            payee_as_filed: 'Apģērbs',
            amount: '4567.98',
            source_link: 'https://source.example/document',
            row_locator: 'row 7',
            source_version: 'release-2',
          },
        ],
      },
      citations: [
        {
          source: 'Board',
          source_url: 'https://source.example/document',
          retrieved_at: '2026-12-05',
          source_version: 'release-2',
          locator: 'row 7',
        },
      ],
    },
  ],
  totals: [{ type: 'payment', amount: '4567.98', currency: 'USD', count: 1 }],
  gaps: [],
  versions: [],
  export_kinds: ['payment'],
};
let root: Root, host: HTMLElement, fetcher: ReturnType<typeof vi.fn>;
function button(text: string) {
  const b = [...host.querySelectorAll('button')].find((x) => x.textContent?.trim() === text);
  if (!b) throw Error('Button not found: ' + text + ' in ' + host.textContent);
  return b;
}
const json = (data: unknown) => new Response(JSON.stringify({ data }), { status: 200 });
async function flush() {
  await act(async () => {
    await new Promise((r) => setTimeout(r, 4));
  });
}
async function click(text: string) {
  await act(async () => {
    button(text).click();
  });
  await flush();
}
beforeEach(() => {
  shared.canUseWorkspace = true;
  shared.userId = 'local-reader';
  shared.accessToken = 'reader';
  clearReadCache();
  host = document.createElement('div');
  document.body.appendChild(host);
  root = createRoot(host);
  fetcher = vi.fn();
  vi.stubGlobal('fetch', fetcher);
  Object.defineProperty(HTMLDialogElement.prototype, 'showModal', {
    configurable: true,
    value: function () {
      this.open = true;
    },
  });
  Object.defineProperty(HTMLDialogElement.prototype, 'close', {
    configurable: true,
    value: function () {
      this.open = false;
    },
  });
});
afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  vi.unstubAllGlobals();
});
describe('private report actions', () => {
  it('confirms the named draft, restores focus on cancel and retries a failed deletion', async () => {
    history.replaceState(null, '', '/reports/first');
    const writes: Record<string, unknown>[] = [];
    let complete!: () => void;
    fetcher.mockImplementation(async (path: string, init?: RequestInit) => {
      if (init?.method === 'DELETE') {
        expect(path).toMatch(/workspace\/reports\/first$/);
        writes.push(JSON.parse(String(init.body)));
        if (writes.length === 1) return new Response(null, { status: 503 });
        return new Promise<Response>((resolve) => {
          complete = () => resolve(new Response(null, { status: 204 }));
        });
      }
      return json(report);
    });
    await act(async () => root.render(<WorkspacePage page="report" id={report.id} />));
    await flush();
    const trigger = button('Delete report');
    expect(trigger.parentElement).toBe(button('Rename').parentElement);
    await click('Delete report');
    const dialog = () => host.querySelector<HTMLDialogElement>('dialog[open]')!;
    expect(dialog().textContent).toContain(report.title);
    expect(document.activeElement?.textContent).toBe('Cancel');
    await act(async () => {
      dialog().dispatchEvent(new Event('cancel', { cancelable: true }));
    });
    expect(dialog()).toBeNull();
    expect(document.activeElement).toBe(trigger);
    expect(writes).toHaveLength(0);
    await click('Delete report');
    async function confirm() {
      const deleteButton = [...dialog().querySelectorAll('button')].find(
        (b) => b.textContent === 'Delete report',
      )!;
      await act(async () => deleteButton.click());
      await flush();
    }
    await confirm();
    expect(dialog().querySelector('[role="alert"]')?.textContent).toContain('Try again');
    expect(location.pathname).toBe('/reports/first');
    await confirm();
    expect(button('Deleting…').disabled).toBe(true);
    expect(button('Cancel').disabled).toBe(true);
    await act(async () => {
      dialog().dispatchEvent(new Event('cancel', { cancelable: true }));
      button('Deleting…').click();
    });
    expect(dialog()).not.toBeNull();
    expect(writes[0]).toMatchObject({ expected_revision: 1, request_id: expect.any(String) });
    expect(writes).toEqual([writes[0], writes[0]]);
    await act(async () => complete());
    expect(location.pathname).toBe('/reports');
    fetcher.mockImplementation(async () => json({ items: [], next_cursor: null }));
    await act(async () => root.render(<WorkspacePage page="reports" />));
    await flush();
    expect(host.textContent).toContain('Report deleted');
    expect(history.state?.reportDeleted).toBeUndefined();
  });
  it('requires review of a renamed draft after a stale confirmation', async () => {
    history.replaceState(null, '', '/reports/first');
    let changed = false;
    fetcher.mockImplementation(async (_path: string, init?: RequestInit) => {
      if (init?.method === 'DELETE') {
        changed = true;
        return new Response(null, { status: 409 });
      }
      return json(changed ? { ...report, revision: 2, title: 'Revised title' } : report);
    });
    await act(async () => root.render(<WorkspacePage page="report" id={report.id} />));
    await flush();
    await click('Delete report');
    const confirm = () => host.querySelector<HTMLButtonElement>('dialog button.wk-confirm-delete')!;
    await act(async () => confirm().click());
    await flush();
    expect(confirm().disabled).toBe(true);
    expect(host.querySelector('dialog [role="alert"]')?.textContent).toContain(
      'This draft changed',
    );
    expect(document.activeElement).toBe(button('Close'));
    await click('Close');
    expect(host.querySelector('dialog[open]')).toBeNull();
    expect(document.activeElement).toBe(button('Delete report'));
    await click('Delete report');
    expect(host.querySelector('dialog h2')?.textContent).toContain('Revised title');
    expect(confirm().disabled).toBe(false);
  });
  it('uses one Start research link for an empty draft and keeps its saved date', async () => {
    history.replaceState(null, '', '/reports/first');
    fetcher.mockImplementation(async () =>
      json({ ...report, finding_count: 0, findings: [], contexts: [] }),
    );
    await act(async () => root.render(<WorkspacePage page="report" id={report.id} />));
    await flush();
    const empty = host.querySelector('.wk-card > p');
    expect(empty?.textContent?.trim()).toBe('Start research');
    expect(empty?.querySelector('a')?.pathname).toBe('/home');
    expect(host.querySelector('.wk-head + p')?.textContent?.trim()).toBe(
      'Draft · Saved Dec 5, 2026',
    );
  });
  it.each([
    ['saved', 1, true],
    ['draft', null, true],
    ['draft', null, false],
  ] as const)(
    'withholds deletion for status %s version %s with private access %s',
    async (status, version, access) => {
      shared.canUseWorkspace = access;
      const saved = { ...report, status, version, latest_version: 1, versions: [{ version: 1 }] };
      fetcher.mockImplementation(async () => json(saved));
      await act(async () => root.render(<WorkspacePage page="report" id={report.id} />));
      await flush();
      expect(host.textContent).not.toContain('Delete report');
      if (access && !version) expect(host.textContent).toContain('Rename');
      if (!access) expect(fetcher).not.toHaveBeenCalled();
    },
  );
  it.each([
    ['matters', 'matters', 'Saved client', '/clients/legacy'],
    ['matter', 'matters/legacy', 'Printing June', '/reports/first'],
    ['watchlists', 'watchlists', 'Saved watchlist', '/watchlists/legacy'],
    ['watchlist', 'watchlists/legacy', 'Held bill', '/bills/held'],
  ] as const)(
    'opens the existing %s record without legacy create actions',
    async (page, resource, label, href) => {
      const matter = { id: 'legacy', name: 'Saved client', type: 'client', report_count: 1 };
      const watch = { id: 'legacy', name: 'Saved watchlist', subject_count: 1 };
      const payload = {
        matters: { items: [matter], next_cursor: null },
        'matters/legacy': { ...matter, reports: [report], children: [], saved_searches: [] },
        watchlists: { items: [watch], next_cursor: null },
        'watchlists/legacy': {
          ...watch,
          subjects: [{ id: 'held', kind: 'bill', path: '/bills/held', label: 'Held bill' }],
          updates: [],
          gaps: [],
        },
      };
      fetcher.mockResolvedValue(json(payload[resource]));
      await act(async () => root.render(<WorkspacePage page={page} id="legacy" />));
      await flush();
      expect(
        [...host.querySelectorAll('a')].some(
          (a) => a.textContent?.includes(label) && a.pathname === href,
        ),
      ).toBe(true);
      expect(host.textContent).not.toMatch(
        /Create client or matter|Create watchlist|Add subject|New report/,
      );
    },
  );
  it('shows the approved saved searches explanation, and rerun and remove actions', async () => {
    fetcher.mockImplementation(async (path: string) =>
      json(
        path.endsWith('/summary')
          ? { saved_search_count: 1, report_count: 0 }
          : { items: [{ id: 's', context: ctx, saved_at: '2026-12-06' }], next_cursor: null },
      ),
    );
    await act(async () => root.render(<WorkspacePage page="saved-searches" />));
    await flush();
    const copy = [...host.querySelectorAll('.wk-content > p')].map((p) => p.textContent);
    expect(copy).toEqual([
      'Each one reruns its question and filters on current records when you open it',
    ]);
    expect(host.querySelector('a[aria-label^="Run again:"]')?.textContent).toBe('Run again');
    expect(host.querySelector('button[aria-label^="Remove saved search:"]')?.textContent).toBe(
      'Remove',
    );
  });
  it('offers only supported output choices and opens the resulting fixed report version', async () => {
    const assembled: Record<string, unknown>[] = [];
    fetcher.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path.endsWith('/report-options'))
        return json({ count: 1, export_kinds: ['payment'], totals: report.totals });
      if (path.endsWith('/assemble-report')) {
        assembled.push(JSON.parse(String(init?.body)));
        return json({ ...report, version: 2 });
      }
      return json({ items: path.includes('/reports?') ? [report] : [], next_cursor: null });
    });
    await act(async () =>
      root.render(
        <KeepFindings
          assembly
          context={ctx}
          sourceVersion="v1"
          findings={[{ id: 'r1', title: 'First payment' }]}
        />,
      ),
    );
    await click('Add to My reports (1)');
    const assemblyId = new URLSearchParams(location.search).get('assemble');
    expect(assemblyId).toBeTruthy();
    expect(location.pathname).toBe('/reports');
    shared.userId = 'other-reader';
    await act(async () => root.render(<WorkspacePage page="reports" />));
    expect(host.textContent).toContain('This selection is no longer available');
    expect(host.textContent).not.toContain('First payment');
    shared.canUseWorkspace = false;
    await act(async () => root.render(<WorkspacePage page="reports" />));
    expect(host.textContent).toContain('Private workspace');
    shared.userId = 'local-reader';
    shared.canUseWorkspace = true;
    await act(async () => root.render(<WorkspacePage page="reports" />));
    await flush();
    const legends = [...host.querySelectorAll('form legend')].map((el) => el.textContent);
    expect(legends[0]).toBe('Report');
    expect(legends).toContain('Selected findings · 1');
    expect(legends.at(-1)).toBe('Output (optional)');
    const destination = host.querySelector('form fieldset')!;
    const labels = [...destination.querySelectorAll('label')];
    expect(labels.map((l) => l.textContent?.trim())).toEqual(['Add to draft: Printing June']);
    expect(labels[0].querySelector('input')!.checked).toBe(true);
    expect(destination.querySelector('input[type=text],input:not([type])')).toBeNull();
    await flush();
    expect(legends).not.toContain('Set aside, not in the reopened save');
    expect(host.textContent).toContain('Export payment CSV');
    expect(host.textContent).not.toContain('Export chart CSV');
    const payment = [...host.querySelectorAll('label')]
      .find((l) => l.textContent?.includes('Export payment CSV'))!
      .querySelector('input')!;
    await act(async () => payment.click());
    await click('Save report');
    expect(assembled).toHaveLength(1);
    expect(assembled[0].groups).toMatchObject([{ ids: ['r1'] }]);
    expect(location.pathname).toBe('/reports/first');
    expect(new URLSearchParams(location.search).get('v')).toBe('2');
    expect(new URLSearchParams(location.search).get('output')).toBe('payment');
  });
  it('waits for intent, then saves exactly the current source rows and stays on the answer', async () => {
    const requests: Record<string, unknown>[] = [];
    fetcher.mockImplementation(async (_url, init) => {
      if (init.method === 'PUT') {
        requests.push(JSON.parse(init.body));
        return json(report);
      }
      return json({ items: [report], next_cursor: null });
    });
    await act(async () =>
      root.render(
        <KeepFindings
          context={ctx}
          sourceVersion="release-2"
          findings={[{ id: 'item-7', title: 'Acme payment' }]}
          allFilteredCount={310}
        />,
      ),
    );
    expect(fetcher).not.toHaveBeenCalled();
    await click('Add to My reports (1)');
    expect(host.querySelector('select')?.value).toBe(report.id);
    expect(host.querySelector('[type="radio"]')).toBeNull();
    await click('Add 1 finding');
    expect(requests).toHaveLength(1);
    expect(requests[0].add_groups).toEqual([
      {
        context: ctx,
        source_version: 'release-2',
        mode: 'selected',
        ids: ['item-7'],
      },
    ]);
    expect(host.querySelector('[role="status"]')?.textContent).toContain('Saved to Printing June');
    expect(host.querySelector('a')?.getAttribute('href')).toContain('/reports/first');
    expect(host.querySelector('button.f-btn')).toBeNull();
    await click('Close');
    await click('Add all filtered results (310)');
    await click('Add 310 findings');
    expect(requests[1].add_groups).toEqual([
      { context: ctx, source_version: 'release-2', mode: 'all_filtered' },
    ]);
  });
  it('keeps picks through a failed add, then closes selection and returns focus after retry', async () => {
    let writes = 0;
    fetcher.mockImplementation(async (_url, init) => {
      if (init.method !== 'PUT') return json({ items: [report], next_cursor: null });
      writes++;
      return writes === 1 ? new Response(null, { status: 500 }) : json(report);
    });
    function Results() {
      const [picked, change] = useState(false);
      const mode = useReportSelection('retry-test', () => change(false));
      return (
        <section>
          {mode.control}
          {mode.active && (
            <>
              <input
                type="checkbox"
                data-report-choice={mode.choiceId}
                aria-label="Select payment"
                checked={picked}
                onChange={(event) => change(event.target.checked)}
              />
              <KeepFindings
                context={ctx}
                sourceVersion="version"
                findings={picked ? [{ id: 'payment', title: 'Payment' }] : []}
                onSaved={mode.onSaved}
              />
            </>
          )}
        </section>
      );
    }
    await act(async () => root.render(<Results />));
    await click('Select for Report');
    const row = host.querySelector<HTMLInputElement>('[aria-label="Select payment"]')!;
    expect(document.activeElement).toBe(row);
    await act(async () => row.click());
    await click('Add to My reports (1)');
    await click('Add 1 finding');
    expect(host.querySelector('dialog')?.textContent).toContain('Couldn’t add findings');
    expect(row.checked).toBe(true);
    await click('Try again');
    expect(writes).toBe(2);
    expect(host.textContent).toContain('Saved to Printing June');
    expect(host.querySelector('input[type=checkbox]')).toBeNull();
    expect(document.activeElement?.textContent).toBe('Select for Report');
    await click('Select for Report');
    expect(host.querySelector<HTMLInputElement>('input[type=checkbox]')!.checked).toBe(false);
    await act(async () => document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })));
    expect(document.activeElement?.textContent).toBe('Select for Report');
  });
  it('keeps retry identity after an ambiguous failure', async () => {
    const keys: string[] = [];
    fetcher.mockImplementation(async (_url, init) => {
      if (init.method !== 'POST') return json({ saved: false });
      keys.push(JSON.parse(init.body).request_id);
      if (keys.length === 1) throw new TypeError('Lost response');
      return json({ id: 's1', context: ctx });
    });
    await act(async () => root.render(<SaveSearch context={ctx} />));
    await click('Save search');
    expect(host.textContent).toContain('Try again');
    await click('Try again');
    expect(keys[0]).toBeTruthy();
    expect(keys[1]).toBe(keys[0]);
    expect(host.textContent).toContain('Search saved');
  });
  it('freezes a large filtered scope before adding its complete set to a draft', async () => {
    const sent: [string, Record<string, unknown>][] = [];
    fetcher.mockImplementation(async (url, init) => {
      if (['POST', 'PUT'].includes(init.method)) {
        const payload = JSON.parse(init.body);
        sent.push([String(url), payload]);
        if (String(url).endsWith('/evidence-sets'))
          return json({
            id: 'set-1',
            status: 'ready',
            finding_count: 5000,
            error: null,
          });
        return json({ ...report, finding_count: 5000 });
      }
      return json({ items: [report], next_cursor: null });
    });
    await act(async () =>
      root.render(
        <KeepFindings
          context={ctx}
          sourceVersion="release-2"
          findings={[]}
          allFilteredCount={5000}
        />,
      ),
    );
    await click('Add all filtered results (5,000)');
    await click('Add 5,000 findings');
    await vi.waitFor(() => expect(sent).toHaveLength(2));
    expect(sent[0][0]).toMatch(/\/evidence-sets$/);
    expect(sent[0][1]).toMatchObject({
      context: ctx,
      source_version: 'release-2',
    });
    expect(sent[1][1].add_groups).toEqual([
      {
        context: ctx,
        source_version: 'release-2',
        mode: 'all_filtered',
        evidence_set_id: 'set-1',
      },
    ]);
  });
  it('offers older kept evidence with zero local picks, and only saves the chosen question', async () => {
    shared.accessToken = 'another-reader';
    const next = {
      ...ctx,
      question: 'Other question',
      position: '/investigate?q=other',
      scope: { kind: 'purpose', term: 'transportation' },
    };
    fetcher.mockImplementation(async (_url, init) =>
      json(['POST', 'PUT'].includes(init.method) ? report : { items: [report], next_cursor: null }),
    );
    await act(async () =>
      root.render(
        <KeepFindings
          context={ctx}
          sourceVersion="one"
          findings={[{ id: 'old', title: 'Earlier item' }]}
        />,
      ),
    );
    await act(async () =>
      root.render(
        <KeepFindings context={next} sourceVersion="two" findings={[]} allFilteredCount={20} />,
      ),
    );
    await click('Add kept findings (1)');
    const item = host.querySelector('input[type="checkbox"]') as HTMLInputElement;
    expect(item.checked).toBe(false);
    expect(host.querySelectorAll('fieldset')).toHaveLength(1);
    await act(async () => item.click());
    await click('Add 1 finding');
    const request = fetcher.mock.calls.find(([, args]) => args.method === 'PUT')!;
    expect(JSON.parse(request[1].body)).toMatchObject({
      expected_revision: report.revision,
      contexts: [ctx],
      add_groups: [{ context: ctx, mode: 'selected', ids: ['old'] }],
    });
  });
  it('withholds private actions and reads on a shared session', async () => {
    shared.canUseWorkspace = false;
    await act(async () =>
      root.render(
        <>
          <SaveSearch context={ctx} />
          <WorkspacePage page="reports" />
        </>,
      ),
    );
    expect(host.textContent).toContain('individual account');
    expect(fetcher).not.toHaveBeenCalled();
  });
  it('keeps report metadata inside one row link and exposes the private workspace navigation', async () => {
    fetcher.mockImplementation(async (url: string) => {
      if (url.endsWith('/summary')) return json({ saved_search_count: 2, report_count: 1 });
      return json({ items: url.includes('status=draft') ? [report] : [], next_cursor: null });
    });
    await act(async () => root.render(<WorkspacePage page="reports" />));
    await flush();
    const entry = host.querySelector('.wk-entry-list a[href^="/reports/first"]');
    expect(entry?.getAttribute('href')).toContain('/reports/first');
    expect(entry?.textContent).toContain('Printing June');
    expect(entry?.textContent).toContain('1 finding');
    expect(entry?.textContent).toContain('Draft');
    const nav = host.querySelector('nav[aria-label="Your workspace"]');
    expect(
      [...nav!.querySelectorAll<HTMLAnchorElement>('a')].map((a) => new URL(a.href).pathname),
    ).toEqual(['/following', '/saved-searches', '/reports', '/policy-ads']);
    expect(nav?.querySelector('a[href^="/saved-searches"]')?.textContent).toContain('2');
  });
  it('shows the saved question once and keeps the source link visible beside a collapsed citation', async () => {
    const saved = {
      ...report,
      title: ctx.question,
      contexts: [{ ...ctx, trail: [{ label: 'Home', path: '/home' }] }],
    };
    fetcher.mockImplementation(async () => json(saved));
    await act(async () => root.render(<WorkspacePage page="report" id={saved.id} />));
    await flush();
    expect(host.querySelector('h1')?.textContent).toBe(ctx.question);
    expect(Object.values(host.querySelectorAll('h3')).map((h) => h.textContent)).not.toContain(
      ctx.question,
    );
    expect(host.querySelector('section h2')?.textContent).toBe('Scope');
    expect(host.textContent).toContain(
      'Payee as filed: Acme · Record type: Campaign expenditures · Filing year: 2026',
    );
    expect(host.textContent).not.toContain('term Acme');
    expect([...host.querySelectorAll('a')].some((a) => a.textContent === 'Home')).toBe(false);
    const item = host.querySelector('.wk-findings li')!;
    expect(item.querySelector('details[open]')).toBeNull();
    expect(item.querySelector('.wk-actions a')?.getAttribute('href')).toBe(
      'https://source.example/document',
    );
    expect(item.querySelector('.wk-actions')?.textContent).toContain('Copy citation');
    expect(item.querySelector('.wk-actions')?.textContent).toContain('Remove');
    expect(item.querySelector('.wk-source')?.closest('details')?.textContent).toContain('row 7');
    const details = item.querySelector('.wk-source')!.closest('details')!;
    details.querySelector('summary')!.click();
    expect(details.textContent).toContain('Board');
    expect(item.querySelectorAll('a[href="https://source.example/document"]')).toHaveLength(1);
  });
  it('keeps one keyboard-accessible original when expanding citations, including distinct pages', async () => {
    const citation = report.findings[0].citations[0];
    const saved = {
      ...report,
      findings: [
        {
          ...report.findings[0],
          citations: [
            citation,
            {
              ...citation,
              document_id: 'retained-filing',
              pdf_page: 11,
              locator: 'Schedule B1, row 4',
            },
            {
              ...citation,
              document_id: 'retained-filing',
              pdf_page: 12,
              locator: 'Schedule B1, row 6',
            },
          ],
        },
      ],
    };
    fetcher.mockImplementation(async () => json(saved));
    await act(async () => root.render(<WorkspacePage page="report" id={saved.id} />));
    await flush();
    const item = host.querySelector('.wk-findings li')!;
    const details = item.querySelector('.wk-source')!.closest('details')!;
    const primary = item.querySelector<HTMLAnchorElement>('.wk-actions a')!;
    const pageLinks = () =>
      [...item.querySelectorAll<HTMLAnchorElement>('a')].filter(
        (a) => a.href === primary.href && !a.closest('details:not([open])'),
      );
    expect(primary.textContent).toBe('Open original · page 11');
    expect(pageLinks()).toEqual([primary]);
    primary.focus();
    expect(document.activeElement).toBe(primary);
    details.querySelector('summary')!.click();
    expect(details.open).toBe(true);
    expect(pageLinks()).toEqual([primary]);
    expect(details.textContent).toContain('Schedule B1, row 4');
    expect(details.querySelector('a[href^="https://source.example/"]')).not.toBeNull();
    expect(details.querySelector('a[href*="page=12"]')).not.toBeNull();
    expect(item.querySelector('.wk-actions')?.textContent).toContain('Copy citation');
    details.querySelector('summary')!.click();
    expect(pageLinks()).toEqual([primary]);
    primary.focus();
    expect(document.activeElement).toBe(primary);
  });
  it('opens a saved public copy in the signed-in reader and exports a portable link', async () => {
    const id = 'f1d97216-be36-4730-9015-61f9fca81d48';
    const apiPath = '/api/v1/finance/media-buys/public-copies/' + id;
    const path = '/media-buys/public-copies/' + id;
    const original = report.findings[0];
    const saved = {
      ...report,
      findings: [
        {
          ...original,
          citations: [
            {
              ...original.citations[0],
              approved_copy_url: apiPath,
              original_url: apiPath,
              source_url: apiPath,
              pdf_page: 2,
              link_purpose: 'Open public copy',
            },
          ],
          export_rows: { payment: [{ ...original.export_rows.payment![0], source_link: apiPath }] },
        },
      ],
    };
    fetcher.mockImplementation(async () => json(saved));
    await act(async () => root.render(<WorkspacePage page="report" id={saved.id} />));
    await flush();
    const link = host.querySelector<HTMLAnchorElement>('.wk-findings .wk-actions a');
    expect(link?.textContent).toBe('Open public copy · page 2');
    expect(link?.pathname).toBe(path);
    expect(new URL(link!.href).searchParams.get('page')).toBe('2');
    const csv = makeCsv(saved, 'payment');
    expect(csv).toContain(window.location.origin + path);
    expect(csv).not.toContain('/api/v1/');
    expect(findingCitation(saved.findings[0])).toContain(window.location.origin + path + '?page=2');
  });
  it('keeps cents, a source and its specific locator in version exports', () => {
    expect(money('4567.98')).toBe('$4,567');
    expect(money('-0.99')).toBe('$0');
    const csv = makeCsv({ ...report, version: 1 }, 'payment');
    expect(csv).toContain('saved_version,Version 1');
    expect(csv).toContain('4567.98');
    expect(csv).toContain('https://source.example/document,2026-12-05,row 7,release-2');
    expect(csv).toContain('Apģērbs');
    expect(csv).not.toContain('source_link');
  });
});

it('separates the requested scope from years observed, using only this question’s evidence', () => {
  const c = { ...ctx, id: 'one', scope: { ...ctx.scope, year: null } },
    other = { ...c, id: 'two' };
  const findings = [2024, 2026, 2020, null].map((year, index) => ({
    ...report.findings[0],
    fields: { filing_year: year },
    context_ids: [index === 2 ? 'two' : 'one'],
  }));
  const r = { ...report, contexts: [c, other], findings };
  expect(scopeText(c, r)).toBe(
    'Payee as filed: Acme · Record type: Campaign expenditures · All filing years · Filing years in saved findings: 2024, 2026',
  );
  expect(scopeText(ctx, r)).toBe(
    'Payee as filed: Acme · Record type: Campaign expenditures · Filing year: 2026',
  );
  expect(
    scopeText(c, {
      ...r,
      evidence_sets: [{ id: 'set', context_id: 'one', count: 2001, added_count: 2001 }],
    }),
  ).not.toContain('in saved findings');
  const source = {
    ...report.findings[0].citations[0],
    locator: 'Board expenditure download, row 18',
  };
  expect(retrievalLine(source)).toBe('Download retrieved Dec 5, 2026');
  expect(retrievalLine({ ...source, document_id: 'original' })).toBe(
    'Original retrieved Dec 5, 2026',
  );
});
