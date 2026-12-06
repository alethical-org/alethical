import { useEffect, useRef, useState, type ReactNode } from 'react';

import { clearReadCache } from '../api/read';
import { useFinanceSession } from '../auth/session';
import { clearSavedScroll, Link, navigate, useLocation } from '../router';
import { hrefFor, isBuilt, type NavSection, type RouteName } from '../routes';
import { useBand } from '../ui/band';
import { Logo } from '../parts/Logo';

const FAMILIES: ReadonlyArray<{
  section: NavSection;
  label: string;
  route: RouteName;
}> = [
  { section: 'dashboard', label: 'Dashboard', route: 'home' },
  { section: 'research', label: 'Research', route: 'research' },
  { section: 'clients', label: 'Clients and matters', route: 'matters' },
  { section: 'watchlists', label: 'Watchlists', route: 'watchlists' },
];

export function navItems() {
  return FAMILIES.filter((item) => isBuilt(item.route)).map((item) => ({
    ...item,
    to: hrefFor(item.route),
  }));
}

function Lockup() {
  return (
    <Link to={hrefFor('home')} aria-label="Alethical.AI home" className="f-nav-lockup">
      <Logo className="f-nav-wordmark" />
    </Link>
  );
}

async function signOutTo(signOut: () => Promise<void>, destination = '/sign-in') {
  clearReadCache();
  clearSavedScroll();
  await signOut();
  navigate(destination, { replace: true });
}

/** The signed-in frame: lockup, record families and the Account menu; on phone,
 * a menu holding the families and Sign out. */
export function AppShell({ section, children }: { section?: NavSection; children: ReactNode }) {
  const band = useBand();
  const location = useLocation();
  const { email, signOut, signInPath, canEdit } = useFinanceSession();
  const showAccountEmail = signInPath !== '/investor-access';
  const [menuOpen, setMenuOpen] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);
  const accountButton = useRef<HTMLButtonElement>(null);
  const accountWrap = useRef<HTMLDivElement>(null);
  const menuButton = useRef<HTMLButtonElement>(null);
  const header = useRef<HTMLElement>(null);
  const items = navItems().filter(
    (item) => canEdit || !['clients', 'watchlists'].includes(item.section),
  );

  // Every new page closes the header's menus.
  useEffect(() => {
    setMenuOpen(false);
    setAccountOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!menuOpen && !accountOpen) return;
    function onKey(event: KeyboardEvent) {
      if (event.key !== 'Escape') return;
      if (accountOpen) accountButton.current?.focus();
      if (menuOpen) menuButton.current?.focus();
      setAccountOpen(false);
      setMenuOpen(false);
    }
    function onPointer(event: PointerEvent) {
      const target = event.target as Node;
      if (accountOpen && !accountWrap.current?.contains(target)) setAccountOpen(false);
      if (menuOpen && !header.current?.contains(target)) setMenuOpen(false);
    }
    document.addEventListener('keydown', onKey);
    document.addEventListener('pointerdown', onPointer);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('pointerdown', onPointer);
    };
  }, [accountOpen, menuOpen]);

  const isPhone = band === 'phone';

  return (
    <div className="f-app">
      <a className="f-skip" href="#main">
        Skip to content
      </a>
      <header className="f-nav" ref={header}>
        <div className="f-nav-bar">
          <Lockup />
          {!isPhone && (
            <nav aria-label="Main" className="f-nav-families">
              {items.map((item) => (
                <Link
                  key={item.section}
                  to={item.to}
                  aria-current={item.section === section ? 'page' : undefined}
                  className="f-nav-link"
                >
                  {item.label}
                </Link>
              ))}
            </nav>
          )}
          {isPhone && <div className="f-nav-spacer" />}
          {location.pathname !== '/home' &&
            location.pathname !== '/investigate' &&
            location.pathname !== '/search' && (
              <Link
                to={hrefFor('search')}
                className="f-nav-account-button"
                aria-label="Search records"
              >
                <svg
                  width="18"
                  height="18"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  aria-hidden="true"
                >
                  <circle cx="10" cy="10" r="7" />
                  <path d="m15.5 15.5 5 5" />
                </svg>
                {band === 'computer' ? 'Search records' : null}
              </Link>
            )}
          {!isPhone && (
            <div className="f-nav-account" ref={accountWrap}>
              <button
                ref={accountButton}
                type="button"
                aria-expanded={accountOpen}
                aria-controls="account-menu"
                className="f-nav-account-button"
                onClick={() => {
                  setAccountOpen((value) => !value);
                  setMenuOpen(false);
                }}
              >
                Account
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                  <path
                    d="M6 9 L12 15 L18 9"
                    stroke="currentColor"
                    strokeWidth="2.2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              </button>
              {accountOpen && (
                <div id="account-menu" className="f-nav-account-menu">
                  {canEdit && (
                    <Link to={hrefFor('reports')} className="f-nav-menuitem">
                      My Reports
                    </Link>
                  )}
                  {canEdit && (
                    <Link to={hrefFor('saved-searches')} className="f-nav-menuitem">
                      Saved searches
                    </Link>
                  )}
                  {showAccountEmail && (
                    <>
                      <div className="f-nav-account-who">
                        <div className="f-label">SIGNED IN AS</div>
                        <div className="f-nav-account-email">{email}</div>
                      </div>
                      <div className="f-nav-rule" />
                    </>
                  )}
                  <button
                    type="button"
                    className="f-nav-menuitem"
                    onClick={() => void signOutTo(signOut, signInPath)}
                  >
                    Sign out
                  </button>
                </div>
              )}
            </div>
          )}
          {isPhone && (
            <button
              ref={menuButton}
              type="button"
              aria-label="Menu"
              aria-expanded={menuOpen}
              className="f-nav-icon"
              onClick={() => {
                setMenuOpen((value) => !value);
                setAccountOpen(false);
              }}
            >
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path
                  d="M4 7 H20 M4 12 H20 M4 17 H20"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                />
              </svg>
            </button>
          )}
        </div>
        {menuOpen && isPhone && (
          <nav aria-label="Main" className="f-nav-phone-menu">
            {items.map((item) => (
              <Link
                key={item.section}
                to={item.to}
                aria-current={item.section === section ? 'page' : undefined}
                className="f-nav-phone-link"
              >
                {item.label}
              </Link>
            ))}
            {canEdit && (
              <Link to={hrefFor('reports')} className="f-nav-phone-link">
                My Reports
              </Link>
            )}
            {canEdit && (
              <Link to={hrefFor('saved-searches')} className="f-nav-phone-link">
                Saved searches
              </Link>
            )}
            <div className="f-nav-rule f-nav-rule-dark" />
            {showAccountEmail && (
              <div className="f-nav-phone-who">
                <div className="f-label">SIGNED IN AS</div>
                <div className="f-nav-phone-email">{email}</div>
              </div>
            )}
            <button
              type="button"
              className="f-nav-phone-link f-nav-phone-signout"
              onClick={() => void signOutTo(signOut, signInPath)}
            >
              Sign out
            </button>
          </nav>
        )}
      </header>
      {children}
    </div>
  );
}
