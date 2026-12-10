import { ScrollView, StyleSheet, View } from 'react-native';

import { GoBackLink } from '../../components/GoBackLink';
import { usePageView } from '../../components/policyAds/usePageView';
import { Skeleton } from '../../components/Skeleton';
import { SharePopover } from '../../components/billDetail/SharePopover';
import {
  inAppClick,
  POLICY_AD_CSS,
  AdText,
  PolicyAdPlayer,
  Transcript,
  useShownCount,
} from '../../components/policyAds/PolicyAdPlayer';
import { apiMediaUrl, isNotFoundError } from '../../data/api';
import { countPlacementOnce } from '../../data/policyAds';
import { useEntityReturnPageNames } from '../../hooks/useEntityReturnPageNames';
import { usePlacementRecord } from '../../hooks/usePolicyAds';
import { useResponsive } from '../../hooks/useResponsive';
import {
  isVideoAd,
  placementFacts,
  placementNumberFromSegment,
  placementPageName,
  placementReturn,
  type PlacementRecord,
} from '../../lib/policyAds';
import { PLACEMENT_RECORD_LINE, placementPageMetadata, publicPageUrl } from '../../lib/share';
import { useDocumentTitle } from '../../navigation/documentTitle';
import type { RootScreenProps } from '../../navigation/types';
import { Container, Footer, PageBackground, TopNav } from '../../theme/primitives';
import { theme as t } from '../../theme/tokens';
import { NotFoundScreen } from './NotFoundScreen';

/**
 * `/placements/{number}`: Alethical's own public record of 1 paid placement.
 * Reader guide: docs/product-onboarding/placement-record-guide.md.
 */
export function PlacementRecordScreen({ navigation, route }: RootScreenProps<'PlacementRecord'>) {
  const raw = String(route.params?.number ?? '');
  const number = placementNumberFromSegment(raw);
  usePageView(raw);
  const path = number === null ? null : `/placements/${number}`;
  const query = usePlacementRecord(number);
  const record = query.data;
  const notFound = number === null || isNotFoundError(query.error);
  const { isMobile } = useResponsive();

  useDocumentTitle(path, number === null ? null : placementPageMetadata(String(number)).title);
  useEntityReturnPageNames(
    path,
    path,
    record ? placementPageName(record.placement_number) : null,
    notFound,
  );

  if (notFound) {
    return (
      <NotFoundScreen
        navigation={navigation as never}
        route={{ key: route.key, name: 'NotFound', params: { path: `/placements/${raw}` } }}
      />
    );
  }

  const goTo = (href: string) => {
    if (href === '/') navigation.navigate('Tabs', { screen: 'Home' });
    else if (href.startsWith('/bills/'))
      navigation.navigate('BillDetail', { billId: decodeURIComponent(href.slice(7)) });
    else if (href.startsWith('/legislators/'))
      navigation.navigate('LegislatorProfile', {
        legislatorId: decodeURIComponent(href.slice(13)),
      });
    else if (href.startsWith('/candidates/'))
      navigation.navigate('CandidateProfile', {
        candidateId: decodeURIComponent(href.slice(12)),
      });
  };

  return (
    <PageBackground>
      <ScrollView contentContainerStyle={styles.page}>
        <TopNav onHome={() => navigation.navigate('Tabs', { screen: 'Home' })} />
        <Container style={styles.body}>
          <div className="pa-root pr">
            <style>{POLICY_AD_CSS + RECORD_CSS}</style>
            {record ? (
              <GoBackLink
                href={placementReturn(record).href}
                destinationName={placementReturn(record).name}
                onPress={() => goTo(placementReturn(record).href)}
                mobile={isMobile}
                style={styles.back}
              />
            ) : query.isError ? (
              <GoBackLink
                href="/"
                destinationName="Home"
                onPress={() => goTo('/')}
                mobile={isMobile}
                style={styles.back}
              />
            ) : (
              <View style={styles.backHold} />
            )}
            <div className="pr-head">
              <div className="pr-title">
                <h1 className="pr-h1">Alethical placement record</h1>
                <p className="pr-sub">{PLACEMENT_RECORD_LINE}</p>
              </div>
              {record ? (
                <SharePopover
                  content={{
                    subject: 'record',
                    title: placementPageName(record.placement_number),
                    description: '',
                    url: publicPageUrl(`/placements/${record.placement_number}`),
                  }}
                />
              ) : null}
            </div>
            {record ? (
              <RecordBody record={record} goTo={goTo} />
            ) : query.isError ? (
              <div className="pr-error" role="alert">
                <p>Couldn’t load this placement record right now. Please try again in a moment.</p>
                <button type="button" className="pr-retry" onClick={() => void query.refetch()}>
                  Try again
                </button>
              </div>
            ) : (
              <View accessible accessibilityLabel="Loading placement record" style={styles.loading}>
                {[0, 1, 2, 3, 4, 5].map((row) => (
                  <Skeleton key={row} width={row % 2 ? '58%' : '72%'} height={18} />
                ))}
              </View>
            )}
          </div>
        </Container>
        <Footer
          onContact={() => navigation.navigate('ContactUs')}
          onPrivacy={() => navigation.navigate('Privacy')}
          onTerms={() => navigation.navigate('Terms')}
        />
      </ScrollView>
    </PageBackground>
  );
}

function RecordBody({ record, goTo }: { record: PlacementRecord; goTo: (href: string) => void }) {
  const facts = placementFacts(record);
  return (
    <>
      <dl className="pr-dl">
        {facts.map((fact) => (
          <div key={fact.label} className="pr-row">
            <dt>{fact.label}</dt>
            <dd>
              {fact.href ? (
                <a
                  className="pr-a"
                  href={fact.href}
                  onClick={(event) => inAppClick(event, () => goTo(fact.href!))}
                >
                  {fact.value}
                </a>
              ) : (
                fact.value
              )}
            </dd>
          </div>
        ))}
      </dl>
      {isVideoAd(record.request_type) ? <RecordAd record={record} /> : null}
    </>
  );
}

function RecordAd({ record }: { record: PlacementRecord }) {
  const running = record.state === 'running';
  const shownRef = useShownCount(running ? record.placement_number : null);
  const video = record.ad.video_path ? apiMediaUrl(record.ad.video_path) : null;
  const captions = record.ad.captions_path ? apiMediaUrl(record.ad.captions_path) : null;
  const message = record.ad.message?.trim();
  if (!video && !message) return null;
  return (
    <>
      <h2 className="pr-h2">Ad</h2>
      <div
        ref={shownRef as React.Ref<HTMLDivElement>}
        className={video ? 'pr-ad' : 'pr-ad pr-ad-text'}
      >
        {video ? (
          <>
            <PolicyAdPlayer
              video={video}
              captions={captions}
              captionsFromApi
              subject={{ payer: record.payer_name }}
              radius={12}
              onFirstPlay={
                running ? () => countPlacementOnce(record.placement_number, 'opened') : undefined
              }
            />
            {message ? <Transcript speaker={record.payer_name} text={message} /> : null}
          </>
        ) : (
          <AdText payer={record.payer_name} message={message ?? ''} />
        )}
      </div>
    </>
  );
}

const RECORD_CSS = `
.pr{max-width:880px;padding:40px 0 72px}
.pr-head{margin-top:14px;display:flex;align-items:flex-start;justify-content:space-between;gap:16px}
.pr-title{min-width:0}
.pr-h1{margin:0;font-size:40px;line-height:1.1;font-weight:800;letter-spacing:-0.02em;color:#11150f}
.pr-sub{margin:10px 0 0;font-size:16px;line-height:1.5;color:#4f5651}
.pr-dl{margin:28px 0 0;padding:0;border-bottom:1px solid rgba(17,21,15,0.08)}
.pr-row{padding:15px 0;border-top:1px solid rgba(17,21,15,0.08);display:grid;grid-template-columns:190px minmax(0,1fr);gap:16px;align-items:baseline}
.pr-row dt{font-size:15px;font-weight:600;color:#6f756f}
.pr-row dd{margin:0;font-size:17px;font-weight:600;color:#11150f;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.pr-a{color:#0f7a45;text-decoration:none;border-radius:4px}
@media(hover:hover){.pr-a:hover{text-decoration:underline;text-underline-offset:3px}}
.pr-a:active{color:#0b5e35}
.pr-a:focus-visible{outline:2px solid #7c5cff;outline-offset:2px}
.pr-a:focus:not(:focus-visible){outline:none}
.pr-h2{margin:32px 0 0;font-size:24px;font-weight:800;letter-spacing:-0.01em;color:#11150f}
.pr-ad{margin-top:8px;max-width:560px}
.pr-ad-text{margin-top:12px}
.pr-error{margin-top:28px;display:flex;flex-direction:column;align-items:flex-start;gap:12px}
.pr-error p{margin:0;font-size:17px;line-height:1.5;color:#4f5651}
.pr-retry{min-height:44px;min-width:116px;padding:8px 14px;border:1px solid rgba(17,21,15,0.32);border-radius:10px;background:#ffffff;font:700 14px/1.3 'Libre Franklin',sans-serif;color:#11150f;cursor:pointer}
@media(hover:hover){.pr-retry:hover{background:#eceef1;border-color:#11150f}}
.pr-retry:focus-visible{outline:2px solid #7c5cff;outline-offset:2px}
@media(max-width:1099.98px){.pr{padding-top:32px}.pr-h1{font-size:36px}}
@media(max-width:767.98px){
.pr{padding:32px 0 72px}
.pr-head{flex-direction:column}
.pr-h1{font-size:30px}
.pr-sub{font-size:15px}
.pr-row{padding:14px 0;display:flex;flex-direction:column;gap:3px}
.pr-row dt{font-size:14px}
}
`;

const styles = StyleSheet.create({
  page: { flexGrow: 1, backgroundColor: t.colors.surfaces.base },
  body: { flexGrow: 1 },
  back: { marginBottom: 0, minHeight: 44 },
  backHold: { height: 44 },
  loading: { marginTop: 28, gap: 18 },
});
