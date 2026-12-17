import { useQuery } from '@tanstack/react-query';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { publicApiRequest } from '../../data/api';
import {
  filterIncomingLegislators,
  PENDING_ROSTER_MESSAGE,
  rosterDate,
  rosterSeat,
  type IncomingLegislatorRoster,
} from '../../lib/legislatorRosterViews';
import { linkProps, routePath } from '../../navigation/links';
import { theme as t } from '../../theme/tokens';
import { Pagination, ResultsHeader } from './searchPieces';

const PAGE_SIZE = 20;

interface PastLegislator {
  id: string;
  slug: string;
  name: string;
  chamber: 'house' | 'senate';
  district: string;
  start_date: string | null;
  end_date: string | null;
}

export function useIncomingLegislatorRoster() {
  return useQuery({
    queryKey: ['incoming-legislator-roster'],
    queryFn: async ({ signal }) =>
      (
        await publicApiRequest<{ data: IncomingLegislatorRoster | null }>(
          '/legislator-rosters/incoming',
          signal,
        )
      ).data,
    refetchOnWindowFocus: true,
  });
}

export function LegislatorRosterViews({
  mode,
  incoming,
  query,
  page,
  onPage,
  onPageChange,
  scrollAnchorProps,
  onCurrent,
  onProfile,
}: {
  mode: 'past' | 'incoming';
  incoming: ReturnType<typeof useIncomingLegislatorRoster>;
  query: string;
  page: number;
  onPage: (page: number) => void;
  onPageChange: () => void;
  scrollAnchorProps: { nativeID: string };
  onCurrent: () => void;
  onProfile: (slug: string) => void;
}) {
  const past = useQuery({
    queryKey: ['past-legislator-roster', query, page],
    queryFn: async ({ signal }) => {
      const params = new URLSearchParams({
        q: query.trim(),
        limit: String(PAGE_SIZE),
        offset: String((page - 1) * PAGE_SIZE),
      });
      return (
        await publicApiRequest<{ data: { members: PastLegislator[]; total: number } }>(
          `/legislator-rosters/past?${params}`,
          signal,
        )
      ).data;
    },
    enabled: mode === 'past',
  });
  const read = mode === 'past' ? past : incoming;
  if (read.isError) {
    return (
      <View style={styles.list}>
        <Text accessibilityLiveRegion="polite">Couldn’t load legislators</Text>
        <Pressable
          accessibilityRole="button"
          onPress={() => void read.refetch()}
          style={styles.item}
        >
          <Text style={styles.link}>Try again</Text>
        </Pressable>
      </View>
    );
  }

  const roster = incoming.data;
  const matching =
    mode === 'incoming' ? filterIncomingLegislators(roster?.members ?? [], query) : [];
  const first = (page - 1) * PAGE_SIZE;
  const members =
    mode === 'incoming' ? matching.slice(first, first + PAGE_SIZE) : (past.data?.members ?? []);
  const total = mode === 'incoming' ? matching.length : (past.data?.total ?? 0);
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  if (mode === 'incoming' && !roster && !read.isPending) {
    return (
      <Pressable {...linkProps(routePath.legislators(), onCurrent)} style={styles.item}>
        <Text style={styles.link}>See the roster on Current Legislators</Text>
      </Pressable>
    );
  }
  return (
    <View style={styles.list}>
      {mode === 'incoming' && roster && (
        <>
          <Text>
            {roster.status === 'pending'
              ? PENDING_ROSTER_MESSAGE
              : `Scheduled to take office ${rosterDate(roster.term_start)}. Check Current Legislators for who is serving.`}
          </Text>
          <Text>
            <Text {...linkProps(roster.source_url)} style={styles.link}>
              Minnesota Legislative Reference Library
            </Text>
            {` · Checked on ${rosterDate(roster.checked_on)}`}
          </Text>
        </>
      )}
      <ResultsHeader
        {...scrollAnchorProps}
        count={read.isPending ? null : total}
        noun="legislator"
        sortLabel="Sorted by name (A–Z)"
        dataAsOf={undefined}
      />
      {read.isPending ? (
        <Text accessibilityLiveRegion="polite">Loading legislators…</Text>
      ) : (
        members.length === 0 && (
          <Text accessibilityLiveRegion="polite">No legislators match your search</Text>
        )
      )}
      {members.map((member) => {
        const incomingMember = 'record_url' in member;
        return (
          <View key={incomingMember ? member.member_id : member.id} style={styles.item}>
            <Text
              {...(incomingMember
                ? linkProps(member.record_url)
                : linkProps(routePath.legislator(member.slug), () => onProfile(member.slug)))}
              style={styles.link}
            >
              {member.name}
            </Text>
            <Text>
              {rosterSeat(member.chamber, incomingMember ? member.district_code : member.district)}
              {incomingMember
                ? member.party && ` · ${member.party}`
                : member.end_date
                  ? ` · Term ended ${rosterDate(member.end_date)}`
                  : ' · Term end date unavailable'}
            </Text>
          </View>
        );
      })}
      {totalPages > 1 && (
        <Pagination
          page={page}
          totalPages={totalPages}
          hasPrev={page > 1}
          hasNext={page < totalPages}
          onPrev={() => onPage(page - 1)}
          onNext={() => onPage(page + 1)}
          onPageChange={onPageChange}
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  list: { gap: 8, marginTop: 16 },
  item: { minHeight: 44, justifyContent: 'center', gap: 4, paddingVertical: 6 },
  link: { color: t.colors.text.greenOnLight, textDecorationLine: 'underline' },
});
