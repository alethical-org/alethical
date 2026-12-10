import { expect, test, type Page } from '@playwright/test';

// The profile Contact us and Report this links open the contact form with editable words
// read from the profile's own records. Runs against the policy ads test backend and its
// seeded data (scripts/policy_ads_local_test_data.py), plus a second position under the
// same issue on each profile, added to that test copy. Nothing is ever sent: the check
// fails if the form posts.
test.skip(
  process.env.POLICY_ADS_E2E !== '1',
  'Set POLICY_ADS_E2E=1 with the test backend running.',
);

const LEGISLATOR = '/legislators/e2e-test-legislator';
const CANDIDATE = '/candidates/08139aecd02d09130eccdd2b37aac1c08e2ad4a57a66e9bb6e12732a19952e9d';
const ISSUE = 'E2E test Consumer credit';

const subject = (page: Page) => page.locator('[aria-labelledby="subject-label"]:visible');
const message = (page: Page) => page.locator('[aria-labelledby="message-label"]:visible');

/** Fails the test if anything is sent from the contact form. */
function forbidSending(page: Page) {
  const sent: string[] = [];
  page.on('request', (request) => {
    if (request.method() === 'POST' && /\/contact/.test(new URL(request.url()).pathname))
      sent.push(request.url());
  });
  return sent;
}

/** The positions under 1 issue, each with its words and its own Report this. */
async function positionsUnder(page: Page, issue: string) {
  const group = page.locator('.ps-group', { has: page.locator('h3', { hasText: issue }) });
  await group.first().waitFor();
  const items = group.locator('.ps-item');
  const count = await items.count();
  const found: Array<{ body: string; href: string }> = [];
  for (let index = 0; index < count; index += 1) {
    const item = items.nth(index);
    found.push({
      body: (await item.locator('.ps-body').textContent())!.trim(),
      href: (await item.locator('a.ps-report').getAttribute('href'))!,
    });
  }
  return found;
}

for (const [name, viewport] of [
  ['phone', { width: 375, height: 812 }],
  ['tablet', { width: 768, height: 1024 }],
  ['desktop', { width: 1440, height: 900 }],
] as const) {
  test.describe(`${name} ${viewport.width}`, () => {
    test.use({ viewport });

    for (const [kind, path] of [
      ['legislator', LEGISLATOR],
      ['candidate', CANDIDATE],
    ] as const) {
      test(`each Report this on a ${kind} profile names its own position`, async ({ page }) => {
        const sent = forbidSending(page);
        await page.goto(path);
        const positions = await positionsUnder(page, ISSUE);
        expect(positions.length, '2 positions under 1 issue').toBe(2);
        const heading = (await page.locator('h1:visible').first().textContent())!.trim();
        const reports: string[] = [];
        for (const position of positions) {
          // Only the purpose and public ids travel in the address.
          expect(position.href).toMatch(
            new RegExp(
              `^/about/contact\\?purpose=report-position&${kind}=[A-Za-z0-9-]+&position=[A-Za-z0-9-]+$`,
            ),
          );
          await page.goto(path);
          await page.locator(`a.ps-report[href="${position.href}"]`).click();
          await page.waitForURL((url) => url.pathname === '/about/contact');
          await expect(subject(page)).toHaveValue(/^Report a position on .+’s profile$/);
          const words = await message(page).inputValue();
          const opening = position.body.slice(0, 30);
          expect(words).toContain(`“${opening}`);
          expect(words).toContain(`under ${ISSUE}, published `);
          expect(words).toContain(`https://alethical.com${path}`);
          expect(words.endsWith('What’s wrong: ')).toBe(true);
          expect(await subject(page).inputValue()).toContain(heading.replace(/^Rep\. /, ''));
          reports.push(words);
        }
        expect(reports[0]).not.toBe(reports[1]);
        expect(sent).toEqual([]);
        console.log(`${name} ${kind}: 2 reports, each quoting its own position`);
      });
    }

    test('the legislator Contact us names the profile; the footer link stays blank', async ({
      page,
    }) => {
      const sent = forbidSending(page);
      await page.goto(LEGISLATOR);
      const link = page.locator('a.pc-link');
      await expect(link).toHaveAttribute(
        'href',
        '/about/contact?purpose=legislator-profile&legislator=e2e-test-legislator',
      );
      await link.click();
      await page.waitForURL((url) => url.pathname === '/about/contact');
      await expect(subject(page)).toHaveValue(/^Positions or video for .+’s profile$/);
      await expect(message(page)).toHaveValue(
        /^I’d like to add positions or a video to .+’s profile: https:\/\/alethical\.com\/legislators\/e2e-test-legislator\. I’m writing from the official legislative email address\.$/,
      );
      // Both fields stay editable.
      await subject(page).fill('My own subject');
      await expect(subject(page)).toHaveValue('My own subject');

      await page.goto('/about/contact');
      await expect(subject(page)).toHaveValue('');
      await expect(message(page)).toHaveValue('');
      expect(sent).toEqual([]);
    });

    test('an unfinished message survives navigation and is never overwritten', async ({ page }) => {
      const sent = forbidSending(page);
      await page.goto(LEGISLATOR);
      const [first, second] = await positionsUnder(page, ISSUE);
      await page.locator(`a.ps-report[href="${first.href}"]`).click();
      await page.waitForURL((url) => url.pathname === '/about/contact');
      await expect(message(page)).toHaveValue(/What’s wrong: $/);
      await message(page).fill('My own words about this.');
      // In the app, back to the profile and into another position's report.
      await page.goBack();
      await page.waitForURL((url) => url.pathname === LEGISLATOR);
      await page.locator(`a.ps-report[href="${second.href}"]`).click();
      await page.waitForURL((url) => url.pathname === '/about/contact');
      await expect(message(page)).toHaveValue('My own words about this.');
      expect(sent).toEqual([]);
    });

    test('a position that cannot be read leaves the form blank', async ({ page }) => {
      const sent = forbidSending(page);
      await page.goto(
        '/about/contact?purpose=report-position&legislator=e2e-test-legislator&position=no-such-position',
      );
      await page.waitForTimeout(1500);
      await expect(subject(page)).toHaveValue('');
      await expect(message(page)).toHaveValue('');
      expect(sent).toEqual([]);
    });
  });
}
