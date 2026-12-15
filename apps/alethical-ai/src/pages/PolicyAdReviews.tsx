import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';

import { apiGet, apiPath, clearReadCache, useRead } from '../api/read';
import { useResearchSession } from '../auth/session';
import { returnTarget } from '../returnContext';
import { navigate, useLocation } from '../router';
import { hrefFor } from '../routes';
import { useBand } from '../ui/band';
import { Refused } from '../ui/controls';
import { BackLink } from '../ui/parts';
import { billsApi, dayLabel, versionLabel, type BillDetail } from './legislationRecords';
import {
  adminRequestPath,
  centsFromField,
  currentPlacement,
  dollarsField,
  fromLine,
  moneyText,
  publicWording,
  queuePath,
  reviewList,
  isVideoAd,
  useAdminAccess,
  type AdminView,
  type QueueItem,
  type QueuePage,
} from './policyAds/admin';
import { citedVersion, sectionOption, versionLine, type CitableBill } from './policyAds/form';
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
  writtenPositionsHref,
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
  const suspended = useRead<QueuePage>(queuePath('suspended'), {
    unwrapped: true,
  });
  const reads = [waiting, approved, suspended];
  // What staff did on this visit: each request's latest state, so it moves to
  // its new list (or keeps its place with its new status) without a reload.
  const [changed, setChanged] = useState<Record<string, QueueItem>>({});
  // The request whose detail to move to once it loads (below computer width).
  const [jump, setJump] = useState<string | null>(null);
  // Approved ads whose wording or video staff are changing wait for review again.
  const [reopened, setReopened] = useState<string | null>(null);
  const markReopened = useCallback((id: string, on: boolean) => {
    setReopened((earlier) => (on ? id : earlier === id ? null : earlier));
  }, []);
  const loading = reads.some((read) => read.loading);
  const failed = !loading && reads.some((read) => !read.data);

  const seen = new Set<string>();
  const items: Array<{ item: QueueItem; from: 'waiting' | 'other' }> = [];
  for (const [read, from] of [
    [waiting, 'waiting'],
    [approved, 'other'],
    [suspended, 'other'],
  ] as const)
    for (const item of read.data?.data ?? [])
      if (!seen.has(item.id)) {
        seen.add(item.id);
        items.push({ item: changed[item.id] ?? item, from });
      }
  const listOf = (item: QueueItem, from: 'waiting' | 'other') => {
    if (reopened === item.id) return 'waiting';
    const list = reviewList(item);
    // A request decided on this visit keeps its place in Waiting for review.
    if (list === null && from === 'waiting') return 'waiting';
    return list;
  };
  const queue = items.filter(({ item, from }) => listOf(item, from) === 'waiting');
  const approvedAds = items.filter(({ item, from }) => listOf(item, from) === 'approved');
  const live = items.filter(({ item, from }) => listOf(item, from) === 'live');
  const picked = new URLSearchParams(location.search).get('request') ?? '';
  const all = [...queue, ...approvedAds, ...live].map(({ item }) => item);
  const current = all.find((item) => item.id === picked) ?? all[0] ?? null;
  const pending = queue.filter(
    ({ item }) => item.status === 'in_review' || reopened === item.id,
  ).length;

  function pick(id: string) {
    const params = new URLSearchParams(location.search);
    params.set('request', id);
    // On a phone or tablet opening a request is a step Back undoes, returning to the
    // list where the reader left it; beside the list on a computer it is not.
    navigate(location.pathname + '?' + params.toString(), {
      replace: wide,
      preserveFocus: true,
    });
    // Below computer width the detail sits under the lists; move to its heading once
    // the picked request has loaded, so the heading does not move after the jump.
    if (!wide) setJump(id);
  }

  const group = (id: string, title: string, list: typeof queue) =>
    list.length > 0 && (
      <section aria-labelledby={id} className="ar-group">
        <h2 id={id} className="ar-h2">
          {title}
        </h2>
        <ol>
          {list.map(({ item }) => (
            <QueueRow
              key={item.id}
              item={item}
              on={item.id === current?.id}
              chip={reopened === item.id ? undefined : listChip(item)}
              onPick={() => pick(item.id)}
            />
          ))}
        </ol>
      </section>
    );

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
          onRetry={() => reads.forEach((read) => read.retry())}
          retrying={reads.some((read) => read.pending)}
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
            group('ad-wait-h', 'Waiting for review', queue)
          )}
          {group('ad-appr-h', 'Approved', approvedAds)}
          {group('ad-live-h', 'Live', live)}
        </div>
        {current && (
          <Detail
            key={current.id}
            id={current.id}
            reopened={reopened === current.id}
            jumpTo={jump === current.id}
            onJumped={() => setJump(null)}
            onReopened={markReopened}
            onChanged={(view) => {
              setChanged((earlier) => ({ ...earlier, [view.id]: view }));
              markReopened(view.id, false);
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

/** The status a list row shows: a decision or a suspension, never In review,
 * Approved or Live (the list heading already says those). */
function listChip(item: QueueItem): StatusWord | undefined {
  if (item.status === 'changes_requested') return 'Changes requested';
  if (item.status === 'declined') return 'Declined';
  if (item.status === 'suspended') return 'Suspended';
  return undefined;
}

/** The status beside an opened request's name; a live ad shows none. */
function headChip(item: QueueItem, reopened: boolean): StatusWord | undefined {
  if (reopened) return undefined;
  if (item.status === 'approved') return reviewList(item) === 'live' ? undefined : 'Approved';
  return listChip(item);
}

function QueueRow({
  item,
  on,
  chip,
  onPick,
}: {
  item: QueueItem;
  on: boolean;
  chip?: StatusWord;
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
          {chip && <Chip word={chip} />}
        </span>
      </button>
    </li>
  );
}

const NOT_SAVED = 'Not saved. Your entries are kept.';

function Detail({
  id,
  reopened,
  jumpTo,
  onJumped,
  onReopened,
  onChanged,
}: {
  id: string;
  reopened: boolean;
  jumpTo: boolean;
  onJumped: () => void;
  onReopened: (id: string, on: boolean) => void;
  onChanged: (view: AdminView) => void;
}) {
  const { apiBaseUrl, accessToken, userId } = useResearchSession();
  const read = useRead<AdminView>(adminRequestPath(id));
  const [view, setView] = useState<AdminView | null>(null);
  const shown = view ?? read.data;
  const bill = shown?.current.bill ?? shown?.bill ?? null;
  const shortTitle = useShortTitle(bill?.bill_key);
  const citable = useRead<CitableBill>(
    bill ? apiPath(['finance', 'policy-ads', 'bills', bill.bill_key]) : null,
  );
  const [wording, setWording] = useState<string | null>(null);
  // Undefined keeps the saved attachment; null explicitly removes it.
  const [video, setVideo] = useState<FileView | null>();
  const savedVideo = shown?.current.video_file ?? null;
  const shownVideo = video === undefined ? savedVideo : video;
  const videoChanged = shownVideo?.id !== savedVideo?.id;
  const captions = videoChanged ? null : (shown?.current.prepared?.captions_file ?? null);
  const [uploading, setUploading] = useState(false);
  const [note, setNote] = useState('');
  const [reason, setReason] = useState('');
  const [suspendWhy, setSuspendWhy] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [decisionText, setDecisionText] = useState('');
  const fileInput = useRef<HTMLInputElement>(null);
  const attachButton = useRef<HTMLButtonElement>(null);
  const head = useRef<HTMLHeadingElement>(null);

  // Changing the wording or video of an approved ad that is not live reopens its review.
  const editing =
    !!shown &&
    shown.status === 'approved' &&
    reviewList(shown) === 'approved' &&
    ((wording !== null && wording.trim() !== publicWording(shown).trim()) || videoChanged);
  useEffect(() => {
    if (!editing) return;
    onReopened(id, true);
    return () => onReopened(id, false);
  }, [editing, id, onReopened]);
  const loaded = !!shown;
  useEffect(() => {
    if (!jumpTo || !loaded) return;
    head.current?.focus({ preventScroll: true });
    head.current?.scrollIntoView({ block: 'start' });
    onJumped();
  }, [jumpTo, loaded, onJumped]);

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
  const videoAd = isVideoAd(request);
  const list = reviewList(request);
  const live = list === 'live';
  const savedWording = publicWording(request);
  const shownWording = wording ?? savedWording;
  const prepared = !!current.prepared?.prepared_at;
  const dirty = wording !== null && wording.trim() !== savedWording.trim();
  const changed = dirty || videoChanged;
  const approvedNotLive = list === 'approved';
  // Changing an approved ad that has not started reopens it for a new review.
  const restarted = approvedNotLive && changed;
  const open = !live && (request.status === 'in_review' || restarted);
  const canEdit = videoAd && !live && (request.status === 'in_review' || approvedNotLive);
  const readOnly = videoAd && live;
  const liveOpen = request.status === 'approved' && live;
  // A paid ad's schedule: set once approved, then only the amount while it runs;
  // a suspended ad's reads only. A written position is free and has none.
  const scheduleMode: ScheduleMode | null =
    written || restarted
      ? null
      : approvedNotLive
        ? 'approved'
        : liveOpen
          ? 'running'
          : request.status === 'suspended'
            ? 'suspended'
            : null;
  const suspendedNote =
    request.status === 'suspended'
      ? ([...(request.history ?? [])].reverse().find((event) => event.kind === 'suspended')?.note ??
        '')
      : '';
  const shownDecision = decisionText || suspendedNote;
  const chip = headChip(request, reopened);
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
  // A written position has no placement record; it shows in its bill page's Written positions.
  const viewHref = written
    ? bill
      ? writtenPositionsHref(bill.bill_key)
      : null
    : placementHref(request.placement);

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
  // A section reads by its own heading; its internal id ("laws.0.1.0") never shows.
  const citedLabel = citedSection
    ? sectionOption({ section: null, heading: citedSection.heading })
    : '';
  if (citedLabel) facts.push({ k: 'Cited section', v: citedLabel });
  if (bill)
    facts.push({
      k: 'Bill version',
      v: version ? versionLine(version) : versionLabel(bill.version_code ?? '', null),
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
          captions_file_id:
            shownVideo && !videoChanged ? (current.prepared?.captions_file?.id ?? null) : null,
        },
      );
      if (!saved.ok) {
        setBusy(false);
        setProblem(saved.detail || NOT_SAVED);
        return;
      }
      latest = saved.data;
      setView(latest);
      onChanged(latest);
      setWording(null);
      setVideo(undefined);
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
    onChanged(answer.data);
    setDecisionText(text);
    setNote('');
    setReason('');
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
    onChanged(answer.data);
    setDecisionText(why);
    setSuspendWhy('');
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
          {chip && <Chip word={chip} small={false} />}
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
                {/* The section's own heading, as the cited section reads; never its internal id. */}
                {sectionOption({ section: null, heading: section.heading }) && (
                  <div className="ar-text-label">
                    {sectionOption({ section: null, heading: section.heading })}
                  </div>
                )}
                {section.paragraphs.map((runs, p) => (
                  <p key={p} className="ar-text-body">
                    {runs.map((run, r) =>
                      run.deleted ? (
                        // Struck through as the bill page does; the label keeps it for screen readers.
                        <del key={r}>
                          <span className="f-visually-hidden">removed from current law: </span>
                          {run.text}
                        </del>
                      ) : (
                        run.text
                      ),
                    )}
                  </p>
                ))}
              </div>
            ))}
          </div>
        </section>
      )}
      {(canEdit || readOnly) && (
        <section aria-label="Ad text shown on Alethical.com and video" className="ar-run">
          {canEdit ? (
            <div className="ar-field">
              <label htmlFor="ad-wording" className="ar-h3">
                Ad text shown on Alethical.com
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
              <h3 className="ar-h3">Ad text shown on Alethical.com</h3>
              <p className="ar-message ar-pre">{shownWording}</p>
            </div>
          )}
          <div className="ar-video">
            <h3 id="ad-video-h" className="ar-h3">
              Video
            </h3>
            {shownVideo ? (
              <VideoPreview
                key={JSON.stringify([apiBaseUrl, userId, shownVideo.id, captions?.id])}
                file={shownVideo}
                captions={captions}
              />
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
                <div className="ar-video-actions">
                  <button
                    ref={attachButton}
                    type="button"
                    className="ar-btn"
                    aria-disabled={busy || uploading || undefined}
                    onClick={() => {
                      if (!busy && !uploading) fileInput.current?.click();
                    }}
                  >
                    {shownVideo ? 'Replace video' : 'Attach video'}
                  </button>
                  {shownVideo && (
                    <button
                      type="button"
                      className="ar-btn"
                      aria-disabled={busy || uploading || undefined}
                      onClick={() => {
                        if (busy || uploading) return;
                        setVideo(null);
                        attachButton.current?.focus();
                      }}
                    >
                      Remove video
                    </button>
                  )}
                </div>
              </>
            )}
          </div>
          {restarted && (
            <p role="status" className="ar-restart">
              Changing approved ad text or video starts a new review
            </p>
          )}
        </section>
      )}
      {scheduleMode && (
        <Schedule
          key={request.revision_number + ':' + (request.placement?.placement_number ?? '')}
          request={request}
          mode={scheduleMode}
          onSaved={(saved) => {
            setView(saved);
            onChanged(saved);
          }}
        />
      )}
      {liveOpen && (
        <section aria-labelledby="ad-h" className="ar-actions">
          {viewHref && (
            <div>
              <a
                href={viewHref}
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
          {videoAd && (
            <p className="ar-ok">
              Before approving, get the buyer’s approval by email for the exact ad text and video,
              if included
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
      {request.status !== 'in_review' && !reopened && shownDecision && (
        <p className="ar-decision">{shownDecision}</p>
      )}
    </article>
  );
}

type ScheduleMode = 'approved' | 'running' | 'suspended';

/** First day, Last day (optional) and Amount paid (optional) for a paid ad.
 * Approving never starts an ad: it waits under Approved until staff set its
 * first day here. Saving sends only what changed. */
function Schedule({
  request,
  mode,
  onSaved,
}: {
  request: AdminView;
  mode: ScheduleMode;
  onSaved: (view: AdminView) => void;
}) {
  const { apiBaseUrl, accessToken } = useResearchSession();
  const placement = currentPlacement(request);
  const base = {
    first: placement?.runs_from ?? '',
    last: placement?.runs_until ?? '',
    paid: dollarsField(placement?.amount_paid_cents),
  };
  const [draft, setDraft] = useState(base);
  const [orderError, setOrderError] = useState(false);
  const [result, setResult] = useState<'' | 'saved' | 'failed' | 'refused'>('');
  const [refusal, setRefusal] = useState('');
  const [busy, setBusy] = useState(false);
  const lastField = useRef<HTMLInputElement>(null);
  const number = placement?.placement_number ?? request.placement?.placement_number;

  const datesOpen = mode === 'approved';
  const dirty = datesOpen
    ? draft.first !== base.first || draft.last !== base.last || draft.paid !== base.paid
    : draft.paid !== base.paid;
  const ready = (dirty || result === 'failed') && !busy && number !== undefined;

  function change(patch: Partial<typeof draft>) {
    setDraft((earlier) => ({ ...earlier, ...patch }));
    setOrderError(false);
    if (result === 'saved') setResult('');
  }

  async function save() {
    if (!ready || number === undefined) return;
    if (datesOpen && draft.first && draft.last && draft.last < draft.first) {
      setOrderError(true);
      lastField.current?.focus();
      return;
    }
    const changes: Record<string, string | number | null> = {};
    if (datesOpen && draft.first !== base.first) changes.runs_from = draft.first || null;
    if (datesOpen && draft.last !== base.last) changes.runs_until = draft.last || null;
    if (draft.paid !== base.paid) changes.amount_paid_cents = centsFromField(draft.paid);
    setBusy(true);
    const answer = await writeJson<AdminView>(
      apiBaseUrl,
      accessToken,
      'PATCH',
      apiPath(['admin', 'policy-ads', 'placements', String(number)]),
      changes,
    );
    setBusy(false);
    if (!answer.ok) {
      // No answer, or a server fault: Try again. The server refusing these
      // values: its reason, or Not saved, with the button left as it was.
      if (answer.status === 0 || answer.status >= 500) setResult('failed');
      else {
        setRefusal(answer.detail || NOT_SAVED);
        setResult('refused');
      }
      return;
    }
    const saved = currentPlacement(answer.data);
    setDraft({
      first: saved?.runs_from ?? '',
      last: saved?.runs_until ?? '',
      paid: dollarsField(saved?.amount_paid_cents),
    });
    setResult('saved');
    onSaved(answer.data);
  }

  const readOnlyDay = (label: string, value: string) => (
    <div className="ar-sched-ro">
      <div className="ar-sched-k">{label}</div>
      <div className="ar-sched-v f-num">{dayLabel(value) ?? value}</div>
    </div>
  );

  return (
    <section aria-label="Schedule" className="ar-run">
      <div className="ar-sched">
        {datesOpen ? (
          <div>
            <label htmlFor="ad-first" className="ar-lab ar-sched-lab">
              First day
            </label>
            <input
              id="ad-first"
              type="date"
              className="ra-in ar-sched-in"
              value={draft.first}
              onChange={(event) => change({ first: event.target.value })}
            />
          </div>
        ) : (
          base.first && readOnlyDay('First day', base.first)
        )}
        {datesOpen ? (
          <div>
            <label htmlFor="ad-last" className="ar-lab ar-sched-lab">
              Last day (optional)
            </label>
            <input
              id="ad-last"
              ref={lastField}
              type="date"
              className="ra-in ar-sched-in"
              value={draft.last}
              aria-invalid={orderError || undefined}
              aria-describedby={orderError ? 'ad-last-err' : undefined}
              onChange={(event) => change({ last: event.target.value })}
            />
            {orderError && (
              <p id="ad-last-err" role="alert" className="ar-field-error">
                The last day can’t be before the first day
              </p>
            )}
          </div>
        ) : (
          base.last && readOnlyDay('Last day (optional)', base.last)
        )}
        {mode === 'suspended' ? (
          <div className="ar-sched-ro">
            <div className="ar-sched-k">Amount paid (optional)</div>
            <div className="ar-sched-v f-num">
              {placement?.amount_paid_cents == null
                ? 'Not recorded'
                : moneyText(placement.amount_paid_cents)}
            </div>
          </div>
        ) : (
          <div>
            <label htmlFor="ad-paid" className="ar-lab ar-sched-lab">
              Amount paid (optional)
            </label>
            <div className="ar-money">
              <span aria-hidden="true">$</span>
              <input
                id="ad-paid"
                type="text"
                inputMode="numeric"
                autoComplete="off"
                className="ra-in ar-sched-in f-num"
                value={draft.paid}
                onChange={(event) => change({ paid: event.target.value.replace(/[^0-9,]/g, '') })}
              />
            </div>
          </div>
        )}
      </div>
      {mode !== 'suspended' && (
        <div className="ar-save">
          <button
            id="ad-save"
            type="button"
            className="ar-btn ar-btn-quiet ar-save-btn"
            aria-disabled={!ready || undefined}
            onClick={() => void save()}
          >
            <span className="ar-save-label">
              <span data-off={result === 'failed' || undefined}>Save schedule</span>
              <span data-off={result !== 'failed' || undefined}>Try again</span>
            </span>
          </button>
          <div className="ar-save-note">
            <p role="status" className="ar-saved">
              {result === 'saved' ? 'Schedule saved' : ''}
            </p>
            <p role="alert" className="ar-save-failed">
              {result === 'failed'
                ? 'Couldn’t save the schedule. Try again'
                : result === 'refused'
                  ? refusal
                  : ''}
            </p>
          </div>
        </div>
      )}
    </section>
  );
}

function VideoPreview({ file, captions }: { file: FileView; captions: FileView | null }) {
  const captionsId = captions?.id;
  const nativeCaptions = captions?.content_type === 'text/vtt';
  const { apiBaseUrl, accessToken } = useResearchSession();
  const token = useRef(accessToken);
  token.current = accessToken;
  const [attempt, setAttempt] = useState(0);
  const [preview, setPreview] = useState<
    { url: string; captions: string | null } | 'loading' | 'failed'
  >('loading');

  useEffect(() => {
    const controller = new AbortController();
    // Signed media addresses are short-lived. Read each one on demand, outside
    // the shared read cache, and stop when the attachment leaves the screen.
    const readLink = async (id: string) => {
      const answer = await apiGet<{ url: string }>(
        apiBaseUrl,
        apiPath(['admin', 'policy-ads', 'files', id]),
        token.current,
        fetch,
        controller.signal,
      );
      return answer.state === 'ok' ? safeExternal(answer.data?.url) : null;
    };
    void Promise.all([readLink(file.id), captionsId ? readLink(captionsId) : null]).then(
      ([url, captions]) => {
        if (controller.signal.aborted) return;
        setPreview(url && (!captionsId || captions) ? { url, captions } : 'failed');
      },
    );
    return () => controller.abort();
  }, [apiBaseUrl, file.id, captionsId, attempt]);

  return (
    <figure>
      {preview === 'loading' ? (
        <p className="ar-plain" role="status">
          Loading video preview…
        </p>
      ) : preview === 'failed' ? (
        <Refused
          onRetry={() => {
            setPreview('loading');
            setAttempt((value) => value + 1);
          }}
        >
          Couldn’t load the video preview
        </Refused>
      ) : (
        <>
          <video
            className="ar-video-frame"
            aria-label={file.filename}
            crossOrigin={preview.captions && nativeCaptions ? 'anonymous' : undefined}
            src={preview.url}
            controls
            playsInline
            preload="metadata"
            onError={() => setPreview('failed')}
          >
            {preview.captions && nativeCaptions && (
              <track
                ref={(track) => {
                  if (!track) return;
                  const failed = () => setPreview('failed');
                  track.addEventListener('error', failed);
                  return () => track.removeEventListener('error', failed);
                }}
                kind="captions"
                src={preview.captions}
                srcLang="en"
                label="English"
              />
            )}
          </video>
          {preview.captions && !nativeCaptions && (
            <a
              href={preview.captions}
              target="_blank"
              rel="noopener noreferrer"
              className="ra-link"
            >
              Open captions
              <ExternalIcon />
              <span className="f-visually-hidden"> (opens in a new tab)</span>
            </a>
          )}
        </>
      )}
      <figcaption>{file.filename}</figcaption>
    </figure>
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
