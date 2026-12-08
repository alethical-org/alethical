import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, beforeEach, it, expect, vi } from 'vitest';
import { clearReadCache } from '../api/read';
import { InvestigationEntry } from '../investigation/answerRequest';
import { Investigation } from '../investigation/Investigation';
import { navigate } from '../router';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
vi.mock('../auth/session', () => ({
  useResearchSession: () => ({
    canUseWorkspace: true,
    accessToken: 'test-token',
    email: 'reader@example.test',
    apiBaseUrl: 'https://api.example',
  }),
}));
const home = '/investigate?q=Which+committees+paid+Test+Film%3F';
const question = 'Which committees paid Test Film?';
const scope = { kind: 'payee', term: 'Test Film' };
const records = ['record-a', 'record-b'].map((id, index) => ({
  id,
  kind: 'payment',
  title: id,
  fields: { amount: String(index + 1), committee: 'Test committee', payee: 'Test Film' },
  citations: [],
  qualifications: [],
}));
const saved = (id: string, pick: number) => ({
  id,
  context: { question, scope, position: home, trail: [] },
  source_version: 'held-version',
  picks: [{ id: records[pick].id, title: records[pick].title }],
  scroll_y: 0,
});
let host: HTMLDivElement, root: ReturnType<typeof createRoot>;
beforeEach(() => {
  vi.stubGlobal('scrollTo', vi.fn());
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
const wait = () =>
  act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 12));
  });
const ok = (data: unknown) => new Response(JSON.stringify({ data }));
it('reopens only the saved rows from the pinned source, including switching between two saves of the same question', async () => {
  let unblock: (x: Response) => void = () => {};
  const sourceReads: string[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const u = new URL(input);
      if (u.pathname.endsWith('/workspace/investigations/first'))
        return new Promise<Response>((r) => {
          unblock = r;
        });
      if (u.pathname.endsWith('/workspace/investigations/second')) return ok(saved('second', 1));
      if (u.pathname.endsWith('/finance/investigations')) {
        sourceReads.push(u.searchParams.get('version') ?? '');
        return ok({
          state: 'reported',
          scope,
          findings: records,
          source_version: 'held-version',
          total: 2,
          registrations: 1,
          amount: '3.00',
          amount_count: 2,
        });
      }
      return ok({});
    }),
  );
  await act(async () => {
    navigate(home + '&savedInvestigation=first');
    root.render(
      <InvestigationEntry>{(req) => <Investigation request={req} />}</InvestigationEntry>,
    );
  });
  await wait();
  expect(sourceReads).toEqual([]);
  await act(async () => unblock(ok(saved('first', 0))));
  await wait();
  const checked = () =>
    Array.from(
      host.querySelectorAll<HTMLInputElement>('#investigation-evidence input[type=checkbox]'),
    ).map((el) => el.checked);
  expect(sourceReads).toEqual(['held-version']);
  expect(checked()).toEqual([true, false]);
  await act(async () =>
    host.querySelector<HTMLInputElement>('#investigation-evidence input:checked')?.click(),
  );
  await act(async () => navigate(home + '&savedInvestigation=second'));
  await wait();
  expect(checked()).toEqual([false, true]);
});
it('retains original saved labels when the held source changes and requests current results only after the reader chooses them', async () => {
  const versions: (string | null)[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const u = new URL(input);
      if (u.pathname.endsWith('/workspace/investigations/old')) return ok(saved('old', 0));
      if (u.pathname.endsWith('/finance/investigations')) {
        versions.push(u.searchParams.get('version'));
        if (u.searchParams.has('version'))
          return new Response(
            JSON.stringify({ type: 'https://api.alethical.com/problems/records-changed' }),
            { status: 409 },
          );
        return ok({ state: 'no_matches', scope, findings: [], total: 0 });
      }
      return ok({});
    }),
  );
  await act(async () => {
    navigate(home + '&savedInvestigation=old');
    root.render(
      <InvestigationEntry>{(req) => <Investigation request={req} />}</InvestigationEntry>,
    );
  });
  await wait();
  expect(host.textContent).toContain('record-a');
  expect(versions).toEqual(['held-version']);
  const next = Array.from(host.querySelectorAll('button')).find(
    (b) => b.textContent === 'Open current results',
  );
  expect(next).toBeTruthy();
  await act(async () => next!.click());
  await wait();
  expect(versions).toEqual(['held-version', null]);
});
