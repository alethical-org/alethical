import { describe, expect, it, vi } from 'vitest';

import { mvpItems } from '../ia';
import { NAV_ITEM_HREFS, currentNavItemId, navigateTopNavItem } from '../topNavRoutes';

describe('top navigation routes', () => {
  it.each([
    ['search-bills', ['Bills']],
    ['search-legislators', ['Legislators']],
    ['search-candidates', ['Candidates']],
    ['search-find-my-legislator', ['FindMyLegislator']],
    ['search-campaign-money', ['MoneyLanding']],
    ['read', ['Read']],
    ['about-us', ['AboutUs']],
    ['about-mail-upload', ['MailUpload']],
    ['about-services', ['Services']],
    ['about-contact', ['ContactUs']],
  ] as const)('sends %s through the full app route', (itemId, expectedCall) => {
    const navigate = vi.fn();

    expect(navigateTopNavItem({ navigate }, { id: itemId })).toBe(true);
    expect(navigate).toHaveBeenCalledWith(...expectedCall);
  });

  it('uses the full nested route to Tracked from a child page', () => {
    const rootNavigate = vi.fn();
    const root = { navigate: rootNavigate };
    const child = {
      navigate: vi.fn(),
      getParent: () => root,
    };

    expect(navigateTopNavItem(child, { id: 'track-bills' })).toBe(true);
    expect(rootNavigate).toHaveBeenCalledWith('Tabs', { screen: 'Tracked' });
  });

  it('leaves a roadmap row with no page for its caller to handle', () => {
    const navigate = vi.fn();

    expect(navigateTopNavItem({ navigate }, { id: 'search-laws' })).toBe(false);
    expect(navigate).not.toHaveBeenCalled();
  });
});

// The 2 maps in topNavRoutes.ts have to agree: a row whose click navigates but
// whose link is missing renders as a plain control with no URL, which is the
// defect #764 fixed once already for Find My Legislator.
describe('a nav row that navigates also carries a link', () => {
  it.each([
    'search-bills',
    'search-legislators',
    'search-candidates',
    'search-find-my-legislator',
    'search-campaign-money',
    'read',
    'about-us',
    'about-mail-upload',
    'about-services',
    'about-contact',
    'track-bills',
  ])('%s has an href', (itemId) => {
    expect(NAV_ITEM_HREFS[itemId]).toBeTruthy();
  });
});

// Read from the menu registry itself, so a new live menu row cannot ship as a
// control that neither links nor navigates.
describe('every live menu row links and navigates', () => {
  it.each(
    mvpItems()
      .filter((item) => item.menu !== null)
      .map((item) => item.id),
  )('%s has an href and a route', (itemId) => {
    expect(NAV_ITEM_HREFS[itemId]).toBeTruthy();
    const navigate = vi.fn();
    const child = { navigate, getParent: () => ({ navigate }) };
    expect(navigateTopNavItem(child, { id: itemId })).toBe(true);
  });
});

// Marking the row a reader is on. Nothing in the nav did this until 27 Aug 2026,
// though the bill header, the section rail, the profile tabs and the search
// dropdowns all mark their own current thing.
describe('the nav row that names the page being viewed', () => {
  it('marks Read on the /blog page', () => {
    expect(currentNavItemId('/blog')).toBe('read');
  });

  it('marks the candidate destination', () => {
    expect(currentNavItemId('/candidates')).toBe('search-candidates');
    expect(NAV_ITEM_HREFS['search-candidates']).toBe('/candidates');
  });

  it('marks Services on the public offering', () => {
    expect(currentNavItemId('/services')).toBe('about-services');
    expect(NAV_ITEM_HREFS['about-services']).toBe('/services');
  });

  it('ignores a trailing slash, a query and a fragment', () => {
    expect(currentNavItemId('/blog/')).toBe('read');
    expect(currentNavItemId('/bills?q=water&page=2')).toBe('search-bills');
    expect(currentNavItemId('/money#lanes')).toBe('search-campaign-money');
  });

  it('marks the Campaign finance and lobbying row on /money, and never the Search menu', () => {
    // A dropdown trigger opens a panel and is not a page, so it can never be
    // named here: this returns row ids only, and 'search' is not one.
    expect(currentNavItemId('/money')).toBe('search-campaign-money');
    expect(Object.keys(NAV_ITEM_HREFS)).not.toContain('search');
    expect(Object.keys(NAV_ITEM_HREFS)).not.toContain('about');
  });

  it('marks nothing on a page below a nav row', () => {
    // `aria-current="page"` claims "this link is the page you are on", so a
    // piece's own page is not the /blog page and the home page is no row at all.
    expect(currentNavItemId('/blog/guides/who-has-to-report-their-money')).toBeNull();
    expect(currentNavItemId('/blog/research/the-money-only-goes-one-way')).toBeNull();
    expect(currentNavItemId('/money/committees')).toBeNull();
    expect(currentNavItemId('/')).toBeNull();
  });
});
