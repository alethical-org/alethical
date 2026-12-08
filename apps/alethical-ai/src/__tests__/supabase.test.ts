import { describe, expect, it, vi } from 'vitest';

const AuthClient = vi.fn(class {});
vi.mock('@supabase/auth-js', () => ({ AuthClient, navigatorLock: vi.fn(), processLock: vi.fn() }));

describe('the Alethical.AI sign-in client', () => {
  it('uses PKCE, its own storage name, and finishes sign-in from the address', async () => {
    const { createResearchAuthClient, STORAGE_KEY } = await import('../auth/supabase');
    createResearchAuthClient({
      supabaseUrl: 'https://project.example.test',
      supabasePublishableKey: 'sb_publishable_test',
      apiBaseUrl: 'https://api.example.test',
      googleSignIn: false,
      emailSignIn: false,
    });
    expect(AuthClient).toHaveBeenCalledWith({
      url: 'https://project.example.test/auth/v1',
      headers: { apikey: 'sb_publishable_test', Authorization: 'Bearer sb_publishable_test' },
      flowType: 'pkce',
      persistSession: true,
      autoRefreshToken: true,
      detectSessionInUrl: true,
      storageKey: STORAGE_KEY,
      lock: expect.any(Function),
      lockAcquireTimeout: -1,
    });
    expect(STORAGE_KEY).toBe('alethical-finance-auth');
  });
});
