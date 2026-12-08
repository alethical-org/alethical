import { DirectorySaveSearch } from '../workspace/SaveSearch';
import { apiPath, useFreshReadData, useRead } from '../api/read';
import type { PeoplePage } from '../pages/People';
import { Link } from '../router';
import { withFrom } from '../returnContext';
import { hrefFor } from '../routes';
import { suggestionGroups, type SuggestionsAnswer } from '../search/suggestions';
import { categoryDirectory, dashboardMatches, type Category } from './dashboardMatches';
import { dashboardSuggestionPath } from './useInvestigationMatches';

const groupKeys: Partial<Record<Category, string[]>> = {
  Committee: ['committees'],
  Lobbyist: ['lobbyists', 'principals'],
  'Vendor or service': ['got_paid', 'got_paid_independent'],
};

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
  const keys = groupKeys[category];
  const allGroupsPath = apiPath(['finance', 'name-search'], { q, limit: 50 });
  const fullPath =
    category === 'Committee'
      ? apiPath(['finance', 'name-search'], { q, limit: 50, group: 'committees' })
      : allGroupsPath;
  const broader = useFreshReadData<NonNullable<SuggestionsAnswer['money']>>(
    category === 'Committee' ? allGroupsPath : null,
    fullPath,
  );
  const suggestions = useFreshReadData<SuggestionsAnswer>(
    keys ? dashboardSuggestionPath(q) : null,
    fullPath,
    allGroupsPath,
  );
  const warmMoney =
    suggestions?.q === q && suggestions.request_id === 'dashboard' ? suggestions.money : null;
  const complete =
    warmMoney?.state === 'reported' &&
    keys?.every((key) =>
      warmMoney.groups?.some((group) => group.kind === key && group.complete === true),
    );
  const name = useRead<NonNullable<SuggestionsAnswer['money']>>(
    !people && !complete && !broader && q.trim().length >= 3 ? fullPath : null,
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
  const money = complete ? warmMoney : (broader ?? name.data);
  const relevant = (money?.groups ?? []).filter((group) => keys?.includes(group.kind));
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
        suggestionGroups({ q, request_id: '', money: { groups: relevant }, bills: [] }, Infinity),
      ).rows.filter((row) => row.category === category);
  const read = people ? directory : name;
  const unavailable =
    !people && (money?.state === 'unavailable' || relevant.some((g) => g.state === 'unavailable'));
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
      <div className="wk-search-count">
        <h1 tabIndex={-1}>{heading}</h1>
        <DirectorySaveSearch title={category} terms={q} />
      </div>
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
