import { StyleSheet, Text, View } from 'react-native';

import { theme as t } from '../../theme/tokens';

/** A past or incoming member's role. Green means serving now, so neither uses it. */
export function StandingLine({
  standing,
  role,
  phone = false,
}: {
  standing: 'incoming' | 'past';
  role: string;
  phone?: boolean;
}) {
  return (
    <View style={[styles.row, phone && styles.rowPhone]}>
      <View
        style={[
          styles.dot,
          phone && styles.dotPhone,
          standing === 'incoming' ? styles.ring : styles.ended,
        ]}
      />
      <Text
        style={[styles.text, phone && styles.textPhone, standing === 'past' && styles.textPast]}
      >
        {role}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { marginTop: 14, flexDirection: 'row', alignItems: 'flex-start', gap: 10 },
  rowPhone: { marginTop: 12, gap: 8 },
  // On the first line, so a role that wraps does not float it between 2.
  dot: { width: 9, height: 9, borderRadius: 5, marginTop: 9 },
  dotPhone: { width: 8, height: 8, borderRadius: 4, marginTop: 8 },
  ring: { borderWidth: 1.5, borderColor: t.colors.text.primary },
  ended: { backgroundColor: t.colors.text.faint },
  text: {
    flexShrink: 1,
    fontFamily: t.typography.body,
    fontSize: 18,
    lineHeight: 27,
    fontWeight: t.fontWeights.semibold,
    color: t.colors.text.primary,
  },
  textPast: { color: t.colors.text.secondary },
  textPhone: { fontSize: 16, lineHeight: 24 },
});
