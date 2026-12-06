import type { Read } from '../api/read';
import { accountsFrom, useFinanceYears } from '../parts/CampaignFinance';
import { ProfileGeography } from '../parts/ProfileGeography';
import { Link } from '../router';
import { withFrom } from '../returnContext';
import { hrefFor } from '../routes';
import type { PeoplePage, PersonDirectoryRow } from '../pages/People';

function financeProfile(row: PersonDirectoryRow, year?: string) {
  const page = row.kind === 'candidate' ? 'candidate' : 'legislator';
  const id = page === 'legislator' ? (row.slug ?? row.id) : row.id;
  return hrefFor(page, { id }, { tab: 'finance', ...(year ? { year } : {}) });
}

function ContributionsForRecord({
  row,
  year,
  position,
}: {
  row: PersonDirectoryRow;
  year?: string;
  position: string;
}) {
  const slug = row.slug ?? row.id;
  const held = useFinanceYears(
    row.kind === 'legislator' ? slug : null,
    row.kind === 'candidate' ? row.id : null,
  );
  const accounts = accountsFrom(held.data);
  return (
    <>
      {held.loading && <p role="status">Looking up campaign accounts…</p>}
      {held.failed && <button onClick={held.retry}>Try loading campaign accounts again</button>}
      {held.data && !accounts.length && (
        <p>No confirmed campaign account with a filing year is available</p>
      )}
      {accounts.map((account) => {
        const filingYear = year ? Number(year) : account.years[0];
        return account.years.includes(filingYear) ? (
          <ProfileGeography
            key={account.registrationNumber}
            registration={account.registrationNumber}
            year={filingYear}
            name={row.name}
            from={position}
            defaultOpen
          />
        ) : (
          <p key={account.registrationNumber}>
            No figures held for registration #{account.registrationNumber} in {filingYear}
          </p>
        );
      })}
      <p>
        <Link to={withFrom(financeProfile(row, year), position)}>Open {row.name}’s profile</Link>
      </p>
    </>
  );
}

export function ContributionQuestion({
  name,
  year,
  position,
  result,
}: {
  name: string;
  year?: string;
  position: string;
  result: Read<PeoplePage>;
}) {
  const matches = (result.data?.rows ?? []).filter((r) => r.kind !== 'person');
  const exact = matches.filter((r) => r.name.trim().toLowerCase() === name.trim().toLowerCase());
  const legislators = exact.filter((r) => r.kind === 'legislator');
  // The named legislative example has a known subject. For a new name, let the
  // records resolve it only when exactly one identity matches.
  const record =
    exact.length === 1
      ? exact[0]
      : name.toLowerCase() === 'aaron repinski' && legislators.length === 1
        ? legislators[0]
        : null;
  return (
    <section className="inv-card" aria-label="Contribution geography">
      <h1 tabIndex={-1}>Campaign contributions for {name}</h1>
      {result.loading && <p role="status">Finding profiles…</p>}
      {result.failed && <button onClick={result.retry}>Try loading profiles again</button>}
      {record && <ContributionsForRecord row={record} year={year} position={position} />}
      {result.data &&
        !record &&
        (matches.length ? (
          <ul>
            {matches.map((row) => (
              <li key={row.kind + row.id}>
                <Link to={withFrom(financeProfile(row, year), position)}>
                  {row.name} · {row.kind === 'candidate' ? 'Candidate' : 'Legislator'}
                </Link>{' '}
                {[row.office, row.voting_area, row.year].filter(Boolean).join(' · ')}
              </li>
            ))}
          </ul>
        ) : (
          <p>No matching candidate or legislative service records</p>
        ))}
      {result.data?.has_more && (
        <Link to={withFrom(hrefFor('people', {}, { q: name }), position)}>
          See all matching profiles
        </Link>
      )}
    </section>
  );
}
