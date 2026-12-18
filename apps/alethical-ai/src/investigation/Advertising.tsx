import { useState, type ReactNode } from 'react';
import { apiPath, useRead } from '../api/read';
import { KeepFindings, type FindingChoice } from '../workspace/actions';
import { useReportPicks, useReportSelection } from '../workspace/useReportSelection';
import { MediaBuysCard } from '../pages/media/MediaBuysCard';
import { fileHref } from '../pages/media/shared';
import type { Account } from '../parts/CampaignFinance';
import { Link, useLocation } from '../router';
import { withFrom } from '../returnContext';
import { formatMoney, formatDay } from '../ui/money';
import { useAddressState } from '../ui/addressState';
import { EvidenceContent, type Finding, type Answer } from './Investigation';
import { investigate } from './navigation';
import { vendorView } from './vendorLinks';
import './vendors.css';

type Expense = {
  year?: number | null;
  number: number;
  payer: string | null;
  registration: string | null;
  payee: string | null;
  affected: string | null;
  affected_registration: string | null;
  position: string | null;
  amount: string | null;
  unpaid: string | null;
  date: string | null;
  purpose: string | null;
  source: string;
  locator: string;
  citation: Finding['citations'][number] | null;
  payment_clue?: {
    reference: string;
    station_document: string;
    citation: Finding['citations'][number];
  } | null;
  invoice?: { key: string; version: string; page: number | null } | null;
};
type Page = {
  version: string;
  file?: { dataset: string; snapshot: string };
  state: string;
  rows: Expense[];
  year: number | null;
  amount: string | null;
  records: number | null;
  has_more: boolean;
};
const money = (value: unknown) =>
  formatMoney(typeof value === 'number' || typeof value === 'string' ? value : null) ??
  'Amount unavailable';

function CaseSource({ finding, position }: { finding: Finding; position: string }) {
  return (
    <details>
      <summary>View source</summary>
      <EvidenceContent finding={finding} position={position} showAmounts={false} />
    </details>
  );
}

function useAdvertisingSelection(
  registration: string,
  year: number | 'all' | undefined,
  group: string,
  sourceVersion: string | undefined,
  title: string,
) {
  const location = useLocation();
  const scope = { kind: 'advertising', registration, year, group };
  const list = JSON.stringify(scope);
  const key = JSON.stringify([list, sourceVersion]);
  const picks = useReportPicks(key);
  const rows = picks.rows;
  const mode = useReportSelection(key, () => picks.replace([]), list);
  return {
    actions: (
      <>
        {mode.control}
        {mode.active && sourceVersion && rows.length > 0 && (
          <KeepFindings
            context={{
              question: title,
              scope,
              position: location.pathname + location.search + location.hash,
              trail: [{ label: 'Dashboard', path: '/home' }],
            }}
            sourceVersion={sourceVersion}
            findings={rows}
            onSaved={mode.onSaved}
          />
        )}
      </>
    ),
    choice: (item: FindingChoice) =>
      mode.active && (
        <label className="ad-report-choice">
          <input
            type="checkbox"
            data-report-choice={mode.choiceId}
            aria-label={'Select ' + item.title}
            checked={rows.some((r) => r.id === item.id)}
            onChange={(event) => picks.toggle(item, event.target.checked)}
          />
        </label>
      ),
  };
}

const expenseLists: Record<string, string> = {
  committee: 'Committee’s own advertising expenses',
  independent: 'Independent ads paid for by this committee',
  about: 'Outside ads about this committee',
};

function AdvertisingRows({
  registration,
  year,
  allYears,
  direction,
}: {
  registration: string;
  year?: number;
  allYears: boolean;
  direction: string;
}) {
  const location = useLocation(),
    here = location.pathname + location.search;
  const [page, go] = useState({ offset: 0, version: '' });
  const d = useRead<Page>(
    apiPath(['finance', 'media-buys', 'advertising'], {
      registration,
      year: allYears ? undefined : year,
      all_years: allYears ? 'true' : undefined,
      direction,
      ...page,
    }),
    { sharePending: true },
  );
  const selection = useAdvertisingSelection(
    registration,
    allYears ? 'all' : (year ?? d.data?.year ?? undefined),
    direction,
    d.data?.version,
    expenseLists[direction],
  );
  if (
    d.failed ||
    (d.data && (allYears ? d.data.year !== null : year !== undefined && d.data.year !== year))
  )
    return (
      <p role="alert">
        Couldn’t load advertising records{' '}
        <button onClick={() => (d.changed ? go({ offset: 0, version: '' }) : d.retry())}>
          {d.changed ? 'Reload current filings' : 'Try again'}
        </button>
      </p>
    );
  if (!d.data) return <p role="status">Loading advertising records…</p>;
  const data = d.data;
  if (data.state === 'unavailable')
    return <p>No source file held{allYears ? '' : ' for ' + (year ?? 'this year')}</p>;
  if (!data.rows.length)
    return (
      <p>
        No advertising expenses reported in this file for committee #{registration}
        {data.year ? ' in ' + data.year : ''}
      </p>
    );
  return (
    <>
      <p className="vj-amount">
        <strong>{money(data.amount)}</strong> · {data.records} advertising expenses{' '}
        {allYears ? 'across all years' : 'in ' + data.year}
      </p>
      {data.file && selection.actions}
      <ul className="vj-rows">
        {data.rows.map((r) => (
          <li key={r.number}>
            {data.file &&
              selection.choice({
                id: `${direction === 'committee' ? '' : 'independent:'}${data.file.snapshot}:${r.number}`,
                title: `${r.payee ?? 'Payee not listed'} · ${money(r.amount)} · ${r.locator}`,
              })}
            <div className="ad-expense-heading">
              <b>
                {r.payee ? (
                  <Link
                    to={vendorView(
                      {
                        vendor: r.payee,
                        year: r.year ?? data.year ?? undefined,
                        category: direction === 'committee' ? 'expenditures' : 'independent',
                      },
                      here,
                    )}
                  >
                    {r.payee}
                  </Link>
                ) : (
                  'Payee not listed'
                )}
              </b>
              <strong>{money(r.amount)}</strong>
            </div>
            <p>
              {r.payer ?? 'Payer unavailable'} · {formatDay(r.date) ?? 'Date unavailable'}
              {allYears && (r.year ? ' · Filing year ' + r.year : ' · Filing year unavailable')}
            </p>
            <p>{r.purpose ?? 'Purpose unavailable'}</p>
            {direction !== 'committee' && (
              <p>
                {r.position || 'Position unavailable'} ·{' '}
                {r.affected || 'Affected committee unavailable'}
                {r.affected_registration ? ' · #' + r.affected_registration : ''}
              </p>
            )}
            {Number(r.unpaid) > 0 && <p>Unpaid · {money(r.unpaid)}</p>}
            {r.invoice ? (
              <p>
                <b>Confirmed payment match</b> ·{' '}
                <Link
                  to={withFrom(fileHref(r.invoice.key, r.invoice.version, r.invoice.page), here)}
                >
                  Open linked invoice
                </Link>
              </p>
            ) : r.payment_clue ? (
              <div>
                <b>Possible payment match</b>
                <p>The filed purpose names “{r.payment_clue.reference}”</p>
                <CaseSource
                  position={here}
                  finding={{
                    id: r.locator,
                    title: r.payment_clue.station_document,
                    kind: 'station_document',
                    fields: {},
                    citations: [r.payment_clue.citation],
                    qualifications: [],
                  }}
                />
              </div>
            ) : (
              <p>No station invoice linked to this expense</p>
            )}
            {r.citation ? (
              <CaseSource
                finding={{
                  id: r.locator,
                  title: r.locator,
                  kind: 'expense',
                  fields: {},
                  qualifications: [],
                  citations: [r.citation],
                }}
                position={here}
              />
            ) : (
              <a href={r.source}>{r.locator}</a>
            )}
          </li>
        ))}
      </ul>
      <nav aria-label="Advertising pages" className="inv-controls">
        {page.offset > 0 && (
          <button
            onClick={() =>
              go({
                offset: Math.max(0, page.offset - 25),
                version: data.version,
              })
            }
          >
            Previous
          </button>
        )}
        {data.has_more && (
          <button onClick={() => go({ offset: page.offset + 25, version: data.version })}>
            Next
          </button>
        )}
      </nav>
    </>
  );
}

export function CommitteeAdvertising({
  registration,
  year,
  allYears = false,
}: {
  registration: string;
  allYears?: boolean;
  year?: number;
}) {
  const location = useLocation(),
    here = location.pathname + location.search;
  const [state, set] = useAddressState({ adDirection: 'committee' });
  const direction = ['committee', 'independent', 'about'].includes(state.adDirection)
    ? state.adDirection
    : 'committee';
  return (
    <div className="vj">
      <section className="inv-card vj-panel">
        <h2>Advertising</h2>
        <details>
          <summary>How records are linked</summary>
          <dl className="vj-relations">
            <div>
              <dt>Same campaign and agency</dt>
              <dd>
                Both sources name the same campaign and agency. The specific expense is unknown.
              </dd>
            </div>
            <div>
              <dt>Possible payment match</dt>
              <dd>
                A date, amount or reference points to a specific expense. The link still needs a
                supporting document.
              </dd>
            </div>
            <div>
              <dt>Confirmed payment match</dt>
              <dd>A checked source links this expense to a specific order or invoice</dd>
            </div>
          </dl>
        </details>
        <p>
          Committee #{registration}
          {allYears ? ' · All years' : year ? ' · ' + year : ''}
        </p>
        <label>
          Advertising records
          <select value={direction} onChange={(e) => set({ adDirection: e.target.value })}>
            {Object.entries(expenseLists).map(([key, label]) => (
              <option value={key} key={key}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <AdvertisingRows
          key={[registration, allYears ? 'all' : year, direction].join('/')}
          allYears={allYears}
          registration={registration}
          year={year}
          direction={direction}
        />
      </section>
      {registration === '19287' && (allYears || year === 2026) && (
        <AdvertisingDocuments registration={registration} year={2026} here={here} />
      )}
      {registration === '41047' && (allYears || year === 2022) && (
        <Link to={withFrom(investigate('Pro Jobs Majority'), here)}>
          View Pro Jobs Majority’s original spending report
        </Link>
      )}
      <details className="inv-card vj-panel">
        <summary>Station files linked to this committee</summary>
        <MediaBuysCard kind="committee" target={registration} name={'committee #' + registration} />
      </details>
    </div>
  );
}

type DocumentList = { source_version: string; findings: Finding[] };

function AdvertisingDocuments({
  registration,
  year,
  here,
}: {
  registration: string;
  year: number;
  here: string;
}) {
  const read = useRead<Record<'orders' | 'gifts', DocumentList>>(
    apiPath(['finance', 'media-buys', 'advertising', 'documents'], { registration, year }),
    { sharePending: true },
  );
  if (read.failed)
    return (
      <p role="alert">
        Couldn’t load advertising records <button onClick={read.retry}>Try again</button>
      </p>
    );
  if (!read.data) return <p role="status">Loading advertising records…</p>;
  return (
    <>
      {(['orders', 'gifts'] as const).map((group) =>
        read.data?.[group]?.findings.length ? (
          <AdvertisingDocumentList
            key={group}
            group={group}
            list={read.data[group]}
            registration={registration}
            year={year}
            here={here}
          />
        ) : null,
      )}
    </>
  );
}

function AdvertisingDocumentList({
  group,
  list,
  registration,
  year,
  here,
}: {
  group: 'orders' | 'gifts';
  list: DocumentList;
  registration: string;
  year: number;
  here: string;
}) {
  const heading = group === 'orders' ? 'Orders and invoices' : 'In-kind advertising';
  const selection = useAdvertisingSelection(
    registration,
    year,
    group,
    list.source_version,
    heading,
  );
  return (
    <section className="inv-card vj-panel">
      <h2>{heading}</h2>
      {selection.actions}
      <ul className="vj-rows">
        {list.findings.map((finding) => (
          <li key={finding.id}>
            {selection.choice(finding)}
            <h3>{finding.title}</h3>
            {group === 'orders' ? (
              <>
                <p>
                  Same campaign and agency · {String(finding.fields.advertiser)} and{' '}
                  {String(finding.fields.agency)}
                </p>
                <p>No specific campaign payment has been linked to this station buy</p>
                {finding.fields.order_number === '511377' ? (
                  <Link
                    to={vendorView(
                      { verify: 'kstp-511377', year, vendor: 'Strategic Media Services Inc' },
                      here,
                    )}
                  >
                    Verify media buy
                  </Link>
                ) : (
                  <Link to={withFrom(investigate('KSTP airtime'), here)}>
                    View separate station order and invoice
                  </Link>
                )}
              </>
            ) : (
              <Link to={withFrom(investigate('KSTP invoice 511377-1'), here)}>
                View the September 29 party purchase and campaign receipt
              </Link>
            )}
            <CaseSource finding={finding} position={here} />
          </li>
        ))}
      </ul>
    </section>
  );
}

export function CandidateAdvertising({
  candidateId,
  accounts,
  year,
}: {
  candidateId: string;
  accounts: Account[];
  year?: number;
}) {
  const [s, set] = useAddressState({ adAccount: '', adOpen: '' });
  const loc = useLocation(),
    here = loc.pathname + loc.search;
  const read = useRead<{
    registrations: {
      registration: string;
      name: string;
      year: number;
      citation: Finding['citations'][number];
    }[];
  }>(
    s.adOpen === 'yes' && !accounts.length
      ? apiPath(['finance', 'media-buys', 'advertising', 'candidate-registration'], {
          candidate_id: candidateId,
        })
      : null,
    { sharePending: true },
  );
  const held = read.data?.registrations.filter((r) => r.year === year) ?? [];
  const choices = accounts.length
    ? accounts
    : held.map((r) => ({ registrationNumber: r.registration, name: r.name, years: [r.year] }));
  const chosen = choices.find((a) => a.registrationNumber === s.adAccount) ?? choices[0];
  return (
    <section className="lg2-section">
      <details
        open={s.adOpen === 'yes'}
        onToggle={(e) => {
          const open = e.currentTarget.open;
          if (open !== (s.adOpen === 'yes')) set({ adOpen: open ? 'yes' : '' });
        }}
      >
        <summary className="f-section-title">Advertising</summary>
        {s.adOpen === 'yes' &&
          (!chosen ? (
            read.loading ? (
              <p role="status">Loading campaign registrations…</p>
            ) : read.failed ? (
              <p role="alert">
                Couldn’t load the registration <button onClick={read.retry}>Try again</button>
              </p>
            ) : (
              <p>No campaign registration linked to this candidacy</p>
            )
          ) : (
            <>
              {choices.length > 1 && (
                <label>
                  Campaign registration
                  <select
                    value={chosen.registrationNumber}
                    onChange={(e) => set({ adAccount: e.target.value })}
                  >
                    {choices.map((a) => (
                      <option key={a.registrationNumber} value={a.registrationNumber}>
                        {a.name} · #{a.registrationNumber}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              {held.map((r) => (
                <div key={r.registration}>
                  <p>
                    {r.name} · #{r.registration}
                  </p>
                  <CaseSource
                    position={here}
                    finding={{
                      id: r.registration,
                      title: r.name,
                      kind: 'campaign_registration',
                      fields: {},
                      qualifications: [],
                      citations: [r.citation],
                    }}
                  />
                </div>
              ))}
              <CommitteeAdvertising registration={chosen.registrationNumber} year={year} />
            </>
          ))}
      </details>
    </section>
  );
}

function Stage({
  title,
  children,
  source,
  here,
}: {
  title: string;
  children: ReactNode;
  source?: Finding;
  here: string;
}) {
  return (
    <li>
      <h3>{title}</h3>
      {children}
      {source && <CaseSource finding={source} position={here} />}
    </li>
  );
}

function KstpCheck({ here }: { here: string }) {
  const r = useRead<Answer>(
    apiPath(['finance', 'investigations'], {
      q: 'KSTP invoice 511377-1',
      year: 2026,
      payer: '19287',
    }),
    { sharePending: true },
  );
  if (r.failed)
    return (
      <p role="alert">
        Couldn’t load the order and invoice <button onClick={r.retry}>Try again</button>
      </p>
    );
  if (!r.data) return <p role="status">Loading order and invoice…</p>;
  const scoped = r.data.findings;
  const campaign = scoped.find((f) => f.id === 'demuth-governor-strategic-pre-general'),
    order = scoped.find((f) => f.id === 'kstp-agreement-511377'),
    bill = scoped.find((f) => f.id === 'kstp-invoice-511377-1');
  if (!order || !bill || !campaign) return <p>Source documents unavailable for this check</p>;
  const o = order.fields,
    b = bill.fields,
    c = campaign.fields;
  return (
    <>
      <h3>KSTP-TV order {String(o.order_number)}</h3>
      <p>
        {String(o.advertiser)} · {String(o.agency)} · {formatDay(String(o.flight_start))} to{' '}
        {formatDay(String(o.flight_end))}
      </p>
      <p>
        <b>Same campaign and agency</b>
      </p>
      <ol className="vj-stages">
        <Stage title="Spending reported" source={campaign} here={here}>
          <p>
            {String(c.row_count)} payments to {String(c.payee_as_filed)} · {money(c.paid)} paid
            through {formatDay(String(c.period_end))}
          </p>
          <p>No campaign payment identifies this order</p>
        </Stage>
        <Stage title="Ad ordered" source={order} here={here}>
          <p>
            {String(o.station)} · {String(o.market)} · contract {String(o.order_number)}
          </p>
          <p>Election printed on order · {String(o.election_as_filed)}</p>
          <p>Order amount not stated</p>
        </Stage>
        <Stage title="Invoiced" source={bill} here={here}>
          <p>
            Invoice {String(b.invoice_number)} · {String(b.spots_in_station_log)} spots
          </p>
          <p>
            Gross {money(b.gross_billed)} · Listed commission {money(b.listed_commission)} · Net due{' '}
            {money(b.net_amount_due)}
          </p>
          <details>
            <summary>Exact invoice amounts</summary>
            <p>
              Gross ${String(b.gross_billed)} · Listed commission ${String(b.listed_commission)} ·
              Net due ${String(b.net_amount_due)}
            </p>
          </details>
        </Stage>
        <Stage title="Payment" here={here}>
          <p>Payment to the station not established</p>
          <p>No station receipt or campaign payment identifying this invoice is held</p>
        </Stage>
        <Stage title="Airing" source={bill} here={here}>
          <p>
            The station lists {String(b.spots_in_station_log)} spot times from its program log. No
            independent airing record is held.
          </p>
        </Stage>
      </ol>
      <Link to={withFrom(investigate('KSTP invoice 511377-1'), here)}>
        Open findings and save evidence
      </Link>
    </>
  );
}

function VendorCheck({ vendor, year, here }: { vendor: string; year?: number; here: string }) {
  const r = useRead<Page>(
    apiPath(['finance', 'investigations', 'vendor-payments'], {
      vendor,
      year,
      limit: 1,
    }),
    { sharePending: true },
  );
  const approved = useRead<{
    state: string;
    records: number | null;
    paid: string | null;
    rows: { source: string; page: number }[];
  }>(
    apiPath(['finance', 'investigations', 'approved-spending'], {
      year,
      vendor,
      candidate: '19069',
      limit: 1,
    }),
    { sharePending: true },
  );
  if (!vendor) return <p>Choose a filed vendor to check its advertising records</p>;
  return (
    <>
      <h3>
        {vendor}
        {year ? ' · ' + year : ''}
      </h3>
      <ol className="vj-stages">
        <Stage title="Spending reported" here={here}>
          {r.loading && <p role="status">Loading payments…</p>}
          {r.failed && (
            <p role="alert">
              Couldn’t load payments <button onClick={r.retry}>Try again</button>
            </p>
          )}
          {r.data && (
            <p>
              {r.data.state === 'unavailable'
                ? 'Expenditure file unavailable'
                : r.data.state === 'not_reported'
                  ? 'No expenses under this filed spelling'
                  : r.data.records + ' filed payments · ' + money(r.data.amount)}
            </p>
          )}
          {approved.loading && <p role="status">Loading approved spending…</p>}
          {approved.failed && (
            <p role="alert">
              Couldn’t load approved spending <button onClick={approved.retry}>Try again</button>
            </p>
          )}
          {approved.data && (
            <p>
              {approved.data.records === null
                ? 'Approved spending coverage unavailable'
                : String(approved.data.records) +
                  ' party-approved purchases for Breazeale, Tracey House Committee · ' +
                  money(approved.data.paid) +
                  ' reported paid'}
              {approved.data.state === 'partial' ? ' · Partial coverage' : ''}
            </p>
          )}
          <Link to={vendorView({ vendor, year }, here)}>
            View expenditure file and approved spending for candidates
          </Link>
        </Stage>
        {[
          ['Ad ordered', 'No order linked to these payments'],
          ['Invoiced', 'No invoice identified for this check'],
          ['Payment', 'No receipt from an outlet held for this check'],
          ['Airing', 'No airing record held for this check'],
        ].map(([title, note]) => (
          <Stage key={title} title={title} here={here}>
            <p>{note}</p>
          </Stage>
        ))}
      </ol>
    </>
  );
}

export function VerifyMediaBuy({
  caseKey,
  vendor,
  year,
}: {
  caseKey: string;
  vendor?: string;
  year?: number;
}) {
  const loc = useLocation(),
    here = loc.pathname + loc.search;
  return (
    <section className="inv-card vj-panel vj">
      <h2>Verify media buy</h2>
      {caseKey === 'kstp-511377' && year === 2026 ? (
        <KstpCheck here={here} />
      ) : caseKey === 'vendor' && vendor === 'Four Lions Media' && year === 2026 ? (
        <VendorCheck vendor={vendor} year={year} here={here} />
      ) : (
        <p>No media buy check held for this scope</p>
      )}
    </section>
  );
}
