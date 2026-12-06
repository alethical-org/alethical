import { afterEach, expect, it, vi } from 'vitest';
import { prepareEvidenceSet } from '../workspace/bulkEvidence';

const context = {
  question: 'Who paid?',
  scope: { kind: 'research' },
  trail: [],
  position: '/research',
};
const response = (status: string, error: string | null = null) =>
  new Response(JSON.stringify({ data: { id: 'frozen', status, error } }), { status: 200 });
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it('prepares the complete filter once and polls only its private ID until ready', async () => {
  vi.useFakeTimers();
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(response('pending'))
    .mockResolvedValueOnce(response('ready'));
  vi.stubGlobal('fetch', fetcher);
  const prepared = prepareEvidenceSet('https://records.example', 'named-user', context, 'held-v1');
  await vi.advanceTimersByTimeAsync(700);
  expect(await prepared).toBe('frozen');
  expect(fetcher.mock.calls[0][0]).toBe(
    'https://records.example/api/v1/finance/workspace/evidence-sets',
  );
  expect(JSON.parse(fetcher.mock.calls[0][1].body)).toMatchObject({
    context,
    source_version: 'held-v1',
  });
  expect(fetcher.mock.calls[1][0]).toMatch(/\/evidence-sets\/frozen$/);
  expect(fetcher.mock.calls[1][1].headers.Authorization).toBe('Bearer named-user');
});

it('cancelling the picker stops polling without writing a report', async () => {
  vi.useFakeTimers();
  const fetcher = vi.fn().mockResolvedValueOnce(response('pending'));
  vi.stubGlobal('fetch', fetcher);
  const controller = new AbortController();
  const promise = prepareEvidenceSet('', 'named-user', context, 'v1', controller.signal);
  const failure = expect(promise).rejects.toMatchObject({ name: 'AbortError' });
  await vi.advanceTimersByTimeAsync(20);
  controller.abort();
  await failure;
  await vi.advanceTimersByTimeAsync(8000);
  expect(fetcher).toHaveBeenCalledTimes(1);
});

it('returns a failed source qualification so the user can retry', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response('failed', 'Source changed')));
  await expect(prepareEvidenceSet('', 'named-user', context, 'v1')).rejects.toThrow(
    'Source changed',
  );
});
