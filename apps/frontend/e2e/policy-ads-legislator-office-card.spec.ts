import { expect, test, type Page } from '@playwright/test';

// The legislator profile's office card, as drawn: 1 light card headed "Are you {Name}
// or on the office staff?" with Request to claim or update, then a divider and Request
// a paid ad. It comes right after Positions and video, or after the official facts when
// the profile has neither. The roadmap keeps Why the votes? and adds Claimed profiles
// with no button. Also pins which top bars show the account initial on a phone. Runs
// against the policy ads test backend and its seeded data; nothing is ever sent.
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
const BODY =
  'Send positions or a video for this profile, or an update to what’s posted. Write from the office’s official legislative email address. We confirm it with you, then post your own words.';
const AD_LINE =
  'For any sponsor, including this legislator’s campaign. Ads are reviewed and show who paid.';

const card = (page: Page) => page.locator('[data-legislator-claim]:visible');
const visibleHeading = (page: Page, name: string) =>
  page.getByRole('heading', { name, exact: true }).locator('visible=true').first();
const topOf = (page: Page, selector: string) =>
  page
    .locator(selector)
    .first()
    .evaluate((node) => node.getBoundingClientRect().top);

/** The card's drawn treatment per layout band: tint, hairline, 16px corners, 2 actions. */
async function drawn(page: Page, width: number) {
  const facts = await card(page).evaluate((node) => {
    const css = getComputedStyle(node);
    return {
      background: css.backgroundColor,
      border: `${css.borderTopWidth} ${css.borderTopColor}`,
      radius: css.borderTopLeftRadius,
      padding: css.padding,
      cursor: css.cursor,
      actions: [...node.querySelectorAll('a, button, [role="button"], [tabindex]')].map((el) =>
        el.textContent?.trim(),
      ),
      buttonHeight: node.querySelector('.rq-button')!.getBoundingClientRect().height,
    };
  });
  expect(facts.background).toBe('rgb(238, 246, 241)');
  expect(facts.border).toBe('1px rgb(213, 233, 220)');
  expect(facts.radius).toBe('16px');
  expect(facts.padding).toBe(width < 768 ? '22px 20px' : width < 1100 ? '28px 30px' : '32px 34px');
  expect(facts.cursor).toBe('auto');
  expect(facts.actions).toEqual(['Request to claim or update', 'Request a paid ad']);
  expect(facts.buttonHeight).toBeGreaterThanOrEqual(48);
}

/** Tab from the top of the page until the claim button has focus; its ring must show. */
async function tabToButton(page: Page) {
  await page.locator('body').click({ position: { x: 1, y: 1 } });
  for (let step = 0; step < 250; step += 1) {
    await page.keyboard.press('Tab');
    const ring = await page.evaluate(() => {
      const el = document.activeElement;
      if (!el?.matches('[data-legislator-claim] .rq-button')) return null;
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

    test('with positions and video, the card comes right after them', async ({ page }) => {
      await page.goto(WITH_CONTENT);
      await expect(card(page)).toHaveCount(1);
      await expect(card(page).locator('h2')).toHaveText(/^Are you .+ or on the office staff\?$/);
      await expect(card(page)).toContainText(BODY);
      await expect(card(page)).toContainText(AD_LINE);
      await page.locator('#own-video').first().waitFor();
      const cardTop = await topOf(page, '[data-legislator-claim]:visible');
      const contentBottom = await page
        .locator('.ps-root:visible')
        .last()
        .evaluate((node) => node.getBoundingClientRect().bottom);
      expect(cardTop).toBeGreaterThan(contentBottom);
      const billsTop = await visibleHeading(page, 'Chief-Authored Bills').evaluate(
        (node) => node.getBoundingClientRect().top,
      );
      expect(billsTop).toBeGreaterThan(cardTop);
      await drawn(page, viewport.width);
    });

    test('with neither, the card comes after the official facts', async ({ page }) => {
      await page.goto(NEITHER);
      await expect(card(page)).toHaveCount(1);
      await expect(card(page).locator('h2')).toHaveText(
        'Are you Rep. Esther Agbaje or on the office staff?',
      );
      await expect(page.locator('.ps-root:visible')).toHaveCount(0);
      const cardTop = await topOf(page, '[data-legislator-claim]:visible');
      // After Committees on a computer; after Contact on a tablet or phone.
      const after = viewport.width >= 1100 ? 'Committees' : 'Contact';
      const factTop = await visibleHeading(page, after).evaluate(
        (node) => node.getBoundingClientRect().top,
      );
      expect(cardTop).toBeGreaterThan(factTop);
      await drawn(page, viewport.width);
    });

    test('the roadmap keeps Why the votes? and adds Claimed profiles with no button', async ({
      page,
    }) => {
      await page.goto(WITH_CONTENT);
      await expect(page.getByRole('heading', { name: 'Claim this profile' })).toHaveCount(0);
      const why = visibleHeading(page, 'Why the votes?');
      const claimed = visibleHeading(page, 'Claimed profiles');
      await expect(claimed).toBeVisible();
      const [whyTop, claimedTop] = await Promise.all(
        [why, claimed].map((node) => node.evaluate((el) => el.getBoundingClientRect().top)),
      );
      // Beside it on a wide screen, below it on a narrow one: never before it.
      expect(claimedTop).toBeGreaterThanOrEqual(whyTop);
      const claimedCard = claimed.locator('xpath=..');
      await expect(claimedCard).toContainText('Claiming links you to this existing record');
      await expect(claimedCard.locator('a, button, [role="button"]')).toHaveCount(0);
    });

    test('the claim button takes keyboard focus with a ring and opens the filled-in form', async ({
      page,
    }) => {
      const sent: string[] = [];
      page.on('request', (request) => {
        if (request.method() === 'POST' && /\/contact/.test(new URL(request.url()).pathname))
          sent.push(request.url());
      });
      await page.goto(WITH_CONTENT);
      await expect(card(page)).toHaveCount(1);
      await expect(card(page).getByRole('link', { name: /Request a paid ad/ })).toHaveAttribute(
        'href',
        '/about/contact?purpose=profile-ad&legislator=e2e-test-legislator',
      );
      const ring = await tabToButton(page);
      expect(ring).toEqual({ visible: true, outline: 'solid 2px' });
      await page.keyboard.press('Enter');
      await page.waitForURL((url) => url.pathname === '/about/contact');
      const subject = page.locator('[aria-labelledby="subject-label"]:visible');
      await expect(subject).toHaveValue(/^Claim or update .+’s profile$/);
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
