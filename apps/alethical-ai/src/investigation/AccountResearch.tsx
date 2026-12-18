import type { ReactNode } from 'react';
import { accounts } from './researchSections';
import { DirectorySaveSearch } from '../workspace/SaveSearch';
import { useResearchList } from './useResearchList';
import { useAreaSearch } from './ResearchAreaHeader';
import { hrefFor } from '../routes';
import { useAccountSelection } from './AccountSelection';
import { useLocation } from '../router';
import { returnTarget } from '../returnContext';
import { BackLink, WithArrow, SourcesAndUpdates } from '../ui/parts';
import { Tabs } from '../ui/controls';
import { useAddressState } from '../ui/addressState';
import { apiPath } from '../api/read';
import {
  RecordLink,
  FiledSource,
  DataGrid,
  SearchNames,
  PageButtons,
  usd,
  day,
  ReadStatus,
  committeePage,
  PreviousSearch,
} from './accountControls';
import { SectionFollowing } from '../following/SectionFollowing';
import { ResearchFilterPanel } from './ResearchFilterPanel';
import { PcrRecords } from './PcrRecords';
import { ApprovedPurchases } from './ApprovedPurchases';
import { AccountFlows } from './AccountFlows';
import './investigation.css';
import './researchTopic.css';

const refunds = [
  ['overview', 'Overview'],
  ['candidate-committees', 'Candidate committees'],
  ['party-units', 'Party units'],
  ['reported-contributions', 'Reported contributions'],
  ['trends', 'Trends'],
  ['sources-and-coverage', 'Sources and coverage'],
];
const incoming: Record<string, string> = {
  individuals: 'Individuals',
  lobbyists: 'Lobbyists',
  pacs: 'PACs',
  candidate: 'Candidate committees',
  party: 'Party units',
  other: 'Other contributors',
};
const outgoing: Record<string, string> = {
  purchases: 'Payments for goods or services',
  'contributions-and-refunds': 'Contributions and refunds',
  independent: 'Independent expenditures',
  approved: 'Approved spending for candidates',
};
const subs: Record<string, string> = {
  PC: 'General purpose political committee',
  PF: 'General purpose political fund',
  IEC: 'Independent expenditure political committee',
  IEF: 'Independent expenditure political fund',
  BC: 'Ballot question political committee',
  BF: 'Ballot question political fund',
};
type Measure = { records: number; amount: string | null; missing: number };
type AR = {
  source_version?: string;
  report_version?: string;
  rows: {
    key?: number;
    name?: string;
    registration?: string;
    kind: string;
    subtype?: string;
    status: string;
    filings: number;
    date?: string;
    payer?: string;
    payer_id?: string;
    payee?: string;
    payee_id?: string;
    purpose?: string;
    in_kind?: string;
    amount?: string;
    source: string;
    beneficiary?: string;
    beneficiary_id?: string;
  }[];
  year: number;
  total: number | null;
  more: boolean;
  accounts?: Record<string, number | null>;
  metrics?: Record<string, Measure>;
  sources?: { name: string; url: string }[];
  groups?: ({ key: string } & Measure)[];
  measure?: Measure;
};
const currentYear = new Date().getFullYear();
function link(tab: string, year: number, kind = '', view = '', q = '') {
  return hrefFor(
    'research-topic',
    { topic: 'campaign-finance' },
    { tab, year: String(year), kind, view, q },
  );
}
const roleLink = (name?: string, role = 'payee', year?: number) =>
  name
    ? hrefFor(
        'payments-under-name',
        { query: name },
        { role, year: year ? String(year) : undefined },
      )
    : undefined;

const availableYears = Array.from({ length: currentYear - 2003 }, (_, i) => currentYear - i);
const yearsPerPage = 3;

function useAccountView(pcr: boolean) {
  const [a, set] = useAddressState({
    tab: 'overview',
    year: '',
    through: '',
    pageYear: '',
    apage: '',
    aversion: '',
    afil: '',
    asort: '',
    select: '',
    q: '',
    kind: '',
    view: '',
    account_type: '',
    subtype: '',
    sort: '',
    offset: '',
    version: '',
    st: '',
    camp: '',
    filer: '',
  });
  const tabRaw =
    a.view === 'out-of-state'
      ? 'contributions'
      : a.tab === 'committees-and-pacs' || a.tab === 'filings'
        ? {
            candidate_committee: 'candidate-committees',
            party_unit: 'party-units',
            political_committee_or_fund: 'pacs',
          }[a.account_type] || 'pacs'
        : a.tab === 'participating-committees'
          ? 'candidate-committees'
          : a.tab;
  const tabs = pcr ? refunds : accounts;
  const tab = tabs.some((t) => t[0] === tabRaw) ? tabRaw : 'overview';
  const defaultYear = pcr && tab === 'party-units' ? currentYear - 1 : currentYear;

  const all = a.view === 'all-accounts' && tab === 'overview';
  const isDirectory = all || ['pacs', 'candidate-committees', 'party-units'].includes(tab);
  const kind = a.kind || (tab === 'expenditures' ? 'purchases' : '');
  const contributionRows = tab === 'contributions' && Boolean(kind || a.q.trim());
  const flows =
    tab === 'contributions' &&
    (kind === 'between' || a.view === 'out-of-state' || kind === 'out-of-state');
  const approved = tab === 'expenditures' && kind === 'approved';
  const sort = a.sort || (pcr && tab !== 'reported-contributions' ? 'amount' : 'newest');
  const noFilter = pcr && ['overview', 'sources-and-coverage', 'trends'].includes(tab);
  return {
    a,
    set,
    pcr,
    tab,
    tabs,
    defaultYear,
    all,
    isDirectory,
    kind,
    contributionRows,
    flows,
    approved,
    sort,
    noFilter,
  };
}
type View = ReturnType<typeof useAccountView>;

function AccountResearch({ pcr }: { pcr: boolean }) {
  const loc = useLocation();
  const back = returnTarget(loc.search);
  const view = useAccountView(pcr);
  const {
    a,
    set,
    tab,
    tabs,
    defaultYear,
    all,
    isDirectory,
    kind,
    contributionRows,
    flows,
    approved,
    sort,
    noFilter,
  } = view;
  const allYears = !noFilter && a.year === 'all';
  const year = Number(a.year) || defaultYear;
  const start = Math.max(0, availableYears.indexOf(Number(a.through)));
  const page = availableYears.slice(start, start + yearsPerPage);
  const resetPage = {
    offset: '',
    version: '',
    pageYear: '',
    select: '',
    apage: '',
    aversion: '',
    afil: '',
    asort: a.asort === 'amount' ? 'amount' : '',
  };
  function changeYears(index: number) {
    set({ ...resetPage, through: index ? String(availableYears[index]) : '' }, { replace: false });
  }
  const clear = {
    ...resetPage,
    through: '',
    q: '',
    kind: '',
    view: '',
    account_type: '',
    subtype: '',
    st: '',
    camp: '',
    filer: '',
    sort: '',
  };
  const areaSearch = useAreaSearch(a.q, tab);
  const changeTab = (t: string) =>
    set({ ...clear, q: areaSearch.query(), tab: t }, { replace: false });
  const category = (k: string) =>
    set({ ...clear, q: areaSearch.query(), tab, kind: k }, { replace: false });
  const filters: { label: string; remove: Partial<typeof a> }[] = [];
  const yearLabel = pcr ? 'Program year' : 'Filing year';
  if (allYears) filters.push({ label: 'All years', remove: { year: '', through: '' } });
  else if (!noFilter && year !== defaultYear)
    filters.push({ label: yearLabel + ' ' + year, remove: { year: '' } });
  if (all && a.account_type) {
    const name = accounts.find(([key]) => key === a.account_type)?.[1] ?? a.account_type;
    filters.push({ label: 'Account type: ' + name, remove: { account_type: '', subtype: '' } });
  }
  if (a.subtype && (tab === 'pacs' || (all && a.account_type === 'pacs')))
    filters.push({
      label: 'Committee or fund type: ' + (subs[a.subtype] ?? a.subtype),
      remove: { subtype: '' },
    });
  if (!pcr && (tab === 'contributions' || tab === 'expenditures')) {
    const value = a.view === 'out-of-state' ? a.view : kind;
    const names: Record<string, string> =
      tab === 'contributions'
        ? {
            ...incoming,
            all: 'All itemized contributions',
            between: 'Between committees',
            'out-of-state': 'Out-of-state campaigns',
          }
        : { ...outgoing, 'all-expenses': 'Expenditure file' };
    if (value && value !== (tab === 'expenditures' ? 'purchases' : ''))
      filters.push({
        label: names[value] ?? value,
        remove: { tab, kind: '', view: '', st: '', camp: '', filer: '' },
      });
  }
  function removeFilters(selected: typeof filters) {
    const changes: Partial<typeof a> = { q: areaSearch.query(), ...resetPage };
    for (const filter of selected) Object.assign(changes, filter.remove);
    set(changes);
  }
  const saveSearch = (
    <DirectorySaveSearch
      title={[pcr ? 'PCR program' : 'Campaign finance', tabs.find(([key]) => key === tab)?.[1]]
        .filter(Boolean)
        .join(' · ')}
      eligible={!!(a.q.trim() || filters.length || a.sort || a.st || a.camp || a.filer)}
      defaults={{ year: allYears ? 'all' : String(year) }}
    />
  );
  return (
    <main id="main" className="f-page inv-research-topic" onInputCapture={areaSearch.capture}>
      <div className="inv-content">
        <BackLink to={back?.to ?? '/home'} name={back?.name ?? 'Dashboard'} />
        <header className="inv-topic-heading">
          <h1>{pcr ? 'PCR program' : 'Campaign finance'}</h1>
          <p>
            {pcr
              ? 'Participation, reported contributions and published refund summaries'
              : 'Registered committees, funds and party units; their official report figures and itemized payments'}
          </p>
        </header>
        <Tabs
          manualActivation
          label={pcr ? 'PCR program' : 'Campaign finance'}
          value={tab}
          tabs={tabs.map(([value, label]) => ({ value, label }))}
          onChange={changeTab}
        />
        {!noFilter && (
          <>
            {!allYears && year === defaultYear && (
              <p className="acct-scope">
                {yearLabel} {year}
              </p>
            )}
            <div className="acct-controls">
              {(tab !== 'overview' || all) && !approved && (
                <SearchNames
                  label={
                    isDirectory
                      ? pcr
                        ? 'Search by committee'
                        : 'Search by name or registration number'
                      : pcr
                        ? 'Search by contributor or committee'
                        : tab === 'contributions'
                          ? 'Search by contributor or recipient'
                          : 'Search by payee or committee'
                  }
                  q={a.q}
                  apply={(q) => set({ ...resetPage, q, through: '' })}
                />
              )}
              <ResearchFilterPanel
                clear={filters.length ? () => removeFilters(filters) : undefined}
              >
                <label>
                  {pcr ? 'Program year' : 'Filing year'}
                  <select
                    value={allYears ? 'all' : year}
                    onChange={(e) => set({ ...resetPage, year: e.target.value, through: '' })}
                  >
                    <option value="all">All years</option>
                    {availableYears.map((y) => (
                      <option key={y}>{y}</option>
                    ))}
                  </select>
                </label>
                {!pcr && all && (
                  <label>
                    Account type
                    <select
                      value={a.account_type}
                      onChange={(e) =>
                        set({
                          ...resetPage,
                          through: '',
                          account_type: e.target.value,
                          subtype: '',
                        })
                      }
                    >
                      <option value="">All account types</option>
                      {accounts.slice(1, 4).map(([v, l]) => (
                        <option key={v} value={v}>
                          {l}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                {!pcr && (tab === 'pacs' || (all && a.account_type === 'pacs')) && (
                  <label>
                    Committee or fund type
                    <select
                      value={a.subtype}
                      onChange={(e) => set({ ...resetPage, through: '', subtype: e.target.value })}
                    >
                      <option value="">All types</option>
                      {Object.entries(subs).map(([v, l]) => (
                        <option key={v} value={v}>
                          {l}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                {tab === 'expenditures' && (
                  <label>
                    Spending
                    <select value={kind} onChange={(e) => category(e.target.value)}>
                      <option value="all-expenses">Expenditure file</option>
                      {Object.entries(outgoing).map(([k, n]) => (
                        <option key={k} value={k}>
                          {n}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                {!pcr && tab === 'contributions' && (
                  <label>
                    Who gave
                    <select
                      value={a.view === 'out-of-state' ? 'out-of-state' : kind}
                      onChange={(e) => category(e.target.value)}
                    >
                      <option value="">By who gave</option>
                      <option value="all">All itemized contributions</option>
                      {Object.entries(incoming).map(([value, name]) => (
                        <option key={value} value={value}>
                          {name}
                        </option>
                      ))}
                      <option value="between">Between committees</option>
                      <option value="out-of-state">Out-of-state campaigns</option>
                    </select>
                  </label>
                )}
              </ResearchFilterPanel>
              {tab !== 'overview' &&
                (!isDirectory || pcr) &&
                !approved &&
                !flows &&
                (pcr || kind || tab === 'contributions') && (
                  <label
                    className={
                      !pcr && tab === 'contributions' && !contributionRows
                        ? 'acct-sort-reserved'
                        : undefined
                    }
                  >
                    Sort by
                    <select
                      value={sort}
                      onChange={(e) => set({ ...resetPage, through: '', sort: e.target.value })}
                    >
                      {pcr && tab !== 'reported-contributions' ? (
                        <option value="name">Name A–Z</option>
                      ) : (
                        <option value="newest">Newest first</option>
                      )}
                      <option value="amount">Largest amount first</option>
                    </select>
                  </label>
                )}
            </div>
            {filters.length > 0 && (
              <div className="f-chips" role="group" aria-label="Applied filters">
                {filters.map((filter) => (
                  <button
                    type="button"
                    key={filter.label}
                    className="f-chip"
                    aria-label={'Remove ' + filter.label}
                    onClick={() => removeFilters([filter])}
                  >
                    {filter.label} <span aria-hidden="true">×</span>
                  </button>
                ))}
              </div>
            )}
          </>
        )}
        {(allYears || pcr || approved || flows) && saveSearch}
        {tab === 'contributions' && kind && (
          <button type="button" onClick={() => category('')}>
            Back to contributions by who gave
          </button>
        )}
        {approved ? (
          <ApprovedPurchases year={allYears ? undefined : year} allYears={allYears} />
        ) : allYears ? (
          <>
            <p className="acct-scope">
              All years · {page[0]}–{page[page.length - 1]} shown. Results grouped and sorted within
              each year.
            </p>
            <nav aria-label="Browse years" className="acct-nav">
              {start > 0 && (
                <button onClick={() => changeYears(Math.max(0, start - yearsPerPage))}>
                  Newer years
                </button>
              )}
              {start + yearsPerPage < availableYears.length && (
                <button onClick={() => changeYears(start + yearsPerPage)}>Earlier years</button>
              )}
            </nav>
            {page.map((y) => (
              <section className="acct-section" aria-label={yearLabel + ' ' + y} key={y}>
                <h2>
                  {yearLabel} {y}
                </h2>
                <AccountYear view={view} year={y} grouped />
              </section>
            ))}
            {!pcr && tab === 'overview' && !all && <SectionFollowing role="committee" />}
          </>
        ) : (
          <AccountYear view={view} year={year} saveSearch={saveSearch} />
        )}
      </div>
    </main>
  );
}
// Keep the original annual queries and source links. Only one visible year
// owns the page cursor so a later page never skips rows in the other years.
function AccountYear({
  view,
  year,
  grouped = false,
  saveSearch,
}: {
  view: View;
  year: number;
  grouped?: boolean;
  saveSearch?: ReactNode;
}) {
  const { a, set, pcr, tab, all, isDirectory, kind, contributionRows, flows, approved, sort } =
    view;
  const offset = !grouped || a.pageYear === String(year) ? Math.max(0, Number(a.offset) || 0) : 0;
  const path =
    !pcr && !flows && !approved
      ? apiPath(['finance', 'investigations', 'account-research'], {
          tab: all ? 'all-accounts' : tab,
          year,
          category: all ? a.account_type : kind || (contributionRows ? 'all' : ''),
          version: offset ? a.version : undefined,
          subtype: a.subtype,
          q: a.q,
          sort,
          offset,
        })
      : null;
  const read = useResearchList<AR>(path);
  const d = read.data;
  const selectionTab = isDirectory ? 'committees-and-pacs' : tab;
  const selection = useAccountSelection(
    'campaign-finance',
    selectionTab,
    d?.report_version || d?.source_version,
    year,
    {
      category: isDirectory ? (all ? a.account_type : tab) : kind || 'all',
      subtype: isDirectory ? a.subtype : '',
      query: a.q,
      sort: !isDirectory && sort === 'amount' ? sort : undefined,
      total: d?.total ?? null,
    },
  );
  const goPage = (n: number, version?: string) =>
    set(
      {
        pageYear: grouped && n ? String(year) : '',
        offset: n ? String(n) : '',
        version: n ? version || d?.source_version || '' : '',
      },
      { replace: false },
    );
  const keys = Object.keys(incoming);
  const summaryLink = (id: string) =>
    id === 'between'
      ? link('contributions', year, 'between')
      : id === 'contributions'
        ? link('contributions', year, 'all')
        : link('expenditures', year, id);
  return (
    <>
      {pcr ? (
        <PcrRecords
          version={offset ? a.version : undefined}
          tab={tab}
          year={year}
          q={a.q}
          sort={sort}
          offset={offset}
          onPage={goPage}
        />
      ) : (
        <section className="acct-section">
          {flows ? (
            <AccountFlows
              year={year}
              between={kind === 'between'}
              q={a.q}
              offset={offset}
              onPage={goPage}
            />
          ) : (
            <>
              <ReadStatus
                failed={read.failed}
                loaded={!!d}
                retry={() => (offset ? goPage(0) : read.retry())}
              />
              <PreviousSearch query={read.retainedQuery} />
              <div
                inert={read.retainedQuery !== null}
                aria-hidden={read.retainedQuery !== null || undefined}
              >
                {d && tab === 'overview' && !all && (
                  <>
                    <div className="acct-overview-grid">
                      <article className="acct-register-card">
                        <RecordLink to={link('overview', year, '', 'all-accounts')}>
                          <span>Registered accounts</span>
                          <strong className="f-dest">
                            <WithArrow>
                              {d.accounts &&
                              accounts.slice(1, 4).every(([key]) => d.accounts?.[key] != null)
                                ? accounts
                                    .slice(1, 4)
                                    .reduce((sum, [key]) => sum + d.accounts![key]!, 0)
                                    .toLocaleString('en-US')
                                : 'Not held'}
                            </WithArrow>
                          </strong>
                        </RecordLink>
                        <ul>
                          {accounts.slice(1, 4).map(([key, name]) => (
                            <li key={key}>
                              <RecordLink to={link(key, year)}>
                                {name}
                                <strong>
                                  {d.accounts?.[key]?.toLocaleString('en-US') ?? 'Not held'}
                                </strong>
                              </RecordLink>
                            </li>
                          ))}
                        </ul>
                      </article>
                      {Object.entries({
                        contributions: 'Itemized contributions',
                        between: 'Contributions between committees',
                        'all-expenses': 'Expenditure file',
                        purchases: 'Payments for goods or services',
                        independent: 'Independent expenditures',
                      }).map(([key, label]) => {
                        const m = d.metrics?.[key];
                        const amount = m?.records
                          ? usd(m.amount)
                          : m
                            ? 'No matching records'
                            : 'Not held';
                        return (
                          <RecordLink key={key} to={summaryLink(key)}>
                            <span>{label}</span>
                            <strong className="f-dest">
                              <WithArrow>{amount}</WithArrow>
                            </strong>
                            {m && (
                              <small>
                                {m.records.toLocaleString('en-US')}{' '}
                                {key === 'between' ? 'confirmed transfers' : 'filed records'}
                                {m.missing ? ' · ' + m.missing + ' amounts missing' : ''}
                              </small>
                            )}
                          </RecordLink>
                        );
                      })}
                    </div>
                    {!grouped && <SectionFollowing role="committee" />}
                    <section className="inv-topic-about" aria-label="About these records">
                      <h2>About these records</h2>
                      <ul>
                        <li>
                          Itemized records are the rows held from the Board’s files. Each
                          committee’s official report figures open from its profile.
                        </li>
                        <li>
                          Independent expenditures are reported by the spender and stay separate
                          from a campaign’s own spending.
                        </li>
                      </ul>
                    </section>
                    {d.sources?.length ? (
                      <SourcesAndUpdates>
                        <ul>
                          {d.sources.map((source) => (
                            <li key={source.name}>
                              <FiledSource url={source.url}>{source.name}</FiledSource>
                            </li>
                          ))}
                        </ul>
                      </SourcesAndUpdates>
                    ) : null}
                  </>
                )}
                {d && isDirectory && (
                  <>
                    <h2>
                      {all ? 'All registered accounts' : accounts.find((t) => t[0] === tab)?.[1]}
                    </h2>
                    <div className="wk-search-count">
                      <p>
                        {d.total?.toLocaleString('en-US') ?? 'No'} registered{' '}
                        {d.total === 1 ? 'account' : 'accounts'} · {year}
                      </p>
                      {saveSearch}
                    </div>
                    {d.rows.some((r) => r.registration) && selection.control}
                    <DataGrid
                      columns={[
                        'Name',
                        'Registration number',
                        ...(tab === 'pacs' || all ? ['Account type'] : []),
                        'Registration status',
                        'Filings',
                      ]}
                      rows={d.rows.map((r) => ({
                        key: r.registration!,
                        pick: selection.box(
                          r.registration
                            ? 'campaign-finance:committees-and-pacs:' + r.registration
                            : undefined,
                          r.name || r.registration!,
                        ),
                        cells: [
                          <RecordLink
                            to={r.registration ? committeePage(r.registration, year) : undefined}
                          >
                            {r.name}
                          </RecordLink>,
                          r.registration,
                          ...(tab === 'pacs' || all
                            ? [
                                r.subtype ||
                                  accounts.find(
                                    (t) =>
                                      t[0] ===
                                      {
                                        party_unit: 'party-units',
                                        candidate_committee: 'candidate-committees',
                                        political_committee_or_fund: 'pacs',
                                      }[r.kind],
                                  )?.[1] ||
                                  'Type not held',
                              ]
                            : []),
                          r.status,
                          <RecordLink
                            to={r.registration ? committeePage(r.registration, year) : undefined}
                          >
                            {r.filings}
                          </RecordLink>,
                        ],
                      }))}
                    />
                  </>
                )}
                {d && tab === 'contributions' && !contributionRows && (
                  <>
                    <div className="wk-search-count">
                      <h2>By who gave</h2>
                      {saveSearch}
                    </div>
                    <DataGrid
                      columns={['Contributor type', 'Filed records', 'Itemized amount']}
                      rows={keys
                        .map((k) => {
                          const group = d.groups?.find((g) => g.key === k);
                          return {
                            key: k,
                            cells: [
                              <RecordLink
                                to={
                                  k === 'individuals' && !a.q
                                    ? hrefFor(
                                        'research-topic',
                                        { topic: 'donors' },
                                        {
                                          tab: 'individuals',
                                          year: String(year),
                                        },
                                      )
                                    : link(tab, year, k, '', a.q)
                                }
                              >
                                {incoming[k]}
                              </RecordLink>,
                              group?.records.toLocaleString('en-US') ??
                                (d.groups ? '0' : 'Not held'),
                              group ? (
                                <>
                                  {usd(group.amount)}
                                  {!!group.missing && (
                                    <small className="inv-filing-context">
                                      {group.amount != null && 'Known subtotal · '}
                                      {group.missing} {group.missing === 1 ? 'amount' : 'amounts'}{' '}
                                      missing
                                    </small>
                                  )}
                                </>
                              ) : d.groups ? (
                                'No matching records'
                              ) : (
                                'Not held'
                              ),
                            ],
                          };
                        })
                        .concat([
                          {
                            key: 'between',
                            cells: [
                              <RecordLink to={link(tab, year, 'between', '', a.q)}>
                                Between committees
                              </RecordLink>,
                              '',
                              '',
                            ],
                          },
                          {
                            key: 'out',
                            cells: [
                              <RecordLink to={link(tab, year, 'out-of-state', '', a.q)}>
                                Out-of-state campaigns
                              </RecordLink>,
                              '',
                              '',
                            ],
                          },
                        ])}
                    />
                  </>
                )}
                {d && (tab === 'expenditures' || contributionRows) && (
                  <>
                    <h2>
                      {incoming[kind] ||
                        outgoing[kind] ||
                        (tab === 'contributions' ? 'Itemized contributions' : 'Expenditure file')}
                    </h2>
                    <div className="wk-search-count">
                      <p>
                        {d.total == null
                          ? 'No source held'
                          : d.total.toLocaleString('en-US') + ' filed records'}
                        {d.measure?.amount != null ? ' · ' + usd(d.measure.amount) : ''}
                        {d.measure?.missing ? ' · ' + d.measure.missing + ' amounts missing' : ''}
                      </p>
                      {saveSearch}
                    </div>
                    {kind !== 'independent' &&
                      d.rows.some((r) => r.key != null) &&
                      selection.control}
                    <DataGrid
                      columns={[
                        'Date',
                        tab === 'contributions' ? 'Contributor' : 'Paying committee',
                        tab === 'contributions' ? 'Recipient' : 'Payee as filed',
                        'Amount',
                        'Filed details',
                      ]}
                      rows={d.rows.map((r) => ({
                        key: String(r.key),
                        pick:
                          kind !== 'independent' &&
                          selection.box(
                            r.key != null ? 'campaign-finance:' + tab + ':' + r.key : undefined,
                            r.payee || r.payer || 'Filed record',
                          ),
                        cells: [
                          day(r.date),
                          <RecordLink
                            to={
                              r.payer_id
                                ? committeePage(r.payer_id, year)
                                : roleLink(r.payer, 'contributor', year)
                            }
                          >
                            {r.payer || 'Name not reported'}
                          </RecordLink>,
                          <RecordLink
                            to={
                              r.payee_id
                                ? committeePage(r.payee_id, year)
                                : roleLink(r.payee, 'payee', year)
                            }
                          >
                            {r.payee || 'Payee not listed'}
                          </RecordLink>,
                          usd(r.amount),
                          <details>
                            <summary>{r.purpose || 'Purpose unclear in the filing'}</summary>
                            <p>
                              {r.kind} · {usd(r.amount, true)}
                            </p>
                            {r.beneficiary_id && (
                              <p>
                                <RecordLink to={committeePage(r.beneficiary_id, year)}>
                                  {r.beneficiary}
                                </RecordLink>
                              </p>
                            )}
                            <FiledSource url={r.source}>Original row {r.key}</FiledSource>
                          </details>,
                        ],
                      }))}
                    />
                    {kind === 'contributions-and-refunds' && (
                      <RecordLink to={link('contributions', year, 'between')}>
                        Between committees
                      </RecordLink>
                    )}
                  </>
                )}
                {((isDirectory && d?.rows.some((r) => r.registration)) ||
                  ((tab === 'expenditures' || contributionRows) &&
                    kind !== 'independent' &&
                    d?.rows.some((r) => r.key != null))) &&
                  selection.bar}
                {d && (tab !== 'overview' || all) && (
                  <PageButtons offset={offset} more={d.more} onPage={goPage} />
                )}
              </div>
            </>
          )}
        </section>
      )}
    </>
  );
}
export function CampaignFinanceResearch() {
  return <AccountResearch pcr={false} />;
}
export function PcrResearch() {
  return <AccountResearch pcr />;
}
