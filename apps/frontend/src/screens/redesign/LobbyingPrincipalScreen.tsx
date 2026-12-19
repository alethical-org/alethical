import React, { useEffect } from 'react';
import { Platform, Text, View } from 'react-native';

import {
  LobbyingPageFrame,
  LobbyingCard,
  LobbyingRecordState,
} from '../../components/lobbying/LobbyingPageFrame';
import {
  LobbyingSourceLink,
  PrincipalLobbyistsCard,
} from '../../components/lobbying/LobbyingRecordCards';
import { LobbyingSpendingTable } from '../../components/lobbying/LobbyingSpendingTable';
import { ApiError } from '../../data/api';
import { useLobbyingPrincipal } from '../../hooks/useLobbying';
import { useResponsive } from '../../hooks/useResponsive';
import { centralDateLabel } from '../../lib/moneyLanding';
import {
  boardFilesCopiedLine,
  lobbyingPrincipalCopy,
  lobbyingRecordNumberFromSlug,
  lobbyingRecordSlug,
  PRINCIPAL_SOURCE_URL,
  PRINCIPAL_SPENDING_UNAVAILABLE,
  principalSpellingLines,
} from '../../lib/lobbyingRecordCopy';
import { allSpendingLabel } from '../../lib/lobbyingDonationDirectory';
import { lobbyingNoSpendingRows } from '../../lib/lobbyingDirectoryCopy';
import { lobbyingPageMetadata } from '../../lib/lobbyingMetadata';
import { publicPageUrl, type ShareContent } from '../../lib/share';
import { LobbyingYearButtons } from '../../components/lobbying/LobbyingYearButtons';
import {
  lobbyingFilterNotice,
  lobbyingRecordDonationYear,
  lobbyingSpendingYear,
  type LobbyingPrincipalLobbyist,
} from '../../lib/lobbyingTypes';
import { forgetReturnPageName, useReturnPageName } from '../../navigation/returnDestination';
import { useDocumentTitle } from '../../navigation/documentTitle';
import { routePath } from '../../navigation/links';
import type { RootScreenProps } from '../../navigation/types';
import { markNextWebHistoryChangeAsReplace } from '../../navigation/webHistory';
import { theme } from '../../theme/tokens';

const isWeb = Platform.OS === 'web';

export function LobbyingPrincipalScreen({
  route,
  navigation,
}: RootScreenProps<'LobbyingPrincipal'>) {
  const year = lobbyingSpendingYear(route.params?.year);
  const notice = lobbyingFilterNotice('principals', { year: route.params?.year });
  const slug = route.params?.slug ?? '';
  const entityId = lobbyingRecordNumberFromSlug(slug);
  const query = useLobbyingPrincipal(entityId);
  const principal = query.data;
  const missing =
    !entityId || (query.isError && query.error instanceof ApiError && query.error.status === 404);
  const canonicalSlug =
    principal?.state === 'reported' && principal.name
      ? lobbyingRecordSlug(principal.name, principal.entity_id)
      : null;

  useEffect(() => {
    if (!isWeb || !canonicalSlug || canonicalSlug === slug) return;
    markNextWebHistoryChangeAsReplace();
    navigation.setParams({ slug: canonicalSlug });
  }, [canonicalSlug, navigation, slug]);

  const pagePath = entityId ? routePath.lobbyingPrincipal(slug) : null;
  const pageTitle =
    pagePath && principal?.name
      ? lobbyingPageMetadata(pagePath, principal.name, { kind: 'principal' }).title
      : null;
  useDocumentTitle(pagePath, pageTitle);
  useReturnPageName(
    pagePath,
    !missing &&
      principal &&
      String(principal.entity_id) === entityId &&
      principal.state === 'reported'
      ? principal.name
      : null,
  );

  useEffect(() => {
    if (
      pagePath &&
      query.isError &&
      query.error instanceof ApiError &&
      query.error.status === 404
    ) {
      forgetReturnPageName(pagePath);
    }
  }, [pagePath, query.isError, query.error]);

  const shell = (children: React.ReactNode) => (
    <LobbyingPageFrame
      narrow
      onBack={() => navigation.navigate('LobbyingLanding')}
      onHome={() => navigation.navigate('Tabs', { screen: 'Home' })}
    >
      {children}
    </LobbyingPageFrame>
  );

  if (missing) return shell(<LobbyingRecordState state="not-found" identifier={entityId} />);
  if (query.isPending || !principal) {
    return shell(
      <LobbyingRecordState
        state={query.isError ? 'unavailable' : 'loading'}
        identifier={entityId}
        onRetry={() => void query.refetch()}
      />,
    );
  }
  if (principal.state === 'no_spending_rows') {
    return shell(<LobbyingRecordState state="not-found" identifier={entityId} />);
  }
  if (principal.state === 'unavailable' || !principal.name) {
    return shell(
      <LobbyingRecordState
        state="unavailable"
        identifier={entityId}
        onRetry={() => void query.refetch()}
      />,
    );
  }

  const finalSlug = canonicalSlug ?? slug;
  const linkYear = lobbyingRecordDonationYear(year)?.toString();
  const shareContent: ShareContent = {
    subject: 'principal',
    title: lobbyingPageMetadata(routePath.lobbyingPrincipal(finalSlug), principal.name, {
      kind: 'principal',
    }).socialTitle,
    description: `${principal.name}'s reported lobbying spending and lobbyists listed on the source copy date, from Minnesota's own records.`,
    url: publicPageUrl(routePath.lobbyingPrincipal(finalSlug, year ? String(year) : undefined)),
  };
  const copiedDate = principal.copied_at ? centralDateLabel(principal.copied_at) : null;
  const copiedLine = boardFilesCopiedLine(principal.copied_at, centralDateLabel);
  const rows = year
    ? principal.spending.rows.filter((row) => row.year === year)
    : principal.spending.rows;
  const allSpending = allSpendingLabel(principal, year);
  const spellingLines = principalSpellingLines(principal.lobbyists.rows);

  return (
    <LobbyingPageFrame
      narrow
      eyebrow={`Lobbying principal profile · Entity ID ${principal.entity_id}`}
      title={principal.name}
      details={
        <HeaderDetails>
          <Text style={styles.gloss}>{lobbyingPrincipalCopy.gloss}</Text>
          {spellingLines.map((line) => (
            <Text key={line} style={styles.detailLine}>
              {line}
            </Text>
          ))}
          {copiedLine ? <Text style={styles.copyDate}>{copiedLine}</Text> : null}
        </HeaderDetails>
      }
      shareContent={shareContent}
      onBack={() => navigation.navigate('LobbyingLanding')}
      onHome={() => navigation.navigate('Tabs', { screen: 'Home' })}
    >
      {notice ? (
        <Text role="status" style={styles.copyDate}>
          {notice}
        </Text>
      ) : null}
      <LobbyingCard scan label="Spending by year" title={lobbyingPrincipalCopy.spendingHeading}>
        <CardParagraph>{lobbyingPrincipalCopy.spendingIntroduction}</CardParagraph>
        <LobbyingSourceLink url={PRINCIPAL_SOURCE_URL} label={lobbyingPrincipalCopy.sourceLabel} />
        {principal.spending.state === 'unavailable' ? (
          <Text accessibilityRole="alert" style={styles.unavailable}>
            {PRINCIPAL_SPENDING_UNAVAILABLE}
          </Text>
        ) : principal.spending.rows.length === 0 ||
          principal.spending.state === 'no_spending_rows' ? (
          <Text style={styles.empty}>{lobbyingNoSpendingRows(principal.source_latest_year)}</Text>
        ) : (
          <>
            <LobbyingYearButtons
              label="Spending report year"
              years={principal.spending.rows.map((row) => row.year)}
              value={year}
              onChange={(value) => navigation.setParams({ year: value || undefined })}
            />
            {allSpending && <Text style={styles.spendingTotal}>{allSpending}</Text>}
            {rows.length ? (
              <LobbyingSpendingTable rows={rows} />
            ) : (
              <Text style={styles.empty}>No spending report for {year} in this file.</Text>
            )}
          </>
        )}
      </LobbyingCard>
      <PrincipalLobbyistsCard
        state={principal.lobbyists.state}
        total={principal.lobbyists.total}
        rows={principal.lobbyists.rows}
        copiedDate={copiedDate}
        linkYear={linkYear}
        onOpenLobbyist={(row: LobbyingPrincipalLobbyist) =>
          navigation.push('LobbyingLobbyist', {
            ...(linkYear ? { year: linkYear } : {}),
            slug: lobbyingRecordSlug(row.name, row.registration_number),
          })
        }
      />
    </LobbyingPageFrame>
  );
}

export default LobbyingPrincipalScreen;

function HeaderDetails({ children }: { children: React.ReactNode }) {
  return <View>{children}</View>;
}

function CardParagraph({ children }: { children: React.ReactNode }) {
  const { isMobile, isTablet } = useResponsive();
  return (
    <Text style={[styles.cardParagraph, { fontSize: isMobile || isTablet ? 16 : 17 }]}>
      {children}
    </Text>
  );
}

const styles: Record<string, any> = {
  gloss: {
    marginTop: 12,
    color: '#4f5651',
    fontFamily: theme.typography.body,
    fontSize: 16,
    lineHeight: 25,
  },
  detailLine: {
    marginTop: 6,
    color: '#6b716b',
    fontFamily: theme.typography.body,
    fontSize: 15,
    lineHeight: 22,
  },
  copyDate: {
    marginTop: 10,
    color: '#4f5651',
    fontFamily: theme.typography.body,
    fontSize: 15,
    fontWeight: '700',
    lineHeight: 22,
    fontVariant: ['tabular-nums'],
  },
  spendingTotal: {
    marginTop: 14,
    fontSize: 18,
    color: '#165739',
    fontWeight: '700',
    fontVariant: ['tabular-nums'],
  },
  cardParagraph: {
    marginTop: 12,
    maxWidth: 820,
    color: '#4f5651',
    fontFamily: theme.typography.body,
    lineHeight: 26,
  },
  unavailable: {
    marginTop: 16,
    maxWidth: 820,
    color: '#4f5651',
    fontFamily: theme.typography.body,
    fontSize: 16,
    lineHeight: 24,
  },
  empty: {
    marginTop: 16,
    maxWidth: 820,
    color: '#11150f',
    fontFamily: theme.typography.body,
    fontSize: 16,
    lineHeight: 24,
  },
};
