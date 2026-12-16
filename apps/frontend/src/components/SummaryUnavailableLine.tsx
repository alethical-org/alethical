import {
  Linking,
  Platform,
  Pressable,
  StyleProp,
  StyleSheet,
  Text,
  View,
  ViewStyle,
} from 'react-native';

import { LinkArrowLabel } from './LinkArrow';
import { useFineHover } from './billDetail/interactions';
import { billOverviewUrl } from '../lib/billDetail';
import { SUMMARY_UNAVAILABLE_LABEL } from '../lib/billHeadline';
import { externalLinkProps } from '../navigation/links';
import { theme as t } from '../theme/tokens';

const isWeb = Platform.OS === 'web';

/**
 * The line a bill card prints where its summary would be, when the bill has no
 * current plain-language summary (#2761): "Summary unavailable", then the
 * Legislature's own bill page, the same "Official bill page" link the bill page
 * shows beside its official description.
 *
 * `linkLayerStyle` lifts the link above a card's full-bleed anchor so it stays its
 * own link (never an anchor inside an anchor). A card that IS one anchor passes
 * `showLink={false}`: the label still shows, and the bill page one tap away
 * carries the link.
 */
export function SummaryUnavailableLine({
  officialUrl,
  showLink = true,
  linkLayerStyle,
}: {
  officialUrl?: string;
  showLink?: boolean;
  linkLayerStyle?: StyleProp<ViewStyle>;
}) {
  const [hovered, hover] = useFineHover();
  const url = showLink ? billOverviewUrl(officialUrl) : undefined;
  return (
    <View style={styles.row}>
      <Text style={styles.label}>{SUMMARY_UNAVAILABLE_LABEL}</Text>
      {url ? (
        <Pressable
          {...externalLinkProps(url, isWeb ? undefined : () => void Linking.openURL(url))}
          {...hover}
          style={linkLayerStyle}
        >
          <LinkArrowLabel
            label="Official bill page"
            style={[styles.link, hovered && styles.linkHover]}
          />
        </Pressable>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    columnGap: 16,
    rowGap: 4,
  },
  label: {
    fontFamily: t.typography.body,
    fontSize: t.fontSizes.small,
    lineHeight: 21,
    fontWeight: t.fontWeights.semibold,
    color: t.colors.text.secondary,
  },
  link: {
    fontFamily: t.typography.body,
    fontSize: t.fontSizes.small,
    lineHeight: 21,
    color: t.colors.brand.deep,
    fontWeight: t.fontWeights.bold,
  },
  linkHover: { color: t.colors.brand.forest },
});
