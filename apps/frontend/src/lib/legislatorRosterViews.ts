import { billAuthorshipLabel } from './legislatorSearch';
import { isISODate } from './shortPostCalculations';

export {
  filterLegislatorRoster as filterIncomingLegislators,
  LEGISLATOR_SEARCH_LABEL as INCOMING_LEGISLATOR_SEARCH_LABEL,
} from './legislatorSearch';

export const UNCONFIRMED_51A = 'House District 51A has no confirmed member on file';

export interface IncomingLegislator {
  member_id: string;
  chamber: 'house' | 'senate';
  district_code: string;
  name: string;
  last_name: string;
  party: string | null;
  record_url: string;
  photo_url?: string | null;
  profile_slug?: string | null;
  search_names?: string[];
  /** `null` when no profile is held, which is not a count of zero. */
  bill_count?: number | null;
}

export interface IncomingLegislatorRoster {
  session: string;
  term_start: string;
  status: 'scheduled' | 'pending';
  checked_on: string;
  source_url: string;
  members: IncomingLegislator[];
  departure?: Pick<IncomingLegislator, 'member_id' | 'name' | 'chamber' | 'district_code'> & {
    effective_on: string;
  };
}

/** A whole count, or none: older servers omit it, and no profile sends null. */
export function countOrAbsent(value: unknown) {
  return value == null || (Number.isSafeInteger(value) && (value as number) >= 0);
}

// Only an explicit null means the new roster has been promoted. Never
// interpret a broken preview as clearance to show the current roster.
export function readableIncomingRoster(roster: IncomingLegislatorRoster | null): boolean {
  if (roster === null) return true;
  if (
    !roster ||
    (roster.status !== 'scheduled' && roster.status !== 'pending') ||
    !isISODate(roster.checked_on) ||
    !isISODate(roster.term_start) ||
    typeof roster.source_url !== 'string' ||
    !/^https:\/\/www\.lrl\.mn\.gov\/legdb\/(?:results(?:\?[^#\s]+)?)?$/.test(roster.source_url) ||
    !Array.isArray(roster.members) ||
    (roster.status === 'scheduled' && !roster.members.length)
  )
    return false;

  const ids = new Set<string>();
  const seats = new Set<string>();
  for (const member of roster.members) {
    if (
      !member ||
      typeof member.member_id !== 'string' ||
      !/^\d+$/.test(member.member_id) ||
      member.record_url !== `https://www.lrl.mn.gov/legdb/fulldetail?id=${member.member_id}` ||
      typeof member.name !== 'string' ||
      !member.name.trim() ||
      (member.profile_slug != null &&
        (typeof member.profile_slug !== 'string' ||
          !/^[\p{L}\p{N}][\p{L}\p{N}\p{M}]*(?:-[\p{L}\p{N}][\p{L}\p{N}\p{M}]*)*$/u.test(
            member.profile_slug,
          ))) ||
      (member.party != null && typeof member.party !== 'string') ||
      !countOrAbsent(member.bill_count) ||
      (member.chamber !== 'house' && member.chamber !== 'senate') ||
      typeof member.district_code !== 'string'
    )
      return false;
    const seat = member.district_code.replace(/^0/, '').toUpperCase();
    if (
      !/^(?:[1-9]|[1-5]\d|6[0-7])[AB]?$/.test(seat) ||
      (member.chamber === 'house') !== /[AB]$/.test(seat) ||
      ids.has(member.member_id) ||
      seats.has(seat)
    )
      return false;
    ids.add(member.member_id);
    seats.add(seat);
  }
  return true;
}

export const PENDING_ROSTER_MESSAGE =
  'The new term has begun. The current roster is pending verification.';

export function rosterDate(value: string): string {
  return new Intl.DateTimeFormat('en-US', {
    dateStyle: 'long',
    timeZone: 'UTC',
  }).format(new Date(value + 'T00:00:00Z'));
}

export function rosterSeat(chamber: 'house' | 'senate', district: string): string {
  return `${chamber === 'house' ? 'House' : 'Senate'} District ${district.replace(/^0/, '')}`;
}

export function pastTerm(record: {
  last_service_end?: string | null;
  last_service_source?: string | null;
}) {
  const date = record.last_service_end;
  if (typeof date !== 'string' || !isISODate(date)) return undefined;
  const source = record.last_service_source;
  return {
    label: 'Term ended ' + rosterDate(date),
    url: typeof source === 'string' && LIBRARY_RECORD.test(source) ? source : undefined,
  };
}

export { rosterPhotoUrl } from './legislatorContact';

const LIBRARY_RECORD = /^https:\/\/www\.lrl\.mn\.gov\/legdb\/fulldetail\?id=\d+$/;

/** What this person does, will do or did, in one line. */
export function rosterRole(
  chamber: string,
  standing: 'incoming' | 'past',
  termEnd?: string,
  laterService?: boolean,
): string {
  const title = chamber.toLowerCase() === 'senate' ? 'State Senator' : 'State Representative';
  if (standing === 'incoming') return `Incoming ${title}`;
  if (!termEnd) return `Former ${title}`;
  return laterService ? `${title}, term ended ${termEnd}` : `${title} until ${termEnd}`;
}

/** The seat on a record that holds none today: the last one, or the next one. */
export interface SeatRecord {
  last_service_end?: string | null;
  last_service_source?: string | null;
  last_service_photo_url?: string | null;
  last_service?: { chamber: string; district: string; party?: string | null } | null;
  incoming_service?: {
    chamber: string;
    district: string;
    party?: string | null;
    term_start: string;
    record_url: string;
    photo_url?: string | null;
  } | null;
}

/**
 * A past or incoming member's header facts, worded once for the served page and
 * the loaded one. Every field is optional because an older server sends fewer,
 * and a damaged one is left out rather than guessed at.
 */
export function seatStanding(record: SeatRecord) {
  const next = record.incoming_service;
  const held = next ?? record.last_service;
  const chamber =
    held && (held.chamber === 'house' || held.chamber === 'senate') ? held.chamber : undefined;
  const seat =
    chamber && typeof held?.district === 'string' && /^\d{1,2}[AB]?$/.test(held.district)
      ? rosterSeat(chamber, held.district)
      : '';
  const party =
    { DFL: 'Democratic-Farmer-Labor', R: 'Republican', I: 'Independent' }[held?.party ?? ''] ?? '';
  if (next) {
    if (!chamber || !isISODate(next.term_start)) return undefined;
    return {
      standing: 'incoming' as const,
      seat,
      party,
      role: rosterRole(chamber, 'incoming'),
      starts: `Scheduled to take office ${rosterDate(next.term_start)}`,
      url: LIBRARY_RECORD.test(next.record_url) ? next.record_url : undefined,
    };
  }
  const term = pastTerm(record);
  if (!chamber && !term) return undefined;
  const ended = term ? rosterDate(record.last_service_end as string) : undefined;
  return {
    standing: 'past' as const,
    seat,
    party,
    role: chamber ? rosterRole(chamber, 'past', ended) : (term?.label ?? ''),
    title: chamber ? rosterRole(chamber, 'past').replace('Former ', '') : '',
    until: ended ? `Until ${ended}` : '',
    url: term?.url,
  };
}

// A resignation before the term starts is not evidence of a current vacancy.
export function incomingDeparture(roster: IncomingLegislatorRoster) {
  const row = roster.departure;
  if (
    !row ||
    !/^\d+$/.test(row.member_id) ||
    !isISODate(row.effective_on) ||
    row.effective_on >= roster.term_start ||
    !row.name ||
    !/^[0-9]{1,2}[AB]?$/.test(row.district_code)
  )
    return null;
  return {
    href: `https://www.lrl.mn.gov/legdb/fulldetail?id=${row.member_id}`,
    text: `${rosterSeat(row.chamber, row.district_code)}: ${row.name}’s resignation takes effect ${rosterDate(row.effective_on)}`,
  };
}

export const OFFICIAL_SERVICE_RECORD = 'Official service record';
export const TAKING_OFFICE_HEADING = 'Taking office';

/** What we do not hold for a new member, so an empty page is never a zero. */
export function notHeldYetLine(name: string): string {
  return `We don’t have bills, committees or office contact details for ${name} yet`;
}

/** The Legislative Service card's lines for someone who has left. */
export function pastServiceLines(
  seat: ReturnType<typeof seatStanding>,
  billCount: number | null | undefined,
): string[] {
  if (seat?.standing !== 'past' || !seat.title) return [];
  return [
    [seat.title, seat.seat].filter(Boolean).join(', '),
    seat.until,
    typeof billCount === 'number' ? billAuthorshipLabel(billCount) : '',
  ].filter(Boolean);
}
