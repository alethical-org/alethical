import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import type { Session } from '@supabase/auth-js';
import type { ResearchAuthClient } from '../auth/supabase';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { App } from '../App';
import { captureEmailConfirmation } from '../auth/emailConfirmation';
import { saveEmailReturn } from '../auth/accountFlow';
import { rememberReturnPath, takeReturnPath } from '../auth/returnPath';
import { SessionProvider } from '../auth/session';
import { resetProviderSessionRejectionsForTests } from '@alethical/shared/auth/providerSessionAcceptance';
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
    signOutSessionIfUnchanged: vi.fn(async (_session: Session) => ({
      changed: false,
      error: null as Error | null,
    })),
    clearSessionIfUnchanged: vi.fn(async (_session: Session) => {
      window.localStorage.removeItem(STORAGE_KEY);
      return true;
    }),
    signInWithOAuth: vi.fn(async () => ({ error: null })),
    verifyOtp: vi.fn(async () => ({ data: {}, error: null as Error | null })),
  };
  return {
    client: { auth } as unknown as ResearchAuthClient,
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
async function reload(path: string, client: ResearchAuthClient, fetcher: typeof fetch) {
  act(() => root.unmount());
  root = createRoot(container);
  await render(path, client, fetcher);
}

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  vi.unstubAllGlobals();
  resetProviderSessionRejectionsForTests();
});

async function render(path: string, client: ResearchAuthClient, fetcher: typeof fetch) {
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
      new Response(JSON.stringify({ data: { allowed: true, can_edit: true } }), {
        status: statuses[Math.min(call++, statuses.length - 1)],
      }),
  );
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
    expect(container.querySelector('h1')?.textContent).toBe('Campaign finance');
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
    await act(async () => releaseFirst(Response.json({ data: { allowed: true, can_edit: true } })));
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
    await act(async () => answer(Response.json({ data: { allowed: true, can_edit: true } })));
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

  function accountClients(openSession: Session | null = null) {
    const ordinary = fakeSupabase(null);
    const proved = { ...session('proved'), refresh_token: 'renew' };
    const temp = {
      signInWithOtp: vi.fn(async () => ({ error: null as Error | null })),
      verifyOtp: vi.fn(async () => ({
        data: { session: proved },
        error: null,
      })),
      updateUser: vi.fn(async () => ({
        error: null as { code: string; status: number } | null,
      })),
      getSession: vi.fn(async () => ({
        data: { session: proved },
        error: null,
      })),
      signInWithPassword: vi.fn(async () => ({
        data: { session: proved },
        error: null,
      })),
      signOut: vi.fn(async () => ({ error: null })),
    };
    let saved: Session | null = openSession;
    ordinary.auth.getSession.mockImplementation(async () => ({
      data: { session: saved },
    }));
    const handoff = vi.fn(async () => {
      saved = proved;
      ordinary.emit('SIGNED_IN', proved);
      return { changed: false, data: { session: proved }, error: null };
    });
    Object.assign(ordinary.auth, { setSessionIfUnchanged: handoff });
    Object.assign(ordinary.client, { temporary: () => temp });
    return {
      ordinary,
      temp,
      handoff,
      switchTab() {
        saved = session('other', 'other-user', 'other@example.test');
        ordinary.emit('SIGNED_IN', saved);
      },
    };
  }

  const click = async (label: string) => {
    await act(async () => button(label).click());
  };

  it.each(['Create account', 'Forgot password?'])(
    '%s verifies the address before saving a password and returns to the requested page',
    async (entry) => {
      const { ordinary, temp, handoff } = accountClients();
      await render('/sign-in?next=%2Fmoney', ordinary.client, answering(200));
      await click(entry);
      if (entry === 'Forgot password?')
        expect(text()).toContain('If no account exists, this creates one');
      await type('#email', 'Reader@example.test');
      await click('Continue');
      expect(temp.signInWithOtp).toHaveBeenCalledWith({
        email: 'reader@example.test',
        options: {
          shouldCreateUser: true,
          data: { alethical_signup_platform: 'alethical.ai' },
          emailRedirectTo:
            entry === 'Forgot password?'
              ? 'https://alethical.ai/sign-in#auth_action=recover-account'
              : 'https://alethical.ai/sign-in#auth_action=create-account&signup=link',
        },
      });
      await reload('/sign-in?next=%2Fmoney', ordinary.client, answering(200));
      if (entry === 'Create account') {
        expect(text()).toContain('Open the confirmation link');
        expect(container.querySelector('#code')).toBeNull();
        const path = openEmailLink(
          '#auth_action=create-account&signup=link&token_hash=example&type=email',
        );
        await reload(path, ordinary.client, answering(200));
        await click('Confirm email');
        expect(temp.verifyOtp).toHaveBeenCalledWith({
          token_hash: 'example',
          type: 'email',
        });
      } else {
        expect(document.activeElement?.id).toBe('code');
        await type('#code', '123456');
        await click('Continue');
        expect(temp.verifyOtp).toHaveBeenCalledWith({
          email: 'reader@example.test',
          token: '123456',
          type: 'email',
        });
      }
      expect(handoff).not.toHaveBeenCalled();
      await type('#password', 'eight-characters');
      await type('#confirmation', 'typed-differently');
      await click('Save password');
      expect(text()).toContain('Passwords do not match');
      expect(temp.updateUser).not.toHaveBeenCalled();
      await type('#confirmation', 'eight-characters');
      await click('Save password');
      expect(temp.updateUser).toHaveBeenCalledOnce();
      expect(handoff).toHaveBeenCalledOnce();
      expect(window.location.pathname).toBe('/money');
    },
  );

  it('keeps another tab’s account until the reader chooses which account to use', async () => {
    const { ordinary, switchTab, handoff } = accountClients();
    await render('/sign-in?next=%2Fmoney', ordinary.client, answering(200));
    await click('Create account');
    await type('#email', 'reader@example.test');
    await click('Continue');
    const path = openEmailLink(
      '#auth_action=create-account&signup=link&token_hash=example&type=email',
    );
    await reload(path, ordinary.client, answering(200));
    await click('Confirm email');
    await act(async () => switchTab());
    await type('#password', 'eight-characters');
    await type('#confirmation', 'eight-characters');
    await click('Save password');
    expect(text()).toContain('other@example.test');
    expect(window.location.pathname).toBe('/sign-in');
    expect(handoff).not.toHaveBeenCalled();
    await click('Keep current account');
    expect(handoff).not.toHaveBeenCalled();
    expect(window.location.pathname).toBe('/money');
  });

  it('signs in with the existing account password after an editable failure', async () => {
    const { ordinary, temp, handoff } = accountClients();
    await render('/sign-in?next=%2Fmoney', ordinary.client, answering(200));
    await click('Sign in with email');
    await click('Sign in');
    expect(container.querySelector('#email-error')).not.toBeNull();
    await type('#email', 'reader@example.test');
    expect(container.querySelector('#email-error')).toBeNull();
    await type('#password', 'entered-password');
    await click('Show password');
    expect(container.querySelector<HTMLInputElement>('#password')?.type).toBe('text');
    await click('Hide password');
    temp.signInWithPassword.mockRejectedValueOnce({
      code: 'invalid_credentials',
    });
    await click('Sign in');
    expect(text()).toContain('Email or password is incorrect');
    expect(handoff).not.toHaveBeenCalled();
    await click('Sign in');
    expect(temp.signInWithPassword).toHaveBeenCalledWith({
      email: 'reader@example.test',
      password: 'entered-password',
    });
    expect(window.location.pathname).toBe('/money');
  });

  it('ignores duplicate and late code requests after the reader leaves the form', async () => {
    const { ordinary, temp } = accountClients();
    let finish!: (reply: { error: null }) => void;
    temp.signInWithOtp.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = resolve;
        }),
    );
    await render('/sign-in', ordinary.client, answering(200));
    await click('Create account');
    await type('#email', 'reader@example.test');
    await act(async () => {
      button('Continue').click();
      button('Continue').click();
    });
    expect(temp.signInWithOtp).toHaveBeenCalledOnce();
    await click('Back to sign-in options');
    await act(async () => finish({ error: null }));
    expect(text()).toContain('Sign in with email');
    expect(container.querySelector('#code')).toBeNull();
  });

  function openEmailLink(hash: string) {
    window.history.replaceState(null, '', '/sign-in' + hash);
    captureEmailConfirmation();
    expect(window.location.href).not.toContain('token_hash');
    return window.location.pathname + window.location.search;
  }

  it('confirms a received email link with explicit email proof before choosing a password', async () => {
    const { ordinary, temp, handoff } = accountClients();
    saveEmailReturn('reader@example.test', '/money', Date.now());
    const path = openEmailLink(
      '#auth_action=create-account&signup=link&token_hash=example&type=email',
    );
    await render(path, ordinary.client, answering(200));
    expect(text()).toContain('Confirm your email');
    expect(temp.verifyOtp).not.toHaveBeenCalled();
    expect(container.querySelector('#email')).toBeNull();
    await click('Confirm email');
    expect(temp.verifyOtp).toHaveBeenCalledWith({
      token_hash: 'example',
      type: 'email',
    });
    expect(handoff).not.toHaveBeenCalled();
    expect(text()).toContain('Choose a password');
    await type('#password', 'eight-characters');
    await type('#confirmation', 'eight-characters');
    await click('Save password');
    expect(window.location.pathname).toBe('/money');
  });

  it.each(['signed out', 'same account open'])(
    'preserves recovery in a fresh email-link tab with %s',
    async (state) => {
      const openSession = state === 'same account open' ? session('old-login') : null;
      const { ordinary, temp, handoff } = accountClients(openSession);
      // Already-saved passwords need explicit revocation; new passwords revoke on provider save.
      temp.updateUser.mockResolvedValueOnce({
        error: { code: 'same_password', status: 422 },
      });
      saveEmailReturn('reader@example.test', '/money', Date.now());
      const path = openEmailLink('#auth_action=recover-account&token_hash=example&type=email');
      await render(path, ordinary.client, answering(200));
      expect(text()).toContain('Confirm your email');
      expect(temp.verifyOtp).not.toHaveBeenCalled();
      await type('#email', 'reader@example.test');
      await click('Continue');
      expect(text()).toContain('Choose a password');
      await type('#password', 'existing-password');
      await type('#confirmation', 'existing-password');
      await click('Save password');
      expect(temp.updateUser).toHaveBeenCalledOnce();
      expect(temp.signOut).toHaveBeenCalledWith({ scope: 'others' });
      expect(handoff).toHaveBeenCalledOnce();
      expect(window.location.pathname).toBe('/money');
    },
  );

  it('keeps the recovery purpose when an expired link needs a replacement', async () => {
    const { ordinary } = accountClients();
    const path = openEmailLink('#auth_action=recover-account&type=email');
    await render(path, ordinary.client, answering(200));
    await click('Request a new code');
    expect(text()).toContain('Recover your account');
  });

  it('rejects a link for a different address and leaves both account and password untouched', async () => {
    const { ordinary, temp, handoff } = accountClients();
    const path = openEmailLink('#auth_action=account-code&token_hash=example&type=email');
    await render(path, ordinary.client, answering(200));
    await type('#email', 'different@example.test');
    await click('Continue');
    expect(temp.signOut).toHaveBeenCalledWith({ scope: 'local' });
    expect(temp.updateUser).not.toHaveBeenCalled();
    expect(handoff).not.toHaveBeenCalled();
    expect(container.querySelector('#password')).toBeNull();
    await click('Request a new link');
    expect(text()).toContain('Create your Alethical account');
  });

  it('scrubs a confirmation token sent in the query and requires a new link', async () => {
    const { ordinary, temp } = accountClients();
    const path = openEmailLink('?token_hash=example&type=email#auth_action=create-account');
    await render(path, ordinary.client, answering(200));
    await click('Confirm email');
    expect(temp.verifyOtp).not.toHaveBeenCalled();
    expect(text()).toContain('Request a new link');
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
        ? Promise.resolve(Response.json({ data: { allowed: true, can_edit: true } }))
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
    supabase.auth.signOutSessionIfUnchanged.mockResolvedValueOnce({
      changed: false,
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
    expect(supabase.auth.signOutSessionIfUnchanged).toHaveBeenCalledWith(session('token-1'));
    expect(supabase.auth.clearSessionIfUnchanged).toHaveBeenCalledWith(session('token-1'));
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

  it('returns from Google to the original lobbyist section', async () => {
    const destination = '/lobbying/lobbyists/123?year=2025#contributions';
    await render(destination, fakeSupabase(null).client, answering(401));
    expect(new URLSearchParams(window.location.search).get('next')).toBe(destination);
    const google = [...container.querySelectorAll('button')].find(
      (b) => b.textContent === 'Continue with Google',
    )!;
    await act(async () => google.click());
    act(() => root.unmount());
    root = createRoot(container);
    await render(
      '/auth/return?source=google',
      fakeSupabase(session('token-1')).client,
      answering(200),
    );
    expect(window.location.pathname + window.location.search + window.location.hash).toBe(
      destination,
    );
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
    expect(labels('.f-nav-families .f-nav-link')).toEqual(['Dashboard']);
    expect(labels('.inv-research-region a strong')).toEqual([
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
    const account = container.querySelector<HTMLButtonElement>(
      'button[aria-controls="account-menu"]',
    )!;
    await act(async () => account.click());
    expect(labels('#account-menu a')).toEqual([
      'Following',
      'Saved searches',
      'My reports',
      'Policy ad studio',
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
      'Following',
      'Saved searches',
      'My reports',
      'Policy ad studio',
    ]);
  });
});
