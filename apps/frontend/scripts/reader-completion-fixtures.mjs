import { readFile } from 'node:fs/promises';
import { readerMoneyFixtures } from './reader-completion-money.mjs';

// Existing public API snapshots, kept as evidence by the frontend contract tests.
// Fixtures prove client behavior only, never production data or source availability.
export async function readerFixtures(options = {}) {
  const root = new URL('../src/lib/__tests__/fixtures/', import.meta.url);
  const bill = JSON.parse(await readFile(new URL('bill-page-snapshot.json', root), 'utf8'));
  const money = await readerMoneyFixtures(options);
  const legislator = money.profile;
  const billRow = { ...bill, file_type: 'HF', file_number: 719 };
  const page = (data) => ({
    data,
    page: { total: data.length, limit: 250, offset: 0, has_more: false },
  });
  const incoming = JSON.parse(
    await readFile(
      new URL('../../../alethical/api/data/incoming_legislature_95.json', import.meta.url),
      'utf8',
    ),
  );
  const endpoints = new Map([
    ['/api/v1/meta', { data: { data_as_of: '2026-07-14T19:38:30Z' } }],
    ['/api/v1/sessions', page([bill.session])],
    ['/api/v1/policy-areas', page([])],
    ['/api/v1/bills', page([billRow])],
    ['/api/v1/bills/featured', { data: [billRow] }],
    [`/api/v1/bills/${bill.id}`, { data: billRow }],
    [`/api/v1/bills/${bill.id}/votes`, page([])],
    ['/api/v1/legislator-rosters/incoming', { data: { ...incoming, status: 'scheduled' } }],
    [
      '/api/v1/legislator-rosters/past',
      { data: { version: 'aaaaaaaaaaaaaaaa', members: [], total: 0 } },
    ],
    ['/api/v1/legislators', page([legislator])],
    [`/api/v1/legislators/${legislator.slug}`, { data: legislator }],
    [`/api/v1/legislators/${legislator.id}`, { data: legislator }],
    [`/api/v1/legislators/${legislator.id}/bills`, page([billRow])],
    [`/api/v1/legislators/${legislator.slug}/bills`, page([billRow])],
  ]);
  return (pathname, searchParams = new URLSearchParams()) =>
    money.response(pathname, searchParams) ??
    endpoints.get(pathname) ??
    emptyPolicyAdsResponse(pathname);
}

// A record with no running ads and no posted positions or video, which is what most
// bills and profiles have; the real API answers these shapes (policy_ads.py).
function emptyPolicyAdsResponse(pathname) {
  const profile = pathname.match(
    /^\/api\/v1\/profiles\/(legislator|candidate)\/([^/]+)\/(own-content|policy-ads)$/,
  );
  if (profile) {
    const [, kind, encodedId, part] = profile;
    const owner = { kind, id: decodeURIComponent(encodedId) };
    return part === 'own-content'
      ? { data: { profile: owner, positions: [], own_video: null } }
      : { data: { profile: owner, policy_ads: [] } };
  }
  const bill = pathname.match(/^\/api\/v1\/bills\/([^/]+)\/policy-ads$/);
  if (bill)
    return {
      data: {
        bill_key: decodeURIComponent(bill[1]),
        support: [],
        oppose: [],
        written_positions: [],
      },
    };
  return undefined;
}
