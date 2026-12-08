import { DirectorySaveSearch } from '../workspace/SaveSearch';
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
  fields: {
    itemized_amount: string | null;
    records: number;
    person_id?: string | null;
    total_giving_missing?: number;
  };
  profiles?: { id: string; name: string; path: string }[];
};
type Donors = { findings: Donor[]; state: string; has_more: boolean; total?: number };

export function DonorLookup({
  from,
  year,
  years,
  query,
  change,
}: {
  from: string;
  year: string;
  years?: number[];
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
    if (value) {
      p.set('year', value);
      p.delete('all_years');
    } else {
      p.delete('year');
      p.set('all_years', '1');
    }
    navigate('/research/donors' + (p.size ? '?' + p : ''), { replace: true, preserveFocus: true });
  }
  return (
    <section className="inv-donor-lookup" aria-label="Find a donor">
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
            <select value={year} onChange={(e) => setYear(e.target.value)}>
              <option value="">All years</option>
              {Array.from(new Set([...(years ?? []), ...(year ? [Number(year)] : [])]))
                .sort((a, b) => b - a)
                .map((y) => (
                  <option key={y} value={y}>
                    {y}
                  </option>
                ))}
            </select>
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
      {rows && <DirectorySaveSearch title="Donors" />}
      {rows && rows.length > 0 && (
        <>
          {typeof result.data?.total === 'number' && (
            <p role="status">
              {result.data.total.toLocaleString('en-US')} matching{' '}
              {result.data.total === 1 ? 'donor' : 'donors'}
            </p>
          )}
          {rows.some((r) => !r.fields.person_id) && (
            <p>Filed names include only contributions reported under that spelling</p>
          )}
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
                  {row.fields.itemized_amount != null && row.fields.total_giving_missing
                    ? 'Known subtotal '
                    : ''}
                  {formatMoney(row.fields.itemized_amount) ??
                    (row.fields.records ? 'Amount not reported' : 'No gifts')}{' '}
                  · {row.fields.records.toLocaleString()}{' '}
                  {row.fields.records === 1 ? 'contribution' : 'contributions'}
                </p>
                {!row.fields.person_id &&
                  row.profiles?.map((profile) => (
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
                  subjectKind={row.fields.person_id ? 'identity' : 'spelling'}
                  subjectKey={row.fields.person_id || row.title}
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
