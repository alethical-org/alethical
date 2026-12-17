import { afterEach, expect, it, vi } from 'vitest';
import {
  lobbyingDonationYear,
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
