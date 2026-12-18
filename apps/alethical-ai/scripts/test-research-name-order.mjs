// Run through alethical/tests/browser_checks/research_name_order.py (isolated real API).
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium, expect } from '@playwright/test';
import { createServer } from 'vite';
import { installBrowserAccount } from './browser-account.mjs';

assert.match(process.argv[2] || '', /^\d{1,5}$/);
const api = 'http://127.0.0.1:' + process.argv[2];
const server = await createServer({
  root: fileURLToPath(new URL('../', import.meta.url)),
  server: { host: '127.0.0.1', port: 0, proxy: { '/api/v1': api } },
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
let browser;
try {
  browser = await chromium.launch({ channel: process.env.PLAYWRIGHT_CHANNEL || 'chromium' });
  for (const width of [1280, 390]) {
    const page = await browser.newPage({ viewport: { width, height: 820 }, hasTouch: width < 768 });
    page.setDefaultTimeout(10000);
    await installBrowserAccount(page, origin);
    await page.route('**/*', (route) =>
      new URL(route.request().url()).origin === origin ? route.continue() : route.abort(),
    );
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    async function search(query, endpoint, param = 'q', label) {
      const answered = page.waitForResponse((r) => {
        const url = new URL(r.url());
        return url.pathname.endsWith(endpoint) && url.searchParams.get(param) === query;
      });
      const input = label
        ? page.getByRole('searchbox', { name: label, exact: true })
        : page.getByRole('searchbox').first();
      await input.fill(query);
      await input.press('Enter');
      const response = await answered;
      assert.equal(
        response.status(),
        200,
        response.ok() ? response.url() : response.url() + ' ' + (await response.text()),
      );
      return (await response.json()).data;
    }
    const electionNames = ['José Example', 'Example, José'];
    for (const [tab, topic, names] of [
      ['bills', 'bills', ['Dulce Lawmaker', 'Lawmaker, Dulce']],
      ['authors', 'bills', ['Dulce Lawmaker', 'Lawmaker, Dulce']],
      ['races-and-candidates', 'elections', electionNames],
      ['results', 'elections', electionNames],
    ]) {
      await page.goto(origin + '/research/' + topic + '?tab=' + tab);
      let previous;
      for (const name of names) {
        const { findings } = await search(name, '/research/' + topic);
        assert.ok(findings.length > 0, tab + ' ' + name);
        const finding = findings.find((f) => f.path);
        assert.ok(finding?.path, tab + ' linked record');
        await expect(
          page.locator('a[href^="' + finding.path.split('?')[0] + '"]:visible').first(),
        ).toBeVisible();
        const ids = findings.map((f) => f.id);
        if (previous) assert.deepEqual(ids, previous);
        previous = ids;
      }
    }
    await page.goto(origin + '/money/races/house?election=mn-2026-11-03-general');
    for (const name of electionNames) {
      const data = await search(name, '/races', 'q', 'Search races');
      assert.equal(data.page.total, 1);
      await expect(
        page.locator('.ec-races').getByRole('link', { name: /Attorney General/ }),
      ).toBeVisible();
    }
    const directory = origin + '/research/lobbying';
    const chamber = 'Minnesota Chamber of Commerce';
    const names = page.locator('.lb-match-name');
    const target = page.getByRole('link', { name: chamber, exact: true });
    for (const filtered of [false, true]) {
      await page.goto(
        filtered
          ? directory +
              '?tab=lobbying-associations&sort=spending&year=2025&reporting_status=missing'
          : directory,
      );
      await search(
        'Chamber',
        '/lobbying/directory',
        'q',
        filtered ? 'Find a lobbying association' : 'Find a lobbyist or association',
      );
      await expect(names).toHaveCount(17);
      const results = await names.allTextContents();
      const before = page.url();
      await target.scrollIntoViewIfNeeded();
      const y = await page.evaluate(() => window.scrollY);
      assert.ok(y > 0);
      await target.click();
      await expect(page.locator('h1.lb-title')).toHaveText(chamber);
      await page.goBack();
      await expect(page).toHaveURL(before);
      await expect(names).toHaveText(results);
      await expect(page.locator('.lb-find input')).toHaveValue('Chamber');
      await expect
        .poll(async () => Math.abs((await page.evaluate(() => window.scrollY)) - y))
        .toBeLessThan(2);
      if (filtered) {
        await expect(page.getByRole('combobox', { name: 'Sort by', exact: true })).toHaveValue(
          'spending',
        );
        await expect(
          page.getByRole('combobox', { name: 'Reporting status', exact: true }),
        ).toHaveValue('missing');
        await expect(
          page.getByRole('combobox', { name: 'Spending report year', exact: true }),
        ).toHaveValue('2025');
      }
    }
    await page.goto(directory);
    const spendYear = page.getByRole('combobox', {
      name: 'Spending report year',
      exact: true,
    });
    const cardCounts = page.locator('.inv-topic-overview dd');
    await expect(spendYear).toHaveValue('2025');
    await expect(cardCounts).toHaveText(['1', '17', '0 of 17']);
    await spendYear.selectOption({ label: 'All years' });
    await expect(cardCounts).toHaveText(['1', '17', '1 of 17']);
    const allYearsOverview = page.url();
    await page.reload();
    await expect(spendYear).toHaveValue('all');
    await page
      .getByRole('link', { name: 'Organizations with reported spending', exact: true })
      .click();
    await expect(spendYear).toHaveValue('all');
    await expect(names).toHaveText(['Example Chamber 00']);
    await expect(page.locator('.lb-match-list li')).toContainText('$100');
    await page.goBack();
    await expect(page).toHaveURL(allYearsOverview);
    await expect(spendYear).toHaveValue('all');
    await expect(cardCounts).toHaveText(['1', '17', '1 of 17']);
    await spendYear.selectOption('2025');
    await expect(cardCounts).toHaveText(['1', '17', '0 of 17']);

    // The isolated spending snapshot has 12 annual American Express filings.
    await page.goto(directory + '?tab=lobbying-associations&sort=spending&year=2025');
    const express = page.locator('.lb-match-list li').filter({ hasText: 'American Express' });
    await expect(express).toContainText('$35,000');
    await spendYear.selectOption('all');
    await expect(express).toContainText('$444,072');
    await expect(express).toContainText('12 of 12 years with totals');
    const allReports = page.url();
    await express.getByRole('link', { name: 'Annual reports and filings' }).click();
    await expect(page.locator('h1.lb-title')).toHaveText('American Express');
    await expect(page.locator('.lbp-spending-summary')).toContainText('$444,072');
    const annual = page.locator('.lbp-chart .f-bar-row');
    await expect(annual).toHaveCount(12);
    await expect(annual.first().locator('.f-bar-label')).toHaveText('2025');
    await expect(annual.first().locator('.f-bar-value')).toHaveText('$35,000');
    await expect(annual.nth(1).locator('.f-bar-label')).toHaveText('2024');
    await expect(annual.nth(1).locator('.f-bar-value')).toHaveText('$36,000');
    await page.locator('.lbp-filings summary').click();
    await expect(page.locator('.lbp-filings a')).toHaveCount(12);
    await expect(page.locator('.lbp-filings')).toContainText('2025 · record 3010');
    await page.goBack();
    await expect(page).toHaveURL(allReports);
    await expect(spendYear).toHaveValue('all');
    await expect(express).toContainText('$444,072');

    await page.goto(directory + '?tab=lobbyists');
    const sortBy = page.getByRole('combobox', { name: 'Sort by', exact: true });
    await sortBy.selectOption('contributions');
    const lobbyists = await search('98000', '/lobbying/directory', 'q', 'Find a lobbyist');
    assert.deepEqual(
      lobbyists.rows.map((row) => row.id),
      ['98000'],
    );
    const card = page.locator('.lb-person-card');
    await expect(card).toContainText('Registration 98000');
    const bounds = await card.boundingBox();
    assert.ok(bounds && bounds.x >= 0 && bounds.x + bounds.width <= width);
    const peopleUrl = page.url();
    await card.click();
    await expect(page.locator('h1.lb-title')).toHaveText('Example, Jordan');
    await expect(
      page.getByRole('group', { name: 'Filing year' }).getByRole('button', { name: 'All years' }),
    ).toHaveAttribute('aria-pressed', 'true');
    await page.goBack();
    await expect(page).toHaveURL(peopleUrl);
    await expect(sortBy).toHaveValue('contributions');
    await expect(card).toContainText('Registration 98000');
    await sortBy.selectOption('name');
    await expect(sortBy).toHaveValue('name');
    await expect(card).toContainText('Registration 98000');
    for (const mode of ['activity', 'firms']) {
      await page.goto(origin + '/research/lobbying?tab=lobbyists&mode=' + mode);
      for (const name of ['Jeremy Estenson', 'Estenson, Jeremy']) {
        const data = await search(name, '/lobbying/activity');
        assert.deepEqual(
          data.rows.map((r) => r.registration),
          ['1772'],
        );
        await expect(
          page.locator('.lb-dated').getByRole('link', { name: 'Jeremy Estenson' }),
        ).toBeVisible();
      }
      await page.getByText('View sources', { exact: true }).first().click();
      await expect(page.locator('.lb-dated a[href$="#page=115"]').first()).toBeVisible();
    }
    const selected = '1'.repeat(64);
    await page.goto(
      origin +
        '/money/races/house?election=mn-2026-11-03-general&report=expenses&expenseReports=' +
        selected,
    );
    let candidateIds;
    for (const name of electionNames) {
      const data = await search(name, '/analytics/expenses', 'candidate_query');
      assert.deepEqual(data.filters.report_keys, [selected]);
      const ids = data.candidates.map((c) => c.candidate_id);
      assert.equal(ids.length, 1);
      if (candidateIds) assert.deepEqual(ids, candidateIds);
      candidateIds = ids;
      await expect(page.locator('.ex-candidates')).toContainText('José Example');
    }
    const download = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Download CSV' }).click();
    const csv = await readFile(await (await download).path(), 'utf8');
    assert.ok(csv.includes('José Example') && csv.includes('Example, José'));
    let originalPayee;
    for (const [order, name] of ['Tessaly, Rowan', 'Rowan Tessaly'].entries()) {
      const data = await search(name, '/analytics/expenses/payees', 'payee_query');
      assert.deepEqual(data.filters.report_keys, [selected]);
      assert.equal(data.payees.length, 1);
      assert.equal(data.payees[0].payee.name, 'Tessaly, Rowan');
      assert.equal(data.payees[0].amounts.total, '7.00');
      if (originalPayee) assert.deepEqual(data.payees[0], originalPayee);
      originalPayee = data.payees[0];
      const payeeRow = page.locator('.ex-search-payees li').filter({
        has: page.getByRole('heading', { name: 'Tessaly, Rowan', exact: true }),
      });
      await expect(payeeRow).toBeVisible();
      const amount = payeeRow.locator('dl > div').filter({
        has: page.getByText('Amount', { exact: true }),
      });
      await expect(amount.locator('dd')).toHaveText('$7');
      const downloaded = page.waitForEvent('download');
      await page.getByRole('button', { name: 'Download CSV' }).click();
      await (await downloaded).saveAs(join(process.argv[3], `payee-${width}-${order}.csv`));
    }
    assert.deepEqual(errors, []);
    console.log('Search, filing selection, sources and CSV passed at', width);
    await page.close();
  }
} finally {
  await browser?.close();
  await server.close();
}
