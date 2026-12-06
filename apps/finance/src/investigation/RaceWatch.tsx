import { useMemo, useRef, useState } from 'react';
import { Link, useLocation } from '../router';
import { returnTarget, withFrom } from '../returnContext';
import { hrefFor } from '../routes';
import { useAddressState } from '../ui/addressState';
import { BackLink } from '../ui/parts';
import { formatMoney, formatDay } from '../ui/money';
import { downloadFile } from '../workspace/outputs';
import { compareRace, parseRaceFile, asDecimal, raceHeader, type Filing } from './raceChanges';
export function RaceWatch() {
  const loc = useLocation();
  const [cut, set] = useAddressState({ before: '', after: '' });
  const [file, show] = useState<{ name: string; records: Filing[] } | null>(null);
  const [error, fail] = useState('');
  const seq = useRef(0);
  const valid = Boolean(cut.before && cut.after && cut.before <= cut.after);
  const changes = useMemo(
    () => (file && valid ? compareRace(file.records, cut.before, cut.after) : []),
    [file, valid, cut.before, cut.after],
  );
  const sourceLink = withFrom(hrefFor('money-by-race'), loc.pathname + loc.search);
  return (
    <main id="main" className="f-page inv-main">
      <div className="inv-content">
        <BackLink
          {...(returnTarget(loc.search) ?? { name: 'Elections', to: '/research/elections' })}
        />
        <h1 tabIndex={-1}>Race watch</h1>
        <p>Compare independent spending at two filing cutoffs</p>
        <section className="inv-card">
          <h2>Compare a filing CSV</h2>
          <p>Choose records from one race. The file stays in this browser for this visit</p>
          <p>
            <button
              className="f-btn f-btn-secondary"
              onClick={() =>
                downloadFile(
                  new Blob([raceHeader + '\r\n'], { type: 'text/csv' }),
                  'race-watch-template.csv',
                )
              }
            >
              Download the template
            </button>
          </p>
          <label>
            Choose a CSV file{' '}
            <input
              type="file"
              accept=".csv,text/csv"
              onChange={async (e) => {
                const doc = e.target.files?.[0];
                const n = ++seq.current;
                show(null);
                fail('');
                if (!doc) return;
                try {
                  if (doc.size > 8 * 1024 * 1024) throw Error('Choose a file smaller than 8 MB');
                  const records = parseRaceFile(await doc.text());
                  if (n !== seq.current) return;
                  const dates = [...new Set(records.map((r) => r.filed))].sort();
                  show({ name: doc.name, records });
                  set({ before: dates[0], after: dates[dates.length - 1] });
                } catch (ex) {
                  if (n === seq.current)
                    fail(ex instanceof Error ? ex.message : 'Couldn’t read the file');
                }
              }}
            />
          </label>
          {error && <p role="alert">{error}</p>}
          <p>
            <Link to={sourceLink}>Research money by race</Link>
          </p>
        </section>
        {file && (
          <section className="inv-card">
            <h2>What changed</h2>
            <div className="inv-controls">
              <label>
                Baseline cutoff
                <input
                  type="date"
                  value={cut.before}
                  onChange={(e) => set({ before: e.target.value })}
                />
              </label>
              <label>
                Compare with cutoff
                <input
                  type="date"
                  value={cut.after}
                  onChange={(e) => set({ after: e.target.value })}
                />
              </label>
            </div>
            {valid ? (
              <>
                <p>
                  {changes.length
                    ? changes.length +
                      ' changed ' +
                      (changes.length === 1 ? 'item' : 'items') +
                      ' · ' +
                      formatMoney(asDecimal(changes.reduce((sum, r) => sum + r.delta, 0n))) +
                      ' net change'
                    : 'No differences between these cutoffs'}
                </p>
                {changes.map((r) => (
                  <article key={r.after.id} className="inv-record">
                    <h3>
                      {r.after.spender} · {r.before ? 'Amended' : 'New'}
                    </h3>
                    <p>
                      {r.before ? formatMoney(asDecimal(r.before.cents)) + ' → ' : ''}
                      {formatMoney(asDecimal(r.after.cents))} · filed {formatDay(r.after.filed)}
                    </p>
                    <details>
                      <summary>View source</summary>
                      <p>
                        {file.name} · item {r.after.id} ·{' '}
                        {r.before
                          ? 'records ' + r.before.line + ' and ' + r.after.line
                          : 'record ' + r.after.line}{' '}
                        · paid {formatDay(r.after.paid)}
                      </p>
                    </details>
                  </article>
                ))}
                {changes.length > 0 && (
                  <button
                    className="f-btn f-btn-secondary"
                    onClick={() => {
                      const escape = (v: string) => '"' + v.replace(/"/g, '""') + '"';
                      const safe = (s: string) => (/^[=+@\-\t\r]/.test(s) ? "'" + s : s);
                      const rows = changes.map((r) => [
                        safe(r.after.id),
                        safe(r.after.spender),
                        r.before ? 'Amended' : 'New',
                        cut.before,
                        cut.after,
                        r.before ? asDecimal(r.before.cents) : '',
                        asDecimal(r.after.cents),
                        asDecimal(r.delta),
                        String(r.before?.line ?? ''),
                        String(r.after.line),
                        safe(file.name),
                      ]);
                      downloadFile(
                        new Blob(
                          [
                            [
                              'item_id,spender,change_type,cutoff_before,cutoff_after,amount_before,amount_after,difference,before_record,after_record,source',
                              ...rows.map((row) => row.map(escape).join(',')),
                            ].join('\r\n'),
                          ],
                          { type: 'text/csv' },
                        ),
                        'race-filing-changes.csv',
                      );
                    }}
                  >
                    Export filing changes CSV
                  </button>
                )}
              </>
            ) : (
              <p role="alert">Choose an end date on or after the baseline cutoff</p>
            )}
          </section>
        )}
      </div>
    </main>
  );
}
