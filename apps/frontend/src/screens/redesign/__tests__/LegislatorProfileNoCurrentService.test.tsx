// @vitest-environment jsdom

import { act, type ReactNode } from 'react';
import { createRoot } from 'react-dom/client';
import { QueryClientProvider } from '@tanstack/react-query';
import { afterEach, describe, expect, it, vi } from 'vitest';

vi.hoisted(() => {
  (globalThis as { __DEV__?: boolean }).__DEV__ = false;
  process.env.EXPO_PUBLIC_API_URL = 'http://records.test';
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
});
vi.mock('../../../providers/AuthProvider', () => ({
  useAuth: () => ({ accessToken: null, user: null, session: null }),
}));
vi.mock('../../../providers/signInModalContext', () => ({
  useSignInModal: () => ({ openSignIn: () => {} }),
}));
// The watchlist writer, which the bill cards' Track buttons ask for. A signed-out
// reader cannot track anything, and tracking says nothing about a person.
vi.mock('../../../providers/trackedBillWriteContext', () => ({
  useTrackedBillWrite: () => ({
    failures: [],
    setTrackedBill: () => {},
    retryFailedWrites: () => {},
  }),
}));
// Drawing only: the chrome's icons, in TypeScript this runner does not compile.
// Nothing here can change a word the page says about a person.
vi.mock('react-native-svg', () => {
  const nothing = () => null;
  return {
    default: nothing,
    Svg: nothing,
    Circle: nothing,
    ClipPath: nothing,
    Defs: nothing,
    Ellipse: nothing,
    G: nothing,
    Line: nothing,
    LinearGradient: nothing,
    Mask: nothing,
    Path: nothing,
    Polygon: nothing,
    Polyline: nothing,
    Rect: nothing,
    Stop: nothing,
    Text: nothing,
  };
});
// Native clipboard, reached through the share popover. It needs an Expo runtime
// this runner has no host for, and copying a link says nothing about a person.
vi.mock('expo-clipboard', () => ({
  setStringAsync: async () => true,
}));
// Which member's page is open. The tab title is written only for the address the
// browser is actually on, so the test drives both together.
const openAddress = vi.hoisted(() => ({
  slug: 'joe-schomacker',
  params: {} as { tab?: string; year?: string; contributionDetails?: string },
}));
vi.mock('@react-navigation/native', () => ({
  useNavigation: () => ({ navigate: () => {}, push: () => {}, setParams: () => {} }),
  useRoute: () => ({
    name: 'Legislator',
    params: { legislatorId: openAddress.slug, ...openAddress.params },
  }),
  useIsFocused: () => true,
}));

// Inspect what the real profile passes to Share without sending anything.
vi.mock('../../../components/billDetail/SharePopover', () => ({
  SharePopover: ({ content }: { content: { url: string } }) => (
    <a data-testid="profile-share-url" href={content.url}>
      Share
    </a>
  ),
}));
vi.mock('../../../components/share/MobileShareSheet', () => ({
  MobileShareSheet: ({ visible, content }: { visible: boolean; content: { url: string } }) =>
    visible ? (
      <a data-testid="profile-share-url" href={content.url}>
        Copy link
      </a>
    ) : null,
}));
vi.mock('../../../components/campaignMoney/CampaignMoneyTabOnDemand', () => ({
  CampaignMoneyTab: () => null,
  prefetchCampaignMoneyTab: async () => undefined,
}));

import { createAppQueryClient } from '../../../lib/appQueryClient';
import { resetSeededPayloadsForTests } from '../../../lib/pageData';
import { LegislatorProfileWebScreen } from '../LegislatorProfileWebScreen';
import { LegislatorProfileMobileScreen } from '../LegislatorProfileMobileScreen';

/** Both layouts, because the guesses were drawn by both (#2061). */
const SCREENS = [
  ['web', LegislatorProfileWebScreen],
  ['mobile', LegislatorProfileMobileScreen],
] as const;

/**
 * What the LOADED page says, read off the page. The served first response for a
 * member with no current service period is already honest; the app then redrew
 * it a second later with an invented chamber, party and district, a committee
 * list the person had left, and a rewritten browser tab (#2061).
 *
 * `curl` cannot see this defect, and neither can a test of the served snapshot.
 * This mounts the real screen against a real detail payload and reads the words
 * on it.
 */

/** A detail payload with no current service period, and 3 left committees. */
const FORMER = {
  id: 'aa000000-0000-0000-0000-000000000001',
  slug: 'joe-schomacker',
  full_name: 'Joe Schomacker',
  current_service: null,
  committees: [
    { name: 'Health Finance and Policy', role: null },
    { name: 'Human Services Finance and Policy', role: 'CO-CHAIR' },
    { name: 'Ways and Means', role: null },
  ],
  stats: { total_bill_count: 41, chief_bill_count: 12, committee_count: 3 },
  service_history: {
    term: 8,
    periods: [{ chamber: 'house', initial_year: 2011, reelection_years: [2012, 2014] }],
  },
  biography: null,
  issue_areas: [],
};

/** The same person, sitting: the paired case, so nothing here can pass by
 *  hiding the seat from everybody. */
const SITTING = {
  ...FORMER,
  slug: 'patty-acomb',
  full_name: 'Patty Acomb',
  current_service: {
    chamber: 'house',
    party: 'DFL',
    district: { code: '45A' },
    email: 'rep.patty.acomb@house.mn.gov',
    phone: '651-296-9934',
    office_address: '509 State Office Building',
    represented_city: 'Minnetonka',
    profile_url: 'https://www.house.mn.gov/members/profile/15544',
    photo_url: null,
  },
};

const SITTING_SENATOR = {
  ...SITTING,
  slug: 'omar-fateh',
  full_name: 'Omar Fateh',
  current_service: {
    ...SITTING.current_service,
    chamber: 'senate',
    party: 'DFL',
    district: { code: '62' },
    profile_url: 'https://www.senate.mn/members/member_bio.php?leg_id=1234',
  },
};

/** Answers the profile read with `detail`; every other read answers empty. */
function serve(detail: unknown) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      const path = new URL(String(url), 'http://records.test').pathname;
      const body = /\/legislators\/[^/]+$/.test(path)
        ? { data: detail }
        : { data: [], meta: { total: 0, limit: 2, offset: 0 } };
      return new Response(JSON.stringify(body), {
        headers: { 'content-type': 'application/json' },
      });
    }),
  );
}

function openProfile(
  Screen: (typeof SCREENS)[number][1],
  slug: string,
  params: typeof openAddress.params = {},
) {
  openAddress.slug = slug;
  openAddress.params = params;
  const search = new URLSearchParams(params).toString();
  window.history.replaceState({}, '', `/legislators/${slug}${search ? `?${search}` : ''}`);
  const host = document.createElement('div');
  document.body.append(host);
  const client = createAppQueryClient();
  act(() => {
    createRoot(host).render(
      (
        <QueryClientProvider client={client}>
          <Screen />
        </QueryClientProvider>
      ) as ReactNode,
    );
  });
  return { host, words: () => host.textContent ?? '' };
}

async function settle() {
  for (let pass = 0; pass < 5; pass += 1) {
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 0));
    });
  }
}

function expectLegislatorProfileLabel(host: HTMLDivElement) {
  const label = host.querySelector<HTMLElement>('[data-testid="page-context-label"]');
  expect(label?.textContent).toBe('Legislator profile');
  expect(getComputedStyle(label!).textTransform).toBe('uppercase');
}

afterEach(() => {
  document.body.innerHTML = '';
  document.title = '';
  resetSeededPayloadsForTests();
  vi.unstubAllGlobals();
});

describe('the loaded profile of a member with no current service period', () => {
  it.each(SCREENS)(
    'shows the archive portrait without a current title on %s',
    async (_name, Screen) => {
      const photo = 'https://www.lrl.mn.gov/legdb/MemberPhotos/ls94/thumbnails/Member_Test.jpg';
      serve({ ...FORMER, last_service_photo_url: photo });
      const page = openProfile(Screen, FORMER.slug);
      await settle();

      expect(page.host.querySelector(`img[src="${photo}"]`)).toBeTruthy();
      expect(page.words()).toContain('Joe Schomacker');
      expect(page.words()).not.toContain('Rep. Joe Schomacker');
      expect(page.words()).not.toContain('District');
    },
  );

  it.each(SCREENS)(
    'says the stored name and none of the 3 facts the record does not hold on %s',
    async (_name, Screen) => {
      serve(FORMER);
      const page = openProfile(Screen, 'joe-schomacker');
      await settle();
      const words = page.words();

      expect(words).toContain('Joe Schomacker');
      expect(words).not.toContain('Sen. Joe Schomacker');
      expect(words).not.toContain('Rep. Joe Schomacker');
      expect(words).not.toContain('Senate');
      expect(words).not.toContain('District');
      expect(words).not.toContain('Unknown');
      expect(words).not.toContain('Democratic-Farmer-Labor');
      expect(words).not.toContain('Republican');
      expect(words).not.toContain('Independent');
      expectLegislatorProfileLabel(page.host);
    },
  );

  it.each(SCREENS)(
    'lists no committee the person has left, and no empty-committee note either on %s',
    async (_name, Screen) => {
      serve(FORMER);
      const page = openProfile(Screen, 'joe-schomacker');
      await settle();
      const words = page.words();

      expect(words).not.toContain('Health Finance and Policy');
      expect(words).not.toContain('Human Services Finance and Policy');
      expect(words).not.toContain('Ways and Means');
      expect(words).not.toContain('CO-CHAIR');
      expect(words).not.toContain('Committees');
      // Saying there are none is itself a claim that the person holds a seat.
      expect(words).not.toContain('No current committee assignments on record');
    },
  );

  it.each(SCREENS)('shows no contact rows on %s', async (_name, Screen) => {
    serve(FORMER);
    const page = openProfile(Screen, 'joe-schomacker');
    await settle();
    const words = page.words();

    expect(words).not.toContain('CAPITOL OFFICE');
    expect(words).not.toContain('PHONE');
    expect(words).not.toContain('LEADERSHIP');
    expect(words).not.toContain('Official');
    // "No contact details are on record yet" is a claim about a member who holds
    // an office, so the whole card goes with the seat.
    expect(words).not.toContain('No contact details are on record yet');
  });

  it.each(SCREENS)(
    'leaves the browser tab title free of an invented chamber or district on %s',
    async (_name, Screen) => {
      serve(FORMER);
      openProfile(Screen, 'joe-schomacker');
      await settle();

      expect(document.title).toBe('Joe Schomacker | Alethical');
    },
  );

  it.each(SCREENS)('still shows what the person did on %s', async (_name, Screen) => {
    serve(FORMER);
    const page = openProfile(Screen, 'joe-schomacker');
    await settle();

    expect(page.words()).toContain('Elected to the House');
    expect(page.words()).toContain('8th');
  });
});

describe('the page of a member who left, and of one not yet seated', () => {
  const PAST = {
    ...FORMER,
    service_history: null,
    committees: null,
    last_service_end: '2026-06-21',
    last_service_source: 'https://www.lrl.mn.gov/legdb/fulldetail?id=12266',
    last_service: { chamber: 'house', district: '21A', party: 'R' },
  };
  const NEW = {
    id: 'aaron-klemz',
    slug: 'aaron-klemz',
    full_name: 'Aaron Klemz',
    incoming_service: {
      chamber: 'house',
      district: '39A',
      party: 'DFL',
      term_start: '2027-01-04',
      record_url: 'https://www.lrl.mn.gov/legdb/fulldetail?id=15676',
    },
  };

  it.each(SCREENS)('names the past seat and puts the ad request last on %s', async (_n, Screen) => {
    serve(PAST);
    const page = openProfile(Screen, PAST.slug);
    await settle();
    const words = page.words();
    for (const text of [
      'House District 21A',
      'Republican',
      'State Representative until June 21, 2026',
      'State Representative, House District 21A',
      'Until June 21, 2026',
      '41 bills authored or co-authored across available sessions',
      'Official service record',
    ])
      expect(words).toContain(text);
    // "Contact" alone is also the page footer's own link, so the card's label is checked.
    expect(words).not.toMatch(/Rep\. Joe|CAPITOL OFFICE|Committees|claim or update/);
    expect(words.indexOf('Request a paid ad')).toBeGreaterThan(words.indexOf('Authored Bills'));
    expect(document.title).toBe('Joe Schomacker | Alethical');
  });

  it.each(SCREENS)('gives a new member 1 card and no tabs on %s', async (_n, Screen) => {
    serve(NEW);
    const page = openProfile(Screen, NEW.slug);
    await settle();
    const words = page.words();
    for (const text of [
      'Aaron Klemz',
      'House District 39A',
      'Democratic-Farmer-Labor',
      'Incoming State Representative',
      'Scheduled to take office January 4, 2027',
      'We don’t have bills, committees or office contact details for Aaron Klemz yet',
      'Official record',
    ])
      expect(words).toContain(text);
    expect(words).not.toMatch(
      /Rep\. Aaron|Campaign money|Authored Bills|paid ad|Ask about|0 bills/,
    );
  });
});

describe('the loaded profile of a sitting member', () => {
  it.each(SCREENS)(
    'keeps Campaign money in the tab bar without repeating a Campaign money card on %s',
    async (layout, Screen) => {
      serve(SITTING);
      const page = openProfile(Screen, 'patty-acomb');
      await settle();
      const words = page.words();

      expect(words.match(/Campaign money/g)).toHaveLength(1);
      expect(words).not.toContain('Open the Campaign money tab');
      expect(words).not.toContain('rather than the Legislature');
      expect(
        getComputedStyle(page.host.querySelector('[data-testid="profile-hero-row"]')!).marginTop,
      ).toBe('14px');
    },
  );

  it.each(SCREENS)(
    'keeps a House member’s honorific, seat, party, committees and contact on %s',
    async (_name, Screen) => {
      serve(SITTING);
      const page = openProfile(Screen, 'patty-acomb');
      await settle();
      const words = page.words();

      expect(words).toContain('Rep. Patty Acomb');
      expect(words).toContain('House District 45A');
      expect(words).toContain('Democratic-Farmer-Labor');
      expect(words).toContain('Committees');
      expect(words).toContain('Health Finance and Policy');
      expect(words).toContain('CO-CHAIR');
      expect(words).toContain('CAPITOL OFFICE');
      expect(words).toContain('509 State Office Building');
      expect(words).toContain('PHONE');
      expect(words).toContain('651-296-9934');
      expect(words).toContain('Official House profile');
      expectLegislatorProfileLabel(page.host);
      expect(document.title).toBe('Rep. Patty Acomb, Minnesota House District 45A | Alethical');
    },
  );

  it.each(SCREENS)(
    'keeps a Senate member’s honorific, seat and party on %s',
    async (_name, Screen) => {
      serve(SITTING_SENATOR);
      const page = openProfile(Screen, 'omar-fateh');
      await settle();
      const words = page.words();

      expect(words).toContain('Sen. Omar Fateh');
      expect(words).toContain('Senate District 62');
      expect(words).toContain('Democratic-Farmer-Labor');
      expect(words).toContain('Official Senate profile');
      expect(document.title).toBe('Sen. Omar Fateh, Minnesota Senate District 62 | Alethical');
    },
  );
});

describe('profile Share preserves the money view', () => {
  it.each(SCREENS)(
    'shares the selected money year and open contribution rows on %s',
    async (layout, Screen) => {
      serve(SITTING);
      const contributionDetails = '19019.2025.0,19019.2025.2';
      const { host } = openProfile(Screen, 'patty-acomb', {
        tab: 'money',
        year: '2025',
        contributionDetails,
      });
      await settle();
      if (layout === 'mobile') {
        act(() => host.querySelector<HTMLElement>('[aria-label="Share this legislator"]')!.click());
      }
      const share = host.querySelector<HTMLAnchorElement>('[data-testid="profile-share-url"]')!;
      expect(share).not.toBeNull();
      const url = new URL(share.href);
      expect(url.pathname).toBe('/legislators/patty-acomb');
      expect([...url.searchParams.keys()].sort()).toEqual(['contributionDetails', 'tab', 'year']);
      expect(url.searchParams.get('tab')).toBe('money');
      expect(url.searchParams.get('year')).toBe('2025');
      expect(url.searchParams.get('contributionDetails')).toBe(contributionDetails);
    },
  );

  it.each(SCREENS)(
    'shares the bare profile from Overview despite retained money choices on %s',
    async (layout, Screen) => {
      serve(SITTING);
      const { host } = openProfile(Screen, 'patty-acomb', {
        year: '2025',
        contributionDetails: '19019.2025.0',
      });
      await settle();
      if (layout === 'mobile') {
        act(() => host.querySelector<HTMLElement>('[aria-label="Share this legislator"]')!.click());
      }
      const share = host.querySelector<HTMLAnchorElement>('[data-testid="profile-share-url"]')!;
      expect(share).not.toBeNull();
      const url = new URL(share.href);
      expect(url.pathname).toBe('/legislators/patty-acomb');
      expect(url.search).toBe('');
      expect(url.hash).toBe('');
    },
  );
});
