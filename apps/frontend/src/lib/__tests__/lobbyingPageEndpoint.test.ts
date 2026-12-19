import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import legacy from '../../data/__tests__/fixtures/lobbying-live.json';
const live = {
  ...legacy,
  lobbyists_page_2: { ...legacy.lobbyists_page_2, scope: 'filing', sort: 'documented' },
  principals_page_2: { ...legacy.principals_page_2, scope: 'all', sort: 'name' },
};
import { escapeHtml } from '../share';

const shell = vi.hoisted(() => vi.fn());
vi.mock('node:fs/promises', () => ({ readFile: shell }));
const SHELL =
  '<html><head><!--alethical:page-head--><title>Alethical</title><!--/alethical:page-head--></head><body><div id="root"><!--alethical:page-snapshot--><!--/alethical:page-snapshot--></div><!--alethical:page-data--><!--/alethical:page-data--><script src="/app.js"></script></body></html>';
let handler: typeof import('../../../../../api/page').default;
beforeEach(async () => {
  vi.resetModules();
  shell.mockResolvedValue(SHELL);
  handler = (await import('../../../../../api/page')).default;
});
afterEach(() => vi.unstubAllGlobals());

async function serve(query: Record<string, string>) {
  const headers = new Map<string, string>();
  let body = '';
  let status = 0;
  const response = {
    setHeader: (key: string, value: string) => {
      headers.set(key, value);
    },
    status: (code: number) => {
      status = code;
      return response;
    },
    send: (value: string) => {
      body = value;
    },
  };
  await handler({ query }, response);
  return { headers, body, status };
}
function answer(data: unknown) {
  const fetcher = vi.fn(
    async (_url: string) =>
      new Response(JSON.stringify({ data }), { headers: { 'content-type': 'application/json' } }),
  );
  vi.stubGlobal('fetch', fetcher);
  return fetcher;
}
function seeds(body: string): { key: unknown[]; payload: unknown }[] {
  const json = body.match(
    /<script type="application\/json" id="alethical-page-data">([\s\S]*?)<\/script>/,
  )?.[1];
  return json ? JSON.parse(json) : [];
}
function snapshot(body: string) {
  return (
    body.split('<!--alethical:page-snapshot-->')[1]?.split('<!--/alethical:page-snapshot-->')[0] ??
    ''
  );
}
const destinations: {
  path: string;
  api: string;
  data: Record<string, unknown>;
  key: unknown[];
  title: string;
  query: Record<string, string>;
}[] = [
  {
    path: '/money/lobbying',
    api: '/lobbying/summary',
    data: live.summary,
    key: ['lobbying-summary'],
    title: 'Lobbying in Minnesota | Alethical',
    query: {},
  },
  {
    path: '/money/lobbying/principals',
    api: '/lobbying/principals?limit=50&offset=50&scope=all&sort=name',
    data: live.principals_page_2,
    key: ['lobbying-principals', '', 2, null, 'name'],
    title: 'Principals — page 2 — Minnesota lobbying | Alethical',
    query: { page: '2' },
  },
  {
    path: '/money/lobbying/lobbyists',
    api: '/lobbying/lobbyists?limit=50&offset=50&sort=documented&scope=filing',
    data: live.lobbyists_page_2,
    key: ['lobbying-lobbyists', '', 2, null, 'documented'],
    title: 'Lobbyists — page 2 — Minnesota lobbying | Alethical',
    query: { page: '2' },
  },
  {
    path: '/money/lobbying/principals/american-express-2263',
    api: '/lobbying/principals/2263',
    data: live.principal,
    key: ['lobbying-principal', '2263'],
    title: 'American Express — Minnesota lobbying principal | Alethical',
    query: {},
  },
  {
    path: '/money/lobbying/lobbyists/unlisted-999999999',
    api: '/lobbying/lobbyists/999999999?scope=filing',
    data: live.absent,
    key: ['lobbying-lobbyist', '999999999'],
    title: 'Registration 999999999 — Minnesota lobbyist | Alethical',
    query: {},
  },
];

describe('every lobbying address works before the app loads', () => {
  it.each(['principals', 'lobbyists'] as const)(
    'never seeds previous single-year %s results as all years',
    async (kind) => {
      answer(kind === 'principals' ? legacy.principals_page_2 : legacy.lobbyists_page_2);
      const result = await serve({ path: `/money/lobbying/${kind}`, page: '2' });
      expect(result.status).toBe(503);
      expect(result.headers.get('Cache-Control')).toBe('no-store');
      expect(seeds(result.body)).toEqual([]);
    },
  );

  it.each([
    ['/money/lobbying/lobbyists', live.lobbyists_page_2],
    ['/money/lobbying/principals', live.principals_page_2],
    ['/money/lobbying/lobbyists/kozak-andrew-141', live.kozak],
    ['/money/lobbying/principals/american-express-2263', live.principal],
  ] as const)(
    'explains unsupported filing periods before hydration at %s',
    async (path, payload) => {
      const fetcher = answer('offset' in payload ? { ...payload, offset: 0 } : payload);
      const result = await serve({ path, year: '1999' });
      expect(result.status).toBe(200);
      expect(snapshot(result.body)).toContain('1999 is unavailable. Showing All years.');
      expect(fetcher.mock.calls[0][0]).not.toContain('year=1999');
    },
  );

  it('never prints arbitrary unsupported query text or invents its chosen sort', async () => {
    answer({ ...live.lobbyists_page_2, offset: 0 });
    const result = await serve({
      path: '/money/lobbying/lobbyists',
      year: 'not-a-real-year',
      sort: 'made-up-sort',
    });
    expect(snapshot(result.body)).not.toContain('made-up-sort');
    expect(snapshot(result.body)).not.toContain('not-a-real-year');
    expect(snapshot(result.body)).toContain('Largest recorded');
    expect(seeds(result.body)[0].key).toEqual(['lobbying-lobbyists', '', 1, null, 'documented']);
  });

  it.each([
    { sort: 'name' },
    { q: 'stale' },
    { offset: 0 },
    { limit: 25 },
    { requested_year: 2025 },
    { donations: { year: 2025 } },
  ])('refuses mismatched directory data %o', async (wrong) => {
    answer({ ...live.lobbyists_page_2, ...wrong });
    const result = await serve({ path: '/money/lobbying/lobbyists', page: '2' });
    expect(result.status).toBe(503);
    expect(seeds(result.body)).toEqual([]);
    expect(result.headers.get('Cache-Control')).toBe('no-store');
  });

  it('keeps the spending year and order on pages and links to the selected year', async () => {
    const data = {
      ...legacy.principals_page_2,
      year: 2025,
      years: [2025, 2024],
      sort: 'spending_desc',
      principals: [
        {
          ...live.principals_page_2.principals[0],
          latest_reported_year: 2025,
          total_spent: '35000',
          spending_state: 'reported',
        },
      ],
    };
    const fetcher = answer(data);
    const result = await serve({
      path: '/money/lobbying/principals',
      page: '2',
      year: '2025',
      sort: 'spending_desc',
    });
    expect(result.status).toBe(200);
    expect(fetcher.mock.calls[0][0]).toContain('limit=50&offset=50&year=2025&sort=spending_desc');
    expect(seeds(result.body)[0].key).toEqual([
      'lobbying-principals',
      '',
      2,
      2025,
      'spending_desc',
    ]);
    expect(snapshot(result.body)).toContain('?year=2025&amp;sort=spending_desc&amp;page=3');
    expect(snapshot(result.body)).toContain('actwireless-7325?year=2025');
    expect(snapshot(result.body)).toContain('$35,000 · 2025');
  });

  it('keeps annual spending filters on the recovery link before hydration', async () => {
    answer({
      ...legacy.principals_page_2,
      year: 2025,
      sort: 'spending_desc',
      offset: 49950,
      principals: [],
    });
    const result = await serve({
      path: '/money/lobbying/principals',
      page: '1000',
      year: '2025',
      sort: 'spending_desc',
    });
    expect(result.status).toBe(404);
    expect(snapshot(result.body)).toContain(
      '/money/lobbying/principals?year=2025&amp;sort=spending_desc',
    );
    expect(snapshot(result.body)).not.toContain('Page 1000 of');
  });

  it('distinguishes a category-only filing from a missing report', async () => {
    answer({
      ...legacy.principals_page_2,
      year: 2025,
      sort: 'name',
      principals: [
        {
          ...legacy.principals_page_2.principals[0],
          total_spent: null,
          spending_state: 'reported',
        },
      ],
    });
    const result = await serve({ path: '/money/lobbying/principals', page: '2', year: '2025' });
    expect(snapshot(result.body)).toContain('Total unavailable');
    expect(snapshot(result.body)).not.toContain('Not reported in 2025');
  });

  it('filters the spending table while preserving every year for the year buttons', async () => {
    answer(live.principal);
    const result = await serve({
      path: '/money/lobbying/principals/american-express-2263',
      year: '2025',
    });
    expect(result.status).toBe(200);
    expect(snapshot(result.body)).toContain('$35,000');
    expect(snapshot(result.body)).not.toContain('$36,000');
    expect(snapshot(result.body)).toMatch(/href="\/money\/lobbying\/lobbyists\/[^"]+\?year=2025"/);
    expect(seeds(result.body)[0].payload).toEqual({ data: live.principal });
  });

  it('renders known recipient totals before individual payments open', async () => {
    const item = live.kozak.contributions.years[0];
    const committee = {
      ...item.committees[0],
      contributions: '250',
      registered_office: 'House',
      registered_district: '12B',
    };
    answer({
      ...live.kozak,
      contributions: {
        ...live.kozak.contributions,
        all_years: { recipient_count: 1, partial_contributions: '250' },
        years: [{ ...item, committees: [committee], recipient_count: 1, contributions: '250' }],
      },
    });
    const result = await serve({ path: '/money/lobbying/lobbyists/kozak-andrew-141' });
    expect(result.status).toBe(200);
    expect(snapshot(result.body)).toContain('All years · $250 · Partial · 1 recipient');
    expect(snapshot(result.body)).toContain('$250 · Register · House · District 12B');
    expect(snapshot(result.body)).not.toContain('Filed as Kozak');
  });

  it('serves the linked donation year while keeping the whole record seed', async () => {
    answer(live.kozak);
    const result = await serve({
      path: '/money/lobbying/lobbyists/kozak-andrew-141',
      year: '2024',
    });
    expect(result.status).toBe(200);
    expect(snapshot(result.body)).toContain('Filing year: 2024');
    expect(snapshot(result.body)).toMatch(/href="\/money\/lobbying\/principals\/[^"]+\?year=2024"/);
    expect(snapshot(result.body)).toContain('25 contribution records · showing 5');
    expect(snapshot(result.body)).not.toContain('240 contribution records');
    expect(seeds(result.body)[0]).toEqual({
      key: ['lobbying-lobbyist', '141'],
      payload: { data: live.kozak },
    });
  });

  it('preserves explicit verified-only order on every page', async () => {
    const data = {
      ...live.lobbyists_page_2,
      requested_year: 2025,
      sort: 'donations_desc',
      donations: { year: 2025 },
      lobbyists: live.lobbyists_page_2.lobbyists.map((row) => ({
        ...row,
        donation_state: 'reported',
        donation_amount: '1200',
      })),
    };
    const fetcher = answer(data);
    const result = await serve({
      path: '/money/lobbying/lobbyists',
      page: '2',
      year: '2025',
      sort: 'donations_desc',
    });
    expect(result.status).toBe(200);
    // The request always states the order; only the address leaves the default out.
    expect(fetcher.mock.calls[0][0]).toContain('limit=50&offset=50&year=2025&sort=donations_desc');
    expect(seeds(result.body)[0].key).toEqual([
      'lobbying-lobbyists',
      '',
      2,
      2025,
      'donations_desc',
    ]);
    expect(snapshot(result.body)).toContain('$1,200 recorded in 2025');
    expect(snapshot(result.body)).toContain('?year=2025');
    expect(snapshot(result.body)).toContain('year=2025&amp;sort=donations_desc&amp;page=3');
    expect(result.body).toContain('noindex');
  });

  it('spells out the name order, which is no longer the opening one', async () => {
    const data = {
      ...live.lobbyists_page_2,
      requested_year: 2025,
      sort: 'name',
      donations: { year: 2025 },
    };
    const fetcher = answer(data);
    const result = await serve({
      path: '/money/lobbying/lobbyists',
      page: '2',
      year: '2025',
      sort: 'name',
    });
    expect(result.status).toBe(200);
    expect(fetcher.mock.calls[0][0]).toContain('sort=name');
    expect(seeds(result.body)[0].key).toEqual(['lobbying-lobbyists', '', 2, 2025, 'name']);
    expect(snapshot(result.body)).toContain('year=2025&amp;sort=name&amp;page=3');
  });

  it.each(destinations)(
    'serves $path with its own title, exact source and matching seed',
    async (entry) => {
      const fetcher = answer(entry.data);
      const result = await serve({ path: entry.path, ...entry.query });
      expect(result.status).toBe(200);
      expect(result.body).toContain(`<title>${entry.title}</title>`);
      expect(seeds(result.body)).toEqual([{ key: entry.key, payload: { data: entry.data } }]);
      expect(fetcher).toHaveBeenCalledTimes(1);
      expect(fetcher.mock.calls[0][0]).toMatch(`/api/v1${entry.api}`);
      expect(snapshot(result.body).length).toBeGreaterThan(100);
      if (entry.data !== live.absent) {
        expect(result.body).toContain(
          `<link rel="canonical" href="https://www.alethical.com${entry.path}${entry.query.page ? '?page=2' : ''}"`,
        );
        expect(result.headers.has('X-Robots-Tag')).toBe(false);
      }
    },
  );

  it('resolves only the trailing number and forwards a mistyped name to the source spelling', async () => {
    const fetcher = answer(live.principal);
    const result = await serve({ path: '/money/lobbying/principals/mistyped-name-2263' });
    // A permanent forward, not a second copy under a canonical link: one address
    // per record is what a search index is told, outright (decisions doc §28).
    expect(result.status).toBe(301);
    expect(fetcher.mock.calls[0][0]).toMatch('/lobbying/principals/2263');
    expect(result.headers.get('Location')).toBe(
      'https://www.alethical.com/money/lobbying/principals/american-express-2263',
    );
    expect(result.headers.get('Cache-Control')).toContain('s-maxage=');
    expect(result.body).not.toContain('<html');
  });

  it('keeps a lobbyist absent from the copied list readable without indexing it', async () => {
    answer(live.absent);
    const result = await serve({ path: '/money/lobbying/lobbyists/unlisted-999999999' });
    expect(result.status).toBe(200);
    expect(result.headers.get('X-Robots-Tag')).toBe('noindex');
    expect(result.body).not.toContain('rel="canonical"');
    expect(snapshot(result.body)).toContain('not listed on the copy date');
    expect(snapshot(result.body)).toContain(
      'No contribution records match this registration number',
    );
    expect(seeds(result.body)[0].payload).toEqual({ data: live.absent });
  });

  it('keeps a registered lobbyist readable when a separate donation section cannot be read', async () => {
    // The identity is the live 141 row on American Express's current lobbyist list.
    // The section failures are deliberate variants, not statements about its payments.
    const identity = live.principal.lobbyists.rows.find(
      (row) => row.registration_number === '141',
    )!;
    const data = {
      ...live.absent,
      state: 'reported',
      registration_number: identity.registration_number,
      name: identity.name,
      formatted_name: identity.formatted_name,
      principals: { state: 'unavailable', total: null, rows: [] },
      contributions: {
        ...live.absent.contributions,
        state: 'unavailable',
        payment_count: null,
        committee_count: null,
        years: [],
      },
    };
    answer(data);
    const forwarded = await serve({ path: '/money/lobbying/lobbyists/old-spelling-141' });
    expect(forwarded.status).toBe(301);
    expect(forwarded.headers.get('Location')).toBe(
      'https://www.alethical.com/money/lobbying/lobbyists/kozak-andrew-141',
    );
    const result = await serve({ path: '/money/lobbying/lobbyists/kozak-andrew-141' });
    expect(result.status).toBe(200);
    expect(result.body).toContain('<title>Kozak, Andrew — Minnesota lobbyist | Alethical</title>');
    expect(result.body).toContain(
      'https://www.alethical.com/money/lobbying/lobbyists/kozak-andrew-141',
    );
    expect(result.headers.has('X-Robots-Tag')).toBe(false);
    expect(snapshot(result.body)).toContain(
      escapeHtml(
        "Couldn't load the state's campaign contribution file. This does not mean no donation was filed under this registration number.",
      ),
    );
    expect(snapshot(result.body)).not.toContain('names no donation');
    expect(snapshot(result.body)).not.toContain('not listed on the copy date');
    expect(seeds(result.body)).toEqual([{ key: ['lobbying-lobbyist', '141'], payload: { data } }]);
  });

  it('keeps each principal page-2 link tied to spending rows and its own latest year', async () => {
    answer(live.principals_page_2);
    const result = await serve({ path: '/money/lobbying/principals', page: '2' });
    const html = snapshot(result.body);
    const unlinked = live.principals_page_2.principals.find((row) => !row.linkable)!;
    expect(html).toContain(escapeHtml(unlinked.name));
    expect(html).not.toMatch(new RegExp(`href="[^\"]*-${unlinked.entity_id}"`));
    expect(html).toContain(
      'No spending rows in the Board&#39;s file through 2025, so no page to open',
    );
    expect(html).toContain('href="/money/lobbying/principals/actwireless-7325"');
    expect(html).toContain('Latest spending year in these records: 2017');
    expect(html).toContain('Showing 51–100 of 3,443 principals');
    expect(html).toContain('href="/money/lobbying/principals?page=3"');
  });

  it.each(['principals', 'lobbyists'])(
    'leaves filtered %s to its own client query without seeding the unfiltered list',
    async (kind) => {
      const fetcher = answer(live.lobbyists_page_2);
      const result = await serve({ path: `/money/lobbying/${kind}`, q: 'Kozak', page: '2' });
      expect(result.status).toBe(200);
      expect(result.headers.get('X-Robots-Tag')).toBe('noindex');
      expect(fetcher).not.toHaveBeenCalled();
      expect(seeds(result.body)).toEqual([]);
      expect(snapshot(result.body)).toBe('');
    },
  );

  it.each(destinations)(
    'returns a retryable failure for a missing source at $path',
    async (entry) => {
      answer({ ...entry.data, state: 'unavailable' });
      const result = await serve({ path: entry.path, ...entry.query });
      expect(result.status).toBe(503);
      expect(result.headers.get('Cache-Control')).toBe('no-store');
      expect(result.headers.get('Retry-After')).toBe('120');
      expect(result.body).toBe('This page is temporarily unavailable.');
      expect(seeds(result.body)).toEqual([]);
    },
  );

  it('does not call a timed-out source an absent principal', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new DOMException('timeout', 'TimeoutError');
      }),
    );
    const result = await serve({ path: '/money/lobbying/principals/american-express-2263' });
    expect(result.status).toBe(503);
    expect(result.body).not.toContain('not found');
  });

  it('returns not found only when the principal has no held spending rows', async () => {
    answer({
      ...live.principal,
      state: 'no_spending_rows',
      spending: { state: 'no_spending_rows', rows: [] },
    });
    const result = await serve({ path: '/money/lobbying/principals/unknown-2263' });
    expect(result.status).toBe(404);
    expect(seeds(result.body)).toEqual([]);
  });

  it.each(['principals', 'lobbyists'])(
    'rejects an out-of-range %s page instead of claiming the whole list is empty',
    async (kind) => {
      answer({
        ...(kind === 'principals' ? live.principals_page_2 : live.lobbyists_page_2),
        [kind]: [],
        offset: 49950,
      });
      const result = await serve({ path: `/money/lobbying/${kind}`, page: '1000' });
      expect(result.status).toBe(404);
      expect(result.headers.get('X-Robots-Tag')).toBe('noindex');
      expect(result.headers.get('Cache-Control')).toBe('no-store');
      expect(snapshot(result.body)).toContain('Go to the first page');
      expect(snapshot(result.body)).toContain(`href="/money/lobbying/${kind}"`);
      expect(snapshot(result.body)).not.toContain('No principal matches');
      expect(snapshot(result.body)).not.toContain('No lobbyist matches');
    },
  );
});
