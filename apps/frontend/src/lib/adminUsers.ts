/** Private account data has no public fallback and never enters a shared query cache. */
export interface AdminUsersSearch {
  query: string;
  offset: number;
  limit: number;
}

export interface AdminUser {
  id: string;
  email: string | null;
  created_at: string;
  confirmed_at: string | null;
  signup_method: 'email' | 'google' | null;
  signup_platform: 'alethical.com' | 'alethical.ai' | null;
}

export interface AdminExcludedAccount {
  group: 'admin' | 'member' | 'test';
  id: string;
  email: string | null;
}

export interface AdminUsersResult {
  data: AdminUser[];
  excluded_accounts: AdminExcludedAccount[];
  summary: {
    confirmed_accounts: number;
    pending_accounts: number;
    verified_signups_7d: number;
    verified_signups_30d: number;
    verified_signups_90d: number;
  };
  page: { offset: number; limit: number; total: number; has_more: boolean };
  as_of: string;
}

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value))
    throw new Error('Invalid admin response');
  return value as Record<string, unknown>;
}

function count(value: unknown): number {
  if (typeof value !== 'number' || !Number.isSafeInteger(value) || value < 0)
    throw new Error('Invalid admin count');
  return value;
}

function timestamp(value: unknown): string {
  if (typeof value !== 'string' || !Number.isFinite(Date.parse(value)))
    throw new Error('Invalid admin date');
  return value;
}

/** Reject incomplete replies rather than turn missing data into convincing zeros. */
export function adminUsersFromPayload(payload: unknown): AdminUsersResult {
  const root = object(payload);
  const summary = object(root.summary);
  const page = object(root.page);
  if (
    !Array.isArray(root.data) ||
    !Array.isArray(root.excluded_accounts) ||
    typeof page.has_more !== 'boolean'
  )
    throw new Error('Invalid admin response');
  const data = root.data.map((value): AdminUser => {
    const row = object(value);
    if (
      typeof row.id !== 'string' ||
      !row.id ||
      (row.email !== null && typeof row.email !== 'string') ||
      (row.signup_method !== null &&
        row.signup_method !== 'email' &&
        row.signup_method !== 'google') ||
      (row.signup_platform !== null &&
        row.signup_platform !== 'alethical.com' &&
        row.signup_platform !== 'alethical.ai')
    )
      throw new Error('Invalid admin account');
    return {
      id: row.id,
      email: row.email as string | null,
      created_at: timestamp(row.created_at),
      confirmed_at: row.confirmed_at === null ? null : timestamp(row.confirmed_at),
      signup_method: row.signup_method,
      signup_platform: row.signup_platform,
    };
  });
  const excluded_accounts = root.excluded_accounts.map((value): AdminExcludedAccount => {
    const row = object(value);
    if (
      typeof row.id !== 'string' ||
      !row.id ||
      (row.email !== null && typeof row.email !== 'string') ||
      (row.group !== 'admin' && row.group !== 'member' && row.group !== 'test')
    )
      throw new Error('Invalid excluded account');
    return { id: row.id, email: row.email as string | null, group: row.group };
  });
  const limit = count(page.limit);
  if (limit === 0) throw new Error('Invalid admin page');
  return {
    data,
    excluded_accounts,
    summary: {
      confirmed_accounts: count(summary.confirmed_accounts),
      pending_accounts: count(summary.pending_accounts),
      verified_signups_90d: count(summary.verified_signups_90d),
      verified_signups_7d: count(summary.verified_signups_7d),
      verified_signups_30d: count(summary.verified_signups_30d),
    },
    page: { offset: count(page.offset), limit, total: count(page.total), has_more: page.has_more },
    as_of: timestamp(root.as_of),
  };
}

export function adminAccountDate(value: string): string {
  return new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/Chicago',
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  }).format(new Date(value));
}
