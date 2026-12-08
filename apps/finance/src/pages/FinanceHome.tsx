import { useEffect } from 'react';
import { useFinanceSession } from '../auth/session';
import { FollowingSummary } from '../following/FollowingPage';
import { examples } from '../investigation/dashboardMatches';
import { investigate } from '../investigation/navigation';
import { ResearchCards } from '../investigation/ResearchDirectory';
import { media, topics } from '../investigation/researchTopics';
import { withFrom } from '../returnContext';
import { Link, navigate, useLocation } from '../router';
import { RecordLookup } from '../search/RecordLookup';
import { useWorkspace, type WorkspaceSummary } from '../workspace/api';
import { WorkspaceNav } from '../workspace/WorkspaceNav';
import '../investigation/investigation.css';
import '../investigation/discovery.css';
import './dashboard.css';

export function FinanceHome() {
  const location = useLocation();
  const here = location.pathname + location.search;
  const { canUseWorkspace } = useFinanceSession();
  const summary = useWorkspace<WorkspaceSummary>(canUseWorkspace ? 'summary' : null);
  useEffect(() => {
    if (window.location.hash === '#following')
      navigate('/following' + location.search, { replace: true });
  }, [location.hash, location.search]);
  return (
    <main id="main" className="f-page dashboard">
      {canUseWorkspace && <WorkspaceNav variant="dashboard" counts={summary.data ?? undefined} />}
      <div className="dashboard-body">
        <h1 tabIndex={-1}>Dashboard</h1>
        <section className="inv-research-region" aria-labelledby="dashboard-mn">
          <h2 id="dashboard-mn">Minnesota</h2>
          <ResearchCards items={topics} from={here} />
        </section>
        <section className="inv-research-region" aria-labelledby="dashboard-us">
          <h2 id="dashboard-us">United States</h2>
          <ResearchCards items={[media]} from={here} />
        </section>
        <RecordLookup dashboard />
        <section className="inv-examples">
          <h2>Explore Minnesota campaign money</h2>
          <div className="inv-links">
            {examples.map((q) => (
              <Link key={q} to={withFrom(investigate(q), here)}>
                {q}
              </Link>
            ))}
          </div>
        </section>
        <FollowingSummary />
      </div>
    </main>
  );
}
