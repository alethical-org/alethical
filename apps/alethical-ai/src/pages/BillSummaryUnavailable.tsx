import { WithArrow } from '../ui/parts';
import { billOverviewUrl, SUMMARY_UNAVAILABLE } from './legislationRecords';

/** A separate link so the row still opens Alethical's bill page. */
export function BillSummaryUnavailable({ officialUrl }: { officialUrl?: string | null }) {
  const overview = billOverviewUrl(officialUrl);
  return (
    <div className="f-bill-summary-unavailable">
      <span>{SUMMARY_UNAVAILABLE}</span>
      {overview && (
        <a href={overview} target="_blank" rel="noopener noreferrer">
          <WithArrow>Official bill page</WithArrow>
          <span className="f-visually-hidden"> (opens in a new tab)</span>
        </a>
      )}
    </div>
  );
}
