import { afterEach, expect, it, vi } from 'vitest';
import {
  lobbyingDonationYear,
  lobbyingDonationSort,
  lobbyingFilterNotice,
  lobbyingCoverageNotice,
  lobbyingRecordDonationYear,
  lobbyingSpendingYear,
} from '../lobbyingTypes';
afterEach(() => vi.useRealTimers());
it('includes current filing and spending years around midnight on New Year’s Day', () => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date('2027-01-01T01:00:00Z'));
  expect(lobbyingDonationYear('2026')).toBe(2026);
  expect(lobbyingDonationYear('2027')).toBeUndefined();
  expect(lobbyingSpendingYear('2027')).toBeUndefined();
  expect(lobbyingSpendingYear('2008')).toBeUndefined();
  expect(lobbyingSpendingYear('2009')).toBe(2009);
  expect(lobbyingSpendingYear('2026')).toBe(2026);
  expect(lobbyingSpendingYear('2014')).toBe(2014);
  expect(lobbyingDonationYear('2025')).toBe(2025);
  expect(lobbyingRecordDonationYear('2027')).toBeUndefined();
  expect(lobbyingRecordDonationYear('2026')).toBe(2026);
  vi.setSystemTime(new Date('2027-01-01T06:00:00Z'));
  expect(lobbyingDonationYear('2027')).toBe(2027);
  expect(lobbyingSpendingYear('2027')).toBe(2027);
  expect(lobbyingSpendingYear('2026')).toBe(2026);
});

it('accepts only four-digit calendar years and keeps verified bookmarks explicit', () => {
  for (const bad of ['0x7e9', '2025.0', '2.025e3', ' 2025', ['2025']]) {
    expect(lobbyingDonationYear(bad)).toBeUndefined();
    expect(lobbyingSpendingYear(bad)).toBeUndefined();
  }
  expect(lobbyingDonationSort(undefined)).toBe('documented');
  expect(lobbyingDonationSort('donations_desc')).toBe('donations_desc');
  expect(lobbyingFilterNotice('lobbyists', { sort: 'donations_desc', year: 'all' })).toBeNull();
  expect(lobbyingFilterNotice('principals', { sort: 'spending_desc', year: 'all' })).toBeNull();
  expect(lobbyingFilterNotice('principals', { sort: 'documented', year: '2025' })).toBe(
    'That order is unavailable. Using Name A–Z.',
  );
  expect(lobbyingFilterNotice('lobbyists', { year: '<invalid>' })).toBe(
    'The requested year is unavailable. Showing All years.',
  );
  expect(lobbyingCoverageNotice('lobbyists', 2024, [2025])).toBe(
    'The published file has no contribution records for 2024.',
  );
  expect(lobbyingCoverageNotice('lobbyists', 2024, [])).toBeNull();
});
