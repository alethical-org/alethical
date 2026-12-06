import type { ReactNode } from 'react';

import { apiPath, useRead } from '../api/read';
import type { PeoplePage } from '../pages/People';
import { useAddressState } from '../ui/addressState';
import type { Answer } from './Investigation';

export function contributionQuestion(q: string) {
  const text = q.trim().replace(/[?!.]+$/, '');
  const yearMatch = /\s+(?:in|during|for)\s+((?:19|20)\d{2})$/i.exec(text);
  const question = yearMatch ? text.slice(0, yearMatch.index) : text;
  const match =
    /^where (?:did|does) (.+?)['’]s (?:campaign (?:money|funding|contributions)|donations|contributions) come from$/i.exec(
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
    kind: '',
    year: '',
    payer: '',
    offset: '',
    version: '',
  });
  const geography = state.kind ? null : contributionQuestion(state.q);
  const path = state.q.trim() && !geography ? apiPath(['finance', 'investigations'], state) : null;
  const read = useRead<Answer>(path, { sharePending: true, keepPrevious: true });
  const people = useRead<PeoplePage>(
    geography ? apiPath(['finance', 'people'], { q: geography.name, limit: 50 }) : null,
    { sharePending: true },
  );
  return { state, set, geography, path, read, people };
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
