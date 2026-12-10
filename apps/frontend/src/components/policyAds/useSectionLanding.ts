import { useEffect, useRef } from 'react';

/** Frames the layout must hold still, with the section in place, before landing ends. */
const SETTLED_FRAMES = 12;
/** A safety stop so a page that never settles cannot be steered forever (about 10 s). */
const MAX_FRAMES = 600;
/** Room between the top bars and the section heading, so the heading never touches them. */
const GAP = 6;

/**
 * Bring the section named by the address's # (for example
 * `/bills/94-2026-HF5162?tab=summary#written-positions`) to just below the sticky
 * top bar, once per page load.
 *
 * The browser cannot do it itself: the section only exists after the ads arrive,
 * and the page scrolls inside React Native Web's own container, not the window.
 * So once the section renders, this scrolls the element that actually scrolls,
 * every frame until the content above it has stopped growing, then lets go. A
 * reader's wheel, touch or key press stops it at once, and it never touches the
 * history, so Back still returns to the earlier page and place.
 */
export function useSectionLanding(ids: readonly string[], rendered: boolean) {
  const state = useRef<{ target: string | null; cancelled: boolean; done: boolean }>({
    target: null,
    cancelled: false,
    done: false,
  });

  // Listen for the reader from the first render, so a scroll during loading wins.
  useEffect(() => {
    if (typeof window === 'undefined') return;
    const hash = decodeURIComponent(window.location.hash.replace(/^#/, ''));
    if (!ids.includes(hash)) return;
    state.current.target = hash;
    const cancel = () => {
      state.current.cancelled = true;
    };
    const events = ['wheel', 'touchstart', 'keydown', 'mousedown'] as const;
    events.forEach((name) =>
      window.addEventListener(name, cancel, { capture: true, passive: true }),
    );
    return () =>
      events.forEach((name) => window.removeEventListener(name, cancel, { capture: true }));
    // The address is read once per page load.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const current = state.current;
    if (!rendered || !current.target || current.done || current.cancelled) return;
    const node = document.getElementById(current.target);
    if (!node) return;
    current.done = true;
    const scroller = scrollParent(node);
    let frame = 0;
    let settled = 0;
    let lastHeight = -1;
    let bars: HTMLElement[] = [];
    let handle = 0;
    const step = () => {
      if (current.cancelled || frame >= MAX_FRAMES) return;
      if (frame % 10 === 0) bars = stickyBars(node);
      frame += 1;
      const delta = node.getBoundingClientRect().top - barBottom(bars) - GAP;
      const height = scroller.scrollHeight;
      const room = scroller.scrollHeight - scroller.clientHeight - scroller.scrollTop;
      const movable = delta < 0 ? scroller.scrollTop > 0 : room > 0;
      if (Math.abs(delta) > 1 && movable) {
        scroller.scrollTop += delta;
        settled = 0;
      } else if (height === lastHeight) {
        settled += 1;
      } else {
        settled = 0;
      }
      lastHeight = height;
      if (settled < SETTLED_FRAMES) handle = requestAnimationFrame(step);
    };
    handle = requestAnimationFrame(step);
    return () => cancelAnimationFrame(handle);
  }, [rendered]);
}

function scrollParent(node: HTMLElement): HTMLElement {
  for (let parent = node.parentElement; parent; parent = parent.parentElement) {
    const { overflowY } = getComputedStyle(parent);
    if (/(auto|scroll)/.test(overflowY) && parent.scrollHeight > parent.clientHeight) return parent;
  }
  return (document.scrollingElement as HTMLElement) ?? document.documentElement;
}

/** The bars pinned to the top of the window (the top bar, and any tab strip under it). */
function stickyBars(target: HTMLElement): HTMLElement[] {
  const bars: HTMLElement[] = [];
  document.querySelectorAll<HTMLElement>('body *').forEach((element) => {
    if (element.contains(target)) return;
    const { position, visibility } = getComputedStyle(element);
    if ((position === 'sticky' || position === 'fixed') && visibility !== 'hidden') {
      bars.push(element);
    }
  });
  return bars;
}

function barBottom(bars: HTMLElement[]): number {
  let bottom = 0;
  for (const bar of bars) {
    const rect = bar.getBoundingClientRect();
    if (
      rect.height > 0 &&
      rect.top <= 1 &&
      rect.bottom > bottom &&
      rect.width >= window.innerWidth / 2
    ) {
      bottom = rect.bottom;
    }
  }
  return bottom;
}
