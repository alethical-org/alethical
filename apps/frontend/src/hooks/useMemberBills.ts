import { useState } from 'react';

import type { LegislativeSession, Legislator } from '../data/types';
import { servesNow } from '../lib/legislatorProfile';
import type { SessionDisplaySource } from '../lib/sessionLabel';
import { useLegislatorBills, useSessions } from './useAppQueries';

/** Shown locked in the session menu: their bills are not collected yet. */
export const UNCOLLECTED_SESSIONS: SessionDisplaySource[] = [
  { sessionNumber: 93, yearStart: 2023, yearEnd: 2024 },
  { sessionNumber: 92, yearStart: 2021, yearEnd: 2022 },
];

const isRegular = (session: LegislativeSession) => !/\bspecial session\b/i.test(session.name);

/**
 * One member's bills for the profile, and the session they come from.
 *
 * With no session chosen the server answers with the newest one that holds any of
 * this person's, because a new Legislature starts empty. A member who has left and
 * chief-authored none shows the bills they co-authored instead of an empty card.
 */
export function useMemberBills(
  legislatorId: string,
  legislator: Legislator | null | undefined,
  limit: number,
) {
  // Kept with the person it was made for: the phone screen is reused for the next one.
  const [view, setView] = useState<{ member: string; session?: string; all?: boolean }>();
  const { session: chosen, all = false } = view?.member === legislatorId ? view : {};
  const left = Boolean(legislator) && !servesNow(legislator?.chamber);
  const enabled = !legislator?.incoming_service;
  const chief = useLegislatorBills(
    legislatorId,
    { role: 'chief_author', limit: left ? 100 : limit, session: chosen },
    { enabled },
  );
  const wantsCo = enabled && left && chief.data?.data.length === 0;
  const co = useLegislatorBills(
    legislatorId,
    { role: 'co_author', limit: 100 },
    { enabled: wantsCo },
  );
  const shown = wantsCo ? co : chief;
  const sessions = useSessions().data ?? [];
  const regular = sessions.filter(isRegular);
  const current = sessions.find((session) => session.isCurrent) ?? sessions[0];
  const session =
    sessions.find((session) => session.slug === (chosen ?? shown.data?.sessionSlug)) ?? current;
  return {
    bills: shown.data?.data ?? [],
    coAuthored: wantsCo && Boolean(co.data?.data.length),
    isLoading: shown.isLoading,
    isError: shown.isError && !shown.data,
    retry: shown.refetch,
    session,
    // A chosen session is known at once, so its menu stays in place while bills load.
    sessionPending: shown.isLoading && !chosen,
    // The suggested questions ask about "this session", so they need listed bills
    // that come from it: a new session may hold no answer yet.
    asksAboutNow: Boolean(shown.data?.data.length) && session?.isCurrent === true,
    sessions: regular.length ? regular : current ? [current] : [],
    choose: (slug: string) => setView({ member: legislatorId, session: slug }),
    showsAll: all,
    showAll: () => setView({ member: legislatorId, session: chosen, all: true }),
  };
}
