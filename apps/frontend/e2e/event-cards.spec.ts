import { expect, test } from '@playwright/test';
import { renderEventList } from '../src/lib/eventMarkup';

test.beforeEach(async ({ context, baseURL }) => {
  const base = new URL(baseURL!);
  if (!['localhost', '127.0.0.1'].includes(base.hostname))
    throw new Error('Event card regression checks require a loopback build');
  await context.route('**/*', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (!['GET', 'HEAD'].includes(request.method())) return route.abort();
    if (url.origin === base.origin) {
      if (/^\/(?:api|auth|_vercel)\//.test(url.pathname)) return route.abort();
      return route.continue();
    }
    if (
      url.origin === 'https://api.alethical.com' &&
      /^\/api\/v1\/comments\/articles\/[^/]+$/.test(url.pathname)
    )
      return route.fulfill({
        json: { data: { items: [], next_cursor: null } },
        headers: { 'access-control-allow-origin': '*' },
      });
    // Navigation is under review, not live media, accounts or reader comments.
    return route.abort();
  });
  await context.routeWebSocket('**/*', (socket) => socket.close());
});

for (const preview of [true, false]) {
  test(`event ${preview ? 'Media preview' : 'collection'} card has one full-card link`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.setContent(
      `<main style="padding:30px;max-width:900px">${renderEventList(Date.now(), preview)}</main>`,
    );
    const card = page.locator('.event-list > li').first();
    const link = card.getByRole('link', { name: /The Forward Debate/ });
    await expect(card.getByRole('link')).toHaveCount(1);
    await card.hover({ position: { x: 12, y: 12 } });
    await expect(card).toHaveCSS('border-top-color', 'rgba(45, 212, 126, 0.85)');
    await expect(card).toHaveCSS('transform', 'matrix(1, 0, 0, 1, 0, -3)');
    await expect(card).toHaveCSS('box-shadow', 'rgba(17, 21, 15, 0.14) 0px 22px 46px 0px');
    await page.mouse.move(0, 0);
    await page.keyboard.press('Tab');
    await expect(link).toBeFocused();
    await expect(card).toHaveCSS('outline', 'rgb(124, 92, 255) solid 2px');
    await expect(card).toHaveCSS('outline-offset', '2px');
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await card.hover({ position: { x: 12, y: 12 } });
    await expect(card).toHaveCSS('transform', 'none');
    await expect(card).toHaveCSS('border-top-color', 'rgba(45, 212, 126, 0.85)');
    // Blank card space must reach the same real anchor, including native new-tab actions.
    const box = await card.boundingBox();
    expect(
      await page.evaluate(
        ({ x, y }) => document.elementFromPoint(x, y)?.closest('a')?.getAttribute('href'),
        { x: box!.x + 12, y: box!.y + 12 },
      ),
    ).toBe('/blog/events/forward-debate-2026');
  });
}

test('separate event cards keep independent destinations and phone text fits', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 900 });
  await page.setContent(`<main style="padding:12px">${renderEventList()}</main>`);
  await page.locator('.event-list').evaluate((list) => {
    const second = list.children[0].cloneNode(true) as HTMLElement;
    second.querySelector('a')!.setAttribute('href', '/blog/events/fixture-second');
    list.append(second);
  });
  const cards = page.locator('.event-list > li');
  await expect(cards).toHaveCount(2);
  await cards.first().hover({ position: { x: 8, y: 8 } });
  await expect(cards.first()).toHaveCSS('transform', 'none');
  await expect(cards.first()).toHaveCSS('box-shadow', 'none');
  await page.keyboard.press('Tab');
  await expect(cards.first().getByRole('link')).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(cards.nth(1).getByRole('link')).toBeFocused();
  await page.locator('main').evaluate((main) => {
    main.style.fontSize = '200%';
    main.querySelectorAll('p,h2').forEach((node) => {
      (node as HTMLElement).style.fontSize = '200%';
    });
  });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.setViewportSize({ width: 1280, height: 900 });
  await cards.nth(1).hover({ position: { x: 12, y: 12 } });
  await expect(cards.first()).toHaveCSS('box-shadow', 'none');
  await expect(cards.nth(1)).toHaveCSS('border-top-color', 'rgba(45, 212, 126, 0.85)');
});

for (const width of [320, 768, 1280]) {
  test(`Media keeps publishing order and the card opens its article at ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/blog');
    const headings = page.getByRole('heading', { level: 2 });
    await expect(headings.first()).toHaveText('ARTICLES');
    expect((await headings.allTextContents()).slice(0, 4)).toEqual([
      'ARTICLES',
      'RESEARCH REPORTS',
      'DEBATES AND RECORDINGS',
      'GUIDES',
    ]);
    const card = page.locator('.event-list > li').first();
    await expect(card.locator('.event-list-meta')).toHaveText(
      'Minnesota Senate District 13 · October 15, 2026',
    );
    await expect(card).toContainText('Hosted by Alethical');
    await expect(card).toContainText('Minnesota Senate District 13');
    await expect(card.locator('.event-watch-action')).toHaveText('Watch the debate');
    await expect(card).not.toContainText(/Thursday|6–8 PM CDT|Free admission|RSVP/);
    await expect(card.getByRole('link')).toHaveCount(1);
    const photo = card.locator('img.event-preview-photo');
    await expect(photo).toBeVisible();
    const photoBox = await card.locator('.event-preview-photo-frame').boundingBox();
    const titleBox = await card.getByRole('heading', { name: 'The Forward Debate' }).boundingBox();
    expect(photoBox).not.toBeNull();
    expect(titleBox).not.toBeNull();
    if (width < 768) expect(photoBox!.y + photoBox!.height).toBeLessThanOrEqual(titleBox!.y);
    else expect(photoBox!.x).toBeGreaterThan(titleBox!.x);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    await card.hover({ position: { x: 12, y: 12 } });
    await expect(card).toHaveCSS('transform', width >= 768 ? 'matrix(1, 0, 0, 1, 0, -3)' : 'none');
    await card.click({ position: { x: 12, y: 12 } });
    await expect(page).toHaveURL(/\/blog\/events\/forward-debate-2026$/);
    await expect(
      page.getByRole('heading', { level: 1, name: 'The Forward Debate', exact: true }),
    ).toBeVisible();
    // The existing replay return is an absolute public URL. Keep premerge checks
    // on this build; the live review exercises the public round trip.
    await expect(
      page.getByRole('link', { name: 'Back to Debates and recordings', exact: true }),
    ).toHaveAttribute('href', 'https://www.alethical.com/blog/events');
    await page.goto('/blog/events');
    await expect(card.locator('.event-list-meta')).toHaveText(
      'Minnesota Senate District 13 · October 15, 2026',
    );
    await page.keyboard.press('Tab');
    await card.getByRole('link').focus();
    await expect(card).toHaveCSS('outline', 'rgb(124, 92, 255) solid 2px');
    await expect(card.getByRole('link')).toHaveCSS('outline-style', 'none');
    await page.keyboard.press('Enter');
    await expect(page).toHaveURL(/\/blog\/events\/forward-debate-2026$/);
  });
}

test('touch does not leave the desktop card lift active', async ({ browser }) => {
  const context = await browser.newContext({
    hasTouch: true,
    viewport: { width: 1024, height: 900 },
  });
  const page = await context.newPage();
  await page.setContent(renderEventList());
  const card = page.locator('.event-list > li').first();
  await card.hover({ position: { x: 12, y: 12 } });
  await expect(card).toHaveCSS('transform', 'none');
  await expect(card).toHaveCSS('box-shadow', 'none');
  await context.close();
});

for (const width of [320, 1280]) {
  test(`replay topics and hosting contact preserve context at ${width}px`, async ({
    page,
    baseURL,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    // The CTA keeps its real public destination. Redirect that one request back
    // to this built app so the premerge form never contacts the live website.
    await page.route('https://www.alethical.com/about/contact?purpose=host-debate', (route) =>
      route.fulfill({
        status: 302,
        headers: { location: `${baseURL}/about/contact?purpose=host-debate` },
      }),
    );
    await page.goto('/blog/events/forward-debate-2026');
    await expect(page.locator('#transcript')).toHaveText('Edited transcript');
    await expect(page.locator('.replay-turn')).toHaveCount(88);
    await expect(page.locator('.replay-turn').first()).not.toContainText(
      'We run an intelligence inside our political data',
    );
    const player = await page.locator('#replay-player').boundingBox();
    const youtubeRow = await page.locator('.replay-youtube-row').boundingBox();
    expect(youtubeRow!.y - (player!.y + player!.height)).toBeCloseTo(16, 1);
    await expect(page.locator('.replay-invitation + section #materials')).toHaveText(
      'Debate materials',
    );
    await expect(page.locator('section[aria-labelledby="materials"] + nav #topics')).toHaveText(
      'Topics',
    );
    await expect(page.locator('#materials')).toHaveCount(1);
    await expect(page.locator('[data-replay-youtube]')).toBeVisible();
    const topics = page.locator('.replay-topics');
    await expect(topics).toHaveAttribute('role', 'list');
    await expect(topics).toHaveCSS('list-style-type', 'none');
    await expect(topics.getByRole('link')).toHaveCount(28);
    const firstTopic = topics.getByRole('link').first();
    await expect(firstTopic).toHaveCSS('min-height', '44px');
    await firstTopic.focus();
    await page.keyboard.press('Enter');
    await expect(page).toHaveURL(/\?t=0#watch$/);
    const contact = page.getByRole('link', { name: 'Contact Alethical', exact: true });
    await expect(contact).toHaveAttribute(
      'href',
      'https://www.alethical.com/about/contact?purpose=host-debate',
    );
    await contact.click();
    await expect(page.locator('[name="subject"]')).toHaveValue('Host a debate');
    await expect(page.locator('[name="message"]')).toHaveValue(
      'I’d like Alethical to host a debate in my community.\n\nCommunity:\n',
    );
    await expect(page.locator('[name="email"]')).toHaveValue('');
    await page.locator('[name="subject"]').fill('My debate request');
    await page.locator('[name="message"]').fill('My community request');
    if (width < 768) await page.getByRole('button', { name: 'Open menu' }).click();
    else await page.getByRole('button', { name: 'More', exact: true }).first().click();
    await page.getByRole('link', { name: 'Research & reports', exact: true }).first().click();
    await expect(page).toHaveURL(/\/blog$/);
    await page.goBack();
    await expect(page.locator('[name="subject"]')).toHaveValue('My debate request');
    await expect(page.locator('[name="message"]')).toHaveValue('My community request');
  });
}
