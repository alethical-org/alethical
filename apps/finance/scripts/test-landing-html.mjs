import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { JSDOM } from 'jsdom';
import { landingDocument } from './render-landing.mjs';

test('only the configured public root serves readable content before JavaScript', async () => {
  const shell = await readFile('dist/index.html', 'utf8');
  const routes = JSON.parse(await readFile('vercel.json', 'utf8')).rewrites;
  assert.deepEqual(
    routes.filter((route) => route.destination === '/public-landing.html'),
    [{ source: '/', destination: '/public-landing.html' }],
  );
  assert.equal(routes[0].source, '/');
  assert.equal(routes.at(-1).destination, '/index.html');
  assert.equal(new JSDOM(shell).window.document.querySelector('#root').childElementCount, 0);
  assert.equal(await landingDocument(shell, {}), shell);
  const html = await landingDocument(shell, {
    VITE_API_BASE_URL: 'https://api.example.test',
    VITE_SUPABASE_URL: 'https://auth.example.test',
    VITE_SUPABASE_PUBLISHABLE_KEY: 'fixture',
  });
  const doc = new JSDOM(html).window.document;
  assert.equal(doc.querySelectorAll('h1').length, 1);
  assert.equal(
    doc.querySelector('.lp-demo').getAttribute('href'),
    'https://www.alethical.com/about/contact?purpose=alethical-ai',
  );
  assert.ok(doc.querySelector('a[href="/sign-in"]'));
  assert.ok(doc.querySelector('a[href="/investors"]'));
  assert.ok(doc.querySelector('[data-node]'));
  assert.equal(doc.querySelectorAll('[style]').length, 0, 'the site blocks inline styles');
  assert.equal(
    doc.querySelectorAll('.lp-figure-value').length,
    0,
    'figures come from the live API',
  );
});
