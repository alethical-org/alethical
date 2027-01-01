import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useNavigation, useRoute } from '@react-navigation/native';

import { RosterPendingError } from '../../data/api';
import { LinkArrowLabel } from '../../components/LinkArrow';
import { theme as t } from '../../theme/tokens';
import { IaItem, MenuKey } from '../../navigation/ia';
import { useSearchMetric } from '../../hooks/useSearchMetric';
import { useAuth } from '../../providers/AuthProvider';
import { useResponsive } from '../../hooks/useResponsive';
import { usePaginatedListScroll } from '../../hooks/usePaginatedListScroll';
import { useLegislators, useMeta, useSessions } from '../../hooks/useAppQueries';
import { useDebouncedSearchCommit } from '../../hooks/useDebouncedSearchCommit';
import { legislatorGrid, LegislatorResultCard } from '../../components/search/LegislatorResultCard';
import {
  LegislatorRosterViews,
  RosterReadError,
  useIncomingLegislatorRoster,
} from '../../components/search/LegislatorRosterViews';
import {
  ChamberFilter,
  ChamberSegmented,
  FilterDropdown,
  NoResults,
  Pagination,
  ResultsHeader,
  SearchHero,
  SearchPageShell,
} from '../../components/search/searchPieces';
import { formatSessionLabel, SESSION_LABEL_FALLBACK } from '../../lib/sessionLabel';
import { sessionFilterForApi } from '../../lib/sessionFilterForApi';
import {
  LEGISLATOR_SEARCH_LABEL,
  LEGISLATOR_PAGE_SIZE,
  clearAllLegislatorSearchParams,
  clearLegislatorFilterParams,
  clearLegislatorSearchParams,
  deriveLegislatorEmptyState,
  filterLegislatorRoster,
  isLegislatorPortraitEager,
  paginateLegislatorResults,
} from '../../lib/legislatorSearch';
import {
  deriveLegislatorRosterHeader,
  rosterCountNote,
  type LegislatorPartyFilter,
} from '../../lib/legislatorRosterHeader';
import { Skeleton, useOneScreenTall } from '../../components/Skeleton';
import { PENDING_ROSTER_MESSAGE } from '../../lib/legislatorRosterViews';
import { linkProps, routePath } from '../../navigation/links';
import { markNextWebHistoryChangeAsReplace } from '../../navigation/webHistory';
import {
  compareLegislatorNames,
  directoryPageNumber,
  directoryPagePath,
  LEGISLATOR_DIRECTORY_HEADING,
  loadedDirectoryPageIsOutOfRange,
} from '../../lib/directoryPagination';

// Placeholder cards shown while the first page of legislators loads.
const SKELETON_CARDS = [0, 1, 2, 3, 4, 5];

function FindMyLegislatorLink({ mobile, onPress }: { mobile?: boolean; onPress: () => void }) {
  const [hovered, setHovered] = useState(false);

  return (
    <Pressable
      {...linkProps(routePath.findMyLegislator(), onPress)}
      onHoverIn={() => setHovered(true)}
      onHoverOut={() => setHovered(false)}
      style={[styles.addressLink, mobile && styles.addressLinkMobile]}
    >
      <LinkArrowLabel
        label="Find your legislator by address"
        style={[styles.addressLinkText, hovered && styles.addressLinkTextHover]}
      />
    </Pressable>
  );
}

// Search Legislators (docs/architecture/frontend-screen-system-design.md §7). Name or district search over the
// current session with chamber + party + session filters and a
// browsable 2-column card grid. No follow/track, no sign-in modal, no toast.

export function SearchLegislatorsScreen() {
  const navigation = useNavigation<any>();
  const route = useRoute<any>();
  const { isDesktop, isMobile } = useResponsive();
  const { scrollAnchorProps, onPageChange } = usePaginatedListScroll();
  // Every state of the results panel holds a screenful, so the footer starts
  // below the fold and stays there. A failed read replaces the placeholder
  // cards with one sentence, which shortened the page by ~690px and yanked the
  // footer 449px up into view: 0.1491 of unexpected movement on a desktop
  // /bills read and 0.1082 on /legislators, against a passing mark of 0.1
  // (#2011). Around EVERY state, never the loading one alone, for the same
  // reason the detail pages do it (useOneScreenTall in components/Skeleton.tsx).
  const oneScreenTall = useOneScreenTall();

  // URL-addressable filter state, mirroring Search Bills: filters live in the
  // /legislators query string so a filtered roster is shareable, reload-safe,
  // and survives the browser Back button after visiting a legislator profile.
  // The route params are the single source of truth; only the search-box draft
  // and open-menu/dropdown state are local.
  const params: Record<string, unknown> = route.params ?? {};
  const rosterMode =
    params.roster === 'incoming' || params.roster === 'past' ? params.roster : undefined;
  const incoming = useIncomingLegislatorRoster();
  const profileTab = params.tab === 'money' ? 'money' : undefined;
  const query = typeof params.q === 'string' ? params.q : '';
  const chamber: ChamberFilter =
    params.chamber === 'House' || params.chamber === 'Senate' ? params.chamber : 'All';
  const party: LegislatorPartyFilter =
    params.party === 'DFL' || params.party === 'R' || params.party === 'I' ? params.party : 'All';
  const session = typeof params.session === 'string' ? params.session : '';
  const page = directoryPageNumber(params.page == null ? undefined : String(params.page));
  const [queryInput, setQueryInput] = useState(query);
  const defaultDirectory =
    !rosterMode &&
    queryInput.trim().length === 0 &&
    query.trim().length === 0 &&
    chamber === 'All' &&
    party === 'All' &&
    session.length === 0;

  const [openMenu, setOpenMenu] = useState<MenuKey | null>(null);
  const [openFilter, setOpenFilter] = useState<'party' | 'session' | null>(null);

  // Keep the search-box draft in sync when the URL query changes externally
  // (e.g. Back/Forward, a shared link, or Clear filters).
  useEffect(() => {
    setQueryInput((draft) => (draft.trim() === query ? draft : query));
  }, [query]);

  // Merge a filter change into the URL. Any filter change resets to page 1
  // unless the patch sets page itself; undefined removes a param (→ default).
  const updateFilters = (patch: Record<string, string | undefined>) => {
    navigation.setParams({ page: undefined, ...patch });
  };

  const sessionsQuery = useSessions();
  const currentSession = sessionsQuery.data?.find((item) => item.isCurrent);
  const defaultSession = currentSession ?? sessionsQuery.data?.[0];
  const sessionSlug = session || defaultSession?.slug || '';
  const apiSession = sessionFilterForApi(session);
  const selectedSession = sessionsQuery.data?.find((item) => item.slug === sessionSlug);
  const sessionLabel = selectedSession
    ? formatSessionLabel(selectedSession)
    : SESSION_LABEL_FALLBACK;

  // The complete selected-session roster is read once. Name, chamber, party, and
  // paging choices then update from the saved roster without another request.
  const rosterQuery = useLegislators(undefined, apiSession, {}, { enabled: !rosterMode });
  const hasRoster = rosterQuery.data !== undefined;
  const rosterUnavailable = rosterQuery.isError || rosterQuery.isPaused;
  const [retryingRoster, setRetryingRoster] = useState(false);
  const retryRoster = async () => {
    if (retryingRoster) return;
    setRetryingRoster(true);
    try {
      await rosterQuery.refetch({ cancelRefetch: false });
    } finally {
      setRetryingRoster(false);
    }
  };
  const showRosterNotice = rosterUnavailable || retryingRoster;
  const rosterPending =
    rosterQuery.error instanceof RosterPendingError ||
    ((!apiSession || apiSession === currentSession?.slug) && incoming.data?.status === 'pending');
  const showCurrentRoster = !rosterMode && !rosterPending;
  const metaQuery = useMeta();

  const allLegislators = rosterQuery.data ?? [];
  // Local rosters can filter on each keystroke. Only the address and remote
  // Past search need to wait for the reader to finish typing.
  const draft = queryInput.trim();
  const localPage = draft === query ? page : 1;
  const matchingLegislators = filterLegislatorRoster(allLegislators, draft);
  const hasIndependent =
    party === 'I' || allLegislators.some((legislator) => legislator.party === 'I');
  const partyOptions = [
    { label: 'All parties', value: 'All' },
    { label: 'Democratic-Farmer-Labor', value: 'DFL' },
    { label: 'Republican', value: 'R' },
    ...(hasIndependent ? [{ label: 'Independent', value: 'I' }] : []),
  ];
  const partyLabel = partyOptions.find((option) => option.value === party)?.label ?? 'All parties';

  const rosterHeader = deriveLegislatorRosterHeader(matchingLegislators, {
    chamber,
    party,
    query,
    queryInput,
    sessionSlug,
    currentSessionSlug: currentSession?.slug,
    rosterLoaded: hasRoster,
  });
  const filtered = rosterHeader.displayedOfficeholders.slice().sort(compareLegislatorNames);
  useSearchMetric({
    event: 'legislator_search_with_results',
    query,
    context: JSON.stringify([apiSession ?? 'current', chamber, party]),
    page,
    isSuccess: showCurrentRoster && rosterQuery.isSuccess && draft === query,
    isPlaceholderData: rosterQuery.isPlaceholderData,
    isFetching: rosterQuery.isFetching,
    displayedResults: filtered.length,
  });

  const pagination = paginateLegislatorResults(filtered, localPage);

  // Match the real 404 in the first response. The old client-side clamp quietly
  // changed a missing page into the last roster page after the app loaded.
  useEffect(() => {
    if (
      loadedDirectoryPageIsOutOfRange({
        isSuccess: showCurrentRoster && rosterQuery.isSuccess,
        isDefaultDirectory: defaultDirectory,
        page,
        total: filtered.length,
        pageSize: LEGISLATOR_PAGE_SIZE,
      })
    ) {
      navigation.replace('NotFound', { path: directoryPagePath('/legislators', page) });
    }
  }, [
    defaultDirectory,
    filtered.length,
    navigation,
    page,
    rosterQuery.isSuccess,
    showCurrentRoster,
  ]);

  const submitSearch = () => {
    updateFilters({ q: queryInput.trim() || undefined });
  };

  // Search as the user types: push the debounced draft into the URL so results
  // update without pressing Enter or the Search button (which still submit
  // immediately via submitSearch).
  useDebouncedSearchCommit(queryInput, query, (value) => updateFilters({ q: value || undefined }));

  const clearSearch = () => {
    setQueryInput('');
    updateFilters(clearLegislatorSearchParams());
  };

  // Clear only narrowing filters and keep the chosen session.
  const clearFilters = () => {
    updateFilters(clearLegislatorFilterParams());
  };

  const clearAll = () => {
    updateFilters(clearAllLegislatorSearchParams());
  };

  const emptyState = deriveLegislatorEmptyState({
    query: draft,
    chamber,
    party,
    hasSessionData: (rosterQuery.data?.length ?? 0) > 0,
  });
  const clearEmptyState =
    emptyState?.action === 'Clear search'
      ? clearSearch
      : emptyState?.action === 'Clear all'
        ? clearAll
        : clearFilters;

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

  const addressLink = (
    <>
      {showCurrentRoster && (
        <FindMyLegislatorLink
          mobile={isMobile}
          onPress={() => navigation.navigate('FindMyLegislator')}
        />
      )}
    </>
  );

  const rosterParams = (roster?: 'incoming' | 'past') =>
    ({
      roster,
      q: draft || undefined,
      tab: profileTab,
    }) as const;
  const showRoster = (mode?: 'incoming' | 'past') =>
    updateFilters({
      ...rosterParams(mode),
      chamber: undefined,
      party: undefined,
      session: undefined,
    });
  const rosterLinks = [
    { mode: undefined, label: 'Current Legislators' },
    ...(incoming.data || incoming.isPending || incoming.isError || rosterMode === 'incoming'
      ? [{ mode: 'incoming' as const, label: 'Incoming Legislators' }]
      : []),
    { mode: 'past' as const, label: 'Past Legislators' },
  ];
  const filterRow = (
    <View style={styles.filterRow}>
      <ChamberSegmented
        value={chamber}
        counts={rosterQuery.isSuccess ? rosterHeader.chamberCounts : null}
        onChange={(value) => updateFilters({ chamber: value === 'All' ? undefined : value })}
      />
      <FilterDropdown
        label={partyLabel}
        accessibilityLabel="Filter by party"
        options={partyOptions}
        selectedValue={party}
        open={openFilter === 'party'}
        onOpenChange={(next) => setOpenFilter(next ? 'party' : null)}
        onSelect={(value) => updateFilters({ party: value === 'All' ? undefined : value })}
      />
      <FilterDropdown
        label={sessionLabel}
        accessibilityLabel="Filter by session"
        options={(sessionsQuery.data ?? []).map((item) => ({
          label: formatSessionLabel(item),
          value: item.slug,
        }))}
        selectedValue={sessionSlug}
        open={openFilter === 'session'}
        onOpenChange={(next) => setOpenFilter(next ? 'session' : null)}
        onSelect={(value) => updateFilters({ session: value || undefined })}
      />
      {!isMobile ? addressLink : null}
    </View>
  );

  return (
    <SearchPageShell
      openSearchPanel={openFilter ? 'filters' : null}
      openMenu={openMenu}
      onOpenMenuChange={setOpenMenu}
      onNavigate={handleNavigate}
      onHome={() => navigation.navigate('Tabs', { screen: 'Home' })}
      onPrivacy={() => navigation.navigate('Privacy')}
      onTerms={() => navigation.navigate('Terms')}
      hero={
        <SearchHero
          title={LEGISLATOR_DIRECTORY_HEADING}
          placeholder={LEGISLATOR_SEARCH_LABEL}
          query={queryInput}
          onQueryChange={(value) => {
            setQueryInput(value);
            // Incoming names link out to the Library. A reader can leave before
            // the normal search delay and must return to the same results.
            if (rosterMode === 'incoming' && value.trim() !== query) {
              markNextWebHistoryChangeAsReplace();
              updateFilters({ q: value.trim() || undefined });
            }
          }}
          onClear={clearSearch}
          onSubmit={submitSearch}
          variant="legislators"
          helper={isMobile ? addressLink : undefined}
          filters={showCurrentRoster ? filterRow : undefined}
        />
      }
    >
      <View style={styles.rosterLinks} accessibilityLabel="Legislator rosters">
        {rosterLinks.map(({ mode, label }) => (
          <Pressable
            key={label}
            {...linkProps(routePath.legislators(rosterParams(mode)), () => showRoster(mode))}
            aria-current={rosterMode === mode ? 'page' : undefined}
            style={styles.rosterLink}
          >
            <Text style={[styles.rosterLinkText, rosterMode === mode && styles.rosterLinkSelected]}>
              {label}
            </Text>
          </Pressable>
        ))}
      </View>
      {rosterMode ? (
        <View style={oneScreenTall}>
          <LegislatorRosterViews
            mode={rosterMode}
            incoming={incoming}
            query={rosterMode === 'incoming' ? draft : query}
            page={rosterMode === 'incoming' ? localPage : page}
            currentHref={routePath.legislators(rosterParams())}
            onPage={(next) => navigation.setParams({ page: next > 1 ? String(next) : undefined })}
            scrollAnchorProps={scrollAnchorProps}
            onPageChange={onPageChange}
            onCurrent={() => showRoster()}
            profileTab={profileTab}
            onProfile={(slug) =>
              navigation.navigate('LegislatorProfile', { legislatorId: slug, tab: profileTab })
            }
          />
        </View>
      ) : rosterPending ? (
        <View style={oneScreenTall}>
          <View style={styles.stateBox}>
            <Text style={styles.stateText} accessibilityLiveRegion="polite">
              {PENDING_ROSTER_MESSAGE}
            </Text>
          </View>
        </View>
      ) : (
        <View style={oneScreenTall}>
          <ResultsHeader
            {...scrollAnchorProps}
            // Null until the roster answers, so the line stays blank rather than
            // saying "0 legislators" about a chamber that has 200 of them (#1996).
            count={hasRoster ? filtered.length : null}
            // Singular; ResultsHeader pluralizes it, so one result reads "1 legislator".
            noun="legislator"
            sortLabel="Sorted by name (A–Z)"
            dataAsOf={metaQuery.data?.dataAsOf}
            uniformDetails
            rosterNote={
              rosterHeader.unnarrowed
                ? rosterCountNote(currentSession?.sessionNumber, allLegislators)
                : undefined
            }
          />

          {showRosterNotice && (
            <RosterReadError
              offline={rosterQuery.isPaused}
              retry={() => void retryRoster()}
              retained={hasRoster}
              busy={retryingRoster || rosterQuery.isFetching}
            />
          )}
          {rosterQuery.isLoading && !retryingRoster ? (
            <View style={legislatorGrid.grid} accessible accessibilityLabel="Loading legislators">
              {SKELETON_CARDS.map((i) => (
                <View
                  key={i}
                  style={isDesktop ? legislatorGrid.gridItem : legislatorGrid.gridItemMobile}
                >
                  <Skeleton width="100%" height={132} radius={t.radii.card} />
                </View>
              ))}
            </View>
          ) : showRosterNotice && filtered.length === 0 ? null : filtered.length === 0 &&
            !emptyState ? (
            <View style={styles.stateBox} accessibilityLiveRegion="polite">
              <Text style={styles.stateText}>
                No legislator data is available for this session.
              </Text>
            </View>
          ) : filtered.length === 0 ? (
            <NoResults
              variant="legislators"
              legislatorState={emptyState ?? undefined}
              onClear={clearEmptyState}
            />
          ) : (
            <>
              <View style={legislatorGrid.grid}>
                {pagination.items.map((legislator, cardIndex) => (
                  <View
                    key={legislator.id}
                    style={isDesktop ? legislatorGrid.gridItem : legislatorGrid.gridItemMobile}
                  >
                    <LegislatorResultCard
                      legislator={legislator}
                      profileTab={profileTab}
                      portraitEager={isLegislatorPortraitEager(cardIndex, isDesktop)}
                      onPress={() =>
                        navigation.navigate('LegislatorProfile', {
                          legislatorId: legislator.slug ?? legislator.id,
                          ...(profileTab ? { tab: profileTab } : {}),
                        })
                      }
                    />
                  </View>
                ))}
              </View>
              <Pagination
                page={pagination.page}
                totalPages={pagination.totalPages}
                hasPrev={pagination.page > 1}
                hasNext={pagination.page < pagination.totalPages}
                onPrev={() =>
                  navigation.setParams({
                    page: pagination.page > 2 ? String(pagination.page - 1) : undefined,
                  })
                }
                onNext={() => navigation.setParams({ page: String(pagination.page + 1) })}
                onPageChange={onPageChange}
                prevHref={
                  defaultDirectory && pagination.page > 1
                    ? directoryPagePath('/legislators', pagination.page - 1)
                    : undefined
                }
                nextHref={
                  defaultDirectory && pagination.page < pagination.totalPages
                    ? directoryPagePath('/legislators', pagination.page + 1)
                    : undefined
                }
              />
            </>
          )}
        </View>
      )}
    </SearchPageShell>
  );
}

const styles = StyleSheet.create({
  rosterLinks: { flexDirection: 'row', flexWrap: 'wrap', gap: 16 },
  rosterLink: { minHeight: 44, justifyContent: 'center' },
  rosterLinkText: { color: t.colors.text.greenOnLight, textDecorationLine: 'underline' },
  rosterLinkSelected: { fontWeight: t.fontWeights.bold },
  filterRow: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 12 },
  addressLink: {
    minHeight: 44,
    marginLeft: 'auto',
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 4,
  },
  addressLinkMobile: { marginLeft: 0, alignSelf: 'flex-start' },
  addressLinkText: {
    fontFamily: t.typography.body,
    fontSize: 14,
    fontWeight: t.fontWeights.bold,
    color: '#0f7a45',
  },
  addressLinkTextHover: { textDecorationLine: 'underline' },
  stateBox: {
    // The same 22px the list above it uses. React reuses one div for both
    // branches, so a state box with no top margin reads to the browser as that
    // div sliding 22px up the page the moment a read fails (#2011).
    marginTop: 22,
    paddingVertical: 64,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 12,
  },
  stateText: {
    fontFamily: t.typography.body,
    fontSize: t.fontSizes.lg,
    color: t.colors.text.muted,
    textAlign: 'center',
  },
});
