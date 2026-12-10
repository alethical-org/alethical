import { Link, useLocation, workspaceOrigin, workspaceView } from '../router';
import { hrefFor } from '../routes';
import { namedReturn, returnTarget, withFrom } from '../returnContext';
import { useBand } from '../ui/band';
import { BackLink } from '../ui/parts';
import { useAdminAccess, usePendingCount } from '../pages/policyAds/admin';
import { useWorkspace, type WorkspaceSummary } from './api';
import './workspaceNav.css';

export const workspaceDestinations = [
  ['following', 'Following', 'following_count'],
  ['saved-searches', 'Saved searches', 'saved_search_count'],
  ['reports', 'My reports', 'report_count'],
  // The customer's own ad requests; no count.
  ['policy-ads', 'Policy ad studio', null],
] as const;

type WorkspaceSection = (typeof workspaceDestinations)[number][0];

export function WorkspacePageNavigation({
  active,
  openReport = false,
}: {
  active: WorkspaceSection;
  openReport?: boolean;
}) {
  const band = useBand();
  const location = useLocation();
  if (band !== 'phone') return <WorkspaceNav active={active} />;

  const origin = workspaceOrigin();
  const earlier = namedReturn(origin?.to ?? null) ?? returnTarget(location.search);
  const fallback = openReport
    ? { to: hrefFor('reports'), name: 'My reports' }
    : { to: hrefFor('home'), name: 'Dashboard' };
  const target =
    earlier && workspaceView(new URL(earlier.to, location)) !== workspaceView(location)
      ? earlier
      : fallback;
  return <BackLink {...target} workspaceBack />;
}

export function WorkspaceNav({
  active,
  variant,
  counts: supplied,
}: {
  counts?: WorkspaceSummary;
  variant?: 'dashboard';
  active?: WorkspaceSection;
}) {
  const location = useLocation();
  const summary = useWorkspace<WorkspaceSummary>(supplied ? null : 'summary');
  const counts = supplied ?? summary.data;
  return (
    <nav
      aria-label="Your workspace"
      className={variant === 'dashboard' ? 'wk-nav wk-nav-dashboard' : 'wk-nav'}
    >
      {workspaceDestinations.map(([route, title, key]) => (
        <Link
          key={route}
          to={
            location.pathname === hrefFor(route)
              ? location.pathname + location.search
              : withFrom(hrefFor(route), location.pathname + location.search)
          }
          aria-current={
            active === route
              ? location.pathname === hrefFor(route)
                ? 'page'
                : 'location'
              : undefined
          }
        >
          <span>{title}</span>
          {key && !!counts?.[key] && <span className="wk-nav-count">{counts[key]}</span>}
        </Link>
      ))}
      <AdminGroup here={location.pathname + location.search} />
    </nav>
  );
}

/** Alethical admins only: Policy ad reviews in its own group below the reader's
 * saved work, with how many requests wait for review (hidden at 0). */
function AdminGroup({ here }: { here: string }) {
  const isAdmin = useAdminAccess();
  const pending = usePendingCount(isAdmin);
  if (!isAdmin) return null;
  return (
    <div className="wk-nav-admin">
      <div id="wk-nav-admin-label" className="wk-nav-admin-label">
        Admin
      </div>
      <ul aria-labelledby="wk-nav-admin-label">
        <li>
          <Link to={withFrom(hrefFor('policy-ad-reviews'), here)}>
            <span>Policy ad reviews</span>
            {!!pending && <span className="wk-nav-count">{pending}</span>}
          </Link>
        </li>
      </ul>
    </div>
  );
}
