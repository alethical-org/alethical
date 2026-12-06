import { useState } from 'react';
import type { Finding } from './api';
import { Source } from './pieces';
import { displayNote, findingCitation, fieldText, label, money, shareLabel } from './outputs';

export function FindingView({ finding: f }: { finding: Finding }) {
  const [copyStatus, setCopyStatus] = useState(''),
    [manual, setManual] = useState('');
  const citations = f.citations.length ? findingCitation(f) : '';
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
      {!!f.export_rows.chart?.length && (
        <div className="wk-chart">
          <table>
            <caption>Saved chart figures</caption>
            <thead>
              <tr>
                <th scope="col">Location</th>
                <th scope="col">Cash</th>
                <th scope="col">Share of cash</th>
                <th scope="col">Rows</th>
              </tr>
            </thead>
            <tbody>
              {f.export_rows.chart.map((row, i) => (
                <tr key={i}>
                  <th scope="row">{String(row.group ?? 'Not reported')}</th>
                  <td>{row.amount == null ? 'Not reported' : money(String(row.amount))}</td>
                  <td>{shareLabel(row.share_of_in_scope_dollars)}</td>
                  <td>{row.rows_behind_group ?? 'Not reported'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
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
        <p key={q}>{displayNote(q)}</p>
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
