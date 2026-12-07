import { createTemporaryAuthClient } from '@alethical/shared/auth/temporaryAuthClient';
import { AlethicalWebAuthClient, webAuthLock } from '@alethical/shared/auth/webAuthClient';

import type { FinanceConfig } from '../config';

/** Ordinary Alethical accounts have a separate saved session on this site. */
export const STORAGE_KEY = 'alethical-finance-auth';

export interface FinanceAuthClient {
  auth: AlethicalWebAuthClient;
  temporary: () => ReturnType<typeof createTemporaryAuthClient>;
}

export function createFinanceSupabase(config: FinanceConfig): FinanceAuthClient {
  return {
    auth: new AlethicalWebAuthClient({
      url: new URL('auth/v1', config.supabaseUrl.replace(/\/+$/, '') + '/').href,
      headers: {
        apikey: config.supabasePublishableKey,
        Authorization: `Bearer ${config.supabasePublishableKey}`,
      },
      flowType: 'pkce',
      persistSession: true,
      autoRefreshToken: true,
      detectSessionInUrl: true,
      storageKey: STORAGE_KEY,
      lock: webAuthLock,
      lockAcquireTimeout: -1,
    }),
    temporary: () => createTemporaryAuthClient(config.supabaseUrl, config.supabasePublishableKey),
  };
}
