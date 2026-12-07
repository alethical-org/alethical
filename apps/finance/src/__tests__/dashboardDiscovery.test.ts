import { expect, it } from 'vitest';
import {
  dashboardMatches,
  categoryForQuery,
  examples,
  rankingForQuestion,
} from '../investigation/dashboardMatches';
import { contributionQuestion } from '../investigation/answerRequest';
import { browse } from '../investigation/navigation';

it('keeps two same-name registrations distinct, labels the question separately and offers matching categories', () => {
  const groups = [
    {
      id: 'committees' as const,
      title: 'Committees',
      rows: [
        {
          name: 'Repinski committee',
          context: '#19019',
          href: '/money/committees/19019',
        },
        {
          name: 'Repinski committee',
          context: '#999',
          href: '/money/committees/999',
        },
      ],
    },
    {
      id: 'people' as const,
      title: 'People',
      rows: [
        {
          name: 'Aaron Repinski',
          context: 'Legislator · House',
          href: '/legislators/repinski',
        },
      ],
    },
  ];
  const result = dashboardMatches('Repinski', groups);
  expect(result.categories).toEqual(expect.arrayContaining(['Legislator', 'Committee']));
  expect(result.rows.filter((x) => x.category === 'Committee')).toHaveLength(2);
  expect(result.rows.some((x) => x.label === 'Question')).toBe(true);
  expect(dashboardMatches('zzqq', [])).toEqual({ categories: [], rows: [] });
});

it('uses the approved questions and directory scopes', () => {
  expect(examples).toHaveLength(4);
  expect(examples.map(rankingForQuestion)).toEqual([
    'party-donors',
    'house-spending',
    'lobbyist-donors',
    'outside-spending',
  ]);
  expect(rankingForQuestion(examples[0].replace('’', "'").slice(0, -1))).toBe('party-donors');
  expect(rankingForQuestion(examples[0].replace('2026', '2025'))).toBeUndefined();
  expect(contributionQuestion('Where did Aaron Repinski’s money come from?')).toEqual({
    name: 'Aaron Repinski',
    year: undefined,
  });
  expect(
    categoryForQuery('Show committees that paid a company owned by their chair or treasurer'),
  ).toEqual(['Committee', 'Vendor or service']);
  expect(browse.find(([label]) => label === 'Party units')?.[1]).toMatch(/directory=party/);
});
