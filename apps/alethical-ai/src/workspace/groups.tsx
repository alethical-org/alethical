import {
  useWorkspace,
  type MatterDetail,
  type MatterSummary,
  type WatchDetail,
  type WatchSummary,
} from './api';
import { ReportRow } from './WorkspacePage';
import { day, Load, LocalLink, Paged, Source, WorkspaceRow } from './pieces';

const matterTypes = {
  client: 'Client',
  engagement: 'Engagement',
  campaign: 'Campaign',
  issue: 'Issue',
} as const;
export function Matters() {
  return (
    <>
      <div className="wk-head">
        <h1 tabIndex={-1}>Clients and matters</h1>
      </div>
      <section className="wk-entry-list">
        <Paged<MatterSummary>
          resource="matters"
          empty="No clients or matters yet"
          render={(m) => (
            <WorkspaceRow
              path={'/clients/' + m.id}
              name={m.name}
              detail={[
                m.report_count + (m.report_count === 1 ? ' report' : ' reports'),
                m.created_at && 'Created ' + day(m.created_at),
              ]
                .filter(Boolean)
                .join(' · ')}
              trailing={<span className="wk-kind">{matterTypes[m.type]}</span>}
            />
          )}
        />
      </section>
    </>
  );
}
export function Matter({ id }: { id: string }) {
  const read = useWorkspace<MatterDetail>('matters/' + id);
  return (
    <Load read={read}>
      {(m) => (
        <>
          <div className="wk-matter-type">
            <span className="wk-kind">{matterTypes[m.type]}</span>
          </div>
          <div className="wk-head">
            <h1 tabIndex={-1}>{m.name}</h1>
          </div>
          {m.children.length > 0 && (
            <section className="wk-card">
              <h2>Matters</h2>
              <ul className="wk-list">
                {m.children.map((child) => (
                  <li key={child.id}>
                    <WorkspaceRow
                      path={'/clients/' + child.id}
                      name={child.name}
                      trailing={matterTypes[child.type]}
                    />
                  </li>
                ))}
              </ul>
            </section>
          )}
          <div className="wk-detail-columns">
            <section className="wk-detail-section">
              <h2>Related reports</h2>
              {m.reports.length ? (
                <ul className="wk-list">
                  {m.reports.map((r) => (
                    <li key={r.id}>
                      <ReportRow report={r} />
                    </li>
                  ))}
                </ul>
              ) : (
                <p>No related reports</p>
              )}
            </section>
            <section className="wk-detail-section">
              <h2>Related research</h2>
              {m.saved_searches.length ? (
                <ul className="wk-list">
                  {m.saved_searches.map((s) => (
                    <li key={s.id}>
                      <WorkspaceRow path={s.context.position} name={s.context.question} />
                    </li>
                  ))}
                </ul>
              ) : (
                <p>No related research</p>
              )}
            </section>
          </div>
        </>
      )}
    </Load>
  );
}
export function Watchlists() {
  return (
    <>
      <div className="wk-head">
        <h1 tabIndex={-1}>Watchlists</h1>
      </div>
      <section className="wk-entry-list">
        <Paged<WatchSummary>
          resource="watchlists"
          empty="No watchlists yet"
          render={(w) => (
            <WorkspaceRow
              path={'/watchlists/' + w.id}
              name={w.name}
              detail={[
                w.subject_count + (w.subject_count === 1 ? ' subject' : ' subjects'),
                w.created_at && 'Created ' + day(w.created_at),
              ]
                .filter(Boolean)
                .join(' · ')}
            />
          )}
        />
      </section>
    </>
  );
}
export function Watchlist({ id }: { id: string }) {
  const read = useWorkspace<WatchDetail>('watchlists/' + id);
  return (
    <Load read={read}>
      {(w) => (
        <>
          <h1 tabIndex={-1}>{w.name}</h1>
          <div className="wk-detail-columns">
            <section className="wk-detail-section">
              <h2>Updates</h2>
              {w.updates.length ? (
                <ul className="wk-list">
                  {w.updates.map((u, i) => (
                    <li key={i}>
                      <LocalLink path={u.path}>{u.title}</LocalLink> · {day(u.observed_at)}
                      <Source citation={u.citation} />
                    </li>
                  ))}
                </ul>
              ) : (
                !w.gaps.length && <p>No new updates</p>
              )}
              {w.gaps.map((g) => (
                <p key={g}>{g}</p>
              ))}
            </section>
            <section className="wk-detail-section">
              <div className="wk-head">
                <h2>Subjects</h2>
              </div>
              {w.subjects.length ? (
                <ul className="wk-list">
                  {w.subjects.map((s) => (
                    <li key={s.kind + s.id}>
                      <WorkspaceRow path={s.path} name={s.label} detail={s.kind} />
                    </li>
                  ))}
                </ul>
              ) : (
                <p>No subjects yet</p>
              )}
            </section>
          </div>
        </>
      )}
    </Load>
  );
}
