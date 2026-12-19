import { afterEach, describe, expect, it, vi } from 'vitest';

import { apiGet, apiPath, BUSY_RETRIES, MAX_CONCURRENT_READS } from '../api/read';

afterEach(() => vi.useRealTimers());

const ok = () => new Response(JSON.stringify({ data: { fine: true } }), { status: 200 });

describe('apiGet', () => {
  it('sends the account token only to Alethical.AI routes', async () => {
    const fetcher = vi.fn(async (_url: RequestInfo | URL, _init?: RequestInit) => ok());
    await apiGet('https://api.test', 'finance/access', 'token-1', fetcher);
    await apiGet('https://api.test', 'bills/1', 'token-1', fetcher);
    const headers = fetcher.mock.calls.map(([, init]) => init?.headers);
    expect(headers[0]).toEqual({ Authorization: 'Bearer token-1' });
    expect(headers[1]).toEqual({});
  });

  it('runs at most 4 reads at once and queues the rest', async () => {
    let active = 0;
    let peak = 0;
    const release: Array<() => void> = [];
    const fetcher = vi.fn(
      () =>
        new Promise<Response>((resolve) => {
          active += 1;
          peak = Math.max(peak, active);
          release.push(() => {
            active -= 1;
            resolve(ok());
          });
        }),
    );
    const reads = Array.from({ length: 10 }, (_, index) =>
      apiGet('https://api.test', `bills/${index}`, null, fetcher),
    );
    for (let step = 0; step < 40 && release.length + fetcher.mock.calls.length < 20; step += 1) {
      await Promise.resolve();
      release.shift()?.();
    }
    while (release.length || fetcher.mock.calls.length < 10) {
      await new Promise((resolve) => setTimeout(resolve, 0));
      release.shift()?.();
    }
    await Promise.all(reads);
    expect(peak).toBe(MAX_CONCURRENT_READS);
    expect(fetcher).toHaveBeenCalledTimes(10);
  });

  it('keeps a read slot until a streamed response body finishes', async () => {
    const bodies = Array.from({ length: MAX_CONCURRENT_READS + 1 }, () => {
      let finish!: () => void;
      const body = new ReadableStream<Uint8Array>({
        start(controller) {
          finish = () => {
            controller.enqueue(new TextEncoder().encode('{"data":{"fine":true}}'));
            controller.close();
          };
        },
      });
      return { body, finish };
    });
    let next = 0;
    const fetcher = vi.fn(async () => new Response(bodies[next++].body));
    const reads = bodies.map((_, index) =>
      apiGet('https://api.test', `bills/${index}`, null, fetcher),
    );
    await new Promise((resolve) => setTimeout(resolve, 0));
    const begunBeforeBodiesFinish = fetcher.mock.calls.length;
    for (const body of bodies) body.finish();
    const results = await Promise.all(reads);
    expect(begunBeforeBodiesFinish).toBe(MAX_CONCURRENT_READS);
    expect(results.every((result) => result.state === 'ok')).toBe(true);
  });

  it('removes an aborted queued read without waiting for or using a slot', async () => {
    const release: Array<() => void> = [];
    const fetcher = vi.fn(
      () => new Promise<Response>((resolve) => release.push(() => resolve(ok()))),
    );
    const active = Array.from({ length: MAX_CONCURRENT_READS }, (_, index) =>
      apiGet('https://api.test', `bills/${index}`, null, fetcher),
    );
    const controller = new AbortController();
    const queued = apiGet(
      'https://api.test',
      'finance/suggestions?q=old',
      'token',
      fetcher,
      controller.signal,
    );
    let settled = false;
    void queued.then(() => {
      settled = true;
    });
    controller.abort();
    for (let i = 0; i < 8; i++) await Promise.resolve();
    const canceledBeforeRelease = settled;
    for (let i = 0; i < 20; i++) {
      release.shift()?.();
      await Promise.resolve();
    }
    await Promise.all([...active, queued]);
    expect(canceledBeforeRelease).toBe(true);
    expect(fetcher).toHaveBeenCalledTimes(MAX_CONCURRENT_READS);
  });

  it('retries the server’s busy answer after its wait, and fails any other 503 at once', async () => {
    vi.useFakeTimers();
    const busy = () => new Response(null, { status: 503, headers: { 'Retry-After': '1' } });
    const fetcher = vi.fn().mockResolvedValueOnce(busy()).mockResolvedValueOnce(ok());
    const pending = apiGet('https://api.test', 'bills/1', null, fetcher);
    await vi.advanceTimersByTimeAsync(1000);
    await expect(pending).resolves.toEqual({ state: 'ok', data: { fine: true }, page: null });

    const plain = vi.fn(async () => new Response(null, { status: 503 }));
    await expect(apiGet('https://api.test', 'bills/1', null, plain)).resolves.toEqual({
      state: 'failed',
    });
    expect(plain).toHaveBeenCalledTimes(1);
  });

  it('marks a failure busy only when the server stays busy through every retry', async () => {
    vi.useFakeTimers();
    const busy = vi.fn(
      async () => new Response(null, { status: 503, headers: { 'Retry-After': '1' } }),
    );
    const pending = apiGet('https://api.test', 'bills/1', null, busy);
    await vi.advanceTimersByTimeAsync(5000);
    await expect(pending).resolves.toEqual({ state: 'failed', busy: true });
    expect(busy).toHaveBeenCalledTimes(BUSY_RETRIES + 1);
  });
});

describe('apiPath', () => {
  it('encodes each part and keeps only the query values given', () => {
    expect(apiPath(['committees', 'A/B', 'payments'], { year: 2026, sort: '', page: null })).toBe(
      'committees/A%2FB/payments?year=2026',
    );
  });
});
