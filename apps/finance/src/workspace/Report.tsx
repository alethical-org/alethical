import { useEffect, useRef, useState } from 'react';
import { useFinanceSession } from '../auth/session';
import { useLocation, navigate } from '../router';
import { withFrom } from '../returnContext';
import {
  useWorkspace,
  useWrite,
  type Changes,
  type ExportKind,
  type Finding,
  type ReportDetail,
} from './api';
import { day, Load, LocalLink, scopeText, Source } from './pieces';
import {
  datedVersion,
  downloadFile,
  fieldText,
  filename,
  label,
  makeCsv,
  money,
  outputLabels,
} from './outputs';

export function Report({ id }: { id: string }) {
  const loc = useLocation(),
    raw = loc.searchParams.get('v'),
    valid = !raw || /^[1-9]\d{0,6}$/.test(raw);
  const read = useWorkspace<ReportDetail>(
    valid ? 'reports/' + id + (raw ? '/versions/' + raw : '') : null,
  );
  if (!valid || (raw && read.notFound))
    return (
      <>
        <h1>This version is not held</h1>
        <LocalLink path={'/reports/' + id}>Open the current version</LocalLink>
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
    withFrom('/reports/' + r.id + '?v=' + n, loc.pathname + loc.search);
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
              <button className="f-btn-secondary" type="button" onClick={() => setRename(false)}>
                Cancel
              </button>
            </div>
          </form>
        ) : (
          <>
            <h1 tabIndex={-1}>{r.title}</h1>
            {draft && (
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
            )}
          </>
        )}
      </div>
      <p>
        {datedVersion(r)} · Private{' '}
        {earlier && <LocalLink path={'/reports/' + r.id}>Open the current version</LocalLink>}
      </p>
      {r.contexts.length > 0 && (
        <section className="wk-card">
          <h2>{r.contexts.length === 1 ? 'Question and scope' : 'Questions and scope'}</h2>
          {r.contexts.map((c, i) => (
            <div className="wk-section" key={i}>
              <h3>{c.question}</h3>
              {scopeText(c) && <p>{scopeText(c)}</p>}
              {c.trail.length > 0 && (
                <p>
                  {c.trail.map((t, j) => (
                    <span key={j}>
                      {j > 0 ? ' › ' : ''}
                      <LocalLink path={t.path}>{t.label}</LocalLink>
                    </span>
                  ))}
                </p>
              )}
              <LocalLink path={c.position}>Rerun this investigation</LocalLink>
            </div>
          ))}
        </section>
      )}
      <section className="wk-card">
        <h2>
          Selected findings{' '}
          <small>
            {' '}
            · {r.findings.length} {r.findings.length === 1 ? 'finding' : 'findings'}
          </small>
        </h2>
        {!r.findings.length ? (
          <p>
            Keep findings from your investigation to add them here{' '}
            <LocalLink path="/home">Start an investigation</LocalLink>
          </p>
        ) : (
          <ol className="wk-findings">
            {r.findings.map((f) => (
              <li key={f.id}>
                <FindingView finding={f} />
                {draft && (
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
                )}
              </li>
            ))}
          </ol>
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
              <li key={g}>{g}</li>
            ))}
          </ul>
        </section>
      )}
      {draft && r.findings.length > 0 && (
        <section className="wk-card">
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
        </section>
      )}
      {error && <p role="alert">{error}</p>}
      {status && <p role="status">{status}</p>}
      {r.version && (
        <section className="wk-card">
          <button
            type="button"
            className="f-btn-secondary"
            disabled={busy}
            onClick={async () => {
              const copy = await write<ReportDetail>('reports/' + r.id + '/draft', 'POST', {
                expected_revision: r.revision,
                base_version: r.version,
              });
              if (copy) navigate(withFrom('/reports/' + r.id, loc.pathname + loc.search));
            }}
          >
            {busy ? 'Creating…' : 'Create draft'}
          </button>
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
                  <LocalLink path={'/reports/' + r.id + '?v=' + v.version}>
                    Version {v.version}
                  </LocalLink>
                )}{' '}
                · {day(v.as_of)}
              </li>
            ))}
          </ul>
        </section>
      )}
      {r.findings.length > 0 && <Outputs report={r} />}
    </>
  );
}
function FindingView({ finding: f }: { finding: Finding }) {
  const [copyStatus, setCopyStatus] = useState(''),
    [manual, setManual] = useState('');
  const citations = f.citations
    .map((c) => [c.source, c.locator, c.source_url].filter(Boolean).join(' · '))
    .join('\n');
  return (
    <>
      <strong>{f.title}</strong>
      {f.kind === 'payment' && (
        <span>
          {' '}
          · {f.fields.payment_date ?? 'Date not reported'} ·{' '}
          {f.fields.amount != null ? money(String(f.fields.amount)) : 'Amount not reported'}
        </span>
      )}
      {Object.keys(f.fields).length > 0 && (
        <details className="wk-details">
          <summary>Record details</summary>
          <dl className="wk-facts">
            {Object.entries(f.fields).map(([k, v]) => (
              <div key={k}>
                <dt>{label(k)}</dt>
                <dd>{fieldText(k, v)}</dd>
              </div>
            ))}
          </dl>
        </details>
      )}
      {f.qualifications.map((q) => (
        <p key={q}>{q}</p>
      ))}
      {f.citations.map((c, i) => (
        <Source key={i} citation={c} />
      ))}
      {citations && (
        <button
          className="wk-text"
          type="button"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(citations);
              setCopyStatus('Citation copied');
              setManual('');
            } catch {
              setCopyStatus('Select the citation to copy it');
              setManual(citations);
            }
          }}
        >
          Copy citation
        </button>
      )}
      {copyStatus && (
        <span role="status" className="wk-copy">
          {copyStatus}
        </span>
      )}
      {manual && (
        <textarea
          readOnly
          aria-label="Citation"
          value={manual}
          onFocus={(e) => e.target.select()}
          autoFocus
        />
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
        className="f-btn-secondary"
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
                          '/reports/' + r.id + '?v=' + next.version,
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
  const [busy, setBusy] = useState(false),
    [message, setMessage] = useState(''),
    [failed, setFailed] = useState(false);
  const { accessToken } = useFinanceSession(),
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
    <section className="wk-card">
      <h2>Output</h2>
      <div className="wk-actions">
        <button type="button" disabled={busy} className="f-btn" onClick={() => void save('pdf')}>
          Save PDF
        </button>
        {r.export_kinds.map((kind) => (
          <button
            type="button"
            className="f-btn-secondary"
            key={kind}
            disabled={busy}
            onClick={() => void save(kind)}
          >
            {outputLabels[kind]}
          </button>
        ))}
      </div>
      <p role={failed ? 'alert' : 'status'}>{busy ? 'Preparing file…' : message}</p>
    </section>
  );
}
