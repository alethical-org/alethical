import type { AccountCodePurpose } from '@alethical/shared/auth/accountCodeFlow';
import { parseEmailLinkUrl } from '@alethical/shared/auth/linkSession';

const actions: Record<AccountCodePurpose, string> = {
  create: 'create-account',
  recover: 'recover-account',
};

/** The shared signup email appends its proof in the same fragment. The URL works in a fresh tab. */
export function emailConfirmationUrl(purpose: AccountCodePurpose): string {
  return `https://alethical.ai/sign-in#auth_action=${actions[purpose]}`;
}

interface Confirmation {
  purpose: AccountCodePurpose;
  tokenHash: string | null;
  requiresEmail: boolean;
}

let arrival: Confirmation | null = null;

/** Scrub credentials before the ordinary provider starts. Only the shared email template's
 * fragment can open the confirmation form. Never adopt a session supplied in the address. */
export function captureEmailConfirmation() {
  if (window.location.pathname !== '/sign-in') return;
  const url = new URL(window.location.href);
  const fragment = new URLSearchParams(url.hash.slice(1));
  const parsed = parseEmailLinkUrl(url.href, url.origin);
  const markers = fragment.getAll('auth_action');
  const marker = markers.length === 1 ? markers[0] : null;
  const purpose =
    marker === actions.create || marker === 'account-code'
      ? 'create'
      : marker === actions.recover
        ? 'recover'
        : null;
  if (purpose) {
    arrival = {
      purpose,
      requiresEmail: marker !== actions.create,
      tokenHash: parsed.link?.type === 'email' ? parsed.link.tokenHash : null,
    };
    const clean = new URL(parsed.cleanPath, url.origin);
    clean.hash = '';
    window.history.replaceState(window.history.state, '', clean.pathname + clean.search);
  } else if (parsed.cleanPath !== url.pathname + url.search + url.hash) {
    window.history.replaceState(window.history.state, '', parsed.cleanPath);
  }
}

export function pendingConfirmation() {
  return arrival;
}

export function clearConfirmation() {
  arrival = null;
}
