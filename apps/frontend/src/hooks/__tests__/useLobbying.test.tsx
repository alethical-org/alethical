// @vitest-environment jsdom
import { act, type ReactNode } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, describe, expect, it, vi } from 'vitest';

vi.hoisted(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
});
const request = vi.hoisted(() => vi.fn());
const saving = vi.hoisted(() => ({ value: true }));
vi.mock('../../lib/dataSaving', () => ({ readerIsSavingData: () => saving.value }));
vi.mock('../../data/api', () => ({ publicApiRequest: request }));

import {
  getLobbyingLobbyist,
  getLobbyingLobbyists,
  getLobbyingPrincipal,
  getLobbyingPrincipals,
  getLobbyingSummary,
} from '../../data/lobbying';
import legacy from '../../data/__tests__/fixtures/lobbying-live.json';
const live = {
  ...legacy,
  lobbyists_page_2: { ...legacy.lobbyists_page_2, scope: 'filing', sort: 'documented' },
  principals_page_2: { ...legacy.principals_page_2, scope: 'all', sort: 'name' },
};
import { lobbyingSummaryQueryKey } from '../../lib/lobbyingTypes';
import { renderPageData, resetSeededPayloadsForTests } from '../../lib/pageData';
import { useLobbyingLobbyist, useLobbyingLobbyists, useLobbyingSummary } from '../useLobbying';

let root: Root | undefined;
let client: QueryClient | undefined;
function mount(probe: () => ReactNode) {
  const host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
  client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 60_000 } } });
  function Probe() {
    return probe();
  }
  act(() =>
    root!.render(
      <QueryClientProvider client={client!}>
        <Probe />
      </QueryClientProvider>,
    ),
  );
  return () =>
    act(() =>
      root!.render(
        <QueryClientProvider client={client!}>
          <Probe />
        </QueryClientProvider>,
      ),
    );
}
async function settle() {
  for (let n = 0; n < 3; n += 1)
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 0));
    });
}
afterEach(() => {
  act(() => root?.unmount());
  root = undefined;
  client?.clear();
  document.body.innerHTML = '';
  resetSeededPayloadsForTests();
  request.mockReset();
  saving.value = true;
});

describe('the lobbying source reads', () => {
  it('preserves the real source fields, zero, null and separate payment copy date', async () => {
    request.mockResolvedValueOnce({ data: live.summary });
    expect(await getLobbyingSummary()).toEqual(live.summary);
    request.mockResolvedValueOnce({ data: live.principal });
    const principal = await getLobbyingPrincipal(2263);
    expect(principal).toEqual(live.principal);
    expect(principal.spending.rows[0].puc_lobbying_amount).toBe('0.0000');
    request.mockResolvedValueOnce({ data: live.absent });
    const absent = await getLobbyingLobbyist('999999999');
    expect(absent).toEqual(live.absent);
    expect(absent.name).toBeNull();
    expect(absent.contributions.copied_at).not.toBe(absent.copied_at);
    expect(request.mock.calls.map(([path]) => path)).toEqual([
      '/lobbying/summary',
      '/lobbying/principals/2263',
      '/lobbying/lobbyists/999999999?scope=filing',
    ]);
  });

  it('rejects stale single-year responses from a server ignoring scope', async () => {
    request.mockResolvedValueOnce({ data: legacy.principals_page_2 });
    await expect(getLobbyingPrincipals()).rejects.toThrow('Spending results');
    request.mockResolvedValueOnce({ data: legacy.lobbyists_page_2 });
    await expect(getLobbyingLobbyists()).rejects.toThrow('Filing-year giving');
  });

  it('rejects an unrelated annual response before caching it', async () => {
    request.mockResolvedValueOnce({
      data: { ...live.principals_page_2, scope: undefined, year: 2024 },
    });
    await expect(getLobbyingPrincipals({ page: 2, year: 2025 })).rejects.toThrow('do not match');
    request.mockResolvedValueOnce({
      data: { ...live.lobbyists_page_2, donations: { year: 2025 } },
    });
    await expect(getLobbyingLobbyists({ page: 2 })).rejects.toThrow('do not match');
  });

  it('requests numbered pages of 50 and preserves the typed filter', async () => {
    request.mockResolvedValueOnce({ data: live.lobbyists_page_2 });
    expect(await getLobbyingLobbyists({ page: 2 })).toEqual(live.lobbyists_page_2);
    expect(request.mock.calls[0][0]).toBe(
      '/lobbying/lobbyists?limit=50&offset=50&sort=documented&scope=filing',
    );
    request.mockResolvedValueOnce({ data: { ...live.principals_page_2, q: 'A & B' } });
    await getLobbyingPrincipals({ page: 2, q: ' A & B ' });
    expect(request.mock.calls[1][0]).toBe(
      '/lobbying/principals?limit=50&offset=50&q=A+%26+B&scope=all&sort=name',
    );
  });

  it('requests year and dollar order and gives each combination its own cached result', async () => {
    let year = 2025;
    let sort: 'donations_desc' | 'donations_asc' = 'donations_desc';
    let current: unknown;
    request.mockResolvedValueOnce({
      data: { ...live.lobbyists_page_2, requested_year: year, sort, q: 'Ann' },
    });
    const rerender = mount(() => {
      current = useLobbyingLobbyists({ year, sort, q: 'Ann', page: 2 }).data;
      return null;
    });
    await settle();
    // The order is always stated in the request, whatever the API's own default is.
    expect(request.mock.calls[0][0]).toBe(
      '/lobbying/lobbyists?limit=50&offset=50&q=Ann&year=2025&sort=donations_desc&scope=filing',
    );
    request.mockImplementation(() => new Promise(() => {}));
    year = 2024;
    rerender();
    await settle();
    expect(current).toBeUndefined();
    const signal = request.mock.calls[1][1] as AbortSignal;
    sort = 'donations_asc';
    rerender();
    await settle();
    expect(signal.aborted).toBe(true);
    expect(request.mock.calls[2][0]).toContain('year=2024&sort=donations_asc');
  });

  it('keeps a failed read as an error, never as an empty source', async () => {
    request.mockRejectedValue(new Error('read failed'));
    await expect(getLobbyingSummary()).rejects.toThrow('read failed');
    request.mockResolvedValue({ data: {} });
    await expect(getLobbyingSummary()).rejects.toThrow('incomplete');
  });

  it('uses the unchanged first-response seed without a second read', () => {
    document.body.innerHTML = renderPageData([
      { key: lobbyingSummaryQueryKey(), payload: { data: live.summary } },
    ]);
    let data: unknown;
    mount(() => {
      data = useLobbyingSummary().data;
      return null;
    });
    expect(data).toEqual(live.summary);
    expect(request).not.toHaveBeenCalled();
  });

  it('reads a lobbyist when the panel opens, preserving a leading-zero number', async () => {
    request.mockResolvedValue({ data: live.absent });
    let enabled = false;
    const rerender = mount(() => {
      useLobbyingLobbyist('0141', enabled);
      return null;
    });
    expect(request).not.toHaveBeenCalled();
    enabled = true;
    rerender();
    await settle();
    expect(request.mock.calls[0][0]).toBe('/lobbying/lobbyists/0141?scope=filing');
    expect(request.mock.calls[0][1]).toBeInstanceOf(AbortSignal);
  });

  it('clears the former list when its page changes and cancels an abandoned read', async () => {
    let page = 1;
    let current: unknown;
    const first = { ...live.lobbyists_page_2, offset: 0 };
    request.mockResolvedValueOnce({ data: first });
    const rerender = mount(() => {
      current = useLobbyingLobbyists({ page }).data;
      return null;
    });
    await settle();
    expect(current).toEqual(first);
    request.mockImplementation(() => new Promise(() => {}));
    page = 2;
    rerender();
    await settle();
    expect(current).toBeUndefined();
    const signal = request.mock.calls[1][1] as AbortSignal;
    page = 3;
    rerender();
    await settle();
    expect(signal.aborted).toBe(true);
  });
});

describe('next lobbyist page preparation', () => {
  it('warms just one next page and reuses it without another requested read', async () => {
    saving.value = false;
    const first = { ...live.lobbyists_page_2, offset: 0, has_more: true };
    const second = { ...live.lobbyists_page_2, has_more: false };
    request.mockResolvedValueOnce({ data: first }).mockResolvedValueOnce({ data: second });
    let page = 1;
    let current: unknown;
    const rerender = mount(() => {
      current = useLobbyingLobbyists({ page }).data;
      return null;
    });
    await settle();
    expect(request).toHaveBeenCalledTimes(2);
    expect(request.mock.calls[1][0]).toContain('offset=50');
    page = 2;
    rerender();
    expect(current).toEqual(second);
    await settle();
    expect(request).toHaveBeenCalledTimes(2);
    page = 1;
    rerender();
    expect(current).toEqual(first);
    await settle();
    expect(request).toHaveBeenCalledTimes(2);
  });

  it('prepares only the selected year for Next', async () => {
    saving.value = false;
    const first = {
      ...live.lobbyists_page_2,
      offset: 0,
      has_more: true,
      requested_year: 2025,
      donations: { year: 2025 },
    };
    const second = { ...first, offset: 50, has_more: false, requested_year: 2025 };
    request.mockResolvedValueOnce({ data: first }).mockResolvedValueOnce({ data: second });
    let options: { page?: number; year?: number } = { year: 2025 };
    let current: unknown;
    const rerender = mount(() => {
      current = useLobbyingLobbyists(options).data;
      return null;
    });
    await settle();
    expect(request.mock.calls[1][0]).toContain('offset=50&year=2025');
    options = { page: 2, year: 2025 };
    rerender();
    expect(current).toEqual(second);
    await settle();
    expect(request).toHaveBeenCalledTimes(2);
  });

  it('does not prepare more pages for a reader saving data', async () => {
    request.mockResolvedValue({ data: { ...live.lobbyists_page_2, offset: 0, has_more: true } });
    mount(() => {
      useLobbyingLobbyists();
      return null;
    });
    await settle();
    expect(request).toHaveBeenCalledTimes(1);
  });
});
