import { useResearchList } from './useResearchList';
import { hrefFor } from '../routes';
import { SourcesAndUpdates } from '../ui/parts';
import { useAccountSelection } from './AccountSelection';
import { apiPath } from '../api/read';
import {
  DataGrid,
  usd,
  day,
  FiledSource,
  RecordLink,
  committeePage,
  ReadStatus,
  PageButtons,
  PreviousSearch,
} from './accountControls';

type Row = {
  year: number;
  key?: number;
  report_key?: string;
  row_count?: number;
  registration: string | null;
  name?: string;
  printed?: string;
  kind: string;
  committee?: string;
  office?: string;
  amount: string | null;
  count: number | null;
  count_source?: string | null;
  source: string | null;
  participation?: string;
  signed_date?: string;
  participation_source?: string;
  revenue_source?: string;
  row?: number;
  page?: number;
  date?: string;
};
type Data = {
  source_version?: string;
  year: number;
  years: number[];
  rows: Row[];
  more: boolean;
  total: number | null;
  party_refunds?: { year: number; rows: number; amount: string };
  coverage?: Record<string, { year: number; source: string | null }[]>;
  agreements_source?: string;
  agreements_year?: number;
  participating?: number;
};
const label = (kind: string) =>
  kind === 'statewide'
    ? 'Statewide'
    : kind === 'candidate'
      ? 'Candidate committees'
      : 'Party units';
function RefundDetails({ r }: { r: Row }) {
  return (
    <details>
      <summary>Record details</summary>
      {r.printed && (
        <p>
          Printed as {r.printed}
          {r.office ? ' · ' + r.office : ''}
        </p>
      )}
      {r.amount != null && (
        <p>
          Refunds to contributors {usd(r.amount, true)}
          {r.count != null && r.count_source
            ? ' · ' + r.count.toLocaleString('en-US') + ' · ' + r.count_source
            : ''}
        </p>
      )}
      {r.signed_date && <p>Agreement date {day(r.signed_date)}</p>}
      <FiledSource url={r.source}>
        {r.page ? 'View refund report, page ' + r.page : 'View refund report'}
      </FiledSource>
      {r.row && <small>Filed row {r.row}</small>}
      {r.revenue_source && r.revenue_source !== r.source && (
        <p>
          <FiledSource url={r.revenue_source}>Department of Revenue report</FiledSource>
        </p>
      )}
      {r.participation_source && (
        <p>
          <FiledSource url={r.participation_source}>View participation source</FiledSource>
        </p>
      )}
    </details>
  );
}
export function PcrRecords({
  tab,
  year,
  reg,
  q = '',
  sort = 'amount',
  offset = 0,
  version,
  onPage,
}: {
  tab: string;
  year?: number;
  reg?: string;
  q?: string;
  sort?: string;
  offset?: number;
  version?: string;
  onPage?: (n: number, version?: string) => void;
}) {
  const path = apiPath(['finance', 'investigations', 'pcr-accounts'], {
    tab,
    year,
    reg,
    q,
    sort,
    offset,
    version: offset ? version : undefined,
  });
  const read = useResearchList<Data>(path, !reg);
  // The history API returns the complete sequence even for an annual link.
  const d =
    tab === 'history' && year != null && read.data
      ? { ...read.data, rows: read.data.rows.filter((r) => r.year === year) }
      : read.data;
  const gifts = tab === 'reported-contributions';
  const reportTab = gifts
    ? 'contributions'
    : ['trends', 'sources-and-coverage'].includes(tab)
      ? tab
      : 'reported-contributions';
  const reportTopic = gifts ? 'campaign-finance' : 'pcr';
  const sel = useAccountSelection(
    reportTopic,
    reportTab,
    d?.source_version,
    gifts ? year : undefined,
    undefined,
    reg || ['trends', 'overview', 'sources-and-coverage'].includes(tab) ? undefined : year,
  );
  const pick = (r: Row) =>
    sel.box(
      (gifts ? r.key != null : r.report_key)
        ? reportTopic + ':' + reportTab + ':' + (gifts ? r.key : r.report_key)
        : undefined,
      r.name || r.printed || r.year + ' ' + label(r.kind),
    );
  let body;
  if (d) {
    if (tab === 'sources-and-coverage' && d.coverage) {
      const coverage = d.coverage;
      const rows = [
        [
          'participation',
          'PCR participation list',
          'Which committees are listed as participating in a program year',
        ],
        ['contributions', 'Contribution file', 'Contributions reported by committees'],
        [
          'party',
          'Party refund reports',
          'Contributions refunded and refunds to contributors for each party unit',
        ],
        [
          'candidate',
          'Candidate refund reports (Board)',
          'Contributions refunded, where printed, and refunds to contributors for each candidate account, by printed name',
        ],
        [
          'revenue',
          'Annual refund reports (Department of Revenue)',
          'Each committee by name and number, with requests and amount refunded',
        ],
        ['claims', 'Individual refund claims', 'Not a public dataset'],
        ['limits', 'Refund limits by year', 'Limits and matching rules for each program year'],
      ];
      body = (
        <>
          <p>What each PCR record can and cannot show</p>
          <DataGrid
            columns={['Record', 'Years held', 'What it establishes']}
            rows={rows.map(([key, name, meaning]) => ({
              key,
              cells: [
                name,
                coverage[key]?.length
                  ? coverage[key].map((r, i) => (
                      <span key={r.year}>
                        {i > 0 && ', '}
                        {r.source ? <FiledSource url={r.source}>{r.year}</FiledSource> : r.year}
                      </span>
                    ))
                  : 'Not held',
                meaning,
              ],
            }))}
          />
          <section className="inv-topic-about">
            <h2>About these records</h2>
            <p>Years held are the years Alethical.AI holds, not the years the program ran</p>
          </section>
        </>
      );
    } else if (tab === 'overview' || tab === 'trends' || tab === 'sources-and-coverage') {
      const party = d.party_refunds;
      const partyYear = party?.year ?? d.rows.find((r) => r.kind === 'party_unit')?.year ?? year;
      const years = d.years?.filter(Number.isFinite);
      body = (
        <>
          {tab === 'overview' && (
            <>
              {years?.length ? (
                <p className="acct-scope">
                  Program{' '}
                  {years.length > 1
                    ? 'years ' + Math.min(...years) + '–' + Math.max(...years)
                    : 'year ' + years[0]}
                </p>
              ) : null}
              <div className="acct-overview-grid pcr-overview">
                <RecordLink
                  to={hrefFor(
                    'research-topic',
                    { topic: 'pcr' },
                    { tab: 'candidate-committees', year: String(d.agreements_year ?? year) },
                  )}
                >
                  <span>Candidate committees</span>
                  <strong>{d.participating?.toLocaleString('en-US') ?? 'Not held'}</strong>
                  {d.agreements_year && (
                    <small>Listed as participating for {d.agreements_year}</small>
                  )}
                </RecordLink>
                <RecordLink
                  to={hrefFor(
                    'research-topic',
                    { topic: 'pcr' },
                    { tab: 'party-units', year: String(partyYear) },
                  )}
                >
                  <span>Party units</span>
                  <strong>{party?.rows.toLocaleString('en-US') ?? 'Not held'}</strong>
                  {party && <small>With a refund row held for {party.year}</small>}
                </RecordLink>
                <RecordLink
                  to={hrefFor(
                    'research-topic',
                    { topic: 'pcr' },
                    { tab: 'party-units', year: String(partyYear) },
                  )}
                >
                  <span>Refunds to contributors</span>
                  <strong>{party ? usd(party.amount) : 'Not held'}</strong>
                  {party && (
                    <small>
                      {party.year} · {party.rows.toLocaleString('en-US')}{' '}
                      {party.rows === 1 ? 'party unit' : 'party units'} with refund records
                    </small>
                  )}
                </RecordLink>
              </div>
              <p className="pcr-refund-note">
                <svg
                  aria-hidden="true"
                  width="16"
                  height="16"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                >
                  <circle cx="12" cy="12" r="9" />
                  <path d="M12 11v6m0-10v1" />
                </svg>
                <span>
                  Refunds to contributors is money Minnesota refunded to qualifying contributors. It
                  names no contributor.
                </span>
              </p>
              <section className="inv-topic-about">
                <h2>About these records</h2>
                <ul>
                  <li>Individual refund claims are not a public dataset and are not held</li>
                </ul>
              </section>
              <SourcesAndUpdates>
                <p>Minnesota Campaign Finance and Public Disclosure Board</p>
                {d.agreements_source && (
                  <p>
                    <FiledSource url={d.agreements_source}>
                      Public subsidy agreements · {d.agreements_year}
                    </FiledSource>
                  </p>
                )}
                {d.rows
                  .filter((r) => r.kind === 'party_unit' && r.year === partyYear && r.source)
                  .slice(0, 1)
                  .map((r) => (
                    <p key={r.report_key || r.year}>
                      <FiledSource url={r.source}>Party refund report · {r.year}</FiledSource>
                    </p>
                  ))}
              </SourcesAndUpdates>
            </>
          )}
          {tab === 'sources-and-coverage' && (
            <p>
              <FiledSource url={d.agreements_source}>
                Public subsidy agreements · {d.agreements_year}
              </FiledSource>
            </p>
          )}
          {tab !== 'overview' && (
            <DataGrid
              columns={[
                'Program year',
                'Source coverage',
                'Refunds to contributors',
                'Refunds',
                'Source',
              ]}
              rows={d.rows.map((r) => ({
                key: r.year + r.kind,
                pick: pick(r),
                cells: [
                  <>{r.year}</>,
                  label(r.kind),
                  usd(r.amount),
                  r.count?.toLocaleString('en-US') ?? 'Not printed',
                  <FiledSource url={r.source} />,
                ],
              }))}
            />
          )}
        </>
      );
    } else if (tab === 'reported-contributions') {
      body = (
        <>
          <p>
            Individual contributions to committees with a dated subsidy agreement · {d.year}. These
            records do not identify individual refund claims.
          </p>
          <DataGrid
            columns={['Date', 'Contributor', 'Participating committee', 'Amount', 'Source']}
            rows={d.rows.map((r) => ({
              key: String(r.key),
              pick: pick(r),
              cells: [
                <>{day(r.date)}</>,
                <RecordLink
                  to={
                    r.name
                      ? hrefFor('payments-under-name', { query: r.name }, { role: 'contributor' })
                      : null
                  }
                >
                  {r.name || 'Name not reported'}
                </RecordLink>,
                <RecordLink
                  to={r.registration ? committeePage(r.registration, d.year, 'pcr') : null}
                >
                  {r.committee}
                </RecordLink>,
                usd(r.amount),
                <FiledSource url={r.source} />,
              ],
            }))}
          />
        </>
      );
    } else {
      const history = tab === 'history';

      const participation = history || tab === 'candidate-committees';
      const refundColumn = history || d.year < 2026;
      body = (
        <>
          {history && <h2>PCR history</h2>}

          {!history && (
            <p>
              {d.total?.toLocaleString('en-US')}{' '}
              {tab === 'party-units' ? 'party unit' : 'candidate committee'} records · {d.year}
            </p>
          )}
          <DataGrid
            columns={[
              history ? 'Program year' : 'Committee',
              ...(participation ? ['Participation'] : []),
              ...(refundColumn ? ['Contributions refunded', 'Refunds to contributors'] : []),
              'Source',
            ]}
            rows={d.rows.map((r, i) => ({
              key: [r.year, r.registration, r.row, i].join('-'),
              pick: pick(r),
              cells: [
                history ? (
                  <strong>
                    {r.year}
                    {r.year === year ? ' · Selected year' : ''}
                  </strong>
                ) : (
                  <>
                    <RecordLink
                      to={r.registration ? committeePage(r.registration, d.year, 'pcr') : null}
                    >
                      {r.name}
                    </RecordLink>
                    <small>
                      {r.registration ? '#' + r.registration : 'Account identity unconfirmed'}
                    </small>
                  </>
                ),
                ...(participation ? [r.participation ?? 'Not held'] : []),
                ...(refundColumn
                  ? [
                      r.count?.toLocaleString('en-US') ??
                        (r.amount == null ? 'Not held' : 'Not printed'),
                      usd(r.amount),
                    ]
                  : []),
                r.source || r.revenue_source || r.participation_source ? (
                  <RefundDetails r={r} />
                ) : (
                  'Not held'
                ),
              ],
            }))}
          />
        </>
      );
    }
  }
  return (
    <section className="acct-section">
      <ReadStatus
        loaded={!!d}
        failed={read.failed}
        retry={() => (offset && onPage ? onPage(0) : read.retry())}
      />
      <PreviousSearch query={read.retainedQuery} />
      <div
        inert={read.retainedQuery !== null}
        aria-hidden={read.retainedQuery !== null || undefined}
      >
        {tab !== 'overview' &&
          !(tab === 'sources-and-coverage' && d?.coverage) &&
          d?.rows.some((r) => (gifts ? r.key != null : r.report_key)) &&
          sel.control}
        {body}
        {sel.bar}
        {d?.rows.length === 0 &&
          tab !== 'overview' &&
          !(tab === 'sources-and-coverage' && d.coverage) && (
            <p>
              {d.total === null ? 'No records are held for this selection' : 'No matching records'}
            </p>
          )}
        {d && onPage && (
          <PageButtons offset={offset} more={d.more} onPage={(n) => onPage(n, d.source_version)} />
        )}
      </div>
    </section>
  );
}
