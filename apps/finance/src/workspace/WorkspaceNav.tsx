import { Link, useLocation } from '../router';
import { hrefFor } from '../routes';
import { withFrom } from '../returnContext';
import { useWorkspace, type WorkspaceSummary } from './api';
import './workspaceNav.css';

export const workspaceDestinations = [
  ['following', 'Following', 'following_count'],
  ['saved-searches', 'Saved searches', 'saved_search_count'],
  ['reports', 'My Reports', 'report_count'],
] as const;

export function WorkspaceNav({
  active,
  variant,
  counts: supplied,
}: {
  counts?: WorkspaceSummary;
  variant?: 'dashboard';
  active?: 'following' | 'reports' | 'saved-searches';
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
    </nav>
  );
}
