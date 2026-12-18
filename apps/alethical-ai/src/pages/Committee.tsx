import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { BOARD_VIEWER_INDEX, boardRecordUrl } from '@alethical/shared/boardRecordLink';
import { campaignMoneyHistoryYears } from '@alethical/shared/campaignMoneyYears';
import {
  committeeEyebrow,
  isBallotQuestionFiler,
  registerKindFromEntityType,
  registrationNumberFromSlug,
} from '@alethical/shared/committeeMoneyShared';
import {
  committeeNoticesFromPayload,
  NOTICE_LIST_URL,
  NOTICES_SOURCE_LABEL,
  noticesCardDraws,
  type CommitteeNotice,
} from '@alethical/shared/committeeNotices';
import { PAYMENTS_LOAD_ERROR, REPORT_LOAD_ERROR } from '@alethical/shared/committeePaymentsPage';
import {
  OFFICIAL_TOTAL_RECORD_LIMIT,
  REPEATED_RECORD_LIMIT,
} from '@alethical/shared/moneyRecordTrust';
import { unlinkedStatementsFromPayload } from '@alethical/shared/disclosureStatementCopy';
import { centralDateLabel } from '@alethical/shared/moneyLanding';
import { formatDay, formatMoney } from '../ui/money';
import { PAYMENT_FILE_LABELS, paymentCopyLines } from '@alethical/shared/paymentCopyDates';

import { apiPath, useRead } from '../api/read';
import { cameByHistory, useLocation } from '../router';
import { returnTarget } from '../returnContext';
import { hrefFor, isBuilt, type RouteMatch } from '../routes';
import { useAddressState } from '../ui/addressState';
import { Dropdown, Empty, EvidencePanel, Refused, Tabs, type Evidence } from '../ui/controls';
import { BackLink, SourcesAndUpdates, WithArrow } from '../ui/parts';
import { ReportHistory, PaymentHistory, yearReset } from './committee/AllYears';
import { DocumentedCommittee } from './committee/DocumentedCommittee';
import { ProJobsFilingLink } from './roles/ChamberPrograms';
import { filingEndpoint, OriginalFilingRows } from './committee/OriginalFilingRows';
import { FilingMoneyFlow } from './committee/FilingMoneyFlow';
import { CommitteeOfficers, CommitteeTransfers } from './roles/OfficerRecords';
import { UnionFundConnection } from './roles/UnionFundConnection';
import { IndependentCard, RelatedCard } from './committee/Aside';
import { FollowControl } from '../following/FollowControl';
import { CommitteeAdvertising } from '../investigation/Advertising';
import { ApprovedPurchases } from '../investigation/ApprovedPurchases';
import { PcrRecords } from '../investigation/PcrRecords';
import { committeePersonName, MediaBuysCard } from './media/MediaBuysCard';
import { ScrollingTabs, Spinner } from './committee/bits';
import {
  AMOUNT_MISSING,
  contributionGroups,
  countsLine,
  expenditureGroups,
  isContribution,
  isSort,
  isTab,
  matchName,
  recordCount,
  SORTS,
  sortGroups,
  tableTotal,
  tabLabel,
  tabOfKind,
  TABS,
  type ContributionTab,
  type Group,
  type Row,
  type SortKey,
  type TabKey,
} from './committee/data';
import { YearBlocks } from './committee/Breakdowns';
import { Figures } from './committee/Figures';
import { AlertIcon, Notices, type NoticeTarget } from './committee/Notices';
import { PaymentTable } from './committee/PaymentTable';
import type {
  BlockState,
  CommitteeConfirmationAnswer,
  CommitteeFinance,
  IndependentPayment,
  MadePayment,
  PaymentPage,
  ReceivedPayment,
  ReportFigures,
} from './committee/types';
import { Unlinked } from './committee/Unlinked';
import { useYearPayments } from './committee/useYearPayments';
import './committee.css';

type OutgoingTab = Extract<TabKey, 'expenditures' | 'made'>;
type OutgoingCounts = {
  state: BlockState;
  tab_counts?: Partial<Record<OutgoingTab, number>>;
};

const BOARD = 'Minnesota Campaign Finance and Public Disclosure Board';
/** Names shown before "Show the other {n} names". */
const STEP = 25;

/** About these records: background moved unchanged from Sources and updates
 * (Round 35), 1 group in which every item has 2 sentences (eug-31). */
const ABOUT = [
  OFFICIAL_TOTAL_RECORD_LIMIT,
  'Each record names the committee that reported it. Committees report on different schedules, so the available records may not cover a full year.',
  REPEATED_RECORD_LIMIT,
];

/** The registration's own status beside its number (Rounds 30 to 32): a
 * retained filer the current register no longer lists, a terminated one, an
 * open one, or a status the register does not give us. */
export function registrationStatus(register: CommitteeFinance['register']): string | null {
  if (register.state !== 'reported') return 'Registration status not held';
  if (register.termination_date !== undefined && register.termination_date !== null) {
    const day = formatDay(register.termination_date);
    return day ? `Terminated ${day}` : 'Terminated';
  }
  if (register.retained) {
    const copied = formatDay(register.copied_on ?? null);
    return copied
      ? `No longer listed in the current register · Last listed in the register copied ${copied}`
      : 'No longer listed in the current register';
  }
  if (register.termination_date === undefined) return 'Registration status not held';
  const day = formatDay(register.registration_date ?? null);
  return day ? `Registered ${day}` : null;
}

/** A Sources and updates group punctuated as 1 group (eug-31): when any line has
 * 2 or more sentences, every line ends with a period. */
export function punctuated(lines: string[]): string[] {
  const long = lines.some((line) => (line.match(/[.!?](\s|$)/g) ?? []).length >= 2);
  return long ? lines.map((line) => (/[.!?]$/.test(line) ? line : `${line}.`)) : lines;
}

function chosenYear(raw: string, years: readonly number[]): number {
  const year = Number(raw);
  return Number.isInteger(year) && years.includes(year) ? year : years[0];
}

function evidenceFor(
  title: string,
  file: string,
  copiedAt: string | null,
  sourceHref: string,
): Evidence {
  return {
    title,
    authority: BOARD,
    rows: [
      { label: 'Saved source', value: file },
      ...(copiedAt
        ? [
            {
              label: 'Source version',
              value: `Copy of ${centralDateLabel(copiedAt)}`,
            },
          ]
        : []),
    ],
    quote: 'No saved source excerpt is held for this record',
    quoteLabel: 'SOURCE TEXT',
    checked: 'Not checked',
    sourceHref,
    sourceLabel: 'View source',
  };
}

/**
 * Committee (Committee drawing, build notes Rounds 19 to 21): one registered
 * committee's official report figures, its itemized contributions by kind and its
 * expenditures for a year, grouped by printed name, with disclosure statements,
 * large-contribution notices, independent expenditures and related records.
 * Keyed on the Board's registration number.
 */
export function Committee({ match }: { match: RouteMatch }) {
  const location = useLocation();
  const here = location.pathname + location.search;
  const back =
    returnTarget(location.search) ??
    (isBuilt('campaign-money')
      ? { to: hrefFor('campaign-money'), name: 'Campaign finance' }
      : null);
  const registration = registrationNumberFromSlug(match.params.id) ?? match.params.id;
  const id = encodeURIComponent(registration);
  const years = useMemo(() => campaignMoneyHistoryYears(), []);
  const [address, updateAddress] = useAddressState({
    year: String(years[0]),
    tab: 'individuals',
    name: '',
    q: '',
    sort: 'total',
    report: '',
    report_snapshot: '',
    release_id: '',
    record_number: '',
    ieOffset: '',
    ieRelease: '',
  });
  const setAddress = useCallback(
    (changes: Partial<typeof address>, options?: { replace?: boolean }) =>
      updateAddress({ release_id: '', record_number: '', ...changes }, options),
    [updateAddress],
  );
  const fundTab = registration === '30686' && address.tab === 'fund';
  const special = fundTab || ['pcr', 'advertising', 'approved', 'inkind'].includes(address.tab);
  const allYears = address.year === 'all';
  const singleMoneyYear = !special && !allYears;
  const requestedYear = Number(address.year);
  const year =
    special && Number.isInteger(requestedYear) && requestedYear >= 2004 && requestedYear <= years[0]
      ? requestedYear
      : chosenYear(address.year, years);
  // The name filter is `name` in every link into this page (Committee drawing);
  // older links carried `q`, which still opens the same filter.
  const nameFilter = address.name || address.q;
  const focusIndependent = address.tab === 'independent';
  const showFilingFlow =
    singleMoneyYear &&
    registration === '41047' &&
    (focusIndependent || address.tab === 'expenditures');
  const requestedTab: TabKey = isTab(address.tab) ? address.tab : 'individuals';
  const sort: SortKey = isSort(address.sort) ? address.sort : 'total';
  const isMade = requestedTab === 'made';
  const isExp = requestedTab === 'expenditures' || isMade;

  // --- Reads -------------------------------------------------------------------------
  const finance = useRead<CommitteeFinance>(
    apiPath(['committees', id, 'finance'], {
      year: Math.max(year, 2015),
      include_confirmation: 'false',
    }),
    { keepPrevious: true },
  );
  // Start the requested filing alongside the profile, before background tab counts
  // occupy all the read slots. Both views share this account’s pending request.
  useRead(
    showFilingFlow || (singleMoneyYear && registration === '41047' && address.tab === 'receipts')
      ? filingEndpoint
      : null,
    { sharePending: true },
  );
  const record =
    finance.data && finance.data.registration_number === registration ? finance.data : null;
  const current =
    singleMoneyYear && record && record.year === year && !finance.updating ? record : null;
  const reports = useRead<ReportFigures>(
    !singleMoneyYear ? null : apiPath(['finance', 'committees', id, 'report-figures'], { year }),
    { acceptData: (data) => data.state !== 'unavailable' },
  );
  const confirmation = useRead<CommitteeConfirmationAnswer>(
    special ? null : apiPath(['committees', id, 'confirmation']),
  );
  const notices = useRead<unknown>(
    !singleMoneyYear ? null : apiPath(['committees', id, 'notices'], { year }),
  );
  const unlinked = useRead<unknown>(
    !singleMoneyYear ? null : apiPath(['committees', id, 'disclosure-statements'], { year }),
    {
      keepPrevious: true,
    },
  );
  const received = useYearPayments<ReceivedPayment>(
    !singleMoneyYear
      ? null
      : apiPath(['committees', id, 'payments'], {
          direction: 'received',
          year,
          sort: 'date',
        }),
  );
  const made = useYearPayments<MadePayment>(
    singleMoneyYear && isExp
      ? apiPath(['finance', 'committees', id, 'payments'], {
          direction: 'made',
          year,
          sort: 'date',
        })
      : null,
  );
  const iePageSize = 250;
  const requestedOffset = Number(address.ieOffset);
  const ieOffset =
    address.ieRelease &&
    Number.isSafeInteger(requestedOffset) &&
    requestedOffset > 0 &&
    requestedOffset % iePageSize === 0
      ? requestedOffset
      : 0;
  const independent = useRead<PaymentPage<IndependentPayment>>(
    special
      ? null
      : apiPath(['committees', id, 'payments'], {
          direction: 'independent_by',
          year: allYears ? undefined : year,
          sort: 'date',
          limit: iePageSize,
          offset: ieOffset || undefined,
        }),
  );
  const iePage = independent.data;
  // This public read follows the latest copy. Never continue a page sequence
  // into a different release, where the ordering may have changed.
  const ieRestart =
    ieOffset > 0 &&
    (independent.failed ||
      independent.notFound ||
      (iePage &&
        (iePage.release_id !== address.ieRelease ||
          iePage.page.offset !== ieOffset ||
          iePage.state !== 'reported' ||
          !iePage.payments.length)));
  const pagingIndependent = useRef(false);
  const changeIndependentPage = (offset: number) => {
    pagingIndependent.current = true;
    updateAddress(
      {
        ieOffset: offset ? String(offset) : '',
        ieRelease: offset ? iePage?.release_id : '',
      },
      { replace: false },
    );
  };
  const independentEver = useRead<PaymentPage<IndependentPayment>>(
    !singleMoneyYear
      ? null
      : apiPath(['committees', id, 'payments'], {
          direction: 'independent_by',
          limit: 1,
        }),
  );
  // The summary counts every held row without downloading every outgoing payment
  // on a visit to an incoming tab. One group is the smallest allowed page.
  const outgoing = useRead<OutgoingCounts>(
    !singleMoneyYear
      ? null
      : apiPath(['finance', 'committees', id, 'payment-groups'], {
          direction: 'made',
          year,
          limit: 1,
        }),
  );

  // --- In-page state ------------------------------------------------------------------
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set());
  const [shown, setShown] = useState(STEP);
  const [noticeRow, setNoticeRow] = useState<string | null>(null);
  const [evidence, setEvidence] = useState<Evidence | null>(null);
  const closeEvidence = useCallback(() => setEvidence(null), []);
  useEffect(() => {
    setOpen(new Set());
    setShown(STEP);
    setNoticeRow(null);
  }, [registration, year]);

  const groups = useMemo(
    () =>
      received.data
        ? contributionGroups(
            received.data.payments,
            received.data.linkable,
            received.data.statements,
          )
        : null,
    [received.data],
  );
  const spent = useMemo(
    () => (made.data ? expenditureGroups(made.data.payments, made.data.linkable) : null),
    [made.data],
  );

  const gifts = useMemo(
    () => (made.data ? expenditureGroups(made.data.payments, made.data.linkable, 'made') : null),
    [made.data],
  );

  // The registration and filing year scope the received pages. A row number only
  // identifies a payment inside that release. An official donor match can be filed
  // as Individual, so open the filed tab without changing the contributor type.
  const params = useMemo(() => new URLSearchParams(location.search), [location.search]);
  const linked = params.has('record_number') || params.has('release_id');
  const target = useMemo(() => {
    if (
      !address.release_id ||
      address.release_id !== received.data?.releaseId ||
      address.tab !== 'lobbyists' ||
      params.get('year') !== String(year) ||
      ['release_id', 'record_number', 'year', 'tab'].some(
        (key) => params.getAll(key).length !== 1,
      ) ||
      !/^[1-9][0-9]*$/.test(address.record_number) ||
      !groups ||
      nameFilter
    )
      return null;
    const number = Number(address.record_number);
    for (const kind of ['lobbyists', 'individuals'] as const) {
      for (const group of groups[kind]) {
        const row = group.rows.find((item) => item.recordNumber === number);
        if (row) return { kind, group, row };
      }
    }
    return null;
  }, [
    address.release_id,
    address.record_number,
    address.tab,
    received.data,
    params,
    year,
    groups,
    nameFilter,
  ]);
  const tab = target?.kind ?? requestedTab;
  const linkedGroup = target?.group.key;
  useEffect(() => {
    if (linkedGroup) setOpen((previous) => new Set(previous).add(linkedGroup));
  }, [linkedGroup, address.record_number, address.release_id, year, registration]);
  const jumped = linked
    ? current && target && open.has(target.group.key)
      ? target.row.id
      : null
    : noticeRow;

  const list = isExp ? made : received;
  const tabGroups: Group[] | null = isMade
    ? gifts
    : isExp
      ? spent
      : (groups?.[tab as ContributionTab] ?? null);
  const matched = tabGroups ? matchName(tabGroups, nameFilter) : [];
  const sorted = sortGroups(matched, sort);
  const visible = sorted.slice(
    0,
    target ? Math.max(shown, sorted.indexOf(target.group) + 1) : shown,
  );
  const remaining = sorted.length - visible.length;

  // Focus the exact linked payment or matched notice below the sticky header.
  useEffect(() => {
    if (!jumped || (linked && cameByHistory())) return;
    const frame = window.requestAnimationFrame(() => {
      const element = document.getElementById(jumped);
      if (!element) return;
      window.scrollTo({
        top: element.getBoundingClientRect().top + window.scrollY - 96,
        behavior: linked ? 'auto' : 'smooth',
      });
      element.focus({ preventScroll: true });
    });
    return () => window.cancelAnimationFrame(frame);
  }, [jumped, tab, linked]);

  // An address with tab=independent opens the page at the Independent expenditures card.
  const independentShown = !!iePage || !!ieRestart;
  const focusedFilingAddress = useRef<string | null>(null);
  const committeeLoaded = !!record;
  useEffect(() => {
    if (
      (!focusIndependent && !pagingIndependent.current) ||
      !committeeLoaded ||
      cameByHistory() ||
      focusedFilingAddress.current === here ||
      ((!showFilingFlow || pagingIndependent.current) && !independentShown)
    )
      return;
    const element = document.getElementById(
      showFilingFlow && !pagingIndependent.current ? 'pro-jobs-filing-flow' : 'committee-ie',
    );
    if (!element) return;
    pagingIndependent.current = false;
    focusedFilingAddress.current = here;
    window.scrollTo({
      top: element.getBoundingClientRect().top + window.scrollY - 80,
    });
    element.focus({ preventScroll: true });
  }, [focusIndependent, independentShown, showFilingFlow, committeeLoaded, here]);

  const registerKind =
    record?.register.kind ?? registerKindFromEntityType(record?.entity_type ?? null);
  const sourceHref = allYears
    ? BOARD_VIEWER_INDEX
    : boardRecordUrl(registerKind, registration, year);

  const toggle = useCallback((key: string) => {
    setOpen((previous) => {
      const next = new Set(previous);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  }, []);

  const view = useCallback(
    (group: Group, row: Row) => {
      const copied = (isExp ? made.data?.fetchedAt : received.data?.fetchedAt) ?? null;
      const source = evidenceFor(
        `${group.name} · ${row.amount === null ? AMOUNT_MISSING : (formatMoney(row.amount) ?? AMOUNT_MISSING)}`,
        isExp ? PAYMENT_FILE_LABELS.expenditures : PAYMENT_FILE_LABELS.contributions,
        copied,
        sourceHref,
      );
      if (isMade) {
        source.rows.push({ label: 'Recipient type', value: row.kind });
        if (row.recipientTypeSource) {
          source.rows.push({
            label: 'Recipient type source',
            href: row.recipientTypeSource.source_url,
            value: `${row.recipientTypeSource.retained ? 'Retained registration' : 'Committee register'} copied ${centralDateLabel(row.recipientTypeSource.copied_at)}`,
          });
        }
      }
      setEvidence(source);
    },
    [isExp, isMade, made.data, received.data, sourceHref],
  );

  const parsedNotices = notices.data ? committeeNoticesFromPayload(notices.data) : null;
  const noticesUnreadable = notices.data !== null && parsedNotices === null;
  const targetFor = useCallback(
    (notice: CommitteeNotice): NoticeTarget | null => {
      const wanted = notice.matchedPayment?.recordNumber;
      if (wanted === undefined || !received.data || !groups) return null;
      const payment = received.data.payments.find(
        (item) => item.record_number === wanted && isContribution(item),
      );
      if (!payment) return null;
      const where = tabOfKind(payment.contributor_type);
      const group = groups[where].find((item) =>
        item.rows.some((row) => row.recordNumber === wanted),
      );
      const row = group?.rows.find((item) => item.recordNumber === wanted);
      if (!group || !row) return null;
      return {
        tabLabel: tabLabel(where),
        jump: () => {
          setAddress({ tab: where, name: '', q: '' });
          setShown(Number.POSITIVE_INFINITY);
          setOpen((previous) => new Set(previous).add(group.key));
          setNoticeRow(row.id);
        },
      };
    },
    [received.data, groups, setAddress],
  );

  const listed = unlinked.data ? unlinkedStatementsFromPayload(unlinked.data) : null;
  const listedHere =
    singleMoneyYear && listed && listed.registrationNumber === registration && listed.year === year
      ? listed
      : null;

  // --- Whole-page states ------------------------------------------------------------
  if (finance.notFound) {
    return (
      <main id="main" className="f-page f-record-page">
        <div className="f-content">
          {back && <BackLink to={back.to} name={back.name} />}
          <DocumentedCommittee registration={registration}>
            <section className="f-card cmt-gone">
              <h1 tabIndex={-1} className="cmt-gone-title">
                This record is no longer available
              </h1>
              <p>
                The registration this address pointed to is not in the current copy of the Board’s
                register. Earlier copies are kept; this page does not stand in for another record.
              </p>
            </section>
          </DocumentedCommittee>
        </div>
      </main>
    );
  }
  if (!record) {
    return (
      <main id="main" className="f-page f-record-page">
        <div className="f-content">
          {back && <BackLink to={back.to} name={back.name} />}
          {finance.failed ? (
            <div className="cmt-top-gap">
              <Refused onRetry={finance.retry} retrying={finance.pending}>
                Couldn’t load committee
              </Refused>
            </div>
          ) : (
            <div role="status" aria-busy="true" className="cmt-loading">
              <Spinner />
              Loading…
            </div>
          )}
        </div>
      </main>
    );
  }

  const name =
    (address.tab === 'pcr' ? record.pcr_account_name : null) ??
    record.register.name ??
    record.committee_name ??
    `Registration number ${registration}`;
  const kind = committeeEyebrow(registerKind, record.entity_sub_type);
  const ballot = isBallotQuestionFiler(record.entity_sub_type);

  const status = registrationStatus(record.register);
  const tabs = TABS.map(({ value, label }) => {
    // Badges count held payment rows, never a filed amount. An unavailable or
    // incomplete read does not establish that a tab is empty.
    let count: number | null = null;
    if (value === 'expenditures' || value === 'made') {
      const rows = value === 'made' ? gifts : spent;
      if (made.data) {
        if ((made.data.state === 'reported' || made.data.state === 'not_reported') && rows)
          count = recordCount(rows);
      } else if (
        (outgoing.data?.state === 'reported' || outgoing.data?.state === 'not_reported') &&
        outgoing.data.tab_counts &&
        typeof outgoing.data.tab_counts === 'object' &&
        !Array.isArray(outgoing.data.tab_counts)
      ) {
        const held = outgoing.data.tab_counts[value];
        if (held === undefined) count = 0;
        else if (typeof held === 'number' && Number.isSafeInteger(held) && held >= 0) count = held;
      }
    } else if (
      (received.data?.state === 'reported' || received.data?.state === 'not_reported') &&
      groups
    ) {
      count = recordCount(groups[value]);
    }
    return {
      value,
      label,
      count: count === null ? null : count.toLocaleString('en-US'),
    };
  });

  const label = tabLabel(tab);
  const listUnavailable = list.data?.state === 'unavailable';
  const emptyLine = `None held for ${year}`;
  const tabNote = isExp
    ? 'Minnesota makes a committee name a recipient only once payments to them pass $200 in total for the year. The listed payments may leave out smaller payments whose recipients are not named.'
    : `Itemized contributions list donor names and amounts; non-itemized contributions are reported as a combined total without names. Minnesota requires donors to be named when their total giving to this committee exceeds ${ballot ? '$500' : '$200'} in a year; committees may also name donors who give ${ballot ? '$500' : '$200'} or less.`;

  const showNotices =
    notices.loading ||
    notices.failed ||
    noticesUnreadable ||
    (parsedNotices !== null && noticesCardDraws(parsedNotices));
  const showUnlinked =
    (unlinked.failed && !unlinked.pending) ||
    (listedHere !== null && listedHere.statements.length > 0);

  // --- Sources and updates ------------------------------------------------------------
  // 1 group: the copy line has 2 sentences, so every line ends with a period
  // (Round 34).
  const copies = record.payment_copied_at;
  const textLines = [
    'Registered with the Minnesota Campaign Finance and Public Disclosure Board',
    ...paymentCopyLines(
      {
        contributions: copies?.contributions ?? null,
        expenditures: copies?.expenditures ?? null,
        independentExpenditures: copies?.independent_expenditures ?? null,
      },
      record.filings_copied_at ? centralDateLabel(record.filings_copied_at) : null,
    ),
  ];
  const groupHasPeriods = punctuated(textLines).some((line, index) => line !== textLines[index]);
  const end = groupHasPeriods ? '.' : '';
  const sourceItems: ReactNode[] = punctuated(textLines);
  if (parsedNotices && noticesCardDraws(parsedNotices)) {
    const day = formatDay(parsedNotices.copiedOn);
    sourceItems.push(
      <>
        <a
          href={NOTICE_LIST_URL}
          target="_blank"
          rel="noopener noreferrer"
          className="cmt-source-link"
        >
          {NOTICES_SOURCE_LABEL}
        </a>
        {day ? ` copied ${day}${end}` : end}
      </>,
    );
  }
  const statementDays = new Set<string>([
    ...(received.data?.statementsCopiedOn ?? []),
    ...(listedHere && listedHere.statements.length > 0 && listedHere.copiedOn
      ? [listedHere.copiedOn]
      : []),
  ]);
  const anyStatement =
    (received.data?.statements.length ?? 0) > 0 || (listedHere?.statements.length ?? 0) > 0;
  if (anyStatement) {
    const days = [...statementDays].map((day) => formatDay(day)).filter(Boolean);
    sourceItems.push(
      `Minnesota Campaign Finance Board committee report catalogues · Disclosure statements listed${
        days.length === 1 ? ` · copied ${days[0]}` : ''
      }${end}`,
    );
  }
  sourceItems.push(
    <a href={sourceHref} target="_blank" rel="noopener noreferrer" className="f-dest cmt-link-44">
      <span>
        <WithArrow>Official source website</WithArrow>
      </span>
      <span className="f-visually-hidden"> (opens in a new tab)</span>
    </a>,
  );

  const header = (
    <>
      {back && <BackLink to={back.to} name={back.name} />}
      <header className="cmt-header">
        <div className="cmt-eyebrow">
          {kind && <span className="cmt-kind">{kind}</span>}
          <span className="cmt-reg">Registration number {registration}</span>
          {status && <span className="cmt-reg-status">{status}</span>}
        </div>
        <h1 tabIndex={-1} className="f-page-title cmt-title">
          {name}
        </h1>
        <FollowControl
          role="committee"
          subjectKind="registration"
          registrationSubject={
            registerKind === 'party_unit'
              ? 'party unit'
              : registerKind === 'candidate_committee' ||
                  ['PC', 'IEC', 'BC'].includes(record.entity_sub_type ?? '')
                ? 'committee'
                : ['PF', 'IEF', 'BF'].includes(record.entity_sub_type ?? '')
                  ? 'fund'
                  : undefined
          }
          subjectKey={registration}
          label={name}
        />
      </header>
      <Tabs
        label="Account records"
        value={special ? address.tab : 'money'}
        onChange={(t) =>
          setAddress(
            { ...yearReset, tab: t === 'money' ? 'individuals' : t, name: '', q: '' },
            { replace: false },
          )
        }
        tabs={[
          { value: 'money', label: 'Campaign finance' },
          ...(registration === '30686' ? [{ value: 'fund', label: 'Connections' }] : []),
          ...(registerKind === 'candidate_committee' || registerKind === 'party_unit'
            ? [{ value: 'pcr', label: 'PCR history' }]
            : []),
          ...(registerKind === 'party_unit'
            ? [
                {
                  value: 'approved',
                  label: 'Approved spending for candidates',
                },
              ]
            : []),
          ...(registerKind === 'candidate_committee'
            ? [{ value: 'inkind', label: 'In-kind support received' }]
            : []),
          { value: 'advertising', label: 'Advertising' },
        ]}
      />
    </>
  );
  if (special)
    return (
      <main id="main" className="f-page f-record-page cmt-page">
        <div className="f-content">
          {header}
          {!fundTab && (
            <div className="acct-controls">
              <label>
                Year
                <select
                  value={allYears ? 'all' : year}
                  onChange={(e) =>
                    setAddress({ ...yearReset, year: e.target.value }, { replace: false })
                  }
                >
                  <option value="all">All years</option>
                  {Array.from({ length: years[0] - 2003 }, (_, i) => years[0] - i).map((y) => (
                    <option key={y}>{y}</option>
                  ))}
                </select>
              </label>
            </div>
          )}
          {fundTab && <UnionFundConnection on="fund" />}
          {address.tab === 'pcr' && (
            <PcrRecords tab="history" reg={registration} year={allYears ? undefined : year} />
          )}
          {address.tab === 'approved' && (
            <ApprovedPurchases
              payer={registration}
              year={allYears ? undefined : year}
              allYears={allYears}
            />
          )}
          {address.tab === 'inkind' && (
            <ApprovedPurchases
              candidate={registration}
              year={allYears ? undefined : year}
              allYears={allYears}
            />
          )}
          {address.tab === 'advertising' && (
            <CommitteeAdvertising
              registration={registration}
              year={allYears ? undefined : year}
              allYears={allYears}
            />
          )}
        </div>
      </main>
    );
  return (
    <main id="main" className="f-page f-record-page cmt-page">
      <div className="f-content">
        {header}
        {registration === '41047' && (
          <nav aria-label="September 2022 filing" className="f-chips">
            <button
              type="button"
              className="f-chip"
              aria-pressed={address.tab === 'receipts'}
              onClick={() => setAddress({ tab: 'receipts', name: '', q: '' })}
            >
              Receipts
            </button>
            <button
              type="button"
              className="f-chip"
              aria-pressed={focusIndependent}
              onClick={() => setAddress({ tab: 'independent', name: '', q: '' })}
            >
              Support &amp; opposition
            </button>
          </nav>
        )}
        {registration === '41047' && !showFilingFlow && address.tab !== 'receipts' && (
          <p className="f-scope">
            <ProJobsFilingLink here={here} />
          </p>
        )}
        {registration === '41047' && address.tab === 'receipts' && (
          <OriginalFilingRows view="receipts" here={here} />
        )}
        {showFilingFlow && <FilingMoneyFlow here={here} showExpenditure />}
        <CommitteeOfficers id={registration} year={allYears ? 'all' : year} />
        <div className="cmt-layout">
          <div className="cmt-main">
            <section aria-labelledby="cmt-money-h">
              <div className="cmt-money-head">
                <h2 id="cmt-money-h" className="f-section-title">
                  Campaign finance
                </h2>
                <div role="group" aria-label="Year" className="f-labeled-chips cmt-years">
                  <span className="f-labeled-chips-label" aria-hidden="true">
                    Year
                  </span>
                  <div className="f-chips">
                    {(['all', ...years] as const).map((value) => (
                      <button
                        key={value}
                        type="button"
                        aria-pressed={value === (allYears ? 'all' : year)}
                        className="f-chip"
                        onClick={() =>
                          value !== (allYears ? 'all' : year) &&
                          setAddress({ ...yearReset, year: String(value) }, { replace: false })
                        }
                      >
                        {value === 'all' ? 'All years' : value}
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              {allYears && (
                <>
                  <ReportHistory registration={registration} />
                  <PaymentHistory registration={registration} tab={requestedTab} />
                </>
              )}
              {singleMoneyYear && !current && finance.failed && (
                <div className="cmt-gap">
                  <Refused onRetry={finance.retry} retrying={finance.pending}>
                    {REPORT_LOAD_ERROR}
                  </Refused>
                </div>
              )}
              {singleMoneyYear && !current && !finance.failed && (
                <div role="status" aria-busy="true" className="cmt-loading">
                  <Spinner />
                  Loading…
                </div>
              )}

              {current && (
                <>
                  {linked && received.data && received.data.state !== 'unavailable' && !target && (
                    <p role="status" className="cmt-tab-note">
                      The linked payment could not be matched to this report. No payment is marked.
                    </p>
                  )}
                  {list.failed && list.data && (
                    <div role="alert" className="f-alert cmt-gap">
                      <AlertIcon />
                      <div>
                        We could not refresh these payments. This is a problem on our side. The last
                        complete payment list is still shown.{' '}
                        <button
                          type="button"
                          className="f-btn f-btn-secondary cmt-inline-retry"
                          aria-disabled={list.pending || undefined}
                          onClick={() => !list.pending && list.retry()}
                        >
                          Try again
                        </button>
                      </div>
                    </div>
                  )}
                  <Figures
                    read={reports}
                    year={year}
                    unavailableYear={!!address.report && requestedYear !== year}
                    report={address.report}
                    snapshot={address.report_snapshot}
                    onReport={(value) =>
                      updateAddress({
                        report: value,
                        report_snapshot: reports.data?.snapshot_id ?? '',
                      })
                    }
                    byKind={current.stated_by_kind}
                  />

                  <div className="cmt-tab-row">
                    <ScrollingTabs
                      scrollButtons
                      label="Contribution kinds and expenditures"
                      value={tab}
                      tabs={tabs}
                      onChange={(value) => {
                        setAddress({ tab: value, name: '', q: '' });
                        setShown(STEP);
                      }}
                    />
                  </div>

                  {isExp &&
                    current.source_notices
                      ?.filter((notice) => notice.dataset === 'expenditures')
                      .map((notice) => (
                        <p key={notice.key} className="cmt-tab-note">
                          {notice.text}
                        </p>
                      ))}

                  <div className="cmt-controls">
                    <label className="cmt-search">
                      <span className="f-visually-hidden">Search names in this tab</span>
                      <input
                        type="search"
                        className="f-field cmt-field"
                        value={nameFilter}
                        placeholder="Search names in this tab"
                        autoComplete="off"
                        onChange={(event) => {
                          setAddress({ ...(target && { tab }), name: event.target.value, q: '' });
                          setShown(STEP);
                        }}
                      />
                    </label>
                    <div className="cmt-sort">
                      <Dropdown
                        name="Sort names"
                        value={sort}
                        options={SORTS}
                        onChange={(value) => updateAddress({ sort: value })}
                      />
                    </div>
                  </div>

                  {list.loading && (
                    <div role="status" aria-busy="true" className="cmt-loading">
                      <Spinner />
                      Loading…
                    </div>
                  )}
                  {!list.loading && (listUnavailable || (list.failed && !list.data)) && (
                    <div className="cmt-gap">
                      <Refused onRetry={list.retry} retrying={list.pending}>
                        {PAYMENTS_LOAD_ERROR}
                      </Refused>
                    </div>
                  )}
                  {list.data && !listUnavailable && tabGroups && (
                    <>
                      {tabGroups.length === 0 && (
                        <div className="cmt-gap">
                          <Empty title={emptyLine} />
                        </div>
                      )}
                      {tabGroups.length > 0 && matched.length === 0 && (
                        <div className="cmt-gap">
                          <Empty title="No names in this tab match that" />
                        </div>
                      )}
                      {matched.length > 0 && (
                        <>
                          <div className="cmt-summary">
                            <span>{countsLine(matched)}</span>
                            <span>
                              {nameFilter.trim()
                                ? isMade
                                  ? 'Matching itemized contributions made'
                                  : isExp
                                    ? 'Matching itemized expenditures'
                                    : 'Matching itemized contributions'
                                : isMade
                                  ? 'Itemized contributions made'
                                  : isExp
                                    ? 'Total itemized expenditures'
                                    : 'Itemized contributions'}{' '}
                              <strong>{tableTotal(matched)}</strong>
                            </span>
                          </div>
                          <PaymentTable
                            label={
                              isMade
                                ? 'Contributions made'
                                : isExp
                                  ? 'Expenditures'
                                  : `Contributions, ${label}`
                            }
                            recipientTypes={isMade}
                            groups={visible}
                            open={open}
                            onToggle={toggle}
                            jumped={jumped}
                            here={here}
                            onView={view}
                            statementLevel={4}
                            year={year}
                            sort={sort}
                          />
                          {remaining > 0 && (
                            <div className="cmt-more">
                              <button
                                type="button"
                                className="f-btn f-btn-secondary"
                                onClick={() => setShown(Number.POSITIVE_INFINITY)}
                              >
                                {`Show the other ${remaining.toLocaleString('en-US')} ${
                                  isExp
                                    ? remaining === 1
                                      ? 'payee'
                                      : 'payees'
                                    : remaining === 1
                                      ? 'name'
                                      : 'names'
                                }`}
                              </button>
                            </div>
                          )}
                          {!isMade && <p className="cmt-tab-note">{tabNote}</p>}
                        </>
                      )}
                    </>
                  )}
                </>
              )}
            </section>

            {/* A year with no contribution records held shows neither card, as the
                empty-year drawing does. */}
            {current && current.money_in.state !== 'not_reported' && (
              <YearBlocks
                donorStates={current.donor_states}
                nameConnections={current.name_connections}
                candidate={registerKind === 'candidate_committee'}
                year={year}
                here={here}
              />
            )}

            {singleMoneyYear && showNotices && (
              <Notices
                notices={parsedNotices}
                loading={notices.loading}
                failed={notices.failed || noticesUnreadable}
                retrying={notices.pending}
                onRetry={notices.retry}
                targetFor={targetFor}
              />
            )}

            {singleMoneyYear && showUnlinked && (
              <Unlinked
                listed={listedHere}
                loading={false}
                failed={unlinked.failed}
                retrying={unlinked.pending}
                onRetry={unlinked.retry}
              />
            )}
          </div>

          <aside className="cmt-aside">
            {ieOffset > 0 && independent.loading && (
              <p className="cmt-small" role="status">
                Loading independent expenditures…
              </p>
            )}
            {ieRestart && (
              <section id="committee-ie" tabIndex={-1} className="f-card cmt-side">
                <h2 className="f-card-title">Independent expenditures</h2>
                <p role="status">This page is unavailable. Start again with the latest records.</p>
                <button
                  type="button"
                  className="f-btn f-btn-secondary"
                  onClick={() => changeIndependentPage(0)}
                >
                  First page
                </button>
              </section>
            )}
            {!ieRestart && iePage && iePage.state !== 'unavailable' && (
              <IndependentCard
                year={allYears ? 'all' : year}
                page={iePage}
                onPage={changeIndependentPage}
                everFiled={(independentEver.data?.page.total_payments ?? 0) > 0}
                onView={(payment) =>
                  setEvidence(
                    evidenceFor(
                      // "{payer} to {recipient}" (Design copy 22, Round 23); the
                      // amount stays in the row it opened from.
                      payment.vendor_name ? `${name} to ${payment.vendor_name}` : name,
                      PAYMENT_FILE_LABELS.independentExpenditures,
                      iePage.fetched_at,
                      allYears && payment.year
                        ? boardRecordUrl(registerKind, registration, payment.year)
                        : sourceHref,
                    ),
                  )
                }
              />
            )}
            <MediaBuysCard
              kind="committee"
              target={registration}
              name={name}
              searchName={committeePersonName(name)}
            />
            <RelatedCard confirmation={confirmation} here={here} />
          </aside>
        </div>
        <CommitteeTransfers id={registration} year={allYears ? 'all' : year} />
        <section aria-labelledby="cmt-about-h" className="cmt-about">
          <h2 id="cmt-about-h">About these records</h2>
          <ul>
            {ABOUT.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </section>
      </div>
      <SourcesAndUpdates groups={[{ source: BOARD, items: sourceItems }]} />
      <EvidencePanel evidence={evidence} onClose={closeEvidence} />
    </main>
  );
}
