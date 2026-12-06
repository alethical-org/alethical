import { useState, type ReactNode } from 'react';
import type { Finding } from './api';
import { Source, LocalLink, external, day } from './pieces';
import { displayNote, findingCitation, fieldText, label, money, shareLabel } from './outputs';

export function FindingView({ finding: f, action }: { finding: Finding; action?: ReactNode }) {
  const [copyStatus, setCopyStatus] = useState(''),
    [manual, setManual] = useState('');
  const citations = f.citations.length ? findingCitation(f) : '';
  const first = f.citations.find(
    (c) => c.document_id || external(c.source_url) || external(c.original_url),
  );
  const sourceUrl = external(first?.source_url) ?? external(first?.original_url);
  return (
    <>
      <strong>{f.title}</strong>
      {f.kind === 'payment' && (
        <span>
          {' '}
          · {f.fields.payment_date
            ? day(String(f.fields.payment_date))
            : 'Date not reported'} ·{' '}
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
      {citations && (
        <details className="wk-details">
          <summary>Source details</summary>
          {f.citations.map((c, i) => (
            <Source key={i} citation={c} />
          ))}
        </details>
      )}
      <div className="wk-actions wk-finding-actions">
        {first?.document_id ? (
          <LocalLink
            path={
              '/research/documents/' +
              encodeURIComponent(first.document_id) +
              '?page=' +
              (first.pdf_page ?? first.page ?? 1)
            }
          >
            Open original
          </LocalLink>
        ) : (
          sourceUrl && (
            <a href={sourceUrl} target="_blank" rel="noreferrer">
              View source
            </a>
          )
        )}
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
        {action}
      </div>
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
