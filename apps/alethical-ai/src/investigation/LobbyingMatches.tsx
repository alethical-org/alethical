import { apiPath, useRead } from '../api/read';
import { Link, useLocation } from '../router';
import { withFrom } from '../returnContext';
import { hrefFor } from '../routes';
import { Refused } from '../ui/controls';

/** Show other roles only while searching. Each row keeps the source's role and identity. */
export function LobbyingMatches({ tab, query }: { tab: string; query: string }) {
  const location = useLocation();
  const from = location.pathname + location.search;
  const clients = tab === 'lobbyists';
  const group = clients ? 'clients-and-organizations' : 'lobbyists';
  const role = clients ? 'Lobbying association' : 'Registered lobbyist';
  const read = useRead<{
    total: number;
    findings: { id: string; title: string; path?: string }[];
  }>(
    apiPath(['finance', 'research', 'lobbying'], {
      tab: group,
      q: query,
      limit: 5,
    }),
    { sharePending: true },
  );
  if (read.failed)
    return (
      <Refused onRetry={read.retry} retrying={read.pending}>
        Couldn’t load matching {clients ? 'associations' : 'lobbyists'}
      </Refused>
    );
  if (!read.data?.findings.length || read.updating) return null;
  return (
    <section className="lbl-section">
      <h2 className="f-section-title">
        {clients ? 'Matching lobbying associations' : 'Matching lobbyists'}
      </h2>
      <ul>
        {read.data.findings.map((record) => (
          <li key={record.id}>
            {record.path ? (
              <Link to={withFrom(record.path, from)}>{record.title}</Link>
            ) : (
              record.title
            )}{' '}
            · {role}
          </li>
        ))}
      </ul>
      {read.data.total > read.data.findings.length && (
        <Link
          to={withFrom(
            hrefFor('research-topic', { topic: 'lobbying' }, { tab: group, q: query }),
            from,
          )}
        >
          All matching {clients ? 'associations' : 'lobbyists'}
        </Link>
      )}
    </section>
  );
}
