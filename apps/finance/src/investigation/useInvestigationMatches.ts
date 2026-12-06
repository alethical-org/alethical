import { apiPath, useRead } from '../api/read';
import { hrefFor } from '../routes';
import { suggestionGroups, type SuggestionsAnswer } from '../search/suggestions';
import { dashboardMatches, type Match } from './dashboardMatches';

type Appointments = {
  findings: Array<{
    title: string;
    kind: string;
    fields: { person_id?: string; committee?: string; role?: string; period?: string };
  }>;
};
export function isNameQuery(q: string) {
  return (
    q.trim().length >= 2 &&
    q.trim().split(/\s+/).length <= 4 &&
    !/[?]/.test(q) &&
    !/^(who|what|how|why|which|where|show|compare|find|list)\b/i.test(q)
  );
}
export function dashboardSuggestionPath(q: string) {
  return apiPath(['finance', 'suggestions'], { q, request_id: 'dashboard', limit: 6 });
}
export function useInvestigationMatches(q: string, enabled: boolean) {
  const request = enabled && q.length >= 2 ? dashboardSuggestionPath(q) : null;
  const matches = useRead<SuggestionsAnswer>(request, { sharePending: true });
  const officersPath =
    enabled && q.length >= 3 && isNameQuery(q)
      ? apiPath(['finance', 'role-records'], { q, view: 'officers' })
      : null;
  const officers = useRead<Appointments>(officersPath, { sharePending: true });
  const answer =
    request && matches.dataPath === request && matches.data?.q === q ? matches.data : null;
  const result = dashboardMatches(q, answer ? suggestionGroups(answer, 6) : []);
  const people = new Map<string, Match>();
  if (officersPath && officers.dataPath === officersPath)
    for (const f of officers.data?.findings ?? []) {
      const id = f.fields.person_id;
      if (
        !id ||
        f.kind !== 'appointment' ||
        people.has(id) ||
        !q
          .toLowerCase()
          .split(/\s+/)
          .every((part) => f.title.toLowerCase().includes(part))
      )
        continue;
      people.set(id, {
        name: f.title,
        context: [f.fields.role, f.fields.committee, f.fields.period].filter(Boolean).join(' · '),
        label: 'Person',
        href: hrefFor('officer', { id }),
      });
    }
  const rows = [...people.values(), ...result.rows];
  const unavailable =
    matches.failed ||
    officers.failed ||
    !!answer?.money?.groups?.some(
      (g) => g.state === 'unavailable' && g.reason !== 'query_too_short',
    ) ||
    (answer?.money?.state === 'unavailable' &&
      !answer.money.groups?.some((g) => g.reason === 'query_too_short'));
  return {
    rows,
    categories: result.categories,
    answered: !!answer,
    unavailable,
    busy: !!request && (matches.loading || matches.pending || officers.loading || officers.pending),
    retry: () => {
      matches.retry();
      if (officersPath) officers.retry();
    },
  };
}
