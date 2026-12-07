import { WorkspaceSelect } from './WorkspaceSelect';
import { hrefFor } from '../routes';
import { useEffect, useId, useRef, useState } from 'react';

import { useFinanceSession } from '../auth/session';
import { Link, navigate } from '../router';
import { readDraft, saveDraft, discardDraft } from '../ui/drafts';
import { useReportOptions } from './reportOptions';
import { money, outputLabels } from './outputs';
import { withFrom } from '../returnContext';
import {
  collectionPath,
  useWorkspace,
  useWrite,
  type Collection,
  type FindingChoice,
  type ExportKind,
  type InvestigationContext,
  type ReportDetail,
  type ReportSummary,
  type SavedSearch,
  type SavedInvestigation,
  type Selection,
} from './api';
import './workspace.css';

export type { FindingChoice, InvestigationContext } from './api';

export interface KeepProps {
  context: InvestigationContext;
  sourceVersion: string;
  findings: FindingChoice[];
  allFilteredCount?: number;
  setAside?: FindingChoice[];
  assembly?: boolean;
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
  if (!session.canUseWorkspace) return null;
  return (
    <div className="wk-inline">
      <button
        type="button"
        className="f-btn f-btn-secondary"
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

export function SaveInvestigation({
  context,
  sourceVersion,
  picks,
  scrollY,
}: {
  context: InvestigationContext;
  sourceVersion: string;
  picks: FindingChoice[];
  scrollY?: number;
}) {
  const { canUseWorkspace, accessToken } = useFinanceSession();
  const { write, busy, error } = useWrite();
  const [saved, setSaved] = useState('');
  const key = JSON.stringify([accessToken, context, sourceVersion, picks]);
  const pendingScroll = useRef<{ key: string; value: number } | null>(null);
  if (!canUseWorkspace) return null;
  async function save() {
    if (!error || pendingScroll.current?.key !== key) {
      pendingScroll.current = {
        key,
        value: Math.max(0, Math.round(scrollY ?? window.scrollY)),
      };
    }
    const result = await write<SavedInvestigation>('investigations', 'POST', {
      context,
      source_version: sourceVersion,
      picks: picks.map(({ id, title, detail }) => ({ id, title, detail })),
      scroll_y: pendingScroll.current.value,
    });
    if (result) setSaved(key);
  }
  return (
    <div className="wk-inline">
      <button
        type="button"
        className="f-btn f-btn-secondary"
        disabled={busy}
        onClick={() => void save()}
      >
        {busy ? 'Saving…' : error ? 'Try again' : 'Save investigation'}
      </button>
      {key === saved && <span role="status">Saved under Saved investigations in My Reports</span>}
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
  setAside,
  assembly,
  progress,
}: KeepProps & { progress: boolean }) {
  const { canUseWorkspace, accessToken, userId } = useFinanceSession();
  const key = keyOf(context, sourceVersion);
  const [open, setOpen] = useState<'selected' | 'all_filtered' | null>(null);
  const [saved, setSaved] = useState<{
    id: string;
    title: string;
    key: string;
    owner: string | null;
  } | null>(null);
  const selectedButton = useRef<HTMLButtonElement>(null);
  const filteredButton = useRef<HTMLButtonElement>(null);
  const notice = useRef<HTMLDivElement>(null);
  const lastMode = useRef<'selected' | 'all_filtered'>('selected');
  const selectionKey = JSON.stringify([key, findings.map((f) => f.id), allFilteredCount]);
  const hasNotice = !!saved && saved.key === selectionKey && saved.owner === accessToken;
  useEffect(() => {
    if (hasNotice) notice.current?.focus();
    else if (saved) setSaved(null);
  }, [hasNotice, saved]);
  function focusAction() {
    const requested =
      lastMode.current === 'all_filtered' ? filteredButton.current : selectedButton.current;
    (requested ?? selectedButton.current ?? filteredButton.current)?.focus();
  }
  useEffect(() => {
    if (accessToken !== keptOwner || !canUseWorkspace) {
      kept.clear();
      keptOwner = accessToken;
    }
    if (!canUseWorkspace || progress) return;
    if (findings.length) kept.set(key, { context, sourceVersion, findings });
    else kept.delete(key);
  }, [accessToken, canUseWorkspace, context, findings, key, progress, sourceVersion]);
  if (!canUseWorkspace) return null;
  const older =
    keptOwner === accessToken
      ? [...kept.entries()]
          .filter(
            ([k, group]) => k !== key && (!setAside || group.context.question !== context.question),
          )
          .map(([, group]) => group)
      : [];
  const olderCount = older.reduce((count, group) => count + group.findings.length, 0);
  const current = { context, sourceVersion, findings };
  function launch(mode: 'selected' | 'all_filtered') {
    if (assembly && userId) {
      const id = crypto.randomUUID();
      const state: Assembly = { mode, current, older, setAside, count: allFilteredCount ?? 0 };
      const draftKey = assemblyKey(userId, id);
      saveDraft(draftKey, state);
      // Browsers with storage disabled can still assemble during this visit.
      transientAssembly = { key: draftKey, state };
      navigate(
        withFrom(hrefFor('reports') + '?assemble=' + encodeURIComponent(id), context.position),
      );
      return;
    }
    lastMode.current = mode;
    setOpen(mode);
    setSaved(null);
  }
  const close = () => {
    setOpen(null);
    requestAnimationFrame(focusAction);
  };
  if (hasNotice && saved)
    return (
      <div ref={notice} tabIndex={-1} className="wk-notice">
        <span role="status">Saved to {saved.title}</span>
        <Link to={withFrom(hrefFor('report', { id: saved.id }), context.position)}>Open draft</Link>
        <button
          type="button"
          onClick={() => {
            setSaved(null);
            requestAnimationFrame(focusAction);
          }}
          aria-label="Dismiss confirmation"
        >
          Close
        </button>
      </div>
    );
  return (
    <div className="wk-actions">
      {(progress || findings.length > 0 || olderCount > 0 || (setAside?.length ?? 0) > 0) && (
        <button
          type="button"
          ref={selectedButton}
          className={progress ? 'f-btn f-btn-secondary' : 'f-btn'}
          onClick={() => launch('selected')}
        >
          {progress
            ? 'Save progress'
            : findings.length
              ? 'Add to My Reports (' + findings.length + ')'
              : olderCount
                ? 'Add kept findings (' + olderCount.toLocaleString('en-US') + ')'
                : 'Add to My Reports'}
        </button>
      )}
      {!progress &&
        allFilteredCount !== undefined &&
        allFilteredCount > 0 &&
        allFilteredCount !== findings.length && (
          <button
            type="button"
            className="f-btn f-btn-secondary"
            ref={filteredButton}
            onClick={() => launch('all_filtered')}
          >
            Add all filtered results ({allFilteredCount.toLocaleString('en-US')})
          </button>
        )}
      {open && (
        <DraftPicker
          key={key + accessToken}
          mode={open}
          current={current}
          assembly={assembly}
          older={older}
          setAside={setAside}
          count={allFilteredCount ?? 0}
          progress={progress}
          close={close}
          done={(r) => {
            setSaved({
              id: r.id,
              title: r.title,
              key: selectionKey,
              owner: accessToken,
            });
            setOpen(null);
          }}
        />
      )}
    </div>
  );
}

interface AssemblyChanges {
  title: string | null;
  destination: string;
  checked: string[];
  whole: boolean;
  output: ExportKind | 'pdf';
}
interface Assembly {
  changes?: AssemblyChanges;
  mode: 'selected' | 'all_filtered';
  current: KeptGroup;
  older: KeptGroup[];
  setAside?: FindingChoice[];
  count: number;
}
function assemblyKey(owner: string, id: string) {
  return 'report-assembly:' + owner + ':' + id;
}
let transientAssembly: { key: string; state: Assembly } | null = null;

export function AssemblyPage({ id }: { id: string }) {
  const { userId } = useFinanceSession();
  const key = userId && assemblyKey(userId, id);
  const state =
    key &&
    (readDraft<Assembly>(key) ?? (transientAssembly?.key === key ? transientAssembly.state : null));
  if (!state || !key)
    return (
      <>
        <h1>Add to My Reports</h1>
        <p>This selection is no longer available</p>
      </>
    );
  const leave = () => {
    discardDraft(key);
    transientAssembly = null;
  };
  return (
    <DraftPicker
      key={key}
      {...state}
      remember={(changes) => {
        const updated = { ...state, changes };
        saveDraft(key, updated);
        transientAssembly = { key, state: updated };
      }}
      assembly
      inline
      progress={false}
      close={() => {
        leave();
        navigate(state.current.context.position, { returning: true });
      }}
      done={leave}
    />
  );
}

function DraftPicker({
  mode,
  current,
  older,
  setAside,
  assembly,
  changes,
  remember,
  inline,
  count,
  progress,
  close,
  done,
}: {
  mode: 'selected' | 'all_filtered';
  current: KeptGroup;
  older: KeptGroup[];
  setAside?: FindingChoice[];
  assembly?: boolean;
  changes?: AssemblyChanges;
  remember?: (changes: AssemblyChanges) => void;
  inline?: boolean;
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
  const [destination, setDestination] = useState(changes?.destination ?? 'new');
  const [editedTitle, setTitle] = useState<string | null>(changes?.title ?? null);
  const asideIndex = 1 + older.length;
  const availableAside =
    setAside?.filter((f) => !current.findings.some((item) => item.id === f.id)) ?? [];
  const groups = availableAside.length
    ? [current, ...older, { ...current, findings: availableAside }]
    : [current, ...older];
  const [checked, setChecked] = useState<Set<string>>(
    () => new Set(changes?.checked ?? current.findings.map((f) => '0:' + f.id)),
  );
  const [whole, setWhole] = useState(changes?.whole ?? true);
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
  const target = list.find((report) => report.id === destination);
  const targetInfo = target ? { report_id: target.id, expected_revision: target.revision } : {};
  const { result: preview, retry: retryPreview } = useReportOptions(
    assembly && num && (destination === 'new' || target)
      ? { groups: selections, ...targetInfo }
      : null,
    count,
  );
  const [requestedOutput, chooseOutput] = useState<ExportKind | 'pdf'>(changes?.output ?? 'pdf');
  useEffect(() => {
    remember?.({
      title: editedTitle,
      destination,
      checked: [...checked],
      whole,
      output: requestedOutput,
    });
  }, [remember, editedTitle, destination, checked, whole, requestedOutput]);
  const output =
    requestedOutput !== 'pdf' && preview?.data?.export_kinds.includes(requestedOutput)
      ? requestedOutput
      : 'pdf';
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if ((!num && !progress) || !drafts.data || busy) return;
    if (destination !== 'new' && !target) return;
    if (preparation.current || !accessToken) return;
    setPrepareError('');
    if (assembly) {
      if (!preview?.groups) return;
      const result = await write<ReportDetail>('assemble-report', 'POST', {
        title: title.trim() || 'Untitled report',
        groups: preview.groups,
        ...targetInfo,
      });
      if (result?.version) {
        done(result);
        navigate(
          withFrom(
            hrefFor(
              'report',
              { id: result.id },
              {
                v: String(result.version),
                output,
              },
            ),
            current.context.position,
          ),
        );
      }
      return;
    }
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
  const hasPicksInCurrentGroup = current.findings.length > 0 || mode === 'all_filtered';
  const firstGroup = hasPicksInCurrentGroup
    ? 0
    : groups.findIndex((group) => group.findings.length > 0);
  const destinationFields = (
    <>
      {drafts.failed && (
        <p role="alert">
          Couldn’t load your drafts{' '}
          <button type="button" onClick={drafts.retry}>
            Try again
          </button>
        </p>
      )}
      {drafts.loading && <p role="status">Loading drafts…</p>}
      {inline ? (
        <>
          <label className="wk-check">
            <input
              type="radio"
              name="reportDestination"
              checked={destination === 'new'}
              onChange={() => setDestination('new')}
            />
            New report
          </label>
          {list.map((item) => (
            <label className="wk-check" key={item.id}>
              <input
                type="radio"
                name="reportDestination"
                checked={destination === item.id}
                onChange={() => setDestination(item.id)}
              />
              Add to draft: {item.title}
            </label>
          ))}
        </>
      ) : (
        list.length > 0 && (
          <label className="wk-field">
            Add to
            <WorkspaceSelect
              value={destination}
              onChange={setDestination}
              options={[
                { value: 'new', label: 'New draft' },
                ...list.map((report) => ({
                  value: report.id,
                  label: report.title,
                })),
              ]}
            />
          </label>
        )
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
          {inline ? 'Title' : 'Report title'}
          <input
            className="f-field"
            maxLength={240}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
        </label>
      )}
    </>
  );
  const form = (
    <form onSubmit={submit} className={inline ? 'wk-assembly-form' : undefined}>
      <h2 hidden={inline} ref={initial} tabIndex={-1} id={headingId}>
        {progress ? 'Save progress' : 'Add to My Reports'}
      </h2>
      {inline && (
        <fieldset className="wk-choicegroup">
          <legend>Report</legend>
          {destinationFields}
        </fieldset>
      )}
      {groups.map((g, i) =>
        !g.findings.length && (i > 0 || mode !== 'all_filtered') ? null : (
          <fieldset
            className="wk-choicegroup"
            key={(i === asideIndex ? 'aside:' : '') + keyOf(g.context, g.sourceVersion)}
          >
            <legend>
              {i === asideIndex
                ? 'Set aside, not in the reopened save'
                : inline && i === firstGroup
                  ? 'Selected findings · ' + num.toLocaleString('en-US')
                  : g.context.question}
            </legend>
            {inline && i === firstGroup && older.length > 0 && <p>{g.context.question}</p>}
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
      {!inline && destinationFields}
      {assembly && num > 0 && (
        <fieldset className="wk-choicegroup">
          <legend>Output (optional)</legend>
          {preview?.failed ? (
            <p role="alert">
              Couldn’t load output choices{' '}
              <button type="button" className="wk-text" onClick={retryPreview}>
                Try again
              </button>
            </p>
          ) : !preview?.data ? (
            <p role="status">Checking the selected findings…</p>
          ) : (
            (['pdf', ...preview.data.export_kinds] as const).map((kind) => {
              const total = preview.data!.totals.find((item) => item.type === 'payment');
              const count = preview.data!.count;
              const description =
                kind === 'pdf'
                  ? count +
                    (count === 1 ? ' finding with its citation' : ' findings with their citations')
                  : kind === 'payment' && total
                    ? total.count +
                      (total.count === 1 ? ' payment row' : ' payment rows') +
                      ' · ' +
                      money(total.amount) +
                      (total.missing_count
                        ? ' · ' + total.missing_count + ' amounts not reported'
                        : '')
                    : kind === 'chart'
                      ? 'Source rows for the selected charts'
                      : kind === 'filing_changes'
                        ? 'Selected filing changes and their sources'
                        : 'Selected payment rows and their sources';
              return (
                <label key={kind} className="wk-check">
                  <input
                    type="radio"
                    name="reportOutput"
                    checked={output === kind}
                    onChange={() => chooseOutput(kind)}
                  />
                  <span>
                    {kind === 'pdf' ? 'Save PDF' : outputLabels[kind]}
                    <small>{description}</small>
                  </span>
                </label>
              );
            })
          )}
        </fieldset>
      )}
      {(prepareError || error) && <p role="alert">{prepareError || error}</p>}
      {preparing && <p role="status">Saving all filtered records…</p>}
      <div className="wk-actions">
        <button
          type="submit"
          className="f-btn"
          disabled={busy || (!num && !progress) || !drafts.data || (!!assembly && !preview?.data)}
        >
          {busy
            ? 'Saving…'
            : assembly
              ? 'Save report'
              : progress
                ? 'Save progress'
                : 'Add ' + num.toLocaleString('en-US') + (num === 1 ? ' finding' : ' findings')}
        </button>
        <button type="button" className="f-btn f-btn-secondary" disabled={writing} onClick={close}>
          Cancel
        </button>
      </div>
    </form>
  );
  if (inline)
    return (
      <>
        <h1 tabIndex={-1}>Add to My Reports</h1>
        {form}
      </>
    );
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
      {form}
    </dialog>
  );
}
