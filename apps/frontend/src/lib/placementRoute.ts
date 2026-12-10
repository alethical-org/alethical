/**
 * The placement number in a `/placements/{number}` address, or null. Kept apart
 * from `policyAds.ts`, with no imports, because the startup route table needs it
 * and importing it from there would put all of the policy ad code in every page's
 * first download.
 */
export function placementNumberFromSegment(segment: string): number | null {
  if (!/^[1-9]\d{0,15}$/.test(segment)) return null;
  const value = Number(segment);
  return Number.isSafeInteger(value) ? value : null;
}
