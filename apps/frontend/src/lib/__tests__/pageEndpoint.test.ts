import { privacyContent, termsContent } from '../legalContent';
import type { CandidateProfileRecord } from '../../components/candidates/types';
import type { PersonRecord } from '../../data/personRecords';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { runInNewContext } from 'node:vm';

import {
  READ_PAGE_NAME,
  piecePath,
  publishedResearch,
  researchRunsText,
  researchSourceText,
} from '../research';
import { MONEY_ONLY_GOES_ONE_WAY } from '../researchPieces/moneyOnlyGoesOneWay';
import { WHO_HAS_TO_REPORT_THEIR_MONEY } from '../researchPieces/whoHasToReportTheirMoney';
import { escapeHtml } from '../share';
import { newestShortPosts, shortPostsPage, topicPage } from '../shortPostSelection';
import { API_SHARED_CACHE_MAX_AGE_MS } from '../currentClaimFreshness';
import { CONFIRMATION_UNAVAILABLE_LINE } from '../committeeConfirmation';
import { whoseCommitteeText } from '../committeeMoney';
import lobbyingLive from '../../data/__tests__/fixtures/lobbying-live.json';

const approvedInlineLinks = [
  [
    'the-money-only-goes-one-way',
    'campaign accounts for state office',
    '/blog/guides/who-has-to-report-their-money',
  ],
  ['the-money-only-goes-one-way', 'only the named donations', '/blog/guides/what-the-records-name'],
  [
    'the-money-only-goes-one-way',
    'independent expenditures',
    '/blog/guides/money-spent-without-a-campaigns-say',
  ],
  ['lobbyist-giving', 'candidate committees', '/blog/guides/who-has-to-report-their-money'],
  [
    'lobbyist-giving',
    'Some download entries repeat reported information',
    '/blog/research/2-records-not-always-2-donations',
  ],
  [
    'organizations-both-parties',
    'political committee and fund',
    '/blog/guides/who-has-to-report-their-money',
  ],
  [
    '2-records-not-always-2-donations',
    'checked against filings',
    '/blog/guides/why-2-official-numbers-can-both-be-right',
  ],
] as const;

const { readPageShell } = vi.hoisted(() => ({ readPageShell: vi.fn() }));

vi.mock('node:fs/promises', () => ({ readFile: readPageShell }));

type Handler = (
  request: { query?: Record<string, string> },
  response: {
    status: (code: number) => unknown;
    setHeader: (name: string, value: string) => void;
    send: (body: string) => void;
  },
) => Promise<void>;

const SHELL = [
  '<!DOCTYPE html><html><head>',
  '<!--alethical:page-head-->',
  '<title>Alethical</title>',
  '<!--/alethical:page-head-->',
  '<link rel="stylesheet" href="/fonts.css" />',
  '<link rel="preconnect" href="https://api.alethical.com" crossorigin />',
  '<link rel="preconnect" href="https://fonts.googleapis.com" />',
  '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Libre+Franklin" />',
  '</head><body><div id="root"><!--alethical:page-snapshot--><p>Home snapshot from shell</p><!--/alethical:page-snapshot--></div>',
  '<!--alethical:page-data--><!--/alethical:page-data-->',
  '<script type="module" src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon=\'{"token":"public-speed-token"}\'></script>',
  '<script src="/_expo/static/js/web/index-abc.js"></script></body></html>',
].join('\n');

function responseRecorder() {
  const headers = new Map<string, string>();
  let body = '';
  let status = 0;
  const response = {
    setHeader(name: string, value: string) {
      headers.set(name, value);
    },
    status(code: number) {
      status = code;
      return response;
    },
    send(value: string) {
      body = value;
    },
  };
  return { response, read: () => ({ body, headers, status }) };
}

/** Answers data-service requests from `api`; the page shell comes from the bundled file mock. */
function stubNetwork(api: (path: string) => { status: number; payload?: unknown; age?: number }) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      const result = api(url);
      return {
        ok: result.status >= 200 && result.status < 300,
        status: result.status,
        json: async () => result.payload,
        // A real `Response` always carries headers, and the page function reads
        // `Age` off the ones that claim something about right now. A case that
        // sets no age gets no header, which is what an origin miss looks like.
        headers: {
          get: (name: string) =>
            name.toLowerCase() === 'age' && result.age !== undefined ? String(result.age) : null,
        },
      } as unknown as Response;
    }),
  );
}

let handler: Handler;

beforeEach(async () => {
  // The handler holds the bundled shell for the life of a warm instance, so each
  // test gets a fresh module rather than the previous test's cached copy.
  vi.resetModules();
  readPageShell.mockReset();
  readPageShell.mockResolvedValue(SHELL);
  handler = (await import('../../../../../api/page')).default as Handler;
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

// These responses contain actual 2026 periods. Keep their date independent
// of the default-year cases, which exercise both sides of the year change.
function useFixtureYear() {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date(2026, 7, 12, 12));
}

async function serve(query: Record<string, string>) {
  const recorder = responseRecorder();
  await handler({ query }, recorder.response);
  return recorder.read();
}

it.each([
  ['/blog/research', '1', 'Back to Research reports'],
  ['/blog/short-posts', '1', 'Back to Articles'],
  ['/blog/guides', '1', 'Back to Guides'],
  ['/blog/sets/how-the-money-works', '1', 'Back to How the Money Works'],
  ['/blog/topics/campaign-finance', '2', 'Back to Campaign finance'],
])('keeps the %s return on an article clicked before the app starts', async (path, page, label) => {
  stubNetwork(() => ({ status: 500 }));
  const collection = await serve({ path, page });
  const href = collection.body.match(/href="(\/blog\/(?:research|guides)\/[^"\s]+)"/)?.[1];
  expect(href).toBeDefined();
  const article = new URL(href!.replaceAll('&amp;', '&'), 'https://www.alethical.com');
  const from = article.searchParams.get('from');
  expect(from).toBe(
    `${path}?${page === '1' ? '' : `page=${page}&`}post=${article.pathname.split('/').at(-1)}`,
  );
  const response = await serve({ path: article.pathname, from: from! });
  expect(response.status).toBe(200);
  expect(response.body).toContain(`href="${escapeHtml(from!)}">${label}</a>`);
});

it('serves the public candidates destination without example records or data-service requests', async () => {
  stubNetwork(() => ({ status: 500 }));
  const { body, status, headers } = await serve({ path: '/candidates' });
  expect(status).toBe(200);
  expect(body).toContain('<title>Find candidates | Alethical</title>');
  expect(body).toContain('Enter a Minnesota street address');
  expect(body).toContain('href="https://www.alethical.com/candidates"');
  expect(headers.get('Vercel-Cache-Tag')).toBe('alethical-public-records');
  expect(headers.get('X-Robots-Tag')).toBeUndefined();
  const snapshot = body
    .split('<!--alethical:page-snapshot-->')[1]
    .split('<!--/alethical:page-snapshot-->')[0];
  expect(snapshot).toContain('<h1>Find candidates</h1>');
  expect(snapshot).toContain('Full street address');
  expect(snapshot).toContain('A city or ZIP code alone cannot identify your local races');
  expect(snapshot).toContain(
    'Address lookup uses Minnesota’s Secretary of State and mapping services',
  );
  expect(snapshot).not.toContain('Home snapshot');
  expect(body).not.toMatch(/PRIVATE DRAFT|ILLUSTRATIVE DATA|preview-general-alex/);
  expect(fetch).not.toHaveBeenCalled();
});

it('serves the bare /candidates/features as an ordinary indexed page with its public words', async () => {
  stubNetwork(() => ({ status: 500 }));
  const { body, status, headers } = await serve({ path: '/candidates/features' });
  expect(status).toBe(200);
  expect(body).toContain('<title>Candidate profile features | Alethical</title>');
  expect(body).toContain('rel="canonical" href="https://www.alethical.com/candidates/features"');
  expect(body).not.toMatch(/noindex/);
  expect(headers.get('X-Robots-Tag')).toBeUndefined();
  expect(body).toContain('Every feature listed is on the roadmap.');
  const snapshot = body
    .split('<!--alethical:page-snapshot-->')[1]
    .split('<!--/alethical:page-snapshot-->')[0];
  expect(snapshot).toContain('<h1>Candidate profile features</h1>');
  expect(snapshot).toContain('On the roadmap');
  expect(snapshot).toContain('Questions from voters');
  expect(snapshot).toContain('Following puts voters in control');
  expect(snapshot).toContain('href="/candidates"');
  expect(fetch).not.toHaveBeenCalled();
});

it('keeps /candidates/features with a candidate out of search, with no canonical or candidate detail', async () => {
  stubNetwork(() => ({ status: 500 }));
  for (const candidate of ['a'.repeat(64), 'not-a-record']) {
    const { body, status, headers } = await serve({
      path: `/candidates/features?candidate=${candidate}`,
    });
    expect(status).toBe(200);
    expect(body).toContain('<title>Candidate profile features | Alethical</title>');
    expect(body).toMatch(/noindex/);
    expect(headers.get('X-Robots-Tag')).toBe('noindex');
    expect(body).not.toContain('rel="canonical"');
    // A candidate id in the address never puts a name, claim action or account context in the page.
    expect(body).not.toContain(candidate);
    const snapshot = body
      .split('<!--alethical:page-snapshot-->')[1]
      .split('<!--/alethical:page-snapshot-->')[0];
    expect(snapshot).toContain('<h1>Candidate profile features</h1>');
    expect(snapshot).not.toContain('Continue claiming this candidate profile');
  }
  expect(fetch).not.toHaveBeenCalled();
});

it('keeps illustrative candidate profiles unavailable on the public server even with the review flag', async () => {
  vi.stubEnv('EXPO_PUBLIC_CANDIDATE_LOOKUP_PREVIEW', 'true');
  try {
    stubNetwork(() => ({ status: 500 }));
    const { body, status } = await serve({ path: '/candidates/preview-general-alex' });
    expect(status).toBe(404);
    expect(body).not.toContain('ILLUSTRATIVE DATA');
    expect(fetch).not.toHaveBeenCalled();
  } finally {
    vi.unstubAllEnvs();
  }
});

it('uses the public candidate record for profile metadata without address requests', async () => {
  const id = 'a'.repeat(64);
  stubNetwork((url) => {
    expect(url).toBe(`https://api.alethical.com/api/v1/candidates/${id}`);
    return {
      status: 200,
      payload: {
        candidate: { id, name: 'Public Candidate', sortName: 'Candidate, Public' },
        office: 'State Representative',
        votingArea: 'House District 1A',
        election: {
          id: 'election',
          label: 'General election',
          date: '2026-11-03',
          type: 'general',
        },
        source: {
          authority: 'Minnesota Secretary of State',
          url: 'https://myballotmn.sos.mn.gov/',
          checkedDate: '2026-09-30',
        },
      },
    };
  });
  const { body, status, headers } = await serve({ path: `/candidates/${id}?address=private-home` });
  expect(status).toBe(200);
  expect(body).toContain('<title>Public Candidate | Alethical</title>');
  expect(body).toContain(`href="https://www.alethical.com/candidates/${id}"`);
  const snapshot = body
    .split('<!--alethical:page-snapshot-->')[1]
    .split('<!--/alethical:page-snapshot-->')[0];
  expect(snapshot).toContain('<h1>Public Candidate</h1>');
  expect(snapshot).toContain('Official candidate record');
  expect(snapshot).toContain('State Representative');
  expect(snapshot).toContain('House District 1A');
  expect(snapshot).toContain('Nov 3, 2026');
  expect(snapshot).toContain('Checked Sep 30, 2026');
  expect(snapshot).toContain('href="https://myballotmn.sos.mn.gov/"');
  expect(snapshot).toContain('Candidate records from Minnesota Secretary of State');
  expect(body).not.toContain('private-home');
  expect(headers.get('Cache-Control')).toBe('no-store');
  expect(headers.get('Vercel-Cache-Tag')).toBeUndefined();
});

function publicCandidateRecord(): CandidateProfileRecord {
  return {
    candidate: {
      id: 'a'.repeat(64),
      name: 'Public Candidate',
      sortName: 'Candidate, Public',
      party: 'NONPARTISAN',
    },
    office: 'State Representative, District 1A',
    votingArea: 'House District 1A',
    election: {
      id: '8334',
      label: 'November 3, 2026 State General Election',
      date: '2026-11-03',
      type: 'general',
    },
    source: {
      authority: 'Minnesota Secretary of State',
      url: 'https://myballotmn.sos.mn.gov/',
      checkedDate: '2026-10-01',
      stale: true,
    },
    website: 'https://campaign.example.org/',
    legislator: {
      id: 'held-legislator',
      slug: 'public-candidate',
      name: 'Public Candidate',
      profileUrl: '/legislators/public-candidate',
      serviceStatus: 'current',
      isReelection: true,
      office: 'State Representative',
      votingArea: 'House District 1A',
      source: { authority: 'Minnesota House of Representatives', url: 'https://www.house.mn.gov/' },
    },
  };
}

it('serves only source-backed candidate facts, dates and the confirmed legislator link', async () => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date('2026-10-07T12:00:00Z'));
  try {
    const record = publicCandidateRecord();
    // Unknown payload fields never enter the public snapshot or seeded data.
    const payload = {
      ...record,
      matchedAddress: 'private-address',
      coordinates: [1, 2],
      claimNotes: 'private-notes',
      campaignStatement: 'campaign-authored-claim',
      filedDate: 'invented-filing-date',
    };
    stubNetwork(() => ({ status: 200, payload }));
    const { body, status, headers } = await serve({
      path: `/candidates/${record.candidate.id}?address=private-query&token=private-token`,
    });
    expect(status).toBe(200);
    const snapshot = body
      .split('<!--alethical:page-snapshot-->')[1]
      .split('<!--/alethical:page-snapshot-->')[0];
    expect(snapshot).toContain('Running for reelection');
    expect(snapshot).toContain('General Election · Nov 3, 2026');
    expect(snapshot).toContain('Nonpartisan');
    expect(snapshot).toContain('Checked Oct 1, 2026');
    expect(snapshot).toContain('May be out of date');
    expect(snapshot).toContain('href="/legislators/public-candidate"');
    expect(snapshot).toContain('View legislator profile');
    expect(snapshot).toContain('Service records from Minnesota House of Representatives');
    expect(snapshot).toContain('href="https://campaign.example.org/"');
    for (const privateText of [
      'private-address',
      'private-notes',
      'campaign-authored-claim',
      'invented-filing-date',
      'private-query',
      'private-token',
    ])
      expect(body).not.toContain(privateText);
    expect(body).not.toContain('data-alethical-page-data');
    expect(headers.get('Cache-Control')).toBe('no-store');
    expect(headers.get('Vercel-Cache-Tag')).toBeUndefined();
  } finally {
    vi.useRealTimers();
  }
});

it('keeps a reviewed historical ballot distinct from stale live records', async () => {
  const record = publicCandidateRecord();
  record.source.retained = true;
  record.source.stale = true;
  stubNetwork(() => ({ status: 200, payload: record }));
  const { body, status } = await serve({ path: `/candidates/${record.candidate.id}` });
  expect(status).toBe(200);
  expect(body).toContain('Ballot record saved Oct 1, 2026');
  expect(body).not.toContain('May be out of date');
});

it('escapes candidate fields and omits an unsafe campaign website', async () => {
  const record = publicCandidateRecord();
  record.candidate.name = '<script>alert("name")</script> & Person';
  record.candidate.party = '<img src=x onerror=alert(1)>';
  record.office = '<b>Office</b>';
  record.website = 'javascript:alert(1)';
  stubNetwork(() => ({ status: 200, payload: record }));
  const { body, status } = await serve({ path: `/candidates/${record.candidate.id}` });
  expect(status).toBe(200);
  expect(body).toContain(escapeHtml(record.candidate.name));
  expect(body).toContain(escapeHtml(record.candidate.party));
  expect(body).toContain(escapeHtml(record.office));
  expect(body).not.toContain(record.candidate.name);
  expect(body).not.toContain('javascript:');
});

it.each([
  [
    'wrong candidate',
    (record: CandidateProfileRecord) => {
      record.candidate.id = 'b'.repeat(64);
    },
  ],
  [
    'missing name',
    (record: CandidateProfileRecord) => {
      record.candidate.name = '';
    },
  ],
  [
    'missing election',
    (record: CandidateProfileRecord) => {
      record.election.id = '';
    },
  ],
  [
    'impossible election date',
    (record: CandidateProfileRecord) => {
      record.election.date = '2026-02-30';
    },
  ],
  [
    'missing office',
    (record: CandidateProfileRecord) => {
      record.office = '';
    },
  ],
  [
    'missing voting area',
    (record: CandidateProfileRecord) => {
      record.votingArea = '';
    },
  ],
  [
    'unsafe source',
    (record: CandidateProfileRecord) => {
      record.source.url = 'javascript:alert(1)';
    },
  ],
  [
    'missing check date',
    (record: CandidateProfileRecord) => {
      record.source.checkedDate = '';
    },
  ],
  [
    'mismatched legislator link',
    (record: CandidateProfileRecord) => {
      record.legislator!.profileUrl = '/legislators/somebody-else';
    },
  ],
  [
    'external legislator link',
    (record: CandidateProfileRecord) => {
      record.legislator!.profileUrl = 'https://other.example.org/';
    },
  ],
])(
  'returns unavailable for %s rather than publishing a partial or wrong identity',
  async (_, mutate) => {
    const record = publicCandidateRecord();
    mutate(record);
    stubNetwork(() => ({ status: 200, payload: record }));
    const { body, status, headers } = await serve({ path: `/candidates/${'a'.repeat(64)}` });
    expect(status).toBe(503);
    expect(body).toBe('This page is temporarily unavailable.');
    expect(headers.get('Cache-Control')).toBe('no-store');
    expect(headers.get('Vercel-Cache-Tag')).toBeUndefined();
  },
);

it.each([
  ['/privacy', privacyContent],
  ['/terms', termsContent],
] as const)(
  'serves all visible legal text at %s without a data-service read',
  async (path, content) => {
    stubNetwork(() => ({ status: 500 }));
    const { body, status, headers } = await serve({ path });
    const snapshot = body
      .split('<!--alethical:page-snapshot-->')[1]
      .split('<!--/alethical:page-snapshot-->')[0];
    expect(status).toBe(200);
    expect(snapshot).toContain(`<h1>${content.title}</h1>`);
    expect(snapshot.match(/<h1>/g)).toHaveLength(1);
    expect(snapshot).toContain(escapeHtml(content.meta));
    for (const section of content.sections) {
      if (section.title) expect(snapshot).toContain(escapeHtml(section.title));
      for (const block of section.blocks) {
        const lines =
          block.kind === 'list'
            ? block.items
            : [
                block.kind === 'callout'
                  ? `${block.text}${block.linkText ?? ''}${block.trailingText ?? ''}`
                  : block.text,
              ];
        for (const line of lines) {
          expect(snapshot.replace(/<[^>]+>/g, '')).toContain(escapeHtml(line));
        }
        if (block.kind === 'callout' && block.linkHref) {
          expect(snapshot).toContain(
            `<a href="${escapeHtml(block.linkHref)}">${escapeHtml(block.linkText ?? '')}</a>`,
          );
        }
      }
    }
    expect(snapshot).not.toContain('Home snapshot');
    expect(headers.get('X-Robots-Tag')).toBeUndefined();
    expect(fetch).not.toHaveBeenCalled();
  },
);

it('distinguishes missing candidate records from unavailable records', async () => {
  const path = `/candidates/${'b'.repeat(64)}`;
  stubNetwork(() => ({ status: 404 }));
  expect((await serve({ path })).status).toBe(404);
  stubNetwork(() => ({ status: 503 }));
  expect((await serve({ path })).status).toBe(503);
});

const publicPersonId = '85c4572a-eb0e-405e-8e30-372cdbcca752';
function publicPersonRecord(): PersonRecord {
  const candidate = publicCandidateRecord();
  return {
    id: publicPersonId,
    name: 'Public Person',
    service: [
      {
        id: 'service-1',
        status: 'unknown',
        office: 'School board member',
        votingArea: 'Example district',
        source: candidate.source,
        termStart: { value: '2025', precision: 'year' },
      },
    ],
    elections: [
      {
        candidateId: candidate.candidate.id,
        name: 'Public Person and Running Mate',
        profileUrl: `/candidates/${candidate.candidate.id}`,
        office: candidate.office,
        votingArea: candidate.votingArea,
        election: candidate.election,
        source: { ...candidate.source, retained: true },
        isJointTicket: true,
      },
    ],
    research: { items: [], nextCursor: null },
  };
}

it('serves a public person record without leaking return queries or private claim fields', async () => {
  stubNetwork((url) => {
    expect(url).toBe(`https://api.alethical.com/api/v1/people/${publicPersonId}`);
    return {
      status: 200,
      payload: {
        ...publicPersonRecord(),
        request_note: 'private-evidence',
        email: 'private@example.org',
        campaignStatement: 'campaign-copy',
      },
    };
  });
  const { body, status, headers } = await serve({
    path: `/people/${publicPersonId}?candidate=${'a'.repeat(64)}&address=private-home`,
  });
  expect(status).toBe(200);
  expect(body).toContain('<title>Public Person | Alethical</title>');
  expect(body).toContain(`href="https://www.alethical.com/people/${publicPersonId}"`);
  expect(body).toContain('Current service not confirmed');
  expect(body).toContain('Term starts 2025');
  expect(body).not.toContain('Jan 1');
  expect(body).not.toContain('Public Person and Running Mate');
  expect(body).not.toContain('Ballot record saved Oct 1, 2026');
  expect(body).not.toContain('Candidate records from');
  expect(body).toContain(`href="/candidates/${'a'.repeat(64)}">View election record</a>`);
  expect(body).toContain('No research records added');
  for (const privateText of [
    'private-evidence',
    'private@example.org',
    'campaign-copy',
    'private-home',
  ])
    expect(body).not.toContain(privateText);
  expect(headers.get('Cache-Control')).toBe('no-store');
  expect(headers.get('Vercel-Cache-Tag')).toBeUndefined();
});

it('keeps year and month service dates precise and optional legacy source dates absent', async () => {
  const record = publicPersonRecord();
  record.legislator = { slug: 'public-person', profileUrl: '/legislators/public-person' };
  record.service = [
    {
      id: 'legacy-service',
      office: 'State Representative',
      votingArea: 'House District 1A',
      status: 'current',
      profileUrl: record.legislator.profileUrl,
      source: { authority: 'Minnesota Legislature', url: 'https://www.leg.mn.gov/' },
      termStart: { value: '2025', precision: 'year' },
      termEnd: { value: '2027', precision: 'year' },
    },
    {
      id: 'expected-service',
      office: 'School board member',
      votingArea: 'Example district',
      status: 'elected',
      source: { ...record.elections[0].source, checkedDate: '2024-11-12' },
      expectedStart: { value: '2025-01', precision: 'month' },
      expectedStartPassed: true,
    },
  ];
  const source = { ...record.elections[0].source, checkedDate: '2024-11-12' };
  record.elections[0].result = {
    status: 'certified',
    outcome: 'elected',
    certification: { date: '2024-11-12', authority: source.authority, url: source.url },
    source,
  };
  stubNetwork(() => ({ status: 200, payload: record }));
  const { body, status } = await serve({ path: `/people/${publicPersonId}` });
  expect(status).toBe(200);
  expect(body).toContain('Term 2025–2027');
  expect(body).toContain('Expected start Jan 2025');
  expect(body).toContain('Current service not confirmed');
  expect(body).toContain('Certified Nov 12, 2024');
  expect(body).not.toContain('Jan 1');
  expect(body).not.toContain('Checked undefined');
  expect(body).not.toContain('Invalid Date');
  expect(body).not.toContain('Results from');
  expect(body.match(/View legislator profile/g)).toHaveLength(1);
  // Source-backed legislative history can also use the verified profile itself.
  delete record.service[0].source;
  const withoutSource = await serve({ path: `/people/${publicPersonId}` });
  expect(withoutSource.status).toBe(200);
  expect(withoutSource.body).toContain('Term 2025–2027');
  expect(withoutSource.body).toContain('View legislator profile');
});

it.each(['wrong-identity', 'unsafe-link', 'uncertified-outcome', 'impossible-date'] as const)(
  'does not publish an invalid person record: %s',
  async (fault) => {
    const record = publicPersonRecord();
    if (fault === 'wrong-identity') record.id = '00000000-0000-4000-8000-000000000001';
    if (fault === 'unsafe-link') record.elections[0].profileUrl = 'https://elsewhere.example/';
    if (fault === 'uncertified-outcome')
      record.elections[0].result = { status: 'unofficial', outcome: 'elected' };
    if (fault === 'impossible-date') record.service[0].startDate = '2025-02-31';
    stubNetwork(() => ({ status: 200, payload: record }));
    const { body, status } = await serve({ path: `/people/${publicPersonId}` });
    expect(status).toBe(503);
    expect(body).not.toContain('<h1>Public Person</h1>');
  },
);

it('keeps absent people distinct from failed record reads', async () => {
  stubNetwork(() => ({ status: 404 }));
  expect((await serve({ path: `/people/${publicPersonId}` })).status).toBe(404);
  stubNetwork(() => ({ status: 503 }));
  expect((await serve({ path: `/people/${publicPersonId}` })).status).toBe(503);
});

it.each([
  `/candidates/${'a'.repeat(64)}/claim`,
  `/candidates/${'a'.repeat(64)}/manage`,
  '/admin/candidate-claims',
])(
  'keeps private candidate account route %s out of caches, search engines and metrics',
  async (path) => {
    stubNetwork(() => ({ status: 500 }));
    const { body, status, headers } = await serve({ path });
    expect(status).toBe(200);
    expect(headers.get('Cache-Control')).toBe('private, no-store');
    expect(headers.get('Vercel-Cache-Tag')).toBeUndefined();
    expect(headers.get('Referrer-Policy')).toBe('no-referrer');
    expect(headers.get('X-Robots-Tag')).toBe('noindex, nofollow');
    expect(body).not.toContain('cloudflareinsights.com');
    expect(fetch).not.toHaveBeenCalled();
  },
);

it('serves the approved article links in the first HTTP response of the original 9 published pages', async () => {
  stubNetwork(() => ({ status: 500 }));
  expect(approvedInlineLinks).toHaveLength(7);
  const approvedSlugs = [
    'the-money-only-goes-one-way',
    'lobbyist-giving',
    'organizations-both-parties',
    '2-records-not-always-2-donations',
    'who-has-to-report-their-money',
    'what-the-records-name',
    'why-2-official-numbers-can-both-be-right',
    'money-spent-without-a-campaigns-say',
    'why-nobody-can-follow-a-dollar',
  ];
  expect(approvedSlugs).toHaveLength(9);
  for (const approvedSlug of approvedSlugs) {
    const piece = publishedResearch().find((entry) => entry.slug === approvedSlug)!;
    expect(piece).toBeDefined();
    const { body, status } = await serve({ path: piecePath(piece) });
    expect(status).toBe(200);
    for (const [, label, href] of approvedInlineLinks.filter(([slug]) => slug === piece.slug)) {
      expect(body).toContain(`<a href="${href}">${label}</a>`);
    }
    const related = piece.relatedSlugs ?? piece.shortPost?.relatedSlugs ?? [];
    expect(related).toHaveLength(2);
    for (const slug of related) {
      const destination = publishedResearch().find((entry) => entry.slug === slug)!;
      expect(body).toContain(
        `<a href="${piecePath(destination)}">${escapeHtml(destination.title)}</a>`,
      );
    }
  }
});

it.each(['realtor-pacs-shared-candidates', 'committee-officers-and-the-firms-they-pay'])(
  'serves %s without inventing unapproved related links',
  async (slug) => {
    stubNetwork(() => ({ status: 500 }));
    const piece = publishedResearch().find((entry) => entry.slug === slug)!;
    expect(piece).toBeDefined();
    const { body, status } = await serve({ path: piecePath(piece) });
    expect(status).toBe(200);
    expect(piece.relatedSlugs ?? piece.shortPost?.relatedSlugs ?? []).toEqual([]);
    expect(body).not.toContain('Related reading');
  },
);

it.each(['/admin', '/admin/users', '/admin/metrics', '/admin/site-metrics', '/admin/operations'])(
  'keeps %s private with no account HTML or analytics',
  async (path) => {
    const network = vi.fn();
    vi.stubGlobal('fetch', network);
    const { body, headers, status } = await serve({ path, query: 'private@example.test' });
    expect(status).toBe(200);
    expect(headers.get('Cache-Control')).toBe('private, no-store');
    expect(headers.get('Vercel-Cache-Tag')).toBeUndefined();
    expect(headers.get('X-Robots-Tag')).toBe('noindex, nofollow');
    expect(headers.get('Referrer-Policy')).toBe('no-referrer');
    expect(body).toContain(
      path === '/admin/operations'
        ? 'Data status | Alethical'
        : path === '/admin/metrics' || path === '/admin/site-metrics'
          ? 'Site Metrics | Alethical'
          : 'Users | Alethical',
    );
    expect(body).not.toContain('private@example.test');
    expect(body).not.toContain('Home snapshot');
    expect(body).not.toContain('cloudflareinsights');
    expect(network).not.toHaveBeenCalled();
  },
);

it.each(['/email-preferences', '/unsubscribe'])(
  'keeps %s private without account data or analytics',
  async (path) => {
    const network = vi.fn();
    vi.stubGlobal('fetch', network);
    const { body, headers, status } = await serve({ path, query: 'private@example.test' });
    expect(status).toBe(200);
    expect(headers.get('Cache-Control')).toBe('private, no-store');
    expect(headers.get('Vercel-Cache-Tag')).toBeUndefined();
    expect(headers.get('X-Robots-Tag')).toBe('noindex, nofollow');
    expect(headers.get('Referrer-Policy')).toBe('no-referrer');
    expect(body).not.toContain('private@example.test');
    expect(body).not.toContain('Home snapshot');
    expect(body).not.toContain('cloudflareinsights');
    expect(network).not.toHaveBeenCalled();
  },
);

function runEmailLinkBootstrap(body: string, address: string) {
  const source = body.match(
    /<script id="alethical-email-link-bootstrap">([\s\S]*?)<\/script>/,
  )?.[1];
  if (!source) throw new Error('email-link bootstrap was not found');

  const parsed = new URL(address, 'https://www.alethical.com');
  let cleanedAddress = '';
  const pageWindow = {
    location: {
      pathname: parsed.pathname,
      search: parsed.search,
      hash: parsed.hash,
    },
    history: {
      replaceState(_state: unknown, _title: string, nextAddress: string) {
        cleanedAddress = nextAddress;
      },
    },
    __alethicalEmailLink: undefined as
      | Readonly<{
          tokenHash: string | null;
          type: string | null;
          pendingReference: string | null;
        }>
      | undefined,
  };

  runInNewContext(source, { URLSearchParams, window: pageWindow });
  return { cleanedAddress, memory: pageWindow.__alethicalEmailLink };
}

function runForgotPasswordBootstrap(body: string, storageThrows = false) {
  const source = body.match(
    /<script id="alethical-forgot-password-bootstrap">([\s\S]*?)<\/script>/,
  )?.[1];
  if (!source) throw new Error('forgot-password bootstrap was not found');

  const storage = new Map<string, string>();
  let replacedAddress = '';
  runInNewContext(source, {
    window: {
      sessionStorage: {
        setItem(key: string, value: string) {
          if (storageThrows) throw new Error('storage unavailable');
          storage.set(key, value);
        },
      },
      location: {
        replace(nextAddress: string) {
          replacedAddress = nextAddress;
        },
      },
    },
  });
  return { replacedAddress, storage };
}

describe('private email-link page shell', () => {
  it.each([
    ['/confirm', 'private-confirmation', 'signup'],
    ['/reset', 'private-reset', 'recovery'],
  ])('protects the one-use secret before the app starts on %s', async (path, tokenHash, type) => {
    stubNetwork(() => ({ status: 500 }));

    const { body, headers, status } = await serve({ path });

    expect(status).toBe(200);
    expect(headers.get('Cache-Control')).toBe('no-store');
    expect(headers.get('Vercel-Cache-Tag')).toBeUndefined();
    expect(headers.get('Referrer-Policy')).toBe('no-referrer');
    expect(headers.get('X-Robots-Tag')).toBe('noindex, nofollow');
    expect(body).toContain('window.__alethicalEmailLink');
    expect(body).toContain('window.history.replaceState');
    expect(body).toContain('token_hash');
    expect(body).toContain('pending');
    expect(body.indexOf('window.__alethicalEmailLink')).toBeLessThan(
      body.indexOf('/_expo/static/js/web/index-abc.js'),
    );
    expect(body).not.toContain(tokenHash);
    expect(body).not.toContain('opaque-pending-action');
    expect(body).not.toContain('https://api.alethical.com');
    expect(body).not.toContain('https://fonts.googleapis.com');
    expect(body).not.toContain('https://static.cloudflareinsights.com');
    expect(body).not.toContain('public-speed-token');
    expect(vi.mocked(fetch)).not.toHaveBeenCalled();
  });

  it.each([
    {
      name: 'one-use token hash',
      address:
        '/confirm?kept=query#token_hash=private-confirmation&type=signup&pending=opaque-pending&kept=hash',
      cleanedAddress: '/confirm?kept=query#kept=hash',
      memory: {
        tokenHash: 'private-confirmation',
        type: 'signup',
        pendingReference: 'opaque-pending',
      },
    },
    {
      name: 'query-string token that has already reached the server',
      address:
        '/confirm?token_hash=private-query-token&type=signup&pending=private-query-pending&kept=query',
      cleanedAddress: '/confirm?kept=query',
      memory: { tokenHash: null, type: null, pendingReference: null },
    },
    {
      name: 'PKCE code and verifier',
      address: '/confirm?code=private-code&kept=query#code_verifier=private-verifier&kept=hash',
      cleanedAddress: '/confirm?kept=query#kept=hash',
      memory: { tokenHash: null, type: null, pendingReference: null },
    },
    {
      name: 'implicit access and refresh tokens',
      address:
        '/reset#access_token=private-access&refresh_token=private-refresh&token_type=bearer&expires_in=3600&expires_at=999999&type=recovery',
      cleanedAddress: '/reset',
      memory: { tokenHash: null, type: 'recovery', pendingReference: null },
    },
    {
      name: 'provider tokens',
      address:
        '/confirm?provider_token=private-provider&kept=query#provider_refresh_token=private-provider-refresh&kept=hash',
      cleanedAddress: '/confirm?kept=query#kept=hash',
      memory: { tokenHash: null, type: null, pendingReference: null },
    },
    {
      name: 'provider error details',
      address:
        '/confirm?error=access_denied&error_code=otp_expired&kept=query#error_description=private-description&kept=hash',
      cleanedAddress: '/confirm?kept=query#kept=hash',
      memory: { tokenHash: null, type: null, pendingReference: null },
    },
  ])('removes $name from both address parts before the app runs', async (testCase) => {
    stubNetwork(() => ({ status: 500 }));
    const { body } = await serve({ path: testCase.address.split(/[?#]/, 1)[0] });

    const result = runEmailLinkBootstrap(body, testCase.address);

    expect(result.cleanedAddress).toBe(testCase.cleanedAddress);
    expect(result.memory?.tokenHash).toBe(testCase.memory.tokenHash);
    expect(result.memory?.type).toBe(testCase.memory.type);
    expect(result.memory?.pendingReference).toBe(testCase.memory.pendingReference);
  });

  it('drops an unusual fragment when it contains a sign-in secret', async () => {
    stubNetwork(() => ({ status: 500 }));
    const { body } = await serve({ path: '/confirm' });

    const result = runEmailLinkBootstrap(
      body,
      '/confirm?kept=query#section?%61ccess_token=private-access',
    );

    expect(result.cleanedAddress).toBe('/confirm?kept=query');
  });
});

describe('retired forgot-password address', () => {
  it('opens the existing Forgot password panel before the app starts', async () => {
    stubNetwork(() => ({ status: 500 }));

    const { body, headers, status } = await serve({ path: '/forgot-password' });
    const result = runForgotPasswordBootstrap(body);

    expect(status).toBe(200);
    expect(headers.get('Cache-Control')).toBe('no-store');
    expect(headers.get('Vercel-Cache-Tag')).toBeUndefined();
    expect(headers.get('X-Robots-Tag')).toBe('noindex, nofollow');
    expect(body.indexOf('alethical-forgot-password-bootstrap')).toBeLessThan(
      body.indexOf('/_expo/static/js/web/index-abc.js'),
    );
    expect(result.storage.get('alethical.openSignIn')).toBe('forgot');
    expect(result.replacedAddress).toBe('/#auth_screen=forgot');
    expect(vi.mocked(fetch)).not.toHaveBeenCalled();
  });

  it('keeps the Forgot password destination when browser storage rejects the write', async () => {
    stubNetwork(() => ({ status: 500 }));

    const { body } = await serve({ path: '/forgot-password' });
    const result = runForgotPasswordBootstrap(body, true);

    expect(result.storage.size).toBe(0);
    expect(result.replacedAddress).toBe('/#auth_screen=forgot');
  });
});

/** Every entry in the served data block, as the app's own reader parses it. */
function servedProfileData(body: string): {
  key: unknown[];
  payload: Record<string, unknown>;
  validatedAgeMs?: number;
}[] {
  const block = body.match(
    /<script type="application\/json" id="alethical-page-data">([\s\S]*?)<\/script>/,
  )?.[1];
  if (!block) return [];
  return JSON.parse(block);
}

describe('first-response page tags', () => {
  it('gives a bill its own title and leaves the app body intact', async () => {
    stubNetwork((url) =>
      url.endsWith('/votes')
        ? { status: 200, payload: { data: [], page: { has_more: false } } }
        : {
            status: 200,
            payload: {
              data: {
                id: '94-2025-HF719',
                companion: { id: '94-2025-SF390', code: 'SF 390' },
                versions: [{ version_code: '2', is_current: true }],
                summary_source_version: { version_code: '2' },
                ai_analysis: {
                  short_title: 'Statewide Capital Projects and Bonding Bill',
                  summary: 'Authorizes borrowing for public buildings. More detail follows.',
                  citations: [
                    {
                      id: 'laws.1.1.0-0',
                      label: 'Art. 1, Sec. 1 · Capital improvement appropriations',
                      url: 'https://www.revisor.mn.gov/bills/94/2025/0/HF/719/versions/2/',
                      excerpt: 'Money is appropriated for public purposes.',
                      section_id: 'laws.1.1.0',
                      section_order: 1,
                    },
                  ],
                },
              },
            },
          },
    );

    const { body, headers, status } = await serve({ path: '/bills/94-2025-HF719' });

    expect(status).toBe(200);
    expect(body).toContain(
      '<title>HF 719 (2025): Statewide Capital Projects and Bonding Bill | Alethical</title>',
    );
    expect(body).toContain('rel="canonical" href="https://www.alethical.com/bills/94-2025-HF719"');
    // Robots and people get the same page: the app still loads from this HTML,
    // and the snapshot sits inside its mount point, which React clears on render.
    expect(body).toContain(
      '<div id="root"><!--alethical:page-snapshot--><div class="page-snapshot">',
    );
    expect(body).toContain('<h1>Statewide Capital Projects and Bonding Bill</h1>');
    expect(body).toContain('Authorizes borrowing for public buildings.');
    // The summary sentence adds to the title, so search result and share card
    // both carry it (§26).
    expect(body).toContain(
      '<meta property="og:description" content="Authorizes borrowing for public buildings." />',
    );
    expect(body).toContain(
      '<meta name="description" content="Authorizes borrowing for public buildings." />',
    );
    // The twin bill in the other chamber is linked from the first response.
    expect(body).toContain('href="/bills/94-2025-SF390"');
    expect(body).toContain('Companion bill SF 390');
    expect(body).toContain('<h2>Cited sections</h2>');
    expect(body).toContain('href="/bills/94-2025-HF719?tab=text#ft-laws.1.1.0-1"');
    expect(body).toContain('/_expo/static/js/web/index-abc.js');
    expect(body).toContain('<link rel="stylesheet" href="/fonts.css" />');
    // The whole header, not one directive: the stale window is now a data
    // freshness window, because this response carries the records it read
    // (#1966). A reader must not be shown records a person has corrected, so a
    // week here would keep a withdrawn committee link readable for a week.
    expect(headers.get('Cache-Control')).toBe(
      'public, max-age=0, s-maxage=300, stale-while-revalidate=300, stale-if-error=300',
    );
    expect(headers.get('X-Robots-Tag')).toBeUndefined();
    expect(readPageShell).toHaveBeenCalledTimes(1);
    expect(vi.mocked(fetch)).not.toHaveBeenCalledWith(
      expect.stringContaining('/index.html'),
      expect.anything(),
    );
  });

  it('links a reviewed person from the resolved legislator slug, including UUID entry', async () => {
    const calls: string[] = [];
    stubNetwork((url) => {
      calls.push(url);
      if (url.includes('/people/for-legislator/')) {
        expect(url).toBe('https://api.alethical.com/api/v1/people/for-legislator/aisha-gomez');
        return {
          status: 200,
          payload: {
            id: publicPersonId,
            name: 'Aisha Gomez',
            profileUrl: `/people/${publicPersonId}`,
          },
        };
      }
      return {
        status: 200,
        payload: {
          data: url.includes('/bills?')
            ? []
            : {
                slug: 'aisha-gomez',
                full_name: 'Aisha Gomez',
                current_service: { chamber: 'house', district: { code: '62A' } },
              },
        },
      };
    });
    const redirect = await serve({ path: '/legislators/8c31565f-e674-462d-b71f-a1d1ebcc' });
    expect(redirect.status).toBe(301);
    expect(calls.some((url) => url.includes('/people/for-legislator/aisha-gomez'))).toBe(true);
    const { body, status } = await serve({ path: '/legislators/aisha-gomez' });
    expect(status).toBe(200);
    expect(body).toContain('Elections and service over time');
    expect(body).toContain(
      `href="/people/${publicPersonId}?legislator=aisha-gomez">View person profile</a>`,
    );
  });

  it.each([404, 503, 'invalid-link', 'missing-identity'] as const)(
    'keeps a legislator readable when its optional person link is %s',
    async (fault) => {
      stubNetwork((url) => {
        if (url.includes('/people/for-legislator/'))
          return typeof fault === 'number'
            ? { status: fault }
            : {
                status: 200,
                payload: {
                  id: fault === 'missing-identity' ? '' : publicPersonId,
                  name: 'Aisha Gomez',
                  profileUrl:
                    fault === 'invalid-link'
                      ? 'https://elsewhere.example/'
                      : `/people/${publicPersonId}`,
                },
              };
        return {
          status: 200,
          payload: {
            data: url.includes('/bills?')
              ? []
              : {
                  slug: 'aisha-gomez',
                  full_name: 'Aisha Gomez',
                  current_service: { chamber: 'house' },
                },
          },
        };
      });
      const { body, status } = await serve({ path: '/legislators/aisha-gomez' });
      expect(status).toBe(200);
      expect(body).toContain('<h1>Rep. Aisha Gomez</h1>');
      expect(body).not.toContain('View person profile');
      expect(body).not.toContain('elsewhere.example');
    },
  );

  it('names a legislator, and forwards a UUID address to their readable one', async () => {
    const calls: string[] = [];
    stubNetwork((url) => {
      calls.push(url);
      return {
        status: 200,
        payload: {
          data: {
            slug: 'aisha-gomez',
            full_name: 'Aisha Gomez',
            biography: 'Community organizer and small business owner.',
            current_service: { chamber: 'house', district: { code: '62A' } },
            service_history: {
              term: 4,
              periods: [{ chamber: 'house', initial_year: 2018, reelection_years: [] }],
            },
          },
        },
      };
    });

    // The UUID is a second address for one person. Search Console listed such
    // addresses as duplicates while each carried the canonical link, so the
    // answer is now a permanent forward that keeps the view asked for (§28).
    const forwarded = await serve({
      path: '/legislators/8c31565f-e674-462d-b71f-a1d1ebcc',
      tab: 'money',
    });
    expect(forwarded.status).toBe(301);
    expect(forwarded.headers.get('Location')).toBe(
      'https://www.alethical.com/legislators/aisha-gomez?tab=money',
    );

    const { body } = await serve({ path: '/legislators/aisha-gomez' });

    expect(body).toContain(
      '<title>Rep. Aisha Gomez, Minnesota House District 62A | Alethical</title>',
    );
    // The served page names the member in its search line and keeps the card's
    // own line generic, so no 2 of the 200 profiles read alike to a search engine.
    expect(body).toContain(
      '<meta name="description" content="See Rep. Aisha Gomez’s committee assignments, chief-authored bills, and contact information in the Minnesota Legislature." />',
    );
    expect(body).toContain(
      '<meta property="og:description" content="Committee assignments, chief-authored bills, and contact information" />',
    );
    expect(body).toContain(
      'rel="canonical" href="https://www.alethical.com/legislators/aisha-gomez"',
    );
    expect(body).toContain('<h1>Rep. Aisha Gomez</h1>');
    expect(body).toContain('House District 62A');
    expect(body).toContain('<h2>Biography</h2>');
    expect(body).toContain('Community organizer and small business owner.');
    expect(body).toContain('Elected to the House: 2018');
    expect(body).toContain('Term: 4th');
    // The same fields the profile screen asks for (`getLegislatorFromApi`), so the
    // record read here is the record handed on below, and the app makes no second
    // request for it.
    expect(calls[0]).toContain(
      'include=current_service,committees,stats,service_history,campaign_committees',
    );
    const served = servedProfileData(body);
    expect(served.map((entry) => entry.key)).toEqual([['legislator', 'aisha-gomez']]);
    expect(served[0].payload.full_name).toBe('Aisha Gomez');
    // A member's record is a dated read here: no age travels with it.
    expect(served[0]).not.toHaveProperty('validatedAgeMs');
  });

  it('asks for a sitting member’s portrait in the head, so it arrives with the page', async () => {
    stubNetwork((url) => {
      if (url.includes('/bills?')) return { status: 200, payload: { data: [] } };
      return {
        status: 200,
        payload: {
          data: {
            slug: 'aisha-gomez',
            full_name: 'Aisha Gomez',
            current_service: {
              chamber: 'house',
              photo_url: 'https://www.house.mn.gov/hinfo/memberimg/62A.jpg',
            },
          },
        },
      };
    });
    const { body } = await serve({ path: '/legislators/aisha-gomez' });
    expect(body).toContain(
      '<link rel="preload" as="image" href="https://www.house.mn.gov/hinfo/memberimg/62A.jpg" />',
    );
  });

  it('asks for no portrait when the member holds no seat or the address is not https', async () => {
    for (const service of [
      { chamber: null, photo_url: 'https://www.house.mn.gov/hinfo/memberimg/62A.jpg' },
      { chamber: 'house', photo_url: 'http://insecure.example/62A.jpg' },
      { chamber: 'house', photo_url: null },
    ]) {
      stubNetwork((url) => {
        if (url.includes('/bills?')) return { status: 200, payload: { data: [] } };
        return {
          status: 200,
          payload: {
            data: { slug: 'aisha-gomez', full_name: 'Aisha Gomez', current_service: service },
          },
        };
      });
      const { body } = await serve({ path: '/legislators/aisha-gomez' });
      expect(body).not.toContain('as="image"');
    }
  });

  it('hands a money-tab address its money answer with its age, and the record with none', async () => {
    const calls: string[] = [];
    stubNetwork((url) => {
      calls.push(url);
      if (url.includes('/campaign-finance?year=2025')) {
        return {
          status: 200,
          age: 90,
          payload: {
            data: {
              legislator_id: 'aisha-gomez',
              year: 2025,
              link_state: 'confirmed',
              release_id: 'release-1',
              current_claim_validated_at: '2026-09-17T12:00:00Z',
              committees: [],
            },
          },
        };
      }
      if (url.includes('/bills?')) return { status: 200, payload: { data: [] } };
      return {
        status: 200,
        payload: {
          data: {
            slug: 'aisha-gomez',
            full_name: 'Aisha Gomez',
            current_service: { chamber: 'house' },
          },
        },
      };
    });

    const { body, status } = await serve({
      path: '/legislators/aisha-gomez',
      tab: 'money',
      year: '2025',
    });

    expect(status).toBe(200);
    // Read alongside the record, not after it: 3 reads, one round trip.
    expect(calls.filter((url) => url.includes('/campaign-finance?year=2025'))).toHaveLength(1);
    const served = servedProfileData(body);
    expect(served.map((entry) => entry.key)).toEqual([
      ['legislator', 'aisha-gomez'],
      ['legislator-campaign-money', 'aisha-gomez', 2025],
    ]);
    // Whose committee this is expires, so the answer carries how old it already was.
    expect(served[1].validatedAgeMs).toBe(90_000);
    expect(served[1].payload.year).toBe(2025);
  });

  it('keeps a money-tab profile readable, with no money seed, when the money read fails', async () => {
    stubNetwork((url) => {
      if (url.includes('/campaign-finance?year=')) return { status: 503 };
      if (url.includes('/bills?')) return { status: 200, payload: { data: [] } };
      return {
        status: 200,
        payload: {
          data: {
            slug: 'aisha-gomez',
            full_name: 'Aisha Gomez',
            current_service: { chamber: 'house' },
          },
        },
      };
    });

    const { body, status } = await serve({ path: '/legislators/aisha-gomez', tab: 'money' });

    expect(status).toBe(200);
    expect(body).toContain('<h1>Rep. Aisha Gomez</h1>');
    expect(servedProfileData(body).map((entry) => entry.key[0])).toEqual(['legislator']);
  });

  it('asks for no money answer on a profile address that does not name the money tab', async () => {
    const calls: string[] = [];
    stubNetwork((url) => {
      calls.push(url);
      if (url.includes('/bills?')) return { status: 200, payload: { data: [] } };
      return {
        status: 200,
        payload: {
          data: {
            slug: 'aisha-gomez',
            full_name: 'Aisha Gomez',
            current_service: { chamber: 'house' },
          },
        },
      };
    });
    await serve({ path: '/legislators/aisha-gomez' });
    expect(calls.some((url) => url.includes('/campaign-finance'))).toBe(false);
  });

  it('serves the current chief-authored bill links with the member profile', async () => {
    stubNetwork((url) => {
      if (url.includes('/bills?')) {
        expect(url).toContain('/legislators/aisha-gomez/bills?limit=2&offset=0&role=chief_author');
        return {
          status: 200,
          payload: {
            data: [{ id: '94-2025-HF719', ai_analysis: { short_title: 'Capital projects' } }],
          },
        };
      }
      return {
        status: 200,
        payload: {
          data: {
            slug: 'aisha-gomez',
            full_name: 'Aisha Gomez',
            current_service: { chamber: 'house' },
          },
        },
      };
    });

    const { body, status } = await serve({ path: '/legislators/aisha-gomez' });

    expect(status).toBe(200);
    expect(body).toContain('<h2>Chief-Authored Bills</h2>');
    expect(body).toContain('href="/bills/94-2025-HF719"');
    expect(body).toContain('Capital projects');
  });

  it.each([404, 503])(
    'keeps a valid profile readable when its bill list returns %s',
    async (code) => {
      stubNetwork((url) =>
        url.includes('/bills?')
          ? { status: code }
          : {
              status: 200,
              payload: {
                data: {
                  slug: 'aisha-gomez',
                  full_name: 'Aisha Gomez',
                  current_service: { chamber: 'house' },
                },
              },
            },
      );

      const { body, status, headers } = await serve({ path: '/legislators/aisha-gomez' });

      expect(status).toBe(200);
      expect(body).toContain('<h1>Rep. Aisha Gomez</h1>');
      expect(body).not.toContain('<h2>Chief-Authored Bills</h2>');
      expect(body).not.toContain('No chief-authored bills');
      expect(headers.get('X-Robots-Tag')).toBeUndefined();
    },
  );

  it.each([
    ['/about', 'TRUTH, UNCONCEALED', 'Facts before opinions'],
    ['/services', 'Political intelligence', 'Campaign-finance research'],
    ['/about/contact', 'Contact us', 'mailto:'],
  ])('serves %s with its own readable body and no data request', async (path, heading, text) => {
    const fetch = vi.fn();
    vi.stubGlobal('fetch', fetch);
    const response = await serve({ path });
    expect(response.status).toBe(200);
    expect(response.body).toContain(heading);
    expect(response.body).toContain(text);
    expect(response.body).not.toContain('Home snapshot from shell');
    expect(response.body).not.toContain('<form');
    expect(response.body).toContain(`rel="canonical" href="https://www.alethical.com${path}"`);
    expect(response.headers.get('X-Robots-Tag')).toBeUndefined();
    expect(response.body).not.toContain('content="noindex');
    expect(fetch).not.toHaveBeenCalled();
  });

  it('keeps the services response public with its approved examples and contact path', async () => {
    const fetch = vi.fn();
    vi.stubGlobal('fetch', fetch);
    const response = await serve({ path: '/services' });
    expect(response.status).toBe(200);
    expect(response.body).toContain(
      '<title>Political intelligence and campaign services | Alethical</title>',
    );
    expect(response.body).toContain('Already helping campaigns get started');
    expect(response.body).toContain('href="mailto:angel@alethical.com?cc=ask@alethical.com"');
    expect(response.body).toContain('href="https://forwardcoalition.com/candidates"');
    for (const name of [
      'Aaron Brutger',
      'Kris Babler',
      'Jay Reeves',
      'Trent Dilks',
      'Denise Slipy',
      'Tara Killen',
    ]) {
      expect(response.body).toContain(name);
    }
    expect(response.body).toContain('IN DEVELOPMENT');
    expect(response.body).not.toContain('Trina Swanson');
    expect(response.headers.get('X-Robots-Tag')).toBeUndefined();
    expect(fetch).not.toHaveBeenCalled();
  });

  it('serves a static page without asking the data service anything', async () => {
    const calls: string[] = [];
    stubNetwork((url) => {
      calls.push(url);
      return { status: 500 };
    });

    expect((await serve({ path: '/privacy' })).body).toContain(
      '<title>Privacy Policy | Alethical</title>',
    );
    expect((await serve({ path: '/site-metrics' })).body).toContain(
      '<title>Site Metrics | Alethical</title>',
    );
    expect((await serve({ path: '/privacy' })).body).toContain('<h1>Privacy Policy</h1>');
    expect(calls).toHaveLength(0);
    expect(readPageShell).toHaveBeenCalledTimes(1);
  });

  // The /blog page moved out of the money section on 20 Aug 2026 (#1698), off
  // /reports on the morning of 27 Aug 2026 and off /reading that evening. The
  // server looks its wording up by path string, so a mismatch between the
  // route's new path and the wording table's key would compile fine and serve a
  // page with no title at all. All 3 old addresses are checked because a host
  // with no forwards still has to serve them, and each one serves the /blog
  // canonical rather than its own.
  it('titles the /blog page at its own address, and at all 3 old ones', async () => {
    stubNetwork(() => ({ status: 500 }));

    for (const path of ['/blog', '/read', '/reading', '/reports', '/money/reports']) {
      const { body, status } = await serve({ path });
      expect(status).toBe(200);
      // The tab carries the page's own name, because the page shows no title.
      expect(body).toContain(
        `<title>${READ_PAGE_NAME.replaceAll('&', '&amp;')} | Alethical</title>`,
      );
      expect(body).toContain('<link rel="canonical" href="https://www.alethical.com/blog"');
    }
  });

  // Issue #1760: our own writing was the one thing on the site that reached a
  // search engine only after a crawler had run the app, while every bill page
  // sent its text straight away. These two checks are the `curl` measurement in
  // the issue, run on every pull request, because a silent reopening is exactly
  // how the gap arrived.
  it('sends the /blog page its groups, newest 3 Short posts and archive link', async () => {
    const calls: string[] = [];
    stubNetwork((url) => {
      calls.push(url);
      return { status: 500 };
    });

    const { body, status } = await serve({ path: '/blog' });

    expect(status).toBe(200);
    expect(body).toContain(`<h1>${READ_PAGE_NAME.replaceAll('&', '&amp;')}</h1>`);
    expect(body).toContain(
      'Articles, research, debates and guides that help you understand Minnesota government',
    );
    expect(publishedResearch().length).toBeGreaterThan(1);
    const newest = new Set(newestShortPosts().map((piece) => piece.slug));
    for (const piece of publishedResearch()) {
      if (piece.format === 'short-post' && !newest.has(piece.slug)) {
        expect(body).not.toContain(`href="${piecePath(piece)}"`);
        continue;
      }
      // Each piece's own folder, so a crawler is never sent to an address the
      // router rejects.
      expect(body).toContain(`href="${piecePath(piece)}"`);
      expect(body).toContain(piece.title);
    }
    expect(body).toContain('href="/blog/short-posts"');
    // Read from the registry the server already holds, so no data call.
    expect(calls).toHaveLength(0);
  });

  it('serves the published Short posts archive and topic words in the first response', async () => {
    stubNetwork(() => ({ status: 500 }));
    const archive = await serve({ path: '/blog/short-posts' });
    expect(archive.status).toBe(200);
    expect(archive.body).toContain('<h1>Articles</h1>');
    expect(archive.body).toContain('2 records do not always mean 2 donations');
    expect(archive.body).not.toContain('noindex');

    const topic = await serve({ path: '/blog/topics/campaign-finance' });
    expect(topic.status).toBe(200);
    expect(topic.body).toContain('<h1>Campaign finance</h1>');
    for (const slug of [
      'realtor-pacs-shared-candidates',
      'committee-officers-and-the-firms-they-pay',
    ]) {
      expect(topic.body).toContain(
        `href="/blog/research/${slug}?from=${encodeURIComponent(`/blog/topics/campaign-finance?post=${slug}`)}"`,
      );
    }
    expect(topic.body.match(/class="ps-record-label"/g)).toHaveLength(6);
    const topicPieces = publishedResearch().filter((piece) =>
      piece.topics?.includes('campaign-finance'),
    );
    const seen: string[] = [];
    const pageCount = topicPage('campaign-finance', 1).pageCount;
    for (let page = 1; page <= pageCount; page++) {
      const response =
        page === 1
          ? topic
          : await serve({ path: '/blog/topics/campaign-finance', page: String(page) });
      expect(response.status).toBe(200);
      const selection = topicPage('campaign-finance', page);
      expect(selection.items.length).toBeLessThanOrEqual(6);
      for (const piece of topicPieces) {
        const expected = selection.items.some((entry) => entry.slug === piece.slug);
        const source = `/blog/topics/campaign-finance?${page === 1 ? '' : `page=${page}&`}post=${piece.slug}`;
        expect(
          response.body.includes(`href="${piecePath(piece)}?from=${encodeURIComponent(source)}"`),
        ).toBe(expected);
        if (expected) seen.push(piece.slug);
      }
      if (page < pageCount)
        expect(response.body).toContain(`href="/blog/topics/campaign-finance?page=${page + 1}"`);
      if (page > 1) expect(response.body).toContain('Previous page');
    }
    expect(seen.sort()).toEqual(topicPieces.map((piece) => piece.slug).sort());
    expect(topic.body).toContain(
      '<link rel="canonical" href="https://www.alethical.com/blog/topics/campaign-finance"',
    );

    const absent = await serve({
      path: '/blog/short-posts',
      page: String(shortPostsPage(1).pageCount + 1),
    });
    expect(absent.status).toBe(404);
  });

  it('sends a piece its whole body, not only its title', async () => {
    const calls: string[] = [];
    stubNetwork((url) => {
      calls.push(url);
      return { status: 500 };
    });

    const piece = MONEY_ONLY_GOES_ONE_WAY;
    const { body, headers, status } = await serve({ path: `/blog/research/${piece.slug}` });

    expect(status).toBe(200);
    expect(calls).toHaveLength(0);
    expect(body).toContain(`<h1 class="ps-article-title">${piece.title}</h1>`);
    expect(body).toContain('PUBLISHED AUG 20, 2026 · RECORDS THROUGH JUL 20, 2026');

    // Every sentence, bullet and section heading, read out of the registry so
    // the check cannot go stale against a piece the team later revises.
    for (const section of piece.sections) {
      expect(body).toContain(escapeHtml(section.heading));
    }
    const sentences = [piece.shortVersion, ...piece.sections.map((section) => section.blocks)]
      .flat()
      .flatMap((block) => {
        if (block.kind === 'paragraph') return [researchRunsText(block.runs)];
        if (block.kind === 'bullets') return block.items.map((item) => researchRunsText(item));
        // A note's sentence must reach the first response like any other prose.
        if (block.kind === 'note') return [block.text];
        return block.rows.flat();
      });
    expect(sentences.length).toBeGreaterThan(40);
    const visibleBody = body.replace(/<[^>]+>/g, '');
    for (const sentence of sentences) {
      expect(visibleBody).toContain(escapeHtml(sentence));
    }
    for (const source of piece.sources) {
      expect(body).toContain(escapeHtml(researchSourceText(source)));
    }

    // Every published piece is visible to search engines from the day it posts
    // (25 Aug 2026), so a posted piece carries no skip instruction and
    // does carry a canonical address.
    expect(piece.indexed).toBe(true);
    expect(headers.get('X-Robots-Tag')).toBeUndefined();
    expect(body).not.toContain('<meta name="robots" content="noindex" />');
    expect(body).toContain(
      '<link rel="canonical" href="https://www.alethical.com/blog/research/the-money-only-goes-one-way" />',
    );
    // Rule 13 keeps a piece's claims out of its share preview and tags.
    const head = body.slice(0, body.indexOf('</head>'));
    expect(head).toContain('Published Aug 20, 2026 · records through Jul 20, 2026.');
    expect(head).not.toContain('Six organizations');
  });

  // The guide is the first piece whose closing block carries several links in one
  // sentence, so this is where "named and linked at its source" is measured for
  // the shape that holds most of them (grounded-answers rule 5, rule 13).
  it('sends a guide its whole body and every one of its source links', async () => {
    const calls: string[] = [];
    stubNetwork((url) => {
      calls.push(url);
      return { status: 500 };
    });

    const guide = WHO_HAS_TO_REPORT_THEIR_MONEY;
    const { body, headers, status } = await serve({ path: piecePath(guide) });

    expect(status).toBe(200);
    expect(calls).toHaveLength(0);
    expect(body).toContain(`<h1 class="ps-article-title">${guide.title}</h1>`);
    // Kind, minutes and 1 date. No second date, and no piece number.
    expect(body).toContain('5 MIN · PUBLISHED AUGUST 2026');
    expect(body).not.toContain('RECORDS THROUGH');
    expect(body).not.toContain('piece 1');
    // The source-aware return link names the set only when a reader came from it.

    for (const section of guide.sections) {
      expect(body).toContain(escapeHtml(section.heading));
    }
    const sentences = [...(guide.intro ?? []), ...guide.sections.flatMap((s) => s.blocks)].flatMap(
      (block) => {
        if (block.kind === 'paragraph') return [researchRunsText(block.runs)];
        if (block.kind === 'bullets') return block.items.map((item) => researchRunsText(item));
        return [];
      },
    );
    expect(sentences.length).toBeGreaterThan(20);
    const visibleBody = body.replace(/<[^>]+>/g, '');
    for (const sentence of sentences) {
      expect(visibleBody).toContain(escapeHtml(sentence));
    }

    // Every address the sources block holds, as a real anchor: 8 at the Board and
    // 3 at the statutes.
    const hrefs = (guide.sourceRuns ?? [])
      .flat()
      .filter((run) => run.kind === 'externalLink')
      .map((run) => (run as { href: string }).href);
    expect(hrefs).toHaveLength(11);
    for (const href of hrefs) {
      expect(body).toContain(`<a href="${escapeHtml(href)}">`);
    }
    expect(hrefs.filter((href) => new URL(href).hostname === 'cfb.mn.gov')).toHaveLength(8);
    expect(hrefs.filter((href) => new URL(href).hostname === 'www.revisor.mn.gov')).toHaveLength(3);

    expect(guide.indexed).toBe(true);
    expect(headers.get('X-Robots-Tag')).toBeUndefined();
    expect(body).toContain(
      '<link rel="canonical" href="https://www.alethical.com/blog/guides/who-has-to-report-their-money" />',
    );
    // Title and dates only in the share card: no figure and no claim. The search
    // line describes the guide's own subject, handed in by this response because
    // the sentence lives on the full piece record rather than on the light index
    // the browser loads (§28.8).
    const head = body.slice(0, body.indexOf('</head>'));
    expect(head).toContain('<meta property="og:description" content="Published August 2026." />');
    expect(head).toContain(
      `<meta name="description" content="${escapeHtml(guide.searchDescription!)}" />`,
    );
    expect(guide.searchDescription).toContain('Minnesota');
    expect(head).not.toContain('$66,750');
  });

  // A piece answers on 1 address. The other folder is an absent page, not a
  // second way in.
  it('serves a missing page for a piece asked for under the wrong folder', async () => {
    stubNetwork(() => ({ status: 500 }));

    for (const path of [
      '/blog/research/who-has-to-report-their-money',
      '/blog/guides/the-money-only-goes-one-way',
      '/reading/research/who-has-to-report-their-money',
      '/reading/guides/the-money-only-goes-one-way',
      '/reports/who-has-to-report-their-money',
    ]) {
      const { body, status } = await serve({ path });
      expect(status).toBe(404);
      expect(body).toContain('<title>Page not found | Alethical</title>');
    }
  });

  it('still treats an unknown or unpublished piece address as a missing page', async () => {
    stubNetwork(() => ({ status: 500 }));

    for (const path of [
      '/blog/research/no-such-piece',
      '/blog/guides/no-such-guide',
      '/blog/sets/no-such-set',
    ]) {
      const { body, status } = await serve({ path });
      expect(status).toBe(404);
      expect(body).toContain('<title>Page not found | Alethical</title>');
      expect(body).not.toContain('Six organizations');
    }
  });

  // The one posted piece is served in full at both addresses it used to answer
  // on, so a host without vercel.json's forwards still opens it.
  it('serves the posted piece at both of its old addresses too', async () => {
    stubNetwork(() => ({ status: 500 }));

    const piece = MONEY_ONLY_GOES_ONE_WAY;
    for (const path of [`/reports/${piece.slug}`, `/money/reports/${piece.slug}`]) {
      const { body, status } = await serve({ path });
      expect(status).toBe(200);
      expect(body).toContain(`<h1 class="ps-article-title">${piece.title}</h1>`);
    }
  });

  it.each([
    '/traffic',
    '/admin/political-ads',
    '/money/ads',
    '/money/ads/guide',
    '/money/ads/files/old',
    '/money/ads/folders/old',
    '/money/ads/agencies/old',
    '/money/ads/stations/old',
  ])('serves the normal missing-page response for retired address %s', async (path) => {
    stubNetwork(() => ({ status: 500 }));

    const { body, headers, status } = await serve({ path });

    expect(status).toBe(404);
    expect(headers.get('Location')).toBeUndefined();
    expect(body).toContain('<title>Page not found | Alethical</title>');
    expect(body).toContain('<h1>Couldn’t find that page</h1>');
  });

  it('serves the same fixed Find My Legislator introduction before the app loads', async () => {
    const calls: string[] = [];
    stubNetwork((url) => {
      calls.push(url);
      return { status: 500 };
    });

    const { body, status } = await serve({ path: '/find-my-legislator' });

    expect(status).toBe(200);
    expect(body).toContain('<h1>Find my legislator</h1>');
    expect(body).toContain(
      'Enter a full street address — a city or ZIP code alone can&#39;t identify your legislators',
    );
    expect(calls).toHaveLength(0);
  });

  it('never echoes a street address from an old Find My Legislator link into the served page', async () => {
    stubNetwork(() => ({ status: 500 }));

    for (const path of [
      '/find-my-legislator?address=12%20Private%20Home%20Ln%2C%20St%20Paul%2055101',
      '/find-my-legislator?house=64A&senate=64',
    ]) {
      const { body, status } = await serve({ path });
      expect(status).toBe(200);
      expect(body).toContain('<h1>Find my legislator</h1>');
      expect(body).not.toMatch(/Private Home|Private%20Home/i);
      // One canonical address for every form of the link.
      expect(body).toContain('href="https://www.alethical.com/find-my-legislator"');
      expect(body).not.toMatch(/canonical"[^>]*\?/);
    }
  });

  it('serves one crawlable Bills page with the same 10-record page size as the app', async () => {
    const calls: string[] = [];
    const bills = Array.from({ length: 10 }, (_, index) => {
      const fileNumber = index + 11;
      return {
        id: `94-2025-HF${fileNumber}`,
        file_type: 'HF',
        file_number: fileNumber,
        title: `Statutory title ${fileNumber}`,
        description: fileNumber === 12 ? 'Official short description' : undefined,
        official_url:
          fileNumber === 12
            ? 'https://www.revisor.mn.gov/bills/94/2025/0/HF/12/versions/1/'
            : undefined,
        summary_available: fileNumber !== 12,
        ai_analysis: { short_title: fileNumber === 12 ? null : `Plain title ${fileNumber}` },
      };
    });
    stubNetwork((url) => {
      calls.push(url);
      if (!url.includes('/bills?')) return { status: 200, payload: { data: [] } };
      return {
        status: 200,
        payload: {
          data: bills,
          page: { limit: 10, offset: 10, has_more: true, total: 25 },
        },
      };
    });

    const { body, status } = await serve({ path: '/bills', page: '2' });

    expect(status).toBe(200);
    // The list read, plus the 3 small reads for the page's own controls (#1996).
    expect(calls).toHaveLength(4);
    const list = calls.find((url) => url.includes('view=directory'));
    expect(list).toContain('/bills?');
    expect(list).toContain('scope=legislature');
    expect(list).toContain('sort=progress');
    expect(list).toContain('limit=10');
    expect(list).toContain('offset=10');
    expect(body).toContain('<h1>Search bills</h1>');
    expect(body).toContain('rel="canonical" href="https://www.alethical.com/bills?page=2"');
    expect(body.match(/href="\/bills\/94-2025-HF\d+"/g)).toHaveLength(10);
    expect(body).toContain('HF 11');
    expect(body).toContain('Plain title 11');
    expect(body).toContain('Official short description · Summary unavailable');
    expect(body).toMatch(
      /href="\/bills\/94-2025-HF12"[^]*?<\/a><a class="ps-record-detail" href="https:\/\/www\.revisor\.mn\.gov\/bills\/94\/2025\/0\/HF\/12\/"/,
    );
    expect(body).toContain('<a href="/bills">Previous</a>');
    expect(body).toContain('<a href="/bills?page=3">Next</a>');
    expect(body).not.toContain('Statutory title 11');
  });

  // A numbered page link never returns to a directory: /sitemap.xml already names
  // every numbered page, so a crawler reaches page 1,052 without walking there.
  it('pages a long Bills directory with Next alone and no numbered page links', async () => {
    stubNetwork(() => ({
      status: 200,
      payload: {
        data: Array.from({ length: 10 }, (_, index) => ({
          id: `94-2025-HF${index + 1}`,
          ai_analysis: { short_title: `Plain title ${index + 1}` },
        })),
        page: { limit: 10, offset: 0, has_more: true, total: 10_520 },
      },
    }));

    const { body } = await serve({ path: '/bills' });

    expect(body).toContain('<a href="/bills?page=2">Next</a>');
    expect(body).not.toMatch(/>Page \d+</);
  });

  it('normalises explicit resting Bills settings before deciding the page is filtered', async () => {
    stubNetwork(() => ({
      status: 200,
      payload: {
        data: [
          {
            id: '94-2025-HF5',
            ai_analysis: { short_title: 'A plain title' },
            session: {
              name: '94th Legislature 2025 First Special Session',
              year_start: 2025,
              year_end: 2025,
            },
          },
        ],
        page: { limit: 10, offset: 10, has_more: false, total: 11 },
      },
    }));

    const { body, status } = await serve({
      path: '/bills',
      page: '2',
      scope: 'legislature',
      sort: 'progress',
    });

    expect(status).toBe(200);
    expect(body).toContain('rel="canonical" href="https://www.alethical.com/bills?page=2"');
    expect(body).toContain('HF 5');
    expect(body).toContain('2025 First Special Session');
  });

  it('keeps regular and special-session bills with the same number distinct', async () => {
    stubNetwork(() => ({
      status: 200,
      payload: {
        data: [
          {
            id: '94-2025-HF5',
            ai_analysis: { short_title: 'Regular-session title' },
          },
          {
            id: '94-2025s1-HF5',
            ai_analysis: { short_title: 'Special-session title' },
            session: {
              name: '94th Legislature 2025 First Special Session',
              year_start: 2025,
              year_end: 2025,
            },
          },
        ],
        page: { limit: 10, offset: 0, has_more: false, total: 2 },
      },
    }));

    const { body, status } = await serve({ path: '/bills' });

    expect(status).toBe(200);
    expect(body).toContain('href="/bills/94-2025-HF5"');
    expect(body).toContain('href="/bills/94-2025s1-HF5"');
    expect(body).toContain('2025 First Special Session');
  });

  it('withholds the initial roster while the new term is pending verification', async () => {
    stubNetwork(() => ({
      status: 200,
      payload: {
        verification_pending: true,
        data: [],
        page: { limit: 250, offset: 0, has_more: false, total: null },
      },
    }));
    const { body, status } = await serve({ path: '/legislators' });
    expect(status).toBe(200);
    expect(body).not.toContain('<h1>Search legislators</h1>');
    expect(body).not.toContain('0 legislators');
  });

  it('serves one crawlable Legislators page after applying the app name sort and 12-record page size', async () => {
    const legislators = Array.from({ length: 13 }, (_, index) => {
      const number = String(index + 1).padStart(2, '0');
      return {
        id: `member-${number}`,
        slug: `member-${number}`,
        full_name: `Member ${number}`,
        current_service: {
          chamber: index % 2 === 0 ? 'house' : 'senate',
          district: { code: number },
        },
      };
    });
    stubNetwork(() => ({
      status: 200,
      payload: {
        data: legislators.reverse(),
        page: { limit: 250, offset: 0, has_more: false, total: 13 },
      },
    }));

    const { body, status } = await serve({ path: '/legislators', page: '2' });

    expect(status).toBe(200);
    expect(body).toContain('<h1>Search legislators</h1>');
    expect(body).toContain('rel="canonical" href="https://www.alethical.com/legislators?page=2"');
    expect(body.match(/href="\/legislators\/member-\d+"/g)).toHaveLength(1);
    expect(body).toContain('Member 13');
    expect(body).toContain('House · District 13');
    expect(body).toContain('<a href="/legislators">Previous</a>');
    expect(body).not.toContain('>Next</a>');
  });

  it('keeps filtered directory combinations out of the index without a canonical conflict', async () => {
    const calls: string[] = [];
    stubNetwork((url) => {
      calls.push(url);
      return { status: 500 };
    });

    const { body, headers, status } = await serve({ path: '/bills', q: 'water', page: '2' });

    expect(status).toBe(200);
    expect(body).not.toContain('rel="canonical"');
    expect(headers.get('X-Robots-Tag')).toBe('noindex');
    expect(body).toContain(
      '<div id="root"><!--alethical:page-snapshot--><!--/alethical:page-snapshot--></div>',
    );
    expect(calls).toHaveLength(0);
  });

  it('returns 404 for a directory page beyond the real last page', async () => {
    stubNetwork(() => ({
      status: 200,
      payload: {
        data: [],
        page: { limit: 10, offset: 10, has_more: false, total: 10 },
      },
    }));

    const { body, headers, status } = await serve({ path: '/bills', page: '2' });

    expect(status).toBe(404);
    expect(body).toContain('<title>Page not found | Alethical</title>');
    expect(body).not.toContain('rel="canonical"');
    expect(headers.get('X-Robots-Tag')).toBe('noindex');
  });

  it('returns 404 for a Legislators page beyond the real last page', async () => {
    stubNetwork(() => ({
      status: 200,
      payload: {
        data: Array.from({ length: 12 }, (_, index) => ({
          id: `member-${index + 1}`,
          full_name: `Member ${index + 1}`,
        })),
        page: { limit: 250, offset: 0, has_more: false, total: 12 },
      },
    }));

    const { body, headers, status } = await serve({ path: '/legislators', page: '2' });

    expect(status).toBe(404);
    expect(body).toContain('<title>Page not found | Alethical</title>');
    expect(headers.get('X-Robots-Tag')).toBe('noindex');
  });

  it('keeps a filtered Legislators address out of the index without a canonical conflict', async () => {
    const calls: string[] = [];
    stubNetwork((url) => {
      calls.push(url);
      return { status: 500 };
    });

    const { body, headers, status } = await serve({
      path: '/legislators',
      party: 'DFL',
      page: '2',
    });

    expect(status).toBe(200);
    expect(body).not.toContain('rel="canonical"');
    expect(headers.get('X-Robots-Tag')).toBe('noindex');
    expect(body).not.toContain('class="ps-records"');
    expect(calls).toHaveLength(0);
  });

  it('tells robots not to list an answer page, in a header and in the page', async () => {
    stubNetwork(() => ({ status: 500 }));

    const { headers, body } = await serve({
      path: '/ask',
      q: 'What would HF 719 fund?',
    });

    expect(headers.get('X-Robots-Tag')).toBe('noindex');
    expect(body).toContain('name="robots" content="noindex"');
    expect(body).toContain('<title>What would HF 719 fund? | Alethical</title>');
  });
});

describe('addresses that are not real pages', () => {
  // 10,471 bills means an unlimited supply of plausible-looking addresses. A 200
  // on every one of them is an unlimited supply of blank pages that look fine.
  it('returns 404 for a bill that does not exist', async () => {
    stubNetwork(() => ({ status: 404 }));

    const { status, body, headers } = await serve({ path: '/bills/94-2025-HF999999' });

    expect(status).toBe(404);
    expect(body).toContain('<title>Page not found | Alethical</title>');
    expect(body).not.toContain('rel="canonical"');
    // The app replaces this with its bill-specific missing state. The generic
    // snapshot is only for an address that is not a page shape at all.
    expect(body).toContain(
      '<div id="root"><!--alethical:page-snapshot--><!--/alethical:page-snapshot--></div>',
    );
    expect(headers.get('X-Robots-Tag')).toBe('noindex');
  });

  it('still serves a page when the shell has lost its snapshot slot', async () => {
    // The body text improves a page that already works, so its slot going missing
    // must not take the page down. A missing head marker still returns 503.
    readPageShell.mockResolvedValue(
      SHELL.replace(
        '<!--alethical:page-snapshot--><p>Home snapshot from shell</p><!--/alethical:page-snapshot-->',
        '',
      ),
    );
    stubNetwork(() => ({ status: 200, payload: { data: { id: '94-2025-HF719' } } }));

    const { status, body } = await serve({ path: '/bills/94-2025-HF719' });

    expect(status).toBe(200);
    expect(body).toContain('<title>HF 719 (2025) | Alethical</title>');
    expect(body).toContain('<div id="root"></div>');
    expect(body).not.toContain('page-snapshot');
  });

  // A filtered view of one free-text spelling, not a record: an indexable page
  // per spelling would put an unbounded set of thin pages in front of search
  // engines, and a page indexed under a name reads as a profile of whoever
  // carries it — the one thing this page may never be
  // (page-metadata-for-search-and-sharing-decisions.md §22, §20.5 rule 4).
  it('keeps a payments-under-a-name address out of the index, and stays readable when its read fails', async () => {
    const calls: string[] = [];
    stubNetwork((url) => {
      calls.push(url);
      return { status: 500 };
    });

    const { body, headers, status } = await serve({
      path: '/money/payments',
      name: 'Heat & Frost Insulators Local #34',
      role: 'contributor',
    });

    expect(status).toBe(200);
    expect(headers.get('X-Robots-Tag')).toBe('noindex');
    // A failed read is not cached as the page (issue 2068); the app fetches instead.
    expect(headers.get('Cache-Control')).toBe('no-store');
    expect(headers.get('Vercel-Cache-Tag')).toBeUndefined();
    expect(body).not.toContain('rel="canonical"');
    expect(body).toContain(
      '<title>Incoming payment records under the name “Heat &amp; Frost Insulators Local #34” | Alethical</title>',
    );
    expect(body).toContain(
      '<div id="root"><!--alethical:page-snapshot--><!--/alethical:page-snapshot--></div>',
    );
    // Exactly the app's own first request: 250 rows from the start.
    expect(calls).toHaveLength(1);
    expect(calls[0]).toContain(
      '/campaign-finance/payments-under-name?name=Heat+%26+Frost+Insulators+Local+%2334&role=contributor&limit=250&offset=0',
    );
  });

  it('serves a payments-under-a-name page its rows as text and hands the same page to the app', async () => {
    stubNetwork(() => ({
      status: 200,
      payload: {
        data: {
          name: 'Larsen, Mary Lu',
          role: 'contributor',
          release_id: 'release-9',
          state: 'reported',
          payments: [
            {
              recipient_name: '100 Percent Future Fund',
              recipient_registration_number: '41363',
              recipient_type: 'PCF',
              receipt_type: 'Contribution',
              amount: '250.0000',
              received_on: '2025-03-04',
              in_kind: 'N',
              year: 2025,
            },
          ],
          page: { limit: 250, offset: 0, has_more: false, total_payments: 1 },
          linkable_registration_numbers: ['41363'],
          fetched_at: '2026-09-01T12:00:00Z',
        },
      },
    }));

    const { body, headers, status } = await serve({
      path: '/money/payments',
      name: 'Larsen, Mary Lu',
      role: 'contributor',
    });

    expect(status).toBe(200);
    expect(headers.get('X-Robots-Tag')).toBe('noindex');
    expect(headers.get('Cache-Control')).not.toBe('no-store');
    expect(body).toContain('<h1>Incoming payment records under the name “Larsen, Mary Lu”</h1>');
    expect(body).toContain('100 Percent Future Fund');
    expect(body).toContain('$250');
    expect(body).toContain('Mar 4, 2025');
    // The committee link the interactive row offers, and only because this release holds it as a filer.
    expect(body).toContain('href="/money/committees/100-percent-future-fund-41363"');
    const served = servedProfileData(body);
    expect(served.map((entry) => entry.key)).toEqual([
      ['payments-under-name', 'Larsen, Mary Lu', 'contributor'],
    ]);
    expect(served[0].payload.release_id).toBe('release-9');
  });

  it('hands nothing on when the payments answer names a different spelling', async () => {
    stubNetwork(() => ({
      status: 200,
      payload: {
        data: {
          name: 'Larsen, Mary',
          role: 'contributor',
          release_id: 'release-9',
          state: 'reported',
          payments: [],
          page: { has_more: false },
        },
      },
    }));
    const { body, headers, status } = await serve({
      path: '/money/payments',
      name: 'Larsen, Mary Lu',
      role: 'contributor',
    });
    expect(status).toBe(200);
    expect(headers.get('Cache-Control')).toBe('no-store');
    expect(headers.get('Vercel-Cache-Tag')).toBeUndefined();
    expect(servedProfileData(body)).toEqual([]);
    expect(body).toContain(
      '<div id="root"><!--alethical:page-snapshot--><!--/alethical:page-snapshot--></div>',
    );
  });

  it('returns 404 for a payments-under-a-name address with no name or an unserved role', async () => {
    stubNetwork(() => ({ status: 500 }));
    expect((await serve({ path: '/money/payments' })).status).toBe(404);
    expect(
      (await serve({ path: '/money/payments', name: 'Facebook', role: 'employer' })).status,
    ).toBe(404);
  });

  it('returns 404 for an address with no page behind it', async () => {
    stubNetwork(() => ({ status: 500 }));
    const { status, body, headers } = await serve({ path: '/not-a-page' });

    expect(status).toBe(404);
    expect(body).toContain('<h1>Couldn’t find that page</h1>');
    expect(body).toContain('The address may be mistyped, or the page may have moved.');
    expect(body).toContain('<a href="/">Home</a>');
    expect(body).toContain('<a href="/bills">Browse bills</a>');
    expect(body).toContain('<a href="/legislators">Find legislators</a>');
    expect(headers.get('X-Robots-Tag')).toBe('noindex');
  });

  it.each(['/Home', '/BILLS/94-2025-HF719'])(
    'returns 404 for wrong-case address %s',
    async (path) => {
      stubNetwork(() => ({ status: 500 }));
      expect((await serve({ path })).status).toBe(404);
    },
  );

  it.each([
    ['/chat', '<title>Alethical: Minnesota political intelligence &amp; campaign strategy</title>'],
    [
      '/chat/new',
      '<title>Alethical: Minnesota political intelligence &amp; campaign strategy</title>',
    ],
    [
      '/chat/sessions/abc-123',
      '<title>Alethical: Minnesota political intelligence &amp; campaign strategy</title>',
    ],
    [
      '/account',
      '<title>Alethical: Minnesota political intelligence &amp; campaign strategy</title>',
    ],
  ])('keeps the retired address %s working', async (path, title) => {
    stubNetwork(() => ({ status: 500 }));
    const { status, body } = await serve({ path });

    expect(status).toBe(200);
    expect(body).toContain(title);
    expect(body).not.toContain('<h1>Grounded answers on Minnesota politics</h1>');
  });

  it('keeps a retired vote address on its bill page', async () => {
    stubNetwork(() => ({
      status: 200,
      payload: { data: { id: '94-2025-HF719' } },
    }));

    const result = await serve({ path: '/bills/94-2025-HF719/votes/abc-123' });

    expect(result.status).toBe(200);
    expect(result.body).toContain('<title>HF 719 (2025) | Alethical</title>');
  });
});

describe('when the data service is unwell', () => {
  // A hiccup that answered 404 would tell a search engine our pages are gone.
  it('returns 503, never 404, when the data service errors', async () => {
    stubNetwork(() => ({ status: 500 }));

    const { status, headers } = await serve({ path: '/bills/94-2025-HF719' });

    expect(status).toBe(503);
    expect(headers.get('Retry-After')).toBe('120');
    expect(headers.get('Cache-Control')).toBe('no-store');
    expect(headers.get('Vercel-Cache-Tag')).toBeUndefined();
  });

  it('returns 503 rather than an empty directory when its records cannot be read', async () => {
    stubNetwork(() => ({ status: 500 }));

    const { status, headers } = await serve({ path: '/bills' });

    expect(status).toBe(503);
    expect(headers.get('Retry-After')).toBe('120');
  });

  it.each(['/bills', '/legislators'])(
    'returns 503 rather than saying the directory itself is gone when %s data answers 404',
    async (path) => {
      stubNetwork(() => ({ status: 404 }));

      const { status, headers } = await serve({ path });

      expect(status).toBe(503);
      expect(headers.get('Retry-After')).toBe('120');
      expect(headers.get('X-Robots-Tag')).toBeUndefined();
    },
  );

  it('returns 503 when the data service cannot be reached at all', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new Error('connection refused');
      }),
    );

    expect((await serve({ path: '/legislators/aisha-gomez' })).status).toBe(503);
  });

  it('returns 503 rather than a page with the wrong tags when the shell is unreadable', async () => {
    readPageShell.mockResolvedValue('<html><head></head></html>');
    stubNetwork(() => ({
      status: 200,
      payload: { data: [], page: { limit: 10, offset: 0, has_more: false, total: 0 } },
    }));

    expect((await serve({ path: '/bills' })).status).toBe(503);
  });
});

describe('bounded recovery of mandatory committee money reads', () => {
  const privateText = 'PRIVATE-CALLBACK-REMOTE-ERROR-AND-BODY';
  const query = {
    path: '/money/committees/jane-fonda-climate-pac-41326',
    year: '2025',
    tab: 'filings',
    q: privateText,
    access_token: privateText,
  };
  const payload = {
    data: {
      registration_number: '41326',
      year: 2025,
      committee_name: 'Jane Fonda Climate PAC',
      register: {
        state: 'reported',
        kind: 'political_committee_or_fund',
        name: 'Jane Fonda Climate PAC',
      },
      money_in: { state: 'not_reported' },
      money_out: { state: 'not_reported' },
      split: { state: 'no_reported_total' },
    },
  };
  type Plan = {
    headerDelay?: number;
    bodyDelay?: number;
    status?: number;
    payload?: unknown;
    networkError?: boolean;
    jsonError?: boolean;
    stalledBody?: boolean;
    ignoreAbort?: boolean;
  };
  let errorLog: ReturnType<typeof vi.spyOn>;
  let recoveryLog: ReturnType<typeof vi.spyOn>;
  let signals: AbortSignal[];
  let cancellations: ReturnType<typeof vi.fn>[];
  let financeCalls: string[];
  let optionalCalls: string[];

  beforeEach(() => {
    vi.useFakeTimers();
    errorLog = vi.spyOn(console, 'error').mockImplementation(() => {});
    recoveryLog = vi.spyOn(console, 'info').mockImplementation(() => {});
    signals = [];
    cancellations = [];
    financeCalls = [];
    optionalCalls = [];
  });

  afterEach(() => {
    vi.clearAllTimers();
    vi.useRealTimers();
    errorLog.mockRestore();
    recoveryLog.mockRestore();
  });

  function network(plans: Plan[]) {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, options: RequestInit) => {
        if (!url.includes('/finance?')) {
          optionalCalls.push(url);
          return { ok: false, status: 503, body: null };
        }
        const plan = plans[financeCalls.length];
        if (!plan) throw new Error('unexpected extra finance attempt');
        financeCalls.push(url);
        const signal = options.signal as AbortSignal;
        signals.push(signal);
        const wait = (delay?: number, stalled = false) =>
          new Promise<void>((resolve, reject) => {
            const abort = () => {
              if (timer !== undefined) clearTimeout(timer);
              signal.removeEventListener('abort', abort);
              reject(new Error(privateText));
            };
            const timer = stalled
              ? undefined
              : setTimeout(() => {
                  signal.removeEventListener('abort', abort);
                  resolve();
                }, delay ?? 0);
            if (!plan.ignoreAbort) {
              if (signal.aborted) abort();
              else signal.addEventListener('abort', abort, { once: true });
            }
          });
        if (plan.headerDelay) await wait(plan.headerDelay);
        if (plan.networkError) throw new TypeError(privateText);
        const cancel = vi.fn(async () => {});
        cancellations.push(cancel);
        const status = plan.status ?? 200;
        return {
          ok: status >= 200 && status < 300,
          status,
          headers: { get: () => null },
          body: { cancel },
          json: async () => {
            await wait(plan.bodyDelay, plan.stalledBody);
            if (plan.jsonError) throw new SyntaxError(privateText);
            return plan.payload ?? payload;
          },
        };
      }),
    );
  }

  function recovered(winner: 1 | 2, trigger: 'slow' | 'network' | 'http') {
    expect(errorLog).not.toHaveBeenCalled();
    expect(recoveryLog).toHaveBeenCalledTimes(1);
    const [text] = recoveryLog.mock.calls[0];
    expect(recoveryLog.mock.calls[0]).toHaveLength(1);
    expect(text).not.toContain(privateText);
    expect(text).not.toMatch(/https?:|\/committees\/|year=|access_token/);
    expect(JSON.parse(text)).toEqual({
      event: 'page_read_recovery',
      source_family: 'committee-finance',
      attempt_count: 2,
      winner_attempt: winner,
      trigger,
      elapsed_ms: expect.any(Number),
    });
    expect(Number.isInteger(JSON.parse(text).elapsed_ms)).toBe(true);
    expect(financeCalls).toHaveLength(2);
    expect(financeCalls[0]).toBe(financeCalls[1]);
    expect(vi.getTimerCount()).toBe(0);
  }

  it('recovers a stalled 200 body without extending the 5-second deadline', async () => {
    network([{ stalledBody: true }, {}]);
    const result = serve(query);
    await vi.advanceTimersByTimeAsync(2499);
    expect(financeCalls).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(financeCalls).toHaveLength(2);
    await vi.advanceTimersByTimeAsync(1);
    expect((await result).status).toBe(200);
    expect(signals[0].aborted).toBe(true);
    expect(cancellations[0]).toHaveBeenCalledOnce();
    recovered(2, 'slow');
  });

  it('fails at 5 seconds when both 200 bodies stall, reporting 2 attempts and 200 headers', async () => {
    network([{ stalledBody: true }, { stalledBody: true }]);
    const result = serve(query);
    await vi.advanceTimersByTimeAsync(5000);
    expect((await result).status).toBe(503);
    expect(errorLog).toHaveBeenCalledTimes(1);
    expect(JSON.parse(errorLog.mock.calls[0][0])).toMatchObject({
      source_family: 'committee-finance',
      failure_kind: 'timeout',
      upstream_status: 200,
      attempt_count: 2,
      elapsed_ms: 5000,
    });
    expect(errorLog.mock.calls[0][0]).not.toContain(privateText);
    expect(recoveryLog).not.toHaveBeenCalled();
    expect(signals.every((signal) => signal.aborted)).toBe(true);
    expect(vi.getTimerCount()).toBe(0);
  });

  it.each([502, 503, 504])('starts the second read immediately after HTTP %s', async (status) => {
    network([{ status }, {}]);
    const result = serve(query);
    await vi.advanceTimersByTimeAsync(1);
    expect((await result).status).toBe(200);
    expect(cancellations[0]).toHaveBeenCalledOnce();
    recovered(2, 'http');
  });

  it('starts the second read immediately after a network failure', async () => {
    network([{ networkError: true }, {}]);
    const result = serve(query);
    await vi.advanceTimersByTimeAsync(1);
    expect((await result).status).toBe(200);
    recovered(2, 'network');
  });

  it('stops after 2 transient failures and clears both timers', async () => {
    network([{ networkError: true }, { status: 503 }]);
    const result = serve(query);
    await vi.advanceTimersByTimeAsync(1);
    expect((await result).status).toBe(503);
    expect(financeCalls).toHaveLength(2);
    expect(errorLog).toHaveBeenCalledTimes(1);
    expect(JSON.parse(errorLog.mock.calls[0][0])).toMatchObject({
      failure_kind: 'network',
      attempt_count: 2,
    });
    expect(JSON.parse(errorLog.mock.calls[0][0])).not.toHaveProperty('upstream_status');
    expect(recoveryLog).not.toHaveBeenCalled();
    expect(vi.getTimerCount()).toBe(0);
  });

  it.each([
    { status: 404 },
    { status: 500 },
    { status: 429 },
    { jsonError: true },
    { payload: { data: { ...payload.data, year: 2024 } } },
    { payload: { data: { ...payload.data, registration_number: '99999' } } },
  ])('does not retry a terminal first response: %j', async (plan) => {
    network([plan]);
    const result = serve(query);
    await vi.advanceTimersByTimeAsync(1);
    expect((await result).status).toBe(plan.status === 404 ? 404 : 503);
    expect(financeCalls).toHaveLength(1);
    expect(recoveryLog).not.toHaveBeenCalled();
    expect(vi.getTimerCount()).toBe(0);
  });

  it('keeps the first read alive so its valid 3-second answer can win', async () => {
    network([{ bodyDelay: 3000 }, { stalledBody: true }]);
    const result = serve(query);
    await vi.advanceTimersByTimeAsync(3000);
    expect((await result).status).toBe(200);
    expect(signals[0].aborted).toBe(false);
    expect(signals[1].aborted).toBe(true);
    expect(cancellations[1]).toHaveBeenCalledOnce();
    recovered(1, 'slow');
  });

  it.each([404, 500])(
    'does not let backup HTTP %s defeat the healthy 3-second original',
    async (status) => {
      network([{ bodyDelay: 3000 }, { headerDelay: 100, status }]);
      const result = serve(query);
      await vi.advanceTimersByTimeAsync(3000);
      expect((await result).status).toBe(200);
      recovered(1, 'slow');
    },
  );

  it('lets a valid backup win after the original returns a delayed 404', async () => {
    network([{ headerDelay: 3000, status: 404 }, { bodyDelay: 700 }]);
    const result = serve(query);
    await vi.advanceTimersByTimeAsync(3200);
    expect((await result).status).toBe(200);
    recovered(2, 'slow');
  });

  it.each([{ jsonError: true }, { payload: { data: { ...payload.data, year: 2016 } } }])(
    'lets a validated backup win after a delayed invalid original: %j',
    async (plan) => {
      network([{ bodyDelay: 3000, ...plan }, { bodyDelay: 700 }]);
      const result = serve(query);
      await vi.advanceTimersByTimeAsync(3200);
      expect((await result).status).toBe(200);
      recovered(2, 'slow');
    },
  );

  it.each([
    { original: 500, backup: 404, status: 503 },
    { original: 404, backup: 500, status: 404 },
    { original: 404, backup: 404, status: 404 },
  ])('keeps the original result when both delayed reads fail: %j', async (test) => {
    network([
      { headerDelay: 3000, status: test.original },
      { headerDelay: 600, status: test.backup },
    ]);
    const result = serve(query);
    await vi.advanceTimersByTimeAsync(3100);
    expect((await result).status).toBe(test.status);
    if (test.status === 503) {
      expect(errorLog).toHaveBeenCalledTimes(1);
      expect(JSON.parse(errorLog.mock.calls[0][0])).toMatchObject({
        failure_kind: 'http',
        upstream_status: test.original,
        attempt_count: 2,
      });
      expect(errorLog.mock.calls[0][0]).not.toContain(privateText);
    } else expect(errorLog).not.toHaveBeenCalled();
    expect(recoveryLog).not.toHaveBeenCalled();
    expect(signals.every((signal) => signal.aborted)).toBe(true);
    expect(vi.getTimerCount()).toBe(0);
  });

  it.each([404, 500])(
    'keeps original HTTP %s when the pending backup reaches the deadline',
    async (status) => {
      network([{ headerDelay: 3000, status }, { stalledBody: true }]);
      const result = serve(query);
      await vi.advanceTimersByTimeAsync(5000);
      expect((await result).status).toBe(status === 404 ? 404 : 503);
      if (status !== 404) {
        expect(JSON.parse(errorLog.mock.calls[0][0])).toMatchObject({
          failure_kind: 'http',
          upstream_status: status,
          attempt_count: 2,
          elapsed_ms: 5000,
        });
      } else expect(errorLog).not.toHaveBeenCalled();
      expect(recoveryLog).not.toHaveBeenCalled();
      expect(vi.getTimerCount()).toBe(0);
    },
  );

  it.each([502, 503, 504, 'network'] as const)(
    'does not substitute a backup 404 for original %s',
    async (first) => {
      network([first === 'network' ? { networkError: true } : { status: first }, { status: 404 }]);
      const result = serve(query);
      await vi.advanceTimersByTimeAsync(1);
      expect((await result).status).toBe(503);
      expect(errorLog).toHaveBeenCalledTimes(1);
      expect(JSON.parse(errorLog.mock.calls[0][0])).toMatchObject({
        failure_kind: first === 'network' ? 'network' : 'http',
        attempt_count: 2,
        ...(first === 'network' ? {} : { upstream_status: first }),
      });
      expect(errorLog.mock.calls[0][0]).not.toContain(privateText);
      expect(recoveryLog).not.toHaveBeenCalled();
      expect(financeCalls).toHaveLength(2);
      expect(vi.getTimerCount()).toBe(0);
    },
  );

  it('consumes a late loser rejection even when its reader ignores cancellation', async () => {
    network([{ bodyDelay: 3000 }, { bodyDelay: 1000, jsonError: true, ignoreAbort: true }]);
    const result = serve(query);
    await vi.advanceTimersByTimeAsync(3000);
    expect((await result).status).toBe(200);
    expect(signals[1].aborted).toBe(true);
    await vi.advanceTimersByTimeAsync(500);
    recovered(1, 'slow');
  });

  it('refuses a valid answer that finishes at the 5-second deadline', async () => {
    network([{ bodyDelay: 5000 }, { stalledBody: true }]);
    const result = serve(query);
    await vi.advanceTimersByTimeAsync(5000);
    expect((await result).status).toBe(503);
    expect(JSON.parse(errorLog.mock.calls[0][0])).toMatchObject({
      failure_kind: 'timeout',
      upstream_status: 200,
      attempt_count: 2,
    });
    expect(recoveryLog).not.toHaveBeenCalled();
    expect(vi.getTimerCount()).toBe(0);
  });

  it.each([
    { status: 404 },
    { status: 500 },
    { jsonError: true },
    { payload: { data: { ...payload.data, year: 2016 } } },
  ])('keeps waiting for the original after a terminal backup response: %j', async (plan) => {
    network([{ stalledBody: true }, plan]);
    const result = serve(query);
    let finished = false;
    void result.then(() => {
      finished = true;
    });
    await vi.advanceTimersByTimeAsync(2501);
    expect(finished).toBe(false);
    await vi.advanceTimersByTimeAsync(2499);
    expect((await result).status).toBe(503);
    expect(signals.every((signal) => signal.aborted)).toBe(true);
    expect(recoveryLog).not.toHaveBeenCalled();
    expect(errorLog).toHaveBeenCalledTimes(1);
    expect(JSON.parse(errorLog.mock.calls[0][0])).toMatchObject({
      failure_kind: 'timeout',
      upstream_status: 200,
      attempt_count: 2,
      elapsed_ms: 5000,
    });
    expect(errorLog.mock.calls[0][0]).not.toContain(privateText);
    expect(vi.getTimerCount()).toBe(0);
  });

  it('keeps the original payload error if the already-started backup stalls until the deadline', async () => {
    network([
      { bodyDelay: 3000, payload: { data: { ...payload.data, year: 2016 } } },
      { stalledBody: true },
    ]);
    const result = serve(query);
    await vi.advanceTimersByTimeAsync(5000);
    expect((await result).status).toBe(503);
    expect(JSON.parse(errorLog.mock.calls[0][0])).toMatchObject({
      failure_kind: 'payload',
      attempt_count: 2,
    });
    expect(signals.every((signal) => signal.aborted)).toBe(true);
    expect(recoveryLog).not.toHaveBeenCalled();
    expect(vi.getTimerCount()).toBe(0);
  });

  it('lets the pending first response win after the second has a transient failure', async () => {
    network([{ bodyDelay: 3000 }, { status: 504 }]);
    const result = serve(query);
    await vi.advanceTimersByTimeAsync(3000);
    expect((await result).status).toBe(200);
    recovered(1, 'slow');
  });

  it('bounds requests that stall before headers as well as stalled bodies', async () => {
    network([{ headerDelay: 10000 }, { headerDelay: 10000 }]);
    const result = serve(query);
    await vi.advanceTimersByTimeAsync(5000);
    expect((await result).status).toBe(503);
    expect(JSON.parse(errorLog.mock.calls[0][0])).toMatchObject({
      failure_kind: 'timeout',
      attempt_count: 2,
      elapsed_ms: 5000,
    });
    expect(JSON.parse(errorLog.mock.calls[0][0])).not.toHaveProperty('upstream_status');
    expect(signals.every((signal) => signal.aborted)).toBe(true);
    expect(vi.getTimerCount()).toBe(0);
  });

  it('preserves a healthy 1.878-second first response without a second request', async () => {
    network([{ bodyDelay: 1878 }]);
    const result = serve(query);
    await vi.advanceTimersByTimeAsync(1878);
    expect((await result).status).toBe(200);
    expect(financeCalls).toHaveLength(1);
    expect(recoveryLog).not.toHaveBeenCalled();
    expect(vi.getTimerCount()).toBe(0);
  });

  it('does not add another read or recovery log to a fast valid result or optional failures', async () => {
    network([{}]);
    const result = serve(query);
    await vi.advanceTimersByTimeAsync(1);
    expect((await result).status).toBe(200);
    expect(financeCalls).toHaveLength(1);
    expect(optionalCalls.length).toBeGreaterThan(0);
    expect(new Set(optionalCalls).size).toBe(optionalCalls.length);
    expect(errorLog).not.toHaveBeenCalled();
    expect(recoveryLog).not.toHaveBeenCalled();
    expect(vi.getTimerCount()).toBe(0);
  });
});

describe('privacy-safe reasons for temporary page failures', () => {
  let failureLog: ReturnType<typeof vi.spyOn>;
  const secret = 'PRIVATE-CALLBACK-AND-REMOTE-TEXT';

  beforeEach(() => {
    failureLog = vi.spyOn(console, 'error').mockImplementation(() => {});
  });

  afterEach(() => failureLog.mockRestore());

  function loggedFailure() {
    expect(failureLog).toHaveBeenCalledTimes(1);
    expect(failureLog.mock.calls[0]).toHaveLength(1);
    const text = failureLog.mock.calls[0][0] as string;
    expect(text).not.toContain(secret);
    expect(text).not.toContain('https://');
    expect(text).not.toContain('/bills/');
    const log = JSON.parse(text);
    expect(Object.keys(log).sort()).toEqual(
      [
        'attempt_count',
        'elapsed_ms',
        'event',
        'failure_kind',
        'page_family',
        'phase',
        'source_family',
        ...(log.upstream_status === undefined ? [] : ['upstream_status']),
      ].sort(),
    );
    expect(log.elapsed_ms).toBeGreaterThanOrEqual(0);
    return log;
  }

  it('records an upstream server status once without request or response text', async () => {
    stubNetwork(() => ({ status: 503, payload: { error: secret } }));
    const result = await serve({ path: '/bills/94-2025-HF719', code: secret, q: secret });
    expect(result.status).toBe(503);
    expect(result.headers.get('Cache-Control')).toBe('no-store');
    expect(loggedFailure()).toMatchObject({
      event: 'page_response_failure',
      phase: 'content',
      page_family: 'bill',
      source_family: 'bills',
      failure_kind: 'http',
      upstream_status: 503,
      attempt_count: 1,
    });
    expect(vi.mocked(fetch)).toHaveBeenCalledTimes(2);
  });

  it.each(['network', 'timeout', 'json'])(
    'distinguishes %s failures without exception text',
    async (kind) => {
      if (kind === 'timeout') {
        vi.spyOn(AbortSignal, 'timeout').mockReturnValue(AbortSignal.abort());
      }
      vi.stubGlobal(
        'fetch',
        vi.fn(async () => {
          if (kind !== 'json') throw new Error(secret);
          return {
            ok: true,
            status: 200,
            headers: { get: () => null },
            json: async () => {
              throw new Error(secret);
            },
          };
        }),
      );
      try {
        expect((await serve({ path: '/bills/94-2025-HF719', token: secret })).status).toBe(503);
        expect(loggedFailure()).toMatchObject({
          phase: 'content',
          source_family: 'bills',
          failure_kind: kind,
          attempt_count: 1,
        });
      } finally {
        if (kind === 'timeout') vi.mocked(AbortSignal.timeout).mockRestore();
      }
    },
  );

  it.each([
    undefined,
    null,
    [],
    'invalid',
    { registration_number: '99999', year: 2025 },
    { registration_number: '41326', year: 2024 },
  ])('classifies a malformed mandatory committee answer as payload failure', async (data) => {
    stubNetwork(() => ({ status: 200, payload: { data } }));
    expect(
      (
        await serve({
          path: '/money/committees/jane-fonda-climate-pac-41326',
          year: '2025',
          tab: 'filings',
        })
      ).status,
    ).toBe(503);
    expect(loggedFailure()).toMatchObject({
      phase: 'content',
      page_family: 'moneyCommittee',
      source_family: 'committee-finance',
      failure_kind: 'payload',
      attempt_count: 1,
    });
  });

  it('reports an unknown content error without inspecting its message', async () => {
    stubNetwork(() => ({ status: 200, payload: undefined }));
    expect((await serve({ path: '/bills/94-2025-HF719', access_token: secret })).status).toBe(503);
    expect(loggedFailure()).toMatchObject({
      phase: 'content',
      failure_kind: 'unknown',
      source_family: 'none',
      attempt_count: 0,
    });
  });

  it('keeps reporting safe when the route reader itself throws', async () => {
    const routes = await import('../../navigation/webRoutes');
    const routeReader = vi.spyOn(routes, 'targetFromPathname').mockImplementation(() => {
      throw new Error(secret);
    });
    try {
      expect((await serve({ path: '/ask', q: secret })).status).toBe(503);
      expect(loggedFailure()).toMatchObject({
        phase: 'content',
        page_family: 'unknown',
        failure_kind: 'unknown',
        attempt_count: 0,
      });
    } finally {
      routeReader.mockRestore();
    }
  });

  it.each(['/ask', '/confirm', '/reset', '/email-preferences', '/auth/callback'])(
    'keeps private and authentication values out of a shell failure log at %s',
    async (path) => {
      readPageShell.mockRejectedValue(new Error(secret));
      expect(
        (await serve({ path, q: secret, code: secret, access_token: secret, state: secret }))
          .status,
      ).toBe(503);
      expect(loggedFailure()).toMatchObject({
        phase: 'shell',
        source_family: 'shell',
        failure_kind: 'unknown',
        attempt_count: 0,
      });
    },
  );

  it('classifies missing shell markers without leaking the bundled text', async () => {
    readPageShell.mockResolvedValue(`<html><head>${secret}</head></html>`);
    expect((await serve({ path: '/privacy' })).status).toBe(503);
    expect(loggedFailure()).toMatchObject({
      phase: 'shell',
      source_family: 'shell',
      failure_kind: 'payload',
      attempt_count: 0,
    });
  });

  it('does not log ordinary missing records or successful private pages', async () => {
    stubNetwork(() => ({ status: 404 }));
    expect((await serve({ path: '/bills/94-2025-HF719' })).status).toBe(404);
    expect((await serve({ path: '/email-preferences', token: secret })).status).toBe(200);
    expect(failureLog).not.toHaveBeenCalled();
  });

  it('keeps an optional ownership-read failure partial and unlogged', async () => {
    stubNetwork((url) =>
      url.includes('/finance?')
        ? {
            status: 200,
            payload: {
              data: {
                registration_number: '41326',
                year: 2025,
                committee_name: 'Jane Fonda Climate PAC',
                register: {
                  state: 'reported',
                  kind: 'political_committee_or_fund',
                  name: 'Jane Fonda Climate PAC',
                },
                money_in: { state: 'not_reported' },
                money_out: { state: 'not_reported' },
                split: { state: 'no_reported_total' },
              },
            },
          }
        : { status: 503 },
    );
    const result = await serve({
      path: '/money/committees/jane-fonda-climate-pac-41326',
      year: '2025',
      tab: 'filings',
    });
    expect(result.status).toBe(200);
    expect(result.headers.get('Cache-Control')).toBe('no-store');
    expect(result.body).toContain(CONFIRMATION_UNAVAILABLE_LINE);
    expect(failureLog).not.toHaveBeenCalled();
  });
});

/**
 * The reads the function already makes, handed to the app in the same response
 * (issue #1966). Before this, `/money/committees` fetched the identical URL a
 * second time 1,253 ms into the load and waited until 1,771 ms for it.
 */
describe('the records a money page hands to the app', () => {
  const COMMITTEE_REGISTER = {
    state: 'reported',
    ordered_by: 'name',
    committees: [
      {
        registration_number: '20963',
        name: '34th Senate District RPM',
        kind: 'party_unit',
        sub_type: null,
        office: null,
        district: null,
        is_closed: false,
        termination_date: null,
      },
    ],
    page: { has_more: true, total: 1 },
    register_total: 1603,
    by_kind: { party_unit: 1 },
    as_of: '2026-09-01',
  };

  const OUTSIDE_SPENDING = {
    state: 'reported',
    about: null,
    spender: null,
    year: null,
    sort: 'newest',
    rows: [],
    page: { number: 1, size: 50, has_more: false, total_rows: 4321 },
    figures: {
      row_count: 4321,
      rows_missing_an_amount: 0,
      amount_total: '12345678.90',
      supporting_count: 3000,
      supporting_amount: '9000000.00',
      opposing_count: 1321,
      opposing_amount: '3345678.90',
      direction_not_recorded_count: 0,
      direction_not_recorded_amount: null,
      in_kind_count: 12,
      first_year: 2015,
      last_year: 2026,
      committee_count: 400,
      spender_count: 120,
      committees_not_linkable: 3,
    },
    source_url: 'https://cfb.mn.gov/independent-expenditures.csv',
    fetched_at: '2026-09-01T12:00:00Z',
  };

  /** Every entry in the served data block, as the app's own reader parses it. */
  function servedData(body: string): {
    key: unknown[];
    payload: Record<string, unknown>;
    // Present only on a read whose answer claims something about right now, which
    // is the whole point of it being optional (issue 2023).
    validatedAgeMs?: number;
  }[] {
    const block = body.match(
      /<script type="application\/json" id="alethical-page-data">([\s\S]*?)<\/script>/,
    )?.[1];
    if (!block) return [];
    return JSON.parse(block);
  }

  /** The seeded summary entry, failing loudly rather than reading a field off nothing. */
  function servedSummary(body: string) {
    const entry = servedData(body).find((seeded) => seeded.key[0] === 'campaign-finance-summary');
    if (!entry) throw new Error('no summary was seeded, so there is no age to read');
    return entry;
  }

  it('hands /money/committees the rows it read, under the key the list asks for', async () => {
    const calls: string[] = [];
    stubNetwork((url) => {
      calls.push(url);
      return { status: 200, payload: { data: COMMITTEE_REGISTER } };
    });

    const { body } = await serve({ path: '/money/committees' });

    expect(calls).toEqual([
      'https://api.alethical.com/api/v1/campaign-finance/committees?limit=50&offset=0',
    ]);
    expect(servedData(body)).toEqual([
      {
        key: ['campaign-finance-committees', 'all', '', 1, 50],
        // Byte for byte the service's own JSON: no figure is reshaped on the way
        // through, so a seeded figure cannot differ from a fetched one, and the
        // list's `as_of` date belongs to the very read the rows came from.
        payload: COMMITTEE_REGISTER,
      },
    ]);
    // The block sits after the app's mount point, so a large payload cannot delay
    // the snapshot text, and before the bundle, so it is there when the app runs.
    expect(body.indexOf('<div id="root">')).toBeLessThan(body.indexOf('id="alethical-page-data"'));
    expect(body.indexOf('id="alethical-page-data"')).toBeLessThan(
      body.indexOf('/_expo/static/js/web/index-abc.js'),
    );
  });

  it('hands page 2 the key for page 2', async () => {
    stubNetwork(() => ({
      status: 200,
      payload: {
        data: { ...COMMITTEE_REGISTER, page: { has_more: false, total: 51 } },
      },
    }));

    const { body } = await serve({ path: '/money/committees', page: '2' });

    expect(servedData(body)[0].key).toEqual(['campaign-finance-committees', 'all', '', 2, 50]);
  });

  it('hands a filtered committee address nothing, because it reads nothing', async () => {
    stubNetwork(() => ({ status: 200, payload: { data: COMMITTEE_REGISTER } }));

    const { body } = await serve({ path: '/money/committees', kind: 'party_unit' });

    expect(servedData(body)).toEqual([]);
    expect(body).toContain('<!--alethical:page-data--><!--/alethical:page-data-->');
  });

  it('hands /money/races its contests, so the 778 rows are not downloaded twice', async () => {
    const year = new Date().getFullYear();
    const races = {
      state: 'reported',
      year,
      ordered_by: 'office, district, name',
      contest_count: 1,
      committee_count: 1,
      as_of: '2026-09-01',
      contests: [
        {
          office: 'State Senator',
          district: '34',
          seat: 'Senate District 34',
          committees: [
            {
              registration_number: '20963',
              name: 'Volunteers for Someone',
              reported_total: '1000.00',
              termination_date: null,
            },
          ],
        },
      ],
    };
    stubNetwork(() => ({ status: 200, payload: { data: races } }));

    const { body } = await serve({ path: '/money/races' });
    const served = servedData(body);

    expect(served).toHaveLength(1);
    expect(served[0].key).toEqual(['campaign-finance-races', year, 'all']);
    expect(served[0].payload).toEqual(races);
  });

  it('serves one seat at its own address, listed, with its own sentence', async () => {
    const races = {
      state: 'reported',
      year: 2025,
      ordered_by: 'district_then_name',
      committee_count: 1,
      contest_count: 1,
      as_of: '2026-08-12',
      offices: [{ office: 'House', committee_count: 1 }],
      contests: [
        {
          office: 'House',
          district: '12A',
          anchor: 'house-12a',
          committee_count: 1,
          committees: [
            {
              registration_number: '90001',
              name: 'Example House Committee',
              reported_total: null,
              named: { state: 'not_reported', total: null },
            },
          ],
        },
      ],
    };
    const calls: string[] = [];
    stubNetwork((address) => {
      calls.push(address);
      return { status: 200, payload: { data: races } };
    });
    const { body, headers } = await serve({
      path: '/money/races/house-12a',
      year: '2025',
    });
    expect(body).toContain('House District 12A');
    expect(body).toContain('No usable official total in our records for 2025');
    // A seat is a record, so it is listed and it is its own canonical address.
    expect(headers.get('X-Robots-Tag')).toBeUndefined();
    expect(body).not.toMatch(/noindex/);
    expect(body).toContain(
      '<link rel="canonical" href="https://www.alethical.com/money/races/house-12a" />',
    );
    expect(body).toContain('<title>House District 12A — Money by race');
    expect(body).toContain('The candidate committees registered for House District 12A');
    expect(servedData(body)[0].key).toEqual(['campaign-finance-races', 2025, 'all']);
    expect(servedData(body)[0].payload).toEqual(races);
    expect(calls).toHaveLength(1);
    expect(calls[0]).toContain('/campaign-finance/races?year=2025');
    expect(calls[0]).not.toContain('office=');
  });

  it('forwards the old ?group= address to the seat and leaves the chips behind', async () => {
    const races = {
      state: 'reported',
      year: 2025,
      ordered_by: 'district_then_name',
      committee_count: 1,
      contest_count: 1,
      as_of: '2026-08-12',
      offices: [{ office: 'House', committee_count: 1 }],
      contests: [
        {
          office: 'House',
          district: '12A',
          anchor: 'house-12a',
          committee_count: 1,
          committees: [],
        },
      ],
    };
    stubNetwork(() => ({ status: 200, payload: { data: races } }));
    const { status, headers } = await serve({
      path: '/money/races',
      office: 'House',
      year: '2025',
      group: 'house-12a',
      q: 'house',
    });
    expect(status).toBe(301);
    expect(headers.get('Location')).toBe(
      'https://www.alethical.com/money/races/house-12a?year=2025',
    );
  });

  it('answers a seat the register does not hold as a page that does not exist', async () => {
    const races = {
      state: 'reported',
      year: 2025,
      ordered_by: 'district_then_name',
      committee_count: 0,
      contest_count: 0,
      as_of: '2026-08-12',
      offices: [],
      contests: [
        {
          office: 'House',
          district: '12A',
          anchor: 'house-12a',
          committee_count: 0,
          committees: [],
        },
      ],
    };
    stubNetwork(() => ({ status: 200, payload: { data: races } }));
    // The `?group=` form keeps showing the directory with its own explanation, so
    // a stale shared link still lands somewhere useful; only the seat address,
    // which claims to BE that seat, answers that the page does not exist.
    const missing = await serve({ path: '/money/races/house-99z' });
    expect(missing.status).toBe(404);
    const stale = await serve({ path: '/money/races', group: 'house-99z' });
    expect(stale.status).toBe(200);
    expect(stale.body).toContain('Couldn’t find this office, district or court seat');
  });

  it('hands /money its 3 reads, started together, with lobbying in its own source envelope', async () => {
    const summary = {
      register: { state: 'reported', filer_count: 1603 },
      legislator_committee_confirmations: {
        state: 'reported',
        confirmed_member_count: 0,
        sitting_member_count: 201,
        newest_confirmation_at: null,
      },
      freshness: {
        downloads_fetched_at: '2026-09-01T12:00:00Z',
        payment_copied_at: {
          contributions: '2026-09-01T12:00:00Z',
          expenditures: '2026-09-01T12:00:00Z',
          independent_expenditures: '2026-09-01T12:00:00Z',
        },
        register_fetched_at: '2026-08-12T12:00:00Z',
      },
    };
    const filings = { state: 'reported', ordered_by: 'filed_date', filings: [] };
    const calls: string[] = [];
    stubNetwork((url) => {
      const path = new URL(url).pathname + new URL(url).search;
      calls.push(path);
      const data =
        path === '/api/v1/lobbying/summary'
          ? lobbyingLive.summary
          : path === '/api/v1/campaign-finance/filings?limit=5'
            ? filings
            : summary;
      return { status: 200, payload: { data } };
    });

    const response = serve({ path: '/money' });
    // All requests begin before any request can answer. A serial implementation
    // would have started only the first one at this point.
    expect(calls).toEqual([
      '/api/v1/campaign-finance/summary',
      '/api/v1/campaign-finance/filings?limit=5',
      '/api/v1/lobbying/summary',
    ]);
    const { body } = await response;

    expect(servedData(body)).toEqual([
      // The summary counts who sits right now, so it travels with the age it
      // already had. No `Age` came back here, which is what an origin miss looks
      // like and what a cache that does not report one looks like, and the two
      // cannot be told apart — so it is read as the oldest the window allows
      // rather than as new (issue 2023).
      {
        key: ['campaign-finance-summary'],
        payload: summary,
        validatedAgeMs: API_SHARED_CACHE_MAX_AGE_MS,
      },
      // Dated filings carry the period they cover and the day we copied them, so
      // they get no clock at all.
      { key: ['campaign-finance-filings', 5], payload: filings },
      // The lobbying copy date belongs to its own 2 files and is not the
      // campaign-finance summary's age or download date.
      { key: ['lobbying-summary'], payload: { data: lobbyingLive.summary } },
    ]);
    expect(body).toContain('1,665 REGISTERED LOBBYISTS');
    expect(body).toContain('Campaign payment files last copied: Sep 1, 2026');
    expect(body).toContain('Committee register and report totals last copied: Aug 12, 2026');
    expect(body).toContain(
      'A committee page shows the copy date of its own report totals, which can be earlier.',
    );
    expect(body).toContain('Lobbying files last copied: Sep 13, 2026');
    expect(body).toContain('<details><summary>View source links</summary>');
  });

  it.each(['unavailable', 'failed'])(
    'keeps /money and both campaign reads when its lobbying summary is %s',
    async (state) => {
      const summary = { register: { state: 'reported', filer_count: 1603 } };
      const filings = { state: 'reported', ordered_by: 'filed_date', filings: [] };
      stubNetwork((url) => {
        const path = new URL(url).pathname;
        if (path === '/api/v1/lobbying/summary') {
          return state === 'failed'
            ? { status: 503 }
            : {
                status: 200,
                payload: {
                  data: {
                    ...lobbyingLive.summary,
                    state: 'unavailable',
                    registered_lobbyists: null,
                  },
                },
              };
        }
        return { status: 200, payload: { data: path.endsWith('/filings') ? filings : summary } };
      });
      const { body, status } = await serve({ path: '/money' });
      expect(status).toBe(200);
      expect(servedData(body)).toEqual([
        {
          key: ['campaign-finance-summary'],
          payload: summary,
          validatedAgeMs: API_SHARED_CACHE_MAX_AGE_MS,
        },
        { key: ['campaign-finance-filings', 5], payload: filings },
      ]);
      expect(body).toContain('href="/money/lobbying"');
      expect(body).not.toContain('1,665 REGISTERED IN THIS COPY');
      expect(body).not.toContain('0 REGISTERED IN THIS COPY');
    },
  );

  it('hands on the age a cache reported for a claim about who sits right now', async () => {
    const summary = {
      register: { state: 'reported', filer_count: 1603 },
      legislator_committee_confirmations: {
        state: 'reported',
        confirmed_member_count: 200,
        sitting_member_count: 200,
        newest_confirmation_at: '2026-08-30T00:00:00Z',
      },
      freshness: { downloads_fetched_at: '2026-09-01T12:00:00Z' },
    };
    stubNetwork((url) => ({
      status: 200,
      payload: { data: url.includes('/filings') ? {} : summary },
      // 90 seconds in a shared cache before this function got it.
      age: 90,
    }));

    const { body } = await serve({ path: '/money' });

    expect(servedSummary(body).validatedAgeMs).toBe(90_000);
  });

  it('never lets a reported age exceed the window that produced it', async () => {
    stubNetwork(() => ({
      status: 200,
      payload: { data: { register: { state: 'unavailable' } } },
      // A cache reporting more than its own window is reporting something
      // impossible, so the window wins rather than the header.
      age: 99_999,
    }));

    const { body } = await serve({ path: '/money' });

    expect(servedSummary(body).validatedAgeMs).toBe(API_SHARED_CACHE_MAX_AGE_MS);
  });

  it('still serves /money when a count cannot be read, and hands on nothing for it', async () => {
    stubNetwork(() => ({ status: 500 }));

    const { body, status } = await serve({ path: '/money' });

    expect(status).toBe(200);
    expect(servedData(body)).toEqual([]);
  });

  it('gives /money/outside-spending a body and its figures, robots unchanged', async () => {
    const calls: string[] = [];
    stubNetwork((url) => {
      calls.push(url);
      return { status: 200, payload: { data: OUTSIDE_SPENDING } };
    });

    const { body, headers, status } = await serve({ path: '/money/outside-spending' });

    expect(status).toBe(200);
    // The URL the app itself would have asked for, so the seeded payload answers
    // the app's own question rather than a near-miss of it.
    expect(calls).toEqual([
      'https://api.alethical.com/api/v1/campaign-finance/outside-spending?sort=newest',
    ]);
    expect(body).toContain('<h1>Spending by groups that are not the campaign</h1>');
    // The app's own money formatter, so the served figure is the drawn figure.
    expect(body).toContain('$12,345,678');
    expect(body).toContain('4,321 payment records');
    expect(body).toContain('2015 through 2026');
    expect(body).toContain('href="/money/outside-spending?browse=groups"');
    expect(body).toContain('href="/money/outside-spending?browse=committees"');
    expect(body).not.toContain('href="/money/search"');
    expect(body).toContain('Minnesota’s campaign-finance downloads');
    expect(servedData(body)).toEqual([
      {
        key: ['outside-spending-record', null, null, null, 'newest', 1],
        payload: OUTSIDE_SPENDING,
      },
    ]);
    // Unchanged from before this page had a body: the bare record is listable and
    // carries its own canonical address.
    expect(headers.get('X-Robots-Tag')).toBeUndefined();
    expect(body).toContain(
      'rel="canonical" href="https://www.alethical.com/money/outside-spending"',
    );
  });

  it('withholds a total the record does not report rather than printing 0', async () => {
    stubNetwork(() => ({
      status: 200,
      payload: { data: { ...OUTSIDE_SPENDING, state: 'not_reported', figures: null } },
    }));

    const { body } = await serve({ path: '/money/outside-spending' });

    expect(body).toContain('No outside-spending records available');
    expect(body).not.toContain('$0.00');
  });

  it('leaves a filtered outside-spending address head only and noindex', async () => {
    stubNetwork(() => ({ status: 200, payload: { data: OUTSIDE_SPENDING } }));

    const { body, headers } = await serve({ path: '/money/outside-spending', spender: '20963' });

    expect(body).not.toContain('<h1>Spending by groups that are not the campaign</h1>');
    expect(servedData(body)).toEqual([]);
    expect(headers.get('X-Robots-Tag')).toBe('noindex');
  });

  it('gives /money/search a body that says what it searches, still noindex', async () => {
    stubNetwork(() => ({ status: 500 }));

    const { body, headers, status } = await serve({ path: '/money/search' });

    expect(status).toBe(200);
    expect(body).toContain('<h1>Search these records by name</h1>');
    expect(body).toContain('Type a name to search');
    // The sentence the screen puts ABOVE its results, for the same reason: a
    // reader told nothing reads an empty answer as "they gave nothing".
    expect(body).toContain('Limits of the campaign records');
    expect(body).toContain('href="/money/committees"');
    // The results are whatever somebody typed, so the address stays unlistable.
    expect(headers.get('X-Robots-Tag')).toBe('noindex');
    expect(servedData(body)).toEqual([]);
  });

  it('answers a shared search link with that name, not with an invitation to type one', async () => {
    // A reader following `/money/search?q=abeler` has already searched. Until
    // this, the served page printed the empty-query card, so for about 240 ms it
    // told them to type a name they had just typed (issue #2024, measured live
    // 22 Sep 2026). It now says what the screen says while it looks.
    stubNetwork(() => ({ status: 500 }));

    const { body, headers, status } = await serve({ path: '/money/search', q: 'abeler' });

    expect(status).toBe(200);
    expect(body).toContain('<h1>Results for \u201Cabeler\u201D</h1>');
    expect(body).toContain('Searching these records');
    expect(body).not.toContain('Type a name to search');
    // Everything else about the address is unchanged: the results still belong
    // to the app, and whatever somebody typed stays unlistable.
    expect(body).toContain('Limits of the campaign records');
    expect(headers.get('X-Robots-Tag')).toBe('noindex');
    expect(servedData(body)).toEqual([]);
  });

  it('keeps the invitation to type a name when the address carries none', async () => {
    stubNetwork(() => ({ status: 500 }));

    const { body } = await serve({ path: '/money/search', q: '   ' });

    expect(body).toContain('<h1>Search these records by name</h1>');
    expect(body).toContain('Type a name to search');
    expect(body).not.toContain('Searching these records');
  });

  it('serves a page whose shell has no slot for the block, as it did before', async () => {
    readPageShell.mockResolvedValue(SHELL.replace('<!--alethical:page-data-->', ''));
    stubNetwork(() => ({ status: 200, payload: { data: COMMITTEE_REGISTER } }));

    const { body, status } = await serve({ path: '/money/committees' });

    expect(status).toBe(200);
    expect(body).toContain('<h1>Committees</h1>');
    expect(servedData(body)).toEqual([]);
  });
});

/**
 * `/bills` and `/legislators` draw 3 things from reads of their own: the issue
 * buttons, the session dropdown's label and the date under the result count.
 * Handing them over in the first response is what stops the page moving under
 * the reader while they arrive (issue #1996).
 */
describe('the controls a search page hands to the app', () => {
  /** Every entry in the served data block, as the app's own reader parses it. */
  function servedData(body: string): { key: unknown[]; payload: Record<string, unknown> }[] {
    const block = body.match(
      /<script type="application\/json" id="alethical-page-data">([\s\S]*?)<\/script>/,
    )?.[1];
    if (!block) return [];
    return JSON.parse(block);
  }

  const ISSUES = {
    data: [
      { name: 'Health', bill_count: 1334 },
      { name: 'Education', bill_count: 1293 },
    ],
  };
  const SESSIONS = {
    data: [
      {
        slug: '94-2025-regular',
        name: '94th Legislature (2025 - 2026) Regular Session',
        is_current: true,
      },
    ],
  };
  const META = { data: { api_version: 'v1', data_as_of: '2026-09-01T18:35:43Z' } };
  const BILL_LIST = {
    data: Array.from({ length: 10 }, (_, index) => ({
      id: `94-2025-HF${index + 1}`,
      ai_analysis: { short_title: `Plain title ${index + 1}` },
    })),
    page: { limit: 10, offset: 0, has_more: true, total: 10_491 },
  };
  const ROSTER = {
    data: [{ id: 'a', slug: 'ann-lee', full_name: 'Ann Lee' }],
    page: { has_more: false, total: 1 },
  };

  /** Answers each of a search page's reads in its own shape. `missing` names the
   *  paths that fail, so the fallback can be exercised one read at a time. */
  function stubSearchPage(list: unknown, missing: string[] = []) {
    const calls: string[] = [];
    stubNetwork((url) => {
      calls.push(url);
      if (missing.some((path) => url.includes(path))) return { status: 500 };
      if (url.includes('/policy-areas')) return { status: 200, payload: ISSUES };
      if (url.includes('/sessions')) return { status: 200, payload: SESSIONS };
      if (url.includes('/meta')) return { status: 200, payload: META };
      return { status: 200, payload: list };
    });
    return calls;
  }

  it('hands /bills its issue buttons, its session list and its freshness date', async () => {
    const calls = stubSearchPage(BILL_LIST);

    const { body, status } = await serve({ path: '/bills' });

    expect(status).toBe(200);
    // Every read made at the URL the app itself would have asked for, so a seeded
    // payload answers the app's own question rather than a near-miss of it.
    expect(calls).toContain(
      'https://api.alethical.com/api/v1/policy-areas?limit=50&scope=legislature',
    );
    expect(calls).toContain('https://api.alethical.com/api/v1/sessions');
    expect(calls).toContain('https://api.alethical.com/api/v1/meta');
    // Byte for byte the service's own JSON. Until this, no issue button existed
    // until the app's own read answered, and then roughly 300px of them appeared
    // at once and pushed the count line off a phone's first screenful.
    expect(servedData(body)).toEqual([
      { key: ['policy-areas', 'current', 'legislature'], payload: ISSUES },
      { key: ['sessions'], payload: SESSIONS },
      { key: ['meta'], payload: META },
    ]);
  });

  it('hands /legislators the 2 of those it draws, and never the issue buttons', async () => {
    const calls = stubSearchPage(ROSTER);

    const { body } = await serve({ path: '/legislators' });

    expect(calls.some((url) => url.includes('/policy-areas'))).toBe(false);
    expect(servedData(body)).toEqual([
      { key: ['sessions'], payload: SESSIONS },
      { key: ['meta'], payload: META },
    ]);
  });

  it("serves the money section's roster whole, with every member link opening Campaign money", async () => {
    // `/legislators?tab=money` is the same list as `/legislators`, reached from the
    // money section (#2264). Head only, it drew a blank list until the app's own
    // read answered; now its text, its seeds and its links arrive in the first
    // response, and the links carry the view the way the screen writes them.
    stubSearchPage(ROSTER);

    const { body, headers } = await serve({ path: '/legislators', tab: 'money' });

    expect(body).toContain('<h1>Search legislators</h1>');
    expect(body).toContain('href="/legislators/ann-lee?tab=money"');
    expect(body).not.toMatch(/href="\/legislators\/[^"?]+"/);
    expect(servedData(body)).toEqual([
      { key: ['sessions'], payload: SESSIONS },
      { key: ['meta'], payload: META },
    ]);
    // Still a second address for one list: out of the index, no canonical of its own.
    expect(headers.get('X-Robots-Tag')).toBe('noindex');
    expect(body).not.toContain('rel="canonical"');
  });

  it('keeps any other legislators view head only', async () => {
    const calls = stubSearchPage(ROSTER);

    const { body } = await serve({ path: '/legislators', tab: 'votes' });

    expect(calls).toEqual([]);
    expect(servedData(body)).toEqual([]);
  });

  it('serves the page whole when one of those reads fails', async () => {
    for (const missing of ['/policy-areas', '/sessions', '/meta']) {
      stubSearchPage(BILL_LIST, [missing]);

      const { body, status } = await serve({ path: '/bills' });

      // A control the reader waits for exactly as they did before this existed is
      // not a reason to take the page down, or to drop the reads that did answer.
      expect(status).toBe(200);
      expect(body).toContain('<h1>Search bills</h1>');
      expect(servedData(body)).toHaveLength(2);
      expect(servedData(body).some((entry) => entry.key[0] === missing.slice(1))).toBe(false);
    }
  });

  it('keeps a filtered /bills view head only, so no reader is seeded a filtered answer', async () => {
    const calls = stubSearchPage(BILL_LIST);

    const { body } = await serve({ path: '/bills', issue: 'health' });

    expect(calls).toEqual([]);
    expect(servedData(body)).toEqual([]);
  });
});

/**
 * A shared committee link naming a year used to be answered with the DEFAULT
 * year's money and have it replaced moments later, so a reader following a 2025
 * link briefly read 2026 figures as the answer (#2021). The canonical address is
 * unchanged: a preferred address for a search engine never licenses showing a
 * reader a year they did not ask for.
 */
describe('a committee address naming a year is answered in that year', () => {
  const SLUG = 'jane-fonda-climate-pac-41326';

  /** One committee-year, in the data service's own shape. */
  function financeFor(
    year: number,
    money: {
      splitState: string;
      reportedTotal: string | null;
      namedTotal: string | null;
      inState: string;
      outState: string;
      outTotal: string | null;
    },
  ) {
    return {
      registration_number: '41326',
      committee_name: 'Jane Fonda Climate PAC',
      entity_type: 'PCF',
      entity_sub_type: 'PC',
      year,
      fetched_at: '2026-08-12T02:54:22.402100Z',
      register: {
        state: 'reported',
        kind: 'political_committee_or_fund',
        name: 'Jane Fonda Climate PAC',
        party: null,
        office: null,
        district: null,
        registration_date: '2022-10-19',
        termination_date: null,
        as_of: '2026-08-12',
        reason: null,
      },
      split: {
        state: money.splitState,
        reported_total: money.reportedTotal,
        reported_through: money.reportedTotal ? `${year}-07-20` : null,
        named_total: money.namedTotal,
        named_in_kind_total: '0.0000',
        unnamed_total:
          money.reportedTotal && money.namedTotal
            ? String(Number(money.reportedTotal) - Number(money.namedTotal))
            : null,
        stated_split_state: 'agrees',
      },
      money_in: {
        state: money.inState,
        reported_period_start: money.reportedTotal ? `${year}-01-01` : null,
        other_receipts: [],
      },
      money_out: {
        state: money.outState,
        reported_total: money.outTotal,
        reported_through: money.outTotal ? `${year}-07-20` : null,
        by_type: [],
      },
      independent_spending: { state: 'not_reported' },
    };
  }

  /** A year whose filings we hold: real figures under that year's own heading. */
  const YEAR_WITH_FIGURES = {
    splitState: 'shown',
    reportedTotal: '880.0000',
    namedTotal: '700.0000',
    inState: 'reported',
    outState: 'reported',
    outTotal: '120.0000',
  };

  /** The same committee's other year, so a wrong-year answer is recognisable. */
  const OTHER_YEAR_FIGURES = {
    splitState: 'shown',
    reportedTotal: '360.0000',
    namedTotal: '300.0000',
    inState: 'reported',
    outState: 'reported',
    outTotal: '40.0000',
  };

  /** No report figures in our copy: unavailable, never a 0. */
  const NO_FILING = {
    splitState: 'no_reported_total',
    reportedTotal: null,
    namedTotal: null,
    inState: 'not_reported',
    outState: 'not_reported',
    outTotal: null,
  };

  /** The year is outside the records we hold: unreadable, and still never a 0. */
  const OUTSIDE_THE_RECORD = {
    splitState: 'shown',
    reportedTotal: '880.0000',
    namedTotal: null,
    inState: 'unavailable',
    outState: 'unavailable',
    outTotal: null,
  };

  /** Answers a finance read for whichever year it is asked for. */
  function stubFinance(byYear: Record<number, ReturnType<typeof financeFor>>) {
    const calls: string[] = [];
    stubNetwork((url) => {
      calls.push(url);
      const year = Number(new URL(url).searchParams.get('year'));
      const payload = byYear[year];
      return payload ? { status: 200, payload: { data: payload } } : { status: 404 };
    });
    return calls;
  }

  const BOTH_YEARS = {
    2025: financeFor(2025, YEAR_WITH_FIGURES),
    2026: financeFor(2026, OTHER_YEAR_FIGURES),
  };

  it('asks the data service as a browser on the site would, so the copy it warms is the one a browser reads', async () => {
    // Cloudflare's default cache identity includes the Origin header and the API
    // answers it with `Vary: Origin`. Measured 8 Sep 2026: the same address was
    // MISS then HIT with no Origin, then MISS again WITH it, so a read without it
    // saves a copy no reader is handed (issue 2120).
    stubFinance(BOTH_YEARS);

    await serve({ path: `/money/committees/${SLUG}`, year: '2025' });

    const apiCalls = vi
      .mocked(fetch)
      .mock.calls.filter(([url]) => String(url).startsWith('https://api.alethical.com/'));
    expect(apiCalls.length).toBeGreaterThan(0);
    for (const [, init] of apiCalls) {
      expect((init as RequestInit | undefined)?.headers).toMatchObject({
        Origin: 'https://www.alethical.com',
      });
    }
  });

  it('asks the data service for the year in the address, not the default one', async () => {
    const calls = stubFinance(BOTH_YEARS);

    const { status } = await serve({ path: `/money/committees/${SLUG}`, year: '2025' });

    expect(status).toBe(200);
    expect(calls).toContain(
      'https://api.alethical.com/api/v1/committees/41326/finance?year=2025&include_confirmation=false',
    );
    expect(calls.some((url) => url.includes('year=2026'))).toBe(false);
  });

  it('serves the requested year’s figures and none of the other year’s', async () => {
    stubFinance(BOTH_YEARS);

    const { body } = await serve({ path: `/money/committees/${SLUG}`, year: '2025' });

    expect(body).toContain('$880');
    expect(body).toContain('Figures for Jan 1, 2025 – Jul 20, 2025');
    // The exact confusion #2021 describes: the other year's total, under a
    // heading a reader asked to be about 2025.
    expect(body).not.toContain('$360');
  });

  it.each([2026, 2027])('serves the current year %i when the address names none', async (year) => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date(year, 0, 1, 12));
    const calls = stubFinance({ ...BOTH_YEARS, [year]: financeFor(year, OTHER_YEAR_FIGURES) });

    const { body } = await serve({ path: `/money/committees/${SLUG}` });

    expect(calls).toContain(
      `https://api.alethical.com/api/v1/committees/41326/finance?year=${year}&include_confirmation=false`,
    );
    expect(body).toContain('$360');
  });

  // The whole point of the exercise: what Google is told is unchanged, because a
  // preferred address is a reason to set the canonical link and nothing else.
  it('keeps one canonical address per committee, with no year in it', async () => {
    stubFinance(BOTH_YEARS);

    const { body, headers } = await serve({
      path: `/money/committees/${SLUG}`,
      year: '2025',
    });

    expect(body).toContain(
      `<link rel="canonical" href="https://www.alethical.com/money/committees/${SLUG}" />`,
    );
    expect(body).not.toContain(
      'canonical" href="https://www.alethical.com/money/committees/' + SLUG + '?year',
    );
    expect(headers.get('X-Robots-Tag')).toBeUndefined();
  });

  it('describes unavailable report figures for the requested year, never 0', async () => {
    stubFinance({
      2025: financeFor(2025, NO_FILING),
      2026: financeFor(2026, OTHER_YEAR_FIGURES),
    });

    const { body } = await serve({ path: `/money/committees/${SLUG}`, year: '2025' });

    expect(body).toContain('Report total unavailable');
    expect(body).toContain('No 2025 report figures in our copy of the state’s files');
    expect(body).not.toContain('$0');
    expect(body).not.toContain('$360');
  });

  it('says the figures could not be read for a year outside the record, never 0', async () => {
    stubFinance({
      2025: financeFor(2025, OUTSIDE_THE_RECORD),
      2026: financeFor(2026, OTHER_YEAR_FIGURES),
    });

    const { body } = await serve({ path: `/money/committees/${SLUG}`, year: '2025' });

    // Escaped, because the served HTML is what a reader is handed.
    expect(body).toContain(escapeHtml("Couldn't load this"));
    expect(body).not.toContain('$0');
    expect(body).not.toContain('$360');
  });

  it('answers the full payments list in the requested year too', async () => {
    const calls: string[] = [];
    stubNetwork((url) => {
      calls.push(url);
      const parsed = new URL(url);
      const year = Number(parsed.searchParams.get('year'));
      if (parsed.pathname.endsWith('/payments')) {
        return {
          status: 200,
          payload: {
            data: {
              state: 'reported',
              payments: [],
              page: { total_payments: 0 },
              linkable_registration_numbers: [],
            },
          },
        };
      }
      const payload = BOTH_YEARS[year as 2025 | 2026];
      return payload ? { status: 200, payload: { data: payload } } : { status: 404 };
    });

    const { status } = await serve({
      path: `/money/committees/${SLUG}/payments`,
      year: '2025',
    });

    expect(status).toBe(200);
    expect(calls).toContain(
      'https://api.alethical.com/api/v1/committees/41326/finance?year=2025&include_confirmation=false',
    );
    expect(calls.some((url) => url.includes('/payments') && url.includes('year=2025'))).toBe(true);
    expect(calls.some((url) => url.includes('year=2026'))).toBe(false);
  });
});

/**
 * The same defect as #2021 on a different parameter: the payments address wrote
 * `direction: "received"` in and never read the tab, so `?tab=spent` was served
 * the money that came IN under a heading about the money that went out (#2038).
 */
describe('a committee payments address naming a direction is answered in that direction', () => {
  beforeEach(useFixtureYear);
  const SLUG = 'jane-fonda-climate-pac-41326';
  const PAYMENTS = 'https://api.alethical.com/api/v1/committees/41326/payments';

  const FINANCE = {
    registration_number: '41326',
    committee_name: 'Jane Fonda Climate PAC',
    entity_type: 'PCF',
    entity_sub_type: 'PC',
    year: 2026,
    fetched_at: '2026-08-12T02:54:22.402100Z',
    register: {
      state: 'reported',
      kind: 'political_committee_or_fund',
      name: 'Jane Fonda Climate PAC',
      party: null,
      office: null,
      district: null,
      registration_date: '2022-10-19',
      termination_date: null,
      as_of: '2026-08-12',
      reason: null,
    },
    split: {
      state: 'shown',
      reported_total: '2700.0000',
      reported_through: '2026-07-20',
      named_total: '2150.0000',
      named_in_kind_total: '0.0000',
      unnamed_total: '550.0000',
      stated_split_state: 'agrees',
    },
    money_in: {
      state: 'reported',
      reported_period_start: '2026-01-01',
      other_receipts: [],
    },
    money_out: {
      state: 'reported',
      reported_total: '2700.0000',
      reported_through: '2026-07-20',
      by_type: [],
    },
    independent_spending: { state: 'not_reported' },
  };

  /** A donation in, named the way the service names one. */
  const RECEIVED = {
    contributor: 'Ulasich, Andrew',
    contributor_registration_number: null,
    contributor_type: 'Individual',
    amount: '250.0000',
    received_on: '2026-06-02',
    receipt_type: 'Contribution',
    in_kind: 'No',
  };

  /** A payment out, whose fields are a different set entirely. */
  const MADE = {
    vendor_name: 'Square Space',
    vendor_city: 'New York',
    vendor_state: 'NY',
    affected_committee_name: null,
    affected_committee_registration_number: null,
    amount: '412.4900',
    paid_on: '2026-02-19',
    expenditure_type: 'General Expenditure',
    purpose: 'Internet Access and Web Hosting: Website',
    in_kind: 'No',
  };

  /** Answers a payments read with whichever direction it asked for. */
  function stubBothDirections(options: { madeState?: string } = {}) {
    const calls: string[] = [];
    stubNetwork((url) => {
      calls.push(url);
      const parsed = new URL(url);
      if (!parsed.pathname.endsWith('/payments')) {
        return { status: 200, payload: { data: FINANCE } };
      }
      const made = parsed.searchParams.get('direction') === 'made';
      const state = made ? (options.madeState ?? 'reported') : 'reported';
      return {
        status: 200,
        payload: {
          data: {
            state,
            payments: state === 'reported' ? [made ? MADE : RECEIVED] : [],
            page: { total_payments: state === 'reported' ? 1 : null },
            linkable_registration_numbers: [],
          },
        },
      };
    });
    return calls;
  }

  it('asks the data service for the direction in the address', async () => {
    const calls = stubBothDirections();

    const { status } = await serve({
      path: `/money/committees/${SLUG}/payments`,
      tab: 'spent',
    });

    expect(status).toBe(200);
    expect(calls.some((url) => url.startsWith(PAYMENTS) && url.includes('direction=made'))).toBe(
      true,
    );
    expect(calls.some((url) => url.includes('direction=received'))).toBe(false);
  });

  it('serves the payments out, under the heading about payments out', async () => {
    stubBothDirections();

    const { body } = await serve({
      path: `/money/committees/${SLUG}/payments`,
      tab: 'spent',
    });

    // The heading names the committee as well as the direction (§28.7).
    expect(body).toContain(escapeHtml('Where Jane Fonda Climate PAC spent its money'));
    expect(body).toContain('Named payment records');
    expect(body).toContain('Square Space');
    // The exact confusion #2038 describes: a donation in, on a page a reader
    // asked to be about the money going out.
    expect(body).not.toContain('Who gave to');
    expect(body).not.toContain('Ulasich');
  });

  it('still serves the donations in when the address names no direction', async () => {
    const calls = stubBothDirections();

    const { body } = await serve({ path: `/money/committees/${SLUG}/payments` });

    expect(
      calls.some((url) => url.startsWith(PAYMENTS) && url.includes('direction=received')),
    ).toBe(true);
    expect(body).toContain('Who gave to Jane Fonda Climate PAC');
    // The name is in the heading, so the badge under it carries the filed number
    // alone rather than printing the same name again immediately below.
    expect(body).not.toContain('<span class="ps-chip">Jane Fonda Climate PAC</span>');
    expect(body).toContain('Ulasich');
  });

  // A direction is a view of one record, not a record of its own, so the address
  // a reader shares stays the one we call canonical.
  it('keeps one canonical payments address, with no direction in it', async () => {
    stubBothDirections();

    const { body, headers } = await serve({
      path: `/money/committees/${SLUG}/payments`,
      tab: 'spent',
    });

    expect(body).toContain(
      `<link rel="canonical" href="https://www.alethical.com/money/committees/${SLUG}/payments" />`,
    );
    // Filter links carry the direction. Only the canonical URL omits it.
    expect(body.match(/<link rel="canonical"[^>]*>/g)).toHaveLength(1);
    expect(body).toContain(`href="/money/committees/${SLUG}/payments?tab=spent&amp;year=all"`);
    expect(headers.get('X-Robots-Tag')).toBeUndefined();
  });

  it('says no payments are named for the year in the direction asked for', async () => {
    stubBothDirections({ madeState: 'not_reported' });

    const { body } = await serve({
      path: `/money/committees/${SLUG}/payments`,
      tab: 'spent',
    });

    // The empty sentence belongs to payments out, not to donors, and the page
    // still carries the committee's own identity and period.
    expect(body).toContain('No payments named for 2026');
    expect(body).not.toContain('No donors named for 2026');
    expect(body).toContain('Jane Fonda Climate PAC');
    expect(body).not.toContain('Ulasich');
  });

  it('reads an unknown direction as the donations in, exactly as the screen does', async () => {
    const calls = stubBothDirections();

    const { body } = await serve({
      path: `/money/committees/${SLUG}/payments`,
      tab: 'not-a-direction',
    });

    expect(
      calls.some((url) => url.startsWith(PAYMENTS) && url.includes('direction=received')),
    ).toBe(true);
    expect(body).toContain('Who gave to Jane Fonda Climate PAC');
  });
});

/**
 * The reads a committee's own pages hand to the app, so the browser does not ask
 * for them a second time (issue 2024).
 *
 * These 2 addresses were the ones the reuse work missed. The page function read a
 * committee's figures to write the words a reader sees, handed on nothing, and the
 * app then asked the data service for the identical answer and replaced those
 * words with loading placeholders while it waited.
 *
 * Two properties no other case can see:
 *
 * - **Every seeded key is the key the app's own hook asks for.** They come from
 *   the same functions in `lib/committeeMoneyShared.ts` that the hooks call, so a key
 *   cannot drift. A drifted key does not fail loudly: the app quietly fetches
 *   again and the second wait comes back unnoticed.
 * - **The figures and the rows are read together.** Neither read needs the
 *   other's answer, so the count of requests in flight at once is the measurement.
 */
describe('a committee page hands its records to the app', () => {
  const SLUG = 'jane-fonda-climate-pac-41326';

  const FINANCE = {
    registration_number: '41326',
    committee_name: 'Jane Fonda Climate PAC',
    entity_type: 'PCF',
    entity_sub_type: 'PC',
    year: 2026,
    fetched_at: '2026-08-12T02:54:22.402100Z',
    register: {
      state: 'reported',
      kind: 'political_committee_or_fund',
      name: 'Jane Fonda Climate PAC',
      registration_date: '2022-10-19',
      termination_date: null,
      as_of: '2026-08-12',
    },
    split: {
      state: 'shown',
      reported_total: '2700.0000',
      reported_through: '2026-07-20',
      named_total: '2150.0000',
      unnamed_total: '550.0000',
      stated_split_state: 'agrees',
    },
    money_in: { state: 'reported', reported_period_start: '2026-01-01', other_receipts: [] },
    money_out: {
      state: 'reported',
      reported_total: '2700.0000',
      reported_through: '2026-07-20',
      by_type: [],
    },
  };

  const CONFIRMATION = {
    registration_number: '41326',
    current_claim_validated_at: '2026-09-08T11:54:00.000Z',
    confirmed_for: {
      legislator_id: 'a1',
      slug: 'jane-fonda',
      full_name: 'Jane Fonda',
      checked: {
        checked_on: '2026-09-01',
        name_evidence: 'Registered name matches',
        register_verdict: 'Matches',
        party_agreement: 'Matches',
      },
    },
  };

  const RECEIVED_ROW = {
    contributor: 'Ulasich, Andrew',
    contributor_type: 'Individual',
    amount: '250.0000',
    received_on: '2026-06-02',
    receipt_type: 'Contribution',
    in_kind: 'No',
  };

  const MADE_ROW = {
    vendor_name: 'Square Space',
    vendor_city: 'New York',
    vendor_state: 'NY',
    amount: '412.4900',
    paid_on: '2026-02-19',
    expenditure_type: 'General Expenditure',
    purpose: 'Internet Access and Web Hosting: Website',
    in_kind: 'No',
  };

  function paymentsPayload(direction: string | null) {
    const made = direction === 'made';
    return {
      state: 'reported',
      payments: [made ? MADE_ROW : RECEIVED_ROW],
      page: { limit: 250, offset: 0, has_more: false, total_payments: 1 },
      linkable_registration_numbers: [],
      fetched_at: '2026-09-01T12:00:00Z',
    };
  }

  /** Every entry in the served data block, as the app's own reader parses it. */
  function servedData(body: string): {
    key: unknown[];
    payload: Record<string, unknown>;
    validatedAgeMs?: number;
  }[] {
    const block = body.match(
      /<script type="application\/json" id="alethical-page-data">([\s\S]*?)<\/script>/,
    )?.[1];
    if (!block) return [];
    return JSON.parse(block);
  }

  /** Answers both reads, and records how many were in flight at the same moment. */
  function stubCommittee(options: { age?: number } = {}) {
    const calls: string[] = [];
    let inFlight = 0;
    const state = { mostAtOnce: 0 };
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => {
        calls.push(url);
        inFlight += 1;
        state.mostAtOnce = Math.max(state.mostAtOnce, inFlight);
        // One turn of the microtask queue, which is long enough for a second read
        // started in parallel to have been issued and short enough that a read
        // waiting for this one cannot overlap it.
        await Promise.resolve();
        inFlight -= 1;
        const parsed = new URL(url);
        const isPayments = parsed.pathname.endsWith('/payments');
        return {
          ok: true,
          status: 200,
          json: async () => ({
            data: isPayments
              ? paymentsPayload(parsed.searchParams.get('direction'))
              : parsed.pathname.endsWith('/confirmation')
                ? CONFIRMATION
                : FINANCE,
          }),
          headers: {
            get: (name: string) =>
              name.toLowerCase() === 'age' && options.age !== undefined
                ? String(options.age)
                : null,
          },
        } as unknown as Response;
      }),
    );
    return { calls, state };
  }

  it('hands over the year’s figures under the key the committee page asks for', async () => {
    stubCommittee({ age: 42 });

    const { body } = await serve({ path: `/money/committees/${SLUG}`, year: '2026' });

    const finance = servedData(body).find((entry) => entry.key[0] === 'committee-money');
    expect(finance?.key).toEqual(['committee-money', '41326', 2026]);
    expect(finance?.payload).toMatchObject({ registration_number: '41326', year: 2026 });
    expect(finance?.payload).toEqual(FINANCE);
    expect(finance).not.toHaveProperty('validatedAgeMs');
    const confirmation = servedData(body).find(
      (entry) => entry.key[0] === 'committee-confirmation',
    );
    expect(confirmation).toEqual({
      key: ['committee-confirmation', '41326'],
      payload: CONFIRMATION,
      validatedAgeMs: 42_000,
    });
    expect(body).toContain('href="/legislators/jane-fonda?tab=money&amp;year=2026"');
  });

  it('starts the figures and the ownership check together', async () => {
    const { state } = stubCommittee();

    await serve({ path: `/money/committees/${SLUG}`, year: '2026' });

    // The figures, the ownership check, the year's notices and its statements (#2347).
    expect(state.mostAtOnce).toBe(4);
  });

  it('uses the existing age fallback only for the separate ownership answer', async () => {
    stubCommittee();

    const { body } = await serve({ path: `/money/committees/${SLUG}`, year: '2026' });

    expect(servedData(body).map((entry) => entry.validatedAgeMs)).toEqual([
      undefined,
      API_SHARED_CACHE_MAX_AGE_MS,
    ]);
  });

  it('treats an explicit unconfirmed answer as complete, with ordinary kind prose', async () => {
    const confirmation = { ...CONFIRMATION, confirmed_for: null };
    stubNetwork((url) => ({
      status: 200,
      payload: { data: new URL(url).pathname.endsWith('/confirmation') ? confirmation : FINANCE },
      age: 7,
    }));

    const { body, headers, status } = await serve({
      path: `/money/committees/${SLUG}`,
      year: '2026',
    });

    expect(status).toBe(200);
    expect(body).toContain('$2,700');
    expect(body).not.toContain('This record covers the political committee or fund named above');
    expect(body).not.toContain(CONFIRMATION_UNAVAILABLE_LINE);
    expect(body).not.toContain('/legislators/jane-fonda');
    expect(headers.get('Cache-Control')).toContain('s-maxage=300');
    expect(servedData(body)[1]).toEqual({
      key: ['committee-confirmation', '41326'],
      payload: confirmation,
      validatedAgeMs: 7_000,
    });
  });

  it.each([
    { name: 'failed request', status: 500 },
    { name: 'missing confirmation endpoint', status: 404 },
    { name: 'missing answer', status: 200, payload: { registration_number: '41326' } },
    {
      name: 'incomplete member',
      status: 200,
      payload: { ...CONFIRMATION, confirmed_for: { slug: 'jane-fonda' } },
    },
    {
      name: 'different committee',
      status: 200,
      payload: { ...CONFIRMATION, registration_number: '41327' },
    },
  ])(
    'keeps filed money available after $name without seeding an ownership answer',
    async (failure) => {
      stubNetwork((url) =>
        new URL(url).pathname.endsWith('/confirmation')
          ? { status: failure.status, payload: { data: failure.payload } }
          : { status: 200, payload: { data: FINANCE }, age: 42 },
      );

      const { body, headers, status } = await serve({
        path: `/money/committees/${SLUG}`,
        year: '2026',
        category: 'committees',
        sort: 'smallest',
      });

      expect(status).toBe(200);
      expect(body).toContain('$2,700');
      expect(body).toContain(CONFIRMATION_UNAVAILABLE_LINE);
      expect(body).not.toContain('/legislators/jane-fonda');
      expect(body).not.toContain('This record covers the political committee or fund named above');
      expect(headers.get('Cache-Control')).toBe('no-store');
      expect(headers.get('Vercel-Cache-Tag')).toBeUndefined();
      expect(servedData(body)).toEqual([
        { key: ['committee-money', '41326', 2026], payload: FINANCE },
      ]);
      expect(body).toContain(
        `href="/money/committees/${SLUG}?year=2025&amp;category=committees&amp;sort=smallest"`,
      );
    },
  );

  it.each(['', '/payments'])(
    'removes legacy current claims from the dated finance seed at %s',
    async (suffix) => {
      stubNetwork((url) => ({
        status: 200,
        payload: {
          data: new URL(url).pathname.endsWith('/confirmation')
            ? { ...CONFIRMATION, confirmed_for: null }
            : new URL(url).pathname.endsWith('/payments')
              ? paymentsPayload('received')
              : {
                  ...FINANCE,
                  confirmed_for: CONFIRMATION.confirmed_for,
                  current_claim_validated_at: CONFIRMATION.current_claim_validated_at,
                },
        },
        age: 42,
      }));

      const { body } = await serve({ path: `/money/committees/${SLUG}${suffix}`, year: '2026' });

      expect(servedData(body)[0]).toEqual({
        key: ['committee-money', '41326', 2026],
        payload: FINANCE,
      });
      expect(body).not.toContain('/legislators/jane-fonda');
    },
  );

  it('cannot replace failed financial records with a successful ownership answer', async () => {
    stubNetwork((url) =>
      new URL(url).pathname.endsWith('/confirmation')
        ? { status: 200, payload: { data: CONFIRMATION } }
        : { status: 500 },
    );

    const { body, headers, status } = await serve({
      path: `/money/committees/${SLUG}`,
      year: '2026',
    });

    expect(status).toBe(503);
    expect(headers.get('Cache-Control')).toBe('no-store');
    expect(headers.get('Vercel-Cache-Tag')).toBeUndefined();
    expect(servedData(body)).toEqual([]);
    expect(body).not.toContain('$2,700');
  });

  it.each(['', 'gave', 'spent', 'filings', 'about', 'by'])(
    'serves committee tab %s from finance and confirmation, without a payment request or false failure',
    async (tab) => {
      const calls: string[] = [];
      stubNetwork((url) => {
        calls.push(url);
        return new URL(url).pathname.endsWith('/payments')
          ? { status: 500 }
          : {
              status: 200,
              payload: {
                data: new URL(url).pathname.endsWith('/confirmation') ? CONFIRMATION : FINANCE,
              },
            };
      });

      const { body, headers, status } = await serve({
        path: `/money/committees/${SLUG}`,
        year: '2026',
        ...(tab ? { tab } : {}),
      });

      expect(calls.map((url) => new URL(url).pathname + new URL(url).search)).toEqual([
        '/api/v1/committees/41326/finance?year=2026&include_confirmation=false',
        '/api/v1/committees/41326/confirmation',
        // Only Campaign money draws the notices and unlinked-statements cards (#2347).
        ...(tab === 'filings' || tab === 'by'
          ? []
          : [
              '/api/v1/committees/41326/notices?year=2026',
              '/api/v1/committees/41326/disclosure-statements?year=2026',
            ]),
      ]);
      expect(status).toBe(200);
      expect(body).toContain('Jane Fonda Climate PAC');
      expect(body).not.toContain('Couldn’t load payments right now.');
      expect(headers.get('Cache-Control')).toContain('s-maxage=300');
      expect(servedData(body).map((entry) => entry.key)).toEqual([
        ['committee-money', '41326', 2026],
        ['committee-confirmation', '41326'],
      ]);
    },
  );

  it('serves donor choices in committee navigation without changing the finance read or cache contract', async () => {
    const { calls } = stubCommittee();
    const { body, headers } = await serve({
      path: `/money/committees/${SLUG}`,
      year: '2026',
      tab: 'filings',
      category: 'committees',
      sort: 'smallest',
    });
    expect(body).toContain(
      `href="/money/committees/${SLUG}?year=2026&amp;tab=filings&amp;category=committees&amp;sort=smallest"`,
    );
    expect(body).toContain(
      `href="/money/committees/${SLUG}?year=2026&amp;category=committees&amp;sort=smallest"`,
    );
    expect(body).not.toContain('Year 2025');
    expect(body).not.toContain(`/money/committees/${SLUG}/payments?`);
    expect(body).toContain('All years in our copy');
    expect(body).not.toContain('>Money in<');
    expect(calls.map((url) => new URL(url).pathname + new URL(url).search)).toEqual([
      '/api/v1/committees/41326/finance?year=2026&include_confirmation=false',
      '/api/v1/committees/41326/confirmation',
    ]);
    expect(servedData(body).map((entry) => entry.key)).toEqual([
      ['committee-money', '41326', 2026],
      ['committee-confirmation', '41326'],
    ]);
    expect(headers.get('Cache-Control')).toContain('s-maxage=300');
  });

  it('hands the payments view its own first page, in the requested year and direction', async () => {
    const { calls } = stubCommittee({ age: 42 });

    const { body } = await serve({
      path: `/money/committees/${SLUG}/payments`,
      year: '2026',
      tab: 'spent',
    });

    expect(servedData(body).map((entry) => entry.key)).toEqual([
      ['committee-money', '41326', 2026],
      ['committee-payments-list', '41326', 'made', 2026],
    ]);
    expect(calls).toHaveLength(2);
    expect(calls.some((url) => url.includes('/confirmation'))).toBe(false);
    expect(servedData(body).every((entry) => entry.validatedAgeMs === undefined)).toBe(true);
  });

  it('reads the figures and the rows at the same time, not one after the other', async () => {
    const { state } = stubCommittee();

    await serve({ path: `/money/committees/${SLUG}/payments`, year: '2026' });

    // 1 would mean the second read waited for the first to answer, which added a
    // whole round trip to this address's first response for no reason: the
    // registration number comes out of the address and the year out of
    // `campaignMoneyYear`, so neither read needs the other (issue 2024).
    expect(state.mostAtOnce).toBe(2);
  });

  it.each([
    ['full', 'gave', 'rejected'],
    ['full', 'spent', 'unavailable'],
  ])(
    'keeps a %s %s payment read failure truthful and uncacheable (%s)',
    async (view, tab, failure) => {
      stubNetwork((url) =>
        new URL(url).pathname.endsWith('/payments')
          ? failure === 'rejected'
            ? { status: 500 }
            : { status: 200, payload: { data: { state: 'unavailable', payments: [] } } }
          : { status: 200, payload: { data: FINANCE } },
      );
      const { body, headers, status } = await serve({
        path: `/money/committees/${SLUG}${view === 'full' ? '/payments' : ''}`,
        year: '2026',
        tab,
      });
      expect(status).toBe(200);
      expect(body).toContain('Couldn’t load payments right now.');
      expect(body).not.toContain('No donors named');
      expect(body).not.toContain('No payments named');
      expect(body).not.toContain('files we hold name none');
      expect(headers.get('Cache-Control')).toBe('no-store');
      expect(headers.get('Vercel-Cache-Tag')).toBeUndefined();
      expect(servedData(body).map((entry) => entry.key[0])).toEqual(['committee-money']);
    },
  );

  it('reads only the first 50 payments for the first response', async () => {
    const calls: string[] = [];
    stubNetwork((url) => {
      calls.push(url);
      return {
        status: 200,
        payload: {
          data: new URL(url).pathname.endsWith('/payments') ? paymentsPayload('received') : FINANCE,
        },
      };
    });
    await serve({ path: `/money/committees/${SLUG}/payments`, year: '2026' });
    const read = new URL(calls.find((url) => url.includes('/payments'))!);
    expect(read.searchParams.get('limit')).toBe('50');
    expect(read.searchParams.get('offset')).toBe('0');
  });

  it('keeps payment records visible when the report request fails', async () => {
    stubNetwork((url) =>
      new URL(url).pathname.endsWith('/payments')
        ? { status: 200, payload: { data: paymentsPayload('received') } }
        : { status: 500 },
    );
    const { body, headers, status } = await serve({
      path: `/money/committees/${SLUG}/payments`,
      year: '2026',
    });
    expect(status).toBe(200);
    expect(body).toContain('Couldn’t load the report information');
    expect(body).not.toContain('Donors who gave $200');
    expect(body).toContain(
      `rel="canonical" href="https://www.alethical.com/money/committees/${SLUG}/payments"`,
    );
    expect(body).not.toContain('No donors named');
    expect(headers.get('Cache-Control')).toBe('no-store');
    expect(headers.get('Vercel-Cache-Tag')).toBeUndefined();
    expect(servedData(body).map((entry) => entry.key[0])).toEqual(['committee-payments-list']);
  });

  it('returns not found only when neither the register/report nor payments know the committee', async () => {
    stubNetwork(() => ({ status: 404 }));
    const { status } = await serve({ path: `/money/committees/${SLUG}/payments`, year: '2026' });
    expect(status).toBe(404);
  });

  it('serves the committee’s own words when the payments read fails', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => {
        const parsed = new URL(url);
        if (parsed.pathname.endsWith('/payments')) {
          return {
            ok: false,
            status: 500,
            json: async () => ({}),
            headers: { get: () => null },
          } as unknown as Response;
        }
        return {
          ok: true,
          status: 200,
          json: async () => ({ data: FINANCE }),
          headers: { get: () => null },
        } as unknown as Response;
      }),
    );

    const { body, status } = await serve({
      path: `/money/committees/${SLUG}/payments`,
      year: '2026',
    });

    expect(status).toBe(200);
    expect(body).toContain('Jane Fonda Climate PAC');
    // The list is an addition to a page that already reads correctly, so only the
    // list is missing and the app fetches it as it always did.
    expect(servedData(body).map((entry) => entry.key[0])).toEqual(['committee-money']);
  });
});

describe('a record reached under another spelling forwards to its own address', () => {
  it('forwards a committee slug with an old name part, keeping the year asked for', async () => {
    stubNetwork((url) => {
      if (url.includes('/confirmation'))
        return {
          status: 200,
          payload: { data: { registration_number: '41326', confirmed_for: null } },
        };
      return {
        status: 200,
        payload: {
          data: {
            registration_number: '41326',
            committee_name: 'Jane Fonda Climate PAC',
            year: 2025,
            register: {
              state: 'reported',
              kind: 'political_committee_or_fund',
              name: 'Jane Fonda Climate PAC',
            },
            money_in: { state: 'not_reported' },
            money_out: { state: 'not_reported' },
            split: { state: 'no_reported_total' },
          },
        },
      };
    });

    const { status, headers } = await serve({
      path: '/money/committees/jane-fonda-pac-41326',
      year: '2025',
    });

    expect(status).toBe(301);
    expect(headers.get('Location')).toBe(
      'https://www.alethical.com/money/committees/jane-fonda-climate-pac-41326?year=2025',
    );
    expect(headers.get('Cache-Control')).toContain('s-maxage=');
  });

  it('serves the record itself, with its register facts in the head, on its own address', async () => {
    stubNetwork((url) => {
      if (url.includes('/confirmation'))
        return {
          status: 200,
          payload: { data: { registration_number: '41326', confirmed_for: null } },
        };
      return {
        status: 200,
        payload: {
          data: {
            registration_number: '41326',
            committee_name: 'Jane Fonda Climate PAC',
            entity_type: 'PCF',
            entity_sub_type: 'PF',
            year: 2025,
            register: {
              state: 'reported',
              kind: 'political_committee_or_fund',
              name: 'Jane Fonda Climate PAC',
            },
            money_in: { state: 'not_reported' },
            money_out: { state: 'not_reported' },
            split: { state: 'no_reported_total' },
          },
        },
      };
    });

    const { status, body } = await serve({
      path: '/money/committees/jane-fonda-climate-pac-41326',
      year: '2025',
    });

    expect(status).toBe(200);
    expect(body).toContain(
      '<title>Jane Fonda Climate PAC — Minnesota campaign money | Alethical</title>',
    );
    // The description names the Board's kind for it and no figure; the title
    // already carries the name, so the description does not repeat it (§26).
    expect(body).toContain(
      '<meta name="description" content="Money in and money out for a Minnesota political fund, from the state’s own campaign-finance filings." />',
    );
  });

  it('describes a candidate committee by the seat it registered for', async () => {
    useFixtureYear();
    stubNetwork((url) => {
      if (url.includes('/confirmation'))
        return {
          status: 200,
          payload: { data: { registration_number: '19019', confirmed_for: null } },
        };
      return {
        status: 200,
        payload: {
          data: {
            registration_number: '19019',
            committee_name: 'Repinski, Aaron House Committee',
            entity_type: 'PCC',
            year: 2026,
            register: {
              state: 'reported',
              kind: 'candidate_committee',
              name: 'Repinski, Aaron House Committee',
              office: 'House',
              district: '26A',
            },
            money_in: { state: 'not_reported' },
            money_out: { state: 'not_reported' },
            split: { state: 'no_reported_total' },
          },
        },
      };
    });

    const { body } = await serve({
      path: '/money/committees/repinski-aaron-house-committee-19019',
    });

    expect(body).toContain(
      'content="Money in and money out for the candidate committee registered for House District 26A, from Minnesota’s own campaign-finance filings."',
    );
  });
});

describe('a served profile links the committee a person has confirmed as the member’s', () => {
  const profile = {
    slug: 'aaron-repinski',
    full_name: 'Aaron Repinski',
    current_service: { chamber: 'house', district: { code: '26A' } },
  };

  it('adds a Campaign money section with a link to each confirmed committee page', async () => {
    const calls: string[] = [];
    stubNetwork((url) => {
      calls.push(url);
      if (url.includes('/bills?')) return { status: 200, payload: { data: [] } };
      return {
        status: 200,
        payload: {
          data: {
            ...profile,
            campaign_committees: [
              { registration_number: '19019', committee_name: 'Repinski, Aaron House Committee' },
            ],
          },
        },
      };
    });

    const { body, status } = await serve({ path: '/legislators/aaron-repinski' });

    expect(status).toBe(200);
    expect(body).toContain('<h2>Campaign money</h2>');
    expect(body).toContain('href="/money/committees/repinski-aaron-house-committee-19019"');
    expect(body).toContain('Repinski, Aaron House Committee');
    expect(body).toContain('a person has confirmed as Rep. Aaron Repinski’s');
    // The link rides on the record: no money read is spent on a profile address
    // that does not name the money tab.
    expect(calls.some((url) => url.includes('/campaign-finance'))).toBe(false);
    expect(servedProfileData(body).map((entry) => entry.key)).toEqual([
      ['legislator', 'aaron-repinski'],
    ]);
  });

  it('names no committee when the record carries none, or lacks the field', async () => {
    for (const record of [{ ...profile, campaign_committees: [] }, profile]) {
      stubNetwork((url) => {
        if (url.includes('/bills?')) return { status: 200, payload: { data: [] } };
        return { status: 200, payload: { data: record } };
      });
      const { body, status } = await serve({ path: '/legislators/aaron-repinski' });
      expect(status).toBe(200);
      expect(body).not.toContain('Campaign money</h2>');
      expect(body).not.toContain('/money/committees/');
      expect(body).toContain('<h1>Rep. Aaron Repinski</h1>');
    }
  });
});

describe('bill action and vote first responses', () => {
  const id = '94-2025-HF719';
  const bill = {
    id,
    title: 'Test bill',
    chief_sponsors: [],
    actions: [
      {
        action_number: 1,
        action_text: 'Introduction and first reading, referred to',
        committee_name: 'Taxes',
        action_at: '2025-01-01',
      },
    ],
  };
  const roll = {
    id: 'roll-1',
    chamber: 'house',
    motion_text: 'Third reading',
    result_text: 'Bill was passed',
    occurred_at: '2025-05-01',
    yes_count: 1,
    no_count: 0,
    official_url: 'https://www.house.mn.gov/votes/test',
    records: [
      { legislator_id: 'a', legislator_name: 'Anna Member', party: 'DFL', vote_value: 'yes' },
    ],
  };
  it('reads only the requested bill concurrently and passes the same records to the app', async () => {
    const starts: string[] = [];
    let resolveDetail!: (response: Response) => void;
    const pending = new Promise<Response>((resolve) => {
      resolveDetail = resolve;
    });
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) => {
        starts.push(url);
        return url.endsWith('/votes')
          ? Promise.resolve(
              new Response(JSON.stringify({ data: [roll], page: { has_more: false } }), {
                headers: { Age: '60' },
              }),
            )
          : pending;
      }),
    );
    const result = serve({ path: `/bills/${id}` });
    await vi.waitFor(() => expect(starts).toHaveLength(2));
    expect(starts.every((url) => url.includes(`/bills/${id}`))).toBe(true);
    resolveDetail(new Response(JSON.stringify({ data: bill }), { headers: { Age: '20' } }));
    const { body, status } = await result;
    expect(status).toBe(200);
    expect(body).toContain('Taxes');
    expect(body).toContain('Final passage');
    expect(body).toContain('Anna Member');
    const data = body.match(
      /<script type="application\/json" id="alethical-page-data">(.*?)<\/script>/s,
    )?.[1];
    expect(data).toBeDefined();
    expect(JSON.parse(data!)).toEqual([
      { key: ['bill', id], payload: bill, validatedAgeMs: 20_000 },
      { key: ['bill-votes', id], payload: [roll], validatedAgeMs: 60_000 },
    ]);
  });

  it.each(['failure', 'incomplete', 'too-old'])(
    'does not cache %s votes or claim there were no votes',
    async (mode) => {
      stubNetwork((url) =>
        url.endsWith('/votes')
          ? mode === 'failure'
            ? { status: 503 }
            : {
                status: 200,
                payload: { data: [roll], page: { has_more: mode === 'incomplete' } },
                age: mode === 'too-old' ? 361 : 0,
              }
          : { status: 200, payload: { data: bill } },
      );
      const { body, headers } = await serve({ path: `/bills/${id}` });
      expect(headers.get('Cache-Control')).toBe('no-store');
      expect(headers.get('Vercel-Cache-Tag')).toBeUndefined();
      expect(body).toContain('Couldn’t load bill’s votes');
      expect(body).not.toContain('No recorded roll-call votes');
      expect(body).not.toContain('Final passage');
    },
  );

  it('fails closed when the detail cache is past its allowance', async () => {
    stubNetwork((url) =>
      url.endsWith('/votes')
        ? { status: 200, payload: { data: [] } }
        : { status: 200, age: 361, payload: { data: bill } },
    );
    const { status, headers, body } = await serve({ path: `/bills/${id}` });
    expect(status).toBe(503);
    expect(headers.get('Cache-Control')).toBe('no-store');
    expect(headers.get('Vercel-Cache-Tag')).toBeUndefined();
    expect(body).not.toContain('Anna Member');
  });

  it('rebuilds from new votes after a failed refresh instead of retaining an old function-local copy', async () => {
    let state: 'old' | 'failure' | 'new' = 'old';
    stubNetwork((url) =>
      !url.endsWith('/votes')
        ? { status: 200, payload: { data: bill } }
        : state === 'failure'
          ? { status: 503 }
          : { status: 200, payload: { data: state === 'old' ? [] : [roll] }, age: 0 },
    );
    expect((await serve({ path: `/bills/${id}` })).body).toContain('No recorded roll-call votes');
    state = 'failure';
    expect((await serve({ path: `/bills/${id}` })).headers.get('Cache-Control')).toBe('no-store');
    state = 'new';
    const fresh = await serve({ path: `/bills/${id}` });
    expect(fresh.body).toContain('Final passage');
    expect(fresh.body).toContain('Anna Member');
    expect(fresh.headers.get('Cache-Control')).toBe(
      'public, max-age=0, s-maxage=300, stale-while-revalidate=300, stale-if-error=300',
    );
  });
});

it('serves the mail demo as a private blank shell with early invitation capture', async () => {
  const network = vi.fn();
  vi.stubGlobal('fetch', network);
  const { body, headers, status } = await serve({
    path: '/mail-upload',
    invite: 'accidental-secret',
  });
  expect(status).toBe(200);
  expect(headers.get('Cache-Control')).toBe('private, no-store');
  expect(headers.get('X-Robots-Tag')).toBe('noindex, nofollow');
  expect(headers.get('Referrer-Policy')).toBe('no-referrer');
  expect(headers.get('Vercel-Cache-Tag')).toBeUndefined();
  expect(body).toContain('Upload political mail | Alethical');
  expect(body).toContain('<script src="/mail-upload-bootstrap.js"></script>');
  expect(body.indexOf('/mail-upload-bootstrap.js')).toBeLessThan(body.indexOf('/fonts.css'));
  expect(body).not.toContain('accidental-secret');
  expect(body).not.toContain('Home snapshot');
  expect(body).not.toContain('cloudflareinsights');
  expect(network).not.toHaveBeenCalled();
});
