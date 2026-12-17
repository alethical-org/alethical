import { Pressable, StyleSheet, Text, View } from 'react-native';
import { theme } from '../../theme/tokens';

export function LobbyingYearButtons({
  label,
  years,
  value,
  onChange,
}: {
  label: string;
  years: Array<number | null>;
  value?: number;
  onChange: (year: string) => void;
}) {
  const options = [
    ...new Set([
      ...years.filter((year): year is number => year != null),
      ...(value ? [value] : []),
    ]),
  ].sort((a, b) => b - a);
  return (
    <View accessibilityLabel={label} role="group" style={styles.years}>
      {[undefined, ...options].map((year) => {
        const active = value === year;
        return (
          <Pressable
            key={year ?? 'all'}
            accessibilityRole="button"
            aria-pressed={active}
            onPress={() => onChange(year ? String(year) : '')}
            style={({ pressed }) => [
              styles.year,
              active && styles.yearSelected,
              pressed && { opacity: 0.8 },
            ]}
          >
            <Text style={[styles.label, active && styles.yearSelectedLabel]}>
              {year ?? 'All years'}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  label: {
    fontFamily: theme.typography.body,
    fontSize: 16,
    fontWeight: '600',
    color: theme.colors.text.primary,
    fontVariant: ['tabular-nums'],
  },
  years: { marginVertical: 14, flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  year: {
    paddingHorizontal: 14,
    minHeight: 44,
    borderWidth: 1,
    borderColor: 'rgba(17,21,15,0.20)',
    borderRadius: 22,
    justifyContent: 'center',
  },
  yearSelected: {
    backgroundColor: theme.colors.text.greenOnLight,
    borderColor: theme.colors.text.greenOnLight,
  },
  yearSelectedLabel: { color: '#fff', fontWeight: '800' },
});
