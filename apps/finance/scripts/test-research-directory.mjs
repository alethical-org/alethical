import assert from 'node:assert/strict';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { chromium } from '@playwright/test';
import { createServer } from 'vite';

test('Research cards stay within their region as the directory changes columns', async (t) => {
  const server = await createServer({
    root: fileURLToPath(new URL('../', import.meta.url)),
    server: { host: '127.0.0.1', port: 0 },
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
  const page = await browser.newPage();
  await page.route('**/*', (route) => {
    const url = new URL(route.request().url());
    if (url.origin !== origin) return route.abort();
    if (url.pathname === '/api/v1/finance/access') return route.fulfill({ json: {} });
    return route.continue();
  });
  await page.addInitScript((origin) => {
    if (location.origin !== origin) return;
    localStorage.setItem(
      'alethical-finance-research-session',
      JSON.stringify({
        access_token: 'finance_research_' + 't'.repeat(40),
        email: 'reader@example.test',
        expires_at: new Date(Date.now() + 3600_000).toISOString(),
      }),
    );
  }, origin);

  await page.goto(origin + '/research');
  const national = page.getByRole('region', { name: 'United States' });
  await national.waitFor();
  await page.evaluate(() => document.fonts.ready);
  for (const [width, columns] of [
    [320, 1],
    [767, 1],
    [768, 2],
    [1099, 2],
    [1100, 4],
    [1280, 4],
  ]) {
    await page.setViewportSize({ width, height: 820 });
    await page.evaluate(
      () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))),
    );
    const stateCards = await page
      .getByRole('region', { name: 'Minnesota' })
      .getByRole('link')
      .all();
    const cards = await Promise.all(stateCards.map((link) => link.boundingBox()));
    const media = await national.getByRole('link').boundingBox();
    const heading = await national.getByRole('heading').boundingBox();
    const sources = await page.getByRole('region', { name: 'Sources and updates' }).boundingBox();
    assert.ok(cards.every(Boolean) && media && heading && sources);
    assert.equal(cards.filter((card) => card.y === cards[0].y).length, columns);
    const gutter = width < 768 ? 16 : width < 1100 ? 20 : 24;
    assert.equal(cards[0].x, gutter);
    assert.ok(sources.y + (await page.evaluate(() => scrollY)) >= 820 + 95);
    assert.ok(Math.abs(media.width - cards[0].width) < 1);
    assert.ok(heading.y - Math.max(...cards.map((card) => card.y + card.height)) >= 32);
    assert.ok(sources.y - (media.y + media.height) >= 36);
    assert.equal(
      await page.evaluate(() => Math.max(0, document.documentElement.scrollWidth - innerWidth)),
      0,
      'Overflow at ' + width,
    );
  }
  const lobby = page.getByRole('link', { name: /^Lobbying / });
  const labelStyles = await national.getByRole('heading').evaluate((el) => {
    const style = getComputedStyle(el);
    return [
      style.fontFamily.split(',')[0].replace(/['"]/g, ''),
      style.fontSize,
      style.fontWeight,
      style.textTransform,
    ];
  });
  assert.deepEqual(labelStyles, ['IBM Plex Mono', '11px', '600', 'uppercase']);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await lobby.scrollIntoViewIfNeeded();
  const bounds = await lobby.boundingBox();
  await lobby.hover();
  const cardState = () =>
    lobby.evaluate((link) => {
      const style = getComputedStyle(link);
      return {
        border: style.borderTopColor,
        shadow: style.boxShadow,
        fill: style.backgroundColor,
        decoration: [link, ...link.querySelectorAll('strong,p')].map(
          (el) => getComputedStyle(el).textDecorationLine,
        ),
        transition: style.transitionDuration,
      };
    });
  const hover = await cardState();
  assert.equal(hover.border, 'rgb(14, 106, 130)');
  assert.notEqual(hover.shadow, 'none');
  assert.deepEqual(hover.decoration, ['none', 'none', 'none']);
  assert.equal(hover.transition, '0s');
  assert.deepEqual(await lobby.boundingBox(), bounds);
  await page.mouse.down();
  const pressed = await cardState();
  assert.equal(pressed.border, 'rgb(8, 70, 90)');
  assert.equal(pressed.fill, 'rgb(247, 249, 250)');
  assert.equal(pressed.shadow, 'none');
  await page.mouse.move(0, 0);
  await page.mouse.up();
  await page.getByRole('link', { name: /^Legislation / }).focus();
  await page.keyboard.press('Tab');
  assert.equal(
    await national.getByRole('link').evaluate((link) => link === document.activeElement),
    true,
  );
  assert.deepEqual(
    await national.getByRole('link').evaluate((el) => {
      const s = getComputedStyle(el);
      return [s.outlineWidth, s.outlineOffset, s.outlineColor];
    }),
    ['2px', '2px', 'rgb(124, 92, 255)'],
  );
  await page.keyboard.press('Enter');
  assert.equal(new URL(page.url()).pathname, '/research/media-buys');
});
