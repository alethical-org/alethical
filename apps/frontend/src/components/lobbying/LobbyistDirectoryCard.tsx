import { type ReactNode, type Ref } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { GreenLinkArrow } from '../LinkArrow';
import { useHover } from '../billDetail/interactions';
import { LobbyingDonationNotes, LobbyingDonationSelects } from './LobbyingDonationControls';
import { lobbyingDonationAmountParts, recipientCount } from '../../lib/lobbyingDonationDirectory';
import { LOBBYING_DIRECTORY_COPY as copy } from '../../lib/lobbyingDirectoryCopy';
import type {
  LobbyingDirectoryDonations,
  LobbyingDonationSort,
  LobbyingLobbyistListRow,
} from '../../lib/lobbyingTypes';
import { useResponsive } from '../../hooks/useResponsive';
import { linkProps } from '../../navigation/links';
import { theme as t } from '../../theme/tokens';

export interface LobbyistDirectoryCardRow {
  id: string;
  name: string;
  meta: string | null;
  href: string;
  open: () => void;
  amount: LobbyingLobbyistListRow;
}

/**
 * One results card for `/money/lobbying/lobbyists`. The count, Year and Sort by share
 * the card header, so every question the amount column raises is answered directly
 * above the rows it governs. Loading, failure and both empty results keep that header
 * and the amounts note, because they describe the list whatever it currently holds.
 */
export function LobbyistDirectoryCard({
  countLine,
  total,
  pending,
  failed,
  updating = false,
  updateFailed = false,
  resultsRef,
  rows,
  emptyPage,
  firstPageHref,
  onFirstPage,
  onRetry,
  pagination,
  donations,
  donationYear,
  sort,
  requestedYear,
  onYear,
  onSort,
}: {
  countLine: string | null;
  /** Every lobbyist the current name search matched, across all numbered pages. */
  total: number | null;
  pending: boolean;
  failed: boolean;
  updating?: boolean;
  updateFailed?: boolean;
  /** Previous and Next bring this card's top back into view and move focus here. */
  resultsRef?: Ref<View>;
  rows: LobbyistDirectoryCardRow[];
  /** True when this numbered page is empty but the whole result is not. */
  emptyPage: boolean;
  firstPageHref: string;
  onFirstPage: () => void;
  onRetry: () => void;
  pagination: ReactNode;
  donations?: LobbyingDirectoryDonations;
  donationYear?: number | null;
  sort: LobbyingDonationSort;
  requestedYear?: number;
  onYear: (year: string) => void;
  onSort: (sort: string) => void;
}) {
  const { isMobile, isTablet } = useResponsive();
  const settled = !pending && !failed;
  // Keep the controls, source line and grid aligned.
  const inset = isMobile ? 16 : isTablet ? 24 : 28;
  const headerPad = isMobile
    ? { paddingTop: 16, paddingBottom: 14 }
    : isTablet
      ? { paddingTop: 20, paddingBottom: 16 }
      : { paddingTop: 22, paddingBottom: 18 };
  const notePad = isMobile
    ? { paddingTop: 14, paddingBottom: 16 }
    : isTablet
      ? { paddingTop: 16, paddingBottom: 18 }
      : { paddingTop: 18, paddingBottom: 20 };
  return (
    <View>
      <View
        ref={resultsRef}
        tabIndex={-1}
        style={[styles.card, { marginTop: isMobile ? 20 : isTablet ? 24 : 26 }]}
      >
        <View
          style={[
            styles.header,
            headerPad,
            { paddingHorizontal: inset },
            isMobile ? styles.headerStacked : isTablet ? styles.headerTablet : null,
          ]}
        >
          {/* One polite announcement for the whole result, rather than a live
              region around every row. */}
          {countLine ? (
            <Text
              accessibilityRole="header"
              aria-level={2}
              aria-live="polite"
              aria-atomic="true"
              style={[styles.count, isMobile && styles.countMobile]}
            >
              {countLine}
            </Text>
          ) : null}
          <LobbyingDonationSelects
            donations={donations ? { ...donations, year: requestedYear ?? null } : undefined}
            sort={sort}
            requestedYear={requestedYear}
            loading={pending}
            stacked={isMobile}
            gap={isMobile ? 12 : isTablet ? 16 : 20}
            onYear={onYear}
            onSort={onSort}
          />
        </View>
        <View
          style={{
            paddingHorizontal: inset,
            minHeight: updating || updateFailed ? 44 : 0,
            flexDirection: 'row',
            alignItems: 'center',
            gap: 12,
          }}
        >
          <Text
            role={updateFailed ? 'alert' : 'status'}
            aria-live="polite"
            style={[styles.emptyWhy, { marginTop: 0, flex: 1 }]}
          >
            {updateFailed
              ? 'Couldn’t update results. Previous results are still shown.'
              : updating
                ? 'Updating results. Previous results are still shown.'
                : ''}
          </Text>
          {updateFailed ? (
            <Pressable
              accessibilityRole="button"
              onPress={onRetry}
              style={[styles.retry, { marginTop: 0, flexShrink: 0 }]}
            >
              <Text style={styles.retryText}>{copy.retry}</Text>
            </Pressable>
          ) : null}
        </View>
        <View style={[styles.notes, notePad, { paddingHorizontal: inset }]}>
          <LobbyingDonationNotes
            donations={donations}
            settled={settled}
            total={total}
            measure={isMobile ? undefined : isTablet ? 640 : 720}
          />
        </View>
        {pending ? (
          <View aria-busy style={[styles.body, { paddingHorizontal: inset }]}>
            {[0, 1, 2].map((slot) => (
              <View key={slot} aria-hidden style={styles.placeholder} />
            ))}
          </View>
        ) : failed ? (
          <View style={[styles.body, { paddingHorizontal: inset }]}>
            <Text accessibilityRole="alert" style={styles.failure}>
              {copy.lobbyists.unavailable}
            </Text>
            <Pressable accessibilityRole="button" onPress={onRetry} style={styles.retryButton}>
              <Text style={styles.retryText}>{copy.retry}</Text>
            </Pressable>
          </View>
        ) : rows.length === 0 ? (
          <View style={[styles.body, { paddingHorizontal: inset }]}>
            <Text style={[styles.emptyTitle, isMobile && styles.emptyTitleMobile]}>
              {emptyPage ? copy.emptyPage : copy.lobbyists.empty}
            </Text>
            {emptyPage ? (
              <Pressable {...linkProps(firstPageHref, onFirstPage)} style={styles.retry}>
                <Text style={styles.retryText}>{copy.firstPage}</Text>
              </Pressable>
            ) : (
              <Text style={styles.emptyWhy}>{copy.noMatchWhy}</Text>
            )}
          </View>
        ) : (
          <View role="list" style={[styles.grid, { paddingHorizontal: inset }]}>
            {rows.map((row) => (
              <DirectoryRow
                key={row.id}
                row={row}
                year={donationYear}
                width={isMobile ? '100%' : isTablet ? '49%' : '32%'}
              />
            ))}
          </View>
        )}
      </View>
      {pagination}
    </View>
  );
}

function DirectoryRow({
  row,
  year,
  width,
}: {
  row: LobbyistDirectoryCardRow;
  year?: number | null;
  width: `${number}%`;
}) {
  const [hovered, hover] = useHover();
  const parts = lobbyingDonationAmountParts(row.amount, year);
  const count = recipientCount(row.amount.recipient_count);
  return (
    <View role="listitem" style={{ width }}>
      <Pressable
        {...linkProps(row.href, row.open)}
        {...hover}
        style={[styles.row, hovered && styles.rowHovered]}
      >
        <View style={styles.nameCell}>
          <Text style={styles.name}>{row.name}</Text>
          <GreenLinkArrow />
        </View>
        <Text style={styles.meta}>
          {[`Registration ${row.id}`, row.meta].filter(Boolean).join(' · ')}
        </Text>
        <View style={styles.figures}>
          <Text style={styles.amount}>
            {parts.figure ? (
              <>
                <Text style={styles.amountFigure}>{parts.figure}</Text>
                {` ${parts.tail}`}
              </>
            ) : (
              parts.message
            )}
          </Text>
          {count ? <Text style={styles.meta}>{count}</Text> : null}
        </View>
      </Pressable>
    </View>
  );
}

const divider = 'rgba(17,21,15,0.08)';
const blockDivider = 'rgba(17,21,15,0.09)';
const styles = StyleSheet.create({
  card: {
    backgroundColor: '#fff',
    borderWidth: 1,
    borderColor: blockDivider,
    borderRadius: 16,
    boxShadow: '0 1px 2px rgba(17,21,15,0.04), 0 12px 28px rgba(17,21,15,0.05)',
  },
  // The choice list opens out of the header and over the notes below it, so the
  // header stacks above its siblings. The card cannot clip its own overflow,
  // which is why the last row rounds its own corners instead.
  header: {
    zIndex: 2,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 20,
    flexWrap: 'wrap',
  },
  headerTablet: { flexDirection: 'column', alignItems: 'flex-start', gap: 14 },
  headerStacked: { flexDirection: 'column', alignItems: 'stretch', gap: 14 },
  count: {
    color: '#11150f',
    fontFamily: t.typography.body,
    fontVariant: ['tabular-nums'],
    fontSize: 17,
    lineHeight: 25,
    fontWeight: '800',
    minWidth: 0,
    flexShrink: 1,
  },
  countMobile: { fontSize: 16, lineHeight: 24 },
  notes: { borderTopWidth: 1, borderTopColor: blockDivider },
  body: { paddingTop: 18, paddingBottom: 24, borderTopWidth: 1, borderTopColor: divider },
  placeholder: {
    height: 44,
    marginBottom: 12,
    borderRadius: 10,
    backgroundColor: '#f1f3f1',
  },
  failure: {
    color: '#11150f',
    fontFamily: t.typography.body,
    fontSize: 17,
    lineHeight: 26,
    fontWeight: '700',
    maxWidth: 640,
  },
  retry: { minHeight: 44, alignSelf: 'flex-start', justifyContent: 'center', marginTop: 12 },
  retryButton: {
    minHeight: 48,
    alignSelf: 'flex-start',
    justifyContent: 'center',
    marginTop: 16,
    paddingHorizontal: 20,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: 'rgba(17,21,15,0.18)',
    backgroundColor: '#fff',
  },
  retryText: {
    color: t.colors.text.primary,
    fontFamily: t.typography.body,
    fontSize: 16,
    fontWeight: '700',
  },
  emptyTitle: {
    color: '#11150f',
    fontFamily: t.typography.title,
    fontSize: 22,
    lineHeight: 30,
    fontWeight: '800',
    letterSpacing: -0.2,
  },
  emptyTitleMobile: { fontSize: 20, lineHeight: 28 },
  emptyWhy: {
    marginTop: 9,
    maxWidth: 680,
    color: '#4f5651',
    fontFamily: t.typography.body,
    fontSize: 15,
    lineHeight: 23,
  },
  grid: { flexDirection: 'row', flexWrap: 'wrap', columnGap: '2%', rowGap: 14, paddingBottom: 24 },
  row: {
    flex: 1,
    flexDirection: 'column',
    padding: 16,
    borderRadius: 12,
    borderColor: 'rgba(17,21,15,0.15)',
    borderWidth: 1,
    gap: 5,
  },
  rowHovered: { backgroundColor: '#f4f7f5', borderColor: t.colors.text.greenOnLight },
  figures: { marginTop: 'auto', borderTopWidth: 1, borderTopColor: divider, paddingTop: 8 },
  nameCell: {
    minWidth: 0,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
  },
  name: {
    color: '#11150f',
    fontFamily: t.typography.body,
    fontVariant: ['tabular-nums'],
    fontSize: 17,
    lineHeight: 25,
    fontWeight: '700',
    minWidth: 0,
    flexShrink: 1,
    // One long unbroken name must break rather than push the fixed columns out of
    // line down the whole page.
    ...({ overflowWrap: 'anywhere' } as object),
  },
  meta: {
    color: '#4f5651',
    fontFamily: t.typography.body,
    fontVariant: ['tabular-nums'],
    fontSize: 15.5,
    fontWeight: '500',
    lineHeight: 22,
  },

  amount: {
    color: '#4f5651',
    fontFamily: t.typography.body,
    fontVariant: ['tabular-nums'],
    fontSize: 15.5,
    lineHeight: 23,
  },
  amountFigure: { color: t.colors.text.greenOnLight, fontSize: 19, fontWeight: '800' },
});
