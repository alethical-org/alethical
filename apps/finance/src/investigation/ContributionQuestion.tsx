import { apiPath, useRead } from '../api/read';
import { Link } from '../router';
import { withFrom } from '../returnContext';
import { hrefFor } from '../routes';
import type { PeoplePage, PersonDirectoryRow } from '../pages/People';

export function contributionQuestion(q: string) {
  const text = q.trim().replace(/[?!.]+$/, '');
  const yearMatch = /\s+(?:in|during|for)\s+((?:19|20)\d{2})$/i.exec(text);
  const question = yearMatch ? text.slice(0, yearMatch.index) : text;
  const match =
    /^where (?:did|does) (.+?)['’]s (?:campaign (?:money|funding|contributions)|donations|contributions) come from$/i.exec(
      question,
    ) ??
    /^where (?:are|were) (.+?)['’]s (?:campaign )?donors from$/i.exec(question) ??
    /^(?:donor geography|geography of (?:donations|contributions)) (?:for|to) (.+)$/i.exec(
      question,
    );
  if (!match || !match[1].trim()) return null;
  return { name: match[1].trim(), year: yearMatch?.[1] };
}

function financeProfile(row: PersonDirectoryRow, year?: string) {
  const page = row.kind === 'candidate' ? 'candidate' : 'legislator';
  const id = page === 'legislator' ? (row.slug ?? row.id) : row.id;
  return hrefFor(page, { id }, { tab: 'finance', ...(year ? { year } : {}) });
}

export function ContributionQuestion({
  name,
  year,
  position,
}: {
  name: string;
  year?: string;
  position: string;
}) {
  const result = useRead<PeoplePage>(apiPath(['finance', 'people'], { q: name, limit: 50 }), {
    sharePending: true,
  });
  const matches = (result.data?.rows ?? []).filter((r) => r.kind !== 'person');
  return (
    <section className="inv-card" aria-label="Contribution geography">
      <h1 tabIndex={-1}>Campaign contributions for {name}</h1>
      {result.loading && <p role="status">Finding profiles…</p>}
      {result.failed && <button onClick={result.retry}>Try loading profiles again</button>}
      {result.data &&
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
