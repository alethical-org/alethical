import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { Readable } from 'node:stream';
import { fileURLToPath, pathToFileURL } from 'node:url';

const require = createRequire(import.meta.url);
const root = join(dirname(fileURLToPath(import.meta.url)), '../../..');
// glob 14.0.6 is the published fix for GHSA-3g3m-2fjr-6pw4 (aborted walks keep
// reading), GHSA-qxr8-q827-836c (ignore patterns lack the braceExpandMax limit)
// and GHSA-c6wh-w8c3-cv3g (braces in the root path drop absolute ignores).
// Expo still asks for glob 13, so pnpm-workspace.yaml overrides it. These
// checks exercise each fix and the calls Expo makes, through both minified
// bundles, which are the package's main entries.
const expectedVersion = '14.0.6';

assert.doesNotMatch(
  readFileSync(join(root, 'pnpm-workspace.yaml'), 'utf8'),
  /^  glob@[^:]+: patches\//m,
  'glob is the published release, with no local patch',
);

const expoRequire = createRequire(require.resolve('@expo/cli/package.json'));
const globDirectory = dirname(expoRequire.resolve('glob/package.json'));
assert.equal(
  JSON.parse(readFileSync(join(globDirectory, 'package.json'), 'utf8')).version,
  expectedVersion,
);
assert.equal(expoRequire.resolve('glob'), join(globDirectory, 'dist/commonjs/index.min.js'));
const bundles = [
  ['commonjs', expoRequire('glob')],
  ['esm', await import(pathToFileURL(join(globDirectory, 'dist/esm/index.min.js')).href)],
];

const directory = mkdtempSync(join(tmpdir(), 'alethical-glob-security-'));
try {
  const make = (dir, depth) => {
    mkdirSync(dir, { recursive: true });
    writeFileSync(join(dir, 'f'), '');
    if (depth) {
      make(join(dir, 'a'), depth - 1);
      make(join(dir, 'b'), depth - 1);
    }
  };
  const tree = join(directory, 'tree');
  make(tree, 5);
  const expected = 126;

  // GHSA-c6wh-w8c3-cv3g: a folder whose name holds braces, used as the root
  // that an absolute ignore pattern starts from.
  const braces = join(directory, 'app{7,8}');
  mkdirSync(join(braces, 'src'), { recursive: true });
  for (const file of ['secret.txt', 'src/a.js', 'src/b.ts']) writeFileSync(join(braces, file), '');

  // Count directory reads through glob's own `fs` option and abort on the
  // first one. Unrepaired releases reject, then keep reading the whole tree.
  const counted = (controller) => {
    const counter = { calls: 0 };
    const abortFirst = () => {
      if (++counter.calls === 1) controller.abort(new Error('aborted by the check'));
    };
    const countedFs = {
      ...fs,
      readdir: (...args) => {
        abortFirst();
        return fs.readdir(...args);
      },
      readdirSync: (...args) => {
        abortFirst();
        return fs.readdirSync(...args);
      },
    };
    return { counter, countedFs };
  };

  for (const [label, { glob, globSync, globStream, globStreamSync }] of bundles) {
    // Ordinary matching, in the forms Expo's tools use.
    assert.equal(globSync('**', { cwd: tree }).length, expected, label);
    assert.deepEqual(globSync('a/*/f', { cwd: tree }).sort(), ['a/a/f', 'a/b/f'], label);
    assert.deepEqual(
      globSync('**/f', { cwd: tree, ignore: ['b/**', 'a/a/**'] }).sort(),
      ['a/b/a/a/a/f', 'a/b/a/a/b/f', 'a/b/a/a/f', 'a/b/a/b/a/f', 'a/b/a/b/b/f', 'a/b/a/b/f']
        .concat(['a/b/a/f', 'a/b/b/a/a/f', 'a/b/b/a/b/f', 'a/b/b/a/f', 'a/b/b/b/a/f'])
        .concat(['a/b/b/b/b/f', 'a/b/b/b/f', 'a/b/b/f', 'a/b/f', 'a/f', 'f'])
        .sort(),
      label,
    );
    assert.deepEqual(
      (await glob('src/*.@(ts|tsx|js|jsx)', { cwd: braces, absolute: false })).sort(),
      ['src/a.js', 'src/b.ts'],
      label,
    );

    // An ignore pattern is itself a glob, so an absolute ignore that spells out
    // a braced folder name expands those braces by design. The advisory is
    // about the root glob pastes in front of a pattern that starts with "/";
    // relative ignores under a braced cwd must keep working too.
    assert.deepEqual(
      globSync('**', { cwd: braces, nodir: true, ignore: ['secret.txt'] }).sort(),
      ['src/a.js', 'src/b.ts'],
      `${label}: a relative ignore under a braced cwd was dropped`,
    );
    assert.deepEqual(
      globSync('/**', { root: braces, nodir: true, ignore: ['/secret.txt'] })
        .map((path) => path.slice(braces.length))
        .sort(),
      ['/src/a.js', '/src/b.ts'],
      `${label}: an absolute ignore under a braced root was dropped`,
    );

    const asyncController = new AbortController();
    const asyncCount = counted(asyncController);
    await assert.rejects(
      glob('**', { cwd: tree, signal: asyncController.signal, fs: asyncCount.countedFs }),
      /aborted by the check/,
      label,
    );
    const atReject = asyncCount.counter.calls;
    await new Promise((resolve) => setTimeout(resolve, 100));
    assert.equal(asyncCount.counter.calls, atReject, `${label}: reads continued after the abort`);
    assert.equal(atReject, 1, `${label}: ${atReject} reads before the abort rejected`);

    const syncController = new AbortController();
    const syncCount = counted(syncController);
    await new Promise((resolve, reject) => {
      const stream = globStreamSync('**', {
        cwd: tree,
        signal: syncController.signal,
        fs: syncCount.countedFs,
      });
      stream.on('error', (error) => {
        try {
          assert.match(error.message, /aborted by the check/, label);
          assert.equal(syncCount.counter.calls, 1, `${label}: sync stream kept reading`);
          resolve();
        } catch (failure) {
          reject(failure);
        }
      });
      stream.on('end', () => reject(new Error(`${label}: the aborted sync stream ended normally`)));
      stream.resume();
    });

    // Expo's anyMatchAsync: abort a stream after its first match, without an error.
    const firstMatch = await new Promise((resolve, reject) => {
      const controller = new AbortController();
      globStream('**/f', { cwd: tree, signal: controller.signal })
        .on('error', (error) => {
          if (!controller.signal.aborted) reject(error);
        })
        .once('end', () => resolve(null))
        .once('data', (file) => {
          controller.abort();
          resolve(file);
        });
    });
    assert.match(firstMatch ?? '', /(^|\/)f$/, `${label}: the first match was not delivered`);

    // A paused stream still delivers every match once it is read.
    const stream = Readable.from(globStream('**', { cwd: tree }));
    await new Promise((resolve) => setTimeout(resolve, 50));
    const found = [];
    for await (const path of stream) found.push(path);
    assert.equal(new Set(found).size, expected, label);
  }
} finally {
  rmSync(directory, { recursive: true, force: true });
}

// GHSA-qxr8-q827-836c: each `**/..` segment doubles the pattern set at
// optimizationLevel 2, which glob's ignore list forces. Unrepaired, an ignore
// pattern may build 100,000 patterns and compare every pair; repaired, it
// stops at the same 10,000 limit as a search pattern, at once. A timeout
// bounds the child process.
const ignoreProbe = String.raw`
  const hostile = '**/../a/b/'.repeat(15) + 'c';
  const start = performance.now();
  let outcome;
  try {
    globSync('*', { cwd: process.argv[2], ignore: [hostile] });
    outcome = 'accepted';
  } catch (error) {
    outcome = error.constructor.name + ': ' + error.message;
  }
  console.log(JSON.stringify({ outcome, ms: Math.round(performance.now() - start) }));
`;
for (const [label, entry] of [
  ['commonjs', join(globDirectory, 'dist/commonjs/index.min.js')],
  ['esm', join(globDirectory, 'dist/esm/index.min.js')],
]) {
  const result = spawnSync(
    process.execPath,
    label === 'esm'
      ? [
          '--input-type=module',
          '--eval',
          `const { globSync } = await import(process.argv[1]);${ignoreProbe}`,
          '--',
          pathToFileURL(entry).href,
          tmpdir(),
        ]
      : [
          '--eval',
          `const { globSync } = require(process.argv[1]);${ignoreProbe}`,
          '--',
          entry,
          tmpdir(),
        ],
    { encoding: 'utf8', timeout: 10000 },
  );
  assert.equal(
    result.error,
    undefined,
    `${label}: the ignore probe must finish, rather than time out`,
  );
  assert.equal(result.status, 0, result.stderr);
  const outcome = JSON.parse(result.stdout);
  assert.match(outcome.outcome, /^RangeError: .*too many patterns/, label);
  assert.ok(outcome.ms < 3000, `${label}: the ignore pattern took ${outcome.ms} ms`);
  console.log(`${label} ignore: ${JSON.stringify(outcome)}`);
}

console.log(
  `glob ${expectedVersion}: published fixes for GHSA-3g3m-2fjr-6pw4, GHSA-qxr8-q827-836c and GHSA-c6wh-w8c3-cv3g verified through both glob bundles Expo loads; aborted walks stop reading, hostile ignore patterns stop at the limit, absolute ignores hold under braced paths, and ordinary matching still works`,
);
