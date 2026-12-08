import { useEffect, useId, useRef, useState } from 'react';
import { apiPath } from '../api/read';
import { useResearchSession } from '../auth/session';
import { Link, useLocation } from '../router';
import { useWorkspace, useWrite } from '../workspace/api';
import { withFrom } from '../returnContext';
import type { Target, Watch } from './data';
import './following.css';

type Props = Target & {
  compact?: boolean;
  watch?: Watch;
  inFollowing?: boolean;
  organization?: boolean;
  registrationSubject?: 'committee' | 'party unit' | 'fund';
  onUnfollow?: () => void;
};
type Action = 'follow' | 'stop' | 'mentions';
export const PRIVATE_LINE = 'Following is private to your account';
export function signInTo(path: string) {
  return '/sign-in?next=' + encodeURIComponent(path);
}
function scope(p: Props) {
  if (p.role === 'vendor')
    return p.subjectKind === 'spelling'
      ? 'Payments and party-approved spending reported under this exact payee name'
      : 'Payments and party-approved spending reported for this vendor and its confirmed names';
  if (p.subjectKind === 'spelling')
    return `Watches the exact filed spelling “${p.label}” only. It stays separate from any person or organization until evidence shows who this is.`;
  if (p.subjectKind === 'registration')
    return p.registrationSubject
      ? `Follow new filings for this ${p.registrationSubject}`
      : 'Follows new records in Board filings for this ID. A same-name person or account is never included.';
  return p.organization
    ? 'Follow new filings that name this organization'
    : 'Follow new filings that name this person';
}
/** The containing list describes account access once for all of its compact controls. */
export function FollowListAccess() {
  const session = useResearchSession(),
    location = useLocation();
  if (session.canUseWorkspace || session.status === 'loading' || session.status === 'checking')
    return null;
  return (
    <p className="fw-private">
      {session.status === 'signed-out' ? (
        <Link to={signInTo(location.pathname + location.search + location.hash)}>
          Sign in to follow
        </Link>
      ) : (
        PRIVATE_LINE
      )}
    </p>
  );
}
export function FollowControl(p: Props) {
  const s = useResearchSession(),
    loc = useLocation();
  if (s.status === 'loading' || s.status === 'checking') return null;
  if (!s.canUseWorkspace) {
    if (p.compact) return null;
    if (s.status !== 'signed-out') return <p className="fw-private">{PRIVATE_LINE}</p>;
    return (
      <div className="fw-control">
        <Link className="fw-primary" to={signInTo(loc.pathname + loc.search + loc.hash)}>
          Sign in to follow
        </Link>
        <p>{scope(p)}</p>
      </div>
    );
  }
  return (
    <PrivateControl
      key={[s.userId, s.accessToken, p.role, p.subjectKind, p.subjectKey].join('|')}
      {...p}
    />
  );
}
function PrivateControl(p: Props) {
  const location = useLocation();
  const info = useWorkspace<{ watch: Watch | null }>(
    p.watch
      ? null
      : apiPath(['tracking', 'subject'], {
          role: p.role,
          subject_kind: p.subjectKind,
          subject_key: p.subjectKey,
        }),
  );
  const write = useWrite({ requestId: false });
  const [local, setLocal] = useState<Watch | null | undefined>();
  const [action, setAction] = useState<Action | null>(null),
    [msg, setMsg] = useState(''),
    [failed, setFailed] = useState(false);
  const initial = useRef<HTMLButtonElement>(null),
    stop = useRef<HTMLButtonElement>(null);
  const focus = useRef<'first' | 'stop' | null>(null);
  const id = useId();
  const saved = p.watch ?? info.data?.watch;
  // Successful rereads receive state changes made by other controls in the same account.
  useEffect(() => {
    if (saved !== undefined) setLocal(undefined);
  }, [saved]);
  const watch = local === undefined ? saved : local;
  const spelling = p.subjectKind === 'spelling' && p.role !== 'vendor';
  useEffect(() => {
    if (!focus.current || write.busy) return;
    const button = focus.current === 'stop' ? stop.current : initial.current;
    if (button) {
      button.focus({ preventScroll: true });
      focus.current = null;
    }
  }, [watch, write.busy]);
  async function change(kind: Action) {
    if (write.busy) return;
    setAction(kind);
    setFailed(false);
    setMsg('');
    const result = await write.write<Watch | true>(
      kind === 'follow' ? 'tracking' : 'tracking/' + watch?.id,
      kind === 'follow' ? 'POST' : kind === 'stop' ? 'DELETE' : 'PATCH',
      kind === 'follow'
        ? {
            role: p.role,
            subject_kind: p.subjectKind,
            subject_key: p.subjectKey,
          }
        : kind === 'stop'
          ? undefined
          : { mentions: !watch?.mentions },
    );
    if (!result) {
      setFailed(true);
      return;
    }
    setLocal(result === true ? null : result);
    if (kind === 'follow') focus.current = 'stop';
    if (kind === 'stop') {
      if (p.inFollowing) p.onUnfollow?.();
      else focus.current = 'first';
    }
    setMsg(
      kind === 'follow'
        ? (spelling ? 'Tracking ' : 'Following ') + p.label
        : kind === 'stop'
          ? (spelling ? 'Stopped tracking ' : 'Unfollowed ') + p.label
          : watch?.mentions
            ? 'Description mentions turned off'
            : 'Description mentions turned on',
    );
  }
  if (saved === undefined && local === undefined && !p.watch) {
    if (info.failed)
      return (
        <div className="fw-control" role="status">
          Follow status unavailable{' '}
          <button type="button" className="fw-secondary" onClick={info.retry}>
            Try again
          </button>
        </div>
      );
    return (
      <span className="fw-loading" role="status">
        Checking follow status…
      </span>
    );
  }
  const text = (a: Action, normal: string) => (write.busy && action === a ? 'Saving…' : normal);
  return (
    <div className={'fw-control' + (p.compact ? ' fw-compact' : '')}>
      {!watch ? (
        <button
          ref={initial}
          className={'fw-primary' + (spelling ? ' fw-spelling' : '')}
          aria-disabled={write.busy}
          aria-busy={write.busy}
          aria-describedby={p.compact ? undefined : id}
          onClick={() => void change('follow')}
        >
          {write.busy && action === 'follow' ? (
            <span className="fw-spinner" aria-hidden="true" />
          ) : (
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path
                d="M12 5v14M5 12h14"
                stroke="currentColor"
                strokeWidth="2.2"
                strokeLinecap="round"
              />
            </svg>
          )}
          {text('follow', spelling ? 'Track this filed spelling' : 'Follow')}
        </button>
      ) : (
        <div className="fw-actions">
          {!p.inFollowing && (
            <Link
              className="fw-state"
              data-return-key={`following:${p.role}:${p.subjectKind}:${p.subjectKey}`}
              to={withFrom('/following', location.pathname + location.search + location.hash)}
            >
              <svg
                width="18"
                height="18"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                aria-hidden="true"
              >
                <circle cx="12" cy="12" r="9" strokeWidth="2" />
                <path
                  d="M8 12.5 11 15.5 16 9.5"
                  strokeWidth="2.2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
              <span>{spelling ? 'Tracking' : 'Following'}</span>
            </Link>
          )}
          <button
            ref={stop}
            className={'fw-secondary fw-stop' + (spelling ? ' fw-spelling' : '')}
            aria-disabled={write.busy}
            aria-busy={write.busy && action === 'stop'}
            onClick={() => void change('stop')}
          >
            {text('stop', spelling ? 'Untrack' : 'Unfollow')}
          </button>
        </div>
      )}
      {!p.compact && <p id={id}>{scope(p)}</p>}
      {p.role === 'vendor' && (!p.compact || watch) && (
        <div className="fw-mention">
          <label>
            <input
              type="checkbox"
              checked={!!watch?.mentions}
              disabled={!watch}
              aria-disabled={write.busy}
              aria-describedby={id + '-mention'}
              onChange={() => void change('mentions')}
            />
            Also watch mentions in payment descriptions
          </label>
          <p id={id + '-mention'}>
            {watch
              ? 'Payments to other payees whose filed description names this vendor. Listed apart and never added to direct payments.'
              : 'Available after you follow this vendor'}
          </p>
        </div>
      )}
      <span className="fw-status" role="status" aria-live="polite">
        {msg}
      </span>
      {failed && (
        <p role="alert" className="fw-error">
          Couldn’t{' '}
          {action === 'follow'
            ? spelling
              ? 'start tracking'
              : 'follow'
            : action === 'stop'
              ? 'stop following'
              : 'change mentions for'}{' '}
          {p.label}. Nothing changed.{' '}
          <button className="fw-secondary" onClick={() => action && void change(action)}>
            Try again
          </button>
        </p>
      )}
    </div>
  );
}
