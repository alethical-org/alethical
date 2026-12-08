import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import type { AuthChangeEvent, Session } from '@supabase/auth-js';
import {
  rejectProviderSession,
  resetProviderSessionRejectionsForTests,
} from '@alethical/shared/auth/providerSessionAcceptance';
import type { ResearchAuthClient } from '../auth/supabase';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { App } from '../App';
import { SessionProvider, useResearchSession, type ResearchSession } from '../auth/session';
import { STORAGE_KEY } from '../auth/supabase';
import { clearRetiredResearchSession } from '../auth/retiredResearchSession';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
let root: Root;
let container: HTMLDivElement;
let fetcher: ReturnType<typeof vi.fn>;
let authListener: (event: AuthChangeEvent, session: Session | null) => void;
let currentSession: ResearchSession;
function SessionProbe() {
  currentSession = useResearchSession();
  return null;
}
const ordinary = {
  access_token: 'ordinary-token',
  user: { id: 'ordinary-user', email: 'ordinary@example.test' },
} as Session;
const auth = {
  getSession: vi.fn(async (): Promise<{ data: { session: Session | null } }> => ({
    data: { session: null },
  })),
  onAuthStateChange: vi.fn((_listener: typeof authListener) => ({
    data: { subscription: { unsubscribe() {} } },
  })),
  signOut: vi.fn(async () => ({ error: null })),
};
function json(data: unknown, status = 200) {
  return new Response(JSON.stringify({ data }), { status });
}
beforeEach(() => {
  const values = new Map<string, string>();
  const storage = {
    get length() {
      return values.size;
    },
    key: (index: number) => [...values.keys()][index] ?? null,
    clear: () => values.clear(),
    getItem: (key: string) => values.get(key) ?? null,
    setItem: (key: string, value: string) => values.set(key, value),
    removeItem: (key: string) => values.delete(key),
  };
  Object.defineProperty(window, 'localStorage', {
    value: storage,
    configurable: true,
  });
  Object.defineProperty(window, 'sessionStorage', {
    value: storage,
    configurable: true,
  });
  auth.getSession.mockReset().mockResolvedValue({ data: { session: null } });
  auth.signOut.mockReset().mockResolvedValue({ error: null });
  auth.onAuthStateChange.mockImplementation((listener) => {
    authListener = listener;
    return { data: { subscription: { unsubscribe() {} } } };
  });
  container = document.createElement('div');
  document.body.append(container);
  root = createRoot(container);
  fetcher = vi.fn(async (url: string) => {
    if (url.endsWith('/access')) return json({ allowed: true, can_edit: false });
    if (url.endsWith('/sign-out')) return json({ signed_out: true });
    return json({
      rows: [],
      counts: {},
      stations: [],
      sources: [],
      total: 0,
      tab: 'files',
      q: '',
    });
  });
  vi.stubGlobal('fetch', fetcher);
});
afterEach(() => {
  act(() => root.unmount());
  container.remove();
  vi.unstubAllGlobals();
  vi.clearAllMocks();
  resetProviderSessionRejectionsForTests();
  vi.useRealTimers();
});
async function render(path: string) {
  window.history.replaceState(null, '', path);
  await act(async () =>
    root.render(
      <SessionProvider
        supabase={{ auth } as unknown as ResearchAuthClient}
        apiBaseUrl="https://api.example.test"
        screens
        googleSignIn
        emailSignIn
      >
        <SessionProbe />
        <App />
      </SessionProvider>,
    ),
  );
}
it('discards the retired shared session and any older account behind it', () => {
  localStorage.setItem('alethical-finance-research-session', 'old session');
  localStorage.setItem(STORAGE_KEY, 'old account');
  localStorage.setItem('alethical-finance-draft:old', 'old draft');
  clearRetiredResearchSession();
  expect(localStorage.getItem('alethical-finance-research-session')).toBeNull();
  expect(localStorage.getItem(STORAGE_KEY)).toBeNull();
  expect(localStorage.getItem('alethical-finance-draft:old')).toBeNull();
  localStorage.setItem(STORAGE_KEY, 'personal account');
  clearRetiredResearchSession();
  expect(localStorage.getItem(STORAGE_KEY)).toBe('personal account');
});

it.each([
  '/media-buys/files/source-id',
  '/media-buys/files/national-source-id',
  '/money/identities',
  '/media-buys/check',
])('keeps a regular reader out of %s', async (path) => {
  auth.getSession.mockResolvedValue({ data: { session: ordinary } });
  await render(path);
  await vi.waitFor(() => expect(container.textContent).toContain('Couldn’t find that page'));
  expect(currentSession.canEdit).toBe(false);
  expect(currentSession.canUseWorkspace).toBe(true);
  expect(
    fetcher.mock.calls.some(([url]) => /finance\/(?:media-buys|identities)/.test(String(url))),
  ).toBe(false);
});

it('keeps the workspace open when a reader loses shared-record editing rights', async () => {
  auth.getSession.mockResolvedValue({ data: { session: ordinary } });
  let canEdit = true;
  fetcher.mockImplementation(async (url: string) =>
    url.endsWith('/access') ? json({ allowed: true, can_edit: canEdit }) : json({}),
  );
  await render('/no-such-page');
  expect(currentSession.canEdit).toBe(true);
  canEdit = false;
  await act(async () =>
    authListener('TOKEN_REFRESHED', { ...ordinary, access_token: 'new-token' }),
  );
  expect(currentSession.canEdit).toBe(false);
  expect(currentSession.canUseWorkspace).toBe(true);
});

it('stops showing a cancelled account and ignores a late event for that session', async () => {
  auth.getSession.mockResolvedValue({ data: { session: ordinary } });
  await render('/no-such-page');
  await act(async () => rejectProviderSession(ordinary));
  expect(currentSession.status).toBe('signed-out');
  const newAccount = {
    ...ordinary,
    access_token: 'second-token',
    user: { ...ordinary.user, id: 'second-user' },
  };
  await act(async () => authListener('SIGNED_IN', newAccount));
  await act(async () => authListener('SIGNED_IN', ordinary));
  expect(currentSession.userId).toBe('second-user');
  expect(currentSession.status).toBe('granted');
});

it('waits for access and asks for the active investigation once', async () => {
  auth.getSession.mockResolvedValue({ data: { session: ordinary } });
  let allow!: (response: Response) => void;
  const access = new Promise<Response>((resolve) => {
    allow = resolve;
  });
  fetcher.mockImplementation(async (url: string) =>
    url.endsWith('/access') ? access : json({ state: 'unavailable', findings: [] }),
  );
  const requests = () => fetcher.mock.calls.map(([url]) => String(url));
  await render('/investigate?q=example&year=2024');
  expect(requests().filter((url) => url.includes('/investigations?'))).toHaveLength(0);
  await act(async () => allow(json({ allowed: true, can_edit: true })));
  await vi.waitFor(() =>
    expect(
      requests().filter((url) => url.includes('/investigations?q=example&year=2024')),
    ).toHaveLength(1),
  );
  expect(requests().filter((url) => url.includes('/people?'))).toHaveLength(0);
});
