import { expect, test, type Locator, type Page } from '@playwright/test';

// A legislator's own positions, video and policy ads load after the rest of the
// profile and go in above the bills list. Whatever the reader is already looking at
// must stay where it is when they arrive: on a first visit, when they scroll before
// a Back return applies, and in browsers without CSS scroll anchoring (Safari),
// which the "without browser scroll anchoring" runs stand in for. Runs against the
// policy ads test backend and its seeded data; nothing is ever sent.
test.skip(
  process.env.POLICY_ADS_E2E !== '1',
  'Set POLICY_ADS_E2E=1 with the test backend running.',
);

const WITH_CONTENT = '/legislators/e2e-test-legislator';
const WITHOUT_CONTENT = '/legislators/rep-esther-agbaje';
const RETURN = 'Back to E2E test Legislator Robin Example';
const LATE_CONTENT = /\/profiles\/legislator\/[^/]+\/(own-content|policy-ads)$/;
const OWN_CONTENT = /\/profiles\/legislator\/[^/]+\/own-content$/;
// The seeded legislator authors no bills, so its list is filled with the test
// backend's own bill rows. SF 1832 appears nowhere else on the page.
const AUTHORED_BILLS = /\/api\/v1\/legislators\/[^/]+\/bills(\?|$)/;
const LIST_BILL = 'a[href="/bills/94-2025-SF1832"]:visible';
const WIDTHS = [375, 768, 1440];
/** When the late sections answer, counted from the start of the visit. */
const SECTIONS_AT_MS = 3000;

async function fillAuthoredBills(page: Page) {
  await page.route(AUTHORED_BILLS, async (route) => {
    const url = new URL(route.request().url());
    const rows = await route.fetch({ url: `${url.origin}/api/v1/bills?limit=8` });
    await route.fulfill({ response: rows });
  });
}

/** Hold the matching reads until `at` (a Date.now() value). */
async function answerAt(page: Page, pattern: RegExp, at: () => number) {
  await page.route(pattern, async (route) => {
    const wait = at() - Date.now();
    if (wait > 0) await new Promise((resolve) => setTimeout(resolve, wait));
    await route.continue();
  });
}

async function withoutBrowserAnchoring(page: Page) {
  await page.addInitScript(() => {
    const style = () => {
      const tag = document.createElement('style');
      tag.textContent = '* { overflow-anchor: none !important; }';
      document.head.append(tag);
    };
    if (document.head) style();
    else document.addEventListener('DOMContentLoaded', style);
  });
}

/** Fails when the reader's element moved 3px or more; the distance is kept in the report. */
function expectStill(now: number, before: number) {
  const moved = Math.abs(now - before);
  test.info().annotations.push({ type: 'moved px', description: moved.toFixed(1) });
  expect(moved).toBeLessThan(3);
}

async function top(locator: Locator) {
  return (await locator.boundingBox())!.y;
}

/** Wait until the late sections are drawn, the 2s restore cap has passed and layout has settled. */
async function sectionsArrived(page: Page) {
  await expect(page.locator('.ps-root:visible').first()).toBeVisible();
  await expect(page.locator('#policy-ads:visible').first()).toBeVisible();
  await page.waitForTimeout(600);
}

for (const anchoring of ['with', 'without'] as const) {
  for (const width of WIDTHS) {
    for (const scrollAt of [200, 600, 1000, 2500]) {
      test(`${width}px, ${anchoring} browser scroll anchoring: a first visit keeps the bill the reader scrolled to at ${scrollAt}ms`, async ({
        page,
      }) => {
        await page.setViewportSize({ width, height: 844 });
        if (anchoring === 'without') await withoutBrowserAnchoring(page);
        await fillAuthoredBills(page);
        let start = Date.now();
        await answerAt(page, LATE_CONTENT, () => start + SECTIONS_AT_MS);
        start = Date.now();
        await page.goto(WITH_CONTENT, { waitUntil: 'commit' });
        await page.waitForTimeout(Math.max(0, start + scrollAt - Date.now()));
        const bill = page.locator(LIST_BILL).first();
        await expect(bill).toBeVisible();
        await bill.evaluate((node) => node.scrollIntoView({ block: 'center' }));
        await expect(page.locator('.ps-root:visible')).toHaveCount(0);
        const before = await top(bill);
        await sectionsArrived(page);
        expectStill(await top(bill), before);
      });
    }
  }
}

for (const width of WIDTHS) {
  test(`${width}px: a reader who scrolls before a Back return applies keeps their place`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 844 });
    await fillAuthoredBills(page);
    await page.goto(WITH_CONTENT);
    await expect(page.locator('.ps-root:visible').first()).toBeVisible();
    const bill = page.locator(LIST_BILL).first();
    await bill.evaluate((node) => node.scrollIntoView({ block: 'center' }));
    await page.waitForTimeout(400);

    let back = Date.now();
    await answerAt(page, LATE_CONTENT, () => back + 1500);
    await bill.click();
    const returnLink = page.getByRole('link', { name: RETURN, exact: true });
    await expect(returnLink).toBeVisible();
    back = Date.now();
    await returnLink.click();
    const heading = page.locator('h1:visible').first();
    await expect(heading).toBeVisible();
    // The reader scrolls down a little with the mouse wheel before the return applies.
    await page.mouse.move(width / 2, 600);
    await page.mouse.wheel(0, 120);
    await page.waitForTimeout(300);
    await expect(page.locator('.ps-root:visible')).toHaveCount(0);
    const before = await top(heading);
    await sectionsArrived(page);
    await page.waitForTimeout(Math.max(0, back + 2600 - Date.now()));
    expectStill(await top(heading), before);
  });

  test(`${width}px: an untouched first load keeps the top of the page still`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await withoutBrowserAnchoring(page);
    await fillAuthoredBills(page);
    const start = Date.now();
    await answerAt(page, LATE_CONTENT, () => start + SECTIONS_AT_MS);
    await page.goto(WITH_CONTENT, { waitUntil: 'commit' });
    const heading = page.locator('h1:visible').first();
    await expect(page.locator(LIST_BILL).first()).toBeAttached();
    const before = await top(heading);
    await sectionsArrived(page);
    expectStill(await top(heading), before);
    expect(await top(page.locator(LIST_BILL).first())).toBeGreaterThan(844);
  });

  test(`${width}px: a visit to the policy ads link keeps the top of the page still`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 844 });
    await withoutBrowserAnchoring(page);
    await fillAuthoredBills(page);
    const start = Date.now();
    await answerAt(page, OWN_CONTENT, () => start + SECTIONS_AT_MS);
    await page.goto(`${WITH_CONTENT}#policy-ads`, { waitUntil: 'commit' });
    await expect(page.locator('#policy-ads:visible').first()).toBeAttached();
    const heading = page.locator('h1:visible').first();
    const ads = page.locator('#policy-ads:visible').first();
    const [headingBefore, adsBefore] = [await top(heading), await top(ads)];
    await sectionsArrived(page);
    expectStill(await top(heading), headingBefore);
    // Profile links with a fragment open at the top of the page, so the heading starts
    // below the first screen and is not something the reader was looking at.
    expect(adsBefore).toBeGreaterThan(844);
  });

  test(`${width}px: a profile with no positions, video or ads stays still`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await withoutBrowserAnchoring(page);
    const start = Date.now();
    await answerAt(page, LATE_CONTENT, () => start + SECTIONS_AT_MS);
    await page.goto(WITHOUT_CONTENT, { waitUntil: 'commit' });
    const heading = page.getByRole('heading', { level: 1, name: /Agbaje/ }).first();
    await expect(heading).toBeVisible();
    await page.waitForTimeout(500);
    const before = await top(heading);
    await page.waitForTimeout(Math.max(0, start + SECTIONS_AT_MS + 800 - Date.now()));
    await expect(page.locator('.ps-root')).toHaveCount(0);
    expectStill(await top(heading), before);
  });
}
