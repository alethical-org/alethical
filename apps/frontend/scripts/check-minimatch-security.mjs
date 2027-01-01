import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const require = createRequire(import.meta.url);
const root = join(dirname(fileURLToPath(import.meta.url)), '../../..');
// The published release includes the fixes for GHSA-g3hv-75wg-m249,
// GHSA-c859-jr93-m5j4 and GHSA-3924-r96c-gp9w. Check the registry archive
// binding and both the new minified defaults and the raw module entries.
const expectedVersion = '11.0.26';
const integrity =
  'sha512-WI2868MTC3bkfoY/6xWsokxhcQe6vELiVHGqdC2u2d1trdIbSk3+fX9gVBkY84RXBP1zVntpcqySanCH9LzhJA==';
const fileHashes = {
  'dist/esm/index.min.js': '9868f77e14a82861720e43d3aedb700756a683c6686a2ee3b098ee6c68dd0c8c',
  'dist/commonjs/index.min.js': '372a56f3acd7f574d1db24610bc32c07990d90de8c37d74707b6b3a07bd06767',
  'dist/esm/index.js': 'a34ce663f4f0a066795c00f32dcdc9de83f060e20d4e33be8c57b87c8a0a14e7',
  'dist/commonjs/index.js': '48cc86c6b461a027dbb9e58b2f9d198dceca31c41d79a9e3ef31cc66496433e6',
};
const sha256 = (bytes) => createHash('sha256').update(bytes).digest('hex');

assert.doesNotMatch(
  readFileSync(join(root, 'pnpm-workspace.yaml'), 'utf8'),
  /^  ['"]?minimatch(?:@[^:]+)?['"]?: patches\//m,
  'minimatch must use the unpatched published release',
);
const lock = readFileSync(join(root, 'pnpm-lock.yaml'), 'utf8');
assert.doesNotMatch(lock, /^  minimatch@[^:]+:\n    hash: /m);
assert.ok(
  lock.includes(`\n  minimatch@${expectedVersion}:\n    resolution: {integrity: ${integrity}}\n`),
  'The lockfile must bind the reviewed minimatch release',
);

// Resolve the minimatch package through the glob copy Expo's command-line tool
// depends on, which is the reported dependency path. glob's unminified entries
// and Expo's fingerprint tool load this package.
const expoRequire = createRequire(require.resolve('@expo/cli/package.json'));
const globRequire = createRequire(expoRequire.resolve('glob/package.json'));
const minimatchDirectory = dirname(globRequire.resolve('minimatch/package.json'));
assert.equal(
  JSON.parse(readFileSync(join(minimatchDirectory, 'package.json'), 'utf8')).version,
  expectedVersion,
);
const format = process.features.require_module ? 'esm' : 'commonjs';
const defaultEntry = join(minimatchDirectory, 'dist', format, 'index.min.js');
assert.equal(globRequire.resolve('minimatch'), defaultEntry);
const fingerprintRequire = createRequire(expoRequire.resolve('@expo/fingerprint/package.json'));
assert.equal(
  fingerprintRequire.resolve('minimatch'),
  defaultEntry,
  "Expo's fingerprint tool must load the same published copy",
);
for (const [file, hash] of Object.entries(fileHashes)) {
  assert.equal(sha256(readFileSync(join(minimatchDirectory, file))), hash, file);
}

// Each probe runs in a child process that a timeout bounds, so a hostile
// pattern that hangs fails the check rather than the gate.
const probe = String.raw`
  const { Minimatch, minimatch, escape } = require(process.argv[1]);
  const outcome = (build) => {
    const start = performance.now();
    try {
      const value = build();
      return { value, ms: Math.round(performance.now() - start) };
    } catch (error) {
      return { error: error.constructor.name + ': ' + error.message, ms: Math.round(performance.now() - start) };
    }
  };
  // GHSA-3924-r96c-gp9w: one caller's own "__proto__" key must not change the
  // cached matcher a later caller with no options gets for the same pattern.
  // Repaired, that key is a plain option name, so it sets nothing for anyone.
  const smuggled = JSON.parse('{"__proto__":{"nocase":true}}');
  const poison = [
    minimatch('FOO-CACHE.TXT', 'foo-cache.txt', smuggled),
    minimatch('FOO-CACHE.TXT', 'foo-cache.txt'),
    minimatch('FOO-CACHE.TXT', 'foo-cache.txt', {}),
    minimatch('FOO-CACHE.TXT', 'foo-cache.txt', { nocase: true }),
    minimatch('FOO-CACHE.TXT', 'foo-cache.txt'),
    minimatch('foo-cache.txt', 'foo-cache.txt'),
  ];
  // GHSA-g3hv-75wg-m249: each "**/.." segment doubles the pattern set at
  // optimizationLevel 2; the fixed release refuses past braceExpandMax at once.
  const hostile = '**/../a/b/'.repeat(15) + 'c';
  const large = outcome(() => new Minimatch(hostile, { optimizationLevel: 2 }).set.length);
  const capped = outcome(
    () => new Minimatch('**/../a/b/'.repeat(12) + 'c', { optimizationLevel: 2, braceExpandMax: 2000 }).set.length,
  );
  const small = new Minimatch('**/../a/b/c', { optimizationLevel: 2 });
  // GHSA-c859-jr93-m5j4: escape() output matches only its literal input.
  const literal = (text, others, options = {}) =>
    [minimatch(text, escape(text, options), options)].concat(
      others.map((other) => minimatch(other, escape(text, options), options)),
    );
  // Expo's fingerprint tool builds Minimatch objects and reads match, negate
  // and pattern.
  const ignore = ['**/node_modules/**', '!keep/**', 'ios/build/'].map(
    (pattern) => new Minimatch(pattern, { dot: true }),
  );
  console.log(JSON.stringify({
    poison,
    large,
    capped,
    smallParts: small.globParts.length,
    smallMatches: small.match('a/b/c'),
    escape: [
      literal('!secret.txt', ['passwd']),
      literal('#notes.md', ['other.md']),
      literal('x\\*.js', ['x\\anything.js']),
      [minimatch('x\\*.js', escape('x\\*') + '.{js,ts}'), minimatch('x\\other.js', escape('x\\*') + '.{js,ts}')],
    ],
    plain: [
      minimatch('src/x.js', 'src/*.js', { optimizationLevel: 2 }),
      minimatch('src/y.ts', 'src/*.js', { optimizationLevel: 2 }),
      minimatch('a/b/c', '**/../a/b/c', { optimizationLevel: 2 }),
      minimatch('deep/x/y/z.js', '**/*.js'),
      minimatch('lib/a.js', '{lib,src}/*.js'),
      minimatch('other/a.js', '{lib,src}/*.js'),
    ],
    fingerprint: ignore.map((m) => [m.pattern, m.negate, m.match('a/node_modules/b.js'), m.match('keep/x')]),
  }));
`;
for (const label of Object.keys(fileHashes)) {
  const entry = join(minimatchDirectory, label);
  const result = spawnSync(
    process.execPath,
    label.startsWith('dist/esm/')
      ? [
          '--input-type=module',
          '--eval',
          `const { Minimatch, minimatch, escape } = await import(process.argv[1]);\n${probe.replace(/^.*require\(process\.argv\[1\]\);$/m, '')}`,
          '--',
          pathToFileURL(entry).href,
        ]
      : ['--eval', probe, '--', entry],
    { encoding: 'utf8', timeout: 10000 },
  );
  assert.equal(result.error, undefined, `${label}: the probe must finish, rather than time out`);
  assert.equal(result.status, 0, result.stderr);
  const outcome = JSON.parse(result.stdout);
  assert.deepEqual(
    outcome.poison,
    [false, false, false, true, false, true],
    `${label}: a "__proto__" options key changed the shared cached matcher`,
  );
  assert.match(outcome.large.error ?? '', /^RangeError: .*too many patterns/, label);
  assert.ok(outcome.large.ms < 3000, `${label}: preprocessing took ${outcome.large.ms} ms`);
  assert.match(outcome.capped.error ?? '', /^RangeError: .*too many patterns/, label);
  assert.equal(outcome.smallParts, 2, label);
  assert.equal(outcome.smallMatches, true, label);
  assert.deepEqual(
    outcome.escape,
    [
      [true, false],
      [true, false],
      [true, false],
      [true, false],
    ],
    `${label}: escape() output matched more or less than its literal input`,
  );
  assert.deepEqual(outcome.plain, [true, false, true, true, true, false], label);
  assert.deepEqual(
    outcome.fingerprint,
    [
      ['**/node_modules/**', false, true, false],
      ['keep/**', true, true, false],
      ['ios/build/', false, false, false],
    ],
    label,
  );
  console.log(`${label}: ${JSON.stringify(outcome)}`);
}

// Expo's glob entry is a minified bundle with its own minimatch copy, so the
// package check above does not reach it. Build the hostile pattern through
// both bundles in a bounded child process: unrepaired, 15 segments make
// 32,768 patterns and take seconds; repaired, glob's 10,000 limit refuses it.
const globDirectory = dirname(expoRequire.resolve('glob/package.json'));
assert.equal(expoRequire.resolve('glob'), join(globDirectory, 'dist', format, 'index.min.js'));
const bundleProbe = String.raw`
  const attempt = (pattern, options) => {
    const start = performance.now();
    try {
      return { patterns: new Glob(pattern, { optimizationLevel: 2, cwd: process.cwd(), ...options }).patterns.length, ms: Math.round(performance.now() - start) };
    } catch (error) {
      return { error: error.constructor.name + ': ' + error.message, ms: Math.round(performance.now() - start) };
    }
  };
  console.log(JSON.stringify({
    large: attempt('**/../a/b/'.repeat(15) + 'c', {}),
    capped: attempt('**/../a/b/'.repeat(12) + 'c', { braceExpandMax: 2000 }),
    small: attempt('**/../a/b/c', {}),
    ordinary: globSync('src/*.js', { cwd: process.argv[2] }),
  }));
`;
// Ordinary matching runs against a small private folder, so unrelated
// repository files never change the expected result.
const matchDirectory = mkdtempSync(join(tmpdir(), 'alethical-minimatch-security-'));
mkdirSync(join(matchDirectory, 'src'));
writeFileSync(join(matchDirectory, 'src/a.js'), '');
writeFileSync(join(matchDirectory, 'src/b.ts'), '');
process.on('exit', () => rmSync(matchDirectory, { recursive: true, force: true }));
for (const [label, entry] of [
  ['commonjs bundle', join(globDirectory, 'dist/commonjs/index.min.js')],
  ['esm bundle', join(globDirectory, 'dist/esm/index.min.js')],
]) {
  const result = spawnSync(
    process.execPath,
    label === 'esm bundle'
      ? [
          '--input-type=module',
          '--eval',
          `const { Glob, globSync } = await import(process.argv[1]);${bundleProbe}`,
          '--',
          pathToFileURL(entry).href,
          matchDirectory,
        ]
      : [
          '--eval',
          `const { Glob, globSync } = require(process.argv[1]);${bundleProbe}`,
          '--',
          entry,
          matchDirectory,
        ],
    { encoding: 'utf8', timeout: 10000 },
  );
  assert.equal(result.error, undefined, `${label}: the probe must finish, rather than time out`);
  assert.equal(result.status, 0, result.stderr);
  const outcome = JSON.parse(result.stdout);
  assert.match(outcome.large.error ?? '', /^RangeError: .*too many patterns/, label);
  assert.ok(outcome.large.ms < 3000, `${label}: preprocessing took ${outcome.large.ms} ms`);
  assert.match(outcome.capped.error ?? '', /^RangeError: .*too many patterns/, label);
  assert.equal(outcome.small.patterns, 2, label);
  assert.deepEqual(outcome.ordinary, ['src/a.js'], label);
  console.log(`${label}: ${JSON.stringify(outcome)}`);
}

console.log(
  `minimatch ${expectedVersion}: published fixes verified through the raw and minified modules. The shared cache resists a "__proto__" options key, escape() output matches only its literal input, hostile patterns stop at the limit in the package and in both glob bundles, and ordinary matching still works`,
);
