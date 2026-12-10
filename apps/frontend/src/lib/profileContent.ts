/**
 * A profile's own words (positions by issue, a legislator's own video) and the
 * policy ads booked on it: the wording and grouping the profile sections print.
 *
 * Contract: docs/architecture/policy-ads-system-design.md §4.4. Reader guide:
 * docs/product-onboarding/profile-positions-and-ads-guide.md.
 */
import { billNumberFromId } from './share';
import type { PublicPolicyAd } from './policyAds';

export type ProfileKind = 'legislator' | 'candidate';

export interface ProfilePosition {
  id: string;
  issue: string;
  body: string;
  /** Null means "Proposal, no bill". */
  bill: { bill_key: string; title: string | null } | null;
  published_at: string | null;
  edited_at: string | null;
  version: number;
}

export interface ProfileOwnVideo {
  filename: string | null;
  posted_at: string | null;
  transcript: string | null;
  has_captions: boolean;
  video_path: string;
  captions_path: string | null;
  version: number;
}

export interface ProfileOwnContent {
  profile: { kind: ProfileKind; id: string };
  positions: ProfilePosition[];
  own_video: ProfileOwnVideo | null;
}

export interface ProfilePolicyAds {
  profile: { kind: ProfileKind; id: string };
  policy_ads: PublicPolicyAd[];
}

/**
 * Staff post a legislator's positions and own video by hand after confirming the
 * request through the legislator's official legislative email. This 1 line sits
 * beside that content; change its wording here and nowhere else.
 */
export const LEGISLATOR_SOURCE_LINE =
  'Confirmed as sent from {name}’s official legislative email. Its accuracy was not checked.';

export function legislatorSourceLine(titleName: string): string {
  return LEGISLATOR_SOURCE_LINE.replace('{name}', titleName);
}

/** The added line in the legislator profile's "Claim this profile" card. */
export const LEGISLATOR_CONTACT_LINE =
  'To add your positions or a video to this profile, contact us from your official legislative email address. We confirm it with you and post your own words.';

/** A claimed candidate account writes its own positions. */
export function candidateAuthorityLine(name: string): string {
  return `Alethical verified this account’s authority to represent ${name}, not the accuracy of what it writes`;
}

/** Shown under Bill (optional) when the API refuses a bill Alethical does not hold. */
export const BILL_NOT_HELD = 'We don’t hold that bill. Check the number or leave Bill empty';

/** "Representative Example Member A" or "Senator …": the full title the profile sections print. */
export function legislatorTitleName(name: string, chamber: string | undefined): string {
  const bare = (name || '').replace(/^(sen\.|senator|rep\.|representative)\s+/i, '').trim();
  const title = chamber === 'Senate' ? 'Senator' : chamber === 'House' ? 'Representative' : '';
  return title ? `${title} ${bare}` : bare;
}

/** "October 20, 2026", in Minnesota time, from a server timestamp. */
export function profileContentDate(value: string | null | undefined): string {
  if (!value) return '';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleDateString('en-US', {
    month: 'long',
    day: 'numeric',
    year: 'numeric',
    timeZone: 'America/Chicago',
  });
}

/** "Edited {date}" once edited, otherwise "Published {date}". */
export function positionDateLine(position: Pick<ProfilePosition, 'published_at' | 'edited_at'>) {
  const edited = profileContentDate(position.edited_at);
  if (edited) return `Edited ${edited}`;
  const published = profileContentDate(position.published_at);
  return published ? `Published ${published}` : '';
}

/** Positions grouped by issue, keeping the server's order inside each group. */
export function groupPositions(
  positions: ProfilePosition[],
): Array<{ issue: string; positions: ProfilePosition[] }> {
  const groups = new Map<string, ProfilePosition[]>();
  for (const position of positions) {
    const issue = position.issue.trim();
    if (!issue) continue;
    const list = groups.get(issue) ?? [];
    list.push(position);
    groups.set(issue, list);
  }
  return [...groups].map(([issue, list]) => ({ issue, positions: list }));
}

/**
 * The line above a profile ad's payer, when the ad names a bill: "Ad supports HF 5162".
 * It says "Ad" so it never reads as the profile's own stance. Bill page cards and the
 * placement record keep their own wording.
 */
export function profileAdSubject(
  ad: Pick<PublicPolicyAd, 'bill' | 'position'>,
): { verb: 'Ad supports' | 'Ad opposes'; identifier: string; href: string } | null {
  if (!ad.bill || !ad.position) return null;
  return {
    verb: ad.position === 'support' ? 'Ad supports' : 'Ad opposes',
    identifier: billNumberFromId(ad.bill.bill_key),
    href: `/bills/${encodeURIComponent(ad.bill.bill_key)}`,
  };
}

/**
 * The Bill (optional) field takes a bill number as people write it ("HF 5162",
 * "sf1832", "H.F. 5162"). Returns the number in the site's form, or null when
 * the text is not a House or Senate file number.
 */
export function billNumberFromInput(value: string): string | null {
  const match = /^\s*(H|S)\.?\s*F\.?\s*0*([1-9]\d{0,4})\s*$/i.exec(value);
  return match ? `${match[1].toUpperCase()}F ${match[2]}` : null;
}
