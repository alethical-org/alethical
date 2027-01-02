// Browser checks for the policy ad request form and Policy ad reviews, against a
// stubbed API: what each screen sends, what it shows after, and that every band
// fits without sideways scrolling. Run: node --test scripts/test-policy-ads.mjs
import assert from 'node:assert/strict';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { installBrowserAccount } from './browser-account.mjs';
import { chromium, expect } from '@playwright/test';
import { createServer } from 'vite';

const BILL_KEY = '94-2026-HF5162';
const SOURCE = 'https://www.revisor.mn.gov/bills/94/2026/0/HF/5162/versions/0/';
const NEW_ID = '99999999-9999-4999-8999-999999999999';
const IN_REVIEW = '11111111-1111-4111-8111-111111111111';
const LIVE = '22222222-2222-4222-8222-222222222222';
const WRITTEN = '33333333-3333-4333-8333-333333333333';
const AD_TEXT = 'Ad text shown on Alethical.com';
const OK_LINE =
  'Before approving, get the buyer’s approval by email for the exact ad text and video, if included';
const RESTART_LINE = 'Changing approved ad text or video starts a new review';
const PRICING_LINE =
  'Alethical will contact you about pricing and payment and review the complete ad before publication';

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
          paragraphs: [
            [
              { text: 'A lender may not charge more than ', deleted: false },
              { text: 'eighteen', deleted: true },
              { text: ' ten percent a year.', deleted: false },
            ],
            [{ text: 'EFFECTIVE DATE. This section is effective August 1, 2026.', deleted: false }],
          ],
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
  await server.listen();
  const origin = 'http://127.0.0.1:' + server.httpServer.address().port;
  const browser = await chromium.launch({
    channel: process.env.PLAYWRIGHT_CHANNEL || 'chromium',
  });
  // Close the browser first, so the dev server has no open connections to wait on.
  t.after(async () => {
    await browser.close();
    await server.close();
  });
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

test('Fresh requests start with only 4 unselected types', async (t) => {
  const { browser, origin } = await openBrowser(t);
  const { page } = await stubbedPage(browser, origin);
  await page.goto(origin + '/policy-ads/new');
  const choices = page.getByRole('radiogroup', { name: 'Request an ad' }).getByRole('radio');
  await expect(choices).toHaveCount(4);
  assert.deepEqual(await choices.evaluateAll((inputs) => inputs.map((input) => input.checked)), [
    false,
    false,
    false,
    false,
  ]);
  await expect(page.locator('form')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Submit request' })).toHaveCount(0);
});

async function checkBillRequirements(page, kind, selected) {
  const requirements = page.getByRole('region', { name: `${kind} requirements` });
  await expect(requirements.getByRole('heading')).toHaveText(`${kind} requirements`);
  const bill = [
    'Address a specific provision of the selected bill',
    'Match factual claims to the cited bill version, including conditions, exceptions and effective dates',
  ];
  const paid = kind === 'Ad';
  await expect(requirements.getByRole('listitem')).toHaveText([
    ...(selected ? bill : []),
    paid
      ? 'Preserve the original meaning of quotes and edited clips'
      : 'Preserve the original meaning of quotes',
    'If you make predictions, present them as possible outcomes',
    ...(paid ? ['Identify who pays for the ad'] : []),
  ]);
}

test('Clearing a selected profile restores search and keeps the optional bill and draft', async (t) => {
  const { browser, origin } = await openBrowser(t);
  const { page, writes } = await stubbedPage(browser, origin, {
    answer: (_, path, body, url) => {
      if (path !== '/finance/people') return;
      const row =
        url.searchParams.get('type') === 'candidates'
          ? { kind: 'candidate', name: 'Sam Example', id: 'abc123' }
          : { kind: 'legislator', name: 'Jo Example', id: '123', slug: 'jo-example' };
      return { data: { rows: [row], total: 1 } };
    },
  });
  await page.goto(origin + '/policy-ads/new');
  await page.getByRole('radio', { name: /candidate or legislator profile/ }).check();
  const profileName = { name: 'Candidate or legislator profile', exact: true };
  const profile = page
    .getByRole('searchbox', profileName)
    .or(page.getByRole('textbox', profileName));
  const message = page.getByLabel('What do you want to say?');
  const billName = { name: 'Bill this ad is about (optional)', exact: true };
  const bill = page.getByRole('searchbox', billName).or(page.getByRole('textbox', billName));
  const where = page.getByRole('region', { name: 'Where it will appear' });
  await expect(where).toHaveCount(0);
  await expect(profile).toHaveAttribute('placeholder', 'Search by name');
  await expect(bill).toHaveAttribute('placeholder', 'Search by bill number or title');
  await checkBillRequirements(page, 'Ad', false);
  await profile.fill('Example');
  await page.getByRole('button', { name: /Sam Example/ }).press('Enter');
  await expect(profile).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button', { name: 'Clear profile' })).toBeFocused();
  await expect(profile).toHaveValue(/^Sam Example/);
  await expect(profile).not.toBeEditable();
  const link = where.getByRole('link');
  assert.equal(
    await link.getAttribute('href'),
    'https://alethical.com/candidates/abc123#policy-ads',
  );
  assert.equal(await link.getAttribute('target'), '_blank');
  await where.getByText('In Policy ads, above Request a paid ad', { exact: true }).waitFor();
  await noSidewaysScroll(page, 'Candidate placement');
  await message.fill('This is my draft.');
  await bill.fill('5162');
  await page.getByRole('button', { name: /HF 5162/ }).press('Enter');
  await expect(bill).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button', { name: 'Clear bill' })).toBeFocused();
  await checkBillRequirements(page, 'Ad', true);
  await page.getByRole('button', { name: 'Clear profile' }).click();
  await expect(profile).toHaveValue('');
  await expect(profile).toBeFocused();
  await expect(profile).toBeEditable();
  await expect(where).toHaveCount(0);
  await expect(bill).toHaveValue(/^HF 5162/);
  await expect(message).toHaveValue('This is my draft.');
  await profile.fill('Example');
  await page.getByRole('button', { name: /Jo Example/ }).click();
  await expect(profile).toHaveValue(/^Jo Example/);
  assert.equal(
    await link.getAttribute('href'),
    'https://alethical.com/legislators/jo-example#policy-ads',
  );
  await where.getByText('In Policy ads, after Chief-Authored Bills', { exact: true }).waitFor();
  await noSidewaysScroll(page, 'Legislator placement');
  await page.getByRole('button', { name: 'Clear bill' }).click();
  await checkBillRequirements(page, 'Ad', false);
  assert.equal(
    await link.getAttribute('href'),
    'https://alethical.com/legislators/jo-example#policy-ads',
  );
  await page.getByRole('radio', { name: 'Print ad' }).check();
  assert.equal(await where.count(), 0);
  await expect(page.getByPlaceholder('Search by bill number or title')).toHaveCount(0);
  await checkBillRequirements(page, 'Ad', false);
  const sponsor = page.getByLabel('Sponsor type');
  await expect(sponsor.locator('option:checked')).toHaveText('Choose');
  await page.getByLabel('What do you want to say?').fill('Please read our ad.');
  await page.getByLabel('Paid for by').fill('Example PAC');
  await page.getByLabel('Email').fill('ads@example.org');
  await page.getByRole('button', { name: 'Submit request' }).click();
  await expect(sponsor).toBeFocused();
  assert.equal(writes.length, 0);
});

test('A profile request never silently drops a bill with no citable sections', async (t) => {
  const { browser, origin } = await openBrowser(t);
  let failBill = true;
  const { page, writes } = await stubbedPage(browser, origin, {
    answer: (method, path, body, url) => {
      if (path === '/finance/people' && url.searchParams.get('type') === 'candidates')
        return {
          data: { rows: [{ kind: 'candidate', name: 'Sam Example', id: 'abc123' }], total: 1 },
        };
      if (failBill && path === `/finance/policy-ads/bills/${BILL_KEY}`) return { status: 503 };
      if (path === `/finance/policy-ads/bills/${BILL_KEY}`)
        return { data: { ...CITABLE, versions: [{ ...CITABLE.versions[0], sections: [] }] } };
      if (method === 'POST') return saved(NEW_ID);
      if (path === `/finance/policy-ads/requests/${NEW_ID}`) return saved(NEW_ID);
    },
  });
  await page.goto(origin + '/policy-ads/new');
  await page.getByRole('radio', { name: /candidate or legislator profile/ }).check();
  await page.getByPlaceholder('Search by name').fill('Sam');
  await page.getByRole('button', { name: /Sam Example/ }).click();
  // Choosing a profile moves focus to it on the next frame. Filling the bill
  // field before then can send the text to the wrong box.
  await expect(
    page.getByRole('textbox', { name: 'Candidate or legislator profile', exact: true }),
  ).toBeFocused();
  await page.getByPlaceholder('Search by bill number or title').fill('5162');
  await page.getByRole('button', { name: /HF 5162/ }).click();
  const retry = page.getByRole('button', { name: 'Try again' });
  await expect(retry).toBeVisible();
  await expect(page.getByText(/We don’t have sections/)).toHaveCount(0);
  failBill = false;
  await retry.click();
  await page.getByText('As introduced · May 17, 2026').waitFor();
  await page.getByRole('radio', { name: 'Support this bill' }).check();
  await page.getByLabel('What do you want to say?').fill('Please keep this draft');
  await page.getByLabel('Sponsor type').selectOption('pac');
  await page.getByLabel('Paid for by').fill('Example PAC');
  await page.getByLabel('Email').fill('ads@example.org');
  const submit = page.getByRole('button', { name: 'Submit request' });
  await submit.click();
  await expect(page.getByPlaceholder('Search by bill number or title')).toBeFocused();
  await expect(page.getByText(/Clear the bill to continue/)).toBeVisible();
  assert.equal(writes.length, 0);
  await page.getByRole('button', { name: 'Clear bill' }).click();
  await expect(page.getByLabel('What do you want to say?')).toHaveValue('Please keep this draft');
  await submit.click();
  await page.waitForURL(`**/policy-ads/${NEW_ID}**`);
  assert.equal(writes.length, 1);
  assert.equal(writes[0].body.bill, undefined);
  assert.equal(writes[0].body.profile.id, 'abc123');
});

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
  await page.getByRole('radio', { name: 'Video ad on a bill page' }).check();
  await expect(page.getByLabel('Sponsor type').locator('option:checked')).toHaveText('Choose');
  await page
    .getByText('Have a finished video or supporting files? We’ll email you to collect them.')
    .waitFor();
  await expect(
    page.getByRole('region', { name: 'Ad requirements' }).getByText(PRICING_LINE, { exact: true }),
  ).toBeVisible();
  await checkBillRequirements(page, 'Ad', false);

  // Submitting before choosing a bill keeps the reader on the bill field.
  await page.getByRole('button', { name: 'Submit request' }).click();
  assert.equal(await page.evaluate(() => document.activeElement?.id), 'ra-bill');
  assert.equal(writes.length, 0);

  await page.getByRole('searchbox', { name: 'Bill this ad is about', exact: true }).fill('5162');
  await page.getByRole('button', { name: /HF 5162/ }).click();
  await checkBillRequirements(page, 'Ad', true);
  await page.getByLabel('Cited section').waitFor();
  await page.getByText('As introduced · May 17, 2026').waitFor();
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
  await checkBillRequirements(page, 'Position', false);
  await expect(page.getByText(PRICING_LINE)).toHaveCount(0);
  assert.equal(await page.getByLabel('Paid for by').count(), 0);
  await expect(page.getByLabel('Sponsor type')).toHaveCount(0);
  await page
    .getByRole('searchbox', { name: 'Bill you support or oppose', exact: true })
    .fill('HF 5162');
  await page.getByRole('button', { name: /HF 5162/ }).click();
  await checkBillRequirements(page, 'Position', true);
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
  await expect(page.getByRole('radio', { name: 'Video ad on a bill page' })).toBeChecked();
  await expect(page.getByLabel('Sponsor type')).toHaveValue('company');
  await expect(
    page.getByRole('textbox', { name: 'Bill this ad is about', exact: true }),
  ).toHaveValue(/^HF 5162/);
  await expect(page.getByRole('radio', { name: 'Support this bill' })).toBeChecked();
  assert.equal(await page.getByLabel('Email').inputValue(), 'ads@example.org');
  await page.getByLabel('What do you want to say?').fill('Section 1 caps rates at ten percent.');
  await page.getByRole('button', { name: 'Resubmit request' }).click();
  await page.waitForURL(`**/policy-ads/${IN_REVIEW}**`);
  assert.equal(writes.length, 1);
  assert.equal(writes[0].method, 'PUT');
  assert.equal(writes[0].body.expected_revision, 3);
  assert.equal(writes[0].body.sponsor_type, 'company');
  assert.equal(writes[0].body.message, 'Section 1 caps rates at ten percent.');
});

test('Policy ad reviews is Page not found for an account that is not an admin', async (t) => {
  const { browser, origin } = await openBrowser(t);
  const { page } = await stubbedPage(browser, origin, { admin: false });
  await page.goto(origin + '/admin/policy-ads');
  await page.getByText('Couldn’t find that page').waitFor();
  assert.equal(await page.getByText('Policy ad reviews').count(), 0);
});

test('Staff set public ad text, approve a text-only video ad, and suspend a live one', async (t) => {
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

  await page.getByLabel(AD_TEXT, { exact: true }).fill('Ten percent cap');
  await page.getByText(OK_LINE, { exact: true }).waitFor();
  await page.getByRole('button', { name: 'Approve' }).click();
  await page.getByText('Approved', { exact: true }).first().waitFor();
  assert.deepEqual(
    writes.map((write) => [write.path, write.body]),
    [
      [
        `/admin/policy-ads/requests/${IN_REVIEW}/prepare`,
        {
          expected_revision: 1,
          public_message: 'Ten percent cap',
          video_file_id: null,
          captions_file_id: null,
        },
      ],
      [
        `/admin/policy-ads/requests/${IN_REVIEW}/review`,
        { expected_revision: 2, action: 'approve' },
      ],
    ],
  );
  // Changing an approved ad that has not started reopens its review.
  await page.getByLabel(AD_TEXT, { exact: true }).fill('Ten percent cap, starting 2027');
  await page.getByText(RESTART_LINE, { exact: true }).waitFor();
  await page.getByRole('button', { name: 'Approve' }).waitFor();

  // A live ad is read only; staff can only suspend it.
  await page.getByRole('button', { name: /Example Coalition/ }).click();
  await page.getByRole('heading', { name: 'Example Coalition' }).waitFor();
  await page.getByText('Live wording').waitFor();
  assert.equal(await page.getByLabel(AD_TEXT, { exact: true }).count(), 0);
  assert.equal(await page.getByRole('button', { name: 'Approve' }).count(), 0);
  await expect(page.getByRole('button', { name: /(?:Attach|Replace|Remove) video/ })).toHaveCount(
    0,
  );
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

test('Staff retry a private video preview and remove the video and captions before approving again', async (t) => {
  const { browser, origin } = await openBrowser(t);
  const video = { id: 'video-1', kind: 'video', filename: 'Example ad.mp4' };
  const captions = {
    id: 'captions-1',
    kind: 'captions',
    content_type: 'text/vtt',
    filename: 'Example ad.vtt',
  };
  const mediaPath = '/signed-ad-preview.mp4';
  const previewUrl = origin + mediaPath;
  const captionsUrl = origin + '/signed-ad-preview.vtt';
  const publicMessage = 'Ten percent cap';
  const mediaReadPath = `/admin/policy-ads/files/${video.id}`;
  const requestPath = `/admin/policy-ads/requests/${IN_REVIEW}`;
  let failPreview = true;
  let previewReads = 0;
  let review = adminView(
    IN_REVIEW,
    { status: 'approved', approved_revision_number: 1 },
    {
      video_file: video,
      prepared: {
        public_message: publicMessage,
        captions_file: captions,
        prepared_at: '2026-12-09T16:00:00Z',
      },
    },
  );
  const { page, writes } = await stubbedPage(browser, origin, {
    admin: true,
    answer: (method, path, body) => {
      if (path === mediaReadPath) {
        previewReads += 1;
        return failPreview ? { status: 503 } : { data: { url: previewUrl } };
      }
      if (path === `/admin/policy-ads/files/${captions.id}`) return { data: { url: captionsUrl } };
      if (path === requestPath) return { data: review };
      if (path === requestPath + '/prepare') {
        // Match the API: captions require a video.
        if (!body.video_file_id && body.captions_file_id) return { status: 422 };
        review = {
          ...review,
          status: 'in_review',
          revision_number: 2,
          approved_revision_number: null,
          current: {
            ...review.current,
            revision_number: 2,
            video_file: body.video_file_id ? video : null,
            prepared: {
              ...review.current.prepared,
              public_message: body.public_message,
              captions_file: body.captions_file_id ? captions : null,
            },
          },
        };
        return { data: review };
      }
      if (path === requestPath + '/review') {
        review = { ...review, status: 'approved', approved_revision_number: 2 };
        return { data: review };
      }
    },
  });
  await page.route(isQueue, (route) => {
    const status = new URL(route.request().url()).searchParams.get('status');
    const items = review.status === status ? [review] : [];
    return route.fulfill({ json: { data: items, total: items.length } });
  });
  await page.route(previewUrl, (route) =>
    route.fulfill({
      path: fileURLToPath(
        new URL('../../frontend/public/media/hf-5162/access-to-credit.mp4', import.meta.url),
      ),
      contentType: 'video/mp4',
    }),
  );
  await page.route(captionsUrl, (route) =>
    route.fulfill({
      body: 'WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nExample ad\n',
      contentType: 'text/vtt',
    }),
  );
  await page.goto(`${origin}/admin/policy-ads?request=${IN_REVIEW}`);
  const approve = page.getByRole('button', { name: 'Approve', exact: true });
  await expect(page.getByText('Couldn’t load the video preview')).toBeVisible();
  const readsBeforeRetry = previewReads;
  failPreview = false;
  await page.getByRole('button', { name: 'Try again', exact: true }).click();
  const player = page.locator('video[controls]');
  await expect(player).toHaveAttribute('src', previewUrl);
  await expect(player.locator('track[kind="captions"]')).toHaveAttribute('src', captionsUrl);
  assert.ok(previewReads > readsBeforeRetry);
  // A failed subtitle download must never look like a video without captions.
  await player.locator('track').dispatchEvent('error');
  await expect(page.getByText('Couldn’t load the video preview')).toBeVisible();
  await page.getByRole('button', { name: 'Try again', exact: true }).click();
  await expect(player.locator('track')).toHaveAttribute('src', captionsUrl);
  await expect(approve).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Replace video' })).toBeVisible();
  await page.getByRole('button', { name: 'Remove video' }).click();
  await expect(player).toHaveCount(0);
  await expect(
    page.getByText('No video attached. This ad will appear as text only.'),
  ).toBeVisible();
  await expect(page.getByRole('button', { name: 'Attach video' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Remove video' })).toHaveCount(0);
  await expect(page.getByText(RESTART_LINE, { exact: true })).toBeVisible();
  await expect(page.getByLabel(AD_TEXT, { exact: true })).toHaveValue(publicMessage);
  await approve.click();
  await expect(approve).toHaveCount(0);
  assert.deepEqual(
    writes.map(({ path, body }) => [path, body]),
    [
      [
        requestPath + '/prepare',
        {
          expected_revision: 1,
          public_message: publicMessage,
          video_file_id: null,
          captions_file_id: null,
        },
      ],
      [requestPath + '/review', { expected_revision: 2, action: 'approve' }],
    ],
  );
  const readsBeforeReload = previewReads;
  await page.reload();
  await expect(
    page.getByText('No video attached. This ad will appear as text only.'),
  ).toBeVisible();
  assert.equal(
    previewReads,
    readsBeforeReload,
    'Reopening the saved request does not look up the removed video',
  );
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
  assert.equal(await page.getByLabel(AD_TEXT, { exact: true }).count(), 0);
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

const SCHEDULED = '44444444-4444-4444-8444-444444444444';

/** Where the Schedule section ends and Save schedule sits: neither may move
 * when "Schedule saved" or the error appears. */
async function scheduleBox(page) {
  return page.evaluate(() => {
    const section = document.querySelector('section[aria-label="Schedule"]');
    const button = document.getElementById('ad-save');
    const b = button.getBoundingClientRect();
    return {
      bottom: Math.round(section.getBoundingClientRect().bottom + scrollY),
      button: [
        Math.round(b.left),
        Math.round(b.top + scrollY),
        Math.round(b.width),
        Math.round(b.height),
      ],
    };
  });
}

async function boxesAtEachWidth(page) {
  const boxes = {};
  for (const width of [375, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await page.evaluate(
      () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))),
    );
    boxes[width] = await scheduleBox(page);
  }
  await page.setViewportSize({ width: 1280, height: 900 });
  return boxes;
}

/** Full-page screenshots at phone, tablet and computer widths, written only
 * when POLICY_AD_SHOTS names a folder. */
async function shoot(page, name) {
  const dir = process.env.POLICY_AD_SHOTS;
  if (!dir) return;
  for (const width of [375, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await page.evaluate(
      () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))),
    );
    await page.screenshot({ path: `${dir}/${name}-${width}.png`, fullPage: true });
  }
  await page.setViewportSize({ width: 1280, height: 900 });
}

test('Staff schedule an approved ad: dates in order, only changes sent, saved or kept on failure', async (t) => {
  const { browser, origin } = await openBrowser(t);
  const placement = {
    placement_number: 1005,
    record_path: null,
    state: 'scheduled',
    runs_from: null,
    runs_until: null,
    amount_paid_cents: null,
    suspended_on: null,
  };
  let view = adminView(SCHEDULED, {
    status: 'approved',
    approved_revision_number: 1,
    placement: { placement_number: 1005, record_path: null, state: 'scheduled' },
    placements: [placement],
  });
  let fail = true;
  let refuse = false;
  const { page, writes } = await stubbedPage(browser, origin, {
    admin: true,
    answer: (method, path, body) => {
      if (path === `/admin/policy-ads/requests/${SCHEDULED}`) return { data: view };
      if (method === 'PATCH' && path === '/admin/policy-ads/placements/1005') {
        if (refuse) return { status: 422 };
        if (fail) {
          fail = false;
          return { status: 503 };
        }
        Object.assign(placement, body);
        view = { ...view, placements: [{ ...placement }] };
        return { data: view };
      }
    },
  });
  await page.route(isQueue, (route) => {
    const status = new URL(route.request().url()).searchParams.get('status');
    const items = status === 'approved' ? [view] : [];
    return route.fulfill({ json: { data: items, total: items.length } });
  });
  await page.goto(origin + '/admin/policy-ads');
  await page.getByRole('heading', { name: 'Approved', exact: true }).waitFor();
  await page.getByText('No requests waiting for review').waitFor();
  await page.getByRole('region', { name: 'Schedule' }).waitFor();
  const save = page.locator('#ad-save');
  assert.equal(await save.getAttribute('aria-disabled'), 'true', 'Save waits for a change');
  await shoot(page, 'schedule-empty');
  const quiet = await boxesAtEachWidth(page);

  await page.getByLabel('First day').fill('2026-12-20');
  await page.getByLabel('Last day (optional)').fill('2026-12-10');
  await page.getByLabel('Amount paid (optional)').fill('1,500');
  await save.click();
  await page.getByText('The last day can’t be before the first day').waitFor();
  assert.equal(await page.evaluate(() => document.activeElement?.id), 'ad-last');
  assert.equal(await page.getByLabel('Last day (optional)').getAttribute('aria-invalid'), 'true');
  assert.equal(writes.length, 0, 'Dates out of order are never sent');
  await shoot(page, 'schedule-order-error');

  await page.getByLabel('Last day (optional)').fill('2026-12-31');
  await save.click();
  await page.getByRole('alert').getByText('Couldn’t save the schedule. Try again').waitFor();
  assert.equal(await save.getAttribute('aria-disabled'), null);
  assert.equal(await save.evaluate((button) => button.textContent.includes('Try again')), true);
  assert.equal(await page.getByRole('button', { name: 'Try again' }).count(), 1);
  assert.equal(await page.getByLabel('First day').inputValue(), '2026-12-20');
  assert.equal(await page.getByLabel('Last day (optional)').inputValue(), '2026-12-31');
  assert.equal(await page.getByLabel('Amount paid (optional)').inputValue(), '1,500');
  assert.deepEqual(await boxesAtEachWidth(page), quiet, 'The error moves nothing');
  await shoot(page, 'schedule-failed');

  await page.getByRole('button', { name: 'Try again' }).click();
  await page.getByRole('status').getByText('Schedule saved').waitFor();
  assert.equal(await page.getByRole('button', { name: 'Save schedule' }).count(), 1);
  assert.equal(await save.getAttribute('aria-disabled'), 'true', 'Save is unavailable again');
  assert.equal(await page.evaluate(() => document.activeElement?.id), 'ad-save');
  assert.deepEqual(await boxesAtEachWidth(page), quiet, 'Schedule saved moves nothing');
  await shoot(page, 'schedule-saved');
  const expected = {
    runs_from: '2026-12-20',
    runs_until: '2026-12-31',
    amount_paid_cents: 150000,
  };
  assert.deepEqual(
    writes.map((write) => [write.method, write.path, write.body]),
    [
      ['PATCH', '/admin/policy-ads/placements/1005', expected],
      ['PATCH', '/admin/policy-ads/placements/1005', expected],
    ],
  );

  // A later change sends only the field that changed.
  await page.getByLabel('Amount paid (optional)').fill('2,000');
  assert.equal(await page.getByText('Schedule saved').count(), 0);
  await save.click();
  await page.getByText('Schedule saved').waitFor();
  assert.deepEqual(writes[2].body, { amount_paid_cents: 200000 });

  // A save the server refuses with no reason keeps every entry and the
  // button's own label, and the line beside it still moves nothing.
  refuse = true;
  await page.getByLabel('Amount paid (optional)').fill('2,500');
  await save.click();
  await page.getByRole('alert').getByText('Not saved. Your entries are kept.').waitFor();
  assert.equal(await page.getByRole('button', { name: 'Save schedule' }).count(), 1);
  assert.equal(await page.getByRole('button', { name: 'Try again' }).count(), 0);
  assert.equal(await save.getAttribute('aria-disabled'), null);
  assert.equal(await page.getByLabel('Amount paid (optional)').inputValue(), '2,500');
  assert.deepEqual(await boxesAtEachWidth(page), quiet, 'The refusal moves nothing');
  await shoot(page, 'schedule-refused');
  await noSidewaysScroll(page, 'The schedule');
});

test('A suspended ad’s schedule reads only, with a missing amount Not recorded', async (t) => {
  const { browser, origin } = await openBrowser(t);
  const view = adminView(SCHEDULED, {
    status: 'suspended',
    placement: { placement_number: 1005, record_path: '/placements/1005', state: 'suspended' },
    placements: [
      {
        placement_number: 1005,
        record_path: '/placements/1005',
        state: 'suspended',
        runs_from: '2026-11-26',
        runs_until: null,
        amount_paid_cents: null,
        suspended_on: '2026-12-01',
      },
    ],
  });
  const { page } = await stubbedPage(browser, origin, {
    admin: true,
    answer: (method, path) => {
      if (path === `/admin/policy-ads/requests/${SCHEDULED}`) return { data: view };
    },
  });
  await page.route(isQueue, (route) => {
    const status = new URL(route.request().url()).searchParams.get('status');
    const items = status === 'suspended' ? [view] : [];
    return route.fulfill({ json: { data: items, total: items.length } });
  });
  await page.goto(origin + '/admin/policy-ads');
  const schedule = page.getByRole('region', { name: 'Schedule' });
  await schedule.waitFor();
  assert.equal(await schedule.innerText().then((text) => text.includes('Nov 26, 2026')), true);
  await schedule.getByText('Not recorded').waitFor();
  assert.equal(await schedule.locator('input, button').count(), 0);
  assert.equal(await page.getByRole('button', { name: 'Suspend', exact: true }).count(), 0);
  await shoot(page, 'schedule-suspended');
});

test('A written position goes Live on approval with no schedule, and stays listed once taken down', async (t) => {
  const { browser, origin } = await openBrowser(t);
  let view = adminView(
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
    answer: (method, path) => {
      if (path === `/admin/policy-ads/requests/${WRITTEN}`) return { data: view };
      if (path === `/admin/policy-ads/requests/${WRITTEN}/review`) {
        // The server publishes a written position on approval: running, no record.
        view = {
          ...view,
          status: 'approved',
          approved_revision_number: 1,
          placement: { placement_number: 1006, record_path: null, state: 'running' },
          placements: [
            {
              placement_number: 1006,
              record_path: null,
              state: 'running',
              runs_from: '2026-12-09',
              runs_until: null,
              amount_paid_cents: null,
              suspended_on: null,
            },
          ],
        };
        return { data: view };
      }
      if (path === `/admin/policy-ads/requests/${WRITTEN}/suspend`) {
        view = {
          ...view,
          status: 'suspended',
          placement: { placement_number: 1006, record_path: null, state: 'suspended' },
        };
        return { data: view };
      }
    },
  });
  await page.route(isQueue, (route) => {
    const status = new URL(route.request().url()).searchParams.get('status');
    const items = view.status === status ? [view] : [];
    return route.fulfill({ json: { data: items, total: items.length } });
  });
  await page.goto(origin + '/admin/policy-ads');
  await page.getByRole('heading', { name: 'Waiting for review' }).waitFor();
  await page.getByRole('button', { name: 'Approve' }).click();

  // It moves to Live at once, with its byline and side and no paid-ad parts.
  const live = page.getByRole('region', { name: 'Live' });
  await live.getByText('Example Group').waitFor();
  await page.getByText('By Sam Example, Example Group').first().waitFor();
  assert.equal(await page.getByRole('region', { name: 'Schedule' }).count(), 0);
  assert.equal(await page.getByText('Amount paid').count(), 0);
  assert.equal(await page.getByText('Paid for by').count(), 0);
  assert.equal(
    await page.getByRole('link', { name: /View on Alethical.com/ }).getAttribute('href'),
    `https://alethical.com/bills/${BILL_KEY}#written-positions`,
  );
  const hrefs = await page.locator('a').evaluateAll((as) => as.map((a) => a.href));
  assert.equal(
    hrefs.some((href) => href.includes('/placements/')),
    false,
  );
  await shoot(page, 'written-live');

  await page.getByLabel('Reason for suspending').fill('The author asked us to take it down.');
  await page.getByRole('button', { name: 'Suspend' }).click();
  await live.getByText('Suspended', { exact: true }).waitFor();
  assert.equal(await live.getByText('Example Group').count(), 1, 'It stays in admin');
  assert.deepEqual(
    writes.map((write) => [write.path, write.body]),
    [
      [`/admin/policy-ads/requests/${WRITTEN}/review`, { expected_revision: 1, action: 'approve' }],
      [
        `/admin/policy-ads/requests/${WRITTEN}/suspend`,
        { expected_revision: 1, reason: 'The author asked us to take it down.' },
      ],
    ],
  );
  // Reloading keeps it reachable under Live as Suspended.
  await page.reload();
  await page.getByRole('region', { name: 'Live' }).getByText('Example Group').waitFor();
  assert.equal(await page.getByRole('region', { name: 'Schedule' }).count(), 0);
});

test('The buyer sees an approved written position as Live, never a placement record or a suspension reason', async (t) => {
  const { browser, origin } = await openBrowser(t);
  const reason = 'The author asked us to take it down.';
  let written = adminView(
    WRITTEN,
    {
      status: 'approved',
      request_type: 'bill_written',
      payer_name: null,
      author: { name: 'Sam Example', organization: null },
      placement: { placement_number: 1006, record_path: null, state: 'running' },
    },
    { payer_name: null, sponsor_type: null },
  );
  const { page } = await stubbedPage(browser, origin, {
    answer: (method, path) => {
      if (path === '/finance/policy-ads/requests') return { data: [written] };
      if (path === `/finance/policy-ads/requests/${WRITTEN}`)
        return {
          data: { ...written, placement: { ...written.placement, runs_from: '2026-12-09' } },
        };
    },
  });
  for (const address of ['/policy-ads', `/policy-ads/${WRITTEN}`]) {
    await page.goto(origin + address);
    await page.getByText('Live', { exact: true }).first().waitFor();
    assert.equal(await page.getByText('Approved', { exact: true }).count(), 0, address);
    assert.equal(
      await page.getByRole('link', { name: /View on Alethical.com/ }).getAttribute('href'),
      `https://alethical.com/bills/${BILL_KEY}#written-positions`,
    );
    const hrefs = await page.locator('a').evaluateAll((as) => as.map((a) => a.href));
    assert.equal(
      hrefs.some((href) => href.includes('/placements/')),
      false,
      address,
    );
  }

  // Once suspended, both buyer screens say Suspended and never show the staff reason,
  // even if a server sent it.
  written = {
    ...written,
    status: 'suspended',
    placement: { placement_number: 1006, record_path: null, state: 'suspended' },
    history: [
      ...written.history,
      { kind: 'approved', revision_number: 1, at: '2026-12-09T16:00:00Z', note: null },
      { kind: 'suspended', revision_number: 1, at: '2026-12-10T16:00:00Z', note: reason },
    ],
  };
  for (const address of ['/policy-ads', `/policy-ads/${WRITTEN}`]) {
    await page.goto(origin + address);
    await page.getByText('Suspended', { exact: true }).first().waitFor();
    assert.equal(
      await page.evaluate((text) => document.body.innerText.includes(text), reason),
      false,
      address,
    );
  }
});

test('On a phone, picking a request moves to its detail once it loads, labelled by section heading', async (t) => {
  const { browser, origin } = await openBrowser(t);
  const ids = Array.from(
    { length: 30 },
    (_, i) => `00000000-0000-4000-8000-${String(100 + i).padStart(12, '0')}`,
  );
  const views = Object.fromEntries(
    ids.map((id, i) => [
      id,
      adminView(
        id,
        { payer_name: `Example Group ${i + 1}` },
        { payer_name: `Example Group ${i + 1}` },
      ),
    ]),
  );
  const { page } = await stubbedPage(browser, origin, { admin: true });
  await page.route(isQueue, (route) => {
    const status = new URL(route.request().url()).searchParams.get('status');
    const items = status === 'in_review' ? ids.map((id) => views[id]) : [];
    return route.fulfill({ json: { data: items, total: items.length } });
  });
  // The detail answers late, as a real server does, so the jump must wait for it.
  await page.route(
    (url) => url.pathname.startsWith('/api/v1/admin/policy-ads/requests/'),
    async (route) => {
      const id = new URL(route.request().url()).pathname.split('/').pop();
      await new Promise((resolve) => setTimeout(resolve, 400));
      return route.fulfill({ json: { data: views[id] } });
    },
  );
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto(origin + '/admin/policy-ads');
  const rows = page.getByRole('region', { name: 'Waiting for review' }).getByRole('button');
  await rows.nth(29).waitFor();
  await rows.nth(24).scrollIntoViewIfNeeded();
  await page.evaluate(() => (window.__listY = window.scrollY));
  await rows.nth(24).click();
  await page.waitForFunction(
    () => document.activeElement?.id === 'ad-h' && document.activeElement.textContent?.trim(),
  );
  const heading = await page.evaluate(() => {
    const head = document.getElementById('ad-h');
    const box = head.getBoundingClientRect();
    // Nothing (such as a top bar) covers the heading's first line.
    const seen = head.contains(document.elementFromPoint(box.left + 8, box.top + 4));
    return { top: box.top, seen, text: document.body.innerText };
  });
  assert.ok(heading.top >= 0 && heading.top < 120, `detail heading sits at ${heading.top}`);
  assert.equal(heading.seen, true);
  assert.equal(heading.text.includes('laws.0.1.0'), false);
  assert.match(heading.text, /Surrounding bill text\s+SEC\. 1 · FINANCE CHARGE FOR LOANS/);
  // Each paragraph is its own block, and struck wording is marked for every reader.
  const text = page.locator('.ar-text [data-cited]');
  assert.equal(await text.locator('p').count(), 2);
  assert.equal(await text.locator('del').textContent(), 'removed from current law: eighteen');
  assert.equal(
    await text.locator('del').evaluate((el) => getComputedStyle(el).textDecorationLine),
    'line-through',
  );

  // Back returns to the list where the reader left it.
  const listY = await page.evaluate(() => window.__listY);
  await page.goBack();
  await page.waitForFunction((y) => Math.abs(window.scrollY - y) < 4, listY, { timeout: 5000 });
});

const DECLINED = '55555555-5555-4555-8555-555555555555';

test('Staff decline with a reason: it leaves Waiting for review and the buyer sees the reason', async (t) => {
  const { browser, origin } = await openBrowser(t);
  const reason = 'We do not run ads that name a candidate on a bill page.';
  let request = adminView(DECLINED);
  const { page, writes } = await stubbedPage(browser, origin, {
    admin: true,
    answer: (method, path, body) => {
      if (path === `/admin/policy-ads/requests/${DECLINED}`) return { data: request };
      if (path === `/admin/policy-ads/requests/${DECLINED}/review`) {
        request = {
          ...request,
          status: 'declined',
          history: [
            ...request.history,
            { kind: 'declined', revision_number: 1, at: '2026-12-09T17:00:00Z', note: body.note },
          ],
        };
        return { data: request };
      }
      if (path === '/finance/policy-ads/requests') return { data: [request] };
      if (path === `/finance/policy-ads/requests/${DECLINED}`) return { data: request };
    },
  });
  await page.route(isQueue, (route) => {
    const status = new URL(route.request().url()).searchParams.get('status');
    const items = status === request.status ? [request] : [];
    return route.fulfill({ json: { data: items, total: items.length } });
  });
  await page.goto(origin + '/admin/policy-ads');
  const waiting = page.getByRole('region', { name: 'Waiting for review' });
  await waiting.getByRole('button', { name: /Example Policy Group/ }).waitFor();
  await page.getByRole('heading', { name: 'Example Policy Group' }).waitFor();

  // Decline waits for a reason.
  await page.getByRole('button', { name: 'Decline' }).click({ force: true });
  assert.equal(writes.length, 0, 'Decline waits for a reason');
  await page.getByLabel('Reason the customer sees').fill(reason);
  await page.getByRole('button', { name: 'Decline' }).click();
  await page.getByText('Declined', { exact: true }).first().waitFor();
  assert.deepEqual(
    writes.map((write) => [write.method, write.path]),
    [['POST', `/admin/policy-ads/requests/${DECLINED}/review`]],
  );
  assert.deepEqual(writes[0].body, { expected_revision: 1, action: 'decline', note: reason });
  assert.equal(await page.getByRole('button', { name: 'Decline', exact: true }).count(), 0);
  assert.equal(await page.getByRole('button', { name: 'Approve', exact: true }).count(), 0);

  // On a fresh visit it is no longer waiting, and nothing counts as pending.
  await page.reload();
  await page.getByRole('heading', { name: 'Policy ad reviews' }).waitFor();
  await page.getByText('No requests waiting for review').waitFor();
  assert.equal(await page.getByText(/pending/).count(), 0);

  // The buyer's list and the request itself say Declined with the reason, and
  // offer no way to see it on alethical.com.
  for (const address of ['/policy-ads', `/policy-ads/${DECLINED}`]) {
    await page.goto(origin + address);
    await page.getByText(reason).waitFor();
    await page.getByText('Declined', { exact: true }).first().waitFor();
    assert.equal(
      await page.getByRole('link', { name: /View on Alethical.com/ }).count(),
      0,
      address,
    );
    const hrefs = await page.locator('a').evaluateAll((as) => as.map((a) => a.href));
    assert.equal(
      hrefs.some((href) => {
        const host = new URL(href).hostname;
        return host === 'alethical.com' || host.endsWith('.alethical.com');
      }),
      false,
      address,
    );
  }
});

/** Whether the buyer-OK line shows directly above Approve: the very next element
 * holds the button, and the line ends above it. */
async function okAboveApprove(page) {
  const line = page.getByText(OK_LINE, { exact: true });
  if ((await line.count()) !== 1 || !(await line.isVisible())) return false;
  return line.evaluate((el) => {
    const button = [...document.querySelectorAll('button')].find(
      (b) => b.textContent.trim() === 'Approve',
    );
    const next = el.nextElementSibling;
    return (
      !!button &&
      !!next?.contains(button) &&
      el.getBoundingClientRect().bottom <= button.getBoundingClientRect().top
    );
  });
}

test('Paid ad text starts empty for staff; a written position keeps its author’s words', async (t) => {
  const { browser, origin } = await openBrowser(t);
  const BUYER = 'Section 1 caps credit card interest at ten percent a year.';
  const STAFF = 'Ask your legislator about HF 5162’s ten percent cap.';
  const AUTHOR = 'Section 1 lets nonprofits apply for grants. We support it.';
  for (const width of [375, 768, 1440]) {
    let review = adminView(IN_REVIEW);
    const written = adminView(
      WRITTEN,
      {
        request_type: 'bill_written',
        payer_name: null,
        author: { name: 'Sam Example', organization: null },
      },
      { payer_name: null, sponsor_type: null, message: AUTHOR },
    );
    const { page, writes } = await stubbedPage(browser, origin, {
      admin: true,
      answer: (method, path, body) => {
        if (path === `/admin/policy-ads/requests/${IN_REVIEW}`) return { data: review };
        if (path === `/admin/policy-ads/requests/${IN_REVIEW}/prepare`) {
          review = adminView(
            IN_REVIEW,
            { revision_number: 2 },
            {
              revision_number: 2,
              prepared: {
                public_message: body.public_message,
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
        if (path === `/admin/policy-ads/requests/${WRITTEN}`) return { data: written };
      },
    });
    await page.route(isQueue, (route) => {
      const status = new URL(route.request().url()).searchParams.get('status');
      const items = [review, written].filter((item) => item.status === status);
      return route.fulfill({ json: { data: items, total: items.length } });
    });
    await page.setViewportSize({ width, height: 900 });

    // 1. A new paid ad: Ad text is empty, never the buyer's message,
    // and Approve stays unavailable.
    await page.goto(`${origin}/admin/policy-ads?request=${IN_REVIEW}`);
    const wording = page.getByLabel(AD_TEXT, { exact: true });
    await wording.waitFor();
    assert.equal(await wording.inputValue(), '', `${width}: Ad text starts empty`);
    await page.getByText(BUYER).first().waitFor();
    const approve = page.getByRole('button', { name: 'Approve', exact: true });
    assert.equal(await approve.getAttribute('aria-disabled'), 'true', `${width}: Approve waits`);
    await approve.click({ force: true });
    assert.equal(writes.length, 0, `${width}: an empty wording is never sent`);
    assert.equal(
      await okAboveApprove(page),
      true,
      `${width}: the buyer-OK line sits above Approve`,
    );
    await noSidewaysScroll(page, `Ad text at ${width}`);
    await shoot(page, `public-wording-empty-${width}`);

    // 2. Staff type the wording and save it with their decision; reopening
    // the request shows the saved words.
    await wording.fill(STAFF);
    assert.equal(await approve.getAttribute('aria-disabled'), null);
    assert.equal(await okAboveApprove(page), true, `${width}: the line stays once typed`);
    await approve.click();
    await page.getByText('Approved', { exact: true }).first().waitFor();
    assert.deepEqual(writes[0].body, {
      expected_revision: 1,
      public_message: STAFF,
      video_file_id: null,
      captions_file_id: null,
    });
    await page.reload();
    await wording.waitFor();
    assert.equal(await wording.inputValue(), STAFF, `${width}: reopening shows the saved words`);

    // 3. A written position has no Ad text: it publishes the author's
    // own words, and Approve is available.
    await page.goto(`${origin}/admin/policy-ads?request=${WRITTEN}`);
    await page.getByText(AUTHOR).first().waitFor();
    assert.equal(await page.getByLabel(AD_TEXT, { exact: true }).count(), 0);
    assert.equal(
      await page.getByText(OK_LINE).count(),
      0,
      `${width}: a written position asks no buyer OK`,
    );
    assert.equal(
      await page
        .getByRole('button', { name: 'Approve', exact: true })
        .getAttribute('aria-disabled'),
      null,
      `${width}: a written position can be approved as written`,
    );
    await page.close();
  }
});
