import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';

import { STATUS_LABELS } from '@alethical/shared/billStatus';
import { centralDateLabel } from '@alethical/shared/moneyLanding';

import { REQUEST_TIMEOUT_MS } from '../api/client';
import { useRead } from '../api/read';
import { useResearchSession } from '../auth/session';
import type { ServedCounts } from '../landing/counts';
import { safeFrom, withFrom } from '../returnContext';
import { Link, navigate, useLocation } from '../router';
import { useLiveSearch } from '../search/useLiveSearch';
import { hrefFor, isBuilt, type RouteMatch } from '../routes';
import { billSession } from '../search/suggestions';
import { useAddressState } from '../ui/addressState';
import {
  ClearAll,
  Dropdown,
  Empty,
  LoadingRows,
  Refused,
  Updating,
  type Option,
} from '../ui/controls';
import { Arrow, Chevron, SourcesAndUpdates, WithArrow } from '../ui/parts';
import { BillSummaryUnavailable } from './BillSummaryUnavailable';
import {
  billCode,
  billsApi,
  billStatus,
  dayLabel,
  fileChamber,
  listedBillHasSummary,
  listedBillHeading,
  sessionShortLabel,
  together,
  type BillListItem,
  previousLegislatureSession,
  type ServedSession,
} from './legislationRecords';
import './legislation.css';

export const BILLS_PAGE_SIZE = 20;

const CHAMBERS: ReadonlyArray<Option<string>> = [
  { value: '', label: 'Both chambers' },
  { value: 'house', label: 'House' },
  { value: 'senate', label: 'Senate' },
];

const STATUSES: ReadonlyArray<Option<string>> = [
  { value: '', label: 'Any status' },
  ...Object.entries(STATUS_LABELS).map(([value, label]) => ({ value, label })),
];

export interface BillFilters {
  q: string;
  session: string;
  chamber: string;
  status: string;
}

/** A page number from the address; anything else opens page 1. */
export function pageNumber(raw: string): number {
  const value = Number(raw);
  return Number.isInteger(value) && value >= 1 ? value : 1;
}

/** The server pages, searches and filters; the browser never does. */
export function billsPath(filters: BillFilters, page: number): string {
  const params = new URLSearchParams({
    limit: String(BILLS_PAGE_SIZE),
    offset: String((page - 1) * BILLS_PAGE_SIZE),
    view: 'directory',
    include: 'file_type,file_number,latest_action_at',
  });
  if (filters.q.trim()) params.set('q', filters.q.trim());
  if (filters.session) params.set('session', filters.session);
  if (filters.chamber) params.set('chamber', filters.chamber);
  if (filters.status) params.set('status', filters.status);
  return `${billsApi()}?${params.toString()}`;
}

/** "4,012 bills · 2025–26 session", or the count alone when the session's
 * name could not be read. */
export function billCountLine(total: number, session: string | null): string {
  const count = `${total.toLocaleString('en-US')} ${total === 1 ? 'bill' : 'bills'}`;
  return session ? `${count} · ${session} session` : count;
}

export function billPages(total: number | null): number {
  return Math.max(1, Math.ceil((total ?? 0) / BILLS_PAGE_SIZE));
}

// ---------- The list read ----------

interface ListAnswer {
  rows: BillListItem[];
  total: number | null;
  path: string;
}

type ListOutcome =
  { state: 'ok'; answer: ListAnswer } | { state: 'not-found' } | { state: 'failed' };

/** 1 GET of a bill list, keeping the served total that `useRead` leaves out. */
async function readList(
  apiBaseUrl: string,
  path: string,
  accessToken: string | null,
  signal: AbortSignal,
): Promise<ListOutcome> {
  const timeout =
    typeof AbortSignal.timeout === 'function' ? AbortSignal.timeout(REQUEST_TIMEOUT_MS) : undefined;
  try {
    const response = await fetch(`${apiBaseUrl}/api/v1${path}`, {
      // A public read: no account token, so it stays cacheable (src/api/read.ts).
      signal:
        timeout && typeof AbortSignal.any === 'function'
          ? AbortSignal.any([signal, timeout])
          : signal,
    });
    if (response.status === 404) return { state: 'not-found' };
    if (!response.ok) return { state: 'failed' };
    const body = (await response.json()) as {
      data?: unknown;
      page?: { total?: unknown } | null;
    } | null;
    if (!body || !Array.isArray(body.data)) return { state: 'failed' };
    const total = body.page?.total;
    return {
      state: 'ok',
      answer: {
        rows: body.data as BillListItem[],
        total: typeof total === 'number' && Number.isFinite(total) && total >= 0 ? total : null,
        path,
      },
    };
  } catch {
    return { state: 'failed' };
  }
}

const LIST_CACHE_MS = 60_000;
const listCache = new Map<string, { at: number; answer: ListAnswer }>();

/**
 * The bill list for 1 view. The shared `useRead` returns a response's `data`
 * only, and this view needs the server's total too, so the list reads here with
 * the same rules: the last results stay visible while the next view loads, an
 * older answer never replaces a newer request's, and a recent answer is reused
 * for a minute so Back shows it at once. The cache key carries the account's
 * token, so nothing read for 1 account is shown to another.
 */
function useBillList(path: string) {
  const { apiBaseUrl, accessToken } = useResearchSession();
  const scope = JSON.stringify([apiBaseUrl, accessToken]);
  const key = `${scope}|${path}`;
  const [answer, setAnswer] = useState<{
    key: string;
    outcome: ListOutcome;
  } | null>(() => {
    const held = listCache.get(key);
    return held && Date.now() - held.at < LIST_CACHE_MS
      ? { key, outcome: { state: 'ok', answer: held.answer } }
      : null;
  });
  const [last, setLast] = useState<{
    scope: string;
    answer: ListAnswer;
  } | null>(null);
  const [retryState, setRetryState] = useState({ key, attempt: 0 });
  if (retryState.key !== key) setRetryState({ key, attempt: 0 });
  const { attempt } = retryState;
  const [pending, setPending] = useState(false);
  const latest = useRef(0);

  useEffect(() => {
    const held = listCache.get(key);
    if (held && Date.now() - held.at < LIST_CACHE_MS && attempt === 0) {
      setAnswer({ key, outcome: { state: 'ok', answer: held.answer } });
      setLast({ scope, answer: held.answer });
      setPending(false);
      return;
    }
    const request = ++latest.current;
    const controller = new AbortController();
    setPending(true);
    void readList(apiBaseUrl, path, accessToken, controller.signal).then((outcome) => {
      if (request !== latest.current) return;
      setPending(false);
      if (outcome.state === 'ok') {
        listCache.set(key, { at: Date.now(), answer: outcome.answer });
        setLast({ scope, answer: outcome.answer });
      }
      setAnswer({ key, outcome });
    });
    return () => {
      // A superseded or abandoned read must never write its answer, including
      // the failure its own abort produces.
      latest.current += 1;
      controller.abort();
    };
  }, [apiBaseUrl, accessToken, key, path, attempt, scope]);

  const retry = useCallback(
    () => setRetryState(({ attempt }) => ({ key, attempt: attempt + 1 })),
    [key],
  );

  const current = answer && answer.key === key ? answer.outcome : null;
  const own = current?.state === 'ok' ? current.answer : null;
  const notFound = current?.state === 'not-found';
  const previous = last?.scope === scope ? last.answer : null;
  const shown = notFound ? { rows: [], total: 0, path } : (own ?? previous);
  return {
    own,
    shown,
    loading: shown === null && (current === null || pending),
    updating: own === null && !notFound && previous !== null && (current === null || pending),
    failed: current?.state === 'failed' && !pending,
    pending,
    retry,
  };
}

/** Forget every held list: tests start clean. */
export function clearBillListCache() {
  listCache.clear();
}

// ---------- The page ----------

/** Unfiltered legacy links open the legislation area. Saved bill-list filters
 * still open their original list, with the same results and return address. */
export function LegislationEntry({ match }: { match: RouteMatch }) {
  const location = useLocation();
  const bare = !location.hash && [...location.searchParams.keys()].every((key) => key === 'from');
  const target = bare
    ? hrefFor(
        'research-topic',
        { topic: 'bills' },
        {
          from: safeFrom(location.searchParams.get('from')),
        },
      )
    : null;
  useEffect(() => {
    if (target) navigate(target, { replace: true });
  }, [target]);
  return target ? (
    <main id="main">
      <p role="status">Opening legislation…</p>
    </main>
  ) : (
    <Legislation match={match} />
  );
}

/** Legislation (Bills drawing): search, Session, Chamber and Status menus, and
 * the bill list, paged on the server. The Session menu lists the sessions the
 * server serves (`/sessions`), newest first with the current one at the top;
 * 1 held session is 1 option, and the menu stays. */
export function Legislation(_props: { match: RouteMatch }) {
  const location = useLocation();
  const here = location.pathname + location.search;
  const [address, setAddress] = useAddressState({
    q: '',
    session: '',
    chamber: '',
    status: '',
    page: '1',
  });
  const focusFirst = useRef(false);
  const [draft, setDraft, applySearch] = useLiveSearch(address.q, here, (q) => {
    focusFirst.current = false;
    setAddress({ q, page: '1' });
  });
  const page = pageNumber(address.page);

  const sessions = useRead<ServedSession[]>('sessions');
  const counts = useRead<ServedCounts>('finance/landing/counts');
  const current = sessions.data?.find((session) => session.is_current) ?? null;
  // The current session is the default, so its own slug in the address means the same view.
  const sessionValue = current && address.session === current.slug ? '' : address.session;
  const sessionOptions: Option<string>[] = (sessions.data ?? [])
    .slice()
    .sort((a, b) => Number(b.is_current) - Number(a.is_current))
    .map((session) => ({
      value: session.is_current ? '' : session.slug,
      label: sessionShortLabel(session),
    }));

  const filters = {
    q: address.q,
    session: sessionValue,
    chamber: address.chamber,
    status: address.status,
  };
  const list = useBillList(billsPath(filters, page));
  const total = list.shown?.total ?? null;
  const pages = billPages(total);
  const rows = list.shown?.rows ?? [];
  const shownFilters = new URLSearchParams(list.shown?.path.split('?')[1]);
  const shownQuery = shownFilters.get('q');
  const shownSession = shownFilters.get('session');
  const shownSessionRecord = shownSession
    ? sessions.data?.find((session) => session.slug === shownSession)
    : current;
  const shownSessionLabel = shownSessionRecord ? sessionShortLabel(shownSessionRecord) : null;
  const shownPage = Math.floor(Number(shownFilters.get('offset') ?? 0) / BILLS_PAGE_SIZE) + 1;
  const returningToLastPage = total !== null && total > 0 && shownPage > pages;

  // A page past the end (a stale link, or a search that now matches fewer)
  // opens the last page that exists rather than an empty list.
  useEffect(() => {
    if (list.own && list.own.total !== null && page > billPages(list.own.total)) {
      setAddress({ page: String(billPages(list.own.total)) });
    }
  }, [list.own, page, setAddress]);

  // Paging moves focus and the view to the first row once that page arrives.
  const listRef = useRef<HTMLUListElement>(null);
  useEffect(() => {
    if (!focusFirst.current || !list.own) return;
    focusFirst.current = false;
    const first = listRef.current?.querySelector<HTMLElement>('a, [tabindex]');
    first?.focus({ preventScroll: true });
    listRef.current?.scrollIntoView?.({ block: 'start' });
  }, [list.own]);

  function goTo(next: number) {
    if (!list.own || next < 1 || next > pages || next === page) return;
    focusFirst.current = true;
    setAddress({ page: String(next) });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    applySearch();
  }

  const filtered = sessionValue !== '' || address.chamber !== '' || address.status !== '';
  // A new Legislature holds no bills until its first are filed. With nothing
  // searched or filtered, say so and point to the last Legislature's bills.
  const previous = previousLegislatureSession(sessions.data ?? []);
  const newLegislatureEmpty =
    list.own?.total === 0 &&
    rows.length === 0 &&
    !shownQuery &&
    !filtered &&
    shownSessionRecord?.is_current &&
    previous;
  const copied = counts.data?.current_legislature_bills;
  const updated =
    copied?.state === 'reported' && copied.copied_at ? centralDateLabel(copied.copied_at) : null;

  return (
    <main id="main" className="f-page">
      <div className="f-content">
        <header>
          <h1 tabIndex={-1} className="f-page-title">
            Legislation
          </h1>
          <p className="lg-intro">
            Minnesota bills with their versions, actions, authors, committees and recorded roll
            calls
          </p>
        </header>
        <form role="search" onSubmit={submit} className="lg-search">
          <label htmlFor="bills-q" className="f-visually-hidden">
            Search bills
          </label>
          <input
            id="bills-q"
            type="search"
            className="f-field lg-search-field"
            value={draft}
            onChange={(event) => {
              focusFirst.current = false;
              setDraft(event.target.value);
            }}
            placeholder="Search bills"
            autoComplete="off"
          />
          <button type="submit" className="f-btn lg-search-submit">
            Search
          </button>
        </form>

        <div className="lg-menus">
          {sessionOptions.length > 0 && (
            <Dropdown
              name="Session"
              value={sessionValue}
              options={sessionOptions}
              onChange={(value) => setAddress({ session: value, page: '1' })}
            />
          )}
          <Dropdown
            name="Chamber"
            value={address.chamber}
            options={CHAMBERS}
            onChange={(value) => setAddress({ chamber: value, page: '1' })}
          />
          <Dropdown
            name="Status"
            value={address.status}
            options={STATUSES}
            onChange={(value) => setAddress({ status: value, page: '1' })}
          />
          {filtered && (
            <ClearAll
              onClick={() => setAddress({ session: '', chamber: '', status: '', page: '1' })}
            />
          )}
        </div>

        <div className="lg-results">
          {list.loading && <LoadingRows />}
          {list.failed && (
            <Refused onRetry={list.retry} retrying={list.pending}>
              Couldn’t load results. This is a problem on our side.
              {list.shown && ' Previous results are shown.'}
            </Refused>
          )}
          {(list.updating || returningToLastPage) && !list.failed && <Updating />}
          {list.shown && (
            <>
              <div aria-live="polite" className="f-count-line lg-count">
                {total !== null ? billCountLine(total, shownSessionLabel) : null}
                {shownQuery && `${total === null ? '' : ' · '}Matching “${shownQuery}”`}
              </div>
              {returningToLastPage ? null : rows.length === 0 && newLegislatureEmpty ? (
                <>
                  <Empty
                    title={`No ${shownSessionLabel} bills yet`}
                    next="New bills show here as soon as we collect them"
                  />
                  <button
                    type="button"
                    className="f-btn lg-previous-session"
                    onClick={() =>
                      setAddress({
                        session: newLegislatureEmpty.slug,
                        page: '1',
                      })
                    }
                  >
                    See {sessionShortLabel(newLegislatureEmpty)} bills
                  </button>
                </>
              ) : rows.length === 0 ? (
                <Empty title="No matching records" next="Try another name or bill number" />
              ) : (
                <>
                  <ul ref={listRef} className="lg-list">
                    {rows.map((bill) => (
                      <BillRow
                        key={bill.id}
                        bill={bill}
                        session={shownSessionLabel ?? billSession(bill.id)}
                        here={here}
                      />
                    ))}
                  </ul>
                  <p className="f-section-note lg-note">
                    Status and date are the latest recorded action from the Legislature. A vote
                    result differs from a bill’s eventual status.
                  </p>
                  {pages > 1 && (
                    <nav aria-label="Pages" className="lg-pager">
                      <button
                        type="button"
                        className="f-btn f-btn-secondary lg-pager-button"
                        aria-disabled={!list.own || shownPage <= 1 || undefined}
                        onClick={() => goTo(shownPage - 1)}
                      >
                        <Chevron />
                        Previous
                      </button>
                      <span aria-live="polite" className="lg-pager-line">
                        Page {shownPage.toLocaleString('en-US')} of {pages.toLocaleString('en-US')}
                      </span>
                      <button
                        type="button"
                        className="f-btn f-btn-secondary lg-pager-button lg-pager-next"
                        aria-disabled={!list.own || shownPage >= pages || undefined}
                        onClick={() => goTo(shownPage + 1)}
                      >
                        Next
                        <ChevronRight />
                      </button>
                    </nav>
                  )}
                </>
              )}
            </>
          )}
        </div>
      </div>
      <SourcesAndUpdates>
        <p className="f-sources-line">
          Minnesota Legislature · revisor.mn.gov
          {updated ? ` · ${together(`Updated ${updated}`)}` : ''}
        </p>
        <a
          href="https://www.revisor.mn.gov/bills/"
          target="_blank"
          rel="noopener noreferrer"
          className="f-dest f-sources-link"
        >
          <span>
            <WithArrow>Official source website</WithArrow>
          </span>
          <span className="f-visually-hidden"> (opens in a new tab)</span>
        </a>
      </SourcesAndUpdates>
    </main>
  );
}

function ChevronRight() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M9 5 L16 12 L9 19"
        stroke="currentColor"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function BillRow({
  bill,
  session,
  here,
}: {
  bill: BillListItem;
  session: string | null;
  here: string;
}) {
  const code = billCode(bill.file_type, bill.file_number, bill.id);
  const meta = [
    session,
    fileChamber(code),
    billStatus(bill.status_key, bill.current_status),
    // The date stays whole; a long status may still wrap.
    dayLabel(bill.latest_action_at) && together(dayLabel(bill.latest_action_at)!),
  ].filter(Boolean);
  const content = (
    <>
      {code && <span className="f-code lg-code">{code}</span>}
      <span className="lg-row-text">
        <span className="lg-row-title">{listedBillHeading(bill, code)}</span>
        {/* Each dot ends its line, so a wrapped fact never starts with one (eug-8). */}
        <span className="lg-row-meta">{meta.join('\u00a0· ')}</span>
      </span>
      <Arrow />
    </>
  );
  return (
    <li>
      {isBuilt('bill') ? (
        <Link to={withFrom(hrefFor('bill', { id: bill.id }), here)} className="lg-row">
          {content}
        </Link>
      ) : (
        <div className="lg-row">{content}</div>
      )}
      {!listedBillHasSummary(bill) && <BillSummaryUnavailable officialUrl={bill.official_url} />}
    </li>
  );
}
