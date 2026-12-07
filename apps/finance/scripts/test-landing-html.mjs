import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { JSDOM } from 'jsdom';
import { loadEnv } from 'vite';
import { landingDocument } from './render-landing.mjs';

test('only the configured public root serves readable content before JavaScript', async () => {
  const shell = await readFile('dist/app-shell.html', 'utf8');
  const root = await readFile('dist/index.html', 'utf8');
  const [fallback] = JSON.parse(await readFile('vercel.json', 'utf8')).rewrites;
  const matches = new RegExp(`^${fallback.source}$`);
  assert.equal(fallback.destination, '/app-shell.html');
  for (const path of ['/home', '/research/bills', '/reports', '/sign-in']) {
    assert.ok(matches.test(path), path);
  }
  for (const path of ['/', '/robots.txt', '/favicon.ico', '/assets/app.js']) {
    assert.equal(matches.test(path), false, path);
  }
  for (const page of [root, shell]) {
    const icon = new JSDOM(page).window.document.querySelector('link[rel="icon"]');
    assert.equal(icon?.getAttribute('href'), '/favicon.ico');
  }
  const icon = await readFile('dist/favicon.ico');
  assert.equal(icon.readUInt16LE(2), 1, 'Windows icon file');
  assert.equal(icon.readUInt16LE(4), 3, '3 icon sizes');
  for (const [index, size] of [16, 32, 48].entries()) {
    const entry = 6 + 16 * index;
    const offset = icon.readUInt32LE(entry + 12);
    assert.equal(icon[entry], size);
    assert.equal(icon[entry + 1], size);
    assert.equal(icon.subarray(offset, offset + 8).toString('hex'), '89504e470d0a1a0a');
    assert.equal(icon.readUInt32BE(offset + 16), size, 'PNG width matches its icon entry');
    assert.equal(icon.readUInt32BE(offset + 20), size, 'PNG height matches its icon entry');
  }
  assert.equal(root, await landingDocument(shell, loadEnv('production', process.cwd(), 'VITE_')));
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
  assert.equal(doc.querySelector('a[href="/investors"]'), null);
  assert.doesNotMatch(doc.body.textContent, /investor/i);
  assert.ok(doc.querySelector('[data-node]'));
  assert.equal(doc.querySelectorAll('[style]').length, 0, 'the site blocks inline styles');
  assert.equal(
    doc.querySelectorAll('.lp-figure-value').length,
    0,
    'figures come from the live API',
  );
});
