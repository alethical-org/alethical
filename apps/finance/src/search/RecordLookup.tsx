import { useEffect, useId, useRef, useState } from 'react';
import { apiPath, useRead } from '../api/read';
import { Link, navigate, useLocation } from '../router';
import { returnTarget, withFrom } from '../returnContext';
import { portableSourceUrl } from '../sourceLinks';
import { BackLink } from '../ui/parts';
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
  });
  const data = path ? read.data : null;
  const current = read.dataPath === path && draft.trim() === query;
  const choices = current && data ? [...data.confirmed, ...data.printed].slice(0, 8) : [];
  const show = dashboard && open && choices.length > 0;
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
      <ul className="sr-list">
        {rows.map((r) => (
          <li key={r.path} className="sr-family">
            <Link className="sr-name" data-return-key={r.path} to={withFrom(r.path, position)}>
              {r.name}
            </Link>
            {!printed && (
              <p>
                {r.type}
                {r.registration && ' · #' + r.registration}
              </p>
            )}
            {r.roles.map((f, i) => (
              <div key={i}>
                {f.role}
                {f.detail && ' · ' + f.detail}
                {f.source && (
                  <>
                    {' '}
                    · <a href={portableSourceUrl(f.source)}>View source</a>
                  </>
                )}
              </div>
            ))}
          </li>
        ))}
      </ul>
    );
  }
  return (
    <section aria-labelledby={field + '-title'}>
      {!dashboard && <BackLink {...back} />}
      <Heading id={field + '-title'} tabIndex={-1}>
        <label htmlFor={field}>Search all records</label>
      </Heading>
      <form
        className="dashboard-search"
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
        <input
          id={field}
          type="search"
          maxLength={200}
          autoComplete="off"
          className="f-field"
          role={dashboard ? 'combobox' : undefined}
          aria-autocomplete={dashboard ? 'list' : undefined}
          aria-expanded={dashboard ? Boolean(show) : undefined}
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
            if (dashboard && choices.length && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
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
        <button className="f-btn" type="submit">
          Search
        </button>
        {show && (
          <ul
            className="dashboard-suggestions record-options"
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
      </form>
      {draft && (
        <button
          type="button"
          className="f-link"
          onClick={() => {
            type('');
            apply('');
            setOpen(false);
            submitNumber('');
          }}
        >
          Clear search
        </button>
      )}
      {path && (read.loading || read.updating) && <p role="status">Searching…</p>}
      {path && (read.failed || data?.partial) && (
        <p role="alert">
          Some records couldn’t load <button onClick={read.retry}>Try again</button>
        </p>
      )}
      {!dashboard && data && (
        <>
          {!current && (
            <p role="status">
              Showing results for {new URLSearchParams(read.dataPath?.split('?')[1]).get('q')}
            </p>
          )}
          {data.confirmed.length > 0 && data.printed.length > 0 && (
            <a href="#unconfirmed" onClick={() => printedHeading.current?.focus()}>
              Go to Identity unconfirmed · {data.printed.length}
              {data.more ? '+' : ''}
            </a>
          )}
          {results(data.confirmed)}
          {data.printed.length > 0 && (
            <>
              <h2 id="unconfirmed" ref={printedHeading} tabIndex={-1}>
                Identity unconfirmed
              </h2>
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
  return (
    <main id="main" className="f-page">
      <div className="f-content">
        <RecordLookup />
      </div>
    </main>
  );
}
