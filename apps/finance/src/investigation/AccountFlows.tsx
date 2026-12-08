import { useResearchList } from './useResearchList';
import { apiPath } from '../api/read';
import { useAddressState } from '../ui/addressState';
import {
  DataGrid,
  usd,
  day,
  RecordLink,
  committeePage,
  FiledSource,
  ReadStatus,
  PageButtons,
  PreviousSearch,
} from './accountControls';
type Flow = {
  amount: string | null;
  records: number | null;
  state: string;
  source: string | null;
  has_more: boolean;
  confirmed?: { amount: string | null; records: number };
  registrations?: { registration: string; source: string; campaign: string }[];
  rows: {
    state?: string;
    campaign?: string;
    registration?: string;
    payer?: string;
    payee?: string;
    purpose?: string;
    kind?: string;
    date?: string;
    records?: number;
    amount?: string;
    type?: string;
    sender?: string;
    sender_registration?: string;
    recipient?: string;
    recipient_registration?: string;
    cash_paid?: string;
    possible?: boolean;
    checked?: boolean;
    side?: string;
    sources?: { source: string; side: string; row?: number }[];
    in_kind_amount?: string;
    source_original?: string;
    receipt_original?: string;
    related_party_purchase?: { vendor: string; paid: string; source: string };
  }[];
};
export function AccountFlows({
  year,
  between,
  q = '',
  offset,
  onPage,
}: {
  year: number;
  between: boolean;
  q?: string;
  offset: number;
  onPage: (n: number) => void;
}) {
  const [a, set] = useAddressState({ st: '', camp: '', filer: '', offset: '' });
  const group = a.filer ? 'records' : a.camp ? 'payers' : a.st ? 'campaigns' : 'states';
  const path = apiPath(
    ['finance', 'investigations', between ? 'account-research' : 'out-of-state-campaigns'],
    {
      year,
      q,
      offset,
      ...(!between
        ? {
            group,
            state: a.st,
            campaign: a.camp,
            payer: a.filer,
            include_other: group === 'records' ? true : undefined,
          }
        : { tab: 'contributions', category: 'between' }),
    },
  );
  const read = useResearchList<Flow>(path);
  const d = read.data;
  const go = (st: string, camp = '', filer = '') =>
    set({ st, camp, filer, offset: '' }, { replace: false });
  return (
    <section className="acct-section">
      <h2>{between ? 'Between committees' : 'Out-of-state campaigns'}</h2>
      {!between && (
        <>
          <p>Minnesota committees’ contributions to campaigns registered in other states</p>
          {a.st && (
            <nav className="acct-nav" aria-label="Out-of-state campaigns">
              <button onClick={() => go('')}>All states</button>
              <button onClick={() => go(a.st)}>{a.st}</button>
              {a.camp && <button onClick={() => go(a.st, a.camp)}>{a.camp}</button>}
            </nav>
          )}
        </>
      )}
      <ReadStatus failed={read.failed} loaded={!!d} retry={read.retry} />
      <PreviousSearch query={read.retainedQuery} />
      {d && (
        <div
          inert={read.retainedQuery !== null}
          aria-hidden={read.retainedQuery !== null || undefined}
        >
          {between && d.confirmed && (
            <p>
              Confirmed transfers · {d.confirmed.records.toLocaleString('en-US')} ·{' '}
              {d.confirmed.amount != null ? usd(d.confirmed.amount) : 'No confirmed amount held'}
            </p>
          )}
          <p>
            {d.records == null
              ? 'No source is held for this year'
              : d.records.toLocaleString('en-US') +
                (between ? ' source entries' : ' contribution records')}
            {d.amount != null && !between ? ' · ' + usd(d.amount) : ''}
          </p>
          <DataGrid
            columns={
              between
                ? ['Giver', 'Recipient', 'Reported amount', 'Evidence']
                : group === 'records'
                  ? [
                      'Date',
                      'Giver',
                      'Recipient as filed',
                      'Kind as filed',
                      'Amount',
                      'Original row',
                    ]
                  : [
                      group === 'states'
                        ? 'State'
                        : group === 'campaigns'
                          ? 'Campaign'
                          : 'Minnesota sender',
                      'Filed records',
                      'Contribution amount',
                    ]
            }
            rows={d.rows.map((r, i) => ({
              key: String(offset + i),
              cells: between
                ? [
                    <RecordLink
                      to={r.sender_registration ? committeePage(r.sender_registration, year) : null}
                    >
                      {r.sender}
                    </RecordLink>,
                    <RecordLink
                      to={
                        r.recipient_registration
                          ? committeePage(r.recipient_registration, year)
                          : null
                      }
                    >
                      {r.recipient}
                    </RecordLink>,
                    <>
                      {usd(r.amount)}
                      <small>
                        {r.kind === 'in_kind'
                          ? 'In kind · ' + usd(r.cash_paid) + ' cash paid'
                          : r.type}
                      </small>
                    </>,
                    <>
                      <small>
                        {r.checked
                          ? 'Confirmed transfer'
                          : r.possible
                            ? 'Possible match · unconfirmed'
                            : r.side + ' reported this contribution'}
                      </small>
                      {r.sources?.map((s, i) => (
                        <p key={i}>
                          <FiledSource url={s.source}>
                            {s.side}
                            {s.row ? ' · source row ' + s.row : ''}
                          </FiledSource>
                        </p>
                      ))}
                    </>,
                  ]
                : group === 'records'
                  ? [
                      day(r.date),
                      <RecordLink to={r.registration ? committeePage(r.registration, year) : null}>
                        {r.payer}
                      </RecordLink>,
                      r.payee,
                      <>
                        {r.type}
                        <small>{r.purpose}</small>
                        {!['contribution', 'committee_transfer'].includes(r.kind || '') && (
                          <small>Excluded from contribution total</small>
                        )}
                      </>,
                      usd(r.amount),
                      <FiledSource url={d.source} />,
                    ]
                  : [
                      <button
                        type="button"
                        onClick={() =>
                          group === 'states'
                            ? go(r.state!)
                            : group === 'campaigns'
                              ? go(a.st, r.campaign!)
                              : go(a.st, a.camp, r.registration!)
                        }
                      >
                        {r.state && group === 'states'
                          ? r.state === 'IA'
                            ? 'Iowa'
                            : r.state
                          : group === 'campaigns'
                            ? r.campaign
                            : r.payer}
                      </button>,
                      r.records?.toLocaleString('en-US'),
                      usd(r.amount),
                    ],
            }))}
          />
          {d.registrations?.map((r) => (
            <p key={r.registration}>
              {r.campaign} · #{r.registration} ·{' '}
              <FiledSource url={r.source}>Statement of organization</FiledSource>
            </p>
          ))}
          <PageButtons offset={offset} more={d.has_more} onPage={onPage} />
        </div>
      )}
    </section>
  );
}
