import { useEffect } from 'react';
import { navigate, useLocation } from '../router';
import { hrefFor } from '../routes';
/** Preserve useful filters on saved links from the former three-tab directory. */
export function LegacyVendors() {
  const { search } = useLocation();
  useEffect(() => {
    const q = new URLSearchParams(search);
    const checked = q.get('tab') === 'confirmed' || q.get('kind') === 'org';
    navigate(
      hrefFor(
        'research-topic',
        { topic: 'vendors' },
        {
          rankQ: q.get('q'),
          rankYear: q.get('year'),
          verified: checked ? 'true' : null,
          legacy: checked ? 'confirmed' : null,
          paymentType: q.get('type'),
          min: q.get('min'),
          max: q.get('max'),
          rankSort: q.get('sort') === 'Itemized amount' ? 'amount' : q.get('sort'),
          from: q.get('from'),
        },
      ),
      { replace: true },
    );
  }, [search]);
  return (
    <main id="main">
      <p role="status">Opening vendors…</p>
    </main>
  );
}
