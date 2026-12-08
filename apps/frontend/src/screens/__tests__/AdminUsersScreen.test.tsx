// @vitest-environment jsdom
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const state = vi.hoisted(() => ({
  auth: {
    isLoading: false,
    isSignedIn: true,
    user: { id: 'test-admin' } as { id: string; isAdmin?: boolean } | null,
    accessToken: 'test-token-a' as string | null,
  },
  access: vi.fn(),
  search: vi.fn(),
  signIn: vi.fn(),
}));

vi.mock('../../providers/AuthProvider', () => ({ useAuth: () => state.auth }));
vi.mock('../../providers/signInModalContext', () => ({
  useSignInModal: () => ({ openSignIn: state.signIn }),
}));
vi.mock('../../hooks/useResponsive', () => ({ useResponsive: () => ({ isMobile: false }) }));
vi.mock('../../navigation/documentTitle', () => ({ useDocumentTitle: vi.fn() }));
vi.mock('../../navigation/topNavRoutes', () => ({ navigateTopNavItem: vi.fn() }));
vi.mock('../../components/GoBackLink', () => ({ GoBackLink: () => null }));
vi.mock('../../components/search/searchPieces', () => ({
  SearchPageShell: ({ hero, children }: { hero: React.ReactNode; children: React.ReactNode }) => (
    <main>
      {hero}
      {children}
    </main>
  ),
}));
vi.mock('../../data/api', () => ({
  getAdminAccessFromApi: (...args: unknown[]) => state.access(...args),
  ApiError: class extends Error {
    constructor(public status: number) {
      super('Request failed');
    }
  },
}));

vi.mock('../../data/adminUsers', () => ({
  searchAdminUsersFromApi: (...args: unknown[]) => state.search(...args),
}));

import { AdminUsersScreen } from '../redesign/AdminUsersScreen';
import { ApiError } from '../../data/api';

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => {
    resolve = done;
  });
  return { promise, resolve };
}

const fixture = {
  data: [
    {
      id: 'test-user',
      email: 'fixture@example.com',
      created_at: '2026-09-07T00:00:00Z',
      confirmed_at: '2026-09-07T00:01:00Z',
      signup_method: 'google',
      signup_platform: 'alethical.ai',
    },
  ],
  excluded_accounts: [{ id: 'excluded-team', email: 'excluded-team@example.test', group: 'test' }],
  summary: {
    confirmed_accounts: 1,
    pending_accounts: 0,
    verified_signups_90d: 0,
    verified_signups_7d: 1,
    verified_signups_30d: 1,
  },
  page: { offset: 0, limit: 25, total: 1, has_more: false },
  as_of: '2026-09-07T12:00:00Z',
};
let host: HTMLDivElement;
let root: Root;
const render = async () => {
  await act(async () => {
    root.render(
      <AdminUsersScreen
        navigation={{ navigate: vi.fn(), canGoBack: () => false } as any}
        route={{ name: 'AdminUsers', key: 'admin' }}
      />,
    );
  });
};

beforeEach(() => {
  (globalThis as any).IS_REACT_ACT_ENVIRONMENT = true;
  state.auth = {
    isLoading: false,
    isSignedIn: true,
    user: { id: 'test-admin' },
    accessToken: 'test-token-a',
  };
  state.access.mockReset().mockResolvedValue(true);
  state.search.mockReset().mockResolvedValue(fixture);
  state.signIn.mockReset();
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});
afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
});

describe('private Users access and cleanup', () => {
  it('loads immediately from the signed-in capability without another permission request', async () => {
    state.auth.user = { id: 'test-admin', isAdmin: true };
    await render();
    expect(state.access).not.toHaveBeenCalled();
    expect(state.search).toHaveBeenCalledTimes(1);
    expect(host.textContent).toContain('fixture@example.com');
    state.auth.user = { id: 'reader', isAdmin: false };
    state.auth.accessToken = 'test-reader-token';
    await render();
    expect(host.textContent).toContain('Restricted access');
    expect(host.textContent).not.toContain('fixture@example.com');
    expect(state.access).not.toHaveBeenCalled();
    expect(state.search).toHaveBeenCalledTimes(1);
  });
  it('never requests private rows for a signed-out or ordinary account', async () => {
    state.auth = { isLoading: false, isSignedIn: false, user: null, accessToken: null };
    await render();
    expect(host.textContent).toContain('Sign in with an administrator account');
    expect(state.access).not.toHaveBeenCalled();
    expect(state.search).not.toHaveBeenCalled();
    state.auth = {
      isLoading: false,
      isSignedIn: true,
      user: { id: 'reader' },
      accessToken: 'test-reader-token',
    };
    state.access.mockResolvedValue(false);
    await render();
    expect(host.textContent).toContain('Restricted access');
    expect(state.search).not.toHaveBeenCalled();
  });
  it('clears visible private rows on account change and ignores late permission replies', async () => {
    await render();
    expect(host.textContent).toContain('fixture@example.com');
    expect(host.textContent).toContain('excluded-team@example.test');
    const pending = deferred<boolean>();
    state.access.mockReturnValueOnce(pending.promise);
    state.auth = { ...state.auth, user: { id: 'reader' }, accessToken: 'test-reader-token' };
    await render();
    expect(host.textContent).not.toContain('fixture@example.com');
    expect(host.textContent).not.toContain('excluded-team@example.test');
    expect(host.textContent).toContain('Checking access');
    state.auth = { isLoading: false, isSignedIn: false, user: null, accessToken: null };
    await render();
    await act(async () => pending.resolve(true));
    expect(host.textContent).not.toContain('fixture@example.com');
    expect(host.textContent).not.toContain('excluded-team@example.test');
    expect(state.search).toHaveBeenCalledTimes(1);
    expect(state.access.mock.calls[1][1].aborted).toBe(true);
  });
  it('aborts a pending private search on sign-out and cannot print its late reply', async () => {
    const pending = deferred<typeof fixture>();
    state.search.mockReturnValueOnce(pending.promise);
    await render();
    expect(host.textContent).toContain('Loading accounts');
    const signal = state.search.mock.calls[0][2] as AbortSignal;
    state.auth = { isLoading: false, isSignedIn: false, user: null, accessToken: null };
    await render();
    expect(signal.aborted).toBe(true);
    await act(async () => pending.resolve(fixture));
    expect(host.textContent).not.toContain('fixture@example.com');
    expect(host.textContent).not.toContain('excluded-team@example.test');
  });
  it('shows original signup, one verification flag, and periods sorted from 7 to 90 days', async () => {
    await render();
    const table = host.querySelector('[role="table"][aria-label="Signups"]')!;
    expect([...table.querySelectorAll('[role="columnheader"]')].map((x) => x.textContent)).toEqual([
      'Email address',
      'Verified?',
      'Method',
      'Signup date and time (CT)',
      'Platform',
    ]);
    expect([...table.querySelectorAll('[role="cell"]')].map((x) => x.textContent)).toEqual([
      'Yes',
      'Google',
      'Sep 6, 2026, 7:00 PM',
      'alethical.ai',
    ]);
    const periods = host.querySelector('[aria-label="Recent verified signups"]')!;
    expect([...periods.querySelectorAll('[role="rowheader"]')].map((x) => x.textContent)).toEqual([
      'Last 7 days',
      'Last 30 days',
      'Last 90 days',
    ]);
    expect(host.textContent).toContain('1 account · 0 unverified');
    expect(host.textContent).toContain('Updated Sep 7, 2026, 7:00 AM CT');
    expect(host.textContent).not.toContain('Newest first');
    expect(host.textContent).not.toContain('Search email');
    expect(host.querySelector('input')?.getAttribute('aria-label')).toBe('Search email');
    expect(host.textContent).toContain('RefreshUpdated');
    expect(host.textContent).not.toContain('Confirmed accounts');
    expect(host.textContent).not.toContain('Created in last');
    expect(host.textContent).not.toContain('Status');
  });
  it('includes unverified accounts and labels unknown origin', async () => {
    state.search.mockResolvedValue({
      ...fixture,
      data: [
        { ...fixture.data[0], confirmed_at: null, signup_method: null, signup_platform: null },
      ],
      summary: { ...fixture.summary, confirmed_accounts: 0, pending_accounts: 1 },
    });
    await render();
    expect(host.textContent).toContain('1 account · 1 unverified');
    const cells = Array.from(
      host.querySelectorAll('[aria-label="Signups"] [role="cell"]'),
      (c) => c.textContent,
    );
    expect(cells).toEqual(['No', 'Not recorded', 'Sep 6, 2026, 7:00 PM', 'Not recorded']);
  });
  it('keeps team accounts and totals visible during live search, clear and refresh', async () => {
    vi.useFakeTimers();
    try {
      await render();
      const change = async (value: string) => {
        const input = host.querySelector('input')!;
        await act(async () => {
          Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(
            input,
            value,
          );
          input.dispatchEvent(new Event('input', { bubbles: true }));
        });
        await act(async () => vi.advanceTimersByTime(300));
      };
      const pending = deferred<typeof fixture>();
      state.search.mockReturnValueOnce(pending.promise);
      await change('nobody');
      expect(state.search.mock.lastCall?.[1].query).toBe('nobody');
      expect(host.textContent).toContain('fixture@example.com');
      const empty = { ...fixture, data: [], page: { ...fixture.page, total: 0 } };
      await act(async () => pending.resolve(empty));
      expect(host.textContent).toContain('No matching accounts');
      expect(host.textContent).toContain('1 account · 0 unverified');
      expect(host.textContent).toContain('excluded-team@example.test');
      expect(
        [...host.querySelectorAll('[aria-level="3"]')].map((node) => node.textContent),
      ).toEqual(['Admins', 'Other team members', 'Testing accounts']);
      const refresh = Array.from(host.querySelectorAll('[role="button"]')).find(
        (node) => node.textContent === 'Refresh',
      )!;
      state.search.mockResolvedValueOnce(empty);
      await act(async () => refresh.dispatchEvent(new MouseEvent('click', { bubbles: true })));
      expect(state.search.mock.lastCall?.[1].query).toBe('nobody');
      await change('');
      expect(state.search.mock.lastCall?.[1].query).toBe('');
      expect(host.textContent).toContain('fixture@example.com');
    } finally {
      vi.useRealTimers();
    }
  });
  it('removes all prior results when Refresh finds permission revoked', async () => {
    await render();
    state.search.mockRejectedValueOnce(new ApiError(403, 'Forbidden'));
    const refresh = Array.from(host.querySelectorAll('[role="button"]')).find(
      (node) => node.textContent === 'Refresh',
    )!;
    await act(async () => refresh.dispatchEvent(new MouseEvent('click', { bubbles: true })));
    expect(host.textContent).toContain('Restricted access');
    expect(host.textContent).not.toContain('fixture@example.com');
    expect(host.textContent).not.toContain('excluded-team@example.test');
    expect(host.textContent).not.toContain('Last 90 days');
  });

  it('shows failure and Retry, rather than an empty count, when the data service fails', async () => {
    state.search.mockRejectedValueOnce(new Error('unavailable'));
    await render();
    expect(host.textContent).toContain('Couldn’t load accounts');
    expect(host.textContent).toContain('Retry');
    expect(host.textContent).not.toContain('0 matching accounts');
    await act(async () => {
      Array.from(host.querySelectorAll('[role="button"]'))
        .find((node) => node.textContent === 'Retry')
        ?.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    });
    expect(host.textContent).toContain('fixture@example.com');
  });
});
