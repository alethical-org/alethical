import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

import { clearReadCache } from '../api/read';
import { RecordLookup } from '../search/RecordLookup';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

vi.mock('../auth/session', () => ({
  useResearchSession: () => ({
    apiBaseUrl: 'https://api.test',
    accessToken: 'test-token',
    userId: 'test-reader',
  }),
}));

const chamber = {
  name: 'Minnesota Chamber of Commerce',
  path: '/lobbying/principals/444',
  type: 'Organization',
  roles: [],
};
const matching = { confirmed: [chamber], printed: [], more: false, partial: false };
const empty = { ...matching, confirmed: [] };

function response(data: unknown) {
  return new Response(JSON.stringify({ data }));
}

let container: HTMLDivElement;
let root: Root;

beforeEach(() => {
  clearReadCache();
  container = document.createElement('div');
  document.body.append(container);
  root = createRoot(container);
  vi.stubGlobal('scrollTo', vi.fn());
});

afterEach(async () => {
  await act(async () => root.unmount());
  container.remove();
  vi.unstubAllGlobals();
});

async function render(path: string) {
  window.history.replaceState(null, '', path);
  await act(async () => root.render(<RecordLookup />));
}

async function submit(query: string) {
  const input = container.querySelector('input')!;
  await act(async () => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, query);
    input.dispatchEvent(new Event('input', { bubbles: true }));
  });
  await act(async () =>
    input.form!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })),
  );
}

it('shows a retry when the lookup route could not be found', async () => {
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(new Response(null, { status: 404 }))
    .mockResolvedValueOnce(response(matching));
  vi.stubGlobal('fetch', fetcher);
  await render('/search?q=Chamber');

  const alert = container.querySelector('[role="alert"]');
  expect(alert).not.toBeNull();
  expect(container.textContent).not.toContain('No matching records');
  await act(async () => alert!.querySelector('button')!.click());
  expect(container.textContent).toContain(chamber.name);
  expect(fetcher).toHaveBeenCalledTimes(2);
});

it.each([
  ['missing result group', { confirmed: [] }],
  ['missing hit', { ...matching, confirmed: [null] }],
  ['missing role list', { ...matching, confirmed: [{ ...chamber, roles: null }] }],
])('retains prior results when a lookup returns a %s', async (_label, malformed) => {
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(response(matching))
    .mockResolvedValueOnce(response(malformed))
    .mockResolvedValueOnce(response(empty));
  vi.stubGlobal('fetch', fetcher);
  await render('/search?q=Chamber');
  await submit('Other');

  const alert = container.querySelector('[role="alert"]');
  expect(alert).not.toBeNull();
  expect(container.textContent).toContain(chamber.name);
  expect(container.textContent).toContain('Showing results for Chamber');
  await act(async () => alert!.querySelector('button')!.click());
  expect(container.textContent).toContain('No matching records');
  expect(container.textContent).not.toContain(chamber.name);
});

it('returns to the query and parent page that produced a retained result', async () => {
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValueOnce(response(matching))
      .mockResolvedValueOnce(new Response(null, { status: 500 })),
  );
  await render('/search?q=Chamber&from=%2Fhome');
  await submit('Other');

  const row = container.querySelector<HTMLAnchorElement>('[data-return-key]')!;
  expect(row.textContent).toBe(chamber.name);
  expect(new URL(row.href).searchParams.get('from')).toBe('/search?q=Chamber&from=%2Fhome');
});
