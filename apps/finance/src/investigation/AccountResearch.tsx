import { useAreaSearch } from './ResearchAreaHeader';
import { hrefFor } from '../routes';
import { useAccountSelection } from './AccountSelection';
import { useLocation } from '../router';
import { returnTarget } from '../returnContext';
import { BackLink } from '../ui/parts';
import { Tabs } from '../ui/controls';
import { useAddressState } from '../ui/addressState';
import { apiPath, useRead } from '../api/read';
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
} from './accountControls';
import { PcrRecords } from './PcrRecords';
import { ApprovedPurchases } from './ApprovedPurchases';
import { AccountFlows } from './AccountFlows';
import './investigation.css';
import './researchTopic.css';

const accounts = [
  ['overview', 'Overview'],
  ['candidate-committees', 'Candidate committees'],
  ['pacs', 'PACs'],
  ['party-units', 'Party units'],
  ['contributions', 'Contributions'],
  ['expenditures', 'Expenditures'],
];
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
  groups?: ({ key: string } & Measure)[];
  measure?: Measure;
};
const currentYear = new Date().getFullYear();
function link(tab: string, year: number, kind = '', view = '') {
  return hrefFor(
    'research-topic',
    { topic: 'campaign-finance' },
    { tab, year: String(year), kind, view },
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

function AccountResearch({ pcr }: { pcr: boolean }) {
  const loc = useLocation();
  const back = returnTarget(loc.search);
  const [a, set] = useAddressState({
    tab: 'overview',
    year: '',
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
  const year = Number(a.year) || (pcr && tab === 'party-units' ? currentYear - 1 : currentYear);
  const offset = Math.max(0, Number(a.offset) || 0);
  const all = a.view === 'all-accounts' && tab === 'overview';
  const isDirectory = all || ['pacs', 'candidate-committees', 'party-units'].includes(tab);
  const kind = a.kind || (tab === 'expenditures' ? 'purchases' : '');
  const flows =
    tab === 'contributions' &&
    (kind === 'between' || a.view === 'out-of-state' || kind === 'out-of-state');
  const approved = tab === 'expenditures' && kind === 'approved';
  const sort = a.sort || (pcr && tab !== 'reported-contributions' ? 'amount' : 'newest');
  const noFilter = pcr && ['overview', 'sources-and-coverage', 'trends'].includes(tab);
  const path =
    !pcr && !flows && !approved
      ? apiPath(['finance', 'investigations', 'account-research'], {
          tab: all ? 'all-accounts' : tab,
          year,
          category: all ? a.account_type : kind,
          version: offset ? a.version : undefined,
          subtype: a.subtype,
          q: a.q,
          sort,
          offset,
        })
      : null;
  const read = useRead<AR>(path, { keepPrevious: true });
  const d = read.data;
  const selectionTab = isDirectory ? 'committees-and-pacs' : tab;
  const selection = useAccountSelection(
    'campaign-finance',
    selectionTab,
    d?.source_version,
    isDirectory ? undefined : year,
  );
  const goPage = (n: number, version?: string) =>
    set(
      {
        offset: n ? String(n) : '',
        version: n ? version || d?.source_version || '' : '',
      },
      { replace: false },
    );
  const clear = {
    offset: '',
    version: '',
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
  const category = (k: string) => set({ ...clear, tab, kind: k }, { replace: false });
  const keys = Object.keys(incoming);
  const summaryLink = (id: string) =>
    id === 'between'
      ? link('contributions', year, 'between')
      : id === 'contributions'
        ? link('contributions', year, 'all')
        : link('expenditures', year, id);
  return (
    <main id="main" className="f-page inv-research-topic" onInputCapture={areaSearch.capture}>
      <div className="inv-content">
        <BackLink to={back?.to ?? '/research'} name={back?.name ?? 'Research'} />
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
          <div className="acct-controls">
            <label>
              {pcr ? 'Program year' : 'Year'}
              <select value={year} onChange={(e) => set({ year: e.target.value, offset: '' })}>
                {Array.from({ length: currentYear - 2003 }, (_, i) => currentYear - i).map((y) => (
                  <option key={y}>{y}</option>
                ))}
              </select>
            </label>
            {!pcr && all && (
              <label>
                Account type
                <select
                  value={a.account_type}
                  onChange={(e) => set({ account_type: e.target.value, offset: '' })}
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
                Account type
                <select
                  value={a.subtype}
                  onChange={(e) => set({ subtype: e.target.value, offset: '' })}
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
            {tab !== 'overview' &&
              (!isDirectory || pcr) &&
              !approved &&
              !flows &&
              !!(pcr || kind) && (
                <label>
                  Sort by
                  <select value={sort} onChange={(e) => set({ sort: e.target.value, offset: '' })}>
                    {pcr && tab !== 'reported-contributions' ? (
                      <option value="name">Name A–Z</option>
                    ) : (
                      <option value="newest">Newest first</option>
                    )}
                    <option value="amount">Largest amount first</option>
                  </select>
                </label>
              )}
            {(a.subtype || a.account_type || all) && (
              <button
                type="button"
                onClick={() => set({ account_type: '', subtype: '', view: '', offset: '' })}
              >
                Clear all
              </button>
            )}
          </div>
        )}
        {!noFilter && (tab !== 'overview' || all) && !approved && (
          <SearchNames
            label={
              isDirectory
                ? 'Search by committee'
                : pcr
                  ? 'Search by contributor or committee'
                  : 'Search records'
            }
            q={a.q}
            apply={(q) => set({ q, offset: '' })}
          />
        )}
        {pcr ? (
          <PcrRecords
            version={a.version}
            tab={tab}
            year={year}
            q={a.q}
            sort={sort}
            offset={offset}
            onPage={goPage}
          />
        ) : (
          <section className="acct-section">
            {tab === 'expenditures' && (
              <div className="acct-controls">
                <label>
                  Expenditure category
                  <select value={kind} onChange={(e) => category(e.target.value)}>
                    <option value="all-expenses">Expenditure file</option>
                    {Object.entries(outgoing).map(([k, n]) => (
                      <option key={k} value={k}>
                        {n}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            )}
            {tab === 'contributions' && kind && (
              <button type="button" onClick={() => category('')}>
                Back to contributions by who gave
              </button>
            )}
            {approved ? (
              <ApprovedPurchases year={year} />
            ) : flows ? (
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
                {d && tab === 'overview' && !all && (
                  <>
                    <h2>Registered accounts</h2>
                    <div className="acct-metrics">
                      <RecordLink to={link('overview', year, '', 'all-accounts')}>
                        <span>All registered accounts</span>
                        <strong>
                          {d.accounts && Object.values(d.accounts).every((n) => n !== null)
                            ? Object.values(d.accounts)
                                .reduce<number>((n, v) => n + (v ?? 0), 0)
                                .toLocaleString('en-US')
                            : 'Not held'}
                        </strong>
                      </RecordLink>
                      {accounts.slice(1, 4).map(([k, l]) => (
                        <RecordLink key={k} to={link(k, year)}>
                          <span>{l}</span>
                          <strong>{d.accounts?.[k]?.toLocaleString('en-US') ?? 'Not held'}</strong>
                        </RecordLink>
                      ))}
                    </div>
                    <h2>Campaign money · {year}</h2>
                    <div className="acct-metrics">
                      {Object.entries({
                        contributions: 'Itemized contributions',
                        between: 'Contributions between committees',
                        'all-expenses': 'Expenditure file',
                        purchases: 'Payments for goods or services',
                        independent: 'Independent expenditures',
                      }).map(([key, label]) => {
                        const m = d.metrics?.[key];
                        return (
                          <RecordLink key={key} to={summaryLink(key)}>
                            <span>{label}</span>
                            <strong>
                              {m?.records ? usd(m.amount) : m ? 'No matching records' : 'Not held'}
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
                    <RecordLink to="/following">Accounts you track</RecordLink>
                  </>
                )}
                {d && isDirectory && (
                  <>
                    <h2>
                      {all ? 'All registered accounts' : accounts.find((t) => t[0] === tab)?.[1]}
                    </h2>
                    <p>
                      {d.total?.toLocaleString('en-US') ?? 'No'} registered accounts · {year}
                    </p>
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
                        cells: [
                          <>
                            {selection.box(
                              'campaign-finance:committees-and-pacs:' + r.registration,
                              r.name || r.registration!,
                            )}
                            <RecordLink
                              to={r.registration ? committeePage(r.registration, year) : undefined}
                            >
                              {r.name}
                            </RecordLink>
                          </>,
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
                {d && tab === 'contributions' && !kind && (
                  <>
                    <h2>By who gave</h2>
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
                                  k === 'individuals'
                                    ? hrefFor(
                                        'research-topic',
                                        { topic: 'donors' },
                                        {
                                          tab: 'individuals',
                                          year: String(year),
                                        },
                                      )
                                    : link(tab, year, k)
                                }
                              >
                                {incoming[k]}
                              </RecordLink>,
                              group?.records.toLocaleString('en-US') ?? '0',
                              group ? usd(group.amount) : 'No matching records',
                            ],
                          };
                        })
                        .concat([
                          {
                            key: 'between',
                            cells: [
                              <RecordLink to={link(tab, year, 'between')}>
                                Between committees
                              </RecordLink>,
                              '',
                              '',
                            ],
                          },
                          {
                            key: 'out',
                            cells: [
                              <RecordLink to={link(tab, year, 'out-of-state')}>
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
                {d && (tab === 'expenditures' || (tab === 'contributions' && kind)) && (
                  <>
                    <h2>
                      {incoming[kind] ||
                        outgoing[kind] ||
                        (tab === 'contributions' ? 'Itemized contributions' : 'Expenditure file')}
                    </h2>
                    <p>
                      {d.total == null
                        ? 'No source held'
                        : d.total.toLocaleString('en-US') + ' filed records'}
                      {d.measure?.amount != null ? ' · ' + usd(d.measure.amount) : ''}
                      {d.measure?.missing ? ' · ' + d.measure.missing + ' amounts missing' : ''}
                    </p>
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
                        cells: [
                          <>
                            {kind !== 'independent' &&
                              selection.box(
                                'campaign-finance:' + tab + ':' + r.key,
                                r.payee || r.payer || 'Filed record',
                              )}
                            {day(r.date)}
                          </>,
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
                {selection.bar}
                {d && <PageButtons offset={offset} more={d.more} onPage={goPage} />}
              </>
            )}
          </section>
        )}
      </div>
    </main>
  );
}
export function CampaignFinanceResearch() {
  return <AccountResearch pcr={false} />;
}
export function PcrResearch() {
  return <AccountResearch pcr />;
}
