import { useResearchList } from './useResearchList';
import { hrefFor } from '../routes';
import { apiPath } from '../api/read';
import { useAddressState } from '../ui/addressState';
import {
  committeePage,
  DataGrid,
  day,
  FiledSource,
  PageButtons,
  ReadStatus,
  RecordLink,
  SearchNames,
  usd,
  PreviousSearch,
} from './accountControls';

type Row = {
  year: number;
  filing: string;
  ordinal: number;
  payer: string;
  payer_name: string;
  candidate: string;
  candidate_name: string;
  vendor: string;
  purpose: string;
  date: string;
  paid: string;
  unpaid: string;
  total: string;
  source: string;
  page: number;
  amendment: number;
  period_start: string;
  period_end: string;
};
type A = {
  state: string;
  year: number | null;
  all_years?: boolean;
  version: string;
  rows: Row[];
  groups?: {
    year?: number;
    payer: string;
    payer_name: string;
    candidate: string;
    candidate_name: string;
    vendor: string;
    records: number;
    paid: string;
    unpaid: string;
    total: string;
  }[];
  filing?: {
    source_url: string;
    filing: string;
    amendment: number;
    reported_non_itemized: {
      paid: string;
      unpaid: string;
      total: string;
    } | null;
  };
  other_editions?: { filing: string; amendment: number }[];
  paid: string | null;
  unpaid: string | null;
  total: string | null;
  records: number | null;
  has_more: boolean;
  coverage: { missing: number; overlapping: number };
  related_support: {
    year: number;
    filing: string;
    payer: string;
    direct_contributions: {
      page: number;
      date: string;
      source: string;
      purpose: string;
      cash: string;
      in_kind: string;
      total: string;
    }[];
    candidate_receipts: {
      reported_by: string;
      received_from: string;
      total: string;
      source: string;
      page: number;
    }[];
  }[];
};
export function ApprovedPurchases({
  year,
  allYears = false,
  payer,
  candidate,
  vendor,
}: {
  year?: number;
  allYears?: boolean;
  payer?: string;
  candidate?: string;
  vendor?: string;
}) {
  const [a, set] = useAddressState({
    aq: '',
    apage: '',
    aversion: '',
    asort: 'newest',
    afil: '',
  });
  const sort = !a.afil && a.asort === 'filing' ? 'newest' : a.asort;
  const offset = Number(a.apage) || 0;
  const path = apiPath(['finance', 'investigations', 'approved-spending'], {
    year: allYears ? undefined : year,
    all_years: allYears && !a.afil ? true : undefined,
    payer,
    candidate,
    vendor,
    q: a.aq,
    offset,
    sort,
    version: offset ? a.aversion : undefined,
    filing: a.afil,
  });
  const read = useResearchList<A>(path);
  const wrongScope = !!(allYears && !a.afil && read.data && !read.data.all_years);
  const data = wrongScope ? null : read.data;
  return (
    <section className="acct-section">
      <h2>{candidate ? 'In-kind support received' : 'Approved spending for candidates'}</h2>
      <p>Schedule B2B–CAN · Approved Expenditures for Candidate Committees</p>
      {!vendor && (
        <SearchNames
          label="Search by vendor"
          q={a.aq}
          apply={(aq) => set({ aq, apage: '', aversion: '' })}
        />
      )}
      <div className="acct-controls">
        <label>
          Sort by
          <select
            value={sort}
            onChange={(e) => set({ asort: e.target.value, apage: '', aversion: '' })}
          >
            <option value="newest">Newest first</option>
            <option value="amount">Largest amount first</option>
            {a.afil && <option value="filing">Order in filing</option>}
          </select>
        </label>
        {a.afil && (
          <button onClick={() => set({ afil: '', apage: '', aversion: '', asort: 'newest' })}>
            Show all matching filings
          </button>
        )}
      </div>
      <ReadStatus
        failed={read.failed || wrongScope}
        retry={() => (offset ? set({ apage: '', aversion: '' }) : read.retry())}
        loaded={!!data}
      />
      <PreviousSearch query={read.retainedQuery} />
      <div
        inert={read.retainedQuery !== null}
        aria-hidden={read.retainedQuery !== null || undefined}
      >
        {data && (
          <>
            <p role="status">
              {data.state === 'unavailable'
                ? 'No checked filing is held for this selection'
                : `${data.records?.toLocaleString('en-US')} itemized rows · ${usd(data.paid)} reported paid · ${usd(data.unpaid)} reported unpaid`}
            </p>
            {(data.state === 'partial' || data.coverage.overlapping > 0) && (
              <p>Coverage is partial for this selection. Figures cover the filings checked</p>
            )}
            {!!data.groups?.length && (
              <details>
                <summary>Totals by paying party, benefiting campaign and vendor</summary>
                <DataGrid
                  columns={[
                    'Paying party',
                    'Benefiting campaign',
                    'Vendor',
                    'Filed rows',
                    'Reported amount',
                  ]}
                  rows={data.groups.map((g) => ({
                    key: [g.year, g.payer, g.candidate, g.vendor].join(':'),
                    cells: [
                      <RecordLink
                        to={committeePage(g.payer, g.year ?? data.year ?? year, 'approved')}
                      >
                        {g.payer_name}
                        {g.year ? ' · ' + g.year : ''}
                      </RecordLink>,
                      <RecordLink
                        to={committeePage(g.candidate, g.year ?? data.year ?? year, 'inkind')}
                      >
                        {g.candidate_name}
                      </RecordLink>,
                      <RecordLink
                        to={hrefFor(
                          'research-topic',
                          { topic: 'vendors' },
                          {
                            tab: 'payments',
                            vendor: g.vendor,
                            year: String(g.year ?? data.year),
                          },
                        )}
                      >
                        {g.vendor}
                      </RecordLink>,
                      String(g.records),
                      <>
                        {usd(g.total)}
                        <small>
                          {Number(g.unpaid) === 0
                            ? 'All reported paid · Unpaid $0'
                            : 'Paid ' + usd(g.paid) + ' · Unpaid ' + usd(g.unpaid)}
                        </small>
                        <details>
                          <summary>Exact amounts</summary>Paid {usd(g.paid, true)} · Unpaid{' '}
                          {usd(g.unpaid, true)} · Total {usd(g.total, true)}
                        </details>
                      </>,
                    ],
                  }))}
                />
              </details>
            )}
            {data.filing?.reported_non_itemized && (
              <p>
                Non-itemized total in this filing ·{' '}
                {usd(data.filing.reported_non_itemized.total, true)}
              </p>
            )}
            {!!data.other_editions?.length && (
              <nav aria-label="Other editions of this filing">
                {data.other_editions.map((e) => (
                  <button
                    key={e.filing}
                    onClick={() =>
                      set({
                        afil: e.filing,
                        apage: '',
                        aversion: '',
                        asort: 'filing',
                      })
                    }
                  >
                    {e.amendment ? 'Amendment ' + e.amendment : 'Original filing'}
                  </button>
                ))}
              </nav>
            )}
            {data.rows.length > 0 && (
              <DataGrid
                columns={[
                  'Date',
                  'Paying party',
                  'Benefiting campaign',
                  'Vendor and purpose',
                  'Reported paid',
                  'Source',
                ]}
                rows={data.rows.map((r) => ({
                  key: r.filing + ':' + r.ordinal,
                  cells: [
                    day(r.date),
                    <RecordLink
                      to={committeePage(r.payer, r.year ?? data.year ?? year, 'approved')}
                    >
                      {r.payer_name}
                    </RecordLink>,
                    <RecordLink
                      to={committeePage(r.candidate, r.year ?? data.year ?? year, 'inkind')}
                    >
                      {r.candidate_name}
                    </RecordLink>,
                    <>
                      <RecordLink
                        to={hrefFor(
                          'research-topic',
                          { topic: 'vendors' },
                          {
                            tab: 'payments',
                            vendor: r.vendor,
                            year: String(r.year ?? data.year),
                          },
                        )}
                      >
                        {r.vendor}
                      </RecordLink>
                      <small>{r.purpose || 'Purpose unclear in the filing'}</small>
                    </>,
                    <span className="acct-amount">{usd(r.paid)}</span>,
                    <details>
                      <summary>Filing details</summary>
                      <p>
                        Paid {usd(r.paid, true)} · Unpaid {usd(r.unpaid, true)} · Total{' '}
                        {usd(r.total, true)}
                      </p>
                      <p>
                        {day(r.period_start)} to {day(r.period_end)} ·{' '}
                        {r.amendment ? 'Amendment ' + r.amendment : 'Original'}
                      </p>
                      <FiledSource url={r.source}>View filing, page {r.page}</FiledSource>
                      {!a.afil && (
                        <p>
                          <button
                            onClick={() =>
                              set({
                                afil: r.filing,
                                apage: '',
                                aversion: '',
                                asort: 'filing',
                              })
                            }
                          >
                            Open this filing
                          </button>
                        </p>
                      )}
                    </details>,
                  ],
                }))}
              />
            )}
            <PageButtons
              offset={offset}
              more={data.has_more}
              onPage={(n) => set({ apage: String(n), aversion: data.version })}
            />
            {candidate && data.related_support.some((s) => s.candidate_receipts.length > 0) && (
              <h3>The party filings explain the same support the campaign received</h3>
            )}
            {candidate &&
              data.related_support.map((s) => (
                <div key={s.filing}>
                  {s.direct_contributions.length > 0 && (
                    <details>
                      <summary>Direct support reported by the party · Schedule B2A–CAN</summary>
                      <DataGrid
                        columns={['Date', 'Purpose', 'Cash', 'In kind', 'Original filing']}
                        rows={s.direct_contributions.map((r, i) => ({
                          key: String(i),
                          cells: [
                            day(r.date),
                            r.purpose || 'Not stated',
                            usd(r.cash, true),
                            usd(r.in_kind, true),
                            <FiledSource url={r.source}>Page {r.page}</FiledSource>,
                          ],
                        }))}
                      />
                    </details>
                  )}
                  {s.candidate_receipts.map((r) => (
                    <p key={r.source + r.received_from}>
                      The campaign reported receiving {usd(r.total, true)} from{' '}
                      <RecordLink to={committeePage(r.received_from, s.year ?? data.year ?? year)}>
                        party #{r.received_from}
                      </RecordLink>{' '}
                      · <FiledSource url={r.source}>Campaign receipt, page {r.page}</FiledSource>
                    </p>
                  ))}
                </div>
              ))}
          </>
        )}
      </div>
    </section>
  );
}
