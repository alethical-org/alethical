import { useCallback, useEffect, useRef } from 'react';
import {
  Platform,
  type NativeScrollEvent,
  type NativeSyntheticEvent,
  type ScrollView,
} from 'react-native';

import {
  currentWebHistoryEntry,
  initializeWebHistory,
  readCurrentScrollPosition,
  readSavedCurrentScrollPosition,
  saveCurrentScrollPosition,
  type AppHistoryEntry,
} from '../navigation/webHistory';

function visibleScroller(node: HTMLElement | null): node is HTMLElement {
  return Boolean(node?.isConnected && node.getClientRects().length);
}

function fragmentPosition(node: HTMLElement): number | null {
  if (!window.location.hash) return null;
  let heading: HTMLElement | null = null;
  try {
    heading = document.getElementById(decodeURIComponent(window.location.hash.slice(1)));
  } catch {
    return null;
  }
  if (!heading || !node.contains(heading)) return null;
  return Math.max(
    0,
    node.scrollTop +
      heading.getBoundingClientRect().top -
      node.getBoundingClientRect().top -
      (parseFloat(window.getComputedStyle(heading).scrollMarginTop) || 0),
  );
}

const READER_INPUT = ['wheel', 'touchstart', 'keydown', 'pointerdown'] as const;

/**
 * Saves a page's inner ScrollView position on its exact browser-history entry,
 * then restores it when Back returns to that entry. Search filters and page
 * numbers already live in the URL; this supplies the remaining "same place"
 * part of browser Back for React Native Web's nested scroller.
 *
 * `readerFirst` is for a page whose `ready` waits on content that arrives late.
 * With it, only a visit that has a saved position to return to waits for `ready`,
 * and a reader who scrolls, touches, clicks or presses a key before that position
 * is applied keeps their own place. Without it, every visit waits for `ready` and
 * scrolling before then is overridden.
 */
export function useHistoryScrollRestoration(
  ready = true,
  contentKey?: string,
  initialFragment = false,
  contentPath?: string,
  readerFirst = false,
) {
  const scrollRef = useRef<ScrollView | null>(null);
  const lastScrollNode = useRef<HTMLElement | null>(null);
  const previousContentKey = useRef(contentKey);
  // React Navigation draws the destination screen before RootNavigator adds its
  // browser-history entry. Reading here during render therefore reads the page
  // being left and can copy its scroll position onto the new page. Wait until
  // the next animation frame, when the destination owns the current entry.
  const targetRef = useRef<number | null>(null);
  const restoredRef = useRef(Platform.OS !== 'web');
  const ownerRef = useRef<AppHistoryEntry | null>(null);
  // Whether this hook has set the scroll position for the current entry yet.
  const wroteRef = useRef(false);

  useEffect(() => {
    if (previousContentKey.current === contentKey) return;
    previousContentKey.current = contentKey;
    // Navigation can reuse the same screen and ScrollView for another article.
    // Give that article its own restoration pass against its new history entry.
    targetRef.current = null;
    restoredRef.current = Platform.OS !== 'web';
    ownerRef.current = null;
    wroteRef.current = false;
  }, [contentKey]);

  const ownsCurrentEntry = useCallback(() => {
    const current = currentWebHistoryEntry();
    const owner = ownerRef.current;
    return Boolean(
      owner && current?.sessionId === owner.sessionId && current.entryId === owner.entryId,
    );
  }, []);

  /** The reader moved first: keep their place and save it from now on. */
  const yieldToReader = useCallback(() => {
    const node = scrollRef.current as unknown as HTMLElement | null;
    if (restoredRef.current || !visibleScroller(node) || !ownsCurrentEntry()) return;
    restoredRef.current = true;
    targetRef.current = node.scrollTop;
  }, [ownsCurrentEntry]);

  const restore = useCallback(() => {
    if (Platform.OS !== 'web' || restoredRef.current || (!ready && !readerFirst)) {
      return;
    }
    const node = scrollRef.current as unknown as HTMLElement | null;
    if (!visibleScroller(node) || !ownsCurrentEntry()) {
      return;
    }
    // A first visit has nothing to return to, so it never waits: a position applied
    // late would pull a reader who has already scrolled back to the top.
    if (
      !ready &&
      (targetRef.current !== null ||
        readSavedCurrentScrollPosition() !== null ||
        (initialFragment && window.location.hash))
    ) {
      return;
    }
    let target = targetRef.current ?? readSavedCurrentScrollPosition();
    if (target === null && initialFragment) target = fragmentPosition(node);
    target ??= readCurrentScrollPosition();
    targetRef.current = target;
    node.scrollTop = target;
    wroteRef.current = true;
    restoredRef.current = Math.abs(node.scrollTop - target) < 2;
  }, [ready, readerFirst, ownsCurrentEntry, initialFragment]);

  const scheduleRestore = useCallback(() => {
    if (
      Platform.OS !== 'web' ||
      restoredRef.current ||
      typeof requestAnimationFrame === 'undefined'
    ) {
      return;
    }
    requestAnimationFrame(restore);
  }, [restore]);

  useEffect(() => {
    if (!initialFragment || Platform.OS !== 'web' || !ready) return;
    const path = contentPath ?? window.location.pathname;
    const adopt = (event: Event) => {
      const node = scrollRef.current as unknown as HTMLElement | null;
      if (window.location.pathname !== path || !visibleScroller(node)) return;
      // Native fragment visits may have no application history state at all.
      // Give that actual destination an owner before restoring its passage.
      if (!currentWebHistoryEntry()) initializeWebHistory();
      const next = currentWebHistoryEntry();
      const previous = ownerRef.current;
      const sameEntry =
        next?.sessionId === previous?.sessionId && next?.entryId === previous?.entryId;
      ownerRef.current = next;
      // Native links used before enhancement can clone their history identifier.
      // Their fragment remains the reliable destination; enhanced entries retain
      // their separate saved reading positions instead.
      targetRef.current = event.type === 'popstate' && sameEntry ? fragmentPosition(node) : null;
      restoredRef.current = false;
      if (event.type === 'popstate' && window.location.hash) {
        try {
          const heading = document.getElementById(
            decodeURIComponent(window.location.hash.slice(1)),
          );
          if (heading && node.contains(heading)) heading.focus({ preventScroll: true });
        } catch {
          /* Malformed fragments have no focus destination. */
        }
      }
      scheduleRestore();
    };
    window.addEventListener('popstate', adopt);
    window.addEventListener('alethical-return-context', adopt);
    return () => {
      window.removeEventListener('popstate', adopt);
      window.removeEventListener('alethical-return-context', adopt);
    };
  }, [contentPath, initialFragment, ready, scheduleRestore]);

  useEffect(() => {
    if (Platform.OS !== 'web' || typeof requestAnimationFrame === 'undefined') {
      return;
    }
    const frame = requestAnimationFrame(() => {
      const node = scrollRef.current as unknown as HTMLElement | null;
      if (!visibleScroller(node)) return;
      // A blurred screen can retain this hook while replacing its scroll box.
      // The replacement still needs the saved position of the returning entry.
      if (lastScrollNode.current !== node) {
        lastScrollNode.current = node;
        targetRef.current = null;
        restoredRef.current = Platform.OS !== 'web';
        wroteRef.current = false;
      }
      // Filters can create a new history entry without remounting this screen.
      // Adopt that entry only after navigation has finished and this screen is visible.
      ownerRef.current = currentWebHistoryEntry();
      restore();
    });
    return () => cancelAnimationFrame(frame);
  });

  useEffect(() => {
    if (!readerFirst || Platform.OS !== 'web') return;
    const options = { capture: true, passive: true };
    READER_INPUT.forEach((type) => window.addEventListener(type, yieldToReader, options));
    return () =>
      READER_INPUT.forEach((type) => window.removeEventListener(type, yieldToReader, options));
  }, [readerFirst, yieldToReader]);

  const onScroll = useCallback(
    (event: NativeSyntheticEvent<NativeScrollEvent>) => {
      if (Platform.OS !== 'web') return;
      const node = scrollRef.current as unknown as HTMLElement | null;
      // React Native Web emits a trailing scroll callback after 100ms, even after
      // unmount. Hidden stack screens also stay mounted. Neither owns the new page.
      if (!visibleScroller(node) || !ownsCurrentEntry()) return;
      const y = event.nativeEvent.contentOffset.y;
      // A delayed callback from the previous article can arrive after this
      // same ScrollView has reset to the new article's top.
      if (contentKey !== undefined && Math.abs(node.scrollTop - y) > 2) return;
      // Before this hook has moved the page, any movement is the reader's own.
      if (readerFirst && !restoredRef.current && !wroteRef.current && y > 2) yieldToReader();
      if (targetRef.current === null || (!restoredRef.current && y + 2 < targetRef.current)) {
        return;
      }
      restoredRef.current = true;
      saveCurrentScrollPosition(y);
    },
    [contentKey, ownsCurrentEntry, readerFirst, yieldToReader],
  );

  return {
    ref: scrollRef,
    onScroll,
    onContentSizeChange: scheduleRestore,
    scrollEventThrottle: 100,
  };
}
