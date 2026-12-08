import type { ReactNode } from 'react';

import { useRead } from '../api/read';
import { returnTarget, withFrom } from '../returnContext';
import { Link, useLocation } from '../router';
import { hrefFor, isBuilt, type RouteMatch } from '../routes';
import { useAddressState } from '../ui/addressState';
import { Refused, type Option } from '../ui/controls';
import { ResearchFilterPanel } from '../investigation/ResearchFilterPanel';
import { nameDiscoveryRank } from '../ui/nameDiscovery';
import { BackLink, LoadingLine, SourcesAndUpdates, WithArrow } from '../ui/parts';
import {
  billCode,
  billPath,
  chamberName,
  dayLabel,
  isVoteId,
  together,
  votePath,
  type BillDetail,
  type RollCallRecord,
  type ServedVote,
  type VoteRecord,
} from './legislationRecords';
import './legislation.css';

/** Each recorded vote value in reader words, in the order the filters show them. */
const RECORDED: ReadonlyArray<{ value: string; label: string }> = [
  { value: 'yes', label: 'Yes' },
  { value: 'no', label: 'No' },
  { value: 'absent', label: 'Absent' },
  { value: 'excused', label: 'Excused' },
  { value: 'present', label: 'Present' },
  { value: 'abstain', label: 'Abstain' },
];

export function recordedLabel(value: string): string {
  return RECORDED.find((item) => item.value === value)?.label ?? value;
}

export interface Tally {
  label: string;
  /** The printed count, or "Not recorded". */
  value: string;
}

const NOT_RECORDED = 'Not recorded';

/**
 * The 4 drawn tallies: Yes, No, Absent, Excused. Yes and No are read from the
 * official record. Absent and Excused are never read from it: the vote loader
 * (alethical/pipeline/votes.py) stores only the Yes and No counts and names, so
 * those columns hold the database's default 0, not a stated zero. They keep
 * their drawn place and read "Not recorded" (rule 12: missing is never zero).
 */
export function rollTallies(vote: ServedVote): Tally[] {
  const count = (value: number | null | undefined) =>
    typeof value === 'number' ? value.toLocaleString('en-US') : NOT_RECORDED;
  return [
    { label: 'Yes', value: count(vote.yes_count) },
    { label: 'No', value: count(vote.no_count) },
    { label: 'Absent', value: NOT_RECORDED },
    { label: 'Excused', value: NOT_RECORDED },
  ];
}

/** The filter choices: All, then each value at least 1 member is recorded as. */
export function recordedFilters(records: VoteRecord[]): Option<string>[] {
  const held = new Set(records.map((record) => record.vote_value));
  return [
    { value: 'all', label: 'All' },
    ...RECORDED.filter((item) => held.has(item.value)).map((item) => ({
      value: item.value,
      label: item.label,
    })),
  ];
}

export function matchingMembers(
  records: VoteRecord[],
  recorded: string,
  query: string,
  party = '',
) {
  const q = query.trim().toLowerCase();
  return records
    .filter(
      (record) =>
        (recorded === 'all' || record.vote_value === recorded) &&
        (!party || record.party === party),
    )
    .map((record, index) => {
      const district = record.district?.trim().toLowerCase();
      const rank =
        !q || (district && (district.includes(q) || `district ${district}`.includes(q)))
          ? 1
          : nameDiscoveryRank(record.legislator_name ?? '', q);
      return { record, index, rank };
    })
    .filter(({ rank }) => rank > 0)
    .sort((left, right) => left.rank - right.rank || left.index - right.index)
    .map(({ record }) => record);
}

/** "www.senate.mn" from the roll call's own record address. */
function sourceHost(url: string | null | undefined): string | null {
  try {
    return url ? new URL(url).host : null;
  } catch {
    return null;
  }
}

/**
 * Roll call (Vote drawing): 1 recorded motion with its exact wording, date,
 * recorded result and members. The server reads a roll call by its own id
 * (`/votes/{id}`), which names its bill, so the address needs nothing else; an
 * older link's `?bill=` is carried along untouched and never read.
 */
export function RollCall({ match }: { match: RouteMatch }) {
  const id = match.params.id ?? '';
  const location = useLocation();
  const here = location.pathname + location.search;
  const [address, setAddress] = useAddressState({ recorded: 'all', party: '', q: '' });
  const read = useRead<RollCallRecord>(isVoteId(id) ? votePath(id) : null);
  const vote: ServedVote | null = read.data;
  const billId = read.data?.bill_id ?? '';
  // With no earlier page in the address, the drawing's named parents: the
  // bill's Votes tab once the roll call names its bill, else Legislation.
  const back =
    returnTarget(location.search) ??
    (billId && isBuilt('bill')
      ? {
          to: hrefFor('bill', { id: billId }, { tab: 'votes' }),
          name: 'Bill votes',
        }
      : isBuilt('legislation')
        ? { to: hrefFor('legislation'), name: 'Legislation' }
        : null);
  // The bill's own read, for its title and update date; the same address the
  // bill page reads, so returning to it shows the bill at once.
  const bill = useRead<BillDetail>(billId ? billPath(billId) : null);

  if (!isVoteId(id) || read.notFound) {
    return (
      <Frame back={back}>
        <section className="f-card lg-unavailable">
          <h1 tabIndex={-1} className="lg-unavailable-title">
            This record is no longer available
          </h1>
          <p>
            No roll call with this reference is in the current copy. Open the bill’s Votes tab for
            the recorded roll calls.
          </p>
        </section>
      </Frame>
    );
  }
  if (read.loading) {
    return (
      <Frame back={back}>
        <LoadingLine>Loading…</LoadingLine>
      </Frame>
    );
  }
  if (!vote) {
    return (
      <Frame back={back}>
        <Refused onRetry={read.retry} retrying={read.pending}>
          Couldn’t load this roll call
        </Refused>
      </Frame>
    );
  }

  const records = vote.records ?? [];
  const filters = recordedFilters(records);
  const recorded = filters.some((item) => item.value === address.recorded)
    ? address.recorded
    : 'all';
  const parties = [
    ...new Set(records.flatMap((member) => (member.party ? [member.party] : []))),
  ].sort();
  const party = parties.includes(address.party) ? address.party : '';
  const members = matchingMembers(records, recorded, address.q, party);
  const code = billCode(null, null, billId);
  const chamber = chamberName(vote.chamber);
  const date = dayLabel(vote.occurred_at);
  const shortTitle = bill.data?.ai_analysis?.short_title?.trim() || null;
  const tallies = rollTallies(vote);
  const host = sourceHost(vote.official_url);
  const updatedDay = dayLabel(bill.data?.last_pulled_at);
  const sourceLine = [
    'Minnesota Legislature',
    host ?? 'revisor.mn.gov',
    updatedDay ? together(`Updated ${updatedDay}`) : null,
  ]
    .filter(Boolean)
    .join(' · ');
  const journal =
    chamber && date && /journal/i.test(vote.official_url ?? '')
      ? `. Journal of the ${chamber}, ${together(date)}`
      : '';
  const billHref = isBuilt('bill') ? withFrom(hrefFor('bill', { id: billId }), here) : null;

  return (
    <Frame
      back={back}
      sources={
        <SourcesAndUpdates>
          <p className="f-sources-line">
            {sourceLine}
            {journal}
          </p>
          {vote.official_url && (
            <a
              href={vote.official_url}
              target="_blank"
              rel="noopener noreferrer"
              className="f-dest f-sources-link"
            >
              <span>
                <WithArrow>Official source website</WithArrow>
              </span>
              <span className="f-visually-hidden"> (opens in a new tab)</span>
            </a>
          )}
        </SourcesAndUpdates>
      }
    >
      <header className="bl-header">
        <div className="bl-tags">
          <span className="rc-tag">ROLL CALL</span>
          {code &&
            (billHref ? (
              <Link to={billHref} className="f-code bl-companion">
                {code}
              </Link>
            ) : (
              <span className="f-code">{code}</span>
            ))}
          <span className="bl-session">{[chamber, date].filter(Boolean).join(' · ')}</span>
        </div>
        <h1 tabIndex={-1} className="f-page-title bl-title">
          {vote.motion_text?.trim() || 'Roll call'}
        </h1>
        {shortTitle && <p className="rc-bill-title">{shortTitle}</p>}
      </header>

      <div className="bl-layout rc-layout">
        <section aria-labelledby="members-heading" className="bl-main">
          <div className="f-card">
            <div className="rc-result-head">
              <span className="rc-result">
                Recorded result · {vote.result_text?.trim() || 'Not held in this copy'}
              </span>
              <span className="bl-meta-inline">
                {records.length.toLocaleString('en-US')} members recorded
              </span>
            </div>
            <dl className="rc-tallies" data-count={tallies.length}>
              {tallies.map((tally) => (
                <div key={tally.label} className="rc-tally">
                  <dt>{tally.label}</dt>
                  <dd data-missing={tally.value === NOT_RECORDED || undefined}>{tally.value}</dd>
                </div>
              ))}
            </dl>
            <p className="bl-meta">
              Only what the Legislature’s record states is shown. Members not recorded are not
              inferred absent. A vote result differs from the bill’s eventual status.
            </p>
          </div>

          <div className="rc-members-head">
            <h2 id="members-heading" className="f-section-title">
              Members
            </h2>
          </div>
          <div className="inv-controls">
            <label className="rc-search">
              <span className="f-visually-hidden">Search members</span>
              <input
                type="search"
                className="f-field rc-search-field"
                value={address.q}
                onChange={(event) => setAddress({ q: event.target.value })}
                placeholder="Search members"
                autoComplete="off"
              />
            </label>
            <ResearchFilterPanel clear={() => setAddress({ recorded: 'all', party: '' })}>
              <label>
                Recorded as
                <select value={recorded} onChange={(e) => setAddress({ recorded: e.target.value })}>
                  {filters.map((f) => (
                    <option key={f.value} value={f.value}>
                      {f.value === 'all' ? 'Any' : f.label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Party as recorded
                <select value={party} onChange={(e) => setAddress({ party: e.target.value })}>
                  <option value="">Any party</option>
                  {parties.map((p) => (
                    <option key={p} value={p}>
                      {p}
                    </option>
                  ))}
                </select>
              </label>
            </ResearchFilterPanel>
          </div>
          <p>
            {members.length.toLocaleString('en-US')} of {records.length.toLocaleString('en-US')}{' '}
            members
          </p>
          {members.length === 0 ? (
            <div className="f-empty-box rc-none">No recorded member matches that</div>
          ) : (
            <>
              <div role="table" aria-label="Members" className="rc-table">
                <div role="row" className="rc-row rc-row-head">
                  <span role="columnheader">MEMBER</span>
                  <span role="columnheader">DISTRICT</span>
                  <span role="columnheader">PARTY</span>
                  <span role="columnheader">RECORDED</span>
                </div>
                {members.map((member) => (
                  <MemberRow key={member.legislator_id} member={member} here={here} />
                ))}
              </div>
              <p className="f-section-note lg-note">
                District and party come from held service records for the vote date. A member’s
                record here is a vote on one motion, never a position or an opinion. Names link only
                where a legislator record is confirmed.
              </p>
            </>
          )}
        </section>
      </div>
    </Frame>
  );
}

function MemberRow({ member, here }: { member: VoteRecord; here: string }) {
  const name = member.legislator_name?.trim() || null;
  const href =
    name && member.legislator_id && isBuilt('legislator')
      ? withFrom(hrefFor('legislator', { id: member.legislator_id }), here)
      : null;
  return (
    <div role="row" className="rc-row">
      <span role="cell" className="rc-name">
        {href ? (
          <Link to={href} className="bl-name-link">
            {name}
          </Link>
        ) : (
          <span className={name ? 'bl-name' : 'bl-muted'}>{name ?? 'Not held in this copy'}</span>
        )}
      </span>
      <span role="cell" className={member.district ? 'rc-district' : 'rc-district bl-muted'}>
        {member.district?.trim() ? `District ${member.district.trim()}` : 'District not recorded'}
      </span>
      <span role="cell" className={member.party ? 'rc-party' : 'rc-party bl-muted'}>
        {member.party?.trim() || 'Party not recorded'}
      </span>
      <span role="cell" className="rc-vote">
        {recordedLabel(member.vote_value)}
      </span>
    </div>
  );
}

function Frame({
  back,
  sources,
  children,
}: {
  back: { to: string; name: string } | null;
  /** "Sources and updates", only once the record is shown. */
  sources?: ReactNode;
  children: ReactNode;
}) {
  return (
    <main id="main" className="f-page f-record-page bl-page">
      <div className="f-content">
        {back && <BackLink to={back.to} name={back.name} />}
        {children}
      </div>
      {sources}
    </main>
  );
}
