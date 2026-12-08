import { DirectorySaveSearch } from '../workspace/SaveSearch';
import { useState } from 'react';
import { apiPath, useRead } from '../api/read';
import { Link, useLocation } from '../router';
import { vendorView } from './vendorLinks';
import { useLiveSearch } from '../search/useLiveSearch';
import { useAddressState } from '../ui/addressState';
import { formatMoney } from '../ui/money';
import { ResearchFilterPanel } from './ResearchFilterPanel';

interface Row {
  name: string | null;
  records: number;
  amount: string | null;
  payers: number;
  checked: number;
  share: string | null;
}
interface Ranking {
  state: string;
  year: number | null;
  years: number[];
  rows: Row[];
  scope_amount: string | null;
  version: string;
  has_more: boolean;
  source: string;
}
export function VendorRanking() {
  const [state, set] = useAddressState({
    rankYear: '',
    year: '',
    service: '',
    payer: '',
    house: '',
    category: 'expenditures',
    rankQ: '',
    rankSort: 'amount',
    net: 'any',
    verified: '',
    rankOffset: '',
    rankVersion: '',
    paymentType: '',
    min: '',
    max: '',
    legacy: '',
  });
  const loc = useLocation();
  const pos = loc.pathname + loc.search;
  const change = (next: Partial<typeof state>) => set({ ...next, rankOffset: '', rankVersion: '' });
  const [typed, type, apply] = useLiveSearch(state.rankQ, pos, (q) => change({ rankQ: q }));
  const offset = Number(state.rankOffset) || 0;
  const r = useRead<Ranking>(
    apiPath(['finance', 'investigations', 'vendor-ranking'], {
      year: state.rankYear || state.year,
      service: state.service,
      payer: state.payer,
      house: state.house,
      category: state.category,
      q: state.rankQ,
      sort: state.rankSort,
      amount: state.net,
      confirmed: state.verified,
      payment_type: state.paymentType,
      min_amount: state.min,
      max_amount: state.max,
      offset,
      version: state.rankVersion,
    }),
    { sharePending: true },
  );
  const d = r.data;
  return (
    <section className="vj-ranking" aria-label="Vendor ranking">
      {state.legacy === 'confirmed' && state.verified === 'true' && (
        <p>
          This link shows only payees with checked identity records{' '}
          <button onClick={() => change({ verified: '', legacy: '' })}>
            Include names as filed
          </button>
        </p>
      )}
      {state.paymentType && (
        <p>
          Payment type · {state.paymentType}{' '}
          <button onClick={() => change({ paymentType: '' })}>Clear payment type</button>
        </p>
      )}
      {(state.min || state.max) && (
        <p>
          Net amount · {state.min || 'No minimum'} to {state.max || 'No maximum'}{' '}
          <button onClick={() => change({ min: '', max: '' })}>Clear amount range</button>
        </p>
      )}
      <form
        role="search"
        className="vj-search inv-controls"
        onSubmit={(e) => {
          e.preventDefault();
          apply();
        }}
      >
        <label>
          Search filed names
          <input type="search" value={typed} onChange={(e) => type(e.target.value)} />
        </label>
        <ResearchFilterPanel
          clear={() =>
            change({
              rankYear: '',
              year: '',
              category: 'expenditures',
              rankSort: 'amount',
              net: 'any',
              verified: '',
              service: '',
              payer: '',
              house: '',
              paymentType: '',
              min: '',
              max: '',
            })
          }
        >
          <label>
            Filing year
            <select
              value={state.rankYear || state.year || d?.year || ''}
              onChange={(e) => change({ rankYear: e.target.value })}
            >
              {(d?.years ?? []).map((y) => (
                <option key={y}>{y}</option>
              ))}
            </select>
          </label>
          <label>
            Payment category
            <select value={state.category} onChange={(e) => change({ category: e.target.value })}>
              <option value="expenditures">Campaign expenditures</option>
              <option value="independent">Independent expenditures</option>
            </select>
          </label>
          <label>
            Sort by
            <select value={state.rankSort} onChange={(e) => change({ rankSort: e.target.value })}>
              <option value="amount">Net itemized dollars</option>
              <option value="payers">Most paying committees</option>
              {state.rankSort === 'amount_smallest' && (
                <option value="amount_smallest">Smallest total first</option>
              )}
              {state.rankSort === 'records' && <option value="records">Most records</option>}
              <option value="name">Name</option>
            </select>
          </label>

          <label>
            Net amount
            <select value={state.net} onChange={(e) => change({ net: e.target.value })}>
              <option value="any">Any amount</option>
              <option value="ge1k">$1,000 or more</option>
              <option value="ge10k">$10,000 or more</option>
              <option value="lt1k">Under $1,000</option>
            </select>
          </label>
          <label>
            <span>
              <input
                type="checkbox"
                checked={state.verified === 'true'}
                onChange={(e) => change({ verified: e.target.checked ? 'true' : '' })}
              />{' '}
              With checked identity records
            </span>
          </label>
        </ResearchFilterPanel>
        <button className="f-btn" type="submit">
          Search
        </button>
      </form>
      <DirectorySaveSearch title="Vendors" terms={state.rankQ} />
      {r.loading && <p role="status">Loading payees…</p>}
      {r.failed && (
        <p role="alert">
          Couldn’t load payees{' '}
          <button onClick={() => (r.changed ? change({}) : r.retry())}>
            {r.changed ? 'Reload current filings' : 'Try again'}
          </button>
        </p>
      )}
      {d?.state === 'unavailable' && <p>No source file held for this period</p>}
      {d?.state === 'reported' && (
        <>
          <p>
            {d.scope_amount === null
              ? 'The scope includes payments with missing amounts'
              : `Shares of ${formatMoney(d.scope_amount)} in filing year ${d.year}, including unclear names`}
          </p>
          {d.rows.length ? (
            <div
              className="inv-table-wrap"
              role="region"
              aria-label="Ranked recipients"
              tabIndex={0}
            >
              <table>
                <thead>
                  <tr>
                    {[
                      'Rank',
                      'Recipient',
                      'Net itemized',
                      'Payments',
                      'Paying committees',
                      'Identity',
                      'Share',
                    ].map((c) => (
                      <th key={c} scope="col">
                        {c}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {d.rows.map((row, i) => {
                    const scope = {
                      vendor: row.name || undefined,
                      year: d.year ?? undefined,
                      category: state.category,
                      payer: state.payer,
                      service: state.service,
                      house: state.house,
                      paymentType: state.paymentType,
                    };
                    const shown = formatMoney(row.amount) ?? 'Incomplete';
                    const label = row.checked
                      ? row.checked === row.records
                        ? 'Checked'
                        : 'Partly checked'
                      : 'As filed';
                    return (
                      <tr key={JSON.stringify(row.name)}>
                        <td data-label="Rank">{offset + i + 1}</td>
                        <th scope="row">
                          {row.name ? (
                            <Link to={vendorView(scope, pos)}>{row.name}</Link>
                          ) : (
                            <UnclearNames
                              category={state.category}
                              year={d.year}
                              paymentType={state.paymentType}
                            />
                          )}
                        </th>
                        <td data-label="Net itemized">
                          {row.name ? (
                            <Link
                              className="vj-payment-total"
                              aria-label={'View payments to ' + row.name + ' · ' + shown}
                              to={vendorView({ ...scope, tab: 'payments', view: 'rows' }, pos)}
                            >
                              {shown}
                            </Link>
                          ) : (
                            shown
                          )}
                        </td>
                        <td data-label="Payments">{row.records}</td>
                        <td data-label="Paying committees">{row.payers}</td>
                        <td data-label="Identity">{label}</td>
                        <td data-label="Share">
                          {row.share === null ? 'Unavailable' : row.share + '%'}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          ) : (
            <p>No matching payees</p>
          )}
          <nav className="inv-controls" aria-label="Vendor ranking pages">
            {offset > 0 && (
              <button
                onClick={() =>
                  set({
                    rankOffset: String(Math.max(0, offset - 25)),
                    rankVersion: d.version,
                  })
                }
              >
                Previous
              </button>
            )}
            {d.has_more && (
              <button
                onClick={() =>
                  set({
                    rankOffset: String(offset + 25),
                    rankVersion: d.version,
                  })
                }
              >
                Next
              </button>
            )}
          </nav>
          {d.source && (
            <p>
              <a href={d.source}>View source file</a>
            </p>
          )}
        </>
      )}
    </section>
  );
}

function UnclearNames({
  category,
  year,
  paymentType,
}: {
  category: string;
  year: number | null;
  paymentType: string;
}) {
  const [open, setOpen] = useState(false);
  const [offset, page] = useState(0);
  const read = useRead<{
    rows: {
      number: number;
      name: string | null;
      payer: string | null;
      amount: string | null;
      type: string | null;
    }[];
    source: string;
    has_more: boolean;
  }>(
    open
      ? apiPath(['finance', 'investigations', 'unclear-payees'], {
          category,
          year,
          payment_type: paymentType,
          offset,
        })
      : null,
  );
  return (
    <details open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>Recipient name unclear</summary>
      {read.loading && <p role="status">Loading source rows…</p>}
      {read.failed && <button onClick={read.retry}>Try again</button>}
      {read.data && (
        <>
          <ul>
            {read.data.rows.map((r) => (
              <li key={r.number}>
                {r.name || 'Blank filed name'} · {r.payer || 'Payer not given'} ·{' '}
                {formatMoney(r.amount) ?? 'Amount not given'} · {r.type || 'Type not given'} ·{' '}
                <a href={read.data!.source}>Download row {r.number}</a>
              </li>
            ))}
          </ul>
          {offset > 0 && <button onClick={() => page(offset - 25)}>Previous records</button>}
          {read.data.has_more && <button onClick={() => page(offset + 25)}>Next records</button>}
        </>
      )}
    </details>
  );
}
