import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it } from 'vitest';
import { FindingView } from '../workspace/FindingView';
import type { Finding } from '../workspace/api';

it('shows the date and amount from the frozen payment without changing its printed fields', () => {
  const finding: Finding = {
    id: 'held:11',
    evidence_key: 'held:11',
    kind: 'payment',
    title: 'Example payment',
    context_ids: [],
    fields: { Date: '2026-10-13', Amount: '203.8600' },
    citations: [],
    qualifications: [],
    export_rows: { payment: [{ payment_date: '2026-10-13', amount: '203.8600' }] },
  };
  const host = document.createElement('div');
  host.innerHTML = renderToStaticMarkup(<FindingView finding={finding} />);
  expect(host.textContent).toContain('Oct 13, 2026');
  expect(host.textContent).toContain('$203');
  expect(host.textContent).not.toMatch(/Date not reported|Amount not reported/);
});
