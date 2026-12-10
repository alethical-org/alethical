import type { ContactRecordIds } from './contactPurposes';
import type { BillPolicyAds } from './policyAds';

/**
 * "Request a paid ad" on bill pages and profiles, and the legislator card's claim
 * action. Each opens the Contact us form with editable words; the address carries
 * only a trusted purpose and the record's public id, never words for the form.
 * Reader guide: docs/product-onboarding/bill-page-policy-ads-guide.md and
 * docs/product-onboarding/profile-positions-and-ads-guide.md.
 */

export const BILL_AD_REQUEST_LINE = 'For any sponsor. Ads are reviewed and show who paid.';
export const CANDIDATE_AD_REQUEST_LINE =
  'For any sponsor, including this candidate’s campaign. Ads are reviewed and show who paid.';
export const LEGISLATOR_AD_REQUEST_LINE =
  'For any sponsor, including this legislator’s campaign. Ads are reviewed and show who paid.';
export const REQUEST_PAID_AD_LABEL = 'Request a paid ad';

export const LEGISLATOR_CLAIM_BODY =
  'Send positions or a video for this profile, or an update to what’s posted. Write from the office’s official legislative email address. We confirm it with you, then post your own words.';
export const LEGISLATOR_CLAIM_LABEL = 'Request to claim or update';

export function legislatorClaimHeading(titleName: string): string {
  return `Are you ${titleName} or on the office staff?`;
}

/** The roadmap card that replaces the disabled "Claim this profile" card. */
export const CLAIMED_PROFILES_TITLE = 'Claimed profiles';
export const CLAIMED_PROFILES_BODY =
  'Claiming links you to this existing record, so you can manage your biography, write up the bills you’ve worked on, and add your own context. Verified against official legislative records.';

type ContactParams = {
  purpose: 'bill-ad' | 'profile-ad' | 'legislator-profile';
} & ContactRecordIds;

export function billAdContactParams(billId: string): ContactParams {
  return { purpose: 'bill-ad', bill: billId };
}

export function profileAdContactParams(
  kind: 'legislator' | 'candidate',
  id: string,
): ContactParams {
  return kind === 'legislator'
    ? { purpose: 'profile-ad', legislator: id }
    : { purpose: 'profile-ad', candidate: id };
}

export function legislatorClaimContactParams(legislatorId: string): ContactParams {
  return { purpose: 'legislator-profile', legislator: legislatorId };
}

export type BillBandPart = 'support' | 'oppose' | 'request' | 'written';

/**
 * The bill page's paid area, in order. "Request a paid ad" shows on every bill page:
 * right after the support and oppose ads, or in their place when none are running
 * (and while their list loads or if it fails), always before Written positions.
 */
export function billBandParts(ads: BillPolicyAds | null | undefined): BillBandPart[] {
  const parts: BillBandPart[] = [];
  if (ads?.support?.length) parts.push('support');
  if (ads?.oppose?.length) parts.push('oppose');
  parts.push('request');
  if (ads?.written_positions?.length) parts.push('written');
  return parts;
}
