import { expect, test, type Page } from '@playwright/test';

// Where a legislator profile's Contact us box sits, as drawn (Alethical.com v72, LIVE
// Legislator profile): its own box right after Positions and video, or after the
// official facts when the profile has neither, and never inside the roadmap's Claim
// card. Also pins which top bars show the account initial on a phone. Runs against
// the policy ads test backend and its seeded data; nothing is ever sent.
test.skip(
  process.env.POLICY_ADS_E2E !== '1',
  'Set POLICY_ADS_E2E=1 with the test backend running.',
);

const WITH_CONTENT = '/legislators/e2e-test-legislator';
// A seeded legislator with no positions and no video of their own.
const NEITHER = '/legislators/rep-esther-agbaje';
const MANAGE =
  '/candidates/08139aecd02d09130eccdd2b37aac1c08e2ad4a57a66e9bb6e12732a19952e9d/manage';
const BILL = '/bills/94-2026-HF5162';
const LINE =
  'To add your positions or a video to this profile, contact us from your official legislative email address. We confirm it with you and post your own words.';

const box = (page: Page) => page.locator('.pc-box:visible');
const top = (page: Page, selector: string) =>
  page
    .locator(selector)
    .first()
    .evaluate((node) => node.getBoundingClientRect().top + window.scrollY);
const bottom = (page: Page, selector: string) =>
  page
    .locator(selector)
    .first()
    .evaluate((node) => node.getBoundingClientRect().bottom + window.scrollY);

/** The drawn 28px from the box to the Chief-Authored Bills block below it. */
async function gapBelow(page: Page) {
  return box(page).evaluate((node) => {
    const heading = [...document.querySelectorAll('[role="heading"], h2')].find(
      (el) =>
        el.textContent?.trim() === 'Chief-Authored Bills' && el.getBoundingClientRect().width > 0,
    )!;
    // The heading's own row, which on a computer also holds the session filter.
    const blockTop = Math.min(
      heading.getBoundingClientRect().top,
      heading.parentElement!.getBoundingClientRect().top,
    );
    return Math.round(blockTop - node.getBoundingClientRect().bottom);
  });
}

/** The box's drawn treatment: white, hairline border, 14px corners, text and link. */
async function drawn(page: Page, phone: boolean) {
  const facts = await box(page).evaluate((node) => {
    const css = getComputedStyle(node);
    const line = getComputedStyle(node.querySelector('.pc-line')!);
    const link = node.querySelector('a')!;
    return {
      background: css.backgroundColor,
      border: `${css.borderTopWidth} ${css.borderTopColor}`,
      radius: css.borderTopLeftRadius,
      padding: css.padding,
      width: node.getBoundingClientRect().width,
      cursor: css.cursor,
      text: `${line.fontSize} ${line.color}`,
      linkSize: getComputedStyle(link).fontSize,
      linkHeight: link.getBoundingClientRect().height,
      actions: node.querySelectorAll('a, button, [role="button"], [tabindex]').length,
    };
  });
  expect(facts.background).toBe('rgb(255, 255, 255)');
  expect(facts.border).toBe('1px rgba(17, 21, 15, 0.14)');
  expect(facts.radius).toBe('14px');
  expect(facts.padding).toBe(phone ? '16px 17px 8px' : '18px 22px 10px');
  expect(facts.width).toBeLessThanOrEqual(720);
  expect(facts.cursor).toBe('auto');
  expect(facts.text).toBe(`${phone ? 16 : 17}px rgb(44, 50, 44)`);
  expect(facts.linkSize).toBe(`${phone ? 16 : 17}px`);
  expect(facts.linkHeight).toBeGreaterThanOrEqual(44);
  expect(facts.actions).toBe(1);
}

/** Tab from the top of the page until the box's link has focus; its ring must show. */
async function tabToLink(page: Page) {
  await page.locator('body').click({ position: { x: 1, y: 1 } });
  for (let step = 0; step < 250; step += 1) {
    await page.keyboard.press('Tab');
    const ring = await page.evaluate(() => {
      const el = document.activeElement;
      if (!el?.closest('.pc-box')) return null;
      const css = getComputedStyle(el);
      return {
        visible: el.matches(':focus-visible'),
        outline: `${css.outlineStyle} ${css.outlineWidth}`,
      };
    });
    if (ring) return ring;
  }
  return null;
}

for (const [name, viewport] of [
  ['phone', { width: 375, height: 812 }],
  ['tablet', { width: 768, height: 1024 }],
  ['desktop', { width: 1440, height: 900 }],
] as const) {
  test.describe(`${name} ${viewport.width}`, () => {
    test.use({ viewport });
    const phone = viewport.width < 768;

    test('with positions and video, the box comes right after them', async ({ page }) => {
      await page.goto(WITH_CONTENT);
      await expect(box(page)).toHaveCount(1);
      await expect(box(page).locator('.pc-line')).toHaveText(LINE);
      await page.locator('#own-video').first().waitFor();
      const gap = (await top(page, '.pc-box:visible')) - (await bottom(page, '.ps-root:visible'));
      expect(Math.round(gap)).toBe(28);
      expect(await gapBelow(page)).toBe(28);
      await drawn(page, phone);
    });

    test('with neither, the box comes after the official facts', async ({ page }) => {
      await page.goto(NEITHER);
      await expect(box(page)).toHaveCount(1);
      await expect(page.locator('.ps-root:visible')).toHaveCount(0);
      expect(await gapBelow(page)).toBe(28);
      await drawn(page, phone);
    });

    test('Claim this profile keeps its own words and no contact sentence', async ({ page }) => {
      await page.goto(WITH_CONTENT);
      await expect(box(page)).toHaveCount(1);
      const claim = page
        .getByRole('heading', { name: 'Claim this profile', exact: true })
        .locator('xpath=..');
      await expect(claim).toContainText('Claiming links you to this existing record');
      await expect(claim).not.toContainText('To add your positions or a video');
      await expect(page.locator('.pc-line')).toHaveCount(1);
    });

    test('the link takes keyboard focus with a ring and opens the filled-in form', async ({
      page,
    }) => {
      const sent: string[] = [];
      page.on('request', (request) => {
        if (request.method() === 'POST' && /\/contact/.test(new URL(request.url()).pathname))
          sent.push(request.url());
      });
      await page.goto(WITH_CONTENT);
      await expect(box(page)).toHaveCount(1);
      const ring = await tabToLink(page);
      expect(ring).toEqual({ visible: true, outline: 'solid 2px' });
      await page.keyboard.press('Enter');
      await page.waitForURL((url) => url.pathname === '/about/contact');
      const subject = page.locator('[aria-labelledby="subject-label"]:visible');
      await expect(subject).toHaveValue(
        'Positions or video for E2E test Legislator Robin Example’s profile',
      );
      expect(sent).toEqual([]);
    });
  });
}

test.describe('phone top bar 375', () => {
  test.use({ viewport: { width: 375, height: 812 } });
  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => {
      const session = JSON.stringify({
        access_token: 'e2e-candidate-owner',
        refresh_token: 'local-refresh',
        token_type: 'bearer',
        expires_at: Math.floor(Date.now() / 1000) + 3600,
        user: {
          id: '00000000-0000-4000-8000-0000000000c1',
          aud: 'authenticated',
          role: 'authenticated',
          email: 'e2e-candidate-owner@example.test',
          email_confirmed_at: '2026-01-01T00:00:00Z',
          app_metadata: { provider: 'email', providers: ['email'] },
          user_metadata: {},
          created_at: '2026-01-01T00:00:00Z',
        },
      });
      localStorage.setItem('sb-localhost-auth-token', session);
      localStorage.setItem('sb-127-auth-token', session);
    });
  });

  test('the candidate manage page shows the account initial beside the menu', async ({ page }) => {
    await page.goto(MANAGE);
    await expect(page.getByRole('heading', { name: 'Manage this profile' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Account menu' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Open menu' })).toBeVisible();
  });

  for (const path of [BILL, WITH_CONTENT]) {
    test(`${path} keeps the menu only`, async ({ page }) => {
      await page.goto(path);
      await expect(page.getByRole('button', { name: 'Open menu' })).toBeVisible();
      await page.waitForTimeout(1500);
      await expect(page.getByRole('button', { name: 'Account menu' })).toHaveCount(0);
    });
  }
});
