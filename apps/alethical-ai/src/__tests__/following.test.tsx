import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { FollowControl, FollowListAccess } from '../following/FollowControl';
import { SectionFollowing } from '../following/SectionFollowing';
import { FollowingPage } from '../following/FollowingPage';
import { Dashboard } from '../pages/Dashboard';
import { clearReadCache } from '../api/read';
(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
const user = vi.hoisted(() => ({
  userId: 'id-a',
  accessToken: 'token-a',
  canUseWorkspace: true,
  status: 'granted',
  apiBaseUrl: 'https://api.example.test',
  retry: vi.fn(),
}));
vi.mock('../auth/session', () => ({ useResearchSession: () => user }));
let host: HTMLDivElement, root: Root;
const read = vi.fn();
const sample = {
  id: 'watch-a',
  role: 'vendor',
  subject_kind: 'spelling',
  subject_key: 'Same Name Inc',
  label: 'Same Name Inc',
  path: '/money/names/Same%20Name%20Inc?role=payee',
  mentions: false,
  paused: false,
  created_at: '2026-08-12',
  baseline_at: '2026-08-12',
};
const page = { total: 0, items: [], page: 1 };
const data = {
  watches: { total: 1, items: [sample] },
  counts: { all: 0, vendors: 0 },
  sources: { contributions: { checked_at: '2026-12-07T04:00:00Z' } },
  new: page,
  history: page,
};
const control = (
  <FollowControl
    role="vendor"
    subjectKind="spelling"
    subjectKey="Same Name Inc"
    label="Same Name Inc"
  />
);
const button = (name: string) =>
  Array.from(host.querySelectorAll('button')).find(
    (b) => b.textContent === name,
  ) as HTMLButtonElement;
const json = (data: unknown) => new Response(JSON.stringify({ data }), { status: 200 });
const settle = () =>
  act(async () => {
    await new Promise((done) => setTimeout(done, 8));
  });
const render = async (ui: React.ReactNode) => {
  await act(async () => root.render(ui));
  await settle();
};
beforeEach(() => {
  Object.assign(user, {
    userId: 'id-a',
    accessToken: 'token-a',
    canUseWorkspace: true,
    status: 'granted',
  });
  clearReadCache();
  host = document.createElement('div');
  document.body.appendChild(host);
  root = createRoot(host);
  read.mockReset();
  vi.stubGlobal('fetch', read);
});
afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  vi.unstubAllGlobals();
});
it.each([
  [390, 0],
  [768, 3],
  [1100, 18],
])(
  'keeps the Following navigation count at %ipx without loading its feed',
  async (width, count) => {
    vi.stubGlobal('matchMedia', (query: string) => ({
      matches: query.includes('max-width') ? width < 768 : width >= 1100,
      addEventListener: () => {},
      removeEventListener: () => {},
    }));
    read.mockImplementation(async () => json({ following_count: count }));
    await render(<Dashboard />);
    const nav = host.querySelector('nav[aria-label="Your workspace"]');
    expect(nav?.querySelector('a[href^="/following"]')?.textContent).toBe(
      count ? 'Following' + count : 'Following',
    );
    expect(host.querySelector('section[aria-label="Following"]')).toBeNull();
    expect(read.mock.calls.some(([url]) => String(url).includes('/tracking/feed'))).toBe(false);
  },
);
it('keeps all private content and requests behind the account boundary', async () => {
  Object.assign(user, { canUseWorkspace: false, status: 'signed-out' });
  await render(
    <>
      <FollowingPage />
      {control}
    </>,
  );
  expect(host.textContent).toContain('Sign in to see your follows');
  expect(host.textContent).toContain('Sign in to follow');
  expect(host.querySelector('a[href="/sign-in?next=%2Ffollowing"]')).toBeTruthy();
  Object.assign(user, { status: 'no-access' });
  await render(
    <>
      <FollowingPage />
      {control}
    </>,
  );
  expect(host.textContent).toContain('Following is private to your account');
  expect(host.textContent).not.toContain('Same Name');
  expect(host.querySelector('button')).toBeNull();
  expect(read).not.toHaveBeenCalled();
});
it('shows only the empty-state guidance when no one is followed', async () => {
  read.mockImplementation(async () =>
    json({
      ...data,
      watches: page,
      sources: {
        contributions: { checked_at: '2026-11-17T01:16:00Z', check_held: true },
      },
    }),
  );
  await render(<FollowingPage />);
  expect(host.querySelector('.fw-empty')?.textContent).toBe(
    'Follow a person, committee or vendor from its profile',
  );
  for (const copy of [
    'Private to you',
    'In-app alerts only',
    'next successful check',
    'DGA Victory Fund',
    'Four Lions Media',
    'Last successful check',
  ]) {
    expect(host.textContent).not.toContain(copy);
  }
  expect(host.textContent).toContain('Last checked Nov 16, 2026');
  expect(button('Follow')).toBeUndefined();
  expect(host.querySelector('.fw-page h3')).toBeNull();
  expect(button('Try again')).toBeUndefined();
});

it('dates each delayed file separately without offering a feed retry', async () => {
  read.mockImplementation(async () =>
    json({
      ...data,
      sources: {
        contributions: { checked_at: '2026-11-17T01:16:00Z', check_held: true },
        expenditures: { checked_at: '2026-12-08T08:00:00Z' },
      },
    }),
  );
  await render(<FollowingPage />);
  expect(host.textContent).toContain('Contributions update delayed');
  expect(host.textContent).toContain('Last available copy Nov 16, 2026');
  expect(button('Try again')).toBeUndefined();
  expect(host.textContent).toContain('Same Name Inc');
});

it('retains exact scope, announces mutations and restores keyboard focus', async () => {
  let watch: typeof sample | null = null;
  let fail = true;
  read.mockImplementation(async (url: string, opts: RequestInit) => {
    if (String(url).includes('tracking/subject')) return json({ watch });
    if (opts.method === 'POST') {
      expect(JSON.parse(String(opts.body))).toEqual({
        role: 'vendor',
        subject_kind: 'spelling',
        subject_key: 'Same Name Inc',
      });
      if (fail) {
        fail = false;
        return new Response(null, { status: 503 });
      }
      watch = { ...sample };
      return json(watch);
    }
    if (opts.method === 'PATCH') {
      watch = { ...sample, ...watch, ...JSON.parse(String(opts.body)) };
      return json(watch);
    }
    if (opts.method === 'DELETE') {
      watch = null;
      return new Response(null, { status: 204 });
    }
    throw Error('Unexpected request ' + url);
  });
  await render(control);
  expect(host.querySelector('input')?.disabled).toBe(true);
  await act(async () => button('Follow').click());
  await settle();
  expect(host.querySelector('[role="alert"]')?.textContent).toContain('Nothing changed');
  await act(async () => button('Try again').click());
  await settle();
  expect(button('Unfollow')).toBe(document.activeElement);
  expect(button('Pause')).toBeUndefined();
  const following = host.querySelector<HTMLAnchorElement>('a.fw-state')!;
  expect(following.textContent).toBe('Following');
  expect(new URL(following.href).pathname).toBe('/following');
  expect(following.querySelector('svg[aria-hidden="true"]')).toBeTruthy();
  await act(async () => host.querySelector('input')!.click());
  await settle();
  expect(host.querySelector('input')?.checked).toBe(true);
  await act(async () => button('Unfollow').click());
  await settle();
  expect(button('Follow')).toBe(document.activeElement);
});
it.each([
  [{ role: 'committee', subjectKind: 'registration' }, 'Follow new filings'],
  [{ role: 'donor', subjectKind: 'identity' }, 'Follow new filings that name this person'],
  [{ role: 'treasurer', subjectKind: 'officer' }, 'Follow new filings that name this person'],
  [
    { role: 'donor', subjectKind: 'identity', organization: true },
    'Follow new filings that name this organization',
  ],
  [
    { role: 'committee', subjectKind: 'registration', registrationSubject: 'committee' },
    'Follow new filings for this committee',
  ],
  [
    { role: 'committee', subjectKind: 'registration', registrationSubject: 'party unit' },
    'Follow new filings for this party unit',
  ],
  [
    { role: 'committee', subjectKind: 'registration', registrationSubject: 'fund' },
    'Follow new filings for this fund',
  ],
] as const)('describes the subject before and after following it', async (target, copy) => {
  let watched = false;
  read.mockImplementation(async (url: string, opts: RequestInit) => {
    if (opts.method === 'POST') {
      watched = true;
      return json(sample);
    }
    return json({ watch: watched ? sample : null });
  });
  await render(<FollowControl {...target} subjectKey="example" label="Example" />);
  expect(host.querySelector('p')?.textContent).toBe(copy);
  await act(async () => button('Follow').click());
  await settle();
  expect(host.querySelector('p')?.textContent).toBe(copy);
  expect(host.querySelector('a.fw-state')?.textContent).toBe('Following');
});

it('reads full private activity and discards prior account data', async () => {
  read.mockImplementation(async (url: string) =>
    String(url).includes('tracking/subject') ? json({ watch: null }) : json(data),
  );
  await render(<FollowingPage />);
  expect(host.textContent).toContain('Your follows · 1');
  expect(host.textContent).toContain('Tracking this exact name');
  expect(host.querySelector('[aria-label="Show activity for"]')).toBeTruthy();
  expect(read.mock.calls.some(([url]) => String(url).includes('summary=false'))).toBe(true);
  Object.assign(user, { userId: 'id-b', accessToken: 'token-b' });
  read.mockImplementation(() => new Promise(() => {}));
  await render(<FollowingPage />);
  expect(host.textContent).not.toContain('Same Name Inc');
});
it('moves focus to the next name or empty list heading after unfollowing', async () => {
  let watches = [sample, { ...sample, id: 'watch-b', label: 'Next vendor' }];
  read.mockImplementation(async (url: string, opts: RequestInit) => {
    if (opts.method === 'DELETE') {
      watches = watches.filter((w) => !url.endsWith('/' + w.id));
      return new Response(null, { status: 204 });
    }
    return json({
      ...data,
      watches: { total: watches.length, items: watches },
    });
  });
  await render(<FollowingPage />);
  expect(host.querySelector('.fw-watches a.fw-state')).toBeNull();
  await act(async () => button('Unfollow').click());
  await settle();
  expect(document.activeElement?.textContent).toBe('Next vendor');
  await act(async () => button('Unfollow').click());
  await settle();
  expect(document.activeElement).toBe(host.querySelector('.fw-page h3'));
});

it('opens the allowed original page and retains a filing withdrawal notice for approved spending', async () => {
  const record = {
    id: 'new',
    kind: 'no_longer_reported',
    dataset: 'party_approved_spending',
    amount: '12.50',
    payer: 'The party',
    payee: 'The vendor',
    transaction_date: '2026-08-10',
    first_seen: null,
    source_url: 'https://cfb.mn.gov/',
    reasons: [
      {
        role: 'vendor',
        match: 'vendor',
        path: sample.path,
        label: sample.label,
        subject_kind: 'spelling',
      },
    ],
  };
  read.mockImplementation(async (url: string) =>
    url.endsWith('/summary')
      ? json({ following_count: 1, saved_search_count: 0, report_count: 0 })
      : json({
          ...data,
          new: {
            total: 2,
            items: [
              {
                ...record,
                original: {
                  document_id: 'board-test',
                  pdf_page: 42,
                  source_version: 'hash',
                  source_url: '/api/v1/finance/investigations/documents/board-test',
                },
              },
              {
                ...record,
                id: 'other',
                original: {
                  source_url: 'https://cfb.mn.gov/reports-and-data/',
                  link_purpose: 'View source directory',
                },
              },
            ],
          },
        }),
  );
  await render(<FollowingPage />);
  const anchors = Array.from(host.querySelectorAll('a'));
  expect(anchors.find((a) => a.textContent === 'Original filing')?.getAttribute('href')).toBe(
    '/research/documents/board-test?page=42&version=hash',
  );
  expect(anchors.find((a) => a.textContent === 'View source directory')?.getAttribute('href')).toBe(
    'https://cfb.mn.gov/reports-and-data/',
  );
  expect(host.querySelectorAll('.fw-tag')[0].textContent).toBe('No longer reported');
});

it('describes a list’s private account state once without reading individual watches', async () => {
  Object.assign(user, { canUseWorkspace: false, status: 'signed-out' });
  const list = (
    <>
      <FollowListAccess />
      {['A', 'B'].map((key) => (
        <FollowControl
          key={key}
          compact
          role="donor"
          subjectKind="spelling"
          subjectKey={key}
          label={key}
        />
      ))}
    </>
  );
  await render(list);
  expect(Array.from(host.querySelectorAll('a')).map((a) => a.textContent)).toEqual([
    'Sign in to follow',
  ]);
  Object.assign(user, { status: 'no-access' });
  await render(<section>{list}</section>);
  expect(host.textContent).toBe('Following is private to your account');
  expect(read).not.toHaveBeenCalled();
});

it.each([503, 404])(
  'retries a failed Following feed (%i) without asking the source to update',
  async (status) => {
    let loads = 0;
    read.mockImplementation(async (url: string) => {
      if (!url.includes('tracking/feed')) return json({});
      if (++loads === 1) return new Response(null, { status });
      return json({
        ...data,
        sources: {
          contributions: {
            checked_at: '2026-11-17T01:16:00Z',
            check_held: true,
          },
          expenditures: { checked_at: null, check_held: true },
          independent_expenditures: { checked_at: '2026-12-08T08:00:00Z', check_held: false },
        },
      });
    });
    await render(<FollowingPage />);
    const retry = button('Try again');
    expect(retry?.parentElement?.textContent).toBe('Following couldn’t be loaded Try again');
    await act(async () => retry.click());
    await settle();
    expect(loads).toBe(2);
    expect(Array.from(host.querySelectorAll('.fw-delay > div'), (el) => el.textContent)).toEqual([
      'Contributions update delayed · Last available copy Nov 16, 2026',
      'Expenditures update delayed',
    ]);
    expect(host.textContent).toContain(sample.label);
    expect(host.textContent).toContain('Last checked Dec 8, 2026');
    expect(button('Try again')).toBeUndefined();
  },
);

it.each([
  ['donor', 'donors', '2 donor names'],
  ['committee', 'accounts', '2 accounts'],
] as const)(
  'shows the %s research-area count and link without a privacy prefix',
  async (role, group, label) => {
    read.mockImplementation(async () => json({ total: 2, items: [] }));
    await render(<SectionFollowing role={role} />);
    expect(host.querySelector('.acct-following p')?.textContent).toBe(label);
    const link = host.querySelector<HTMLAnchorElement>('a')!;
    expect(link.textContent).toBe('Following');
    expect(new URL(link.href).searchParams.get('ff')).toBe(group);
  },
);
