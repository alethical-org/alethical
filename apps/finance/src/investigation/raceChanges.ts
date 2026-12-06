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
function isDay(s: string) {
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
  const records = rows
    .filter((r) => r.length !== 1 || r[0] !== '')
    .map((r, i) => {
      const [id, filed, paid, spender, amount] = r.map((s) => s.trim());
      const m = /^(-?)(\d{1,16})(?:\.(\d{1,2}))?$/.exec(amount ?? '');
      const line = i + 2;
      if (r.length !== 5 || !id || !spender || !isDay(filed) || !isDay(paid) || !m)
        throw Error('Check the dates, item, spender and amount on record ' + line);
      const k = JSON.stringify([id, filed]);
      if (seen.has(k)) throw Error('Two versions of ' + id + ' were filed on ' + filed);
      seen.add(k);
      const cents = (BigInt(m[2]) * 100n + BigInt((m[3] ?? '').padEnd(2, '0'))) * (m[1] ? -1n : 1n);
      return { id, filed, paid, spender, cents, line };
    });
  if (!records.length) throw Error('The file contains no payment records');
  return records;
}
export function compareRace(records: Filing[], before: string, after: string) {
  const snapshots = [before, after].map((cutoff) => {
    const m = new Map<string, Filing>();
    for (const r of records) {
      const old = m.get(r.id);
      if (r.filed <= cutoff && (!old || old.filed < r.filed)) m.set(r.id, r);
    }
    return m;
  });
  const [old, current] = snapshots;
  return [...current.values()]
    .sort((a, b) => a.id.localeCompare(b.id))
    .filter((r) => old.get(r.id)?.filed !== r.filed)
    .map((row) => ({
      before: old.get(row.id),
      after: row,
      delta: row.cents - (old.get(row.id)?.cents ?? 0n),
    }));
}
export function asDecimal(cents: bigint) {
  const v = cents < 0n ? -cents : cents;
  return (cents < 0n ? '-' : '') + v / 100n + '.' + String(v % 100n).padStart(2, '0');
}
