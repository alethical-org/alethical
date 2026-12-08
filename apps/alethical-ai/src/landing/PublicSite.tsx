import { useEffect, useRef } from 'react';

import { App } from '../App';

import { useResearchSession } from '../auth/session';
import { AuthReturn } from '../pages/AuthReturn';
import { NoAccess } from '../pages/NoAccess';
import { SignIn } from '../pages/SignIn';
import { NotFound } from '../pages/Status';
import { navigate, useLocation } from '../router';
import { Investors } from './Investors';
import { Landing } from './Landing';

/** The whole app while the screens are approved, the public site otherwise. */
export function ResearchSite({ screens }: { screens: boolean }) {
  return screens ? <App /> : <PublicSite />;
}

/**
 * What Alethical.AI serves until its screens are approved (`VITE_FINANCE_SCREENS` is
 * not `on`): the landing page, sign-in and the sign-in return. Every other
 * address is not found, so no unfinished screen is public. A signed-in account
 * that is refused is told so. Eligible accounts see the landing page.
 */
export function PublicSite() {
  const { pathname } = useLocation();
  useEffect(() => {
    if (pathname === '/investor-access') navigate('/sign-in', { replace: true });
  }, [pathname]);
  const { status, accessToken } = useResearchSession();
  const page =
    pathname === '/'
      ? 'landing'
      : pathname === '/investors'
        ? 'investors'
        : pathname === '/sign-in'
          ? 'sign-in'
          : pathname === '/auth/return'
            ? 'auth-return'
            : 'not-found';

  useEffect(() => {
    const titles = {
      'sign-in': 'Sign in',
      'auth-return': 'Signing in',
      'not-found': 'Page not found',
    };
    document.title =
      page === 'landing'
        ? 'Alethical.AI'
        : page === 'investors'
          ? 'Alethical.AI for investors'
          : `${titles[page]} · Alethical.AI`;
  }, [page]);

  // What is on screen, not the sign-in state behind it: that state settles from
  // loading to signed out just after the first draw, which is no new screen.
  const view =
    page === 'sign-in'
      ? // Account signed in but access could not be checked: offer Try again here.
        accessToken && status === 'unavailable'
        ? 'unavailable'
        : 'sign-in'
      : page === 'landing' && status === 'no-access'
        ? 'no-access'
        : page;

  // When the view changes after the first one, focus its heading so keyboard and
  // screen-reader users start at the new content. The first view keeps the
  // browser's own starting point, so nothing is focused on arrival.
  const first = useRef(true);
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    document.querySelector<HTMLElement>('main h1, .lp-hero h1')?.focus();
  }, [view]);

  if (pathname === '/investor-access') return null;
  if (view === 'sign-in' || view === 'unavailable') return <SignIn />;
  if (view === 'auth-return') return <AuthReturn />;
  if (view === 'not-found') return <NotFound />;
  if (view === 'no-access') return <NoAccess />;
  if (view === 'investors') return <Investors />;
  return <Landing />;
}
