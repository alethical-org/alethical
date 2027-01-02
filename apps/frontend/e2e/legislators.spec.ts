import { test, expect } from '@playwright/test';

test.beforeEach(async ({ page, baseURL }) => {
  if (baseURL && new URL(baseURL).hostname === 'localhost') {
    await page.route('https://api.alethical.com/**', async (route) => {
      if (route.request().method() !== 'GET') return route.abort();
      const response = await route.fetch();
      await route.fulfill({
        response,
        headers: { ...response.headers(), 'access-control-allow-origin': '*' },
      });
    });
  }
});

test.afterEach(async ({ page }) => {
  await page.unrouteAll({ behavior: 'ignoreErrors' });
});

// Story 3 (list-and-fields half), .claude/skills/browser-user-test/stories.md:
// the legislator list shows who they are — name, party, chamber, district.
test('legislator search lists members with party and district', async ({ page }) => {
  await page.goto('/legislators');
  await expect(page.getByRole('heading', { name: 'Search legislators', level: 1 })).toBeVisible();
  await expect(page.getByText(/legislators as of /).first()).toBeVisible();
  await expect(page.getByText(/District \d+/).first()).toBeVisible();
});

for (const [layout, width] of [
  ['desktop', 1400],
  ['phone', 390],
] as const) {
  test(`${layout}: the Money route opens a selected legislator on Campaign money`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/money');
    await page.locator('[data-testid="money-lanes"] a').filter({ hasText: 'Legislators' }).click();
    await expect(page).toHaveURL(/\/legislators\?tab=money$/);

    const profile = page.locator('a[href^="/legislators/"][href$="?tab=money"]').first();
    await expect(profile).toBeVisible();
    await profile.click();

    await expect(page).toHaveURL(/\/legislators\/[^?]+\?tab=money$/);
    await expect(page.getByRole('link', { name: 'Campaign money', exact: true })).toHaveAttribute(
      'aria-current',
      'page',
    );
  });

  test(`${layout}: ordinary and direct profile routes keep Overview without a repeated money card`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/legislators');

    const profile = page.locator('a[href^="/legislators/"]:not([href*="?"])').first();
    await expect(profile).toBeVisible();
    await profile.click();

    await expect(page).toHaveURL(/\/legislators\/[^?]+$/);
    await expect(page.getByRole('link', { name: 'Overview', exact: true })).toHaveAttribute(
      'aria-current',
      'page',
    );
    await expect(page.getByText('Open the Campaign money tab', { exact: false })).toHaveCount(0);
    await expect(page.getByRole('link', { name: 'Campaign money', exact: true })).toHaveCount(1);
  });
}

test('the top menu returns to the ordinary Overview path after visiting Campaign money', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1400, height: 900 });
  await page.goto('/legislators/aaron-repinski?tab=money');
  await page.getByRole('button', { name: 'Search', exact: true }).click();
  await page.getByRole('link', { name: /^Legislators/ }).click();

  await expect(page).toHaveURL(/\/legislators$/);
  const profile = page.locator('a[href^="/legislators/"]:not([href*="?"]):visible').first();
  await expect(profile).toBeVisible();
  await profile.click();
  await expect(page.getByRole('link', { name: 'Overview', exact: true })).toHaveAttribute(
    'aria-current',
    'page',
  );
});

test('a district survives switching rosters, including a link opened before search settles', async ({
  page,
}) => {
  await page.route('**/api/v1/legislator-rosters/incoming', (route) =>
    route.fulfill({
      json: {
        data: {
          status: 'scheduled',
          term_start: '2027-01-04',
          checked_on: '2026-12-17',
          source_url: 'https://www.lrl.mn.gov/legdb/',
          members: [
            {
              member_id: '1',
              name: 'Incoming Member',
              chamber: 'house',
              district_code: '01A',
              record_url: 'https://www.lrl.mn.gov/legdb/fulldetail?id=1',
            },
          ],
        },
      },
    }),
  );
  await page.route('**/api/v1/legislator-rosters/past?**', (route) =>
    route.fulfill({ json: { data: { version: 'aaaaaaaaaaaaaaaa', members: [], total: 0 } } }),
  );
  await page.goto('/legislators?roster=incoming');
  const input = page.getByPlaceholder('Search by name or district');
  const past = page.getByRole('link', { name: 'Past Legislators' });
  const before = await page.evaluate(() => history.length);
  await input.pressSequentially('1A');
  await expect(past).toHaveAttribute('href', /[?&]q=1A(&|$)/);
  await page.route('https://www.lrl.mn.gov/**', (route) =>
    route.fulfill({ contentType: 'text/html', body: 'Member record' }),
  );
  await input.fill('01A');
  expect(await page.evaluate(() => history.length)).toBe(before);
  await page.getByRole('link', { name: 'Incoming Member' }).press('Enter');
  await expect(page.getByText('Member record')).toBeVisible();
  await page.goBack();
  await expect(past).toHaveAttribute('href', /[?&]q=01A(&|$)/);
  await past.click();
  await expect(input).toHaveValue('01A');
  await expect(page.getByText(/^No legislators match /)).toBeVisible();
  await input.fill('Member, Incoming ');
  await page.getByRole('link', { name: 'Incoming Legislators' }).click();
  await expect(input).toHaveValue(/Member, Incoming *$/);
  await expect(page.getByRole('link', { name: 'Incoming Member' })).toBeVisible();
  await page.reload();
  await expect(input).toHaveValue('Member, Incoming');
  await page.getByRole('link', { name: 'Current Legislators' }).click();
  await expect(input).toHaveValue('Member, Incoming');
});

const oldPhoto = 'https://www.lrl.mn.gov/legdb/MemberPhotos/ls94/thumbnails/Member_Test.jpg';

async function servePortraits(page: import('@playwright/test').Page) {
  const image = Buffer.from(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4z8DwHwAFAAH/iZk9HQAAAABJRU5ErkJggg==',
    'base64',
  );
  await page.route('**/MemberPhotos/**', (route) =>
    route.fulfill({ contentType: 'image/png', body: image }),
  );
}

test('Incoming and Past use the current portrait grid with their own seat and service details', async ({
  page,
}) => {
  const photo = 'https://www.leg.mn.gov/archive/legdb/MemberPhotos/ls95/thumbnails/Member_Test.jpg';
  const library = 'https://www.lrl.mn.gov/legdb/';
  const names = ['Ada Member', 'Second Member'];
  await servePortraits(page);
  await page.route('**/api/v1/**', (route) => {
    const path = new URL(route.request().url()).pathname;
    const rows = names.map((name) => ({ name, chamber: 'house', party: 'DFL', photo_url: photo }));
    if (path.endsWith('/incoming'))
      return route.fulfill({
        json: {
          data: {
            status: 'scheduled',
            term_start: '2027-01-04',
            checked_on: '2027-01-01',
            source_url: library,
            members: rows.map((row, i) => ({
              ...row,
              member_id: String(i + 1),
              district_code: '0' + (i + 1) + 'A',
              record_url: library + 'fulldetail?id=' + (i + 1),
              profile_slug: i ? 'second-member' : null,
              bill_count: i ? 116 : null,
            })),
          },
        },
      });
    if (path.endsWith('/past'))
      return route.fulfill({
        json: {
          data: {
            version: 'aaaaaaaaaaaaaaaa',
            total: 2,
            members: rows.map((row, i) => ({
              ...row,
              photo_url: oldPhoto,
              id: String(i + 1),
              slug: 'former-' + i,
              district: '0' + (i + 1) + 'A',
              end_date: '2025-06-14',
              bill_count: 8,
            })),
            chamber_counts: { house: 2, senate: 0 },
          },
        },
      });
    return route.fulfill({ json: { data: [] } });
  });
  for (const mode of ['incoming', 'past']) {
    await page.goto('/legislators?roster=' + mode);
    const card = page.getByRole('link', { name: /^Ada Member\b/ });
    const second = page.getByRole('link', { name: /^Second Member\b/ });
    const incoming = mode === 'incoming';
    await expect(card).toHaveAttribute(
      'href',
      incoming ? library + 'fulldetail?id=1' : '/legislators/former-0',
    );
    await expect(second).toHaveAttribute(
      'href',
      incoming ? '/legislators/second-member' : '/legislators/former-1',
    );
    await expect(card).toContainText(
      incoming ? 'Incoming State Representative' : 'State Representative until June 14, 2025',
    );
    await expect(card).toContainText('House · District 1A');
    // A member with no profile here has no known count, which is not a zero.
    await expect(card).toContainText(
      incoming ? 'No bills in our records yet' : '8 bills authored or co-authored',
    );
    if (incoming) await expect(second).toContainText('116 bills authored or co-authored');
    await expect(page.getByRole('button', { name: 'House 2' })).toBeVisible();
    await expect(card.locator('img')).toHaveJSProperty('naturalWidth', 1);
    for (const width of [390, 820, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      await expect
        .poll(async () => {
          const a = await card.boundingBox(),
            b = await second.boundingBox();
          return a && b && (width >= 1100 ? a.y === b.y && b.x > a.x : a.x === b.x && b.y > a.y);
        })
        .toBe(true);
      expect(
        await card.evaluate(
          (node) =>
            node.scrollWidth <= node.clientWidth &&
            node.getBoundingClientRect().right <= window.innerWidth,
        ),
      ).toBe(true);
    }
  }
});

for (const width of [390, 820, 1280]) {
  test(`switching lists keeps the chamber and party choices in place at ${width}`, async ({
    page,
  }) => {
    const member = (name: string, chamber: string, district: string, party: string) => ({
      name,
      chamber,
      party,
      district,
      district_code: district,
    });
    const rows = [
      member('Ada House', 'house', '01A', 'DFL'),
      member('Ben House', 'house', '01B', 'R'),
      member('Cy Senate', 'senate', '01', 'R'),
    ];
    const pastReads: string[] = [];
    await page.route('**/api/v1/**', (route) => {
      const url = new URL(route.request().url());
      if (url.pathname.endsWith('/incoming'))
        return route.fulfill({
          json: {
            data: {
              status: 'scheduled',
              term_start: '2027-01-04',
              checked_on: '2027-01-01',
              source_url: 'https://www.lrl.mn.gov/legdb/',
              members: rows.map((row, i) => ({
                ...row,
                member_id: String(i + 1),
                record_url: 'https://www.lrl.mn.gov/legdb/fulldetail?id=' + (i + 1),
              })),
            },
          },
        });
      if (url.pathname.endsWith('/past')) {
        pastReads.push(url.search);
        const party = url.searchParams.get('party');
        const chamber = url.searchParams.get('chamber');
        const inParty = rows.filter((row) => !party || row.party === party);
        const members = inParty
          .filter((row) => !chamber || row.chamber === chamber)
          .map((row) => ({ ...row, id: row.name, slug: row.name.toLowerCase().replace(' ', '-') }));
        return route.fulfill({
          json: {
            data: {
              version: 'aaaaaaaaaaaaaaaa',
              total: members.length,
              members,
              chamber_counts: {
                house: inParty.filter((row) => row.chamber === 'house').length,
                senate: inParty.filter((row) => row.chamber === 'senate').length,
              },
            },
          },
        });
      }
      if (url.pathname.endsWith('/legislators'))
        return route.fulfill({
          json: {
            data: rows.map((row) => ({
              id: row.name,
              slug: row.name.toLowerCase().replace(' ', '-'),
              full_name: row.name,
              current_service: {
                chamber: row.chamber,
                party: row.party,
                district: { id: row.district, code: row.district },
              },
              committees: [],
              stats: { chief_bill_count: 0, total_bill_count: 0 },
            })),
            page: { limit: 250, offset: 0, total: 3, has_more: false },
          },
        });
      return route.fulfill({ json: { data: [] } });
    });
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/legislators');
    const places = async () => {
      const boxes = [
        page.getByRole('link', { name: 'Past Legislators' }),
        page.getByPlaceholder('Search by name or district'),
        page.getByRole('button', { name: /^Senate/ }),
        page.getByLabel('Filter by party').first(),
      ].map(async (part) => {
        const box = (await part.boundingBox())!;
        return [Math.round(box.x), Math.round(box.y)];
      });
      return Promise.all(boxes);
    };
    await expect(page.getByRole('button', { name: 'House 2' })).toBeVisible();
    const start = await places();
    await page.getByRole('button', { name: 'House 2' }).click();
    await page.getByLabel('Filter by party').first().click();
    await page.getByRole('button', { name: 'Republican', exact: true }).press('Enter');
    await expect(page.getByRole('button', { name: /^Filter by party/ })).toBeFocused();
    await expect(page.getByRole('link', { name: /^Ben House/ })).toBeVisible();
    await expect(page.getByRole('link', { name: /^Ada House/ })).toHaveCount(0);
    for (const list of ['Incoming', 'Past']) {
      await page.getByRole('link', { name: `${list} Legislators` }).click();
      await expect(page).toHaveURL(/chamber=House/);
      await expect(page).toHaveURL(/party=R/);
      await expect(page.getByRole('link', { name: /^Ben House/ })).toBeVisible();
      await expect(page.getByRole('link', { name: /^Ada House/ })).toHaveCount(0);
      await expect(page.getByRole('link', { name: /^Cy Senate/ })).toHaveCount(0);
      // The choices count the chosen party in each chamber, not the whole list.
      await expect(page.getByRole('button', { name: 'House 1' })).toBeVisible();
      await expect(page.getByRole('button', { name: 'Senate 1' })).toBeVisible();
      await expect(page.getByLabel('Filter by session')).toHaveCount(0);
      expect((await places()).slice(0, 3)).toEqual(start.slice(0, 3));
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
        width,
      );
    }
    expect(pastReads.at(-1)).toMatch(/chamber=house&party=R/);
    await page.goBack();
    await expect(page.getByRole('link', { name: 'Incoming Legislators' })).toHaveAttribute(
      'aria-current',
      'page',
    );
    await expect(page).toHaveURL(/party=R/);
  });
}

test('after the term begins, a slow incoming lookup never draws a tab that then disappears', async ({
  page,
}) => {
  await page.clock.setFixedTime('2027-01-09T18:00:00Z');
  let release = () => {};
  const answered = new Promise<void>((resolve) => (release = resolve));
  await page.route('**/api/v1/**', async (route) => {
    if (route.request().url().includes('/legislator-rosters/incoming')) {
      await answered;
      return route.fulfill({ json: { data: null } });
    }
    return route.fulfill({
      json: { data: [], page: { limit: 250, offset: 0, total: 0, has_more: false } },
    });
  });
  await page.goto('/legislators');
  const past = page.getByRole('link', { name: 'Past Legislators' });
  const incoming = page.getByRole('link', { name: 'Incoming Legislators' });
  await expect(past).toBeVisible();
  await expect(incoming).toHaveCount(0);
  const before = await past.boundingBox();
  const reply = page.waitForResponse('**/legislator-rosters/incoming');
  release();
  await reply;
  await expect(incoming).toHaveCount(0);
  expect(await past.boundingBox()).toEqual(before);
});

test('Past paging restarts after a corrected service record changes the result list', async ({
  page,
}) => {
  const former = Array.from({ length: 21 }, (_, index) => ({
    id: String(index),
    slug: `former-member-${index}`,
    name: `Former Member ${String(index).padStart(2, '0')}`,
    chamber: 'senate',
    district: '06',
    end_date: '2025-06-01',
  }));
  let revised = false;
  let rejectedVersion: string | null = null;
  let failRestart = true;
  let finishRestart!: () => void;
  const restartReady = new Promise<void>((resolve) => {
    finishRestart = resolve;
  });
  // All roster responses in this scenario come from the controlled fixture.
  await page.route('**/api/v1/legislator-rosters/incoming', (route) =>
    route.fulfill({ json: { data: null } }),
  );
  await page.route('**/api/v1/legislator-rosters/past?**', async (route) => {
    const params = new URL(route.request().url()).searchParams;
    const offset = Number(params.get('offset'));
    const version = revised ? 'bbbbbbbbbbbbbbbb' : 'aaaaaaaaaaaaaaaa';
    const pin = params.get('version');
    if (pin && pin !== version) {
      rejectedVersion = pin;
      return route.fulfill({
        status: 409,
        headers: { 'access-control-allow-origin': '*' },
        json: { type: 'https://alethical.com/problems/records-changed', detail: 'Records changed' },
      });
    }
    if (revised && failRestart && offset === 0) {
      await restartReady;
      return route.fulfill({ status: 503, json: {} });
    }
    const members = revised
      ? [
          { ...former[0], id: 'extra', slug: 'new-former-member', name: 'New Former Member' },
          ...former.slice(1),
        ]
      : former;
    return route.fulfill({
      headers: { 'access-control-allow-origin': '*' },
      json: {
        data: { version, total: members.length, members: members.slice(offset, offset + 20) },
      },
    });
  });
  await page.goto('/legislators?roster=past&q=06');
  const earlier = page.getByRole('link', { name: /^Former Member 00\b/ });
  await expect(earlier).toBeVisible();
  revised = true;
  const next = page.getByRole('button', { name: 'Next page' });
  await next.focus();
  await next.press('Enter');
  await expect(page.getByText('These records changed. Reload the list.')).toBeVisible();
  expect(rejectedVersion).toBe('aaaaaaaaaaaaaaaa');
  await expect(earlier).toHaveCount(0);
  await expect(page.getByRole('link', { name: /^Former Member 20\b/ })).toHaveCount(0);
  const reload = page.getByRole('button', { name: 'Reload list' });
  await reload.focus();
  await reload.press('Enter');
  await expect(page.getByLabel('Loading legislators')).toBeVisible();
  await expect(earlier).toHaveCount(0);
  finishRestart();
  await expect(page.getByText('Couldn’t load legislators')).toBeVisible();
  await expect(earlier).toHaveCount(0);
  await expect(page.getByText(/^No legislators match /)).toHaveCount(0);
  failRestart = false;
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByRole('link', { name: /^New Former Member\b/ })).toBeVisible();
  await expect(page).toHaveURL(/roster=past/);
  await expect(page).toHaveURL(/[?&]q=06(?:&|$)/);
  await expect(page).not.toHaveURL(/[?&]page=2/);
  await page.getByRole('button', { name: /Next page/ }).click();
  await expect(page.getByRole('link', { name: /^Former Member 20\b/ })).toBeVisible();
});

test('a failed roster lookup offers retry and keeps earlier Past matches clearly labelled', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 850 });
  let fail = true;
  await page.route('**/api/v1/legislator-rosters/past?**', (route) => {
    const q = new URL(route.request().url()).searchParams.get('q');
    if (q && fail) return route.fulfill({ status: 404, json: {} });
    const members = q
      ? []
      : [
          {
            id: '1',
            slug: 'former-member',
            name: 'Former Member',
            chamber: 'senate',
            district: '06',
            end_date: '2025-06-01',
          },
        ];
    return route.fulfill({
      json: { data: { version: 'aaaaaaaaaaaaaaaa', members, total: members.length } },
    });
  });
  await page.goto('/legislators?roster=past');
  const earlier = page.getByRole('link', { name: 'Former Member' });
  await expect(earlier).toBeVisible();
  const input = page.getByPlaceholder('Search by name or district');
  await input.fill('Different ');
  await expect(page.getByText('Showing previous results', { exact: true })).toBeVisible();
  await expect(earlier).toBeVisible();
  await expect(input).toHaveValue('Different ');
  await expect(page.getByText(/^No legislators match /)).toHaveCount(0);
  fail = false;
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByText(/^No legislators match /)).toBeVisible();
  await expect(earlier).toHaveCount(0);
});

test('pending roster verification is neither a vacancy nor a service failure', async ({ page }) => {
  await page.route('**/api/v1/legislator-rosters/incoming', (route) =>
    route.fulfill({ status: 404, json: {} }),
  );
  let pending = false;
  await page.route('**/api/v1/legislators?**', (route) =>
    pending
      ? route.fulfill({
          json: { verification_pending: true, data: [], page: { total: null, has_more: false } },
        })
      : route.fulfill({ status: 404, json: {} }),
  );
  await page.goto('/legislators?q=26A');
  await expect(page.getByRole('button', { name: 'Try again' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'All 0' })).toHaveCount(0);
  const zero = page.getByText('0', { exact: true });
  await expect(zero).toHaveCount(0);
  pending = true;
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(
    page.getByText('The new term has begun. The current roster is pending verification.'),
  ).toBeVisible();
  await expect(zero).toHaveCount(0);
  await expect(page.getByText(/^No legislators match /)).toHaveCount(0);
  await expect(page.getByPlaceholder('Search by name or district')).toHaveValue('26A');
});

test('an offline roster lookup resumes on reconnect without losing the district', async ({
  page,
  context,
}) => {
  await page.setViewportSize({ width: 800, height: 900 });
  await page.route('**/api/v1/legislator-rosters/incoming', (route) =>
    route.fulfill({ json: { data: null } }),
  );
  await page.route('**/api/v1/legislator-rosters/past?**', (route) =>
    route.fulfill({ json: { data: { version: 'aaaaaaaaaaaaaaaa', members: [], total: 0 } } }),
  );
  await page.goto('/legislators?roster=incoming&q=26A');
  await expect(
    page.getByRole('link', { name: 'See the roster on Current Legislators' }),
  ).toHaveAttribute('href', '/legislators?q=26A');
  await context.setOffline(true);
  try {
    await page.getByRole('link', { name: 'Past Legislators' }).click();
    await expect(page.getByText(/You’re offline/)).toBeVisible();
    await expect(page.getByText(/^No legislators match /)).toHaveCount(0);
  } finally {
    await context.setOffline(false);
  }
  await expect(page.getByText(/^No legislators match /)).toBeVisible();
  await expect(page.getByPlaceholder('Search by name or district')).toHaveValue('26A');
});

test('a roster lookup from the second page resets to page one without opening Not Found', async ({
  page,
}) => {
  const data = Array.from({ length: 13 }, (_, index) => ({
    id: 'test-' + index,
    slug: 'test-' + index,
    full_name: 'Test ' + String(index + 1).padStart(2, '0'),
    current_service: {
      chamber: 'house',
      party: 'DFL',
      district: { id: 'district-' + index, code: index + 1 + 'A' },
    },
    committees: [],
    stats: { chief_bill_count: 0, total_bill_count: 0 },
  }));
  await page.route('**/api/v1/legislators?**', (route) =>
    route.fulfill({ json: { data, page: { limit: 250, offset: 0, total: 13, has_more: false } } }),
  );
  await page.goto('/legislators?page=2');
  await expect(page.getByText('Test 13', { exact: true })).toBeVisible();
  const input = page.getByPlaceholder('Search by name or district');
  await input.fill('1A');
  await expect(page).toHaveURL(/legislators\?q=1A$/, { timeout: 3000 });
  await expect(page.getByText('Test 01', { exact: true })).toBeVisible();
});

test('a damaged Past roster offers retry instead of rendering invalid rows', async ({ page }) => {
  let row: unknown = null;
  await page.route('**/api/v1/legislator-rosters/past?**', (route) =>
    route.fulfill({ json: { data: { version: 'aaaaaaaaaaaaaaaa', total: 1, members: [row] } } }),
  );
  await page.goto('/legislators?roster=past');
  const retry = page.getByRole('button', { name: 'Try again' });
  await expect(retry).toBeVisible({ timeout: 4000 });
  await expect(page.getByText(/^No legislators match /)).toHaveCount(0);
  row = {
    id: '1',
    name: 'Past Member',
    slug: 'past-member',
    district: '06',
    chamber: 'senate',
    start_date: null,
    end_date: '2025-05-05',
  };
  await retry.click();
  await expect(page.getByRole('link', { name: 'Past Member' })).toHaveAttribute(
    'href',
    '/legislators/past-member',
  );
});

test('Past links preserve accented letters and combining marks while rejecting path syntax', async ({
  page,
}) => {
  const slug = 'maría-isa-pérez-vega';
  const other = 'i\u0307pek-example-2';
  let slugs = [slug, other];
  await page.route('**/api/v1/legislator-rosters/past?**', (route) => {
    const members = slugs.map((value, index) => ({
      id: String(index + 1),
      name: index ? 'Second Member' : 'First Member',
      slug: value,
      district: '06',
      chamber: 'senate',
      start_date: null,
      end_date: '2025-05-05',
    }));
    return route.fulfill({
      json: { data: { version: 'aaaaaaaaaaaaaaaa', members, total: members.length } },
    });
  });
  await page.route('**/api/v1/legislators/**', (route) => route.fulfill({ status: 404, json: {} }));
  await page.goto('/legislators?roster=past');
  const profile = page.getByRole('link', { name: 'First Member' });
  const expected = '/legislators/' + encodeURIComponent(slug);
  await expect(profile).toHaveAttribute('href', expected, { timeout: 3500 });
  await expect(page.getByRole('link', { name: 'Second Member' })).toHaveAttribute(
    'href',
    '/legislators/' + encodeURIComponent(other),
  );
  await profile.click();
  await expect(page).toHaveURL((url) => url.pathname === expected);
  // Reload follows the copied address through the route parser and back to
  // the API. Double-encoding the slug would point to a different record.
  const read = page.waitForRequest(
    (request) => new URL(request.url()).pathname === '/api/v1' + expected,
    { timeout: 4000 },
  );
  await page.reload();
  await read;
  for (const invalid of ['bad/path', 'bad.name', 'bad?query', 'bad--segment']) {
    slugs = [invalid];
    await page.goto('/legislators?roster=past');
    await expect(page.getByRole('button', { name: 'Try again' })).toBeVisible();
    await expect(profile).toHaveCount(0);
  }
});

for (const width of [390, 820, 1280]) {
  test(`past profile keeps the recorded end and omits office-only actions at ${width}`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await servePortraits(page);
    await page.route('**/api/v1/**', async (route) => {
      const path = new URL(route.request().url()).pathname;
      const data =
        path === '/api/v1/legislators/former-example'
          ? {
              id: 'former-example',
              slug: 'former-example',
              full_name: 'Former Example',
              current_service: null,
              last_service_end: '2025-06-14',
              last_service_photo_url: oldPhoto,
              last_service_source: 'https://www.lrl.mn.gov/legdb/fulldetail?id=123',
              last_service: { chamber: 'house', district: '34B', party: 'DFL' },
              stats: { total_bill_count: 8 },
            }
          : [];
      await route.fulfill({
        json: { data, page: { total: 0, limit: 10, offset: 0, has_more: false } },
      });
    });
    await page.goto('/legislators/former-example');
    const portrait = page.getByTestId('profile-hero-row').locator('img');
    await expect(portrait).toHaveAttribute('src', oldPhoto);
    await expect(portrait).toHaveJSProperty('naturalWidth', 1);
    await expect(page.getByRole('heading', { name: 'Former Example', exact: true })).toBeVisible();
    await expect(page.getByRole('link', { name: 'Request a paid ad' })).toBeVisible();
    await expect(
      page.getByText(/office staff|claim or update|Claimed profiles|Once claimed/i),
    ).toHaveCount(0);
    await expect(page.getByText('House District 34B', { exact: true })).toBeVisible();
    await expect(page.getByText('State Representative until June 14, 2025')).toBeVisible();
    await expect(page.getByText(/^8 bills authored or co-authored/)).toBeVisible();
    // The ad request never greets a reader of someone who has left: it comes last.
    const bills = await page.getByRole('heading', { name: 'Chief-Authored Bills' }).boundingBox();
    const ad = await page.getByRole('link', { name: 'Request a paid ad' }).boundingBox();
    expect(ad!.y).toBeGreaterThan(bills!.y);
    // The optional person lookup returned the wrong shape. Never link by guess.
    await expect(page.getByRole('link', { name: /View person profile/ })).toHaveCount(0);
    const service = page.getByRole('link', { name: 'Official service record' });
    await expect(service).toHaveAttribute('href', 'https://www.lrl.mn.gov/legdb/fulldetail?id=123');
    // The bright green button fill is unreadable as text on a white card.
    const label = service.getByText('Official service').first();
    await expect(label).toHaveCSS('color', 'rgb(15, 122, 69)');
    if (
      width >= 768 &&
      (await page.evaluate(() => matchMedia('(hover: hover) and (pointer: fine)').matches))
    ) {
      await service.hover();
      await expect(label).toHaveCSS('text-decoration-line', 'underline');
      await page.mouse.move(0, 0);
      await expect(label).toHaveCSS('text-decoration-line', 'none');
    }
    // Safari uses Option+Tab to include links in the keyboard order.
    const tab = page.context().browser()?.browserType().name() === 'webkit' ? 'Alt+Tab' : 'Tab';
    for (let step = 0; step < 30; step++) {
      await page.keyboard.press(tab);
      if (await service.evaluate((link) => link === document.activeElement)) break;
    }
    await expect(service).toBeFocused();
    await expect(service).toHaveCSS('outline-style', 'solid');
    await expect(service).toHaveCSS('outline-width', '2px');
    expect(
      await service.evaluate((link) => {
        const style = getComputedStyle(link);
        const ring = parseFloat(style.outlineWidth) + parseFloat(style.outlineOffset);
        const box = link.getBoundingClientRect();
        for (let parent = link.parentElement; parent; parent = parent.parentElement) {
          const bounds = parent.getBoundingClientRect();
          const { overflowX, overflowY } = getComputedStyle(parent);
          if (
            overflowX !== 'visible' &&
            (box.left - ring < bounds.left || box.right + ring > bounds.right)
          )
            return false;
          if (
            overflowY !== 'visible' &&
            (box.top - ring < bounds.top || box.bottom + ring > bounds.bottom)
          )
            return false;
        }
        return link.matches(':focus-visible');
      }),
    ).toBe(true);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
  });
}

for (const width of [390, 820, 1280]) {
  test(`a new member has 1 card and the full header at ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await servePortraits(page);
    await page.route('**/api/v1/**', async (route) => {
      const path = new URL(route.request().url()).pathname;
      if (path !== '/api/v1/legislators/new-example')
        return route.fulfill(
          path.startsWith('/api/v1/legislators/')
            ? { status: 404, json: {} }
            : { json: { data: [], page: { total: 0, limit: 10, offset: 0, has_more: false } } },
        );
      await route.fulfill({
        json: {
          data: {
            id: 'new-example',
            slug: 'new-example',
            full_name: 'New Example',
            incoming_service: {
              chamber: 'senate',
              district: '7',
              party: 'R',
              photo_url: oldPhoto,
              term_start: '2027-01-04',
              record_url: 'https://www.lrl.mn.gov/legdb/fulldetail?id=456',
            },
          },
        },
      });
    });
    await page.goto('/legislators/new-example');
    await expect(page.getByRole('heading', { name: 'New Example', exact: true })).toBeVisible();
    await expect(page.getByTestId('profile-hero-row').locator('img')).toHaveAttribute(
      'src',
      oldPhoto,
    );
    for (const text of ['Senate District 7', 'Republican', 'Incoming State Senator'])
      await expect(page.getByText(text, { exact: true })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Taking office' })).toBeVisible();
    await expect(page.getByText('Scheduled for January 4, 2027')).toBeVisible();
    await expect(page.getByRole('link', { name: 'Official record' })).toHaveAttribute(
      'href',
      'https://www.lrl.mn.gov/legdb/fulldetail?id=456',
    );
    for (const text of ['Campaign money', 'Request a paid ad', 'Ask about these issues'])
      await expect(page.getByText(text, { exact: true })).toHaveCount(0);
    await expect(page.getByText(/Couldn’t load|Authored Bills|Sen\. New/)).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
  });

  test(`a new Legislature with no bills keeps a member's last bills at ${width}`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    const sessions = [
      {
        slug: '95-2027-regular',
        name: '95th Legislature (2027 - 2028) Regular Session',
        is_current: true,
        session_number: 95,
        year_start: 2027,
        year_end: 2028,
      },
      {
        slug: '94-2025-regular',
        name: '94th Legislature (2025 - 2026) Regular Session',
        is_current: false,
        session_number: 94,
        year_start: 2025,
        year_end: 2026,
      },
    ];
    const bill = {
      id: 'mn-94-hf-1',
      file_type: 'HF',
      file_number: 1,
      title: 'An example bill',
      current_status: 'Introduced',
      session: sessions[1],
      chief_sponsors: [
        { legislator_id: 'seated-id', name: 'Seated Example', role: 'chief_author' },
        { legislator_id: 'gone-id', name: 'Gone Example', role: 'chief_author' },
      ],
    };
    const goneAsked: (string | null)[] = [];
    await page.route('**/api/v1/**', async (route) => {
      const url = new URL(route.request().url());
      const envelope = { total: 0, limit: 10, offset: 0, has_more: false };
      if (url.pathname === '/api/v1/sessions')
        return route.fulfill({ json: { data: sessions, page: envelope } });
      if (url.pathname === '/api/v1/legislators/seated-example')
        return route.fulfill({
          json: {
            data: {
              id: 'seated-id',
              slug: 'seated-example',
              full_name: 'Seated Example',
              // Moved to the Senate after writing House bills.
              current_service: {
                chamber: 'senate',
                district: { code: '26' },
                party: 'DFL',
                profile_url: 'https://www.senate.mn/members/member_bio.php?leg_id=123',
              },
            },
          },
        });
      if (url.pathname === '/api/v1/legislators/gone-id')
        return route.fulfill({
          json: {
            data: {
              id: 'gone-id',
              slug: 'gone-example',
              full_name: 'Gone Example',
              last_service: { chamber: 'house', district: '34B', party: 'DFL' },
              last_service_end: '2025-06-14',
            },
          },
        });
      if (/gone-(id|example)\/bills$/.test(url.pathname))
        goneAsked.push(url.searchParams.get('session'));
      if (/(seated-example|gone-id|gone-example)\/bills$/.test(url.pathname)) {
        const asked = url.searchParams.get('session');
        if (asked === '95-2027-regular') await new Promise((done) => setTimeout(done, 700));
        return route.fulfill({
          json: {
            data: asked === '95-2027-regular' ? [] : [bill],
            page: envelope,
            links: { session: asked ?? '94-2025-regular' },
          },
        });
      }
      await route.fulfill({ json: { data: [], page: envelope } });
    });
    await page.goto('/legislators/seated-example');
    await expect(page.getByText('HF 1', { exact: true })).toBeVisible();
    // Their own name is never listed as another chief author.
    const other = page.getByText('Gone Example', { exact: true });
    await expect(other).toBeVisible();
    await expect(page.getByText('Seated Example', { exact: true })).toHaveCount(0);
    if (width >= 1100)
      await expect(
        page.getByRole('link', { name: 'See more chief-authored bills on the Revisor' }),
      ).toHaveAttribute('href', /body=House&session=0942025&legid1=123$/);
    // "This session" would search a session that holds nothing yet.
    const ask = page.getByText('Ask about these issues');
    await expect(ask).toHaveCount(0);

    // The whole menu works from the keyboard, and focus never falls off it.
    const menu = page.getByRole('button', { name: /Legislature \(20/ });
    await menu.focus();
    await page.keyboard.press('Enter');
    await expect(menu).toHaveAttribute('aria-expanded', 'true');
    await expect(page.getByRole('menuitem', { name: /94th Legislature/ })).toBeFocused();
    await page.keyboard.press('Escape');
    await expect(page.getByRole('menu')).toHaveCount(0);
    await expect(menu).toBeFocused();
    await page.keyboard.press('Enter');
    await page.keyboard.press('ArrowUp');
    await expect(page.getByRole('menuitem', { name: /95th Legislature/ })).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(menu).toBeFocused();
    await expect(menu).toHaveText(/95th Legislature/);
    // The last session's bills never sit under the new one's name.
    await expect(page.getByText('HF 1', { exact: true })).toHaveCount(0, { timeout: 300 });
    await expect(
      page.getByText('No chief-authored bills in the 95th Legislature (2027–28) on record yet'),
    ).toBeVisible();
    await expect(ask).toHaveCount(0);

    await page.keyboard.press('Enter');
    await page.keyboard.press('ArrowDown');
    await page.keyboard.press('Space');
    await expect(menu).toHaveText(/94th Legislature/);
    await expect(page.getByText('HF 1', { exact: true })).toBeVisible();
    await menu.click();
    await page.keyboard.press('Tab');
    await expect(page.getByRole('menu')).toHaveCount(0);
    await menu.click();
    await page.getByRole('menuitem', { name: /94th Legislature/ }).click();
    // The choice belongs to this member, never to the next one opened.
    await other.click();
    await expect(page.getByText('State Representative until June 14, 2025')).toBeVisible();
    await expect(
      page.getByText('94th Legislature (2025–26)', { exact: true }).last(),
    ).toBeVisible();
    await expect(page.getByText('HF 1', { exact: true }).last()).toBeVisible();
    expect(goneAsked.length).toBeGreaterThan(0);
    expect(goneAsked.every((session) => session === null)).toBe(true);
  });
}

for (const width of [390, 1280]) {
  test(`returning to a stale profile rechecks the office and withholds it on failure at ${width}`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    const start = new Date('2026-12-17T16:00:00Z');
    await page.clock.setFixedTime(start);
    let reads = 0;
    await page.route('**/api/v1/**', async (route) => {
      const path = new URL(route.request().url()).pathname;
      if (path === '/api/v1/people/for-legislator/current-example') {
        const id = '85c4572a-eb0e-405e-8e30-372cdbcca752';
        return route.fulfill({
          json: { id, name: 'Current Example', profileUrl: '/people/' + id },
        });
      }
      const profile = path === '/api/v1/legislators/current-example';
      // Both the first request and its single automatic retry fail.
      if (profile && ++reads > 1 && reads < 4) return route.fulfill({ status: 503, json: {} });
      const data = profile
        ? {
            id: 'current-example',
            slug: 'current-example',
            full_name: 'Current Example',
            current_service:
              reads === 1
                ? {
                    chamber: 'house',
                    district: { code: '26A' },
                    party: 'DFL',
                    phone: '651-555-0123',
                  }
                : null,
            last_service_end: reads === 1 ? null : '2026-12-15',
          }
        : [];
      await route.fulfill({
        json: { data, page: { total: 0, limit: 10, offset: 0, has_more: false } },
      });
    });
    await page.goto('/legislators/current-example');
    const claim = page.getByRole('link', { name: 'Request to claim or update' });
    const ad = page.getByRole('link', { name: 'Request a paid ad' });
    const seat = page.getByText('House District 26A', { exact: true });
    await expect(claim).toBeVisible();
    await expect(ad).toBeVisible();
    await expect(seat).toBeVisible();
    await expect(
      page.getByRole('link', { name: 'View person profile, Current Example' }),
    ).toBeVisible();
    await page.clock.setFixedTime(new Date(start.getTime() + 301000));
    await page.evaluate(() =>
      document.dispatchEvent(new Event('visibilitychange', { bubbles: true })),
    );
    await expect(
      page.getByRole('heading', { name: 'Couldn’t load this legislator' }),
    ).toBeVisible();
    await expect(seat).toHaveCount(0);
    await expect(claim).toHaveCount(0);
    await page.getByRole('button', { name: 'Try again' }).click();
    await expect(page.getByText('Term ended December 15, 2026')).toBeVisible();
    await expect(ad).toBeVisible();
    await expect(claim).toHaveCount(0);
    expect(reads).toBe(4);
  });
}

for (const path of [
  '/legislators',
  '/legislators?roster=incoming',
  '/legislators?roster=past',
  '/bills',
]) {
  test(`narrow search keeps the whole hint and chamber totals visible on ${path}`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: 320, height: 800 });
    await page.goto(path);
    const search = page.getByRole('textbox', { name: /^Search by/ });
    await expect(search).toBeVisible();
    await page.evaluate(() => document.fonts.ready);
    // A clipped ancestor can hide a digit without increasing page width.
    const senate = page.getByRole('button', { name: /^Senate \d+$/ });
    if (path === '/legislators') await expect(senate).toBeVisible();
    for (const width of [320, 360, 375, 390]) {
      await page.setViewportSize({ width, height: 800 });
      await expect
        .poll(() =>
          search.evaluate((input: HTMLInputElement) => {
            const style = getComputedStyle(input);
            const ctx = document.createElement('canvas').getContext('2d')!;
            ctx.font = [style.fontWeight, style.fontSize, style.fontFamily].join(' ');
            return (
              input.clientWidth -
              parseFloat(style.paddingLeft) -
              parseFloat(style.paddingRight) -
              ctx.measureText(input.placeholder).width
            );
          }),
        )
        .toBeGreaterThanOrEqual(0);
      if (path === '/legislators') {
        await expect
          .poll(() =>
            senate.evaluate((button) => button.parentElement!.getBoundingClientRect().right),
          )
          .toBeLessThanOrEqual(width);
      }
    }
    if (path === '/legislators') {
      await page.setViewportSize({ width: 320, height: 800 });
      await senate.click();
      await expect(senate).toHaveAttribute('aria-pressed', 'true');
    }
  });
}

for (const path of ['/legislators', '/bills']) {
  test(`enlarged mobile text wraps without moving the search on ${path}`, async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 800 });
    await page.goto(path);
    const search = page.getByRole('textbox', { name: /^Search by/ });
    await expect(search).toBeVisible();
    await page.addStyleTag({
      content: 'input, [aria-hidden="true"], [role="button"] div { font-size: 22px !important; }',
    });
    await page.evaluate(() => document.fonts.ready);
    const hint = page.getByText((await search.getAttribute('placeholder'))!, { exact: true });
    await expect(hint).toBeVisible({ timeout: 3000 });
    const before = await search.boundingBox();
    expect(
      await hint.evaluate((el) => el.scrollWidth <= el.clientWidth && el.clientHeight > 60),
    ).toBe(true);
    if (path === '/legislators') {
      const senate = page.getByRole('button', { name: /^Senate \d+$/ });
      await expect(senate).toBeVisible();
      expect(await senate.evaluate((el) => el.getBoundingClientRect().right)).toBeLessThanOrEqual(
        320,
      );
    }
    await search.fill('test');
    await expect(hint).toHaveCSS('opacity', '0');
    expect((await search.boundingBox())?.height).toEqual(before?.height);
    await page.getByLabel('Clear search', { exact: true }).click();
    await expect(search).toHaveValue('');
    await expect(hint).toHaveCSS('opacity', '1');
    expect(await search.boundingBox()).toEqual(before);
  });
}

test('legislator card labels stay inside each card at phone widths and with larger text', async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 800 });
  await page.goto('/legislators');
  const cards = page.locator('a[href^="/legislators/"]');
  await expect(cards.first()).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  for (const large of [false, true]) {
    if (large)
      await page.addStyleTag({
        content: 'a[href^="/legislators/"] div { font-size: 22px !important; }',
      });
    for (const width of [320, 360, 390, 768, 1280]) {
      await page.setViewportSize({ width, height: 800 });
      await expect
        .poll(
          () =>
            cards.evaluateAll((links) =>
              links.flatMap((card) => {
                // The page can fit even when an individual party or committee label crosses its card.
                const bounds = card.getBoundingClientRect();
                const outside = Array.from(card.querySelectorAll('div')).some((el) => {
                  const rect = el.getBoundingClientRect();
                  return (
                    rect.right > bounds.right + 1 ||
                    rect.left < bounds.left - 1 ||
                    el.scrollWidth > el.clientWidth + 1
                  );
                });
                return outside ? [card.getAttribute('href')] : [];
              }),
            ),
          { message: 'Overflow at ' + width + 'px, enlarged=' + large, timeout: 2500 },
        )
        .toEqual([]);
    }
  }
});

for (const [path, filter, width] of [
  ['/legislators', 'Filter by party', 520],
  ['/legislators', 'Filter by session', 700],
  ['/bills', 'Filter by status', 460],
  ['/bills', 'Filter by session', 400],
  ['/bills', 'Sort results', 320],
] as const) {
  test(`search menu fits after opening and rotation on ${path} for ${filter}`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.goto(path);
    const trigger = page.getByRole('button', {
      name: new RegExp(filter === 'Sort results' ? '^Sorted by' : '^' + filter + ': .'),
    });
    await expect(trigger).toBeVisible();
    await page.evaluate(() => document.fonts.ready);
    await trigger.click();
    const group = page.getByRole('group', { name: filter, exact: true });
    await expect(group).toBeVisible();
    const checkBounds = async () => {
      await expect
        .poll(
          () =>
            group.evaluate((el) => {
              const rect = el.getBoundingClientRect();
              return rect.left >= 0 &&
                rect.right <= window.innerWidth &&
                rect.top >= 0 &&
                rect.bottom <= window.innerHeight &&
                rect.height >= 44 &&
                el.scrollWidth <= el.clientWidth + 1
                ? 'fits'
                : [rect.x, rect.y, rect.width, rect.height, el.scrollWidth, el.clientWidth];
            }),
          { timeout: 3000 },
        )
        .toEqual('fits');
    };
    await checkBounds();
    await trigger.evaluate((el) => el.scrollIntoView({ block: 'start' }));
    await page.setViewportSize({ width: 640, height: 320 });
    await trigger.evaluate((el) => el.scrollIntoView({ block: 'end' }));
    await checkBounds();
    // A visible menu can still sit behind the navigation or next filter.
    const first = group.getByRole('button').first();
    await first.scrollIntoViewIfNeeded();
    await expect
      .poll(
        () =>
          first.evaluate((el) => {
            const rect = el.getBoundingClientRect();
            return el.contains(
              document.elementFromPoint(rect.x + rect.width / 2, rect.y + rect.height / 2),
            );
          }),
        { timeout: 2000 },
      )
      .toBe(true);
    const choice = group.getByRole('button', { disabled: false }).last();
    await choice.focus();
    await expect(choice).toBeInViewport();
    await page.keyboard.press('Escape');
    await expect(group).toHaveCount(0);
    await expect(trigger).toBeFocused();
    await trigger.press('Enter');
    await checkBounds();
    await choice.click();
    await expect(group).toHaveCount(0);
    await expect(trigger).toHaveAttribute('aria-expanded', 'false');
  });
}

for (const stage of ['while pressing', 'after opening', 'on cancellation', 'on drag away']) {
  test('loading issue filters ' + stage + ' handles a bill sort press', async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 800 });
    // Exercise a cold read even on servers that preload filter choices in the HTML.
    await page.addInitScript(() => {
      const observer = new MutationObserver(() => {
        const seed = document.getElementById('alethical-page-data');
        if (seed) {
          seed.remove();
          observer.disconnect();
        }
      });
      observer.observe(document, { childList: true, subtree: true });
      document.addEventListener('DOMContentLoaded', () => observer.disconnect(), { once: true });
    });
    let release!: () => void;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    // Other details above the control can move onto a second line independently.
    await page.route('**/api/v1/meta', async (route) => {
      await gate;
      await route.fulfill({ json: { data: { api_version: '1', data_as_of: '2026-12-14' } } });
    });
    await page.route('**/api/v1/sessions', async (route) => {
      await gate;
      await route.fallback();
    });
    await page.route('**/policy-areas?*', async (route) => {
      await gate;
      await route.fulfill({
        json: {
          data: Array.from({ length: 20 }, (_, i) => ({
            name: 'Public policy example ' + i,
            bill_count: 2,
          })),
        },
      });
    });
    try {
      await page.goto('/bills');
      const button = page.getByRole('button', { name: /^Sorted by/ });
      const menu = page.getByRole('group', { name: 'Sort results' });
      if (stage !== 'after opening') {
        await button.hover();
        if (stage === 'on cancellation') {
          await button.dispatchEvent('pointerdown', { pointerType: 'touch' });
        } else {
          await page.mouse.down();
          if (stage === 'while pressing') {
            await button.evaluate((el) => {
              el.addEventListener(
                'click',
                () => {
                  el.setAttribute('data-click-top', String(el.getBoundingClientRect().top));
                },
                { capture: true, once: true },
              );
            });
          }
        }
        const before = await button.boundingBox();
        const responses = ['/policy-areas?', '/api/v1/meta', '/api/v1/sessions'].map((part) =>
          page.waitForResponse((r) => r.url().includes(part)),
        );

        release();
        await Promise.all(responses.map(async (response) => (await response).finished()));
        await page.evaluate(
          () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))),
        );
        expect(await button.boundingBox()).toEqual(before);
        if (stage === 'on cancellation') {
          await button.dispatchEvent('pointercancel', { pointerType: 'touch' });
        } else {
          if (stage === 'on drag away') await page.mouse.move(5, 5);
          await page.mouse.up();
          if (stage === 'while pressing') {
            expect(await button.getAttribute('data-click-top')).toBe(String(before?.y));
          }
        }
      } else {
        await button.click();
        await expect(menu).toBeInViewport();
        release();
      }
      await expect(page.getByText(/public policy example 0/i).first()).toBeVisible({
        timeout: 4000,
      });
      await expect(page.getByText(/as of Dec 14, 2026/).first()).toBeVisible();
      await expect(page.getByRole('button', { name: /^Filter by session: [0-9]/ })).toBeVisible();
      if (stage === 'on drag away' || stage === 'on cancellation') {
        await expect(menu).toHaveCount(0);
      } else {
        await expect(menu).toBeInViewport({ ratio: 0.99, timeout: 2500 });
      }
    } finally {
      release();
    }
  });
}

test('the legislative session button stays under the pointer as chamber counts arrive', async ({
  page,
}) => {
  await page.setViewportSize({ width: 700, height: 800 });
  let release!: () => void;
  const gate = new Promise<void>((r) => {
    release = r;
  });
  await page.route('**/api/v1/legislators?**', async (route) => {
    await gate;
    await route.fallback();
  });
  try {
    await page.goto('/legislators');
    const session = page.getByRole('button', { name: /^Filter by session: [0-9]/ });
    await expect(session).toBeVisible();
    await page.evaluate(() => document.fonts.ready);
    await expect(page.getByRole('button', { name: 'Senate', exact: true })).toBeVisible();
    const before = await session.boundingBox();
    await session.hover();
    await page.mouse.down();
    release();
    await expect(page.getByRole('button', { name: /^Senate \d+$/ })).toBeVisible();
    await page.mouse.up();
    expect(await session.boundingBox()).toEqual(before);
    await expect(page.getByRole('group', { name: 'Filter by session' })).toBeVisible();
  } finally {
    release();
  }
});
