import { describe, expect, it } from 'vitest';
import { matchName, type Group } from '../pages/committee/data';

const group = (name: string, key: string): Group => ({
  key,
  name,
  committeeNumber: null,
  printed: { name, role: 'donor' },
  kind: 'Individual',
  inKind: false,
  rows: [],
  total: '40',
});

describe('committee payment search', () => {
  const rows = [
    group('Danchik, Arthur', 'a'),
    group('Arthur Danchik', 'b'),
    group('Arthur Dent', 'c'),
  ];
  it('finds both filed spellings without combining the payment groups', () => {
    for (const query of ['Arthur Danchik', 'Danchik, Arthur']) {
      expect(matchName(rows, query)).toEqual(rows.slice(0, 2));
    }
  });
  it('requires the name words in the same row and treats wildcard characters literally', () => {
    expect(matchName(rows, 'Danchik Dent')).toEqual([]);
    expect(matchName(rows, 'Arthur%')).toEqual([]);
    expect(matchName(rows, '')).toEqual(rows);
  });
});
