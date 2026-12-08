import { useReportSelection } from '../../workspace/useReportSelection';
import { useId, useState } from 'react';
import { useRead } from '../../api/read';
import { useResearchSession } from '../../auth/session';
import { safeFrom, withFrom } from '../../returnContext';
import { Link } from '../../router';
import { readDraft, saveDraft } from '../../ui/drafts';
import { KeepFindings } from '../../workspace/actions';
import type { Citation } from '../../workspace/api';
import { money } from '../../workspace/outputs';
import { day } from '../../workspace/pieces';
import { filingEndpoint, FilingSourceLink } from './OriginalFilingRows';
import './filingMoneyFlow.css';

type Edge = {
  id: string;
  title: string;
  fields: {
    from_name: string;
    from_path: string;
    to_name: string;
    to_path: string;
    relationship: string;
    schedule: string;
    amount: string | null;
    cash?: string;
    in_kind?: string;
    denominator?: string;
    share?: string;
    payment_date?: string;
    purpose?: string;
    direction?: string;
  };
  citations: Citation[];
};
type FilingChart = {
  scope: Record<string, unknown>;
  source_version: string;
  findings: Edge[];
  gaps: string[];
};

const title = 'Money flow · one vendor payment from the Jan 1 – Sep 20, 2022 filing';

function Entity({
  name,
  path,
  here,
  rowKey,
}: {
  name: string;
  path: string;
  here: string;
  rowKey: string;
}) {
  const route = safeFrom(path);
  return route ? (
    <Link data-return-key={rowKey} to={withFrom(route, here)}>
      {name}
    </Link>
  ) : (
    <strong>{name}</strong>
  );
}

function Chart({
  chart,
  here,
  showExpenditure,
}: {
  chart: FilingChart;
  here: string;
  showExpenditure: boolean;
}) {
  const { email } = useResearchSession();
  const selectionKey =
    'filing-flow-selection:' + JSON.stringify([email, here, chart.source_version]);
  const [choice, select] = useState<{ key: string; ids: string[] }>();
  const previous = choice?.key === selectionKey ? choice.ids : readDraft<unknown>(selectionKey);
  const selected: string[] = Array.isArray(previous)
    ? previous.filter((v): v is string => typeof v === 'string')
    : [];
  const mode = useReportSelection(
    selectionKey,
    () => {
      saveDraft(selectionKey, []);
      select({ key: selectionKey, ids: [] });
    },
    'filing-flow',
  );
  const payment = chart.findings.find((r) => r.id === 'payment');
  const purpose = chart.findings.find((r) => r.id === 'purpose');
  const active = chart.findings.filter((r) => selected.includes(r.id));
  function toggle(id: string) {
    const ids = selected.includes(id)
      ? selected.filter((value) => value !== id)
      : [...selected, id];
    saveDraft(selectionKey, ids);
    select({ key: selectionKey, ids });
  }
  return (
    <>
      {!!chart.findings.length && mode.control}
      <ol className="filing-flow-edges" aria-label="Reported relationships">
        {chart.findings.map(({ id, fields: f, citations }) => {
          const cash = f.cash != null && f.in_kind != null;
          return (
            <li className={mode.active ? 'has-picker' : ''} key={id}>
              {mode.active && (
                <label className="filing-flow-pick">
                  <input
                    data-report-choice={mode.choiceId}
                    type="checkbox"
                    aria-label={`Select ${f.from_name} · ${f.relationship} · ${f.to_name}`}
                    checked={selected.includes(id)}
                    onChange={() => toggle(id)}
                  />
                </label>
              )}
              <div className="filing-flow-edge">
                <Entity
                  name={f.from_name}
                  path={f.from_path}
                  here={here}
                  rowKey={`flow-${id}-from`}
                />
                <span
                  className={'filing-flow-line' + (id === 'purpose' ? ' purpose' : '')}
                  aria-hidden="true"
                />
                <Entity name={f.to_name} path={f.to_path} here={here} rowKey={`flow-${id}-to`} />
                <p className="filing-flow-caption">
                  <strong>{f.relationship}</strong>
                  {cash
                    ? ` · ${money(f.cash!)} cash + ${money(f.in_kind!)} in-kind`
                    : f.amount !== null && ` · ${money(f.amount)}`}
                  {f.payment_date && ` · ${day(f.payment_date)}`}
                  {f.share &&
                    f.denominator &&
                    f.amount &&
                    ` · ${money(f.amount)} of ${money(f.denominator)} total contributions (${f.share})`}
                </p>
                <FilingSourceLink
                  citation={citations[0]}
                  row={id}
                  here={here}
                  returnKey={`flow-${id}-source`}
                  label={'View ' + f.schedule}
                  className="filing-flow-source"
                />
              </div>
            </li>
          );
        })}
      </ol>
      <p className="filing-flow-note">
        Solid line: reported transfer of value. Dotted line: electoral purpose recorded for the ads.
      </p>
      {chart.gaps.map((gap) => (
        <p className="filing-flow-note" key={gap}>
          {gap}
        </p>
      ))}
      {showExpenditure && payment && purpose && (
        <section className="filing-flow-expense" aria-label="Expenditure row">
          <h3>Which candidates did this committee support or oppose?</h3>
          <p>One payment from Schedule B3</p>
          <div className="filing-flow-expense-row">
            <div>
              {mode.active && (
                <label className="filing-flow-pick">
                  <input
                    data-report-choice={mode.choiceId}
                    type="checkbox"
                    aria-label="Select expenditure row"
                    checked={selected.includes(payment.id)}
                    onChange={() => toggle(payment.id)}
                  />
                </label>
              )}
              <Entity
                name={purpose.fields.to_name}
                path={purpose.fields.to_path}
                here={here}
                rowKey="expense-subject"
              />
            </div>
            <dl>
              <div>
                <dt>Support</dt>
                <dd>
                  {payment.fields.amount != null && payment.fields.direction === 'For'
                    ? money(payment.fields.amount)
                    : 'Not established'}
                </dd>
              </div>
              <div>
                <dt>Oppose</dt>
                <dd>Not established</dd>
              </div>
              <div>
                <dt>Vendor · purpose · date</dt>
                <dd>
                  <Entity
                    name={payment.fields.to_name}
                    path={payment.fields.to_path}
                    here={here}
                    rowKey="expense-vendor"
                  />
                  {' · '}
                  {payment.fields.purpose}
                  {payment.fields.payment_date && ' · ' + day(payment.fields.payment_date)}
                </dd>
              </div>
            </dl>
            <FilingSourceLink
              citation={payment.citations[0]}
              row={payment.id}
              here={here}
              returnKey="expense-source"
              label="View Schedule B3"
            />
          </div>
        </section>
      )}
      {mode.active && active.length > 0 && (
        <div className="filing-flow-save">
          <KeepFindings
            onSaved={mode.onSaved}
            context={{
              question: title,
              scope: chart.scope,
              trail: [],
              position: here,
            }}
            sourceVersion={chart.source_version}
            findings={active.map(({ id, title }) => ({ id, title }))}
          />
        </div>
      )}
    </>
  );
}

export function FilingMoneyFlow({
  here,
  showExpenditure = false,
}: {
  here: string;
  showExpenditure?: boolean;
}) {
  const chart = useRead<FilingChart>(filingEndpoint, { sharePending: true });
  const label = useId();
  return (
    <section
      id="pro-jobs-filing-flow"
      tabIndex={-1}
      className="filing-money-flow"
      aria-labelledby={label}
    >
      <h2 id={label}>{title}</h2>
      {chart.data ? (
        <Chart chart={chart.data} here={here} showExpenditure={showExpenditure} />
      ) : chart.failed || chart.notFound ? (
        <div role="alert">
          Couldn’t load this filing chart
          <button type="button" className="f-btn f-btn-secondary" onClick={chart.retry}>
            Try again
          </button>
        </div>
      ) : (
        <p role="status">Loading filing chart…</p>
      )}
    </section>
  );
}
