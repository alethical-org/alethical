// @vitest-environment jsdom
import React, { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, describe, expect, it, vi } from 'vitest';

import live from '../../../data/__tests__/fixtures/lobbying-live.json';
import { initializeWebHistory, pushWebHistory } from '../../../navigation/webHistory';
import type {
  LobbyingAssociation,
  LobbyingContributions,
  LobbyingPrincipalLobbyist,
  LobbyingSpendingRow,
} from '../../../lib/lobbyingTypes';
import {
  lobbyingRecordNumberFromSlug,
  principalSpellingLines,
  visibleLobbyingDonationYears,
} from '../../../lib/lobbyingRecordCopy';
import {
  LobbyistDonationsCard,
  LobbyistPrincipalsCard,
  PrincipalLobbyistsCard,
} from '../LobbyingRecordCards';
import { LobbyingSpendingTable } from '../LobbyingSpendingTable';

const responsive = vi.hoisted(() => ({ isMobile: false, isTablet: false, isDesktop: true }));
vi.mock('../../../hooks/useResponsive', () => ({ useResponsive: () => responsive }));
vi.mock('../LobbyingPageFrame', () => ({
  LobbyingCard: ({ label, title, children }: any) => (
    <article aria-label={label}>
      <h2>{title}</h2>
      {children}
    </article>
  ),
}));
vi.mock('react-native-svg', () => ({
  default: ({
    children,
    testID,
    ...props
  }: React.SVGProps<SVGSVGElement> & { testID?: string }) => (
    <svg data-testid={testID} {...props}>
      {children}
    </svg>
  ),
  Path: (props: React.SVGProps<SVGPathElement>) => <path {...props} />,
}));

let root: Root | null = null;
let mount: HTMLDivElement | null = null;
(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

afterEach(() => {
  if (root) act(() => root?.unmount());
  root = null;
  mount?.remove();
  mount = null;
  responsive.isMobile = false;
  responsive.isTablet = false;
  responsive.isDesktop = true;
});

function row(
  year: number,
  recordNumber: number,
  values: Partial<LobbyingSpendingRow> = {},
): LobbyingSpendingRow {
  return {
    year,
    record_number: recordNumber,
    total_spent: null,
    puc_lobbying_amount: null,
    general_lobbying_amount: null,
    legislative_lobbying_amount: null,
    administrative_lobbying_amount: null,
    mgu_lobbying_amount: null,
    ...values,
  };
}

function staticPage(content: React.ReactNode): HTMLDivElement {
  const page = document.createElement('div');
  page.innerHTML = renderToStaticMarkup(content);
  return page;
}

function mountPage(content: React.ReactNode): HTMLDivElement {
  mount = document.createElement('div');
  document.body.appendChild(mount);
  root = createRoot(mount);
  act(() => root!.render(content));
  return mount;
}

function clickButton(container: HTMLElement, label: string) {
  const button = [...container.querySelectorAll<HTMLElement>('[role="button"]')].find(
    (candidate) => candidate.textContent === label,
  );
  expect(button).toBeDefined();
  act(() => button!.dispatchEvent(new MouseEvent('click', { bubbles: true })));
}

describe('lobbying spending table', () => {
  const rows = [
    row(2024, 1, {
      total_spent: '100.0000',
      puc_lobbying_amount: '0.0000',
      general_lobbying_amount: '100.0000',
    }),
    row(2023, 2, {
      total_spent: '75.0000',
      puc_lobbying_amount: '25.0000',
      general_lobbying_amount: '50.0000',
      legislative_lobbying_amount: '0.0000',
    }),
    row(2022, 3, {
      total_spent: '40.0000',
      puc_lobbying_amount: '10.0000',
      general_lobbying_amount: '30.0000',
    }),
    row(2021, 4),
  ];

  it('keeps all 5 spending kinds visible and distinguishes missing amounts from filed zero', () => {
    const page = staticPage(<LobbyingSpendingTable rows={rows} />);
    const table = page.querySelector('[role="table"]')!;
    expect(table.getAttribute('aria-label')).toBe('Reported lobbying spending by year');
    expect(
      [...table.querySelectorAll('[role="columnheader"]')].map((cell) => cell.textContent),
    ).toEqual([
      'Year',
      'Total spent',
      'PUC',
      'General',
      'Legislative',
      'Administrative',
      'Metropolitan',
    ]);
    const bodyRows = [...table.querySelectorAll('[role="row"]')].slice(1);
    expect(bodyRows[0].textContent).toContain('2024$100$0$100Not reportedNot reportedNot reported');
    expect(bodyRows[1].textContent).toContain('2023$75$25$50$0Not reportedNot reported');
    expect(bodyRows[2].textContent).toContain('2022$40$10$30Not reportedNot reportedNot reported');
    expect(bodyRows[3].textContent).toBe(
      '2021Not reportedNot reportedNot reportedNot reportedNot reportedNot reported',
    );
    expect(page.textContent).toContain('“Not reported” means the file leaves the value blank.');
  });

  it('uses labeled year blocks below 1100 pixels and puts the glossary first', () => {
    responsive.isMobile = true;
    responsive.isDesktop = false;
    const page = staticPage(<LobbyingSpendingTable rows={rows} />);
    const blocks = [...page.querySelectorAll('section')];
    expect(blocks).toHaveLength(4);
    expect(blocks[0].textContent).toContain(
      '2024Reported spending$100PUC$0General$100LegislativeNot reportedAdministrativeNot reportedMetropolitanNot reported',
    );
    const notes = [...page.querySelectorAll('p')].map((node) => node.textContent);
    expect(notes[0]).toMatch(/^PUC means Public Utilities Commission/);
    expect(notes[1]).toContain('Reported amounts may be rounded.');
    expect(notes[2]).toMatch(/^Before 2024/);

    responsive.isMobile = false;
    responsive.isTablet = true;
    const tablet = staticPage(<LobbyingSpendingTable rows={rows} />);
    expect(tablet.querySelectorAll('section')).toHaveLength(4);
  });
});

describe('lobbying record lists', () => {
  it('dates and sources the principal lobbyist list, with arrows attached to names', () => {
    const rows: LobbyingPrincipalLobbyist[] = [
      {
        registration_number: '141',
        name: 'Anderson, Chas',
        formatted_name: 'Chas Anderson',
        principal_name_as_listed: 'Pangea World Theater',
        principal_name_differs: false,
      },
    ];
    const page = staticPage(
      <PrincipalLobbyistsCard
        state="reported"
        total={1}
        rows={rows}
        copiedDate="Sep 13, 2026"
        linkYear="2024"
        onOpenLobbyist={() => undefined}
      />,
    );
    expect(page.textContent).toContain(
      'The lobbyist list shows who was registered for this principal in records copied Sep 13, 2026.',
    );
    expect(
      page.querySelector(
        'a[href="https://cfb.mn.gov/reports-and-data/viewers/lobbying/lobbyists/"]',
      ),
    ).not.toBeNull();
    const row = page.querySelector('[role="listitem"] > a')!;
    expect(row.getAttribute('href')).toContain('?year=2024');
    expect(row.textContent).toContain('Anderson, Chas');
    expect(row.querySelector('svg')).not.toBeNull();
  });

  it('starts with 5 clients and reveals every remaining client in groups of 5', () => {
    const rows = live.long_list.principals.rows as LobbyingAssociation[];
    const total = live.long_list.principals.total;
    const linkCount = (limit: number) => rows.slice(0, limit).filter((row) => row.linkable).length;
    const page = mountPage(
      <LobbyistPrincipalsCard
        state="reported"
        registrationNumber={live.long_list.registration_number}
        total={total}
        rows={rows}
        linkYear="2024"
        latestYear={2025}
        onOpenPrincipal={() => undefined}
      />,
    );
    expect(
      [...page.querySelectorAll('h2, [role="heading"]')].map((node) => node.textContent),
    ).toContain('Organizations represented');
    expect(page.querySelector('[role="listitem"] > a')?.getAttribute('href')).toContain(
      '?year=2024',
    );
    expect(page.textContent).toContain('86 clients · showing 5');
    const explanation = [...page.querySelectorAll<HTMLElement>('*')].find(
      (node) =>
        node.textContent ===
        'The lobbyist list shows which organizations this lobbyist represented on the copy date. It does not show past clients.',
    )!;
    expect(getComputedStyle(explanation).maxWidth).not.toBe('820px');
    expect(
      page.querySelector(
        'a[href="https://cfb.mn.gov/reports-and-data/viewers/lobbying/lobbyists/"]',
      ),
    ).not.toBeNull();
    expect(page.querySelectorAll('[role="listitem"]')).toHaveLength(5);
    expect(page.querySelectorAll('[role="listitem"] > a[href]')).toHaveLength(linkCount(5));
    expect(page.querySelector('[role="listitem"] > a')?.getAttribute('role')).toBe('link');
    const reveal = [...page.querySelectorAll('[role="button"]')].find(
      (button) => button.textContent === 'Show 5 more clients',
    )!;
    expect(reveal.querySelector('[data-testid="link-arrow"]')).toBeNull();
    expect(reveal.querySelector('svg')?.getAttribute('width')).toBe('14');
    expect(reveal.querySelector('path')?.getAttribute('d')).toBe('M5 12 H19 M14 7 L19 12 L14 17');
    expect(reveal.querySelector('path')?.getAttribute('stroke')).toBe('#11150f');
    clickButton(page, 'Show 5 more clients');
    expect(page.textContent).toContain('86 clients · showing 10');
    expect(page.querySelectorAll('[role="listitem"]')).toHaveLength(10);
    expect(page.querySelectorAll('[role="listitem"] > a[href]')).toHaveLength(linkCount(10));
    for (let shown = 15; shown <= 85; shown += 5) clickButton(page, 'Show 5 more clients');
    clickButton(page, 'Show 1 more client');
    expect(page.textContent).toContain('86 clients');
    expect(page.textContent).not.toContain('showing 86');
    expect(page.querySelectorAll('[role="listitem"]')).toHaveLength(86);
    expect(page.querySelectorAll('[role="listitem"] > a[href]')).toHaveLength(linkCount(86));
    expect(page.textContent).not.toContain('Show 1 more client');
  });

  it('keeps a list-only principal plain and states the source year', () => {
    const page = staticPage(
      <LobbyistPrincipalsCard
        state="reported"
        registrationNumber="141"
        total={1}
        rows={[
          {
            entity_id: 8887,
            name: 'AMP Robotics',
            spending_name: null,
            position: 1,
            linkable: false,
            state: 'no_spending_rows',
          },
        ]}
        latestYear={2025}
        onOpenPrincipal={() => undefined}
      />,
    );
    expect(page.querySelector('[role="listitem"]')?.querySelector('a')).toBeNull();
    expect(page.textContent).toContain(
      "Some organizations have no spending page because the Board's spending file has no rows for them through 2025.",
    );
    expect(page.textContent).toContain('No spending page available');
  });
});

describe('lobbyist donations', () => {
  const contributions = live.kozak.contributions as LobbyingContributions;

  it('restores open payments on Back but starts a fresh visit collapsed', async () => {
    const path = '/money/lobbying/lobbyists/kozak-andrew-141?year=2025';
    initializeWebHistory();
    pushWebHistory(path);
    const card = (
      <LobbyistDonationsCard
        contributions={contributions}
        registrationNumber="141"
        selectedYear={2025}
        registeredName={live.kozak.name}
        copiedDate={null}
        onOpenCommittee={() => undefined}
      />
    );
    const page = mountPage(card);
    const button = () => page.querySelector<HTMLElement>('[role="listitem"] [aria-expanded]')!;
    act(() => button().click());
    expect(button().getAttribute('aria-expanded')).toBe('true');
    const next = page.querySelector<HTMLAnchorElement>('[role="listitem"] a')!;
    pushWebHistory(next.getAttribute('href')!);
    act(() => root!.render(null));
    const popped = new Promise<void>((resolve) =>
      window.addEventListener('popstate', () => resolve(), { once: true }),
    );
    window.history.back();
    await popped;
    act(() => root!.render(card));
    expect(button().getAttribute('aria-expanded')).toBe('true');
    act(() => root!.render(null));
    pushWebHistory(path);
    act(() => root!.render(card));
    expect(button().getAttribute('aria-expanded')).toBe('false');
  });

  it('lists all recipients for the linked year and resets payment disclosures when the year changes', () => {
    const onYear = vi.fn();
    const render = (selectedYear?: number) => (
      <LobbyistDonationsCard
        contributions={contributions}
        registeredName={live.kozak.name}
        copiedDate="Campaign contribution file copied Sep 1, 2026"
        selectedYear={selectedYear}
        onYearChange={onYear}
        onOpenCommittee={() => undefined}
      />
    );
    const page = mountPage(render(2024));
    const year2024 = contributions.years.find((item) => item.year === 2024)!;
    expect(page.querySelectorAll('[role="listitem"]')).toHaveLength(year2024.committees.length);
    const details = () => page.querySelector<HTMLElement>('[role="listitem"] [aria-expanded]')!;
    expect(details().getAttribute('aria-expanded')).toBe('false');
    act(() => details().click());
    expect(details().getAttribute('aria-expanded')).toBe('true');
    act(() => root!.render(render(2023)));
    expect(details().getAttribute('aria-expanded')).toBe('false');
    expect(page.querySelector('[aria-pressed="true"]')?.textContent).toBe('2023');
    clickButton(page, 'All years');
    expect(onYear).toHaveBeenCalledWith('');
    act(() =>
      root!.render(
        <LobbyistDonationsCard
          contributions={{
            ...contributions,
            years: contributions.years.filter((item) => item.year !== 2015),
          }}
          selectedYear={2015}
          registeredName={live.kozak.name}
          copiedDate={null}
          onOpenCommittee={() => undefined}
        />,
      ),
    );
    expect(page.textContent).toContain(
      'for filing year 2015. This does not mean no donation was made.',
    );
    expect(page.textContent).not.toContain('$0');
  });

  it.each(['reported', 'unavailable'] as const)(
    'keeps unresolved-only years visible in a %s profile',
    (state) => {
      const page = mountPage(
        <LobbyistDonationsCard
          contributions={{
            ...contributions,
            state,
            payment_count: state === 'reported' ? 2 : null,
            years: [
              {
                year: 2025,
                contribution_status: 'unavailable',
                recipient_count: null,
                committee_count: null,
                payment_count: null,
                committees: [],
              },
            ],
          }}
          selectedYear={2025}
          registeredName={live.kozak.name}
          copiedDate={null}
          onOpenCommittee={() => undefined}
        />,
      );
      expect(page.textContent).toContain('Filing year 2025');
      expect(page.textContent).toContain('Amount unavailable');
      expect(page.textContent).not.toContain('no matching contribution records');
      expect(page.textContent).not.toContain('$0');
    },
  );

  it('keeps all 3 payments, the different filed name and the campaign-file date', () => {
    const year = contributions.years.find((candidate) => candidate.year === 2025)!;
    const abeler = year.committees.find((committee) => committee.registration_number === '17868')!;
    expect(abeler.payments.map((payment) => payment.amount)).toEqual([
      '200.0000',
      '100.0000',
      '100.0000',
    ]);
    const page = mountPage(
      <LobbyistDonationsCard
        contributions={{
          ...contributions,
          all_years: { contributions: null, partial_contributions: '100000', recipient_count: 40 },
          years: contributions.years.map((y) =>
            y === year
              ? {
                  ...year,
                  committees: year.committees.map((c) =>
                    c === abeler ? { ...c, contributions: '400' } : c,
                  ),
                }
              : y,
          ),
        }}
        registeredName={live.kozak.name}
        copiedDate="Campaign contribution file copied Sep 1, 2026"
        onOpenCommittee={() => undefined}
      />,
    );
    expect(page.textContent).toContain('$100,000 · Partial');
    expect(page.textContent).toContain('Campaign contribution file copied Sep 1, 2026');
    expect(page.textContent).toContain("View the Board's campaign contribution file");
    const abelerLink = page.querySelector(
      'a[href="/money/committees/abeler-jim-senate-committee-17868?year=2025"]',
    );
    expect(abelerLink).not.toBeNull();
    const source = [...page.querySelectorAll('a')].find((link) =>
      link.textContent?.includes("View the Board's campaign contribution file"),
    );
    for (const link of [abelerLink!, source!]) {
      expect(getComputedStyle(link).maxWidth).toBe('100%');
      expect(link.querySelector('[data-testid="link-arrow"]')).not.toBeNull();
    }
    const abelerBlock = abelerLink!.closest('[role="listitem"]')!;
    expect(abelerBlock.textContent).toContain('$400');
    expect(abelerBlock.textContent).not.toContain('$200');
    act(() => abelerBlock.querySelector<HTMLElement>('[aria-expanded]')!.click());
    act(() => page.querySelector<HTMLElement>('[role="listitem"] [aria-expanded]')!.click());
    expect(page.textContent).toContain('Filed as Kozak, Andrew V');
    expect(abelerBlock.textContent?.match(/\$100/g)).toHaveLength(2);
    expect(abelerBlock.textContent?.match(/\$200/g)).toHaveLength(1);
    expect(abelerBlock.textContent?.match(/\$400/g)).toHaveLength(1);
  });

  it('truncates payment rows without merging duplicates or breaking their groups', () => {
    const countPayments = (years: LobbyingContributions['years']) =>
      years.flatMap((year) => year.committees.flatMap((committee) => committee.payments)).length;
    const first = visibleLobbyingDonationYears(contributions.years, 30);
    const second = visibleLobbyingDonationYears(contributions.years, 60);
    expect(countPayments(first)).toBe(30);
    expect(countPayments(second)).toBe(60);
    expect(first[0].year).toBe(2026);
    const abeler = first
      .find((year) => year.year === 2025)!
      .committees.find((committee) => committee.registration_number === '17868')!;
    expect(abeler.payments.map((payment) => payment.record_number)).toEqual([
      367605, 454675, 353526,
    ]);
  });

  it('marks donated goods only when the filed value is Yes', () => {
    const payment = contributions.years[0].committees[0].payments[0];
    const edgeCases: LobbyingContributions = {
      ...contributions,
      payment_count: 4,
      committee_count: 1,
      years: [
        {
          year: 2025,
          payment_count: 4,
          committee_count: 1,
          committees: [
            {
              ...contributions.years[0].committees[0],
              payment_count: 4,
              payments: [
                { ...payment, record_number: 1, in_kind: 'Yes', in_kind_description: 'Goods' },
                { ...payment, record_number: 2, in_kind: 'No', in_kind_description: null },
                { ...payment, record_number: 3, in_kind: null, in_kind_description: null },
                {
                  ...payment,
                  record_number: 4,
                  in_kind: 'Unknown',
                  in_kind_description: 'Unknown value',
                },
              ],
            },
          ],
        },
      ],
    };
    const page = mountPage(
      <LobbyistDonationsCard
        contributions={edgeCases}
        registeredName={live.kozak.name}
        copiedDate={null}
        onOpenCommittee={() => undefined}
      />,
    );
    act(() => page.querySelector<HTMLElement>('[role="listitem"] [aria-expanded]')!.click());
    expect(page.textContent?.match(/DONATED GOODS OR SERVICES/g)).toHaveLength(1);
    expect(page.textContent).toContain('DONATED GOODS OR SERVICES · Goods');
    expect(page.textContent).not.toContain('Unknown value');
  });
});

describe('record identity and exact names', () => {
  it('uses only a positive trailing number and deduplicates only spelling notices', () => {
    expect(lobbyingRecordNumberFromSlug('old-or-wrong-name-141')).toBe('141');
    expect(lobbyingRecordNumberFromSlug('141-old-name')).toBeNull();
    expect(
      principalSpellingLines([
        {
          registration_number: '1',
          name: 'One Lobbyist',
          formatted_name: 'One Lobbyist',
          principal_name_as_listed: 'North Metro Builders Assn',
          principal_name_differs: true,
        },
        {
          registration_number: '2',
          name: 'Two Lobbyist',
          formatted_name: 'Two Lobbyist',
          principal_name_as_listed: 'North Metro Builders Assn',
          principal_name_differs: true,
        },
      ]),
    ).toEqual(['Registered as North Metro Builders Assn in the lobbyist list']);
  });
});

describe('contribution record trust', () => {
  it('identifies a report-confirmed match without changing the filed name or amount', () => {
    const contributions = structuredClone(live.kozak.contributions) as LobbyingContributions;
    contributions.years[0].committees[0].payments[0].identity_basis = 'official_report';
    const page = mountPage(
      <LobbyistDonationsCard
        contributions={contributions}
        registrationNumber="141"
        copiedDate={null}
        registeredName="Kozak, Andrew"
        onOpenCommittee={() => {}}
      />,
    );
    act(() => page.querySelector<HTMLElement>('[role="listitem"] [aria-expanded]')!.click());
    expect(page.textContent).toContain('Identity confirmed in an official report');
    expect(page.textContent).toContain('A name alone is not enough');
  });
  it('keeps the record-count limit visible while supporting details expand accessibly', () => {
    const page = mountPage(
      <LobbyistDonationsCard
        contributions={live.kozak.contributions as LobbyingContributions}
        registrationNumber="141"
        copiedDate={null}
        registeredName="Kozak, Andrew"
        onOpenCommittee={() => {}}
      />,
    );
    expect(page.textContent).toContain('not a confirmed count of separate donations');
    expect(page.textContent).toContain('Matched to registration number 141');
    expect(page.textContent).not.toContain('The threshold is $500');
    const button = [...page.querySelectorAll('[role="button"]')].find(
      (x) => x.textContent === 'How these records are counted',
    )!;
    expect(button.getAttribute('aria-expanded')).toBe('false');
    clickButton(page, 'How these records are counted');
    expect(button.getAttribute('aria-expanded')).toBe('true');
    const panel = document.getElementById(button.getAttribute('aria-controls')!)!;
    expect(panel.textContent).toContain('A missing number is confirmed only when');
    expect(panel.textContent).toContain('The threshold is $500');
    expect(panel.textContent).toContain('may not cover a full year');
    expect(panel.querySelector('a')?.getAttribute('href')).toBe(
      'https://www.revisor.mn.gov/statutes/cite/10A.20#stat.10A.20.3',
    );
    clickButton(page, 'How these records are counted');
    expect(page.textContent).toContain('not a confirmed count of separate donations');
    expect(panel.textContent).toBe('');
  });
});
