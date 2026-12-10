/**
 * Every Alethical.AI address, from Design's system map (IA System map) and route
 * decision D20: the landing page at / for everyone, Alethical.AI Home at /home. The
 * station-file pages sit under Media buys, the collection's name in
 * docs/architecture/alethical-ai-architecture.md §6.
 *
 * A route whose screen is not built yet answers "not found" (BUILT below), and
 * nothing links to it, so an unfinished page is never reachable.
 */
export type RouteName =
  | 'legislators'
  | 'candidates'
  | 'race-watch'
  | 'officers'
  | 'officer'
  | 'vendor-names'
  | 'research-topic'
  | 'investigate'
  | 'research'
  | 'following'
  | 'reports'
  | 'report'
  | 'saved-searches'
  | 'matters'
  | 'matter'
  | 'watchlists'
  | 'watchlist'
  | 'public-copy'
  | 'source-document'
  | 'landing'
  | 'home'
  | 'election-source'
  | 'sign-in'
  | 'investor-access'
  | 'investors'
  | 'auth-return'
  | 'search'
  | 'organization'
  | 'recipients'
  | 'money-connections'
  | 'campaign-money'
  | 'committee'
  | 'payments-under-name'
  | 'payments-name-search'
  | 'money-by-race'
  | 'identities'
  | 'employers'
  | 'employer'
  | 'committee-members'
  | 'lobbying'
  | 'lobbyist'
  | 'principal'
  | 'media-buys'
  | 'station-folder'
  | 'station-file'
  | 'printed-agency-name'
  | 'station'
  | 'check-station-files'
  | 'policy-ads'
  | 'policy-ad-new'
  | 'policy-ad'
  | 'policy-ad-reviews'
  | 'people'
  | 'person'
  | 'candidate'
  | 'legislator'
  | 'legislation'
  | 'bill'
  | 'roll-call';

export type NavSection =
  | 'dashboard'
  | 'research'
  | 'clients'
  | 'watchlists'
  | 'money'
  | 'lobbying'
  | 'people'
  | 'legislation'
  | 'media-buys';

export interface RouteDefinition {
  name: RouteName;
  pattern: string;
  title: string;
  /** The page's own heading where a return link names it differently from the
   * tab title (settled wording row 73). */
  returnName?: string;
  section?: NavSection;
  /** Reachable without signing in. */
  signedOut?: boolean;
}

export const ROUTES: readonly RouteDefinition[] = [
  { name: 'legislators', pattern: '/legislators', title: 'Legislators' },
  { name: 'candidates', pattern: '/candidates', title: 'Candidates' },
  { name: 'race-watch', pattern: '/elections/race-watch', title: 'Race watch' },
  { name: 'officers', pattern: '/money/officers', title: 'Committee officers' },
  {
    name: 'officer',
    pattern: '/money/officers/:id',
    title: 'Committee officer',
  },
  {
    name: 'vendor-names',
    pattern: '/money/vendor-names',
    title: 'Compare vendor names',
  },
  {
    name: 'research-topic',
    pattern: '/research/:topic',
    title: 'Research topic',
  },
  { name: 'investigate', pattern: '/investigate', title: 'Search' },
  { name: 'research', pattern: '/research', title: 'Research' },
  { name: 'following', pattern: '/following', title: 'Following' },
  { name: 'reports', pattern: '/reports', title: 'My reports' },
  { name: 'report', pattern: '/reports/:id', title: 'Report' },
  {
    name: 'saved-searches',
    pattern: '/saved-searches',
    title: 'Saved searches',
  },
  { name: 'matters', pattern: '/clients', title: 'Clients and matters' },
  { name: 'matter', pattern: '/clients/:id', title: 'Client or matter' },
  { name: 'watchlists', pattern: '/watchlists', title: 'Watchlists' },
  { name: 'watchlist', pattern: '/watchlists/:id', title: 'Watchlist' },
  {
    name: 'public-copy',
    pattern: '/media-buys/public-copies/:id',
    title: 'Public copy',
  },
  {
    name: 'source-document',
    pattern: '/research/documents/:id',
    title: 'Original source',
  },
  {
    name: 'landing',
    pattern: '/',
    title: 'Alethical.AI',
    signedOut: true,
  },
  {
    name: 'home',
    section: 'dashboard',
    pattern: '/home',
    title: 'Dashboard',
    returnName: 'Dashboard',
  },
  {
    name: 'investors',
    pattern: '/investors',
    title: 'Alethical.AI for investors',
    signedOut: true,
  },
  {
    name: 'investor-access',
    pattern: '/investor-access',
    title: 'Investor access',
    signedOut: true,
  },
  { name: 'sign-in', pattern: '/sign-in', title: 'Sign in', signedOut: true },
  {
    name: 'auth-return',
    pattern: '/auth/return',
    title: 'Signing in',
    signedOut: true,
  },
  { name: 'search', pattern: '/search', title: 'Search results' },
  {
    name: 'election-source',
    pattern: '/elections/:election/sources/:source',
    title: 'Original source',
    section: 'money',
  },
  {
    name: 'organization',
    pattern: '/organizations/:id',
    title: 'Organization profile',
  },
  {
    name: 'recipients',
    pattern: '/money/recipients',
    title: 'Vendors and payees',
    section: 'money',
  },
  {
    name: 'money-connections',
    pattern: '/money/connections',
    title: 'Money connections',
  },
  {
    name: 'identities',
    pattern: '/money/identities',
    title: 'Confirm identities',
    section: 'money',
  },
  {
    name: 'employers',
    pattern: '/money/employers',
    title: 'Donors by employer',
    section: 'money',
  },
  {
    name: 'employer',
    pattern: '/money/employers/:name',
    title: 'Donors by employer',
    section: 'money',
  },
  {
    name: 'campaign-money',
    pattern: '/money',
    title: 'Campaign finance',
    section: 'money',
  },
  {
    name: 'committee',
    pattern: '/money/committees/:id',
    title: 'Committee',
    section: 'money',
  },
  {
    name: 'payments-under-name',
    pattern: '/money/names/:query',
    title: 'Payments under this name',
    section: 'money',
  },
  {
    name: 'payments-name-search',
    pattern: '/money/names',
    title: 'Payments under this name',
    section: 'money',
  },
  {
    name: 'money-by-race',
    pattern: '/money/races/:id',
    title: 'Money by race',
    section: 'money',
  },
  {
    name: 'committee-members',
    pattern: '/legislature/committees/:id/members',
    title: 'Committee members’ campaign accounts',
    section: 'people',
  },
  {
    name: 'lobbying',
    pattern: '/lobbying',
    title: 'Lobbying',
    section: 'lobbying',
  },
  {
    name: 'lobbyist',
    pattern: '/lobbying/lobbyists/:id',
    title: 'Lobbyist',
    section: 'lobbying',
  },
  {
    name: 'principal',
    pattern: '/lobbying/principals/:id',
    title: 'Principal',
    section: 'lobbying',
  },
  {
    name: 'media-buys',
    pattern: '/media-buys',
    title: 'Media buys',
    section: 'media-buys',
  },
  {
    name: 'station-folder',
    pattern: '/media-buys/folders/:id',
    title: 'TV station folder',
    section: 'media-buys',
  },
  {
    name: 'station-file',
    pattern: '/media-buys/files/:key',
    title: 'TV station file',
    section: 'media-buys',
  },
  {
    name: 'printed-agency-name',
    pattern: '/media-buys/agencies/:name',
    title: 'Printed agency name',
    section: 'media-buys',
  },
  {
    name: 'station',
    pattern: '/media-buys/stations/:id',
    title: 'TV station',
    section: 'media-buys',
  },
  {
    name: 'check-station-files',
    pattern: '/media-buys/check',
    title: 'Check TV station files',
    section: 'media-buys',
  },
  // Policy ad studio (docs/architecture/policy-ads-system-design.md §4.1): the
  // customer's own ad requests. The request form is listed before the request
  // page so `/policy-ads/new` is never read as a request id.
  { name: 'policy-ads', pattern: '/policy-ads', title: 'Policy ad studio' },
  { name: 'policy-ad-new', pattern: '/policy-ads/new', title: 'Request an ad' },
  { name: 'policy-ad', pattern: '/policy-ads/:id', title: 'Policy ad studio' },
  // Alethical admins only; every other account gets Page not found (App.tsx).
  {
    name: 'policy-ad-reviews',
    pattern: '/admin/policy-ads',
    title: 'Policy ad reviews',
  },
  { name: 'people', pattern: '/people', title: 'People', section: 'people' },
  {
    name: 'person',
    pattern: '/people/:id',
    title: 'Person profile',
    section: 'people',
  },
  {
    name: 'candidate',
    pattern: '/candidates/:id',
    title: 'Candidate profile',
    section: 'people',
  },
  {
    name: 'legislator',
    pattern: '/legislators/:id',
    title: 'Legislator profile',
    section: 'people',
  },
  {
    name: 'legislation',
    pattern: '/bills',
    title: 'Legislation',
    section: 'legislation',
  },
  {
    name: 'bill',
    pattern: '/bills/:id',
    title: 'Bill',
    section: 'legislation',
  },
  {
    name: 'roll-call',
    pattern: '/votes/:id',
    title: 'Roll call',
    section: 'legislation',
  },
];

/** The signed-in screens that are built. Every other route answers not found
 * and is never linked to. A screen that exists in the code but has not been
 * aligned with Design's current drawing stays off this list until the pull
 * request that aligns it turns it on. */
export const BUILT: ReadonlySet<RouteName> = new Set<RouteName>([
  'legislators',
  'candidates',
  'race-watch',
  'officers',
  'officer',
  'vendor-names',
  'research-topic',
  'investigate',
  'research',
  'reports',
  'report',
  'following',
  'saved-searches',
  'matters',
  'matter',
  'watchlists',
  'watchlist',
  'public-copy',
  'source-document',

  'landing',
  'home',
  'election-source',
  'sign-in',
  'investor-access',
  'investors',
  'auth-return',
  'search',
  'people',
  'recipients',
  'person',
  'candidate',
  'legislator',
  'campaign-money',
  'committee',
  'committee-members',
  'legislation',
  'bill',
  'roll-call',
  'money-connections',
  'media-buys',
  'station-folder',
  'station-file',
  'printed-agency-name',
  'station',
  'check-station-files',
  'policy-ads',
  'policy-ad-new',
  'policy-ad',
  'policy-ad-reviews',
  'payments-under-name',
  'payments-name-search',
  'money-by-race',
  'lobbying',
  'lobbyist',
  'principal',
  'organization',
  'employers',
  'employer',
]);

export function isBuilt(name: RouteName): boolean {
  return BUILT.has(name);
}

/** Where a listed account lands after signing in: Alethical.AI Home, or the landing
 * page while the signed-in screens are off. */
export function homePath(screens: boolean): string {
  return screens ? '/home' : '/';
}

/**
 * An Alethical.AI address built from its route's own pattern, so no link is written by
 * hand (the build's link check, scripts/check-built-links.mjs, tells a hand-written
 * `/bills/${id}` apart from a link to the public site). Each parameter is encoded.
 */
export function hrefFor(
  name: RouteName,
  params: Record<string, string> = {},
  query: Record<string, string | null | undefined> = {},
): string {
  const route = ROUTES.find((item) => item.name === name);
  if (!route) throw new Error(`No Alethical.AI route named ${name}`);
  const path = route.pattern.replace(/:([a-z]+)/gi, (_, key: string) => {
    const value = params[key];
    if (value === undefined) throw new Error(`${name} needs ${key}`);
    return encodeURIComponent(value);
  });
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== null && value !== undefined && value !== '') search.set(key, value);
  }
  const rest = search.toString();
  return rest ? `${path}?${rest}` : path;
}

export interface RouteMatch {
  route: RouteDefinition;
  params: Record<string, string>;
}

function matches(pattern: string, pathname: string): Record<string, string> | null {
  const expected = pattern.split('/').filter(Boolean);
  const actual = pathname.split('/').filter(Boolean);
  if (expected.length !== actual.length) return null;
  const params: Record<string, string> = {};
  for (let index = 0; index < expected.length; index += 1) {
    const part = expected[index];
    if (part.startsWith(':')) {
      try {
        params[part.slice(1)] = decodeURIComponent(actual[index]);
      } catch {
        return null;
      }
    } else if (part !== actual[index]) {
      return null;
    }
  }
  return params;
}

/** The route an address names, or null for an address Alethical.AI does not have. */
export function matchRoute(pathname: string): RouteMatch | null {
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, '') : pathname;
  for (const route of ROUTES) {
    const params = matches(route.pattern, path);
    if (!params) continue;
    if (route.name === 'station-file' && params.key.startsWith('national-')) {
      return { route: { ...route, title: 'National FCC file' }, params };
    }
    return { route, params };
  }
  return null;
}

/**
 * A safe place to return to after sign-in: a built signed-in Alethical.AI page on
 * this site, never another origin and never a sign-in step. Anything else, and
 * every address while the signed-in screens are off, returns home.
 */
export function safeReturnPath(value: string | null | undefined, screens: boolean): string {
  const home = homePath(screens);
  if (!screens || !value || !value.startsWith('/') || value.startsWith('//')) return home;
  if (value.includes('\\') || /[\t\r\n]/.test(value)) return home;
  const origin = 'https://alethical.ai';
  const url = new URL(value, origin);
  const match = matchRoute(url.pathname);
  if (url.origin !== origin || !match || match.route.signedOut || !isBuilt(match.route.name))
    return home;
  return withoutAuthFields(url);
}

/** Strip sign-in parameters while retaining reader filters and section IDs. */
export function withoutAuthFields(url: URL): string {
  // Section IDs can travel through sign-in. Provider callbacks use parameter
  // fragments instead, which must never enter a query string or return store.
  const section = /^#[a-zA-Z][a-zA-Z0-9_-]*$/.test(url.hash) ? url.hash : '';
  for (const key of [
    'access_token',
    'refresh_token',
    'token_hash',
    'provider_token',
    'provider_refresh_token',
    'code',
    'auth_action',
    'error',
    'error_description',
  ]) {
    if (url.searchParams.has(key)) url.searchParams.delete(key);
  }
  return url.pathname + url.search + section;
}
