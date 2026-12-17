import { useResearchSession } from '../../auth/session';
import { Link } from '../../router';
import { withFrom } from '../../returnContext';
import { hrefFor, isBuilt } from '../../routes';
import { useBand } from '../../ui/band';
import {
  amountOrMissing,
  dayOrMissing,
  groupCountLabel,
  orderedRows,
  totalOrWithheld,
  type Group,
  type Row,
  type SortKey,
} from './data';
import { StatementPanel } from './StatementPanel';
import { fileHref } from '../media/shared';
import type { MatchingInvoice } from './types';

/** A name links to its own committee, or to payments under that exact spelling, only
 * where that page is built; otherwise it is plain text. Either link carries the
 * selected year (Round 32). The name is the link and expansion is a separate
 * control (RULE Design system §07). */
export function groupHref(group: Group, here: string, year: number): string | null {
  if (group.committeeNumber && isBuilt('committee')) {
    return withFrom(
      hrefFor('committee', { id: group.committeeNumber }, { year: String(year) }),
      here,
    );
  }
  if (group.printed && isBuilt('payments-under-name')) {
    return withFrom(
      hrefFor(
        'payments-under-name',
        { query: group.printed.name },
        { role: group.printed.role, year: String(year) },
      ),
      here,
    );
  }
  return null;
}

function Chevron({ open }: { open: boolean }) {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      className={open ? 'f-caret-up' : undefined}
    >
      <path
        d="M6 9 L12 15 L18 9"
        stroke="currentColor"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function GroupName({ group, here, year }: { group: Group; here: string; year: number }) {
  const href = groupHref(group, here, year);
  return href ? (
    <Link to={href} className="cmt-name-link">
      {group.name}
    </Link>
  ) : (
    <span className="cmt-name">{group.name}</span>
  );
}

function InvoiceLink({ invoice, here }: { invoice?: MatchingInvoice | null; here: string }) {
  const { canEdit } = useResearchSession();
  if (!canEdit || !invoice || !isBuilt('station-file')) return null;
  return (
    <Link
      to={withFrom(fileHref(invoice.key, invoice.version, invoice.page), here)}
      className="cmt-invoice-link"
    >
      Matching station invoice
    </Link>
  );
}

/** A group may expose one unique checked destination; differing invoices stay on
 * their exact payment rows instead of choosing an arbitrary group destination. */
function groupInvoice(rows: readonly Row[]): MatchingInvoice | null {
  const invoices = new Map<string, MatchingInvoice>();
  for (const row of rows) {
    if (row.matchingInvoice) {
      const invoice = row.matchingInvoice;
      invoices.set(JSON.stringify([invoice.key, invoice.version, invoice.page]), invoice);
    }
  }
  return invoices.size === 1 ? [...invoices.values()][0] : null;
}

function InKind() {
  return <span className="cmt-inkind">DONATED GOODS OR SERVICES</span>;
}

export function PaymentTable({
  label,
  groups,
  open,
  onToggle,
  jumped,
  here,
  onView,
  statementLevel,
  year,
  sort,
  recipientTypes = false,
}: {
  recipientTypes?: boolean;
  year: number;
  sort: SortKey;
  label: string;
  groups: readonly Group[];
  open: ReadonlySet<string>;
  onToggle: (key: string) => void;
  jumped: string | null;
  here: string;
  onView: (group: Group, row: Row) => void;
  statementLevel: 3 | 4;
}) {
  const band = useBand();
  const phone = band === 'phone';
  return (
    <div role="table" aria-label={label} className="cmt-table">
      {!phone && (
        <div role="row" className="cmt-grid cmt-table-head">
          <span role="columnheader">DATE</span>
          <span role="columnheader">NAME</span>
          <span role="columnheader" className="cmt-right">
            AMOUNT
          </span>
          <span role="columnheader">{recipientTypes ? 'RECIPIENT TYPE' : 'TYPE'}</span>
          <span />
        </div>
      )}
      {groups.map((group) => {
        const isOpen = open.has(group.key);
        const countLabel = groupCountLabel(group);
        const toggleText = isOpen ? 'Hide details' : 'Show details';
        const toggleLabel = `${isOpen ? 'Hide' : 'Show'} the ${countLabel} from ${group.name}`;
        const toggle = (
          <button
            type="button"
            aria-expanded={isOpen}
            aria-label={toggleLabel}
            className="cmt-toggle"
            onClick={() => onToggle(group.key)}
          >
            {toggleText}
            <Chevron open={isOpen} />
          </button>
        );
        const withheld = group.total === null;
        const rows = orderedRows(group, sort);
        const invoice = groupInvoice(rows);
        return (
          <div
            role="rowgroup"
            key={group.key}
            className="cmt-group"
            data-open={isOpen || undefined}
          >
            {phone ? (
              <div role="row" className="cmt-phone-row">
                <div className="cmt-phone-top">
                  <span role="cell" className="cmt-phone-name">
                    <GroupName group={group} here={here} year={year} />
                    <InvoiceLink invoice={invoice} here={here} />
                    {group.inKind && (
                      <>
                        {' '}
                        <InKind />
                      </>
                    )}
                  </span>
                  <span
                    role="cell"
                    className="cmt-figure cmt-phone-total"
                    data-missing={withheld || undefined}
                  >
                    {totalOrWithheld(group.total, false)}
                  </span>
                </div>
                <div className="cmt-small">
                  {dayOrMissing(rows[0]?.date ?? null)} · {countLabel}
                  {group.kind && ` · ${group.kind}`}
                </div>
                {toggle}
              </div>
            ) : (
              <div role="row" className="cmt-grid cmt-group-row">
                <span role="cell" className="cmt-date">
                  {dayOrMissing(rows[0]?.date ?? null)}
                </span>
                <span role="cell" className="cmt-wrap">
                  <GroupName group={group} here={here} year={year} />{' '}
                  <span className="cmt-count">· {countLabel}</span>
                  <InvoiceLink invoice={invoice} here={here} />
                  {group.inKind && (
                    <>
                      {' '}
                      <InKind />
                    </>
                  )}
                </span>
                <span
                  role="cell"
                  className="cmt-right cmt-figure"
                  data-missing={withheld || undefined}
                >
                  {totalOrWithheld(group.total)}
                </span>
                <span role="cell" className="cmt-secondary">
                  {group.kind}
                </span>
                <span role="cell" className="cmt-end">
                  {toggle}
                </span>
              </div>
            )}
            {isOpen && (
              <div className="cmt-details">
                {rows.map((row) => (
                  <div key={row.id}>
                    <div
                      role="row"
                      id={row.id}
                      tabIndex={-1}
                      className={`cmt-detail ${phone ? 'cmt-detail-phone' : 'cmt-grid'}`}
                      aria-current={jumped === row.id || undefined}
                      data-jumped={jumped === row.id || undefined}
                    >
                      <span role="cell" className="cmt-date" data-missing={!row.date || undefined}>
                        {dayOrMissing(row.date)}
                      </span>
                      <span role="cell" className="cmt-secondary cmt-wrap cmt-detail-label">
                        Payment record · {group.name}
                        <InvoiceLink invoice={row.matchingInvoice} here={here} />
                      </span>
                      <span
                        role="cell"
                        className="cmt-right cmt-figure"
                        data-missing={!row.amount || undefined}
                      >
                        {amountOrMissing(row.amount)}
                      </span>
                      <span role="cell" className="cmt-secondary cmt-detail-kind">
                        {row.kind}
                      </span>
                      <span role="cell" className="cmt-end cmt-detail-view">
                        <button
                          type="button"
                          className="cmt-text-button cmt-view"
                          onClick={() => onView(group, row)}
                        >
                          View source
                        </button>
                      </span>
                    </div>
                    {row.statement && (
                      <div className="cmt-detail-stmt">
                        <StatementPanel
                          id={row.statement.statement_id}
                          readable
                          pdfUrl={row.statement.pdf_url}
                          level={statementLevel}
                          pdfDonor={group.name}
                          pdfDate={row.date}
                        />
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
