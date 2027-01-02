import { PUBLISHED_EVENTS } from '../events';
import { newestShortPosts } from '../shortPostSelection';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it, vi } from 'vitest';

import { PAGE_DATA_MARKER_END, PAGE_DATA_MARKER_START } from '../pageData';
import { billDetailHeading } from '../billHeadline';
import { renderToStaticMarkup } from 'react-dom/server';

import billFixture from './fixtures/bill-page-snapshot.json';
import committeeFixture from './fixtures/committee-money-page-snapshot.json';
import { CONFIRMATION_UNAVAILABLE_LINE } from '../committeeConfirmation';
import { dekText, namedMoneyDefinition } from '../campaignMoneyDetailsCopy';
import {
  emptyListTitle,
  madePaymentRow,
  paymentsEyebrow,
  paymentsTitle,
} from '../committeePaymentsPage';
import committeeEmptyYearFixture from './fixtures/committee-empty-year-snapshot.json';
import committeePaymentsFixture from './fixtures/committee-payments-page-snapshot.json';
import legislatorFixture from './fixtures/legislator-page-snapshot.json';
import nystromFixture from './fixtures/payments-under-name-nystrom.json';
import {
  CONTRIBUTION_PERIOD_LIMIT,
  CONTRIBUTION_REPORTING_LABEL,
  CONTRIBUTION_REPORTING_URL,
  NAME_REGISTRATION_DIFFERENCE,
  REPEATED_RECORD_LIMIT,
  SMALL_CONTRIBUTION_LIMIT,
} from '../moneyRecordTrust';

/**
 * The one property release 2 of #1325 lives or dies on: **the text served in the
 * first response is text the app itself then draws.** There is no robot-only
 * wording to keep honest, so the check cannot be "someone was careful."
 *
 * For a bill it is mechanical. The Summary tab is a real component that renders
 * without a browser, so this file feeds one real production payload through the
 * app's own mapper into `<SummaryTab>`, feeds the *same* payload through the
 * snapshot builder, and asserts every line the snapshot serves appears in what
 * the component produced. Change either side alone and this fails.
 *
 * The legislator profile screen cannot be rendered the same way — it needs
 * navigation, auth and query providers — so its guarantee is structural instead:
 * the strings come from shared helpers, and a test below reads the two screen
 * files and fails if either stops calling them.
 */

// Icons carry no text, and their native entry point will not load outside a
// device. Stubbing them leaves every string this file compares untouched.
vi.mock('react-native-svg', () => {
  const stub = () => null;
  return {
    default: stub,
    Svg: stub,
    Circle: stub,
    Ellipse: stub,
    G: stub,
    Text: stub,
    TSpan: stub,
    TextPath: stub,
    Path: stub,
    Polygon: stub,
    Polyline: stub,
    Line: stub,
    Rect: stub,
    Use: stub,
    Image: stub,
    Symbol: stub,
    Defs: stub,
    LinearGradient: stub,
    RadialGradient: stub,
    Stop: stub,
    ClipPath: stub,
    Pattern: stub,
    Mask: stub,
    Marker: stub,
    ForeignObject: stub,
  };
});
// The Track button copies to the clipboard; the native module will not load here
// and nothing this file compares comes from it.
vi.mock('expo-clipboard', () => ({ setStringAsync: async () => true }));
// The Summary tab warms the suggested-answer cache on mount. It fetches nothing
// this test reads; without a query provider it would simply throw.
vi.mock('../../hooks/useAppQueries', () => ({
  usePrefetchSuggestedAnswer: () => () => {},
  useTrackedListState: () => ({ state: () => 'ready', recheck: () => {} }),
}));
vi.mock('../../providers/trackedBillWriteContext', () => ({
  useTrackedBillWrite: () => ({ failures: {}, retryTrackedBill: () => {} }),
}));

const { SummaryTab } = await import('../../components/billDetail/SummaryTab');
const { BillHeader } = await import('../../components/billDetail/BillHeader');
const { bienniumEyebrow } = await import('../billDetail');
const { buildBillShareContent } = await import('../share');
const { mapBillDetail } = await import('../../data/api');
const {
  billDirectoryPageSnapshot,
  billPageSnapshot,
  committeeDirectoryPageSnapshot,
  committeePageSnapshot,
  committeePaymentsPageSnapshot,
  homePageSnapshot,
  injectPageSnapshot,
  legislatorDirectoryPageSnapshot,
  legislatorPageSnapshot,
  moneyLandingPageSnapshot,
  moneySearchPageSnapshot,
  outsideSpendingPageSnapshot,
  paymentsUnderNamePageSnapshot,
  researchPageSnapshot,
  readPageSnapshot,
  renderPageSnapshot,
  SNAPSHOT_MARKER_END,
  SNAPSHOT_MARKER_START,
} = await import('../pageSnapshot');
const { NAME_SEARCH_EMPTY_QUERY_TITLE, NAME_SEARCH_WAITING } = await import('../moneyNameSearch');
const {
  committeeSlug,
  MONEY_OUT_OFFICIAL_MISSING,
  MONEY_OUT_ZERO_NOTE,
  coveredPeriodLine,
  MONEY_IN_REPORTED_LABEL,
  MONEY_IN_UNNAMED_LABEL,
  MONEY_OUT_REPORTED_LABEL,
  NAMED_DONATIONS_LINK_LABEL,
  uncoveredPeriodLine,
  unnamedMoneyExplanation,
  ZERO_REPORTED_NOTE,
} = await import('../committeeMoneyShared');
const { EMPTY_YEAR_VALUE, whoseCommitteeText } = await import('../committeeMoney');
const { listLinkNote, receivedPaymentRow, showingLine } = await import('../committeePaymentsPage');
const { registerCountLine } = await import('../committeeList');
const { formatDay, formatMoney, splitExplanation, statedSplitNote } =
  await import('../legislatorCampaignMoney');
const {
  centralDateLabel,
  MONEY_LANDING_HEADING,
  MONEY_LANDING_SUBTITLE,
  MONEY_LANE_BY_RACE,
  MONEY_LANE_OUTSIDE_SPENDING,
  MONEY_LANDING_RECORD_DOES_NOT_COVER,
} = await import('../moneyLanding');
const {
  READ_PAGE_EMPTY_BODY,
  READ_PAGE_EMPTY_TITLE,
  READ_PAGE_HEADING,
  READ_PAGE_INTRO,
  READ_PAGE_NAME,
  isoDateCapsLabel,
  isoDateCommaCapsLabel,
  pieceCardMetaLine,
  pieceKindLabel,
  pieceMastheadLine,
  pieceReadingMinutes,
  piecePath,
  publishedResearch,
  researchDatesLine,
  researchRunsText,
  researchSourceText,
} = await import('../research');
const { MONEY_ONLY_GOES_ONE_WAY } = await import('../researchPieces/moneyOnlyGoesOneWay');
const { WHO_HAS_TO_REPORT_THEIR_MONEY } =
  await import('../researchPieces/whoHasToReportTheirMoney');
const { legislatorDisplayName, legislatorDistrictLine } = await import('../legislatorProfile');
const {
  HOW_TO_READ_OUTSIDE,
  OUTSIDE_BROWSE_INTRO,
  OUTSIDE_BROWSE_SCOPE,
  OUTSIDE_DOWNLOADS,
  OUTSIDE_LIMITS,
  OUTSIDE_OUTCOMES,
} = await import('../outsideSpendingBrowse');

const HERE = dirname(fileURLToPath(import.meta.url));

/** Visible text only, with runs of whitespace flattened, the way a reader sees it. */
function visibleText(html: string): string {
  return html
    .replace(/<[^>]+>/g, ' ')
    .replace(/&(?:amp|lt|gt|quot|#39|#x27);/g, (entity) => {
      const decoded: Record<string, string> = {
        '&amp;': '&',
        '&lt;': '<',
        '&gt;': '>',
        '&quot;': '"',
        '&#39;': "'",
        '&#x27;': "'",
      };
      return decoded[entity];
    })
    .replace(/\s+/g, ' ')
    .trim();
}

it('reads escaped entity names as literal text rather than decoding them twice', () => {
  expect(visibleText('<p>&amp;lt;script&amp;gt; &lt;literal&gt; &amp;quot;</p>')).toBe(
    '&lt;script&gt; <literal> &quot;',
  );
});

/**
 * Every string the app renders as a text of its own, decoded and trimmed. Membership
 * here is an equality test, not a containment one: a served line that has been
 * shortened, re-punctuated or re-worded is no longer one of these, even though the
 * app's full text still contains it.
 */
function drawnTextNodes(html: string): string[] {
  return html
    .split(/<[^>]+>/)
    .map((piece) => visibleText(piece))
    .filter(Boolean);
}

/**
 * Does `needle` appear in `haystack` as its own run of characters? Plain
 * `toContain` is too generous for a short value: the app draws `12B` as a
 * district, which contains a `12` nobody wrote. That is exactly how a
 * layout-invented count would slip through.
 */
function containsWhole(haystack: string, needle: string): boolean {
  const escaped = needle.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  return new RegExp(`(^|[^0-9A-Za-z])${escaped}([^0-9A-Za-z]|$)`).test(haystack);
}

/**
 * The bill page as the app draws it: the header (H1 + session eyebrow) and the
 * Summary tab (key points, facts rail, source line). The props mirror what
 * `screens/redesign/BillDetailWebScreen.tsx` passes, so the comparison is against
 * the real components with the real payload, not against a description of them.
 */
function appHtml(payload: unknown = billFixture): string {
  const bill = mapBillDetail(payload as never, []);
  return (
    renderToStaticMarkup(
      <BillHeader
        title={billDetailHeading(bill)}
        fullTitle={bill.title}
        eyebrow={bienniumEyebrow(bill.id, bill.session ?? bill.sessionLabel)}
        omnibus={!!bill.isOmnibus}
        shareContent={buildBillShareContent({
          identifier: bill.identifier,
          billId: bill.id,
          url: '/',
        })}
        billId={bill.id}
        tracked={false}
        onTrack={() => {}}
        activeTab="summary"
        onSelectTab={() => {}}
        onAllBills={() => {}}
      />,
    ) +
    renderToStaticMarkup(
      <SummaryTab
        bill={bill}
        showAsk={false}
        onAsk={() => {}}
        onOpenUrl={() => {}}
        onOpenLegislator={() => {}}
        onOpenBill={() => {}}
        isDesktop
        updatedLabel="Updated"
        onCitationPress={() => {}}
        onJumpToActions={() => {}}
      />,
    )
  );
}

function appText(payload: unknown = billFixture): string {
  return visibleText(appHtml(payload));
}

/** The same bill with its bullets removed — the app then shows the prose summary. */
const withoutKeyPoints = {
  ...billFixture,
  ai_analysis: { ...billFixture.ai_analysis, key_points: [] },
};

describe('the bill snapshot says only what the app then draws', () => {
  const snapshot = billPageSnapshot(billFixture as never);

  it('serves the heading, summary bullets and facts the Summary tab renders', () => {
    const drawn = appText();

    // The heading is the app's own H1 — its plain-language short title.
    expect(snapshot.heading).toBe(billFixture.ai_analysis.short_title);
    // The bill code is the amber badge in the facts rail.
    expect(drawn).toContain('HF 719');
    expect(snapshot.subheading).toContain('HF 719');

    const nodes = drawnTextNodes(appHtml());
    expect(snapshot.body.length).toBeGreaterThan(0);
    for (const line of snapshot.body) {
      expect(nodes).toContain(line);
    }
    for (const item of snapshot.facts) {
      for (const line of item.lines) {
        expect(containsWhole(drawn, line)).toBe(true);
      }
      // Labels are layout chrome, so only their wording has to agree, not their case.
      expect(drawn.toLowerCase()).toContain(item.label.toLowerCase());
    }
  });

  it('falls back to the prose summary exactly where the Summary tab does', () => {
    const prose = billPageSnapshot(withoutKeyPoints as never);
    expect(prose.bodyIsList).toBe(false);
    expect(prose.body).toHaveLength(1);
    expect(drawnTextNodes(appHtml(withoutKeyPoints))).toContain(prose.body[0]);
  });

  it('falls back to the exact official description, with its official source', () => {
    const officialDescription =
      'Data centers sales and use tax exemption repealed, and contingent reduction in special education aid appropriations repealed.';
    const statutoryTitle =
      'A bill for an act relating to taxation; repealing several provisions; appropriating money.';
    const payload = {
      ...billFixture,
      id: '94-2026-HF5125',
      title: statutoryTitle,
      description: officialDescription,
      ai_analysis: null,
      official_url: 'https://www.revisor.mn.gov/bills/94/2026/0/HF/5125/versions/0/',
    };
    const bill = mapBillDetail(payload as never, []);
    const fallback = billPageSnapshot(payload as never);
    const drawn = drawnTextNodes(appHtml(payload));

    expect(bill.officialDescription).toBe(officialDescription);
    expect(fallback.heading).toBe(officialDescription);
    expect(appHtml(payload)).toContain(`>${officialDescription}</h1>`);
    expect(fallback.bodyHeading).toBe('Official description');
    expect(fallback.body).toEqual([officialDescription]);
    expect(drawn).toContain('Official description');
    expect(drawn).toContain(officialDescription);
    expect(appHtml(payload)).toContain('>Official bill page</a>');
    expect(fallback.links).toContainEqual({
      label: 'Official bill page',
      href: 'https://www.revisor.mn.gov/bills/94/2026/0/HF/5125/',
    });
    expect(renderPageSnapshot(fallback)).not.toContain(statutoryTitle);
  });

  it('does not render the headline or bullets of analysis without a usable summary', () => {
    const payload = {
      ...billFixture,
      description: 'Official filed words.',
      ai_analysis: {
        ...billFixture.ai_analysis,
        short_title: 'Old short title',
        summary: ' ',
        key_points: ['Old key point'],
      },
    };
    const snapshot = billPageSnapshot(payload as never);
    expect(snapshot.heading).toBe('Official filed words.');
    const html = renderPageSnapshot(snapshot);
    expect(html).not.toContain('Old short title');
    expect(html).not.toContain('Old key point');
  });

  it('uses the bill number when there is no concise official or current title', () => {
    const payload = { ...billFixture, ai_analysis: null, description: ' ' };
    const snapshot = billPageSnapshot(payload as never);
    expect(snapshot.heading).toBe('HF 719');
    expect(appHtml(payload)).toContain('>HF 719</h1>');
  });

  it('keeps AI key points and AI summary ahead of the official description', () => {
    const withDescription = { ...billFixture, description: 'Official filed words.' };
    const summaryOnly = {
      ...withoutKeyPoints,
      description: 'Official filed words.',
    };

    expect(billPageSnapshot(withDescription as never).bodyHeading).toBe('Key points');
    expect(billPageSnapshot(withDescription as never).body).not.toContain('Official filed words.');
    expect(billPageSnapshot(summaryOnly as never).bodyHeading).toBe('Summary');
    expect(billPageSnapshot(summaryOnly as never).body).not.toContain('Official filed words.');
  });

  it('links only where the app links, to the same address', () => {
    const rendered = renderPageSnapshot(snapshot);
    const drawnHtml = appHtml();

    const overview = snapshot.links.find((link) => link.label === 'Bill overview');
    expect(overview?.href).toBe('https://www.revisor.mn.gov/bills/94/2025/0/HF/719/');
    expect(drawnHtml).toContain(overview!.href);

    const author = snapshot.links.find((link) => link.href.startsWith('/legislators/'));
    expect(author?.href).toBe('/legislators/mary-franson');
    expect(drawnHtml).toContain('/legislators/mary-franson');

    const citedSections = snapshot.sections?.find(
      (section) => section.heading === 'Cited sections',
    );
    expect(citedSections?.items?.[0]).toEqual({
      label: 'Art. 1, Sec. 1 · Capital improvement appropriations',
      href: '/bills/94-2025-HF719?tab=text#ft-laws.1.1.0-1',
    });
    expect(drawnHtml).toContain(citedSections!.items![0].href!);

    expect(rendered).toContain('href="/bills"');
  });

  it('names an unresolved cited section without linking to a guess', () => {
    const unresolvedPayload = {
      ...billFixture,
      ai_analysis: {
        ...billFixture.ai_analysis,
        citations: [
          {
            ...billFixture.ai_analysis.citations[0],
            section_order: null,
          },
        ],
      },
    };
    const unresolved = billPageSnapshot(unresolvedPayload as never);
    const item = unresolved.sections?.find((section) => section.heading === 'Cited sections')
      ?.items?.[0];
    expect(item).toEqual({
      label: 'Art. 1, Sec. 1 · Capital improvement appropriations',
    });
    const html = renderPageSnapshot(unresolved);
    expect(html).toContain(item!.label);
    expect(html).not.toContain('?tab=text#ft-laws.1.1.0');
    expect(appHtml(unresolvedPayload)).not.toContain('?tab=text#ft-laws.1.1.0');
  });

  it('keeps every exact source on an unusually citation-heavy bill without a large response', () => {
    const citations = Array.from({ length: 59 }, (_, index) => ({
      ...billFixture.ai_analysis.citations[0],
      id: `citation-${index + 1}`,
      label: `Sec. ${index + 1}`,
      section_id: 'laws.0.1.0',
      section_order: index + 1,
    }));
    const heavy = billPageSnapshot({
      ...billFixture,
      ai_analysis: { ...billFixture.ai_analysis, citations },
    } as never);
    const html = renderPageSnapshot(heavy);

    expect(heavy.sections?.[0].items).toHaveLength(59);
    expect(html.match(/\?tab=text#ft-/g)).toHaveLength(59);
    expect(Buffer.byteLength(html, 'utf8')).toBeLessThan(32_000);
  });

  it('keeps the statutory title out of the first-load page', () => {
    expect(renderPageSnapshot(snapshot)).not.toContain(billFixture.title.slice(0, 60));

    const unenriched = billPageSnapshot({ ...billFixture, ai_analysis: null } as never);
    expect(unenriched.heading).toBe(billFixture.description);
    expect(unenriched.bodyHeading).toBe('Official description');
    expect(unenriched.body).toEqual([billFixture.description]);
    expect(renderPageSnapshot(unenriched)).not.toContain(billFixture.title.slice(0, 40));

    const bare = billPageSnapshot({ id: '94-2025-HF719' });
    expect(bare.heading).toBe('HF 719');
    expect(renderPageSnapshot(bare)).not.toContain('undefined');
  });

  it('states no count or total of its own', () => {
    // grounded-answers rule 11: a number the layout worked out for itself reads as
    // a fact about the record. Every number here belongs to a line the app draws.
    const drawn = appText();
    const numbers = visibleText(renderPageSnapshot(snapshot)).match(/\d[\d,.]*/g) ?? [];
    expect(numbers.length).toBeGreaterThan(0);
    for (const number of numbers) {
      expect(containsWhole(drawn, number)).toBe(true);
    }
  });
});

describe('the legislator snapshot says only what the profile draws', () => {
  const snapshot = legislatorPageSnapshot(legislatorFixture as never);

  it('reads its name and district from the helper both profile screens use', () => {
    expect(snapshot.heading).toBe(legislatorDisplayName(legislatorFixture.full_name, 'House'));
    expect(snapshot.heading).toBe('Rep. Aisha Gomez');
    expect(snapshot.subheading).toContain(legislatorDistrictLine('House', '62A'));
    expect(snapshot.subheading).toBe('House District 62A · Democratic-Farmer-Labor');
  });

  it('lists the committees the profile lists, with their roles', () => {
    expect(snapshot.body).toContain('Ways and Means');
    expect(snapshot.body).toContain('Taxes (Co-Chair)');

    const none = legislatorPageSnapshot({
      full_name: 'Pat Doe',
      current_service: { chamber: 'senate' },
    });
    expect(none.body).toEqual(['No current committee assignments on record.']);
    expect(none.heading).toBe('Sen. Pat Doe');
  });

  it('carries the stored biography and the same formatted service history as the profile', () => {
    const biography = snapshot.sections?.find((section) => section.heading === 'Biography');
    expect(biography?.body).toEqual([legislatorFixture.biography]);

    const service = snapshot.sections?.find((section) => section.heading === 'Legislative Service');
    expect(service?.body).toEqual(['Elected to the House: 2018', 'Term: 4th']);
  });

  it('adds no empty biography or service section when the record has neither', () => {
    const sparse = legislatorPageSnapshot({
      full_name: 'Pat Doe',
      current_service: { chamber: 'senate' },
    });
    expect(sparse.sections).toBeUndefined();
    expect(renderPageSnapshot(sparse)).not.toContain('Biography');
    expect(renderPageSnapshot(sparse)).not.toContain('Legislative Service');
  });

  it('carries the contact rows and the official profile link', () => {
    const phone = snapshot.facts.find((item) => item.label === 'Phone');
    expect(phone?.lines).toEqual([legislatorFixture.current_service.phone]);

    const office = snapshot.facts.find((item) => item.label === 'Capitol office');
    expect(office?.lines).toEqual(legislatorFixture.current_service.office_address.split('\n'));

    const official = snapshot.links.find((link) => link.label === 'Official House profile');
    expect(official?.href).toBe(legislatorFixture.current_service.profile_url);
    expect(snapshot.links.some((link) => link.href === '/legislators')).toBe(true);
  });

  it('links at most 2 chief-authored bills from the current-session response', () => {
    const bills = [
      {
        id: '94-2025-HF101',
        ai_analysis: { short_title: 'Clean Water Updates' },
        current_status: 'Referred to Environment and Natural Resources Finance and Policy',
        status_key: 'in_committee',
        session: { name: '94th Legislature', year_start: 2025, year_end: 2026 },
      },
      {
        id: '94-2025-HF202',
        ai_analysis: { short_title: 'School Lunch Funding' },
        current_status: 'Introduction and first reading',
        status_key: 'introduced',
        session: { name: '94th Legislature', year_start: 2025, year_end: 2026 },
      },
      {
        id: '94-2025-HF303',
        ai_analysis: { short_title: 'Third Bill Must Not Appear' },
        current_status: 'Introduction and first reading',
        status_key: 'introduced',
      },
    ];
    const withBills = legislatorPageSnapshot(legislatorFixture as never, bills);
    const section = withBills.sections?.find(
      (candidate) => candidate.heading === 'Chief-Authored Bills',
    );

    expect(section?.items).toEqual([
      {
        label: 'HF 101',
        detail: 'Clean Water Updates · 2025–26 Legislative Session',
        href: '/bills/94-2025-HF101',
      },
      {
        label: 'HF 202',
        detail: 'School Lunch Funding · 2025–26 Legislative Session',
        href: '/bills/94-2025-HF202',
      },
    ]);
    const html = renderPageSnapshot(withBills);
    expect(html).toContain('<h2>Chief-Authored Bills</h2>');
    expect(html.match(/href="\/bills\/94-2025-HF/g)).toHaveLength(2);
    expect(html).not.toContain('Third Bill Must Not Appear');
  });

  /**
   * A member who has resigned, died or lost a seat: production omits
   * `current_service` altogether rather than emptying its fields, and leaves
   * the committee rows from their last sitting attached. Measured 8 Sep 2026
   * against the live API: 6 of the 206 stored legislators are in this state,
   * and Joe Schomacker is the one of the 6 who still carries committee rows.
   *
   * Everything current is withheld. Everything past stays, because a service
   * history and an authored bill are records of what the person DID.
   */
  it('reports only a valid past term end when current service is absent', () => {
    const source = { full_name: 'Former Example', last_service_end: '2025-06-14' };
    expect(legislatorPageSnapshot(source).subheading).toBe('Term ended June 14, 2025');
    expect(legislatorPageSnapshot({ ...source, last_service_end: '2025-02-30' }).subheading).toBe(
      '',
    );
    expect(
      legislatorPageSnapshot({ ...source, current_service: { chamber: 'house' } }).subheading,
    ).not.toContain('Term ended');
  });

  it('names the official link the way the loaded page does', () => {
    const url = 'https://www.lrl.mn.gov/legdb/fulldetail?id=1';
    const labels = (source: object) =>
      legislatorPageSnapshot({ full_name: 'Example', ...source } as never).links.map(
        (link) => link.label,
      );
    const incoming = labels({
      incoming_service: {
        chamber: 'house',
        district: '5A',
        party: 'R',
        term_start: '2027-01-04',
        record_url: url,
      },
    });
    expect(incoming).toContain('Official record');
    expect(incoming).not.toContain('Official service record');
    expect(
      labels({
        last_service: { chamber: 'house', district: '5A', party: 'R' },
        last_service_end: '2025-06-14',
        last_service_source: url,
      }),
    ).toContain('Official service record');
  });

  it('claims no current office, party, committee or contact without a current service record', () => {
    const former = legislatorPageSnapshot(
      {
        full_name: 'Joe Schomacker',
        committees: [
          { name: 'Health Finance and Policy', role: null },
          { name: 'Human Services Finance and Policy', role: 'Co-Chair' },
          { name: 'Ways and Means', role: null },
        ],
        service_history: {
          term: 8,
          periods: [{ chamber: 'house', initial_year: 2010, reelection_years: [2012, 2014] }],
        },
      },
      [
        {
          id: '94-2025-HF861',
          ai_analysis: { short_title: 'Public Safety Radio Grants for Five Counties' },
          status_key: 'in_committee',
        },
      ],
    );
    const html = renderPageSnapshot(former);

    expect(former.heading).toBe('Joe Schomacker');
    expect(former.subheading).toBe('');
    expect(former.body).toEqual([]);
    expect(former.facts).toEqual([]);
    expect(former.links).toEqual([{ label: 'Back to Search legislators', href: '/legislators' }]);

    // The 2 invented claims, and the 3 stale committee rows, in the text that
    // actually ships. `Senate` is banned outright here: this record names the
    // House and nothing else, so any Senate word on the page is a guess.
    for (const guess of [
      'Sen.',
      'Rep.',
      'Senate',
      'Independent',
      'Democratic-Farmer-Labor',
      'District',
      'Committees',
      'Ways and Means',
      'Co-Chair',
      'No current committee assignments on record.',
      'Capitol office',
      'Phone',
      'Official',
    ]) {
      expect(html).not.toContain(guess);
    }

    // What the record does support, still served.
    expect(html).toContain('Joe Schomacker');
    expect(html).toContain('<h2>Legislative Service</h2>');
    expect(html).toContain('Elected to the House: 2010, re-elected 2012, 2014');
    expect(html).toContain('Term: 8th');
    expect(html).toContain('Public Safety Radio Grants for Five Counties');
  });

  /**
   * The same withholding when the record IS present but names no chamber we
   * recognise. Every current field is populated here, so this is the case that
   * proves each one is gated rather than merely absent from the payload.
   */
  it('withholds a district, party, office, phone and profile link when no chamber is named', () => {
    const unnamedChamber = legislatorPageSnapshot({
      full_name: 'Pat Doe',
      current_service: {
        chamber: 'joint',
        party: 'DFL',
        district: { code: '22A' },
        phone: '651-296-0000',
        office_address: 'Speaker of the House\n100 Rev. Dr. Martin Luther King Jr. Blvd.',
        profile_url: 'https://www.house.mn.gov/members/profile/99999',
      },
      committees: [{ name: 'Ways and Means', role: 'Chair' }],
    });
    const html = renderPageSnapshot(unnamedChamber);

    expect(unnamedChamber.heading).toBe('Pat Doe');
    expect(unnamedChamber.subheading).toBe('');
    expect(unnamedChamber.body).toEqual([]);
    expect(unnamedChamber.facts).toEqual([]);
    expect(unnamedChamber.links).toEqual([
      { label: 'Back to Search legislators', href: '/legislators' },
    ]);
    for (const guess of [
      'Sen.',
      'Rep.',
      'Senate',
      'House',
      'District 22A',
      'Democratic-Farmer-Labor',
      'Independent',
      'Ways and Means',
      'Chair',
      'Leadership',
      'Speaker',
      'Capitol office',
      '651-296-0000',
      'Phone',
      'Official',
      'house.mn.gov',
    ]) {
      expect(html).not.toContain(guess);
    }
  });

  /**
   * The paired case. Fixing the missing state must not blank a sitting member,
   * so every field the 2 tests above ban is required here.
   */
  it.each([
    { chamber: 'house', title: 'Rep.', chamberWord: 'House' },
    { chamber: 'senate', title: 'Sen.', chamberWord: 'Senate' },
  ])('keeps every current fact a sitting $chamber member has on record', (member) => {
    const sitting = legislatorPageSnapshot({
      full_name: 'Pat Doe',
      current_service: {
        chamber: member.chamber,
        party: 'DFL',
        district: { code: '22A' },
        phone: '651-296-0000',
        office_address: 'Assistant Republican Leader\n100 Rev. Dr. Martin Luther King Jr. Blvd.',
        profile_url: 'https://www.example.mn.gov/members/profile/99999',
      },
      committees: [{ name: 'Ways and Means', role: 'Chair' }],
    });
    const html = renderPageSnapshot(sitting);

    expect(sitting.heading).toBe(`${member.title} Pat Doe`);
    expect(sitting.subheading).toBe(`${member.chamberWord} District 22A · Democratic-Farmer-Labor`);
    expect(sitting.body).toEqual(['Ways and Means (Chair)']);
    expect(sitting.facts).toEqual([
      { label: 'Leadership', lines: ['Assistant Republican Leader'] },
      { label: 'Capitol office', lines: ['100 Rev. Dr. Martin Luther King Jr. Blvd.'] },
      { label: 'Phone', lines: ['651-296-0000'] },
    ]);
    expect(sitting.links).toEqual([
      {
        label: `Official ${member.chamberWord} profile`,
        href: 'https://www.example.mn.gov/members/profile/99999',
      },
      { label: 'Back to Search legislators', href: '/legislators' },
    ]);
    for (const kept of [
      `${member.title} Pat Doe`,
      `${member.chamberWord} District 22A`,
      'Democratic-Farmer-Labor',
      '<h2>Committees</h2>',
      'Ways and Means (Chair)',
      'Assistant Republican Leader',
      '651-296-0000',
      `Official ${member.chamberWord} profile`,
    ]) {
      expect(html).toContain(kept);
    }
  });

  it('omits the chief-authored bill block when no successful rows were served', () => {
    for (const bills of [undefined, null, []] as const) {
      const sparse = legislatorPageSnapshot(legislatorFixture as never, bills);
      expect(sparse.sections?.some((section) => section.heading === 'Chief-Authored Bills')).toBe(
        false,
      );
      expect(renderPageSnapshot(sparse)).not.toContain('Chief-Authored Bills');
    }
  });
});

describe('directory rows never guess missing facts', () => {
  it('keeps the status and flags a missing summary when there is no bill title', () => {
    const snapshot = billDirectoryPageSnapshot(
      [{ id: '94-2025-HF5', status_key: 'in_committee' }],
      1,
      1,
      10,
    );

    expect(snapshot.records?.[0]).toMatchObject({
      label: 'HF 5',
      detail: 'In Committee · Summary unavailable',
    });
  });

  it('shows a district but never guesses Senate when chamber data is missing', () => {
    const snapshot = legislatorDirectoryPageSnapshot(
      [
        {
          id: 'member-1',
          full_name: 'Pat Doe',
          current_service: { district: { code: '12A' } },
        },
      ],
      1,
      1,
      12,
    );

    expect(snapshot.records?.[0]).toMatchObject({ label: 'Pat Doe', detail: 'District 12A' });
    expect(snapshot.records?.[0].detail).not.toContain('Senate');
  });

  it('carries the money view into every member link and page link', () => {
    const snapshot = legislatorDirectoryPageSnapshot(
      [{ id: 'member-1', slug: 'pat-doe', full_name: 'Pat Doe' }],
      30,
      2,
      12,
      { profileTab: 'money' },
    );

    expect(snapshot.records?.[0].href).toBe('/legislators/pat-doe?tab=money');
    expect(snapshot.links.map((link) => link.href)).toEqual([
      '/legislators?tab=money',
      '/legislators?page=3&tab=money',
      '/bills',
    ]);
  });
});

describe('the money search page says what the screen says', () => {
  it("names the searched name and prints the screen's waiting sentence", () => {
    const snapshot = moneySearchPageSnapshot('abeler');

    expect(snapshot.heading).toBe('Results for \u201Cabeler\u201D');
    expect(snapshot.body).toEqual([NAME_SEARCH_WAITING]);
    // No heading over it, because the screen prints it as a plain line.
    expect(snapshot.bodyHeading).toBe('');
  });

  it('keeps the empty-query card for an address with no name in it', () => {
    for (const query of ['', '   ', undefined]) {
      const snapshot = moneySearchPageSnapshot(query);

      expect(snapshot.heading).toBe('Search these records by name');
      expect(snapshot.bodyHeading).toBe(NAME_SEARCH_EMPTY_QUERY_TITLE);
      expect(snapshot.body).toHaveLength(1);
    }
  });

  // The drift alarm: the screen cannot be rendered here, so this is what stops
  // it growing its own copy of the waiting sentence again.
  it('the screen prints the same owned sentence', () => {
    const source = readFileSync(
      join(HERE, '../../..', 'src/screens/redesign/MoneySearchScreen.tsx'),
      'utf8',
    );

    expect(source).toContain('NAME_SEARCH_WAITING');
    expect(source).not.toContain("'Searching these records'");
    expect(source).not.toContain('>Searching these records<');
  });
});

describe('both profile screens keep reading the shared name helper', () => {
  // The screens cannot be rendered here, so this is the drift alarm in their place:
  // if either grows its own copy of the name or district format again, the served
  // heading and the drawn heading can disagree and nothing else would notice.
  it.each([
    'src/screens/redesign/LegislatorProfileWebScreen.tsx',
    'src/screens/redesign/LegislatorProfileMobileScreen.tsx',
  ])('%s calls legislatorDisplayName', (path) => {
    const source = readFileSync(join(HERE, '../../..', path), 'utf8');
    expect(source).toContain('legislatorDisplayName');
    expect(source).not.toMatch(/function (officialName|honorificName)\s*\(/);
  });
});

/**
 * A published piece is the one snapshot whose words are not a database record
 * but a person's writing, so "the served text is the drawn text" has to be
 * checked differently: the piece screen needs navigation and cannot be
 * rendered here (the same limit the legislator profile hits above), and rule 13
 * of `.claude/rules/grounded-answers.md` forbids editing that writing at all.
 *
 * So the check is that every served line IS one of the piece's own stored
 * strings, produced by the very helper the screen's paragraph renderer uses.
 * A snapshot that re-punctuated, trimmed or summarised a sentence fails, and so
 * does one that invented a figure. The drift alarm at the bottom of this file
 * fails if either screen stops reading those same fields.
 */
describe('the piece snapshot serves the piece’s own writing, unchanged', () => {
  const piece = MONEY_ONLY_GOES_ONE_WAY;
  const snapshot = researchPageSnapshot(piece);
  const html = renderPageSnapshot(snapshot);

  /**
   * Every outward address the piece stores, across both source shapes. Counted
   * from the piece rather than hard-coded, so adding or moving a source cannot
   * leave these checks quietly covering fewer links than the page carries.
   */
  const sourceAddresses: { href: string; text: string }[] = [
    ...piece.sources.flatMap((source) =>
      source.noteLink ? [{ href: source.noteLink.href, text: source.noteLink.text }] : [],
    ),
    ...(piece.sourceRuns ?? [])
      .flat()
      .filter((run) => run.kind === 'externalLink')
      .map((run) => ({ href: run.href, text: run.text })),
  ];

  /** Every string the piece itself stores, exactly as the screen draws it. */
  const storedStrings = new Set<string>([
    piece.title,
    piece.dek,
    researchDatesLine(piece),
    ...(piece.newerFilingsNote ? [piece.newerFilingsNote] : []),
    ...(piece.correction ? [piece.correction.datedLabel, piece.correction.note] : []),
    ...piece.sources.map((source) => researchSourceText(source)),
    ...piece.sources.flatMap((source) => (source.noteLink ? [source.noteLink.text] : [])),
    // A piece stores its sources in exactly 1 of the 2 shapes, so this set has to
    // know both or it silently stops covering whichever one the piece uses. This
    // one moved to runs when its lobbying entry gained a second link (#1802).
    ...(piece.sourceRuns ?? []).map((runs) => researchRunsText(runs)),
    ...(piece.sourceRuns ?? [])
      .flat()
      .filter((run) => run.kind === 'externalLink')
      .map((run) => run.text),
    ...[piece.shortVersion, ...piece.sections.map((section) => section.blocks)]
      .flat()
      .flatMap((block) => {
        if (block.kind === 'paragraph') return [researchRunsText(block.runs)];
        if (block.kind === 'bullets') return block.items.map((item) => researchRunsText(item));
        if (block.kind === 'note') return [block.text];
        return [...block.columns, ...block.rows.flat()];
      }),
    ...piece.sections.flatMap((section) =>
      section.methodologyInset
        ? [section.methodologyInset.title, section.methodologyInset.body]
        : [],
    ),
  ]);

  it('heads the page with the piece’s title and its two dates, nothing else', () => {
    expect(snapshot.heading).toBe(piece.title);
    expect(snapshot.subheading).toBe(researchDatesLine(piece));
    expect(snapshot.body).toEqual([piece.dek]);
    expect(snapshot.facts).toEqual([]);
  });

  it('keeps every section in the piece’s own order, under the piece’s own heading', () => {
    const headings = (snapshot.sections ?? []).map((section) => section.heading);
    expect(headings).toEqual([
      'Short version',
      ...piece.sections.map((section) => section.heading),
      'Where these numbers come from',
      'Closing note',
      'Related reading',
    ]);
  });

  it('serves each source address as a real anchor, not just its words', () => {
    const html = renderPageSnapshot(snapshot);
    expect(sourceAddresses.length).toBeGreaterThan(0);
    for (const { href, text } of sourceAddresses) {
      expect(html).toContain(`<a href="${href}">`);
      expect(html).toContain(text);
    }
  });

  it('links the records its largest figure is added up from', () => {
    // Rule 13, as amended 28 Aug 2026: a cross-member figure computed from records
    // we do NOT hold carries an inset, and the records behind it are named AND
    // LINKED, because "a reader must be able to reproduce the total from the linked
    // source". The $886 million lobbying total is exactly that figure, and this is
    // the only address it reproduces from: the historical-spending list beside it
    // lets a reader look up 1 organisation and can never produce a total.
    //
    // Pinned to the literal address rather than counted from the piece. Every other
    // check here compares the served page against what the piece stores, so all of
    // them stay green when the piece simply stops storing a link. Measured: deleting
    // this anchor failed 0 tests before this one existed, and the page had already
    // shipped for 2 hours carrying the address as unclickable text (#1802).
    const DOWNLOAD = 'https://cfb.mn.gov/reports-and-data/self-help/data-downloads/lobbying/';
    expect(sourceAddresses.map((source) => source.href)).toContain(DOWNLOAD);
    expect(renderPageSnapshot(snapshot)).toContain(`<a href="${DOWNLOAD}">`);
  });

  it('serves every sentence, bullet and table cell verbatim', () => {
    const served: string[] = [];
    for (const section of snapshot.sections ?? []) {
      if (section.heading === 'Related reading') continue;
      for (const block of section.blocks ?? []) {
        if (block.kind === 'prose') served.push(...block.lines);
        else if (block.kind === 'bullets') served.push(...block.items);
        else if (block.kind === 'links') served.push(...block.items.map((item) => item.label));
        else if (block.kind === 'runs') served.push(researchRunsText(block.runs));
        else
          served.push(
            ...block.columns,
            ...block.rows.flat().map((cell) => (typeof cell === 'string' ? cell : cell.text)),
          );
      }
    }

    // Enough of the piece to be the piece, not a teaser.
    expect(served.length).toBeGreaterThan(40);
    for (const line of served) {
      expect(storedStrings.has(line) || line.includes('AI helped prepare this article')).toBe(true);
    }

    // And nothing the piece holds is left behind.
    const proseAndBullets = [piece.shortVersion, ...piece.sections.map((s) => s.blocks)]
      .flat()
      .flatMap((block) => {
        if (block.kind === 'paragraph') return [researchRunsText(block.runs)];
        if (block.kind === 'bullets') return block.items.map((item) => researchRunsText(item));
        return [];
      });
    for (const line of proseAndBullets) {
      expect(served).toContain(line);
    }
  });

  it('states no figure of its own', () => {
    // grounded-answers rule 11, as the bill snapshot check below it: a number the
    // layout worked out for itself reads to a reader as a filed fact. Both sides
    // are read by the same tokeniser, so "$25.9M" is compared with "$25.9M" and
    // not with a boundary rule that a unit suffix would fail.
    const figures = (text: string) => text.match(/\d[\d,.]*/g) ?? [];
    const stored = new Set(figures([...storedStrings].join(' ')));
    const served = figures(visibleText(html));
    expect(served.length).toBeGreaterThan(20);
    for (const number of served) {
      expect(stored.has(number)).toBe(true);
    }
  });

  it('links back to the list, out to each source, and nowhere the site cannot honour', () => {
    expect(snapshot.links).toEqual([{ label: 'Back to Research & reports', href: '/blog' }]);
    // The 3 approved links in existing report sentences and 2 Related reading
    // links join the return and source links in the first response.
    expect(sourceAddresses.length).toBeGreaterThan(0);
    // Counted below the site's top bar, whose 4 links every served page carries.
    const pageBody = html.slice(html.indexOf('<main'));
    expect(pageBody.match(/href="/g)).toHaveLength(2 + sourceAddresses.length + 3 + 2);
    for (const { href } of sourceAddresses) {
      expect(html).toContain(`<a href="${href}">`);
    }
  });

  it('marks a table up as a table, so a figure is announced with its column', () => {
    expect(html).toContain('<table class="ps-table">');
    expect(html).toContain('<th scope="col">Principal</th>');
    expect(html).toContain('<th scope="row">Enbridge Energy</th>');
  });

  it('escapes the piece’s own punctuation rather than breaking the markup', () => {
    const hostile = researchPageSnapshot({
      ...piece,
      title: 'Money & <script>alert("x")</script>',
      dek: "It's 5 < 6",
      sections: [
        {
          heading: 'Tables & quotes',
          railLabel: 'Tables',
          blocks: [{ kind: 'table', columns: ['A & B'], rows: [['<b>c</b>']] }],
        },
      ],
    });
    const rendered = renderPageSnapshot(hostile);
    expect(rendered).not.toContain('<script>');
    expect(rendered).not.toContain('<b>c</b>');
    expect(rendered).toContain('Money &amp; &lt;script&gt;');
    expect(rendered).toContain('It&#39;s 5 &lt; 6');
  });

  it('carries a correction banner and a newer-filings banner when the piece has them', () => {
    const withBanners = researchPageSnapshot({
      ...piece,
      correction: { datedLabel: 'CORRECTED SEP 2 2026', note: 'The ratio moved from 20 to 19.' },
      newerFilingsNote: 'The Board has accepted filings since this ran.',
    });
    const headings = (withBanners.sections ?? []).map((section) => section.heading);
    expect(headings[0]).toBe('Newer filings exist');
    expect(headings[1]).toBe('CORRECTED SEP 2 2026');
    const rendered = renderPageSnapshot(withBanners);
    expect(rendered).toContain('The ratio moved from 20 to 19.');
    expect(rendered).toContain('The Board has accepted filings since this ran.');
  });
});

/**
 * The guide is the first piece served whose sources sentences each hold several
 * links, and the first with no standfirst and no short version. So this checks
 * the 3 things that differ from the research piece and nothing that does not.
 */
describe('the guide snapshot serves the guide\u2019s own writing, unchanged', () => {
  const guide = WHO_HAS_TO_REPORT_THEIR_MONEY;
  const snapshot = researchPageSnapshot(guide);
  const html = renderPageSnapshot(snapshot);

  it('heads the page with the title and the guide masthead line', () => {
    expect(snapshot.heading).toBe(guide.title);
    expect(snapshot.subheading).toBe(pieceMastheadLine(guide));
    expect(snapshot.subheading).toBe('5 MIN \u00b7 PUBLISHED AUGUST 2026');
  });

  it('opens with the set\u2019s name and the prose above the first heading', () => {
    // No standfirst to print, so nothing is invented to fill the slot.
    expect(guide.dek).toBe('');
    expect(snapshot.body).toEqual(
      (guide.intro ?? []).map((block) =>
        block.kind === 'paragraph' ? researchRunsText(block.runs) : '',
      ),
    );
  });

  it('draws no short-version box for a piece that has none', () => {
    const headings = (snapshot.sections ?? []).map((section) => section.heading);
    expect(headings).not.toContain('Short version');
    // The guide's existing forward link is now an anchor in its own sentence.
    expect(headings).toEqual([
      ...guide.sections.map((section) => section.heading),
      'Where this comes from',
      'Closing note',
      'Related reading',
    ]);
  });

  it('serves every sentence and bullet verbatim', () => {
    const stored = new Set<string>(
      [...(guide.intro ?? []), ...guide.sections.flatMap((section) => section.blocks)].flatMap(
        (block) => {
          if (block.kind === 'paragraph') return [researchRunsText(block.runs)];
          if (block.kind === 'bullets') return block.items.map(researchRunsText);
          return [];
        },
      ),
    );
    // The prose above the first heading is served in the page's body, the rest
    // inside its sections, so both are collected.
    const served: string[] = [...snapshot.body];
    for (const section of snapshot.sections ?? []) {
      for (const block of section.blocks ?? []) {
        if (block.kind === 'prose') served.push(...block.lines);
        else if (block.kind === 'bullets') served.push(...block.items);
        else if (block.kind === 'runs') served.push(researchRunsText(block.runs));
      }
    }
    for (const line of stored) {
      expect(served).toContain(line);
    }
  });

  it('serves each of the 11 source addresses as a real anchor', () => {
    // Rule 13 requires a filing body to be named AND linked at its source, and
    // rule 5 requires a citation to be reachable by address. A link that only
    // appears once the app has run is neither.
    const hrefs = (guide.sourceRuns ?? [])
      .flat()
      .filter((run) => run.kind === 'externalLink')
      .map((run) => (run as { href: string }).href);
    expect(hrefs).toHaveLength(11);
    for (const href of hrefs) {
      expect(html).toContain(`<a href="${href}">`);
    }
    // Every internal link is served as a real anchor too, for the same reason: guide 1's
    // forward link to guide 2 is a citation of our own writing and rule 5 binds it the
    // same way. Counted from the piece rather than hard-coded, so adding a link to a
    // later guide does not need this number edited.
    const internal = [...(guide.intro ?? []), ...guide.sections.flatMap((s) => s.blocks)]
      .flatMap((block) => (block.kind === 'paragraph' ? block.runs : []))
      .filter((run) => run.kind === 'internalLink');
    expect(internal).toHaveLength(1);
    for (const run of internal) {
      expect(html).toContain(`<a href="${(run as { href: string }).href}">`);
    }
    // 2 editor-selected Related reading links join the return, source, and
    // existing forward links below the site's top bar.
    const pageBody = html.slice(html.indexOf('<main'));
    expect(pageBody.match(/href="/g)).toHaveLength(2 + hrefs.length + internal.length + 2);
    expect(snapshot.links).toEqual([{ label: 'Back to Research & reports', href: '/blog' }]);
  });

  it('prints no piece number anywhere in the served page', () => {
    for (const banned of ['piece 1', 'Piece 1', 'PIECE 1', '1 of 5']) {
      expect(html).not.toContain(banned);
    }
  });

  it('states no figure of its own', () => {
    // Trailing punctuation is trimmed on both sides: a statute cite reads
    // "10A.105." in the sentence and "10A.105" as the anchor's own words, and the
    // full stop between them is not a figure.
    const figures = (text: string) =>
      (text.match(/\d[\d,.]*/g) ?? []).map((token) => token.replace(/[.,]+$/, ''));
    const storedText = [
      guide.title,
      pieceMastheadLine(guide),
      guide.set!.name,
      ...(guide.intro ?? []).map((block) =>
        block.kind === 'paragraph' ? researchRunsText(block.runs) : '',
      ),
      ...guide.sections.flatMap((section) => [
        section.heading,
        ...section.blocks.flatMap((block) => {
          if (block.kind === 'paragraph') return [researchRunsText(block.runs)];
          if (block.kind === 'bullets') return block.items.map(researchRunsText);
          return [];
        }),
      ]),
      ...(guide.sourceRuns ?? []).map(researchRunsText),
    ].join(' ');
    const stored = new Set(figures(storedText));
    const served = figures(visibleText(html));
    expect(served.length).toBeGreaterThan(20);
    expect(served.filter((number) => !stored.has(number))).toEqual([]);
  });
});

describe('the /blog page snapshot links to its visible groups and Short posts archive', () => {
  const pieces = publishedResearch();
  const snapshot = readPageSnapshot(pieces);
  const html = renderPageSnapshot(snapshot);

  it('puts articles before reports, debates and guides without duplicating a piece', () => {
    const records = snapshot.records ?? [];
    const articlePaths = newestShortPosts(pieces).slice(0, 3).map(piecePath);
    expect(records.slice(0, 3).map((record) => record.href)).toEqual(articlePaths);
    const reportIndex = records.findIndex(
      (record) => record.href === '/blog/research/the-money-only-goes-one-way',
    );
    const debateIndex = records.findIndex(
      (record) => record.href === '/blog/events/forward-debate-2026',
    );
    const guideIndex = records.findIndex((record) => record.href.startsWith('/blog/guides/'));
    expect(reportIndex).toBe(3);
    expect(debateIndex).toBeGreaterThan(reportIndex);
    expect(guideIndex).toBeGreaterThan(debateIndex);
    expect(new Set(records.map((record) => record.href)).size).toBe(records.length);
    const debate = records[debateIndex];
    expect(debate.detail).toContain('October 15, 2026');
    expect(debate.detail).not.toMatch(
      /Past event|Thursday|6–8 PM CDT|Riverside Terrace|Free admission/,
    );
    expect(snapshot.links?.slice(0, 4)).toEqual([
      { label: 'All articles', href: '/blog/short-posts' },
      { label: 'All research reports', href: '/blog/research' },
      { label: 'All debates and recordings', href: '/blog/events' },
      { label: 'All guides', href: '/blog/guides' },
    ]);
  });

  it('names the page the way the loaded page names it, then its note', () => {
    // The loaded page shows no title and carries its name on a visually hidden
    // `h1`; the served document has to say the same thing, or a crawler reads a
    // heading no reader ever sees.
    expect(snapshot.heading).toBe(READ_PAGE_NAME);
    expect(snapshot.body).toEqual([READ_PAGE_INTRO]);
  });

  it('links the newest 3 Short posts and lets readers reach older posts through the archive', () => {
    expect(pieces.length).toBeGreaterThan(1);
    const newest = new Set(newestShortPosts().map((piece) => piece.slug));
    const visible = pieces.filter(
      (piece) => piece.format !== 'short-post' || newest.has(piece.slug),
    );
    expect(snapshot.records).toHaveLength(visible.length + PUBLISHED_EVENTS.length);
    for (const piece of pieces.filter((piece) => !visible.includes(piece))) {
      expect(html).not.toContain(`href="${piecePath(piece)}"`);
    }
    expect(html).toContain('href="/blog/short-posts"');
    for (const piece of visible) {
      // Each piece's own folder, from the one function that decides it.
      expect(html).toContain(`href="${piecePath(piece)}"`);
      expect(html).toContain(piece.title);
      if (piece.dek) expect(html).toContain(piece.dek.replace(/'/g, '&#39;'));
    }
  });

  it('lists both kinds, each with the quiet line its card draws', () => {
    const research = pieces.find((piece) => piece.traits.research)!;
    const guide = pieces.find((piece) => !piece.traits.research)!;
    // One card shape: minutes for both, then the day a research piece was
    // published or the month a guide was written.
    expect(html).toContain(pieceCardMetaLine(research));
    expect(html).toContain(pieceCardMetaLine(guide));
    expect(pieceCardMetaLine(research)).toContain(
      `PUBLISHED ${isoDateCommaCapsLabel(research.publishedOn)}`,
    );
    expect(pieceCardMetaLine(guide)).toContain(`${pieceReadingMinutes(guide)} MIN`);
    expect(html).toContain(`href="/blog/guides/${guide.slug}"`);
  });

  it('names a guide\u2019s set on its row, the way the card does', () => {
    const guide = pieces.find((piece) => piece.set && !piece.traits.research)!;
    expect(html).toContain(guide.set!.name);
    // The set's name and never its position in it (\u00a72.12).
    expect(html).not.toContain(`piece ${guide.set!.position}`);
  });

  it('says what the /blog page says when nothing is posted yet', () => {
    const empty = readPageSnapshot([], []);
    expect(empty.records).toEqual([]);
    expect(empty.body).toEqual([READ_PAGE_INTRO, READ_PAGE_EMPTY_TITLE, READ_PAGE_EMPTY_BODY]);
  });
});

describe('both screens keep reading the same registry the server reads', () => {
  // The screens need navigation and cannot be rendered here, so this is the
  // drift alarm in their place: the moment either grows its own copy of a
  // sentence, the served page and the drawn page can disagree and nothing else
  // would notice. It is the same guard the profile screens get above.
  it('the piece screen draws the piece’s stored runs, dek, dates and sources', () => {
    const source = readFileSync(
      join(HERE, '../../..', 'src/screens/redesign/ResearchScreen.tsx'),
      'utf8',
    );
    for (const call of [
      'InlineRuns',
      'piece.dek',
      'pieceMastheadLine(piece)',
      'piece.sources',
      'piece.sourceRuns',
      'piece.shortVersion',
      'piece.intro',
      'piece.topics',
      'section.blocks',
    ]) {
      expect(source).toContain(call);
    }
  });

  it('the /blog page screen draws the shared wording', () => {
    const source = readFileSync(
      join(HERE, '../../..', 'src/screens/redesign/ReadScreen.tsx'),
      'utf8',
    );
    for (const constant of [
      'READ_PAGE_NAME',
      'READ_PAGE_INTRO',
      'READ_PAGE_EMPTY_TITLE',
      'READ_PAGE_EMPTY_BODY',
    ]) {
      expect(source).toContain(constant);
    }
    // The wording lives in one place now, so a literal copy is the regression.
    expect(source).not.toContain('Our own research, in plain language');
  });
});

/**
 * The money section's 4 snapshots (issue #1812). Every test below is one way a
 * served figure could become a published falsehood about a named organisation,
 * which is what `.claude/rules/grounded-answers.md` rule 12 exists to stop.
 *
 * The committee screens need navigation and cannot be rendered here, the same
 * limit the legislator profile and the piece screen hit above. So the guarantee
 * is the same 2-part one: every served sentence IS the output of the helper the
 * screen calls, and a drift alarm at the end fails if a screen stops calling it.
 */
describe('the money landing serves the section’s own words and a live count', () => {
  const snapshot = moneyLandingPageSnapshot({
    registerFilerCount: 1603,
    filesLastCopiedAt: '2026-08-12T02:54:22.402100Z',
    paymentCopiedAt: {
      contributions: '2026-08-12T02:54:22.402100Z',
      expenditures: '2026-08-12T02:54:22.402100Z',
      independentExpenditures: '2026-08-12T02:54:22.402100Z',
    },
    registerLastCopiedAt: '2026-08-11T22:10:00Z',
    lobbyingFilesLastCopiedAt: '2026-09-13T18:00:00Z',
    registeredLobbyists: 1665,
    filings: {
      state: 'reported',
      orderedBy: 'filed_date_then_period_end',
      newestPeriod: { periodEnd: '2026-07-20', filingCount: 1203 },
      filings: [
        {
          registrationNumber: '41326',
          filerName: 'Jane Fonda Climate PAC',
          reportName: '2026 Pre-Primary Report',
          periodStart: '2026-01-01',
          periodEnd: '2026-07-20',
          filedDate: '2026-08-11',
        },
      ],
    },
  });
  const text = visibleText(renderPageSnapshot(snapshot));

  it('draws its heading and its one sentence from the shared wording', () => {
    expect(snapshot.heading).toBe(MONEY_LANDING_HEADING);
    expect(snapshot.body).toEqual([MONEY_LANDING_SUBTITLE]);
  });

  it('links every indexable lane the loaded page links', () => {
    expect(snapshot.records?.map((record) => record.href)).toEqual([
      '/legislators?tab=money',
      '/money/committees',
      '/money/races',
      '/money/outside-spending',
      '/money/lobbying',
    ]);
    expect(snapshot.records?.slice(2, 4)).toEqual([
      {
        label: MONEY_LANE_BY_RACE.title,
        detail: MONEY_LANE_BY_RACE.body,
        href: '/money/races',
      },
      {
        label: MONEY_LANE_OUTSIDE_SPENDING.title,
        detail: MONEY_LANE_OUTSIDE_SPENDING.body,
        href: '/money/outside-spending',
      },
    ]);
  });

  // A pasted count is how this page once said 1,336 filers on a day the register
  // held 1,603, so the number has to arrive from the request that drew it.
  it('counts the register from what was served, not from a constant', () => {
    expect(text).toContain('1,603 REGISTERED FILERS');
    const unserved = moneyLandingPageSnapshot({
      registerFilerCount: null,
      filesLastCopiedAt: null,
    });
    expect(visibleText(renderPageSnapshot(unserved))).not.toContain('REGISTERED FILERS');
  });

  it('keeps the campaign and lobbying copy dates separate', () => {
    expect(text).toContain('Sources and copy dates');
    expect(text).toContain(
      `Campaign payment files last copied: ${centralDateLabel('2026-08-12T02:54:22.402100Z')}`,
    );
    expect(text).toContain(
      `Committee register and report totals last copied: ${centralDateLabel('2026-08-11T22:10:00Z')}`,
    );
    expect(text).toContain('Lobbying files last copied: Sep 13, 2026');
    expect(text).toContain('The copy date is when Alethical obtained the source');
    expect(text).toContain(
      'Financial totals and individual payment records can have different coverage',
    );
    expect(text).toContain('1,665 REGISTERED LOBBYISTS');
    expect(text).not.toContain('REGISTERED TODAY');
  });

  it('says what the record does not cover, in the same words the page draws', () => {
    for (const line of MONEY_LANDING_RECORD_DOES_NOT_COVER) {
      expect(text).toContain(line);
    }
  });

  it('orders navigation, research, sources, limits and recently filed reports', () => {
    const html = renderPageSnapshot(snapshot);
    const positions = [
      'class="ps-records"',
      '<h2>RESEARCH</h2>',
      '<h2>Sources and copy dates</h2>',
      '<h2>Limits of the campaign records</h2>',
      '<h2>Recently filed reports</h2>',
    ].map((marker) => html.indexOf(marker));
    expect(positions.every((position) => position >= 0)).toBe(true);
    expect(positions).toEqual([...positions].sort((a, b) => a - b));
    expect(html.match(/<hr \/>/g)).toHaveLength(3);
    expect(text).toContain(`PUBLISHED ${isoDateCapsLabel(MONEY_ONLY_GOES_ONE_WAY.publishedOn)}`);
    expect(text).not.toContain('RECORDS THROUGH');
    expect(text).toContain('Latest completed period: 1,203 reports cover through Jul 20, 2026');
    expect(text).not.toContain('Never by amount');
  });

  it('keeps source links in a closed native disclosure, with both candidate links explained', () => {
    const html = renderPageSnapshot(snapshot);
    expect(html).toContain('<details><summary>View source links</summary>');
    expect(html).not.toContain('<details open');
    expect(
      html.match(
        /href="https:\/\/cfb\.mn\.gov\/reports-and-data\/viewers\/campaign-finance\/candidates\/"/g,
      ),
    ).toHaveLength(2);
    expect(html).toContain('target="_blank" rel="noopener noreferrer">Candidate reports</a>');
    expect(html).toContain('target="_blank" rel="noopener noreferrer">candidate committees</a>');
    expect(html).not.toContain(
      'href="https://cfb.mn.gov/reports-and-data/viewers/campaign-finance/"',
    );
  });

  it('links the whole report row, including its actual filing date', () => {
    const html = renderPageSnapshot(snapshot);
    expect(html).toContain(
      '<a href="/money/committees/jane-fonda-climate-pac-41326"><span class="ps-record-label">Jane Fonda Climate PAC</span><span class="ps-record-detail">2026 Pre-Primary Report · covers Jan 1, 2026 – Jul 20, 2026 · Filed Aug 11, 2026</span></a>',
    );
  });

  it('keeps the reports section absent when no report rows are served', () => {
    const empty = renderPageSnapshot(
      moneyLandingPageSnapshot({
        registerFilerCount: null,
        filesLastCopiedAt: null,
        filings: {
          state: 'reported',
          orderedBy: 'period_end',
          newestPeriod: { periodEnd: '2026-07-20', filingCount: 1203 },
          filings: [],
        },
      }),
    );
    expect(empty).not.toContain('Recently filed reports');
    expect(empty).not.toContain('Latest completed period:');
  });

  it('does not invent copy dates, filing dates, research or report counts when absent', () => {
    const empty = renderPageSnapshot(
      moneyLandingPageSnapshot(
        {
          registerFilerCount: null,
          filesLastCopiedAt: null,
          lobbyingFilesLastCopiedAt: null,
          filings: {
            state: 'reported',
            orderedBy: 'period_end',
            newestPeriod: null,
            filings: [
              {
                registrationNumber: null,
                filerName: 'Undated filer',
                reportName: 'Annual report',
                periodStart: null,
                periodEnd: '2025-12-31',
                filedDate: null,
              },
            ],
          },
        },
        [],
      ),
    );
    expect(empty).toContain('Nothing is published yet');
    expect(empty).not.toContain('files last copied:');
    expect(empty).not.toContain('Filed Dec 31');
    expect(empty).not.toContain('Latest completed period:');
    expect(empty).not.toContain('0 pieces');
  });

  // No lane counts money and the landing shows no amount at all (campaign money
  // IA §04). The $200 naming threshold in the gaps list is a rule, not a figure.
  it('prints no money amount anywhere', () => {
    expect(text).not.toMatch(/\$[\d,]+\.\d{2}/);
  });
});

describe('the outside-spending snapshot serves the browse page meaning', () => {
  const page = {
    state: 'reported' as const,
    about: null,
    spender: null,
    year: null,
    sort: 'newest' as const,
    rows: [],
    pageNumber: 1,
    pageSize: 50,
    totalRows: 41130,
    hasMore: true,
    figures: {
      rowCount: 41130,
      rowsMissingAnAmount: 0,
      amountTotal: '178579449.6700',
      supportingCount: 31718,
      supportingAmount: '140000000.00',
      opposingCount: 9412,
      opposingAmount: '38579449.67',
      directionNotRecordedCount: 0,
      directionNotRecordedAmount: '0',
      inKindCount: 1065,
      firstYear: 2015,
      lastYear: 2026,
      committeeCount: 1131,
      spenderCount: 250,
      committeesNotLinkable: 340,
    },
    sourceUrl: OUTSIDE_DOWNLOADS,
    fetchedAt: '2026-09-01T12:00:00Z',
  };
  const snapshot = outsideSpendingPageSnapshot(page);
  const html = renderPageSnapshot(snapshot);
  const text = visibleText(html);

  it('uses the loaded browse page introduction, overview, explanations and source', () => {
    expect(snapshot.subheading).toBe(OUTSIDE_BROWSE_INTRO);
    expect(text).toContain('2015 through 2026');
    expect(text).toContain(formatMoney(page.figures.amountTotal));
    expect(text).toContain('41,130 payment records');
    expect(text).toContain(OUTSIDE_BROWSE_SCOPE);
    expect(text).toContain(HOW_TO_READ_OUTSIDE);
    expect(text).toContain(OUTSIDE_LIMITS);
    expect(text).toContain(OUTSIDE_OUTCOMES);
    expect(text).toContain(
      'On the state’s download page, choose ‘All’ under ‘Itemized independent expenditures of over $200’',
    );
    expect(text).toContain('Records copied Sep 1, 2026');
    expect(html).toContain(`href="${OUTSIDE_DOWNLOADS}"`);
    expect(text).not.toContain('Open search for a group or committee');
    expect(text).not.toContain('Not in this record');
  });

  it('links the 2 real browsing choices without inventing a name or a subject total', () => {
    expect(snapshot.records).toBeUndefined();
    expect(snapshot.links).toEqual([
      { label: 'Who spent?', href: '/money/outside-spending?browse=groups' },
      {
        label: 'Who was supported or opposed?',
        href: '/money/outside-spending?browse=committees',
      },
      { label: MONEY_LANDING_HEADING, href: '/money' },
    ]);
    expect(html).not.toContain('/money/search');
    expect(html).not.toContain('/money/committees?kind=');
  });

  it('does not invent a source-copy date when none was served', () => {
    const undated = renderPageSnapshot(outsideSpendingPageSnapshot({ ...page, fetchedAt: null }));
    expect(undated).not.toContain('Records copied');
  });
});

describe('the register serves an ordinary link per filer, on numbered pages', () => {
  const rows = [
    {
      registration_number: '41326',
      name: 'Jane Fonda Climate PAC',
      kind: 'political_committee_or_fund',
      sub_type: 'PC',
      office: null,
      district: null,
      termination_date: null,
    },
    {
      registration_number: '18833',
      name: 'Smith, Andrew House Committee',
      kind: 'candidate_committee',
      sub_type: null,
      office: 'House',
      district: '12A',
      termination_date: '2026-07-28',
    },
  ];
  const snapshot = committeeDirectoryPageSnapshot(
    rows,
    { listTotal: 1603, registerTotal: 1603, asOf: '2026-08-12' },
    12,
    50,
  );
  const html = renderPageSnapshot(snapshot);

  // The whole defect this fixes: Google states it does not press buttons, so
  // behind the old "Show more" the other 1,553 filers had no link at all.
  it('gives every row on the page a real anchor at its own address', () => {
    expect(snapshot.records?.map((record) => record.href)).toEqual([
      '/money/committees/jane-fonda-climate-pac-41326',
      '/money/committees/smith-andrew-house-committee-18833',
    ]);
    expect(html).toContain('href="/money/committees/jane-fonda-climate-pac-41326"');
  });

  it('builds each address with the same slug rule the router reads', () => {
    for (const row of rows) {
      expect(
        snapshot.records?.some((record) =>
          record.href.endsWith(committeeSlug(row.name, row.registration_number)),
        ),
      ).toBe(true);
    }
  });

  // Previous and Next are the only page links: /sitemap.xml names every numbered
  // page of the register, so no numbered link is needed to reach a deep one.
  it('carries previous and next links and no numbered page links', () => {
    const hrefs = snapshot.links.map((link) => link.href);
    expect(hrefs).toContain('/money/committees?page=11');
    expect(hrefs).toContain('/money/committees?page=13');
    expect(hrefs).toContain('/money');
    expect(snapshot.links.filter((link) => /^Page \d+$/.test(link.label))).toEqual([]);
  });

  it('names which rows of the register this page holds', () => {
    expect(visibleText(html)).toContain('Showing 551–552 of 1,603 registered filers');
  });

  // No row carries an amount and nothing here sorts by one: these filers file to
  // different calendars, so 2 figures side by side would set one period against
  // another (rule 12; design doc §7).
  it('puts no money on a list of many committees', () => {
    expect(visibleText(html)).not.toMatch(/\$[\d,]+\.\d{2}/);
  });

  it('states the register’s own size and its own date', () => {
    expect(snapshot.subheading).toBe(registerCountLine(1603, '2026-08-12'));
  });
});

describe('a committee the register no longer lists, in the first response', () => {
  // D1 on #2344: kept from the 12 Aug copy after the Board dropped it, with no
  // termination date anywhere, so the page says only that, dated to both copies.
  const retained = committeePageSnapshot(
    {
      ...committeeFixture,
      register: {
        ...committeeFixture.register,
        termination_date: null,
        as_of: '2026-09-23',
        retained: true,
        copied_on: '2026-08-12',
      },
    },
    '41326',
    { confirmedFor: null },
  );
  const text = visibleText(renderPageSnapshot(retained));

  it('carries the chip and the note, and never a made-up closing date', () => {
    expect(retained.subheading).toContain('No longer on the register');
    expect(text).toContain(
      'The Board’s register, as we copied it on Sep 23, 2026, no longer lists this committee, ' +
        'and the Board gives no termination date. The figures here are from our earlier copy, ' +
        'taken Aug 12, 2026, and are kept as they were.',
    );
    expect(text).not.toContain('CLOSED');
    expect(text).not.toContain('terminated on');
  });

  it('shows the CLOSED chip instead once the Board supplies a date', () => {
    const dated = committeePageSnapshot(
      {
        ...committeeFixture,
        register: {
          ...committeeFixture.register,
          termination_date: '2026-08-19',
          as_of: '2026-09-23',
          retained: true,
          copied_on: '2026-08-12',
        },
      },
      '41326',
      { confirmedFor: null },
    );
    expect(dated.subheading).toContain('Closed Aug 19, 2026');
    expect(dated.subheading).not.toContain('No longer on the register');
    expect(visibleText(renderPageSnapshot(dated))).not.toContain('gives no termination date');
  });
});

describe('a committee’s record in the first response', () => {
  const snapshot = committeePageSnapshot(committeeFixture, '41326', { confirmedFor: null });
  const html = renderPageSnapshot(snapshot);
  const text = visibleText(html);
  const split = committeeFixture.split;
  const moneyOut = committeeFixture.money_out;

  it('is headed by the register’s own name and its registration number', () => {
    expect(snapshot.backLink).toEqual({
      label: 'Back to Campaign finance and lobbying',
      href: '/money',
    });
    expect(snapshot.heading).toBe('Jane Fonda Climate PAC');
    // Reads 'Political committee', not the register's broad 3-way kind: this fixture is
    // a `PC` filer and issue #1694 spells out all 6 of the Board's finer codes. The
    // served line proves the finer label reaches the first response and not only the
    // running app, which is what a search engine and a reader with no JavaScript get.
    // The register's own broad kind now follows, because the finer label and the
    // register's kind differ for the first time on this fixture. That clause was
    // suppressed before only because they were the same string. Same shape a caucus
    // page already serves: the finer kind, then what the register files it as.
    expect(snapshot.subheading).toBe(
      'Political committee · REG 41326 · Registered as: political committee or fund',
    );
  });

  // The drawn page puts the kind above the title and the registered-for line
  // below it. On one served line "Political committee or fund · Kind as
  // registered: political committee or fund" reads as a stutter.
  it('says the register’s kind once, and the seat when there is one', () => {
    expect(committeePageSnapshot(committeeEmptyYearFixture, '18173').subheading).toBe(
      'Candidate committee · REG 18173 · Registered for House District 49A',
    );
  });

  // Rule 12's first requirement: the total the committee reported and the
  // donations we can list with a name are different figures, and both are shown.
  it('shows the reported total AND the named total, and never subtracts them', () => {
    expect(text).toContain(formatMoney(split.reported_total));
    expect(text).toContain(formatMoney(split.named_total));
    expect(text).toContain(formatMoney(split.unnamed_total));
    // Beside 2 contribution figures the served text carries the chart's own defining
    // sentences, which is rule 12's requirement that a page say what separates them. The
    // donut is not served, so its opening sentence describes nothing here and stays out.
    expect(text).toContain(dekText(namedMoneyDefinition(false)));
    expect(text).not.toContain(unnamedMoneyExplanation(false));
    expect(text).not.toContain('Shares of the contributions this committee reported');
  });

  // Approved 11 Sep 2026: the money-out section is the filing's own figure
  // alone, so the first response carries the same and nothing of ours beside it.
  it('prints money out as the filing’s Expenditures figure and nothing else', () => {
    expect(text).toContain(`${MONEY_OUT_REPORTED_LABEL}: ${formatMoney(moneyOut.reported_total)}`);
    expect(text).not.toContain('spent');
    expect(text).not.toContain('Payments we can list');
    expect(text).not.toContain('never subtract');
    expect(text).not.toContain('Given to other campaigns');
    expect(text).not.toContain('Minnesota’s list of payments out');
    expect(text).not.toContain(formatMoney(moneyOut.itemized_payment_total) + ' · ');
  });

  it('links the money-in source to the Board’s downloads page, never the download itself', () => {
    const link = (snapshot.links ?? []).find((entry) => entry.label === NAMED_DONATIONS_LINK_LABEL);
    expect(link?.href).toBe(
      'https://cfb.mn.gov/reports-and-data/self-help/data-downloads/campaign-finance/',
    );
    expect(html).not.toContain('?download=');
  });

  // Ruled 1 Sep 2026 (#1924): the payment count comes off both named figures, because
  // the list below the cards already prints it and one fact at 2 levels of a page is
  // the repetition excluded by the approved copy. Asserted on the prose lines rather than on the page
  // text, and that distinction is the point of the test: this fixture's category row
  // carries "3 payments" legitimately, the same number the money-out figure used to
  // repeat, so a page-wide search cannot tell the removal from the survivor.
  const proseLines = (heading: string) =>
    (snapshot.sections ?? [])
      .filter((section) => section.heading === heading)
      .flatMap((section) => section.blocks ?? [])
      .flatMap((block) => (block.kind === 'prose' ? block.lines : []));

  it('prints no payment count beside either named figure', () => {
    expect(split.named_payments).toBe(5);
    expect(moneyOut.itemized_payments).toBe(3);
    expect(proseLines('Money in')).not.toContain('5 payments');
    expect(proseLines('Money out')).not.toContain('3 payments');
  });

  // A non-donation receipt row's count is that row's own fact, so it stays — except on
  // a `Miscellaneous` row, which is not drawn at all, and its heading goes with it
  // (approved 11 Sep 2026). The fixture carries no receipt rows of its own.
  it('counts the payments on a non-donation receipt row, and hides a Miscellaneous one', () => {
    const withReceipts = (rows: { receipt_type: string; total: string; payments: number }[]) =>
      visibleText(
        renderPageSnapshot(
          committeePageSnapshot(
            {
              ...committeeFixture,
              money_in: { ...committeeFixture.money_in, other_receipts: rows },
            },
            '41326',
          ),
        ),
      );
    const subsidy = withReceipts([
      { receipt_type: 'Public Subsidy', total: '3000.00', payments: 1 },
      { receipt_type: 'Miscellaneous', total: '375.00', payments: 1 },
    ]);
    expect(subsidy).toContain('Not a contribution');
    expect(subsidy).toContain('Public Subsidy · $3,000 · 1 payment');
    expect(subsidy).not.toContain('Miscellaneous');
    const onlyMisc = withReceipts([
      { receipt_type: 'Miscellaneous', total: '375.00', payments: 1 },
    ]);
    expect(onlyMisc).not.toContain('Not a contribution');
    expect(onlyMisc).not.toContain('$375');
  });

  it('dates report totals on the payment-list text view too', () => {
    const dated = committeePaymentsPageSnapshot(
      { ...committeeFixture, filings_copied_at: '2026-08-11T12:00:00Z' },
      '41326',
      { state: 'reported', rows: [], totalPayments: 0 },
      'gave',
    );
    expect(visibleText(renderPageSnapshot(dated))).toContain(
      'Report totals copied Aug 11, 2026. This is a copy date, not a reporting period.',
    );
  });

  it('prints the report source copy date separately from the coverage period', () => {
    const dated = committeePageSnapshot(
      { ...committeeFixture, filings_copied_at: '2026-08-11T12:00:00Z' },
      '41326',
    );
    const datedText = visibleText(renderPageSnapshot(dated));
    expect(datedText).toContain('report totals copied Aug 11, 2026.');
    expect(datedText).toContain('These are copy dates, not reporting periods.');
    expect(datedText).not.toContain('The report totals were copied separately.');
  });

  it('separates the filing period from the payment files download date', () => {
    expect(text).toContain(coveredPeriodLine(split.reported_through, '2026-01-01'));
    expect(text).toContain(centralDateLabel(committeeFixture.fetched_at));
    expect(text).toContain('Minnesota’s payment files');
    expect(text).toContain('The report totals were copied separately');
    expect(text).not.toContain('Checked against our copy of the Board’s files');
  });

  it('omits the redundant noncandidate ownership sentence without leaving an empty paragraph', () => {
    expect(snapshot.body).toEqual([]);
    expect(html).not.toContain('This record covers the political committee or fund named above');
    expect(html).not.toContain('<p class="ps-prose"></p>');
  });

  it('omits an unconfirmed candidate notice without adding a profile link', () => {
    const unconfirmed = committeePageSnapshot(committeeEmptyYearFixture, '18173', {
      confirmedFor: null,
    });
    expect(unconfirmed.body).toEqual([]);
    expect(unconfirmed.links.some((link) => link.href.startsWith('/legislators/'))).toBe(false);
    expect(renderPageSnapshot(unconfirmed)).not.toContain(
      'the committee’s name alone does not prove',
    );
  });

  it.each([
    ['party_unit', 'PAR', 'A party unit is not a candidate’s committee'],
    ['party_unit', 'CAU', 'A caucus committee is not a candidate’s committee'],
    ['political_committee_or_fund', 'BC', 'A ballot-question committee raises and spends'],
  ])('keeps the meaningful %s/%s ownership explanation', (kind, subType, explanation) => {
    const result = committeePageSnapshot(
      {
        ...committeeFixture,
        entity_sub_type: subType,
        register: { ...committeeFixture.register, kind },
      },
      '41326',
      { confirmedFor: null },
    );
    expect(renderPageSnapshot(result)).toContain(explanation);
  });

  it('uses a neutral gap when the separate ownership answer is missing', () => {
    const unavailable = committeePageSnapshot(committeeFixture, '41326');

    expect(unavailable.body).toEqual([CONFIRMATION_UNAVAILABLE_LINE]);
    expect(unavailable.links.some((link) => link.href?.startsWith('/legislators/'))).toBe(false);
    expect(unavailable.sections).toEqual(snapshot.sections);
  });

  it.each([undefined, null])(
    'ignores legacy ownership fields on the financial answer (%s)',
    (confirmedFor) => {
      const legacyMoney = {
        ...committeeFixture,
        confirmed_for: { slug: 'wrong-person', full_name: 'Wrong Person' },
      };
      const result = committeePageSnapshot(legacyMoney, '41326', { confirmedFor });

      expect(result.body).toEqual(
        confirmedFor === undefined ? [CONFIRMATION_UNAVAILABLE_LINE] : [],
      );
      expect(renderPageSnapshot(result)).not.toContain('Wrong Person');
      expect(result.links.some((link) => link.href?.startsWith('/legislators/'))).toBe(false);
    },
  );

  it('links once to receipts and expenditures, opening received payments for the selected year', () => {
    const hrefs = snapshot.links.map((link) => link.href);
    expect(snapshot.links.filter((link) => link.href.includes('/payments?'))).toEqual([
      {
        label: 'View receipts and expenditures',
        href: '/money/committees/jane-fonda-climate-pac-41326/payments?tab=gave&year=2026',
      },
    ]);
    expect(text).not.toContain('All received payments');
    expect(text).not.toContain('All expenditure payments');
    expect(hrefs).toContain('/money/committees/jane-fonda-climate-pac-41326?year=2026&tab=filings');
    expect(hrefs).toContain('/money/committees');
  });

  it('retains one downloads source because the first response has no outside-spending source card', () => {
    expect(snapshot.links.filter((link) => link.label === NAMED_DONATIONS_LINK_LABEL)).toHaveLength(
      1,
    );
    expect(html.match(/Minnesota’s campaign-finance downloads/g)).toHaveLength(1);
  });

  it('keeps donor choices on served committee section and year links, but not standalone payment links', () => {
    const chosen = committeePageSnapshot({ ...committeeFixture, year: 2025 }, '41326', {
      tab: 'filings',
      category: 'committees',
      sort: 'smallest',
    });
    const links = chosen.links.filter(
      (link) =>
        ['Campaign money', 'Filed reports'].includes(link.label) || link.label.startsWith('Year '),
    );
    for (const link of links) {
      const query = new URL(link.href, 'https://example.test').searchParams;
      expect(query.get('category')).toBe('committees');
      expect(query.get('sort')).toBe('smallest');
      if (link.label !== 'Campaign money') expect(query.get('tab')).toBe('filings');
    }
    expect(
      chosen.links.filter((link) => link.href.includes('/payments?')).map((link) => link.href),
    ).toEqual([]);
  });

  it.each(['filings', 'by'])('keeps the %s first response scoped to all years', (tab) => {
    const result = committeePageSnapshot(committeeFixture, '41326', { tab });
    const html = renderPageSnapshot(result);
    expect(result.sections?.map((section) => section.heading)).toEqual([
      tab === 'filings' ? 'Reports this committee has filed' : 'Independent spending',
    ]);
    expect(html).toContain(
      tab === 'filings' ? 'All years in our copy' : 'Payments from all years in the state’s file',
    );
    expect(html).toContain('The Board’s record for this committee');
    expect(html).not.toContain('>Money in<');
    expect(html).not.toContain('Money out');
    expect(html).not.toContain('Campaign finance figures in our copy start in 2015');
    expect(html).not.toContain('payment files copied');
    expect(html).not.toContain('No filed reports');
    expect(
      result.links.some(
        (link) => link.label.startsWith('Year ') || link.href.includes('/payments?'),
      ),
    ).toBe(false);
    expect(result.links.find((link) => link.label === 'Campaign money')?.href).toContain(
      'year=2026',
    );
  });

  it('materializes legacy Expenditures on served section links and respects explicit Individuals', () => {
    const legacy = committeePageSnapshot(committeeFixture, '41326', { tab: 'spent' });
    expect(legacy.links.find((link) => link.label === 'Filed reports')?.href).toContain(
      'category=expenditures',
    );
    const explicit = committeePageSnapshot(committeeFixture, '41326', {
      tab: 'spent',
      category: 'individuals',
    });
    expect(explicit.links.find((link) => link.label === 'Filed reports')?.href).not.toContain(
      'category=',
    );
    const year = explicit.links.find((link) => link.label.startsWith('Year '))!;
    expect(year.href).toContain('tab=gave');
  });

  it('names the first year in the initial All years response and retains the selected scope', () => {
    const committee = committeePageSnapshot(committeeFixture, '41326', { groupByYear: true });
    expect(committee.body).toContain('All years · Filing year 2026 shown first');
    expect(committee.links.find((link) => link.label === 'All years')?.href).toContain('year=all');
    expect(committee.links.find((link) => link.href.includes('/payments?'))?.href).toContain(
      'year=all',
    );
    const payments = committeePaymentsPageSnapshot(
      committeeFixture,
      '41326',
      { rows: [], totalPayments: 0, state: 'reported' },
      'spent',
      false,
      true,
    );
    expect(payments.body).toContain('All years · Filing year 2026 shown first');
    expect(payments.backLink?.href).toContain('tab=spent&year=all');
    expect(payments.links.find((link) => link.label === 'Year 2015')?.href).toContain(
      '/payments?tab=spent&year=2015',
    );
  });

  it('serves every campaign history year together and keeps the chosen year on the other links', () => {
    const older = committeePageSnapshot({ ...committeeFixture, year: 2025 }, '41326');
    expect(
      older.links
        .filter((link) =>
          ['View receipts and expenditures', 'Filed reports', 'Campaign money'].includes(
            link.label,
          ),
        )
        .every((link) => link.href.includes('year=2025')),
    ).toBe(true);
    expect(
      older.links.filter((link) => link.label.startsWith('Year ')).map((link) => link.label),
    ).toEqual(
      Array.from(
        { length: new Date().getFullYear() - 2015 + 1 },
        (_, index) => `Year ${new Date().getFullYear() - index}`,
      ),
    );
    expect(older.links.some((link) => link.label.includes('Earlier years'))).toBe(false);
    for (const yearLink of older.links.filter((link) => link.label.startsWith('Year '))) {
      const option = yearLink.label.slice('Year '.length);
      expect(new URL(yearLink.href, 'https://example.test').searchParams.get('year')).toBe(option);
    }
    const historical = committeePageSnapshot({ ...committeeFixture, year: 2017 }, '41326');
    expect(historical.links.find((link) => link.label === 'Year 2017')?.href).toContain(
      'year=2017',
    );
  });

  /**
   * The crossing from a committee record to its confirmed member has to be in the
   * FIRST response, not only once the app runs: a search engine, a reader with a
   * broken script and a shared link all see this one and nothing else (#1809's
   * finding, that 1,553 of 1,603 committee pages had no link anywhere on the site).
   */
  it('serves the confirmed member’s sentence and a real link to their money', () => {
    const confirmed = committeePageSnapshot(committeeFixture, '41326', {
      confirmedFor: {
        legislatorId: 'melissa-id',
        slug: 'melissa-hortman',
        fullName: 'Melissa Hortman',
        checked: null,
      },
    });
    expect(confirmed.body).toEqual([
      whoseCommitteeText('political_committee_or_fund', 'PC', {
        slug: 'melissa-hortman',
        fullName: 'Melissa Hortman',
      }),
    ]);
    // Asserted on the served prose specifically, not on the whole page: the link
    // label below also carries her name, so a body check that only looked for the
    // name would pass with the sentence gone.
    expect(visibleText(renderPageSnapshot(confirmed))).toContain(
      'A person at Alethical checked Minnesota’s records',
    );
    expect(confirmed.links[0]).toEqual({
      label: 'See Melissa Hortman’s campaign money',
      href: '/legislators/melissa-hortman?tab=money&year=2026',
    });
    expect(renderPageSnapshot(confirmed)).toContain(
      'href="/legislators/melissa-hortman?tab=money&amp;year=2026"',
    );
  });

  it('adds no member link when nobody has confirmed one', () => {
    expect(snapshot.links.some((link) => (link.href ?? '').startsWith('/legislators/'))).toBe(
      false,
    );
  });

  /**
   * Rule 11's arithmetic guard, the same one the published-piece snapshot gets:
   * a figure the layout worked out for itself reads to a reader as a filed fact.
   * Every amount in the served HTML has to be one the payload carries.
   */
  it('invents no money figure — every amount served is one the filing carries', () => {
    // Since #1924 a figure is whole dollars, so the old `\.\d{2}` pattern matched
    // nothing at all and this test passed on an empty list. Both shapes are matched
    // now — the ordinary whole-dollar one and the under-$1 one that keeps its cents —
    // which makes this stricter than it was, not looser.
    //
    // The 2 statutory thresholds are excluded by name. "$200" and "$500" are prose
    // about what Minnesota's law requires, not figures about this committee, and the
    // old pattern only skipped them by the accident of their having no cents.
    const statutoryThresholds = new Set(['$200', '$500']);
    const servedAmounts = [...text.matchAll(/\$[\d,]+(?:\.\d{2})?/g)]
      .map((match) => match[0])
      .filter((amount) => !statutoryThresholds.has(amount));
    const filed = new Set(
      [
        split.reported_total,
        split.named_total,
        split.unnamed_total,
        split.named_in_kind_total,
        moneyOut.reported_total,
      ].map((value) => formatMoney(value)),
    );
    expect(servedAmounts.length).toBeGreaterThan(0);
    for (const amount of servedAmounts) expect(filed.has(amount)).toBe(true);
  });
});

describe('a committee-year with nothing filed', () => {
  const snapshot = committeePageSnapshot(committeeEmptyYearFixture, '18173');
  const text = visibleText(renderPageSnapshot(snapshot));

  // Missing is "Not reported"; a verified zero is "0". Collapsing the two would
  // invent a fact about a named organisation (rule 12).
  it('reads "Not reported" and never prints a figure it does not hold', () => {
    expect(text).toContain(EMPTY_YEAR_VALUE);
    expect(text).not.toContain('$0.00');
    expect(text).toContain(uncoveredPeriodLine(2026));
  });

  it('still says what the record holds rather than serving an empty shell', () => {
    expect(snapshot.heading).toBe('Jackson, Carolyn C House Committee');
    expect(text).toContain('Figures from another year are not substituted');
    expect(text).toContain(MONEY_OUT_OFFICIAL_MISSING);
    expect(text).not.toContain('We do not hold a named-payments total');
    expect(text).not.toContain(MONEY_OUT_REPORTED_LABEL);
  });
});

describe('a filed zero is a number, not a gap', () => {
  const zeroed = {
    ...committeeFixture,
    split: {
      ...committeeFixture.split,
      reported_total: '0.0000',
      named_total: null,
      named_payments: null,
      named_cash_total: null,
      named_in_kind_total: '0.0000',
      unnamed_total: null,
    },
    money_in: { ...committeeFixture.money_in, state: 'not_reported' },
  };
  const text = visibleText(renderPageSnapshot(committeePageSnapshot(zeroed, '41326')));

  it('draws the filed zero as a figure, with the filing’s own sentence for it', () => {
    // Whole dollars since #1924, so a filed zero reads "$0" rather than "$0.00". It is
    // still a figure and not a gap, which is the point of the test: the label carries a
    // number, never the "Not reported" wording an absent total gets.
    expect(text).toContain(`${MONEY_IN_REPORTED_LABEL}: $0`);
    expect(text).not.toContain(`${MONEY_IN_REPORTED_LABEL}: Not reported`);
    expect(text).toContain(ZERO_REPORTED_NOTE);
  });

  it('never turns a missing total into a zero', () => {
    const missing = {
      ...committeeFixture,
      split: { ...committeeFixture.split, state: 'no_reported_total', reported_total: null },
      money_in: { ...committeeFixture.money_in, state: 'not_reported' },
      money_out: { ...committeeFixture.money_out, reported_total: null },
    };
    const missingText = visibleText(renderPageSnapshot(committeePageSnapshot(missing, '41326')));
    expect(missingText).toContain('Not reported');
    expect(missingText).not.toContain('Total of named payments');
    expect(missingText).toContain(MONEY_OUT_OFFICIAL_MISSING);
    expect(missingText).not.toContain(MONEY_OUT_REPORTED_LABEL);
  });
});

describe('copies of the totals and the payments taken on different days (#2344)', () => {
  // The server withholds the worked-out remainder when the live totals copy is not the
  // one the payment files were checked against, and serves both source figures with
  // their own dates. The first response must draw exactly that: both figures, the one
  // sentence saying why the comparison waits, and no non-itemized figure, no
  // percentage and no "not yet compared" note that only belongs under a drawn figure.
  const waiting = {
    ...committeeFixture,
    split: { ...committeeFixture.split, state: 'generations_differ', unnamed_total: null },
  };
  const text = visibleText(renderPageSnapshot(committeePageSnapshot(waiting, '41326')));
  const split = committeeFixture.split;

  it('serves the waiting sentence, word for word, once', () => {
    const sentence = splitExplanation('generations_differ') ?? '';
    expect(sentence).not.toBe('');
    expect(text).toContain(sentence);
    expect(text.split(sentence).length - 1).toBe(1);
  });

  it('keeps both source figures and withholds only the worked-out one', () => {
    expect(text).toContain(`${MONEY_IN_REPORTED_LABEL}: ${formatMoney(split.reported_total)}`);
    expect(text).toContain(formatMoney(split.named_total));
    expect(text).not.toContain(MONEY_IN_UNNAMED_LABEL);
    expect(text).not.toContain(formatMoney(split.unnamed_total));
    expect(text).not.toContain(statedSplitNote('not_checked') ?? '');
    expect(text).not.toMatch(/\d%/);
  });
});

describe('money-out source labels in the first response', () => {
  function outText(moneyOut: Parameters<typeof committeePageSnapshot>[0]['money_out']) {
    const snapshot = committeePageSnapshot({ ...committeeFixture, money_out: moneyOut }, '41326');
    return JSON.stringify(snapshot.sections?.find((section) => section.heading === 'Money out'));
  }

  it('keeps an official zero instead of replacing it with the named amount', () => {
    const text = outText({
      ...committeeFixture.money_out,
      reported_total: '0.0000',
      stated_spending_state: 'reader_unproven',
    });
    expect(text).toContain(`${MONEY_OUT_REPORTED_LABEL}: $0`);
    expect(text).not.toContain('Total of named payments');
    expect(text).toContain(MONEY_OUT_ZERO_NOTE);
    expect(text).not.toContain(MONEY_OUT_OFFICIAL_MISSING);
  });

  it.each(['reported', 'not_reported', 'unavailable'])(
    'shows no named figure when the official total is absent and the state is %s',
    (state) => {
      const text = outText({ ...committeeFixture.money_out, state, reported_total: null });
      expect(text).not.toContain('We do not hold a named-payments total');
      expect(text).toContain(MONEY_OUT_OFFICIAL_MISSING);
      expect(text).not.toContain('$');
      expect(text).not.toContain(MONEY_OUT_REPORTED_LABEL);
      expect(text).not.toContain('Total of named payments');
      expect(text).not.toContain('including goods and services');
    },
  );

  it('keeps a held official amount when the separate comparison is unproved', () => {
    const text = outText({
      ...committeeFixture.money_out,
      reported_total: '17307.4800',
      stated_spending_state: 'reader_unproven',
    });
    expect(text).toContain(`${MONEY_OUT_REPORTED_LABEL}: $17,307`);
    expect(text).not.toContain(MONEY_OUT_OFFICIAL_MISSING);
  });
});

describe('a committee’s full payments list in the first response', () => {
  const linkable = new Set<string>(committeePaymentsFixture.linkable_registration_numbers ?? []);
  // The same field mapping api/page.ts does, so the rows under test are the rows
  // the first response actually carries.
  const rows = committeePaymentsFixture.payments.map((row) =>
    receivedPaymentRow(
      {
        contributor: row.contributor,
        contributorRegistrationNumber: row.contributor_registration_number,
        contributorType: row.contributor_type,
        amount: row.amount,
        receivedOn: row.received_on,
        receiptType: row.receipt_type,
        inKind: row.in_kind,
      },
      linkable,
    ),
  );
  const snapshot = committeePaymentsPageSnapshot(
    committeeFixture,
    '41326',
    {
      state: committeePaymentsFixture.state,
      rows,
      totalPayments: committeePaymentsFixture.page.total_payments,
    },
    'gave',
  );
  const html = renderPageSnapshot(snapshot);
  const text = visibleText(html);

  it('serves every named payment the request returned', () => {
    expect(snapshot.sections?.[1]?.items).toHaveLength(committeePaymentsFixture.payments.length);
    for (const payment of committeePaymentsFixture.payments) {
      expect(text).toContain(payment.contributor);
      expect(text).toContain(formatMoney(payment.amount));
    }
  });

  it('gives each payment its own date, as the row draws it', () => {
    for (const payment of committeePaymentsFixture.payments) {
      expect(text).toContain(formatDay(payment.received_on));
    }
  });

  it('counts the list from what was served and says the naming rule', () => {
    expect(text).toContain(
      showingLine(rows.length, committeePaymentsFixture.page.total_payments, committeeFixture.year),
    );
    expect(text).toContain(listLinkNote('gave', false));
  });

  it('links back to the committee whose payments these are', () => {
    expect(snapshot.backLink).toEqual({
      label: 'Back to Jane Fonda Climate PAC',
      href: '/money/committees/jane-fonda-climate-pac-41326?tab=gave&year=2026',
    });
    expect(snapshot.links.map((link) => link.href)).toContain(
      '/money/committees/jane-fonda-climate-pac-41326?tab=gave&year=2026',
    );
  });

  // A registered filer opens its own committee page. An unregistered printed name
  // opens the exact-spelling payments lookup, under the 1 Sep 2026 matching rule
  // (#1331). The guard this test was written for still holds and is asserted
  // below: that destination is NOT a profile. It quotes the string it searched,
  // joins no 2 spellings, prints no total, and so cannot be read as a person.
  it('opens a committee page for a registered payer and a spelling lookup for a name', () => {
    const withCommittee = receivedPaymentRow(
      {
        contributor: 'Some Party Unit',
        contributorRegistrationNumber: '20982',
        contributorType: 'Committee',
        amount: '500.0000',
        receivedOn: '2026-07-09',
        receiptType: 'Contribution',
        inKind: 'No',
      },
      new Set(['20982']),
    );
    const linked = committeePaymentsPageSnapshot(
      committeeFixture,
      '41326',
      {
        state: 'reported',
        rows: [withCommittee],
        totalPayments: 1,
      },
      'gave',
    );
    expect(linked.sections?.[1]?.items?.[0].href).toBe('/money/committees/some-party-unit-20982');

    // The individual donors in the fixture carry no registration number at all,
    // so each opens the payments lookup for its own exact spelling and nothing
    // that looks like a person's page.
    const donorHrefs = snapshot.sections?.[1]?.items?.map((item) => item.href) ?? [];
    expect(donorHrefs.length).toBeGreaterThan(0);
    for (const href of donorHrefs) {
      expect(href).toMatch(/^\/money\/payments\?name=/);
      expect(href).toContain('role=contributor');
      // Never a profile-shaped address, which is what the old guard protected.
      expect(href).not.toMatch(/^\/money\/(people|donors|committees)\//);
    }
  });

  // Same list, other direction: every sentence on the page belongs to the money
  // going OUT, and the rows are payments rather than donations (#2038).
  it('names the payments-out view by its own words when the address asks for it', () => {
    const paidOut = committeePaymentsPageSnapshot(
      committeeFixture,
      '41326',
      {
        state: 'reported',
        rows: [
          madePaymentRow(
            {
              vendorName: 'Square Space',
              vendorCity: 'New York',
              vendorState: 'NY',
              affectedCommitteeName: null,
              affectedCommitteeRegistrationNumber: null,
              amount: '412.4900',
              paidOn: '2026-02-19',
              expenditureType: 'General Expenditure',
              purpose: 'Internet Access and Web Hosting: Website',
              inKind: 'No',
            },
            new Set<string>(),
          ),
        ],
        totalPayments: 1,
      },
      'spent',
    );

    // The heading names the committee as well as the direction (§28.7), and the
    // badge under it drops the name it would otherwise repeat.
    expect(paidOut.heading).toBe(paymentsTitle('spent', 'Jane Fonda Climate PAC'));
    expect(paidOut.heading).toContain('Jane Fonda Climate PAC');
    expect(paidOut.chips).toEqual(['REG 41326']);
    expect(paidOut.sections?.[1]?.heading).toBe(paymentsEyebrow('spent'));
    expect(visibleText(renderPageSnapshot(paidOut))).toContain('Square Space');
    expect(paidOut.heading).not.toBe(paymentsTitle('gave', 'Jane Fonda Climate PAC'));
  });

  it('says no PAYMENTS are named for an empty payments-out year, not no donors', () => {
    const empty = committeePaymentsPageSnapshot(
      committeeFixture,
      '41326',
      { state: 'not_reported', rows: [], totalPayments: null },
      'spent',
    );
    const text = visibleText(renderPageSnapshot(empty));

    expect(text).toContain(emptyListTitle('spent', 2026));
    expect(text).not.toContain(emptyListTitle('gave', 2026));
  });
});

describe('the money screens keep reading the helpers the server reads', () => {
  // The 3 screens need navigation and cannot be rendered here, so this is the
  // drift alarm in their place: the moment one grows its own copy of a sentence,
  // the served page and the drawn page can disagree and nothing else would
  // notice. Same guard the profile and piece screens get above.
  it('the committee page draws the same money sentences the snapshot serves', () => {
    // The page and the 2 money cards it draws, read together: the cards moved into
    // `MoneyCards.tsx` so the legislator profile draws the same ones, and a helper the
    // snapshot reads has to be read by one of the 2 files.
    const source = [
      'src/screens/redesign/CommitteeMoneyScreen.tsx',
      'src/components/campaignMoney/MoneyCards.tsx',
    ]
      .map((file) => readFileSync(join(HERE, '../../..', file), 'utf8'))
      .join('\n');
    for (const call of [
      'yearDisplayState',
      'whoseCommitteeText',
      'confirmedMemberLinkLabel',
      'committeeEyebrow',
      'registeredForLine',
      'unnamedMoneyExplanation',
      'coveredPeriodDetail',
      'recordCoverageLines',
      'moneyOutSummary',
      'centralDateLabel',
    ]) {
      expect(source).toContain(call);
    }
  });

  it('the payments page shapes its rows with the shared shapers', () => {
    const source = readFileSync(
      join(HERE, '../../..', 'src/screens/redesign/CommitteePaymentsScreen.tsx'),
      'utf8',
    );
    expect(source).toContain('receivedPaymentRow');
    expect(source).toContain('madePaymentRow');
    // A literal copy of the stand-in name is the regression this catches.
    expect(source).not.toContain("'Name not given in the filing'");
  });

  it('the register list and the landing draw the shared wording', () => {
    const list = readFileSync(
      join(HERE, '../../..', 'src/screens/redesign/CommitteeListScreen.tsx'),
      'utf8',
    );
    for (const call of ['committeeRowMeta', 'registerCountLine', 'committeeShowingLine']) {
      expect(list).toContain(call);
    }
    // Numbered pages, never a button Google will not press (§20.5 rule 2).
    expect(list).toContain('Pagination');
    expect(list).not.toContain('Show the next');

    const landing = readFileSync(
      join(HERE, '../../..', 'src/screens/redesign/MoneyLandingScreen.tsx'),
      'utf8',
    );
    for (const constant of [
      'MONEY_LANDING_HEADING',
      'MONEY_LANDING_SUBTITLE',
      'MONEY_LANE_COMMITTEES',
      'MONEY_LANE_LEGISLATORS',
      'MONEY_LANE_BY_RACE',
      'MONEY_LANE_OUTSIDE_SPENDING',
      'MONEY_SOURCES_PERIOD_NOTE',
    ]) {
      expect(landing).toContain(constant);
    }
    expect(landing).not.toContain('Follow the money<');
  });
});

describe('rendering', () => {
  it('serves the 3 Home tasks, the mail card, Research & reports and services', () => {
    const snapshot = homePageSnapshot();

    expect(snapshot.links).toEqual([]);
    expect(snapshot.sections?.map((section) => section.heading)).toEqual([
      'See the candidates where you live',
      'Campaign finance and lobbying',
      'Explore bills',
      'Upload political mail',
      'Research & reports',
      'Campaign services',
    ]);
    const html = renderPageSnapshot(snapshot);
    const body = html.slice(html.indexOf('<main'));
    const hrefs = [...body.matchAll(/href="([^"]+)"/g)].map((match) => match[1]);
    expect(hrefs).toEqual([
      '/candidates',
      '/money',
      '/bills',
      '/mail-upload',
      '/blog',
      '/blog/events/forward-debate-2026',
      '/blog/research/committee-officers-and-the-firms-they-pay',
      '/blog/research/the-money-only-goes-one-way',
      '/blog/sets/how-the-money-works',
      '/services',
    ]);
    for (const words of [
      '<span>Find candidates</span>',
      'Explore records',
      'Search bills',
      'See who paid for your mailer and what public records show about them',
      'Watch the debate',
      'Explore our services',
    ]) {
      expect(html).toContain(words);
    }
    // The candidate card has no supporting line: its title and button say it.
    expect(html).not.toContain('Find your ballot by address');
    expect(html).not.toContain('Search candidates');
    expect(html).not.toMatch(/by name or district/i);
    expect(html.match(/class="ph-task-body"/g)).toHaveLength(2);
    expect(html).not.toContain('Follow the money');
    expect(html).not.toContain('<form');
    // Each card is 1 link: no link or button inside another.
    expect(body).not.toMatch(/<a [^>]*>(?:(?!<\/a>)[\s\S])*<a /);
  });

  it('escapes every stored string it prints', () => {
    const hostile = billPageSnapshot({
      id: '94-2025-HF1',
      ai_analysis: {
        short_title: 'Guns & <script>alert("x")</script> Reform',
        summary: "It's a 5 < 6 rule",
      },
      official_url: 'https://example.test/?a=1&b="2"',
    });
    const html = renderPageSnapshot(hostile);
    expect(html).not.toContain('<script>');
    expect(html).toContain('Guns &amp; &lt;script&gt;');
    expect(html).toContain('It&#39;s a 5 &lt; 6 rule');
    expect(html).toContain('href="https://example.test/?a=1&amp;b=&quot;2&quot;"');
  });

  it('drops into the shell between its markers, leaving the rest untouched', () => {
    const shell = `<body><div id="root">${SNAPSHOT_MARKER_START}${SNAPSHOT_MARKER_END}</div></body>`;
    const filled = injectPageSnapshot(shell, '<p>hello</p>');
    expect(filled).toBe(
      `<body><div id="root">${SNAPSHOT_MARKER_START}<p>hello</p>${SNAPSHOT_MARKER_END}</div></body>`,
    );
    expect(() => injectPageSnapshot('<body></body>', '<p>hi</p>')).toThrow();
  });

  it('is inside the app’s mount point in the shipped shell, so React clears it on render', () => {
    const shell = readFileSync(join(HERE, '../../../public/index.html'), 'utf8');
    expect(shell).toContain(
      `<div id="root">${SNAPSHOT_MARKER_START}${renderPageSnapshot(homePageSnapshot())}${SNAPSHOT_MARKER_END}</div>`,
    );
    // The look ships with the shell, so no address pays for CSS of its own.
    expect(shell).toContain('id="alethical-page-snapshot"');
    expect(shell).toContain('.page-snapshot');
  });

  it('has an empty slot for the records the server read, after #root and before the bundle', () => {
    const shell = readFileSync(join(HERE, '../../../public/index.html'), 'utf8');

    // After the mount point so a 271 KB payload cannot delay the snapshot text,
    // and before the bundle so the block is there when the app runs (#1966).
    expect(shell).toContain(`${PAGE_DATA_MARKER_START}${PAGE_DATA_MARKER_END}`);
    expect(shell.indexOf('<div id="root">')).toBeLessThan(shell.indexOf(PAGE_DATA_MARKER_START));
    // `/` is served off the filesystem and never reaches api/page.ts, so the
    // shipped shell seeds nothing.
    expect(shell).not.toContain('id="alethical-page-data"');
  });
});

/**
 * Every posted guide, not just the first one. A guide's page is served before any
 * JavaScript runs, and that first response is what a search engine and a reader on
 * a slow connection get: `.claude/rules/grounded-answers.md` rule 1 needs its
 * citations present and rule 5 needs each one reachable by address. Guide 1 has its
 * own block above checking the shape; this checks the promise, on all of them, so
 * publishing a guide without its sentences or its links fails here.
 */
describe('every posted guide is served whole, before the app runs', () => {
  const guides = publishedResearch().filter((piece) => pieceKindLabel(piece) === 'Guide');

  it('posts more than one, or this block is checking nothing', () => {
    expect(guides.length).toBeGreaterThan(1);
  });

  it.each(guides.map((guide) => ({ slug: guide.slug, guide })))(
    'serves every sentence of $slug verbatim',
    ({ guide }) => {
      const snapshot = researchPageSnapshot(guide);
      const stored = [
        ...(guide.intro ?? []),
        ...guide.sections.flatMap((section) => section.blocks),
      ].flatMap((block) => {
        if (block.kind === 'paragraph') return [researchRunsText(block.runs)];
        if (block.kind === 'bullets') return block.items.map((item) => researchRunsText(item));
        return [];
      });
      const served: string[] = [...snapshot.body];
      for (const section of snapshot.sections ?? []) {
        for (const block of section.blocks ?? []) {
          if (block.kind === 'prose') served.push(...block.lines);
          else if (block.kind === 'bullets') served.push(...block.items);
          else if (block.kind === 'runs') served.push(researchRunsText(block.runs));
        }
      }
      for (const line of stored) {
        expect(served).toContain(line);
      }
      // Its own headings are served too, in the piece's own order.
      expect((snapshot.sections ?? []).map((section) => section.heading)).toEqual(
        expect.arrayContaining(guide.sections.map((section) => section.heading)),
      );
    },
  );

  it.each(guides.map((guide) => ({ slug: guide.slug, guide })))(
    'serves every source address of $slug as a real anchor',
    ({ guide }) => {
      const html = renderPageSnapshot(researchPageSnapshot(guide));
      const sourceHrefs = (guide.sourceRuns ?? [])
        .flat()
        .filter((run) => run.kind === 'externalLink')
        .map((run) => (run as { href: string }).href);
      expect(sourceHrefs.length).toBeGreaterThan(0);
      for (const href of sourceHrefs) {
        expect(html).toContain(`<a href="${href}">`);
      }
      // A link to our own writing is a citation too, and rule 5 binds it the same
      // way, so it is served as an anchor rather than waiting for the app.
      const internal = [...(guide.intro ?? []), ...guide.sections.flatMap((s) => s.blocks)]
        .flatMap((block) =>
          block.kind === 'paragraph'
            ? block.runs
            : block.kind === 'bullets'
              ? block.items.flat()
              : [],
        )
        .filter((run) => run.kind === 'internalLink');
      for (const run of internal) {
        const href = (run as { href: string }).href;
        expect(html).toContain(`<a href="${href}">`);
        // And it resolves: every inward link points at a piece the registry holds.
        expect(publishedResearch().map(piecePath)).toContain(href);
      }
    },
  );

  it.each(guides.map((guide) => ({ slug: guide.slug, guide, position: guide.set?.position })))(
    'prints no piece number on the served page for $slug',
    ({ guide, position }) => {
      const html = renderPageSnapshot(researchPageSnapshot(guide));
      for (const banned of [`piece ${position}`, `Piece ${position}`, `${position} of 5`]) {
        expect(html).not.toContain(banned);
      }
    },
  );
});

const { paymentUnderName, paymentUnderNameRow, paymentsUnderNameStandfirst, LIST_NOTE } =
  await import('../paymentsUnderName');

describe('the payments-under-a-name snapshot serves the rows the screen draws', () => {
  const linkable = new Set<string>(nystromFixture.data.linkable_registration_numbers ?? []);
  const rows = nystromFixture.data.payments.map((row) =>
    paymentUnderNameRow(paymentUnderName(row, 'contributor'), 'contributor', linkable),
  );
  const snapshot = paymentsUnderNamePageSnapshot('Nystrom, Mary Ann', 'contributor', {
    state: 'reported',
    rows,
    hasMore: false,
    fetchedAt: nystromFixture.data.fetched_at,
  });
  const html = renderPageSnapshot(snapshot);
  const text = visibleText(html);

  it('heads the page with the screen’s own heading and standfirst', () => {
    expect(snapshot.heading).toBe('Incoming payment records under the name “Nystrom, Mary Ann”');
    expect(snapshot.body[0]).toBe(paymentsUnderNameStandfirst('contributor'));
    expect(text).toContain('files last copied');
  });

  it('prints every served row with its committee, date and amount, newest first', () => {
    const paymentRows = snapshot.sections?.find((section) => section.items)?.items;
    expect(paymentRows).toHaveLength(nystromFixture.data.payments.length);
    expect(text).toContain('Senate Victory Fund (SVF)');
    expect(text).toContain('$25,000');
    expect(text).toContain('Apr 20, 2026');
    expect(text).toContain(`${nystromFixture.data.payments.length} payment records`);
    expect(text).toContain(LIST_NOTE);
    expect(text.indexOf(LIST_NOTE)).toBeLessThan(text.indexOf('Senate Victory Fund (SVF)'));
  });

  it('links a row only to a committee this release holds as a filer', () => {
    const links = (snapshot.sections?.find((section) => section.items)?.items ?? []).map(
      (item) => item.href,
    );
    for (const [index, row] of rows.entries()) {
      expect(links[index] === undefined).toBe(row.linkNumber === null);
    }
    expect(html).toContain('href="/money/committees/senate-victory-fund-svf-20013"');
  });

  it('serves the full contribution-record explanation and its official source link', () => {
    for (const line of [
      NAME_REGISTRATION_DIFFERENCE,
      SMALL_CONTRIBUTION_LIMIT,
      REPEATED_RECORD_LIMIT,
      CONTRIBUTION_PERIOD_LIMIT,
    ]) {
      expect(text).toContain(line);
    }
    expect(text).toContain(CONTRIBUTION_REPORTING_LABEL);
    expect(html).toContain(`href="${CONTRIBUTION_REPORTING_URL}"`);
  });

  it('says nothing is filed under the spelling, and never that nobody gave', () => {
    const empty = renderPageSnapshot(
      paymentsUnderNamePageSnapshot('Nobody, Named', 'vendor', {
        state: 'reported',
        rows: [],
        hasMore: false,
      }),
    );
    expect(empty).toContain('No matching payment records under “Nobody, Named”');
    expect(empty).toContain('This does not mean there was no giving or spending.');
    expect(empty).not.toContain('$0');
    expect(empty).not.toContain(CONTRIBUTION_REPORTING_LABEL);
    expect(empty).not.toContain('$200');
    expect(empty).not.toContain('$500');
  });

  it('says our copy did not answer, never that nothing is filed, when the read is unavailable', () => {
    const unavailable = visibleText(
      renderPageSnapshot(
        paymentsUnderNamePageSnapshot('Anyone', 'contributor', {
          state: 'unavailable',
          rows: [],
          hasMore: false,
        }),
      ),
    );
    expect(unavailable).not.toContain('No matching payment records');
    expect(unavailable).toContain('records');
  });
});
