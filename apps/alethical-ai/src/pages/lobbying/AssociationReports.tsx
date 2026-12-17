import { useState } from 'react';
import type { LobbyingPrincipal } from '@alethical/shared/lobbyingTypes';
import { PAYMENT_FILE_LABELS } from '@alethical/shared/paymentCopyDates';
import { apiPath } from '../../api/read';
import { BOARD_DIRECTORY } from '../../sourceLinks';
import { Link } from '../../router';
import { withFrom } from '../../returnContext';
import { hrefFor } from '../../routes';
import { useAddressState } from '../../ui/addressState';
import { EvidencePanel, Refused, Tabs, type Evidence } from '../../ui/controls';
import { formatMoney } from '../../ui/money';
import { OriginalFilingRows } from '../committee/OriginalFilingRows';
import { FilingMoneyFlow } from '../committee/FilingMoneyFlow';
import { PaymentTable } from '../committee/PaymentTable';
import { useYearPayments } from '../committee/useYearPayments';
import { contributionGroups, expenditureGroups, sortGroups } from '../committee/data';
import type { ReceivedPayment, MadePayment } from '../committee/types';
import {
  ProfileYear,
  type HistoryPage,
  type ObservedRoster,
  type ProfileActivityRows,
} from './ProfileRecords';
import '../committee.css';

type Account = {
  name: string | null;
  registration_number: string;
  relationship: 'owned' | 'affiliated_pac' | 'related_program' | 'related_fund';
  proof?: string | { source_url?: string | null } | null;
};
export type AssociationReport = Omit<LobbyingPrincipal, 'lobbyists'> & {
  lobbyists: ObservedRoster<LobbyingPrincipal['lobbyists']>;
  year: number | null;
  annual: { spending: string | null; explanation: string | null };
  classification: { type: string; industry: string | null; source?: string };
  activity: ProfileActivityRows;
  past_lobbyists: HistoryPage;
  campaign: {
    accounts: Account[];
    related: Account[];
    explanation: string | null;
    contributions: string | null;
  };
};

export function AnnualSpending({ record }: { record: AssociationReport }) {
  const years = record.spending.rows.flatMap((row) => (row.year == null ? [] : [row.year]));
  const year = record.year;
  if (!year) return <p className="f-scope">No annual lobbying report held</p>;
  return (
    <>
      <div className="f-view-row lbp-view-row">
        <ProfileYear
          year={year}
          from={Math.min(year, ...years)}
          through={Math.max(year, record.source_latest_year ?? year, ...years)}
        />
        <strong className="f-num">
          {formatMoney(record.annual.spending) ?? 'Total unavailable'}
        </strong>
      </div>
      {record.annual.explanation && <p className="f-scope">{record.annual.explanation}</p>}
      {record.sources.expenditures &&
        record.spending.rows
          .filter((row) => row.year === year)
          .map((row) => (
            <p key={row.record_number}>
              <a
                href={record.sources.expenditures!}
                className="f-dest"
                target="_blank"
                rel="noreferrer"
              >
                {record.sources.expenditures === BOARD_DIRECTORY
                  ? 'Board source directory'
                  : 'Board spending file'}{' '}
                · {year} · record {row.record_number}
              </a>
            </p>
          ))}
    </>
  );
}

const tabs = [
  { value: 'received', label: 'Received' },
  { value: 'made', label: 'Contributions made' },
  { value: 'expenditures', label: 'Expenses' },
] as const;

function AccountPayments({
  account,
  year,
  here,
}: {
  account: Account;
  year: number;
  here: string;
}) {
  const id = account.registration_number;
  const [address, set] = useAddressState({ ['flow' + id]: 'received' });
  const tab = tabs.find((item) => item.value === address['flow' + id]) ?? tabs[0];
  const incoming = tab.value === 'received';
  // The same complete release-pinned reads as the committee page. Only the
  // authorized expense endpoint can include links to matching invoices.
  const receipts = useYearPayments<ReceivedPayment>(
    incoming
      ? apiPath(['committees', id, 'payments'], {
          direction: 'received',
          year,
          sort: 'date',
        })
      : null,
  );
  const outgoing = useYearPayments<MadePayment>(
    !incoming
      ? apiPath(['finance', 'committees', id, 'payments'], {
          direction: 'made',
          year,
          sort: 'date',
        })
      : null,
  );
  const read = incoming ? receipts : outgoing;
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [source, setSource] = useState<Evidence | null>(null);
  const [limit, setLimit] = useState(10);
  const groups = sortGroups(
    incoming
      ? receipts.data
        ? Object.values(
            contributionGroups(
              receipts.data.payments,
              receipts.data.linkable,
              receipts.data.statements,
            ),
          ).flat()
        : []
      : outgoing.data
        ? expenditureGroups(outgoing.data.payments, outgoing.data.linkable, tab.value)
        : [],
    'total',
  );
  const sourceUrl = typeof account.proof === 'object' ? account.proof?.source_url : null;
  const title = account.name ?? `Campaign account ${id}`;
  return (
    <div className="lbl-section">
      <h3>
        <Link
          to={withFrom(
            hrefFor(
              'committee',
              { id },
              { year: String(year), tab: incoming ? undefined : tab.value },
            ),
            here,
          )}
        >
          {title} · {year}
        </Link>
      </h3>
      {sourceUrl && (
        <a className="f-dest" href={sourceUrl} target="_blank" rel="noreferrer">
          Account source
        </a>
      )}
      <Tabs
        label={title}
        value={tab.value}
        tabs={tabs}
        onChange={(value) => {
          set({ ['flow' + id]: value });
          setOpen(new Set());
          setLimit(10);
        }}
      />
      {read.failed || read.data?.state === 'unavailable' ? (
        <Refused onRetry={read.retry} retrying={read.pending}>
          Couldn’t load these payments
        </Refused>
      ) : !read.data ? (
        <p role="status">Loading payments…</p>
      ) : !groups.length ? (
        <p className="f-scope">No itemized payments held for this selection</p>
      ) : (
        <>
          <PaymentTable
            label={tab.label}
            groups={groups.slice(0, limit)}
            open={open}
            onToggle={(key) =>
              setOpen((prev) => {
                const next = new Set(prev);
                if (next.has(key)) next.delete(key);
                else next.add(key);
                return next;
              })
            }
            year={year}
            recipientTypes={tab.value === 'made'}
            jumped={null}
            here={here}
            sort="total"
            statementLevel={4}
            onView={(group, row) =>
              setSource({
                title: group.name,
                authority: 'Minnesota Campaign Finance and Public Disclosure Board',
                rows: [
                  { label: 'Filing year', value: String(year) },
                  { label: 'Registration', value: id },
                  {
                    label: 'File',
                    value: incoming
                      ? PAYMENT_FILE_LABELS.contributions
                      : PAYMENT_FILE_LABELS.expenditures,
                  },
                  { label: 'Record', value: String(row.recordNumber) },
                ],
                sourceHref:
                  'https://cfb.mn.gov/reports-and-data/self-help/data-downloads/campaign-finance/',
                sourceLabel: 'Board campaign finance files',
              })
            }
          />
          {limit < groups.length && (
            <button
              className="f-btn f-btn-secondary"
              type="button"
              onClick={() => setLimit(limit + 10)}
            >
              Show more
            </button>
          )}
        </>
      )}
      <EvidencePanel evidence={source} onClose={() => setSource(null)} />
    </div>
  );
}

export function CampaignAccounts({ record, here }: { record: AssociationReport; here: string }) {
  const { year, campaign } = record;
  const related = campaign.related;
  const sources = [
    ...new Set(related.map((a) => a.proof).filter((s): s is string => typeof s === 'string')),
  ];
  return (
    <>
      <section className="lbl-section">
        <h2 className="f-section-title">Campaign accounts{year && ` · ${year}`}</h2>
        {campaign.explanation && <p className="f-scope">{campaign.explanation}</p>}
        {campaign.contributions != null && (
          <p className="f-num">
            {formatMoney(campaign.contributions)} in itemized contributions made
          </p>
        )}
        {year != null &&
          year >= 2015 &&
          campaign.accounts.map((a) => (
            <AccountPayments
              key={a.registration_number + '-' + year}
              account={a}
              year={year}
              here={here}
            />
          ))}
      </section>
      {!!related.length && (
        <section className="lbl-section">
          <h2 className="f-section-title">Affiliated PACs and related programs</h2>
          <p className="f-scope">These accounts are separate from the association’s totals.</p>
          <ul className="lb-list">
            {related.map((a) => (
              <li key={a.registration_number}>
                <Link
                  className="lb-row lb-row-link"
                  to={withFrom(
                    hrefFor(
                      'committee',
                      { id: a.registration_number },
                      {
                        year: year && year >= 2015 ? String(year) : undefined,
                        tab: a.registration_number === '41047' ? 'independent' : 'made',
                      },
                    ),
                    here,
                  )}
                >
                  {a.name ?? a.registration_number}
                </Link>
              </li>
            ))}
          </ul>
          {sources.map((url) => (
            <a key={url} href={url} className="f-dest" target="_blank" rel="noreferrer">
              Program source
            </a>
          ))}
        </section>
      )}
      {String(record.entity_id) === '444' && (
        <section className="lbl-section">
          <h2 className="f-section-title">Contributions reported by recipients · 2022</h2>
          <OriginalFilingRows view="chamber" here={here} />
          <FilingMoneyFlow here={here} />
        </section>
      )}
    </>
  );
}
