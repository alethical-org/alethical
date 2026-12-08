import { publicCopyHref, citationAction } from '../sourceLinks';
import { hrefFor } from '../routes';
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
  type ReportDetail,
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
export function scopeText(context: InvestigationContext, report?: ReportDetail) {
  const s = context.scope;
  const parts: string[] = [];
  function add(name: string, value: unknown) {
    if ((typeof value === 'string' && value.trim()) || typeof value === 'number')
      parts.push(name + ': ' + value);
  }
  function words(value: unknown) {
    return typeof value === 'string' ? value.replaceAll('-', ' ').replaceAll('_', ' ') : '';
  }
  if ('displayed_query' in s) {
    const details = [s.displayed_query, ...(Array.isArray(s.filter_values) ? s.filter_values : [])];
    return details.filter((v): v is string => typeof v === 'string' && !!v).join(' · ');
  }
  if (s.kind === 'payee') add('Payee as filed', s.term);
  if (s.kind === 'purpose') add('Filed purpose', s.term);
  if (s.kind === 'vendor_names') add('Vendor name', s.term);
  if (s.kind === 'vendor_combined') add('Vendor as filed', s.term);
  if (s.kind === 'printed_payments') {
    add('Name as reported', s.name);
    add('Role', words(s.role));
    add('Filer registration', s.filer);
  }
  if (s.kind === 'race_payments') {
    if (typeof s.election_key === 'string') {
      const [, year, month, day, kind] = s.election_key.split('-');
      if (kind) parts.push(`Minnesota ${kind} election · ${year}-${month}-${day}`);
    }
    const categories: Record<string, string> = {
      PCF: 'Political committees and funds',
      PTU: 'Party units',
      other: 'Other filed spender types',
    };
    if (typeof s.spender_type === 'string' && categories[s.spender_type])
      parts.push(categories[s.spender_type]);
    if (typeof s.direction === 'string')
      parts.push(s.direction === 'unknown' ? 'Position not specified' : s.direction);
    parts.push(
      s.scope === 'outside_reviewed_period'
        ? 'Outside checked account dates'
        : 'Within checked account dates',
    );
  }
  if (s.kind === 'advertising') {
    const names: Record<string, string> = {
      committee: 'Committee’s own advertising expenses',
      independent: 'Independent ads paid for by this committee',
      about: 'Outside ads about this committee',
      gifts: 'In-kind advertising',
      orders: 'Orders and invoices',
    };
    if (typeof s.group === 'string' && names[s.group]) parts.push(names[s.group]);
  }
  if (s.kind === 'filing_flow') {
    const source = report?.findings.find(
      (finding) =>
        finding.kind === 'filing_flow' &&
        (context.id ? finding.context_ids.includes(context.id) : report.contexts.length === 1),
    );
    if (source?.fields.period_start && source.fields.period_end) {
      const period =
        day(String(source.fields.period_start)) + ' to ' + day(String(source.fields.period_end));
      add(source.fields.amendment_index === 0 ? 'Original filing period' : 'Filing period', period);
    }
  }
  if (s.kind === 'research') {
    const topics: Record<string, string> = {
      pcr: 'PCR program',
      bills: 'Legislation',
    };
    add('Research topic', topics[String(s.topic)] ?? words(s.topic));
    add('Records', words(s.tab));
    add('Search', s.q);
    add('Account type', words(s.account_type));
    if (s.doctype && s.doctype !== 'all')
      add('Document type', s.doctype === 'orders' ? 'Orders and contracts' : words(s.doctype));
    if (s.pdf_only) parts.push('Has filing PDF');
  }
  if (s.kind === 'race_watch') {
    add('Race', s.race);
    add('Earlier filing cutoff', s.baseline);
    add('Later filing cutoff', s.comparison);
  }
  if (s.kind === 'role_records') {
    add('Records', words(s.view));
    add('Search', s.q);
    add('Person', s.person);
    add('Role', s.role);
    add('Committee registration', s.committee);
    add('Jurisdiction', s.jurisdiction);
    add('Filing cutoff', s.cutoff);
    if (s.view === 'connections') parts.push(s.during ? 'During service' : 'Any time');
    if (s.view === 'transfers') add('Transfers', s.direction);
  }
  if (s.kind === 'payee' || s.kind === 'purpose') {
    add('Record type', 'Campaign expenditures');
    if (!s.year) {
      parts.push('All filing years');
      const partial = report?.evidence_sets?.some((set) =>
        (set.context_ids ?? [set.context_id]).includes(context.id ?? ''),
      );
      if (report && !partial) {
        const years = new Set<string>();
        for (const finding of report.findings) {
          const belongs = context.id
            ? finding.context_ids.includes(context.id)
            : report.contexts.length === 1;
          const year = String(finding.fields.filing_year ?? '');
          if (belongs && /^\d{4}$/.test(year)) years.add(year);
        }
        if (years.size)
          add(
            (years.size === 1 ? 'Filing year' : 'Filing years') + ' in saved findings',
            [...years].sort().join(', '),
          );
      }
    }
  }
  add('Filing year', s.year);
  add('Payer registration', s.payer);
  add('Committee registration', s.registration);
  return parts.join(' · ');
}
export function repeatsTitle(title: string, question: string) {
  const normalize = (value: string) =>
    value
      .trim()
      .replace(/[?!.]+$/, '')
      .toLocaleLowerCase();
  return normalize(title) === normalize(question);
}
export function meaningfulTrail(context: InvestigationContext) {
  return context.trail.filter(
    (t) => !['/', '/home'].includes(t.path) && t.path !== context.position,
  );
}
export function LocalLink({
  path,
  children,
  from = true,
  className,
  ariaLabel,
}: {
  path: string;
  children: ReactNode;
  from?: boolean;
  className?: string;
  ariaLabel?: string;
}) {
  const loc = useLocation(),
    url = local(path);
  return url ? (
    <Link
      className={className}
      aria-label={ariaLabel}
      to={from ? withFrom(url, loc.pathname + loc.search) : url}
    >
      {children}
    </Link>
  ) : (
    <>{children}</>
  );
}
export function WorkspaceRow({
  path,
  name,
  detail,
  trailing,
}: {
  path: string;
  name: string;
  detail?: string;
  trailing?: ReactNode;
}) {
  return (
    <LocalLink path={path} className="wk-entry">
      <span className="wk-entry-text">
        <span className="wk-entry-name">{name}</span>
        {detail && <span className="wk-entry-detail">{detail}</span>}
      </span>
      {trailing && <span className="wk-entry-meta">{trailing}</span>}
    </LocalLink>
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
  empty: ReactNode;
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
                className="f-btn f-btn-secondary"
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
export function heldSourcePath(c: Citation) {
  return c.document_id
    ? hrefFor(
        'source-document',
        { id: c.document_id },
        {
          page: String(c.pdf_page ?? c.page ?? 1),
          version: c.source_version ?? null,
        },
      )
    : publicCopyHref(c.approved_copy_url, c.pdf_page ?? c.page);
}
export function sourceReaderUrl(c: Citation) {
  const path = heldSourcePath(c);
  return path
    ? new URL(path, window.location.origin).href
    : (external(c.original_url) ?? external(c.source_url));
}
export function retrievalLine(c: Citation) {
  if (!c.retrieved_at) return 'Retrieval date not recorded';
  const sourceKind =
    c.document_id || (c.original_url && !c.approved_copy_url)
      ? 'Original retrieved'
      : /\bdownload\b/i.test(c.locator ?? '') || /\.csv(?:[?#]|$)/i.test(c.source_url ?? '')
        ? 'Download retrieved'
        : 'Retrieved';
  return sourceKind + ' ' + day(c.retrieved_at);
}
export function Source({
  citation: c,
  primaryHref,
}: {
  citation: Citation;
  primaryHref?: string | null;
}) {
  const url = external(c.source_url),
    localPath = heldSourcePath(c),
    original = external(c.original_url),
    page = c.pdf_page ?? c.page;
  return (
    <div className="wk-source">
      {url && url !== primaryHref ? (
        <a href={url} target="_blank" rel="noreferrer">
          {c.source}
          {c.link_purpose === 'View source directory' ? ' · View source directory' : ''}
        </a>
      ) : (
        <strong>{c.source}</strong>
      )}
      <div>
        {[page ? 'Page ' + page : '', c.locator, retrievalLine(c)].filter(Boolean).join(' · ')}
      </div>
      {localPath
        ? localPath !== primaryHref && (
            <LocalLink path={localPath}>
              {citationAction(c, 'Open original')}
              {page ? ' · page ' + page : ''}
            </LocalLink>
          )
        : original &&
          original !== url &&
          original !== primaryHref && (
            <a href={original} target="_blank" rel="noreferrer">
              Open original
            </a>
          )}
    </div>
  );
}
