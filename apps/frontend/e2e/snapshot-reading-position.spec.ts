import { expect, test, type Page } from '@playwright/test';
import { suppressSiteMetrics } from './suppress-site-metrics';

// A reader who scrolls the served page before the app replaces it keeps the
// passage they were reading where it was on screen (src/lib/snapshotReadingPosition.ts).
// The built homepage carries real links in its first response. The app's own
// download is held until the reader has scrolled, so the order is certain.
const LINK = 'a[href="/blog/sets/how-the-money-works"]';

async function holdTheApp(page: Page) {
  let release!: () => void;
  const gate = new Promise<void>((resolve) => (release = resolve));
  await page.route('**/_expo/static/js/web/index-*.js', async (route) => {
    await gate;
    await route.continue();
  });
  return release;
}

const appScroller = (page: Page) =>
  page
    .locator(LINK + ':visible')
    .first()
    .evaluate((link) => {
      let el = link.parentElement;
      while (el && !/(auto|scroll)/.test(getComputedStyle(el).overflowY)) el = el.parentElement;
      return el ? el.scrollTop : null;
    });

for (const width of [390, 820, 1280]) {
  test.describe(`${width}px`, () => {
    test.beforeEach(async ({ page, context }) => {
      await suppressSiteMetrics(context);
      await context.route('https://api.alethical.com/**', (route) => route.abort());
      await page.setViewportSize({ width, height: 800 });
    });

    test('a reader who scrolls the served page keeps the same link in place', async ({ page }) => {
      const release = await holdTheApp(page);
      const snapshot = page.locator('#root > .page-snapshot');
      const link = page.locator(LINK + ':visible').first();
      await page.goto('/', { waitUntil: 'commit' });
      let before: number;
      try {
        const original = snapshot.locator(LINK);
        await original.waitFor();
        await page.evaluate(() => document.fonts.ready);
        before = await original.evaluate((a) => {
          a.scrollIntoView({ block: 'center', behavior: 'instant' });
          return a.getBoundingClientRect().top;
        });
        expect(await snapshot.evaluate((el) => el.scrollTop)).toBeGreaterThan(0);
      } finally {
        release();
      }
      await expect(snapshot).toHaveCount(0);
      await expect(link).toBeVisible();
      await page.evaluate(() => document.fonts.ready);
      await expect
        .poll(async () =>
          Math.abs((await link.evaluate((el) => el.getBoundingClientRect().top)) - before),
        )
        .toBeLessThanOrEqual(2);

      // The reader's own scrolling after the app has drawn wins, including when
      // more of the page changes afterwards.
      await page.mouse.move(width / 2, 400);
      await page.mouse.wheel(0, -180);
      const y = () => link.evaluate((el) => el.getBoundingClientRect().top);
      await expect.poll(y).toBeGreaterThan(before + 40);
      await page.evaluate(() =>
        document.getElementById('root')!.append(document.createComment('late update')),
      );
      await page.evaluate(
        () => new Promise<void>((resolve) => requestAnimationFrame(() => resolve())),
      );
      expect(await y()).toBeGreaterThan(before + 40);
    });

    test('a reader still scrolling when the app arrives keeps their latest place', async ({
      page,
    }) => {
      const releaseApp = await holdTheApp(page);
      // Hold the screen's own file too, so the app has started watching and has
      // not yet drawn while the reader scrolls on.
      let releaseScreen!: () => void;
      const screenGate = new Promise<void>((resolve) => (releaseScreen = resolve));
      await page.route(
        /\/_expo\/static\/js\/web\/(?!index-|snapshotReadingPosition-).*\.js$/,
        async (route) => {
          await screenGate;
          await route.continue();
        },
      );
      const snapshot = page.locator('#root > .page-snapshot');
      const link = page.locator(LINK + ':visible').first();
      await page.goto('/', { waitUntil: 'commit' });
      let before: number;
      try {
        await snapshot.locator(LINK).waitFor();
        await page.evaluate(() => document.fonts.ready);
        await snapshot.evaluate((el) => (el.scrollTop = 200));
        releaseApp();
        await page.waitForFunction(() =>
          performance
            .getEntriesByType('resource')
            .some((entry) => entry.name.includes('snapshotReadingPosition')),
        );
        await page.waitForTimeout(200);
        before = await snapshot.locator(LINK).evaluate((a) => {
          a.scrollIntoView({ block: 'center', behavior: 'instant' });
          return a.getBoundingClientRect().top;
        });
      } finally {
        releaseApp();
        releaseScreen();
      }
      await expect(snapshot).toHaveCount(0);
      await page.evaluate(() => document.fonts.ready);
      await expect
        .poll(async () =>
          Math.abs((await link.evaluate((el) => el.getBoundingClientRect().top)) - before),
        )
        .toBeLessThanOrEqual(2);
    });

    test('a reader who has not scrolled starts the app at the top', async ({ page }) => {
      const release = await holdTheApp(page);
      await page.goto('/', { waitUntil: 'commit' });
      await page.locator('#root > .page-snapshot').waitFor();
      release();
      await expect(page.locator('#root > .page-snapshot')).toHaveCount(0);
      await expect(page.locator(LINK + ':visible').first()).toBeVisible();
      expect(await appScroller(page)).toBe(0);
    });
  });
}
