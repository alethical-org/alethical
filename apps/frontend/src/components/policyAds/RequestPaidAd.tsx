import { useNavigation } from '@react-navigation/native';
import type { ReactNode } from 'react';

import {
  BILL_AD_REQUEST_LINE,
  LEGISLATOR_AD_REQUEST_LINE,
  LEGISLATOR_CLAIM_BODY,
  LEGISLATOR_CLAIM_LABEL,
  REQUEST_PAID_AD_LABEL,
  legislatorClaimContactParams,
  legislatorClaimHeading,
  profileAdContactParams,
} from '../../lib/paidAdRequests';
import type { ContactRecordIds } from '../../lib/contactPurposes';
import { routePath } from '../../navigation/links';
import { rememberReturnPageName } from '../../navigation/returnDestination';
import { ArrowLinkText, inAppClick, POLICY_AD_CSS } from './PolicyAdPlayer';

type ContactParams = {
  purpose: 'bill-ad' | 'profile-ad' | 'legislator-profile';
} & ContactRecordIds;

/**
 * A link into the Contact us form with editable words for 1 purpose. The address
 * carries only the trusted purpose and the record's public id. Before leaving, the
 * page records its own name, so the form's Back link can name it and return there.
 */
function useContactAction(params: ContactParams, returnName: string) {
  const navigation = useNavigation<any>();
  const href = routePath.contactUs(params);
  const onClick = (event: React.MouseEvent<HTMLAnchorElement>) => {
    if (typeof window !== 'undefined') {
      rememberReturnPageName(window.location.pathname + window.location.search, returnName);
    }
    inAppClick(event, () => navigation.navigate('ContactUs', params));
  };
  return { href, onClick };
}

function RequestLink({ params, returnName }: { params: ContactParams; returnName: string }) {
  const action = useContactAction(params, returnName);
  return (
    <a className="pa-link rq-link" href={action.href} onClick={action.onClick}>
      <ArrowLinkText first="Request a paid" last="ad" />
    </a>
  );
}

/**
 * The tinted "Request a paid ad" box. On a bill page it follows the support and oppose
 * ads (or takes their place) and sits in 1 row on a computer; on a candidate profile it
 * follows Policy ads (or takes their place) above the claim area.
 * Reader guides: docs/product-onboarding/bill-page-policy-ads-guide.md and
 * docs/product-onboarding/profile-positions-and-ads-guide.md.
 */
export function AdRequestBox({
  line,
  params,
  returnName,
  layout,
  plain = false,
}: {
  line: string;
  params: ContactParams;
  /** The page's own name, as the form's Back link prints it ("HF 5162", "Naomi Brekke"). */
  returnName: string;
  layout: 'bill' | 'profile';
  /** Gray, not green: the page of someone who has left carries no tint of office. */
  plain?: boolean;
}) {
  return (
    <aside
      aria-label={REQUEST_PAID_AD_LABEL}
      className={`pa-root rq-box ${layout === 'bill' ? 'rq-bill' : 'rq-profile'}${plain ? ' rq-plain' : ''}`}
      data-paid-ad-request="1"
    >
      <style>{POLICY_AD_CSS + REQUEST_CSS}</style>
      <p className="rq-line">{line}</p>
      <div className="rq-link-row">
        <RequestLink params={params} returnName={returnName} />
      </div>
    </aside>
  );
}

/**
 * The legislator profile's 1 light card, in place of the old Contact us box: the office
 * asks to claim or update the profile, and anyone may request a paid ad.
 */
export function LegislatorClaimCard({
  legislatorId,
  titleName,
  holdsSeat,
  frame = (node) => node,
}: {
  legislatorId: string;
  /** "Rep. Patty Acomb", as the profile's heading prints the name. */
  titleName: string;
  holdsSeat: boolean;
  frame?: (node: ReactNode) => ReactNode;
}) {
  const headingId = `claim-${legislatorId}`;
  const claim = useContactAction(legislatorClaimContactParams(legislatorId), titleName);
  if (!holdsSeat) {
    return frame(
      <AdRequestBox
        line={BILL_AD_REQUEST_LINE}
        params={profileAdContactParams('legislator', legislatorId)}
        returnName={titleName}
        layout="profile"
        plain
      />,
    );
  }
  return frame(
    <section aria-labelledby={headingId} className="pa-root rq-card" data-legislator-claim="1">
      <style>{POLICY_AD_CSS + REQUEST_CSS}</style>
      <h2 id={headingId} className="rq-h2">
        {legislatorClaimHeading(titleName)}
      </h2>
      <p className="rq-body">{LEGISLATOR_CLAIM_BODY}</p>
      <a className="rq-button" href={claim.href} onClick={claim.onClick}>
        {LEGISLATOR_CLAIM_LABEL}
      </a>
      <div className="rq-divider">
        <p className="rq-line">{LEGISLATOR_AD_REQUEST_LINE}</p>
        <div className="rq-link-row">
          <RequestLink
            params={profileAdContactParams('legislator', legislatorId)}
            returnName={titleName}
          />
        </div>
      </div>
    </section>,
  );
}

// Drawn values (Alethical.com v77: LIVE Bill profile, Candidates profile and LIVE
// Legislator profile, Proposal 02).
const REQUEST_CSS = `
.rq-box{box-sizing:border-box;background:#eef6f1;border:1px solid #d5e9dc;border-radius:16px;padding:18px 22px 8px}
.rq-plain{background:#f7f8fa;border-color:rgba(17,21,15,0.1)}
.rq-line{margin:0;font-size:16px;line-height:1.55;color:#4f5651;text-wrap:pretty}
.rq-link-row{margin-top:4px}
.rq-link{font-size:16px;border-radius:3px}
.rq-link:focus-visible{outline-offset:2px}
@media(min-width:1100px){
.rq-bill{display:flex;align-items:center;justify-content:space-between;gap:32px;padding:14px 22px}
.rq-bill .rq-line{line-height:1.5}
.rq-bill .rq-link-row{margin-top:0;flex:none}
}
@media(max-width:767.98px){
.rq-box{padding:16px 18px 6px}
.rq-line{font-size:15px}
.rq-link{font-size:15px}
}
.rq-card{box-sizing:border-box;background:#eef6f1;border:1px solid #d5e9dc;border-radius:16px;padding:32px 34px}
.rq-h2{margin:0;font-size:24px;line-height:1.25;font-weight:800;letter-spacing:-0.01em;color:#11150f;text-wrap:balance}
.rq-body{margin:12px 0 0;font-size:18px;line-height:1.55;color:#4f5651;text-wrap:pretty}
.rq-button{margin-top:20px;display:inline-flex;align-items:center;justify-content:center;min-height:48px;box-sizing:border-box;padding:12px 22px;background:#ffffff;border:1px solid rgba(17,21,15,0.22);border-radius:12px;font-size:17px;font-weight:700;line-height:1.3;color:#11150f;text-decoration:none;text-align:center}
@media(hover:hover){.rq-button:hover{background:#f7f8fa;border-color:rgba(17,21,15,0.4)}}
.rq-button:active{background:#e4e7e5}
.rq-button:focus-visible{outline:2px solid #7c5cff;outline-offset:2px}
.rq-button:focus:not(:focus-visible){outline:none}
.rq-divider{margin-top:24px;padding-top:16px;border-top:1px solid rgba(17,21,15,0.1)}
@media(max-width:1099.98px){
.rq-card{padding:28px 30px}
.rq-h2{font-size:23px}
.rq-body{font-size:17px}
}
@media(max-width:767.98px){
.rq-card{padding:22px 20px}
.rq-h2{font-size:21px}
.rq-body{font-size:16px}
.rq-button{font-size:16px}
}
`;
