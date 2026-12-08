import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { expect, it, vi } from 'vitest';
import { navigate } from '../router';
import { GivingHistory } from '../pages/GivingHistory';
import { givingRows } from '../pages/organization/data';

it('summarizes 125 gifts, preserves unknown amounts, and filters the underlying gifts', async () => {
  const host = document.createElement('div');
  document.body.append(host);
  const root = createRoot(host);
  const rows = givingRows(
    [
      {
        kind: 'donor_name',
        key: 'Donor',
        linkable: ['20222', '20502'],
        sourceUrl: 'https://example.org/board.csv',
        fetchedAt: null,
        payments: Array.from({ length: 125 }, (_, i) => ({
          recipient_registration_number: i < 120 ? '20222' : '20502',
          recipient_name: i < 120 ? 'RPM' : 'DFL',
          contributor: 'Donor',
          contributor_type: 'Individual',
          amount: i === 124 ? null : '10.25',
          received_on: '2025-10-01',
          year: 2025,
          receipt_type: 'Cash',
          in_kind: null,
          record_number: i + 1,
        })),
      },
    ],
    '/people/test',
  );
  const view = vi.fn();
  try {
    await act(async () => {
      navigate('/people/test');
      root.render(
        <GivingHistory
          rows={rows}
          state={{ loading: false, failed: false, retry: () => {} }}
          onView={view}
        />,
      );
    });
    const bars = host.querySelectorAll<HTMLButtonElement>('.giving-recipients button');
    expect(bars[0].getAttribute('aria-label')).toContain('RPM, $1,230');
    expect(host.querySelector('.giving-recipients')?.textContent).toContain(
      'Known subtotal · 1 amount missing',
    );
    expect(host.textContent).toContain('Page 1 of 13');
    await act(async () => bars[1].click());
    expect(host.querySelectorAll('.giving-rows li')).toHaveLength(5);
    expect(location.search).toContain('recipient=');
    await act(async () => host.querySelector<HTMLButtonElement>('.giving-rows button')!.click());
    expect(view.mock.calls[0][0].rows).toContainEqual({ label: 'Record', value: '121' });
  } finally {
    await act(async () => root.unmount());
    host.remove();
  }
});
