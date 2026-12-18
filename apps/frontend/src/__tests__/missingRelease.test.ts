import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { expect, it } from 'vitest';

it('keeps missing release files out of the browser cache', async () => {
  const config = JSON.parse(readFileSync(resolve(__dirname, '../../../../vercel.json'), 'utf8'));
  expect(config.rewrites).toContainEqual({
    source: '/_expo/static/js/web/:file.js',
    destination: '/api/missing-release',
  });
  const { default: missingRelease } = await import('../../../../api/missing-release');
  const headers = new Map<string, string>();
  let status = 0;
  let ended = false;
  missingRelease(
    {},
    {
      setHeader: (key: string, value: string) => headers.set(key, value),
      status(code: number) {
        status = code;
        return this;
      },
      end() {
        ended = true;
      },
    },
  );
  expect(status).toBe(404);
  expect(headers.get('Cache-Control')).toBe('no-store');
  expect(ended).toBe(true);
});
