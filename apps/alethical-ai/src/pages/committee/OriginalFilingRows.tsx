import { useState } from 'react';
import { apiPath, useRead } from '../../api/read';
import { withFrom } from '../../returnContext';
import { Link } from '../../router';
import { money } from '../../workspace/outputs';
import { citationAction } from '../../sourceLinks';
import { day, external, heldSourcePath } from '../../workspace/pieces';
import type { Citation } from '../../workspace/api';
import './filingMoneyFlow.css';

export const filingDocument = 'board-41047-2022-D-0';
export const filingEndpoint = apiPath([
  'finance',
  'investigations',
  'filing-flow',
  'pro-jobs-majority',
]);

type FiledRow = {
  id: string;
  fields: Record<string, string>;
  citations: Citation[];
};
type OriginalRows = {
  receipts: FiledRow[];
  findings: FiledRow[];
  original: { page_count: number; row_locators: Record<string, string> };
};
type View = 'receipts' | 'chamber' | 'vendor' | 'candidate';

export function filingRowPath(citation: Citation, row: string) {
  const path = heldSourcePath(citation);
  return path && citation.document_id ? path + '&row=' + encodeURIComponent(row) : path;
}

export function FilingSourceLink({
  citation,
  row,
  here,
  returnKey,
  label,
  className,
}: {
  citation?: Citation;
  row: string;
  here: string;
  returnKey: string;
  label: string;
  className?: string;
}) {
  if (!citation) return null;
  const path = filingRowPath(citation, row);
  if (path)
    return (
      <Link to={withFrom(path, here)} className={className} data-return-key={returnKey}>
        {citationAction(citation, label)}
      </Link>
    );
  const directory =
    citation.link_purpose === 'View source directory' && external(citation.source_url);
  return directory ? (
    <a className={className} href={directory} target="_blank" rel="noreferrer">
      View source directory
    </a>
  ) : null;
}

export function OriginalFilingRows({ view, here }: { view: View; here: string }) {
  const read = useRead<OriginalRows>(filingEndpoint, { sharePending: true });
  const receipts = view === 'receipts' || view === 'chamber';
  const rows = receipts
    ? (read.data?.receipts ?? []).filter(
        (r) => view === 'receipts' || r.id === 'chamber-pro-jobs-2022-contributions',
      )
    : (read.data?.findings ?? []).filter((r) => r.id === 'payment');
  const title = {
    receipts: 'Receipts',
    chamber: 'Contributions to Pro Jobs Majority',
    vendor: 'Payment from Pro Jobs Majority',
    candidate: 'Outside spending',
  }[view];
  return (
    <section className="filing-money-flow filing-ledger" aria-label={title}>
      <h2>{title}</h2>
      <p className="filing-flow-note">Pro Jobs Majority · Jan 1 – Sep 20, 2022</p>
      {read.failed || read.notFound ? (
        <div role="alert">
          Couldn’t load this filing{' '}
          <button type="button" onClick={read.retry}>
            Try again
          </button>
        </div>
      ) : !read.data ? (
        <p role="status">Loading filing…</p>
      ) : (
        <table>
          <thead>
            <tr>
              {(receipts
                ? ['Contributor', 'Amount', 'Share of receipts', 'Source']
                : ['Paid to', 'Amount paid', 'Purpose', 'Source']
              ).map((h) => (
                <th key={h} scope="col">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(({ id, fields: f, citations }) => {
              const purpose =
                view === 'candidate' ? read.data?.findings.find((r) => r.id === 'purpose') : null;
              const sourceId = purpose?.id ?? id;
              const citation = view === 'candidate' ? purpose?.citations[0] : citations[0];
              return (
                <tr key={id}>
                  <th scope="row">{receipts ? f.contributor : f.to_name}</th>
                  <td data-label={receipts ? 'Amount' : 'Amount paid'} className="f-num">
                    {money(receipts ? f.combined_contribution : f.amount)}
                  </td>
                  <td data-label={receipts ? 'Share of receipts' : 'Purpose'}>
                    {receipts
                      ? f.share_of_contributions
                      : `${view === 'candidate' ? 'Mail ads in support' : 'Mail ads supporting Jim Abeler'} · ${day(f.payment_date)}`}
                  </td>
                  <td data-label="Source">
                    <FilingSourceLink
                      citation={citation}
                      row={sourceId}
                      here={here}
                      returnKey={'ledger-' + view + '-' + sourceId}
                      label={receipts ? 'View Schedule A1-CR' : 'View Schedule B3'}
                    />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </section>
  );
}

/** The row key is an identifier. Always resolve its words against the retained source. */
export function OriginalFilingCitation({
  page,
  row,
  version,
  originalReady = true,
}: {
  page: number;
  row: string | null;
  version: string;
  originalReady?: boolean;
}) {
  const read = useRead<OriginalRows>(filingEndpoint, { sharePending: true });
  const [copied, setCopied] = useState('');
  const [failed, setFailed] = useState('');
  const rows = [...(read.data?.receipts ?? []), ...(read.data?.findings ?? [])];
  const candidate = rows.find((r) => r.id === row)?.citations[0];
  const matches = (c?: Citation) =>
    c?.document_id === filingDocument &&
    c.pdf_page === page &&
    (!version || c.source_version === version);
  const source = matches(candidate) ? candidate : undefined;
  const pageSource = rows.flatMap((r) => r.citations).find(matches);
  if (!originalReady) return <h1 tabIndex={-1}>Original source</h1>;
  if (read.failed || read.notFound)
    return (
      <>
        <h1 tabIndex={-1}>Original source</h1>
        <p role="alert">
          Couldn’t load the source citation <button onClick={read.retry}>Try again</button>
        </p>
      </>
    );
  if (!pageSource) return <h1 tabIndex={-1}>Original source</h1>;
  const locator =
    (source && row && read.data?.original?.row_locators[row]) ||
    source?.locator ||
    (page === 4
      ? 'Schedule A1-CR, contributions received'
      : 'Schedule B3, independent expenditures');
  const link = source && row ? filingRowPath(source, row) : heldSourcePath(pageSource);
  if (!link) return null;
  const schedule = page === 4 ? 'Schedule A1-CR' : 'Schedule B3';
  const heading =
    schedule +
    ' · PDF page ' +
    page +
    (read.data?.original?.page_count ? ' of ' + read.data.original.page_count : '');
  const citation = `${pageSource.source}, registration 41047. Jan 1 – Sep 20, 2022, original filing. ${heading}. ${locator}. Alethical.AI (sign-in required): ${new URL(link, window.location.origin).href}`;
  async function copy() {
    try {
      await navigator.clipboard.writeText(citation);
      setCopied(citation);
      setFailed('');
    } catch {
      setFailed(citation);
    }
  }
  return (
    <>
      <h1 tabIndex={-1}>{heading}</h1>
      <div className="filing-original-citation">
        <strong>{pageSource.source}</strong>
        <p>{locator}</p>
        <button type="button" className="f-btn f-btn-secondary" onClick={copy}>
          Copy citation
        </button>
        <span role="status">{copied === citation ? 'Citation copied' : ''}</span>
        {failed === citation && (
          <label>
            Copy this citation
            <textarea readOnly value={citation} onFocus={(e) => e.currentTarget.select()} />
          </label>
        )}
      </div>
    </>
  );
}
