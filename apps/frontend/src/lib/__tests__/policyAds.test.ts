import { describe, expect, it, vi } from 'vitest';

import { beginPageView, countPlacementOnce } from '../../data/policyAds';
import { pathForRoute, stateFromPathname } from '../../navigation/webRoutes';
import {
  alethicalExplainers,
  createLeftPositions,
  createPlaybackRegistry,
  formatAmountPaid,
  formatPlacementStatus,
  formatRunDates,
  placementFacts,
  placementNumberFromSegment,
  placementReturn,
  playLabel,
  recordLinkNumber,
  separateWrittenPositions,
  type BillPolicyAds,
  type PlacementRecord,
  type PublicPolicyAd,
} from '../policyAds';
import { billBandParts } from '../paidAdRequests';

function record(overrides: Partial<PlacementRecord> = {}): PlacementRecord {
  return {
    placement_number: 1001,
    request_type: 'bill_video',
    bill: { bill_key: '94-2026-HF5162', title: 'Ten Percent Cap On Credit Card Interest Rates' },
    profile: null,
    position: 'support',
    payer_name: 'Sample Fair Credit Coalition',
    author: null,
    ad: {
      message: 'Words',
      has_video: true,
      video_path: '/api/v1/placements/1001/video',
      captions_path: null,
    },
    runs_from: '2026-12-01',
    runs_until: '2026-12-31',
    state: 'running',
    stopped_on: null,
    amount_paid_cents: 240000,
    ...overrides,
  };
}

function ad(number: number, overrides: Partial<PublicPolicyAd> = {}): PublicPolicyAd {
  return {
    placement_number: number,
    record_path: `/placements/${number}`,
    request_type: 'bill_video',
    position: 'support',
    message: null,
    payer_name: 'Payer',
    author: null,
    bill: { bill_key: '94-2026-HF5162' },
    video_path: null,
    captions_path: null,
    ...overrides,
  };
}

describe('placement address', () => {
  it('round-trips a whole placement number', () => {
    const state = stateFromPathname('/placements/1001');
    const route = state.routes[state.index ?? 0];
    expect(route.name).toBe('PlacementRecord');
    expect(route.params).toEqual({ number: '1001' });
    expect(pathForRoute({ name: 'PlacementRecord', params: { number: '1001' } })).toBe(
      '/placements/1001',
    );
  });

  it.each(['PL-2026-0007', '01001', '1.5', '-3', '0', 'abc'])('treats %s as not found', (value) => {
    const state = stateFromPathname(`/placements/${value}`);
    expect(state.routes[state.index ?? 0].name).toBe('NotFound');
    expect(placementNumberFromSegment(value)).toBeNull();
  });

  it('treats a deeper address as not found', () => {
    const state = stateFromPathname('/placements/1001/video');
    expect(state.routes[state.index ?? 0].name).toBe('NotFound');
  });
});

describe('record facts', () => {
  it('prints the drawn rows for a running video ad', () => {
    expect(placementFacts(record())).toEqual([
      { label: 'Placement ID', value: '1001' },
      {
        label: 'Bill',
        value: 'HF 5162 · Ten Percent Cap On Credit Card Interest Rates',
        href: '/bills/94-2026-HF5162',
        link: 'bill',
      },
      { label: 'Position', value: 'Supports this bill' },
      { label: 'Paid for by', value: 'Sample Fair Credit Coalition' },
      { label: 'Format', value: 'Video' },
      { label: 'Run dates', value: 'Dec 1 to Dec 31, 2026' },
      { label: 'Status', value: 'Running' },
      { label: 'Amount paid', value: '$2,400' },
    ]);
  });

  it('shows Not recorded for a missing amount, never 0, and truncates cents', () => {
    expect(formatAmountPaid(null)).toBe('Not recorded');
    expect(formatAmountPaid(undefined)).toBe('Not recorded');
    expect(formatAmountPaid(0)).toBe('$0');
    expect(formatAmountPaid(240099)).toBe('$2,400');
    const row = placementFacts(record({ amount_paid_cents: null })).at(-1);
    expect(row).toEqual({ label: 'Amount paid', value: 'Not recorded' });
  });

  it('words run dates as drawn', () => {
    expect(formatRunDates('2026-12-01', '2026-12-31')).toBe('Dec 1 to Dec 31, 2026');
    expect(formatRunDates('2026-12-28', '2027-01-04')).toBe('Dec 28, 2026 to Jan 4, 2027');
    expect(formatRunDates('2026-12-01', null)).toBe('From Dec 1, 2026');
    expect(formatRunDates(null, null)).toBeNull();
  });

  it('words each drawn status and leaves other states out', () => {
    expect(formatPlacementStatus(record())).toBe('Running');
    expect(
      formatPlacementStatus(record({ state: 'ended', runs_until: '2026-11-30', stopped_on: null })),
    ).toBe('Ended Nov 30, 2026');
    expect(formatPlacementStatus(record({ state: 'ended', stopped_on: '2026-12-10' }))).toBe(
      'Ended Dec 10, 2026',
    );
    expect(formatPlacementStatus(record({ state: 'suspended', stopped_on: '2026-12-12' }))).toBe(
      'Suspended Dec 12, 2026',
    );
    expect(formatPlacementStatus(record({ state: 'scheduled' }))).toBeNull();
    expect(placementFacts(record({ state: 'scheduled' })).map((f) => f.label)).not.toContain(
      'Status',
    );
  });

  it('prints a print placement without an Ad section format of Video', () => {
    const facts = placementFacts(
      record({ request_type: 'print', bill: null, position: 'support' }),
    );
    expect(facts.map((f) => f.label)).toEqual([
      'Placement ID',
      'Paid for by',
      'Format',
      'Run dates',
      'Status',
      'Amount paid',
    ]);
    expect(facts.find((f) => f.label === 'Format')?.value).toBe('Print');
  });

  it('reads Text for an ad with no video, whatever kind of placement was requested', () => {
    const textOnly = record({
      request_type: 'bill_video',
      ad: {
        message: 'Ask your legislator.',
        has_video: false,
        video_path: null,
        captions_path: null,
      },
    });
    expect(placementFacts(textOnly).find((f) => f.label === 'Format')?.value).toBe('Text');
    const video = record({ request_type: 'bill_video' });
    expect(video.ad.has_video).toBe(true);
    expect(placementFacts(video).find((f) => f.label === 'Format')?.value).toBe('Video');
  });

  it('names the profile and leaves out Bill and Position for a profile ad with no bill', () => {
    const facts = placementFacts(
      record({
        request_type: 'profile_video',
        bill: null,
        profile: { kind: 'legislator', id: 'example-member', name: 'Representative Example' },
      }),
    );
    expect(facts.map((f) => f.label)).toEqual([
      'Placement ID',
      'Profile',
      'Paid for by',
      'Format',
      'Run dates',
      'Status',
      'Amount paid',
    ]);
    expect(facts[1]).toMatchObject({ href: '/legislators/example-member' });
  });

  it('keeps Bill and Position on a profile ad that cites a bill', () => {
    const facts = placementFacts(
      record({
        request_type: 'profile_video',
        position: 'oppose',
        profile: { kind: 'candidate', id: 'c-1', name: 'Naomi Brekke' },
      }),
    );
    expect(facts.slice(1, 4).map((f) => [f.label, f.value])).toEqual([
      ['Profile', 'Naomi Brekke'],
      ['Bill', 'HF 5162 · Ten Percent Cap On Credit Card Interest Rates'],
      ['Position', 'Opposes this bill'],
    ]);
    expect(facts[1].href).toBe('/candidates/c-1');
  });

  it('returns to the profile, then the bill, then Home', () => {
    expect(placementReturn(record())).toEqual({ href: '/bills/94-2026-HF5162', name: 'HF 5162' });
    expect(
      placementReturn(record({ profile: { kind: 'candidate', id: 'c-1', name: 'Naomi Brekke' } })),
    ).toEqual({ href: '/candidates/c-1', name: 'Naomi Brekke' });
    expect(
      placementReturn(
        record({ bill: null, profile: { kind: 'candidate', id: 'c-1', name: 'Naomi Brekke' } }),
      ),
    ).toEqual({ href: '/candidates/c-1', name: 'Naomi Brekke' });
    expect(placementReturn(record({ bill: null }))).toEqual({ href: '/', name: 'Home' });
  });
});

describe('bill band sections', () => {
  const empty: BillPolicyAds = {
    bill_key: '94-2026-HF5162',
    support: [],
    oppose: [],
    written_positions: [],
  };

  it('shows the explainers on HF 5162 only, never its companion or another bill', () => {
    expect(alethicalExplainers('94-2026-HF5162')?.items.map((item) => item.title)).toEqual([
      'Borrowing costs',
      'Access to credit',
    ]);
    expect(alethicalExplainers('94-2026-SF5162')).toBeNull();
    expect(alethicalExplainers('94-2025-HF5162')).toBeNull();
    expect(alethicalExplainers('toString')).toBeNull();
  });

  it('always offers Request a paid ad: after the paid ads, in their place, before written positions', () => {
    expect(billBandParts(undefined)).toEqual(['request']);
    expect(billBandParts(null)).toEqual(['request']);
    expect(billBandParts(empty)).toEqual(['request']);
    expect(billBandParts({ ...empty, oppose: [ad(1001)] })).toEqual(['oppose', 'request']);
    expect(
      billBandParts({
        ...empty,
        support: [ad(1001)],
        oppose: [ad(1003)],
        written_positions: [ad(1002, { request_type: 'bill_written' })],
      }),
    ).toEqual(['support', 'oppose', 'request', 'written']);
    expect(
      billBandParts({ ...empty, written_positions: [ad(1002, { request_type: 'bill_written' })] }),
    ).toEqual(['request', 'written']);
  });

  it('keeps written positions out of the paid lists, whatever list they arrive in', () => {
    const written = ad(1003, { request_type: 'bill_written', position: 'oppose' });
    const separated = separateWrittenPositions({
      ...empty,
      support: [ad(1001)],
      oppose: [written, ad(1002)],
    });
    expect(separated?.support.map((a) => a.placement_number)).toEqual([1001]);
    expect(separated?.oppose.map((a) => a.placement_number)).toEqual([1002]);
    expect(separated?.written_positions.map((a) => a.placement_number)).toEqual([1003]);
    expect(separateWrittenPositions(undefined)).toBeNull();
  });

  it('builds a record link only from record_path', () => {
    expect(recordLinkNumber('/placements/1001')).toBe(1001);
    expect(recordLinkNumber(null)).toBeNull();
    expect(recordLinkNumber(undefined)).toBeNull();
    expect(recordLinkNumber('/placements/abc')).toBeNull();
    expect(recordLinkNumber('https://example.com/placements/1001')).toBeNull();
  });

  it('names the play button by title or payer', () => {
    expect(playLabel({ title: 'Borrowing costs' }, false)).toBe('Play Borrowing costs');
    expect(playLabel({ payer: 'Sample Fund' }, false)).toBe('Play ad paid for by Sample Fund');
    expect(playLabel({ payer: 'Sample Fund' }, true)).toBe('Pause ad paid for by Sample Fund');
  });
});

describe('1 video at a time', () => {
  it('pauses every other registered video when one starts', () => {
    const registry = createPlaybackRegistry();
    const a = vi.fn();
    const b = vi.fn();
    const c = vi.fn();
    registry.register('a', a);
    const forgetB = registry.register('b', b);
    registry.register('c', c);
    registry.started('a');
    expect(a).not.toHaveBeenCalled();
    expect(b).toHaveBeenCalledTimes(1);
    expect(c).toHaveBeenCalledTimes(1);
    forgetB();
    registry.started('c');
    expect(a).toHaveBeenCalledTimes(1);
    expect(b).toHaveBeenCalledTimes(1);
  });
});

describe('counting', () => {
  it('reports shown and opened once per page view', () => {
    const report = vi.fn();
    beginPageView();
    countPlacementOnce(1001, 'shown', report);
    countPlacementOnce(1001, 'shown', report);
    countPlacementOnce(1001, 'opened', report);
    countPlacementOnce(1002, 'shown', report);
    expect(report.mock.calls).toEqual([
      [1001, 'shown'],
      [1001, 'opened'],
      [1002, 'shown'],
    ]);
  });

  it('counts a bill again when the reader comes back to it from a page with no ads', () => {
    const report = vi.fn();
    // The bill page, then Home (which counts nothing), then the same bill again.
    beginPageView();
    countPlacementOnce(1001, 'shown', report);
    beginPageView();
    countPlacementOnce(1001, 'shown', report);
    expect(report.mock.calls).toEqual([
      [1001, 'shown'],
      [1001, 'shown'],
    ]);
  });
});

describe('where a video was left', () => {
  it('hands the place back once, to the same video on the same page', () => {
    const left = createLeftPositions();
    left.remember('/bills/94-2026-HF5162', 'borrowing-costs.mp4', 12.5);
    expect(left.take('/bills/94-2026-HF5162', 'other.mp4')).toBeNull();
    expect(left.take('/legislators/a', 'borrowing-costs.mp4')).toBeNull();
    expect(left.take('/bills/94-2026-HF5162', 'borrowing-costs.mp4')).toBe(12.5);
    // Once used, a later visit starts from the beginning.
    expect(left.take('/bills/94-2026-HF5162', 'borrowing-costs.mp4')).toBeNull();
  });

  it('keeps nothing for a video that never started', () => {
    const left = createLeftPositions();
    left.remember('/bills/x', 'a.mp4', 0);
    left.remember('/bills/x', 'b.mp4', Number.NaN);
    expect(left.take('/bills/x', 'a.mp4')).toBeNull();
    expect(left.take('/bills/x', 'b.mp4')).toBeNull();
  });
});
