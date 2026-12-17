// @vitest-environment jsdom
import { expect, it, vi } from 'vitest';
import { createWebNavigationHistory } from '../../../navigation/webNavigationHistory';
import {
  currentWebHistoryEntry,
  initializeWebHistory,
  readSavedCurrentScrollPosition,
  saveCurrentScrollPosition,
} from '../../../navigation/webHistory';
import { pathnameFromNavigationState, stateFromPathname } from '../../../navigation/webRoutes';

it.each([
  ['lobbyists', 'donations_desc', 'einess-ward-580'],
  ['principals', 'spending_desc', 'mn-chamber-of-commerce-444'],
])(
  'restores %s after opening a profile from a reordered shared address',
  async (kind, sort, slug) => {
    const directory = `/money/lobbying/${kind}`;
    const shared = `${directory}?q=son&year=2024&sort=${sort}&page=2`;
    window.history.replaceState(null, '', shared);
    initializeWebHistory();
    const original = currentWebHistoryEntry();
    saveCurrentScrollPosition(812);

    let path = shared;
    const history = createWebNavigationHistory({
      getNavigationPath: () => path,
      resetNavigationToPath: (arrived) => {
        path = pathnameFromNavigationState(stateFromPathname(arrived));
        history.onStateChange(path);
      },
      shouldGuardCurrentRoute: () => false,
    });
    window.addEventListener('popstate', history.onPopState);
    try {
      path = `${directory}/${slug}?year=2024`;
      history.onStateChange(path);
      expect(currentWebHistoryEntry()?.entryId).not.toBe(original?.entryId);
      window.history.back();
      await vi.waitFor(() =>
        expect(path).toBe(pathnameFromNavigationState(stateFromPathname(shared))),
      );
      expect(currentWebHistoryEntry()).toEqual(original);
      expect(readSavedCurrentScrollPosition()).toBe(812);
      expect(window.location.search).toContain('page=2');
    } finally {
      window.removeEventListener('popstate', history.onPopState);
      window.history.replaceState(null, '', '/');
    }
  },
);
