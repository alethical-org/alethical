import { useEffect, useRef, useState, type KeyboardEvent } from 'react';
import { useFinanceSession } from '../auth/session';
import { examples, validCategory, type Category } from '../investigation/dashboardMatches';
import { browse, investigate } from '../investigation/navigation';
import { withFrom } from '../returnContext';
import { Link, navigate, useLocation } from '../router';
import { useInvestigationMatches } from '../investigation/useInvestigationMatches';
import { useWorkspace, type WorkspaceSummary } from '../workspace/api';
import { WorkspaceNav } from '../workspace/WorkspaceNav';
import '../investigation/investigation.css';
import '../investigation/discovery.css';

export function FinanceHome() {
  const loc = useLocation();
  const query = loc.searchParams.get('q') ?? '';
  const typed = query.trim();
  const position = loc.pathname + loc.search;
  const chosen = validCategory(loc.searchParams.get('cat'));
  const { canUseWorkspace } = useFinanceSession();
  const activity = useWorkspace<WorkspaceSummary>(canUseWorkspace ? 'summary' : null);
  const [debounced, setDebounced] = useState(typed);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(typed), 140);
    return () => window.clearTimeout(timer);
  }, [typed]);
  const result = useInvestigationMatches(typed, typed === debounced);
  const { unavailable, answered } = result;
  const busy = typed.length >= 2 && (typed !== debounced || result.busy);
  const active =
    chosen && (busy || unavailable || result.categories.includes(chosen)) ? chosen : undefined;
  const rows = result.rows.filter((row) => !active || row.category === active).slice(0, 6);
  const showKinds = new Set(rows.map((r) => r.label)).size > 1;
  const field = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLUListElement>(null);
  function change(q: string, cat?: Category) {
    const params = new URLSearchParams(loc.search);
    if (q) params.set('q', q);
    else params.delete('q');
    if (q.trim() && cat) params.set('cat', cat);
    else params.delete('cat');
    navigate(loc.pathname + (params.size ? '?' + params : ''), {
      replace: true,
      preserveFocus: true,
    });
  }
  useEffect(() => {
    if (chosen && !active && !busy && !unavailable && answered) change(query);
  }, [chosen, active, busy, unavailable, answered]);
  function move(event: KeyboardEvent, index: number) {
    const links = list.current?.querySelectorAll<HTMLAnchorElement>('a');
    if (event.key === 'Escape' && index >= 0) {
      event.preventDefault();
      field.current?.focus();
      return;
    }
    if (!links?.length || !['ArrowDown', 'ArrowUp'].includes(event.key)) return;
    event.preventDefault();
    if (event.key === 'ArrowUp' && index === 0) field.current?.focus();
    else
      links[(index + (event.key === 'ArrowDown' ? 1 : -1) + links.length) % links.length]?.focus();
  }
  return (
    <main id="main" className="f-page inv-main discovery-home">
      <div className="inv-home">
        <section className="dashboard-question" aria-labelledby="home-heading">
          <h1 id="home-heading" tabIndex={-1}>
            <label htmlFor="home-search">What are you investigating?</label>
          </h1>
          <form
            role="search"
            className="f-home-search"
            onSubmit={(e) => {
              e.preventDefault();
              if (typed) navigate(withFrom(investigate(typed, active), position));
              else field.current?.focus();
            }}
          >
            <input
              ref={field}
              id="home-search"
              type="search"
              className="f-field f-home-field"
              value={query}
              autoComplete="off"
              maxLength={200}
              enterKeyHint="search"
              onChange={(e) => change(e.target.value, chosen)}
              onKeyDown={(e) => move(e, -1)}
            />
            <button type="submit" className="f-btn f-home-submit">
              Search
            </button>
          </form>
          {!typed ? (
            <section className="inv-examples">
              <h2>Explore Minnesota campaign money</h2>
              <div className="inv-links">
                {examples.map((q) => (
                  <Link key={q} to={withFrom(investigate(q), position)}>
                    {q}
                  </Link>
                ))}
              </div>
            </section>
          ) : (
            <>
              {!!result.categories.length && (
                <div
                  className="dashboard-categories"
                  role="group"
                  aria-labelledby="home-categories"
                >
                  <h2 id="home-categories">Narrow to (optional)</h2>
                  <div>
                    {result.categories.map((c) => (
                      <button
                        key={c}
                        type="button"
                        aria-pressed={active === c}
                        onClick={() => change(query, active === c ? undefined : c)}
                      >
                        {c}
                      </button>
                    ))}
                  </div>
                </div>
              )}
              {!!rows.length && (
                <section className="dashboard-matches">
                  <h2>Matches</h2>
                  <ul ref={list}>
                    {rows.map((r, i) => (
                      <li key={r.href}>
                        <Link
                          to={withFrom(r.href, position)}
                          data-return-key={r.href}
                          data-kind={showKinds || undefined}
                          onKeyDown={(e) => move(e, i)}
                        >
                          {showKinds && <small>{r.label}</small>}
                          <span>
                            <strong>{r.name}</strong>
                            {r.context && <small>{r.context}</small>}
                          </span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                </section>
              )}
              <div aria-live="polite" className="dashboard-notice">
                {busy ? (
                  'Searching…'
                ) : unavailable ? (
                  <>
                    {rows.length ? 'Some suggestions couldn’t load' : 'Suggestions couldn’t load'}{' '}
                    <button type="button" className="f-link" onClick={result.retry}>
                      Try again
                    </button>
                  </>
                ) : !rows.length ? (
                  active ? (
                    `No ${active.toLowerCase()} matches yet. Press Enter to search “${typed}” within ${active}`
                  ) : (
                    `No matches yet. Press Enter to search every record for “${typed}”`
                  )
                ) : (
                  <span className="f-visually-hidden">
                    {rows.length} {rows.length === 1 ? 'match' : 'matches'}
                  </span>
                )}
              </div>
            </>
          )}
        </section>
        {canUseWorkspace && (
          <WorkspaceNav variant="dashboard" counts={activity.data ?? undefined} />
        )}
        <nav className="inv-browse" aria-labelledby="browse-label">
          <h2 id="browse-label">Browse Minnesota</h2>
          <div className="inv-links">
            {browse.map(([label, to]) => (
              <Link key={label} to={withFrom(to, position)}>
                {label}
              </Link>
            ))}
          </div>
        </nav>
        {activity.failed && canUseWorkspace && (
          <button className="f-btn f-btn-secondary dashboard-retry" onClick={activity.retry}>
            Retry loading your workspace
          </button>
        )}
      </div>
    </main>
  );
}
