import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const require = createRequire(import.meta.url);
const root = join(dirname(fileURLToPath(import.meta.url)), '../../..');
// Check the published fixes for GHSA-3g3m-2fjr-6pw4 (aborted walks keep
// reading), GHSA-qxr8-q827-836c (ignore patterns lack the braceExpandMax limit)
// and GHSA-c6wh-w8c3-cv3g (braces in the root path drop absolute ignores).
// Expo still asks for glob 13. Its first-match helper needs an iterator
// because glob 15 removed the stream API.
const expectedVersion = '15.0.14';
const integrity =
  'sha512-JkjkvDiWnQ5FkEJrS8ttopgKak3MZMshiBVQBEEiisSdiw1bcE8rGmAz/WkfLXNU9XljJwpWyqvZQIlyg5YTgw==';
const workspace = readFileSync(join(root, 'pnpm-workspace.yaml'), 'utf8');
const lock = readFileSync(join(root, 'pnpm-lock.yaml'), 'utf8');
const sha256 = (file) => createHash('sha256').update(readFileSync(file)).digest('hex');
const expoPatch = 'patches/@expo__cli@57.0.13.patch';
const patchHash = '70cab91415083510172aa723ebd63ae868f02b7c4d0f717bd62c60ab5b12fafc';
assert.equal(sha256(join(root, expoPatch)), patchHash);
assert.match(workspace, /^  "@expo\/cli@57\.0\.13": patches\/@expo__cli@57\.0\.13\.patch$/m);
assert.ok(
  lock.includes(`\n  '@expo/cli@57.0.13':\n    hash: ${patchHash}\n    path: ${expoPatch}\n`),
  'The lockfile must bind the Expo CLI iterator patch',
);
const expoHelper = require.resolve('@expo/cli/build/src/utils/glob');
assert.equal(
  sha256(expoHelper),
  'a0074cd902e359a867041fbd8a36a79cc08bcf0e594dc7d7393a28ff3426367e',
);

assert.doesNotMatch(
  workspace,
  /^  ['"]?glob(?:@[^:]+)?['"]?: patches\//m,
  'glob is the published release, with no local patch',
);
assert.doesNotMatch(lock, /^  glob@[^:]+:\n    hash: /m);
assert.ok(
  lock.includes(`\n  glob@${expectedVersion}:\n    resolution: {integrity: ${integrity}}\n`),
  'The lockfile must bind the reviewed glob release',
);

const expoRequire = createRequire(require.resolve('@expo/cli/package.json'));
const globDirectory = dirname(expoRequire.resolve('glob/package.json'));
assert.equal(
  JSON.parse(readFileSync(join(globDirectory, 'package.json'), 'utf8')).version,
  expectedVersion,
);
// The package's module-sync export takes precedence on Node 22.
const commonjs = join(globDirectory, 'dist/commonjs/index.min.js');
const esm = join(globDirectory, 'dist/esm/index.min.js');
const defaultEntry = process.features.require_module ? esm : commonjs;
assert.equal(expoRequire.resolve('glob'), defaultEntry);
for (const name of [
  '@expo/config',
  '@expo/config-plugins',
  '@expo/fingerprint',
  '@expo/metro-config',
]) {
  const consumer = createRequire(expoRequire.resolve(`${name}/package.json`));
  assert.equal(consumer.resolve('glob'), defaultEntry, `${name} must use the same glob`);
}
assert.equal(sha256(commonjs), 'e6ae6e26c69db822f3f2cd49085e1c7024d9bd49a3026d0abcdc1df30adce75b');
assert.equal(sha256(esm), '096922e271ca5b687721e53772721a2e309c08dafe9c1826171e4aafa2fd2d5b');
const { anyMatchAsync, everyMatchAsync } = require(expoHelper);
const bundles = [
  ['commonjs', require(commonjs)],
  ['esm', await import(pathToFileURL(esm).href)],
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
      if (++counter.calls === 1) controller?.abort(new Error('aborted by the check'));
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

  // Exercise the installed CLI helper, including closing the iterator early.
  assert.deepEqual((await everyMatchAsync('a/*/f', { cwd: tree })).sort(), ['a/a/f', 'a/b/f']);
  assert.deepEqual(await anyMatchAsync('**/missing', { cwd: tree }), []);
  const firstWalk = counted();
  const matches = await anyMatchAsync('**/*', { cwd: tree, nodir: true, fs: firstWalk.countedFs });
  assert.equal(matches.length, 1);
  assert.match(matches[0], /(^|\/)f$/);
  const reads = firstWalk.counter.calls;
  assert.ok(reads > 0 && reads < 63, 'Expo must stop before reading all 63 directories');
  await new Promise((resolve) => setTimeout(resolve, 100));
  assert.equal(firstWalk.counter.calls, reads, 'Expo kept walking after the first match');
  const controller = new AbortController();
  const aborted = counted(controller);
  await assert.rejects(
    anyMatchAsync('**/*', { cwd: tree, fs: aborted.countedFs, signal: controller.signal }),
    /aborted by the check/,
  );
  assert.equal(aborted.counter.calls, 1);

  for (const [label, { glob, globSync, sync, globIterate, globIterateSync }] of bundles) {
    // Ordinary matching, in the forms Expo's tools use.
    assert.equal(globSync('**', { cwd: tree }).length, expected, label);
    assert.deepEqual(sync('a/*/f', { cwd: tree }).sort(), ['a/a/f', 'a/b/f'], label);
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
    const syncWalk = globIterateSync('**', {
      cwd: tree,
      signal: syncController.signal,
      fs: syncCount.countedFs,
    });
    assert.throws(() => Array.from(syncWalk), /aborted by the check/, label);
    assert.equal(syncCount.counter.calls, 1, `${label}: sync walk kept reading`);

    const cancel = new AbortController();
    const walk = globIterate('**/f', { cwd: tree, signal: cancel.signal });
    assert.match(
      (await walk.next()).value,
      /(^|\/)f$/,
      `${label}: the first match was not delivered`,
    );
    cancel.abort();
    await assert.rejects(walk.next(), { name: 'AbortError' }, label);

    // Pause after starting the walk, then resume and receive each match once.
    const paused = globIterate('**', { cwd: tree });
    const found = [(await paused.next()).value];
    await new Promise((resolve) => setTimeout(resolve, 50));
    for await (const path of paused) found.push(path);
    assert.equal(found.length, expected, label);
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
  ['commonjs', commonjs],
  ['esm', esm],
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
  `glob ${expectedVersion}: published fixes for GHSA-3g3m-2fjr-6pw4, GHSA-qxr8-q827-836c and GHSA-c6wh-w8c3-cv3g verified through both bundles. Aborted walks stop reading, hostile ignore patterns stop at the limit, absolute ignores hold under braced paths, and Expo's first-match and all-match helpers work`,
);
