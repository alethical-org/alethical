import { filterLegislatorsByName } from './legislatorSearch';

export interface IncomingLegislator {
  member_id: string;
  chamber: 'house' | 'senate';
  district_code: string;
  name: string;
  last_name: string;
  party: string | null;
  record_url: string;
}

export interface IncomingLegislatorRoster {
  session: string;
  term_start: string;
  status: 'scheduled' | 'pending';
  checked_on: string;
  source_url: string;
  members: IncomingLegislator[];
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

export const INCOMING_LEGISLATOR_SEARCH_LABEL = 'Search by name or district';

export function filterIncomingLegislators(members: readonly IncomingLegislator[], query: string) {
  const district = /^(?:(house|senate)\s+)?(?:district\s*)?(\d{1,3})([ab]?)$/i.exec(query.trim());
  if (!district) return filterLegislatorsByName(members, query);
  const [, chamber, number, side] = district;
  const code = `${Number(number)}${side.toUpperCase()}`;
  return members.filter(
    (member) =>
      (!chamber || member.chamber === chamber.toLowerCase()) &&
      member.district_code.replace(/^0+/, '') === code,
  );
}
