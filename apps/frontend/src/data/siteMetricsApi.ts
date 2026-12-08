// These reads belong to the lazily loaded metrics screens, not every page.
import { apiRequest } from './api';
import type { SiteMetricRecordTotals } from '../lib/traffic';
import { isDataStatus, type DataStatus } from '../lib/leadershipMetrics';

interface DetailResponse<T> {
  data: T;
}

export async function getSiteMetricRecordTotalsFromApi(
  accessToken: string,
): Promise<SiteMetricRecordTotals> {
  const response = await apiRequest<DetailResponse<SiteMetricRecordTotals>>(
    '/site-metrics?version=2',
    { cache: 'no-store' },
    accessToken,
  );
  return response.data;
}

export async function getDataStatusFromApi(
  accessToken: string,
  signal?: AbortSignal,
): Promise<DataStatus> {
  const response = await apiRequest<unknown>(
    '/admin/site-metrics?version=3',
    { method: 'GET', cache: 'no-store', signal },
    accessToken,
  );
  if (!isDataStatus(response)) throw new Error('Data status is unavailable.');
  return response;
}
