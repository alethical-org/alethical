import { useEffect, useState } from 'react';
import { apiPath, useRead } from '../api/read';
import { useLocation, navigate } from '../router';
import { withFrom } from '../returnContext';
import { matchRoute } from '../routes';
import { suggestionGroups, type SuggestionsAnswer } from '../search/suggestions';
import {
  collectionPath,
  useWorkspace,
  useWrite,
  type Collection,
  type MatterDetail,
  type MatterSummary,
  type SubjectRef,
  type WatchDetail,
  type WatchSummary,
} from './api';
import { NewReport, ReportRow } from './WorkspacePage';
import { day, Load, LocalLink, Paged, Source } from './pieces';

const matterTypes = {
  client: 'Client',
  engagement: 'Engagement',
  campaign: 'Campaign',
  issue: 'Issue',
} as const;
function NameForm({ kind, done }: { kind: 'matter' | 'watch'; done: () => void }) {
  const [name, setName] = useState(''),
    [type, setType] = useState<MatterSummary['type']>('client'),
    [parent, setParent] = useState('');
  const [cursor, setCursor] = useState<string | null>(null),
    [earlier, setEarlier] = useState<MatterSummary[]>([]);
  const clients = useWorkspace<Collection<MatterSummary>>(
    kind === 'matter' && type !== 'client' ? collectionPath('matters', cursor) : null,
  );
  const options = [...earlier, ...(clients.data?.items ?? [])].filter((c) => c.type === 'client');
  const { write, busy, error } = useWrite(),
    loc = useLocation();
  return (
    <form
      className="wk-card"
      onSubmit={async (e) => {
        e.preventDefault();
        if (!name.trim()) return;
        const r = await write<{ id: string }>(
          kind === 'matter' ? 'matters' : 'watchlists',
          'POST',
          kind === 'matter'
            ? {
                name: name.trim(),
                type,
                parent_client_id: type === 'client' ? null : parent || null,
              }
            : { name: name.trim() },
        );
        if (r)
          navigate(
            withFrom(
              (kind === 'matter' ? '/clients/' : '/watchlists/') + r.id,
              loc.pathname + loc.search,
            ),
          );
      }}
    >
      <h2>{kind === 'matter' ? 'Create client or matter' : 'Create watchlist'}</h2>
      <label className="wk-field">
        Name
        <input
          className="f-field"
          required
          maxLength={240}
          autoFocus
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
      </label>
      {kind === 'matter' && (
        <>
          <label className="wk-field">
            Type
            <select
              className="f-field"
              value={type}
              onChange={(e) => setType(e.target.value as MatterSummary['type'])}
            >
              {Object.entries(matterTypes).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          {type !== 'client' && (
            <>
              <label className="wk-field">
                Client (optional)
                <select
                  className="f-field"
                  value={parent}
                  onChange={(e) => setParent(e.target.value)}
                >
                  <option value="">None</option>
                  {options.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </label>
              {clients.failed && (
                <button type="button" onClick={clients.retry}>
                  Try loading clients again
                </button>
              )}
              {clients.data?.next_cursor && (
                <button
                  type="button"
                  onClick={() => {
                    setEarlier(options);
                    setCursor(clients.data!.next_cursor);
                  }}
                >
                  More clients
                </button>
              )}
            </>
          )}
        </>
      )}
      {error && <p role="alert">{error}</p>}
      <div className="wk-actions">
        <button className="f-btn" disabled={busy}>
          {busy ? 'Creating…' : 'Create'}
        </button>
        <button type="button" className="f-btn-secondary" disabled={busy} onClick={done}>
          Cancel
        </button>
      </div>
    </form>
  );
}
export function Matters() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <div className="wk-head">
        <h1 tabIndex={-1}>Clients and matters</h1>
        {!open && (
          <button type="button" className="f-btn" onClick={() => setOpen(true)}>
            Create client or matter
          </button>
        )}
      </div>
      {open && <NameForm kind="matter" done={() => setOpen(false)} />}
      <section className="wk-card">
        <Paged<MatterSummary>
          resource="matters"
          empty="No clients or matters yet"
          render={(m) => (
            <div className="wk-row">
              <LocalLink path={'/clients/' + m.id}>{m.name}</LocalLink>
              <small>{matterTypes[m.type]}</small>
            </div>
          )}
        />
      </section>
    </>
  );
}
export function Matter({ id }: { id: string }) {
  const read = useWorkspace<MatterDetail>('matters/' + id);
  return (
    <Load read={read}>
      {(m) => (
        <>
          <small>{matterTypes[m.type]}</small>
          <div className="wk-head">
            <h1 tabIndex={-1}>{m.name}</h1>
            <NewReport matterId={id} />
          </div>
          {m.children.length > 0 && (
            <section className="wk-card">
              <h2>Matters</h2>
              <ul className="wk-list">
                {m.children.map((child) => (
                  <li key={child.id}>
                    <LocalLink path={'/clients/' + child.id}>{child.name}</LocalLink> ·{' '}
                    {matterTypes[child.type]}
                  </li>
                ))}
              </ul>
            </section>
          )}
          <section className="wk-card">
            <h2>Related reports</h2>
            {m.reports.length ? (
              <ul className="wk-list">
                {m.reports.map((r) => (
                  <li key={r.id}>
                    <ReportRow report={r} />
                  </li>
                ))}
              </ul>
            ) : (
              <p>No related reports</p>
            )}
          </section>
          <section className="wk-card">
            <h2>Related research</h2>
            {m.saved_searches.length ? (
              <ul className="wk-list">
                {m.saved_searches.map((s) => (
                  <li key={s.id}>
                    <LocalLink path={s.context.position}>{s.context.question}</LocalLink>
                  </li>
                ))}
              </ul>
            ) : (
              <p>No related research</p>
            )}
          </section>
        </>
      )}
    </Load>
  );
}
export function Watchlists() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <div className="wk-head">
        <h1 tabIndex={-1}>Watchlists</h1>
        {!open && (
          <button type="button" className="f-btn" onClick={() => setOpen(true)}>
            Create watchlist
          </button>
        )}
      </div>
      {open && <NameForm kind="watch" done={() => setOpen(false)} />}
      <section className="wk-card">
        <Paged<WatchSummary>
          resource="watchlists"
          empty="No watchlists yet"
          render={(w) => (
            <div className="wk-row">
              <LocalLink path={'/watchlists/' + w.id}>{w.name}</LocalLink>
              <span>
                {w.subject_count} {w.subject_count === 1 ? 'subject' : 'subjects'}
              </span>
            </div>
          )}
        />
      </section>
    </>
  );
}
function subjectRef(path: string): SubjectRef | null {
  const url = new URL(path, window.location.origin),
    match = matchRoute(url.pathname);
  if (!match) return null;
  const k = match.route.name;
  if (k === 'payments-under-name')
    return {
      kind: url.searchParams.get('role') === 'donor' ? 'donor' : 'payee',
      id: match.params.query,
    };
  if (
    ['legislator', 'candidate', 'committee', 'lobbyist', 'principal', 'bill'].includes(k) &&
    match.params.id
  )
    return { kind: k as SubjectRef['kind'], id: match.params.id };
  return null;
}
function SubjectPicker({ watch, done }: { watch: WatchDetail; done: () => void }) {
  const [typed, setTyped] = useState(''),
    [query, setQuery] = useState('');
  const text = typed.trim();
  useEffect(() => {
    const timer = setTimeout(() => setQuery(text), 140);
    return () => clearTimeout(timer);
  }, [text]);
  const path =
    text.length >= 2 && text === query
      ? apiPath(['finance', 'suggestions'], { q: query, request_id: 'watch' })
      : null;
  const read = useRead<SuggestionsAnswer>(path);
  const { write, busy, error } = useWrite();
  const options =
    read.data && read.data.q === text
      ? suggestionGroups(read.data)
          .flatMap((g) => g.rows.map((r) => ({ ...r, ref: subjectRef(r.href) })))
          .filter((r) => r.ref)
      : [];
  return (
    <section className="wk-picker">
      <label className="wk-field">
        Find a subject
        <input
          className="f-field"
          autoFocus
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault();
              setQuery(text);
            }
            if (e.key === 'Escape') done();
          }}
        />
      </label>
      {path && read.loading && <p role="status">Searching…</p>}
      {read.failed && (
        <p role="alert">
          Couldn’t load results{' '}
          <button type="button" onClick={read.retry}>
            Try again
          </button>
        </p>
      )}
      {!!read.data && read.data.q === text && !options.length && <p>No matching records</p>}
      <ul className="wk-list">
        {options.map((o) => {
          const already = watch.subjects.some((s) => s.id === o.ref!.id && s.kind === o.ref!.kind);
          return (
            <li key={o.href}>
              <button
                type="button"
                className="wk-text"
                disabled={busy || already}
                onClick={async () => {
                  const w = await write<WatchDetail>(
                    'watchlists/' + watch.id + '/subjects',
                    'POST',
                    { subject: o.ref, expected_revision: watch.revision },
                  );
                  if (w) done();
                }}
              >
                {o.name}
              </button>
              <small>
                {o.context}
                {already ? ' · Added' : ''}
              </small>
            </li>
          );
        })}
      </ul>
      {error && <p role="alert">{error}</p>}
      <button className="f-btn-secondary" type="button" onClick={done}>
        Cancel
      </button>
    </section>
  );
}
export function Watchlist({ id }: { id: string }) {
  const read = useWorkspace<WatchDetail>('watchlists/' + id),
    [open, setOpen] = useState(false);
  return (
    <Load read={read}>
      {(w) => (
        <>
          <h1 tabIndex={-1}>{w.name}</h1>
          <section className="wk-card">
            <h2>Updates</h2>
            {w.updates.length ? (
              <ul className="wk-list">
                {w.updates.map((u, i) => (
                  <li key={i}>
                    <LocalLink path={u.path}>{u.title}</LocalLink> · {day(u.observed_at)}
                    <Source citation={u.citation} />
                  </li>
                ))}
              </ul>
            ) : (
              !w.gaps.length && <p>No new updates</p>
            )}
            {w.gaps.map((g) => (
              <p key={g}>{g}</p>
            ))}
          </section>
          <section className="wk-card">
            <div className="wk-head">
              <h2>Subjects</h2>
              {!open && (
                <button type="button" className="f-btn-secondary" onClick={() => setOpen(true)}>
                  Add subject
                </button>
              )}
            </div>
            {open && <SubjectPicker watch={w} done={() => setOpen(false)} />}
            {w.subjects.length ? (
              <ul className="wk-list">
                {w.subjects.map((s) => (
                  <li key={s.kind + s.id}>
                    <LocalLink path={s.path}>{s.label}</LocalLink>
                    <small>{s.kind}</small>
                  </li>
                ))}
              </ul>
            ) : (
              <p>No subjects yet</p>
            )}
          </section>
        </>
      )}
    </Load>
  );
}
