import { isISODate } from './shortPostCalculations';

export {
  filterLegislatorRoster as filterIncomingLegislators,
  LEGISLATOR_SEARCH_LABEL as INCOMING_LEGISLATOR_SEARCH_LABEL,
} from './legislatorSearch';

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

// Only an explicit null means the new roster has been promoted. Never
// interpret a broken preview as clearance to show the current roster.
export function readableIncomingRoster(roster: IncomingLegislatorRoster | null): boolean {
  if (roster === null) return true;
  const libraryLink = (value: string) =>
    typeof value === 'string' && value.startsWith('https://www.lrl.mn.gov/legdb/');
  return Boolean(
    roster &&
    (roster.status === 'scheduled' || roster.status === 'pending') &&
    isISODate(roster.checked_on) &&
    isISODate(roster.term_start) &&
    libraryLink(roster.source_url) &&
    Array.isArray(roster.members) &&
    roster.members.every(
      (member) =>
        member &&
        typeof member.member_id === 'string' &&
        typeof member.name === 'string' &&
        member.name.trim() &&
        (member.chamber === 'house' || member.chamber === 'senate') &&
        typeof member.district_code === 'string' &&
        member.district_code &&
        (member.party == null || typeof member.party === 'string') &&
        libraryLink(member.record_url),
    ),
  );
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
