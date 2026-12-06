import { describe, expect, it } from 'vitest';
import { researchOverview } from '../investigation/ResearchOverview';

const regular = {
  title: 'Regular session',
  fields: {
    session_id: '11111111-1111-4111-8111-111111111111',
    session_type: 'regular',
    bills: 10472,
    house_bills: 5000,
    senate_bills: 5472,
    recorded_roll_calls: 0,
    committees_with_roster: null,
  },
};
const special = {
  ...regular,
  title: 'Special session',
  fields: { ...regular.fields, session_type: 'special', bills: 1, house_bills: 1, senate_bills: 0 },
};

describe('Research overview figures', () => {
  it('keeps each bill chamber tied to the same source session and preserves missing versus zero', () => {
    const summary = researchOverview('bills', [special, regular], true)!;
    expect(summary.title).toBe(regular.title);
    expect(summary.metrics.map((m) => m.value)).toEqual(['10,472', '0', 'Not reported']);
    expect(summary.metrics[0].breakdown?.map((b) => b.href)).toEqual(
      ['house', 'senate'].map(
        (chamber) =>
          '/research/bills?tab=bills&session=' + regular.fields.session_id + '&chamber=' + chamber,
      ),
    );
    expect(researchOverview('bills', [special], true)?.title).toBe(special.title);
  });
  it('avoids partial totals and keeps a lone category once', () => {
    const groups = [{ title: 'candidate_committee', fields: { registrations: 1200 } }];
    expect(researchOverview('campaign-finance', groups, false)).toBeNull();
    expect(researchOverview('campaign-finance', groups, true)?.metrics).toEqual([
      { label: 'Candidate committee', value: '1,200' },
    ]);
    const combined = researchOverview(
      'campaign-finance',
      [...groups, { title: 'party_unit', fields: { registrations: 5 } }],
      true,
    );
    expect(combined?.metrics.map((m) => m.value)).toEqual(['1,205', '1,200', '5']);
  });
});
