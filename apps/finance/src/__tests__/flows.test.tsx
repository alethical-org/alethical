import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import type { Session } from '@supabase/auth-js';
import type { FinanceAuthClient } from '../auth/supabase';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { App } from '../App';
import { readCodeRequest } from '../auth/codeRequest';
import { rememberReturnPath, takeReturnPath } from '../auth/returnPath';
import { SessionProvider } from '../auth/session';
import { STORAGE_KEY } from '../auth/supabase';
import { navigate } from '../router';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const API = 'https://api.example.test';

function session(token: string, userId = 'user-1', email = 'reader@example.test') {
  return {
    access_token: token,
    user: { id: userId, email },
  } as unknown as Session;
}

type AuthListener = (event: string, next: Session | null) => void;

function fakeSupabase(initial: Session | null) {
  let listener: AuthListener = () => {};
  const auth = {
    getSession: vi.fn(async () => ({ data: { session: initial } })),
    onAuthStateChange: vi.fn((callback: AuthListener) => {
      listener = callback;
      return { data: { subscription: { unsubscribe() {} } } };
    }),
    signOut: vi.fn(async () => ({ error: null as Error | null })),
    signInWithOAuth: vi.fn(async () => ({ error: null })),
    verifyOtp: vi.fn(async () => ({ data: {}, error: null as Error | null })),
  };
  return {
    client: { auth } as unknown as FinanceAuthClient,
    auth,
    emit: (event: string, next: Session | null) => listener(event, next),
  };
}

let container: HTMLDivElement;
let root: Root;

class MemoryStorage {
  private values = new Map<string, string>();
  getItem(key: string) {
    return this.values.get(key) ?? null;
  }
  setItem(key: string, value: string) {
    this.values.set(key, String(value));
  }
  removeItem(key: string) {
    this.values.delete(key);
  }
  clear() {
    this.values.clear();
  }
}

beforeEach(() => {
  container = document.createElement('div');
  document.body.append(container);
  root = createRoot(container);
  // Node's own experimental localStorage hides the test page's, so each test
  // gets a fresh one.
  const storage = new MemoryStorage();
  vi.stubGlobal('localStorage', storage);
  Object.defineProperty(window, 'localStorage', {
    value: storage,
    configurable: true,
  });
  Object.defineProperty(window, 'sessionStorage', {
    value: new MemoryStorage(),
    configurable: true,
  });
});

/** A reload: the page starts again in the same tab, with its sessionStorage. */
async function reload(path: string, client: FinanceAuthClient, fetcher: typeof fetch) {
  act(() => root.unmount());
  root = createRoot(container);
  await render(path, client, fetcher);
}

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  vi.unstubAllGlobals();
});

async function render(path: string, client: FinanceAuthClient, fetcher: typeof fetch) {
  window.history.replaceState(null, '', path);
  vi.stubGlobal('fetch', fetcher);
  await act(async () => {
    root.render(
      <SessionProvider supabase={client} apiBaseUrl={API} googleSignIn emailSignIn screens>
        <App />
      </SessionProvider>,
    );
  });
  await vi.waitFor(async () => {
    await act(async () => {});
    expect(container.querySelector('main[aria-busy="true"]')).toBeNull();
  });
}

function answering(...statuses: number[]) {
  let call = 0;
  return vi.fn(
    async () =>
      new Response(null, {
        status: statuses[Math.min(call++, statuses.length - 1)],
      }),
  );
}

/** The code request's answer: accepted, with the challenge the proof must carry. */
function accepted(challenge = 'challenge-1') {
  return new Response(JSON.stringify({ data: { status: 'accepted', challenge } }), {
    status: 202,
  });
}

const text = () => container.textContent ?? '';

/** How many times the access check was asked; pages make their own reads too. */
const accessChecks = (fetcher: ReturnType<typeof vi.fn>) =>
  fetcher.mock.calls.filter(([url]) => String(url).endsWith('/finance/access')).length;

describe('the access answer', () => {
  it('keeps the page when a returning tab hands over the same session again', async () => {
    const supabase = fakeSupabase(session('token-1'));
    const fetcher = answering(200);
    await render('/money', supabase.client, fetcher);
    const heading = container.querySelector('h1');
    await act(async () => supabase.emit('SIGNED_IN', session('token-1')));
    expect(container.querySelector('h1')).toBe(heading);
    expect(accessChecks(fetcher)).toBe(1);
  });

  it('re-checks a refreshed token quietly and keeps the page if that check fails', async () => {
    const supabase = fakeSupabase(session('token-1'));
    const fetcher = answering(200, 503);
    await render('/money', supabase.client, fetcher);
    await act(async () => supabase.emit('TOKEN_REFRESHED', session('token-2')));
    await act(async () => {});
    expect(accessChecks(fetcher)).toBe(2);
    expect(container.querySelector('h1')?.textContent).toBe('Campaign money');
    expect(text()).not.toContain('Checking access');
  });

  it('shows a revocation found on a refresh', async () => {
    const supabase = fakeSupabase(session('token-1'));
    await render('/money', supabase.client, answering(200, 403));
    await act(async () => supabase.emit('TOKEN_REFRESHED', session('token-2')));
    await act(async () => {});
    // Access held in this session and now refused (Access drawing, Revoked).
    expect(text()).toContain('This account doesn’t have access to Alethical.AI');
    expect(text()).toContain('Results kept from this account are no longer shown');
  });

  it('never lets an older answer replace the answer for the current account', async () => {
    const supabase = fakeSupabase(session('token-1', 'user-1'));
    let releaseFirst: (response: Response) => void = () => {};
    const fetcher = vi.fn((_url: string, init: RequestInit) => {
      const auth = (init.headers as Record<string, string>).Authorization;
      return auth === 'Bearer token-1'
        ? new Promise<Response>((resolve) => (releaseFirst = resolve))
        : Promise.resolve(new Response(null, { status: 403 }));
    });
    await render('/money', supabase.client, fetcher as unknown as typeof fetch);
    await act(async () => supabase.emit('SIGNED_IN', session('token-9', 'user-2')));
    await act(async () => releaseFirst(new Response(null, { status: 200 })));
    await act(async () => {});
    expect(text()).toContain('doesn’t have access');
    expect(container.querySelector('nav')).toBeNull();
  });

  it('sends a refused account on from the sign-in page to its own answer', async () => {
    await render('/sign-in?next=%2Fmoney', fakeSupabase(session('token-1')).client, answering(403));
    expect(window.location.pathname).toBe('/money');
    expect(text()).toContain('doesn’t have access');
  });

  it('keeps the unavailable screen while Try again re-asks, then shows the answer', async () => {
    let answer: (response: Response) => void = () => {};
    let call = 0;
    const fetcher = vi.fn(() =>
      ++call === 1
        ? Promise.resolve(new Response(null, { status: 503 }))
        : new Promise<Response>((resolve) => (answer = resolve)),
    );
    await render(
      '/money',
      fakeSupabase(session('token-1')).client,
      fetcher as unknown as typeof fetch,
    );
    const tryAgain = [...container.querySelectorAll('button')].find(
      (b) => b.textContent === 'Try again',
    )!;
    await act(async () => tryAgain.click());
    const busy = [...container.querySelectorAll('button')].find(
      (b) => b.textContent === 'Trying again…',
    )!;
    expect(busy.getAttribute('aria-disabled')).toBe('true');
    await act(async () => answer(new Response(null, { status: 200 })));
    await act(async () => {});
    expect(container.querySelector('nav')).not.toBeNull();
  });

  it('says so when Try again is still unavailable, keeping focus on the button', async () => {
    await render('/money', fakeSupabase(session('token-1')).client, answering(503, 503));
    const tryAgain = () =>
      [...container.querySelectorAll('button')].find((b) =>
        (b.textContent ?? '').startsWith('Try'),
      )!;
    tryAgain().focus();
    await act(async () => tryAgain().click());
    await act(async () => {});
    expect(text()).toContain('Still unavailable. Try again in a moment.');
    expect(document.activeElement).toBe(tryAgain());
  });

  it('moves focus to the unavailable heading on the sign-in page', async () => {
    await render('/sign-in', fakeSupabase(session('token-1')).client, answering(503));
    expect(container.querySelector('h1')?.textContent).toBe('Couldn’t check your access');
  });

  it('offers Try again on the sign-in page when a new sign-in cannot be checked', async () => {
    const supabase = fakeSupabase(session('token-1'));
    await render('/sign-in', supabase.client, answering(503));
    expect(text()).toContain('Couldn’t check your access');
    expect(text()).toContain('Try again');
  });
});

describe('sign-in steps', () => {
  const button = (label: string) =>
    [...container.querySelectorAll('button')].find((b) => b.textContent === label)!;
  const type = async (selector: string, value: string) => {
    const input = container.querySelector<HTMLInputElement>(selector)!;
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, value);
      input.dispatchEvent(new Event('input', { bubbles: true }));
    });
  };

  it('clears a field warning as soon as the reader starts correcting it', async () => {
    await render(
      '/sign-in',
      fakeSupabase(null).client,
      vi.fn(async () => accepted()),
    );
    await act(async () => button('Sign in with email').click());
    await act(async () => button('Continue').click());
    expect(container.querySelector('#email-error')).not.toBeNull();
    await type('#email', 'reader@example.test');
    expect(container.querySelector('#email-error')).toBeNull();
    await act(async () => button('Continue').click());
    await act(async () => button('Continue').click());
    expect(container.querySelector('#code-error')).not.toBeNull();
    await type('#code', '1');
    expect(container.querySelector('#code-error')).toBeNull();
  });

  it('stays on the chosen step when the reader goes back during a pending code request', async () => {
    let finish!: (response: Response) => void;
    await render(
      '/sign-in',
      fakeSupabase(null).client,
      vi.fn(
        () =>
          new Promise<Response>((resolve) => {
            finish = resolve;
          }),
      ),
    );
    await act(async () => button('Sign in with email').click());
    await type('#email', 'reader@example.test');
    await act(async () => button('Continue').click());
    await act(async () => button('Back to sign-in options').click());
    await act(async () => finish(accepted()));
    expect(container.querySelector('h1')?.textContent).toBe('Sign in');
    expect(document.activeElement?.id).toBe('sign-in-heading');
  });

  it('moves focus to each step’s field and keeps the page asked for', async () => {
    await render(
      '/sign-in?next=%2Flobbying',
      fakeSupabase(null).client,
      vi.fn(async () => accepted()),
    );
    await act(async () => button('Sign in with email').click());
    expect(document.activeElement?.id).toBe('email');
    await type('#email', 'reader@example.test');
    await act(async () => button('Continue').click());
    expect(document.activeElement?.id).toBe('code');
    // A code finishes on this page, which still holds where to go next; nothing is saved.
    expect(new URLSearchParams(window.location.search).get('next')).toBe('/lobbying');
    expect(takeReturnPath(true)).toBe('/home');
  });

  it('stays busy after a correct code until access is known', async () => {
    const supabase = fakeSupabase(null);
    let answer: (response: Response) => void = () => {};
    const fetcher = vi.fn((url: string) =>
      url.endsWith('/sign-in/code')
        ? Promise.resolve(accepted())
        : url.endsWith('/sign-in/verify')
          ? Promise.resolve(
              new Response(
                JSON.stringify({
                  data: { token_hash: 'one-time-token', type: 'email' },
                }),
                { status: 200 },
              ),
            )
          : new Promise<Response>((resolve) => (answer = resolve)),
    );
    supabase.auth.verifyOtp.mockImplementationOnce(async () => {
      supabase.emit('SIGNED_IN', session('token-7'));
      return { data: {}, error: null };
    });
    await render('/sign-in', supabase.client, fetcher as unknown as typeof fetch);
    await act(async () => button('Sign in with email').click());
    await type('#email', 'reader@example.test');
    await act(async () => button('Continue').click());
    await type('#code', '12345678');
    await act(async () => button('Continue').click());
    expect(button('Continuing…').getAttribute('aria-disabled')).toBe('true');
    expect(container.querySelector('h1')?.textContent).toBe('Enter the newest code');
    await act(async () => answer(new Response(null, { status: 200 })));
    await act(async () => {});
    expect(window.location.pathname).toBe('/home');
    expect(readCodeRequest()).toBeNull();
  });

  it('says sign-in could not finish when the new session is refused as signed out', async () => {
    const supabase = fakeSupabase(null);
    supabase.auth.verifyOtp.mockImplementationOnce(async () => {
      supabase.emit('SIGNED_IN', session('token-8'));
      return { data: {}, error: null };
    });
    let calls = 0;
    const fetcher = vi.fn(async (url: string) => {
      if (url.endsWith('/sign-in/code')) return accepted();
      if (url.endsWith('/sign-in/verify'))
        return new Response(
          JSON.stringify({
            data: { token_hash: 'one-time-token', type: 'email' },
          }),
          { status: 200 },
        );
      calls += 1;
      supabase.emit('SIGNED_OUT', null);
      return new Response(null, { status: 401 });
    });
    await render('/sign-in', supabase.client, fetcher as unknown as typeof fetch);
    await act(async () => button('Sign in with email').click());
    await type('#email', 'reader@example.test');
    await act(async () => button('Continue').click());
    await type('#code', '12345678');
    await act(async () => button('Continue').click());
    await act(async () => {});
    expect(calls).toBeGreaterThan(0);
    expect(text()).toContain('Couldn’t finish signing in.');
  });

  it.each([
    [400, 'That code didn’t work.'],
    [503, 'Couldn’t check the code. Try again.'],
  ])('a code the server answers with %i never reaches Supabase', async (status, message) => {
    const supabase = fakeSupabase(null);
    const fetcher = vi.fn(async (url: string) =>
      url.endsWith('/sign-in/code')
        ? accepted()
        : new Response(null, {
            status: url.endsWith('/sign-in/verify') ? status : 401,
          }),
    );
    await render('/sign-in', supabase.client, fetcher as unknown as typeof fetch);
    await act(async () => button('Sign in with email').click());
    await type('#email', 'reader@example.test');
    await act(async () => button('Continue').click());
    await type('#code', '12345678');
    await act(async () => button('Continue').click());
    expect(supabase.auth.verifyOtp).not.toHaveBeenCalled();
    expect(text()).toContain(message);
  });

  it('proves the code with the challenge from the newest code request', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date'] });
    try {
      let requests = 0;
      const fetcher = vi.fn(async (url: string, _init?: RequestInit) => {
        if (url.endsWith('/sign-in/code')) return accepted(`challenge-${++requests}`);
        return new Response(null, { status: url.endsWith('/sign-in/verify') ? 400 : 401 });
      });
      await render('/sign-in', fakeSupabase(null).client, fetcher as unknown as typeof fetch);
      await act(async () => button('Sign in with email').click());
      await type('#email', 'reader@example.test');
      await act(async () => button('Continue').click());
      for (let second = 0; second <= 60; second++) {
        await act(async () => vi.advanceTimersByTime(1000));
      }
      await act(async () => button('Send a new code').click());
      expect(text()).toContain('New code requested');
      await type('#code', '12345678');
      await act(async () => button('Continue').click());
      const [, proof] = fetcher.mock.calls.find(([url]) => url.endsWith('/sign-in/verify'))!;
      expect(JSON.parse(String(proof?.body)).challenge).toBe('challenge-2');
    } finally {
      vi.useRealTimers();
    }
  });

  /** Answers each code request with the next challenge and refuses every proof. */
  function codeServer() {
    let requests = 0;
    const fetcher = vi.fn(async (url: string, _init?: RequestInit) => {
      if (url.endsWith('/sign-in/code')) return accepted(`challenge-${++requests}`);
      return new Response(null, { status: url.endsWith('/sign-in/verify') ? 400 : 401 });
    });
    const provedWith = () => {
      const [, proof] = fetcher.mock.calls.find(([url]) => url.endsWith('/sign-in/verify'))!;
      return JSON.parse(String(proof?.body)) as { email: string; challenge: string };
    };
    return { fetcher: fetcher as unknown as typeof fetch, provedWith };
  }

  async function askForACode(address = 'reader@example.test') {
    await act(async () => button('Sign in with email').click());
    await type('#email', address);
    await act(async () => button('Continue').click());
  }

  async function proveACode() {
    await type('#code', '12345678');
    await act(async () => button('Continue').click());
  }

  it('sends 1 code request when Continue is pressed twice', async () => {
    const server = codeServer();
    const supabase = fakeSupabase(null);
    await render('/sign-in', supabase.client, server.fetcher);
    await act(async () => button('Sign in with email').click());
    expect(container.querySelector('h1')?.textContent).toBe('Sign in with email');
    await type('#email', 'reader@example.test');
    const continueButton = button('Continue');
    await act(async () => {
      continueButton.click();
      continueButton.click();
    });
    const requests = (server.fetcher as unknown as ReturnType<typeof vi.fn>).mock.calls.filter(
      ([url]) => String(url).endsWith('/sign-in/code'),
    );
    expect(requests).toHaveLength(1);
    expect(container.querySelector('h1')?.textContent).toBe('Enter the newest code');
  });

  it('returns to the code step after a reload and proves with the kept challenge', async () => {
    const server = codeServer();
    const supabase = fakeSupabase(null);
    await render('/sign-in', supabase.client, server.fetcher);
    await askForACode();
    await reload('/sign-in', supabase.client, server.fetcher);
    expect(text()).toContain('If reader@example.test has access, a code is on its way.');
    // The wait replaces the link until it ends.
    expect(text()).toMatch(/You can ask for a new code in \d+ seconds/);
    expect(
      [...container.querySelectorAll('button')].some((b) => b.textContent === 'Send a new code'),
    ).toBe(false);
    expect(button('Back to sign-in options')).toBeDefined();
    await proveACode();
    expect(server.provedWith()).toMatchObject({
      email: 'reader@example.test',
      challenge: 'challenge-1',
    });
  });

  it('proves with a second request’s challenge when it was made inside the minute', async () => {
    const server = codeServer();
    const supabase = fakeSupabase(null);
    // This tab cannot keep anything, so the reload starts over and asks again.
    Object.defineProperty(window, 'sessionStorage', {
      get() {
        throw new DOMException('blocked', 'SecurityError');
      },
      configurable: true,
    });
    await render('/sign-in', supabase.client, server.fetcher);
    await askForACode();
    await reload('/sign-in', supabase.client, server.fetcher);
    expect(text()).toContain('Sign in with email');
    await askForACode();
    await proveACode();
    expect(server.provedWith().challenge).toBe('challenge-2');
  });

  it('proves with the newest challenge after Use another email and the same address', async () => {
    const server = codeServer();
    const supabase = fakeSupabase(null);
    await render('/sign-in', supabase.client, server.fetcher);
    await askForACode();
    await act(async () => button('Use another email').click());
    expect(container.querySelector<HTMLInputElement>('#email')!.value).toBe('reader@example.test');
    await act(async () => button('Continue').click());
    await reload('/sign-in', supabase.client, server.fetcher);
    await proveACode();
    expect(server.provedWith().challenge).toBe('challenge-2');
  });

  it('re-enables Google when Back restores the page from the browser cache', async () => {
    await render('/sign-in', fakeSupabase(null).client, answering(401));
    const google = button('Continue with Google');
    await act(async () => google.click());
    const restored = new Event('pageshow') as PageTransitionEvent;
    Object.defineProperty(restored, 'persisted', { value: true });
    await act(async () => window.dispatchEvent(restored));
    expect(button('Continue with Google').disabled).toBe(false);
  });

  it('checks a returning account from scratch after it signed out', async () => {
    const supabase = fakeSupabase(session('token-1'));
    let answer: (response: Response) => void = () => {};
    let call = 0;
    const fetcher = vi.fn(() =>
      ++call === 1
        ? Promise.resolve(new Response(null, { status: 200 }))
        : new Promise<Response>((resolve) => (answer = resolve)),
    );
    await render('/money', supabase.client, fetcher as unknown as typeof fetch);
    expect(container.querySelector('nav')).not.toBeNull();
    await act(async () => supabase.emit('SIGNED_OUT', null));
    await act(async () => supabase.emit('SIGNED_IN', session('token-2')));
    expect(container.querySelector('nav')).toBeNull();
    await act(async () => answer(new Response(null, { status: 503 })));
    expect(text()).toContain('Couldn’t check your access');
  });

  it('moves focus to the new screen’s heading', async () => {
    await render('/money', fakeSupabase(session('token-1')).client, answering(200));
    await act(async () => navigate('/no-such-page'));
    expect(document.activeElement?.textContent).toBe('Couldn’t find that page');
    expect(document.activeElement?.tagName).toBe('H1');
  });
});

describe('Google and sign-out', () => {
  it('sends Google back to this site’s own return page and remembers the page asked for', async () => {
    const supabase = fakeSupabase(null);
    await render('/sign-in?next=%2Fmoney%2Fcommittees%2F7', supabase.client, answering(401));
    const google = [...container.querySelectorAll('button')].find(
      (button) => button.textContent === 'Continue with Google',
    )!;
    await act(async () => google.click());
    expect(supabase.auth.signInWithOAuth).toHaveBeenCalledWith({
      provider: 'google',
      options: {
        redirectTo: `${window.location.origin}/auth/return?source=google`,
      },
    });
    expect(takeReturnPath(true)).toBe('/money/committees/7');
  });

  it('signs out this browser only, and clears the saved session if Supabase cannot', async () => {
    const supabase = fakeSupabase(session('token-1'));
    supabase.auth.signOut.mockResolvedValueOnce({
      error: new Error('offline'),
    });
    window.localStorage.setItem(STORAGE_KEY, '{"access_token":"token-1"}');
    await render('/money', supabase.client, answering(200));
    const account = [...container.querySelectorAll('button')].find(
      (b) => b.textContent === 'Account',
    )!;
    await act(async () => account.click());
    const signOut = [...container.querySelectorAll('button')].find(
      (b) => b.textContent === 'Sign out',
    )!;
    await act(async () => signOut.click());
    await act(async () => {});
    expect(supabase.auth.signOut).toHaveBeenCalledWith({ scope: 'local' });
    expect(window.localStorage.getItem(STORAGE_KEY)).toBeNull();
    expect(window.location.pathname).toBe('/sign-in');
  });

  it('closes the Account menu on Escape and on a press outside it', async () => {
    await render('/money', fakeSupabase(session('token-1')).client, answering(200));
    const account = () =>
      [...container.querySelectorAll('button')].find((b) => b.textContent === 'Account')!;
    await act(async () => account().click());
    expect(container.querySelector('#account-menu')).not.toBeNull();
    await act(async () => {
      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    });
    expect(container.querySelector('#account-menu')).toBeNull();
    expect(document.activeElement).toBe(account());
    await act(async () => account().click());
    await act(async () => {
      document.body.dispatchEvent(new Event('pointerdown', { bubbles: true }));
    });
    expect(container.querySelector('#account-menu')).toBeNull();
  });
});

describe('the return page', () => {
  it.each([
    '/auth/return#source=email&token_hash=hash-1&type=email',
    '/auth/return?token_hash=hash-1&type=email',
  ])('never uses a sign-in token from a link: %s', async (path) => {
    const supabase = fakeSupabase(null);
    rememberReturnPath('/money', true);
    await render(path, supabase.client, answering(401));
    expect(window.location.href).not.toContain('hash-1');
    expect(supabase.auth.verifyOtp).not.toHaveBeenCalled();
    expect(container.querySelector('button')).toBeNull();
    expect(text()).toContain('That sign-in link didn’t work');
    expect(text()).toContain(
      'It may have been used already, expired, or lost when this page was reloaded. Ask for a new code.',
    );
    expect(text()).toContain('Back to sign-in options');
    expect(window.location.pathname).toBe('/auth/return');
  });

  it('returns a cancelled Google sign-in to the options with a message', async () => {
    await render(
      '/auth/return?source=google&error=access_denied',
      fakeSupabase(null).client,
      answering(401),
    );
    expect(window.location.pathname + window.location.search).toBe('/sign-in?google=cancelled');
  });

  it('keeps the requested page when retrying after the Google window closes', async () => {
    const destination = '/research/bills?q=education';
    rememberReturnPath(destination, true);
    await render(
      '/auth/return?source=google&error=access_denied',
      fakeSupabase(null).client,
      answering(401),
    );
    expect(new URLSearchParams(window.location.search).get('next')).toBe(destination);
  });

  it('finishes Google at the page that was asked for', async () => {
    rememberReturnPath('/bills/94-2025-SF1832', true);
    await render(
      '/auth/return?source=google',
      fakeSupabase(session('token-1')).client,
      answering(200),
    );
    expect(window.location.pathname).toBe('/bills/94-2025-SF1832');
  });

  it('never returns to another site, even if storage was changed', () => {
    window.localStorage.setItem('alethical-finance-return-path', '//example.com/money');
    expect(takeReturnPath(true)).toBe('/home');
  });
});

describe('the record family order', () => {
  const labels = (selector: string) =>
    [...container.querySelectorAll(selector)].map((element) => element.textContent);

  function setWidth(width: number) {
    vi.stubGlobal('matchMedia', (query: string) => ({
      matches:
        query === '(max-width: 767px)'
          ? width < 768
          : query === '(min-width: 1100px)' && width >= 1100,
      addEventListener() {},
      removeEventListener() {},
    }));
  }

  it('groups browsing on Home and gives Research one entrance in the header', async () => {
    await render('/home', fakeSupabase(session('token-1')).client, answering(200));
    expect(labels('.f-nav-families .f-nav-link')).toEqual(['Dashboard', 'Research']);
    expect(labels('.inv-browse a')).toEqual([
      'Legislators',
      'Candidates',
      'Committees and funds',
      'Party units',
      'Compare vendor names',
    ]);
    expect(container.querySelectorAll('main form[role="search"]')).toHaveLength(1);
  });

  it('lists the same order in the phone menu', async () => {
    setWidth(375);
    await render('/home', fakeSupabase(session('token-1')).client, answering(200));
    const menu = container.querySelector<HTMLButtonElement>('button[aria-label="Menu"]')!;
    await act(async () => menu.click());
    expect(labels('.f-nav-phone-menu a.f-nav-phone-link')).toEqual([
      'Dashboard',
      'Research',
      'My Reports',
    ]);
  });
});
