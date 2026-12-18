import { lobbyingCoverageNotice } from '@alethical/shared/lobbyingTypes';

// People default to all filing years. Associations default to the most
// recent published year. Explicit "all" is therefore distinct for them.
export function matchesPeriod(
  people: boolean,
  selected: string | undefined,
  received: number | null,
  latestReportedYear?: number | null,
) {
  if (selected === 'all' || (!selected && people)) return received === null;
  if (selected) return received === Number(selected);
  // Blank reports can precede the first year with a stated amount.
  // Older directory responses do not include the default year separately.
  if (latestReportedYear !== undefined) return received === latestReportedYear;
  return received === null || Number.isInteger(received);
}

export function periodNotice(
  people: boolean,
  asked: string,
  selected: string | undefined,
  sourceYears?: readonly number[],
) {
  if (asked && asked !== 'all' && !selected) {
    const label = /^\d{4}$/.test(asked) ? asked : 'The requested year';
    return (
      label + ' is unavailable. Showing ' + (people ? 'All years.' : 'the latest available year.')
    );
  }
  return lobbyingCoverageNotice(people ? 'lobbyists' : 'principals', Number(selected), sourceYears);
}
