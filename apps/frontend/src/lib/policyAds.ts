/**
 * Policy ads on alethical.com: the words and figures the bill page's ad band and
 * the placement record page print, kept free of React so they can be tested alone.
 *
 * Contract: docs/architecture/policy-ads-system-design.md §4.3. Reader guides:
 * docs/product-onboarding/bill-page-policy-ads-guide.md and
 * docs/product-onboarding/placement-record-guide.md.
 */
import { formatDay, formatMoney } from './moneyFormat';
import { billNumberFromId } from './share';

export type PolicyAdPosition = 'support' | 'oppose';
export type PolicyAdRequestType = 'bill_video' | 'profile_video' | 'bill_written' | 'print';
export type PlacementState = 'scheduled' | 'running' | 'ended' | 'suspended';

export interface PolicyAdAuthor {
  name: string;
  organization: string | null;
}

export interface PolicyAdBillRef {
  bill_key: string;
  /** Present on the placement record only. */
  title?: string | null;
}

/** One running ad in a bill's lists (`GET /bills/{bill_key}/policy-ads`). */
export interface PublicPolicyAd {
  placement_number: number;
  /** Null for a written position: it has no public record. */
  record_path: string | null;
  request_type: PolicyAdRequestType;
  position: PolicyAdPosition | null;
  message: string | null;
  payer_name: string;
  author: PolicyAdAuthor | null;
  bill: PolicyAdBillRef | null;
  video_path: string | null;
  captions_path: string | null;
}

export interface BillPolicyAds {
  bill_key: string;
  support: PublicPolicyAd[];
  oppose: PublicPolicyAd[];
  written_positions: PublicPolicyAd[];
}

/** The public placement record (`GET /placements/{number}`). */
export interface PlacementRecord {
  placement_number: number;
  request_type: PolicyAdRequestType;
  bill: PolicyAdBillRef | null;
  profile: { kind: 'legislator' | 'candidate'; id: string; name: string | null } | null;
  position: PolicyAdPosition | null;
  payer_name: string;
  author: PolicyAdAuthor | null;
  ad: {
    message: string | null;
    has_video: boolean;
    video_path: string | null;
    captions_path: string | null;
  };
  runs_from: string | null;
  runs_until: string | null;
  state: PlacementState;
  stopped_on: string | null;
  amount_paid_cents: number | null;
}

/** Placement numbers are whole numbers; anything else is not a record address. */
export function placementNumberFromSegment(segment: string): number | null {
  if (!/^[1-9]\d{0,15}$/.test(segment)) return null;
  const value = Number(segment);
  return Number.isSafeInteger(value) ? value : null;
}

// --- Alethical's own explainers -------------------------------------------------

export interface AlethicalExplainer {
  key: string;
  title: string;
  speaker: string;
  transcript: string;
  video: string;
  poster: string;
  captions: string;
}

const HF_5162_SOURCE = 'https://www.revisor.mn.gov/bills/94/2026/0/HF/5162/';

/**
 * Alethical's 2 explainers about HF 5162 (2026). They belong to this 1 bill id
 * only, never to its companion, and they are never ads: no payer, no position,
 * no placement number and no counting.
 */
const EXPLAINERS: Record<string, { source: string; items: AlethicalExplainer[] }> = {
  '94-2026-HF5162': {
    source: HF_5162_SOURCE,
    items: [
      {
        key: 'borrowing-costs',
        title: 'Borrowing costs',
        speaker: 'Beth',
        transcript:
          'Here are two things to consider about Minnesota’s proposed credit card rate cap: borrowing costs and access to credit. First, the cost. On a steady thousand-dollar balance, simple annual interest at eighteen percent is a hundred eighty dollars. At ten percent, it’s a hundred. Actual savings depend on the balance and the starting rate. The cap would also require a change in federal law.',
        video: '/media/hf-5162/borrowing-costs.mp4',
        poster: '/media/hf-5162/borrowing-costs.jpg',
        captions: '/media/hf-5162/borrowing-costs.vtt',
      },
      {
        key: 'access-to-credit',
        title: 'Access to credit',
        speaker: 'Aaron McCall',
        transcript:
          'The second question is access to credit. A ten percent cap could lower interest for someone who gets a covered card. A lender might also approve fewer accounts or offer smaller limits if the rate no longer covers its costs. Those are possible responses. The bill itself sets a rate ceiling and leaves lending decisions to lenders. The cap would require a change in federal law.',
        video: '/media/hf-5162/access-to-credit.mp4',
        poster: '/media/hf-5162/access-to-credit.jpg',
        captions: '/media/hf-5162/access-to-credit.vtt',
      },
    ],
  },
};

export function alethicalExplainers(
  billId: string,
): { source: string; items: AlethicalExplainer[] } | null {
  return Object.prototype.hasOwnProperty.call(EXPLAINERS, billId) ? EXPLAINERS[billId] : null;
}

/**
 * The placement number of a "Placement record" link, read only from the reply's
 * `record_path`, never from `placement_number`, so a reply without a record path
 * (a written position) can never produce a /placements/ link.
 */
export function recordLinkNumber(recordPath: string | null | undefined): number | null {
  const match = /^\/placements\/([^/?#]+)$/.exec(recordPath ?? '');
  return match ? placementNumberFromSegment(match[1]) : null;
}

/** Free written positions are never ads: never "Paid for by", never a record link, never counted. */
export function isWrittenPosition(ad: Pick<PublicPolicyAd, 'request_type'>): boolean {
  return ad.request_type === 'bill_written';
}

/**
 * The bill's lists with every written position under Written positions only, whatever
 * list the API put it in, so a written position can never print as a paid ad.
 */
export function separateWrittenPositions(
  ads: BillPolicyAds | null | undefined,
): BillPolicyAds | null {
  if (!ads) return null;
  const support = ads.support ?? [];
  const oppose = ads.oppose ?? [];
  const written = ads.written_positions ?? [];
  return {
    ...ads,
    support: support.filter((ad) => !isWrittenPosition(ad)),
    oppose: oppose.filter((ad) => !isWrittenPosition(ad)),
    written_positions: [
      ...written,
      ...support.filter(isWrittenPosition),
      ...oppose.filter(isWrittenPosition),
    ],
  };
}

/** Which band sections have something to show, in drawing order. */
export function policyAdSections(
  billId: string,
  ads: BillPolicyAds | null | undefined,
): Array<'explainers' | 'support' | 'oppose' | 'written'> {
  const sections: Array<'explainers' | 'support' | 'oppose' | 'written'> = [];
  if (alethicalExplainers(billId)) sections.push('explainers');
  if (ads?.support?.length) sections.push('support');
  if (ads?.oppose?.length) sections.push('oppose');
  if (ads?.written_positions?.length) sections.push('written');
  return sections;
}

export function bylineParts(author: PolicyAdAuthor | null | undefined): {
  name: string;
  organization: string | null;
} | null {
  const name = author?.name?.trim();
  if (!name) return null;
  const organization = author?.organization?.trim();
  return { name, organization: organization || null };
}

/** What a Play button names: an explainer, a paid ad's payer, or a profile's own video. */
export type PlaySubject = { title: string } | { payer: string } | { videoFrom: string };

export function playLabel(subject: PlaySubject, playing: boolean): string {
  const verb = playing ? 'Pause' : 'Play';
  if ('title' in subject) return `${verb} ${subject.title}`;
  if ('payer' in subject) return `${verb} ad paid for by ${subject.payer}`;
  return `${verb} video from ${subject.videoFrom}`;
}

// --- The placement record's facts ----------------------------------------------

export interface PlacementFact {
  label: string;
  value: string;
  /** In-app address the value links to. */
  href?: string;
  link?: 'bill' | 'profile';
}

export function formatAmountPaid(cents: number | null | undefined): string {
  if (cents === null || cents === undefined || !Number.isFinite(cents)) return 'Not recorded';
  return formatMoney(Math.trunc(cents) / 100) ?? 'Not recorded';
}

function dayWithoutYear(value: string): string | null {
  const day = formatDay(value);
  return day ? day.replace(/, \d{4}$/, '') : null;
}

export function formatRunDates(from: string | null, until: string | null): string | null {
  const first = formatDay(from);
  if (!first) return null;
  const last = formatDay(until);
  if (!last) return `From ${first}`;
  if (from!.slice(0, 4) === until!.slice(0, 4)) return `${dayWithoutYear(from!)} to ${last}`;
  return `${first} to ${last}`;
}

/** Status wording as drawn; any other state returns null and the row is left out. */
export function formatPlacementStatus(
  record: Pick<PlacementRecord, 'state' | 'stopped_on' | 'runs_until'>,
): string | null {
  switch (record.state) {
    case 'running':
      return 'Running';
    case 'ended': {
      const day = formatDay(record.stopped_on ?? record.runs_until);
      return day ? `Ended ${day}` : 'Ended';
    }
    case 'suspended': {
      const day = formatDay(record.stopped_on);
      return day ? `Suspended ${day}` : 'Suspended';
    }
    default:
      return null;
  }
}

export function isVideoAd(type: PolicyAdRequestType): boolean {
  return type === 'bill_video' || type === 'profile_video';
}

export function profilePath(profile: NonNullable<PlacementRecord['profile']>): string {
  const id = encodeURIComponent(profile.id);
  return profile.kind === 'legislator' ? `/legislators/${id}` : `/candidates/${id}`;
}

/** Print, or what the ad itself holds: a video, or only its written message. */
function placementFormat(record: PlacementRecord): string {
  if (record.request_type === 'print') return 'Print';
  return record.ad.has_video ? 'Video' : 'Text';
}

export function placementFacts(record: PlacementRecord): PlacementFact[] {
  const facts: PlacementFact[] = [
    { label: 'Placement ID', value: String(record.placement_number) },
  ];
  if (record.profile?.name) {
    facts.push({
      label: 'Profile',
      value: record.profile.name,
      href: profilePath(record.profile),
      link: 'profile',
    });
  }
  if (record.bill) {
    const identifier = billNumberFromId(record.bill.bill_key);
    const title = record.bill.title?.trim();
    facts.push({
      label: 'Bill',
      value: title ? `${identifier} · ${title}` : identifier,
      href: `/bills/${encodeURIComponent(record.bill.bill_key)}`,
      link: 'bill',
    });
    if (record.position) {
      facts.push({
        label: 'Position',
        value: record.position === 'support' ? 'Supports this bill' : 'Opposes this bill',
      });
    }
  }
  facts.push({ label: 'Paid for by', value: record.payer_name });
  facts.push({ label: 'Format', value: placementFormat(record) });
  const runDates = formatRunDates(record.runs_from, record.runs_until);
  if (runDates) facts.push({ label: 'Run dates', value: runDates });
  const status = formatPlacementStatus(record);
  if (status) facts.push({ label: 'Status', value: status });
  facts.push({ label: 'Amount paid', value: formatAmountPaid(record.amount_paid_cents) });
  return facts;
}

/** Where the record's return link goes and what it is called. */
export function placementReturn(record: PlacementRecord | null | undefined): {
  href: string;
  name: string;
} {
  // A profile ad returns to its profile even when it cites a bill, as drawn.
  if (record?.profile?.name)
    return { href: profilePath(record.profile), name: record.profile.name };
  if (record?.bill) {
    return {
      href: `/bills/${encodeURIComponent(record.bill.bill_key)}`,
      name: billNumberFromId(record.bill.bill_key),
    };
  }
  return { href: '/', name: 'Home' };
}

export function placementPageName(number: number): string {
  return `Alethical placement record ${number}`;
}

// --- Only 1 video plays at a time ----------------------------------------------

export interface PlaybackRegistry {
  register(id: string, pause: () => void): () => void;
  /** Call as a video starts; every other registered video is paused. */
  started(id: string): void;
}

export function createPlaybackRegistry(): PlaybackRegistry {
  const players = new Map<string, () => void>();
  return {
    register(id, pause) {
      players.set(id, pause);
      return () => {
        if (players.get(id) === pause) players.delete(id);
      };
    },
    started(id) {
      for (const [other, pause] of players) if (other !== id) pause();
    },
  };
}

export const pagePlayback = createPlaybackRegistry();

/**
 * Where a video stood when the reader left its page. Going Back draws the page
 * again with new players, so the place is kept here, in memory only, by page
 * address and video, and handed back once to the player drawn there next.
 */
export function createLeftPositions() {
  const positions = new Map<string, number>();
  const key = (page: string, video: string) => `${page}\n${video}`;
  return {
    remember(page: string, video: string, seconds: number) {
      if (Number.isFinite(seconds) && seconds > 0) positions.set(key(page, video), seconds);
    },
    take(page: string, video: string): number | null {
      const seconds = positions.get(key(page, video));
      positions.delete(key(page, video));
      return seconds ?? null;
    },
  };
}

export const leftPositions = createLeftPositions();
