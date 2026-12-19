import { useCallback, useEffect, useRef, useState } from 'react';

import { useResearchSession } from '../auth/session';
import { requestTimeoutMs } from './client';

/** What a read answered: its data, a record the server does not hold, or a
 * failure the reader can retry. A failure is never shown as an empty result. */
/** A collection's paging, as the server serves it beside `data`. */
export interface PageInfo {
  total?: number | null;
  limit?: number | null;
  offset?: number | null;
}

export type ReadAnswer<T> =
  | { state: 'ok'; data: T; page?: PageInfo | null }
  | { state: 'not-found' }
  /** `busy`: the server was still busy (503) after every suggested wait. */
  | {
      state: 'failed';
      busy?: boolean;
      changed?: boolean;
      accessDenied?: boolean;
    };

type Fetch = typeof fetch;

/**
 * An API read path from its parts, each encoded, with the query values given:
 * `apiPath(['committees', id, 'payments'], { year })` is
 * `committees/12/payments?year=2026`. Written as parts, no path text ships in the
 * build that the link check (scripts/check-built-links.mjs) could mistake for a
 * page on the public site.
 */
export function apiPath(
  parts: ReadonlyArray<string | number>,
  query: Record<string, string | number | boolean | null | undefined> = {},
): string {
  const path = parts.map((part) => encodeURIComponent(String(part))).join('/');
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== null && value !== undefined && value !== '') search.set(key, String(value));
  }
  const rest = search.toString();
  return rest ? `${path}?${rest}` : path;
}

/**
 * The shared API lets only 12 requests run at once for every reader of both
 * sites (alethical/api/request_admission.py), and answers the rest "busy"
 * (503). Alethical.AI runs at most 4 of its reads at a time and queues the rest, so
 * 1 page never crowds out other readers or its own later reads.
 */
export const MAX_CONCURRENT_READS = 4;
/** A "busy" answer is retried after the server's suggested wait, this many times. */
export const BUSY_RETRIES = 2;

let running = 0;
const waiting: Array<() => void> = [];

async function slot<T>(work: () => Promise<T>, signal?: AbortSignal): Promise<T | null> {
  if (signal?.aborted) return null;
  // A canceled queued read must leave immediately, without ever taking a slot
  // or issuing a request after newer work has superseded it.
  if (running >= MAX_CONCURRENT_READS) {
    const admitted = await new Promise<boolean>((resolve) => {
      const go = () => {
        signal?.removeEventListener('abort', cancel);
        resolve(true);
      };
      const cancel = () => {
        const index = waiting.indexOf(go);
        if (index >= 0) waiting.splice(index, 1);
        signal?.removeEventListener('abort', cancel);
        resolve(false);
      };
      waiting.push(go);
      signal?.addEventListener('abort', cancel, { once: true });
    });
    if (!admitted) return null;
  } else running += 1;
  try {
    return signal?.aborted ? null : await work();
  } finally {
    const next = waiting.shift();
    if (next) next();
    else running -= 1;
  }
}

function pause(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((done) => {
    const timer = setTimeout(done, ms);
    signal?.addEventListener('abort', () => {
      clearTimeout(timer);
      done();
    });
  });
}

/** 1 GET to the shared Alethical API, with this account's token on Alethical.AI's
 * own routes. `path` is the API route after `/api/v1/`, written without its
 * leading slash (`people/12`), so a read path is never mistaken for a page link
 * by the build's link check. Every answer that carries a token is private, so
 * nothing here is shared between accounts. */
export async function apiGet<T>(
  apiBaseUrl: string,
  path: string,
  accessToken: string | null,
  fetcher: Fetch = fetch,
  signal?: AbortSignal,
  unwrapped = false,
): Promise<ReadAnswer<T>> {
  const route = path.replace(/^\/+/, '');
  for (let attempt = 0; ; attempt += 1) {
    const result = await slot<ReadAnswer<T> | { state: 'retry'; delay: number }>(async () => {
      const timeout =
        typeof AbortSignal.timeout === 'function'
          ? AbortSignal.timeout(requestTimeoutMs(route))
          : undefined;
      const signals = [signal, timeout].filter(Boolean) as AbortSignal[];
      try {
        const response = await fetcher(`${apiBaseUrl}/api/v1/${route}`, {
          // Only Alethical.AI's own routes and the Alethical admin routes need the
          // account; a public read carries no token, so it stays cacheable and never
          // depends on sign-in.
          headers:
            accessToken && (route.startsWith('finance/') || route.startsWith('admin/'))
              ? { Authorization: `Bearer ${accessToken}` }
              : {},
          signal:
            signals.length > 1 && typeof AbortSignal.any === 'function'
              ? AbortSignal.any(signals)
              : signals[0],
        });
        const retryAfter = response.headers.get('Retry-After');
        // The server holds its admission place while sending the body. Keep
        // the client place until the body has been read or discarded too.
        if (response.status === 409) {
          const problem = await response.json();
          return problem?.type === 'https://api.alethical.com/problems/records-changed'
            ? { state: 'failed', changed: true }
            : { state: 'failed' };
        }
        if (!response.ok) {
          await response.body?.cancel().catch(() => {});
          if (response.status === 503 && retryAfter !== null) {
            if (attempt >= BUSY_RETRIES) return { state: 'failed', busy: true };
            const seconds = Number(retryAfter);
            return {
              state: 'retry',
              delay: (Number.isFinite(seconds) && seconds > 0 ? seconds : 1) * 1000,
            };
          }
          if (response.status === 401 || response.status === 403)
            return { state: 'failed', accessDenied: true };
          return response.status === 404 ? { state: 'not-found' } : { state: 'failed' };
        }
        const body = (await response.json()) as { data?: T; page?: PageInfo | null };
        if (body === null || typeof body !== 'object') return { state: 'failed' };
        if (unwrapped) return { state: 'ok', data: body as T };
        if (!('data' in body)) return { state: 'failed' };
        return { state: 'ok', data: body.data as T, page: body.page ?? null };
      } catch {
        return { state: 'failed' };
      }
    }, signal);
    if (!result) return { state: 'failed' };
    if (result.state !== 'retry') return result;
    // Leave the slot available to other reads while the server asks us to wait.
    await pause(result.delay, signal);
  }
}

export interface Read<T> {
  /** This view's data; for a result view, the previous view's while the next
   * loads (see `updating`). */
  data: T | null;
  /** Request answered by the visible data, including a retained earlier result. */
  dataPath?: string | null;
  /** Nothing to show yet: the first load for this view. */
  loading: boolean;
  /** A result view keeps its earlier results on screen while this one loads. */
  updating: boolean;
  /** The latest request failed; a result view keeps its earlier results. */
  failed: boolean;
  /** The failure was the server staying busy through every retry. */
  busy: boolean;
  changed?: boolean;
  accessDenied?: boolean;
  notFound: boolean;
  /** A request is in flight, including a retry. */
  pending: boolean;
  /** The server's paging for the data shown, when it serves one. */
  page: PageInfo | null;
  retry: () => void;
}

const CACHE_MS = 60_000;
const cache = new Map<string, { at: number; answer: ReadAnswer<unknown>; order: number }>();
let cacheEpoch = 0;
let readOrder = 0;

interface PendingRead {
  controller: AbortController;
  /** The token this request was sent with. */
  accessToken: string | null;
  promise: Promise<ReadAnswer<unknown>>;
  subscribers: number;
  epoch: number;
  order: number;
}
const pendingReads = new Map<string, PendingRead>();

/** Share only pending transport, never a subscriber's validation or view state. */
function readTransport<T>(
  apiBaseUrl: string,
  path: string,
  accessToken: string | null,
  unwrapped: boolean,
  sharingKey: string | null,
) {
  let flight = sharingKey ? pendingReads.get(sharingKey) : undefined;
  if (!flight) {
    const controller = new AbortController();
    const created: PendingRead = {
      controller,
      accessToken,
      promise: apiGet<unknown>(
        apiBaseUrl,
        path,
        accessToken,
        fetch,
        controller.signal,
        unwrapped,
      ).catch(() => ({ state: 'failed' })),
      subscribers: 0,
      epoch: cacheEpoch,
      order: ++readOrder,
    };
    flight = created;
    if (sharingKey) {
      pendingReads.set(sharingKey, created);
      void created.promise.then(() => {
        if (pendingReads.get(sharingKey) === created) pendingReads.delete(sharingKey);
      });
    }
  }
  const current = flight;
  current.subscribers += 1;
  let released = false;
  return {
    promise: current.promise as Promise<ReadAnswer<T>>,
    accessToken: current.accessToken,
    epoch: current.epoch,
    order: current.order,
    release() {
      if (released) return;
      released = true;
      current.subscribers -= 1;
      if (current.subscribers === 0) {
        // Remove before abort: a same-tick replacement must start fresh. An old
        // settlement or lease can never delete that replacement's entry.
        if (sharingKey && pendingReads.get(sharingKey) === current) pendingReads.delete(sharingKey);
        current.controller.abort();
      }
    },
  };
}

function freshEntry(key: string) {
  const held = cache.get(key);
  return held && Date.now() - held.at < CACHE_MS ? held : null;
}

function readKey(scope: string, path: string, revision: number | string) {
  return `${scope}|${path}|${revision}`;
}

/** Held reads belong to 1 account, not to 1 token. The sign-in service renews the
 * token about every hour and sometimes while a page loads, and a renewal never
 * cancels a read in flight or loads the page again. An account change, sign-out
 * or refused access still clears what was held. */
function readScope(apiBaseUrl: string, userId: string | null | undefined) {
  return `${apiBaseUrl}|${userId ?? null}`;
}

/** Reuse a completed read if it is still fresh for this API and account.
 * A direct visit, cache clear or expired entry never initiates a speculative request. */
export function useFreshReadData<T>(path: string | null, ...newerThan: string[]): T | null {
  const { apiBaseUrl, userId } = useResearchSession();
  if (!path) return null;
  const scope = readScope(apiBaseUrl, userId);
  const held = freshEntry(readKey(scope, path, 0));
  if (!held) return null;
  const hasNewer = newerThan.some((path) => {
    const other = freshEntry(readKey(scope, path, 0));
    return other && other.order >= held.order;
  });
  if (hasNewer) return null;
  return held.answer.state === 'ok' ? (held.answer.data as T) : null;
}

/** A retry applies only to the view it was requested on. Reset during render,
 * before a new view's read effect can start with the previous retry count. */
export function useReadRetry(key: string | null) {
  const [state, setState] = useState({ key, attempt: 0 });
  if (state.key !== key) setState({ key, attempt: 0 });
  const retry = useCallback(() => {
    if (key !== null) {
      setState((current) =>
        current.key === key ? { key, attempt: current.attempt + 1 } : current,
      );
    }
  }, [key]);
  return [state.key === key ? state.attempt : 0, retry] as const;
}

/** Forget every held answer: on sign-out or an account change, nothing read for
 * 1 account may be shown to the next. */
export function clearReadCache() {
  cacheEpoch += 1;
  cache.clear();
  // Existing subscribers keep their own lifecycle; new ones cannot join a
  // transport from before sign-out, access refusal or deliberate cache clear.
  pendingReads.clear();
}

/**
 * Reads `path` for the signed-in account. An older answer never replaces a
 * newer request's, and a recent answer is reused for a minute so Back shows it
 * at once. A record page never shows another record while its own loads; a
 * result view (`keepPrevious`) keeps its last results visible instead.
 */
export function useRead<T>(
  path: string | null,
  {
    keepPrevious = false,
    unwrapped = false,
    acceptData,
    revision = 0,
    enabled = true,
    sharePending = false,
  }: {
    keepPrevious?: boolean;
    /** A deliberate whole-list reload bypasses cached pages. */
    revision?: number | string;
    /** Wait for another read's fresh pins, retaining only this account's data. */
    enabled?: boolean;
    /** Reuse an identical pending read; retries always start their own transport. */
    sharePending?: boolean;
    /** A few routes (`/candidates/{id}`, `/people/{id}`) answer with the record
     * itself rather than `{ data: … }`. */
    unwrapped?: boolean;
    /** A served unavailable state is a failed read, retaining earlier results. */
    acceptData?: (data: T) => boolean;
  } = {},
): Read<T> {
  const { apiBaseUrl, accessToken, userId, retry: checkAccess } = useResearchSession();
  const accessCheck = useRef(checkAccess);
  accessCheck.current = checkAccess;
  const accept = useRef(acceptData);
  accept.current = acceptData;
  // Each request sends the newest token; a renewed token never restarts a read.
  const token = useRef(accessToken);
  token.current = accessToken;
  const scope = readScope(apiBaseUrl, userId);
  const key = path ? readKey(scope, path, revision) : null;
  const [answer, setAnswer] = useState<{
    key: string;
    answer: ReadAnswer<T>;
    /** The token a refusal was answered for. */
    token?: string | null;
  } | null>(() => {
    const held = key ? freshEntry(key)?.answer : null;
    return held && key ? { key, answer: held as ReadAnswer<T> } : null;
  });
  const [lastData, setLastData] = useState<{
    data: T;
    path: string;
    page: PageInfo | null;
    scope: string;
  } | null>(null);
  const [attempt, retry] = useReadRetry(key);
  const [pending, setPending] = useState(false);
  const latest = useRef(0);
  const sharingKey = sharePending
    ? JSON.stringify([apiBaseUrl, userId ?? null, path, revision, unwrapped])
    : null;

  useEffect(() => {
    if (!enabled || !key || !path) {
      setPending(false);
      return;
    }
    const held = attempt === 0 ? freshEntry(key)?.answer : null;
    if (held) {
      setAnswer({ key, answer: held as ReadAnswer<T> });
      if (held.state === 'ok') {
        setLastData({
          data: held.data as T,
          path,
          page: held.page ?? null,
          scope,
        });
      }
      setPending(false);
      return;
    }
    const request = ++latest.current;
    const transport = readTransport<T>(
      apiBaseUrl,
      path,
      token.current,
      unwrapped,
      attempt === 0 ? sharingKey : null,
    );
    setPending(true);
    void transport.promise.then((received) => {
      if (request !== latest.current) return;
      let next = received;
      if (received.state === 'ok' && accept.current) {
        try {
          if (!accept.current(received.data)) next = { state: 'failed' };
        } catch {
          next = { state: 'failed' };
        }
      }
      if (next.state === 'failed' && next.accessDenied && transport.accessToken !== token.current) {
        // Refused for a token renewed while it was in flight: ask again with the
        // new one rather than tell the reader the account has no access.
        retry();
        return;
      }
      setPending(false);
      if (next.state === 'failed' && next.accessDenied) {
        clearReadCache();
        setLastData(null);
        accessCheck.current?.();
      }
      if (
        next.state !== 'failed' &&
        transport.epoch === cacheEpoch &&
        transport.order >= (cache.get(key)?.order ?? 0)
      )
        cache.set(key, {
          at: Date.now(),
          answer: next,
          order: transport.order,
        });
      setAnswer({ key, answer: next, token: transport.accessToken });
      if (next.state === 'ok')
        setLastData({ data: next.data, path, page: next.page ?? null, scope });
    });
    return () => {
      // A superseded or abandoned read must never write its answer, including
      // the failure its own abort produces.
      latest.current += 1;
      transport.release();
    };
  }, [apiBaseUrl, key, path, attempt, unwrapped, scope, enabled, sharingKey, retry]);

  // A refusal answered just before the token was renewed is asked again once with
  // the new token, which ends the expired token's refusal without a reload.
  const refusedWith =
    answer && answer.key === key && answer.answer.state === 'failed' && answer.answer.accessDenied
      ? answer.token
      : undefined;
  useEffect(() => {
    if (refusedWith !== undefined && accessToken && refusedWith !== accessToken) retry();
  }, [refusedWith, accessToken, retry]);

  const current = answer && answer.key === key ? answer.answer : null;
  const own =
    current?.state === 'ok' ? { data: current.data, path, page: current.page ?? null } : null;
  const prior = lastData?.scope === scope ? lastData : null;
  const denied = current?.state === 'failed' && current.accessDenied;
  const shown = key === null || denied ? null : (own ?? (keepPrevious ? prior : null));
  return {
    data: shown?.data ?? null,
    dataPath: shown?.path ?? null,
    page: shown?.page ?? null,
    loading: enabled && key !== null && shown === null && (current === null || pending),
    updating:
      enabled &&
      key !== null &&
      keepPrevious &&
      own === null &&
      prior !== null &&
      (current === null || pending),
    failed: current?.state === 'failed' && !pending,
    busy: current?.state === 'failed' && current.busy === true && !pending,
    changed: current?.state === 'failed' && current.changed === true,
    accessDenied: current?.state === 'failed' && current.accessDenied === true,
    notFound: current?.state === 'not-found',
    pending: enabled && key !== null && pending,
    retry,
  };
}
