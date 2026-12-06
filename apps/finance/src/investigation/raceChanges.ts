import type { Finding, InvestigationContext, ReportDetail } from '../workspace/api';
import { money } from '../workspace/outputs';
/** A local return filing is identified by its item and filing date, never its payment date. */
export type Filing = {
  id: string;
  filed: string;
  paid: string;
  spender: string;
  cents: bigint;
  line: number;
};
export const raceHeader = 'item_id,filed_on,paid_on,spender,amount';
function splitCsv(text: string): string[][] {
  const rows: string[][] = [];
  let fields: string[] = [];
  let cell = '';
  let quoted = false;
  let closed = false;
  const value = text.replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n');
  for (let i = 0; i < value.length; i++) {
    const ch = value[i];
    if (quoted) {
      if (ch !== '"') cell += ch;
      else if (value[i + 1] === '"') {
        cell += '"';
        i++;
      } else {
        quoted = false;
        closed = true;
      }
      continue;
    }
    if (ch === '"' && !cell && !closed) {
      quoted = true;
      continue;
    }
    if (ch === ',' || ch === '\n') {
      if (ch === ',' && fields.length >= 4)
        throw Error('Expected five fields on CSV record ' + (rows.length + 1));
      fields.push(cell);
      cell = '';
      closed = false;
      if (ch === '\n') {
        rows.push(fields);
        fields = [];
      }
      continue;
    }
    if (closed || ch === '"') throw Error('Invalid quotation mark in CSV');
    cell += ch;
  }
  if (quoted) throw Error('A quoted field is missing its closing quotation mark');
  if (cell || fields.length || closed) {
    fields.push(cell);
    rows.push(fields);
  }
  return rows;
}
export function isDay(s: string) {
  return (
    /^\d{4}-\d{2}-\d{2}$/.test(s) &&
    !Number.isNaN(Date.parse(s)) &&
    new Date(s).toISOString().slice(0, 10) === s
  );
}
export function parseRaceFile(text: string): Filing[] {
  const rows = splitCsv(text);
  if (rows.shift()?.join(',') !== raceHeader) throw Error('Expected columns ' + raceHeader);
  const seen = new Set<string>();
  const records = rows.flatMap((r, i) => {
    if (r.length === 1 && r[0] === '') return [];
    const [id, filed, paid, spender, amount] = r.map((s) => s.trim());
    const m = /^(-?)(\d{1,16})(?:\.(\d{1,2}))?$/.exec(amount ?? '');
    const line = i + 2;
    if (r.length !== 5 || !id || !spender || !isDay(filed) || !isDay(paid) || !m)
      throw Error('Check the dates, item, spender and amount on record ' + line);
    const k = JSON.stringify([id, filed]);
    if (seen.has(k)) throw Error('Two versions of ' + id + ' were filed on ' + filed);
    seen.add(k);
    const cents = (BigInt(m[2]) * 100n + BigInt((m[3] ?? '').padEnd(2, '0'))) * (m[1] ? -1n : 1n);
    return [{ id, filed, paid, spender, cents, line }];
  });
  if (!records.length) throw Error('The file contains no payment records');
  return records;
}
export function raceSnapshot(records: Filing[], before: string, after: string) {
  const snapshots = [before, after].map((cutoff) => {
    const m = new Map<string, Filing>();
    for (const r of records) {
      const old = m.get(r.id);
      if (r.filed <= cutoff && (!old || old.filed < r.filed)) m.set(r.id, r);
    }
    return m;
  });
  const [old, current] = snapshots;
  const changes = [...current.values()]
    .sort((a, b) => a.id.localeCompare(b.id))
    .filter((r) => old.get(r.id)?.filed !== r.filed)
    .map((row) => ({
      before: old.get(row.id),
      after: row,
      delta: row.cents - (old.get(row.id)?.cents ?? 0n),
    }));
  const sum = (snap: Map<string, Filing>) => [...snap.values()].reduce((n, f) => n + f.cents, 0n);
  const baseline = sum(old),
    comparison = sum(current);
  return {
    changes,
    baseline,
    comparison,
    net: comparison - baseline,
    amendments: changes.reduce((n, r) => n + (r.before ? r.delta : 0n), 0n),
    additions: changes.reduce((n, r) => n + (r.before ? 0n : r.delta), 0n),
  };
}
export function compareRace(records: Filing[], before: string, after: string) {
  return raceSnapshot(records, before, after).changes;
}
export function asDecimal(cents: bigint) {
  const v = cents < 0n ? -cents : cents;
  return (cents < 0n ? '-' : '') + v / 100n + '.' + String(v % 100n).padStart(2, '0');
}

export const exampleRace = 'Example District 99A · State House · 2026 general';
export const defaultCutoffs = { before: '2026-10-07', after: '2026-10-14' };
export const exampleCutoffs = ['2026-09-30', defaultCutoffs.before, defaultCutoffs.after];
export const exampleCsv = [
  raceHeader,
  'IE-1,2026-10-01,2026-09-28,Example Voters Fund,4000.00',
  'IE-1,2026-10-12,2026-09-28,Example Voters Fund,5200.00',
  'IE-2,2026-10-10,2026-10-08,Example Taxpayers PAC,2750.00',
  'IE-3,2026-09-30,2026-09-25,Example Jobs Coalition,1500.00',
].join('\r\n');
export const exampleRecords = parseRaceFile(exampleCsv);
export const examplePurpose: Record<string, string> = {
  'IE-1': 'Support · Example Candidate A',
  'IE-2': 'Oppose · Example Candidate A',
  'IE-3': 'Support · Example Candidate B',
};
export const raceMoney = (n: bigint) => money(asDecimal(n));
export function filingLocator(f: Filing) {
  return 'CSV record ' + f.line + ' · item ' + f.id + ' · filed ' + f.filed + ' · paid ' + f.paid;
}
export type RaceSnapshot = ReturnType<typeof raceSnapshot>;
/** The brief and all uploaded values are assembled locally. Only the scope is saved by Follow. */
export function localBriefing(
  s: RaceSnapshot,
  context: InvestigationContext,
  race: string,
  source: string,
  isExample: boolean,
  before: string,
  after: string,
  now: string,
): ReportDetail {
  const changes: Finding[] = s.changes.map((c) => {
    const kind = c.before ? 'Amendment' : 'New filing';
    const purpose = isExample ? examplePurpose[c.after.id] : '';
    const prior = c.before ? filingLocator(c.before) : 'Not filed by ' + before + ' in this source';
    const latest = filingLocator(c.after);
    return {
      id: c.after.id,
      evidence_key: c.after.id,
      kind: 'filing_change',
      title: c.after.spender + ' · ' + kind,
      context_ids: [],
      fields: {
        item: c.after.id,
        ...(purpose ? { purpose } : {}),
        before: c.before ? asDecimal(c.before.cents) : prior,
        after: asDecimal(c.after.cents),
        difference: asDecimal(c.delta),
      },
      citations: [...(c.before ? [c.before] : []), c.after].map((f) => ({
        source,
        source_url: null,
        retrieved_at: null,
        locator: filingLocator(f),
        source_version: f.filed,
      })),
      qualifications: [],
      export_rows: {
        filing_changes: [
          {
            race,
            item_id: c.after.id,
            spender: c.after.spender,
            purpose,
            change_type: kind,
            cutoff_before: before,
            cutoff_after: after,
            amount_before: c.before ? asDecimal(c.before.cents) : null,
            amount_after: asDecimal(c.after.cents),
            difference: asDecimal(c.delta),
            before_reference: prior,
            after_reference: latest,
            source,
          },
        ],
      },
    };
  });
  const summary: Finding = {
    id: 'comparison',
    evidence_key: 'comparison',
    kind: 'summary',
    title: 'Independent spending at the two filing cutoffs (USD)',
    fields: {
      baseline: asDecimal(s.baseline),
      comparison: asDecimal(s.comparison),
      difference: asDecimal(s.net),
      new_filings: asDecimal(s.additions),
      amendments: asDecimal(s.amendments),
    },
    context_ids: [],
    citations: [
      {
        source,
        source_url: null,
        source_version: null,
        retrieved_at: null,
        locator: 'Latest version of each item filed on or before ' + before + ' and ' + after,
      },
    ],
    qualifications: [],
    export_rows: {},
  };
  return {
    id: 'local-race-briefing',
    title: 'Race watch briefing · ' + race,
    status: 'saved',
    revision: 1,
    latest_version: 1,
    updated_at: now,
    matter_id: null,
    finding_count: changes.length + 1,
    contexts: [context],
    findings: [summary, ...changes],
    gaps: [
      isExample
        ? 'Fictional example records'
        : 'Coverage is limited to this file. Race, jurisdiction, expenditure type and source completeness are not verified.',
    ],
    totals: [],
    export_kinds: ['filing_changes'],
    versions: [],
    version: 1,
    as_of: now,
  };
}
