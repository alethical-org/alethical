import { useEffect, useLayoutEffect, useRef } from 'react';

interface Place {
  scroller: HTMLElement;
  /** How far the reader had scrolled. */
  scrollTop: number;
  /** Where the content after the section started, within the scrolled page. */
  nextTop: number;
}

function scrollingAncestor(node: HTMLElement): HTMLElement | null {
  for (let parent = node.parentElement; parent; parent = parent.parentElement) {
    const { overflowY } = window.getComputedStyle(parent);
    if (overflowY === 'auto' || overflowY === 'scroll') return parent;
  }
  return null;
}

function measure(marker: HTMLElement | null): Place | null {
  const next = marker?.nextElementSibling;
  const scroller = marker && scrollingAncestor(marker);
  if (!next || !scroller) return null;
  return {
    scroller,
    scrollTop: scroller.scrollTop,
    nextTop:
      next.getBoundingClientRect().top - scroller.getBoundingClientRect().top + scroller.scrollTop,
  };
}

/**
 * Keeps what a reader is looking at in place when a section that loads late appears
 * above it. Browsers with CSS scroll anchoring already do this; Safari does not.
 * Setting the position the reader should be at, rather than adding to it, makes the
 * two agree where both act. A reader at the top, or one who has not yet scrolled past
 * the place the section goes in, sees the page grow below them instead.
 *
 * `shown` is whether the section draws anything; `waiting`, whether its read is still
 * out. The returned ref goes on a hidden marker placed right after the section and
 * always present, so the content after it can be found before the section exists.
 */
export function useKeepReaderInPlace(shown: boolean, waiting: boolean) {
  const marker = useRef<HTMLSpanElement>(null);
  const before = useRef<Place | null>(null);
  const active = useRef(false);
  const watching = !shown && waiting;

  useLayoutEffect(() => {
    active.current = watching;
    const last = before.current;
    const now = measure(marker.current);
    before.current = watching ? now : null;
    if (!shown || !last || !now || last.scroller !== now.scroller) return;
    const shift = now.nextTop - last.nextTop;
    if (shift > 0 && last.scrollTop > 0 && last.nextTop <= last.scrollTop) {
      now.scroller.scrollTop = last.scrollTop + shift;
    }
  });

  // Keep the reader's place current between renders: their own scrolling, and
  // content above that grows or shrinks while this section is still loading.
  useEffect(() => {
    const node = marker.current;
    const scroller = before.current?.scroller;
    if (!watching || !node?.parentElement || !scroller) return;
    const refresh = () => {
      if (active.current) before.current = measure(node) ?? before.current;
    };
    scroller.addEventListener('scroll', refresh, { passive: true });
    const resize = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(refresh);
    resize?.observe(node.parentElement);
    return () => {
      scroller.removeEventListener('scroll', refresh);
      resize?.disconnect();
    };
  }, [watching]);

  return marker;
}
