import { Fragment, useState } from 'react';
import { Tabs } from '../ui/controls';
import { useBand } from '../ui/band';
import { apiPath, useRead } from '../api/read';
import { useFinanceSession } from '../auth/session';
import { Link, useLocation } from '../router';
import { returnTarget, withFrom } from '../returnContext';
import { useLiveSearch } from '../search/useLiveSearch';
import { useAddressState } from '../ui/addressState';
import { formatMoney, formatDay } from '../ui/money';
import { BackLink } from '../ui/parts';
import { hrefFor } from '../routes';
import { KeepFindings, SaveSearch, type FindingChoice } from '../workspace/actions';
import { VendorRanking } from './VendorRanking';
import './investigation.css';

type Citation = {
  source: string;
  source_url: string | null;
  locator: string | null;
  retrieved_at: string | null;
  original_url?: string;
  source_version?: string;
  document_id?: string;
  pdf_page?: number;
};
type RecordRow = {
  id: string;
  title: string;
  path?: string;
  fields: Record<string, string | number | boolean | null>;
  citations: Citation[];
  qualifications: string[];
};
type Result = {
  sort_options?: { id: string; label: string }[];
  state: string;
  title: string;
  tabs: { id: string; label: string }[];
  active_tab: string;
  scope: Record<string, unknown>;
  total: number | null;
  source_version: string | null;
  findings: RecordRow[];
  gaps: string[];
  has_more: boolean;
};
const defaults = {
  q: '',
  tab: '',
  year: '',
  payer: '',
  subject: '',
  subject_kind: '',
  account_type: '',
  doctype: 'all',
  pdf_only: '',
  sort: '',
  offset: '',
  version: '',
};
const names: Record<string, string> = {
  'campaign-finance': 'Campaign finance',
  donors: 'Donors',
  lobbying: 'Lobbying',
  vendors: 'Vendors',
  pcr: 'PCR program',
  elections: 'Elections',
  bills: 'Legislation',
  'media-buys': 'Media buys',
};
const fields: Record<string, string> = {
  amount: 'Reported amount',
  itemized_amount: 'Itemized amount',
  payee_as_filed: 'Payee as filed',
  payer_registration: 'Payer registration',
  purpose_as_filed: 'Filed purpose',
  in_kind: 'In kind',
  pdf: 'Filing PDF',
  file_id: 'FCC file ID',
  with_pdf: 'With a filing PDF',
};
const money = new Set([
  'amount',
  'itemized_amount',
  'reported_refunds',
  'refunded_amount',
  'reported_spending',
  'unpaid_amount',
]);
const expertise: Record<string, [string, string][]> = {
  'campaign-finance': [
    ['Committees and funds', '/money?tab=committees'],
    ['Explore money connections', '/money/connections'],
  ],
  donors: [['Donors by employer', '/money/employers']],
  lobbying: [
    ['Registered lobbyists', '/lobbying?tab=lobbyists'],
    ['Lobbying clients', '/lobbying?tab=principals'],
  ],
  vendors: [['Compare vendor names', '/money/vendor-names']],
  elections: [
    ['Candidates', '/candidates'],
    ['Money by race', '/money/races/house'],
    ['Race watch', '/elections/race-watch'],
    ['Campaign finance', '/research/campaign-finance'],
  ],
  bills: [['Legislators', '/legislators?service=current']],
  'media-buys': [['FCC filings and original PDFs', '/media-buys']],
};
const label = (name: string) =>
  fields[name] ?? name.replaceAll('_', ' ').replace(/^./, (c) => c.toUpperCase());
function value(key: string, v: RecordRow['fields'][string]) {
  if (v === null || v === '') return 'Not given';
  if (key === 'pdf')
    return (
      (
        {
          saved: 'Open',
          unavailable: 'Not available',
          unchecked: 'Check pending',
        } as Record<string, string>
      )[String(v)] ?? 'Check pending'
    );
  if (money.has(key) && Number.isFinite(Number(v))) return formatMoney(String(v));
  if (typeof v === 'boolean') return v ? 'Yes' : 'No';
  if (typeof v === 'string' && /^\d{4}-\d{2}-\d{2}($|T)/.test(v)) return formatDay(v.slice(0, 10));
  return String(v).replaceAll('_', ' ');
}

export function ResearchTopic({ topic }: { topic: string }) {
  const [state, set] = useAddressState(defaults);
  const location = useLocation(),
    position = location.pathname + location.search;
  const { canEdit } = useFinanceSession();
  const [draft, update, apply] = useLiveSearch(state.q, position, (q) =>
    set({ q, offset: '', version: '' }),
  );
  const delegated = topic === 'vendors' && (!state.tab || state.tab === 'who-received-the-money');
  const path = apiPath(['finance', 'research', topic], {
    ...state,
    navigation_only: delegated || undefined,
  });
  const read = useRead<Result>(path, {
    sharePending: true,
    keepPrevious: true,
  });
  const actual = read.dataPath === path;
  const held = read.data?.scope.topic === topic ? read.data : null;
  const data = actual ? held : null,
    title = held?.title ?? names[topic] ?? 'Research',
    back = returnTarget(location.search) ?? {
      name: 'Research',
      to: '/research',
    };
  const active = data?.active_tab ?? (state.tab || held?.active_tab || ''),
    tab = held?.tabs.find((t) => t.id === active)?.label;
  const vendorRanking = delegated;
  const [selection, change] = useState({
    scope: '',
    rows: new Map<string, FindingChoice>(),
  });
  const scopeKey = JSON.stringify([data?.scope, data?.source_version]);
  const selected = selection.scope === scopeKey ? selection.rows : new Map<string, FindingChoice>();
  const context = {
    question: [title, tab, state.q].filter(Boolean).join(' · '),
    scope: data?.scope ?? {},
    trail: [{ label: 'Research', path: '/research' }],
    position,
  };
  const next = (v: Partial<typeof defaults>) =>
    set({ ...v, offset: '', version: '' }, { replace: false });
  const visibleYear = topic !== 'lobbying' || ['overview', 'reported-spending'].includes(active);
  const [showFilters, toggleFilters] = useState(false);
  const offset = Number(state.offset) || 0;
  function pick(r: RecordRow, checked: boolean) {
    const rows = new Map(selected);
    if (checked) rows.set(r.id, { id: r.id, title: r.title });
    else rows.delete(r.id);
    change({ scope: scopeKey, rows });
  }
  return (
    <main id="main" className="f-page inv-main">
      <div className="inv-content">
        <BackLink {...back} />
        <h1 tabIndex={-1}>{title}</h1>
        {held && (
          <Tabs
            label={title + ' sections'}
            value={active}
            tabs={held.tabs.map((t) => ({ value: t.id, label: t.label }))}
            onChange={(tab) => {
              toggleFilters(false);
              next({
                tab,
                q: '',
                year: '',
                payer: '',
                subject: '',
                subject_kind: '',
                account_type: '',
                doctype: 'all',
                pdf_only: '',
                sort: '',
              });
            }}
          />
        )}
        {vendorRanking && <VendorRanking />}
        {!vendorRanking && (
          <>
            <form
              className="inv-controls"
              role="search"
              onSubmit={(e) => {
                e.preventDefault();
                apply();
              }}
            >
              <label>
                Search {tab?.toLowerCase() ?? 'records'}
                <input
                  type="search"
                  maxLength={200}
                  value={draft}
                  onChange={(e) => update(e.target.value)}
                />
              </label>
              <button type="submit" className="f-btn f-btn-secondary">
                Search
              </button>
              {visibleYear && (
                <button
                  type="button"
                  aria-expanded={showFilters}
                  className="f-btn f-btn-secondary"
                  onClick={() => toggleFilters(!showFilters)}
                >
                  Filters
                </button>
              )}
            </form>
            {showFilters && (
              <ResearchFilters
                key={[
                  topic,
                  active,
                  state.year,
                  state.account_type,
                  state.payer,
                  state.doctype,
                  state.pdf_only,
                ].join(':')}
                state={state}
                topic={topic}
                tab={active}
                update={next}
                defaultYear={data?.scope.year}
              />
            )}
            {(state.subject ||
              state.year ||
              state.payer ||
              state.account_type ||
              state.doctype === 'orders' ||
              state.pdf_only) && (
              <div className="inv-controls">
                <span>
                  {[
                    state.year,
                    state.subject &&
                      (state.subject_kind === 'client'
                        ? 'Client #'
                        : state.subject_kind === 'legislator'
                          ? 'Legislator '
                          : 'As filed · ') + state.subject,
                    state.payer && 'Payer ' + state.payer,
                    state.account_type.replaceAll('_', ' '),
                    state.doctype === 'orders' && 'Orders and contracts',
                    state.pdf_only && 'Has filing PDF',
                  ]
                    .filter(Boolean)
                    .join(' · ')}
                </span>
                <button
                  className="f-btn f-btn-secondary"
                  onClick={() =>
                    next({
                      year: '',
                      payer: '',
                      subject: '',
                      subject_kind: '',
                      account_type: '',
                      doctype: 'all',
                      pdf_only: '',
                    })
                  }
                >
                  Clear all
                </button>
              </div>
            )}
          </>
        )}
        {read.loading && <p role="status">Loading records…</p>}
        {held && !actual && (
          <section aria-live="polite">
            <p>
              {read.failed ? 'Previous results' : 'Updating results…'}
              {typeof held.scope.q === 'string' && held.scope.q ? ' · ' + held.scope.q : ''} ·{' '}
              {held.tabs.find((t) => t.id === held.active_tab)?.label}
              {held.scope.subject ? ' · ' + String(held.scope.subject) : ''}
              {held.scope.year ? ' · ' + String(held.scope.year) : ''}
              {held.scope.payer ? ' · ' + String(held.scope.payer) : ''}
              {held.scope.account_type ? ' · ' + String(held.scope.account_type) : ''}
              {held.scope.doctype === 'orders' ? ' · Orders and contracts' : ''}
              {held.scope.pdf_only ? ' · Has filing PDF' : ''}
            </p>
            {held.findings.length > 0 && (
              <ul>
                {held.findings.map((r) => (
                  <li key={r.id}>{r.title}</li>
                ))}
              </ul>
            )}
          </section>
        )}
        {read.failed && (
          <div role="alert">
            <p>{read.changed ? 'The source changed' : 'Couldn’t load the records'}</p>
            <button className="f-btn" onClick={() => (read.changed ? next({}) : read.retry())}>
              Try again
            </button>
          </div>
        )}
        {data?.gaps.map((g) => (
          <p className="inv-muted" key={g}>
            {g}
          </p>
        ))}
        {data?.state === 'ready' && !vendorRanking && (
          <>
            <div className="inv-controls">
              <span role="status">
                {data.total === 0
                  ? 'No matching records'
                  : data.total?.toLocaleString() + ' ' + (data.total === 1 ? 'result' : 'results')}
              </span>
              {canEdit && <SaveSearch context={context} />}
            </div>
            {data.sort_options && data.sort_options.length > 1 && (
              <div className="inv-controls">
                <label>
                  Sort by
                  <select value={state.sort} onChange={(e) => next({ sort: e.target.value })}>
                    {data.sort_options.map((o) => (
                      <option key={o.id} value={o.id}>
                        {o.label}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            )}
            <ResearchRows
              key={scopeKey}
              items={data.findings}
              tab={active}
              position={position}
              canEdit={canEdit}
              selected={selected}
              pick={pick}
            />
            {(data.has_more || offset > 0) && (
              <nav className="inv-controls" aria-label="Result pages">
                {offset > 0 && (
                  <button
                    className="f-btn f-btn-secondary"
                    onClick={() =>
                      set(
                        {
                          offset: String(Math.max(0, offset - 25)),
                          version: data.source_version ?? '',
                        },
                        { replace: false },
                      )
                    }
                  >
                    Previous
                  </button>
                )}
                {data.has_more && (
                  <button
                    className="f-btn f-btn-secondary"
                    onClick={() =>
                      set(
                        {
                          offset: String(offset + 25),
                          version: data.source_version ?? '',
                        },
                        { replace: false },
                      )
                    }
                  >
                    Next
                  </button>
                )}
              </nav>
            )}
            {canEdit && data.source_version && !!data.total && (
              <KeepFindings
                context={context}
                sourceVersion={data.source_version}
                findings={[...selected.values()]}
                allFilteredCount={data.total}
              />
            )}
          </>
        )}
        {(topic !== 'vendors' || vendorRanking) && expertise[topic] && (
          <div className="inv-links">
            {expertise[topic].map(([name, url]) => (
              <Link key={url} to={withFrom(url, position)}>
                {name}
              </Link>
            ))}
          </div>
        )}
      </div>
    </main>
  );
}

function ResearchRows({
  items,
  tab,
  position,
  canEdit,
  selected,
  pick,
}: {
  items: RecordRow[];
  tab: string;
  position: string;
  canEdit: boolean;
  selected: Map<string, FindingChoice>;
  pick: (r: RecordRow, selected: boolean) => void;
}) {
  const mobile = useBand() === 'phone';
  const [opened, setOpen] = useState<string | null>(null);
  if (!items.length) return null;
  const preferred: Record<string, string[]> = {
    individuals: [
      'itemized_amount',
      'records',
      'recipient_registrations',
      'rows_without_registration',
    ],
    organizations: [
      'itemized_amount',
      'records',
      'recipient_registrations',
      'rows_without_registration',
    ],
    votes: ['legislator', 'recorded_vote', 'occurred_at', 'reported_result', 'motion'],
    expenditures: ['payer_registration', 'payment_date', 'amount', 'purpose_as_filed'],
    payments: ['payer_registration', 'payment_date', 'amount', 'purpose_as_filed'],
    'all-filings': ['station', 'uploaded', 'file_id', 'pdf'],
    'races-and-candidates': ['district', 'candidate_names', 'election_date'],
    'reported-spending': ['report_year', 'amount'],
    'reported-contributions': ['year', 'contribution_count', 'refunded_amount'],
  };
  const keys = Object.keys(items[0].fields).filter((k) => !['payer', 'payee_as_filed'].includes(k));
  const common = preferred[tab]?.filter((k) => keys.includes(k)) ?? [];
  const columns = (common.length ? common : keys).slice(0, 4);
  function identity(r: RecordRow) {
    const name =
      r.path && !['all-filings', 'giving-history', 'contributions'].includes(tab) ? (
        <Link to={withFrom(r.path, position)}>{r.title}</Link>
      ) : (
        r.title
      );
    return (
      <>
        {canEdit && (
          <input
            type="checkbox"
            aria-label={'Select ' + r.title}
            checked={selected.has(r.id)}
            onChange={(e) => pick(r, e.target.checked)}
          />
        )}{' '}
        {name}
      </>
    );
  }
  function fact(r: RecordRow, k: string) {
    if (k === 'recipient' && r.path && ['giving-history', 'contributions'].includes(tab))
      return <Link to={withFrom(r.path, position)}>{value(k, r.fields[k] ?? null)}</Link>;
    return k === 'pdf' && r.fields.pdf === 'saved' && r.path ? (
      <Link to={withFrom(r.path, position)} aria-label={'Open filing PDF for ' + r.title}>
        Open
      </Link>
    ) : (
      value(k, r.fields[k] ?? null)
    );
  }
  function source(r: RecordRow) {
    return (
      <>
        <dl>
          {Object.entries(r.fields)
            .filter(([k]) => !columns.includes(k) && !['payer', 'payee_as_filed'].includes(k))
            .map(([k, v]) => (
              <div key={k} style={{ display: 'contents' }}>
                <dt>{label(k)}</dt>
                <dd>{value(k, v)}</dd>
              </div>
            ))}
        </dl>
        {tab === 'all-filings' && r.path && (
          <p>
            <Link to={withFrom(r.path, position)}>Open filing record</Link>
          </p>
        )}
        {r.citations.map((c, i) => (
          <p key={i}>
            <strong>{c.source}</strong>
            {c.locator && <> · {c.locator}</>}
            {c.retrieved_at && <> · Retrieved {formatDay(c.retrieved_at.slice(0, 10))}</>}
            {c.document_id && (
              <>
                {' '}
                ·{' '}
                <Link
                  to={withFrom(
                    hrefFor(
                      'source-document',
                      { id: c.document_id },
                      {
                        page: String(c.pdf_page ?? 1),
                        version: c.source_version ?? '',
                      },
                    ),
                    position,
                  )}
                >
                  Open original{c.pdf_page ? ' · page ' + c.pdf_page : ''}
                </Link>
              </>
            )}
            {c.source_url?.startsWith('https://') && (
              <>
                {' '}
                ·{' '}
                <a href={c.source_url} target="_blank" rel="noreferrer">
                  Publisher’s source
                </a>
              </>
            )}
          </p>
        ))}
        {r.qualifications.map((g) => (
          <p key={g}>{g}</p>
        ))}
      </>
    );
  }
  if (mobile)
    return (
      <ul className="inv-records">
        {items.map((r) => (
          <li className="inv-record" key={r.id}>
            <h3>{identity(r)}</h3>
            <dl>
              {columns.map((k) => (
                <div key={k} style={{ display: 'contents' }}>
                  <dt>{label(k)}</dt>
                  <dd>{fact(r, k)}</dd>
                </div>
              ))}
            </dl>
            <details>
              <summary>
                View source
                <span className="f-visually-hidden"> for {r.title}</span>
              </summary>
              {source(r)}
            </details>
          </li>
        ))}
      </ul>
    );
  return (
    <div className="inv-table-wrap" role="region" aria-label="Research results" tabIndex={0}>
      <table>
        <thead>
          <tr>
            <th scope="col">{tab === 'all-filings' ? 'Filing' : 'Record'}</th>
            {columns.map((k) => (
              <th key={k} scope="col">
                {label(k)}
              </th>
            ))}
            <th scope="col">Source</th>
          </tr>
        </thead>
        <tbody>
          {items.map((r) => (
            <Fragment key={r.id}>
              <tr>
                <th scope="row">{identity(r)}</th>
                {columns.map((k) => (
                  <td key={k}>{fact(r, k)}</td>
                ))}
                <td>
                  <button
                    className="f-btn f-btn-secondary f-btn-small"
                    aria-label={'View source for ' + r.title}
                    aria-expanded={opened === r.id}
                    onClick={() => setOpen(opened === r.id ? null : r.id)}
                  >
                    View source
                  </button>
                </td>
              </tr>
              {opened === r.id && (
                <tr>
                  <td colSpan={columns.length + 2}>{source(r)}</td>
                </tr>
              )}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ResearchFilters({
  state,
  topic,
  tab,
  update,
  defaultYear,
}: {
  state: typeof defaults;
  topic: string;
  tab: string;
  update: (v: Partial<typeof defaults>) => void;
  defaultYear: unknown;
}) {
  const [year, setYear] = useState(state.year);
  const [payer, setPayer] = useState(state.payer);
  const [kind, setKind] = useState(state.account_type);
  const [doc, setDoc] = useState(state.doctype);
  const [pdf, setPdf] = useState(!!state.pdf_only);
  return (
    <form
      className="inv-controls"
      onSubmit={(e) => {
        e.preventDefault();
        update({
          year,
          payer,
          account_type: kind,
          doctype: doc,
          pdf_only: pdf ? 'true' : '',
        });
      }}
    >
      <label>
        {topic === 'media-buys' ? 'File year' : 'Year'}
        <input
          type="number"
          min={1900}
          max={2100}
          placeholder={
            topic === 'media-buys' && defaultYear ? String(defaultYear) : 'All held years'
          }
          value={year}
          onChange={(e) => setYear(e.target.value)}
        />
      </label>
      {['expenditures', 'payments'].includes(tab) && (
        <label>
          Payer registration
          <input maxLength={30} value={payer} onChange={(e) => setPayer(e.target.value)} />
        </label>
      )}
      {tab === 'committees-and-pacs' && (
        <label>
          Account type
          <select value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="">All account types</option>
            <option value="candidate_committee">Candidate committees</option>
            <option value="political_committee_or_fund">Political committees and funds</option>
            <option value="party_unit">Party units</option>
          </select>
        </label>
      )}
      {tab === 'all-filings' && (
        <>
          <label>
            Document type
            <select value={doc} onChange={(e) => setDoc(e.target.value)}>
              <option value="all">All types</option>
              <option value="orders">Orders and contracts</option>
            </select>
          </label>
          <label>
            <input type="checkbox" checked={pdf} onChange={(e) => setPdf(e.target.checked)} />
            Has filing PDF
          </label>
        </>
      )}
      <button className="f-btn f-btn-secondary">Apply filters</button>
    </form>
  );
}
