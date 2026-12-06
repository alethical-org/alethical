import { useSyncExternalStore, type AnchorHTMLAttributes, type MouseEvent } from 'react';

/** The browser's own address is the only route state, so Back, Forward,
 * copied links and new tabs all show what the address names. */
const listeners = new Set<() => void>();

function notify() {
  for (const listener of listeners) listener();
}

const SCROLL_KEY = 'alethical-finance-scroll:';

/** True when the current address was reached by Back or Forward, so a page
 * restores where the reader was instead of starting at the top. */
let arrivedByHistory = false;
const returnControls = new Map<string, { key: string | null; href: string }>();
export function savedReturnControl() {
  return returnControls.get(snapshot());
}
let historyRevision = 0;
let preserveSearchFocus = false;

/** Only an in-place search edit may retain focus while its path changes. */
export function keepsSearchFocus(): boolean {
  return preserveSearchFocus;
}

export function cameByHistory(): boolean {
  return arrivedByHistory;
}

function saveScroll() {
  try {
    window.sessionStorage.setItem(
      SCROLL_KEY + window.location.pathname + window.location.search,
      String(Math.round(window.scrollY)),
    );
  } catch {
    // Storage can be unavailable; Back then starts at the top.
  }
}

/** Where the reader was on this address, if they have been here before. */
export function savedScroll(): number | null {
  try {
    const value = window.sessionStorage.getItem(
      SCROLL_KEY + window.location.pathname + window.location.search,
    );
    return value === null ? null : Number(value);
  } catch {
    return null;
  }
}

/** Forget every saved position: nothing carries across a sign-out. */
export function clearSavedScroll() {
  returnControls.clear();
  try {
    for (const key of Object.keys(window.sessionStorage)) {
      if (key.startsWith(SCROLL_KEY)) window.sessionStorage.removeItem(key);
    }
  } catch {
    // Nothing to clear.
  }
}

if (typeof window !== 'undefined') {
  window.addEventListener('popstate', () => {
    arrivedByHistory = true;
    preserveSearchFocus = false;
    historyRevision += 1;
    notify();
  });
  window.addEventListener('pagehide', saveScroll);
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function snapshot() {
  return window.location.pathname + window.location.search;
}

export function useLocation(): URL {
  const current = useSyncExternalStore(subscribe, snapshot, () => '/');
  return new URL(current, window.location.origin);
}

/** Even Back to an identical address cancels unfinished search edits. */
export function useHistoryNavigationKey(): number {
  return useSyncExternalStore(
    subscribe,
    () => historyRevision,
    () => 0,
  );
}

export function navigate(
  to: string,
  {
    replace = false,
    preserveFocus = false,
    returning = false,
    state = null,
  }: {
    replace?: boolean;
    preserveFocus?: boolean;
    returning?: boolean;
    state?: unknown;
  } = {},
) {
  saveScroll();
  arrivedByHistory = returning;
  if (returning) historyRevision += 1;
  preserveSearchFocus = preserveFocus;
  if (replace) window.history.replaceState(state, '', to);
  else window.history.pushState(state, '', to);
  notify();
}

type LinkProps = AnchorHTMLAttributes<HTMLAnchorElement> & { to: string; returning?: boolean };

/** A real anchor: opens in a new tab, copies, and works without scripts. */
export function Link({ to, returning = false, onClick, ...rest }: LinkProps) {
  function handleClick(event: MouseEvent<HTMLAnchorElement>) {
    onClick?.(event);
    if (
      event.defaultPrevented ||
      event.button !== 0 ||
      event.metaKey ||
      event.ctrlKey ||
      event.shiftKey ||
      event.altKey ||
      rest.target
    ) {
      return;
    }
    event.preventDefault();
    if (!returning && event.currentTarget.closest('main')) {
      const address = snapshot();
      returnControls.delete(address);
      returnControls.set(address, {
        key: event.currentTarget.getAttribute('data-return-key'),
        href: to,
      });
      if (returnControls.size > 60) returnControls.delete(returnControls.keys().next().value!);
    }
    navigate(to, { returning });
  }
  return <a href={to} onClick={handleClick} {...rest} />;
}
