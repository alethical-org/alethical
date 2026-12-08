import { checkAccess } from '../api/client';
import { hrefFor } from '../routes';
import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { useResearchSession } from '../auth/session';
import { useLocation, navigate } from '../router';
import { withFrom } from '../returnContext';
import { useWorkspace, useWrite, type Changes, type ExportKind, type ReportDetail } from './api';
import { FindingView } from './FindingView';
import { DeleteReport } from './DeleteReport';
import { day, Load, LocalLink, scopeText, meaningfulTrail, repeatsTitle } from './pieces';
import {
  datedVersion,
  downloadFile,
  displayNote,
  filename,
  label,
  makeCsv,
  money,
  outputLabels,
} from './outputs';

const BulkRows = lazy(() => import('./bulkEvidence').then((m) => ({ default: m.BulkRows })));
const BulkEvidence = lazy(() =>
  import('./bulkEvidence').then((m) => ({ default: m.BulkEvidence })),
);
export function Report({ id }: { id: string }) {
  const loc = useLocation(),
    raw = loc.searchParams.get('v') ?? loc.searchParams.get('version'),
    valid = !raw || /^[1-9]\d{0,6}$/.test(raw);
  const read = useWorkspace<ReportDetail>(
    valid ? 'reports/' + id + (raw ? '/versions/' + raw : '') : null,
  );
  if (!valid || (raw && read.notFound))
    return (
      <>
        <h1>This version is not held</h1>
        <LocalLink path={hrefFor('report', { id })}>Open the current version</LocalLink>
      </>
    );
  return (
    <Load read={read}>
      {(r) => <ReportView key={r.id + '-' + (r.version ?? 'draft')} report={r} />}
    </Load>
  );
}
function ReportView({ report: r }: { report: ReportDetail }) {
  const [rename, setRename] = useState(false),
    [title, setTitle] = useState(r.title),
    [status, setStatus] = useState('');
  const { write, busy, error } = useWrite(),
    loc = useLocation();
  const draft = r.status === 'draft' && !r.version,
    earlier = !!r.version && r.version !== (r.latest_version ?? r.version);
  const versionRead = (n: number) =>
    withFrom(hrefFor('report', { id: r.id }, { v: String(n) }), loc.pathname + loc.search);
  return (
    <>
      <div className="wk-head">
        {rename ? (
          <form
            className="wk-edit"
            onSubmit={async (e) => {
              e.preventDefault();
              if (!title.trim()) return;
              if (
                await write('reports/' + r.id + '/draft', 'PUT', {
                  expected_revision: r.revision,
                  title: title.trim(),
                })
              ) {
                setRename(false);
                setStatus('Title saved');
              }
            }}
          >
            <label className="wk-field">
              Title
              <input
                autoFocus
                required
                maxLength={240}
                className="f-field"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
            </label>
            <div className="wk-actions">
              <button className="f-btn" disabled={busy}>
                Save title
              </button>
              <button
                className="f-btn f-btn-secondary"
                type="button"
                onClick={() => setRename(false)}
              >
                Cancel
              </button>
            </div>
          </form>
        ) : (
          <>
            <h1 tabIndex={-1}>{r.title}</h1>
            {draft && (
              <div className="wk-actions">
                <button
                  type="button"
                  className="wk-text"
                  onClick={() => {
                    setTitle(r.title);
                    setRename(true);
                  }}
                >
                  Rename
                </button>
                {!r.latest_version && !r.versions.length && (
                  <DeleteReport report={r} disabled={busy} />
                )}
              </div>
            )}
          </>
        )}
      </div>
      <p>
        {datedVersion(r)}{' '}
        {earlier && (
          <LocalLink path={hrefFor('report', { id: r.id })}>Open the current version</LocalLink>
        )}
      </p>
      {(r.finding_count > 0 || r.version) && (
        <div className="wk-report-tools" aria-label="Report actions" role="group">
          {draft && r.finding_count > 0 && (
            <button
              type="button"
              className="f-btn"
              disabled={busy}
              onClick={async () => {
                const v = await write<ReportDetail>('reports/' + r.id + '/versions', 'POST', {
                  expected_revision: r.revision,
                });
                if (v?.version) navigate(versionRead(v.version));
              }}
            >
              {busy ? 'Saving…' : 'Save as version ' + ((r.latest_version ?? 0) + 1)}
            </button>
          )}
          {r.version && (
            <button
              type="button"
              className="f-btn f-btn-secondary"
              disabled={busy}
              onClick={async () => {
                const copy = await write<ReportDetail>('reports/' + r.id + '/draft', 'POST', {
                  expected_revision: r.revision,
                  base_version: r.version,
                });
                if (copy)
                  navigate(withFrom(hrefFor('report', { id: r.id }), loc.pathname + loc.search));
              }}
            >
              {busy ? 'Creating…' : 'Create draft'}
            </button>
          )}
          {r.evidence_sets?.length ? (
            <Suspense fallback={<p role="status">Loading saved records…</p>}>
              <BulkEvidence report={r} />
            </Suspense>
          ) : (
            r.findings.length > 0 && <Outputs report={r} />
          )}
        </div>
      )}
      {error && <p role="alert">{error}</p>}
      {status && <p role="status">{status}</p>}
      {r.contexts.length > 0 && (
        <section className="wk-card">
          <h2>Scope</h2>
          {r.contexts.map((c, i) => {
            const scope = scopeText(c, r),
              trail = meaningfulTrail(c);
            return (
              <div className="wk-section" key={i}>
                {!repeatsTitle(r.title, c.question) && <h3>{c.question}</h3>}
                {scope && <p>{scope}</p>}
                {trail.length > 0 && (
                  <p>
                    Started from{' '}
                    {trail.map((t, j) => (
                      <span key={j}>
                        {j > 0 ? ' › ' : ''}
                        <LocalLink path={t.path}>{t.label}</LocalLink>
                      </span>
                    ))}
                  </p>
                )}
                <LocalLink path={c.position}>
                  {draft ? 'Return to where you left off' : 'Rerun this investigation'}
                </LocalLink>
              </div>
            );
          })}
        </section>
      )}
      <section className="wk-card">
        <h2>
          Selected findings{' '}
          <small>
            {' '}
            · {r.finding_count.toLocaleString('en-US')}{' '}
            {r.finding_count === 1 ? 'finding' : 'findings'}
          </small>
        </h2>
        {!r.finding_count ? (
          <p>
            <LocalLink path="/home">Start research</LocalLink>
          </p>
        ) : (
          <ol className="wk-findings">
            {r.findings.map((f) => (
              <li key={f.id}>
                <FindingView
                  finding={f}
                  action={
                    draft && (
                      <button
                        type="button"
                        className="wk-text"
                        disabled={busy}
                        aria-label={'Remove ' + f.title}
                        onClick={async () => {
                          if (
                            await write('reports/' + r.id + '/draft', 'PUT', {
                              expected_revision: r.revision,
                              remove_finding_ids: [f.id],
                            })
                          )
                            setStatus('Finding removed');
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
        )}
        {Boolean(r.evidence_sets?.length) && (
          <Suspense fallback={<p role="status">Loading saved records…</p>}>
            <BulkRows report={r} />
          </Suspense>
        )}
        {r.totals.map((t, i) => (
          <p className="wk-total" key={i}>
            <strong>{money(t.amount)}</strong> · {t.count}{' '}
            {t.count === 1 ? 'payment row' : 'payment rows'} with a reported amount
            {t.missing_count ? ' · ' + t.missing_count + ' without an amount' : ''}
          </p>
        ))}
      </section>
      {r.gaps.length > 0 && (
        <section className="wk-card">
          <h2>Missing information</h2>
          <ul>
            {r.gaps.map((g) => (
              <li key={g}>{displayNote(g)}</li>
            ))}
          </ul>
        </section>
      )}
      {r.version && !earlier && <Newer report={r} />}
      {r.versions.length > 1 && (
        <section className="wk-card">
          <h2>Versions</h2>
          <ul>
            {r.versions.map((v) => (
              <li key={v.version}>
                {v.version === r.version ? (
                  'Version ' + v.version
                ) : (
                  <LocalLink path={hrefFor('report', { id: r.id }, { v: String(v.version) })}>
                    Version {v.version}
                  </LocalLink>
                )}{' '}
                · {day(v.as_of)}
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
function Newer({ report: r }: { report: ReportDetail }) {
  const [checked, setChecked] = useState(false);
  const read = useWorkspace<Changes>(
    checked ? 'reports/' + r.id + '/versions/' + r.version + '/changes' : null,
  );
  const { write, busy, error } = useWrite(),
    loc = useLocation();
  return (
    <section className="wk-card">
      <h2>Newer filings</h2>
      <button
        type="button"
        className="f-btn f-btn-secondary"
        disabled={read.pending}
        onClick={() => (checked ? read.retry() : setChecked(true))}
      >
        {read.pending ? 'Checking…' : 'Check for newer filings'}
      </button>
      {checked && (
        <Load read={read}>
          {(c) => (
            <>
              <p>Checked {day(c.checked_at)}</p>
              {!c.changes.length && !c.gaps.length && <p>No newer filings found</p>}
              {c.changes.map((change) => (
                <div key={change.finding_id} className="wk-section">
                  <h3>{change.title}</h3>
                  <p>
                    {label(change.status)}
                    {change.difference != null
                      ? ' · ' + money(change.difference) + ' difference'
                      : ''}
                  </p>
                  <details>
                    <summary>Compare source records</summary>
                    <p>Saved finding</p>
                    <FindingView finding={change.before} />
                    {change.after && (
                      <>
                        <p>New filing</p>
                        <FindingView finding={change.after} />
                      </>
                    )}
                  </details>
                </div>
              ))}
              {c.gaps.map((g) => (
                <p key={g}>{g}</p>
              ))}
              {c.changes.some((item) => item.status === 'changed' && !!item.after) && (
                <button
                  className="f-btn"
                  type="button"
                  disabled={busy}
                  onClick={async () => {
                    const next = await write<ReportDetail>(
                      'reports/' + r.id + '/versions',
                      'POST',
                      {
                        expected_revision: r.revision,
                        base_version: c.base_version,
                        checked_revision: c.checked_revision,
                      },
                    );
                    if (next?.version)
                      navigate(
                        withFrom(
                          hrefFor('report', { id: r.id }, { v: String(next.version) }),
                          loc.pathname + loc.search,
                        ),
                      );
                  }}
                >
                  {busy ? 'Saving…' : 'Save as version ' + ((r.latest_version ?? 0) + 1)}
                </button>
              )}
            </>
          )}
        </Load>
      )}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
function Outputs({ report: r }: { report: ReportDetail }) {
  const chosen = useLocation().searchParams.get('output');
  const ordered = (['pdf', ...r.export_kinds] as const)
    .slice()
    .sort((a, b) => Number(b === chosen) - Number(a === chosen));
  const [busy, setBusy] = useState(false),
    [message, setMessage] = useState(''),
    [failed, setFailed] = useState(false);
  const { accessToken, apiBaseUrl, retry } = useResearchSession(),
    active = useRef(true),
    owner = useRef(accessToken);
  owner.current = accessToken;
  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
    };
  }, []);
  async function save(kind: 'pdf' | ExportKind) {
    if (busy) return;
    setBusy(true);
    setMessage('');
    setFailed(false);
    const token = accessToken;
    try {
      if (!token) return;
      const { status: access } = await checkAccess(apiBaseUrl, token);
      if (!active.current || owner.current !== token) return;
      if (access !== 'granted') {
        if (access === 'signed-out' || access === 'no-access') retry();
        setFailed(true);
        setMessage(
          access === 'unavailable'
            ? 'Couldn’t check account access. Try again'
            : 'Sign in with access to download this report',
        );
        return;
      }
      const blob =
        kind === 'pdf'
          ? await (await import('./pdf')).reportPdf(r)
          : new Blob([makeCsv(r, kind)], { type: 'text/csv;charset=utf-8' });
      if (!active.current || owner.current !== token) return;
      downloadFile(blob, filename(r) + (kind === 'pdf' ? '.pdf' : ' - ' + kind + '.csv'));
      setMessage(kind === 'pdf' ? 'PDF downloaded' : 'CSV downloaded');
    } catch {
      if (active.current) {
        setMessage('Couldn’t create the file. Try again');
        setFailed(true);
      }
    } finally {
      if (active.current) setBusy(false);
    }
  }
  return (
    <>
      <div className="wk-actions">
        {ordered.map((kind) => (
          <button
            type="button"
            className={kind === chosen ? 'f-btn' : 'f-btn f-btn-secondary'}
            key={kind}
            disabled={busy}
            onClick={() => void save(kind)}
          >
            {kind === 'pdf' ? 'Save PDF' : outputLabels[kind]}
          </button>
        ))}
      </div>
      <span role={failed ? 'alert' : 'status'}>{busy ? 'Preparing file…' : message}</span>
    </>
  );
}
