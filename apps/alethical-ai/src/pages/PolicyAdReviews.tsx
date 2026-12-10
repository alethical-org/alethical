import { useEffect, useRef, useState, type ReactNode } from 'react';

import { apiPath, clearReadCache, useRead } from '../api/read';
import { useResearchSession } from '../auth/session';
import { returnTarget } from '../returnContext';
import { navigate, useLocation } from '../router';
import { hrefFor } from '../routes';
import { useBand } from '../ui/band';
import { Refused } from '../ui/controls';
import { BackLink } from '../ui/parts';
import { billsApi, type BillDetail } from './legislationRecords';
import {
  adminRequestPath,
  fromLine,
  isRunning,
  publicWording,
  queuePath,
  staffChanged,
  useAdminAccess,
  type AdminView,
  type QueueItem,
  type QueuePage,
} from './policyAds/admin';
import { sectionOption, versionLine, citedVersion, type CitableBill } from './policyAds/form';
import {
  billNumber,
  byline,
  isWritten,
  minnesotaDay,
  optionLabel,
  placementHref,
  positionWord,
  sponsorTypeLabel,
  tone,
  type FileView,
  type StatusWord,
} from './policyAds/model';
import { uploadFile, writeJson } from './policyAds/write';
import { NotFound } from './Status';
import './policyAds.css';

function ExternalIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M14 4 H20 V10 M20 4 L11 13 M18 14 V20 H4 V6 H10"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function Chip({ word, small = true }: { word: StatusWord; small?: boolean }) {
  const colours = tone(word);
  return (
    <span
      className={small ? 'ar-chip' : 'ar-chip ar-chip-large'}
      style={{
        background: colours.bg,
        color: colours.fg,
        borderColor: colours.bd,
      }}
    >
      {word}
    </span>
  );
}

function VersionFlag() {
  return <span className="ar-flag">Bill version changed</span>;
}

function useShortTitle(billKey: string | null | undefined): string | null {
  const read = useRead<BillDetail>(billKey ? `${billsApi(billKey)}?include=ai_analysis` : null);
  return read.data?.ai_analysis?.short_title?.trim() || null;
}

function subjectText(item: QueueItem, shortTitle: string | null): string {
  const number = billNumber(item.bill);
  const bill = number ? (shortTitle ? number + ' · ' + shortTitle : number) : '';
  return [item.profile?.name?.trim() ?? '', bill].filter(Boolean).join(' · ');
}

/** Policy ad reviews (Policy Ad Admin drawing): Alethical admins review every
 * account's requests, oldest first, and can suspend a live ad. Any other
 * account gets Page not found, and nothing draws until the account is known. */
export function PolicyAdReviews() {
  const isAdmin = useAdminAccess();
  if (isAdmin === null) return <main id="main" className="f-page pa-page" aria-busy="true" />;
  if (!isAdmin) return <NotFound />;
  return <Reviews />;
}

function Reviews() {
  const location = useLocation();
  const band = useBand();
  const wide = band === 'computer';
  const back = returnTarget(location.search) ?? {
    to: hrefFor('home'),
    name: 'Dashboard',
  };
  const waiting = useRead<QueuePage>(queuePath('in_review'), {
    unwrapped: true,
  });
  const approved = useRead<QueuePage>(queuePath('approved'), {
    unwrapped: true,
  });
  // Decisions made on this visit: the request stays in its list with its new status.
  const [decided, setDecided] = useState<Record<string, StatusWord>>({});
  const queue = waiting.data?.data ?? [];
  const live = (approved.data?.data ?? []).filter(isRunning);
  const loading = waiting.loading || approved.loading;
  const failed = !loading && (!waiting.data || !approved.data);
  const picked = new URLSearchParams(location.search).get('request') ?? '';
  const all = [...queue, ...live];
  const current = all.find((item) => item.id === picked) ?? all[0] ?? null;
  const pending = queue.filter((item) => !decided[item.id]).length;

  function pick(id: string) {
    const params = new URLSearchParams(location.search);
    params.set('request', id);
    navigate(location.pathname + '?' + params.toString(), {
      replace: true,
      preserveFocus: true,
    });
    if (!wide)
      requestAnimationFrame(() => {
        const head = document.getElementById('ad-h');
        head?.focus({ preventScroll: true });
        head?.scrollIntoView({ block: 'start' });
      });
  }

  let body: ReactNode;
  if (loading)
    body = (
      <div aria-busy="true" className="ar-grid">
        <div className="ar-lists">
          {[1, 2, 3].map((key) => (
            <div key={key} className="ar-skeleton">
              <div className="pa-sk pa-sk-1" />
              <div className="pa-sk pa-sk-2" />
            </div>
          ))}
        </div>
        {wide && <div className="ar-skeleton-detail" />}
      </div>
    );
  else if (failed)
    body = (
      <div className="pa-list-top">
        <Refused
          onRetry={() => {
            waiting.retry();
            approved.retry();
          }}
          retrying={waiting.pending || approved.pending}
        >
          Couldn’t load requests
        </Refused>
      </div>
    );
  else
    body = (
      <div className="ar-grid">
        <div className="ar-lists">
          {queue.length === 0 ? (
            <p className="ar-empty">No requests waiting for review</p>
          ) : (
            <section aria-labelledby="ad-wait-h" className="ar-group">
              <h2 id="ad-wait-h" className="ar-h2">
                Waiting for review
              </h2>
              <ol>
                {queue.map((item) => (
                  <QueueRow
                    key={item.id}
                    item={item}
                    on={item.id === current?.id}
                    decided={decided[item.id]}
                    onPick={() => pick(item.id)}
                  />
                ))}
              </ol>
            </section>
          )}
          {live.length > 0 && (
            <section aria-labelledby="ad-live-h" className="ar-group">
              <h2 id="ad-live-h" className="ar-h2">
                Live
              </h2>
              <ol>
                {live.map((item) => (
                  <QueueRow
                    key={item.id}
                    item={item}
                    on={item.id === current?.id}
                    decided={decided[item.id]}
                    onPick={() => pick(item.id)}
                  />
                ))}
              </ol>
            </section>
          )}
        </div>
        {current && (
          <Detail
            key={current.id}
            id={current.id}
            decided={decided[current.id]}
            onReopened={() =>
              setDecided((earlier) => {
                const next = { ...earlier };
                delete next[current.id];
                return next;
              })
            }
            onDecided={(word) => {
              setDecided((earlier) => ({ ...earlier, [current.id]: word }));
              // The Admin count and the customer's pages read fresh next time.
              clearReadCache();
            }}
          />
        )}
      </div>
    );

  return (
    <main id="main" className="f-page pa-page ar-page">
      <BackLink to={back.to} name={back.name} />
      <div className="ar-head">
        <h1 tabIndex={-1} className="pa-title">
          Policy ad reviews
        </h1>
        {!loading && !failed && queue.length > 0 && (
          <span className="ar-count f-num">{pending} pending</span>
        )}
      </div>
      {body}
    </main>
  );
}

function QueueRow({
  item,
  on,
  decided,
  onPick,
}: {
  item: QueueItem;
  on: boolean;
  decided?: StatusWord;
  onPick: () => void;
}) {
  const shortTitle = useShortTitle(item.bill?.bill_key);
  return (
    <li>
      <button type="button" aria-pressed={on} onClick={onPick} className="ar-item">
        <span className="ar-item-top">
          <span className="ar-item-org">{fromLine(item)}</span>
          <span className="ar-item-day f-num">{minnesotaDay(item.submitted_at)}</span>
        </span>
        <span className="ar-item-subject">{subjectText(item, shortTitle)}</span>
        <span className="ar-item-tags">
          <span>{optionLabel(item.request_type)}</span>
          {item.bill_version_changed && <VersionFlag />}
          {decided && <Chip word={decided} />}
        </span>
      </button>
    </li>
  );
}

const NOT_SAVED = 'Not saved. Your entries are kept.';

function Detail({
  id,
  decided,
  onDecided,
  onReopened,
}: {
  id: string;
  decided?: StatusWord;
  onDecided: (word: StatusWord) => void;
  onReopened: () => void;
}) {
  const { apiBaseUrl, accessToken } = useResearchSession();
  const read = useRead<AdminView>(adminRequestPath(id));
  const [view, setView] = useState<AdminView | null>(null);
  const shown = view ?? read.data;
  const bill = shown?.current.bill ?? shown?.bill ?? null;
  const shortTitle = useShortTitle(bill?.bill_key);
  const citable = useRead<CitableBill>(
    bill ? apiPath(['finance', 'policy-ads', 'bills', bill.bill_key]) : null,
  );
  const [wording, setWording] = useState<string | null>(null);
  const [video, setVideo] = useState<FileView | null>(null);
  const [uploading, setUploading] = useState(false);
  const [note, setNote] = useState('');
  const [reason, setReason] = useState('');
  const [suspendWhy, setSuspendWhy] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [decisionText, setDecisionText] = useState('');
  const fileInput = useRef<HTMLInputElement>(null);
  const head = useRef<HTMLHeadingElement>(null);

  const reopened =
    !!shown &&
    shown.status === 'approved' &&
    ((wording !== null && wording.trim() !== publicWording(shown).trim()) || !!video);
  useEffect(() => {
    if (reopened && decided === 'Approved') onReopened();
  }, [reopened, decided, onReopened]);

  if (read.loading && !shown) return <div aria-busy="true" className="ar-skeleton-detail" />;
  if (!shown)
    return (
      <div>
        <Refused onRetry={read.retry} retrying={read.pending}>
          Couldn’t load this request
        </Refused>
      </div>
    );

  const request = shown;
  const current = request.current;
  const written = isWritten(request);
  const videoAd = request.request_type === 'bill_video' || request.request_type === 'profile_video';
  const running = isRunning(request);
  const savedWording = publicWording(request);
  const shownWording = wording ?? savedWording;
  const savedVideo = current.video_file ?? null;
  const shownVideo = video ?? savedVideo;
  const prepared = !!current.prepared?.prepared_at;
  const dirty = wording !== null && wording.trim() !== savedWording.trim();
  const changed = dirty || !!video;
  const approvedNotLive = request.status === 'approved' && !running;
  // An approved ad that has not started can still change; doing so starts a new review.
  // Changing an approved ad that has not started reopens it for a new review.
  const restarted = approvedNotLive && changed;
  const open = !running && (request.status === 'in_review' || restarted);
  const canEdit =
    videoAd &&
    !running &&
    (request.status === 'in_review' || approvedNotLive) &&
    (!decided || decided === 'Approved');
  const readOnly = videoAd && running;
  const needsOk = videoAd && open && staffChanged(request, shownWording, shownVideo?.id ?? null);
  const approveOk = !videoAd || !!shownWording.trim();
  const versionFlag = !!current.bill_version_changed;
  const version = citedVersion(
    citable.data
      ? {
          ...citable.data,
          versions: citable.data.versions.filter((v) => v.version_code === bill?.version_code),
        }
      : null,
  );
  const citedSection = request.bill_text?.sections.find((section) => section.cited);
  const profile = current.profile ?? request.profile;
  const number = billNumber(bill);
  const contact = current.review_contact;
  const other = contact?.other?.trim();
  const sourceUrl = safeExternal(version?.source_url ?? bill?.source_url);
  const placementNumber = request.placement?.placement_number;

  const facts: Array<{
    k: string;
    v: string;
    href?: string | null;
    flag?: boolean;
  }> = [{ k: 'Placement', v: optionLabel(request.request_type) }];
  if (profile?.name) facts.push({ k: 'Candidate or legislator profile', v: profile.name });
  if (number)
    facts.push({
      k: 'Bill',
      v: shortTitle ? number + ' · ' + shortTitle : number,
    });
  if (citedSection) facts.push({ k: 'Cited section', v: sectionOption(citedSection) });
  else if (bill?.section) facts.push({ k: 'Cited section', v: bill.section });
  if (bill)
    facts.push({
      k: 'Bill version',
      v: version ? versionLine(version) : (bill.version_code ?? ''),
      href: sourceUrl,
      flag: versionFlag,
    });
  const position = positionWord(request, current.position);
  if (position) facts.push({ k: 'Position', v: position });
  if (!written) {
    facts.push({
      k: 'Sponsor type',
      v: sponsorTypeLabel(current.sponsor_type),
    });
    facts.push({ k: 'Paid for by', v: current.payer_name ?? '' });
  }

  function focusHead() {
    head.current?.focus({ preventScroll: true });
    head.current?.scrollIntoView({ block: 'start' });
  }

  async function chooseVideo(file: File) {
    setUploading(true);
    setProblem(null);
    const answer = await uploadFile<FileView>(
      apiBaseUrl,
      accessToken,
      adminRequestPath(id, 'files') +
        '?' +
        new URLSearchParams({
          kind: 'video',
          filename: file.name.slice(0, 300),
        }),
      file,
    );
    setUploading(false);
    if (answer.ok) setVideo(answer.data);
    else setProblem(answer.detail || NOT_SAVED);
  }

  /** Staff wording or a new video is saved first (a new revision), then decided. */
  async function decide(action: 'approve' | 'request_changes' | 'decline', text: string) {
    if (busy || uploading) return;
    setBusy(true);
    setProblem(null);
    let latest = request;
    if (videoAd && (changed || (action === 'approve' && !prepared))) {
      const saved = await writeJson<AdminView>(
        apiBaseUrl,
        accessToken,
        'POST',
        adminRequestPath(id, 'prepare'),
        {
          expected_revision: latest.revision_number,
          public_message: shownWording.trim(),
          video_file_id: shownVideo?.id ?? null,
          ...(current.prepared?.captions_file && !video
            ? { captions_file_id: current.prepared.captions_file.id }
            : {}),
        },
      );
      if (!saved.ok) {
        setBusy(false);
        setProblem(saved.detail || NOT_SAVED);
        return;
      }
      latest = saved.data;
      setView(latest);
      setWording(null);
      setVideo(null);
    }
    const answer = await writeJson<AdminView>(
      apiBaseUrl,
      accessToken,
      'POST',
      adminRequestPath(id, 'review'),
      {
        expected_revision: latest.revision_number,
        action,
        ...(text ? { note: text } : {}),
      },
    );
    setBusy(false);
    if (!answer.ok) {
      setProblem(answer.detail || NOT_SAVED);
      return;
    }
    setView(answer.data);
    setDecisionText(text);
    setNote('');
    setReason('');
    onDecided(
      action === 'approve' ? 'Approved' : action === 'decline' ? 'Declined' : 'Changes requested',
    );
    requestAnimationFrame(focusHead);
  }

  async function suspend() {
    const why = suspendWhy.trim();
    if (!why || busy) return;
    setBusy(true);
    setProblem(null);
    const answer = await writeJson<AdminView>(
      apiBaseUrl,
      accessToken,
      'POST',
      adminRequestPath(id, 'suspend'),
      { expected_revision: request.revision_number, reason: why },
    );
    setBusy(false);
    if (!answer.ok) {
      setProblem(answer.detail || NOT_SAVED);
      return;
    }
    setView(answer.data);
    setDecisionText(why);
    setSuspendWhy('');
    onDecided('Suspended');
    requestAnimationFrame(focusHead);
  }

  const by = written ? byline(request.author) : '';

  return (
    <article aria-labelledby="ad-h" className="ar-detail">
      <header className="ar-detail-head">
        <div className="ar-detail-title">
          <h2 id="ad-h" ref={head} tabIndex={-1}>
            {fromLine(request)}
          </h2>
          {decided && <Chip word={decided} small={false} />}
        </div>
        <div className="ar-muted f-num">{minnesotaDay(request.submitted_at)}</div>
        {by && <div className="ar-by">{by}</div>}
      </header>
      <section aria-labelledby="ad-msg-h">
        <h3 id="ad-msg-h" className="ar-h3">
          Message
        </h3>
        <p className="ar-message">{current.message}</p>
      </section>
      <dl className="ar-facts">
        {facts.map((fact) => (
          <div key={fact.k}>
            <dt>{fact.k}</dt>
            <dd>
              {fact.href ? (
                <a href={fact.href} target="_blank" rel="noopener noreferrer" className="ra-link">
                  <span>{fact.v}</span>
                  <ExternalIcon />
                  <span className="f-visually-hidden"> (opens in a new tab)</span>
                </a>
              ) : (
                fact.v && <span>{fact.v}</span>
              )}
              {fact.flag && <VersionFlag />}
            </dd>
          </div>
        ))}
      </dl>
      {(contact?.email || other) && (
        <section
          role="group"
          aria-labelledby="ad-reach-h"
          aria-describedby="ad-reach-d"
          className="ar-reach"
        >
          <div>
            <h3 id="ad-reach-h" className="ar-h3">
              How we reach you
            </h3>
            <p id="ad-reach-d" className="ar-muted ar-reach-line">
              Only Alethical sees these
            </p>
          </div>
          <dl className="ar-facts">
            {contact?.email && (
              <div>
                <dt>Email</dt>
                <dd className="ar-pre">{contact.email}</dd>
              </div>
            )}
            {other && (
              <div>
                <dt>Another way to reach you (optional)</dt>
                <dd className="ar-pre">{other}</dd>
              </div>
            )}
          </dl>
        </section>
      )}
      {!!request.bill_text?.sections.length && (
        <section aria-labelledby="ad-text-h">
          <h3 id="ad-text-h" className="ar-h3">
            Surrounding bill text
          </h3>
          <div className="ar-text">
            {request.bill_text.sections.map((section) => (
              <div key={section.source_order} data-cited={section.cited || undefined}>
                <div className="ar-text-label">{section.section}</div>
                <div className="ar-text-body">{section.text}</div>
              </div>
            ))}
          </div>
        </section>
      )}
      {(canEdit || readOnly) && (
        <section aria-label="Public wording and video" className="ar-run">
          {canEdit ? (
            <div className="ar-field">
              <label htmlFor="ad-wording" className="ar-h3">
                Public wording
              </label>
              <textarea
                id="ad-wording"
                className="ra-in ra-text"
                rows={8}
                maxLength={5000}
                value={shownWording}
                onChange={(event) => setWording(event.target.value)}
              />
            </div>
          ) : (
            <div>
              <h3 className="ar-h3">Public wording</h3>
              <p className="ar-message ar-pre">{shownWording}</p>
            </div>
          )}
          <div className="ar-video">
            <h3 id="ad-video-h" className="ar-h3">
              Video
            </h3>
            {shownVideo ? (
              <figure>
                <div className="ar-video-frame" aria-hidden="true">
                  <svg width="34" height="34" viewBox="0 0 24 24">
                    <path d="M8 5 L19 12 L8 19 Z" fill="#fff" />
                  </svg>
                </div>
                <figcaption>{shownVideo.filename}</figcaption>
              </figure>
            ) : (
              <p className="ar-plain">No video attached. This ad will appear as text only.</p>
            )}
            {canEdit && (
              <>
                <input
                  ref={fileInput}
                  id="ad-video"
                  type="file"
                  accept="video/*"
                  tabIndex={-1}
                  aria-hidden="true"
                  className="ar-file"
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    event.target.value = '';
                    if (file) void chooseVideo(file);
                  }}
                />
                <button
                  type="button"
                  className="ar-btn"
                  aria-disabled={uploading || undefined}
                  onClick={() => {
                    if (!uploading) fileInput.current?.click();
                  }}
                >
                  {shownVideo ? 'Replace video' : 'Attach video'}
                </button>
              </>
            )}
          </div>
          {restarted && (
            <p role="status" className="ar-restart">
              Changing approved wording or video starts a new review
            </p>
          )}
        </section>
      )}
      {running && (
        <section aria-labelledby="ad-h" className="ar-actions">
          {placementNumber !== undefined && (
            <div>
              <a
                href={placementHref(placementNumber)}
                target="_blank"
                rel="noopener noreferrer"
                className="ra-link ar-view"
              >
                View on Alethical.com
                <ExternalIcon />
                <span className="f-visually-hidden"> (opens in a new tab)</span>
              </a>
            </div>
          )}
          <div className="ar-field ar-suspend">
            <label htmlFor="ad-suspend" className="ar-lab">
              Reason for suspending
            </label>
            <textarea
              id="ad-suspend"
              className="ra-in ra-text"
              rows={8}
              maxLength={2000}
              value={suspendWhy}
              onChange={(event) => setSuspendWhy(event.target.value)}
            />
            <button
              type="button"
              className="ar-btn ar-btn-danger"
              aria-disabled={!suspendWhy.trim() || busy || undefined}
              onClick={() => void suspend()}
            >
              Suspend
            </button>
          </div>
        </section>
      )}
      {open && (
        <section aria-labelledby="ad-h" className="ar-actions">
          {needsOk && (
            <p className="ar-ok">
              Before approving, get the buyer’s OK on this exact wording and video by private email
            </p>
          )}
          <div>
            <button
              type="button"
              className="ar-btn ar-btn-primary"
              aria-disabled={!approveOk || busy || uploading || undefined}
              onClick={() => {
                if (approveOk) void decide('approve', '');
              }}
            >
              Approve
            </button>
          </div>
          <div className="ar-two">
            <div className="ar-field">
              <label htmlFor="ad-note" className="ar-lab">
                Note the customer sees
              </label>
              <textarea
                id="ad-note"
                className="ra-in ra-text"
                rows={8}
                maxLength={2000}
                value={note}
                onChange={(event) => setNote(event.target.value)}
              />
              <button
                type="button"
                className="ar-btn ar-btn-quiet"
                aria-disabled={!note.trim() || busy || undefined}
                onClick={() => {
                  if (note.trim()) void decide('request_changes', note.trim());
                }}
              >
                Request changes
              </button>
            </div>
            <div className="ar-field">
              <label htmlFor="ad-reason" className="ar-lab">
                Reason the customer sees
              </label>
              <textarea
                id="ad-reason"
                className="ra-in ra-text"
                rows={8}
                maxLength={2000}
                value={reason}
                onChange={(event) => setReason(event.target.value)}
              />
              <button
                type="button"
                className="ar-btn ar-btn-danger"
                aria-disabled={!reason.trim() || busy || undefined}
                onClick={() => {
                  if (reason.trim()) void decide('decline', reason.trim());
                }}
              >
                Decline
              </button>
            </div>
          </div>
        </section>
      )}
      {problem && (
        <p role="alert" className="ra-problem">
          {problem}
        </p>
      )}
      {decided && decisionText && <p className="ar-decision">{decisionText}</p>}
    </article>
  );
}

function safeExternal(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const parsed = new URL(url);
    return parsed.protocol === 'https:' || parsed.protocol === 'http:' ? parsed.href : null;
  } catch {
    return null;
  }
}
