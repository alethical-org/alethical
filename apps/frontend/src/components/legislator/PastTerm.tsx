import { Text, type TextStyle } from 'react-native';

import type { Legislator } from '../../data/types';
import { pastTerm } from '../../lib/legislatorRosterViews';
import { externalLinkProps } from '../../navigation/links';
import { theme as t } from '../../theme/tokens';
import { useFinePointerHover } from '../campaignMoney/finePointerHover';

export function PastTerm({ member, style }: { member: Legislator; style: TextStyle }) {
  const hover = useFinePointerHover();
  const term = pastTerm(member);
  if (!term) return null;
  return (
    <Text style={style}>
      {term.label}
      {term.url ? (
        <Text
          {...externalLinkProps(term.url)}
          {...{ onMouseEnter: hover.onHoverIn, onMouseLeave: hover.onHoverOut }}
          style={{
            color: hover.hovered ? t.colors.text.primary : t.colors.text.greenOnLight,
            textDecorationLine: 'underline',
          }}
        >
          {' View service record'}
        </Text>
      ) : null}
    </Text>
  );
}
