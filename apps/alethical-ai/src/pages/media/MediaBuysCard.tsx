import { useId, useState } from 'react';

import { useResearchSession } from '../../auth/session';
import { useRead } from '../../api/read';
import { Link, useLocation } from '../../router';
import { withFrom } from '../../returnContext';
import { isBuilt } from '../../routes';
import { Refused } from '../../ui/controls';
import { Arrow, LoadingLine } from '../../ui/parts';
import { publicCopyHref } from '../../sourceLinks';
import { day, fileHref, mediaPath } from './shared';
import type { Connected, FileRow } from './types';
import './media.css';

/** The record kinds the server can list connected TV station files for. */
export type MediaBuysKind =
  | 'committee'
  | 'candidate'
  | 'principal'
  | 'election'
  | 'race'
  | 'name'
  | 'person'
  | 'legislator'
  | 'organization';

/** The server's title for a candidacy's files that print the candidate's name
 * (`connected` in alethical/api/services/tv_ads.py), and the drawing's words for
 * that group (settled wording row 18). */
const NAMED_GROUP = 'Station files that name this candidate';
export const NAMED_TITLE = 'TV station files that name this candidate';

/** The race card's target: the campaign-money contest a checked election names,
 * exactly as the server compares it (`money_context`: the register's office and
 * district, and the election year). */
export function raceTarget(office: string, district: string | null, year: number): string {
  return JSON.stringify({ office, district, year });
}

interface CardGroup {
  key: string;
  title: string;
  files: FileRow[];
}

/**
 * The groups as the card prints them. Every row the server lists sits in a group
 * with its role line (its flat `files` list repeats them without one). Candidate
 * and legislator groups, and a person's committee groups, carry titles. A person's
 * named files carry a candidate title only when their loaded profile holds a
 * candidacy. A legislator's title names the service record, not a candidacy.
 * A race's groups are named by their election
 * stage, which each row's role line already prints.
 */
export function cardGroups(
  kind: MediaBuysKind,
  data: Connected,
  personIsCandidate = false,
): CardGroup[] {
  const titled = kind === 'candidate' || kind === 'legislator' || kind === 'person';
  const namedTitle =
    kind === 'legislator'
      ? 'TV station files that name this legislator'
      : kind !== 'person' || personIsCandidate
        ? NAMED_TITLE
        : '';
  const groups = data.groups
    .filter((group) => group.files.length > 0)
    .map((group, index) => {
      const named =
        group.kind === 'named' ||
        (group.kind == null && (group.label === NAMED_GROUP || group.label === NAMED_TITLE));
      return {
        key: `${index}-${group.label}`,
        named,
        title: !titled ? '' : named ? namedTitle : group.label,
        files: group.files,
      };
    });
  return [...groups.filter((group) => !group.named), ...groups.filter((group) => group.named)].map(
    ({ key, title, files }) => ({ key, title, files }),
  );
}

function Row({ row, here }: { row: FileRow; here: string }) {
  const lead = row.kind
    ? `${row.station} ${row.kind.toLowerCase()}`
    : `${row.station} ${row.label}`;
  const { canEdit } = useResearchSession();
  const approved = publicCopyHref(row.approved_copy_url, row.page);
  const destination = canEdit ? fileHref(row.key, row.version_id, row.page ?? undefined) : approved;
  const description = (
    <span>
      <span className="mb-link-name mb-buys-lead">
        <span>{lead} ·</span>
        <span className="f-nowrap">
          {row.uploaded_at ? day(row.uploaded_at) : 'upload date not given'}
        </span>
      </span>
      {!canEdit && approved && <span className="mb-link-note">Open public copy</span>}
      {row.role && <span className="mb-link-note">{row.role}</span>}
    </span>
  );
  return (
    <li>
      {destination ? (
        <Link className="mb-link-row" to={withFrom(destination, here)}>
          {description}
          <Arrow />
        </Link>
      ) : (
        description
      )}
    </li>
  );
}

/** The person a Campaign Finance Board candidate committee is named for, in the
 * order station files print it ("Putnam, Aric Senate Committee" → "Aric Putnam"),
 * or null for any other committee name. Only a search term, never an identity. */
export function committeePersonName(name: string): string | null {
  const match = /^\s*([^,]+),\s*([^\s,]+)\s.*\bcommittee\s*$/i.exec(name);
  return match ? `${match[2]} ${match[1].trim()}` : null;
}

/**
 * The people a candidate record names. A governor ticket is recorded as
 * "Lisa Demuth and Ryan Wilson", a phrase no station file prints, so each
 * person is searched for on their own.
 */
export function ticketPersonNames(name: string): string[] {
  return name
    .split(/\s+and\s+/i)
    .map((part) => part.trim())
    .filter(Boolean);
}

interface NameSearch {
  total: number;
  capped?: boolean;
  page_size?: number;
  rows: FileRow[];
}

const TEXT_MATCH = /^Matched the file text, page (\d+)$/;

/** Why a held file matched the name, in the reader's words. */
export function leadReason(row: FileRow): string {
  const label = row.match_label ?? '';
  const excerpt = (row.excerpt ?? '').replace(/\s+/g, ' ').trim();
  const page = TEXT_MATCH.exec(label);
  if (page) return excerpt ? `Page ${page[1]}: ${excerpt}` : `Page ${page[1]} prints the name`;
  if (label === 'Matched the file name') return 'The file name prints the name';
  if (label === 'Matched the folder label') {
    return excerpt
      ? `Filed in the station ${excerpt.replace(/^Folder/, 'folder')}`
      : 'Filed in a station folder with the name';
  }
  return [label, excerpt].filter(Boolean).join(': ');
}

function LeadRow({ row, here }: { row: FileRow; here: string }) {
  const page = TEXT_MATCH.exec(row.match_label ?? '');
  const to = fileHref(row.key, row.version_id, page ? Number(page[1]) : undefined);
  return (
    <li>
      <Link className="mb-link-row" to={withFrom(to, here)}>
        <span>
          <span className="mb-link-name mb-buys-lead">
            <span>
              {row.station} {row.label} ·
            </span>
            <span className="f-nowrap">
              {row.uploaded_at ? day(row.uploaded_at) : 'upload date not given'}
            </span>
          </span>
          <span className="mb-link-note">{leadReason(row)}</span>
        </span>
        <Arrow />
      </Link>
    </li>
  );
}

const namePath = (q: string, page: number) =>
  mediaPath(['browse'], { tab: 'folders', q, page: page > 1 ? page : undefined });
const isNameSearch = (data: NameSearch | null) =>
  !!data && Array.isArray(data.rows) && Number.isFinite(data.total);

/** A later page of the name search, read only once the reader asks for it. */
function MoreLeads({ q, page, here }: { q: string; page: number; here: string }) {
  const read = useRead<NameSearch>(namePath(q, page), { acceptData: isNameSearch });
  if (read.data) {
    return (
      <>
        {read.data.rows.map((row) => (
          <LeadRow key={row.key} row={row} here={here} />
        ))}
      </>
    );
  }
  if (read.failed || read.notFound) {
    return (
      <li>
        <Refused onRetry={read.retry} retrying={read.pending}>
          Couldn’t load more station files
        </Refused>
      </li>
    );
  }
  return (
    <li>
      <LoadingLine>Loading…</LoadingLine>
    </li>
  );
}

/**
 * Held station files whose name, folder or machine-read text prints this name.
 * Nobody has checked them: a printed name does not say who bought an ad, who it
 * is about, or that it aired or was paid for, so they stay apart from checked
 * connections and never count as one.
 */
function NameLeads({ q, here }: { q: string; here: string }) {
  const { canEdit } = useResearchSession();
  const [pages, setPages] = useState(1);
  const read = useRead<NameSearch>(canEdit ? namePath(q, 1) : null, {
    acceptData: isNameSearch,
  });
  const data = read.data;
  const size = data?.page_size ?? 12;
  const shown = data ? Math.min(data.total, pages * size) : 0;
  return (
    <div className="mb-buys-group">
      <h3>Not checked: station files that print “{q}”</h3>
      <p className="mb-card-line">
        A printed name does not show who bought an ad, or that it aired or was paid for
      </p>
      {!canEdit && (
        <p className="mb-card-empty">Your account can’t search the original station files</p>
      )}
      {canEdit && read.loading && !data && (
        <LoadingLine>{`Searching station files for “${q}”…`}</LoadingLine>
      )}
      {canEdit && (read.failed || read.notFound) && !data && (
        <Refused onRetry={read.retry} retrying={read.pending}>
          Couldn’t search TV station files for “{q}”
        </Refused>
      )}
      {data && data.total === 0 && (
        <p className="mb-card-empty">No held station file prints “{q}”</p>
      )}
      {data && data.total > 0 && (
        <>
          <ul className="mb-link-list">
            {data.rows.map((row) => (
              <LeadRow key={row.key} row={row} here={here} />
            ))}
            {Array.from({ length: pages - 1 }, (_, index) => (
              <MoreLeads key={index + 2} q={q} page={index + 2} here={here} />
            ))}
          </ul>
          <p className="mb-card-line">
            Showing {shown.toLocaleString('en-US')} of {data.capped ? 'more than ' : ''}
            {data.total.toLocaleString('en-US')} matching files
          </p>
          {shown < data.total && (
            <button
              type="button"
              className="f-btn f-btn-secondary f-btn-small mb-buys-more"
              onClick={() => setPages((count) => count + 1)}
            >
              Show more
            </button>
          )}
        </>
      )}
    </div>
  );
}

/**
 * Media buys on a record's own page (Media Buys Card drawing): the TV station
 * files with a checked connection to this record, each at its exact version.
 * With a `searchName`, the held files that print that name follow, marked not
 * checked. TV station files are not part of any money total. Shown only once
 * the TV station file page is built.
 */
export function MediaBuysCard({
  kind,
  target,
  name,
  searchName,
  personIsCandidate = false,
}: {
  kind: MediaBuysKind;
  target: string;
  name: string;
  searchName?: string | readonly string[] | null;
  personIsCandidate?: boolean;
}) {
  const location = useLocation();
  const heading = useId();
  const searchNames = [
    ...new Set(
      (typeof searchName === 'string' ? [searchName] : (searchName ?? []))
        .map((q) => q.trim())
        .filter(Boolean),
    ),
  ];
  const here = location.pathname + location.search;
  const built = isBuilt('station-file');
  const read = useRead<Connected>(built ? mediaPath(['connections'], { kind, target }) : null, {
    // An answer without its 2 lists is a failed read, never an empty card.
    acceptData: (data) => Array.isArray(data?.files) && Array.isArray(data?.groups),
  });
  if (!built) return null;
  const data = read.data;
  const groups = data ? cardGroups(kind, data, personIsCandidate) : [];
  return (
    <section aria-labelledby={heading} className="mb-card mb-buys-card">
      <h2 id={heading}>Media buys</h2>
      <p className="mb-card-line">KSTP-TV, KARE and KMSP-TV station files, not in money totals</p>
      {read.loading && !data && (
        <div className="mb-buys-group">
          <LoadingLine>Loading…</LoadingLine>
        </div>
      )}
      {(read.failed || read.notFound) && !data && (
        <div className="mb-buys-group">
          <Refused onRetry={read.retry} retrying={read.pending}>
            Couldn’t load TV station files
          </Refused>
        </div>
      )}
      {data && groups.length === 0 && (
        <p className="mb-card-empty">No TV station files have a checked connection to {name}</p>
      )}
      {groups.map((group) => (
        <div key={group.key} className="mb-buys-group">
          {group.title && <h3>{group.title}</h3>}
          <ul className="mb-link-list">
            {group.files.map((row) => (
              <Row key={row.key} row={row} here={here} />
            ))}
          </ul>
        </div>
      ))}
      {searchNames.map((q) => (
        <NameLeads key={q} q={q} here={here} />
      ))}
    </section>
  );
}
