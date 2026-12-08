import { useEffect, useRef, useState } from 'react';
import { useResearchSession } from '../auth/session';
import { apiPath } from '../api/read';
import {
  type Finding,
  type InvestigationContext,
  type ReportDetail,
  type ExportKind,
  useWorkspace,
  useWrite,
  writeWorkspace,
  workspacePath,
} from './api';
import { downloadFile, filename, outputLabels } from './outputs';
import { Load } from './pieces';
import { FindingView } from './FindingView';

type Preparation = { id: string; status: 'ready' | 'pending' | 'failed'; error: string | null };
function wait(ms: number, signal: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    signal.throwIfAborted();
    const aborted = () => {
      window.clearTimeout(timer);
      reject(signal.reason);
    };
    const timer = window.setTimeout(() => {
      signal.removeEventListener('abort', aborted);
      resolve();
    }, ms);
    signal.addEventListener('abort', aborted, { once: true });
  });
}
export async function prepareEvidenceSet(
  base: string,
  token: string,
  context: InvestigationContext,
  sourceVersion: string,
  signal = new AbortController().signal,
) {
  let data = await writeWorkspace<Preparation>(
    base,
    token,
    'evidence-sets',
    'POST',
    { request_id: crypto.randomUUID(), context, source_version: sourceVersion },
    signal,
  );
  let interval = 600;
  while (data.status === 'pending') {
    await wait(interval, signal);
    data = await writeWorkspace<Preparation>(
      base,
      token,
      'evidence-sets/' + data.id,
      'GET',
      undefined,
      signal,
    );
    interval = Math.min(3000, interval * 1.6);
  }
  if (data.status === 'failed') throw new Error(data.error || 'Couldn’t prepare the records');
  return data.id;
}

type Group = NonNullable<ReportDetail['evidence_sets']>[number];
type WindowWithFiles = Window & {
  showSaveFilePicker?: (options: {
    suggestedName: string;
  }) => Promise<{ createWritable: () => Promise<WritableStream<Uint8Array>> }>;
};
function CollectionRows({ report, group }: { report: ReportDetail; group: Group }) {
  const [cursors, setCursors] = useState<(number | null)[]>([null]);
  const [open, setOpen] = useState(false);
  const { write, busy, error } = useWrite();
  const [info, setInfo] = useState('');
  const suffix = apiPath(['reports', report.id, 'evidence-sets', group.id], {
    version: report.version,
    after: cursors.at(-1),
    limit: 25,
  });
  const read = useWorkspace<{ items: Finding[]; next_after: number | null; count: number }>(
    open ? suffix : null,
  );
  return (
    <section className="wk-section">
      <button type="button" className="wk-text" aria-expanded={open} onClick={() => setOpen(!open)}>
        {(open ? 'Hide ' : 'Show ') + group.added_count.toLocaleString() + ' findings'}
      </button>
      {open && (
        <Load read={read}>
          {(data) => (
            <>
              <ol className="wk-findings" start={(cursors.length - 1) * 25 + 1}>
                {data.items.map((f) => (
                  <li key={f.id}>
                    <FindingView
                      finding={f}
                      action={
                        report.status === 'draft' && (
                          <button
                            type="button"
                            className="wk-text"
                            disabled={busy}
                            aria-label={'Remove ' + f.title}
                            onClick={async () => {
                              const saved = await write('reports/' + report.id + '/draft', 'PUT', {
                                expected_revision: report.revision,
                                remove_finding_ids: [f.id],
                              });
                              if (saved) setInfo('Finding removed');
                            }}
                          >
                            Remove
                          </button>
                        )
                      }
                    />
                  </li>
                ))}
              </ol>
              <nav className="wk-actions" aria-label="Finding pages">
                {cursors.length > 1 && (
                  <button
                    type="button"
                    className="f-btn f-btn-secondary"
                    onClick={() => setCursors(cursors.slice(0, -1))}
                  >
                    Previous
                  </button>
                )}
                {data.next_after !== null && (
                  <button
                    type="button"
                    className="f-btn f-btn-secondary"
                    onClick={() => setCursors([...cursors, data.next_after])}
                  >
                    Next
                  </button>
                )}
              </nav>
            </>
          )}
        </Load>
      )}
      <span role="status">{error || info}</span>
    </section>
  );
}

export function BulkEvidence({ report }: { report: ReportDetail }) {
  const { apiBaseUrl, accessToken } = useResearchSession();
  const pending = useRef<AbortController | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  useEffect(() => {
    setBusy(false);
    setNote('');
    return () => {
      pending.current?.abort();
      pending.current = null;
    };
  }, [accessToken, report.id, report.revision, report.version]);
  async function save(format: ExportKind | 'pdf') {
    if (!accessToken || pending.current) return;
    const cancel = new AbortController();
    pending.current = cancel;
    setBusy(true);
    setNote('');
    const ext = format === 'pdf' ? 'pdf' : 'csv';
    const name = filename(report) + (format === 'pdf' ? '' : ' - ' + format) + '.' + ext;
    try {
      const picker = (window as WindowWithFiles).showSaveFilePicker;
      const handle = picker ? await picker.call(window, { suggestedName: name }) : null;
      cancel.signal.throwIfAborted();
      const url = apiPath(['reports', report.id, 'output'], { format, version: report.version });
      const response = await fetch(apiBaseUrl + '/api/v1/' + workspacePath(url), {
        headers: { Authorization: 'Bearer ' + accessToken },
        cache: 'no-store',
        signal: cancel.signal,
      });
      if (!response.ok || !response.body) throw new Error('download');
      if (handle)
        await response.body.pipeTo(await handle.createWritable(), { signal: cancel.signal });
      else {
        const blob = await response.blob();
        cancel.signal.throwIfAborted();
        downloadFile(blob, name);
      }
      if (!cancel.signal.aborted) setNote(ext.toUpperCase() + ' ready');
    } catch (e) {
      if (!cancel.signal.aborted && !(e instanceof DOMException && e.name === 'AbortError'))
        setNote('Couldn’t download this report. Try again.');
    } finally {
      if (pending.current === cancel) {
        pending.current = null;
        setBusy(false);
      }
    }
  }
  return (
    <>
      <div className="wk-actions">
        <button type="button" className="f-btn" disabled={busy} onClick={() => void save('pdf')}>
          Save PDF
        </button>
        {report.export_kinds.map((k) => (
          <button
            type="button"
            className="f-btn f-btn-secondary"
            key={k}
            disabled={busy}
            onClick={() => void save(k)}
          >
            {outputLabels[k]}
          </button>
        ))}
      </div>
      <span role="status">{busy ? 'Preparing download…' : note}</span>
    </>
  );
}

export function BulkRows({ report }: { report: ReportDetail }) {
  return (
    <>
      {report.evidence_sets
        ?.filter((g) => g.added_count > 0)
        .map((g) => (
          <CollectionRows
            key={report.id + ':' + report.version + ':' + g.id}
            report={report}
            group={g}
          />
        ))}
    </>
  );
}
