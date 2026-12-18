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
  test(`incoming roster recovery from a cached release failure (${outage})`, async ({ page }) => {
    expect(guard).toBeTruthy();
    let documents = 0;
    let files = 0;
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
          `<!doctype html><body>${guard}<script defer src="/_expo/static/js/web/${file}.js"></script><span>Document ${documents}</span>${working}</body>`,
        );
      } else if (
        req.url === '/_expo/static/js/web/SearchLegislatorsScreen-test.js' ||
        req.url === '/_expo/static/js/web/index-test.js' ||
        req.url === '/_expo/static/js/web/index-next.js'
      ) {
        files++;
        if (files === 2 && outage === 'stalled retry') return;
        const missing = files === 1 || (req.url.endsWith('index-test.js') && outage !== 'brief');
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
    } finally {
      server.close();
      server.closeAllConnections();
    }
  });
}
