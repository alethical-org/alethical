import { expect, it } from 'vitest';
import { contributionQuestion } from '../investigation/ContributionQuestion';

it('looks up the filed name independently from the requested finance year', () => {
  expect(
    contributionQuestion('Where did Aaron Repinski’s campaign money come from in 2024?'),
  ).toEqual({
    name: 'Aaron Repinski',
    year: '2024',
  });
  expect(contributionQuestion("Where are Jane Smith's donors from?")?.name).toBe('Jane Smith');
  expect(contributionQuestion('Which committees paid Dying to Film?')).toBeNull();
});
