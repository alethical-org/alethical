import { StandingLine } from '../../components/legislator/StandingLine';
import {
  notHeldYetLine,
  OFFICIAL_SERVICE_RECORD,
  pastServiceLines,
  seatStanding,
  TAKING_OFFICE_HEADING,
} from '../../lib/legislatorRosterViews';
import { isNotFoundError } from '../../data/api';
import { useEntityReturnPageNames } from '../../hooks/useEntityReturnPageNames';
import { useHistoryScrollRestoration } from '../../hooks/useHistoryScrollRestoration';
import { LegislatorPersonLink } from '../../components/candidates/LegislatorPersonLink';
import { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Image,
  Linking,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { useNavigation, useRoute } from '@react-navigation/native';
import Svg, { Circle, Path } from 'react-native-svg';

import { theme as t, prefersReducedMotion } from '../../theme/tokens';
import { profilePartyBadgeAppearance } from '../../theme/legislatorBadgeAppearance';
import { Footer, PageBackground, TopNav } from '../../theme/primitives';
import { Skeleton, useOneScreenTall } from '../../components/Skeleton';
import { GoBackLink } from '../../components/GoBackLink';
import { LinkArrowLabel } from '../../components/LinkArrow';
import { PageContextLabel } from '../../components/PageContextLabel';
import { VoteCountLinkChip } from '../../components/VoteCountLinkChip';
import { useFineHover } from '../../components/billDetail/interactions';
import { coAuthorCount, formatMonoDate, partyFull, plainBillSummary } from '../../lib/billDetail';
import {
  buildAskChips,
  currentDistrictLine,
  legislatorDisplayName,
  legislatorVoteLabel,
  servesNow,
  splitOfficeAddress,
} from '../../lib/legislatorProfile';
import { IaItem, MenuKey } from '../../navigation/ia';
import { externalLinkProps, linkProps, pressInsideLink, routePath } from '../../navigation/links';
import {
  useLegislator,
  useLegislatorCampaignMoney,
  useLegislatorVotes,
} from '../../hooks/useAppQueries';
import {
  CampaignMoneyTab,
  prefetchCampaignMoneyTab,
} from '../../components/campaignMoney/CampaignMoneyTabOnDemand';
import {
  LegislatorProfileTabs,
  type ProfileTab,
} from '../../components/campaignMoney/LegislatorProfileTabs';
import {
  campaignMoneyYearFilter,
  campaignMoneyYear,
  type CampaignMoneyYearFilter,
} from '../../lib/campaignMoneyYears';
import { Bill, Legislator } from '../../data/types';
import { formatLegislatureLabel } from '../../lib/sessionLabel';
import { BillTrackButton } from '../../components/billDetail/BillTrackButton';
import { SummaryUnavailableLine } from '../../components/SummaryUnavailableLine';
import { billHeadline, hasCurrentSummary } from '../../lib/billHeadline';
import { MobileShareSheet } from '../../components/share/MobileShareSheet';
import { useBillTracking } from '../../hooks/useBillTracking';
import { UNCOLLECTED_SESSIONS, useMemberBills } from '../../hooks/useMemberBills';
import {
  CARD_CONTENT_LAYER,
  CARD_CONTROL_LAYER,
  CARD_LINK_LAYER,
} from '../../lib/billCardControlLayers';
import { publicPageUrl } from '../../lib/share';
import { buildLegislatorShareContent, legislatorPageMetadata } from '../../lib/screenPageMetadata';
import { useDocumentTitle } from '../../navigation/documentTitle';
import { useResponsive } from '../../hooks/useResponsive';
import {
  ProfileOwnSections,
  ProfilePolicyAdsSection,
} from '../../components/policyAds/ProfileSections';
import { LegislatorClaimCard } from '../../components/policyAds/RequestPaidAd';
import { CLAIMED_PROFILES_BODY, CLAIMED_PROFILES_TITLE } from '../../lib/paidAdRequests';
import { legislatorTitleName } from '../../lib/profileContent';

const isWeb = Platform.OS === 'web';
const COLUMN_MAX = 640;

// Amber code-badge treatment (shared omnibus tokens — same badge as the web
// profile and the Bill Detail rail).
const AMBER_TEXT = t.colors.omnibus.text;
const CODE_BADGE_FILL = t.colors.omnibus.fill;
const CODE_BADGE_BORDER = t.colors.omnibus.border;

// ── small helpers ─────────────────────────────────────────────────────────────
function useHover(): [boolean, { onHoverIn: () => void; onHoverOut: () => void }] {
  const [hovered, setHovered] = useState(false);
  return [hovered, { onHoverIn: () => setHovered(true), onHoverOut: () => setHovered(false) }];
}

function initialsOf(name: string) {
  const parts = name
    .replace(/^(Senator|Representative|Sen\.|Rep\.)\s+/i, '')
    .split(/\s+/)
    .filter(Boolean);
  const first = parts[0]?.[0] ?? '';
  const last = parts.length > 1 ? (parts[parts.length - 1]?.[0] ?? '') : '';
  return (first + last).toUpperCase();
}

// Coarse 5-segment progress derived from the bill's REAL current status string
// (no separate progress data on the list payload). Reflects status, never invents.
function statusSegments(status: string): number {
  const s = status.toLowerCase();
  if (s.includes('veto')) return 4;
  if (s.includes('signed') || s.includes('law') || s.includes('enacted') || s.includes('chapter'))
    return 5;
  if (s.includes('passed') && s.includes('senate')) return 4;
  if (s.includes('passed')) return 3;
  if (s.includes('committee') || s.includes('referred')) return 2;
  return 1;
}

// ── shared inline components ────────────────────────────────────────────────
// Inline green text link with the approved drawn arrow.
// Serves both an in-app destination (default) and an external one (`external`) —
// the two calls below need different anchor behaviour, so the caller says which.
function TextLink({
  label,
  href,
  onPress,
  size = 15,
  external = false,
}: {
  label: string;
  href: string;
  onPress: () => void;
  size?: number;
  external?: boolean;
}) {
  const [hovered, hover] = useHover();
  return (
    <Pressable
      {...(external ? externalLinkProps(href, onPress) : linkProps(href, onPress))}
      {...hover}
    >
      <LinkArrowLabel
        label={label}
        style={[
          styles.textLink,
          { fontSize: size },
          hovered && { color: t.colors.brand.forest, textDecorationLine: 'underline' },
        ]}
      />
    </Pressable>
  );
}

function ShareIcon({
  color = t.colors.text.primary,
  size = 15,
}: {
  color?: string;
  size?: number;
}) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Circle cx={18} cy={5} r={2.6} stroke={color} strokeWidth={2} />
      <Circle cx={6} cy={12} r={2.6} stroke={color} strokeWidth={2} />
      <Circle cx={18} cy={19} r={2.6} stroke={color} strokeWidth={2} />
      <Path
        d="M8.4 10.7 L15.6 6.5 M8.4 13.3 L15.6 17.5"
        stroke={color}
        strokeWidth={2}
        strokeLinecap="round"
      />
    </Svg>
  );
}

// ── committees ──────────────────────────────────────────────────────────────
function CommitteeRow({ name, role }: { name: string; role?: string | null }) {
  return (
    <View style={styles.committeeRow}>
      <View style={styles.committeeBullet} />
      <View style={styles.committeeBody}>
        <Text style={styles.committeeName}>{name}</Text>
        {role ? (
          <View style={styles.leadershipBadge}>
            <Text style={styles.leadershipBadgeText}>{role.toUpperCase()}</Text>
          </View>
        ) : null}
      </View>
    </View>
  );
}

// ── chief-authored bill card ──────────────────────────────────────────────────

function BillCardView({
  bill,
  legislatorId,
  onOpen,
  onVotes,
  onOpenLegislator,
  tracked,
  onToggleTrack,
}: {
  bill: Bill;
  legislatorId: string;
  onOpen: () => void;
  onVotes: () => void;
  onOpenLegislator: (id: string) => void;
  tracked: boolean;
  onToggleTrack: () => void;
}) {
  const [hovered, hover] = useFineHover();
  const filled = statusSegments(bill.status);
  const tags = bill.aiAnalysis?.policyAreas ?? [];
  const summary =
    plainBillSummary(bill.aiAnalysis?.summary, { firstSentenceOnly: true }) || undefined;
  // Plain-language short title as the heading, else the Legislature's short
  // description, not the statutory run-on (#459, #2761).
  const cardTitle = billHeadline(bill).text;
  const coAuthors = coAuthorCount(bill);
  // Co-chief authors = the OTHER chief sponsors on this bill (grounded from
  // chief_sponsors), shown as "Co-chief author: …" like the design.
  const coChiefs = (bill.sponsors ?? []).filter(
    (s) => s.role === 'chief_author' && s.legislatorId !== legislatorId,
  );
  const movedDate = formatMonoDate(bill.updatedAt);
  return (
    <View
      style={[
        styles.billCard,
        hovered && styles.billCardHover,
        hovered && !prefersReducedMotion() && styles.billCardLift,
      ]}
    >
      <Pressable
        {...linkProps(routePath.bill(bill.id), onOpen)}
        accessibilityLabel={`Open ${bill.identifier}`}
        {...hover}
        style={styles.billCardOverlay}
      />
      <View style={styles.billCardContent}>
        <View style={styles.billTopRow}>
          <Text style={styles.codeBadge}>{bill.identifier}</Text>
          <Text style={styles.billStage}>{bill.status}</Text>
          <View style={styles.billTopSpacer} />
          <View style={styles.billCardControl}>
            <BillTrackButton
              billId={bill.id}
              size="card"
              tracked={tracked}
              onPress={pressInsideLink(onToggleTrack)}
            />
          </View>
        </View>
        <View style={styles.progressRow}>
          {Array.from({ length: 5 }, (_, i) => (
            <View
              key={i}
              style={[styles.progressSeg, i < filled ? styles.progressOn : styles.progressOff]}
            />
          ))}
        </View>
        {movedDate ? <Text style={styles.lastMoved}>LAST MOVED {movedDate}</Text> : null}
        <Text style={styles.billTitle}>{cardTitle}</Text>
        {summary ? <Text style={styles.billSummary}>{summary}</Text> : null}
        {!hasCurrentSummary(bill) ? (
          <SummaryUnavailableLine
            officialUrl={bill.officialLinks?.[0]?.url}
            linkLayerStyle={styles.billCardControl}
          />
        ) : null}
        {coChiefs.length > 0 || coAuthors > 0 ? (
          <Text style={styles.coAuthor}>
            {coChiefs.length > 0 ? (
              <>
                {coChiefs.length === 1 ? 'Co-chief author: ' : 'Co-chief authors: '}
                {coChiefs.map((s, i) => (
                  <Text key={s.legislatorId ?? s.name}>
                    {i > 0 ? ', ' : ''}
                    <Text
                      style={[styles.coAuthorLink, styles.billCardControl]}
                      // This link sits above the full-card bill link. Cancel the
                      // underlying link as a second guard for web pointer events.
                      onPress={
                        s.legislatorId
                          ? pressInsideLink(() => onOpenLegislator(s.legislatorId!))
                          : undefined
                      }
                    >
                      {s.name}
                    </Text>
                  </Text>
                ))}
                {coAuthors > 0 ? `   +${coAuthors} co-authors` : ''}
              </>
            ) : (
              `+${coAuthors} co-authors`
            )}
          </Text>
        ) : null}
      </View>
      {tags.length > 0 || bill.companion || bill.rollCallCount > 0 ? (
        <View style={[styles.tagRow, styles.billCardContent]}>
          {tags.slice(0, 3).map((tag) => (
            <View key={tag} style={styles.tag}>
              <Text style={styles.tagText}>{tag.toUpperCase()}</Text>
            </View>
          ))}
          {bill.companion ? (
            <View style={styles.companionChip}>
              <Text style={styles.companionChipText}>
                COMPANION {bill.companion.identifier} · {bill.companion.status.toUpperCase()}
              </Text>
            </View>
          ) : null}
          <View style={styles.billCardControl}>
            <VoteCountLinkChip
              count={bill.rollCallCount}
              href={routePath.bill(bill.id, { tab: 'votes' })}
              onPress={pressInsideLink(onVotes)}
            />
          </View>
        </View>
      ) : null}
    </View>
  );
}

// ── Ask about these issues ────────────────────────────────────────────────────
// Preset question rows hand off to the one-shot Ask answer flow (grounded-answers §9: the
// router produces an answer page, never opens chat directly).
function AskCard({ chips, onAsk }: { chips: string[]; onAsk: (q: string) => void }) {
  return (
    <View style={styles.askCard}>
      <Text
        accessibilityRole="header"
        aria-level={2}
        accessibilityLabel="Ask about these issues"
        style={styles.askTitle}
      >
        Ask about these issues
      </Text>
      <Text style={styles.askSub}>
        Topics from this legislator’s bills. Answers cite the public record.
      </Text>
      <View style={styles.askChips}>
        {chips.map((chip) => (
          <AskQuestionChip key={chip} label={chip} onPress={() => onAsk(chip)} />
        ))}
      </View>
    </View>
  );
}

function AskQuestionChip({ label, onPress }: { label: string; onPress: () => void }) {
  const [hovered, hover] = useFineHover();
  return (
    <Pressable
      accessibilityRole="button"
      onPress={onPress}
      {...hover}
      style={[styles.askChip, hovered && styles.askChipHover]}
    >
      <Text style={[styles.askChipText, hovered && styles.askChipTextHover]}>{label}</Text>
    </Pressable>
  );
}

// ── mobile screen ─────────────────────────────────────────────────────────────
export function LegislatorProfileMobileScreen() {
  const { isTablet } = useResponsive();
  const navigation = useNavigation<any>();
  const route = useRoute<any>();
  const { isTracked, toggleTrack } = useBillTracking();
  const oneScreenTall = useOneScreenTall();

  const params: Record<string, unknown> = route.params ?? {};
  const legislatorId = typeof params.legislatorId === 'string' ? params.legislatorId : '';

  const legQuery = useLegislator(legislatorId);
  // Back restores the saved reading position only once the legislator's own positions
  // and video, above the bills list, are drawn; restoring first lands a returning
  // reader as far below their bill as those sections are tall. A first visit has no
  // saved position and never waits, and a reader who scrolls first keeps their place.
  const [ownSettledFor, setOwnSettledFor] = useState<string | null>(null);
  const overviewTab = params.tab !== 'money';
  const scrollRestoration = useHistoryScrollRestoration(
    !legQuery.isLoading && (!legQuery.data || !overviewTab || ownSettledFor === legQuery.data.id),
    legislatorId,
    false,
    undefined,
    true,
  );
  const memberBills = useMemberBills(legislatorId, legQuery.data, 100);
  const votesQuery = useLegislatorVotes(servesNow(legQuery.data?.chamber) ? legislatorId : '', 1);

  // The money lives on its own address so it can carry its own freshness date and its
  // own year, neither of which the rest of the profile shares (#1329).
  const activeTab: ProfileTab = params.tab === 'money' ? 'money' : 'overview';
  const moneyYear = campaignMoneyYearFilter(
    typeof params.year === 'string' ? params.year : undefined,
  );
  const firstYear = moneyYear === 'all' ? campaignMoneyYear(undefined) : moneyYear;
  const moneyQuery = useLegislatorCampaignMoney(legislatorId, firstYear, {
    enabled: activeTab === 'money',
  });
  // The tab's pieces start downloading while the profile itself is still on its way,
  // instead of after it lands: this screen draws a skeleton until the person's record
  // arrives, and the tab used to wait for that record before asking for its own code.
  useEffect(() => {
    if (activeTab === 'money') void prefetchCampaignMoneyTab().catch(() => undefined);
  }, [activeTab]);

  const selectTab = (tab: ProfileTab) => {
    navigation.setParams({ tab: tab === 'overview' ? undefined : tab });
  };
  const selectMoneyYear = (year: CampaignMoneyYearFilter) => {
    navigation.setParams({ tab: 'money', year: String(year), contributionDetails: undefined });
  };

  const [openMenu, setOpenMenu] = useState<MenuKey | null>(null);
  const [shareOpen, setShareOpen] = useState(false);
  const [sessionOpen, setSessionOpen] = useState(false);
  const [showAllBills, setShowAllBills] = useState(false);
  const [shareHovered, shareHover] = useFineHover();
  const [sessionHovered, sessionHover] = useFineHover();
  const [seeMoreHovered, seeMoreHover] = useFineHover();

  const leg = legQuery.data;
  useEntityReturnPageNames(
    legislatorId ? `/legislators/${legislatorId}` : null,
    leg ? `/legislators/${leg.slug ?? leg.id}` : null,
    leg ? legislatorDisplayName(leg.name, leg.chamber) : null,
    isNotFoundError(legQuery.error),
  );
  // Same shared builder api/page.ts used for the first response (#1325).
  useDocumentTitle(
    legislatorId ? `/legislators/${legislatorId}` : null,
    leg
      ? legislatorPageMetadata({
          slug: leg.slug ?? leg.id,
          displayName: legislatorDisplayName(leg.name, leg.chamber),
          // Empty when the record names no current chamber, so the tab keeps the
          // honest served title instead of gaining `Minnesota Senate District
          // Unknown` (#2061). Built the same way as the served title.
          districtLine: currentDistrictLine(leg),
          incoming: Boolean(leg.incoming_service),
        }).title
      : null,
  );
  const sessionLabel = memberBills.session
    ? formatLegislatureLabel(memberBills.session)
    : 'Current session';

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

  const goToLegislatorList = () => navigation.navigate('Legislators');

  const shellProps = {
    openMenu,
    onOpenMenuChange: setOpenMenu,
    onNavigate: handleNavigate,
    onHome: () => navigation.navigate('Tabs', { screen: 'Home' }),
  };

  const shareContent = leg
    ? buildLegislatorShareContent({
        displayName: legislatorDisplayName(leg.name, leg.chamber),
        districtLine: currentDistrictLine(leg),
        incoming: Boolean(leg.incoming_service),
        moneyYear: activeTab === 'money' ? moneyYear : undefined,
        url: publicPageUrl(
          routePath.legislator(
            leg.slug ?? leg.id,
            activeTab === 'money'
              ? {
                  tab: 'money',
                  year: String(moneyYear),
                  contributionDetails: route.params?.contributionDetails,
                }
              : undefined,
          ),
        ),
      })
    : {
        subject: 'legislator' as const,
        title: 'Alethical',
        description: 'Minnesota’s legislative record, in plain language.',
        url: publicPageUrl('/'),
      };
  const openExternal = (url: string) => void Linking.openURL(url);

  const allBills = memberBills.bills;
  const previewVote = votesQuery.data?.[0];
  const visibleBills = showAllBills ? allBills : allBills.slice(0, 2);
  // The last seat or the next one, each with its dates. Never a seat held now.
  const seat = leg && !servesNow(leg.chamber) ? seatStanding(leg) : undefined;
  const pastLines = pastServiceLines(seat, leg?.totalAuthoredBills);
  const districtLine = leg ? (seat?.seat ?? currentDistrictLine(leg)) : '';
  const partyLabel =
    seat?.party ?? (leg?.party && servesNow(leg.chamber) ? partyFull(leg.party) : '');
  const claimCard = leg ? (
    <LegislatorClaimCard
      holdsSeat={servesNow(leg.chamber)}
      legislatorId={legislatorId}
      titleName={legislatorDisplayName(leg.name, leg.chamber)}
      frame={sectionFrame}
    />
  ) : null;
  const hasRealBio = leg?.bio ?? null;
  const committees = leg?.committeeAssignments ?? [];
  const service = leg?.legislativeService;
  // Peel a leading leadership title out of the office blob into its own labeled
  // row (never inline it into the mailing address) — mirrors the web profile.
  const office = leg?.officeAddress ? splitOfficeAddress(leg.officeAddress) : null;

  return (
    <PageBackground>
      <ScrollView
        {...scrollRestoration}
        style={styles.scroll}
        contentContainerStyle={styles.scrollContent}
      >
        <TopNav {...shellProps} />

        {/* Every state of this page holds a screenful, so the footer below it
            starts under the fold and nothing a reader can see moves when the
            record lands or the load fails (useOneScreenTall in
            components/Skeleton.tsx). */}
        <View style={oneScreenTall}>
          {legQuery.isLoading ? (
            <View accessible accessibilityLabel="Loading legislator">
              {/* hero skeleton (breadcrumb · eyebrow · portrait + name · meta) */}
              <View style={styles.heroOuter}>
                <View style={styles.column}>
                  <Skeleton width={110} height={16} style={styles.skGap20} />
                  <Skeleton width={150} height={12} />
                  <View style={styles.skHeroIdentity}>
                    <Skeleton width={88} height={104} radius={14} />
                    <Skeleton width="55%" height={26} radius={8} />
                  </View>
                  <Skeleton width={210} height={14} style={styles.skGap16} />
                </View>
              </View>
              {/* first card skeleton */}
              <View style={styles.column}>
                <Skeleton width="100%" height={200} radius={t.radii.card} style={styles.skGap8} />
              </View>
            </View>
          ) : legQuery.isError || !leg ? (
            <View style={styles.stateBox}>
              <Text style={styles.stateText}>Couldn’t load this legislator.</Text>
              <GoBackLink
                destinationName="Search legislators"
                href={routePath.legislators()}
                onPress={goToLegislatorList}
                mobile
              />
            </View>
          ) : (
            <>
              {/* HERO */}
              <View style={styles.heroOuter}>
                <View style={styles.column}>
                  <GoBackLink
                    destinationName="Search legislators"
                    href={routePath.legislators()}
                    onPress={goToLegislatorList}
                    mobile
                  />
                  <PageContextLabel style={styles.eyebrow}>Legislator profile</PageContextLabel>
                  <View testID="profile-hero-row" style={styles.heroIdentity}>
                    <View style={styles.portrait}>
                      {leg.photoUrl ? (
                        <Image
                          source={{ uri: leg.photoUrl }}
                          accessibilityLabel={leg.name}
                          style={styles.portraitImg}
                          // Fit-inside, never fill — see LEGISLATOR_PORTRAIT_HEIGHT
                          // in lib/legislatorSearch.ts for why (#1334).
                          resizeMode="contain"
                        />
                      ) : (
                        <Text style={styles.portraitInitials}>{initialsOf(leg.name)}</Text>
                      )}
                    </View>
                    <Text accessibilityRole="header" aria-level={1} style={styles.heroName}>
                      {legislatorDisplayName(leg.name, leg.chamber)}
                    </Text>
                  </View>
                  <LegislatorPersonLink slug={leg.slug ?? leg.id} />

                  <View style={styles.metaRow}>
                    {/* A record with no current service period says nothing about
                        what this person does now, so neither does this row: no
                        chamber, no district, no party. Same gate the first server
                        response uses (#2061). */}
                    <View style={styles.metaLeft}>
                      {districtLine ? <Text style={styles.metaText}>{districtLine}</Text> : null}
                      {partyLabel ? (
                        <View style={styles.partyPill}>
                          <Text numberOfLines={1} style={styles.partyPillText}>
                            {partyLabel}
                          </Text>
                        </View>
                      ) : null}
                    </View>
                    <Pressable
                      accessibilityRole="button"
                      accessibilityLabel="Share this legislator"
                      onPress={() => setShareOpen(true)}
                      {...shareHover}
                      style={[styles.shareBtn, shareHovered && styles.outlinedHover]}
                    >
                      <ShareIcon />
                      <Text style={styles.shareBtnText}>Share</Text>
                    </Pressable>
                  </View>
                  {seat ? <StandingLine standing={seat.standing} role={seat.role} phone /> : null}
                </View>
              </View>

              {seat?.standing === 'incoming' ? (
                <View style={styles.section}>
                  <View style={styles.column}>
                    <View style={styles.card}>
                      <Text accessibilityRole="header" aria-level={2} style={styles.cardTitle}>
                        {TAKING_OFFICE_HEADING}
                      </Text>
                      <View style={styles.serviceList}>
                        <Text style={[styles.serviceLine, styles.serviceLabel]}>{seat.starts}</Text>
                        <Text style={styles.serviceLine}>{notHeldYetLine(leg.name)}</Text>
                        {seat.url ? (
                          <TextLink
                            label="Official record"
                            href={seat.url}
                            onPress={() => openExternal(seat.url as string)}
                            external
                          />
                        ) : null}
                      </View>
                    </View>
                  </View>
                </View>
              ) : (
                <>
                  {/* TABS — Overview and Campaign money, each its own address (#1329) */}
                  <View style={styles.section}>
                    <View style={styles.column}>
                      <LegislatorProfileTabs
                        legislatorId={legislatorId}
                        active={activeTab}
                        year={String(moneyYear)}
                        onSelect={selectTab}
                      />
                    </View>
                  </View>

                  {activeTab === 'money' ? (
                    <View style={styles.section}>
                      <View style={[styles.column, isTablet && styles.moneyTabletColumn]}>
                        <CampaignMoneyTab
                          legislatorName={legislatorDisplayName(leg.name, leg.chamber)}
                          year={firstYear}
                          allYears={moneyYear === 'all'}
                          onSelectYear={selectMoneyYear}
                          contributionDetails={route.params?.contributionDetails}
                          onContributionDetailsChange={(value) =>
                            navigation.setParams({ contributionDetails: value })
                          }
                          money={moneyQuery.data}
                          isLoading={moneyQuery.isLoading}
                          isError={moneyQuery.isError}
                          moneyUpdatedAt={moneyQuery.dataUpdatedAt}
                          refetchMoney={moneyQuery.refetch}
                          isDesktop={false}
                          legislatorId={legislatorId}
                          onOpenSource={openExternal}
                        />
                      </View>
                    </View>
                  ) : (
                    <>
                      {/* BIOGRAPHY */}
                      {hasRealBio ? (
                        <View style={styles.section}>
                          <View style={styles.column}>
                            <View style={styles.card}>
                              <Text
                                accessibilityRole="header"
                                aria-level={2}
                                style={styles.cardTitle}
                              >
                                Biography
                              </Text>
                              <Text style={styles.bodyText}>{hasRealBio}</Text>
                            </View>
                          </View>
                        </View>
                      ) : null}

                      {/* COMMITTEES */}
                      {committees.length > 0 ? (
                        <View style={styles.section}>
                          <View style={styles.column}>
                            <View style={styles.card}>
                              <Text
                                accessibilityRole="header"
                                aria-level={2}
                                style={styles.cardTitle}
                              >
                                Committees
                              </Text>
                              <View style={styles.committeeList}>
                                {committees.map((c) => (
                                  <CommitteeRow key={c.name} name={c.name} role={c.role} />
                                ))}
                              </View>
                            </View>
                          </View>
                        </View>
                      ) : null}

                      {/* LEGISLATIVE SERVICE (issue #486) — renders only with real data */}
                      {service?.lines.length || pastLines.length || seat?.url ? (
                        <View style={styles.section}>
                          <View style={styles.column}>
                            <View style={styles.card}>
                              <Text
                                accessibilityRole="header"
                                aria-level={2}
                                style={styles.cardTitle}
                              >
                                Legislative Service
                              </Text>
                              <View style={styles.serviceList}>
                                {service?.lines.map((line, index) => (
                                  <Text key={`${line.label}-${index}`} style={styles.serviceLine}>
                                    <Text style={styles.serviceLabel}>{line.label}: </Text>
                                    {line.elected}
                                  </Text>
                                ))}
                                {service?.term ? (
                                  <Text style={styles.serviceLine}>
                                    <Text style={styles.serviceLabel}>Term: </Text>
                                    {service.term}
                                  </Text>
                                ) : null}
                                {pastLines.map((line, index) => (
                                  <Text
                                    key={line}
                                    style={[styles.serviceLine, index === 0 && styles.serviceLabel]}
                                  >
                                    {line}
                                  </Text>
                                ))}
                                {seat?.url ? (
                                  <TextLink
                                    label={OFFICIAL_SERVICE_RECORD}
                                    href={seat.url}
                                    onPress={() => openExternal(seat.url as string)}
                                    external
                                  />
                                ) : null}
                              </View>
                            </View>
                          </View>
                        </View>
                      ) : null}

                      {/* CONTACT */}
                      {leg.officeAddress || leg.phone || leg.profileUrl ? (
                        <View style={styles.section}>
                          <View style={styles.column}>
                            <View style={styles.card}>
                              <Text
                                accessibilityRole="header"
                                aria-level={2}
                                style={styles.cardTitle}
                              >
                                Contact
                              </Text>
                              <View style={styles.contactList}>
                                {office?.leadership ? (
                                  <View>
                                    <Text style={styles.contactLabel}>LEADERSHIP</Text>
                                    <Text style={styles.contactValue}>{office.leadership}</Text>
                                  </View>
                                ) : null}
                                {office?.address ? (
                                  <View>
                                    <Text style={styles.contactLabel}>CAPITOL OFFICE</Text>
                                    <Text style={styles.contactValue}>{office.address}</Text>
                                  </View>
                                ) : null}
                                {leg.phone ? (
                                  <View>
                                    <Text style={styles.contactLabel}>PHONE</Text>
                                    <Text style={styles.contactValue}>{leg.phone}</Text>
                                  </View>
                                ) : null}
                                {leg.profileUrl ? (
                                  <TextLink
                                    label={`Official ${leg.chamber} profile`}
                                    href={leg.profileUrl}
                                    onPress={() => openExternal(leg.profileUrl as string)}
                                    external
                                  />
                                ) : null}
                              </View>
                            </View>
                          </View>
                        </View>
                      ) : null}

                      <ProfileOwnSections
                        frame={sectionFrame}
                        profile={{
                          kind: 'legislator',
                          id: leg.id,
                          titleName: legislatorTitleName(leg.name, leg.chamber),
                          shortName: legislatorDisplayName(leg.name, leg.chamber),
                        }}
                        onSettled={setOwnSettledFor}
                      />

                      {/* Right after Positions and video, or after Contact when there are none.
                      Someone who has left is not greeted by an ad request: theirs comes last. */}
                      {servesNow(leg.chamber) ? claimCard : null}

                      {/* CHIEF-AUTHORED BILLS */}
                      <View style={styles.section}>
                        <View style={styles.column}>
                          <Text
                            accessibilityRole="header"
                            aria-level={2}
                            style={styles.sectionHeading}
                          >
                            {memberBills.coAuthored ? 'Co-Authored Bills' : 'Chief-Authored Bills'}
                          </Text>
                          {/* Which session answered is unknown until it does. */}
                          {memberBills.sessionPending ? (
                            <View style={styles.sessionPending} />
                          ) : !servesNow(leg.chamber) ? (
                            <Text style={styles.sessionPlain}>{sessionLabel}</Text>
                          ) : (
                            <View style={styles.sessionFilterWrap}>
                              <Pressable
                                accessibilityRole="button"
                                onPress={() => setSessionOpen((v) => !v)}
                                {...sessionHover}
                                style={[styles.sessionBtn, sessionHovered && styles.outlinedHover]}
                              >
                                <Text style={styles.sessionBtnText}>{sessionLabel}</Text>
                                <Svg width={14} height={14} viewBox="0 0 24 24" fill="none">
                                  <Path
                                    d="M6 9 L12 15 L18 9"
                                    stroke={t.colors.text.faint}
                                    strokeWidth={2.2}
                                    strokeLinecap="round"
                                    strokeLinejoin="round"
                                  />
                                </Svg>
                              </Pressable>
                              {sessionOpen ? (
                                <>
                                  <Pressable
                                    style={styles.popoverScrim}
                                    onPress={() => setSessionOpen(false)}
                                    accessibilityLabel="Close"
                                  />
                                  <View style={styles.popover} accessibilityRole="menu">
                                    {memberBills.sessions.map((session) => {
                                      const selected = session.slug === memberBills.session?.slug;
                                      return (
                                        <Pressable
                                          key={session.slug}
                                          accessibilityRole="menuitem"
                                          aria-current={selected ? 'true' : undefined}
                                          onPress={() => {
                                            setSessionOpen(false);
                                            setShowAllBills(false);
                                            memberBills.choose(session.slug);
                                          }}
                                          style={
                                            selected ? styles.popoverActive : styles.popoverPast
                                          }
                                        >
                                          <Text
                                            style={
                                              selected
                                                ? styles.popoverActiveText
                                                : styles.sessionBtnText
                                            }
                                          >
                                            {formatLegislatureLabel(session)}
                                          </Text>
                                          {selected ? (
                                            <Svg
                                              width={16}
                                              height={16}
                                              viewBox="0 0 24 24"
                                              fill="none"
                                            >
                                              <Path
                                                d="M5 12.5 L10 17.5 L19 7"
                                                stroke={t.colors.brand.graphics}
                                                strokeWidth={2.4}
                                                strokeLinecap="round"
                                                strokeLinejoin="round"
                                              />
                                            </Svg>
                                          ) : null}
                                        </Pressable>
                                      );
                                    })}
                                    {UNCOLLECTED_SESSIONS.map((s) => (
                                      <View key={s.sessionNumber} style={styles.popoverPast}>
                                        <Text style={styles.popoverPastText}>
                                          {formatLegislatureLabel(s)}
                                        </Text>
                                        <Svg width={14} height={14} viewBox="0 0 24 24" fill="none">
                                          <Path
                                            d="M5 11 h14 v9 h-14 Z"
                                            stroke={t.colors.text.faint}
                                            strokeWidth={2}
                                            strokeLinejoin="round"
                                          />
                                          <Path
                                            d="M8 11 V8 a4 4 0 0 1 8 0 v3"
                                            stroke={t.colors.text.faint}
                                            strokeWidth={2}
                                            strokeLinecap="round"
                                          />
                                        </Svg>
                                      </View>
                                    ))}
                                    <Text style={styles.popoverNote}>
                                      Past-session archives — including retired legislators — are on
                                      the roadmap.
                                    </Text>
                                  </View>
                                </>
                              ) : null}
                            </View>
                          )}

                          {memberBills.isLoading ? (
                            <View style={styles.billsLoading}>
                              <ActivityIndicator color={t.colors.brand.base} />
                            </View>
                          ) : memberBills.isError ? (
                            <View style={styles.billsError}>
                              <Text style={styles.emptyBills}>Couldn’t load bills</Text>
                              <Pressable
                                accessibilityRole="button"
                                onPress={() => void memberBills.retry()}
                                style={styles.sessionBtn}
                              >
                                <Text style={styles.sessionBtnText}>Try again</Text>
                              </Pressable>
                            </View>
                          ) : allBills.length === 0 ? (
                            <Text style={styles.emptyBills}>
                              No chief-authored bills in the {sessionLabel} on record yet
                            </Text>
                          ) : (
                            <View style={styles.billList}>
                              {visibleBills.map((bill) => (
                                <BillCardView
                                  key={bill.id}
                                  bill={bill}
                                  legislatorId={legislatorId}
                                  onOpen={() =>
                                    navigation.navigate('BillDetail', { billId: bill.id })
                                  }
                                  onVotes={() =>
                                    navigation.navigate('BillDetail', {
                                      billId: bill.id,
                                      tab: 'votes',
                                    })
                                  }
                                  onOpenLegislator={(id) =>
                                    navigation.navigate('LegislatorProfile', { legislatorId: id })
                                  }
                                  tracked={isTracked(bill.id)}
                                  onToggleTrack={() => toggleTrack(bill.id, bill.identifier)}
                                />
                              ))}
                              {allBills.length > 2 && !showAllBills ? (
                                <Pressable
                                  accessibilityRole="button"
                                  onPress={() => setShowAllBills(true)}
                                  {...seeMoreHover}
                                  style={[styles.seeMore, seeMoreHovered && styles.outlinedHover]}
                                >
                                  <Text style={styles.seeMoreText}>See more →</Text>
                                </Pressable>
                              ) : null}
                            </View>
                          )}
                        </View>
                      </View>

                      {/* ASK ABOUT THIS LEGISLATOR */}
                      {memberBills.asksAboutNow ? (
                        <View style={styles.section}>
                          <View style={styles.column}>
                            <AskCard
                              chips={buildAskChips(allBills)}
                              onAsk={(q) => navigation.navigate('Ask', { q, legislatorId })}
                            />
                          </View>
                        </View>
                      ) : null}

                      <ProfilePolicyAdsSection kind="legislator" id={leg.id} frame={sectionFrame} />
                      {servesNow(leg.chamber) ? null : claimCard}

                      {/* ON THE ROADMAP */}
                      {servesNow(leg.chamber) ? (
                        <View style={styles.section}>
                          <View style={styles.column}>
                            <View style={styles.roadmapZone}>
                              <Text
                                accessibilityRole="header"
                                aria-level={2}
                                style={styles.roadmapEyebrow}
                              >
                                ON THE ROADMAP
                              </Text>
                              <Text style={styles.roadmapSub}>Features we plan to build</Text>

                              <View style={styles.roadmapCard}>
                                <Text
                                  accessibilityRole="header"
                                  aria-level={3}
                                  style={styles.roadmapCardTitle}
                                >
                                  Why the votes?
                                </Text>
                                <Text style={styles.roadmapCardBody}>
                                  Wonder why {leg.shortName} voted that way? Once claimed, a
                                  legislator will have the option to explain any vote they cast —
                                  right here, in their own words, alongside the record.
                                </Text>
                                {previewVote ? (
                                  <View style={styles.votePreview}>
                                    <View style={styles.votePreviewTopRow}>
                                      <View style={styles.votePreviewCheck}>
                                        <Text style={styles.votePreviewCheckText}>✓</Text>
                                      </View>
                                      <Text style={styles.votePreviewVoted}>
                                        {legislatorVoteLabel(previewVote.vote)}
                                      </Text>
                                      <Text style={styles.votePreviewCode}>
                                        {previewVote.billCode}
                                      </Text>
                                      <Text style={styles.votePreviewMeta}>
                                        {formatMonoDate(previewVote.date)} ·{' '}
                                        {previewVote.chamber.toUpperCase()}
                                      </Text>
                                    </View>
                                    <View style={styles.votePreviewLines}>
                                      <View style={[styles.votePreviewLine, { width: '100%' }]} />
                                      <View style={[styles.votePreviewLine, { width: '72%' }]} />
                                    </View>
                                    <Text style={styles.votePreviewLabel}>
                                      LEGISLATOR’S EXPLANATION
                                    </Text>
                                  </View>
                                ) : null}
                              </View>

                              <View style={styles.roadmapCard}>
                                <Text
                                  accessibilityRole="header"
                                  aria-level={3}
                                  style={styles.roadmapCardTitle}
                                >
                                  {CLAIMED_PROFILES_TITLE}
                                </Text>
                                <Text style={styles.roadmapCardBody}>{CLAIMED_PROFILES_BODY}</Text>
                              </View>
                            </View>
                          </View>
                        </View>
                      ) : null}
                    </>
                  )}
                </>
              )}
            </>
          )}
        </View>

        {/* Outside the state branch on purpose: every state ends with the footer
            (loading, load error, loaded). On the short states it pins to the
            bottom of the window — see styles.footer in theme/primitives.tsx. */}
        {/* In-app routes, matching the desktop profile: the footer link's own
            href is /privacy and /terms, so sending the click to the marketing
            site would land somewhere other than the URL it advertises. */}
        <Footer
          onPrivacy={() => navigation.navigate('Privacy')}
          onTerms={() => navigation.navigate('Terms')}
        />
      </ScrollView>

      <MobileShareSheet
        visible={shareOpen}
        onClose={() => setShareOpen(false)}
        content={shareContent}
      />
    </PageBackground>
  );
}

/** A profile section in the phone and tablet column, drawn only when it has content. */
function sectionFrame(children: React.ReactNode) {
  return (
    <View style={styles.section}>
      <View style={styles.column}>{children}</View>
    </View>
  );
}

const styles = StyleSheet.create({
  scroll: { flex: 1 },
  // flexGrow: 1 fills the window on a short page so the footer lands at the
  // bottom (styles.footer in theme/primitives.tsx) instead of leaving a band
  // of background below it.
  scrollContent: { flexGrow: 1 },
  column: { width: '100%', maxWidth: COLUMN_MAX, alignSelf: 'center', paddingHorizontal: 20 },
  // The money tables need the accepted tablet gutter, not the overview's narrow column.
  moneyTabletColumn: { maxWidth: '100%', paddingHorizontal: 32 },
  // skeleton loading state (mirrors hero + first card)
  skGap8: { marginTop: 8 },
  skGap16: { marginTop: 16 },
  skGap20: { marginBottom: 20 },
  skHeroIdentity: { marginTop: 14, flexDirection: 'row', alignItems: 'center', gap: 16 },

  stateBox: { paddingVertical: 60, alignItems: 'center', gap: 12 },
  stateText: {
    fontFamily: t.typography.body,
    fontSize: t.fontSizes.lg,
    color: t.colors.text.muted,
  },

  textLink: {
    fontFamily: t.typography.ui,
    fontWeight: t.fontWeights.bold,
    color: t.colors.brand.deep,
  },

  // hero
  heroOuter: { paddingTop: 22, paddingBottom: 8 },
  eyebrow: {
    fontFamily: t.typography.ui,
    fontSize: t.fontSizes.label,
    fontWeight: t.fontWeights.bold,
    letterSpacing: 2.4,
    color: t.colors.brand.deep,
  },
  heroIdentity: { marginTop: 14, flexDirection: 'row', alignItems: 'center', gap: 16 },
  portrait: {
    width: 88,
    height: 114,
    borderRadius: 14,
    overflow: 'hidden',
    borderWidth: 1,
    borderColor: t.colors.alpha.ink08,
    backgroundColor: t.colors.surfaces.s300,
    alignItems: 'center',
    justifyContent: 'center',
  },
  portraitImg: { width: '100%', height: '100%' },
  portraitInitials: {
    fontFamily: t.typography.title,
    fontSize: 30,
    fontWeight: t.fontWeights.heavy,
    color: t.colors.text.faint,
  },
  heroName: {
    flex: 1,
    fontFamily: t.typography.title,
    fontSize: 32,
    lineHeight: 34,
    fontWeight: t.fontWeights.heavy,
    letterSpacing: -0.5,
    color: t.colors.text.primary,
  },
  metaRow: {
    marginTop: 16,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
  },
  metaLeft: { flex: 1, flexDirection: 'row', alignItems: 'center', gap: 10, flexWrap: 'wrap' },
  metaText: {
    fontFamily: t.typography.body,
    fontSize: t.fontSizes.subhead,
    color: t.colors.text.muted,
  },
  partyPill: profilePartyBadgeAppearance.phone.container,
  partyPillText: profilePartyBadgeAppearance.phone.text,
  shareBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 7,
    backgroundColor: t.colors.surfaces.base,
    borderWidth: 1,
    borderColor: t.colors.alpha.ink16,
    borderRadius: 10,
    paddingVertical: 10,
    // Leading share glyph, so 3px less on the left (docs/design/design-principles.md §2, Optical centering).
    paddingLeft: 11,
    paddingRight: 14,
  },
  outlinedHover: { backgroundColor: '#f7f8fa', borderColor: 'rgba(17,21,15,0.3)' },
  shareBtnText: {
    fontFamily: t.typography.ui,
    fontSize: 15,
    fontWeight: t.fontWeights.semibold,
    color: t.colors.text.primary,
  },

  // sections + cards
  section: { paddingTop: 16 },
  card: {
    backgroundColor: t.colors.surfaces.base,
    borderWidth: 1,
    borderColor: t.colors.alpha.ink08,
    borderRadius: 18,
    padding: 22,
    ...(t.shadows.card as object),
  },
  cardTitle: {
    fontFamily: t.typography.title,
    fontSize: t.fontSizes.h3,
    fontWeight: t.fontWeights.heavy,
    letterSpacing: -0.22,
    color: t.colors.text.primary,
  },
  bodyText: {
    marginTop: 12,
    fontFamily: t.typography.body,
    fontSize: t.fontSizes.subhead,
    lineHeight: 26,
    color: t.colors.text.secondary,
  },
  sectionHeading: {
    fontFamily: t.typography.title,
    fontSize: t.fontSizes.h3,
    fontWeight: t.fontWeights.heavy,
    letterSpacing: -0.22,
    color: t.colors.text.primary,
    marginBottom: 12,
  },

  // legislative service (issue #486)
  serviceList: { marginTop: 16, gap: 10 },
  serviceLine: {
    fontFamily: t.typography.body,
    fontSize: t.fontSizes.subhead,
    lineHeight: 26,
    color: t.colors.text.secondary,
  },
  serviceLabel: { fontWeight: t.fontWeights.bold, color: t.colors.text.primary },

  // committees
  committeeList: { marginTop: 16, gap: 13 },
  committeeRow: { flexDirection: 'row', alignItems: 'flex-start', gap: 10 },
  committeeBullet: {
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: t.colors.brand.base,
    marginTop: 8,
  },
  committeeBody: { flex: 1, flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap' },
  committeeName: {
    fontFamily: t.typography.body,
    fontSize: t.fontSizes.subhead,
    color: t.colors.text.primary,
  },
  leadershipBadge: {
    paddingVertical: 3,
    paddingHorizontal: 10,
    backgroundColor: t.colors.tint.t150,
    borderWidth: 1,
    borderColor: t.colors.tint.border,
    borderRadius: 999,
  },
  leadershipBadgeText: {
    fontFamily: t.typography.mono,
    fontSize: 10,
    fontWeight: t.fontWeights.bold,
    letterSpacing: 0.9,
    color: t.colors.brand.deep,
  },

  // contact
  contactList: { marginTop: 16, gap: 15 },
  contactLabel: {
    fontFamily: t.typography.mono,
    fontSize: t.fontSizes.caption,
    fontWeight: t.fontWeights.bold,
    letterSpacing: 1.3,
    color: t.colors.text.faint,
  },
  contactValue: {
    marginTop: 6,
    fontFamily: t.typography.body,
    fontSize: t.fontSizes.body,
    lineHeight: 22,
    color: t.colors.text.primary,
  },

  // session filter
  // As tall as the session button, so its arrival moves nothing below it.
  sessionPending: { height: 42, marginBottom: 16 },
  sessionPlain: {
    fontFamily: t.typography.ui,
    fontSize: t.fontSizes.body,
    fontWeight: t.fontWeights.medium,
    color: t.colors.text.muted,
    marginBottom: 16,
  },
  billsError: { alignItems: 'flex-start', gap: 14 },
  sessionFilterWrap: { position: 'relative', zIndex: 40, marginBottom: 16 },
  sessionBtn: {
    alignSelf: 'flex-start',
    flexDirection: 'row',
    alignItems: 'center',
    gap: 9,
    backgroundColor: t.colors.surfaces.base,
    borderWidth: 1,
    borderColor: t.colors.alpha.ink16,
    borderRadius: 11,
    paddingVertical: 10,
    // Trailing chevron, so 3px less on the right (docs/design/design-principles.md §2, Optical centering).
    paddingLeft: 14,
    paddingRight: 11,
  },
  sessionBtnText: {
    fontFamily: t.typography.ui,
    fontSize: t.fontSizes.body,
    fontWeight: t.fontWeights.semibold,
    color: t.colors.text.primary,
  },
  popoverScrim: {
    position: 'absolute',
    top: -1000,
    left: -1000,
    right: -1000,
    bottom: -1000,
    zIndex: 0,
  } as object,
  popover: {
    position: 'absolute',
    top: '100%',
    left: 0,
    marginTop: 8,
    zIndex: 1,
    width: 300,
    backgroundColor: t.colors.surfaces.base,
    borderWidth: 1,
    borderColor: t.colors.alpha.ink08,
    borderRadius: 14,
    padding: 8,
    ...(t.shadows.panel as object),
  },
  popoverActive: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
    backgroundColor: t.colors.tint.t50,
    borderRadius: 10,
    paddingVertical: 12,
    paddingHorizontal: 14,
  },
  popoverActiveText: {
    fontFamily: t.typography.ui,
    fontSize: t.fontSizes.body,
    fontWeight: t.fontWeights.bold,
    color: t.colors.brand.deep,
  },
  popoverPast: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
    paddingVertical: 12,
    paddingHorizontal: 14,
  },
  popoverPastText: {
    fontFamily: t.typography.ui,
    fontSize: t.fontSizes.body,
    fontWeight: t.fontWeights.medium,
    color: t.colors.text.faint,
  },
  popoverNote: {
    marginTop: 4,
    paddingTop: 10,
    paddingHorizontal: 14,
    paddingBottom: 6,
    borderTopWidth: 1,
    borderTopColor: t.colors.alpha.ink08,
    fontFamily: t.typography.body,
    fontSize: t.fontSizes.small,
    lineHeight: 19,
    color: t.colors.text.faint,
  },

  // bills
  billsLoading: { paddingVertical: 30, alignItems: 'center' },
  emptyBills: {
    fontFamily: t.typography.body,
    fontSize: t.fontSizes.body,
    color: t.colors.text.muted,
  },
  billList: { gap: 14 },
  billCard: {
    position: 'relative',
    backgroundColor: t.colors.surfaces.base,
    borderWidth: 1,
    borderColor: t.colors.alpha.ink08,
    borderRadius: 18,
    padding: 20,
    ...(t.shadows.card as object),
    ...(isWeb
      ? ({
          transitionProperty: 'border-color, box-shadow, transform',
          transitionDuration: '0.16s',
        } as object)
      : null),
  },
  billCardHover: {
    borderColor: 'rgba(45,212,126,0.85)',
    ...(isWeb ? ({ boxShadow: '0 22px 46px rgba(17,21,15,0.14)' } as object) : null),
  },
  billCardLift: { transform: [{ translateY: -3 }] },
  billCardOverlay: {
    ...CARD_LINK_LAYER,
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    borderRadius: 18,
  },
  billCardContent: isWeb ? CARD_CONTENT_LAYER : {},
  billCardControl: CARD_CONTROL_LAYER,
  billTopRow: { flexDirection: 'row', alignItems: 'center', gap: 11, flexWrap: 'wrap' },
  billTopSpacer: { flex: 1 },
  codeBadge: {
    fontFamily: t.typography.mono,
    fontSize: t.fontSizes.body,
    fontWeight: t.fontWeights.bold,
    letterSpacing: 0.5,
    color: AMBER_TEXT,
    backgroundColor: CODE_BADGE_FILL,
    borderWidth: 1,
    borderColor: CODE_BADGE_BORDER,
    borderRadius: t.radii.badge,
    paddingVertical: 5,
    paddingHorizontal: 11,
    overflow: 'hidden',
  },
  billStage: {
    fontFamily: t.typography.ui,
    fontSize: t.fontSizes.small,
    fontWeight: t.fontWeights.bold,
    color: t.colors.text.secondary,
  },
  progressRow: { marginTop: 12, flexDirection: 'row', alignItems: 'center', gap: 5 },
  progressSeg: { flex: 1, height: 7, borderRadius: 4 },
  progressOn: { backgroundColor: t.colors.brand.base },
  progressOff: { backgroundColor: t.colors.status.progressEmpty },
  lastMoved: {
    marginTop: 10,
    fontFamily: t.typography.mono,
    fontSize: t.fontSizes.caption,
    letterSpacing: 0.6,
    color: t.colors.text.faint,
  },
  billTitle: {
    marginTop: 12,
    fontFamily: t.typography.title,
    fontSize: 20,
    lineHeight: 24,
    fontWeight: t.fontWeights.bold,
    letterSpacing: -0.2,
    color: t.colors.text.primary,
  },
  billSummary: {
    marginTop: 10,
    fontFamily: t.typography.body,
    fontSize: t.fontSizes.body,
    lineHeight: 22,
    color: t.colors.text.secondary,
  },
  coAuthor: {
    marginTop: 9,
    fontFamily: t.typography.body,
    fontSize: t.fontSizes.small,
    color: t.colors.text.faint,
  },
  tagRow: { marginTop: 15, flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap' },
  tag: {
    paddingVertical: 6,
    paddingHorizontal: 11,
    backgroundColor: t.colors.surfaces.s400,
    borderRadius: 8,
  },
  tagText: {
    fontFamily: t.typography.ui,
    fontSize: t.fontSizes.caption,
    fontWeight: t.fontWeights.bold,
    letterSpacing: 0.6,
    color: t.colors.text.secondary,
  },
  seeMore: {
    marginTop: 0,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: t.colors.surfaces.base,
    borderWidth: 1,
    borderColor: t.colors.alpha.ink16,
    borderRadius: 14,
    paddingVertical: 15,
  },
  seeMoreText: {
    fontFamily: t.typography.ui,
    fontSize: t.fontSizes.subhead,
    fontWeight: t.fontWeights.bold,
    color: t.colors.text.primary,
  },

  // roadmap
  roadmapZone: {
    marginTop: 12,
    paddingTop: 26,
    borderTopWidth: 1,
    borderTopColor: t.colors.alpha.ink08,
  },
  roadmapEyebrow: {
    fontFamily: t.typography.mono,
    fontSize: t.fontSizes.label,
    fontWeight: t.fontWeights.bold,
    letterSpacing: 1.4,
    color: t.colors.text.faint,
  },
  roadmapSub: {
    marginTop: 10,
    marginBottom: 16,
    fontFamily: t.typography.body,
    fontSize: t.fontSizes.body,
    lineHeight: 22,
    color: t.colors.text.muted,
  },
  roadmapCard: {
    marginBottom: 14,
    backgroundColor: t.colors.surfaces.s100,
    borderWidth: 1,
    borderStyle: 'dashed',
    borderColor: 'rgba(17,21,15,0.22)',
    borderRadius: 16,
    padding: 22,
  },
  roadmapCardTitle: {
    fontFamily: t.typography.title,
    fontSize: 20,
    fontWeight: t.fontWeights.heavy,
    letterSpacing: -0.2,
    color: t.colors.text.primary,
  },
  roadmapCardBody: {
    marginTop: 11,
    fontFamily: t.typography.body,
    fontSize: t.fontSizes.body,
    lineHeight: 25,
    color: t.colors.text.secondary,
  },

  // co-author link + companion chip
  coAuthorLink: { color: t.colors.brand.deep, fontWeight: t.fontWeights.bold },
  companionChip: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 6,
    paddingHorizontal: 11,
    backgroundColor: t.colors.surfaces.base,
    borderWidth: 1,
    borderColor: t.colors.alpha.ink16,
    borderRadius: 8,
  },
  companionChipText: {
    fontFamily: t.typography.mono,
    fontSize: 10,
    fontWeight: t.fontWeights.bold,
    letterSpacing: 0.3,
    color: t.colors.brand.deep,
  },

  // ghosted sample-vote preview (Why the votes?)
  votePreview: {
    marginTop: 16,
    backgroundColor: t.colors.surfaces.base,
    borderWidth: 1,
    borderColor: t.colors.alpha.ink08,
    borderRadius: 12,
    paddingVertical: 16,
    paddingHorizontal: 18,
    opacity: 0.7,
  },
  votePreviewCheck: {
    width: 28,
    height: 28,
    borderRadius: 14,
    backgroundColor: t.colors.tint.t150,
    borderWidth: 1,
    borderColor: t.colors.tint.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  votePreviewCheckText: {
    fontSize: 14,
    fontWeight: t.fontWeights.heavy,
    color: t.colors.brand.graphics,
  },
  votePreviewTopRow: { flexDirection: 'row', alignItems: 'center', gap: 10, flexWrap: 'wrap' },
  votePreviewVoted: {
    fontFamily: t.typography.body,
    fontSize: 17,
    fontWeight: t.fontWeights.bold,
    color: t.colors.brand.deep,
  },
  votePreviewCode: {
    fontFamily: t.typography.mono,
    fontSize: 13,
    fontWeight: t.fontWeights.bold,
    letterSpacing: 0.52,
    color: AMBER_TEXT,
    backgroundColor: CODE_BADGE_FILL,
    borderWidth: 1,
    borderColor: CODE_BADGE_BORDER,
    borderRadius: 6,
    paddingVertical: 4,
    paddingHorizontal: 9,
    overflow: 'hidden',
  },
  votePreviewMeta: {
    fontFamily: t.typography.mono,
    fontSize: 11,
    letterSpacing: 0.55,
    color: '#6f756f',
  },
  votePreviewLines: { marginTop: 11, gap: 7 },
  votePreviewLine: { height: 9, borderRadius: 5, backgroundColor: '#eef0f1' },
  votePreviewLabel: {
    marginTop: 12,
    fontFamily: t.typography.mono,
    fontSize: 11,
    fontWeight: t.fontWeights.bold,
    letterSpacing: 1,
    color: '#6f756f',
  },

  // ask card
  askCard: {
    backgroundColor: t.colors.surfaces.base,
    borderWidth: 1,
    borderColor: t.colors.alpha.ink08,
    borderRadius: 18,
    padding: 22,
    ...(t.shadows.card as object),
  },
  askTitle: {
    fontFamily: t.typography.title,
    fontSize: t.fontSizes.h3,
    fontWeight: t.fontWeights.heavy,
    letterSpacing: -0.22,
    color: t.colors.text.primary,
  },
  askSub: {
    marginTop: 8,
    fontFamily: t.typography.body,
    fontSize: t.fontSizes.body,
    color: t.colors.text.muted,
  },
  askChips: { marginTop: 14, gap: 8 },
  askChip: {
    backgroundColor: t.colors.surfaces.base,
    borderWidth: 1,
    borderColor: t.colors.alpha.ink12,
    borderRadius: 12,
    paddingVertical: 11,
    paddingHorizontal: 14,
  },
  askChipText: {
    fontFamily: t.typography.ui,
    fontSize: t.fontSizes.small,
    fontWeight: t.fontWeights.medium,
    color: t.colors.text.secondary,
  },
  askChipHover: { borderColor: t.colors.purple.base },
  askChipTextHover: { color: t.colors.purple.base },
});
