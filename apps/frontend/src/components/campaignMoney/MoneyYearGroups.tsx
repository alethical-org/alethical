import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { campaignMoneyHistoryYears } from '../../lib/campaignMoneyYears';
import { theme as t } from '../../theme/tokens';

/**
 * A report's coverage, disclosure thresholds and confirmation apply to that
 * filing year. Reuse the annual reads and keep each source with its figures.
 * Don't start a decade of full payment lists on first paint.
 */
export function MoneyYearGroups({ children }: { children: (year: number) => ReactNode }) {
  return (
    <View style={styles.groups}>
      {campaignMoneyHistoryYears().map((year, index) => (
        <MoneyYearGroup key={year} year={year} first={index === 0}>
          {children(year)}
        </MoneyYearGroup>
      ))}
    </View>
  );
}

function MoneyYearGroup({
  year,
  first,
  children,
}: {
  year: number;
  first: boolean;
  children: ReactNode;
}) {
  const ref = useRef<View>(null);
  const [visible, setVisible] = useState(first);
  useEffect(() => {
    if (visible || typeof IntersectionObserver === 'undefined') return;
    const node = ref.current;
    if (typeof Element === 'undefined' || !(node instanceof Element)) {
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) setVisible(true);
      },
      { rootMargin: '400px 0px' },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [visible]);
  return (
    <View ref={ref} style={styles.group} role="region" aria-label={`Filing year ${year}`}>
      <Text accessibilityRole="header" aria-level={2} style={styles.heading}>
        Filing year {year}
      </Text>
      {visible ? (
        children
      ) : (
        <View style={styles.placeholder}>
          <Pressable
            accessibilityRole="button"
            onPress={() => setVisible(true)}
            style={styles.load}
          >
            <Text style={styles.loadLabel}>Load records for {year}</Text>
          </Pressable>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  groups: { gap: 40 },
  group: { gap: 16 },
  heading: {
    color: t.colors.text.primary,
    fontFamily: t.typography.body,
    fontWeight: '600',
    fontSize: 20,
    fontVariant: ['tabular-nums'],
  },
  placeholder: { minHeight: 560 },
  load: { minHeight: 44, justifyContent: 'center', alignSelf: 'flex-start' },
  loadLabel: { color: t.colors.text.primary, fontFamily: t.typography.body, fontSize: 16 },
});
