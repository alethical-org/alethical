import { useEffect, useRef, useState, type ReactNode } from 'react';

import { clearReadCache } from '../api/read';
import { useFinanceSession } from '../auth/session';
import { clearSavedScroll, Link, navigate, useLocation } from '../router';
import { hrefFor, isBuilt, type NavSection, type RouteName } from '../routes';
import { useBand } from '../ui/band';
import { HeaderSearch, SearchIcon } from './HeaderSearch';
import { Logo } from '../parts/Logo';
import './accountMenu.css';

const FAMILIES: ReadonlyArray<{
  section: NavSection;
  label: string;
  route: RouteName;
}> = [
  { section: 'dashboard', label: 'Dashboard', route: 'home' },
  { section: 'research', label: 'Research', route: 'research' },
];

export function navItems() {
  return FAMILIES.filter((item) => isBuilt(item.route)).map((item) => ({
    ...item,
    to: hrefFor(item.route),
  }));
}

function Lockup() {
  return (
    <span role="img" aria-label="Alethical.AI" className="f-nav-lockup">
      <Logo className="f-nav-wordmark" />
    </span>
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
  const [searchOpen, setSearchOpen] = useState(false);
  const searchButton = useRef<HTMLButtonElement>(null);
  const accountButton = useRef<HTMLButtonElement>(null);
  const accountWrap = useRef<HTMLDivElement>(null);
  const menuButton = useRef<HTMLButtonElement>(null);
  const header = useRef<HTMLElement>(null);
  const items = navItems();

  // Every new page closes the header's menus.
  useEffect(() => {
    setMenuOpen(false);
    setAccountOpen(false);
    setSearchOpen(false);
  }, [location.pathname, band]);

  useEffect(() => {
    if (!menuOpen && !accountOpen && !searchOpen) return;
    function onKey(event: KeyboardEvent) {
      if (event.key !== 'Escape') return;
      if (accountOpen) accountButton.current?.focus();
      if (menuOpen) menuButton.current?.focus();
      if (searchOpen) searchButton.current?.focus();
      setSearchOpen(false);
      setAccountOpen(false);
      setMenuOpen(false);
    }
    function onPointer(event: PointerEvent) {
      const target = event.target as Node;
      if (accountOpen && !accountWrap.current?.contains(target)) setAccountOpen(false);
      if (!header.current?.contains(target)) {
        setMenuOpen(false);
        setSearchOpen(false);
      }
    }
    document.addEventListener('keydown', onKey);
    document.addEventListener('pointerdown', onPointer);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('pointerdown', onPointer);
    };
  }, [accountOpen, menuOpen, searchOpen]);

  const isPhone = band === 'phone';
  const from = location.pathname + location.search;
  const showSearch = !['/home', '/investigate', '/search'].includes(location.pathname);
  const familyNav = (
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
  );

  return (
    <div className="f-app">
      <a className="f-skip" href="#main">
        Skip to content
      </a>
      <header className="f-nav" ref={header}>
        <div className="f-nav-bar">
          <Lockup />
          {band === 'computer' && familyNav}
          {band !== 'computer' && <div className="f-nav-spacer" />}
          {showSearch &&
            (band === 'computer' ? (
              <HeaderSearch key={location.pathname} band={band} from={from} />
            ) : (
              <button
                ref={searchButton}
                className="f-nav-account-button"
                aria-label="Search records"
                aria-expanded={searchOpen}
                aria-controls={searchOpen ? 'nav-search-row' : undefined}
                onClick={() => {
                  setSearchOpen((value) => !value);
                  setMenuOpen(false);
                  setAccountOpen(false);
                }}
              >
                <SearchIcon />
                {band === 'tablet' && 'Search records'}
              </button>
            ))}
          {!isPhone && (
            <div className="f-nav-account" ref={accountWrap}>
              <button
                ref={accountButton}
                type="button"
                aria-expanded={accountOpen}
                aria-controls="account-menu"
                className="f-nav-account-button"
                onClick={() => {
                  setSearchOpen(false);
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
                  {showAccountEmail && (
                    <div className="f-nav-account-who">
                      <div className="f-label">SIGNED IN AS</div>
                      <div className="f-nav-account-email">{email}</div>
                    </div>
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
                setSearchOpen(false);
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
        {band === 'tablet' && familyNav}
        {showSearch && searchOpen && band !== 'computer' && (
          <HeaderSearch band={band} from={from} />
        )}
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
            <div className="f-nav-rule f-nav-rule-dark" />
            <section aria-label="Account">
              {canEdit && (
                <Link to={hrefFor('reports')} className="f-nav-phone-link">
                  My Reports
                </Link>
              )}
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
            </section>
          </nav>
        )}
      </header>
      {children}
    </div>
  );
}
