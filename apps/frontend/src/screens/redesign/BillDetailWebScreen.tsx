import { BILL_VOTES_UNAVAILABLE } from '../../lib/billRecordReads';
import { useEntityReturnPageNames } from '../../hooks/useEntityReturnPageNames';
import { useEffect, useRef, useState } from 'react';
import { Linking, Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import { useNavigation, useRoute } from '@react-navigation/native';

import { theme as t } from '../../theme/tokens';
import { IaItem, MenuKey } from '../../navigation/ia';
import { useAuth } from '../../providers/AuthProvider';
import { useResponsive } from '../../hooks/useResponsive';
import { useBill, usePrefetchBillVotes } from '../../hooks/useAppQueries';
import { useBillTracking } from '../../hooks/useBillTracking';
import { bienniumEyebrow, chiefAuthor, pulledLabel } from '../../lib/billDetail';
import { isHotIssueBill } from '../../lib/hotIssues';
import { SearchPageShell } from '../../components/search/searchPieces';
import { ReturnToast } from '../../components/search/ReturnToast';
import { shouldAnnounceTrack, trackReturnAction } from '../../lib/trackReturn';
import { BillHeader, DetailTab } from '../../components/billDetail/BillHeader';
import { SummaryTab } from '../../components/billDetail/SummaryTab';
import { ActionsTab } from '../../components/billDetail/ActionsTab';
import { VotesTab } from '../../components/billDetail/VotesTab';
import { VersionsTab } from '../../components/billDetail/VersionsTab';
import { FullTextTab } from '../../components/billDetail/FullTextTab';
import { useHover, useUnavailableControl } from '../../components/billDetail/interactions';
import { BillNotFound } from '../../components/billDetail/BillNotFound';
import { isNotFoundError } from '../../data/api';
import { Skeleton, useOneScreenTall } from '../../components/Skeleton';
import { GoBackLink } from '../../components/GoBackLink';
import { BillPolicyAdsBand } from '../../components/policyAds/BillPolicyAdsBand';
import { alethicalExplainers } from '../../lib/policyAds';
import { BillExplainers } from '../../components/policyAds/BillExplainers';
import { routePath } from '../../navigation/links';
import { billDetailHeading } from '../../lib/billHeadline';
import { billDescriptionLines } from '../../lib/billSummaryText';
import { billPageMetadata, buildBillShareContent, publicPageUrl } from '../../lib/share';
import { useDocumentTitle } from '../../navigation/documentTitle';
import {
  billDetailNeedsVotes,
  billDetailVotePrefetchIsUseful,
} from '../../lib/billDetailRequestMode';

const isWeb = Platform.OS === 'web';
const TABS: DetailTab[] = ['summary', 'actions', 'votes', 'text', 'versions'];
// Links shared before the Bill Text tab was renamed carry ?tab=fulltext; keep
// resolving them to the same tab so every already-shared URL still lands
// (grounded-answers rule 5 — a linked location must stay reachable).
const LEGACY_TAB_PARAMS: Record<string, DetailTab> = { fulltext: 'text' };

// Web Bill Detail (design_handoff_bill_profile_web). Tabbed two-column layout —
// plain-language summary first, official record deeper in. Tab lives in the URL
// (?tab=votes) so every view is shareable/reload-safe (grounded-answers rule 5).
export function BillDetailWebScreen() {
  const navigation = useNavigation<any>();
  const route = useRoute<any>();
  const { isSignedIn } = useAuth();
  const { isDesktop } = useResponsive();
  const oneScreenTall = useOneScreenTall();

  const billId = String(route.params?.billId ?? '');
  const tabParam = route.params?.tab;
  const activeTab: DetailTab = TABS.includes(tabParam)
    ? tabParam
    : (LEGACY_TAB_PARAMS[tabParam] ?? 'summary');

  const [openMenu, setOpenMenu] = useState<MenuKey | null>(null);
  // Section a citation chip asked to jump to; consumed by the Bill Text tab
  // after it mounts (inactive tabs are unmounted on web).
  const [pendingAnchor, setPendingAnchor] = useState<string | null>(null);

  const billQuery = useBill(billId, {
    includeVotes: billDetailNeedsVotes(true, activeTab),
  });
  const bill = billQuery.data;
  useEntityReturnPageNames(
    billId ? `/bills/${billId}` : null,
    bill ? `/bills/${bill.id}` : null,
    bill?.identifier,
    isNotFoundError(billQuery.error),
  );
  // The server already put this bill's number and year in the tab (api/page.ts).
  // Hand over the fuller title once the short title arrives, from the same
  // builder the server used so the two cannot disagree (#1325).
  useDocumentTitle(
    billId ? `/bills/${billId}` : null,
    bill
      ? billPageMetadata({ billId: bill.id, shortTitle: bill.aiAnalysis?.shortTitle }).title
      : null,
  );
  const prefetchBillVotes = usePrefetchBillVotes();

  const { trackedIds, isTracked, toggleTrack, trackedLoading } = useBillTracking();
  const tracked = bill ? isTracked(bill.id) : false;
  const onTrack = () => {
    if (bill) toggleTrack(bill.id, bill.identifier);
  };

  // Intent-preserving track: a signed-out user who tapped Track returns here with
  // ?track=1. Once signed in and the tracked list has loaded, complete the track
  // (unless already tracked) and clear the param so a refresh doesn't repeat it.
  const autoTrackFired = useRef(false);
  const [justTracked, setJustTracked] = useState<string | null>(null);
  useEffect(() => {
    const action = trackReturnAction({
      requestedOnReturn: Boolean(route.params?.track),
      signedIn: isSignedIn,
      billLoaded: Boolean(bill),
      trackedListLoading: trackedLoading,
      alreadyTracked: Boolean(bill && trackedIds.has(bill.id)),
      alreadyFired: autoTrackFired.current,
    });
    if (action === 'wait' || !bill) return;
    if (action === 'track') {
      autoTrackFired.current = true;
      // The message waits for the server to confirm the save. Announcing on the
      // attempt would claim a bill was tracked when the request had failed.
      toggleTrack(
        bill.id,
        bill.identifier,
        shouldAnnounceTrack(action) ? () => setJustTracked(bill.identifier) : undefined,
      );
    }
    navigation.setParams({ track: undefined });
  }, [route.params?.track, isSignedIn, bill, trackedLoading, trackedIds, toggleTrack, navigation]);

  const selectTab = (tab: DetailTab) => {
    navigation.setParams({ tab: tab === 'summary' ? undefined : tab });
  };
  const prefetchVotes = (tab: DetailTab) => {
    if (bill && billDetailVotePrefetchIsUseful(tab)) {
      prefetchBillVotes(bill.id);
    }
  };

  const openUrl = (url: string) => {
    if (isWeb && typeof window !== 'undefined') window.open(url, '_blank', 'noopener');
    else Linking.openURL(url).catch(() => {});
  };
  const openLegislator = (legislatorId: string) => {
    navigation.navigate('LegislatorProfile', { legislatorId });
  };
  const openBill = (nextBillId: string) => {
    navigation.push('BillDetail', { billId: nextBillId });
  };
  const askAboutBill = (question: string, suggestionIndex?: number) => {
    navigation.navigate('Ask', {
      q: question || undefined,
      billId: bill?.id ?? billId,
      suggestionIndex,
    });
  };

  const handleNavigate = (item: IaItem) => {
    switch (item.id) {
      case 'search-bills':
        navigation.navigate('Bills');
        return;
      case 'search-legislators':
        navigation.navigate('Legislators');
        return;
      case 'search-find-my-legislator':
        navigation.navigate('FindMyLegislator');
        return;
      case 'track-bills':
        navigation.navigate('Tracked');
        return;
      default:
        return;
    }
  };

  const goToBillList = () => navigation.navigate('Bills');

  const shell = (
    children: React.ReactNode,
    hero: React.ReactNode,
    afterContent?: React.ReactNode,
  ) => (
    <SearchPageShell
      // Pinned outside the scroll, so the confirmation stays put while the page
      // moves under it. Only ever set by a return from sign-in (#1015).
      overlay={
        <ReturnToast
          visible={Boolean(justTracked)}
          billCode={justTracked ?? ''}
          onDismiss={() => setJustTracked(null)}
        />
      }
      openMenu={openMenu}
      onOpenMenuChange={setOpenMenu}
      onNavigate={handleNavigate}
      onHome={() => navigation.navigate('Tabs', { screen: 'Home' })}
      onPrivacy={() => navigation.navigate('Privacy')}
      onTerms={() => navigation.navigate('Terms')}
      hero={hero}
      // The hero ends in the tab bar's rule, so the white panel's own 40px top
      // padding is the whole gap below it — one source for that space, matching
      // the design's 40px panel padding (design_handoff_bill_profile_web).
      heroEndsWithRule
      afterContent={afterContent}
    >
      {/* Every state of this page holds a screenful, so the footer below it
          starts under the fold and nothing a reader can see moves when the
          record lands or the load fails (useOneScreenTall in
          components/Skeleton.tsx). */}
      <View style={oneScreenTall}>{children}</View>
    </SearchPageShell>
  );

  if (billQuery.isLoading && !bill) {
    return shell(<BillBodySkeleton isDesktop={isDesktop} />, <BillHeroSkeleton />);
  }

  // A bill that does not exist is a permanent answer, not a blip: say so and give
  // a way out, instead of inviting a retry that can never work (#720).
  if (isNotFoundError(billQuery.error)) {
    return shell(
      <View>
        <GoBackLink
          destinationName="Search bills"
          href={routePath.bills()}
          onPress={goToBillList}
        />
        <BillNotFound
          billId={billId}
          onBrowseBills={goToBillList}
          onAsk={() => navigation.navigate('Ask')}
        />
      </View>,
      null,
    );
  }

  if (!bill) {
    return shell(
      <View
        style={styles.stateBox}
        accessibilityRole={billQuery.recordsRefreshing ? ('status' as 'none') : 'alert'}
        accessibilityLiveRegion="polite"
      >
        <GoBackLink
          destinationName="Search bills"
          href={routePath.bills()}
          onPress={goToBillList}
        />
        <Text style={styles.stateText}>
          {billQuery.recordsRefreshing
            ? 'Updating this bill’s records'
            : 'Couldn’t load bill right now. Please try again in a moment.'}
        </Text>
        <RetryRecords
          busy={billQuery.recordsRefreshing}
          onRetry={() => void billQuery.refetchRecords()}
        />
      </View>,
      null,
    );
  }

  const eyebrow = bienniumEyebrow(bill.id, bill.session ?? bill.sessionLabel);
  const shareContent = buildBillShareContent({
    identifier: bill.identifier,
    billId: bill.id,
    shortTitle: bill.aiAnalysis?.shortTitle,
    cardLine: billDescriptionLines(bill.aiAnalysis?.shortTitle, bill.aiAnalysis?.summary).card,
    url: publicPageUrl(`/bills/${bill.id}`),
  });
  // ONE value for the whole page (every tab's source line shows the same stamp).
  // Empty when the bill carries no pull date — billSourceText then drops the segment
  // instead of repeating "Minnesota Legislature" back at the reader.
  const updatedLabel = pulledLabel(bill);
  const author = chiefAuthor(bill);
  // A bill with Alethical's explainers opens the right column with them on a computer,
  // so the status moves up under the title and the rail starts at its date.
  const hasExplainers = alethicalExplainers(bill.id) !== null;

  const hero = (
    <BillHeader
      billId={bill.id}
      title={billDetailHeading(bill)}
      fullTitle={bill.title}
      eyebrow={eyebrow}
      omnibus={!!bill.isOmnibus}
      hotIssue={isHotIssueBill(bill.id, bill.companion?.id)}
      shareContent={shareContent}
      tracked={tracked}
      onTrack={onTrack}
      activeTab={activeTab}
      onSelectTab={selectTab}
      onTabIntent={prefetchVotes}
      onAllBills={goToBillList}
      status={isDesktop && hasExplainers ? bill.status : undefined}
    />
  );

  let body: React.ReactNode = null;
  if (activeTab === 'summary') {
    body = (
      <SummaryTab
        bill={bill}
        showAsk
        onAsk={askAboutBill}
        onOpenUrl={openUrl}
        onOpenLegislator={openLegislator}
        onOpenBill={openBill}
        isDesktop={isDesktop}
        updatedLabel={updatedLabel}
        onCitationPress={(sectionAnchor: string) => {
          setPendingAnchor(sectionAnchor);
          selectTab('text');
        }}
        onJumpToActions={() => selectTab('actions')}
        railLead={hasExplainers ? <BillExplainers billId={bill.id} /> : undefined}
      />
    );
  } else if (activeTab === 'actions') {
    body = !billQuery.votesAvailable ? (
      <VoteLoadError
        loading={billQuery.voteIsLoading}
        onRetry={() => void billQuery.refetchRecords()}
      />
    ) : (
      <ActionsTab
        bill={bill}
        onViewVotes={() => selectTab('votes')}
        onOpenBill={openBill}
        onOpenLegislator={openLegislator}
        updatedLabel={updatedLabel}
      />
    );
  } else if (activeTab === 'votes') {
    body = !billQuery.votesAvailable ? (
      <VoteLoadError
        loading={billQuery.voteIsLoading}
        onRetry={() => void billQuery.refetchRecords()}
      />
    ) : (
      <VotesTab
        bill={bill}
        chiefParty={author?.party}
        onOpenLegislator={openLegislator}
        onOpenUrl={openUrl}
        onAsk={() => askAboutBill('')}
        updatedLabel={updatedLabel}
      />
    );
  } else if (activeTab === 'versions') {
    body = <VersionsTab bill={bill} onOpenUrl={openUrl} updatedLabel={updatedLabel} />;
  } else if (activeTab === 'text') {
    body = (
      <FullTextTab
        bill={bill}
        targetSectionAnchor={pendingAnchor}
        onAnchorConsumed={() => setPendingAnchor(null)}
        updatedLabel={updatedLabel}
      />
    );
  }

  const visibleRecords =
    (activeTab !== 'votes' && activeTab !== 'actions') || billQuery.votesAvailable;
  return shell(
    <View>
      {visibleRecords && (billQuery.recordsRefreshing || billQuery.recordsRefreshError) && (
        <View
          style={styles.refreshNotice}
          accessibilityRole={billQuery.recordsRefreshing ? ('status' as 'none') : 'alert'}
          accessibilityLiveRegion="polite"
        >
          <Text style={styles.refreshText}>
            {billQuery.recordsRefreshing
              ? 'Updating this bill’s records'
              : 'Couldn’t refresh this bill’s records. The last records loaded are still shown.'}
          </Text>
          {billQuery.recordsRefreshError && (
            <RetryRecords
              busy={billQuery.recordsRefreshing}
              onRetry={() => void billQuery.refetchRecords()}
            />
          )}
        </View>
      )}
      {body}
    </View>,
    hero,
    // Policy ads and "Request a paid ad" sit under the Summary view only.
    activeTab === 'summary' ? (
      <BillPolicyAdsBand billId={bill.id} billNumber={bill.identifier} />
    ) : null,
  );
}

function RetryRecords({ busy, onRetry }: { busy: boolean; onRetry: () => void }) {
  const [hovered, hover] = useHover();
  const ref = useUnavailableControl(busy, { busy: true, blockFocus: false });
  return (
    <Pressable
      ref={ref}
      {...hover}
      accessibilityRole="button"
      onPress={() => {
        if (!busy) onRetry();
      }}
      style={[styles.retry, hovered && !busy && styles.retryHover, busy && { opacity: 0.5 }]}
    >
      <Text style={styles.retryText}>{busy ? 'Trying again' : 'Try again'}</Text>
    </Pressable>
  );
}

function VoteLoadError({ loading, onRetry }: { loading: boolean; onRetry: () => void }) {
  return (
    <View
      style={styles.stateBox}
      accessibilityRole={loading ? ('status' as 'none') : 'alert'}
      accessibilityLiveRegion="polite"
    >
      <Text style={styles.stateText}>
        {loading ? 'Loading this bill’s votes' : BILL_VOTES_UNAVAILABLE}
      </Text>
      <RetryRecords busy={loading} onRetry={onRetry} />
    </View>
  );
}

// Loading skeletons — mirror the hero band (breadcrumb · title · eyebrow · tabs)
// and the tabbed body (main summary column + sidebar card), rendered inside the
// same SearchPageShell so the nav + back link appear instantly.
function BillHeroSkeleton() {
  return (
    <View accessible accessibilityLabel="Loading bill">
      <Skeleton width={90} height={16} style={styles.skHeroCrumb} />
      <Skeleton width="80%" height={40} radius={8} />
      <Skeleton width="52%" height={40} radius={8} style={styles.skGap8} />
      <Skeleton width={180} height={13} style={styles.skGap16} />
      <View style={styles.skTabRow}>
        <Skeleton width={70} height={16} />
        <Skeleton width={60} height={16} />
        <Skeleton width={52} height={16} />
        <Skeleton width={68} height={16} />
      </View>
    </View>
  );
}

function BillBodySkeleton({ isDesktop }: { isDesktop: boolean }) {
  return (
    <View style={[styles.skGrid, isDesktop && styles.skGridDesktop]}>
      <View style={styles.skMainCol}>
        <Skeleton width={160} height={26} radius={8} />
        <View style={styles.skLines}>
          <Skeleton width="100%" height={14} />
          <Skeleton width="97%" height={14} />
          <Skeleton width="92%" height={14} />
          <Skeleton width="95%" height={14} />
        </View>
        <Skeleton width="100%" height={160} radius={t.radii.card} style={styles.skGap20} />
      </View>
      <View style={styles.skSideCol}>
        <Skeleton width="100%" height={220} radius={t.radii.card} />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  // Same notice and retry treatment as TrackedListUnavailableNotice.
  refreshNotice: {
    marginBottom: 18,
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 14,
    backgroundColor: '#f7f8fa',
    borderWidth: 1,
    borderColor: t.colors.alpha.ink08,
    borderRadius: t.radii.md,
    paddingVertical: 14,
    paddingHorizontal: 18,
  },
  refreshText: {
    flex: 1,
    minWidth: 240,
    fontFamily: t.typography.body,
    fontSize: t.fontSizes.small,
    lineHeight: 21,
    color: t.colors.text.secondary,
  },
  retry: {
    borderWidth: 1,
    borderColor: 'rgba(17,21,15,0.32)',
    borderRadius: 10,
    paddingVertical: 8,
    paddingHorizontal: 14,
    minHeight: 44,
    minWidth: 116,
    alignItems: 'center',
    justifyContent: 'center',
  },
  retryHover: { backgroundColor: '#eceef1', borderColor: '#11150f' },
  retryText: {
    fontFamily: t.typography.ui,
    fontSize: t.fontSizes.small,
    fontWeight: t.fontWeights.bold,
    color: t.colors.text.primary,
  },
  // skeleton loading state
  skHeroCrumb: { marginTop: 8, marginBottom: 20 },
  skGap8: { marginTop: 8 },
  skGap16: { marginTop: 16 },
  skGap20: { marginTop: 20 },
  skTabRow: { flexDirection: 'row', gap: 34, marginTop: 30, flexWrap: 'wrap' },
  skGrid: { gap: 24 },
  skGridDesktop: { flexDirection: 'row', alignItems: 'flex-start' },
  skMainCol: { flex: 2, gap: 6, minWidth: 0 },
  skSideCol: { flex: 1, minWidth: 0 },
  skLines: { marginTop: 8, gap: 12 },
  stateBox: { paddingVertical: 64, alignItems: 'center', justifyContent: 'center', gap: 12 },
  stateText: {
    fontFamily: t.typography.body,
    fontSize: t.fontSizes.lg,
    color: t.colors.text.muted,
    textAlign: 'center',
  },
});
