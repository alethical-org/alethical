// @vitest-environment jsdom

import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

vi.hoisted(() => {
  (globalThis as { __DEV__?: boolean }).__DEV__ = false;
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
});
const mocks = vi.hoisted(() => ({
  getOwnerContent: vi.fn(),
  addPosition: vi.fn(),
  editPosition: vi.fn(),
  removePosition: vi.fn(),
  findBillKey: vi.fn(),
}));
const areas = vi.hoisted(() => ({ list: vi.fn() }));
vi.mock('../../../data/profileContent', () => mocks);
vi.mock('../../../data/api', async (original) => ({
  ...(await original<object>()),
  listPolicyAreasFromApi: areas.list,
}));
const AREAS = [
  { name: 'housing', billCount: 3 },
  { name: 'taxes', billCount: 2 },
];

import { ApiError } from '../../../data/api';
import { BILL_NOT_HELD } from '../../../lib/profileContent';
import { CandidatePositionsEditor } from '../PositionsEditor';

let host: HTMLElement;
let root: Root;

beforeEach(() => {
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
  for (const fn of Object.values(mocks)) fn.mockReset();
  areas.list.mockReset();
  // jsdom draws no layout; Edit scrolls the form into view.
  Element.prototype.scrollIntoView = () => {};
  areas.list.mockResolvedValue(AREAS);
  mocks.getOwnerContent.mockResolvedValue({
    profile: { kind: 'candidate', id: 'c1' },
    positions: [],
  });
});

afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

const flush = () => act(async () => await new Promise((resolve) => setTimeout(resolve, 0)));

async function setup() {
  await act(async () => root.render(<CandidatePositionsEditor candidateId="c1" token="t" />));
  await flush();
}

function type(selector: string, value: string) {
  const node = host.querySelector(selector) as HTMLInputElement | HTMLTextAreaElement;
  const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(node), 'value')!.set!;
  act(() => {
    setter.call(node, value);
    node.dispatchEvent(new Event('input', { bubbles: true }));
  });
}

const saveButton = () =>
  [...host.querySelectorAll('button')].find((b) => b.textContent === 'Save position')!;

it('starts empty, with the site’s issue names to choose from', async () => {
  await setup();
  expect(host.textContent).toContain('No positions yet');
  const options = [...host.querySelectorAll('option')].map((o) => o.textContent);
  expect(options).toEqual(['Housing', 'Taxes']);
});

it('refuses a bill Alethical does not hold, under the Bill field', async () => {
  mocks.findBillKey.mockResolvedValue(null);
  await setup();
  type('input', 'HF 9999');
  type('textarea', 'My position');
  await act(async () => saveButton().click());
  await flush();
  const input = host.querySelector('input')!;
  expect(input.getAttribute('aria-invalid')).toBe('true');
  expect(document.getElementById(input.getAttribute('aria-describedby')!)?.textContent).toBe(
    BILL_NOT_HELD,
  );
  expect(mocks.addPosition).not.toHaveBeenCalled();
});

it('shows the same words when the API refuses the bill', async () => {
  mocks.findBillKey.mockResolvedValue('94-2026-HF5162');
  mocks.addPosition.mockRejectedValue(new ApiError(422, '{}', 'policy-ads-bill'));
  await setup();
  type('input', 'hf5162');
  type('textarea', 'My position');
  await act(async () => saveButton().click());
  await flush();
  expect(host.textContent).toContain(BILL_NOT_HELD);
});

it('saves a position with the bill key and lists it', async () => {
  mocks.findBillKey.mockResolvedValue('94-2026-HF5162');
  mocks.addPosition.mockResolvedValue({
    profile: { kind: 'candidate', id: 'c1' },
    positions: [
      {
        id: 'p1',
        issue: 'Housing',
        body: 'My position',
        bill: { bill_key: '94-2026-HF5162', title: 'x' },
        published_at: '2026-10-20T15:00:00Z',
        edited_at: null,
        version: 1,
      },
    ],
  });
  await setup();
  type('input', 'HF 5162');
  type('textarea', 'My position');
  await act(async () => saveButton().click());
  await flush();
  expect(mocks.addPosition).toHaveBeenCalledWith('t', 'candidate', 'c1', {
    issue: 'Housing',
    body: 'My position',
    bill_key: '94-2026-HF5162',
  });
  expect(host.querySelector('.pe-item')?.textContent).toContain('HF 5162');
  expect((host.querySelector('textarea') as HTMLTextAreaElement).value).toBe('');
});

it('keeps the draft and offers Try again when the save fails', async () => {
  mocks.addPosition.mockRejectedValue(new ApiError(500, 'down'));
  await setup();
  type('textarea', 'My position');
  await act(async () => saveButton().click());
  await flush();
  expect(host.querySelector('[role="alert"]')?.textContent).toContain(
    'We couldn’t complete this request',
  );
  expect((host.querySelector('textarea') as HTMLTextAreaElement).value).toBe('My position');
});

const OLD_POSITION = {
  id: 'p-old',
  issue: 'Housing',
  body: 'About last Legislature’s bill',
  bill: { bill_key: '93-2024-HF5162', title: 'x' },
  published_at: '2026-10-20T15:00:00Z',
  edited_at: null,
  version: 3,
};

it('keeps the bill a position already names when its Bill field is unchanged', async () => {
  mocks.getOwnerContent.mockResolvedValue({
    profile: { kind: 'candidate', id: 'c1' },
    positions: [OLD_POSITION],
  });
  mocks.findBillKey.mockResolvedValue('94-2026-HF5162');
  mocks.editPosition.mockResolvedValue({
    profile: { kind: 'candidate', id: 'c1' },
    positions: [{ ...OLD_POSITION, body: 'New words', version: 4 }],
  });
  await setup();
  const edit = [...host.querySelectorAll('button')].find((b) => b.textContent === 'Edit')!;
  await act(async () => edit.click());
  expect((host.querySelector('input') as HTMLInputElement).value).toBe('HF 5162');
  type('textarea', 'New words');
  await act(async () => saveButton().click());
  await flush();
  expect(mocks.findBillKey).not.toHaveBeenCalled();
  expect(mocks.editPosition).toHaveBeenCalledWith('t', 'candidate', 'c1', 'p-old', {
    issue: 'Housing',
    body: 'New words',
    bill_key: '93-2024-HF5162',
    expected_version: 3,
  });
});

it('looks a changed Bill up again when editing', async () => {
  mocks.getOwnerContent.mockResolvedValue({
    profile: { kind: 'candidate', id: 'c1' },
    positions: [OLD_POSITION],
  });
  mocks.findBillKey.mockResolvedValue('94-2026-SF1832');
  mocks.editPosition.mockResolvedValue({
    profile: { kind: 'candidate', id: 'c1' },
    positions: [OLD_POSITION],
  });
  await setup();
  const edit = [...host.querySelectorAll('button')].find((b) => b.textContent === 'Edit')!;
  await act(async () => edit.click());
  type('input', 'SF 1832');
  await act(async () => saveButton().click());
  await flush();
  expect(mocks.findBillKey).toHaveBeenCalledWith('SF 1832');
  expect(mocks.editPosition.mock.calls[0][4].bill_key).toBe('94-2026-SF1832');
});

it('blocks Save and offers Try again while the issue list cannot load', async () => {
  areas.list.mockRejectedValueOnce(new ApiError(500, 'down'));
  await setup();
  expect([...host.querySelectorAll('option')]).toHaveLength(0);
  const alert = host.querySelector('.pe-field [role="alert"]');
  expect(alert?.textContent).toContain('We couldn’t complete this request');
  expect(saveButton().getAttribute('aria-disabled')).toBe('true');
  type('textarea', 'My position');
  await act(async () => saveButton().click());
  await flush();
  expect(mocks.addPosition).not.toHaveBeenCalled();

  const retry = [...alert!.querySelectorAll('button')].find((b) => b.textContent === 'Try again')!;
  await act(async () => retry.click());
  await flush();
  expect([...host.querySelectorAll('option')].map((o) => o.textContent)).toEqual([
    'Housing',
    'Taxes',
  ]);
  expect(host.querySelector('.pe-field [role="alert"]')).toBeNull();
  expect(saveButton().getAttribute('aria-disabled')).toBeNull();
});

it('removes a position with its version and lists what is left', async () => {
  mocks.getOwnerContent.mockResolvedValue({
    profile: { kind: 'candidate', id: 'c1' },
    positions: [OLD_POSITION],
  });
  mocks.removePosition.mockResolvedValue({
    profile: { kind: 'candidate', id: 'c1' },
    positions: [],
  });
  await setup();
  const remove = host.querySelector(
    'button[aria-label="Remove position on housing"]',
  ) as HTMLButtonElement;
  await act(async () => remove.click());
  await flush();
  expect(mocks.removePosition).toHaveBeenCalledWith('t', 'candidate', 'c1', 'p-old', 3);
  expect(host.textContent).toContain('No positions yet');
  expect(host.textContent).toContain('Position removed');
});

it('keeps the position and offers Try again when Remove fails', async () => {
  mocks.getOwnerContent.mockResolvedValue({
    profile: { kind: 'candidate', id: 'c1' },
    positions: [OLD_POSITION],
  });
  mocks.removePosition.mockRejectedValue(new ApiError(500, 'down'));
  await setup();
  const remove = host.querySelector(
    'button[aria-label="Remove position on housing"]',
  ) as HTMLButtonElement;
  await act(async () => remove.click());
  await flush();
  expect(host.querySelector('.pe-item')?.textContent).toContain('About last Legislature’s bill');
  expect(host.querySelector('[role="alert"]')?.textContent).toContain(
    'We couldn’t complete this request',
  );
});
