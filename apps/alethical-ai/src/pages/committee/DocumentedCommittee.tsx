import type { ReactNode } from 'react';
import { FollowControl } from '../../following/FollowControl';
import { campaignMoneyHistoryYears } from '@alethical/shared/campaignMoneyYears';
import { apiPath, useRead } from '../../api/read';
import { useAddressState } from '../../ui/addressState';
import { Tabs } from '../../ui/controls';
import { ScrollingTabs } from '../../ui/scrollingTabs';
import { CommitteeAdvertising } from '../../investigation/Advertising';
import { TABS, isTab } from './data';
import { ReportHistory, yearReset } from './AllYears';
import { Figures } from './Figures';
import type { ReportFigures } from './types';
import { citationAction, citationHref } from '../../sourceLinks';
import type { Citation } from '../../workspace/api';
import { CommitteeOfficers } from '../roles/OfficerRecords';

type DocumentedAccount = {
  name: string;
  registration: string;
  jurisdiction: string;
  type: string;
  year: number;
  citation: Citation;
};

/** A dated identity record can outlive the payment register. Sources never imply current status. */
export function DocumentedCommittee({
  registration,
  children,
}: {
  registration: string;
  children: ReactNode;
}) {
  const path = apiPath(['finance', 'role-records'], {
    view: 'officers',
    grouped: true,
    committee: registration,
    limit: 100,
  });
  const read = useRead<{ documented_account?: DocumentedAccount | null }>(path, {
    sharePending: true,
  });
  const account = read.dataPath === path ? read.data?.documented_account : null;
  if (!account || account.registration !== registration) {
    if (read.notFound || (read.dataPath === path && read.data)) return <>{children}</>;
    if (read.failed)
      return (
        <section role="alert">
          Couldn’t load committee records <button onClick={read.retry}>Try again</button>
        </section>
      );
    return <p role="status">Loading committee records…</p>;
  }
  return <DocumentedProfile account={account} />;
}

function DocumentedProfile({ account }: { account: DocumentedAccount }) {
  const [address, set] = useAddressState({
    tab: 'individuals',
    year: String(account.year),
    report: '',
    report_snapshot: '',
  });
  const years = [...new Set([...campaignMoneyHistoryYears(), account.year])].sort((a, b) => b - a);
  const year = years.includes(Number(address.year)) ? Number(address.year) : account.year;
  const allYears = address.year === 'all';
  const advertising = address.tab === 'advertising';
  const tab = isTab(address.tab) ? address.tab : 'individuals';
  const figures = useRead<ReportFigures>(
    advertising || allYears
      ? null
      : apiPath(['finance', 'committees', account.registration, 'report-figures'], { year }),
    { acceptData: (data) => data.state !== 'unavailable' },
  );
  const source = citationHref(account.citation);
  return (
    <>
      <p className="f-eyebrow">
        {account.type} · {account.jurisdiction}
      </p>
      <h1 tabIndex={-1} className="f-page-title">
        {account.name}
      </h1>
      <p>Registration number {account.registration}</p>
      <FollowControl
        role="committee"
        subjectKind="registration"
        subjectKey={account.registration}
        label={account.name}
        registrationSubject={(['committee', 'party unit', 'fund'] as const).find((type) =>
          account.type.toLowerCase().endsWith(type),
        )}
      />
      {source && (
        <p>
          <a href={source} target="_blank" rel="noreferrer">
            {citationAction(account.citation, account.citation.locator || account.citation.source)}
          </a>
        </p>
      )}
      <p className="f-scope">
        Current registration status and complete financial totals are unavailable from this record
      </p>
      <Tabs
        label="Account records"
        tabs={[
          { value: 'money', label: 'Campaign finance' },
          { value: 'advertising', label: 'Advertising' },
        ]}
        value={advertising ? 'advertising' : 'money'}
        onChange={(value) =>
          set({ tab: value === 'money' ? 'individuals' : value }, { replace: false })
        }
      />
      <div className="acct-controls">
        <label>
          Year
          <select
            value={allYears ? 'all' : year}
            onChange={(event) =>
              set({ ...yearReset, year: event.target.value }, { replace: false })
            }
          >
            <option value="all">All years</option>
            {years.map((y) => (
              <option key={y}>{y}</option>
            ))}
          </select>
        </label>
      </div>
      {advertising ? (
        <CommitteeAdvertising
          registration={account.registration}
          year={allYears ? undefined : year}
          allYears={allYears}
        />
      ) : (
        <>
          <CommitteeOfficers id={account.registration} year={allYears ? 'all' : year} />
          <h2 className="f-section-title">Campaign finance</h2>
          {allYears ? (
            <ReportHistory registration={account.registration} />
          ) : (
            <>
              <Figures
                read={figures}
                year={year}
                report={address.report}
                snapshot={address.report_snapshot}
                unavailableYear={!!address.report && Number(address.year) !== year}
                onReport={(report) =>
                  set({
                    report,
                    report_snapshot: report ? (figures.data?.snapshot_id ?? '') : '',
                  })
                }
              />
              <div className="cmt-tab-row">
                <ScrollingTabs
                  label="Contribution kinds and expenditures"
                  tabs={TABS}
                  value={tab}
                  scrollButtons
                  onChange={(value) => set({ tab: value }, { replace: false })}
                />
              </div>
              <p className="cmt-none">None held for {year}</p>
            </>
          )}
        </>
      )}
    </>
  );
}
