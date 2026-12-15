import { splitSectionLabel } from '@alethical/shared/billText';

import { dayLabel, versionLabel } from '../legislationRecords';
import type { Position, RequestDetail, RequestType } from './model';

/**
 * The request form's words and rules (Request an ad drawing, Alethical.AI UX
 * v178). What a reader chooses here becomes `POST /finance/policy-ads/requests`
 * (or `PUT …/{id}` for a revision); docs/architecture/policy-ads-system-design.md.
 */

export const REQUEST_TYPES: ReadonlyArray<RequestType> = [
  'bill_video',
  'profile_video',
  'bill_written',
  'print',
];

/** Which bill a request type takes: required, optional (a profile ad), or none (print). */
export function billNeed(type: RequestType): 'required' | 'optional' | 'none' {
  if (type === 'print') return 'none';
  return type === 'profile_video' ? 'optional' : 'required';
}

export function isVideo(type: RequestType): boolean {
  return type === 'bill_video' || type === 'profile_video';
}

export function billSearchLabel(type: RequestType): string {
  return (
    'Search the legislation index by bill number or title' +
    (billNeed(type) === 'optional' ? ' (optional)' : '')
  );
}

/** The position choices keep their approved words; a written position's are the
 * placement record's own. */
export function choiceWord(type: RequestType, position: Position): string {
  if (type === 'bill_written') return position === 'support' ? 'Supports' : 'Opposes';
  return position === 'support' ? 'Support this bill' : 'Oppose this bill';
}

export const SPONSOR_CHOICES: ReadonlyArray<{ value: string; label: string }> = [
  { value: 'individual', label: 'Individual' },
  { value: 'company', label: 'Company' },
  { value: 'committee', label: 'Committee' },
  { value: 'party', label: 'Party' },
  { value: 'pac', label: 'PAC' },
  { value: 'legislator_committee', label: "Legislator's committee" },
];

/** Buyers upload nothing; Alethical collects files by email. */
export function filesLine(type: RequestType): string {
  return isVideo(type)
    ? 'Have a finished video or supporting files? We’ll email you to collect them.'
    : 'Have supporting files? We’ll email you to collect them.';
}

/** The required copy above Submit: the first 2 sentences only when a bill is chosen. */
export function requiredCopy(type: RequestType, billChosen: boolean): string {
  if (type === 'bill_written')
    return (
      (billChosen
        ? 'Your position must address a specific provision of the selected bill. Factual claims must match the cited bill version, including conditions, exceptions and effective dates. '
        : '') +
      'Quotations must preserve their original meaning. Identify predictions as possible outcomes. Alethical reviews the complete position before publication.'
    );
  return (
    (billChosen
      ? 'Your ad must address a specific provision of the selected bill. Factual claims must match the cited bill version, including conditions, exceptions and effective dates. '
      : '') +
    'Quotations and edited clips must preserve their original meaning. Identify predictions as possible outcomes and identify who paid for the ad. Alethical reviews the complete ad before publication.'
  );
}

export const PRICE_LINE = 'Alethical will contact you about price and payment';

/** The bill's page on alethical.com, opened at the section the request would
 * appear in: the summary tab before a position is chosen. */
export function billPageHref(billKey: string, hash: string): string {
  return (
    'https://alethical.com/bills/' +
    encodeURIComponent(billKey) +
    '?tab=summary' +
    (hash ? '#' + hash : '')
  );
}

/** Link to the public page where the request would appear. */
export function wherePlacement(
  type: RequestType,
  bill: { bill_key: string; number: string } | null,
  profile: FormState['profile'],
  position: Position | null,
): { line: string; href: string; placement?: string } | null {
  if (type === 'print') return null;
  if (type === 'profile_video') {
    if (!profile?.name) return null;
    const candidate = profile.kind === 'candidate';
    const path = candidate ? 'candidates' : 'legislators';
    const ref = candidate ? profile.id : profile.slug || profile.id;
    return {
      line: profile.name + ' profile',
      href: 'https://alethical.com/' + path + '/' + encodeURIComponent(ref) + '#policy-ads',
      placement: candidate
        ? 'In Policy ads, above Request a paid ad'
        : 'In Policy ads, after Chief-Authored Bills',
    };
  }
  if (!bill) return null;
  const written = type === 'bill_written';
  const line =
    bill.number +
    ' bill page' +
    (written
      ? ', in Written positions'
      : position
        ? ', in Ads that ' + position + ' this bill'
        : '');
  const hash = written ? 'written-positions' : position ? 'ads-' + position : '';
  return { line, href: billPageHref(bill.bill_key, hash) };
}

/** The bill as `finance/policy-ads/bills/{bill_key}` serves it to the form. */
export interface CitableBill {
  bill_key: string;
  title?: string | null;
  jurisdiction?: string | null;
  session?: string | null;
  versions: Array<{
    version_code: string;
    version_name?: string | null;
    is_current?: boolean;
    document_date?: string | null;
    source_url?: string | null;
    sections: Array<{
      source_order: number;
      section: string | null;
      heading: string | null;
    }>;
  }>;
}

/** A request cites the bill's current version; with none marked, the newest. */
export function citedVersion(citable: CitableBill | null | undefined) {
  if (!citable?.versions.length) return null;
  return (
    citable.versions.find((v) => v.is_current) ?? citable.versions[citable.versions.length - 1]
  );
}

/** "As introduced · May 17, 2026". */
export function versionLine(
  version: Pick<
    CitableBill['versions'][number],
    'version_code' | 'version_name' | 'document_date'
  > | null,
): string {
  if (!version) return '';
  // The reader-facing name alethical.com prints (owner: apps/frontend/src/data/api.ts
  // versionDisplayName, repeated in ../legislationRecords.ts versionLabel).
  const name = versionLabel(version.version_code, version.version_name);
  const date = dayLabel(version.document_date);
  return date ? name + ' · ' + date : name;
}

/** A cited section's option label: "Section 1 · FINANCE CHARGE FOR LOANS". */
export function sectionOption(section: { section: string | null; heading: string | null }): string {
  const { number, title } = splitSectionLabel(section.heading);
  return [number, title].filter(Boolean).join(' · ') || section.section?.trim() || '';
}

export interface FormState {
  type: RequestType;
  bill: { bill_key: string; number: string; title: string | null } | null;
  section: number | null;
  position: Position | null;
  profile: {
    kind: 'legislator' | 'candidate';
    id: string;
    slug?: string;
    name: string;
    line: string;
  } | null;
  message: string;
  byName: string;
  byOrg: string;
  sponsorType: string;
  paidFor: string;
  email: string;
  other: string;
}

export function blankForm(): FormState {
  return {
    type: 'bill_video',
    bill: null,
    section: null,
    position: null,
    profile: null,
    message: '',
    byName: '',
    byOrg: '',
    sponsorType: 'company',
    paidFor: '',
    email: '',
    other: '',
  };
}

/** A revision starts from what the request was last submitted with. */
export function formFromRequest(detail: RequestDetail, billTitle: string | null): FormState {
  const current = detail.current;
  const bill = current.bill ?? detail.bill;
  const profile = current.profile ?? detail.profile;
  return {
    ...blankForm(),
    type: detail.request_type,
    bill: bill
      ? {
          bill_key: bill.bill_key,
          number: numberFromKey(bill.bill_key),
          title: billTitle,
        }
      : null,
    section: null,
    position: current.position ?? null,
    profile: profile
      ? {
          kind: profile.kind,
          id: profile.id,
          name: profile.name?.trim() || '',
          line: '',
        }
      : null,
    message: current.message ?? '',
    byName: detail.author?.name ?? '',
    byOrg: detail.author?.organization ?? '',
    sponsorType: current.sponsor_type || 'company',
    paidFor: current.payer_name ?? '',
    email: current.review_contact?.email ?? '',
    other: current.review_contact?.other ?? '',
  };
}

function numberFromKey(key: string): string {
  const match = key.match(/-([A-Z]{2})(\d+)$/i);
  return match ? `${match[1].toUpperCase()} ${Number(match[2])}` : key;
}

/** Whether Submit may send: every field the request type needs is filled. */
export function missingFields(state: FormState, version: ReturnType<typeof citedVersion>) {
  const missing: string[] = [];
  const need = billNeed(state.type);
  if (state.type === 'profile_video' && !state.profile) missing.push('profile');
  if (need === 'required' && !state.bill) missing.push('bill');
  if (state.bill) {
    if (!version) missing.push('version');
    // With no held text the reader names the section in the message instead.
    if (state.section === null && version?.sections.length) missing.push('section');
    if (!state.position) missing.push('position');
  }
  if (!state.message.trim()) missing.push('message');
  if (state.type === 'bill_written') {
    if (!state.byName.trim()) missing.push('name');
  } else if (!state.paidFor.trim()) missing.push('paid');
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(state.email.trim())) missing.push('email');
  return missing;
}

/** The request body the server takes. A written position names its author and
 * no payer; a paid ad names its payer and sponsor type. Only email and the
 * optional other way reach Alethical. */
export function requestBody(state: FormState, version: ReturnType<typeof citedVersion>) {
  const written = state.type === 'bill_written';
  const other = state.other.trim();
  return {
    request_type: state.type,
    ...(state.bill && version && state.section !== null && state.position
      ? {
          bill: {
            bill_key: state.bill.bill_key,
            version_code: version.version_code,
            section_source_order: state.section,
            position: state.position,
          },
        }
      : {}),
    ...(state.type === 'profile_video' && state.profile
      ? { profile: { kind: state.profile.kind, id: state.profile.id } }
      : {}),
    message: state.message.trim(),
    ...(written
      ? {
          author: {
            name: state.byName.trim(),
            ...(state.byOrg.trim() ? { organization: state.byOrg.trim() } : {}),
          },
        }
      : { payer_name: state.paidFor.trim(), sponsor_type: state.sponsorType }),
    review_contact: { email: state.email.trim(), ...(other ? { other } : {}) },
  };
}
