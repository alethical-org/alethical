import { useState, type ReactNode } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { NOT_HELD_YET, TAKING_OFFICE_HEADING } from '../../lib/legislatorRosterViews';
import { useResponsive } from '../../hooks/useResponsive';
import { theme as t } from '../../theme/tokens';

/** A new member's only card until the record holds something about them. */
export function TakingOfficeCard({ starts, children }: { starts: string; children?: ReactNode }) {
  const { isMobile: isPhone } = useResponsive();
  return (
    <View style={[styles.card, isPhone ? styles.cardPhone : styles.columns]}>
      <View style={!isPhone && [styles.column, styles.dateColumn]}>
        <Text
          accessibilityRole="header"
          aria-level={2}
          style={[styles.heading, isPhone && styles.headingPhone]}
        >
          {TAKING_OFFICE_HEADING}
        </Text>
        <Text style={styles.starts}>{starts}</Text>
      </View>
      <View style={[styles.detail, !isPhone && styles.column]}>
        <Text style={styles.body}>{NOT_HELD_YET}</Text>
        {children}
      </View>
    </View>
  );
}

export function ProfileLoadError({ onRetry }: { onRetry: () => void }) {
  const { isMobile: isPhone } = useResponsive();
  return (
    <View role="alert" style={[styles.card, isPhone && styles.cardPhone, styles.error]}>
      <Text
        accessibilityRole="header"
        aria-level={1}
        style={[styles.heading, isPhone && styles.headingPhone]}
      >
        Couldn’t load this legislator
      </Text>
      <RetryButton onRetry={onRetry} />
    </View>
  );
}

export function BillsLoadError({ onRetry }: { onRetry: () => void }) {
  return (
    <View role="alert" style={styles.error}>
      <Text style={styles.body}>Couldn’t load bills</Text>
      <RetryButton onRetry={onRetry} />
    </View>
  );
}

function RetryButton({ onRetry }: { onRetry: () => void }) {
  const [hovered, setHovered] = useState(false);
  return (
    <Pressable
      accessibilityRole="button"
      onPress={onRetry}
      onHoverIn={() => setHovered(true)}
      onHoverOut={() => setHovered(false)}
      style={[styles.retry, hovered && styles.retryHover]}
    >
      <Text style={styles.retryText}>Try again</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: t.colors.surfaces.base,
    borderWidth: 1,
    borderColor: t.colors.alpha.ink08,
    borderRadius: t.radii.lg,
    paddingVertical: 32,
    paddingHorizontal: 34,
    ...(t.shadows.card as object),
  },
  cardPhone: { borderRadius: 18, paddingVertical: 22, paddingHorizontal: 22, gap: 14 },
  columns: { flexDirection: 'row', gap: 32 },
  column: { flex: 1, minWidth: 0 },
  // Holds the date on 1 line at every tablet width.
  dateColumn: { minWidth: 270 },
  heading: {
    fontFamily: t.typography.title,
    fontSize: 30,
    fontWeight: t.fontWeights.heavy,
    letterSpacing: -0.6,
    color: t.colors.text.primary,
  },
  headingPhone: { fontSize: 23, letterSpacing: -0.4 },
  starts: {
    marginTop: 10,
    fontFamily: t.typography.body,
    fontSize: 18,
    lineHeight: 26,
    fontWeight: t.fontWeights.bold,
    color: t.colors.text.primary,
  },
  detail: { gap: 14 },
  body: {
    fontFamily: t.typography.body,
    fontSize: 17,
    lineHeight: 26,
    color: t.colors.text.secondary,
  },
  error: { alignItems: 'flex-start', gap: 18 },
  // 44 tall, so a thumb can find it.
  retry: {
    minHeight: 44,
    justifyContent: 'center',
    paddingHorizontal: 20,
    borderWidth: 1,
    borderColor: t.colors.alpha.ink16,
    borderRadius: t.radii.md,
    backgroundColor: t.colors.surfaces.base,
  },
  retryHover: { backgroundColor: t.colors.surfaces.s200, borderColor: t.colors.alpha.ink32 },
  retryText: {
    fontFamily: t.typography.ui,
    fontSize: 16,
    fontWeight: t.fontWeights.bold,
    color: t.colors.text.primary,
  },
});
