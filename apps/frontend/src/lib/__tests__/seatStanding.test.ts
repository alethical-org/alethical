import { describe, expect, it } from 'vitest';

import { mapLegislator, type ApiLegislatorDetailPayload } from '../../data/api';
import { seatStanding } from '../legislatorRosterViews';
import { legislatorPageSnapshot, renderPageSnapshot } from '../pageSnapshot';

const PAST = {
  id: 'aa000000-0000-0000-0000-000000000001',
  slug: 'melissa-hortman',
  full_name: 'Melissa Hortman',
  last_service_end: '2025-06-14',
  last_service_source: 'https://www.lrl.mn.gov/legdb/fulldetail?id=12266',
  last_service: { chamber: 'house', district: '34B', party: 'DFL' },
  stats: { total_bill_count: 8, chief_bill_count: 0 },
} as unknown as ApiLegislatorDetailPayload;

const NEW = {
  id: 'aaron-klemz',
  slug: 'aaron-klemz',
  full_name: 'Aaron Klemz',
  incoming_service: {
    chamber: 'house',
    district: '39A',
    party: 'DFL',
    term_start: '2027-01-04',
    record_url: 'https://www.lrl.mn.gov/legdb/fulldetail?id=15676',
    photo_url: 'https://www.leg.mn.gov/archive/legdb/MemberPhotos/ls95/thumbnails/Klemz_Aaron.jpg',
  },
} as unknown as ApiLegislatorDetailPayload;

describe('a member who holds no seat today', () => {
  it('names a past seat, its party and its last day', () => {
    expect(seatStanding(PAST)).toMatchObject({
      standing: 'past',
      seat: 'House District 34B',
      party: 'Democratic-Farmer-Labor',
      role: 'State Representative until June 14, 2025',
      url: 'https://www.lrl.mn.gov/legdb/fulldetail?id=12266',
    });
  });

  it('says only former when no last day is on file, and only the date from an older server', () => {
    expect(seatStanding({ ...PAST, last_service_end: undefined })?.role).toBe(
      'Former State Representative',
    );
    expect(seatStanding({ ...PAST, last_service: undefined })).toMatchObject({
      role: 'Term ended June 14, 2025',
      seat: '',
      party: '',
    });
  });

  it('names an incoming seat and when it starts', () => {
    expect(seatStanding(NEW)).toMatchObject({
      standing: 'incoming',
      seat: 'House District 39A',
      role: 'Incoming State Representative',
      starts: 'Scheduled to take office January 4, 2027',
    });
  });

  it.each([
    { last_service: { chamber: 'assembly', district: '34B', party: 'DFL' } },
    { incoming_service: { ...NEW.incoming_service!, chamber: '' } },
    { incoming_service: { ...NEW.incoming_service!, term_start: 'soon' } },
    {},
  ])('claims nothing from a damaged or empty record %#', (record) => {
    expect(seatStanding(record)).toBeUndefined();
  });

  it('never gives either one a current chamber, party or title', () => {
    for (const payload of [PAST, NEW]) {
      const member = mapLegislator(payload);
      expect([member.chamber, member.district, member.party]).toEqual([
        undefined,
        undefined,
        undefined,
      ]);
      expect(member.photoUrl).toBe(payload.incoming_service?.photo_url ?? undefined);
    }
  });

  it('serves the same facts in the first response', () => {
    const past = renderPageSnapshot(legislatorPageSnapshot(PAST));
    expect(past).toContain('State Representative until June 14, 2025');
    expect(past).toContain('State Representative, House District 34B');
    expect(past).toContain('8 bills authored or co-authored across available sessions');
    expect(past).not.toContain('Rep. Melissa');
    const next = renderPageSnapshot(legislatorPageSnapshot(NEW));
    expect(next).toContain('Scheduled to take office January 4, 2027');
    expect(next).toContain(
      'We don’t have bills, committees or office contact details for Aaron Klemz yet',
    );
    expect(next).not.toMatch(/Rep\. Aaron|No current committee|0 bills/);
  });
});
