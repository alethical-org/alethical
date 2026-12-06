import { AuthClient } from '@supabase/auth-js';

import type { FinanceConfig } from '../config';

/** Finance keeps its own saved session under its own storage key. */
export const STORAGE_KEY = 'alethical-finance-auth';

export interface FinanceAuthClient {
  auth: InstanceType<typeof AuthClient>;
}

export function createFinanceSupabase(config: FinanceConfig): FinanceAuthClient {
  return {
    auth: new AuthClient({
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
    }),
  };
}
