const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const report = require('./fcc-refresh-report.cjs');

async function run(result, existing = [], failed = false) {
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), 'fcc-report-'));
  const filename = path.join(folder, 'report.json');
  if (result) fs.writeFileSync(filename, JSON.stringify(result));
  const calls = [];
  const github = {
    paginate: async () => existing,
    rest: {issues: {
      listForRepo() {},
      update: async args => calls.push(['update', args]),
      create: async args => calls.push(['create', args]),
    }},
  };
  const core = {
    setFailed: message => calls.push(['failed', message]),
    summary: {addRaw: body => ({write: async () => calls.push(['summary', body])})},
  };
  try {
    await report({github, core, context: {
      repo: {owner: 'alethical-org', repo: 'alethical'},
      serverUrl: 'https://github.com', runId: 123,
    }, failed, path: filename});
    return calls;
  } finally { fs.rmSync(folder, {recursive: true}); }
}

const clean = {
  needs_attention: false, source_gaps: 0, reading_gaps: 0, reading_operational_failures: 0,
  collection: {listed_files: 4507, files_unchanged: 4498},
  backlog: {downloads: 0, second_copies: 0, readings: 0},
};
const existing = [{number: 7, title: 'FCC political-file archive: unresolved gaps or unfinished work'}];

test('source gaps update one issue with counts, never private source text', async () => {
  const calls = await run({...clean, source_gaps: 9, errors: {private: 'secret-value'}}, existing);
  assert.equal(calls.filter(([kind]) => kind === 'update').length, 1);
  const update = calls.find(([kind]) => kind === 'update')[1];
  assert.equal(update.issue_number, 7);
  assert.equal(update.state, 'open');
  assert.match(update.body, /did not make available: 9/);
  assert.doesNotMatch(JSON.stringify(calls), /secret-value/);
  assert.equal(calls.filter(([kind]) => kind === 'create').length, 0);
});

test('missing report fails and creates a problem instead of claiming zero gaps', async () => {
  const calls = await run(null);
  assert.equal(calls[0][0], 'failed');
  const created = calls.find(([kind]) => kind === 'create')[1];
  assert.match(created.body, /Political files listed in this scan: unknown/);
  assert.match(created.body, /Station files retained across all scans: unknown/);
  assert.match(created.body, /produce a report: yes/);
});

test('both workflows distinguish current listings from the retained archive', async () => {
  for (const extra of [{retained_file_records: 4700}, {coverage: {retained_file_records: 4700}}]) {
    const calls = await run({...clean, ...extra});
    const summary = calls.find(([kind]) => kind === 'summary')[1];
    assert.match(summary, /Political files listed in this scan: 4507/);
    assert.match(summary, /Station files retained across all scans: 4700/);
  }
});

test('recovery closes the existing issue without a new comment', async () => {
  const calls = await run(clean, existing);
  assert.equal(calls.find(([kind]) => kind === 'update')[1].state, 'closed');
  assert.equal(calls.length, 2);
});

test('earlier workflow failure keeps an issue open even with a clean report', async () => {
  const calls = await run(clean, existing, true);
  assert.equal(calls.find(([kind]) => kind === 'update')[1].state, 'open');
});

test('a clean archive creates no alert issue', async () => {
  assert.deepEqual((await run(clean)).map(([kind]) => kind), ['summary']);
});

test('persisted unreadable documents keep the existing issue open', async () => {
  const calls = await run({...clean, reading_gaps: 3}, existing);
  const update = calls.find(([kind]) => kind === 'update')[1];
  assert.equal(update.state, 'open');
  assert.match(update.body, /Documents with incomplete readings: 3/);
});

test('a late report cannot erase a newer run problem or close its issue', async () => {
  const newer = [{...existing[0], body: '<!-- fcc-refresh-completion:124 -->\nNewer run has unfinished work'}];
  const calls = await run(clean, newer);
  assert.deepEqual(calls.map(([kind]) => kind), ['summary']);
});

test('the same run may replace its own report after a successful rerun', async () => {
  const same = [{...existing[0], body: '<!-- fcc-refresh-completion:123 -->\nEarlier attempt failed'}];
  const calls = await run(clean, same);
  assert.equal(calls.find(([kind]) => kind === 'update')[1].state, 'closed');
});

test('reviewed refusals stay open and a vanished record needs evidence', async () => {
  for (const missing of [false, true]) {
    const calls = await run({...clean, source_gaps: missing ? 0 : 9,
      source_gap_review: {verified: !missing, acknowledged: missing ? 0 : 9, not_seen: missing ? 1 : 0, deferred: 0, private: 'secret-value'}}, existing);
    const update = calls.find(([kind]) => kind === 'update')[1];
    assert.equal(update.state, 'open');
    assert.match(update.body, missing ? /absent from this scan: 1/ : /unchanged reviewed gaps: 9/);
    assert.doesNotMatch(JSON.stringify(calls), /secret-value/);
  }
});
