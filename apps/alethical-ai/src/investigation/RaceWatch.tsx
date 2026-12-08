import { useBand } from '../ui/band';
import { Fragment, useMemo, useRef, useState } from 'react';
import { Link, useLocation } from '../router';
import { returnTarget, withFrom } from '../returnContext';
import { hrefFor, matchRoute } from '../routes';
import { useAddressState } from '../ui/addressState';
import { BackLink } from '../ui/parts';
import { formatDay } from '../ui/money';
import { useResearchSession } from '../auth/session';
import { WorkspaceNav } from '../workspace/WorkspaceNav';
import {
  useWorkspace,
  useWrite,
  type WorkspaceSummary,
  type InvestigationContext,
  type SavedSearch,
} from '../workspace/api';
import { downloadFile, makeCsv } from '../workspace/outputs';
import {
  defaultCutoffs,
  exampleCsv,
  exampleCutoffs,
  examplePurpose,
  exampleRace,
  exampleRecords,
  filingLocator,
  isDay,
  localBriefing,
  parseRaceFile,
  raceMoney,
  raceSnapshot,
  type Filing,
} from './raceChanges';
import './investigation.css';

const path = '/elections/race-watch';
const exampleSource = 'Fictional filing CSV';
type LocalFile = {
  name: string;
  digest: string;
  records: Filing[];
  owner: string | null;
};
export function RaceWatch() {
  const loc = useLocation();
  const [cut, set] = useAddressState({
    ...defaultCutoffs,
    file: '',
    race: '',
    example: '',
  });
  const session = useResearchSession();
  const summary = useWorkspace<WorkspaceSummary>(session.canUseWorkspace ? 'summary' : null);
  const { write, busy, error: saveError } = useWrite();
  const [file, show] = useState<LocalFile | null>(null);
  const [error, fail] = useState('');
  const [saved, markSaved] = useState('');
  const [briefError, briefFailed] = useState('');
  const [preparing, prepare] = useState(false);
  const [visible, setVisible] = useState(25);
  const seq = useRef(0);
  const currentFile =
    file && file.digest === cut.file && file.owner === session.accessToken ? file : null;
  const isExample = !cut.file && cut.example === '1';
  const records = currentFile?.records ?? (isExample ? exampleRecords : null);
  const race = isExample ? exampleRace : cut.race.trim().slice(0, 150) || 'Imported race filings';
  const source = currentFile?.name ?? exampleSource;
  const valid = isDay(cut.before) && isDay(cut.after) && cut.before <= cut.after;
  const snapshot = useMemo(
    () => (records && valid ? raceSnapshot(records, cut.before, cut.after) : null),
    [records, valid, cut.before, cut.after],
  );
  const origin = returnTarget(loc.search);
  const raceOrigin =
    origin && matchRoute(origin.to.split(/[?#]/, 1)[0])?.route.name === 'money-by-race'
      ? origin.to
      : null;
  const params = new URLSearchParams({
    before: cut.before,
    after: cut.after,
    ...(isExample
      ? { example: '1' }
      : cut.file
        ? { file: cut.file, ...(cut.race.trim() ? { race } : {}) }
        : {}),
  });
  const position = withFrom(path + '?' + params, raceOrigin);
  const context: InvestigationContext = {
    question: race + ' · ' + formatDay(cut.before) + ' to ' + formatDay(cut.after),
    scope: {
      kind: 'race_watch',
      race,
      baseline: cut.before,
      comparison: cut.after,
    },
    position,
    trail: [{ label: 'Race watch', path }],
  };
  const sourceLink =
    raceOrigin ?? withFrom(hrefFor('money-by-race', { id: 'house' }), loc.pathname + loc.search);
  const ownerKey = (session.accessToken ?? '') + position;
  const renderKey = useRef(ownerKey);
  renderKey.current = ownerKey;
  const briefing = () =>
    localBriefing(
      snapshot!,
      context,
      race,
      source,
      isExample,
      cut.before,
      cut.after,
      new Date().toISOString(),
    );
  async function downloadBrief() {
    if (!snapshot || preparing) return;
    prepare(true);
    briefFailed('');
    try {
      const report = briefing();
      const { reportPdf } = await import('../workspace/pdf');
      const blob = await reportPdf(report);
      if (renderKey.current === ownerKey)
        downloadFile(blob, 'race-watch-briefing-' + cut.before + '-to-' + cut.after + '.pdf');
    } catch {
      if (renderKey.current === ownerKey) briefFailed('Couldn’t prepare the PDF. Try again');
    } finally {
      prepare(false);
    }
  }
  async function readFile(doc: File) {
    const order = ++seq.current;
    fail('');
    briefFailed('');
    try {
      if (doc.size > 8 * 1024 * 1024) throw Error('Choose a file no larger than 8 MB');
      const bytes = await doc.arrayBuffer();
      const hash = await crypto.subtle.digest('SHA-256', bytes);
      const digest = Array.from(new Uint8Array(hash), (n) => n.toString(16).padStart(2, '0')).join(
        '',
      );
      if (cut.file && !currentFile && digest !== cut.file)
        throw Error(
          'This file differs from the saved comparison. Choose the original CSV or start a new comparison',
        );
      const rows = parseRaceFile(new TextDecoder('utf-8', { fatal: true }).decode(bytes));
      if (order !== seq.current || renderKey.current !== ownerKey) return;
      const dates = rows.reduce(
        (range, r) => [
          r.filed < range[0] ? r.filed : range[0],
          r.filed > range[1] ? r.filed : range[1],
        ],
        [rows[0].filed, rows[0].filed],
      );
      show({
        name: doc.name,
        digest,
        records: rows,
        owner: session.accessToken,
      });
      setVisible(25);
      set({
        file: digest,
        example: '',
        ...(cut.file === digest
          ? {}
          : { before: dates[0], after: dates[1], race: !cut.file && raceOrigin ? cut.race : '' }),
      });
    } catch (cause) {
      if (order === seq.current && renderKey.current === ownerKey)
        fail(cause instanceof Error ? cause.message : 'Couldn’t read the file');
    }
  }
  function reset(example: boolean) {
    seq.current++;
    fail('');
    briefFailed('');
    show(null);
    setVisible(25);
    set({ ...defaultCutoffs, file: '', race: '', example: example ? '1' : '' });
  }
  return (
    <main id="main" className="f-page inv-main race-watch-page">
      <div className={session.canUseWorkspace ? 'f-content wk-shell' : 'f-content'}>
        {session.canUseWorkspace && <WorkspaceNav counts={summary.data ?? undefined} />}
        <div className="inv-content">
          <BackLink
            {...(origin ?? {
              name: 'Elections',
              to: '/research/elections',
            })}
          />
          <h1 tabIndex={-1}>Compare filings</h1>
          {(records || cut.race) && <p className="race-watch-subtitle">{race}</p>}
          {!records && cut.race && !cut.file && (
            <p role="status" className="race-watch-empty">
              No filing versions are loaded for this race. A filing CSV can still be compared below.
            </p>
          )}
          {records && (
            <section className="inv-card">
              <h2>
                {isExample
                  ? 'Compare independent spending at two filing cutoffs'
                  : 'Compare filings at two cutoffs'}
              </h2>
              <p>{isExample ? 'Fictional example records' : source}</p>
              <div className="inv-controls race-cutoffs">
                {currentFile && (
                  <label>
                    Race and jurisdiction (optional)
                    <input
                      maxLength={150}
                      value={cut.race}
                      onChange={(e) => set({ race: e.target.value })}
                    />
                  </label>
                )}
                {(['before', 'after'] as const).map((key) => (
                  <label key={key}>
                    {key === 'before' ? 'Baseline cutoff' : 'Compare with cutoff'}
                    {isExample ? (
                      <select
                        value={cut[key]}
                        onChange={(e) => {
                          setVisible(25);
                          set({ [key]: e.target.value });
                        }}
                      >
                        {[...new Set([...exampleCutoffs, cut[key]])].sort().map((d) => (
                          <option key={d} value={d}>
                            {formatDay(d)}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <input
                        type="date"
                        value={cut[key]}
                        onChange={(e) => {
                          setVisible(25);
                          set({ [key]: e.target.value });
                        }}
                      />
                    )}
                  </label>
                ))}
              </div>
              {!valid && <p role="alert">Choose an end date on or after the baseline cutoff</p>}
              {snapshot && (
                <>
                  <dl className="inv-topic-grid">
                    {[
                      [formatDay(cut.before), raceMoney(snapshot.baseline)],
                      [formatDay(cut.after), raceMoney(snapshot.comparison)],
                      ['Difference', raceMoney(snapshot.net)],
                    ].map(([k, v], idx) => (
                      <div key={idx}>
                        <dt>{k}</dt>
                        <dd style={{ margin: 0 }} className="inv-summary">
                          {v}
                        </dd>
                      </div>
                    ))}
                  </dl>
                  <p>
                    New filings {raceMoney(snapshot.additions)} · amendments{' '}
                    {raceMoney(snapshot.amendments)}
                  </p>
                  <p className="inv-muted">
                    {!isExample &&
                      'Only filings in this file are included. Race, jurisdiction, expenditure type and completeness are unverified. '}
                    Each cutoff uses the latest filing available on that date. Payment dates show
                    when the money was spent.
                  </p>
                </>
              )}
            </section>
          )}
          {snapshot && (
            <section className="inv-card">
              <h2>What changed</h2>
              {snapshot.changes.length === 0 ? (
                <p>No differences between these cutoffs</p>
              ) : (
                <RaceChanges
                  changes={snapshot.changes.slice(0, visible)}
                  source={source}
                  example={isExample}
                />
              )}
              {snapshot.changes.length > visible && (
                <button className="f-btn f-btn-secondary" onClick={() => setVisible(visible + 25)}>
                  Show more changes
                </button>
              )}
              <div className="inv-controls">
                <button
                  className="f-btn f-btn-primary"
                  disabled={preparing}
                  onClick={downloadBrief}
                >
                  {preparing ? 'Preparing PDF…' : 'Prepare briefing PDF'}
                </button>
                {snapshot.changes.length > 0 && (
                  <button
                    className="f-btn f-btn-secondary"
                    onClick={() =>
                      downloadFile(
                        new Blob([makeCsv(briefing(), 'filing_changes')], {
                          type: 'text/csv;charset=utf-8',
                        }),
                        'race-filing-changes.csv',
                      )
                    }
                  >
                    Export filing changes CSV
                  </button>
                )}
                {session.canUseWorkspace && (
                  <button
                    className="f-btn f-btn-secondary"
                    disabled={busy || saved === ownerKey}
                    onClick={async () => {
                      if (
                        await write<SavedSearch>('saved-searches', 'POST', {
                          context,
                        })
                      )
                        markSaved(ownerKey);
                    }}
                  >
                    {busy ? 'Saving…' : saved === ownerKey ? 'Race followed' : 'Follow race'}
                  </button>
                )}
              </div>
              {saved === ownerKey && (
                <p role="status">
                  Both filing cutoffs saved ·{' '}
                  <Link to={withFrom(hrefFor('reports'), loc.pathname + loc.search)}>
                    Saved investigations in My Reports
                  </Link>
                </p>
              )}
              {briefError && <p role="alert">{briefError}</p>}
              {saveError && <p role="alert">{saveError}</p>}
            </section>
          )}
          <section className="inv-card">
            <h2>Compare a filing CSV</h2>
            {cut.file && !currentFile && (
              <p>
                Choose the original CSV to reopen this comparison for {formatDay(cut.before)} to{' '}
                {formatDay(cut.after)}
              </p>
            )}
            <p>
              Choose records for one race and jurisdiction. The file stays in this browser for this
              visit
            </p>
            <div className="inv-controls">
              <label>
                Choose a CSV file
                <input
                  style={{
                    width: '100%',
                    minWidth: 0,
                    boxSizing: 'border-box',
                  }}
                  type="file"
                  accept=".csv,text/csv"
                  onChange={(e) => {
                    const doc = e.target.files?.[0];
                    e.target.value = '';
                    if (doc) void readFile(doc);
                  }}
                />
              </label>
              <button
                className="f-btn f-btn-secondary"
                onClick={() =>
                  downloadFile(
                    new Blob([exampleCsv.split('\r\n').slice(0, 3).join('\r\n') + '\r\n'], {
                      type: 'text/csv',
                    }),
                    'race-watch-template.csv',
                  )
                }
              >
                Download the template
              </button>
              {!isExample && (
                <button className="f-btn f-btn-secondary" onClick={() => reset(true)}>
                  Load the fictional example
                </button>
              )}
              {cut.file && !currentFile && (
                <button className="f-btn f-btn-secondary" onClick={() => reset(false)}>
                  Start a new comparison
                </button>
              )}
            </div>
            {error && <p role="alert">{error}</p>}
            <Link to={sourceLink}>Research money by race</Link>
          </section>
        </div>
      </div>
    </main>
  );
}

function RaceChanges({
  changes,
  source,
  example,
}: {
  changes: ReturnType<typeof raceSnapshot>['changes'];
  source: string;
  example: boolean;
}) {
  const band = useBand();
  const [opened, toggle] = useState<string | null>(null);
  const refs = (c: (typeof changes)[number]) => (
    <>
      <p>{source}</p>
      {c.before && <p>Before · {filingLocator(c.before)}</p>}
      <p>After · {filingLocator(c.after)}</p>
    </>
  );
  const name = (c: (typeof changes)[number]) =>
    c.after.id + (example ? ' · ' + examplePurpose[c.after.id] : '');
  if (band === 'phone')
    return (
      <ul className="inv-records">
        {changes.map((c) => (
          <li className="inv-record" key={c.after.id}>
            <h3>
              {c.after.spender} · {c.before ? 'Amendment' : 'New filing'}
            </h3>
            <p>{name(c)}</p>
            <p>
              {c.before
                ? raceMoney(c.before.cents) +
                  ' → ' +
                  raceMoney(c.after.cents) +
                  ' · ' +
                  raceMoney(c.delta) +
                  ' change'
                : raceMoney(c.after.cents)}
            </p>
            <details>
              <summary>View source</summary>
              {refs(c)}
            </details>
          </li>
        ))}
      </ul>
    );
  return (
    <div className="inv-table-wrap" role="region" aria-label="Filing changes" tabIndex={0}>
      <table>
        <thead>
          <tr>
            {['Item', 'Change', 'Before', 'After', 'Difference', 'Source'].map((t) => (
              <th key={t} scope="col">
                {t}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {changes.map((c) => (
            <Fragment key={c.after.id}>
              <tr>
                <th scope="row">
                  {c.after.spender}
                  <br />
                  <small>{name(c)}</small>
                </th>
                <td>{c.before ? 'Amendment' : 'New filing'}</td>
                <td>{c.before ? raceMoney(c.before.cents) : 'Not filed'}</td>
                <td>{raceMoney(c.after.cents)}</td>
                <td>{raceMoney(c.delta)}</td>
                <td>
                  <button
                    className="f-btn f-btn-secondary f-btn-small"
                    aria-label={'View source for ' + c.after.id}
                    aria-expanded={opened === c.after.id}
                    onClick={() => toggle(opened === c.after.id ? null : c.after.id)}
                  >
                    View source
                  </button>
                </td>
              </tr>
              {opened === c.after.id && (
                <tr>
                  <td colSpan={6}>{refs(c)}</td>
                </tr>
              )}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}
