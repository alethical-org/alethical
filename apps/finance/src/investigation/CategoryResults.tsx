import { apiPath, useRead } from '../api/read';
import type { PeoplePage } from '../pages/People';
import { Link } from '../router';
import { withFrom } from '../returnContext';
import { hrefFor } from '../routes';
import { suggestionGroups, type SuggestionsAnswer } from '../search/suggestions';
import { categoryDirectory, dashboardMatches, type Category } from './dashboardMatches';

export function CategoryResults({
  category,
  q,
  position,
  onClear,
}: {
  category: Category;
  q: string;
  position: string;
  onClear: () => void;
}) {
  const people = category === 'Candidate' || category === 'Legislator';
  const name = useRead<NonNullable<SuggestionsAnswer['money']>>(
    !people && q.trim().length >= 3 ? apiPath(['finance', 'name-search'], { q, limit: 50 }) : null,
    { sharePending: true },
  );
  const directory = useRead<PeoplePage>(
    people
      ? apiPath(['finance', 'people'], {
          q,
          type: category === 'Candidate' ? 'candidates' : 'legislators',
          limit: 50,
        })
      : null,
    { sharePending: true },
  );
  const items = people
    ? (directory.data?.rows ?? [])
        .filter((r) => r.kind === category.toLowerCase())
        .map((row) => ({
          name: row.name,
          context: [row.office, row.voting_area, row.year].filter(Boolean).join(' · '),
          href: hrefFor(row.kind === 'candidate' ? 'candidate' : 'legislator', {
            id: (row.kind === 'legislator' && row.slug) || row.id,
          }),
        }))
    : dashboardMatches(
        q,
        name.data ? suggestionGroups({ q, request_id: '', money: name.data, bills: [] }, 50) : [],
      ).rows.filter((row) => row.category === category);
  const read = people ? directory : name;
  const groupKeys: Partial<Record<Category, string[]>> = {
    Committee: ['committees'],
    Lobbyist: ['lobbyists', 'principals'],
    'Vendor or service': ['got_paid', 'got_paid_independent'],
  };
  const relevant = (name.data?.groups ?? []).filter((group) =>
    groupKeys[category]?.includes(group.kind),
  );
  const unavailable =
    !people &&
    (name.data?.state === 'unavailable' || relevant.some((g) => g.state === 'unavailable'));
  const more = people ? !!directory.data?.has_more : relevant.some((g) => g.has_more || g.at_least);
  const label = category.toLowerCase();
  const heading =
    items.length && !more && !unavailable
      ? `“${q}” matches ${items.length} ${label} ${items.length === 1 ? 'record' : 'records'}`
      : items.length || read.loading || read.failed || unavailable
        ? `${category} records matching “${q}”`
        : `No ${label} results for “${q}”`;
  const link = categoryDirectory(category, q);
  return (
    <section className="inv-card" aria-label="Matching records">
      <h1 tabIndex={-1}>{heading}</h1>
      {read.loading && <p role="status">Finding matching records…</p>}
      {read.failed && <button onClick={read.retry}>Try matching records again</button>}
      {unavailable && <p>Some records couldn’t be checked</p>}
      {!!items.length && (
        <ul>
          {items.map((row) => (
            <li key={row.href}>
              <Link data-return-key={row.href} to={withFrom(row.href, position)}>
                {row.name}
              </Link>
              {row.context && ' · ' + row.context}
            </li>
          ))}
        </ul>
      )}
      {(!items.length || more) && (
        <p>
          <Link to={withFrom(link, position)}>
            {category === 'Vendor or service'
              ? 'Open the vendor ranking'
              : `Open the ${category.toLowerCase()} directory`}
          </Link>
        </p>
      )}
      {!items.length && !read.loading && (
        <button type="button" onClick={onClear}>
          Show all categories
        </button>
      )}
    </section>
  );
}
