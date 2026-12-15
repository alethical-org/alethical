import { useEffect, useRef, useState, type FormEvent } from 'react';

import { apiPath, clearReadCache, useRead } from '../api/read';
import { useResearchSession } from '../auth/session';
import { returnTarget, withFrom } from '../returnContext';
import { navigate, useLocation } from '../router';
import { hrefFor } from '../routes';
import { useBand } from '../ui/band';
import { LoadingRows, Refused } from '../ui/controls';
import { BackLink } from '../ui/parts';
import { billsApi, type BillDetail, type BillListItem } from './legislationRecords';
import { rowNote, type PeoplePage } from './People';
import {
  billNeed,
  billSearchLabel,
  blankForm,
  choiceWord,
  citedVersion,
  filesLine,
  formFromRequest,
  missingFields,
  REQUEST_TYPES,
  requestBody,
  requirements,
  sectionOption,
  SPONSOR_CHOICES,
  versionLine,
  wherePlacement,
  type CitableBill,
  type FormState,
} from './policyAds/form';
import {
  isRequestId,
  optionLabel,
  requestPath,
  REQUESTS_PATH,
  type Position,
  type RequestDetail,
  type RequestType,
} from './policyAds/model';
import { writeJson } from './policyAds/write';
import { NotFound } from './Status';
import './policyAds.css';

/** Waits until typing pauses before a search reads. */
function useSettled(value: string, ms = 250): string {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(timer);
  }, [value, ms]);
  return value.trim() ? settled : '';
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

function ClearSelection({ name, onClear }: { name: string; onClear: () => void }) {
  return (
    <button type="button" aria-label={name} className="ra-clear" onClick={onClear}>
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path
          d="M6 6 L18 18 M18 6 L6 18"
          stroke="currentColor"
          strokeWidth="2.2"
          strokeLinecap="round"
        />
      </svg>
    </button>
  );
}

function NewTab() {
  return <span className="f-visually-hidden"> (opens in a new tab)</span>;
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

/** Request an ad (Request an ad drawing): 1 form for every request type. With
 * `?revise={id}` it resubmits that request with its last-submitted content. */
export function PolicyAdForm() {
  const location = useLocation();
  const params = new URLSearchParams(location.search);
  const reviseId = params.get('revise') ?? '';
  const revising = reviseId !== '';
  const validRevise = !revising || isRequestId(reviseId);
  const original = useRead<RequestDetail>(revising && validRevise ? requestPath(reviseId) : null);
  const back = returnTarget(location.search) ?? {
    to: hrefFor('policy-ads'),
    name: 'Policy ad studio',
  };

  if (!validRevise || original.notFound) return <NotFound />;
  if (revising && original.loading)
    return (
      <main id="main" className="f-page f-record-page pa-page">
        <BackLink to={back.to} name={back.name} />
        <LoadingRows />
      </main>
    );
  if (revising && !original.data)
    return (
      <main id="main" className="f-page f-record-page pa-page">
        <BackLink to={back.to} name={back.name} />
        <div className="pa-list-top">
          <Refused onRetry={original.retry} retrying={original.pending}>
            Couldn’t load this request
          </Refused>
        </div>
      </main>
    );
  return <RequestForm key={reviseId || 'new'} back={back} original={original.data} />;
}

function RequestForm({
  back,
  original,
}: {
  back: { to: string; name: string };
  original: RequestDetail | null;
}) {
  const { apiBaseUrl, accessToken } = useResearchSession();
  const band = useBand();
  const isPhone = band === 'phone';
  const originalBill = original ? (original.current.bill ?? original.bill) : null;
  const originalTitle = useRead<BillDetail>(
    originalBill ? `${billsApi(originalBill.bill_key)}?include=ai_analysis` : null,
  ).data?.ai_analysis?.short_title?.trim();
  const [state, setState] = useState<FormState>(() =>
    original ? formFromRequest(original, null) : blankForm(),
  );
  const [billQ, setBillQ] = useState('');
  const [profQ, setProfQ] = useState('');
  const [sending, setSending] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [tried, setTried] = useState(false);
  const billField = useRef<HTMLInputElement>(null);
  const profileField = useRef<HTMLInputElement>(null);
  const lockedProfileField = useRef<HTMLTextAreaElement>(null);
  const type = state.type;
  const set = <K extends keyof FormState>(key: K, value: FormState[K]) =>
    setState((current) => ({ ...current, [key]: value }));

  // A revised request's bill shows its plain-language title once it loads.
  useEffect(() => {
    if (originalTitle)
      setState((current) =>
        current.bill && current.bill.bill_key === originalBill?.bill_key && !current.bill.title
          ? { ...current, bill: { ...current.bill, title: originalTitle } }
          : current,
      );
  }, [originalTitle, originalBill?.bill_key]);

  const need = billNeed(state.type);
  const written = state.type === 'bill_written';
  const citable = useRead<CitableBill>(
    state.bill && need !== 'none'
      ? apiPath(['finance', 'policy-ads', 'bills', state.bill.bill_key])
      : null,
  );
  const version = citedVersion(citable.data);
  const sections = version?.sections ?? [];
  const billUnavailable = !!citable.data && sections.length === 0;
  const billReadFailed = citable.failed || citable.notFound;

  // The first section is chosen once the bill's text loads; a revision keeps
  // the section it cited when that label names exactly 1 section.
  useEffect(() => {
    if (!version || state.section !== null) return;
    const cited = original?.current.bill?.section;
    const same = cited ? sections.filter((section) => section.section === cited) : [];
    const pick = same.length === 1 ? same[0] : sections[0];
    if (pick) setState((current) => ({ ...current, section: pick.source_order }));
  }, [version, sections, state.section, original]);

  const billQuery = useSettled(need === 'none' || state.bill ? '' : billQ);
  const billHits = useRead<BillListItem[]>(
    billQuery
      ? `${billsApi()}?${new URLSearchParams({ q: billQuery, limit: '8', view: 'directory', include: 'file_type,file_number' })}`
      : null,
  );
  const profQuery = useSettled(type === 'profile_video' && !state.profile ? profQ : '');
  // Older requests hold the profile's identity and name, but not its directory description.
  const profile = state.profile;
  const lookUpDescription = !!profile?.name && !profile.line;
  const legislatorQuery =
    lookUpDescription && profile.kind === 'legislator' ? profile.name : profQuery;
  const candidateQuery =
    lookUpDescription && profile.kind === 'candidate' ? profile.name : profQuery;
  const legislators = useRead<PeoplePage>(
    legislatorQuery
      ? apiPath(['finance', 'people'], {
          q: legislatorQuery,
          type: 'legislators',
          limit: 5,
          offset: 0,
        })
      : null,
  );
  const candidates = useRead<PeoplePage>(
    candidateQuery
      ? apiPath(['finance', 'people'], {
          q: candidateQuery,
          type: 'candidates',
          limit: 5,
          offset: 0,
        })
      : null,
  );
  const profHits = [...(legislators.data?.rows ?? []), ...(candidates.data?.rows ?? [])].filter(
    (row) => row.kind === 'legislator' || row.kind === 'candidate',
  );
  const matchedProfile = lookUpDescription
    ? profHits.find((row) => row.id === profile.id && row.kind === profile.kind)
    : null;
  const profileLine = profile?.line || (matchedProfile ? rowNote(matchedProfile) : '');

  const missing = missingFields(state, version);
  const where = wherePlacement(state.type, state.bill, state.profile, state.position);
  const billChosen = !!state.bill;
  const versionHref = safeExternal(version?.source_url);

  function pickType(type: RequestType) {
    setTried(false);
    setProblem(null);
    setState((current) => ({
      ...current,
      type,
      ...(billNeed(type) === 'none' ? { bill: null, section: null, position: null } : {}),
      ...(type !== 'profile_video' ? { profile: null } : {}),
    }));
  }

  function clearBill() {
    setState((current) => ({
      ...current,
      bill: null,
      section: null,
      position: null,
    }));
    setBillQ('');
    requestAnimationFrame(() => billField.current?.focus());
  }

  function clearProfile() {
    set('profile', null);
    setProfQ('');
    requestAnimationFrame(() => profileField.current?.focus());
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setTried(true);
    if (!type || sending) return;
    // The browser names an empty required field; a bill or profile not yet
    // chosen from the search gets the focus instead.
    if (missing.includes('profile')) return profileField.current?.focus();
    if (missing.includes('bill') || missing.includes('version') || missing.includes('section'))
      return billField.current?.focus();
    if (missing.length) return;
    setSending(true);
    setProblem(null);
    const body = requestBody({ ...state, type }, version);
    const answer = original
      ? await writeJson<RequestDetail>(apiBaseUrl, accessToken, 'PUT', requestPath(original.id), {
          ...body,
          expected_revision: original.revision_number,
        })
      : await writeJson<RequestDetail>(apiBaseUrl, accessToken, 'POST', REQUESTS_PATH, body);
    setSending(false);
    if (!answer.ok) {
      setProblem(answer.detail || 'Not saved. Your entries are kept.');
      return;
    }
    clearReadCache();
    navigate(withFrom(hrefFor('policy-ad', { id: answer.data.id }), hrefFor('policy-ads')), {
      replace: true,
    });
  }

  const invalid = (field: string) => (tried && missing.includes(field) ? true : undefined);

  return (
    <main id="main" className="f-page f-record-page pa-page">
      <BackLink to={back.to} name={back.name} />
      <h1 id="ra-h" tabIndex={-1} className="pa-title">
        Request an ad
      </h1>
      <div className="ra-flow">
        <div role="radiogroup" aria-labelledby="ra-h" className="ra-options">
          {REQUEST_TYPES.map((type) => (
            <label key={type} className="ra-option" data-on={state.type === type || undefined}>
              <input
                type="radio"
                name="ra-option"
                checked={state.type === type}
                onChange={() => pickType(type)}
                disabled={!!original && original.request_type !== type}
              />
              <span>{optionLabel(type)}</span>
            </label>
          ))}
        </div>

        {type && (
          <form onSubmit={submit} className="ra-form">
            {type === 'profile_video' && (
              <section aria-labelledby="ra-prof-l" className="ra-card">
                <label id="ra-prof-l" className="ra-lab" htmlFor="ra-prof">
                  Candidate or legislator profile
                </label>
                <div className="ra-picker-field">
                  {state.profile ? (
                    <>
                      <textarea
                        id="ra-prof"
                        ref={lockedProfileField}
                        className="ra-in ra-profile-lock"
                        rows={1}
                        readOnly
                        data-locked
                        value={
                          isPhone || !profileLine
                            ? state.profile.name
                            : state.profile.name + ' · ' + profileLine
                        }
                        aria-describedby={isPhone && profileLine ? 'ra-prof-detail' : undefined}
                      />
                      <ClearSelection name="Clear profile" onClear={clearProfile} />
                    </>
                  ) : (
                    <input
                      id="ra-prof"
                      ref={profileField}
                      className="ra-in"
                      type="search"
                      placeholder="Search by name"
                      value={profQ}
                      onChange={(event) => setProfQ(event.target.value)}
                      autoComplete="off"
                      required
                      aria-invalid={invalid('profile')}
                    />
                  )}
                </div>
                {isPhone && profileLine && (
                  <p id="ra-prof-detail" className="ra-muted ra-profile-detail">
                    {profileLine}
                  </p>
                )}
                {!state.profile && profQ.trim() && profHits.length > 0 && (
                  <ul className="ra-hits">
                    {profHits.map((row) => (
                      <li key={row.kind + row.id}>
                        <button
                          type="button"
                          onClick={() => {
                            set('profile', {
                              kind: row.kind as 'legislator' | 'candidate',
                              id: row.id,
                              slug: row.slug,
                              name: row.name,
                              line: rowNote(row),
                            });
                            setProfQ('');
                            requestAnimationFrame(() => lockedProfileField.current?.focus());
                          }}
                        >
                          <span className="ra-strong">{row.name}</span>{' '}
                          <span className="ra-muted">{rowNote(row)}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            )}

            {need !== 'none' && (
              <section aria-labelledby="ra-bill-l" className="ra-card">
                <div>
                  <label id="ra-bill-l" className="ra-lab" htmlFor="ra-bill">
                    {billSearchLabel(type)}
                  </label>
                  <div className="ra-picker-field">
                    <input
                      id="ra-bill"
                      ref={billField}
                      className="ra-in"
                      type={state.bill ? 'text' : 'search'}
                      placeholder="Search by bill number or title"
                      readOnly={!!state.bill}
                      data-locked={state.bill ? true : undefined}
                      value={
                        state.bill
                          ? isPhone || !state.bill.title
                            ? state.bill.number
                            : state.bill.number + ' · ' + state.bill.title
                          : billQ
                      }
                      onChange={(event) => {
                        if (!state.bill) setBillQ(event.target.value);
                      }}
                      autoComplete="off"
                      required={need === 'required' && !state.bill}
                      aria-invalid={billUnavailable || billReadFailed || invalid('bill')}
                      aria-describedby={
                        billUnavailable || billReadFailed ? 'ra-bill-error' : undefined
                      }
                    />
                    {state.bill && <ClearSelection name="Clear bill" onClear={clearBill} />}
                  </div>
                  {!state.bill && billQ.trim() && (billHits.data?.length ?? 0) > 0 && (
                    <ul className="ra-hits">
                      {billHits.data!.map((row) => {
                        const number =
                          row.file_type && row.file_number != null
                            ? `${row.file_type.toUpperCase()} ${row.file_number}`
                            : row.id;
                        const title = row.ai_analysis?.short_title?.trim() || null;
                        return (
                          <li key={row.id}>
                            <button
                              type="button"
                              onClick={() => {
                                setState((current) => ({
                                  ...current,
                                  bill: { bill_key: row.id, number, title },
                                  section: null,
                                  position: null,
                                }));
                                setBillQ('');
                                requestAnimationFrame(() => billField.current?.focus());
                              }}
                            >
                              <span className="ra-strong f-num">{number}</span>{' '}
                              {title && <span className="ra-muted">{title}</span>}
                            </button>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </div>
                {state.bill && (
                  <>
                    <dl className="ra-facts">
                      {isPhone && state.bill.title && (
                        <div>
                          <dt>Bill</dt>
                          <dd>{state.bill.title}</dd>
                        </div>
                      )}
                      {citable.data?.jurisdiction && (
                        <div>
                          <dt>Jurisdiction</dt>
                          <dd>{citable.data.jurisdiction}</dd>
                        </div>
                      )}
                      {citable.data?.session && (
                        <div>
                          <dt>Session</dt>
                          <dd>{citable.data.session}</dd>
                        </div>
                      )}
                      {version && (
                        <div>
                          <dt>Bill version</dt>
                          <dd>
                            {versionHref ? (
                              <a
                                href={versionHref}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="ra-link"
                              >
                                <span>{versionLine(version)}</span>
                                <ExternalIcon />
                                <NewTab />
                              </a>
                            ) : (
                              versionLine(version)
                            )}
                          </dd>
                        </div>
                      )}
                    </dl>
                    {citable.loading && <LoadingRows />}
                    {sections.length > 0 && (
                      <div>
                        <label className="ra-lab" htmlFor="ra-sec">
                          Cited section
                        </label>
                        <select
                          id="ra-sec"
                          className="ra-in"
                          value={state.section ?? ''}
                          onChange={(event) => set('section', Number(event.target.value))}
                        >
                          {sections.map((section) => (
                            <option key={section.source_order} value={section.source_order}>
                              {sectionOption(section)}
                            </option>
                          ))}
                        </select>
                      </div>
                    )}
                    {billReadFailed && (
                      <div id="ra-bill-error">
                        <Refused onRetry={citable.retry} retrying={citable.pending}>
                          Couldn’t load this bill
                        </Refused>
                      </div>
                    )}
                    {billUnavailable && (
                      <p id="ra-bill-error" role="alert" className="ra-note">
                        {need === 'optional'
                          ? 'We don’t have sections for this bill yet. Clear the bill to continue or choose another.'
                          : 'We don’t have sections for this bill yet. Choose another bill or try again later.'}
                      </p>
                    )}
                    <fieldset className="ra-positions" aria-invalid={invalid('position')}>
                      <legend className="ra-lab">Position</legend>
                      <div>
                        {(['support', 'oppose'] as Position[]).map((position) => (
                          <label
                            key={position}
                            className="ra-option"
                            data-on={state.position === position || undefined}
                          >
                            <input
                              type="radio"
                              name="ra-pos"
                              required
                              checked={state.position === position}
                              onChange={() => set('position', position)}
                            />
                            {choiceWord(type, position)}
                          </label>
                        ))}
                      </div>
                    </fieldset>
                  </>
                )}
              </section>
            )}

            {where && (
              <section aria-labelledby="ra-where-h" className="ra-card ra-where-card">
                <h2 id="ra-where-h" className="ra-h2">
                  Where it will appear
                </h2>
                <p className="ra-where">
                  <a
                    href={where.href}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="ra-link"
                  >
                    <span>{where.line}</span>
                    <ExternalIcon />
                    <NewTab />
                  </a>
                </p>
                {where.placement && <p className="ra-where ra-muted">{where.placement}</p>}
              </section>
            )}

            <div className="ra-card">
              <label className="ra-lab" htmlFor="ra-msg">
                What do you want to say?
              </label>
              <textarea
                id="ra-msg"
                className="ra-in ra-text"
                required
                rows={8}
                maxLength={5000}
                value={state.message}
                onChange={(event) => set('message', event.target.value)}
                aria-invalid={invalid('message')}
              />
            </div>

            <div className="ra-card ra-two">
              {written ? (
                <>
                  <div>
                    <label className="ra-lab" htmlFor="ra-byname">
                      Name
                    </label>
                    <input
                      id="ra-byname"
                      className="ra-in"
                      type="text"
                      required
                      maxLength={200}
                      value={state.byName}
                      onChange={(event) => set('byName', event.target.value)}
                      aria-invalid={invalid('name')}
                    />
                  </div>
                  <div>
                    <label className="ra-lab" htmlFor="ra-byorg">
                      Organization (optional)
                    </label>
                    <input
                      id="ra-byorg"
                      className="ra-in"
                      type="text"
                      maxLength={300}
                      value={state.byOrg}
                      onChange={(event) => set('byOrg', event.target.value)}
                    />
                  </div>
                </>
              ) : (
                <>
                  <div>
                    <label className="ra-lab" htmlFor="ra-type">
                      Sponsor type
                    </label>
                    <select
                      id="ra-type"
                      className="ra-in"
                      required
                      value={state.sponsorType}
                      aria-invalid={invalid('sponsor')}
                      onChange={(event) => set('sponsorType', event.target.value)}
                    >
                      <option value="">Choose</option>
                      {SPONSOR_CHOICES.map((choice) => (
                        <option key={choice.value} value={choice.value}>
                          {choice.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="ra-lab" htmlFor="ra-paid">
                      Paid for by
                    </label>
                    <input
                      id="ra-paid"
                      className="ra-in"
                      type="text"
                      required
                      maxLength={300}
                      value={state.paidFor}
                      onChange={(event) => set('paidFor', event.target.value)}
                      aria-invalid={invalid('paid')}
                    />
                  </div>
                </>
              )}
            </div>

            <section className="ra-card ra-reach-row">
              <div
                role="group"
                aria-labelledby="ra-reach-h"
                aria-describedby="ra-reach-d"
                className="ra-reach"
              >
                <div>
                  <h2 id="ra-reach-h" className="ra-h2">
                    How we reach you
                  </h2>
                  <p id="ra-reach-d" className="ra-muted ra-reach-line">
                    Only Alethical sees these
                  </p>
                </div>
                <div>
                  <label className="ra-lab" htmlFor="ra-contact">
                    Email
                  </label>
                  <input
                    id="ra-contact"
                    className="ra-in"
                    type="email"
                    required
                    autoComplete="email"
                    maxLength={320}
                    value={state.email}
                    onChange={(event) => set('email', event.target.value)}
                    aria-invalid={invalid('email')}
                  />
                </div>
                <div>
                  <label className="ra-lab" htmlFor="ra-reach">
                    Another way to reach you (optional)
                  </label>
                  <textarea
                    id="ra-reach"
                    className="ra-in ra-text"
                    rows={8}
                    maxLength={1000}
                    value={state.other}
                    onChange={(event) => set('other', event.target.value)}
                  />
                </div>
              </div>
              <p id="ra-files-line" className="ra-files">
                {filesLine(type)}
              </p>
            </section>

            <div className="ra-end">
              <section aria-labelledby="ra-req-h" className="ra-requirements">
                <h2 id="ra-req-h" className="ra-h2">
                  {written ? 'Position requirements' : 'Ad requirements'}
                </h2>
                <ul className="ra-copy">
                  {requirements(type, billChosen).map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
                <p className="ra-copy">
                  {written
                    ? 'Alethical reviews the complete position before publication'
                    : 'Alethical will contact you about pricing and payment and review the complete ad before publication'}
                </p>
              </section>
              {problem && (
                <p role="alert" className="ra-problem">
                  {problem}
                </p>
              )}
              <div>
                <button
                  type="submit"
                  className="f-btn pa-btn ra-submit"
                  aria-disabled={sending || undefined}
                >
                  {original ? 'Resubmit request' : 'Submit request'}
                </button>
              </div>
            </div>
          </form>
        )}
      </div>
    </main>
  );
}
