import { useState, type ReactNode } from 'react';
import type { Finding } from './api';
import { citationAction } from '../sourceLinks';
import { Source, LocalLink, external, day, heldSourcePath } from './pieces';
import {
  displayNote,
  findingCitation,
  findingFields,
  fieldText,
  label,
  money,
  shareLabel,
} from './outputs';

export function FindingView({ finding: f, action }: { finding: Finding; action?: ReactNode }) {
  const [copyStatus, setCopyStatus] = useState(''),
    [manual, setManual] = useState('');
  const payment =
    f.kind === 'payment' && f.export_rows.payment?.length === 1
      ? f.export_rows.payment[0]
      : undefined;
  const paymentDate = f.fields.payment_date ?? payment?.payment_date;
  const paymentAmount = f.fields.amount ?? payment?.amount;
  const citations = f.citations.length ? findingCitation(f) : '';
  const first =
    f.citations.find((c) => heldSourcePath(c)) ??
    f.citations.find((c) => external(c.original_url) || external(c.source_url));
  const localPath = first ? heldSourcePath(first) : null;
  const page = first?.pdf_page ?? first?.page;
  const sourceUrl = external(first?.original_url) ?? external(first?.source_url);
  return (
    <>
      {f.kind === 'filing_flow' && f.fields.from_path && f.fields.to_path ? (
        <strong>
          <LocalLink path={String(f.fields.from_path)}>{String(f.fields.from_name)}</LocalLink>
          {' · '}
          {String(f.fields.relationship)}
          {' · '}
          <LocalLink path={String(f.fields.to_path)}>{String(f.fields.to_name)}</LocalLink>
        </strong>
      ) : (
        <strong>{f.title}</strong>
      )}
      {f.kind === 'filing_flow' && f.fields.amount != null && (
        <span className="wk-flow-value">
          <strong>{money(String(f.fields.amount))}</strong>
          {f.fields.share && <> · {f.fields.share} of contributions received</>}
          {f.fields.payment_date && <> · {day(String(f.fields.payment_date))}</>}
        </span>
      )}
      {f.kind === 'payment' && (
        <span>
          {' '}
          · {paymentDate ? day(String(paymentDate)) : 'Date not reported'} ·{' '}
          {paymentAmount != null ? money(String(paymentAmount)) : 'Amount not reported'}
        </span>
      )}
      {f.kind !== 'filing_flow' && !!f.export_rows.chart?.length && (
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
            {findingFields(f).map(([k, v]) => (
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
            <Source key={i} citation={c} primaryHref={localPath ?? sourceUrl} />
          ))}
        </details>
      )}
      <div className="wk-actions wk-finding-actions">
        {localPath ? (
          <LocalLink path={localPath}>
            {citationAction(first!, 'Open original')}
            {page ? ' · page ' + page : ''}
          </LocalLink>
        ) : (
          sourceUrl && (
            <a href={sourceUrl} target="_blank" rel="noreferrer">
              {citationAction(first!, 'View source')}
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
