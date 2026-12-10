import { useCallback, useEffect, useId, useRef, useState } from 'react';

import { ApiError, listPolicyAreasFromApi } from '../../data/api';
import {
  addPosition,
  editPosition,
  findBillKey,
  getOwnerContent,
  removePosition,
  type PositionDraft,
} from '../../data/profileContent';
import type { PolicyArea } from '../../data/api';
import { titleCaseIssue } from '../../lib/issues';
import {
  BILL_NOT_HELD,
  billNumberFromInput,
  positionDateLine,
  type ProfilePosition,
} from '../../lib/profileContent';
import { billNumberFromId } from '../../lib/share';

type Status = 'loading' | 'ready' | 'unavailable';
type Busy = { kind: 'save' } | { kind: 'remove'; id: string } | null;

/**
 * The approved campaign's own positions, on its manage page: add, edit and remove.
 * Shown only to the account that holds the approved profile claim; the API refuses
 * everyone else. Reader guide: docs/product-onboarding/profile-positions-and-ads-guide.md.
 */
export function CandidatePositionsEditor({
  candidateId,
  token,
}: {
  candidateId: string;
  token: string;
}) {
  const ids = useId();
  const [status, setStatus] = useState<Status>('loading');
  const [positions, setPositions] = useState<ProfilePosition[]>([]);
  const [editing, setEditing] = useState<ProfilePosition | null>(null);
  const [issue, setIssue] = useState('');
  const [bill, setBill] = useState('');
  const [body, setBody] = useState('');
  const [billError, setBillError] = useState(false);
  const [bodyError, setBodyError] = useState(false);
  const [failed, setFailed] = useState<(() => void) | null>(null);
  const [busy, setBusy] = useState<Busy>(null);
  const [announcement, setAnnouncement] = useState('');
  const billRef = useRef<HTMLInputElement>(null);
  const bodyRef = useRef<HTMLTextAreaElement>(null);
  const formRef = useRef<HTMLDivElement>(null);
  const { names: issues, failed: issuesFailed, retry: retryIssues } = useIssueNames(editing?.issue);
  const chosenIssue = issue || issues[0] || '';

  const load = useCallback(
    (signal?: AbortSignal) => {
      setStatus((current) => (current === 'ready' ? current : 'loading'));
      return getOwnerContent(token, 'candidate', candidateId, signal).then(
        (content) => {
          if (signal?.aborted) return;
          setPositions(content.positions);
          setStatus('ready');
        },
        () => {
          if (!signal?.aborted)
            setStatus((current) => (current === 'ready' ? current : 'unavailable'));
        },
      );
    },
    [candidateId, token],
  );
  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  const resetForm = () => {
    setEditing(null);
    setIssue('');
    setBill('');
    setBody('');
    setBillError(false);
    setBodyError(false);
    setFailed(null);
  };

  const startEdit = (position: ProfilePosition) => {
    setEditing(position);
    setIssue(position.issue);
    setBill(position.bill ? billNumberFromId(position.bill.bill_key) : '');
    setBody(position.body);
    setBillError(false);
    setBodyError(false);
    setFailed(null);
    requestAnimationFrame(() => {
      formRef.current?.scrollIntoView({ block: 'nearest' });
      bodyRef.current?.focus();
    });
  };

  const save = async () => {
    // Nothing saves without an issue; the list may still be loading or have failed.
    if (busy || !chosenIssue) return;
    const text = body.trim();
    if (!text) {
      setBodyError(true);
      bodyRef.current?.focus();
      return;
    }
    setBodyError(false);
    setBillError(false);
    setFailed(null);
    setBusy({ kind: 'save' });
    try {
      let billKey: string | null = null;
      if (bill.trim()) {
        const number = billNumberFromInput(bill);
        // An unchanged Bill keeps the bill the position already names: a bare number
        // looks up the current regular session, which would move a position about an
        // older Legislature's or a special session's bill.
        const kept =
          editing?.bill && number === billNumberFromId(editing.bill.bill_key)
            ? editing.bill.bill_key
            : null;
        billKey = kept ?? (number ? await findBillKey(number) : null);
        if (!billKey) {
          setBillError(true);
          billRef.current?.focus();
          return;
        }
      }
      const draft: PositionDraft = { issue: chosenIssue, body: text, bill_key: billKey };
      const content = editing
        ? await editPosition(token, 'candidate', candidateId, editing.id, {
            ...draft,
            expected_version: editing.version,
          })
        : await addPosition(token, 'candidate', candidateId, draft);
      setPositions(content.positions);
      resetForm();
      setAnnouncement(editing ? 'Position saved' : 'Position added');
    } catch (error) {
      if (error instanceof ApiError && error.problem === 'policy-ads-bill') {
        setBillError(true);
        billRef.current?.focus();
      } else {
        if (error instanceof ApiError && error.problem === 'conflict') void load();
        setFailed(() => () => void save());
      }
    } finally {
      setBusy(null);
    }
  };

  const remove = async (position: ProfilePosition) => {
    if (busy) return;
    setFailed(null);
    setBusy({ kind: 'remove', id: position.id });
    try {
      const content = await removePosition(
        token,
        'candidate',
        candidateId,
        position.id,
        position.version,
      );
      setPositions(content.positions);
      if (editing?.id === position.id) resetForm();
      setAnnouncement('Position removed');
    } catch (error) {
      if (error instanceof ApiError && error.problem === 'conflict') void load();
      setFailed(() => () => void remove(position));
    } finally {
      setBusy(null);
    }
  };

  const headingId = `${ids}-h`;
  const billMessageId = `${ids}-bill-error`;
  const bodyMessageId = `${ids}-body-error`;
  const saving = busy?.kind === 'save';
  return (
    <section aria-labelledby={headingId} className="pe-root">
      <style>{EDITOR_CSS}</style>
      <h2 id={headingId} className="pe-h2">
        Positions
      </h2>
      <p className="pe-help">
        Shown on your public profile, grouped by issue. Plain text, no links.
      </p>
      <span className="pe-visually-hidden" role="status">
        {announcement}
      </span>
      {status === 'loading' ? (
        <div aria-busy="true" className="pe-loading" aria-label="Loading positions">
          {['40%', '96%', '88%'].map((width) => (
            <span key={width} className="pe-skel" style={{ width }} />
          ))}
        </div>
      ) : status === 'unavailable' ? (
        <div role="alert" className="pe-alert pe-alert-plain">
          <span className="pe-alert-text">Positions are unavailable</span>
          <button type="button" className="pe-btn" onClick={() => void load()}>
            Try again
          </button>
        </div>
      ) : (
        <>
          {positions.length ? (
            <ul className="pe-list">
              {positions.map((position) => {
                const removing = busy?.kind === 'remove' && busy.id === position.id;
                return (
                  <li key={position.id} className="pe-item">
                    <div className="pe-item-main">
                      <div className="pe-item-top">
                        <span className="pe-issue">{position.issue}</span>
                        {position.bill ? (
                          <span className="pe-bill">
                            {billNumberFromId(position.bill.bill_key)}
                          </span>
                        ) : (
                          <span className="pe-proposal">Proposal, no bill</span>
                        )}
                        <span className="pe-date">{positionDateLine(position)}</span>
                      </div>
                      <span className="pe-body">{position.body}</span>
                    </div>
                    <div className="pe-item-actions">
                      <button
                        type="button"
                        className="pe-btn"
                        aria-disabled={busy ? true : undefined}
                        aria-label={`Edit position on ${position.issue.toLowerCase()}`}
                        onClick={() => !busy && startEdit(position)}
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        className="pe-btn"
                        aria-disabled={busy ? true : undefined}
                        aria-label={`Remove position on ${position.issue.toLowerCase()}`}
                        onClick={() => void remove(position)}
                      >
                        {removing ? <span className="pe-spinner" aria-hidden="true" /> : null}
                        Remove
                      </button>
                    </div>
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="pe-empty">No positions yet</p>
          )}
          <div ref={formRef} className="pe-form">
            <h3 className="pe-h3">{editing ? 'Edit position' : 'Add a position'}</h3>
            <div className="pe-field">
              <label htmlFor={`${ids}-issue`} className="pe-label">
                Issue
              </label>
              <div className="pe-select-wrap">
                <select
                  id={`${ids}-issue`}
                  className="pe-input pe-select"
                  value={chosenIssue}
                  onChange={(event) => setIssue(event.target.value)}
                >
                  {issues.map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))}
                </select>
                <svg
                  className="pe-chevron"
                  width="20"
                  height="20"
                  viewBox="0 0 24 24"
                  fill="none"
                  aria-hidden="true"
                >
                  <path
                    d="M6 9 L12 15 L18 9"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              </div>
              {issuesFailed ? (
                <div role="alert" className="pe-alert">
                  <span className="pe-alert-text pe-alert-small">
                    We couldn’t complete this request
                  </span>
                  <button type="button" className="pe-btn" onClick={retryIssues}>
                    Try again
                  </button>
                </div>
              ) : null}
            </div>
            <div className="pe-field">
              <label htmlFor={`${ids}-bill`} className="pe-label">
                Bill (optional)
              </label>
              <input
                ref={billRef}
                id={`${ids}-bill`}
                className={billError ? 'pe-input pe-invalid' : 'pe-input'}
                value={bill}
                placeholder="For example, HF 5162"
                autoComplete="off"
                maxLength={100}
                aria-invalid={billError || undefined}
                aria-describedby={billError ? billMessageId : undefined}
                onChange={(event) => {
                  setBill(event.target.value);
                  if (billError) setBillError(false);
                }}
              />
              {billError ? <FieldError id={billMessageId} message={BILL_NOT_HELD} /> : null}
            </div>
            <div className="pe-field">
              <label htmlFor={`${ids}-body`} className="pe-label">
                Position
              </label>
              <textarea
                ref={bodyRef}
                id={`${ids}-body`}
                className={bodyError ? 'pe-input pe-textarea pe-invalid' : 'pe-input pe-textarea'}
                rows={8}
                maxLength={2000}
                value={body}
                aria-invalid={bodyError || undefined}
                aria-describedby={bodyError ? bodyMessageId : undefined}
                onChange={(event) => {
                  setBody(event.target.value);
                  if (bodyError) setBodyError(false);
                }}
              />
              {bodyError ? (
                <FieldError id={bodyMessageId} message="Write a position before saving" />
              ) : null}
            </div>
            {failed ? (
              <div role="alert" className="pe-alert">
                <span className="pe-alert-text pe-alert-small">
                  We couldn’t complete this request
                </span>
                <button type="button" className="pe-btn" onClick={() => failed()}>
                  Try again
                </button>
              </div>
            ) : null}
            <div className="pe-actions">
              <button
                type="button"
                className="pe-btn pe-primary"
                aria-disabled={busy || !chosenIssue ? true : undefined}
                onClick={() => void save()}
              >
                {saving ? <span className="pe-spinner pe-spinner-dark" aria-hidden="true" /> : null}
                {saving ? 'Saving position…' : 'Save position'}
              </button>
              <button
                type="button"
                className="pe-btn"
                aria-disabled={saving ? true : undefined}
                onClick={() => !saving && resetForm()}
              >
                Cancel
              </button>
            </div>
          </div>
        </>
      )}
    </section>
  );
}

function FieldError({ id, message }: { id: string; message: string }) {
  return (
    <span id={id} className="pe-field-error">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="2" />
        <path
          d="M12 7.5 V13 M12 16.2 V16.4"
          stroke="currentColor"
          strokeWidth="2.2"
          strokeLinecap="round"
        />
      </svg>
      <span>{message}</span>
    </span>
  );
}

/** The site's own issue names (the /bills issue list), plus the one being edited if it is not among them. */
function useIssueNames(current: string | undefined) {
  const [areas, setAreas] = useState<PolicyArea[]>([]);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let live = true;
    setFailed(false);
    listPolicyAreasFromApi(undefined, 'legislature').then(
      (list) => live && setAreas(list),
      () => live && setFailed(true),
    );
    return () => {
      live = false;
    };
  }, [attempt]);
  const names = areas.map((area) => titleCaseIssue(area.name));
  const unique = [...new Set(names)].sort((a, b) => a.localeCompare(b));
  if (current && !unique.includes(current)) unique.unshift(current);
  return { names: unique, failed, retry: () => setAttempt((count) => count + 1) };
}

const EDITOR_CSS = `
.pe-root{margin-top:36px;font-family:'Libre Franklin',Helvetica,Arial,sans-serif;color:#11150f}
.pe-h2{margin:0;font-size:24px;font-weight:800;letter-spacing:-0.01em}
.pe-help{margin:8px 0 0;font-size:15.5px;line-height:1.5;color:#4f5651;text-wrap:pretty}
.pe-visually-hidden{position:absolute;width:1px;height:1px;margin:-1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.pe-list{margin:16px 0 0;padding:0;list-style:none;display:flex;flex-direction:column;gap:10px}
.pe-item{padding:16px 17px;background:#ffffff;border:1px solid rgba(17,21,15,0.1);border-radius:14px;display:flex;flex-direction:row;gap:12px 20px;justify-content:space-between;align-items:flex-start}
.pe-item-main{min-width:0;flex:1;display:flex;flex-direction:column;gap:5px}
.pe-item-top{display:flex;flex-wrap:wrap;align-items:center;gap:6px 12px}
.pe-issue{font-size:16px;font-weight:800}
.pe-proposal{padding:2px 8px;background:#ffffff;border:1px solid rgba(17,21,15,0.14);border-radius:6px;font-size:13px;font-weight:700;color:#4f5651}
.pe-bill{padding:2px 8px;background:#fbf1e2;border:1px solid #f0d6a8;border-radius:6px;font-size:13px;font-weight:800;color:#8a5512;font-variant-numeric:tabular-nums}
.pe-date{font-size:14px;font-weight:600;color:#4f5651;font-variant-numeric:tabular-nums}
.pe-body{font-size:15.5px;line-height:1.5;color:#2c322c;overflow-wrap:anywhere;white-space:pre-line}
.pe-item-actions{display:flex;gap:10px;flex:none}
.pe-empty{margin:16px 0 0;padding:16px 17px;background:#ffffff;border:1px solid rgba(17,21,15,0.1);border-radius:14px;font-size:16px;font-weight:600;color:#4f5651}
.pe-form{margin-top:18px;padding:18px 17px;background:#f7f8f8;border:1px solid rgba(17,21,15,0.08);border-radius:14px}
.pe-h3{margin:0;font-size:18px;font-weight:800}
.pe-field{margin-top:16px}
.pe-label{display:block;font-size:16px;font-weight:700}
.pe-input{box-sizing:border-box;margin-top:8px;width:100%;min-height:48px;padding:0 14px;background:#ffffff;border:1px solid rgba(17,21,15,0.2);border-radius:12px;font-family:inherit;font-size:16px;color:#11150f;outline:none;appearance:none;-webkit-appearance:none}
.pe-input:focus{border-color:#5b30d6;box-shadow:0 0 0 3px rgba(91,48,214,0.22)}
.pe-input::placeholder{color:#6f756f}
.pe-invalid{border-color:#a3421a}
.pe-select-wrap{position:relative}
.pe-select{padding-right:44px;cursor:pointer}
.pe-chevron{position:absolute;right:14px;top:calc(50% + 4px);transform:translateY(-50%);pointer-events:none;color:#4f5651}
.pe-textarea{min-height:222px;field-sizing:content;padding:12px 14px;line-height:1.55;resize:vertical}
.pe-field-error{margin-top:8px;display:flex;align-items:flex-start;gap:8px;font-size:15px;line-height:1.45;font-weight:700;color:#a3421a}
.pe-field-error svg{flex:none;margin-top:2px}
.pe-actions{margin-top:16px;display:flex;flex-direction:row;flex-wrap:wrap;align-items:center;gap:10px 12px}
.pe-btn{white-space:nowrap;min-height:44px;padding:0 22px;border-radius:12px;font-family:inherit;font-size:16px;font-weight:700;cursor:pointer;background:#ffffff;border:1px solid rgba(17,21,15,0.2);color:#11150f;display:inline-flex;align-items:center;justify-content:center;gap:9px}
.pe-actions .pe-btn{min-height:48px}
@media(hover:hover){.pe-btn:hover{background:#f7f8fa;border-color:rgba(17,21,15,0.3)}}
.pe-btn:active{background:#eceff1}
.pe-btn:focus-visible{outline:2px solid #7c5cff;outline-offset:2px}
.pe-btn:focus:not(:focus-visible){outline:none}
.pe-primary{background:#2ed47e;border-color:#2ed47e;color:#06231a}
@media(hover:hover){.pe-primary:hover{background:#28bf71;border-color:#28bf71}}
.pe-primary:active{background:#23ad66;border-color:#23ad66}
.pe-btn[aria-disabled="true"]{cursor:not-allowed}
.pe-primary[aria-disabled="true"]{cursor:progress;background:#2ed47e;border-color:#2ed47e}
.pe-spinner{width:16px;height:16px;border-radius:50%;border:2px solid rgba(17,21,15,0.2);border-top-color:#4f5651;animation:pe-spin .8s linear infinite}
.pe-spinner-dark{border-color:rgba(6,35,26,0.25);border-top-color:#06231a}
@keyframes pe-spin{to{transform:rotate(360deg)}}
@media(prefers-reduced-motion:reduce){.pe-spinner{animation-duration:2.4s}.pe-skel{animation:none}}
.pe-alert{margin-top:12px;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px 16px;padding:12px 14px;background:#fdf6e7;border:1px solid #efd9a8;border-radius:12px}
.pe-alert-plain{margin-top:16px;padding:16px 17px;background:#ffffff;border-color:rgba(17,21,15,0.1);border-radius:14px}
.pe-alert-text{font-size:16px;font-weight:800}
.pe-alert-small{font-size:15.5px}
.pe-loading{margin-top:16px;padding:18px;background:#f1f2f4;border-radius:16px;display:flex;flex-direction:column;gap:10px}
.pe-skel{display:block;height:12px;border-radius:6px;background:#e2e5e4;animation:pe-pulse 1.4s ease-in-out infinite}
@keyframes pe-pulse{50%{opacity:.55}}
@media(max-width:767.98px){
.pe-h2{font-size:22px}
.pe-item{flex-direction:column;align-items:stretch}
.pe-actions{flex-direction:column;align-items:stretch}
.pe-actions .pe-btn{width:100%}
}
`;
