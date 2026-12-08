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
it.each([null, 'draft-1'])(
  'reopens converted searches on current records, with or without a related draft',
  async (report_id) => {
    const versions: (string | null)[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: string) => {
        const url = new URL(input);
        if (url.pathname.endsWith('/workspace/investigations/first')) {
          return ok({ ...saved('first', 0), saved_search_id: 'search-1', report_id });
        }
        if (url.pathname.endsWith('/finance/investigations')) {
          versions.push(url.searchParams.get('version'));
          return ok({
            state: 'reported',
            scope,
            findings: records,
            source_version: 'current',
            total: 2,
          });
        }
        if (url.pathname.endsWith('/saved-searches/status')) return ok({ saved: true });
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
    expect(window.location.search).not.toContain('savedInvestigation');
    expect(versions).toEqual([null]);
    expect(host.textContent).toContain('Search saved');
  },
);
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
