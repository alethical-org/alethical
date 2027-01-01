import { DirectorySaveSearch } from '../workspace/SaveSearch';
import { ResearchFilterPanel } from '../investigation/ResearchFilterPanel';
import { ResearchAreaHeader } from '../investigation/ResearchAreaHeader';
import { RECORDS_CHANGED, useVersionedRead } from '../api/versionedRead';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { currentChamber, legislatorDistrictLine } from '@alethical/shared/legislatorProfile';
import { apiPath, useRead } from '../api/read';
import {
  PENDING_ROSTER_MESSAGE,
  UNCONFIRMED_51A,
  readableIncomingRoster,
  type IncomingLegislatorRoster,
} from '@alethical/shared/legislatorRosterViews';
import { IncomingLegislators } from './IncomingLegislators';
import { Link, navigate, useLocation } from '../router';
import { useLiveSearch } from '../search/useLiveSearch';
import { safeFrom, withFrom } from '../returnContext';
import { hrefFor, type RouteMatch } from '../routes';
import { useAddressState } from '../ui/addressState';
import { useBand } from '../ui/band';
import { Chips, ClearAll, Dropdown, Empty, LoadingRows, Refused, Updating } from '../ui/controls';
import { RecordMark } from '../ui/marks';
import { Arrow, Chevron, SourcesAndUpdates } from '../ui/parts';
import { candidateSeat, seatParts } from './seat';
import { dayLabel } from './legislationRecords';
import './people.css';
export { candidateSeat };

/** The candidate directory now lives alongside the races it describes. */
export function PeopleEntry({ match }: { match: RouteMatch }) {
  const location = useLocation();
  const query = location.searchParams;
  const target =
    match.route.name === 'candidates'
      ? hrefFor(
          'research-topic',
          { topic: 'elections' },
          {
            ...Object.fromEntries(query),
            tab: 'races-and-candidates',
            mode: 'candidates',
            year: query.get('year') || (query.get('scope') === 'past' ? null : '2026'),
            office_level: query.get('office_level') || query.get('fam'),
            office_group: query.get('office_group') || query.get('sub'),
            from: safeFrom(query.get('from')),
          },
        ) + location.hash
      : null;
  useEffect(() => {
    if (target) navigate(target, { replace: true });
  }, [target]);
  return target ? (
    <main id="main">
      <p role="status">Opening candidates…</p>
    </main>
  ) : (
    <People match={match} />
  );
}
export const PAGE_SIZE = 10;
export interface PersonDirectoryRow {
  kind: 'person' | 'candidate' | 'legislator';
  id: string;
  name: string;
  slug?: string;
  year?: number;
  /** The candidacy's election as the record holds it (`{ type: 'general' }`). */
  election?: { type?: string | null; label?: string | null; date?: string | null } | string | null;
  office?: string;
  voting_area?: string;
  party?: string | null;
  /** Validated candidacy, service and lobbying links, never payment coverage. */
  confirmed_record_count?: number;
  record_notes?: {
    candidacy_years: number[];
    services: Array<{
      office: string | null;
      voting_area: string | null;
      status: string;
      current_service_confirmed?: boolean;
      expected_start_passed?: boolean;
    }>;
    lobbyist: boolean;
  };
  /** Presence is a cue; the row still opens its own candidacy or service record. */
  person_links?: Array<{ id: string; name: string }>;
  source?: { authority?: string; checkedDate?: string };
  service_status?: 'current' | 'former' | 'unknown';
  matching_periods?: PersonDirectoryRow['periods'];
  periods?: Array<{
    chamber: string;
    district: string | null;
    party: string | null;
    start_date: string | null;
    end_date: string | null;
    session: string | null;
    source_url: string | null;
  }>;
}
export interface PeoplePage {
  version?: string;
  unconfirmed_51a?: boolean;
  roster_status?: 'scheduled' | 'pending' | 'promoted';
  state: string;
  rows: PersonDirectoryRow[];
  total: number;
  counts: { person: number; candidate: number; legislator: number };
  years: number[];
  limit: number;
  offset: number;
  has_more: boolean;
  status_as_of?: string;
  q?: string;
  type?: string;
  scope?: string;
  year?: number | null;
  service?: string | null;
  parties?: string[];
  offices?: string[];
  office_levels?: string[];
  office_groups?: string[];
  office_choices?: string[];
  places?: string[];
  chambers?: string[];
  sort?: string;
}
const TYPES = [
  { value: 'all', label: 'All records' },
  { value: 'candidates', label: 'Candidates' },
  { value: 'legislators', label: 'Legislators' },
];
const SERVICE = [
  { value: '', label: 'Current and former' },
  { value: 'current', label: 'Current' },
  { value: 'former', label: 'Former' },
];
const plural = (n: number, one: string, many: string) =>
  `${n.toLocaleString('en-US')} ${n === 1 ? one : many}`;
export function countLine(total: number, query: string, type = 'legislators') {
  return `${plural(total, ...((type === 'candidates' ? ['candidacy', 'candidacies'] : type === 'legislators' ? ['service record', 'service records'] : ['record', 'records']) as [string, string]))}${query ? ` matching “${query}”` : ''}`;
}
/** "2026 general · State Representative, District 45B · {party}": the drawing's
 * candidacy line, each seat fact once, with the party where the server holds it. A
 * legislator's party prints only where the Legislature record holds it. */
export function rowNote(row: PersonDirectoryRow) {
  if (row.kind === 'candidate') {
    const type = typeof row.election === 'string' ? row.election : row.election?.type;
    const election = [row.year, type].filter(Boolean).join(' ');
    return [election, candidateSeat(row.office, row.voting_area), row.party]
      .filter(Boolean)
      .join(' · ');
  }
  if (row.kind === 'person') {
    const notes = row.record_notes;
    if (!notes) return '';
    // The drawing keeps one newest candidacy and first held service, not a
    // count of roles. Their details never come from confirmed_record_count.
    const year = notes.candidacy_years[0];
    const service = notes.services[0];
    let serviceNote = '';
    if (service) {
      const parts = seatParts(service.office ?? undefined, service.voting_area ?? undefined);
      const seat = parts.join(', ');
      if (seat) {
        if (service.status === 'former') serviceNote = `Formerly served as ${seat}`;
        else if (service.status === 'elected') {
          serviceNote = `Elected to ${seat}${service.current_service_confirmed === false || service.expected_start_passed ? ' · Current service not confirmed' : ''}`;
        } else if (service.status === 'current' && service.current_service_confirmed !== false) {
          serviceNote = [
            'State Representative',
            'State Senator',
            'Representative',
            'Senator',
            'House',
            'Senate',
          ].includes(parts[0])
            ? ['Legislator', ...parts.slice(1)].join(', ')
            : `Serving as ${seat}`;
        } else serviceNote = `${seat} · Current service not confirmed`;
      }
    }
    return [year ? `Candidate ${year}` : '', serviceNote, notes.lobbyist ? 'Lobbyist' : '']
      .filter(Boolean)
      .join(' · ');
  }
  const matched = row.matching_periods?.[0];
  const period = matched ?? row.periods?.[0];
  const seat = period
    ? legislatorDistrictLine(currentChamber(period.chamber), period.district)
    : '';
  if (matched) {
    const start = dayLabel(matched.start_date),
      end = dayLabel(matched.end_date);
    const dates =
      start && end
        ? `${start} – ${end}`
        : start
          ? `Started ${start}`
          : end
            ? `Ended ${end}`
            : matched.session
              ? `Session ${matched.session}`
              : 'Service dates unavailable';
    return ['Matched service', seat, period?.party, dates].filter(Boolean).join(' · ');
  }
  const status =
    row.service_status === 'current'
      ? 'Serving'
      : row.service_status === 'former'
        ? 'Formerly served'
        : 'Current service not confirmed';
  return [seat, period?.party, status].filter(Boolean).join(' · ');
}
/** The row's source, at its end. */
export function rowEnd(row: PersonDirectoryRow) {
  if (row.kind === 'person') {
    const count = row.confirmed_record_count;
    return typeof count === 'number' && Number.isSafeInteger(count) && count >= 0
      ? plural(count, 'confirmed record', 'confirmed records')
      : '';
  }
  if (row.person_links?.length) return 'Linked to person profile';
  return row.kind === 'legislator'
    ? 'Minnesota Legislature'
    : row.kind === 'candidate'
      ? 'Minnesota Secretary of State'
      : '';
}
export function peopleLink(row: PersonDirectoryRow) {
  return hrefFor(
    row.kind === 'legislator' ? 'legislator' : row.kind === 'candidate' ? 'candidate' : 'person',
    { id: row.kind === 'legislator' ? (row.slug ?? row.id) : row.id },
  );
}
export function People({
  match,
  embeddedCandidates = false,
}: {
  match?: RouteMatch;
  embeddedCandidates?: boolean;
}) {
  const location = useLocation(),
    here = location.pathname + location.search;
  const band = useBand();
  const [state, setState] = useAddressState({
    q: '',
    type: 'all',
    service: '',
    party: '',
    office: '',
    office_level: '',
    office_group: '',
    office_choice: '',
    place: '',
    chamber: '',
    scope: 'all',
    year: '',
    sort: 'name',
    page: '1',
  });
  const directoryType =
    embeddedCandidates || match?.route.name === 'candidates' || location.pathname === '/candidates'
      ? 'candidates'
      : location.pathname === '/legislators'
        ? 'legislators'
        : '';
  const incomingSelected =
    directoryType === 'legislators' && location.searchParams.get('roster') === 'incoming';
  const isLegislatorDirectory = directoryType === 'legislators';
  const [rosterRefresh, setRosterRefresh] = useState(0);
  function refreshRoster() {
    setRosterRefresh((revision) => Math.max(revision + 1, Date.now()));
  }
  useEffect(() => {
    if (!isLegislatorDirectory) return;
    let checkedAt = Date.now();
    const refresh = () => {
      checkedAt = Date.now();
      refreshRoster();
    };
    const onReturn = () => {
      if (document.visibilityState === 'visible' && Date.now() - checkedAt >= 5 * 60_000) {
        refresh();
      }
    };
    document.addEventListener('visibilitychange', onReturn);
    window.addEventListener('online', refresh);
    return () => {
      document.removeEventListener('visibilitychange', onReturn);
      window.removeEventListener('online', refresh);
    };
  }, [isLegislatorDirectory]);
  const incoming = useRead<IncomingLegislatorRoster | null>(
    isLegislatorDirectory ? apiPath(['legislator-rosters', 'incoming']) : null,
    { acceptData: readableIncomingRoster, revision: rosterRefresh, keepPrevious: true },
  );
  const type = directoryType || (TYPES.some((t) => t.value === state.type) ? state.type : 'all');
  const page = Math.max(1, Math.trunc(Number(state.page) || 1)),
    query = state.q.trim().slice(0, 200);
  const [typed, setTyped, applySearch] = useLiveSearch(
    state.q,
    here,
    (q) => setState({ q, page: '1' }),
    (value) => value.trim().slice(0, 200).trimEnd(),
  );
  const sort =
    type === 'candidates' && state.sort === 'election_year'
      ? 'election_year'
      : type === 'legislators' && state.sort === 'district'
        ? 'district'
        : 'name';
  // Only values the server accepts reach it, so a hand-edited address reads as
  // the unfiltered view rather than as a failure on our side.
  const service =
    directoryType === 'legislators' && !location.searchParams.has('service')
      ? 'current'
      : SERVICE.some((s) => s.value === state.service)
        ? state.service
        : '';
  const currentRoster = isLegislatorDirectory && service === 'current' && !incomingSelected;
  const rosterChecking = incoming.loading || incoming.pending || incoming.updating;
  const rosterCheckFailed = incoming.failed || incoming.notFound;
  const incomingPending = incoming.data?.status === 'pending';
  const [lastCheckBlocked, setLastCheckBlocked] = useState(false);
  const [orderedRead, setOrderedRead] = useState(false);
  useEffect(() => {
    if (isLegislatorDirectory && !rosterChecking) {
      setLastCheckBlocked(rosterCheckFailed || incomingPending);
    }
  }, [isLegislatorDirectory, rosterChecking, rosterCheckFailed, incomingPending]);
  const canReadCurrent =
    !rosterCheckFailed &&
    !incomingPending &&
    !(rosterChecking && (lastCheckBlocked || orderedRead));
  const scope = state.scope === 'past' ? 'past' : 'all';
  const year =
    /^\d{4}$/.test(state.year) && Number(state.year) >= 1900 && Number(state.year) <= 2200
      ? state.year
      : '';
  const party =
    type !== 'all' && state.party.length <= 100 && !state.party.includes('\0') ? state.party : '';
  const office =
    type === 'candidates' && state.office.length <= 200 && !state.office.includes('\0')
      ? state.office
      : '';
  const chamber =
    type === 'legislators' && ['house', 'senate'].includes(state.chamber) ? state.chamber : '';
  const read = useVersionedRead<PeoplePage>(
    incomingSelected || (currentRoster && !canReadCurrent)
      ? null
      : apiPath(['finance', 'people'], {
          q: query,
          type,
          party,
          office,
          office_level: type === 'candidates' ? state.office_level : '',
          office_group: type === 'candidates' ? state.office_group : '',
          office_choice: type === 'candidates' ? state.office_choice : '',
          place: type === 'candidates' ? state.place : '',
          chamber,
          service: type === 'legislators' ? service : '',
          scope: type === 'candidates' ? scope : 'all',
          year: type === 'candidates' ? year : '',
          sort,
          limit: PAGE_SIZE,
          offset: (page - 1) * PAGE_SIZE,
          verify_roster: currentRoster || undefined,
        }),
    {
      page,
      onRestart: () => setState({ page: '1' }),
      refresh: 2 * rosterRefresh + Number(orderedRead),
    },
  );
  const confirmedPromotion = !rosterChecking && !rosterCheckFailed && incoming.data === null;
  const phase = read.data?.roster_status;
  const rosterPending =
    incomingPending || (currentRoster && !confirmedPromotion && phase === 'pending');
  const rosterBlocked = currentRoster && (rosterChecking || rosterCheckFailed || rosterPending);
  const prePromotionRows =
    currentRoster && confirmedPromotion && (phase === 'scheduled' || phase === 'pending');
  const legacyRows = currentRoster && Boolean(read.data) && phase === undefined;
  // A verified promotion can overtake a scheduled list read. Read in order
  // after that, and when the older API supplies no phase to compare.
  const needsOrderedRead =
    !rosterBlocked &&
    !orderedRead &&
    !read.updating &&
    !read.failed &&
    (prePromotionRows || legacyRows);
  useEffect(() => {
    if (needsOrderedRead) setOrderedRead(true);
  }, [needsOrderedRead]);
  const waitingForCurrent =
    needsOrderedRead || (read.updating && (prePromotionRows || (orderedRead && legacyRows)));
  const outdatedRoster = prePromotionRows && !waitingForCurrent;
  // Keep previous matches for the same roster while a search updates, never
  // under another service heading (e.g. Serving rows under Past).
  const shownParams = new URLSearchParams(read.dataPath?.split('?')[1]);
  const sameRoster =
    directoryType !== 'legislators' ||
    (shownParams.get('type') === 'legislators' && (shownParams.get('service') ?? '') === service);
  const data = sameRoster && !waitingForCurrent && !outdatedRoster ? read.data : null,
    rows = data?.rows ?? [],
    pages = Math.max(1, Math.ceil((data?.total ?? 0) / PAGE_SIZE));
  const shownPage = data ? Math.floor(data.offset / PAGE_SIZE) + 1 : page;
  const pagingUnavailable = read.pending || read.updating || read.failed || read.notFound;
  const list = useRef<HTMLElement>(null);
  function submit(e: FormEvent) {
    e.preventDefault();
    applySearch();
  }
  function goPage(next: number) {
    if (pagingUnavailable) return;
    setState({ page: String(next) });
    list.current?.focus({ preventScroll: true });
    list.current?.scrollIntoView?.({ block: 'start' });
  }
  const filtered =
    (!directoryType && type !== 'all') ||
    state.office_level !== '' ||
    state.office_group !== '' ||
    state.office_choice !== '' ||
    state.place !== '' ||
    (directoryType !== 'legislators' && service !== '') ||
    party !== '' ||
    office !== '' ||
    chamber !== '' ||
    state.scope !== 'all' ||
    state.year !== '' ||
    sort !== 'name';
  const counts = data?.counts;
  const shownQuery = shownParams.get('q') ?? '';
  const count =
    data && data.type === 'all' && counts
      ? `${plural(counts.person, 'person', 'people')} · ${plural(counts.candidate, 'candidacy', 'candidacies')} · ${plural(counts.legislator, 'service record', 'service records')}${shownQuery ? ` matching “${shownQuery}”` : ''}`
      : data
        ? countLine(data.total, shownQuery, data.type ?? type)
        : '';
  const filterOptions = data?.type === type ? data : undefined;
  const electionYear = state.scope === 'past' ? 'past' : state.year;
  // Take even a draft entered just before switching. Leave the old page and
  // roster-specific filters behind so the same seat can be compared directly.
  const rosterQuery = typed.trim().slice(0, 200).trimEnd();
  const currentHref = hrefFor('legislators', {}, { q: rosterQuery });
  const rosterNav = (
    <nav aria-label="Legislator rosters" className="pp-roster-nav">
      <Link
        to={currentHref}
        aria-current={!incomingSelected && service === 'current' ? 'page' : undefined}
      >
        Current Legislators
      </Link>
      {(incomingSelected ||
        (phase !== 'promoted' && (incoming.data || rosterChecking || rosterCheckFailed))) && (
        <Link
          to={hrefFor('legislators', {}, { roster: 'incoming', q: rosterQuery })}
          aria-current={incomingSelected ? 'page' : undefined}
        >
          Incoming Legislators
        </Link>
      )}
      <Link
        to={hrefFor('legislators', {}, { service: 'former', q: rosterQuery })}
        aria-current={!incomingSelected && service === 'former' ? 'page' : undefined}
      >
        Past Legislators
      </Link>
      <Link
        to={hrefFor('legislators', {}, { service: 'all', q: rosterQuery })}
        aria-current={!incomingSelected && service === '' ? 'page' : undefined}
      >
        All Legislators
      </Link>
    </nav>
  );
  if (incomingSelected || rosterBlocked) {
    return (
      <main id="main" className="f-page f-directory-page pp-legislators">
        <div className="f-content">
          <ResearchAreaHeader topic="bills" active="legislators" query={() => rosterQuery} />
          <h2 className="f-section-title">Legislators</h2>
          {rosterNav}
          {rosterChecking ? (
            <LoadingRows />
          ) : incoming.failed || incoming.notFound ? (
            <Refused onRetry={refreshRoster} retrying={rosterChecking}>
              {incomingSelected
                ? 'Couldn’t load incoming legislators'
                : 'Couldn’t check the current roster'}
            </Refused>
          ) : rosterPending && (!incomingSelected || !incoming.data?.members.length) ? (
            <p role="status">{PENDING_ROSTER_MESSAGE}</p>
          ) : incoming.data ? (
            <IncomingLegislators roster={incoming.data} search={typed} onSearch={applySearch} />
          ) : (
            <p>
              The incoming roster is now on <Link to={currentHref}>Current Legislators</Link>
            </p>
          )}
        </div>
      </main>
    );
  }
  const Container = embeddedCandidates ? 'section' : 'main';
  return (
    <Container
      id={embeddedCandidates ? undefined : 'main'}
      className={
        embeddedCandidates
          ? 'pp-embedded'
          : directoryType
            ? 'f-page f-directory-page' + (directoryType === 'legislators' ? ' pp-legislators' : '')
            : 'f-page pp-page'
      }
    >
      <div className="f-content">
        {directoryType && !embeddedCandidates ? (
          <>
            <ResearchAreaHeader
              topic={directoryType === 'legislators' ? 'bills' : 'elections'}
              active={directoryType === 'legislators' ? 'legislators' : 'races-and-candidates'}
              query={() => typed.trim()}
            />
            <h2 className="f-section-title">
              {directoryType === 'legislators' ? 'Legislators' : 'Candidates'}
            </h2>
            {directoryType === 'legislators' && rosterNav}
            {currentRoster && data?.unconfirmed_51a && (
              <p className="pp-status-as-of">{UNCONFIRMED_51A}</p>
            )}
            {directoryType === 'legislators' && dayLabel(data?.status_as_of) && (
              <p className="pp-status-as-of">
                Status as of {dayLabel(data?.status_as_of)}, from dated service records. An election
                result alone never ends a term.
              </p>
            )}
          </>
        ) : embeddedCandidates ? (
          <h2 className="f-section-title">Candidates</h2>
        ) : (
          <h1 tabIndex={-1} className="f-page-title">
            {directoryType ? 'Candidates' : 'People'}
          </h1>
        )}
        {!directoryType && (
          <p className="pp-lead">
            Candidate and legislative service records stay distinct, with confirmed links to the
            same person
          </p>
        )}
        {directoryType === 'candidates' && filterOptions?.office_levels && (
          <div className="pp-controls">
            {' '}
            {directoryType === 'candidates' && filterOptions?.office_levels && (
              <>
                <Chips
                  label="Office group"
                  value={state.office_level}
                  options={[
                    { value: '', label: 'All offices' },
                    ...filterOptions.office_levels.map((value) => ({
                      value,
                      label: value,
                    })),
                  ]}
                  onChange={(office_level) =>
                    setState({
                      office_level,
                      office_group: '',
                      office_choice: '',
                      place: '',
                      office: '',
                      page: '1',
                    })
                  }
                />
                {state.office_level === 'Local' && (
                  <Chips
                    label="Local offices"
                    value={state.office_group}
                    options={[
                      { value: '', label: 'All local' },
                      ...(filterOptions.office_groups ?? []).map((value) => ({
                        value,
                        label: value,
                      })),
                    ]}
                    onChange={(office_group) =>
                      setState({
                        office_group,
                        office_choice: '',
                        place: '',
                        page: '1',
                      })
                    }
                  />
                )}
              </>
            )}
          </div>
        )}
        <form role="search" className="pp-search" onSubmit={submit}>
          <label className="pp-search-label" htmlFor="people-name">
            {type === 'candidates'
              ? 'Search by name, office or place'
              : 'Search by name or district'}
          </label>
          <input
            id="people-name"
            type="search"
            className="f-field pp-field"
            value={typed}
            maxLength={200}
            onChange={(e) => setTyped(e.target.value)}
            placeholder={
              type === 'candidates'
                ? 'Name, office or place'
                : band === 'phone'
                  ? 'Name or district'
                  : 'Search by name or district'
            }
            autoComplete="off"
          />
          <ResearchFilterPanel>
            {!directoryType && (
              <Chips
                label="Record type"
                value={type}
                options={TYPES}
                onChange={(type) =>
                  setState({
                    type,
                    service: '',
                    party: '',
                    office: '',
                    chamber: '',
                    scope: 'all',
                    year: '',
                    sort: 'name',
                    page: '1',
                  })
                }
              />
            )}
            <>
              {type === 'legislators' && (
                <Dropdown
                  name="Chamber"
                  value={chamber}
                  options={[
                    { value: '', label: 'All chambers' },
                    ...(filterOptions?.chambers ?? []).map((value) => ({
                      value,
                      label: value === 'house' ? 'House' : value === 'senate' ? 'Senate' : value,
                    })),
                  ]}
                  onChange={(chamber) => setState({ chamber, page: '1' })}
                />
              )}
              {type !== 'all' && (
                <Dropdown
                  name={type === 'candidates' ? 'Party (as filed)' : 'Party (Legislature record)'}
                  value={party}
                  options={[
                    { value: '', label: 'All parties' },
                    ...(filterOptions?.parties ?? []).map((value) => ({
                      value,
                      label: value,
                    })),
                  ]}
                  onChange={(party) => setState({ party, page: '1' })}
                />
              )}
              {!directoryType && type === 'candidates' && (
                <Dropdown
                  name="Office"
                  value={office}
                  options={[
                    { value: '', label: 'All offices' },
                    ...(filterOptions?.offices ?? []).map((value) => ({
                      value,
                      label: value,
                    })),
                  ]}
                  onChange={(office) => setState({ office, page: '1' })}
                />
              )}
              {directoryType === 'candidates' && (state.office_level || office) && (
                <Dropdown
                  name="Office"
                  value={state.office_choice || office}
                  options={[
                    { value: '', label: 'All offices in this group' },
                    ...(filterOptions?.office_choices ?? filterOptions?.offices ?? []).map(
                      (value) => ({ value, label: value }),
                    ),
                  ]}
                  onChange={(office_choice) =>
                    setState({
                      office_choice,
                      office: '',
                      place: '',
                      page: '1',
                    })
                  }
                />
              )}
              {type === 'candidates' &&
                state.office_choice &&
                (filterOptions?.places?.length ?? 0) > 1 && (
                  <Dropdown
                    name="Place"
                    value={state.place}
                    options={[
                      { value: '', label: 'All places' },
                      ...(filterOptions?.places ?? []).map((value) => ({
                        value,
                        label: value,
                      })),
                    ]}
                    onChange={(place) => setState({ place, page: '1' })}
                  />
                )}
              {type === 'candidates' && (
                <Dropdown
                  name="Election year"
                  value={electionYear}
                  options={[
                    { value: '', label: 'All years' },
                    { value: 'past', label: 'Past candidates' },
                    ...(data?.years ?? []).map((y) => ({
                      value: String(y),
                      label: String(y),
                    })),
                  ]}
                  onChange={(value) =>
                    setState(
                      value === 'past'
                        ? { scope: 'past', year: '', page: '1' }
                        : { scope: 'all', year: value, page: '1' },
                    )
                  }
                />
              )}
              {!directoryType && type === 'legislators' && (
                <Dropdown
                  name="Service"
                  value={service}
                  options={SERVICE}
                  onChange={(service) => setState({ service, page: '1' })}
                />
              )}
              {directoryType !== 'legislators' && (
                <Dropdown
                  name="Sort by"
                  value={sort}
                  options={[
                    { value: 'name', label: 'Name A–Z' },
                    ...(type === 'candidates'
                      ? [{ value: 'election_year', label: 'Election year' }]
                      : []),
                  ]}
                  onChange={(sort) => setState({ sort, page: '1' })}
                />
              )}
              {filtered && (
                <ClearAll
                  onClick={() =>
                    setState({
                      type: directoryType ? type : 'all',
                      office_level: '',
                      office_group: '',
                      office_choice: '',
                      place: '',
                      service: '',
                      party: '',
                      office: '',
                      chamber: '',
                      scope: 'all',
                      year: '',
                      sort: 'name',
                      page: '1',
                    })
                  }
                />
              )}
            </>
          </ResearchFilterPanel>
          <button className="f-btn pp-submit">Search</button>
        </form>
        <section ref={list} tabIndex={-1} className="pp-results" aria-label="Results">
          {(read.loading || waitingForCurrent || (read.updating && !data)) && <LoadingRows />}
          {read.updating && data && <Updating />}
          {(read.failed || read.notFound || outdatedRoster) && (
            <Refused onRetry={outdatedRoster ? refreshRoster : read.retry} retrying={read.pending}>
              {read.changed
                ? RECORDS_CHANGED
                : `Couldn’t load results. This is a problem on our side.${data ? ' Previous results are shown.' : ''}`}
            </Refused>
          )}
          {data && (
            <>
              <div className="wk-search-count">
                <div aria-live="polite" className="f-count-line pp-count">
                  {count}
                </div>
                {!read.updating && (
                  <DirectorySaveSearch
                    // The untouched Current list and a sort or page change alone are not searches.
                    eligible={
                      directoryType === 'legislators'
                        ? Boolean(query) || service !== 'current' || chamber !== '' || party !== ''
                        : undefined
                    }
                    title={
                      type === 'legislators'
                        ? 'Minnesota legislators'
                        : type === 'candidates'
                          ? 'Minnesota candidates'
                          : 'People'
                    }
                  />
                )}
              </div>
              {directoryType === 'legislators' && (
                // Under the count, as on every live list; with fewer than 2 matches its
                // place stays, unseen and unreachable.
                <div
                  className="pp-sort"
                  inert={(data.total ?? 0) < 2 || undefined}
                  style={(data.total ?? 0) < 2 ? { visibility: 'hidden' } : undefined}
                >
                  <Dropdown
                    name="Sort by"
                    value={sort}
                    options={[
                      { value: 'name', label: 'Last name A–Z' },
                      { value: 'district', label: 'District' },
                    ]}
                    onChange={(sort) => setState({ sort, page: '1' })}
                  />
                </div>
              )}
              {!rows.length && !read.updating ? (
                // "Try another name" only answers a typed name; a filter alone gets the
                // drawn first line.
                <Empty
                  title="No matching records"
                  next={shownQuery ? 'Try another name or district' : undefined}
                />
              ) : (
                <ul className={directoryType ? 'pp-list pp-directory-list' : 'pp-list'}>
                  {rows.map((row) => {
                    const note = rowNote(row);
                    return (
                      <li key={`${row.kind}|${row.id}`}>
                        <Link
                          className="pp-row"
                          data-return-key={row.kind + '-' + row.id}
                          to={withFrom(peopleLink(row), here)}
                        >
                          <span className="f-marked pp-who">
                            <RecordMark kind="person" />
                            <span className="pp-name">{row.name}</span>
                            {note && <span className="pp-note f-num">{note}</span>}
                          </span>
                          {!directoryType && (
                            <span className="pp-kind">{row.kind.toUpperCase()}</span>
                          )}
                          <span className="pp-end f-num">
                            {!directoryType || row.person_links?.length ? rowEnd(row) : null}
                            <Arrow />
                          </span>
                        </Link>
                      </li>
                    );
                  })}
                </ul>
              )}
              {pages > 1 && (
                <nav aria-label="Pages" className="pp-pages">
                  <button
                    className="f-btn f-btn-secondary pp-page-btn pp-page-prev"
                    disabled={pagingUnavailable || shownPage <= 1}
                    onClick={() => goPage(shownPage - 1)}
                  >
                    <Chevron />
                    Previous
                  </button>
                  <span className="pp-page-line f-num" aria-live="polite">
                    Page {shownPage} of {pages}
                  </span>
                  <button
                    className="f-btn f-btn-secondary pp-page-btn pp-page-next"
                    disabled={pagingUnavailable || !data.has_more}
                    onClick={() => goPage(shownPage + 1)}
                  >
                    Next
                    <Chevron />
                  </button>
                </nav>
              )}
              {rows.length > 0 && (
                <p className="lg2-note">
                  Candidacy or an election result does not prove current service
                </p>
              )}
            </>
          )}
        </section>
        <section aria-labelledby="about-h" className="pp-about">
          <h2 id="about-h">About these records</h2>
          <dl>
            <div>
              <dt>Candidate</dt>
              <dd>A filing for one election and office, from the Minnesota Secretary of State</dd>
            </div>
            <div>
              <dt>Legislator</dt>
              <dd>
                A service record from the Minnesota Legislature: chamber, district, committees,
                authored bills
              </dd>
            </div>
            <div>
              <dt>Person</dt>
              <dd>
                Elections and service over time, linked to candidate and legislative service records
              </dd>
            </div>
          </dl>
          {directoryType === 'legislators' && (
            <p>Legislative service is a separate record from candidacy and campaign accounts</p>
          )}
          <p>Minnesota records only; candidate lookup is not a complete national directory</p>
        </section>
      </div>
      <SourcesAndUpdates
        groups={[
          {
            source: 'Minnesota Secretary of State',
            items: ['Candidate records'],
          },
          { source: 'Minnesota Legislature', items: ['Service records'] },
        ]}
      />
    </Container>
  );
}
