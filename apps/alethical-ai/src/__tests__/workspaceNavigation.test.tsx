import { act, StrictMode } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { FollowingPage } from '../following/FollowingPage';
import { WorkspacePage } from '../workspace/WorkspacePage';
import { clearSavedScroll, Link, navigate, useLocation } from '../router';
import { ScreenReady, useScreenFocus } from '../routeLoading';
import { clearReadCache } from '../api/read';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const session = vi.hoisted(() => ({
  canUseWorkspace: true,
  userId: 'reader',
  accessToken: 'token',
  apiBaseUrl: 'https://private.example',
}));
vi.mock('../auth/session', () => ({ useResearchSession: () => session }));

let width: number, root: Root, host: HTMLDivElement;
let scroll: ReturnType<typeof vi.fn>;
const changes = new EventTarget();
function resize(pixels: number) {
  width = pixels;
  act(() => changes.dispatchEvent(new Event('change')));
}
beforeEach(() => {
  width = 390;
  session.canUseWorkspace = true;
  clearReadCache();
  clearSavedScroll();
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: query.includes('max-width') ? width < 768 : width >= 1100,
    addEventListener: changes.addEventListener.bind(changes),
    removeEventListener: changes.removeEventListener.bind(changes),
  }));
  // Leave the data pending: navigation belongs to the page even while its sources load.
  vi.stubGlobal(
    'fetch',
    vi.fn(() => new Promise(() => {})),
  );
  scroll = vi.fn();
  vi.stubGlobal('scrollTo', scroll);
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
  vi.unstubAllGlobals();
});

function App() {
  const loc = useLocation();
  const ready = useScreenFocus(loc.pathname);
  return (
    <>
      <header>
        <Link to="/reports">My reports</Link>
        <Link to="/following">Following</Link>
      </header>
      <ScreenReady onReady={ready}>
        {loc.pathname === '/following' ? (
          <FollowingPage />
        ) : loc.pathname === '/saved-searches' ? (
          <WorkspacePage page="saved-searches" />
        ) : loc.pathname === '/reports' ? (
          <WorkspacePage page="reports" />
        ) : loc.pathname.startsWith('/reports/') ? (
          <WorkspacePage page="report" id="first" />
        ) : (
          <main>
            <h1 tabIndex={-1}>Source</h1>
          </main>
        )}
      </ScreenReady>
    </>
  );
}
function visit(address: string) {
  history.replaceState(null, '', address);
  act(() =>
    root.render(
      <StrictMode>
        <App />
      </StrictMode>,
    ),
  );
}
const back = () => host.querySelector<HTMLAnchorElement>('main .f-back');
const rail = () => host.querySelector('main nav[aria-label="Your workspace"]');
async function pop(action: () => void) {
  await act(async () => {
    const popped = new Promise<void>((resolve) =>
      window.addEventListener('popstate', () => resolve(), { once: true }),
    );
    action();
    await popped;
  });
}

describe('workspace navigation', () => {
  it.each([
    ['/following', 'Dashboard', 'Following'],
    ['/saved-searches', 'Dashboard', 'Saved searches'],
    ['/reports', 'Dashboard', 'My reports'],
    ['/reports/first', 'My reports', 'My reports'],
    ['/reports/first?v=2', 'My reports', 'My reports'],
    ['/reports/first?version=2', 'My reports', 'My reports'],
  ])('resizes %s across 767/768 without duplicating navigation', (address, fallback, section) => {
    visit(address);
    expect(back()?.textContent).toBe('Back to ' + fallback);
    expect(rail()).toBeNull();
    for (const w of [768, 1099, 1100]) {
      resize(w);
      expect(back()).toBeNull();
      expect(Array.from(rail()!.querySelectorAll('a'), (a) => a.textContent)).toEqual([
        'Following',
        'Saved searches',
        'My reports',
        'Policy ad studio',
      ]);
      expect(rail()?.querySelector('[aria-current]')?.textContent).toBe(section);
    }
    resize(767);
    expect(back()?.textContent).toBe('Back to ' + fallback);
    expect(rail()).toBeNull();
  });
  it.each([
    ['%2Ffollowing', 'Dashboard'],
    ['https%3A%2F%2Fexample.org', 'Dashboard'],
    ['%2Fsign-in', 'Dashboard'],
    ['%2Fmade-up', 'Dashboard'],
    [encodeURIComponent('/saved-searches?access_token=private'), 'Dashboard'],
    [
      encodeURIComponent('/reports?from=' + encodeURIComponent('/home#access_token=private')),
      'Dashboard',
    ],
    ['%2Fresearch%2Fvendors%3Fyear%3D2024', 'Vendors'],
  ])('validates copied return addresses (%s)', (from, expected) => {
    visit('/following?from=' + from);
    expect(back()?.textContent).toBe('Back to ' + expected);
  });
  it('returns via real browser history to each original location, with its scroll and filters', async () => {
    visit('/saved-searches?year=2024');
    vi.stubGlobal('scrollY', 480);
    act(() => host.querySelector<HTMLAnchorElement>('header a')!.click());
    expect(back()?.textContent).toBe('Back to Saved searches');
    expect(back()?.getAttribute('href')).toBe('/saved-searches?year=2024');
    vi.stubGlobal('scrollY', 220);
    act(() => navigate('/reports/first?v=2'));
    expect(back()?.textContent).toBe('Back to My reports');
    await pop(() => back()!.click());
    expect(location.pathname + location.search).toBe('/reports');
    expect(scroll).toHaveBeenCalledWith(0, 220);
    await pop(() => back()!.click());
    expect(location.pathname + location.search).toBe('/saved-searches?year=2024');
    expect(scroll).toHaveBeenCalledWith(0, 480);
    await pop(() => history.forward());
    expect(location.pathname).toBe('/reports');
    await pop(() => history.forward());
    expect(location.pathname + location.search).toBe('/reports/first?v=2');
  });
  it('skips intervening filter edits on contextual Back and retains the filtered page on browser Back', async () => {
    visit('/research/donors?year=2024');
    act(() => navigate('/following'));
    act(() => navigate('/following?ff=vendors', { preserveFocus: true }));
    expect(back()?.getAttribute('href')).toBe('/research/donors?year=2024');
    act(() => navigate('/reports'));
    await pop(() => history.back());
    expect(location.pathname + location.search).toBe('/following?ff=vendors');
    expect(back()?.textContent).toBe('Back to Donors');
    await pop(() => back()!.click());
    expect(location.pathname + location.search).toBe('/research/donors?year=2024');
  });
  it.each([390, 768])(
    'restores position after an expired list grows at %ipx',
    async (returnWidth) => {
      width = 768;
      let position = 430,
        available = 1000;
      vi.spyOn(window, 'scrollY', 'get').mockImplementation(() => position);
      const height = vi
        .spyOn(document.documentElement, 'scrollHeight', 'get')
        .mockImplementation(() => window.innerHeight + available);
      scroll.mockImplementation((_x, y) => {
        position = Math.min(y, available);
      });
      try {
        visit('/saved-searches');
        act(() => rail()!.querySelector<HTMLAnchorElement>('a[href^="/reports"]')!.click());
        resize(returnWidth);
        available = 0;
        await pop(() => (returnWidth < 768 ? back()!.click() : history.back()));
        expect(position).toBe(0);
        available = 1000;
        await act(async () => {
          host.querySelector('main')!.append(document.createElement('section'));
        });
        expect(position).toBe(430);
      } finally {
        height.mockRestore();
        vi.restoreAllMocks();
      }
    },
  );
  it('keeps the private sidebar and its summary request behind workspace access', () => {
    session.canUseWorkspace = false;
    width = 768;
    visit('/reports/first');
    expect(rail()).toBeNull();
    expect(host.querySelector('main h1')?.textContent).toBe('Private workspace');
    expect(fetch).not.toHaveBeenCalled();
  });
});
