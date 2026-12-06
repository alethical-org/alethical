import { hrefFor } from '../routes';
import { useEffect, useId, useRef, useState } from 'react';

import { useFinanceSession } from '../auth/session';
import { Link } from '../router';
import { withFrom } from '../returnContext';
import {
  collectionPath,
  useWorkspace,
  useWrite,
  type Collection,
  type FindingChoice,
  type InvestigationContext,
  type ReportDetail,
  type ReportSummary,
  type SavedSearch,
  type Selection,
} from './api';
import './workspace.css';

export type { FindingChoice, InvestigationContext } from './api';

export interface KeepProps {
  context: InvestigationContext;
  sourceVersion: string;
  findings: FindingChoice[];
  allFilteredCount?: number;
}
interface KeptGroup {
  context: InvestigationContext;
  sourceVersion: string;
  findings: FindingChoice[];
}
let keptOwner: string | null = null;
const kept = new Map<string, KeptGroup>();
function keyOf(context: InvestigationContext, version: string) {
  return JSON.stringify([context.position, context.scope, version]);
}

export function SaveSearch({
  context,
  matterId,
}: {
  context: InvestigationContext;
  matterId?: string;
}) {
  const session = useFinanceSession();
  const { write, busy, error } = useWrite();
  const [saved, setSaved] = useState('');
  const key = JSON.stringify([session.accessToken, context, matterId]);
  if (!session.canEdit) return null;
  return (
    <div className="wk-inline">
      <button
        type="button"
        className="f-btn-secondary"
        disabled={busy || key === saved}
        onClick={async () => {
          const result = await write<SavedSearch>('saved-searches', 'POST', {
            context,
            ...(matterId ? { matter_id: matterId } : {}),
          });
          if (result) setSaved(key);
        }}
      >
        {busy ? 'Saving…' : key === saved ? 'Search saved' : 'Save search'}
      </button>
      {error && <span role="alert">{error}</span>}
    </div>
  );
}

export function KeepFindings(props: KeepProps) {
  return <ReportAction {...props} progress={false} />;
}
export function SaveProgress(props: KeepProps) {
  return <ReportAction {...props} progress />;
}

function ReportAction({
  context,
  sourceVersion,
  findings,
  allFilteredCount,
  progress,
}: KeepProps & { progress: boolean }) {
  const { canEdit, accessToken } = useFinanceSession();
  const key = keyOf(context, sourceVersion);
  const [open, setOpen] = useState<'selected' | 'all_filtered' | null>(null);
  const [saved, setSaved] = useState<{
    id: string;
    title: string;
    key: string;
    owner: string | null;
  } | null>(null);
  const opener = useRef<HTMLButtonElement | null>(null);
  useEffect(() => {
    if (accessToken !== keptOwner || !canEdit) {
      kept.clear();
      keptOwner = accessToken;
    }
    if (!canEdit || progress) return;
    if (findings.length) kept.set(key, { context, sourceVersion, findings });
    else kept.delete(key);
  }, [accessToken, canEdit, context, findings, key, progress, sourceVersion]);
  if (!canEdit) return null;
  const older =
    keptOwner === accessToken
      ? [...kept.entries()].filter(([k]) => k !== key).map(([, group]) => group)
      : [];
  const olderCount = older.reduce((count, group) => count + group.findings.length, 0);
  const current = { context, sourceVersion, findings };
  function launch(mode: 'selected' | 'all_filtered', button: HTMLButtonElement) {
    opener.current = button;
    setOpen(mode);
    setSaved(null);
  }
  const close = () => {
    setOpen(null);
    opener.current?.focus();
  };
  return (
    <div className="wk-actions">
      {(progress || findings.length > 0 || olderCount > 0) && (
        <button
          type="button"
          className={progress ? 'f-btn-secondary' : 'f-btn'}
          onClick={(e) => launch('selected', e.currentTarget)}
        >
          {progress
            ? 'Save progress'
            : findings.length
              ? 'Add to My Reports (' + findings.length + ')'
              : 'Add kept findings (' + olderCount.toLocaleString('en-US') + ')'}
        </button>
      )}
      {!progress &&
        allFilteredCount !== undefined &&
        allFilteredCount > 0 &&
        allFilteredCount !== findings.length && (
          <button
            type="button"
            className="f-btn-secondary"
            onClick={(e) => launch('all_filtered', e.currentTarget)}
          >
            Add all filtered results ({allFilteredCount.toLocaleString('en-US')})
          </button>
        )}
      {open && (
        <DraftPicker
          key={key + accessToken}
          mode={open}
          current={current}
          older={older}
          count={allFilteredCount ?? 0}
          progress={progress}
          close={close}
          done={(r) => {
            setSaved({ id: r.id, title: r.title, key, owner: accessToken });
            close();
          }}
        />
      )}
      {saved?.key === key && saved.owner === accessToken && (
        <div role="status" className="wk-notice">
          Saved to {saved.title}{' '}
          <Link to={withFrom(hrefFor('report', { id: saved.id }), context.position)}>
            Open draft
          </Link>
          <button type="button" onClick={() => setSaved(null)} aria-label="Dismiss confirmation">
            Close
          </button>
        </div>
      )}
    </div>
  );
}

function DraftPicker({
  mode,
  current,
  older,
  count,
  progress,
  close,
  done,
}: {
  mode: 'selected' | 'all_filtered';
  current: KeptGroup;
  older: KeptGroup[];
  count: number;
  progress: boolean;
  close: () => void;
  done: (r: ReportDetail) => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const headingId = useId();
  const [cursor, setCursor] = useState<string | null>(null);
  const drafts = useWorkspace<Collection<ReportSummary>>(
    collectionPath('reports', cursor, { status: 'draft' }),
  );
  const [earlier, setEarlier] = useState<ReportSummary[]>([]);
  const list = [
    ...new Map([...earlier, ...(drafts.data?.items ?? [])].map((r) => [r.id, r])).values(),
  ];
  const [destination, setDestination] = useState('new');
  const [editedTitle, setTitle] = useState<string | null>(null);
  const groups = [current, ...older];
  const [checked, setChecked] = useState<Set<string>>(
    () => new Set(current.findings.map((f) => '0:' + f.id)),
  );
  const [whole, setWhole] = useState(true);
  const { apiBaseUrl, accessToken } = useFinanceSession();
  const { write, busy: writing, error } = useWrite();
  const preparation = useRef<AbortController | null>(null);
  const preparedSet = useRef<{ key: string; id: string } | null>(null);
  const [preparing, setPreparing] = useState(false);
  const [prepareError, setPrepareError] = useState('');
  const busy = preparing || writing;
  useEffect(() => () => preparation.current?.abort(), [accessToken]);
  const initial = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    const el = ref.current;
    el?.showModal();
    initial.current?.focus();
    return () => {
      el?.close();
    };
  }, []);
  const toggle = (key: string) =>
    setChecked((old) => {
      const next = new Set(old);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  const selections: Selection[] = [];
  groups.forEach((g, i) => {
    const base = { context: g.context, source_version: g.sourceVersion };
    if (i === 0 && mode === 'all_filtered') {
      if (whole) selections.push({ ...base, mode: 'all_filtered' });
      return;
    }
    const ids = g.findings.filter((f) => checked.has(i + ':' + f.id)).map((f) => f.id);
    if (ids.length) selections.push({ ...base, mode: 'selected', ids });
  });
  const num = selections.reduce((n, s) => n + (s.mode === 'selected' ? s.ids.length : count), 0);
  const title =
    editedTitle ??
    ((progress ? current.context.question : selections[0]?.context.question) || 'Untitled report');
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if ((!num && !progress) || !drafts.data || busy) return;
    const target = list.find((r) => r.id === destination);
    if (destination !== 'new' && !target) return;
    if (preparation.current || !accessToken) return;
    setPrepareError('');
    const large = count > 1000 && selections.find((s) => s.mode === 'all_filtered');
    if (large && large.mode === 'all_filtered') {
      const setKey = keyOf(large.context, large.source_version);
      if (preparedSet.current?.key !== setKey) {
        const controller = new AbortController();
        preparation.current = controller;
        setPreparing(true);
        try {
          const { prepareEvidenceSet } = await import('./bulkEvidence');
          if (controller.signal.aborted) return;
          const id = await prepareEvidenceSet(
            apiBaseUrl,
            accessToken,
            large.context,
            large.source_version,
            controller.signal,
          );
          if (controller.signal.aborted) return;
          preparedSet.current = { key: setKey, id };
        } catch (e) {
          if (!controller.signal.aborted)
            setPrepareError(
              e instanceof Error ? e.message : 'Couldn’t save the filtered records. Try again',
            );
          return;
        } finally {
          if (!controller.signal.aborted) setPreparing(false);
          preparation.current = null;
        }
      }
      large.evidence_set_id = preparedSet.current.id;
    }
    const payload = target
      ? {
          expected_revision: target.revision,
          contexts: progress ? [current.context] : selections.map((s) => s.context),
          add_groups: selections,
        }
      : {
          title: title.trim() || 'Untitled report',
          contexts: progress ? [current.context] : selections.map((s) => s.context),
          groups: selections,
        };
    const r = await write<ReportDetail>(
      target ? 'reports/' + target.id + '/draft' : 'reports',
      target ? 'PUT' : 'POST',
      payload,
    );
    if (r) done(r);
  }
  return (
    <dialog
      ref={ref}
      aria-labelledby={headingId}
      className="wk-dialog"
      onCancel={(e) => {
        e.preventDefault();
        if (!writing) close();
      }}
      onClick={(e) => {
        if (e.target === ref.current && !writing) {
          const b = ref.current.getBoundingClientRect();
          if (
            e.clientX < b.left ||
            e.clientX > b.right ||
            e.clientY < b.top ||
            e.clientY > b.bottom
          )
            close();
        }
      }}
    >
      <form onSubmit={submit}>
        <h2 ref={initial} tabIndex={-1} id={headingId}>
          {progress ? 'Save progress' : 'Add to My Reports'}
        </h2>
        {groups.map((g, i) =>
          !g.findings.length && (i > 0 || mode !== 'all_filtered') ? null : (
            <fieldset className="wk-choicegroup" key={keyOf(g.context, g.sourceVersion)}>
              <legend>{g.context.question}</legend>
              {i === 0 && mode === 'all_filtered' ? (
                <label className="wk-check">
                  <input type="checkbox" checked={whole} onChange={() => setWhole((v) => !v)} />
                  All {count.toLocaleString('en-US')} filtered records
                </label>
              ) : (
                g.findings.map((f) => (
                  <label className="wk-check" key={f.id}>
                    <input
                      type="checkbox"
                      checked={checked.has(i + ':' + f.id)}
                      onChange={() => toggle(i + ':' + f.id)}
                    />
                    <span>
                      {f.title}
                      {f.detail && <small>{f.detail}</small>}
                    </span>
                  </label>
                ))
              )}
            </fieldset>
          ),
        )}
        {drafts.failed && (
          <p role="alert">
            Couldn’t load your drafts{' '}
            <button type="button" onClick={drafts.retry}>
              Try again
            </button>
          </p>
        )}
        {drafts.loading && <p role="status">Loading drafts…</p>}
        {list.length > 0 && (
          <label className="wk-field">
            Add to
            <select
              className="f-field"
              value={destination}
              onChange={(e) => setDestination(e.target.value)}
            >
              <option value="new">New draft</option>
              {list.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.title}
                </option>
              ))}
            </select>
          </label>
        )}
        {drafts.data?.next_cursor && (
          <button
            className="wk-text"
            type="button"
            onClick={() => {
              setEarlier(list);
              setCursor(drafts.data!.next_cursor);
            }}
          >
            More drafts
          </button>
        )}
        {destination === 'new' && (
          <label className="wk-field">
            Report title
            <input
              className="f-field"
              maxLength={240}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </label>
        )}
        {(prepareError || error) && <p role="alert">{prepareError || error}</p>}
        {preparing && <p role="status">Saving all filtered records…</p>}
        <div className="wk-actions">
          <button
            type="submit"
            className="f-btn"
            disabled={busy || (!num && !progress) || !drafts.data}
          >
            {busy
              ? 'Saving…'
              : progress
                ? 'Save progress'
                : 'Add ' + num.toLocaleString('en-US') + (num === 1 ? ' finding' : ' findings')}
          </button>
          <button type="button" className="f-btn-secondary" disabled={writing} onClick={close}>
            Cancel
          </button>
        </div>
      </form>
    </dialog>
  );
}
