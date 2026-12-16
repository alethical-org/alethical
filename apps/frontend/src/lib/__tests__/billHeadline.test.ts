import { describe, expect, it } from 'vitest';

import { SUMMARY_UNAVAILABLE_LABEL, billHeadline, hasCurrentSummary } from '../billHeadline';

const STATUTORY =
  'A bill for an act relating to liquor; permitting limited home distillation; amending Minnesota Statutes 2024, section 340A.301, subdivision 11.';

describe('billHeadline (#2761)', () => {
  it('prints the plain-language short title when the bill has a current summary', () => {
    const bill = {
      title: STATUTORY,
      officialDescription: 'Limited home distillation permitted.',
      aiAnalysis: { shortTitle: 'Home Distilling Allowed', summary: 'Lets adults distill.' },
    };
    expect(billHeadline(bill)).toEqual({
      text: 'Home Distilling Allowed',
      isStatutoryTitle: false,
    });
    expect(hasCurrentSummary(bill)).toBe(true);
  });

  it("prints the Legislature's short description, never the statutory title, when there is no summary", () => {
    const bill = {
      title: STATUTORY,
      officialDescription: 'Limited home distillation permitted.',
      aiAnalysis: null,
    };
    expect(billHeadline(bill)).toEqual({
      text: 'Limited home distillation permitted.',
      isStatutoryTitle: false,
    });
    expect(hasCurrentSummary(bill)).toBe(false);
  });

  it('treats a blank summary as no summary', () => {
    expect(hasCurrentSummary({ title: STATUTORY, aiAnalysis: { summary: '  ' } })).toBe(false);
  });

  it('falls back to the statutory title only when no description exists, and says so', () => {
    expect(billHeadline({ title: STATUTORY, officialDescription: ' ' })).toEqual({
      text: STATUTORY,
      isStatutoryTitle: true,
    });
  });

  it('uses the exact approved label', () => {
    expect(SUMMARY_UNAVAILABLE_LABEL).toBe('Summary unavailable');
  });
});
