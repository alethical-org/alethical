import { expect, test, type Page } from '@playwright/test';

// Addresses that name a section of the bill page's policy ads band, such as
// Alethical.AI's "View on Alethical.com" link to /bills/{bill_id}#written-positions.
// Runs against the policy ads test backend and its seeded data
// (scripts/policy_ads_local_test_data.py), reading only. Every check is a
// fresh page load in a real browser.
test.skip(
  process.env.POLICY_ADS_E2E !== '1',
  'Set POLICY_ADS_E2E=1 with the test backend running.',
);

const BILL = '/bills/94-2026-HF5162';
const SECTIONS = [
  { id: 'written-positions', heading: 'Written positions' },
  { id: 'ads-support', heading: 'Ads that support this bill' },
  { id: 'ads-oppose', heading: 'Ads that oppose this bill' },
] as const;

type Place = {
  top: number;
  barBottom: number;
  atEnd: boolean;
  scrollTop: number;
  headingHit: boolean;
};

/** Where the section sits, measured against the bars pinned to the top of the window. */
async function place(page: Page, id: string): Promise<Place> {
  return page.evaluate((id) => {
    const node = document.getElementById(id)!;
    let scroller: HTMLElement | null = node.parentElement;
    while (scroller) {
      const { overflowY } = getComputedStyle(scroller);
      if (/(auto|scroll)/.test(overflowY) && scroller.scrollHeight > scroller.clientHeight) break;
      scroller = scroller.parentElement;
    }
    const target = scroller ?? (document.scrollingElement as HTMLElement);
    let barBottom = 0;
    document.querySelectorAll<HTMLElement>('body *').forEach((element) => {
      if (element.contains(node)) return;
      const { position, visibility } = getComputedStyle(element);
      if ((position !== 'sticky' && position !== 'fixed') || visibility === 'hidden') return;
      const rect = element.getBoundingClientRect();
      if (rect.height > 0 && rect.top <= 1 && rect.width >= window.innerWidth / 2) {
        barBottom = Math.max(barBottom, rect.bottom);
      }
    });
    const heading = node.matches('h2') ? node : node.querySelector('h2')!;
    const box = heading.getBoundingClientRect();
    const hit = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
    return {
      top: Math.round(node.getBoundingClientRect().top),
      barBottom: Math.round(barBottom),
      atEnd: target.scrollTop + target.clientHeight >= target.scrollHeight - 2,
      scrollTop: Math.round(target.scrollTop),
      headingHit: Boolean(hit && heading.contains(hit)),
    };
  }, id);
}

/** The page's own scroller: React Native Web scrolls a container, not the window. */
async function pageScrollTop(page: Page) {
  return page.evaluate(() => {
    const scrollers = [...document.querySelectorAll<HTMLElement>('body *')].filter((element) => {
      const { overflowY } = getComputedStyle(element);
      return /(auto|scroll)/.test(overflowY) && element.scrollHeight > element.clientHeight + 1;
    });
    scrollers.sort((a, b) => b.scrollHeight - a.scrollHeight);
    return Math.round(scrollers[0]?.scrollTop ?? window.scrollY);
  });
}

async function landed(page: Page, id: string) {
  await expect(page.locator(`#${id}`)).toBeVisible();
  // Settled: the same place on 2 readings a moment apart.
  let last = '';
  await expect
    .poll(async () => {
      const now = JSON.stringify(await place(page, id));
      const same = now === last;
      last = now;
      return same;
    })
    .toBe(true);
  return place(page, id);
}

for (const [name, viewport] of [
  ['phone', { width: 390, height: 844 }],
  ['tablet', { width: 820, height: 1180 }],
  ['desktop', { width: 1280, height: 800 }],
] as const) {
  test.describe(`${name} ${viewport.width}`, () => {
    test.use({ viewport });

    for (const section of SECTIONS) {
      for (const query of ['', '?tab=summary']) {
        const address = `${BILL}${query}#${section.id}`;
        test(`lands at ${address}`, async ({ page }) => {
          await page.goto(address);
          const at = await landed(page, section.id);
          const offset = at.top - at.barBottom;
          // At its place under the top bars, or as high as the page can scroll.
          expect(offset >= 0 && (offset <= 8 || at.atEnd), JSON.stringify(at)).toBe(true);
          expect(at.headingHit, 'heading is visible at its centre').toBe(true);
          await expect(
            page.getByRole('heading', { name: section.heading, exact: true }),
          ).toBeInViewport();
          console.log(
            `${name} ${address}: section top ${at.top}px, bars end ${at.barBottom}px` +
              (offset > 8 ? `, page at its end (scrolled ${at.scrollTop}px)` : ''),
          );
        });
      }
    }

    test('an address with no # stays at the top', async ({ page }) => {
      await page.goto(BILL);
      await expect(page.locator('#written-positions')).toBeAttached();
      await page.waitForTimeout(1500);
      expect(await pageScrollTop(page)).toBe(0);
      console.log(`${name} ${BILL}: scrolled 0px`);
    });

    test('Back returns to the page and place the link was followed from', async ({
      page,
      baseURL,
    }) => {
      const earlier = 'http://admin.alethical-ai.test/requests/1';
      await page.route(earlier, (route) =>
        route.fulfill({
          contentType: 'text/html',
          body: `<!doctype html><title>Earlier page</title><div style="height:2000px"></div>
            <a id="out" href="${baseURL}${BILL}?tab=summary#written-positions">View on Alethical.com</a>
            <div style="height:2000px"></div>`,
        }),
      );
      await page.goto(earlier);
      await page.evaluate(() => window.scrollTo(0, 1700));
      await page.click('#out');
      await landed(page, 'written-positions');
      await page.goBack();
      await expect(page).toHaveURL(earlier);
      await expect.poll(() => page.evaluate(() => Math.round(window.scrollY))).toBe(1700);
      console.log(`${name}: Back returned to ${earlier} at 1700px`);
    });

    test('a reader scrolling during loading keeps their place', async ({ page }) => {
      // Hold the ads back until the reader has scrolled, so the band does not exist yet.
      let release!: () => void;
      const held = new Promise<void>((resolve) => (release = resolve));
      let asked = false;
      await page.route(/\/bills\/94-2026-HF5162\/policy-ads/, async (route) => {
        asked = true;
        await held;
        await route.continue();
      });
      await page.goto(`${BILL}?tab=summary#written-positions`);
      await expect.poll(() => asked).toBe(true);
      await expect(page.getByText('Ads that support this bill')).toHaveCount(0);
      await page.mouse.move(viewport.width / 2, viewport.height / 2);
      await page.mouse.wheel(0, 300);
      await expect.poll(() => pageScrollTop(page)).toBeGreaterThan(0);
      const before = await pageScrollTop(page);
      release();
      await expect(page.locator('#written-positions')).toBeAttached({ timeout: 15000 });
      await page.waitForTimeout(1500);
      const after = await pageScrollTop(page);
      expect(after).toBe(before);
      const at = await place(page, 'written-positions');
      expect(at.top).toBeGreaterThan(viewport.height);
      console.log(
        `${name}: reader scrolled to ${before}px before the ads arrived; ${after}px after; ` +
          `Written positions stayed ${at.top}px down`,
      );
    });
  });
}
