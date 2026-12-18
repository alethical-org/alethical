import { CONFIRMATION_UNAVAILABLE_LINE } from '@alethical/shared/committeeConfirmation';
import { UNNAMED_PAYMENT_PARTY } from '@alethical/shared/committeeMoneyShared';
import { currentClaimIsWithheld } from '@alethical/shared/currentClaimFreshness';
import { centralDateLabel } from '@alethical/shared/moneyLanding';
import { formatMoney } from '../../ui/money';

import type { Read } from '../../api/read';
import { Link } from '../../router';
import { withFrom } from '../../returnContext';
import { hrefFor, isBuilt } from '../../routes';
import { Arrow, LoadingLine } from '../../ui/parts';
import { AMOUNT_MISSING, dayOrMissing } from './data';
import type { CommitteeConfirmationAnswer, IndependentPayment, PaymentPage } from './types';

/**
 * Independent expenditures this committee filed about others, for the selected
 * payment year: separate from Expenditures and never added to any figure (build
 * notes Round 9, copy proposal C56).
 */
export function IndependentCard({
  year,
  page,
  everFiled,
  onPage,
  onView,
}: {
  year: number | 'all';
  page: PaymentPage<IndependentPayment>;
  everFiled: boolean;
  onPage: (offset: number) => void;
  onView: (payment: IndependentPayment) => void;
}) {
  const rows = page.state === 'reported' ? page.payments : [];
  const copied = page.fetched_at ? centralDateLabel(page.fetched_at) : null;
  if (!everFiled && rows.length === 0) return null;
  const { total_payments: total, offset, limit, has_more } = page.page;
  return (
    <section id="committee-ie" tabIndex={-1} aria-labelledby="cmt-ie-h" className="f-card cmt-side">
      <h2 id="cmt-ie-h" className="f-card-title">
        Independent expenditures
      </h2>
      <p className="cmt-small">
        {year === 'all' ? 'All years' : 'Payment year ' + year}
        {copied && ` · Independent expenditure file copied ${copied}`}
      </p>
      {rows.length === 0 && <p className="cmt-none">None held for {year}</p>}
      {rows.length > 0 && (
        <ul className="cmt-ie-list">
          {rows.map((row, index) => {
            const amount = formatMoney(row.amount);
            const position = [row.stance, row.affected_committee_name].filter(Boolean).join(' ');
            return (
              <li key={`${row.record_number}-${index}`} className="cmt-ie">
                <span className="cmt-ie-top">
                  <span className="cmt-ie-payee">
                    {row.vendor_name ? `Paid to ${row.vendor_name}` : UNNAMED_PAYMENT_PARTY}
                  </span>
                  <span className="cmt-figure" data-missing={!amount || undefined}>
                    {amount ?? AMOUNT_MISSING}
                  </span>
                </span>
                <span className="cmt-small">
                  {year === 'all' && row.year && 'Filing year ' + row.year + ' · '}
                  {dayOrMissing(row.paid_on)}
                  {(row.purpose ?? row.expenditure_type) &&
                    ` · ${row.purpose ?? row.expenditure_type}`}
                </span>
                {position && <span className="cmt-small">Position as filed: {position}</span>}
                <span>
                  <button
                    type="button"
                    className="cmt-text-button cmt-link-36"
                    onClick={() => onView(row)}
                  >
                    View source
                  </button>
                </span>
              </li>
            );
          })}
        </ul>
      )}
      {(offset > 0 || has_more) && (
        <nav aria-label="Independent expenditure pages">
          <p className="cmt-small">
            Payments {(offset + 1).toLocaleString('en-US')}–
            {(offset + rows.length).toLocaleString('en-US')}
            {total !== null && ' of ' + total.toLocaleString('en-US')}
          </p>
          <div className="f-chips">
            {offset > 0 && (
              <button
                type="button"
                className="f-btn f-btn-secondary"
                onClick={() => onPage(Math.max(0, offset - limit))}
              >
                Previous
              </button>
            )}
            {has_more && (
              <button
                type="button"
                className="f-btn f-btn-secondary"
                onClick={() => onPage(offset + limit)}
              >
                Next
              </button>
            )}
          </div>
        </nav>
      )}
    </section>
  );
}

/** Related records: the legislator a person confirmed this committee belongs to.
 * A claim about whose committee this is now expires (rule 12), so an old answer is
 * withheld rather than shown. */
export function RelatedCard({
  confirmation,
  here,
}: {
  confirmation: Read<CommitteeConfirmationAnswer>;
  here: string;
}) {
  const answer = confirmation.data;
  const validated = answer?.current_claim_validated_at
    ? Date.parse(answer.current_claim_validated_at)
    : Number.NaN;
  const stale =
    answer !== null && (Number.isNaN(validated) || currentClaimIsWithheld(Date.now() - validated));
  const member = answer && !stale ? answer.confirmed_for : null;
  return (
    <section aria-labelledby="cmt-related-h" className="f-card cmt-side">
      <h2 id="cmt-related-h" className="f-card-title">
        Related records
      </h2>
      {confirmation.loading && <LoadingLine>Loading…</LoadingLine>}
      {(confirmation.failed || stale) && (
        <p className="cmt-none">{CONFIRMATION_UNAVAILABLE_LINE}</p>
      )}
      {answer && !stale && member && isBuilt('legislator') && (
        <ul className="cmt-related">
          <li>
            <Link
              to={withFrom(hrefFor('legislator', { id: member.legislator_id }), here)}
              className="cmt-related-link"
            >
              <span className="cmt-related-words">
                <span className="cmt-related-label">Legislator profile</span>
                <span className="cmt-related-note">{member.full_name}</span>
              </span>
              <Arrow />
            </Link>
          </li>
        </ul>
      )}
      {answer && !stale && !member && <p className="cmt-none">No candidate affiliation held</p>}
    </section>
  );
}
