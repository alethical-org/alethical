import { expect, test, type Locator, type Page } from '@playwright/test';

// A legislator's own positions, video and policy ads arrive after the official
// sections and push the bills list down. A reader who opens a bill from that list
// and goes Back must land where they were reading, within 3px, even when that
// content arrives late. Runs against the policy ads test backend and its seeded
// data; nothing is ever sent.
test.skip(
  process.env.POLICY_ADS_E2E !== '1',
  'Set POLICY_ADS_E2E=1 with the test backend running.',
);

const WITH_CONTENT = '/legislators/e2e-test-legislator';
const RETURN = 'Back to E2E test Legislator Robin Example';
const LATE_CONTENT = /\/profiles\/legislator\/[^/]+\/(own-content|policy-ads)$/;
// The seeded legislator authors no bills, so its list is filled with the test
// backend's own bill rows. SF 1832 appears nowhere else on the page: the policy ads
// shown in a fresh order each visit link HF 5162.
const AUTHORED_BILLS = /\/api\/v1\/legislators\/[^/]+\/bills(\?|$)/;
const LIST_BILL = 'a[href="/bills/94-2025-SF1832"]:visible';

async function fillAuthoredBills(page: Page) {
  await page.route(AUTHORED_BILLS, async (route) => {
    const url = new URL(route.request().url());
    const rows = await route.fetch({ url: `${url.origin}/api/v1/bills?limit=8` });
    await route.fulfill({ response: rows });
  });
}

/** Scroll the link into the reading area, the way a reader stops partway down. */
async function readingPosition(link: Locator) {
  await link.scrollIntoViewIfNeeded();
  await link.evaluate((node) => {
    let parent = node.parentElement;
    while (parent && !['auto', 'scroll'].includes(getComputedStyle(parent).overflowY))
      parent = parent.parentElement;
    const scroller = parent ?? document.scrollingElement!;
    scroller.scrollTop = Math.min(
      scroller.scrollTop + 80,
      scroller.scrollHeight - scroller.clientHeight,
    );
  });
}

/** The link's position once the page has stored this scroll for its history entry. */
async function settledPosition(page: Page, link: Locator) {
  await expect
    .poll(() =>
      link.evaluate((node) => {
        let parent = node.parentElement;
        while (parent && !['auto', 'scroll'].includes(getComputedStyle(parent).overflowY))
          parent = parent.parentElement;
        const scroller = parent ?? document.scrollingElement!;
        const entry = history.state?.__alethical;
        if (!entry) return false;
        const stored = sessionStorage.getItem(
          `alethical:scroll:${entry.sessionId}:${entry.entryId}`,
        );
        return stored !== null && Math.abs(Number(stored) - scroller.scrollTop) < 2;
      }),
    )
    .toBe(true);
  return (await link.boundingBox())!.y;
}

for (const width of [375, 768, 1440]) {
  for (const lateMs of [0, 1200]) {
    test(`${width}px: Back from a bill lands on the same bill link (content ${lateMs ? 'late' : 'on time'})`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 844 });
      await fillAuthoredBills(page);
      await page.goto(WITH_CONTENT);
      await expect(page.locator('.ps-root:visible').first()).toBeVisible();
      // A bill in the Chief-Authored Bills list, below the late positions and video.
      const billLink = page.locator(LIST_BILL).first();
      await expect(billLink).toBeVisible();
      await readingPosition(billLink);
      const before = await settledPosition(page, billLink);

      if (lateMs)
        await page.route(LATE_CONTENT, async (route) => {
          await new Promise((resolve) => setTimeout(resolve, lateMs));
          await route.continue();
        });
      await billLink.click();
      await page.getByRole('link', { name: RETURN, exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`${WITH_CONTENT}$`));
      await expect(billLink).toBeVisible();
      await expect(page.locator('.ps-root:visible').first()).toBeVisible();
      await expect
        .poll(async () => Math.abs((await billLink.boundingBox())!.y - before))
        .toBeLessThan(3);
    });
  }
}
