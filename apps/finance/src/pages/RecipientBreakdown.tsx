import { Link } from '../router';
import { formatMoney } from '../ui/money';
import './givingHistory.css';

export type GivingRecipient = {
  key: string;
  name: string;
  href?: string;
  count: number;
  missing: number;
  total: string | null;
};

export function RecipientBreakdown({
  recipients,
  selected,
  onChange,
}: {
  recipients: GivingRecipient[];
  selected: string;
  onChange: (recipient: string) => void;
}) {
  const max = recipients.reduce((v, r) => Math.max(v, Math.abs(Number(r.total))), 0);
  return (
    <>
      <h3>Recipients</h3>
      <ul className="giving-recipients">
        {recipients.map((r) => (
          <li key={r.key}>
            <div>
              {r.href ? <Link to={r.href}>{r.name}</Link> : r.name}{' '}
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
              aria-pressed={selected === r.key}
              onClick={() => onChange(selected === r.key ? '' : r.key)}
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
    </>
  );
}
