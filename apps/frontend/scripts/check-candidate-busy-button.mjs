/** Focused browser regression for the 2 approved candidate address submit buttons. */
// Needs the development candidate preview, whose "Review state" control and illustrative
// records exist only there (src/screens/CandidatePreviewScreens.tsx). From apps/frontend:
//   EXPO_PUBLIC_CANDIDATE_LOOKUP_PREVIEW=true PORT=19071 node ./scripts/start-expo.mjs --web --clear
//   node scripts/check-candidate-busy-button.mjs http://localhost:19071
import assert from 'node:assert/strict';
import { chromium, webkit } from '@playwright/test';

const base = process.argv[2] ?? 'http://localhost:19071';
assert(['localhost', '127.0.0.1'].includes(new URL(base).hostname), 'Use the local preview');
const geometry = (locator) =>
  locator.evaluate((node) => {
    const { width, height, x, y } = node.getBoundingClientRect();
    const style = getComputedStyle(node);
    return { width, height, x, y, fill: style.backgroundColor, border: style.borderColor };
  });
for (const engine of [chromium, webkit]) {
  const browser = await engine.launch({ headless: true });
  try {
    for (const width of [1280, 900, 390]) {
      const page = await browser.newPage({
        viewport: { width, height: 1000 },
        hasTouch: width === 390,
      });
      await page.goto(`${base}/candidates`);
      await page.getByLabel('Review state', { exact: true }).waitFor();
      await page.evaluate(() => document.fonts.ready);
      await page.getByLabel('Slow request', { exact: true }).check();
      const field = page.getByLabel('Full street address', { exact: true });
      const ready = page.getByRole('button', { name: 'Find', exact: true });
      const busy = page.getByRole('button', { name: 'Finding…', exact: true });
      // The suggestion list opens over the controls below the field by design (#2558), and
      // covers this button while open. Close it as a reader would before clicking Find.
      const closeSuggestions = async () => {
        if ((await field.getAttribute('aria-expanded')) !== 'true') return;
        await field.press('Escape');
        assert.equal(await field.getAttribute('aria-expanded'), 'false');
      };
      const verifyBusy = async (before, compact = false) => {
        await busy.waitFor();
        await page.screenshot({
          path: `/tmp/candidate-busy-active-${engine.name()}-${width}-${compact ? 'edit' : 'entry'}.png`,
        });
        assert.deepEqual(
          await geometry(busy),
          before,
          'Busy button box/fill/border must stay fixed',
        );
        assert.equal(before.height, compact ? 52 : 60);
        if (!compact) assert.equal(before.width, width === 390 ? 350 : 150);
        assert.equal(await busy.getAttribute('aria-disabled'), 'true');
        assert.equal(await busy.evaluate((node) => node === document.activeElement), true);
        assert.equal(await busy.evaluate((node) => getComputedStyle(node).cursor), 'progress');
        // The compact button also holds a hidden copy of its busy icon and word that only
        // reserves its width (CandidateControls reserveBusyLabel); the visible copy is last.
        const spinner = busy.locator('[data-candidate-spinner="true"]').last();
        assert.equal(
          await busy.locator('[data-candidate-spinner="true"]').count(),
          compact ? 2 : 1,
        );
        assert.equal(
          await spinner.evaluate((node) => getComputedStyle(node).animationDuration),
          '0.8s',
        );
        assert.equal(await spinner.locator('circle').getAttribute('stroke'), 'rgba(6,35,26,0.25)');
        assert.equal(
          await spinner.evaluate((node) => Number.parseFloat(getComputedStyle(node).width)),
          17,
        );
        const announcements = page
          .locator('[aria-live="polite"]')
          .filter({ hasText: /^Finding…$/ });
        assert.equal(await announcements.count(), 1);
        assert.equal(await announcements.evaluate((node) => getComputedStyle(node).width), '1px');
        // The button's word, the announcement and, when compact, the hidden width copy.
        assert.equal(await page.getByText('Finding…', { exact: true }).count(), compact ? 3 : 2);
        // The reserved message line follows the status announcement and stays empty while busy.
        assert.equal(
          await announcements.evaluate((node) => node.nextElementSibling?.textContent ?? null),
          '',
        );
        await page.emulateMedia({ reducedMotion: 'reduce' });
        assert.equal(
          await spinner.evaluate((node) => getComputedStyle(node).animationName),
          'none',
        );
        await page.emulateMedia({ reducedMotion: 'no-preference' });
        await busy.dispatchEvent('click');
        await busy.press('Enter');
        await field.press('Enter');
        await page.mouse.move(before.x + before.width / 2, before.y + before.height / 2);
        assert.deepEqual(
          await geometry(busy),
          before,
          'Busy hover/press must not change its box or fill',
        );
      };
      await field.fill('100 Example Street');
      await ready.focus();
      const before = await geometry(ready);
      const help = page.getByText('A city or ZIP code alone cannot identify your local races', {
        exact: true,
      });
      const helpBefore = await help.boundingBox();
      await field.press('Enter');
      await verifyBusy(before);
      assert.deepEqual(
        await help.boundingBox(),
        helpBefore,
        'Reserved message space keeps the next line steady',
      );
      await page.getByRole('button', { name: 'Change address', exact: true }).waitFor();
      await page.getByRole('button', { name: 'Change address', exact: true }).click();
      await field.fill('200 Example Street');
      await page.getByLabel('Review state', { exact: true }).selectOption('no-match');
      await ready.focus();
      const compactBefore = await geometry(ready);
      const racesBefore = await page.locator('.candidate-group-toggle').first().boundingBox();
      await ready.press('Enter');
      await verifyBusy(compactBefore, true);
      assert.deepEqual(
        await page.locator('.candidate-group-toggle').first().boundingBox(),
        racesBefore,
        'Retained race rows stay steady during an address search',
      );
      await page
        .getByText('Couldn’t match that address to election records', {
          exact: true,
        })
        .waitFor();
      await closeSuggestions();
      assert.equal(await ready.getAttribute('aria-disabled'), null);
      await page.mouse.move(1, 1);
      assert.deepEqual(await geometry(ready), compactBefore);
      assert.equal(await field.inputValue(), '200 Example Street');
      await page.getByLabel('Review state', { exact: true }).selectOption('full');
      await ready.click();
      await page.getByRole('button', { name: 'Change address', exact: true }).waitFor();
      await page.getByRole('button', { name: 'Change address', exact: true }).click();
      await field.fill('300 Example Street');
      await closeSuggestions();
      await page.getByLabel('Review state', { exact: true }).selectOption('failure');
      const firstRaces = page.locator('.candidate-group-toggle').first();
      // The results column's first line: the group filter row, until a line naming the
      // retained results' election is placed above it.
      const columnTop = page.getByText('State', { exact: true }).first();
      const failedRacesBefore = await firstRaces.boundingBox();
      const columnTopBefore = await columnTop.boundingBox();
      await ready.click();
      await busy.waitFor();
      await page.getByText('Couldn’t update the results', { exact: true }).waitFor();
      assert.equal(await ready.count(), 1);
      if (width === 1280) {
        // On desktop a failed update names the retained results' election above them
        // (#2561). The races may move down by that 1 line and nothing else.
        const electionLine = await page
          .getByText(/^Showing results for State general election/)
          .evaluateAll((nodes, left) => {
            const line = nodes.find((node) => node.getBoundingClientRect().x === left);
            const box = line?.getBoundingClientRect();
            return box ? { y: box.y, height: box.height } : null;
          }, failedRacesBefore.x);
        assert.ok(electionLine && electionLine.height > 0, 'The retained election is named');
        assert.ok(
          Math.abs(electionLine.y - columnTopBefore.y) <= 1,
          'The election line takes the place of the results column top',
        );
        const columnTopAfter = await columnTop.boundingBox();
        const racesAfter = await firstRaces.boundingBox();
        assert.deepEqual(
          { ...racesAfter, y: racesAfter.y - (columnTopAfter.y - columnTopBefore.y) },
          failedRacesBefore,
          'Failed address searches move desktop retained races by the election line only',
        );
      }
      await page.getByLabel('Review state', { exact: true }).selectOption('full');
      await page.getByRole('button', { name: 'Try again', exact: true }).click();
      await busy.waitFor();
      if (width === 1280)
        assert.deepEqual(
          await firstRaces.boundingBox(),
          failedRacesBefore,
          'Address retries keep desktop retained races steady',
        );
      await page.getByRole('button', { name: 'Change address', exact: true }).waitFor();
      await page.getByRole('combobox', { name: /^Election/ }).click();
      await page.getByRole('option', { name: /State primary/ }).click();
      await page.getByText('Updating candidates…', { exact: true }).waitFor();
      assert.equal(await busy.count(), 0, 'Election update keeps its existing status');
      await page.getByText('Not every office has a primary', { exact: true }).waitFor();
      assert.equal(
        await page.evaluate(() => document.documentElement.scrollWidth > innerWidth),
        false,
      );
      // An initial failure's retry shares the address button's single waiting owner.
      await page.goto(`${base}/candidates`);
      await page.getByLabel('Review state', { exact: true }).waitFor();
      await page.getByLabel('Slow request', { exact: true }).check();
      await page.getByLabel('Review state', { exact: true }).selectOption('failure');
      await field.fill('100 Example Street');
      await closeSuggestions();
      await ready.click();
      await page.getByText('Candidate results are unavailable', { exact: true }).waitFor();
      const retry = page.getByRole('button', { name: 'Try again', exact: true });
      const retryBefore = await retry.boundingBox();
      await page.getByLabel('Review state', { exact: true }).selectOption('full');
      await retry.click();
      await busy.waitFor();
      assert.equal(await page.getByText('Finding…', { exact: true }).count(), 2);
      const retryAnnouncement = page
        .locator('[aria-live="polite"]')
        .filter({ hasText: /^Finding…$/ });
      assert.equal(await retryAnnouncement.count(), 1);
      assert.equal(await retryAnnouncement.evaluate((node) => getComputedStyle(node).width), '1px');
      assert.deepEqual(
        await retry.boundingBox(),
        retryBefore,
        'Retry keeps its reserved failure space',
      );
      await page.getByRole('button', { name: 'Change address', exact: true }).waitFor();
      await page.screenshot({
        path: `/tmp/candidate-busy-${engine.name()}-${width}.png`,
        fullPage: true,
      });
      console.log(
        `${engine.name()} ${width}px: entry/edit busy, focus, size, retry, repeat, reduced motion and election status pass`,
      );
      await page.close();
    }
  } finally {
    await browser.close();
  }
}
