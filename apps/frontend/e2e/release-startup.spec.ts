import { expect, test } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { once } from 'node:events';

// A route mock turns off browser caching. Serve the real startup guard and
// the same cacheable 404 a reader received at the release boundary.
const guard = readFileSync('public/index.html', 'utf8').match(
  /<script id="alethical-release-recovery">[\s\S]*?<\/script>/,
)?.[0];

for (const outage of [
  'brief',
  'persistent',
  'stalled retry',
  'replaced file',
  'screen file',
  'already working',
] as const) {
  test(`incoming roster recovery from a cached release failure (${outage})`, async ({
    page,
    browserName,
  }) => {
    expect(guard).toBeTruthy();
    let documents = 0;
    let files = 0;
    let restored = false;
    const server = createServer((req, res) => {
      if (req.url === '/legislators?roster=incoming') {
        documents++;
        const entry =
          documents > 1 && (outage === 'replaced file' || outage === 'stalled retry')
            ? 'next'
            : 'test';
        const file = outage === 'screen file' ? 'SearchLegislatorsScreen-test' : 'index-' + entry;
        const working =
          outage === 'already working'
            ? '<script>window.addEventListener("error", () => {window.__alethicalScreenDrawn = true}, true)</script>'
            : '';
        res.writeHead(200, { 'Content-Type': 'text/html', 'Cache-Control': 'no-cache' });
        res.end(
          `<!doctype html><body><div id="root"></div>${guard}<script defer src="/_expo/static/js/web/${file}.js"></script><span>Document ${documents}</span>${working}</body>`,
        );
      } else if (
        req.url === '/_expo/static/js/web/SearchLegislatorsScreen-test.js' ||
        req.url === '/_expo/static/js/web/index-test.js' ||
        req.url === '/_expo/static/js/web/index-next.js'
      ) {
        files++;
        if (files === 2 && outage === 'stalled retry') return;
        const missing =
          !restored && (files === 1 || (req.url.endsWith('index-test.js') && outage !== 'brief'));
        res.writeHead(missing ? 404 : 200, {
          'Content-Type': missing ? 'text/plain' : 'application/javascript',
          'Cache-Control': 'public, max-age=31536000, immutable',
        });
        res.end(missing ? 'Missing' : 'document.body.textContent = "Program started";');
      } else {
        res.writeHead(404).end();
      }
    });
    server.listen(0, '127.0.0.1');
    await once(server, 'listening');
    try {
      const address = server.address();
      if (!address || typeof address === 'string') throw new Error('Test server unavailable');
      const url = `http://127.0.0.1:${address.port}/legislators?roster=incoming`;
      await page.goto(url, { waitUntil: 'commit' });
      if (outage === 'already working') {
        await page.waitForLoadState('load');
        await page.waitForTimeout(900);
        expect(files).toBe(1);
        expect(documents).toBe(1);
        return;
      }
      if (outage !== 'persistent') {
        await expect(page.getByText('Program started')).toBeVisible({ timeout: 9000 });
      } else {
        await expect(page.getByText('Document 2')).toBeVisible({ timeout: 9000 });
        await page.waitForLoadState('load');
        expect(
          await page.evaluate(() => sessionStorage.getItem('alethical.release-program-reload')),
        ).toBe('1');
      }
      expect(page.url()).toBe(url);
      expect(documents).toBe(2);
      expect(files).toBeGreaterThanOrEqual(2);
      expect(files).toBeLessThanOrEqual(3);
      if (outage === 'persistent') {
        const retry = page.getByRole('button', { name: 'Reload page' });
        await expect(retry).toBeVisible({ timeout: 2000 });
        await expect(page.getByRole('heading', { name: 'This page hit a problem' })).toBeVisible();
        restored = true;
        await page.keyboard.press(browserName === 'webkit' ? 'Alt+Tab' : 'Tab');
        await expect(retry).toBeFocused();
        await page.keyboard.press('Enter');
        await expect(page.getByText('Program started')).toBeVisible();
        expect(documents).toBe(3);
        expect(page.url()).toBe(url);
      }
    } finally {
      server.close();
      server.closeAllConnections();
    }
  });
}

test('a missing entry keeps existing bill links and allows manual reload without session storage', async ({
  page,
}) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, 'sessionStorage', {
      get() {
        throw new Error('Storage blocked');
      },
    });
  });
  const url = 'https://www.example.test/bills';
  let opens = 0;
  await page.route(url, (route) =>
    route.fulfill({
      contentType: 'text/html',
      body:
        ++opens === 1
          ? `<!doctype html><body><div id="root"><div class="page-snapshot"><main><h1>Search bills</h1><a href="/bills/1">Bill record</a></main></div></div>${guard}<script defer src="/_expo/static/js/web/index-test.js"></script></body>`
          : 'Back online',
    }),
  );
  await page.route('**/index-test.js', (route) => route.abort());
  await page.goto(url);
  const link = page.getByRole('link', { name: 'Bill record' });
  await expect(link).toBeVisible();
  await expect(page.getByRole('heading').first()).toHaveText('Search bills', { timeout: 1000 });
  await expect(link).toHaveAttribute('href', '/bills/1');
  expect(opens).toBe(1);
  await page.getByRole('button', { name: 'Reload page' }).click();
  await expect(page.getByText('Back online')).toBeVisible();
  expect(opens).toBe(2);
});
