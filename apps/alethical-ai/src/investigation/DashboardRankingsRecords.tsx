import { useCallback, useState } from 'react';
import { createPortal } from 'react-dom';
import { EvidencePanel, type EvidenceRow } from '../ui/controls';
import { formatDay, formatMoney } from '../ui/money';
import type { RankingKind } from './DashboardRankings';
import { EvidenceContent, type Finding } from './Investigation';
import { useLocation } from '../router';

function field(finding: Finding, name: string) {
  const value = finding.fields[name];
  return typeof value === 'string' && value.trim()
    ? value
    : typeof value === 'number'
      ? String(value)
      : null;
}

function sourceRows(finding: Finding): EvidenceRow[] {
  const values = [
    ['Amount', formatMoney(field(finding, 'amount'))],
    ['Date', formatDay(field(finding, 'date'))],
    ['Filing starts', formatDay(field(finding, 'from_date'))],
    ['Filing through', formatDay(field(finding, 'to_date') ?? field(finding, 'filing_cutoff'))],
    ['Payer', field(finding, 'payer')],
    ['Payer registration', field(finding, 'payer_registration')],
    ['Recipient', field(finding, 'recipient') ?? field(finding, 'payee_as_filed')],
    ['Recipient registration', field(finding, 'recipient_registration')],
    ['Vendor', field(finding, 'vendor')],
    ['Purpose as filed', field(finding, 'purpose_as_filed') ?? field(finding, 'purpose')],
    ['Registration on gift date', field(finding, 'registration_basis')],
    ['Contribution type', field(finding, 'contribution_type')],
    ['Direction', field(finding, 'direction')],
  ];
  return values.flatMap(([label, value]) => (label && value ? [{ label, value }] : []));
}

export function DashboardRankingsRecords({
  records,
  kind,
  group,
  measure,
  editable,
  choiceId,
  picks,
  toggle,
}: {
  records: Finding[];
  kind: RankingKind;
  group: string;
  measure: string;
  editable: boolean;
  choiceId?: string;
  picks: ReadonlySet<string>;
  toggle: (row: Finding, checked: boolean) => void;
}) {
  const [active, setActive] = useState<Finding | null>(null);
  const close = useCallback(() => setActive(null), []);
  const location = useLocation();
  const show = (finding: Finding, opener: HTMLElement) => {
    opener.focus({ preventScroll: true });
    setActive(finding);
  };
  const house = kind === 'house-spending';
  const outside = kind === 'outside-spending';
  const party = kind === 'party-donors';
  const cols = [
    'Date',
    ...(house && group === 'categories' ? ['Vendor'] : []),
    ...(house || kind === 'lobbyist-donors' ? ['Campaign'] : []),
    ...(outside ? ['Candidate', measure === 'total' ? 'Direction' : 'Purpose'] : []),
    'Amount',
    ...(house ? ['Purpose as filed'] : party ? ['Filing'] : []),
  ];
  function cell(finding: Finding, col: string) {
    const citation = finding.citations[0];
    switch (col) {
      case 'Date':
        return formatDay(field(finding, 'date')) ?? 'Date unavailable';
      case 'Vendor':
        return field(finding, 'payee_as_filed') ?? 'Vendor unavailable';
      case 'Campaign':
        return (
          (house ? field(finding, 'payer') : field(finding, 'recipient')) ?? 'Campaign unavailable'
        );
      case 'Filing':
        return (
          <>
            {citation?.source}
            <small>{citation?.locator}</small>
          </>
        );
      case 'Purpose':
      case 'Purpose as filed':
        return (
          field(finding, 'purpose_as_filed') ?? field(finding, 'purpose') ?? 'No purpose filed'
        );
      case 'Direction':
        return field(finding, 'direction') ?? 'Direction not reported';
      case 'Candidate':
        return field(finding, 'recipient') ?? 'Candidate unavailable';
      default:
        return null;
    }
  }
  return (
    <>
      <div className="rank-table-wrap">
        <table className="rank-record-table" aria-label="Underlying records" role="table">
          <thead role="rowgroup">
            <tr role="row">
              {editable && (
                <th scope="col" role="columnheader">
                  <span className="f-visually-hidden">Select</span>
                </th>
              )}
              {cols.map((col) => (
                <th
                  scope="col"
                  role="columnheader"
                  className={col === 'Amount' ? 'rank-number' : undefined}
                  key={col}
                >
                  {col}
                </th>
              ))}
              <th scope="col" role="columnheader">
                Source
              </th>
            </tr>
          </thead>
          <tbody role="rowgroup">
            {records.map((finding) => {
              const amount = formatMoney(field(finding, 'amount'));
              const date = formatDay(field(finding, 'date'));
              const label = [finding.title, date, amount].filter(Boolean).join(' · ');
              const hasOriginal = finding.citations.some((c) => c.original_url || c.document_id);
              const isDownload =
                !hasOriginal &&
                finding.citations.some((c) => /download/i.test([c.source, c.locator].join(' ')));
              const sourceLabel = isDownload ? 'View download row' : 'View filing';
              return (
                <tr role="row" key={finding.id}>
                  {editable && (
                    <td role="cell" className="rank-select">
                      <label>
                        <input
                          data-report-choice={choiceId}
                          type="checkbox"
                          aria-label={'Select ' + label}
                          checked={picks.has(finding.id)}
                          onChange={(e) => toggle(finding, e.target.checked)}
                        />
                      </label>
                    </td>
                  )}
                  {cols.map((col) => (
                    <td
                      key={col}
                      role="cell"
                      data-label={col}
                      className={col === 'Amount' ? 'rank-number' : undefined}
                    >
                      {col === 'Amount' ? (
                        <span>{amount ?? 'Amount unavailable'}</span>
                      ) : (
                        <span>{cell(finding, col)}</span>
                      )}
                    </td>
                  ))}
                  <td role="cell" className="rank-source" data-label="Source">
                    <button
                      type="button"
                      aria-label={sourceLabel + ': ' + label}
                      aria-haspopup="dialog"
                      onClick={(e) => show(finding, e.currentTarget)}
                    >
                      {sourceLabel}
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {active &&
        createPortal(
          <EvidencePanel
            evidence={{
              title: active.title,
              authority:
                active.kind === 'payment'
                  ? 'Payment'
                  : active.kind === 'contribution'
                    ? 'Contribution'
                    : 'Reported spending',
              rows: sourceRows(active),
              checked: null,
            }}
            onClose={close}
          >
            <EvidenceContent
              showAmounts={false}
              finding={active}
              position={location.pathname + location.search}
            />
            {active.qualifications.map((note) => (
              <p key={note}>{note}</p>
            ))}
          </EvidencePanel>,
          document.querySelector('.f-app') ?? document.body,
        )}
    </>
  );
}
