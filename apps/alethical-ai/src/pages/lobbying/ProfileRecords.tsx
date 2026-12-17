import { centralDateLabel } from '@alethical/shared/moneyLanding';
import { lobbyingRecordDonationYear } from '@alethical/shared/lobbyingTypes';
import { BOARD_DIRECTORY } from '../../sourceLinks';
import { Link, useLocation } from '../../router';
import { withFrom } from '../../returnContext';
import { hrefFor } from '../../routes';
import { useAddressState } from '../../ui/addressState';
import { Dropdown } from '../../ui/controls';
import { formatDay } from '../../ui/money';
import { ChamberPosition } from '../roles/ChamberPrograms';

export type ObservedRoster<T extends { rows: unknown[] }> = Omit<T, 'rows'> & {
  rows: Array<T['rows'][number] & { observed_at: string | null }>;
};

type Observation = {
  path?: string | null;
  snapshot_id: string;
  copied_at: string;
  source_url: string | null;
  entity_id: number;
  registration_number: string;
  principal_name: string;
  lobbyist_name: string;
};
type Activity = {
  date: string;
  registration: string;
  entity_id: number | string;
  activity: string;
  note: string;
  client: string;
  lobbyist: string;
  sources: Array<{
    url: string;
    page: number | null;
    label: string;
    locator: string;
  }>;
};
export type HistoryPage = { rows: Observation[]; next_offset: number | null };

export function useProfileQuery(person = false) {
  const { searchParams } = useLocation();
  const year = searchParams.get('year') ?? '';
  const offset = Number(searchParams.get('history_offset'));
  return {
    year:
      /^\d{4}$/.test(year) &&
      (person ? lobbyingRecordDonationYear(year) : Number(year) >= 1900 && Number(year) <= 2100)
        ? year
        : undefined,
    history_offset:
      Number.isSafeInteger(offset) && offset > 0 && offset <= 2147483647 ? offset : undefined,
  };
}

export function ProfileYear({
  year,
  from,
  through,
  all = false,
  years,
}: {
  year: number | null;
  from: number | null;
  through: number | null;
  years?: number[];
  all?: boolean;
}) {
  const [, set] = useAddressState({ year: '', recipient: '' });
  const range =
    from != null && through != null
      ? Array.from({ length: Math.max(0, through - from + 1) }, (_, i) => through - i)
      : [];
  const choices = new Set(years ?? range);
  if (year != null) choices.add(year);
  const options = [...choices]
    .sort((a, b) => b - a)
    .map((y) => ({ label: String(y), value: String(y) }));
  if (all)
    options.unshift({
      label: from != null && through != null ? `All years (${from}–${through})` : 'All years',
      value: 'all',
    });
  if (!options.length) return null;
  return (
    <Dropdown
      name={all ? 'Filing year' : 'Spending report year'}
      options={options}
      value={year == null ? 'all' : String(year)}
      onChange={(value) => set({ year: value, recipient: '' })}
    />
  );
}

export function EarlierRosters({
  page,
  here,
  principal = false,
}: {
  page: HistoryPage;
  here: string;
  principal?: boolean;
}) {
  const [{ history_offset }, set] = useAddressState({ history_offset: '' });
  const offset = Number(history_offset) || 0;
  return (
    <>
      <h3>Earlier registrations</h3>
      <p className="f-scope">
        {page.rows.length
          ? 'Roster dates show when a listing was observed. Start and end dates are unconfirmed.'
          : 'No earlier listings held for this selection'}
      </p>
      {page.rows.length > 0 && (
        <ul className="lb-list">
          {page.rows.map((row) => {
            const id = principal ? row.registration_number : String(row.entity_id);
            return (
              <li key={[row.snapshot_id, id, row.principal_name].join(':')} className="lb-row">
                {row.path === null ? (
                  <span className="lb-row-name">
                    {principal ? row.lobbyist_name : row.principal_name}
                  </span>
                ) : (
                  <Link
                    className="lb-row-name"
                    to={withFrom(
                      hrefFor(principal ? 'lobbyist' : 'principal', { id }, { earlier: '1' }),
                      here,
                    )}
                  >
                    {principal ? row.lobbyist_name : row.principal_name}
                  </Link>
                )}
                {row.source_url ? (
                  <a className="f-dest" href={row.source_url} target="_blank" rel="noreferrer">
                    {row.source_url === BOARD_DIRECTORY ? 'Board source directory · ' : ''}Roster
                    copied {centralDateLabel(row.copied_at)}
                  </a>
                ) : (
                  <span>Roster copied {centralDateLabel(row.copied_at)}</span>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {offset > 0 && (
        <button
          type="button"
          className="f-btn f-btn-secondary"
          onClick={() => set({ history_offset: offset <= 50 ? '' : String(offset - 50) })}
        >
          Previous listings
        </button>
      )}
      {page.next_offset != null && (
        <button
          type="button"
          className="f-btn f-btn-secondary"
          onClick={() => set({ history_offset: String(page.next_offset) })}
        >
          Next listings
        </button>
      )}
    </>
  );
}

export function ProfileActivity({
  rows,
  here,
  principal = false,
}: {
  rows: Activity[];
  here: string;
  principal?: boolean;
}) {
  // Use the existing page-level citations and the exact provisions of HF 5.
  const isChamber = (row: Activity) =>
    String(row.entity_id) === '444' && row.registration === '5013';
  const chamber = rows.some(isChamber);
  const rest = rows.filter((row) => !isChamber(row));
  return (
    <>
      {chamber && <ChamberPosition here={here} signer={!principal} />}
      {(!chamber || rest.length > 0) && (
        <section className="lbl-section">
          <h2 className="f-section-title">{principal ? 'Bills and positions' : 'Activity'}</h2>
          {!rest.length ? (
            <p className="f-scope">
              {principal
                ? 'No documented bill positions held for this association'
                : 'No dated lobbying activity is linked to this registration'}
            </p>
          ) : (
            <ul className="lb-dated">
              {rest.map((row) => (
                <li key={row.date + row.registration + row.activity}>
                  <h3>{row.activity}</h3>
                  <p>
                    {formatDay(row.date)} ·{' '}
                    <Link
                      to={withFrom(
                        hrefFor(principal ? 'lobbyist' : 'principal', {
                          id: principal ? row.registration : String(row.entity_id),
                        }),
                        here,
                      )}
                    >
                      {principal ? row.lobbyist : row.client}
                    </Link>
                  </p>
                  <p>{row.note}</p>
                  {row.sources.map((source) => (
                    <p key={source.url + source.page}>
                      <a
                        href={source.url + (source.page ? '#page=' + source.page : '')}
                        target="_blank"
                        rel="noreferrer"
                      >
                        {source.label}
                        {source.page ? ' · page ' + source.page : ''}
                      </a>{' '}
                      · {source.locator}
                    </p>
                  ))}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </>
  );
}
export type ProfileActivityRows = Activity[];
