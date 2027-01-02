import { describe, expect, it } from 'vitest';

import type { Bill } from '../../data/types';
import { otherChiefAuthorsLabel } from '../legislatorProfile';

const bill = (...sponsors: [string, string][]) =>
  ({ sponsors: sponsors.map(([legislatorId, role]) => ({ legislatorId, role })) }) as Bill;

describe('who leads a bill, on one member’s page', () => {
  it('shares the lead only when this member is a chief author too', () => {
    const shared = bill(['me', 'chief_author'], ['tim', 'chief_author']);
    expect(otherChiefAuthorsLabel(shared, 'me')).toBe('Co-chief author: ');
    expect(
      otherChiefAuthorsLabel(
        bill(['me', 'chief_author'], ['tim', 'chief_author'], ['leigh', 'chief_author']),
        'me',
      ),
    ).toBe('Co-chief authors: ');
  });

  it('never credits this member with leading a bill they co-authored', () => {
    const led = bill(['tim', 'chief_author'], ['me', 'co_author']);
    expect(otherChiefAuthorsLabel(led, 'me')).toBe('Chief author: ');
  });
});
