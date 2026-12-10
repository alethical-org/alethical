import { saveCurrentScrollPosition } from '../navigation/webHistory';

// Input that means the reader is moving the app themselves, once it has drawn.
const READER_INPUT = ['wheel', 'touchstart', 'pointerdown', 'keydown'] as const;
const PASSAGES = 'a[href],h1,h2,h3,h4,[role="heading"]';

interface Passage {
  href: string | null;
  heading: string | null;
  /** Where the passage sat in the window when last measured. */
  top: number;
}

function normalized(text: string | null) {
  return (text ?? '').replace(/\s+/g, ' ').trim().toLowerCase();
}

function scrollOwner(node: Element): HTMLElement | null {
  for (let el = node.parentElement; el; el = el.parentElement) {
    if (/^(auto|scroll)$/.test(getComputedStyle(el).overflowY) && el.scrollHeight > el.clientHeight)
      return el;
  }
  return null;
}

/** The passages on screen, nearest the middle of the window first. */
function passagesOnScreen(snapshot: HTMLElement): Passage[] {
  const middle = innerHeight / 2;
  return [...snapshot.querySelectorAll<HTMLElement>(`main ${PASSAGES.split(',').join(',main ')}`)]
    .map((node) => ({ node, rect: node.getBoundingClientRect() }))
    .filter(({ rect }) => rect.height && rect.bottom > 0 && rect.top < innerHeight)
    .sort(
      (a, b) =>
        Math.abs(a.rect.top + a.rect.height / 2 - middle) -
        Math.abs(b.rect.top + b.rect.height / 2 - middle),
    )
    .map(({ node, rect }) => ({
      href: node.getAttribute('href'),
      heading: node.getAttribute('href') === null ? normalized(node.textContent) : null,
      top: rect.top,
    }))
    .filter((passage) => passage.href || passage.heading);
}

/** The app's copy of a passage, when there is exactly 1 of it outside the top bar. */
function findInApp(root: HTMLElement, passage: Passage): HTMLElement | null {
  const matches = [...root.querySelectorAll<HTMLElement>(PASSAGES)].filter(
    (el) =>
      !el.closest('nav,header,[role="navigation"]') &&
      el.getClientRects().length > 0 &&
      (passage.href !== null
        ? el.getAttribute('href') === passage.href
        : el.getAttribute('href') === null && normalized(el.textContent) === passage.heading),
  );
  return matches.length === 1 ? matches[0] : null;
}

/**
 * The served page (src/lib/pageSnapshot.ts) is a readable copy the app replaces
 * when it first draws. A reader who scrolls that copy would otherwise be sent to
 * the top of the app's new scroller. Keep the passage they were looking at where
 * it was on screen, until they scroll the app themselves or 10 seconds pass.
 */
export function retainSnapshotReadingPosition() {
  const root = document.getElementById('root');
  const snapshot = root?.querySelector<HTMLElement>(':scope > .page-snapshot');
  // An address with a section in it goes to that section instead.
  if (!root || !snapshot || location.hash) return;

  const originalUrl = location.href;
  let offset = 0;
  let passages: Passage[] = [];
  // Read the place on every scroll of the served copy, so a reader still scrolling
  // when the app draws keeps their latest place, not the one at the start.
  const record = () => {
    if (!snapshot.isConnected) return;
    offset = snapshot.scrollTop;
    passages = offset > 0 ? passagesOnScreen(snapshot) : [];
  };
  record();

  const controller = new AbortController();
  const listen = { capture: true, passive: true, signal: controller.signal };
  let deadline: ReturnType<typeof setTimeout> | undefined;
  let resized: ResizeObserver | null = null;
  let watched: Element | null = null;
  const stop = () => {
    controller.abort();
    observer.disconnect();
    resized?.disconnect();
    clearTimeout(deadline);
  };

  const restore = () => {
    if (snapshot.isConnected) return;
    if (location.href !== originalUrl || offset === 0) return stop();
    if (deadline === undefined) {
      // The app has drawn: from now on the reader's own input wins.
      deadline = setTimeout(stop, 10_000);
      for (const type of READER_INPUT) window.addEventListener(type, stop, listen);
    }
    for (const passage of passages) {
      const target = findInApp(root, passage);
      const owner = target && scrollOwner(target);
      if (!target || !owner) continue;
      // Content that arrives later above the passage moves it without a mutation
      // here, so watch the scrolled content's size as well.
      if (owner.firstElementChild && owner.firstElementChild !== watched) {
        watched = owner.firstElementChild;
        resized ??= new ResizeObserver(restore);
        resized.disconnect();
        resized.observe(watched);
      }
      const shift = target.getBoundingClientRect().top - passage.top;
      if (Math.abs(shift) > 0.5) owner.scrollTop += shift;
      // The page's own Back restore reads this, so it agrees with the reader's place.
      saveCurrentScrollPosition(owner.scrollTop);
      return;
    }
  };

  const observer = new MutationObserver(restore);
  observer.observe(root, { childList: true, subtree: true });
  snapshot.addEventListener('scroll', record, listen);
  window.addEventListener('resize', record, listen);
  window.addEventListener('pagehide', stop, listen);
}
