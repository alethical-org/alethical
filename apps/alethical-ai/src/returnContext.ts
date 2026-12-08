import { isBuilt, matchRoute, withoutAuthFields } from './routes';
import { topicBySlug } from './investigation/researchTopics';

/**
 * Return context (Design build notes, "Return context"): a link carries the
 * earlier page's own address as `from`, so the next page's return link opens
 * exactly that page, with its tab, year and query, and names it. Nested returns
 * keep at most 3 earlier pages.
 */
const MAX_DEPTH = 3;

/** The earlier page's address, if it is a built signed-in Alethical.AI page. */
export function safeFrom(value: string | null | undefined): string | null {
  if (!value) return null;
  // A copied address may itself contain an earlier page. Apply the same
  // private-return rules at each level before retaining filters or fragments.
  let earlier: string | null = value;
  for (let level = 0; earlier !== null && level <= MAX_DEPTH; level++) {
    if (!earlier.startsWith('/') || earlier.startsWith('//') || /[\\\t\r\n]/.test(earlier))
      return null;
    const url: URL = new URL(earlier, 'https://alethical.ai');
    const match = matchRoute(url.pathname);
    if (!match || match.route.signedOut || !isBuilt(match.route.name)) return null;
    const address = url.pathname + url.search + url.hash;
    if (withoutAuthFields(url) !== address || url.searchParams.getAll('from').length > 1)
      return null;
    earlier = url.searchParams.get('from');
  }
  return earlier === null ? value : null;
}

/** Keep section anchors out of query parsing, including nested return addresses. */
function addressParts(address: string) {
  const hashAt = address.indexOf('#');
  const hash = hashAt < 0 ? '' : address.slice(hashAt);
  const withoutHash = hashAt < 0 ? address : address.slice(0, hashAt);
  const queryAt = withoutHash.indexOf('?');
  return {
    path: queryAt < 0 ? withoutHash : withoutHash.slice(0, queryAt),
    params: new URLSearchParams(queryAt < 0 ? '' : withoutHash.slice(queryAt + 1)),
    hash,
  };
}

function depth(address: string): number {
  let count = 0;
  let current: string | null = address;
  while (current && count <= MAX_DEPTH) {
    current = addressParts(current).params.get('from');
    if (current) count += 1;
  }
  return count;
}

function trimmed(address: string): string {
  if (depth(address) < MAX_DEPTH) return address;
  // Keep the nearest pages and their filters. Only the oldest return falls off
  // the bounded chain; dropping this page's `from` loses its immediate parent.
  function keepNearest(current: string, remaining: number): string {
    const { path, params, hash } = addressParts(current);
    const earlier = params.get('from');
    if (remaining === 0) params.delete('from');
    else if (earlier) params.set('from', keepNearest(earlier, remaining - 1));
    const query = params.toString();
    return `${path}${query ? `?${query}` : ''}${hash}`;
  }
  return keepNearest(address, MAX_DEPTH - 1);
}

/** `href` with the earlier page's address attached as `from`. */
export function withFrom(href: string, from: string | null): string {
  const earlier = safeFrom(from);
  if (!earlier) return href;
  const { path, params, hash } = addressParts(href);
  params.set('from', trimmed(earlier));
  return `${path}?${params.toString()}${hash}`;
}

/** Where this page's return link goes and what it says, or null for none. */
export function returnTarget(search: string): { to: string; name: string } | null {
  return namedReturn(new URLSearchParams(search).get('from'));
}

export function namedReturn(address: string | null): { to: string; name: string } | null {
  const earlier = safeFrom(address);
  if (!earlier) return null;
  const match = matchRoute(earlier.split(/[?#]/, 1)[0]);
  const prior = addressParts(earlier).params;
  if (
    (match?.route.name === 'committee' && prior.get('tab') === 'advertising') ||
    (match?.route.name === 'candidate' && prior.get('adOpen') === 'yes')
  )
    return { to: earlier, name: 'Advertising' };
  if (match?.route.name === 'research') return { to: '/home', name: 'Dashboard' };
  if (match?.route.name === 'research-topic' && match.params.topic === 'vendors') {
    const vendor = prior.get('vendor');
    if (prior.has('verify')) return { to: earlier, name: 'Verify media buy' };
    if (vendor) return { to: earlier, name: vendor };
    if (prior.get('tab') === 'paying-committees') return { to: earlier, name: 'Paying committees' };
  }
  if (match?.route.name === 'research-topic' && Object.hasOwn(topicBySlug, match.params.topic)) {
    return { to: earlier, name: topicBySlug[match.params.topic].name };
  }
  if (match?.route.name === 'campaign-money') {
    const directory = addressParts(earlier).params.get('directory');
    if (directory === 'committees' || directory === 'party')
      return {
        to: earlier,
        name: directory === 'party' ? 'Party units' : 'Committees and funds',
      };
  }
  if (match?.route.name === 'investigate') {
    const question = addressParts(earlier).params.get('q')?.trim();
    if (question) return { to: earlier, name: '“' + question + '”' };
  }
  return match ? { to: earlier, name: match.route.returnName ?? match.route.title } : null;
}
