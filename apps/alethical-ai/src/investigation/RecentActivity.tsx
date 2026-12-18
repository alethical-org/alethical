import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { apiPath, useRead } from '../api/read';
import { withFrom } from '../returnContext';
import { Link, useLocation } from '../router';
import { hrefFor } from '../routes';
import { useAddressState } from '../ui/addressState';
import { useBand } from '../ui/band';
import { LoadingRows, Refused } from '../ui/controls';
import { FilterIcon } from '../ui/FilterIcon';
import { LoadingLine, SourcesAndUpdates } from '../ui/parts';
import { ResearchAreaHeader } from './ResearchAreaHeader';
import './researchFilterPanel.css';
import './recentActivity.css';

const kinds = {
  introduction: 'Introduced',
  committee_movement: 'Committee action',
  committee_hearing: 'Committee hearing',
};
type Choice = { id: string; name: string };
type Activity = {
  id: string;
  date: string;
  chamber: string;
  kind: keyof typeof kinds;
  committee_name: string | null;
  bill_key: string;
  bill_number: string;
  bill_title: string;
  bill_label: string | null;
  action_text: string;
  source_url: string;
};
type Feed = {
  source_version?: string;
  start_date: string;
  end_date: string;
  events: Activity[];
  coverage?: { missing_minutes?: { committee: string; dates: string[] }[] };
  filters: { topics: Choice[]; committees: (Choice & { chamber: string })[] };
  has_more: boolean;
  offset: number;
  limit: number;
};

const filters = { chamber: '', topic: '', committee: '' };
const REFRESH_AFTER_MS = 60_000;
const defaults = {
  ...filters,
  when: 'today',
  start: '',
  end: '',
  offset: '',
  version: '',
};
// A restart also retires cached pages when returning from a bill.
let activityRevision = 0;
const chambers = [
  { id: 'house', name: 'House' },
  { id: 'senate', name: 'Senate' },
];
const chamberName = (id: string) => chambers.find((c) => c.id === id)?.name;
const calendar = new Intl.DateTimeFormat('en-US', {
  dateStyle: 'long',
  timeZone: 'UTC',
});
const minnesota = new Intl.DateTimeFormat('sv-SE', {
  timeZone: 'America/Chicago',
});
const day = (iso: string) => calendar.format(new Date(iso + 'T00:00:00Z'));
const range = (start: string, end: string) =>
  start === end ? day(start) : day(start) + ' to ' + day(end);

function ActivityRows({
  data,
  position,
  showChamber,
}: {
  data: Feed;
  position: string;
  showChamber: boolean;
}) {
  const phone = useBand() === 'phone';
  const showDate = data.start_date !== data.end_date;
  const headers = [
    'Bill',
    'Activity',
    ...(showChamber ? ['Chamber'] : []),
    ...(showDate ? ['Date'] : []),
    'Source',
  ];
  function cells(row: Activity): ReactNode[] {
    return [
      <span key="bill">
        <Link
          className="recent-bill"
          data-return-key={row.id}
          to={withFrom(hrefFor('bill', { id: row.bill_key }), position)}
        >
          <span className="f-code">{row.bill_number}</span>
          {row.bill_title}
        </Link>
        {row.bill_label && <span className="recent-label">{row.bill_label}</span>}
      </span>,
      <span key="kind">
        {kinds[row.kind]}
        {row.committee_name && <span className="recent-committee">{row.committee_name}</span>}
      </span>,
      ...(showChamber ? [chamberName(row.chamber)] : []),
      ...(showDate ? [day(row.date)] : []),
      <span key="source">
        <span>{row.action_text}</span>
        <a
          className="recent-source"
          href={row.source_url}
          target="_blank"
          rel="noopener noreferrer"
          referrerPolicy="no-referrer"
          aria-label={
            'View source for ' +
            row.bill_number +
            ', ' +
            (row.committee_name || kinds[row.kind]) +
            ', ' +
            day(row.date)
          }
        >
          View source <span aria-hidden="true">↗</span>
        </a>
      </span>,
    ];
  }
  if (phone)
    return (
      <ul className="recent-cards">
        {data.events.map((row) => {
          const [bill, ...fields] = cells(row);
          return (
            <li key={row.id}>
              {bill}
              <dl>
                {fields.map((cell, i) => (
                  <div key={headers[i + 1]}>
                    <dt>{headers[i + 1]}</dt>
                    <dd>{cell}</dd>
                  </div>
                ))}
              </dl>
            </li>
          );
        })}
      </ul>
    );
  return (
    <div className="recent-table">
      <table>
        <thead>
          <tr>
            {headers.map((h) => (
              <th key={h} scope="col">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.events.map((row) => (
            <tr key={row.id}>
              {cells(row).map((cell, i) =>
                i === 0 ? (
                  <th scope="row" key="bill">
                    {cell}
                  </th>
                ) : (
                  <td key={headers[i]}>{cell}</td>
                ),
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// A modal backdrop absorbs outside clicks. Escape and close return to the opener.
function Panel({
  label,
  close,
  children,
}: {
  label: string;
  close: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const dialog = ref.current!;
    const trigger = dialog.parentElement!;
    const opener = trigger.querySelector<HTMLButtonElement>('button[aria-expanded=true]');
    function place() {
      const box = trigger.getBoundingClientRect();
      const center = box.left + box.width / 2;
      dialog.style.left =
        Math.max(
          12,
          Math.min(innerWidth - dialog.offsetWidth - 12, center - dialog.offsetWidth / 2),
        ) + 'px';
      dialog.style.top =
        Math.max(12, Math.min(box.bottom + 6, innerHeight - dialog.offsetHeight - 12)) + 'px';
    }
    dialog.showModal();
    place();
    const observer = new ResizeObserver(place);
    observer.observe(dialog);
    window.addEventListener('resize', place);
    return () => {
      observer.disconnect();
      window.removeEventListener('resize', place);
      dialog.close();
      opener?.focus({ preventScroll: true });
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className="rf-panel recent-panel"
      aria-label={label}
      onCancel={close}
      onClick={(e) => {
        if (e.target !== e.currentTarget) return;
        const r = e.currentTarget.getBoundingClientRect();
        if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)
          close();
      }}
    >
      {children}
    </dialog>
  );
}

export function RecentActivity() {
  const location = useLocation();
  const [state, set] = useAddressState(defaults);
  const [revision, setRevision] = useState(activityRevision);
  const [panel, open] = useState('');
  const [start, changeStart] = useState('');
  const [end, changeEnd] = useState('');
  const [error, invalid] = useState(false);
  const [today, setToday] = useState(() => minnesota.format(new Date()));
  useEffect(() => {
    const update = () => setToday(minnesota.format(new Date()));
    const timer = window.setInterval(update, REFRESH_AFTER_MS);
    window.addEventListener('focus', update);
    return () => {
      clearInterval(timer);
      window.removeEventListener('focus', update);
    };
  }, []);
  const results = useRef<HTMLDivElement>(null);
  const custom = state.when === 'custom';
  const lastDay = useRef(today);
  const restartDay = !custom && lastDay.current !== today && Boolean(state.offset || state.version);
  useLayoutEffect(() => {
    lastDay.current = today;
    if (restartDay) set({ offset: '', version: '' });
  }, [restartDay, set, today]);
  const path = apiPath(['finance', 'research', 'legislative-activity'], {
    period: state.when,
    start_date: custom ? state.start : '',
    end_date: custom ? state.end : '',
    chamber: state.chamber,
    topic: state.topic,
    committee: state.committee,
    offset: restartDay ? '' : state.offset,
    version: restartDay ? '' : state.version,
    limit: 25,
  });
  const read = useRead<Feed>(path, {
    keepPrevious: true,
    revision: (custom ? '' : today) + ':' + revision,
  });
  const { retry } = read;
  useEffect(() => {
    if (custom) return;
    let lastRefresh = Date.now();
    function refresh() {
      const now = Date.now();
      // The date watcher requests a new day itself. In the same day, revisit a
      // relative feed after it has had time to pick up a newly published record.
      if (minnesota.format(new Date(now)) !== today || now - lastRefresh < REFRESH_AFTER_MS) return;
      lastRefresh = now;
      retry();
    }
    window.addEventListener('focus', refresh);
    return () => window.removeEventListener('focus', refresh);
  }, [custom, retry, today]);
  const data = read.data;
  const failed = read.failed || read.notFound;
  const retained = read.updating || read.pending || failed;
  // A network failure may retain labelled rows. A known source change
  // invalidates those rows even if the restart itself fails.
  const invalidated = useRef<Feed | null>(null);
  useLayoutEffect(() => {
    if (read.changed) invalidated.current = data;
    else if (!retained && data) invalidated.current = null;
  }, [data, read.changed, retained]);
  const position = location.pathname + location.search;
  const lastPosition = useRef(position);
  useLayoutEffect(() => {
    if (data && !retained) lastPosition.current = position;
  }, [data, retained, position]);
  const previousDay = new Date(today + 'T00:00:00Z');
  previousDay.setUTCDate(previousDay.getUTCDate() - 1);
  const chosen = state.when === 'yesterday' ? previousDay.toISOString().slice(0, 10) : today;
  const displayedDate =
    data && !retained
      ? range(data.start_date, data.end_date)
      : custom
        ? Number.isFinite(Date.parse(state.start + 'T00:00:00Z')) &&
          Number.isFinite(Date.parse(state.end + 'T00:00:00Z'))
          ? range(state.start, state.end)
          : ''
        : day(chosen);
  const choices = [
    { key: 'chamber', label: 'Chamber', all: 'All chambers', items: chambers },
    {
      key: 'topic',
      label: 'Topic',
      all: 'All topics',
      items: data?.filters.topics ?? [],
    },
    {
      key: 'committee',
      label: 'Committee',
      all: 'All committees',
      items:
        data?.filters.committees.map((c) => ({
          id: c.id,
          name: c.name + ' · ' + chamberName(c.chamber),
        })) ?? [],
    },
  ] as const;
  const active = choices
    .filter((c) => state[c.key])
    .map(({ key, label, items }) => {
      const name = items.find((c) => c.id === state[key])?.name;
      return { key, text: name ? label + ' · ' + name : label };
    });
  function update(values: Partial<typeof defaults>) {
    set({ ...values, offset: '', version: '' });
  }
  function restart() {
    setRevision(++activityRevision);
    update({});
    results.current?.focus();
  }
  function pageBy(delta: number) {
    if (!data || retained) return;
    const offset = Math.max(0, data.offset + delta * data.limit);
    set({
      offset: offset ? String(offset) : '',
      version: data.source_version ?? '',
    });
    results.current?.focus();
    results.current?.scrollIntoView({ block: 'start' });
  }
  const close = () => open('');
  return (
    <main id="main" className="f-page inv-main inv-research-topic recent-page">
      <div className="inv-content f-content">
        <ResearchAreaHeader
          topic="bills"
          active="activity"
          query={() => location.searchParams.get('q') || ''}
        />
        <div className="recent-tools">
          <div className="recent-days" role="group" aria-label="Minnesota time">
            {['Today', 'Yesterday', 'Custom'].map((name) => (
              <button
                key={name}
                type="button"
                aria-pressed={state.when === name.toLowerCase()}
                aria-haspopup={name === 'Custom' ? 'dialog' : undefined}
                aria-expanded={name === 'Custom' ? panel === 'custom' : undefined}
                onClick={() => {
                  if (name !== 'Custom') {
                    const when = name.toLowerCase();
                    if (when === state.when && !state.offset && !state.version) {
                      if (!read.pending) retry();
                    } else {
                      update({ when, start: '', end: '' });
                    }
                    return;
                  }
                  changeStart(state.start);
                  changeEnd(state.end);
                  invalid(false);
                  open('custom');
                }}
              >
                {name}
              </button>
            ))}
            {panel === 'custom' && (
              <Panel label="Custom" close={close}>
                <form
                  noValidate
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (!start || !end || start > today || end > today) {
                      invalid(true);
                      return;
                    }
                    const [a, b] = [start, end].sort();
                    update({ when: 'custom', start: a, end: b });
                    close();
                  }}
                >
                  <div className="rf-fields">
                    <label>
                      Start date
                      <input
                        type="date"
                        value={start}
                        max={today}
                        onChange={(e) => changeStart(e.target.value)}
                      />
                    </label>
                    <label>
                      End date
                      <input
                        type="date"
                        value={end}
                        max={today}
                        onChange={(e) => changeEnd(e.target.value)}
                      />
                    </label>
                  </div>
                  {error && <p role="alert">Choose a start and end date on or before today</p>}
                  <div className="recent-actions">
                    <button type="submit" className="f-btn">
                      Apply dates
                    </button>
                  </div>
                </form>
              </Panel>
            )}
          </div>
          <div className="rf-wrap">
            <button
              type="button"
              className="rf-trigger"
              aria-haspopup="dialog"
              aria-expanded={panel === 'filters'}
              onClick={() => open('filters')}
            >
              <FilterIcon />
              Filters{active.length > 0 && <span>{active.length}</span>}
            </button>
            {panel === 'filters' && (
              <Panel label="Filters" close={close}>
                <h3>Filters</h3>
                <div className="rf-fields">
                  {choices.map(({ key, label, all, items }) => (
                    <label key={key}>
                      {label}
                      <select
                        value={state[key]}
                        onChange={(e) => update({ [key]: e.target.value })}
                      >
                        <option value="">{all}</option>
                        {state[key] && !items.some((c) => c.id === state[key]) && (
                          <option value={state[key]}>{label}</option>
                        )}
                        {items.map((c) => (
                          <option key={c.id} value={c.id}>
                            {c.name}
                          </option>
                        ))}
                      </select>
                    </label>
                  ))}
                </div>
                <div className="rf-actions recent-actions">
                  {active.length > 0 && (
                    <button type="button" onClick={() => update(filters)}>
                      Clear filters
                    </button>
                  )}
                  <button type="button" onClick={close}>
                    Done
                  </button>
                </div>
              </Panel>
            )}
          </div>
        </div>
        {active.length > 0 && (
          <div className="recent-active">
            {active.map(({ key, text }) => (
              <button
                type="button"
                key={key}
                aria-label={'Remove ' + text}
                className="f-btn f-btn-secondary"
                onClick={() => update({ [key]: '' })}
              >
                {text} <span aria-hidden="true">×</span>
              </button>
            ))}
            <button type="button" className="f-btn f-btn-secondary" onClick={() => update(filters)}>
              Clear filters
            </button>
          </div>
        )}
        <div ref={results} tabIndex={-1} className="recent-results">
          {displayedDate && <p className="recent-scope">{displayedDate} · Minnesota time</p>}
          <div className="recent-note">
            <span aria-hidden="true">ⓘ</span>
            <div>
              New entries can take time to appear. Hearing records are partial.
              {state.topic && ' New bills may not have a topic yet.'}
              {!retained &&
                data?.coverage?.missing_minutes?.map(({ committee, dates }) => (
                  <div key={committee}>
                    Senate minutes unavailable for {committee} on {dates.map(day).join(', ')}
                  </div>
                ))}
            </div>
          </div>
          {read.loading && (
            <>
              <LoadingLine>Loading activity…</LoadingLine>
              <div aria-hidden="true">
                <LoadingRows label="Loading activity…" />
              </div>
            </>
          )}
          {(read.updating || (read.pending && !read.loading)) && (
            <LoadingLine>Updating results…</LoadingLine>
          )}
          {failed && (
            <Refused onRetry={read.changed ? restart : read.retry}>
              <span>{read.changed ? 'The source changed' : 'Couldn’t load the records'}</span>
            </Refused>
          )}
          {data && !read.changed && (!retained || data !== invalidated.current) && (
            <div aria-busy={read.updating || read.pending}>
              {retained && data.events.length > 0 && (
                <p>
                  <span>Previous results</span>
                  {displayedDate !== range(data.start_date, data.end_date) &&
                    ' · ' + range(data.start_date, data.end_date)}
                </p>
              )}
              {data.events.length ? (
                <ActivityRows
                  data={data}
                  position={retained ? lastPosition.current : position}
                  showChamber={retained || !state.chamber}
                />
              ) : (
                !retained && (
                  <p className="recent-empty" role="status">
                    No matching activity found
                  </p>
                )
              )}
              {(data.has_more || data.offset > 0) && (
                <nav aria-label="Result pages" className="recent-pager">
                  <button
                    className="f-btn f-btn-secondary"
                    disabled={!data.offset || retained}
                    onClick={() => pageBy(-1)}
                  >
                    Previous
                  </button>
                  <span>Page {Math.floor(data.offset / data.limit) + 1}</span>
                  <button
                    className="f-btn f-btn-secondary"
                    disabled={!data.has_more || retained}
                    onClick={() => pageBy(1)}
                  >
                    Next
                  </button>
                </nav>
              )}
            </div>
          )}
        </div>
      </div>
      <SourcesAndUpdates
        groups={[
          { source: 'Minnesota Legislature', items: ['Bill histories'] },
          { source: 'Minnesota House', items: ['Committee recordings'] },
          { source: 'Minnesota Senate', items: ['Committee bill indexes', 'Committee minutes'] },
        ]}
      />
    </main>
  );
}
