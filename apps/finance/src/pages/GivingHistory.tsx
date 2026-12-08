import { useMemo } from 'react';
import { Link } from '../router';
import { useAddressState } from '../ui/addressState';
import type { Evidence } from '../ui/controls';
import { formatMoney } from '../ui/money';
import { sumAmounts } from './committee/data';
import type { GiftRow } from './organization/data';
import type { Load } from './organization/useLoad';
import './givingHistory.css';

export function GivingHistory({
  rows,
  state,
  onView,
}: {
  rows: GiftRow[];
  state: Pick<Load<unknown>, 'loading' | 'failed' | 'retry'>;
  onView: (record: Evidence) => void;
}) {
  const [scope, set] = useAddressState({
    givingYear: new URLSearchParams(window.location.search).get('year') ?? '',
    recipient: '',
    giftSort: '',
    giftPage: '',
  });
  const years = [
    ...new Set(rows.flatMap((r) => (r.filingYear === null ? [] : [r.filingYear]))),
  ].sort((a, b) => b - a);
  const period = useMemo(
    () =>
      rows.filter(
        (r) =>
          !scope.givingYear ||
          scope.givingYear === 'all' ||
          String(r.filingYear) === scope.givingYear,
      ),
    [rows, scope.givingYear],
  );
  const recipients = useMemo(() => {
    const groups = new Map<string, GiftRow[]>();
    for (const gift of period) {
      const group = groups.get(gift.recipientKey);
      if (group) group.push(gift);
      else groups.set(gift.recipientKey, [gift]);
    }
    return [...groups]
      .map(([key, gifts]) => ({
        key,
        name: gifts[0].title,
        link: gifts.find((g) => g.links.length)?.links[0],
        count: gifts.length,
        missing: gifts.filter((g) => g.filedAmount === null).length,
        total: gifts.every((g) => g.filedAmount === null)
          ? null
          : sumAmounts(gifts.flatMap((g) => (g.filedAmount === null ? [] : [g.filedAmount]))),
      }))
      .sort(
        (a, b) =>
          Number(a.total === null) - Number(b.total === null) ||
          Number(b.total) - Number(a.total) ||
          a.name.localeCompare(b.name),
      );
  }, [period]);
  const known = period.flatMap((gift) => (gift.filedAmount === null ? [] : [gift.filedAmount]));
  const missing = period.length - known.length;
  const total = known.length ? formatMoney(sumAmounts(known)) : null;
  const max = recipients.reduce((v, r) => Math.max(v, Math.abs(Number(r.total))), 0);
  const list = period.filter((r) => !scope.recipient || r.recipientKey === scope.recipient);
  if (scope.giftSort === 'largest')
    list.sort(
      (a, b) =>
        Number(a.filedAmount === null) - Number(b.filedAmount === null) ||
        Number(b.filedAmount) - Number(a.filedAmount),
    );
  const pages = Math.max(1, Math.ceil(list.length / 10));
  const page = Math.min(pages, Math.max(1, parseInt(scope.giftPage, 10) || 1));
  return (
    <section className="giving-history" aria-labelledby="person-giving">
      <h2 id="person-giving">Giving history</h2>
      {state.loading && <p role="status">Loading giving history…</p>}
      {state.failed && (
        <p role="alert">
          Couldn’t load giving history <button onClick={state.retry}>Try again</button>
        </p>
      )}
      {((!state.failed && !state.loading) || rows.length > 0) && (
        <>
          <label>
            Filing year{' '}
            <select
              value={scope.givingYear || 'all'}
              onChange={(e) => set({ givingYear: e.target.value, recipient: '', giftPage: '' })}
            >
              <option value="all">All years</option>
              {years.map((y) => (
                <option key={y}>{y}</option>
              ))}
            </select>
          </label>
          <p>
            {period.length} {period.length === 1 ? 'gift' : 'gifts'}
            {total && ' · ' + (missing ? 'Known subtotal ' : 'Total giving ') + total}
            {missing > 0 &&
              ' · ' + missing + (missing === 1 ? ' amount missing' : ' amounts missing')}
          </p>
          <h3>Recipients</h3>
          <ul className="giving-recipients">
            {recipients.map((r) => (
              <li key={r.key}>
                <div>
                  {r.link ? <Link to={r.link.href}>{r.name}</Link> : r.name}{' '}
                  <small>
                    {r.count} {r.count === 1 ? 'contribution' : 'contributions'}
                  </small>
                </div>
                <button
                  type="button"
                  aria-label={
                    r.name +
                    ', ' +
                    (formatMoney(r.total) ?? 'Amount not given') +
                    (r.missing ? ', ' + r.missing + ' amounts missing' : '')
                  }
                  aria-pressed={scope.recipient === r.key}
                  onClick={() =>
                    set({
                      recipient: scope.recipient === r.key ? '' : r.key,
                      giftPage: '',
                    })
                  }
                >
                  <span className="giving-track" aria-hidden="true">
                    <span
                      style={{
                        width: (max ? (100 * Math.abs(Number(r.total))) / max : 0) + '%',
                      }}
                    />
                  </span>
                  <strong>{formatMoney(r.total) ?? 'Amount not given'}</strong>
                </button>
                {r.missing > 0 && r.total !== null && (
                  <small>
                    Known subtotal · {r.missing}{' '}
                    {r.missing === 1 ? 'amount missing' : 'amounts missing'}
                  </small>
                )}
              </li>
            ))}
          </ul>
          <h3>Contributions</h3>
          {scope.recipient && (
            <button
              type="button"
              className="f-btn f-btn-secondary"
              onClick={() => set({ recipient: '', giftPage: '' })}
            >
              Clear recipient filter
            </button>
          )}
          <label>
            Sort by{' '}
            <select
              value={scope.giftSort}
              onChange={(e) => set({ giftSort: e.target.value, giftPage: '' })}
            >
              <option value="">Newest first</option>
              <option value="largest">Largest gift</option>
            </select>
          </label>
          <ul className="giving-rows">
            {list.slice((page - 1) * 10, page * 10).map((g) => (
              <li key={g.key}>
                <strong>{g.amount}</strong>{' '}
                {g.links[0] ? <Link to={g.links[0].href}>{g.title}</Link> : g.title}
                <span>{g.note}</span>
                {g.evidence && (
                  <button type="button" className="f-link" onClick={() => onView(g.evidence!)}>
                    View source
                  </button>
                )}
              </li>
            ))}
          </ul>
          {!list.length && <p>No contributions for this selection</p>}
          {pages > 1 && (
            <nav aria-label="Contribution pages">
              <button disabled={page <= 1} onClick={() => set({ giftPage: String(page - 1) })}>
                Previous
              </button>
              <span>
                Page {page} of {pages}
              </span>
              <button disabled={page >= pages} onClick={() => set({ giftPage: String(page + 1) })}>
                Next
              </button>
            </nav>
          )}
        </>
      )}
    </section>
  );
}
