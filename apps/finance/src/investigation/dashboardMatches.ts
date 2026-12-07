import { hrefFor } from '../routes';
import type { SuggestionGroup } from '../search/suggestions';
import { investigate } from './navigation';

export const categories = [
  'Legislator',
  'Candidate',
  'Committee',
  'Lobbyist',
  'Industry',
  'Vendor or service',
] as const;
export type Category = (typeof categories)[number];
export function validCategory(value: string | null): Category | undefined {
  return categories.find((c) => c === value);
}
const campaignQuestions = {
  'party-donors': 'Who gave the most to Minnesota’s DFL and Republican state parties in 2026?',
  'house-spending': 'What did Minnesota House campaigns spend the most on in 2026?',
  'lobbyist-donors': 'Which registered lobbyists gave the most to Minnesota candidates in 2026?',
  'outside-spending':
    'Which outside groups spent the most to support or oppose Minnesota candidates in 2026?',
} as const;
export type DashboardRankingKind = keyof typeof campaignQuestions;
export const examples = Object.values(campaignQuestions);
const normalizeQuestion = (text: string) =>
  text
    .trim()
    .toLowerCase()
    .replaceAll('’', "'")
    .replace(/[?.!]+$/, '')
    .replace(/\s+/g, ' ');
export function rankingForQuestion(text: string): DashboardRankingKind | undefined {
  const normalized = normalizeQuestion(text);
  return (Object.keys(campaignQuestions) as DashboardRankingKind[]).find(
    (kind) => normalizeQuestion(campaignQuestions[kind]) === normalized,
  );
}
const suggestedQuestions = [
  ...examples,
  'Which committees paid Dying to Film?',
  'What did KSTP charge for airtime?',
  'Where did Aaron Repinski’s money come from?',
  'Show committees that paid a company owned by their chair or treasurer',
];
export function officerQuestion(q: string) {
  return (
    /\b(compan(?:y|ies)|vendor)\b/i.test(q) &&
    /\b(chair|treasurer)\b/i.test(q) &&
    /\bowned?\b/i.test(q)
  );
}
export function categoryForQuery(q: string): Category[] {
  if (officerQuestion(q)) return ['Committee', 'Vendor or service'];
  if (/\b(videography|airtime|KSTP|Suite 730)\b/i.test(q)) return ['Vendor or service'];
  if (/\b(committees? (?:paid|pay)|dying to film)\b/i.test(q))
    return ['Vendor or service', 'Committee'];
  if (/\bwhere (did|does)\b.*\bmoney come from/i.test(q)) return ['Legislator'];
  if (/\bminnesota chamber of commerce\b/i.test(q)) return ['Lobbyist', 'Committee'];
  if (/\b(datwyler|pro jobs majority)\b/i.test(q)) return ['Committee'];
  if (/\b(industry|transportation)\b/i.test(q)) return ['Industry', 'Lobbyist'];
  if (/\b(candidates?|council|candidacies|election race)\b/i.test(q)) return ['Candidate'];
  if (/\b(lobbyist|lobbying)\b/i.test(q)) return ['Lobbyist'];
  return [];
}
export function categoryDirectory(c: Category, q: string) {
  switch (c) {
    case 'Candidate':
      return hrefFor('candidates', {}, { q });
    case 'Legislator':
      return hrefFor('legislators', {}, { q });
    case 'Committee':
      return hrefFor('campaign-money', {}, { directory: 'committees', q });
    case 'Industry':
    case 'Lobbyist':
      return hrefFor('research-topic', { topic: 'lobbying' }, { q });
    case 'Vendor or service':
      return hrefFor('research-topic', { topic: 'vendors' }, { q });
  }
}
export type Match = {
  name: string;
  context: string;
  href: string;
  label: string;
  category?: Category;
};
const stop = new Set([
  'who',
  'what',
  'which',
  'did',
  'does',
  'the',
  'to',
  'for',
  'of',
  'in',
  'by',
  'and',
  'a',
  'or',
  'that',
  'their',
  'are',
  'as',
  'is',
]);
const words = (s: string) => s.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? [];
export function dashboardMatches(q: string, groups: SuggestionGroup[]) {
  const rows: Match[] = [];
  const scores = new Map<Category, number>();
  categoryForQuery(q).forEach((c, i) => scores.set(c, 100 - i * 5));
  for (const g of groups)
    for (const row of g.rows) {
      let label = g.title,
        category: Category | undefined;
      if (g.id === 'people') {
        category = row.context.startsWith('Lobbyist') ? 'Lobbyist' : 'Legislator';
        label = category;
      } else if (g.id === 'committees') {
        label = 'Committee';
        category = 'Committee';
      } else if (g.id === 'orgs') {
        label = 'Lobbying client';
        category = 'Lobbyist';
      } else if (g.id === 'printed' && row.context === 'Payee name') {
        label = 'Vendor';
        category = 'Vendor or service';
      } else if (g.id === 'printed') {
        label = 'Donor';
      } else if (g.id === 'bills') {
        label = 'Bill';
      }
      if (category) scores.set(category, (scores.get(category) ?? 0) + 10);
      rows.push({ ...row, label, category });
    }
  const tokens = words(q).filter((w) => w.length > 1 && !stop.has(w));
  if (tokens.length)
    for (const name of suggestedQuestions) {
      const terms = words(name);
      if (tokens.every((t) => terms.some((w) => w.startsWith(t)))) {
        rows.push({
          name,
          label: 'Question',
          context: '',
          href: investigate(name),
        });
        for (const c of categoryForQuery(name))
          if (scores.has(c)) scores.set(c, (scores.get(c) ?? 0) + 30);
      }
    }
  const ordered = [...scores]
    .sort((a, b) => b[1] - a[1] || categories.indexOf(a[0]) - categories.indexOf(b[0]))
    .map(([c]) => c);
  return { rows, categories: ordered.slice(0, 4) };
}
