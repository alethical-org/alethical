import { portableSourceUrl } from '../sourceLinks';
import type { ExportKind, Finding, ReportDetail, Scalar } from './api';
import { day, scopeText, retrievalLine, sourceReaderUrl } from './pieces';

export const outputLabels: Record<ExportKind, string> = {
  payment: 'Export payment CSV',
  chart: 'Export chart CSV',
  filing_changes: 'Export filing changes CSV',
};
const columns: Record<ExportKind, string[]> = {
  payment: [
    'payer',
    'payer_registration',
    'payee_as_filed',
    'payment_date',
    'amount',
    'purpose_as_filed',
    'scope_and_period',
    'match_basis',
    'source',
    'source_url',
    'source_retrieved',
    'row_or_page_locator',
    'filing_version',
  ],
  chart: [
    'chart',
    'basis_and_period',
    'group',
    'amount',
    'share_of_in_scope_dollars',
    'rows_behind_group',
    'denominator',
    'outside_state_share',
    'source',
  ],
  filing_changes: [
    'race',
    'item_id',
    'spender',
    'purpose',
    'change_type',
    'cutoff_before',
    'cutoff_after',
    'amount_before',
    'amount_after',
    'difference',
    'before_reference',
    'after_reference',
    'source',
  ],
};
const amountPattern = /^(-?)(\d+)(?:\.\d+)?$/;
export function money(value: string) {
  const match = amountPattern.exec(value);
  if (!match) return value;
  const integer = BigInt(match[2]);
  return (match[1] && integer !== 0n ? '−' : '') + '$' + integer.toLocaleString('en-US');
}
// These are monetary facts in the source schemas. Registry, order and invoice identifiers retain every digit.
const monetaryFields = new Set([
  'amount',
  'cash',
  'in_kind',
  'denominator',
  'total',
  'gross',
  'net',
  'commission',
  'difference',
  'unpaid',
  'unpaid_amount',
  'gross_amount',
  'net_amount',
  'commission_amount',
  'amount_due',
  'itemized_amount',
  'refunded_amount',
  'in_scope_total',
  'gross_billed',
  'listed_commission',
  'net_amount_due',
  'scheduled_gross',
  'scheduled_net',
  'sum_disbursements',
  'contract_total_according_to_letter',
  'Minnesota',
  'Outside Minnesota',
  'Unknown location',
]);
export function displayNote(text: string) {
  // Explanatory copy follows display precision. Source text and copied citations remain exact.
  return text.replace(/\$(\d[\d,]*)\.\d+\b/g, '$$$1');
}
export function fieldText(key: string, value: Scalar) {
  if (value === null) return 'Not reported';
  if (
    typeof value === 'string' &&
    /^\d{4}-\d{2}-\d{2}$/.test(value) &&
    /date|period_start|period_end|cutoff|_on$/.test(key)
  )
    return day(value);
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  if (monetaryFields.has(key)) return money(String(value));
  if (key.endsWith('_percent') && /^-?\d+(\.\d+)?$/.test(String(value))) return String(value) + '%';
  return String(value);
}
export function findingFields(f: Finding) {
  return Object.entries(f.fields).filter(
    ([key, value]) =>
      f.kind !== 'filing_flow' ||
      (!['from_path', 'to_path', 'from_name', 'to_name', 'relationship'].includes(key) &&
        !(key === 'amount' && value == null)),
  );
}
export function exactSourceAmounts(f: Finding) {
  return Object.entries(f.fields)
    .flatMap(([key, v]) => {
      if (!monetaryFields.has(key) || v === null) return [];
      const m = /^(-?)(\d+)(\.\d+)?$/.exec(String(v));
      return m
        ? [label(key) + ' ' + m[1] + '$' + BigInt(m[2]).toLocaleString('en-US') + (m[3] ?? '')]
        : [];
    })
    .join(' · ');
}
export function shareLabel(value: Scalar) {
  if (value === null || value === undefined || value === '') return 'Undetermined';
  const n = Number(value);
  if (!Number.isFinite(n)) return 'Undetermined';
  if (n > 0 && n < 0.001) return '<0.1%';
  return n.toLocaleString('en-US', {
    style: 'percent',
    maximumFractionDigits: 1,
  });
}
export function findingCitation(f: Finding) {
  return [
    f.title,
    exactSourceAmounts(f),
    ...f.citations.map((c) =>
      [
        c.source,
        c.locator,
        c.pdf_page ? 'Page ' + c.pdf_page : null,
        c.source_version ? 'Source version ' + c.source_version : null,
        retrievalLine(c),
        sourceReaderUrl(c),
      ]
        .filter(Boolean)
        .join(' · '),
    ),
  ]
    .filter(Boolean)
    .join('\n');
}
export function label(key: string) {
  const word = key.replaceAll('_', ' ');
  return word.charAt(0).toUpperCase() + word.slice(1);
}
export function reportVersion(report: ReportDetail) {
  return report.version ? 'Version ' + report.version : 'Draft';
}
export function filename(r: ReportDetail) {
  return (
    (r.title.replace(/[\x00-\x1f\\/:*?"<>|]/g, ' ').trim() || 'Report') +
    ' - ' +
    reportVersion(r) +
    ' - ' +
    (r.as_of || r.updated_at).slice(0, 10)
  );
}
function cell(value: Scalar | undefined) {
  let t = typeof value === 'string' ? portableSourceUrl(value) : value == null ? '' : String(value);
  // File names, payee names and citations can start with spreadsheet formula syntax.
  // Preserve signed decimal amounts as numbers when the file is opened.
  if (/^[\s]*[=+@-]/.test(t) && !/^[+-]?\d+(\.\d+)?$/.test(t)) t = "'" + t;
  return /[",\r\n]/.test(t) ? '"' + t.replaceAll('"', '""') + '"' : t;
}
export function makeCsv(r: ReportDetail, kind: ExportKind) {
  const records = r.findings.flatMap((f) =>
    (f.export_rows[kind] ?? []).map((row) => {
      if (kind !== 'payment') return row;
      const { source_link, row_locator, source_version, ...fields } = row;
      const citation = f.citations[0];
      return {
        ...fields,
        source_url: row.source_url ?? source_link ?? citation?.source_url ?? null,
        source_retrieved: row.source_retrieved ?? citation?.retrieved_at ?? null,
        row_or_page_locator: row.row_or_page_locator ?? row_locator ?? citation?.locator ?? null,
        filing_version: row.filing_version ?? source_version ?? citation?.source_version ?? null,
      } as Record<string, Scalar>;
    }),
  );
  const relationshipChart =
    kind === 'chart' && records.length > 0 && records.every((row) => !!row.relationship);
  const names = [
    ...new Set([
      ...(relationshipChart ? [] : columns[kind]),
      ...records.flatMap((row) => Object.keys(row)),
    ]),
  ];
  const rows: Scalar[][] = [
    ['report', r.title],
    ['saved_version', reportVersion(r)],
    ['as_of', r.as_of ?? r.updated_at],
  ];
  for (const c of r.contexts)
    rows.push(
      ['question', c.question],
      ['scope_and_filters', scopeText(c, r)],
      ['trail', c.trail.map((t) => t.label).join(' > ')],
      ['reopen_address', c.position],
    );
  rows.push([], names);
  for (const record of records) rows.push(names.map((k) => record[k] ?? null));
  if (kind === 'payment')
    for (const t of r.totals.filter((t) => t.type === 'payment')) {
      const total: Scalar[] = names.map(() => null);
      total[0] = 'Total of these payments (calculated)';
      total[names.indexOf('amount')] = t.amount;
      rows.push(total);
    }
  return '\uFEFF' + rows.map((row) => row.map(cell).join(',')).join('\r\n') + '\r\n';
}
export function chartCsv(records: Record<string, Scalar>[]) {
  const base = records.length && records.every((row) => !!row.relationship) ? [] : columns.chart;
  const names = [...new Set([...base, ...records.flatMap((row) => Object.keys(row))])];
  return (
    '\uFEFF' +
    [names, ...records.map((row) => names.map((key) => row[key] ?? null))]
      .map((row) => row.map(cell).join(','))
      .join('\r\n') +
    '\r\n'
  );
}
export function downloadFile(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob),
    anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = name;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30_000);
}
export function datedVersion(r: ReportDetail) {
  return (
    reportVersion(r) + ' · ' + (r.version ? 'As of ' : 'Saved ') + day(r.as_of ?? r.updated_at)
  );
}
