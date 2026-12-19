import { matchesPeriod, periodNotice } from '../pages/lobbying/period';
import { lobbyingRecordDonationYear } from '@alethical/shared/lobbyingTypes';
import { apiPath, useRead } from '../api/read';
import { useResearchSession } from '../auth/session';
import {
  contributionLabel,
  recipientCount,
  type ContributionSummary,
} from '../pages/lobbying/ContributionSummary';
import { DatedActivity } from '../pages/lobbying/DatedActivity';
import { Link, useLocation } from '../router';
import { withFrom } from '../returnContext';
import { useLiveSearch } from '../search/useLiveSearch';
import { useAddressState } from '../ui/addressState';
import { Refused } from '../ui/controls';
import { formatDay, formatMoney } from '../ui/money';
import { ResearchAreaHeader, useAreaSearch } from './ResearchAreaHeader';
import { lobbyingOverview, researchOverview, ResearchOverview } from './ResearchOverview';
import './lobbyingDirectory.css';

type Year = {
  title: string;
  fields: Record<string, string | number | null>;
  citations: { source_url: string; retrieved_at?: string }[];
};
type Entry = ContributionSummary & {
  id: string;
  kind: 'lobbyist' | 'association';
  name: string;
  path: string;
  reported_years?: number;
  available_years?: number;
  classification?: {
    type: string;
    industry: string | null;
    source?: string;
    basis?: string;
  };
  spending?: string | null;
  explanation?: string | null;
  filings?: {
    year?: number;
    record_number: number;
    total_spent: string | null;
  }[];
};
type Directory = {
  rows: Entry[];
  total: number;
  rankable_count?: number;
  next_offset: number | null;
  year: number | null;
  source_years?: number[];
  source_latest_year?: number | null;
  filters?: { types: string[]; industries: string[] };
  finance?: {
    available_years?: number[];
    eligible_count?: number | null;
    partial_count?: number | null;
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
  const allSpending = !people && state.year === 'all';
  const selectedYear = allSpending
    ? 'all'
    : /^(?:(?:19|20)\d{2}|2100)$/.test(state.year) &&
        (!people || lobbyingRecordDonationYear(state.year))
      ? state.year
      : '';
  const sort =
    people && state.sort === 'documented'
      ? 'documented'
      : state.sort === 'most' || state.sort === 'contributions'
        ? 'contributions'
        : associations && state.sort === 'spending'
          ? 'spending'
          : 'name';
  const requestedStatus = ['reported-spending', 'spending'].includes(state.tab)
    ? 'reported'
    : state.reporting_status;
  const status =
    requestedStatus === 'reported' || requestedStatus === 'missing' ? requestedStatus : '';
  const yearsRead = useRead<{
    findings: Year[];
    state: string;
    lobbying_all_years?: Year['fields'];
  }>(overview ? apiPath(base, { tab: 'overview', limit: 100 }) : null, {
    sharePending: true,
    acceptData: (value) => value.state !== 'unavailable' && Array.isArray(value.findings),
  });
  const years = (yearsRead.failed ? [] : (yearsRead.data?.findings ?? []))
    .filter((r) => /^\d{4}$/.test(r.title))
    .sort((a, b) => b.title.localeCompare(a.title));
  const ready = !overview || Boolean(state.q.trim());
  const view = overview ? 'overview' : people ? 'lobbyists' : 'associations';
  const searchPath = ready
    ? apiPath([...base, 'directory'], {
        view,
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
  const read = useRead<Directory>(searchPath, {
    sharePending: true,
    keepPrevious: true,
    acceptData: (page) =>
      Array.isArray(page.rows) &&
      (overview || matchesPeriod(people, selectedYear, page.year, page.source_latest_year)),
  });
  const data = read.dataPath === searchPath && !read.failed ? read.data : null;
  // The options remain usable during a search. Cards and totals always come
  // from the exact requested page, never the prior selection.
  const sameView = new URLSearchParams(read.dataPath?.split('?')[1]).get('view') === view;
  const choices = read.updating && sameView ? read.data : data;
  const year = selectedYear || (associations ? choices?.year?.toString() : years[0]?.title) || '';
  const chosen = years.find((y) => y.title === year);
  const combined = !yearsRead.failed && yearsRead.data?.lobbying_all_years;
  const summary =
    overview && allSpending && combined
      ? lobbyingOverview('all', combined)
      : overview && chosen
        ? researchOverview('lobbying', [chosen], true)
        : null;
  const available = people ? choices?.finance?.available_years : choices?.source_years;
  const notice = !overview && data && periodNotice(people, state.year, selectedYear, available);
  const badSort = !overview && state.sort && state.sort !== 'most' && state.sort !== sort;
  const label = people ? 'lobbyists' : overview ? 'matches' : 'associations';
  const range =
    choices?.from_year && choices.through_year
      ? ' (' +
        choices.from_year +
        (choices.from_year === choices.through_year ? '' : '–' + choices.through_year) +
        ')'
      : '';
  const yearList = overview ? years.map((y) => y.title) : (available ?? []).map(String);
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
        {!people && <option value="all">All years</option>}
        {[...new Set([...yearList, allSpending ? '' : year])]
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
              placeholder={
                people ? 'Name or registration number' : 'Name, part of a name, or other name'
              }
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
                {associations && (
                  <option value="spending">
                    {allSpending ? 'Total lobbying spending' : 'Annual lobbying spending'}
                  </option>
                )}
                <option value="contributions">
                  {people ? 'Most contributed (verified)' : 'Campaign contributions'}
                </option>
                {people && <option value="documented">Largest recorded</option>}
              </select>
            </label>
            {associations && (
              <>
                <Choices
                  label="Organization type"
                  selected={state.client_type}
                  values={choices?.filters?.types ?? []}
                  onPick={(client_type) => change({ client_type })}
                />
                <Choices
                  label="Industry"
                  selected={state.industry}
                  values={choices?.filters?.industries ?? []}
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
        {associations && status !== requestedStatus && (
          <p role="status">That reporting status is unavailable. Showing all statuses.</p>
        )}
        {notice && <p role="status">{notice}</p>}
        {badSort && <p role="status">That order is unavailable. Using Name.</p>}
        {ready &&
          (read.failed ? (
            <Refused onRetry={read.retry} retrying={read.pending}>
              Couldn’t load {label}
            </Refused>
          ) : !data ? (
            <p role="status">Loading {label}…</p>
          ) : offset > 0 && !data.rows.length ? (
            <>
              <p role="status">No results on this page</p>
              <button className="f-btn" onClick={() => set({ offset: '' })}>
                First page
              </button>
            </>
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
              {associations &&
                sort === 'contributions' &&
                data.total > 0 &&
                data.rankable_count === 0 && (
                  <p role="status" className="lb-ranking-note">
                    No verified campaign contribution totals for these associations in this period.
                    Results are listed by name.
                  </p>
                )}
              {people && data.finance?.state === 'unavailable' && (
                <p role="alert">Contribution records unavailable</p>
              )}
              {people && data.rows.length > 0 && (
                <>
                  <h3 className="lb-giving-heading">
                    Personal contributions · {selectedYear || 'All years' + range}
                  </h3>
                  {sort === 'documented' && data.finance?.state !== 'unavailable' && (
                    <p className="lb-ranking-note">
                      {data.finance?.eligible_count != null &&
                        data.finance.partial_count != null &&
                        `${(data.finance.eligible_count + data.finance.partial_count).toLocaleString('en-US')} of ${data.total.toLocaleString('en-US')} with amounts · ${data.finance.eligible_count.toLocaleString('en-US')} verified · ${data.finance.partial_count.toLocaleString('en-US')} partial. `}
                      Ranks verified totals and partial amounts together from highest to lowest.
                      Partial amounts include only documented payments.
                    </p>
                  )}
                  {sort === 'contributions' && data.finance?.state !== 'unavailable' && (
                    <p className="lb-ranking-note">
                      {data.finance?.eligible_count != null
                        ? `${data.finance.eligible_count.toLocaleString('en-US')} of ${data.total.toLocaleString('en-US')} ranked by verified total.`
                        : 'Verified totals first.'}
                      {data.finance?.partial_count !== 0 &&
                        ' Partial amounts are unranked. Choose Largest recorded to include them.'}
                    </p>
                  )}
                </>
              )}
              {data.rows.length > 0 && (
                <ul className={people ? 'lb-people' : 'lb-match-list'}>
                  {data.rows.map((row) => {
                    const c = row.classification;
                    const profileYear =
                      row.kind === 'lobbyist' && !people && !lobbyingRecordDonationYear(period)
                        ? ''
                        : period;
                    const link = profileYear ? row.path + '?year=' + profileYear : row.path;
                    if (people) {
                      const count = recipientCount(row.recipient_count);
                      return (
                        <li key={row.id}>
                          <Link className="lb-person-card" to={withFrom(link, here)}>
                            <strong className="lb-person-name">{row.name}</strong>
                            <span className="lb-person-id">
                              Registration {row.id}
                              {data.roster_observed_at && <span>On register</span>}
                            </span>
                            <span className="lb-person-gifts">
                              {count && <span>{count}</span>}
                              <strong>{contributionLabel(row)}</strong>
                            </span>
                          </Link>
                        </li>
                      );
                    }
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
                        {associations && (
                          <>
                            <div>
                              <span>
                                Lobbying spending · {allSpending ? 'All years' : data.year}
                              </span>
                              <strong>
                                {formatMoney(row.spending) ??
                                  (row.filings?.length ? 'Total unavailable' : 'Not reported')}
                              </strong>
                              {allSpending &&
                                !row.explanation &&
                                row.reported_years != null &&
                                row.available_years != null && (
                                  <span>
                                    {row.reported_years} of {row.available_years} years with totals
                                  </span>
                                )}
                              {row.explanation && <span>{row.explanation}</span>}
                              {allSpending && !!row.filings?.length && (
                                <Link to={withFrom(link, here)}>Annual reports and filings</Link>
                              )}
                              {!allSpending &&
                                row.filings?.map((f) => (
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
                              <span>
                                Campaign contributions · {allSpending ? 'All years' : data.year}
                              </span>
                              {contributionLabel(row)}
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
        {overview && yearsRead.failed && (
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
              !yearsRead.failed && (
                <p>
                  {allSpending
                    ? 'Combined spending counts unavailable'
                    : 'No spending report held for this year'}
                </p>
              )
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
              ? 'Personal gifts follow the filing year. Refunds count once. Partial amounts include only documented payments when the full total cannot be verified.'
              : associations
                ? 'Campaign totals include only years with verified account ownership. Affiliated PACs appear separately.'
                : 'Registration counts reflect the published roster. All years counts each organization with reported spending once. A missing report does not mean zero spending.'}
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
