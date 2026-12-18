import { Pressable, StyleSheet, Text, View } from 'react-native';
import {
  campaignMoneyHistoryYears,
  type CampaignMoneyYearFilter,
} from '../../lib/campaignMoneyYears';
import { CAMPAIGN_MONEY_COLORS as c } from '../../lib/campaignMoneyColors';
import { theme as t } from '../../theme/tokens';
import { yearFilterButtonStyle, yearFilterLabelStyle } from '../../theme/yearFilters';

/**
 * The year switch.
 *
 * Each year has its own web address, so a figure someone sends to
 * somebody else arrives showing the year they were looking at. Deliberately not a
 * copy of the session pill at the head of Chief-Authored Bills: that pill counts a
 * two-year legislature, and this counts a calendar year, which is the unit
 * Minnesota's own reports use.
 */
export function YearControl({
  year,
  onSelect,
  fullWidth = false,
  namesOnlyYears = new Set<number>(),
  years = campaignMoneyHistoryYears(),
}: {
  year: CampaignMoneyYearFilter;
  surface?: 'committee' | 'profile';
  onSelect: (year: CampaignMoneyYearFilter) => void;
  /** Let year buttons share available space while wrapping at their natural width. */
  fullWidth?: boolean;
  namesOnlyYears?: ReadonlySet<number>;
  years?: readonly number[];
}) {
  return (
    <View
      style={[styles.years, fullWidth && styles.yearsFull]}
      role="group"
      aria-label="Choose a year"
    >
      <Text aria-hidden style={styles.yearWord}>
        Year
      </Text>
      {['all' as const, ...years].map((option) => {
        const label = option === 'all' ? 'All years' : String(option);
        const namesOnly = option !== 'all' && namesOnlyYears.has(option);
        const active = option === year;
        return (
          <Pressable
            key={option}
            onPress={() => onSelect(option)}
            accessibilityRole="button"
            // aria-pressed rather than accessibilityState: the second is dropped on
            // the way to the browser, so a screen reader would hear no difference
            // between the year in view and the one beside it.
            aria-pressed={active}
            accessibilityLabel={`${label}${namesOnly ? ', itemized contributions only' : ''}`}
            style={(state) => [
              yearFilterButtonStyle(styles.yearButton, active, state),
              namesOnly && { borderStyle: 'dashed' },
              fullWidth && styles.yearButtonFull,
            ]}
          >
            <Text style={yearFilterLabelStyle(styles.yearLabel, active)}>{label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  years: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    maxWidth: '100%',
    flexShrink: 1,
    gap: 6,
  },
  yearWord: {
    fontFamily: t.typography.body,
    fontSize: 15,
    fontWeight: '400',
    color: c.secondary,
    paddingRight: 8,
    flexShrink: 0,
  },
  yearsFull: { alignSelf: 'stretch', gap: 8 },
  yearButtonFull: { flexGrow: 1, flexBasis: 'auto' },
  yearButton: {
    minHeight: 44,
    minWidth: 76,
    flexShrink: 0,
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 7,
    paddingHorizontal: 16,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: t.colors.alpha.ink18,
    backgroundColor: c.background,
  },
  yearLabel: {
    fontFamily: t.typography.body,
    fontSize: 15,
    fontWeight: '400',
    letterSpacing: 0.15,
    fontVariant: ['tabular-nums'],
    color: c.text,
  },
});
