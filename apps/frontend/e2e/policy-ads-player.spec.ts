import { expect, test, type Page } from '@playwright/test';

// The HF 5162 explainers and paid ads as a reader meets them: nothing plays on its own,
// an explainer plays full screen and stops when the reader leaves full screen, its
// transcript opens from the keyboard, and a paid ad's first play counts once as opened.
// Runs against the policy ads test backend and its seeded data
// (scripts/policy_ads_local_test_data.py). Nothing here reaches production.
test.skip(
  process.env.POLICY_ADS_E2E !== '1',
  'Set POLICY_ADS_E2E=1 with the test backend running.',
);

const BILL = '/bills/94-2026-HF5162';
const REVISOR = 'https://www.revisor.mn.gov/bills/94/2026/0/HF/5162/';

const section = (page: Page) => page.locator('section.bx-root');
const explainers = (page: Page) => page.locator('.bx-item');
const videoIn = (page: Page, index: number) => explainers(page).nth(index).locator('video');
const at = (page: Page, index: number) =>
  videoIn(page, index).evaluate((node: HTMLVideoElement) => node.currentTime);
const paused = (page: Page, index: number) =>
  videoIn(page, index).evaluate((node: HTMLVideoElement) => node.paused);
const fullScreenIs = (page: Page, index: number) =>
  videoIn(page, index).evaluate((node) => document.fullscreenElement === node);

/** Presses an explainer's Play: its video fills the screen and runs. */
async function play(page: Page, index: number) {
  const button = explainers(page)
    .nth(index)
    .getByRole('button', { name: /^Play / });
  await button.scrollIntoViewIfNeeded();
  await button.click();
  await expect.poll(() => fullScreenIs(page, index)).toBe(true);
  await expect.poll(() => at(page, index)).toBeGreaterThan(0.5);
}

const leaveFullScreen = (page: Page) => page.evaluate(() => document.exitFullscreen());

for (const [name, viewport] of [
  ['phone', { width: 375, height: 812 }],
  ['tablet', { width: 768, height: 1024 }],
  ['desktop', { width: 1440, height: 900 }],
] as const) {
  test.describe(`${name} ${viewport.width}`, () => {
    test.use({ viewport });

    test('explainers never play on their own and carry their source and sponsor', async ({
      page,
    }) => {
      await page.goto(BILL);
      await expect(explainers(page)).toHaveCount(2);
      await page.waitForTimeout(3000);
      for (const index of [0, 1]) {
        expect(await videoIn(page, index).getAttribute('autoplay')).toBeNull();
        expect(await paused(page, index)).toBe(true);
        expect(await at(page, index)).toBe(0);
      }
      // The sponsor and the official bill page show once, for both videos.
      await expect(section(page).locator('.bx-sponsor')).toHaveCount(1);
      await expect(section(page).locator('.bx-sponsor')).toContainText('Sponsored by Alethical');
      await expect(section(page).locator(`a[href="${REVISOR}"]`)).toHaveCount(1);
    });

    test('leaving full screen stops an explainer, and only 1 plays at a time', async ({ page }) => {
      await page.goto(BILL);
      await play(page, 0);
      await leaveFullScreen(page);
      await expect.poll(() => paused(page, 0)).toBe(true);
      await expect(
        explainers(page)
          .nth(0)
          .getByRole('button', { name: /^Play / }),
      ).toBeFocused();
      await play(page, 1);
      expect(await paused(page, 0)).toBe(true);
      expect(await paused(page, 1)).toBe(false);
      const left = await at(page, 0);
      await page.waitForTimeout(1000);
      expect(await at(page, 0)).toBe(left);
    });

    test('captions come with the video, and the transcript opens from the keyboard', async ({
      page,
    }) => {
      await page.goto(BILL);
      const card = explainers(page).nth(0);
      await expect(card.locator('video track[kind="captions"]')).toHaveCount(1);

      const toggle = card.getByRole('button', { name: 'Transcript' });
      const panel = card.locator('.bx-panel');
      await toggle.focus();
      await expect(toggle).toBeFocused();
      await expect(toggle).toHaveAttribute('aria-expanded', 'false');
      await expect(panel).toBeHidden();
      await page.keyboard.press('Enter');
      await expect(toggle).toHaveAttribute('aria-expanded', 'true');
      await expect(panel).toBeVisible();
      await expect(panel.locator('p').first()).not.toBeEmpty();
      await page.keyboard.press('Enter');
      await expect(toggle).toHaveAttribute('aria-expanded', 'false');
      await expect(panel).toBeHidden();
    });

    test('the first play of a paid ad counts once as opened', async ({ page }) => {
      const opened: number[] = [];
      page.on('request', (request) => {
        const match = /\/placements\/(\d+)\/counts$/.exec(new URL(request.url()).pathname);
        if (match && request.method() === 'POST' && request.postDataJSON()?.kind === 'opened')
          opened.push(Number(match[1]));
      });
      await page.goto(BILL);
      const card = page.locator('.pa-paid-section .pa-card:has(video)').first();
      const number = Number(
        (await card.locator('a[href^="/placements/"]').getAttribute('href'))!.split('/').pop(),
      );
      const video = card.locator('video');
      await card.getByRole('button', { name: /^Play ad paid for by / }).click();
      await expect.poll(() => opened).toEqual([number]);
      await card.getByRole('button', { name: /^Pause / }).click();
      await card.getByRole('button', { name: /^Play ad paid for by / }).click();
      await expect.poll(() => video.evaluate((node: HTMLVideoElement) => node.paused)).toBe(false);
      await page.waitForTimeout(1500);
      expect(opened).toEqual([number]);
    });

    test("a written position's number has no record page", async ({ page }) => {
      await page.goto('/placements/1004');
      await expect(page.getByRole('heading', { name: 'Couldn’t find that page' })).toBeVisible();
      await expect(page.getByText('Paid for by')).toHaveCount(0);
    });
  });
}
