import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { clearReadCache } from '../api/read';
import { Bill, citationLabel } from '../pages/Bill';
import {
  billCountLine,
  billPages,
  billsPath,
  clearBillListCache,
  Legislation,
  pageNumber,
} from '../pages/Legislation';
import {
  actionRow,
  billCode,
  billHeading,
  dayLabel,
  orderActions,
  orderVersions,
  ownAuthors,
  seatLabel,
  sessionShortLabel,
  versionInSentence,
  versionLabel,
  versionPhrase,
  versionTitle,
  voteForAction,
  type BillDetail,
  type ServedVote,
} from '../pages/legislationRecords';
import { RollCall, matchingMembers, recordedFilters, rollTallies } from '../pages/RollCall';
import { matchRoute } from '../routes';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const API = 'https://api.example.test';

vi.mock('../auth/session', () => ({
  useResearchSession: () => ({
    apiBaseUrl: 'https://api.example.test',
    accessToken: 'token',
  }),
}));

function json(data: unknown, status = 200, page?: unknown) {
  return new Response(JSON.stringify(page ? { data, page } : { data }), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

const missing = () => new Response('{}', { status: 404 });
const broken = () => new Response('{}', { status: 500 });

const SESSIONS = [
  {
    slug: '94-2025-regular',
    name: '94th Legislature (2025 - 2026) Regular Session',
    is_current: true,
    session_number: 94,
    year_start: 2025,
    year_end: 2026,
  },
  {
    slug: '94-2025-special-1',
    name: '94th Legislature (2025) First Special Session',
    is_current: false,
    session_number: 94,
    year_start: 2025,
    year_end: 2025,
  },
];

const COUNTS = {
  current_legislature_bills: {
    state: 'reported',
    count: 10518,
    first_year: 2025,
    last_year: 2026,
    copied_at: '2026-07-14T18:48:17Z',
  },
};

const LIST_ROW = {
  id: '94-2025-SF334',
  file_type: 'SF',
  file_number: 334,
  current_status: 'Chapter number',
  status_key: 'signed_into_law',
  latest_action_at: '2026-05-17T00:00:00Z',
  ai_analysis: {
    short_title: 'New Council and Fund to Modernize Human Services IT',
  },
};

const STATUTORY = 'A bill for an act relating to state government; creating a council';

const DETAIL: BillDetail = {
  id: '94-2025-SF334',
  title: STATUTORY,
  session: SESSIONS[0],
  description: 'Human Services Systems Modernization Advisory Council; creation',
  current_status: 'Chapter number',
  status_key: 'signed_into_law',
  latest_action_at: '2026-05-17T00:00:00Z',
  last_pulled_at: '2026-10-26T13:34:30Z',
  official_url: 'https://www.revisor.mn.gov/bills/94/2025/0/SF/334/versions/3/',
  is_omnibus: false,
  companion: { id: '94-2025-HF744', code: 'HF 744' },
  all_sponsors: [
    {
      name: 'Kari Rehrauer',
      role: 'co_author',
      legislator_id: 'leg-kari',
      source_order: 6,
      source_chamber: 'house',
      chamber: 'house',
      district: 'District 35B',
    },
    {
      name: 'Julia E. Coleman',
      role: 'co_author',
      legislator_id: 'leg-julia',
      source_order: 3,
      source_chamber: 'senate',
      chamber: 'senate',
      district: 'District 48',
    },
    {
      name: 'Melissa H. Wiklund',
      role: 'chief_author',
      legislator_id: 'leg-melissa',
      source_order: 1,
      source_chamber: 'senate',
      chamber: 'senate',
      district: 'District 51',
    },
  ],
  ai_analysis: {
    short_title: 'New Council and Fund to Modernize Human Services IT',
    summary:
      'The bill SF 334 establishes an advisory council of state, county, and Tribal representatives.',
    citations: [
      {
        id: 'laws.0.2.0-0',
        label: 'Sec. 2',
        excerpt: 'The commissioners must present the proposal to the council.',
        section_id: 'laws.0.2.0',
        section_order: 2,
        section_topic: 'Human services systems modernization advisory council',
      },
    ],
  },
  actions: [
    {
      action_number: 1,
      action_text: 'Introduction and first reading',
      action_at: '2025-01-21T00:00:00Z',
    },
    {
      action_number: 2,
      action_text: 'Referred to',
      committee_name: 'State and Local Government',
      committee_id: 'c0a8e1d2-1111-4222-8333-444455556666',
      chamber: 'senate',
      action_at: '2025-01-21T00:00:00Z',
    },
    {
      action_number: 7,
      action_text: 'Third reading Passed as amended',
      action_at: '2025-02-10T00:00:00Z',
      roll_call_text: '62-0',
    },
  ],
  versions: [
    {
      version_code: '0',
      version_name: '2025.0-SF0334-0',
      document_date: '2025-01-16T14:02:47Z',
      html_url: 'https://www.revisor.mn.gov/bills/94/2025/0/SF/334/versions/0/',
      is_current: false,
    },
    {
      version_code: '3',
      version_name: '2025.0-SF0334-3',
      document_date: '2026-05-19T12:26:09Z',
      html_url: 'https://www.revisor.mn.gov/bills/94/2025/0/SF/334/versions/3/',
      is_current: true,
    },
    {
      version_code: 'session-law',
      version_name: 'Session Law — Chapter 120',
      document_date: '2026-05-27T00:00:00Z',
      html_url: 'https://www.revisor.mn.gov/laws/2026/0/Session+Law/Chapter/120/',
      is_current: false,
    },
  ],
  summary_source_version: {
    version_code: '3',
    version_name: '2025.0-SF0334-3',
    document_date: '2026-05-19T12:26:09Z',
    html_url: 'https://www.revisor.mn.gov/bills/94/2025/0/SF/334/versions/3/',
  },
};

const VOTE_ID = '0b0a4d2e-5c7f-4e1a-9b3d-8f2c6a1e7d90';

const VOTE: ServedVote = {
  id: VOTE_ID,
  motion_text: 'S.F. No. 334 was read the third time, as amended, and placed on its final passage.',
  result_text: 'Third reading Passed as amended',
  chamber: 'senate',
  yes_count: 62,
  no_count: 0,
  absent_count: 0,
  excused_count: 0,
  present_count: 0,
  occurred_at: '2025-02-10T00:00:00Z',
  official_url: 'https://www.senate.mn/journals/2025-2026/2025021004.pdf#page=30',
  records: [
    {
      legislator_id: 'leg-jim',
      legislator_name: 'Jim Abeler',
      party: 'R',
      district: '35',
      vote_value: 'yes',
    },
    {
      legislator_id: 'leg-melissa',
      legislator_name: 'Melissa H. Wiklund',
      party: null,
      vote_value: 'yes',
    },
  ],
};

const AUTHORS = {
  bill: { id: '94-2025-SF334' },
  authors: [
    {
      ...DETAIL.all_sponsors![2],
      campaign_accounts: {
        link_state: 'confirmed',
        confirmed: [
          {
            registration_number: '17393',
            committee_name: 'Wiklund, Melissa Halvorson Senate Committee',
          },
        ],
      },
    },
    {
      ...DETAIL.all_sponsors![1],
      campaign_accounts: { link_state: 'unconfirmed', confirmed: [] },
    },
    // A companion bill's author, named in the House file: not this bill's author.
    {
      ...DETAIL.all_sponsors![0],
      campaign_accounts: { link_state: 'confirmed', confirmed: [] },
    },
  ],
};

let container: HTMLDivElement;
let root: Root;
let requests: string[];

beforeEach(() => {
  clearReadCache();
  clearBillListCache();
  container = document.createElement('div');
  document.body.append(container);
  root = createRoot(container);
  requests = [];
  window.scrollTo = vi.fn() as unknown as typeof window.scrollTo;
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  vi.unstubAllGlobals();
});

type Answer = (url: string) => Response | Promise<Response>;

async function settle() {
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
}

async function render(path: string, element: () => React.ReactElement, answer: Answer) {
  window.history.replaceState(null, '', path);
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      requests.push(input);
      return answer(input);
    }),
  );
  await act(async () => {
    root.render(element());
  });
  await settle();
  await settle();
}

/** The page's words, with the no-break spaces that keep dates whole read as spaces. */
function text() {
  return (container.textContent ?? '').replace(/\u00a0/g, ' ');
}

describe('legislation records', () => {
  it('names a bill by its plain-language title, else its number, never its legal title', () => {
    expect(billHeading('Plain title', 'HF 1')).toBe('Plain title');
    expect(billHeading(null, 'HF 1')).toBe('HF 1');
    expect(billHeading('  ', 'SF 2')).toBe('SF 2');
    expect(billCode(null, null, '94-2025s1-HF1')).toBe('HF 1');
    expect(billCode('SF', 334)).toBe('SF 334');
  });

  it('prints the record’s own day and drops what will not parse', () => {
    expect(dayLabel('2025-02-10T00:00:00Z')).toBe('Feb 10, 2025');
    expect(dayLabel('2026-05-17')).toBe('May 17, 2026');
    expect(dayLabel(null)).toBeNull();
    expect(dayLabel('05/17/26')).toBeNull();
  });

  it('labels sessions short', () => {
    expect(sessionShortLabel(SESSIONS[0])).toBe('2025–26');
    expect(sessionShortLabel(SESSIONS[1])).toBe('2025 First Special');
  });

  it('labels and orders versions as alethical.com does', () => {
    expect(versionLabel('0', '2025.0-SF0334-0')).toBe('As introduced');
    expect(versionLabel('ue-1', '2025.0-UES0334-1')).toBe('1st unofficial engrossment');
    expect(versionLabel('3', '2025.0-SF0334-3')).toBe('3rd engrossment');
    expect(versionLabel('x', '2026.0-CCRHF1141A')).toBe('Conference committee report');
    expect(versionPhrase('As introduced')).toBe('introduced');
    // "version" is added once, never to a name that already says it.
    expect(versionTitle('As introduced')).toBe('Introduced version');
    expect(versionTitle('3rd engrossment')).toBe('3rd engrossment version');
    expect(versionTitle('Current version')).toBe('Current version');
    expect(versionInSentence('As introduced')).toBe('introduced version');
    expect(versionInSentence('Current version')).toBe('current version');
    expect(versionInSentence('Bill version')).toBe('bill version');
    const rows = orderVersions(DETAIL.versions!, DETAIL.actions!);
    expect(rows.map((row) => row.label)).toEqual([
      'Session Law — Chapter 120',
      '3rd engrossment',
      'As introduced',
    ]);
    // "As introduced" carries the introduction action's date, not the file stamp.
    expect(rows[2].date).toBe('Jan 21, 2025');
  });

  it('completes an action that stops on a preposition and finds its 1 roll call', () => {
    const rows = orderActions(DETAIL.actions!).map(actionRow);
    expect(rows[0]?.text).toBe('Third reading Passed as amended · 62-0');
    // Same-day actions keep the Legislature's own order.
    expect(rows.map((row) => row?.text)).toEqual([
      'Third reading Passed as amended · 62-0',
      'Introduction and first reading',
      'Referred to State and Local Government',
    ]);
    expect(voteForAction(rows[0]!, [VOTE])?.id).toBe(VOTE_ID);
    expect(voteForAction(rows[0]!, [VOTE, { ...VOTE, id: 'vote-2' }])).toBeNull();
    expect(voteForAction(rows[0]!, [{ ...VOTE, occurred_at: '2026-05-17T00:00:00Z' }])).toBeNull();
  });

  it('keeps this bill’s own authors, chief authors first', () => {
    const authors = ownAuthors(DETAIL.all_sponsors!, 'Senate');
    expect(authors.map((author) => author.name)).toEqual([
      'Melissa H. Wiklund',
      'Julia E. Coleman',
    ]);
    expect(seatLabel('District 51', 'senate')).toBe('Senate District 51');
  });

  it('builds the list read on the server', () => {
    expect(billsPath({ q: ' sf334 ', session: '', chamber: 'senate', status: '' }, 2)).toBe(
      '/bills?limit=20&offset=20&view=directory&include=file_type%2Cfile_number%2Clatest_action_at&q=sf334&chamber=senate',
    );
    expect(billCountLine(4012, '2025–26')).toBe('4,012 bills · 2025–26 session');
    expect(billCountLine(1, null)).toBe('1 bill');
    expect(billPages(41)).toBe(3);
    expect(pageNumber('x')).toBe(1);
  });

  it('labels citations as alethical.com does', () => {
    expect(citationLabel('Sec. 2', 'Council')).toBe('Sec. 2 · Council');
    expect(citationLabel('SF 334, Sec. 14. TRANSFER.', 'Transfer')).toBe('Sec. 14. TRANSFER');
    expect(citationLabel('Sec. 5 · Human services ad…', 'Human services council')).toBe(
      'Sec. 5 · Human services council',
    );
  });

  it('never prints an unrecorded absent count as 0', () => {
    // Yes and No come from the official record, 0 included; Absent and Excused
    // are never read from it, so a served 0 or 3 there still reads "Not recorded".
    expect(rollTallies({ ...VOTE, absent_count: 3 })).toEqual([
      { label: 'Yes', value: '62' },
      { label: 'No', value: '0' },
      { label: 'Absent', value: 'Not recorded' },
      { label: 'Excused', value: 'Not recorded' },
    ]);
    expect(recordedFilters(VOTE.records!).map((item) => item.label)).toEqual(['All', 'Yes']);
  });
});

function legislationAnswer(list: Answer, sessions: unknown[] = SESSIONS): Answer {
  return (url) => {
    if (url.endsWith('/sessions')) return json(sessions);
    if (url.includes('/finance/landing/counts')) return json(COUNTS);
    return list(url);
  };
}

const renderLegislation = (path: string, answer: Answer, sessions: unknown[] = SESSIONS) =>
  render(
    path,
    () => <Legislation match={matchRoute('/bills')!} />,
    legislationAnswer(answer, sessions),
  );

describe('Legislation', () => {
  it('lists bills with their count, session, chamber, status and date', async () => {
    await renderLegislation('/bills', () =>
      json(
        [
          LIST_ROW,
          {
            ...LIST_ROW,
            id: '94-2025-HF9',
            file_type: 'HF',
            file_number: 9,
            description: 'Official description for the House bill',
            official_url: 'https://www.revisor.mn.gov/bills/94/2025/0/HF/9/versions/1/',
            summary_available: false,
            ai_analysis: null,
          },
        ],
        200,
        {
          total: 4012,
        },
      ),
    );
    expect(requests).toContain(
      `${API}/api/v1/bills?limit=20&offset=0&view=directory&include=file_type%2Cfile_number%2Clatest_action_at`,
    );
    expect(container.querySelector('h1')?.textContent).toBe('Legislation');
    expect(text()).toContain('Minnesota Legislature · revisor.mn.gov · Updated Jul 14, 2026');
    expect(text()).toContain('4,012 bills · 2025–26 session');
    const rows = [...container.querySelectorAll<HTMLAnchorElement>('.lg-row')];
    expect(rows[0].getAttribute('href')).toBe('/bills/94-2025-SF334?from=%2Fbills');
    expect(rows[0].textContent).toContain('New Council and Fund to Modernize Human Services IT');
    const meta = rows[0].querySelector('.lg-row-meta')?.textContent;
    // Each dot ends its line, so the date never starts a phone line with one.
    expect(meta).toBe('2025–26\u00a0· Senate\u00a0· Signed into Law\u00a0· May\u00a017,\u00a02026');
    expect(rows[1].querySelector('.lg-row-title')?.textContent).toBe(
      'Official description for the House bill',
    );
    const unavailable = rows[1].closest('li')!.querySelector('.f-bill-summary-unavailable')!;
    expect(unavailable.textContent).toContain('Summary unavailable');
    expect(unavailable.querySelector('a')?.getAttribute('href')).toBe(
      'https://www.revisor.mn.gov/bills/94/2025/0/HF/9/',
    );
    expect(rows[1].querySelector('a')).toBeNull();
    expect(rows[1].getAttribute('href')).toBe('/bills/94-2025-HF9?from=%2Fbills');
    expect(text()).toContain('Page 1 of 201');
    expect(text()).not.toContain('Clear all');
  });

  it('updates and clears search as you type while keeping filters', async () => {
    await renderLegislation('/bills?chamber=senate&status=vetoed&page=2&q=before', () =>
      json([LIST_ROW], 200, { total: 50 }),
    );
    const input = container.querySelector<HTMLInputElement>('#bills-q')!;
    async function enter(value: string) {
      await act(async () => {
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(
          input,
          value,
        );
        input.dispatchEvent(new Event('input', { bubbles: true }));
      });
      await act(async () => vi.advanceTimersByTimeAsync(250));
    }
    vi.useFakeTimers();
    try {
      await enter('Example');
      const params = new URLSearchParams(window.location.search);
      expect(params.get('q')).toBe('Example');
      expect(params.get('chamber')).toBe('senate');
      expect(params.get('status')).toBe('vetoed');
      expect(params.has('page')).toBe(false);
      expect(requests.at(-1)).toContain('q=Example');
      await enter('');
      expect(new URLSearchParams(window.location.search).has('q')).toBe(false);
    } finally {
      vi.useRealTimers();
    }
  });

  it('makes one request for the next search after retrying a failed query', async () => {
    await renderLegislation('/bills?q=first', (url) =>
      new URL(url).searchParams.get('q') === 'first'
        ? json(null, 503)
        : new Promise<Response>(() => {}),
    );
    const retry = [...container.querySelectorAll('button')].find(
      (button) => button.textContent === 'Try again',
    )!;
    await act(async () => retry.click());
    await settle();
    expect(requests.filter((url) => url.includes('q=first'))).toHaveLength(2);

    vi.useFakeTimers();
    try {
      const input = container.querySelector<HTMLInputElement>('#bills-q')!;
      await act(async () => {
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(
          input,
          'second',
        );
        input.dispatchEvent(new Event('input', { bubbles: true }));
      });
      await act(async () => vi.advanceTimersByTimeAsync(250));
      expect(requests.filter((url) => url.includes('q=second'))).toHaveLength(1);
    } finally {
      vi.useRealTimers();
    }
  });

  it('shows the empty state when nothing matches', async () => {
    await renderLegislation('/bills?q=zzzz&status=vetoed', () => json([], 200, { total: 0 }));
    expect(requests).toContain(
      `${API}/api/v1/bills?limit=20&offset=0&view=directory&include=file_type%2Cfile_number%2Clatest_action_at&q=zzzz&status=vetoed`,
    );
    expect(text()).toContain('0 bills · 2025–26 session');
    expect(text()).toContain('No matching records');
    expect(text()).toContain('Try another name or bill number');
    expect(text()).toContain('Clear all');
    expect((container.querySelector('#bills-q') as HTMLInputElement).value).toBe('zzzz');
  });

  it('says a failed load is on our side and offers Try again', async () => {
    let calls = 0;
    await renderLegislation('/bills', () => {
      calls += 1;
      return calls === 1 ? broken() : json([LIST_ROW], 200, { total: 1 });
    });
    expect(container.querySelector('[role="alert"]')?.textContent).toContain(
      'Couldn’t load results. This is a problem on our side.',
    );
    const retry = [...container.querySelectorAll('button')].find(
      (button) => button.textContent === 'Try again',
    )!;
    await act(async () => retry.click());
    await settle();
    expect(container.querySelector('[role="alert"]')).toBeNull();
    expect(text()).toContain('1 bill · 2025–26 session');
  });

  it('says a new Legislature has no bills yet and links to the last one', async () => {
    const sessions = [
      {
        slug: '95-2027-regular',
        name: '95th Legislature (2027 - 2028) Regular Session',
        is_current: true,
        session_number: 95,
        year_start: 2027,
        year_end: 2028,
      },
      ...SESSIONS.map((session) => ({ ...session, is_current: false })),
    ];
    await renderLegislation('/bills', () => json([], 200, { total: 0 }), sessions);
    expect(text()).toContain('No 2027–28 bills yet');
    expect(text()).toContain('New bills show here as soon as we collect them');
    expect(text()).not.toContain('No matching records');
    const previous = [...container.querySelectorAll('button')].find(
      (button) => button.textContent === 'See 2025–26 bills',
    )!;
    await act(async () => previous.click());
    await settle();
    expect(window.location.search).toContain('session=94-2025-regular');
  });

  it('replaces the new-Legislature empty state with its first bill before a summary exists', async () => {
    const bill = {
      id: '95-2027-SF2483',
      file_type: 'SF',
      file_number: 2483,
      description: 'Local road funding modified.',
      official_url: 'https://www.revisor.mn.gov/bills/95/2027/0/SF/2483/',
      summary_available: false,
      ai_analysis: null,
    };
    await renderLegislation('/bills', () => json([bill], 200, { total: 1 }), [
      {
        slug: '95-2027-regular',
        name: '95th Legislature (2027 - 2028) Regular Session',
        is_current: true,
        session_number: 95,
        year_start: 2027,
        year_end: 2028,
      },
    ]);
    expect(text()).toContain('1 bill · 2027–28 session');
    expect(text()).not.toContain('No 2027–28 bills yet');
    const row = container.querySelector('.lg-row')!;
    expect(row.getAttribute('href')).toBe('/bills/95-2027-SF2483?from=%2Fbills');
    expect(row.querySelector('.lg-row-title')?.textContent).toBe(bill.description);
    expect(row.closest('li')!.textContent).toContain('Summary unavailable');
  });

  it('returns an out-of-range page to held bills without saying there are none', async () => {
    const sessions = [
      {
        slug: '95-2027-regular',
        name: '95th Legislature (2027 - 2028) Regular Session',
        is_current: true,
        session_number: 95,
        year_start: 2027,
        year_end: 2028,
      },
      ...SESSIONS.map((session) => ({ ...session, is_current: false })),
    ];
    let finish: (response: Response) => void = () => {};
    const lastPage = new Promise<Response>((resolve) => {
      finish = resolve;
    });
    await renderLegislation(
      '/bills?page=3',
      (url) => (url.includes('offset=40') ? json([], 200, { total: 21 }) : lastPage),
      sessions,
    );
    expect(text()).toContain('21 bills');
    expect(text()).not.toContain('No 2027–28 bills yet');
    expect(text()).not.toContain('No matching records');
    expect(text()).not.toContain('See 2025–26 bills');
    await act(async () => finish(json([LIST_ROW], 200, { total: 21 })));
    await settle();
    expect(window.location.search).toContain('page=2');
    expect(text()).toContain('Page 2 of 2');
  });

  it('keeps the no-match wording when a new Legislature is searched', async () => {
    const sessions = [
      {
        slug: '95-2027-regular',
        name: '95th Legislature (2027 - 2028) Regular Session',
        is_current: true,
        session_number: 95,
        year_start: 2027,
        year_end: 2028,
      },
      ...SESSIONS.map((session) => ({ ...session, is_current: false })),
    ];
    await renderLegislation('/bills?q=zzzz', () => json([], 200, { total: 0 }), sessions);
    expect(text()).toContain('No matching records');
    expect(text()).not.toContain('yet');
  });

  it('builds the Session menu from the sessions the server serves, current first', async () => {
    await renderLegislation('/bills', () => json([LIST_ROW], 200, { total: 1 }));
    expect(requests).toContain(`${API}/api/v1/sessions`);
    const button = [...container.querySelectorAll('button')].find((item) =>
      item.textContent?.startsWith('Session:'),
    )!;
    expect(button.textContent).toContain('2025–26');
    await act(async () => button.click());
    const options = [...container.querySelectorAll('[role="option"]')].map(
      (item) => item.textContent,
    );
    expect(options).toEqual(['2025–26', '2025 First Special']);
  });

  it('keeps the Session menu with 1 option when 1 session is held', async () => {
    await renderLegislation('/bills', () => json([LIST_ROW], 200, { total: 1 }), [SESSIONS[0]]);
    const button = [...container.querySelectorAll('button')].find((item) =>
      item.textContent?.startsWith('Session:'),
    )!;
    await act(async () => button.click());
    expect([...container.querySelectorAll('[role="option"]')].map((i) => i.textContent)).toEqual([
      '2025–26',
    ]);
  });

  it('puts the count line under the menus and the note under the list', async () => {
    await renderLegislation('/bills', () => json([LIST_ROW], 200, { total: 1 }));
    expect(container.querySelector('.lg-count')?.classList.contains('f-count-line')).toBe(true);
    const note = container.querySelector('.lg-note');
    expect(note?.classList.contains('f-section-note')).toBe(true);
    expect(note?.previousElementSibling?.classList.contains('lg-list')).toBe(true);
    expect(container.querySelector('.lg-intro')?.textContent?.trim().endsWith('.')).toBe(false);
  });

  it('reads an unknown session as no matching records, not a failure', async () => {
    await renderLegislation('/bills?session=93-2023-regular', missing);
    expect(container.querySelector('[role="alert"]')).toBeNull();
    expect(text()).toContain('No matching records');
  });
});

function billAnswer(
  overrides: {
    detail?: Answer;
    votes?: Answer;
    /** The roll call's own read, `/votes/{id}`. */
    vote?: Answer;
    authors?: Answer;
    text?: Answer;
  } = {},
): Answer {
  return (url) => {
    if (url.includes('/finance/bills/')) return (overrides.authors ?? (() => json(AUTHORS)))(url);
    if (url.includes('/api/v1/votes/')) {
      return (overrides.vote ?? (() => json({ bill_id: DETAIL.id, ...VOTE })))(url);
    }
    if (url.includes('/votes')) return (overrides.votes ?? (() => json([VOTE])))(url);
    if (url.includes('/text')) {
      return (
        overrides.text ??
        (() =>
          json({
            version_code: '3',
            sections: [
              {
                section_id: 'laws.0.1.0',
                source_order: 1,
                heading: 'Section 1.',
                text: 'new text begin (a) The fund is created. new text end',
              },
              {
                section_id: 'laws.0.2.0',
                source_order: 2,
                heading: 'Sec. 2. COUNCIL.',
                text: 'The council deleted text begin may deleted text end must meet.',
              },
            ],
          }))
      )(url);
    }
    return (overrides.detail ?? (() => json(DETAIL)))(url);
  };
}

const renderBill = (path: string, answer: Answer) =>
  render(path, () => <Bill match={matchRoute(path.split('?')[0])!} />, answer);

describe('Bill', () => {
  it('links the two documented HF 5 provisions and signers to their original pages only in the matching session', async () => {
    for (const [id, matches] of [
      ['94-2025-HF5', true],
      ['94-2025-1-HF5', false],
      ['94-2025-SF5', false],
    ] as const) {
      await renderBill('/bills/' + id, billAnswer({ detail: () => json({ ...DETAIL, id }) }));
      const position = [...container.querySelectorAll('section')].find(
        (section) => section.querySelector('h2')?.textContent === 'Organizations and positions',
      );
      expect(Boolean(position)).toBe(matches);
      if (!matches) continue;
      expect(position?.textContent).toContain('gas tax inflator and the delivery fee');
      expect(position?.querySelector('a[href*="/principals/444"]')).not.toBeNull();
      const letter = [...position!.querySelectorAll('a[href*="hf5-chamber"]')].map(
        (link) => new URL((link as HTMLAnchorElement).href).searchParams,
      );
      expect(letter.map((params) => params.get('page'))).toEqual(['1', '2']);
      expect(letter[0].get('version')).toHaveLength(64);
    }
  });

  it('heads the bill with its plain-language title and shows the summary', async () => {
    await renderBill('/bills/94-2025-SF334?from=%2Fbills', billAnswer());
    expect(requests).toContain(
      `${API}/api/v1/bills/94-2025-SF334?include=ai_analysis,all_sponsors,actions,versions`,
    );
    expect(container.querySelector('h1')?.textContent).toBe(
      'New Council and Fund to Modernize Human Services IT',
    );
    expect(text()).not.toContain(STATUTORY);
    expect(text()).toContain('Back to Legislation');
    expect(text()).toContain('2025–26 session · Senate');
    expect(text()).toContain('Signed into Law · May 17, 2026');
    // The shared cleaner drops the bill-number lead.
    expect(text()).toContain('Establishes an advisory council of state, county, and Tribal');
    expect(text()).not.toContain('The bill SF 334');
    expect(text()).toContain('Minnesota Legislature · revisor.mn.gov · Updated Oct 26, 2026');
    expect(text()).toContain('Sec. 2 · Human services systems modernization advisory council');
    expect(text()).toContain('3rd engrossment version');
    const tabs = [...container.querySelectorAll('[role="tab"]')].map((tab) => tab.textContent);
    expect(tabs).toEqual(['Summary', 'Actions3', 'Votes1', 'Bill Text', 'Versions3']);
    // Side column: this bill's own authors, its companion and the official page.
    expect(text()).toContain('Melissa H. Wiklund · Senate District 51');
    expect(text()).toContain('Julia E. Coleman');
    expect(container.querySelector('.bl-facts')?.textContent).not.toContain('Kari Rehrauer');
    expect(container.querySelector('.bl-companion')?.getAttribute('href')).toBe(
      '/bills/94-2025-HF744?from=%2Fbills%2F94-2025-SF334%3Ffrom%3D%252Fbills',
    );
    const committee = container.querySelector<HTMLAnchorElement>('.bl-facts a[aria-label]');
    expect(committee?.textContent).toBe('State and Local Government');
    expect(committee?.getAttribute('aria-label')).toBe(
      'Members’ campaign accounts, State and Local Government',
    );
    expect(committee?.getAttribute('href')).toBe(
      '/legislature/committees/c0a8e1d2-1111-4222-8333-444455556666/members?from=%2Fbills%2F94-2025-SF334%3Ffrom%3D%252Fbills',
    );
    const official = container.querySelector<HTMLAnchorElement>('.bl-official');
    expect(official?.getAttribute('href')).toBe(
      'https://www.revisor.mn.gov/bills/94/2025/0/SF/334/',
    );
  });

  it('returns to Legislation when the address names no earlier page', async () => {
    await renderBill('/bills/94-2025-SF334', billAnswer());
    const back = container.querySelector<HTMLAnchorElement>('.f-back');
    expect(back?.textContent).toBe('Back to Legislation');
    expect(back?.getAttribute('href')).toBe('/bills');
  });

  it('lists each author’s confirmed account, or says none is confirmed', async () => {
    await renderBill('/bills/94-2025-SF334', billAnswer());
    const card = container.querySelector('.bl-accounts')!;
    expect(card.textContent).toContain('Authors’ campaign accounts');
    const account = card.querySelector<HTMLAnchorElement>('.bl-account-link');
    expect(account?.textContent?.replace(/\u00a0/g, ' ')).toBe(
      'Wiklund, Melissa Halvorson Senate Committee',
    );
    expect(account?.getAttribute('href')).toBe(
      '/money/committees/17393?from=%2Fbills%2F94-2025-SF334',
    );
    expect(card.textContent).toContain('Chief author');
    expect(card.textContent).toContain('Co-author');
    expect(card.textContent).toContain('Each author’s own confirmed account');
    expect(card.textContent).toContain('No confirmed campaign account');
    expect(card.textContent).not.toContain('Kari Rehrauer');
    // The records-only note closes the section, under the list (Round 34).
    const note = card.querySelector('.bl-accounts-note');
    expect(note?.textContent).toBe(
      'These are records only; they say nothing about why anyone authored this bill',
    );
    expect(note?.previousElementSibling?.classList.contains('bl-accounts-list')).toBe(true);
    const name = card.querySelector<HTMLAnchorElement>('.bl-name-link');
    expect(name?.getAttribute('href')).toBe(
      '/legislators/leg-melissa?from=%2Fbills%2F94-2025-SF334',
    );
  });

  it('says no authors are held, with no records-only note', async () => {
    await renderBill('/bills/94-2025-SF334', billAnswer({ authors: () => json({ authors: [] }) }));
    const card = container.querySelector('.bl-accounts')!;
    expect(card.textContent).toContain('No authors held');
    expect(card.querySelector('.bl-accounts-note')).toBeNull();
  });

  it('keeps the bill when the authors’ accounts fail, with Try again', async () => {
    await renderBill('/bills/94-2025-SF334', billAnswer({ authors: broken }));
    expect(container.querySelector('.bl-accounts [role="alert"]')?.textContent).toContain(
      'Couldn’t load the authors’ campaign accounts. This is a problem on our side.',
    );
    expect(container.querySelector('h1')?.textContent).toContain('New Council');
  });

  const readCitation = async () => {
    const read = container.querySelector<HTMLButtonElement>('.bl-citation .bl-text-button');
    await act(async () => read!.click());
    await settle();
  };

  it('names the version the summary was written from and opens its quoted section', async () => {
    const detail = {
      ...DETAIL,
      summary_source_version: {
        version_code: '0',
        version_name: '2025.0-SF0334-0',
        document_date: '2025-01-16T14:02:47Z',
      },
    };
    await renderBill('/bills/94-2025-SF334', billAnswer({ detail: () => json(detail) }));
    // A newer current version exists (3rd engrossment); the summary still names its own.
    expect(text()).toContain('Alethical summary of the introduced version');
    expect(container.querySelector('.bl-citation-version')?.textContent).toBe('Introduced version');
    expect(text()).not.toContain('3rd engrossment version');
    await readCitation();
    expect(new URLSearchParams(window.location.search).get('version')).toBe('0');
    expect(requests).toContain(`${API}/api/v1/bills/94-2025-SF334/versions/0/text`);
    expect(requests).not.toContain(`${API}/api/v1/bills/94-2025-SF334/versions/3/text`);
    expect(document.activeElement?.id).toBe('ft-laws.0.2.0-2');
  });

  it('opens the current version’s quoted section when the summary was written from it', async () => {
    await renderBill('/bills/94-2025-SF334', billAnswer());
    expect(text()).toContain('Alethical summary of the 3rd engrossment version');
    await readCitation();
    expect(requests).toContain(`${API}/api/v1/bills/94-2025-SF334/versions/3/text`);
    expect(document.activeElement?.id).toBe('ft-laws.0.2.0-2');
  });

  it('opens the very conference report the summary quotes when 2 share a name', async () => {
    const report = (code: string, date: string, current: boolean) => ({
      version_code: code,
      version_name: `2026.0-CCRSF0334${code === 'ccr-1' ? 'A' : ''}`,
      document_date: date,
      html_url: `https://www.revisor.mn.gov/bills/94/2025/0/SF/334/versions/${code}/`,
      is_current: current,
    });
    const detail = {
      ...DETAIL,
      versions: [
        DETAIL.versions![0],
        report('ccr-0', '2026-05-10T00:00:00Z', false),
        report('ccr-1', '2026-05-15T00:00:00Z', true),
      ],
      summary_source_version: {
        version_code: 'ccr-0',
        version_name: '2026.0-CCRSF0334',
      },
    };
    await renderBill('/bills/94-2025-SF334', billAnswer({ detail: () => json(detail) }));
    expect(text()).toContain('Alethical summary of the conference committee report version');
    await readCitation();
    // The list keeps the current report under that name; the earlier one the summary
    // quotes is still opened by its own code.
    expect(new URLSearchParams(window.location.search).get('version')).toBe('ccr-0');
    expect(requests).toContain(`${API}/api/v1/bills/94-2025-SF334/versions/ccr-0/text`);
    expect(requests).not.toContain(`${API}/api/v1/bills/94-2025-SF334/versions/ccr-1/text`);
  });

  it.each([
    ['no linked version', null],
    ['a version the record no longer lists', { version_code: '7', version_name: 'gone' }],
    ['the moving current pointer', { version_code: 'current', version_name: 'Current' }],
    ['the session law', { version_code: 'session-law', version_name: 'Session Law' }],
  ])('never names the current version when the summary has %s', async (_, source) => {
    const detail = { ...DETAIL, summary_source_version: source };
    await renderBill('/bills/94-2025-SF334', billAnswer({ detail: () => json(detail) }));
    const meta = [...container.querySelectorAll('.bl-summary .bl-meta')].map((p) => p.textContent);
    expect(meta).toContain('Alethical summary');
    expect(text()).not.toContain('Alethical summary of the');
    expect(container.querySelector('.bl-citation-version')).toBeNull();
    // The text opens at the top: a quoted section is never looked up in another version.
    await readCitation();
    expect(requests).toContain(`${API}/api/v1/bills/94-2025-SF334/versions/3/text`);
    expect(document.activeElement?.id).not.toBe('ft-laws.0.2.0-2');
  });

  it('shows the official description when no Alethical summary exists', async () => {
    const detail = { ...DETAIL, ai_analysis: null };
    await renderBill('/bills/94-2025-SF334', billAnswer({ detail: () => json(detail) }));
    expect(container.querySelector('h1')?.textContent).toBe('SF 334');
    expect(text()).not.toContain(STATUTORY);
    expect(text()).toContain('Official description');
    expect(text()).toContain('Human Services Systems Modernization Advisory Council; creation');
    expect(text()).toContain(
      'No Alethical summary yet. The official description and full text are available.',
    );
  });

  it('opens the bill text with its changes marked', async () => {
    await renderBill('/bills/94-2025-SF334?tab=text', billAnswer());
    expect(requests).toContain(`${API}/api/v1/bills/94-2025-SF334/versions/3/text`);
    expect(text()).toContain('Bill text · 3rd engrossment version');
    expect(text()).toContain('Posted May 19, 2026');
    expect(container.querySelector('#ft-laws\\.0\\.2\\.0-2')?.textContent).toContain(
      'SEC. 2 · COUNCIL',
    );
    expect(container.querySelector('.bl-section del')?.textContent).toBe('may');
    expect(container.querySelector('.bl-section ins')?.textContent).toContain(
      'The fund is created.',
    );
  });

  it('says plainly when the votes or the full text fail, with Try again', async () => {
    await renderBill('/bills/94-2025-SF334?tab=votes', billAnswer({ votes: broken }));
    expect(container.querySelector('[role="alert"]')?.textContent).toBe(
      'Couldn’t load bill’s votesTry again',
    );
    act(() => root.unmount());
    root = createRoot(container);
    await renderBill('/bills/94-2025-SF334?tab=text', billAnswer({ text: broken }));
    expect(container.querySelector('[role="alert"]')?.textContent).toBe(
      'Couldn’t load the full textTry again',
    );
  });

  it('opens the current conference report by its exact code when 2 share a name', async () => {
    const report = (code: string, date: string, current: boolean) => ({
      version_code: code,
      version_name: `2026.0-CCRSF0334${code === 'ccr-1' ? 'A' : ''}`,
      document_date: date,
      html_url: `https://www.revisor.mn.gov/bills/94/2025/0/SF/334/versions/${code}/`,
      is_current: current,
    });
    const detail = {
      ...DETAIL,
      versions: [
        DETAIL.versions![0],
        report('ccr-0', '2026-05-10T00:00:00Z', false),
        report('ccr-1', '2026-05-15T00:00:00Z', true),
      ],
      summary_source_version: null,
    };
    await renderBill('/bills/94-2025-SF334?tab=text', billAnswer({ detail: () => json(detail) }));
    expect(requests).toContain(`${API}/api/v1/bills/94-2025-SF334/versions/ccr-1/text`);
    expect(requests).not.toContain(`${API}/api/v1/bills/94-2025-SF334/versions/ccr-0/text`);
    expect(text()).toContain('Bill text · conference committee report version');
  });

  it('lists the current conference report and opens it from Versions and the summary', async () => {
    const report = (code: string, date: string, current: boolean) => ({
      version_code: code,
      version_name: `2026.0-CCRSF0334${code === 'ccr-1' ? 'A' : ''}`,
      document_date: date,
      html_url: `https://www.revisor.mn.gov/bills/94/2025/0/SF/334/versions/${code}/`,
      is_current: current,
    });
    const versions = [
      DETAIL.versions![0],
      report('ccr-0', '2026-05-10T00:00:00Z', false),
      report('ccr-1', '2026-05-15T00:00:00Z', true),
    ];
    const rows = orderVersions(versions, DETAIL.actions!);
    expect(rows.map((row) => row.code)).toEqual(['ccr-1', '0']);
    const detail = { ...DETAIL, versions, summary_source_version: null };
    await renderBill('/bills/94-2025-SF334', billAnswer({ detail: () => json(detail) }));
    await readCitation();
    expect(new URLSearchParams(window.location.search).get('version')).toBeNull();
    expect(requests).toContain(`${API}/api/v1/bills/94-2025-SF334/versions/ccr-1/text`);
    expect(requests).not.toContain(`${API}/api/v1/bills/94-2025-SF334/versions/ccr-0/text`);
  });

  it('never prints "version" twice for a version named only by the current pointer', async () => {
    const detail = {
      ...DETAIL,
      versions: [{ version_code: 'current', version_name: null, is_current: true }],
      summary_source_version: null,
    };
    await renderBill(
      '/bills/94-2025-SF334?tab=text',
      billAnswer({ detail: () => json(detail), text: missing }),
    );
    expect(text()).toContain('Text of the current version not held');
    expect(text()).not.toContain('version version');
  });

  it('says when a version’s text is not held', async () => {
    await renderBill('/bills/94-2025-SF334?tab=text&version=0', billAnswer({ text: missing }));
    expect(requests).toContain(`${API}/api/v1/bills/94-2025-SF334/versions/0/text`);
    expect(text()).toContain('Text of the introduced version not held');
  });

  it('lists roll calls linking to their own pages', async () => {
    await renderBill('/bills/94-2025-SF334?tab=votes', billAnswer());
    const card = container.querySelector<HTMLAnchorElement>('a.bl-vote');
    expect(card?.textContent).toContain('S.F. No. 334 was read the third time');
    expect(card?.textContent).toContain('Senate · Feb 10, 2025');
    expect(card?.getAttribute('href')).toBe(
      `/votes/${VOTE_ID}?from=%2Fbills%2F94-2025-SF334%3Ftab%3Dvotes`,
    );
  });

  it('says no roll call is recorded when the record holds none', async () => {
    const detail = {
      ...DETAIL,
      actions: DETAIL.actions!.map((action) => ({
        ...action,
        roll_call_text: null,
      })),
    };
    await renderBill(
      '/bills/94-2025-SF334?tab=votes',
      billAnswer({ detail: () => json(detail), votes: () => json([]) }),
    );
    expect(text()).toContain('No roll call is recorded for this bill');
  });

  it('says roll calls are not held when an action records a tally we lack', async () => {
    await renderBill('/bills/94-2025-SF334?tab=votes', billAnswer({ votes: () => json([]) }));
    expect(text()).toContain('No roll calls held');
  });

  it('links an action to its roll call and shows each action’s chamber', async () => {
    await renderBill('/bills/94-2025-SF334?tab=actions', billAnswer());
    const link = [...container.querySelectorAll<HTMLAnchorElement>('.bl-inline-link')].find(
      (item) => item.textContent === 'Roll call',
    );
    expect(link?.getAttribute('href')).toBe(
      `/votes/${VOTE_ID}?from=%2Fbills%2F94-2025-SF334%3Ftab%3Dactions`,
    );
    const chambers = [...container.querySelectorAll('.bl-action-chamber')].map(
      (cell) => cell.textContent,
    );
    // Newest first; only the referral carries a chamber in this copy.
    expect(chambers).toEqual(['', '', 'Senate']);
    expect(container.querySelector('.bl-panel .lg-note')?.textContent).toBe(
      'Actions are recorded events from the Legislature’s journal. The latest action is the bill’s recorded status.',
    );
  });

  it('links each action’s printed committee to its own held id and preserves the Actions return', async () => {
    const firstId = 'c0a8e1d2-1111-4222-8333-444455556666';
    const secondId = 'd0a8e1d2-1111-4222-8333-444455556666';
    const detail = {
      ...DETAIL,
      actions: [
        {
          action_number: 1,
          action_text: 'Referred to',
          committee_name: 'State and Local Government',
          committee_id: firstId,
          action_at: '2025-01-21T00:00:00Z',
        },
        {
          action_number: 2,
          action_text: 'Re-referred to State and Local Government',
          committee_name: 'State and Local Government',
          committee_id: secondId,
          action_description: 'As amended',
          roll_call_text: '12-0',
          action_at: '2025-01-22T00:00:00Z',
        },
      ],
    };
    const here = '/bills/94-2025-SF334?from=%2Fbills%3Fq%3DSF334&tab=actions';
    await renderBill(here, billAnswer({ detail: () => json(detail) }));
    const rows = [...container.querySelectorAll('.bl-action-text')];
    expect(rows.map((row) => row.textContent)).toEqual([
      'Re-referred to State and Local Government · As amended · 12-0',
      'Referred to State and Local Government',
    ]);
    const links = rows.map((row) => row.querySelector<HTMLAnchorElement>('a'));
    expect(links.map((link) => link?.textContent)).toEqual([
      'State and Local Government',
      'State and Local Government',
    ]);
    expect(links.map((link) => link?.getAttribute('href'))).toEqual(
      [secondId, firstId].map(
        (id) => `/legislature/committees/${id}/members?from=${encodeURIComponent(here)}`,
      ),
    );
    expect(links[0]?.getAttribute('aria-label')).toBe(
      'Members’ campaign accounts, State and Local Government',
    );
  });

  it('does not turn a committee name or an unnamed id into an action destination', async () => {
    const detail = {
      ...DETAIL,
      actions: [
        {
          action_number: 1,
          action_text: 'Referred to',
          committee_name: 'Education',
          committee_id: null,
        },
        {
          action_number: 2,
          action_text: 'Referred to',
          committee_name: '  ',
          committee_id: 'c0a8e1d2-1111-4222-8333-444455556666',
        },
        {
          action_number: 3,
          action_text: 'Referred to',
          committee_name: 'Education',
          committee_id: ' ',
        },
        {
          action_number: 4,
          action_text: 'First reading',
          committee_name: 'Education',
          committee_id: 'c0a8e1d2-1111-4222-8333-444455556666',
        },
      ],
    };
    await renderBill(
      '/bills/94-2025-SF334?tab=actions',
      billAnswer({ detail: () => json(detail) }),
    );
    expect(container.querySelectorAll('.bl-actions a')).toHaveLength(0);
    expect(container.querySelector('.bl-actions')?.textContent).toContain('Referred to Education');
    expect(container.querySelector('.bl-actions')?.textContent).toContain('First reading');
  });

  it('prints the committee as text when the record carries no committee id', async () => {
    const detail = {
      ...DETAIL,
      actions: DETAIL.actions!.map((action) => ({
        ...action,
        committee_id: null,
      })),
    };
    await renderBill('/bills/94-2025-SF334', billAnswer({ detail: () => json(detail) }));
    expect(container.querySelector('.bl-facts a[aria-label]')).toBeNull();
    expect(container.querySelector('.bl-facts')?.textContent).toContain(
      'State and Local Government',
    );
  });

  it('shows the unavailable state for a bill the server does not hold', async () => {
    await renderBill('/bills/94-2025-HF99999', missing);
    expect(container.querySelector('h1')?.textContent).toBe('This record is no longer available');
    expect(text()).toContain(
      'No bill with this number is in the current copy of the 2025–26 session. Check the bill number, or search the session.',
    );
  });

  it('offers Try again when the bill fails to load', async () => {
    await renderBill('/bills/94-2025-SF334', broken);
    expect(container.querySelector('[role="alert"]')?.textContent).toContain('Couldn’t load bill');
  });
});

const renderVote = (path: string, answer: Answer) =>
  render(path, () => <RollCall match={matchRoute(path.split('?')[0])!} />, answer);

describe('Roll call', () => {
  it('finds likely member spellings within the held recorded filter, with direct names first', () => {
    const records = [
      {
        legislator_id: 'typo',
        legislator_name: 'Harper Example',
        vote_value: 'yes',
        district: '97A',
      },
      {
        legislator_id: 'direct',
        legislator_name: 'Harpr Exampel',
        vote_value: 'yes',
        district: '97B',
      },
      {
        legislator_id: 'absent',
        legislator_name: 'Dana Example',
        vote_value: 'absent',
        district: '96',
      },
      {
        legislator_id: 'no',
        legislator_name: 'Morgan Example',
        vote_value: 'no',
        district: '95',
      },
    ];
    expect(matchingMembers(records, 'all', 'Exampel Harpr')).toEqual([records[1], records[0]]);
    expect(matchingMembers(records, 'absent', 'Exampel Dana')).toEqual([records[2]]);
    expect(matchingMembers(records, 'absent', 'Exampel Morgan')).toEqual([]);
    expect(matchingMembers(records, 'all', 'District 96')).toEqual([records[2]]);
    expect(matchingMembers(records, 'all', '97C')).toEqual([]);
    expect(matchingMembers(records, 'all', 'Dnaa')).toEqual([]);
    expect(matchingMembers(records, 'all', 'Exampel Harper')).toEqual([records[0], records[1]]);
  });

  it('shows held vote choices only, in their defined order', () => {
    const records = ['abstain', 'yes', 'present', 'no', 'yes', 'excused', 'absent'].map(
      (vote_value, index) => ({
        legislator_id: String(index),
        vote_value,
      }),
    );
    expect(recordedFilters(records).map((item) => item.label)).toEqual([
      'All',
      'Yes',
      'No',
      'Absent',
      'Excused',
      'Present',
      'Abstain',
    ]);
    expect(recordedFilters([]).map((item) => item.label)).toEqual(['All']);
  });

  it('renders likely name matches only from the selected recorded value', async () => {
    await renderVote(
      `/votes/${VOTE_ID}?q=Exampel%20Dana&recorded=absent`,
      billAnswer({
        vote: () =>
          json({
            ...VOTE,
            bill_id: DETAIL.id,
            records: [
              {
                legislator_id: 'dana',
                legislator_name: 'Dana Example',
                vote_value: 'absent',
                district: '96',
                party: 'DFL',
              },
              {
                legislator_id: 'other',
                legislator_name: 'Dana Exampel',
                vote_value: 'yes',
                district: '97A',
                party: 'R',
              },
            ],
          }),
      }),
    );
    const rows = [...container.querySelectorAll('.rc-row:not(.rc-row-head)')];
    expect(rows).toHaveLength(1);
    expect(rows[0].textContent).toBe('Dana ExampleDistrict 96DFLAbsent');
    expect(rows[0].querySelector('a')?.getAttribute('href')).toContain('/legislators/dana?');
    expect(container.querySelector<HTMLSelectElement>('.rf-fields select')?.value).toBe('absent');
    const parties = container.querySelectorAll<HTMLSelectElement>('.rf-fields select')[1];
    expect([...parties.options].map((o) => o.value)).toEqual(['', 'DFL', 'R']);
    await act(async () => {
      parties.value = 'R';
      parties.dispatchEvent(new Event('change', { bubbles: true }));
    });
    expect(container.querySelectorAll('.rc-row:not(.rc-row-head)')).toHaveLength(0);
    expect(new URLSearchParams(window.location.search).get('party')).toBe('R');
  });

  it('keeps missing record values explicit and a known unlinked name plain', async () => {
    await renderVote(
      `/votes/${VOTE_ID}`,
      billAnswer({
        vote: () =>
          json({
            ...VOTE,
            bill_id: DETAIL.id,
            result_text: null,
            records: [
              {
                legislator_id: 'missing',
                legislator_name: null,
                vote_value: 'yes',
                district: null,
                party: null,
              },
              {
                legislator_id: '',
                legislator_name: 'Known Member',
                vote_value: 'no',
                district: '97A',
                party: 'R',
              },
            ],
          }),
      }),
    );
    const rows = [...container.querySelectorAll('.rc-row:not(.rc-row-head)')];
    expect(text()).toContain('Recorded result · Not held in this copy');
    expect(rows[0].textContent).toBe(
      'Not held in this copyDistrict not recordedParty not recordedYes',
    );
    expect(rows[0].querySelector('a')).toBeNull();
    expect(rows[1].textContent).toContain('Known Member');
    expect(rows[1].querySelector('a')).toBeNull();
  });

  it('shows the held district in its own column and leaves missing district explicit', async () => {
    await renderVote(
      `/votes/${VOTE_ID}`,
      billAnswer({
        vote: () =>
          json({
            ...VOTE,
            bill_id: DETAIL.id,
            records: VOTE.records!.map((record, index) => ({
              ...record,
              district: index === 0 ? '35' : null,
            })),
          }),
      }),
    );
    expect(
      [...container.querySelectorAll('.rc-row-head [role="columnheader"]')].map(
        (cell) => cell.textContent,
      ),
    ).toEqual(['MEMBER', 'DISTRICT', 'PARTY', 'RECORDED']);
    expect([...container.querySelectorAll('.rc-district')].map((cell) => cell.textContent)).toEqual(
      ['District 35', 'District not recorded'],
    );
  });

  it('finds a member by the held district and keeps the recorded filter', async () => {
    const records = VOTE.records!.map((record, index) => ({
      ...record,
      district: index === 0 ? '35A' : null,
    }));
    await renderVote(
      `/votes/${VOTE_ID}?q=35a&recorded=yes`,
      billAnswer({
        vote: () => json({ ...VOTE, bill_id: DETAIL.id, records }),
      }),
    );
    const rows = [...container.querySelectorAll('.rc-row:not(.rc-row-head)')];
    expect(rows).toHaveLength(1);
    expect(rows[0].textContent).toContain('Jim AbelerDistrict 35A');
    expect(matchingMembers(records, 'no', '35a')).toEqual([]);
    expect(matchingMembers(records, 'all', 'not recorded')).toEqual([]);
    expect(matchingMembers(records, 'all', 'WIKLUND')).toEqual([records[1]]);
  });

  it('reads the roll call by its own id and shows the motion, date, result and members', async () => {
    await renderVote(`/votes/${VOTE_ID}`, billAnswer());
    expect(requests).toContain(`${API}/api/v1/votes/${VOTE_ID}`);
    expect(requests).toContain(
      `${API}/api/v1/bills/94-2025-SF334?include=ai_analysis,all_sponsors,actions,versions`,
    );
    expect(requests.some((url) => url.endsWith('/votes'))).toBe(false);
    expect(container.querySelector('h1')?.textContent).toBe(VOTE.motion_text);
    expect(text()).toContain('Senate · Feb 10, 2025');
    expect(text()).toContain('Recorded result · Third reading Passed as amended');
    expect(text()).toContain('2 members recorded');
    expect([...container.querySelectorAll('.rc-tally dt')].map((item) => item.textContent)).toEqual(
      ['Yes', 'No', 'Absent', 'Excused'],
    );
    expect([...container.querySelectorAll('.rc-tally dd')].map((item) => item.textContent)).toEqual(
      ['62', '0', 'Not recorded', 'Not recorded'],
    );
    expect(text()).toContain('New Council and Fund to Modernize Human Services IT');
    const rows = [...container.querySelectorAll('.rc-row:not(.rc-row-head)')];
    expect(rows[0].textContent).toBe('Jim AbelerDistrict 35RYes');
    expect(rows[1].textContent).toContain('Party not recorded');
    expect(rows[0].querySelector('a')?.getAttribute('href')).toBe(
      `/legislators/leg-jim?from=%2Fvotes%2F${VOTE_ID}`,
    );
    expect(container.querySelector<HTMLAnchorElement>('.bl-companion')?.getAttribute('href')).toBe(
      `/bills/94-2025-SF334?from=%2Fvotes%2F${VOTE_ID}`,
    );
    expect(container.querySelector('.lg-note')?.textContent).toBe(
      'District and party come from held service records for the vote date. A member’s record here is a vote on one motion, never a position or an opinion. Names link only where a legislator record is confirmed.',
    );
    expect(
      container.querySelector<HTMLAnchorElement>('.f-sources-link')?.getAttribute('href'),
    ).toBe(VOTE.official_url);
    expect(text()).toContain('www.senate.mn');
    expect(text()).toContain('· Updated Oct 26, 2026. Journal of the Senate, Feb 10, 2025');
  });

  it('returns to the bill’s Votes tab when the address names no earlier page', async () => {
    await renderVote(`/votes/${VOTE_ID}`, billAnswer());
    const back = container.querySelector<HTMLAnchorElement>('.f-back');
    expect(back?.textContent).toBe('Back to Bill votes');
    expect(back?.getAttribute('href')).toBe('/bills/94-2025-SF334?tab=votes');
  });

  it('returns to the earlier page the address names', async () => {
    await renderVote(
      `/votes/${VOTE_ID}?from=%2Fbills%2F94-2025-SF334%3Ftab%3Dactions`,
      billAnswer(),
    );
    const back = container.querySelector<HTMLAnchorElement>('.f-back');
    expect(back?.textContent).toBe('Back to Bill');
    expect(back?.getAttribute('href')).toBe('/bills/94-2025-SF334?tab=actions');
  });

  it('filters members by search', async () => {
    await renderVote(`/votes/${VOTE_ID}?q=zzz`, billAnswer());
    expect(text()).toContain('No recorded member matches that');
  });

  it('still opens an older link that names the bill, keeping its address', async () => {
    await renderVote(`/votes/${VOTE_ID}?bill=94-2025-SF334&recorded=yes`, billAnswer());
    expect(container.querySelector('h1')?.textContent).toBe(VOTE.motion_text);
    expect(requests.some((url) => url.endsWith('/votes'))).toBe(false);
    expect(window.location.search).toBe('?bill=94-2025-SF334&recorded=yes');
    expect(container.querySelector<HTMLSelectElement>('.rf-fields select')?.value).toBe('yes');
  });

  it('shows the unavailable state for a roll call the server does not hold', async () => {
    await renderVote(`/votes/${VOTE_ID}`, billAnswer({ vote: missing }));
    expect(container.querySelector('h1')?.textContent).toBe('This record is no longer available');
    expect(text()).toContain(
      'No roll call with this reference is in the current copy. Open the bill’s Votes tab for the recorded roll calls.',
    );
  });

  it('shows the unavailable state for a reference that is not a roll call id, without a read', async () => {
    await renderVote('/votes/nope?bill=94-2025-SF334', billAnswer());
    expect(requests).toEqual([]);
    expect(container.querySelector('h1')?.textContent).toBe('This record is no longer available');
  });

  it('offers Try again when the roll call fails to load, then shows it', async () => {
    let calls = 0;
    await renderVote(
      `/votes/${VOTE_ID}`,
      billAnswer({
        vote: () => {
          calls += 1;
          return calls === 1 ? broken() : json({ bill_id: DETAIL.id, ...VOTE });
        },
      }),
    );
    expect(container.querySelector('[role="alert"]')?.textContent).toContain(
      'Couldn’t load this roll call',
    );
    const retry = [...container.querySelectorAll('button')].find(
      (button) => button.textContent === 'Try again',
    )!;
    await act(async () => retry.click());
    await settle();
    await settle();
    expect(container.querySelector('h1')?.textContent).toBe(VOTE.motion_text);
  });
});
