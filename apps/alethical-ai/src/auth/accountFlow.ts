import {
  AccountCodeAccessController,
  readStableOrdinaryAccount,
  type AccountCodePurpose,
} from '@alethical/shared/auth/accountCodeFlow';
import { PasswordSignInController } from '@alethical/shared/auth/passwordSignInFlow';
import {
  authFailure,
  authSuccess,
  type AuthOperationResult,
  type AuthUser,
} from '@alethical/shared/auth/operationResult';
import type { Session } from '@supabase/auth-js';
import type { ResearchAuthClient } from './supabase';
import { checkAccess } from '../api/client';

/** The same service that authorizes the workspace must accept this account before handoff. */
async function validate(
  apiBaseUrl: string,
  session: Session,
): Promise<AuthOperationResult<AuthUser>> {
  const { status } = await checkAccess(apiBaseUrl, session.access_token);
  if (status === 'no-access') {
    return {
      ok: false,
      error: { kind: 'deactivated', message: 'This account cannot access Alethical.AI' },
    };
  }
  const email = session.user.email;
  if (status !== 'granted' || !email || !session.user.id) return authFailure(null);
  return authSuccess({ id: session.user.id, email, name: email, signInMethods: null });
}

export function passwordSignIn(client: ResearchAuthClient, apiBaseUrl: string) {
  return new PasswordSignInController(client.temporary(), client.auth, (session) =>
    validate(apiBaseUrl, session),
  );
}

export function accountCode(
  client: ResearchAuthClient,
  apiBaseUrl: string,
  purpose: AccountCodePurpose,
  email: string,
) {
  const validateSession = (session: Session) => validate(apiBaseUrl, session);
  return new AccountCodeAccessController(
    purpose,
    email,
    client.temporary(),
    client.auth,
    validateSession,
    () => readStableOrdinaryAccount(client.auth, validateSession),
  );
}

export interface PendingCode {
  email: string;
  purpose: AccountCodePurpose;
  requestedAt: number;
}

const pendingKey = 'alethical-ai-pending-email';
const maxAge = 10 * 60_000;

/** Only the address and step survive a reload in the same tab. Proof stays in memory. */
export function readPendingCode(): PendingCode | null {
  try {
    const pending = JSON.parse(sessionStorage.getItem(pendingKey) ?? 'null');
    const age = Date.now() - pending?.requestedAt;
    return pending &&
      typeof pending.email === 'string' &&
      pending.email.length <= 254 &&
      (pending.purpose === 'create' || pending.purpose === 'recover') &&
      Number.isFinite(pending.requestedAt) &&
      age >= 0 &&
      age < maxAge
      ? pending
      : null;
  } catch {
    return null;
  }
}

export function savePendingCode(request: PendingCode | null) {
  try {
    if (request) sessionStorage.setItem(pendingKey, JSON.stringify(request));
    else sessionStorage.removeItem(pendingKey);
  } catch {
    // The form still works when browser storage is disabled.
  }
}

// Opening a confirmation email can create a second tab. Reuse only the destination
// for the address the person proved. Neither the email nor the path goes in the link.
const emailReturnKey = 'alethical-ai-email-return';

export function saveEmailReturn(email: string, path: string, requestedAt: number) {
  try {
    localStorage.setItem(emailReturnKey, JSON.stringify({ email, path, requestedAt }));
  } catch {
    // The destination defaults to Home on a different device or without storage.
  }
}

export function readEmailReturn(email: string): string | null {
  try {
    const item = JSON.parse(localStorage.getItem(emailReturnKey) ?? 'null');
    if (!item) return null;
    const age = Date.now() - item.requestedAt;
    if (!Number.isFinite(age) || age < 0 || age >= maxAge) {
      localStorage.removeItem(emailReturnKey);
      return null;
    }
    if (item.email !== email || typeof item.path !== 'string') return null;
    localStorage.removeItem(emailReturnKey);
    return item.path;
  } catch {
    return null;
  }
}
