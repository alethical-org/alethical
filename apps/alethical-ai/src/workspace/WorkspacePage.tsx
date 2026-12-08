import { hrefFor } from '../routes';
import { useEffect, useState } from 'react';
import { useResearchSession } from '../auth/session';
import { navigate, useLocation } from '../router';
import { returnTarget, withFrom } from '../returnContext';
import { BackLink } from '../ui/parts';
import {
  useWorkspace,
  useWrite,
  type ReportDetail,
  type ReportSummary,
  type SavedSearch,
  type InvestigationContext,
} from './api';
import { Report } from './Report';
import { AssemblyPage } from './actions';
import { Matter, Matters, Watchlist, Watchlists } from './groups';
import { day, LocalLink, Paged, scopeText, WorkspaceRow } from './pieces';
import { WorkspacePageNavigation } from './WorkspaceNav';
import './workspace.css';

type Page =
  'reports' | 'report' | 'saved-searches' | 'matters' | 'matter' | 'watchlists' | 'watchlist';
export function WorkspacePage({ page, id }: { page: Page; id?: string }) {
  const { canUseWorkspace, accessToken } = useResearchSession();
  const loc = useLocation();
  const parents = {
    report: { to: hrefFor('reports'), name: 'My Reports' },
    matter: { to: hrefFor('matters'), name: 'Clients and matters' },
    watchlist: { to: hrefFor('watchlists'), name: 'Watchlists' },
  };
  const back =
    returnTarget(loc.search) ??
    (page === 'report' || page === 'matter' || page === 'watchlist' ? parents[page] : null);
  const hasNav =
    canUseWorkspace && (page === 'report' || page === 'reports' || page === 'saved-searches');
  return (
    <main id="main" className={'f-page wk-page wk-' + page}>
      <div className={'f-content' + (hasNav ? ' wk-shell' : '')}>
        {hasNav && (
          <WorkspacePageNavigation
            active={page === 'saved-searches' ? 'saved-searches' : 'reports'}
            openReport={
              page === 'report' ||
              loc.searchParams.get('new') === '1' ||
              loc.searchParams.has('assemble')
            }
          />
        )}
        {!canUseWorkspace ? (
          <>
            {back && <BackLink {...back} />}
            <h1 tabIndex={-1}>Private workspace</h1>
            <p>Sign in with your individual account to open your saved work</p>
            <a href="/sign-in">Sign in</a>
          </>
        ) : (
          <div className="wk-content" key={accessToken + page + (id ?? '')}>
            {!hasNav && back && <BackLink {...back} />}
            {page === 'reports' ? (
              <>
                {loc.searchParams.has('assemble') ? (
                  <AssemblyPage id={loc.searchParams.get('assemble')!} />
                ) : loc.searchParams.get('new') === '1' ? (
                  <UnsavedReport />
                ) : (
                  <Reports />
                )}
              </>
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
  const params = new URLSearchParams({
    new: '1',
    ...(matterId ? { matter: matterId } : {}),
  });
  return (
    <LocalLink path={hrefFor('reports') + '?' + params} className="f-btn">
      New report
    </LocalLink>
  );
}

function UnsavedReport() {
  const loc = useLocation();
  const [title, setTitle] = useState('');
  const { write, busy, error } = useWrite();
  const matter = loc.searchParams.get('matter');
  return (
    <>
      <h1>New report</h1>
      <p className="wk-help">Not saved yet</p>
      <form
        onSubmit={async (event) => {
          event.preventDefault();
          const result = await write<ReportDetail>('reports', 'POST', {
            title: title.trim() || 'Untitled report',
            ...(matter ? { matter_id: matter } : {}),
          });
          if (result)
            navigate(withFrom(hrefFor('report', { id: result.id }), '/reports'), { replace: true });
        }}
      >
        <label className="wk-field">
          Report title
          <input
            className="f-field"
            value={title}
            maxLength={240}
            onChange={(e) => setTitle(e.target.value)}
          />
        </label>
        <div className="wk-actions">
          <button type="submit" className="f-btn" disabled={busy}>
            {busy ? 'Saving…' : 'Save draft'}
          </button>
          <LocalLink path={returnTarget(loc.search)?.to ?? '/reports'} from={false}>
            Cancel
          </LocalLink>
        </div>
        {error && <p role="alert">{error}</p>}
      </form>
    </>
  );
}
export function ReportRow({ report: r }: { report: ReportSummary }) {
  if (r.status === 'saved' && r.latest_version && r.versions?.length) {
    return (
      <div className="wk-snapshot-row">
        <div>
          <LocalLink path={hrefFor('report', { id: r.id }, { v: String(r.latest_version) })}>
            {r.title}
          </LocalLink>
          <small>
            {r.finding_count} {r.finding_count === 1 ? 'finding' : 'findings'}
          </small>
        </div>
        <div className="wk-version-list" aria-label={'Versions of ' + r.title}>
          {r.versions.map((entry) => (
            <LocalLink
              key={entry.version}
              path={hrefFor('report', { id: r.id }, { v: String(entry.version) })}
            >
              Version {entry.version} <span>As of {day(entry.as_of)}</span>
            </LocalLink>
          ))}
        </div>
      </div>
    );
  }
  return (
    <WorkspaceRow
      path={hrefFor(
        'report',
        { id: r.id },
        {
          v: r.status === 'saved' && r.latest_version ? String(r.latest_version) : null,
        },
      )}
      name={r.title}
      detail={r.finding_count + (r.finding_count === 1 ? ' finding' : ' findings')}
      trailing={
        (r.status === 'draft' ? 'Draft' : 'Version ' + r.latest_version) + ' · ' + day(r.updated_at)
      }
    />
  );
}
interface InvestigationEntry {
  id: string;
  kind: 'race' | 'investigation';
  context: InvestigationContext;
  saved_at: string;
  pick_count: number;
  first_pick: string | null;
  twins: number;
}

function investigationPosition(position: string, snapshot?: string) {
  const address = new URL(position, window.location.origin);
  address.searchParams.delete('savedInvestigation');
  if (!snapshot && address.pathname === '/investigate') {
    address.searchParams.delete('version');
    address.searchParams.delete('offset');
  }
  if (snapshot) address.searchParams.set('savedInvestigation', snapshot);
  return address.pathname + address.search;
}

function InvestigationRow({ item }: { item: InvestigationEntry }) {
  const { write, busy, error } = useWrite();
  const race = item.kind === 'race';
  const title = race
    ? String(item.context.scope.race || item.context.question)
    : item.context.question;
  const picked = item.pick_count + (item.pick_count === 1 ? ' row picked' : ' rows picked');
  const cue =
    item.twins > 1
      ? item.first_pick
        ? 'Picked: ' +
          item.first_pick +
          (item.pick_count > 1 ? ' and ' + (item.pick_count - 1) + ' more' : '')
        : scopeText(item.context)
      : '';
  const time = new Date(item.saved_at).toLocaleTimeString('en-US', {
    timeZone: 'America/Chicago',
    hour: 'numeric',
    minute: '2-digit',
    timeZoneName: 'short',
  });
  const saved = day(item.saved_at) + ', ' + time;
  return (
    <div className="wk-snapshot-row">
      <div>
        <LocalLink
          path={investigationPosition(item.context.position, race ? undefined : item.id)}
          ariaLabel={[race ? 'Open race' : 'Return to where you left off', title, cue, saved]
            .filter(Boolean)
            .join(' · ')}
        >
          {title}
        </LocalLink>
        <small>
          {race
            ? 'Followed race · since ' + day(item.saved_at)
            : [cue || picked, 'Saved ' + saved].join(' · ')}
        </small>
      </div>
      {race && (
        <button
          type="button"
          className="f-btn f-btn-secondary"
          disabled={busy}
          aria-label={'Stop following ' + title}
          onClick={() => void write('followed-races/' + item.id, 'DELETE')}
        >
          Stop following
        </button>
      )}
      {error && <span role="alert">{error}</span>}
    </div>
  );
}
function Reports() {
  const [deleted] = useState(() => window.history.state?.reportDeleted === true);
  useEffect(() => {
    if (deleted && window.history.state?.reportDeleted) {
      const state = { ...window.history.state };
      delete state.reportDeleted;
      window.history.replaceState(state, '');
    }
  }, [deleted]);
  return (
    <>
      <div className="wk-head">
        <h1 tabIndex={-1}>My Reports</h1>
      </div>
      {deleted && <p role="status">Report deleted</p>}
      <section className="wk-collection">
        <h2>Saved investigations</h2>
        <div className="wk-entry-list">
          <Paged<InvestigationEntry>
            resource="investigation-library"
            empty="No saved investigations yet"
            render={(item) => <InvestigationRow item={item} />}
          />
        </div>
      </section>
      {(['draft', 'saved'] as const).map((status) => (
        <section className="wk-collection" key={status}>
          <h2>{status === 'draft' ? 'Report drafts' : 'Dated reports'}</h2>
          <div className="wk-entry-list">
            <Paged<ReportSummary>
              resource="reports"
              filters={{ status }}
              empty={status === 'draft' ? 'No report drafts yet' : 'No dated reports yet'}
              render={(r) => <ReportRow report={r} />}
            />
          </div>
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
      <p className="wk-help">
        Each one reruns its question and filters on current records when you open it
      </p>
      <section className="wk-saved-list">
        <Paged<SavedSearch>
          key={generation}
          resource="saved-searches"
          empty="No saved searches yet"
          render={(s) => (
            <div className="wk-row">
              <div>
                <strong>“{s.context.question}”</strong>
                <small>{scopeText(s.context)}</small>
                <small>Saved {day(s.saved_at)}</small>
              </div>
              <div className="wk-actions">
                <LocalLink
                  path={investigationPosition(s.context.position)}
                  className="f-btn"
                  ariaLabel={'Run again: ' + s.context.question}
                >
                  Run again
                </LocalLink>
                <button
                  type="button"
                  disabled={busy}
                  className="f-btn f-btn-secondary"
                  aria-label={'Remove saved search: ' + s.context.question}
                  onClick={async () => {
                    const result = await write('saved-searches/' + s.id, 'DELETE');
                    if (result !== undefined) setGeneration((v) => v + 1);
                  }}
                >
                  Remove
                </button>
              </div>
            </div>
          )}
        />
        {error && <p role="alert">{error}</p>}
      </section>
    </>
  );
}
