import { lobbyingRecordDonationYear } from '@alethical/shared/lobbyingTypes';
import { apiPath, useRead } from '../api/read';
import { useResearchSession } from '../auth/session';
import { DatedActivity } from '../pages/lobbying/DatedActivity';
import { Link, useLocation } from '../router';
import { withFrom } from '../returnContext';
import { useLiveSearch } from '../search/useLiveSearch';
import { useAddressState } from '../ui/addressState';
import { Refused } from '../ui/controls';
import { formatDay, formatMoney } from '../ui/money';
import { ResearchAreaHeader, useAreaSearch } from './ResearchAreaHeader';
import { researchOverview, ResearchOverview } from './ResearchOverview';
import './lobbyingDirectory.css';

type Year = {
  title: string;
  fields: Record<string, string | number | null>;
  citations: { source_url: string; retrieved_at?: string }[];
};
type Entry = {
  id: string;
  kind: 'lobbyist' | 'association';
  name: string;
  path: string;
  contributions?: string | null;
  contribution_status?: string;
  recipient_count?: number | null;
  classification?: {
    type: string;
    industry: string | null;
    source?: string;
    basis?: string;
  };
  spending?: string | null;
  explanation?: string | null;
  filings?: { record_number: number; total_spent: string | null }[];
};
type Directory = {
  rows: Entry[];
  total: number;
  next_offset: number | null;
  year: number | null;
  filters?: { types: string[]; industries: string[] };
  finance?: {
    available_years?: number[];
    state?: string;
    source_url?: string;
  } | null;
  from_year?: number | null;
  through_year?: number | null;
  partial_year?: number | null;
  roster_observed_at?: string;
  sources: { lobbyists: string | null; expenditures: string | null };
};
const base = ['finance', 'research', 'lobbying'];
const root = '/research/lobbying';
const size = 25;
const annualLink = (year: string) =>
  root + '?tab=lobbying-associations&represented=true&reporting_status=reported&year=' + year;
const contribution = (row: Entry) =>
  formatMoney(row.contributions) ??
  (row.contribution_status === 'incomplete'
    ? 'Incomplete'
    : row.contribution_status === 'no_verified_account'
      ? 'No verified account'
      : 'Not held');
const copyDate = (date?: string) => (date ? formatDay(date.slice(0, 10)) : null);
function Choices({
  label,
  selected,
  values,
  onPick,
}: {
  label: string;
  selected: string;
  values: string[];
  onPick: (s: string) => void;
}) {
  return (
    <label>
      {label}
      <select value={selected} onChange={(e) => onPick(e.target.value)}>
        <option value="">All</option>
        {[...new Set([...values, selected])].filter(Boolean).map((s) => (
          <option key={s}>{s}</option>
        ))}
      </select>
    </label>
  );
}

export function LobbyingDirectory() {
  const location = useLocation();
  const here = location.pathname + location.search;
  const [state, set] = useAddressState({
    tab: '',
    q: '',
    year: '',
    client_type: '',
    industry: '',
    sort: '',
    reporting_status: '',
    represented: '',
    offset: '',
  });
  const overview = !state.tab || state.tab === 'overview';
  const people = state.tab === 'lobbyists';
  const associations = !people && !overview;
  const tab = overview ? 'overview' : people ? 'lobbyists' : 'lobbying-associations';
  const area = useAreaSearch(state.q, tab);
  const { canUseWorkspace } = useResearchSession();
  const [draft, update, apply] = useLiveSearch(state.q, here, (q) => set({ q, offset: '' }));
  const change = (patch: Partial<typeof state>) => set({ q: draft.trim(), offset: '', ...patch });
  const offset = /^\d{1,9}$/.test(state.offset) ? Number(state.offset) : 0;
  const selectedYear =
    /^(19|20)\d{2}$/.test(state.year) && (!people || lobbyingRecordDonationYear(state.year))
      ? state.year
      : '';
  const sort =
    state.sort === 'most' || state.sort === 'contributions'
      ? 'contributions'
      : associations && state.sort === 'spending'
        ? 'spending'
        : 'name';
  const status = ['reported-spending', 'spending'].includes(state.tab)
    ? 'reported'
    : state.reporting_status;
  const yearsRead = useRead<{ findings: Year[]; state: string }>(
    people ? null : apiPath(base, { tab: 'overview', limit: 100 }),
    {
      sharePending: true,
      acceptData: (value) => value.state !== 'unavailable' && Array.isArray(value.findings),
    },
  );
  const years = (yearsRead.failed ? [] : (yearsRead.data?.findings ?? []))
    .filter((r) => /^\d{4}$/.test(r.title))
    .sort((a, b) => b.title.localeCompare(a.title));
  const year = selectedYear || years[0]?.title || '';
  const chosen = years.find((y) => y.title === year);
  const summary = overview && chosen ? researchOverview('lobbying', [chosen], true) : null;
  const ready = !overview || Boolean(state.q.trim());
  const searchPath = ready
    ? apiPath([...base, 'directory'], {
        view: overview ? 'overview' : people ? 'lobbyists' : 'associations',
        q: state.q.trim(),
        limit: size,
        offset,
        ...(!overview ? { sort, year: selectedYear } : {}),
        ...(associations
          ? {
              client_type: state.client_type,
              industry: state.industry,
              reporting_status: status,
              represented: state.represented === 'true' || undefined,
            }
          : {}),
      })
    : null;
  const read = useRead<Directory>(searchPath, { sharePending: true });
  const malformed = read.data && !Array.isArray(read.data.rows);
  const data = read.dataPath === searchPath && !read.failed && !malformed ? read.data : null;
  const available = data?.finance?.available_years ?? [];
  const label = people ? 'lobbyists' : overview ? 'matches' : 'associations';
  const range =
    data?.from_year && data.through_year
      ? ' (' +
        data.from_year +
        (data.from_year === data.through_year ? '' : '–' + data.through_year) +
        ')'
      : '';
  const yearList = people ? available.map(String) : years.map((y) => y.title);
  const reportTab = people ? 'lobbyists' : associations ? 'clients-and-organizations' : 'overview';
  const reportSearch = new URLSearchParams({ tab: reportTab, records: '1' });
  if (state.q) reportSearch.set('q', state.q);
  if (associations && state.client_type) reportSearch.set('client_type', state.client_type);
  if (associations && state.industry) reportSearch.set('industry', state.industry);
  const period = people
    ? selectedYear || 'all'
    : associations
      ? String(data?.year ?? year)
      : selectedYear;
  const yearMenu = (
    <label>
      {people ? 'Filing year' : 'Spending report year'}
      <select
        value={people ? selectedYear : year}
        onChange={(e) => change({ year: e.target.value })}
      >
        {people ? (
          <option value="">All years{range}</option>
        ) : (
          !year && <option value="">Latest available</option>
        )}
        {[...new Set([...yearList, selectedYear])]
          .filter(Boolean)
          .sort()
          .reverse()
          .map((y) => (
            <option key={y}>{y}</option>
          ))}
      </select>
    </label>
  );
  return (
    <main
      id="main"
      className="f-page inv-main inv-research-topic inv-topic-lobbying"
      onInputCapture={area.capture}
    >
      <div className="inv-content f-content">
        <ResearchAreaHeader topic="lobbying" active={tab} query={area.query} />
        <h2 className="f-section-title">
          {overview ? 'Overview' : people ? 'Lobbyists' : 'Lobbying associations'}
        </h2>
        <form
          className="inv-controls inv-topic-search lb-find"
          role="search"
          onSubmit={(e) => {
            e.preventDefault();
            apply();
          }}
        >
          <label className="inv-topic-search-field">
            {overview
              ? 'Find a lobbyist or association'
              : people
                ? 'Find a lobbyist'
                : 'Find a lobbying association'}
            <input
              type="search"
              placeholder="Name, part of a name, or other name"
              maxLength={200}
              value={draft}
              onChange={(e) => update(e.target.value)}
            />
          </label>
          <button className="f-btn f-btn-secondary" type="submit">
            Search
          </button>
          {draft && (
            <button type="button" className="f-btn f-btn-quiet" onClick={() => apply('')}>
              Clear
            </button>
          )}
        </form>
        {!overview && (
          <div className="inv-controls lb-filter">
            {yearMenu}
            <label>
              Sort by
              <select value={sort} onChange={(e) => change({ sort: e.target.value })}>
                <option value="name">Name</option>
                {associations && <option value="spending">Annual lobbying spending</option>}
                <option value="contributions">
                  {people ? 'Most contributed' : 'Campaign contributions'}
                </option>
              </select>
            </label>
            {associations && (
              <>
                <Choices
                  label="Organization type"
                  selected={state.client_type}
                  values={data?.filters?.types ?? []}
                  onPick={(client_type) => change({ client_type })}
                />
                <Choices
                  label="Industry"
                  selected={state.industry}
                  values={data?.filters?.industries ?? []}
                  onPick={(industry) => change({ industry })}
                />
                <label>
                  Reporting status
                  <select
                    value={status}
                    onChange={(e) => change({ tab, reporting_status: e.target.value })}
                  >
                    <option value="">All</option>
                    <option value="reported">Reported spending</option>
                    <option value="missing">No reported spending</option>
                  </select>
                </label>
              </>
            )}
          </div>
        )}
        {associations && state.represented === 'true' && (
          <p>
            On the current register ·{' '}
            <button className="f-btn f-btn-quiet" onClick={() => change({ represented: '' })}>
              Include other associations
            </button>
          </p>
        )}
        {ready &&
          (read.failed || malformed ? (
            <Refused onRetry={read.retry} retrying={read.pending}>
              Couldn’t load {label}
            </Refused>
          ) : !data ? (
            <p role="status">Loading {label}…</p>
          ) : (
            <>
              <p className="lb-count" role="status">
                {data.total
                  ? offset +
                    1 +
                    '–' +
                    Math.min(data.total, offset + data.rows.length) +
                    ' of ' +
                    data.total.toLocaleString('en-US') +
                    ' ' +
                    label
                  : 'No matches'}
                {people && data.partial_year ? ' · ' + data.partial_year + ' partial' : ''}
              </p>
              {people && data.finance?.state === 'unavailable' && (
                <p role="alert">Contribution records unavailable</p>
              )}
              {data.rows.length > 0 && (
                <ul className="lb-match-list">
                  {data.rows.map((row) => {
                    const c = row.classification;
                    const profileYear =
                      row.kind === 'lobbyist' && !lobbyingRecordDonationYear(period) ? '' : period;
                    const link = profileYear ? row.path + '?year=' + profileYear : row.path;
                    return (
                      <li key={row.kind + row.id}>
                        <div>
                          <Link className="lb-match-name" to={withFrom(link, here)}>
                            {row.name}
                          </Link>
                          {overview && (
                            <span>
                              {row.kind === 'association' ? 'Lobbying association' : 'Lobbyist'}
                            </span>
                          )}
                          {people && <span>Registration {row.id}</span>}
                          {associations && c && (
                            <span>
                              {c.source ? (
                                <a href={c.source} title={c.basis}>
                                  {c.type}
                                </a>
                              ) : (
                                c.type
                              )}
                              {c.industry ? ' · ' + c.industry : ''}
                            </span>
                          )}
                        </div>
                        {people && (
                          <>
                            <div>
                              <span>
                                Personal contributions · {selectedYear || 'All years' + range}
                              </span>
                              <strong>{contribution(row)}</strong>
                            </div>
                            <div>
                              <span>Recipients</span>
                              {row.recipient_count ??
                                (row.contribution_status === 'incomplete'
                                  ? 'Incomplete'
                                  : 'Not held')}
                            </div>
                          </>
                        )}
                        {associations && (
                          <>
                            <div>
                              <span>Lobbying spending · {data.year}</span>
                              <strong>{formatMoney(row.spending) ?? 'Not reported'}</strong>
                              {row.explanation && <span>{row.explanation}</span>}
                              {row.filings?.map((f) => (
                                <span key={f.record_number}>
                                  {data.sources.expenditures ? (
                                    <a href={data.sources.expenditures}>
                                      Filing · record {f.record_number}
                                    </a>
                                  ) : (
                                    <>Filing · record {f.record_number}</>
                                  )}
                                  {(row.filings?.length ?? 0) > 1
                                    ? ' · ' + (formatMoney(f.total_spent) ?? 'Not reported')
                                    : ''}
                                </span>
                              ))}
                            </div>
                            <div>
                              <span>Campaign contributions · {data.year}</span>
                              {contribution(row)}
                            </div>
                          </>
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}
              {(offset > 0 || data.next_offset != null) && (
                <nav className="inv-controls inv-topic-pages" aria-label="Result pages">
                  <button
                    className="f-btn"
                    disabled={!offset}
                    onClick={() => set({ offset: String(Math.max(0, offset - size)) })}
                  >
                    Previous
                  </button>
                  <button
                    className="f-btn"
                    disabled={data.next_offset == null}
                    onClick={() => set({ offset: String(data.next_offset) })}
                  >
                    Next
                  </button>
                </nav>
              )}
              {!overview && (
                <p className="lb-count">
                  {data.sources.lobbyists ? (
                    <a href={data.sources.lobbyists}>Lobbyist register</a>
                  ) : (
                    'Lobbyist register'
                  )}
                  {data.roster_observed_at ? ' · copied ' + copyDate(data.roster_observed_at) : ''}
                  {data.finance?.source_url && (
                    <>
                      {' '}
                      · <a href={data.finance.source_url}>Campaign records</a>
                    </>
                  )}
                </p>
              )}
            </>
          ))}
        {!people && yearsRead.failed && (
          <Refused onRetry={yearsRead.retry} retrying={yearsRead.pending}>
            Couldn’t load reporting years
          </Refused>
        )}
        {overview && (
          <>
            <div className="inv-controls lb-filter">{yearMenu}</div>
            {yearsRead.loading ? (
              <p role="status">Loading reporting years…</p>
            ) : summary ? (
              <ResearchOverview summary={summary} from={here} />
            ) : (
              !yearsRead.failed && <p>No spending report held for this year</p>
            )}
            <details className="lb-browse">
              <summary>Browse reporting years and sources</summary>
              {years.map((r) => (
                <div key={r.title}>
                  <Link to={withFrom(annualLink(r.title), here)}>{r.title}</Link>
                  <span>{r.fields.represented_with_spending ?? 'Not reported'} with spending</span>
                  {r.citations
                    .filter((c) => c.source_url)
                    .map((c, i) => (
                      <a key={i} href={c.source_url}>
                        {i === 0 ? 'Spending file' : 'Register'}
                      </a>
                    ))}
                </div>
              ))}
            </details>
          </>
        )}
        {people && <DatedActivity query={state.q} />}
        <section className="inv-topic-about">
          <h2>About these records</h2>
          <p>
            {people
              ? 'Itemized personal gifts follow the filing year. Refunds count once. A missing amount leaves the total incomplete.'
              : associations
                ? 'Campaign totals include only verified accounts owned by the association. Affiliated PACs appear separately.'
                : 'Registration counts reflect the published roster. Spending covers the selected year. A missing report does not mean zero spending.'}
          </p>
          {canUseWorkspace && (
            <Link to={withFrom(root + '?' + reportSearch.toString(), here)}>
              Source records and report selection
            </Link>
          )}
        </section>
      </div>
    </main>
  );
}
