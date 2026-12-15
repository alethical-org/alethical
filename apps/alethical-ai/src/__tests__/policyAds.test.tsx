import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { clearReadCache } from '../api/read';
import { PolicyAdForm } from '../pages/PolicyAdForm';
import { PolicyAdReviews } from '../pages/PolicyAdReviews';
import { PolicyAdRequest, PolicyAdStudio } from '../pages/PolicyAds';
import {
  byline,
  countText,
  historyRows,
  optionLabel,
  placementHref,
  positionWord,
  requestFormHref,
  showsResults,
  statusWord,
  subjectLines,
  type RequestDetail,
  type RequestSummary,
} from '../pages/policyAds/model';
import {
  centsFromField,
  dollarsField,
  moneyText,
  publicWording,
  reviewList,
  isVideoAd,
  type AdminView,
} from '../pages/policyAds/admin';
import { versionLine } from '../pages/policyAds/form';
import { isBuilt, matchRoute } from '../routes';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

vi.mock('../auth/session', () => ({
  useResearchSession: () => ({
    apiBaseUrl: 'https://api.example.test',
    accessToken: 'token',
    screens: true,
  }),
}));

const ID_LIVE = '11111111-1111-4111-8111-111111111111';
const ID_CHANGES = '22222222-2222-4222-8222-222222222222';
const ID_WRITTEN = '33333333-3333-4333-8333-333333333333';
const ID_DECLINED = '44444444-4444-4444-8444-444444444444';

const BILL = {
  jurisdiction: 'Minnesota',
  session: '2025-2026',
  bill_key: '94-2026-HF5162',
  version_code: '0',
  section: 'laws.0.1.0',
  source_url: 'https://www.revisor.mn.gov/bills/94/2026/0/HF/5162/versions/0/',
};

function summary(extra: Partial<RequestSummary>): RequestSummary {
  return {
    id: ID_LIVE,
    request_type: 'bill_video',
    status: 'approved',
    revision_number: 1,
    submitted_at: '2026-11-23T18:00:00Z',
    bill: BILL,
    position: 'support',
    profile: null,
    payer_name: 'Example Policy Group',
    placement: {
      placement_number: 1001,
      record_path: '/placements/1001',
      state: 'running',
    },
    author: null,
    ...extra,
  };
}

function detail(base: RequestSummary, extra: Partial<RequestDetail> = {}): RequestDetail {
  return {
    ...base,
    updated_at: base.submitted_at,
    current: {
      revision_number: 1,
      submitted_at: base.submitted_at,
      bill: base.bill,
      position: base.position,
      profile: base.profile,
      message: 'Section 1 caps credit card interest at ten percent a year.',
      payer_name: base.payer_name,
      sponsor_type: 'company',
      supporting_files: [],
      video_file: {
        id: 'f1',
        kind: 'video',
        filename: 'Nonprofit grants 30s.mp4',
        content_type: 'video/mp4',
        size_bytes: 10,
      },
      review_contact: {
        name: 'Sam',
        email: 'ads@example.org',
        phone: null,
        other: 'Text 555-0100',
      },
    },
    history: [
      {
        kind: 'submitted',
        revision_number: 1,
        at: base.submitted_at!,
        note: null,
      },
    ],
    placement: base.placement
      ? {
          ...base.placement,
          runs_from: '2026-11-26',
          runs_until: null,
          suspended_on: null,
        }
      : null,
    results: {
      times_shown: 1240,
      times_opened: null,
      counts_through: '2026-12-08',
    },
    ...extra,
  };
}

describe('Policy ad studio words', () => {
  it('maps every served status to the drawing’s word, reading Live and Ended from the placement', () => {
    expect(statusWord('in_review', null)).toBe('In review');
    expect(statusWord('changes_requested', null)).toBe('Changes requested');
    expect(statusWord('declined', null)).toBe('Declined');
    expect(statusWord('suspended', { state: 'suspended' })).toBe('Suspended');
    expect(statusWord('approved', { state: 'running' })).toBe('Live');
    expect(statusWord('approved', { state: 'ended' })).toBe('Ended');
    expect(statusWord('approved', { state: 'scheduled' })).toBe('Approved');
    expect(statusWord('approved', null)).toBe('Approved');
    // An older server sends no placement on the list: approved stays Approved.
    expect(statusWord('approved', undefined)).toBe('Approved');
    // A written position is free and public once approved: it reads Live.
    expect(statusWord('approved', { state: 'running' }, 'bill_written')).toBe('Live');
    expect(statusWord('approved', null, 'bill_written')).toBe('Live');
    expect(statusWord('suspended', { state: 'suspended' }, 'bill_written')).toBe('Suspended');
  });

  it('prints a missing count as Not counted yet and a counted zero as 0', () => {
    expect(countText(null)).toBe('Not counted yet');
    expect(countText(undefined)).toBe('Not counted yet');
    expect(countText(0)).toBe('0');
    expect(countText(3412)).toBe('3,412');
  });

  it('writes the byline with or without an organization', () => {
    expect(byline({ name: 'Sam Example', organization: 'Example Policy Group' })).toBe(
      'By Sam Example, Example Policy Group',
    );
    expect(byline({ name: 'Sam Example', organization: null })).toBe('By Sam Example');
    expect(byline({ name: 'Sam Example' })).toBe('By Sam Example');
    expect(byline(null)).toBe('');
    expect(byline({ name: '  ' })).toBe('');
  });

  it('names options and positions in the approved words', () => {
    expect(optionLabel('bill_video')).toBe('Video ad on a bill page');
    expect(optionLabel('profile_video')).toBe('Video ad on a candidate or legislator profile');
    expect(optionLabel('bill_written')).toBe('Written position on a bill (no video)');
    expect(optionLabel('print')).toBe('Print ad');
    expect(positionWord({ request_type: 'bill_video' }, 'support')).toBe('Supports this bill');
    expect(positionWord({ request_type: 'bill_video' }, 'oppose')).toBe('Opposes this bill');
    expect(positionWord({ request_type: 'bill_written' }, 'support')).toBe('Supports');
    expect(positionWord({ request_type: 'bill_written' }, 'oppose')).toBe('Opposes');
    expect(positionWord({ request_type: 'profile_video' }, null)).toBe('');
  });

  it('links a placement record only from the served record_path', () => {
    expect(placementHref({ record_path: '/placements/1001' })).toBe(
      'https://alethical.com/placements/1001',
    );
    // A written position, an ad that has not begun, or an older server: no link.
    expect(placementHref({ record_path: null })).toBeNull();
    expect(placementHref({})).toBeNull();
    expect(placementHref(null)).toBeNull();
    expect(placementHref({ record_path: 'https://example.com/x' })).toBeNull();
  });

  it('lists admin requests under Waiting for review, Approved or Live', () => {
    const at = (status: RequestSummary['status'], state: string | null, type = 'bill_video') =>
      reviewList({
        status,
        request_type: type as RequestSummary['request_type'],
        placement: state
          ? {
              placement_number: 1,
              state: state as 'running' | 'scheduled' | 'ended',
            }
          : null,
      });
    expect(at('in_review', null)).toBe('waiting');
    expect(at('approved', 'scheduled')).toBe('approved');
    expect(at('approved', null)).toBe('approved');
    expect(at('approved', 'running')).toBe('live');
    expect(at('approved', 'ended')).toBeNull();
    expect(at('suspended', 'suspended')).toBe('live');
    // A written position never waits for a schedule.
    expect(at('approved', 'running', 'bill_written')).toBe('live');
    expect(at('approved', null, 'bill_written')).toBe('live');
    expect(at('declined', null)).toBeNull();
  });

  it('names a cited version the way alethical.com does, never by its raw code', () => {
    const line = (version_code: string, version_name: string | null) =>
      versionLine({ version_code, version_name, document_date: '2026-05-17' });
    expect(line('0', '2026.0-HF5162-0')).toBe('As introduced · May 17, 2026');
    expect(line('1', '2026.0-UEH4138-1')).toBe('1st unofficial engrossment · May 17, 2026');
    expect(line('4', 'HF 1 4th Engrossment - 94th Legislature (2025 - 2026)')).toBe(
      '4th engrossment · May 17, 2026',
    );
    expect(line('0', 'HF 31 Introduction - 94th Legislature (2025 - 2026)')).toBe(
      'As introduced · May 17, 2026',
    );
  });

  it('starts a paid ad’s text empty, never as the buyer’s message', () => {
    const view = (prepared: { public_message: string } | null) =>
      ({
        request_type: 'bill_video',
        current: { message: 'Section 1 caps credit card interest.', prepared },
      }) as unknown as AdminView;
    expect(publicWording(view(null))).toBe('');
    expect(publicWording(view({ public_message: 'Ask about HF 5162.' }))).toBe(
      'Ask about HF 5162.',
    );
  });

  it('asks for the buyer’s email approval above Approve on every paid video ad, never on a written position', () => {
    // The line shows whatever the wording holds: empty, typed, or a saved video.
    expect(isVideoAd({ request_type: 'bill_video' })).toBe(true);
    expect(isVideoAd({ request_type: 'profile_video' })).toBe(true);
    expect(isVideoAd({ request_type: 'bill_written' })).toBe(false);
    expect(isVideoAd({ request_type: 'print' })).toBe(false);
  });

  it('reads the amount paid as whole dollars and sends cents', () => {
    expect(centsFromField('1,500')).toBe(150000);
    expect(centsFromField('')).toBeNull();
    expect(centsFromField('0')).toBe(0);
    expect(dollarsField(150000)).toBe('1,500');
    expect(dollarsField(null)).toBe('');
    expect(moneyText(150000)).toBe('$1,500');
  });

  it('shows results only for a Live or Ended ad, never for a written position', () => {
    expect(showsResults({ request_type: 'bill_video' }, 'Live')).toBe(true);
    expect(showsResults({ request_type: 'bill_video' }, 'Ended')).toBe(true);
    expect(showsResults({ request_type: 'bill_video' }, 'Approved')).toBe(false);
    expect(showsResults({ request_type: 'bill_written' }, 'Live')).toBe(false);
  });

  it('puts the bill under a profile and the byline under a written position', () => {
    const profile = summary({
      request_type: 'profile_video',
      profile: { kind: 'legislator', id: 'x', name: 'Example, Morgan' },
    });
    expect(subjectLines(profile, 'Ignored')).toEqual({
      subject: 'Example, Morgan',
      sub: 'HF 5162',
    });
    const written = summary({
      request_type: 'bill_written',
      author: { name: 'Sam Example', organization: 'Example Policy Group' },
    });
    expect(subjectLines(written, 'Credit card rates')).toEqual({
      subject: 'HF 5162 · Credit card rates',
      sub: 'By Sam Example, Example Policy Group',
    });
    expect(subjectLines(summary({}), null)).toEqual({
      subject: 'HF 5162',
      sub: '',
    });
  });

  it('adds the days an ad went live and ended to its review history', () => {
    const base = summary({
      placement: { placement_number: 1002, state: 'ended' },
    });
    const rows = historyRows(
      {
        status: 'approved',
        history: [
          {
            kind: 'submitted',
            revision_number: 1,
            at: '2026-11-03T15:00:00Z',
            note: null,
          },
          {
            kind: 'approved',
            revision_number: 1,
            at: '2026-11-05T15:00:00Z',
            note: null,
          },
        ],
        placement: {
          ...base.placement!,
          runs_from: '2026-11-06',
          runs_until: '2026-11-20',
          suspended_on: null,
        },
      },
      '2026-12-09',
    );
    expect(rows).toEqual([
      { what: 'Submitted', when: 'Nov 3, 2026' },
      { what: 'Approved', when: 'Nov 5, 2026' },
      { what: 'Live', when: 'Nov 6, 2026' },
      { what: 'Ended', when: 'Nov 20, 2026' },
    ]);
    // A placement that never started never reads Live.
    expect(
      historyRows(
        {
          status: 'approved',
          history: [],
          placement: {
            placement_number: 1003,
            state: 'scheduled',
            runs_from: '2026-12-20',
          },
        },
        '2026-12-09',
      ),
    ).toEqual([]);
  });
});

describe('Links to the request form', () => {
  it('links the built form, and stays unlinked if it were not built', () => {
    expect(isBuilt('policy-ad-new')).toBe(true);
    expect(requestFormHref('/policy-ads')).toBe('/policy-ads/new?from=%2Fpolicy-ads');
    expect(requestFormHref('/policy-ads', undefined, () => false)).toBeNull();
    expect(matchRoute('/policy-ads/new')?.route.name).toBe('policy-ad-new');
  });

  it('opens the form with its revise id once the form is built', () => {
    const built = () => true;
    expect(requestFormHref('/policy-ads', undefined, built)).toBe(
      '/policy-ads/new?from=%2Fpolicy-ads',
    );
    expect(requestFormHref('/policy-ads', ID_CHANGES, built)).toBe(
      `/policy-ads/new?revise=${ID_CHANGES}&from=%2Fpolicy-ads`,
    );
  });
});

let container: HTMLDivElement;
let root: Root;
let requests: string[];
const scrollIntoView = HTMLElement.prototype.scrollIntoView;

beforeEach(() => {
  clearReadCache();
  container = document.createElement('div');
  document.body.append(container);
  root = createRoot(container);
  requests = [];
  window.scrollTo = vi.fn() as unknown as typeof window.scrollTo;
  HTMLElement.prototype.scrollIntoView = vi.fn();
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  HTMLElement.prototype.scrollIntoView = scrollIntoView;
  vi.unstubAllGlobals();
});

async function settle() {
  for (let i = 0; i < 8; i += 1) {
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 0));
    });
  }
}

type Answer = (url: string, init?: RequestInit) => Response;
const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200 });

const LIST = [
  summary({}),
  summary({
    id: ID_CHANGES,
    status: 'changes_requested',
    placement: null,
    position: 'oppose',
  }),
  summary({
    id: ID_WRITTEN,
    request_type: 'bill_written',
    placement: { placement_number: 1004, record_path: null, state: 'running' },
    author: { name: 'Sam Example', organization: null },
  }),
  summary({ id: ID_DECLINED, status: 'declined', placement: null }),
];

const DETAILS: Record<string, RequestDetail> = {
  [ID_LIVE]: detail(LIST[0]),
  [ID_CHANGES]: detail(LIST[1], {
    history: [
      {
        kind: 'submitted',
        revision_number: 1,
        at: '2026-12-05T15:00:00Z',
        note: null,
      },
      {
        kind: 'changes_requested',
        revision_number: 1,
        at: '2026-12-07T15:00:00Z',
        note: 'Please match the cited dates.',
      },
    ],
  }),
  [ID_WRITTEN]: detail(LIST[2]),
  [ID_DECLINED]: detail(LIST[3], {
    history: [
      {
        kind: 'submitted',
        revision_number: 1,
        at: '2026-11-21T15:00:00Z',
        note: null,
      },
      {
        kind: 'declined',
        revision_number: 1,
        at: '2026-11-24T15:00:00Z',
        note: 'The message is about the bill’s chief author, not a provision of the bill.',
      },
    ],
  }),
};

function answering(list: unknown = LIST): Answer {
  return (url) => {
    const path = new URL(url).pathname;
    if (path === '/api/v1/finance/policy-ads/requests') return json({ data: list });
    const id = path.match(/requests\/([^/]+)$/)?.[1];
    if (id) return DETAILS[id] ? json({ data: DETAILS[id] }) : new Response(null, { status: 404 });
    if (path === '/api/v1/bills/94-2026-HF5162')
      return json({
        data: {
          id: BILL.bill_key,
          ai_analysis: { short_title: 'Credit card rates' },
        },
      });
    if (path === '/api/v1/finance/policy-ads/bills/94-2026-HF5162')
      return json({
        data: {
          bill_key: BILL.bill_key,
          versions: [
            {
              version_code: '0',
              version_name: 'Introduction',
              document_date: '2026-05-17',
              source_url: BILL.source_url,
              sections: [
                {
                  source_order: 1,
                  section: 'laws.0.1.0',
                  heading: 'Section 1. FINANCE CHARGE FOR LOANS.',
                },
              ],
            },
          ],
        },
      });
    return new Response(null, { status: 404 });
  };
}

async function render(path: string, answer: Answer) {
  window.history.replaceState(null, '', path);
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      requests.push(input);
      return answer(input, init);
    }),
  );
  const match = matchRoute(path.split('?')[0])!;
  const name = match.route.name;
  await act(async () => {
    root.render(
      name === 'policy-ad' ? (
        <PolicyAdRequest match={match} />
      ) : name === 'policy-ad-new' ? (
        <PolicyAdForm />
      ) : name === 'policy-ad-reviews' ? (
        <PolicyAdReviews />
      ) : (
        <PolicyAdStudio />
      ),
    );
  });
  await settle();
}

const text = () => container.textContent ?? '';
const links = () => [...container.querySelectorAll('a')].map((a) => a.getAttribute('href') ?? '');

describe('Policy ad studio list', () => {
  it('lists each request with its status, placement link, note and decline reason', async () => {
    await render('/policy-ads?from=%2Fhome', answering());
    expect(container.querySelector('h1')?.textContent).toBe('Policy ad studio');
    expect(text()).toContain('Back to Dashboard');
    const rows = [...container.querySelectorAll('li.pa-row')].map((li) => li.textContent);
    expect(rows[0]).toContain('HF 5162 · Credit card rates');
    expect(rows[0]).toContain('Supports this bill');
    expect(rows[0]).toContain('Live');
    expect(rows[0]).toContain('View on Alethical.com');
    expect(rows[1]).toContain('Changes requested');
    expect(rows[1]).toContain('Please match the cited dates.');
    expect(rows[2]).toContain('By Sam Example');
    expect(rows[2]).toContain('Supports');
    expect(rows[2]).not.toContain('Paid for by');
    // An approved written position reads Live and links its bill page, never a placement record.
    expect(rows[2]).toContain('Live');
    expect(rows[2]).not.toContain('Approved');
    const writtenLinks = [...container.querySelectorAll('li.pa-row')[2].querySelectorAll('a')].map(
      (a) => a.getAttribute('href') ?? '',
    );
    expect(writtenLinks).toContain('https://alethical.com/bills/94-2026-HF5162#written-positions');
    expect(writtenLinks.some((href) => href.includes('/placements/'))).toBe(false);
    expect(rows[3]).toContain('Declined Nov 24, 2026');
    expect(links()).toContain('https://alethical.com/placements/1001');
    // The request form opens new requests and revisions.
    expect(links()).toContain('/policy-ads/new?from=%2Fpolicy-ads%3Ffrom%3D%252Fhome');
    expect(links()).toContain(
      `/policy-ads/new?revise=${ID_CHANGES}&from=%2Fpolicy-ads%3Ffrom%3D%252Fhome`,
    );
    expect(text()).toContain('Revise and resubmit');
    expect(text()).toContain('Request an ad');
    expect(text()).not.toContain('Watch how ads work');
    expect(links()).toContain(`/policy-ads/${ID_LIVE}?from=%2Fpolicy-ads%3Ffrom%3D%252Fhome`);
  });

  it('shows the empty list with only Request your first ad', async () => {
    await render('/policy-ads', answering([]));
    expect(container.querySelector('h1')?.textContent).toBe('Policy ad studio');
    expect(container.querySelector('.pa-list')).toBeNull();
    expect(text()).toContain('Request your first ad');
    expect(links()).toEqual(['/home', '/policy-ads/new?from=%2Fpolicy-ads']);
  });

  it('offers Try again when the list cannot load, never an empty list', async () => {
    await render('/policy-ads', () => new Response(null, { status: 500 }));
    expect(text()).toContain('Couldn’t load your ad requests');
    expect(text()).toContain('Try again');
  });
});

describe('Request an ad', () => {
  it('starts with 4 unselected choices and requires a sponsor type for a print ad', async () => {
    await render('/policy-ads/new', answering());
    const choices = [...container.querySelectorAll<HTMLInputElement>('[name="ra-option"]')];
    expect(choices).toHaveLength(4);
    expect(choices.some((choice) => choice.checked)).toBe(false);
    expect(container.querySelector('form')).toBeNull();
    expect(text()).not.toContain('Submit request');

    await act(async () => choices[3].click());
    const sponsor = container.querySelector<HTMLSelectElement>('#ra-type')!;
    expect(sponsor.selectedOptions[0]?.textContent).toBe('Choose');
    expect(sponsor.checkValidity()).toBe(false);
    expect(text()).toContain('Ad requirements');
    expect(text()).not.toContain('Address a specific provision');
    expect(container.querySelector('#ra-bill')).toBeNull();

    await act(async () => choices[2].click());
    expect(container.querySelector('label[for="ra-bill"]')?.textContent).toBe(
      'Bill you support or oppose',
    );
    expect(container.querySelector('#ra-bill')?.getAttribute('placeholder')).toBe(
      'Search by bill number or title',
    );
    expect(container.querySelector('#ra-type')).toBeNull();
    expect(text()).toContain('Position requirements');
    expect(text()).not.toContain('Identify who pays for the ad');
  });

  it('focuses the real profile and bill selections so the next control is Clear', async () => {
    await render('/policy-ads/new', (url) => {
      const path = new URL(url).pathname;
      if (path === '/api/v1/finance/people')
        return json({ data: { rows: [{ kind: 'candidate', id: 'c1', name: 'Sam Example' }] } });
      if (path === '/api/v1/bills')
        return json({ data: [{ id: BILL.bill_key, file_type: 'hf', file_number: 5162 }] });
      return answering()(url);
    });
    const profileChoice = container.querySelectorAll<HTMLInputElement>('[name="ra-option"]')[1];
    await act(async () => profileChoice.click());

    async function choose(id: string, query: string, clearLabel: string) {
      const input = container.querySelector<HTMLInputElement>('#' + id)!;
      await act(async () => {
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(
          input,
          query,
        );
        input.dispatchEvent(new Event('input', { bubbles: true }));
      });
      await act(async () => new Promise((resolve) => setTimeout(resolve, 270)));
      await settle();
      const result = container.querySelector<HTMLButtonElement>('.ra-hits button')!;
      expect(result.textContent).toContain(query);
      // A keyboard button activation delivers the same click with detail 0.
      result.focus();
      await act(async () => result.click());
      await act(async () => new Promise(requestAnimationFrame));
      const locked = container.querySelector<HTMLInputElement>('#' + id)!;
      expect(document.activeElement).toBe(locked);
      expect(locked.readOnly).toBe(true);
      expect(locked.nextElementSibling?.getAttribute('aria-label')).toBe(clearLabel);
    }

    await choose('ra-prof', 'Sam Example', 'Clear profile');
    await choose('ra-bill', 'HF 5162', 'Clear bill');
  });

  it('keeps the optional bill and message visible when the bill has no section to cite', async () => {
    const revised = detail(
      summary({
        id: ID_CHANGES,
        status: 'changes_requested',
        request_type: 'profile_video',
        profile: { kind: 'candidate', id: 'c1', name: 'Sam Example' },
      }),
    );
    const writes: string[] = [];
    await render('/policy-ads/new?revise=' + ID_CHANGES, (url, init) => {
      if (init?.method === 'PUT') writes.push(url);
      const path = new URL(url).pathname;
      if (path.endsWith('/requests/' + ID_CHANGES)) return json({ data: revised });
      if (path.endsWith('/policy-ads/bills/' + BILL.bill_key))
        return json({
          data: { bill_key: BILL.bill_key, versions: [{ version_code: '0', sections: [] }] },
        });
      return answering()(url);
    });
    expect(text()).toContain('Clear the bill to continue or choose another.');
    const bill = container.querySelector<HTMLInputElement>('#ra-bill')!;
    expect(bill.value).toContain('HF 5162');
    const form = container.querySelector('form')!;
    await act(async () =>
      form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })),
    );
    expect(document.activeElement).toBe(bill);
    expect(writes).toHaveLength(0);
    expect(container.querySelector<HTMLTextAreaElement>('#ra-msg')?.value).toBe(
      revised.current.message,
    );
  });
});

describe('Where it will appear for profile ads', () => {
  it.each([
    {
      profile: { kind: 'candidate', id: 'candidate-1', name: 'Sam Example' },
      bill: null,
      path: 'candidates/candidate-1',
      placement: 'In Policy ads, above Request a paid ad',
    },
    {
      profile: {
        kind: 'legislator',
        id: '090e7ac7-4ea0-49cd-9a91-486a9cf13110',
        name: 'Jo Example',
      },
      bill: BILL,
      path: 'legislators/090e7ac7-4ea0-49cd-9a91-486a9cf13110',
      placement: 'In Policy ads, after Chief-Authored Bills',
    },
  ] as const)(
    'links a revised $profile.kind request to its profile',
    async ({ profile, bill, path, placement }) => {
      const revised = detail(
        summary({
          id: ID_CHANGES,
          status: 'changes_requested',
          request_type: 'profile_video',
          profile,
          bill,
        }),
      );
      await render(`/policy-ads/new?revise=${ID_CHANGES}`, (url) =>
        new URL(url).pathname.endsWith('/requests/' + ID_CHANGES)
          ? json({ data: revised })
          : answering()(url),
      );
      const where = container.querySelector('[aria-labelledby="ra-where-h"]');
      const link = where?.querySelector('a');
      expect(link?.querySelector('span')?.textContent).toBe(profile.name + ' profile');
      expect(link?.getAttribute('href')).toBe('https://alethical.com/' + path + '#policy-ads');
      expect(link?.getAttribute('target')).toBe('_blank');
      expect(where?.lastElementChild?.textContent).toBe(placement);
      const profileInput = container.querySelector<HTMLInputElement>('#ra-prof')!;
      const billInput = container.querySelector<HTMLInputElement>('#ra-bill')!;
      expect(profileInput.readOnly).toBe(true);
      expect(profileInput.value).toBe(profile.name);
      expect(text().includes('Address a specific provision of the selected bill')).toBe(!!bill);
      await act(async () =>
        container.querySelector<HTMLButtonElement>('[aria-label="Clear profile"]')!.click(),
      );
      await settle();
      const search = container.querySelector<HTMLInputElement>('#ra-prof')!;
      expect(search.readOnly).toBe(false);
      expect(search.value).toBe('');
      expect(search.placeholder).toBe('Search by name');
      expect(container.querySelector('[aria-labelledby="ra-where-h"]')).toBeNull();
      expect(billInput.readOnly).toBe(!!bill);
      expect(container.querySelector<HTMLTextAreaElement>('#ra-msg')?.value).toBe(
        revised.current.message,
      );
    },
  );
});

describe('Policy ad request page', () => {
  it('shows results, history, facts and How we reach you for a live ad', async () => {
    await render(`/policy-ads/${ID_LIVE}?from=%2Fpolicy-ads`, answering());
    expect(container.querySelector('h1')?.textContent).toBe('HF 5162 · Credit card rates');
    expect(text()).toContain('Back to Policy ad studio');
    expect(text()).toContain('Times shown1,240');
    expect(text()).toContain('Times openedNot counted yet');
    expect(text()).toContain('Counts through Dec 8, 2026');
    // Buyers upload nothing, so the request page lists no files.
    expect(text()).not.toContain('Nonprofit grants 30s.mp4');
    expect(text()).not.toContain('Attached files');
    expect(text()).toContain('Bill versionAs introduced · May 17, 2026');
    expect(text()).toContain('Cited sectionSEC. 1');
    expect(text()).toContain('Sponsor typeCompany');
    expect(text()).toContain('Paid for byExample Policy Group');
    const reach = container.querySelector('[role="group"][aria-labelledby="pa-reach-h"]');
    expect(reach?.textContent).toBe(
      'How we reach youOnly Alethical sees these' +
        'Emailads@example.org' +
        'Another way to reach you (optional)Text 555-0100',
    );
    expect(text()).not.toContain('Private review contact');
    expect(text()).toContain('LiveNov 26, 2026');
    expect(links()).toContain(BILL.source_url);
  });

  it('shows a single Not counted yet line before any count exists', async () => {
    DETAILS[ID_LIVE] = detail(LIST[0], {
      results: { times_shown: null, times_opened: null, counts_through: null },
    });
    await render(`/policy-ads/${ID_LIVE}`, answering());
    const results = container.querySelector('[aria-labelledby="pa-res-h"]');
    expect(results?.textContent).toBe('ResultsNot counted yet');
    DETAILS[ID_LIVE] = detail(LIST[0]);
  });

  it('gives a written position no results, Paid for by or sponsor type', async () => {
    await render(`/policy-ads/${ID_WRITTEN}`, answering());
    expect(text()).toContain('By Sam Example');
    expect(text()).not.toContain('Results');
    expect(text()).not.toContain('Paid for by');
    expect(text()).not.toContain('Sponsor type');
    expect(text()).toContain('PositionSupports');
    expect(container.querySelector('h1')?.parentElement?.textContent).toContain('Live');
    expect(links()).toContain('https://alethical.com/bills/94-2026-HF5162#written-positions');
    expect(links().some((href) => href.includes('/placements/'))).toBe(false);
  });

  it('leaves the optional way to reach you out when the buyer gave none', async () => {
    const base = DETAILS[ID_WRITTEN];
    DETAILS[ID_WRITTEN] = {
      ...base,
      current: {
        ...base.current,
        review_contact: { email: 'ads@example.org', other: null },
      },
    };
    await render(`/policy-ads/${ID_WRITTEN}`, answering());
    const reach = container.querySelector('[role="group"][aria-labelledby="pa-reach-h"]');
    expect(reach?.textContent).toBe(
      'How we reach youOnly Alethical sees theseEmailads@example.org',
    );
    DETAILS[ID_WRITTEN] = base;
  });

  it('answers not found for another account’s request or a bad address', async () => {
    await render('/policy-ads/55555555-5555-4555-8555-555555555555', answering());
    expect(text()).toContain('Couldn’t find that page');
    await render('/policy-ads/not-a-request', answering());
    expect(text()).toContain('Couldn’t find that page');
    expect(requests.some((url) => url.includes('not-a-request'))).toBe(false);
  });
});

describe('Policy ad load errors', () => {
  /** Answers with a server error the first time `failing` is read, then as usual. */
  function failingOnce(failing: (path: string, url: URL) => boolean, answer: Answer): Answer {
    let failed = false;
    return (url) => {
      const address = new URL(url);
      if (!failed && failing(address.pathname, address)) {
        failed = true;
        return new Response(null, { status: 500 });
      }
      return answer(url);
    };
  }

  const ADMIN_VIEW = {
    ...DETAILS[ID_CHANGES],
    status: 'in_review',
    bill_text: null,
    placements: [],
    current: {
      ...DETAILS[ID_CHANGES].current,
      prepared: null,
      video_file: null,
    },
  };
  const admin: Answer = (url) => {
    const address = new URL(url);
    const path = address.pathname;
    if (path === '/api/v1/admin/access') return json({ data: { is_admin: true } });
    if (path === '/api/v1/admin/policy-ads/requests') {
      const items = address.searchParams.get('status') === 'in_review' ? [ADMIN_VIEW] : [];
      return json({ data: items, total: items.length });
    }
    if (path === `/api/v1/admin/policy-ads/requests/${ID_CHANGES}`)
      return json({ data: ADMIN_VIEW });
    return answering()(url);
  };

  const cases: Array<[string, string, string, (path: string, url: URL) => boolean, Answer]> = [
    [
      'the studio list',
      '/policy-ads',
      'Couldn’t load your ad requests',
      (path) => path === '/api/v1/finance/policy-ads/requests',
      answering(),
    ],
    [
      'a request page',
      `/policy-ads/${ID_LIVE}`,
      'Couldn’t load this request',
      (path) => path === `/api/v1/finance/policy-ads/requests/${ID_LIVE}`,
      answering(),
    ],
    [
      'the form revising a request',
      `/policy-ads/new?revise=${ID_CHANGES}`,
      'Couldn’t load this request',
      (path) => path === `/api/v1/finance/policy-ads/requests/${ID_CHANGES}`,
      answering(),
    ],
    [
      'Policy ad reviews',
      '/admin/policy-ads',
      'Couldn’t load requests',
      (path, url) =>
        path === '/api/v1/admin/policy-ads/requests' &&
        url.searchParams.get('status') === 'in_review',
      admin,
    ],
    [
      'a request in Policy ad reviews',
      `/admin/policy-ads?request=${ID_CHANGES}`,
      'Couldn’t load this request',
      (path) => path === `/api/v1/admin/policy-ads/requests/${ID_CHANGES}`,
      admin,
    ],
  ];

  it.each(cases)(
    '%s offers Try again, which reads again',
    async (_, path, words, failing, answer) => {
      await render(path, failingOnce(failing, answer));
      expect(text()).toContain(words);
      const before = requests.filter((url) => failing(new URL(url).pathname, new URL(url))).length;
      const retry = [...container.querySelectorAll('button')].find(
        (button) => button.textContent?.trim() === 'Try again',
      );
      expect(retry).toBeTruthy();
      await act(async () => retry!.click());
      await settle();
      const after = requests.filter((url) => failing(new URL(url).pathname, new URL(url))).length;
      expect(after).toBeGreaterThan(before);
      expect(text()).not.toContain(words);
    },
  );
});

describe('Admin video review', () => {
  const video = DETAILS[ID_CHANGES].current.video_file!;
  const captions = {
    ...video,
    id: 'caption-1',
    kind: 'captions',
    filename: 'captions.vtt',
    content_type: 'text/vtt',
  };
  const words = 'The prepared ad';
  const view: AdminView = {
    ...DETAILS[ID_CHANGES],
    status: 'approved',
    bill_text: null,
    placements: [],
    current: {
      ...DETAILS[ID_CHANGES].current,
      prepared: {
        public_message: words,
        prepared_at: '2026-12-07',
        captions_file: captions,
      },
    },
  };
  const admin = '/api/v1/admin/policy-ads';
  const detailPath = admin + '/requests/' + ID_CHANGES;
  const pagePath = '/admin/policy-ads?request=' + ID_CHANGES;
  const savedAnswer = (url: string, shown: AdminView) => {
    const address = new URL(url);
    if (address.pathname === '/api/v1/admin/access') return json({ data: { is_admin: true } });
    if (address.pathname === admin + '/requests') {
      const data = address.searchParams.get('status') === shown.status ? [shown] : [];
      return json({ data, total: data.length });
    }
    if (address.pathname === detailPath) return json({ data: shown });
    return answering()(url);
  };
  function button(word: string) {
    const match = [...container.querySelectorAll('button')].find(
      (element) => element.textContent?.trim() === word,
    );
    expect(match).toBeDefined();
    return match!;
  }

  it('plays a saved attachment, refreshes a failed preview and clears video and captions for the next review', async () => {
    let reads = 0;
    const writes: unknown[] = [];
    const prepared = {
      ...view,
      status: 'in_review',
      revision_number: 2,
      current: {
        ...view.current,
        video_file: null,
        prepared: {
          public_message: words,
          prepared_at: '2026-12-08',
          captions_file: null,
        },
      },
    };
    await render(pagePath, (url, init) => {
      const path = new URL(url).pathname;
      if (path === admin + '/files/' + video.id) {
        expect(init?.headers).toEqual({ Authorization: 'Bearer token' });
        return json({
          data: { url: 'https://storage.example.test/video?read=' + ++reads },
        });
      }
      if (path === admin + '/files/' + captions.id)
        return json({ data: { url: 'https://storage.example.test/captions.vtt' } });
      if (path === detailPath + '/prepare' || path === detailPath + '/review') {
        writes.push(JSON.parse(init!.body as string));
        return json({ data: prepared });
      }
      return savedAnswer(url, view);
    });
    expect(text()).toContain('Ad text shown on Alethical.com');
    const player = container.querySelector('video')!;
    expect(player.controls).toBe(true);
    expect(player.autoplay).toBe(false);
    expect(player.querySelector('track')?.src).toBe('https://storage.example.test/captions.vtt');
    expect(player.src).toContain('read=1');
    act(() => player.dispatchEvent(new Event('error')));
    expect(text()).toContain('Couldn’t load the video preview');
    await act(async () => button('Try again').click());
    await settle();
    expect(container.querySelector('video')?.src).toContain('read=2');

    await act(async () => button('Remove video').click());
    expect(container.querySelector('video')).toBeNull();
    expect(text()).toContain('No video attached. This ad will appear as text only.');
    expect(text()).toContain('Changing approved ad text or video starts a new review');
    expect(text()).toContain(
      'Before approving, get the buyer’s approval by email for the exact ad text and video, if included',
    );
    expect(document.activeElement).toBe(button('Attach video'));
    await act(async () => button('Approve').click());
    await settle();
    expect(writes).toEqual([
      {
        expected_revision: 1,
        public_message: words,
        video_file_id: null,
        captions_file_id: null,
      },
      { expected_revision: 2, action: 'approve' },
    ]);
  });

  it('returns an approved ad to its list when staff leave an unsaved draft', async () => {
    const other = { ...view, id: ID_LIVE, payer_name: 'Another advertiser' };
    await render(pagePath, (url) => {
      const address = new URL(url);
      if (
        address.pathname === admin + '/requests' &&
        address.searchParams.get('status') === 'approved'
      )
        return json({ data: [view, other], total: 2 });
      if (address.pathname === admin + '/requests/' + other.id) return json({ data: other });
      if (address.pathname.startsWith(admin + '/files/'))
        return json({ data: { url: 'https://storage.example.test/file' } });
      return savedAnswer(url, view);
    });
    await act(async () => button('Remove video').click());
    expect(container.querySelector('#ad-wait-h')).not.toBeNull();
    expect(text()).toContain('1 pending');
    const otherRow = [...container.querySelectorAll<HTMLButtonElement>('.ar-item')].find((row) =>
      row.textContent?.includes(other.payer_name),
    );
    await act(async () => otherRow!.click());
    await settle();
    expect(container.querySelector('#ad-wait-h')).toBeNull();
    expect(text()).not.toContain('1 pending');
    expect(container.querySelectorAll('[aria-labelledby="ad-appr-h"] .ar-item')).toHaveLength(2);
  });

  it('asks for a fresh preview when the caption lookup or track fails', async () => {
    let captionReads = 0;
    await render(pagePath, (url) => {
      const path = new URL(url).pathname;
      if (path === admin + '/files/' + video.id) {
        return json({ data: { url: 'https://storage.example.test/video.mp4' } });
      }
      if (path === admin + '/files/' + captions.id) {
        if (++captionReads === 1) return new Response(null, { status: 500 });
        return json({
          data: { url: 'https://storage.example.test/captions.vtt?r=' + captionReads },
        });
      }
      return savedAnswer(url, view);
    });
    expect(text()).toContain('Couldn’t load the video preview');
    expect(container.querySelector('video')).toBeNull();
    await act(async () => button('Try again').click());
    await settle();
    const track = container.querySelector('track')!;
    expect(track.src).toContain('r=2');
    act(() => track.dispatchEvent(new Event('error')));
    expect(text()).toContain('Couldn’t load the video preview');
    expect(container.querySelector('video')).toBeNull();
    await act(async () => button('Try again').click());
    await settle();
    expect(container.querySelector('track')?.src).toContain('r=3');
  });

  it.each(['application/x-subrip', 'text/plain'])(
    'opens saved %s captions separately',
    async (type) => {
      const otherView = {
        ...view,
        current: {
          ...view.current,
          prepared: {
            ...view.current.prepared,
            captions_file: { ...captions, content_type: type },
          },
        },
      };
      await render(pagePath, (url) => {
        const path = new URL(url).pathname;
        if (path.startsWith(admin + '/files/'))
          return json({ data: { url: 'https://storage.example.test/' + path.split('/').pop() } });
        return savedAnswer(url, otherView);
      });
      expect(container.querySelector('video')).not.toBeNull();
      expect(container.querySelector('track')).toBeNull();
      const link = [...container.querySelectorAll('a')].find((a) =>
        a.textContent?.includes('Open captions'),
      );
      expect(link?.href).toBe('https://storage.example.test/' + captions.id);
      expect(link?.target).toBe('_blank');
      expect(link?.rel).toBe('noopener noreferrer');
    },
  );

  it('previews an uploaded replacement and removes it without restoring the previously saved video', async () => {
    const uploaded = { ...video, id: 'new-video', filename: 'New video.mp4' };
    await render(pagePath, (url, init) => {
      const path = new URL(url).pathname;
      if (path === detailPath + '/files' && init?.method === 'POST')
        return json({ data: uploaded });
      if (path.startsWith(admin + '/files/'))
        return json({
          data: {
            url: 'https://storage.example.test/' + path.split('/').pop(),
          },
        });
      return savedAnswer(url, view);
    });
    const field = container.querySelector<HTMLInputElement>('input[type="file"]')!;
    Object.defineProperty(field, 'files', {
      value: [new File(['video'], uploaded.filename, { type: 'video/mp4' })],
    });
    await act(async () => field.dispatchEvent(new Event('change', { bubbles: true })));
    await settle();
    expect(container.querySelector('video')?.src).toBe('https://storage.example.test/new-video');
    await act(async () => button('Remove video').click());
    expect(container.querySelector('video')).toBeNull();
    expect(text()).not.toContain(video.filename);
    expect(text()).not.toContain(uploaded.filename);
  });
});
