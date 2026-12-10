import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

// react-native-svg's CSS helper is the only consumer of css-select, and the
// web export does not include it. The 8.x override is ES-module only, so prove
// css-select still loads it through both of its entry points and that the
// fixed parser behaviour is installed.
const require = createRequire(import.meta.url);
const svgRequire = createRequire(require.resolve('react-native-svg/package.json'));
const selectRequire = createRequire(svgRequire.resolve('css-select'));
assert.equal(selectRequire('css-what/package.json').version, '8.1.0');

const cssWhat = await import(pathToFileURL(selectRequire.resolve('css-what')).href);
const depth = 20000;
const deep = `${':not('.repeat(depth)}a${')'.repeat(depth)}`;
// GHSA-2xp8-p559-r942 and GHSA-9j36-46c5-8qff: deep nesting overflowed the stack.
assert.equal(cssWhat.stringify(cssWhat.parse(deep)), deep);
// GHSA-4x64-245j-54h4: structural delimiters are rejected or re-emitted escaped.
assert.throws(() => cssWhat.parse('a{}'), /Unmatched selector/);
assert.equal(cssWhat.stringify(cssWhat.parse('a;b')), 'a\\;b');

const { Document, Element } = selectRequire('domhandler');
function tree() {
  const first = new Element('rect', { class: 'a' });
  const second = new Element('rect', { class: 'b' });
  const group = new Element('g', { id: 'g' }, [first, second]);
  const svg = new Element('svg', {}, [group]);
  for (const [parent, children] of [
    [group, [first, second]],
    [svg, [group]],
  ]) {
    children.forEach((child, index) => {
      child.parent = parent;
      child.prev = children[index - 1] ?? null;
      child.next = children[index + 1] ?? null;
    });
  }
  const document = new Document([svg]);
  svg.parent = document;
  return { document, first, second };
}

const commonJs = selectRequire('css-select');
const esm = await import(
  pathToFileURL(svgRequire.resolve('css-select').replace(/lib[\\/]index\.js$/, 'lib/esm/index.js'))
    .href
);
for (const [name, cssSelect] of [
  ['CommonJS', commonJs],
  ['ES module', esm],
]) {
  const { document, first, second } = tree();
  assert.deepEqual(cssSelect.selectAll('#g > rect', document), [first, second], name);
  assert.deepEqual(cssSelect.selectAll('rect.a + rect:not(.a)', document), [second], name);
  assert.equal(cssSelect.selectOne('svg rect[class^="b"]', document), second, name);
  assert.equal(cssSelect.is(first, 'g > rect:first-child'), true, name);
}

console.log(
  'css-what 8.1.0 loads through css-select 5.2.2 (CommonJS and ES module) with iterative nesting and escaped delimiters.',
);
