import { expect, it } from 'vitest';
import { dashboardMatches, categoryForQuery, examples } from '../investigation/dashboardMatches';
import { contributionQuestion } from '../investigation/answerRequest';
import { browse } from '../investigation/navigation';

it('keeps two same-name registrations distinct, labels the question separately and offers matching categories', () => {
  const groups = [
    {
      id: 'committees' as const,
      title: 'Committees',
      rows: [
        { name: 'Repinski committee', context: '#19019', href: '/money/committees/19019' },
        { name: 'Repinski committee', context: '#999', href: '/money/committees/999' },
      ],
    },
    {
      id: 'people' as const,
      title: 'People',
      rows: [
        { name: 'Aaron Repinski', context: 'Legislator · House', href: '/legislators/repinski' },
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
  expect(contributionQuestion(examples[2])).toEqual({ name: 'Aaron Repinski', year: undefined });
  expect(categoryForQuery(examples[3])).toEqual(['Committee', 'Vendor or service']);
  expect(browse.find(([label]) => label === 'Party units')?.[1]).toMatch(/directory=party/);
});
