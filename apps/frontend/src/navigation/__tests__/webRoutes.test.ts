// Where a typed-in or bookmarked URL actually lands.
//
// Several paths in this app point at screens from the pre-redesign build. They
// still exist in the code, but none of them may render: a visitor who follows an
// old link has to arrive somewhere shipped, not on a page with no nav, no footer
// and no way back. `targetFromPathname` is the single place that decision is
// made, so the redirects below are pinned here rather than left to whoever next
// edits the routing switch.

import { readFileSync } from 'node:fs';
import { join } from 'node:path';

import { describe, expect, it } from 'vitest';

import { IA, NAV_BAR, mobileNavRoadmapLabels, navDropdownItems } from '../ia';
import { PUBLISHED_PIECE_INDEX, type PieceIndexEntry } from '../../lib/researchIndex';
import {
  pathForRoute,
  pathnameFromNavigationState,
  stateFromPathname,
  targetFromPathname,
} from '../webRoutes';

const routeSource = readFileSync(join(__dirname, '..', 'webRoutes.ts'), 'utf8');

describe('private admin addresses', () => {
  it.each(['/admin/metrics', '/admin/site-metrics'])(
    'opens private Site Metrics at %s without incoming search state',
    (path) => {
      expect(targetFromPathname(`${path}?email=private`)).toEqual({ kind: 'siteMetrics' });
      expect(stateFromPathname(path)?.routes[1]).toEqual({ name: 'SiteMetrics' });
    },
  );
  it('gives Operations its own private address and moves the old public address', () => {
    expect(targetFromPathname('/admin/operations?email=private')).toEqual({
      kind: 'adminSiteMetrics',
    });
    expect(pathForRoute({ name: 'AdminSiteMetrics' })).toBe('/admin/operations');
    expect(pathForRoute({ name: 'SiteMetrics' })).toBe('/admin/site-metrics');
    const config = JSON.parse(
      readFileSync(join(__dirname, '../../../../..', 'vercel.json'), 'utf8'),
    );
    expect(config.redirects).toContainEqual({
      source: '/site-metrics',
      destination: '/admin/site-metrics',
      permanent: false,
    });
  });
  it.each([
    '/admin',
    '/admin/',
    '/admin/users',
    '/admin/users?query=person%40example.com&offset=25',
  ])('opens Users from %s without retaining private search parameters', (path) => {
    expect(targetFromPathname(path)).toEqual({ kind: 'adminUsers' });
    expect(stateFromPathname(path)).toEqual({
      routes: [
        {
          name: 'Tabs',
          state: {
            routes: [{ name: 'Home' }, { name: 'Tracked' }, { name: 'Chat' }, { name: 'Account' }],
            index: 0,
          },
        },
        { name: 'AdminUsers' },
      ],
      index: 1,
    });
  });
  it('always writes the canonical private address without search state', () => {
    expect(
      pathForRoute({ name: 'AdminUsers', params: { query: 'person@example.com', offset: 25 } }),
    ).toBe('/admin/users');
  });
  it('does not claim unknown admin pages exist', () => {
    expect(targetFromPathname('/admin/users/example')).toEqual({
      kind: 'notFound',
      path: '/admin/users/example',
    });
  });
});

describe('email choice addresses', () => {
  it('opens comment email choices without placing a private token in route state', () => {
    expect(targetFromPathname('/comment-emails')).toEqual({ kind: 'commentEmails' });
    expect(pathForRoute({ name: 'CommentEmails' })).toBe('/comment-emails');
  });
  it('opens saved preferences at a stable, private page address', () => {
    expect(targetFromPathname('/email-preferences')).toEqual({ kind: 'emailPreferences' });
    expect(pathForRoute({ name: 'EmailPreferences' })).toBe('/email-preferences');
  });
  it('opens the public unsubscribe page without putting its token in route state', () => {
    expect(targetFromPathname('/unsubscribe')).toEqual({ kind: 'unsubscribe' });
    expect(pathForRoute({ name: 'Unsubscribe' })).toBe('/unsubscribe');
  });
});

describe('the shared address reader stays safe for the server build', () => {
  it('does not import the browser navigation package', () => {
    expect(routeSource).not.toMatch(/from ['"]@react-navigation\//);
  });
  it('keeps article-only return-link validation out of the startup program', () => {
    expect(routeSource).not.toContain("from '../lib/articleReturnSafety'");
  });
});

describe('article return addresses', () => {
  const article = '/blog/research/the-money-only-goes-one-way';
  const source = '/blog/sets/how-the-money-works?post=who-has-to-report-their-money';

  it('keeps a published local collection when opening a saved article link', () => {
    expect(targetFromPathname(`${article}?from=${encodeURIComponent(source)}`)).toMatchObject({
      kind: 'research',
      from: source,
    });
    expect(
      pathForRoute({
        name: 'Research',
        params: { slug: 'the-money-only-goes-one-way', returnContext: { href: source } },
      }),
    ).toBe(`${article}?from=${encodeURIComponent(source)}`);
  });

  it.each([
    'https://elsewhere.test/',
    '//elsewhere.test/',
    '/blog/sets/not-published',
    '/blog#next',
    '/blog/research/%',
    '/reading',
    '/reports',
  ])('drops unsafe return address %s', (unsafe) => {
    expect(targetFromPathname(`${article}?from=${encodeURIComponent(unsafe)}`)).toEqual({
      kind: 'research',
      slug: 'the-money-only-goes-one-way',
    });
    expect(
      pathForRoute({
        name: 'Research',
        params: { slug: 'the-money-only-goes-one-way', returnContext: { href: unsafe } },
      }),
    ).toBe(article);
  });
});

describe('old-design URLs land on a shipped page', () => {
  it('sends a standalone vote link to that bill’s Votes tab', () => {
    // The Vote Detail screen was cut before v0 (#38) but its URL kept resolving to
    // it. Every recorded roll call lives on the bill's Votes tab now (#83), so the
    // link still lands on the vote it named — just in the shipped design.
    expect(
      targetFromPathname('/bills/94-2025-SF334/votes/3cacafdb-debc-48b9-b654-0faad04dc716'),
    ).toEqual({ kind: 'bill', billId: '94-2025-SF334', tab: 'votes' });
  });

  it('keeps the bill id readable when the URL escaped it', () => {
    expect(targetFromPathname('/bills/a%20b/votes/v%201')).toEqual({
      kind: 'bill',
      billId: 'a b',
      tab: 'votes',
    });
  });

  it.each([['/account'], ['/chat'], ['/chat/new'], ['/chat/sessions/abc-123']])(
    'sends %s to the home page',
    (path) => {
      expect(targetFromPathname(path)).toEqual({ kind: 'tab', screen: 'Home' });
    },
  );

  it('sends the old search page to the bill list', () => {
    expect(targetFromPathname('/search')).toEqual({ kind: 'bills', params: {} });
  });

  it('carries a bookmarked /search query + filters over to the bill list', () => {
    expect(targetFromPathname('/search?q=education&status=passed')).toEqual({
      kind: 'bills',
      params: { q: 'education', status: 'passed' },
    });
  });

  // Bill tracking ships, so the Track dropdown's live "Bills" row links to the
  // Tracked page; /tracked resolves to it instead of redirecting to Home. A
  // signed-out visitor still lands there and is prompted to sign in.
  it('resolves the tracked page instead of redirecting to Home', () => {
    expect(targetFromPathname('/tracked')).toEqual({ kind: 'tab', screen: 'Tracked' });
  });
});

describe('addresses with no page behind them', () => {
  it.each(['/foo', '/traffic', '/Home', '/BILLS/94-2025-HF719'])(
    'keeps %s out of the home page',
    (path) => {
      expect(targetFromPathname(path)).toEqual({ kind: 'notFound', path });
    },
  );

  it('keeps the mistyped address on the useful missing-page screen', () => {
    expect(stateFromPathname('/made-up/path')).toEqual({
      routes: [
        {
          name: 'Tabs',
          state: {
            routes: [{ name: 'Home' }, { name: 'Tracked' }, { name: 'Chat' }, { name: 'Account' }],
            index: 0,
          },
        },
        { name: 'NotFound', params: { path: '/made-up/path' } },
      ],
      index: 1,
    });
    expect(pathForRoute({ name: 'NotFound', params: { path: '/made-up/path' } })).toBe(
      '/made-up/path',
    );
  });
});

describe('live URLs still resolve to themselves', () => {
  it.each(['incoming', 'past'])('round-trips the %s legislator roster', (roster) => {
    expect(targetFromPathname(`/legislators?roster=${roster}`)).toMatchObject({
      kind: 'legislators',
      params: { roster },
    });
    expect(pathForRoute({ name: 'Legislators', params: { roster } })).toBe(
      `/legislators?roster=${roster}`,
    );
  });

  it('round-trips the 2 private email-link pages without keeping their secrets in navigation', () => {
    expect(
      targetFromPathname('/confirm?token_hash=private-confirmation&type=signup&pending=opaque'),
    ).toEqual({ kind: 'confirmEmail' });
    expect(targetFromPathname('/reset?token_hash=private-reset&type=recovery')).toEqual({
      kind: 'resetPassword',
    });
    expect(pathForRoute({ name: 'ConfirmEmail' })).toBe('/confirm');
    expect(pathForRoute({ name: 'ResetPassword' })).toBe('/reset');
    expect(stateFromPathname('/confirm')).toMatchObject({
      routes: expect.arrayContaining([{ name: 'ConfirmEmail' }]),
    });
    expect(stateFromPathname('/reset')).toMatchObject({
      routes: expect.arrayContaining([{ name: 'ResetPassword' }]),
    });
  });

  it('keeps an answer question and its safe fallback parent through reload or sharing', () => {
    expect(targetFromPathname('/ask?q=Which+bills%3F&legislator=erin-murphy')).toEqual({
      kind: 'ask',
      params: {
        q: 'Which bills?',
        billId: undefined,
        legislatorId: 'erin-murphy',
      },
    });
    expect(
      pathForRoute({
        name: 'Ask',
        params: { q: 'What changed?', billId: '94-2025-HF719', suggestionIndex: 1 },
      }),
    ).toBe('/ask?q=What+changed%3F&bill=94-2025-HF719&suggestion=1');
    expect(targetFromPathname('/ask?q=What+changed%3F&bill=94-2025-HF719&suggestion=1')).toEqual({
      kind: 'ask',
      params: {
        q: 'What changed?',
        billId: '94-2025-HF719',
        legislatorId: undefined,
        suggestionIndex: 1,
      },
    });
  });

  it('leaves a plain bill link alone', () => {
    expect(targetFromPathname('/bills/94-2025-SF334')).toEqual({
      kind: 'bill',
      billId: '94-2025-SF334',
      tab: undefined,
      track: undefined,
    });
  });

  it('carries a tab the visitor asked for', () => {
    expect(targetFromPathname('/bills/94-2025-SF334?tab=text')).toMatchObject({
      kind: 'bill',
      tab: 'text',
    });
  });

  it('keeps a legislator profile plain when no tab is asked for', () => {
    expect(targetFromPathname('/legislators/aisha-gomez')).toMatchObject({
      kind: 'legislator',
      legislatorId: 'aisha-gomez',
      tab: undefined,
      year: undefined,
    });
    expect(
      pathForRoute({ name: 'LegislatorProfile', params: { legislatorId: 'aisha-gomez' } }),
    ).toBe('/legislators/aisha-gomez');
  });

  it('keeps the Money route through the legislator directory', () => {
    expect(targetFromPathname('/legislators?tab=money')).toEqual({
      kind: 'legislators',
      params: { tab: 'money' },
    });
    expect(pathForRoute({ name: 'Legislators', params: { tab: 'money' } })).toBe(
      '/legislators?tab=money',
    );
  });

  it('carries the campaign money tab and its year through reload or sharing', () => {
    // A figure someone sends to somebody else has to arrive showing the year they
    // were looking at (grounded-answers rule 5, #1329).
    expect(targetFromPathname('/legislators/aisha-gomez?tab=money&year=2025')).toMatchObject({
      kind: 'legislator',
      legislatorId: 'aisha-gomez',
      tab: 'money',
      year: '2025',
    });
    expect(
      pathForRoute({
        name: 'LegislatorProfile',
        params: { legislatorId: 'aisha-gomez', tab: 'money', year: '2025' },
      }),
    ).toBe('/legislators/aisha-gomez?tab=money&year=2025');
  });

  it('keeps homepage bill-group filters through reload or sharing', () => {
    expect(targetFromPathname('/bills?status=signed_into_law&sort=action')).toEqual({
      kind: 'bills',
      params: { status: 'signed_into_law', sort: 'action' },
    });
    expect(targetFromPathname('/bills?sort=introduced')).toEqual({
      kind: 'bills',
      params: { sort: 'introduced' },
    });
  });

  it('keeps an Ask Issue handoff through reload or sharing', () => {
    const path = '/bills?issue=Consumer+Protection&sort=action';
    expect(targetFromPathname(path)).toEqual({
      kind: 'bills',
      params: { issue: 'Consumer Protection', sort: 'action' },
    });
    expect(
      pathForRoute({
        name: 'Bills',
        params: { issue: 'Consumer Protection', sort: 'action' },
      }),
    ).toBe(path);
  });

  it('keeps an issue-answer sort through reload or sharing', () => {
    expect(targetFromPathname('/ask?q=housing+bills&sort=action')).toEqual({
      kind: 'ask',
      params: { q: 'housing bills', sort: 'action' },
    });
    expect(pathForRoute({ name: 'Ask', params: { q: 'housing bills', sort: 'action' } })).toBe(
      '/ask?q=housing+bills&sort=action',
    );
  });

  it('resolves the pages that have no redesigned replacement', () => {
    expect(targetFromPathname('/privacy')).toEqual({ kind: 'privacy' });
    expect(targetFromPathname('/site-metrics')).toEqual({ kind: 'siteMetrics' });
    expect(targetFromPathname('/terms')).toEqual({ kind: 'terms' });
    expect(pathForRoute({ name: 'SiteMetrics' })).toBe('/admin/site-metrics');
  });

  it('round-trips the Contact us page through its public URL', () => {
    expect(targetFromPathname('/about/contact')).toEqual({ kind: 'contactUs' });
    expect(pathForRoute({ name: 'ContactUs' })).toBe('/about/contact');
  });

  it('round-trips the public services page without sign-in', () => {
    expect(targetFromPathname('/services')).toEqual({ kind: 'services' });
    expect(pathForRoute({ name: 'Services' })).toBe('/services');
    const state = stateFromPathname('/services');
    expect(state.routes[state.index ?? state.routes.length - 1]).toEqual({ name: 'Services' });
    expect(pathnameFromNavigationState(state)).toBe('/services');
    expect(targetFromPathname('/services/unknown')).toEqual({
      kind: 'notFound',
      path: '/services/unknown',
    });
  });

  it('round-trips the About us page through its public URL', () => {
    expect(targetFromPathname('/about')).toEqual({ kind: 'aboutUs' });
    expect(pathForRoute({ name: 'AboutUs' })).toBe('/about');
  });
});

// The campaign money section is public — no sign-in gate on any of it
// (campaign money IA §01).
describe('campaign money routes', () => {
  it('round-trips the landing through /money', () => {
    expect(targetFromPathname('/money')).toEqual({ kind: 'moneyLanding' });
    expect(pathForRoute({ name: 'MoneyLanding' })).toBe('/money');
  });

  // The /blog page left the money section for the top level (#1698), left
  // /reports on the morning of 27 Aug 2026, when "report" went back to meaning
  // only the document a campaign files with the state, and left /reading that
  // evening for the single word the bar now shows
  // (docs/architecture/published-writing-decisions.md §2.1 and §2.6).
  it('round-trips the /blog page through /blog', () => {
    expect(targetFromPathname('/blog')).toEqual({ kind: 'read' });
    expect(pathForRoute({ name: 'Read' })).toBe('/blog');
  });

  it('opens Short posts and known topics at their own addresses', () => {
    expect(targetFromPathname('/blog/short-posts')).toEqual({ kind: 'shortPosts' });
    expect(targetFromPathname('/blog/topics/campaign-finance')).toEqual({
      kind: 'readTopic',
      topic: 'campaign-finance',
    });
    expect(pathForRoute({ name: 'ShortPosts', params: { page: '2', post: 'example' } })).toBe(
      '/blog/short-posts?page=2&post=example',
    );
    expect(pathForRoute({ name: 'ReadTopic', params: { topic: 'lobbying', page: '1' } })).toBe(
      '/blog/topics/lobbying',
    );
  });

  it('refuses invalid and unavailable Short posts pages', () => {
    for (const path of [
      '/blog/short-posts?page=0',
      '/blog/short-posts?page=02',
      '/blog/short-posts?page=2',
      '/blog/topics/unknown',
      '/blog/topics/lobbying?page=2',
    ]) {
      expect(targetFromPathname(path)).toEqual({ kind: 'notFound', path });
    }
  });

  it('returns to the current page of a Short post when newer posts move it', () => {
    const originalLength = PUBLISHED_PIECE_INDEX.length;
    const posts: PieceIndexEntry[] = Array.from({ length: 7 }, (_, index) => ({
      articleId: `route-test-${index}`,
      format: 'short-post',
      slug: `route-test-${index}`,
      traits: { research: true, guide: false },
      topics: ['lobbying'],
      indexed: true,
      title: `Route test ${index}`,
      publishedOn: '2026-09-25',
      publishedAt: `2026-09-25T12:${String(index).padStart(2, '0')}:00Z`,
      recordsThrough: '2025-12-31',
    }));
    try {
      PUBLISHED_PIECE_INDEX.push(...posts);
      expect(targetFromPathname('/blog/short-posts?page=1&post=route-test-0')).toEqual({
        kind: 'shortPosts',
        page: '2',
        post: 'route-test-0',
      });
    } finally {
      PUBLISHED_PIECE_INDEX.splice(originalLength);
    }
  });

  // An unknown slug is a page that does not exist — NotFound, not an empty shell
  // (grounded-answers.md rule 13; the registry in lib/research.ts holds only
  // pieces that have actually posted).
  it('sends an unpublished research slug to NotFound', () => {
    expect(targetFromPathname('/blog/research/outsider-pattern')).toEqual({
      kind: 'notFound',
      path: '/blog/research/outsider-pattern',
    });
  });

  it('writes a research URL under /blog/research', () => {
    expect(pathForRoute({ name: 'Research', params: { slug: 'outsider-pattern' } })).toBe(
      '/blog/research/outsider-pattern',
    );
  });

  // The posted guide, at the folder its traits put it in
  // (published-writing-decisions.md §2.1).
  it('opens the posted guide under /blog/guides', () => {
    expect(targetFromPathname('/blog/guides/who-has-to-report-their-money')).toEqual({
      kind: 'guide',
      slug: 'who-has-to-report-their-money',
    });
    expect(pathForRoute({ name: 'Guide', params: { slug: 'who-has-to-report-their-money' } })).toBe(
      '/blog/guides/who-has-to-report-their-money',
    );
  });

  // A piece has ONE address. Asking for a real piece under the other folder is an
  // absent page, not a second way in, or the same page would answer on 2
  // addresses and a reader could share the one we do not name as canonical.
  it('refuses a posted piece asked for under the wrong folder', () => {
    expect(targetFromPathname('/blog/research/who-has-to-report-their-money')).toEqual({
      kind: 'notFound',
      path: '/blog/research/who-has-to-report-their-money',
    });
    expect(targetFromPathname('/blog/guides/the-money-only-goes-one-way')).toEqual({
      kind: 'notFound',
      path: '/blog/guides/the-money-only-goes-one-way',
    });
  });

  it('sends an unpublished guide slug to NotFound', () => {
    expect(targetFromPathname('/blog/guides/not-a-guide')).toEqual({
      kind: 'notFound',
      path: '/blog/guides/not-a-guide',
    });
  });

  // A set has its address settled and nothing built behind it
  // (published-writing-decisions.md §2.1), so it is an absent page rather than an
  // empty shell promising one.
  it('does not serve a set address yet', () => {
    expect(targetFromPathname('/blog/sets/where-the-money-comes-from')).toEqual({
      kind: 'notFound',
      path: '/blog/sets/where-the-money-comes-from',
    });
  });

  // All 3 old addresses still land, so a link shared before any of the moves
  // works on any host — the production forwards in vercel.json never see the
  // app, but the dev server and a local static export have none.
  it('lands an old /reading, /reports or /money/reports link on the /blog page', () => {
    expect(targetFromPathname('/reading')).toEqual({ kind: 'read' });
    expect(targetFromPathname('/reports')).toEqual({ kind: 'read' });
    expect(targetFromPathname('/money/reports')).toEqual({ kind: 'read' });
    expect(targetFromPathname('/money/reports/')).toEqual({ kind: 'read' });
    expect(targetFromPathname('/money/reports?utm_source=newsletter')).toEqual({
      kind: 'read',
    });
  });

  it('resolves an old piece link the same way as the new one', () => {
    // Unpublished either way, so all three are the same absent page rather than
    // one 404 and one shell.
    expect(targetFromPathname('/reports/outsider-pattern')).toEqual({
      kind: 'notFound',
      path: '/reports/outsider-pattern',
    });
    expect(targetFromPathname('/money/reports/outsider-pattern')).toEqual({
      kind: 'notFound',
      path: '/money/reports/outsider-pattern',
    });
  });

  // Only research ever answered on the 2 retired REPORT addresses, so honouring a
  // guide's slug there would invent an address it never had.
  it('never answers a guide at a retired piece address', () => {
    for (const path of [
      '/reports/who-has-to-report-their-money',
      '/money/reports/who-has-to-report-their-money',
    ]) {
      expect(targetFromPathname(path)).toEqual({ kind: 'notFound', path });
    }
  });

  // /reading/guides IS different: a guide genuinely answered there from the
  // evening of 27 Aug 2026, so that address keeps opening it.
  it('opens the posted guide at the /reading folder it did answer on', () => {
    expect(targetFromPathname('/reading/guides/who-has-to-report-their-money')).toEqual({
      kind: 'guide',
      slug: 'who-has-to-report-their-money',
    });
  });

  // The one posted piece resolves at all three of its addresses, so a link
  // shared under either old address still opens the piece on a host with no
  // forwards.
  it('opens the posted piece at its new address and at all 3 old ones', () => {
    const slug = 'the-money-only-goes-one-way';
    for (const path of [
      `/blog/research/${slug}`,
      `/reading/research/${slug}`,
      `/reports/${slug}`,
      `/money/reports/${slug}`,
    ]) {
      expect(targetFromPathname(path)).toEqual({ kind: 'research', slug });
    }
  });

  // The retired greyed "Campaign Finance" tracking row pointed here; the old
  // address forwards rather than 404ing.
  it('forwards the old /track/campaign-finance address to the landing', () => {
    expect(targetFromPathname('/track/campaign-finance')).toEqual({ kind: 'moneyLanding' });
  });

  // Phase 3 (#1696). /money/committees used to forward to /money because no list
  // existed; it is the register's own list now, and its state is in the address so
  // a narrowed or scrolled list can be shared (grounded-answers.md rule 5).
  it('opens the committees list at /money/committees rather than forwarding', () => {
    expect(targetFromPathname('/money/committees')).toEqual({
      kind: 'moneyCommitteeList',
      params: {},
    });
    expect(pathForRoute({ name: 'CommitteeList' })).toBe('/money/committees');
  });

  it('round-trips the committees list’s name box, kind filter and numbered page', () => {
    expect(targetFromPathname('/money/committees?q=dfl&kind=party_unit&page=3')).toEqual({
      kind: 'moneyCommitteeList',
      params: { q: 'dfl', kind: 'party_unit', page: '3' },
    });
    expect(
      pathForRoute({
        name: 'CommitteeList',
        params: { q: 'dfl', kind: 'party_unit', page: '3' },
      }),
    ).toBe('/money/committees?q=dfl&kind=party_unit&page=3');
  });

  // Every filer past the first 50 was behind a "Show more" button, which Google
  // states it does not press, so the numbered address is what makes the other
  // 1,553 committee pages walkable (#1812).
  it('gives a chosen seat its own address and keeps the year a reader asked for', () => {
    // The office chip and the name box narrow the directory, so they stay in the
    // query string; the seat is the record, so it is the path (§28.6).
    // Read off the calendar rather than written down: a pinned year would make
    // this test start failing on 1 January for a reason that is not a defect.
    const openingYear = String(new Date().getFullYear());
    const address = pathForRoute({
      name: 'MoneyByRace',
      params: { office: 'House', year: openingYear, group: 'house-12a', q: 'house 12a' },
    });
    // The year the page opens on anyway, so the seat's plain address is enough.
    expect(address).toBe('/money/races/house-12a');
    const older = pathForRoute({
      name: 'MoneyByRace',
      params: { office: 'House', year: '2024', group: 'house-12a' },
    });
    expect(older).toBe('/money/races/house-12a?year=2024');
    expect(targetFromPathname(older)).toEqual({
      kind: 'moneyRaceGroup',
      group: 'house-12a',
      year: '2024',
    });
    expect(pathForRoute({ name: 'MoneyByRace', params: { group: 'house-12a' } })).toBe(
      '/money/races/house-12a',
    );
    expect(targetFromPathname('/money/races/house-12a')).toEqual({
      kind: 'moneyRaceGroup',
      group: 'house-12a',
    });
  });

  it('answers a made-up address under Money by race as a page that does not exist', () => {
    expect(targetFromPathname('/money/races/house-12a/extra')).toEqual({
      kind: 'notFound',
      path: '/money/races/house-12a/extra',
    });
  });

  it('opens Money by race at /money/races and round-trips its office chip', () => {
    expect(targetFromPathname('/money/races')).toEqual({ kind: 'moneyByRace', params: {} });
    expect(pathForRoute({ name: 'MoneyByRace' })).toBe('/money/races');
    expect(targetFromPathname('/money/races?office=Senate&year=2026')).toEqual({
      kind: 'moneyByRace',
      params: { office: 'Senate', year: '2026' },
    });
    expect(pathForRoute({ name: 'MoneyByRace', params: { office: 'Senate', year: '2026' } })).toBe(
      '/money/races?office=Senate&year=2026',
    );
  });

  it('keeps a numbered register page as its own address', () => {
    expect(targetFromPathname('/money/committees?page=12')).toEqual({
      kind: 'moneyCommitteeList',
      params: { page: '12' },
    });
  });

  // A committee's own page still resolves by its trailing number, so the list
  // route may not swallow it.
  it('still opens one committee’s page under the same prefix', () => {
    expect(targetFromPathname('/money/committees/smith-andrew-house-committee-18833')).toEqual({
      kind: 'moneyCommittee',
      slug: 'smith-andrew-house-committee-18833',
      tab: undefined,
      year: undefined,
      category: undefined,
      sort: undefined,
    });
  });

  it('round-trips a committee donor category and sort for shared links and Back', () => {
    const url =
      '/money/committees/mn-dfl-state-central-committee-20003?year=2025&category=committees&sort=smallest';
    const active = stateFromPathname(url).routes.at(-1)!;
    expect(active).toMatchObject({
      name: 'CommitteeMoney',
      params: { category: 'committees', sort: 'smallest', year: '2025' },
    });
    expect(
      pathForRoute({ name: 'CommitteeMoney', params: active.params as Record<string, unknown> }),
    ).toBe(url);
  });

  it('omits ordinary donor defaults but retains an explicit Individuals choice on legacy spent', () => {
    const params = {
      slug: 'example-20003',
      year: '2025',
      category: 'individuals',
      sort: 'largest',
    };
    expect(pathForRoute({ name: 'CommitteeMoney', params })).toBe(
      '/money/committees/example-20003?year=2025',
    );
    const legacy = pathForRoute({ name: 'CommitteeMoney', params: { ...params, tab: 'spent' } });
    expect(legacy).toBe('/money/committees/example-20003?tab=spent&year=2025&category=individuals');
    expect(stateFromPathname(legacy).routes.at(-1)).toMatchObject({
      params: { tab: 'spent', category: 'individuals' },
    });
  });

  it('keeps donor-browser choices separate from the standalone payments address', () => {
    const url =
      '/money/committees/example-20003/payments?tab=spent&year=2025&category=committees&sort=smallest';
    expect(targetFromPathname(url)).toEqual({
      kind: 'moneyCommitteePayments',
      slug: 'example-20003',
      tab: 'spent',
      year: '2025',
    });
    expect(
      pathForRoute({
        name: 'CommitteePayments',
        params: {
          slug: 'example-20003',
          tab: 'spent',
          year: '2025',
          category: 'committees',
          sort: 'smallest',
        },
      }),
    ).toBe('/money/committees/example-20003/payments?tab=spent&year=2025');
  });

  it('round-trips a search through /money/search', () => {
    expect(targetFromPathname('/money/search?q=smith')).toEqual({
      kind: 'moneySearch',
      params: { q: 'smith' },
    });
    expect(pathForRoute({ name: 'MoneySearch', params: { q: 'smith' } })).toBe(
      '/money/search?q=smith',
    );
  });

  // An address with no query is the page's own "type a name" state, so the field
  // on it still has somewhere to live rather than bouncing to the landing.
  it('keeps /money/search with no query on the search page', () => {
    expect(targetFromPathname('/money/search')).toEqual({ kind: 'moneySearch', params: {} });
    expect(pathForRoute({ name: 'MoneySearch' })).toBe('/money/search');
  });

  it('escapes a typed name in the address rather than breaking the link', () => {
    expect(pathForRoute({ name: 'MoneySearch', params: { q: 'smith & co' } })).toBe(
      '/money/search?q=smith%20%26%20co',
    );
  });

  // Both halves of the state ride in the address, so a name a reader opened is a
  // link they can send (grounded-answers.md rule 5).
  it('round-trips a name and its role through /money/payments', () => {
    expect(targetFromPathname('/money/payments?name=Facebook&role=vendor')).toEqual({
      kind: 'paymentsUnderName',
      name: 'Facebook',
      role: 'vendor',
    });
    expect(
      pathForRoute({ name: 'PaymentsUnderName', params: { name: 'Facebook', role: 'vendor' } }),
    ).toBe('/money/payments?name=Facebook&role=vendor');
  });

  it('keeps the original search query through a payment link and a reload', () => {
    const params = { name: 'Smith, Alex & Co', role: 'contributor', q: 'smith & co' };
    const path = pathForRoute({ name: 'PaymentsUnderName', params });
    expect(targetFromPathname(path)).toEqual({ kind: 'paymentsUnderName', ...params });
    expect(stateFromPathname(path)?.routes[1]).toEqual({ name: 'PaymentsUnderName', params });
    expect(
      pathForRoute({
        name: 'PaymentsUnderName',
        params: stateFromPathname(path)!.routes[1].params as Record<string, unknown>,
      }),
    ).toBe(path);
  });

  // Filed names really carry these characters: "AT&T", "Heat & Frost Insulators
  // Local #34" and "EveryAction Inc d/b/a NGP VAN" are all in the live release. An
  // ampersand would split the query, a hash would cut the address short, and a
  // slash in a path segment is a character hosts and proxies may normalise before
  // we ever see it — which is why the name is a query parameter.
  it('carries a name holding an ampersand, a hash and a slash, both ways', () => {
    const awkward = 'Heat & Frost Insulators Local #34 d/b/a Local 34';
    const path = pathForRoute({
      name: 'PaymentsUnderName',
      params: { name: awkward, role: 'contributor' },
    });
    expect(path).toBe(
      '/money/payments?name=Heat+%26+Frost+Insulators+Local+%2334+d%2Fb%2Fa+Local+34&role=contributor',
    );
    expect(targetFromPathname(path)).toEqual({
      kind: 'paymentsUnderName',
      name: awkward,
      role: 'contributor',
    });
  });

  // A page about a question we did not ask does not exist. `employer` is the
  // server's 4th role and is deliberately among the ones that do not resolve.
  it('sends a missing name or an unserved role to NotFound', () => {
    expect(targetFromPathname('/money/payments')).toEqual({
      kind: 'notFound',
      path: '/money/payments',
    });
    expect(targetFromPathname('/money/payments?name=Facebook')).toEqual({
      kind: 'notFound',
      path: '/money/payments?name=Facebook',
    });
    expect(targetFromPathname('/money/payments?name=Facebook&role=employer').kind).toBe('notFound');
    expect(targetFromPathname('/money/payments?name=Facebook&role=landlord').kind).toBe('notFound');
  });
});

describe('shared top navigation', () => {
  // Yours left the bar for the account menu (#1698). Both auth states carry the
  // same 3 entries: Money, Search and More (LIVE Nav drawing, 8 Dec 2026).
  it('offers Money, Search and More without an active Ask entry', () => {
    expect(NAV_BAR.map((entry) => (entry.kind === 'menu' ? entry.key : entry.item.id))).toEqual([
      'search-campaign-money',
      'search',
      'about',
    ]);
    expect(
      NAV_BAR.map((entry) => (entry.kind === 'menu' ? entry.label : entry.item.label)),
    ).toEqual(['Money', 'Search', 'More']);
  });

  it('keeps no Yours group in the bar', () => {
    expect(NAV_BAR.map((entry) => (entry.kind === 'menu' ? entry.key : null))).not.toContain(
      'track',
    );
  });
});

// Research & reports is the editorial collection at /blog. It is the first row
// in More, not a bar item, and nothing else in the registry hangs off /blog.
describe('Research & reports in More', () => {
  it('is the first More row and links to /blog', () => {
    const read = IA.find((item) => item.id === 'read');
    expect(read?.label).toBe('Research & reports');
    expect(read?.path).toBe('/blog');
    expect(read?.menu).toBe('about');
    expect(read?.isNew).toBeUndefined();
    expect(read?.authGated).toBe(false);
    expect(navDropdownItems('about').live.map((item) => item.id)).toEqual([
      'read',
      'about-mail-upload',
      'about-services',
      'about-us',
      'about-contact',
    ]);
    expect(IA.filter((item) => item.id !== 'read' && item.path.startsWith('/blog'))).toEqual([]);
  });

  it('leaves Money as the bar’s only direct destination', () => {
    expect(NAV_BAR.filter((entry) => entry.kind === 'link')).toHaveLength(1);
  });
});

// Find My Legislator writes its own URL into the address bar, so that URL has to
// read back as the same screen — reloading, bookmarking or sharing it used to
// dump the visitor on Home instead (#764). The URL names the matched districts
// and nothing else: a street address in it would land in browser history, in a
// copied link and in the host's request log. The typed text and result stay in
// the tab's own memory (grounded-answers.md rule 5 still holds for the districts).
describe('Find My Legislator round-trips through its URL', () => {
  it('resolves its own path instead of redirecting to Home', () => {
    expect(targetFromPathname('/find-my-legislator')).toEqual({ kind: 'findMyLegislator' });
  });

  it('carries the matched House and Senate districts', () => {
    expect(targetFromPathname('/find-my-legislator?house=64A&senate=64')).toEqual({
      kind: 'findMyLegislator',
      house: '64A',
      senate: '64',
    });
  });

  it('writes back the same URL it reads', () => {
    const path = pathForRoute({
      name: 'FindMyLegislator',
      params: { house: '64A', senate: '64' },
    });
    expect(path).toBe('/find-my-legislator?house=64A&senate=64');
    expect(targetFromPathname(path)).toEqual({
      kind: 'findMyLegislator',
      house: '64A',
      senate: '64',
    });
  });

  it('leaves the districts out when there are none to carry', () => {
    expect(pathForRoute({ name: 'FindMyLegislator' })).toBe('/find-my-legislator');
  });

  it('ignores districts that do not exist or do not nest', () => {
    for (const query of [
      'house=64A&senate=10',
      'house=68A&senate=68',
      'house=64C&senate=64',
      'house=64A',
      'senate=64',
    ]) {
      expect(targetFromPathname(`/find-my-legislator?${query}`)).toEqual({
        kind: 'findMyLegislator',
      });
    }
    expect(pathForRoute({ name: 'FindMyLegislator', params: { house: '64A', senate: '10' } })).toBe(
      '/find-my-legislator',
    );
  });

  it('never puts a street address, typed text, precise point or permission result in the URL', () => {
    expect(
      pathForRoute({
        name: 'FindMyLegislator',
        params: {
          address: ' 350 S 5th St ',
          house: '64A',
          senate: '64',
          coordinate: { latitude: 44.97683, longitude: -93.26579 },
          lookupAddress: true,
          locationFailure: 'permission-denied',
        },
      }),
    ).toBe('/find-my-legislator?house=64A&senate=64');
    expect(pathForRoute({ name: 'FindMyLegislator', params: { address: '350 S 5th St' } })).toBe(
      '/find-my-legislator',
    );
  });

  it('reads an old ?address= link once and writes it back without the address', () => {
    const old = '/find-my-legislator?address=350%20S%205th%20St%2C%20Minneapolis%2C%20MN';
    expect(targetFromPathname(old)).toEqual({
      kind: 'findMyLegislator',
      address: '350 S 5th St, Minneapolis, MN',
    });
    expect(pathnameFromNavigationState(stateFromPathname(old))).toBe('/find-my-legislator');
  });

  // The nav used to grey it out as "on the roadmap" while the desktop rail sent
  // people straight to it — the product saying two different things about the
  // same screen (#764). Now it is a live Search row.
  it('is offered as a live Search row, not a greyed roadmap pill', () => {
    const { live, roadmap } = navDropdownItems('search');
    expect(live.map((item) => item.id)).toContain('search-find-my-legislator');
    expect(roadmap.map((item) => item.id)).not.toContain('search-find-my-legislator');
  });

  // Districts are drawn below city level and the lookup's geocoder only matches a
  // house number + street, so nothing user-facing may offer a city or an "area"
  // (grounded-answers.md rule 2, never advertise what you can't answer).
  it('does not offer a city or an area it cannot look up', () => {
    const item = IA.find((entry) => entry.id === 'search-find-my-legislator');
    expect(item?.description).toBe('Enter your street address to see who represents you');
    // The exact string above is the copy; these are the invariant it has to keep,
    // so a future rewrite that quietly widens the promise fails here rather than
    // passing because someone updated the expected string to match.
    expect(item?.description?.toLowerCase()).toContain('street address');
    for (const tooWide of ['city', 'zip', 'area', 'town', 'neighborhood']) {
      expect(item?.description?.toLowerCase()).not.toContain(tooWide);
    }
  });
});

// Free-form "Ask AI" is a roadmap capability, not the shipped grounded Ask, so it
// rides in the Search dropdown's greyed "ON THE ROADMAP" row, last. News moved
// into this group from the old Track menu (campaign money IA, Aug 2026).
describe('Search dropdown roadmap row', () => {
  it('reads Claimed profiles, News, then Ask AI', () => {
    const { roadmap } = navDropdownItems('search');
    expect(roadmap.map((item) => item.label)).toEqual(['Claimed profiles', 'News', 'Ask AI']);
  });

  it('keeps Ask AI a greyed roadmap pill, never a live row', () => {
    const { live } = navDropdownItems('search');
    expect(live.map((item) => item.id)).not.toContain('search-ask-ai');
  });
});

// Money is the bar's own public link with no NEW chip; Search holds the 4
// lookups in the LIVE Nav drawing's order.
describe('top-level Money destination', () => {
  it('orders Search as Find candidates, Legislators, Find my legislators, Bills and votes', () => {
    const { live } = navDropdownItems('search');
    expect(live.map((item) => item.id)).toEqual([
      'search-candidates',
      'search-legislators',
      'search-find-my-legislator',
      'search-bills',
    ]);
  });

  it('is public without a NEW badge', () => {
    const item = IA.find((entry) => entry.id === 'search-campaign-money');
    expect(item?.authGated).toBe(false);
    expect(item?.path).toBe('/money');
    expect(item?.label).toBe('Money');
    expect(item?.menu).toBeNull();
    expect(item?.isNew).toBeUndefined();
  });

  it('keeps money search reachable after lobbying is released', () => {
    expect(targetFromPathname('/money').kind).toBe('moneyLanding');
    expect(targetFromPathname('/money/lobbying')).toEqual({ kind: 'lobbyingLanding' });
  });
});

// Bill tracking ships, and since #1698 its row lives in the account menu behind
// the avatar rather than in a "Yours" group in the bar.
describe('tracking is behind the avatar, not in the bar', () => {
  // The row moved into the account menu (#1698). Its registry entry stays, so
  // the page keeps its declared path and the tracking roadmap is still recorded.
  it('still declares the tracked-bills row and its page', () => {
    const item = IA.find((entry) => entry.id === 'track-bills');
    expect(item?.availability).toBe('mvp');
    expect(item?.authGated).toBe(true);
  });

  // The registry path is decorative for this row: the real address comes from
  // the router, and the tracked page has always answered on /tracked.
  it('sends the account menu row to the tracked page', () => {
    expect(targetFromPathname('/tracked')).toEqual({ kind: 'tab', screen: 'Tracked' });
  });
});

describe('Mobile menu roadmap row', () => {
  // "More Tracking" was calculated from whatever the Yours menu still had on its
  // roadmap. With that menu gone from the bar the chip pointed at a group a
  // reader could no longer open, so it goes (#1698).
  it('shows the remaining planned work, with Ask AI last', () => {
    expect(mobileNavRoadmapLabels()).toEqual(['Claimed profiles', 'News', 'Ask AI']);
  });

  it('offers no More Tracking chip', () => {
    expect(mobileNavRoadmapLabels()).not.toContain('More Tracking');
  });
});

describe('lobbying addresses', () => {
  it.each([
    '/money/lobbying/principals?q=abc&page=2&year=2025&sort=spending_desc',
    '/money/lobbying/principals/abc-545?year=2025',
    '/money/lobbying/lobbyists?q=Ann&page=2&year=2025&sort=donations_desc',
    '/money/lobbying/lobbyists/anderson-chas-3337?year=2025',
  ])('preserves donation choices at %s', (path) => {
    const state = stateFromPathname(path);
    expect(pathForRoute(state!.routes[1] as Parameters<typeof pathForRoute>[0])).toBe(path);
  });

  it.each([
    ['/money/lobbying', 'LobbyingLanding'],
    ['/money/lobbying/principals', 'LobbyingPrincipals'],
    ['/money/lobbying/lobbyists', 'LobbyingLobbyists'],
    ['/money/lobbying/principals/a-different-name-2263', 'LobbyingPrincipal'],
    ['/money/lobbying/lobbyists/a-different-name-141', 'LobbyingLobbyist'],
  ])('opens %s directly and keeps its address', (path, name) => {
    const state = stateFromPathname(path);
    expect(state?.routes[1]?.name).toBe(name);
    expect(pathForRoute(state!.routes[1] as Parameters<typeof pathForRoute>[0])).toBe(path);
  });
  it.each(['principals', 'lobbyists'])('retains %s name and numbered page', (kind) => {
    const path = `/money/lobbying/${kind}?q=Mary+Ann&page=2`;
    const state = stateFromPathname(path);
    expect(state?.routes[1]?.params).toEqual({ q: 'Mary Ann', page: '2' });
    expect(pathForRoute(state!.routes[1] as Parameters<typeof pathForRoute>[0])).toBe(path);
  });
  it.each([
    '/money/lobbying/unknown',
    '/money/lobbying/principals/no-number',
    '/money/lobbying/lobbyists/name-141/extra',
  ])('rejects %s', (path) => {
    expect(targetFromPathname(path).kind).toBe('notFound');
  });
});

describe('lobbying search address', () => {
  it('retains an encoded submitted name on direct load and navigation', () => {
    const path = pathForRoute({ name: 'LobbyingLanding', params: { q: 'Smith & Co' } });
    expect(path).toBe('/money/lobbying?q=Smith+%26+Co');
    expect(targetFromPathname(path)).toEqual({
      kind: 'lobbyingLanding',
      params: { q: 'Smith & Co' },
    });
  });
});

describe('article correction contact navigation', () => {
  it('round-trips the known hosting purpose and discards arbitrary content', () => {
    const path = pathForRoute({ name: 'ContactUs', params: { purpose: 'host-debate' } });
    expect(path).toBe('/about/contact?purpose=host-debate');
    expect(
      stateFromPathname(`${path}&email=private@example.test&message=Injected&send=true`)?.routes[1],
    ).toEqual({ name: 'ContactUs', params: { purpose: 'host-debate' } });
    expect(targetFromPathname('/about/contact?purpose=unknown&subject=Injected')).toEqual({
      kind: 'contactUs',
    });
    expect(
      pathForRoute({
        name: 'ContactUs',
        params: { purpose: 'unknown', email: 'private@example.test' },
      }),
    ).toBe('/about/contact');
  });
  it('round-trips an encoded identity and ignores arbitrary content and submission parameters', () => {
    const article = 'known-article & identity';
    const path = pathForRoute({ name: 'ContactUs', params: { article } });
    expect(path).toBe('/about/contact?article=known-article%20%26%20identity');
    expect(targetFromPathname(path)).toEqual({ kind: 'contactUs', article });
    expect(
      stateFromPathname(`${path}&title=Fake&url=https://evil.example&message=Injected&send=true`)
        ?.routes[1],
    ).toEqual({ name: 'ContactUs', params: { article } });
    expect(
      targetFromPathname('/about/contact?title=Fake&url=https://evil.example&send=true'),
    ).toEqual({ kind: 'contactUs' });
    expect(pathForRoute({ name: 'ContactUs', params: { article: '', title: 'Fake' } })).toBe(
      '/about/contact',
    );
  });
});

describe('Blog rename preserves old public links', () => {
  it.each([
    ['/read', '/blog'],
    ['/read/research/the-money-only-goes-one-way', '/blog/research/the-money-only-goes-one-way'],
    ['/read/guides/what-the-records-name', '/blog/guides/what-the-records-name'],
    ['/read/sets/how-the-money-works', '/blog/sets/how-the-money-works'],
    ['/read/short-posts', '/blog/short-posts'],
    ['/read/topics/campaign-finance', '/blog/topics/campaign-finance'],
  ])('opens %s as the same page as %s', (oldPath, currentPath) => {
    expect(targetFromPathname(oldPath)).toEqual(targetFromPathname(currentPath));
    expect(stateFromPathname(oldPath)).toEqual(stateFromPathname(currentPath));
  });
  it('keeps an old article return address on the matching Blog collection', () => {
    expect(
      targetFromPathname('/read/guides/what-the-records-name?from=%2Fread%2Fguides'),
    ).toMatchObject({
      kind: 'guide',
      from: '/blog/guides',
    });
  });
  it('forwards Read and earlier addresses directly to Blog permanently', () => {
    const config = JSON.parse(
      readFileSync(join(__dirname, '../../../../..', 'vercel.json'), 'utf8'),
    );
    expect(config.redirects).toContainEqual({
      source: '/read',
      destination: '/blog',
      permanent: true,
    });
    expect(config.redirects).toContainEqual({
      source: '/read/:path*',
      destination: '/blog/:path*',
      permanent: true,
    });
    for (const redirect of config.redirects.filter((item: { source: string }) =>
      ['/reports', '/money/reports', '/reading'].some(
        (prefix) => item.source === prefix || item.source.startsWith(prefix + '/'),
      ),
    )) {
      expect(redirect.destination).toMatch(/^\/blog(?:\/|$)/);
      expect(redirect.permanent).toBe(true);
    }
  });
  it('does not claim unknown retired Read addresses exist', () => {
    expect(targetFromPathname('/read/topics/no-such-topic').kind).toBe('notFound');
    expect(targetFromPathname('/readers').kind).toBe('notFound');
  });
});

it('opens the private mail demo without a login route or invitation in route state', () => {
  expect(targetFromPathname('/mail-upload?invite=private')).toEqual({ kind: 'mailUpload' });
  expect(pathForRoute({ name: 'MailUpload' })).toBe('/mail-upload');
  const state = stateFromPathname('/mail-upload?invite=private');
  expect(state.routes.at(-1)).toEqual({ name: 'MailUpload' });
  expect(JSON.stringify(state)).not.toContain('private');
});
