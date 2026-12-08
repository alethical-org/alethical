import { useFinanceSession } from '../auth/session';
import { Link, navigate, useLocation } from '../router';
import { FollowControl, PRIVATE_LINE, signInTo } from './FollowControl';
import { day, useFeed, watchType, type Entry, type Page, type Target } from './data';
import { citationHref, citationAction } from '../sourceLinks';
import { WithArrow } from '../ui/parts';
import { WorkspaceNav } from '../workspace/WorkspaceNav';
import '../workspace/workspace.css';
import './following.css';

const groups = {
  all: 'All',
  donors: 'Individual donors',
  treasurers: 'Treasurers',
  accounts: 'Accounts',
  orgs: 'Organizations',
  vendors: 'Vendors',
};
const aliases: Record<string, string> = {
  pacs: 'accounts',
  candidates: 'accounts',
  parties: 'accounts',
  spellings: 'all',
};
const suggestions: (Target & { path: string; type: string })[] = [
  {
    role: 'committee',
    subjectKind: 'registration',
    subjectKey: '41174',
    label: 'DGA Victory Fund',
    path: '/money/committees/41174',
    type: 'Account · #41174',
  },
  {
    role: 'committee',
    subjectKind: 'registration',
    subjectKey: '20003',
    label: 'MN DFL State Central Committee',
    path: '/money/committees/20003',
    type: 'Account · #20003',
  },
  {
    role: 'vendor',
    subjectKind: 'spelling',
    subjectKey: 'Four Lions Media',
    label: 'Four Lions Media',
    path: '/money/names/Four%20Lions%20Media?role=payee',
    type: 'Tracking this exact name',
  },
];
const badges: Record<string, string> = {
  history: 'Earlier record',
  new: 'Newly reported',
  correction: 'Corrected filing',
  withdrawal: 'Withdrawn',
  refund: 'Refund',
  no_longer_reported: 'No longer reported',
  notice: 'Large-contribution notice',
  notice_correction: 'Corrected notice',
  notice_revision: 'Revised notice',
};
function money(str: string | null | undefined) {
  if (str == null || str === '') return 'Amount not reported';
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 2,
    minimumFractionDigits: 0,
  }).format(Number(str));
}
function name(text: string | null, path?: string) {
  return path && text ? <Link to={path}>{text}</Link> : text || 'Name not reported';
}
function Why({ entry }: { entry: Entry }) {
  const labels: Record<string, string> = {
    mention: 'Payment description mentions',
    receipt: 'Receiving committee',
    giver: 'Giver',
    prior_giver: 'Earlier giver',
    paying_party: 'Paying party',
    beneficiary: 'Benefiting campaign',
    vendor: 'Vendor',
    treasurer: 'Treasurer for the reporting committee',
    reporter: 'Reporting committee',
  };
  return (
    <div>
      Why it matched:{' '}
      {entry.reasons.map((r, i) => (
        <span key={r.path + r.role + r.match}>
          {i > 0 ? ' · ' : ''}
          {labels[r.match] ?? (r.role === 'vendor' ? 'Filed payee' : 'Giver')} ·{' '}
          <Link to={r.path}>{r.label}</Link>
        </span>
      ))}
    </div>
  );
}
function Row({ e, small = false }: { e: Entry; small?: boolean }) {
  const mention = e.reasons.every((r) => r.match === 'mention');
  const kind =
    e.kind !== 'new' && e.kind !== 'history'
      ? badges[e.kind]
      : e.dataset === 'party_approved_spending'
        ? 'Party-approved spending'
        : mention
          ? 'Mention in payment description'
          : e.kind === 'new' || e.kind === 'history'
            ? e.dataset === 'contributions'
              ? 'Contribution'
              : 'Payment'
            : badges[e.kind] || 'Filing update';
  const original = (e.original && citationHref(e.original)) || e.mention_evidence?.document_url;
  const link = original || e.source_url;
  return (
    <li className={small ? 'fw-mini' : 'fw-record'}>
      {!small && (
        <div className="fw-record-head">
          <strong className="fw-tag">{kind}</strong>
          <strong>{money(e.amount)}</strong>
        </div>
      )}
      <div>
        {name(e.payer, e.payer_path)}{' '}
        {e.dataset === 'contributions' || e.kind.startsWith('notice') ? 'gave to' : 'to'}{' '}
        {name(e.payee, e.payee_path)}
        {small && (
          <>
            {' '}
            · <b>{money(e.amount)}</b>
          </>
        )}
      </div>
      <div className="fw-detail">
        {day(e.transaction_date) || 'Date not reported'}
        {e.purpose ? ' · ' + e.purpose : ''}
      </div>
      {!small && (
        <>
          {e.beneficiary && (
            <div>
              Benefiting campaign · {name(e.beneficiary, e.beneficiary_path)}
              {e.paid != null && (
                <>
                  {' '}
                  · Paid {money(e.paid)} · Unpaid {money(e.unpaid_amount)}
                </>
              )}
            </div>
          )}
          <Why entry={e} />
          {e.previous && (
            <div>
              Earlier version · {money(e.previous.amount)}
              {e.previous.source_url && (
                <>
                  {' '}
                  ·{' '}
                  <a href={e.previous.source_url} target="_blank" rel="noreferrer">
                    Earlier source
                  </a>
                </>
              )}
            </div>
          )}
          <div className="fw-detail">
            {e.first_seen
              ? 'First seen ' + day(e.first_seen)
              : 'Earlier record · first-seen date unavailable'}{' '}
            ·{' '}
            <a href={link} target="_blank" rel="noreferrer">
              {original
                ? e.original
                  ? citationAction(e.original, 'Original filing')
                  : 'Original filing'
                : e.kind.startsWith('notice')
                  ? 'Board notice'
                  : 'Board source'}
              {e.row_number && !original ? ' · row ' + e.row_number : ''}
            </a>
          </div>
        </>
      )}
    </li>
  );
}
function Pager({
  page,
  total,
  size,
  set,
  label,
}: {
  page: number;
  total: number;
  size: number;
  set: (n: number) => void;
  label: string;
}) {
  if (total <= size) return null;
  return (
    <nav aria-label={label} className="fw-pages">
      <button disabled={page <= 1} onClick={() => set(page - 1)}>
        Previous
      </button>
      <span>
        Page {page} of {Math.ceil(total / size)}
      </span>
      <button disabled={page * size >= total} onClick={() => set(page + 1)}>
        Next
      </button>
    </nav>
  );
}
function FeedView({ summary }: { summary: boolean }) {
  const loc = useLocation(),
    query = loc.searchParams;
  const group = aliases[query.get('ff') || ''] || query.get('ff') || 'all';
  const page = (k: string) => Math.max(1, Math.min(1000000, Math.floor(Number(query.get(k))) || 1));
  const read = useFeed(summary, summary ? 'all' : group, page('fp'), page('fn'), page('fw'));
  function set(key: string, val: string) {
    const params = new URLSearchParams(loc.search);
    if (val === '' || val === 'all') params.delete(key);
    else params.set(key, val);
    if (key === 'ff') {
      params.delete('fp');
      params.delete('fn');
    }
    navigate(loc.pathname + (params.size ? '?' + params : '') + loc.hash, {
      preserveFocus: true,
    });
  }
  const f = read.data;
  if (!f?.watches || !f.new || !f.history || !f.counts || !f.sources)
    return (
      <div role="status" className="fw-panel">
        {read.failed || f ? (
          <>
            Following couldn’t be loaded.{' '}
            <button className="fw-secondary" onClick={read.retry}>
              Try again
            </button>
          </>
        ) : (
          'Loading Following…'
        )}
      </div>
    );
  const sources = Object.values(f.sources),
    date = day(
      sources
        .map((s) => s.checked_at)
        .filter((c): c is string => !!c)
        .sort()
        .at(-1),
    );
  const delayed = sources.filter((s) => s.check_held);
  const checked = day(
    delayed
      .map((s) => s.checked_at)
      .filter((c): c is string => !!c)
      .sort()
      .at(0),
  );
  function section(which: Page, k: string) {
    return (
      <>
        <ul className="fw-records">
          {which.items.map((e) => (
            <Row key={e.id} e={e} small={summary} />
          ))}
        </ul>
        {!summary && (
          <Pager
            page={which.page ?? 1}
            size={10}
            total={which.total}
            set={(p) => set(k, String(p))}
            label={k === 'fp' ? 'History pages' : 'New record pages'}
          />
        )}
      </>
    );
  }
  return (
    <>
      {!summary && (
        <p className="fw-subtitle">
          Private to you{date ? ' · Last successful check ' + date : ''} · In-app alerts only
        </p>
      )}
      {(read.failed || delayed.length > 0) && (
        <div className="fw-delay" role="status">
          {read.failed
            ? 'Following couldn’t be checked.'
            : 'The Board’s files could not be checked.'}
          {checked ? ' Last successful check ' + checked : ''}{' '}
          <button className="fw-secondary" onClick={read.retry}>
            Try again
          </button>
        </div>
      )}
      {!f.watches.total ? (
        <div className={summary ? 'fw-first-summary' : 'fw-empty'}>
          <span>
            {summary
              ? 'You are not following anyone yet'
              : 'You are not following anyone yet. Follow a person, committee or vendor from its profile. Records first reported after the next successful check appear here.'}
          </span>
          {!summary &&
            suggestions.map((s) => (
              <div key={s.path}>
                <Link to={s.path}>{s.label}</Link> <span className="fw-detail">{s.type}</span>
                <FollowControl {...s} compact inFollowing />
              </div>
            ))}
        </div>
      ) : (
        <>
          {!summary && (
            <div className="fw-filters" role="group" aria-label="Show activity for">
              {Object.entries(groups)
                .filter(([k]) => k === 'all' || f.counts[k] > 0 || k === group)
                .map(([k, label]) => (
                  <button key={k} aria-pressed={group === k} onClick={() => set('ff', k)}>
                    {label} {f.counts[k] || 0}
                  </button>
                ))}
            </div>
          )}
          <div className={summary ? 'fw-columns' : 'fw-full'}>
            <section>
              <h3>Newly reported · {f.new.total}</h3>
              {!f.new.total ? (
                <p className="fw-detail">
                  {date
                    ? 'Nothing yet since the ' + date + ' import'
                    : 'No newly reported activity'}
                </p>
              ) : (
                section(f.new, 'fn')
              )}
            </section>
            {!summary && (
              <section>
                <button
                  className="fw-disclosure"
                  aria-expanded={query.get('fh') === '1'}
                  onClick={() => set('fh', query.get('fh') === '1' ? '' : '1')}
                >
                  History ({f.history.total})
                </button>
                {query.get('fh') === '1' && section(f.history, 'fp')}
                <p className="fw-detail">
                  One record can match several follows; it is listed once with every reason. A
                  committee transaction is never personal spending by the officer. Repeated filed
                  transactions stay separate rows.
                </p>
              </section>
            )}
            <section>
              <h3>Your follows · {f.watches.total}</h3>
              <ul className={summary ? 'fw-names' : 'fw-watches'}>
                {f.watches.items.map((w) => (
                  <li key={w.id}>
                    <Link to={w.path}>{w.label}</Link>{' '}
                    <span className="fw-detail">{watchType(w)}</span>
                    {!summary && (
                      <FollowControl
                        role={w.role}
                        subjectKind={w.subject_kind}
                        subjectKey={w.subject_key}
                        label={w.label}
                        watch={w}
                        compact
                        inFollowing
                      />
                    )}
                  </li>
                ))}
              </ul>
              {!summary && (
                <Pager
                  page={page('fw')}
                  size={20}
                  total={f.watches.total}
                  set={(p) => set('fw', String(p))}
                  label="Follow pages"
                />
              )}
            </section>
          </div>
        </>
      )}
    </>
  );
}
function Following({ summary }: { summary: boolean }) {
  const s = useFinanceSession(),
    H = summary ? 'h2' : 'h1';
  return (
    <section className={'fw-page' + (summary ? ' fw-summary' : '')} aria-label="Following">
      <H tabIndex={-1}>Following</H>
      {summary && s.canUseWorkspace && (
        <Link className="fw-all" to="/following">
          <WithArrow>See activity in Following</WithArrow>
        </Link>
      )}
      {s.status === 'loading' || s.status === 'checking' ? (
        <p role="status">Checking account access…</p>
      ) : s.canUseWorkspace ? (
        <FeedView key={s.userId ?? s.accessToken} summary={summary} />
      ) : s.status === 'signed-out' ? (
        <div className="fw-panel">
          <Link className="fw-primary" to={signInTo('/following')}>
            Sign in to see your follows
          </Link>
        </div>
      ) : (
        <p className="fw-panel">{PRIVATE_LINE}</p>
      )}
    </section>
  );
}
export function FollowingSummary() {
  return <Following summary />;
}
export function FollowingPage() {
  const { canUseWorkspace } = useFinanceSession();
  return (
    <main id="main" className="f-page wk-page following-page">
      <div className={'f-content' + (canUseWorkspace ? ' wk-shell' : '')}>
        {canUseWorkspace && <WorkspaceNav active="following" />}
        <Following summary={false} />
      </div>
    </main>
  );
}
