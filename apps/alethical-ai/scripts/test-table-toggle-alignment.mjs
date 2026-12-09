// A toggle that opens a table cell, or a phone card's value, sits on the first line with
// the other values. A general toggle style once pushed these 5 to 14px low; jsdom tests
// cannot see that, so this check renders the real app in Chromium with sample records.
import assert from 'node:assert/strict';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { chromium } from '@playwright/test';
import { createServer } from 'vite';
import { installBrowserAccount } from './browser-account.mjs';

const cite = [
  {
    source: 'Minnesota Legislature',
    locator: 'Committee page',
    source_url: 'https://www.house.mn.gov/',
    retrieved_at: '2026-12-01',
  },
];
const committee = (id, title, bills) => ({
  id,
  title,
  kind: 'record',
  fields: { chamber: 'house', members: 14, bills_referred: bills.length },
  referred_bills: bills,
  citations: cite,
  qualifications: [],
  export_rows: {},
});
const committees = {
  state: 'ready',
  title: 'Committees',
  scope: { kind: 'research', topic: 'bills', tab: 'committees', q: '', year: 2026 },
  source_version: 'v1',
  active_tab: 'committees',
  tabs: [{ id: 'committees', label: 'Committees' }],
  total: 1,
  has_more: false,
  gaps: [],
  findings: [
    committee(
      'c1',
      'Agriculture Finance and Policy',
      Array.from({ length: 40 }, (_, i) => '2025-HF' + (1063 + i * 7)),
    ),
  ],
};
const ranking = {
  state: 'reported',
  year: 2026,
  years: [2026],
  scope_amount: '250000',
  has_more: false,
  version: 'v1',
  source: 'https://cfb.mn.gov/',
  rows: [
    {
      name: 'Precision Media Strategies',
      amount: '120000',
      records: 41,
      payers: 12,
      checked: 41,
      share: 48,
    },
    { name: null, amount: '8000', records: 7, payers: 3, checked: 0, share: 3.2 },
  ],
};
const unclear = {
  source: 'https://cfb.mn.gov/',
  has_more: false,
  rows: [
    {
      number: 1000,
      name: 'See attached',
      payer: 'Friends of Example',
      amount: '1200',
      type: 'Expenditure',
    },
  ],
};
const expenditures = {
  source_version: 'v1',
  year: 2026,
  total: 1,
  more: false,
  measure: { records: 1, amount: '1200', missing: 0 },
  rows: [
    {
      key: 1,
      kind: 'Expenditure',
      status: 'filed',
      filings: 1,
      date: '2026-10-01',
      payer: 'Friends of Example',
      payer_id: '',
      payee: 'Precision Media Strategies',
      purpose: 'Digital advertising',
      amount: '1200',
      source: 'https://cfb.mn.gov/',
    },
  ],
};
const fixtures = {
  '/api/v1/finance/access': { allowed: true, can_edit: false },
  '/api/v1/finance/research/bills': committees,
  '/api/v1/finance/investigations/vendor-ranking': ranking,
  '/api/v1/finance/investigations/unclear-payees': unclear,
  '/api/v1/finance/investigations/vendor-services': { services: [], years: [2026] },
  '/api/v1/finance/investigations/account-research': expenditures,
};

async function openApp(t) {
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
  const browser = await chromium.launch({ channel: process.env.PLAYWRIGHT_CHANNEL || 'chromium' });
  t.after(() => browser.close());
  return async (path, width) => {
    const page = await browser.newPage({ viewport: { width, height: 900 } });
    await page.route('**/*', (route) => {
      const url = new URL(route.request().url());
      if (url.origin !== origin) return route.abort();
      if (url.pathname.startsWith('/api/')) {
        const data = fixtures[url.pathname];
        return data ? route.fulfill({ json: { data } }) : route.fulfill({ status: 404, json: {} });
      }
      return route.continue();
    });
    await installBrowserAccount(page, origin);
    await page.goto(origin + path);
    return page;
  };
}

/**
 * The toggle's text top beside a reference: on a desktop row, the first other cell's
 * text; in a phone card (`dd` or a cell with a visible label), the gap below its label
 * against the same gap for a plain value in that card.
 */
async function measure(page, toggleText) {
  const summary = page.locator('summary', { hasText: toggleText }).first();
  await summary.waitFor();
  await page.evaluate(() => document.fonts.ready);
  return summary.evaluate((s) => {
    const textTop = (node, after) => {
      const range = document.createRange();
      if (after) range.setStartAfter(after);
      else range.setStart(node, 0);
      range.setEnd(node, node.childNodes.length);
      const rects = [...range.getClientRects()].filter((r) => r.height > 4 && r.width > 4);
      return Math.round(Math.min(...rects.map((r) => r.top)));
    };
    const visibleLabel = (cell) => {
      const label = cell.querySelector(':scope > .acct-cell-label');
      return label && getComputedStyle(label).display !== 'none' ? label : null;
    };
    const toggle = textTop(s);
    const dd = s.closest('dd');
    if (dd) {
      const gap = (value) =>
        textTop(value) - Math.round(value.previousElementSibling.getBoundingClientRect().bottom);
      const plain = [...dd.parentElement.closest('dl').querySelectorAll('dd')].find(
        (d) => d !== dd && !d.querySelector('details'),
      );
      return {
        toggle: gap(dd),
        other: gap(plain),
        what: 'gap below label vs ' + plain.previousElementSibling.textContent,
      };
    }
    const cell = s.closest('td, th');
    const ownLabel = visibleLabel(cell);
    if (ownLabel) {
      const row = cell.closest('tr');
      const plain = [...row.querySelectorAll(':scope > td')].find(
        (c) => c !== cell && visibleLabel(c),
      );
      const gap = (c, top) => top - Math.round(visibleLabel(c).getBoundingClientRect().bottom);
      return {
        toggle: gap(cell, toggle),
        other: gap(plain, textTop(plain, visibleLabel(plain))),
        what: 'gap below label vs ' + visibleLabel(plain).textContent,
      };
    }
    const row = cell.closest('tr');
    const other = [...row.querySelectorAll(':scope > td, :scope > th')].find(
      (c) => c !== cell && getComputedStyle(c).display !== 'none' && c.textContent.trim(),
    );
    return {
      toggle,
      other: textTop(other, other.querySelector(':scope > .acct-cell-label')),
      what: '"' + other.textContent.trim().slice(0, 24) + '"',
    };
  });
}

const cases = [
  ['/research/bills?tab=committees', '40 bills', 'Committee referred bills'],
  [
    '/research/vendors?tab=who-received-the-money',
    'Recipient name unclear',
    'Vendor ranking unclear recipient',
  ],
  [
    '/research/campaign-finance?tab=expenditures&year=2026',
    'Digital advertising',
    'Campaign account purpose',
  ],
];

for (const width of [1440, 390]) {
  test(`in-table toggles sit level with their row at ${width}px`, async (t) => {
    const open = await openApp(t);
    const off = [];
    for (const [path, toggleText, name] of cases) {
      const page = await open(path, width);
      const m = await measure(page, toggleText);
      if (Math.abs(m.toggle - m.other) > 2)
        off.push(`${name}: toggle ${m.toggle}px, ${m.what} ${m.other}px`);
      await page.close();
    }
    assert.deepEqual(off, [], `Toggles off their row's first line at ${width}px`);
  });
}
