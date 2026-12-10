/**
 * Contact actions whose purpose is known open the form with editable starting
 * words. Only these keys are trusted; any other `purpose` in an address is ignored.
 */
export const CONTACT_PURPOSES = [
  'host-debate',
  'correction',
  'alethical-ai',
  'legislator-profile',
  'report-position',
  'bill-ad',
  'profile-ad',
] as const;

export type ContactPurpose = (typeof CONTACT_PURPOSES)[number];

export function contactPurpose(value: string | null | undefined): ContactPurpose | undefined {
  return CONTACT_PURPOSES.find((purpose) => purpose === value);
}

/** The public record ids a contact purpose may carry in its address. */
export type ContactRecordIds = {
  legislator?: string;
  candidate?: string;
  position?: string;
  bill?: string;
};

/** Every record id a contact address may carry, in the order the address writes them. */
export const CONTACT_RECORD_ID_NAMES = ['legislator', 'candidate', 'position', 'bill'] as const;

const RECORD_ID = /^[A-Za-z0-9][A-Za-z0-9-]{0,127}$/;

/**
 * The record purposes name their records by public id only, as the record's own
 * address does: `legislator-profile` a legislator, `report-position` a legislator
 * or a candidate plus 1 of their positions, `profile-ad` a legislator or a
 * candidate, `bill-ad` a bill. The form looks the words up from those
 * records; the address never carries words for the form. Any other id, or an id
 * on another purpose, is dropped.
 */
export function contactRecordIds(
  purpose: ContactPurpose | undefined,
  read: (name: keyof ContactRecordIds) => unknown,
): ContactRecordIds {
  const id = (name: keyof ContactRecordIds) => {
    const value = read(name);
    return typeof value === 'string' && RECORD_ID.test(value) ? value : undefined;
  };
  if (purpose === 'legislator-profile') {
    const legislator = id('legislator');
    return legislator ? { legislator } : {};
  }
  if (purpose === 'profile-ad') {
    const legislator = id('legislator');
    const candidate = legislator ? undefined : id('candidate');
    if (legislator) return { legislator };
    return candidate ? { candidate } : {};
  }
  if (purpose === 'bill-ad') {
    const bill = id('bill');
    return bill ? { bill } : {};
  }
  if (purpose === 'report-position') {
    const legislator = id('legislator');
    const candidate = legislator ? undefined : id('candidate');
    const position = id('position');
    if (!position || !(legislator || candidate)) return {};
    return { ...(legislator ? { legislator } : { candidate }), position };
  }
  return {};
}
