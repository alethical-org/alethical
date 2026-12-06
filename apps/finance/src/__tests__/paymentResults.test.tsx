import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { expect, it, vi } from 'vitest';
import type { Finding } from '../investigation/Investigation';
import { PaymentResults } from '../investigation/PaymentResults';

function payment(
  id: string,
  registration: string | null,
  payer: string,
  payee = 'Vendor',
): Finding {
  return {
    id,
    kind: 'payment',
    title: payer + ' → ' + payee,
    fields: {
      payer_registration: registration,
      payer,
      payee_as_filed: payee,
      payment_date: '2026-10-15',
      amount: '120.50',
      purpose_as_filed: 'Printing',
    },
    citations: [{ source: 'Board', locator: 'Board expenditure download, record ' + id }],
    qualifications: [],
  };
}

it('groups confirmed registrations while keeping unknown payers and other filed spellings distinct', async () => {
  const host = document.createElement('div');
  const root = createRoot(host);
  const findings = [
    payment('1', '21', 'First'),
    payment('2', '21', 'First'),
    payment('3', null, 'Unknown'),
    payment('4', null, 'Unknown'),
    payment('5', '22', 'Second', 'VENDOR'),
  ];
  const toggle = vi.fn();
  try {
    await act(async () =>
      root.render(
        <PaymentResults
          findings={findings}
          position="/investigate?q=test"
          evidenceKey="test:source"
          exactPayee="Vendor"
          confirmed={false}
          editable
          disabled={false}
          selected={new Map([['2', {}]])}
          toggle={toggle}
          evidence={(f) => <span>Evidence {f.id}</span>}
        />,
      ),
    );
    expect(host.querySelectorAll('tbody')).toHaveLength(4);
    expect(host.querySelectorAll('tbody')[0].querySelectorAll('.discovery-payment')).toHaveLength(
      2,
    );
    expect(host.querySelector('tbody a')?.getAttribute('href')).toContain('/money/committees/21');
    expect(host.querySelector('h2')?.textContent).toContain('Reported expenditures');
    expect(host.querySelector('thead')?.textContent).toContain('Payee as filed');
    expect(host.textContent).toContain('VENDOR');
    const chosen = host.querySelector<HTMLInputElement>('input:checked')!;
    expect(chosen.getAttribute('aria-label')).toContain('record 2');
    await act(async () => chosen.click());
    expect(toggle).toHaveBeenCalledWith(findings[1], false);
    const source = host.querySelector<HTMLButtonElement>('[aria-label^="View source"]')!;
    await act(async () => source.click());
    expect(source.getAttribute('aria-expanded')).toBe('true');
    expect(host.textContent).toContain('Evidence 1');
    await act(async () => source.click());
    expect(source.getAttribute('aria-expanded')).toBe('false');
    expect(host.textContent).not.toContain('Evidence 1');
  } finally {
    await act(async () => root.unmount());
  }
});
