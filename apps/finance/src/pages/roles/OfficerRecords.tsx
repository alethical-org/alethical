import { createPortal } from 'react-dom';
import { useEffect, useState } from 'react';
import { citationAction, portableSourceUrl } from '../../sourceLinks';
import { apiPath, useRead } from '../../api/read';
import { Link, useLocation } from '../../router';
import { returnTarget, withFrom } from '../../returnContext';
import { hrefFor, type RouteMatch } from '../../routes';
import { useAddressState } from '../../ui/addressState';
import { BackLink } from '../../ui/parts';
import { formatDay, formatMoney } from '../../ui/money';
import { WorkspaceSelect } from '../../workspace/WorkspaceSelect';
import { KeepFindings, SaveSearch } from '../../workspace/actions';
import type { Finding } from '../../workspace/api';
import './roles.css';

const funds: Record<string, string> = {
  '20006': 'DFL House Caucus',
  '20010': 'House Republican Campaign Committee',
  '20011': 'DFL Senate Caucus',
  '20013': 'Senate Victory Fund',
};
type View = 'officers' | 'connections' | 'transfers' | 'caucus';
interface Result {
  scope: Record<string, unknown>;
  source_version: string;
  findings: Finding[];
  gaps: string[];
  total: number;
  stats?: {
    members: number;
    covered_members: number;
    median: string | null;
    minimum: string | null;
    maximum: string | null;
    roster_date: string;
    financial_cutoff: string;
  };
}
const keys = {
  query: '',
  officerRole: '',
  jurisdiction: '',
  relation: 'owned',
  during: 'true',
  recordYear: '',
  asof: '',
  direction: 'received',
  group: '',
  rowpage: '1',
  investigation: 'officers',
};
const captions: Record<string, string> = {
  registration: 'Registration',
  jurisdiction: 'Jurisdiction',
  purpose: 'Filed purpose',
  amount: 'Reported amount',
  unpaid_amount: 'Reported unpaid',
  reported_amount: 'Reported total',
  transaction_type: 'Filed type',
  reporting_year: 'Reporting year',
  financial_cutoff: 'Transaction cutoff',
  roster_date: 'Membership roster',
  leadership_source_date: 'Leadership source',
  leadership_post: 'Leadership post',
  reconciled_amount: 'Matched transfers',
  transfer_status: 'Transfer evidence',
  underlying_rows: 'Underlying rows',
  payment_date: 'Filed date',
  in_kind: 'In-kind',
  source: 'Source',
  role: 'Role',
  period: 'Service',
  committee: 'Committee',
  company: 'Business',
  relationship: 'Connection',
};
function getValue(key: string, value: unknown) {
  if (value === null || value === undefined || value === '') return 'Not reported';
  if (['reported_amount', 'amount', 'unpaid_amount', 'reconciled_amount'].includes(key))
    return formatMoney(String(value)) ?? 'Not reported';
  if (['payment_date', 'financial_cutoff', 'roster_date', 'leadership_source_date'].includes(key))
    return formatDay(String(value)) ?? String(value);
  return String(value);
}
/** Register filters reuse the Finance field that wraps long names; the
 * dedicated role pages keep their existing native select presentation. */
function RoleChoice({
  label,
  value,
  onChange,
  options,
  scoped,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: [string, string][];
  scoped: boolean;
}) {
  return (
    <label>
      {label}
      {scoped ? (
        <WorkspaceSelect
          value={value}
          onChange={onChange}
          options={options.map(([value, label]) => ({ value, label }))}
        />
      ) : (
        <select value={value} onChange={(event) => onChange(event.target.value)}>
          {options.map(([key, name]) => (
            <option key={key} value={key}>
              {name}
            </option>
          ))}
        </select>
      )}
    </label>
  );
}
export function RecordResults({
  view,
  person = '',
  committee = '',
  recordYear = '',
  filterHost,
  minnesotaDirectory = false,
}: {
  view: View;
  person?: string;
  committee?: string;
  recordYear?: string;
  filterHost?: HTMLDivElement | null;
  minnesotaDirectory?: boolean;
}) {
  const loc = useLocation();
  const here = loc.pathname + loc.search;
  const [a, set] = useAddressState({
    ...keys,
    jurisdiction: minnesotaDirectory ? 'Minnesota' : '',
  });
  const [typed, setTyped] = useState(a.query);
  useEffect(() => setTyped(a.query), [a.query]);
  useEffect(() => {
    if (typed === a.query) return;
    const id = window.setTimeout(() => set({ query: typed, rowpage: '1' }), 200);
    return () => window.clearTimeout(id);
  }, [typed, a.query, set]);
  const group = view === 'caucus' && a.group in funds ? a.group : committee;
  const page = Math.max(1, Number.parseInt(a.rowpage, 10) || 1);
  const query = {
    view,
    person,
    committee: group,
    q: a.query,
    role: a.officerRole,
    jurisdiction: minnesotaDirectory && a.jurisdiction !== 'Federal' ? 'Minnesota' : a.jurisdiction,
    relation: a.relation,
    during: a.during,
    year: recordYear || a.recordYear,
    cutoff: a.asof,
    direction: a.direction,
    offset: (page - 1) * 25,
  };
  const path = apiPath(['finance', 'role-records'], query);
  const r = useRead<Result>(path);
  const data = r.dataPath === path ? r.data : null;
  const [selection, setSelection] = useState<{ version: string; ids: string[] }>({
    version: '',
    ids: [],
  });
  const version = JSON.stringify([path, data?.source_version]);
  const selected = selection.version === version ? selection.ids : [];
  const question =
    view === 'caucus'
      ? 'Compare caucus members'
      : view === 'transfers'
        ? 'Transfers between committees'
        : view === 'connections'
          ? 'Officer and vendor connections'
          : 'Committee officers';
  const context = { question, scope: data?.scope ?? {}, position: here, trail: [] };
  const search = view !== 'caucus';
  const filter = (key: keyof typeof keys, value: string) => set({ [key]: value, rowpage: '1' });
  const searchField = search && (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        filter('query', typed);
      }}
      className="role-search"
    >
      <label>
        {minnesotaDirectory
          ? 'Name (optional)'
          : 'Search ' +
            (view === 'transfers'
              ? 'transfers'
              : view === 'officers'
                ? 'appointments'
                : 'connections')}
        <input
          type="search"
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
          placeholder={
            minnesotaDirectory
              ? undefined
              : view === 'transfers'
                ? 'Committee name or registration number'
                : 'Name, role, committee or year'
          }
        />
      </label>
    </form>
  );
  const relationField = (
    <RoleChoice
      label="Connection"
      value={a.relation}
      onChange={(value) => filter('relation', value)}
      options={[
        ['owned', 'Documented owner'],
        ['other', 'Other documented affiliation'],
      ]}
      scoped={minnesotaDirectory}
    />
  );
  const controls = (
    <>
      {!minnesotaDirectory && searchField}
      <div className="role-filters">
        {view === 'connections' && minnesotaDirectory && relationField}
        {view === 'caucus' && (
          <label>
            Caucus
            <select value={group} onChange={(e) => filter('group', e.target.value)}>
              {Object.entries(funds).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        )}
        {(view === 'connections' || view === 'officers') && (
          <>
            <RoleChoice
              label="Role"
              value={a.officerRole}
              onChange={(value) => filter('officerRole', value)}
              options={[
                ['', minnesotaDirectory ? 'Chair or treasurer' : 'All roles'],
                ['Chair', 'Chair'],
                ['Treasurer', 'Treasurer'],
              ]}
              scoped={minnesotaDirectory}
            />
            <RoleChoice
              label="Jurisdiction"
              value={query.jurisdiction}
              onChange={(value) => filter('jurisdiction', value)}
              options={[
                ...(minnesotaDirectory ? [] : [['', 'All jurisdictions'] as [string, string]]),
                ['Minnesota', 'Minnesota'],
                ['Federal', 'Federal'],
              ]}
              scoped={minnesotaDirectory}
            />
          </>
        )}
        {view === 'connections' && (
          <>
            {!minnesotaDirectory && relationField}
            <RoleChoice
              label="Date range"
              value={a.during}
              onChange={(value) => filter('during', value)}
              options={[
                ['true', 'During service'],
                ['false', 'Any time'],
              ]}
              scoped={minnesotaDirectory}
            />
          </>
        )}
        {view === 'transfers' && (
          <label>
            Transfers
            <select value={a.direction} onChange={(e) => filter('direction', e.target.value)}>
              <option value="received">Received</option>
              <option value="sent">Sent</option>
            </select>
          </label>
        )}
        {view !== 'connections' && (
          <label>
            {view === 'officers' ? 'Service date' : 'Transaction cutoff'}
            <input
              type="date"
              value={a.asof || (view === 'caucus' ? '2026-10-19' : '')}
              onChange={(e) => filter('asof', e.target.value)}
            />
          </label>
        )}
      </div>
      {minnesotaDirectory && searchField}
    </>
  );
  return (
    <section className="role-records" aria-label={question}>
      {filterHost ? createPortal(controls, filterHost) : controls}
      {r.failed && (
        <p role="alert">
          Couldn’t load these records{' '}
          <button type="button" onClick={r.retry}>
            Try again
          </button>
        </p>
      )}
      {!data && !r.failed && <p role="status">Loading records…</p>}
      {data && (
        <>
          {data.stats && (
            <div className="role-summary">
              <strong>{data.stats.members} members</strong>
              <p>
                Membership on {formatDay(data.stats.roster_date)} · Transactions through{' '}
                {formatDay(data.stats.financial_cutoff)}
              </p>
              {data.stats.median !== null && (
                <p>
                  Median {formatMoney(data.stats.median)} · Range {formatMoney(data.stats.minimum)}{' '}
                  to {formatMoney(data.stats.maximum)} · {data.stats.covered_members} members with
                  comparable records
                </p>
              )}
            </div>
          )}
          {data.gaps.map((g) => (
            <p className="f-scope" key={g}>
              {g}
            </p>
          ))}
          {!data.findings.length && !data.gaps.length && <p>No matching records</p>}
          {!!data.findings.length && (
            <ul className="role-list">
              {data.findings.map((f) => {
                const x = f.fields;
                const regId = String(x.registration ?? '');
                return (
                  <li key={f.id}>
                    <div className="role-line">
                      <label>
                        <input
                          type="checkbox"
                          aria-label={'Select ' + f.title}
                          checked={selected.includes(f.id)}
                          onChange={(e) =>
                            setSelection({
                              version,
                              ids: e.target.checked
                                ? [...selected, f.id]
                                : selected.filter((id) => id !== f.id),
                            })
                          }
                        />
                      </label>
                      <div>
                        <strong>
                          {f.kind === 'appointment' && x.person_id && !person ? (
                            <Link
                              to={withFrom(hrefFor('officer', { id: String(x.person_id) }), here)}
                            >
                              {f.title}
                            </Link>
                          ) : (
                            f.title
                          )}
                        </strong>
                        {f.kind === 'appointment' && (
                          <p>
                            {x.role} ·{' '}
                            {regId ? (
                              <Link to={withFrom(hrefFor('committee', { id: regId }), here)}>
                                {x.committee}
                              </Link>
                            ) : (
                              x.committee
                            )}{' '}
                            · {x.jurisdiction}
                          </p>
                        )}
                        {f.kind === 'appointment' && <p>{x.period}</p>}
                        {f.kind === 'transfer' && (
                          <p>
                            {formatDay(String(x.payment_date ?? '')) || 'Date not reported'} ·{' '}
                            {formatMoney(x.reported_amount as string | null) ??
                              'Amount not reported'}{' '}
                            · {x.transaction_type}
                          </p>
                        )}
                        {f.kind === 'caucus_member' && (
                          <p>
                            {x.leadership_post} ·{' '}
                            {x.reconciled_amount === null
                              ? x.transfer_status
                              : formatMoney(String(x.reconciled_amount))}
                          </p>
                        )}
                        <details>
                          <summary>Evidence</summary>
                          <dl>
                            {Object.entries(x)
                              .filter(
                                ([k, v]) =>
                                  ![
                                    'person_id',
                                    'legislator_id',
                                    'date_basis',
                                    'name_as_filed',
                                    'supported_start',
                                    'supported_end',
                                  ].includes(k) && v !== null,
                              )
                              .map(([k, v]) => (
                                <div key={k}>
                                  <dt>{captions[k] ?? k.replaceAll('_', ' ')}</dt>
                                  <dd>
                                    {k.endsWith('_registration') && v ? (
                                      <Link
                                        to={withFrom(hrefFor('committee', { id: String(v) }), here)}
                                      >
                                        {v}
                                      </Link>
                                    ) : (
                                      getValue(k, v)
                                    )}
                                  </dd>
                                </div>
                              ))}
                          </dl>
                          {x.legislator_id && (
                            <Link
                              to={withFrom(
                                hrefFor('legislator', { id: String(x.legislator_id) }),
                                here,
                              )}
                            >
                              Open legislator
                            </Link>
                          )}
                          {f.qualifications.map((q) => (
                            <p key={q}>{q}</p>
                          ))}
                          {f.citations.map((c, i) => (
                            <p key={i}>
                              {c.source_url ? (
                                <a
                                  href={portableSourceUrl(c.source_url, c.pdf_page)}
                                  target="_blank"
                                  rel="noreferrer"
                                >
                                  {citationAction(c, c.locator || c.source)}
                                </a>
                              ) : (
                                c.locator || c.source
                              )}
                            </p>
                          ))}
                        </details>
                      </div>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
          {data.total > 25 && (
            <nav aria-label="Record pages" className="role-pager">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => set({ rowpage: String(page - 1) })}
              >
                Previous
              </button>
              <span>
                {page} of {Math.ceil(data.total / 25)}
              </span>
              <button
                type="button"
                disabled={page * 25 >= data.total}
                onClick={() => set({ rowpage: String(page + 1) })}
              >
                Next
              </button>
            </nav>
          )}
          <div className="role-actions">
            <SaveSearch context={context} />
            {data.total > 0 && (
              <KeepFindings
                context={context}
                sourceVersion={data.source_version}
                allFilteredCount={data.total}
                findings={data.findings.filter((f) => selected.includes(f.id))}
              />
            )}
          </div>
        </>
      )}
    </section>
  );
}

export function OfficerRecords({ match }: { match: RouteMatch }) {
  const loc = useLocation();
  const b = returnTarget(loc.search) ?? {
    name: 'Committees and funds',
    to: hrefFor('campaign-money') + '?directory=committees',
  };
  const [a, set] = useAddressState(keys);
  const person = match.params.id ?? '';
  return (
    <main id="main" className="f-page">
      <div className="f-content">
        <BackLink name={b.name} to={b.to} />
        <h1 className="f-page-title" tabIndex={-1}>
          {person ? 'Officer appointments' : 'Committee officers'}
        </h1>
        {!person && (
          <div className="role-tabs">
            <button
              aria-pressed={a.investigation !== 'connections'}
              onClick={() => set({ investigation: 'officers', rowpage: '1' })}
            >
              Appointments
            </button>
            <button
              aria-pressed={a.investigation === 'connections'}
              onClick={() => set({ investigation: 'connections', rowpage: '1' })}
            >
              Officer and vendor connections
            </button>
          </div>
        )}
        <RecordResults
          view={!person && a.investigation === 'connections' ? 'connections' : 'officers'}
          person={person}
        />
      </div>
    </main>
  );
}
export function CommitteeOfficers({ id }: { id: string }) {
  const here = useLocation();
  const path = apiPath(['finance', 'role-records'], { view: 'officers', committee: id });
  const read = useRead<Result>(path);
  const data = read.dataPath === path ? read.data : null;
  return (
    <section className="committee-officers">
      <h2 className="f-section-title">Officers</h2>
      {read.failed ? (
        <p role="alert">
          Couldn’t load officers <button onClick={read.retry}>Try again</button>
        </p>
      ) : !data ? (
        <p role="status">Loading officers…</p>
      ) : !data.findings.length ? (
        <p>Officer information unavailable for this period</p>
      ) : (
        <ul>
          {data.findings.map((f) => (
            <li key={f.id}>
              <strong>{f.fields.role}</strong> ·{' '}
              <Link
                to={withFrom(
                  hrefFor('officer', { id: String(f.fields.person_id) }),
                  here.pathname + here.search,
                )}
              >
                {f.title}
              </Link>
              <p>{f.fields.period}</p>
              {f.citations[0].source_url && (
                <a
                  href={portableSourceUrl(f.citations[0].source_url, f.citations[0].pdf_page)}
                  target="_blank"
                  rel="noreferrer"
                >
                  {citationAction(f.citations[0], 'View officer record')}
                </a>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
export function CommitteeTransfers({ id, year }: { id: string; year: number }) {
  const [a, set] = useAddressState({ section: '' });
  const eligible = id in funds;
  return (
    <section className="role-expanded">
      <h2>Transfers between committees</h2>
      <div className="role-tabs">
        <button
          aria-expanded={a.section === 'transfers'}
          onClick={() => set({ section: a.section === 'transfers' ? '' : 'transfers' })}
        >
          View transfers
        </button>
        {eligible && (
          <button
            aria-expanded={a.section === 'caucus'}
            onClick={() => set({ section: a.section === 'caucus' ? '' : 'caucus' })}
          >
            Compare caucus members
          </button>
        )}
      </div>
      {a.section === 'transfers' && (
        <RecordResults view="transfers" committee={id} recordYear={String(year)} />
      )}
      {a.section === 'caucus' && eligible && <RecordResults view="caucus" committee={id} />}
    </section>
  );
}
