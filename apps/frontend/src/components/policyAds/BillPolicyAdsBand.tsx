import { useNavigation } from '@react-navigation/native';
import { useEffect, useRef } from 'react';

import { apiMediaUrl } from '../../data/api';
import { countPlacementOnce } from '../../data/policyAds';
import { useBillPolicyAds } from '../../hooks/usePolicyAds';
import { routePath } from '../../navigation/links';
import {
  alethicalExplainers,
  bylineParts,
  recordLinkNumber,
  policyAdSections,
  separateWrittenPositions,
  type AlethicalExplainer,
  type PublicPolicyAd,
} from '../../lib/policyAds';
import {
  ArrowLinkText,
  inAppClick,
  POLICY_AD_CSS,
  AdText,
  PolicyAdPlayer,
  Transcript,
  useShownCount,
} from './PolicyAdPlayer';
import { useSectionLanding } from './useSectionLanding';

/**
 * The bill page's full-width band below the Summary view: Alethical's own
 * explainers (HF 5162 only), then running paid ads that support or oppose the
 * bill, then written positions. Each section is left out when it has nothing;
 * the paid sections are absent while their list loads or if it fails, and a
 * return to the bill keeps their space while they load (useHoldPlace).
 * Reader guide: docs/product-onboarding/bill-page-policy-ads-guide.md.
 */
export function BillPolicyAdsBand({
  billId,
  column,
}: {
  billId: string;
  /**
   * The phone and tablet bill page lays every section out in 1 centred column
   * with grey gaps between white panels; the band joins that rhythm there.
   */
  column?: { maxWidth: number; padding: number; gap: number };
}) {
  const adsQuery = useBillPolicyAds(billId);
  const ads = separateWrittenPositions(adsQuery.data);
  const sections = policyAdSections(billId, ads);
  useSectionLanding(BAND_SECTION_IDS, adsQuery.isSuccess && Boolean(ads));
  const place = useHoldPlace(billId, !adsQuery.isSuccess && !adsQuery.isError);
  if (!sections.length && place.height === null) return null;
  const explainers = alethicalExplainers(billId);

  return (
    <div
      ref={place.ref}
      className="pa-root pa-band"
      data-policy-ads-band="1"
      style={{
        ...(column ? { marginTop: column.gap, borderTop: 'none' } : null),
        ...(place.height === null ? null : { minHeight: place.height, boxSizing: 'border-box' }),
      }}
    >
      <style>{POLICY_AD_CSS + BAND_CSS}</style>
      <div
        className="pa-band-container"
        style={
          column
            ? { maxWidth: column.maxWidth, margin: '0 auto', padding: `0 ${column.padding}px` }
            : undefined
        }
      >
        <div className="pa-band-inner">
          {explainers ? (
            <section aria-labelledby="two-things-to-consider">
              <h2 id="two-things-to-consider" className="pa-h2">
                Two things to consider
              </h2>
              <div className="pa-grid2">
                {explainers.items.map((item) => (
                  <Explainer key={item.key} item={item} source={explainers.source} />
                ))}
              </div>
            </section>
          ) : null}
          {ads && (ads.support.length || ads.oppose.length) ? (
            <div className="pa-paid-row">
              {ads.support.length ? (
                <PaidSection
                  id="ads-support"
                  title="Ads that support this bill"
                  ads={ads.support}
                />
              ) : null}
              {ads.oppose.length ? (
                <PaidSection id="ads-oppose" title="Ads that oppose this bill" ads={ads.oppose} />
              ) : null}
            </div>
          ) : null}
          {ads?.written_positions.length ? (
            <section id={WRITTEN_POSITIONS_ID} aria-labelledby="written-positions-heading">
              <h2 id="written-positions-heading" className="pa-h2">
                Written positions
              </h2>
              <div className="pa-written-list">
                {ads.written_positions.map((ad) => (
                  <WrittenPosition key={ad.placement_number} ad={ad} />
                ))}
              </div>
            </section>
          ) : null}
        </div>
      </div>
    </div>
  );
}

/** The band's last drawn height for each bill, and the window width it had then. */
const lastPlace = new Map<string, { width: number; height: number }>();

/**
 * Back to a bill draws its page again and reads a fresh ad list, so the paid ads and
 * written positions are absent until it answers. While they load, the band keeps the
 * height it last had at this window width: the explainers, the bill's actions below
 * and a reading position restored on Back stay where they were. A first visit has no
 * height to keep and grows when the list arrives.
 */
function useHoldPlace(billId: string, waiting: boolean) {
  const ref = useRef<HTMLDivElement>(null);
  const width = typeof window === 'undefined' ? 0 : window.innerWidth;
  const last = lastPlace.get(billId);
  const height = waiting && last?.width === width ? last.height : null;
  useEffect(() => {
    const node = ref.current;
    if (waiting) return;
    // Nothing drawn this time: the next visit has no space to keep either.
    if (!node) lastPlace.delete(billId);
    if (!node || typeof ResizeObserver === 'undefined') return;
    const remember = () => {
      // A page left drawn underneath another one measures 0; keep its last height.
      if (node.offsetHeight > 0) {
        lastPlace.set(billId, { width: window.innerWidth, height: node.offsetHeight });
      }
    };
    remember();
    const observer = new ResizeObserver(remember);
    observer.observe(node);
    return () => observer.disconnect();
  }, [billId, waiting]);
  return { ref, height };
}

function Explainer({ item, source }: { item: AlethicalExplainer; source: string }) {
  const headingId = `explainer-${item.key}`;
  return (
    <article aria-labelledby={headingId} className="pa-explainer">
      <PolicyAdPlayer
        video={item.video}
        poster={item.poster}
        captions={item.captions}
        subject={{ title: item.title }}
        radius={14}
      />
      <h3 id={headingId} className="pa-h3">
        {item.title}
      </h3>
      <span className="pa-sponsor">Sponsored by Alethical</span>
      <div className="pa-links">
        <Transcript speaker={item.speaker} text={item.transcript} />
        <a className="pa-link" href={source} target="_blank" rel="noopener noreferrer">
          <ArrowLinkText first="Official bill" last="page" />
        </a>
      </div>
    </article>
  );
}

function PaidSection({ id, title, ads }: { id: string; title: string; ads: PublicPolicyAd[] }) {
  return (
    <section aria-labelledby={id} className="pa-paid-section">
      <h2 id={id} className="pa-h2">
        {title}
      </h2>
      <div className="pa-paid-list">
        {ads.map((ad) => (
          <PaidAd key={ad.placement_number} ad={ad} />
        ))}
      </div>
    </section>
  );
}

function PaidAd({ ad }: { ad: PublicPolicyAd }) {
  const navigation = useNavigation<any>();
  const shownRef = useShownCount(ad.placement_number);
  const video = ad.video_path ? apiMediaUrl(ad.video_path) : null;
  const captions = ad.captions_path ? apiMediaUrl(ad.captions_path) : null;
  const number = recordLinkNumber(ad.record_path);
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
        <span className="pa-paid-label">Paid for by</span>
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

function WrittenPosition({ ad }: { ad: PublicPolicyAd }) {
  const byline = bylineParts(ad.author);
  return (
    <article className="pa-written">
      {ad.position ? (
        <span className="pa-pill">{ad.position === 'support' ? 'Supports' : 'Opposes'}</span>
      ) : null}
      {ad.message ? <p className="pa-message">{ad.message}</p> : null}
      {byline ? (
        <span className="pa-byline">
          By <span className="pa-byname">{byline.name}</span>
          {byline.organization ? `, ${byline.organization}` : null}
        </span>
      ) : null}
    </article>
  );
}

/** Alethical.AI's admin links to /bills/{bill_id}#written-positions. */
export const WRITTEN_POSITIONS_ID = 'written-positions';
/** Every section an address can land on, by its # name. */
export const BAND_SECTION_IDS = ['ads-support', 'ads-oppose', WRITTEN_POSITIONS_ID] as const;

const BAND_CSS = `
.pa-band{background:#ffffff;border-top:1px solid rgba(17,21,15,0.06);padding:56px 0 72px}
.pa-band-container{box-sizing:border-box;width:100%;padding:0 56px}
@media(max-width:767.98px){.pa-band-container{padding:0 24px}}
.pa-band-inner{display:flex;flex-direction:column;gap:56px}
.pa-h2{margin:0;font-size:26px;line-height:1.2;font-weight:800;letter-spacing:-0.01em;color:#11150f;scroll-margin-top:24px}
.pa-grid2{margin-top:16px;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:28px 24px}
.pa-explainer{min-width:0;display:flex;flex-direction:column}
.pa-h3{margin:14px 0 0;font-size:20px;line-height:1.25;font-weight:800;letter-spacing:-0.01em;color:#11150f}
.pa-sponsor{margin-top:4px;font-size:15.5px;color:#4f5651}
.pa-links{margin-top:6px;display:flex;flex-wrap:wrap;align-items:center;gap:0 32px}
.pa-paid-row{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px;align-items:start}
.pa-paid-section{min-width:0}
.pa-paid-list{margin-top:16px;display:grid;grid-template-columns:minmax(0,1fr);gap:16px}
.pa-written-list{margin-top:16px;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
@media(max-width:1099.98px){
.pa-band{padding:44px 0 32px}
.pa-band-inner{gap:44px}
.pa-h2{scroll-margin-top:140px}
.pa-grid2{gap:28px 16px}
.pa-paid-row{display:flex;flex-direction:column;align-items:stretch;gap:44px}
.pa-paid-list{grid-template-columns:repeat(2,minmax(0,1fr))}
}
@media(max-width:767.98px){
.pa-band{padding:40px 0 32px}
.pa-band-inner{gap:40px}
.pa-h2{font-size:24px}
.pa-grid2,.pa-paid-list,.pa-written-list{grid-template-columns:minmax(0,1fr)}
.pa-paid-row{gap:40px}
.pa-h3{font-size:19px}
.pa-sponsor{font-size:15px}
}
`;
