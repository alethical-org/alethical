// @vitest-environment jsdom
import React, { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { CAMPAIGN_MONEY_COLORS as c } from '../../../lib/campaignMoneyColors';
import { theme as t } from '../../../theme/tokens';
import { MoneyYearGroups } from '../MoneyYearGroups';
import { campaignMoneyHistoryYears } from '../../../lib/campaignMoneyYears';
import { YearControl } from '../YearControl';

let mount: HTMLDivElement;
let root: Root;
beforeEach(() => {
  vi.stubGlobal('matchMedia', () => ({ matches: true }));
  (
    globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT: boolean }
  ).IS_REACT_ACT_ENVIRONMENT = true;
  mount = document.createElement('div');
  document.body.append(mount);
  root = createRoot(mount);
});
afterEach(() => {
  act(() => root.unmount());
  mount.remove();
  vi.unstubAllGlobals();
});

function color(value: string) {
  const element = document.createElement('div');
  element.style.color = value;
  return element.style.color;
}

function pointerEnter(element: HTMLElement) {
  const event = new Event('pointerenter');
  Object.defineProperty(event, 'pointerType', { value: 'mouse' });
  element.dispatchEvent(event);
}

describe('shared campaign money year buttons', () => {
  it.each(['committee', 'profile'] as const)(
    'keeps selection and named-only information on %s',
    (surface) => {
      const onSelect = vi.fn();
      const draw = (year: number | 'all') =>
        act(() =>
          root.render(
            <YearControl
              surface={surface}
              year={year}
              years={[2026, 2025, 2024]}
              namesOnlyYears={new Set([2024])}
              onSelect={onSelect}
            />,
          ),
        );
      draw(2026);
      const buttons = [...mount.querySelectorAll<HTMLElement>('[role="button"]')];
      expect(buttons.map((button) => button.getAttribute('aria-label'))).toEqual([
        'All years',
        '2026',
        '2025',
        '2024, itemized contributions only',
      ]);
      expect(buttons.map((button) => button.getAttribute('aria-pressed'))).toEqual([
        'false',
        'true',
        'false',
        'false',
      ]);
      expect(getComputedStyle(buttons[1]).backgroundColor).toBe(color(c.text));
      expect(getComputedStyle(buttons[3]).borderStyle).toBe('dashed');
      const label = [...mount.querySelectorAll('div')].find(
        (element) => element.textContent === 'Year',
      )!;
      expect(getComputedStyle(label).fontWeight).toBe('400');
      for (const button of buttons) {
        expect(getComputedStyle(button).borderTopLeftRadius).toBe('10px');
        expect(getComputedStyle(button).borderBottomRightRadius).toBe('10px');
        expect(getComputedStyle(button).minHeight).toBe('44px');
        expect(getComputedStyle(button.firstElementChild!).fontWeight).toBe('400');
      }
      act(() => buttons[0].click());
      expect(onSelect).toHaveBeenLastCalledWith('all');
      draw('all');
      expect(buttons.filter((button) => button.getAttribute('aria-pressed') === 'true')).toEqual([
        buttons[0],
      ]);
      act(() => buttons[2].click());
      expect(onSelect).toHaveBeenLastCalledWith(2025);
      draw(2025);
      expect(buttons.map((button) => button.getAttribute('aria-pressed'))).toEqual([
        'false',
        'false',
        'true',
        'false',
      ]);
    },
  );

  it('loads annual records on approach without reading a decade of payments on first paint', () => {
    const observers: Array<(entries: { isIntersecting: boolean }[]) => void> = [];
    const disconnect = vi.fn();
    vi.stubGlobal(
      'IntersectionObserver',
      class {
        constructor(callback: (entries: { isIntersecting: boolean }[]) => void) {
          observers.push(callback);
        }
        observe() {}
        disconnect = disconnect;
      },
    );
    const years = campaignMoneyHistoryYears();
    act(() =>
      root.render(<MoneyYearGroups>{(year) => <span>Report {year}</span>}</MoneyYearGroups>),
    );
    expect(mount.textContent).toContain(`Report ${years[0]}`);
    expect(mount.textContent).not.toContain(`Report ${years[1]}`);
    act(() => observers[0]([{ isIntersecting: true }]));
    expect(mount.textContent).toContain(`Report ${years[1]}`);
    expect(mount.textContent).not.toContain('Report 2015');
    const oldest = mount.querySelector<HTMLElement>(
      '[aria-label="Filing year 2015"] [role="button"]',
    )!;
    act(() => oldest.click());
    expect(mount.textContent).toContain('Report 2015');
    expect(disconnect).toHaveBeenCalledTimes(2);
  });

  it('lets a long year history wrap without shrinking the digits', () => {
    act(() =>
      root.render(
        <YearControl
          year={2026}
          years={Array.from({ length: 12 }, (_, index) => 2026 - index)}
          fullWidth
          onSelect={vi.fn()}
        />,
      ),
    );
    expect(getComputedStyle(mount.querySelector('[role="group"]')!).flexWrap).toBe('wrap');
    const buttons = [...mount.querySelectorAll('[role="button"]')];
    expect(buttons).toHaveLength(13);
    for (const button of buttons) {
      const style = getComputedStyle(button);
      expect(style.flexShrink).toBe('0');
      expect(style.flexBasis).toBe('auto');
      expect(style.minWidth).toBe('76px');
    }
  });

  it('uses a green boundary on hover without replacing the black selected block', () => {
    act(() => root.render(<YearControl year={2026} years={[2026, 2025]} onSelect={vi.fn()} />));
    const [, selected, unselected] = [...mount.querySelectorAll<HTMLElement>('[role="button"]')];

    act(() => {
      pointerEnter(unselected);
    });
    expect(getComputedStyle(unselected).borderColor).toBe(color(t.colors.brand.base));

    act(() => pointerEnter(selected));
    expect(getComputedStyle(selected).backgroundColor).toBe(color(t.colors.text.primary));
    expect(getComputedStyle(selected).borderColor).toBe(color(t.colors.text.primary));
    expect(getComputedStyle(selected).outlineStyle).toBe('none');
  });
});
