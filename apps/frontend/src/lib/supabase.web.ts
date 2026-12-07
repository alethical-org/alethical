import type { Session } from '@supabase/auth-js';
import {
  AlethicalWebAuthClient,
  webAuthLock,
  type BoundPasswordAuthClient,
} from './auth/webAuthClient';
import { clearStoredProviderSession } from './auth/sessionSafety';
import { supabaseAuthBaseUrl, supabaseAuthConfig, supabaseAuthStorageKey } from './supabaseConfig';

const clientKey = supabaseAuthConfig.publishableKey;
const baseUrl = supabaseAuthBaseUrl;
const authStorageKey = supabaseAuthStorageKey;

export { webAuthLock } from './auth/webAuthClient';
export type { BoundPasswordAuthClient, ConditionalSessionWrite } from './auth/webAuthClient';
export { isSupabaseConfigured, supabaseAuthConfig } from './supabaseConfig';

export const supabase = {
  auth: new AlethicalWebAuthClient({
    url: new URL('auth/v1', baseUrl).toString(),
    headers: {
      Authorization: `Bearer ${clientKey}`,
      apikey: clientKey,
    },
    storageKey: authStorageKey,
    autoRefreshToken: true,
    persistSession: true,
    detectSessionInUrl: true,
    flowType: 'pkce',
    lock: webAuthLock,
    lockAcquireTimeout: -1,
  }),
};

export function setOrdinarySessionIfUnchanged(
  expected: Session | null,
  tokens: { access_token: string; refresh_token: string },
) {
  return supabase.auth.setSessionIfUnchanged(expected, tokens);
}

export function clearOrdinarySessionIfUnchanged(expected: Session) {
  return supabase.auth.clearSessionIfUnchanged(expected);
}

export function signOutOrdinarySessionIfUnchanged(expected: Session) {
  return supabase.auth.signOutSessionIfUnchanged(expected);
}

export function passwordClientForOrdinarySession(expected: Session): BoundPasswordAuthClient {
  return supabase.auth.passwordClientForSession(expected);
}

/** Remove a provider session that Alethical has already proved is unsafe. */
export async function clearStoredSupabaseSession(expected?: Session) {
  if (expected) return clearOrdinarySessionIfUnchanged(expected);
  return clearStoredProviderSession(window.localStorage, authStorageKey);
}
