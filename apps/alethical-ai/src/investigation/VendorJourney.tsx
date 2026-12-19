import { useReportPicks, useReportSelection } from '../workspace/useReportSelection';
import { useResearchList } from './useResearchList';
import { PreviousSearch } from './accountControls';
import { useState } from 'react';
import { apiPath, useRead } from '../api/read';
import { KeepFindings } from '../workspace/actions';
import { FollowControl } from '../following/FollowControl';
import { Link, useLocation } from '../router';
import { withFrom } from '../returnContext';
import { hrefFor } from '../routes';
import { publicCopyHref } from '../sourceLinks';
import { useLiveSearch } from '../search/useLiveSearch';
import { useAddressState } from '../ui/addressState';
import { formatMoney, formatDay } from '../ui/money';
import { ApprovedPurchases } from './ApprovedPurchases';
import { VerifyMediaBuy } from './Advertising';
import { ResearchFilterPanel } from './ResearchFilterPanel';
import { VendorRanking } from './VendorRanking';
import { vendorView } from './vendorLinks';
import './vendors.css';

type Controls = { years: number[]; services: { key: string; label: string }[] };
type Payment = {
  number: number;
  year?: number;
  payer: string | null;
  registration: string | null;
  payee: string | null;
  date: string | null;
  amount: string | null;
  unpaid_amount: string | null;
  purpose: string | null;
  locator: string;
  source: string | null;
  reported_service: string | null;
  service_basis: string;
};
type Payer = {
  payer: string | null;
  registration: string | null;
  records: number;
  amount: string | null;
};
type RecordPage<T> = {
  state: string;
  rows: T[];
  research_version?: string | null;
  amount: string | null;
  year: number | null;
  records: number | null;
  version: string;
  source: string | null;
  has_more: boolean;
};
type Settings = {
  vendor?: string;
  category?: string;
  service?: string;
  payer?: string;
  year?: number;
  house?: string;
  q?: string;
  payment_type?: string;
  all_years?: string;
};
type Cites = {
  retrieved_at?: string | null;
  locator: string;
  source_url: string | null;
  approved_copy_url?: string | null;
  pdf_page?: number;
  source: string;
};
type Comparison = {
  state: string;
  alternatives: { name: string; amount: string | null; records: number }[];
  verified: {
    name: string;
    records: number;
    amount: string | null;
    evidence: {
      name: string;
      basis: string;
      source: string | null;
      locator: string | null;
    }[];
  }[];
};
type Finding = {
  id: string;
  title: string;
  fields: Record<string, string>;
  citations: Cites[];
  qualifications: string[];
};
const shownMoney = (value: string | null) => formatMoney(value) ?? 'Amount unavailable';

function VendorRows({
  settings,
  group,
  heading,
}: {
  settings: Settings;
  group: 'payers' | 'records';
  heading: string;
}) {
  const loc = useLocation(),
    here = loc.pathname + loc.search;
  const [address, setAddress] = useAddressState({ vp: '', vversion: '', pg: '', pversion: '' });
  const page = {
    offset: Number(group === 'records' ? address.vp : address.pg) || 0,
    version: group === 'records' ? address.vversion : address.pversion,
  };
  const go = (p: { offset: number; version: string }) =>
    setAddress(
      group === 'records'
        ? { vp: String(p.offset), vversion: p.version }
        : { pg: String(p.offset), pversion: p.version },
    );
  const read = useRead<RecordPage<Payment | Payer>>(
    apiPath(['finance', 'investigations', 'vendor-payments'], {
      ...settings,
      group,
      limit: 25,
      ...page,
    }),
    {
      sharePending: true,
      acceptData: (data) =>
        Array.isArray(data?.rows) &&
        (settings.all_years ? data.year === null : !settings.year || data.year === settings.year),
    },
  );
  const d = read.data;
  const key = JSON.stringify([group, settings, d?.research_version]);
  const picks = useReportPicks(key);
  const selected = picks.rows;
  const mode = useReportSelection(key, () => picks.replace([]), 'vendor-' + group);
  function selectRow(row: Payment, checked: boolean) {
    picks.toggle(
      {
        id: 'vendors:payments:' + row.number,
        title: [row.payer, row.payee, shownMoney(row.amount)].filter(Boolean).join(' · '),
      },
      checked,
    );
  }
  return (
    <section className="inv-card vj-panel" aria-label={heading}>
      <h2>{heading}</h2>
      {read.loading && <p role="status">Loading filed payments…</p>}
      {(read.failed || read.notFound) && (
        <p role="alert">
          Couldn’t load filed payments{' '}
          <button onClick={() => (read.changed ? go({ offset: 0, version: '' }) : read.retry())}>
            {read.changed ? 'Reload current filings' : 'Try again'}
          </button>
        </p>
      )}
      {d && (
        <>
          {d.state === 'unavailable' ? (
            <p>No expenditure file held for this year</p>
          ) : d.state === 'not_reported' ? (
            <p>
              No matching filed payments {d.year ? 'for ' + d.year : 'in all held filing years'}
            </p>
          ) : (
            <>
              <p className="vj-amount">
                <strong>{shownMoney(d.amount)}</strong> · {d.records?.toLocaleString()} filed
                payments {d.year ? 'in ' + d.year : 'in all held filing years'}
              </p>
              {d.research_version && d.rows.some((r) => 'number' in r) && mode.control}
              <ul className="vj-rows">
                {d.rows.map((r, i) =>
                  'number' in r ? (
                    <li key={r.number}>
                      {d.research_version && mode.active && (
                        <label className="vj-select">
                          <input
                            data-report-choice={mode.choiceId}
                            type="checkbox"
                            aria-label={'Select ' + (r.payee || 'payment') + ' · ' + r.locator}
                            checked={selected.some((x) => x.id === 'vendors:payments:' + r.number)}
                            onChange={(e) => selectRow(r, e.target.checked)}
                          />{' '}
                          Select
                        </label>
                      )}
                      <div>
                        <b>
                          {r.payee ? (
                            <Link
                              to={vendorView(
                                {
                                  vendor: r.payee,
                                  year: d.year ?? undefined,
                                  all_years: settings.all_years,
                                  category: settings.category,
                                },
                                here,
                              )}
                            >
                              {r.payee}
                            </Link>
                          ) : (
                            'Payee not listed'
                          )}
                        </b>
                        <strong>{shownMoney(r.amount)}</strong>
                      </div>
                      <p>
                        {settings.all_years && r.year && 'Filing year ' + r.year + ' · '}
                        {r.payer || 'Payer unavailable'} · {formatDay(r.date) ?? 'Date unavailable'}
                      </p>
                      {r.purpose && <p>{r.purpose}</p>}
                      {Number(r.unpaid_amount) > 0 && (
                        <p>Unpaid amount · {shownMoney(r.unpaid_amount)}</p>
                      )}
                      {r.source && (
                        <details>
                          <summary aria-label={'View source for ' + (r.payee || 'payment')}>
                            View source
                          </summary>
                          <p>{r.locator}</p>
                          <a href={r.source}>View source file</a>
                        </details>
                      )}
                    </li>
                  ) : (
                    <li key={r.registration ?? i}>
                      <div>
                        <b>
                          {r.registration ? (
                            <Link
                              to={vendorView(
                                {
                                  ...settings,
                                  tab: 'payments',
                                  payer: r.registration,
                                  year: d.year ?? undefined,
                                },
                                here,
                              )}
                            >
                              {r.payer ?? r.registration}
                            </Link>
                          ) : (
                            r.payer || 'Payer unavailable'
                          )}
                        </b>
                        <strong>{shownMoney(r.amount)}</strong>
                      </div>
                      <p>
                        {r.records} filed payments
                        {r.registration ? ' · #' + r.registration : ''}
                      </p>
                    </li>
                  ),
                )}
              </ul>
              {mode.active && selected.length > 0 && d.research_version && (
                <aside aria-label="Report actions">
                  <p>{selected.length} selected</p>
                  <KeepFindings
                    onSaved={mode.onSaved}
                    context={{
                      question: [heading, settings.vendor, d.year].filter(Boolean).join(' · '),
                      scope: {
                        kind: 'research',
                        topic: 'vendors',
                        tab: 'payments',
                        year: d.year,
                        payer: settings.payer ?? '',
                      },
                      position: here,
                      trail: [{ label: 'Vendors', path: '/research/vendors' }],
                    }}
                    sourceVersion={d.research_version}
                    findings={selected}
                  />
                </aside>
              )}
              <nav aria-label={heading + ' pages'} className="inv-controls">
                {page.offset > 0 && (
                  <button
                    onClick={() =>
                      go({
                        offset: Math.max(0, page.offset - 25),
                        version: d.version,
                      })
                    }
                  >
                    Previous
                  </button>
                )}
                {d.has_more && (
                  <button onClick={() => go({ offset: page.offset + 25, version: d.version })}>
                    Next
                  </button>
                )}
              </nav>
            </>
          )}
          {d.source && <a href={d.source}>View expenditure file</a>}
        </>
      )}
    </section>
  );
}

function Names({ name, year, all_years }: { name: string; year?: number; all_years?: string }) {
  const loc = useLocation(),
    here = loc.pathname + loc.search;
  const r = useRead<Comparison>(
    apiPath(['finance', 'investigations', 'vendor-names'], { q: name, year }),
    { sharePending: true },
  );
  const stem = name.replace(/,?\s+(?:incorporated|inc\.?|llc|ltd\.?|corp\.?)$/i, '').trim();
  // Broader text finds suggestions only. Approval and every total still use the exact spelling.
  const other = useRead<Comparison>(
    stem && stem !== name
      ? apiPath(['finance', 'investigations', 'vendor-names'], { q: stem, year })
      : null,
    { sharePending: true },
  );
  const parties = useRead<{
    all_years?: boolean;
    rows: { vendor: string }[];
    state: string;
    has_more: boolean;
  }>(
    apiPath(['finance', 'investigations', 'approved-spending'], {
      year,
      all_years,
      q: stem || name,
      limit: 25,
    }),
    { sharePending: true },
  );
  const alternatives = new Map(
    [...(r.data?.alternatives ?? []), ...(other.data?.alternatives ?? [])]
      .filter((x) => x.name !== name)
      .map((x) => [x.name, x]),
  );
  const wrongPartyYear = all_years && parties.data && !parties.data.all_years;
  const approvedNames = wrongPartyYear
    ? []
    : [...new Set(parties.data?.rows.map((x) => x.vendor).filter((x) => x !== name) ?? [])];
  return (
    <section className="inv-card vj-panel">
      <h2>Approved aliases</h2>
      {r.loading && <p role="status">Loading filed names…</p>}
      {r.failed && (
        <p role="alert">
          Couldn’t load names <button onClick={r.retry}>Try again</button>
        </p>
      )}
      {r.data && (
        <>
          {r.data.verified.length ? (
            r.data.verified.map((v) => (
              <div key={v.name}>
                <b>{v.name}</b>
                {v.evidence.map((e, i) => (
                  <p key={i}>
                    {e.name} · {e.basis}{' '}
                    {e.source && <a href={e.source}>{e.locator || 'View evidence'}</a>}
                  </p>
                ))}
              </div>
            ))
          ) : (
            <p>
              {r.data.state === 'unavailable'
                ? 'Name evidence unavailable'
                : 'None approved for these records'}
            </p>
          )}
          <h2>Similar payee names</h2>
          {alternatives.size ? (
            <ul>
              {[...alternatives.values()].map((v) => (
                <li key={v.name}>
                  <Link to={vendorView({ vendor: v.name, year, all_years }, here)}>{v.name}</Link> ·{' '}
                  {v.records} expenditure records
                </li>
              ))}
            </ul>
          ) : (
            <p>No similar payee names found in the expenditure file</p>
          )}
          {approvedNames.length > 0 && (
            <ul>
              {approvedNames.map((otherName) => (
                <li key={otherName}>
                  <Link to={vendorView({ vendor: otherName, year, all_years }, here)}>
                    {otherName}
                  </Link>{' '}
                  · Approved spending for candidates
                </li>
              ))}
            </ul>
          )}
          {(parties.failed || wrongPartyYear) && (
            <p role="alert">
              Couldn’t load names from party filings{' '}
              <button onClick={parties.retry}>Try again</button>
            </p>
          )}
          {other.failed && (
            <p role="alert">
              Couldn’t load similar spellings <button onClick={other.retry}>Try again</button>
            </p>
          )}
        </>
      )}
      <Link to={withFrom(hrefFor('vendor-names', {}, { q: name, year: year?.toString() }), here)}>
        Compare vendor names
      </Link>
    </section>
  );
}

function VendorRelationships({ name, year }: { name: string; year?: number }) {
  const r = useRead<{ findings: Finding[] }>(
    apiPath(['finance', 'role-records'], {
      view: 'connections',
      relation: 'other',
      during: false,
      q: name,
      year,
    }),
    { sharePending: true },
  );
  const rows = r.data?.findings.filter((f) => f.fields.company === name) ?? [];
  return (
    <section className="inv-card vj-panel">
      <h2>Vendor relationships</h2>
      {r.loading && <p role="status">Loading relationship records…</p>}
      {r.failed && (
        <p role="alert">
          Couldn’t load relationship records <button onClick={r.retry}>Try again</button>
        </p>
      )}
      {r.data && (
        <dl className="vj-relations">
          {['Ownership', 'Leadership', 'Related companies', 'Officer roles'].map((group) => (
            <div key={group}>
              <dt>{group}</dt>
              <dd>
                {rows.length && group === 'Leadership'
                  ? rows
                      .filter((f) => f.fields.relationship === 'Company leadership')
                      .map((f) => (
                        <div key={f.id}>
                          <b>{f.fields.officer}</b>
                          <p>{f.fields.company_role}</p>
                          {f.citations
                            .filter((c) => c.source === f.fields.company)
                            .map((c, i) => (
                              <p key={i}>
                                <a
                                  href={
                                    publicCopyHref(c.approved_copy_url, c.pdf_page) ??
                                    c.source_url ??
                                    undefined
                                  }
                                >
                                  {c.source} · {c.locator}
                                </a>
                                {c.retrieved_at && <> · As of {formatDay(c.retrieved_at)}</>}
                              </p>
                            ))}
                        </div>
                      ))
                  : 'No supporting record held'}
              </dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}

function VendorProfile({ settings }: { settings: Settings & { vendor: string } }) {
  const loc = useLocation(),
    here = loc.pathname + loc.search;
  const [mentions, setMentions] = useAddressState({ mentions: '' });
  return (
    <div className="vj">
      <header>
        <h2>{settings.vendor}</h2>
        <p>
          Payee name as filed
          {settings.all_years ? ' · All years' : settings.year ? ' · ' + settings.year : ''}
        </p>
        <FollowControl
          role="vendor"
          subjectKind="spelling"
          subjectKey={settings.vendor}
          label={settings.vendor}
        />
      </header>
      <VendorRows settings={settings} group="records" heading="Expenditure file" />
      <ApprovedPurchases
        year={settings.year}
        allYears={Boolean(settings.all_years)}
        vendor={settings.vendor}
        payer={settings.payer}
      />
      <VendorRows settings={settings} group="payers" heading="Committees that paid this vendor" />
      <Names name={settings.vendor} year={settings.year} all_years={settings.all_years} />
      <section className="inv-card vj-panel">
        <h2>Mentions in payment descriptions</h2>
        <label>
          <input
            type="checkbox"
            checked={mentions.mentions === 'yes'}
            onChange={(e) => setMentions({ mentions: e.target.checked ? 'yes' : '' })}
          />{' '}
          Show mentions in payment descriptions
        </label>
        {mentions.mentions === 'yes' && (
          <VendorMentions
            name={settings.vendor}
            year={settings.year}
            all_years={settings.all_years}
          />
        )}
      </section>
      <VendorRelationships name={settings.vendor} year={settings.year} />
      {settings.year === 2026 &&
        ['Strategic Media Services Inc', 'Four Lions Media'].includes(settings.vendor) && (
          <Link
            className="vj-next"
            to={vendorView(
              {
                vendor: settings.vendor,
                year: settings.year,
                verify:
                  settings.vendor === 'Strategic Media Services Inc' ? 'kstp-511377' : 'vendor',
              },
              here,
            )}
          >
            Verify media buy
          </Link>
        )}
    </div>
  );
}

function VendorMentions({
  name,
  year,
  all_years,
}: {
  name: string;
  year?: number;
  all_years?: string;
}) {
  const [page, go] = useState({ offset: 0, version: '' });
  const r = useRead<RecordPage<Payment>>(
    apiPath(['finance', 'media-buys', 'vendor-mentions'], {
      vendor: name,
      year,
      all_years,
      ...page,
    }),
    { sharePending: true },
  );
  const wrongYear = all_years && r.data && r.data.year !== null;
  return (
    <>
      {r.loading && <p role="status">Loading mentions…</p>}
      {(r.failed || wrongYear) && (
        <p role="alert">
          Couldn’t load mentions <button onClick={r.retry}>Try again</button>
        </p>
      )}
      {!wrongYear &&
        r.data &&
        (r.data.state === 'unavailable' ? (
          <p>No file held for this year</p>
        ) : (
          <>
            <p>
              {r.data.records} mentions in {r.data.year ?? 'all years'}. These payments name another
              payee.
            </p>
            <ul>
              {r.data.rows.map((row) => (
                <li key={row.number}>
                  <b>{row.payee}</b> · {formatDay(row.date)} · {shownMoney(row.amount)}
                  <p>{row.purpose}</p>
                  {row.source && <a href={row.source}>{row.locator}</a>}
                </li>
              ))}
            </ul>
            <nav className="inv-controls" aria-label="Mention pages">
              {page.offset > 0 && (
                <button onClick={() => go({ offset: page.offset - 25, version: r.data!.version })}>
                  Previous
                </button>
              )}
              {r.data.has_more && (
                <button onClick={() => go({ offset: page.offset + 25, version: r.data!.version })}>
                  Next
                </button>
              )}
            </nav>
          </>
        ))}
    </>
  );
}

export function VendorJourney({ tab }: { tab: string }) {
  const loc = useLocation(),
    here = loc.pathname + loc.search;
  const [s, setAddress] = useAddressState({
    vp: '',
    vversion: '',
    pg: '',
    pversion: '',
    vendor: '',
    category: 'expenditures',
    year: '',
    rankYear: '',
    q: '',
    rankQ: '',
    payer: '',
    service: '',
    house: '',
    verify: '',
    legacy: '',
    view: '',
    all_years: '',
    afil: '',
    apage: '',
    aversion: '',
    asort: '',
    paymentType: '',
  });
  const set = (patch: Partial<typeof s>) =>
    setAddress({ ...patch, vp: '', vversion: '', pg: '', pversion: '' });
  const [typed, type, apply] = useLiveSearch(s.q, here, (q) => set({ q }));
  const controls = useRead<Controls>(
    apiPath(['finance', 'investigations', 'vendor-services'], {
      category: s.category,
    }),
    { sharePending: true },
  );
  const exactRows = tab === 'payments' && s.view === 'rows' && Boolean(s.vendor);
  const allYears = s.all_years === 'true' && !s.year && !s.rankYear;
  const chosenYear = Number(s.rankYear || s.year) || undefined;
  const year = allYears ? undefined : (chosenYear ?? controls.data?.years[0]),
    settings = {
      year,
      category: s.category,
      service: s.service || undefined,
      payer: s.payer || undefined,
      house: s.house || undefined,
      payment_type: s.paymentType || undefined,
      all_years: allYears ? 'true' : undefined,
    };
  const period = { year, all_years: settings.all_years };
  const questionPeriod = allYears
    ? 'across all years'
    : year
      ? 'in ' + year
      : 'in the latest filing year';
  const resetFiling = { afil: '', apage: '', aversion: '', asort: '' };
  if (s.verify) return <VerifyMediaBuy caseKey={s.verify} vendor={s.vendor} year={year} />;
  if (s.vendor && !exactRows && !(tab === 'payments' && s.payer))
    return (
      <VendorProfile
        key={JSON.stringify([s.vendor, settings])}
        settings={{ ...settings, vendor: s.vendor }}
      />
    );
  const rank = tab === 'who-received-the-money' || Boolean(s.legacy || s.rankQ || s.rankYear);
  const service = controls.data?.services.find((x) => x.key === s.service)?.label;
  if (rank)
    return (
      <div className="vj">
        {service && (
          <h2>
            {service} vendors
            {settings.house === 'true' ? ' paid by House campaigns' : ''}
          </h2>
        )}
        <VendorRanking />
      </div>
    );
  const list =
    tab === 'payments' || tab === 'paying-committees' || tab === 'vendor-spending-by-committee';
  // The payments API resolves its latest filing year itself. A filter-options
  // response must never restart the same list with that year made explicit.
  const paymentSettings = { ...settings, year: chosenYear, q: s.q, vendor: s.vendor || undefined };
  return (
    <div className={list ? 'vj' : 'vj vj-overview'}>
      <form
        className="vj-search inv-controls"
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          apply();
        }}
      >
        <label>
          {list
            ? tab === 'paying-committees'
              ? 'Search paying committees'
              : 'Search payments'
            : 'What would you like to know about campaign vendors?'}
          <input
            type="search"
            maxLength={200}
            value={typed}
            onChange={(e) => type(e.target.value)}
          />
        </label>
        <ResearchFilterPanel
          clear={() =>
            set({ ...resetFiling, year: '', rankYear: '', service: '', house: '', all_years: '' })
          }
        >
          <div>
            <label>
              Filing year
              <select
                value={allYears ? '' : (year ?? 'latest')}
                onChange={(e) =>
                  set({
                    ...resetFiling,
                    year: e.target.value,
                    rankYear: '',
                    all_years: !e.target.value ? 'true' : '',
                  })
                }
              >
                <option value="">All years</option>
                {!allYears && !year && <option value="latest">Latest available</option>}
                {year && !controls.data?.years.includes(year) && <option>{year}</option>}
                {controls.data?.years.map((y) => (
                  <option key={y}>{y}</option>
                ))}
              </select>
            </label>
            <label>
              Service
              <select value={s.service} onChange={(e) => set({ service: e.target.value })}>
                <option value="">All services</option>
                {controls.data?.services.map((x) => (
                  <option key={x.key} value={x.key}>
                    {x.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </ResearchFilterPanel>
        <button className="f-btn">Search</button>
      </form>
      {!list && s.q && <VendorSearchNames q={s.q} settings={settings} />}
      {!list && (
        <div className="vj-services" role="group" aria-label="Filter questions by vendor service">
          <h2>Filter questions by vendor service</h2>
          {(controls.data?.services ?? [])
            .filter((x) => x.key === 'advertising' || x.key === 'printing')
            .map((x) => (
              <button
                type="button"
                key={x.key}
                aria-pressed={s.service === x.key}
                onClick={() => set({ service: s.service === x.key ? '' : x.key })}
              >
                {x.label}
              </button>
            ))}
        </div>
      )}
      {controls.failed && (
        <p role="alert">
          Couldn’t load vendor filters <button onClick={controls.retry}>Try again</button>
        </p>
      )}
      {list ? (
        <VendorRows
          key={JSON.stringify([paymentSettings, tab])}
          group={tab === 'payments' ? 'records' : 'payers'}
          heading={
            tab === 'payments'
              ? exactRows
                ? 'Payments to ' + s.vendor
                : 'Payments'
              : 'Paying committees'
          }
          settings={paymentSettings}
        />
      ) : (
        <>
          <section className="vj-suggested">
            <h2>{service ? service + ' questions' : 'Suggested questions'}</h2>
            <ul className="vj-questions">
              {(!s.service || s.service === 'advertising') && (
                <>
                  <li>
                    <Link
                      to={vendorView(
                        {
                          tab: 'who-received-the-money',
                          service: 'advertising',
                          ...period,
                        },
                        here,
                      )}
                    >
                      Which advertising vendors received the most money {questionPeriod}?
                    </Link>
                  </li>
                  <li>
                    <Link
                      to={vendorView({ vendor: 'Strategic Media Services Inc', ...period }, here)}
                    >
                      Which committees paid Strategic Media Services {questionPeriod}?
                    </Link>
                  </li>
                </>
              )}
              {(!s.service || s.service === 'printing') && (
                <li>
                  <Link
                    to={vendorView(
                      {
                        tab: 'who-received-the-money',
                        service: 'printing',
                        house: 'true',
                        ...period,
                      },
                      here,
                    )}
                  >
                    Which printers did Minnesota House campaigns pay {questionPeriod}?
                  </Link>
                </li>
              )}
              {s.service && (
                <li>
                  <Link
                    to={vendorView(
                      { tab: 'who-received-the-money', service: s.service, ...period },
                      here,
                    )}
                  >
                    Show vendors for this service
                  </Link>
                </li>
              )}
              <li>
                <Link to={vendorView({ tab: 'paying-committees', ...period }, here)}>
                  Which vendors did one committee pay, and for what?
                </Link>
              </li>
            </ul>
          </section>
        </>
      )}
    </div>
  );
}

function VendorSearchNames({ q, settings }: { q: string; settings: Settings }) {
  const loc = useLocation(),
    here = loc.pathname + loc.search;
  const r = useResearchList<{
    year: number | null;
    rows: { name: string | null; amount: string | null; records: number }[];
    has_more: boolean;
  }>(
    apiPath(['finance', 'investigations', 'vendor-ranking'], {
      ...settings,
      q,
      limit: 10,
    }),
  );
  const approved = useResearchList<{
    year: number | null;
    all_years?: boolean;
    rows: { vendor: string; page: number; source: string }[];
    has_more: boolean;
    state: string;
  }>(
    !settings.house && !settings.service
      ? apiPath(['finance', 'investigations', 'approved-spending'], {
          q,
          year: settings.year,
          all_years: settings.all_years,
          payer: settings.payer,
          limit: 25,
        })
      : null,
  );
  const wrongYear = settings.all_years && r.data && r.data.year !== null;
  const wrongApprovedYear = settings.all_years && approved.data && !approved.data.all_years;
  const names = wrongApprovedYear
    ? []
    : [...new Set(approved.data?.rows.map((x) => x.vendor) ?? [])];
  const samePrevious = r.retainedQuery !== null && r.retainedQuery === approved.retainedQuery;
  const updating = r.retainedQuery !== null || approved.retainedQuery !== null;
  return (
    <section className="inv-card vj-panel">
      <h2>{updating ? 'Vendor search results' : 'Vendors matching “' + q + '”'}</h2>
      {samePrevious && <PreviousSearch query={r.retainedQuery} />}
      {r.loading && <p role="status">Loading payees…</p>}
      {(r.failed || wrongYear) && (
        <p role="alert">
          Couldn’t load payees <button onClick={r.retry}>Try again</button>
        </p>
      )}
      {!samePrevious && <PreviousSearch query={r.retainedQuery} />}
      {!wrongYear && r.data && (
        <div inert={r.retainedQuery !== null} aria-hidden={r.retainedQuery !== null || undefined}>
          {updating && r.retainedQuery === null && <p>Vendors matching “{q}”</p>}
          <ul className="vj-rows">
            {r.data.rows
              .filter((x) => x.name)
              .map((x) => (
                <li key={x.name}>
                  <Link to={vendorView({ ...settings, vendor: x.name! }, here)}>{x.name}</Link> ·{' '}
                  {shownMoney(x.amount)}
                </li>
              ))}
          </ul>
          {!r.data.rows.length && (
            <p>No vendors match. Remove a filter or change the words to widen the search.</p>
          )}
          {r.data.has_more && (
            <Link to={vendorView({ ...settings, tab: 'who-received-the-money', rankQ: q }, here)}>
              Show all matching vendors
            </Link>
          )}
        </div>
      )}
      {(approved.failed || wrongApprovedYear) && (
        <p role="alert">
          Couldn’t load approved spending <button onClick={approved.retry}>Try again</button>
        </p>
      )}
      {!samePrevious && <PreviousSearch query={approved.retainedQuery} />}
      {names.length > 0 && (
        <div
          inert={approved.retainedQuery !== null}
          aria-hidden={approved.retainedQuery !== null || undefined}
        >
          <h3>Approved spending for candidates</h3>
          {updating && approved.retainedQuery === null && <p>Vendors matching “{q}”</p>}
          <ul className="vj-rows">
            {names.map((name) => (
              <li key={name}>
                <Link
                  to={vendorView(
                    { vendor: name, year: settings.year, all_years: settings.all_years },
                    here,
                  )}
                >
                  {name}
                </Link>
              </li>
            ))}
          </ul>
          {approved.data?.has_more && <p>Names from the first 25 matching party purchases</p>}
        </div>
      )}
    </section>
  );
}
