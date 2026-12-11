// @vitest-environment jsdom
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { QueryClient, QueryClientProvider, useMutation } from '@tanstack/react-query';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { FindMyLegislatorScreen } from '../FindMyLegislatorScreen';
import { rememberFoundLookup } from '../../lib/findMyLegislator';
import type { Legislator, RepresentativeLookupResult } from '../../data/types';

// The page address never carries the street address a reader typed, the text in
// the box or a map point. It names the matched districts; the typed text and the
// result come back from the tab's own memory on reload, Back and Forward.
vi.hoisted(() => {
  (globalThis as { __DEV__?: boolean }).__DEV__ = false;
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
});
const lookupRequest = vi.hoisted(() => vi.fn());
const roster = vi.hoisted(() => ({
  data: undefined as Legislator[] | undefined,
  enabled: [] as boolean[],
}));
vi.mock('../../hooks/useAppQueries', () => ({
  useRepresentativeLookup: () => useMutation({ mutationFn: lookupRequest }),
  useLegislators: (
    _query?: string,
    _session?: string,
    _filters?: object,
    options: { enabled?: boolean } = {},
  ) => {
    roster.enabled.push(options.enabled ?? true);
    return { data: options.enabled === false ? undefined : roster.data, isPending: false };
  },
}));
const markReplace = vi.hoisted(() => vi.fn());
vi.mock('../../navigation/webHistory', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../navigation/webHistory')>()),
  markNextWebHistoryChangeAsReplace: markReplace,
}));
vi.mock('../../data/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../data/api')>()),
  suggestRepresentativeAddressesFromApi: vi.fn().mockResolvedValue([]),
  lookupRepresentativeFromApi: vi.fn().mockResolvedValue(null),
}));
vi.mock('../../hooks/useHistoryScrollRestoration', () => ({
  useHistoryScrollRestoration: () => ({}),
}));
vi.mock('../../components/MapPinPicker', () => ({
  MINNESOTA_MAP_VIEWPORT: {},
  MapPinPicker: ({
    onCoordinateChange,
  }: {
    onCoordinateChange(coordinate: { latitude: number; longitude: number }): void;
  }) => (
    <div data-test-map>
      <button
        type="button"
        onClick={() => onCoordinateChange({ latitude: 44.95, longitude: -93.1 })}
      >
        Move map pin
      </button>
    </div>
  ),
}));
vi.mock('../../components/find/RepresentativeCard', () => ({
  RepresentativeCard: ({ legislator }: { legislator: Legislator }) => (
    <p data-test-card>{legislator.name}</p>
  ),
  VacantSeatCard: () => null,
}));
vi.mock('../../theme/primitives', () => ({
  PageBackground: ({ children }: React.PropsWithChildren) => <div>{children}</div>,
  Container: ({ children }: React.PropsWithChildren) => <div>{children}</div>,
  TopNav: () => null,
  Footer: () => null,
}));
vi.mock('react-native-svg', () => ({
  default: ({ children }: React.PropsWithChildren) => <svg>{children}</svg>,
  Circle: () => <circle />,
  Path: () => <path />,
  Polygon: () => <polygon />,
}));

const typedAddress = '75 Rev Dr Martin Luther King Jr Blvd, St Paul 55155';
const officialAddress = '75 REV DR MARTIN LUTHER KING JR BLVD, SAINT PAUL, MN 55155';
const person = (name: string, chamber: 'House' | 'Senate', district: string) =>
  ({ id: name, name, shortName: name, chamber, district }) as Legislator;
const found = (address = officialAddress): RepresentativeLookupResult => ({
  status: 'found',
  address,
  districtSummary: 'Senate 64, House 64A',
  legislators: [],
  houseLegislator: person('Representative Lookup', 'House', '64A'),
  senateLegislator: person('Senator Lookup', 'Senate', '64'),
  houseDistrict: '64A',
  senateDistrict: '64',
  coordinate: { latitude: 44.955, longitude: -93.102 },
});

let host: HTMLDivElement;
let root: Root;
let client: QueryClient;
let navigation: { setParams: ReturnType<typeof vi.fn>; navigate: ReturnType<typeof vi.fn> };

function render(params: Record<string, unknown> = {}) {
  act(() =>
    root.render(
      <QueryClientProvider client={client}>
        <FindMyLegislatorScreen navigation={navigation as never} route={{ params } as never} />
      </QueryClientProvider>,
    ),
  );
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.clearAllMocks();
  window.sessionStorage.clear();
  lookupRequest.mockReset();
  roster.data = undefined;
  roster.enabled = [];
  navigation = { setParams: vi.fn(), navigate: vi.fn() };
  client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  client.clear();
  host.remove();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const field = () => host.querySelector('textarea')!;
function type(value: string) {
  act(() => {
    Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value')!.set!.call(
      field(),
      value,
    );
    field().dispatchEvent(new Event('input', { bubbles: true }));
  });
}
async function settle() {
  await act(async () => vi.advanceTimersByTimeAsync(5));
}
async function submit() {
  act(() => field().dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true })));
  await settle();
}
/** Everything the screen ever asked the page address to carry. */
function everyParam() {
  return navigation.setParams.mock.calls.map(([params]) => params as Record<string, unknown>);
}
function expectNoPrivateParams() {
  for (const params of everyParam()) {
    expect(params.address).toBeUndefined();
    expect(params.coordinate).toBeUndefined();
  }
}

it('names only the matched districts after a typed search, never the address', async () => {
  lookupRequest.mockResolvedValue(found());
  render();
  type(typedAddress);
  await submit();
  expect(lookupRequest).toHaveBeenCalledOnce();
  expect(lookupRequest.mock.calls[0][0]).toBe(typedAddress);
  expect(host.textContent).toContain(officialAddress);
  expect(navigation.setParams).toHaveBeenCalledWith(
    expect.objectContaining({ house: '64A', senate: '64' }),
  );
  expectNoPrivateParams();
  // A first result replaces the bare page entry rather than adding one.
  expect(markReplace).toHaveBeenCalled();
});

it('names only the matched districts after a map point or browser location', async () => {
  lookupRequest.mockResolvedValue(found('44.95500, -93.10200'));
  vi.stubGlobal('navigator', {
    userAgent: navigator.userAgent,
    geolocation: {
      getCurrentPosition: (success: PositionCallback) =>
        success({ coords: { latitude: 44.955, longitude: -93.102 } } as GeolocationPosition),
    },
  });
  render();
  act(() => host.querySelector<HTMLElement>('[aria-label="Use my location"]')!.click());
  await settle();
  expect(lookupRequest.mock.calls[0][0]).toEqual({ latitude: 44.955, longitude: -93.102 });
  expect(navigation.setParams).toHaveBeenCalledWith(
    expect.objectContaining({ house: '64A', senate: '64' }),
  );
  act(() =>
    [...host.querySelectorAll<HTMLButtonElement>('button')]
      .find((button) => button.textContent === 'Move map pin')!
      .click(),
  );
  await settle();
  expectNoPrivateParams();
});

it('restores the typed text and the result from tab memory without a new lookup', async () => {
  rememberFoundLookup({
    house: '64A',
    senate: '64',
    address: typedAddress,
    shownAddress: officialAddress,
    result: found(),
  });
  render({ house: '64A', senate: '64' });
  await settle();
  expect(field().value).toBe(typedAddress);
  expect(host.textContent).toContain(officialAddress);
  expect(host.textContent).toContain('Senator Lookup');
  expect(lookupRequest).not.toHaveBeenCalled();
  expect(roster.enabled.every((enabled) => !enabled)).toBe(true);
});

it('shows the district’s legislators on a shared link without claiming an address', async () => {
  roster.data = [
    person('Senator Roster', 'Senate', '64'),
    person('Representative Roster', 'House', '64A'),
    person('Someone Else', 'House', '64B'),
  ];
  render({ house: '64A', senate: '64' });
  await settle();
  expect(field().value).toBe('');
  expect(host.textContent).toContain('Senator Roster');
  expect(host.textContent).toContain('Representative Roster');
  expect(host.textContent).not.toContain('Someone Else');
  expect(host.textContent).toContain(
    'House District 64A is one of two House districts inside Senate District 64',
  );
  expect(host.textContent).not.toContain(officialAddress);
  expect(host.textContent).not.toMatch(/Congressional district/);
  expect(lookupRequest).not.toHaveBeenCalled();
});

it('runs an old ?address= link once and replaces its page address with the address-free form', async () => {
  lookupRequest.mockResolvedValue(found());
  render({ address: typedAddress });
  // Rewritten in place before the result arrives.
  expect(markReplace).toHaveBeenCalledOnce();
  expect(navigation.setParams).toHaveBeenCalledWith({ address: undefined });
  await settle();
  expect(lookupRequest).toHaveBeenCalledOnce();
  expect(lookupRequest.mock.calls[0][0]).toBe(typedAddress);
  expect(field().value).toBe(officialAddress);
  expect(host.textContent).toContain(officialAddress);
  expect(navigation.setParams).toHaveBeenLastCalledWith(
    expect.objectContaining({ house: '64A', senate: '64', address: undefined }),
  );
  expectNoPrivateParams();
});
