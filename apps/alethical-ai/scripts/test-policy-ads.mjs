// Browser checks for the policy ad request form and Policy ad reviews, against a
// stubbed API: what each screen sends, what it shows after, and that every band
// fits without sideways scrolling. Run: node --test scripts/test-policy-ads.mjs
import assert from 'node:assert/strict';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { installBrowserAccount } from './browser-account.mjs';
import { chromium } from '@playwright/test';
import { createServer } from 'vite';

const BILL_KEY = '94-2026-HF5162';
const SOURCE = 'https://www.revisor.mn.gov/bills/94/2026/0/HF/5162/versions/0/';
const NEW_ID = '99999999-9999-4999-8999-999999999999';
const IN_REVIEW = '11111111-1111-4111-8111-111111111111';
const LIVE = '22222222-2222-4222-8222-222222222222';
const WRITTEN = '33333333-3333-4333-8333-333333333333';

const CITABLE = {
  bill_key: BILL_KEY,
  title: 'A bill for an act relating to commerce',
  jurisdiction: 'Minnesota',
  session: '2025-2026',
  versions: [
    {
      version_code: '0',
      version_name: 'Introduction',
      is_current: true,
      document_date: '2026-05-17',
      source_url: SOURCE,
      sections: [
        { source_order: 1, section: 'laws.0.1.0', heading: 'Section 1. FINANCE CHARGE FOR LOANS.' },
        { source_order: 2, section: 'laws.0.2.0', heading: 'Sec. 2. EFFECTIVE DATE.' },
      ],
    },
  ],
};

const BILL = {
  jurisdiction: 'Minnesota',
  session: '2025-2026',
  bill_key: BILL_KEY,
  version_code: '0',
  section: 'laws.0.1.0',
  source_url: SOURCE,
};

function adminView(id, extra = {}, current = {}) {
  return {
    id,
    request_type: 'bill_video',
    status: 'in_review',
    revision_number: 1,
    submitted_at: '2026-12-08T16:00:00Z',
    updated_at: '2026-12-08T16:00:00Z',
    bill: BILL,
    position: 'support',
    profile: null,
    payer_name: 'Example Policy Group',
    placement: null,
    author: null,
    bill_version_changed: false,
    approved_revision_number: null,
    history: [{ kind: 'submitted', revision_number: 1, at: '2026-12-08T16:00:00Z', note: null }],
    placements: [],
    results: null,
    bill_text: {
      cited_version: '0',
      current_version: '0',
      source_url: SOURCE,
      cited_section_held: true,
      sections: [
        {
          section: 'laws.0.1.0',
          source_order: 1,
          heading: 'Section 1. FINANCE CHARGE FOR LOANS.',
          text: 'A lender may not charge more than ten percent a year.',
          cited: true,
        },
      ],
    },
    current: {
      revision_number: 1,
      submitted_at: '2026-12-08T16:00:00Z',
      bill: BILL,
      position: 'support',
      profile: null,
      message: 'Section 1 caps credit card interest at ten percent a year.',
      print_format: null,
      payer_name: 'Example Policy Group',
      sponsor_type: 'company',
      supporting_files: [],
      video_file: null,
      bill_version_changed: false,
      review_contact: { name: null, email: 'ads@example.org', phone: null, other: null },
      prepared: null,
      published_message: null,
      approval_problem: null,
      ...current,
    },
    ...extra,
  };
}

async function openBrowser(t) {
  const server = await createServer({
    root: fileURLToPath(new URL('../', import.meta.url)),
    server: { host: '127.0.0.1', port: 0, strictPort: false },
    logLevel: 'warn',
    define: {
      'import.meta.env.VITE_FINANCE_SCREENS': JSON.stringify('on'),
      'import.meta.env.VITE_API_BASE_URL': JSON.stringify('/.'),
      'import.meta.env.VITE_SUPABASE_URL': JSON.stringify('http://127.0.0.1:1'),
      'import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY': JSON.stringify('local-browser-fixture'),
    },
  });
  t.after(() => server.close());
  await server.listen();
  const origin = 'http://127.0.0.1:' + server.httpServer.address().port;
  const browser = await chromium.launch({
    channel: process.env.PLAYWRIGHT_CHANNEL || 'chromium',
  });
  t.after(() => browser.close());
  return { browser, origin };
}

/** A page on a stubbed API. `answer(method, path, body)` returns a JSON body,
 * a `{ status }` refusal, or undefined for the shared answers. Every write is
 * recorded in `writes`. */
async function stubbedPage(browser, origin, { admin = false, answer = () => undefined } = {}) {
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  const writes = [];
  await page.route('**/*', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin !== origin) return route.abort();
    const path = url.pathname.replace(/^\/api\/v1/, '');
    if (!url.pathname.startsWith('/api/')) return route.continue();
    const method = request.method();
    const body = method === 'GET' ? null : (request.postDataJSON?.() ?? null);
    if (method !== 'GET') writes.push({ method, path, query: url.search, body });
    const own = answer(method, path, body, url);
    if (own && own.status) return route.fulfill({ status: own.status, json: own.json ?? {} });
    if (own) return route.fulfill({ json: own });
    if (path === '/finance/access')
      return route.fulfill({ json: { data: { allowed: true, can_edit: false } } });
    if (path === '/admin/access') return route.fulfill({ json: { data: { is_admin: admin } } });
    if (path === '/finance/workspace/summary')
      return route.fulfill({
        json: { data: { following_count: 0, saved_search_count: 0, report_count: 0 } },
      });
    if (path === '/bills' && url.searchParams.get('q'))
      return route.fulfill({
        json: {
          data: [
            {
              id: BILL_KEY,
              file_type: 'hf',
              file_number: 5162,
              ai_analysis: { short_title: 'Credit card rates' },
            },
          ],
        },
      });
    if (path === `/bills/${BILL_KEY}`)
      return route.fulfill({
        json: { data: { id: BILL_KEY, ai_analysis: { short_title: 'Credit card rates' } } },
      });
    if (path === `/finance/policy-ads/bills/${BILL_KEY}`)
      return route.fulfill({ json: { data: CITABLE } });
    if (path === '/finance/people')
      return route.fulfill({ json: { data: { rows: [], total: 0 } } });
    return route.fulfill({ status: 404, json: {} });
  });
  await installBrowserAccount(page, origin);
  return { page, writes };
}

async function noSidewaysScroll(page, label) {
  for (const width of [375, 767, 768, 1099, 1100, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await page.evaluate(
      () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))),
    );
    assert.equal(
      await page.evaluate(() => Math.max(0, document.documentElement.scrollWidth - innerWidth)),
      0,
      `${label} scrolls sideways at ${width}`,
    );
  }
  await page.setViewportSize({ width: 1280, height: 900 });
}

const isQueue = (url) =>
  url.pathname === '/api/v1/admin/policy-ads/requests' && url.searchParams.has('status');

const saved = (id, extra = {}) => ({ data: adminView(id, extra) });

test('A video ad on a bill sends its bill, section, sponsor and private contact', async (t) => {
  const { browser, origin } = await openBrowser(t);
  const { page, writes } = await stubbedPage(browser, origin, {
    answer: (method, path) => {
      if (method === 'POST' && path === '/finance/policy-ads/requests') return saved(NEW_ID);
      if (path === `/finance/policy-ads/requests/${NEW_ID}`) return saved(NEW_ID);
    },
  });
  await page.goto(origin + '/policy-ads/new?from=%2Fpolicy-ads');
  await page.getByRole('heading', { name: 'Request an ad' }).waitFor();
  assert.equal(
    await page.getByRole('radio', { name: 'Video ad on a bill page' }).isChecked(),
    true,
  );
  await page
    .getByText('Have a finished video or supporting files? We’ll email you to collect them.')
    .waitFor();
  await page.getByText('Alethical will contact you about price and payment').waitFor();

  // Submitting before choosing a bill keeps the reader on the bill field.
  await page.getByRole('button', { name: 'Submit request' }).click();
  assert.equal(await page.evaluate(() => document.activeElement?.id), 'ra-bill');
  assert.equal(writes.length, 0);

  await page
    .getByRole('searchbox', { name: 'Search the legislation index by bill number or title' })
    .fill('5162');
  await page.getByRole('button', { name: /HF 5162/ }).click();
  await page.getByLabel('Cited section').waitFor();
  await page.getByText('Introduction · May 17, 2026').waitFor();
  await page.getByLabel('Cited section').selectOption('2');
  await page.getByRole('radio', { name: 'Oppose this bill' }).check();
  await page.getByText('HF 5162 bill page, in Ads that oppose this bill').waitFor();
  await page.getByLabel('What do you want to say?').fill('Section 2 delays the cap.');
  await page.getByLabel('Sponsor type').selectOption('pac');
  await page.getByLabel('Paid for by').fill('Example PAC');
  await page.getByLabel('Email').fill('ads@example.org');
  await page.getByLabel('Another way to reach you (optional)').fill('Text 555-0100');
  await noSidewaysScroll(page, 'The request form');
  await page.getByRole('button', { name: 'Submit request' }).click();
  await page.waitForURL(`**/policy-ads/${NEW_ID}**`);

  assert.deepEqual(writes, [
    {
      method: 'POST',
      path: '/finance/policy-ads/requests',
      query: '',
      body: {
        request_type: 'bill_video',
        bill: {
          bill_key: BILL_KEY,
          version_code: '0',
          section_source_order: 2,
          position: 'oppose',
        },
        message: 'Section 2 delays the cap.',
        payer_name: 'Example PAC',
        sponsor_type: 'pac',
        review_contact: { email: 'ads@example.org', other: 'Text 555-0100' },
      },
    },
  ]);
});

test('A written position sends its author and no payer, and a refusal keeps what was typed', async (t) => {
  const { browser, origin } = await openBrowser(t);
  let refuse = true;
  const { page, writes } = await stubbedPage(browser, origin, {
    answer: (method, path) => {
      if (method === 'POST' && path === '/finance/policy-ads/requests') {
        if (refuse) {
          refuse = false;
          return { status: 503 };
        }
        return saved(WRITTEN, { request_type: 'bill_written' });
      }
      if (path === `/finance/policy-ads/requests/${WRITTEN}`)
        return saved(WRITTEN, { request_type: 'bill_written' });
    },
  });
  await page.goto(origin + '/policy-ads/new');
  await page.getByRole('radio', { name: 'Written position on a bill (no video)' }).check();
  await page.getByText('Have supporting files? We’ll email you to collect them.').waitFor();
  assert.equal(
    await page.getByText('Alethical will contact you about price and payment').count(),
    0,
  );
  assert.equal(await page.getByLabel('Paid for by').count(), 0);
  await page
    .getByRole('searchbox', { name: 'Search the legislation index by bill number or title' })
    .fill('HF 5162');
  await page.getByRole('button', { name: /HF 5162/ }).click();
  await page.getByRole('radio', { name: 'Supports' }).check();
  await page.getByLabel('What do you want to say?').fill('We support Section 1.');
  await page.getByLabel('Name', { exact: true }).fill('Sam Example');
  await page.getByLabel('Email').fill('sam@example.org');
  await page.getByRole('button', { name: 'Submit request' }).click();
  await page.getByRole('alert').getByText('Not saved. Your entries are kept.').waitFor();
  assert.equal(
    await page.getByLabel('What do you want to say?').inputValue(),
    'We support Section 1.',
  );
  await page.getByRole('button', { name: 'Submit request' }).click();
  await page.waitForURL(`**/policy-ads/${WRITTEN}**`);
  assert.equal(writes.length, 2);
  assert.deepEqual(writes[1].body, {
    request_type: 'bill_written',
    bill: { bill_key: BILL_KEY, version_code: '0', section_source_order: 1, position: 'support' },
    message: 'We support Section 1.',
    author: { name: 'Sam Example' },
    review_contact: { email: 'sam@example.org' },
  });
});

test('Revising a request resubmits it against the revision the buyer saw', async (t) => {
  const { browser, origin } = await openBrowser(t);
  const changes = adminView(IN_REVIEW, { status: 'changes_requested', revision_number: 3 });
  const { page, writes } = await stubbedPage(browser, origin, {
    answer: (method, path) => {
      if (path === `/finance/policy-ads/requests/${IN_REVIEW}`)
        return method === 'PUT'
          ? { data: { ...changes, status: 'in_review', revision_number: 4 } }
          : { data: changes };
    },
  });
  await page.goto(origin + `/policy-ads/new?revise=${IN_REVIEW}&from=%2Fpolicy-ads`);
  await page.getByRole('button', { name: 'Resubmit request' }).waitFor();
  assert.equal(await page.getByRole('radio', { name: 'Print ad' }).isDisabled(), true);
  assert.equal(await page.getByLabel('Email').inputValue(), 'ads@example.org');
  await page.getByLabel('What do you want to say?').fill('Section 1 caps rates at ten percent.');
  await page.getByRole('button', { name: 'Resubmit request' }).click();
  await page.waitForURL(`**/policy-ads/${IN_REVIEW}**`);
  assert.equal(writes.length, 1);
  assert.equal(writes[0].method, 'PUT');
  assert.equal(writes[0].body.expected_revision, 3);
  assert.equal(writes[0].body.message, 'Section 1 caps rates at ten percent.');
});

test('Policy ad reviews is Page not found for an account that is not an admin', async (t) => {
  const { browser, origin } = await openBrowser(t);
  const { page } = await stubbedPage(browser, origin, { admin: false });
  await page.goto(origin + '/admin/policy-ads');
  await page.getByText('Couldn’t find that page').waitFor();
  assert.equal(await page.getByText('Policy ad reviews').count(), 0);
});

test('Staff set public wording, approve a text-only video ad, and suspend a live one', async (t) => {
  const { browser, origin } = await openBrowser(t);
  const live = adminView(
    LIVE,
    {
      status: 'approved',
      revision_number: 2,
      payer_name: 'Example Coalition',
      placement: { placement_number: 1001, record_path: '/placements/1001', state: 'running' },
    },
    {
      payer_name: 'Example Coalition',
      prepared: {
        public_message: 'Live wording',
        captions_file: null,
        prepared_at: '2026-12-01T16:00:00Z',
      },
      review_contact: {
        name: null,
        email: 'live@example.org',
        phone: null,
        other: 'Call the front desk',
      },
    },
  );
  let review = adminView(IN_REVIEW);
  const { page, writes } = await stubbedPage(browser, origin, {
    admin: true,
    answer: (method, path) => {
      if (path === `/admin/policy-ads/requests/${IN_REVIEW}`) return { data: review };
      if (path === `/admin/policy-ads/requests/${IN_REVIEW}/prepare`) {
        review = adminView(
          IN_REVIEW,
          { revision_number: 2 },
          {
            revision_number: 2,
            prepared: {
              public_message: 'Ten percent cap',
              captions_file: null,
              prepared_at: '2026-12-09T16:00:00Z',
            },
          },
        );
        return { data: review };
      }
      if (path === `/admin/policy-ads/requests/${IN_REVIEW}/review`) {
        review = { ...review, status: 'approved', approved_revision_number: 2 };
        return { data: review };
      }
      if (path === `/admin/policy-ads/requests/${LIVE}`) return { data: live };
      if (path === `/admin/policy-ads/requests/${LIVE}/suspend`)
        return {
          data: {
            ...live,
            status: 'suspended',
            placement: {
              placement_number: 1001,
              record_path: '/placements/1001',
              state: 'suspended',
            },
          },
        };
    },
  });
  await page.route(isQueue, (route) => {
    const status = new URL(route.request().url()).searchParams.get('status');
    const items = status === 'in_review' ? [adminView(IN_REVIEW)] : [live];
    return route.fulfill({ json: { data: items, total: items.length } });
  });

  await page.goto(origin + '/admin/policy-ads');
  await page.getByRole('heading', { name: 'Policy ad reviews' }).waitFor();
  await page.getByText('1 pending').waitFor();
  await page.getByRole('heading', { name: 'Example Policy Group' }).waitFor();
  const reach = page.getByRole('group', { name: 'How we reach you' });
  assert.equal(await reach.innerText().then((text) => text.includes('ads@example.org')), true);
  assert.equal(await reach.getByText('Another way to reach you (optional)').count(), 0);
  await page.getByText('No video attached. This ad will appear as text only.').waitFor();
  await noSidewaysScroll(page, 'Policy ad reviews');

  await page.getByLabel('Public wording', { exact: true }).fill('Ten percent cap');
  await page
    .getByText(
      'Before approving, get the buyer’s OK on this exact wording and video by private email',
    )
    .waitFor();
  await page.getByRole('button', { name: 'Approve' }).click();
  await page.getByText('Approved', { exact: true }).first().waitFor();
  assert.deepEqual(
    writes.map((write) => [write.path, write.body]),
    [
      [
        `/admin/policy-ads/requests/${IN_REVIEW}/prepare`,
        { expected_revision: 1, public_message: 'Ten percent cap', video_file_id: null },
      ],
      [
        `/admin/policy-ads/requests/${IN_REVIEW}/review`,
        { expected_revision: 2, action: 'approve' },
      ],
    ],
  );
  // Changing an approved ad that has not started reopens its review.
  await page.getByLabel('Public wording', { exact: true }).fill('Ten percent cap, starting 2027');
  await page.getByText('Changing approved wording or video starts a new review').waitFor();
  await page.getByRole('button', { name: 'Approve' }).waitFor();

  // A live ad is read only; staff can only suspend it.
  await page.getByRole('button', { name: /Example Coalition/ }).click();
  await page.getByRole('heading', { name: 'Example Coalition' }).waitFor();
  await page.getByText('Live wording').waitFor();
  assert.equal(await page.getByLabel('Public wording', { exact: true }).count(), 0);
  assert.equal(await page.getByRole('button', { name: 'Approve' }).count(), 0);
  await page.getByText('Call the front desk').waitFor();
  assert.equal(
    await page.getByRole('link', { name: /View on Alethical.com/ }).getAttribute('href'),
    'https://alethical.com/placements/1001',
  );
  const suspend = page.getByRole('button', { name: 'Suspend' });
  await suspend.click({ force: true });
  assert.equal(writes.length, 2, 'Suspend waits for a reason');
  await page.getByLabel('Reason for suspending').fill('The cited section was amended.');
  await suspend.click();
  await page.getByText('Suspended', { exact: true }).first().waitFor();
  assert.deepEqual(writes[2], {
    method: 'POST',
    path: `/admin/policy-ads/requests/${LIVE}/suspend`,
    query: '',
    body: { expected_revision: 2, reason: 'The cited section was amended.' },
  });
});

test('Staff request changes with a note the customer sees', async (t) => {
  const { browser, origin } = await openBrowser(t);
  let review = adminView(
    WRITTEN,
    {
      request_type: 'bill_written',
      payer_name: null,
      author: { name: 'Sam Example', organization: 'Example Group' },
    },
    { payer_name: null, sponsor_type: null },
  );
  const { page, writes } = await stubbedPage(browser, origin, {
    admin: true,
    answer: (method, path, body) => {
      if (path === `/admin/policy-ads/requests/${WRITTEN}`) return { data: review };
      if (path === `/admin/policy-ads/requests/${WRITTEN}/review`) {
        review = {
          ...review,
          status: body.action === 'decline' ? 'declined' : 'changes_requested',
        };
        return { data: review };
      }
    },
  });
  await page.route(isQueue, (route) => {
    const status = new URL(route.request().url()).searchParams.get('status');
    const items = status === 'in_review' ? [review] : [];
    return route.fulfill({ json: { data: items, total: items.length } });
  });
  await page.goto(origin + '/admin/policy-ads');
  await page.getByRole('heading', { name: 'Example Group' }).waitFor();
  await page.getByText('By Sam Example, Example Group').waitFor();
  assert.equal(await page.getByText('Paid for by').count(), 0);
  assert.equal(await page.getByLabel('Public wording', { exact: true }).count(), 0);
  await page.getByRole('button', { name: 'Request changes' }).click({ force: true });
  assert.equal(writes.length, 0, 'Request changes waits for a note');
  await page.getByLabel('Note the customer sees').fill('Please name the section.');
  await page.getByRole('button', { name: 'Request changes' }).click();
  await page.getByText('Changes requested', { exact: true }).first().waitFor();
  await page.getByText('Please name the section.').waitFor();
  assert.deepEqual(writes[0].body, {
    expected_revision: 1,
    action: 'request_changes',
    note: 'Please name the section.',
  });
  assert.equal(await page.getByRole('button', { name: 'Decline' }).count(), 0);
});
