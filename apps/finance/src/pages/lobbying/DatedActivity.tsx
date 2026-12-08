import { apiPath, useRead } from '../../api/read';
import { Link, useLocation } from '../../router';
import { withFrom } from '../../returnContext';
import { hrefFor } from '../../routes';
import { formatDay } from '../../ui/money';
import { Refused } from '../../ui/controls';

type Activity = {
  date: string;
  firm: string | null;
  lobbyist: string;
  registration: string;
  activity: string;
  note: string;
  client: string;
  entity_id: string;
  sources: {
    url: string;
    page: number | null;
    label: string;
    locator: string;
  }[];
};
export function DatedActivity({
  firms = false,
  firm = '',
  query = '',
  registration = '',
  compact = false,
}: {
  firms?: boolean;
  firm?: string;
  query?: string;
  registration?: string;
  compact?: boolean;
}) {
  const loc = useLocation();
  const here = loc.pathname + loc.search;
  const read = useRead<{ rows: Activity[] }>(
    apiPath(['finance', 'lobbying', 'activity'], {
      firms: firms || null,
      firm,
      q: query,
      registration,
    }),
    { keepPrevious: Boolean(query) },
  );
  if (compact && (!read.data?.rows?.length || read.failed || read.updating)) return null;
  return (
    <section className="lbl-section">
      <h2 className="f-section-title">
        {firm || (firms ? 'Lobbying firms' : 'Lobbyist activity')}
      </h2>
      {firms && <p>Firms named in dated lobbying records</p>}
      {read.updating && <p role="status">Updating activity results…</p>}
      {read.failed ? (
        <Refused onRetry={read.retry} retrying={read.pending}>
          Couldn’t load dated lobbying records
        </Refused>
      ) : !read.data ? (
        <p role="status">Loading activity…</p>
      ) : !read.data.rows.length ? (
        <p>No dated lobbying records are held for this selection</p>
      ) : (
        <ul className="lb-dated">
          {read.data.rows.map((r) => (
            <li key={r.registration + r.date}>
              <h3>{r.activity}</h3>
              <p>
                {formatDay(r.date)} ·{' '}
                <Link to={withFrom(hrefFor('lobbyist', { id: r.registration }), here)}>
                  {r.lobbyist}
                </Link>{' '}
                for{' '}
                <Link to={withFrom(hrefFor('principal', { id: r.entity_id }), here)}>
                  {r.client}
                </Link>
              </p>
              {r.firm && (
                <p>
                  Firm named on the agenda ·{' '}
                  {firm ? (
                    r.firm
                  ) : (
                    <Link
                      to={withFrom(
                        loc.pathname === hrefFor('research-topic', { topic: 'lobbying' })
                          ? hrefFor(
                              'research-topic',
                              { topic: 'lobbying' },
                              { tab: 'lobbyists', mode: 'firms', firm: r.firm },
                            )
                          : hrefFor(
                              'lobbying',
                              {},
                              { tab: 'lobbyists', role: 'firms', firm: r.firm },
                            ),
                        here,
                      )}
                    >
                      {r.firm}
                    </Link>
                  )}
                </p>
              )}
              <p>{r.note}</p>
              <details>
                <summary>View sources</summary>
                <ul>
                  {r.sources.map((s) => (
                    <li key={s.url + (s.page || '')}>
                      <a
                        href={s.url + (s.page ? '#page=' + s.page : '')}
                        target="_blank"
                        rel="noreferrer"
                      >
                        {s.label}
                        {s.page ? ' · page ' + s.page : ''}
                      </a>
                      <p>{s.locator}</p>
                    </li>
                  ))}
                </ul>
              </details>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
