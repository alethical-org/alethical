import { WorkspaceSelect } from './WorkspaceSelect';
import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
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
import { day, Load, LocalLink, Paged, Source, WorkspaceRow } from './pieces';

const matterTypes = {
  client: 'Client',
  engagement: 'Engagement',
  campaign: 'Campaign',
  issue: 'Issue',
} as const;
function useWorkspaceForm() {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  function close() {
    setOpen(false);
    requestAnimationFrame(() => trigger.current?.focus());
  }
  return { open, show: () => setOpen(true), close, trigger };
}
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
      className="wk-card wk-name-form"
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
          <fieldset className="wk-type-options">
            <legend>Type</legend>
            {Object.entries(matterTypes).map(([key, label]) => (
              <label key={key}>
                <input
                  type="radio"
                  name="matter-type"
                  value={key}
                  checked={type === key}
                  onChange={() => setType(key as MatterSummary['type'])}
                />
                <span>{label}</span>
              </label>
            ))}
          </fieldset>
          {type !== 'client' && (
            <>
              <label className="wk-field">
                Client (optional)
                <WorkspaceSelect
                  value={parent}
                  onChange={setParent}
                  options={[
                    { value: '', label: 'None' },
                    ...options.map((client) => ({ value: client.id, label: client.name })),
                  ]}
                />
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
        <button type="button" className="f-btn f-btn-secondary" disabled={busy} onClick={done}>
          Cancel
        </button>
      </div>
    </form>
  );
}
export function Matters() {
  const { open, show, close, trigger } = useWorkspaceForm();
  return (
    <>
      <div className="wk-head">
        <h1 tabIndex={-1}>Clients and matters</h1>
        {!open && (
          <button type="button" className="f-btn" ref={trigger} onClick={show}>
            Create client or matter
          </button>
        )}
      </div>
      {open && <NameForm kind="matter" done={close} />}
      <section className="wk-entry-list">
        <Paged<MatterSummary>
          resource="matters"
          empty="No clients or matters yet"
          render={(m) => (
            <WorkspaceRow
              path={'/clients/' + m.id}
              name={m.name}
              detail={[
                m.report_count + (m.report_count === 1 ? ' report' : ' reports'),
                m.created_at && 'Created ' + day(m.created_at),
              ]
                .filter(Boolean)
                .join(' · ')}
              trailing={<span className="wk-kind">{matterTypes[m.type]}</span>}
            />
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
          <div className="wk-matter-type">
            <span className="wk-kind">{matterTypes[m.type]}</span>
          </div>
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
                    <WorkspaceRow
                      path={'/clients/' + child.id}
                      name={child.name}
                      trailing={matterTypes[child.type]}
                    />
                  </li>
                ))}
              </ul>
            </section>
          )}
          <div className="wk-detail-columns">
            <section className="wk-detail-section">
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
            <section className="wk-detail-section">
              <h2>Related research</h2>
              {m.saved_searches.length ? (
                <ul className="wk-list">
                  {m.saved_searches.map((s) => (
                    <li key={s.id}>
                      <WorkspaceRow path={s.context.position} name={s.context.question} />
                    </li>
                  ))}
                </ul>
              ) : (
                <p>No related research</p>
              )}
            </section>
          </div>
        </>
      )}
    </Load>
  );
}
export function Watchlists() {
  const { open, show, close, trigger } = useWorkspaceForm();
  return (
    <>
      <div className="wk-head">
        <h1 tabIndex={-1}>Watchlists</h1>
        {!open && (
          <button type="button" className="f-btn" ref={trigger} onClick={show}>
            Create watchlist
          </button>
        )}
      </div>
      {open && <NameForm kind="watch" done={close} />}
      <section className="wk-entry-list">
        <Paged<WatchSummary>
          resource="watchlists"
          empty="No watchlists yet"
          render={(w) => (
            <WorkspaceRow
              path={'/watchlists/' + w.id}
              name={w.name}
              detail={[
                w.subject_count + (w.subject_count === 1 ? ' subject' : ' subjects'),
                w.created_at && 'Created ' + day(w.created_at),
              ]
                .filter(Boolean)
                .join(' · ')}
            />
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
  const listId = useId();
  const [expanded, setExpanded] = useState(true);
  const [active, setActive] = useState(-1);
  const picker = useRef<HTMLDivElement>(null);
  const panelOpen = expanded && text.length >= 2;
  const [placement, setPlacement] = useState({ above: false, height: 240 });
  useLayoutEffect(() => {
    if (!panelOpen) return;
    const viewport = window.visualViewport;
    function fit() {
      const anchor = picker.current?.getBoundingClientRect();
      if (!anchor) return;
      const top = viewport?.offsetTop ?? 0;
      const bottom = top + (viewport?.height ?? window.innerHeight);
      const below = bottom - anchor.bottom - 8;
      const above = anchor.top - top - 8;
      const openAbove = below < 156 && above > below;
      const height = Math.max(0, Math.min(240, openAbove ? above : below));
      setPlacement((prev) =>
        prev.above === openAbove && prev.height === height ? prev : { above: openAbove, height },
      );
    }
    fit();
    window.addEventListener('scroll', fit, true);
    window.addEventListener('resize', fit);
    viewport?.addEventListener('resize', fit);
    viewport?.addEventListener('scroll', fit);
    return () => {
      window.removeEventListener('scroll', fit, true);
      window.removeEventListener('resize', fit);
      viewport?.removeEventListener('resize', fit);
      viewport?.removeEventListener('scroll', fit);
    };
  }, [panelOpen]);
  useEffect(() => {
    if (!panelOpen) return;
    function outside(event: PointerEvent) {
      if (!picker.current?.contains(event.target as Node)) setExpanded(false);
    }
    document.addEventListener('pointerdown', outside);
    return () => document.removeEventListener('pointerdown', outside);
  }, [panelOpen]);
  useEffect(() => {
    if (active >= 0)
      document.getElementById(listId + '-' + active)?.scrollIntoView({ block: 'nearest' });
  }, [active, listId]);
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
  async function choose(index: number) {
    const subject = options[index]?.ref;
    if (
      !subject ||
      busy ||
      watch.subjects.some((s) => s.id === subject.id && s.kind === subject.kind)
    )
      return;
    const saved = await write<WatchDetail>('watchlists/' + watch.id + '/subjects', 'POST', {
      subject,
      expected_revision: watch.revision,
    });
    if (saved) done();
  }
  return (
    <section className="wk-picker">
      <div
        className="wk-suggest"
        ref={picker}
        onBlur={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget)) setExpanded(false);
        }}
      >
        <label className="wk-field">
          Add subject
          <input
            className="f-field"
            type="search"
            role="combobox"
            autoFocus
            autoComplete="off"
            aria-autocomplete="list"
            aria-expanded={panelOpen}
            aria-controls={panelOpen ? listId : undefined}
            aria-activedescendant={panelOpen && active >= 0 ? listId + '-' + active : undefined}
            placeholder="Name or bill number"
            value={typed}
            onChange={(e) => {
              setTyped(e.target.value);
              setActive(-1);
              setExpanded(true);
            }}
            onFocus={() => setExpanded(true)}
            onKeyDown={(e) => {
              if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
                e.preventDefault();
                setExpanded(true);
                if (options.length)
                  setActive((i) =>
                    e.key === 'ArrowDown'
                      ? (i + 1) % options.length
                      : i <= 0
                        ? options.length - 1
                        : i - 1,
                  );
              }
              if (e.key === 'Enter') {
                e.preventDefault();
                if (panelOpen && active >= 0) void choose(active);
                else {
                  setQuery(text);
                  setExpanded(true);
                }
              }
              if (e.key === 'Escape') {
                e.preventDefault();
                if (panelOpen) {
                  setExpanded(false);
                  setActive(-1);
                } else done();
              }
            }}
          />
        </label>
        {panelOpen && (
          <div
            className="wk-suggest-panel"
            data-above={placement.above}
            style={{ maxHeight: placement.height }}
          >
            {(query !== text || read.loading) && <p role="status">Searching…</p>}
            {read.failed && (
              <p role="alert">
                Couldn’t load results{' '}
                <button type="button" className="wk-text" onClick={read.retry}>
                  Try again
                </button>
              </p>
            )}
            {!!read.data && read.data.q === text && !options.length && (
              <p role="status">No matching records</p>
            )}
            <ul id={listId} role="listbox" aria-label="Matching subjects" className="wk-list">
              {options.map((o, index) => {
                const already = watch.subjects.some(
                  (s) => s.id === o.ref!.id && s.kind === o.ref!.kind,
                );
                return (
                  <li key={o.href} role="presentation">
                    <button
                      id={listId + '-' + index}
                      type="button"
                      role="option"
                      aria-selected={active === index}
                      disabled={busy || already}
                      tabIndex={-1}
                      onMouseDown={(event) => event.preventDefault()}
                      onClick={() => void choose(index)}
                    >
                      <span>{o.name}</span>
                      <small>
                        {o.context}
                        {already ? ' · Added' : ''}
                      </small>
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
        )}
      </div>
      {error && <p role="alert">{error}</p>}
      <button className="f-btn f-btn-secondary" type="button" onClick={done}>
        Cancel
      </button>
    </section>
  );
}
export function Watchlist({ id }: { id: string }) {
  const read = useWorkspace<WatchDetail>('watchlists/' + id);
  const { open, show, close, trigger } = useWorkspaceForm();
  return (
    <Load read={read}>
      {(w) => (
        <>
          <h1 tabIndex={-1}>{w.name}</h1>
          <div className="wk-detail-columns">
            <section className="wk-detail-section">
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
            <section className="wk-detail-section">
              <div className="wk-head">
                <h2>Subjects</h2>
                {!open && (
                  <button
                    type="button"
                    className="f-btn f-btn-secondary"
                    ref={trigger}
                    onClick={show}
                  >
                    Add subject
                  </button>
                )}
              </div>
              {open && <SubjectPicker watch={w} done={close} />}
              {w.subjects.length ? (
                <ul className="wk-list">
                  {w.subjects.map((s) => (
                    <li key={s.kind + s.id}>
                      <WorkspaceRow path={s.path} name={s.label} detail={s.kind} />
                    </li>
                  ))}
                </ul>
              ) : (
                <p>No subjects yet</p>
              )}
            </section>
          </div>
        </>
      )}
    </Load>
  );
}
