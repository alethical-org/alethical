import { hrefFor } from '../routes';

export const investigate = (q: string) => hrefFor('investigate', {}, { q: q.trim() });
export const browse = [
  ['Legislators', hrefFor('legislators', {}, { service: 'current' })],
  ['Candidates', hrefFor('candidates')],
  ['Committees and funds', hrefFor('campaign-money', {}, { tab: 'committees' })],
  ['Party units', hrefFor('campaign-money', {}, { tab: 'party' })],
  ['Compare vendor names', hrefFor('vendor-names')],
] as const;
