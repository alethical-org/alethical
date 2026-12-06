import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { chromium } from '@playwright/test';
import { createServer } from 'vite';

async function openBrowser(t, options = {}) {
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
  const page = await browser.newPage(options);
  await page.route('**/*', (route) => {
    const url = new URL(route.request().url());
    if (url.origin !== origin) return route.abort();
    if (url.pathname === '/api/v1/finance/access') return route.fulfill({ json: {} });
    return route.continue();
  });
  return { page, origin };
}

test('Research cards stay within their region as the directory changes columns', async (t) => {
  const { page, origin } = await openBrowser(t);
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

async function openBills(t, width) {
  const { page, origin } = await openBrowser(t, {
    viewport: { width, height: 840 },
    hasTouch: width < 1100,
  });
  await page.addInitScript((origin) => {
    if (location.origin !== origin) return;
    const id = '00000000-0000-0000-0000-000000000001';
    const exp = Math.floor(Date.now() / 1000) + 3600;
    const payload = btoa(JSON.stringify({ exp, sub: id, role: 'authenticated' })).replace(/=/g, '');
    localStorage.setItem(
      'alethical-finance-auth',
      JSON.stringify({
        access_token: 'eyJhbGciOiJIUzI1NiJ9.' + payload + '.dGVzdA',
        refresh_token: 'local-browser-fixture',
        token_type: 'bearer',
        expires_at: exp,
        expires_in: 3600,
        user: {
          id,
          email: 'reader@example.test',
          aud: 'authenticated',
          role: 'authenticated',
          app_metadata: {},
          user_metadata: {},
        },
      }),
    );
  }, origin);

  const { bill_text, canonical_bill } = JSON.parse(
    await readFile(
      new URL('../../../alethical/tests/fixtures/bill-sf2483.json', import.meta.url),
      'utf8',
    ),
  );
  const findings = [
    ['88022f80-b592-417e-a0fa-0f8f8c518f40', '94-2025-HF9901', 'No chunks test bill'],
    ['ab75bc71-2626-4abd-b086-4ee8e0e4959b', canonical_bill.bill_key, bill_text.bill_title_text],
  ].map(([id, bill, title]) => ({
    id,
    title,
    path: '/bills/' + id,
    evidence_key: id,
    kind: 'record',
    fields: { bill, latest_action: null, status: null },
    citations: [],
    qualifications: [],
    export_rows: {},
  }));
  await page.route(origin + '/api/v1/finance/research/bills*', (route) =>
    route.fulfill({
      json: {
        data: {
          state: 'ready',
          title: 'Legislation',
          active_tab: 'bills',
          tabs: [{ id: 'bills', label: 'Bills' }],
          scope: { kind: 'research', topic: 'bills', tab: 'bills' },
          source_version: 'local-browser-fixture',
          findings,
          total: findings.length,
          gaps: [],
          has_more: false,
        },
      },
    }),
  );
  await page.goto(origin + '/research/bills?tab=bills');
  await page.getByRole('link', { name: findings[0].title, exact: true }).waitFor();
  await page.evaluate(() => document.fonts.ready);
  return { page, findings };
}

async function checkBillAlignment(link, { width, checked, wrapped }) {
  const phone = width < 768;
  const row = link.locator(phone ? 'xpath=ancestor::li[1]' : 'xpath=ancestor::tr[1]');
  const box = row.getByRole('checkbox');
  assert.equal(await box.isChecked(), checked);
  const geometry = await link.evaluate((link) => {
    const row = link.closest('tr, li');
    const input = row.querySelector('input[type="checkbox"]');
    const target = input.labels[0] ?? input;
    const range = document.createRange();
    range.selectNodeContents(link);
    const lines = Array.from(range.getClientRects()).filter((line) => line.width > 0);
    const identity =
      row.querySelector('.inv-record-bill-number')?.getBoundingClientRect() ?? lines[0];
    const square = input.getBoundingClientRect();
    const hit = target.getBoundingClientRect();
    return {
      centerOffset: square.top + square.height / 2 - (identity.top + identity.height / 2),
      targetWidth: hit.width,
      targetHeight: hit.height,
      targetLeft: hit.left,
      targetRight: hit.right,
      linkLeft: Math.min(...lines.map((line) => line.left)),
      linkRight: Math.max(...lines.map((line) => line.right)),
      rightInset: row.getBoundingClientRect().right - hit.right,
      lineCount: new Set(lines.map((line) => line.top)).size,
    };
  });
  const context = width + 'px, ' + (wrapped ? 'wrapped' : 'short') + ' title, checked=' + checked;
  assert.ok(
    Math.abs(geometry.centerOffset) <= 3,
    context + ': checkbox off first line by ' + geometry.centerOffset + 'px',
  );
  assert.equal(
    geometry.lineCount > 1,
    wrapped,
    context + ': title should render at its expected length',
  );
  assert.ok(geometry.targetWidth >= 44 && geometry.targetHeight >= 44, context + ': 44px hit area');
  if (phone) {
    assert.ok(
      geometry.targetLeft >= geometry.linkRight,
      context + ': selection must clear title on right',
    );
    assert.ok(
      geometry.rightInset >= 0 && geometry.rightInset <= 24,
      context + ': target at card right',
    );
  } else {
    assert.ok(
      geometry.targetRight <= geometry.linkLeft,
      context + ': selection must clear title on left',
    );
  }
  return box;
}

for (const width of [1280, 820, 390]) {
  test('Bills checkbox alignment and independent actions at ' + width + 'px', async (t) => {
    const { page, findings } = await openBills(t, width);
    const links = findings.map(({ title }) => page.getByRole('link', { name: title, exact: true }));
    const shortBox = await checkBillAlignment(links[0], { width, checked: false, wrapped: false });
    const longBox = await checkBillAlignment(links[1], { width, checked: false, wrapped: true });
    const shortTarget = shortBox.locator('xpath=ancestor::label[1]');
    const padding = { position: { x: 3, y: 22 } };
    if (width < 1100) await shortTarget.tap(padding);
    else await shortTarget.click(padding);
    await checkBillAlignment(links[0], {
      width,
      checked: true,
      wrapped: false,
    });
    if (width >= 768) {
      const group = page.getByRole('checkbox', {
        name: 'Select all on this page',
      });
      assert.equal(await group.evaluate((el) => el.indeterminate), true);
      const groupTarget = group.locator('xpath=ancestor::label[1]');
      const header = await groupTarget.boundingBox();
      assert.ok(header.width >= 44 && header.height >= 44, '44px group hit area');
      await group.focus();
      await page.keyboard.press('Space');
      assert.equal(await group.isChecked(), true);
      await checkBillAlignment(links[1], {
        width,
        checked: true,
        wrapped: true,
      });
      await page.keyboard.press('Space');
      assert.equal(await group.isChecked(), false);
      assert.equal(await group.evaluate((el) => el.indeterminate), false);
      assert.equal(await shortBox.isChecked(), false);
      assert.equal(await longBox.isChecked(), false);
      if (width < 1100) await groupTarget.tap(padding);
      else await groupTarget.click(padding);
      assert.equal(await shortBox.isChecked(), true);
      assert.equal(await longBox.isChecked(), true);
    } else {
      await longBox.focus();
      await page.keyboard.press('Space');
      await checkBillAlignment(links[1], {
        width,
        checked: true,
        wrapped: true,
      });
    }
    await links[0].click();
    await page.waitForURL((url) => url.pathname === findings[0].path);
    assert.equal(new URL(page.url()).searchParams.get('from'), '/research/bills?tab=bills');
  });
}

test('the public landing keeps its section spacing and chart groups across all bands', async (t) => {
  const { page, origin } = await openBrowser(t, { reducedMotion: 'reduce' });
  await page.goto(origin);
  const title = page.getByRole('heading', { name: 'Start with a name, follow the connections' });
  await title.waitFor();
  await page.evaluate(() => document.fonts.ready);
  for (const [width, inset, sectionGap, titleSize, chartGap] of [
    [390, 16, 56, 30, 40],
    [820, 20, 72, 36, 48],
    [1280, 44, 96, 44, 56],
  ]) {
    await page.setViewportSize({ width, height: 900 });
    const hero = await page.locator('header').boundingBox();
    const story = await title.boundingBox();
    assert.equal(story.x, inset);
    assert.equal(Math.round(story.y - hero.y - hero.height), sectionGap);
    const line = await title.evaluate((el) => parseFloat(getComputedStyle(el).lineHeight));
    assert.ok(Math.abs(line - titleSize * 1.1) < 0.1);
    const groups = page.locator('.lp-diagram-group');
    const first = await groups.nth(0).boundingBox();
    const second = await groups.nth(1).boundingBox();
    assert.equal(Math.round(second.y - first.y - first.height), chartGap);
    if (width >= 768) {
      const [people, organizations] = await groups
        .nth(1)
        .locator('.lp-run')
        .evaluateAll((runs) =>
          runs.slice(0, 2).map((run) => {
            const { x, y, right } = run.getBoundingClientRect();
            return { x, y, right };
          }),
        );
      assert.equal(people.y, organizations.y);
      assert.equal(organizations.x - people.right, 48);
    }
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), 0);
  }
});

test('landing chart branches leave each label clearly and remain inside their diagrams', async (t) => {
  const { page, origin } = await openBrowser(t, { reducedMotion: 'reduce' });
  await page.goto(origin);
  for (const width of [768, 820, 1100, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await page.locator('.lp-run-drawing--people path').first().waitFor();
    await page.evaluate(() => document.fonts.ready);
    const people = page.locator('.lp-run-drawing--people');
    // ResizeObserver recomputes paths after layout. The SVG also has a nonzero
    // width before its paths reflect the new viewport, so measure after paint.
    await page.evaluate(
      () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))),
    );
    const geometry = await people.evaluate((frame) => {
      const source = frame.querySelector('[data-node="people"]');
      const label = source.querySelector('.lp-node-label');
      const range = document.createRange();
      range.selectNodeContents(label);
      const sourceEnd = Math.max(...Array.from(range.getClientRects(), (line) => line.right));
      const expected = Math.max(sourceEnd + 8, source.getBoundingClientRect().right - 72);
      const path = frame.querySelector('path');
      const bend = Number(path.getAttribute('d').match(/H([\d.]+)\s*C/)[1]);
      return { expected, actual: frame.getBoundingClientRect().left + bend };
    });
    assert.ok(Math.abs(geometry.actual - geometry.expected) <= 1, 'first branch at ' + width);
    const clips = await page.locator('.lp-run-drawing').evaluateAll((frames) =>
      frames.flatMap((frame) => {
        const rect = frame.getBoundingClientRect();
        const labels = [...frame.querySelectorAll('.lp-node-label')].flatMap((label) => {
          const range = document.createRange();
          range.selectNodeContents(label);
          return [...range.getClientRects()];
        });
        return [...frame.querySelectorAll('path')].flatMap((path) => {
          const length = path.getTotalLength();
          for (let i = 0; i <= length; i += 2) {
            const { x, y } = path.getPointAtLength(i);
            if (x < 0 || x > rect.width || y < 0 || y > rect.height)
              return ['outside ' + frame.className];
            if (
              labels.some(
                (box) =>
                  x + rect.left > box.left + 1 &&
                  x + rect.left < box.right - 1 &&
                  y + rect.top > box.top + 1 &&
                  y + rect.top < box.bottom - 1,
              )
            )
              return ['crossed text in ' + frame.className];
          }
          return [];
        });
      }),
    );
    assert.deepEqual(clips, [], 'unobscured connections at ' + width);
  }
  await page.setViewportSize({ width: 390, height: 844 });
  assert.equal(await page.locator('.lp-lines:visible').count(), 0);
  assert.equal(await page.locator('.lp-named-paths:visible').count(), 9);
});
