import { describe, expect, it, vi } from 'vitest';

import { accessFromStatus, checkAccess } from '../api/client';

describe('access answers', () => {
  it.each([
    [200, 'granted'],
    [401, 'signed-out'],
    [403, 'no-access'],
    [503, 'unavailable'],
    [500, 'unavailable'],
  ] as const)('reads HTTP %i as %s', (status, state) => {
    expect(accessFromStatus(status)).toBe(state);
  });

  it('asks with the bearer token and never from a cache', async () => {
    const fetcher = vi.fn(async () => Response.json({ data: { allowed: true, can_edit: true } }));
    expect(await checkAccess('https://api.example.test', 'token-1', fetcher)).toEqual({
      status: 'granted',
      canEdit: true,
    });
    expect(fetcher).toHaveBeenCalledWith(
      'https://api.example.test/api/v1/finance/access',
      expect.objectContaining({
        headers: { Authorization: 'Bearer token-1' },
        cache: 'no-store',
        signal: expect.any(AbortSignal),
      }),
    );
  });

  it('grants editing only when the server confirms it', async () => {
    for (const can_edit of [false, undefined, 'yes']) {
      const fetcher = vi.fn(async () => Response.json({ data: { allowed: true, can_edit } }));
      expect(await checkAccess('https://api.example.test', 'token-1', fetcher)).toEqual({
        status: 'granted',
        canEdit: false,
      });
    }
  });
  it('reads a network failure as unavailable, never as no access', async () => {
    const fetcher = vi.fn(async () => {
      throw new TypeError('offline');
    });
    expect(await checkAccess('https://api.example.test', 'token-1', fetcher)).toEqual({
      status: 'unavailable',
      canEdit: false,
    });
  });
});
