import { lazy, Suspense, useEffect, useId, useMemo, useRef, useState } from 'react';
import type { InvestigationRequest } from './answerRequest';
import { useFinanceSession } from '../auth/session';
import { publicCopyHref, citationAction, portableSourceUrl } from '../sourceLinks';
import { Link, useLocation } from '../router';
import { withFrom, returnTarget } from '../returnContext';
import { hrefFor } from '../routes';
import { useLiveSearch } from '../search/useLiveSearch';
import { readDraft, saveDraft } from '../ui/drafts';
import { BackLink } from '../ui/parts';
import { formatDay, formatMoney } from '../ui/money';
import { KeepFindings, SaveSearch, SaveInvestigation } from '../workspace/actions';
import { DashboardRankings, rankingBack } from './DashboardRankings';
import { ContributionQuestion } from './ContributionQuestion';
import { CategoryResults } from './CategoryResults';
import { RelatedRecords } from './RelatedRecords';
import { PaymentResults } from './PaymentResults';

import { WorkspaceNav } from '../workspace/WorkspaceNav';
import { WorkspaceSelect } from '../workspace/WorkspaceSelect';
import './investigation.css';
import './discovery.css';
import './selection-bar.css';

const FilingMoneyFlow = lazy(async () => ({
  default: (await import('../pages/committee/FilingMoneyFlow')).FilingMoneyFlow,
}));
type Citation = {
  source: string;
  approved_copy_url?: string | null;
  link_purpose?: string | null;
  source_url?: string;
  locator?: string;
  retrieved_at?: string;
  source_version?: string;
  original_url?: string;
  document_id?: string;
  pdf_page?: number;
  page?: number;
};
export type Finding = {
  id: string;
  title: string;
  kind: string;
  fields: Record<string, unknown>;
  citations: Citation[];
  qualifications: string[];
  export_rows?: Partial<Record<'payment' | 'chart' | 'filing_changes', unknown[]>>;
};
type SelectedFinding = {
  id: string;
  title: string;
  amount?: string | null;
  outputKinds?: ('payment' | 'chart' | 'filing_changes')[];
};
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
export function EvidenceContent({
  finding,
  position,
  showAmounts = true,
}: {
  finding: Finding;
  position: string;
  showAmounts?: boolean;
}) {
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
      [
        c.source,
        c.locator,
        c.retrieved_at,
        c.source_url && portableSourceUrl(c.source_url, c.pdf_page),
      ]
        .filter(Boolean)
        .join(' · '),
    ),
  ].join('\n');
  return (
    <>
      {showAmounts &&
        amounts.map(([key, value]) => (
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
          {publicCopyHref(c.approved_copy_url, c.pdf_page) && (
            <Link to={withFrom(publicCopyHref(c.approved_copy_url, c.pdf_page)!, position)}>
              Open public copy
            </Link>
          )}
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
                {citationAction(c, 'Open publisher’s source')}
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
    </>
  );
}
function Evidence(props: { finding: Finding; position: string }) {
  return (
    <details>
      <summary>
        View source
        <span className="f-visually-hidden"> for {props.finding.title}</span>
      </summary>
      <EvidenceContent {...props} />
    </details>
  );
}
export function Investigation({ request }: { request: InvestigationRequest }) {
  const {
    state,
    set,
    category,
    categoryOnly,
    officers,
    geography,
    ranking,
    rankingRequest,
    path,
    read,
    people,
    matches,
    saved,
    restored,
  } = request;
  const location = useLocation();
  const position = location.pathname + location.search;
  const { canUseWorkspace, email } = useFinanceSession();
  const [typed, type, apply] = useLiveSearch(state.q, position, (q) =>
    set({
      q,
      kind: '',
      cat: '',
      offset: '',
      payer: '',
      version: '',
      savedInvestigation: '',
      rankGroup: '',
      rankKey: '',
      rankMeasure: '',
      rankBack: '',
      rankVersion: '',
      rankOffset: '',
    }),
  );
  const answer = path ? read.data : null;
  const direct =
    answer?.scope?.kind === 'document' ||
    (answer?.state === 'reported' &&
      answer.scope?.kind === 'payee' &&
      String(answer.scope.term).toLowerCase() === state.q.trim().toLowerCase());
  const appointments = matches.filter((row) => row.label === 'Person');
  const choosingOfficer = state.q.trim().toLowerCase() === 'datwyler' && appointments.length > 1;
  const choices = choosingOfficer ? appointments : matches;
  const ambiguousMatches =
    !ranking &&
    !restored &&
    !state.savedInvestigation &&
    !state.cat &&
    (choosingOfficer ||
      (!direct &&
        matches.length > 1 &&
        (answer?.state !== 'ambiguous' ||
          matches.some(
            (m) => m.label === 'Question' || m.label === 'Legislator' || m.label === 'Person',
          ))));
  const a = ambiguousMatches ? null : answer;
  const retained = Boolean(a && read.dataPath && read.dataPath !== path);
  const previous = new URLSearchParams(read.dataPath?.split('?')[1]);
  const current = a?.findings ?? [];
  const back = ((ranking && rankingBack(location)) || returnTarget(location.search)) ?? {
    to: '/home',
    name: 'Dashboard',
  };
  const [selection, setSelection] = useState<{
    scope: string;
    rows: Map<string, SelectedFinding>;
  }>({ scope: '', rows: new Map() });
  const baseScopeKey =
    'investigation-selection:' + JSON.stringify([email, state.q, a?.scope, a?.source_version]);
  const scopeKey = restored ? baseScopeKey + ':saved:' + restored.id : baseScopeKey;
  const selected = useMemo(
    () =>
      selection.scope === scopeKey
        ? selection.rows
        : restored
          ? new Map(
              restored.source_version === a?.source_version
                ? restored.picks.map((row) => [
                    row.id,
                    {
                      ...row,
                      amount: current.find((f) => f.id === row.id)?.fields.amount as
                        string | undefined,
                    },
                  ])
                : [],
            )
          : new Map(readDraft<[string, SelectedFinding][]>(scopeKey) ?? []),
    [selection, scopeKey, restored, current, a?.source_version],
  );
  const otherPicks =
    restored && restored.source_version === a?.source_version
      ? (readDraft<[string, SelectedFinding][]>(baseScopeKey) ?? [])
          .filter(([id]) => !restored.picks.some((p) => p.id === id) && !selected.has(id))
          .map(([, row]) => row)
      : [];
  const scrolled = useRef('');
  useEffect(() => {
    if (
      !restored ||
      scrolled.current === restored.id ||
      !a ||
      retained ||
      restored.source_version !== a.source_version
    )
      return;
    const frame = requestAnimationFrame(() => {
      window.scrollTo(0, restored.scroll_y);
      scrolled.current = restored.id;
    });
    return () => cancelAnimationFrame(frame);
  }, [restored, a, retained]);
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
  function toggleFinding(finding: Finding, checked: boolean) {
    const rows = new Map(selected);
    if (checked)
      rows.set(finding.id, {
        id: finding.id,
        title: finding.title,
        outputKinds: (['payment', 'chart', 'filing_changes'] as const).filter(
          (kind) => finding.export_rows?.[kind]?.length,
        ),
        amount: typeof finding.fields.amount === 'string' ? finding.fields.amount : null,
      });
    else rows.delete(finding.id);
    saveDraft(scopeKey, [...rows]);
    setSelection({ scope: scopeKey, rows });
  }
  const selectionBar = useRef<HTMLElement>(null);
  const showSelection = Boolean(canUseWorkspace && !retained && a?.source_version && selected.size);
  useEffect(() => {
    const bar = selectionBar.current;
    if (!bar || !showSelection || typeof ResizeObserver === 'undefined') return;
    const page = document.documentElement;
    const measure = () =>
      page.style.setProperty('--investigation-selected-height', bar.offsetHeight + 'px');
    const resize = new ResizeObserver(measure);
    measure();
    resize.observe(bar);
    return () => {
      resize.disconnect();
      page.style.removeProperty('--investigation-selected-height');
    };
  }, [showSelection]);
  const saveParams = new URLSearchParams(location.search);
  saveParams.delete('savedInvestigation');
  const context = {
    question: state.q,
    scope: a?.scope ?? {},
    trail: [{ label: back.name, path: back.to }],
    position: location.pathname + (saveParams.size ? '?' + saveParams : ''),
  };
  const number = a?.total ?? 0;
  const start = Number(state.offset) || 0;
  const [payerInput, updatePayer] = useState<string | null>(null);
  const filter = (payer: string) => set({ payer, offset: '', version: '', savedInvestigation: '' });
  const payerLabels = (a?.payer_options ?? []).map(({ value, label }) => ({
    value,
    label: `${label} (#${value})`,
  }));
  if (state.payer && !payerLabels.some((p) => p.value === state.payer)) {
    payerLabels.push({ value: state.payer, label: '#' + state.payer });
  }
  payerLabels.unshift({ value: '', label: 'Any committee' });
  const selectedPayer = payerLabels.find((p) => p.value === state.payer)?.label;
  return (
    <main id="main" className="f-page inv-main discovery-answer">
      {canUseWorkspace && <WorkspaceNav />}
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
        {state.savedInvestigation && saved.loading && (
          <p role="status">Reopening your saved investigation…</p>
        )}
        {state.savedInvestigation &&
          (saved.failed || saved.notFound || (saved.data && !restored && !saved.pending)) && (
            <section role="alert">
              <p>Couldn’t reopen this saved investigation</p>
              {saved.failed && <button onClick={saved.retry}>Try again</button>}{' '}
              <button type="button" onClick={() => set({ savedInvestigation: '', version: '' })}>
                Open current results
              </button>
            </section>
          )}
        {restored &&
          !retained &&
          (read.failed || read.notFound || (a && a.source_version !== restored.source_version)) && (
            <section className="inv-card">
              <h2>Saved selections</h2>
              <p>
                {read.failed && !read.changed
                  ? 'Couldn’t load the source version saved with this investigation'
                  : 'The source version saved with this investigation is no longer available'}
              </p>
              {read.failed && !read.changed && <button onClick={read.retry}>Try again</button>}
              <ul>
                {restored.picks.map((p) => (
                  <li key={p.id}>{p.title}</li>
                ))}
              </ul>
              <button type="button" onClick={() => set({ savedInvestigation: '', version: '' })}>
                Open current results
              </button>
            </section>
          )}
        {ambiguousMatches && (
          <section className="dashboard-matches discovery-choice-list">
            <h1 tabIndex={-1}>
              {choosingOfficer
                ? 'Choose the person you mean'
                : `“${state.q}” matches ${choices.length} records`}
            </h1>
            <ul>
              {choices.map((m) => (
                <li key={m.href}>
                  <Link
                    to={withFrom(m.href, position)}
                    data-kind={!choosingOfficer || undefined}
                    data-return-key={m.href}
                  >
                    {!choosingOfficer && <small>{m.label}</small>}
                    <span>
                      <strong>{m.name}</strong>
                      {m.context && <small>{m.context}</small>}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        )}
        {category && (
          <button
            type="button"
            className="category-choice"
            aria-label={`Remove category ${category}`}
            onClick={() => set({ cat: '', savedInvestigation: '' })}
          >
            Category: {category} <span aria-hidden="true">×</span>
          </button>
        )}
        {categoryOnly && category && (
          <CategoryResults
            category={category}
            q={state.q}
            position={position}
            onClear={() => set({ cat: '', savedInvestigation: '' })}
          />
        )}
        {officers && (
          <section className="inv-card">
            <h1 tabIndex={-1}>Officer and vendor connections</h1>
            <Link
              to={withFrom(
                hrefFor(
                  'campaign-money',
                  {},
                  { directory: 'committees', investigation: 'connections' },
                ),
                position,
              )}
            >
              Show committees that paid a company owned by their chair or treasurer
            </Link>
          </section>
        )}
        {!typed.trim() && !state.q.trim() && (
          <p className="inv-muted">
            Type a question, a name, a service, a place, an industry, a suite or a signer
          </p>
        )}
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
        {read.failed && !restored && (
          <section role="alert">
            <p>Couldn’t load the records</p>
            <button className="f-btn" onClick={read.retry}>
              Try again
            </button>
          </section>
        )}
        {ranking && (!state.savedInvestigation || restored) && (
          <DashboardRankings
            request={rankingRequest}
            kind={ranking}
            question={state.q}
            restored={restored}
          />
        )}
        {geography && <ContributionQuestion {...geography} position={position} result={people} />}
        {a && !geography && (
          <section
            className="inv-card discovery-summary"
            data-reported={a.state === 'reported' || undefined}
            aria-label="Investigation answer"
          >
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
                      {a.scope?.kind === 'payee' || a.scope?.kind === 'purpose'
                        ? typeof a.scope.year === 'number'
                          ? ` · filing year ${a.scope.year}`
                          : ' · all held filing years'
                        : ''}
                      {a.amount_count !== number ? ' · available amounts only' : ''}
                    </p>
                  </>
                )}
                {a.scope?.kind !== 'document' &&
                  ((a.payer_options?.length ?? 0) > 1 || state.payer) && (
                    <details>
                      <summary>Filters{state.payer && ' · ' + selectedPayer}</summary>
                      <form
                        className="inv-controls"
                        onSubmit={(e) => {
                          e.preventDefault();
                          filter((payerInput ?? state.payer).trim());
                        }}
                      >
                        {!a.more_payers ? (
                          <label className="discovery-payer">
                            Payer
                            <WorkspaceSelect
                              value={state.payer}
                              onChange={filter}
                              options={payerLabels}
                            />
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
                {canUseWorkspace && !retained && (
                  <div className="inv-save-options">
                    <div>
                      <SaveSearch context={context} />
                      <p>Run this question and its filters again on current records</p>
                    </div>
                    {a.source_version && (
                      <div>
                        <SaveInvestigation
                          context={context}
                          sourceVersion={a.source_version}
                          picks={[...selected.values()]}
                        />
                        <p>
                          Keep this question, its filters, selected findings and your place in My
                          Reports
                        </p>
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
                    <Link
                      to={withFrom(
                        hrefFor(
                          'investigate',
                          {},
                          {
                            q: c,
                            kind: 'payee',
                            ...(category ? { cat: category } : {}),
                          },
                        ),
                        position,
                      )}
                    >
                      {c}
                    </Link>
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
            {a.scope?.term === 'kstp-airtime' && (
              <p className="inv-muted">
                Station charges are never added to campaign payments or a payment export
              </p>
            )}
            {['pro-jobs-majority', 'hf5-chamber'].includes(String(a.scope?.term)) && (
              <Suspense fallback={<p role="status">Loading the filing money flow…</p>}>
                <FilingMoneyFlow here={position} />
              </Suspense>
            )}
            {(a.scope?.kind === 'payee' || a.scope?.kind === 'purpose') &&
            current.length > 0 &&
            current.every((f) => f.kind === 'payment') ? (
              <PaymentResults
                key={scopeKey}
                evidenceKey={'open-evidence:' + scopeKey}
                findings={current}
                confirmed={Boolean(a.paid_confirmed)}
                position={position}
                exactPayee={
                  a.scope?.kind === 'payee' && typeof a.scope.term === 'string'
                    ? a.scope.term
                    : null
                }
                editable={canUseWorkspace}
                disabled={retained}
                selected={selected}
                toggle={toggleFinding}
                evidence={(f) => <EvidenceContent finding={f} position={position} />}
              />
            ) : (
              <ul
                className="inv-records"
                id="investigation-evidence"
                tabIndex={-1}
                aria-label="Source records"
              >
                {current.map((f) => (
                  <li className="inv-record" key={f.id}>
                    <header>
                      {canUseWorkspace ? (
                        <label>
                          <input
                            type="checkbox"
                            disabled={retained}
                            checked={selected.has(f.id)}
                            onChange={(e) => toggleFinding(f, e.target.checked)}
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
            )}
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
            {canUseWorkspace && !retained && a.source_version && (
              <section
                ref={selectionBar}
                className="discovery-selection"
                data-selected={showSelection || undefined}
                aria-label={showSelection ? 'Selected findings' : 'Add to report'}
              >
                {showSelection && (
                  <>
                    <p role="status">
                      {subtotal && (
                        <>
                          <strong>{subtotal}</strong> ·{' '}
                        </>
                      )}
                      {selected.size} selected{' '}
                      {subtotal
                        ? selected.size === 1
                          ? 'payment row'
                          : 'payment rows'
                        : selected.size === 1
                          ? 'finding'
                          : 'findings'}
                    </p>
                    <button
                      type="button"
                      className="f-btn f-btn-secondary"
                      onClick={() => {
                        // Keep keyboard focus on an available action when the selection bar closes.
                        const checkbox = document.querySelector<HTMLInputElement>(
                          '#investigation-evidence input:checked',
                        );
                        (checkbox ?? document.getElementById('investigation-evidence'))?.focus();
                        saveDraft(scopeKey, []);
                        setSelection({ scope: scopeKey, rows: new Map() });
                      }}
                    >
                      Clear
                    </button>
                  </>
                )}
                <KeepFindings
                  context={context}
                  sourceVersion={a.source_version}
                  findings={[...selected.values()]}
                  assembly
                  setAside={restored ? otherPicks : undefined}
                  allFilteredCount={number}
                />
              </section>
            )}
          </>
        )}
      </div>
    </main>
  );
}
