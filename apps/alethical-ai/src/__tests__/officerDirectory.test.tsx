import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { beforeEach, afterEach, it, expect, vi } from 'vitest';
import { CommitteeOfficers, OfficerRecords } from '../pages/roles/OfficerRecords';
import { matchRoute } from '../routes';
import { clearReadCache } from '../api/read';
import { navigate } from '../router';
import { useInvestigationMatches } from '../investigation/useInvestigationMatches';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
vi.mock('../auth/session', () => ({
  useResearchSession: () => ({
    accessToken: 'x',
    apiBaseUrl: 'https://api.example.test',
    status: 'granted',
    canUseWorkspace: false,
  }),
}));
let el: HTMLDivElement, root: Root;
const requests: URL[] = [];
const rows = [
  ['a', 'Thomas Datwyler', 'Treasurer', 'Wardlow', '18133', 'former', true],
  ['b', 'Thomas Datwyler', 'Treasurer', 'Bold North', '41380', 'listed', false],
  ['c', 'Kent Eken', 'Deputy treasurer', 'PEOPLE Fund', '30686', 'listed', false],
].map(([id, title, role, committee, registration, service_status, identity_confirmed]) => ({
  id,
  kind: 'appointment',
  title,
  fields: {
    person_id: id,
    role,
    committee,
    registration,
    service_status,
    identity_confirmed,
    name_as_filed: title,
    jurisdiction: 'Minnesota',
    period: id === 'a' ? 'December 2021 to July 2022 · exact dates unknown' : 'Named on the filing',
  },
  qualifications: [],
  citations: [
    {
      locator: 'Official filing',
      source_url: 'https://cfb.mn.gov/',
      pdf_page: 1,
    },
  ],
}));
const settle = () =>
  act(async () => {
    await new Promise((done) => setTimeout(done, 8));
  });
beforeEach(() => {
  el = document.createElement('div');
  document.body.append(el);
  root = createRoot(el);
  clearReadCache();
  requests.length = 0;
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      const u = new URL(url);
      requests.push(u);
      let records = rows;
      if (u.searchParams.get('role'))
        records = records.filter((r) => r.fields.role === u.searchParams.get('role'));
      if (u.searchParams.get('q'))
        records = records.filter((r) => r.title.toString().includes(u.searchParams.get('q')!));
      return new Response(
        JSON.stringify({
          data: {
            findings: records,
            scope: {},
            source_version: 'test',
            gaps: [],
            total: records.length,
          },
        }),
      );
    }),
  );
});
afterEach(() => {
  act(() => root.unmount());
  el.remove();
  vi.unstubAllGlobals();
});
const buttons = () => Array.from(el.querySelectorAll('button'));
async function visit(path: string) {
  await act(async () => {
    navigate(path);
    root.render(<OfficerRecords match={matchRoute('/money/officers')!} />);
  });
  await settle();
}
it('keeps one directory, the exact confirmed profile, separate filing names and one connection route', async () => {
  await visit('/money/officers');
  expect(el.querySelector('h1')?.textContent).toBe('Committee officers');
  expect(el.querySelectorAll('a[href*="investigation=connections"]')).toHaveLength(1);
  expect(el.querySelectorAll('a[href^="/money/officers/"]')).toHaveLength(1);
  expect(el.querySelector('[aria-label="Former"]')?.textContent).toContain('Wardlow');
  expect(el.querySelector('[aria-label="Service dates not confirmed"]')?.textContent).toContain(
    'Bold North',
  );
  expect(el.querySelectorAll('.officer-unconfirmed')).toHaveLength(2);
  const trigger = buttons().find((b) => b.textContent === 'Filters')!;
  await act(() => trigger.click());
  const unique = Array.from(el.querySelectorAll('select')).find((s) =>
    s.textContent?.includes('Deputy treasurer'),
  )!;
  await act(() => {
    unique.value = 'Deputy treasurer';
    unique.dispatchEvent(new Event('change', { bubbles: true }));
  });
  await settle();
  expect(el.textContent).toContain('Kent Eken');
  expect(el.textContent).not.toContain('Bold North');
  expect(requests.at(-1)?.searchParams.get('role')).toBe('Deputy treasurer');
  await act(() =>
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })),
  );
  expect(document.activeElement).toBe(trigger);
  expect(el.querySelector('[aria-label="Officer filters"]')).toBeNull();
});
it('keeps the selected year and separates a conflicting search year until the reader chooses', async () => {
  await visit('/money/officers?query=Thomas+2022&recordYear=2021&jurisdiction=Minnesota');
  expect(el.textContent).toContain('Search says 2022. The Year filter shows 2021.');
  expect(requests.at(-1)?.searchParams.get('q')).toBe('Thomas');
  expect(requests.at(-1)?.searchParams.get('year')).toBe('2021');
  expect(el.textContent).toContain(
    'Shown for every year because this record gives no service interval',
  );
  await act(() =>
    buttons()
      .find((b) => b.textContent === 'Use 2022')!
      .click(),
  );
  await settle();
  expect(requests.at(-1)?.searchParams.get('year')).toBe('2022');
  expect(el.textContent).not.toContain('Search says');
});
it('says which appointments the page shows and gives group headings no page-only counts', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      requests.push(new URL(url));
      return new Response(
        JSON.stringify({
          data: {
            findings: rows,
            scope: {},
            source_version: 'test',
            gaps: [],
            total: 8481,
          },
        }),
      );
    }),
  );
  await visit('/money/officers?rowpage=2');
  expect(requests.at(-1)?.searchParams.get('offset')).toBe('25');
  expect(el.textContent).toContain('26–28 of 8,481 appointments');
  const headings = Array.from(el.querySelectorAll('.officer-group h2')).map((h) => h.textContent);
  expect(headings).toEqual(['Former', 'Service dates not confirmed']);
  expect(el.querySelectorAll('.officer-unconfirmed')).toHaveLength(2);
});
it('keeps the range of the rows on screen while the next page loads and after it fails', async () => {
  let answer: (r: Response) => void = () => {};
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      const u = new URL(url);
      requests.push(u);
      if (u.searchParams.get('offset') === '25')
        return new Promise<Response>((done) => {
          answer = done;
        });
      return new Response(
        JSON.stringify({
          data: { findings: rows, scope: {}, source_version: 'test', gaps: [], total: 8481 },
        }),
      );
    }),
  );
  await visit('/money/officers');
  expect(el.textContent).toContain('1–3 of 8,481 appointments');
  await act(() =>
    buttons()
      .find((b) => b.textContent === 'Next')!
      .click(),
  );
  await settle();
  expect(requests.at(-1)?.searchParams.get('offset')).toBe('25');
  expect(el.textContent).toContain('Updating results · 1–3 of 8,481 appointments');
  expect(el.textContent).not.toContain('26–');
  await act(async () => {
    answer(new Response('{"detail":"Server error"}', { status: 500 }));
  });
  await settle();
  expect(el.textContent).toContain('Previous results · 1–3 of 8,481 appointments');
  expect(el.textContent).not.toContain('26–');
});

const wardObservations = [
  {
    id: 'board',
    name: 'Bart Ward',
    period: 'Board registration copied December 8, 2026',
    citations: [{ source_url: 'https://cfb.mn.gov/registration/17868', locator: 'Officers tab' }],
  },
  {
    id: 'covers',
    name: 'Ward, Bart',
    period: 'Listed on 2 reports for 2026',
    citations: [
      { document_id: 'report-a', pdf_page: 2, source_version: 'a', locator: 'July report' },
      { source_url: 'https://cfb.mn.gov/reports/b', locator: 'October report' },
    ],
  },
  {
    id: 'notices',
    name: 'Ward, Bart',
    period: 'Listed on 2 notices submitted October 28, 2026',
    citations: [
      { source_url: 'https://cfb.mn.gov/notices/a', locator: '24 Hour Notice, page 1' },
      { source_url: 'https://cfb.mn.gov/notices/b', locator: '24 Hour Notice, page 1' },
    ],
  },
];
const wardGroup = {
  id: 'appointment:officer-listing-abc',
  title: 'Bart Ward',
  fields: {
    ...rows[1].fields,
    person_id: 'officer-listing-abc',
    committee: 'Abeler, Jim Senate Committee',
    registration: '17868',
    period: 'Listed in 2026 · service dates unconfirmed',
    observation_date: '2026-12-08',
    name_as_filed: 'Bart Ward',
  },
  kind: 'appointment',
  qualifications: [],
  citations: wardObservations.flatMap((observation) => observation.citations),
  officer_records: wardObservations,
};

function wardAnswers() {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      const u = new URL(url);
      requests.push(u);
      const data = u.pathname.endsWith('/suggestions')
        ? { q: u.searchParams.get('q'), money: { groups: [] } }
        : {
            findings: [wardGroup],
            total: 1,
            scope: {},
            gaps: [],
            source_version: 'test',
            person_profile: { name: 'Bart Ward' },
          };
      return new Response(JSON.stringify({ data }));
    }),
  );
}
function checkWardEvidence(card: Element) {
  const evidence = card.querySelector('details')!;
  expect(evidence).toBeTruthy();
  expect(evidence.open).toBe(false);
  act(() => evidence.querySelector('summary')!.click());
  expect(evidence.open).toBe(true);
  for (const observation of wardObservations)
    expect(evidence.textContent).toContain(observation.period);
  expect(evidence.textContent).toContain('Ward, Bart');
  const links = [...evidence.querySelectorAll('a')];
  expect(links.map((a) => a.getAttribute('href'))).toEqual([
    'https://cfb.mn.gov/registration/17868',
    '/research/documents/report-a?page=2&version=a',
    'https://cfb.mn.gov/reports/b',
    'https://cfb.mn.gov/notices/a',
    'https://cfb.mn.gov/notices/b',
  ]);
  expect(new Set(links.map((a) => a.textContent)).size).toBe(5);
}
it.each(['committee', 'directory', 'detail'])(
  'keeps every Ward citation in one %s appointment',
  async (surface) => {
    wardAnswers();
    if (surface === 'directory') await visit('/money/officers?query=Ward%2C+Bart');
    else {
      const path =
        surface === 'detail' ? '/money/officers/officer-listing-abc' : '/money/committees/17868';
      await act(async () => {
        navigate(path);
        root.render(
          surface === 'detail' ? (
            <OfficerRecords match={matchRoute(path)!} />
          ) : (
            <CommitteeOfficers id="17868" year={2026} />
          ),
        );
      });
      await settle();
    }
    expect(requests.some((u) => u.searchParams.get('grouped') === 'true')).toBe(true);
    const cards = el.querySelectorAll(
      surface === 'committee' ? '[aria-label="Treasurer"] > ul > li' : '.role-list > li',
    );
    expect(cards).toHaveLength(1);
    expect(cards[0].textContent).toContain('Identity unconfirmed');
    expect(el.textContent).not.toContain('Follow new filings');
    if (surface === 'directory') expect(el.textContent).toContain('1 appointment');
    checkWardEvidence(cards[0]);
  },
);

function InvestigationLookup({ q }: { q: string }) {
  const { rows } = useInvestigationMatches(q, true);
  return (
    <ul>
      {rows.map((r) => (
        <li key={r.href}>
          <a href={r.href}>{r.name}</a> {r.label}
        </li>
      ))}
    </ul>
  );
}
it.each(['Ward, Bart', 'Bart Ward'])(
  'labels unconfirmed officer matches in search for %s',
  async (q) => {
    wardAnswers();
    await act(async () => root.render(<InvestigationLookup q={q} />));
    await settle();
    expect(requests.some((u) => u.searchParams.get('grouped') === 'true')).toBe(true);
    const item = el.querySelector('a[href="/money/officers/officer-listing-abc"]');
    expect(item?.textContent).toBe('Bart Ward');
    expect(item?.parentElement?.textContent).toContain('Identity unconfirmed');
  },
);
it('loads more committee officers without losing the year, first page or records after a failed request', async () => {
  let tries = 0;
  const chair = {
    ...wardGroup,
    id: 'chair',
    title: 'Dawn Heidemann',
    fields: { ...wardGroup.fields, role: 'Chair', name_as_filed: 'Dawn Heidemann' },
  };
  const old = {
    ...wardGroup,
    id: 'earlier-year',
    title: 'Earlier treasurer',
    fields: {
      ...wardGroup.fields,
      listing_year: 2025,
      observation_date: '2025-11-01',
      name_as_filed: 'Earlier treasurer',
    },
  };
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      const u = new URL(url);
      requests.push(u);
      const offset = Number(u.searchParams.get('offset'));
      if (offset && !tries++) return new Response('{}', { status: 500 });
      return new Response(
        JSON.stringify({
          data: {
            findings: offset ? [chair, old] : [wardGroup],
            total: 3,
            scope: {},
            gaps: [],
            source_version: 'same',
          },
        }),
      );
    }),
  );
  await act(async () => root.render(<CommitteeOfficers id="17868" year={2026} />));
  await settle();
  const load = buttons().find((b) => b.textContent === 'Show more officer records');
  expect(load).toBeDefined();
  await act(() => load!.click());
  await settle();
  expect(el.querySelector('[role="alert"]')?.textContent).toContain(
    'Couldn’t load more officer records',
  );
  expect(el.querySelectorAll('[aria-label="Treasurer"] > ul > li')).toHaveLength(1);
  await act(() =>
    buttons()
      .find((b) => b.textContent === 'Try again')!
      .click(),
  );
  await settle();
  expect(requests.at(-1)?.searchParams.get('offset')).toBe('1');
  expect(el.querySelector('[aria-label="Chair"]')?.textContent).toContain('Dawn Heidemann');
  expect(el.textContent).not.toContain('Earlier treasurer');
  expect(el.textContent).not.toContain('Show more officer records');
  const select = el.querySelector('select')!;
  await act(() => {
    select.value = '2025';
    select.dispatchEvent(new Event('change', { bubbles: true }));
  });
  expect(el.querySelector('[aria-label="Treasurer"]')?.textContent).toContain('Earlier treasurer');
  expect(el.querySelector('[aria-label="Chair"]')?.textContent).toContain('Unavailable');
});
