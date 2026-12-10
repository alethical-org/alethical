import type { ReactNode } from 'react';
import { splitSectionLabel } from '@alethical/shared/billText';

import { apiPath, useRead } from '../api/read';
import { returnTarget, withFrom } from '../returnContext';
import { Link, useLocation } from '../router';
import { hrefFor, type RouteMatch } from '../routes';
import { Refused } from '../ui/controls';
import { BackLink, LoadingLine } from '../ui/parts';
import { billsApi, type BillDetail } from './legislationRecords';
import {
  billText,
  byline,
  citedParts,
  countText,
  isRequestId,
  isWritten,
  latestEvent,
  minnesotaDay,
  optionLabel,
  placementHref,
  positionWord,
  REQUESTS_PATH,
  requestFormHref,
  requestPath,
  showsResults,
  sponsorTypeLabel,
  statusWord,
  writtenPositionsHref,
  subjectLines,
  historyRows,
  tone,
  type BillRef,
  type CitableBill,
  type RequestDetail,
  type RequestSummary,
  type StatusWord,
} from './policyAds/model';
import { NotFound } from './Status';
import './policyAds.css';

/** The plain-language title the public site names a bill by; the number alone
 * while it loads or when the bill has none. */
function useShortTitle(bill: BillRef | null | undefined): string | null {
  const read = useRead<BillDetail>(bill ? `${billsApi(bill.bill_key)}?include=ai_analysis` : null);
  return read.data?.ai_analysis?.short_title?.trim() || null;
}

function StatusChip({ word, large = false }: { word: StatusWord; large?: boolean }) {
  const colours = tone(word);
  return (
    <span
      className={large ? 'pa-chip pa-chip-large' : 'pa-chip'}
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

/** "View on Alethical.com": the live ad's public placement record, or a written
 * position's place on its bill page. */
function ViewOnAlethical({ request }: { request: RequestSummary }) {
  // A written position never links a placement record.
  const href = isWritten(request)
    ? request.bill
      ? writtenPositionsHref(request.bill.bill_key)
      : null
    : placementHref(request.placement);
  if (!href) return null;
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="pa-external">
      View on Alethical.com
      <ExternalIcon />
      <span className="f-visually-hidden"> (opens in a new tab)</span>
    </a>
  );
}

function ChangesRequested({ note, reviseHref }: { note: string; reviseHref: string | null }) {
  return (
    <div className="pa-changes">
      <p>{note}</p>
      {reviseHref && (
        <Link to={reviseHref} className="f-btn pa-btn">
          Revise and resubmit
        </Link>
      )}
    </div>
  );
}

function Declined({ day, reason }: { day: string; reason: string }) {
  return (
    <div className="pa-declined">
      <div className="pa-declined-day">Declined {day}</div>
      {reason && <div className="pa-declined-reason">{reason}</div>}
    </div>
  );
}

function Frame({ back, children }: { back: { to: string; name: string }; children: ReactNode }) {
  return (
    <main id="main" className="f-page f-record-page pa-page">
      <BackLink to={back.to} name={back.name} />
      {children}
    </main>
  );
}

/** Policy ad studio (Policy ad studio drawing): the account's own ad requests,
 * newest first, each opening its request page. */
export function PolicyAdStudio() {
  const location = useLocation();
  const here = location.pathname + location.search;
  const read = useRead<RequestSummary[]>(REQUESTS_PATH);
  const back = returnTarget(location.search) ?? {
    to: hrefFor('home'),
    name: 'Dashboard',
  };
  const requestHref = requestFormHref(here);
  const rows = read.data ?? [];

  let body: ReactNode;
  if (read.loading) {
    body = (
      <div role="status" aria-busy="true" className="pa-skeleton">
        <span className="f-visually-hidden">Loading…</span>
        {[1, 2, 3].map((key) => (
          <div key={key} className="pa-skeleton-card">
            <div className="pa-sk pa-sk-1" />
            <div className="pa-sk pa-sk-2" />
          </div>
        ))}
      </div>
    );
  } else if (!read.data) {
    body = (
      <div className="pa-list-top">
        <Refused onRetry={read.retry} retrying={read.pending}>
          Couldn’t load your ad requests
        </Refused>
      </div>
    );
  } else if (rows.length === 0) {
    body = requestHref ? (
      <div className="pa-empty">
        <Link to={requestHref} className="f-btn pa-btn pa-btn-wide">
          Request your first ad
        </Link>
      </div>
    ) : null;
  } else {
    body = (
      <div className="pa-list">
        <div aria-hidden="true" className="pa-heads pa-grid">
          {[
            'Placement',
            'Bill or profile',
            'Position',
            'Paid for by',
            'Submitted',
            'Review status',
          ].map((head) => (
            <span key={head}>{head}</span>
          ))}
        </div>
        <ul>
          {rows.map((request) => (
            <RequestRow key={request.id} request={request} here={here} />
          ))}
        </ul>
      </div>
    );
  }

  return (
    <Frame back={back}>
      <div className="pa-head">
        <div className="pa-head-text">
          <h1 tabIndex={-1} className="pa-title">
            Policy ad studio
          </h1>
        </div>
        {requestHref && !(read.data && rows.length === 0) && (
          <div className="pa-actions">
            <Link to={requestHref} className="f-btn pa-btn pa-btn-wide">
              Request an ad
            </Link>
          </div>
        )}
      </div>
      {body}
    </Frame>
  );
}

function RequestRow({ request, here }: { request: RequestSummary; here: string }) {
  const shortTitle = useShortTitle(request.profile ? null : request.bill);
  const word = statusWord(request.status, request.placement, request.request_type);
  const written = isWritten(request);
  const position = positionWord(request, request.position);
  const { subject, sub } = subjectLines(request, shortTitle);
  const href = withFrom(hrefFor('policy-ad', { id: request.id }), here);
  // The list serves no notes; the request page carries them.
  return (
    <li className="pa-row">
      <dl className="pa-grid pa-cells">
        <div className="pa-cell pa-cell-wide">
          <dt>Placement</dt>
          <dd className="pa-strong">{optionLabel(request.request_type)}</dd>
        </div>
        <div className="pa-cell pa-cell-wide">
          <dt>Bill or profile</dt>
          <dd>
            <Link to={href} data-return-key={request.id} className="pa-open">
              <span>{subject || optionLabel(request.request_type)}</span>
              {sub && <span className="pa-open-sub">{sub}</span>}
            </Link>
          </dd>
        </div>
        <div className={position ? 'pa-cell' : 'pa-cell pa-cell-empty'}>
          {position && (
            <>
              <dt>Position</dt>
              <dd>{position}</dd>
            </>
          )}
        </div>
        <div className={written ? 'pa-cell pa-cell-empty' : 'pa-cell'}>
          {!written && (
            <>
              <dt>Paid for by</dt>
              <dd className="pa-wrap">{request.payer_name}</dd>
            </>
          )}
        </div>
        <div className="pa-cell">
          <dt>Submitted</dt>
          <dd className="f-num">{minnesotaDay(request.submitted_at)}</dd>
        </div>
        <div className="pa-cell">
          <dt>Review status</dt>
          <dd>
            <StatusChip word={word} />
          </dd>
        </div>
      </dl>
      <RowNotes request={request} word={word} here={here} />
    </li>
  );
}

/** A changes-requested or declined row reads its note from the request itself. */
function RowNotes({
  request,
  word,
  here,
}: {
  request: RequestSummary;
  word: StatusWord;
  here: string;
}) {
  const needsNote = word === 'Changes requested' || word === 'Declined';
  const detail = useRead<RequestDetail>(needsNote ? requestPath(request.id) : null);
  if (word === 'Live')
    return (
      <div className="pa-row-live">
        <ViewOnAlethical request={request} />
      </div>
    );
  if (!needsNote || !detail.data) return null;
  if (word === 'Changes requested') {
    const note = latestEvent(detail.data.history, 'changes_requested')?.note?.trim();
    if (!note) return null;
    return <ChangesRequested note={note} reviseHref={requestFormHref(here, request.id)} />;
  }
  const event = latestEvent(detail.data.history, 'declined');
  if (!event) return null;
  return <Declined day={minnesotaDay(event.at)} reason={event.note?.trim() ?? ''} />;
}

/** 1 request (Policy ad studio drawing, a request opened): its results, message,
 * files, review history and the facts it was submitted with. */
export function PolicyAdRequest({ match }: { match: RouteMatch }) {
  const id = match.params.id ?? '';
  const location = useLocation();
  const here = location.pathname + location.search;
  const valid = isRequestId(id);
  const read = useRead<RequestDetail>(valid ? requestPath(id) : null);
  const request = read.data;
  const bill = request?.current?.bill ?? request?.bill ?? null;
  const shortTitle = useShortTitle(bill);
  const citable = useRead<CitableBill>(
    bill ? apiPath(['finance', 'policy-ads', 'bills', bill.bill_key]) : null,
  );
  const back = returnTarget(location.search) ?? {
    to: hrefFor('policy-ads'),
    name: 'Policy ad studio',
  };

  if (!valid || read.notFound) return <NotFound />;
  if (read.loading)
    return (
      <Frame back={back}>
        <LoadingLine>Loading…</LoadingLine>
      </Frame>
    );
  if (!request)
    return (
      <Frame back={back}>
        <div className="pa-list-top">
          <Refused onRetry={read.retry} retrying={read.pending}>
            Couldn’t load this request
          </Refused>
        </div>
      </Frame>
    );

  const current = request.current;
  const word = statusWord(request.status, request.placement, request.request_type);
  const written = isWritten(request);
  const profile = current.profile ?? request.profile;
  const position = positionWord(request, current.position);
  const billLine = billText(bill, shortTitle);
  const subject = profile
    ? profile.name?.trim() || optionLabel(request.request_type)
    : billLine || optionLabel(request.request_type);
  const headSub = profile ? '' : written ? byline(request.author) : '';
  const changes = latestEvent(request.history, 'changes_requested');
  const declined = latestEvent(request.history, 'declined');
  const cited = citedParts(bill, citable.data, splitSectionLabel);
  const sourceUrl = safeExternal(bill?.source_url);
  const results = request.results;
  const counted =
    results && (results.times_shown !== null || results.times_opened !== null) ? results : null;
  const contact = current.review_contact;
  const contactOther = contact?.other?.trim();

  const facts: Array<{
    label: string;
    value: ReactNode;
    href?: string | null;
  }> = [{ label: 'Placement', value: optionLabel(request.request_type) }];
  if (profile && bill) facts.push({ label: 'Bill', value: billLine });
  if (cited.version)
    facts.push({
      label: 'Bill version',
      value: cited.version,
      href: sourceUrl,
    });
  if (cited.section) facts.push({ label: 'Cited section', value: cited.section });
  if (position) facts.push({ label: 'Position', value: position });
  if (!written) {
    facts.push({
      label: 'Sponsor type',
      value: sponsorTypeLabel(current.sponsor_type),
    });
    facts.push({ label: 'Paid for by', value: current.payer_name });
  }
  return (
    <Frame back={back}>
      <div className="pa-detail-head">
        <h1 tabIndex={-1} className="pa-title">
          {subject}
        </h1>
        <StatusChip word={word} large />
      </div>
      {word === 'Live' && (
        <div className="pa-detail-live">
          <ViewOnAlethical request={request} />
        </div>
      )}
      {headSub && <div className="pa-head-sub">{headSub}</div>}
      {word === 'Changes requested' && changes?.note?.trim() && (
        <div className="pa-detail-note">
          <ChangesRequested
            note={changes.note.trim()}
            reviseHref={requestFormHref(here, request.id)}
          />
        </div>
      )}
      {word === 'Declined' && declined && (
        <div className="pa-detail-note">
          <Declined day={minnesotaDay(declined.at)} reason={declined.note?.trim() ?? ''} />
        </div>
      )}
      <div className="pa-detail-grid">
        <div className="pa-detail-main">
          {showsResults(request, word) && (
            <section aria-labelledby="pa-res-h" className="pa-card">
              <h2 id="pa-res-h">Results</h2>
              {counted ? (
                <>
                  <dl className="pa-counts">
                    {(
                      [
                        ['Times shown', counted.times_shown],
                        ['Times opened', counted.times_opened],
                      ] as const
                    ).map(([label, value]) => (
                      <div key={label}>
                        <dt>{label}</dt>
                        <dd data-missing={value === null || undefined}>{countText(value)}</dd>
                      </div>
                    ))}
                  </dl>
                  {counted.counts_through && (
                    <p className="pa-through">
                      Counts through {minnesotaDay(counted.counts_through)}
                    </p>
                  )}
                </>
              ) : (
                <p className="pa-none">Not counted yet</p>
              )}
            </section>
          )}
          <section aria-labelledby="pa-msg-h" className="pa-card">
            <h2 id="pa-msg-h">Submitted message</h2>
            <p className="pa-message">{current.message}</p>
          </section>
          <section aria-labelledby="pa-hist-h" className="pa-card">
            <h2 id="pa-hist-h">Review history</h2>
            <ol className="pa-lines pa-history">
              {historyRows(request).map((row, index) => (
                <li key={index}>
                  <span className="pa-strong">{row.what}</span>
                  <span className="pa-when">{row.when}</span>
                </li>
              ))}
            </ol>
          </section>
        </div>
        <div className="pa-detail-side">
          <dl className="pa-card pa-facts">
            {facts.map((fact) => (
              <div key={fact.label}>
                <dt>{fact.label}</dt>
                <dd>
                  {fact.href ? (
                    <a
                      href={fact.href}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="pa-fact-link"
                    >
                      <span>{fact.value}</span>
                      <ExternalIcon />
                      <span className="f-visually-hidden"> (opens in a new tab)</span>
                    </a>
                  ) : (
                    fact.value
                  )}
                </dd>
              </div>
            ))}
          </dl>
          {(contact?.email || contactOther) && (
            <section
              role="group"
              aria-labelledby="pa-reach-h"
              aria-describedby="pa-reach-d"
              className="pa-card pa-reach"
            >
              <h2 id="pa-reach-h">How we reach you</h2>
              <p id="pa-reach-d" className="pa-reach-line">
                Only Alethical sees these
              </p>
              <dl className="pa-facts">
                {contact?.email && (
                  <div>
                    <dt>Email</dt>
                    <dd>{contact.email}</dd>
                  </div>
                )}
                {contactOther && (
                  <div>
                    <dt>Another way to reach you (optional)</dt>
                    <dd className="pa-pre">{contactOther}</dd>
                  </div>
                )}
              </dl>
            </section>
          )}
        </div>
      </div>
    </Frame>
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
