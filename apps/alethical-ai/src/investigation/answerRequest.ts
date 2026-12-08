import { useEffect, type ReactNode } from 'react';
import { navigate } from '../router';
import { rerunPosition } from '../workspace/SaveSearch';

import { apiPath, useRead } from '../api/read';
import type { PeoplePage } from '../pages/People';
import { useAddressState } from '../ui/addressState';
import {
  categoryForQuery,
  officerQuestion,
  rankingForQuestion,
  validCategory,
} from './dashboardMatches';
import { isNameQuery, useInvestigationMatches } from './useInvestigationMatches';
import { useWorkspace, type SavedInvestigation } from '../workspace/api';
import type { Answer } from './Investigation';
import { useRankingRequest } from './rankingRequest';

export function contributionQuestion(q: string) {
  const text = q.trim().replace(/[?!.]+$/, '');
  const yearMatch = /\s+(?:in|during|for)\s+((?:19|20)\d{2})$/i.exec(text);
  const question = yearMatch ? text.slice(0, yearMatch.index) : text;
  const match =
    /^where (?:did|does) (.+?)['’]s (?:campaign (?:money|funding|contributions)|money|donations|contributions) come from$/i.exec(
      question,
    ) ??
    /^where (?:are|were) (.+?)['’]s (?:campaign )?donors from$/i.exec(question) ??
    /^(?:donor geography|geography of (?:donations|contributions)) (?:for|to) (.+)$/i.exec(
      question,
    );
  if (!match || !match[1].trim()) return null;
  return { name: match[1].trim(), year: yearMatch?.[1] };
}

function useInvestigationRequest() {
  const [state, set] = useAddressState({
    q: '',
    cat: '',
    kind: '',
    year: '',
    payer: '',
    offset: '',
    version: '',
    savedInvestigation: '',
    rankGroup: '',
    rankKey: '',
    rankMeasure: '',
    rankOffset: '',
    rankBack: '',
    rankVersion: '',
  });
  const { cat, savedInvestigation } = state;
  const { q, kind, year, payer, offset, version } = state;
  const request = { q, kind, year, payer, offset, version };
  const ranking = !cat && !kind ? rankingForQuestion(q) : undefined;
  const saved = useWorkspace<SavedInvestigation>(
    savedInvestigation ? 'investigations/' + encodeURIComponent(savedInvestigation) : null,
  );
  useEffect(() => {
    const legacy = saved.data;
    if (!savedInvestigation || legacy?.id !== savedInvestigation || !legacy.saved_search_id) return;
    navigate(rerunPosition(legacy.context.position), { replace: true });
  }, [savedInvestigation, saved.data]);
  const snapshot =
    saved.data?.id === savedInvestigation &&
    !saved.data.saved_search_id &&
    saved.data.context.question === state.q
      ? saved.data
      : null;
  const savedParams = new URLSearchParams(snapshot?.context.position.split('?')[1]);
  const sameScope =
    !!snapshot &&
    ['q', 'payer', 'year', 'kind', 'cat', 'rankGroup', 'rankKey', 'rankMeasure'].every(
      (k) => (savedParams.get(k) ?? '') === (state[k as keyof typeof state] ?? ''),
    );
  const restored = sameScope ? snapshot : null;
  if (restored) request.version = restored.source_version;
  const rankingRequest = useRankingRequest(
    !savedInvestigation || restored ? ranking : undefined,
    state,
    restored?.source_version,
  );
  const candidates = useInvestigationMatches(
    state.q,
    !ranking && isNameQuery(state.q) && !cat && !state.kind,
  );
  const matches = candidates.rows;
  const category = validCategory(cat);
  const categoryOnly = !!category && !categoryForQuery(state.q).includes(category);
  const officers = !categoryOnly && officerQuestion(state.q);
  const geography = state.kind || categoryOnly ? null : contributionQuestion(state.q);
  const path =
    (!savedInvestigation || restored) &&
    state.q.trim() &&
    !ranking &&
    !geography &&
    !categoryOnly &&
    !officers
      ? apiPath(['finance', 'investigations'], request)
      : null;
  const read = useRead<Answer>(path, {
    sharePending: true,
    keepPrevious: true,
  });
  const people = useRead<PeoplePage>(
    geography ? apiPath(['finance', 'people'], { q: geography.name, limit: 50 }) : null,
    { sharePending: true },
  );
  return {
    state,
    set,
    category,
    categoryOnly,
    ranking,
    rankingRequest,
    officers,
    geography,
    path,
    read,
    people,
    matches,
    saved,
    restored,
  };
}

export type InvestigationRequest = ReturnType<typeof useInvestigationRequest>;

/** Only mounted for the active, authorized investigation. The screen and its one
 * required data request start together; private Home does not guess a next query. */
export function InvestigationEntry({
  children,
}: {
  children: (request: InvestigationRequest) => ReactNode;
}) {
  return children(useInvestigationRequest());
}
