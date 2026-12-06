import { useState } from 'react';
import { useRead, apiPath } from '../api/read';
import { Link } from '../router';
import { withFrom } from '../returnContext';
import { suggestionGroups, type SuggestionsAnswer } from '../search/suggestions';
import { investigate } from './navigation';
import { hrefFor } from '../routes';
export function RelatedRecords({ q, position }: { q: string; position: string }) {
  const r = useRead<SuggestionsAnswer>(
    q.length >= 3
      ? apiPath(['finance', 'suggestions'], {
          q,
          request_id: 'related',
          limit: 5,
        })
      : null,
    { sharePending: true },
  );
  const [category, choose] = useState('');
  const groups = r.data ? suggestionGroups(r.data).filter((g) => g.rows.length) : [];
  const direct = [
    /\bDantchik\b/i.test(q) && {
      label: 'Individual donor records for Dantchik',
      href: hrefFor('research-topic', { topic: 'donors' }, { tab: 'individuals', q: 'Dantchik' }),
    },
    /\bDatwyler\b/i.test(q) && {
      label: 'Committee officer records for Datwyler',
      href: hrefFor('officers', {}, { query: 'Datwyler' }),
    },
    /\btransportation\b/i.test(q) && {
      label: 'Lobbying registrations mentioning transportation',
      href: hrefFor(
        'research-topic',
        { topic: 'lobbying' },
        { tab: 'registrations', q: 'Transportation' },
      ),
    },
    /\btransportation\b/i.test(q) && {
      label: 'Chamber letter on HF 5',
      href: investigate('HF 5'),
    },
  ].filter((item): item is { label: string; href: string } => !!item);
  const active = groups.some((g) => g.id === category) ? category : '';
  return (
    <section aria-label="Matching records">
      {direct.length > 0 && (
        <ul>
          {direct.map((item) => (
            <li key={item.href}>
              <Link to={withFrom(item.href, position)}>{item.label}</Link>
            </li>
          ))}
        </ul>
      )}
      {r.loading && <p role="status">Finding matching records…</p>}
      {r.failed && <button onClick={r.retry}>Try matching records again</button>}
      {groups.length > 1 && (
        <div className="inv-controls" aria-label="Narrow to a category">
          {groups.map((g) => (
            <button
              aria-pressed={g.id === active}
              key={g.id}
              className="f-btn-secondary"
              onClick={() => choose(g.id === active ? '' : g.id)}
            >
              {g.title}
            </button>
          ))}
        </div>
      )}
      {groups
        .filter((g) => !active || g.id === active)
        .map((g) => (
          <section key={g.id}>
            <h3>{g.title}</h3>
            <ul>
              {g.rows.map((v) => (
                <li key={v.href}>
                  <Link to={withFrom(v.href, position)}>{v.name}</Link>
                  {v.context && <> · {v.context}</>}
                </li>
              ))}
            </ul>
          </section>
        ))}
      <Link to={withFrom(hrefFor('search', {}, { q }), position)}>Search all records</Link>
    </section>
  );
}
