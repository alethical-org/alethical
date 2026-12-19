import React, { useId, useState, type ReactNode } from 'react';
import { Linking, Pressable, Text, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';

import { LinkArrowLabel, linkArrowRow } from '../LinkArrow';
import { useHover } from '../billDetail/interactions';
import { useResponsive } from '../../hooks/useResponsive';
import { committeeSlug, registerKindLabel } from '../../lib/committeeMoneyShared';
import { formatDay, formatMoney } from '../../lib/moneyFormat';
import {
  CAMPAIGN_CONTRIBUTION_SOURCE_LABEL,
  LOBBYING_NO_SPENDING_PAGE,
  LOBBYING_RECORD_REVEAL_STEP,
  LOBBYIST_DONATIONS_UNAVAILABLE,
  LOBBYIST_PRINCIPALS_UNAVAILABLE,
  LOBBYIST_SOURCE_URL,
  lobbyingLobbyistCopy,
  lobbyingMissingSpendingPagesNote,
  lobbyingPrincipalCopy,
  lobbyingRevealLabel,
  principalLobbyistsIntroduction,
  PRINCIPAL_LOBBYISTS_UNAVAILABLE,
  recordCountLine,
} from '../../lib/lobbyingRecordCopy';
import type {
  LobbyingAssociation,
  LobbyingContributions,
  LobbyingContributionCommittee,
  LobbyingContributionYear,
  LobbyingPrincipalLobbyist,
} from '../../lib/lobbyingTypes';
import { externalLinkProps, linkProps, routePath } from '../../navigation/links';
import { theme } from '../../theme/tokens';
import { currentWebHistoryEntry } from '../../navigation/webHistory';
import { LobbyingCard } from './LobbyingPageFrame';
import { givingLabel, recipientCount, committeeOffice } from '../../lib/lobbyingDonationDirectory';
import { LobbyingYearButtons } from './LobbyingYearButtons';
import { contributionRecordReview, NAME_REGISTRATION_DIFFERENCE } from '../../lib/moneyRecordTrust';
import { ContributionRecordDetails } from '../campaignMoney/ContributionRecordDetails';

export function PrincipalLobbyistsCard({
  state,
  total,
  rows,
  copiedDate,
  linkYear,
  onOpenLobbyist,
}: {
  state: 'reported' | 'not_reported' | 'unavailable';
  total: number | null;
  rows: readonly LobbyingPrincipalLobbyist[];
  copiedDate: string | null;
  linkYear?: string;
  onOpenLobbyist: (row: LobbyingPrincipalLobbyist) => void;
}) {
  const [shown, setShown] = useState(LOBBYING_RECORD_REVEAL_STEP);
  const visible = rows.slice(0, shown);
  return (
    <LobbyingCard
      scan
      label="Lobbyists on the copy date"
      title={lobbyingPrincipalCopy.lobbyistsHeading}
    >
      <Paragraph fullWidth>{principalLobbyistsIntroduction(copiedDate)}</Paragraph>
      <LobbyingSourceLink url={LOBBYIST_SOURCE_URL} label={lobbyingLobbyistCopy.sourceLabel} />
      {state === 'unavailable' || total === null ? (
        <Unavailable>{PRINCIPAL_LOBBYISTS_UNAVAILABLE}</Unavailable>
      ) : total === 0 || state === 'not_reported' ? (
        <Paragraph primary>{lobbyingPrincipalCopy.noLobbyists}</Paragraph>
      ) : (
        <>
          <CountLine>{recordCountLine(total, visible.length, 'lobbyist', 'lobbyists')}</CountLine>
          <View role="list" style={styles.list}>
            {visible.map((row) => (
              <View key={row.registration_number} role="listitem">
                <ClientLinkRow
                  label={row.name}
                  path={routePath.lobbyingLobbyist(
                    `${slugName(row.name)}-${row.registration_number}`,
                    linkYear,
                  )}
                  onPress={() => onOpenLobbyist(row)}
                />
              </View>
            ))}
          </View>
          {shown < total ? (
            <RevealButton
              label={lobbyingRevealLabel(total - visible.length, 'lobbyist', 'lobbyists')}
              onPress={() => setShown((value) => value + LOBBYING_RECORD_REVEAL_STEP)}
            />
          ) : null}
        </>
      )}
    </LobbyingCard>
  );
}

export function LobbyistPrincipalsCard({
  state,
  registrationNumber,
  total,
  rows,
  latestYear,
  linkYear,
  onOpenPrincipal,
}: {
  state: 'reported' | 'not_registered_today' | 'unavailable';
  registrationNumber: string;
  total: number | null;
  rows: readonly LobbyingAssociation[];
  latestYear: number | null | undefined;
  linkYear?: string;
  onOpenPrincipal: (row: LobbyingAssociation) => void;
}) {
  const [shown, setShown] = useState(LOBBYING_RECORD_REVEAL_STEP);
  const visible = rows.slice(0, shown);
  const hasMissingSpendingPages = visible.some((row) => !row.linkable);
  return (
    <LobbyingCard
      scan
      label="Clients on the copy date"
      title={lobbyingLobbyistCopy.principalsHeading}
    >
      <Paragraph fullWidth>{lobbyingLobbyistCopy.principalsIntroduction}</Paragraph>
      <RecordStrip sourceUrl={LOBBYIST_SOURCE_URL} sourceLabel={lobbyingLobbyistCopy.sourceLabel}>
        {state === 'reported' && total !== null && total > 0 ? (
          <CountLine inline>
            {recordCountLine(total, visible.length, 'client', 'clients')}
          </CountLine>
        ) : null}
      </RecordStrip>
      {state === 'unavailable' || total === null ? (
        <Unavailable>{LOBBYIST_PRINCIPALS_UNAVAILABLE}</Unavailable>
      ) : state === 'not_registered_today' ? (
        <Paragraph primary>
          Registration {registrationNumber} · not listed on the copy date
        </Paragraph>
      ) : total === 0 ? (
        <Paragraph primary>{lobbyingLobbyistCopy.noPrincipals}</Paragraph>
      ) : (
        <>
          {hasMissingSpendingPages ? (
            <Text style={styles.listNote}>
              {lobbyingMissingSpendingPagesNote(latestYear ?? null)}
            </Text>
          ) : null}
          <View role="list" style={styles.list}>
            {visible.map((row) =>
              row.linkable ? (
                <View key={`${row.entity_id}-${row.position}`} role="listitem">
                  <ClientLinkRow
                    label={row.name}
                    path={routePath.lobbyingPrincipal(
                      `${slugName(row.spending_name ?? row.name)}-${row.entity_id}`,
                      linkYear,
                    )}
                    onPress={() => onOpenPrincipal(row)}
                  />
                </View>
              ) : (
                <View
                  key={`${row.entity_id}-${row.position}`}
                  role="listitem"
                  style={styles.plainRow}
                >
                  <Text style={styles.rowName}>{row.name}</Text>
                  <Text style={styles.rowNote}>{LOBBYING_NO_SPENDING_PAGE}</Text>
                </View>
              ),
            )}
          </View>
          {shown < total ? (
            <RevealButton
              label={lobbyingRevealLabel(total - visible.length, 'client', 'clients')}
              onPress={() => setShown((value) => value + LOBBYING_RECORD_REVEAL_STEP)}
            />
          ) : null}
        </>
      )}
    </LobbyingCard>
  );
}

export function LobbyistDonationsCard({
  contributions,
  registrationNumber,
  registeredName,
  copiedDate,
  selectedYear,
  onYearChange,
  onOpenCommittee,
}: {
  selectedYear?: number;
  onYearChange?: (value: string) => void;
  contributions: LobbyingContributions;
  registrationNumber?: string;
  registeredName: string;
  copiedDate: string | null;
  onOpenCommittee: (registrationNumber: string, name: string, year: number | null) => void;
}) {
  const years = selectedYear
    ? contributions.years.filter((item) => item.year === selectedYear)
    : contributions.years;
  const unresolved = years.some((item) => item.payment_count === null);
  const total = selectedYear
    ? years.length
      ? years[0].payment_count
      : 0
    : contributions.payment_count;
  const review = contributionRecordReview(registrationNumber ?? '', contributions.release_id);
  const all = contributions.all_years;
  const openYear = contributions.current_year;
  return (
    <LobbyingCard
      scan
      label="Campaign contribution records"
      title="Personal campaign contributions"
    >
      {all && contributions.state === 'reported' ? (
        <View style={styles.summary}>
          <Text style={styles.metaLine}>
            {['All years', recipientCount(all.recipient_count)].filter(Boolean).join(' · ')}
          </Text>
          <Text style={styles.headline}>{givingLabel(all)}</Text>
        </View>
      ) : null}
      {contributions.missing_matches || all?.partial_contributions != null ? (
        <Paragraph>
          Partial amounts include only available records. Some contributions could not be verified.
        </Paragraph>
      ) : null}
      {openYear && contributions.state === 'reported' ? (
        <Paragraph>
          {openYear} is still in progress. Amounts for that year are year to date.
        </Paragraph>
      ) : null}
      {onYearChange && (years.length || selectedYear) ? (
        <LobbyingYearButtons
          label="Filing year"
          years={contributions.years.map((item) => item.year)}
          value={selectedYear}
          onChange={onYearChange}
        />
      ) : null}
      <RecordStrip
        sourceUrl={contributions.source_url}
        sourceLabel={CAMPAIGN_CONTRIBUTION_SOURCE_LABEL}
      >
        {total !== null && total > 0 ? (
          <CountLine inline>
            {recordCountLine(total, total, 'contribution record', 'contribution records')}
          </CountLine>
        ) : null}
        {registrationNumber && contributions.state === 'reported' ? (
          <Text style={styles.fileDate}>Matched to registration number {registrationNumber}</Text>
        ) : null}
        {copiedDate ? <FileDate inline>{copiedDate}</FileDate> : null}
      </RecordStrip>
      {review && contributions.state !== 'unavailable' ? (
        <View style={{ marginTop: 16 }}>
          <CountLine>{review.title}</CountLine>
          <Paragraph fullWidth>{review.body}</Paragraph>
        </View>
      ) : null}
      {!unresolved && (contributions.state === 'unavailable' || total === null) ? (
        <Unavailable>{LOBBYIST_DONATIONS_UNAVAILABLE}</Unavailable>
      ) : !unresolved && (total === 0 || contributions.state === 'not_reported') ? (
        <Paragraph primary>
          {selectedYear
            ? `The state’s contribution file has no matching contribution records under this registration number for filing year ${selectedYear}. This does not mean no donation was made.`
            : lobbyingLobbyistCopy.noDonations}
        </Paragraph>
      ) : (
        <>
          {years.map((year) => (
            <DonationYear
              key={`${registrationNumber}-${contributions.release_id}-${selectedYear}-${year.year}`}
              disclosureKey={
                registrationNumber
                  ? `${registrationNumber}:${contributions.release_id}:${selectedYear ?? 'all'}:${year.year}`
                  : undefined
              }
              year={year}
              registeredName={registeredName}
              onOpenCommittee={onOpenCommittee}
            />
          ))}
        </>
      )}
      <Paragraph>{lobbyingLobbyistCopy.donationsIntroduction}</Paragraph>
      <Paragraph>{NAME_REGISTRATION_DIFFERENCE}</Paragraph>
      <Paragraph>{lobbyingLobbyistCopy.filingYearNote}</Paragraph>
      <ContributionRecordDetails matching="registration" />
    </LobbyingCard>
  );
}

// Each history entry owns its disclosures. Never reuse a previous visit's
// payments on a new visit to the same URL or after a source release changes.
function disclosureStorageKey(group?: string) {
  const entry = group && currentWebHistoryEntry();
  return entry ? `alethical:lobbying:${entry.sessionId}:${entry.entryId}:${group}` : null;
}

function readDisclosures(group?: string): Set<string> {
  const key = disclosureStorageKey(group);
  try {
    const saved = key && window.sessionStorage.getItem(key);
    const ids = saved && JSON.parse(saved);
    if (Array.isArray(ids)) return new Set(ids.filter((id) => typeof id === 'string'));
  } catch {
    /* Storage may be disabled. The local controls still work. */
  }
  return new Set();
}

function DonationYear({
  disclosureKey,
  year,
  registeredName,
  onOpenCommittee,
}: {
  disclosureKey?: string;
  year: LobbyingContributionYear;
  registeredName: string;
  onOpenCommittee: (registrationNumber: string, name: string, year: number | null) => void;
}) {
  const [expanded, setExpanded] = useState(() => readDisclosures(disclosureKey));
  const toggle = (id: string) => {
    const next = new Set(expanded);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setExpanded(next);
    const key = disclosureStorageKey(disclosureKey);
    if (!key) return;
    try {
      if (next.size) window.sessionStorage.setItem(key, JSON.stringify([...next]));
      else window.sessionStorage.removeItem(key);
    } catch {
      /* Storage is optional. */
    }
  };
  return (
    <View style={styles.donationYear}>
      <View style={styles.yearBand}>
        <Text accessibilityRole="header" aria-level={3} style={styles.yearLabel}>
          {[
            year.year == null ? 'Filing year not reported' : `Filing year ${year.year}`,
            recipientCount(year.recipient_count),
          ]
            .filter(Boolean)
            .join(' · ')}
        </Text>
        <Text style={styles.yearAmount}>{givingLabel(year)}</Text>
      </View>
      <View role="list" style={styles.committeeList}>
        {year.committees.map((committee, index) => {
          const id =
            committee.registration_number ??
            `unknown-${committee.payments[0]?.record_number ?? index}`;
          return (
            <Recipient
              key={id}
              open={expanded.has(id)}
              onToggle={() => toggle(id)}
              committee={committee}
              year={year.year}
              registeredName={registeredName}
              onOpenCommittee={onOpenCommittee}
            />
          );
        })}
      </View>
    </View>
  );
}

function Recipient({
  open,
  onToggle,
  committee,
  year,
  registeredName,
  onOpenCommittee,
}: {
  open: boolean;
  onToggle: () => void;
  committee: LobbyingContributionCommittee;
  year: number | null;
  registeredName: string;
  onOpenCommittee: (registrationNumber: string, name: string, year: number | null) => void;
}) {
  const panel = useId();
  const name = committee.name ?? 'Committee name not reported';
  const registration = committee.registration_number;
  const meta = [
    committeeOffice(committee) ?? registerKindLabel(committee.kind) ?? committee.recipient_type,
    registration ? `Registration ${registration}` : null,
  ]
    .filter(Boolean)
    .join(' · ');
  const label = recordCountLine(
    committee.payment_count,
    committee.payment_count,
    'payment',
    'payments',
  );
  return (
    <View role="listitem" style={styles.committeeBlock}>
      <View style={styles.recipient}>
        <View style={{ flexGrow: 1, flexBasis: 190, minWidth: 0 }}>
          {committee.linkable && registration && committee.name ? (
            <Pressable
              {...linkProps(
                routePath.moneyCommittee(
                  committeeSlug(name, registration),
                  year ? { year: String(year) } : undefined,
                ),
                () => onOpenCommittee(registration, name, year),
              )}
              style={styles.committeeLink}
            >
              <LinkArrowLabel label={name} style={styles.committeeName} />
            </Pressable>
          ) : (
            <Text style={styles.committeeName}>{name}</Text>
          )}
          {meta ? <Text style={styles.committeeMeta}>{meta}</Text> : null}
        </View>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={`${name} · ${givingLabel(committee)} · ${label}`}
          aria-expanded={open}
          aria-controls={panel}
          onPress={onToggle}
          style={styles.details}
        >
          <Text style={styles.yearAmount}>{givingLabel(committee)}</Text>
          <Text style={styles.metaLine}>
            {label} {open ? '▴' : '▾'}
          </Text>
        </Pressable>
      </View>
      <View nativeID={panel}>
        {open ? (
          <View style={styles.payments}>
            {committee.payments.map((payment) => {
              const filedName = payment.contributor_name?.trim() || null;
              const showFiledName = filedName !== null && filedName !== registeredName;
              const donatedGoods = payment.in_kind === 'Yes';
              return (
                <View key={payment.record_number} style={styles.paymentRow}>
                  <View style={styles.paymentText}>
                    <Text style={styles.paymentDate}>
                      {formatDay(payment.received_on) ?? 'Date not reported'}
                    </Text>
                    {payment.excluded_date ? (
                      <Text style={styles.paymentNote}>
                        Excluded from subtotal · Date outside reporting period
                      </Text>
                    ) : null}
                    {showFiledName ? (
                      <Text style={styles.paymentNote}>Filed as {filedName}</Text>
                    ) : null}
                    {payment.identity_basis === 'official_report' ? (
                      <Text style={styles.paymentNote}>
                        {lobbyingLobbyistCopy.reportIdentityNote}
                      </Text>
                    ) : null}
                    {donatedGoods ? (
                      <Text style={styles.paymentMarker}>
                        DONATED GOODS OR SERVICES
                        {payment.in_kind_description ? ` · ${payment.in_kind_description}` : ''}
                      </Text>
                    ) : null}
                  </View>
                  <Text style={styles.paymentAmount}>
                    {formatMoney(payment.amount) ?? 'Not reported'}
                  </Text>
                </View>
              );
            })}
          </View>
        ) : null}
      </View>
    </View>
  );
}

function ClientLinkRow({
  path,
  label,
  onPress,
}: {
  path: string;
  label: string;
  onPress: () => void;
}) {
  const [hovered, hover] = useHover();
  return (
    <Pressable
      {...linkProps(path, onPress)}
      {...hover}
      style={({ pressed }) => [
        styles.linkRow,
        hovered && styles.rowHover,
        pressed && styles.rowPressed,
      ]}
    >
      <LinkArrowLabel label={label} style={styles.rowName} />
    </Pressable>
  );
}

function RecordStrip({
  sourceUrl,
  sourceLabel,
  children,
}: {
  sourceUrl: string | null | undefined;
  sourceLabel: string;
  children: ReactNode;
}) {
  const { isMobile } = useResponsive();
  return (
    <View style={[styles.recordStrip, isMobile && styles.recordStripMobile]}>
      <View style={styles.recordStripCount}>{children}</View>
      {sourceUrl ? <LobbyingSourceLink url={sourceUrl} label={sourceLabel} /> : null}
    </View>
  );
}

function Paragraph({
  children,
  primary = false,
  fullWidth = false,
}: {
  children: ReactNode;
  primary?: boolean;
  fullWidth?: boolean;
}) {
  const { isMobile, isTablet } = useResponsive();
  const measure = isMobile ? 295 : isTablet ? 620 : 640;
  return (
    <Text
      style={[
        styles.paragraph,
        !fullWidth && { maxWidth: measure },
        { fontSize: isMobile || isTablet ? 16 : 17 },
        primary && styles.paragraphPrimary,
      ]}
    >
      {children}
    </Text>
  );
}

function CountLine({ children, inline = false }: { children: ReactNode; inline?: boolean }) {
  return <Text style={[styles.countLine, inline && styles.countLineInline]}>{children}</Text>;
}

function FileDate({ children, inline = false }: { children: ReactNode; inline?: boolean }) {
  return <Text style={[styles.fileDate, inline && styles.fileDateInline]}>{children}</Text>;
}

function Unavailable({ children }: { children: ReactNode }) {
  return (
    <Text accessibilityRole="alert" style={styles.unavailable}>
      {children}
    </Text>
  );
}

export function LobbyingSourceLink({ url, label }: { url: string; label: string }) {
  const [hovered, hover] = useHover();
  return (
    <Pressable
      {...externalLinkProps(url, () => void Linking.openURL(url))}
      {...hover}
      style={styles.sourceLink}
    >
      <LinkArrowLabel
        label={label}
        style={[styles.sourceLabel, hovered && styles.sourceLabelHover]}
      />
    </Pressable>
  );
}

function RevealButton({ onPress, label }: { onPress: () => void; label: string }) {
  const [hovered, hover] = useHover();
  return (
    <View style={styles.revealWrap}>
      <Pressable
        accessibilityRole="button"
        onPress={onPress}
        {...hover}
        style={({ pressed }) => [
          styles.revealButton,
          hovered && styles.revealButtonHover,
          pressed && styles.revealButtonPressed,
        ]}
      >
        <Text style={styles.revealLabel}>{label}</Text>
        <RevealArrow />
      </Pressable>
    </View>
  );
}

// An on-screen reveal, not a destination link. Preserve its original small arrow.
function RevealArrow() {
  return (
    <Svg width={14} height={14} viewBox="0 0 24 24" fill="none" aria-hidden>
      <Path
        d="M5 12 H19 M14 7 L19 12 L14 17"
        stroke={theme.colors.text.primary}
        strokeWidth={2.2}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Svg>
  );
}

function slugName(name: string): string {
  return name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '');
}

const styles: Record<string, any> = {
  paragraph: {
    marginTop: 12,
    color: '#4f5651',
    fontFamily: theme.typography.body,
    lineHeight: 26,
  },
  paragraphPrimary: { marginTop: 16, color: '#11150f' },
  recordStrip: {
    minHeight: 45,
    marginTop: 6,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 16,
    flexWrap: 'wrap',
  },
  recordStripMobile: { flexDirection: 'column', alignItems: 'stretch', gap: 4 },
  recordStripCount: { minWidth: 0, maxWidth: '100%', gap: 2 },
  countLine: {
    marginTop: 14,
    color: '#3f463f',
    fontFamily: theme.typography.body,
    fontSize: 15,
    fontWeight: '800',
    letterSpacing: 0.15,
    fontVariant: ['tabular-nums'],
  },
  countLineInline: { marginTop: 0 },
  fileDate: {
    marginTop: 12,
    color: '#4f5651',
    fontFamily: theme.typography.body,
    fontSize: 15,
    fontWeight: '700',
    fontVariant: ['tabular-nums'],
  },
  fileDateInline: { marginTop: 0 },
  sourceLink: {
    minWidth: 0,
    maxWidth: '100%',
    flexShrink: 1,
    minHeight: 45,
    paddingVertical: 13,
    alignSelf: 'flex-start',
  },
  sourceLabel: {
    color: '#0f7a45',
    fontFamily: theme.typography.body,
    fontSize: 15,
    fontWeight: '700',
    lineHeight: 22,
  },
  sourceLabelHover: { color: '#11832b', textDecorationLine: 'underline' },
  unavailable: {
    marginTop: 16,
    maxWidth: 820,
    color: '#4f5651',
    fontFamily: theme.typography.body,
    fontSize: 16,
    lineHeight: 24,
  },
  list: { marginTop: 8, borderTopWidth: 1, borderTopColor: 'rgba(17,21,15,0.14)' },
  linkRow: {
    minHeight: 56,
    marginHorizontal: -10,
    paddingVertical: 8,
    paddingHorizontal: 10,
    ...linkArrowRow,
    justifyContent: 'flex-start',
    borderRadius: 8,
    borderBottomWidth: 1,
    borderBottomColor: 'rgba(17,21,15,0.07)',
  },
  rowHover: { backgroundColor: '#f4f6f4' },
  rowPressed: { backgroundColor: '#eaeeea' },
  plainRow: {
    minHeight: 56,
    marginHorizontal: -10,
    paddingVertical: 8,
    paddingHorizontal: 10,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: 12,
    borderBottomWidth: 1,
    borderBottomColor: 'rgba(17,21,15,0.07)',
  },
  rowName: {
    flexShrink: 1,
    color: '#11150f',
    fontFamily: theme.typography.body,
    fontSize: 16,
    fontWeight: '700',
    lineHeight: 23,
  },
  rowNote: {
    color: '#6b716b',
    fontFamily: theme.typography.body,
    fontSize: 15,
    fontWeight: '600',
    lineHeight: 21,
    fontVariant: ['tabular-nums'],
  },
  listNote: {
    marginTop: 4,
    color: '#6b716b',
    fontFamily: theme.typography.body,
    fontSize: 15,
    lineHeight: 22,
    fontVariant: ['tabular-nums'],
  },
  revealWrap: {
    marginTop: 16,
    paddingTop: 16,
    borderTopWidth: 1,
    borderTopColor: 'rgba(17,21,15,0.1)',
  },
  revealButton: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    minHeight: 52,
    width: '100%',
    justifyContent: 'center',
    backgroundColor: '#f7f8f7',
    borderWidth: 1,
    borderColor: 'rgba(17,21,15,0.14)',
    borderRadius: 10,
  },
  revealButtonHover: {
    backgroundColor: '#eef1ee',
    borderColor: 'rgba(17,21,15,0.28)',
  },
  revealButtonPressed: {
    backgroundColor: '#e7eae7',
    borderColor: 'rgba(17,21,15,0.36)',
  },
  revealLabel: {
    color: theme.colors.text.primary,
    fontFamily: theme.typography.body,
    fontSize: 16,
    fontWeight: '700',
  },
  donationYear: { marginTop: 20 },
  summary: { marginTop: 16, gap: 4 },
  metaLine: {
    color: '#4f5651',
    fontFamily: theme.typography.body,
    fontSize: 15,
    fontWeight: '600',
    fontVariant: ['tabular-nums'],
  },
  headline: {
    color: theme.colors.text.greenOnLight,
    fontFamily: theme.typography.body,
    fontWeight: '800',
    fontVariant: ['tabular-nums'],
    fontSize: 30,
  },
  yearBand: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
    paddingVertical: 10,
  },
  yearAmount: {
    color: theme.colors.text.greenOnLight,
    fontFamily: theme.typography.body,
    fontWeight: '800',
    fontSize: 18,
    fontVariant: ['tabular-nums'],
  },
  details: {
    minHeight: 44,
    alignItems: 'flex-end',
    justifyContent: 'center',
    gap: 4,
    marginLeft: 'auto',
  },
  recipient: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    columnGap: 16,
    rowGap: 6,
  },

  yearLabel: {
    color: '#4f5651',
    fontFamily: theme.typography.body,
    fontSize: 13,
    fontWeight: '800',
    letterSpacing: 1.3,
    fontVariant: ['tabular-nums'],
  },
  committeeList: { marginTop: 2 },
  committeeBlock: { paddingVertical: 10, borderTopWidth: 1, borderTopColor: 'rgba(17,21,15,0.12)' },
  committeeLink: {
    ...linkArrowRow,
    maxWidth: '100%',
    minHeight: 45,
    paddingVertical: 12,
    alignSelf: 'flex-start',
  },
  committeeName: {
    minWidth: 0,
    flexShrink: 1,
    color: '#11150f',
    fontFamily: theme.typography.body,
    fontSize: 17,
    fontWeight: '700',
    lineHeight: 24,
  },
  committeeMeta: {
    color: '#656c66',
    fontFamily: theme.typography.body,
    fontSize: 14,
    fontWeight: '500',
    fontVariant: ['tabular-nums'],
  },
  payments: {
    marginTop: 8,
    marginLeft: 16,
    paddingLeft: 16,
    borderLeftWidth: 1,
    borderLeftColor: 'rgba(17,21,15,0.14)',
  },
  paymentRow: {
    minHeight: 34,
    paddingVertical: 6,
    flexDirection: 'row',
    alignItems: 'baseline',
    gap: 16,
    borderTopWidth: 1,
    borderTopColor: 'rgba(17,21,15,0.07)',
  },
  paymentText: { flex: 1, minWidth: 0 },
  paymentDate: {
    color: '#11150f',
    fontFamily: theme.typography.body,
    fontSize: 15.5,
    fontWeight: '700',
    lineHeight: 21,
    fontVariant: ['tabular-nums'],
  },
  paymentAmount: {
    color: '#11150f',
    fontFamily: theme.typography.body,
    fontSize: 16.5,
    fontWeight: '800',
    lineHeight: 21,
    textAlign: 'right',
    fontVariant: ['tabular-nums'],
  },
  paymentNote: {
    marginTop: 2,
    color: '#6b716b',
    fontFamily: theme.typography.body,
    fontSize: 15,
    lineHeight: 21,
  },
  paymentMarker: {
    marginTop: 2,
    color: '#656c66',
    fontFamily: theme.typography.mono,
    fontSize: 12,
    fontWeight: '800',
    letterSpacing: 0.72,
    lineHeight: 18,
  },
};
