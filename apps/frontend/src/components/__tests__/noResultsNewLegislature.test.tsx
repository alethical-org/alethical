// @vitest-environment jsdom
// A new Legislature takes office about a week before its first bills are filed.
// With no filters, its empty bill list says so and links to the last Legislature's
// bills, instead of blaming filters the reader never set.
import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, describe, expect, it, vi } from 'vitest';

vi.hoisted(() => {
  (globalThis as { __DEV__?: boolean }).__DEV__ = false;
});
vi.mock('react-native-svg', () => ({
  default: () => null,
  Svg: () => null,
  Path: () => null,
  Circle: () => null,
  Polygon: () => null,
  Rect: () => null,
  Line: () => null,
  G: () => null,
}));
vi.mock('../../theme/primitives', () => ({
  Container: () => null,
  Footer: () => null,
  PageBackground: () => null,
  TopNav: () => null,
}));
vi.mock('../../hooks/useHistoryScrollRestoration', () => ({
  useHistoryScrollRestoration: () => ({}),
}));
vi.mock('@react-navigation/native', () => ({ useNavigation: () => ({ navigate: vi.fn() }) }));
vi.mock('../../hooks/useResponsive', () => ({
  useResponsive: () => ({ isMobile: false, isTablet: false, isDesktop: true }),
}));

import { NoResults } from '../search/searchPieces';
import { previousLegislatureSession } from '../../lib/sessionLabel';

afterEach(() => {
  document.body.innerHTML = '';
  vi.unstubAllGlobals();
});

async function render(node: React.ReactElement) {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
  const host = document.createElement('div');
  document.body.append(host);
  await act(async () => createRoot(host).render(node));
  return host;
}

describe('empty bill list for a new Legislature', () => {
  it('says no bills yet and links to the previous bills when no filter is set', async () => {
    const onShowPrevious = vi.fn();
    const onClear = vi.fn();
    const host = await render(
      <NoResults
        variant="bills"
        filterCount={0}
        emptyLegislature={{ total: 0, years: '2027–28', previousYears: '2025–26', onShowPrevious }}
        onClear={onClear}
      />,
    );
    expect(host.textContent).toContain('No 2027–28 bills yet');
    expect(host.textContent).toContain('New bills show here as soon as we collect them');
    expect(host.textContent).not.toContain('filter');
    const button = [...host.querySelectorAll<HTMLElement>('[role="button"], button')].find((el) =>
      el.textContent?.includes('See 2025–26 bills'),
    );
    expect(button).toBeDefined();
    await act(async () => button!.click());
    expect(onShowPrevious).toHaveBeenCalledOnce();
    expect(onClear).not.toHaveBeenCalled();
  });

  it.each([25, null])('does not claim no bills yet when the total is %s', async (total) => {
    const host = await render(
      <NoResults
        variant="bills"
        filterCount={0}
        emptyLegislature={{
          total,
          years: '2027–28',
          previousYears: '2025–26',
          onShowPrevious: vi.fn(),
        }}
        onClear={vi.fn()}
      />,
    );
    expect(host.textContent).not.toContain('No 2027–28 bills yet');
    expect(host.textContent).not.toContain('See 2025–26 bills');
  });

  it('keeps the filter wording when the reader has set a filter', async () => {
    const host = await render(
      <NoResults
        variant="bills"
        filterCount={1}
        query="tax"
        emptyLegislature={{
          total: 0,
          years: '2027–28',
          previousYears: '2025–26',
          onShowPrevious: vi.fn(),
        }}
        onClear={vi.fn()}
      />,
    );
    expect(host.textContent).toContain('No bills match “tax”');
    expect(host.textContent).not.toContain('yet');
  });
});

describe('previousLegislatureSession', () => {
  const session = (slug: string, name: string, sessionNumber: number, isCurrent = false) => ({
    slug,
    name,
    sessionNumber,
    isCurrent,
  });

  it('picks the previous Legislature’s regular session, never its special session', () => {
    const sessions = [
      session('95-2027-regular', '95th Legislature 2027-2028', 95, true),
      session('94-2025-special-1', '94th Legislature 2025 First Special Session', 94),
      session('94-2025-regular', '94th Legislature 2025-2026', 94),
    ];
    expect(previousLegislatureSession(sessions)?.slug).toBe('94-2025-regular');
  });

  it('returns nothing when no session is current or none came before', () => {
    expect(previousLegislatureSession([session('a', '94th Legislature', 94)])).toBeUndefined();
    expect(
      previousLegislatureSession([session('a', '94th Legislature', 94, true)]),
    ).toBeUndefined();
  });
});
