import { useEffect, useLayoutEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useNavigation, useRoute } from '@react-navigation/native';

import { useQueryClient } from '@tanstack/react-query';

import { currentWebHistoryEntry } from '../../navigation/webHistory';
import { theme as t } from '../../theme/tokens';
import { BillListFilters } from '../../data/api';
import { titleCaseIssue } from '../../lib/issues';
import { useSearchMetric } from '../../hooks/useSearchMetric';
import { IaItem, MenuKey } from '../../navigation/ia';
import { useAuth } from '../../providers/AuthProvider';
import {
  useBills,
  useMeta,
  usePolicyAreas,
  usePrefetchBills,
  useSessions,
} from '../../hooks/useAppQueries';
import { useDebouncedSearchCommit } from '../../hooks/useDebouncedSearchCommit';
import { useBillTracking } from '../../hooks/useBillTracking';
import { usePaginatedListScroll } from '../../hooks/usePaginatedListScroll';
import { BillResultCard } from '../../components/search/BillResultCard';
import { useHover, useUnavailableControl } from '../../components/billDetail/interactions';
import { TrackedListUnavailableNotice } from '../../components/billDetail/TrackedListUnavailableNotice';
import { isHotIssueBill } from '../../lib/hotIssues';
import {
  ChamberFilter,
  ChamberSegmented,
  FilterChip,
  FilterChipRow,
  FilterDropdown,
  FilterEyebrow,
  FilterPill,
  MoreIssuesPill,
  NoResults,
  OmnibusToggle,
  Pagination,
  ResultsHeader,
  SearchHelperLine,
  SearchHero,
  SearchPageShell,
  SortControl,
  SortOption,
} from '../../components/search/searchPieces';
import {
  formatLegislativeYearRange,
  formatSessionLabel,
  previousLegislatureSession,
  SESSION_LABEL_FALLBACK,
  type SessionDisplaySource,
} from '../../lib/sessionLabel';
import { sessionFilterForApi } from '../../lib/sessionFilterForApi';
import { Skeleton, useOneScreenTall } from '../../components/Skeleton';
import {
  BILL_SEARCH_SORT_OPTIONS,
  BILL_SEARCH_SORT_TO_API,
  resolveBillSearchSort,
} from '../../lib/billSearchSort';
import {
  BILL_DIRECTORY_HEADING,
  BILL_DIRECTORY_PAGE_SIZE,
  directoryPageNumber,
  directoryPagePath,
  isDefaultBillDirectoryParams,
  loadedDirectoryPageIsOutOfRange,
} from '../../lib/directoryPagination';

// Placeholder card rows shown while the first page of bills loads.
const SKELETON_ROWS = [0, 1, 2, 3, 4];

// Search Bills (docs/product-onboarding/bill-search-screen-spec.md). Server-paginated bill discovery over
// the current Legislature with chamber / status / session / omnibus filters + Issue
// pills, ordered by legislative progress (sort=progress, #292), with auth-gated
// per-bill tracking.

// Issue chips: the AI vocabulary has a long tail (thousands of rare labels), so
// show the most common inline and reveal the rest of the head via a "More"
// toggle — capped at the top MAX_ISSUE_CHIPS by bill count rather than listing
// every value. Counts come from /policy-areas, which folds casing. There is no
// "All issues" pill — the resting state IS all issues, and removing the last
// selected issue returns to it (v2 spec §C). Issues multi-select: OR within the
// facet (a bill in ANY selected issue), AND-intersected with the other facets.
const INLINE_ISSUE_CHIPS = 12;
const MAX_ISSUE_CHIPS = 30;

// Multiple selected issues ride the URL as one comma-joined `issue` param
// (canonical issue names carry no commas, so the round-trip is lossless and the
// filtered view stays shareable/bookmarkable — grounded-answers rule 5).
const ISSUE_SEPARATOR = ',';

// Prior bienniums shown in the session dropdown as greyed-out, unclickable rows
// (their bills aren't ingested yet). Newest first; only the loaded current
// session is selectable.
const PRIOR_SESSIONS: SessionDisplaySource[] = [
  { yearStart: 2023, yearEnd: 2024 },
  { yearStart: 2021, yearEnd: 2022 },
];

// Ordered most-progressed first (matching the sort=progress ordering), with the
// off-path Vetoed state last. Every value maps to a status the /bills filter can
// actually serve (alethical/api/routers/public.py status_filter_clause). Passage
// (House / Senate / both chambers) is classified from the chamber-stamped action
// history (#607), so "Passed both chambers" now returns a real cohort.
const STATUS_OPTIONS = [
  { label: 'All statuses', value: '' },
  { label: 'Signed into Law', value: 'signed_into_law' },
  { label: 'Passed both chambers', value: 'passed_both_chambers' },
  { label: 'Passed Senate', value: 'passed_senate' },
  { label: 'Passed House', value: 'passed_house' },
  { label: 'In Committee', value: 'in_committee' },
  { label: 'Introduced', value: 'proposed' },
  { label: 'Vetoed', value: 'vetoed' },
];

export function SearchBillsScreen() {
  const navigation = useNavigation<any>();
  const route = useRoute<any>();
  const { isTracked, toggleTrack } = useBillTracking();
  const { scrollAnchorProps, onPageChange } = usePaginatedListScroll();
  // Every state of the results panel holds a screenful, so the footer starts
  // below the fold and stays there. A failed read replaces five placeholder
  // rows with one sentence, which shortened the page by ~690px and yanked the
  // footer 449px up into view: 0.1491 of unexpected movement on a desktop
  // /bills read and 0.1082 on /legislators, against a passing mark of 0.1
  // (#2011). Around EVERY state, never the loading one alone, for the same
  // reason the detail pages do it (useOneScreenTall in components/Skeleton.tsx).
  const oneScreenTall = useOneScreenTall();

  // URL-addressable filter state (issue #135): the filters live in the /bills
  // query string so a filtered view is shareable, bookmarkable, reload-safe, and
  // works with the browser Back button. The route params are the single source
  // of truth; only the search-box draft and the issue-list expander are local.
  const params: Record<string, unknown> = route.params ?? {};
  const query = typeof params.q === 'string' ? params.q : '';
  // `topic` is accepted only so links shared before the Issue unification keep
  // working. It is displayed and queried as the same Issue filter as `issue`.
  const legacyTopic = typeof params.topic === 'string' ? params.topic : '';
  const chamber: ChamberFilter =
    params.chamber === 'House' || params.chamber === 'Senate' ? params.chamber : 'All';
  const status = typeof params.status === 'string' ? params.status : '';
  const session = typeof params.session === 'string' ? params.session : '';
  // The resting Search view covers the whole current Legislature. Choosing one
  // named session is the only action that narrows it.
  const legislatureScope = params.scope === 'legislature' || !session;
  const issueParam = typeof params.issue === 'string' && params.issue ? params.issue : legacyTopic;
  const selectedIssues = issueParam
    ? issueParam
        .split(ISSUE_SEPARATOR)
        .map((issue) => issue.trim())
        .filter(Boolean)
    : [];
  const omnibusOnly = params.omnibus === '1';
  const page = directoryPageNumber(params.page == null ? undefined : String(params.page));
  const defaultDirectory = isDefaultBillDirectoryParams(params);
  // Sort: an explicit choice rides the URL; absent one, default to best-match
  // when searching (relevance leads) and legislative progress otherwise. A stale
  // 'best' with no query falls back to progress.
  const hasQuery = query.trim().length > 0;
  const sortKey = resolveBillSearchSort(params.sort, hasQuery);

  const [openMenu, setOpenMenu] = useState<MenuKey | null>(null);
  const [openFilter, setOpenFilter] = useState<'status' | 'session' | 'sort' | null>(null);
  const [queryInput, setQueryInput] = useState(query);
  const [showAllIssues, setShowAllIssues] = useState(false);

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

  // Three independent reads can add rows above Sort. Keep only the elements
  // that were still loading out of the layout until the press completes.
  const [pendingAtPress, setPendingAtPress] = useState<{
    topics: boolean;
    session: boolean;
    date: boolean;
  } | null>(null);
  const sessionsQuery = useSessions();
  const currentSession =
    sessionsQuery.data?.find((item) => item.isCurrent) ?? sessionsQuery.data?.[0];
  const sessionSlug = session || currentSession?.slug || '';
  const apiSession = legislatureScope ? undefined : sessionFilterForApi(session);
  const selectedSession = sessionsQuery.data?.find((item) => item.slug === sessionSlug);
  const previousSession = previousLegislatureSession(sessionsQuery.data ?? []);
  const sessionLabel =
    !pendingAtPress?.session && selectedSession
      ? formatSessionLabel(selectedSession)
      : SESSION_LABEL_FALLBACK;
  const legislatureLabel =
    !pendingAtPress?.session && currentSession
      ? formatSessionLabel(currentSession).replace('Legislative Session', 'Legislature')
      : 'Current Legislature';

  // Session dropdown options. Only the loaded (current-biennium) session is
  // selectable; the two prior bienniums are shown as greyed-out, unclickable rows
  // because their bills aren't ingested yet (no roadmap tag — just an inert
  // placeholder). Guarded so a prior isn't duplicated if it ever loads for real.
  const loadedSessionOptions = (sessionsQuery.data ?? []).map((item) => ({
    label: formatSessionLabel(item),
    value: item.slug,
  }));
  const loadedSessionLabels = new Set(loadedSessionOptions.map((option) => option.label));
  const sessionOptions = [
    {
      label: legislatureLabel,
      value: '__legislature',
    },
    ...loadedSessionOptions,
    ...PRIOR_SESSIONS.map(formatSessionLabel)
      .filter((label) => !loadedSessionLabels.has(label))
      .map((label) => ({
        label,
        value: `__prior:${label}`,
        disabled: true,
      })),
  ];

  const filters: BillListFilters = {
    chamber: chamber === 'All' ? undefined : chamber,
    status: status || undefined,
    policyAreas: selectedIssues.length ? selectedIssues : undefined,
    scope: legislatureScope ? 'legislature' : undefined,
    omnibus: omnibusOnly ? true : undefined,
    sort: BILL_SEARCH_SORT_TO_API[sortKey],
  };

  // Toggle an issue in/out of the selected set and write the comma-joined result
  // back to the URL (empty → remove the param, returning to all issues).
  const issuesToParam = (issues: string[]) =>
    issues.length ? issues.join(ISSUE_SEPARATOR) : undefined;
  const toggleIssue = (value: string) => {
    const next = selectedIssues.includes(value)
      ? selectedIssues.filter((issue) => issue !== value)
      : [...selectedIssues, value];
    updateFilters({ issue: issuesToParam(next), topic: undefined });
  };

  const billsQuery = useBills(query || undefined, apiSession, filters, {
    limit: BILL_DIRECTORY_PAGE_SIZE,
    offset: (page - 1) * BILL_DIRECTORY_PAGE_SIZE,
  });
  // Warm the cache for a filter the user is hovering over (web) or touching
  // down on (mobile, via the chips' onPressIn — #517). Tapping a chip keeps the
  // other active filters and resets to page 1, so prefetch the current filters
  // with just this override applied at offset 0 — an exact key match for what
  // useBills reads after the tap (#492).
  // The "prefetch likely-next filters on mount" option in #517 is intentionally
  // deferred: it risks over-fetching, so it should be driven by #516 (RUM) field
  // data before we decide whether/how aggressively to do it.
  const prefetchBills = usePrefetchBills();
  const prefetchFilter = (override: Partial<BillListFilters>) =>
    prefetchBills(
      query || undefined,
      apiSession,
      { ...filters, ...override },
      { limit: BILL_DIRECTORY_PAGE_SIZE, offset: 0 },
    );
  const metaQuery = useMeta();
  const policyAreasQuery = usePolicyAreas(apiSession, legislatureScope ? 'legislature' : undefined);

  const currentResult = billsQuery.isPlaceholderData ? undefined : billsQuery.data;
  const client = useQueryClient();
  type PreviousResult = {
    result: NonNullable<typeof currentResult>;
    query: string;
    page: number;
  };
  // Back remounts this screen. Keep a fallback only when leaving via a
  // previous result, under this history entry, never as the new query’s data.
  const [previousResult, setPreviousResult] = useState(() => {
    const entry = currentWebHistoryEntry();
    return entry
      ? client.getQueryData<PreviousResult>(['bill-search-return', entry.entryId])
      : undefined;
  });
  useEffect(() => {
    if (currentResult) setPreviousResult({ result: currentResult, query, page });
  }, [currentResult, query, page]);

  // React Query drops placeholder data when the new request fails. Hold the
  // prior cards with their own query and page until a real replacement arrives.
  const retained =
    !currentResult && previousResult?.result.data.length ? previousResult : undefined;
  function openResult(screen: string, target: Record<string, string>) {
    if (retained) {
      const entry = currentWebHistoryEntry();
      if (entry) client.setQueryData(['bill-search-return', entry.entryId], retained);
    }
    navigation.navigate(screen, target);
  }
  const result = currentResult ?? retained?.result;
  const bills = result?.data ?? [];
  const total = result?.page.total ?? null;
  const hasMore = result?.page.hasMore ?? false;
  const shownPage = retained?.page ?? page;
  const unavailable = billsQuery.isError || billsQuery.isPaused;
  const [retrying, setRetrying] = useState(false);
  const [retryHovered, retryHover] = useHover();
  const retryRef = useUnavailableControl(retrying, { busy: true, blockFocus: false });
  const retry = async () => {
    if (retrying) return;
    setRetrying(true);
    try {
      await billsQuery.refetch({ cancelRefetch: false });
    } finally {
      setRetrying(false);
    }
  };
  const totalPages =
    total != null ? Math.max(1, Math.ceil(total / BILL_DIRECTORY_PAGE_SIZE)) : undefined;
  const resultCount = total ?? bills.length;
  useSearchMetric({
    event: 'bill_search_with_results',
    query,
    context: JSON.stringify([
      apiSession ?? 'current',
      chamber,
      status,
      [...selectedIssues].sort(),
      legislatureScope,
      omnibusOnly,
    ]),
    page,
    isSuccess: billsQuery.isSuccess,
    isPlaceholderData: billsQuery.isPlaceholderData,
    isFetching: billsQuery.isFetching,
    displayedResults: bills.length,
  });

  // The first response is already a real 404 for an unfiltered page beyond the
  // last result. Keep that same useful missing-page screen after React starts;
  // otherwise hydration would turn a 404 into an ordinary empty list.
  useEffect(() => {
    if (
      loadedDirectoryPageIsOutOfRange({
        isSuccess: billsQuery.isSuccess && !billsQuery.isPlaceholderData,
        isDefaultDirectory: defaultDirectory,
        page,
        total: currentResult?.page.total,
        pageSize: BILL_DIRECTORY_PAGE_SIZE,
      })
    ) {
      navigation.replace('NotFound', { path: directoryPagePath('/bills', page) });
    }
  }, [
    billsQuery.isSuccess,
    billsQuery.isPlaceholderData,
    currentResult?.page.total,
    defaultDirectory,
    navigation,
    page,
  ]);

  useLayoutEffect(() => {
    if (!pendingAtPress || typeof window === 'undefined') return;
    // A drag can end outside the button. A canceled touch must also release the list.
    const release = () => setPendingAtPress(null);
    // Pointerup precedes click. Keep the target in place until the click
    // reaches Sort. If the gesture ends without a click (e.g. a drag),
    // release at the next paint instead.
    let frame: number | undefined;
    const endPress = () => {
      frame = window.requestAnimationFrame(release);
    };
    window.addEventListener('pointerup', endPress, { capture: true, once: true });
    window.addEventListener('pointercancel', release, true);
    window.addEventListener('blur', release);
    return () => {
      if (frame !== undefined) window.cancelAnimationFrame(frame);
      window.removeEventListener('pointerup', endPress, true);
      window.removeEventListener('pointercancel', release, true);
      window.removeEventListener('blur', release);
    };
  }, [pendingAtPress]);
  const policyOptions: Array<{ value: string; label: string; count?: number }> = (
    pendingAtPress?.topics ? [] : (policyAreasQuery.data ?? [])
  )
    .slice(0, MAX_ISSUE_CHIPS)
    .map((area) => ({
      value: area.name,
      label: titleCaseIssue(area.name),
      count: area.billCount,
    }));
  // INLINE_ISSUE_CHIPS issue pills show inline; the rest expand under "More". A
  // selected issue that's collapsed out of view still shows as a removable chip
  // in the active-filter row, so there's no need to force the list open.
  const issuesExpanded = showAllIssues;
  const visiblePolicyOptions = issuesExpanded
    ? policyOptions
    : policyOptions.slice(0, INLINE_ISSUE_CHIPS);
  const hiddenIssueCount = policyOptions.length - INLINE_ISSUE_CHIPS;

  const submitSearch = () => {
    const value = queryInput.trim();
    updateFilters({ q: value || undefined, topic: undefined });
  };

  // Search as the user types: push the debounced draft into the URL so results
  // update without pressing Enter or the Search button (which still submit
  // immediately via submitSearch).
  useDebouncedSearchCommit(queryInput, query, (value) =>
    updateFilters({ q: value || undefined, topic: undefined }),
  );

  // Mirror the prior Clear: reset keyword/chamber/status/issue/omnibus/page but
  // keep the chosen session.
  const clearFilters = () => {
    updateFilters({
      q: undefined,
      topic: undefined,
      chamber: undefined,
      status: undefined,
      issue: undefined,
      omnibus: undefined,
    });
  };

  const statusLabel = STATUS_OPTIONS.find((option) => option.value === status)?.label;
  const sessionIsDefault = legislatureScope;

  // Removable, facet-color-coded chips (v2 §D). Fixed order: keyword · chamber ·
  // status · session (only if non-default) · omnibus · issues (one each).
  const chips: FilterChip[] = [];
  if (query) {
    chips.push({
      key: 'keyword',
      tone: 'keyword',
      label: `Search: “${query}”`,
      removeLabel: 'Clear search',
      onRemove: () => updateFilters({ q: undefined }),
    });
  }
  if (chamber !== 'All') {
    chips.push({
      key: 'chamber',
      tone: 'chamber',
      label: `Chamber: ${chamber}`,
      removeLabel: 'Remove chamber filter',
      onRemove: () => updateFilters({ chamber: undefined }),
    });
  }
  if (status && statusLabel) {
    chips.push({
      key: 'status',
      tone: 'status',
      label: `Status: ${statusLabel}`,
      removeLabel: 'Remove status filter',
      onRemove: () => updateFilters({ status: undefined }),
    });
  }
  if (!sessionIsDefault) {
    chips.push({
      key: 'session',
      tone: 'session',
      label: `Session: ${sessionLabel.replace(' Legislative Session', '')}`,
      removeLabel: 'Reset to the current Legislature',
      onRemove: () => updateFilters({ session: undefined }),
    });
  }
  if (omnibusOnly) {
    chips.push({
      key: 'omnibus',
      tone: 'omnibus',
      label: 'Omnibus only',
      removeLabel: 'Remove omnibus filter',
      onRemove: () => updateFilters({ omnibus: undefined }),
    });
  }
  for (const issue of selectedIssues) {
    chips.push({
      key: `issue:${issue}`,
      tone: 'issue',
      label: `Issue: ${titleCaseIssue(issue)}`,
      removeLabel: `Remove ${titleCaseIssue(issue)} issue filter`,
      onRemove: () => toggleIssue(issue),
    });
  }

  // There is deliberately no prose description of the active facets under the
  // count: the removable chip row above names every one of them, and the clause
  // that closed the sentence ("in the 2025–2026 Legislative Session") duplicated
  // the session dropdown that is always visible in the filter controls.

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

  const filterRow = (
    <>
      <View style={styles.filterRow}>
        <ChamberSegmented
          value={chamber}
          onChange={(value) => updateFilters({ chamber: value === 'All' ? undefined : value })}
          onHoverOption={(value) =>
            prefetchFilter({ chamber: value === 'All' ? undefined : value })
          }
        />
        <FilterDropdown
          label={statusLabel ?? 'All statuses'}
          accessibilityLabel="Filter by status"
          options={STATUS_OPTIONS}
          selectedValue={status}
          active={!!status}
          open={openFilter === 'status'}
          onOpenChange={(next) => setOpenFilter(next ? 'status' : null)}
          onSelect={(value) => updateFilters({ status: value || undefined })}
        />
        <FilterDropdown
          // Facet chip shows just the years ("2025–2026"); the full "{years}
          // Legislative Session" wording appears only inside the dropdown options.
          label={
            legislatureScope ? legislatureLabel : sessionLabel.replace(' Legislative Session', '')
          }
          accessibilityLabel="Filter by session"
          options={sessionOptions}
          selectedValue={legislatureScope ? '__legislature' : sessionSlug}
          active={!sessionIsDefault}
          open={openFilter === 'session'}
          onOpenChange={(next) => setOpenFilter(next ? 'session' : null)}
          onSelect={(value) =>
            value === '__legislature'
              ? updateFilters({ scope: undefined, session: undefined })
              : updateFilters({ scope: undefined, session: value || undefined })
          }
        />
        <OmnibusToggle
          value={omnibusOnly}
          onChange={(value) => updateFilters({ omnibus: value ? '1' : undefined })}
        />
      </View>
      {/* ISSUES heading on its own line above the pills, so every pill row starts
          at the container's left edge. The label separates the 26-issue taxonomy
          from the chamber / status / session / omnibus controls above it. */}
      <View style={styles.issuesBlock}>
        <FilterEyebrow label="ISSUES" />
        <View style={styles.pillRow}>
          {visiblePolicyOptions.map((option) => {
            const selected = selectedIssues.includes(option.value);
            const nextIssues = selected
              ? selectedIssues.filter((issue) => issue !== option.value)
              : [...selectedIssues, option.value];
            return (
              <FilterPill
                key={option.value}
                label={option.label}
                count={option.count}
                active={selected}
                onPress={() => toggleIssue(option.value)}
                onHoverIn={() =>
                  prefetchFilter({ policyAreas: nextIssues.length ? nextIssues : undefined })
                }
              />
            );
          })}
          {hiddenIssueCount > 0 ? (
            <MoreIssuesPill
              expanded={issuesExpanded}
              hiddenCount={hiddenIssueCount}
              onPress={() => setShowAllIssues((value) => !value)}
            />
          ) : null}
        </View>
      </View>
    </>
  );

  // Sort menu: best-match leads (and is default) only while a query is present;
  // "Most tracked" is a roadmap option — inert, shown once (grounded-answers /
  // house rule: never a "coming soon" label, one clear roadmap marker).
  const sortOptions: SortOption[] = [
    ...(hasQuery ? [{ key: 'best', label: 'Best match' }] : []),
    ...BILL_SEARCH_SORT_OPTIONS,
    { key: 'tracked', label: 'Most tracked', roadmap: true },
  ];
  const sortControl = (
    <SortControl
      fitViewport
      showAppliedOrder={!retained}
      onTriggerPointerDown={() => {
        if (!policyAreasQuery.data || !sessionsQuery.data || !metaQuery.data) {
          setPendingAtPress({
            topics: !policyAreasQuery.data,
            session: !sessionsQuery.data,
            date: !metaQuery.data,
          });
        }
      }}
      options={sortOptions}
      value={sortKey}
      onSelect={(key) => updateFilters({ sort: key })}
      open={openFilter === 'sort'}
      onOpenChange={(next) => {
        setPendingAtPress(null);
        setOpenFilter(next ? 'sort' : null);
      }}
    />
  );

  return (
    <SearchPageShell
      openSearchPanel={openFilter === 'sort' ? 'sort' : openFilter ? 'filters' : null}
      openMenu={openMenu}
      onOpenMenuChange={setOpenMenu}
      onNavigate={handleNavigate}
      onHome={() => navigation.navigate('Tabs', { screen: 'Home' })}
      onPrivacy={() => navigation.navigate('Privacy')}
      onTerms={() => navigation.navigate('Terms')}
      hero={
        <SearchHero
          title={BILL_DIRECTORY_HEADING}
          placeholder="Search by keyword or bill number"
          query={queryInput}
          onQueryChange={setQueryInput}
          onSubmit={submitSearch}
          variant="bills"
          helper={<SearchHelperLine />}
          filters={filterRow}
        />
      }
    >
      <View style={oneScreenTall}>
        <FilterChipRow chips={chips} onClearAll={clearFilters} />
        <ResultsHeader
          {...scrollAnchorProps}
          // Null until this read answers, so the line stays blank rather than
          // saying "0 bills" about a Legislature that has 10,491 of them (#1996).
          count={currentResult ? resultCount : null}
          // Singular; ResultsHeader pluralizes it, so one result reads "1 bill".
          noun="bill"
          dataAsOf={pendingAtPress?.date ? undefined : metaQuery.data?.dataAsOf}
          sortControl={bills.length > 0 ? sortControl : undefined}
        />

        {(unavailable || retrying || retained) && (
          <View style={bills.length ? styles.resultNotice : styles.stateBox}>
            <Text style={styles.stateText} accessibilityLiveRegion="polite">
              {billsQuery.isPaused
                ? 'You’re offline. Bills will load when you reconnect.'
                : retrying || !unavailable
                  ? 'Updating bills…'
                  : bills.length
                    ? 'Couldn’t update bills'
                    : 'Couldn’t load bills'}
            </Text>
            {retained && (
              <Text style={styles.stateText}>
                {retained.query
                  ? `Showing previous results for “${retained.query}”`
                  : 'Showing previous results'}
              </Text>
            )}
            {!billsQuery.isPaused && (unavailable || retrying) && (
              <Pressable
                ref={retryRef}
                {...retryHover}
                accessibilityRole="button"
                accessibilityState={{ busy: retrying, disabled: retrying }}
                onPress={() => void retry()}
                style={[
                  styles.retry,
                  retryHovered && !retrying && styles.retryHover,
                  retrying && { opacity: 0.5 },
                ]}
              >
                <Text style={styles.retryText}>Try again</Text>
              </Pressable>
            )}
          </View>
        )}
        {!result && !unavailable && !retrying ? (
          <View style={styles.list} accessible accessibilityLabel="Loading bills">
            {SKELETON_ROWS.map((i) => (
              <Skeleton key={i} width="100%" height={148} radius={t.radii.card} />
            ))}
          </View>
        ) : !result || (!bills.length && unavailable) ? null : bills.length === 0 ? (
          <NoResults
            variant="bills"
            // The chip row already counts the active filters, so the empty state's
            // copy branches off it without needing anything new.
            filterCount={chips.length}
            query={query}
            emptyLegislature={
              legislatureScope && currentSession && previousSession
                ? {
                    total,
                    years: formatLegislativeYearRange(
                      currentSession.yearStart,
                      currentSession.yearEnd,
                    ),
                    previousYears: formatLegislativeYearRange(
                      previousSession.yearStart,
                      previousSession.yearEnd,
                    ),
                    onShowPrevious: () =>
                      updateFilters({ scope: undefined, session: previousSession.slug }),
                  }
                : undefined
            }
            onClear={clearFilters}
          />
        ) : (
          <>
            {/* The page half of the failed-watchlist treatment (#1021). It sits HERE and
              not on the tracked-bills page, which is where the design first scoped it,
              because the notice's own sentence is only true where the bills came from a
              different request: "everything about the bills themselves loaded normally
              — only your saved list is missing". On this screen that is exactly the
              case. On the tracked page it is false — the saved list IS the page, so a
              failure leaves nothing to render, and that screen already shows its own
              full-page message instead. Renders nothing unless a signed-in reader's
              watchlist actually failed. */}
            <TrackedListUnavailableNotice />
            <View style={styles.list}>
              {bills.map((bill) => (
                <BillResultCard
                  key={bill.id}
                  bill={bill}
                  // Editorial "🔥 Hot issue" flag — same list that drives the home
                  // Bill Activity cards (lib/hotIssues.ts). Data-driven, not per-card.
                  hotIssue={isHotIssueBill(bill.id)}
                  tracked={isTracked(bill.id)}
                  onToggleTrack={() => toggleTrack(bill.id, bill.identifier)}
                  // Bill detail now ships as the redesigned mobile screen, so the
                  // card routes there (and roll-calls deep-link to its Votes
                  // section).
                  onPress={() => openResult('BillDetail', { billId: bill.id })}
                  onSponsorPress={(legislatorId) =>
                    openResult('LegislatorProfile', { legislatorId })
                  }
                  onRollCalls={() => openResult('BillDetail', { billId: bill.id, tab: 'votes' })}
                />
              ))}
            </View>
            <Pagination
              page={shownPage}
              totalPages={totalPages}
              hasPrev={shownPage > 1}
              hasNext={totalPages != null ? shownPage < totalPages : hasMore}
              disabled={Boolean(retained)}
              onPrev={() => navigation.setParams({ page: page > 2 ? String(page - 1) : undefined })}
              onNext={() => navigation.setParams({ page: String(page + 1) })}
              onPageChange={onPageChange}
              prevHref={
                !retained && defaultDirectory && page > 1
                  ? directoryPagePath('/bills', page - 1)
                  : undefined
              }
              nextHref={
                !retained && defaultDirectory && totalPages != null && page < totalPages
                  ? directoryPagePath('/bills', page + 1)
                  : undefined
              }
            />
          </>
        )}
      </View>
    </SearchPageShell>
  );
}

const styles = StyleSheet.create({
  // The filter row (with its dropdown menus) sits above the issues block so an
  // open menu overlays the pills instead of being painted behind them.
  filterRow: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 12, zIndex: 2 },
  // 10px from the ISSUES heading down to the pill row; the 18px above the heading
  // comes from the hero's filter-slot gap (searchPieces `filterSlot`).
  issuesBlock: { gap: 10, zIndex: 1 },
  pillRow: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 10 },
  list: { marginTop: 22, gap: 18 },
  resultNotice: { marginTop: 22, alignItems: 'center', gap: 8 },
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
  retry: { paddingHorizontal: 12, minHeight: 44, justifyContent: 'center' },
  retryHover: { backgroundColor: '#eceef1' },
  retryText: { color: t.colors.text.greenOnLight, textDecorationLine: 'underline' },
});
