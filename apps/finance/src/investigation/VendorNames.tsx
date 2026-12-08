import { apiPath, useRead } from '../api/read';
import { Link, useLocation } from '../router';
import { withFrom } from '../returnContext';
import { hrefFor } from '../routes';
import { useLiveSearch } from '../search/useLiveSearch';
import { useAddressState } from '../ui/addressState';
import { ResearchAreaHeader } from './ResearchAreaHeader';
import { formatMoney } from '../ui/money';
import { SaveSearch } from '../workspace/actions';
import { useFinanceSession } from '../auth/session';
import { investigate } from './navigation';
interface Comparison {
  name: string;
  state: string;
  records: number;
  amount: string | null;
  source: string;
  alternatives: { name: string; records: number; amount: string | null }[];
  verified: {
    name: string;
    amount: string | null;
    records: number;
    evidence: {
      name: string;
      basis: string;
      locator: string | null;
      source: string | null;
      row_numbers: number[];
    }[];
  }[];
}
export function VendorNames() {
  const loc = useLocation();
  const pos = loc.pathname + loc.search;
  const [state, set] = useAddressState({ q: '', year: '' });
  const { canUseWorkspace } = useFinanceSession();
  const [typed, type, apply] = useLiveSearch(state.q, pos, (q) => set({ q }));
  const r = useRead<Comparison>(
    state.q.trim() ? apiPath(['finance', 'investigations', 'vendor-names'], state) : null,
    { sharePending: true },
  );
  const d = r.data;
  return (
    <main id="main" className="f-page inv-main">
      <div className="inv-content">
        <ResearchAreaHeader
          fallback={{ to: hrefFor('home'), name: 'Dashboard' }}
          topic="vendors"
          active="compare-vendor-names"
          query={() => typed.trim()}
        />
        <h2 className="f-section-title">Compare vendor names</h2>
        <form
          className="inv-controls"
          role="search"
          onSubmit={(e) => {
            e.preventDefault();
            apply();
          }}
        >
          <label>
            Filed payee name
            <input type="search" value={typed} onChange={(e) => type(e.target.value)} />
          </label>
          <button className="f-btn">Search</button>
        </form>
        {r.loading && <p role="status">Finding filed spellings…</p>}
        {r.failed && (
          <p role="alert">
            Couldn’t load names <button onClick={r.retry}>Try again</button>
          </p>
        )}
        {d?.state === 'unavailable' && <p>Campaign expenditure records unavailable</p>}
        {d?.state === 'reported' && (
          <>
            <section className="inv-card">
              <h2>{d.name}</h2>
              {d.records ? (
                <>
                  <p>
                    Single filed spelling · {formatMoney(d.amount) ?? 'Incomplete'} · {d.records}{' '}
                    {d.records === 1 ? 'record' : 'records'}
                  </p>
                  <Link
                    to={withFrom(
                      investigate(d.name) +
                        (state.year ? '&year=' + encodeURIComponent(state.year) : ''),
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
              <section className="inv-card">
                <h2>Verified combined</h2>
                {d.verified.length ? (
                  d.verified.map((v) => (
                    <div key={v.name}>
                      <h3>{v.name}</h3>
                      <p>
                        {formatMoney(v.amount) ?? 'Incomplete'} · {v.records}{' '}
                        {v.records === 1 ? 'payment' : 'payments'}
                      </p>
                      <details>
                        <summary>Why are these combined?</summary>
                        {v.evidence.map((ev, i) => (
                          <div key={i}>
                            <h4>{ev.name}</h4>
                            <p>{ev.basis}</p>
                            {ev.locator && <p>{ev.locator}</p>}
                            <p>Download rows {ev.row_numbers.join(', ')}</p>
                            {ev.source && <a href={ev.source}>View match evidence</a>}
                          </div>
                        ))}
                      </details>
                    </div>
                  ))
                ) : (
                  <p>No checked identity links for these payments</p>
                )}
              </section>
            )}
            {d.alternatives.length > 0 && (
              <section className="inv-card">
                <h2>Other filed spellings</h2>
                <p>Open a spelling to inspect its own payments</p>
                <ul>
                  {d.alternatives.map(({ name, records, amount }) => (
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
