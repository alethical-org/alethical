import { Text, type TextStyle } from 'react-native';

import type { Legislator } from '../../data/types';
import { pastTerm } from '../../lib/legislatorRosterViews';
import { externalLinkProps } from '../../navigation/links';
import { theme as t } from '../../theme/tokens';

export function PastTerm({ member, style }: { member: Legislator; style: TextStyle }) {
  const term = pastTerm(member);
  if (!term) return null;
  return (
    <Text style={style}>
      {term.label}
      {term.url ? (
        <Text
          {...externalLinkProps(term.url)}
          style={{ color: t.colors.brand.base, textDecorationLine: 'underline' }}
        >
          {' View service record'}
        </Text>
      ) : null}
    </Text>
  );
}
