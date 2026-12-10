import { useNavigation } from '@react-navigation/native';
import { useCallback, useEffect, useState, type ReactNode } from 'react';

import { apiMediaUrl } from '../../data/api';
import { countPlacementOnce } from '../../data/policyAds';
import { getProfileOwnContent, getProfilePolicyAds } from '../../data/profileContent';
import { isWrittenPosition, recordLinkNumber, type PublicPolicyAd } from '../../lib/policyAds';
import {
  candidateAuthorityLine,
  groupPositions,
  LEGISLATOR_CONTACT_LINE,
  legislatorSourceLine,
  positionDateLine,
  profileAdSubject,
  profileContentDate,
  type ProfileKind,
  type ProfileOwnVideo,
  type ProfilePosition,
} from '../../lib/profileContent';
import { billNumberFromId } from '../../lib/share';
import { routePath } from '../../navigation/links';
import { theme } from '../../theme/tokens';
import { useKeepReaderInPlace } from './keepReaderInPlace';
import {
  ArrowLinkText,
  inAppClick,
  POLICY_AD_CSS,
  AdText,
  PolicyAdPlayer,
  Transcript,
  useShownCount,
} from './PolicyAdPlayer';

/**
 * Read once per visit, never cached: a stopped ad or a removed position must not
 * linger. Plain state rather than the app's query cache, so a profile renders the
 * same with or without it.
 */
function useFreshRead<T>(read: (signal: AbortSignal) => Promise<T>, key: string) {
  const [state, setState] = useState<{
    key: string;
    status: 'loading' | 'ready' | 'error';
    data?: T;
  }>({
    key,
    status: 'loading',
  });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setState({ key, status: 'loading' });
    read(controller.signal).then(
      (data) => !controller.signal.aborted && setState({ key, status: 'ready', data }),
      () => !controller.signal.aborted && setState({ key, status: 'error' }),
    );
    return () => controller.abort();
    // `read` is rebuilt each render; `key` names what it reads.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, attempt]);
  const retry = useCallback(() => setAttempt((value) => value + 1), []);
  const current = state.key === key ? state : { key, status: 'loading' as const, data: undefined };
  return {
    isLoading: current.status === 'loading',
    isError: current.status === 'error',
    data: current.data,
    retry,
  };
}

type Frame = (children: ReactNode) => ReactNode;
/** The longest a returning reader's saved position waits for a slow read. */
const SETTLE_CAP_MS = 2000;
const bare: Frame = (children) => children;

export interface ProfileIdentity {
  kind: ProfileKind;
  id: string;
  /** The name as the profile heading prints it ("Representative Example Member A"). */
  titleName: string;
  /** The shorter form the Play button and transcript use ("Rep. Example Member A"). */
  shortName: string;
}

/**
 * Positions and, on a legislator profile, "Video from {Title Name}". Staff post a
 * legislator's words after confirming them through the official legislative email;
 * a candidate's approved account writes its own. Each section is left out when empty,
 * and nothing is drawn while loading. A reader already scrolled past the place they
 * go in keeps their view when they arrive.
 * Reader guide: docs/product-onboarding/profile-positions-and-ads-guide.md.
 */
export function ProfileOwnSections({
  profile,
  topGap = 0,
  frame = bare,
  onSettled,
}: {
  profile: ProfileIdentity;
  /** Space above the first section, for pages whose column has no gap of its own. */
  topGap?: number;
  /** Wraps the sections in the page's own spacing, only when there is something to show. */
  frame?: Frame;
  /**
   * Called with the profile id once these sections have their final height: the read
   * answered or failed, or {@link SETTLE_CAP_MS} passed. A page that restores a saved
   * reading position waits for this, because the sections sit above its bills list.
   */
  onSettled?: (profileId: string) => void;
}) {
  const query = useFreshRead(
    (signal) => getProfileOwnContent(profile.kind, profile.id, signal),
    `${profile.kind}:${profile.id}`,
  );
  useEffect(() => {
    if (!onSettled) return;
    if (!query.isLoading) {
      onSettled(profile.id);
      return;
    }
    const timer = setTimeout(() => onSettled(profile.id), SETTLE_CAP_MS);
    return () => clearTimeout(timer);
  }, [onSettled, profile.id, query.isLoading]);
  const footer =
    profile.kind === 'legislator'
      ? legislatorSourceLine(profile.titleName)
      : candidateAuthorityLine(profile.titleName);
  const content = query.data;
  const positions = Array.isArray(content?.positions) ? content.positions : [];
  const video = profile.kind === 'legislator' ? (content?.own_video ?? null) : null;
  // Nothing is drawn while loading: a placeholder that later collapses moves the
  // official sections below it, and a reader returning from a bill loses their place.
  const shown = !query.isLoading && (query.isError || positions.length > 0 || Boolean(video));
  const place = useKeepReaderInPlace(shown, query.isLoading);
  return (
    <>
      {shown
        ? frame(
            <div className="pa-root ps-root" style={topGap ? { marginTop: topGap } : undefined}>
              <style>{POLICY_AD_CSS + PROFILE_CSS}</style>
              {query.isError ? (
                <div role="alert" className="ps-error">
                  <span className="ps-error-text">Positions are unavailable</span>
                  <button type="button" className="ps-retry" onClick={query.retry}>
                    Try again
                  </button>
                </div>
              ) : null}
              {positions.length ? (
                <Positions positions={positions} footer={footer} profile={profile} />
              ) : null}
              {video ? <OwnVideo video={video} profile={profile} footer={footer} /> : null}
            </div>,
          )
        : null}
      <span hidden ref={place} />
    </>
  );
}

/** The box ends with 1 footer line: the source line, or the candidate's authority line. */
function Positions({
  positions,
  footer,
  profile,
}: {
  positions: ProfilePosition[];
  footer: string;
  profile: ProfileIdentity;
}) {
  const navigation = useNavigation<any>();
  // Each Report this names its own position by id; the form reads the words itself.
  const reportParams = (position: ProfilePosition) => ({
    purpose: 'report-position' as const,
    [profile.kind]: profile.id,
    position: position.id,
  });
  return (
    <section aria-labelledby="positions" className="ps-box">
      <div className="ps-pad">
        <h2 id="positions" className="ps-h2">
          Positions
        </h2>
        {groupPositions(positions).map((group) => (
          <div key={group.issue} className="ps-group">
            <h3 className="ps-h3">{group.issue}</h3>
            <ul className="ps-list">
              {group.positions.map((position) => {
                const date = positionDateLine(position);
                return (
                  <li key={position.id} className="ps-item">
                    <div className="ps-item-top">
                      {position.bill ? (
                        <a
                          className="ps-bill"
                          href={`/bills/${encodeURIComponent(position.bill.bill_key)}`}
                          onClick={(event) =>
                            inAppClick(event, () =>
                              navigation.navigate('BillDetail', {
                                billId: position.bill!.bill_key,
                              }),
                            )
                          }
                        >
                          {billNumberFromId(position.bill.bill_key)}
                        </a>
                      ) : (
                        <span className="ps-proposal">Proposal, no bill</span>
                      )}
                      {date ? <span className="ps-date">{date}</span> : null}
                    </div>
                    <p className="ps-body">{position.body}</p>
                    <div>
                      <a
                        className="ps-report"
                        href={routePath.contactUs(reportParams(position))}
                        aria-label={`Report this position on ${group.issue.toLowerCase()}`}
                        onClick={(event) =>
                          inAppClick(event, () =>
                            navigation.navigate('ContactUs', reportParams(position)),
                          )
                        }
                      >
                        Report this
                      </a>
                    </div>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </div>
      <div className="ps-foot">
        <p>{footer}</p>
      </div>
    </section>
  );
}

function OwnVideo({
  video,
  profile,
  footer,
}: {
  video: ProfileOwnVideo;
  profile: ProfileIdentity;
  footer: string;
}) {
  const src = apiMediaUrl(video.video_path);
  if (!src) return null;
  const captions = video.captions_path ? apiMediaUrl(video.captions_path) : null;
  const posted = profileContentDate(video.posted_at);
  const transcript = video.transcript?.trim();
  return (
    <section aria-labelledby="own-video" className="ps-box">
      <div className="ps-pad">
        <div className="ps-head">
          <h2 id="own-video" className="ps-h2">
            Video from {profile.titleName}
          </h2>
          {posted ? <span className="ps-date">Posted {posted}</span> : null}
        </div>
        <p className="ps-sub">Their own video, not a paid ad</p>
        <div className="ps-player">
          <PolicyAdPlayer
            video={src}
            captions={captions}
            captionsFromApi
            subject={{ videoFrom: profile.shortName }}
            radius={12}
          />
        </div>
        {transcript ? (
          <div className="ps-player">
            <Transcript speaker={profile.shortName} text={transcript} />
          </div>
        ) : null}
      </div>
      <div className="ps-foot">
        <p>{footer}</p>
      </div>
    </section>
  );
}

/** "Policy ads", last on the profile: paid ads booked on this profile, never on a bill page. */
export function ProfilePolicyAdsSection({
  kind,
  id,
  frame = bare,
}: {
  kind: ProfileKind;
  id: string;
  frame?: Frame;
}) {
  const query = useFreshRead((signal) => getProfilePolicyAds(kind, id, signal), `${kind}:${id}`);
  const list = query.data?.policy_ads;
  const ads = (Array.isArray(list) ? list : []).filter((ad) => !isWrittenPosition(ad));
  const place = useKeepReaderInPlace(ads.length > 0, query.isLoading);
  return (
    <>
      {ads.length
        ? frame(
            <div className="pa-root">
              <style>{POLICY_AD_CSS + PROFILE_CSS}</style>
              <section aria-labelledby="policy-ads" className="ps-ads">
                <h2 id="policy-ads" className="ps-ads-h2">
                  Policy ads
                </h2>
                <div className="ps-ads-grid">
                  {ads.map((ad) => (
                    <ProfileAd key={ad.placement_number} ad={ad} />
                  ))}
                </div>
              </section>
            </div>,
          )
        : null}
      <span hidden ref={place} />
    </>
  );
}

function ProfileAd({ ad }: { ad: PublicPolicyAd }) {
  const navigation = useNavigation<any>();
  const shownRef = useShownCount(ad.placement_number);
  const video = ad.video_path ? apiMediaUrl(ad.video_path) : null;
  const captions = ad.captions_path ? apiMediaUrl(ad.captions_path) : null;
  const number = recordLinkNumber(ad.record_path);
  const subject = profileAdSubject(ad);
  return (
    <article ref={shownRef as React.Ref<HTMLElement>} className="pa-card">
      {video ? (
        <PolicyAdPlayer
          video={video}
          captions={captions}
          captionsFromApi
          subject={{ payer: ad.payer_name }}
          radius={10}
          onFirstPlay={() => countPlacementOnce(ad.placement_number, 'opened')}
        />
      ) : ad.message ? (
        <AdText payer={ad.payer_name} message={ad.message} />
      ) : null}
      <div className="pa-card-body">
        {subject ? (
          <span className="ps-ad-subject">
            {subject.verb}{' '}
            <a
              className="pa-link ps-ad-bill"
              href={subject.href}
              onClick={(event) =>
                inAppClick(event, () =>
                  navigation.navigate('BillDetail', { billId: ad.bill!.bill_key }),
                )
              }
            >
              {subject.identifier}
            </a>
          </span>
        ) : null}
        <span className={subject ? 'pa-paid-label ps-paid-gap' : 'pa-paid-label'}>Paid for by</span>
        <span className="pa-payer">{ad.payer_name}</span>
        {number !== null ? (
          <a
            className="pa-link"
            href={routePath.placement(number)}
            onClick={(event) =>
              inAppClick(event, () =>
                navigation.navigate('PlacementRecord', { number: String(number) }),
              )
            }
          >
            <ArrowLinkText first="Placement" last="record" />
          </a>
        ) : null}
      </div>
    </article>
  );
}

/**
 * On a legislator profile, right after the Positions and video section (or where it
 * would be): how a legislator gets their own positions or video posted. Staff post
 * them by hand; there is no editor. A plain box; only the link inside it acts.
 */
export function LegislatorContactBox({
  legislatorId,
  edgeGap = 0,
  frame = bare,
}: {
  legislatorId: string;
  /**
   * Space added above and below the box on top of the page's own spacing, so the box
   * has the drawn 28px on both sides without changing the page's section spacing.
   */
  edgeGap?: number;
  frame?: Frame;
}) {
  const navigation = useNavigation<any>();
  // The form starts with editable words naming this profile; the address carries only
  // the trusted purpose and the profile's public id.
  const params = { purpose: 'legislator-profile' as const, legislator: legislatorId };
  return frame(
    <div
      className="pa-root"
      style={edgeGap ? { marginTop: edgeGap, marginBottom: edgeGap } : undefined}
    >
      <style>{POLICY_AD_CSS + CONTACT_CSS}</style>
      <div className="pc-box">
        <p className="pc-line">{LEGISLATOR_CONTACT_LINE}</p>
        <div className="pc-link-row">
          <a
            className="pa-link pc-link"
            href={routePath.contactUs(params)}
            onClick={(event) => inAppClick(event, () => navigation.navigate('ContactUs', params))}
          >
            <ArrowLinkText first="Contact" last="us" />
          </a>
        </div>
      </div>
    </div>,
  );
}

// Drawn values (Alethical.com v72, LIVE Legislator profile). The fill and border come
// from the theme and the link is the shared one; the radius, padding, width and text
// colour have no token.
const CONTACT_CSS = `
.pc-box{max-width:720px;box-sizing:border-box;padding:18px 22px 10px;background:${theme.colors.surfaces.base};border:1px solid ${theme.colors.alpha.ink14};border-radius:14px}
.pc-line{margin:0;font-size:17px;line-height:1.55;color:#2c322c;text-wrap:pretty}
.pc-link-row{margin-top:6px}
.pc-box .pc-link{font-size:17px}
@media(max-width:767.98px){.pc-box{padding:16px 17px 8px}.pc-line{font-size:16px}.pc-box .pc-link{font-size:16px}}
`;

const PROFILE_CSS = `
.ps-root{display:flex;flex-direction:column;gap:28px}
.ps-root:empty{display:none}
.ps-box{background:#f1f2f4;border:1px solid rgba(17,21,15,0.1);border-radius:16px}
.ps-pad{padding:22px 24px}
.ps-head{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:4px 16px}
.ps-h2{margin:0;font-size:24px;font-weight:800;letter-spacing:-0.01em;color:#11150f;scroll-margin-top:24px}
.ps-group{margin-top:18px}
.ps-h3{margin:0;font-size:17px;font-weight:800;color:#11150f}
.ps-list{margin:10px 0 0;padding:0;list-style:none;display:flex;flex-direction:column;gap:10px}
.ps-item{background:#ffffff;border:1px solid rgba(17,21,15,0.08);border-radius:12px;padding:14px 16px;display:flex;flex-direction:column;gap:8px}
.ps-item-top{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px 16px}
.ps-proposal{padding:3px 9px;background:#ffffff;border:1px solid rgba(17,21,15,0.14);border-radius:6px;font-size:13px;font-weight:700;color:#4f5651}
.ps-bill{display:inline-flex;align-items:center;min-height:32px;padding:3px 9px;box-sizing:border-box;background:#fbf1e2;border:1px solid #f0d6a8;border-radius:6px;white-space:nowrap;font-size:13px;font-weight:800;letter-spacing:0.02em;color:#8a5512;text-decoration:none;font-variant-numeric:tabular-nums}
@media(hover:hover){.ps-bill:hover{background:#f7e4c4;text-decoration:underline}}
.ps-bill:active{background:#f0d6a8;border-color:#e3c17f;text-decoration:underline}
.ps-bill:focus-visible{outline:2px solid #7c5cff;outline-offset:2px}
.ps-bill:focus:not(:focus-visible){outline:none}
.ps-date{font-size:14.5px;font-weight:600;color:#4f5651;font-variant-numeric:tabular-nums}
.ps-body{margin:0;font-size:16.5px;line-height:1.65;color:#2c322c;text-wrap:pretty;white-space:pre-line;overflow-wrap:anywhere}
.ps-report{display:inline-flex;align-items:center;white-space:nowrap;min-height:44px;font-size:15px;font-weight:700;color:#11150f;text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:3px;border-radius:4px}
@media(hover:hover){.ps-report:hover{text-decoration-thickness:3px}}
.ps-report:active{color:#4b524b}
.ps-report:focus-visible{outline:2px solid #7c5cff;outline-offset:2px}
.ps-report:focus:not(:focus-visible){outline:none}
.ps-foot{padding:10px 17px;border-top:1px solid rgba(17,21,15,0.08)}
.ps-foot p{margin:0;padding:8px 0;font-size:15px;line-height:1.5;color:#4f5651;text-wrap:pretty}
.ps-sub{margin:6px 0 0;font-size:15.5px;line-height:1.5;color:#4f5651}
.ps-player{max-width:560px;margin-top:14px}
.ps-player+.ps-player{margin-top:0}
.ps-error{padding:16px 17px;background:#ffffff;border:1px solid rgba(17,21,15,0.1);border-radius:14px;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px 16px}
.ps-error-text{font-size:16px;font-weight:800;color:#11150f}
.ps-retry{white-space:nowrap;min-height:44px;padding:0 22px;border-radius:12px;font-family:inherit;font-size:16px;font-weight:700;cursor:pointer;background:#ffffff;border:1px solid rgba(17,21,15,0.2);color:#11150f}
@media(hover:hover){.ps-retry:hover{background:#f7f8fa;border-color:rgba(17,21,15,0.3)}}
.ps-retry:active{background:#eceff1}
.ps-retry:focus-visible{outline:2px solid #7c5cff;outline-offset:2px}
.ps-ads{margin-top:48px}
.ps-ads-h2{margin:0;font-size:26px;font-weight:800;letter-spacing:-0.01em;color:#11150f;scroll-margin-top:24px}
.ps-ads-grid{margin-top:16px;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px;align-items:start}
.ps-ad-subject{font-size:15px;line-height:1.45;color:#2c322c;display:inline-flex;flex-wrap:wrap;align-items:center;gap:0 5px}
.ps-ad-bill{min-height:32px}
.ps-paid-gap{margin-top:8px}
@media(max-width:1099.98px){.ps-ads-grid{gap:16px}}
@media(max-width:767.98px){
.ps-pad{padding:18px 17px}
.ps-h2{font-size:22px}
.ps-body{font-size:16px}
.ps-ads{margin-top:40px}
.ps-ads-h2{font-size:24px}
.ps-ads-grid{grid-template-columns:minmax(0,1fr);gap:16px}
}
`;
