import { DirectorySaveSearch } from '../workspace/SaveSearch';
import { useEffect, useId, useRef, useState } from 'react';
import { apiPath, useRead } from '../api/read';
import { Link, navigate, useLocation } from '../router';
import { returnTarget, withFrom } from '../returnContext';
import { portableSourceUrl } from '../sourceLinks';
import { BackLink } from '../ui/parts';
import { useResearchSession } from '../auth/session';
import { WorkspaceNav } from '../workspace/WorkspaceNav';
import { useLiveSearch } from './useLiveSearch';
import '../pages/search.css';

type Match = {
  name: string;
  path: string;
  type: string;
  registration?: string;
  roles: { role: string; detail: string | null; source: string | null }[];
};
type Matches = {
  confirmed: Match[];
  printed: Match[];
  partial: boolean;
  more: boolean;
};

function readableMatch(match: Match) {
  return (
    typeof match?.name === 'string' &&
    typeof match.path === 'string' &&
    typeof match.type === 'string' &&
    (match.registration == null || typeof match.registration === 'string') &&
    Array.isArray(match.roles) &&
    match.roles.every(
      (role) =>
        typeof role?.role === 'string' &&
        (role.detail === null || typeof role.detail === 'string') &&
        (role.source === null || typeof role.source === 'string'),
    )
  );
}

export function RecordLookup({ dashboard = false }: { dashboard?: boolean }) {
  const location = useLocation();
  const position = location.pathname + location.search;
  const query = location.searchParams.get('q') ?? '';
  const field = useId();
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [submitted, submitNumber] = useState('');
  const printedHeading = useRef<HTMLHeadingElement>(null);
  function address(q: string) {
    const params = new URLSearchParams(location.search);
    if (q) params.set('q', q);
    else params.delete('q');
    return location.pathname + (params.size ? '?' + params : '');
  }
  const [draft, type, apply] = useLiveSearch(query, position, (q) =>
    navigate(address(q), { replace: true, preserveFocus: true }),
  );
  const path =
    query.trim().length >= 2
      ? apiPath(['finance', 'record-lookup'], {
          q: query,
          limit: dashboard ? 8 : 25,
        })
      : null;
  const read = useRead<Matches>(path, {
    sharePending: true,
    keepPrevious: true,
    acceptData: (data) =>
      Array.isArray(data?.confirmed) &&
      Array.isArray(data?.printed) &&
      data.confirmed.every(readableMatch) &&
      data.printed.every(readableMatch),
  });
  const data = path ? read.data : null;
  const answeredQuery = new URLSearchParams(read.dataPath?.split('?')[1]).get('q');
  const resultOrigin =
    answeredQuery !== null && read.dataPath !== path ? address(answeredQuery) : position;
  const current = read.dataPath === path && draft.trim() === query;
  const choices = current && data ? [...data.confirmed, ...data.printed].slice(0, 8) : [];
  const show = open && choices.length > 0;
  useEffect(() => {
    if (show && active >= 0) {
      document.getElementById(field + '-' + active)?.scrollIntoView?.({ block: 'nearest' });
    }
  }, [active, field, show]);
  useEffect(() => {
    if (!submitted || submitted !== query || !current || !data) return;
    const account = data.confirmed.find((r) => r.registration === submitted.replace(/^#/, ''));
    submitNumber('');
    if (account) navigate(withFrom(account.path, position));
    else if (dashboard)
      navigate(withFrom('/search?' + new URLSearchParams({ q: submitted }), position));
  }, [submitted, query, current, data, dashboard, position]);
  const Heading = dashboard ? 'h2' : 'h1';
  const back = returnTarget(location.search) ?? {
    to: '/home',
    name: 'Dashboard',
  };
  function results(rows: Match[], printed = false) {
    return (
      <ul className={printed ? 'lookup-printed' : 'lookup-matches'}>
        {rows.map((r) => (
          <li key={r.path} className={printed ? undefined : 'sr-family'}>
            <div className="lookup-match-head">
              <Link
                className="sr-name"
                data-return-key={r.path}
                to={withFrom(r.path, resultOrigin)}
              >
                {r.name}
              </Link>
              {!printed && (
                <span>
                  {r.type}
                  {r.registration && ' · #' + r.registration}
                </span>
              )}
            </div>
            {r.roles.length > 0 && (
              <ul className="lookup-roles">
                {r.roles.map((f, i) => (
                  <li key={i}>
                    <strong>{f.role}</strong>
                    <span>
                      {f.detail}
                      {f.source && (
                        <a className="lookup-citation" href={portableSourceUrl(f.source)}>
                          View source
                        </a>
                      )}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ul>
    );
  }
  return (
    <section
      className={dashboard ? 'record-lookup lookup-home' : 'record-lookup lookup-results'}
      aria-labelledby={field + '-title'}
    >
      {!dashboard && <BackLink {...back} />}
      <Heading id={field + '-title'} tabIndex={-1}>
        <label htmlFor={field}>Search all records</label>
      </Heading>
      <form
        className="lookup-form"
        role="search"
        onBlur={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false);
        }}
        onSubmit={(e) => {
          e.preventDefault();
          const q = draft.trim();
          if (!q) return;
          setOpen(false);
          apply(q);
          if (show && active >= 0 && choices[active]) {
            navigate(withFrom(choices[active].path, position));
            return;
          }
          if (/^#?\d+$/.test(q) && q.length >= 2) {
            submitNumber(q);
            return;
          }
          if (dashboard) navigate(withFrom('/search?' + new URLSearchParams({ q }), address(q)));
        }}
      >
        <div className="lookup-field">
          <input
            id={field}
            type="search"
            maxLength={200}
            autoComplete="off"
            className="f-field"
            role="combobox"
            enterKeyHint="search"
            aria-autocomplete="list"
            aria-expanded={Boolean(show)}
            aria-controls={show ? field + '-choices' : undefined}
            aria-activedescendant={show && active >= 0 ? field + '-' + active : undefined}
            placeholder="Person or organization name, or registration number"
            value={draft}
            onFocus={() => setOpen(true)}
            onChange={(e) => {
              type(e.target.value);
              setActive(-1);
              setOpen(true);
              submitNumber('');
            }}
            onKeyDown={(e) => {
              if (e.key === 'Escape') {
                e.preventDefault();
                setOpen(false);
                setActive(-1);
              }
              if (choices.length && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
                e.preventDefault();
                setOpen(true);
                setActive((n) =>
                  e.key === 'ArrowDown'
                    ? (n + 1) % choices.length
                    : n <= 0
                      ? choices.length - 1
                      : n - 1,
                );
              }
            }}
          />
          {show && (
            <ul
              className="lookup-options"
              aria-label="Suggestions"
              role="listbox"
              id={field + '-choices'}
            >
              {choices.map((r, i) => (
                <li
                  key={r.path}
                  id={field + '-' + i}
                  role="option"
                  aria-selected={active === i}
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => navigate(withFrom(r.path, position))}
                >
                  <strong>{r.name}</strong>{' '}
                  <small>
                    {r.type}
                    {r.registration && ' · #' + r.registration}
                  </small>
                </li>
              ))}
            </ul>
          )}
        </div>
        <button className="f-btn" type="submit">
          Search
        </button>
      </form>
      {path && (read.loading || read.updating) && <p role="status">Searching…</p>}
      {path && (read.failed || read.notFound || data?.partial) && (
        <p role="alert">
          Some records couldn’t load <button onClick={read.retry}>Try again</button>
        </p>
      )}
      {!dashboard && data && (
        <>
          {!current && <p role="status">Showing results for {answeredQuery}</p>}
          <div className="wk-search-count">
            {current && data.confirmed.length + data.printed.length > 0 && (
              <p role="status" className="lookup-status">
                {data.confirmed.length + data.printed.length}
                {data.more ? '+' : ''}{' '}
                {data.confirmed.length + data.printed.length === 1 && !data.more
                  ? 'result'
                  : 'results'}{' '}
                for “{query}”
              </p>
            )}
            {current && <DirectorySaveSearch title="Search all records" terms={query} />}
          </div>
          {data.confirmed.length > 0 && data.printed.length > 0 && (
            <a
              className="lookup-jump"
              href="#unconfirmed"
              onClick={() => printedHeading.current?.focus()}
            >
              Go to Identity unconfirmed · {data.printed.length}
            </a>
          )}
          {data.confirmed.length > 0 && results(data.confirmed)}
          {data.printed.length > 0 && (
            <>
              <h2 id="unconfirmed" ref={printedHeading} tabIndex={-1}>
                Identity unconfirmed · {data.printed.length}
              </h2>
              <p className="lookup-description">
                Names as printed on filings. Each stays separate from any person or organization
                until evidence shows who this is.
              </p>
              {results(data.printed, true)}
            </>
          )}
          {!data.confirmed.length && !data.printed.length && !data.partial && (
            <p>No matching records</p>
          )}
          {data.more && <p>Refine your search to see more specific matches</p>}
        </>
      )}
    </section>
  );
}
export function LookupPage() {
  const { canUseWorkspace } = useResearchSession();
  return (
    <main id="main" className="f-page lookup-page">
      <div className={'f-content' + (canUseWorkspace ? ' wk-shell' : '')}>
        {canUseWorkspace && <WorkspaceNav />}
        <RecordLookup />
      </div>
    </main>
  );
}
