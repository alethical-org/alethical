import './raceCandidateRows.css';
import type { ReactNode } from 'react';
import { Link } from '../router';
import { hrefFor } from '../routes';
import { withFrom } from '../returnContext';

export type RaceCandidate = {
  selection_id?: string;
  name: string;
  party: string | null;
  write_in: boolean;
  path?: string;
  accounts?: { name: string; path: string }[];
  account_evidence_unavailable?: boolean;
  service?: string;
  votes?: number | null;
  outcome?: string | null;
  outcome_source?: string;
};

export function RaceCandidateRows({
  candidates,
  results,
  mobile,
  year,
  position,
  selectCandidate,
}: {
  candidates: RaceCandidate[];
  results: boolean;
  mobile: boolean;
  year: string;
  position: string;
  selectCandidate?: (candidate: RaceCandidate) => ReactNode;
}) {
  const columns = results
    ? ['Candidate', 'Result', 'Votes']
    : ['Candidate', 'Party', 'Campaign account', 'Service'];
  function cells(candidate: RaceCandidate): ReactNode[] {
    const name = candidate.write_in ? (
      candidate.name
    ) : (
      <Link
        to={withFrom(
          candidate.path ??
            hrefFor(
              'research-topic',
              { topic: 'elections' },
              {
                tab: 'races-and-candidates',
                mode: 'candidates',
                q: candidate.name,
                year,
              },
            ),
          position,
        )}
      >
        {candidate.name}
      </Link>
    );
    if (results)
      return [
        name,
        candidate.write_in ? (
          'Write-in total'
        ) : candidate.outcome && candidate.outcome_source ? (
          <a href={candidate.outcome_source} target="_blank" rel="noreferrer">
            {candidate.outcome === 'elected' ? 'Elected' : 'Not elected'}
          </a>
        ) : (
          'Pending'
        ),
        candidate.votes?.toLocaleString('en-US') ?? 'Not reported',
      ];
    return [
      name,
      candidate.party || 'Party not recorded',
      candidate.accounts?.length
        ? candidate.accounts.map((a) => (
            <div key={a.path}>
              <Link to={withFrom(a.path, position)}>{a.name}</Link>
            </div>
          ))
        : candidate.write_in
          ? '—'
          : candidate.account_evidence_unavailable
            ? 'Account source unavailable'
            : 'No campaign account linked',
      candidate.service ? (
        <Link to={withFrom(candidate.service, position)}>Legislator profile</Link>
      ) : (
        '—'
      ),
    ];
  }
  if (mobile)
    return (
      <ul className="inv-records">
        {candidates.map((candidate, ix) => {
          const [name, ...facts] = cells(candidate);
          return (
            <li className="inv-record" key={ix}>
              <div className="inv-mobile-record-title">
                <h4>{name}</h4>
                {selectCandidate?.(candidate)}
              </div>
              <dl>
                {facts.map(
                  (fact, i) =>
                    fact !== '—' && (
                      <div style={{ display: 'contents' }} key={columns[i + 1]}>
                        <dt>{columns[i + 1]}</dt>
                        <dd>{fact}</dd>
                      </div>
                    ),
                )}
              </dl>
            </li>
          );
        })}
      </ul>
    );
  return (
    <div className="inv-table-wrap">
      <table>
        <thead>
          <tr>
            {selectCandidate && (
              <th scope="col" className="inv-research-select-cell">
                <span className="f-visually-hidden">Select candidate</span>
              </th>
            )}
            {columns.map((c) => (
              <th scope="col" key={c}>
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {candidates.map((c, ix) => {
            const [name, ...facts] = cells(c);
            return (
              <tr key={ix}>
                {selectCandidate && (
                  <td className="inv-research-select-cell">{selectCandidate(c)}</td>
                )}
                <th scope="row">{name}</th>
                {facts.map((fact, i) => (
                  <td key={columns[i + 1]}>{fact}</td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
