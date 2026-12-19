import { REPORT_LOAD_ERROR, PAYMENTS_LOAD_ERROR } from '@alethical/shared/committeePaymentsPage';
import { centralDateLabel } from '@alethical/shared/moneyLanding';
import { apiPath, useRead } from '../../api/read';
import { useAddressState } from '../../ui/addressState';
import { Dropdown, Refused } from '../../ui/controls';
import { LoadingLine } from '../../ui/parts';
import { Link, useLocation } from '../../router';
import { formatDay, formatMoney } from '../../ui/money';
import { useLiveSearch } from '../../search/useLiveSearch';
import {
  amendmentTotalsNote,
  BOARD_TOTALS_LABEL,
  reportFigureLabel,
  reportFigures,
  unavailableFiguresReason,
} from './Figures';
import { ScrollingTabs } from './bits';
import { SORTS, TABS, isSort, type TabKey } from './data';
import type { ReportFigureRow } from './types';

interface History {
  year: 'all';
  registration_number: string;
  copied_at: string | null;
  state: string;
  years: { year: number; reports: ReportFigureRow[] }[];
}

export function useReportHistory(registration: string | null) {
  return useRead<History>(
    registration
      ? apiPath(['finance', 'committees', registration, 'report-figures'], { year: 'all' })
      : null,
    {
      sharePending: true,
      acceptData: (data) =>
        data.state !== 'unavailable' &&
        data.registration_number === registration &&
        data.year === 'all' &&
        Array.isArray(data.years),
    },
  );
}

// Locators, cursors and version pins belong to exactly one view.
const paymentReset = {
  paymentPage: '',
  paymentVersion: '',
  record_number: '',
  release_id: '',
};
export const yearReset = {
  ...paymentReset,
  ieOffset: '',
  ieRelease: '',
  report: '',
  report_snapshot: '',
  oy: '',
  rowpage: '',
  recordYear: '',
  apage: '',
  aversion: '',
  afil: '',
};

function yearlyHref(pathname: string, search: string, year: number, name?: string | null) {
  const params = new URLSearchParams(search);
  for (const key of Object.keys(yearReset)) params.delete(key);
  params.set('year', String(year));
  if (name != null) {
    params.delete('q');
    params.set('name', name);
  }
  return pathname + '?' + params.toString();
}

export function ReportHistory({ registration }: { registration: string }) {
  const read = useReportHistory(registration);
  const { pathname, search } = useLocation();
  if (read.failed || read.notFound)
    return (
      <Refused onRetry={read.retry} retrying={read.pending}>
        {REPORT_LOAD_ERROR}
      </Refused>
    );
  if (!read.data) return <LoadingLine>Loading reports…</LoadingLine>;
  const { years, copied_at } = read.data;
  if (!years.length) return <p className="cmt-none">No official reports held for this committee</p>;
  const byYear = years.map(({ year, reports }) => {
    const figures = reports.find((row) => row.figures_state === 'reported');
    return {
      year,
      row: figures ?? reports[0],
      shown: figures ? reportFigures(figures) : null,
      amendmentNote: figures ? amendmentTotalsNote(figures) : null,
    };
  });
  return (
    <section className="f-card cmt-card cmt-official">
      <h3 className="cmt-mono-label">
        {byYear.some(({ amendmentNote }) => amendmentNote)
          ? 'Yearly totals'
          : 'Totals from each year’s filing'}
      </h3>
      {byYear.map(({ year, row, shown, amendmentNote }) => (
        <div className="cmt-history-year" key={year}>
          <Link className="f-dest" to={yearlyHref(pathname, search, year)}>
            {year} · {(row && reportFigureLabel(row)) || 'View reports'}
          </Link>
          {row?.cut_off_date && (
            <span>
              {' '}
              · {row.period_start ? formatDay(row.period_start) + ' to ' : 'Through '}
              {formatDay(row.cut_off_date)}
            </span>
          )}
          {shown && !amendmentNote && row?.figures_copied_at && (
            <span> · Figures copied {centralDateLabel(row.figures_copied_at)}</span>
          )}
          {amendmentNote && (
            <p className="cmt-note">
              {BOARD_TOTALS_LABEL}
              {row?.figures_copied_at &&
                ` · Totals copied ${centralDateLabel(row.figures_copied_at)}`}
              {'. '}
              {amendmentNote}
            </p>
          )}
          {shown ? (
            <>
              <dl className="cmt-figures">
                {shown.figures.map((figure) => (
                  <div key={figure.label} className="cmt-figure-box">
                    <dt>{figure.label}</dt>
                    <dd className="cmt-figure" data-missing={figure.missing || undefined}>
                      {figure.value}
                    </dd>
                    {figure.note && <dd className="cmt-figure-note">{figure.note}</dd>}
                  </div>
                ))}
              </dl>
              {shown.notes.map((note) => (
                <p key={note} className="cmt-note">
                  {note}
                </p>
              ))}
            </>
          ) : (
            <p>{unavailableFiguresReason(row?.figures_reason)}</p>
          )}
        </div>
      ))}
      {copied_at && (
        <p className="cmt-note">
          Campaign Finance Board report list copied {centralDateLabel(copied_at)}
        </p>
      )}
    </section>
  );
}

interface Groups {
  year: 'all';
  registration_number: string;
  state: string;
  total: number | null;
  version: string;
  fetched_at: string | null;
  source_notices?: { key: string; text: string }[];
  rows: {
    year: number;
    name: string | null;
    amount: string | null;
    key: string;
    payment_count: number;
  }[];
  page: { has_more: boolean; limit: number; offset: number };
}

export function PaymentHistory({ registration, tab }: { registration: string; tab: TabKey }) {
  const { pathname, search } = useLocation();
  const [address, set] = useAddressState({
    tab: 'individuals',
    name: '',
    q: '',
    sort: 'total',
    ...paymentReset,
  });
  const sort = isSort(address.sort) ? address.sort : 'total';
  const q = address.name || address.q;
  const [draft, change, submit] = useLiveSearch(q, pathname + search, (name) =>
    set({ ...paymentReset, name, q: '' }),
  );
  const offset =
    /^\d{1,9}$/.test(address.paymentPage) && address.paymentVersion
      ? Number(address.paymentPage)
      : 0;
  const path = apiPath(['finance', 'committees', registration, 'payment-groups'], {
    direction: tab === 'made' || tab === 'expenditures' ? 'made' : 'received',
    year: 'all',
    tab,
    q,
    sort,
    offset,
    version: offset ? address.paymentVersion : undefined,
  });
  const read = useRead<Groups>(path, {
    acceptData: (data) =>
      data.year === 'all' &&
      data.registration_number === registration &&
      Array.isArray(data.rows) &&
      data.state !== 'unavailable',
  });
  const data = read.dataPath === path ? read.data : null;
  const page = (n: number) =>
    set(
      { paymentPage: n ? String(n) : '', paymentVersion: n ? data?.version : '' },
      { replace: false },
    );
  return (
    <>
      <div className="cmt-tab-row">
        <ScrollingTabs
          label="Contribution kinds and expenditures"
          scrollButtons
          tabs={TABS}
          value={tab}
          onChange={(value) => set({ ...paymentReset, tab: value, name: '', q: '' })}
        />
      </div>
      <div className="cmt-controls">
        <label className="cmt-search">
          <span className="f-visually-hidden">Search names in this tab</span>
          <input
            type="search"
            className="f-field cmt-field"
            value={draft}
            maxLength={200}
            placeholder="Search names in this tab"
            autoComplete="off"
            onChange={(e) => change(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') submit();
            }}
          />
        </label>
        <div className="cmt-sort">
          <Dropdown
            name="Sort names"
            value={sort}
            options={SORTS}
            onChange={(value) => set({ ...paymentReset, sort: value })}
          />
        </div>
      </div>
      {read.loading && <LoadingLine>Loading payments…</LoadingLine>}
      {(read.failed || read.notFound) && (
        <Refused onRetry={offset ? () => page(0) : read.retry} retrying={read.pending}>
          {PAYMENTS_LOAD_ERROR}
        </Refused>
      )}
      {data && (
        <>
          {data.source_notices?.map((notice) => (
            <p className="cmt-tab-note" key={notice.key}>
              {notice.text}
            </p>
          ))}
          <p className="cmt-tab-note">
            Itemized payments grouped by name and filing year
            {data.fetched_at ? ' · Copied ' + centralDateLabel(data.fetched_at) : ''}
          </p>
          {data.rows.length === 0 && <p className="cmt-none">No matching payments on this page</p>}
          {data.rows.map((row) => (
            <Link
              key={row.year + '-' + row.key}
              className="cmt-history-payment"
              to={yearlyHref(pathname, search, row.year, row.name)}
            >
              <span>
                <strong>{row.name || 'Name unavailable'}</strong>
                <br />
                {row.year} · {row.payment_count.toLocaleString('en-US')}{' '}
                {row.payment_count === 1 ? 'payment' : 'payments'}
              </span>
              <span className="cmt-figure">{formatMoney(row.amount) ?? 'Amount unavailable'}</span>
            </Link>
          ))}
          <div className="f-chips">
            {offset > 0 && (
              <button
                className="f-btn f-btn-secondary"
                onClick={() => page(Math.max(0, offset - data.page.limit))}
              >
                Previous
              </button>
            )}
            {data.page.has_more && (
              <button
                className="f-btn f-btn-secondary"
                onClick={() => page(offset + data.page.limit)}
              >
                Next
              </button>
            )}
          </div>
        </>
      )}
    </>
  );
}
