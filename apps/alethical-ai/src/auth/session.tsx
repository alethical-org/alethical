import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import type { Session } from '@supabase/auth-js';
import {
  isProviderSessionRejected,
  onProviderSessionRejected,
  providerSessionIdentity,
  rejectProviderSession,
} from '@alethical/shared/auth/providerSessionAcceptance';

import { checkAccess, type AccessState } from '../api/client';
import { clearReadCache } from '../api/read';
import { clearSavedScroll } from '../router';
import { clearDrafts, setDraftAccount } from '../ui/drafts';
import type { ResearchAuthClient } from './supabase';

export type SessionStatus = 'loading' | 'checking' | AccessState;

interface Answer {
  userId: string | null;
  status: SessionStatus;
  canEdit: boolean;
}

export interface ResearchSession {
  userId: string | null;
  status: SessionStatus;
  canEdit: boolean;
  canUseWorkspace: boolean;
  email: string | null;
  accessToken: string | null;
  supabase: ResearchAuthClient;
  apiBaseUrl: string;
  googleSignIn: boolean;
  emailSignIn: boolean;
  /** Whether the signed-in screens are on (`VITE_FINANCE_SCREENS`); without
   * them a signed-in account returns to the landing page instead of Alethical.AI Home. */
  screens: boolean;
  /** True while Try again re-asks; the last answer stays on screen meanwhile. */
  retrying: boolean;
  /** This account had access in this session and the server now refuses it:
   * the results and drafts it held are cleared and no longer shown. */
  revoked: boolean;
  retry: () => void;
  signOut: () => Promise<void>;
}

const SessionContext = createContext<ResearchSession | null>(null);

export function useResearchSession(): ResearchSession {
  const value = useContext(SessionContext);
  if (!value) throw new Error('useResearchSession needs a SessionProvider');
  return value;
}

/**
 * Holds the Supabase session and asks the server whether it has Alethical.AI access
 * every time the account or its token changes. A slower answer for an earlier
 * token never replaces the answer for the current one.
 */
export function SessionProvider({
  supabase,
  apiBaseUrl,
  googleSignIn = false,
  emailSignIn = false,
  screens = false,
  children,
}: {
  supabase: ResearchAuthClient;
  apiBaseUrl: string;
  googleSignIn?: boolean;
  emailSignIn?: boolean;
  screens?: boolean;
  children: ReactNode;
}) {
  const [session, setSession] = useState<Session | null>();
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [retrying, setRetrying] = useState(false);
  const latest = useRef(0);
  // These refs change synchronously, before React renders or an auth promise settles.
  const authGeneration = useRef(0);
  const ordinarySessionRef = useRef(session);

  useEffect(() => {
    let active = true;
    function observe(session: Session | null) {
      if (!active) return;
      const previous = ordinarySessionRef.current;
      if (session && isProviderSessionRejected(session)) {
        if (previous && providerSessionIdentity(previous) !== providerSessionIdentity(session))
          return;
        session = null;
      }
      authGeneration.current += 1;
      if (
        previous?.access_token !== session?.access_token ||
        previous?.user.id !== session?.user.id
      )
        latest.current += 1;
      ordinarySessionRef.current = session;
      setSession(session);
      if (!session) setAnswer(null);
    }
    const generation = authGeneration.current;
    supabase.auth
      .getSession()
      .then(({ data }) => {
        if (generation === authGeneration.current) observe(data.session);
      })
      .catch(() => {
        if (generation === authGeneration.current) observe(null);
      });
    const stopWatchingRejections = onProviderSessionRejected((rejectedKey) => {
      const current = ordinarySessionRef.current;
      if (current && providerSessionIdentity(current) === rejectedKey) observe(null);
    });
    const { data } = supabase.auth.onAuthStateChange((_event, next) => observe(next));
    return () => {
      active = false;
      stopWatchingRejections();
      data.subscription.unsubscribe();
    };
  }, [supabase]);

  const loaded = session !== undefined;
  const token = session?.access_token ?? null;
  const userId = session?.user.id ?? null;
  const [revoked, setRevoked] = useState(false);

  // Drafts and held answers belong to 1 account: signing in as another
  // account clears what the browser held for the last one (Access lifecycle).
  const lastUser = useRef<string | null>(null);
  useEffect(() => {
    if (!loaded) return;
    if (lastUser.current !== null && lastUser.current !== userId) {
      clearReadCache();
      clearSavedScroll();
    }
    lastUser.current = userId;
    if (!userId) return;
    setDraftAccount(userId);
  }, [loaded, userId]);

  // Supabase hands over a fresh copy of the same session when a hidden tab
  // returns, and a new token every hour; only a new token or account re-asks.
  useEffect(() => {
    if (!loaded) return;
    if (!token) {
      // A later sign-in, even by the same account, is checked from scratch.
      latest.current += 1;
      setAnswer(null);
      setRevoked(false);
      return;
    }
    const request = ++latest.current;
    checkAccess(apiBaseUrl, token).then(({ status: result, canEdit }) => {
      if (request !== latest.current) return;
      setRetrying(false);
      setAnswer((previous) => {
        const sameAccount = previous !== null && previous.userId === userId;
        // Access held in this session and now refused: results kept from this
        // account are no longer shown, and its unfinished entries are gone.
        if (
          (result === 'no-access' || result === 'signed-out') &&
          sameAccount &&
          previous.status === 'granted'
        ) {
          clearReadCache();
          clearDrafts();
          setRevoked(true);
        }
        // A failed re-check for the same account keeps its last answer: the
        // server refuses every request it should, whatever this page shows.
        if (
          result === 'unavailable' &&
          sameAccount &&
          (previous.status === 'granted' || previous.status === 'no-access')
        ) {
          return previous;
        }
        if (previous?.canEdit && !canEdit) {
          clearReadCache();
          clearDrafts();
        }
        return { userId, status: result, canEdit };
      });
    });
  }, [apiBaseUrl, attempt, loaded, token, userId]);

  const status: SessionStatus = !loaded
    ? 'loading'
    : !token
      ? 'signed-out'
      : answer && answer.userId === userId
        ? answer.status
        : 'checking';

  const retry = useCallback(() => {
    setRetrying(true);
    setAttempt((value) => value + 1);
  }, []);
  const signOut = useCallback(async () => {
    const opening = ordinarySessionRef.current;
    if (!opening) return;
    // Reject this browser session immediately. A new session opened in another
    // tab can still be accepted while the original sign-out request finishes.
    rejectProviderSession(opening);
    clearReadCache();
    try {
      const result = await supabase.auth.signOutSessionIfUnchanged(opening);
      if (!result.error) return;
    } catch {
      // Network failure should still sign this account out locally.
    }
    await supabase.auth.clearSessionIfUnchanged(opening).catch(() => false);
  }, [supabase]);

  const value = useMemo<ResearchSession>(
    () => ({
      status,
      canEdit: status === 'granted' && answer?.canEdit === true,
      canUseWorkspace: status === 'granted',
      userId,
      email: session?.user.email ?? null,
      accessToken: token,
      supabase,
      apiBaseUrl,
      googleSignIn,
      emailSignIn,
      screens,
      retrying,
      revoked,
      retry,
      signOut,
    }),
    [
      userId,
      apiBaseUrl,
      answer,
      emailSignIn,
      googleSignIn,
      retry,
      retrying,
      revoked,
      screens,
      session,
      signOut,
      status,
      supabase,
      token,
    ],
  );
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}
