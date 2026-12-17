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
