import type {
  Legislator,
  RepresentativeLookupInput,
  RepresentativeLookupResult,
} from '../data/types';
import {
  findMyLegislatorLinkDistricts,
  type FindMyLegislatorDistricts,
} from './findMyLegislatorDistricts';
import { formatLegislatureLabel, type SessionDisplaySource } from './sessionLabel';

export type FindLegislatorState =
  | 'empty'
  | 'looking'
  | 'found'
  | 'choice'
  | 'not-found'
  | 'ambiguous-location'
  | 'outside-minnesota'
  | 'location-error'
  | 'vacant'
  | 'rate-limited'
  | 'service-down';

export const FIND_MY_LEGISLATOR_INSTRUCTIONS =
  "Enter a full street address — a city or ZIP code alone can't identify your legislators";

export function prepareAddressLookup(rawAddress: string): {
  displayAddress: string;
  serviceAddress: string | undefined;
} {
  const serviceAddress = rawAddress.trim();
  return {
    displayAddress: rawAddress,
    serviceAddress: serviceAddress || undefined,
  };
}

const STREET_DIRECTIONS = new Set([
  'N',
  'S',
  'E',
  'W',
  'NE',
  'NW',
  'SE',
  'SW',
  'NORTH',
  'SOUTH',
  'EAST',
  'WEST',
  'NORTHEAST',
  'NORTHWEST',
  'SOUTHEAST',
  'SOUTHWEST',
]);

export function addressSuggestionInput(rawAddress: string): string | undefined {
  const address = rawAddress.trim();
  const streetLine = address.split(/[,;]/, 1)[0];
  const match = streetLine.match(/^\d+[A-Z]?\s+(.+)$/i);
  if (!match) return undefined;

  const streetTokens = match[1].match(/[A-Z0-9]+/gi) ?? [];
  while (streetTokens.length && STREET_DIRECTIONS.has((streetTokens[0] ?? '').toUpperCase())) {
    streetTokens.shift();
  }
  const streetPrefix = streetTokens.join('');
  return streetPrefix.length >= 2 || /^\d+$/.test(streetPrefix) ? address : undefined;
}

export function addressSuggestionResultsAreCurrent(
  currentInput: string,
  requestedInput: string,
): boolean {
  return Boolean(currentInput) && currentInput === requestedInput;
}

export function confirmedAddressForLookup(
  input: RepresentativeLookupInput | undefined,
  result: Pick<RepresentativeLookupResult, 'status' | 'address'> | null | undefined,
  currentAddress: string,
): string | undefined {
  if (typeof input !== 'string' || result?.status !== 'found') return undefined;
  if (
    prepareAddressLookup(input).serviceAddress !==
    prepareAddressLookup(currentAddress).serviceAddress
  ) {
    return undefined;
  }
  return prepareAddressLookup(result.address).serviceAddress;
}

export function viewStateForLookup(input: {
  pending?: boolean;
  found?: boolean;
  choices?: number;
  vacant?: boolean;
  error?:
    | 'not-found'
    | 'ambiguous-location'
    | 'outside-minnesota'
    | 'location'
    | 'rate-limited'
    | 'service-down';
}): FindLegislatorState {
  if (input.pending) return 'looking';
  if (input.choices) return 'choice';
  if (input.error === 'not-found') return 'not-found';
  if (input.error === 'ambiguous-location') return 'ambiguous-location';
  if (input.error === 'outside-minnesota') return 'outside-minnesota';
  if (input.error === 'location') return 'location-error';
  if (input.error === 'rate-limited') return 'rate-limited';
  if (input.error === 'service-down') return 'service-down';
  if (input.found && input.vacant) return 'vacant';
  if (input.found) return 'found';
  return 'empty';
}

export function retryWaitSeconds(retryAfterSeconds?: number | null): number {
  const seconds = Number.isFinite(retryAfterSeconds) ? Math.ceil(retryAfterSeconds!) : 60;
  return Math.min(60, Math.max(1, seconds));
}

export function addressChoiceKey(
  key: string,
  index: number,
  count: number,
): { index: number; action: 'move' | 'choose' | 'close' } | null {
  if (count < 1) return null;
  if (key === 'ArrowDown') return { index: (index + 1) % count, action: 'move' };
  if (key === 'ArrowUp') return { index: (index - 1 + count) % count, action: 'move' };
  if (key === 'Enter') return { index, action: 'choose' };
  if (key === 'Escape') return { index, action: 'close' };
  return null;
}

export { findMyLegislatorLinkDistricts, type FindMyLegislatorDistricts };

/** The districts a found result matched: never its address or its point. */
export function districtsOfResult(
  result:
    | Pick<RepresentativeLookupResult, 'status' | 'houseDistrict' | 'senateDistrict'>
    | null
    | undefined,
): FindMyLegislatorDistricts | undefined {
  if (result?.status !== 'found') return undefined;
  return findMyLegislatorLinkDistricts(result.houseDistrict, result.senateDistrict);
}

/** "02A" and "2A" name the same district. */
function sameDistrictCode(left: string | undefined, right: string | undefined) {
  const key = (code: string | undefined) => {
    const match = /^0*(\d+)([A-Z]?)$/.exec((code ?? '').trim().toUpperCase());
    return match ? `${match[1]}${match[2]}` : null;
  };
  const leftKey = key(left);
  return leftKey !== null && leftKey === key(right);
}

/**
 * What a district-only link shows: the current members the roster holds for
 * those 2 seats, and no address, map point or congressional district, because
 * a House district alone does not establish any of them. A roster holding
 * neither seat is a gap in our records, never 2 vacant seats.
 */
export function districtOnlyResult(
  districts: FindMyLegislatorDistricts,
  roster: Legislator[],
): RepresentativeLookupResult | undefined {
  const seat = (chamber: 'House' | 'Senate', code: string) =>
    roster.find(
      (legislator) => legislator.chamber === chamber && sameDistrictCode(legislator.district, code),
    );
  const houseLegislator = seat('House', districts.house);
  const senateLegislator = seat('Senate', districts.senate);
  if (!houseLegislator && !senateLegislator) return undefined;
  return {
    status: 'found',
    address: '',
    districtSummary: `Senate ${districts.senate}, House ${districts.house}`,
    legislators: [senateLegislator, houseLegislator].filter((item): item is Legislator =>
      Boolean(item),
    ),
    houseLegislator,
    senateLegislator,
    houseDistrict: districts.house,
    senateDistrict: districts.senate,
  };
}

/**
 * A found lookup kept in the tab's own memory (sessionStorage), so reload, Back
 * and Forward bring back what the reader typed and the result without the page
 * address carrying either. It leaves with the tab and is never sent anywhere.
 */
export type RememberedLookup = FindMyLegislatorDistricts & {
  address: string;
  shownAddress?: string;
  result: RepresentativeLookupResult;
};

type TabStorage = Pick<Storage, 'getItem' | 'setItem'>;

const TAB_MEMORY_KEY = 'alethical:find-my-legislator:found-lookups';
const TAB_MEMORY_LIMIT = 10;

function tabStorage(): TabStorage | null {
  try {
    return typeof window !== 'undefined' && window.sessionStorage ? window.sessionStorage : null;
  } catch {
    return null;
  }
}

function readRemembered(storage: TabStorage | null): RememberedLookup[] {
  if (!storage) return [];
  try {
    const parsed: unknown = JSON.parse(storage.getItem(TAB_MEMORY_KEY) ?? '[]');
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (entry): entry is RememberedLookup =>
        Boolean(entry) &&
        typeof entry === 'object' &&
        typeof entry.address === 'string' &&
        entry.result?.status === 'found' &&
        Boolean(findMyLegislatorLinkDistricts(entry.house, entry.senate)),
    );
  } catch {
    return [];
  }
}

export function rememberFoundLookup(
  entry: RememberedLookup,
  storage: TabStorage | null = tabStorage(),
): void {
  if (!storage) return;
  const others = readRemembered(storage).filter(
    (item) => item.house !== entry.house || item.senate !== entry.senate,
  );
  try {
    storage.setItem(TAB_MEMORY_KEY, JSON.stringify([entry, ...others].slice(0, TAB_MEMORY_LIMIT)));
  } catch {
    /* A full or blocked store only costs the restore. */
  }
}

export function recallFoundLookup(
  districts: FindMyLegislatorDistricts,
  storage: TabStorage | null = tabStorage(),
): RememberedLookup | undefined {
  return readRemembered(storage).find(
    (item) => item.house === districts.house && item.senate === districts.senate,
  );
}

export function legislatureLabel(session: string | SessionDisplaySource): string {
  return formatLegislatureLabel(session).toUpperCase();
}

export { contactEmail, senateProfileUrl } from './legislatorContact';
