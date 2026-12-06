import { useWorkspace } from '../workspace/api';
import type { ReportSummary } from '../workspace/api';
import { formatDay } from '../ui/money';
import { useFinanceSession } from '../auth/session';
import { browse, investigate } from '../investigation/navigation';
import { Link } from '../router';
import { withFrom } from '../returnContext';
import { hrefFor } from '../routes';
import { useSuggestionBox } from '../search/SuggestionBox';
import '../investigation/investigation.css';

const samples = [
  'Which committees paid Dying to Film?',
  'Who paid for videography?',
  'Suite 730',
  'What did KSTP charge for airtime?',
];

export function FinanceHome() {
  const box = useSuggestionBox('home-sg', '/home', investigate);
  const { canEdit } = useFinanceSession();
  const activity = useWorkspace<{
    saved_search_count: number;
    report_count: number;
    recent_drafts: ReportSummary[];
    recent_versions: ReportSummary[];
  }>(canEdit ? 'summary' : null);
  return (
    <main id="main" className="f-page inv-main">
      <div className="inv-home">
        {canEdit && (
          <nav aria-label="Your workspace" className="inv-side">
            <Link to={withFrom(hrefFor('saved-searches'), '/home')}>
              Saved searches {activity.data?.saved_search_count || ''}
            </Link>
            <Link to={withFrom(hrefFor('reports'), '/home')}>
              My Reports {activity.data?.report_count || ''}
            </Link>
          </nav>
        )}
        <div className="inv-home-content">
          <h1 tabIndex={-1}>
            <label htmlFor="home-search">What are you investigating?</label>
          </h1>
          <form role="search" onSubmit={box.submit} className="f-home-search">
            <div ref={box.rootRef} className="f-home-field-wrap">
              <input {...box.inputProps} id="home-search" className="f-field f-home-field" />
              {box.panel && <div className="f-home-sg">{box.panel}</div>}
            </div>
            <button className="f-btn f-home-submit" type="submit">
              Search
            </button>
          </form>
          <p className="inv-hint">A question, name, place, service, industry, suite or signer</p>
          {!box.query.trim() && (
            <section aria-labelledby="try-label" className="inv-examples">
              <h2 id="try-label">Try</h2>
              <div className="inv-links">
                {samples.map((q) => (
                  <Link key={q} to={withFrom(investigate(q), '/home')}>
                    {q}
                  </Link>
                ))}
              </div>
            </section>
          )}
          <section className="inv-browse" aria-labelledby="browse-label">
            <h2 id="browse-label">Browse</h2>
            <p className="f-label">Minnesota</p>
            <div className="inv-links">
              {browse.map(([label, path]) => (
                <Link key={label} to={withFrom(path, '/home')}>
                  {label}
                </Link>
              ))}
            </div>
          </section>
          {activity.failed && canEdit && (
            <button className="f-btn-secondary" onClick={activity.retry}>
              Retry loading your workspace
            </button>
          )}
          {activity.data &&
            [
              ['Continue a draft', activity.data.recent_drafts ?? []],
              ['Recent reports', activity.data.recent_versions ?? []],
            ].map(([label, items]) => {
              const reports = items as ReportSummary[];
              return (
                reports.length > 0 && (
                  <section key={String(label)} className="inv-card">
                    <h2>{String(label)}</h2>
                    {reports.map((r) => (
                      <p key={r.id}>
                        <Link
                          to={withFrom(
                            hrefFor(
                              'report',
                              { id: r.id },
                              r.status === 'saved' && r.latest_version
                                ? { version: String(r.latest_version) }
                                : {},
                            ),
                            '/home',
                          )}
                        >
                          {r.title}
                        </Link>{' '}
                        · {formatDay(r.updated_at.slice(0, 10))}
                      </p>
                    ))}
                  </section>
                )
              );
            })}
        </div>
      </div>
    </main>
  );
}
