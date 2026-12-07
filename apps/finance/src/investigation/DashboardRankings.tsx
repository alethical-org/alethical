import { useEffect, useRef, useState } from 'react';
import { apiPath, useRead } from '../api/read';
import { useFinanceSession } from '../auth/session';
import { Link, useLocation } from '../router';
import { returnTarget, withFrom } from '../returnContext';
import { readDraft, saveDraft } from '../ui/drafts';
import { formatDay, formatMoney } from '../ui/money';
import { SaveSearch, SaveInvestigation, KeepFindings } from '../workspace/actions';
import type { FindingChoice, SavedInvestigation } from '../workspace/api';
import type { Finding } from './Investigation';
import { DashboardRankingsRecords } from './DashboardRankingsRecords';
import './DashboardRankings.css';

export type RankingKind =
  'party-donors' | 'house-spending' | 'lobbyist-donors' | 'outside-spending';
type RankingRow = {
  key: string;
  label: string;
  amounts: Record<string, string | null>;
  count?: number;
  counts?: Record<string, number>;
  note?: string;
};
type Group = {
  key: string;
  label: string;
  from_date?: string | null;
  to_date?: string | null;
  rows: RankingRow[];
  note?: string;
  total?: number;
};
type Ranking = {
  from_date?: string | null;
  to_date?: string | null;
  excluded?: { label: string; reason: string }[];
  groups: Group[];
  records: Finding[];
  total: number;
  title?: string;
  note?: string;
  source_version?: string;
};
const pageSize = 50;
const outsideMeasures = ['support', 'oppose', 'unreported'];
const measures: Record<string, string> = {
  support: 'Support',
  oppose: 'Oppose',
  unreported: 'Direction not reported',
};

export function rankingBack(location: URL) {
  const back = returnTarget(location.search) ?? {
    to: '/home',
    name: 'Dashboard',
  };
  const label = location.searchParams.get('rankBack');
  return label && back.to.startsWith('/investigate?') ? { ...back, name: label } : back;
}

function period(start?: string | null, end?: string | null) {
  const first = formatDay(start),
    last = formatDay(end);
  if (!first && !last) return null;
  if (!first) return 'Filings cover through ' + last;
  if (!last) return 'Filings cover from ' + first;
  if (start === end) return 'Filings cover ' + first;
  return (
    'Filings cover ' +
    (start?.slice(0, 4) === end?.slice(0, 4) ? first.split(',')[0] : first) +
    ' – ' +
    last
  );
}

function resultLink(
  location: URL,
  group: string,
  key: string,
  measure: string,
  back: string,
  version: string,
) {
  const params = new URLSearchParams(location.search);
  for (const name of ['from', 'savedInvestigation', 'rankOffset', 'rankMeasure', 'version'])
    params.delete(name);
  params.set('rankGroup', group);
  params.set('rankKey', key);
  params.set('rankBack', back);
  if (version) params.set('rankVersion', version);
  if (measure) params.set('rankMeasure', measure);
  return withFrom(location.pathname + '?' + params, location.pathname + location.search);
}

function GroupTable({
  group,
  kind,
  location,
  version,
  showPeriod,
}: {
  group: Group;
  kind: RankingKind;
  location: URL;
  version: string;
  showPeriod: boolean;
}) {
  const party = kind === 'party-donors';
  const house = kind === 'house-spending';
  const outside = kind === 'outside-spending';
  const categories = house && group.key === 'categories';
  const cols = outside
    ? outsideMeasures.filter(
        (m) => m !== 'unreported' || group.rows.some((r) => Object.hasOwn(r.amounts, 'unreported')),
      )
    : ['total'];
  const countLabel = house ? 'Payments' : 'Contributions';
  const hasCount = !outside && group.rows.some((r) => r.count != null);
  const hasReason = kind === 'lobbyist-donors' && group.rows.some((r) => r.note);
  const rowHeading = party
    ? 'Donor'
    : house
      ? categories
        ? 'Expense category'
        : 'Vendor'
      : outside
        ? 'Outside group'
        : 'Lobbyist';
  const backName = party
    ? group.label + ' donors'
    : categories
      ? 'expense categories'
      : house
        ? group.label
        : outside
          ? 'outside groups'
          : 'lobbyists';
  const amountLabel = (measure: string) =>
    party ? 'Total to ' + group.label : house ? 'Total paid' : (measures[measure] ?? 'Total given');
  const dates = period(group.from_date, group.to_date);
  return (
    <section className="rank-group">
      <h2 className={categories || group.key === 'outside' ? 'f-visually-hidden' : undefined}>
        {group.label}
      </h2>
      {showPeriod && dates && <p className="rank-period">{dates}</p>}
      {group.key === 'outside' && (
        <p className="rank-note">
          Ranked by all reported spending · support and opposition are never netted
        </p>
      )}
      {group.note && <p className="rank-note">{group.note}</p>}
      {group.rows.length > 0 ? (
        <div className="rank-table-wrap">
          <table
            role="table"
            aria-label={group.label}
            className={'rank-table' + (outside ? ' rank-by-direction' : '')}
          >
            <thead role="rowgroup">
              <tr role="row">
                <th role="columnheader" scope="col">
                  {rowHeading}
                </th>
                {cols.map((m) => (
                  <th role="columnheader" scope="col" className="rank-number" key={m}>
                    {outside ? amountLabel(m) : 'Total'}
                  </th>
                ))}
                {hasCount && (
                  <th role="columnheader" scope="col" className="rank-number">
                    {countLabel}
                  </th>
                )}
                {hasReason && (
                  <th role="columnheader" scope="col">
                    Reason
                  </th>
                )}
              </tr>
            </thead>
            <tbody role="rowgroup">
              {group.rows.map((row) => {
                const rowHref = resultLink(
                  location,
                  group.key,
                  row.key,
                  categories ? '' : 'total',
                  backName,
                  version,
                );
                return (
                  <tr role="row" key={row.key}>
                    <th role="rowheader" scope="row">
                      <Link
                        to={rowHref}
                        data-return-key={JSON.stringify([group.key, row.key, 'name'])}
                      >
                        {row.label}
                      </Link>
                      {row.note && !hasReason && <small>{row.note}</small>}
                    </th>
                    {cols.map((m) => {
                      const amount = formatMoney(row.amounts[m]);
                      return (
                        <td
                          role="cell"
                          className="rank-number"
                          data-label={outside ? amountLabel(m) : 'Total'}
                          key={m}
                        >
                          {amount === null ? (
                            'Unavailable'
                          ) : row.counts?.[m] === 0 ? (
                            <span>
                              {amount}
                              <span className="f-visually-hidden"> · no qualifying rows held</span>
                            </span>
                          ) : (
                            <Link
                              to={resultLink(location, group.key, row.key, m, backName, version)}
                              data-return-key={JSON.stringify([group.key, row.key, m])}
                              aria-label={row.label + ' · ' + amountLabel(m) + ': ' + amount}
                            >
                              {amount}
                            </Link>
                          )}
                        </td>
                      );
                    })}
                    {hasCount && (
                      <td role="cell" className="rank-number" data-label={countLabel}>
                        {row.count?.toLocaleString('en-US') ?? 'Unavailable'}
                      </td>
                    )}
                    {hasReason && (
                      <td role="cell" data-label="Reason">
                        {row.note}
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (group.total ?? 0) > 0 ? (
        <p className="rank-note">No more results in this list</p>
      ) : (
        !group.note && <p className="rank-note">No matching records for this period</p>
      )}
    </section>
  );
}

export function DashboardRankings({
  kind,
  question,
  restored,
}: {
  kind: RankingKind;
  question: string;
  restored?: SavedInvestigation | null;
}) {
  const location = useLocation();
  const group = location.searchParams.get('rankGroup') ?? '';
  const key = location.searchParams.get('rankKey') ?? '';
  const measure = location.searchParams.get('rankMeasure') ?? '';
  const requested = Number(location.searchParams.get('rankOffset'));
  const offset = Number.isSafeInteger(requested) && requested > 0 ? requested : 0;
  const version = restored?.source_version || location.searchParams.get('rankVersion');
  const path = apiPath(['finance', 'investigations', 'dashboard-rankings', kind], {
    group,
    key,
    measure,
    limit: pageSize,
    offset,
    version,
  });
  const read = useRead<Ranking>(path, { sharePending: true });
  const answer = read.data;
  const { canUseWorkspace, userId } = useFinanceSession();
  const back = rankingBack(location);
  const params = new URLSearchParams(location.search);
  params.delete('savedInvestigation');
  params.delete('rankVersion');
  const position = location.pathname + '?' + params;
  const freshParams = new URLSearchParams({ q: question, from: '/home' });
  const freshResults = location.pathname + '?' + freshParams;
  const context = {
    question,
    scope: {
      kind: 'dashboard_ranking',
      ranking: kind,
      group,
      key,
      measure,
      year: 2026,
    },
    trail: [{ label: back.name, path: back.to }],
    position,
  };
  const sourceVersion = answer?.source_version ?? '';
  const scopeKey = JSON.stringify([
    'dashboard-rank',
    userId,
    kind,
    group,
    key,
    measure,
    sourceVersion,
    restored?.id,
  ]);
  const [selection, setSelection] = useState<{
    scope: string;
    rows: FindingChoice[];
  } | null>(null);
  const picks =
    selection?.scope === scopeKey
      ? selection.rows
      : (readDraft<FindingChoice[]>(scopeKey) ??
        (version && version === sourceVersion ? restored?.picks : null) ??
        []);
  const bar = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!picks.length || !bar.current || typeof ResizeObserver === 'undefined') return;
    const node = bar.current,
      style = document.documentElement.style;
    const size = () =>
      style.setProperty('--investigation-selected-height', node.offsetHeight + 'px');
    size();
    const observer = new ResizeObserver(size);
    observer.observe(node);
    return () => {
      observer.disconnect();
      style.removeProperty('--investigation-selected-height');
    };
  }, [picks.length]);
  const restoredId = useRef('');
  useEffect(() => {
    if (
      !restored ||
      !answer ||
      restored.source_version !== sourceVersion ||
      restoredId.current === restored.id
    )
      return;
    const frame = requestAnimationFrame(() => {
      window.scrollTo(0, restored.scroll_y);
      restoredId.current = restored.id;
    });
    return () => cancelAnimationFrame(frame);
  }, [restored, answer, sourceVersion]);
  const choose = (rows: FindingChoice[]) => {
    saveDraft(scopeKey, rows);
    setSelection({ scope: scopeKey, rows });
  };
  const pageLink = (next: number) => {
    const p = new URLSearchParams(location.search);
    if (sourceVersion) p.set('rankVersion', sourceVersion);
    if (next) p.set('rankOffset', String(next));
    else p.delete('rankOffset');
    return location.pathname + '?' + p;
  };
  const recordView = Boolean(measure);
  const splitPeriods = kind === 'party-donors' || (answer?.groups.length ?? 0) > 1;
  const primary = splitPeriods ? null : answer?.groups[0];
  const coverage = period(
    answer?.from_date ?? primary?.from_date,
    answer?.to_date ?? primary?.to_date,
  );
  const groupCoverage = kind === 'party-donors' && !recordView;
  const stale = !!version && (read.changed || (answer && sourceVersion !== version));
  const totals = answer?.groups.map((g) => g.total ?? answer.total) ?? [];
  const next =
    answer &&
    offset + pageSize < (recordView || !totals.length ? answer.total : Math.max(...totals));
  return (
    <div className="dashboard-rankings">
      <header className="inv-card discovery-summary">
        <h1 className="f-visually-hidden" tabIndex={-1}>
          {key && answer?.title ? answer.title : 'Results for “' + question + '”'}
        </h1>
        {groupCoverage ? (
          <p>Only gifts to the two state parties are included</p>
        ) : (
          (coverage || (kind === 'lobbyist-donors' && !recordView)) && (
            <div className="rank-fixed">
              <strong>Fixed for this answer</strong>
              <dl>
                {coverage && (
                  <>
                    <dt>Filings cover</dt>
                    <dd>{coverage.replace('Filings cover ', '')}</dd>
                  </>
                )}
                {kind === 'lobbyist-donors' && !recordView && (
                  <>
                    <dt>Contributions</dt>
                    <dd>Personal, to state candidate campaigns</dd>
                  </>
                )}
              </dl>
            </div>
          )
        )}
        {answer?.note && <p className="rank-note">{answer.note}</p>}
        {answer && !stale && canUseWorkspace && (
          <div className="rank-save">
            <div>
              <SaveSearch context={context} />
              <small>
                Adds this question and its filters to Saved searches, to run again later on current
                records
              </small>
            </div>
            {sourceVersion && (
              <div>
                <SaveInvestigation context={context} sourceVersion={sourceVersion} picks={picks} />
                <small>
                  Keeps the question, filters, selected rows and your place, under Saved
                  investigations in My Reports
                </small>
              </div>
            )}
          </div>
        )}
      </header>
      {read.loading && <p role="status">Loading filing records…</p>}
      {stale ? (
        <section className="inv-card">
          <h2>
            {restored
              ? 'The filings have changed since you saved this investigation'
              : 'Newer filings are available'}
          </h2>
          <Link to={freshResults}>Open current results</Link>
        </section>
      ) : read.failed ? (
        <p role="alert">
          Couldn’t load the filing records{' '}
          <button type="button" className="f-btn f-btn-secondary" onClick={read.retry}>
            Try again
          </button>
        </p>
      ) : read.notFound ? (
        <p>No filing available for this selection</p>
      ) : (
        answer && (
          <>
            {recordView ? (
              <section className="rank-group">
                <h2>{answer.title || 'Underlying records'}</h2>
                {answer.records.length ? (
                  <DashboardRankingsRecords
                    key={path}
                    records={answer.records}
                    kind={kind}
                    group={group}
                    measure={measure}
                    editable={canUseWorkspace && !!sourceVersion}
                    picks={new Set(picks.map((p) => p.id))}
                    toggle={(f, checked) =>
                      choose(
                        checked
                          ? [...picks, { id: f.id, title: f.title }]
                          : picks.filter((p) => p.id !== f.id),
                      )
                    }
                  />
                ) : (
                  !answer.note && <p>No matching records for this selection</p>
                )}
              </section>
            ) : (
              <div className={'rank-groups' + (kind === 'party-donors' ? ' rank-parties' : '')}>
                {answer.groups.map((g) => (
                  <GroupTable
                    key={g.key}
                    group={g.note && g.note === answer.note ? { ...g, note: undefined } : g}
                    kind={kind}
                    location={location}
                    version={sourceVersion}
                    showPeriod={splitPeriods}
                  />
                ))}
                {!answer.groups.length && !answer.note && (
                  <p>No filing available for this period</p>
                )}
              </div>
            )}
            {!!answer.excluded?.length && (
              <section className="rank-group rank-excluded">
                <h2>Kept outside this answer</h2>
                {answer.excluded.length <= 3 ? (
                  <ul>
                    {answer.excluded.map((x) => (
                      <li key={x.label}>
                        {x.label} · {x.reason}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <details>
                    <summary>{answer.excluded.length} campaigns</summary>
                    <ul>
                      {answer.excluded.map((x) => (
                        <li key={x.label}>
                          {x.label} · {x.reason}
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
              </section>
            )}
            {(offset > 0 || next) && (
              <nav className="rank-paging" aria-label="Result pages">
                {offset > 0 && <Link to={pageLink(Math.max(0, offset - pageSize))}>Previous</Link>}
                {next && <Link to={pageLink(offset + pageSize)}>Next</Link>}
              </nav>
            )}
            {recordView && canUseWorkspace && sourceVersion && answer.total > 0 && (
              <section
                ref={bar}
                className="discovery-selection"
                data-selected={picks.length > 0 || undefined}
                aria-label="Add to report"
              >
                {!!picks.length && (
                  <>
                    <p role="status">{picks.length} selected</p>
                    <button
                      type="button"
                      className="f-btn f-btn-secondary"
                      onClick={() => {
                        document
                          .querySelector<HTMLInputElement>('.rank-select input:checked')
                          ?.focus();
                        choose([]);
                      }}
                    >
                      Clear
                    </button>
                  </>
                )}
                <KeepFindings
                  context={context}
                  sourceVersion={sourceVersion}
                  findings={picks}
                  assembly
                  allFilteredCount={answer.total}
                />
              </section>
            )}
          </>
        )
      )}
    </div>
  );
}
