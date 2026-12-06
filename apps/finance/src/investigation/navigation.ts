import { hrefFor } from '../routes';

export const investigate = (q: string, cat?: string) =>
  hrefFor('investigate', {}, { q: q.trim(), ...(cat ? { cat } : {}) });
export const browse = [
  ['Legislators', hrefFor('legislators', {}, { service: 'current' })],
  ['Candidates', hrefFor('candidates')],
  ['Committees and funds', hrefFor('campaign-money', {}, { directory: 'committees' })],
  ['Party units', hrefFor('campaign-money', {}, { directory: 'party' })],
  ['Compare vendor names', hrefFor('vendor-names')],
] as const;
