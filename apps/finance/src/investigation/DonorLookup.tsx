import { ResearchFilterPanel } from './ResearchFilterPanel';
import { apiPath, useRead } from '../api/read';
import { FollowControl, FollowListAccess } from '../following/FollowControl';
import { Link, navigate } from '../router';
import { withFrom } from '../returnContext';
import { useLiveSearch } from '../search/useLiveSearch';
import { formatMoney } from '../ui/money';

type Donor = {
  id: string;
  title: string;
  path?: string;
  fields: { itemized_amount: string | null; records: number };
  profiles?: { id: string; name: string; path: string }[];
};
type Donors = { findings: Donor[]; state: string; has_more: boolean };

export function DonorLookup({
  from,
  year,
  query,
  change,
}: {
  from: string;
  year: string;
  query: string;
  change: (q: string) => void;
}) {
  const [draft, type, apply] = useLiveSearch(query, from, change);
  const params = new URLSearchParams({ tab: 'individuals', q: query, gifts_only: 'true' });
  if (year) params.set('year', year);
  const more = '/research/donors?' + params;
  const path = query.trim()
    ? apiPath(['finance', 'research', 'donors'], {
        tab: 'individuals',
        gifts_only: true,
        q: query,
        year,
        limit: 10,
      })
    : null;
  const result = useRead<Donors>(path, { sharePending: true });
  const rows = result.dataPath === path ? result.data?.findings : undefined;
  function setYear(value: string) {
    const p = new URLSearchParams(window.location.search);
    if (value) p.set('year', value);
    else p.delete('year');
    navigate('/research/donors' + (p.size ? '?' + p : ''), { replace: true, preserveFocus: true });
  }
  return (
    <section aria-label="Find a donor">
      <form
        className="inv-controls inv-topic-search"
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          apply(draft);
          params.set('q', draft.trim());
          navigate(withFrom('/research/donors?' + params, from));
        }}
      >
        <label>
          Search donors by name
          <input
            type="search"
            value={draft}
            placeholder="Donor or employer"
            maxLength={200}
            onChange={(e) => type(e.target.value)}
          />
        </label>
        <ResearchFilterPanel clear={() => setYear('')}>
          <label>
            Filing year{' '}
            <input
              key={year}
              type="number"
              min="1900"
              max="2100"
              defaultValue={year}
              onChange={(e) => {
                const value = e.currentTarget.value;
                if (
                  (!value && !e.currentTarget.validity.badInput) ||
                  (/^\d{4}$/.test(value) && e.currentTarget.checkValidity())
                )
                  setYear(value);
              }}
            />
          </label>
        </ResearchFilterPanel>
      </form>
      {draft && (
        <button
          type="button"
          className="f-link"
          onClick={() => {
            type('');
            apply('');
          }}
        >
          Clear search
        </button>
      )}
      {path && result.loading && <p role="status">Searching…</p>}
      {path && (result.failed || result.data?.state === 'unavailable') && (
        <p role="alert">
          Donor records couldn’t load <button onClick={result.retry}>Try again</button>
        </p>
      )}
      {rows && rows.length > 0 && (
        <>
          <p>Each filed name includes only contributions reported under that spelling</p>
          <FollowListAccess />
          <ul className="inv-records">
            {rows.map((row) => (
              <li key={row.id} className="inv-record">
                <Link
                  to={withFrom(
                    row.path ??
                      '/research/donors?' +
                        new URLSearchParams({
                          subject: row.title,
                          subject_kind: 'individuals',
                          tab: 'giving-history',
                          gifts_only: 'true',
                          ...(year ? { year } : {}),
                        }),
                    from,
                  )}
                >
                  {row.title}
                </Link>
                <p>
                  {formatMoney(row.fields.itemized_amount) ?? 'Amount incomplete'} ·{' '}
                  {row.fields.records.toLocaleString()}{' '}
                  {row.fields.records === 1 ? 'contribution' : 'contributions'}
                </p>
                {row.profiles?.map((profile) => (
                  <Link
                    key={profile.id}
                    to={withFrom(
                      profile.path + (year ? '?' + new URLSearchParams({ year }) : ''),
                      from,
                    )}
                  >
                    Confirmed records for {profile.name}
                  </Link>
                ))}
                <FollowControl
                  compact
                  role="donor"
                  subjectKind="spelling"
                  subjectKey={row.title}
                  label={row.title}
                />
              </li>
            ))}
          </ul>
          {result.data?.has_more && <Link to={withFrom(more, from)}>View all matching donors</Link>}
        </>
      )}
      {rows?.length === 0 && result.data?.state === 'ready' && (
        <p role="status">No matching donors</p>
      )}
    </section>
  );
}
