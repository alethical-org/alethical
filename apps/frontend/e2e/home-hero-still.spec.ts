import { expect, test } from '@playwright/test';

import { suppressSiteMetrics } from './suppress-site-metrics';

// The top bar, the hero and the top of the task panel under it must not move
// after first paint. 2 things have moved them before: the text the server sends
// first was drawn in another layout until the app replaced it, and text drawn
// before Libre Franklin arrived wrapped differently in Helvetica. This check
// makes both arrive late, records the top bar, the hero and where the finance
// task card starts on every frame from the first paint of the served text, and
// fails on any movement over 1px. Layout-shift scores cannot catch the first
// one: the browser scores a replaced element as 0. The card's own height may
// change by a line when the font swaps: nothing above it depends on it.

type Frame = {
  t: number;
  served: boolean;
  logo: [number, number];
  hero: number;
  card: number | null;
};

const delay = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

test.beforeEach(async ({ context }) => {
  await suppressSiteMetrics(context);
  // Home reads nothing from the data service before the hero settles.
  await context.route('https://api.alethical.com/**', (route) => route.abort());
  await context.route('**/fonts/libre-franklin-*.woff2', async (route) => {
    await delay(700);
    await route.continue().catch(() => {});
  });
  // Hold the app back so the served text stays on screen for several frames.
  await context.route('**/_expo/static/js/**', async (route) => {
    await delay(400);
    await route.continue().catch(() => {});
  });
  await context.addInitScript(() => {
    const frames: Frame[] = [];
    (window as unknown as { __heroFrames: Frame[] }).__heroFrames = frames;
    // The first drawn element showing exactly this text: the served copy and the
    // app use different elements, and the page holds hidden copies too.
    const shown = (text: string) =>
      Array.from(document.querySelectorAll('body *')).find((node) => {
        if (node.childElementCount > 0 || node.textContent !== text) return false;
        const box = node.getBoundingClientRect();
        return box.height > 0 && box.top < window.innerHeight;
      });
    const tick = () => {
      const eyebrow = shown('TRUTH, UNCONCEALED');
      const logo = shown('ALETHICAL');
      if (eyebrow && logo) {
        const card = Array.from(document.querySelectorAll('a[href="/money"]')).find(
          (node) =>
            node.textContent?.includes('Campaign finance and lobbying') &&
            node.querySelector('h2') !== null &&
            node.getBoundingClientRect().height > 0,
        );
        const logoBox = logo.getBoundingClientRect();
        frames.push({
          t: performance.now(),
          served: !!document.querySelector('#root .page-snapshot'),
          logo: [logoBox.left, logoBox.top],
          hero: eyebrow.getBoundingClientRect().top,
          card: card ? card.getBoundingClientRect().top : null,
        });
      }
      if (performance.now() < 6000) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  });
});

test.afterEach(async ({ context }) => {
  await context.unrouteAll({ behavior: 'ignoreErrors' });
});

for (const width of [1280, 900, 390]) {
  test(`homepage hero holds still from first paint at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/');
    // The app has replaced the served first paint.
    await expect(page.locator('#root .page-snapshot')).toHaveCount(0);
    await page.evaluate(() => document.fonts.ready);
    // A few more frames after the last arrival.
    await page.waitForTimeout(300);
    const frames = await page.evaluate(
      () => (window as unknown as { __heroFrames: Frame[] }).__heroFrames,
    );
    const loaded = (file: string) =>
      page.evaluate(
        (name) =>
          (performance.getEntriesByType('resource') as PerformanceResourceTiming[]).find((entry) =>
            entry.name.includes(name),
          )?.responseEnd ?? 0,
        file,
      );
    const libreLoaded = await loaded('/fonts/libre-franklin-latin');

    // The check only counts if every late arrival happened after first paint.
    expect(frames.length).toBeGreaterThan(10);
    expect(frames[0].served).toBe(true);
    expect(frames.some((frame) => !frame.served)).toBe(true);
    expect(libreLoaded).toBeGreaterThan(frames[0].t);

    const spread = (values: number[]) => Math.max(...values) - Math.min(...values);
    expect(spread(frames.map((frame) => frame.logo[0]))).toBeLessThanOrEqual(1);
    expect(spread(frames.map((frame) => frame.logo[1]))).toBeLessThanOrEqual(1);
    expect(spread(frames.map((frame) => frame.hero))).toBeLessThanOrEqual(1);
    const cards = frames.flatMap((frame) => (frame.card === null ? [] : [frame.card]));
    expect(cards.length).toBeGreaterThan(0);
    expect(spread(cards)).toBeLessThanOrEqual(1);
  });
}
