import { expect, test, type Locator, type Page } from '@playwright/test';

// A video stops when the reader leaves its page. The app keeps a page drawn under the
// next one, so without this a video plays on out of sight. Going Back draws the page
// again; the video waits there, paused at the same place. Runs against the policy ads
// test backend and its seeded data (scripts/policy_ads_local_test_data.py), with the
// web app started on that backend. Nothing here reaches production.
test.skip(
  process.env.POLICY_ADS_E2E !== '1',
  'Set POLICY_ADS_E2E=1 with the test backend running.',
);

const BILL = '/bills/94-2026-HF5162';
const PROFILE = '/legislators/e2e-test-legislator';
const RECORD_LINK = 'a[href^="/placements/"]';

/** Every video on the page that is playing, pages drawn underneath included. */
const playing = (page: Page) =>
  page.evaluate(() =>
    [...document.querySelectorAll('video')]
      .filter((video) => !video.paused)
      .map((video) => video.getAttribute('src')),
  );

const videoBySrc = (page: Page, src: string) => page.locator(`video[src="${src}"]`).first();

const playerOf = (video: Locator) =>
  video.locator('xpath=ancestor::div[contains(@class,"pa-player")]');

const at = (video: Locator) => video.evaluate((node: HTMLVideoElement) => node.currentTime);

/** Presses Play and waits until the video has run past 1 second; returns its address. */
async function playFor(button: Locator) {
  await button.scrollIntoViewIfNeeded();
  const video = button.locator('xpath=ancestor::div[contains(@class,"pa-player")]//video');
  const src = (await video.getAttribute('src'))!;
  await button.click();
  const page = button.page();
  await expect.poll(() => at(videoBySrc(page, src))).toBeGreaterThan(1);
  return src;
}

/** The HF 5162 explainer with this title: its Play and the video Play fills the screen with. */
const explainer = (page: Page, title: string) => {
  const row = page.locator('.bx-item').filter({ has: page.getByRole('heading', { name: title }) });
  return {
    button: row.getByRole('button', { name: `Play ${title}` }),
    video: row.locator('video'),
  };
};

/** Presses an explainer's Play and waits until its full-screen video has run past 1 second. */
async function playExplainer(page: Page, title: string) {
  const { button, video } = explainer(page, title);
  await button.scrollIntoViewIfNeeded();
  await button.click();
  await expect.poll(() => video.evaluate((node) => document.fullscreenElement === node)).toBe(true);
  await expect.poll(() => at(video)).toBeGreaterThan(1);
  return (await video.getAttribute('src'))!;
}

/** Play, follow a record link, come Back: paused throughout, at the same place. */
async function leaveAndReturn(page: Page, path: string, button: Locator, leave: Locator) {
  const src = await playFor(button);
  await leave.click();
  await page.waitForURL(/\/placements\/\d+$/);
  await page.waitForTimeout(1500);
  expect(await playing(page), 'nothing plays after leaving').toEqual([]);
  const left = await at(videoBySrc(page, src));
  await page.waitForTimeout(1500);
  expect(await at(videoBySrc(page, src)), 'the video out of sight does not move').toBe(left);

  await page.goBack();
  await expect(page).toHaveURL(new RegExp(`${path}$`));
  const again = videoBySrc(page, src);
  await expect.poll(() => at(again), 'Back finds the same place').toBeCloseTo(left, 1);
  await page.waitForTimeout(2000);
  expect(await playing(page), 'nothing plays after Back').toEqual([]);
  expect(await at(again)).toBeCloseTo(left, 1);

  // The reader chooses Play, and it carries on from there.
  await playerOf(again)
    .getByRole('button', { name: /^Play / })
    .click();
  await expect.poll(() => at(again)).toBeGreaterThan(left + 0.5);
  console.log(`${path}: left at ${left.toFixed(1)}s, paused out of sight and after Back`);
}

for (const [name, viewport] of [
  ['phone', { width: 375, height: 812 }],
  ['tablet', { width: 768, height: 1024 }],
  ['desktop', { width: 1440, height: 900 }],
] as const) {
  test.describe(`${name} ${viewport.width}`, () => {
    test.use({ viewport });

    test('a bill explainer stays paused through full screen, a placement record and Back', async ({
      page,
    }) => {
      // An explainer plays full screen, so the reader leaves full screen (which pauses
      // it) before they can open anything else on the page.
      await page.goto(BILL);
      const { video } = explainer(page, 'Borrowing costs');
      const src = await playExplainer(page, 'Borrowing costs');
      await page.evaluate(() => document.exitFullscreen());
      await expect.poll(() => playing(page)).toEqual([]);
      const left = await at(video);
      await page.locator(`.pa-paid-section .pa-card ${RECORD_LINK}`).first().click();
      await page.waitForURL(/\/placements\/\d+$/);
      await page.waitForTimeout(1500);
      expect(await playing(page), 'nothing plays after leaving').toEqual([]);

      await page.goBack();
      await expect(page).toHaveURL(new RegExp(`${BILL}$`));
      const again = videoBySrc(page, src);
      await expect.poll(() => at(again), 'Back finds the same place').toBeCloseTo(left, 1);
      await page.waitForTimeout(2000);
      expect(await playing(page), 'nothing plays after Back').toEqual([]);

      // The reader chooses Play, and it carries on from there, full screen.
      await explainer(page, 'Borrowing costs').button.click();
      await expect.poll(() => at(again)).toBeGreaterThan(left + 0.5);
      console.log(`${BILL}: explainer left at ${left.toFixed(1)}s, paused after Back`);
    });

    test('a bill ad pauses when its placement record opens', async ({ page }) => {
      await page.goto(BILL);
      const card = page.locator('.pa-paid-section .pa-card:has(video)').first();
      const button = card.getByRole('button', { name: /^Play ad paid for by / });
      await leaveAndReturn(page, BILL, button, card.locator(RECORD_LINK));
    });

    test("a legislator's own video pauses when a placement record opens", async ({ page }) => {
      await page.goto(PROFILE);
      const button = page.getByRole('button', { name: /^Play video from / });
      const leave = page.locator(`section.ps-ads .pa-card ${RECORD_LINK}`).first();
      await leaveAndReturn(page, PROFILE, button, leave);
    });

    test('a profile ad pauses when its placement record opens', async ({ page }) => {
      await page.goto(PROFILE);
      const card = page.locator('section.ps-ads .pa-card:has(video)').first();
      const button = card.getByRole('button', { name: /^Play ad paid for by / });
      await leaveAndReturn(page, PROFILE, button, card.locator(RECORD_LINK));
    });

    test('a video pauses when the page is hidden and stays paused when shown', async ({ page }) => {
      await page.goto(BILL);
      const src = await playExplainer(page, 'Borrowing costs');
      // Headless browsers never hide a tab, so the browser's own signal is sent here.
      const show = (state: 'hidden' | 'visible') =>
        page.evaluate((state) => {
          Object.defineProperty(document, 'visibilityState', { configurable: true, value: state });
          Object.defineProperty(document, 'hidden', {
            configurable: true,
            value: state === 'hidden',
          });
          document.dispatchEvent(new Event('visibilitychange'));
        }, state);
      await show('hidden');
      await expect.poll(() => playing(page)).toEqual([]);
      const hidden = await at(videoBySrc(page, src));
      await show('visible');
      await page.waitForTimeout(2000);
      expect(await playing(page)).toEqual([]);
      expect(await at(videoBySrc(page, src))).toBe(hidden);
      console.log(`${BILL}: paused at ${hidden.toFixed(1)}s while hidden, still paused when shown`);
    });
  });
}
