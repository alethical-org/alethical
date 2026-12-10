import { expect, test, type Page } from '@playwright/test';

// Paid ad "shown" counts, the bill page's #written-positions address, and the rule that
// a written position never links to a placement record. Runs against the policy ads
// test backend and its seeded data (scripts/policy_ads_local_test_data.py), with
// the web app started on that backend, which gives the test legislator 3 running paid
// ads on its profile. Nothing here reaches production.
test.skip(
  process.env.POLICY_ADS_E2E !== '1',
  'Set POLICY_ADS_E2E=1 with the test backend running.',
);

const BILL = '/bills/94-2026-HF5162';
const PROFILE = '/legislators/e2e-test-legislator';
const BILL_CARDS = '.pa-paid-section .pa-card';
const PROFILE_CARDS = 'section.ps-ads .pa-card';

type Count = { number: number; kind: string };
type PlacementNumber = { placement_number: number; request_type?: string };

/** Every count request the page sends, read from the real network traffic. */
function recordCounts(page: Page): Count[] {
  const counts: Count[] = [];
  page.on('request', (request) => {
    const match = /\/placements\/(\d+)\/counts$/.exec(new URL(request.url()).pathname);
    if (!match || request.method() !== 'POST') return;
    const body = request.postDataJSON() as { kind?: string } | null;
    counts.push({ number: Number(match[1]), kind: body?.kind ?? '?' });
  });
  return counts;
}

const shown = (counts: Count[], number: number) =>
  counts.filter((count) => count.number === number && count.kind === 'shown').length;

/** Scroll so `fraction` of the card shows at the bottom of the window; return what shows. */
async function showFraction(page: Page, selector: string, fraction: number) {
  return page.evaluate(
    ({ selector, fraction }) => {
      const card = document.querySelector<HTMLElement>(selector)!;
      // The app may scroll an inner container rather than the window.
      let scroller: HTMLElement | null = card.parentElement;
      while (scroller) {
        const overflow = getComputedStyle(scroller).overflowY;
        if (/(auto|scroll)/.test(overflow) && scroller.scrollHeight > scroller.clientHeight) break;
        scroller = scroller.parentElement;
      }
      const target = scroller ?? document.scrollingElement!;
      const rect = card.getBoundingClientRect();
      const wanted = window.innerHeight - fraction * rect.height;
      target.scrollBy({ top: rect.top - wanted, behavior: 'instant' });
      const after = card.getBoundingClientRect();
      const visible = Math.max(
        0,
        Math.min(after.bottom, window.innerHeight) - Math.max(after.top, 0),
      );
      return visible / after.height;
    },
    { selector, fraction },
  );
}

async function cardNumbers(page: Page, selector: string) {
  await expect(page.locator(selector).first()).toBeVisible();
  return page
    .locator(`${selector} a[href^="/placements/"]`)
    .evaluateAll((links) =>
      links.map((link) => Number(link.getAttribute('href')!.split('/').pop())),
    );
}

async function checkEachCard(page: Page, path: string, selector: string, minimum: number) {
  await page.goto(path);
  const numbers = await cardNumbers(page, selector);
  expect(numbers.length).toBeGreaterThanOrEqual(minimum);
  for (const number of numbers) {
    // Cards are found by their record link: the list order may differ between loads.
    const card = `${selector}:has(a[href="/placements/${number}"])`;
    // A fresh page view for each card: a count is once per card per page view.
    // Leave first, so the browser does not restore the last scroll position.
    await page.goto('about:blank');
    const counts = recordCounts(page);
    await page.goto(path);
    await expect(page.locator(card)).toBeAttached();
    const under = await showFraction(page, card, 0.3);
    expect(under).toBeLessThan(0.5);
    await page.waitForTimeout(1200);
    expect(shown(counts, number), `${path} card ${number} at ${under.toFixed(2)}`).toBe(0);

    const over = await showFraction(page, card, 0.7);
    expect(over).toBeGreaterThanOrEqual(0.5);
    await expect.poll(() => shown(counts, number), JSON.stringify({ over, counts })).toBe(1);

    await showFraction(page, card, 0.2);
    await page.waitForTimeout(500);
    await showFraction(page, card, 0.8);
    await page.waitForTimeout(1200);
    expect(shown(counts, number)).toBe(1);
    console.log(
      `${path} card ${number}: ${under.toFixed(2)} on screen -> 0 counts; ` +
        `${over.toFixed(2)} -> 1; under half and back -> ${shown(counts, number)}`,
    );
    page.removeAllListeners('request');
  }
}

for (const [name, viewport] of [
  ['phone', { width: 375, height: 812 }],
  ['tablet', { width: 1024, height: 900 }],
  ['desktop', { width: 1440, height: 900 }],
] as const) {
  test.describe(`${name} ${viewport.width}`, () => {
    test.use({ viewport });

    test('bill page counts each paid ad once, at half on screen', async ({ page }) => {
      await checkEachCard(page, BILL, BILL_CARDS, 2);
    });

    test('profile counts each paid ad once, at half on screen', async ({ page }) => {
      await checkEachCard(page, PROFILE, PROFILE_CARDS, 2);
    });

    test('a bill reached again in the app, after Home, counts its ads again', async ({ page }) => {
      const counts = recordCounts(page);
      await page.goto(BILL);
      const number = (await cardNumbers(page, BILL_CARDS))[0];
      const card = `${BILL_CARDS}:has(a[href="/placements/${number}"])`;
      await showFraction(page, card, 0.7);
      await expect.poll(() => shown(counts, number)).toBe(1);
      // A mark on the window survives in-app moves and is lost on a full reload.
      await page.evaluate(
        () => ((window as unknown as { e2eSameLoad: boolean }).e2eSameLoad = true),
      );
      const bandHeight = () =>
        page
          .locator('[data-policy-ads-band]:visible')
          .evaluate((band) => Math.round(band.getBoundingClientRect().height));
      const heightBefore = await bandHeight();
      await page.locator('a[href="/"]:visible').first().click();
      await page.waitForURL((url) => url.pathname === '/');
      // The return reads a fresh ad order. Hold that reply: until it arrives the page
      // must show no cards, so none from the earlier visit can be seen or counted,
      // and the band keeps its height, so nothing around it moves.
      let release!: () => void;
      const held = new Promise<void>((resolve) => (release = resolve));
      const adListUrl = '**/bills/94-2026-HF5162/policy-ads';
      await page.route(adListUrl, async (route) => {
        await held;
        await route.continue();
      });
      const readingAds = page.waitForRequest(adListUrl);
      const reply = page.waitForResponse(adListUrl);
      try {
        await page.goBack();
        await page.waitForURL((url) => url.pathname === BILL);
        await readingAds;
        await expect(
          page.locator('[data-policy-ads-band]:visible [data-paid-ad-request]'),
        ).toBeVisible();
        await expect(page.locator(BILL_CARDS)).toHaveCount(0, { timeout: 2000 });
        expect(await bandHeight(), 'the band keeps its height while the list loads').toBe(
          heightBefore,
        );
      } finally {
        release();
      }
      const { data } = (await (await reply).json()) as {
        data: { support: PlacementNumber[]; oppose: PlacementNumber[] };
      };
      const order = [...data.support, ...data.oppose]
        .filter((ad) => ad.request_type !== 'bill_written')
        .map((ad) => ad.placement_number);
      expect(await cardNumbers(page, BILL_CARDS), 'cards in the order this visit read').toEqual(
        order,
      );
      expect(await showFraction(page, card, 0.7)).toBeGreaterThanOrEqual(0.5);
      await expect.poll(() => shown(counts, number), 'counted again on the return').toBe(2);
      expect(
        await page.evaluate(() => (window as unknown as { e2eSameLoad?: boolean }).e2eSameLoad),
        'the return happened inside the app, with no reload',
      ).toBe(true);
      console.log(`${name}: placement ${number} counted on arrival and again after Home and Back`);
    });

    test('the support and oppose lists take the same full width', async ({ page }) => {
      await page.goto(BILL);
      const lists = page.locator('.pa-paid-section .pa-paid-list');
      await expect(lists).toHaveCount(2);
      const widths = await lists.evaluateAll((nodes) =>
        nodes.map((node) => ({
          list: Math.round(node.getBoundingClientRect().width),
          card: Math.round(node.firstElementChild!.getBoundingClientRect().width),
        })),
      );
      expect(widths[1].list).toBe(widths[0].list);
      expect(widths[1].card).toBe(widths[0].card);
      console.log(
        `${name}: support ${JSON.stringify(widths[0])}, oppose ${JSON.stringify(widths[1])}`,
      );
    });

    test('the editorial HF 5162 videos never send a count', async ({ page }) => {
      const counts = recordCounts(page);
      await page.goto(BILL);
      const explainers = page.locator('.bx-item');
      await expect(explainers).toHaveCount(2);
      const paid = new Set(await cardNumbers(page, BILL_CARDS));
      for (const index of [0, 1]) {
        await explainers.nth(index).scrollIntoViewIfNeeded();
        await explainers
          .nth(index)
          .getByRole('button', { name: /^Play / })
          .click();
        await page.waitForTimeout(1500);
        // Each plays full screen; leaving it brings the reader back to the page.
        await page.evaluate(() => document.fullscreenElement && document.exitFullscreen());
      }
      const strays = counts.filter((count) => !paid.has(count.number));
      expect(strays).toEqual([]);
      console.log(`${name}: editorial videos played, ${counts.length} counts, none for them`);
    });

    test('#written-positions opens at Written positions, with no record links', async ({
      page,
    }) => {
      const counts = recordCounts(page);
      await page.goto(`${BILL}#written-positions`);
      const section = page.locator('section#written-positions');
      await expect(section).toBeVisible();
      await expect(section.getByRole('heading', { name: 'Written positions' })).toBeVisible();
      // At its top, or as near as the page can scroll when the section ends the page.
      const place = () =>
        section.evaluate((node) => {
          let scroller: HTMLElement | null = node.parentElement;
          while (scroller) {
            const overflow = getComputedStyle(scroller).overflowY;
            if (/(auto|scroll)/.test(overflow) && scroller.scrollHeight > scroller.clientHeight)
              break;
            scroller = scroller.parentElement;
          }
          const target = scroller ?? document.scrollingElement!;
          const atEnd = target.scrollTop + target.clientHeight >= target.scrollHeight - 2;
          const top = node.getBoundingClientRect().top;
          return { top: Math.round(top), atEnd, scrolled: Math.round(target.scrollTop) };
        });
      await expect
        .poll(async () => {
          const { top, atEnd, scrolled } = await place();
          return scrolled > 0 && top >= 0 && (top < 120 || (atEnd && top < 450));
        })
        .toBe(true);
      const { top } = await place();
      await expect(section.locator('a[href*="/placements/"]')).toHaveCount(0);
      await expect(section).not.toContainText('Paid for by');
      await expect(section).not.toContainText('Placement record');
      const written = await section.locator('.pa-written').count();
      console.log(
        `${name}: #written-positions top ${Math.round(top)}px, ${written} items, 0 /placements/ links, ` +
          `${counts.length} count requests while there`,
      );
    });
  });
}
