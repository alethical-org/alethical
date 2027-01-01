import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { installBrowserAccount } from './browser-account.mjs';
import { chromium } from '@playwright/test';
import { createServer } from 'vite';

async function openBrowser(t, options = {}) {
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
  const page = await browser.newPage(options);
  await page.route('**/*', (route) => {
    const url = new URL(route.request().url());
    if (url.origin !== origin) return route.abort();
    if (url.pathname === '/api/v1/finance/access')
      return route.fulfill({
        json: { data: { allowed: true, can_edit: false } },
      });
    return route.continue();
  });
  return { page, origin };
}

test('Research cards stay within their region as the directory changes columns', async (t) => {
  const { page, origin } = await openBrowser(t);
  await installBrowserAccount(page, origin);

  await page.goto(origin + '/research');
  const national = page.getByRole('region', { name: 'United States' });
  await national.waitFor();
  assert.equal(new URL(page.url()).pathname, '/home', 'Old directory bookmarks open Dashboard');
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
    const lookup = await page.getByRole('region', { name: 'Search all records' }).boundingBox();
    assert.ok(cards.every(Boolean) && media && heading && lookup);
    assert.equal(cards.filter((card) => card.y === cards[0].y).length, columns);
    const gutter = width < 768 ? 16 : width < 1100 ? 20 : 24;
    assert.equal(cards[0].x, width >= 1100 ? gutter + 240 : gutter);
    assert.ok(Math.abs(media.width - cards[0].width) < 1);
    assert.ok(heading.y - Math.max(...cards.map((card) => card.y + card.height)) >= 32);
    assert.ok(lookup.y >= media.y + media.height, 'Lookup follows the guided categories');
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
  await installBrowserAccount(page, origin);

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
    citations: [{ source: 'Bill record', locator: bill, source_url: null }],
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
  assert.ok(geometry.targetRight <= geometry.linkLeft, context + ': checkbox left of title');
  return box;
}

for (const width of [1280, 820, 390]) {
  test('Bills checkbox alignment and independent actions at ' + width + 'px', async (t) => {
    const { page, findings } = await openBills(t, width);
    const links = findings.map(({ title }) => page.getByRole('link', { name: title, exact: true }));
    const enter = page.getByRole('button', { name: 'Select for Report', exact: true });
    await enter.waitFor();
    assert.equal(await page.getByRole('checkbox', { name: /^Select / }).count(), 0);
    await enter.click();
    assert.equal(new URL(page.url()).searchParams.get('select'), '1');
    assert.ok(
      await page
        .locator('input[data-report-choice]')
        .first()
        .evaluate((el) => el === document.activeElement),
    );
    const shortBox = await checkBillAlignment(links[0], {
      width,
      checked: false,
      wrapped: false,
    });
    const longBox = await checkBillAlignment(links[1], {
      width,
      checked: false,
      wrapped: true,
    });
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
    assert.equal(
      new URL(page.url()).searchParams.get('from'),
      '/research/bills?tab=bills&select=1',
    );
    await page.goBack();
    await shortBox.waitFor();
    assert.ok(await shortBox.isChecked());
    await shortBox.focus();
    await page.keyboard.press('Escape');
    assert.equal(new URL(page.url()).searchParams.has('select'), false);
    assert.ok(await enter.evaluate((el) => el === document.activeElement));
    await enter.click();
    assert.equal(await shortBox.isChecked(), false);
  });
}

test('the public landing keeps its section spacing and chart groups across all bands', async (t) => {
  const { page, origin } = await openBrowser(t, { reducedMotion: 'reduce' });
  await page.goto(origin);
  const title = page.getByRole('heading', {
    name: 'Start with a name, follow the connections',
  });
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
    assert.ok(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= document.documentElement.clientWidth,
      ),
      'Landing stays within the available page width',
    );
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

test('Campaign finance Year keeps its single-choice arrow clear of the value and field edge', async (t) => {
  const { page, origin } = await openBrowser(t);
  await installBrowserAccount(page, origin);
  await page.route('**/api/v1/finance/investigations/account-research?**', (route) =>
    route.fulfill({
      json: { data: { rows: [], accounts: {}, metrics: {}, total: 0, more: false } },
    }),
  );
  await page.goto(origin + '/research/campaign-finance');
  await page.getByRole('heading', { name: 'Campaign finance', exact: true }).waitFor();
  const filters = page.getByRole('button', { name: 'Filters', exact: true });
  const panel = page.getByRole('dialog', { name: 'Filters' });
  const year = panel.getByRole('combobox', { name: 'Filing year', exact: true });
  for (const width of [320, 820, 1280]) {
    await page.setViewportSize({ width, height: 820 });
    await filters.click();
    await year.waitFor();
    const field = await year.evaluate((el) => {
      const style = getComputedStyle(el);
      return {
        appearance: style.appearance,
        image: style.backgroundImage,
        size: style.backgroundSize,
        position: style.backgroundPositionX,
        reserve: style.paddingInlineEnd,
        labelGap: getComputedStyle(el.closest('label')).rowGap,
        bounds: el.getBoundingClientRect().toJSON(),
      };
    });
    assert.equal(field.appearance, 'none', 'The native default puts the arrow at the outer edge');
    assert.match(field.image, /^url\("data:image\/svg\+xml,/);
    assert.equal(field.size, '14px 14px');
    assert.equal(field.position, 'calc(100% - 14px)');
    assert.equal(field.reserve, '40px');
    assert.equal(field.labelGap, '8px');
    assert.ok(field.bounds.height >= 44 && field.bounds.left >= 0 && field.bounds.right <= width);
    await year.hover();
    assert.equal(
      await year.evaluate((el) => getComputedStyle(el).borderTopColor),
      'rgb(74, 86, 97)',
    );
    const done = panel.getByRole('button', { name: 'Done' });
    const footer = await done.boundingBox();
    assert.ok(footer.y - field.bounds.bottom >= 20, 'Room between Year and Done');
    await done.click();
    assert.equal(await year.isVisible(), false);
  }

  await filters.focus();
  await page.keyboard.press('Enter');
  await page.keyboard.press('Tab');
  assert.ok(
    await year.evaluate(
      (el) => el.matches(':focus-visible') && parseFloat(getComputedStyle(el).outlineWidth) >= 2,
    ),
  );
  await year.selectOption({ index: 1 });
  assert.equal(new URL(page.url()).searchParams.get('year'), await year.inputValue());
  await page.emulateMedia({ forcedColors: 'active' });
  assert.deepEqual(
    await year.evaluate((el) => [
      getComputedStyle(el).appearance,
      getComputedStyle(el).backgroundImage,
    ]),
    ['auto', 'none'],
    'High contrast uses the system-drawn arrow once',
  );
});

test('Single-choice menus on money connections, races, station checks and officers keep one inset arrow', async (t) => {
  const { page, origin } = await openBrowser(t, {
    viewport: { width: 390, height: 844 },
    hasTouch: true,
  });
  await installBrowserAccount(page, origin);
  await page.route('**/api/v1/finance/access', (route) =>
    route.fulfill({ json: { data: { allowed: true, can_edit: true } } }),
  );
  await page.route('**/api/v1/campaign-finance/races?**', (route) =>
    route.fulfill({
      json: {
        data: {
          state: 'reported',
          year: 2026,
          office: 'House',
          offices: [{ office: 'House', committee_count: 0 }],
          contests: [],
        },
      },
    }),
  );
  for (const [path, selector] of [
    ['/money/connections', '.f-dropdown-button'],
    ['/money/races/house?year=2026', '.mr-field-button'],
    ['/media-buys/check', '.mb-menu-button'],
    ['/money/officers', '.wk-select'],
  ]) {
    await page.goto(origin + path);
    const wrapped = selector === '.wk-select';
    const field = page.locator(selector).first();
    if (wrapped || path === '/money/connections')
      await page.getByRole('button', { name: 'Filters', exact: true }).click();
    await field.waitFor({ timeout: 6000 });
    for (const width of [390, 820, 1280]) {
      await page.setViewportSize({ width, height: 844 });
      const box = await field.evaluate((el) => {
        const arrows = el.querySelectorAll(':scope > svg');
        const arrow = arrows[0].getBoundingClientRect();
        const r = el.getBoundingClientRect();
        const style = getComputedStyle(el);
        const range = document.createRange();
        const value = Array.from(el.childNodes)
          .filter(
            (node) => node !== arrows[0] && node.nodeName !== 'SELECT' && node.textContent.trim(),
          )
          .at(-1);
        range.selectNodeContents(value);
        const valueRight = Math.max(...Array.from(range.getClientRects(), (rect) => rect.right));
        return {
          count: arrows.length,
          edge: r.right - parseFloat(style.borderRightWidth) - arrow.right,
          clearance: arrow.left - valueRight,
          height: r.height,
        };
      });
      assert.equal(box.count, 1, path);
      assert.ok(Math.abs(box.edge - 14) < 1, path + ' arrow inset was ' + box.edge);
      assert.ok(box.clearance >= 7.5, path + ' text-to-arrow gap was ' + box.clearance);
      if (width === 390) assert.ok(box.height >= 44, path + ' touch target');
    }
    await page.setViewportSize({ width: 390, height: 844 });
    if (wrapped) {
      const native = field.locator('select');
      assert.equal(await native.evaluate((el) => getComputedStyle(el).opacity), '0');
      await native.selectOption('Treasurer');
      assert.equal(await field.locator('span').innerText(), 'Treasurer');
      await page.emulateMedia({ forcedColors: 'active' });
      await native.focus();
      await page.keyboard.press('ArrowUp');
      assert.ok(
        await field.evaluate(
          (el) =>
            getComputedStyle(el).outlineStyle === 'solid' &&
            el.querySelector('svg').getBoundingClientRect().width > 0,
        ),
      );
    } else {
      await field.tap();
      await page.getByRole('listbox').waitFor();
      await page.keyboard.press('Escape');
      assert.equal(await field.getAttribute('aria-expanded'), 'false');
      assert.ok(await field.evaluate((el) => document.activeElement === el));
    }
  }
});

test('Officer directory and record pages follow their separate drawing widths and type sizes', async (t) => {
  const { page, origin } = await openBrowser(t);
  await installBrowserAccount(page, origin);
  await page.goto(origin + '/candidates?q=Example&year=2024&office=Mayor&place=Metro');
  await page.waitForURL('**/research/elections?**');
  const candidates = new URL(page.url()).searchParams;
  assert.equal(candidates.get('tab'), 'races-and-candidates');
  assert.equal(candidates.get('mode'), 'candidates');
  assert.equal(candidates.get('q'), 'Example');
  assert.equal(candidates.get('year'), '2024');
  assert.equal(candidates.get('office'), 'Mayor');
  assert.equal(candidates.get('place'), 'Metro');
  for (const width of [390, 768, 1100, 1280]) {
    await page.setViewportSize({ width, height: 820 });
    await page.goto(origin + '/money/officers');
    const title = page.getByRole('heading', { name: 'Committee officers', exact: true });
    await title.waitFor();
    const heading = await title.evaluate((el) => ({
      size: getComputedStyle(el).fontSize,
      x: el.getBoundingClientRect().x,
    }));
    const gutter = width === 390 ? 16 : width === 768 ? 20 : 24;
    assert.equal(heading.size, width === 390 ? '26px' : '32px');
    const contentWidth = await page.evaluate(() => document.body.clientWidth);
    assert.equal(heading.x, Math.max(gutter, (contentWidth - 1120) / 2));
    const search = await page
      .getByRole('searchbox', { name: 'Search by person or committee' })
      .boundingBox();
    const filters = await page.getByRole('button', { name: 'Filters', exact: true }).boundingBox();
    assert.equal(filters.height, 44);
    assert.ok(Math.abs(filters.y - search.y) < 1, 'Filters belongs beside the officer search');
    assert.equal(Math.round(filters.x - search.x - search.width), 16);
    await page.goto(origin + '/money/names');
    const payments = page.getByRole('heading', { name: 'Payments under this name', exact: true });
    await payments.waitFor();
    assert.equal(
      await payments.evaluate((el) => getComputedStyle(el).fontSize),
      width === 390 ? '24px' : '28px',
    );
    assert.equal((await payments.boundingBox()).x, gutter);
  }
});

test('Dashboard and Search keep the lookup field, suggestions and private shortcuts in place', async (t) => {
  const { page, origin } = await openBrowser(t);
  await installBrowserAccount(page, origin);
  const account = {
    name: 'Example committee',
    type: 'Committee',
    registration: '12345',
    path: '/money/committees/12345',
    roles: [],
  };
  await page.route('**/api/v1/finance/record-lookup?**', (route) =>
    route.fulfill({
      json: { data: { confirmed: [account], printed: [], partial: false, more: false } },
    }),
  );
  await page.route('**/api/v1/finance/workspace/**', (route) =>
    route.fulfill({
      json: {
        data: route.request().url().endsWith('/summary')
          ? { following_count: 2, saved_search_count: 1, report_count: 0 }
          : {
              watches: { total: 0, items: [] },
              counts: {},
              new: { total: 0, items: [] },
              history: { total: 0, items: [] },
              sources: {},
            },
      },
    }),
  );
  for (const width of [390, 768, 1100, 1280]) {
    await page.setViewportSize({ width, height: 850 });
    for (const [path, fieldHeight, headingSize] of [
      ['/home', 48, width < 768 ? 32 : 40],
      ['/search', 52, width < 768 ? 26 : 32],
    ]) {
      await page.goto(origin + path);
      const input = page.getByRole('combobox', { name: 'Search all records' });
      await input.waitFor();
      const heading = page.locator('main h1').first();
      assert.equal(await heading.evaluate((e) => getComputedStyle(e).fontSize), headingSize + 'px');
      if (path === '/home') {
        const shortcut = page
          .getByRole('navigation', { name: 'Your workspace' })
          .getByRole('link', { name: 'Following 2' });
        await shortcut.waitFor();
        const a = await shortcut.boundingBox(),
          h = await heading.boundingBox();
        assert.ok(width < 1100 ? a.y >= h.y + h.height : a.x < h.x);
      }
      await input.fill('Example');
      const options = page.getByRole('listbox', { name: 'Suggestions' });
      await options.waitFor();
      const search = input
        .locator('xpath=ancestor::form')
        .getByRole('button', { name: 'Search', exact: true });
      const f = await input.boundingBox(),
        o = await options.boundingBox(),
        b = await search.boundingBox();
      assert.equal(f.height, fieldHeight);
      assert.equal(b.height, fieldHeight);
      assert.ok(Math.abs(o.x - f.x) < 1 && Math.abs(o.width - f.width) < 1);
      assert.ok(Math.abs(o.y - f.y - f.height - 4) < 1);
      assert.ok(width < 768 ? b.y > f.y + f.height : b.x > f.x + f.width);
      await input.press('ArrowDown');
      await page.getByRole('option', { selected: true }).waitFor();
      await input.press('Escape');
      assert.equal(await options.count(), 0);
      await input.press('ArrowDown');
      await input.press('Enter');
      await page.waitForURL('**/money/committees/12345?**');
    }
    await page.goto(origin + '/following');
    const heading = page.getByRole('heading', { level: 1, name: 'Following' });
    await heading.waitFor();
    assert.equal(
      await heading.evaluate((e) => getComputedStyle(e).fontSize),
      width < 768 ? '26px' : '30px',
    );
  }
});

test('Candidate committees keeps the search controls in place and separates picking from opening a name', async (t) => {
  const { page, origin } = await openBrowser(t);
  await installBrowserAccount(page, origin);
  const name = 'Candidate committee with a long registered name that wraps on smaller screens';
  await page.route('**/api/v1/finance/investigations/account-research?**', (route) => {
    const q = new URL(route.request().url()).searchParams.get('q');
    const rows =
      !q || name.toLowerCase().includes(q.toLowerCase())
        ? [{ name, registration: '17881', filings: 1, status: 'Registered' }]
        : [];
    return route.fulfill({
      json: {
        data: { source_version: 'held-copy', rows, total: rows.length, more: false, year: 2026 },
      },
    });
  });
  await page.route('**/api/v1/finance/workspace/**', (route) =>
    route.fulfill({ json: { data: { saved: false } } }),
  );
  const path = '/research/campaign-finance?tab=candidate-committees&year=2026';
  for (const width of [390, 820, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(origin + path);
    const field = page.getByRole('searchbox');
    const submit = page.getByRole('button', { name: 'Search', exact: true });
    const filters = page.getByRole('button', { name: /^Filters/ });
    const link = page.getByRole('link', { name, exact: true });
    const start = page.getByRole('button', { name: 'Select for Report', exact: true });
    await link.waitFor();
    await page.evaluate(() => document.fonts.ready);
    const positions = () => Promise.all([field, submit, filters].map((el) => el.boundingBox()));
    const initial = await positions();
    await field.fill('absent');
    await link.waitFor({ state: 'hidden' });
    assert.deepEqual(await positions(), initial);
    await field.fill('');
    await link.waitFor();
    assert.deepEqual(await positions(), initial);
    assert.ok(await field.evaluate((el) => el === document.activeElement));
    assert.equal(await page.getByRole('checkbox', { name: /^Select / }).count(), 0);
    await start.click();
    const box = page.getByRole('checkbox', { name: 'Select ' + name, exact: true });
    assert.ok(await box.evaluate((el) => el === document.activeElement));
    const firstLine = await link.evaluate((el) => {
      const range = document.createRange();
      range.selectNodeContents(el);
      const rect = range.getClientRects()[0];
      return { x: rect.x, center: rect.y + rect.height / 2 };
    });
    const rect = await box.boundingBox();
    const hit = await box.locator('xpath=ancestor::label[1]').boundingBox();
    assert.ok(hit.x + hit.width <= firstLine.x, width + 'px: independent hit targets');
    assert.ok(
      Math.abs(firstLine.center - (rect.y + rect.height / 2)) < 4,
      width + 'px: first line aligned',
    );
    await box.check();
    await page.keyboard.press('Escape');
    assert.ok(await start.evaluate((el) => el === document.activeElement));
    assert.equal(new URL(page.url()).searchParams.get('year'), '2026');
  }
});

test('Campaign finance filters and name searches clear independently, including on saved links', async (t) => {
  const { page, origin } = await openBrowser(t);
  await installBrowserAccount(page, origin);
  await page.route('**/api/v1/finance/investigations/account-research?**', (route) =>
    route.fulfill({ json: { data: { rows: [], total: 0, more: false } } }),
  );
  const url =
    '/research/campaign-finance?tab=contributions&kind=all&year=2024&q=Example&offset=25&version=previous';
  await page.goto(origin + url);
  const chip = page.getByRole('button', { name: 'Remove Filing year 2024', exact: true });
  await chip.click({ timeout: 2200 });
  const params = () => new URL(page.url()).searchParams;
  assert.equal(params().get('kind'), 'all');
  assert.equal(params().get('q'), 'Example');
  assert.equal(params().has('year'), false);
  assert.equal(params().has('offset'), false);
  assert.equal(params().has('version'), false);
  const search = page.getByRole('searchbox').first();
  assert.equal(await page.getByRole('button', { name: 'Clear search', exact: true }).count(), 0);
  await search.fill('');
  await page.waitForURL((url) => !url.searchParams.has('q'));
  assert.ok(await search.evaluate((el) => document.activeElement === el));
  assert.equal(params().has('q'), false);
  assert.equal(params().get('kind'), 'all');
  await page.goto(origin + url);
  await page.getByRole('button', { name: 'Filters', exact: true }).click();
  await page.getByRole('button', { name: 'Clear filters', exact: true }).click();
  assert.deepEqual(Object.fromEntries(params()), { tab: 'contributions', q: 'Example' });
  await page.getByRole('button', { name: 'Done', exact: true }).click();
  await page.goto(
    origin +
      '/research/campaign-finance?view=all-accounts&account_type=pacs&subtype=PC&q=Example&year=2024',
  );
  await page.getByRole('button', { name: 'Filters', exact: true }).click();
  await page.getByRole('button', { name: 'Clear filters', exact: true }).click();
  assert.deepEqual(Object.fromEntries(params()), { view: 'all-accounts', q: 'Example' });
});

test('Vendor rankings and verified comparisons keep the source payments reachable across every band', async (t) => {
  const { page, origin } = await openBrowser(t);
  await installBrowserAccount(page, origin);
  const entity = 'd18c1915-32bf-4876-a224-6317ea1f464b';
  const source = 'https://cfb.mn.gov/download';
  const version = 'af49ca064203bb26';
  const urls = [];
  await page.route('**/api/v1/finance/**', (route) => {
    const url = new URL(route.request().url());
    urls.push(url);
    let data = {};
    if (url.pathname.endsWith('/access')) data = { allowed: true, can_edit: true };
    if (url.pathname.endsWith('/vendor-services'))
      data = { years: [2026, 2025], services: [{ key: 'printing', label: 'Printing' }] };
    if (url.pathname.endsWith('/research/vendors'))
      data = {
        state: 'ready',
        tabs: [],
        findings: [],
        sources: [],
        gaps: [],
        total: 0,
        active_tab: 'who-received-the-money',
        scope: {},
        has_more: false,
      };
    if (url.pathname.endsWith('/vendor-ranking'))
      data = {
        state: 'reported',
        version,
        source,
        year: 2026,
        years: [2026, 2025],
        scope_amount: '150.25',
        rows: [
          {
            name: 'Exact Print LLC',
            records: 1,
            amount: '150.25',
            payers: 1,
            share: '100.0',
            checked: 1,
          },
        ],
        has_more: false,
      };
    if (url.pathname.endsWith('/vendor-payments'))
      data = {
        state: 'reported',
        version,
        source,
        year: url.searchParams.has('all_years') ? null : 2026,
        records: 1,
        amount: '150.25',
        rows: [
          {
            number: 42,
            payee: 'Exact Print LLC',
            payer: 'Filed payer',
            registration: '40100',
            date: '2026-03-09',
            amount: '150.25',
            purpose: 'Printing',
            locator: 'Board record 42',
            source,
          },
        ],
        has_more: false,
      };
    if (url.pathname.endsWith('/vendor-names'))
      data = {
        state: 'reported',
        version,
        source,
        snapshot: 'file-a',
        name: 'Exact Print LLC',
        records: 1,
        amount: '150.25',
        alternatives: [],
        by_year: [{ year: 2026, records: 1, amount: '150.25' }],
        verified: [
          {
            id: entity,
            finding_id: 'combined-1',
            name: 'Exact Print',
            records: 1,
            amount: '150.25',
            evidence: [
              {
                name: 'Exact Print LLC',
                basis: 'Address in the filing',
                row_numbers: [42],
                source,
                locator: '42',
              },
            ],
            payment_offset: 0,
            has_more: false,
            payments: [
              {
                row_number: 42,
                name: 'Exact Print LLC',
                payer: 'Filed payer',
                registration: '40100',
                date: '2026-03-09',
                amount: '150.25',
              },
            ],
          },
        ],
      };
    return route.fulfill({ json: { data } });
  });
  for (const width of [390, 768, 1100, 1280]) {
    await page.setViewportSize({ width, height: 850 });
    await page.goto(origin + '/research/vendors');
    const question = page.getByRole('searchbox', {
      name: 'What would you like to know about campaign vendors?',
    });
    await question.waitFor();
    assert.equal((await question.boundingBox()).height, 52);
    const printing = page.getByRole('button', { name: 'Printing', exact: true });
    await printing.click();
    await page.getByRole('heading', { name: 'Printing questions' }).waitFor();
    await printing.click();
    await page.getByRole('heading', { name: 'Suggested questions' }).waitFor();
    await page.goto(origin + '/research/vendors?tab=who-received-the-money&service=printing');
    await page.getByRole('button', { name: 'Filters', exact: true }).click();
    const panel = page.getByRole('dialog', { name: 'Filters' });
    await panel.getByRole('combobox', { name: 'Filing year' }).waitFor();
    await panel.getByRole('button', { name: 'Done' }).click();
    const name = page.getByRole('link', { name: 'Exact Print LLC', exact: true });
    const amount = page.getByRole('link', { name: /View payments to Exact Print LLC/ });
    assert.notEqual(await name.getAttribute('href'), await amount.getAttribute('href'));
    const row = amount.locator('xpath=ancestor::tr');
    assert.equal(
      await row.evaluate((el) => getComputedStyle(el).display),
      width < 768 ? 'flex' : 'table-row',
    );
    await amount.click();
    await page.getByRole('heading', { name: 'Payments to Exact Print LLC' }).waitFor();
    assert.ok(
      urls.some(
        (u) =>
          u.pathname.endsWith('/vendor-payments') &&
          u.searchParams.get('service') === 'printing' &&
          u.searchParams.get('vendor') === 'Exact Print LLC',
      ),
    );
    await page.goto(origin + '/money/vendor-names?q=Exact+Print+LLC');
    await page.getByText(/A possible alias stays outside the verified total/).waitFor();
    const payments = page.getByRole('region', { name: 'Verified payments to Exact Print' });
    await payments.getByRole('link', { name: 'Filed payer' }).waitFor();
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
      true,
    );
    if (width < 768) assert.ok(await payments.evaluate((el) => el.scrollWidth > el.clientWidth));
    const more = page.getByText('Why are these combined?', { exact: true });
    await more.click();
    await page.getByText('Address in the filing', { exact: true }).waitFor();
    await page.getByRole('link', { name: 'View payment rows' }).click();
    await page.getByRole('heading', { name: 'Payments to Exact Print LLC' }).waitFor();
    assert.ok(
      urls.some(
        (u) =>
          u.pathname.endsWith('/vendor-payments') &&
          u.searchParams.get('all_years') === 'true' &&
          !u.searchParams.has('year'),
      ),
    );
  }
});

test('a saved name search keeps its result count, retry target and rerun address', async (t) => {
  const { page, origin } = await openBrowser(t, { hasTouch: true });
  await installBrowserAccount(page, origin);
  const name = 'Bliss, Matt House Committee';
  const year = 2026;
  const rows = [{ name, registration: '17881', filings: 2, status: 'Registered' }];
  await page.route('**/finance/investigations/account-research?**', (route) =>
    route.fulfill({
      json: { data: { source_version: 'fixture', rows, total: 1, more: false, year } },
    }),
  );
  let saved, requests;
  await page.route('**/finance/workspace/**', async (route) => {
    const url = new URL(route.request().url());
    const result = (data) => route.fulfill({ json: { data } });
    if (url.pathname.endsWith('/saved-searches/status')) {
      return result({
        saved: !!saved && saved.context.position === url.searchParams.get('position'),
      });
    }
    if (url.pathname.endsWith('/saved-searches') && route.request().method() === 'POST') {
      requests.push(route.request().postDataJSON());
      if (requests.length === 1)
        return route.fulfill({ status: 503, json: { detail: 'Unavailable' } });
      saved = {
        id: 'private-a',
        context: requests.at(-1).context,
        matter_id: null,
        saved_at: '2026-12-08T12:00:00Z',
      };
      return result(saved);
    }
    if (url.pathname.endsWith('/summary'))
      return result({
        saved_search_count: saved ? 1 : 0,
        report_count: 0,
        following_count: 0,
        recent_drafts: [],
        recent_versions: [],
      });
    return result({ items: saved ? [saved] : [], next_cursor: null });
  });
  for (const width of [390, 820, 1280]) {
    saved = undefined;
    requests = [];
    await page.setViewportSize({ width, height: 900 });
    await page.goto(
      origin + '/research/campaign-finance?tab=candidate-committees&q=MATT&year=2026',
    );
    const count = page.getByText('1 registered account · 2026', { exact: true });
    const save = page.getByRole('button', { name: 'Save search', exact: true });
    await save.waitFor();
    const before = await save.boundingBox(),
      alongside = await count.boundingBox();
    assert.ok(alongside.y < before.y + before.height && before.y < alongside.y + alongside.height);
    if (width === 390) await save.tap();
    else {
      await save.focus();
      await page.keyboard.press('Enter');
    }
    const retry = page.getByRole('button', { name: 'Try again', exact: true });
    await retry.waitFor();
    assert.deepEqual(await retry.boundingBox(), before);
    await retry.press('Enter');
    const done = page.getByRole('button', { name: 'Search saved', exact: true });
    await done.waitFor();
    assert.deepEqual(await done.boundingBox(), before);
    assert.equal(
      await done.evaluate((el) => getComputedStyle(el).backgroundColor),
      'rgb(234, 244, 247)',
    );
    assert.equal(requests[0].request_id, requests[1].request_id);
    assert.equal(saved.context.scope.displayed_query, 'MATT');
    await page.goto(origin + '/saved-searches');
    await page.getByRole('link', { name: 'Run again' }).first().click();
    await done.waitFor();
    assert.equal(await page.getByRole('searchbox').inputValue(), 'MATT');
    assert.equal(new URL(page.url()).searchParams.get('year'), '2026');
    assert.equal(new URL(page.url()).searchParams.get('tab'), 'candidate-committees');
  }
});

test('Committee officer source records stay together on a phone and desktop', async (t) => {
  const { page, origin } = await openBrowser(t);
  await installBrowserAccount(page, origin);
  const ward = JSON.parse(
    await readFile(
      new URL('../src/__tests__/fixtures/officer-listing.json', import.meta.url),
      'utf8',
    ),
  );
  await page.route(origin + '/api/v1/**', (route) => {
    const u = new URL(route.request().url());
    if (u.pathname.endsWith('/finance/access')) return route.fallback();
    if (u.pathname.endsWith('/finance/role-records') && u.searchParams.get('grouped') === 'true')
      return route.fulfill({
        json: {
          data: {
            source_version: 'test',
            findings: [ward],
            scope: { grouped: true },
            gaps: [],
            total: 1,
            documented_account: {
              name: 'Abeler, Jim Senate Committee',
              registration: '17868',
              type: 'Candidate committee',
              jurisdiction: 'Minnesota',
              year: 2026,
              citation: ward.citations[0],
            },
          },
        },
      });
    return route.fulfill({ status: 404, json: { detail: 'No records' } });
  });
  for (const width of [390, 1280]) {
    await page.setViewportSize({ width, height: 820 });
    await page.goto(origin + '/money/committees/17868?year=2026');
    const treasurer = page.getByRole('region', { name: 'Treasurer' });
    const card = treasurer.getByRole('listitem');
    await card.first().waitFor();
    assert.equal(await card.count(), 1);
    assert.match(await card.innerText(), /^Rowan Tessaly/);
    assert.equal(await card.getByRole('link').count(), 0);
    const summary = card.getByText('Officer records', { exact: true });
    await summary.focus();
    await page.keyboard.press('Enter');
    assert.equal(await card.getByRole('link').count(), 5);
    assert.match(await card.innerText(), /Filed as Tessaly, Rowan/);
    for (const r of ward.officer_records) assert.ok((await card.innerText()).includes(r.period));
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth > innerWidth),
      false,
    );
    assert.equal(await summary.evaluate((el) => el === document.activeElement), true);
    await summary.click();
    assert.equal(await card.getByRole('link').count(), 0);
  }
});

test('Incoming and Past Legislators remain separate from Current at phone and desktop widths', async (t) => {
  const { page, origin } = await openBrowser(t);
  const incoming = JSON.parse(
    await readFile(
      new URL('../../../alethical/api/data/incoming_legislature_95.json', import.meta.url),
    ),
  );
  const first = incoming.members[0];
  const former = {
    kind: 'legislator',
    id: 'past-member',
    slug: 'past-member',
    name: 'Past Member',
    service_status: 'former',
    periods: [{ chamber: 'house', district: '12A', end_date: '2025-06-01' }],
  };
  await installBrowserAccount(page, origin);
  let phase = 'scheduled';
  await page.route('**/api/v1/legislator-rosters/incoming', (route) =>
    route.fulfill({ json: { data: phase === 'promoted' ? null : { ...incoming, status: phase } } }),
  );
  await page.route('**/api/v1/finance/people?**', (route) => {
    const past = new URL(route.request().url()).searchParams.get('service') === 'former';
    const rows = past ? [former] : [];
    return route.fulfill({
      json: {
        data: {
          version: 'aaaaaaaaaaaaaaaa',
          roster_status: phase,
          unconfirmed_51a: phase === 'promoted',
          rows,
          total: rows.length,
          limit: 10,
          offset: 0,
          type: 'legislators',
          status_as_of: '2026-12-17',
        },
      },
    });
  });

  for (const width of [390, 1280]) {
    await page.setViewportSize({ width, height: 850 });
    await page.goto(origin + '/legislators');
    await page.getByRole('link', { name: 'Incoming Legislators' }).click();
    await page.getByText('Scheduled to take office January 4, 2027', { exact: false }).waitFor();
    const name = page.getByRole('link', { name: first.name, exact: true });
    assert.equal(await name.getAttribute('href'), first.record_url);
    const search = page.getByRole('searchbox', {
      name: 'Search incoming legislators by name or district',
    });
    await search.fill(first.name);
    assert.equal(await page.locator('.pp-roster-list li').count(), 1);
    await search.fill('1A');
    assert.equal(await page.locator('.pp-roster-list li').count(), 1);
    const seat = incoming.members.find((member) => member.district_code === '01A');
    assert.equal(await page.locator('.pp-roster-list li a').textContent(), seat.name);
    await search.fill('House District 01A');
    assert.equal(await page.locator('.pp-roster-list li a').textContent(), seat.name);
    await search.fill('');
    assert.equal(await page.locator('.pp-roster-list li').count(), 200);
    await page.getByText(/Checked on January 1, 2027/).waitFor();
    const notice = page.getByRole('link', { name: /House District 51A .*Mike Howard/ });
    assert.equal(
      await notice.getAttribute('href'),
      'https://www.lrl.mn.gov/legdb/fulldetail?id=15518',
    );
    await page.getByRole('link', { name: 'Past Legislators' }).click();
    await page.getByRole('link', { name: /Past Member/ }).waitFor();
    assert.equal(await name.count(), 0);
    await page.getByRole('link', { name: 'Current Legislators' }).click();
    assert.equal(
      await page.getByRole('link', { name: 'Current Legislators' }).getAttribute('aria-current'),
      'page',
    );
  }
  phase = 'pending';
  await page.reload();
  const pending = page.getByText(
    'The new term has begun. The current roster is pending verification.',
  );
  await pending.waitFor();
  await page.getByRole('link', { name: 'Incoming Legislators' }).click();
  await pending.waitFor();
  assert.equal(
    await page.getByText('Check Current Legislators for who is serving', { exact: false }).count(),
    0,
  );
  phase = 'promoted';
  await page.goto(origin + '/legislators');
  await page.reload();
  await page.getByText('House District 51A has no confirmed member on file').waitFor();
  await page.getByRole('link', { name: 'Past Legislators' }).click();
  await page.getByRole('link', { name: /Past Member/ }).waitFor();
  assert.equal(await page.getByText(/no confirmed member on file/).count(), 0);
});

test('Filings opens the selected edition and restores the campaign search', async (t) => {
  const { page, origin } = await openBrowser(t);
  await installBrowserAccount(page, origin);
  page.setDefaultTimeout(5000);
  await page.route('**/api/v1/finance/investigations/account-research?**', (route) =>
    route.fulfill({
      json: { data: { source_version: 'held', rows: [], total: 0, more: false, year: 2026 } },
    }),
  );
  await page.route('**/api/v1/finance/workspace/**', (route) =>
    route.fulfill({ json: { data: { saved: false } } }),
  );
  await page.route('**/api/v1/finance/research/campaign-finance?**', (route) => {
    const scope = Object.fromEntries(new URL(route.request().url()).searchParams);
    const names = scope.sort === 'committee' ? ['Alpha', 'Beta'] : ['Beta', 'Alpha'];
    return route.fulfill({
      json: {
        data: {
          scope: { ...scope, topic: 'campaign-finance' },
          source_version: 'held',
          state: 'ready',
          title: 'Campaign finance',
          active_tab: 'filings',
          tabs: [{ id: 'filings', label: 'Filings' }],
          sort_options: [
            { id: '', label: 'Newest filing first' },
            { id: 'committee', label: 'Committee name A–Z' },
          ],
          findings: names.map((name) => ({
            id: name,
            title: 'Year-end report',
            kind: 'record',
            qualifications: [],
            export_rows: {},
            fields: {
              committee: name,
              filing_year: 2025,
              registration: name === 'Alpha' ? '12345' : '12346',
              period_end: '2025-12-31',
              filed_date: name === 'Alpha' ? '2026-01-20' : '2026-01-23',
              amendment_index: 1,
            },
            path:
              '/money/committees/' +
              (name === 'Alpha' ? '12345' : '12346') +
              '?year=2025&report=17&report_snapshot=held',
            citations: [
              {
                source: 'Board',
                locator: 'Filing',
                source_url: 'https://cfb.mn.gov/',
                retrieved_at: '2026-12-16',
              },
            ],
          })),
          has_more: false,
          total: 2,
          gaps: [],
        },
      },
    });
  });
  await page.route('**/api/v1/**/12345/**', (route) => {
    const url = new URL(route.request().url());
    const common = { registration_number: '12345', year: 2025 };
    if (url.pathname.endsWith('/finance')) {
      return route.fulfill({
        json: {
          data: {
            ...common,
            committee_name: 'Alpha',
            entity_type: 'PCC',
            register: { state: 'reported', kind: 'candidate_committee', name: 'Alpha' },
            money_in: { state: 'not_reported' },
            money_out: { state: 'not_reported' },
            payment_copied_at: {},
            filings_copied_at: '2026-03-01',
          },
        },
      });
    }
    if (url.pathname.endsWith('/report-figures')) {
      return route.fulfill({
        json: {
          data: {
            ...common,
            state: 'reported',
            snapshot_id: 'held',
            reports: [
              { record_number: 16, report_name: 'Earlier filing', figures_state: 'unavailable' },
              {
                record_number: 17,
                report_name: 'Year-end report',
                effective_amendment_index: 1,
                cut_off_date: '2025-12-31',
                filed_date: '2026-01-20',
                period_start: '2025-01-01',
                total_receipts: '0.00',
                figures_copied_at: '2026-01-23T18:00:00Z',
                figures_state: 'reported',
              },
            ],
          },
        },
      });
    }
    return route.fulfill({ status: 404, json: { detail: 'No records' } });
  });
  for (const width of [390, 820, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(origin + '/research/campaign-finance?tab=candidate-committees');
    await page.getByRole('tab', { name: 'Filings' }).click();
    const results = page.getByRole('main');
    const first = results.getByRole('link', { name: /Year-end report/ }).first();
    await first.waitFor();
    assert.match(await first.getAttribute('href'), /12346\?/);
    await page.getByRole('combobox', { name: /Sort by/ }).selectOption('committee');
    await results.locator('a[href*="12345?"]').first().waitFor();
    await page.waitForFunction(() =>
      document.querySelector('main a[href*="report="]')?.href.includes('12345?'),
    );
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth > innerWidth),
      false,
    );
    const from = new URL(page.url());
    await first.press('Enter');
    await page.waitForURL('**/money/committees/12345?**');
    const params = new URL(page.url()).searchParams;
    assert.equal(params.get('report_snapshot'), 'held');
    assert.equal(params.get('report'), '17');
    assert.equal(params.get('year'), '2025');
    assert.equal(params.get('from'), from.pathname + from.search);
    const figures = page.locator('.cmt-official');
    await figures
      .getByText(/Year-end report/)
      .first()
      .waitFor();
    const viewed = await figures.innerText();
    assert.match(viewed, /Campaign Finance Board totals/);
    assert.match(viewed, /We can’t confirm they include Amendment 1/);
    assert.match(viewed, /Total receipts\s+\$0/);
    assert.match(viewed, /Totals copied Jan 23, 2026/);
    assert.doesNotMatch(viewed, /Earlier filing|list has changed|as filed in the selected report/);
    const card = await figures.evaluate((element) => ({
      width: element.clientWidth,
      scroll: element.scrollWidth,
      right: element.getBoundingClientRect().right,
      viewport: innerWidth,
    }));
    assert.ok(card.scroll <= card.width && card.right <= card.viewport, JSON.stringify(card));
    await page.goBack();
    await results.locator('a[href*="12345?"]').first().waitFor();
    await page.waitForFunction(() =>
      document.querySelector('main a[href*="report="]')?.href.includes('12345?'),
    );
  }
});

test('Recent activity keeps both hearings, sources and return context', async (t) => {
  const { page, origin } = await openBrowser(t);
  await installBrowserAccount(page, origin);
  page.setDefaultTimeout(4500);
  let fail = false;
  await page.route('**/api/v1/finance/research/legislative-activity**', (route) => {
    const p = new URL(route.request().url()).searchParams;
    if (fail) return route.fulfill({ status: 503, json: { detail: 'Unavailable' } });
    const committees = [
      {
        id: 'house:94:1',
        name: 'Judiciary Finance and Civil Law',
        chamber: 'house',
      },
      {
        id: 'house:94:2',
        name: 'Public Safety Finance and Policy',
        chamber: 'house',
      },
    ];
    const day =
      p.get('start_date') || (p.get('period') === 'yesterday' ? '2026-12-16' : '2026-12-17');
    const events =
      day === '2026-03-25' && p.get('chamber') !== 'senate'
        ? committees
            .map(({ id, name }, i) => ({
              id: 'hearing:' + id,
              date: day,
              kind: 'committee_hearing',
              chamber: 'house',
              bill_key: '94-2026-HF3826',
              bill_number: 'HF 3826',
              bill_title:
                'Identity theft crime; definitions modified and added, attorney general and county attorneys provided with additional subpoena authority, and statutes of limitation altered for fraud-related offenses',
              bill_label: 'Identity theft',
              committee_id: id,
              committee_name: name,
              action_text: i ? 'Recording at 32:47' : 'Recording at 12:39',
              source_url: 'https://www.house.mn.gov/hjvid/94/' + (i ? '899962' : '899955'),
            }))
            .filter((e) => !p.get('committee') || e.committee_id === p.get('committee'))
        : [];
    return route.fulfill({
      json: {
        data: {
          events,
          start_date: day,
          end_date: p.get('end_date') || day,
          offset: Number(p.get('offset')),
          limit: 25,
          source_version: 'a'.repeat(64),
          has_more: day === '2026-03-25' && !p.has('offset') && !p.has('committee'),
          filters: { committees, topics: [{ id: 'Health', name: 'Health' }] },
        },
      },
    });
  });
  for (const width of [390, 820, 1280]) {
    await page.setViewportSize({ width, height: 820 });
    await page.goto(origin + '/research/bills?tab=activity');
    await page.getByRole('tab', { name: 'Recent activity', selected: true }).waitFor();
    await page.getByText('No matching activity found').waitFor();
    await page.getByText('Custom', { exact: true }).click();
    await page.getByRole('button', { name: 'Apply dates' }).click();
    await page.getByText('Choose a start and end date on or before today').waitFor();
    await page.keyboard.press('Escape');
    await page.getByRole('dialog').waitFor({ state: 'hidden' });
    assert.equal(await page.evaluate(() => document.activeElement.textContent), 'Custom');
    await page.getByText('Custom', { exact: true }).click();
    for (const label of ['Start date', 'End date']) await page.getByLabel(label).fill('2026-03-25');
    await page.getByRole('button', { name: 'Apply dates' }).click();
    await page.getByText('Recording at 32:47', { exact: true }).first().waitFor();
    const bills = page.getByRole('link', { name: /^HF 3826/ });
    assert.equal(await bills.count(), 2);
    assert.match(await bills.first().innerText(), /definitions modified and added/);
    assert.equal(await page.getByText('Identity theft', { exact: true }).count(), 2);
    const evidence = page.getByRole('link', { name: /View source/ });
    assert.equal(await evidence.count(), 2);
    assert.equal(
      await evidence.last().getAttribute('href'),
      'https://www.house.mn.gov/hjvid/94/899962',
    );
    assert.equal(await evidence.last().getAttribute('referrerpolicy'), 'no-referrer');
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth > innerWidth),
      false,
    );
    const filters = page.getByRole('button', { name: /^Filters/ });
    await filters.click();
    await page.mouse.click(4, 4);
    await page.getByRole('dialog').waitFor({ state: 'hidden' });
    assert.equal(new URL(page.url()).searchParams.get('when'), 'custom');
    await filters.click();
    const box = page.getByRole('dialog');
    await box.getByLabel('Committee').selectOption('house:94:2');
    await box.getByLabel('Topic').selectOption('Health');
    await box.getByRole('button', { name: 'Done' }).click();
    await page.getByText(/New bills may not have a topic yet/).waitFor();
    await page.getByText('Recording at 12:39').waitFor({ state: 'hidden' });
    assert.equal(await bills.count(), 1);
    await page.getByRole('button', { name: 'Clear filters' }).click();
    await page.getByRole('button', { name: 'Next', exact: true }).click();
    await page.getByText('Page 2', { exact: true }).waitFor();
    assert.equal(new URL(page.url()).searchParams.get('offset'), '25');
    const before = page.url();
    await bills.last().press('Enter');
    await page.waitForURL('**/bills/94-2026-HF3826?**');
    await page.goBack();
    await page.waitForURL(before);
    await page.waitForFunction(() => document.activeElement?.textContent.includes('HF 3826'));
    assert.ok(await bills.last().evaluate((el) => el === document.activeElement));
    fail = true;
    await page.getByText('Yesterday', { exact: true }).click();
    await page.getByText('Previous results', { exact: true }).waitFor();
    assert.equal(await bills.count(), 2);
    fail = false;
    await page.getByRole('button', { name: 'Try again' }).click();
    await page.getByText('No matching activity found').waitFor();
    assert.equal(await bills.count(), 0);
  }
});

test('Filings returns keyboard focus to paging after a delayed page read', async (t) => {
  const { page, origin } = await openBrowser(t, { viewport: { width: 390, height: 820 } });
  await installBrowserAccount(page, origin);
  page.setDefaultTimeout(3500);
  let unavailable = false;
  await page.route('**/api/v1/finance/research/campaign-finance?**', async (route) => {
    const query = new URL(route.request().url()).searchParams;
    if (unavailable) return route.fulfill({ status: 404, json: { detail: 'Unavailable' } });
    const offset = Number(query.get('offset'));
    if (offset) await new Promise((resolve) => setTimeout(resolve, 250));
    return route.fulfill({
      json: {
        data: {
          scope: { topic: 'campaign-finance', tab: 'filings' },
          source_version: 'held',
          state: 'ready',
          title: 'Campaign finance',
          active_tab: 'filings',
          tabs: [{ id: 'filings', label: 'Filings' }],
          sort_options: [
            { id: '', label: 'Newest filing first' },
            { id: 'committee', label: 'Committee name A–Z' },
          ],
          findings: [
            {
              id: String(offset),
              title: offset ? 'Report on the next page' : 'Report on the first page',
              kind: 'record',
              qualifications: [],
              export_rows: {},
              fields: { committee: 'Alpha', registration: '12345', filed_date: '2026-01-20' },
              path: '/money/committees/12345?year=2025&report=17&report_snapshot=held',
              citations: [
                { source: 'Board', locator: 'Filing', source_url: 'https://cfb.mn.gov/' },
              ],
            },
          ],
          has_more: offset === 0,
          total: 26,
          gaps: [],
        },
      },
    });
  });
  await page.goto(origin + '/research/campaign-finance?tab=filings&year=2025&sort=committee');
  const next = page.getByRole('button', { name: 'Next', exact: true });
  await next.press('Enter');
  await page.getByRole('link', { name: 'Report on the next page', exact: true }).waitFor();
  await page.waitForFunction(() => document.activeElement?.textContent.trim() === 'Next');
  assert.equal(await next.getAttribute('aria-disabled'), 'true');
  const address = new URL(page.url()).searchParams;
  assert.deepEqual(
    ['year', 'sort', 'version'].map((key) => address.get(key)),
    ['2025', 'committee', 'held'],
  );
  const previous = page.getByRole('button', { name: 'Previous', exact: true });
  await previous.press('Enter');
  await page.getByRole('link', { name: 'Report on the first page', exact: true }).waitFor();
  await page.waitForFunction(() => document.activeElement?.textContent.trim() === 'Previous');
  unavailable = true;
  await page.getByRole('combobox', { name: 'Sort by' }).selectOption('');
  await page.getByText('Couldn’t load the records', { exact: true }).waitFor();
  await page.getByText(/^Previous results/).waitFor();
  assert.equal(
    await page.getByRole('link', { name: 'Report on the first page', exact: true }).count(),
    0,
  );
  unavailable = false;
  await page.getByRole('button', { name: 'Try again' }).click();
  await page.getByRole('link', { name: 'Report on the first page', exact: true }).waitFor();
});

test('Recent activity refreshes the selected day without changing its filters', async (t) => {
  const { page, origin } = await openBrowser(t);
  await installBrowserAccount(page, origin);
  page.setDefaultTimeout(3500);
  await page.clock.install({ time: new Date('2026-12-17T18:00:00Z') });
  const reads = [];
  let sourceUpdated = false;
  await page.route('**/api/v1/finance/research/legislative-activity**', (route) => {
    reads.push(new URL(route.request().url()).searchParams);
    return route.fulfill({
      json: {
        data: {
          start_date: '2026-12-17',
          end_date: '2026-12-17',
          events: !sourceUpdated
            ? []
            : [
                {
                  id: 'new-hearing',
                  date: '2026-12-17',
                  kind: 'committee_hearing',
                  chamber: 'house',
                  bill_key: '94-2026-HF3826',
                  bill_number: 'HF 3826',
                  bill_title: 'New hearing',
                  committee_name: 'Judiciary Finance and Civil Law',
                  action_text: 'Recording available',
                  source_url: 'https://www.house.mn.gov/hjvid/94/899955',
                },
              ],
          offset: 0,
          limit: 25,
          has_more: false,
          filters: { committees: [], topics: [] },
        },
      },
    });
  });
  await page.goto(origin + '/research/bills?tab=activity&chamber=house');
  await page.getByText('No matching activity found').waitFor();
  const baseline = reads.length;
  sourceUpdated = true;
  await page.getByRole('button', { name: 'Today', exact: true }).press('Enter');
  await page.getByRole('link', { name: /New hearing/ }).waitFor();
  assert.equal(reads.length, baseline + 1);
  assert.equal(reads.at(-1).get('chamber'), 'house');
  assert.equal(reads.at(-1).get('period'), 'today');
  sourceUpdated = false;
  await page.clock.fastForward(60_001);
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  await page.getByText('No matching activity found').waitFor();
  assert.equal(reads.length, baseline + 2);
  assert.equal(reads.at(-1).get('chamber'), 'house');
});

test('Recent activity restarts with fresh records if a source changes between pages', async (t) => {
  const { page, origin } = await openBrowser(t);
  await installBrowserAccount(page, origin);
  page.setDefaultTimeout(3500);
  let version = 'a'.repeat(64);
  let offline = false;
  const reads = [];
  await page.route('**/api/v1/finance/research/legislative-activity**', (route) => {
    const query = new URL(route.request().url()).searchParams;
    const offset = Number(query.get('offset'));
    const pinned = query.get('version');
    reads.push([offset, pinned, query.get('chamber')]);
    if (offline) return route.fulfill({ status: 503, json: { detail: 'Unavailable' } });
    if (pinned && pinned !== version) {
      return route.fulfill({
        status: 409,
        json: { type: 'https://api.alethical.com/problems/records-changed' },
      });
    }
    return route.fulfill({
      json: {
        data: {
          source_version: version,
          start_date: '2026-03-25',
          end_date: '2026-03-25',
          events: [
            {
              id: 'event-' + offset,
              date: '2026-03-25',
              kind: 'introduction',
              chamber: 'house',
              bill_key: '94-2026-HF3826',
              bill_number: 'HF 3826',
              bill_title: 'Bill edition ' + version[0],
              action_text: 'Introduction and first reading',
              source_url: 'https://www.revisor.mn.gov/bills/94/2026/0/HF/3826/',
            },
          ],
          offset,
          limit: 25,
          has_more: !offset,
          filters: { committees: [], topics: [] },
        },
      },
    });
  });
  await page.goto(
    origin +
      '/research/bills?tab=activity&chamber=house&when=custom&start=2026-03-25&end=2026-03-25',
  );
  await page
    .getByRole('link', { name: /Bill edition a/ })
    .first()
    .waitFor();
  const next = page.getByRole('button', { name: 'Next', exact: true });
  version = 'b'.repeat(64);
  await next.click();
  await page.getByText('The source changed', { exact: true }).waitFor();
  assert.deepEqual(reads.at(-1), [25, 'a'.repeat(64), 'house']);
  assert.equal(await page.getByRole('link', { name: /Bill edition a/ }).count(), 0);
  offline = true;
  await page.getByRole('button', { name: 'Try again' }).press('Enter');
  await page.getByText('Couldn’t load the records').waitFor();
  assert.equal(await page.getByRole('link', { name: /Bill edition a/ }).count(), 0);
  offline = false;
  await page.getByRole('button', { name: 'Try again' }).click();
  await page
    .getByRole('link', { name: /Bill edition b/ })
    .first()
    .waitFor();
  assert.deepEqual(reads.at(-1), [0, null, 'house']);
  await next.click();
  await page.getByText('Page 2', { exact: true }).waitFor();
  assert.deepEqual(reads.at(-1), [25, version, 'house']);
  version = 'c'.repeat(64);
  await page.getByRole('button', { name: 'Previous', exact: true }).click();
  await page.getByText('The source changed', { exact: true }).waitFor();
  await page.getByRole('button', { name: 'Try again' }).click();
  await page
    .getByRole('link', { name: /Bill edition c/ })
    .first()
    .waitFor();
  assert.deepEqual(reads.at(-1), [0, null, 'house']);
});

test('Recent activity starts on page one when Minnesota rolls into a new day', async (t) => {
  const { page, origin } = await openBrowser(t);
  await installBrowserAccount(page, origin);
  page.setDefaultTimeout(3500);
  await page.clock.install({ time: new Date('2026-12-17T05:59:30Z') });
  let midnight = false;
  const reads = [];
  await page.route('**/api/v1/finance/research/legislative-activity**', (route) => {
    const filters = new URL(route.request().url()).searchParams;
    if (midnight) reads.push(filters);
    const day = midnight ? '2026-12-17' : '2026-12-16';
    return route.fulfill({
      json: {
        data: {
          start_date: day,
          end_date: day,
          events: [],
          offset: Number(filters.get('offset')),
          limit: 25,
          has_more: false,
          filters: { committees: [], topics: [] },
        },
      },
    });
  });
  await page.goto(
    origin + '/research/bills?tab=activity&chamber=house&offset=25&version=' + 'a'.repeat(64),
  );
  await page.getByText('Page 2', { exact: true }).waitFor();
  midnight = true;
  await page.clock.fastForward(60_001);
  await page.getByText('December 17, 2026 · Minnesota time', { exact: true }).waitFor();
  await page.waitForURL('**tab=activity&chamber=house');
  assert.ok(reads.length > 0);
  assert.ok(
    reads.every(
      (filters) =>
        !filters.has('offset') && !filters.has('version') && filters.get('chamber') === 'house',
    ),
  );
});

test('Filings restart fetches a fresh first page when the published source changes', async (t) => {
  const { page, origin } = await openBrowser(t);
  await installBrowserAccount(page, origin);
  page.setDefaultTimeout(3500);
  let version = 'first-release';
  let restartError = 0;
  const reads = [];
  await page.route('**/api/v1/finance/research/campaign-finance?**', (route) => {
    const query = new URL(route.request().url()).searchParams;
    const offset = Number(query.get('offset'));
    const pinned = query.get('version');
    reads.push({ offset, pinned, version });
    if (pinned && pinned !== version) {
      return route.fulfill({
        status: 409,
        json: { type: 'https://api.alethical.com/problems/records-changed' },
      });
    }
    if (!pinned && restartError) {
      return route.fulfill({
        status: restartError,
        json: { detail: 'Unavailable' },
      });
    }
    return route.fulfill({
      json: {
        data: {
          scope: { topic: 'campaign-finance', tab: 'filings' },
          source_version: version,
          state: 'ready',
          title: 'Campaign finance',
          active_tab: 'filings',
          tabs: [{ id: 'filings', label: 'Filings' }],
          findings: [
            {
              id: String(offset),
              title: (offset ? 'Page 2' : 'Page 1') + ' filing from ' + version,
              kind: 'record',
              qualifications: [],
              export_rows: {},
              fields: { filing_year: 2025 },
              path: '/money/committees/12345?year=2025&report=17&report_snapshot=' + version,
              citations: [
                { source: 'Board', locator: 'Filing', source_url: 'https://cfb.mn.gov/' },
              ],
            },
          ],
          has_more: offset < 50,
          total: 51,
          gaps: [],
        },
      },
    });
  });
  const initial = origin + '/research/campaign-finance?tab=filings&year=2025&sort=committee';
  await page.goto(initial);
  await page
    .getByRole('link', { name: '2025 · Page 1 filing from first-release', exact: true })
    .waitFor();
  version = 'second-release';
  const next = page.getByRole('button', { name: 'Next', exact: true });
  await next.click();
  await page.getByText('The source changed', { exact: true }).waitFor();
  const tryAgain = page.getByRole('button', { name: 'Try again', exact: true });
  const oldReport = page.getByRole('link', {
    name: '2025 · Page 1 filing from first-release',
    exact: true,
  });
  for (const error of [404, 503]) {
    restartError = error;
    const failedRestart = page.waitForResponse(
      (response) =>
        response.url().includes('/finance/research/campaign-finance') &&
        response.status() === error,
    );
    await tryAgain.click();
    await failedRestart;
    await page.waitForURL(initial);
    await page.getByText('Couldn’t load the records', { exact: true }).waitFor();
    await page.getByText(/^Previous results/).waitFor();
    assert.equal(await oldReport.count(), 0);
    assert.equal(await next.count(), 0);
  }
  restartError = 0;
  await tryAgain.click();
  const refreshed = page.getByRole('link', {
    name: '2025 · Page 1 filing from second-release',
    exact: true,
  });
  await refreshed.click();
  await page.waitForURL('**/money/committees/12345?**');
  await page.goBack();
  await page.waitForURL(initial);
  await refreshed.waitFor();
  await next.click();
  await page
    .getByRole('link', { name: '2025 · Page 2 filing from second-release', exact: true })
    .waitFor();
  assert.deepEqual(reads.slice(-5), [
    { offset: 25, pinned: 'first-release', version: 'second-release' },
    { offset: 0, pinned: null, version: 'second-release' },
    { offset: 0, pinned: null, version: 'second-release' },
    { offset: 0, pinned: null, version: 'second-release' },
    { offset: 25, pinned: 'second-release', version: 'second-release' },
  ]);

  version = 'third-release';
  await next.click();
  await page.getByText('The source changed', { exact: true }).waitFor();
  await page.getByRole('button', { name: 'Try again', exact: true }).click();
  await page.waitForURL(initial);
  const newest = page.getByRole('link', {
    name: '2025 · Page 1 filing from third-release',
    exact: true,
  });
  await newest.click();
  await page.waitForURL('**/money/committees/12345?**');
  await page.goBack();
  await page.waitForURL(initial);
  await newest.waitFor();
  await next.click();
  await page
    .getByRole('link', { name: '2025 · Page 2 filing from third-release', exact: true })
    .waitFor();
  assert.deepEqual(reads.slice(-3), [
    { offset: 50, pinned: 'second-release', version: 'third-release' },
    { offset: 0, pinned: null, version: 'third-release' },
    { offset: 25, pinned: 'third-release', version: 'third-release' },
  ]);
});

test('Recent activity shows the Senate motion with its minutes on all screen sizes', async (t) => {
  const { page, origin } = await openBrowser(t);
  await installBrowserAccount(page, origin);
  page.setDefaultTimeout(4500);
  const day = '2025-03-19';
  const name = 'Agriculture, Veterans, Broadband, and Rural Development - Subcommittee on Veterans';
  const id = 'senate:94:3136';
  const motion =
    'Senator Kupec moved that S.F. 568, be recommended to pass and re-referred to the Agriculture, Veterans, Broadband, and Rural Development Committee. - MOTION PREVAILED.';
  const url =
    'https://www.lrl.mn.gov/archive/minutes/senate/2025/vets/20250319/vets_20250319_Minutes.pdf';
  await page.route('**/api/v1/finance/research/legislative-activity**', (route) =>
    route.fulfill({
      json: {
        data: {
          events: [
            {
              id: 'hearing:' + id,
              date: day,
              kind: 'committee_hearing',
              chamber: 'senate',
              bill_key: '94-2025-SF568',
              bill_number: 'SF 568',
              bill_title: 'Veteran definition expansion and advisory task force establishment',
              committee_id: id,
              committee_name: name,
              action_text: motion,
              source_url: url,
            },
          ],
          start_date: day,
          end_date: day,
          offset: 0,
          limit: 25,
          has_more: false,
          filters: {
            committees: [{ id, name, chamber: 'senate' }],
            topics: [],
          },
        },
      },
    }),
  );
  for (const width of [390, 820, 1280]) {
    await page.setViewportSize({ width, height: 820 });
    await page.goto(
      origin + '/research/bills?tab=activity&when=custom&start=' + day + '&end=' + day,
    );
    await page.getByText(motion, { exact: true }).waitFor();
    await page.getByText(name, { exact: true }).waitFor();
    const source = page.getByRole('link', { name: /^View source for SF 568/ });
    assert.equal(await source.getAttribute('href'), url);
    assert.equal(await source.getAttribute('referrerpolicy'), 'no-referrer');
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth > innerWidth),
      false,
    );
  }
});

test('Recent activity distinguishes unavailable minutes from no matching bills', async (t) => {
  const { page, origin } = await openBrowser(t);
  await installBrowserAccount(page, origin);
  page.setDefaultTimeout(4500);
  const date = '2026-01-15';
  const committee =
    'Rules and Administration - Subcommittee on the Federal Impact on Minnesotans and Economic Stability';
  await page.route('**/api/v1/finance/research/legislative-activity**', (route) =>
    route.fulfill({
      json: {
        data: {
          events: [],
          filters: { committees: [], topics: [] },
          start_date: date,
          end_date: date,
          coverage: { missing_minutes: [{ committee, dates: [date] }] },
          offset: 0,
          limit: 25,
          has_more: false,
        },
      },
    }),
  );
  for (const width of [390, 820, 1280]) {
    await page.setViewportSize({ width, height: 820 });
    await page.goto(
      origin + '/research/bills?tab=activity&when=custom&start=' + date + '&end=' + date,
    );
    await page.getByText('No matching activity found').waitFor();
    await page
      .getByText('Senate minutes unavailable for ' + committee + ' on January 15, 2026')
      .waitFor();
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth > innerWidth),
      false,
    );
  }
});
