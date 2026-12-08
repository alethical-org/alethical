import { apiPath, useRead } from '../../api/read';
import { withFrom } from '../../returnContext';
import { Link, useLocation } from '../../router';
import { hrefFor } from '../../routes';
import { citationAction, citationHref } from '../../sourceLinks';
import { formatDay } from '../../ui/money';
import type { Citation } from '../../workspace/api';
import './roles.css';

type Connection = {
  registration: string;
  fund: string;
  principal_id: string;
  principal: string;
  signer: string;
  heading: string;
  date: string;
  printed_role: string;
  other_role: string;
  citation: Citation;
  council_records: { label: string; detail: string; citation: Citation }[];
};

function Source({ citation, label }: { citation: Citation; label: string }) {
  const url = citationHref(citation);
  return url ? (
    <a className="f-dest" href={url} target="_blank" rel="noreferrer">
      {citationAction(citation, label)}
    </a>
  ) : null;
}

export function UnionFundConnection({ on }: { on: 'council' | 'fund' | 'signature' }) {
  const loc = useLocation();
  const here = loc.pathname + loc.search;
  const path = apiPath(['finance', 'role-records'], {
    view: 'officers',
    committee: '30686',
    limit: 100,
  });
  const answer = useRead<{ fund_connection?: Connection | null }>(path, { sharePending: true });
  const data = answer.dataPath === path ? answer.data?.fund_connection : null;
  const council = on === 'council';
  return (
    <section className="role-expanded">
      <h2>
        {council ? 'Parent, locals and funds' : on === 'fund' ? 'Connections' : 'Roles as signed'}
      </h2>
      {answer.failed ? (
        <p role="alert">
          Couldn’t load the dated connection <button onClick={answer.retry}>Try again</button>
        </p>
      ) : !answer.data ? (
        <p role="status">Loading the dated connection…</p>
      ) : !data || data.principal_id !== '900' || data.registration !== '30686' ? (
        <p>No dated connection is available</p>
      ) : (
        <>
          {council &&
            data.council_records.map((record) => (
              <article className="role-summary" key={record.label}>
                <h3>{record.label}</h3>
                <p>{record.detail}</p>
                <Source
                  citation={record.citation}
                  label={record.citation.locator || 'View source'}
                />
              </article>
            ))}
          <article className="role-summary">
            <h3>
              Letter dated {formatDay(data.date)}, headed “{data.heading}”
            </h3>
            <p>{data.signer} signed in 2 roles</p>
            <ul>
              <li>{data.printed_role}</li>
              <li>{data.other_role}</li>
            </ul>
            <p>
              The letter leaves fund ownership, membership and the start and end of both roles
              unknown
            </p>
            <Source citation={data.citation} label="Open the letter, page 40 (PDF)" />
            {on !== 'fund' && (
              <p>
                <Link
                  to={withFrom(
                    hrefFor('committee', { id: data.registration }, { tab: 'fund' }),
                    here,
                  )}
                >
                  {data.fund} · #{data.registration}
                </Link>
              </p>
            )}
            {!council && (
              <p>
                <Link to={withFrom(hrefFor('principal', { id: data.principal_id }), here)}>
                  {data.principal} · State entity ID {data.principal_id}
                </Link>
              </p>
            )}
          </article>
          {council && (
            <p className="f-scope">
              The fund reports its contributions and outside spending separately. This council’s
              lobbying reports cover the organization as a whole.
            </p>
          )}
        </>
      )}
    </section>
  );
}
