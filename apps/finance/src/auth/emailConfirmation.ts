import { parseEmailLinkUrl } from '@alethical/shared/auth/linkSession';

interface Confirmation {
  tokenHash: string | null;
}

let arrival: Confirmation | null = null;

/** Scrub credentials before the ordinary provider starts. Only the shared email template's
 * fragment can open the confirmation form. Never adopt a session supplied in the address. */
export function captureEmailConfirmation() {
  if (window.location.pathname !== '/sign-in') return;
  const url = new URL(window.location.href);
  const fragment = new URLSearchParams(url.hash.slice(1));
  const parsed = parseEmailLinkUrl(url.href, url.origin);
  if (fragment.get('auth_action') === 'account-code') {
    arrival = { tokenHash: parsed.link?.type === 'email' ? parsed.link.tokenHash : null };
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
