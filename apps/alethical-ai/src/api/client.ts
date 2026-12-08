/** The few Alethical.AI server calls the shell makes. Every answer is private to
 * the account that asked (the server marks it private, no-store). */

export type AccessState = 'granted' | 'no-access' | 'signed-out' | 'unavailable';

type Fetch = typeof fetch;

/** A hung connection becomes "unavailable" with Try again, never an endless wait. */
export const REQUEST_TIMEOUT_MS = 10_000;

/** Whole-election reports verify many retained originals before answering. */
export const ELECTION_REPORT_TIMEOUT_MS = 90_000;

/** Only the canonical whole-election report routes get the longer budget. */
export function requestTimeoutMs(path: string): number {
  const route = path.split('?', 1)[0];
  return !path.includes('#') &&
    /^finance\/elections\/mn-\d{4}-\d{2}-\d{2}-(?:general|primary|special)\/analytics\/(?:funders|candidates|records|export|sources\/(?:contributions|expenditures|independent_expenditures)|expenses(?:\/(?:payees|payments|export))?)$/.test(
      route,
    )
    ? ELECTION_REPORT_TIMEOUT_MS
    : REQUEST_TIMEOUT_MS;
}

function timeout(): AbortSignal | undefined {
  return typeof AbortSignal.timeout === 'function'
    ? AbortSignal.timeout(REQUEST_TIMEOUT_MS)
    : undefined;
}

export function accessFromStatus(status: number): AccessState {
  if (status === 200) return 'granted';
  if (status === 401) return 'signed-out';
  if (status === 403) return 'no-access';
  return 'unavailable';
}

export async function checkAccess(
  apiBaseUrl: string,
  accessToken: string,
  fetcher: Fetch = fetch,
): Promise<{ status: AccessState; canEdit: boolean }> {
  try {
    const response = await fetcher(`${apiBaseUrl}/api/v1/finance/access`, {
      headers: { Authorization: `Bearer ${accessToken}` },
      cache: 'no-store',
      signal: timeout(),
    });
    const status = accessFromStatus(response.status);
    if (status !== 'granted') return { status, canEdit: false };
    const body = await response.json();
    if (body?.data?.allowed !== true) return { status: 'unavailable', canEdit: false };
    // Older servers omit the permission. Only an explicit grant enables editing.
    return { status, canEdit: body.data.can_edit === true };
  } catch {
    return { status: 'unavailable', canEdit: false };
  }
}
