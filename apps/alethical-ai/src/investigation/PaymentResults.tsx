import { Fragment, useId, useState, type ReactNode } from 'react';
import { cameByHistory, Link } from '../router';
import { readDraft, saveDraft } from '../ui/drafts';
import { withFrom } from '../returnContext';
import { hrefFor } from '../routes';
import { formatDay, formatMoney } from '../ui/money';
import type { Finding } from './Investigation';

type Props = {
  findings: Finding[];
  position: string;
  evidenceKey: string;
  exactPayee: string | null;
  confirmed: boolean;
  editable: boolean;
  choiceId?: string;
  disabled: boolean;
  selected: ReadonlyMap<string, unknown>;
  toggle: (finding: Finding, checked: boolean) => void;
  evidence: (finding: Finding) => ReactNode;
};

function filedText(value: unknown) {
  return typeof value === 'string' && value.trim() ? value : null;
}

export function PaymentResults({
  findings,
  position,
  evidenceKey,
  exactPayee,
  confirmed,
  editable,
  choiceId,
  disabled,
  selected,
  toggle,
  evidence,
}: Props) {
  const prefix = useId();
  const [open, setOpen] = useState<ReadonlySet<string>>(() => {
    const saved = cameByHistory() ? readDraft<string[]>(evidenceKey) : null;
    return new Set(Array.isArray(saved) ? saved : []);
  });
  const groups = new Map<string, Finding[]>();
  for (const finding of findings) {
    const { payer_registration, payer } = finding.fields;
    // Keep distinct source spellings visible and never group unidentified payers by name.
    const key = payer_registration ? JSON.stringify([payer_registration, payer]) : finding.id;
    const group = groups.get(key);
    if (group) group.push(finding);
    else groups.set(key, [finding]);
  }
  const showPayee = !exactPayee || findings.some((f) => f.fields.payee_as_filed !== exactPayee);
  const subject = confirmed ? 'Payments' : 'Reported expenditures';
  const heading = exactPayee
    ? `${subject} to “${exactPayee}”, by registration`
    : `${subject} by registration`;
  const columns = 5 + Number(editable) + Number(showPayee);
  return (
    <section
      className="discovery-payments"
      id="investigation-evidence"
      tabIndex={-1}
      aria-labelledby={prefix + '-title'}
    >
      <h2 id={prefix + '-title'}>{heading}</h2>
      <table aria-labelledby={prefix + '-title'} role="table">
        <thead role="rowgroup">
          <tr role="row">
            {editable && (
              <th scope="col" role="columnheader">
                <span className="f-visually-hidden">Select</span>
              </th>
            )}
            <th scope="col" role="columnheader">
              Payment date
            </th>
            <th scope="col" role="columnheader">
              Amount
            </th>
            {showPayee && (
              <th scope="col" role="columnheader">
                Payee as filed
              </th>
            )}
            <th scope="col" role="columnheader">
              Purpose as filed
            </th>
            <th scope="col" role="columnheader">
              Download row
            </th>
            <th scope="col" role="columnheader">
              Source
            </th>
          </tr>
        </thead>
        {[...groups].map(([group, rows]) => {
          const { payer_registration, payer } = rows[0].fields;
          const registration = filedText(payer_registration);
          const name = filedText(payer) ?? 'Payer not given';
          return (
            <tbody key={group} role="rowgroup">
              <tr role="row" className="discovery-group">
                <th colSpan={columns} scope="rowgroup" role="rowheader">
                  {registration ? (
                    <Link to={withFrom(hrefFor('committee', { id: registration }), position)}>
                      {name} · #{registration}
                    </Link>
                  ) : (
                    name
                  )}
                </th>
              </tr>
              {rows.map((f) => {
                const number = f.citations
                  .map(
                    (c) => /^Board expenditure download, record (\d+)$/.exec(c.locator ?? '')?.[1],
                  )
                  .find(Boolean);
                const id = prefix + '-' + f.id;
                const date = formatDay(filedText(f.fields.payment_date)) || 'Not given';
                const amount = formatMoney(filedText(f.fields.amount)) || 'Not given';
                const label = [f.title, date, amount, number ? 'record ' + number : '']
                  .filter(Boolean)
                  .join(' · ');
                return (
                  <Fragment key={f.id}>
                    <tr
                      role="row"
                      className="discovery-payment"
                      data-selected={selected.has(f.id) || undefined}
                    >
                      {editable && (
                        <td role="cell" className="discovery-choose">
                          <label>
                            <input
                              data-report-choice={choiceId}
                              type="checkbox"
                              aria-label={'Select ' + label}
                              disabled={disabled}
                              checked={selected.has(f.id)}
                              onChange={(e) => toggle(f, e.target.checked)}
                            />
                          </label>
                        </td>
                      )}
                      <td role="cell" data-label="Payment date">
                        {date}
                      </td>
                      <td role="cell" className="discovery-amount" data-label="Amount">
                        {amount}
                      </td>
                      {showPayee && (
                        <td role="cell" data-label="Payee as filed">
                          {filedText(f.fields.payee_as_filed) ?? 'Not given'}
                        </td>
                      )}
                      <td role="cell" data-label="Purpose as filed">
                        {filedText(f.fields.purpose_as_filed) ?? 'Not given'}
                      </td>
                      <td role="cell" data-label="Download row">
                        {number ?? 'Not given'}
                      </td>
                      <td role="cell" className="discovery-payment-source">
                        <button
                          aria-expanded={open.has(f.id)}
                          aria-controls={id}
                          aria-label={'View source for ' + label}
                          type="button"
                          onClick={() => {
                            const next = new Set(open);
                            if (next.has(f.id)) next.delete(f.id);
                            else next.add(f.id);
                            saveDraft(evidenceKey, [...next]);
                            setOpen(next);
                          }}
                        >
                          View source
                        </button>
                        {f.qualifications.map((q) => (
                          <small key={q}>{q}</small>
                        ))}
                      </td>
                    </tr>
                    <tr
                      role="row"
                      hidden={!open.has(f.id)}
                      id={id}
                      className="discovery-payment-evidence"
                    >
                      <td role="cell" colSpan={columns}>
                        {open.has(f.id) && evidence(f)}
                      </td>
                    </tr>
                  </Fragment>
                );
              })}
            </tbody>
          );
        })}
      </table>
    </section>
  );
}
