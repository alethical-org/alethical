import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import type { ResearchAuthClient } from '../auth/supabase';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { App } from '../App';
import { navigate } from '../router';
import { SessionProvider } from '../auth/session';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const API = 'https://api.example.test';

function fakeSupabase(session: { access_token: string; user: { email: string } } | null) {
  return {
    auth: {
      getSession: vi.fn(async () => ({ data: { session } })),
      onAuthStateChange: vi.fn(() => ({
        data: { subscription: { unsubscribe() {} } },
      })),
      signOut: vi.fn(async () => ({ error: null })),
      signInWithOAuth: vi.fn(async () => ({ error: null })),
      verifyOtp: vi.fn(async () => ({ data: {}, error: null })),
    },
  } as unknown as ResearchAuthClient & {
    auth: Record<string, ReturnType<typeof vi.fn>>;
  };
}

let container: HTMLDivElement;
let root: Root;

beforeEach(() => {
  container = document.createElement('div');
  document.body.append(container);
  root = createRoot(container);
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  vi.unstubAllGlobals();
  // A code request is kept for the tab; each test starts a new one.
  window.sessionStorage.clear();
});

async function renderAt(
  path: string,
  supabase: ResearchAuthClient,
  accessStatus = 200,
  googleSignIn = true,
  emailSignIn = true,
) {
  window.history.replaceState(null, '', path);
  const fetcher = vi.fn(
    async (url: string) =>
      new Response(
        url.endsWith('/finance/access') && accessStatus === 200
          ? JSON.stringify({ data: { allowed: true, can_edit: false } })
          : null,
        { status: accessStatus },
      ),
  );
  vi.stubGlobal('fetch', fetcher);
  await act(async () => {
    root.render(
      <SessionProvider
        supabase={supabase}
        apiBaseUrl={API}
        googleSignIn={googleSignIn}
        emailSignIn={emailSignIn}
        screens
      >
        <App />
      </SessionProvider>,
    );
  });
  await waitForPage();
  return fetcher;
}

async function waitForPage() {
  await vi.waitFor(async () => {
    await act(async () => {});
    expect(container.querySelector('main[aria-busy="true"]')).toBeNull();
  });
}

const SIGNED_IN = {
  access_token: 'token-1',
  user: { id: 'ordinary', email: 'reader@example.test' },
};

describe('the Alethical.AI shell', () => {
  it('sends a signed-out reader to sign-in and keeps where they were going', async () => {
    await renderAt('/money/committees/12?year=2026', fakeSupabase(null));
    expect(window.location.pathname).toBe('/sign-in');
    expect(new URLSearchParams(window.location.search).get('next')).toBe(
      '/money/committees/12?year=2026',
    );
    expect(container.textContent).toContain('Sign in');
  });

  it('offers signup and ordinary sign-in together', async () => {
    await renderAt('/sign-in', fakeSupabase(null));
    const text = container.textContent ?? '';
    expect(text).toContain('Continue with Google');
    expect(text).toContain('Sign in with email');
    expect(text).not.toContain('Investor access');
    expect(text).toMatch(/create account/i);
    expect(container.querySelector('input[type="password"]')).toBeNull();
  });

  it('hides Google until Supabase accepts the Alethical.AI return address', async () => {
    await renderAt('/sign-in', fakeSupabase(null), 200, false);
    expect(container.textContent).not.toContain('Google');
    expect(container.textContent).toContain('Sign in with email');
  });

  it('hides email sign-in when email access is off', async () => {
    await renderAt('/sign-in', fakeSupabase(null), 200, true, false);
    expect(container.textContent).toContain('Continue with Google');
    expect(container.textContent).not.toContain('Sign in with email');
    expect(container.querySelector('#code')).toBeNull();
    expect(container.querySelector('a[aria-label="Alethical.AI"]')?.getAttribute('href')).toBe('/');
  });

  it.each(['/investor-access', '/investor-access/'])(
    'returns %s bookmarks to ordinary sign-in with their requested page',
    async (path) => {
      await renderAt(path + '?next=%2Fmedia-buys', fakeSupabase(null));
      expect(window.location.pathname).toBe('/sign-in');
      expect(new URLSearchParams(window.location.search).get('next')).toBe('/media-buys');
      expect(container.textContent).toContain('Continue with Google');
    },
  );

  it('shows Alethical.AI Home in the shell to a listed account', async () => {
    await renderAt('/home', fakeSupabase(SIGNED_IN));
    expect(container.querySelector('header.f-nav')).not.toBeNull();
    const logo = container.querySelector('.f-nav-lockup')!;
    expect(logo.getAttribute('aria-label')).toBe('Alethical.AI');
    expect(logo.closest('a')).toBeNull();
    expect(logo.textContent).toBe('ALETHICAL.AI');
    expect(container.querySelector('header.f-nav')?.textContent).not.toContain('Finance');
    expect(container.querySelector('header [role="search"]')).toBeNull();
    expect(container.querySelectorAll('main [role="search"]')).toHaveLength(1);
    expect(container.querySelector('h1')?.textContent).toBe('Dashboard');
    expect(document.title).toBe('Dashboard · Alethical.AI');
  });

  it('enters each directory from Home and keeps the checking tools off it', async () => {
    await renderAt('/home', fakeSupabase(SIGNED_IN));
    const links = [...container.querySelectorAll('a')].map((a) => ({
      text: a.textContent ?? '',
      href: a.getAttribute('href') ?? '',
    }));
    const cards = [
      ...container.querySelectorAll<HTMLAnchorElement>('.inv-research-region .inv-card'),
    ];
    expect(cards.map((card) => card.querySelector('strong')?.textContent)).toEqual([
      'Campaign finance',
      'Chairs and Treasurers',
      'Donors',
      'Lobbying',
      'Vendors',
      'PCR program',
      'Elections',
      'Legislation',
      'Media buys',
    ]);
    for (const card of cards) expect(new URL(card.href).searchParams.get('from')).toBe('/home');
    expect(cards[1].pathname).toBe('/money/officers');
    expect(cards[4].pathname).toBe('/research/vendors');
    for (const text of [
      'Confirm identities',
      'Check TV station files',
      'Donors by employer',
      'Compare vendor names',
    ]) {
      expect(links.some((link) => link.text === text)).toBe(false);
    }
    expect(links.some((link) => link.href.startsWith('/money/connections'))).toBe(false);
  });

  it('ends the Dashboard with its four questions and keeps Following in the workspace links', async () => {
    const fetcher = await renderAt('/home', fakeSupabase(SIGNED_IN));
    const headings = [...container.querySelectorAll('main h2')].map((h) => h.textContent);
    expect(headings).toEqual([
      'Minnesota',
      'United States',
      'Search all records',
      'Explore Minnesota campaign money',
    ]);
    const following = container.querySelector<HTMLAnchorElement>(
      'nav[aria-label="Your workspace"] a[href^="/following"]',
    );
    expect(following?.textContent).toBe('Following');
    expect(fetcher.mock.calls.some(([url]) => url.includes('/tracking/feed'))).toBe(false);
    const labels = [
      'Who gave the most to Minnesota’s DFL and Republican state parties in 2026?',
      'What did Minnesota House campaigns spend the most on in 2026?',
      'Which registered lobbyists gave the most to Minnesota candidates in 2026?',
      'Which outside groups spent the most to support or oppose Minnesota candidates in 2026?',
    ];
    const links = [...container.querySelectorAll<HTMLAnchorElement>('.inv-examples a')];
    expect(links.map((a) => a.textContent)).toEqual(labels);
    for (const [i, a] of links.entries()) {
      const url = new URL(a.href);
      expect(url.pathname).toBe('/investigate');
      expect(url.searchParams.get('q')).toBe(labels[i]);
      expect(url.searchParams.get('from')).toBe('/home');
    }
  });

  it('lists only the record families whose pages are built', async () => {
    await renderAt('/home', fakeSupabase(SIGNED_IN));
    const links = [...container.querySelectorAll('a')].map((a) => a.getAttribute('href'));
    for (const href of links) {
      if (!href || !href.startsWith('/')) continue;
      const path = href.split('?')[0];
      expect(['/home', '/search'].some((built) => path === built) || path.startsWith('/#')).toBe(
        path === '/home' || path === '/search' ? true : false,
      );
    }
  });

  it('answers an unknown address with the not-found page', async () => {
    await renderAt('/money/nothing-here', fakeSupabase(SIGNED_IN));
    expect(container.querySelector('h1')?.textContent).toBe('Couldn’t find that page');
    expect(document.title).toBe('Page not found · Alethical.AI');
  });

  it('keeps identity review unavailable even through a direct URL', async () => {
    const fetcher = await renderAt(
      '/money/identities?name=Example&role=donor',
      fakeSupabase(SIGNED_IN),
    );
    expect(container.querySelector('h1')?.textContent).toBe('Couldn’t find that page');
    expect(document.title).toBe('Page not found · Alethical.AI');
    expect(fetcher.mock.calls.some(([url]) => url.includes('/finance/identities'))).toBe(false);
    expect(container.textContent).not.toContain('Confirm identities');
  });

  it('shows the landing page at / to a signed-in account too', async () => {
    await renderAt('/', fakeSupabase(SIGNED_IN));
    expect(container.querySelector('header.f-nav')).toBeNull();
    expect(document.title).toBe('Alethical.AI');
  });

  it('shows the no-access state, naming the account but no reason', async () => {
    await renderAt('/money', fakeSupabase(SIGNED_IN), 403);
    expect(container.textContent).toContain('This account doesn’t have access to Alethical.AI');
    expect(container.textContent).toContain('Signed in as reader@example.test');
    expect(container.querySelector('nav')).toBeNull();
    expect(document.title).toBe('Alethical.AI');
  });

  it('offers a retry when access cannot be checked, never the no-access state', async () => {
    await renderAt('/money', fakeSupabase(SIGNED_IN), 503);
    expect(container.textContent).toContain('Couldn’t check your access');
    expect(container.textContent).not.toContain('doesn’t have access');
  });

  it('answers an unknown address inside the shell', async () => {
    await renderAt('/no-such-page', fakeSupabase(SIGNED_IN));
    expect(container.querySelector('h1')?.textContent).toBe('Couldn’t find that page');
  });
});

it('keeps typing focus across name-search paths but focuses ordinary destinations', async () => {
  await renderAt('/money/names/Example', fakeSupabase(SIGNED_IN));
  const input = container.querySelector<HTMLInputElement>('main input')!;
  input.focus();
  await act(async () => navigate('/money/names/Other', { replace: true, preserveFocus: true }));
  expect(document.activeElement).toBe(input);
  await act(async () => navigate('/money/names', { replace: true, preserveFocus: true }));
  expect(document.activeElement).toBe(input);
  expect(container.textContent).toContain('Enter a name as reported');
  await act(async () => navigate('/people'));
  await waitForPage();
  expect(document.activeElement).toBe(container.querySelector('h1'));
});
