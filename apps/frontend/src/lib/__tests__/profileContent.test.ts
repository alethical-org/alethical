import { describe, expect, it } from 'vitest';

import {
  billNumberFromInput,
  groupPositions,
  legislatorTitleName,
  positionDateLine,
  profileAdSubject,
  type ProfilePosition,
} from '../profileContent';

const position = (id: string, issue: string): ProfilePosition => ({
  id,
  issue,
  body: 'Text',
  bill: null,
  published_at: '2026-10-20T15:00:00Z',
  edited_at: null,
  version: 1,
});

describe('profile content helpers', () => {
  it('groups positions by issue and keeps the server order inside each', () => {
    const groups = groupPositions([
      position('a', 'Housing'),
      position('b', 'Consumer credit'),
      position('c', 'Housing'),
      position('d', '  '),
    ]);
    expect(groups.map((g) => [g.issue, g.positions.map((p) => p.id)])).toEqual([
      ['Housing', ['a', 'c']],
      ['Consumer credit', ['b']],
    ]);
  });

  it('dates a position by its edit once edited, in Minnesota time', () => {
    expect(positionDateLine({ published_at: '2026-10-21T03:00:00Z', edited_at: null })).toBe(
      'Published October 20, 2026',
    );
    expect(
      positionDateLine({ published_at: '2026-10-20T15:00:00Z', edited_at: '2026-11-04T18:00:00Z' }),
    ).toBe('Edited November 4, 2026');
    expect(positionDateLine({ published_at: null, edited_at: 'not a date' })).toBe('');
  });

  it('reads a bill number the way people type it', () => {
    expect(billNumberFromInput('HF 5162')).toBe('HF 5162');
    expect(billNumberFromInput(' sf1832 ')).toBe('SF 1832');
    expect(billNumberFromInput('H.F. 05162')).toBe('HF 5162');
    expect(billNumberFromInput('HF')).toBeNull();
    expect(billNumberFromInput('5162')).toBeNull();
    expect(billNumberFromInput('HR 1')).toBeNull();
    expect(billNumberFromInput('HF 0')).toBeNull();
  });

  it('names what a profile ad supports or opposes only when it names a bill', () => {
    expect(
      profileAdSubject({ bill: { bill_key: '94-2026-HF5162', title: 'x' }, position: 'oppose' }),
    ).toEqual({ verb: 'Ad opposes', identifier: 'HF 5162', href: '/bills/94-2026-HF5162' });
    expect(profileAdSubject({ bill: null, position: null })).toBeNull();
  });

  it('spells out the legislator title the sections print', () => {
    expect(legislatorTitleName('Rep. Example Member A', 'House')).toBe(
      'Representative Example Member A',
    );
    expect(legislatorTitleName('Omar Fateh', 'Senate')).toBe('Senator Omar Fateh');
  });
});
