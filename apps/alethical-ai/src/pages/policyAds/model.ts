import { withFrom } from '../../returnContext';
import { hrefFor, isBuilt as builtRoute, type RouteName } from '../../routes';
import { billCode, dayLabel, versionLabel } from '../legislationRecords';

/**
 * Policy ad studio's words and rules (Policy ad studio drawing and its data
 * file): what each served value reads as on the customer's own request list and
 * request page. The served shapes are `GET /finance/policy-ads/requests` and
 * `GET /finance/policy-ads/requests/{id}`
 * (docs/architecture/policy-ads-system-design.md §4.1).
 */

export type RequestType = 'bill_video' | 'profile_video' | 'bill_written' | 'print';
export type RequestStatus =
  'in_review' | 'changes_requested' | 'approved' | 'declined' | 'suspended';
export type PlacementState = 'scheduled' | 'running' | 'ended' | 'suspended';
export type Position = 'support' | 'oppose';

export interface BillRef {
  jurisdiction?: string | null;
  session?: string | null;
  bill_key: string;
  version_code?: string | null;
  section?: string | null;
  source_url?: string | null;
}

export interface ProfileRef {
  kind: 'legislator' | 'candidate';
  id: string;
  name: string | null;
}

export interface PlacementSummary {
  placement_number: number;
  /** The public placement record's path ("/placements/{n}"), or null for a
   * written position and for an ad that has not begun. Absent on an older
   * server, which then links no record. */
  record_path?: string | null;
  state: PlacementState;
}

export interface Author {
  name: string;
  organization?: string | null;
}

export interface RequestSummary {
  id: string;
  request_type: RequestType;
  status: RequestStatus;
  revision_number: number;
  submitted_at: string | null;
  bill: BillRef | null;
  position: Position | null;
  profile: ProfileRef | null;
  payer_name: string | null;
  /** Added by the policy ads backend; absent on an older server. */
  placement?: PlacementSummary | null;
  /** A written position's byline; absent on an older server. */
  author?: Author | null;
}

export interface FileView {
  id: string;
  kind: string;
  filename: string;
  content_type?: string | null;
  size_bytes?: number | null;
}

export interface HistoryEvent {
  kind: string;
  revision_number: number;
  at: string;
  /** The note or reason the customer reads (changes requested, declined). */
  note: string | null;
}

export interface Results {
  times_shown: number | null;
  times_opened: number | null;
  counts_through: string | null;
}

export interface RequestDetail extends RequestSummary {
  updated_at?: string | null;
  current: {
    revision_number: number;
    submitted_at: string | null;
    bill: BillRef | null;
    position: Position | null;
    profile: ProfileRef | null;
    message: string;
    print_format?: string | null;
    payer_name: string | null;
    sponsor_type: string | null;
    supporting_files: FileView[];
    video_file: FileView | null;
    bill_version_changed?: boolean;
    review_contact?: {
      name?: string | null;
      email?: string | null;
      phone?: string | null;
      /** The private "Another way to reach you"; absent on an older server. */
      other?: string | null;
    } | null;
  };
  history: HistoryEvent[];
  placement:
    | (PlacementSummary & {
        runs_from?: string | null;
        runs_until?: string | null;
        suspended_on?: string | null;
      })
    | null;
  results: Results | null;
}

/** The bill a request cites, as `finance/policy-ads/bills/{bill_key}` serves it. */
export interface CitableBill {
  bill_key: string;
  versions: Array<{
    version_code: string;
    version_name?: string | null;
    document_date?: string | null;
    source_url?: string | null;
    sections: Array<{
      source_order: number;
      section: string | null;
      heading: string | null;
    }>;
  }>;
}

export const REQUESTS_PATH = 'finance/policy-ads/requests';

const REQUEST_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** A request id is a UUID; any other address names no request and is never read. */
export function isRequestId(id: string): boolean {
  return REQUEST_ID.test(id);
}

export function requestPath(id: string): string {
  return `${REQUESTS_PATH}/${encodeURIComponent(id)}`;
}

/** The 4 offered options, in the approved words. */
const OPTION_LABELS: Record<RequestType, string> = {
  bill_video: 'Video ad on a bill page',
  profile_video: 'Video ad on a candidate or legislator profile',
  bill_written: 'Written position on a bill (no video)',
  print: 'Print ad',
};

export function optionLabel(type: RequestType): string {
  return OPTION_LABELS[type] ?? '';
}

/** A written position is free and is not an ad: no Paid for by, no sponsor type, no results. */
export function isWritten(request: Pick<RequestSummary, 'request_type'>): boolean {
  return request.request_type === 'bill_written';
}

export type StatusWord =
  'In review' | 'Changes requested' | 'Approved' | 'Live' | 'Suspended' | 'Ended' | 'Declined';

/** The review status a customer reads. An approved request is Live while its
 * placement runs and Ended once it has ended; otherwise Approved. */
export function statusWord(
  status: RequestStatus,
  placement: Pick<PlacementSummary, 'state'> | null | undefined,
  requestType?: RequestType,
): StatusWord {
  switch (status) {
    case 'in_review':
      return 'In review';
    case 'changes_requested':
      return 'Changes requested';
    case 'declined':
      return 'Declined';
    case 'suspended':
      return 'Suspended';
    case 'approved':
      // A written position is free and public as soon as it is approved.
      if (requestType === 'bill_written' && placement?.state !== 'ended') return 'Live';
      if (placement?.state === 'running') return 'Live';
      if (placement?.state === 'ended') return 'Ended';
      return 'Approved';
  }
}

/** Status chip colours. The word carries the meaning; colour only groups. */
export function tone(word: StatusWord): { bg: string; fg: string; bd: string } {
  if (word === 'Approved') return { bg: '#E5F4EA', fg: '#1D5E33', bd: '#B5DCC2' };
  if (word === 'In review') return { bg: '#FFF4DB', fg: '#6B4300', bd: '#EBCF8E' };
  if (word === 'Changes requested') return { bg: '#E6F0F6', fg: '#0B4A5C', bd: '#B9D3E0' };
  if (word === 'Live') return { bg: '#E3F3F1', fg: '#0E5A52', bd: '#A9D8D1' };
  if (word === 'Suspended') return { bg: '#FDEEE3', fg: '#8A3B0C', bd: '#EFC2A0' };
  if (word === 'Declined') return { bg: '#FBE9E7', fg: '#8A1C12', bd: '#E9B8B1' };
  return { bg: '#EEF1F4', fg: '#3D4852', bd: '#D3DAE0' };
}

/** The alethical.com placement record's words: "Supports this bill" for an ad,
 * "Supports" for a written position. No bill, no position. */
export function positionWord(
  request: Pick<RequestSummary, 'request_type'>,
  position: Position | null | undefined,
): string {
  if (position !== 'support' && position !== 'oppose') return '';
  if (isWritten(request)) return position === 'support' ? 'Supports' : 'Opposes';
  return position === 'support' ? 'Supports this bill' : 'Opposes this bill';
}

/** "By {name}, {organization}", or "By {name}" with no organization. */
export function byline(author: Author | null | undefined): string {
  const name = author?.name?.trim();
  if (!name) return '';
  const organization = author?.organization?.trim();
  return 'By ' + name + (organization ? ', ' + organization : '');
}

/** A count not in yet reads "Not counted yet", never 0; a counted zero reads 0. */
export function countText(value: number | null | undefined): string {
  return value === null || value === undefined ? 'Not counted yet' : value.toLocaleString('en-US');
}

/** The ad's public placement record on alethical.com, by the backend's own number. */
/** A written position has no placement record: it shows in its bill page's
 * Written positions section on alethical.com. */
export function writtenPositionsHref(billKey: string): string {
  return 'https://alethical.com/bills/' + encodeURIComponent(billKey) + '#written-positions';
}

/** The placement record on alethical.com, built only from the served
 * record_path; never from the placement number. */
export function placementHref(
  placement: Pick<PlacementSummary, 'record_path'> | null | undefined,
): string | null {
  const path = placement?.record_path;
  if (typeof path !== 'string' || !/^\/placements\/\d+$/.test(path)) return null;
  return 'https://alethical.com' + path;
}

const SPONSOR_TYPES: Record<string, string> = {
  individual: 'Individual',
  company: 'Company',
  committee: 'Committee',
  party: 'Party',
  pac: 'PAC',
  legislator_committee: "Legislator's committee",
};

export function sponsorTypeLabel(value: string | null | undefined): string {
  return value ? (SPONSOR_TYPES[value] ?? '') : '';
}

/** "Dec 9, 2026": a served day as written, or a moment on its Minnesota day. */
export function minnesotaDay(value: string | null | undefined): string {
  if (!value) return '';
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return dayLabel(value) ?? '';
  const at = new Date(value);
  if (Number.isNaN(at.getTime())) return '';
  return new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/Chicago',
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  }).format(at);
}

/** "HF 5162", read from the bill key. */
export function billNumber(bill: BillRef | null | undefined): string {
  return bill ? (billCode(null, null, bill.bill_key) ?? bill.bill_key) : '';
}

/** "HF 5162 · Credit card annual percentage rates limited to ten percent", or
 * the number alone while the bill's plain-language title is not held. */
export function billText(bill: BillRef | null | undefined, shortTitle?: string | null): string {
  const number = billNumber(bill);
  const title = shortTitle?.trim();
  return number && title ? number + ' · ' + title : number;
}

/** The row's subject and the line under it: the profile's name with the bill
 * number, or the bill with a written position's byline. */
export function subjectLines(
  request: RequestSummary,
  shortTitle?: string | null,
): { subject: string; sub: string } {
  if (request.profile) {
    return {
      subject: request.profile.name?.trim() || '',
      sub: billNumber(request.bill),
    };
  }
  return {
    subject: billText(request.bill, shortTitle),
    sub: isWritten(request) ? byline(request.author) : '',
  };
}

/** The newest event of this kind, for its note and date. */
export function latestEvent(
  history: ReadonlyArray<HistoryEvent> | null | undefined,
  kind: string,
): HistoryEvent | null {
  const matches = (history ?? []).filter((event) => event.kind === kind);
  return matches.length ? matches[matches.length - 1] : null;
}

const HISTORY_WORDS: Record<string, string> = {
  submitted: 'Submitted',
  // The drawing has no separate word for a revised request sent again.
  resubmitted: 'Submitted',
  approved: 'Approved',
  changes_requested: 'Changes requested',
  declined: 'Declined',
  suspended: 'Suspended',
};

/** Review history in the drawing's words, oldest first, with the days the
 * placement went live and ended. */
export function historyRows(
  detail: Pick<RequestDetail, 'history' | 'placement' | 'status'>,
  today: string = dayKey(new Date().toISOString()),
): Array<{ what: string; when: string }> {
  const rows: Array<{
    what: string;
    when: string;
    day: string;
    order: number;
  }> = [];
  (detail.history ?? []).forEach((event, index) => {
    const what = HISTORY_WORDS[event.kind];
    if (!what) return;
    rows.push({
      what,
      when: minnesotaDay(event.at),
      day: dayKey(event.at),
      order: index,
    });
  });
  const placement = detail.placement;
  // A suspended placement went live only if it started before it was stopped.
  const ran =
    placement &&
    (placement.state === 'running' ||
      placement.state === 'ended' ||
      (placement.state === 'suspended' &&
        !!placement.runs_from &&
        !!placement.suspended_on &&
        placement.runs_from <= placement.suspended_on));
  if (placement && ran) {
    if (placement.runs_from && placement.runs_from <= today)
      rows.push({
        what: 'Live',
        when: minnesotaDay(placement.runs_from),
        day: placement.runs_from,
        order: rows.length + 1000,
      });
    if (placement.state === 'ended' && placement.runs_until && detail.status === 'approved')
      rows.push({
        what: 'Ended',
        when: minnesotaDay(placement.runs_until),
        day: placement.runs_until,
        order: rows.length + 2000,
      });
  }
  return rows
    .sort((a, b) => (a.day < b.day ? -1 : a.day > b.day ? 1 : a.order - b.order))
    .map(({ what, when }) => ({ what, when }));
}

/** The Minnesota calendar day of a moment, as YYYY-MM-DD, for ordering. */
function dayKey(value: string): string {
  const at = new Date(value);
  if (Number.isNaN(at.getTime())) return value.slice(0, 10);
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'America/Chicago',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(at);
  return parts;
}

/** Results show only for a Live or Ended ad; a written position is not an ad. */
export function showsResults(request: Pick<RequestSummary, 'request_type'>, word: StatusWord) {
  return !isWritten(request) && (word === 'Live' || word === 'Ended');
}

/** The request form's address, only once that screen is built: unbuilt routes
 * answer not found, and nothing links to them. */
export function requestFormHref(
  here: string,
  revise?: string,
  isBuilt: (name: RouteName) => boolean = builtRoute,
): string | null {
  if (!isBuilt('policy-ad-new')) return null;
  return withFrom(hrefFor('policy-ad-new', {}, { revise }), here);
}

/** The cited version and section in the drawing's words, from the bill's held
 * versions: "As introduced · May 17, 2026" and "Section 1 · FINANCE CHARGE FOR
 * LOANS". A section label that names more than 1 section stays unresolved. */
export function citedParts(
  bill: BillRef | null | undefined,
  citable: CitableBill | null | undefined,
  splitHeading: (heading: string | null | undefined) => {
    number: string | null;
    title: string | null;
  },
): { version: string | null; section: string | null } {
  if (!bill || !citable) return { version: null, section: null };
  const version = citable.versions.find((v) => v.version_code === bill.version_code);
  if (!version) return { version: null, section: null };
  // The reader-facing name alethical.com prints (owner: apps/frontend/src/data/api.ts
  // versionDisplayName, repeated in ../legislationRecords.ts versionLabel).
  const name = versionLabel(version.version_code, version.version_name);
  const date = dayLabel(version.document_date);
  const versionText = [name, date].filter(Boolean).join(' · ');
  const matches = bill.section
    ? version.sections.filter((section) => section.section === bill.section)
    : [];
  let sectionText: string | null = null;
  if (matches.length === 1) {
    const { number, title } = splitHeading(matches[0].heading);
    sectionText = [number, title].filter(Boolean).join(' · ') || null;
  }
  return { version: versionText, section: sectionText };
}
