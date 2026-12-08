import { hrefFor } from '../routes';
import type { ReactNode } from 'react';
import { Link, useLocation } from '../router';
import { withFrom } from '../returnContext';
import { useLiveSearch } from '../search/useLiveSearch';
import { formatDay } from '../ui/money';
import './accountResearch.css';

export const committeePage = (id: string, year?: number, tab?: string) => {
  return hrefFor('committee', { id }, { year: year ? String(year) : undefined, tab });
};
export function usd(value: string | number | null | undefined, exact = false) {
  if (value === null || value === undefined || value === '') return 'Not held';
  const number = Number(value);
  if (!Number.isFinite(number)) return 'Not held';
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: exact ? 2 : 0,
    maximumFractionDigits: exact ? 2 : 0,
  }).format(exact ? number : Math.trunc(number));
}
export const day = (v: string | null | undefined) => formatDay(v ?? null) || 'Not reported';
export function RecordLink({ to, children }: { to?: string | null; children: ReactNode }) {
  const location = useLocation();
  return to ? (
    <Link to={withFrom(to, location.pathname + location.search)}>{children}</Link>
  ) : (
    <>{children}</>
  );
}
export function FiledSource({ url, children }: { url?: string | null; children?: ReactNode }) {
  return url ? (
    <a href={url} target="_blank" rel="noreferrer">
      {children ?? 'View source'}
      <span className="f-visually-hidden"> (opens in a new tab)</span>
    </a>
  ) : null;
}
export function SearchNames({
  q,
  apply,
  label,
  placeholder,
}: {
  q: string;
  apply: (v: string) => void;
  label: string;
  placeholder?: string;
}) {
  const loc = useLocation();
  const [draft, change, now] = useLiveSearch(q, loc.pathname + loc.search, apply);
  return (
    <form
      className="acct-search"
      role="search"
      onSubmit={(e) => {
        e.preventDefault();
        now();
      }}
    >
      <label>
        {label}
        <input
          type="search"
          value={draft}
          name="q"
          placeholder={placeholder}
          onChange={(e) => change(e.target.value)}
        />
      </label>
      <button type="submit">Search</button>
      {draft && (
        <button type="button" onClick={() => now('')}>
          Clear search
        </button>
      )}
    </form>
  );
}
export function DataGrid({
  columns,
  rows,
}: {
  columns: string[];
  rows: { key: string; cells: ReactNode[] }[];
}) {
  return (
    <table className="acct-grid">
      <thead>
        <tr>
          {columns.map((c) => (
            <th key={c} scope="col">
              {c}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.key}>
            {r.cells.map((cell, i) => (
              <td key={columns[i]}>
                <span className="acct-cell-label" aria-hidden="true">
                  {columns[i]}
                </span>
                {cell}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
export function PageButtons({
  offset,
  more,
  onPage,
  limit = 25,
}: {
  offset: number;
  more: boolean;
  onPage: (n: number) => void;
  limit?: number;
}) {
  return offset || more ? (
    <nav className="acct-pager" aria-label="Result pages">
      <button type="button" disabled={!offset} onClick={() => onPage(Math.max(0, offset - limit))}>
        Previous
      </button>
      <button type="button" disabled={!more} onClick={() => onPage(offset + limit)}>
        Next
      </button>
    </nav>
  ) : null;
}
export function PreviousSearch({ query }: { query: string | null }) {
  if (query === null) return null;
  return (
    <p role="status">
      {query
        ? 'Showing previous results for “' + query + '”'
        : 'Showing previous unfiltered results'}
    </p>
  );
}

export function ReadStatus({
  failed,
  retry,
  loaded,
}: {
  failed: boolean;
  retry: () => void;
  loaded: boolean;
}) {
  if (failed)
    return (
      <div role="alert">
        These records couldn’t be loaded <button onClick={retry}>Try again</button>
      </div>
    );
  return loaded ? null : <p role="status">Loading records…</p>;
}
