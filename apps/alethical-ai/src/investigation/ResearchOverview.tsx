import type { CSSProperties } from 'react';
import { Link } from '../router';
import { withFrom } from '../returnContext';
import { formatDay, formatMoney } from '../ui/money';

type Scalar = string | number | boolean | null;
type SummaryRow = {
  title: string;
  path?: string;
  fields: Record<string, Scalar>;
};
type Metric = {
  label: string;
  value: string;
  href?: string;
  breakdown?: { label: string; value: string; href?: string }[];
};
type Summary = { title: string; metrics: Metric[] };
const count = (value: Scalar | undefined) =>
  value !== undefined && value !== null && /^\d+$/.test(String(value))
    ? BigInt(String(value)).toLocaleString('en-US')
    : 'Not reported';
const amount = (value: Scalar | undefined) =>
  typeof value === 'number' ||
  (typeof value === 'string' && value.trim() !== '' && Number.isFinite(Number(value)))
    ? (formatMoney(String(value)) ?? 'Not reported')
    : 'Not reported';
const words = (value: string) => value.replaceAll('_', ' ').replace(/^./, (c) => c.toUpperCase());
export function electionResultsLabel(fields: Record<string, Scalar>) {
  if (fields.races_with_votes == null || fields.held_races == null) return 'Not held';
  const reporting = Number(fields.races_with_votes),
    all = Number(fields.held_races);
  if (reporting === 0) return 'Not reported';
  return reporting === all
    ? 'Votes reported'
    : `Votes reported for ${count(reporting)} of ${count(all)} races`;
}
export function researchOverview(
  topic: string,
  rows: SummaryRow[],
  complete: boolean,
): Summary | null {
  if (!rows.length) return null;
  if (topic === 'bills') {
    const row = rows.find((r) => r.fields.session_type === 'regular') ?? rows[0];
    if (!('recorded_roll_calls' in row.fields) || !('house_bills' in row.fields)) return null;
    const { fields } = row;
    return {
      title: row.title,
      metrics: [
        {
          label: 'Bills',
          value: count(fields.bills),
          breakdown: ['house', 'senate'].map((chamber) => ({
            label: words(chamber),
            value: count(fields[chamber + '_bills']),
            href:
              typeof fields.session_id === 'string'
                ? '/research/bills?' +
                  new URLSearchParams({
                    tab: 'bills',
                    session: fields.session_id,
                    chamber,
                  }).toString()
                : undefined,
          })),
        },
        {
          label: 'Recorded roll calls',
          value: count(fields.recorded_roll_calls),
        },
        {
          label: 'Committees with rosters',
          value: count(fields.committees_with_roster),
        },
      ],
    };
  }
  // These sources group by different identities. Only a complete answer can supply a total or latest period.
  if (!complete) return null;
  if (topic === 'campaign-finance' || topic === 'donors') {
    const key = topic === 'campaign-finance' ? 'registrations' : 'records';
    if (rows.some((r) => !/^\d+$/.test(String(r.fields[key])))) return null;
    if (topic === 'donors' && rows.length === 1 && rows[0].title === 'Not given') {
      return {
        title: 'Reported contributions',
        metrics: [
          {
            label: 'Contribution records',
            value: count(rows[0].fields.records),
          },
          {
            label: 'Itemized amount',
            value: amount(rows[0].fields.itemized_amount),
          },
        ],
      };
    }
    const total = rows.reduce((sum, r) => sum + BigInt(String(r.fields[key])), 0n);
    return {
      title: topic === 'campaign-finance' ? 'Registered accounts' : 'Contribution records',
      metrics: [
        ...(rows.length > 1
          ? [
              {
                label: topic === 'campaign-finance' ? 'Registrations' : 'Records',
                value: total.toLocaleString('en-US'),
              },
            ]
          : []),
        ...rows.map((r) => ({
          label: words(r.title),
          value: count(r.fields[key]),
          href: r.path,
        })),
      ],
    };
  }
  if (topic === 'lobbying') {
    const latest = rows
      .filter((r) => /^\d{4}$/.test(r.title))
      .sort((a, b) => b.title.localeCompare(a.title))[0];
    if (!latest) return null;
    if ('registered_lobbyists' in latest.fields) {
      const held = latest.fields;
      return {
        title: `Lobbyist register · spending in ${latest.title}`,
        metrics: [
          { label: 'Registered lobbyists', value: count(held.registered_lobbyists) },
          { label: 'Organizations represented', value: count(held.represented_organizations) },
          {
            label: 'Organizations with reported spending',
            value:
              count(held.represented_with_spending) +
              ' of ' +
              count(held.represented_organizations),
          },
        ],
      };
    }
    return {
      title: `Reporting year ${latest.title}`,
      metrics: [
        {
          label: 'Reporting organizations',
          value: count(latest.fields.reporting_organizations),
        },
        {
          label: 'Reported spending',
          value: amount(latest.fields.reported_spending),
        },
      ],
    };
  }
  if (topic === 'pcr') {
    const years = rows
      .map((r) => Number(r.fields.filing_year))
      .filter((y) => Number.isInteger(y) && y > 0);
    if (!years.length) return null;
    const latest = Math.max(...years);
    return {
      title: `Published refunds · ${latest}`,
      metrics: rows
        .filter((r) => Number(r.fields.filing_year) === latest)
        .map((r) => ({
          label:
            r.fields.summary_type === 'candidate'
              ? 'Candidate committees'
              : r.fields.summary_type === 'party_unit'
                ? 'Party units'
                : words(String(r.fields.summary_type ?? 'Summary')),
          value: amount(r.fields.reported_refunds),
        })),
    };
  }
  if (topic === 'elections') {
    const latest = rows
      .filter((r) => /^\d{4}-\d{2}-\d{2}$/.test(String(r.fields.election_date)))
      .sort((a, b) =>
        String(b.fields.election_date).localeCompare(String(a.fields.election_date)),
      )[0];
    if (!latest || !latest.fields.stage) return null;
    return {
      title: `${String(latest.fields.election_date).slice(0, 4)} ${String(latest.fields.stage).replaceAll('_', ' ')} election`,
      metrics: [
        {
          label: 'Election date',
          value: formatDay(String(latest.fields.election_date)) ?? 'Not reported',
        },
        { label: 'Races', value: count(latest.fields.held_races) },
        ...('held_candidates' in latest.fields
          ? [
              { label: 'Candidates', value: count(latest.fields.held_candidates) },
              { label: 'Results', value: electionResultsLabel(latest.fields) },
            ]
          : []),
      ],
    };
  }
  return null;
}
export function ResearchOverview({ summary, from }: { summary: Summary; from: string }) {
  return (
    <section className="inv-topic-overview" aria-labelledby="topic-period-heading">
      <h2 id="topic-period-heading">{summary.title}</h2>
      <dl
        style={
          {
            '--research-columns': Math.min(summary.metrics.length, 5),
          } as CSSProperties
        }
      >
        {summary.metrics.map((m) => (
          <div key={m.label}>
            <dt>{m.href ? <Link to={withFrom(m.href, from)}>{m.label}</Link> : m.label}</dt>
            <dd>{m.value}</dd>
            {m.breakdown && (
              <dd className="inv-topic-metric-detail">
                <ul>
                  {m.breakdown.map((b) => (
                    <li key={b.label}>
                      {b.href ? (
                        <Link to={withFrom(b.href, from)}>
                          {b.label} <strong>{b.value}</strong>
                        </Link>
                      ) : (
                        <>
                          {b.label} <strong>{b.value}</strong>
                        </>
                      )}
                    </li>
                  ))}
                </ul>
              </dd>
            )}
          </div>
        ))}
      </dl>
    </section>
  );
}
