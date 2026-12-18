import { useReportPicks, useReportSelection } from '../../workspace/useReportSelection';
import { useLiveSearch } from '../../search/useLiveSearch';
import { FollowControl } from '../../following/FollowControl';
import { createPortal } from 'react-dom';
import { useEffect, useId, useRef, useState } from 'react';
import { citationAction, citationHref } from '../../sourceLinks';
import { apiPath, useRead } from '../../api/read';
import { Link, navigate, useLocation } from '../../router';
import { returnTarget, withFrom } from '../../returnContext';
import { hrefFor, type RouteMatch } from '../../routes';
import { useAddressState } from '../../ui/addressState';
import { BackLink } from '../../ui/parts';
import { FilterIcon } from '../../ui/FilterIcon';
import { formatDay, formatMoney } from '../../ui/money';
import { WorkspaceSelect } from '../../workspace/WorkspaceSelect';
import { KeepFindings, SaveSearch } from '../../workspace/actions';
import type { Citation, Finding } from '../../workspace/api';
import { UnionFundConnection } from './UnionFundConnection';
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
  person_profile?: {
    name: string;
    identity_source?: Citation;
    giving?: string;
    same_name?: {
      committee: string;
      role: string;
      period: string;
      source: Citation;
      officer_records?: Finding['officer_records'];
    }[];
  };
  coverage?: string[];
  unavailable_officers?: {
    committee: string;
    registration: string;
    roles: string[];
    year: number;
    citation: Citation;
  }[];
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
  record: 'Record',
  records: 'Records',
};
function getValue(key: string, value: unknown) {
  if (value === null || value === undefined || value === '') return 'Not reported';
  if (['reported_amount', 'amount', 'unpaid_amount', 'reconciled_amount'].includes(key))
    return formatMoney(String(value)) ?? 'Not reported';
  if (['payment_date', 'financial_cutoff', 'roster_date', 'leadership_source_date'].includes(key))
    return formatDay(String(value)) ?? String(value);
  return String(value);
}
/** Preserve each filing's exact spelling, date and link within its appointment. */
type OfficerEvidenceFinding = Pick<
  Finding,
  'id' | 'title' | 'fields' | 'citations' | 'officer_records'
>;
function OfficerSources({ finding }: { finding: OfficerEvidenceFinding }) {
  const records = finding.officer_records?.length
    ? finding.officer_records
    : [
        {
          id: finding.id,
          name: String(finding.fields.name_as_filed ?? finding.title),
          period: String(finding.fields.period ?? ''),
          citations: finding.citations,
        },
      ];
  // The source may print the same locator on several distinct notices.
  const labels = records.map((record) =>
    record.citations.map((citation) =>
      citationAction(citation, citation.locator || citation.source || 'View officer record'),
    ),
  );
  const counts = new Map<string, number>();
  for (const label of labels.flat()) counts.set(label, (counts.get(label) ?? 0) + 1);
  const positions = new Map<string, number>();
  return records.map((record, index) => (
    <div className="officer-observation" key={record.id + '-' + index}>
      {record.name !== finding.title && record.name !== records[index - 1]?.name && (
        <p>Filed as {record.name}</p>
      )}
      {record.period !== finding.fields.period && <p>{record.period}</p>}
      {record.citations.map((citation, i) => {
        const href = citationHref(citation);
        const base = labels[index][i];
        const n = (positions.get(base) ?? 0) + 1;
        positions.set(base, n);
        const label = counts.get(base)! > 1 ? `${base} (${n} of ${counts.get(base)})` : base;
        return (
          <p key={i}>
            {href ? (
              <a href={href} target="_blank" rel="noreferrer">
                {label}
              </a>
            ) : (
              label
            )}
          </p>
        );
      })}
    </div>
  ));
}

function OfficerEvidence({ finding }: { finding: OfficerEvidenceFinding }) {
  const records = finding.officer_records;
  const several =
    (records?.length ?? 0) > 1 || (records?.[0]?.citations ?? finding.citations).length > 1;
  return (
    <>
      <p>{finding.fields.period}</p>
      {several ? (
        <details className="officer-evidence">
          <summary>Officer records</summary>
          <OfficerSources finding={finding} />
        </details>
      ) : (
        <OfficerSources finding={finding} />
      )}
    </>
  );
}

/** Register filters reuse the Alethical.AI field that wraps long names; the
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
    grouped: view === 'officers' || undefined,
    person,
    committee: group,
    q: a.query,
    role: a.officerRole,
    jurisdiction: minnesotaDirectory && a.jurisdiction !== 'Federal' ? 'Minnesota' : a.jurisdiction,
    relation: a.relation,
    during: a.during,
    year: recordYear === 'all' ? '' : recordYear || a.recordYear,
    cutoff: a.asof,
    direction: a.direction,
    offset: (page - 1) * 25,
  };
  const path = apiPath(['finance', 'role-records'], query);
  const r = useRead<Result>(path);
  const data = r.dataPath === path ? r.data : null;
  const treasurer =
    person &&
    data?.findings.find(
      (f) =>
        f.kind === 'appointment' &&
        f.fields.person_id === person &&
        f.fields.identity_confirmed === true &&
        f.fields.jurisdiction === 'Minnesota' &&
        ['Treasurer', 'Deputy treasurer'].includes(String(f.fields.role)),
    );
  const version = JSON.stringify([data?.scope, data?.source_version]);
  const picks = useReportPicks(version);
  const mode = useReportSelection(version, () => picks.replace([]));
  const question =
    view === 'caucus'
      ? 'Compare caucus members'
      : view === 'transfers'
        ? 'Transfers between committees'
        : view === 'connections'
          ? 'Officer and vendor connections'
          : 'Committee officers';
  const context = {
    question,
    scope: data?.scope ?? {},
    position: here,
    trail: [],
  };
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
                ['Deputy treasurer', 'Deputy treasurer'],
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
      {person && (
        <h1 className="f-page-title" tabIndex={-1}>
          {data?.person_profile?.name ?? 'Officer appointments'}
        </h1>
      )}
      {data?.person_profile?.identity_source && (
        <p>
          Identity confirmed by the Board’s{' '}
          <a href={citationHref(data.person_profile.identity_source) || undefined}>
            {data.person_profile.identity_source.locator}
          </a>
        </p>
      )}
      {person === 'people-letter-30686-20240514' && <UnionFundConnection on="signature" />}
      {person && <h2>Appointments</h2>}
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
          {treasurer && (
            <FollowControl
              role="treasurer"
              subjectKind="officer"
              subjectKey={person}
              label={String(treasurer.fields.name_as_filed)}
            />
          )}
          {!data.findings.length && !data.gaps.length && <p>No matching records</p>}
          {(a.query || a.officerRole || a.recordYear || a.asof || view === 'connections') && (
            <SaveSearch context={context} />
          )}
          {!!data.findings.length && mode.control}
          {!!data.findings.length && (
            <ul className="role-list">
              {data.findings.map((f) => {
                const x = f.fields;
                const regId = String(x.registration ?? '');
                return (
                  <li key={f.id}>
                    <div className="role-line">
                      {mode.active && (
                        <label>
                          <input
                            data-report-choice={mode.choiceId}
                            type="checkbox"
                            aria-label={'Select ' + f.title}
                            checked={picks.rows.some((row) => row.id === f.id)}
                            onChange={(e) => picks.toggle(f, e.target.checked)}
                          />
                        </label>
                      )}
                      <div>
                        <strong>
                          {f.kind === 'appointment' &&
                          x.identity_confirmed &&
                          x.person_id &&
                          !person ? (
                            <Link
                              to={withFrom(hrefFor('officer', { id: String(x.person_id) }), here)}
                            >
                              {f.title}
                            </Link>
                          ) : person && data.person_profile?.name === f.title ? null : (
                            f.title
                          )}
                          {f.kind === 'appointment' && x.identity_confirmed !== true && (
                            <>
                              {' '}
                              <small className="officer-unconfirmed">Identity unconfirmed</small>
                            </>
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
                                    'service_status',
                                    'observation_date',
                                    'listing_year',
                                    'identity_confirmed',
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
                                        to={withFrom(
                                          hrefFor('committee', {
                                            id: String(v),
                                          }),
                                          here,
                                        )}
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
                                hrefFor('legislator', {
                                  id: String(x.legislator_id),
                                }),
                                here,
                              )}
                            >
                              Open legislator
                            </Link>
                          )}
                          {f.qualifications.map((q) => (
                            <p key={q}>{q}</p>
                          ))}
                          {f.kind === 'appointment' ? (
                            <OfficerSources finding={f} />
                          ) : (
                            f.citations.map((c, i) => (
                              <p key={i}>
                                {c.source_url ? (
                                  <a
                                    href={citationHref(c) || undefined}
                                    target="_blank"
                                    rel="noreferrer"
                                  >
                                    {citationAction(c, c.locator || c.source)}
                                  </a>
                                ) : (
                                  c.locator || c.source
                                )}
                              </p>
                            ))
                          )}
                        </details>
                      </div>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
          {data.person_profile?.giving && (
            <section>
              <h2>Giving</h2>
              <p>{data.person_profile.giving}</p>
            </section>
          )}
          {!!data.person_profile?.same_name?.length && (
            <section>
              <h2>Same name, kept apart</h2>
              <p>These filings name {data.person_profile.name}. Identity unconfirmed</p>
              <ul>
                {data.person_profile.same_name.map((row, index) => (
                  <li key={row.committee + row.role + row.period + index}>
                    {row.committee} · {row.role}
                    <OfficerEvidence
                      finding={{
                        id: String(index),
                        title: data.person_profile!.name,
                        fields: { period: row.period },
                        citations: [row.source],
                        officer_records: row.officer_records,
                      }}
                    />
                  </li>
                ))}
              </ul>
            </section>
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
            {mode.active && data.total > 0 && (
              <KeepFindings
                onSaved={mode.onSaved}
                context={context}
                sourceVersion={data.source_version}
                allFilteredCount={data.total}
                findings={picks.rows}
              />
            )}
          </div>
        </>
      )}
    </section>
  );
}

function OfficerDirectory() {
  const location = useLocation();
  const here = location.pathname + location.search;
  const [state, set] = useAddressState(keys);
  const [draft, type, apply] = useLiveSearch(state.query, here, (query) =>
    set({ query, rowpage: '1' }),
  );
  const [open, setOpen] = useState(false);
  const panel = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const panelId = useId();
  useEffect(() => {
    if (!open) return;
    function dismiss(e: PointerEvent) {
      if (!panel.current?.contains(e.target as Node)) setOpen(false);
    }
    function escape(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        setOpen(false);
        trigger.current?.focus();
      }
    }
    document.addEventListener('pointerdown', dismiss);
    document.addEventListener('keydown', escape);
    return () => {
      document.removeEventListener('pointerdown', dismiss);
      document.removeEventListener('keydown', escape);
    };
  }, [open]);
  const typedYears = state.query.match(/\b(?:19|20)\d{2}\b/g) ?? [];
  const typedYear = typedYears.length === 1 ? typedYears[0] : '';
  const conflict = typedYear && state.recordYear && typedYear !== state.recordYear;
  const query = typedYear ? state.query.replace(typedYear, '').trim() : state.query;
  const year = state.recordYear || typedYear;
  const page = Math.max(1, Number.parseInt(state.rowpage, 10) || 1);
  const path = apiPath(['finance', 'role-records'], {
    view: 'officers',
    grouped: true,
    q: query,
    role: state.officerRole,
    year,
    jurisdiction: state.jurisdiction,
    cutoff: state.asof,
    offset: (page - 1) * 25,
  });
  const read = useRead<Result>(path, { keepPrevious: true });
  const data = read.data;
  const current = read.dataPath === path;
  // The rows on screen belong to the response that drew them, which stays while the
  // next page loads or after it fails, so their range comes from that response.
  const shown = Number(new URLSearchParams(read.dataPath?.split('?')[1] ?? '').get('offset')) || 0;
  const version = JSON.stringify([data?.scope, data?.source_version]);
  const picks = useReportPicks(version);
  const mode = useReportSelection(version, () => picks.replace([]));
  const groups = [
    ['current', year ? 'Serving in ' + year + ' · current' : 'Current'],
    ['former', year ? 'Serving in ' + year + ' · former' : 'Former'],
    ['listed', 'Service dates not confirmed'],
  ];
  const filter = (key: keyof typeof keys, value: string) =>
    set({
      [key]: value,
      rowpage: '1',
      ...(key === 'recordYear' && !value && typedYear ? { query } : {}),
    });
  const filters = [
    {
      key: 'officerRole',
      label: 'Role',
      values: ['Chair', 'Treasurer', 'Deputy treasurer'],
      all: 'All roles',
    },
    {
      key: 'recordYear',
      label: 'Year',
      values: Array.from(
        new Set([
          ...(year ? [year] : []),
          ...Array.from({ length: Math.max(1, new Date().getFullYear() - 2019) }, (_, i) =>
            String(new Date().getFullYear() - i),
          ),
        ]),
      )
        .sort()
        .reverse(),
      all: 'All years',
    },
    {
      key: 'jurisdiction',
      label: 'Jurisdiction',
      values: ['Minnesota', 'Federal'],
      all: 'All jurisdictions',
    },
  ] as const;
  const active = filters.filter((f) => state[f.key]);
  const context = {
    question: 'Committee officers',
    scope: data?.scope ?? {},
    position: here,
    trail: [],
  };
  return (
    <section className="role-records officer-directory" aria-label="Appointments">
      <p>
        Chairs, treasurers and deputies across committees. Each appointment shows the period its
        record supports and the filing it comes from.
      </p>
      <div className="officer-search">
        <form
          className="role-search"
          role="search"
          onSubmit={(e) => {
            e.preventDefault();
            apply();
          }}
        >
          <label>
            Search by person or committee
            <input type="search" value={draft} onChange={(e) => type(e.target.value)} />
          </label>
        </form>
        <div className="officer-filter" ref={panel}>
          <button
            className="f-btn f-btn-secondary"
            type="button"
            aria-expanded={open}
            aria-controls={panelId}
            ref={trigger}
            onClick={() => setOpen(!open)}
          >
            <FilterIcon />
            Filters{active.length ? ' · ' + active.length : ''}
          </button>
          {open && (
            <div
              id={panelId}
              className="role-filters officer-filter-panel"
              role="group"
              aria-label="Officer filters"
            >
              {filters.map((f) => (
                <RoleChoice
                  key={f.key}
                  label={f.label}
                  value={f.key === 'recordYear' ? year : state[f.key]}
                  onChange={(v) => filter(f.key, v)}
                  options={[['', f.all], ...f.values.map((v) => [v, v] as [string, string])]}
                  scoped
                />
              ))}
              {!!active.length && (
                <button
                  type="button"
                  className="f-link"
                  onClick={() =>
                    set({
                      officerRole: '',
                      recordYear: '',
                      query,
                      jurisdiction: '',
                      rowpage: '1',
                    })
                  }
                >
                  Clear filters
                </button>
              )}
            </div>
          )}
        </div>
      </div>
      {!!active.length && (
        <div className="officer-chips" aria-label="Applied filters">
          {active.map((f) => (
            <button
              type="button"
              className="f-chip"
              key={f.key}
              aria-label={'Remove ' + f.label + ' ' + state[f.key]}
              onClick={() => filter(f.key, '')}
            >
              {f.label} · {state[f.key]} ×
            </button>
          ))}
        </div>
      )}
      {conflict && (
        <div role="status">
          Search says {typedYear}. The Year filter shows {state.recordYear}.{' '}
          <button type="button" className="f-link" onClick={() => filter('recordYear', typedYear)}>
            Use {typedYear}
          </button>{' '}
          <button type="button" className="f-link" onClick={() => apply(query)}>
            Keep {state.recordYear}
          </button>
        </div>
      )}
      {read.failed && (
        <p role="alert">
          Couldn’t load these records{' '}
          <button type="button" onClick={read.retry}>
            Try again
          </button>
        </p>
      )}
      {!data && !read.failed && <p role="status">Loading records…</p>}
      {data && (
        <>
          <div className="wk-search-count">
            <p role="status">
              {!current ? (read.failed ? 'Previous results · ' : 'Updating results · ') : ''}
              {data.total > 25 || shown > 0
                ? `${data.findings.length ? `${shown + 1}–${shown + data.findings.length}` : 0} of ${data.total.toLocaleString('en-US')} appointments`
                : `${data.total} ${data.total === 1 ? 'appointment' : 'appointments'}`}
            </p>
            {current && (state.query || filters.length > 0) && <SaveSearch context={context} />}
          </div>
          {current && !!data.findings.length && mode.control}
          {groups.map(([key, title]) => {
            const rows = data.findings.filter((f) => f.fields.service_status === key);
            return rows.length ? (
              <section key={key} className="officer-group" aria-label={title}>
                <h2>{title}</h2>
                <ul className="role-list">
                  {rows.map((f) => {
                    const x = f.fields,
                      reg = String(x.registration ?? ''),
                      id = String(x.person_id);
                    const officerPath = hrefFor('officer', { id });
                    return (
                      <li key={f.id}>
                        <div className="role-line">
                          {mode.active && (
                            <input
                              data-report-choice={mode.choiceId}
                              type="checkbox"
                              aria-label={'Select ' + f.title + ' · ' + x.committee}
                              disabled={!current}
                              checked={picks.rows.some((row) => row.id === f.id)}
                              onChange={(e) => picks.toggle(f, e.target.checked)}
                            />
                          )}
                          <div>
                            <strong>
                              {x.identity_confirmed ? (
                                <Link to={withFrom(officerPath, here)} data-return-key={f.id}>
                                  {f.title}
                                </Link>
                              ) : (
                                <>
                                  {f.title}{' '}
                                  <small className="officer-unconfirmed">
                                    Identity unconfirmed
                                  </small>
                                </>
                              )}
                            </strong>
                            <p>
                              <b>{x.role}</b> ·{' '}
                              {reg ? (
                                <>
                                  <Link
                                    to={withFrom(hrefFor('committee', { id: reg }), here)}
                                    data-return-key={f.id + '-committee'}
                                  >
                                    {x.committee}
                                  </Link>{' '}
                                  #{reg}
                                </>
                              ) : (
                                x.committee
                              )}{' '}
                              · {x.jurisdiction}
                            </p>
                            <OfficerEvidence finding={f} />
                            {key === 'listed' && year && !x.listing_year && !x.observation_date && (
                              <p className="f-scope">
                                Shown for every year because this record gives no service interval
                              </p>
                            )}
                          </div>
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </section>
            ) : null;
          })}
          {!!data.unavailable_officers?.length && (
            <section className="officer-group" aria-label="Officer information unavailable">
              <h2>Officer information unavailable</h2>
              <ul className="role-list">
                {data.unavailable_officers.map((gap) => {
                  const source = citationHref(gap.citation);
                  return (
                    <li key={gap.registration}>
                      <Link to={withFrom(hrefFor('committee', { id: gap.registration }), here)}>
                        {gap.committee}
                      </Link>{' '}
                      #{gap.registration}
                      <p>
                        {gap.roles.join(' and ')} · Not named in this {gap.year} record
                      </p>
                      {source && (
                        <a href={source} target="_blank" rel="noreferrer">
                          {citationAction(
                            gap.citation,
                            gap.citation.locator || gap.citation.source,
                          )}
                        </a>
                      )}
                    </li>
                  );
                })}
              </ul>
            </section>
          )}
          {data.total === 0 && (
            <p>
              No appointments match. Search covers officer names and committee names in the held
              records.
            </p>
          )}
          {(data.total > 25 || page > 1) && (
            <nav aria-label="Record pages" className="role-pager">
              <button
                disabled={page <= 1 || !current}
                onClick={() => set({ rowpage: String(page - 1) })}
              >
                Previous
              </button>
              <span>Page {page}</span>
              <button
                disabled={page * 25 >= data.total || !current}
                onClick={() => set({ rowpage: String(page + 1) })}
              >
                Next
              </button>
            </nav>
          )}
          <p className="f-scope">
            Service dates come from registrations and amendments. A name listed on a filing shows
            the filing date. Other committees and periods may have no officer information.
          </p>
          {!!data.coverage?.length && (
            <ul className="f-scope" aria-label="Records searched">
              {data.coverage.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          )}
          {current && (
            <div className="role-actions">
              {mode.active && data.total > 0 && (
                <KeepFindings
                  onSaved={mode.onSaved}
                  context={context}
                  sourceVersion={data.source_version}
                  allFilteredCount={data.total}
                  findings={picks.rows}
                />
              )}
            </div>
          )}
        </>
      )}
      <Link
        to={withFrom(
          hrefFor('campaign-money', {}, { directory: 'committees', investigation: 'connections' }),
          here,
        )}
      >
        Officer and vendor connections
      </Link>
    </section>
  );
}

export function OfficerRecords({ match }: { match: RouteMatch }) {
  const loc = useLocation();
  const b = returnTarget(loc.search) ?? {
    name: 'Committees and funds',
    to: hrefFor('campaign-money') + '?directory=committees',
  };
  const legacyConnection =
    loc.searchParams.get('investigation') === 'connections' && !match.params.id;
  useEffect(() => {
    if (!legacyConnection) return;
    const params = new URLSearchParams(loc.search);
    params.set('directory', 'committees');
    navigate(hrefFor('campaign-money') + '?' + params, { replace: true });
  }, [legacyConnection, loc.search]);
  const person = match.params.id ?? '';
  return (
    <main id="main" className="f-page f-directory-page officer-page">
      <div className="f-content">
        <BackLink name={b.name} to={b.to} />
        {!person && (
          <h1 className="f-page-title" tabIndex={-1}>
            Committee officers
          </h1>
        )}
        {person ? <RecordResults view="officers" person={person} /> : <OfficerDirectory />}
      </div>
    </main>
  );
}
export function CommitteeOfficers({ id, year }: { id: string; year: number | 'all' }) {
  const [revision, reload] = useState(0);
  return (
    <CommitteeOfficerPage
      id={id}
      year={year}
      revision={revision}
      onReload={() => reload((value) => value + 1)}
    />
  );
}

// The role API caps a page at 100. Resolve all pages from the same source
// before listing years so older appointments cannot silently disappear.
function CommitteeOfficerPage({
  id,
  year,
  previous,
  revision,
  onReload,
}: {
  id: string;
  year: number | 'all';
  previous?: Result;
  revision: number;
  onReload: () => void;
}) {
  const here = useLocation();
  const [address, setAddress] = useAddressState({ oy: '' });
  const path = apiPath(['finance', 'role-records'], {
    view: 'officers',
    grouped: true,
    committee: id,
    limit: 100,
    offset: previous?.findings.length,
  });
  const read = useRead<Result>(path, { revision });
  const page = read.dataPath === path ? read.data : null;
  const data =
    previous && page ? { ...page, findings: [...previous.findings, ...page.findings] } : page;
  const changed =
    page &&
    previous &&
    (page.source_version !== previous.source_version ||
      page.total !== previous.total ||
      !page.findings.length ||
      new Set(data?.findings.map((f) => f.id)).size !== data?.findings.length);
  if (data && !changed && data.findings.length && data.findings.length < data.total) {
    return (
      <CommitteeOfficerPage
        id={id}
        year={year}
        previous={data}
        revision={revision}
        onReload={onReload}
      />
    );
  }
  const held = (data?.findings ?? []).map((f) => {
    const start = Number(String(f.fields.supported_start || '').slice(0, 4));
    const end = Number(String(f.fields.supported_end || '').slice(0, 4)) || start;
    const printedYear = String(f.fields.period || '').match(/\b(?:19|20)\d{2}\b/g) ?? [];
    const observation =
      Number(f.fields.listing_year) ||
      Number(String(f.fields.observation_date || '').slice(0, 4)) ||
      (printedYear.length === 1 ? Number(printedYear[0]) : 0);
    const years = start
      ? Array.from({ length: Math.max(1, end - start + 1) }, (_, i) => start + i)
      : observation
        ? [observation]
        : [];
    return { f, years, dated: !!start };
  });
  const years = [
    ...new Set(held.flatMap((o) => o.years).concat(year === 'all' ? [] : [year])),
  ].sort((a, b) => b - a);
  const requested = Number(address.oy);
  // The committee page's year stays selected even when no officer is held for it,
  // so its Chair and Treasurer read "Unavailable for this period" rather than
  // silently showing another year.
  const active = address.oy === 'all' ? 'all' : years.includes(requested) ? requested : year;
  const scoped = active === 'all' ? held : held.filter((o) => o.years.includes(active));
  return (
    <section className="committee-officers">
      <h2 className="f-section-title">Officers</h2>
      {read.failed || read.notFound || changed || (data && data.findings.length !== data.total) ? (
        <p role="alert">
          Couldn’t load officers <button onClick={onReload}>Try again</button>
        </p>
      ) : !data ? (
        <p role="status">Loading officers…</p>
      ) : (
        <>
          <div className="acct-controls">
            <label>
              Officer year
              <select
                value={active}
                onChange={(e) => setAddress({ oy: e.target.value }, { replace: false })}
              >
                <option value="all">All years</option>
                {years.map((y) => (
                  <option key={y}>{y}</option>
                ))}
              </select>
            </label>
          </div>
          {/* Chair and Treasurer always show for the chosen year, from the same
              records the officer directory lists; a role with no record says so. */}
          {[
            'Chair',
            'Treasurer',
            ...(scoped.some((o) => o.f.fields.role === 'Deputy treasurer')
              ? ['Deputy treasurer']
              : []),
          ].map((role) => {
            const records = scoped.filter((o) => o.f.fields.role === role);
            const dated = records.filter((o) => o.dated);
            return (
              <section key={role} aria-label={role}>
                <h3>{role}</h3>
                {!records.length && <p>Unavailable for this period</p>}
                {active !== 'all' && new Set(dated.map((o) => o.f.fields.person_id)).size > 1 && (
                  <p>
                    {role} changed during {active}
                  </p>
                )}
                {!!records.length && (
                  <ul>
                    {records.map(({ f }) => (
                      <li key={f.id}>
                        {f.fields.identity_confirmed ? (
                          <Link
                            to={withFrom(
                              hrefFor('officer', {
                                id: String(f.fields.person_id),
                              }),
                              here.pathname + here.search,
                            )}
                          >
                            {f.title}
                          </Link>
                        ) : (
                          <>
                            {f.title} <small>Identity unconfirmed</small>
                          </>
                        )}
                        <OfficerEvidence finding={f} />
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            );
          })}
        </>
      )}
    </section>
  );
}
export function CommitteeTransfers({ id, year }: { id: string; year: number | 'all' }) {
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
