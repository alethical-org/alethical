import { useId, useMemo, useState } from 'react';
import type { InvestigationRequest } from './answerRequest';
import { useFinanceSession } from '../auth/session';
import { Link, useLocation } from '../router';
import { withFrom, returnTarget } from '../returnContext';
import { hrefFor } from '../routes';
import { useLiveSearch } from '../search/useLiveSearch';
import { readDraft, saveDraft } from '../ui/drafts';
import { BackLink } from '../ui/parts';
import { formatDay, formatMoney } from '../ui/money';
import { KeepFindings, SaveSearch, SaveProgress } from '../workspace/actions';
import { ContributionQuestion } from './ContributionQuestion';
import { RelatedRecords } from './RelatedRecords';
import { investigate } from './navigation';
import './investigation.css';

type Citation = {
  source: string;
  source_url?: string;
  locator?: string;
  retrieved_at?: string;
  source_version?: string;
  original_url?: string;
  document_id?: string;
  pdf_page?: number;
  page?: number;
};
type Finding = {
  id: string;
  title: string;
  kind: string;
  fields: Record<string, unknown>;
  citations: Citation[];
  qualifications: string[];
};
type SelectedFinding = { id: string; title: string; amount?: string | null };
export type Answer = {
  state: string;
  title?: string;
  scope?: Record<string, unknown>;
  findings: Finding[];
  source_version?: string;
  amount?: string | null;
  amount_count?: number;
  registrations?: number;
  first_date?: string;
  last_date?: string;
  total?: number;
  has_more?: boolean;
  gaps?: string[];
  comparison?: { description: string; gap: string };
  choices?: string[];
  payer_options?: { value: string; label: string }[];
  more_payers?: boolean;
  paid_confirmed?: boolean;
  relations?: {
    subject: string;
    object: string;
    relation: string;
    basis: string[];
  }[];
};
const fieldLabels: Record<string, string> = {
  payer: 'Payer',
  payer_registration: 'Registration',
  payee_as_filed: 'Payee as filed',
  payment_date: 'Payment date',
  amount: 'Reported total',
  purpose_as_filed: 'Filed purpose',
  filing_year: 'Filing year',
  unpaid_amount: 'Reported unpaid',
  in_kind: 'In kind',
  transaction_type: 'Transaction type',
  alternative_order: 'Alternate order ID',
  property: 'Property as printed',
  bill_to: 'Bill to',
  calculated_rate_percent: 'Calculated commission rate',
  listed_rate_percent: 'Listed commission rate',
  net_amount_due: 'Net amount due',
  order_number: 'Order number',
};
function fieldLabel(key: string) {
  return fieldLabels[key] ?? (key.charAt(0).toUpperCase() + key.slice(1)).replaceAll('_', ' ');
}
function valueFor(key: string, value: unknown) {
  if (value === null || value === undefined || value === '') return 'Not given';
  if (
    [
      'amount',
      'unpaid_amount',
      'paid',
      'gross',
      'net',
      'commission',
      'gross_billed',
      'listed_commission',
      'net_amount_due',
      'gross_order',
      'net_order',
      'scheduled_gross',
      'scheduled_net',
      'amount_paid',
    ].includes(key) &&
    typeof value === 'string' &&
    /^-?\d+(\.\d+)?$/.test(value)
  )
    return formatMoney(value);
  if (key.endsWith('_rate_percent') && value != null) return String(value) + '%';
  if (typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value)) return formatDay(value);
  if (Array.isArray(value))
    return value
      .map((v) => (typeof v === 'object' ? Object.values(v).join(' · ') : String(v)))
      .join(' · ');
  return typeof value === 'object'
    ? Object.values(value as Record<string, unknown>).join(' · ')
    : String(value);
}
function dateRange(first: string, last?: string) {
  const start = formatDay(first);
  const end = formatDay(last);
  if (!end || first === last) return start;
  return (first.slice(0, 4) === last?.slice(0, 4) ? start?.split(',')[0] : start) + ' to ' + end;
}
function Evidence({ finding, position }: { finding: Finding; position: string }) {
  const [copy, setCopy] = useState('');
  const ident = useId();
  const amounts = Object.entries(finding.fields)
    .filter(
      ([key, value]) =>
        typeof value === 'string' &&
        /amount|gross|net|commission|^paid$/.test(key) &&
        /^-?\d+(\.\d+)?$/.test(value),
    )
    .map(([key, value]) => [
      fieldLabel(key),
      new Intl.NumberFormat('en-US', {
        style: 'currency',
        currency: 'USD',
        minimumFractionDigits: 2,
        maximumFractionDigits: 4,
      }).format(Number(value)),
    ]);
  const citationText = [
    finding.title,
    ...amounts.map(([label, value]) => label + ' · ' + value),
    ...finding.citations.map((c) =>
      [c.source, c.locator, c.retrieved_at, c.source_url].filter(Boolean).join(' · '),
    ),
  ].join('\n');
  return (
    <details>
      <summary>
        View source
        <span className="f-visually-hidden"> for {finding.title}</span>
      </summary>
      {amounts.map(([key, value]) => (
        <p key={key}>
          {key} · {value}
        </p>
      ))}
      {finding.citations.map((c, i) => (
        <div key={i}>
          <p>
            <strong>{c.source}</strong>
            {c.locator && <> · {c.locator}</>}
          </p>
          {c.retrieved_at && <p>Retrieved {formatDay(c.retrieved_at.slice(0, 10))}</p>}
          {c.document_id && c.original_url?.startsWith('/api/') && (
            <Link
              to={withFrom(
                hrefFor(
                  'source-document',
                  { id: c.document_id },
                  {
                    page: String(c.pdf_page ?? c.page ?? 1),
                    version: c.source_version ?? '',
                  },
                ),
                position,
              )}
            >
              Open original{c.pdf_page ? ' · page ' + c.pdf_page : ''}
            </Link>
          )}
          {c.original_url?.startsWith('https://') && (
            <p>
              <a href={c.original_url} target="_blank" rel="noreferrer">
                Open original{c.pdf_page ? ' · page ' + c.pdf_page : ''}
              </a>
            </p>
          )}
          {c.source_url && !c.original_url && /^https?:\/\//.test(c.source_url) && (
            <p>
              <a href={c.source_url} target="_blank" rel="noreferrer">
                Open publisher’s source
              </a>
            </p>
          )}
        </div>
      ))}
      <button
        className="f-btn f-btn-secondary f-btn-small"
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(citationText);
            setCopy('Citation copied');
          } catch {
            setCopy(citationText);
          }
        }}
      >
        Copy citation
      </button>
      <span id={ident} role="status">
        {copy}
      </span>
    </details>
  );
}
export function Investigation({ request }: { request: InvestigationRequest }) {
  const { state, set, geography, path, read, people } = request;
  const location = useLocation();
  const position = location.pathname + location.search;
  const { canEdit, email } = useFinanceSession();
  const [typed, type, apply] = useLiveSearch(state.q, position, (q) =>
    set({ q, kind: '', offset: '', payer: '', version: '' }),
  );
  const a = read.data;
  const retained = Boolean(a && read.dataPath && read.dataPath !== path);
  const previous = new URLSearchParams(read.dataPath?.split('?')[1]);
  const current = a?.findings ?? [];
  const back = returnTarget(location.search) ?? { to: '/home', name: 'Home' };
  const [selection, setSelection] = useState<{
    scope: string;
    rows: Map<string, SelectedFinding>;
  }>({ scope: '', rows: new Map() });
  const scopeKey =
    'investigation-selection:' + JSON.stringify([email, a?.scope, a?.source_version]);
  const selected = useMemo(
    () =>
      selection.scope === scopeKey
        ? selection.rows
        : new Map(readDraft<[string, SelectedFinding][]>(scopeKey) ?? []),
    [selection, scopeKey],
  );
  const subtotal = useMemo(() => {
    if (!selected.size || a?.scope?.kind === 'document') return null;
    let tenThousandths = 0n;
    for (const item of selected.values()) {
      const parts = /^(-?)(\d+)(?:\.(\d{1,4}))?$/.exec(item.amount ?? '');
      if (!parts) return null;
      const value = BigInt(parts[2]) * 10000n + BigInt((parts[3] ?? '').padEnd(4, '0'));
      tenThousandths += parts[1] ? -value : value;
    }
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: 'USD',
      maximumFractionDigits: 0,
      minimumFractionDigits: 0,
    }).format(tenThousandths / 10000n);
  }, [selected, a?.scope?.kind]);
  const context = {
    question: state.q,
    scope: a?.scope ?? {},
    trail: [{ label: back.name, path: back.to }],
    position,
  };
  const number = a?.total ?? 0;
  const start = Number(state.offset) || 0;
  const [payerInput, updatePayer] = useState<string | null>(null);
  const filter = (payer: string) => set({ payer, offset: '', version: '' });
  return (
    <main id="main" className="f-page inv-main">
      <div className="inv-content">
        <BackLink {...back} />
        <label className="inv-question-label" htmlFor="investigate-q">
          What are you investigating?
        </label>
        <form
          className="f-home-search"
          role="search"
          onSubmit={(e) => {
            e.preventDefault();
            apply();
          }}
        >
          <input
            id="investigate-q"
            type="search"
            className="f-field f-home-field"
            value={typed}
            onChange={(e) => type(e.target.value)}
          />
          <button className="f-btn" type="submit">
            Search
          </button>
        </form>
        {read.loading && <p role="status">Searching records…</p>}
        {retained && (
          <p role="status">
            {read.pending ? 'Updating results' : 'Previous results'} · showing “{previous.get('q')}”
            {previous.get('year') && ' · ' + previous.get('year')}
            {previous.get('payer') && ' · payer #' + previous.get('payer')}
            {Number(previous.get('offset')) > 0 &&
              ' · page ' + (Math.floor(Number(previous.get('offset')) / 25) + 1)}
          </p>
        )}
        {read.failed && (
          <section role="alert">
            <p>Couldn’t load the records</p>
            <button className="f-btn" onClick={read.retry}>
              Try again
            </button>
          </section>
        )}
        {geography && <ContributionQuestion {...geography} position={position} result={people} />}
        {a && !geography && (
          <section className="inv-card" aria-label="Investigation answer">
            {a.state === 'reported' ? (
              <>
                {a.registrations == null && (
                  <h1 tabIndex={-1}>
                    {a.scope?.term === 'kstp-airtime' && current[0]?.fields.gross_billed ? (
                      <>
                        {formatMoney(String(current[0].fields.gross_billed))} gross on invoice{' '}
                        <span className="inv-keep-together">
                          {String(current[0].fields.invoice_number)}
                        </span>
                        {' · '}
                        {formatMoney(String(current[0].fields.listed_commission))} listed commission
                      </>
                    ) : (
                      (a.title ?? a.scope?.term?.toString() ?? state.q)
                    )}
                  </h1>
                )}
                {a.scope?.term === 'kstp-airtime' && (
                  <p>Billed amounts from KSTP-TV’s FCC political file, not payments</p>
                )}
                {a.registrations != null && (
                  <>
                    <h1 className="inv-answer-figures" tabIndex={-1}>
                      <a href="#investigation-evidence">
                        {a.registrations} {a.paid_confirmed ? 'paying' : 'reporting'}{' '}
                        {a.registrations === 1 ? 'registration' : 'registrations'}
                        {a.amount != null && <> · {formatMoney(a.amount)}</>}
                        {a.first_date && (
                          <>
                            {' '}
                            ·{' '}
                            {dateRange(a.first_date, a.last_date)?.replace(
                              /(\w{3}) (\d{1,2})/g,
                              '$1\u00a0$2',
                            )}
                          </>
                        )}
                      </a>
                    </h1>
                    <p className="inv-muted">
                      From {number} reported expenditure {number === 1 ? 'row' : 'rows'}
                      {a.amount_count !== number ? ' · available amounts only' : ''}
                    </p>
                  </>
                )}
                {a.scope?.kind !== 'document' &&
                  ((a.payer_options?.length ?? 0) > 1 || state.payer) && (
                    <details>
                      <summary>
                        Filters ·{' '}
                        {a.scope?.kind === 'purpose' ? 'Filed purpose' : 'Exact filed name'} ·{' '}
                        {number} {number === 1 ? 'row' : 'rows'}
                        {a.scope?.year ? ' · ' + a.scope.year : ''}
                      </summary>
                      <form
                        className="inv-controls"
                        onSubmit={(e) => {
                          e.preventDefault();
                          filter((payerInput ?? state.payer).trim());
                        }}
                      >
                        {!a.more_payers ? (
                          <label>
                            Payer
                            <select value={state.payer} onChange={(e) => filter(e.target.value)}>
                              <option value="">Any committee</option>
                              {a.payer_options?.map((p) => (
                                <option key={p.value} value={p.value}>
                                  {p.label} (#{p.value})
                                </option>
                              ))}
                            </select>
                          </label>
                        ) : (
                          <>
                            <label>
                              Payer registration
                              <input
                                value={payerInput ?? state.payer}
                                onChange={(e) => updatePayer(e.target.value)}
                              />
                            </label>
                            <button className="f-btn f-btn-secondary">Apply</button>
                          </>
                        )}
                        {state.payer && (
                          <button
                            type="button"
                            onClick={() => {
                              updatePayer(null);
                              filter('');
                            }}
                          >
                            Show all payers
                          </button>
                        )}
                      </form>
                    </details>
                  )}
                {Boolean(a.relations?.length) && (
                  <details>
                    <summary>How these records connect</summary>
                    {a.relations?.map((rel) => (
                      <p key={rel.subject + rel.object}>{rel.basis.join(' · ')}</p>
                    ))}
                  </details>
                )}
                {a.gaps
                  ?.filter((g) => g !== a.comparison?.gap)
                  .map((g) => (
                    <p className="inv-muted" key={g}>
                      {g}
                    </p>
                  ))}
                {canEdit && !retained && (
                  <div className="inv-save-options">
                    <div>
                      <SaveSearch context={context} />
                      <p>Run this question and its filters again on current records</p>
                    </div>
                    {a.source_version && (
                      <div>
                        <SaveProgress
                          context={context}
                          sourceVersion={a.source_version}
                          findings={[...selected.values()]}
                        />
                        <p>Keep this investigation and its selected rows in a report draft</p>
                      </div>
                    )}
                  </div>
                )}
              </>
            ) : a.state === 'ambiguous' ? (
              <>
                <h1 tabIndex={-1}>Which filed name?</h1>
                {a.choices?.map((c) => (
                  <p key={c}>
                    <Link to={withFrom(investigate(c), position)}>{c}</Link>
                  </p>
                ))}
              </>
            ) : (
              <>
                <h1 tabIndex={-1}>
                  {a.state === 'unavailable' ? 'Coverage unavailable' : 'Explore matching records'}
                </h1>
                <p>
                  {a.state === 'unavailable'
                    ? 'The source does not cover this scope'
                    : a.state === 'no_matches'
                      ? 'No matching expenditure rows in this scope'
                      : 'Explore records related to your question'}
                </p>
                <RelatedRecords q={state.q} position={position} />
                {state.payer && (
                  <p>
                    <button onClick={() => filter('')}>Show all payers</button>
                  </p>
                )}
              </>
            )}
          </section>
        )}
        {!geography && a?.state === 'reported' && (
          <>
            <ul
              className="inv-records"
              id="investigation-evidence"
              tabIndex={-1}
              aria-label="Source records"
            >
              {current.map((f) => (
                <li className="inv-record" key={f.id}>
                  <header>
                    {canEdit ? (
                      <label>
                        <input
                          type="checkbox"
                          disabled={retained}
                          checked={selected.has(f.id)}
                          onChange={(e) => {
                            const rows = new Map(selected);
                            if (e.target.checked)
                              rows.set(f.id, {
                                id: f.id,
                                title: f.title,
                                amount:
                                  typeof f.fields.amount === 'string' ? f.fields.amount : null,
                              });
                            else rows.delete(f.id);
                            saveDraft(scopeKey, [...rows]);
                            setSelection({ scope: scopeKey, rows });
                          }}
                        />
                        <span>{f.title}</span>
                      </label>
                    ) : (
                      <h3>{f.title}</h3>
                    )}
                  </header>
                  <dl>
                    {Object.entries(f.fields)
                      .filter(
                        ([key, value]) =>
                          !(
                            ['invoice_number', 'order_number'].includes(key) &&
                            String(f.title).endsWith(' ' + value)
                          ),
                      )
                      .filter(
                        ([key]) =>
                          f.kind !== 'payment' ||
                          [
                            'payment_date',
                            'amount',
                            'purpose_as_filed',
                            'payer_registration',
                          ].includes(key),
                      )
                      .map(([key, value]) => (
                        <div key={key} style={{ display: 'contents' }}>
                          <dt>{fieldLabel(key)}</dt>
                          <dd>{valueFor(key, value)}</dd>
                        </div>
                      ))}
                  </dl>
                  {f.fields.payer_registration ? (
                    <Link
                      to={withFrom(
                        hrefFor('committee', {
                          id: String(f.fields.payer_registration),
                        }),
                        position,
                      )}
                    >
                      Open paying committee
                    </Link>
                  ) : null}
                  {f.qualifications?.map((q) => (
                    <p className="inv-muted" key={q}>
                      {q}
                    </p>
                  ))}
                  <Evidence finding={f} position={position} />
                </li>
              ))}
            </ul>
            {a.comparison && (
              <section className="inv-card">
                <h2>Separate comparison</h2>
                <p>{a.comparison.description}</p>
              </section>
            )}
            {!retained && (a.has_more || start > 0) && (
              <nav className="inv-controls" aria-label="Result pages">
                {start > 0 && (
                  <button
                    onClick={() =>
                      set({
                        offset: String(Math.max(0, start - 25)),
                        version: a.source_version ?? '',
                      })
                    }
                  >
                    Previous
                  </button>
                )}
                {a.has_more && (
                  <button
                    onClick={() =>
                      set({
                        offset: String(start + 25),
                        version: a.source_version ?? '',
                      })
                    }
                  >
                    Next
                  </button>
                )}
              </nav>
            )}
            {canEdit && !retained && subtotal && (
              <p role="status">
                <strong>{subtotal}</strong> · {selected.size} selected payment{' '}
                {selected.size === 1 ? 'row' : 'rows'}
              </p>
            )}
            {canEdit && !retained && a.source_version && (
              <KeepFindings
                context={context}
                sourceVersion={a.source_version}
                findings={[...selected.values()]}
                allFilteredCount={number}
              />
            )}
          </>
        )}
      </div>
    </main>
  );
}
