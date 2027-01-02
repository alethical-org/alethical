import { useQuery } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError, publicApiRequest, toParty } from '../../data/api';
import { useResponsive } from '../../hooks/useResponsive';
import { compareLegislatorNames } from '../../lib/directoryPagination';
import {
  deriveLegislatorRosterHeader,
  type LegislatorPartyFilter,
} from '../../lib/legislatorRosterHeader';
import { deriveLegislatorEmptyState, isLegislatorPortraitEager } from '../../lib/legislatorSearch';
import {
  countOrAbsent,
  filterIncomingLegislators,
  incomingDeparture,
  PENDING_ROSTER_MESSAGE,
  readableIncomingRoster,
  rosterDate,
  rosterPhotoUrl,
  type IncomingLegislatorRoster,
} from '../../lib/legislatorRosterViews';
import { isISODate } from '../../lib/shortPostCalculations';
import { linkProps, routePath } from '../../navigation/links';
import { theme as t } from '../../theme/tokens';
import { useHover, useUnavailableControl } from '../billDetail/interactions';
import { legislatorGrid, LegislatorResultCard } from './LegislatorResultCard';
import { Skeleton } from '../Skeleton';
import {
  type ChamberFilter,
  NoResults,
  Pagination,
  ResultsHeader,
  type RosterNoteLine,
} from './searchPieces';

const PAGE_SIZE = 20;
const SKELETON_CARDS = [0, 1, 2, 3, 4, 5];

export type RosterChamberCounts = Record<ChamberFilter, number>;

interface PastLegislator {
  id: string;
  slug: string;
  name: string;
  chamber: 'house' | 'senate';
  district: string;
  photo_url?: string | null;
  party?: string | null;
  start_date: string | null;
  end_date: string | null;
  later_service?: boolean;
  bill_count?: number | null;
}

function readablePastMember(member: PastLegislator) {
  return (
    member &&
    typeof member.id === 'string' &&
    member.id.trim() &&
    typeof member.slug === 'string' &&
    // Stored profile slugs preserve Unicode letters and numbers. Lowercasing
    // a letter may also add a combining mark, as in İ -> i + dot.
    /^[\p{L}\p{N}][\p{L}\p{N}\p{M}]*(?:-[\p{L}\p{N}][\p{L}\p{N}\p{M}]*)*$/u.test(member.slug) &&
    typeof member.name === 'string' &&
    member.name.trim() &&
    (member.chamber === 'house' || member.chamber === 'senate') &&
    typeof member.district === 'string' &&
    member.district.trim() &&
    (member.party == null || typeof member.party === 'string') &&
    (member.start_date == null ||
      (typeof member.start_date === 'string' && isISODate(member.start_date))) &&
    (member.end_date == null ||
      (typeof member.end_date === 'string' && isISODate(member.end_date))) &&
    countOrAbsent(member.bill_count) &&
    !('record_url' in member)
  );
}

export function useIncomingLegislatorRoster() {
  return useQuery({
    queryKey: ['incoming-legislator-roster'],
    queryFn: async ({ signal }) => {
      const roster = (
        await publicApiRequest<{ data: IncomingLegislatorRoster | null }>(
          '/legislator-rosters/incoming',
          signal,
        )
      ).data;
      if (!readableIncomingRoster(roster)) throw new Error('Unreadable incoming roster');
      return roster;
    },
    refetchOnWindowFocus: true,
    staleTime: 0,
    retry: false,
  });
}

export function RosterReadError({
  offline,
  retry,
  retained = false,
  busy = false,
}: {
  offline: boolean;
  retry: () => void;
  retained?: boolean;
  busy?: boolean;
}) {
  const [hovered, hover] = useHover();
  const retryRef = useUnavailableControl(busy, { busy: true, blockFocus: false });
  return (
    <View style={styles.list}>
      <Text style={styles.status} accessibilityLiveRegion="polite">
        {offline
          ? 'You’re offline. Legislators will load when you reconnect.'
          : busy
            ? 'Updating legislators…'
            : retained
              ? 'Couldn’t update legislators'
              : 'Couldn’t load legislators'}
      </Text>
      {!offline && (
        <Pressable
          ref={retryRef}
          {...hover}
          accessibilityRole="button"
          accessibilityState={{ busy, disabled: busy }}
          onPress={() => {
            if (!busy) retry();
          }}
          style={[styles.item, hovered && !busy && styles.retryHover, busy && { opacity: 0.5 }]}
        >
          <Text style={styles.link}>Try again</Text>
        </Pressable>
      )}
    </View>
  );
}

export function LegislatorRosterViews({
  mode,
  incoming,
  query,
  chamber,
  party,
  onCounts,
  onClear,
  page,
  onPage,
  onPageChange,
  scrollAnchorProps,
  currentHref,
  profileTab,
  onCurrent,
  onProfile,
}: {
  mode: 'past' | 'incoming';
  incoming: ReturnType<typeof useIncomingLegislatorRoster>;
  query: string;
  chamber: ChamberFilter;
  party: LegislatorPartyFilter;
  /** Counts for the chamber choices above the list, or null while unknown. */
  onCounts: (mode: 'past' | 'incoming', counts: RosterChamberCounts | null) => void;
  onClear: (action: 'Clear search' | 'Clear filters' | 'Clear all') => void;
  page: number;
  onPage: (page: number) => void;
  onPageChange: () => void;
  scrollAnchorProps: { nativeID: string };
  currentHref: string;
  profileTab?: 'money';
  onCurrent: () => void;
  onProfile: (slug: string) => void;
}) {
  const { isDesktop } = useResponsive();
  // One list is a search plus its filters. Changing any of them starts a new one.
  const lookup = JSON.stringify([query, chamber, party]);
  const [pastPin, setPastPin] = useState<{ lookup: string; page: number; version: string }>();
  const [restart, setRestart] = useState<{ revision: number; lookup?: string }>({ revision: 0 });
  const restarting = mode === 'past' && restart.lookup === lookup;
  const returningToFirstPage = restarting && page !== 1;
  const [invalidatedVersions, setInvalidatedVersions] = useState(() => new Set<string>());
  const version = pastPin?.lookup === lookup && pastPin.page !== page ? pastPin.version : undefined;
  // A copied address starts its own list. Pages reached from it use the version
  // of that first read, so a change between reads cannot shift members across pages.
  const past = useQuery({
    queryKey: ['past-legislator-roster', query, chamber, party, page, version, restart.revision],
    queryFn: async ({ signal }) => {
      const params = new URLSearchParams({
        q: query.trim(),
        limit: String(PAGE_SIZE),
        offset: String((page - 1) * PAGE_SIZE),
      });
      if (chamber !== 'All') params.set('chamber', chamber.toLowerCase());
      if (party !== 'All') params.set('party', party);
      if (version) params.set('version', version);
      const result = (
        await publicApiRequest<{
          data: {
            members: PastLegislator[];
            total: number;
            version: string;
            chamber_counts?: { house: number; senate: number };
          };
        }>(`/legislator-rosters/past?${params}`, signal)
      ).data;
      if (
        !Array.isArray(result?.members) ||
        typeof result.version !== 'string' ||
        !/^[0-9a-f]{16}$/.test(result.version) ||
        (version !== undefined && result.version !== version) ||
        !result.members.every(readablePastMember) ||
        // A server that did not read the filters must not pass off every member
        // as the chosen few.
        ((chamber !== 'All' || party !== 'All') && !result.chamber_counts) ||
        (result.chamber_counts != null &&
          ![result.chamber_counts.house, result.chamber_counts.senate].every(
            (count) => Number.isSafeInteger(count) && count >= 0,
          )) ||
        new Set(result.members.map((member) => member.id)).size !== result.members.length ||
        !Number.isSafeInteger(result.total) ||
        result.total < 0 ||
        result.members.length !==
          Math.min(PAGE_SIZE, Math.max(0, result.total - (page - 1) * PAGE_SIZE))
      ) {
        throw new Error('Incomplete past roster');
      }
      return { ...result, query, lookup, page };
    },
    retry: false,
    enabled: mode === 'past' && !returningToFirstPage,
  });
  const conflict =
    mode === 'past' &&
    past.error instanceof ApiError &&
    past.error.status === 409 &&
    past.error.problem === 'records-changed';
  useEffect(() => {
    if (!conflict || !version) return;
    setInvalidatedVersions((held) => (held.has(version) ? held : new Set(held).add(version)));
  }, [conflict, version]);
  const cachedVersionInvalidated = past.data && invalidatedVersions.has(past.data.version);
  const pastChanged = mode === 'past' && (conflict || cachedVersionInvalidated);
  const pastData = pastChanged ? undefined : past.data;
  useEffect(() => {
    if (restart.lookup !== undefined && restart.lookup !== lookup) {
      setRestart({ revision: restart.revision });
    }
    if (mode !== 'past' || !pastData || version || returningToFirstPage) return;
    setPastPin({ lookup, page, version: pastData.version });
    if (restart.lookup === lookup) setRestart({ revision: restart.revision });
  }, [mode, pastData, version, returningToFirstPage, lookup, page, restart]);
  // A copied page may have disappeared as service records changed.
  const lastPastPage = Math.max(1, Math.ceil((pastData?.total ?? 0) / PAGE_SIZE));
  const pastPageMissing = mode === 'past' && past.isSuccess && !pastChanged && page > lastPastPage;
  useEffect(() => {
    if (pastPageMissing) onPage(lastPastPage);
  }, [pastPageMissing, lastPastPage, onPage]);
  const read = mode === 'past' ? past : incoming;
  // Past reads are remote. Keep the last successful page, with its own
  // query and page number, while a new lookup loads or needs a retry.
  const [previous, setPrevious] = useState<typeof past.data>();
  useEffect(() => {
    if (pastData && !pastPageMissing) setPrevious(pastData);
  }, [pastData, pastPageMissing]);
  const held =
    mode === 'past' &&
    !pastData &&
    !restarting &&
    previous &&
    !invalidatedVersions.has(previous.version)
      ? previous
      : undefined;
  const shownPast = pastData ?? held;
  const unavailable = read.isError || read.isPaused;
  const roster = incoming.data;
  const incomingHeader =
    mode === 'incoming' && roster
      ? deriveLegislatorRosterHeader(
          filterIncomingLegislators(roster.members, query).map((member) => ({
            name: member.name,
            chamber: member.chamber === 'house' ? 'House' : 'Senate',
            party: toParty(member.party),
            member,
          })),
          {
            chamber,
            party,
            query,
            queryInput: query,
            sessionSlug: '',
            currentSessionSlug: undefined,
            rosterLoaded: true,
          },
        )
      : undefined;
  const pastCounts = mode === 'past' ? pastData?.chamber_counts : undefined;
  const all =
    incomingHeader?.chamberCounts.All ?? (pastCounts && pastCounts.house + pastCounts.senate);
  const house = incomingHeader?.chamberCounts.House ?? pastCounts?.house;
  const senate = incomingHeader?.chamberCounts.Senate ?? pastCounts?.senate;
  useEffect(() => {
    onCounts(
      mode,
      all === undefined || house === undefined || senate === undefined
        ? null
        : { All: all, House: house, Senate: senate },
    );
  }, [mode, all, house, senate, onCounts]);
  if (pastPageMissing || returningToFirstPage) {
    return <LoadingCards />;
  }
  if (pastChanged) {
    return (
      <View style={styles.list}>
        <Text style={styles.status} accessibilityLiveRegion="polite">
          These records changed. Reload the list.
        </Text>
        <Pressable
          accessibilityRole="button"
          style={styles.item}
          onPress={() => {
            setPastPin(undefined);
            setRestart(({ revision }) => ({ revision: revision + 1, lookup }));
            onPage(1);
          }}
        >
          <Text style={styles.link}>Reload list</Text>
        </Pressable>
      </View>
    );
  }
  if (unavailable && !held && !read.data) {
    return <RosterReadError offline={read.isPaused} retry={read.refetch} />;
  }

  const departure = roster ? incomingDeparture(roster) : null;
  const matching = (incomingHeader?.displayedOfficeholders ?? [])
    .slice()
    .sort(compareLegislatorNames)
    .map(({ member }) => member);
  const total = mode === 'incoming' ? matching.length : (shownPast?.total ?? 0);
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const shownPage = mode === 'incoming' ? Math.min(page, totalPages) : (shownPast?.page ?? page);
  const first = (shownPage - 1) * PAGE_SIZE;
  const members =
    mode === 'incoming' ? matching.slice(first, first + PAGE_SIZE) : (shownPast?.members ?? []);

  if (mode === 'incoming' && roster?.status === 'pending' && !roster.members.length) {
    return (
      <Text style={styles.status} accessibilityLiveRegion="polite">
        {PENDING_ROSTER_MESSAGE}
      </Text>
    );
  }
  if (mode === 'incoming' && !roster && !read.isPending) {
    return (
      <Pressable {...linkProps(currentHref, onCurrent)} style={styles.item}>
        <Text style={styles.link}>See the roster on Current Legislators</Text>
      </Pressable>
    );
  }
  const loading = read.isPending && !held;
  const notes: RosterNoteLine[] =
    mode === 'past'
      ? [{ text: 'This list doesn’t cover all of Minnesota history' }]
      : roster
        ? [
            {
              linkText: 'Minnesota Legislative Reference Library',
              href: roster.source_url,
              text: `, checked ${rosterDate(roster.checked_on)}`,
            },
            ...(departure ? [{ linkText: departure.text, href: departure.href }] : []),
          ]
        : [];
  const emptyState = deriveLegislatorEmptyState({ query, chamber, party, hasSessionData: true });
  return (
    <View>
      {mode === 'incoming' && roster?.status === 'pending' && (
        <Text style={[styles.status, styles.statusAbove]} accessibilityLiveRegion="polite">
          {PENDING_ROSTER_MESSAGE}
        </Text>
      )}
      <ResultsHeader
        {...scrollAnchorProps}
        count={(read.isPending || unavailable) && read.data == null && !held ? null : total}
        noun={mode === 'past' ? 'past legislator' : 'legislator'}
        detail={
          mode === 'incoming' && roster?.status === 'scheduled'
            ? `scheduled to take office ${rosterDate(roster.term_start)}`
            : undefined
        }
        sortLabel="Sorted by name (A–Z)"
        dataAsOf={undefined}
        uniformDetails
        rosterNote={loading ? undefined : notes}
      />
      {unavailable && <RosterReadError offline={read.isPaused} retry={read.refetch} />}
      {held && (
        <Text style={[styles.status, styles.statusBelow]} accessibilityLiveRegion="polite">
          {unavailable ? '' : 'Updating results… '}
          {held.query ? `Showing previous results for “${held.query}”` : 'Showing previous results'}
        </Text>
      )}
      {loading ? (
        <LoadingCards />
      ) : !held && !unavailable && members.length === 0 ? (
        emptyState ? (
          <NoResults
            variant="legislators"
            legislatorState={emptyState}
            onClear={() => onClear(emptyState.action)}
          />
        ) : (
          <Text style={[styles.status, styles.statusBelow]} accessibilityLiveRegion="polite">
            No legislators are on this list yet
          </Text>
        )
      ) : null}
      {members.length > 0 && (
        <View style={legislatorGrid.grid}>
          {members.map((member, index) => {
            const incomingMember = 'record_url' in member;
            const id = incomingMember ? member.member_id : member.id;
            const slug = incomingMember ? (member.profile_slug ?? undefined) : member.slug;
            const district = incomingMember ? member.district_code : member.district;
            return (
              <View
                key={id}
                style={isDesktop ? legislatorGrid.gridItem : legislatorGrid.gridItemMobile}
              >
                <LegislatorResultCard
                  legislator={{
                    id,
                    slug,
                    name: member.name,
                    chamber: member.chamber === 'house' ? 'House' : 'Senate',
                    district: district.replace(/^0/, ''),
                    party: toParty(member.party),
                    photoUrl: rosterPhotoUrl(member.photo_url),
                    standing: incomingMember ? 'incoming' : 'past',
                    laterService: !incomingMember && member.later_service === true,
                    termEnd:
                      !incomingMember && member.end_date ? rosterDate(member.end_date) : undefined,
                    billCount: member.bill_count,
                    recordUrl: incomingMember && !slug ? member.record_url : undefined,
                  }}
                  portraitEager={isLegislatorPortraitEager(index, isDesktop)}
                  profileTab={profileTab}
                  onPress={slug ? () => onProfile(slug) : undefined}
                />
              </View>
            );
          })}
        </View>
      )}
      {totalPages > 1 && (
        <Pagination
          page={shownPage}
          totalPages={totalPages}
          hasPrev={!held && shownPage > 1}
          hasNext={!held && shownPage < totalPages}
          disabled={mode === 'past' && (unavailable || past.isFetching || !pastPin)}
          onPrev={() => onPage(shownPage - 1)}
          onNext={() => onPage(shownPage + 1)}
          onPageChange={onPageChange}
        />
      )}
    </View>
  );
}

// The same placeholder cards Current shows, so the page keeps its shape.
function LoadingCards() {
  const { isDesktop } = useResponsive();
  return (
    <View style={legislatorGrid.grid} accessible accessibilityLabel="Loading legislators">
      {SKELETON_CARDS.map((i) => (
        <View key={i} style={isDesktop ? legislatorGrid.gridItem : legislatorGrid.gridItemMobile}>
          <Skeleton width="100%" height={132} radius={t.radii.card} />
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  list: { gap: 8, marginTop: 16 },
  status: {
    fontFamily: t.typography.body,
    fontSize: 15,
    lineHeight: 22,
    color: t.colors.text.secondary,
  },
  statusAbove: { marginBottom: 20 },
  statusBelow: { marginTop: 16 },
  item: { minHeight: 44, justifyContent: 'center', gap: 4, paddingVertical: 6 },
  retryHover: { backgroundColor: '#eceef1' },
  link: {
    fontFamily: t.typography.body,
    fontSize: 15,
    fontWeight: t.fontWeights.semibold,
    color: t.colors.text.greenOnLight,
    textDecorationLine: 'underline',
  },
});
