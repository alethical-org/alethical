import { expect, test } from '@playwright/test';

import { installPrivateSiteMetricsSession } from './private-site-metrics-session';

for (const admin of [false, true]) {
  test(`retired TV addresses show the missing page ${admin ? 'for an admin' : 'when signed out'}`, async ({
    page,
    baseURL,
  }) => {
    test.skip(!baseURL || !['localhost', '127.0.0.1'].includes(new URL(baseURL).hostname));
    const recordRequests: string[] = [];
    await page.route('**/*', async (route) => {
      const { pathname, origin } = new URL(route.request().url());
      if (
        pathname.startsWith('/api/v1/ads/') ||
        pathname.startsWith('/api/v1/admin/political-ads/')
      ) {
        recordRequests.push(pathname);
      }
      if (
        origin === new URL(baseURL!).origin &&
        !pathname.startsWith('/api/') &&
        route.request().method() === 'GET'
      )
        return route.continue();
      return route.abort();
    });
    if (admin) await installPrivateSiteMetricsSession(page);
    for (const path of [
      '/admin/political-ads',
      '/money/ads',
      '/money/ads/guide',
      '/money/ads/files/old?version=1',
      '/money/ads/folders/old',
      '/money/ads/agencies/old',
      '/money/ads/stations/old',
    ]) {
      await page.goto(path);
      await expect(page.getByRole('heading', { name: 'Couldn’t find that page' })).toBeVisible();
      await expect(
        page.locator('a[href^="/money/ads"], a[href="/admin/political-ads"]'),
      ).toHaveCount(0);
    }
    await page.goto('/money');
    await expect(
      page.getByRole('heading', { name: 'Campaign finance and lobbying', exact: true }),
    ).toBeVisible();
    if (admin) {
      await page.getByRole('button', { name: /account panel/i }).click();
      await expect(page.getByRole('link', { name: 'Users', exact: true })).toBeVisible();
    }
    await expect(page.locator('a[href^="/money/ads"], a[href="/admin/political-ads"]')).toHaveCount(
      0,
    );
    expect(recordRequests).toEqual([]);
  });
}
