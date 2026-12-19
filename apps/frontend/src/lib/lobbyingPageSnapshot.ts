import {
  contributionRecordReview,
  CONTRIBUTION_PERIOD_LIMIT,
  REPEATED_RECORD_LIMIT,
  REGISTRATION_MATCH_LIMIT,
  NAME_REGISTRATION_DIFFERENCE,
  SMALL_CONTRIBUTION_LIMIT,
  FILE_COPY_MEANING,
  CONTRIBUTION_REPORTING_LABEL,
  CONTRIBUTION_REPORTING_URL,
} from './moneyRecordTrust';
import {
  givingLabel,
  spendingLabel,
  allSpendingLabel,
  recipientCount,
  committeeOffice,
  lobbyingCampaignFileDate,
  lobbyingDonationAmountLabel,
  lobbyingEligibleAmountLine,
  LOBBYING_DONATION_AMOUNT_NOTE,
  LOBBYING_DONATION_EXPLANATION_LABEL,
  LOBBYING_DONATION_SCOPE_NOTE,
  LOBBYING_DONATION_METHOD_NOTE,
} from './lobbyingDonationDirectory';
import type { PageSnapshot, SnapshotSection } from './pageSnapshot';
import {
  LOBBYING_DEFAULT_DONATION_SORT,
  lobbyingCoverageNotice,
  lobbyingRecordDonationYear,
  type LobbyingSummary,
  type LobbyingPrincipalsPage,
  type LobbyingLobbyistsPage,
  type LobbyingPrincipal,
  type LobbyingLobbyist,
} from './lobbyingTypes';
import {
  LOBBYING_DIRECTORY_COPY as directory,
  LOBBYING_SOURCE_URL,
  lobbyingShowingLine,
  lobbyingNoSpendingRows,
  lobbyingPrincipalCount,
  lobbyingLatestYear,
  lobbyingLobbyistDirectoryDate,
  lobbyingPrincipalDirectoryScope,
  lobbyingHeldYearsNote,
  lobbyistLaneCount,
  principalLaneCount,
} from './lobbyingDirectoryCopy';
import {
  lobbyingPrincipalCopy as principalCopy,
  lobbyingLobbyistCopy as lobbyistCopy,
  principalLobbyistsIntroduction,
  principalSpellingLines,
  recordCountLine,
  spendingRowsHaveMissingAmounts,
  PRINCIPAL_SOURCE_URL,
  LOBBYIST_SOURCE_URL,
  LOBBYIST_DONATIONS_UNAVAILABLE,
  LOBBYING_NO_SPENDING_PAGE,
  LOBBYING_RECORD_REVEAL_STEP,
  PRINCIPAL_LOBBYISTS_UNAVAILABLE,
  PRINCIPAL_SPENDING_UNAVAILABLE,
  LOBBYIST_PRINCIPALS_UNAVAILABLE,
  CAMPAIGN_CONTRIBUTION_SOURCE_LABEL,
  campaignContributionCopiedLine,
  lobbyingMissingSpendingPagesNote,
  visibleLobbyingDonationYears,
} from './lobbyingRecordCopy';
import { centralDateLabel } from './moneyLanding';
import { BACK_TO_MONEY_SECTION } from './moneySectionName';
import { committeeSlug, registerKindLabel } from './committeeMoneyShared';
import { formatDay, formatMoney } from './moneyFormat';
import { directoryTotalPages } from './directoryPagination';

const recordPath = (kind: 'principals' | 'lobbyists', name: string, id: string | number) =>
  `/money/lobbying/${kind}/${encodeURIComponent(committeeSlug(name, String(id)))}`;
const copied = (date: string | null) =>
  date ? `Lobbying records copied ${centralDateLabel(date)}` : '';
const amount = (value: string | null) => formatMoney(value) ?? 'Not reported';
const lobbyingReturnLink = { label: `Back to ${directory.title}`, href: '/money/lobbying' };
const base = (heading: string, subheading = ''): PageSnapshot => ({
  heading,
  subheading,
  bodyHeading: '',
  body: [],
  bodyIsList: false,
  facts: [],
  links: [lobbyingReturnLink],
});

export function lobbyingLandingSnapshot(data: LobbyingSummary): PageSnapshot {
  return {
    ...base(directory.title),
    links: [
      { label: directory.sourceLabel, href: LOBBYING_SOURCE_URL },
      { label: BACK_TO_MONEY_SECTION, href: '/money' },
    ],
    body: [directory.intro],
    records: [
      {
        label: directory.lobbyists.title,
        href: '/money/lobbying/lobbyists',
        detail: [directory.lobbyists.lane, lobbyistLaneCount(data.registered_lobbyists)]
          .filter(Boolean)
          .join(' · '),
      },
      {
        label: directory.principals.title,
        href: '/money/lobbying/principals',
        detail: [
          directory.principals.lane,
          principalLaneCount(data.principals_reporting, data.latest_reported_year),
        ]
          .filter(Boolean)
          .join(' · '),
      },
    ],
    sections: [
      {
        heading: directory.copiedLabel,
        body: [data.copied_at ? centralDateLabel(data.copied_at) : '', directory.copiedNote].filter(
          Boolean,
        ),
      },
      {
        heading: directory.coverageLabel,
        body: [
          directory.currentOnly,
          [directory.annual, lobbyingHeldYearsNote(data.first_year)].filter(Boolean).join(' '),
        ].filter((line): line is string => Boolean(line)),
        bodyIsList: true,
      },
    ],
  };
}

export function lobbyingDirectorySnapshot(
  data: LobbyingPrincipalsPage | LobbyingLobbyistsPage,
  kind: 'principals' | 'lobbyists',
  page: number,
  notice?: string | null,
): PageSnapshot {
  const rows = 'principals' in data ? data.principals : data.lobbyists;
  const total = data.total ?? 0;
  const donations = 'donations' in data ? data.donations : undefined;
  const period = 'principals' in data ? data.year : donations?.year;
  const defaultSort = kind === 'principals' ? 'name' : LOBBYING_DEFAULT_DONATION_SORT;
  const pages = directoryTotalPages(total, 50);
  const beyondLastPage = page > pages && !rows.length;
  const path = `/money/lobbying/${kind}` as const;
  const pagePath = (target: number) => {
    const params = new URLSearchParams();
    if (data.q) params.set('q', data.q);
    if (period) params.set('year', String(period));
    if (data.sort && data.sort !== defaultSort) params.set('sort', data.sort);
    if (target > 1) params.set('page', String(target));
    return params.size ? `${path}?${params}` : path;
  };
  return {
    ...base(directory[kind].title, directory.directoryLabel),
    body: [
      directory[kind].intro,
      notice,
      lobbyingCoverageNotice(
        kind,
        period,
        'principals' in data ? data.years : donations?.available_years,
      ),
      ...(kind === 'principals' ? [directory.principals.definition] : []),
      ...(kind === 'lobbyists'
        ? [lobbyingLobbyistDirectoryDate(data.copied_at, centralDateLabel)]
        : [
            lobbyingPrincipalDirectoryScope(
              'latest_reported_year' in data ? data.latest_reported_year : null,
              data.copied_at,
              centralDateLabel,
            ),
          ]),
      // The first response carries the card's own reading order: the count, what
      // the amounts are, the day that file was copied, then how many rows have one.
      lobbyingShowingLine(kind, page, rows.length, total),
      ...(kind === 'lobbyists'
        ? [
            LOBBYING_DONATION_AMOUNT_NOTE,
            donations?.copied_at
              ? lobbyingCampaignFileDate(centralDateLabel(donations.copied_at))
              : null,
            total > 0 && donations?.eligible_count != null
              ? lobbyingEligibleAmountLine(
                  donations.eligible_count,
                  total,
                  donations.year,
                  donations.partial_count,
                )
              : null,
          ]
        : []),
      ...(rows.length
        ? []
        : beyondLastPage
          ? [directory.emptyPage]
          : [directory[kind].empty, directory.noMatchWhy]),
    ].filter((line): line is string => Boolean(line)),
    sections: [
      {
        heading: '',
        items: rows.map((row) => {
          if ('registration_number' in row)
            return {
              label: row.name,
              detail: [
                lobbyingPrincipalCount(row.principal_count),
                lobbyingDonationAmountLabel(row, donations?.year ?? null),
                recipientCount(row.recipient_count),
              ]
                .filter(Boolean)
                .join(' · '),
              href:
                recordPath('lobbyists', row.name, row.registration_number) +
                (donations?.year ? `?year=${donations.year}` : ''),
            };
          return {
            label: row.name,
            detail: row.linkable
              ? [
                  lobbyingLatestYear(row.latest_reported_year),
                  spendingLabel(row, period, 'principals' in data ? (data.years?.length ?? 0) : 0),
                ]
                  .filter(Boolean)
                  .join(' · ') || undefined
              : lobbyingNoSpendingRows(
                  'latest_reported_year' in data ? data.latest_reported_year : null,
                ),
            ...(row.linkable
              ? {
                  href:
                    recordPath('principals', row.name, row.entity_id) +
                    (period ? `?year=${period}` : ''),
                }
              : {}),
          };
        }),
      },
      ...(kind === 'lobbyists'
        ? [
            {
              heading: LOBBYING_DONATION_EXPLANATION_LABEL,
              body: [
                LOBBYING_DONATION_SCOPE_NOTE,
                LOBBYING_DONATION_METHOD_NOTE,
                REGISTRATION_MATCH_LIMIT,
                NAME_REGISTRATION_DIFFERENCE,
                SMALL_CONTRIBUTION_LIMIT,
                FILE_COPY_MEANING,
                ...('donations' in data && data.donations?.copied_at
                  ? [lobbyingCampaignFileDate(centralDateLabel(data.donations.copied_at))]
                  : []),
              ],
            },
          ]
        : []),
    ],
    links: [
      ...('donations' in data && data.donations?.source_url
        ? [
            {
              label: 'View the Board’s campaign contribution file',
              href: data.donations.source_url,
            },
          ]
        : []),
      ...(beyondLastPage
        ? [{ label: directory.firstPage, href: pagePath(1) }]
        : page > 1
          ? [{ label: 'Previous', href: pagePath(page - 1) }]
          : []),
      ...(page < pages ? [{ label: 'Next', href: pagePath(page + 1) }] : []),
      lobbyingReturnLink,
    ],
  };
}

export function lobbyingPrincipalSnapshot(
  data: LobbyingPrincipal,
  selectedYear?: number,
): PageSnapshot {
  const allSpending = allSpendingLabel(data, selectedYear);
  const displayed = selectedYear
    ? data.spending.rows.filter((row) => row.year === selectedYear)
    : data.spending.rows;
  const rows = data.lobbyists.rows.slice(0, LOBBYING_RECORD_REVEAL_STEP);
  const spending: SnapshotSection = {
    heading: principalCopy.spendingHeading,
    blocks: [
      {
        kind: 'prose',
        lines: [principalCopy.spendingIntroduction, ...(allSpending ? [allSpending] : [])],
      },
      {
        kind: 'table',
        caption: principalCopy.spendingCaption,
        rowHeaders: true,
        columns: [
          'Year',
          'Total spent',
          'PUC',
          'General',
          'Legislative',
          'Administrative',
          'Metropolitan',
        ],
        rows: displayed.map((row) => [
          String(row.year ?? 'Not reported'),
          amount(row.total_spent),
          amount(row.puc_lobbying_amount),
          amount(row.general_lobbying_amount),
          amount(row.legislative_lobbying_amount),
          amount(row.administrative_lobbying_amount),
          amount(row.mgu_lobbying_amount),
        ]),
      },
      {
        kind: 'prose',
        lines: [
          principalCopy.kindsNote,
          [
            principalCopy.spendingValueNote,
            ...(spendingRowsHaveMissingAmounts(displayed)
              ? [principalCopy.spendingMissingValueNote]
              : []),
          ].join(' '),
          principalCopy.oldKindsNote,
        ],
      },
    ],
  };
  if (data.spending.state !== 'reported' || displayed.length === 0) {
    spending.blocks = [
      {
        kind: 'prose',
        lines: [
          principalCopy.spendingIntroduction,
          data.spending.state === 'unavailable'
            ? PRINCIPAL_SPENDING_UNAVAILABLE
            : selectedYear && data.spending.rows.length
              ? `No spending report for ${selectedYear} in this file.`
              : lobbyingNoSpendingRows(data.source_latest_year),
        ],
      },
    ];
  }
  return {
    ...base(
      data.name ?? `Entity ${data.entity_id}`,
      `Lobbying principal profile · Entity ID ${data.entity_id}`,
    ),
    profileLabel: true,
    body: [
      principalCopy.gloss,
      ...principalSpellingLines(data.lobbyists.rows),
      copied(data.copied_at),
    ].filter(Boolean),
    sections: [
      spending,
      {
        heading: principalCopy.lobbyistsHeading,
        body: [
          principalLobbyistsIntroduction(data.copied_at ? centralDateLabel(data.copied_at) : null),
          ...(data.lobbyists.state === 'reported' &&
          data.lobbyists.total != null &&
          data.lobbyists.total > 0
            ? [recordCountLine(data.lobbyists.total, rows.length, 'lobbyist', 'lobbyists')]
            : []),
          ...(data.lobbyists.state === 'unavailable'
            ? [PRINCIPAL_LOBBYISTS_UNAVAILABLE]
            : rows.length
              ? []
              : [principalCopy.noLobbyists]),
        ],
        items: rows.map((row) => ({
          label: row.name,
          href:
            recordPath('lobbyists', row.name, row.registration_number) +
            (lobbyingRecordDonationYear(selectedYear) ? '?year=' + selectedYear : ''),
        })),
      },
    ],
    links: [
      lobbyingReturnLink,
      { label: principalCopy.sourceLabel, href: PRINCIPAL_SOURCE_URL },
      { label: lobbyistCopy.sourceLabel, href: LOBBYIST_SOURCE_URL },
      { label: directory.principals.title, href: '/money/lobbying/principals' },
    ],
  };
}

export function lobbyingLobbyistSnapshot(
  data: LobbyingLobbyist,
  selectedYear?: number,
): PageSnapshot {
  const years = selectedYear
    ? data.contributions.years.filter((item) => item.year === selectedYear)
    : data.contributions.years;
  const paymentCount = selectedYear
    ? years.length
      ? years[0].payment_count
      : 0
    : data.contributions.payment_count;
  const rows = data.principals.rows.slice(0, LOBBYING_RECORD_REVEAL_STEP);
  const unresolved = years.some((item) => item.payment_count === null);
  const all =
    data.contributions.state === 'reported' || unresolved
      ? data.contributions.all_years
      : undefined;
  const visibleYears =
    all || unresolved
      ? years
      : data.contributions.state === 'reported'
        ? visibleLobbyingDonationYears(years, LOBBYING_RECORD_REVEAL_STEP)
        : [];
  const shownPayments = all
    ? 0
    : visibleYears.reduce(
        (n, year) =>
          n + year.committees.reduce((count, committee) => count + committee.payments.length, 0),
        0,
      );
  const donationDate = campaignContributionCopiedLine(
    data.contributions.copied_at,
    centralDateLabel,
  );
  const review = contributionRecordReview(data.registration_number, data.contributions.release_id);
  const donations: SnapshotSection[] = visibleYears.map((year) => ({
    heading: year.year != null ? `Filing year ${year.year}` : 'Filing year not reported',
    body:
      all || unresolved
        ? [[givingLabel(year), recipientCount(year.recipient_count)].filter(Boolean).join(' · ')]
        : [],
    blocks: year.committees.flatMap((committee) => [
      {
        kind: 'links' as const,
        items: [
          {
            label:
              committee.name ??
              (committee.registration_number
                ? `Registration ${committee.registration_number}`
                : 'Committee name not reported'),
            detail: [
              all ? givingLabel(committee) : null,
              committeeOffice(committee) ??
                registerKindLabel(committee.kind) ??
                committee.recipient_type,
              committee.registration_number
                ? `Registration ${committee.registration_number}`
                : null,
            ]
              .filter(Boolean)
              .join(' · '),
            ...(committee.linkable && committee.registration_number
              ? {
                  href: `/money/committees/${committeeSlug(committee.name ?? '', committee.registration_number)}${year.year ? `?year=${year.year}` : ''}`,
                }
              : {}),
          },
        ],
      },
      ...(all
        ? []
        : [
            {
              kind: 'bullets' as const,
              items: committee.payments.map((payment) =>
                [
                  formatDay(payment.received_on) ?? 'Date not reported',
                  payment.contributor_name && payment.contributor_name !== data.name
                    ? `Filed as ${payment.contributor_name}`
                    : null,
                  payment.identity_basis === 'official_report'
                    ? lobbyistCopy.reportIdentityNote
                    : null,
                  payment.in_kind === 'Yes'
                    ? ['DONATED GOODS OR SERVICES', payment.in_kind_description]
                        .filter(Boolean)
                        .join(' · ')
                    : null,
                  amount(payment.amount),
                ]
                  .filter(Boolean)
                  .join(' · '),
              ),
            },
          ]),
    ]),
  }));
  return {
    ...base(
      data.name ?? `Registration ${data.registration_number}`,
      `Lobbyist profile · Registration ${data.registration_number}`,
    ),
    profileLabel: true,
    body: [copied(data.copied_at)].filter(Boolean),
    sections: [
      {
        heading: lobbyistCopy.donationsHeading,
        body: [
          ...(all
            ? [
                ['All years', givingLabel(all), recipientCount(all.recipient_count)]
                  .filter(Boolean)
                  .join(' · '),
              ]
            : []),
          lobbyistCopy.donationsIntroduction,
          lobbyistCopy.filingYearNote,
          NAME_REGISTRATION_DIFFERENCE,
          ...(data.contributions.state === 'reported'
            ? [`Matched to registration number ${data.registration_number}`]
            : []),
          ...(review && data.contributions.state !== 'unavailable'
            ? [review.title, review.body]
            : []),
          ...(selectedYear ? [`Filing year: ${selectedYear}`] : []),
          ...(selectedYear && paymentCount === 0 && data.contributions.state !== 'unavailable'
            ? [
                `The state’s contribution file has no matching contribution records under this registration number for filing year ${selectedYear}. This does not mean no donation was made.`,
              ]
            : []),
          ...(donationDate ? [donationDate] : []),
          ...(!all &&
          data.contributions.state === 'reported' &&
          data.contributions.payment_count != null
            ? [
                recordCountLine(
                  paymentCount ?? 0,
                  shownPayments,
                  'contribution record',
                  'contribution records',
                ),
              ]
            : []),
          ...(data.contributions.state === 'not_reported'
            ? [lobbyistCopy.noDonations]
            : data.contributions.state === 'unavailable' && !unresolved
              ? [LOBBYIST_DONATIONS_UNAVAILABLE]
              : []),
        ],
      },
      ...donations,
      {
        heading: lobbyistCopy.principalsHeading,
        body: [
          lobbyistCopy.principalsIntroduction,
          ...(data.principals.state === 'reported' &&
          data.principals.total != null &&
          data.principals.total > 0
            ? [
                recordCountLine(data.principals.total, rows.length, 'client', 'clients'),
                ...(rows.some((row) => !row.linkable)
                  ? [lobbyingMissingSpendingPagesNote(data.latest_reported_year ?? null)]
                  : []),
              ]
            : []),
          ...(data.principals.state === 'unavailable' ? [LOBBYIST_PRINCIPALS_UNAVAILABLE] : []),
          ...(data.principals.state === 'reported' && data.principals.total === 0
            ? [lobbyistCopy.noPrincipals]
            : []),
          ...(data.state === 'not_registered_today'
            ? [`Registration ${data.registration_number} · not listed on the copy date`]
            : []),
        ],
        items: rows.map((row) => ({
          label: row.name,
          ...(row.linkable
            ? {
                href:
                  recordPath('principals', row.spending_name ?? row.name, row.entity_id) +
                  (selectedYear ? '?year=' + selectedYear : ''),
              }
            : { detail: LOBBYING_NO_SPENDING_PAGE }),
        })),
      },
      {
        heading: 'How these records are counted',
        body: [
          REGISTRATION_MATCH_LIMIT,
          SMALL_CONTRIBUTION_LIMIT,
          REPEATED_RECORD_LIMIT,
          CONTRIBUTION_PERIOD_LIMIT,
          FILE_COPY_MEANING,
        ],
      },
    ],
    links: [
      lobbyingReturnLink,
      ...(data.contributions.source_url
        ? [{ label: CAMPAIGN_CONTRIBUTION_SOURCE_LABEL, href: data.contributions.source_url }]
        : []),
      { label: CONTRIBUTION_REPORTING_LABEL, href: CONTRIBUTION_REPORTING_URL },
      { label: lobbyistCopy.sourceLabel, href: LOBBYIST_SOURCE_URL },
      { label: directory.lobbyists.title, href: '/money/lobbying/lobbyists' },
    ],
  };
}
