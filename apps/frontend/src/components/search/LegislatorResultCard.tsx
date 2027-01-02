import { createElement, useEffect, useRef, useState } from 'react';
import { Image, Linking, Platform, Pressable, StyleSheet, Text, View } from 'react-native';

import { Legislator } from '../../data/types';
import { usePrefetchLegislator } from '../../hooks/useAppQueries';
import { partyFull } from '../../lib/billDetail';
import {
  LEGISLATOR_PORTRAIT_HEIGHT,
  LEGISLATOR_PORTRAIT_LOOKAHEAD,
  LEGISLATOR_PORTRAIT_WIDTH,
  billAuthorshipLabel,
  legislatorPortraitFallbackProps,
  legislatorPortraitImageProps,
  shouldShowLegislatorPortrait,
} from '../../lib/legislatorSearch';
import { linkProps, routePath } from '../../navigation/links';
import { prefersReducedMotion, theme as t } from '../../theme/tokens';

const isWeb = Platform.OS === 'web';

// Legislator card for the Search Legislators screen
// (docs/architecture/frontend-screen-system-design.md §7). The whole card links to the profile. There
// is NO follow/track action on this screen (follow-a-legislator is #151, v2).

// Every roster uses the same card. Incoming and Past cards carry no committees:
// the next term's are not assigned yet, and none are held for members who left.
type LegislatorCardData = Pick<
  Legislator,
  'id' | 'slug' | 'name' | 'chamber' | 'district' | 'party' | 'photoUrl'
> &
  (
    | (Pick<Legislator, 'committees' | 'focusAreas'> & { authoredCount?: number })
    | {
        standing: 'incoming' | 'past';
        /** The last day of a past term, already written out for a reader. */
        termEnd?: string;
        /** This person served again after the term shown. */
        laterService?: boolean;
        /** `null`: no bills on file. Absent: the server did not say. */
        billCount?: number | null;
        recordUrl?: string;
      }
  );

export const legislatorGrid = StyleSheet.create({
  grid: { marginTop: 22, flexDirection: 'row', flexWrap: 'wrap', gap: 18 },
  gridItem: { flexBasis: '48%', flexGrow: 1, minWidth: 0 },
  gridItemMobile: { flexBasis: '100%', width: '100%' },
});

interface LegislatorResultCardProps {
  legislator: LegislatorCardData;
  onPress?: () => void;
  portraitEager?: boolean;
  profileTab?: 'money';
}

function WebPortrait({
  eager,
  onError,
  photoUrl,
}: {
  eager: boolean;
  onError: () => void;
  photoUrl: string;
}) {
  const [sourceReady, setSourceReady] = useState(eager);
  const imageRef = useRef<HTMLImageElement | null>(null);

  useEffect(() => {
    if (eager) {
      setSourceReady(true);
      return;
    }
    if (sourceReady) return;
    if (typeof window === 'undefined' || typeof window.IntersectionObserver !== 'function') {
      setSourceReady(true);
      return;
    }

    const image = imageRef.current;
    if (!image) return;
    let scrollRoot: Element | null = image.parentElement;
    while (
      scrollRoot &&
      !['auto', 'scroll'].includes(window.getComputedStyle(scrollRoot).overflowY)
    ) {
      scrollRoot = scrollRoot.parentElement;
    }
    const observer = new window.IntersectionObserver(
      ([entry]) => {
        if (!entry?.isIntersecting) return;
        setSourceReady(true);
        observer.disconnect();
      },
      { root: scrollRoot, rootMargin: `${LEGISLATOR_PORTRAIT_LOOKAHEAD}px 0px` },
    );
    observer.observe(image);
    return () => observer.disconnect();
  }, [eager, sourceReady]);

  return createElement('img', {
    ...legislatorPortraitImageProps(eager),
    ref: imageRef,
    src: sourceReady ? photoUrl : undefined,
    onError,
    style: {
      display: 'block',
      width: '100%',
      // Height follows the photo's own proportions, so the frame ends exactly
      // where the picture does. Sources are 160 wide but 197-207 tall, so a
      // fixed height left a sliver of frame background showing under the
      // shorter ones (#1334). Letting the photo set the height needs no
      // fitting rule at all: there is nothing to crop and nothing left over.
      // The width/height attributes still reserve the right space before the
      // file arrives, so the row does not jump when it loads.
      height: 'auto',
    },
  });
}

function initials(name: string): string {
  const parts = name.trim().split(/\s+/);
  const first = parts[0]?.[0] ?? '';
  const last = parts.length > 1 ? (parts[parts.length - 1][0] ?? '') : '';
  return (first + last).toUpperCase();
}

function chamberTitle(chamber: string): string {
  return chamber === 'Senate' ? 'State Senator' : 'State Representative';
}

/** What this person does, will do or did, in one line. */
function rosterRole(
  chamber: string,
  standing: 'incoming' | 'past',
  termEnd?: string,
  laterService?: boolean,
): string {
  const title = chamberTitle(chamber);
  if (standing === 'incoming') return `Incoming ${title}`;
  if (!termEnd) return `Former ${title}`;
  return laterService ? `${title}, term ended ${termEnd}` : `${title} until ${termEnd}`;
}

// Interim authored count: prefer an explicit prop; else parse the "N authored
// bills" string the list API currently packs into focusAreas (see #291/#296).
function authoredCount(data: Pick<Legislator, 'focusAreas'> & { authoredCount?: number }): number {
  if (typeof data.authoredCount === 'number') return data.authoredCount;
  for (const area of data.focusAreas ?? []) {
    const match = area.match(/(\d[\d,]*)\s*(?:bills?\s*authored|authored\s*bills?)/i);
    if (match) return Number(match[1].replace(/,/g, ''));
  }
  return 0;
}

export function LegislatorResultCard({
  legislator,
  onPress,
  portraitEager = true,
  profileTab,
}: LegislatorResultCardProps) {
  const [hovered, setHovered] = useState(false);
  // Fall back to initials when the portrait 404s, not just when the record has no
  // URL — the photos are hosted on lrl.mn.gov, so a member's file can disappear
  // without our record changing. Same treatment as the profile hero's Portrait.
  const [photoFailed, setPhotoFailed] = useState(false);
  const prefetchLegislator = usePrefetchLegislator();
  // Warm the profile cache on navigation intent so the profile opens without its
  // "Loading legislator…" spinner.
  // Warm with the slug so the cache key matches the profile screen's fetch (its
  // param comes from the slug URL), not the UUID.
  const otherRoster = 'standing' in legislator;
  const standing = otherRoster ? legislator.standing : undefined;
  const recordUrl = otherRoster ? legislator.recordUrl : undefined;
  const warm = () => {
    if (!recordUrl) prefetchLegislator(legislator.slug ?? legislator.id);
  };
  const committees = otherRoster ? [] : (legislator.committees ?? []);
  const seatLine = [
    legislator.chamber,
    legislator.district ? `District ${legislator.district}` : null,
  ]
    .filter(Boolean)
    .join(' · ');
  const shown = committees.slice(0, 2);
  const extra = committees.length - shown.length;
  const authored = otherRoster ? legislator.billCount : authoredCount(legislator);
  const portraitUrl = legislator.photoUrl;
  const showingPortrait = shouldShowLegislatorPortrait(portraitUrl, photoFailed);
  const profilePath =
    recordUrl ??
    routePath.legislator(
      legislator.slug ?? legislator.id,
      profileTab ? { tab: profileTab } : undefined,
    );

  return (
    <Pressable
      {...linkProps(
        profilePath,
        recordUrl && !isWeb ? () => void Linking.openURL(recordUrl) : onPress,
      )}
      onPressIn={warm}
      onHoverIn={() => {
        setHovered(true);
        warm();
      }}
      onHoverOut={() => setHovered(false)}
      style={[
        styles.card,
        hovered && styles.cardHover,
        hovered && !prefersReducedMotion() && styles.cardLift,
      ]}
    >
      <View style={styles.topRow}>
        <View
          style={[
            styles.avatar,
            standing && styles.avatarNotServing,
            showingPortrait && styles.avatarPhotoFrame,
          ]}
        >
          {showingPortrait ? (
            // Decorative: the name is already text beside it, so labelling the
            // portrait would make a screen reader read the name twice inside
            // this one link.
            isWeb ? (
              <WebPortrait
                eager={portraitEager}
                photoUrl={portraitUrl}
                onError={() => setPhotoFailed(true)}
              />
            ) : (
              <Image
                accessibilityElementsHidden
                source={{ uri: portraitUrl }}
                // Matches the web branch above: fit inside, never crop (#1334).
                resizeMode="contain"
                onError={() => setPhotoFailed(true)}
                style={styles.avatarPhoto}
              />
            )
          ) : (
            <Text
              {...legislatorPortraitFallbackProps()}
              style={[styles.avatarText, standing && styles.avatarTextNotServing]}
            >
              {initials(legislator.name)}
            </Text>
          )}
        </View>
        <View style={styles.info}>
          <View style={styles.nameRow}>
            <Text style={styles.name}>{legislator.name}</Text>
            {legislator.party ? (
              <View style={styles.partyChip}>
                <Text style={styles.partyText}>{partyFull(legislator.party)}</Text>
              </View>
            ) : null}
          </View>
          {seatLine ? <Text style={styles.subMeta}>{seatLine}</Text> : null}
          {legislator.chamber ? (
            <View style={styles.roleRow}>
              <View
                style={[
                  styles.roleDot,
                  standing === 'incoming' && styles.roleDotIncoming,
                  standing === 'past' && styles.roleDotPast,
                ]}
              />
              <Text
                style={[
                  styles.roleText,
                  standing === 'incoming' && styles.roleTextIncoming,
                  standing === 'past' && styles.roleTextPast,
                ]}
              >
                {otherRoster
                  ? rosterRole(
                      legislator.chamber,
                      legislator.standing,
                      legislator.termEnd,
                      legislator.laterService,
                    )
                  : chamberTitle(legislator.chamber)}
              </Text>
            </View>
          ) : null}
        </View>
      </View>

      {authored !== undefined && (
        <>
          <View style={styles.divider} />

          {committees.length > 0 ? (
            <View style={styles.committeeRow}>
              {shown.map((committee) => (
                <View key={committee} style={styles.committeeChip}>
                  <Text style={styles.committeeText}>{committee}</Text>
                </View>
              ))}
              {extra > 0 ? <Text style={styles.moreText}>+{extra} more</Text> : null}
            </View>
          ) : null}

          {authored === null ? (
            <Text style={styles.activity}>No bills in our records yet</Text>
          ) : (
            <Text style={styles.activity}>
              <Text style={styles.activityNum}>{authored}</Text>
              {billAuthorshipLabel(authored).slice(String(authored).length)}
            </Text>
          )}
        </>
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: {
    // Cards in one row share a height, whatever each one holds.
    flexGrow: 1,
    backgroundColor: t.colors.surfaces.base,
    borderWidth: 1,
    borderColor: t.colors.alpha.ink08,
    borderRadius: 18,
    paddingVertical: 24,
    paddingHorizontal: 26,
    gap: 16,
    ...(t.shadows.card as object),
    ...(isWeb
      ? ({
          transitionProperty: 'border-color, box-shadow, transform',
          transitionDuration: '0.15s',
        } as object)
      : null),
  },
  cardHover: {
    borderColor: 'rgba(45,212,126,0.55)',
    ...(t.shadows.lg as object),
  },
  cardLift: { transform: [{ translateY: -3 }] },
  topRow: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'flex-start', gap: 14 },
  avatar: {
    width: LEGISLATOR_PORTRAIT_WIDTH,
    height: LEGISLATOR_PORTRAIT_HEIGHT,
    borderRadius: 12,
    flexShrink: 0,
    backgroundColor: t.colors.tint.t150,
    borderWidth: 1,
    borderColor: t.colors.tint.border,
    alignItems: 'center',
    justifyContent: 'center',
    // Clips the portrait and initials fallback to the same rounded rectangle.
    overflow: 'hidden',
  },
  avatarNotServing: {
    backgroundColor: t.colors.alpha.ink06,
    borderColor: t.colors.alpha.ink10,
  },
  avatarTextNotServing: { color: t.colors.text.secondary },
  // Applied only when a real photo is showing. The fixed height above exists to
  // give the initials fallback a box; a photo sets its own height, and the tint
  // behind it would only ever be visible as a sliver where the two disagree.
  avatarPhotoFrame: { height: 'auto', backgroundColor: 'transparent' },
  // Phone builds cannot read the file's proportions before it arrives, so they
  // use the shape of the common source (160x206) and still fit-inside, which
  // leaves at most a hairline on the few shorter photos and never crops.
  avatarPhoto: { width: '100%', aspectRatio: 160 / 206 },
  avatarText: {
    fontFamily: t.typography.title,
    fontSize: t.fontSizes.subhead,
    fontWeight: t.fontWeights.heavy,
    color: t.colors.brand.deep,
  },
  info: {
    flex: 1,
    minWidth: 0,
    gap: 4,
    // When enlarged type leaves too little room for the title alongside the
    // portrait, let the details use the whole next line.
    ...(isWeb ? ({ minWidth: 'min(100%, 8.5em)' } as object) : null),
  },
  nameRow: { flexDirection: 'row', alignItems: 'center', gap: 10, flexWrap: 'wrap' },
  name: {
    maxWidth: '100%',
    fontFamily: t.typography.title,
    fontSize: t.fontSizes.h4,
    fontWeight: t.fontWeights.heavy,
    color: t.colors.text.primary,
  },
  partyChip: {
    maxWidth: '100%',
    backgroundColor: t.colors.surfaces.s400,
    borderRadius: t.radii.pill,
    paddingVertical: 3,
    paddingHorizontal: 9,
  },
  partyText: {
    textAlign: 'center',
    fontFamily: t.typography.ui,
    fontSize: t.fontSizes.caption,
    fontWeight: t.fontWeights.bold,
    letterSpacing: 0.6,
    color: t.colors.text.secondary,
  },
  subMeta: {
    fontFamily: t.typography.body,
    fontSize: t.fontSizes.small,
    color: t.colors.text.muted,
  },
  // The dot sits on the first line, so a line that wraps does not float it between 2.
  roleRow: { flexDirection: 'row', alignItems: 'flex-start', gap: 6, marginTop: 1 },
  roleDot: {
    width: 6,
    height: 6,
    marginTop: 5,
    borderRadius: 3,
    backgroundColor: t.colors.brand.base,
  },
  // Green means serving now, and only that. A ring is not yet, a gray dot no longer;
  // the words beside each one carry the meaning on their own.
  roleDotIncoming: {
    backgroundColor: 'transparent',
    borderWidth: 1.5,
    borderColor: t.colors.text.primary,
  },
  roleDotPast: { backgroundColor: t.colors.text.faint },
  roleTextIncoming: { color: t.colors.text.primary },
  roleTextPast: { color: t.colors.text.secondary },
  roleText: {
    flexShrink: 1,
    minWidth: 0,
    fontFamily: t.typography.ui,
    fontSize: t.fontSizes.meta,
    lineHeight: 16,
    fontWeight: t.fontWeights.bold,
    color: t.colors.brand.deep,
  },
  divider: { height: 1, backgroundColor: t.colors.alpha.ink08 },
  committeeRow: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 8 },
  committeeChip: {
    maxWidth: '100%',
    backgroundColor: t.colors.surfaces.s400,
    borderRadius: t.radii.sm,
    paddingVertical: 6,
    paddingHorizontal: 12,
  },
  committeeText: {
    fontFamily: t.typography.ui,
    fontSize: t.fontSizes.label,
    fontWeight: t.fontWeights.semibold,
    color: t.colors.text.secondary,
  },
  moreText: {
    fontFamily: t.typography.ui,
    fontSize: t.fontSizes.label,
    fontWeight: t.fontWeights.semibold,
    color: t.colors.text.faint,
  },
  activity: {
    fontFamily: t.typography.body,
    fontSize: t.fontSizes.small,
    color: t.colors.text.secondary,
  },
  activityNum: { fontWeight: t.fontWeights.heavy, color: t.colors.text.primary },
});
