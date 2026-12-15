// @vitest-environment node
import { readFileSync } from 'node:fs';
import { expect, it } from 'vitest';

function sources(name: string) {
  const config = JSON.parse(readFileSync(new URL('../../vercel.json', import.meta.url), 'utf8'));
  const policy = config.headers[0].headers.find(
    (header: { key: string }) => header.key === 'Content-Security-Policy',
  ).value as string;
  return policy
    .split(';')
    .find((directive) => directive.trim().startsWith(name + ' '))
    ?.trim()
    .split(/\s+/)
    .slice(1);
}

it('permits private Blob images without opening other image origins', () => {
  expect(sources('img-src')).toEqual(["'self'", 'data:', 'blob:']);
});

it('allows admin video previews only from the signed policy ad storage origin', () => {
  expect(sources('media-src')).toEqual(['https://naakzorbkqqgbsreulqi.supabase.co']);
});
