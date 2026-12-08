import { FollowControl } from '../following/FollowControl';
import { ChamberPosition, ChamberPrograms } from './roles/ChamberPrograms';
import { MediaBuysCard } from './media/MediaBuysCard';
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react';
import { formatDay } from '../ui/money';
import { centralDateLabel } from '@alethical/shared/moneyLanding';

import { apiPath, useRead } from '../api/read';
import { Link, navigate, useLocation } from '../router';
import { returnTarget, withFrom } from '../returnContext';
import { hrefFor, isBuilt, type RouteMatch } from '../routes';
import { EvidencePanel, LoadingRows, Refused, type Evidence } from '../ui/controls';
import { BackLink, LoadingLine, SourcesAndUpdates } from '../ui/parts';
import {
  activeConfirmations,
  BOARD,
  confirmationsOf,
  EMPTY_SECTION,
  givingRows,
  loadCommittees,
  loadPrincipals,
  loadSpellings,
  lobbyingRow,
  paymentCopyItems,
  periodOf,
  receivedRows,
  relatedRow,
  rolesOf,
  SECTION_FAILED,
  spellings,
  UUID_PATTERN,
  type ProfileRow,
  type SpellingLoad,
} from './organization/data';
import type {
  GivenPayment,
  Identity,
  IdentityConfirmation,
  IdentitySummary,
  PaidPayment,
} from './organization/types';
import { splitPartSub, splitPartTarget } from './organization/split';
import { useLoad, type Load } from './organization/useLoad';
import './organization.css';

function NotFound() {
  return (
    <section className="org-gone">
      {/* 1 line for a removed record and an id that never existed, true for both
          (settled wording rows 8 and 25). */}
      <h1 tabIndex={-1} className="org-gone-title">
        No organization with this reference is in the current copy
      </h1>
      {isBuilt('recipients') && (
        <p>
          Open <Link to={hrefFor('recipients')}>Vendors and payees</Link> to search the held records
        </p>
      )}
    </section>
  );
}

function SplitPart({ part, from }: { part: IdentitySummary; from: string | null }) {
  const sub = splitPartSub(part);
  const target = splitPartTarget(part);
  const organization = part.kind === 'organization';
  const text = (
    <span className="org-split-text">
      <span className="org-split-name">{part.name}</span>
      {sub && <span className="org-split-sub f-num">{sub}</span>}
    </span>
  );
  return (
    <li>
      {organization && isBuilt('organization') ? (
        <Link
          to={withFrom(hrefFor('organization', { id: target }), from)}
          className="org-split-link"
        >
          {text}
        </Link>
      ) : (
        <div className="org-split-link org-split-static">{text}</div>
      )}
    </li>
  );
}

/** Rounds 38 and 39: a split record's old reference opens a choice of the parts it
 * became, with confirmed-record counts where available. */
function SplitChoice({ identity, from }: { identity: Identity; from: string | null }) {
  const parts = identity.split_into ?? [];
  return (
    <section aria-labelledby="org-split-h" className="org-split">
      <h1 id="org-split-h" tabIndex={-1} className="org-split-title">
        This record was split
      </h1>
      <p className="org-split-lead">
        Choose the organization you meant. Each keeps its own confirmed records, evidence and
        history.
      </p>
      <ul className="org-split-list">
        {parts.map((part) => (
          <SplitPart key={part.id} part={part} from={from} />
        ))}
      </ul>
    </section>
  );
}

function Row({
  row,
  onView,
  linkTitle,
}: {
  row: ProfileRow;
  onView: (evidence: Evidence) => void;
  linkTitle: boolean;
}) {
  return (
    <li className="org-row">
      <span className="org-row-text">
        {linkTitle && row.links[0]?.label === 'Open committee' ? (
          <Link to={row.links[0].href} className="org-row-title f-dest">
            {row.title}
          </Link>
        ) : (
          <span className="org-row-title">{row.title}</span>
        )}
        {row.note && <span className="org-row-note f-num">{row.note}</span>}
      </span>
      <span className="org-row-amount f-num" data-missing={row.missing || undefined}>
        {row.amount}
      </span>
      <span className="org-row-actions">
        {(linkTitle ? [] : row.links).map((link) => (
          <Link
            key={link.label}
            to={link.href}
            className="org-action"
            aria-label={`${link.label}, ${row.title}`}
          >
            {link.label}
          </Link>
        ))}
        {row.evidence && (
          <button
            type="button"
            className="org-action"
            aria-label={`View source, ${row.title}`}
            onClick={() => onView(row.evidence!)}
          >
            View source
          </button>
        )}
      </span>
    </li>
  );
}

interface SectionState {
  loading: boolean;
  failed: boolean;
  pending: boolean;
  retry: () => void;
}

const SETTLED: SectionState = { loading: false, failed: false, pending: false, retry: () => {} };

function stateOf<T>(load: Load<T>, needed: boolean): SectionState {
  return needed ? load : SETTLED;
}

export function ProfileMoneySection({
  id,
  title,
  period,
  rows,
  state,
  onView,
  linkTitle = false,
}: {
  linkTitle?: boolean;
  id: string;
  title: string;
  period: string | null;
  rows: ProfileRow[];
  state: SectionState;
  onView: (evidence: Evidence) => void;
}) {
  let body: ReactNode;
  if (state.loading) body = <LoadingRows />;
  else if (state.failed && rows.length === 0)
    body = (
      <Refused onRetry={state.retry} retrying={state.pending}>
        {SECTION_FAILED}
      </Refused>
    );
  else if (rows.length === 0) body = <div className="f-empty-box">{EMPTY_SECTION}</div>;
  else
    body = (
      <>
        {state.failed && (
          <Refused onRetry={state.retry} retrying={state.pending}>
            {SECTION_FAILED}
          </Refused>
        )}
        <ul className="org-rows">
          {rows.map((row) => (
            <Row key={row.key} row={row} onView={onView} linkTitle={linkTitle} />
          ))}
        </ul>
      </>
    );
  return (
    <section aria-labelledby={id} className="org-section">
      <div className="org-section-head">
        <h2 id={id} className="f-section-title">
          {title}
        </h2>
        {period && rows.length > 0 && !state.loading && (
          <span className="org-period f-num">{period}</span>
        )}
      </div>
      {body}
    </section>
  );
}

function keyOf(identity: Identity, items: IdentityConfirmation[], part: string): string | null {
  return items.length > 0
    ? `${part}|${identity.id}|${items.map((item) => item.id).join(',')}`
    : null;
}

function datesOf(loads: ReadonlyArray<SpellingLoad<GivenPayment | PaidPayment>> | null) {
  return (loads ?? []).flatMap((load) =>
    load.payments.map((payment) =>
      'received_on' in payment ? payment.received_on : payment.paid_on,
    ),
  );
}

function firstCopy<T extends GivenPayment | PaidPayment>(
  loads: ReadonlyArray<SpellingLoad<T>> | null,
  kinds: readonly string[],
): string | null | undefined {
  const used = (loads ?? []).filter(
    (load) => kinds.includes(load.kind) && load.payments.length > 0,
  );
  return used.length > 0 ? (used[0].fetchedAt ?? null) : undefined;
}

/** The confirmed organization: lobbying, its own giving, payments it received and
 * related committees, each read for exactly the records its confirmations cover. */
function Profile({
  identity,
  here,
  top,
}: {
  identity: Identity;
  here: string;
  /** The return link, when the page was reached with one. */
  top: ReactNode;
}) {
  const [evidence, setEvidence] = useState<Evidence | null>(null);
  const closeEvidence = useCallback(() => setEvidence(null), []);

  const giveConfirmations = useMemo(() => confirmationsOf(identity, 'donor_name'), [identity]);
  const recdConfirmations = useMemo(
    () => [
      ...confirmationsOf(identity, 'payee_name'),
      ...confirmationsOf(identity, 'independent_payee_name'),
    ],
    [identity],
  );
  const principals = useMemo(() => confirmationsOf(identity, 'principal'), [identity]);
  const committees = useMemo(() => confirmationsOf(identity, 'committee'), [identity]);

  const giving = useLoad(
    keyOf(identity, giveConfirmations, 'give'),
    loadSpellings<GivenPayment>(identity.id, spellings(identity, ['donor_name'] as const)),
  );
  const received = useLoad(
    keyOf(identity, recdConfirmations, 'recd'),
    loadSpellings<PaidPayment>(
      identity.id,
      spellings(identity, ['payee_name', 'independent_payee_name'] as const),
    ),
  );
  const lobbying = useLoad(
    keyOf(identity, principals, 'lob'),
    loadPrincipals([...new Set(principals.map((item) => item.record_key))]),
  );
  const related = useLoad(
    keyOf(identity, committees, 'rel'),
    loadCommittees([...new Set(committees.map((item) => item.record_key))]),
  );

  const giveRows = useMemo(
    () => (giving.data ? givingRows(giving.data, here) : []),
    [giving.data, here],
  );
  const recdRows = useMemo(
    () => (received.data ? receivedRows(received.data, here) : []),
    [received.data, here],
  );
  const lobRows = useMemo(
    () =>
      lobbying.data
        ? principals.map((item) =>
            lobbyingRow(
              item,
              lobbying.data!.find((held) => held.key === item.record_key)?.record ?? null,
              identity.name,
              here,
            ),
          )
        : [],
    [lobbying.data, principals, identity.name, here],
  );
  const relRows = useMemo(
    () =>
      related.data
        ? committees.map((item) =>
            relatedRow(
              item,
              related.data!.find((held) => held.key === item.record_key)?.record ?? null,
              here,
            ),
          )
        : [],
    [related.data, committees, here],
  );

  const lobbyCopied =
    lobbying.data?.find((held) => held.record?.copied_at)?.record?.copied_at ?? null;
  const registerCopied =
    related.data?.find((held) => held.record?.register?.copied_on)?.record?.register?.copied_on ??
    null;
  const givePeriod = periodOf(datesOf(giving.data));
  const recdPeriod = periodOf(datesOf(received.data));
  const roles = rolesOf(principals.length > 0, giveRows.length > 0, recdRows.length > 0);

  const copies: Parameters<typeof paymentCopyItems>[0] = {};
  const contributions = firstCopy(giving.data, ['donor_name']);
  const expenditures = firstCopy(received.data, ['payee_name']);
  const independent = firstCopy(received.data, ['independent_payee_name']);
  if (contributions !== undefined) copies.contributions = contributions;
  if (expenditures !== undefined) copies.expenditures = expenditures;
  if (independent !== undefined) copies.independentExpenditures = independent;
  const boardItems = [
    ...paymentCopyItems(copies),
    ...(lobbyCopied && lobRows.length > 0
      ? [`Lobbyist list and spending reports copied ${centralDateLabel(lobbyCopied)}`]
      : []),
    ...(registerCopied && formatDay(registerCopied)
      ? [`Committee registrations copied ${formatDay(registerCopied)}`]
      : []),
  ];
  const identifiers = [...new Set(principals.map((item) => item.record_key))];

  return (
    <>
      <div className="f-content">
        {top}
        <header className="org-header">
          <span className="org-kind">ORGANIZATION PROFILE</span>
          <h1 tabIndex={-1} className="f-page-title org-title">
            {identity.name}
          </h1>
          {roles.length > 0 && (
            <div role="list" aria-label="Roles" className="org-roles">
              {roles.map((role) => (
                <span key={role} role="listitem" className="org-role">
                  {role}
                </span>
              ))}
            </div>
          )}
        </header>
        {(giveConfirmations.length > 0 || committees.length > 0) && (
          <section aria-label="Follow giving">
            <h2>Giving</h2>
            <FollowControl
              role="donor"
              organization
              subjectKind="identity"
              subjectKey={identity.id}
              label={identity.name}
            />
          </section>
        )}
        {recdConfirmations.length > 0 && (
          <section aria-label="Follow vendor payments">
            <h2>Vendor payments</h2>
            <FollowControl
              role="vendor"
              subjectKind="identity"
              subjectKey={identity.id}
              label={identity.name}
            />
          </section>
        )}
        <div className="org-sections">
          {principals.some((p) => p.record_key === '444') && (
            <>
              <ChamberPrograms here={here} />
              <ChamberPosition here={here} />
            </>
          )}

          <ProfileMoneySection
            id="org-lobbying"
            title="Lobbying"
            period={lobbyCopied ? `Listed ${centralDateLabel(lobbyCopied)}` : null}
            rows={lobRows}
            state={stateOf(lobbying, principals.length > 0)}
            onView={setEvidence}
          />
          <ProfileMoneySection
            id="org-giving"
            title="Political giving"
            period={givePeriod ? `Period ${givePeriod}` : null}
            rows={giveRows}
            state={stateOf(giving, giveConfirmations.length > 0)}
            onView={setEvidence}
          />
          <ProfileMoneySection
            id="org-received"
            title="Payments received"
            period={recdPeriod ? `Period ${recdPeriod}` : null}
            rows={recdRows}
            state={stateOf(received, recdConfirmations.length > 0)}
            onView={setEvidence}
          />
          <ProfileMoneySection
            id="org-made"
            title="Payments made"
            period={null}
            rows={[]}
            state={SETTLED}
            onView={setEvidence}
          />
          <ProfileMoneySection
            id="org-related"
            title="Related committees and funds"
            period={null}
            rows={relRows}
            state={stateOf(related, committees.length > 0)}
            onView={setEvidence}
          />
          <MediaBuysCard kind="organization" target={identity.id} name={identity.name} />
        </div>
      </div>
      <SourcesAndUpdates>
        <dl>
          {boardItems.length > 0 && (
            <div className="f-sources-row">
              <dt>{BOARD}</dt>
              <dd>
                {boardItems.map((item) => (
                  <span key={item}>{item}</span>
                ))}
              </dd>
            </div>
          )}
        </dl>
        {identifiers.length > 0 && (
          <>
            <h3 className="org-ids-title">Official identifiers</h3>
            <ul className="org-ids">
              {identifiers.map((key) => (
                <li key={key} className="f-num">
                  <span className="org-id">
                    State entity ID{'\u00a0'}
                    {key}
                  </span>
                  {BOARD} · Minnesota
                </li>
              ))}
            </ul>
          </>
        )}
      </SourcesAndUpdates>
      <EvidencePanel evidence={evidence} onClose={closeEvidence} />
    </>
  );
}

/**
 * Organization profile (Organization drawing; decisions D23 and D24; build notes
 * Rounds 19 and 20): 1 confirmed organization, keyed on its identity id. A merged
 * record's reference opens the surviving record; a split one opens a correction
 * page listing the records it became.
 */
export function Organization({ match }: { match: RouteMatch }) {
  const location = useLocation();
  const here = location.pathname + location.search;
  const back = returnTarget(location.search) ?? {
    to: hrefFor('research-topic', { topic: 'vendors' }),
    name: 'Vendors',
  };
  const from = location.searchParams.get('from');
  const id = match.params.id;
  const valid = UUID_PATTERN.test(id);
  const read = useRead<Identity>(valid ? apiPath(['finance', 'identities', id]) : null);
  const identity = read.data;
  const organization = identity && identity.kind === 'organization' ? identity : null;
  const redirect =
    organization?.status === 'merged' &&
    organization.redirect_to &&
    organization.redirect_to !== organization.id &&
    isBuilt('organization')
      ? organization.redirect_to
      : null;

  useEffect(() => {
    if (redirect)
      navigate(withFrom(hrefFor('organization', { id: redirect }), from), { replace: true });
  }, [redirect, from]);

  // A merged record with no other surviving record to open is not available either.
  const deadMerge = organization?.status === 'merged' && redirect === null;
  const notFound =
    !valid || read.notFound || (identity !== null && organization === null) || deadMerge;
  let content: ReactNode = null;
  if (notFound) content = <NotFound />;
  else if (organization?.status === 'split')
    content = <SplitChoice identity={organization} from={from} />;
  else if (organization && organization.status !== 'merged') {
    return (
      <main id="main" className="f-page f-record-page">
        <Profile
          key={organization.id}
          identity={organization}
          here={here}
          top={<BackLink to={back.to} name={back.name} />}
        />
      </main>
    );
  } else if (read.failed)
    content = (
      <Refused onRetry={read.retry} retrying={read.pending}>
        Couldn’t load record
      </Refused>
    );
  else content = <LoadingLine>Loading…</LoadingLine>;

  return (
    <main id="main" className="f-page f-record-page">
      <div className="f-content">
        <BackLink to={back.to} name={back.name} />
        {content}
      </div>
    </main>
  );
}
