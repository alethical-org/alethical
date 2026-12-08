import { paymentSourceCopyLines } from '../../lib/paymentCopyDates';
import { formatMoney } from '../../lib/moneyFormat';
import { useReturnPageName, forgetReturnPageName } from '../../navigation/returnDestination';
import { useEffect, useState, type ReactNode } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { GoBackLink } from '../../components/GoBackLink';
import { SearchPageShell } from '../../components/search/searchPieces';
import { ApiError } from '../../data/api';
import { getDataStatusFromApi } from '../../data/siteMetricsApi';
import { useAdminAccess } from '../../hooks/useAdminAccess';
import { useResponsive } from '../../hooks/useResponsive';
import { leadershipDate, type DataStatus } from '../../lib/leadershipMetrics';
import {
  LEGISLATOR_ROSTER_NOTE_TEXT,
  LEGISLATOR_SEAT_SOURCE_TEXT,
} from '../../lib/legislatorRosterHeader';
import { useDocumentTitle } from '../../navigation/documentTitle';
import type { MenuKey } from '../../navigation/ia';
import { routePath } from '../../navigation/links';
import { navigateTopNavItem } from '../../navigation/topNavRoutes';
import type { RootScreenProps } from '../../navigation/types';
import { useAuth } from '../../providers/AuthProvider';
import { useSignInModal } from '../../providers/signInModalContext';
import { fieldFocusRing, useFieldFocus } from '../../theme/fieldFocus';
import { theme as t } from '../../theme/tokens';

function Action({ label, onPress }: { label: string; onPress: () => void }) {
  const { focused, focusProps } = useFieldFocus();
  return (
    <Pressable
      accessibilityRole="button"
      onPress={onPress}
      {...focusProps}
      style={[styles.button, ...fieldFocusRing(focused)]}
    >
      <Text style={styles.buttonText}>{label}</Text>
    </Pressable>
  );
}
function Message({ children, retry }: { children: ReactNode; retry?: () => void }) {
  return (
    <View style={styles.state} accessibilityLiveRegion="polite">
      <Text style={styles.body}>{children}</Text>
      {retry ? <Action label="Retry" onPress={retry} /> : null}
    </View>
  );
}
function Card({ title, children }: { title: string; children: ReactNode }) {
  const { isDesktop } = useResponsive();
  return (
    <View style={[styles.card, isDesktop && styles.cardWide]}>
      <Text accessibilityRole="header" aria-level={2} style={styles.h2}>
        {title}
      </Text>
      {children}
    </View>
  );
}
function Row({
  label,
  value,
  note,
  last,
}: {
  label: string;
  value: number | string;
  note?: string;
  last?: boolean;
}) {
  return (
    <View style={[styles.row, last && styles.lastRow]}>
      <View style={styles.rowTop}>
        <Text style={styles.label}>{label}</Text>
        <Text style={styles.value}>
          {typeof value === 'number' ? value.toLocaleString('en-US') : value}
        </Text>
      </View>
      {note ? <Text style={styles.note}>{note}</Text> : null}
    </View>
  );
}

/** Mounted only for this allowed account and token; never stored in a shared query cache. */
function PrivateMetrics({ accessToken }: { accessToken: string }) {
  const [attempt, setAttempt] = useState(0);
  const [loaded, setLoaded] = useState<{
    attempt: number;
    result: DataStatus | null;
    restricted: boolean;
  } | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    setLoaded(null);
    void getDataStatusFromApi(accessToken, controller.signal).then(
      (result) => {
        if (!controller.signal.aborted) setLoaded({ attempt, result, restricted: false });
      },
      (error: unknown) => {
        if (!controller.signal.aborted)
          setLoaded({
            attempt,
            result: null,
            restricted: error instanceof ApiError && error.status === 403,
          });
      },
    );
    return () => controller.abort();
  }, [accessToken, attempt]);
  const current = loaded?.attempt === attempt ? loaded : null;
  useEffect(() => {
    if (current?.restricted) forgetReturnPageName('/admin/operations');
  }, [current?.restricted]);
  if (!current) return <Message>Loading Data status…</Message>;
  if (current.restricted)
    return <Message>Restricted access. This account cannot view Data status.</Message>;
  if (!current.result)
    return (
      <Message retry={() => setAttempt((v) => v + 1)}>
        Data status is unavailable. Try again.
      </Message>
    );
  const { operations, errors, asOf } = current.result;
  const costs = operations?.costs.billSummaryLoggedCost;
  return (
    <View style={styles.content}>
      <View style={styles.toolbar}>
        <Text style={styles.note}>Updated {leadershipDate(asOf)}</Text>
        <Action label="Refresh" onPress={() => setAttempt((v) => v + 1)} />
      </View>
      <View style={styles.grid}>
        <Card title="Records Alethical holds">
          {!operations ? (
            <Message>{errors.operations}</Message>
          ) : (
            <>
              <Row label="Stored bills" value={operations.corpus.bills} />
              <Row
                label="Legislator records, current and former"
                value={operations.corpus.legislators}
              />
              <Row
                label="Currently serving"
                value={operations.corpus.current_legislators}
                note={`${LEGISLATOR_SEAT_SOURCE_TEXT} ${LEGISLATOR_ROSTER_NOTE_TEXT}`}
              />
              <Row label="Stored legislative committees" value={operations.corpus.committees} />
              <Text style={styles.note}>{operations.corpus.scope}</Text>
              <Row
                label="Share of official records held"
                value="Unavailable"
                note={operations.corpus.coveragePercentage.reason}
              />
              <Text style={styles.note}>
                Current database records. Updated {leadershipDate(operations.fetchedAt)}.
              </Text>
            </>
          )}
        </Card>
        <Card title="Source checks and published data">
          {!operations ? (
            <Message>{errors.operations}</Message>
          ) : (
            operations.freshness.map((source, index) => (
              <View
                key={source.source}
                style={[styles.row, index === operations.freshness.length - 1 && styles.lastRow]}
              >
                <Text accessibilityRole="header" aria-level={3} style={styles.label}>
                  {source.source}
                </Text>
                <Text style={styles.body}>
                  Latest successful check: {leadershipDate(source.lastSucceededAt)}
                </Text>
                <Text style={styles.note}>{source.meaning}</Text>
                {source.unavailableReason ? (
                  <Text style={styles.note}>{source.unavailableReason}</Text>
                ) : null}
                {source.paymentCopiedAt ? (
                  paymentSourceCopyLines({
                    contributions: source.paymentCopiedAt.contributions,
                    expenditures: source.paymentCopiedAt.expenditures,
                    independentExpenditures: source.paymentCopiedAt.independent_expenditures,
                  }).map((line) => (
                    <Text key={line} style={styles.body}>
                      {line}
                    </Text>
                  ))
                ) : (
                  <Text style={styles.body}>
                    Published data fetch completed:{' '}
                    {source.currentPublishedFetchCompletedAt
                      ? leadershipDate(source.currentPublishedFetchCompletedAt)
                      : 'Unavailable'}
                  </Text>
                )}
                <Text style={styles.note}>{source.publishedDataMeaning}</Text>
                {source.publishedDataUnavailableReason &&
                source.publishedDataUnavailableReason !== source.publishedDataMeaning ? (
                  <Text style={styles.note}>{source.publishedDataUnavailableReason}</Text>
                ) : null}
              </View>
            ))
          )}
        </Card>
        <Card title="Recorded failures and logged cost">
          {!operations || !costs ? (
            <Message>{errors.operations}</Message>
          ) : (
            <>
              <Text style={styles.note}>
                30 complete UTC days: {leadershipDate(operations.periodStartedAt)} to{' '}
                {leadershipDate(operations.periodEndedAt)}.
              </Text>
              <Row
                label="Recorded source-import failures"
                value={operations.reliability.recordedIngestionFailures.value}
                note={operations.reliability.recordedIngestionFailures.meaning}
              />
              <Row
                label="Bill-summary requests marked failed"
                value={operations.reliability.billSummaryFailures.value}
                note={operations.reliability.billSummaryFailures.meaning}
              />
              <Row
                label="Bill-summary requests with an uncertain outcome"
                value={operations.reliability.billSummaryAmbiguous.value}
                note={operations.reliability.billSummaryAmbiguous.meaning}
              />
              <Row
                label="All request failures"
                value="Unavailable"
                note={operations.reliability.allRequestFailures.reason}
              />
              <Row
                label="All background-job failures"
                value="Unavailable"
                note={operations.reliability.allJobFailures.reason}
              />
              <Row
                label="Logged bill-summary list-price estimate"
                value={
                  costs.valueMicrousd === null
                    ? 'Unavailable'
                    : `${formatMoney(costs.valueMicrousd / 1000000)}${costs.status === 'partial' ? ' · Partial records' : ''}`
                }
                note={costs.meaning}
              />
              <Row label="Requests with a logged cost" value={costs.requestsWithLoggedCost} />
              <Row
                label="Requests without a valid logged cost"
                value={costs.requestsWithoutLoggedCost}
              />
              {costs.unavailableReason ? (
                <Text style={styles.note}>{costs.unavailableReason}</Text>
              ) : null}
              <Row
                label="Total operating cost"
                value="Unavailable"
                note={operations.costs.totalOperatingCost.reason}
                last
              />
            </>
          )}
        </Card>
      </View>
    </View>
  );
}

export function AdminSiteMetricsScreen({ navigation }: RootScreenProps<'AdminSiteMetrics'>) {
  const { user, accessToken, isLoading, isSignedIn } = useAuth();
  const access = useAdminAccess();
  useReturnPageName('/admin/operations', access.state === 'allowed' ? 'Data status' : null);
  useEffect(() => {
    if (access.state === 'restricted' || access.state === 'signed-out')
      forgetReturnPageName('/admin/operations');
  }, [access.state]);
  const { openSignIn } = useSignInModal();
  const { isMobile } = useResponsive();
  const [openMenu, setOpenMenu] = useState<MenuKey | null>(null);
  useDocumentTitle('/admin/operations', 'Data status | Alethical');
  return (
    <SearchPageShell
      openMenu={openMenu}
      onOpenMenuChange={setOpenMenu}
      onNavigate={(item) => navigateTopNavItem(navigation, item)}
      onHome={() => navigation.navigate('Tabs', { screen: 'Home' })}
      onPrivacy={() => navigation.navigate('Privacy')}
      onTerms={() => navigation.navigate('Terms')}
      hero={
        <View>
          <GoBackLink
            destinationName="Home"
            href={routePath.home()}
            mobile={isMobile}
            onPress={() => navigation.navigate('Tabs', { screen: 'Home' })}
          />
          <Text
            accessibilityRole="header"
            aria-level={1}
            style={[styles.h1, isMobile && styles.h1Mobile]}
          >
            Data status
          </Text>
          <Text style={styles.intro}>
            See which records Alethical holds, when sources were checked and data was published,
            which imports or bill summaries failed, and what bill summaries are estimated to cost
          </Text>
        </View>
      }
    >
      {access.state === 'signed-out' ? (
        <View>
          <Message>Sign in with an administrator account to view Data status.</Message>
          <Action
            label="Sign in"
            onPress={() => openSignIn({ intent: 'nav', returnTo: '/admin/operations' })}
          />
        </View>
      ) : access.state === 'loading' || isLoading ? (
        <Message>Checking access…</Message>
      ) : access.state === 'restricted' ? (
        <Message>Restricted access. This account cannot view Data status.</Message>
      ) : access.state === 'error' ? (
        <Message retry={access.retry}>Couldn’t check access. Try again.</Message>
      ) : access.state === 'allowed' && isSignedIn && user && accessToken ? (
        <PrivateMetrics key={`${user.id}:${accessToken}`} accessToken={accessToken} />
      ) : null}
    </SearchPageShell>
  );
}

const styles = StyleSheet.create({
  content: { gap: 18, paddingBottom: 32 },
  toolbar: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: 12,
  },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 20, alignItems: 'flex-start' },
  card: {
    width: '100%',
    borderWidth: 1,
    borderColor: t.colors.border,
    borderRadius: t.radii.card,
    padding: 20,
    backgroundColor: t.colors.surface,
    gap: 12,
  },
  cardWide: { width: '48%', flexGrow: 1 },
  row: { paddingVertical: 10, borderBottomWidth: 1, borderColor: t.colors.border, gap: 6 },
  lastRow: { borderBottomWidth: 0 },
  rowTop: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 10,
    justifyContent: 'space-between',
    alignItems: 'baseline',
  },
  label: {
    fontFamily: t.typography.ui,
    fontSize: 14,
    lineHeight: 22,
    fontWeight: '600',
    color: t.colors.text.primary,
    flexShrink: 1,
  },
  value: {
    fontFamily: t.typography.ui,
    fontSize: 18,
    lineHeight: 25,
    fontWeight: '700',
    color: t.colors.text.primary,
    flexShrink: 1,
  },
  body: {
    fontFamily: t.typography.body,
    fontSize: 15,
    lineHeight: 23,
    color: t.colors.text.primary,
  },
  note: {
    fontFamily: t.typography.body,
    fontSize: 14,
    lineHeight: 22,
    color: t.colors.text.secondary,
  },
  h2: {
    fontFamily: t.typography.title,
    fontSize: 23,
    fontWeight: '700',
    color: t.colors.text.primary,
  },
  h1: {
    fontFamily: t.typography.title,
    fontSize: 48,
    fontWeight: '800',
    color: t.colors.text.primary,
  },
  h1Mobile: { fontSize: 36 },
  intro: {
    fontFamily: t.typography.body,
    fontSize: 17,
    lineHeight: 26,
    color: t.colors.text.secondary,
    marginTop: 14,
    maxWidth: 720,
  },
  state: { gap: 16, paddingVertical: 24, alignItems: 'flex-start' },
  button: {
    minHeight: 44,
    alignSelf: 'flex-start',
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 16,
    paddingVertical: 10,
    borderWidth: 1,
    borderColor: t.colors.border,
    borderRadius: 8,
    backgroundColor: t.colors.surface,
  },
  buttonText: {
    fontFamily: t.typography.ui,
    fontSize: 14,
    fontWeight: '600',
    color: t.colors.text.primary,
  },
});
