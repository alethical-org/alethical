import { expect, it } from 'vitest';
import { readableIncomingRoster, type IncomingLegislatorRoster } from '../legislatorRosterViews';

const roster = (bill_count: unknown) =>
  ({
    session: '95-2027-regular',
    term_start: '2027-01-04',
    status: 'scheduled',
    checked_on: '2027-01-01',
    source_url: 'https://www.lrl.mn.gov/legdb/',
    members: [
      {
        member_id: '1',
        chamber: 'house',
        district_code: '01A',
        name: 'Ada Member',
        last_name: 'Member',
        party: 'DFL',
        record_url: 'https://www.lrl.mn.gov/legdb/fulldetail?id=1',
        bill_count,
      },
    ],
  }) as IncomingLegislatorRoster;

it.each([undefined, null, 0, 116])('reads a bill count of %s', (count) => {
  expect(readableIncomingRoster(roster(count))).toBe(true);
});

it.each([-5, 'abc', 1.5])('refuses a damaged bill count of %s', (count) => {
  expect(readableIncomingRoster(roster(count))).toBe(false);
});
