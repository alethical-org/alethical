import { useEntityReturnPageNames } from '../hooks/useEntityReturnPageNames';
import { CandidateClaimPanel } from '../components/candidates/CandidateClaimPanel';
import { lazy, Suspense, useEffect, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { CandidateProfileContent } from '../components/candidates/CandidateProfileContent';
import { GoBackLink } from '../components/GoBackLink';
import { usePageView } from '../components/policyAds/usePageView';
import {
  CandidateButton,
  CandidateNotice,
  candidateText,
  CANDIDATE_PAGE_MAX_WIDTH,
} from '../components/candidates/CandidateControls';
import type { CandidateProfileRecord } from '../components/candidates/types';
import { isNotFoundError } from '../data/api';
import { candidateFlow, getCandidateProfile } from '../data/candidates';
import { candidatePreviewEnabled } from '../lib/candidateLookupAvailability';
import { useResponsive } from '../hooks/useResponsive';
import { useDocumentTitle } from '../navigation/documentTitle';
import type { RootScreenProps } from '../navigation/types';
import { Footer, PageBackground, TopNav } from '../theme/primitives';
import { NotFoundScreen } from './redesign/NotFoundScreen';
import {
  ProfileOwnSections,
  ProfilePolicyAdsSection,
} from '../components/policyAds/ProfileSections';
import { AdRequestBox } from '../components/policyAds/RequestPaidAd';
import { CANDIDATE_AD_REQUEST_LINE, profileAdContactParams } from '../lib/paidAdRequests';

const Preview = __DEV__
  ? lazy(() =>
      import('./CandidatePreviewScreens').then((m) => ({ default: m.CandidateProfileScreen })),
    )
  : null;
type ProfileState =
  | { id: string; kind: 'loading' | 'error' | 'not-found' }
  | { id: string; kind: 'ready'; record: CandidateProfileRecord };

export function CandidateProfileScreen(props: RootScreenProps<'CandidateProfile'>) {
  const { isMobile } = useResponsive();
  const { navigation, route } = props;
  const id = route.params.candidateId;
  usePageView(id);
  const fromSearch = Boolean(
    candidateFlow
      .getState()
      .displayed?.results.races.some((race) =>
        race.entries.some((entry) =>
          entry.kind === 'candidate'
            ? entry.candidate.id === id
            : entry.id === id || entry.members.some((member) => member.id === id),
        ),
      ),
  );
  const returnToCandidates = () => {
    if (!fromSearch) candidateFlow.clear();
    navigation.navigate('Candidates');
  };
  const illustrative = candidatePreviewEnabled() && /^preview-/.test(id);
  const [state, setState] = useState<ProfileState>({ id, kind: 'loading' });
  const [retry, setRetry] = useState(0);
  const current = state.id === id ? state : { id, kind: 'loading' as const };
  useEntityReturnPageNames(
    `/candidates/${id}`,
    current.kind === 'ready' ? `/candidates/${current.record.candidate.id}` : null,
    current.kind === 'ready' ? `${current.record.candidate.name}’s candidate profile` : null,
    current.kind === 'not-found',
  );
  useEffect(() => {
    if (illustrative) return;
    const controller = new AbortController();
    setState({ id, kind: 'loading' });
    void getCandidateProfile(id, controller.signal).then(
      (record) => {
        if (!controller.signal.aborted) setState({ id, kind: 'ready', record });
      },
      (error: unknown) => {
        if (!controller.signal.aborted)
          setState({ id, kind: isNotFoundError(error) ? 'not-found' : 'error' });
      },
    );
    return () => controller.abort();
  }, [id, retry, illustrative]);
  useDocumentTitle(
    `/candidates/${id}`,
    current.kind === 'ready'
      ? `${current.record.candidate.name} | Alethical`
      : 'Candidate record | Alethical',
  );
  if (illustrative && Preview)
    return (
      <Suspense fallback={<Text accessibilityLiveRegion="polite">Loading preview…</Text>}>
        <Preview {...props} />
      </Suspense>
    );
  if (current.kind === 'not-found')
    return (
      <NotFoundScreen
        navigation={navigation as never}
        route={{ params: { path: `/candidates/${id}` } } as never}
      />
    );
  return (
    <PageBackground candidateSurface>
      <ScrollView contentContainerStyle={{ flexGrow: 1 }}>
        <TopNav candidateSurface onHome={() => navigation.navigate('Tabs', { screen: 'Home' })} />
        {current.kind === 'ready' ? (
          <CandidateProfileContent
            record={current.record}
            onBack={returnToCandidates}
            onOpenLegislator={(slug) =>
              navigation.navigate('LegislatorProfile', { legislatorId: slug })
            }
            onOpenPerson={(personId) =>
              navigation.navigate('PersonOverview', { personId, fromCandidateId: id })
            }
            onOpenProfile={(candidateId) =>
              navigation.navigate('CandidateProfile', { candidateId })
            }
          >
            <CandidateClaimPanel
              record={current.record}
              onClaim={() => navigation.navigate('CandidateClaim', { candidateId: id })}
              onManage={() => navigation.navigate('CandidateManage', { candidateId: id })}
              onAdmin={() =>
                navigation.navigate('AdminCandidateClaims', {
                  candidateId: id,
                  fromProfile: true,
                })
              }
            >
              <ProfileOwnSections
                topGap={28}
                profile={{
                  kind: 'candidate',
                  id: current.record.candidate.id,
                  titleName: current.record.candidate.name,
                  shortName: current.record.candidate.name,
                }}
              />
              <ProfilePolicyAdsSection kind="candidate" id={current.record.candidate.id} />
              {/* After Policy ads, or in their place, above the claim area. */}
              <div className="rq-candidate-wrap">
                <style>{CANDIDATE_REQUEST_CSS}</style>
                <AdRequestBox
                  layout="profile"
                  line={CANDIDATE_AD_REQUEST_LINE}
                  params={profileAdContactParams('candidate', current.record.candidate.id)}
                  returnName={current.record.candidate.name}
                />
              </div>
            </CandidateClaimPanel>
          </CandidateProfileContent>
        ) : (
          <View
            style={{
              padding: 32,
              maxWidth: CANDIDATE_PAGE_MAX_WIDTH,
              width: '100%',
              alignSelf: 'center',
              flex: 1,
            }}
          >
            <GoBackLink
              destinationName="Find candidates"
              href="/candidates"
              onPress={returnToCandidates}
              mobile={isMobile}
              pressedColor="#000000"
              style={{ minHeight: 44, marginBottom: 0 }}
            />
            {current.kind === 'error' ? (
              <CandidateNotice error>
                <Text style={candidateText.strong}>Candidate record is unavailable</Text>
                <CandidateButton
                  label="Try again"
                  kind="outline"
                  onPress={() => setRetry((value) => value + 1)}
                />
              </CandidateNotice>
            ) : (
              <Text accessibilityLiveRegion="polite" style={candidateText.body}>
                Loading candidate record…
              </Text>
            )}
          </View>
        )}
        <Footer
          candidateSurface
          onContact={() => navigation.navigate('ContactUs')}
          onPrivacy={() => navigation.navigate('Privacy')}
          onTerms={() => navigation.navigate('Terms')}
        />
      </ScrollView>
    </PageBackground>
  );
}

// Drawn: 36px under the record when no ads run, 28px under Policy ads.
const CANDIDATE_REQUEST_CSS = `
.rq-candidate-wrap{margin-top:36px}
.pa-root:has(>.ps-ads)~.rq-candidate-wrap{margin-top:28px}
`;
