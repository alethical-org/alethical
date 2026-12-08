import { useResearchSession } from '../auth/session';
import { RecordLink } from '../investigation/accountControls';
import { useWorkspace } from '../workspace/api';
import type { FollowRole, Watch } from './data';

const groups = {
  committee: { key: 'accounts', singular: 'account', plural: 'accounts' },
  donor: { key: 'donors', singular: 'donor name', plural: 'donor names' },
  vendor: { key: 'vendors', singular: 'vendor name', plural: 'vendor names' },
};

export function SectionFollowing({ role }: { role: Exclude<FollowRole, 'treasurer'> }) {
  const { canUseWorkspace } = useResearchSession();
  const group = groups[role];
  const read = useWorkspace<{ total: number; items: Watch[] }>(
    'tracking?group=' + group.key + '&limit=3',
  );
  if (!canUseWorkspace) return null;
  const total = read.data?.total;
  return (
    <section className="acct-following">
      <h2>Following</h2>
      {typeof total === 'number' && (
        <p>
          {total.toLocaleString('en-US')} {total === 1 ? group.singular : group.plural}
        </p>
      )}
      {role === 'vendor' && read.data?.items?.length ? (
        <ul>
          {read.data.items.map((w) => (
            <li key={w.id}>
              <RecordLink to={w.path}>{w.label}</RecordLink>
            </li>
          ))}
        </ul>
      ) : null}
      <RecordLink to={'/following?ff=' + group.key}>See activity in Following</RecordLink>
    </section>
  );
}
