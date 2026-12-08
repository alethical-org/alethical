import type { ReactNode } from 'react';
import { apiPath, useRead } from '../../api/read';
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
  const source = citationHref(account.citation);
  return (
    <>
      <p className="f-eyebrow">
        {account.type} · {account.jurisdiction}
      </p>
      <h1 tabIndex={-1} className="f-page-title">
        {account.name}
      </h1>
      <p>Registration #{account.registration}</p>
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
      <CommitteeOfficers id={registration} year={account.year} />
    </>
  );
}
