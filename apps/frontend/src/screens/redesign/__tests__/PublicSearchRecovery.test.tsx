// @vitest-environment jsdom
import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { QueryClientProvider, onlineManager } from '@tanstack/react-query';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

vi.hoisted(() => {
  (globalThis as { __DEV__?: boolean }).__DEV__ = false;
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  process.env.EXPO_PUBLIC_API_URL = 'https://records.example.test';
});
const { route, replace } = vi.hoisted(() => ({
  route: { params: { q: 'housing' } as Record<string, string> },
  replace: vi.fn(),
}));
vi.mock('@react-navigation/native', () => ({
  useNavigation: () => ({ navigate: vi.fn(), setParams: vi.fn(), replace }),
  useRoute: () => route,
}));
vi.mock('../../../providers/AuthProvider', () => ({ useAuth: () => ({}) }));
vi.mock('react-native-svg', () => ({
  default: () => null,
  Circle: () => null,
  Line: () => null,
  Path: () => null,
  Polygon: () => null,
  Rect: () => null,
}));
vi.mock('../../../hooks/useBillTracking', () => ({
  useBillTracking: () => ({ isTracked: () => false, toggleTrack: vi.fn() }),
}));
vi.mock('../../../hooks/useReducedMotion', () => ({ useReducedMotion: () => false }));
vi.mock('../../../components/billDetail/TrackedListUnavailableNotice', () => ({
  TrackedListUnavailableNotice: () => null,
}));
vi.mock('../../../components/search/BillResultCard', () => ({
  BillResultCard: ({ bill, onPress }: { bill: { title: string }; onPress: () => void }) => (
    <article>
      <button onClick={onPress}>{bill.title}</button>
    </article>
  ),
}));
vi.mock('../../../components/search/searchPieces', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../../components/search/searchPieces')>()),
  SearchPageShell: ({ children }: React.PropsWithChildren) => <main>{children}</main>,
  SearchHero: () => null,
  ChamberSegmented: () => null,
  FilterDropdown: () => null,
  FilterChipRow: () => null,
  FilterEyebrow: () => null,
  FilterPill: () => null,
  MoreIssuesPill: () => null,
  OmnibusToggle: () => null,
  SearchHelperLine: () => null,
  Pagination: () => null,
  NoResults: () => <p>No matching bills</p>,
}));

import { initializeWebHistory, pushWebHistory } from '../../../navigation/webHistory';
import { createAppQueryClient } from '../../../lib/appQueryClient';
import { SearchBillsScreen } from '../SearchBillsScreen';
import { SearchLegislatorsScreen } from '../SearchLegislatorsScreen';

let client: ReturnType<typeof createAppQueryClient>;
let host: HTMLDivElement;
let root: ReturnType<typeof createRoot>;
let billsRead: ReturnType<typeof vi.fn<(url: URL, signal?: AbortSignal) => Promise<Response>>>;
let rosterRead: ReturnType<typeof vi.fn<() => Promise<Response>>>;

const json = (value: unknown) =>
  new Response(JSON.stringify(value), { headers: { 'Content-Type': 'application/json' } });
const billPage = (title: string, total = 1) =>
  json({
    data: [
      {
        id: '94-2025-HF719',
        file_type: 'HF',
        file_number: 719,
        title,
        description: title,
        actions: [],
        chief_sponsors: [],
      },
    ],
    page: { total, limit: 10, offset: 0 },
  });
const failedRead = () => new Response(null, { status: 503, headers: { 'Retry-After': '5' } });
const render = (Screen = SearchBillsScreen) =>
  act(async () =>
    root.render(
      <QueryClientProvider client={client}>
        <Screen />
      </QueryClientProvider>,
    ),
  );
const pending = () => {
  let finish!: (response: Response) => void;
  const response = new Promise<Response>((resolve) => {
    finish = resolve;
  });
  return { response, finish };
};
const retry = () =>
  [...host.querySelectorAll<HTMLElement>('button,[role="button"]')].find(
    (control) => control.textContent === 'Try again',
  );
const see = async (text: string) => {
  for (let attempts = 0; attempts < 20 && !host.textContent?.includes(text); attempts += 1) {
    await act(async () => new Promise((resolve) => setTimeout(resolve, 10)));
  }
  expect(host.textContent).toContain(text);
};

beforeEach(() => {
  client = createAppQueryClient();
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
  route.params = { q: 'housing' };
  replace.mockClear();
  billsRead = vi.fn();
  rosterRead = vi.fn();
  vi.stubGlobal('fetch', (input: string, init?: RequestInit) => {
    const url = new URL(input);
    if (url.pathname.endsWith('/bills')) return billsRead(url, init?.signal ?? undefined);
    if (url.pathname.endsWith('/legislators')) return rosterRead();
    return Promise.resolve(json({ data: url.pathname.endsWith('/incoming') ? null : [] }));
  });
});

afterEach(() => {
  act(() => root.unmount());
  client.clear();
  host.remove();
  onlineManager.setOnline(true);
  vi.unstubAllGlobals();
});

it('offers retry for a failed read and keeps the current search', async () => {
  billsRead.mockResolvedValueOnce(failedRead()).mockResolvedValueOnce(billPage('Housing bill'));
  await render();
  await see('Couldn’t load bills');
  expect(retry()).toBeTruthy();
  await act(async () => retry()!.click());
  await see('Housing bill');
  expect(billsRead.mock.calls.map(([url]) => url.searchParams.get('q'))).toEqual([
    'housing',
    'housing',
  ]);
});

it('shows that a paused first read is offline, then loads bills on reconnect', async () => {
  onlineManager.setOnline(false);
  billsRead.mockResolvedValueOnce(billPage('Housing bill'));
  await render();
  expect(host.textContent).toContain('You’re offline');
  expect(host.textContent).not.toContain('No matching bills');
  expect(billsRead).not.toHaveBeenCalled();
  await act(async () => onlineManager.setOnline(true));
  await see('Housing bill');
});

it('keeps earlier bills identified as previous results during a failed replacement and retry', async () => {
  const replacement = pending();
  billsRead
    .mockResolvedValueOnce(billPage('Housing bill'))
    .mockReturnValueOnce(replacement.response)
    .mockResolvedValueOnce(billPage('Education bill'));
  await render();
  await see('Housing bill');
  expect(host.textContent).toContain('1bill');
  expect(host.textContent).toContain('Sorted by best match');
  route.params = { q: 'education' };
  await render();
  expect(host.textContent).toContain('Showing previous results for “housing”');
  expect(host.querySelector('article')?.textContent).toBe('Housing bill');
  await act(async () => replacement.finish(failedRead()));
  await see('Couldn’t update bills');
  expect(host.querySelector('article')?.textContent).toBe('Housing bill');
  expect(host.textContent).not.toContain('1bill');
  expect(host.textContent).not.toContain('Sorted by best match');
  expect(
    [...host.querySelectorAll('[role="button"]')].some((control) => control.textContent === 'Sort'),
  ).toBe(true);
  await act(async () => retry()!.click());
  await see('Education bill');
  expect(host.textContent).not.toContain('Housing bill');
  expect(host.textContent).not.toContain('Showing previous results');
  expect(host.textContent).toContain('1bill');
  expect(host.textContent).toContain('Sorted by best match');
});

it.each([
  ['exists', 100],
  ['is missing', 1],
])('waits to check if a directory page %s after a filtered search', async (_, total) => {
  const directory = pending();
  billsRead.mockResolvedValueOnce(billPage('Housing bill')).mockReturnValueOnce(directory.response);
  await render();
  await see('Housing bill');
  route.params = { page: '2' };
  await render();
  expect(replace).not.toHaveBeenCalled();
  const exists = total > 10;
  await act(async () =>
    directory.finish(
      exists ? billPage('Directory bill', total) : json({ data: [], page: { total } }),
    ),
  );
  await see(exists ? 'Directory bill' : 'No matching bills');
  if (exists) expect(replace).not.toHaveBeenCalled();
  else expect(replace).toHaveBeenCalledWith('NotFound', { path: '/bills?page=2' });
});

it('cancels an obsolete bill search when the reader changes the term', async () => {
  const first = pending();
  billsRead.mockReturnValueOnce(first.response).mockResolvedValueOnce(billPage('Education bill'));
  await render();
  route.params = { q: 'education' };
  await render();
  const signal = billsRead.mock.calls[0][1];
  first.finish(billPage('Housing bill'));
  await see('Education bill');
  expect(signal?.aborted).toBe(true);
  expect(host.textContent).not.toContain('Housing bill');
});

it('keeps the loaded roster usable when an update fails', async () => {
  route.params = {};
  const member = {
    id: 'jim-abeler',
    slug: 'jim-abeler',
    full_name: 'Jim Abeler',
    current_service: {
      chamber: 'senate',
      party: 'R',
      district: { id: 'district-35', code: '35' },
    },
    committees: [],
    stats: { chief_bill_count: 0, total_bill_count: 0 },
  };
  rosterRead
    .mockResolvedValueOnce(json({ data: [member], page: { total: 1, has_more: false } }))
    .mockResolvedValueOnce(failedRead())
    .mockResolvedValueOnce(
      json({
        data: [{ ...member, id: 'pam-mykhra', slug: 'pam-mykhra', full_name: 'Pam Mykhra' }],
        page: { total: 1, has_more: false },
      }),
    );
  await render(SearchLegislatorsScreen);
  await see('Jim Abeler');
  await act(async () => {
    await client.invalidateQueries({ queryKey: ['legislators'] });
  });
  await see('Couldn’t update legislators');
  const current = host.querySelector('a[href="/legislators/jim-abeler"]');
  expect(current?.textContent).toContain('Jim Abeler');
  expect(current?.textContent).toContain('State Senator');
  expect(current?.textContent).toContain('0 bills authored');
  await act(async () => retry()!.click());
  await see('Pam Mykhra');
  expect(host.textContent).not.toContain('Couldn’t update legislators');
});

it('keeps the first roster retry focused and unavailable until it completes', async () => {
  route.params = {};
  const secondRead = pending();
  rosterRead.mockResolvedValueOnce(failedRead()).mockReturnValueOnce(secondRead.response);
  await render(SearchLegislatorsScreen);
  await see('Couldn’t load legislators');
  const button = retry()!;
  act(() => button.focus());
  await act(async () => button.click());
  await see('Updating legislators…');
  expect(retry()).toBe(button);
  expect(document.activeElement).toBe(button);
  expect(button.getAttribute('aria-disabled')).toBe('true');
  expect(button.getAttribute('aria-busy')).toBe('true');
  await act(async () => button.click());
  expect(rosterRead).toHaveBeenCalledTimes(2);
  await act(async () => secondRead.finish(failedRead()));
  await see('Couldn’t load legislators');
  expect(retry()).toBe(button);
  expect(document.activeElement).toBe(button);
  expect(button.getAttribute('aria-disabled')).toBeNull();
});

it('restores previous cards on Back only for the failed search that opened a bill', async () => {
  initializeWebHistory();
  billsRead
    .mockResolvedValueOnce(billPage('Housing bill'))
    .mockImplementation(async () => failedRead());
  await render();
  await see('Housing bill');
  route.params = { q: 'education' };
  pushWebHistory('/bills?q=education');
  await render();
  await see('Couldn’t update bills');
  await act(async () => host.querySelector<HTMLButtonElement>('article button')!.click());
  await act(async () => root.render(null));
  await render();
  await see('Showing previous results for “housing”');
  expect(host.querySelector('article')?.textContent).toBe('Housing bill');
  await act(async () => root.render(null));
  pushWebHistory('/bills?q=education');
  await render();
  await see('Couldn’t load bills');
  expect(host.querySelector('article')).toBeNull();
});

const portrait =
  'https://www.leg.mn.gov/archive/legdb/MemberPhotos/ls95/thumbnails/Member_Test.jpg';
const source = 'https://www.lrl.mn.gov/legdb/';
const record = source + 'fulldetail?id=12345';

it('shows incoming seat and portrait without claiming current service or inventing counts', async () => {
  route.params = { roster: 'incoming' };
  const incoming = {
    status: 'scheduled',
    term_start: '2027-01-04',
    checked_on: '2027-01-01',
    source_url: source,
    members: [
      {
        member_id: '12345',
        name: 'Test Member',
        party: 'DFL',
        chamber: 'house',
        district_code: '01A',
        record_url: record,
        photo_url: portrait,
        bill_count: null,
      },
      {
        member_id: '12346',
        name: 'Returning Member',
        chamber: 'senate',
        district_code: '02',
        record_url: source + 'fulldetail?id=12346',
        profile_slug: 'returning-member',
        bill_count: 116,
      },
    ],
  };
  vi.stubGlobal('fetch', (url: string) =>
    Promise.resolve(json({ data: url.endsWith('/incoming') ? incoming : [] })),
  );
  await render(SearchLegislatorsScreen);
  await see('Test Member');
  expect(host.querySelector('a[href="' + source + '"]')).toBeTruthy();
  const card = host.querySelector('a[href="' + record + '"]');
  expect(card?.textContent).toContain('House · District 1A');
  expect(card?.textContent).toContain('Incoming State Representative');
  expect(card?.textContent).toContain('Democratic-Farmer-Labor');
  // No profile is held, so the card says so instead of printing a zero.
  expect(card?.textContent).toContain('No bills in our records yet');
  const photo = card?.querySelector('img');
  expect(photo?.getAttribute('src')).toBe(portrait);
  expect(photo?.getAttribute('alt')).toBe('');
  act(() => {
    photo!.dispatchEvent(new Event('error'));
  });
  expect(card?.textContent).toContain('TM');
  expect(host.querySelector('a[href="/legislators/returning-member"]')?.textContent).toContain(
    'Senate · District 2Incoming State Senator116 bills authored or co-authored across available sessions',
  );
  expect(host.textContent).toContain('2legislators scheduled to take office January 4, 2027');
  route.params = { roster: 'incoming', chamber: 'Senate' };
  await render(SearchLegislatorsScreen);
  await see('1legislator scheduled');
  expect(host.textContent).not.toContain('Test Member');
  route.params = { roster: 'incoming', chamber: 'Senate', party: 'DFL' };
  await render(SearchLegislatorsScreen);
  await see('0legislators scheduled');
});

it('gives former members photo cards with the service end date and selected profile tab', async () => {
  route.params = { roster: 'past', tab: 'money' };
  const past = {
    version: 'bbbbbbbbbbbbbbbb',
    total: 1,
    members: [
      {
        id: 'former',
        slug: 'former-member',
        name: 'Former Member',
        chamber: 'senate',
        district: '06',
        end_date: '2025-07-21',
        photo_url: portrait,
        party: 'R',
      },
    ],
  };
  vi.stubGlobal('fetch', (url: string) =>
    Promise.resolve(
      json({ data: url.includes('/past?') ? past : url.endsWith('/incoming') ? null : [] }),
    ),
  );
  await render(SearchLegislatorsScreen);
  await see('Former Member');
  const card = host.querySelector('a[href="/legislators/former-member?tab=money"]');
  expect(card?.textContent).toContain('Senate · District 6');
  expect(card?.textContent).toContain('Republican');
  expect(card?.textContent).toContain('State Senator until July 21, 2025');
  // This reply has no count. Saying nothing is honest; a zero would not be.
  expect(card?.textContent).not.toMatch(/bills/);
  expect(host.textContent).toContain('This list doesn’t cover all of Minnesota history');
  expect(card?.querySelector('img')?.getAttribute('src')).toBe(portrait);
});
