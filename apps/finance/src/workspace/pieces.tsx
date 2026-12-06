import { useState, type ReactNode } from 'react';
import type { Read } from '../api/read';
import { Link, useLocation } from '../router';
import { safeFrom, withFrom } from '../returnContext';
import {
  collectionPath,
  useWorkspace,
  type Collection,
  type Citation,
  type InvestigationContext,
} from './api';

export function day(iso: string | null | undefined) {
  if (!iso) return '';
  const date = new Date(iso.length === 10 ? iso + 'T12:00:00Z' : iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    timeZone: iso.length === 10 ? 'UTC' : 'America/Chicago',
  });
}
export function local(path: string) {
  return safeFrom(path) ?? null;
}
export function external(url: string | null | undefined) {
  if (!url) return null;
  try {
    const u = new URL(url);
    return ['https:', 'http:'].includes(u.protocol) ? u.href : null;
  } catch {
    return null;
  }
}
export function scopeText(context: InvestigationContext) {
  const values = Object.entries(context.scope).filter(
    ([key, v]) =>
      !['kind', 'release', 'source_version', 'q', 'question', 'sort', 'offset', 'limit'].includes(
        key,
      ) && ['string', 'number', 'boolean'].includes(typeof v),
  );
  return values.map(([key, value]) => key.replaceAll('_', ' ') + ' ' + String(value)).join(' · ');
}
export function LocalLink({
  path,
  children,
  from = true,
}: {
  path: string;
  children: ReactNode;
  from?: boolean;
}) {
  const loc = useLocation(),
    url = local(path);
  return url ? (
    <Link to={from ? withFrom(url, loc.pathname + loc.search) : url}>{children}</Link>
  ) : (
    <>{children}</>
  );
}
export function Load<T>({
  read,
  children,
  missing = 'This record is not held',
}: {
  read: Read<T>;
  children: (value: T) => ReactNode;
  missing?: string;
}) {
  if (read.notFound) return <p role="status">{missing}</p>;
  if (read.failed && !read.data)
    return (
      <p role="alert">
        Couldn’t load this view{' '}
        <button type="button" className="wk-text" onClick={read.retry}>
          Try again
        </button>
      </p>
    );
  if (!read.data) return <p role="status">Loading…</p>;
  return (
    <>
      {children(read.data)}
      {read.failed && (
        <p role="alert">
          Couldn’t refresh this view{' '}
          <button type="button" onClick={read.retry}>
            Try again
          </button>
        </p>
      )}
    </>
  );
}
export function Paged<T extends { id: string }>({
  resource,
  filters = {},
  empty,
  render,
}: {
  resource: string;
  filters?: Record<string, string>;
  empty: string;
  render: (item: T) => ReactNode;
}) {
  const [before, setBefore] = useState<T[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const read = useWorkspace<Collection<T>>(collectionPath(resource, cursor, filters));
  const items = [
    ...new Map([...before, ...(read.data?.items ?? [])].map((i) => [i.id, i])).values(),
  ];
  return (
    <>
      <ul className="wk-list">
        {items.map((i) => (
          <li key={i.id}>{render(i)}</li>
        ))}
      </ul>
      <Load read={read}>
        {(page) => (
          <>
            {!items.length && <p>{empty}</p>}
            {page.next_cursor && (
              <button
                type="button"
                className="f-btn-secondary"
                onClick={() => {
                  setBefore(items);
                  setCursor(page.next_cursor);
                }}
              >
                Show more
              </button>
            )}
          </>
        )}
      </Load>
    </>
  );
}
export function Source({ citation: c }: { citation: Citation }) {
  const url = external(c.source_url),
    original = external(c.original_url),
    label = [c.source, c.locator].filter(Boolean).join(' · ');
  return (
    <div className="wk-source">
      {url ? (
        <a href={url} target="_blank" rel="noreferrer">
          {label}
        </a>
      ) : (
        label
      )}
      {c.retrieved_at && <span> · Retrieved {day(c.retrieved_at)}</span>}
      {c.document_id && (
        <>
          {' '}
          ·{' '}
          <LocalLink
            path={
              '/research/documents/' +
              encodeURIComponent(c.document_id) +
              '?page=' +
              (c.pdf_page ?? c.page ?? 1)
            }
          >
            Open original{c.pdf_page ? ' · page ' + c.pdf_page : ''}
          </LocalLink>
        </>
      )}
      {original && original !== url && !c.document_id && (
        <>
          {' '}
          ·{' '}
          <a href={original} target="_blank" rel="noreferrer">
            Open original
          </a>
        </>
      )}
    </div>
  );
}
