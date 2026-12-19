import { centralDateLabel } from '@alethical/shared/moneyLanding';
import { EMPTY_YEAR_VALUE } from '@alethical/shared/committeeMoney';
import {
  MONEY_OUT_OFFICIAL_MISSING,
  MONEY_OUT_ZERO_NOTE,
} from '@alethical/shared/committeeMoneyShared';
import { REPORT_LOAD_ERROR, reportPeriodLine } from '@alethical/shared/committeePaymentsPage';
import { formatDay, formatMoney } from '../../ui/money';

import type { Read } from '../../api/read';
import { Dropdown, Refused } from '../../ui/controls';
import { LoadingLine } from '../../ui/parts';
import { KindBreakdown } from './Breakdowns';
import type { ReportFigureRow, ReportFigures, StatedByKind } from './types';

interface Figure {
  label: string;
  value: string;
  missing: boolean;
  note: string | null;
}

/** "2026 Pre-Primary Report · Amendment 1" or "… · as filed": the Board's report
 * name with the version our copy holds. */
export function reportFigureLabel(row: ReportFigureRow): string | null {
  if (!row.report_name) return null;
  const index = row.effective_amendment_index;
  if (index === null || index === undefined) return row.report_name;
  return `${row.report_name} · ${index > 0 ? `Amendment ${index}` : 'as filed'}`;
}

export const BOARD_TOTALS_LABEL = 'Campaign Finance Board totals';

/** The Board's period totals response does not identify an amendment. */
export function amendmentTotalsNote(row: ReportFigureRow): string | null {
  const amendment = row.effective_amendment_index;
  return (amendment ?? 0) > 0
    ? `The Board’s totals cover this period. We can’t confirm they include Amendment ${amendment}.`
    : null;
}

/** The period a report's figures cover: the Board calendar's start where one is
 * printed, never an assumed 1 January. */
function periodLine(end: string | null, start: string | null): string | null {
  const last = formatDay(end);
  const first = formatDay(start);
  if (!last || !end) return null;
  return first ? `Period ${first} to ${last}` : reportPeriodLine(end, null);
}

/**
 * The 5 official figures for the matching report period (Committee drawing; Round 37
 * names "Total expenditures"). A missing amount reads "Report total unavailable".
 * An expenditure zero speaks only for the source that states it.
 */
export function reportFigures(row: ReportFigureRow): { figures: Figure[]; notes: string[] } {
  const box = (label: string, amount: string | null, note: string | null = null): Figure => {
    const value = formatMoney(amount);
    return { label, value: value ?? EMPTY_YEAR_VALUE, missing: value === null, note };
  };
  const spending = formatMoney(row.total_expenditures);
  const zeroNote = amendmentTotalsNote(row)
    ? 'The Board’s totals list $0 in expenditures for this period.'
    : MONEY_OUT_ZERO_NOTE;
  const figures = [
    box('Beginning balance', row.beginning_cash_balance),
    box('Total receipts', row.total_receipts),
    box('Contributions', row.contributions),
    ...(spending
      ? [box('Total expenditures', row.total_expenditures, spending === '$0' ? zeroNote : null)]
      : []),
    box('Ending balance', row.ending_cash_balance),
  ];
  return { figures, notes: spending ? [] : [MONEY_OUT_OFFICIAL_MISSING] };
}

/** Why the catalogue report cannot be paired with the held financial figures.
 * A missing financial record never says that the committee did not file. */
export function unavailableFiguresReason(reason: string | null | undefined): string {
  switch (reason) {
    case 'missing_filing':
      return 'No financial figures are held for this committee and year';
    case 'missing_reported_through':
      return 'The financial figures do not give a coverage end date';
    case 'special_election':
      return 'These financial figures cannot be matched to a special-election report';
    case 'missing_cutoff':
      return 'This report does not give a cutoff date';
    case 'cutoff_mismatch':
      return 'The filing’s reported-through date does not match this report’s cutoff date';
    case 'ambiguous_cutoff':
      return 'More than one report has the same cutoff date';
    default:
      return 'No matched financial figures are held for this report';
  }
}

/**
 * Official figures for the selected report's period, read from the Board totals route.
 * The menu offers the year's held report names; unmatched figures keep their reason.
 * The chosen report rides in the address as `report` (Round 37).
 */
export function Figures({
  read,
  year,
  report,
  unavailableYear,
  snapshot,
  onReport,
  byKind,
}: {
  read: Read<ReportFigures>;
  year: number;
  report: string;
  unavailableYear?: boolean;
  snapshot?: string;
  onReport: (value: string) => void;
  /** The committee-year's filed contribution lines, for the report they match. */
  byKind?: StatedByKind;
}) {
  const data = read.data && read.data.year === year ? read.data : null;
  const held = data?.reports ?? [];
  const changed = snapshot && snapshot !== data?.snapshot_id;
  if (
    unavailableYear ||
    (data && report && (changed || !held.some((row) => String(row.record_number) === report)))
  ) {
    return (
      <section aria-labelledby="cmt-official-h" className="f-card cmt-card cmt-official">
        <h3 id="cmt-official-h" className="cmt-mono-label">
          Totals from the filing
        </h3>
        <p>
          {unavailableYear
            ? 'The linked filing year is unavailable'
            : changed
              ? 'The filing list has changed. Choose a report from the current list.'
              : 'This report is missing from the selected year'}
        </p>
        <button type="button" className="f-btn f-btn-secondary" onClick={() => onReport('')}>
          Show current reports
        </button>
      </section>
    );
  }
  const options = held.map((row) => ({
    value: String(row.record_number),
    label: reportFigureLabel(row) ?? `Report ${row.record_number}`,
  }));
  const chosen =
    held.find((row) => String(row.record_number) === report) ??
    held.find((row) => row.figures_state === 'reported') ??
    held[0] ??
    null;
  const shown = chosen?.figures_state === 'reported' ? reportFigures(chosen) : null;
  const period = chosen ? periodLine(chosen.cut_off_date, chosen.period_start) : null;
  const amendmentNote = shown && chosen ? amendmentTotalsNote(chosen) : null;
  const totalsCopied = chosen?.figures_copied_at
    ? `Totals copied ${centralDateLabel(chosen.figures_copied_at)}`
    : null;
  const totalsCoverage = [period, totalsCopied].filter(Boolean).join(' · ');
  return (
    <section aria-labelledby="cmt-official-h" className="f-card cmt-card cmt-official">
      <div className="cmt-official-head">
        <h3 id="cmt-official-h" className="cmt-mono-label">
          {amendmentNote ? BOARD_TOTALS_LABEL : 'Totals from the filing'}
        </h3>
        {options.length === 1 && <span>{options[0].label}</span>}
        {chosen && options.length > 1 && (
          <div className="cmt-report">
            <Dropdown
              name="Report"
              value={String(chosen.record_number)}
              options={options}
              onChange={onReport}
            />
          </div>
        )}
      </div>
      {!data && read.loading && (
        <div className="cmt-inline-status">
          <LoadingLine>Loading…</LoadingLine>
        </div>
      )}
      {!data && read.failed && (
        <div className="cmt-gap">
          <Refused onRetry={read.retry} retrying={read.pending}>
            {REPORT_LOAD_ERROR}
          </Refused>
        </div>
      )}
      {data && shown && (
        <>
          {amendmentNote && (
            <p className="cmt-note">
              {totalsCoverage && `${totalsCoverage}. `}
              {amendmentNote}
            </p>
          )}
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
          <KindBreakdown
            block={byKind}
            cutOff={chosen?.cut_off_date ?? null}
            boardTotals={Boolean(amendmentNote)}
          />
          <p className="cmt-note">
            {!amendmentNote &&
              `${period ? `${period}. ` : ''}Figures are as filed in the selected report. `}
            Itemized rows below cover the filing year.
          </p>
        </>
      )}
      {data && chosen && !shown && (
        <p className="cmt-none">
          {unavailableFiguresReason(chosen.figures_reason)}. Itemized rows below come from the
          state’s payment files and are shown by year.
        </p>
      )}
      {((data && !chosen) || (!data && read.notFound)) && (
        <p className="cmt-none">
          No official report figures are held for {year}. Itemized rows below come from the state’s
          payment files and are shown by year.
        </p>
      )}
    </section>
  );
}
