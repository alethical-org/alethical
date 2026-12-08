import { useReportPicks, useReportSelection } from '../workspace/useReportSelection';
import { apiPath, useRead } from '../api/read';
import { Link, useLocation } from '../router';
import { withFrom } from '../returnContext';
import { hrefFor } from '../routes';
import { useLiveSearch } from '../search/useLiveSearch';
import { useAddressState } from '../ui/addressState';
import { ResearchAreaHeader } from './ResearchAreaHeader';
import { formatDay, formatMoney } from '../ui/money';
import { KeepFindings, SaveSearch } from '../workspace/actions';
import { useResearchSession } from '../auth/session';
import './vendors.css';
interface Comparison {
  name: string;
  state: string;
  records: number;
  amount: string | null;
  source: string;
  version: string;
  snapshot: string;
  by_year: { year: number | null; records: number; amount: string | null }[];
  alternatives: { name: string; records: number; amount: string | null }[];
  verified: {
    id: string;
    finding_id: string;
    name: string;
    amount: string | null;
    records: number;
    payment_offset: number;
    has_more: boolean;
    payments: {
      row_number: number;
      name: string;
      payer: string | null;
      registration: string | null;
      date: string | null;
      amount: string | null;
    }[];
    evidence: {
      name: string;
      basis: string;
      locator: string | null;
      source: string | null;
      quote: string | null;
      row_numbers: number[];
    }[];
  }[];
}
function CombinedSelection({
  data,
  group,
  year,
  position,
}: {
  data: Comparison;
  group: Comparison['verified'][number];
  year: string;
  position: string;
}) {
  const key = JSON.stringify([group.id, year, data.version]);
  const picks = useReportPicks(key);
  const selected = picks.rows.some((row) => row.id === group.finding_id);
  const mode = useReportSelection(key, () => picks.replace([]), 'combined-' + group.id);
  const context = {
    question: 'Verified combined · ' + group.name,
    scope: {
      kind: 'vendor_combined',
      term: data.name,
      entity: group.id,
      year: year ? Number(year) : null,
    },
    position,
    trail: [{ label: 'Compare vendor names', path: position }],
  };
  // Larger comparisons use the workspace's paged complete-result preparation.
  const count = group.records + 1;
  const findings =
    selected && count <= 1000
      ? [
          { id: group.finding_id, title: context.question },
          ...group.evidence.flatMap((e) =>
            e.row_numbers.map((n) => ({
              id: data.snapshot + ':' + n,
              title: e.name + ' · Board record ' + n,
            })),
          ),
        ]
      : [];
  return (
    <div className="vn-selection">
      {mode.control}
      {mode.active && (
        <label>
          <input
            type="checkbox"
            data-report-choice={mode.choiceId}
            checked={selected}
            onChange={(e) =>
              picks.toggle({ id: group.finding_id, title: group.name }, e.target.checked)
            }
          />
          Select the combined figure with its payments and match evidence
        </label>
      )}
      <div hidden={!selected || !mode.active}>
        <KeepFindings
          onSaved={mode.onSaved}
          context={context}
          sourceVersion={data.version}
          findings={findings}
          allFilteredCount={selected && count > 1000 ? count : undefined}
        />
      </div>
    </div>
  );
}
export function VendorNames() {
  const loc = useLocation();
  const pos = loc.pathname + loc.search;
  const [state, set] = useAddressState({
    q: '',
    year: '',
    payment_entity: '',
    payment_offset: '',
    version: '',
  });
  const newScope = (changes: { q?: string; year?: string }) =>
    set({ ...changes, payment_entity: '', payment_offset: '', version: '' });
  const { canUseWorkspace } = useResearchSession();
  const [typed, type, apply] = useLiveSearch(state.q, pos, (q) => newScope({ q }));
  const periods = useRead<{ years: number[] }>(
    apiPath(['finance', 'investigations', 'vendor-services']),
    { sharePending: true },
  );
  const r = useRead<Comparison>(
    state.q.trim() ? apiPath(['finance', 'investigations', 'vendor-names'], state) : null,
    { sharePending: true },
  );
  const d = r.data;
  const years = [
    ...new Set([
      ...(periods.data?.years ?? []),
      ...(d?.by_year ?? []).flatMap((v) => (v.year === null ? [] : [v.year])),
    ]),
  ].sort((a, b) => b - a);
  const coverage = d?.by_year ?? [];
  const otherNames =
    d?.alternatives.filter(
      (a) => !d.verified.some((v) => v.evidence.some((e) => e.name === a.name)),
    ) ?? [];
  return (
    <main id="main" className="f-page f-directory-page vendor-names-page">
      <div className="f-content">
        <ResearchAreaHeader
          fallback={{ to: hrefFor('home'), name: 'Dashboard' }}
          topic="vendors"
          active="compare-vendor-names"
          query={() => typed.trim()}
        />
        <h2 className="f-visually-hidden">Compare vendor names</h2>
        <p className="vn-intro">
          How much did one filed spelling receive, and how much did the verified business receive
          under every reviewed spelling? Each payment is counted once. A possible alias stays
          outside the verified total until it is reviewed.
        </p>
        <form
          className="inv-controls"
          role="search"
          onSubmit={(e) => {
            e.preventDefault();
            apply();
          }}
        >
          <label>
            Vendor as filed
            <input type="search" value={typed} onChange={(e) => type(e.target.value)} />
          </label>
          <label>
            Period
            <select
              value={state.year}
              onChange={(e) => newScope({ year: e.target.value, q: typed.trim() })}
            >
              <option value="">All filing years</option>
              {state.year && !years.includes(Number(state.year)) && (
                <option value={state.year}>{state.year}</option>
              )}
              {years.map((y) => (
                <option value={y} key={y}>
                  {y}
                </option>
              ))}
            </select>
          </label>
          <button className="f-btn">Search</button>
        </form>
        {periods.failed && (
          <p role="alert">
            Couldn’t load filing years <button onClick={periods.retry}>Try again</button>
          </p>
        )}
        {r.loading && <p role="status">Finding filed spellings…</p>}
        {r.failed && (
          <p role="alert">
            {r.changed ? 'The published records changed' : 'Couldn’t load names'}{' '}
            <button onClick={() => (r.changed ? newScope({}) : r.retry())}>
              {r.changed ? 'Open current records' : 'Try again'}
            </button>
          </p>
        )}
        {d?.state === 'unavailable' && <p>Campaign expenditure records unavailable</p>}
        {d?.state === 'reported' && (
          <>
            <div className="vn-totals" aria-label="Totals">
              <section className="inv-card vn-figure">
                <h2>Single filed spelling</h2>
                {d.records ? (
                  <>
                    <strong className="vn-amount">
                      {formatMoney(d.amount) ?? 'Amount incomplete'}
                    </strong>
                    <p>
                      {d.name} · {d.records} {d.records === 1 ? 'payment' : 'payments'}
                    </p>
                    <Link
                      to={withFrom(
                        hrefFor(
                          'research-topic',
                          { topic: 'vendors' },
                          {
                            tab: 'payments',
                            view: 'rows',
                            vendor: d.name,
                            year: state.year || undefined,
                            all_years: state.year ? undefined : 'true',
                          },
                        ),
                        pos,
                      )}
                    >
                      View payment rows
                    </Link>
                  </>
                ) : (
                  <p>No exact filed spelling in this scope</p>
                )}
              </section>
              {d.records > 0 && (
                <section className="inv-card vn-figure vn-combined">
                  <h2>Verified combined</h2>
                  {d.verified.length ? (
                    d.verified.map((v) => (
                      <div key={v.id}>
                        <strong className="vn-amount">
                          {formatMoney(v.amount) ?? 'Amount incomplete'}
                        </strong>
                        <p>
                          {v.name} · {v.records} {v.records === 1 ? 'payment' : 'payments'}
                        </p>
                        <details>
                          <summary>Why are these combined?</summary>
                          {v.evidence.map((ev, i) => (
                            <div key={i}>
                              <h4>{ev.name}</h4>
                              <p>{ev.basis}</p>
                              {ev.quote && <p>Filed wording · “{ev.quote}”</p>}
                              {ev.locator && <p>Match evidence · Board record {ev.locator}</p>}
                              <p>Board download records {ev.row_numbers.join(', ')}</p>
                              {ev.source && <a href={ev.source}>View match evidence</a>}
                            </div>
                          ))}
                        </details>
                        {canUseWorkspace && (
                          <CombinedSelection
                            key={d.version + ':' + (state.year || 'all') + ':' + d.name}
                            data={d}
                            group={v}
                            year={state.year}
                            position={pos}
                          />
                        )}
                      </div>
                    ))
                  ) : (
                    <p>No checked identity links for these payments</p>
                  )}
                </section>
              )}
            </div>
            {d.verified.map((v) => (
              <section className="inv-card vn-payments" key={v.id}>
                <h2>Payments in the verified combined figure</h2>
                {d.verified.length > 1 && <h3>{v.name}</h3>}
                <div
                  className="vn-table"
                  role="region"
                  aria-label={'Verified payments to ' + v.name}
                  tabIndex={0}
                >
                  <table>
                    <thead>
                      <tr>
                        {['Board record', 'Filed spelling', 'Payer', 'Date', 'Amount'].map(
                          (label) => (
                            <th key={label} scope="col">
                              {label}
                            </th>
                          ),
                        )}
                      </tr>
                    </thead>
                    <tbody>
                      {v.payments.map((p) => (
                        <tr key={p.row_number}>
                          <td>{p.row_number}</td>
                          <td>{p.name}</td>
                          <td>
                            {p.registration ? (
                              <Link
                                to={withFrom(
                                  hrefFor(
                                    'committee',
                                    { id: p.registration },
                                    { year: state.year || undefined },
                                  ),
                                  pos,
                                )}
                              >
                                {p.payer || '#' + p.registration}
                              </Link>
                            ) : (
                              p.payer || 'Payer not listed'
                            )}
                          </td>
                          <td>{formatDay(p.date) ?? 'Date not listed'}</td>
                          <td>{formatMoney(p.amount) ?? 'Amount not listed'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {!v.payments.length && <p>No payments on this page</p>}
                {(v.has_more || v.payment_offset > 0) && (
                  <nav className="vn-pager" aria-label={'Payments to ' + v.name}>
                    {v.payment_offset > 0 && (
                      <button
                        className="f-btn f-btn-secondary"
                        onClick={() =>
                          set({
                            payment_entity: v.id,
                            payment_offset: String(Math.max(0, v.payment_offset - 25)),
                            version: d.version,
                          })
                        }
                      >
                        Previous payments
                      </button>
                    )}
                    {v.has_more && (
                      <button
                        className="f-btn f-btn-secondary"
                        onClick={() =>
                          set({
                            payment_entity: v.id,
                            payment_offset: String(v.payment_offset + 25),
                            version: d.version,
                          })
                        }
                      >
                        Next payments
                      </button>
                    )}
                  </nav>
                )}
              </section>
            ))}
            {otherNames.length > 0 && (
              <section className="inv-card">
                <h2>Other filed spellings</h2>
                <p>Open a spelling to inspect its own payments</p>
                <ul>
                  {otherNames.map(({ name, records, amount }) => (
                    <li key={name}>
                      <Link
                        to={withFrom(
                          hrefFor('vendor-names', {}, { q: name, year: state.year }),
                          pos,
                        )}
                      >
                        {name}
                      </Link>{' '}
                      · {records} {records === 1 ? 'record' : 'records'} ·{' '}
                      {amount == null ? 'Amount incomplete' : formatMoney(amount)}
                    </li>
                  ))}
                </ul>
              </section>
            )}
            {coverage.length > 0 && (
              <details className="inv-card vn-coverage">
                <summary>Filed payments by year for {d.name}</summary>
                <dl>
                  {[...years, ...(coverage.some((v) => v.year === null) ? [null] : [])].map(
                    (year) => {
                      const group = coverage.find((v) => v.year === year);
                      return (
                        <div key={year ?? 'unknown'}>
                          <dt>{year ?? 'Year not listed'}</dt>
                          <dd>
                            {group
                              ? (formatMoney(group.amount) ?? 'Amount incomplete') +
                                ' · ' +
                                group.records +
                                (group.records === 1 ? ' payment' : ' payments')
                              : 'No matching filed payments'}
                          </dd>
                        </div>
                      );
                    },
                  )}
                </dl>
              </details>
            )}
            {canUseWorkspace && (
              <SaveSearch
                context={{
                  question: 'Compare vendor names · ' + d.name,
                  scope: {
                    kind: 'vendor_names',
                    term: d.name,
                    year: state.year || null,
                  },
                  position: pos,
                  trail: [{ label: 'Compare vendor names', path: pos }],
                }}
              />
            )}
            {d.source && (
              <p>
                <a href={d.source}>Board expenditure download</a>
              </p>
            )}
          </>
        )}
      </div>
    </main>
  );
}
