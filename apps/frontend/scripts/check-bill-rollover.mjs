#!/usr/bin/env node
// Read-only public check. Run from apps/frontend: node scripts/check-bill-rollover.mjs
// Checks one recent numbered file per chamber, plus the live default Legislature.
// Early official files must be discoverable through the 95th session filter.
import assert from 'node:assert/strict';
import { chromium, expect as playwrightExpect } from '@playwright/test';
import { readerRequestPolicy } from './reader-completion-policy.mjs';
import {
  officialBillIdentity,
  sameOfficialBill,
  selectedBillMatchesOfficialLink,
} from './reader-official-bill.mjs';

const WEBSITE = 'https://www.alethical.com';
const REVISOR = 'https://www.revisor.mn.gov';
const YEARS = { 94: '2025–26', 95: '2027–28' };
const SESSIONS = { 94: '94-2025-regular', 95: '95-2027-regular' };
const TAKE_OFFICE_DAY = '2027-01-04';
const OPENING_DAY = '2027-01-12';
const CHECKED_TITLES = {
  '94-2026-HF5162': 'Ten Percent Cap On Credit Card Interest Rates',
  '94-2026-SF5310': 'Bans Nonconsensual AI Nudification Images',
};
const WAIT = 15_000;
const expect = playwrightExpect.configure({ timeout: WAIT });

async function open(page, address) {
  const response = await page.goto(address, { waitUntil: 'domcontentloaded' });
  assert(response?.ok(), `Unable to read ${address}`);
}

async function latestBill(page, legislature, chamber, sort) {
  const list = `${REVISOR}/bills/${legislature}/?sort=-${sort}`;
  await open(page, list);
  await expect(
    page.getByRole('heading', { name: `Bills in the ${legislature}th Legislature`, exact: true }),
  ).toBeVisible();
  const table = page.getByRole('table').filter({
    has: page.getByRole('columnheader', { name: 'Revisor Number' }),
  });
  await expect(table).toBeVisible();
  const links = await table
    .locator('tbody a')
    .evaluateAll((items) =>
      items.map((item) => ({ href: item.href, label: item.textContent.trim() })),
    );
  const bills = links
    .filter(({ label }) => new RegExp(`^${chamber}\\d+$`).test(label))
    .map(({ href, label }) => {
      const id = officialBillIdentity(href);
      assert(id && id.legislature === legislature && `${id.chamber}${id.number}` === label);
      return { id, href };
    })
    .filter(({ id }) => id.session === 0);
  assert(
    bills.every(({ id }, index) => !index || bills[index - 1].id.number >= id.number),
    `Revisor ${legislature} ${chamber} list is not in descending bill order`,
  );
  const highest = bills[0]?.id.number;
  return (
    bills.filter(({ id }) => id.number === highest).sort((a, b) => a.id.year - b.id.year)[0] ?? null
  );
}

async function description(page, bill) {
  const { chamber, number, legislature, year } = bill.id;
  await expect(
    page.getByRole('heading', { name: `${chamber} ${number}`, exact: true }),
  ).toBeVisible();
  const firstYear = legislature === 94 ? 2025 : 2027;
  const session = new RegExp(
    `${legislature}th Legislature \\(${firstYear}\\s*[-–]\\s*${firstYear + 1}\\)`,
  );
  await expect(page.getByText(session).first()).toBeVisible();
  assert.equal(officialBillIdentity(page.url())?.year, year);
  const paragraph = page
    .getByRole('heading', { name: 'Description', exact: true })
    .locator('xpath=following-sibling::p[1]');
  await expect(paragraph).toBeVisible();
  const title = (await paragraph.innerText()).trim();
  assert(title, 'Revisor bill has no description');
  return title;
}

async function checkBill(page, bill, currentLegislature) {
  const { id, href } = bill;
  const key = `${id.legislature}-${id.year}-${id.chamber}${id.number}`;
  const path = `/bills/${key}`;
  const query = `${id.chamber}${id.number}`;
  const selected = id.legislature !== currentLegislature;
  const address = new URL('/bills', WEBSITE);
  if (selected) address.searchParams.set('session', SESSIONS[id.legislature]);
  await open(page, address.href);
  if (selected) {
    await expect(
      page.getByRole('button', {
        name: new RegExp(`^Filter by session: ${YEARS[id.legislature]}(?: Legislative Session)?$`),
      }),
      `Could not open the public ${SESSIONS[id.legislature]} session filter for ${key}`,
    ).toBeVisible();
  }
  const search = page.getByPlaceholder('Search by keyword or bill number', { exact: true });
  await search.fill(query);
  await search.press('Enter');
  await expect(page).toHaveURL((url) => url.searchParams.get('q') === query);
  const result = page
    .getByRole('link', { name: `Open ${id.chamber} ${id.number}`, exact: true })
    .and(page.locator(`a[href="${path}"]`));
  await expect(result, `Public bill search did not return official file ${key}`).toBeVisible();
  await expect(result).toHaveAttribute('href', path);
  // The result's overlay link sits beside the visible headline inside its card.
  const card = result.locator('..');
  await result.click();
  await expect(page).toHaveURL((url) => url.pathname === path);
  const heading = page.getByRole('heading', { level: 1 });
  await expect(heading).toBeVisible();
  const title = (await heading.innerText()).trim();
  assert(title, `${key} has no public title`);
  if (CHECKED_TITLES[key]) assert.equal(title, CHECKED_TITLES[key], `${key} public title`);
  const source = page.getByRole('link', { name: 'Bill overview', exact: true }).first();
  await expect(source).toBeVisible();
  const linked = officialBillIdentity(await source.getAttribute('href'));
  assert(sameOfficialBill(id, linked) && selectedBillMatchesOfficialLink(path, linked));
  const popupPromise = page.waitForEvent('popup');
  await source.click();
  const popup = await popupPromise;
  try {
    await popup.waitForLoadState('domcontentloaded');
    assert(
      sameOfficialBill(id, officialBillIdentity(popup.url())),
      'Bill overview opened another file',
    );
    const officialDescription = await description(popup, bill);
    if (await page.getByRole('heading', { name: 'Official description', exact: true }).count()) {
      await expect(page.getByText(officialDescription, { exact: true }).first()).toBeVisible();
    }
    await page.goBack({ waitUntil: 'domcontentloaded' });
    await expect(card.getByText(title, { exact: true })).toBeVisible();
    return {
      key,
      title,
      officialDescription,
      address: href,
      scope: id.legislature < currentLegislature ? 'previous' : selected ? 'early' : 'current',
    };
  } finally {
    await popup.close();
  }
}

const browser = await chromium.launch();
try {
  const context = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
    serviceWorkers: 'block',
  });
  context.setDefaultTimeout(WAIT);
  context.setDefaultNavigationTimeout(WAIT);
  await context.route('**/*', (route) => {
    const request = route.request();
    const policy = readerRequestPolicy(request.url(), request.method(), WEBSITE);
    if (policy === 'metrics') return route.fulfill({ status: 204 });
    return policy === 'deny' ? route.abort() : route.continue();
  });
  await context.routeWebSocket('**/*', (socket) => socket.close());
  const page = await context.newPage();
  const listed = new Map();
  for (const legislature of [94, 95]) {
    listed.set(legislature, []);
    for (const [chamber, sort] of [
      ['HF', 'house'],
      ['SF', 'senate'],
    ]) {
      const bill = await latestBill(page, legislature, chamber, sort);
      if (bill) listed.get(legislature).push(bill);
      else assert.equal(legislature, 95, `Missing expected Revisor ${chamber} bills`);
    }
  }
  await open(page, `${WEBSITE}/bills`);
  await expect(page.getByRole('heading', { name: 'Search bills', exact: true })).toBeVisible();
  const current = page.getByRole('button', {
    name: /^Filter by session: (?:2025–26|2027–28) Legislature$/,
  });
  await expect(current).toBeVisible();
  const rolledOver = (await current.innerText()).trim() === `${YEARS[95]} Legislature`;
  const currentLegislature = rolledOver ? 95 : 94;
  const today = new Intl.DateTimeFormat('sv-SE', { timeZone: 'America/Chicago' }).format(
    new Date(),
  );
  assert(
    !rolledOver || today >= TAKE_OFFICE_DAY,
    `The public bill list defaults to the 95th Legislature before January 4, 2027 (${today} Central)`,
  );
  assert(
    rolledOver || today <= OPENING_DAY,
    `The public bill list still defaults to the 94th Legislature after January 12, 2027 (${today} Central)`,
  );
  const previous = listed.get(94);
  const upcoming = listed.get(95);
  const checkedBills = [];
  if (rolledOver && upcoming.length === 0) {
    await expect(
      page.getByRole('heading', { name: `No ${YEARS[95]} bills yet`, exact: true }),
    ).toBeVisible();
    await page.getByRole('button', { name: `See ${YEARS[94]} bills`, exact: true }).click();
    await expect(page).toHaveURL((url) => url.searchParams.get('session') === SESSIONS[94]);
  }
  for (const bill of [...previous, ...upcoming]) {
    checkedBills.push(await checkBill(page, bill, currentLegislature));
  }
  console.log(
    JSON.stringify(
      {
        checkedAt: new Date().toISOString(),
        currentLegislature,
        nextLegislature: {
          latestOfficialFiles: upcoming.map(({ id }) => `${id.chamber}${id.number}`),
          readerCheck: upcoming.length
            ? rolledOver
              ? 'current bill results'
              : 'early bill results through the 95th session filter'
            : rolledOver
              ? 'empty list and previous bills action'
              : 'no official files and awaiting rollover',
        },
        checkedBills,
      },
      null,
      2,
    ),
  );
} finally {
  await browser.close();
}
