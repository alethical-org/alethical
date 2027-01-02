import { describe, expect, it } from 'vitest';
import { readableIncomingRoster, rosterPhotoUrl } from '../legislatorRosterViews';

import {
  CLEAR_SEARCH_TARGET_SIZE,
  LEGISLATOR_PAGE_SIZE,
  LEGISLATOR_PORTRAIT_HEIGHT,
  LEGISLATOR_PORTRAIT_LOOKAHEAD,
  LEGISLATOR_PORTRAIT_WIDTH,
  LEGISLATOR_SEARCH_LABEL,
  billAuthorshipLabel,
  clearAllLegislatorSearchParams,
  clearLegislatorFilterParams,
  clearLegislatorSearchParams,
  deriveLegislatorEmptyState,
  filterLegislatorsByName,
  filterLegislatorRoster,
  isLegislatorPortraitEager,
  legislatorPortraitFallbackProps,
  legislatorPortraitImageProps,
  paginateLegislatorResults,
  shouldShowLegislatorPortrait,
} from '../legislatorSearch';

describe('Search Legislators presentation', () => {
  it('uses the approved visible and spoken search wording and clear target', () => {
    expect(LEGISLATOR_SEARCH_LABEL).toBe('Search by name or district');
    expect(CLEAR_SEARCH_TARGET_SIZE).toBe(44);
  });

  it.each([
    [
      'search only',
      { query: 'Ada', chamber: 'All', party: 'All', hasSessionData: true } as const,
      {
        heading: 'No legislators match “Ada”',
        body: 'Try another name or district',
        action: 'Clear search',
      },
    ],
    [
      'filters only',
      { query: '', chamber: 'House', party: 'All', hasSessionData: true } as const,
      {
        heading: 'No legislators match these filters',
        body: 'Remove a filter or clear them all.',
        action: 'Clear filters',
      },
    ],
    [
      'search and filters',
      { query: 'Ada', chamber: 'House', party: 'DFL', hasSessionData: true } as const,
      {
        heading: 'No legislators match “Ada” with these filters',
        body: 'Try another name or district, or remove a filter',
        action: 'Clear all',
      },
    ],
  ])('uses the approved $s empty-state copy', (_cause, input, expected) => {
    expect(deriveLegislatorEmptyState(input)).toEqual(expected);
  });

  it('does not turn a session with no roster data into a no-match message', () => {
    expect(
      deriveLegislatorEmptyState({
        query: 'Ada',
        chamber: 'House',
        party: 'DFL',
        hasSessionData: false,
      }),
    ).toBeNull();
  });

  it('clears only the intended controls and always returns to page 1', () => {
    expect(clearLegislatorSearchParams()).toEqual({ page: undefined, q: undefined });
    expect(clearLegislatorFilterParams()).toEqual({
      page: undefined,
      chamber: undefined,
      party: undefined,
    });
    expect(clearAllLegislatorSearchParams()).toEqual({
      page: undefined,
      q: undefined,
      chamber: undefined,
      party: undefined,
    });
  });

  it('keeps the full matching count and paginates it in groups of 12', () => {
    const result = paginateLegislatorResults(
      Array.from({ length: 13 }, (_, index) => `legislator-${index + 1}`),
      2,
    );

    expect(LEGISLATOR_PAGE_SIZE).toBe(12);
    expect(result.total).toBe(13);
    expect(result.totalPages).toBe(2);
    expect(result.page).toBe(2);
    expect(result.items).toEqual(['legislator-13']);
  });

  it('matches the exact displayed seat across current and incoming rosters', () => {
    const current = { name: 'Ada Test', chamber: 'House', district: '01A' };
    const incoming = { name: 'B Test', chamber: 'house', district_code: '1A' };
    const roster = [
      current,
      incoming,
      { name: 'C Test', chamber: 'House', district: '11A' },
      { name: 'D Test', chamber: 'Senate', district: '01' },
      { name: 'E Test' },
    ];
    for (const query of ['1A', '01a', 'House District 1A', 'house 1a']) {
      expect(filterLegislatorRoster(roster, query)).toEqual([current, incoming]);
    }
    expect(filterLegislatorRoster(roster, 'Senate 1A')).toEqual([]);
    expect(filterLegislatorRoster(roster, '1')).toEqual([roster[3]]);
    expect(filterLegislatorRoster(roster, 'Test, Ada')).toEqual([current]);
  });

  it('filters the saved roster by every word in a name search', () => {
    const roster = [{ name: 'Ada Lovelace' }, { name: 'Grace Hopper' }, { name: 'Ada Grace' }];

    expect(filterLegislatorsByName(roster, 'ada grace')).toEqual([{ name: 'Ada Grace' }]);
    expect(filterLegislatorsByName(roster, '')).toEqual(roster);
  });

  it('finds the same roster record in either name order with or without a comma', () => {
    const jim = { id: 'jim-abeler', name: 'Jim Abeler' };
    const roster = [
      jim,
      { id: 'other-abeler', name: 'Ada Abeler' },
      { id: 'other-jim', name: 'Jim Jones' },
    ];

    for (const query of ['Jim Abeler', 'Abeler Jim', 'Abeler, Jim', 'ABELER,Ji']) {
      expect(filterLegislatorsByName(roster, query)).toEqual([jim]);
    }
    expect(filterLegislatorsByName(roster, 'Jones, Ada')).toEqual([]);
    expect(filterLegislatorsByName(roster, ',')).toEqual([]);
    expect(filterLegislatorsByName(roster, '  ')).toBe(roster);
  });

  it('matches typed accents and punctuation variants without changing the listed name', () => {
    const member = { name: 'Amáda Márquez Simula' };
    const hyphenated = { name: 'Amanda Hemmingsen-Jaeger' };
    const roster = [member, hyphenated];
    expect(filterLegislatorRoster(roster, 'Marquez Simula, Amada')).toEqual([member]);
    expect(filterLegislatorRoster(roster, 'Márquez')).toEqual([member]);
    expect(filterLegislatorRoster(roster, 'Hemmingsen Jaeger')).toEqual([hyphenated]);
    expect(filterLegislatorRoster(roster, 'Hemmingsen–Jaeger')).toEqual([hyphenated]);
    expect(filterLegislatorRoster(roster, 'Hemmingsen, Amada')).toEqual([]);
    expect(filterLegislatorRoster(roster, '-')).toEqual([]);
  });

  it('uses the approved singular and plural bill wording', () => {
    expect(billAuthorshipLabel(1)).toBe('1 bill authored or co-authored across available sessions');
    expect(billAuthorshipLabel(2)).toBe(
      '2 bills authored or co-authored across available sessions',
    );
  });

  it('loads only the first visible portrait row eagerly', () => {
    expect([0, 1, 2].map((index) => isLegislatorPortraitEager(index, true))).toEqual([
      true,
      true,
      false,
    ]);
    expect([0, 1].map((index) => isLegislatorPortraitEager(index, false))).toEqual([true, false]);
  });

  // 64x83 is the 160:207 shape of the tallest source portrait. Sources measured
  // 160 wide by 197-207 tall across 50 members of both chambers, so this box
  // plus fit-inside rendering never crops any of them — which both chambers'
  // photo policies require (#1334). Changing this height without re-measuring
  // the sources reintroduces the crop.
  it('gives portrait files a stable size and non-blocking browser hints', () => {
    expect(LEGISLATOR_PORTRAIT_WIDTH).toBe(64);
    expect(LEGISLATOR_PORTRAIT_HEIGHT).toBe(83);
    expect(LEGISLATOR_PORTRAIT_LOOKAHEAD).toBe(320);
    expect(legislatorPortraitImageProps(true)).toEqual({
      'aria-hidden': true,
      alt: '',
      decoding: 'async',
      fetchPriority: 'high',
      height: 83,
      loading: 'eager',
      width: 64,
    });
    expect(legislatorPortraitImageProps(false)).toEqual({
      'aria-hidden': true,
      alt: '',
      decoding: 'async',
      fetchPriority: 'low',
      height: 83,
      loading: 'lazy',
      width: 64,
    });
    expect(legislatorPortraitFallbackProps()).toEqual({
      'aria-hidden': true,
      accessibilityElementsHidden: true,
    });
  });

  it('uses initials when a portrait is missing or fails to load', () => {
    expect(shouldShowLegislatorPortrait('https://example.com/member.jpg', false)).toBe(true);
    expect(shouldShowLegislatorPortrait('https://example.com/member.jpg', true)).toBe(false);
    expect(shouldShowLegislatorPortrait(undefined, false)).toBe(false);
  });
});

describe('roster response validation', () => {
  const member = {
    member_id: '1',
    name: 'Example Member',
    last_name: 'Member',
    chamber: 'house' as const,
    district_code: '01A',
    party: null,
    record_url: 'https://www.lrl.mn.gov/legdb/fulldetail?id=1',
  };
  const snapshot = {
    session: '95-2027-regular',
    status: 'scheduled' as const,
    term_start: '2027-01-04',
    checked_on: '2026-12-17',
    source_url: 'https://www.lrl.mn.gov/legdb/',
    members: [member],
  };
  it('refuses empty or duplicate seats, unusable names and incorrect sources', () => {
    expect(readableIncomingRoster(snapshot)).toBe(true);
    expect(readableIncomingRoster(null)).toBe(true);
    expect(readableIncomingRoster({ ...snapshot, members: [] })).toBe(false);
    expect(
      readableIncomingRoster({
        ...snapshot,
        members: [member, { ...member, district_code: '01B' }],
      }),
    ).toBe(false);
    expect(
      readableIncomingRoster({
        ...snapshot,
        members: [
          member,
          {
            ...member,
            member_id: '2',
            district_code: '1A',
            record_url: 'https://www.lrl.mn.gov/legdb/fulldetail?id=2',
          },
        ],
      }),
    ).toBe(false);
    for (const patch of [
      { name: '   ' },
      { profile_slug: '../other' },
      { district_code: '  ' },
      { district_code: '99Z' },
      { record_url: 'https://www.lrl.mn.gov/legdb/fulldetail?id=2' },
      { record_url: 'https://www.lrl.mn.gov/legdb/../../' },
    ]) {
      expect(readableIncomingRoster({ ...snapshot, members: [{ ...member, ...patch }] })).toBe(
        false,
      );
    }
  });
});

it('accepts only official roster portraits', () => {
  for (const url of [
    'https://www.lrl.mn.gov/legdb/MemberPhotos/ls94/thumbnails/29Anderson.jpg',
    'https://www.leg.mn.gov/archive/legdb/MemberPhotos/ls95/thumbnails/Agbaje.JPG',
  ]) {
    expect(rosterPhotoUrl(url)).toBe(url);
    expect(rosterPhotoUrl(url.replace('gov/', 'gov.example/'))).toBeUndefined();
  }
  for (const url of [null, {}, 'javascript:test', 'https://www.leg.mn.gov@bad.test/a.jpg']) {
    expect(rosterPhotoUrl(url)).toBeUndefined();
  }
});

it('matches either whole source name, never a guessed nickname or a mixed identity', () => {
  const returning = { name: 'Jess Hanson', search_names: ['Jessica Hanson'], district_code: '01A' };
  const sameName = { name: 'Jess Hanson', district_code: '02A' };
  const rows = [returning, sameName];
  expect(filterLegislatorRoster(rows, 'Hanson, Jessica')).toEqual([returning]);
  expect(filterLegislatorRoster(rows, '1A')).toEqual([returning]);
  expect(filterLegislatorRoster(rows, '2A')).toEqual([sameName]);
  expect(
    filterLegislatorRoster([{ name: 'Mike One', search_names: ['Michael Two'] }], 'Mike Two'),
  ).toEqual([]);
  expect(
    filterLegislatorRoster([{ name: 'Mike One', search_names: [null, 44] }], 'Michael One'),
  ).toEqual([]);
  expect(
    filterLegislatorRoster([{ name: 'Mike One', search_names: 'Michael One' }], 'Michael One'),
  ).toEqual([]);
});
