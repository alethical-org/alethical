/**
 * The districts a Find My Legislator page address may name. The address carries
 * these and nothing else: a street address in it would land in browser history,
 * in any copied link and in the host's request log. A House district names its
 * Senate district, so a pair that does not nest is no answer at all.
 *
 * Kept free of imports: the route table reads it on every page's start.
 */
export type FindMyLegislatorDistricts = { house: string; senate: string };

const MINNESOTA_LEGISLATIVE_DISTRICTS = 67;

export function findMyLegislatorLinkDistricts(
  house: unknown,
  senate: unknown,
): FindMyLegislatorDistricts | undefined {
  if (typeof house !== 'string' || typeof senate !== 'string') return undefined;
  const houseCode = house.trim().toUpperCase();
  const senateCode = senate.trim();
  const houseMatch = /^(\d{1,2})([AB])$/.exec(houseCode);
  if (!houseMatch || !/^\d{1,2}$/.test(senateCode)) return undefined;
  const number = Number(houseMatch[1]);
  if (number < 1 || number > MINNESOTA_LEGISLATIVE_DISTRICTS) return undefined;
  if (Number(senateCode) !== number) return undefined;
  return { house: houseCode, senate: senateCode };
}
