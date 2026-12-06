import { hrefFor } from '../routes';
import { useState } from 'react';
import { useFinanceSession } from '../auth/session';
import { navigate, useLocation } from '../router';
import { returnTarget, withFrom } from '../returnContext';
import { BackLink } from '../ui/parts';
import { useWrite, type ReportDetail, type ReportSummary, type SavedSearch } from './api';
import { Report } from './Report';
import { Matter, Matters, Watchlist, Watchlists } from './groups';
import { day, LocalLink, Paged, scopeText } from './pieces';
import './workspace.css';

type Page =
  'reports' | 'report' | 'saved-searches' | 'matters' | 'matter' | 'watchlists' | 'watchlist';
export function WorkspacePage({ page, id }: { page: Page; id?: string }) {
  const { canEdit, accessToken } = useFinanceSession();
  const loc = useLocation(),
    back = returnTarget(loc.search);
  return (
    <main id="main" className="f-page wk-page">
      <div className="f-content">
        {back && <BackLink {...back} />}
        {!canEdit ? (
          <>
            <h1 tabIndex={-1}>Private workspace</h1>
            <p>Sign in with your individual account to open your saved work</p>
            <a href="/sign-in">Sign in</a>
          </>
        ) : (
          <div key={accessToken + page + (id ?? '')}>
            {page === 'reports' ? (
              <Reports />
            ) : page === 'report' && id ? (
              <Report id={id} />
            ) : page === 'saved-searches' ? (
              <Saved />
            ) : page === 'matters' ? (
              <Matters />
            ) : page === 'matter' && id ? (
              <Matter id={id} />
            ) : page === 'watchlists' ? (
              <Watchlists />
            ) : page === 'watchlist' && id ? (
              <Watchlist id={id} />
            ) : (
              <p>This record is not held</p>
            )}
          </div>
        )}
      </div>
    </main>
  );
}
export default WorkspacePage;

export function NewReport({ matterId }: { matterId?: string }) {
  const { write, busy, error } = useWrite(),
    loc = useLocation();
  return (
    <div>
      <button
        type="button"
        className="f-btn"
        disabled={busy}
        onClick={async () => {
          const r = await write<ReportDetail>('reports', 'POST', {
            title: 'Untitled report',
            ...(matterId ? { matter_id: matterId } : {}),
          });
          if (r) navigate(withFrom(hrefFor('report', { id: r.id }), loc.pathname + loc.search));
        }}
      >
        {busy ? 'Creating…' : 'New report'}
      </button>
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
export function ReportRow({ report: r }: { report: ReportSummary }) {
  return (
    <div className="wk-row">
      <div>
        <LocalLink path={hrefFor('report', { id: r.id })}>{r.title}</LocalLink>
        <small>
          {r.finding_count} {r.finding_count === 1 ? 'finding' : 'findings'}
        </small>
      </div>
      <span>
        {r.status === 'draft' ? 'Draft' : 'Version ' + r.latest_version} · {day(r.updated_at)}
      </span>
    </div>
  );
}
function Reports() {
  return (
    <>
      <div className="wk-head">
        <h1 tabIndex={-1}>My Reports</h1>
        <NewReport />
      </div>
      {(['draft', 'saved'] as const).map((status) => (
        <section className="wk-card" key={status}>
          <h2>{status === 'draft' ? 'Drafts' : 'Completed reports'}</h2>
          <Paged<ReportSummary>
            resource="reports"
            filters={{ status }}
            empty={status === 'draft' ? 'No drafts yet' : 'No reports yet'}
            render={(r) => <ReportRow report={r} />}
          />
        </section>
      ))}
    </>
  );
}
function Saved() {
  const { write, busy, error } = useWrite(),
    [generation, setGeneration] = useState(0);
  return (
    <>
      <h1 tabIndex={-1}>Saved searches</h1>
      <p>Open a search to rerun its question and filters on current records</p>
      <section className="wk-card">
        <Paged<SavedSearch>
          key={generation}
          resource="saved-searches"
          empty="No saved searches yet"
          render={(s) => (
            <div className="wk-row">
              <div>
                <LocalLink path={s.context.position}>{s.context.question}</LocalLink>
                <small>
                  {[scopeText(s.context), 'Saved ' + day(s.saved_at)].filter(Boolean).join(' · ')}
                </small>
              </div>
              <button
                type="button"
                disabled={busy}
                className="wk-text"
                aria-label={'Remove saved search ' + s.context.question}
                onClick={async () => {
                  const result = await write('saved-searches/' + s.id, 'DELETE');
                  if (result !== undefined) setGeneration((v) => v + 1);
                }}
              >
                Remove
              </button>
            </div>
          )}
        />
        {error && <p role="alert">{error}</p>}
      </section>
    </>
  );
}
