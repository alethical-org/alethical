import { useRef } from 'react';
import { apiPath, useRead } from '../api/read';
import { useAddressState } from '../ui/addressState';
import { Refused, LoadingRows } from '../ui/controls';
import { KeepFindings } from '../workspace/actions';
import type { Scalar } from '../workspace/api';
import { chartCsv, downloadFile, money } from '../workspace/outputs';
import { day, external } from '../workspace/pieces';
import './profileGeography.css';

interface Bucket {
  key: string;
  label: string;
  count: number;
  amount: string;
}
interface Geography {
  registration: string;
  year: number;
  source_version: string;
  finding_id: string;
  groups: Bucket[];
  group: string | null;
  offset: number;
  total: number;
  rows: {
    row_number: number;
    contributor: string | null;
    date: string | null;
    amount: string;
    state: string | null;
  }[];
  source: { source: string; source_url: string; retrieved_at: string | null };
  csv: Record<string, Scalar>[];
}
export function ProfileGeography({
  registration,
  year,
  name,
  from,
  defaultOpen = false,
}: {
  registration: string;
  year: number;
  name: string;
  from: string;
  defaultOpen?: boolean;
}) {
  const [view, set] = useAddressState({ geography: '', area: '', donorPage: '1' });
  const open = view.geography === registration || (!view.geography && defaultOpen);
  const group = ['minnesota', 'other_states', 'unknown'].includes(view.area) ? view.area : '';
  const page = Math.max(1, Math.trunc(Number(view.donorPage) || 1));
  const pinned = useRef<{ key: string; version: string } | null>(null);
  const key = registration + '-' + year;
  const read = useRead<Geography>(
    open
      ? apiPath(['finance', 'profiles', 'contribution-geography'], {
          registration,
          year,
          group,
          offset: (page - 1) * 25,
          version: pinned.current?.key === key ? pinned.current.version : '',
        })
      : null,
  );
  const data = read.data;
  const active = data?.groups.find((g) => g.key === group);
  const max = Math.max(1, ...(data?.groups.map((g) => Math.abs(Number(g.amount))) || []));
  const source = external(data?.source.source_url);
  function choose(area: string, next = 1) {
    if (data) pinned.current = { key, version: data.source_version };
    set({ area, donorPage: String(next) }, { replace: false });
  }
  return (
    <section className="pg-geo">
      <button
        type="button"
        className="pg-disclosure"
        aria-expanded={open}
        onClick={() => {
          pinned.current = null;
          set(
            { geography: open ? 'closed' : registration, area: '', donorPage: '1' },
            { replace: false },
          );
        }}
      >
        Contribution geography <span aria-hidden>{open ? '▾' : '▸'}</span>
      </button>
      {open && (
        <div>
          {read.loading && <LoadingRows />}
          {read.notFound && (
            <p>Contribution geography unavailable for this committee and filing year</p>
          )}
          {read.failed && (
            <Refused
              onRetry={() => {
                pinned.current = null;
                if (group) set({ area: '', donorPage: '1' });
                else read.retry();
              }}
            >
              Couldn’t load contribution geography
            </Refused>
          )}
          {data && !read.loading && !read.failed && (
            <>
              <p>
                Itemized individual cash contributions in {year}, grouped by the ZIP on each record
              </p>
              <div className="pg-bars" aria-label="Contribution geography">
                {data.groups.map((g) => (
                  <button
                    key={g.key}
                    type="button"
                    aria-pressed={g.key === group}
                    onClick={() => choose(g.key === group ? '' : g.key)}
                  >
                    <span>{g.label}</span>
                    <span className="pg-bar" aria-hidden>
                      <i style={{ width: (Math.abs(Number(g.amount)) * 100) / max + '%' }} />
                    </span>
                    <strong>{money(g.amount)}</strong>
                  </button>
                ))}
              </div>
              {active && (
                <section aria-label={active.label + ' contribution rows'}>
                  <h4>
                    {active.label} · {data.total}{' '}
                    {data.total === 1 ? 'contribution' : 'contributions'}
                  </h4>
                  {data.total === 0 ? (
                    <p>No itemized individual cash contributions in this group</p>
                  ) : (
                    <ul className="pg-source-rows">
                      {data.rows.map((row) => (
                        <li key={row.row_number}>
                          <strong>{row.contributor ?? 'Name not reported'}</strong>
                          <span>
                            {row.date ? day(row.date) : 'Date not reported'} · {money(row.amount)}
                            {row.state ? ' · ' + row.state : ''}
                          </span>
                          {source ? (
                            <a href={source} target="_blank" rel="noreferrer">
                              Board download · row {row.row_number}
                            </a>
                          ) : (
                            <span>Board download · row {row.row_number}</span>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                  {data.total > 25 && (
                    <div className="pg-pager">
                      <button
                        className="f-btn-secondary"
                        disabled={page === 1}
                        onClick={() => choose(group, page - 1)}
                      >
                        Previous
                      </button>
                      Page {page} of {Math.ceil(data.total / 25)}
                      <button
                        className="f-btn-secondary"
                        disabled={page * 25 >= data.total}
                        onClick={() => choose(group, page + 1)}
                      >
                        Next
                      </button>
                    </div>
                  )}
                </section>
              )}
              <div className="pg-actions">
                <KeepFindings
                  context={{
                    question: 'Where did ' + name + ' receive individual cash contributions?',
                    scope: { kind: 'donor_geography', registration, year },
                    position: from,
                    trail: [{ label: name, path: from }],
                  }}
                  sourceVersion={data.source_version}
                  findings={[{ id: data.finding_id, title: 'Contribution geography · ' + year }]}
                />
                <button
                  className="f-btn-secondary"
                  onClick={() =>
                    downloadFile(
                      new Blob([chartCsv(data.csv)], { type: 'text/csv;charset=utf-8' }),
                      'Contribution geography - ' + registration + ' - ' + year + '.csv',
                    )
                  }
                >
                  Export chart CSV
                </button>
              </div>
              {source && (
                <p>
                  <a href={source} target="_blank" rel="noreferrer">
                    Board contribution download
                  </a>
                  {data.source.retrieved_at ? ' · Retrieved ' + day(data.source.retrieved_at) : ''}
                </p>
              )}
            </>
          )}
        </div>
      )}
    </section>
  );
}
