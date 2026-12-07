import { useState } from 'react';
import { apiPath, useRead } from '../../api/read';
import { centralDateLabel } from '@alethical/shared/moneyLanding';
import { Link } from '../../router';
import { BOARD_DIRECTORY } from '../../sourceLinks';
import { hrefFor } from '../../routes';
import { withFrom } from '../../returnContext';

interface Observation {
  snapshot_id: string;
  copied_at: string;
  source_url: string;
  entity_id: number;
  registration_number: string;
  principal_name: string;
  lobbyist_name: string;
}
export function RegistrationHistory({
  principal,
  id,
  from,
  missingTitle,
}: {
  principal: boolean;
  id: string;
  from: string;
  missingTitle?: string;
}) {
  const [offset, setOffset] = useState(0);
  const path = apiPath(
    ['lobbying', principal ? 'principals' : 'lobbyists', id, 'earlier-registrations'],
    { offset },
  );
  const read = useRead<{ rows: Observation[]; next_offset: number | null }>(path);
  const data = read.dataPath === path ? read.data : null;
  const first = data?.rows?.[0];
  if (missingTitle && !first && !read.failed) {
    return read.loading || read.pending ? (
      <p role="status">Loading earlier registrations…</p>
    ) : (
      <h1 className="f-page-title">{missingTitle}</h1>
    );
  }
  return (
    <>
      {missingTitle && first && (
        <header className="lb-header">
          <h1 className="f-page-title">{principal ? first.principal_name : first.lobbyist_name}</h1>
          <p>
            {principal ? 'State entity ID' : 'Registration number'} {id}
          </p>
        </header>
      )}
      <h3>Former</h3>
      <p className="f-scope">Historical registrations unavailable for this period</p>
      {data?.rows?.length ? (
        <div>
          <h3>Earlier registrations · status unconfirmed</h3>
          <ul className="lb-list">
            {data.rows.map((r) => (
              <li
                key={[r.snapshot_id, r.registration_number, r.entity_id, r.principal_name].join(
                  ':',
                )}
              >
                <Link
                  to={withFrom(
                    hrefFor(
                      principal ? 'lobbyist' : 'principal',
                      {
                        id: principal ? r.registration_number : String(r.entity_id),
                      },
                      { earlier: '1' },
                    ),
                    from,
                  )}
                >
                  {principal ? r.lobbyist_name : r.principal_name}
                </Link>
                <details>
                  <summary>Roster copied {centralDateLabel(r.copied_at)}</summary>
                  <p>
                    {r.lobbyist_name} · Registration {r.registration_number} · {r.principal_name} ·
                    State entity {r.entity_id}
                  </p>
                  <a href={r.source_url} target="_blank" rel="noreferrer">
                    {r.source_url === BOARD_DIRECTORY
                      ? 'View source directory'
                      : 'Board registration download'}
                  </a>
                </details>
              </li>
            ))}
          </ul>
          {(offset > 0 || data.next_offset != null) && (
            <div className="wk-actions">
              {offset > 0 && (
                <button
                  className="f-btn f-btn-secondary"
                  onClick={() => setOffset(Math.max(0, offset - 10))}
                >
                  Previous
                </button>
              )}
              {data.next_offset != null && (
                <button
                  className="f-btn f-btn-secondary"
                  onClick={() => setOffset(data.next_offset!)}
                >
                  Next
                </button>
              )}
            </div>
          )}
        </div>
      ) : null}
      {read.failed && (
        <p role="alert">
          Couldn’t load earlier roster records{' '}
          <button className="f-btn f-btn-secondary" onClick={read.retry}>
            Try again
          </button>
        </p>
      )}
    </>
  );
}
